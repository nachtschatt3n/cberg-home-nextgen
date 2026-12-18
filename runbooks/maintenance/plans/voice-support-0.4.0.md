---
plan_id: voice-support-0.4.0
component: voice-support
pr: 743
kind: image
current: "0.3.1"                      # live 2026-12-16: deploy/voice-support image
                                      # ghcr.io/ohf-voice/app-voice-support-standalone:0.3.1, pod
                                      # voice-support-f8b74c65b-qfsvx on k8s-nuc14-03, 0 restarts since 2026-12-10.
target: "0.4.0"                       # tag only (house form for this app, same as PR #743). Index digest read
                                      # 2026-12-16 from ghcr.io: sha256:580767dfa9bcc0c7d39a56f5a31416cf4ca9022362fb88cc2a0f2bb71c930381
                                      # (amd64 + arm64). Published upstream 2026-12-15T20:33Z.
update_type: minor
risk: low                             # One single-replica Recreate pod, ClusterIP only, fails OPEN (HA lets the
                                      # wake word through when the app is down or slow). No protocol change
                                      # (voice/protocol.py untouched 0.3.1..0.4.0), no CLI flag change, still runs
                                      # as root. The real exposure is behavioural: new Parakeet veto can REFUSE
                                      # Okay Nabu / Hey Jarvis wakes that 0.3.1 accepted (section 1.2). That is
                                      # reversible by revert, never data loss.
est_duration_min: 25                  # pre-checks 7 + edit/commit/push/propagate 5 + Recreate (pull ~1 GB,
                                      # start ~45 s, model already on the volume) 3 + gates 10
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/voice-support       # the edit: values.controllers.voice-support.containers.app.image.tag
    - deployment/voice-support        # strategy Recreate: the one pod is replaced
    - service/voice-support           # unchanged (ClusterIP 10900); no endpoints for ~1 min during Recreate
    - pvc/voice-support-data          # longhorn-static RWO, volume voice-support-data; detached + re-attached only.
                                      # NOT BACKED UP by policy (household audio). No PVC/PV/Volume action of any kind.
  shared: [longhorn, monitoring, ha-voice-pipeline]
                                      # longhorn: RWO detach/attach of voice-support-data during Recreate.
                                      # monitoring: section 4 reads kube-state-metrics series via Prometheus (read-only).
                                      # ha-voice-pipeline: every satellite's wake-word second opinion goes through
                                      # this pod; while it is down HA fails open (wakes are let through unchecked).
                                      # Run-order note only: phonon-tts / wyoming-stt / HA plans share the pipeline
                                      # but not this object, and HA is NOT restarted here.
depends_on: []
conflicts_with:
  # window-level conflicts only (narrowed rule 2026-12-14); ordering-only overlaps are in touches.shared
  - app-template-5.4.0                # (a) same HelmRelease/file: voice-support/app/helmrelease.yaml chart version line
  - helm-drift-detection              # (a) its P1 gives helmrelease/voice-support a new generation; same object
  - longhorn-priority-class-critical  # (b) full storage downtime, detaches voice-support-data (unbacked-up) mid-Recreate
  - longhorn-1.13.0                   # (b) live engine upgrade under the RWO voice-support-data volume; one-way
  - talos-linux-1.14.6                # (b) node reboots reschedule the pod and re-attach the volume; invalidates 4.x baseline
  - etcd-timeouts-5000-500            # (b) etcd/apiserver restarts on all CP nodes stall the Recreate and gate 4.1
  - flux-oci-chart-sources            # (b) stage 6 rolls longhorn-manager + cilium under the unbacked-up RWO re-attach (plan-reviewer 2026-12-18)
exclusive: false
security_ref: null                    # no security driver. F-aff84a0d is an AR-029 ACCEPTED scan row for the 0.3.1
                                      # image (already-newest at the time); it is not why this bump exists.
