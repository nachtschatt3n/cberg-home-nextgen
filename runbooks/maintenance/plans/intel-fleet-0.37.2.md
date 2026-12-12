---
plan_id: intel-fleet-0.37.2
component: intel-device-plugins
pr: null                              # No open Renovate PR. History: #624 (gpu), #625 (npu), #626 (operator) were
                                      # merged 2026-12-01 09:08 (83caa878c, 09eb805aa, 506246135) and reverted 2 min
                                      # later (88aa03efc) because i915 allocatable went to 0 on all nodes. This plan
                                      # applies the three bumps as ONE hand commit (Renovate may re-open; see §3.6).
kind: chart
current: "0.37.1"                     # operator / gpu / npu HelmReleases, git + live (helm-controller Ready, 2026-12-02)
target: "0.37.2"                      # intel-device-plugins-{operator,gpu,npu} on https://intel.github.io/helm-charts.
                                      # 0.37.3 (the upstream FIX, see §1.3) is released as images + GitHub release but
                                      # NOT as charts (index.yaml checked 2026-12-02: newest chart 0.37.2).
update_type: patch
risk: medium                          # The upgrade, as Renovate applies it, deterministically zeroes
                                      # gpu.intel.com/i915 allocatable (proven here 2026-12-01 and upstream #2416).
                                      # This plan adds the upstream-confirmed DaemonSet recreate. Running GPU pods keep
                                      # their devices throughout; the exposure is "no i915 pod can (re)schedule" for the
                                      # minutes between §3.4 and §3.5 — 7 GPU consumers (frigate, immich x2, jellyfin,
                                      # plex, makemkv, memory-machine).
est_duration_min: 35                  # 8 pre-checks + 3 commit/push + 5 reconcile + 2 DS recreate + 10 gates/probe + 7 buffer
needs_reboot: false
touches:
  namespaces: [kube-system]
  resources:
    - helmrelease/intel-device-plugin-operator          # chart 0.37.1 -> 0.37.2 (git edit 1 of 3); renders only the image tag change
    - helmrelease/intel-device-plugin-gpu               # chart 0.37.1 -> 0.37.2 (git edit 2 of 3); CR spec.image tag change only
    - helmrelease/intel-device-plugin-npu               # chart 0.37.1 -> 0.37.2 (git edit 3 of 3); CR spec.image tag change only
    - deployment/inteldeviceplugins-controller-manager  # operator image 0.37.1 -> 0.37.2 (RollingUpdate 25%/25%)
    - gpudeviceplugin/intel-gpu-plugin                  # cluster-scoped CR; spec.image changes (Helm-owned)
    - npudeviceplugin/intel-npu-plugin                  # cluster-scoped CR; spec.image changes (Helm-owned)
    - daemonset/intel-gpu-plugin-intel-gpu-plugin       # OPERATOR-owned (ownerRef GpuDevicePlugin). DELETED by hand in §3.5
                                                        #   so the 0.37.2 operator recreates it with the new mount layout
    - daemonset/intel-npu-plugin-intel-npu-plugin       # OPERATOR-owned; image roll only
  shared:
    - igpu-i915                       # gpu.intel.com/i915 extended resource on all 3 nodes; every i915 consumer's
                                      #   (re)scheduling depends on it
    - npu                             # npu.intel.com/accel (frigate)
    - monitoring                      # §4.3 reads kube-state-metrics through Prometheus
depends_on: []
conflicts_with:
  - helm-drift-detection              # its P2 hand re-applies GpuDevicePlugin/intel-gpu-plugin -> DaemonSet roll. Two
                                      #   actors rewriting the same operator-owned DS in one window confound both gates.
  - frigate-reolink-go2rtc-flv        # rolls frigate (i915 + npu claimant). A frigate restart inside our §3.4-§3.5 gap
                                      #   leaves it Pending, and its gate would read our outage as its own.
  - talos-power-tuning-ab             # iGPU A/B measurement on nuc14-01/03; a plugin roll mid-variant voids it
  - talos-linux-1.14.6                # EXCLUSIVE node roll; every GPU pod re-schedules -> needs i915 allocatable intact
  - kube-prometheus-stack-93.3.0      # §4.3 CONTROL reads Prometheus/kube-state-metrics (authoring rule 4)
