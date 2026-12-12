---
plan_id: phonon-tts-0.8.1
component: phonon-tts
pr: 674                               # Renovate "update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 -> 0.8.1 )", OPEN, automerge disabled by config
kind: image
current: "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
target: "0.8.1@sha256:30cd25e41d2277c0f24dd698bcba0bc75151ed1bbf9e6ce47d5cd184a6f6fee9"
update_type: patch
risk: low                             # stateless server, read-only model mount, 1 replica, git-revert rollback, no schema/data migration.
                                      # Cost of failure = TTS (OpenClaw voice, Open WebUI read-aloud, HA Wyoming TTS) down for minutes.
est_duration_min: 20                  # Recreate rollout incl. model load (startup probe budget 36 x 5 s = 180 s) + smoke suite + canary wait
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/phonon-tts          # values.controllers.phonon-tts.containers.{de,en}.image.tag (both containers, same line edited twice)
    - deployment/phonon-tts           # strategy Recreate, pod replaced; both containers (de :8000/:10401, en :8001/:10402) restart together
    - service/phonon-tts              # unchanged; endpoints empty during the Recreate gap
    - cronjob/phonon-tts-canary       # read only; its pushed series are the verification instrument
    - prometheusrule/phonon-tts-alerts  # read only (ns monitoring)
  shared: [monitoring]                # section 4 reads Prometheus + Pushgateway; no HTTPRoute, no Authentik, no Gateway, no Longhorn change
depends_on: []
conflicts_with:
  - kube-prometheus-stack-93.3.0      # section 4 reads Prometheus/Pushgateway; (superseded id, kept so a same-night 94.4.x bump keeps the ref resolvable)
  - longhorn-1.13.0                   # model volume phonon-tts-model is an RWO Longhorn volume; an engine/manager roll detaches it mid-rollout
  - cilium-1.20.5                     # CNI roll would break the pod-to-pod smoke/canary path while gates are read
  - talos-linux-1.14.6                # node reboot reschedules the pod and invalidates the Recreate timing
exclusive: false
security_ref: F-2407abb7
capability_change: false              # bug-fix patch: no API removed, no new port/route/permission. ONE behaviour shift, declared in section 1:
                                      # a request naming NO voice now gets PTTS_VOICE (Anton/Juniper) instead of the checkpoint's English voice.
rollback_class: git-revert
finding_refs: [F-2407abb7]
review: null
status: superseded                    # 2026-12-09: Renovate retargeted PR #674 to 0.8.2; superseded by phonon-tts-0.8.2
                                      # (runbooks/maintenance/plans/phonon-tts-0.8.2.md), which carries these finding_refs.
                                      # Never reviewed or windowed; do not run.
superseded_by: phonon-tts-0.8.2
window: null
premises:
  - id: phonon-live-image-is-0-8-0
    why: >-
      The plan bumps FROM 0.8.0. If the live pod already runs 0.8.1 (someone merged #674) or another digest, the baseline in
      section 4 is meaningless and the work is already applied. Any other image string fails.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'
    expect_contains: "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
  - id: phonon-repo-pin-is-0-8-0-twice
    why: >-
      PR #674 edits exactly two lines (de + en container). If the repo no longer carries two 0.8.0 pins the PR no longer
      applies cleanly or was merged. Prints a count other than 2 and fails.
    run: grep -c "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
    expect_exact: "2"
  - id: phonon-hr-ready
    why: >-
      Do not stack a bump on a release that is not Ready (upgrade.remediation is rollback, retries 3). Anything but True fails.
    run: kubectl get helmrelease phonon-tts -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: phonon-ready-replicas
    why: >-
      Baseline must be a healthy 1/1 deployment. 0 (pod down) prints 0 or empty and fails.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: phonon-thread-cap-live
    why: >-
      RAYON_NUM_THREADS=6 and OMP_NUM_THREADS=6 on BOTH containers are load-bearing (without them RTF 0.75 instead of 0.21,
      docs/sops/phonon-tts.md). Four values expected; a dropped or changed cap prints a different string and fails.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="RAYON_NUM_THREADS")].value}{" "}{.spec.template.spec.containers[*].env[?(@.name=="OMP_NUM_THREADS")].value}'
    expect_exact: "6 6 6 6"
  - id: phonon-strategy-recreate
    why: >-
      Single replica on an RWO Longhorn volume must not RollingUpdate (Multi-Attach lottery, docs/sops/longhorn-rwo-multi-attach.md).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: phonon-model-pvc-bound
    why: >-
      The model lives only on the static volume (no HF token in cluster). An unbound PVC means the new pod crash-loops with
      "no checkpoint at /models/model". Anything but Bound fails.
    run: kubectl get pvc phonon-tts-model -n ai -o jsonpath='{.status.phase}'
    expect_exact: "Bound"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/phonon-tts.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-07"