capability_change: true               # 0.4.0 adds a user-facing wake word SENSITIVITY setting (new Settings page +
                                      # websocket command settings/sensitivity, persisted in /data/settings.json) and
                                      # a new verdict class: Parakeet may now VETO a wake Kaldi accepted (Okay Nabu,
                                      # Hey Jarvis) and overturn `confusable` refusals. That changes what the software
                                      # decides for the household, not just how. Exposure is unchanged (page still
                                      # port-forward only, no Service port, no route).
rollback_class: git-revert            # nothing forward-only: protocol, args, model dir, wake_debug format unchanged;
                                      # 0.4.0 writes /data/settings.json ONLY when someone changes the sensitivity, and
                                      # 0.3.1 never reads that file (verified: voice/settings.py is new in 0.4.0).
finding_refs: [F-d26b0601]            # F-d26b0601 = open version row 0.3.1 -> 0.4.0 (verified 2026-12-18). Not answered: (F-33f1af2e is the applied 0.3.0 -> 0.3.1 row; F-6daf79d5 is the
                                      # app-template chart stream owned by app-template-5.4.0).
post_apply_gates: []                  # does not restart Home Assistant (HA core/pod untouched); no node reboot.
review: ready-for-go@2026-12-18   # plan-reviewer 2026-12-18 (sweep d14e846f): needs-fix on 2 FRONTMATTER-only blockers (missing F-d26b0601 ref, missing flux-oci-chart-sources conflict), both applied by the sweep orchestrator; premises 5/5, upstream 0.3.1..0.4.0 source verified. Nonblocking: 4.1 re-run at Ready+10min; 4.4 rec cap ~1000 entries. Operator GO required (capability_change).
status: vetted
window: null
premises:
  - id: live-image-is-0.3.1
    why: >-
      Every baseline here was captured on 0.3.1. If the Deployment already moved (PR #743 merged by hand or
      Step 0), the work is already applied and this plan must be retired, not re-run.
    run: kubectl get deploy voice-support -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/ohf-voice/app-voice-support-standalone:0.3.1
  - id: repo-pin-is-0.3.1
    why: "Step 3.1 substitutes exactly this line; it must occur once."
    run: grep -c 'tag. 0\.3\.1$' kubernetes/apps/home-automation/voice-support/app/helmrelease.yaml
    expect_exact: "1"
  - id: hr-ready
    why: "A HelmRelease already failing would mask whether the bump itself reconciled."
    run: kubectl get helmrelease voice-support -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: strategy-recreate
    why: >-
      RWO Longhorn volume at replicas 1: RollingUpdate would Multi-Attach-block the new pod
      (docs/sops/longhorn-rwo-multi-attach.md). Read from the RENDERED Deployment, not the values.
    run: kubectl get deploy voice-support -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: data-volume-healthy
    why: >-
      voice-support-data has NO backup (policy). A Recreate on a degraded volume is the one way this plan could
      lose the kept wake word recordings; refuse to run unless attached/healthy.
    run: kubectl get volumes.longhorn.io voice-support-data -n storage -o jsonpath='{.status.state}/{.status.robustness}'
    expect_exact: attached/healthy
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/home-assistant-updates.md
generated: "2026-12-16"
---

# voice-support 0.3.1 -> 0.4.0 (Parakeet veto + sensitivity setting)

## 1. Summary & why held

Bump `ghcr.io/ohf-voice/app-voice-support-standalone` from `0.3.1` to `0.4.0` in
`kubernetes/apps/home-automation/voice-support/app/helmrelease.yaml` (one line). Byte-identical to
Renovate PR #743 (CI green 2026-12-16: Flate Render Gate, Flux Local Diff helmrelease + kustomization).

### 1.1 Why it was held

`coverage.py` snapshot (sweep cycle ef0eb1db, 2026-12-16): lane PLAN, reason *"0.x release-line move
(0.3 -> 0.4) - at major 0 the minor IS the breaking axis; needs an assessed window plan"*. Structural hold,
not a release-notes signal. After reading the full compare `0.3.1...0.4.0`, there is **no breaking
interface change** for this deployment, but there IS a deliberate behaviour change (1.2), which is why this
plan declares `capability_change: true`.

