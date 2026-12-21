---
plan_id: intel-fleet-0.37.3
component: intel-device-plugins
pr: 773                               # RE-PLAN 2026-12-21: flux-oci-chart-sources Stage 3 (2026-12-20) moved all three HRs to
                                      # chartRef -> digest-pinned OCIRepository; Renovate autoclosed #650-#652 (CONFLICTING) and
                                      # opened #771 gpu, #772 npu, #773 operator (2026-12-21 ~02:39Z, OPEN, Flate Render Gate +
                                      # Flux Local Diff SUCCESS) — each a 2-line `ref.tag` + `ref.digest` change in its
                                      # ocirepository.yaml. `pr:` names the operator PR (merged LAST in §3.4); #771/#772 first.
kind: chart
current: "0.37.1"                     # OCIRepository ref.tag + HR status.history[0].chartVersion `0.37.1+<digest12>`, git + live 2026-12-21
target: "0.37.3"                      # oci://ghcr.io/intel/helm-charts/intel-device-plugins-{operator,gpu,npu}:0.37.3; manifest
                                      # digests re-derived from ghcr 2026-12-21 (§2.2) and equal to the PR digests
update_type: patch
risk: medium                          # 0.37.3 carries the upstream fix for the defect that zeroed i915 allocatable here
                                      # on 2026-12-01 (0.37.2), and this plan orders the merges so the known-broken
                                      # intermediate state never exists. Medium, not low: shared GPU surface for 8
                                      # long-running consumers (incl. voice STT wyoming-ov-0) plus ephemeral CI GPU
                                      # shards, last attempt caused a cluster-wide GPU scheduling outage, and phase B
                                      # needs the new operator to win a leader lease while etcd is stalling (§2.00).
est_duration_min: 70                  # 10 pre-checks (incl. §2.00 etcd gate) + 7 phase A merge/reconcile + 15 gate A (incl. the
                                      # §4.4 allocation probe, added 2026-12-12) + 7 phase B + 20 gate B (probe may wait up to
                                      # 10 min per node for a free i915 share) + 11 buffer
needs_reboot: false
touches:
  namespaces: [kube-system]
  resources:
    - ocirepository/intel-device-plugins-gpu            # ref.tag + ref.digest 0.37.1 -> 0.37.3 (PR #771, phase A)
    - ocirepository/intel-device-plugins-npu            # ref.tag + ref.digest 0.37.1 -> 0.37.3 (PR #772, phase A)
    - ocirepository/intel-device-plugins-operator       # ref.tag + ref.digest 0.37.1 -> 0.37.3 (PR #773, phase B)
    - helmrelease/intel-device-plugin-gpu               # chart 0.37.1 -> 0.37.3 via its OCIRepository; renders ONLY the CR spec.image change
    - helmrelease/intel-device-plugin-npu               # chart 0.37.1 -> 0.37.3 via its OCIRepository; renders ONLY the CR spec.image change
    - helmrelease/intel-device-plugin-operator          # chart 0.37.1 -> 0.37.3 via its OCIRepository; renders ONLY the operator image change
    - gpudeviceplugin/intel-gpu-plugin                  # cluster-scoped CR; spec.image 0.37.1 -> 0.37.3 (Helm-owned)
    - npudeviceplugin/intel-npu-plugin                  # cluster-scoped CR; spec.image 0.37.1 -> 0.37.3 (Helm-owned)
    - deployment/inteldeviceplugins-controller-manager  # operator image 0.37.1 -> 0.37.3
    - daemonset/intel-gpu-plugin-intel-gpu-plugin       # OPERATOR-owned. Rolls TWICE: phase A image only; phase B the 0.37.3
                                                        #   operator migrates volumes (/dev/dri,/sys/class/drm -> /dev at /host/dev)
                                                        #   and adds -prefix=/host. Hand delete ONLY as §3.5 contingency.
    - daemonset/intel-npu-plugin-intel-npu-plugin       # OPERATOR-owned; image roll only (phase A)
  shared:
    - igpu-i915                       # gpu.intel.com/i915 extended resource on all 3 nodes; every i915 consumer's
                                      #   (re)scheduling depends on it (frigate, wyoming-ov-0 = voice STT, immich x2,
                                      #   jellyfin, makemkv, memory-machine-app, plex, ci-runner GPU shards; live 2026-12-12)
    - npu                             # npu.intel.com/accel (frigate)
    - monitoring                      # §4.3 reads kube-state-metrics through Prometheus
    - kube-state-metrics              # 2026-12-14: ordering-only overlap (was a conflict)
depends_on: []
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  # flux-oci-chart-sources DROPPED 2026-12-21: its Stage 3 already migrated all three intel releases (live chartRef,
  # HelmRepository `intel` deleted); what it has left is falco only, which shares no object or layer with this plan.
  - helm-drift-detection              # (a) both change gpudeviceplugin/intel-gpu-plugin + its DS; (c) gates confounded
  - talos-power-tuning-ab             # (c) Gate 4.3 ab-works.py needs a stable intel-gpu-plugin + i915 allocatable
  - talos-linux-1.14.6                # (b) rolls all 3 nodes; i915 allocatable (§4.1/§4.3) + §4.6 unjudgeable
  - etcd-timeouts-5000-500            # (b)+(c) restarts etcd; phase B needs a stable leader lease; §2.00 etcd gate
  - flux-reconciler-impersonation     # (b) swaps Flux reconciler identity/RBAC under this plan's three HelmReleases
  # plan-refine 2026-12-19: dead ref(s) plex-1.43.6.11212 pruned
exclusive: false
security_ref: null
capability_change: true               # Phase B: the operator's 0.37.3 DaemonSet template mounts the host's WHOLE /dev
                                      # (read-only, recursiveReadOnly IfPossible) at /host/dev instead of /dev/dri +
                                      # /sys/class/drm. A broader host mount on a kube-system pod is a permission change.
                                      # GPU apps' user-visible behaviour is unchanged: no `mei` entry under the DRM card's
                                      # device dir on ANY node (`talosctl -n <ip> list /sys/class/drm/<card>/device/`,
                                      # re-read 2026-12-21: nuc14-01 card0, nuc14-02 card1, nuc14-03 card1; 66/67/67 output
                                      # lines, 0 matching `mei`, case-insensitive; control: `vendor`/`driver` match 5 on each),
                                      # so no extra /dev/mei* is injected into consumers.
rollback_class: git-revert            # reverse patch of the merge commits (§5); phase-B rollback additionally needs the operator-
                                      # owned DaemonSet deleted (§5.2). No data, no migration.
finding_refs: [F-27684f45, F-6d347377, F-e1714743]   # operator / gpu / npu version findings (sweep_findings re-read
                                      # 2026-12-12: titles "intel-device-plugin-{operator,gpu,npu}: chart 0.37.1 → 0.37.3
                                      # (patch)", last_seen 2026-12-10; carried over from the superseded intel-fleet-0.37.2).
status: vetted   # 2026-12-21 re-planned in place and re-reviewed; operator GO still required (HUMAN-GATED)
review: ready-for-go@2026-12-21   # plan-reviewer: ready once the 2.6 settle check was pasted in verbatim (done)
window: "sat-attended:2027-01-09"   # kept from the 2026-12-14 reslot (attended, operator GO required: HUMAN-GATED capability_change). Run order 01-09: app-template-5.4.0 FIRST, then intel-fleet. Re-vet before it runs.
premises:
  - id: operator-oci-tag-is-0.37.1
    why: "current: the operator OCIRepository pins 0.37.1. 0.37.3 means #773 was merged outside this plan (Step 0 or by hand): stop and run §4 as a health check instead."
    run: kubectl get ocirepository intel-device-plugins-operator -n kube-system -o jsonpath='{.spec.ref.tag}'
    expect_exact: "0.37.1"
  - id: gpu-oci-tag-is-0.37.1
    why: "Same for the gpu chart source (sets GpuDevicePlugin spec.image). Phase A depends on it moving BEFORE the operator."
    run: kubectl get ocirepository intel-device-plugins-gpu -n kube-system -o jsonpath='{.spec.ref.tag}'
    expect_exact: "0.37.1"
  - id: npu-oci-tag-is-0.37.1
    why: "Same for the npu chart source."
    run: kubectl get ocirepository intel-device-plugins-npu -n kube-system -o jsonpath='{.spec.ref.tag}'
    expect_exact: "0.37.1"
  - id: gpu-hr-source-is-chartref-oci
    why: "The steps edit ocirepository.yaml ref.tag + ref.digest. If the HR no longer points at its OCIRepository via chartRef, the PRs/sed no longer describe the change: re-plan."
    run: kubectl get helmrelease intel-device-plugin-gpu -n kube-system -o jsonpath='{.spec.chartRef.kind}/{.spec.chartRef.name}'
    expect_exact: "OCIRepository/intel-device-plugins-gpu"
  - id: operator-hr-deployed-0.37.1-oci
    why: "The §3.4/§5.2 revision-aware waits match status.history[0].chartVersion EXACTLY, which for an OCI chartRef is `<version>+<first 12 hex of the manifest digest>`. A bare `0.37.1` (pre-Stage-3 form) never matches again."
    run: kubectl get helmrelease intel-device-plugin-operator -n kube-system -o jsonpath='{.status.history[0].chartVersion}'
    expect_exact: "0.37.1+05627de4c164"
  - id: gpu-hr-deployed-0.37.1-oci
    why: "Same for gpu (§3.3/§5.1 waits)."
    run: kubectl get helmrelease intel-device-plugin-gpu -n kube-system -o jsonpath='{.status.history[0].chartVersion}'
    expect_exact: "0.37.1+35195c40cbae"
  - id: npu-hr-deployed-0.37.1-oci
    why: "Same for npu (§3.3/§5.1 waits)."
    run: kubectl get helmrelease intel-device-plugin-npu -n kube-system -o jsonpath='{.status.history[0].chartVersion}'
    expect_exact: "0.37.1+dbf5a01674bc"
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
# re-planned 2026-12-21: chartRef/OCIRepository shape; PRs #771-#773; chartVersion `+digest12` waits
---

# intel-fleet-0.37.3 — Intel device plugins operator / gpu / npu 0.37.1 -> 0.37.3

## 1. Summary & why held

### 1.1 Supersedes `intel-fleet-0.37.2`

This plan SUPERSEDES `runbooks/maintenance/plans/intel-fleet-0.37.2.md`. That plan applied 0.37.2 WITH a hand
`kubectl delete ds` workaround because the fixed release had images but no charts. The 0.37.3 charts are now
published (index.yaml 2026-12-04: `intel-device-plugins-{operator,gpu,npu}` 0.37.3, created 2026-12-02T06:21Z),
which turns the job into a different one: no mandatory DaemonSet delete, and a merge ORDER that avoids the broken
intermediate state. Per plans/README "superseding", its `finding_refs` and its `conflicts_with` set are carried
over here. `intel-fleet-0.37.2` already reads `status: superseded`, `superseded_by: intel-fleet-0.37.3` (re-read
2026-12-12). 0.37.2 must never be installed: it is the broken release.

