---
plan_id: intel-fleet-0.37.3
component: intel-device-plugins
pr: 652                               # Group of three open Renovate PRs (all MERGEABLE/CLEAN, Flate Render Gate SUCCESS,
                                      # checked 2026-12-04): #650 gpu, #651 npu, #652 operator — each a one-line
                                      # `version: 0.37.1` -> `0.37.3` in its helmrelease.yaml. `pr:` names the operator PR
                                      # (the risky one, merged LAST in §3.4); #650/#651 merge first in §3.2.
kind: chart
current: "0.37.1"                     # operator / gpu / npu HelmReleases, git + live (helm-controller Ready, 2026-12-04)
target: "0.37.3"                      # intel-device-plugins-{operator,gpu,npu} on https://intel.github.io/helm-charts
                                      # (index.yaml 2026-12-04: 0.37.3 created 2026-12-02T06:21Z, appVersion 0.37.3)
update_type: patch
risk: medium                          # 0.37.3 carries the upstream fix for the defect that zeroed i915 allocatable here
                                      # on 2026-12-01 (0.37.2), and this plan orders the merges so the known-broken
                                      # intermediate state never exists. Medium, not low: shared GPU surface for 7
                                      # consumers, last attempt caused a cluster-wide GPU scheduling outage, and the fix
                                      # is 3 days old with no field reports either way.
est_duration_min: 45                  # 8 pre-checks + 7 phase A merge/reconcile + 5 gate A + 7 phase B + 10 gate B/probe + 8 buffer
needs_reboot: false
touches:
  namespaces: [kube-system]
  resources:
    - helmrelease/intel-device-plugin-gpu               # chart 0.37.1 -> 0.37.3 (PR #650, phase A); renders ONLY the CR spec.image change
    - helmrelease/intel-device-plugin-npu               # chart 0.37.1 -> 0.37.3 (PR #651, phase A); renders ONLY the CR spec.image change
    - helmrelease/intel-device-plugin-operator          # chart 0.37.1 -> 0.37.3 (PR #652, phase B); renders ONLY the operator image change
    - gpudeviceplugin/intel-gpu-plugin                  # cluster-scoped CR; spec.image 0.37.1 -> 0.37.3 (Helm-owned)
    - npudeviceplugin/intel-npu-plugin                  # cluster-scoped CR; spec.image 0.37.1 -> 0.37.3 (Helm-owned)
    - deployment/inteldeviceplugins-controller-manager  # operator image 0.37.1 -> 0.37.3
    - daemonset/intel-gpu-plugin-intel-gpu-plugin       # OPERATOR-owned. Rolls TWICE: phase A image only; phase B the 0.37.3
                                                        #   operator migrates volumes (/dev/dri,/sys/class/drm -> /dev at /host/dev)
                                                        #   and adds -prefix=/host. Hand delete ONLY as §3.5 contingency.
    - daemonset/intel-npu-plugin-intel-npu-plugin       # OPERATOR-owned; image roll only (phase A)
  shared:
    - igpu-i915                       # gpu.intel.com/i915 extended resource on all 3 nodes; every i915 consumer's
                                      #   (re)scheduling depends on it
    - npu                             # npu.intel.com/accel (frigate)
    - monitoring                      # §4.3 reads kube-state-metrics through Prometheus
depends_on: []
conflicts_with:
  - flux-oci-chart-sources            # Stage 3 (sun-attended:2026-12-13) rewrites the SAME three helmrelease.yaml files
                                      #   (HelmRepository -> OCIRepository+chartRef) and reads the live VER. Either order
                                      #   works across windows, never the same window; after Stage 3 this plan's edits no
                                      #   longer apply (premise `gpu-hr-source-is-helmrepo-intel` fails closed -> re-plan).
  - helm-drift-detection              # its P2 re-applies GpuDevicePlugin/intel-gpu-plugin -> DaemonSet roll; two actors
                                      #   rewriting the same operator-owned DS in one window confound both gates.
  - frigate-reolink-go2rtc-flv        # rolls frigate (i915 + npu claimant) into our plugin rolls.
  - plex-1.43.6.11212                 # i915 consumer; it already lists intel-fleet-0.37.2 — reciprocal moves here.
  - talos-power-tuning-ab             # iGPU A/B measurement on nuc14-01/03; a plugin roll mid-variant voids it
  - talos-linux-1.14.6                # node roll; every GPU pod re-schedules -> needs i915 allocatable intact
  - kube-prometheus-stack-93.3.0      # §4.3 CONTROL reads Prometheus/kube-state-metrics (authoring rule 4)
