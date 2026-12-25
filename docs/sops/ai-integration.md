# SOP: AI Integration

> Standard Operating Procedures for AI/ML service integration and management.
> Reference: `docs/integration.md` for endpoint reference table.
> Description: Operating and integrating Ollama-based AI endpoints for cluster applications.
> Version: `2026.12.10`
> Last Updated: `2026-12-10`
> Owner: `Platform`

---

## Description

This SOP defines how AI integrations use the Mac Mini Ollama endpoints, how to configure consuming
applications, and how to verify end-to-end connectivity and model behavior.

---

## Overview

AI inference runs on Mac Mini M4 Pro (`192.168.30.111`) with a single Ollama instance on
port 11434, using Metal Performance Shaders (MPS) for GPU acceleration.

Ports 11435 and 11436 are no longer in use — all traffic goes to 11434.

In-cluster AI services (Open WebUI, AnythingLLM, OpenClaw, etc.) connect to this external endpoint.

hermes-agent and LibreChat (both `ai`) were decommissioned on 2026-10-04 and are no longer Ollama consumers.

---

## Blueprints

N/A for dedicated Authentik-style blueprints.

Declarative source-of-truth for AI integrations is maintained in application manifests under:
- `kubernetes/apps/ai/`
- `kubernetes/apps/office/` (Paperless-ngx native AI / AFFiNE / Nextcloud)
- `kubernetes/apps/home-automation/` (Frigate AI settings, Home Assistant, n8n)

---

## Operational Instructions

1. In-cluster apps use the Ollama proxy: `http://ollama-toolfix.ai.svc.cluster.local` (add `/v1` or `/api` as the client needs). Do not point a cluster app at `192.168.30.111:11434`; that address is for the proxy itself and for hosts outside the cluster. Requests are logged per caller: `runbooks/ollama-toolfix-callers.py`.
2. Use `gemma4:26b-mlx` for all LLM tasks (chat, reasoning, vision, voice).
3. Use `nomic-embed-text:latest` for embeddings.
4. Update the target app manifest/secret in Git with endpoint + model configuration.
5. Commit and push changes to trigger Flux reconciliation.
6. Validate app logs and endpoint connectivity.

---

## Examples

### Example 1: Native Ollama API Configuration

```yaml
env:
  - name: OLLAMA_HOST
    value: "http://ollama-toolfix.ai.svc.cluster.local"
  - name: OLLAMA_MODEL
    value: "gemma4:26b-mlx"
```

### Example 2: OpenAI-Compatible Configuration

```yaml
env:
  - name: OPENAI_BASE_URL
    value: "http://ollama-toolfix.ai.svc.cluster.local/v1"
  - name: OPENAI_MODEL
    value: "gemma4:26b-mlx"
```

---

## Ollama Endpoint

| Endpoint | Port | Purpose |
|---------|------|---------|
| `http://192.168.30.111:11434` | 11434 | All AI inference |

### Models

| Model | Purpose |
|-------|---------|
| `gemma4:26b-mlx` | All LLM tasks — chat, reasoning, vision, voice. Multimodal (text + image). |
| `nomic-embed-text:latest` | Text embeddings |

**Important:** The model name in API calls must be exactly `gemma4:26b-mlx` (not `gemma4` or `gemma4:26b-mlx-instruct`).

---

## Native API Format (Preferred)

- Base URL: `http://192.168.30.111:11434/api` (no trailing slash, no `/v1`)
- Endpoints: `/api/chat`, `/api/generate`
- API key: not required for native Ollama API
- Model name: `gemma4:26b-mlx` (exact)
- Embedding model: `nomic-embed-text:latest`

Use OpenAI-compatible `/v1` endpoints only for apps that require OpenAI API format.

---

## Testing Endpoints

```bash
# Test LLM (text)
curl -X POST http://192.168.30.111:11434/api/chat \
  -H "Content-Type: application/json" \
  -d '{"model": "gemma4:26b-mlx", "messages": [{"role": "user", "content": "Hello"}], "stream": false}'

# Test embeddings
curl -X POST http://192.168.30.111:11434/api/embed \
  -H "Content-Type: application/json" \
  -d '{"model": "nomic-embed-text:latest", "input": "Hello world"}'

# List available models
curl http://192.168.30.111:11434/api/tags
```

**Expected response:** JSON with `model`, `message.content`, and timing fields.

---

## Model Management

### Pulling a New Model

SSH into Mac Mini and use Ollama CLI, or use the Ollama API:

```bash
# Pull model via API
curl http://192.168.30.111:11434/api/pull \
  -H "Content-Type: application/json" \
  -d '{"name": "gemma4:26b-mlx", "stream": false}'

# Check pull status
curl http://192.168.30.111:11434/api/tags
```

### Checking Model Status

```bash
# List models on the instance
curl -s http://192.168.30.111:11434/api/tags | python3 -c \
  "import sys, json; models = json.load(sys.stdin)['models']; [print(m['name'], m['size']) for m in models]"
```

### Deleting a Model

```bash
curl -X DELETE http://192.168.30.111:11434/api/delete \
  -H "Content-Type: application/json" \
  -d '{"name": "old-model:tag"}'
```

---

## In-Cluster AI Services

### Open WebUI (`ai/open-webui`)

Chat interface for AI models.

```bash
# Check Open WebUI is running
kubectl get pods -n ai -l app.kubernetes.io/name=open-webui

# View logs
kubectl logs -n ai -l app.kubernetes.io/name=open-webui --tail=50

# Access
# https://openwebui.${SECRET_DOMAIN}
```

**Configuration:** `kubernetes/apps/ai/open-webui/app/helmrelease.yaml`
**Endpoint:** `http://192.168.30.111:11434`

### OpenClaw (`ai/openclaw`)

AI agent platform.

```bash
kubectl get pods -n ai -l app.kubernetes.io/name=openclaw
# Access: https://openclaw.${SECRET_DOMAIN}
```

#### Model failover chain (added 2026-08-18)

Until 2026-11-08 the primary model ran through the **Codex harness on ChatGPT OAuth**, which has
two independent ways to fail (that path is now the FIRST fallback rung, and Anthropic API errors, rate limits or exhausted credit fail over to it) — both of which took *every* turn down (chat,
skills, cron dispatch) while `agents.defaults.model` carried a bare `primary`
and no fallbacks. It now degrades to the local Ollama models instead:

```jsonc
// ~/.openclaw/openclaw.json  (set declaratively by the init script in helmrelease.yaml)
"agents": { "defaults": { "model": {
  "primary":   "anthropic/claude-sonnet-5-5",       // Anthropic API key (ANTHROPIC_API_KEY env), embedded runtime; since 2026-11-08 (operator decision), openai/gpt-6.1-terra before
  "fallbacks": ["openai/gpt-6.1-terra",              // Codex harness / ChatGPT OAuth, no per-token cost
                "ollama/gemma4:26b-mlx"]                // quality tier (e2b-mlx retired 2026-10-19)
}}}
```

Schema facts (verified against the installed 2026.6.11 bundle, not guessed):

- The validator is `AgentModelSchema = union([string(), object({primary, fallbacks:
  array(string())}).strict()])` in `dist/zod-schema.agent-runtime-*.js`. The key is
  **`fallbacks` — plural, an ordered array**. Because the object is `.strict()`, a
  singular `fallback` key is **rejected** and the gateway fails config validation.
- Consumed by `resolveAgentModelFallbackValues()` (`dist/model-input-*.js`), read
  from `agents.defaults.model` in `dist/model-fallback-*.js`.
- **The harness is resolved per candidate**, so the chain legitimately switches
  from the codex plugin harness to the embedded OpenClaw runtime for the Ollama
  rungs. This is the whole point — a codex-side outage does not strand the agent.
- **Crons inherit the chain even though they pin a model.** A cron payload model
  sets `modelOverrideSource="auto"`, which is explicitly *not* the `return []`
  branch in `resolveEffectiveModelFallbacks` (`dist/agent-scope-*.js`); it falls
  through to `defaultFallbacks`. So the morning briefing and the sweep cron are
  covered.
- Changing `fallbacks` is **hot-reloaded** — no pod roll needed. Watch for
  `[reload] config hot reload applied (agents.defaults.model.fallbacks)`.
- Only models that are BOTH in `models.providers.ollama.models[]` AND pulled on
  the Mac mini are valid rungs. `gemma4:e2b` / `gemma4:e2b-mlx` are retired
  (operator removed all e2b use 2026-10-19); a dead rung only burns a retry.

The init script sets `model.primary` unconditionally from `OPENCLAW_DEFAULT_MODEL`
on every boot but never touched `fallbacks`, so the chain is now written there too
— a PVC rebuild cannot silently lose it.

##### Which codex failure mode am I in?

Both present as "the agent answers nothing", so check auth **before** blaming the
quota — the ChatGPT *app* quota is separate from the Codex CLI quota:

```bash
OC=$(kubectl -n ai get pod -l app.kubernetes.io/instance=openclaw -o jsonpath='{.items[0].metadata.name}')
kubectl -n ai exec "$OC" -c app -- codex login status
```

| Signal | Mode 1 — OAuth refresh drift | Mode 2 — subscription quota |
|---|---|---|
| `codex login status` | NOT logged in / errors | `Logged in using ChatGPT` |
| Dispatch error | `No API key for provider openai` | `You've reached your Codex subscription usage limit. Next reset in N days` |
| Classified reason | `auth` / `auth_permanent` | `rate_limit` |
| Fix | operator must re-login in a browser: `kubectl exec -it -n ai deploy/openclaw -c app -- codex login --device-auth` | none — wait for the reset |
| Self-heals? | No | **Yes** |

`rate_limit` is a cooldown-probeable reason (`shouldAllowCooldownProbeForReason`
in `dist/model-fallback-*.js`), so the primary is periodically re-probed and
traffic returns to codex automatically once quota resets. **No manual revert is
required after a quota window** — the chain is permanent config, not a temporary
model switch.

Confirm a failover actually happened (rather than a silent total failure):

```bash
kubectl -n ai logs "$OC" -c app --tail=400 | grep "model-fallback/decision"
# healthy degrade looks like:
#   decision=candidate_failed  requested=openai/gpt-6.1-terra reason=rate_limit next=ollama/gemma4:26b-mlx
#   decision=candidate_succeeded requested=openai/gpt-6.1-terra candidate=ollama/gemma4:26b-mlx
# "next=none" means NO fallbacks are configured — the chain is missing.
```

**Voice / TTS:** `say.py` uses the in-cluster **Phonon TTS** (`ai/phonon-tts`,
OpenAI-compatible, CPU, German voice **Anton** on `:8000`, English **Juniper** on
`:8001`) as the **only** provider since 2026-12-03; see `docs/sops/phonon-tts.md`.
It replaced the Mac mini Qwen3-TTS (mlx-audio, `192.168.30.111:8000`), which stays
untouched as a manual fallback for a few weeks. ElevenLabs was removed on
2026-08-18 (operator decision): it was metered, effectively unused (318 of 59k
chars), and its budget guard silently refused a 4366-char morning briefing so no
voice note was sent at all. The base URL comes from the `OPENCLAW_TTS_FALLBACK_URL`
key (name is legacy, from when Qwen3 was the fallback) in the `openclaw-secret`
SOPS secret (Service `phonon-tts` in `ai`, port 8000, path `/v1`) and the voice name
from the env `OPENCLAW_TTS_VOICE=Anton` (helmrelease). Phonon returns WAV,
converted to OGG/Opus via ffmpeg: the `sendVoice` flow is unchanged. Synthesis
runs at ~0.2x real time (a 1200-char chunk in ~15 s versus ~58 s on Qwen3).

Phonon takes a catalog voice NAME; the old Qwen "design prompt" voice gets an
HTTP 400. `say` still sends `seed`/`temperature` and the pinned chunking (1200
chars) and dead-air guard; the server ignores the former and the guard is
harmless. (Historical note: Qwen3-TTS was a VoiceDesign model, so `voice` + `seed`
had to be pinned or every chunk of a briefing got a different voice.) With no
cloud fallback left, the `openclaw-probe` CronJob treats an unreachable TTS
server as **critical** (`OpenClawVoiceProviderDown`).

**HA Assist fallback (conversation agent):** The gateway's OpenAI-compatible
`/v1/chat/completions` endpoint is enabled (config-guard block in
`kubernetes/apps/ai/openclaw/app/helmrelease.yaml`). Home Assistant Assist
(`custom_conversation`) POSTs to it as its fallback conversation agent; the
OpenAI `model` field selects an OpenClaw AGENT (`openclaw` = default,
`openclaw/<agentId>`), not a provider model.

- **Security:** this endpoint grants full operator access to the gateway.
  Bearer auth = the gateway token; it is reachable in-cluster/LAN only and
  must **never** be exposed publicly. Concretely, post-`ad1ea7c2`: give it no
  HTTPRoute parented to `envoy-external`. "No Ingress" is no longer a
  meaningful guard — zero Ingress objects and no controller exist, so the
  Gateway parent is the only thing that decides internal vs. internet.
