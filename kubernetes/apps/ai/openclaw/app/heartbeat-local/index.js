// heartbeat-local: keep heartbeat runs on the LOCAL model only (operator rule
// 2026-12-12). agents.defaults.heartbeat.model is a plain model override, and
// "provider and model overrides alone leave configured fallbacks available"
// (docs/concepts/model-failover.md), so a gemma failure would otherwise walk
// the agent's paid chain (Haiku/Sonnet). Returning fallbacksOverride: [] makes
// the heartbeat run strict: it fails (and is retried next tick) instead.
// No dollar-brace sequences in this file (Flux substitution).
export default function register(api) {
  const log = api.logger || console;
  let pinned = 0;
  api.on(
    "before_model_resolve",
    (event, ctx) => {
      if (!ctx || ctx.trigger !== "heartbeat") return undefined;
      pinned += 1;
      if (pinned <= 3 || pinned % 50 === 0) {
        log.info && log.info("heartbeat-local: pinned heartbeat run to its local model, no fallbacks (agent " + (ctx.agentId || "?") + ", count " + pinned + ")");
      }
      return { fallbacksOverride: [] };
    },
    { priority: 100 },
  );
  log.info && log.info("heartbeat-local: loaded");
}
