// voice-warmup (operator requirements 2026-12-12)
//
// 1. WARM-UP: after every gateway start, config reload and plugin/registry
//    rebuild, run ONE minimal synthetic turn per voice agent through the same
//    OpenAI-compatible HTTP path Home Assistant uses (/v1/chat/completions,
//    model "openclaw/<agent>"). This pays the request-path plugin-registry
//    build and writes the prompt cache before the first real voice turn.
// 2. KEEP-WARM: between 06:30 and 22:30 Europe/Berlin, any Anthropic voice
//    agent whose last real or synthetic model call is older than ~50 min gets
//    one silent refresh turn. With cacheRetention "long" (1 h TTL; a cache
//    read refreshes the timer) the stable prefix then never goes cold during
//    the day. The first check after 06:30 doubles as the morning warm-up.
//
// Silent by construction: plain HTTP reply (no HA, no TTS, no Telegram), on a
// throwaway session key that is deleted right after the turn.
// No dollar-brace sequences in this file (Flux substitution).
import { execFile } from "node:child_process";
import { dueAgents, cacheNumbers } from "./lib.js";

const PROMPT = "Automated warm-up check from the gateway. Do not use any tool. Reply with exactly: OK";

export default function register(api) {
  const log = api.logger || console;
  const pcfg = api.pluginConfig || {};
  const agents = Array.isArray(pcfg.agents) && pcfg.agents.length ? pcfg.agents : ["voice-mathias", "voice-andrea", "household", "voice"];
  const delayMs = Number(pcfg.startDelayMs) || 20000;
  const kw = Object.assign({
    enabled: true,
    agents: ["voice-mathias", "voice-andrea", "household"],
    start: "06:30",
    end: "22:30",
    timeZone: "Europe/Berlin",
    idleMinutes: 50,
    checkIntervalMs: 60000,
  }, pcfg.keepWarm || {});

  // Process-global state: register() runs again for EVERY plugin-registry
  // build (including the request-path build the warm-up itself triggers), so
  // sweep state, activity and the keep-warm timer must not live in one
  // registration instance.
  const G = (globalThis.__voiceWarmup = globalThis.__voiceWarmup ||
    { running: null, timer: null, lastSweepEnd: 0, registered: false, lastActivity: {}, keepWarmTimer: null, impl: null });
  const MIN_GAP_MS = 10 * 60 * 1000; // rebuild-triggered re-warms: at most one per 10 min

  function gatewayBase() {
    const port = (api.config && api.config.gateway && api.config.gateway.port) || 18789;
    return "http://127.0.0.1:" + port;
  }
  function gatewayToken() {
    const a = (api.config && api.config.gateway && api.config.gateway.auth) || {};
    return process.env.OPENCLAW_GATEWAY_TOKEN || a.token || process.env.OPENCLAW_GATEWAY_PASSWORD || a.password || "";
  }
  function deleteSession(key) {
    return new Promise((resolve) => {
      execFile("openclaw", ["gateway", "call", "sessions.delete", "--params", JSON.stringify({ key }), "--json"],
        { timeout: 30000, env: process.env }, (err) => resolve(!err));
    });
  }

  async function warmOne(agent, reason) {
    const sessionKey = "agent:" + agent + ":openai:voice-warmup-" + Date.now();
    const t0 = Date.now();
    const headers = { "Content-Type": "application/json", "x-openclaw-session-key": sessionKey };
    const tok = gatewayToken();
    if (tok) headers.Authorization = "Bearer " + tok;
    let status = "error", detail = "";
    try {
      const ctl = new AbortController();
      const t = setTimeout(() => ctl.abort(), 120000);
      const r = await fetch(gatewayBase() + "/v1/chat/completions", {
        method: "POST", headers, signal: ctl.signal,
        body: JSON.stringify({ model: "openclaw/" + agent, messages: [{ role: "user", content: PROMPT }], max_tokens: 8 }),
      });
      clearTimeout(t);
      const j = await r.json().catch(() => ({}));
      if (r.ok) {
        status = "ok";
        const c = cacheNumbers(j.usage);
        detail = " (prompt " + c.prompt + " tok, cacheRead " + c.read + ", cacheWrite " + c.write + ")";
        G.lastActivity[agent] = Date.now();
      } else detail = " (HTTP " + r.status + ")";
    } catch (err) {
      detail = " (" + String(err && err.message).slice(0, 80) + ")";
    }
    const deleted = await deleteSession(sessionKey);
    log.info && log.info("voice-warmup: " + agent + " " + status + " in " + ((Date.now() - t0) / 1000).toFixed(1) + "s" + detail +
      " [" + reason + "]" + (deleted ? "" : " (warm-up session not deleted: " + sessionKey + ")"));
    return status === "ok";
  }

  function schedule(reason, ms) {
    if (G.timer) clearTimeout(G.timer);
    G.timer = setTimeout(() => {
      G.timer = null;
      if (G.running) return; // one sweep at a time
      G.running = (async () => {
        const t0 = Date.now();
        let ok = 0;
        for (const a of agents) if (await warmOne(a, reason)) ok += 1; // sequential: no burst
        log.info && log.info("voice-warmup: done " + ok + "/" + agents.length + " in " + ((Date.now() - t0) / 1000).toFixed(1) + "s [" + reason + "]");
      })().finally(() => { G.running = null; G.lastSweepEnd = Date.now(); });
    }, ms);
    if (G.timer.unref) G.timer.unref();
  }

  // Keep-warm tick: the latest registration's implementation is used, the
  // interval itself exists once per process.
  G.impl = async function keepWarmTick() {
    if (!kw.enabled || G.running) return;
    const due = dueAgents({
      now: Date.now(), agents: kw.agents, lastActivity: G.lastActivity,
      idleMs: Number(kw.idleMinutes) * 60000, start: kw.start, end: kw.end, timeZone: kw.timeZone,
    });
    if (!due.length) return;
    G.running = (async () => {
      for (const a of due) await warmOne(a, "keep-warm");
    })().finally(() => { G.running = null; });
  };
  if (!G.keepWarmTimer && kw.enabled) {
    G.keepWarmTimer = setInterval(() => { G.impl && G.impl().catch(() => {}); }, Number(kw.checkIntervalMs) || 60000);
    if (G.keepWarmTimer.unref) G.keepWarmTimer.unref();
  }

  // Any real model call by a voice agent (HA turn) counts as activity: its
  // cache read already refreshed the 1 h TTL, so no keep-warm is needed.
  api.on("model_call_ended", (event, ctx) => {
    const id = (ctx && ctx.agentId) || (event && event.agentId);
    if (id && agents.includes(id)) G.lastActivity[id] = Date.now();
  });

  api.on("gateway_start", () => schedule("startup", delayMs));
  api.on("cron_reconciled", (event) => { if (event && event.reason === "reload") schedule("config-reload", 5000); });
  // register() also re-runs on a plugin-only hot reload or any later registry
  // rebuild; re-warm then, but never during/just after a sweep (that rebuild is
  // usually the warm-up's own first request) and at most once per 10 min.
  if (G.registered && !G.running && !G.timer && Date.now() - G.lastSweepEnd > MIN_GAP_MS) schedule("registry-rebuild", 5000);
  G.registered = true;
  log.info && log.info("voice-warmup: armed for " + agents.join(", ") + (kw.enabled ? "; keep-warm " + kw.agents.join(", ") + " " + kw.start + "-" + kw.end + " idle>" + kw.idleMinutes + "m" : ""));
}
