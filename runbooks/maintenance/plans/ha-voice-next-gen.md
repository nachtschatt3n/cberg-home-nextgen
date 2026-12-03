---
plan_id: ha-voice-next-gen
component: ha-voice-next-gen            # NEW app group in namespace home-automation: wyoming-whisper + wyoming-piper + voice-support (+ optional OpenVINO whisper)
pr: null
kind: app
current: "none"                         # no in-cluster voice services today (rg wyoming|whisper|piper|openwakeword in kubernetes/ = 0 hits, 2026-12-03). STT/TTS run host-managed on the Mac mini (docs/troubleshooting/voice-pipeline-setup.md)
target: "wyoming-whisper 3.9.1 + wyoming-piper 2.5.4 + voice-support 0.2.2"
update_type: new-deployment
risk: low                               # additive; existing pipelines are not touched until the operator flips the satellite select; rollback = one select + git revert
est_duration_min: 90                    # manifests 30 | reconcile + model download 15 | HA-side config 20 | verification 25
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/home-automation/voice            # to be created (not yet)
    - service/home-automation/wyoming-whisper      # 10300/TCP ClusterIP
    - service/home-automation/wyoming-piper        # 10200/TCP ClusterIP
    - service/home-automation/voice-support        # 10900/TCP ClusterIP
  shared:
    - home-assistant                   # new Wyoming + Voice support config entries (UI-managed, not GitOps)
    - gpu.intel.com/i915               # ONLY if the optional GPU tier (section 7) is chosen: 1 share of 5 on a node
depends_on: []
conflicts_with:
  - home-assistant-2026.11.3           # draft HA plan: HA restart/roll while pipeline config is being edited
exclusive: false
security_ref: null
capability_change: true                # new capability: in-cluster speech services + wake-word second opinion
rollback_class: git-revert
finding_refs: []
review: null
status: draft
window: null
sops_refs:
  - docs/sops/new-deployment-blueprint.md
  - docs/sops/longhorn.md
  - docs/sops/ai-integration.md
  - docs/troubleshooting/voice-pipeline-setup.md
generated: "2026-12-03"
premises:
  - id: gpu-allocatable-nonzero
    why: Only matters for the optional GPU tier. i915 ALLOCATABLE (not capacity) must be >0 on the target node; a zeroed allocatable is the intel-plugins 0.37.2 failure mode.
    run: kubectl get nodes -o jsonpath='{range .items[*]}{.status.allocatable.gpu\.intel\.com/i915}{"\n"}{end}' | sort -u
    expect_exact: "5"
  - id: no-voice-workloads-yet
    why: The plan assumes a greenfield. Any wyoming/whisper/piper pod means someone started this already.
    run: kubectl get pods -A --no-headers | grep -c -i -E 'wyoming|whisper|piper|voice-support'
    expect_exact: "0"
  - id: ha-on-2026-12
    why: The Voice support integration and the "Next-generation voice" Labs flag exist from HA 2026.12.0 only.
    run: kubectl get deploy home-assistant -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "2026.12"
  - id: ha-hostnetwork-clusterdns
    why: HA runs hostNetwork with ClusterFirstWithHostNet, so it can address the new Services by cluster DNS name (no LoadBalancer IP needed).
    run: kubectl get deploy home-assistant -n home-automation -o jsonpath='{.spec.template.spec.dnsPolicy}'
    expect_exact: "ClusterFirstWithHostNet"
  - id: no-bench-namespace-left
    why: The investigation used a scratch namespace voice-bench; it must be gone.
    run: kubectl get ns --no-headers | grep -c voice-bench
    expect_exact: "0"
---

# Home Assistant next-generation voice stack in-cluster (investigation + plan, NOT rolled out)

## 1. Summary & recommendation

**What "next generation voice" is today (2026-12-03).** Three separate things carry that name; only one is relevant here.