### 1.2 Upstream evidence (OHF-Voice/app-voice-support, release 0.4.0, 2026-12-15)

Release body: #48 release, #41 base image trixie-2026.11.1, #38 spoken-name lookup, #46 Hey Jarvis veto,
#44 STT start after overturn, #42 Okay Nabu veto + sensitivity, #47 run as any user / read-only root.
`voice_support/CHANGELOG.md` 0.4.0, quoted:

- *"the second opinion can now reject a wake word the first check accepted when it is sure that was not it;
  the page says **Second opinion rejected what Kaldi accepted**. Of 1,868 real wake words recorded on Voice
  PEs, 91.9% are accepted instead of 87.7%."* (Okay Nabu: overturn threshold 1.2 -> 1.1, veto at 1.65/2.0)
- *"'Hey Jarvis' gets the same two checks ... That household is all we have measured Hey Jarvis on so far."*
  PR #46 states the risk outright: *"the veto may refuse some real Hey Jarvis wake words in other homes."*
- *"**Wake word sensitivity** on a new **Settings** page ... Fewer false wakes, Balanced (the default) or
  Fewer misses"*, stored in `<data>/settings.json`.
- *"Wake word debugging, **Keep wake word audio** and the recordings it kept, moved to their own **Debug**
  page."* (`voice/wake_debug.py` is unchanged; only the page layout moved.)
- *"The standalone image runs as a user other than root ... It now writes only to `/data`"*; Dockerfile adds
  `mkdir -m 1777 /data`. No `USER` line was added, so the image still runs as root by default.

What does NOT change (read from the compare, not assumed): `voice/protocol.py` (HA API version) untouched;
no argparse flag added or removed (`--no-mdns --models-dir --data-dir --ui-port --ui-trusted-proxy` all
still valid); `voice/downloads.py` untouched (same model `parakeet-tdt_ctc-110m-en-int8`, already cached on
the volume, so no re-download); port 10900 and `/health` unchanged.

### 1.3 Wiring (verified live 2026-12-16)

- Deployment `voice-support` (app-template 5.3.0), `strategy: Recreate`, runs as uid 0, no CPU limit,
  1Gi memory limit. Pod on k8s-nuc14-03.
- `/data` = PVC `voice-support-data` -> PV/Volume `voice-support-data` (longhorn-static, 2Gi, 2 replicas,
  attached/healthy). Holds `models/parakeet-tdt_ctc-110m-en-int8`, `wake_debug/settings.json`
  (`{"enabled": true}` - Keep wake word audio is ON) and `wake_debug/recordings` (686 entries). **Not backed
  up by operator decision 2026-12-10** (household audio; `docs/sops/backup.md`, `volume/volume.yaml`).
  There is no `/data/settings.json` today.
- Service `voice-support` ClusterIP 10900; no HTTPRoute, no LB; page on 8099 reachable only via
  `kubectl port-forward` (`--ui-trusted-proxy 127.0.0.1`).
- Consumer: Home Assistant "Voice support" integration (manual config entry, Service DNS). HA fails open.
- Household use (pod log, last 72h): Okay Nabu 80 accepted / 29 rejected / 10 not checked; Hey Jarvis 4
  rejected. Satellites seen: show_kitchen, show_kiosk, show_techo5, master_bedroom_techodot.

## 2. Pre-checks

All commands in zsh on the Mac mini, repo `/Users/mu/code/cberg-home-nextgen`.

