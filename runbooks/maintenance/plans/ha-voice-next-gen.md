---
plan_id: ha-voice-next-gen
component: voice-support               # NEW single-pod app in namespace home-automation: OHF-Voice "Voice Support" (HA 2026.12 Labs "Next-generation voice")
pr: null
kind: app
current: "none"                        # no voice-support pod today (2026-12-03). Satellites use Home Assistant Link cloud STT/TTS with an OpenClaw conversation agent.
target: "ghcr.io/ohf-voice/app-voice-support-standalone:0.2.2"
update_type: new-deployment
risk: low                              # additive, fails open by design (app down = satellites behave exactly as before); rollback is one Labs toggle + git revert
est_duration_min: 45                   # manifests 15 | reconcile + model download 5 | HA-side config 15 | verification 10
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/home-automation/voice-support   # to be created (not yet)
    - service/home-automation/voice-support       # 10900/TCP ClusterIP
  shared:
    - home-assistant                   # Labs flag + "Voice support" config entry (UI-managed, not GitOps); Voice PE firmware channel
depends_on: []
conflicts_with:
  - home-assistant-2026.11.3           # draft HA plan: do not edit HA integrations while HA is being rolled
exclusive: false
security_ref: null
capability_change: true                # new capability: wake-word second opinion and end-of-command detection
rollback_class: git-revert
finding_refs: []
status: superseded   # 2026-12-05 re-plan check (nightly Step 0.5): work already applied outside the window pipeline. GitOps half landed in e1eacb628 (2026-12-03); live pod home-automation/voice-support Running 40h on ghcr.io/ohf-voice/app-voice-support-standalone:0.2.2; HA-side half done too (app log shows HA runs from Voice PE + Show satellites, Voice PE "Okay Nabu: accepted (298 ms)"). Premise no-voice-support-yet=1 is the work itself, not drift. Remaining household acceptance gate (section 7 test 6) is operator observation, not a window action
window: null
sops_refs:
  - docs/sops/new-deployment-blueprint.md
  - docs/troubleshooting/voice-pipeline-setup.md
generated: "2026-12-03"
premises:
  - id: ha-on-2026-12
    why: The Voice support integration and the Labs flag "Next-generation voice" exist from HA 2026.12.0 only.
    run: kubectl get deploy home-assistant -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "2026.12"
  - id: ha-hostnetwork-clusterdns
    why: HA runs hostNetwork with ClusterFirstWithHostNet, so it can address the new Service by its cluster DNS name.
    run: kubectl get deploy home-assistant -n home-automation -o jsonpath='{.spec.template.spec.dnsPolicy}'
    expect_exact: "ClusterFirstWithHostNet"
  - id: no-voice-support-yet
    why: Greenfield. Any voice-support pod means someone started this already.
    run: kubectl get pods -A --no-headers | grep -c -i 'voice-support'
    expect_exact: "0"
  - id: image-tag-exists
    why: The standalone image publishes 0.2.0, 0.2.1, 0.2.2 and latest; a pinned tag that vanished breaks the pull.
    run: |-
      curl -s -H "Authorization: Bearer $(curl -s 'https://ghcr.io/token?scope=repository:ohf-voice/app-voice-support-standalone:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')" https://ghcr.io/v2/ohf-voice/app-voice-support-standalone/tags/list
    expect_contains: "0.2.2"
  - id: no-bench-namespace-left
    why: The investigation used a scratch namespace voice-bench; it must be gone.
    run: kubectl get ns --no-headers | grep -c voice-bench
    expect_exact: "0"
---

# Home Assistant "Next-generation voice" = the Voice Support app (SUPERSEDED 2026-12-05: already rolled out)

> **Status note 2026-12-05 (re-plan dispatch from nightly Step 0.5).** This plan was flagged `needs_replan` because premise `no-voice-support-yet` read `1`. Re-verification (read-only) shows that is because the plan was carried out directly, not because anything drifted: commit `e1eacb628` added `kubernetes/apps/home-automation/voice-support/` exactly as section 3/5 describe (0.2.2, `--no-mdns --models-dir /data/models`, emptyDir 512Mi, no CPU limit, ClusterIP 10900, Recreate); the pod has run 40 h with 0 restarts; and the app log shows HA streaming wake runs (so the Labs flag and the Voice support config entry are live) with Voice PE verdicts `accepted` and arbitration between satellites. Nothing is left for a maintenance window, so the plan is closed as `superseded` instead of rewritten. Observations for whoever follows up (not window work): the Show/Echo satellites DO send runs to the app (contrary to section 6 step 6), several end `run ended before verdict` or `rejected (prefix)`, and one `KaldiFatalError` decode for `hey_jarvis` was logged on 2026-12-04; the German acceptance gate (section 7 test 6) is still an operator observation. The original plan text is kept below unchanged for reference.

