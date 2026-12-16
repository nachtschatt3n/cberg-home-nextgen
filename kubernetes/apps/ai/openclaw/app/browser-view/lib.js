// browser-view: pure logic (no OpenClaw imports) so it can be unit-tested with
// `node --test`. NOTE: this file ships in a ConfigMap that Flux renders with
// postBuild substitution disabled, but keep it free of dollar-brace sequences
// anyway (belt and braces): use string concatenation, not template literals.
import crypto from "node:crypto";

// ---------------------------------------------------------------------------
// Telegram Mini App initData verification
// secret_key = HMAC_SHA256(key="WebAppData", msg=bot_token)
// hash       = hex(HMAC_SHA256(key=secret_key, msg=data_check_string))
// data_check_string = all received fields except `hash`, sorted by key,
// "key=value" joined by "\n". Telegram's docs are ambiguous about the newer
// `signature` field, so we accept either variant (both still require the bot
// token, so this does not weaken the check).
// ---------------------------------------------------------------------------
function dataCheckString(params, exclude) {
  const pairs = [];
  for (const [k, v] of params) {
    if (exclude.includes(k)) continue;
    pairs.push([k, v]);
  }
  pairs.sort((a, b) => (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));
  return pairs.map((p) => p[0] + "=" + p[1]).join("\n");
}

function hmacHex(token, dcs) {
  const secret = crypto.createHmac("sha256", "WebAppData").update(token).digest();
  return crypto.createHmac("sha256", secret).update(dcs).digest("hex");
}

function safeEqualHex(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  try {
    return crypto.timingSafeEqual(Buffer.from(a, "hex"), Buffer.from(b, "hex"));
  } catch {
    return false;
  }
}

export function verifyInitData(initData, botTokens, opts = {}) {
  const maxAgeSec = opts.maxAgeSec ?? 3600;
  const nowSec = opts.nowSec ?? Math.floor(Date.now() / 1000);
  if (typeof initData !== "string" || initData.length === 0 || initData.length > 8192) {
    return { ok: false, reason: "missing initData" };
  }
  const params = new URLSearchParams(initData);
  const hash = params.get("hash");
  if (!hash || !/^[0-9a-f]{64}$/.test(hash)) return { ok: false, reason: "missing hash" };
  const variants = [dataCheckString(params, ["hash"]), dataCheckString(params, ["hash", "signature"])];
  let matched = -1;
  for (let i = 0; i < botTokens.length && matched < 0; i++) {
    const token = botTokens[i];
    if (!token) continue;
    for (const dcs of variants) {
      if (safeEqualHex(hmacHex(token, dcs), hash)) {
        matched = i;
        break;
      }
    }
  }
  if (matched < 0) return { ok: false, reason: "bad signature" };
  const authDate = Number(params.get("auth_date"));
  if (!Number.isFinite(authDate) || authDate <= 0) return { ok: false, reason: "missing auth_date" };
  if (nowSec - authDate > maxAgeSec) return { ok: false, reason: "stale auth_date" };
  if (authDate - nowSec > 300) return { ok: false, reason: "auth_date in the future" };
  let user;
  try {
    user = JSON.parse(params.get("user") || "null");
  } catch {
    user = null;
  }
  if (!user || (typeof user.id !== "number" && typeof user.id !== "string")) {
    return { ok: false, reason: "missing user" };
  }
  return { ok: true, userId: String(user.id), authDate, tokenIndex: matched };
}

// Test helper: build a valid initData string for a token (used by unit tests only).
export function signInitData(fields, token) {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(fields)) params.set(k, typeof v === "string" ? v : JSON.stringify(v));
  params.set("hash", hmacHex(token, dataCheckString(params, ["hash"])));
  return params.toString();
}