| Thing | What it is | German? | Verdict |
|---|---|---|---|
| **Voice support** (HA 2026.12.0 Labs flag "Next-generation voice"; OHF-Voice/app-voice-support 0.2.2) | A second-opinion service: when a satellite wakes, HA streams it the buffered audio; it re-verifies the wake word with a larger Kaldi model, and finds start and end of the command (better with quiet voices and children). If it is stopped, satellites behave exactly as before. | Wake-word verification is **English-phrase based**: "Okay Nabu", "Hey Jarvis", "Hey Mycroft" (the two the household uses). Other wake words are left alone. | **Adopt, opt-in, with a reversible toggle.** One small pod. Voice PE needs beta firmware. |
| **Voice Incubator** (OHF-Voice/voice-incubator, app 0.3.7, experimental, "not supported") | Own command engine (Parakeet STT, EmbeddingGemma, GLiNER, Piper "Kristin"), speaker recognition, timers; also a Wyoming service. About 530 MB of models. | **English only.** | **Do not adopt.** Revisit if German ships. |
| **wyoming-faster-whisper 3.9.x / wyoming-piper 2.5.x** (OHF-Voice, formerly rhasspy) | The classic Wyoming STT/TTS servers, now multi-backend (faster-whisper, **sherpa Parakeet v3, 25 languages incl. German**, qwen3-asr, onnx-asr), server-side VAD endpointing, HA-name biasing (`--hass-token`), Piper 2.5.4 plus an experimental OmniVoice backend. | Yes | **Adopt as in-cluster STT/TTS (CPU).** |

**Wake word pod: not needed.** The Voice PE runs microWakeWord on the device ("Okay Nabu", "Hey Jarvis"). An openWakeWord pod (`rhasspy/wyoming-openwakeword:2.1.0`) would only be needed for non-ESPHome satellites, so it is **out of scope**. Satellite software: none (Voice PE is the ESPHome satellite; `linux-voice-assistant` only if a Linux box satellite is wanted later).

**What already exists (do not duplicate).** Per `docs/troubleshooting/voice-pipeline-setup.md` and `docs/sops/ai-integration.md`: a live pipeline on the Voice PE ("Local + OpenClaw" / "Local + Voice LLM", wake words Okay Nabu = DE, Hey Jarvis = EN). STT = `wyoming-faster-whisper` (large-v3-turbo int8, beam 1, auto language) and fallback `wyoming-piper` as launchd services on the Mac mini; TTS = Qwen3-TTS via `openai_tts` on the Mac mini; conversation = HA local intents first (`prefer_local_intents`) then a conversation agent on the Mac mini Ollama (`gemma4:26b-mlx`) or the OpenClaw gateway. Known weakness recorded there: restarting the host whisper while the satellite holds a stream wedges the PE; the Mac mini is a single host for STT, TTS and LLM. **Nothing of this changes in phase 1.** The new pods are additive and become a second selectable pipeline.

**Recommendation.**

1. **Phase 1 (recommended, no custom build): CPU.** `wyoming-whisper` with the **sherpa/Parakeet v3** backend (German and English, measured 1.3 to 1.5 s for a 5 s command, correct transcripts), `wyoming-piper` with `de_DE-thorsten-medium` (+ `en_US-lessac-medium`) at a CPU limit of at least 4 (or no limit), and `voice-support`. Qwen3-TTS on the Mac mini stays the primary voice; Piper in-cluster is the fast/fallback voice and removes the Mac mini as the single point of failure for STT.
2. **Phase 2 (optional): Intel iGPU STT** via OpenVINO GenAI `whisper-large-v3-turbo-int8-ov`. Measured 1.3 s warm vs 4.4 s on the same model on CPU and 9.3 s in faster-whisper CPU, at about one fifth of the energy per command and 69 C vs 86 C package-sensor under a sustained loop. **But no upstream Wyoming server drives an Intel GPU** (OHF whisper README: "no ROCm or Intel XPU backend"; its GPU image is NVIDIA-only), so it needs a small self-built image (section 7). Worth it only if Whisper accuracy and name biasing matter more than the build and upkeep; Parakeet on CPU already matches the iGPU turbo latency.
3. **TTS on the GPU: no.** Piper medium is 0.6 s to first audio on CPU with a sane quota; nothing to win.

## 2. Findings in the cluster and repo