```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --ff-only

# 2.1 premises (fail-closed; must be 5/5 PASS)
.venv/bin/python3 runbooks/plan-premises.py voice-support-0.4.0

# 2.2 the tag still points at the reviewed index (guards a retag)
T=$(curl -s 'https://ghcr.io/token?scope=repository:ohf-voice/app-voice-support-standalone:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -sI -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json' https://ghcr.io/v2/ohf-voice/app-voice-support-standalone/manifests/0.4.0 | grep -i docker-content-digest
#   PASS: sha256:580767dfa9bcc0c7d39a56f5a31416cf4ca9022362fb88cc2a0f2bb71c930381
#   FAIL: another digest or no line -> STOP, re-plan (do not guess).

# 2.3 BASELINE (record every value; section 4 compares against it)
kubectl exec -n home-automation deploy/voice-support -- sh -c 'echo dbg=$(cat /data/wake_debug/settings.json); echo recs=$(ls /data/wake_debug/recordings | wc -l); ls /data/models; test -e /data/settings.json && echo settings=present || echo settings=absent'
#   2026-12-16: dbg={"enabled": true}  recs=686  parakeet-tdt_ctc-110m-en-int8  settings=absent
#   Record recs as REC_BASE.
kubectl logs -n home-automation deploy/voice-support | grep -i "wake ratio ready ('okay nabu'"
#   expect "threshold 1.20" on 0.3.1 -> proves gate 4.3 discriminates (it must read 1.10 after).
kubectl logs -n home-automation deploy/voice-support --since=72h | grep -c -i 'okay nabu: accepted'
kubectl logs -n home-automation deploy/voice-support --since=72h | grep -c -i 'okay nabu: rejected'
#   Record as ACC_BASE / REJ_BASE (2026-12-16: 80 / 29 -> 73% accepted). Needed for the D+1 soak (4.6).
#   The pod log is LOST at the Recreate, so this baseline must be written down before step 3.

# 2.4 no one is mid-conversation (attended windows only; nightly 03:30 is quiet by construction)
kubectl logs -n home-automation deploy/voice-support --since=5m | grep -c -i -e accepted -e rejected
#   PASS: 0. Non-zero = a satellite is in use right now; wait 5 min and re-check.
```

No Alertmanager silence is needed: no PrometheusRule targets voice-support, and a ~1 min Recreate stays
under the chart's `KubeDeploymentReplicasMismatch`/`KubePodNotReady` `for:` durations.

## 3. Steps

3.1 Edit (BSD sed, dry-tested on a scratch copy 2026-12-16; counts printed `1` and `0`):

```bash
cd /Users/mu/code/cberg-home-nextgen
F=kubernetes/apps/home-automation/voice-support/app/helmrelease.yaml
sed -i '' 's|^\([[:space:]]*\)tag: 0\.3\.1$|\1tag: 0.4.0|' "$F"
grep -c 'tag: 0.4.0$' "$F"    # must print 1
grep -c '0\.3\.1' "$F"        # must print 0
git diff -- "$F"
```

Scratch-copy diff:

```
43c43
<               tag: 0.3.1
---
>               tag: 0.4.0
```

3.2 Commit only this path, confirm the subject is yours, push:

```bash
git commit --only kubernetes/apps/home-automation/voice-support/app/helmrelease.yaml \
  -m "feat(voice-support): update image 0.3.1 -> 0.4.0 (plan voice-support-0.4.0, PR #743)"
git log -1 --format=%s     # must be the subject above; amend before push if not (shared worktree)
git show --stat HEAD       # exactly 1 file, 1 insertion, 1 deletion
git push
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo "$MERGED_AT"
```

Renovate closes PR #743 on its next run once `main` carries the change. No manual `flux reconcile` (the
push webhook delivers it); if the HelmRelease has not moved after 10 min, that is a stop-and-report, not
a reason to force it.

## 4. Verification

4.1 Rollout landed on the NEW generation (not the old one; `rollout status` alone can green-light the old RS):

```bash
kubectl get helmrelease voice-support -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].message}{"\n"}'
#   PASS: "Helm upgrade succeeded ... voice-support.v5 ..." (v4 today). FAIL: v4 / failed / rollback text.
kubectl get pod -n home-automation -l app.kubernetes.io/name=voice-support -o 'custom-columns=N:.metadata.name,I:.spec.containers[0].image,R:.status.containerStatuses[0].ready,RC:.status.containerStatuses[0].restartCount,NODE:.spec.nodeName'
#   PASS: exactly one pod, image ...:0.4.0, ready true, RC 0. FAIL: ...:0.3.1, two pods, or a pod stuck
#   ContainerCreating with a Multi-Attach event (kubectl get events -n home-automation | grep -i attach).
```