- **HA voice agents (2026-11-18):** Assist uses `openclaw/voice-mathias`,
  `openclaw/voice-andrea` and `openclaw/household`. The two `voice-*` agents
  are HTTP-only twins of `main` / `juno-andrea`: **same workspace** (AGENTS.md
  VOICE MODE, MEMORY.md, memory/, skills shared), own agentDir/sessions,
  **no bindings**. All three run `anthropic/claude-haiku-5-5` with per-agent
  `thinkingDefault: "off"` (fallbacks Sonnet 5.5, then local gemma), set by the
  config-guard `famManaged` block. Telegram/Discord stay on `main` /
  `juno-andrea` (Sonnet 5.5, global thinking `low`); the shared
  `agents.defaults.models['anthropic/claude-haiku-5-5']` entry is deliberately
  untouched so Telegram's Haiku fallback rung keeps thinking on.
  Why not a per-request override: the gateway only takes a backend model via
  the `x-openclaw-model` header (the `model` body field selects an agent), and
  HA `custom_conversation` 1.7.0 cannot send custom headers;
  `channels.modelByChannel` never matches the HTTP path (`webchat` is not a
  deliverable channel).
  **Live token streaming (2026-11-18):** the voice agents' primary is
  `anthropic-voice/claude-haiku-5-5`, a provider alias on the same
  `api.anthropic.com` + `ANTHROPIC_API_KEY` env. Upstream `@openclaw/ai`
  buffers every Claude 5-family reply until `message_stop` (refusal
  contract). The init script's idempotent `VOICE-STREAM PATCH` (v6 since 2026-11-29, marker
  `oc-voice-stream-v6`) replaces that buffer ONLY for provider
  `anthropic-voice` + `claude-haiku-5-5` with a per-message "narration gate":
  text in a model message is held until the message either starts a tool
  call (held text is dropped and blanked in the stored message, so Haiku's
  pre-tool narration is never spoken or kept) or ends (released in one
  burst). Both transport files; boot log (init container
  `install-openclaw`): `voice-stream patch: N file(s) patched`, or a WARN and
  an unpatched boot if upstream changed. Every `anthropic/*` ref, incl.
  Telegram's Sonnet primary and Haiku fallback rung, keeps the upstream
  buffer. Accepted tradeoffs for voice: no spoken filler, each answer
  message arrives in one burst at its end, the alias gets no implicit
  Anthropic beta headers and no server-side tool clearing. VOICE MODE v5.2
  lives in the PVC AGENTS.md files (PVC-owned; the `workspace-agents*.md`
  configmap keys are first-boot copies of the same block).
  **Narration scrub (gate v3, marker `oc-voice-stream-v3`, 2026-11-18):** the
  gate only drops PRE-TOOL text; a final message can still open with meta
  narration (household: "The NPR stream is playing ..., and the user asked
  for "another one", which I read as another joke. I'll give a joke instead
  ...\n\nHere's another one: ..."). On flush (no tool call) v3 drops LEADING
  sentences that talk about "the user"/"der Nutzer", "voice mode", "I read
  that as", "I'll answer in ..." plus an "I'll ..." plan sentence right after
  one; at least one sentence is always kept and mid-answer text is never
  touched. `output.content` and the held `text_delta`/`text_end` are
  rewritten together. Same model scope as v2 (all three HA voice agents,
  never Telegram). VOICE MODE v5.5 adds the matching prompt rules (no
  third-person narration; device/media state only if read this turn, and a
  media player is "playing" only when its state is `playing`; no sensor
  timestamps unless asked). Household also gets "chat follow-ups need no
  tools".
  **Narration scrub v4 (marker `oc-voice-stream-v4`, 2026-11-20):** v3
  stopped at the first unrecognised sentence, so voice-andrea's "English,
  since the question is in English. This is a voice-mode turn (Home
  Assistant), so I answer directly in plain spoken sentences. ..." was
  spoken in full. v4 (same gate, same streaming, only the scrub function
  changed): (a) STRONG self-talk about language choice, voice mode, tools or
  instructions ("question is in English", "Deutsch, weil ...", "voice-mode",
  "plain spoken", "I answer directly", "per my instructions", "tool call",
  "I don't have a timer tool", ...) is dropped WHEREVER it appears; (b)
  third-person narration ("the user ...", "I read that as") in the first 3
  sentences cuts everything before it; (c) the v3 leading meta/plan run is
  dropped after that; (d) if nothing else is left, "Sorry, I didn't catch
  that." / "Das habe ich nicht verstanden." is spoken instead (never empty:
  empty output triggers failover). Answers without meta pass byte-identical.
  Offline suite (27 cases: 13 leak/meta incl. the kitchen leak, 14 legit
  incl. "user manual", "English muffins", "In English it is called ...",
  recipe "instructions on the box", the TIMERS reply) passes 27/27; v3 passed
  15/27 (all legit + the v3 household case). The init revert regex now
  rewinds a surviving v2 OR v3 line (multi-line) before applying v4.
  **Grill (2026-11-18):** `ha grill` (ha.py) returns one interpreted summary:
  Otto Wilde G32 -> BLE -> ESPHome ESP32 display bridge (`g32_display_bt_*`)
  -> Wi-Fi -> HA; `yard_otto_wilde_bbq_*` is only the Shelly plug; gas left =
  NET (`sensor.gas_bottle_gas_remaining` / `_fill`), the GasBuddy value on the
  grill is GROSS (minus `input_number.gas_bottle_tare`); probe 1500 =
  unplugged. `ha find grill|bbq|esp32|gas...` matches the G32/gas entities and
  hints at `ha grill`. Juno's AGENTS.md routing bullet carries the same map.
  **Startup-retry patch (2026-11-18):** at gateway start the first agent to
  publish its model runtime while a plugin/config publication lands can fail
  with "prepared model runtime publication was superseded" / "owner is stale
  after config publication"; upstream retries only its own
  `AgentDatabaseStartupSupersededError`, so that agent stayed "agent database
  remains degraded" (household -> every HA household request HTTP 500). The
  init script's `STARTUP-RETRY PATCH` (marker `oc-startup-retry`) retries
  those two messages too (1/2/3 s back-off). Boot log (init container
  `install-openclaw`): `startup-retry patch: 1 file(s) patched`.
  Rollback: delete the block (one pod roll).
  **voice-handoff v2 (2026-11-18):** VOICE MODE v5.4.2 (first bullet) tells
  `voice-mathias` / `voice-andrea` to hand long requests (mail, bookings,
  travel, calendar changes, more than about two lookups) off instead of
  doing them: `voice-handoff start` records a one-time id (3 h) and prints
  the person's Telegram DM session key (`agent:main|juno-andrea:telegram:
  direct:<id>`) plus a ready-made message; the twin sends it with its
  `sessions_send` tool (`timeoutSeconds: 0`) and answers at once "...and get
  back to you on Telegram". The full agent does the task in that Telegram
  conversation, delivers the result with its `message` tool, then runs
  `voice-handoff report --id <id>`, which POSTs `{"person","message"}` to
  `$HASS_URL/api/webhook/$HA_VOICE_WEBHOOK_ID` (key in `openclaw-secret`,
  SOPS) only for a valid unused id, so normal Telegram chats can never
  trigger a spoken report. Home Assistant decides whether to speak (person
  home and alone in the room, 07:00-22:30). The twins may `sessions_send`
  only to their person's agent (`tools.agentToAgent.send`). Household never
  hands off. Why not `openclaw agent` from the script: OpenClaw refuses
  gateway `agent`/send RPCs from an agent's exec (`OPENCLAW_SHELL=exec`,
  "would lose inter-session attribution"); never strip that marker.
  State: `~/clawd/state/voice-handoff/<id>.json`; `voice-handoff status`. HA's custom_conversation `max_tokens` must be well above 300: it is a
  per-model-call cap, and 300 truncates tool calls ("Provider completed
  stream with an incomplete tool call").
  **familyha (2026-11-18):** household controls the house through a fourth
  family-mcp server, `familyha` (tools `familyha__list_entities`, `get_state`,
  `control`, `list_items`, `camera_snapshot`, `calendar_events`, `weather`). It REUSES
  OpenClaw's existing HA token (`HASS_TOKEN`, an owner/admin user; captured
  inside family-mcp before its env scrub, never returned), so all protection
  is enforced in code (`FamilyHA` in family-mcp.py): an HTTP method+path
  allow-list, a (domain, service) allow-list with per-field validators, and
  entity lists. Allowed: lights, blinds (device_class blind/shade/shutter/
  curtain; open/close/stop only, so HA's window-safety automations apply),
  media players + Music Assistant play_media, the two shared shopping lists,
  timers, 7 room thermostats (5-28 C), scenes, household calendars (read),
  cameras (read + snapshot to the agent only + show on a display via the
  three `esphome.*_home_show_camera` actions), and automation trigger/turn_on/
  turn_off except a pattern deny list (safety, water/valve/leak/irrigation,
  vacation/away/alarm/alert, heater/pellet/dust fan, watchdogs/guards, voice,
  ...; trigger always keeps the automation's conditions). Denied: locks,
  alarm, garage/gate/door covers, camera control, valves, sirens, switches,
  scripts, homeassistant/config/restart and everything not listed; the kids'
  room cameras are hidden. Household has no messaging tool, so snapshots
  cannot leave the conversation.
  **Post-restart check (always; a pod roll takes about 10 minutes, so wait
  for Ready first):** `openclaw/household` answers HTTP 200, the
  gateway log `/tmp/openclaw/openclaw-<date>.log` has no "agent database
  remains degraded" and no `AgentDatabaseAdmissionError`, and both
  `oc-voice-stream-v6` and `oc-startup-retry` markers are present.
  Rollback: remove the patch block and set `famVoiceModel.primary` back to
  `anthropic/claude-haiku-5-5` (one pod roll; npm reinstall restores the
  pristine files).
  **Voice latency v5.6 (2026-11-20):** VOICE MODE gains (1) HOUSE COMMANDS:
  Juno twins act with ONE `ha call` (exact forms in the bullet and in the
  home-assistant skill's "Voice" section, no `--json`) and NEVER verify with
  `ha state` / `sleep`; household acts with one `familyha__control` and never
  re-reads; (2) FRAGMENTS: a 1-2 word input with no request gets only "Hm?" /
  "Ja?" (an empty reply was not used: OpenClaw treats empty assistant output
  as a failover case); (3) household LOOKUPS name the exact `dispatch_action`
  ids + args (`familycal__list_events`, `meals__get_meal_plan`,
  `familyha__weather`, `familyha__list_entities`, `familyha__control`) so it
  skips tool_search/tool_describe. Tool Search itself can only be switched
  globally (`tools.toolSearch`, no per-agent key in 2026.11.1), so it stays on.
  `familyha__weather` is new: read-only `weather.forecast_home` state + the
  `weather.get_forecasts` (daily) response. The AGENTS.md files are PVC-owned,
  so the same edits were also applied in-pod (`.bak-pre-v56-latency-*`), and
  main's AGENTS.md lost a stale duplicate of the doctor's TOOLS.md migration
  (it was 42.3K > `bootstrapMaxChars` 40K, i.e. truncated). Cause of the
  duplicate: init re-seeds TOOLS.md every boot and `doctor --fix` inserts a
  new copy whenever workspace-tools.md changed; recheck after edits to it.
  **TIMERS v5.7 (2026-11-20):** kitchen "Set timer 15 minutes." / "Set second
  timer for 2 minutes." missed HA's strict local timer grammar (no "for"),
  fell through to voice-andrea, which had no timer tool, created one-shot
  `automations` (cron) jobs instead and said "Your 15-minute timer is set".
  The jobs fired, but a scheduled `announce` to an HTTP voice session has no
  channel (`delivery.channel=last` unresolved, `cron runs` still says
  "delivered"), so nothing was ever heard. Fixes: HA custom sentences now
  match those phrasings locally (ha-agent lane), and VOICE MODE v5.7 (all
  three voice AGENTS.md, PVC + `workspace-agents*.md` first-boot keys,
  `.bak-pre-v57-20261120` in-pod) adds a TIMERS bullet + reminder line: no
  device-timer tool, never say a timer is set, never schedule a job/cron/
  reminder as a substitute, answer only with the phrase to say ("Say: set a
  timer for fifteen minutes." / "Sag: Timer fünfzehn Minuten."). Household
  may still start/read existing HA `timer.*` helpers by name via familyha.
  main/voice-mathias AGENTS.md is now ~37.1K of the 40K `bootstrapMaxChars`.
  (Superseded 2026-12-10: the "device_id / client tools" route is not
  needed. Home Assistant 2026.12 keeps voice timers in per-satellite
  `timer_list` entities, which the `ha timer` verb of TIMERS v7.0 uses; see
  "Reply gate v10.2 + TIMERS v7.0" below.)
  **Listen loop fix: VOICE MODE v5.8 + scrub v5 (2026-11-23):** a TV false
  wake on the TECHO5 Shows ("Scharfe Schere.", "We don't hold it in
  shred.") got the v5.6 FRAGMENTS reply "Hm?" / "Ja?". HA core's
  `ChatLog.continue_conversation` returns True whenever the last assistant
  message ends in `?` / `;` / U+037E / U+FF1F, and custom_conversation passes
  that through, so the satellite reopened the mic, heard more TV and looped
  for about 6 minutes (living room, then kitchen). OpenClaw never sets the
  flag itself. Two layers now prevent it:
  (1) VOICE MODE v5.8 (all three voice AGENTS.md on the PVC, in-pod backups
  `.bak-pre-v58-*`, plus the `workspace-agents*.md` first-boot keys):
  fragment, garbled or not-for-me input gets only "Hm." (no question mark);
  STOP ("stop", "Stopp", "halt", "Hey Jarvis, stop") gets only "Okay.";
  COOKING STEPS are never recited from memory (an invented "Schritt 2 ..."
  was seen) and only "Sag: nächster Schritt." / "Say: next step." is given,
  because the Show's HA automations handle recipe steps.
  (2) scrub v5 (marker `oc-voice-stream-v5`), a hard guarantee: a reply of
  3 words or fewer that ends in `?` `;` U+037E U+FF1F U+FF1B gets the mark
  replaced by "." ("Hm?" -> "Hm.", "Wie bitte?" -> "Wie bitte."). Longer
  clarifying questions ("Welches Gericht meinst du?") keep the "?" and still
  reopen the mic on purpose. LEAD also catches "The request is ..." / "Die
  Anfrage ist ..." narration ("The request is to show ingredients, but
  there is no clear recipe in context."). Offline suite: 22/22 (v5 cases,
  legit questions, v4 regressions). The revert regex now rewinds a v2/v3/v4
  line. Rollback: AGENTS.md from the backups; scrub back to v4 = revert the
  commit (one pod roll).
  **Named timers: VOICE MODE v5.9 (2026-11-28):** a named timer request that
  missed HA's local grammar ("Set Turkey leg timer to seven hours.") fell
  through to OpenClaw, which replied with a long explanation and a phrase
  that dropped the name ("... you could say: set a timer for seven hours."),
  so the user set an unnamed timer. The v5.9 TIMERS bullet + reminder line:
  for any timer request (start/cancel/pause/status), ONE short sentence with
  the HA phrase, keeping name and duration, in the request's language, no
  "?" and no explanation. Paired EN/DE examples ("Say: set a timer for seven
  hours named turkey leg." / "Sag: Stelle einen Timer für sieben Stunden
  namens Putenkeule.", cancel "Sag: Stoppe den Putenkeule Timer.") because
  Haiku copied a lone English example verbatim for German input. Applied
  in-pod to all three voice AGENTS.md (backups `.bak-pre-v59-20261128`) and
  to the `workspace-agents*.md` first-boot keys. AGENTS.md is re-read on each
  turn, so no restart is needed. Verified on household, voice-andrea and
  voice-mathias with 6 EN/DE start/cancel/status cases. main/voice-mathias
  AGENTS.md is now about 38.4K of the 40K `bootstrapMaxChars`.
  **Bare "add X": VOICE MODE v5.10 + scrub v6 (2026-11-29):** after "Play
  Muse." / "Play Hysteria.", "Add plug in baby to the. Library list." fell
  through to OpenClaw, which ran `shoplist add` and put the song on the
  shopping list. HA's new queue automation only matches "to the queue",
  "queue ..." or "play ... next". The v5.10 ADD WITHOUT A LIST bullet +
  reminder line: "add milk (and eggs)" / "füge Milch hinzu" / "Milch
  hinzufügen" with no list named goes to the shopping list
  (the HA shopping-list todo entity, `shoplist`'s default: `shoplist add` on main/juno-andrea,
  `familyha__control` todo.add_item on household; never Mealie). A song,
  album, artist or band (likely after music turns), or "library/queue/
  playlist" in the request: add nothing, reply ONLY "Say: add Plug in Baby
  to the queue." / "Sag: Füge Plug in Baby zur Warteschlange hinzu.". An
  ambiguous one-word title ("Füge Hysteria hinzu.") still lands on the
  shopping list by design; say "... to the queue" for music. Applied in-pod
  to all three voice AGENTS.md (backups `.bak-pre-v510-20261128`) and to the
  `workspace-agents*.md` first-boot keys; main/voice-mathias is now about
  39.4K of the 40K `bootstrapMaxChars` (next rule must remove something).
  Live music-only tests: 42 turns on the three agents, no list writes for
  clearly named songs; about 1 in 5 replies spoke reasoning before the
  phrase ("This is a song, so per the voice rules I add nothing ...\n\nSay:
  ..."), and German input was sometimes answered with "Say:". Hence scrub v6
  (marker `oc-voice-stream-v6`, step (g)): when the reply's LAST line is a
  "Say: ..." / "Sag: ..." phrase, only that line is spoken; replies that
  already start with it pass unchanged. Offline: 14/14 (5 leaked v5.10
  replies, timer phrases, normal answers, "Hm?" tail, v3 lead case).
  Rollback: AGENTS.md from the backups; scrub back to v5 = revert the commit
  (one pod roll).
  **Front door: VOICE MODE v5.11 + unlock gate (2026-11-29):** unlocking
  `lock.door_lock` by voice works ONLY through the two personal agent pairs
  (`main`/`voice-mathias`, `juno-andrea`/`voice-andrea`); presence routing
  picks the agent per Show, not voice identity. Locking is allowed for all three agents.
  (1) household: `familyha` (FamilyHA in family-mcp.py) allows only
  `lock.lock` on `lock.door_lock` (the (domain, service) allow-list and the
  HTTP allow-list both lack unlock/open, refused before any request); scenes
  that set a lock and automations matching unlock/door lock/nuki/Haustür are
  refused too. Household has no exec, so `ha`, mcporter and curl are out of
  reach. Prompt: any unlock request gets ONLY "I can't unlock the door from
  here." / "Die Haustür kann ich hier nicht aufschließen.". (2) personal
  agents: `ha call lock.unlock|lock.open` is refused (exit 3). `ha unlock
  --lang de|en` records a one-shot request (3 min,
  `~/.openclaw/state/unlock-gate/<person>.json`) and prints "Unlock the
  front door. Say yes to confirm?" / "Haustür aufschließen. Sag ja zum
  Bestätigen?". This is the ONE allowed voice reply ending in "?" (HA's
  `continue_conversation` reopens the mic; 6-8 words, so scrub v5 keeps the
  "?"). `ha unlock --yes` then unlocks only if the caller's cwd is `~/clawd`
  or `~/clawd-juno-andrea`, the request is fresh, and the NEWEST user message
  in that person's agent DBs (`transcript_events`, read-only, < 2 min) is a
  clear yes whose preceding assistant reply was that question (HA folds the
  history into the current prompt after `[Current message - respond to
  this]`; for chat, the previous assistant event is used). The yes is read
  from OpenClaw's transcript, not from the model's arguments. Any failure
  is a refusal ("The front door stays locked."). On success: push via
  `notify.mobile_app_*` to both phones, "Front door unlocked by voice in
  <room> (<person>'s agent)." Room = area of the active (else most recent,
  < 5 min) `assist_satellite`. Limits: the twins/Junos (and vita/jerry)
  have exec plus the pod-wide admin `HA_TOKEN`, so the gate guards the
  sanctioned tool, not a hostile shell; a hard wall would need a separate
  HA user without lock rights for exec agents. main/voice-mathias AGENTS.md
  is now about 39.8K of the 40K `bootstrapMaxChars`: the next rule MUST
  remove text. In-pod backups `.bak-pre-v511-20261129` (AGENTS.md) and
  `.ha.bak-` / `.family-mcp.bak-pre-frontdoor-20261129` (bin).
  **Gate hardening (2026-11-29, after a verifier pass):** (1) lock guard in
  `ha call`: on the lock domain only `lock.lock` passes; every other call that
  names a `lock.*` entity anywhere in its data/target is refused
  (`scene.apply {"entities": {"lock.door_lock": "unlocked"}}`, `scene.create`
  with lock entities or snapshots). `scene.turn_on` must name scenes by
  entity_id and is refused if a scene's stored entities include a lock.
  `script.turn_on`/`script.<id>` reads the script config (recursing into
  nested scripts and scenes, depth 3) and refuses lock.unlock/open, lock
  device actions, scene.apply/create, automation.trigger/turn_on, event
  actions and templated actions; an unreadable config is refused. The
  `automation` domain was already blocked. `/api/template` is read-only and
  `ha devices` only wraps `hactl get devices`. `ha call ... --dry-run` runs
  every guard and sends nothing. At the time of the change none of the 7 scripts
  and no scene referenced a lock, and only 2 automations mention
  `lock.door_lock` (alert/status, neither unlocks). (2) caller binding: cwd and env are the
  caller's to fake, and OpenClaw sets no per-agent env var on exec (only
  `OPENCLAW_SHELL=exec`, shared by every agent). `ha unlock --yes` now ignores
  cwd. It passes only if the NEWEST exec toolCall in the same personal
  session that holds the yes is `ha unlock ... --yes`, written < 30 s ago,
  with no toolResult yet and not used before (one-shot, ids in
  `unlock-gate/used-toolcalls`). OpenClaw writes the toolCall row before it
  spawns the command (measured +11 to +41 ms), so an exec from vita/jerry/any
  other agent finds no matching call in Mathias's or Andrea's transcript.
  Residual: exec agents still hold the admin token and `hactl` (plan in the
  2026-11-29 report: token-less exec + a lock-free write sidecar).
  **Local time (2026-11-29):** household said "... elf Uhr abends in UTC" at
  00:21 local because the pod had no TZ and `agents.defaults.userTimezone`
  was unset (the prompt's "Current time" line was UTC). Now the app container
  has `TZ=Europe/Berlin` and the config guard sets `userTimezone:
  Europe/Berlin`; crons with a `tz` are unchanged, memory dreaming (no tz)
  moved from 03:00 UTC to 03:00 local. VOICE MODE TIMES gains a LOCAL TIME
  line (convert tool times ending in Z/+00:00, never say "UTC", a time zone
  or "Berlin time", one WRONG/RIGHT pair, clock time ALWAYS via
  `session_status`: OpenClaw's runtime context carries the date only, and a
  clock example in the prompt got parroted as the answer). household now
  has `session_status` in its allow-list (it had none and guessed the
  minutes). To make room, the long TIMERS
  WRONG example ("I can't set that one from here ...") was cut; main is
  39.8K of 40K. Backups `.bak-pre-localtime-20261129`.
  **No UTC, short Show replies (2026-11-29, later):** the living room Show
  still heard "The lock last changed at 21:41 UTC, which is 22:41 local
  time ..." (about 20 s) for "Show the front door.". Three layers now:
  (1) `ha` converts every UTC ISO timestamp in its output (state, states,
  history, call results) to Europe/Berlin with offset
  ("2026-11-29T22:41:05+01:00"), so the model never sees UTC from HA; the
  instant is unchanged for fromisoformat()/astimezone() consumers.
  (2) scrub v7 (marker `oc-voice-stream-v7`, step (h)): "HH:MM UTC[, today],
  which is" prefixes, "(... UTC ...)" / "(Europe/Berlin)" / ", Berlin time"
  and a stray "UTC" are removed from voice replies. (3) VOICE MODE: SHOW /
  ZEIG X gets only "Okay." (the Show opens cameras itself) unless another
  display is named; status questions get one or two short sentences. Made room by cutting three
  NEVER ANNOUNCE WRONG examples and the LOCAL TIME example; main is 39.7K.
  Backups `.bak-pre-show-utc-20261129`.
  **Household door time (2026-11-30):** familyha `get_state` now also
  returns `last_changed` as local Europe/Berlin ISO with offset (list_entities
  stays without it, size); allow-lists unchanged. Household's front-door rule
  says a QUESTION about the lock ("wann zuletzt abgeschlossen") is not an
  unlock request: get_state, one short sentence with state and time, no word
  about unlocking (it had answered "Ich kann die Haustür nicht aufschließen").
  **Language + exact times (2026-11-30):** audit of the real HA voice turns
  (session keys `agent:<id>:openai:<uuid>`, 7 days, 113 turns): 6 German
  inputs got an English reply, 0 the reverse, and all 6 were 1-3 word
  fragments ("Ja.", "Nicht so.", "Die."); no clear German request was
  answered in English. Only 3 real replies named a clock time, all exact.
  The DE->EN and rounding cases seen 11-29 were test turns. Causes: HA
  sends NO pipeline language (the request carries only HA's system text
  "Current time is HH:MM:SS ..." and the user text), so the model guesses from
  short text; Haiku 5.5 with thinking off; the prompt rules are English. The
  rounding came from our own "TIMES always in words" rule plus HA's "Write
  numbers out where natural". Changes: TIMES are now exact 24-hour digits
  ("22:41", "22:41 Uhr"), never rounded; LANGUAGE adds "German request ->
  German answer, even when tool data and rules are English"; `ha state` and
  familyha `get_state` add `last_changed_time` (HH:MM local) and
  `last_changed_date`; scrub v8 (`oc-voice-stream-v8`) logs
  `[voice-lang] mismatch user=de reply=en` (word-list guess, logging only).
  A real pipeline language needs HA's custom_conversation prompt to carry it
  (ha-agent lane). Backups `.bak-pre-digits-lang-20261130`.
  **Per-turn reply language (2026-12-06, operator-approved):** Mathias's
  German pipeline, kitchen Show: "Mach das Licht in der Küche." -> German
  question -> "Ja." -> `ha call` -> "Okay, the kitchen light is back on."
  (English, spoken by the German voice). Findings: (1) custom_conversation
  1.7.0 renders its prompt without `llm_context` (no LLM API configured),
  so even a `{{ llm_context.language }}` template would be empty; HA sends
  no language. (2) HA keeps ONE chat log per `conversation_id`, shared
  across pipelines and agents: an English HA-local turn ("Kitchen light
  off.", HassTurnOff, en pipeline) 13 s earlier was folded into the German
  request, and a household reply was folded into a voice-andrea request.
  OpenClaw sessions are per request (`agent:<id>:openai:<uuid>`), so no
  OpenClaw-side session leak; memory was not involved. (3) Haiku with
  thinking off drifts to English after an English tool result even though
  AGENTS.md said "Ja." -> German. Replay (no actuation, read-only lookups,
  same history shape): 3/10 English before. Fix: init `VOICE-LANG PATCH`
  (marker `oc-voice-lang-v1`) on `dist/openai-http-*.mjs` buildAgentPrompt:
  for requests whose system text contains "VOICE MODE" (the three HA
  entries only) it appends "REPLY LANGUAGE FOR THIS TURN: German|English
  ..." to the extra system prompt. Source: an explicit "Pipeline language:
  de|en" line in HA's system text if ever present, else a word-list guess on
  the current user message, else (<= 3 words and unclear: "Okay.", "Hm.")
  the nearest earlier turn of the same request; nothing when unclear. The
  user message is untouched (unlock gate). Boot log `voice-lang patch: 1
  file(s) patched`; per turn `[voice-lang] reply=de src=current|history|
  explicit` (no text). The LANGUAGE bullet in the three voice AGENTS.md
  (+ `workspace-agents*.md` seeds) now says that line is binding and a bare
  "Ja."/"Okay."/"Danke." keeps the language of the turn it answers (in-pod
  backups `.bak-pre-voicelang-20261206`). A true pipeline language would
  need HA to pass `llm_context` into the prompt (ha-agent lane; the patch
  already honours a "Pipeline language: xx" line). Rollback: delete the
  `VOICE-LANG PATCH` block (pod roll), restore the AGENTS.md backups and
  revert the seed keys.
  **No guessing on unclear commands + scrub v9 (2026-12-06, operator-
  approved):** voice-mathias, living-room Show, 14:43: STT "Tiling room
  light off." -> `ha call light.turn_off light.dining_room` (a guess), then
  "That's ambiguous. I guessed the dining room light and shouldn't have.
  ..."; "Tiring them later off." -> "Okay.". household at 14:39 spoke its
  reasoning ("with no room named. The list has many lights off, so I should
  not guess ... Per the voice rules, a reply ending in "?" can reopen the
  mic ... I'll ask which room.") with the question in the middle. Fix:
  (1) VOICE MODE v5.12 in the three voice AGENTS.md (+ the three
  `workspace-agents*.md` seeds): new bullet UNCLEAR COMMAND (overrides NOT
  FOR ME): a command to switch/dim/open/close/lock/play/set whose device or
  room is unclear or garbled gets NO tool call and NO guess, only one short
  question (4+ words, so the v5 tail guard keeps the "?" and the mic
  reopens): "Which light do you mean?" / "Welches Licht meinst du?". TV or
  chatter stays "Hm.". NO NARRATION no longer says "do the most likely
  thing"; HOUSE COMMANDS act only on a CLEAR request; the read-last
  reminders split chatter ("Hm.") from unclear commands (question). Main was
  trimmed of redundant examples (incl. the "Moment, ich schaue nach."
  example that contradicted no-filler) and is 39,618 chars of the 40,000
  `bootstrapMaxChars`. In-pod backups `.bak-pre-noguess-20261206`.
  (2) Scrub v9 (marker `oc-voice-stream-v9`, see the VOICE-STREAM comment):
  RULES self-talk (voice rules, "per the rules", the mic, "ending in",
  guessing, mishearing/transcript, "no room named", "I'll ask which", "the
  list has many lights") is dropped anywhere; a lowercase remnant of a cut
  sentence goes with it; after a drop the reply ends at its last question.
  Offline 37/37 (11 leaks incl. both incidents, 26 legit unchanged); v8 let
  8 of the 11 through. (3) Replay test, NON-ACTUATING: the endpoint cannot
  block `exec`/`familyha control` per request (client tools that shadow
  agent tools are rejected; family-mcp control has no dry-run), so the
  replay runs in-pod straight against anthropic-voice/claude-haiku-5-5
  (thinking off) with the real project context (AGENTS/SOUL/IDENTITY/USER/
  MEMORY), skills block, HA VOICE MODE text + voice-lang line and
  hand-defined `exec`/`dispatch_action`/`familyha__*` tools; `ha call` runs
  only as `--dry-run` with HA_URL on a dead port, `familyha control` is a
  stub, read verbs run for real. Gap: the ~51K OpenClaw base prompt is not
  stored anywhere (trajectory truncates it), so it is approximated. Result,
  old -> new AGENTS.md, 3 agents: garbled commands 54 turns each: actuated
  5 -> 0, ended in a question 28 -> 52 (the 2 others: a non-existent room,
  "I couldn't find a light for the bloom room", no action); clear commands
  still resolve and call the right entity (22/24 dry-run calls; the 2
  others found the kitchen light already on); "Is the kitchen light on?"
  answered via a read; TV line -> "Hm.". (4) TOOLS.md fold regression fixed
  on the way: openclaw >= 2026.11 doctor folds `~/clawd/TOOLS.md` (re-seeded
  every boot from `workspace-tools.md`) into AGENTS.md unless AGENTS.md
  already contains it VERBATIM. An in-pod removal of the Playwright
  subsection from main's Tools block (camofox change, same day) broke the
  match, so the next boot appended all 7.8K again (main 47.4K, over the
  limit). The duplicate was removed in-pod (backup
  `.bak-pre-tools-dedupe-20261206`) and the `workspace-tools.md` seed now
  equals the edited block (Playwright subsection removed), so the fold is a
  no-op again. The app script runs `openclaw doctor --fix` BEFORE the
  seeding, so each boot folds the TOOLS.md the PREVIOUS boot seeded: the
  first boot after the seed change still appended the old copy once; it was
  removed again in-pod (backup `.bak-pre-tools-dedupe2-20261206`, main
  39,618 chars, new seed contained verbatim). Rule: edit main's Tools block
  only together with that seed, and expect one more fold on the next boot.
  Possible code guard (proposed, NOT built): `ha call` in a VOICE turn could
  refuse a light/switch/cover/media call when the newest user message (read
  from the transcript, as the unlock gate does) names neither the entity's
  area/alias nor its name, printing "ASK: which <device>?". Cheap, but it
  would also refuse legit context follow-ups ("turn it off again"), so it
  needs an allowance for an entity named in the previous turn. Rollback:
  AGENTS.md from `.bak-pre-noguess-20261206` (main's backup still holds the
  duplicate TOOLS.md copy: delete the copy that includes "### Browser
  (Playwright MCP)" afterwards), revert the commit (seeds + scrub back to
  v8, one pod roll; keep the `workspace-tools.md` change or main grows
  again).
  **Reply gate v10.2 + TIMERS v7.0 (2026-12-10, commit `fe79f04ac`):** one
  pod roll; manifests touched: `kubernetes/apps/ai/openclaw/app/
  helmrelease.yaml` and `skills-configmap.sops.yaml` only.
  *Restart cost:* old pod gone about 09:05 CET, new pod Ready 09:15:34 CET,
  so about 10.6 minutes with ALL OpenClaw agents (voice, household,
  Telegram, crons) down. A pod roll takes about 10 minutes, not 1-2
  (measured 8.8 to 13.7 minutes over 15 restarts; `Recreate` strategy, init
  container and plugin/npm installs run before Ready). Plan every "one pod
  roll" in this section for a ~10-minute voice outage.
  (1) Reply gate v10.2 (marker `oc-voice-stream-v10`, log tag
  `[voice-gate] v10.2`): a deterministic filter on the voice reply AFTER the
  existing scrub. Talk not addressed to the assistant, and clarifying
  questions that do not narrow a given command, become "Hm."; "stop /
  nothing / never mind" with nothing named gets at most "Okay."; calls for
  help always pass; a replaced reply never ends in "?" (so the mic does not
  reopen). Offline numbers on 472 recorded turns are IN-SAMPLE (tuned on the
  same turns): 106 of 148 false-wake replies quieted, 0 of 137 real turns
  turned into "Hm.". The only untuned figure is the earlier frozen v10: 68
  of 148, 2 of 137. Judge it on live turns, not on these numbers. Rollback:
  `git revert fe79f04ac` (one more roll, ~10 min).
  (2) TIMERS v7.0: new `ha timer` verb in `ha.py` for voice-mathias and
  voice-andrea, and a `timers` tool in `family-mcp.py` for household
  (added to the `famMcp.familyha` list). It calls HA's `timer_list.*`
  services (`create_timer`, `cancel_timer`, `get_timers`, `pause_timer`,
  `unpause_timer`, `add_time`) on the timer list of the satellite that is
  in state `processing`. None or two satellites in `processing`: it asks
  which room and never guesses. It refuses when the target satellite is
  unavailable, prints OK only with a returned timer id, answers "already
  set" for a duplicate within 10 s on any list, takes lengths in digits
  only and asks when the length is missing. `timer_list` is NOT in
  `WRITE_DOMAINS`, so a generic `ha call timer_list.*` stays refused. Voice
  vs chat is told apart by binding the call to an openai-session of a voice
  agent (household treats every call as voice). The rule files (three
  AGENTS.md on the PVC + the three first-boot `workspace-agents*.md` keys)
  carry the v7.0 TIMERS rule: act only when the person said a length; no OK
  means never say a timer is set; never a cron job. Verified: one read-only
  `ha timer status` answered OK after the deploy. NOT yet proven with a
  spoken request (open item (a) below).
  (3) Same day, in Home Assistant and on the PVC only (no manifest): the
  voice base prompt sentence in the custom_conversation entries now says to
  reply exactly "Hm." to unclear or not-addressed text, and the voice rule
  files got the v6.1 / v6.2 lines (a question with no clear subject gets
  "Hm."; stop / nothing / never mind gets "Okay."; "Closed/Opened <room>
  blinds" is a command). These live in HA config and on the PVC, so a git
  revert does not undo them.
  *Open items (2026-12-10):* (a) prove TIMERS v7.0 with one spoken request
  per voice agent and household, and confirm the timer appears on the
  satellite that heard it; (b) the init log shows "WARN: plugins install
  @openclaw/discord@... failed (continuing)" at boot, not investigated;
  (c) the startup doctor notes that 3 automations failed 3+ runs in a row,
  not investigated; (d) judge gate v10.2 on live turns (the offline numbers
  are in-sample).
  **LATENCY-DEBUG (TIME-BOXED, enabled 2026-11-20, REVERT on/after
  2026-11-21):** to explain the ~2.9 s prep gap (tool-catalog -> first model
  request), the ~3.4 s pre-session gap and plugin-reload stalls, the app
  container sets `OPENCLAW_DIAGNOSTICS=reply.profiler,ingress.timing,
  plugin.load-profile,timeline`, `OPENCLAW_DIAGNOSTICS_TIMELINE_PATH=
  /home/node/.openclaw/diag/latency-timeline.jsonl` and
  `OPENCLAW_DIAGNOSTICS_EVENT_LOOP=1`, and the init container lowers the
  embedded-run prep-stage WARN thresholds (10 s/5 s -> 1 s/0.5 s), so slow
  runs log `[trace:embedded-run] prep stages: ... stages=...` as WARN. All
  timing-only (stage names, ms, session UUIDs, plugin ids; no prompts or
  secrets). Revert: delete every block tagged `LATENCY-DEBUG` in
  helmrelease.yaml (3 env vars, the init sed block, the diag mkdir), push,
  then `rm -rf /home/node/.openclaw/diag` in-pod.
  **Voice latency 2026-12-04 (operator-approved, 3 items):** baseline over
  63 HA voice turns (Dec 3-4): cold turns (>5 min since the agent's last
  turn) spent ~3.2 s median from request to model submit and had 0/25
  prompt-cache hits; household also spent ~0.6 s in `attempt.bundle-tools`
  on EVERY turn (each HA request is a new session, which spawned all four
  stdio family-mcp servers). (1) **family-mcp over HTTP:** a `family-mcp`
  sidecar container (same node image, python3 stdlib) runs
  `/etc/openclaw-skills/family-mcp.py --http 127.0.0.1:8791` and serves
  all four groups at `http://127.0.0.1:8791/<group>/mcp` (stateless
  streamable HTTP, JSON replies, GET 405, `/healthz`). Pod loopback only;
  the container gets only `HASS_URL`/`HASS_TOKEN` (no envFrom) and the
  PVC's `.openclaw/secrets` read-only. Server names, tool names (19) and
  allow/deny lists are unchanged; stdio mode still exists
  (`family-mcp <group>`). (2) **1-hour cache for the voice alias:**
  `agents.defaults.models['anthropic-voice/claude-haiku-5-5'].params.
  cacheRetention = "long"`. Without an explicit value the custom provider
  id only got the default 5-min marker; explicit config makes OpenClaw
  treat it as `custom-anthropic-api` and send `ttl: "1h"` to
  api.anthropic.com. (3) **Clock from HA:** all three HA conversation
  entries send "Current time is HH:MM:SS" in their system text, so the
  TIMES rule (household, main/voice-mathias, juno-andrea/voice-andrea)
  now says to use that line without a tool and fall back to
  `session_status` only when it is missing (Telegram has no such line).
  Applied in git seeds and in-pod (`.bak-pre-clock-20261204`).
  Rollback: (1) `famMcpHttp = false` in the config guard + remove the
  `family-mcp` container and its three advancedMounts; (2) delete the
  `params` block for `anthropic-voice/claude-haiku-5-5`; (3) restore the
  `.bak-pre-clock-20261204` files and revert the seed keys.
  **Heartbeats are explicitly enrolled per agent** because of these twins:
  every agent gets `heartbeat: {}` (= defaults, 1h) and the twins get
  `every: "0m"`. Otherwise a twin would run main's stateful `HEARTBEAT.md`
  (hb-record watermark) a second time every hour. Since any per-agent block
  switches OpenClaw to explicit-only enrollment, an agent added at runtime
  only gets a heartbeat after the next boot.