---

# phonon-tts 0.8.0 -> 0.8.1 (ghcr.io/gradium-ai/ptts-openai-server)

## 1. Summary & why held

**What changes.** `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`: the image tag of BOTH containers (`de`, `en`) moves from
`0.8.0@sha256:0656fcbd...` to `0.8.1@sha256:30cd25e4...` (full digests in frontmatter; the new digest was read from the ghcr
manifest of tag `0.8.1` on 2026-12-07 and equals what Renovate PR #674 writes: its diff is exactly those two lines, CI `Flate Render
Gate` + both `Flux Local Diff` checks SUCCESS). One pod, Recreate, ~3 min of TTS downtime.

**Why held.** The auto-updater's G3 gate could not verify release notes: the image repo `gradium-ai/ptts-openai-server` has no
GitHub releases of its own (`gh release view -R gradium-ai/ptts-openai-server` -> repository not found). The notes live on the
source repo `gradium-ai/xn-ptts` (tag `v0.8.1`, "Phonon 0.8.1"; linked from the Renovate PR body). Held for lack of a
machine-verifiable source, NOT for a stated break.

**Release notes read (from the PR body, upstream text):**
- "Default voice for the OpenAI server: `--voice` (`PTTS_VOICE`) sets the voice of requests that name none, for the HTTP API and
  Wyoming. A German server no longer reads German in the checkpoint's English voice when Home Assistant's `tts.speak` sends no
  voice (#413)." -> the only behaviour shift relevant to us. We already set `PTTS_VOICE` (Anton on `de`, Juniper on `en`), so a
  voice-less HA request changes from the checkpoint voice to Anton/Juniper. Intended fix; flagged here because a household
  member could notice a different voice on HA announcements that name no voice.
- WebSocket server accepts catalog `voice_id`; `ready` reports real sample rate. We do not use the WebSocket server.
- Japanese number/unit normalisation. We run `de` and `en` only.
- QNN runner text-embedding lookup; Android Gradle layout. Not applicable to the CPU server image.
- "No API was removed." Default model and Core ML export unchanged -> no model volume change, no re-population of
  `phonon-tts-model`.

**Security driver.** Finding `F-2407abb7` (the `0.8.0` image has fixable findings and a newer upstream tag exists; detail lives
in the findings DB only, see `runbooks/policy-cli.py finding show F-2407abb7`). Upstream's notes do NOT state that 0.8.1
closes them. This plan therefore does not claim remediation: step 6 re-scans, and the finding is closed only if that scan shows
the 0.8.1 image clean of the flagged items (otherwise report that the newest tag still carries them, which is the AR-029 path, not
a rebuild: third-party image rule in CLAUDE.md).

**Constraints honoured (CLAUDE.md / docs/sops/phonon-tts.md):** thread cap 6 stays untouched on both containers; the model stays on
the static Longhorn volume `phonon-tts-model` (read-only mount, not edited); voices are selected by NAME (`Anton`, `Juniper`), no
design prompt; the `wyoming-*` voice pods in `home-automation` (e.g. `wyoming-ov-0`, Whisper STT) are not touched.

## 2. Pre-checks

Run from the repo root with kubectl on PATH. Each must print the stated result; STOP on any miss.

```bash
# 2.1 PR still the same two-line change, CI green, mergeable
gh pr view 674 --json state,mergeable,statusCheckRollup --jq '{state,mergeable,checks:[.statusCheckRollup[]|.conclusion]}'
# expect: state OPEN, mergeable MERGEABLE, every check SUCCESS
gh pr diff 674 | grep -E '^[+-] ' 
# expect EXACTLY 4 lines: two "-  tag: 0.8.0@sha256:0656..." and two "+  tag: 0.8.1@sha256:30cd25e41d2277c0f24dd698bcba0bc75151ed1bbf9e6ce47d5cd184a6f6fee9"

# 2.2 Upstream release notes still read as in section 1 (source repo, not the image repo)
gh release view v0.8.1 -R gradium-ai/xn-ptts --json tagName,body --jq .body | grep -i -e 'no API was removed' -e 'default voice'
# expect both phrases; if the notes were edited to add a breaking item, STOP and re-plan

# 2.3 Registry digest of tag 0.8.1 still equals the PR's pin (guards a re-pushed tag)
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:gradium-ai/ptts-openai-server:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.manifest.v1+json" https://ghcr.io/v2/gradium-ai/ptts-openai-server/manifests/0.8.1 | grep -i docker-content-digest
# expect: sha256:30cd25e41d2277c0f24dd698bcba0bc75151ed1bbf9e6ce47d5cd184a6f6fee9

# 2.4 Nothing else in flight / alerts quiet
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A | awk 'NR==1 || $5 != "True"'
kubectl get pods -n ai -l app.kubernetes.io/name=phonon-tts
# expect: no non-True rows; phonon-tts pod 2/2 Running
```

2.5 Baseline capture (the post-change gates compare against it). Run the smoke suite against the CURRENT 0.8.0 pod and keep the
output. `openclaw` in `ai` ships python3 and is the SOP's exec target (no throwaway pod needed; the script only talks HTTP/TCP):

```bash
for m in functional wyoming "perf --runs 10"; do kubectl exec -i -n ai deploy/openclaw -c app -- python3 - $m < runbooks/tests/phonon-tts-smoke.py; done
# baseline 2026-12-03/12-07: RTF p95 < 0.4, TTFA p95 < 0.5 s, 1200-char chunk < 20 s; any FAIL line here means STOP (service already unhealthy)
```

2.6 Voice-less baseline for the CONTENTS ASSERTION (section 4, V5): synthesize the same short German sentence three times,
(a) explicit `"voice":"Anton"`, (b) explicit `"voice":"Anton"` again, (c) NO voice field, and record the WAV durations. (a) vs (b)
is the noise floor of the gate. Script (saved to the scratchpad, pass the port as an argument):

```bash
cat > /tmp/voicecmp.py <<'EOF'
import json, struct, sys, urllib.request
host, port, text = "phonon-tts.ai.svc.cluster.local", int(sys.argv[1]), sys.argv[2]
def dur(voice):
    body = {"model": "x", "input": text, "response_format": "wav"}
    if voice: body["voice"] = voice
    r = urllib.request.urlopen(urllib.request.Request(f"http://{host}:{port}/v1/audio/speech", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=60).read()
    ch, rate = struct.unpack("<H", r[22:24])[0], struct.unpack("<I", r[24:28])[0]
    return round((len(r) - r.find(b"data") - 8) / 2 / ch / rate, 3)
print("explicit1", dur(sys.argv[3]), "explicit2", dur(sys.argv[3]), "novoice", dur(None))
EOF
kubectl exec -i -n ai deploy/openclaw -c app -- python3 - 8000 "Guten Morgen, das Licht in der Küche ist an." Anton < /tmp/voicecmp.py
kubectl exec -i -n ai deploy/openclaw -c app -- python3 - 8001 "Good morning, the kitchen light is on." Juniper < /tmp/voicecmp.py
```

Record the six numbers. (The script is run from stdin so nothing is written into the pod.)

## 3. Steps

1. Merge Renovate PR #674 (squash), the whole change is the two tag lines; do not hand-edit:

   ```bash
   gh pr merge 674 --squash --subject "fix(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 -> 0.8.1 )"
   git pull --ff-only origin main
   git log -1 --format=%s
   grep -c "0.8.1@sha256:30cd25e41d2277c0f24dd698bcba0bc75151ed1bbf9e6ce47d5cd184a6f6fee9" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
   # expect the subject to be the PR's, and a count of 2
   ```

   Fallback if the PR cannot merge (conflict): edit the two `tag:` lines in `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`
   to the target string in frontmatter with the Edit tool (no sed needed), `git commit --only kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`,
   verify `git log -1 --format=%s` is yours, push.

2. Let the Flux webhook reconcile (no manual `flux reconcile`). Wait for the NEW generation, not just rollout status (an old
   generation can read as Ready):

   ```bash
   kubectl rollout status deploy/phonon-tts -n ai --timeout=10m
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].imageID}{" "}{.status.containerStatuses[*].ready}{"\n"}{end}'
   # expect ONE pod, both imageIDs ...@sha256:30cd25e4..., ready "true true"; a lingering 0656 imageID = old generation
   ```

   Expected: ~1-3 min gap with no endpoints (Recreate), pod `2/2`. Startup probe allows 180 s per container.

3. Run the verification in section 4 BEFORE leaving the window. Do not proceed to step 6 until V1-V5 pass.

4. Home Assistant check (UI-managed, not in git): in HA, Settings > Devices & services > Wyoming Protocol: the two phonon entries
   (`:10401`, `:10402`) must show no "Retrying setup" / "Failed to set up". A Wyoming client reconnect after the pod bounce is
   expected; if an entry is stuck, reload that integration entry once (HA UI action, not a cluster change).

5. Same-window follow-ups: none required (no consumer config changes, no secrets, OpenClaw/Open WebUI keep the same Service).
   Do not restart OpenClaw.

6. Security finding closure (after V1-V5): re-run the image scan for `ptts-openai-server:0.8.1` via the sweep's security check
   (`runbooks/security-check.py`, or wait for the next sweep) and compare against `finding show F-2407abb7`. Close the finding
   with `runbooks/policy-cli.py finding close F-2407abb7 --commit <sha of the merge>` ONLY if the flagged items are gone; if 0.8.1
   still carries them, leave it open and record that no fixed tag exists (AR-029 path; never rebuild the image).

## 4. Verification

Prometheus access: `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 &` (kill the port-forward
afterwards). T0 below = the time the new pod became Ready (`kubectl get pod ... -o jsonpath='{.status.startTime}'` plus model
load; use the first `Ready` condition transition time).

- V1 (floor, can fail): `kubectl get helmrelease phonon-tts -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'`
  must print `True` AND the deployment's container images (`kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'`)
  must both contain `0.8.1@sha256:30cd25e4...`. Fails if Helm rolled back to 0.8.0 (the HR can still read Ready after a rollback,
  which is why the image string is asserted, not the Ready flag alone).
- V2 thread cap preserved (the load-bearing setting): re-run the `phonon-thread-cap-live` premise command; must print `6 6 6 6`.
  Fails if the chart render dropped the env.
- V3 smoke suite: re-run the section 2.5 loop; every line `PASS`, no `FAIL`. Gates (from the SOP): TTFA p95 < 0.5 s, RTF p95 < 0.4,
  1200-char chunk < 20 s, no 5xx. A run that overlaps the rollout fails with status 0 (that is the failure it detects): wait for
  `2/2 Ready` first. Then `python3 - concurrency --seconds 40 --ramps 1,3,5` must show 429s only above 4 parallel requests per
  language (a changed `PTTS_MAX_CONCURRENT_REQUESTS` default would show 429s earlier or never).
- V4 canary freshness and success (both must hold, measured after T0 + 10 min so at least one 5-minute canary run came from the
  new pod): query Prometheus for
  `phonon_canary_success{job="phonon-tts-canary"}` (must be `1` for `lang="de"` and `lang="en"`) and
  `phonon_canary_last_run_timestamp_seconds{job="phonon-tts-canary"} > <T0 epoch>` (must return both series). The timestamp clause
  is the part that can fail: the Pushgateway keeps the LAST pushed values, so a stale `success=1` from the old pod would otherwise
  read green with a dead service. An empty result or timestamps older than T0 = FAIL.
  CONTROL: metric phonon_canary_success - must read 1 for lang de and en, series pushed after T0.
  CONTROL: metric phonon_canary_last_run_timestamp_seconds - must exceed T0 for both langs (staleness guard).
  CONTROL: metric phonon_canary_rtf - must stay below 0.4 (baseline idle 0.1-0.25; PhononTTSSlow fires above 0.5).
  CONTROL: metric kube_pod_container_status_restarts_total - the new pod's de and en containers must show 0 restarts after 15 min.
  CONTROL: alertname PhononTTSPodNotReady - not firing.
  CONTROL: alertname PhononTTSCanaryFailing - not firing (and not pending).
  CONTROL: alertname PhononTTSPodCrashLooping - not firing.
  CONTROL: alertname PhononTTSSlow - not firing.
- V5 CONTENTS ASSERTION: the changed behaviour (default voice for voice-less requests) is correct, and the audio is real speech, not
  just a 200. Measured by the section 2.6 script re-run against the new pod and compared with the baseline from step 2.6:
  `novoice` duration must be within 5% of `explicit1` for the SAME language (after 0.8.1 a voice-less request uses
  `PTTS_VOICE`, so it must match the explicit Anton/Juniper request), and `explicit1` vs `explicit2` must also agree within 5% (the
  noise floor; if that is wider than 5% the gate cannot discriminate and V5 must be reported as inconclusive, not passed). Failure
  signatures: `novoice` differing from `explicit1` by more than the noise floor means the default voice is not taking effect; an HTTP
  4xx on the voice-less request means 0.8.1 now rejects a missing voice; duration near 0 means silence. In addition the smoke
  suite's own "wav not silent" check asserts duration > 1 s and RMS > 200 on the mid-length sentence for both languages.
  CONTENTS ASSERTION: voice list intact - `GET /v1/audio/voices` on :8000 and :8001 still lists `Anton` / `Juniper` (smoke
  `voices <lang> lists ...` check; fails if the catalog failed to load from `/models/voices/voices.jsonl`).
- V6 (negative control, proves V4/V5 can fail): before trusting a green V4, confirm the instrument is live by checking that the
  query `phonon_canary_success{job="phonon-tts-canary"}` returns exactly two series. If it returns zero rows the gate is blind
  (`PhononTTSCanaryAbsent` would also be firing) and the window must treat the result as FAIL, not pass.

PASS = V1-V5 green. V6 green is a precondition for trusting them.

## 5. Rollback

Stateless service, read-only model volume, no migration: a pure GitOps revert is a complete rollback.

1. `git revert <merge commit of #674> --no-edit` (find with `git log --oneline -3 -- kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`),
   `git log -1 --format=%s` to confirm the subject is the revert, push to main.