exclusive: false
security_ref: null
capability_change: true               # NOT a same-behaviour bump for the plugin pod: 0.37.2's DaemonSet template mounts the
                                      # host's WHOLE /dev (read-only, at /host/dev) instead of /dev/dri + /sys/class/drm,
                                      # and the operator adds -prefix=/host. A broader host mount on a kube-system pod is a
                                      # permission change. User-visible behaviour of the GPU apps is unchanged.
rollback_class: git-revert            # git revert + the SAME operator-owned DaemonSet delete (§5). No data, no migration.
finding_refs: [F-27684f45, F-6d347377, F-e1714743]   # operator / gpu / npu version findings (sweep, 2026-12-01)
review: null
status: superseded   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - 0.37.2 is the known-broken release; 0.37.3 charts are published and covered by committed plan intel-fleet-0.37.3 (5ca918b94)
superseded_by: intel-fleet-0.37.3
window: null
premises:
  - id: operator-chart-is-0.37.1
    why: "current: claims the operator HR pins 0.37.1. Prints 0.37.2 if Renovate/auto-update re-landed it (then this plan is either already applied or mid-failure: check §2.1) or 0.37.3 if the fixed chart shipped (re-plan: the §3.5 recreate becomes a contingency)."
    run: kubectl get helmrelease intel-device-plugin-operator -n kube-system -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.37.1"
  - id: gpu-chart-is-0.37.1
    why: "Same for the gpu chart (sets GpuDevicePlugin spec.image). Must move in lockstep with the operator: an operator at 0.37.2 with a 0.37.1 plugin image passes -prefix=/host to a binary that has no such flag."
    run: kubectl get helmrelease intel-device-plugin-gpu -n kube-system -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.37.1"
  - id: npu-chart-is-0.37.1
    why: "Same for the npu chart."
    run: kubectl get helmrelease intel-device-plugin-npu -n kube-system -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.37.1"
  - id: operator-image-is-0.37.1
    why: "The live operator is the actor that rewrites the DaemonSet; the forward procedure assumes it starts at 0.37.1."
    run: kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}'
    expect_exact: "intel/intel-deviceplugin-operator:0.37.1"
  - id: i915-allocatable-baseline
    why: "Pre-state must be healthy: allocatable (NOT capacity) 5 on each of the 3 nodes (sharedDevNum 5). Measured 2026-12-02: 5 5 5. Anything else means the plugin is already broken; fix that first, do not upgrade on top of it."
    run: kubectl get nodes -o jsonpath='{.items[*].status.allocatable.gpu\.intel\.com/i915}'
    expect_exact: "5 5 5"
  - id: npu-allocatable-baseline
    why: "npu.intel.com/accel allocatable 1 per node (measured 2026-12-02)."
    run: kubectl get nodes -o jsonpath='{.items[*].status.allocatable.npu\.intel\.com/accel}'
    expect_exact: "1 1 1"
  - id: gpu-ds-has-old-layout
    why: "The DaemonSet carries the 0.37.1 mount layout (/dev/dri + /sys/class/drm). This is exactly the state the 0.37.2 operator fails to migrate (upstream #2416), which is why §3.5 recreates it. If it already shows /dev, someone recreated it under 0.37.2: re-read §2.1."
    run: kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}'
    expect_exact: "/dev/dri /sys/class/drm /var/lib/kubelet/device-plugins /var/run/cdi"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/auto-update.md
generated: "2026-12-02"
---

# intel-fleet-0.37.2 — Intel device plugins operator / gpu / npu 0.37.1 -> 0.37.2

## 1. Summary & why held

### 1.1 What changes

Three Helm charts in `kube-system`, all 0.37.1 -> 0.37.2. Rendered with our values (`helm template`, both versions,
`--include-crds`, 2026-12-02), each chart's ONLY diff is one image tag:

| chart | rendered diff |
|---|---|
| intel-device-plugins-operator | `intel/intel-deviceplugin-operator:0.37.1` -> `:0.37.2` (CRDs identical; metrics Service still `targetPort: https`, so our post-render patch stays valid) |
| intel-device-plugins-gpu | GpuDevicePlugin `spec.image: intel/intel-gpu-plugin:0.37.1` -> `:0.37.2` |
| intel-device-plugins-npu | NpuDevicePlugin `spec.image: intel/intel-npu-plugin:0.37.1` -> `:0.37.2` |

