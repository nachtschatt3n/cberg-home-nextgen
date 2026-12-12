---
plan_id: makemkv-26.12.1
component: makemkv
pr: 683
kind: image
current: "v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24"
                                      # re-verified live 2026-12-07: deployment image, pod imageID
                                      # docker.io/jlesage/makemkv@sha256:7c25be39..., pod on k8s-nuc14-01.
target: "v26.12.1@sha256:cd56cfac6d80776e51b55bb248cc283a195ac55f0e1fa94f84b917a654fd63cd"
                                      # OCI image INDEX digest, read 2026-12-07 from registry-1.docker.io
                                      # (docker-content-digest on GET manifests/v26.12.1, index Accept
                                      # header). House form: pin the index digest, same as current.
update_type: minor
risk: low                             # Hold was a G3 false positive (release notes unreachable for this
                                      # image, see 1.1). Real notes: baseimage 4.15.3 only. Single-replica
                                      # Recreate Deployment, idle (AUTO_DISC_RIPPER=0), config on a
                                      # nightly-backed-up Longhorn volume, git-revert rollback.
est_duration_min: 20                  # pre-checks 5 + commit/push/propagate 5 + Recreate (pull ~1 GB,
                                      # init ~1 min) 5 + gates 5
needs_reboot: false
touches:
  namespaces: [media]
  resources:
    - helmrelease/makemkv             # the edit (kubernetes/apps/media/makemkv/app/helmrelease.yaml)
    - deployment/makemkv              # Recreate: one pod replaced
    - service/makemkv                 # unchanged; endpoints move to the new pod
    - httproute/makemkv               # unchanged; GUI unavailable ~2 min during Recreate
    - pvc/makemkv-config              # longhorn-static RWO, volume makemkv-config; remounted
    - pvc/makemkv-media               # cifs-makemkv-media, subdir /Transcode, Retain; remounted only,
                                      # NO PVC/PV action of any kind in this plan
  shared: [igpu-i915, media]          # igpu-i915: pod requests+limits gpu.intel.com/i915: 1 and is
                                      # currently scheduled on k8s-nuc14-01 alongside jellyfin,
                                      # immich-machine-learning, plex (measured 2026-12-07). Recreate frees
                                      # our slot first; a simultaneous GPU-pod Recreate is the only squeeze.
                                      # media: remount of //NAS/media/Transcode (subdir of the shared export).
depends_on: []
conflicts_with:
  - plex-1.43.6.11212                 # same node (nuc14-01) i915 pool and same namespace; its GPU probes
                                      # and our Recreate must not interleave. Serialize.
  - helm-drift-detection              # its re-apply rolls the intel-gpu-plugin DaemonSet; new GPU pods
                                      # (ours is one) cannot schedule for ~1 min per node meanwhile.
  - flux-reconciler-impersonation     # exclusive plan already keeps its slot empty; named so the
                                      # dependency is explicit: our delivery path is the Flux apply it changes.
exclusive: false
security_ref: null                    # no security driver; F-8a447108 is a version finding.
capability_change: false              # baseimage patch fixes only (web UI decoder/resize/paint) plus distro
                                      # security updates; no feature, route, permission or exposure change.
rollback_class: git-revert            # nothing forward-only: settings.conf is a flat key=value file the app
                                      # rewrites on every start; nightly Longhorn backup is the backstop.
finding_refs: [F-8a447108]
status: superseded   # 2026-12-12 final scheduler: OBSOLETE (round-2 review needs-fix) - v26.12.2 (MakeMKV 2.1.0, PR #683) supersedes v26.12.1; nothing applied; re-plan as makemkv-26.12.2 fixing G3/G6/G7
window: null
premises:
  - id: image-is-still-v26.11.2
    why: >-
      `current:` and the baseline were captured against this exact pin. If the Deployment
      already moved, this plan is stale and must be retired, not re-run.
    run: kubectl get deploy makemkv -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: jlesage/makemkv:v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24
  - id: hr-ready
    why: "A HelmRelease already failing would mask whether the bump itself reconciled."
    run: kubectl get helmrelease makemkv -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: auto-disc-ripper-off
    why: >-
      No optical drive exists for this workload (file conversion only; /dev/sr0 on a node is PiKVM
      virtual media). AUTO_DISC_RIPPER=0 is what keeps the ripper off it. If it reads anything else
      the premise of an idle, safe-to-restart pod is false and nothing here may run.
    run: kubectl get deploy makemkv -n media -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="AUTO_DISC_RIPPER")].value}'
    expect_exact: "0"
  - id: media-class-still-retain
    why: "storage-safety.md: cifs-makemkv-media is Severe tier. No PVC action here, but if reclaim ever reads Delete the executor must STOP."
    run: kubectl get sc cifs-makemkv-media -o jsonpath='{.reclaimPolicy}'
    expect_exact: Retain
  - id: media-subdir-still-transcode
    why: "Structural storage-safety pre-flight: subdir must not be / or empty."
    run: kubectl get sc cifs-makemkv-media -o jsonpath='{.parameters.subdir}'
    expect_exact: /Transcode
  - id: config-volume-healthy
    why: "The rollback backstop is the nightly Longhorn backup of this volume; it must be attached and healthy."
    run: kubectl get volumes.longhorn.io makemkv-config -n storage -o jsonpath='{.status.state}/{.status.robustness}'
    expect_exact: attached/healthy
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-07"
---

