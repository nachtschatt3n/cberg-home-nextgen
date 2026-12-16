// Run: node --test kubernetes/apps/ai/openclaw/app/browser-view/test/
import test from "node:test";
import assert from "node:assert/strict";
import { TabSerializer, autoLiveViewTarget, Cooldown, resolveViewers } from "../lib.js";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

test("keyFor needs agent and tabId", () => {
  assert.equal(TabSerializer.keyFor("main", { tabId: "t1" }), "main|t1");
  assert.equal(TabSerializer.keyFor("main", { url: "x" }), null);
  assert.equal(TabSerializer.keyFor(null, { tabId: "t1" }), null);
});

test("second call on the same tab waits for release (after hook seen)", async () => {
  const s = new TabSerializer({ waitMs: 2000, holdMs: 5000, burstMs: 100 });
  s.afterSeen = true;
  assert.equal((await s.acquire("a|t", "c1", "camofox_navigate")).ok, true);
  let second = null;
  const p = s.acquire("a|t", "c2", "camofox_snapshot").then((r) => (second = r));
  await sleep(150);
  assert.equal(second, null, "must still wait: burstMs does not apply once after hook was seen");
  assert.equal(s.release("a|t", "c1", "camofox_navigate"), true);
  await p;
  assert.equal(second.ok, true);
  assert.equal(s.locks.get("a|t").id, "c2");
});

test("different tabs do not block each other", async () => {
  const s = new TabSerializer({ waitMs: 200 });
  s.afterSeen = true;
  await s.acquire("a|t1", "c1", "camofox_navigate");
  const r = await s.acquire("a|t2", "c2", "camofox_navigate");
  assert.equal(r.ok, true);
  assert.ok(r.waitedMs < 50);
});

test("busy tab past waitMs is refused, not run in parallel", async () => {
  const s = new TabSerializer({ waitMs: 120, holdMs: 5000 });
  s.afterSeen = true;
  await s.acquire("a|t", "c1", "camofox_click");
  const r = await s.acquire("a|t", "c2", "camofox_navigate");
  assert.equal(r.ok, false);
});

test("without an after hook a lock only lives burstMs", async () => {
  const s = new TabSerializer({ waitMs: 2000, holdMs: 60000, burstMs: 80 });
  await s.acquire("a|t", "c1", "camofox_navigate");
  const r = await s.acquire("a|t", "c2", "camofox_snapshot");
  assert.equal(r.ok, true);
  assert.ok(r.waitedMs >= 60 && r.waitedMs < 1000, "waited " + r.waitedMs);
});

test("release without toolCallId matches by tool name only", async () => {
  const s = new TabSerializer();
  await s.acquire("a|t", null, "camofox_navigate");
  assert.equal(s.release("a|t", null, "camofox_snapshot"), false);
  assert.equal(s.release("a|t", null, "camofox_navigate"), true);
  assert.equal(s.locks.size, 0);
});

test("auto live view only in the viewer's own DM with that agent", () => {
  const viewers = resolveViewers([{ name: "m", telegramIdEnv: "X", agents: ["main"] }], { X: "111" });
  assert.equal(autoLiveViewTarget(viewers, "main", "agent:main:telegram:direct:111").name, "m");
  assert.equal(autoLiveViewTarget(viewers, "main", "agent:main:telegram:direct:222"), null);
  assert.equal(autoLiveViewTarget(viewers, "main", "agent:main:telegram:group:-100"), null);
  assert.equal(autoLiveViewTarget(viewers, "main", "agent:main:cron:abc"), null);
  assert.equal(autoLiveViewTarget(viewers, "juno-andrea", "agent:juno-andrea:telegram:direct:111"), null);
});

test("cooldown", () => {
  let t = 0;
  const c = new Cooldown(1000, () => t);
  assert.equal(c.take("main"), true);
  t = 500;
  assert.equal(c.take("main"), false);
  t = 1500;
  assert.equal(c.take("main"), true);
});
