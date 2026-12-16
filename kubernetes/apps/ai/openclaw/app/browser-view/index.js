// browser-view: live view of an OpenClaw agent's camofox browser inside a
// Telegram Mini App ("Meta-Muse style"): watch, take control, hand back, stop.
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
import { execFile } from "node:child_process";
import { verifyInitData, resolveViewers, viewersForAgent, ViewerHub, pickTab, ControlRegistry, toolBlockFor, pngSize, mapTap, TabSerializer, BLOCK_TAB_BUSY, autoLiveViewTarget, Cooldown } from "./lib.js";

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
  // Last session that touched the browser per agent, so handback/stop can be
  // announced into the conversation that was paused.
  const lastSession = new Map(); // agent -> sessionKey
  const controls = new ControlRegistry({
    holdMs: Number(pcfg.controlHoldMs) || 10 * 60_000,
    onLapse: (agent) => notifyAgent(agent, "lapsed"),
  });
  const KEYS = new Set(["Enter", "Tab", "Escape", "Backspace", "Delete", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "PageUp", "PageDown", "Home", "End"]);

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

  // --- talking to the paused agent -------------------------------------
  // Messages never contain anything the human typed.
  const MSG = {
    handback:
      "[browser-view] The human handed browser control back to you. The page may have changed while they had it: " +
      "take a fresh camofox_snapshot before acting, then continue the task you were doing.",
    stop:
      "[browser-view] The human STOPPED your browser task from the live view and your run was aborted. " +
      "Do not resume or retry it. If you reply, just confirm briefly that you stopped.",
    lapsed:
      "[browser-view] The human's browser control timed out without a handback. The page may have changed: " +
      "take a fresh camofox_snapshot before acting, and ask the user before anything sensitive.",
  };

  // Gateway RPC through the local CLI (it authenticates with the gateway's own
  // config). sessions.send wakes the paused session with a real turn;
  // chat.abort is Stop. Resolves {ok, out, err}.
  function gatewayCall(method, params, timeoutMs) {
    const t = timeoutMs || 15000;
    return new Promise((resolve) => {
      execFile(
        "openclaw",
        ["gateway", "call", method, "--params", JSON.stringify(params), "--json", "--timeout", String(t)],
        { timeout: t + 10000, env: process.env, maxBuffer: 1024 * 1024 },
        (err, stdout) => resolve({ ok: !err, out: String(stdout || "").slice(0, 500), err: err ? String(err.message).slice(0, 200) : null }),
      );
    });
  }

  function systemEvent(agent, sessionKey, text, wake) {
    try {
      const sys = api.runtime && api.runtime.system;
      if (!sys || !sys.enqueueSystemEvent) return false;
      sys.enqueueSystemEvent(text, { agentId: agent, sessionKey });
      if (wake && sys.requestHeartbeat) sys.requestHeartbeat({ source: "other", intent: "immediate", reason: "browser-view", agentId: agent, sessionKey });
      return true;
    } catch (err) {
      log.warn && log.warn("browser-view: system event failed for " + agent + " (" + (err && err.message) + ")");
      return false;
    }
  }

  async function notifyAgent(agent, what) {
    const sessionKey = lastSession.get(agent);
    if (!sessionKey) {
      log.info && log.info("browser-view: no paused session recorded for " + agent + "; nothing to notify (" + what + ")");
      return { ok: false, how: "no-session" };
    }
    if (what === "stop") {
      const ab = await gatewayCall("chat.abort", { sessionKey }, 15000);
      log.info && log.info("browser-view: chat.abort for " + agent + " " + (ab.ok ? "ok" : "failed: " + ab.err));
      systemEvent(agent, sessionKey, MSG.stop, false); // seen on the next turn; no new turn now
      return { ok: ab.ok, how: "chat.abort" };
    }
    if (what === "handback") {
      const r = await gatewayCall("sessions.send", { key: sessionKey, message: MSG.handback }, 15000);
      if (r.ok) {
        log.info && log.info("browser-view: handback sent into the paused session of " + agent);
        return { ok: true, how: "sessions.send" };
      }
      log.warn && log.warn("browser-view: sessions.send failed for " + agent + " (" + r.err + "); falling back to system event + wake");
      return { ok: systemEvent(agent, sessionKey, MSG.handback, true), how: "system-event" };
    }
    return { ok: systemEvent(agent, sessionKey, MSG.lapsed, false), how: "system-event" };
  }

  async function camofoxPost(path, body) {
    const r = await camofox(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (!r.ok) throw new Error("camofox " + path.split("/").pop() + " " + r.status);
  }

  async function viewportOf(userId, tabId) {
    try {
      const r = await camofox("/tabs/" + encodeURIComponent(tabId) + "/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ userId, expression: "({ width: window.innerWidth, height: window.innerHeight })" }),
      });
      if (!r.ok) return null;
      const j = await r.json();
      const v = j && (j.result !== undefined ? j.result : j.value);
      return v && v.width > 0 && v.height > 0 ? { width: v.width, height: v.height } : null;
    } catch {
      return null;
    }
  }

  // Human input. Deliberately NO logging of the body (it may be a password).
  async function applyInput(view, tab, body) {
    const tid = "/tabs/" + encodeURIComponent(tab.tabId);
    const userId = view.agent;
    switch (body.kind) {
      case "click": {
        // fx/fy are fractions of the DISPLAYED image box (client side), so CSS
        // scaling and devicePixelRatio cancel out. Map onto the page's CSS
        // viewport, which can differ from the screenshot's pixel size.
        const fx = Number(body.fx), fy = Number(body.fy);
        if (!(fx >= 0 && fx <= 1 && fy >= 0 && fy <= 1)) throw new Error("bad click");
        const f = frames.get(view.agent);
        const size = (await viewportOf(userId, tab.tabId)) || (f && f.buf ? pngSize(f.buf) : null);
        if (!size) throw new Error("no viewport");
        return camofoxPost(tid + "/click", { userId, coordinates: mapTap(fx, fy, size) });
      }
      case "type": {
        const text = typeof body.text === "string" ? body.text.slice(0, 2000) : "";
        if (!text) throw new Error("bad text");
        return camofoxPost(tid + "/type", { userId, text, mode: "keyboard", delay: 20 });
      }
      case "key":
        if (!KEYS.has(body.key)) throw new Error("bad key");
        return camofoxPost(tid + "/press", { userId, key: body.key });
      case "scroll": {
        const dy = Math.max(-3000, Math.min(3000, Math.round(Number(body.dy) || 0)));
        if (!dy) throw new Error("bad scroll");
        return camofoxPost(tid + "/mouse-wheel", { userId, deltaY: dy });
      }
      case "back":
      case "forward":
      case "refresh":
        return camofoxPost(tid + "/" + body.kind, { userId });
      default:
        throw new Error("bad kind");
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
        const c = controls.status(view.agent);
        const control = c ? { mode: c.mode, mine: c.telegramId === view.telegramId, expiresAt: c.expiresAt } : null;
        return sendJson(res, 200, { agent: view.agent, tabs, tabId: tab ? tab.tabId : null, title: tab ? tab.title : "", url: tab ? tab.url : "", control });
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
        controls.touch(view.agent, view.telegramId); // holder still watching -> keep the hold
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

    if (method === "POST" && (sub === "/api/control" || sub === "/api/input")) {
      let body;
      try {
        body = JSON.parse((await readBody(req)) || "{}");
      } catch {
        return sendJson(res, 400, { error: "bad request" });
      }
      if (sub === "/api/control") {
        if (body.action === "take") {
          const r = controls.take(view.agent, view.telegramId);
          if (!r.ok) return sendJson(res, 409, { error: r.reason });
          log.info && log.info("browser-view: human took control of agent " + view.agent);
          return sendJson(res, 200, { ok: true });
        }
        if (body.action === "handback") {
          if (!controls.handback(view.agent, view.telegramId)) return sendJson(res, 409, { error: "not holding control" });
          log.info && log.info("browser-view: control handed back to agent " + view.agent);
          const n = await notifyAgent(view.agent, "handback");
          return sendJson(res, 200, { ok: true, notified: n.ok });
        }
        if (body.action === "stop") {
          if (!controls.stop(view.agent, view.telegramId)) return sendJson(res, 409, { error: "held by another viewer" });
          log.info && log.info("browser-view: human stopped agent " + view.agent + " browser task");
          const n = await notifyAgent(view.agent, "stop");
          return sendJson(res, 200, { ok: true, aborted: n.ok });
        }
        return sendJson(res, 400, { error: "bad action" });
      }
      // /api/input
      if (!controls.holds(view.agent, view.telegramId)) return sendJson(res, 409, { error: "take control first" });
      controls.touch(view.agent, view.telegramId);
      try {
        const tabs = await listTabs(view.agent);
        const tab = pickTab(tabs, view.tabId);
        if (!tab) return sendJson(res, 409, { error: "no tab" });
        await applyInput(view, tab, body);
        frames.delete(view.agent); // next frame shows the result
        return sendJson(res, 200, { ok: true });
      } catch (err) {
        return sendJson(res, 400, { error: "input failed" });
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

  // Send the "Watch browser live" button to one viewer's PRIVATE chat.
  async function sendLiveButton(v, agent, note) {
    const origin = publicOrigin();
    if (!origin) return { ok: false, why: "no public origin" };
    const tok = botTokens()[v.account];
    if (!tok) return { ok: false, why: "no bot token for account " + v.account };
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
    if (r && r.ok) return { ok: true };
    log.warn && log.warn("browser-view: sendMessage failed for viewer " + v.name + " (" + (r ? r.status : "network") + ")");
    return { ok: false, why: "telegram " + (r ? r.status : "network") };
  }

  // Auto live view: when an agent opens a browser tab in its owner's private
  // chat, the owner gets the button without the model having to remember it.
  // At most once per agent per autoLiveViewCooldownMs (default 20 min).
  const autoCooldown = new Cooldown(Number(pcfg.autoLiveViewCooldownMs) || 20 * 60_000);
  function maybeAutoLiveView(agent, sessionKey, params) {
    if (pcfg.autoLiveView === false) return;
    const v = autoLiveViewTarget(viewers, agent, sessionKey);
    if (!v || !autoCooldown.take(agent)) return;
    let host = "";
    try {
      host = new URL(String((params && params.url) || "")).hostname;
    } catch {}
    const note = "Ich bin gerade im Browser" + (host ? " (" + host + ")" : "") + ". Hier kannst du live zusehen oder übernehmen:";
    sendLiveButton(v, agent, note).then((r) =>
      log.info && log.info("browser-view: auto live view for " + agent + " -> " + v.name + (r.ok ? " sent" : " failed: " + r.why)),
    );
  }

  // One camofox call per tab at a time (see TabSerializer in lib.js).
  const tabs = new TabSerializer({ waitMs: 12000, holdMs: 45000, burstMs: 1500 });
  let afterLogged = false;

  // Phase 2 pause: while a human holds (or stopped) an agent's browser, block
  // that agent's camofox_* calls with a clear reason the model can act on.
  // Then serialize calls per tab, and offer the live view on a new tab.
  api.on(
    "before_tool_call",
    async (event, ctx) => {
      const agent = ctx && ctx.agentId;
      const toolName = event && event.toolName;
      if (!agent || typeof toolName !== "string" || !toolName.startsWith("camofox_")) return undefined;
      if (ctx.sessionKey) lastSession.set(agent, ctx.sessionKey);
      const blocked = toolBlockFor(controls, agent, toolName);
      if (blocked) return blocked;
      const params = (event && event.params) || {};
      if (toolName === "camofox_create_tab") maybeAutoLiveView(agent, ctx.sessionKey, params);
      const key = TabSerializer.keyFor(agent, params);
      if (!key) return undefined;
      const got = await tabs.acquire(key, event.toolCallId || null, toolName);
      if (!got.ok) {
        log.info && log.info("browser-view: " + toolName + " blocked, tab busy " + got.busyMs + "ms (" + agent + ")");
        return { block: true, blockReason: BLOCK_TAB_BUSY };
      }
      if (got.waitedMs > 50) log.info && log.info("browser-view: " + toolName + " waited " + got.waitedMs + "ms for its tab (" + agent + ")");
      return undefined;
    },
    { priority: 100 },
  );

  api.on("after_tool_call", (event, ctx) => {
    const toolName = event && event.toolName;
    if (typeof toolName !== "string" || !toolName.startsWith("camofox_")) return;
    if (!afterLogged) {
      afterLogged = true;
      log.info && log.info("browser-view: after_tool_call seen for camofox; per-tab locks now held until each call finishes");
    }
    const agent = (ctx && ctx.agentId) || null;
    tabs.release(TabSerializer.keyFor(agent, event.params || {}), event.toolCallId || null, toolName);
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
        "Send your owner a Telegram button that opens a LIVE view of your camofox browser. They can watch, take control " +
        "(you are paused: camofox calls are blocked until they hand back), or stop your browser task. " +
        "The button is already sent automatically when you open a tab in your owner's private chat; call this to re-send it, " +
        "when a login, CAPTCHA or 2FA needs them, or when asked to 'show me'. " +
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
        if (!publicOrigin()) return text("browser-view has no public origin configured; nothing sent.");
        const note = params && typeof params.note === "string" && params.note.trim() ? params.note.trim().slice(0, 500) : "Live view of my browser:";
        const sent = [];
        for (const v of targets) {
          const r = await sendLiveButton(v, agent, note);
          if (r.ok) sent.push(v.name);
        }
        return text(sent.length ? "Live-view button sent to " + sent.join(", ") + "." : "Could not send the live-view button.");
      },
    }),
    { name: "browser_live_view" },
  );

  log.info && log.info("browser-view: loaded (" + viewers.size + " viewer(s), route " + ROUTE + ")");
}