# makemkv v26.11.2 -> v26.12.1 (baseimage 4.15.3)

## 1. Summary & why held

Bump `jlesage/makemkv` from `v26.11.2` to `v26.12.1`, digest-pinned to the multi-arch
index `sha256:cd56cfac...fd63cd`. Renovate PR #683 touches the same one file, two lines.

### 1.1 Why it was held - a false positive of the release-notes gate

The auto-updater held it at G3 ("release notes could not be verified"). The notes are
public on `jlesage/docker-makemkv` (not `jlesage/makemkv`, which is the Docker Hub name
and does not exist on GitHub - the same mapping gap hit `makemkv-v26.09.2`). The hold says
nothing about risk.

### 1.2 Upstream evidence

`gh release view v26.12.1 -R jlesage/docker-makemkv` (published 2026-12-05), complete body:
"Updated baseimage to version 4.15.3, which brings: fixed web interface failing with an
error when the browser reclaims an idle H.264 decoder; fixed web interface not painting
the newest decoded full-screen frame; fixed web interface failing with an error when the
browser window is resized; the underlying distro packages have been updated to get all
security updates."

No MakeMKV version change, no env/volume/port change, nothing breaking. Our config does
not touch the affected surface (we set no `WEB_TERMINAL`, no read-only FS, no clipboard
toggle). Upstream-evidence caveat: the baseimage 4.15.3 release notes were read only via
the makemkv release body, not the baseimage repo itself.

### 1.3 Wiring facts (verified 2026-12-07)

- Image is pinned TWICE in `helmrelease.yaml` (lines 35 legacy `values.image`, 167
  `controllers.main.containers.main.image`). The controller block is the live one; the
  other is dead under app-template but is read by the version tooling, so BOTH move with
  one substitution to avoid a phantom bump.
- `strategy: Recreate` (RWO Longhorn config volume), `AUTO_DISC_RIPPER=0`, privileged,
  i915 GPU requested. No nodeSelector since b73feaeff: pod currently runs on
  k8s-nuc14-01. **Do not pin or gate on /dev/sr0 or any node: there is no optical drive
  for this workload; /dev/sr0 on nuc14-03 is PiKVM virtual media.**
- Exposure: HTTPRoute `makemkv` (envoy-internal, LAN only), Homepage-registered.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --ff-only

# 2.1 premises (fail-closed; must be 6/6 PASS)
.venv/bin/python3 runbooks/plan-premises.py makemkv-26.12.1

# 2.2 target digest still what the tag points at (guards a retagged/rebuilt image)
T=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:jlesage/makemkv:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $T" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" https://registry-1.docker.io/v2/jlesage/makemkv/manifests/v26.12.1 | grep -i docker-content-digest
#   PASS: sha256:cd56cfac6d80776e51b55bb248cc283a195ac55f0e1fa94f84b917a654fd63cd
#   FAIL prints a different digest (or no line on 401): STOP, retarget the plan.

# 2.3 no GUI-initiated conversion in progress (premises cannot kubectl exec)
kubectl exec -n media deploy/makemkv -- sh -c 'echo rips=$(ps -o args | grep -E "[m]akemkvcon .*(mkv|backup) " | wc -l | tr -d " ") recent=$(find /output /media -maxdepth 3 -type f -mmin -15 2>/dev/null | wc -l | tr -d " ")'
#   PASS: rips=0 recent=0. Anything else = STOP (attended: ask the operator; unattended: do not push, report not-run).
#   Detector self-test (must print 1, 1, 0):
for s in "/opt/makemkv/bin/makemkvcon -r --decrypt backup dev:/dev/sr0 /output/X" "/opt/makemkv/bin/makemkvcon -r --cache=1 mkv dev:/dev/sr0 all /output" "/opt/makemkv/bin/makemkvcon -r --cache=1 info disc:9999"; do echo "$s" | grep -cE "[m]akemkvcon .*(mkv|backup) "; done

