# SOP: Wyoming STT (local speech-to-text: Parakeet v3, Kroko, Whisper Arc fast)

> Description: Operating and evaluating the in-cluster speech-to-text services (OHF-Voice wyoming-faster-whisper, and Whisper on the Arc through our own OpenVINO bridge) for the Home Assistant Assist pipelines.
> Version: `2026.12.06-prompt`
> Last Updated: `2026-12-06`
> Owner: `Platform`

---

## 1) Description

`home-automation/wyoming-stt` runs the official [OHF-Voice wyoming-faster-whisper](https://github.com/OHF-Voice/wyoming-faster-whisper)
server (`rhasspy/wyoming-whisper`, pinned tag + digest) with two sherpa-onnx engines on CPU:

- **`wyoming-parakeet`**: NVIDIA Parakeet TDT 0.6B **v3** (int8), batch decoding after the audio ends. Multilingual: it picks EN/DE from the audio itself.
- **`wyoming-kroko`**: Kroko streaming zipformers (one model per language, `de` and `en`), decoding while the audio arrives.

Since F-21 (2026-12-05) there is a third engine with different code: **`wyoming-ov`, "Whisper Arc fast"**, Whisper
large-v3-turbo INT8 through OpenVINO GenAI on the nuc14-02 Arc iGPU behind our own Wyoming bridge. It is the only
local engine that recognises about as well as Cloud. Everything about it is in section 16.

F-13 (2026-12-05) tested larger models (closed, no pilot; section 15). Its Whisper-on-Arc server was the starting
point for F-21 and is now the production engine of sections 16-17.

It exists because Home Assistant Cloud STT (`stt.home_assistant_cloud`) fails in bursts since 2026-12-03
(`cloud.stt Voice error: Session ended with reason: {:error, :close_timeout}`), and the Mac-mini faster-whisper
was too slow on an overloaded host. **Status since 2026-12-06 (owner): all 8 house Assist pipelines (Home, Mathias,
Andrea, Household; EN + DE) use "Whisper Arc fast" (`stt.whisper_arc_fast`, section 16). It is production voice for
the whole house, one replica, no failover; Home Assistant Cloud STT is the way back (section 11).** Parakeet and Kroko
remain unassigned evaluation engines. Its observability (bridge `/metrics`, a synthetic probe through HA every
30 min, alerts, dashboard row) is section 17.

## 2) Overview

| Item | Value |
|---|---|
| Namespace / workloads | `home-automation` / StatefulSets `wyoming-parakeet` (2 replicas, required anti-affinity, PDB `minAvailable: 1`), `wyoming-kroko` (1 replica) and `wyoming-ov` (1 replica, nuc14-02 Arc; section 16.4) |
| Endpoints (ClusterIP only) | `wyoming-parakeet.home-automation.svc.cluster.local:10300`, `wyoming-kroko.home-automation.svc.cluster.local:10310`, `wyoming-ov.home-automation.svc.cluster.local:10330` (Wyoming, unencrypted microphone audio: never expose) |
| Model cache | per-pod Longhorn PVC (`volumeClaimTemplates`, `data-<pod>`), filled once by the `fetch-models` init container from the sherpa-onnx GitHub release; the server runs `--local-files-only`, so a restart needs no internet |
| Probes | startup = a real DE + EN transcription (`/scripts/warmup.py`), so a pod only turns Ready with both languages loaded; readiness/liveness = the image's Wyoming Describe/Info round trip (`python -m wyoming_faster_whisper.health_check`) |
| Threads | Parakeet `WYO_WHISPER_CPU_THREADS=8`, Kroko `4` (sweep in section 13.2) |
| Metrics | Parakeet/Kroko: **no `/metrics`** upstream, alerts from kube-state-metrics (`wyoming-stt-alerts.yaml`). Whisper Arc fast: bridge `/metrics` on 9330 (`ov_whisper_*`, job `wyoming-ov-metrics`) and the HA STT probe (`stt_probe_*`), section 17 |
| Home Assistant | three Wyoming config entries (UI-managed, not in git): `stt.faster_whisper_2` = Parakeet :10300, `stt.faster_whisper_3` = Kroko :10310, `stt.whisper_arc_fast` = Whisper Arc fast :10330 (`wyoming-ov`, section 16). Titles "Parakeet STT (eval)" / "Kroko STT (eval)" / "Whisper Arc fast". Since 2026-12-06 `stt.whisper_arc_fast` is the STT of all 8 house pipelines; Parakeet/Kroko are unassigned. |
| Logs | Parakeet/Kroko log **every transcript at INFO**, not only with `--debug` (`wyoming-ov` logs timings only, section 16.4); they reach Elasticsearch like all pod logs |

## 3) Blueprints

- `kubernetes/apps/home-automation/wyoming-stt/ks.yaml`, `app/{kustomization,scripts-configmap,helmrelease-parakeet,helmrelease-kroko,pdb,helmrelease-bench}.yaml`
- Removed F-13 test resources (Qwen servers, the F-13 Whisper bridge and its prompts): section 15.1 (historical).
- `helmrelease-bench.yaml` (`stt-bench`): idle benchmark client (same image), evaluation only, remove afterwards.
- `app/{helmrelease-ov,ov-whisper-configmap,ov-metrics}.yaml` (`wyoming-ov`, "Whisper Arc fast"): sections 16-17.
- Alerts: `kubernetes/apps/monitoring/kube-prometheus-stack/app/wyoming-stt-alerts.yaml` (Parakeet, Kroko, `wyoming-ov-0`;
  bridge group `wyoming-stt.whisper-arc-fast`) and `stt-probe-alerts.yaml` (HA probe), section 17.
- Probe: `kubernetes/apps/monitoring/techo5-voice-exporter/app/{stt-probe,stt-probe-clips}.yaml`, section 17.

Gotchas found while deploying:

1. **Use 3.10.1 or newer.** The 3.10.0 image cannot start with `--stt-library sherpa` (missing `sherpa_session.cfg`).
2. **Pin the Parakeet model.** Under `--model auto`, English gets the English-only Parakeet **v2**; `WYO_WHISPER_MODEL=sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8` gives v3 for both languages. With a pinned model the server advertises 100 languages, not Parakeet's 25; HA shows them all.
3. **The package is an editable install in `/usr/src`.** Anything not started by `docker_run.sh` (init script, exec probes) needs `PYTHONPATH=/usr/src`.
4. **Only the default language is preloaded.** Kroko loads one model per language on first use; the warm-up startup probe loads the rest before the pod is Ready.
5. Kroko feeds 1.44 s of tail padding through the encoder at audio-stop; beam size auto-resolves to 5 (`modified_beam_search`).

## 4) Operational Instructions

**Bumping the image**: pin tag + digest in both HelmReleases (and `stt-bench` while it exists), read the upstream CHANGELOG for backend/routing changes, then rerun the benchmark (Example A, section 13). The startup log shows the loaded model only with `--debug` (`Selected stt-library 'sherpa' with model ...`); the Wyoming Info (`Describe`) shows it without.

**Changing threads**: `WYO_WHISPER_CPU_THREADS` in the HelmRelease. `0` means one per physical core the container may use, which on these nodes is 14 (no CPU limit): do not use it.

**Model downloads**: only a pod with an empty PVC downloads (init container, ~45 s for Parakeet, from the sherpa-onnx GitHub release); every later restart starts from the cached model with no internet access. A new replica (scale-up) gets its own PVC and downloads once.

## 5) Examples

### Example A: bump the image or change threads

Pin the new tag + digest in all three HelmReleases (`stt-bench` too while it exists), read the upstream CHANGELOG for
backend/routing changes, push, then repeat Test 1 and the Parakeet rows of 13.2 (`wybench.py --conc 4 --n 400`).

### Example B: switching an assistant (done 2026-12-06: all 8 pipelines on Whisper Arc fast)

Not part of this SOP's automation. Per pipeline: Settings -> Voice assistants -> pipeline -> Speech-to-text. Keep Home
Assistant Cloud configured as the fallback. On 2026-12-06 the owner switched all 8 house pipelines to "Whisper Arc
fast" at once (no pilot stage); Parakeet and Kroko stay unassigned. Switching back to Cloud is the same setting
(section 11).

## 6) Verification Tests

### Test 1: rollout and a real transcription

```bash
kubectl -n home-automation get sts wyoming-parakeet wyoming-kroko wyoming-ov   # 2/2, 1/1 and 1/1
kubectl -n home-automation get pods -o wide | grep wyoming           # parakeet replicas on different nodes
kubectl -n home-automation exec wyoming-parakeet-0 -- /usr/src/.venv/bin/python3 -m wyoming_faster_whisper.health_check
```

Expected: all Ready; health_check exit 0. The startup probe already proved a DE + EN transcription per pod.

### Test 2: failover (Home Assistant -> Service -> pods)

Home Assistant's Wyoming STT opens a **new TCP connection per request** to the configured host:port
(`homeassistant/components/wyoming/stt.py`: `AsyncTcpClient` per `async_process_audio_stream`), has **no retry and no
connect/read timeout of its own**, and turns any `OSError` into an STT error for that one request. Pointing it at the
ClusterIP Service therefore load-balances per request across Ready pods (Cilium kube-proxy replacement).

| Event | Effect on HA requests |
|---|---|
| Rolling restart / node drain (graceful) | endpoint removed first, preStop `sleep 5` lets in-flight requests finish, the other replica serves. Measured: 0 errors (section 13.3, `restart` rows) |
| Process crash, node alive | in-flight request on that pod fails; new connections are refused instantly until the endpoint is removed (seconds) |
| Node power loss / network loss | pod stays in the Service until the node is marked NotReady (~40-50 s). Connections to it hang on the kernel connect timeout instead of failing: those voice requests stall. Nothing on the server side fixes this; the PDB does not help (involuntary) |

Pending tests (need the owner's explicit OK: direct, destructive cluster actions):

Run with load on (`wybench.py --conc 2 --duration 600` from `stt-bench` against the Service, and the HA-path
streamer against `stt.faster_whisper_2`), then count errors per second of the window:

```bash
# 1. unplanned crash of one replica (no preStop, no grace)
kubectl -n home-automation delete pod wyoming-parakeet-1 --grace-period=0 --force
# 2. node drain (graceful, PDB-guarded) of the node hosting one replica -- affects every pod on that node
kubectl drain k8s-nuc14-0X --ignore-daemonsets --delete-emptydir-data --timeout=10m
kubectl uncordon k8s-nuc14-0X
```

Expected from the design (table above): (1) the requests in flight on that pod fail and nothing else;
(2) zero failures. A real power-loss test (node off) is the only way to measure the ~40-50 s stall window.

## 7) Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Pod never Ready, startup probe failing | model download blocked (empty PVC) or a language model failed to load in `warmup.py` | `kubectl -n home-automation logs <pod> -c fetch-models`, then `-c app` (Parakeet) / `-c t4` (Kroko) |
| `--stt-library sherpa` fails at start (`sherpa_session.cfg`) | image older than 3.10.1 | pin >= 3.10.1 (gotcha 1) |
| English transcribed by Parakeet v2 | `WYO_WHISPER_MODEL` unpinned (`auto`) | pin `sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8` (gotcha 2) |
| `ModuleNotFoundError: wyoming_faster_whisper` in probes/init | missing `PYTHONPATH=/usr/src` | gotcha 3 |
| HA voice request stalls ~40-50 s | node lost, pod still in the Service endpoints | Test 2 table; nothing to fix server-side |
| `wyoming-ov-0` stuck in `Init:Error` | a file on the PVC does not match `pins.json`, or the PVC is empty | `kubectl -n home-automation logs wyoming-ov-0 -c prepare` lists the files; section 16.4 |

## 8) Diagnose Examples

### Diagnose Example 1: WyomingSttPodNotReady

```bash
kubectl -n home-automation get pods -o wide | grep -E 'wyoming-(parakeet|kroko|ov)'
kubectl -n home-automation describe pod <pod>
kubectl -n home-automation logs <pod> --all-containers --tail=100
```

### Diagnose Example 2: WyomingSttPodCrashLooping (OOM vs model load)

```bash
kubectl -n home-automation get pod <pod> -o jsonpath='{.status.containerStatuses[*].lastState.terminated.reason}'
```

`OOMKilled`: raise the memory limit (Parakeet RSS is 1.3-1.4 GiB; `wyoming-ov` uses 4.6 GiB when serving and peaks at
5.4 GiB while compiling at start, limit 8Gi). Anything else: read the previous log (`--previous`).

## 9) Health Check

```bash
kubectl -n home-automation get sts wyoming-parakeet wyoming-kroko wyoming-ov
kubectl -n home-automation logs wyoming-ov-0 -c prepare | tail -1        # "verified: ... nothing downloaded"
kubectl -n home-automation get pdb wyoming-parakeet                      # allowed disruptions 1
kubectl -n home-automation get endpointslice -l kubernetes.io/service-name=wyoming-parakeet
kubectl -n monitoring get prometheusrule wyoming-stt-alerts stt-probe-alerts
kubectl -n monitoring get cronjob stt-probe; kubectl -n monitoring logs job/$(kubectl -n monitoring get jobs -o name | grep stt-probe | tail -1 | cut -d/ -f2)
```

Whisper Arc fast end to end: section 17.4.

## 10) Security Check

- Services stay `ClusterIP`; never an HTTPRoute or LoadBalancer (unencrypted microphone audio).
- Pods: non-root uid 1000, read-only root filesystem, all capabilities dropped, no service-account token, seccomp RuntimeDefault.
- **Transcripts are logged at INFO** and reach Elasticsearch. Before any pipeline is switched, decide with the owner
  between a log-level override for the `wyoming_faster_whisper.dispatch_handler` logger and dropping those lines in
  the log pipeline (gate for Example B).
- F-13: the HA-token secret `wyoming-stt-hass` was removed with the Qwen servers on 2026-12-05; the token was never
  set, so nothing to revoke (section 15.2).
  `wyoming-ov` follows the same pod security (non-root, read-only root, caps dropped; it adds supplemental group 44
  for `/dev/dri/renderD128`, no privileged mode). Since F-21 it downloads nothing at start: the init container
  checks the packages and models on the PVC against sha256 pins in the ConfigMap, and the refill path uses hashed
  requirements and pinned Hugging Face revisions (section 16.4). The app container mounts the PVC read-only and
  keeps no compile cache, so nothing it does changes what the next start loads (security check 2026-12-05: no
  critical finding; the PVC-write bypass of the start check and the unbounded audio buffer were fixed the same
  day). Still open: code and models live on a PVC and in a ConfigMap, not in a baked image; the build-only
  packages on the PVC are not pinned; no NetworkPolicy (below).
- `wyoming-ov` never logs transcripts (timings only). Parakeet and Kroko still do (above).
- No NetworkPolicy in `home-automation` (namespace posture): any pod can open a Wyoming session, but only gets the
  transcript of audio it sends itself.

## 11) Rollback Plan

- Assistants: switch the pipeline STT back to Home Assistant Cloud in the HA UI (no cluster change).
- Image/config: `git revert <commit>`; the HelmRelease upgrade remediation rolls back.
- Remove entirely: take `./wyoming-stt/ks.yaml` out of `kubernetes/apps/home-automation/kustomization.yaml`, delete
  the three HA Wyoming entries, drop `wyoming-stt-alerts.yaml` (`docs/sops/app-decommission.md`; PVCs per
  `docs/sops/storage-safety.md`).

## 12) References

- `kubernetes/apps/home-automation/wyoming-stt/`, `kubernetes/apps/monitoring/kube-prometheus-stack/app/{wyoming-stt,stt-probe}-alerts.yaml`,
  `kubernetes/apps/monitoring/techo5-voice-exporter/app/stt-probe*.yaml`, `runbooks/tests/test-stt-probe-alerts.py`
- `docs/sops/phonon-tts.md` (the TTS counterpart), `docs/sops/monitoring.md` (Voice Assistants)
- https://github.com/OHF-Voice/wyoming-faster-whisper

## 13) Appendix: benchmark (2026-12-05)

### 13.1 Method

Method:

- 390 clips: 80 base commands (EN/DE, Phonon + Cloud TTS voices), 150 new (music titles, proper names, mixed EN/DE) from 10 local voices (macOS `say` + Phonon), 80 base clips with synthetic instrumental music at 10 dB SNR, 40 with synthetic music + sung vocal at 5 dB SNR, 40 **child-voice approximations** (pitch + formants +5 semitones; not real children).
- Real-time streaming: Wyoming audio chunks of 32 ms paced to the clock; latency = audio-stop (last chunk) -> transcript, new connection per request, from an in-cluster client pod. Clips carry 0.5-1.6 s of trailing silence, like HA's VAD tail before it sends audio-stop. `eos` = from the last voiced sample.
- Cloud baseline through HA's `/api/stt/stt.home_assistant_cloud` with a chunked upload at real time, 1 request at a time with >= 3 s gaps, at night only.
- Command accuracy: HA's read-only `conversation/agent/homeassistant/debug` (no execution): same intent/trigger + targets + slots as the reference text; wildcard triggers (`play {query}`) additionally need the exact words.

Totals: 7,060 local requests, 0 failures; Cloud 534 requests (night, low rate).

### 13.2 Thread sweep (1 replica, conc 1, 200 requests each; latency = audio-stop -> transcript)

| engine | n | fail | p50ms | p95ms | p99ms | maxms | eos_p50 | WER% | exact% | cmd% |
|---|---|---|---|---|---|---|---|---|---|---|
| kroko-t2 | 200 | 0 | 71 | 125 | 143 | 150 | 1026 | 11.7 | 61.5 | 69.0 |
| kroko-t4 | 200 | 0 | 65 | 109 | 126 | 146 | 1016 | 10.8 | 65.0 | 69.5 |
| kroko-t8 | 200 | 0 | 63 | 117 | 125 | 130 | 1067 | 8.9 | 71.5 | 75.5 |
| parakeet-t2 | 200 | 0 | 432 | 541 | 643 | 706 | 1436 | 12.1 | 69.0 | 74.0 |
| parakeet-t4 | 200 | 0 | 326 | 405 | 436 | 442 | 1292 | 15.8 | 63.0 | 68.5 |
| parakeet-t8 | 200 | 0 | 249 | 306 | 321 | 347 | 1224 | 15.0 | 67.0 | 70.5 |

### 13.3 Concurrency (eval = 1 replica; `parakeet-2rep`/`kroko-prod` = production shape via the Service; `restart` = load running through the GitOps rolling restart)

| engine | conc | round | n | fail | p50ms | p95ms | p99ms | maxms | eos_p50 | WER% | exact% | cmd% |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| kroko-prod | 4 | rep2 | 200 | 0 | 64 | 105 | 126 | 134 | 1037 | 10.4 | 67.0 | 74.0 |
| kroko-t4 | 2 | conc | 300 | 0 | 65 | 118 | 128 | 135 | 1026 | 12.0 | 64.3 | 70.7 |
| kroko-t4 | 4 | conc | 400 | 0 | 66 | 117 | 135 | 382 | 1039 | 12.1 | 62.8 | 69.2 |
| parakeet-2rep | 1 | rep2 | 150 | 0 | 254 | 328 | 356 | 363 | 1269 | 12.6 | 72.7 | 73.3 |
| parakeet-2rep | 2 | restart | 470 | 0 | 263 | 350 | 406 | 496 | 1271 | 11.6 | 67.2 | 72.3 |
| parakeet-2rep | 4 | rep2 | 400 | 0 | 262 | 395 | 492 | 557 | 1272 | 12.2 | 71.5 | 73.5 |
| parakeet-t4 | 4 | conc | 300 | 0 | 341 | 436 | 463 | 498 | 1328 | 14.5 | 64.3 | 70.0 |
| parakeet-t8 | 2 | conc | 300 | 0 | 250 | 312 | 371 | 437 | 1227 | 13.5 | 65.3 | 70.0 |
| parakeet-t8 | 4 | conc | 1000 | 0 | 259 | 330 | 360 | 384 | 1261 | 13.0 | 67.7 | 73.1 |

### 13.4 Through Home Assistant's STT API (real HA Wyoming client, full 390-clip pass, conc 1)

| engine | n | fail | p50ms | p95ms | p99ms | maxms | eos_p50 | WER% | exact% | cmd% |
|---|---|---|---|---|---|---|---|---|---|---|
| kroko-ha | 390 | 0 | 75 | 140 | 154 | 1611 | 1052 | 12.3 | 64.9 | 70.8 |
| parakeet-ha | 390 | 0 | 266 | 364 | 437 | 2499 | 1262 | 13.4 | 66.7 | 71.8 |

### 13.5 Accuracy, full 390-clip pass per engine vs Cloud

Cloud's latency columns are not comparable here (it endpoints by itself and usually answers before the stream ends, so they are negative); see 13.6.

| engine | lang | n | fail | p50ms | p95ms | p99ms | maxms | eos_p50 | WER% | exact% | cmd% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cloud | de | 196 | 1 | -416 | 66 | 1673 | 3160 | 561 | 7.7 | 83.6 | 86.7 |
| cloud | en | 194 | 0 | -320 | 65 | 1343 | 1619 | 608 | 8.7 | 74.2 | 75.3 |
| kroko-t4-full | de | 196 | 0 | 64 | 112 | 130 | 191 | 1099 | 12.4 | 66.8 | 74.0 |
| kroko-t4-full | en | 194 | 0 | 68 | 119 | 131 | 134 | 996 | 10.4 | 64.9 | 71.1 |
| parakeet-t8-full | de | 196 | 0 | 287 | 379 | 420 | 442 | 1322 | 15.5 | 67.3 | 71.9 |
| parakeet-t8-full | en | 194 | 0 | 248 | 357 | 399 | 425 | 1183 | 10.7 | 67.0 | 73.7 |

| cat | engine | n | fail | p50ms | p95ms | p99ms | maxms | eos_p50 | WER% | exact% | cmd% |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base | cloud | 80 | 1 | -447 | 55 | 1499 | 3160 | 561 | 1.0 | 94.9 | 95.0 |
| base | kroko-t4-full | 80 | 0 | 66 | 103 | 120 | 121 | 1117 | 3.2 | 86.2 | 87.5 |
| base | parakeet-t8-full | 80 | 0 | 298 | 389 | 412 | 425 | 1345 | 4.2 | 83.8 | 85.0 |
| bgm10 | cloud | 80 | 0 | -420 | 348 | 1343 | 1664 | 578 | 1.0 | 95.0 | 96.2 |
| bgm10 | kroko-t4-full | 80 | 0 | 66 | 115 | 130 | 191 | 1121 | 2.8 | 87.5 | 88.8 |
| bgm10 | parakeet-t8-full | 80 | 0 | 269 | 378 | 420 | 442 | 1328 | 2.2 | 90.0 | 88.8 |
| bgm5v | cloud | 40 | 0 | -512 | 48 | 1386 | 1386 | 537 | 16.8 | 80.0 | 80.0 |
| bgm5v | kroko-t4-full | 40 | 0 | 66 | 108 | 121 | 121 | 1120 | 1.6 | 92.5 | 92.5 |
| bgm5v | parakeet-t8-full | 40 | 0 | 242 | 327 | 331 | 331 | 1308 | 10.0 | 85.0 | 82.5 |
| child | cloud | 40 | 0 | -447 | 248 | 616 | 616 | 645 | 0.5 | 97.5 | 100.0 |
| child | kroko-t4-full | 40 | 0 | 66 | 104 | 122 | 122 | 1151 | 1.5 | 92.5 | 95.0 |
| child | parakeet-t8-full | 40 | 0 | 262 | 322 | 435 | 435 | 1330 | 5.5 | 82.5 | 80.0 |
| mixed | cloud | 50 | 0 | -160 | 36 | 41 | 41 | 609 | 20.0 | 30.0 | 26.0 |
| mixed | kroko-t4-full | 50 | 0 | 67 | 127 | 131 | 131 | 984 | 25.0 | 18.0 | 20.0 |
| mixed | parakeet-t8-full | 50 | 0 | 260 | 325 | 411 | 411 | 1173 | 30.7 | 24.0 | 32.0 |
| music | cloud | 50 | 0 | -255 | 598 | 2298 | 2298 | 517 | 15.5 | 70.0 | 70.0 |
| music | kroko-t4-full | 50 | 0 | 65 | 127 | 140 | 140 | 839 | 27.8 | 34.0 | 34.0 |
| music | parakeet-t8-full | 50 | 0 | 251 | 318 | 382 | 382 | 1054 | 21.6 | 52.0 | 52.0 |
| names | cloud | 50 | 0 | -253 | 65 | 1673 | 1673 | 574 | 9.3 | 70.0 | 86.0 |
| names | kroko-t4-full | 50 | 0 | 67 | 112 | 131 | 131 | 830 | 19.7 | 36.0 | 80.0 |
| names | parakeet-t8-full | 50 | 0 | 251 | 328 | 360 | 360 | 1057 | 22.0 | 36.0 | 76.0 |

### 13.6 User-perceived latency: from the last spoken word (`eos`)

Cloud endpoints by itself and answers ~0.57 s after the last word, usually before the stream ends. A plain Wyoming
server waits for HA's audio-stop (HA's VAD silence tail, 0.5-1.6 s in these clips) and is then fast. With
`--vad-endpointing 0.5` the server ends the utterance itself (and tells HA it needs no external VAD):

| engine (390 clips each) | eos P50 | eos P95 | eos P99 | failures | cmd% DE / EN |
|---|---|---|---|---|---|
| Cloud (HA API, night, <= 1 req / 3 s) | 572 ms | 1185 ms | 2488 ms | 1 error + 4 premature cut-offs | 86.7 / 75.3 |
| Kroko + `--vad-endpointing 0.5` | 685 ms | 886 ms | 1095 ms | 0 | 74.0 / 71.1 |
| Parakeet + `--vad-endpointing 0.5` | 864 ms | 1085 ms | 1351 ms | 0 | 74.0 / 73.7 |

Endpointing did not truncate commands (accuracy unchanged). Not enabled in production: it changes who decides the end of
an utterance for the Shows, which is an owner decision, and Parakeet stays slower than Cloud with it.

### 13.7 Cold start and footprint

| event | created -> Ready |
|---|---|
| Parakeet, first start (empty PVC: attach 12-14 s, download 46-114 s, load + DE/EN warm-up 6-15 s) | 73-134 s |
| Parakeet, restart with cached model | 15 s (rolling restart: 15-20 s per replica) |
| Kroko, restart with cached model | 12-20 s |

| engine | RSS | CPU while serving (continuous load) |
|---|---|---|
| Parakeet v3, 8 threads | 1.3-1.4 GiB per replica | ~0.4 core per concurrent stream (1.5 at conc 4) |
| Kroko, 4 threads | 0.3-0.4 GiB | ~0.15 core per stream (0.5 at conc 4) |

Caveat: all runs were at night with the STT node at ~17-28 % CPU. Daytime CI bursts (`ci-runner`, up to ~24 cores
cluster-wide) were not part of this run; repeat 13.3 during CI activity before switching (no Cloud traffic needed).

### 13.8 Acceptance targets

| target | Parakeet v3 (2 replicas, 8 threads) | Kroko |
|---|---|---|
| median post-speech <= 300 ms | met: 254-263 ms (HA path 266) | met: 64-66 ms |
| P95 <= 500 ms | met: 328-395 ms | met: 105-118 ms |
| P99 <= 1000 ms | met: 356-492 ms | met: 126-135 ms |
| 0 failures / 1000 | met: 0 / 4,000 | met: 0 / 2,670 |
| EN + DE at least Cloud quality | **not met**: commands DE 71.9 vs 86.7 %, EN 73.7 vs 75.3 %; plain commands 85 vs 95 % | **not met**: DE 74.0, EN 71.1 %; plain commands 87.5 % |
| concurrency 1 / 2 / 4 | tested | tested |
| cold start | measured (13.7) | measured |
| pod restart | graceful rolling restart under load: 0 errors (42 in-cluster + 15 HA-path requests inside the window) | not tested (1 replica) |
| node failure / drain | pending owner OK (Test 2) | - |
| mixed EN/DE | tested: poor for every engine (commands Parakeet 32 %, Cloud 26 %, Kroko 20 %) | tested |

Where local beats Cloud: loud sung music at 5 dB SNR (Kroko 92.5 %, Parakeet 82.5 %, Cloud 80 %), no premature
cut-offs, no failures, tighter tail. Where it loses: music titles and proper names, and German inflection near-misses
that HA's sentences reject ("Macht" for "mach", "Setzbrötchen", Parakeet's "Stop" for "stopp").