> **Version note 2026-12-08.** The image has since been bumped from 0.2.2 to 0.3.0 (tag only; same args, port, probes and emptyDir; the web UI and its debug mode stay off because `--ui-port` is not set). Every "0.2.2" below is the version of the original rollout, not the live one. Live version and rollback: `kubernetes/apps/home-automation/voice-support/app/helmrelease.yaml` and `git revert` of the bump commit.


## 1. Summary

**Scope (operator decision 2026-12-03): the official minimal path.** In Home Assistant 2026.12 "Next-generation voice" (Settings, System, Labs) is **only the Voice Support app**. It is not a speech-to-text or text-to-speech choice. Satellites keep using the existing pipelines (Home Assistant Link cloud STT/TTS, OpenClaw as conversation agent). In-cluster Whisper, Piper and Parakeet are **out of scope**; the measurements from the earlier investigation are kept in Appendix A, marked out of scope.

What the app does, from the official integration page and the app's README/PROTOCOL: when a satellite wakes, HA streams the app the buffered audio; the app (1) re-verifies the wake word with a larger model ("Okay Nabu", "Hey Jarvis", "Hey Mycroft" only), (2) finds where the command starts and ends (better for quiet voices and children), so (3) the wake sound is no longer needed (say wake word and command together), and (4) when several satellites hear one wake word, the one that heard it best answers. Every failure path **fails open**: with the app down, slow or without a model, the detection is accepted as the satellite reported it and HA's own segmenter ends the command.

One pod, ClusterIP only, no HTTPRoute, no GPU, no SOPS secret.

**GPU answer (evidence in section 4): CPU only.** No Intel iGPU (or CUDA/Vulkan) path exists in the app and none is worth adding.

## 2. Live facts this plan builds on (given by the operator, verified live)

- Voice PE and the Show/Echo satellites use `stt.home_assistant_cloud` and `tts.home_assistant_cloud`; pipelines "Household EN/DE (local -> OpenClaw household)"; conversation agent OpenClaw. Local Whisper/Qwen pipelines exist but no satellite uses them.
- **Voice PE currently has `wake_word = no_wake_word` on both slots.** That means the device does no on-device wake word detection, so Voice Support has nothing to verify until a wake word is selected on the device (section 6, step 4).
- HA is `ghcr.io/home-assistant/home-assistant:2026.12.0`, hostNetwork, `dnsPolicy: ClusterFirstWithHostNet`.
- Nothing in `kubernetes/` runs voice services; the Mac mini host Whisper/Qwen3-TTS path described in `docs/troubleshooting/voice-pipeline-setup.md` is untouched by this plan.

## 3. The pod