### 1.2 What changes

Three Helm charts in `kube-system`, all 0.37.1 -> 0.37.3. Rendered with our values (`helm template`, both
versions, `--include-crds`, 2026-12-04), each chart's ONLY diff is one image tag:

| chart | rendered diff (0.37.1 -> 0.37.3) |
|---|---|
| intel-device-plugins-operator | `intel/intel-deviceplugin-operator:0.37.1` -> `:0.37.3` (CRDs identical; metrics Service still `targetPort: https`, so our post-render patch stays valid) |
| intel-device-plugins-gpu | GpuDevicePlugin `spec.image: intel/intel-gpu-plugin:0.37.1` -> `:0.37.3` |
| intel-device-plugins-npu | NpuDevicePlugin `spec.image: intel/intel-npu-plugin:0.37.1` -> `:0.37.3` |

**Chart source since 2026-12-20 (re-plan 2026-12-21).** flux-oci-chart-sources Stage 3 replaced the HTTP
HelmRepository `intel` with one digest-pinned `OCIRepository` per chart
(`kubernetes/apps/kube-system/intel-device-plugin/{app,gpu,vpu}/ocirepository.yaml`, `spec.ref.tag` + `spec.ref.digest`)
and the HRs now use `spec.chartRef`; `spec.chart.spec.version` no longer exists, so the bump is a 2-line tag+digest
edit per file. Re-rendered 2026-12-21 from `oci://ghcr.io/intel/helm-charts/intel-device-plugins-*` 0.37.1 vs
0.37.3 with our values (`helm template`, gpu `sharedDevNum: 5, nodeFeatureRule: false`; npu `nodeFeatureRule: false`;
operator `--include-crds`): the ONLY diff per chart is still the one image tag of the table above. (With default
values the gpu chart's NodeFeatureRule also changes, i915 -> i915|xe; our `nodeFeatureRule: false` renders none.)
Manifest digests (ghcr `HEAD /v2/.../manifests/<tag>`, 2026-12-21): operator 0.37.3 `sha256:1f5236fc94ef…`, gpu
`sha256:26ecbc786959…`, npu `sha256:7d26d6be738e…`; 0.37.1 operator `05627de4c164…`, gpu `35195c40cbae…`, npu
`dbf5a01674bc…` = the live pins. The Renovate PRs carry exactly these digests (§2.1).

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
  noted missing charts): "The charts are released now."
- **Issue #2430** (OPEN, 2026-12-12, read 2026-12-21): operator 0.37.3 with plugin 0.37.1 gives i915 allocatable 0
  (`Can't read sysfs folder: open /host/sys/class/drm`), the §1.3 trap seen on another cluster; the reporter's
  workaround is plugin 0.37.3. The maintainer plans no further 0.37 patch; the next minor release fixes it.
  **Rule: never revert the gpu plugin to 0.37.1 while the operator is 0.37.3** (§5.2 before §5.1, always).