### 13.9 Recommendation

- Production configuration if/when a pipeline is switched: **Parakeet TDT 0.6B v3, 8 threads, 2 replicas on different
  nodes behind the Service (as deployed)**: meets every latency/reliability target, one model for EN + DE including mixed
  utterances, and clearly better than Kroko on music titles (commands 52 vs 34 %). Kroko is the low-latency, low-memory
  runner-up and the better choice only if server-side endpointing is wanted.
- Do **not** switch the household pipelines yet: recognition is ~10 points below Cloud on plain commands. First (a)
  add tolerant alternatives to the HA sentence triggers for the near-misses above (ha-agent), (b) get real recordings
  (section 14), (c) rerun this benchmark during CI load, then pilot one non-critical pipeline for a week.

## 14) Appendix: real TECHO5 recordings (none exist; owner decision)

All synthetic so far (Phonon, Cloud TTS, macOS voices). Options, least invasive first:

1. **Phone recordings by the household** (no system change): each person reads the 40 command phrases into a
   phone at the Show's position; also the only realistic source for **children's voices**, which this benchmark only
   approximates with a pitch/formant shift.
2. **HA `assist_pipeline: debug_recording_dir`** in `configuration.yaml`: records every pipeline run's audio per
   device as WAV. Needs an HA restart (do it inside the next planned HA update), records all household speech (privacy:
   time-box to a week, then delete), and the audio is exactly what STT receives from the Shows.
