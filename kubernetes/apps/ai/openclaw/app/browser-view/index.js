// browser-view: live view of an OpenClaw agent's camofox browser inside a
// Telegram Mini App ("Meta-Muse style"). Phase 1 = watch only.
//
// Security model (the camofox server has no caller identity -- its shared key
// can address any userId -- so THIS plugin is the authorization boundary):
//   1. The Mini App posts Telegram WebApp initData; we verify its HMAC against
//      the configured bot tokens and reject a stale auth_date.
//   2. The Telegram user id must be on the allowlist (config holds env-var
//      NAMES, ids are cluster secrets) and the requested agent must be one of
//      that viewer's agents. Nobody can view another person's agent.
//   3. A short-lived single-use ticket is exchanged for a view token (bearer,
//      in a header, never in a URL). One viewer per agent.
//   4. Nothing a viewer sends or sees is written to any agent transcript or log.
//
// Keep this file free of dollar-brace sequences (Flux postBuild substitution
// is disabled for the ConfigMap, but do not rely on that alone).
import fs from "node:fs";
import crypto from "node:crypto";
import { verifyInitData, resolveViewers, viewersForAgent, ViewerHub, pickTab } from "./lib.js";

const ROUTE = "/browser-view";
const MAX_BODY = 16 * 1024;

function readBody(req) {
  return new Promise((resolve, reject) => {
    if (req.body !== undefined) {
      resolve(typeof req.body === "string" ? req.body : JSON.stringify(req.body));
      return;
    }
    let size = 0;
    const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > MAX_BODY) {
        reject(new Error("body too large"));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on("end", () => resolve(Buffer.concat(chunks).toString("utf8")));
    req.on("error", reject);
  });
}

function baseHeaders(res) {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("X-Content-Type-Options", "nosniff");
  res.setHeader("Referrer-Policy", "no-referrer");
}

function sendJson(res, status, obj) {
  baseHeaders(res);
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json; charset=utf-8");
  res.end(JSON.stringify(obj));
  return true;
}

function bearer(req) {
  const h = String(req.headers["authorization"] || "");
  const m = h.match(/^Bearer\s+([A-Za-z0-9_-]{20,})$/);
  return m ? m[1] : null;
}