- Nodes: 3x Core Ultra 5 125H (14C/18T, Arc iGPU). `gpu.intel.com/i915` **allocatable 5 / capacity 5 on all three nodes** (verified 2026-12-03; plugin 0.37.1, `sharedDevNum: 5`, so a "GPU" is a time-share slot). In use (requests): nuc14-01 = 4 (plex, jellyfin, makemkv, immich-ml), nuc14-02 = 1 (frigate), nuc14-03 = 2 (immich-server, memory-machine). NPU `npu.intel.com/accel` = 1 per node (not benchmarked).
- HA: `ghcr.io/home-assistant/home-assistant:2026.12.0`, hostNetwork, `ClusterFirstWithHostNet`, so Services are reachable by cluster DNS from HA.
- Node load at benchmark time (nuc14-02, other tenants running): 18 to 31 percent CPU busy, 19.3 W package idle, 58 C hottest core sensor.
- `rg wyoming|whisper|piper|openwakeword` in `kubernetes/` hits only the OpenClaw HelmRelease (its own whisper CLI for media), nothing for HA voice.

## 3. Architecture (text)

```
 Voice PE (ESPHome, on-device microWakeWord: Okay Nabu / Hey Jarvis)
   | ESPHome native API (existing, via HA)            VLAN 30 / LAN
   v
 Home Assistant (home-automation, hostNetwork, 2026.12.0)
   |  Assist pipeline "Cluster voice" (new, selectable per satellite)
   |-- wake-word second opinion --> voice-support:10900  (HTTP/WebSocket, in-cluster only)
   |-- STT  --Wyoming/TCP--------> wyoming-whisper:10300  (Parakeet v3 sherpa; optional OpenVINO iGPU)
   |-- Intents: HA local first (prefer_local_intents), existing aliases/custom sentences unchanged
   |-- Conversation agent -------> UNCHANGED: Ollama on the Mac mini (gemma4:26b-mlx) / OpenClaw
   '-- TTS  --Wyoming/TCP--------> wyoming-piper:10200   (thorsten-medium DE, lessac-medium EN)
                                    (Qwen3-TTS on the Mac mini remains selectable as the primary voice)
```

No HTTPRoute, no Ingress, no external DNS: every hop is in-cluster TCP/HTTP between HA and ClusterIP Services. `voice-support` carries raw microphone audio over plain HTTP, so it must never get a route or LoadBalancer.

## 4. Pods, images, resources

All images are upstream (we bump, we never rebuild, except the optional GPU image of section 7).

| Pod (controller) | Image | Port | Request / limit | Notes |
|---|---|---|---|---|
| `wyoming-whisper` | `docker.io/rhasspy/wyoming-whisper:3.9.1` (3.10.0 is in the changelog, not yet tagged) | 10300/TCP | cpu 1 / **none or >= 4**, mem 2.5Gi / 4Gi | args `--stt-library sherpa --language de` (see 5); measured RSS 1.9 GB with DE and EN loaded; runs as root in the image |
| `wyoming-piper` | `docker.io/rhasspy/wyoming-piper:2.5.4` | 10200/TCP | cpu 250m / **none or >= 4**, mem 512Mi / 1Gi | args `--voice de_DE-thorsten-medium`; measured RSS 260 to 320 MB. **CPU quota matters**: at a 2-CPU limit Piper took 2.1 s to first audio, at 8 CPUs 0.6 s (onnxruntime spawns one thread per host core and gets CFS-throttled) |
| `voice-support` | `ghcr.io/ohf-voice/app-voice-support-standalone:0.2.2` | 10900/TCP | cpu 250m / 1, mem 512Mi / 1Gi | needs `/data` to keep the 174 MB Parakeet-CTC model (CC-BY-4.0); decoders about 90 MB resident; Kaldi graphs are fixed at image build |

Place with no node pin; spread, avoid nuc14-01 if it is crowded (plex/jellyfin/immich GPU tenants, HA itself). Single replica each; none are stateful beyond cached models.

## 5. Models (household speaks German, English second)