CONTROL: metric kube_deployment_status_replicas_available - `{namespace="home-automation",deployment="voice-support"}` must read 1 (read live 2026-12-16: 1).
CONTROL: metric kube_pod_container_info - `{namespace="home-automation",pod=~"voice-support-.*"}` must show `image="ghcr.io/ohf-voice/app-voice-support-standalone:0.4.0"`; today it shows `:0.3.1`, so this gate fails if the bump did not land.
CONTROL: metric kube_pod_container_status_restarts_total - `{namespace="home-automation",container="app",pod=~"voice-support-.*"}` must stay 0 for 10 min after Ready.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'kube_deployment_status_replicas_available{namespace="home-automation",deployment="voice-support"}' 'kube_pod_container_info{namespace="home-automation",pod=~"voice-support-.*"}' 'kube_pod_container_status_restarts_total{namespace="home-automation",container="app",pod=~"voice-support-.*"}'; do
  curl -s --get localhost:19090/api/v1/query --data-urlencode "query=$q" | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"];print(len(r),[(x["metric"].get("image",""),x["value"][1]) for x in r])'
done
kill $PF 2>/dev/null
#   PASS: "1 [('', '1')]", "1 [('...:0.4.0', '1')]", "1 [('', '0')]".  An empty list (0 []) is a FAIL, not a pass.
```

4.2 Startup is clean on the new code (case-insensitive; these lines exist in upstream `__main__.py` at 0.4.0):

```bash
kubectl logs -n home-automation deploy/voice-support | grep -i -e 'voice support 0.4.0 listening' -e 'verifying:' -e 'second opinion and placement ready' -e 'page on'
#   PASS: 4 lines, "Verifying: okay_nabu, hey_jarvis, hey_mycroft".  FAIL: "Voice Support 0.3.1", "(nothing)", a missing line.
kubectl logs -n home-automation deploy/voice-support | grep -c -i -e traceback -e 'no writable temporary folder' -e 'cannot be checked' -e 'unknown sensitivity'
#   PASS: 0.  "No writable temporary folder" would mean wake words are let through UNCHECKED (PR #47 path).
```

4.3 CONTENTS ASSERTION: the verifier running is the 0.4.0 one, with its new Okay Nabu threshold - measured by
`kubectl logs -n home-automation deploy/voice-support | grep -i "wake ratio ready ('okay nabu'"`, compared to
baseline 2.3. PASS: `threshold 1.10` (ctc_wake.py 0.4.0 `threshold=1.1`). FAIL: `threshold 1.20` (still 0.3.1
logic) or no line (second opinion never loaded, so no veto/overturn - the app degrades to Kaldi alone).

4.4 CONTENTS ASSERTION: the household data on the unbacked-up volume survived the re-attach and the model
cache was reused - measured by:

```bash
kubectl exec -n home-automation deploy/voice-support -- sh -c 'echo dbg=$(cat /data/wake_debug/settings.json); echo recs=$(ls /data/wake_debug/recordings | wc -l); ls /data/models'
kubectl logs -n home-automation deploy/voice-support | grep -c -i 'downloading parakeet'
```

PASS: `dbg={"enabled": true}`, `recs` >= REC_BASE (the app caps at 500 recordings and may prune, so allow
at most a drop of a few entries, never to 0), the model dir listed, and `downloading parakeet` = 0. FAIL: recs=0
or dbg missing (wrong/empty volume mounted - STOP, do NOT revert yet, the data question comes first: check
`kubectl get pvc voice-support-data -n home-automation` and the Longhorn Volume before any further roll), or
a download line (the cache path/mount changed).

4.5 Service answers on the protocol port:

```bash
kubectl port-forward -n home-automation svc/voice-support 10900:10900 >/dev/null 2>&1 & PF=$!; sleep 2
curl -s -o /dev/null -w '%{http_code}\n' localhost:10900/health
curl -s localhost:10900/info | python3 -c 'import sys,json;d=json.load(sys.stdin);print(sorted(w["id"] for w in d.get("wake_words",[])))'
kill $PF 2>/dev/null
#   PASS: 200 and ['hey_jarvis', 'hey_mycroft', 'okay_nabu'].  FAIL: non-200, connection refused, or [].
#   If /info's shape differs (key name), fall back to 4.2's "Verifying:" line and note it in the record.
```

4.6 D+1 soak (behaviour change; not judgeable at 03:30 with no one speaking). The next sweep or the operator,
~24h after MERGED_AT:

```bash
kubectl logs -n home-automation deploy/voice-support --since=24h | grep -c -i 'okay nabu: accepted'
kubectl logs -n home-automation deploy/voice-support --since=24h | grep -c -i 'okay nabu: rejected'
kubectl logs -n home-automation deploy/voice-support --since=24h | grep -c -i 'command from'
```

CONTROL: metric ha_assist_pipeline_runs_total - `sum by (result) (increase(ha_assist_pipeline_runs_total[24h]))`
must keep a non-zero `ok` series (read 2026-12-16: ok 32, error 0); a fall to 0 ok with error rising means the
pipeline, not just the verifier, broke.

PASS: at least one `command from` line (0.4.0's new log suffix, so HA really reached the new code with a real
wake), and Okay Nabu acceptance >= ACC_BASE/(ACC_BASE+REJ_BASE) - 10 points (baseline 73%) when there are >= 20
checked wakes. FAIL (=> Rollback, or first ask the operator whether to try "Fewer misses" on the Settings page,
which is a page setting, not a git change): acceptance below that floor, a household report of missed wakes, or
`vetoed`-style refusals clustering on one satellite.

Record in the execution record: REC_BASE, recs after, threshold line, ACC/REJ before and D+1.

## 5. Rollback

Nothing forward-only happens (1.2, `rollback_class: git-revert`).

```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --ff-only
git revert --no-edit <sha of the 3.2 commit>
git log -1 --format=%s        # must be: Revert "feat(voice-support): update image 0.3.1 -> 0.4.0 ..."
git push
```

Confirm the cluster is back: 4.1 shows image `...:0.3.1`, one Ready pod, RC 0; 4.2 shows `Voice Support 0.3.1
listening`; 4.3 reads `threshold 1.20`; 4.4 `recs` unchanged and no model download. If someone changed the
sensitivity while 0.4.0 ran, `/data/settings.json` remains; 0.3.1 never reads it (harmless). Do NOT delete
anything under `/data` - it is unbacked-up household audio. If the HelmRelease itself is stuck (remediation
exhausted), report it; do not `helm rollback` by hand (the next reconcile would fight it).

## 6. Interference notes

- **Storage:** the only stateful element is the RWO, never-backed-up `voice-support-data`. Do not schedule with
  any plan that detaches/re-engines Longhorn volumes or reboots nodes (the conflicts_with list). A failed
  re-attach here is unrecoverable by design.
- **Same object:** app-template-5.4.0 bumps the chart line in this same file (its B-batch); run them in
  different windows so 4.1's "v5 = this image bump" gate stays unambiguous. Reciprocity is not declared on
  that plan (or on helm-drift-detection, longhorn-*, talos-linux-1.14.6, etcd-timeouts-5000-500); the
  reviewer/scheduler should add `voice-support-0.4.0` there.
- **Voice pipeline:** HA is NOT restarted (no voice-link gate). During the ~1 min Recreate HA lets wakes
  through unchecked; satellites keep working. phonon-tts / wyoming-stt plans can share a window in run order;
  run this one first or last so 4.6's D+1 numbers are attributable.
- **capability_change: true** routes this to an operator GO; the behaviour change (veto) is the reason, and
  the operator is the right judge of the D+1 soak.
- Related finding (not owned here): F-6cea3786 ("rejects all Show satellite wakes", 2026-12-04, 0.2.2 era)
  looks stale - the 0.3.1 log shows Show satellites accepted. 0.4.0's `confusable` overturn bears on it; the
  D+1 soak numbers are the evidence to close or update it.
