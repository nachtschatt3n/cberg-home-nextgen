// voice-warmup pure logic (unit-tested with node --test, see test/).
// No dollar-brace sequences in this file (Flux substitution).

// "HH:MM" -> minutes after midnight. Throws on garbage so a typo cannot open
// the window silently.
export function parseHHMM(s) {
  const m = /^([01][0-9]|2[0-3]):([0-5][0-9])$/.exec(String(s || ""));
  if (!m) throw new Error("bad HH:MM: " + s);
  return Number(m[1]) * 60 + Number(m[2]);
}

// Minutes after local midnight in an IANA time zone (DST-correct via Intl).
export function localMinutes(date, timeZone) {
  const parts = new Intl.DateTimeFormat("en-GB", { timeZone, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).formatToParts(date);
  const h = Number(parts.find((p) => p.type === "hour").value);
  const mi = Number(parts.find((p) => p.type === "minute").value);
  return h * 60 + mi;
}

// Window is [start, end): 06:30 is inside, 22:30 is outside. Same-day windows
// only (start < end); anything else is rejected rather than guessed.
export function inWindow(date, start, end, timeZone) {
  const s = parseHHMM(start), e = parseHHMM(end);
  if (!(s < e)) throw new Error("window must be same-day with start < end");
  const t = localMinutes(date, timeZone);
  return t >= s && t < e;
}

// Agents whose last real or synthetic turn is older than idleMs. Never returns
// anything outside the window. Unknown last activity counts as stale.
export function dueAgents({ now, agents, lastActivity, idleMs, start, end, timeZone }) {
  if (!inWindow(new Date(now), start, end, timeZone)) return [];
  return agents.filter((a) => !(lastActivity[a] > 0) || now - lastActivity[a] > idleMs);
}

// OpenAI-compatible usage -> cache numbers. cached_tokens is the cache READ;
// the cache WRITE is not reported separately, but total = prompt + completion
// + write on this endpoint (verified live: 33813 + 4 + 12818 = 46635).
export function cacheNumbers(usage) {
  const u = usage || {};
  const prompt = Number(u.prompt_tokens) || 0;
  const completion = Number(u.completion_tokens) || 0;
  const total = Number(u.total_tokens) || 0;
  const read = Number(u.prompt_tokens_details && u.prompt_tokens_details.cached_tokens) || 0;
  const write = Math.max(0, total - prompt - completion);
  return { prompt, read, write, completion };
}