| Model | Use | Size on disk | License | Note |
|---|---|---|---|---|
| NVIDIA Parakeet TDT v3 (sherpa-onnx int8) | STT DE + EN (25 EU languages) | about 640 MB per language dir; measured 1.9 GB RSS | CC-BY-4.0 | no prompt biasing; **English model loads lazily: first English request took 51 s** (pre-warm or accept) |
| faster-whisper `large-v3-turbo` int8 (CTranslate2) | STT alternative (Mac mini uses it today) | about 0.8 GB, RSS 2.6 GB | MIT | CPU: 9.3 s (too slow in-cluster); supports `--hass-token` name biasing |
| `OpenVINO/whisper-large-v3-turbo-int8-ov` | STT on iGPU (phase 2) | 790 MB | MIT (Whisper weights) | RSS about 1.0 GB, GPU load 14 s |
| `OpenVINO/whisper-small-int8-ov` | smaller iGPU option | 246 MB | MIT | 0.5 to 0.7 s |
| Piper `de_DE-thorsten-medium` | TTS DE (default) | 63 MB | CC0 | single speaker, plain but clear; `thorsten-high` (114 MB) measured **9.9 s** at a 2-CPU quota, unusable there |
| Piper `de_DE-kerstin-medium` | TTS DE alternative | 63 MB | CC0 | |
| Piper `de_DE-mls-medium` | TTS DE multi-speaker | 77 MB | CC-BY-4.0 | attribution required |
| Piper `en_US-lessac-medium` | TTS EN | about 63 MB | see the voice's MODEL_CARD (Blizzard 2013 licence) | check before use; `en_GB-alba-medium` is CC-BY-4.0 |
| Voice-support Parakeet-CTC + Kaldi graphs | wake verification | 174 MB + about 62 MB image | CC-BY-4.0 / Apache-2.0 | English phrases only |

## 6. Benchmark (measured 2026-12-03, ephemeral pods in scratch namespace `voice-bench`, now deleted)

Setup: node k8s-nuc14-02 (Core Ultra 5 125H), neighbours running, node CPU 18 to 31 percent busy. Test clips: German 4.87 s ("switch off the living room light and lower the kids room shutters") and English 3.62 s, 16 kHz mono, produced by a synthetic system voice (cleaner than a real kitchen, so absolute WER is optimistic; all transcripts below came back fully correct). Latency = time from audio-stop to transcript, warm median of 5 runs over the Wyoming protocol for the Wyoming rows, direct pipeline call for OpenVINO rows. Pods ran with a **4-CPU quota** unless stated (this penalises thread-hungry CPU runs, see the Piper finding).

### STT

| Engine / model | Device | DE warm (RTF) | EN warm (RTF) | Peak RSS | Load / notes |
|---|---|---|---|---|---|
| faster-whisper small-int8 | CPU | 2.42 s (0.50) | 2.36 s (0.65) | 0.7 GB | 7 s |
| faster-whisper large-v3-turbo int8 | CPU | 9.35 s (1.92) | 9.34 s (2.58) | 2.6 GB | 29 s |
| **sherpa Parakeet v3** | CPU | **1.45 s (0.30)** | **1.29 s (0.36)** | 1.9 GB | 50 s; EN lazy 51 s |
| OpenVINO whisper small-int8 | CPU | 1.16 s (0.24) | 1.08 s (0.30) | 0.85 GB | 1.6 s |
| OpenVINO whisper small-int8 | **iGPU** | **0.71 s (0.15)** | **0.52 s (0.14)** | 1.0 GB | 12 s |
| OpenVINO whisper large-v3-turbo int8 | CPU | 4.44 s (0.91) | 5.33 s (1.47) | 2.0 GB | 2 s |
| OpenVINO whisper large-v3-turbo int8 | **iGPU** | **1.31 s (0.27)** | **1.20 s (0.33)** | 1.05 GB | 14 s |

iGPU runtime in the test pod: Intel compute-runtime 26.44 + IGC 2.43.9 debs on Debian 13, `openvino-genai` 2026.5, device `GPU` = "Intel(R) Arc(TM) Graphics". One `gpu.intel.com/i915: 1` share, `/dev/dri/renderD128` mounted by the plugin. Debian 13 itself ships no OpenCL ICD for this iGPU, hence the Intel release debs.

### Power and thermal (sustained back-to-back loop of the turbo model, 90 s per window, node-exporter RAPL and hwmon from Prometheus)

| Window | Requests in 90 s | Package power (node) | Hottest core sensor | Energy per command (above idle) |
|---|---|---|---|---|
| idle (neighbours only) | 0 | 19.3 W | 58 C | |
| OpenVINO turbo on CPU | 18 | 36.1 W | **86 C** | about 84 J |
| OpenVINO turbo on iGPU | 71 | 32.5 W | **69 C** | about 17 J |