- **Issue #2437** (OPEN, 2026-12-20, read 2026-12-21): the GPU plugin panics with `send on closed channel` after a
  kubelet restart. Reported on v0.36.0, where kubelet restarted the container and it registered again. The reporter
  expects it to be much rarer on 0.37.x (#2369, merged) but, from reading the code only, says i915 could then also stay
  unregistered until the pod is restarted. **Known residual risk**: this plan restarts no kubelet. After any
  later kubelet restart or node reboot, read §4.1; an `I915_ALLOC=0` node needs its gpu plugin pod restarted.

### 1.3 Why it was held, and the one remaining trap

Held by G3: release notes could not be verified at hold time. They now can (above): a single upstream fix for the
exact defect that bit us. The hold was therefore partly a false positive for 0.37.3 itself, BUT a naive merge
still has a transient trap, derived from the code:

- The gpu/npu HRs `dependsOn` the operator HR, so Renovate's "all three at once" lands the **operator first**. The
  0.37.3 operator then reconciles a CR still at `intel-gpu-plugin:0.37.1`: it migrates the mounts to `/host/dev`
  and adds `-prefix=/host`, and the 0.37.1 plugin applies `-prefix` to BOTH devfs and sysfs
  (`newDevicePlugin(prefix+sysFsRoot, prefix+devFsRoot, …)`, v0.37.1 gpu_plugin.go:871) -> `/host/sys/class/drm`
  does not exist -> the 0.37.1 plugin logs `Can't read sysfs folder` (v0.37.1 gpu_plugin.go:708; the same string
  sits at :735 in v0.37.3, both re-read from raw.githubusercontent.com 2026-12-12) -> 0 devices on each node it
  rolls, until the gpu HR follows.
- **This plan reverses the order.** Phase A moves the plugin images first under the 0.37.1 operator. The 0.37.1
  operator syncs image only, keeps the old mounts and adds no `-prefix`; the 0.37.3 plugin with an empty prefix
  scans `/dev/dri` + `/sys/class/drm` exactly like 0.37.1 did (`convertToHostPath` with prefix "" is identity). The
  0.37.1 webhook accepts the newer image (`validatePluginImage` checks `AtLeast(ImageMinVersion)`, which is
  `0.37.1` in both versions). Phase A is gated on its own (§4 gate A). Phase B then moves only the operator, whose
  `processVolumes` migrates the DS layout in ONE roll with the image already at 0.37.3.
- If `processVolumes` does not fire (fix doesn't work here), §3.5 applies the upstream-confirmed workaround from
  the 0.37.2 incident (delete the DS; the operator recreates it from its current template).

### 1.4 Repo corrections (report, not applied by this plan)

- `runbooks/auto-update-policy.yaml` now carries the deny rule `match: "*intel-device-plugin*"`, `lane: plan`
  (added by sweep d27eee11 on 2026-12-04; its reason names this plan and the order trap of §1.3; re-read
  2026-12-12). It holds the OCI PRs #771-#773 out of Step 0 too: `auto-update.py` `_match_anywhere` tries the glob
anywhere in the dep path, and `ghcr.io/intel/helm-charts/intel-device-plugins-*` contains `intel-device-plugin`
(re-read 2026-12-21). It holds them until this plan lands green; its own lift condition is "one chart
  bump lands green WITHOUT a manual DaemonSet recreate", so a run that needs §3.5 does NOT lift it. Lifting it is
  a separate policy commit after gate B, not a step of this plan.
- Memory `project_intel_device_plugin_operator_stale_ds` is CORRECTED (re-read 2026-12-12): it now says 0.37.2
  always passes `-prefix=/host` and keeps the old mounts, and flags its earlier wording as backwards. Nothing left
  to do.
- The pre-Stage-3 PRs #650-#652 were autoclosed by Renovate (CONFLICTING, 2026-12-21); do not reopen them.
- Before 2026-12-21 this plan's revision waits compared `history[0].chartVersion` to a bare `0.37.1`/`0.37.3`. Under
  an OCI chartRef Flux records `<version>+<digest12>` (live: `0.37.1+35195c40cbae`), so a bare `=0.37.1` wait now
  times out (measured 2026-12-21: rc=1) — the old §5 rollback blocks would have hung. Any other plan that waits on a
  bare chartVersion of a migrated release has the same latent defect.
- Open finding F-1ca1407c ("intel-device-plugins 0.37.2 has no auto-update deny rule", status `new`, last_seen
  2026-12-02) is STALE: the `*intel-device-plugin*` / `lane: plan` deny rule exists, added by commit `0f0ff5f53`
  (`git log -S'*intel-device-plugin*' -- runbooks/auto-update-policy.yaml`, 2026-12-12). Agent-authored findings
  never auto-close: close it with `runbooks/policy-cli.py finding close F-1ca1407c` citing `0f0ff5f53` (a DB
  write, outside this plan's read-only authoring run; not a window step).

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Abort on any FAIL.

**Shell state does not survive between the window agent's Bash calls.** Run every fenced block below as ONE call;
a variable one block sets (`P`, `R`, `GH_OK`, `free`, `ph`) is gone in the next. Values a later step or the
rollback needs (the merge SHAs of §3.2/§3.4) are written LITERALLY into the window record and pasted back as
quoted literals; no step reads a variable that an earlier call set.

2.00 etcd gate FIRST (mirrors flux-oci-chart-sources §2(0); deliberately NOT a premise, because it fails by
design while etcd stalls and plan-refine would flag that as `premise-fail`). Why it gates THIS plan: the operator
Deployment runs `--leader-elect` (lease `kube-system/d1c7b6d5.intel.com`); §3.4 needs the 0.37.3 operator to win
that lease within ~1 min and then hold it while `processVolumes()` rewrites the DaemonSet. Under the current stalls
every leader-elected controller misses renewals and exits (all Flux controllers together on 2026-12-09); an
operator that exits mid-migration leaves the DS half-rolled with no reconciler.
```bash
P='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1'
LEASE5XX=$(kubectl get --raw "$P/query?query=sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%2Ccode%3D~%225..%22%7D%5B6h%5D))%20or%20(0%20*%20sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%7D%5B6h%5D)))" | jq -r '.data.result[0].value[1]')
RULESTATE=$(kubectl get --raw "$P/rules?rule_name%5B%5D=EtcdLeaseRenewalErrorsHigh" | jq -r '.data.groups[].rules[].state')
echo "lease5xx_6h=$LEASE5XX rule=$RULESTATE"
python3 -c "import sys; v=sys.argv[1]; print('PASS lease5xx' if v not in ('','null') and float(v) < 500 else 'FAIL lease5xx='+v)" "$LEASE5XX"
test "$RULESTATE" = inactive && echo "PASS alert-inactive" || echo "FAIL alert-state=[$RULESTATE]"
```
PASS = both lines print PASS (lease 5xx over 6h below 500, the expression of `EtcdLeaseRenewalErrorsHigh` in
`kubernetes/apps/monitoring/kube-prometheus-stack/app/etcd-alerts.yaml`, AND that rule `inactive`). Either FAIL =
do not start; record both printed values in the window record ("deferred: etcd gate <value> <state>") and defer.
Do not relax the threshold. Re-run it immediately before §3.4 (see there).
Shown to fail (live, 2026-12-12 ~16:30Z): `lease5xx_6h=1227.73 rule=firing` -> `FAIL lease5xx=1227.73…` and
`FAIL alert-state=[firing]`. Controls of the python line: `12.5` -> `PASS lease5xx`; `null` (metric absent) ->
`FAIL lease5xx=null`. **This plan cannot run while etcd stalls as it does today.**

2.0 Premises:
```bash
.venv/bin/python3 runbooks/plan-premises.py intel-fleet-0.37.3 --require-premises
```
PASS = every premise PASS, no `REFUSED`.

2.1 The three PRs still carry exactly the planned change (network; not premise-able). The `gh` token is shared
(5000/h) and ran out on 2026-12-12 (HTTP 403 at 16:00Z; `remaining` read `0` at ~16:30Z). Check the quota first —
the `rate_limit` endpoint itself costs nothing:
```bash
R=$(gh api rate_limit --jq .resources.core.remaining 2>/dev/null)
test -n "$R" && test "$R" -ge 50 && { GH_OK=1; echo "PASS gh-quota=$R"; } || { GH_OK=0; echo "FAIL gh-quota=[$R] -> sed route"; }
```
Shown to fail: live 2026-12-12 `R=0` -> `FAIL gh-quota=[0] -> sed route`; empty (gh error) -> `FAIL gh-quota=[]`;
control `R=4000` -> `PASS gh-quota=4000`. Record the printed line in the window record; `GH_OK` itself does not
survive this call, so §3.2/§3.4 re-run the quota check inside the merge block. With `GH_OK=0`: skip the loop below,
do NOT call `gh pr merge` in §3.2/§3.4, use the dry-tested sed fallbacks there (they pin exactly 0.37.3 + the §2.2
digests and do not depend on the PRs), and close #771-#773 later once quota is back (`gh pr close <n> --comment
"applied by plan intel-fleet-0.37.3"`; Renovate would otherwise close them as already-up-to-date on its next run).
With `GH_OK=1`:
```bash
for p in 771 772 773; do
  gh pr view $p --json number,state,mergeable,mergeStateStatus,files --jq '"\(.number) \(.state) \(.mergeable) \(.mergeStateStatus) \([.files[].path]|join(","))"'
  gh pr diff $p | grep '^[-+] '
done
```
PASS (read 2026-12-21: OPEN, checks SUCCESS; mergeable still `UNKNOWN` minutes after creation, so require it at run
time) = each `OPEN MERGEABLE CLEAN`, one file each (#771 `gpu/`, #772 `vpu/`, #773 `app/` `ocirepository.yaml`), diff
exactly four lines `-    tag: "0.37.1"` / `-    digest: sha256:<0.37.1 digest>` / `+    tag: "0.37.3"` /
`+    digest: sha256:<0.37.3 digest of §2.2>`. Dry-tested 2026-12-21: each PR's `^[-+] ` lines are byte-identical to
the §3.2/§3.4 sed result on a scratch copy. If Renovate has retargeted a PR (e.g. 0.37.4), its digest differs from
§2.2, or a PR is closed: do NOT merge it; use the §3.2/§3.4 fallback sed (pins exactly 0.37.3 + §2.2 digests) and
close the PRs after. If a PR shows a version other than 0.37.3, re-read upstream notes for that version first
(re-plan).

2.2 Chart digests (the OCIRepository trust anchor: tag AND digest re-derived from the registry, never from the
PR alone) + images published:
```bash
for c in operator:1f5236fc94efa86c3f01ccb5be01760d04ef21ebb935b882e4185c191042468d gpu:26ecbc786959eb0de8f969f09dda1a3fcd2f00e1bb594e3f6953298a1a62cf8f npu:7d26d6be738e85eeb22c9709ed28a228f9694f0ad018a6aa53b4c77b16d6171f; do
  n=${c%%:*}; want=sha256:${c#*:}
  tok=$(curl -s "https://ghcr.io/token?scope=repository:intel/helm-charts/intel-device-plugins-$n:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin).get("token",""))')
  got=$(curl -sI -H "Authorization: Bearer $tok" -H "Accept: application/vnd.oci.image.manifest.v1+json" "https://ghcr.io/v2/intel/helm-charts/intel-device-plugins-$n/manifests/0.37.3" | tr -d '\r' | awk 'tolower($1)=="docker-content-digest:"{print $2}')
  test "$got" = "$want" && echo "PASS chart $n $got" || echo "FAIL chart $n got=[$got] want=[$want]"
done
for i in intel-deviceplugin-operator intel-gpu-plugin intel-npu-plugin; do curl -s https://hub.docker.com/v2/repositories/intel/$i/tags/0.37.3 | python3 -c "import sys,json;d=json.load(sys.stdin);print('$i',d.get('name'),d.get('digest'))"; done
```
PASS = three `PASS chart …` lines; each image prints `0.37.3 sha256:…` (not `None`). The digest read was run live
2026-12-21 and returned exactly the three wanted values (and the 0.37.1 reads returned the three live pins); a
moved tag or a token/HTTP error prints `FAIL chart <n> got=[…]` (empty `got` on error). FAIL = abort: a re-pushed
tag is exactly what the digest pin exists to catch.

2.3 Flux healthy:
```bash
flux get helmreleases -n kube-system | grep -i intel
flux get kustomizations -n kube-system | grep -i intel
```
PASS = 3 HRs Ready `True` at revision `0.37.1+05627de4c164` (operator), `0.37.1+35195c40cbae` (gpu),
`0.37.1+dbf5a01674bc` (npu); 3 Kustomizations `True`; `kubectl get ocirepository -n kube-system | grep intel` 3x
`True`. Any `False`/`Unknown` = abort. Known, NOT a FAIL (2026-12-21): the gpu HR reports `Drifted=True`
("GpuDevicePlugin/intel-gpu-plugin changed (1 additions…)", the operator defaulting a field); drift detection is
not enabled on these HRs, so Helm does not correct it and it does not affect the upgrade.

2.4 Plugin registration baseline per node (§4 compares against this):
```bash
for p in $(kubectl get pod -n kube-system -l app=intel-gpu-plugin -o name); do
  echo "== $p $(kubectl get $p -n kube-system -o jsonpath='{.spec.nodeName} {.spec.containers[0].image}')"
  kubectl logs -n kube-system $p | grep -i -e "resources found" -e "registered"
done
```
PASS (measured 2026-12-04) = per pod: `GPU scan update: 0->5 'i915' resources found`, `0->1 'monitoring'
resources found`, `Device plugin for i915 registered`, `Device plugin for monitoring registered`.

2.5 GPU consumers + restart counts, save for §4.6. The i915 consumer set now includes ephemeral `ci-runner` GPU Job
pods (`tnb-e2e-gpu-*`, `tnb-responsive-gpu-*`; 17 listed at ~17:05 CET 2026-12-12, Job-name timestamps spanning ~30 min) whose
churn would make any diff fail and whose `Init` phase reads `Pending`. So the snapshot keeps only long-running
consumers (owner ReplicaSet/StatefulSet, namespace not `ci-runner`, phase not Succeeded/Failed), and the abort
condition is a Pending i915/npu pod OUTSIDE `ci-runner` (Job pods included there, e.g. memory-machine-sort):
```bash
cat > /tmp/intel-consumers.py <<'EOF'
import json, sys
snap, pend = [], []
for p in json.load(sys.stdin)['items']:
    m, s, st = p['metadata'], p['spec'], p['status']
    cs = s['containers'] + s.get('initContainers', [])
    if not any('intel.com' in k for c in cs for k in ((c.get('resources') or {}).get('limits') or {})):
        continue
    if m['namespace'] == 'ci-runner' or st.get('phase') in ('Succeeded', 'Failed'):
        continue
    if st.get('phase') == 'Pending':
        pend.append('%s/%s' % (m['namespace'], m['name']))
    if not any(o['kind'] in ('ReplicaSet', 'StatefulSet') for o in m.get('ownerReferences', [])):
        continue
    rc = sum(c.get('restartCount', 0) for c in st.get('containerStatuses', []))
    snap.append('%s %s %s %s restarts=%d' % (m['namespace'], m['name'], s.get('nodeName'), st.get('phase'), rc))
print('\n'.join(sorted(snap)))
print('PENDING-OUTSIDE-CI: ' + (' '.join(sorted(pend)) if pend else 'none'))
EOF
kubectl get pods -A -o json | python3 /tmp/intel-consumers.py | tee /tmp/intel-consumers-before.txt
```
Expected (live 2026-12-12 ~17:00 CET), 8 lines + `PENDING-OUTSIDE-CI: none`:
nuc14-01 `plex-plex-media-server-0`; nuc14-02 `frigate-…` (i915 + npu), `wyoming-ov-0` (voice STT, OpenVINO on
i915, i915 on its `prepare` init container and `app` container; DO NOT TOUCH: never exec into it, never restart
it), `makemkv-…`; nuc14-03 `immich-machine-learning-…`, `immich-server-…`, `jellyfin-…`, `memory-machine-app-…`; all
`Running`. Placement drifts (descheduler, reboots): record what is live, not this list.
ABORT = the last line is anything other than `PENDING-OUTSIDE-CI: none`.
Shown to discriminate (fixture built from the live 2026-12-12 pod list): an added `ci-runner` pod in phase
`Pending` (the `Init:0/1` shape seen live today on `tnb-e2e-gpu-3f7d069-…-84r7t`) is ignored ->
`PENDING-OUTSIDE-CI: none`; an added unbound `media/plex-plex-media-server-1` in `Pending` prints
`PENDING-OUTSIDE-CI: media/plex-plex-media-server-1` -> abort. The old unfiltered snippet aborted on the CI pod.

2.5b Per-node `/dev/dri` baseline (informational; §4.4/§4.5 do NOT compare card names, see there). Live 2026-12-21
(`talosctl -n <ip> list /dev/dri`): nuc14-01 `by-path card0 renderD128`, nuc14-02 `by-path card1 renderD128` (it was
`card0` on 2026-12-12), nuc14-03 `by-path card1 renderD128`. The DRM card index is per-node kernel enumeration and can
change between boots, not a defect; any card
name is acceptable as long as one `card<N>` and `renderD128` are present.

2.5c Free i915 shares per node (allocatable minus the i915 requests of non-terminated pods bound to the node, the
scheduler's per-pod rule: max(sum of containers + restartable init containers, largest plain init container)).
§4.4 uses it; write it now and record the pre-state:
```bash
cat > /tmp/intel-free.py <<'EOF'
import json, sys
R = 'gpu.intel.com/i915'
def q(c):
    r = c.get('resources') or {}
    return int((r.get('requests') or {}).get(R) or (r.get('limits') or {}).get(R) or 0)
nodes = json.load(open(sys.argv[1]))['items']
pods = json.load(open(sys.argv[2]))['items']
used = {}
for p in pods:
    if p['status'].get('phase') in ('Succeeded', 'Failed'):
        continue
    n = p['spec'].get('nodeName')
    if not n:
        continue
    s = p['spec']
    side = sum(q(c) for c in s.get('initContainers', []) if c.get('restartPolicy') == 'Always')
    plain = max([q(c) for c in s.get('initContainers', []) if c.get('restartPolicy') != 'Always'] or [0])
    used[n] = used.get(n, 0) + max(sum(q(c) for c in s['containers']) + side, plain)
for nd in nodes:
    n = nd['metadata']['name']
    a = int(nd['status'].get('allocatable', {}).get(R) or 0)
    print(n, a - used.get(n, 0), 'alloc=%d used=%d' % (a, used.get(n, 0)))
EOF
kubectl get nodes -o json > /tmp/intel-nodes.json && kubectl get pods -A -o json > /tmp/intel-pods.json && python3 /tmp/intel-free.py /tmp/intel-nodes.json /tmp/intel-pods.json
```
Verified 2026-12-12 ~17:05 CET against `kubectl describe node` "Allocated resources" (i915 requests 2/3/4): printed
`k8s-nuc14-01 3 alloc=5 used=2`, `k8s-nuc14-02 2 alloc=5 used=3`, `k8s-nuc14-03 1 alloc=5 used=4`. Known-bad
fixture (3 extra Running i915 pods on nuc14-01, a bound Pending pod and a Succeeded pod on nuc14-02, nuc14-03
allocatable zeroed): printed `0`, `1` (Pending counted, Succeeded not), `-4`.

2.6 Timing: `media/memory-machine-sort` CronJob (requests i915) runs `30 2 * * *` Europe/Berlin;
`kube-system/descheduler` runs `0 4 * * *` (UTC). Not a nightly plan (capability_change), so the clash is only
relevant if run off-schedule. Step 0 auto-updates of any i915 consumer (jellyfin, plex, immich, frigate, makemkv,
memory-machine, wyoming-ov) must have fully settled before §3.2 and before the §2.5 snapshot is taken. The same holds
for **app-template-5.4.0, which runs FIRST in this window**: all of its batches and its voice-link gate must be
finished (or rolled back), the settle check below must print `PASS hr-settled`, and §2.5 must print
`PENDING-OUTSIDE-CI: none`. Only then take the §2.5 snapshot; a snapshot taken mid-roll false-FAILs §4.6. ci-runner
GPU shards (ci-low priority, never preempt, preempted by production) may run throughout; they are filtered out of
§2.5/§4.6 and accounted for by §4.4's free-share wait.

Settle check (a release mid-upgrade reads `Ready=Unknown`, which `--status-selector ready=false` never lists):
```bash
cat > /tmp/intel-hr-settled.py <<'EOF'
import json, sys
it = json.load(sys.stdin)['items']
bad = []
for h in it:
    st = h.get('status', {})
    r = [c['status'] for c in st.get('conditions', []) if c['type'] == 'Ready']
    if h['spec'].get('suspend'): continue
    if r != ['True'] or st.get('observedGeneration') != h['metadata']['generation']:
        bad.append('%s/%s ready=%s' % (h['metadata']['namespace'], h['metadata']['name'], r))
print('PASS hr-settled n=%d' % len(it) if it and not bad else 'FAIL hr n=%d %s' % (len(it), bad))
EOF
kubectl get hr -A -o json | python3 /tmp/intel-hr-settled.py
```

2.7 Write the merge-SHA checker that §3.2/§3.4 (record) and §5 (rollback) use. It proves a pasted SHA is a real
commit that touches exactly the named ocirepository.yaml files and moves each to `tag: "0.37.3"` AND that chart's
§2.2 digest:
```bash
cat > /tmp/intel-sha-check.sh <<'EOF'
s=$1; shift
B=kubernetes/apps/kube-system/intel-device-plugin
dg() { case $1 in app) echo 1f5236fc94efa86c3f01ccb5be01760d04ef21ebb935b882e4185c191042468d;; gpu) echo 26ecbc786959eb0de8f969f09dda1a3fcd2f00e1bb594e3f6953298a1a62cf8f;; vpu) echo 7d26d6be738e85eeb22c9709ed28a228f9694f0ad018a6aa53b4c77b16d6171f;; esac; }
r=$(git rev-parse --verify -q "$s^{commit}")
want=$(for d in "$@"; do echo $B/$d/ocirepository.yaml; done | sort | paste -sd ' ' -)
got=$(test -n "$r" && git show --format= --name-only "$r" | sort | paste -sd ' ' -)
n=0; for d in "$@"; do test -n "$r" && git show --format= "$r" -- $B/$d/ocirepository.yaml | grep -qx '+    tag: "0.37.3"' && git show --format= "$r" -- $B/$d/ocirepository.yaml | grep -qx "+    digest: sha256:$(dg $d)" && n=$((n+1)); done
if [ -n "$r" ] && [ "$got" = "$want" ] && [ "$n" = "$#" ]; then echo "PASS sha $r"; else echo "ABORT-no-sha [$s] files=[$got] bumps=[$n]"; fi
EOF
```
Usage: `sh /tmp/intel-sha-check.sh <sha> gpu vpu` (sed phase A), `… <sha> gpu` / `… <sha> vpu` (gh phase A),
`… <sha> app` (phase B). Run from the repo root. Dry-tested 2026-12-21 in a scratch git repo holding the three
current ocirepository.yaml files, with the §3.2 (gpu+vpu) and §3.4 (app) sed commits: PASS on the phase-A commit
(`gpu vpu`) and the phase-B commit (`app`). Shown to fail (each prints `ABORT-no-sha […]`): empty SHA; the
unsubstituted placeholder `PASTE_SHA_A`; the base commit (3 files, 0 bumps); the phase-A SHA checked as `gpu` only
(files mismatch); the phase-B SHA checked as `gpu vpu`; a tag-only commit (`tag: "0.37.3"` without the digest:
`bumps=[0]`). A plain `test -n "<sha>"` would PASS the unsubstituted placeholder, which is why the checker resolves
the commit and its contents instead.

## 3. Steps

Executed by cberg-agent on behalf of the maintenance-window-agent. Two phases, each its own merge + gate. The ONLY
possible direct cluster mutation is the §3.5 contingency delete of an operator-owned DaemonSet (not Flux/Helm-
managed: ownerRef GpuDevicePlugin), the upstream-confirmed workaround; it runs only if gate B fails its migration
check.

3.1 Sync (its own call, like every pull in this plan):
```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase --autostash || echo "PULL-FAILED: PRs may be merged, check gh pr view"
```
**Pull rules (shared checkout, all of §3 and §5).** Other sessions leave dirty and staged files here; a plain
`git pull --rebase` refuses to run on them, `--autostash` carries them across. Known side effect: files another
session had staged come back unstaged, content intact.
- `PULL-FAILED` says nothing about a merge: the PRs may be merged and Flux may already be deploying them. Do not
  commit, revert or push until a re-run of the pull is clean. If `git status` shows a rebase in progress from this
  pull, `git rebase --abort` first.
- `Applying autostash resulted in conflicts` (git still exits 0): the other session's changes are safe in
  `git stash list`. Do not drop that stash; name it in the window record.
  `git commit --only` still works meanwhile, but the next pull fails until the owner resolves the `UU` file.
- A rejected `git push`: re-run the pull above, then `git push` again.
- **Never conclude "a merge did not land" from local git.** Require `gh pr view <n> --json state,mergeCommit`:
  `MERGED` = it landed and `mergeCommit.oid` is the SHA; only `OPEN`/`CLOSED` = it did not. If `gh` itself fails
  (quota), use `git fetch origin && git log -1 --format='%H %s' origin/main -- <file>`.

3.2 PHASE A — plugin images first (gpu + npu), operator stays 0.37.1. **Do not touch #773 yet.** Pick ONE path;
write the path taken (`phaseA=gh` or `phaseA=sed`) into the window record.

gh path. The quota check is re-run INSIDE this block, because `GH_OK` from §2.1 is gone; on FAIL it merges nothing
and you take the sed path:
```bash
R=$(gh api rate_limit --jq .resources.core.remaining 2>/dev/null)
if test -n "$R" && test "$R" -ge 50; then
  gh pr merge 771 --squash --delete-branch && gh pr merge 772 --squash --delete-branch || echo "MERGE-FAILED: go by the PR lines below"
  git pull --rebase --autostash || echo "PULL-FAILED: PRs may be merged, check gh pr view"
  for p in 771 772; do gh pr view $p --json number,state,mergeCommit --jq '"PR \(.number) \(.state) \(.mergeCommit.oid // "-")"'; done
else echo "FAIL gh-quota=[$R] -> sed path below"; fi
```
(The `if` was run with `R=0`, `R=` and `R=4000`: the first two print `FAIL gh-quota=[…] -> sed path below`, the
third takes the merge branch.) The two `PR …` lines decide what landed: both `MERGED` = go on (after `PULL-FAILED`,
first get a clean pull, §3.1); #771 `MERGED` and #772 `OPEN` = the partial case below; both `OPEN` = nothing landed,
STOP. After both merges and a clean pull, record the two SHAs. Path-limited `git log` rather
than `git log -2`, because other sessions push to `main` concurrently and the two squash commits need not be the
newest two:
```bash
git log -1 --format='SHA_GPU=%H %s' -- kubernetes/apps/kube-system/intel-device-plugin/gpu/ocirepository.yaml
git log -1 --format='SHA_NPU=%H %s' -- kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml
```
PASS = the subjects read `fix(container): update ghcr.io/intel/helm-charts/intel-device-plugins-gpu ( 0.37.1 → 0.37.3 ) (#771)`
and `… -npu ( 0.37.1 → 0.37.3 ) (#772)`. Without a PASS (e.g. the 2026-12-20 Stage 3 commit `9925a20d2` / `5898814cd`
still prints), run `gh pr view 771 --json state,mergeCommit` and the same for 772 before concluding anything: `MERGED` =
the local checkout is stale, pull again (§3.1); only `OPEN`/`CLOSED` = phase A did not land, STOP. Then check each SHA with the §2.7 checker (paste the 40-hex
literals): `sh /tmp/intel-sha-check.sh '<SHA_GPU>' gpu` and `sh /tmp/intel-sha-check.sh '<SHA_NPU>' vpu` must
each print `PASS sha …`. **Write both full 40-hex SHAs LITERALLY into the window record** (`SHA_GPU=…`,
`SHA_NPU=…`); §5.1 pastes them back.

Partial gh merge (#771 merged, #772 failed: conflict, quota exhausted mid-block, API error). Confirm it first:
`gh pr view 771 --json state,mergeCommit` = `MERGED`, `gh pr view 772 --json state,mergeCommit` = `OPEN`. The `&&` chain
means the reverse case cannot occur. gpu/ is then already 0.37.3 on `main` (safe on its own under the 0.37.1
operator), so only vpu/ is left. Do not ABORT and do not re-run the gh block. Pull as its own call:
```bash
git pull --rebase --autostash || echo "PULL-FAILED: PRs may be merged, check gh pr view"
```
Only after a clean pull (§3.1 rules):
```bash
git log -1 --format='SHA_GPU=%H %s' -- kubernetes/apps/kube-system/intel-device-plugin/gpu/ocirepository.yaml   # must be the (#771) subject
sed -i '' -e 's/^    tag: "0\.37\.1"$/    tag: "0.37.3"/' -e 's/^    digest: sha256:dbf5a01674bcd9f914bb5db2e9d5a6aa15329869c476e1acf935f964eb0200a8$/    digest: sha256:7d26d6be738e85eeb22c9709ed28a228f9694f0ad018a6aa53b4c77b16d6171f/' kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml
printf 'fix(intel-device-plugins): npu 0.37.1 -> 0.37.3 (phase A, sed after #771, plan intel-fleet-0.37.3)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/intel-a2-msg.txt
git commit --only kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml -F /tmp/intel-a2-msg.txt
git log -1 --format=%s ; git show --stat HEAD     # subject is ours, exactly 1 file (vpu/)
git push
```
After the push succeeded: `git log -1 --format='SHA_NPU=%H %s' -- kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml`,
then `sh /tmp/intel-sha-check.sh '<SHA_GPU>' gpu` and `sh /tmp/intel-sha-check.sh '<SHA_NPU>' vpu` must each print
`PASS sha …` — `vpu` alone, NOT `gpu vpu` (the sed commit touches only vpu/; `gpu vpu` prints `ABORT-no-sha`).
Record `phaseA=gh+sed`, `SHA_GPU=…` (the #771 squash) and `SHA_NPU=…` (the sed commit) LITERALLY; §5.1 then uses
the **gh** rollback block unchanged (it checks `"$SHA_NPU" vpu` and `"$SHA_GPU" gpu`). Close #772 later with the
§2.1 comment. The vpu-only sed is the vpu half of the phase-A sed below (dry-tested 2026-12-21: 1 file, 2 lines
changed, identical to #772's diff); checker `<SHA_NPU> vpu` PASS, `<SHA_NPU> gpu vpu` prints `ABORT-no-sha`.

sed path (if the gh block printed FAIL, or §2.1 failed; dry-tested 2026-12-21 on scratch copies of the current
files with BSD sed: each of gpu/, vpu/, app/ changes exactly the two lines `-    tag: "0.37.1"` /
`-    digest: sha256:<old>` -> `+    tag: "0.37.3"` / `+    digest: sha256:<new>`, byte-identical to #771/#772/#773):
```bash
sed -i '' -e 's/^    tag: "0\.37\.1"$/    tag: "0.37.3"/' -e 's/^    digest: sha256:35195c40cbae8991d82ed16c0df85414f387a777240e220d61b3f294b6b1eed6$/    digest: sha256:26ecbc786959eb0de8f969f09dda1a3fcd2f00e1bb594e3f6953298a1a62cf8f/' \
  kubernetes/apps/kube-system/intel-device-plugin/gpu/ocirepository.yaml
sed -i '' -e 's/^    tag: "0\.37\.1"$/    tag: "0.37.3"/' -e 's/^    digest: sha256:dbf5a01674bcd9f914bb5db2e9d5a6aa15329869c476e1acf935f964eb0200a8$/    digest: sha256:7d26d6be738e85eeb22c9709ed28a228f9694f0ad018a6aa53b4c77b16d6171f/' \
  kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml
git diff --stat -- kubernetes/apps/kube-system/intel-device-plugin/    # exactly 2 files, 4 insertions(+), 4 deletions(-)
printf 'fix(intel-device-plugins): gpu+npu 0.37.1 -> 0.37.3 (phase A, plan intel-fleet-0.37.3)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/intel-a-msg.txt
git commit --only kubernetes/apps/kube-system/intel-device-plugin/gpu/ocirepository.yaml \
  kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml -F /tmp/intel-a-msg.txt
git log -1 --format=%s ; git show --stat HEAD     # subject is ours, exactly 2 files
git push
```
Only AFTER the push succeeded (a rejected push followed by `git pull --rebase --autostash` rewrites the SHA), record it:
```bash
git rev-parse HEAD
git log -1 --format='SHA_A=%H %s' -- kubernetes/apps/kube-system/intel-device-plugin/gpu/ocirepository.yaml
```
PASS = both print the same SHA and the subject is the phase-A subject above; then
`sh /tmp/intel-sha-check.sh '<SHA_A>' gpu vpu` prints `PASS sha …` (one commit, 2 files, 2 tag+digest bumps).
**Write `SHA_A=<40 hex>` LITERALLY into the window record**; §5.1 pastes it back. Later steps never read
`$SHA_*` from the shell: they substitute the recorded literals.

3.3 Wait for phase A to be live, then run **gate A (§4.1, §4.2 and §4.4 with the phase-A expectations)**.
The waits are revision-aware: both HRs are `Ready=True` at 0.37.1 BEFORE the merge, so a bare
`--for=condition=Ready` returns immediately on the old revision, and a bare `rollout status` green-lights the old
DS generation. Each `kubectl wait --for=jsonpath` below waits for the NEW value first, and every command exits
non-zero on timeout, so run them as one `&&` chain:
```bash
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=jsonpath='{.status.history[0].chartVersion}'=0.37.3+26ecbc786959 --timeout=10m &&
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=jsonpath='{.status.history[0].chartVersion}'=0.37.3+7d26d6be738e --timeout=10m &&
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=condition=Ready --timeout=10m &&
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=condition=Ready --timeout=10m &&
kubectl wait ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --for=jsonpath='{.spec.template.spec.containers[0].image}'=intel/intel-gpu-plugin:0.37.3 --timeout=5m &&
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m &&
kubectl wait ds/intel-npu-plugin-intel-npu-plugin -n kube-system --for=jsonpath='{.spec.template.spec.containers[0].image}'=intel/intel-npu-plugin:0.37.3 --timeout=5m &&
kubectl rollout status ds/intel-npu-plugin-intel-npu-plugin -n kube-system --timeout=5m &&
echo "PHASE-A-LIVE" || echo "FAIL phase-A not live (see the timed-out wait above)"
flux get hr -n kube-system | grep intel        # gpu + npu: "0.37.3+<digest12>"; operator: "0.37.1+05627de4c164"
kubectl get gpudeviceplugin intel-gpu-plugin -o jsonpath='{.spec.image}{"\n"}'          # intel/intel-gpu-plugin:0.37.3
kubectl get npudeviceplugin intel-npu-plugin -o jsonpath='{.spec.image}{"\n"}'          # intel/intel-npu-plugin:0.37.3
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}{.spec.template.spec.volumes[*].hostPath.path}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
```
`.status.history[0]` is the NEWEST Helm release (read live 2026-12-21: gpu `10 0.37.1+35195c40cbae deployed`, then
`9 0.37.1 superseded`; operator `24 0.37.1+05627de4c164`, `23 0.37.1`; npu `8 0.37.1+dbf5a01674bc`), so the
chartVersion wait tracks the revision, and the Ready wait after it is then about that revision. Under the OCI
chartRef the value is `<version>+<first 12 hex of the chart manifest digest>`, so the wait names the exact §2.2
digest: a re-pushed tag never satisfies it. Shown to discriminate (live 2026-12-21, all at 0.37.1, `--timeout=5s`):
`=0.37.1+35195c40cbae` printed `condition met` rc=0; `=0.37.3+26ecbc786959` and the bare `=0.37.1` both printed
`error: timed out waiting for the condition on helmreleases/intel-device-plugin-gpu` rc=1. The DS image waits
were shown to discriminate on 2026-12-12 (`0.37.3` timed out rc=1, `0.37.1` `condition met`).
Phase-A PASS = `PHASE-A-LIVE`, HR status names chart `0.37.3+<digest12>`, DS image `intel/intel-gpu-plugin:0.37.3`, volumes
STILL `/dev/dri /sys/class/drm /var/lib/kubelet/device-plugins /var/run/cdi`, args STILL without `-prefix`, then
§4.1 (5 5 5 / 1 1 1), §4.2 (`0->5 'i915' resources found` on 3 pods at 0.37.3) and §4.4 (one `PASS probe-NN` per
node). `FAIL phase-A not live` = gate A FAIL.
Allocatable may dip per node for ~30 s during the roll (maxUnavailable 1); poll §4.1 for up to 5 min before
calling it. Why §4.4 belongs to gate A: phase A swaps the plugin binary that serves `Allocate` for every NEW GPU
pod, and the gate-A state can become the resting state for weeks (§3.4 etcd deferral, §5.2 return point); §4.1/§4.2
prove registration, not that a pod can actually get a device. §4.4's INCONCLUSIVE rule applies unchanged, except
the operator's choice there is keep or §5.1 (not §5.2).
Gate A FAIL -> §5.1 (revert phase A only; no DS delete needed, the layout never changed). Do NOT proceed to B.

3.4 PHASE B — operator. FIRST re-run the §2.00 etcd gate. Either line FAIL -> do NOT start phase B: stop here
with phase A in place (gate A proved that state healthy and §5.2 already treats it as a valid resting state;
#773 stays open and the deny rule keeps holding it), record both values, run §4.1/§4.2/§4.4/§4.5/§4.6 as the
close-out (§4.4 so the resting state has had `Allocate` exercised on every node through the 0.37.3 plugin; skip it
only if gate A's §4.4 printed three `PASS probe-NN` lines less than 30 min earlier), and re-slot phase B for a
later attended window. Then ONE path (record `phaseB=gh` or `phaseB=sed`).
gh path, quota re-checked inside the block (`GH_OK` does not survive):
```bash
R=$(gh api rate_limit --jq .resources.core.remaining 2>/dev/null)
if test -n "$R" && test "$R" -ge 50; then
  gh pr merge 773 --squash --delete-branch || echo "MERGE-FAILED: go by the PR line below"
  git pull --rebase --autostash || echo "PULL-FAILED: PRs may be merged, check gh pr view"
  gh pr view 773 --json number,state,mergeCommit --jq '"PR \(.number) \(.state) \(.mergeCommit.oid // "-")"'
else echo "FAIL gh-quota=[$R] -> sed path below"; fi
```
`PR 773 MERGED …` = phase B landed, whatever the other lines say (after `PULL-FAILED`, get a clean pull, §3.1). Only
`OPEN` = it did not land.
sed path (dry-run 2026-12-21 in a scratch repo: 1 file, 2 lines, identical to #773's diff):
```bash
sed -i '' -e 's/^    tag: "0\.37\.1"$/    tag: "0.37.3"/' -e 's/^    digest: sha256:05627de4c164df42f32f4829d6f3003d64ab5492b16c73deadcf89fd05d04acf$/    digest: sha256:1f5236fc94efa86c3f01ccb5be01760d04ef21ebb935b882e4185c191042468d/' kubernetes/apps/kube-system/intel-device-plugin/app/ocirepository.yaml
printf 'fix(intel-device-plugins): operator 0.37.1 -> 0.37.3 (phase B, plan intel-fleet-0.37.3)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/intel-b-msg.txt
git commit --only kubernetes/apps/kube-system/intel-device-plugin/app/ocirepository.yaml -F /tmp/intel-b-msg.txt
git log -1 --format=%s ; git show --stat HEAD     # subject is ours, exactly 1 file
git push
```
In BOTH paths, after the merge+pull or after the successful push, record the SHA:
```bash
git rev-parse HEAD
git log -1 --format='SHA_OP=%H %s' -- kubernetes/apps/kube-system/intel-device-plugin/app/ocirepository.yaml
```
PASS = subject `fix(container): update ghcr.io/intel/helm-charts/intel-device-plugins-operator ( 0.37.1 → 0.37.3 ) (#773)` (gh) or the phase-B
subject above (sed), and `sh /tmp/intel-sha-check.sh '<SHA_OP>' app` prints `PASS sha …`. The path-limited line is
authoritative: on the gh path a concurrent push can make `HEAD` someone else's commit. **Write `SHA_OP=<40 hex>`
LITERALLY into the window record**; §5.2 pastes it back.
Revision-aware waits (the operator HR is `Ready=True` at 0.37.1 and the Deployment's old generation passes
`rollout status`, so without these the 3-minute volume loop below can start before the 0.37.3 operator exists and
time out on Flux latency alone, sending the run to §3.5). The loop starts ONLY after `OPERATOR-0.37.3-LIVE`:
```bash
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=jsonpath='{.status.history[0].chartVersion}'=0.37.3+1f5236fc94ef --timeout=10m &&
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=condition=Ready --timeout=10m &&
kubectl wait deploy/inteldeviceplugins-controller-manager -n kube-system --for=jsonpath='{.spec.template.spec.containers[0].image}'=intel/intel-deviceplugin-operator:0.37.3 --timeout=10m &&
kubectl rollout status deploy/inteldeviceplugins-controller-manager -n kube-system --timeout=5m &&
echo "OPERATOR-0.37.3-LIVE" || echo "FAIL operator 0.37.3 not live (see the timed-out wait above)"
```
Shown to discriminate: the Deployment image wait (live 2026-12-12, operator at 0.37.1) with `0.37.3` and
`--timeout=5s` timed out rc=1, with `0.37.1` printed `condition met` rc=0; the chartVersion wait (live 2026-12-21)
`=0.37.1+05627de4c164` printed `condition met` rc=0, so `=0.37.3+1f5236fc94ef` holds until the new revision exists. The
Deployment has ONE container (`manager`), so `containers[0]` is the operator image. `FAIL operator 0.37.3 not live`
= do NOT run the loop and do NOT go to §3.5: the operator did not roll (Flux/Helm problem). Run §4.1/§4.2 to
confirm the gate-A state still holds, then §5.2's FIRST block (revert `SHA_OP`). Before §5.2's second block, read
`kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}'`:
still `/dev/dri /sys/class/drm /var/lib/kubelet/device-plugins /var/run/cdi` = no 0.37.3 operator ever migrated it,
so run the second block WITHOUT its delete line (push + waits + reads only); `/dev /var/lib/kubelet/device-plugins
/var/run/cdi` = a 0.37.3 operator pod led briefly and migrated it, so run the second block in full.
Only after `OPERATOR-0.37.3-LIVE`, in the same or a new call:
```bash
flux get hr -n kube-system | grep intel-device-plugin-operator      # "0.37.3+1f5236fc94ef"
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
and `-prefix=/host`): apply the upstream-confirmed workaround, ONLY with the operator at 0.37.3. A delete under a
still-leading 0.37.1 operator just rebuilds the old layout, so the `test` line enforces the version (mirror of the
§5.2 guard):
```bash
kubectl rollout status deploy/inteldeviceplugins-controller-manager -n kube-system --timeout=5m
kubectl logs -n kube-system deploy/inteldeviceplugins-controller-manager --tail=80 > /tmp/intel-operator-0.37.3.log   # evidence for an upstream report
IMG=$(kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}')
test "$IMG" = "intel/intel-deviceplugin-operator:0.37.3" && kubectl delete ds intel-gpu-plugin-intel-gpu-plugin -n kube-system || echo "ABORT-delete: operator image=[$IMG]"
for i in $(seq 1 24); do   # rollout status fails at once on a DS that does not exist yet: wait max 2 min
  kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o name 2>/dev/null && break
  [ "$i" = 24 ] && echo "DS-NOT-RECREATED within 2 min"; sleep 5
done
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
```
PASS = recreated within 2 min with the new layout + `-prefix=/host`, then §4 in full. `DS-NOT-RECREATED` -> §5.2.
Guard tested 2026-12-12 (stubbed `IMG`, delete replaced by an echo): `:0.37.3` -> delete branch; the live read
today `intel/intel-deviceplugin-operator:0.37.1` -> `ABORT-delete: operator image=[intel/intel-deviceplugin-operator:0.37.1]`;
empty -> `ABORT-delete: operator image=[]`. On `ABORT-delete`: nothing was deleted; the 0.37.3 operator is not
the one in charge, so §3.4's `OPERATOR-0.37.3-LIVE` chain did not really pass -> re-run that chain; never delete by
hand around the guard.
Record in the window report that 0.37.3's upgrade fix did NOT work here (repo correction + upstream comment on #2416).

3.6 NPU: nothing beyond phase A. The npu controller code is unchanged 0.37.1 -> 0.37.3 (compare shows only image
tags under `deployments/npu_plugin`).

## 4. Verification

Gate A = §4.1 + §4.2 + §4.4 after §3.3. Gate B = §4.1-§4.7 after §3.4 (or §3.5).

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
2026-12-01), so no `resources found` line prints; (b) the §1.3 order trap: the 0.37.1 plugin logs `Can't read
sysfs folder` (v0.37.1 gpu_plugin.go:708; :735 is the same string in v0.37.3). Case-insensitive grep; strings from `cmd/gpu_plugin/gpu_plugin.go:503` and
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
the NEW plugin's Allocate and create a container with the host paths it returns. In gate A this exercises the
0.37.3 plugin binary with an empty prefix under the old layout (the state §3.4 may leave in place for weeks); in
gate B it exercises `convertToHostPath` with `-prefix=/host`, where a wrong prefix fails container creation. `default` is PSA `baseline`,
which a plain busybox pod satisfies; it has no LimitRange/ResourceQuota (checked 2026-12-12).

Capacity: with CI GPU load all 5 shares of a node can be taken (seen 2026-12-12: nuc14-02 frigate, wyoming-ov-0,
makemkv + 2 `tnb-responsive-gpu`; nuc14-03 immich x2, jellyfin, memory-machine-app + `tnb-e2e-gpu`). There is no
GitOps pause for GPU CI that does not edit another component (`ci-runner/the-ninth-banner-tests` quota
`requests.gpu.intel.com/i915: "13"`, the ARC pool `the-ninth-banner-browser-runners`), so this plan does NOT pause
CI. Instead each probe (a) waits up to 10 min for a free share on its node, computed by `/tmp/intel-free.py`
(§2.5c), and (b) runs at `priorityClassName: ci-low` (value -1000, `preemptionPolicy: Never`): without it the
probe (priority 0) would PREEMPT a running CI shard (`backoffLimitPerIndex: 0`, the shard fails) to take its
share. Server dry-run 2026-12-12 (nothing persisted): admitted as `ci-low -1000 Never`, requests = limits
`gpu.intel.com/i915: 1`.
```bash
cat > /tmp/intel-dri-check.py <<'EOF'
import re, sys
t = sys.stdin.read().split()
ok = 'renderD128' in t and any(re.fullmatch(r'card[0-9]+', x) for x in t)
print(('PASS ' if ok else 'FAIL ') + sys.argv[1] + ' [' + ' '.join(t) + ']')
EOF
for n in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do
  s=${n##*-}; free=0; ph=none
  for i in $(seq 1 20); do
    kubectl get nodes -o json > /tmp/intel-nodes.json && kubectl get pods -A -o json > /tmp/intel-pods.json || break
    free=$(python3 /tmp/intel-free.py /tmp/intel-nodes.json /tmp/intel-pods.json | awk -v n=$n '$1==n{print $2}')
    echo "$n try $i free=$free"; [ "${free:-0}" -ge 1 ] && break; sleep 30
  done
  if [ "${free:-0}" -lt 1 ]; then echo "INCONCLUSIVE $n: no free i915 share within 10 min"; continue; fi
  kubectl delete pod gpu-probe-$s -n default --ignore-not-found --wait=true   # leftover of an aborted earlier run
  kubectl run gpu-probe-$s -n default --image=busybox:1.37 --restart=Never \
    --overrides="{\"spec\":{\"priorityClassName\":\"ci-low\",\"nodeSelector\":{\"kubernetes.io/hostname\":\"$n\"},\"containers\":[{\"name\":\"p\",\"image\":\"busybox:1.37\",\"command\":[\"sh\",\"-c\",\"ls /dev/dri\"],\"resources\":{\"limits\":{\"gpu.intel.com/i915\":\"1\"}}}]}}"
  for i in $(seq 1 30); do
    ph=$(kubectl get pod gpu-probe-$s -n default -o jsonpath='{.status.phase}')
    [ "$ph" = Succeeded ] && break; [ "$ph" = Failed ] && break; sleep 10
  done
  echo "== $n phase=$ph"
  if [ "$ph" = Succeeded ]; then
    kubectl logs gpu-probe-$s -n default | python3 /tmp/intel-dri-check.py probe-$s
  elif [ "$ph" = Pending ] && kubectl describe pod gpu-probe-$s -n default | grep -q -i "insufficient gpu.intel.com/i915"; then
    echo "INCONCLUSIVE $n: share taken between the free check and scheduling"
  else
    echo "FAIL probe-$s phase=$ph"; kubectl describe pod gpu-probe-$s -n default | tail -20
  fi
  kubectl delete pod gpu-probe-$s -n default
done
```
The pre-delete matters: a `gpu-probe-NN` left over from an aborted run makes `kubectl run` fail with
`AlreadyExists` (shown 2026-12-12 with `--dry-run=server` against an existing pod name in `default`), and the
phase loop would then read the STALE pod's phase. `--ignore-not-found` keeps the normal case silent (server
dry-run 2026-12-12 on the absent `gpu-probe-01`: exit 0, no output; without the flag: `NotFound`, exit 1).
CONTENTS ASSERTION, per node: `PASS probe-NN [...]`, i.e. phase `Succeeded` AND the log holds `renderD128` AND at
least one entry matching `^card[0-9]+$`. The card index is NOT compared: nuc14-02 and nuc14-03 enumerate their card as
`card1` (§2.5b), so the old `card0` assertion failed on a healthy node (live 2026-12-12: jellyfin on nuc14-03 lists
`by-path card1 renderD128`). Shown to fail (2026-12-12, `/tmp/intel-dri-check.py`): `ls /dev/drix` error text ->
FAIL; empty -> FAIL; `by-path renderD128` (no card) -> FAIL; `by-path card1` (no render node) -> FAIL;
`by-path cardX renderD128` -> FAIL; live `by-path card1 renderD128` and `by-path card0 renderD128` -> PASS.
Guards against: a device spec with an unstripped `/host/dev/…` host path -> `CreateContainerError` / `no such file
or directory` (phase stays `Pending`, no `Insufficient` event -> the `FAIL probe-NN` branch); container started but
no render node -> the assertion fails.
**INCONCLUSIVE is not PASS.** A node that prints INCONCLUSIVE has not had Allocate exercised through the 0.37.3
plugin's `convertToHostPath`. Gate B stays OPEN: re-run the loop for that node only (`for n in k8s-nuc14-0X; do …`)
up to two more times. If it is still INCONCLUSIVE, do not record gate B as passed: write `gate B: INCONCLUSIVE on
<node> (no free i915 share)` in the window record and ask the operator to keep (with §4.1-§4.3/§4.5 green) or roll
back (§5.2). A `FAIL probe-NN` (any node) -> §5.2, EXCEPT when its describe tail shows `ErrImagePull` /
`ImagePullBackOff` for busybox (registry, not plugin): fix the pull and re-run that node.

4.5 Real consumers still have the device (running pods keep their allocation; this proves the plugin rolls did not
yank it):
```bash
kubectl exec -n media deploy/jellyfin -c jellyfin -- ls /dev/dri 2>&1 | python3 /tmp/intel-dri-check.py jellyfin
kubectl exec -n home-automation deploy/frigate -c frigate -- ls /dev/dri 2>&1 | python3 /tmp/intel-dri-check.py frigate
kubectl exec -n media plex-plex-media-server-0 -c plex-plex-media-server-pms -- ls /dev/dri 2>&1 | python3 /tmp/intel-dri-check.py plex
```
CONTENTS ASSERTION: three `PASS` lines (`renderD128` AND one `^card[0-9]+$` entry; the checker is written in §4.4).
The card index is per node and NOT asserted: expect jellyfin (nuc14-03) and frigate (nuc14-02)
`[by-path card1 renderD128]`, plex (nuc14-01) `[by-path card0 renderD128]` (from the 2026-12-21 node listing, §2.5b;
frigate printed `card0` on 2026-12-12, before nuc14-02 changed).
Shown to fail: `ls /dev/drix` in jellyfin (stderr piped in, checker label `bad-missing`) -> `FAIL bad-missing [ls: cannot access '/dev/drix': No
such file or directory command terminated with exit code 2]`. Guards against a consumer that is Running but lost its
render node. `wyoming-ov-0` (voice STT, i915) is deliberately NOT exec'd into (do-not-touch); it is covered by §4.6
(same pod, node, phase, restart count).

4.6 Consumers untouched:
```bash
kubectl get pods -A -o json | python3 /tmp/intel-consumers.py | diff /tmp/intel-consumers-before.txt - && echo "PASS consumers unchanged"
```
PASS = `PASS consumers unchanged` (same long-running pods, nodes, phase, restart counts, and still
`PENDING-OUTSIDE-CI: none`). ci-runner churn and terminated Job pods are filtered out by §2.5's script, so CI cannot
fail this gate. Any diff line = FAIL (a restart of a consumer, a pod that moved, or a Pending production pod);
a diff caused by a Step 0 roll that was not settled before §2.5 is a procedure error: re-check that consumer's
`/dev/dri` with the §4.5 checker before deciding.

4.7 Operator + HR floor: `flux get hr -n kube-system | grep intel` (3x True; revisions `0.37.3+1f5236fc94ef` operator, `0.37.3+26ecbc786959` gpu, `0.37.3+7d26d6be738e` npu). Webhook set, EXACT contents:
```bash
W=$(kubectl get mutatingwebhookconfigurations inteldeviceplugins-mutating-webhook-configuration -o jsonpath='{.webhooks[*].name}')
test "$W" = "mdsadeviceplugin.kb.io mgpudeviceplugin.kb.io miaadeviceplugin.kb.io mnpudeviceplugin.kb.io mqatdeviceplugin.kb.io msgxdeviceplugin.kb.io" && echo "PASS webhooks" || echo "FAIL webhooks=[$W]"
```
PASS = `PASS webhooks`: exactly the six `*.kb.io` entries. That is what the live object returns today (2026-12-12)
and what `helm template intel-device-plugins-operator --version 0.37.3` (and 0.37.1) renders with our values
(`manager.devices: {gpu: true, npu: true}`). Any extra entry or NotFound = FAIL. Shown to fail (2026-12-12): the
same 0.37.3 render with `sgx: true` added appends `sgx.mutator.webhooks.intel.com` -> `FAIL webhooks=[… sgx.mutator.webhooks.intel.com]`;
a NotFound object -> `FAIL webhooks=[]`. (This replaces the old absence check "lists no
`*.mutator.webhooks.intel.com` entry", which an empty/NotFound read passed.) Metrics Service has endpoints:
`kubectl get endpointslice -n kube-system -l kubernetes.io/service-name=inteldeviceplugins-controller-manager-metrics-service -o jsonpath='{.items[*].ports[*].port}'`
prints `8443`.

## 5. Rollback

Trigger: gate A or gate B fails and is not fixed within 10 min (for B, after §3.5).

SHAs come from the window record (§3.2/§3.4), pasted as quoted literals into the FIRST line of the block. The
revert runs only if `/tmp/intel-sha-check.sh` (§2.7; re-create it from §2.7 if `/tmp` was cleared) prints
`PASS sha` for every SHA. The blocks do not use `git revert`: it refuses to run when another session has files staged
in this shared checkout. They apply the reverse patch to the named file(s) and commit exactly those with
`git commit --only`. Each block prints ONE verdict:
- `ROLLBACK-COMMITTED`: check the subject/stat, then push.
- `SHA-CHECK-FAILED`: empty, unsubstituted (`PASTE_…`) or wrong SHA; nothing was changed. Recover the SHA with
  `gh pr view <n> --json state,mergeCommit` or the §3.2/§3.4 path-limited `git log -1 --format='%H %s' -- <file>`, re-run.
- `FILE-DIRTY`: the file already differs from HEAD; nothing was changed. If `git diff HEAD -- <file>` shows someone
  else's edit, settle that first; if it shows exactly this rollback (0.37.3 -> 0.37.1), see the next line.
- `ROLLBACK-COMMIT-FAILED`: do NOT push. `git diff HEAD -- <file>` empty = the patch did not apply (already
  rolled back, or the file moved on since that SHA; read it). Diff shows the rollback = only the commit failed (hook, index lock): fix the cause and
  re-run just the `git commit --only …` command.

Dry-tested 2026-12-21 (zsh, scratch repo + bare remote, blocks extracted from this file, one dirty and one foreign
STAGED file present, `gh` stubbed). Old forms: `git pull --rebase` rc=128 `You have unstaged changes`; `git revert`
rc=128 `your local changes would be overwritten by revert`. New blocks: pulls clean; both §5.1 paths and §5.2 print
`ROLLBACK-COMMITTED` with only the named files, the foreign file still staged and uncommitted, all three files identical
to the 0.37.1 baseline. Shown to fail: placeholder and wrong SHA -> `SHA-CHECK-FAILED`; edited file -> `FILE-DIRTY`;
failing pre-commit hook and a second run -> `ROLLBACK-COMMIT-FAILED`; unreachable remote after the merges ->
`PULL-FAILED` with both PRs shown `MERGED`; #772 refused -> `MERGE-FAILED`, #771 `MERGED`, #772 `OPEN`.

5.1 Phase A only (operator still 0.37.1; DS layout never changed -> plain image roll, no delete). Use the block for
the path the window record names (`phaseA=gh` / `phaseA=sed`). Precondition: the operator is 0.37.1 (upstream #2430,
§1.2): `kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}'`
prints `:0.37.1`. If it prints `:0.37.3`, do §5.2 first.

Both paths, pull as its own call; continue only when it is clean (§3.1 rules):
```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase --autostash || echo "PULL-FAILED: PRs may be merged, check gh pr view"
```
gh path (two squash commits, rolled back in one commit):
```bash
cd /Users/mu/code/cberg-home-nextgen
SHA_NPU='PASTE_SHA_NPU'; SHA_GPU='PASTE_SHA_GPU'
FN=kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml
FG=kubernetes/apps/kube-system/intel-device-plugin/gpu/ocirepository.yaml
if ! { sh /tmp/intel-sha-check.sh "$SHA_NPU" vpu | grep '^PASS sha' && sh /tmp/intel-sha-check.sh "$SHA_GPU" gpu | grep '^PASS sha'; }; then
  echo "SHA-CHECK-FAILED: nothing reverted, do NOT push"
elif ! git diff --quiet HEAD -- "$FN" "$FG"; then echo "FILE-DIRTY: nothing reverted, do NOT push"
else
  { git show --format= "$SHA_NPU" -- "$FN"; git show --format= "$SHA_GPU" -- "$FG"; } | git apply -R &&
  git commit --only "$FN" "$FG" -m 'Revert "intel gpu+npu 0.37.3" (plan intel-fleet-0.37.3)' &&
  echo "ROLLBACK-COMMITTED" || echo "ROLLBACK-COMMIT-FAILED: do NOT push"
fi
git log -1 --format=%s ; git show --stat --format= HEAD
```
sed path (one commit, 2 files):
```bash
cd /Users/mu/code/cberg-home-nextgen
SHA_A='PASTE_SHA_A'
FN=kubernetes/apps/kube-system/intel-device-plugin/vpu/ocirepository.yaml
FG=kubernetes/apps/kube-system/intel-device-plugin/gpu/ocirepository.yaml
if ! sh /tmp/intel-sha-check.sh "$SHA_A" gpu vpu | grep '^PASS sha'; then
  echo "SHA-CHECK-FAILED: nothing reverted, do NOT push"
elif ! git diff --quiet HEAD -- "$FN" "$FG"; then echo "FILE-DIRTY: nothing reverted, do NOT push"
else
  git show --format= "$SHA_A" -- "$FN" "$FG" | git apply -R &&
  git commit --only "$FN" "$FG" -m 'Revert "intel gpu+npu 0.37.3" (plan intel-fleet-0.37.3)' &&
  echo "ROLLBACK-COMMITTED" || echo "ROLLBACK-COMMIT-FAILED: do NOT push"
fi
git log -1 --format=%s ; git show --stat --format= HEAD
```
PASS (either path) = `ROLLBACK-COMMITTED`, HEAD subject `Revert "intel gpu+npu 0.37.3" (plan intel-fleet-0.37.3)`, stat
exactly gpu/ and vpu/ `ocirepository.yaml`, `2 files changed, 4 insertions(+), 4 deletions(-)`. Then:
```bash
git push
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=jsonpath='{.status.history[0].chartVersion}'=0.37.1+35195c40cbae --timeout=10m &&
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=jsonpath='{.status.history[0].chartVersion}'=0.37.1+dbf5a01674bc --timeout=10m &&
kubectl wait helmrelease/intel-device-plugin-gpu -n kube-system --for=condition=Ready --timeout=10m &&
kubectl wait helmrelease/intel-device-plugin-npu -n kube-system --for=condition=Ready --timeout=10m &&
kubectl wait ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --for=jsonpath='{.spec.template.spec.containers[0].image}'=intel/intel-gpu-plugin:0.37.1 --timeout=5m &&
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m &&
kubectl wait ds/intel-npu-plugin-intel-npu-plugin -n kube-system --for=jsonpath='{.spec.template.spec.containers[0].image}'=intel/intel-npu-plugin:0.37.1 --timeout=5m &&
kubectl rollout status ds/intel-npu-plugin-intel-npu-plugin -n kube-system --timeout=5m &&
echo "ROLLBACK-A-LIVE" || echo "FAIL rollback A not live (see the timed-out wait above)"
kubectl get gpudeviceplugin intel-gpu-plugin -o jsonpath='{.spec.image}{"\n"}'     # intel/intel-gpu-plugin:0.37.1
```
Same revision-aware shape as §3.3 (a bare Ready wait passes on the pre-revert 0.37.3 revision). Discrimination is
the §3.3 measurement mirrored: live 2026-12-21 the `=0.37.1+35195c40cbae` / `=0.37.1+dbf5a01674bc` waits printed
`condition met` rc=0, so on 0.37.3 objects they block until the reverted revision is deployed. Do NOT shorten them
to a bare `=0.37.1`: under the OCI chartRef that value never appears and the wait times out (rc=1, measured).
`FAIL rollback A not live` -> wait one more Flux interval and re-run the block; if it fails again, escalate to the
operator with the printed wait (Flux/Helm problem, not a plugin one).
Back-to-baseline proof: §4.1 5 5 5 / 1 1 1, §4.2 `0->5 'i915' resources found` on 3 pods at 0.37.1, §2.5 output
unchanged.

5.2 Phase B (operator 0.37.3, DS migrated). The defect class is symmetric: the 0.37.1 operator does not reconcile
volumes, so after the revert it strips `-prefix` but KEEPS `/host/dev`, and the plugin then scans an unmounted
`/dev/dri` -> allocatable 0. The DS must be recreated by the 0.37.1 operator:
```bash
cd /Users/mu/code/cberg-home-nextgen && git pull --rebase --autostash || echo "PULL-FAILED: PRs may be merged, check gh pr view"
```
Only after a clean pull (§3.1 rules):
```bash
cd /Users/mu/code/cberg-home-nextgen
SHA_OP='PASTE_SHA_OP'                                   # literal from the window record (§3.4), either path
F=kubernetes/apps/kube-system/intel-device-plugin/app/ocirepository.yaml
if ! sh /tmp/intel-sha-check.sh "$SHA_OP" app | grep '^PASS sha'; then
  echo "SHA-CHECK-FAILED: nothing reverted, do NOT push"
elif ! git diff --quiet HEAD -- "$F"; then echo "FILE-DIRTY: nothing reverted, do NOT push"
else
  git show --format= "$SHA_OP" -- "$F" | git apply -R &&
  git commit --only "$F" -m 'Revert "intel operator 0.37.3" (plan intel-fleet-0.37.3)' &&
  echo "ROLLBACK-COMMITTED" || echo "ROLLBACK-COMMIT-FAILED: do NOT push"
fi
git log -1 --format=%s ; git show --stat --format= HEAD
```
PASS = `ROLLBACK-COMMITTED`, HEAD subject `Revert "intel operator 0.37.3" (plan intel-fleet-0.37.3)`, stat exactly
`app/ocirepository.yaml`, `1 file changed, 2 insertions(+), 2 deletions(-)`; only then, in a NEW call:
```bash
git push
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=jsonpath='{.status.history[0].chartVersion}'=0.37.1+05627de4c164 --timeout=10m
kubectl wait helmrelease/intel-device-plugin-operator -n kube-system --for=condition=Ready --timeout=10m
kubectl wait deploy/inteldeviceplugins-controller-manager -n kube-system --for=jsonpath='{.spec.template.spec.containers[0].image}'=intel/intel-deviceplugin-operator:0.37.1 --timeout=10m
kubectl rollout status deploy/inteldeviceplugins-controller-manager -n kube-system --timeout=5m
IMG=$(kubectl get deploy inteldeviceplugins-controller-manager -n kube-system -o jsonpath='{.spec.template.spec.containers[*].image}')
test "$IMG" = "intel/intel-deviceplugin-operator:0.37.1" && kubectl delete ds intel-gpu-plugin-intel-gpu-plugin -n kube-system || echo "ABORT-delete: operator image=[$IMG]"
for i in $(seq 1 24); do   # rollout status fails at once on a DS that does not exist yet: wait max 2 min
  kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o name 2>/dev/null && break
  [ "$i" = 24 ] && echo "DS-NOT-RECREATED within 2 min"; sleep 5
done
kubectl rollout status ds/intel-gpu-plugin-intel-gpu-plugin -n kube-system --timeout=5m
kubectl get ds intel-gpu-plugin-intel-gpu-plugin -n kube-system -o jsonpath='{.spec.template.spec.volumes[*].hostPath.path}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
```
The chartVersion=0.37.1+05627de4c164 (live 2026-12-21: `condition met` rc=0 on the current objects) and
Deployment-image=0.37.1 waits (2026-12-12: `=0.37.3` times out rc=1, `=0.37.1` prints `condition met` rc=0) hold the block until the
reverted operator actually exists, so the IMG guard normally reads `:0.37.1` instead of routinely ABORTing on the
pre-revert generation. They are deliberately not `&&`-chained into the delete: if one times out, the IMG guard is
still the last word and prints `ABORT-delete`.
This returns to the gate-A state (0.37.3 plugin, old layout, no prefix), which gate A (§4.1, §4.2, §4.4) proved
healthy: §4.1 5 5 5 / 1 1 1, §4.2 at image 0.37.3. If gate A's state is ALSO unwanted, continue with §5.1 (no further delete: the 0.37.1
operator built this layout). Final back-to-baseline proof: DS volumes `/dev/dri /sys/class/drm
/var/lib/kubelet/device-plugins /var/run/cdi`, args without `-prefix`, §4.1/§4.2 green. Do NOT delete the DS while
the operator is still 0.37.3 — the 0.37.3 operator would rebuild the new layout (the 2026-12-01 recovery needed the
operator rolled back first for exactly this reason). The `test "$IMG" = …:0.37.1` line enforces that: tested
2026-12-12 with the live read (`:0.37.1` -> takes the delete branch), `:0.37.3` -> `ABORT-delete: operator
image=[intel/intel-deviceplugin-operator:0.37.3]`, empty -> `ABORT-delete: operator image=[]`. On ABORT-delete,
wait for the operator rollout and re-run that block; never delete by hand around it. On `DS-NOT-RECREATED`: the 0.37.1
operator is not reconciling; read its log (`kubectl logs -n kube-system deploy/inteldeviceplugins-controller-manager
--tail=80`) and escalate to the operator. Running pods keep their devices; no new i915 pod can start until it is back.

If a GPU consumer went `Pending` during any gap, it schedules on its own once allocatable returns. If Renovate
re-opens equivalents of reverted PRs, close them (`gh pr close <n> --comment "reverted by plan intel-fleet-0.37.3"`).

## 6. Interference notes

- Shared surface: `gpu.intel.com/i915` on all 3 nodes. Each GPU-DaemonSet roll (phase A, phase B, and any §3.5/§5
  recreate) removes the plugin from one node at a time (maxUnavailable 1, maxSurge 0) — for ~30 s per node no new
  i915 pod schedules there. Running pods keep their devices (kubelet checkpoint), proven 2026-12-01.
- Merge ORDER is the safety mechanism: gpu/npu (#771, #772) BEFORE the operator (#773). Never merge all three at
  once and never #773 first (§1.3).
- `conflicts_with` (window-level, the five frontmatter entries): helm-drift-detection (rewrites this DaemonSet),
  talos-power-tuning-ab (needs a stable plugin and allocatable), talos-linux-1.14.6 (rolls all 3 nodes),
  etcd-timeouts-5000-500 (etcd restarts under phase B's leader election), flux-reconciler-impersonation (swaps the
  Flux identity under these HelmReleases).
- **Ordering-only** (may share a window; the other plan must have settled before §2.00 and the §2.5 snapshot, or start
  after §4): app-template-5.4.0 (same window, runs FIRST, §2.6); redis-fleet-8.12.2 (touches
  `deployment/immich-server`, an i915 consumer, and may restart it, which would false-FAIL §4.6);
  kube-prometheus-stack-94.7.1 or any later kps plan (§2.00 and §4.3 read Prometheus / kube-state-metrics);
  flux-oci-chart-sources (only falco is left, no shared object); any plan or Step 0 update that rolls an i915 consumer.
- etcd: this plan does not start while `EtcdLeaseRenewalErrorsHigh` fires (§2.00; FAIL live 2026-12-12 at
  1,227 failed lease calls per 6h), and phase B re-checks it (§3.4). Same gate and same reason as
  flux-oci-chart-sources.
- i915 consumers: frigate (+npu), **wyoming-ov-0** (production voice STT, OpenVINO on i915, nuc14-02 on
  2026-12-12; do-not-touch: no exec, no restart — it keeps its device through the plugin rolls like every running
  pod, and §4.6 confirms it unchanged), makemkv (nuc14-02), immich-ml, immich-server, jellyfin, memory-machine-app
  (nuc14-03), plex (nuc14-01), plus ephemeral ci-runner GPU shards (ci-low; §2.5 filters them, §4.4 waits for a
  free share and never preempts them).
- Step 0 auto-updates of any i915 consumer in the same window must settle before §3.2 or be deferred until after §4.
- Not for `nightly`: `capability_change: true`, and the last attempt caused a cluster-wide GPU scheduling outage.
  Best fit: `sat-attended` (09:00, 180 min, 160 schedulable after the 20-min Step 0 reserve; this plan 70 min incl.
  two §4.4 probe runs with up to 10 min free-share waits each, plus app-template-5.4.0 80 min = 150); no reboot, no HA
  restart (no ha-voice-link gate needed). Only once §2.00 can pass.
- ingress/gateway, DNS, storage, CNI: untouched.