- **Voice agent (legacy):** a dedicated `voice` agent runs on
  `ollama-native/gemma4:26b-mlx` (moved off e2b-mlx 2026-10-19). It is runtime-managed
  (`openclaw agents add voice …`) and persists in the PVC — the config-guard
  intentionally does not manage it.
- **HA MCP:** the `homeassistant` MCP server entry
  (`kubernetes/apps/ai/openclaw/app/mcporter-config.yaml`) connects the voice
  agent to HA's core "MCP Server" integration over SSE, so Assist follow-up
  turns can read/control entities. URL/auth are substituted at container
  startup from `HASS_URL`/`HASS_TOKEN` (mapped from `openclaw-secret`).

**HA voice STT/TTS (Mac Mini):** In addition to Ollama, the Mac Mini
(`192.168.30.111`) runs two host-managed (launchd) Wyoming services for the
HA voice pipeline (the in-cluster Phonon TTS, `docs/sops/phonon-tts.md`, now
offers Wyoming TTS per language on `phonon-tts.ai:10401` (de) / `:10402` (en);
`wyoming-piper` stays as an independent fallback):

| Service | Port | Purpose |
|---------|------|---------|
| `wyoming-faster-whisper` | `10300` | Speech-to-text for HA Assist |
| `wyoming-piper` | `10200` | Text-to-speech for HA Assist |