Caveats: neighbour load moves the baseline by a few watts; this is a worst-case synthetic loop (a household issues a handful of commands per hour, so average draw is about idle either way); the CPU-run temperature is the concerning number for a NUC that is meant to stay cool and capped at 35/55 W. Parakeet was not power-measured; being a CPU run of similar duration to the GPU turbo, expect a short burst, not a sustained load.

### TTS (Piper over Wyoming, German sentence of 4.3 s audio)

| Voice | CPU quota | First audio warm (cold) | RTF | RSS |
|---|---|---|---|---|
| de_DE-thorsten-medium | 2 | 2.09 s (5.5 s) | 0.49 | 324 MB |
| de_DE-thorsten-medium | **8** | **0.59 s (1.45 s)** | 0.135 | 257 MB |
| de_DE-thorsten-high | 2 | 9.9 s (13.7 s) | 2.24 | 308 MB |
| en_US-lessac-medium | 2 | 1.93 s (5.4 s) | 0.46 | 255 MB |

GPU for Piper was not benchmarked and is not recommended: the model is small, the CPU path is already sub-second with an adequate quota, and OpenVINO provider gains for tiny VITS models are lost in launch overhead. Not measured: the Mac mini's current host whisper (no access from here), whisper.cpp Vulkan/SYCL, the NPU, `speaches` (CUDA/CPU only, last release candidate 2025-12). All are listed in section 10.

### Reading the numbers

- CPU Whisper turbo is not viable in-cluster (9.3 s); Parakeet v3 on CPU is as fast as turbo on the iGPU (1.3 to 1.45 s) with much less machinery, at the price of no name biasing and a hard 25-language set.
- The iGPU makes the Whisper family usable (3.4x faster than OpenVINO-CPU, 7x faster than faster-whisper-CPU for turbo) and keeps the package 17 C cooler, but costs a self-built image, a GPU share, and a compute-runtime dependency to keep current.

## 7. Optional GPU tier (phase 2): shape of the work

- No upstream image. Build `ghcr.io/nachtschatt3n/wyoming-openvino-whisper` (our own image, so a rebuild is the correct CVE remedy): base `python:3.12-slim-trixie`, Intel compute-runtime and IGC debs pinned from the GitHub releases (checksums verified), `openvino-genai`, `wyoming`; about 150 lines wrapping `WhisperPipeline(model, "GPU")` behind the Wyoming `transcribe` events and `info` (advertise `de`, `en`). Model baked into the PVC/emptyDir via `huggingface_hub`.
- Pod requests `gpu.intel.com/i915: 1`, `supplementalGroups` for the render group as Immich does (copy the pattern from `kubernetes/apps/media/immich/app/machine-learning-helmrelease.yaml`), pin to nuc14-02 or nuc14-03 (nuc14-01 has 4 of 5 shares taken), single replica, `strategy: Recreate`.
- Never touch the intel-gpu-plugin DaemonSet, never merge intel-plugins 0.37.2 (memory note); the voice pod is a consumer only. Verify `allocatable` before and after scheduling; the other five GPU consumers must show unchanged restarts.
- Decision gate: only build if Parakeet transcript quality on real household speech is not good enough, or name biasing is wanted. Real-voice A/B (section 9, test 5) decides.

## 8. Manifests outline (not committed)

```
kubernetes/apps/home-automation/voice/
  ks.yaml                       # Flux Kustomization, path ./app, dependsOn nothing, targetNamespace home-automation
  app/
    kustomization.yaml
    helmrelease.yaml            # bjw-s app-template, three controllers (whisper, piper, voice-support), Recreate strategy
    # Services: wyoming-whisper 10300, wyoming-piper 10200, voice-support 10900 (ClusterIP only)
```

