# SOP: Phonon TTS (in-cluster text-to-speech)

> Description: Operating the in-cluster Phonon text-to-speech service (German + English) that replaced the Mac mini Qwen3-TTS server.
> Version: `2026.12.03`
> Last Updated: `2026-12-03`
> Owner: `Platform`

---

## 1) Description

`ai/phonon-tts` serves speech for OpenClaw (`say`, `tts-local`, morning briefing voice notes), Open WebUI (read aloud) and Home Assistant (Wyoming TTS). It runs the upstream `ghcr.io/gradium-ai/ptts-openai-server` with the Phonon 40m multilingual model on CPU (q8). The Mac mini Qwen3-TTS server is kept untouched as a manual fallback for a few weeks.

## 2) Overview

| Item | Value |
|---|---|
| Namespace / workload | `ai` / Deployment `phonon-tts` (1 pod, 2 containers, strategy `Recreate`) |
| Containers | `de` (voice **Anton**) and `en` (voice **Juniper**): the server takes ONE `--lang`, so one container per language, same model volume |
| Endpoints (ClusterIP only) | `phonon-tts.ai.svc.cluster.local` HTTP `:8000` (de), `:8001` (en); Wyoming `:10401` (de), `:10402` (en) |
| API | OpenAI `POST /v1/audio/speech` (wav, mp3, opus, pcm; streamed), `GET /v1/audio/voices`, `GET /health` (`{"status":"ok"}`), Wyoming TTS. **No `/metrics`.** |
| Model volume | static Longhorn volume `phonon-tts-model` (2Gi RWO, mounted read-only at `/models`): `model/` (q8 gguf + config) and `voices/` (102 catalog voices + `voices.jsonl`) |
| Threads | `RAYON_NUM_THREADS=OMP_NUM_THREADS=6`. Without a CPU limit the server sizes its pool to the host cores (18) and fights other pods: RTF 0.75 instead of 0.21 (measured 2026-12-03). Do not remove. |
| Concurrency | `PTTS_MAX_CONCURRENT_REQUESTS=4` per language; extra requests get HTTP 429 (clients retry). |
| License | Code Apache-2.0; weights **CC-BY-NC-4.0**: private household use only, never redistribute. |

Consumers and how each selects its voice:

| Consumer | Setting | Notes |
|---|---|---|
| OpenClaw `say` / `tts-local` | secret `openclaw-secret` key `OPENCLAW_TTS_FALLBACK_URL` = Service `phonon-tts` in `ai` (port 8000, path `/v1`); env `OPENCLAW_TTS_VOICE=Jette` (helmrelease; was Anton until 2026-12-03) | Language auto-detected per text by `say` (stopword vote, default German): de → :8000 + `OPENCLAW_TTS_VOICE`, en → :8001 + `OPENCLAW_TTS_VOICE_EN` (default Juniper).  `seed`/`temperature`/`model` in the request are accepted and ignored. A Qwen "design prompt" as voice gets a 400. |
| `openclaw-probe` CronJob | same URL, checks `<base>/health` | `OpenClawVoiceProviderDown` (critical) |
| Open WebUI | secret `open-webui-tts-secret` `AUDIO_TTS_OPENAI_API_BASE_URL` (seed only) + **live admin UI value** (PersistentConfig: the DB wins) | `alloy` is mapped to Anton/Juniper by `PTTS_OPENAI_VOICES` |
| Home Assistant | UI-managed (not in git): two Wyoming entries (de `:10401`, en `:10402`), pipeline TTS + `tts.speak` automations | done by the Home Assistant session; HA is hostNetwork and reaches the Service through cluster DNS |

## 3) Blueprints

- `kubernetes/apps/ai/phonon-tts/ks.yaml`: two Flux Kustomizations: `phonon-tts-volume` (the Longhorn `Volume`, namespace `storage`, no `targetNamespace`, `prune: disabled` annotation) and `phonon-tts` (app, `dependsOn` the volume one).
- `kubernetes/apps/ai/phonon-tts/volume/volume.yaml`, `app/{pv,pvc,helmrelease,canary,grafana-dashboard}.yaml`.
- Alerts: `kubernetes/apps/monitoring/kube-prometheus-stack/app/phonon-tts-alerts.yaml`.
- Test script: `runbooks/tests/phonon-tts-smoke.py`.

## 4) Operational Instructions

**(Re)populating the model volume** (after losing the volume; the model is gated, so no HF token ever enters the cluster; download on the Mac with `hf`):

```bash
hf download gradium/phonon-40m-multilingual config.json default-voice.safetensors generation_config.json \
  processor_config.json tokenizer.json tokenizer_config.json model.q8.gguf chat_template.jinja --local-dir stage/model
hf download gradium/phonon-voices voices.jsonl --local-dir stage/vsrc   # then the files listed in voices.jsonl
# layout on the volume: /models/model/*  and  /models/voices/voices.jsonl + /models/voices/voices/*.safetensors
# mount the PVC in a throwaway pod on the SAME node as the phonon pod (RWO), kubectl cp, verify sha256 of model.q8.gguf, delete the pod
```

**Changing the voice**: edit `PTTS_VOICE` (default for that container) in the HelmRelease; list voices with `GET /v1/audio/voices`; OpenClaw's voice is `OPENCLAW_TTS_VOICE`.

**Bumping the image**: pin tag + digest in the HelmRelease, then run the whole test suite (section 6) before and after. Thread cap and the concurrency limit must be retested.