3. **Capture in the TECHO5 daemon** (ring buffer of the last utterance): techo5-agent change, a house build and a
   deploy per Show, each needing an explicit yes. Most effort, no HA change.

## 15) Appendix: F-13 larger models (evaluation, 2026-12-05)

**Verdict:** no engine meets both the accuracy and the latency targets; no pilot under the agreed rule (owner
decision on the options in the lane report). Results: section 15.3; full write-up in the lane report (techo5-pr-drafts `stt-local-evaluation-2026-12-05.md`, "F-13 results").

### 15.1 Test resources and cleanup (done 2026-12-05)

Owner decision 2026-12-05: no pilot, no Mac MLX retry (step C dropped); F-13 is closed. Cleanup via GitOps on
2026-12-05:

| Resource (`app/`) | What | Status |
|---|---|---|
| `helmrelease-qwen.yaml` (`wyoming-qwen`) | Qwen3-ASR 0.6B / 1.7B int4 ONNX (10320-10325, incl. the two HA name-biasing servers) | removed 2026-12-05 |
| `helmrelease-qwen-prompts.yaml` (`wyoming-qwen-p`) | Qwen prompt variants (10350-10355) | removed earlier the same day |
| `eval-scripts-configmap.yaml` (`wyoming-stt-eval-scripts`) | Qwen init/launcher scripts (`fetch_hf.py`, `serve_quiet.py`) | removed 2026-12-05 (only Qwen used it) |
| `secret-hass.sops.yaml` (`wyoming-stt-hass`) | HA token for name biasing; never set (empty), so no HA token exists to revoke | removed 2026-12-05 |
| `helmrelease-ov.yaml` (`wyoming-ov`) | F-13: Whisper large-v3-turbo INT8 via OpenVINO GenAI on the nuc14-02 Arc, minimal Wyoming bridge with four prompt-variant ports (10330-10333) | **rebuilt 2026-12-05 (F-21)** as the candidate engine "Whisper Arc fast", one port 10330 (section 16) |
| `ov-whisper-configmap.yaml` (`wyoming-stt-ov`) | OpenVINO bridge scripts | F-13 scripts (`fetch.py`, `convert.py`, `server.py`) replaced by the F-21 set (section 16.4) |
| `eval-prompts.sops.yaml` (`wyoming-stt-eval-prompts`) | prompt texts (Music Assistant artists/playlists, HA names snapshot) | removed 2026-12-05 with the F-13 bridge (prompts gained +/- 1 point) |
| `helmrelease-bench.yaml` (`stt-bench`) | benchmark client | **kept** (idle, 50m CPU): needed again for a pilot check; owner decision |