- Storage: models are re-downloadable from Hugging Face / GitHub, so **emptyDir (sizeLimit 6Gi whisper, 2Gi piper, 1Gi voice-support)** is the recommended start; cost is a 50 s to 5 min cold start per roll and a Hugging Face dependency. If cold starts hurt, add static Longhorn volumes with speaking names per `docs/sops/longhorn.md`: `voice-whisper-models` (5Gi), `voice-piper-voices` (1Gi), `voice-support-data` (1Gi); each is one PV + PVC in git plus the one manual `longhorn-volume.yaml` apply. Do not share one RWO volume across the three pods (it would pin them to one node).
- Set `WYO_WHISPER_LOCAL_FILES_ONLY=true` after the first fill if a volume is used, so a Hugging Face outage cannot block a restart.
- Probes: `tcpSocket` on the Wyoming ports (memory note: tcpSocket for apps without HTTP health); `httpGet /health` on 10900 for voice-support; whisper start period 5 minutes (model download).
- No HTTPRoute, no Homepage entry (nothing user-facing), no SOPS secret (Parakeet and Piper need no tokens). Optional `--hass-token` biasing needs a secret and an admin long-lived token and only applies to the faster-whisper/qwen3 backends: skip.
- Validate with `helm template` of the app-template values and `kubeconform` before commit (kubeconform skips HR CRDs).
- Add an alert pair (tcp probe of each Service via blackbox or Uptime Kuma entry) with an `absent()` guard, plus the SOP `docs/sops/voice-pipeline.md` promoted from the troubleshooting doc when stable.

## 9. HA-side steps (UI-managed, in order; none changes an existing pipeline)

1. After the pods are Ready: Settings, Devices and services, add **Wyoming Protocol** twice: host `wyoming-whisper.home-automation.svc.cluster.local` port 10300; host `wyoming-piper.home-automation.svc.cluster.local` port 10200 (HA is hostNetwork with cluster DNS, so the names resolve; fall back to the Service ClusterIP if not).
2. Labs: enable **Next-generation voice**. With no Supervisor, HA will not install the app; add the **Voice support** integration manually: host `voice-support.home-automation.svc.cluster.local`, port 10900. Protocol versions of app and HA must match (0.2.2 against 2026.12.0).
3. On the Voice PE device page enable the beta firmware channel (required for the buffered wake-word audio). Reboot-sensitive: the PE wedges if a Wyoming server restarts while it holds a stream (known quirk); do this when nobody is talking.
4. Settings, Voice assistants: create pipeline **"Cluster voice"**: language de, STT = the new whisper, conversation agent = the existing one (unchanged), TTS = new Piper `thorsten-medium` (or keep Qwen3-TTS), wake word as today (device-side). Make a second EN pipeline with `lessac-medium`.
5. Do not repoint the default pipeline or the satellite yet. Test via the Assist dialog first, then switch the satellite select to "Cluster voice" for the acceptance window, then decide.
6. Retarget the existing `voice_stt_watchdog` automation to include the new whisper entity once the household moves over.

## 10. Verification tests

1. **Pods**: three pods Ready, tcp probes pass, models downloaded (`kubectl logs`: "Ready"), restart count 0 after 24 h. Node `gpu.intel.com/i915` allocatable unchanged at 5/5/5 (phase 1 requests none).
2. **Wyoming describe** (from a throwaway pod or `kubectl port-forward` plus the python `wyoming` client): whisper advertises `de` and `en`; piper lists `de_DE-thorsten-medium`.
3. **STT latency gate**: 5 s German command warm <= 2.0 s audio-stop to transcript on the Wyoming port; transcript contains the room and action words. Same for English. (Measured: 1.45 s / 1.29 s.)
4. **TTS gate**: first audio <= 1.0 s for a 4 to 5 s German sentence with the final CPU settings (measured 0.59 s at 8 CPUs; re-measure with the real limits).
5. **Real-voice A/B (decides phase 2)**: 20 German + 10 English household commands spoken live to the PE and replayed through (a) Parakeet in-cluster, (b) current Mac mini large-v3-turbo; compare exact-match and device-name accuracy. If (a) is within 1 command of (b), skip the GPU tier.
6. **Voice support**: with the Labs flag on, say "Okay Nabu" plus a command back-to-back (no wait for the wake sound); play a TV phrase that sounds similar and confirm no trigger; check the pipeline debug view shows the extra wake-word stage. **Accent risk**: the verifier is English-phrase Kaldi; upstream measured 69 percent acceptance on its corpus and 25 percent on a child. If the household's own acceptance rate is below about 90 percent over 20 attempts, turn the flag off (section 11).
7. **No regression**: the existing "Local + OpenClaw" pipeline still answers; Ollama request queue unchanged (no new Ollama consumer is added by this plan; NUM_PARALLEL=1 means the LLM turn still serialises with other Ollama users, the 2.3 s local-model and 20 to 40 s OpenClaw fallbacks stay as documented).
8. **Thermal/power**: nuc14 package power and `node_hwmon_temp_celsius` for the hosting node over 24 h show no sustained rise against the pre-deploy week.