# 2.4 backstop backup is fresh (CronJob storage/daily-backup-all-volumes, 23:00 UTC)
kubectl get backups.longhorn.io -n storage -l backup-volume=makemkv-config --sort-by=.metadata.creationTimestamp -o custom-columns='N:.metadata.name,S:.status.state,C:.metadata.creationTimestamp' | tail -2
#   PASS: newest row Completed, created within the last 26h.

# 2.5 BASELINE for 4.x gates (never print the key)
kubectl exec -n media deploy/makemkv -- sh -c 'grep -E "^app_(DataDir|DestinationDir) " /config/settings.conf; echo keylen=$(sed -n "s/^app_Key = \"\(.*\)\"/\1/p" /config/settings.conf | wc -c | tr -d " ")'
#   record the output; G4 compares.
```

## 3. Steps

```bash
cd /Users/mu/code/cberg-home-nextgen
F=kubernetes/apps/media/makemkv/app/helmrelease.yaml
sed -i '' 's|v26\.11\.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24|v26.12.1@sha256:cd56cfac6d80776e51b55bb248cc283a195ac55f0e1fa94f84b917a654fd63cd|' "$F"
grep -c 'v26.12.1@sha256:cd56cfac6d80776e51b55bb248cc283a195ac55f0e1fa94f84b917a654fd63cd' "$F"   # must print 2
grep -c 'v26.11.2' "$F"                                                                          # must print 0
git diff --stat -- "$F"                                                                          # 1 file, 2 insertions(+), 2 deletions(-)
```

Dry-tested on a macOS scratch copy (2026-12-07); resulting diff:

```
35c35
<       tag: v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24
---
>       tag: v26.12.1@sha256:cd56cfac6d80776e51b55bb248cc283a195ac55f0e1fa94f84b917a654fd63cd
167c167
<               tag: v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24
---
>               tag: v26.12.1@sha256:cd56cfac6d80776e51b55bb248cc283a195ac55f0e1fa94f84b917a654fd63cd
```

Re-run 2.3, then commit ONLY this file (shared worktree):

```bash
printf '%s\n' 'feat(makemkv): image v26.11.2 -> v26.12.1 (baseimage 4.15.3)' '' 'Digest-pinned to the multi-arch index sha256:cd56cfac...fd63cd. Both image pins move together.' 'Plan: makemkv-26.12.1. PR #683. Finding: F-8a447108' > "$TMPDIR/makemkv-msg.txt"
git commit --only "$F" -F "$TMPDIR/makemkv-msg.txt"
git log -1 --format=%s     # MUST be the makemkv subject; amend before push if not
git show --stat HEAD       # exactly one file
git push
```

Wait for propagation (webhook -> source -> Kustomization -> HR); no manual `flux reconcile`
unless nothing moves within 10 minutes:

```bash
for i in $(seq 1 40); do
  IMG=$(kubectl get deploy -n media makemkv -o jsonpath='{.spec.template.spec.containers[0].image}')
  case "$IMG" in *v26.12.1@sha256:cd56cfac*) echo "spec updated"; break;; esac; sleep 15
done
kubectl rollout status deploy/makemkv -n media --timeout=10m
```

## 4. Verification

`rollout status` can green-light the OLD generation; every gate reads the NEW pod.

```bash
P=$(kubectl get pod -n media -l app.kubernetes.io/instance=makemkv -o jsonpath='{.items[0].metadata.name}'); echo $P
```

**G1 - running digest is the target.**
`kubectl get pod -n media $P -o jsonpath='{.status.containerStatuses[0].imageID}{" "}{.status.containerStatuses[0].restartCount}{"\n"}'`
PASS: imageID ends `sha256:cd56cfac6d80776e51b55bb248cc283a195ac55f0e1fa94f84b917a654fd63cd`, restartCount `0`.
FAIL looks like: imageID still ends `7c25be39...` (old pod serving / spec never moved) or restartCount > 0 (crash loop).

**G2 - HelmRelease reconciled.**
`kubectl get helmrelease -n media makemkv -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.conditions[?(@.type=="Ready")].message}{"\n"}'`
PASS: `True Helm upgrade succeeded...`. FAIL: `False` / `Helm upgrade failed` / timeout message.