| Item | Value | Source |
|---|---|---|
| Image | `ghcr.io/ohf-voice/app-voice-support-standalone:0.2.2` (tags 0.2.0, 0.2.1, 0.2.2, latest; amd64 + aarch64; Debian trixie-slim, root) | app-voice-support Dockerfile target `standalone`; ghcr tag list 2026-12-03 |
| Why standalone | HA Container installs have no Supervisor, so HA cannot install the app; docs say to run the standalone image yourself | home-assistant.io/integrations/voice_support, "Running the app in a container" |
| Port | 10900/TCP, plain HTTP + websocket (`/info`, `/run`, `/health`). Mic audio is unencrypted: **ClusterIP only, never a route or LoadBalancer** | Dockerfile `EXPOSE 10900`, docs warning |
| Args | `--no-mdns --models-dir /data/models` | `voice/__main__.py`. **Gotcha:** outside the Supervisor the default model dir is `var/models` *inside the image*, not `/data`, so the flag is required for the volume to matter. mDNS discovery cannot cross into the pod network, so HA is pointed at the Service by hand |
| Env | none required. The image already sets `OPENBLAS_NUM_THREADS=1`. No tokens, no secrets | Dockerfile |
| Probes | `httpGet /health` on 10900 (image HEALTHCHECK has a 2 min start period); `startupProbe` allow 3 min for the first model download | Dockerfile |
| Resources | request cpu 200m, memory 512Mi; limit memory 1Gi; **no CPU limit** (a wake event is a ~1 core burst of a few seconds and HA's deadline for a verdict is 2 s, so throttling is the one way to make it fail open) | measured, section 4 |
| Replicas / strategy | 1, `Recreate`; stateless apart from a re-downloadable model | |
| Placement | no pin; avoid the node already crowded with GPU/media tenants if possible; low latency to HA is all that matters | |
| NetworkPolicy | optional: allow ingress to 10900 only from HA (hostNetwork, so from node IPs) | |

**Model storage: recommend `emptyDir` (sizeLimit 512Mi) mounted at `/data`.** The model (Parakeet TDT-CTC 110M encoder + CTC head, int8, about 166 MB on disk, NVIDIA, CC-BY-4.0) is downloaded from Hugging Face (`rhasspy/voice-incubator-models`), SHA-256 checked, within about 5 s here. A re-download per pod roll costs nothing, and while it is missing the app verifies with Kaldi alone (still fails open). A static Longhorn volume (`voice-support-data`, 1Gi, speaking name per `docs/sops/longhorn.md`, plus the manual one-time `longhorn-volume.yaml` apply) would add an RWO attach, a backup target and a manual step to protect data that is trivially reproducible. Choose Longhorn only if Hugging Face reachability at pod start becomes a problem.

## 4. GPU question: CPU only (evidence)

1. **The runtime is hard-wired to CPU.** `voice/ctc/model.py` and `voice/ctc/acoustic.py` create `onnxruntime.InferenceSession(..., providers=["CPUExecutionProvider"])`. The shipped `requirements.txt` has plain `onnxruntime>=1.20`. In the 0.2.2 image `onnxruntime` 1.32.0 reports `['AzureExecutionProvider', 'CPUExecutionProvider']` (measured), no OpenVINO/CUDA/DML provider, no `openvino` package, no `/dev/dri`.
2. **The rest is CPU by construction.** The wake verdict is Kaldi (a C++ decoder daemon linked against OpenBLAS: one acoustic pass plus four graph searches, which upstream says are "bound by memory, not by instructions"), Silero VAD and microVAD (CPU libraries). None has a GPU backend.
3. **What a GPU build would take:** a forked image with the `onnxruntime-openvino` wheel (or an OpenVINO EP build), a code patch to both provider lists, Intel compute-runtime + IGC in the image, `resources.limits: gpu.intel.com/i915: 1`, render-group `supplementalGroups`, and then it would offload only the Parakeet CTC encoder (about 0.34 s per slice on a slow ARM Green per upstream, a fraction of a 0.29 s verdict on these nodes). Kaldi and the VADs stay on CPU.
4. **Verdict: not worth it.** Measured on k8s-nuc14-02 (ephemeral pod, scratch namespace, deleted afterwards; i915 allocatable was 5/5/5 before and after, no GPU requested): see the table. A verdict arrives in 0.29 s against a 2 s deadline, idle CPU is about zero, and a handful of wake events per day cannot justify a self-maintained image plus a time-share slot of the iGPU that Frigate, Immich, Plex and Jellyfin use.

| Measurement (CPU, 0.2.2, node k8s-nuc14-02, Core Ultra 5 125H, no CPU limit) | Result |
|---|---|
| Model download (166 MB) + load | about 5 s, "Second opinion and placement ready (1.2 s)" |
| Wake verdict latency (app log "accepted"), synthetic EN and DE voices saying "Okay Nabu", 12 runs each | 284 to 288 ms steady, 0.33 to 0.37 s on the very first run; verdict seen by the client 0.29 s after run start. Both voices accepted 12/12 (weak evidence: synthetic voices) |
| CPU per wake event, whole run (4.2 s audio streamed in real time, verification + endpointing) | about 3.9 CPU-seconds (server process), i.e. roughly one core for the length of the utterance; endpointing only (no wake word) 0.9 CPU-seconds |
| Idle CPU | about 0.0002 core (4 ms of CPU in 20 s) |
| Memory | cgroup 510 to 540 MB after load, 635 MB peak under runs (includes page cache of the model) |

Not measured: real household voices, several satellites at once, a real Voice PE stream (no satellite audio was available from here).

## 5. Manifests outline (not committed)

```
kubernetes/apps/home-automation/voice-support/
  ks.yaml                 # Flux Kustomization, path ./app, targetNamespace home-automation
  app/
    kustomization.yaml
    helmrelease.yaml      # bjw-s app-template: one controller, Recreate, emptyDir /data, ClusterIP Service 10900
```

- Validate with `helm template` of the app-template values plus `kubeconform` (kubeconform skips HR CRDs) before commit.
- Nothing user-facing: no HTTPRoute, no Homepage annotation, no Authentik. No SOPS file.
- Add an Uptime Kuma or blackbox TCP check on the Service and an `absent()` guard if an alert is wanted. Not needed for safety, since the feature fails open.

## 6. HA-side steps (UI-managed, in order)

1. Reconcile and wait for the pod: `curl http://voice-support.home-automation.svc.cluster.local:10900/info` from a throwaway pod (or port-forward) must list `okay_nabu`, `hey_jarvis`, `hey_mycroft`, and the log must show the model ready.
2. **Settings, System, Labs: turn on "Next-generation voice" before connecting.** On a Container install HA does not install anything. If the app was already running, restart HA or add the integration manually.
3. **Add the integration manually:** Add integration, "Voice support", host `voice-support.home-automation.svc.cluster.local`, port 10900 (HA is hostNetwork with cluster DNS; fall back to the Service ClusterIP if the name is rejected). The app and HA must be on matching protocol versions (0.2.2 against 2026.12.0, api_version 1).
4. **Voice PE:** on the device page enable the **beta firmware channel** (required so the satellite sends the audio from just before the wake word) and let it update. Then set the on-device wake word, replacing `no_wake_word`: slot 1 **"Okay Nabu"** (English assistant, Household EN), slot 2 **"Hey Jarvis"** (German assistant, Household DE); see section 10. **Any other active wake word on that satellite makes HA verify none of its wake words**, so do not leave a custom or unlisted wake word active on either slot. A wake-word slot change on the PE needs a device reboot to load the second model (known quirk from `voice-pipeline-setup.md`).
5. **Verify the satellite sends pre-wake audio** (section 7, test 3) before declaring it working.
6. Show/Echo satellites: not ESPHome wake-word-audio senders, so they are unaffected and stay as they are.
7. Leave pipelines, STT/TTS and the OpenClaw agent unchanged.

## 7. Verification tests

1. **Pod healthy**: Ready, restarts 0 after 24 h, `/info` lists three wake words, `kubectl logs` shows "Second opinion and placement ready". Node `gpu.intel.com/i915` allocatable still 5/5/5 (this plan requests no GPU).
2. **Integration**: Voice support integration shows connected; no repair issue about protocol mismatch.
3. **Pre-wake audio actually sent**: say "Okay Nabu, turn on the light" in one breath with the beta firmware active; the pipeline debug view must show a wake-word stage with `wake_word_audio_ms` > 0 and the app log must print `okay nabu: accepted (NNN ms)`. If the log shows no run at all, the satellite is not sending pre-wake audio or the Labs flag is off; if runs arrive with no wake fields, the firmware is not the beta.
4. **No wake sound needed**: the command spoken immediately after the wake word is transcribed with its first word intact on 10 of 10 tries.
5. **False-trigger test**: play a sound-alike phrase ("okay natalie", a TV line); the app log shows `rejected` with a reason (`prefix`, `last`, `confusable`) and nothing runs.
6. **German-household acceptance (decision gate)**: upstream accepted 91 to 93 percent of real wake words on its corpora (about 25 percent of a child's before 0.2.0) and the verifier is an English-phrase decoder. Count accepted vs rejected over 20 real attempts by each household member, including children. Below about 90 percent: turn the Labs flag off (section 8) and record the result.
7. **Fail open**: scale the pod to 0; the satellite must still wake and answer exactly as before (no extra delay beyond HA's own timeout). Scale back to 1.
8. **No regression**: the cloud STT/TTS + OpenClaw path answers a normal request; no new Ollama consumer is introduced (Ollama NUM_PARALLEL=1 is not affected).

## 8. Rollback

- HA: Labs, turn off "Next-generation voice" (satellites immediately go back to HA-side endpointing and unverified wake words; the integration is removed). Optionally set the Voice PE wake word back to `no_wake_word` and the firmware channel back to stable.
- GitOps: `git revert <voice-support commit> && git push`. emptyDir data vanishes with the pod; no PVC is created or touched, nothing in namespace `backup` is involved.

## 9. Interference notes

- Namespace `home-automation` only; no change to Ollama, storage classes, the GPU plugin or any GPU consumer.
- Do the HA-side steps outside an HA roll window; changing the satellite wake word reboots the PE, so do it when nobody is talking (a PE holding a stream wedges if a voice server restarts, per `voice-pipeline-setup.md`).
- Security: raw microphone audio crosses the pod network in clear HTTP from HA to the app. ClusterIP only, no route, optional NetworkPolicy. The image runs as root and downloads one model from Hugging Face at start; the image tag is pinned. Third-party image: bump tags, never rebuild.

## 10. Decisions (operator answers, 2026-12-03)

Status stays `draft` (awaiting go). Nothing is rolled out.

1. **Go on Voice Support: yes, with the German acceptance gate kept.** Voice PE has two lanes: slot 1 = English assistant ("Household EN") with wake word **"Okay Nabu"**; slot 2 = German assistant ("Household DE") with wake word **"Hey Jarvis"**. Both are on the supported list, so Voice Support verifies both lanes. This replaces the earlier proposal (Okay Nabu = German, Hey Jarvis = English) in section 6 step 4; no other wake word may stay active on either slot.
2. **Beta firmware on the Voice PE: accepted** (it is the operator's test device).
3. **Model storage: `emptyDir`** (accepted); no Longhorn volume.
4. **No CPU limit: accepted.**
5. **GPU question closed: CPU only, leave as is.**
6. **German acceptance gate stays:** about 90 percent accepted over 20 real attempts, otherwise turn the Labs flag "Next-generation voice" off (section 8).

## Appendix A. OUT OF SCOPE: benchmark if we ever go fully local

Kept only as reference, **not part of this plan**. Measured 2026-12-03 on k8s-nuc14-02 in ephemeral pods (deleted), 4-CPU quota, neighbours running, synthetic test clips (DE 4.9 s, EN 3.6 s); STT latency = audio-stop to transcript, warm median.

| STT | Device | DE | EN | RSS |
|---|---|---|---|---|
| faster-whisper large-v3-turbo int8 | CPU | 9.35 s | 9.34 s | 2.6 GB |
| sherpa Parakeet v3 (wyoming-whisper 3.9.1) | CPU | 1.45 s | 1.29 s | 1.9 GB |
| OpenVINO whisper large-v3-turbo int8 | CPU | 4.44 s | 5.33 s | 2.0 GB |
| OpenVINO whisper large-v3-turbo int8 | Intel iGPU | 1.31 s | 1.20 s | 1.05 GB |
| OpenVINO whisper small int8 | Intel iGPU | 0.71 s | 0.52 s | 1.0 GB |

Sustained 90 s loop of the turbo model: CPU 36.1 W package and 86 C against idle 19.3 W / 58 C (about 84 J per command); iGPU 32.5 W and 69 C (about 17 J per command). TTS: Piper `de_DE-thorsten-medium` first audio 0.59 s at an 8-CPU quota but 2.1 s at 2 CPUs (CFS throttling of onnxruntime threads); `thorsten-high` 9.9 s at 2 CPUs. Upstream wyoming-whisper has no Intel GPU backend (its GPU image is NVIDIA-only), so an iGPU speech-to-text would need a self-built OpenVINO image. Voice Incubator (the other OHF "new voice" app) is English-only and experimental, so it was not considered.

## Sources

- Home Assistant 2026.12 release notes (Next-generation voice, Voice support) and the Voice support integration page (requirements, Container install, fail-open behaviour): home-assistant.io/blog/2026/12/02/release-202612, home-assistant.io/integrations/voice_support
- OHF-Voice/app-voice-support at 0.2.2: README, DOCS.md, PROTOCOL.md, CHANGELOG.md, `voice_support/Dockerfile`, `requirements.txt`, `voice/__main__.py`, `voice/ctc/*.py`, `wake.yaml`; image `ghcr.io/ohf-voice/app-voice-support-standalone`
- Model: NVIDIA Parakeet TDT-CTC 110M (CC-BY-4.0) via `rhasspy/voice-incubator-models`; Kaldi acoustic model from the rhasspy-speech dataset
- Appendix A: OHF-Voice/wyoming-faster-whisper 3.9.1, wyoming-piper 2.5.4, Intel compute-runtime 26.44, OpenVINO GenAI 2026.5