These are host-managed on the mini (not in-cluster); HA connects to them via
the Wyoming integration.

### MCPO (`ai/mcpo`)

Model Control Plane Orchestrator.

```bash
kubectl get pods -n ai -l app.kubernetes.io/name=mcpo
```

### AI-SRE (`ai/ai-sre`)

MCP-based SRE tooling for cluster operations. Does not perform LLM inference directly.

```bash
kubectl get pods -n ai -l app.kubernetes.io/name=ai-sre
```

### Paperclip (`ai/paperclip`)

AI agent orchestration platform. Uses OpenAI cloud API (key in SOPS secret).

```bash
kubectl get pods -n ai -l app.kubernetes.io/name=paperclip
```

**Configuration:** `kubernetes/apps/ai/paperclip/app/secret.sops.yaml` (OPENAI_API_KEY)

---

## App-Specific AI Configurations

### Home Assistant (`home-automation/home-assistant`)

Home Assistant uses Ollama plus cloud AI APIs.
Configuration is managed through the HA UI (stored in `.storage/core.config_entries`),
not in git-managed manifests. **Requires manual update.**

| Integration | Endpoint | Model | Use Case |
|------------|----------|-------|----------|
| Ollama (all tasks) | `http://192.168.30.111:11434` | `gemma4:26b-mlx` | Voice, AI tasks, vision |
| OpenAI (ChatGPT) | Cloud | `gpt-4o-mini-tts` (TTS) | Conversation, AI Task, TTS, STT |
| Google Generative AI | Cloud | (default) | Conversation, TTS, AI Task, STT |
| Google Translate | Cloud | - | TTS |