PVCs deleted 2026-12-05 (Longhorn, reclaim `Delete`, each first checked: no pod mounting it, Longhorn volume
`detached`, no VolumeAttachment; models only): `data-wyoming-qwen-p-0` (8 Gi),
`data-wyoming-ov-wyoming-ov-{int8,fp16,npu}-0` (6 Gi each), `data-wyoming-ov-wyoming-ov-de-0` (10 Gi) = 36 Gi
(the 46 Gi stated earlier was a miscount). Also deleted 2026-12-05 with owner approval, after the Qwen removal
orphaned it: `data-wyoming-qwen-0` (8 Gi, PV and Longhorn volume gone with it). Total freed: 44 Gi. Still present:
`data-wyoming-ov-0` (6 Gi, in use by `wyoming-ov`).

F-21 is done: `wyoming-ov` and `data-wyoming-ov-0` stay as the production engine (sections 16-17), with alerts
(`wyoming-stt-alerts.yaml` now matches `wyoming-(parakeet|kroko|ov)-<ordinal>`).

Transcripts: `wyoming-ov` does not log transcripts (the bridge logs timings only). Parakeet and Kroko still
log them at INFO (open, section 10).

### 15.2 HA name biasing (historical)

Qwen's `--hass-token` name biasing was wired via the SOPS secret `wyoming-stt-hass` but the owner never set the
token, so it never ran; the offline names snapshot in `wyoming-stt-eval-prompts` was used instead. Secret and
servers removed 2026-12-05. A future biasing pilot needs a long-lived token of an administrator user in a new SOPS
secret (never a Secret-held HA URL, see the gotchas in 15.3).