**Fallback to the Mac mini Qwen server**: restore the old `OPENCLAW_TTS_FALLBACK_URL` in the SOPS secret (git history), remove `OPENCLAW_TTS_VOICE` (the default design prompt applies), restart OpenClaw once. Open WebUI/HA: change the URL back in their UI.

## 5) Examples

```bash
kubectl -n ai get pods -l app.kubernetes.io/name=phonon-tts
kubectl -n ai logs deploy/phonon-tts -c de --tail=20
kubectl -n ai exec deploy/openclaw -c app -- python3 -c "import urllib.request as u;print(u.urlopen('http://phonon-tts.ai:8000/health').read())"
```

## 6) Verification Tests

Run from a throwaway pod in `ai` (restricted PodSecurity: non-root, `seccompProfile: RuntimeDefault`, python image):

```bash
kubectl -n ai cp runbooks/tests/phonon-tts-smoke.py <pod>:/tmp/t.py
kubectl -n ai exec <pod> -- python3 /tmp/t.py functional     # health, voices, formats, silence check, bad-voice 4xx, OpenClaw-style extras
kubectl -n ai exec <pod> -- python3 /tmp/t.py wyoming        # describe + synthesize
kubectl -n ai exec <pod> -- python3 /tmp/t.py perf --runs 10 # gates: TTFA p95 < 0.5 s, RTF p95 < 0.4, 1200-char chunk < 20 s
kubectl -n ai exec <pod> -- python3 /tmp/t.py concurrency --seconds 40 --ramps 1,3,5,8
```

Baseline 2026-12-03 (busy node, 6 threads): RTF p50 0.20-0.24, p95 0.23-0.35; TTFA p50 0.06-0.12 s; 1200 chars in 14.8 s (Qwen: ~58 s); no 5xx up to 8 simultaneous clients; HA-like TTFA p95 < 0.74 s; 429s only above 4 parallel requests per language. A run that overlaps a rollout fails with status 0: wait for `2/2 Ready` first.

## 7) Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Pod crash loops with `no checkpoint at "/models/model"` | model volume empty: repopulate (section 4) |
| Slow synthesis (RTF > 0.5) | thread cap missing/changed, or node CPU-starved; check env and `kubectl top nodes` |
| HTTP 400 `unknown voice` | client sends a Qwen design prompt or a voice not in the catalog; use a name from `/v1/audio/voices` or an OpenAI stock name |
| HTTP 429 | more than 4 parallel syntheses for that language; clients must retry |
| Open WebUI still speaks via the old server | PersistentConfig: change Settings > Audio in the admin UI, env is seed-only |
| Canary alert but pod Ready | synthesis broken (empty/silent audio); read the `de`/`en` container logs |

## 8) Diagnose Examples

Logs reach Elasticsearch automatically (`logs-generic-default`, pod prefix `phonon-tts-`; `body.text` is a keyword field, use wildcard queries). Dashboard: Grafana > AI > **Phonon TTS**.

## 9) Health Check

- `runbooks/health-check.sh` (openclaw voice section) probes `<OPENCLAW_TTS_FALLBACK_URL minus /v1>/health` from the OpenClaw pod.
- Synthetic canary CronJob `phonon-tts-canary` (every 5 min): real German and English synthesis, pushes `phonon_canary_{success,ttfa_seconds,rtf,last_run_timestamp_seconds}{lang}` to the Pushgateway (job `phonon-tts-canary`).
- Alerts (`phonon-tts-alerts.yaml`, all `category=ai component=phonon-tts`): `PhononTTSPodNotReady` (critical, 5 m), `PhononTTSPodCrashLooping` (critical), `PhononTTSPodRestarted` (warning), `PhononTTSMemoryNearLimit` (warning), `PhononTTSCanaryFailing` (warning 10 m) and `PhononTTSCanaryFailingLong` (critical 30 m), `PhononTTSSlow` (RTF > 0.5, 15 m), `PhononTTSCanaryStale`, `PhononTTSCanaryAbsent`. `OpenClawVoiceProviderDown` remains the consumer-side alert. CPU throttling is deliberately not alerted (see `node-hardware-alerts.yaml`).
- SLO `phonon-tts-availability` (99% / 7d, from the canary): DB row via `policy-cli.py slo`, recording + `absent()` rules in `slo-burn-rate-alerts.yaml`, row 11 in `docs/sops/sli-catalog.md`.

## 10) Security Check

ClusterIP only: no HTTPRoute, no LoadBalancer (the Home Assistant to Wyoming path is unencrypted audio and stays inside the cluster; the Echo Shows and Voice PE never talk to Wyoming directly, they stream to HA over the ESPHome API). No secrets in the app; no Hugging Face token in the cluster. Pod runs with `allowPrivilegeEscalation: false`, all capabilities dropped, no service account token, read-only model mount. Image pinned by digest.

## 11) Rollback Plan

Per consumer, independent (section 4, "Fallback to the Mac mini"). The app itself is removed with `git revert` of the `phonon-tts` commits; the Longhorn volume is kept (`prune: disabled`). Never delete the PVC without the pre-flight in `docs/sops/storage-safety.md`.

## 12) References

- `docs/sops/ai-integration.md` (Voice/TTS), `docs/sops/openclaw-briefing-delivery.md` (TTS topology), `docs/troubleshooting/voice-pipeline-setup.md`
- Upstream: gradium-ai ptts-openai-server, `gradium/phonon-40m-multilingual` and `gradium/phonon-voices` on Hugging Face

## Version History

| Version | Date | Change |
|---|---|---|
| 2026.12.03 | 2026-12-03 | Initial: Phonon replaces the Mac mini Qwen3-TTS for OpenClaw and Open WebUI; Home Assistant via Wyoming |
