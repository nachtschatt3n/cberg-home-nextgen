// Run: node --test kubernetes/apps/ai/openclaw/app/voice-warmup/test/
import test from "node:test";
import assert from "node:assert/strict";
import { parseHHMM, localMinutes, inWindow, dueAgents, cacheNumbers } from "../lib.js";

const TZ = "Europe/Berlin";
const W = { start: "06:30", end: "22:30", timeZone: TZ };
// Berlin is UTC+1 in December (CET), UTC+2 in July (CEST).
const at = (iso) => new Date(iso);

test("window edges in winter (CET)", () => {
  assert.equal(inWindow(at("2026-12-12T05:29:00Z"), W.start, W.end, TZ), false); // 06:29
  assert.equal(inWindow(at("2026-12-12T05:30:00Z"), W.start, W.end, TZ), true);  // 06:30
  assert.equal(inWindow(at("2026-12-12T21:29:00Z"), W.start, W.end, TZ), true);  // 22:29
  assert.equal(inWindow(at("2026-12-12T21:30:00Z"), W.start, W.end, TZ), false); // 22:30
  assert.equal(inWindow(at("2026-12-12T02:00:00Z"), W.start, W.end, TZ), false); // 03:00
});

test("window edges in summer (CEST) follow local time, not UTC", () => {
  assert.equal(inWindow(at("2026-07-01T04:29:00Z"), W.start, W.end, TZ), false); // 06:29
  assert.equal(inWindow(at("2026-07-01T04:30:00Z"), W.start, W.end, TZ), true);  // 06:30
  assert.equal(inWindow(at("2026-07-01T20:30:00Z"), W.start, W.end, TZ), false); // 22:30
});

test("never fires outside the window: sweep every minute of a day", () => {
  const day = Date.parse("2026-12-12T00:00:00+01:00");
  let fired = 0;
  for (let m = 0; m < 24 * 60; m++) {
    const now = day + m * 60000;
    const due = dueAgents({ now, agents: ["a"], lastActivity: {}, idleMs: 50 * 60000, ...W });
    const local = localMinutes(new Date(now), TZ);
    if (due.length) {
      fired++;
      assert.ok(local >= 390 && local < 1350, "fired at local minute " + local);
    }
  }
  assert.equal(fired, 1350 - 390); // every in-window minute is eligible when never warmed
});

test("idle threshold and recent real turns", () => {
  const now = Date.parse("2026-12-12T12:00:00+01:00");
  const lastActivity = { a: now - 49 * 60000, b: now - 51 * 60000 };
  assert.deepEqual(dueAgents({ now, agents: ["a", "b", "c"], lastActivity, idleMs: 50 * 60000, ...W }), ["b", "c"]);
});

test("first check after 06:30 is due (morning warm-up)", () => {
  const evening = Date.parse("2026-12-11T22:00:00+01:00");
  const morning = Date.parse("2026-12-12T06:31:00+01:00");
  assert.deepEqual(dueAgents({ now: morning, agents: ["a"], lastActivity: { a: evening }, idleMs: 50 * 60000, ...W }), ["a"]);
});

test("bad window config is rejected, not guessed", () => {
  assert.throws(() => parseHHMM("6:30"));
  assert.throws(() => inWindow(new Date(), "22:30", "06:30", TZ));
});

test("cacheNumbers derives write from totals (live sample)", () => {
  const u = { prompt_tokens: 33813, completion_tokens: 4, total_tokens: 46635, prompt_tokens_details: { cached_tokens: 33809 } };
  assert.deepEqual(cacheNumbers(u), { prompt: 33813, read: 33809, write: 12818, completion: 4 });
  assert.deepEqual(cacheNumbers(undefined), { prompt: 0, read: 0, write: 0, completion: 0 });
});
