# SOP: Wyoming STT (local speech-to-text, Parakeet v3 + Kroko)

> Description: Operating and evaluating the in-cluster speech-to-text services (OHF-Voice wyoming-faster-whisper) for the Home Assistant Assist pipelines.
> Version: `2026.12.05-f13`
> Last Updated: `2026-12-05`
> Owner: `Platform`

---

## 1) Description

`home-automation/wyoming-stt` runs the official [OHF-Voice wyoming-faster-whisper](https://github.com/OHF-Voice/wyoming-faster-whisper)
server (`rhasspy/wyoming-whisper`, pinned tag + digest) with two sherpa-onnx engines on CPU:

- **`wyoming-parakeet`**: NVIDIA Parakeet TDT 0.6B **v3** (int8), batch decoding after the audio ends. Multilingual: it picks EN/DE from the audio itself.
- **`wyoming-kroko`**: Kroko streaming zipformers (one model per language, `de` and `en`), decoding while the audio arrives.

F-13 (2026-12-05) adds test-only larger-model servers (`wyoming-qwen`, `wyoming-ov`): see section 15.

It exists because Home Assistant Cloud STT (`stt.home_assistant_cloud`) fails in bursts since 2026-12-03
(`cloud.stt Voice error: Session ended with reason: {:error, :close_timeout}`), and the Mac-mini faster-whisper
was too slow on an overloaded host. **Status: evaluation (owner-approved 2026-12-05). No Assist pipeline uses these
engines; Home Assistant Cloud STT stays the pipelines' engine and the fallback.** Switching an assistant is an owner
decision, see Example B (section 5).

## 2) Overview

| Item | Value |
|---|---|
| Namespace / workloads | `home-automation` / StatefulSets `wyoming-parakeet` (2 replicas, required anti-affinity, PDB `minAvailable: 1`) and `wyoming-kroko` (1 replica) |
| Endpoints (ClusterIP only) | `wyoming-parakeet.home-automation.svc.cluster.local:10300`, `wyoming-kroko.home-automation.svc.cluster.local:10310` (Wyoming, unencrypted microphone audio: never expose) |
| Model cache | per-pod Longhorn PVC (`volumeClaimTemplates`, `data-<pod>`), filled once by the `fetch-models` init container from the sherpa-onnx GitHub release; the server runs `--local-files-only`, so a restart needs no internet |
| Probes | startup = a real DE + EN transcription (`/scripts/warmup.py`), so a pod only turns Ready with both languages loaded; readiness/liveness = the image's Wyoming Describe/Info round trip (`python -m wyoming_faster_whisper.health_check`) |
| Threads | Parakeet `WYO_WHISPER_CPU_THREADS=8`, Kroko `4` (sweep in section 13.2) |
| Metrics | **No `/metrics`** upstream. Alerts from kube-state-metrics: `wyoming-stt-alerts.yaml` |
| Home Assistant | two Wyoming config entries (UI-managed, not in git): `stt.faster_whisper_2` = Parakeet :10300, `stt.faster_whisper_3` = Kroko :10310. Titles "Parakeet STT (eval)" / "Kroko STT (eval)". Not assigned to any pipeline. |
| Logs | Parakeet/Kroko log **every transcript at INFO** (the F-13 test servers do not, section 15.1); (not only with `--debug`); they reach Elasticsearch like all pod logs |

## 3) Blueprints

- `kubernetes/apps/home-automation/wyoming-stt/ks.yaml`, `app/{kustomization,scripts-configmap,helmrelease-parakeet,helmrelease-kroko,pdb,helmrelease-bench}.yaml`
- F-13 test resources (Qwen3-ASR, OpenVINO Whisper, prompts, HA-token secret): section 15.1.
- `helmrelease-bench.yaml` (`stt-bench`): idle benchmark client (same image), evaluation only, remove afterwards.
- Alerts: `kubernetes/apps/monitoring/kube-prometheus-stack/app/wyoming-stt-alerts.yaml`.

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

### Example B: switching an assistant (owner decision, not done)

Not part of this SOP's automation. Per pipeline: Settings -> Voice assistants -> pipeline -> Speech-to-text. Keep Home
Assistant Cloud configured as the fallback. Recommended order: one non-critical pipeline first, a week of real use, then
the rest.

## 6) Verification Tests

### Test 1: rollout and a real transcription

```bash
kubectl -n home-automation get sts wyoming-parakeet wyoming-kroko   # 2/2 and 1/1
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
| Pod never Ready, startup probe failing | model download blocked (empty PVC) or a language model failed to load in `warmup.py` | `kubectl -n home-automation logs <pod> -c fetch-models`, then `-c t8` / `-c t4` |
| `--stt-library sherpa` fails at start (`sherpa_session.cfg`) | image older than 3.10.1 | pin >= 3.10.1 (gotcha 1) |
| English transcribed by Parakeet v2 | `WYO_WHISPER_MODEL` unpinned (`auto`) | pin `sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8` (gotcha 2) |
| `ModuleNotFoundError: wyoming_faster_whisper` in probes/init | missing `PYTHONPATH=/usr/src` | gotcha 3 |
| HA voice request stalls ~40-50 s | node lost, pod still in the Service endpoints | Test 2 table; nothing to fix server-side |

## 8) Diagnose Examples

### Diagnose Example 1: WyomingSttPodNotReady

```bash
kubectl -n home-automation get pods -o wide | grep -E 'wyoming-(parakeet|kroko)'
kubectl -n home-automation describe pod <pod>
kubectl -n home-automation logs <pod> --all-containers --tail=100
```

### Diagnose Example 2: WyomingSttPodCrashLooping (OOM vs model load)

```bash
kubectl -n home-automation get pod <pod> -o jsonpath='{.status.containerStatuses[*].lastState.terminated.reason}'
```

`OOMKilled`: raise the memory limit (Parakeet RSS is 1.3-1.4 GiB). Anything else: read the previous log (`--previous`).

## 9) Health Check

```bash
kubectl -n home-automation get sts wyoming-parakeet wyoming-kroko
kubectl -n home-automation get pdb wyoming-parakeet                      # allowed disruptions 1
kubectl -n home-automation get endpointslice -l kubernetes.io/service-name=wyoming-parakeet
kubectl -n monitoring get prometheusrule wyoming-stt-alerts
```

## 10) Security Check

- Services stay `ClusterIP`; never an HTTPRoute or LoadBalancer (unencrypted microphone audio).
- Pods: non-root uid 1000, read-only root filesystem, all capabilities dropped, no service-account token, seccomp RuntimeDefault.
- **Transcripts are logged at INFO** and reach Elasticsearch. Before any pipeline is switched, decide with the owner
  between a log-level override for the `wyoming_faster_whisper.dispatch_handler` logger and dropping those lines in
  the log pipeline (gate for Example B).
- F-13: `wyoming-stt-hass` holds (once the owner sets it) an HA **administrator** token, mounted as a file into
  `wyoming-qwen` `q06s-h`/`q17s-h` only, never logged; revoke it in HA when those servers are removed (section 15.2).
  The F-13 pods follow the same pod security (non-root, read-only root, caps dropped; the OpenVINO pod adds
  supplemental group 44 for `/dev/dri/renderD128`, no privileged mode). Their init containers download from
  PyPI/Hugging Face at first start without hash or revision pins (test only). A pilot must bake an image with
  hashed requirements and pin Hugging Face `revision` SHAs (security review 2026-12-05).
- No NetworkPolicy in `home-automation` (namespace posture): any pod can open a Wyoming session, but only gets the
  transcript of audio it sends itself.

## 11) Rollback Plan

- Assistants: switch the pipeline STT back to Home Assistant Cloud in the HA UI (no cluster change).
- Image/config: `git revert <commit>`; the HelmRelease upgrade remediation rolls back.
- Remove entirely: take `./wyoming-stt/ks.yaml` out of `kubernetes/apps/home-automation/kustomization.yaml`, delete
  the two HA Wyoming entries, drop `wyoming-stt-alerts.yaml` (`docs/sops/app-decommission.md`; PVCs per
  `docs/sops/storage-safety.md`).

## 12) References

- `kubernetes/apps/home-automation/wyoming-stt/`, `kubernetes/apps/monitoring/kube-prometheus-stack/app/wyoming-stt-alerts.yaml`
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

### 15.1 Test resources (all EVALUATION ONLY, none in any Assist pipeline)

| Resource (`app/`) | What | Remove after F-13 |
|---|---|---|
| `helmrelease-qwen.yaml` (`wyoming-qwen`, nuc14-03 by scheduling) | Qwen3-ASR 0.6B / 1.7B int4 ONNX, same image: 10321 0.6B streaming + `--vad-clip`, 10323 1.7B streaming (batch servers 10320/10322 removed after their passes), 10324 / 10325 0.6B / 1.7B streaming + HA name biasing | yes |
| `helmrelease-qwen-prompts.yaml` (`wyoming-qwen-p`) | Qwen prompt variants (10350-10355) | removed 2026-12-05 after its passes (PVC `data-wyoming-qwen-p-0` left) |
| `helmrelease-ov.yaml` (`wyoming-ov`) | Whisper large-v3-turbo via OpenVINO GenAI behind a minimal Wyoming bridge (`ov-whisper-configmap.yaml`). Now only INT8: StatefulSet/Service `wyoming-ov` (pod `wyoming-ov-0`, nuc14-02 Arc, 1 i915 slot; app-template drops the controller prefix once one controller is left): 10330 none, 10331 music, 10332 names, 10333 names + music prompt. FP16 (10334-10337), primeline (10342-10345) and NPU (10338-10341, nuc14-01) removed after their passes; PVCs left | yes |
| `eval-scripts-configmap.yaml`, `ov-whisper-configmap.yaml` | init/launcher scripts (`serve_quiet.py` keeps transcripts out of the logs) | yes |
| `eval-prompts.sops.yaml` (`wyoming-stt-eval-prompts`) | prompt texts: Music Assistant top artists/playlists, offline snapshot of HA names | yes |
| `secret-hass.sops.yaml` (`wyoming-stt-hass`) | HA admin token for name biasing (empty by default) | with the Qwen releases, unless a pilot uses biasing |

No alerts by design: `wyoming-stt-alerts.yaml` matches only `wyoming-(parakeet|kroko)`; extend it only for a pilot.

Removal: drop the files from `app/kustomization.yaml` and the repo, push; then delete the PVCs the StatefulSets
leave behind per `docs/sops/storage-safety.md` (owner approval): live `data-wyoming-qwen-0`, `data-wyoming-ov-0`;
already orphaned by the 2026-12-05 trim (46 Gi): `data-wyoming-qwen-p-0`, `data-wyoming-ov-wyoming-ov-{int8,fp16,de,npu}-0`.
Also delete any test Wyoming entries in HA (ha-agent) and revoke the `wyoming-stt` HA token.

Transcripts: the new servers do not log transcripts (`serve_quiet.py` raises the
`wyoming_faster_whisper.dispatch_handler` logger to WARNING; the OpenVINO bridge never logs them). Parakeet and
Kroko still log them at INFO (open, section 10).

### 15.2 HA token (owner)

Name biasing (`--hass-token`) reads Home Assistant's conversation-exposed entities, aliases, areas and floors over the
websocket API and needs a long-lived token of an **administrator** user. The token lives only in the SOPS secret
`wyoming-stt-hass` (key `HASS_TOKEN`), mounted as a file (`WYO_WHISPER_HASS_TOKEN_FILE=/hass/HASS_TOKEN`) into
`wyoming-qwen` containers `q06s-h` / `q17s-h`. Empty (the default) = biasing off, the servers run normally. Create
the token (HA profile -> Security -> Long-lived access tokens, name it `wyoming-stt`), then:

```bash
cd /Users/mu/code/cberg-home-nextgen
mise exec -- sops kubernetes/apps/home-automation/wyoming-stt/app/secret-hass.sops.yaml
#   set   HASS_TOKEN: "<token>"   save + quit (sops re-encrypts), then:
git add kubernetes/apps/home-automation/wyoming-stt/app/secret-hass.sops.yaml
git commit -m "chore(wyoming-stt): set HA token for name biasing" && git push
# after Flux applied it (kubectl -n home-automation get secret wyoming-stt-hass): the token is read at start
mise exec -- kubectl -n home-automation rollout restart statefulset/wyoming-qwen
```

Check: `kubectl -n home-automation logs wyoming-qwen-0 -c q06s-h | grep -E "Biasing toward names|No names loaded"`
(the token itself is never logged). Names refresh every 300 s (`WYO_WHISPER_HASS_REFRESH_SECONDS`). Revoke the token
in HA when the Qwen test releases are removed.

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
- Mac mini MLX (step C) not run: host under memory pressure with Playwright runs active (ollama-agent thresholds).

## Version History

- `2026.12.05-f13`: section 15 (F-13 test resources, HA token for name biasing, 15.3 results and verdict; test
  controllers FP16/primeline/NPU and the Qwen prompt release removed after their passes).
- `2026.12.05`: initial SOP (evaluation deployment, gotchas, failover design, benchmark results).