**G3 - init completed without error markers (contents, not shape).**
`kubectl logs -n media $P | grep -ciE "error|fatal|failed"` then eyeball the matching lines.
PASS: 0, or only the known-benign `failed to update beta key` line IF the forum is unreachable
(then confirm app_Key length equals the 2.5 baseline `keylen`, G4). FAIL: any `fatal`, crash trace,
or `permission denied` on /config or /output. Pattern control (must print 1):
`echo "ERROR: Failed to start" | grep -ciE "error|fatal|failed"`.

**G4 - config volume intact.**
Re-run 2.5. PASS: DataDir/DestinationDir lines identical to baseline and `keylen` equals baseline
(the key may rotate; a length of 1 means it was emptied and is a FAIL).

**G5 - GUI serves MakeMKV content, not just 200.**
```bash
kubectl port-forward -n media svc/makemkv 15800:5800 >/dev/null 2>&1 &
PF=$!; sleep 3
curl -s -o /tmp/mmkv.html -w '%{http_code}\n' http://127.0.0.1:15800/; grep -ci "makemkv" /tmp/mmkv.html
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:15800/definitely-not-a-page-$$   # negative control
kill $PF; rm -f /tmp/mmkv.html
```
PASS: `200`, grep count >= 1. FAIL: `000`/`502` (not serving) or count 0 (blank/error page served with 200).
The negative control should NOT print 200 with identical size content; if it prints 200 the grep above proves
little - fall back to the log line check in G3.

**G6 - no accidental exposure, ripper stays off.**
`kubectl exec -n media deploy/makemkv -- sh -c 'echo WT=${WEB_TERMINAL:-unset} WFM=${WEB_FILE_MANAGER:-unset} ADR=${AUTO_DISC_RIPPER}'`
PASS: `WT=unset WFM=unset ADR=0`. FAIL: any `1` (a root shell/file manager behind a LAN route on a privileged pod).
Also `kubectl logs -n media $P | grep -ci "Starting disc rip"` must print `0`.

**G7 - storage mounts are the right ones.**
`kubectl exec -n media deploy/makemkv -- sh -c 'grep -E " /(config|media|output) " /proc/mounts | cut -d" " -f1,2,3'; touch /output/.wtest && rm /output/.wtest && echo OUT-RW'`
PASS: three mounts present (/config longhorn block, /media and /output on the CIFS share) and `OUT-RW`.
FAIL: /output on node-local disk (no cifs entry) or a read-only error.

**G8 - soak.** Wait 10 minutes; `kubectl get deploy makemkv -n media -o jsonpath='{.status.availableReplicas} '` and pod restartCount.
PASS: `1`, restarts `0`.

## 5. Rollback

Nothing forward-only: no schema, no PVC/PV change. The config file is flat key=value.

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit <sha-of-the-bump-commit>     # restores v26.11.2@sha256:7c25be39... on both lines
git log -1 --format=%s                            # confirm the revert subject is yours
git push
```
Confirm: wait for Flux; G1 with imageID ending `7c25be39...`, restartCount 0; G2 `True`; G5 GUI 200 with MakeMKV content.
If a revert is not enough (config volume damaged): restore `makemkv-config` from the newest Completed Longhorn
backup found in 2.4 per `docs/sops/backup.md` (volume must be detached: scale deployment to 0 via a GitOps
`replicas: 0` commit first). Do NOT delete or recreate `makemkv-media` (Severe-tier CIFS class).

## 6. Interference notes

- **iGPU / media namespace:** pod holds one `gpu.intel.com/i915` slot on nuc14-01; Recreate frees it before the
  new pod schedules. Do not run in the same window as `plex-1.43.6.11212` (conflicts_with) or any
  intel-gpu-plugin bump / helm-drift re-apply.
- **Step 0 safe-update batch:** the window agent's auto-update batch may also touch jellyfin/immich in `media`;
  failures there should be attributed separately, the makemkv gates are pod-scoped.
- **Gateway / Homepage:** HTTPRoute unchanged; GUI is down ~2 min during Recreate; nothing else depends on it.
- **Prometheus:** no gate reads Prometheus, so a same-night kube-prometheus-stack bump does not interfere.
- **Repo corrections to report:** `runbooks/check-all-versions.py` has no image-to-repo map entry for
  `jlesage/makemkv` (-> `jlesage/docker-makemkv`), which is why this component is held at G3 on every bump.