### AnythingLLM (`ai/anythingllm`)

RAG chat and document embedding.

| Setting | Value |
|---------|-------|
| Endpoint | `http://192.168.30.111:11434` |
| LLM Model | `gemma4:26b-mlx` |
| Embedding Model | `nomic-embed-text:latest` |
| Config | `OLLAMA_BASE_PATH`, `EMBEDDING_BASE_PATH` |

**Configuration:** `kubernetes/apps/ai/anythingllm/app/helmrelease.yaml` (env vars at ~line 81)

### Next AI Draw.io (`ai/next-ai-draw-io`)

AI-powered diagram generation.

| Setting | Value |
|---------|-------|
| Endpoint | `http://192.168.30.111:11434/api` |
| Model | `gemma4:26b-mlx` |
| Config | `AI_PROVIDER: "ollama"`, `OLLAMA_BASE_URL` (native `/api`) |

**Configuration:** `kubernetes/apps/ai/next-ai-draw-io/app/helmrelease.yaml` (env vars at ~line 36)

### AFFiNE (`office/affine`)

Collaborative workspace with AI copilot features.

| Setting | Value |
|---------|-------|
| Endpoint | `http://192.168.30.111:11434/v1` |
| LLM Model | `gemma4:26b-mlx` (coding, text gen, summarize, decisions) |
| Embedding Model | `bge-m3:latest` configured, but **not used**: AFFiNE 0.27.x ignores these keys, see `docs/integration.md` |
| Config | OpenAI-compatible provider in copilot configmap |