// ---------------------------------------------------------------------------
// Allowlist: Telegram user id -> camofox userIds (= OpenClaw agent ids).
// Config carries env-var NAMES only; the ids themselves are cluster secrets.
// ---------------------------------------------------------------------------
export function resolveViewers(viewersCfg, env) {
  const byTelegramId = new Map();
  for (const v of viewersCfg || []) {
    const id = v && v.telegramIdEnv ? String(env[v.telegramIdEnv] || "").trim() : "";
    if (!/^[0-9]+$/.test(id)) continue; // unset/garbage env -> viewer disabled, never a wildcard
    const agents = Array.isArray(v.agents) ? v.agents.filter((a) => typeof a === "string" && a) : [];
    if (agents.length === 0) continue;
    byTelegramId.set(id, { name: String(v.name || v.telegramIdEnv), telegramId: id, agents, account: v.account || "default" });
  }
  return byTelegramId;
}

export function viewersForAgent(viewers, agentId) {
  return [...viewers.values()].filter((v) => v.agents.includes(agentId));
}

// ---------------------------------------------------------------------------
// Tickets and viewer slots.
// ticket : single-use, short TTL, returned to the authenticated Mini App and
//          redeemed once for a view token. Never put in a URL.
// view   : bearer token for the frame/state channel of ONE agent. One viewer
//          per agent: a new view evicts the previous one.
// ---------------------------------------------------------------------------
export class ViewerHub {
  constructor(opts = {}) {
    this.ticketTtlMs = opts.ticketTtlMs ?? 30_000;
    this.viewIdleMs = opts.viewIdleMs ?? 45_000;
    this.viewMaxMs = opts.viewMaxMs ?? 30 * 60_000;
    this.now = opts.now ?? (() => Date.now());
    this.tickets = new Map(); // ticket -> {telegramId, agent, exp}
    this.views = new Map(); // token -> view
    this.byAgent = new Map(); // agent -> token
  }

  _rand() {
    return crypto.randomBytes(32).toString("base64url");
  }

  _sweep() {
    const t = this.now();
    for (const [k, v] of this.tickets) if (v.exp <= t) this.tickets.delete(k);
    for (const [k, v] of this.views) if (!this._alive(v, t)) this._drop(k);
  }

  _alive(v, t) {
    return t - v.lastSeen < this.viewIdleMs && t - v.createdAt < this.viewMaxMs;
  }

  _drop(token) {
    const v = this.views.get(token);
    if (!v) return;
    this.views.delete(token);
    if (this.byAgent.get(v.agent) === token) this.byAgent.delete(v.agent);
  }

  issueTicket(telegramId, agent) {
    this._sweep();
    const ticket = this._rand();
    this.tickets.set(ticket, { telegramId, agent, exp: this.now() + this.ticketTtlMs });
    return ticket;
  }

  redeem(ticket) {
    this._sweep();
    const tk = typeof ticket === "string" ? this.tickets.get(ticket) : undefined;
    if (!tk) return null;
    this.tickets.delete(ticket); // single use, even if something below fails
    const prev = this.byAgent.get(tk.agent);
    if (prev) this._drop(prev);
    const token = this._rand();
    const t = this.now();
    const view = { token, telegramId: tk.telegramId, agent: tk.agent, createdAt: t, lastSeen: t, tabId: null };
    this.views.set(token, view);
    this.byAgent.set(tk.agent, token);
    return { token, agent: tk.agent, evicted: Boolean(prev) };
  }

  get(token) {
    if (typeof token !== "string") return null;
    const v = this.views.get(token);
    if (!v) return null;
    const t = this.now();
    if (!this._alive(v, t)) {
      this._drop(token);
      return null;
    }
    v.lastSeen = t;
    return v;
  }

  release(token) {
    this._drop(token);
  }

  activeViewer(agent) {
    this._sweep();
    const tok = this.byAgent.get(agent);
    return tok ? this.views.get(tok) : null;
  }
}

// Pick the tab to show: the viewer's explicit choice if it still exists, else
// the most recently opened tab (camofox lists tabs in insertion order).
export function pickTab(tabs, preferredTabId) {
  if (!Array.isArray(tabs) || tabs.length === 0) return null;
  if (preferredTabId) {
    const hit = tabs.find((t) => t.tabId === preferredTabId);
    if (hit) return hit;
  }
  return tabs[tabs.length - 1];
}