exclusive: false
security_ref: null
capability_change: true               # Phase B: the operator's 0.37.3 DaemonSet template mounts the host's WHOLE /dev
                                      # (read-only, recursiveReadOnly IfPossible) at /host/dev instead of /dev/dri +
                                      # /sys/class/drm. A broader host mount on a kube-system pod is a permission change.
                                      # GPU apps' user-visible behaviour is unchanged (checked: no `*.mei-*` under
                                      # card0/device on nuc14-01, so no extra /dev/mei* is injected into consumers).
rollback_class: git-revert            # git revert of the merge commits; phase-B rollback additionally needs the operator-
                                      # owned DaemonSet deleted (§5.2). No data, no migration.
finding_refs: [F-27684f45, F-6d347377, F-e1714743]   # operator / gpu / npu version findings (sweep; titles still read
                                      # 0.37.2, last_seen 2026-12-02 — same fingerprints, carried over from the superseded
                                      # intel-fleet-0.37.2 per plans/README "superseding").
review: null
status: draft
window: null
premises:
  - id: operator-chart-is-0.37.1
    why: "current: claims the operator HR pins 0.37.1. 0.37.3 means #652 was merged outside this plan (Step 0 or by hand): stop and run §4 as a health check instead. Empty means flux-oci Stage 3 moved it to chartRef: re-plan."
    run: kubectl get helmrelease intel-device-plugin-operator -n kube-system -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.37.1"
  - id: gpu-chart-is-0.37.1
    why: "Same for the gpu chart (sets GpuDevicePlugin spec.image). Phase A depends on it moving BEFORE the operator."
    run: kubectl get helmrelease intel-device-plugin-gpu -n kube-system -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.37.1"
  - id: npu-chart-is-0.37.1
    why: "Same for the npu chart."
    run: kubectl get helmrelease intel-device-plugin-npu -n kube-system -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.37.1"
  - id: gpu-hr-source-is-helmrepo-intel
    why: "The steps edit `spec.chart.spec.version`. After flux-oci-chart-sources Stage 3 the HRs use chartRef + OCIRepository and this field is gone, so the PRs/sed no longer describe the change."
    run: kubectl get helmrelease intel-device-plugin-gpu -n kube-system -o jsonpath='{.spec.chart.spec.sourceRef.kind}/{.spec.chart.spec.sourceRef.name}'
    expect_exact: "HelmRepository/intel"
  - id: operator-image-is-0.37.1
    why: "Phase A relies on the 0.37.1 operator NOT adding -prefix=/host while the plugin image moves to 0.37.3."
    run: kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}'
    expect_exact: "intel/intel-deviceplugin-operator:0.37.1"
  - id: i915-allocatable-baseline
    why: "Pre-state must be healthy: allocatable (NOT capacity) 5 on each of the 3 nodes (sharedDevNum 5). Measured 2026-12-04: 5 5 5. Anything else = plugin already broken; fix that first."
    run: kubectl get nodes -o jsonpath='{.items[*].status.allocatable.gpu\.intel\.com/i915}'
    expect_exact: "5 5 5"
  - id: npu-allocatable-baseline
    why: "npu.intel.com/accel allocatable 1 per node (measured 2026-12-04)."
    run: kubectl get nodes -o jsonpath='{.items[*].status.allocatable.npu\.intel\.com/accel}'
    expect_exact: "1 1 1"
  - id: gpu-ds-has-old-layout
    why: "The DS carries the 0.37.1 mount layout. Phase A is only safe on this layout (0.37.3 plugin without -prefix scans /dev/dri). If it shows /dev, it was recreated under a newer operator: re-read §1.3."
    run: kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}'
    expect_exact: "/dev/dri /sys/class/drm /var/lib/kubelet/device-plugins /var/run/cdi"
  - id: gpu-ds-args-no-prefix
    why: "0.37.1 operator renders no -prefix. A -prefix here means a newer operator touched the DS (or a hand edit): stop."
    run: kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.containers[0].args}'
    expect_exact: '["-v","2","-enable-monitoring","-shared-dev-num","5","-allocation-policy","none","-bypath","single"]'
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/auto-update.md
generated: "2026-12-04"
---

# intel-fleet-0.37.3 — Intel device plugins operator / gpu / npu 0.37.1 -> 0.37.3

## 1. Summary & why held

### 1.1 Supersedes `intel-fleet-0.37.2`