**Configuration:** `kubernetes/apps/office/affine/app/configmap.yaml` (copilot section at ~line 52)

### Nextcloud (`office/nextcloud`)

Nextcloud uses the `integration_openai` app plus the `context_chat` app, which has no backend and embeds nothing.
All configured through the Nextcloud admin UI. **Requires manual update.**

| Integration | Model | Use Case |
|------------|-------|----------|
| integration_openai | `gemma4:26b-mlx` | Text gen, chat, summary, translate, proofread, headlines, topics |
| context_chat | none | No backend deployed, so nothing is embedded (checked 2026-12-25) |

**Configuration:** NC admin UI > `integration_openai` app settings
- Endpoint: `http://192.168.30.111:11434/v1`
- Default model: `gemma4:26b-mlx`
- NC apps: `assistant` (3.3.0), `context_chat` (5.3.1), `integration_openai` (4.3.0)

```bash
# Check Nextcloud AI config
kubectl exec -n office deploy/nextcloud -- php occ config:list --private 2>/dev/null | python3 -c "
import sys, json; data = json.load(sys.stdin)
for k, v in data.get('apps', {}).get('integration_openai', {}).items():
    print(f'{k} = {v}')
"
```

### n8n (`home-automation/n8n`)

n8n has AI provider credentials configured via its workflow UI (stored in SQLite DB on PVC).
**Requires manual update.**

| Credential | Provider | Model |
|------------|----------|-------|
| ollamaApi | Ollama (`http://192.168.30.111:11434`) | `gemma4:26b-mlx` |
| openAiApi | OpenAI Cloud | (default cloud models) |
| anthropicApi | Anthropic Cloud | (available, usage varies by workflow) |

**Configuration:** n8n UI > Credentials (stored in `/home/node/.n8n/database.sqlite`)

```bash
# Check n8n AI credentials (via string extraction)
kubectl exec -n home-automation deploy/n8n -- cat /home/node/.n8n/database.sqlite 2>/dev/null \
  | strings | grep -iE 'ollamaApi|openAiApi|anthropicApi' | head -10
```

### Paperless-ngx native AI (`office/paperless-ngx`)

Document classification (LLM suggestions) + RAG chat, built into paperless-ngx
3.0.5. Retired the standalone `paperless-gpt` (vision-OCR/metadata) and
`paperless-ai` (auto-tag/RAG) sidecars on 2026-08-24 — both were fully
redundant with this native module. **Config is a DB row, not a manifest**
(`paperless.models.ApplicationConfiguration`) — see `docs/sops/paperless.md`
§4a for the read/write recipe (always `gosu paperless`, never a bare exec).

| Setting | Value |
|---------|-------|
| Endpoint (LLM + embeddings) | `http://192.168.30.111:11434` |
| LLM model | `gemma4:26b-mlx` (`llm_backend=ollama`) |
| Embedding model | `nomic-embed-text:latest` (`llm_embedding_backend=ollama`) |
| Config | DB-stored `ApplicationConfiguration` singleton row |

```bash
PPOD=$(kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx \
  --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n office "$PPOD" -c paperless-ngx -- gosu paperless python3 \
  /usr/src/paperless/src/manage.py shell -c "
from paperless.models import ApplicationConfiguration
ac = ApplicationConfiguration.objects.first()
print(ac.ai_enabled, ac.llm_backend, ac.llm_model, ac.llm_embedding_backend, ac.llm_embedding_model)"
```