// ---------------------------------------------------------------------------
// Phase 2: human control. While a human holds an agent's browser, that
// agent's camofox_* tool calls are blocked (before_tool_call). A disconnect
// does NOT release control: it lapses only on handback, stop, or holdMs of
// human inactivity. "stop" keeps blocking for stopMs so the task is abandoned.
// ---------------------------------------------------------------------------
export class ControlRegistry {
  constructor(opts = {}) {
    this.holdMs = opts.holdMs ?? 10 * 60_000;
    this.stopMs = opts.stopMs ?? 10 * 60_000;
    this.now = opts.now ?? (() => Date.now());
    this.state = new Map(); // agent -> {mode, telegramId, since, expiresAt}
    this.onLapse = opts.onLapse || null; // (agent, prevState) when a hold times out
  }

  status(agent) {
    const s = this.state.get(agent);
    if (!s) return null;
    if (this.now() >= s.expiresAt) {
      this.state.delete(agent);
      if (s.mode === "human" && this.onLapse) this.onLapse(agent, s);
      return null;
    }
    return s;
  }

  take(agent, telegramId) {
    const s = this.status(agent);
    if (s && s.mode === "human" && s.telegramId !== telegramId) return { ok: false, reason: "held by another viewer" };
    const t = this.now();
    this.state.set(agent, { mode: "human", telegramId, since: s && s.mode === "human" ? s.since : t, expiresAt: t + this.holdMs });
    return { ok: true };
  }

  touch(agent, telegramId) {
    const s = this.status(agent);
    if (!s || s.mode !== "human" || s.telegramId !== telegramId) return false;
    s.expiresAt = this.now() + this.holdMs;
    return true;
  }

  holds(agent, telegramId) {
    const s = this.status(agent);
    return Boolean(s && s.mode === "human" && s.telegramId === telegramId);
  }

  handback(agent, telegramId) {
    const s = this.status(agent);
    if (!s || s.telegramId !== telegramId) return false;
    this.state.delete(agent);
    return true;
  }

  stop(agent, telegramId) {
    const s = this.status(agent);
    if (s && s.mode === "human" && s.telegramId !== telegramId) return false;
    const t = this.now();
    this.state.set(agent, { mode: "stopped", telegramId, since: t, expiresAt: t + this.stopMs });
    return true;
  }
}

export const BLOCK_HUMAN =
  "A human has taken control of your browser through the live view and is using it right now. " +
  "Do NOT call any camofox tool. Tell the user you are waiting for them to finish, then end your turn. " +
  "You will get a message when control is handed back; the page may have changed by then, so take a fresh snapshot first.";
export const BLOCK_STOPPED =
  "The human STOPPED this browser task from the live view. Abandon it: do not retry any camofox tool, " +
  "and tell the user briefly that you stopped as asked.";

export function toolBlockFor(registry, agent, toolName) {
  if (!agent || typeof toolName !== "string" || !toolName.startsWith("camofox_")) return null;
  const s = registry.status(agent);
  if (!s) return null;
  return { block: true, blockReason: s.mode === "stopped" ? BLOCK_STOPPED : BLOCK_HUMAN };
}

// PNG IHDR -> pixel size (screenshots are PNG; viewport px == CSS px at DPR 1).
export function pngSize(buf) {
  if (!buf || buf.length < 24 || buf.readUInt32BE(12) !== 0x49484452) return null;
  return { width: buf.readUInt32BE(16), height: buf.readUInt32BE(20) };
}

// Map a tap given as fractions of the displayed screenshot onto page CSS px,
// clamped inside the viewport.
export function mapTap(fx, fy, viewport) {
  const x = Math.min(viewport.width - 1, Math.max(0, Math.round(fx * viewport.width)));
  const y = Math.min(viewport.height - 1, Math.max(0, Math.round(fy * viewport.height)));
  return { x, y };
}