## 11. Rollback

- HA: switch the satellite select back to the previous pipeline; disable the Labs "Next-generation voice" flag (satellites go back to HA-side endpointing at once, per upstream); remove the Voice support and the two Wyoming config entries.
- GitOps: `git revert <voice commit> && git push` removes HelmRelease, Services and any volumes' PV/PVC manifests; emptyDir data disappears with the pods. If static Longhorn volumes were created, delete only those named `voice-*` after confirming nothing mounts them; never touch any other PVC.
- The Mac mini services remain untouched throughout, so the old path is always available.

## 12. Interference notes

- Namespace `home-automation` only; no change to `backup`, storage classes, Ollama, or the GPU plugin in phase 1.
- Sequence after any HA restart/upgrade window so that the Wyoming entries are not edited mid-roll.
- GPU tier (phase 2) adds one i915 share; with `sharedDevNum: 5` it only competes for GPU time slices with Frigate/Immich/Plex/Jellyfin, not for slots, but a Longhorn/Talos node roll window that evicts it is harmless (single replica returns).
- Security: raw microphone audio crosses the cluster in clear HTTP between HA and voice-support; ClusterIP only, no route. Parakeet, Piper voices and Kaldi assets are pinned by image tag; model downloads come from Hugging Face and GitHub at first start.

## 13. Open decisions for the operator

1. **Adopt phase 1 (CPU Parakeet + Piper + Voice support)?** And is in-cluster STT meant to **replace** the Mac mini host whisper (removes the PE wedge-on-restart and single-host risk) or only be a second pipeline?
2. **Primary German voice**: keep Qwen3-TTS on the Mac mini (better quality, Mac dependency) with Piper as fallback, or make Piper thorsten/kerstin primary (fast, CC0, plainer)?
3. **GPU tier**: build and maintain the OpenVINO Wyoming image only if the real-voice A/B (test 5) shows Parakeet is not good enough, or if Whisper name biasing is wanted. Want a time-boxed build otherwise left out?
4. **Voice support on a German household**: accept the English-phrase verifier with the one-toggle rollback, and the beta firmware on the Voice PE?
5. **Storage**: emptyDir (re-download at each roll) or three small static Longhorn volumes?
6. **Voice Incubator**: confirm it stays out (English only, experimental, unsupported).
7. **CPU limits**: remove limits on the speech pods (recommended, or at least 4) given the measured CFS-throttling penalty, accepting short CPU bursts on the node.
8. Do we also want an NPU test (one `npu.intel.com/accel` per node) and a whisper.cpp Vulkan comparison before deciding phase 2? Not run in this investigation.

## Sources

- Home Assistant 2026.12 release notes (Next-generation voice, Voice support, timer list) and the Voice support integration page: home-assistant.io/blog/2026/12/02/release-202612, home-assistant.io/integrations/voice_support
- OHF-Voice repos read on 2026-12-03: app-voice-support (0.2.2, standalone image `ghcr.io/ohf-voice/app-voice-support-standalone`), voice-incubator / app-voice-incubator (0.3.7, English only, experimental), wyoming-faster-whisper (3.9.1, changelog 3.10.0; backend table, GPU image is NVIDIA-only), wyoming-piper (2.5.4), piper1-gpl (1.8.0), rhasspy/piper-voices MODEL_CARDs for licences
- Docker Hub tags for `rhasspy/wyoming-whisper`, `rhasspy/wyoming-piper`, `rhasspy/wyoming-openwakeword` (2.1.0, last update 2025-10-28)
- Intel compute-runtime 26.44.40734.8 and intel-graphics-compiler v2.43.9 release assets; OpenVINO GenAI 2026.5.0; `OpenVINO/whisper-*-int8-ov` model repos on Hugging Face