paperless-gpt's vision-OCR (automated hard-scan fallback) has no native
replacement — hard-to-OCR scans now go through manual review (operator +
Claude Code reading the page image on demand) instead of an automated
pipeline stage.

### Frigate NVR AI (`home-automation/frigate-nvr`)

AI-powered camera event descriptions.

| Setting | Value |
|---------|-------|
| Endpoint | `http://192.168.30.111:11434/v1` |
| Model | `gemma4:26b-mlx` (in encrypted configmap, **requires manual update**) |
| Config | `OPENAI_BASE_URL` env var |

```bash
kubectl logs -n home-automation -l app.kubernetes.io/name=frigate-nvr --tail=50 | grep -i ai
```

---

## Integrating a New App with Ollama

### Step 1: Choose the Model

| Use Case | Model | Notes |
|---------|-------|-------|
| Text processing, reasoning, chat | `gemma4:26b-mlx` | Multimodal — handles text and images |
| Image/vision analysis | `gemma4:26b-mlx` | No separate vision model needed |
| Voice/audio | `gemma4:26b-mlx` | Same model for all tasks |
| Text embeddings | `nomic-embed-text:latest` | For RAG, search, similarity |

### Step 2: Configure the App

All apps use `http://192.168.30.111:11434`. Prefer native `/api` unless the app
explicitly requires OpenAI-compatible `/v1`.

**Native Ollama API:**
```yaml
env:
  - name: OLLAMA_HOST
    value: "http://192.168.30.111:11434"
  - name: OLLAMA_MODEL
    value: "gemma4:26b-mlx"
```

**OpenAI-compatible API:**
```yaml
env:
  - name: OPENAI_BASE_URL
    value: "http://192.168.30.111:11434/v1"
  - name: OPENAI_API_KEY
    value: "not-required"
  - name: OPENAI_MODEL
    value: "gemma4:26b-mlx"
```

### Step 3: Update Integration Documentation

Update `docs/integration.md` → "Application Configuration" table and `docs/ai-usage-map.md`.

### Step 4: Test

```bash
# Test that the app can reach the Ollama endpoint
kubectl exec -n {namespace} {pod} -- \
  wget -qO- http://192.168.30.111:11434/api/tags 2>&1 | head -20
```

---

## Troubleshooting

### App Cannot Connect to Ollama

```bash
# Test connectivity from a test pod (if app pod lacks wget/curl)
kubectl run test-ai --rm -it --image=alpine -n {namespace} -- \
  wget -qO- http://192.168.30.111:11434/api/tags

# Check Mac Mini is reachable
ping 192.168.30.111

# Verify Ollama is running on Mac Mini (via SSH or local)
# On Mac Mini: launchctl list | grep ollama
```

### Model Not Found Error

```bash
# List available models
curl http://192.168.30.111:11434/api/tags | python3 -c \
  "import sys, json; [print(m['name']) for m in json.load(sys.stdin)['models']]"

# Pull the model if missing
curl -X POST http://192.168.30.111:11434/api/pull \
  -H "Content-Type: application/json" \
  -d '{"name": "gemma4:26b-mlx"}'
```

### Slow Response Times

- Check Mac Mini load: `gemma4:26b-mlx` is 26B params, ensure adequate memory
- Ollama loads models on demand and keeps them warm with `keep_alive`
- Only `gemma4:26b-mlx` and `nomic-embed-text:latest` should be loaded

### Wrong Endpoint Format

Apps expecting OpenAI format need `/v1/` path, not `/api/`:
```
OpenAI format: http://192.168.30.111:11434/v1/chat/completions
Ollama native: http://192.168.30.111:11434/api/chat
```

Model name must be exactly `gemma4:26b-mlx` (not `gemma4` or `gemma4:26b-mlx-instruct`).

---

## Verification Tests

### Test 1: Endpoint Reachability

```bash
curl -sf http://192.168.30.111:11434/api/tags > /dev/null && echo "OK" || echo "FAIL"
```

Expected:
- Prints `OK`.

If failed:
- Check network reachability to `192.168.30.111` and service status on Mac Mini.

### Test 2: Model Invocation

```bash
curl -sS -X POST http://192.168.30.111:11434/api/chat \
  -H "Content-Type: application/json" \
  -d '{"model":"gemma4:26b-mlx","messages":[{"role":"user","content":"ping"}],"stream":false}'
```

Expected:
- JSON response with a non-empty `message.content`.

If failed:
- Verify model exists via `/api/tags` and pull if missing.

---

## Diagnose Examples

### Diagnose Example 1: App Cannot Reach Ollama

```bash
kubectl run test-ai --rm -it --image=alpine -n {namespace} -- \
  wget -qO- http://192.168.30.111:11434/api/tags
```

Expected:
- Returns model JSON from the endpoint.

If unclear:
- Run `ping 192.168.30.111` from a reachable node or diagnostic pod.

### Diagnose Example 2: Model Not Found in App

```bash
curl -s http://192.168.30.111:11434/api/tags | python3 -c \
  "import sys, json; [print(m['name']) for m in json.load(sys.stdin).get('models',[])]"
```

Expected:
- `gemma4:26b-mlx` and `nomic-embed-text:latest` appear in the list.

If unclear:
- Pull the model and retest.

---

## Health Check

```bash
# Check Ollama endpoint is reachable
curl -sf http://192.168.30.111:11434/api/tags > /dev/null \
  && echo "Ollama: OK" || echo "Ollama: UNREACHABLE"

# Verify required models are available
curl -s http://192.168.30.111:11434/api/tags | python3 -c "
import sys, json
models = [m['name'] for m in json.load(sys.stdin)['models']]
for required in ['gemma4:26b-mlx', 'nomic-embed-text:latest']:
    status = 'OK' if required in models else 'MISSING'
    print(f'{required}: {status}')
"

# Check all AI namespace pods are running
kubectl get pods -n ai

```

---

## Security Check

```bash
# Ensure AI-related secret manifests remain encrypted
find kubernetes/apps -path '*/ai/*' -name '*.sops.yaml' -print | head -20

# Check no plaintext secret-like keys were accidentally introduced
rg -n --glob '*.yaml' 'api[_-]?key|token|password|secret' kubernetes/apps/ai kubernetes/apps/office | head -40
```

Expected:
- Sensitive values are in SOPS-managed files and no plaintext credentials are committed.

---

## Rollback Plan

```bash
# Revert AI integration changes to the last known good revision
git log -- docs/sops/ai-integration.md kubernetes/apps/ai kubernetes/apps/office kubernetes/apps/home-automation
# then revert the relevant commit(s)
git revert <commit-sha>
git push
```

Rollback validation:
- Re-run the `Verification Tests` section.

---

## Version History

- `2026.12.10`: OpenClaw voice reply gate v10.2 and `ha timer` / `timers`
  command (TIMERS v7.0), commit `fe79f04ac`. Corrects the pod-roll duration
  (about 10 minutes, not 1-2) and supersedes the 2026-11-20 "device_id"
  timer note. Details in the OpenClaw section; open items listed there.
- `2026.11.08`: OpenClaw primary is `anthropic/claude-sonnet-5-5` (shared `anthropic-api-key`, plugin `anthropic` enabled, key detected from env, no auth profile), fallbacks `openai/gpt-6.1-terra` then `ollama/gemma4:26b-mlx`; terra, luna and gpt-5.5 stay overlaid + allowlisted for manual `--model` use. Agents on the primary: main, juno-andrea, vita-*, jerry-* (8); `voice` stays on `ollama-native`. Heartbeats and dreaming pin the local model. Details and the 2026.11 runtime rows: `docs/sops/openclaw-config.md`.
- `2026.11.07`: OpenClaw primary model now `openai/gpt-6.1-terra` (`1cbf86998`).
  Seeded-config guards (web search, memory embeddings, codex plugin strip) are
  documented in `docs/sops/openclaw-config.md`; recovery of a failed
  OpenClaw-triggered sweep in `docs/sops/operation-sweep-cron.md`.
- `2026.10.26`: OpenClaw failover-chain example: `primary` corrected from
  `openai/gpt-5.6-terra` to the live `openai/gpt-6-luna` (switched 2026-09-26 in
  `4d90cfb1`; re-verified in the pod's `openclaw.json` 2026-10-26), also in the
  `model-fallback/decision` log example. `gpt-5.6-terra` stays overlaid and
  allowlisted as a one-command `--model` fallback. Also records the 2026-10-19
  change that shipped without a version bump (`ee06496d`): `gemma4:e2b-mlx`
  removed from the fallback chain (now `ollama/gemma4:26b-mlx` only) and the
  `voice` agent moved to `ollama-native/gemma4:26b-mlx`.
- `2026.10.04`: earlier versions predate this history section; see `git log`.