// ---------------------------------------------------------------------------
// One camofox call per tab at a time.
// Models batch "navigate + snapshot" or "click + navigate" for the SAME tab in
// one message; camofox then snapshots the old page or destroys the tab
// (tab_timeout / tab_destroyed). before_tool_call waits here until the
// previous call on that tab finished (after_tool_call releases it).
// Until an after_tool_call has been observed for a camofox tool, a lock only
// lives burstMs, so a missing after-hook can never stall sequential calls.
// ---------------------------------------------------------------------------
export class TabSerializer {
  constructor(opts = {}) {
    this.waitMs = opts.waitMs || 12000;
    this.holdMs = opts.holdMs || 45000;
    this.burstMs = opts.burstMs || 1500;
    this.now = opts.now || (() => Date.now());
    this.afterSeen = false;
    this.locks = new Map(); // key -> {id, toolName, at, waiters: []}
  }

  static keyFor(agent, params) {
    const tabId = params && typeof params.tabId === "string" ? params.tabId : "";
    return agent && tabId ? agent + "|" + tabId : null;
  }

  _ttl() {
    return this.afterSeen ? this.holdMs : this.burstMs;
  }

  _live(key) {
    const l = this.locks.get(key);
    if (!l) return null;
    if (this.now() - l.at >= this._ttl()) {
      this._drop(key, l);
      return null;
    }
    return l;
  }

  _drop(key, l) {
    if (this.locks.get(key) === l) this.locks.delete(key);
    for (const w of l.waiters.splice(0)) w();
  }

  // Resolves {ok:true, waitedMs} once the caller holds the tab, or
  // {ok:false, busyMs} when the tab stayed busy for waitMs.
  async acquire(key, id, toolName) {
    const start = this.now();
    for (;;) {
      const l = this._live(key);
      if (!l) {
        this.locks.set(key, { id, toolName, at: this.now(), waiters: [] });
        return { ok: true, waitedMs: this.now() - start };
      }
      const left = this.waitMs - (this.now() - start);
      if (left <= 0) return { ok: false, busyMs: this.now() - l.at };
      const untilExpiry = Math.max(1, this._ttl() - (this.now() - l.at));
      await new Promise((resolve) => {
        const t = setTimeout(resolve, Math.min(left, untilExpiry));
        l.waiters.push(() => {
          clearTimeout(t);
          resolve();
        });
      });
    }
  }

  // Release the lock this call holds (by id; falls back to key + toolName
  // when the runtime gave no toolCallId).
  release(key, id, toolName) {
    this.afterSeen = true;
    const l = key ? this.locks.get(key) : null;
    if (!l) return false;
    if ((id && l.id === id) || (!id && l.toolName === toolName)) {
      this._drop(key, l);
      return true;
    }
    return false;
  }
}

export const BLOCK_TAB_BUSY =
  "Another camofox action on this tab is still running. Wait for its result, then send this call again. " +
  "Send only ONE camofox call per tab per message (never navigate + snapshot or click + navigate together).";

// Auto live-view: only for a viewer's own private chat with the agent, at most
// once per cooldown. sessionKey looks like agent:<id>:telegram:direct:<peer>.
export function autoLiveViewTarget(viewers, agent, sessionKey) {
  const m = /^agent:([^:]+):telegram:direct:([0-9]+)$/.exec(String(sessionKey || ""));
  if (!m || m[1] !== agent) return null;
  const v = viewers.get(m[2]);
  return v && v.agents.includes(agent) ? v : null;
}

export class Cooldown {
  constructor(ms, now) {
    this.ms = ms;
    this.now = now || (() => Date.now());
    this.last = new Map();
  }
  take(key) {
    const t = this.now();
    const prev = this.last.get(key);
    if (prev !== undefined && t - prev < this.ms) return false;
    this.last.set(key, t);
    return true;
  }
}