This plan SUPERSEDES `runbooks/maintenance/plans/intel-fleet-0.37.2.md`. That plan applied 0.37.2 WITH a hand
`kubectl delete ds` workaround because the fixed release had images but no charts. The 0.37.3 charts are now
published (index.yaml 2026-12-04: `intel-device-plugins-{operator,gpu,npu}` 0.37.3, created 2026-12-02T06:21Z),
which turns the job into a different one: no mandatory DaemonSet delete, and a merge ORDER that avoids the broken
intermediate state. Per plans/README "superseding", its `finding_refs` and its `conflicts_with` set are carried
over here. **Orchestrator action (not done by this planner, which writes one file only):** set
`status: superseded` on `intel-fleet-0.37.2` and point `plex-1.43.6.11212`'s `conflicts_with` at this plan_id.
0.37.2 must never be installed: it is the broken release.

### 1.2 What changes

Three Helm charts in `kube-system`, all 0.37.1 -> 0.37.3. Rendered with our values (`helm template`, both
versions, `--include-crds`, 2026-12-04), each chart's ONLY diff is one image tag:

| chart | rendered diff (0.37.1 -> 0.37.3) |
|---|---|
| intel-device-plugins-operator | `intel/intel-deviceplugin-operator:0.37.1` -> `:0.37.3` (CRDs identical; metrics Service still `targetPort: https`, so our post-render patch stays valid) |
| intel-device-plugins-gpu | GpuDevicePlugin `spec.image: intel/intel-gpu-plugin:0.37.1` -> `:0.37.3` |
| intel-device-plugins-npu | NpuDevicePlugin `spec.image: intel/intel-npu-plugin:0.37.1` -> `:0.37.3` |

Images exist on Docker Hub (2026-12-04): operator `sha256:101d61aa…`, gpu `sha256:020e26fc…`, npu `sha256:47bbafc5…`,
all pushed 2026-12-01 ~14:45Z.

Upstream evidence (primary sources, `gh` against intel/intel-device-plugins-for-kubernetes):
- **v0.37.3 release notes** (published 2026-12-01 13:59Z): "This is a patch release 0.37.3 containing one bug fix
  for the device plugin operator. ## Operator * Fix GPU plugin's upgrade path #2416".
- **Compare v0.37.2...v0.37.3**: 4 commits; the only code change is `2136d8e01` "operator: fix gpu plugin's upgrade
  path" in `pkg/controllers/gpu/controller.go` (+82/-11, +108 test lines). Everything else is version-tag bumps.
  It adds `processVolumes()` to `UpdateDaemonSet`: it compares the live DS's volumes (name + hostPath) and the plugin
  container's volumeMounts (name, mountPath, readOnly) to the operator's embedded template and, on mismatch,
  replaces both. Code comment: "This is needed when the operator is upgraded and the template's mounts have changed,
  e.g. 0.37.1 -> 0.37.2 moved host's /dev/dri to /host/dev." It also fixes the init-container volume name
  (`nfd-features` -> `nfd-sources`; irrelevant here, our CR has no `initImage`).
- **v0.37.1 -> v0.37.2** (carried into 0.37.3): the DaemonSet template mounts host `/dev` at `/host/dev`
  (read-only, `recursiveReadOnly: IfPossible`, hostPath type `Directory`), drops `/dev/dri` and `/sys/class/drm`,
  and `getPodArgs` always appends `-prefix=/host` (v0.37.3 controller.go:335). The plugin scans
  `<prefix>/dev/dri`, reads sysfs UN-prefixed (`newDevicePlugin(sysFsRoot, opts.prefix+devFsRoot, …)`,
  gpu_plugin.go:902) and strips the prefix from host paths it hands the kubelet (`convertToHostPath`). Cluster is
  v1.36.0, so `recursiveReadOnly` is supported. Other 0.37.2 fixes: CDI spec recreation, webhook accepts tag@digest,
  xpumd versioned API, levelzero leak, "Only create valid symlinks in by-path directory".
- **Issue #2416** (CLOSED): maintainer: "the controller's upgrade path didn't take into account the new mounts and
  the args change … We'll create a patch release to fix the controller." Last comment (maintainer, after a user
  noted missing charts): "The charts are released now." No issue filed since 0.37.3 reporting a regression
  (issue list checked 2026-12-04).

### 1.3 Why it was held, and the one remaining trap

Held by G3: release notes could not be verified at hold time. They now can (above): a single upstream fix for the
exact defect that bit us. The hold was therefore partly a false positive for 0.37.3 itself, BUT a naive merge
still has a transient trap, derived from the code:

- The gpu/npu HRs `dependsOn` the operator HR, so Renovate's "all three at once" lands the **operator first**. The
  0.37.3 operator then reconciles a CR still at `intel-gpu-plugin:0.37.1`: it migrates the mounts to `/host/dev`
  and adds `-prefix=/host`, and the 0.37.1 plugin applies `-prefix` to BOTH devfs and sysfs
  (`newDevicePlugin(prefix+sysFsRoot, prefix+devFsRoot, …)`, v0.37.1 gpu_plugin.go:871) -> `/host/sys/class/drm`
  does not exist -> `Can't read sysfs folder` -> 0 devices on each node it rolls, until the gpu HR follows.
- **This plan reverses the order.** Phase A moves the plugin images first under the 0.37.1 operator. The 0.37.1
  operator syncs image only, keeps the old mounts and adds no `-prefix`; the 0.37.3 plugin with an empty prefix
  scans `/dev/dri` + `/sys/class/drm` exactly like 0.37.1 did (`convertToHostPath` with prefix "" is identity). The
  0.37.1 webhook accepts the newer image (`validatePluginImage` checks `AtLeast(ImageMinVersion)`, which is
  `0.37.1` in both versions). Phase A is gated on its own (§4 gate A). Phase B then moves only the operator, whose
  `processVolumes` migrates the DS layout in ONE roll with the image already at 0.37.3.