export default function register(api) {
  const pcfg = api.pluginConfig || {};
  const log = api.logger || console;
  const camofoxUrl = String(pcfg.camofoxUrl || "http://camofox-browser.ai.svc.cluster.local:9377").replace(/\/+$/, "");
  const frameIntervalMs = Math.max(500, Number(pcfg.frameIntervalMs) || 1000);
  const initDataMaxAgeSec = Number(pcfg.initDataMaxAgeSec) || 3600;
  const viewers = resolveViewers(pcfg.viewers, process.env);
  const hub = new ViewerHub();
  const html = fs.readFileSync(new URL("./viewer.html", import.meta.url), "utf8");

  // Bot tokens come from the live OpenClaw Telegram config (default + accounts).
  function botTokens() {
    const tg = (api.config && api.config.channels && api.config.channels.telegram) || {};
    const map = {};
    if (tg.botToken) map.default = tg.botToken;
    for (const [name, acc] of Object.entries(tg.accounts || {})) {
      if (acc && acc.botToken) map[name] = acc.botToken;
    }
    return map;
  }

  function publicOrigin() {
    if (pcfg.publicOrigin) return String(pcfg.publicOrigin).replace(/\/+$/, "");
    const o = api.config && api.config.gateway && api.config.gateway.controlUi && api.config.gateway.controlUi.allowedOrigins;
    return Array.isArray(o) && o[0] ? String(o[0]).replace(/\/+$/, "") : null;
  }

  async function camofox(path, opts = {}) {
    const headers = Object.assign({}, opts.headers || {});
    if (process.env.CAMOFOX_ACCESS_KEY) headers.Authorization = "Bearer " + process.env.CAMOFOX_ACCESS_KEY;
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), opts.timeoutMs || 15000);
    try {
      return await fetch(camofoxUrl + path, Object.assign({}, opts, { headers, signal: ctl.signal }));
    } finally {
      clearTimeout(timer);
    }
  }

  async function listTabs(agent) {
    const r = await camofox("/tabs?userId=" + encodeURIComponent(agent));
    if (!r.ok) throw new Error("camofox /tabs " + r.status);
    const j = await r.json();
    return (j.tabs || []).map((t) => ({ tabId: t.tabId, url: t.url, title: t.title }));
  }

  // One screenshot per agent per interval, shared by whoever asks; nothing is
  // fetched unless a viewer is actively polling.
  const frames = new Map(); // agent -> {tabId, at, buf, etag, pending}
  async function frameFor(agent, tabId) {
    let f = frames.get(agent);
    const now = Date.now();
    if (f && f.tabId === tabId && f.buf && now - f.at < frameIntervalMs) return f;
    if (f && f.pending && f.tabId === tabId) return f.pending;
    const pending = (async () => {
      const r = await camofox("/tabs/" + encodeURIComponent(tabId) + "/screenshot?userId=" + encodeURIComponent(agent));
      if (!r.ok) throw new Error("camofox screenshot " + r.status);
      const buf = Buffer.from(await r.arrayBuffer());
      const etag = '"' + crypto.createHash("sha1").update(buf).digest("hex") + '"';
      const done = { tabId, at: Date.now(), buf, etag, pending: null };
      frames.set(agent, done);
      return done;
    })();
    frames.set(agent, Object.assign({}, f || {}, { tabId, pending }));
    try {
      return await pending;
    } catch (err) {
      frames.delete(agent);
      throw err;
    }
  }

  async function handle(req, res) {
    const url = new URL(req.url || "/", "http://local");
    let sub = url.pathname.slice(ROUTE.length) || "/";
    const method = (req.method || "GET").toUpperCase();

    if (method === "GET" && (sub === "/" || sub === "/index.html")) {
      baseHeaders(res);
      res.statusCode = 200;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.end(html);
      return true;
    }

    // --- session start: verify initData, issue a single-use ticket ---------
    if (method === "POST" && sub === "/api/session") {
      let body;
      try {
        body = JSON.parse((await readBody(req)) || "{}");
      } catch {
        return sendJson(res, 400, { error: "bad request" });
      }
      const tokens = Object.values(botTokens());
      const v = verifyInitData(body.initData, tokens, { maxAgeSec: initDataMaxAgeSec });
      if (!v.ok) {
        log.warn && log.warn("browser-view: session refused (" + v.reason + ")");
        return sendJson(res, 401, { error: "unauthorized", reason: v.reason });
      }
      const viewer = viewers.get(v.userId);
      if (!viewer) {
        log.warn && log.warn("browser-view: session refused (telegram user not on allowlist)");
        return sendJson(res, 403, { error: "forbidden" });
      }
      const agent = body.agent ? String(body.agent) : viewer.agents[0];
      if (!viewer.agents.includes(agent)) {
        log.warn && log.warn("browser-view: session refused (" + viewer.name + " may not view that agent)");
        return sendJson(res, 403, { error: "forbidden" });
      }
      const ticket = hub.issueTicket(viewer.telegramId, agent);
      return sendJson(res, 200, { ticket, agent, agents: viewer.agents });
    }

    // --- ticket -> view token (single use) ---------------------------------
    if (method === "POST" && sub === "/api/attach") {
      let body;
      try {
        body = JSON.parse((await readBody(req)) || "{}");
      } catch {
        return sendJson(res, 400, { error: "bad request" });
      }
      const r = hub.redeem(body.ticket);
      if (!r) return sendJson(res, 401, { error: "ticket invalid or used" });
      log.info && log.info("browser-view: viewer attached to agent " + r.agent + (r.evicted ? " (previous viewer replaced)" : ""));
      return sendJson(res, 200, { viewToken: r.token, agent: r.agent, frameIntervalMs });
    }

    // Everything below needs a live view token.
    const view = hub.get(bearer(req));
    if (sub.startsWith("/api/") && !view) return sendJson(res, 401, { error: "view expired" });

    if (method === "GET" && sub === "/api/state") {
      try {
        const tabs = await listTabs(view.agent);
        const tab = pickTab(tabs, view.tabId);
        return sendJson(res, 200, { agent: view.agent, tabs, tabId: tab ? tab.tabId : null, title: tab ? tab.title : "", url: tab ? tab.url : "" });
      } catch (err) {
        return sendJson(res, 502, { error: "browser unavailable" });
      }
    }

    if (method === "POST" && sub === "/api/tab") {
      let body;
      try {
        body = JSON.parse((await readBody(req)) || "{}");
      } catch {
        return sendJson(res, 400, { error: "bad request" });
      }
      view.tabId = typeof body.tabId === "string" ? body.tabId : null;
      return sendJson(res, 200, { ok: true });
    }

    if (method === "GET" && sub === "/api/frame") {
      try {
        const tabs = await listTabs(view.agent);
        const tab = pickTab(tabs, view.tabId);
        if (!tab) {
          baseHeaders(res);
          res.statusCode = 204;
          res.end();
          return true;
        }
        const f = await frameFor(view.agent, tab.tabId);
        baseHeaders(res);
        res.setHeader("ETag", f.etag);
        if (req.headers["if-none-match"] === f.etag) {
          res.statusCode = 304;
          res.end();
          return true;
        }
        res.statusCode = 200;
        res.setHeader("Content-Type", "image/png");
        res.end(f.buf);
        return true;
      } catch (err) {
        return sendJson(res, 502, { error: "browser unavailable" });
      }
    }

    if (method === "POST" && sub === "/api/close") {
      hub.release(view.token);
      return sendJson(res, 200, { ok: true });
    }

    return sendJson(res, 404, { error: "not found" });
  }

  api.registerHttpRoute({
    path: ROUTE,
    match: "prefix",
    auth: "plugin",
    handler: async (req, res) => {
      try {
        return await handle(req, res);
      } catch (err) {
        log.error && log.error("browser-view: handler error " + (err && err.message));
        if (!res.headersSent) return sendJson(res, 500, { error: "internal" });
        try {
          res.end();
        } catch {}
        return true;
      }
    },
  });

  // Tool: the agent offers the operator a button that opens the live view.
  // It always goes to the allowlisted owner's PRIVATE chat with the bot
  // (web_app inline buttons only work in private chats), never to the chat the
  // request came from, so a third party cannot redirect it.
  api.registerTool(
    (ctx) => ({
      name: "browser_live_view",
      label: "browser_live_view",
      description:
        "Send your owner a Telegram button that opens a LIVE view of your camofox browser (watch only). " +
        "Use it when a human needs to see the page: a login, a CAPTCHA, 2FA, or when asked to 'show me'. " +
        "It is sent to the owner's private chat, not to the current chat.",
      parameters: {
        type: "object",
        additionalProperties: false,
        properties: {
          note: { type: "string", description: "Short message shown above the button (what to look at)." },
        },
      },
      async execute(_id, params) {
        const agent = ctx.agentId || "main";
        const targets = viewersForAgent(viewers, agent);
        const text = (txt) => ({ content: [{ type: "text", text: txt }], details: {} });
        if (targets.length === 0) return text("No live-view viewer is configured for agent " + agent + "; nothing sent.");
        const origin = publicOrigin();
        if (!origin) return text("browser-view has no public origin configured; nothing sent.");
        const tokens = botTokens();
        const sent = [];
        for (const v of targets) {
          const tok = tokens[v.account];
          if (!tok) continue;
          const note = params && typeof params.note === "string" && params.note.trim() ? params.note.trim().slice(0, 500) : "Live view of my browser:";
          const r = await fetch("https://api.telegram.org/bot" + tok + "/sendMessage", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              chat_id: v.telegramId,
              text: note,
              reply_markup: {
                inline_keyboard: [[{ text: "Watch browser live", web_app: { url: origin + ROUTE + "/?agent=" + encodeURIComponent(agent) } }]],
              },
            }),
          }).catch(() => null);
          if (r && r.ok) sent.push(v.name);
          else log.warn && log.warn("browser-view: sendMessage failed for viewer " + v.name + " (" + (r ? r.status : "network") + ")");
        }
        return text(sent.length ? "Live-view button sent to " + sent.join(", ") + "." : "Could not send the live-view button.");
      },
    }),
    { name: "browser_live_view" },
  );

  log.info && log.info("browser-view: loaded (" + viewers.size + " viewer(s), route " + ROUTE + ")");
}