2. Flux re-applies the 0.8.0 pin; Recreate again (~3 min gap). Confirm: both container images contain
   `0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629`, pod `2/2`, section 2.5 smoke loop all PASS, canary
   `phonon_canary_success` 1 for de and en with timestamps newer than the revert.
3. Renovate will re-open the 0.8.1 PR; add a time-boxed deny rule to `runbooks/auto-update-policy.yaml` only if the operator wants it
   held (git-tracked, reviewed).
4. If the new pod crash-loops on `no checkpoint at "/models/model"`, the cause is the model volume, not the image: repopulate
   per docs/sops/phonon-tts.md section 4 (do NOT delete `phonon-tts-model`; it is `prune: disabled` and storage-safety rules apply).
5. Consumer-side emergency fallback (only if TTS must be back before the revert lands): docs/sops/phonon-tts.md section 4
   "Fallback to the Mac mini Qwen server".

## 6. Interference notes

- **Everything that speaks:** OpenClaw `say`/`tts-local` (morning briefing voice notes; check due OpenClaw crons and in-flight
  `say` before the push, per the standing feedback to not roll things under a running briefing), Open WebUI read-aloud, Home
  Assistant Wyoming TTS (`:10401`/`:10402`). All lose TTS for ~1-3 min (Recreate; no replica to fail over to). OpenClaw has
  `OpenClawVoiceProviderDown` (critical) driven by `openclaw-probe`: a rollout that outlasts the probe window can page. The nightly
  03:30 slot is fine; avoid the briefing hour.
- **Wyoming voice pods in `home-automation` (`wyoming-*`, Whisper STT) are separate workloads and are not touched.** This plan does
  not change Whisper, its model, or its CPU settings; nothing here may reduce STT performance. The phonon pod shares nodes' CPU
  with it (no CPU limit on phonon by design), so do NOT run the `concurrency` ramp while an HA voice session is being used.
- **Shared infra:** `monitoring` (Prometheus + Pushgateway are the instrument; a same-night kube-prometheus-stack roll blinds V4,
  hence the `conflicts_with` entry). `longhorn-1.13.0`, `cilium-1.20.5` and `talos-linux-1.14.6` are listed because each disturbs
  the RWO model volume attach, the pod network or the node while the gates are read. The `exclusive: true` plans are also
  excluded by the scheduler itself.
- **Not touched:** no HTTPRoute/Authentik/Gateway, no secrets, no Longhorn Volume/PV/PVC, no Homepage, no consumer config.
- **Thread cap and model volume** are unchanged by design; if the reviewer sees either in the diff, reject the plan.
- Sibling updates: other `ai`-namespace plans (anythingllm, mcpo, paperclip) do not share this pod or volume; no ordering constraint.