### 15.3 Results (390 clips, same harness and intent scorer as section 13)

| engine | plain | DE | EN | music | names | mixed | P50 / P95 / P99 ms (conc 1) |
|---|---|---|---|---|---|---|---|
| Cloud (stored) | 95.0 | 86.7 | 75.3 | 70.0 | 86.0 | 26.0 | - |
| Qwen3-ASR 0.6B streaming + `--vad-clip` | 87.5 | 64.8 | 77.8 | 34.0 | 74.0 | 24.0 | 175 / 513 / 611 |
| Qwen3-ASR 1.7B streaming | 88.8 | 71.9 | 80.9 | 40.0 | 92.0 | 40.0 | 584 / 1027 / 1202 |
| Qwen3-ASR 1.7B batch | 90.0 | 73.5 | 82.0 | 40.0 | 92.0 | 40.0 | 1021 / 1287 / 1408 |
| Whisper large-v3-turbo INT8, Arc (OpenVINO) | 95.0 | 85.7 | 84.0 | 74.0 | 92.0 | 34.0 | 880 / 954 / 995 |
| Whisper large-v3-turbo INT8, NPU (100 req.) | 93.8 | 86.3 | 89.8 | 82.4 | 94.1 | 40.0 | 1857 / 1970 / 2069 |
| primeline turbo German INT8, Arc | 96.2 | 83.7 | 83.0 | 78.0 | 82.0 | 26.0 | 927 / - / - (GPU shared) |

- Whisper INT8 on Arc: 0 / 1,000 failures at concurrency 2 (P50/P95/P99 1138 / 1733 / 2166 ms); burst of two
  simultaneous commands 1749 / 2035 / 2155 ms (one pipeline serialises). The ~0.9 s floor is the 30 s encoder window.
- Prompts (Music Assistant artists, HA names snapshot): Whisper +/- 1 point; Qwen 0.6B worse (plain -6..-10);
  Qwen 1.7B +3 with names.
- All new engines produce text on silence/noise/music-only (Whisper "Vielen Dank.", Qwen invented sentences): a VAD
  gate is required before any use.
- Footprint: Qwen 0.6B 1.4-1.7 GiB, streaming ~4.6 cores while talking; 1.7B 2.8-3.1 GiB; Whisper INT8 Arc 3.0 GiB,
  0.2 core; NPU 5.1 GiB. Cold start: Arc compile 15-20 s, NPU 229 s.
