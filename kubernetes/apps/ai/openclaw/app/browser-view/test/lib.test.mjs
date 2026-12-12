// Run: node --test kubernetes/apps/ai/openclaw/app/browser-view/test/
import test from "node:test";
import assert from "node:assert/strict";
import { verifyInitData, signInitData, resolveViewers, viewersForAgent, ViewerHub, pickTab } from "../lib.js";

const TOKEN = "123456:TEST-token-not-real";
const OTHER = "999999:other-bot-token";
const now = 1_800_000_000;
const user = { id: 4242, first_name: "T" };

test("valid initData verifies and yields the user id", () => {
  const d = signInitData({ auth_date: String(now - 10), query_id: "q", user }, TOKEN);
  const v = verifyInitData(d, [OTHER, TOKEN], { nowSec: now });
  assert.equal(v.ok, true);
  assert.equal(v.userId, "4242");
  assert.equal(v.tokenIndex, 1);
});

test("tampered user is rejected", () => {
  const d = signInitData({ auth_date: String(now), user }, TOKEN).replace("4242", "4243");
  assert.equal(verifyInitData(d, [TOKEN], { nowSec: now }).reason, "bad signature");
});

test("wrong bot token is rejected", () => {
  const d = signInitData({ auth_date: String(now), user }, TOKEN);
  assert.equal(verifyInitData(d, [OTHER], { nowSec: now }).ok, false);
});

test("stale and future auth_date are rejected", () => {
  const old = signInitData({ auth_date: String(now - 3601), user }, TOKEN);
  assert.equal(verifyInitData(old, [TOKEN], { nowSec: now }).reason, "stale auth_date");
  const fut = signInitData({ auth_date: String(now + 3600), user }, TOKEN);
  assert.equal(verifyInitData(fut, [TOKEN], { nowSec: now }).reason, "auth_date in the future");
});

test("missing hash / garbage is rejected", () => {
  assert.equal(verifyInitData("", [TOKEN]).ok, false);
  assert.equal(verifyInitData("user=%7B%7D&auth_date=1", [TOKEN]).ok, false);
  assert.equal(verifyInitData(undefined, [TOKEN]).ok, false);
});

test("signature field is tolerated in either data-check-string variant", () => {
  // Variant A: signature included in the HMAC input (what Telegram does today).
  const a = signInitData({ auth_date: String(now), user, signature: "abc" }, TOKEN);
  assert.equal(verifyInitData(a, [TOKEN], { nowSec: now }).ok, true);
  // Variant B: hash computed without signature, signature appended afterwards.
  const b = signInitData({ auth_date: String(now), user }, TOKEN) + "&signature=abc";
  assert.equal(verifyInitData(b, [TOKEN], { nowSec: now }).ok, true);
});

test("allowlist uses env names, ignores unset ids, never wildcards", () => {
  const cfg = [
    { name: "m", telegramIdEnv: "TID_M", agents: ["main"] },
    { name: "a", telegramIdEnv: "TID_A", agents: ["juno-andrea"] },
    { name: "x", telegramIdEnv: "TID_X", agents: [] },
  ];
  const v = resolveViewers(cfg, { TID_M: "4242", TID_X: "77" });
  assert.equal(v.size, 1);
  assert.deepEqual(v.get("4242").agents, ["main"]);
  assert.equal(viewersForAgent(v, "main").length, 1);
  assert.equal(viewersForAgent(v, "juno-andrea").length, 0);
});

test("tickets are single use and expire", () => {
  let t = 0;
  const hub = new ViewerHub({ now: () => t, ticketTtlMs: 1000 });
  const tk = hub.issueTicket("4242", "main");
  const r = hub.redeem(tk);
  assert.ok(r && r.token);
  assert.equal(hub.redeem(tk), null);
  const tk2 = hub.issueTicket("4242", "main");
  t = 1001;
  assert.equal(hub.redeem(tk2), null);
});

test("one viewer per agent: a new view evicts the old one", () => {
  let t = 0;
  const hub = new ViewerHub({ now: () => t });
  const a = hub.redeem(hub.issueTicket("4242", "main"));
  const b = hub.redeem(hub.issueTicket("4242", "main"));
  assert.equal(b.evicted, true);
  assert.equal(hub.get(a.token), null);
  assert.equal(hub.get(b.token).agent, "main");
});

test("views expire when idle", () => {
  let t = 0;
  const hub = new ViewerHub({ now: () => t, viewIdleMs: 100 });
  const a = hub.redeem(hub.issueTicket("4242", "main"));
  t = 50; assert.ok(hub.get(a.token));
  t = 200; assert.equal(hub.get(a.token), null);
});

test("pickTab prefers the chosen tab, else the newest", () => {
  const tabs = [{ tabId: "a" }, { tabId: "b" }];
  assert.equal(pickTab(tabs, "a").tabId, "a");
  assert.equal(pickTab(tabs, "gone").tabId, "b");
  assert.equal(pickTab([], null), null);
});