The real change is inside the operator image. Upstream v0.37.2 release notes ("patch release ... bug fixes to mostly
GPU plugin"): CDI spec recreation fix; webhook accepts tag@digest images; GPU moves to xpumd's versioned deviceinfo
API; levelzero memory-leak fix; NFD GPU rule fix; "Fix GPU getting stuck/not updating devices that unbind&bind"
(#2378); "Only create valid symlinks in by-path directory" (#2296). The #2378 fix is commit `2bb173f74` "gpu: mount
host's /dev under /host in the container": the operator's DaemonSet template now mounts host `/dev` at `/host/dev`
(read-only, `recursiveReadOnly: IfPossible`, hostPath type `Directory`), drops the `/dev/dri` and `/sys/class/drm`
mounts, and `getPodArgs` now always appends `-prefix=/host`. The plugin then scans `<prefix>/dev/dri` and strips the
prefix when it hands host paths to the kubelet (`convertToHostPath`). sysfs is NOT prefixed (container `/sys`).

### 1.2 Why it was held, and what actually broke here on 2026-12-01

Held by G3 (release notes not verified). It had already been merged once: #624-#626 landed 2026-12-01 09:08 and
were reverted at 09:10 (88aa03efc) because every node showed `gpu.intel.com/i915` capacity 5 / **allocatable 0**.

Root cause, from upstream code at tag v0.37.2 (`pkg/controllers/gpu/controller.go`) and confirmed by the upstream
maintainer in issue #2416 ("GPU plugin registers no devices after upgrading the operator from 0.37.1 to 0.37.2"):
`UpdateDaemonSet` syncs only image, initContainer, nodeSelector, args and tolerations — **not volumes or
volumeMounts**. On an UPGRADE the existing DaemonSet (created by 0.37.1: `/dev/dri` at `/dev/dri`) gains
`-prefix=/host` but never gets the `/host/dev` mount, so the plugin scans an empty `/host/dev/dri` and registers no
resources. Upstream quote (#2416, maintainer): "the controller's upgrade path didn't take into account the new mounts
and the args change ... a workaround is to recreate the GPU plugin CR which refreshes the volumes." A community
comment in the same issue: deleting the DaemonSet (the operator rebuilds it from the current template) brought
i915 back on all nodes within seconds. Fresh installs are not affected.

The same defect bites in REVERSE, which is why the 2026-12-01 revert was not enough on its own: a DaemonSet that
was ever recreated under 0.37.2 keeps `/host/dev` when the 0.37.1 operator strips `-prefix`, so the 0.37.1 plugin
then scans a `/dev/dri` that is not mounted. The DaemonSet live today is 17h old (recreated during that recovery)
and carries the 0.37.1 layout (premise `gpu-ds-has-old-layout`).

Correction to operator memory (`project_intel_device_plugin_operator_stale_ds`): it says the 0.37.2 operator
"rewrites the GPU plugin DaemonSet (direct /sys/class/drm + /dev/dri mounts, no -prefix)". The code says the
opposite: the 0.37.2 operator does NOT rewrite the mounts; it adds `-prefix=/host` to the old mounts. The remedy
the memory prescribes (delete the DaemonSet so the operator regenerates it) is correct and is what this plan does.

### 1.3 Upstream fix status

Fixed upstream in **v0.37.3** (released 2026-12-01 13:59Z, single change "Fix GPU plugin's upgrade path #2416",
commit `b648de9d3` / PR #2418: new `processVolumes()` reconciles volumes+mounts against the template). Images
`intel-deviceplugin-operator`, `intel-gpu-plugin`, `intel-npu-plugin` `0.37.3` exist on Docker Hub, but the **0.37.3
charts are NOT published** (intel.github.io/helm-charts index, 2026-12-02; also noted by a commenter on #2416).

So the defect is understood, bounded, and has a deterministic upstream-confirmed workaround (§3.5). This plan
executes 0.37.2 WITH that workaround. If chart 0.37.3 appears before the window, prefer re-targeting to 0.37.3
(premise `operator-chart-is-0.37.1` still passes; change the `target`/sed in §3.2 and keep §3.5 as a conditional:
the 0.37.3 operator should migrate the mounts itself, and §3.5 then runs only if gate 4.1 fails).

### 1.4 Hold / policy recommendation (repo correction, not applied by this plan)

The auto lanes merged this once without the recreate step. Until a chart release whose operator migrates its own
DaemonSet is proven here, intel-device-plugins bumps should not land unattended. Recommended deny rule for
`runbooks/auto-update-policy.yaml` (operator to apply, with a policy version bump):

```yaml
  - match: "*intel-device-plugins*"
    lane: plan
    reason: >-
      Operator-owned DaemonSet drift (upstream #2416): the operator's UpdateDaemonSet did not reconcile
      volumes until 0.37.3, so 0.37.1 -> 0.37.2 zeroed gpu.intel.com/i915 allocatable on all nodes
      (merged + reverted 2026-12-01, 88aa03efc). Plan: intel-fleet-0.37.2. Lift after one chart bump
      lands green WITHOUT a manual DaemonSet recreate.
```

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Abort on any FAIL.

2.0 Premises:
```bash
.venv/bin/python3 runbooks/plan-premises.py intel-fleet-0.37.2 --require-premises
```
PASS = every premise PASS, no `REFUSED`.

2.1 Chart availability and the 0.37.3 question (network; not premise-able):
```bash
curl -sL https://intel.github.io/helm-charts/index.yaml -o /tmp/intel-index.yaml
grep -A2 -E '^  intel-device-plugins-(operator|gpu|npu):' /tmp/intel-index.yaml | grep appVersion
```
PASS = three lines `appVersion: 0.37.2`. If any prints `0.37.3`: stop and re-target (§1.3) — do not install
0.37.2 when the fixed chart exists.

2.2 Flux healthy and nothing in flight for these three:
```bash
flux get helmreleases -n kube-system | grep -i intel
flux get kustomizations -n kube-system | grep -i intel
```
PASS = 3 HRs `True` at `0.37.1`, 3 Kustomizations `True`. A `False`/`Unknown` = abort.

2.3 Baseline of the plugin's own registration log, per node (this is what §4.2 compares against):
```bash
for p in $(kubectl get pod -n kube-system -l app=intel-gpu-plugin -o name); do
  echo "== $p $(kubectl get $p -n kube-system -o jsonpath='{.spec.nodeName}')"
  kubectl logs -n kube-system $p | grep -i -e "resources found" -e "registered"
done
```
PASS (measured 2026-12-02) = per pod: `GPU scan update: 0->5 'i915' resources found`, `0->1 'monitoring'
resources found`, `Device plugin for i915 registered`, `Device plugin for monitoring registered`.

2.4 Record the GPU consumers and their nodes (nothing may be Pending before we start):
```bash
kubectl get pods -A -o json | python3 -c "
import sys,json
for p in json.load(sys.stdin)['items']:
  for c in p['spec']['containers']:
    l=(c.get('resources') or {}).get('limits') or {}
    if any('intel.com' in k for k in l): print(p['metadata']['namespace'],p['metadata']['name'],p['spec'].get('nodeName'),p['status']['phase'])
"
```
Expected 2026-12-02: frigate (nuc14-02, i915+npu), immich-machine-learning / jellyfin / makemkv / plex (nuc14-01),
immich-server / memory-machine-app (nuc14-03), all Running; memory-machine-sort Jobs Succeeded. Any `Pending` = abort.

2.5 Timing: `media/memory-machine-sort` CronJob (requests i915) runs `30 2 * * *` Europe/Berlin and
`kube-system/descheduler` runs `0 4 * * *` (UTC). Do not start inside 02:25-03:15 Berlin or 05:55-06:15 Berlin, and
confirm no GPU-consumer plan or app update is mid-roll (Step 0 auto-updates of jellyfin/plex/immich/frigate/makemkv/
memory-machine would restart an i915 pod inside our gap — run this plan BEFORE Step 0 applies, or after it settles).

## 3. Steps

Executed by cberg-agent on behalf of the maintenance-window-agent. One commit for all three charts; the
operator-owned DaemonSet recreate (§3.5) is the ONLY direct cluster mutation and is required by the upstream
workaround — the DaemonSet is not Flux- or Helm-managed (ownerRef: GpuDevicePlugin), so git cannot express it.

3.1 Pull:
```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase
```

3.2 Edit the three pins (dry-tested 2026-12-02 on scratch copies with BSD sed; each file gives exactly
`<       version: 0.37.1` / `>       version: 0.37.2` at line 12, nothing else):
```bash
sed -i '' 's/^      version: 0\.37\.1$/      version: 0.37.2/' \
  kubernetes/apps/kube-system/intel-device-plugin/app/helmrelease.yaml \
  kubernetes/apps/kube-system/intel-device-plugin/gpu/helmrelease.yaml \
  kubernetes/apps/kube-system/intel-device-plugin/vpu/helmrelease.yaml
git diff --stat -- kubernetes/apps/kube-system/intel-device-plugin/
```
PASS = `3 files changed, 3 insertions(+), 3 deletions(-)`.

3.3 Commit only these paths, verify ownership, push:
```bash
cat > /tmp/intel-fleet-msg.txt <<'EOF'
fix(intel-device-plugins): 0.37.1 -> 0.37.2 (operator, gpu, npu) via plan intel-fleet-0.37.2

The 0.37.2 operator does not migrate an existing GPU plugin DaemonSet's mounts
(upstream #2416); the plan recreates the DaemonSet after reconcile.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only \
  kubernetes/apps/kube-system/intel-device-plugin/app/helmrelease.yaml \
  kubernetes/apps/kube-system/intel-device-plugin/gpu/helmrelease.yaml \
  kubernetes/apps/kube-system/intel-device-plugin/vpu/helmrelease.yaml \
  -F /tmp/intel-fleet-msg.txt
git log -1 --format=%s     # must be the subject above; amend before push if not
git show --stat HEAD       # exactly the 3 helmrelease.yaml files
git push
```
Record the SHA as `$SHA` for §5.

3.4 Wait for the new versions to be live (webhook-driven; the gpu/npu HRs `dependsOn` the operator HR):
```bash
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=condition=Ready --timeout=10m
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=condition=Ready --timeout=10m
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=condition=Ready --timeout=10m
kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}'
kubectl rollout status deploy/inteldeviceplugins-controller-manager -n kube-system --timeout=5m
kubectl get gpudeviceplugin intel-gpu-plugin -o jsonpath='{.spec.image}{"\n"}'
```
PASS = HRs Ready, operator image `intel/intel-deviceplugin-operator:0.37.2` rolled out, CR image
`intel/intel-gpu-plugin:0.37.2`. Then check the HR's `status.history[0].chartVersion` is `0.37.2`
(`flux get hr -n kube-system | grep intel`) — Ready on the OLD revision is not proof
(`feedback_rollout_status_old_generation`). From this point the GPU DaemonSet is in the known-broken state
(args `-prefix=/host`, old mounts) and i915 allocatable will drop to 0 node by node. Running GPU pods are NOT
affected; proceed to 3.5 immediately.

3.5 Recreate the operator-owned GPU DaemonSet — CONDITIONAL on it still carrying the old layout:
```bash
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}{"\n"}'
```
- If it prints `/dev/dri /sys/class/drm /var/lib/kubelet/device-plugins /var/run/cdi` (the expected 0.37.2 case):
  ```bash
  kubectl delete ds intel-gpu-plugin-intel-gpu-plugin -n kube-system
  # operator recreates it from the 0.37.2 template within seconds:
  kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
  kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
  ```
  PASS = volumes `/dev /var/lib/kubelet/device-plugins /var/run/cdi`, args contain `-prefix=/host`, 3/3 ready.
  If the DS is not back within 2 min: `kubectl logs -n kube-system deploy/inteldeviceplugins-controller-manager --tail=50`
  and go to §5.
- If it already prints `/dev /var/lib/kubelet/device-plugins /var/run/cdi` (operator migrated it itself, e.g. a
  0.37.3 re-target): skip the delete.

3.6 NPU: no action. The npu controller is unchanged between 0.37.1 and 0.37.2 (upstream compare: only the image tag
in `deployments/npu_plugin`); the operator's image patch rolls it.

3.7 If Renovate re-opens #624-#626-equivalents after this push, they show as already-satisfied; close them
(`gh pr close <n> --comment "applied by plan intel-fleet-0.37.2"`), never merge them separately.

## 4. Verification

4.1 i915 + npu allocatable (NOT capacity), all nodes:
```bash
kubectl get nodes -o custom-columns='NAME:.metadata.name,I915_CAP:.status.capacity.gpu\.intel\.com/i915,I915_ALLOC:.status.allocatable.gpu\.intel\.com/i915,NPU_ALLOC:.status.allocatable.npu\.intel\.com/accel'
```
CONTENTS ASSERTION: every node `I915_ALLOC=5` and `NPU_ALLOC=1`, equal to the §2 baseline (`5 5 5` / `1 1 1`).
Guards against: the 2026-12-01 failure printed `I915_CAP=5 I915_ALLOC=0` on every node — capacity stayed 5, so a
capacity check would have passed it. This gate fails on exactly that output.

4.2 The plugin registered its devices (per pod, new pods only):
```bash
for p in $(kubectl get pod -n kube-system -l app=intel-gpu-plugin -o name); do
  echo "== $p $(kubectl get $p -n kube-system -o jsonpath='{.spec.nodeName} {.spec.containers[0].image}')"
  kubectl logs -n kube-system $p | grep -i -e "resources found" -e "registered" -e "warn" -e "error"
done
```
CONTENTS ASSERTION: each of the 3 pods runs `intel/intel-gpu-plugin:0.37.2` and logs `0->5 'i915' resources found`
and `Device plugin for i915 registered` (same lines as §2.3). Guards against: the broken plugin logs only `GPU device
plugin started ...` and `resource share count = 5` and then nothing (quoted in upstream #2416; same here on
2026-12-01) — the grep then prints no `resources found` line. Case-insensitive grep; the strings come from
`cmd/gpu_plugin/gpu_plugin.go` / `pkg/deviceplugin/server.go`.

4.3 Instrument (Prometheus via kube-state-metrics; scraped, verified live 2026-12-02 returning 5/5/5 and 1/1/1):
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s 'http://localhost:19090/api/v1/query' --data-urlencode 'query=min(kube_node_status_allocatable{resource="gpu_intel_com_i915"})' | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"
curl -s 'http://localhost:19090/api/v1/query' --data-urlencode 'query=count(kube_node_status_allocatable{resource="gpu_intel_com_i915"})' | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"
kill $PF 2>/dev/null
```
CONTROL: metric kube_node_status_allocatable — `min` over `resource="gpu_intel_com_i915"` must be `5` and `count` must
be `3`. `EMPTY` or a count below 3 is a FAIL (series gone), not a pass. Note there is NO PrometheusRule on this
resource in the repo today (grep 2026-12-02), so nothing would have alerted on the 2026-12-01 zeroing; this gate is
the only automated read.

4.4 End-to-end allocation probe — the restart path the memory asks to test. One throwaway pod per node requesting
one i915 share, so the kubelet must call the NEW plugin's Allocate and create the container with the host paths the
plugin returns (this is what `convertToHostPath` changed; a wrong prefix fails container creation):
```bash
for n in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do
  kubectl run gpu-probe-${n##*-} -n default --image=busybox:1.37 --restart=Never \
    --overrides="{\"spec\":{\"nodeSelector\":{\"kubernetes.io/hostname\":\"$n\"},\"containers\":[{\"name\":\"p\",\"image\":\"busybox:1.37\",\"command\":[\"sh\",\"-c\",\"ls /dev/dri\"],\"resources\":{\"limits\":{\"gpu.intel.com/i915\":\"1\"}}}]}}"
done
sleep 30
for n in 01 02 03; do echo "== $n $(kubectl get pod gpu-probe-$n -n default -o jsonpath='{.status.phase}')"; kubectl logs gpu-probe-$n -n default; done
kubectl delete pod gpu-probe-01 gpu-probe-02 gpu-probe-03 -n default
```
CONTENTS ASSERTION: each probe `Succeeded` and its log lists `card0` (or `card1`) AND `renderD128`. Guards against:
a device spec with an unstripped `/host/dev/...` host path -> `CreateContainerError` / `no such file or directory`
(phase stays `Pending`); zero allocatable -> `Pending` with `Insufficient gpu.intel.com/i915`. nuc14-01 runs 4 of
5 shares today, so its probe uses the last free share — if a 5th consumer landed there meanwhile, the probe pends
for capacity, not a defect: check `kubectl describe pod gpu-probe-01 -n default` for `Insufficient` before calling it.

4.5 Consumers untouched: re-run §2.4. PASS = same pods, same nodes, all Running, restart counts unchanged.

4.6 Operator + HR floor: `flux get hr -n kube-system | grep intel` (3x True, 0.37.2);
`kubectl get mutatingwebhookconfigurations inteldeviceplugins-mutating-webhook-configuration -o jsonpath='{.webhooks[*].name}'`
lists no `*.mutator.webhooks.intel.com` entry (HR comment re-check); metrics Service has endpoints:
`kubectl get endpointslice -n kube-system -l kubernetes.io/service-name=inteldeviceplugins-controller-manager-metrics-service -o jsonpath='{.items[*].ports[*].port}'` prints `8443`.

## 5. Rollback

Trigger: any of 4.1-4.4 fails and §3.5 did not fix it within 10 minutes. Rollback is a git revert PLUS the same
DaemonSet recreate, because the defect is symmetric (§1.2): the 0.37.1 operator would strip `-prefix` but keep the
new `/host/dev` mount, and the 0.37.1 plugin would then scan an unmounted `/dev/dri` -> allocatable 0 again.

```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase
git revert --no-edit $SHA
git log -1 --format=%s ; git show --stat HEAD   # only the 3 helmrelease.yaml files
git push
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=condition=Ready --timeout=10m
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=condition=Ready --timeout=10m
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=condition=Ready --timeout=10m
kubectl rollout status deploy/inteldeviceplugins-controller-manager -n kube-system --timeout=5m
kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}'   # 0.37.1
kubectl get gpudeviceplugin intel-gpu-plugin -o jsonpath='{.spec.image}{"\n"}'                                                          # 0.37.1
# ONLY once the operator itself is 0.37.1 (else 0.37.2 recreates the new layout again):
kubectl delete ds intel-gpu-plugin-intel-gpu-plugin -n kube-system
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}{"\n"}'
```
Back-to-baseline proof: DS volumes print `/dev/dri /sys/class/drm /var/lib/kubelet/device-plugins /var/run/cdi`
(this is exactly what the operator produced on the 2026-12-01 recovery), §4.1 prints 5/5/5 + 1/1/1, §4.2 shows
`0->5 'i915' resources found` on 3 pods at image 0.37.1, §2.4 consumers all Running. If the 0.37.1 plugin logs
`Can't read sysfs folder`, the DS was not recreated (or was recreated by the 0.37.2 operator before it rolled):
delete it once more.

If a GPU consumer went `Pending` during the gap, it schedules on its own as soon as allocatable returns; nothing to do.

## 6. Interference notes

- Shared surface is the `gpu.intel.com/i915` resource on all 3 nodes. Between §3.4 and §3.5 (and again in §5) no
  i915 pod can be (re)scheduled. Running pods keep their devices (kubelet checkpoint) — verified by the 2026-12-01
  incident, where running GPU pods stayed healthy at allocatable 0. Keep the gap short: §3.5 immediately after §3.4.
- `conflicts_with` covers: helm-drift-detection (also rewrites this DaemonSet), frigate-reolink-go2rtc-flv (frigate is
  an i915+npu consumer and would roll into the gap), talos-power-tuning-ab and talos-linux-1.14.6 (node/iGPU work that
  re-schedules GPU pods), kube-prometheus-stack-93.3.0 (§4.3 reads Prometheus). Reciprocal entries should be added to
  those plans by the window agent / reviewer.
- Step 0 safe auto-updates of any i915 consumer (jellyfin, plex, immich-server, immich-machine-learning, frigate,
  makemkv, memory-machine) in the same window must be fully settled BEFORE §3.3 (push) or deferred until after §4.
- Not a candidate for `nightly`: it contains a hand `kubectl delete` of an operator-owned object, `capability_change:
  true`, and the last unplanned attempt caused a cluster-wide GPU scheduling outage. Best fit: `sat-attended`
  (09:00, 90 min); no reboot.
- ingress/gateway, DNS, storage, CNI: untouched.
