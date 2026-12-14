---
plan_id: makemkv-26.12.2
component: makemkv
pr: 683
kind: image
current: "v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24"
                                      # re-verified live 2026-12-12: Deployment image and Prometheus
                                      # kube_pod_container_info image_spec both read this pin; pod
                                      # makemkv-5869f6f76b-bh8rm on k8s-nuc14-02 (it moved off nuc14-01).
                                      # Running MakeMKV binary: "MakeMKV v2.0.0" (string in makemkvcon).
target: "v26.12.2@sha256:5ec506afd5a8268d6ed42e638e8e0e0020123c1864f819d4f1beb56bb9a5f659"
                                      # OCI image INDEX digest, read 2026-12-12 from registry-1.docker.io
                                      # (docker-content-digest on HEAD manifests/v26.12.2, index Accept
                                      # header; content-type application/vnd.oci.image.index.v1+json).
                                      # Identical to the pin in Renovate PR #683. House form: index digest.
update_type: minor
risk: low                             # Hold is a release-notes-gate false positive (see 1.1). Real notes:
                                      # v26.12.1 = baseimage 4.15.3 (web-UI fixes + distro updates),
                                      # v26.12.2 = MakeMKV 2.0.0 -> 2.1.0 (bug fixes only). Single-replica
                                      # Recreate Deployment, idle (AUTO_DISC_RIPPER=0, no optical drive),
                                      # config on a nightly-backed-up Longhorn volume, git-revert rollback.
est_duration_min: 20                  # pre-checks 5 + commit/push/propagate 5 + Recreate (pull ~1 GB,
                                      # init ~1 min) 5 + gates incl. 10-min soak overlap 5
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
  shared: [igpu-i915, media, monitoring]
                                      # igpu-i915: pod requests+limits gpu.intel.com/i915: 1; Recreate frees
                                      # the slot before the new pod schedules (node may change, there is no
                                      # nodeSelector). media: remount of //NAS/media/Transcode (subdir of the
                                      # shared export). monitoring: G1/G8 read kube-state-metrics series via
                                      # Prometheus (read-only).
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): frigate-reolink-go2rtc-flv
  - plex-1.43.6.11212                 # same i915 pool and namespace; its GPU probes and our Recreate must not
                                      # interleave. plex still lists the superseded makemkv-26.12.1 - see 6.
  - intel-fleet-0.37.3                # intel-gpu-plugin / NFD roll re-registers gpu.intel.com/i915; a GPU pod
                                      # (ours) created mid-roll stays Pending.
  - helm-drift-detection              # its P2 re-apply rolls the intel-gpu-plugin DaemonSet; new GPU pods
                                      # cannot schedule for ~1 min per node meanwhile.
  - flux-oci-chart-sources            # re-points Flux chart sources incl. NFD/intel; same GPU-label hazard,
                                      # and our delivery path is the Flux apply it perturbs.
  - flux-reconciler-impersonation     # our delivery path is the Flux apply it changes.
  - kube-prometheus-stack-94.7.1      # G1b/G8 read Prometheus (kube-state-metrics); the instrument must not
                                      # roll the same night (draft, exclusive, opened 2026-12-12).
  - talos-power-tuning-ab             # igpu-i915 + node power changes; exclusive, named so the i915 pool is
                                      # never perturbed under our Recreate.
  - talos-linux-1.14.6                # node reboots evict/reschedule every i915 pod incl. ours; exclusive.
exclusive: false
security_ref: null                    # no security driver; F-8a447108 is a version finding.
capability_change: false              # baseimage patch fixes (web UI decoder/resize/paint) + distro updates +
                                      # MakeMKV 2.1.0 bug fixes; no feature, route, permission or exposure change.
rollback_class: git-revert            # nothing forward-only: settings.conf is a flat key=value file; no schema,
                                      # no PVC change. Nightly Longhorn backup of makemkv-config is the backstop.
