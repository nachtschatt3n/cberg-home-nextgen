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
