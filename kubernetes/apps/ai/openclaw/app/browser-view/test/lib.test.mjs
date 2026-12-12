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

// ---- phase 2 ----
import { ControlRegistry, toolBlockFor, pngSize, BLOCK_HUMAN, BLOCK_STOPPED } from "../lib.js";

test("control: take blocks only that agent's camofox tools", () => {
  const reg = new ControlRegistry({ now: () => 0 });
  assert.equal(reg.take("main", "4242").ok, true);
  assert.equal(toolBlockFor(reg, "main", "camofox_click").blockReason, BLOCK_HUMAN);
  assert.equal(toolBlockFor(reg, "main", "exec"), null);
  assert.equal(toolBlockFor(reg, "juno-andrea", "camofox_click"), null);
});

test("control: another viewer cannot take or hand back", () => {
  const reg = new ControlRegistry({ now: () => 0 });
  reg.take("main", "4242");
  assert.equal(reg.take("main", "9999").ok, false);
  assert.equal(reg.handback("main", "9999"), false);
  assert.equal(reg.handback("main", "4242"), true);
  assert.equal(toolBlockFor(reg, "main", "camofox_click"), null);
});

test("control: hold lapses after inactivity, touch extends, lapse callback fires", () => {
  let t = 0;
  const lapsed = [];
  const reg = new ControlRegistry({ now: () => t, holdMs: 100, onLapse: (a) => lapsed.push(a) });
  reg.take("main", "4242");
  t = 90; assert.equal(reg.touch("main", "4242"), true);
  t = 180; assert.ok(reg.status("main"));
  t = 191; assert.equal(reg.status("main"), null);
  assert.deepEqual(lapsed, ["main"]);
});

test("control: stop blocks with the stop reason until it expires", () => {
  let t = 0;
  const reg = new ControlRegistry({ now: () => t, stopMs: 100 });
  reg.take("main", "4242");
  assert.equal(reg.stop("main", "4242"), true);
  assert.equal(toolBlockFor(reg, "main", "camofox_snapshot").blockReason, BLOCK_STOPPED);
  t = 101; assert.equal(toolBlockFor(reg, "main", "camofox_snapshot"), null);
});

test("pngSize reads IHDR", () => {
  const b = Buffer.alloc(24);
  b.writeUInt32BE(0x49484452, 12); b.writeUInt32BE(1280, 16); b.writeUInt32BE(720, 20);
  assert.deepEqual(pngSize(b), { width: 1280, height: 720 });
  assert.equal(pngSize(Buffer.alloc(4)), null);
});

import { mapTap } from "../lib.js";

test("mapTap: fractions map onto the CSS viewport, not the screenshot pixels", () => {
  // screenshot 2560x1440 (DPR 2) but viewport 1280x720: centre tap -> 640,360
  assert.deepEqual(mapTap(0.5, 0.5, { width: 1280, height: 720 }), { x: 640, y: 360 });
  // edges clamp inside the viewport
  assert.deepEqual(mapTap(1, 1, { width: 1280, height: 720 }), { x: 1279, y: 719 });
  assert.deepEqual(mapTap(0, 0, { width: 1280, height: 720 }), { x: 0, y: 0 });
});