finding_refs: [F-8a447108]            # "makemkv: image jlesage/makemkv v26.11.2@... -> v26.12.2 (minor)", open.
post_apply_gates: []                  # does not restart Home Assistant; no node reboot.
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "nightly:2026-12-23"   # 2026-12-14 final scheduler: nightly, AUTO-NIGHT low-risk pre-approved; spread one plan per night (window-scheduler dry-run would have packed 3 into 12-15); never with plex/intel/kps
premises:
  - id: image-is-still-v26.11.2
    why: >-
      `current:` and every baseline here were captured against this exact pin. If the Deployment
      already moved (Step 0 or a manual merge of #683), this plan is stale and must be retired, not re-run.
    run: kubectl get deploy makemkv -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: jlesage/makemkv:v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24
  - id: repo-pin-is-still-v26.11.2
    why: "Step 3 substitutes this exact string; both pins (legacy values.image and the controller image) must still carry it."
    run: grep -c v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24 kubernetes/apps/media/makemkv/app/helmrelease.yaml
    expect_exact: "2"
  - id: hr-ready
    why: "A HelmRelease already failing would mask whether the bump itself reconciled."
    run: kubectl get helmrelease makemkv -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: auto-disc-ripper-off
    why: >-
      No optical drive exists for this workload (file conversion only; /dev/sr0 on a node is PiKVM
      virtual media). AUTO_DISC_RIPPER=0 keeps the ripper off it. Anything else means the premise of an
      idle, safe-to-restart pod is false and nothing here may run.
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
  - docs/sops/backup.md
generated: "2026-12-12"
---

# makemkv v26.11.2 -> v26.12.2 (baseimage 4.15.3 + MakeMKV 2.1.0)

Successor of the superseded `makemkv-26.12.1` (same PR #683, retargeted by Renovate to v26.12.2).
That draft failed round-2 review on three gates; each is rewritten here from a live measurement
(2026-12-12) instead of an assumption - see 4 for what each now prints on the old pod.

## 1. Summary & why held

Bump `jlesage/makemkv` from `v26.11.2` to `v26.12.2`, digest-pinned to the multi-arch index
`sha256:5ec506af...a5f659`. Two lines in one file (both image pins), identical to Renovate PR #683
(CI green: Flate Render Gate, Flux Local Diff helmrelease + kustomization, read 2026-12-12).

### 1.1 Why it was held - a release-notes-gate false positive

`auto-update.py --json` dry-run snapshot 2026-12-12: `#683 jlesage/makemkv v26.11.2 -> v26.12.2
[minor] verdict hold, gate breaking-unverified - release notes could not be read - an unverified bump
is never AUTO`. An earlier DSN-backed run gave the same gate (earned autonomy: 0 green / 0 revert(s)
in 90d), so the earned lane cannot lift it either. `coverage.py` routes it to the PLAN lane. The
cooldown (G5) is passed (tag published 2026-12-09T00:29Z). The notes ARE public, on
`jlesage/docker-makemkv` - `jlesage/makemkv` is the Docker Hub name and has no GitHub repo, so the
gate's image-to-repo lookup misses it on every bump (same gap as `makemkv-v26.09.2`, `-26.12.1`).
The hold carries no risk signal; it is the reason this needs a plan at all, and it will recur until
the mapping is fixed (repo correction, see 6).

### 1.2 Upstream evidence (both releases this bump crosses)

- `gh release view v26.12.1 -R jlesage/docker-makemkv` (2026-12-05): "Updated baseimage to version
  4.15.3: fixed web interface failing with an error when the browser reclaims an idle H.264 decoder;
  fixed web interface not painting the newest decoded full-screen frame; fixed web interface failing
  with an error when the browser window is resized; the underlying distro packages have been updated
  to get all security updates."
- `gh release view v26.12.2 -R jlesage/docker-makemkv` (2026-12-09), complete body: "Updated MakeMKV
  to version 2.1.0." The compare `v26.12.1...v26.12.2` changes only `ARG MAKEMKV_VERSION=2.0.0 ->
  2.1.0` in the Dockerfile and the changelog entry in `appdefs.yml`.
- makemkv.com/download/history.html, v2.1.0 (8.12.2026): "Misc improvements and bug fixes. Notable
  bug fixes: Version 2.0.0 could crash reading unprotected discs; libmmbd was processing BD+ discs
  incorrectly; Linux version could hang accessing certain optical drives." Nothing about settings
  format, profiles, registration/beta key, removed features or migration.

No env/volume/port change in either release. Our config touches none of the affected surfaces (no
disc reads at all; no `WEB_TERMINAL`, no `WEB_FILE_MANAGER`).

### 1.3 Wiring facts (verified live 2026-12-12)

- Image pinned TWICE in `helmrelease.yaml` (line 35 legacy `values.image`, line 167
  `controllers.main.containers.main.image`). The controller block is live; the other is dead under
  app-template 5.3.0 but read by the version tooling, so BOTH move in one substitution.
- `strategy: Recreate` (RWO Longhorn config volume), `AUTO_DISC_RIPPER=0`, privileged, i915 requested,
  no nodeSelector. Pod is on k8s-nuc14-02 today; the new one may land on any node with a free i915
  slot. **Do not pin or gate on /dev/sr0 or a node: there is no optical drive for this workload;
  /dev/sr0 on nuc14-03 is PiKVM virtual media.** Old-pod log: `54-check-optical-drive.sh: no usable
  optical drives found.` - that is the expected state.
- Storage: `/config` = PVC `makemkv-config` (longhorn-static, volume `makemkv-config`, ext4);
  `/media` and `/output` = PVC `makemkv-media` (class `cifs-makemkv-media`, Retain, subdir `/Transcode`).
- Exposure: Service `makemkv` :5800, HTTPRoute `makemkv` (envoy-internal, LAN only), Homepage-registered.
- Last Longhorn backups of `makemkv-config`: Completed 2026-12-10T23:04Z and 2026-12-11T23:06Z
  (CronJob `storage/daily-backup-all-volumes`).
- Out of scope: the app-template chart bump 5.3.0 -> 5.4.0 (finding F-1111d5a4) is a separate
  Renovate stream; do not combine it with this window step.

## 2. Pre-checks

All commands run in zsh on the Mac mini. GitHub API: the token is shared (5000/h) - run
`gh api rate_limit --jq .resources.core.remaining` first; under 50, skip 2.2's optional `gh` line.

```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --ff-only

# 2.1 premises (fail-closed; must be 7/7 PASS)
.venv/bin/python3 runbooks/plan-premises.py makemkv-26.12.2

# 2.2 target digest is still what the tag points at (guards a retagged/rebuilt image)
T=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:jlesage/makemkv:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $T" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" https://registry-1.docker.io/v2/jlesage/makemkv/manifests/v26.12.2 | grep -i docker-content-digest
#   PASS: sha256:5ec506afd5a8268d6ed42e638e8e0e0020123c1864f819d4f1beb56bb9a5f659
#   FAIL prints a different digest, or no line (401/429): STOP, retarget the plan, do not guess.
gh pr view 683 --json state,title --jq '.state+" "+.title'     # optional; expect OPEN ... v26.11.2 → v26.12.2

# 2.3 no GUI-initiated conversion in progress (premises cannot kubectl exec)
kubectl exec -n media deploy/makemkv -- sh -c 'echo rips=$(ps -o args | grep -E "[m]akemkvcon .*(mkv|backup) " | wc -l | tr -d " ") recent=$(find /output /media -maxdepth 3 -type f -mmin -15 2>/dev/null | wc -l | tr -d " ")'
#   PASS: rips=0 recent=0 (measured 2026-12-12 on the old pod: rips=0 recent=0).
#   Anything else = STOP (attended: ask the operator; unattended: do not push, report not-run).
#   The idle GUI process is "/opt/makemkv/bin/makemkvcon guiserver A0001+std" and must NOT match.
#   Detector self-test (must print 1, 1, 0, 0):
for s in "/opt/makemkv/bin/makemkvcon -r --decrypt backup dev:/dev/sr0 /output/X" "/opt/makemkv/bin/makemkvcon -r --cache=1 mkv file:/media/x all /output" "/opt/makemkv/bin/makemkvcon -r --cache=1 info disc:9999" "/opt/makemkv/bin/makemkvcon guiserver A0001+std"; do echo "$s" | grep -cE "[m]akemkvcon .*(mkv|backup) "; done

# 2.4 backstop backup is fresh
kubectl get backups.longhorn.io -n storage -l backup-volume=makemkv-config --sort-by=.metadata.creationTimestamp -o 'custom-columns=N:.metadata.name,S:.status.state,C:.metadata.creationTimestamp' | tail -2
#   PASS: newest row Completed, created within the last 26h. FAIL: older/Error -> STOP (no backstop).

# 2.5 BASELINE (record every line; section 4 compares). Never print the key itself.
P0=$(kubectl get pod -n media -l app.kubernetes.io/instance=makemkv -o jsonpath='{.items[0].metadata.name}'); echo "old pod: $P0"
kubectl exec -n media deploy/makemkv -- sh -c 'grep -aoE "MakeMKV v[0-9]+\.[0-9]+\.[0-9]+" /opt/makemkv/bin/makemkvcon | sort -u'
#   expect: MakeMKV v2.0.0   (proves G3a's version grep discriminates: it reads 2.0.0 now, must read 2.1.0 after)
kubectl exec -n media deploy/makemkv -- sh -c 'grep -E "^app_(DataDir|DestinationDir) " /config/settings.conf; echo keylen=$(sed -n "s/^app_Key = \"\(.*\)\"/\1/p" /config/settings.conf | wc -c | tr -d " ")'
#   expect (2026-12-12): app_DataDir = "/config/data" / app_DestinationDir = "/output" / keylen=69
kubectl logs -n media "$P0" | grep -c "\[ ERR \]"
#   expect 2 (pre-existing, benign: 15-check-gpu.sh "/dev/dri/renderD128|card0 does not have proper
#   permissions" while "a GPU node/render node has been found" are [ OK ]). Record as ERR_BASE.
```

## 3. Steps

```bash
cd /Users/mu/code/cberg-home-nextgen
F=kubernetes/apps/media/makemkv/app/helmrelease.yaml
sed -i '' 's|v26\.11\.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24|v26.12.2@sha256:5ec506afd5a8268d6ed42e638e8e0e0020123c1864f819d4f1beb56bb9a5f659|' "$F"
grep -c 'v26.12.2@sha256:5ec506afd5a8268d6ed42e638e8e0e0020123c1864f819d4f1beb56bb9a5f659' "$F"   # must print 2
grep -c 'v26.11.2' "$F"                                                                          # must print 0
git diff --stat -- "$F"                                                                          # 1 file, 2 insertions(+), 2 deletions(-)
```

Dry-tested with BSD sed on a macOS scratch copy (2026-12-12): counts printed `2` and `0`; diff:

```
35c35
<       tag: v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24
---
>       tag: v26.12.2@sha256:5ec506afd5a8268d6ed42e638e8e0e0020123c1864f819d4f1beb56bb9a5f659
167c167
<               tag: v26.11.2@sha256:7c25be39c11ef58af4bd19f9e5fddc351e03b35f0c6ea1aa8a60aaaadedd5a24
---
>               tag: v26.12.2@sha256:5ec506afd5a8268d6ed42e638e8e0e0020123c1864f819d4f1beb56bb9a5f659
```

This is byte-for-byte the change in PR #683; Renovate closes the PR on its next run once main carries it.

Re-run 2.3 (still idle), then commit ONLY this file (shared worktree):

```bash
printf '%s\n' 'feat(makemkv): image v26.11.2 -> v26.12.2 (MakeMKV 2.1.0, baseimage 4.15.3)' '' 'Digest-pinned to the multi-arch index sha256:5ec506af...a5f659. Both image pins move together.' 'Plan: makemkv-26.12.2. PR #683. Finding: F-8a447108' > "$TMPDIR/makemkv-msg.txt"
git commit --only "$F" -F "$TMPDIR/makemkv-msg.txt"
git log -1 --format=%s     # MUST be the makemkv subject; amend before push if not
git show --stat HEAD       # exactly one file: kubernetes/apps/media/makemkv/app/helmrelease.yaml
git push
MERGED_SHA=$(git rev-parse HEAD); echo "$MERGED_SHA"   # record for rollback
```

Wait for propagation (webhook -> source -> Kustomization -> HR); no manual `flux reconcile` unless
nothing moves within 10 minutes:

```bash
for i in $(seq 1 40); do
  IMG=$(kubectl get deploy -n media makemkv -o jsonpath='{.spec.template.spec.containers[0].image}')
  case "$IMG" in *v26.12.2@sha256:5ec506af*) echo "spec updated"; break;; esac; sleep 15
done
kubectl rollout status deploy/makemkv -n media --timeout=10m
```

FAIL of this step: the loop ends without `spec updated` (Flux did not apply - check
`flux get kustomizations makemkv -n media` / `flux get hr makemkv -n media`, do not push again), or
`rollout status` times out (new pod Pending/CrashLoop - go to 5).

## 4. Verification

`rollout status` can green-light the OLD generation; every gate below reads the NEW pod by name.

```bash
P=$(kubectl get pod -n media -l app.kubernetes.io/instance=makemkv -o jsonpath='{.items[0].metadata.name}'); echo "$P"   # must differ from $P0
```

CONTENTS ASSERTION: the running MakeMKV binary is 2.1.0 - measured by the version string inside
`/opt/makemkv/bin/makemkvcon` (G3a), compared to the 2.5 baseline `MakeMKV v2.0.0`.
CONTENTS ASSERTION: the app's settings survived the remount - `app_DataDir`/`app_DestinationDir`
and a non-empty `app_Key` in `/config/settings.conf` (G4), compared to the 2.5 baseline.

CONTROL: metric kube_pod_container_info - image_spec of the makemkv container must be the v26.12.2 pin (G1b).
CONTROL: metric kube_deployment_status_replicas_available - must read 1 for deployment makemkv after the soak (G8).
CONTROL: metric kube_pod_container_status_restarts_total - sum over makemkv-* pods must read 0 after the soak (G8).

(All three live in Prometheus via kube-state-metrics; queried 2026-12-12 on the old pod: info image_spec
= the v26.11.2 pin, replicas_available = 1, restarts = 0.)

**G1 - running digest is the target.**
`kubectl get pod -n media "$P" -o jsonpath='{.status.containerStatuses[0].imageID}{" "}{.status.containerStatuses[0].restartCount}{"\n"}'`
PASS: imageID ends `sha256:5ec506afd5a8268d6ed42e638e8e0e0020123c1864f819d4f1beb56bb9a5f659`, restartCount `0`.
FAIL looks like: imageID ends `7c25be39...` (old image still serving / spec never moved) or restartCount > 0.

**G1b - Prometheus sees the new image** (port-forward by PID, random port):
```bash
PORT=$((20000 + RANDOM % 9999)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $PORT:9090 >/dev/null 2>&1 & PROM_PF=$!; sleep 4
curl -s -G "http://127.0.0.1:$PORT/api/v1/query" --data-urlencode 'query=kube_pod_container_info{namespace="media",pod=~"makemkv-.*"}' | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(len(r),sorted({x['metric']['image_spec'] for x in r}))"
```
PASS: `1 ['jlesage/makemkv:v26.12.2@sha256:5ec506af...a5f659']` (a second v26.11.2 series may linger
for up to one scrape after the old pod went; re-run once after 60 s). FAIL: only the v26.11.2 spec, or
`0 []` (series missing: the gate reads nothing - treat as FAIL, not as pass). Keep `$PROM_PF` for G8.

**G2 - HelmRelease reconciled.**
`kubectl get helmrelease -n media makemkv -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.conditions[?(@.type=="Ready")].message}{"\n"}'`
PASS: `True Helm upgrade succeeded...`. FAIL: `False` / `Helm upgrade failed` / timeout message.

**G3 - init and services came up, judged by CONTENTS of the log (rewritten from the 26.12.1 draft).**
The old draft's "0 lines matching error|fatal|failed" can never PASS: the healthy old pod already prints
`[xvnc] Failed to initialize DRI3 extension` and two `15-check-gpu.sh [ ERR ]` lines (measured 2026-12-12).
These gates instead assert positive markers that the old pod prints and that a broken start cannot:

```bash
kubectl exec -n media "$P" -- sh -c 'grep -aoE "MakeMKV v[0-9]+\.[0-9]+\.[0-9]+" /opt/makemkv/bin/makemkvcon | sort -u'   # G3a
kubectl logs -n media "$P" | grep -cE "Application Version: +2\.1\.0 "                                                  # G3b
kubectl logs -n media "$P" | grep -cE "Docker Image Version: +26\.12\.2 "                                               # G3c
kubectl logs -n media "$P" | grep -E "^\[cont-init *\] .*: terminated" | grep -vc "terminated successfully"           # G3d
kubectl logs -n media "$P" | grep -c "all services started."                                                            # G3e
kubectl logs -n media "$P" | grep -c "\[ ERR \]"                                                                        # G3f
kubectl exec -n media "$P" -- sh -c 'ps -o args | grep -c "[m]akemkvcon guiserver"'                                    # G3g
```
PASS: G3a `MakeMKV v2.1.0`; G3b `1`; G3c `1`; G3d `0`; G3e `1`; G3f equals ERR_BASE (`2`); G3g `1`.
FAIL looks like: G3a `MakeMKV v2.0.0` (old binary); G3b/G3c `0` (wrong image or init aborted before
89-info.sh); G3d >= 1 (a cont-init script ended other than "successfully" - read that line); G3e `0`
(supervisor never finished starting services); G3f > ERR_BASE (a new init error, read it); G3g `0`
(MakeMKV GUI process not running behind a healthy nginx).
Pattern controls run 2026-12-12 (each printed `1`, proving the gates can fire):
`echo "[cont-init   ] 55-makemkv.sh: terminated with error 1." | grep -E "^\[cont-init *\] .*: terminated" | grep -vc "terminated successfully"`
and `echo "    │ Application Version:   2.1.0    │" | grep -cE "Application Version: +2\.1\.0 "`.
On the OLD pod G3a printed `MakeMKV v2.0.0` and G3b printed `0` for 2.1.0, so neither can pass on a stale pod.
Beta key: `55-makemkv.sh: registration key already up-to-date.` or `...new beta key...` are both fine; G4 checks the result.

**G4 - config volume intact.**
Re-run the 2.5 settings command against `$P`:
`kubectl exec -n media "$P" -- sh -c 'grep -E "^app_(DataDir|DestinationDir) " /config/settings.conf; echo keylen=$(sed -n "s/^app_Key = \"\(.*\)\"/\1/p" /config/settings.conf | wc -c | tr -d " ")'`
PASS: the two `app_` lines identical to baseline and `keylen` >= 60 (baseline 69; the beta key may rotate,
its length does not shrink to nothing). FAIL: a line missing/changed (settings reset - /config not the
Longhorn volume or file rewritten) or `keylen=1` / `keylen=0` (key emptied).

**G5 - GUI serves MakeMKV content, not just 200.**
```bash
PORT2=$((20000 + RANDOM % 9999)); kubectl port-forward -n media svc/makemkv $PORT2:5800 >/dev/null 2>&1 & GUI_PF=$!; sleep 4
curl -s -o "$TMPDIR/mmkv.html" -w '%{http_code}\n' "http://127.0.0.1:$PORT2/"; grep -io "<title>[^<]*</title>" "$TMPDIR/mmkv.html"
curl -s -o /dev/null -w '%{http_code}\n' "http://127.0.0.1:$PORT2/definitely-not-a-page-$$"
kill $GUI_PF; rm -f "$TMPDIR/mmkv.html"
```
PASS: `200`, `<title>MakeMKV</title>`, negative control `404`.
FAIL: `000`/`502` (not serving), title missing (error/blank page with 200), or negative control `200`
(nginx is answering everything with one page; then the title check proves nothing - FAIL and investigate).
Measured on the old pod 2026-12-12: `200` (18388 bytes), `<title>MakeMKV</title>`, negative `404`.

**G6 - no accidental exposure, ripper stays off (rewritten from the 26.12.1 draft).**
The old draft expected `WT=unset WFM=unset`, which can never PASS: the image ENV defines both as `0`
(measured on the old pod 2026-12-12: `WT=0 WFM=0 ADR=0`). Its `Starting disc rip` log grep matched a
string the image never prints, so it could not FAIL. Now:
```bash
kubectl exec -n media "$P" -- sh -c 'echo WT=${WEB_TERMINAL:-unset} WFM=${WEB_FILE_MANAGER:-unset} ADR=${AUTO_DISC_RIPPER:-unset}'
kubectl logs -n media "$P" | grep -c "service 'autodiscripper' is disabled."
kubectl logs -n media "$P" | grep -c "starting service 'autodiscripper"
```
PASS: `WT=0 WFM=0 ADR=0`, then `1`, then `0`.
FAIL: any value `1` (web terminal / file manager - a root shell on a privileged pod behind a LAN
route - or the ripper enabled), `unset` (env not injected: read the rendered Deployment), the
disabled-line `0`, or any `starting service 'autodiscripper...` line (the supervisor prints
`starting service '<name>'` for every enabled service, as it does for `app`, `nginx`, `xvnc`).
Old pod 2026-12-12: `1` and `0`.

**G7 - storage mounts are the right ones, and /output is writable on the share (rewritten).**
The 26.12.1 draft closed the `sh -c '...'` quote before `touch`, so the write test ran on the Mac,
not in the pod. Everything is inside ONE single-quoted `sh -c` now:
```bash
kubectl exec -n media "$P" -- sh -c 'grep -E " /(config|media|output) " /proc/mounts | cut -d" " -f2,3 | sort; f=/output/.plan-wtest-$$; touch "$f" && rm "$f" && echo OUT-RW'
```
PASS (old pod 2026-12-12 printed the three mount lines exactly):
```
/config ext4
/media cifs
/output cifs
OUT-RW
```
FAIL: `/output` missing or not `cifs` (output would land on node-local disk and vanish on restart),
`/config` not `ext4` (Longhorn block not mounted), or no `OUT-RW` (read-only / permission
denied on the share). The test file is a dotfile created and removed inside `/Transcode`; no other
file on the share is touched.

**G8 - soak.** Wait 10 minutes after G1, then (re-using `$PORT`/`$PROM_PF` from G1b):
```bash
for q in 'kube_deployment_status_replicas_available{namespace="media",deployment="makemkv"}' 'sum(kube_pod_container_status_restarts_total{namespace="media",pod=~"makemkv-.*"})'; do
  curl -s -G "http://127.0.0.1:$PORT/api/v1/query" --data-urlencode "query=$q" | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"
done
kill $PROM_PF
kubectl get pod -n media "$P" -o jsonpath='{.status.containerStatuses[0].restartCount}{"\n"}'
```
PASS: `1`, `0`, `0`. FAIL: `0` available, restarts >= 1, or `EMPTY` (no series - the instrument read
nothing; FAIL, do not read as healthy). Old pod 2026-12-12: `1`, `0`.

## 5. Rollback

Nothing forward-only: no schema, no PVC/PV change, settings.conf is a flat key=value file the app
rewrites on start. Trigger: any FAIL in G1-G8 that is not explained and fixed within the window.

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit "$MERGED_SHA"                 # restores v26.11.2@sha256:7c25be39... on both lines
git log -1 --format=%s                             # confirm the revert subject is yours; amend before push if not
git show --stat HEAD                               # exactly kubernetes/apps/media/makemkv/app/helmrelease.yaml
git push
```
Confirm the cluster is back: wait for the Deployment image to read the v26.11.2 pin (the 3. wait loop
with `*v26.11.2@sha256:7c25be39*`), then G1 with imageID ending `7c25be39...` and restartCount 0, G2 `True`,
G3a `MakeMKV v2.0.0`, G4 identical to baseline, G5 `200` + `<title>MakeMKV</title>`.
Renovate will re-open/refresh PR #683 afterwards; leave it unmerged and record the failure on F-8a447108.

If the revert is not enough (G4 shows the config volume damaged): restore volume `makemkv-config`
from the newest Completed backup listed in 2.4, per `docs/sops/backup.md` (restore section). The
volume must be detached first: commit `replicas: 0` for `controllers.main` in the same helmrelease
(GitOps, `git commit --only`), wait for the pod to terminate, restore, then revert that commit.
**Do NOT delete, recreate or patch PVC `makemkv-media` / its PV** (Severe-tier CIFS class
`cifs-makemkv-media`, subdir `/Transcode`): it is not involved in any failure this bump can cause.

## 6. Interference notes

- **iGPU (`igpu-i915`)**: one `gpu.intel.com/i915` slot; Recreate frees it before the new pod schedules.
  Must not share a window with another i915 restart or a GPU-plugin/NFD roll: `plex-1.43.6.11212`
  (vetted, nightly:2026-12-14), `intel-fleet-0.37.3`, `helm-drift-detection` (sat-attended:2026-12-19),
  `flux-oci-chart-sources` (sun-attended:2026-12-20), `frigate-reolink-go2rtc-flv` - all in
  `conflicts_with`. Exclusive plans (`longhorn-priority-class-critical` sun-attended:2026-12-27,
  `longhorn-1.13.0`, `talos-power-tuning-ab`) keep their slots to themselves by `exclusive: true`.
- **Reciprocity gap (repo correction for the scheduler)**: `plex-1.43.6.11212` still names the
  superseded `makemkv-26.12.1` in `conflicts_with` (and in its section 6 prose). It should name
  `makemkv-26.12.2`; this planner did not edit it (single-file brief).
- **Step 0 safe-update batch**: may touch other `media` apps (jellyfin, immich) the same night; the
  makemkv gates are pod-scoped by name, so attribute failures there separately. If Step 0 itself merges
  #683 (it will not while the notes gate fails closed), premise `image-is-still-v26.11.2` fails and the
  plan retires.
- **Gateway / Homepage**: HTTPRoute unchanged; GUI down ~2 min during Recreate; nothing depends on it.
- **Prometheus (`monitoring`)**: G1b/G8 read kube-state-metrics (series confirmed scraped 2026-12-12:
  info image_spec = v26.11.2 pin, replicas_available 1, restarts 0). `kube-prometheus-stack-94.7.1`
  (draft, exclusive, opened 2026-12-12) is in `conflicts_with`; it lists `plex-1.43.6.11212` but not
  this plan - reciprocity is one-sided, which the scheduler reads in either direction.
- **Exclusive node-level plans**: `talos-linux-1.14.6` (blocked) and `talos-power-tuning-ab` (draft)
  both perturb the i915 pool and are named in `conflicts_with` for explicitness.
- **etcd stall (EtcdLeaseRenewalErrorsHigh, 2026-12-12)**: this change is one Deployment roll; it adds
  no meaningful API load. If Flux propagation in 3 exceeds 10 minutes, suspect the control plane,
  not the image - do not push a second commit.
- **Window fit**: risk low, capability_change false, git-revert, no reboot, no HA restart - eligible
  for `nightly` after review. Any nightly that does not also carry plex/intel/helm-drift/flux-oci;
  the first free one after plex's 2026-12-14 is 2026-12-15.
- **Repo corrections to report**: the release-notes gate (auto-update.py / check-all-versions.py repo
  mapping) has no entry `jlesage/makemkv -> jlesage/docker-makemkv`, which is why every makemkv bump is
  held as "notes could not be read" and needs a plan; a mapping (or a docker-hub-to-GitHub hint for the
  `jlesage/*` family) would let these land at Step 0.