- If `processVolumes` does not fire (fix doesn't work here), §3.5 applies the upstream-confirmed workaround from
  the 0.37.2 incident (delete the DS; the operator recreates it from its current template).

### 1.4 Repo corrections (report, not applied by this plan)

- `runbooks/auto-update-policy.yaml` has NO intel deny rule (grep 2026-12-04; sweep finding F-1ca1407c says the
  same for 0.37.2). With notes now resolvable, G3 may stop holding these PRs and Step 0 could merge all three
  together, i.e. operator-first (§1.3 trap, transient, self-healing once the gpu HR follows). Recommend the deny
  rule drafted in intel-fleet-0.37.2 §1.4 (lane: plan) until one bump lands green without manual help.
- Memory `project_intel_device_plugin_operator_stale_ds` describes the 0.37.2 operator as rewriting the DS to
  direct mounts with no `-prefix`; the code says the reverse (adds `-prefix`, keeps old mounts). Already noted in
  intel-fleet-0.37.2 §1.2; still uncorrected.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Abort on any FAIL.

2.0 Premises:
```bash
.venv/bin/python3 runbooks/plan-premises.py intel-fleet-0.37.3 --require-premises
```
PASS = every premise PASS, no `REFUSED`.

2.1 The three PRs still carry exactly the planned change (network; not premise-able):
```bash
for p in 650 651 652; do
  gh pr view $p --json number,state,mergeable,mergeStateStatus,files --jq '"\(.number) \(.state) \(.mergeable) \(.mergeStateStatus) \([.files[].path]|join(","))"'
  gh pr diff $p | grep '^[-+] '
done
```
PASS (as of 2026-12-04) = each `OPEN MERGEABLE CLEAN`, one file each (`gpu/`, `vpu/`, `app/` helmrelease.yaml),
diff exactly `-      version: 0.37.1` / `+      version: 0.37.3`. If Renovate has retargeted a PR (e.g. 0.37.4)
or a PR is closed: do NOT merge it; use the §3.2/§3.4 fallback sed (pins exactly 0.37.3) and close the PRs after.
If a PR shows a version other than 0.37.3, re-read upstream notes for that version first (re-plan).

2.2 Chart + images published:
```bash
curl -sL https://intel.github.io/helm-charts/index.yaml -o /tmp/intel-index.yaml
python3 -c "
import yaml
d=yaml.safe_load(open('/tmp/intel-index.yaml'))
for n in ['intel-device-plugins-operator','intel-device-plugins-gpu','intel-device-plugins-npu']:
    print(n, sorted({e['version'] for e in d['entries'][n]})[-3:])
"
for i in intel-deviceplugin-operator intel-gpu-plugin intel-npu-plugin; do curl -s https://hub.docker.com/v2/repositories/intel/$i/tags/0.37.3 | python3 -c "import sys,json;d=json.load(sys.stdin);print('$i',d.get('name'),d.get('digest'))"; done
```
PASS = each chart list contains `0.37.3`; each image prints `0.37.3 sha256:…` (not `None`).

2.3 Flux healthy:
```bash
flux get helmreleases -n kube-system | grep -i intel
flux get kustomizations -n kube-system | grep -i intel
```
PASS = 3 HRs `True` at `0.37.1`, 3 Kustomizations `True`. Any `False`/`Unknown` = abort.

2.4 Plugin registration baseline per node (§4 compares against this):
```bash
for p in $(kubectl get pod -n kube-system -l app=intel-gpu-plugin -o name); do
  echo "== $p $(kubectl get $p -n kube-system -o jsonpath='{.spec.nodeName} {.spec.containers[0].image}')"
  kubectl logs -n kube-system $p | grep -i -e "resources found" -e "registered"
done
```
PASS (measured 2026-12-04) = per pod: `GPU scan update: 0->5 'i915' resources found`, `0->1 'monitoring'
resources found`, `Device plugin for i915 registered`, `Device plugin for monitoring registered`.

2.5 GPU consumers + restart counts (nothing Pending; save the output to compare in §4.6):
```bash
kubectl get pods -A -o json | python3 -c "
import sys,json
for p in json.load(sys.stdin)['items']:
  for c in p['spec']['containers']:
    l=(c.get('resources') or {}).get('limits') or {}
    if any('intel.com' in k for k in l):
      rc=sum(s.get('restartCount',0) for s in p['status'].get('containerStatuses',[]))
      print(p['metadata']['namespace'],p['metadata']['name'],p['spec'].get('nodeName'),p['status']['phase'],'restarts=%d'%rc)
" | tee /tmp/intel-consumers-before.txt
```
Expected 2026-12-04: frigate (nuc14-02, i915+npu); immich-machine-learning, jellyfin, makemkv, plex-plex-media-server-0
(nuc14-01, 4 of 5 shares); immich-server, memory-machine-app (nuc14-03); all Running; memory-machine-sort Job pods
Succeeded. Any `Pending` = abort.

2.6 Timing: `media/memory-machine-sort` CronJob (requests i915) runs `30 2 * * *` Europe/Berlin;
`kube-system/descheduler` runs `0 4 * * *` (UTC). Not a nightly plan (capability_change), so the clash is only
relevant if run off-schedule. Step 0 auto-updates of any i915 consumer (jellyfin, plex, immich, frigate, makemkv,
memory-machine) must have fully settled before §3.2.

## 3. Steps

Executed by cberg-agent on behalf of the maintenance-window-agent. Two phases, each its own merge + gate. The ONLY
possible direct cluster mutation is the §3.5 contingency delete of an operator-owned DaemonSet (not Flux/Helm-
managed: ownerRef GpuDevicePlugin), the upstream-confirmed workaround; it runs only if gate B fails its migration
check.

3.1 Sync:
```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase
```

3.2 PHASE A — plugin images first (gpu + npu), operator stays 0.37.1:
```bash
gh pr merge 650 --squash --delete-branch
gh pr merge 651 --squash --delete-branch
git pull --rebase
git log -2 --format='%h %s'      # the two "update intel-device-plugins-{gpu,npu} ( 0.37.1 → 0.37.3 )" subjects
```
Record the two SHAs as `$SHA_GPU`, `$SHA_NPU`. **Do not touch #652 yet.**
Fallback if §2.1 failed (dry-tested 2026-12-04 on scratch copies with BSD sed; each file gives exactly
`<       version: 0.37.1` / `>       version: 0.37.3` at line 12, nothing else):
```bash
sed -i '' 's/^      version: 0\.37\.1$/      version: 0.37.3/' \
  kubernetes/apps/kube-system/intel-device-plugin/gpu/helmrelease.yaml \
  kubernetes/apps/kube-system/intel-device-plugin/vpu/helmrelease.yaml
printf 'fix(intel-device-plugins): gpu+npu 0.37.1 -> 0.37.3 (phase A, plan intel-fleet-0.37.3)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/intel-a-msg.txt
git commit --only kubernetes/apps/kube-system/intel-device-plugin/gpu/helmrelease.yaml \
  kubernetes/apps/kube-system/intel-device-plugin/vpu/helmrelease.yaml -F /tmp/intel-a-msg.txt
git log -1 --format=%s ; git show --stat HEAD     # subject is ours, exactly 2 files
git push
```

3.3 Wait for phase A to be live, then run **gate A (§4.1-§4.2 with the phase-A expectations)**:
```bash
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=condition=Ready --timeout=10m
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=condition=Ready --timeout=10m
flux get hr -n kube-system | grep intel        # gpu + npu: "...@0.37.3"; operator: "@0.37.1"
kubectl get gpudeviceplugin intel-gpu-plugin -o jsonpath='{.spec.image}{"\n"}'          # intel/intel-gpu-plugin:0.37.3
kubectl get npudeviceplugin intel-npu-plugin -o jsonpath='{.spec.image}{"\n"}'          # intel/intel-npu-plugin:0.37.3
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
kubectl rollout status ds/intel-npu-plugin-intel-npu-plugin -n kube-system --timeout=5m
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}{.spec.template.spec.volumes[*].hostPath.path}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
```
Phase-A PASS = HR status message names chart `@0.37.3` (Ready on the old revision is not proof), DS image
`intel/intel-gpu-plugin:0.37.3`, volumes STILL `/dev/dri /sys/class/drm /var/lib/kubelet/device-plugins /var/run/cdi`,
args STILL without `-prefix`, then §4.1 (5 5 5 / 1 1 1) and §4.2 (`0->5 'i915' resources found` on 3 pods at 0.37.3).
Allocatable may dip per node for ~30 s during the roll (maxUnavailable 1); poll §4.1 for up to 5 min before
calling it.
Gate A FAIL -> §5.1 (revert phase A only; no DS delete needed, the layout never changed). Do NOT proceed to B.

3.4 PHASE B — operator:
```bash
gh pr merge 652 --squash --delete-branch
git pull --rebase
git log -1 --format='%h %s'      # "update intel-device-plugins-operator ( 0.37.1 → 0.37.3 )"
```
Record `$SHA_OP`. Fallback (same dry-tested sed, file `app/helmrelease.yaml`, commit with `--only`, verify
subject + `git show --stat HEAD` = 1 file, push).
```bash
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=condition=Ready --timeout=10m
flux get hr -n kube-system | grep intel-device-plugin-operator      # "...@0.37.3"
kubectl rollout status deploy/inteldeviceplugins-controller-manager -n kube-system --timeout=5m
kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}'   # :0.37.3
# the new operator's processVolumes() should migrate the DS within ~1 min of becoming leader:
for i in $(seq 1 18); do
  v=$(kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}')
  echo "$i $v"; [ "$v" = "/dev /var/lib/kubelet/device-plugins /var/run/cdi" ] && break; sleep 10
done
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.containers[0].args}{"\n"}{.spec.template.spec.containers[0].volumeMounts}{"\n"}'
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
```
PASS = volumes `/dev /var/lib/kubelet/device-plugins /var/run/cdi`; args contain `-prefix=/host`; volumeMounts show
`devfs` at `/host/dev` readOnly; DS 3/3 ready. Then gate B = §4 in full.
If after 3 min the volumes still print the old layout: that is the 0.37.2 failure shape, i.e. the fix did not fire
-> §3.5.

3.5 CONTINGENCY (only if §3.4's loop never saw `/dev …` OR §4.1 reads 0 on any node with the DS at the old layout
and `-prefix=/host`): apply the upstream-confirmed workaround, with the operator at 0.37.3:
```bash
kubectl logs -n kube-system deploy/inteldeviceplugins-controller-manager --tail=80 > /tmp/intel-operator-0.37.3.log   # evidence for an upstream report
kubectl delete ds intel-gpu-plugin-intel-gpu-plugin -n kube-system
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
```
PASS = recreated within 2 min with the new layout + `-prefix=/host`, then §4 in full. If not back in 2 min -> §5.2.
Record in the window report that 0.37.3's upgrade fix did NOT work here (repo correction + upstream comment on #2416).

3.6 NPU: nothing beyond phase A. The npu controller code is unchanged 0.37.1 -> 0.37.3 (compare shows only image
tags under `deployments/npu_plugin`).

## 4. Verification

Gate A = §4.1 + §4.2 after §3.3. Gate B = §4.1-§4.7 after §3.4 (or §3.5).

4.1 i915 + npu allocatable (NOT capacity), all nodes:
```bash
kubectl get nodes -o custom-columns='NAME:.metadata.name,I915_CAP:.status.capacity.gpu\.intel\.com/i915,I915_ALLOC:.status.allocatable.gpu\.intel\.com/i915,NPU_ALLOC:.status.allocatable.npu\.intel\.com/accel'
```
CONTENTS ASSERTION: every node `I915_ALLOC=5` and `NPU_ALLOC=1`, equal to the §2 baseline (`5 5 5` / `1 1 1`).
Guards against: the 2026-12-01 failure printed `I915_CAP=5 I915_ALLOC=0` on every node — capacity stayed 5, so a
capacity check passed it. This gate fails on exactly that output.

4.2 The plugin registered its devices (new pods only):
```bash
for p in $(kubectl get pod -n kube-system -l app=intel-gpu-plugin -o name); do
  echo "== $p $(kubectl get $p -n kube-system -o jsonpath='{.spec.nodeName} {.spec.containers[0].image}')"
  kubectl logs -n kube-system $p | grep -i -e "resources found" -e "registered" -e "warn" -e "error" -e "can't read"
done
```
CONTENTS ASSERTION: 3 pods, each `intel/intel-gpu-plugin:0.37.3`, each logs `0->5 'i915' resources found` and
`Device plugin for i915 registered` (same lines as §2.4). Guards against: (a) the 0.37.2 broken plugin logs only
`GPU device plugin started …` / `resource share count = 5` and then nothing (quoted in upstream #2416, same here
2026-12-01), so no `resources found` line prints; (b) the §1.3 order trap logs `Can't read sysfs folder`
(gpu_plugin.go:735). Case-insensitive grep; strings from `cmd/gpu_plugin/gpu_plugin.go:503` and
`pkg/deviceplugin/server.go`.

4.3 Instrument (Prometheus via kube-state-metrics; verified live 2026-12-04: per-node 5/5/5 and 1/1/1, and a
nonexistent resource label returns `EMPTY` — the negative control):
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'min(kube_node_status_allocatable{resource="gpu_intel_com_i915"})' 'count(kube_node_status_allocatable{resource="gpu_intel_com_i915"})' 'min(kube_node_status_allocatable{resource="npu_intel_com_accel"})'; do
  curl -s 'http://localhost:19090/api/v1/query' --data-urlencode "query=$q" | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"
done
kill $PF 2>/dev/null
```
CONTROL: metric kube_node_status_allocatable — `min` over `resource="gpu_intel_com_i915"` must be `5`, `count` must be
`3`, `min` over `resource="npu_intel_com_accel"` must be `1`. `EMPTY` or a count below 3 is a FAIL (series gone),
not a pass. There is NO PrometheusRule on this resource (nothing alerted on the 2026-12-01 zeroing); this gate is
the only automated read. kube-state-metrics scrapes every 30 s: wait >= 60 s after §4.1 passes before reading.

4.4 End-to-end allocation probe — one throwaway pod per node requesting one i915 share, so the kubelet must call
the NEW plugin's Allocate and create a container with the host paths it returns (this is the path
`convertToHostPath` changed in phase B; a wrong prefix fails container creation). `default` is PSA `baseline`,
which a plain busybox pod satisfies:
```bash
for n in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do
  kubectl run gpu-probe-${n##*-} -n default --image=busybox:1.37 --restart=Never \
    --overrides="{\"spec\":{\"nodeSelector\":{\"kubernetes.io/hostname\":\"$n\"},\"containers\":[{\"name\":\"p\",\"image\":\"busybox:1.37\",\"command\":[\"sh\",\"-c\",\"ls /dev/dri\"],\"resources\":{\"limits\":{\"gpu.intel.com/i915\":\"1\"}}}]}}"
done
sleep 30
for n in 01 02 03; do echo "== $n $(kubectl get pod gpu-probe-$n -n default -o jsonpath='{.status.phase}')"; kubectl logs gpu-probe-$n -n default; done
kubectl delete pod gpu-probe-01 gpu-probe-02 gpu-probe-03 -n default
```
CONTENTS ASSERTION: each probe `Succeeded` and its log lists `card0` AND `renderD128`. Guards against: a device spec
with an unstripped `/host/dev/…` host path -> `CreateContainerError` / `no such file or directory` (phase stays
`Pending`); zero allocatable -> `Pending` with `Insufficient gpu.intel.com/i915`. nuc14-01 runs 4 of 5 shares, so
its probe takes the last free share — if a 5th consumer landed there meanwhile, `kubectl describe pod gpu-probe-01
-n default` shows `Insufficient`: that is capacity, not a defect.

4.5 Real consumers still have the device (running pods keep their allocation; this proves the plugin rolls did not
yank it):
```bash
kubectl exec -n media deploy/jellyfin -c jellyfin -- ls /dev/dri
kubectl exec -n home-automation deploy/frigate -c frigate -- ls /dev/dri
kubectl exec -n media plex-plex-media-server-0 -c plex-plex-media-server-pms -- ls /dev/dri
```
CONTENTS ASSERTION: each prints `by-path card0 renderD128` (measured 2026-12-04 on jellyfin and frigate). Guards
against a consumer that is Running but lost its render node (`ls: cannot access '/dev/dri'`).

4.6 Consumers untouched: re-run §2.5 and `diff /tmp/intel-consumers-before.txt -` on the new output.
PASS = no diff (same pods, nodes, phase, restart counts).

4.7 Operator + HR floor: `flux get hr -n kube-system | grep intel` (3x True, `@0.37.3`);
`kubectl get mutatingwebhookconfigurations inteldeviceplugins-mutating-webhook-configuration -o jsonpath='{.webhooks[*].name}'`
lists no `*.mutator.webhooks.intel.com` entry (HR comment re-check); metrics Service has endpoints:
`kubectl get endpointslice -n kube-system -l kubernetes.io/service-name=inteldeviceplugins-controller-manager-metrics-service -o jsonpath='{.items[*].ports[*].port}'`
prints `8443`.

## 5. Rollback

Trigger: gate A or gate B fails and is not fixed within 10 min (for B, after §3.5).

5.1 Phase A only (operator still 0.37.1; DS layout never changed -> plain image roll, no delete):
```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase
git revert --no-edit $SHA_NPU $SHA_GPU
git log -2 --format=%s ; git show --stat HEAD HEAD~1     # only gpu/ and vpu/ helmrelease.yaml
git push
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=condition=Ready --timeout=10m
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=condition=Ready --timeout=10m
kubectl get gpudeviceplugin intel-gpu-plugin -o jsonpath='{.spec.image}{"\n"}'     # intel/intel-gpu-plugin:0.37.1
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
```
Back-to-baseline proof: §4.1 5 5 5 / 1 1 1, §4.2 `0->5 'i915' resources found` on 3 pods at 0.37.1, §2.5 output
unchanged.

5.2 Phase B (operator 0.37.3, DS migrated). The defect class is symmetric: the 0.37.1 operator does not reconcile
volumes, so after the revert it strips `-prefix` but KEEPS `/host/dev`, and the plugin then scans an unmounted
`/dev/dri` -> allocatable 0. The DS must be recreated by the 0.37.1 operator:
```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase
git revert --no-edit $SHA_OP
git log -1 --format=%s ; git show --stat HEAD     # only app/helmrelease.yaml
git push
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=condition=Ready --timeout=10m
kubectl rollout status deploy/inteldeviceplugins-controller-manager -n kube-system --timeout=5m
kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}'   # MUST print :0.37.1 before the delete
kubectl delete ds intel-gpu-plugin-intel-gpu-plugin -n kube-system
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
```
This returns to the gate-A state (0.37.3 plugin, old layout, no prefix), which gate A proved healthy: §4.1 5 5 5 /
1 1 1, §4.2 at image 0.37.3. If gate A's state is ALSO unwanted, continue with §5.1 (no further delete: the 0.37.1
operator built this layout). Final back-to-baseline proof: DS volumes `/dev/dri /sys/class/drm
/var/lib/kubelet/device-plugins /var/run/cdi`, args without `-prefix`, §4.1/§4.2 green. Do NOT delete the DS while
the operator is still 0.37.3 — the 0.37.3 operator would rebuild the new layout (the 2026-12-01 recovery needed the
operator rolled back first for exactly this reason).

If a GPU consumer went `Pending` during any gap, it schedules on its own once allocatable returns. If Renovate
re-opens equivalents of reverted PRs, close them (`gh pr close <n> --comment "reverted by plan intel-fleet-0.37.3"`).

## 6. Interference notes

- Shared surface: `gpu.intel.com/i915` on all 3 nodes. Each GPU-DaemonSet roll (phase A, phase B, and any §3.5/§5
  recreate) removes the plugin from one node at a time (maxUnavailable 1, maxSurge 0) — for ~30 s per node no new
  i915 pod schedules there. Running pods keep their devices (kubelet checkpoint), proven 2026-12-01.
- Merge ORDER is the safety mechanism: gpu/npu (#650, #651) BEFORE the operator (#652). Never merge all three at
  once and never #652 first (§1.3).
- `conflicts_with`: flux-oci-chart-sources (same three helmrelease.yaml files and HRs; its Stage 3 is windowed
  sun-attended:2026-12-13 — this plan must run in a different window, before or after, and whichever runs second
  must re-read live versions; flux-oci already re-reads VER live), helm-drift-detection (rewrites this DS),
  frigate-reolink-go2rtc-flv and plex-1.43.6.11212 (i915 consumers that would roll into our gaps),
  talos-power-tuning-ab and talos-linux-1.14.6 (node/iGPU work), kube-prometheus-stack-93.3.0 (§4.3 reads
  Prometheus). Reciprocal entries should be added to those plans by the window agent / reviewer, and references to
  `intel-fleet-0.37.2` (plex) re-pointed here.
- Step 0 auto-updates of any i915 consumer in the same window must settle before §3.2 or be deferred until after §4.
- Not for `nightly`: `capability_change: true`, and the last attempt caused a cluster-wide GPU scheduling outage.
  Best fit: `sat-attended` (09:00, 90 min; this plan 45 min); no reboot.
- ingress/gateway, DNS, storage, CNI: untouched.