- Gotchas: the community INT4 NPU export (`FluidInference/...-ov-npu`) fails in GenAI 2026.5 ("Stateful models without
  beam_idx"), use the official INT8 IR; the OpenVINO HelmRelease needs `disableWait` or a slow NPU compile makes Helm
  uninstall/reinstall the release; Flux post-build substitution eats `${VAR}` in ConfigMap scripts (write them in
  Python); a Secret-held HA URL trips the pre-commit literal scan (use `home-assistant.home-automation.svc:8123`).
- Mac mini MLX (step C) not run: host under memory pressure with Playwright runs active (ollama-agent thresholds);
  owner decision 2026-12-05: not retried.

## 16) Appendix: F-21 Whisper speed review on the Arc and the candidate engine "Whisper Arc fast" (2026-12-05)

**Verdict:** Whisper large-v3-turbo INT8 on the Arc reaches the latency targets with a 10 s encoder window plus an
"encoded silence" tail and an early final pass: on the deployed engine P50 / P95 / P99 after audio end are
1 / 255 / 402 ms over the 390 clips and 1 / 374 / 525 ms at concurrency 2 (1,000 requests, 0 failures). Recognition drops about 1.3 points
(83.6 % overall, Cloud 81.0 %); German stays inside the 3-point margin (84.7 %), plain commands miss it by one clip
(91.2 %, limit 92.0). The configuration runs as `wyoming-ov` and is registered in Home Assistant as "Whisper Arc
fast" (`stt.whisper_arc_fast`), assigned to all 8 house pipelines since 2026-12-06 (owner, no pilot stage). Full write-up: lane report
(techo5-pr-drafts `stt-local-evaluation-2026-12-05.md`, "F-21 speed review").

### 16.1 Where the 0.9 s goes (stock 30 s model, 40 clips, GPU idle before each request)

| Stage | Time |
|---|---|
| Bridge audio conversion | 1-2 ms |
| Feature extraction (CPU) | 9 ms |
| Encoder (Arc), fixed 30 s window | 827 ms (87 %) |
| Decoder (about 9 tokens, 10-14 ms each) | about 120 ms |
| Detokenise / sampling | 1 ms |

- Encoder time by window (separate sweep, hence 820 not 827 ms): 30 s 820 ms, 20 s 502, 15 s 355, 10 s 230, 8 s 189, 6 s 145, 5 s 132.
- Arc power state (all three nodes): `rps_max_freq_mhz` 1500 of `rps_RP0_freq_mhz` 2200, boost 2200, RC6 when idle.
  A single request after a pause is boosted (the numbers above); back-to-back load runs at about 1250 MHz and the
  30 s encoder takes about 1150 ms. CPU governor `powersave` / `balance_power`. Read with
  `cat /sys/class/drm/card0/gt/gt0/rps_*_freq_mhz` from any pod on the node. Not changed (host setting).
- The Arc on nuc14-02 is shared with Frigate. The 300 ms early-pass variant measured under daytime CI load and in
  the evening gave 1 / 332 / 397 and 1 / 352 / 401 ms.

### 16.2 What works and what does not

| Variant (390 clips, same scorer) | plain | DE | EN | all | P50 / P95 / P99 ms after audio end |
|---|---|---|---|---|---|
| 30 s window (F-13 baseline) | 95.0 | 85.7 | 84.0 | 84.9 | 880 / 954 / 995 |
| 10 s window + tail, no early pass | (same model) | | | | 322 / 359 / 388 |
| 10 s window + tail, early pass at 300 ms | 91.2 | 84.2 | 82.5 | 83.3 | 1 / 352 / 401 |
| **10 s window + tail, early pass at 200 ms (deployed)** | 91.2 | 84.7 | 82.5 | 83.6 | 1 / 255 / 402 (lab pod 1 / 273 / 396) |
| 10 s window + tail, early pass at 100 ms | 91.2 | 84.7 | 82.5 | 83.6 | 1 / 180 / 386 |
| 10 s window + tail, beam 2 (offline) | 91.2 | 83.7 | 83.0 | 83.3 | about 60 ms slower |
| 6 s window + tail, early pass at 300 ms | 92.5 | 78.6 | 84.5 | 81.5 | 1 / 212 / 248 (239 / 280 / 290 without early pass) |
| 8 s window + tail (offline) | 90.0 | 83.2 | 82.5 | 82.8 | not run |
| 10 s / 8 s / 6 s window without tail (offline) | 71.2 / 40.0 / 13.8 | 66.8 / 40.3 / 13.3 | 74.2 / 57.2 / 35.6 | 70.5 / 48.7 / 24.4 | not run |

- **Short window alone breaks turbo** (repeats and invented text). The tail fixes it: the short encoder's output is
  concatenated with the mean state of the original encoder at the remaining positions, so the decoder still sees
  1500 positions ending in encoded padding. Calibration audio matters: tail from pure silence or synthetic noise
  79 %, from public speech (FLEURS dev, DE + EN, 200 segments) 81.5 %, at 6 s. Separate DE / EN tails: no gain.
- **6 s window:** fastest, but German is 5 points outside the margin. Not used.
- **Early final pass:** Silero VAD (`pysilero-vad`) in the bridge; `OV_EARLY_MS` after speech ends the final pass
  starts, the result is returned at audio-stop. A pass is discarded if speech resumes (24 of 390 requests at 200 ms,
  34 at 100 ms). Early passes run only while the audio fits the short window: on the 30 s model discarded passes
  queued up (9.8 s instead of 3.4 s after audio end on 31-36 s clips with many pauses).
- **VAD gate:** less than 160 ms of speech returns an empty transcript without running the model. Silence, room
  noise and music-only: 0 / 30 non-empty on the deployed engine (F-13 without gate: 30 / 30).
- **Concurrency and burst, deployed engine:** concurrency 2 1 / 374 / 525 ms over 1,000 requests; two commands ending
  together 3 / 360 / 463 ms (F-13: 1749 / 2035 / 2155).
- **Two pipelines on the one Arc are worse:** concurrency 2 7 / 474 / 657 ms, burst 164 / 391 / 472 ms (one pipeline
  in the same lab pod, early pass at 300 ms: 1 / 322 / 421 and 2 / 344 / 434). Keep `OV_POOL=1`; more instances
  belong on other nodes, for failover.
- **Long audio** (44 clips of 5-36 s built from bench commands): the 10 s model is clean up to 9.5 s; above 9.7 s
  the 30 s model takes over and gives the stock server's transcripts word for word, about 1.3 s after audio end.
  The 30 s model itself drops whole sentences on 14-20 s of back-to-back commands (5 of 10 clips, same on the stock
  server). HA ends a command after 15 s.
- **No gain:** static input shapes (slower: 1022 vs 820 ms), f32 precision (about 1900 ms), LATENCY hint, queue
  throttle, auto language, beam 2, `max_new_tokens`. INT4 / distilled decoders were not tried: the decoder is 12 %.
- **From the last spoken word:** 0.98 s median (F-13 1.87 s, Cloud 0.57 s). The rest is HA's wait for silence
  (default 0.7 s; "aggressive" 0.25 s). With clips cut 0.25 s after the last word: 0.63 s with the early pass at 200 ms (360 / 428 / 465 ms after audio end: the pass no longer starts before audio end), 0.55 s at 100 ms (285 / 373 / 397 ms). Not changed in HA.

### 16.3 Tail calibration is not bit-reproducible

`ctx_build.py` was rerun end to end twice. The tails differ from the measured one by 0.04 % and 0.13 % (mean,
relative) and from each other by 0.14 %: the calibration runs the encoder on the GPU. The rebuilt model scores the
same in every slice (388 of 390 identical transcripts). The model surgery is byte-reproducible from a given tail,
so `tail_fleurs.npy` (sha256 `c2c3aa56...`, on the PVC under `/data/f21/` and with the lane's raw results) is what
makes the measured build reproducible.

### 16.4 Operating the production engine (`wyoming-ov`, "Whisper Arc fast")

| Item | Value |
|---|---|
| Workload | StatefulSet `wyoming-ov` (pod `wyoming-ov-0`, PVC `data-wyoming-ov-0`, 1 replica, nuc14-02, one `gpu.intel.com/i915` slot; requests 250m / 4800Mi, limit 8Gi: 4.6 GiB in use while serving, 5.4 GiB peak while compiling at start) |
| Endpoint | `wyoming-ov.home-automation.svc.cluster.local:10330` (ClusterIP, Wyoming) |
| Image | `openvino/ubuntu24_runtime:2026.5.0` pinned by digest (OpenVINO GenAI 2026.5, Arc compute runtime) |
| Code and pins | ConfigMap `wyoming-stt-ov`: `server_fast.py` (bridge, v4 with `/metrics` since 2026-12-06), `prepare.py`, `pins.json`, `requirements.txt`, `ctx_build.py`, `health.py`. Reloader restarts the pod when it changes (about 55 s without STT). The pins cover the PVC only, so editing a script keeps the start check valid |
| Home Assistant | Wyoming entry "Whisper Arc fast" (`stt.whisper_arc_fast`); since 2026-12-06 the STT of all 8 house pipelines |
| Probes | startup: port open (it opens only after both models are compiled and warmed up); readiness / liveness: Wyoming Describe/Info round trip (`health.py`) |
| Alerts | `wyoming-stt-alerts.yaml` covers `wyoming-ov-0` (not ready, crash loop, restarted) and the bridge metrics; `stt-probe-alerts.yaml` the end-to-end probe (section 17) |
| CPU | 250m requested (cluster CPU requests are at 90-94 %); up to 1.9 cores while transcribing |
| Logs | one line of timings per request (`req mode=early how=early model=short ... after_stop=1ms`), never the transcript |

**Start-up, no downloads.** The `prepare` init container hashes the two runtime packages (`wyoming` 1.12.0,
`pysilero-vad` 3.4.1), the 19 files of the stock model (`OpenVINO/whisper-large-v3-turbo-int8-ov` at revision
`b568445d`) and the short-window build (encoder, its config, the tail) and compares them with `pins.json`. Any
difference fails the pod with the list of files; nothing is fetched. The other files of the short-window model
must be links to the pinned stock files. The server runs with `HF_HUB_OFFLINE=1`.

**The app cannot change what the next start loads.** It mounts the PVC read-only, keeps no OpenVINO compile cache
(`OV_CACHE_DIR` unset) and writes Python bytecode only to `/tmp` (`PYTHONPYCACHEPREFIX`), so both models are
compiled at every start (ready about 50 s after the pod is created). The checker runs as `python3 -I` and imports nothing from the PVC.
Not covered: the build-only packages next to the two runtime packages in `/data/pylib` are not pinned (only the
init container can write there), and there is no NetworkPolicy in the namespace (section 10).

**Settings** (env of the `app` container; `OV_LONG_AFTER_SEC` and `OV_MAX_AUDIO_SEC` are script defaults, not set in
the HelmRelease): `OV_MODEL` / `OV_MODEL_LONG` (the 10 s build and the stock model), `OV_DEVICE`, `OV_LISTEN`
(`port:mode[@early_ms]`), `OV_EARLY_MS` (delay of the early final pass after the server's own end of speech),
`OV_VAD_MIN_SPEECH_MS` (gate: less speech than this returns an empty transcript), `OV_CTX_SEC` /
`OV_LONG_AFTER_SEC` (audio longer than window minus 0.3 s goes to the 30 s model), `OV_POOL` (pipelines of the short
model; a second one on the same Arc did not help), `OV_MAX_AUDIO_SEC` (audio beyond 120 s is ignored),
`OV_NAME` (the name HA gives the STT entity).

**Empty or damaged PVC** (pod stuck in `Init:Error`, log lists missing files):

1. Set `OV_PREPARE: build` on the `prepare` init container, commit, push. It installs the hashed requirements,
   downloads the stock model at the pinned revision, downloads FLEURS dev (DE + EN, about 400 MB, pinned revision)
   and calibrates the tail on the Arc, then builds the 10 s model (3.5 min in the test of 2026-12-05, which ran
   in a lab pod on an empty directory, before step 2 was made to end with an error).
2. The rebuilt model is not bit-identical (section 16.3), so the init container still ends with an error, by
   design, and prints the new checksums (`kubectl logs wyoming-ov-0 -c prepare`). Put them into `pins.json`, set
   `OV_PREPARE` back to `verify`, commit, push. The pod starts once the pins match.
3. To get the measured build back bit for bit instead, restore `tail_fleurs.npy` (sha256 `c2c3aa56...`, kept with
   the lane's raw results) to `/data/f21/` before step 1: the model surgery itself is byte-reproducible.

**Leftover:** `/data/ov-cache` on the PVC (old compile cache, more than 2 GiB) is no longer read. Delete it from a
pod that mounts the PVC read-write when convenient (the app container cannot).

**Bumping anything** (image, GenAI, model revision, packages): change the pin, rebuild in a lab pod, rerun the
390-clip pass and the 1,000-request run before the candidate is updated. A new GenAI version may change how the
window is read from `preprocessor_config.json`.

### 16.5 Lab work (evaluation only)

Experiments never run inside `wyoming-ov-0`. Use a lab pod: `helmrelease-ov-lab.yaml` from git history (commit
`ee271bced`): same image, one Arc slot on nuc14-02, the `wyoming-ov` PVC, 12 Gi limit, `sleep infinity`; copy scripts
in with `kubectl cp`, run with `kubectl exec`, remove it afterwards.

```bash
# another window (models for comparison go to the lab pod's emptyDir, the tail is reused from /data/f21)
python3 /lab/ctx_build.py /data/models/whisper-large-v3-turbo-int8-ov /lab/models/t6f 6
# a bridge with several variants on separate ports (mode[@early_ms])
OV_MODEL=/data/f21/whisper-large-v3-turbo-int8-w10 OV_CTX_SEC=10 OV_MODEL_LONG=/data/models/whisper-large-v3-turbo-int8-ov \
OV_CACHE_DIR=/lab/cache OV_LISTEN=10360:plain,10361:vad,10362:early@300,10363:early@200 python3 /lab/server_fast.py
```

Gotchas:

- A second pipeline plus a CPU compile inside `wyoming-ov-0` exceeded its limit (then 6 Gi) once (OOM kill, 2026-12-05).
- Compiled encoders are not freed reliably inside one Python process; a sweep over many variants needs a process
  per variant or about 1 GiB of limit per variant.
- Keep the encoder batch dimension dynamic; the static-shape encoder is about 25 % slower on the Arc.
- GenAI reads the window from `preprocessor_config.json` (`chunk_length`, `n_samples`, `nb_max_frames`); the build
  script patches it.
- Measure one thing at a time: the Arc is one GPU, and a compile or a second client shows up in P95 / P99.
- Home Assistant names the STT entity after the Wyoming program name (`OV_NAME`).

### 16.6 Open items (production since 2026-12-06; owner decisions, lane report)

All 8 pipelines switched on 2026-12-06; Cloud stays the way back (section 11). Now production risks, not pilot items:
**a single replica with no failover** (a second replica on another node, or an automatic fallback); a CPU request of
about 500m if CI load on nuc14-02 slows it (the Arc is shared with Frigate and CI shards); a baked image instead of
PVC + pins. Still open: "Stop" as an alternative to "stopp" in HA's German sentences, HA's "aggressive"
finished-speaking setting, and the open items of section 13.9 (real recordings, fallback design).

## 17) Observability of "Whisper Arc fast" (production since 2026-12-06)

Since 2026-12-06 `stt.whisper_arc_fast` is the STT of all 8 house pipelines, with one replica and no failover. A pod
that is Ready can still fail to transcribe (GPU hang, wrong model, HA's Wyoming entry broken), so two more signals sit
on top of the pod alerts: the bridge's own `/metrics` and a synthetic request through Home Assistant every 30 minutes.

### 17.1 Bridge metrics (`server_fast.py` v4, port 9330)

Stdlib-only Prometheus endpoint (the image has no `prometheus_client`), scraped through Service + ServiceMonitor
`wyoming-ov-metrics` (`app/ov-metrics.yaml`, job `wyoming-ov-metrics`, 30 s). It is a plain Service on purpose:
a port in the HelmRelease would add a containerPort and a second pod restart. **Counts and timings only. No text,
transcript or language ever appears in a metric or label.**

| Metric | Type | Meaning |
|---|---|---|
| `ov_whisper_requests_total{how,model}` | counter | finished requests; `how` = `early` (early final pass), `full` (pass after audio-stop), `no-speech` (VAD gate, model not run); `model` = `short` / `long` / `none` |
| `ov_whisper_after_stop_seconds` | histogram | audio-stop to transcript, speech requests only (what the user waits for) |
| `ov_whisper_request_duration_seconds` | histogram | audio-start to transcript (includes speaking time) |
| `ov_whisper_inference_seconds{model}` | histogram | one model pass incl. queue wait, every pass incl. discarded early ones |
| `ov_whisper_audio_seconds_total`, `ov_whisper_speech_seconds_total` | counter | audio received / VAD speech |
| `ov_whisper_early_passes_discarded_total` | counter | early passes thrown away because speech resumed |
| `ov_whisper_errors_total{stage}` | counter | `inference` (the model pass raised) or `request` (anything else in the audio-stop path); the request still fails as before |
| `ov_whisper_model_loaded{model}`, `ov_whisper_ready` | gauge | models compiled; ready = Wyoming port listening. The models load in a worker thread, so `/metrics` answers with ready 0 during the ~40 s compile |

All counter series exist from the start at 0, so `increase()` sees the first error. The per-request log line
(`req mode=... after_stop=...`) is unchanged. The probe's 4 requests per hour are included in the counts.

### 17.2 Synthetic probe through Home Assistant (CronJob `monitoring/stt-probe`)

`kubernetes/apps/monitoring/techo5-voice-exporter/app/stt-probe.yaml` runs at :07 and :37 (the owner chose 30 min,
not 5). It sends `stt-probe-de.wav` ("Wie spät ist es?") and `stt-probe-en.wav` ("What time is it?") from
ConfigMap `stt-probe-clips` to `POST /api/stt/stt.whisper_arc_fast` (`X-Speech-Content: format=wav; codec=pcm;
sample_rate=16000; bit_rate=16; channel=1; language=de|en`). It sends raw PCM, as the Assist pipeline does. It pushes
to the Pushgateway (job `stt-probe`, grouping `engine`, `lang`):

| Metric | Meaning |
|---|---|
| `stt_probe_success` | 1 = HTTP 200 and `result: success` |
| `stt_probe_text_ok` | 1 = success and the normalised text (lower case, no punctuation) matches; always 0 when success is 0 |
| `stt_probe_latency_seconds` | request to response (the whole clip is uploaded at once, so this is a full model pass + HA); `NaN` on failure |
| `stt_probe_last_run_timestamp_seconds` | when the run finished (a timestamp, never an age: docs/sops/monitoring.md, Pushgateway rule 1) |

- **Engines** are a label: `STT_PROBE_ENGINES="whisper_arc_fast=stt.whisper_arc_fast"` (comma-separated
  `label=entity`). `stt.home_assistant_cloud` is deliberately not probed (Cloud cost/limits, owner 2026-12-06). To
  add an engine later, extend the variable and add an `absent()` guard for it in `stt-probe-alerts.yaml`.
- **Token:** the HA token of `techo5-voice-exporter` (secret key `HA_TOKEN` only, mounted read-only as a file at
  `/secrets/HA_TOKEN`, never printed). Any HA user may call the STT API.
- **Job result:** a failed probe is a metric, not a failed Job. The Job fails only when the push fails. The log has
  one line per engine and language and prints the transcript only on a mismatch (synthetic clip, no personal data).
- **Clips:** Piper TTS, Thorsten (CC0) and LJ Speech (public domain) voices, 0.5 s silence + phrase + 1.0 s silence,
  16 kHz mono. No household recordings. Piper adds random noise per synthesis: one EN render came back as "Wipe time
  is it?", so check any new clip several times against the engine before committing it.

### 17.3 Alerts (category `voice`, all to Telegram)

| Alert | File | Condition | Severity |
|---|---|---|---|
| SttProbeFailing | `stt-probe-alerts.yaml` | `text_ok` 0 (failed or wrong text) on 2 consecutive runs | critical |
| SttProbeSlow | `stt-probe-alerts.yaml` | latency > 2 s on 2 consecutive runs | warning |
| SttProbeStale | `stt-probe-alerts.yaml` | no run for > 75 min | warning |
| SttProbeAbsent | `stt-probe-alerts.yaml` | no `whisper_arc_fast` series for 75 min (e.g. Pushgateway restarted and the probe cannot push) | warning |
| WhisperArcFastErrors | `wyoming-stt-alerts.yaml` | any `ov_whisper_errors_total` increase in 15 min | warning |
| WhisperArcFastSlow | `wyoming-stt-alerts.yaml` | after-stop P95 over a 30 min window > 1 s with at least 5 speech requests, holding 15 min | warning |
| WhisperArcFastMetricsDown / Absent | `wyoming-stt-alerts.yaml` | scrape `up == 0` 10 min / no target 15 min | warning |
| WyomingSttPodNotReady / CrashLooping / Restarted | `wyoming-stt-alerts.yaml` | pod set (unchanged, matches `wyoming-ov-0`) | critical / critical / warning |

"Two consecutive runs" means the value now and the value 31 minutes ago are both bad, and their run timestamps lie
one run apart (0 < delta < 40 min). Without that check a stale value from a probe that stopped would count twice,
and a bad-good-bad sequence would pair the two bad runs. **If the schedule changes, change `offset 31m` with it.**
Tests: `python3 runbooks/tests/test-stt-probe-alerts.py` (17 promtool cases, 9 mutants that must each be caught;
also run by `runbooks/tests/run-all.sh`).

### 17.4 Dashboard and verification

Grafana **Voice Assistants**, row "Whisper Arc fast": probe result / latency / age, bridge ready, bridge errors
(stats); requests per minute by result, after-stop P50 / P95, early-pass and no-speech share, errors and discarded
early passes, probe latency and result history.

```bash
# bridge metrics (from any pod in the cluster, or via the API proxy)
kubectl get --raw '/api/v1/namespaces/home-automation/services/wyoming-ov-metrics:9330/proxy/metrics' | grep -E '^ov_whisper_(ready|requests_total|errors_total)'
# run the probe now instead of waiting for :07/:37
kubectl -n monitoring create job --from=cronjob/stt-probe stt-probe-manual-$(date +%s)
kubectl -n monitoring logs -l app.kubernetes.io/component=stt-probe --tail=4
# what Prometheus has
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=stt_probe_text_ok'
```

**Diagnose SttProbeFailing:** read the probe log (HTTP status or the wrong transcript). `HTTP 401` = the exporter's
HA token was revoked (VoiceHAPollFailing fires too). `HTTP 404/400` = the entity id changed (HA entry renamed). A
`result error` or timeout with a Ready pod = look at `kubectl -n home-automation logs wyoming-ov-0 -c app | grep -E
"req |ERROR"`. The way back for the house is to switch the pipelines to Cloud STT in HA (section 11); that is an
owner decision.

**Rollback** of the observability alone: `git revert` the commits. Reverting the bridge commit restarts `wyoming-ov-0`
once (Reloader, about 55 s without STT).

### 17.5 Deployment record

Deployed 2026-12-06 between 01:07 and 01:14 CET: commits `9624ddceb` (bridge `/metrics`), `2c6482b6c` (probe), `7bbb9f0bd`
(alerts), `058d0f526` (promtool tests), `b4e6e7c15` (dashboard), `4f3df9569` (fix: clip base64 on one line).

- **Restart:** Reloader restarted `wyoming-ov-0` at 01:08:07, and it was Ready at 01:08:47 (about 40 s without STT). The
  start check passed ("verified: 2 packages, 19 model files, 4 short-window files match the pins; nothing
  downloaded"), and `/metrics` answered before the models had compiled.
- **First probe run** (01:37, scheduled): DE `success=1 text_ok=1` 0.483 s, EN `success=1 text_ok=1` 0.369 s. Bridge
  log for those two requests: `how=early`, `after_stop` 409 / 334 ms. Because the clip is uploaded at once, the early
  pass starts at once and the probe measures a full model pass.
- **Gotcha:** `binaryData` must be one unbroken base64 line per key. A folded `>-` scalar joins the lines with spaces,
  the API server rejects it ("illegal base64 data"), and the whole Kustomization fails its dry-run. Python's
  `b64decode` ignores the spaces, so check with `validate=True` or `kubectl apply --dry-run=server`.
- **Open (owner):** a dedicated non-admin HA user for the exporter and the probe (the shared token carries admin
  rights; the exporter's pipeline-debug reads need admin, the probe does not). Optional bridge hardening (security
  review 2026-12-06, no critical finding): one overall timeout and a line cap on the `/metrics` header read. Not
  applied yet, because applying it restarts the pod.

## 18) Appendix: room-name prompt for "Whisper Arc fast" (measured 2026-12-06, not rolled out)

**Verdict: no rollout.** A Whisper initial prompt with the room and floor names (HA area registry incl. aliases)
plus command words did not pass the acceptance rule (plain and German must not drop, names must improve, latency in
target). German dropped, names did not improve, and the rooms slice gained one clip. Production stays on bridge v4
without a prompt. Owner request 2026-12-06: real speech mishears room names ("Wohnzimmer" -> "Mondsaber", "Guest room
light" -> "gastro blight") and falls through to the LLM.

### 18.1 What was tested

- **API:** OpenVINO GenAI 2026.5 `WhisperGenerationConfig.initial_prompt` (also `hotwords`; GenAI puts both after
  `<|startofprev|>`, `initial_prompt` for the first 30 s window only, which is all HA audio). It only changes the
  decoder prefix, so it works unchanged with the 10 s window + tail, the early final pass and the 30 s fallback.
  `get_generation_config()` returns a fresh copy per call, so a prompt cannot leak between requests.
- **Bridge v5** (not deployed): `OV_PROMPT_DE` / `OV_PROMPT_EN` env, chosen by the Transcribe language (none = no
  prompt), token count checked at start against `OV_PROMPT_MAX_TOKENS` (160), gauge `ov_whisper_prompt_tokens{lang}`,
  prompt text never logged. Without the env it gives the v4 results clip for clip (row A).
- **Prompts:** natural comma lists, EN 99 tokens, DE 130 tokens (Whisper allows 223).
- **Bench:** lab pod (section 16.5, PVC mounted read-only), production settings (10 s + tail, early pass 200 ms, VAD
  gate 160 ms, 30 s fallback), two bridge processes one after the other, same 390 clips, F-21 harness and HA dry-run
  scorer. The house pipelines were on Cloud STT during the runs (owner), so no live traffic shared the Arc.
  "rooms" = the 192 clips whose reference names a room or floor.

### 18.2 Results

| variant | conc | n | DE | EN | plain | music | names | mixed | children | bg music | rooms | all | P50 / P95 / P99 ms after audio end |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A no prompt (v5 = v4) | 1 | 390 | 84.7 | 82.5 | 91.2 | 74.0 | 90.0 | 42.0 | 92.5 | 94.2 | 85.0 | 83.6 | 1 / 257 / 391 |
| B room prompt | 1 | 390 | 83.2 | 82.0 | 91.2 | 74.0 | 90.0 | 36.0 | 90.0 | 94.2 | 85.6 | 82.6 | 1 / 244 / 379 |
| A no prompt | 2 | 300 | 87.8 | 83.8 | 93.2 | 76.9 | 88.1 | 42.9 | 100.0 | 92.2 | 87.2 | 86.0 | 1 / 346 / 448 |
| B room prompt | 2 | 300 | 84.2 | 84.5 | 90.2 | 78.4 | 95.7 | 34.9 | 93.5 | 97.8 | 86.9 | 84.3 | 1 / 333 / 469 |
| A long clips (30 s model) | 1 | 44 | 86.4 | 90.9 | - | - | - | - | - | - | 90.2 | 88.6 | 174 / 3308 / 3874 |
| B long clips (30 s model) | 1 | 44 | 90.9 | 90.9 | - | - | - | - | - | - | 92.7 | 90.9 | 179 / 2916 / 4906 |

The concurrency-2 rows draw 300 random clips per variant (different mixes), so the full 390-clip pass at concurrency 1
is the comparison. 0 failures in every run.

- **Changed clips (390 pass):** 1 fixed ("in der Küche", A heard "Kirche"), 5 broken: "stopp" -> "Stop", "Avocado
  Toast"/"Shopping List" hyphenated (twice), "Brezeln" -> "Brezolm", "Spiel atemlos" -> "Spielatemlos". The prompt
  nudges spelling and compounds, which HA's sentence matching punishes.
- **Latency:** no cost measurable after audio end (the decoder prefill of 100-130 tokens is about 25 ms per pass,
  mostly hidden by the early pass).
- **Silence / noise / music-only (30 each):** with the VAD gate 0 / 30 non-empty for both. Without the gate both
  produce text on 30 / 30, and with the prompt it is prompt words ("Eingang,", "Light, lights, lights, ..." up to
  `max_new_tokens`). The gate is what keeps that out; any prompt must stay behind it.
- **Limit of the bench:** the clips are TTS (section 14). They mishear rooms rarely (rooms slice 85 % is mostly
  other errors), so the real-speech failures from the request are not in the set. The bench can show the cost of a
  prompt but hardly its benefit.

### 18.3 If this is picked up again

1. Get real recordings of the failing room phrases (section 14, option 1 or 2) and bench A/B on them plus the 390 set.
2. Try a shorter prompt: room names only, no command words (the command list is what the model repeats on noise).
3. Alternative without touching STT: HA area aliases or sentence wildcards for the frequent mishearings (ha-agent).

Raw results, bridge v5 and scripts: techo5-pr-drafts `prompt-raw/` (not in this repo).

## Version History

- `2026.12.06-prompt`: section 18, room-name initial prompt measured on the 390-clip bench (German -1.5, mixed -6,
  names unchanged, rooms +1 clip): not rolled out; lab pod added and removed.
- `2026.12.06-obs`: Whisper Arc fast is the STT of all 8 house pipelines (owner, 2026-12-06). Section 17: bridge
  `/metrics` (v4), synthetic HA probe every 30 min, alerts with promtool tests, dashboard row; status texts updated.
- `2026.12.05-f21-final`: F-21 finished. `wyoming-ov` is the candidate engine "Whisper Arc fast" (10 s window + tail, early
  pass at 200 ms, VAD gate, 30 s fallback; checksum-verified start without downloads, read-only PVC, alerts), registered
  in HA as `stt.whisper_arc_fast`, unassigned. Section 16 rewritten (final results, operating, rebuild, lab work);
  F-13 bridge and prompt secret removed.
- `2026.12.05-f21`: section 16 (F-21 speed review: profile, short encoder window with silence tail, early final pass,
  VAD gate; lab pod added and removed; `ctx_build.py` / `server_fast.py` kept in the test ConfigMap).
- `2026.12.05-f13-cleanup`: F-13 closed (no pilot, no MLX retry); Qwen servers, Qwen scripts and the HA-token
  secret removed, six orphaned test PVCs (44 Gi) deleted; `wyoming-ov` + `stt-bench` kept for F-21.
- `2026.12.05-f13`: section 15 (F-13 test resources, HA token for name biasing, 15.3 results and verdict; test
  controllers FP16/primeline/NPU and the Qwen prompt release removed after their passes).
- `2026.12.05`: initial SOP (evaluation deployment, gotchas, failover design, benchmark results).
