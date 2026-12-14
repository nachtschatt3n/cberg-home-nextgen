---
plan_id: flux-fleet-0.65.0
component: flux-fleet                 # chart-family group: flux-operator + flux-instance (ns flux-system)
pr: 721                               # Renovate "update flux operator group ( 0.64.0 -> 0.65.0 )", opened 2026-12-10T23:07Z,
                                      # one commit touching both helmreleases + the bootstrap helmfile; CI green (Flate Render
                                      # Gate, Flux Local Diff hr/ks). NOT merged as-is: one commit does not order operator
                                      # before instance (1.6). §3 applies it as two commits, §3.3 closes the PR.
kind: chart
current: "flux-operator chart 0.64.0 (operator image v0.64.0) + flux-instance chart 0.64.0; FluxInstance distribution v2.9.6 (unchanged by this plan)"
target: "flux-operator chart 0.65.0 (operator image v0.65.0) + flux-instance chart 0.65.0; distribution stays v2.9.6"
update_type: minor
risk: low                             # Rendered diff with our values = the operator image tag + chart labels (1.3), byte-for-byte
                                      # the same shape as the reviewed 0.64.1 plan. v0.64.0 and v0.65.0 builders render the six
                                      # controllers byte-identically from the live FluxInstance (1.4). No go.mod/go.sum,
                                      # internal/builder or internal/controller change upstream (1.2). The operator-binary changes
                                      # are inert here: web-UI CEL impersonation (0 healthCheckExprs, UI not routed) and
                                      # ArtifactGenerator suspend handling (CRD not installed). Low is about likelihood; the blast
                                      # radius is the GitOps control plane, hence attended + autonomy_override (1.5), and the etcd
                                      # stall is handled by a hard window-start gate (2 a0), not by the risk label.
est_duration_min: 35                  # etcd gate 2 + pre-checks 8 + stage A 5 + gates 5 + stage B 3 + 10-min soak + docs 2
needs_reboot: false
touches:
  namespaces: [flux-system]
  resources:
    - helmrelease/flux-operator (flux-system)          # chart 0.64.0 -> 0.65.0; helm rev 6 -> 7
    - helmrelease/flux-instance (flux-system)          # chart 0.64.0 -> 0.65.0; helm rev 10 -> 11
    - deployment/flux-operator (flux-system)           # ROLLS: image v0.64.0 -> v0.65.0 (1 replica, container `manager`)
    - fluxinstance/flux (flux-system)                  # labels only; spec byte-identical
    - "crd/{fluxinstances,fluxreports,resourcesets,resourcesetinputproviders}.fluxcd.controlplane.io (labels only)"
    - "clusterrole/{flux-operator-edit,flux-operator-view,flux-web-user,flux-web-admin}, clusterrolebinding/flux-operator, service/flux-operator, serviceaccount/flux-operator, networkpolicy/flux-operator-web, servicemonitor/flux-operator (labels only)"
    - kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml
    - kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml
    - "kubernetes/bootstrap/apps/helmfile.yaml (DR bootstrap pins; NOT reconciled by Flux)"
    - "docs/infrastructure.md (follow-up commit, no cluster effect)"
  shared: [flux, monitoring]          # flux: the GitOps control plane every other plan's rollback depends on.
                                      # monitoring: the flux-operator pod is the ONLY exporter of flux_resource_info /
                                      # flux_instance_info / flux_operator_info, the instrument behind
                                      # FluxResourceNotReady, FluxSourceStalled, FluxMetricsAbsent.
depends_on: []
conflicts_with:                       # Derived 2026-12-12 from every non-terminal plan's frontmatter (superseded/executed
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): coredns-1.50.5, cilium-1.20.5, nocodb-2026.10.1
                                      # plans left out: a ref to a retired file becomes a DEAD-REF).
  - flux-oci-chart-sources            # sun-attended:2026-12-20; may move these two HRs to chartRef (premise hrs-use-chart-spec)
  - helm-drift-detection              # sat-attended:2026-12-19; adds spec.driftDetection to every HR incl. these two
  - flux-reconciler-impersonation     # rewrites FluxInstance patches + controller identity (blocked, exclusive)
  - etcd-timeouts-5000-500            # apiserver/etcd restarts under the operator's SSA apply + the helm upgrade (attribution)
  - talos-linux-1.14.6                # exclusive node roll; restarts the controllers gate 4.4 asserts did NOT restart
  - talos-power-tuning-ab             # exclusive; node-level change, same reason
  - longhorn-1.13.0                   # exclusive storage move; its reconcile storm shares this plan's revert path
  - longhorn-priority-class-critical  # sun-attended:2026-12-27, exclusive (listed so the scheduler never proposes that slot)
  - open-webui-0.14.0                 # lists flux-fleet (0.63/0.64 drafts) as its apply/revert path; reciprocity
                                      # mcpo-0.0.22 dropped 2026-12-14: executed 2026-12-13, plan file retired (dead ref)
  - kube-prometheus-stack-94.7.1      # draft, exclusive; upgrades the monitoring HelmRelease through the same helm-controller
                                      # (KSM replaced, Prometheus/Alertmanager/rules re-applied): perturbs the instrument 2 a0,
                                      # 2 f and 4.2/4.3/4.5/4.6 read. It does not list this plan back (written first); reciprocity owed
                                      # float-tag-pinning dropped 2026-12-14: its live file has no flux-fleet reference and
                                      # is status blocked pending its own Batch O re-plan; the earlier "reciprocity" note was
                                      # false. Re-add when that re-plan is written, if it reconciles through these controllers.
  - redis-fleet-8.12.2                # lists flux-fleet-0.65.0 (helm-/kustomize-controller apply every leg); reciprocity
exclusive: false                      # the six controllers do not roll (1.4, gated in 4.4); only the operator pod restarts
security_ref: null                    # no security driver for this group
capability_change: false              # Same-behaviour bump for this cluster. Operator-binary changes (1.2): web-UI CEL health
                                      # checks now impersonate instead of using cluster-admin (a privilege REDUCTION, inert: no
                                      # object declares healthCheckExprs, UI not routed); ArtifactGenerator suspend/resume via
                                      # annotation (CRD not installed). Nothing is added, exposed or routed.
rollback_class: git-revert            # no forward-only step: no CRD schema change, no stored-version change, no data
autonomy_override: human-gated        # RESTRICTS only. The deny rule puts flux-operator/flux-instance in lane weekend-attended
                                      # ("the GitOps controllers that would revert a bad change are the thing being changed");
                                      # risk: low + review must never pre-approve it for the unattended nightly.
finding_refs: [F-60f2b033, F-703d6382, F-27edfe65, F-454a5bef, F-f9f9c236, F-29578460]
                                      # sweep_findings re-read 2026-12-14 ~09:15 CET (DSN up):
                                      # F-60f2b033 / F-703d6382 = the 0.65.0 version rows "flux-operator|flux-instance: chart
                                      # 0.64.0 -> 0.65.0 (minor)", status new, last seen 2026-12-14 (ids recur per bump);
                                      # F-27edfe65 / F-454a5bef = the superseded 0.64.1 rows "...: chart 0.64.0 -> 0.64.1 (patch)",
                                      # last seen 2026-12-10;
                                      # F-f9f9c236 / F-29578460 = doc rows "Bootstrap chart ... 0.64.0 not in docs/infrastructure.md",
                                      # last seen 2026-12-14, answered by §3.3. All six are closed in §3.3.
premises:
  # One allowed read each. All run live at authoring 2026-12-12 ~16:30 CET.
  - id: operator-image-current
    why: current claims operator image v0.64.0. If it moved, the diffs in 1.3/1.4 and the helm revisions in section 5 are wrong.
    run: kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/controlplaneio-fluxcd/flux-operator:v0.64.0
  - id: both-charts-current
    why: Both HRs must have DEPLOYED 0.64.0 (kubectl lists them in argument order, flux-operator then flux-instance).
    run: kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].status.history[0].chartVersion}'
    expect_exact: 0.64.0 0.64.0
  - id: hrs-use-chart-spec
    why: >-
      The section 3 edit targets spec.chart.spec.version. If flux-oci-chart-sources (or anything else) moved either HR
      to spec.chartRef, this prints fewer than two versions and the plan must be refreshed in place.
    run: kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].spec.chart.spec.version}'
    expect_exact: 0.64.0 0.64.0
  - id: both-hrs-ready
    why: Never start a control-plane change from a not-Ready control plane.
    run: kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].status.conditions[?(@.type=="Ready")].status}'
    expect_exact: True True
  - id: distribution-v2.9.6-digest
    why: Gate 4.5 asserts the distribution revision is UNCHANGED; this is its baseline.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.status.lastAppliedRevision}'
    expect_contains: "v2.9.6@sha256:57a1bc1dd355767dbce6a429dfe13fecb8c8cd2910543218861d897bac0d6f15"
  - id: distribution-pin-exact
    why: >-
      The no-controller-roll claim holds only while distribution.version is the exact string v2.9.6. The v0.65.0
      operator embeds Flux v2.10.2 manifests (new upstream config/data/flux/v2.10.2); a semver range would let it roll
      all six controllers (positive control in 1.4: 946 changed lines).
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.version}'
    expect_exact: v2.9.6
  - id: distribution-registry-upstream
    why: >-
      0.64.1 and 0.65.0 re-pin image digests ONLY for the ENTERPRISE variants (config/data/flux-images/*/enterprise-*.yaml).
      They are irrelevant only while the registry is upstream ghcr.io/fluxcd.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.registry}'
    expect_exact: ghcr.io/fluxcd
  - id: no-artifactgenerator-crd
    why: >-
      The 0.65.0 reporter change (upstream PR 1134) counts an ArtifactGenerator annotated
      source.extensions.fluxcd.io/reconcile=disabled as suspended in flux_resource_info and FluxReport. It is inert
      only while that CRD does not exist (it does not: no source-watcher in this distribution config).
    run: kubectl get crd -o name | grep -c 'artifactgenerators'
    expect_exact: "0"
  - id: no-health-check-exprs
    why: >-
      The web-UI change carried from 0.64.1 (upstream PR 1128) alters how spec.healthCheckExprs of a
      Kustomization/HelmRelease are evaluated for the UI. It is inert only while no object declares any.
    run: kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o jsonpath='{range .items[*]}{.spec.healthCheckExprs}{"\n"}{end}' | grep -c 'apiVersion'
    expect_exact: "0"
  - id: operator-web-ui-not-routed
    why: >-
      The web UI (container port 9080) is the surface whose behaviour changes (PR 1128 and the ArtifactGenerator
      suspend action, PR 1134). It must not be behind any HTTPRoute, or the change becomes user-visible and
      capability_change needs re-assessing.
    run: kubectl get httproute -A -o jsonpath='{range .items[*]}{.spec.rules[*].backendRefs[*].name}{"\n"}{end}' | grep -c 'flux-operator'
    expect_exact: "0"
  - id: flux-crds-single-stored-version
    why: >-
      The operator's storage-version migrator returns early when a CRD has exactly one stored version, so the
      restart of the operator pod migrates nothing (14 Flux CRDs, each one stored version, 2026-12-12).
    run: kubectl get crd -l app.kubernetes.io/part-of=flux -o jsonpath='{range .items[*]}{.status.storedVersions}{"\n"}{end}' | grep -c ','
    expect_exact: "0"
  - id: target-operator-chart-published
    why: The target operator chart must resolve from the OCI registry the HelmRepository points at.
    run: helm show chart oci://ghcr.io/controlplaneio-fluxcd/charts/flux-operator --version 0.65.0 | grep '^version:'
    expect_exact: "version: 0.65.0"
  - id: target-instance-chart-published
    why: Same, for the instance chart.
    run: helm show chart oci://ghcr.io/controlplaneio-fluxcd/charts/flux-instance --version 0.65.0 | grep '^version:'
    expect_exact: "version: 0.65.0"
  - id: etcd-lease-rule-loaded
    why: >-
      The section 2 a0 etcd window-start gate reads this rule's state; not loaded = the gate cannot fail. Deliberately
      NOT the gate itself: the lease-5xx count and the rule STATE fail by design while etcd stalls (they failed
      2026-12-12; both PASS 2026-12-14), and
      a by-design premise failure would be flagged needs_replan by nightly plan-refine. Same split as
      flux-oci-chart-sources.
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules?rule_name%5B%5D=EtcdLeaseRenewalErrorsHigh' | jq -r '.data.groups[].rules[].name'
    expect_exact: "EtcdLeaseRenewalErrorsHigh"
  - id: cluster-reconciles-clean
    why: >-
      Gate 4.6 asserts notready=0 after the change; a pre-existing not-Ready object would fail it for a
      reason this plan did not cause. Suspended objects excluded, as in FluxResourceNotReady.
    run: >-
      kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A
      -o jsonpath='{range .items[*]}{.spec.suspend}{"/"}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
      | grep -v -e '^true/' -e '^false/True$' -e '^/True$' | wc -l | tr -d ' '
    expect_exact: "0"          # 290 ks+hr total, notready=0 at authoring; one object mid-upgrade -> re-run once before STOP
  - id: edit-anchor-helmreleases
    why: The section 3 sed must match exactly one line per helmrelease (run from the repo root).
    run: >-
      cat kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml
      kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml | grep -c '^      version: 0.64.0$'
    expect_exact: "2"
  - id: edit-anchor-helmfile
    why: The section 3 helmfile sed keys on the two flux chart pins; exactly two lines carry 0.64.0 there.
    run: >-
      grep -c '^    version: 0.64.0$' kubernetes/bootstrap/apps/helmfile.yaml
    expect_exact: "2"
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "sat-attended:2026-12-26"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED weekend_attended, cluster-core flux; window-scheduler dry-run pick); ALONE in the slot: nearly every open plan declares touches.shared monitoring, and a shared slot raises an INTERFERENCE warning (SOP maintenance-windows Test 3)
                                      # 12-19 helm-drift-detection and 12-20 flux-oci-chart-sources slots, and not the
                                      # exclusive 12-27 longhorn-priority-class-critical slot). Any attended slot works only
                                      # if the 2 a0 etcd gate PASSES at its start. Re-measured 2026-12-14 ~09:20 CET:
                                      # lease5xx_6h=84.1, rule=inactive -> both lines PASS (it failed 2026-12-12 at 1267.8,
                                      # firing). Never the nightly (autonomy_override, deny lane).
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/flux-upgrade.md
  - docs/sops/flux-image-automation-push-auth.md
  - docs/sops/maintenance-windows.md
  - docs/sops/disaster-recovery.md
generated: "2026-12-12"
---

# flux-fleet 0.64.0 -> 0.65.0 (flux-operator + flux-instance charts)

## 1. Summary & why held

### 1.1 What changes

Both halves of the Flux control-plane chart family move 0.64.0 -> 0.65.0, **operator first, then
instance, in two commits** (1.6). This plan replaces `flux-fleet-0.64.1` (superseded 2026-12-12; nothing
from it was applied, 0.64.0 is live). The 0.64.0 -> 0.65.0 jump contains every 0.64.1 change, re-measured
below against 0.65.0.

| HelmRelease (ns flux-system) | chart | effect (measured, 1.3) |
|---|---|---|
| `flux-operator` | 0.64.0 -> 0.65.0 | **operator pod rolls** to image `v0.65.0`. Everything else: labels only. No CRD schema change |
| `flux-instance` | 0.64.0 -> 0.65.0 | **labels only** (`helm.sh/chart`, `app.kubernetes.io/version`). FluxInstance spec byte-identical |

`kubernetes/bootstrap/apps/helmfile.yaml` (the DR bootstrap pins) moves with each stage. Flux does not
reconcile that file.

**The distribution does NOT move.** `instance.distribution.version: v2.9.6` is an exact pin in
`instance/helm-values.yaml` (not Renovate-tracked, `docs/sops/flux-upgrade.md` §2), so the six
controllers keep their images. The v0.65.0 operator newly embeds Flux v2.10.2 manifests; that is
irrelevant while the pin is exact (premise `distribution-pin-exact`, measured in 1.4). The distribution
bump to v2.10.x is a separate high-risk plan and is out of scope here.

### 1.2 Why it was held, and what v0.64.0 -> v0.65.0 contains

The hold is structural, not a detected breaking change. `runbooks/auto-update-policy.yaml` denies
`*flux-operator*` and `*flux-instance*` with `lane: weekend-attended`: *"the GitOps controllers that would
revert a bad change are the thing being changed — attended window, sequenced by the flux-fleet plan
(docs/sops/flux-upgrade.md)"*. So `coverage.py` routes it to PLAN, not to Step 0; this plan is needed.

Upstream v0.65.0 (published 2026-12-10 14:55Z, not a prerelease, `Latest`), `gh release view v0.65.0`
and `compare/v0.64.0...v0.65.0` (28 commits, 176 files), read 2026-12-12:

| PR | upstream text | reaches us? |
|---|---|---|
| #1122 (0.64.1) | *"mcp: default to localhost for http transport when not in-cluster"* (`cmd/mcp/main.go`) | **no.** Separate MCP server binary; no MCP Deployment runs in `flux-system` |
| #1127 (0.64.1) | *"cli: migrate `distro mirror` to `cpar.dev`"* | **no.** CLI subcommand, not the operator binary |
| #1128 (0.64.1) | *"web: use impersonation for CEL health checks"* (`internal/web/inventory_objects.go` +141/-23) | **inert.** Runs only when the web UI is asked about an owner that declares `spec.healthCheckExprs`; live 0 of 290 Kustomizations/HelmReleases declare any (premise `no-health-check-exprs`), UI port 9080 behind no HTTPRoute (premise `operator-web-ui-not-routed`). A privilege reduction |
| #1130 | *"lkm: replace Ed25519 with ML-DSA-87 signatures"* (`internal/lkm/*`, `cmd/cli/distro_*`) | **no.** Enterprise license-key verification; the upstream distribution needs no license |
| #1133 | *"Report MCP list errors and align tool descriptions"* (`cmd/mcp/**`) | **no.** MCP binary only |
| #1134 | *"Fix ArtifactGenerator suspend and resume"*: adds `ArtifactGeneratorReconcileAnnotation` / `IsArtifactGeneratorDisabled` to `api/v1/common_types.go` (+12, Go constants and a helper, **no CRD field**), and uses it in `internal/reporter/{metrics,reconcilers,resource_status}.go` (+3/-1 each) and `internal/web/resource_action.go` | **inert.** The reporter change is a disjunct that matches only objects of group `source.extensions.fluxcd.io` carrying that annotation; the ArtifactGenerator CRD is not installed here (premise `no-artifactgenerator-crd`), so `flux_resource_info` labels and FluxReport counts are computed exactly as on v0.64.0. Gate 4.3 measures it |
| — | `config/data/flux/v2.10.2/*` added (embedded Flux v2.10.2) | **no** while `distribution.version` is the exact `v2.9.6` (1.4) |
| — | `config/data/flux-images/*/enterprise-*.yaml` digests | **no** (registry upstream `ghcr.io/fluxcd`, premise `distribution-registry-upstream`) |
| — | dependabot: GitHub Actions, `kubectl` in the CLI Dockerfile, two `web/` npm dev-deps | no (CI / CLI image / dev-only) |
| — | `config/manager/kustomization.yaml` tag `v0.64.0 -> v0.65.0` | this is the image bump |

Not touched upstream (queried on the compare file list, count 0): `go.mod`, `go.sum`, `cmd/operator`,
`internal/builder`, `internal/controller`, `config/crd`. The libraries the operator applies the
controllers with, the builder and the reconcilers are the same code as v0.64.0.

### 1.3 Rendered chart diff with OUR values (measured 2026-12-12)

`helm template` of both charts at 0.64.0 and 0.65.0 with `app/helm-values.yaml` (`--include-crds`) and
`instance/helm-values.yaml`:

- **flux-operator:** 2605 lines at both versions. 62 changed lines: 30 `helm.sh/chart`, 30
  `app.kubernetes.io/version`, and
  ```
  <           image: "ghcr.io/controlplaneio-fluxcd/flux-operator:v0.64.0"
  >           image: "ghcr.io/controlplaneio-fluxcd/flux-operator:v0.65.0"
  ```
  No object added or removed; no CRD schema line changed; args, ports, probes, RBAC rules unchanged.
- **flux-instance:** 51 lines at both versions; the diff is the 2 label lines.

Renovate's own CI on PR #721 agrees: `Flux Local Diff (helmrelease)` and `(kustomization)` pass, `Flate
Render Gate` pass.

### 1.4 Will the six controllers re-render? Measured with the v0.65.0 builder: NO

`flux-operator build instance` (the operator's own builder), `darwin_arm64` release assets, against the
**live FluxInstance spec**, 2026-12-12:

| build | lines | `diff` vs v0.64.0 |
|---|---|---|
| v0.64.0 | 7585 | - |
| v0.65.0 | 7585 | **empty (byte-identical)** |
| **positive control:** v0.65.0 with `version: v2.10.2` | - | 946 lines |

**Strongest evidence: the cluster is ALREADY rendering from the v0.65.0 manifests.** The live
FluxInstance does not use the operator's embedded `config/data`: its spec carries
`distribution.artifact: oci://ghcr.io/controlplaneio-fluxcd/flux-operator-manifests:latest`, and the
operator re-fetches that artifact on every reconcile (`"fetched latest manifests"` in its log). Measured
2026-12-12 against the ghcr registry API (no GitHub API):

| tag | digest | `org.opencontainers.image.revision` | created |
|---|---|---|---|
| `:latest` | `sha256:3d3613fd8c0a...` | `main@sha1:532dbb92...` | 2026-12-11T13:01Z |
| `:v0.65.0` | `sha256:97fa95cfffc3...` | `v0.65.0@sha1:532dbb92...` (same commit) | 2026-12-10T14:43Z |
| `:v0.64.0` | `sha256:ee4ad1e5e312...` | `v0.64.0@sha1:f0962426...` | 2026-11-26 |

Live `.status.lastArtifactRevision` = `sha256:3d3613fd8c0ae157bd9df1315eb838675128a8e2914f340798d40e48eb9683d6`
(= `:latest` = the v0.65.0 commit), `.status.lastAppliedRevision` unchanged at `v2.9.6@sha256:57a1bc1d...`,
FluxInstance Ready=True, and the six controller Deployments are still `generation=3` with pods started
2026-10-25: the v0.65.0-commit manifests have been applied for over a day and rolled nothing. What this
plan changes is only the operator BINARY that applies them. Two consequences: (1) the builder diff above
is corroboration, not the main proof; (2) `:latest` can move under us at any time, so §2 e snapshots
`lastArtifactRevision` and 4.5 prints it: an upstream push mid-window must not be blamed on this plan, nor
this plan's change on it.

Expected: when the new operator pod starts and re-applies the FluxInstance, the server-side apply is a
no-op and **no controller restarts**. Gate 4.4 is the check.

**Verdict:** for breakage the hold is a **false positive**; risk low. The plan exists because of what is
being changed, not because of what the change does.

### 1.5 The control-plane recursion, and the etcd stall

**helm-controller** applies both HelmRelease upgrades and their revert, and it is one of the six
controllers that do not roll:

- **Operator pod broken** (crashloop, bad reporter), controllers untouched: the git revert converges
  through source-controller -> kustomize-controller -> helm-controller. The live HR carries
  `upgrade.remediation.strategy: rollback, retries: 3`, so helm-controller rolls a failed operator
  upgrade back by itself. Loss while down: the `flux_*` metrics.
- **Operator re-applied the controllers into a broken state** (4.4 FAIL plus 4.6 FAIL): Flux cannot
  apply its own revert. Use the Flux-independent path in §5 step 2.

**etcd (new since the 0.64.1 plan).** The cluster is currently stalling: `EtcdLeaseRenewalErrorsHigh` is
**firing** and lease 5xx over 6 h read **1267.8** at authoring (2026-12-12 ~16:30 CET). It already hits
this control plane: the live flux-operator pod lost leader election on 2026-12-09 01:01Z
(`"unable to start manager","error":"leader election lost"`, restart count 1), and each of the six
controllers shows 10 container restarts since 2026-10-25. Under those conditions a helm upgrade can fail
on `etcdserver: request timed out` (remediation rollback), and a leader-election loss of the NEW pod
inside the gates would read as a regression. Both make the result unattributable and degrade the revert
path. Hence the **hard window-start gate 2 a0** (same thresholds and reads as `flux-oci-chart-sources`
§2(0), operator decision 2026-12-12 for that plan): lease 5xx over 6 h below 500 AND the rule
`inactive`. It failed at authoring (above). Re-measured 2026-12-14 ~09:20 CET: `lease5xx_6h=84.1`,
`rule=inactive`, so both lines PASS today; the gate stays as written and is re-run at window start and
before stage B, because the stall has come and gone before.

Execution: the deny rule asks for an attended window; `autonomy_override: human-gated` keeps the plan out
of every unattended lane regardless of `risk: low`. The plan needs an operator GO.

### 1.6 Order: operator first, then instance — and why two commits (not PR #721 as-is)

- The operator chart ships the `fluxinstances.fluxcd.controlplane.io` CRD and the controller that reads
  it; the instance chart renders exactly one `FluxInstance` object (51 lines, 1.3).
- `kubernetes/bootstrap/apps/helmfile.yaml`: `flux-instance` has `needs: ['flux-system/flux-operator']`.
- `instance/helmrelease.yaml`: `dependsOn: flux-operator`; `docs/sops/flux-upgrade.md` §3 and §4 step 4
  drive `hr flux-operator` before `hr flux-instance`.

**One commit does not produce that order here** (repo correction carried from the 0.64.1 plan, still
true): `helm history` (re-read 2026-12-12) shows the instance release upgraded BEFORE the operator on
both previous single-commit bumps: 2026-12-01 instance rev 10 at 21:42:35, operator rev 6 at 21:42:43;
2026-11-03 instance rev 9 at 18:40:15, operator rev 5 at 18:40:18. `dependsOn` only waits for the
dependency to be Ready, which the not-yet-updated operator HR still is. Renovate's #721 is exactly such a
single commit. For 0.65.0 the order is immaterial to correctness (no CRD schema change, labels-only
instance chart), but two commits cost about two minutes, make the order deterministic, and attribute
gates 4.1-4.4 to the operator alone. #721 is closed in §3.3.

## 2. Pre-checks

Run from `/Users/mu/code/cberg-home-nextgen` in zsh. If any check fails, stop and do not commit.

```bash
cd /Users/mu/code/cberg-home-nextgen

# a0) HARD etcd GATE (window start, and again immediately before the stage B push).
#     Both lines must print PASS; anything else = do not start (or do not push stage B), paste both printed
#     values into the window record ("deferred: etcd gate <value> <state>"), set nothing else, defer.
P='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1'
LEASE5XX=$(kubectl get --raw "$P/query?query=sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%2Ccode%3D~%225..%22%7D%5B6h%5D))%20or%20(0%20*%20sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%7D%5B6h%5D)))" | jq -r '.data.result[0].value[1]')
RULESTATE=$(kubectl get --raw "$P/rules?rule_name%5B%5D=EtcdLeaseRenewalErrorsHigh" | jq -r '.data.groups[].rules[].state')
echo "lease5xx_6h=$LEASE5XX rule=$RULESTATE"
python3 -c "import sys; v=sys.argv[1]; print('PASS lease5xx' if v not in ('','null') and float(v) < 500 else 'FAIL lease5xx='+v)" "$LEASE5XX"
test "$RULESTATE" = inactive && echo "PASS alert-inactive" || echo "FAIL alert-state=[$RULESTATE]"
# Measured 2026-12-14 ~09:20 CET: lease5xx_6h=84.11682892906815 rule=inactive -> PASS lease5xx, PASS alert-inactive.
# Earlier, 2026-12-12 ~16:30 CET: lease5xx_6h=1267.8156977930832 rule=firing -> FAIL lease5xx=1267.81..., FAIL alert-state=[firing]
# (the real-world known-bad reading for both lines).
# Known-bad controls (from flux-oci-chart-sources, 2026-12-12): metric renamed -> 'null' -> FAIL; unknown rule_name -> '' -> FAIL.

# a) premises (all 17 must PASS)
.venv/bin/python3 runbooks/plan-premises.py flux-fleet-0.65.0 --require-premises

# b) the PR is still the 0.65.0 one, nothing newer, no local edit in flight
gh pr view 721 --json state,title -q '"\(.state) \(.title)"'
# PASS: "OPEN feat(container): update flux operator group ( 0.64.0 → 0.65.0 )". MERGED -> STOP: someone applied it
# as one commit; skip §3.1/3.2, run section 4 as written, then §3.3. CLOSED with a newer group PR open -> STOP,
# refresh this plan in place (README "When the held target MOVES").
# Title filter, not --search: the fuzzy search also returns #503 ("flate group"). --limit 200: 67 PRs open on 2026-12-12
# and the default limit is 30. The superseded #692 (0.64.1) is still OPEN and is accepted; §3.3 closes it.
FOG=$(gh pr list --state open --limit 200 --json number,title -q '.[]|select(.title|test("flux operator group";"i"))|"\(.number) \(.title)"')
echo "$FOG"
T721='721 feat(container): update flux operator group ( 0.64.0 → 0.65.0 )'
T692='692 fix(container): update flux operator group ( 0.64.0 → 0.64.1 )'
OTHER=$(echo "$FOG" | grep -v -x -F -e "$T721" -e "$T692")
echo "$FOG" | grep -q -x -F -e "$T721" && [ -z "$OTHER" ] && echo PASS_PR_SET || echo "FAIL_PR_SET other=[$OTHER] -> STOP, refresh this plan"
# PASS: PASS_PR_SET (lines 721 ...0.65.0 and, while still open, 692 ...0.64.1; 692 already closed also passes).
# Any OTHER flux-operator-group PR (a newer target), or #721 missing/retitled -> FAIL -> STOP, refresh in place.
# Dry-tested in zsh 2026-12-12 on the open-PR snapshot (-> PASS_PR_SET) and on known-bad copies: an injected
# "760 ... ( 0.64.0 → 0.66.0 )" -> FAIL_PR_SET other=[760 ...]; #721 removed -> FAIL_PR_SET other=[].
git status --short kubernetes/apps/flux-system/flux-operator kubernetes/bootstrap/apps/helmfile.yaml docs/infrastructure.md
# PASS: empty (another session's uncommitted edit to these files -> STOP)

# c) upstream has not yanked or superseded v0.65.0; the target image exists
gh release view v0.65.0 -R controlplaneio-fluxcd/flux-operator --json isPrerelease,isDraft -q '"\(.isPrerelease) \(.isDraft)"'   # PASS: false false
gh release list -R controlplaneio-fluxcd/flux-operator --limit 2   # informational: anything newer -> read its notes first
TOK=$(curl -s "https://ghcr.io/token?scope=repository:controlplaneio-fluxcd/flux-operator:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.oci.image.index.v1+json' \
  https://ghcr.io/v2/controlplaneio-fluxcd/flux-operator/manifests/v0.65.0      # PASS: 200 (measured 200 on 2026-12-12)

# d) repo is at the revision Flux has applied (no in-flight reconcile of a newer commit)
git fetch -q origin
kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}{"\n"}'
git rev-parse origin/main
# PASS: the sha in the artifact revision equals origin/main.

# e) snapshot known-good state OUTSIDE the repo (used by 4.2, 4.4, 4.5 and section 5)
mkdir -p /tmp/flux-fleet-0650 && cd /tmp/flux-fleet-0650
kubectl get deploy -n flux-system source-controller kustomize-controller helm-controller \
  notification-controller image-reflector-controller image-automation-controller \
  -o jsonpath='{range .items[*]}{.metadata.name}{" gen="}{.metadata.generation}{" img="}{.spec.template.spec.containers[0].image}{"\n"}{end}' \
  > ctrl-before.txt
kubectl get pods -n flux-system -l 'app in (source-controller,kustomize-controller,helm-controller,notification-controller,image-reflector-controller,image-automation-controller)' \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.startTime}{"\n"}{end}' > ctrl-pods-before.txt
kubectl get pods -n flux-system -o 'custom-columns=N:.metadata.name,R:.status.containerStatuses[0].restartCount' > restarts-before.txt
wc -l ctrl-before.txt ctrl-pods-before.txt restarts-before.txt   # PASS: 6, 6 and 8 (header + 7 pods)
kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}' > operator-before.txt
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.status.lastAppliedRevision}{"\n"}' > fi-rev-before.txt
# the upstream `:latest` manifests artifact the FluxInstance renders from (1.4); 4.5 compares against it
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.artifact}{" "}{.status.lastArtifactRevision}{"\n"}' | tee fi-artifact-before.txt
# EXPECT: oci://ghcr.io/controlplaneio-fluxcd/flux-operator-manifests:latest sha256:<digest>
# (sha256:3d3613fd8c0ae157bd9df1315eb838675128a8e2914f340798d40e48eb9683d6 on 2026-12-12 = the v0.65.0 commit).
# A different digest is fine (upstream pushed :latest again) but means 1.4's "already rendering v0.65.0" proof is
# stale: run `flux-operator build instance` for both builders once more before stage A, or STOP.
kubectl get crd fluxinstances.fluxcd.controlplane.io fluxreports.fluxcd.controlplane.io \
  resourcesets.fluxcd.controlplane.io resourcesetinputproviders.fluxcd.controlplane.io -o yaml > operator-crds-before.yaml
helm history flux-operator -n flux-system --max 3 > helm-op-before.txt
helm history flux-instance -n flux-system --max 3 > helm-inst-before.txt
tail -1 helm-op-before.txt; tail -1 helm-inst-before.txt
# EXPECT (measured 2026-12-12): flux-operator rev 6 deployed flux-operator-0.64.0;
#                               flux-instance rev 10 deployed flux-instance-0.64.0.
# If the numbers differ, write the real ones down: section 5 step 2 uses them.
# Break-glass material for §5 step 2c: known-good controller manifests from the v0.64.0 builder
gh release download v0.64.0 -R controlplaneio-fluxcd/flux-operator -p 'flux-operator_0.64.0_darwin_arm64.tar.gz' -D cli-0640 --clobber
tar -xzf cli-0640/flux-operator_0.64.0_darwin_arm64.tar.gz -C cli-0640
kubectl get fluxinstance flux -n flux-system -o json \
  | /Users/mu/code/cberg-home-nextgen/.venv/bin/python3 -I -c 'import sys,json,yaml; d=json.load(sys.stdin); print(yaml.safe_dump({"apiVersion":d["apiVersion"],"kind":d["kind"],"metadata":{"name":"flux","namespace":"flux-system"},"spec":d["spec"]}))' > fi.yaml
./cli-0640/flux-operator build instance -f fi.yaml > known-good-controllers.yaml
wc -l known-good-controllers.yaml     # PASS: 7585 (measured 2026-12-12). 0 or an error -> STOP: no break-glass material.
cd /Users/mu/code/cberg-home-nextgen

# f) Prometheus baseline for the flux_* instrument (port-forward by PID, never kill %1)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
pq() { curl -s --get http://localhost:19090/api/v1/query --data-urlencode "query=$1" \
  | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "EMPTY")'; }
# Compare helpers used here and in 4.3 / 4.6 (dry-tested 2026-12-14 on live query output and on known-bad copies;
# results quoted at 4.3 and 4.6). Both read the baselines written below, never hardcoded figures.
cat > /tmp/flux-fleet-0650/kinds_cmp.py <<'EOF'
import sys, json
b = json.load(open("/tmp/flux-fleet-0650/kinds-before.json"))
a = {r["metric"]["kind"]: int(r["value"][1]) for r in json.load(sys.stdin)["data"]["result"]}
bad = ["%s %s %s" % (k, b.get(k, "-"), a.get(k, "-")) for k in sorted(set(a) | set(b))
       if k not in a or k not in b or abs(a[k] - b[k]) > 3]
if not a or not b:
    print("FAIL_KINDS EMPTY before=%d after=%d" % (len(b), len(a)))
elif bad:
    for x in bad:
        print("FAIL_KINDS", x)
else:
    print("PASS_KINDS %d kinds, each within +/-3 of kinds-before.json" % len(a))
EOF
cat > /tmp/flux-fleet-0650/nr_cmp.py <<'EOF'
import sys, json, re
before = {tuple(l.split()[:2]) for l in open("/tmp/flux-fleet-0650/notready-before.txt") if l.strip()}
bad, up = [], []
for r in json.load(sys.stdin)["data"]["result"]:
    m = r["metric"]
    k = (m.get("kind", "?"), m.get("exported_namespace", "?") + "/" + m.get("name", "?"))
    if k in before:
        continue
    line = " ".join(k + (m.get("reason", ""), m.get("alertname", ""))).strip()
    src = k[0] in ("HelmRepository", "OCIRepository", "ImageRepository")
    (up if src and re.search("index|fetch|pull|scan", m.get("reason", ""), re.I) else bad).append(line)
for l in up:
    print("UPSTREAM", l)
print("PASS_NOTREADY_SET" if not bad else "FAIL_NOTREADY_SET " + "; ".join(bad))
EOF
pq 'count(flux_resource_info)' | tee /tmp/flux-fleet-0650/series-before.txt   # 496 on 2026-12-14 (485 on 2026-12-12)
pq 'count(count by (kind) (flux_resource_info))'                              # PASS: 10 (measured 10)
# Per-kind baseline for gate 4.3, taken NOW (the fleet grows between authoring and window: +4 Kustomizations 12-12 -> 12-14)
curl -s --get http://localhost:19090/api/v1/query --data-urlencode 'query=count by (kind) (flux_resource_info)' \
  | python3 -c 'import sys,json; print(json.dumps({r["metric"]["kind"]:int(r["value"][1]) for r in json.load(sys.stdin)["data"]["result"]}))' \
  > /tmp/flux-fleet-0650/kinds-before.json
python3 -c 'import json; d=json.load(open("/tmp/flux-fleet-0650/kinds-before.json")); print("PASS_KINDS_BASELINE" if len(d)==10 else "FAIL_KINDS_BASELINE %s" % d)'
# PASS: PASS_KINDS_BASELINE (10 kinds on 2026-12-14). FAIL (empty file, Prometheus error, or a kind missing) -> STOP:
# gate 4.3 would have no baseline.
pq 'count(flux_resource_info{suspended="True"})' | tee /tmp/flux-fleet-0650/suspended-before.txt   # baseline for 4.3 (1 on 2026-12-12 and 2026-12-14; record whatever it prints)
# Not-ready set at window start: RECORDED, not required empty. Upstream sources flap on their own: 2026-12-14
# 08:07Z-08:20Z this held `HelmRepository flux-system/open-webui IndexationFailed` ("empty index.yaml" from
# upstream) while the ks/hr notready count was 0; at 08:20Z it read empty again.
curl -s --get http://localhost:19090/api/v1/query --data-urlencode 'query=flux_resource_info{ready="False",suspended="False"}' \
  | python3 -c 'import sys,json; [print(m.get("kind","?"), m.get("exported_namespace","?")+"/"+m.get("name","?"), m.get("reason","")) for m in (r["metric"] for r in json.load(sys.stdin)["data"]["result"])]' \
  | sort -u | tee /tmp/flux-fleet-0650/notready-before.txt
# PASS: empty, or only source kinds (HelmRepository / OCIRepository / ImageRepository) with a fetch/index reason.
# A Kustomization or HelmRelease line contradicts premise cluster-reconciles-clean -> wait 2 min, re-run, then STOP.
# A GitRepository line is the revert path itself (FluxSourceStalled) -> STOP.
pq 'count(flux_operator_info{version="v0.64.0"})'                             # PASS: 1
pq 'count(flux_operator_info{version="v0.65.0"})'                             # PASS: EMPTY  <- negative control for gate 4.2
pq 'max_over_time(count(flux_resource_info{ready="False",suspended="False"})[14d:10m])'   # POSITIVE CONTROL for 4.6: non-EMPTY (36 on 2026-12-12, 51 on 2026-12-14); EMPTY -> the ready="False" gate cannot fail, STOP
pq 'count(count_over_time(ALERTS{alertname="FluxResourceNotReady"}[14d]))'    # POSITIVE CONTROL for the 4.6 ALERTS gate: non-EMPTY (1086 on 2026-12-12); EMPTY -> retry [30d]; still EMPTY -> the 4.6 ALERTS line is informational only
# Firing Flux alerts at window start: only on objects in the recorded not-ready set (or an upstream source fetch).
curl -s --get http://localhost:19090/api/v1/query --data-urlencode 'query=ALERTS{alertname=~"Flux.*",alertstate="firing"}' \
  | python3 -I /tmp/flux-fleet-0650/nr_cmp.py
# PASS: PASS_NOTREADY_SET (UPSTREAM lines allowed: record them). FAIL_NOTREADY_SET -> STOP. A FluxMetricsAbsent
# alert has no kind/name and always lands in FAIL (dry-tested).
pq 'max(container_memory_working_set_bytes{namespace="flux-system",container="manager",pod=~"flux-operator-.*"})' | tee /tmp/flux-fleet-0650/opmem-before.txt   # 212836352 (~203 MiB) at authoring
kill $PF 2>/dev/null
# KNOWN-BAD CONTROL for gate 4.2's error/panic log count (an absence condition must be shown able to match):
# the identical grep against the operator's PREVIOUS container (the 2026-12-09 leader-election crash).
kubectl logs deploy/flux-operator -n flux-system --previous | grep -c -i -e '"level":"error"' -e 'panic'
# PASS: non-zero (printed 4 on 2026-12-12: three leaderelection "Error retrieving lease lock" + the setup
# "unable to start manager","error":"leader election lost"). If --previous is gone (no previous container: the
# command prints an error on stderr and the count 0), replay the same grep on the current container:
kubectl logs deploy/flux-operator -n flux-system --since=72h | grep -c -i -e '"level":"error"' -e 'panic'
# PASS: non-zero (printed 5 on 2026-12-12, all logger "leaderelection"). Both 0 (a quiet etcd) -> last resort, the
# grep against the verbatim 2026-12-09 operator line, which proves the pattern still matches the JSON log format:
printf '%s\n' '{"level":"error","ts":"2026-12-09T01:01:15.251Z","logger":"setup","msg":"unable to start manager","error":"leader election lost"}' | grep -c -i -e '"level":"error"' -e 'panic'
# PASS: 1. Record which of the three supplied the control.
# Fleet-size baseline for gate 4.6 (never compare against a hardcoded total; 290 at authoring)
kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o json \
  | python3 -c 'import sys,json; it=json.load(sys.stdin)["items"]; bad=[i["metadata"]["namespace"]+"/"+i["metadata"]["name"] for i in it if not i["spec"].get("suspend") and not any(c["type"]=="Ready" and c["status"]=="True" for c in i.get("status",{}).get("conditions",[]))]; print("total=%d notready=%d %s" % (len(it), len(bad), bad))' | tee /tmp/flux-fleet-0650/total-before.txt
# PASS: notready=0. One object mid-upgrade -> wait 2 min and re-run before STOP.

# g) push path works (the rollback is a push)
git push --dry-run origin main && echo PUSH_OK

# h) same-night instrument check: no kube-prometheus-stack change in this window (it rolls the instrument 2 f / 4 read)
.venv/bin/python3 runbooks/maintenance-plan.py --open --skip-coverage | grep -i -e 'kube-prometheus' | grep -v -e superseded -e executed
# --skip-coverage: the grep needs plan status only; without it the call runs coverage.py against the shared GitHub token mid-window.
gh pr list --state open --search "kube-prometheus-stack" --json number,title -q '.[]|"\(.number) \(.title)"'
# PASS: no kps plan scheduled into THIS window, and Step 0 of this window did not merge a kps PR
# (check the Step 0 record). Otherwise run this plan only after Prometheus is Ready again and re-take 2 f.
```

**Not done, and why.** `flux-upgrade.md` §4 step 2 sets `retries: 0` / `cleanupOnFail: false` so that
helm remediation cannot half-revert a **six-controller roll**. No controller rolls here (1.4). The only
workload that rolls is the operator Deployment, and an automatic helm rollback of it to 0.64.0 is the
failure mode we want, not a hazard. Gate 4.1 detects one if it happens. The SOP's distribution edit, CRD
storage migration (Example B) and strict-substitution handling (Example C) do not apply: the
distribution does not move.

## 3. Steps

All edits were dry-tested on scratch copies on macOS (BSD sed) on 2026-12-12; the resulting diff lines
are quoted with each step.

### 3.1 Stage A: flux-operator chart 0.64.0 -> 0.65.0

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's/^      version: 0\.64\.0$/      version: 0.65.0/' \
  kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml
sed -i '' -e '/charts\/flux-operator$/{n;s/^    version: 0\.64\.0$/    version: 0.65.0/;}' \
  kubernetes/bootstrap/apps/helmfile.yaml
git diff --stat -- kubernetes/apps/flux-system/flux-operator/ kubernetes/bootstrap/apps/helmfile.yaml
# EXPECT (dry-tested): 2 files, 2 insertions, 2 deletions:
#   app/helmrelease.yaml  12c12  <       version: 0.64.0  >       version: 0.65.0
#   helmfile.yaml         41c41  <     version: 0.64.0    >     version: 0.65.0
kubeconform -summary -ignore-missing-schemas kubernetes/apps/flux-system/flux-operator/
cat > /tmp/flux-fleet-0650/msg-a.txt <<'EOF'
fix(flux): flux-operator chart 0.64.0 -> 0.65.0 (plan flux-fleet-0.65.0, stage A)

Operator image v0.64.0 -> v0.65.0. Rendered diff is the image tag plus
chart labels; no CRD schema change. Distribution stays v2.9.6.
Supersedes Renovate #721 (applied as two ordered commits).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml \
  kubernetes/bootstrap/apps/helmfile.yaml -F /tmp/flux-fleet-0650/msg-a.txt
git log -1 --format=%s          # MUST be the subject above (shared-worktree message-swap guard); amend before push if not
git show --stat HEAD            # MUST list exactly the two files
git rev-parse HEAD > /tmp/flux-fleet-0650/sha-a.txt
date -u +%Y-%m-%dT%H:%M:%SZ > /tmp/flux-fleet-0650/push-a-time.txt
```
```bash
git push origin main
```

Propagation: GitHub webhook -> `httproute/flux-webhook` -> `receiver/github-receiver` -> GitRepository
`flux-system` -> Kustomization `flux-operator` -> helm-controller upgrades `hr/flux-operator`. Observe;
do not force unless stalled:

```bash
for i in $(seq 1 20); do
  R=$(kubectl get hr -n flux-system flux-operator -o jsonpath='{.status.history[0].chartVersion}')
  echo "$(date +%T) $R"; [ "$R" = "0.65.0" ] && break; sleep 30
done
[ "$R" = "0.65.0" ] && echo PROPAGATED_A || echo "NOT_PROPAGATED after 10 min -> run the reconcile lines below"
# Only if not propagated (webhook did not fire); order per docs/sops/flux-upgrade.md §4 step 4:
#   flux reconcile source git flux-system -n flux-system
#   flux reconcile ks flux-operator -n flux-system
#   flux reconcile hr flux-operator -n flux-system
```

**Run gates 4.1 (operator row), 4.2, 4.3 and 4.4 now.** Any FAIL -> §5, and do not start stage B.

### 3.2 Stage B: flux-instance chart 0.64.0 -> 0.65.0

Re-run the 2 a0 etcd gate first; a FAIL now stops here (stage A stays: it is green and independently
correct; record "stage B deferred: etcd gate <value> <state>" and finish stage B in the next attended slot).

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's/^      version: 0\.64\.0$/      version: 0.65.0/' \
  kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml
sed -i '' -e '/charts\/flux-instance$/{n;s/^    version: 0\.64\.0$/    version: 0.65.0/;}' \
  kubernetes/bootstrap/apps/helmfile.yaml
git diff --stat -- kubernetes/apps/flux-system/flux-operator/ kubernetes/bootstrap/apps/helmfile.yaml
# EXPECT (dry-tested): 2 files, 2 insertions, 2 deletions:
#   instance/helmrelease.yaml  12c12  <       version: 0.64.0  >       version: 0.65.0
#   helmfile.yaml              48c48  <     version: 0.64.0    >     version: 0.65.0
grep -c '^    version: 0.64.0$' kubernetes/bootstrap/apps/helmfile.yaml    # EXPECT: 0 (both flux pins moved; dry-tested 0)
cat > /tmp/flux-fleet-0650/msg-b.txt <<'EOF'
fix(flux): flux-instance chart 0.64.0 -> 0.65.0 (plan flux-fleet-0.65.0, stage B)

Labels only; FluxInstance spec unchanged, distribution stays v2.9.6.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml \
  kubernetes/bootstrap/apps/helmfile.yaml -F /tmp/flux-fleet-0650/msg-b.txt
git log -1 --format=%s          # MUST be the stage B subject; amend before push if not
git show --stat HEAD            # MUST list exactly the two files
git rev-parse HEAD > /tmp/flux-fleet-0650/sha-b.txt
```
```bash
git push origin main
```
```bash
for i in $(seq 1 20); do
  R=$(kubectl get hr -n flux-system flux-instance -o jsonpath='{.status.history[0].chartVersion}')
  echo "$(date +%T) $R"; [ "$R" = "0.65.0" ] && break; sleep 30
done
[ "$R" = "0.65.0" ] && echo PROPAGATED_B || echo "NOT_PROPAGATED after 10 min -> flux reconcile source git flux-system / ks flux-instance / hr flux-instance (all -n flux-system)"
```

**Run gates 4.1 (both rows), 4.4 again, 4.5 and 4.6.**

### 3.3 Follow-up (ONLY after section 4 is fully green)

`docs/infrastructure.md` still says 0.62.1 in three places (lines 113, 114, 136 at authoring; this is
what findings F-f9f9c236 and F-29578460 report). Dry-tested on a scratch copy: exactly these 3 lines
change, each to `0.65.0`:
```
> | 4 | Flux Operator | `oci://ghcr.io/controlplaneio-fluxcd/charts/flux-operator` | 0.65.0 | flux-system |
> | 5 | Flux Instance | `oci://ghcr.io/controlplaneio-fluxcd/charts/flux-instance` | 0.65.0 | flux-system |
> > **Note:** Flux distribution is v2.9.6 (flux-operator/flux-instance chart 0.65.0). ...
```

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' -e 's#^\(| [45] | Flux [A-Za-z]* | `oci://ghcr.io/controlplaneio-fluxcd/charts/flux-[a-z]*` | \)0\.62\.1 |#\10.65.0 |#' \
          -e 's#(flux-operator/flux-instance chart 0\.62\.1)#(flux-operator/flux-instance chart 0.65.0)#' \
  docs/infrastructure.md
git diff --stat -- docs/infrastructure.md   # EXPECT: 1 file, 3 insertions, 3 deletions. 0 -> the lines moved; edit by hand
cat > /tmp/flux-fleet-0650/msg-docs.txt <<'EOF'
docs(flux): infrastructure.md to flux charts 0.65.0

No cluster effect. Plan flux-fleet-0.65.0.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only docs/infrastructure.md -F /tmp/flux-fleet-0650/msg-docs.txt
git log -1 --format=%s && git show --stat HEAD
git rev-parse HEAD > /tmp/flux-fleet-0650/sha-docs.txt
```
```bash
git push origin main
```

Then close both Renovate PRs of the group (the superseded #692 is still OPEN, §2 b):

```bash
gh pr close 721 --comment "Applied by plan flux-fleet-0.65.0 as two ordered commits (operator, then instance)"
gh pr close 692 --comment "Superseded by 0.65.0 (plan flux-fleet-0.65.0)"
```

Retire this plan file per `runbooks/maintenance/plans/README.md`, and close the findings in `finding_refs`
(agent-attached rows do not auto-close), in a call separate from any `git commit`. `finding close`
requires `--reason` (argparse, verified with `finding close --help` 2026-12-14); each version row gets the
commit that resolved it (F-60f2b033 = "flux-operator: chart 0.64.0 → 0.65.0 (minor)", F-703d6382 =
"flux-instance: chart 0.64.0 → 0.65.0 (minor)"; F-27edfe65 / F-454a5bef = the superseded
"...: chart 0.64.0 → 0.64.1 (patch)" rows; F-f9f9c236 / F-29578460 = the docs/infrastructure.md rows for
operator / instance; titles re-read 2026-12-14). No `exit` on a failed DSN: in the operator's interactive
zsh it closes the shell.

```bash
source runbooks/lib/sweep-pg-dsn.sh
if sweep_pg_dsn_up; then
  R='flux-operator/flux-instance charts 0.65.0 live (plan flux-fleet-0.65.0)'
  RS='superseded by 0.65.0: this 0.64.1 row was never applied; flux-operator/flux-instance charts 0.65.0 live (plan flux-fleet-0.65.0)'
  .venv/bin/python3 runbooks/policy-cli.py finding close F-60f2b033 --reason "$R" --commit $(cat /tmp/flux-fleet-0650/sha-a.txt)
  .venv/bin/python3 runbooks/policy-cli.py finding close F-703d6382 --reason "$R" --commit $(cat /tmp/flux-fleet-0650/sha-b.txt)
  .venv/bin/python3 runbooks/policy-cli.py finding close F-27edfe65 --reason "$RS" --commit $(cat /tmp/flux-fleet-0650/sha-a.txt)
  .venv/bin/python3 runbooks/policy-cli.py finding close F-454a5bef --reason "$RS" --commit $(cat /tmp/flux-fleet-0650/sha-b.txt)
  .venv/bin/python3 runbooks/policy-cli.py finding close F-f9f9c236 --reason "$R; docs/infrastructure.md updated" --commit $(cat /tmp/flux-fleet-0650/sha-docs.txt)
  .venv/bin/python3 runbooks/policy-cli.py finding close F-29578460 --reason "$R; docs/infrastructure.md updated" --commit $(cat /tmp/flux-fleet-0650/sha-docs.txt)
else
  echo "DSN not up: findings NOT closed, record it in the window record"
fi
sweep_pg_dsn_down
# Read each command's FULL output (not tail -1). A refusal naming a rename (the sweep re-titled the row to 0.65.0)
# -> re-run that one close with --follow-rename.
```

## 4. Verification

Each gate states what its failure prints. Re-establish the Prometheus port-forward (the `PF=$!` form from
2 f) and re-define `pq` first.

### 4.1 Releases deployed at 0.65.0, no remediation rollback

```bash
kubectl get hr -n flux-system flux-operator flux-instance \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.history[0].chartVersion}{" "}{.status.history[0].status}{" "}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
helm history flux-operator -n flux-system --max 2
helm history flux-instance -n flux-system --max 2
```
- **PASS after stage A:** `flux-operator 0.65.0 deployed True` (helm rev 7, `flux-operator-0.65.0`,
  "Upgrade complete") and `flux-instance 0.64.0 deployed True`.
- **PASS after stage B:** both rows `0.65.0 deployed True`; instance helm rev 11 `flux-instance-0.65.0`.
- **FAIL looks like:** chartVersion `0.64.0` with a newer revision described as `Rollback to 6`
  (remediation fired); `Ready False` with `upgrade retries exhausted`; a HelmChart fetch error for 0.65.0.
  A failed upgrade whose message contains `etcdserver: request timed out` is the etcd stall (1.5), not the
  chart: record it, it still goes to §5 step 1 (the revert is a no-op if remediation already rolled back),
  and the plan defers.

### 4.2 The operator serving metrics IS the new build

```bash
kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}{" avail="}{.status.availableReplicas}{"\n"}'
kubectl get pods -n flux-system -l app.kubernetes.io/name=flux-operator \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.containers[0].image}{" "}{.status.phase}{" ready="}{.status.containerStatuses[0].ready}{" restarts="}{.status.containerStatuses[0].restartCount}{" started="}{.status.startTime}{"\n"}{end}'
cat /tmp/flux-fleet-0650/push-a-time.txt
sleep 60   # one scrape interval after the new pod is Ready
pq 'count(flux_operator_info{version="v0.65.0"})'
pq 'count(flux_operator_info{version="v0.64.0"})'
pq 'up{namespace="flux-system",pod=~"flux-operator-.*"}'
kubectl logs deploy/flux-operator -n flux-system --since=10m | grep -c -i -e '"level":"error"' -e 'panic'
```
- **PASS:**
  - Deployment line `ghcr.io/controlplaneio-fluxcd/flux-operator:v0.65.0 avail=1`;
  - exactly one pod, its own image `...:v0.65.0`, `Running ready=true restarts=0`, `started=` later than
    the stage A push time printed (the pod line, not the Deployment line, proves the NEW generation is the
    one that is Ready);
  - `flux_operator_info` returns `1` for `v0.65.0` and `EMPTY` for `v0.64.0`; `up` returns `1`;
  - the error/panic count is `0`. This absence condition can fail: the identical grep printed `4` against
    the previous container on 2026-12-12 (known-bad control, §2 f).
- **FAIL looks like:**
  - a pod line still showing `v0.64.0`, or two pod lines (rollout stuck; `ImagePullBackOff` in
    `kubectl describe pod`);
  - `ready=false` or rising restarts;
  - `v0.65.0` -> `EMPTY`. This gate can fail: at authoring this exact query returned `EMPTY` and the
    `v0.64.0` query returned `1`. EMPTY for BOTH, or `up` EMPTY/0: the scrape is broken; treat as FAIL;
  - a non-zero log count: read the lines.
- **Attribution for `restarts>=1` or `leaderelection` error lines** (this cluster's known etcd symptom,
  1.5): `kubectl logs deploy/flux-operator -n flux-system --previous | tail -3`. If the last line is
  `"unable to start manager","error":"leader election lost"` preceded by `Failed to renew lease`, it is
  the etcd stall, not v0.65.0: record it, do not revert, and do not start stage B (the 2 a0 gate would
  now fail). Any other termination reason (panic, OOMKilled, a startup error) is a FAIL -> §5.

CONTROL: metric flux_operator_info — the `count` with `version="v0.65.0"` must be exactly 1 after the roll, and the v0.64.0 series must be gone.

### 4.3 The operator still reports the whole fleet (contents, not shape)

```bash
pq 'count(flux_resource_info)'; cat /tmp/flux-fleet-0650/series-before.txt
curl -s --get http://localhost:19090/api/v1/query --data-urlencode 'query=count by (kind) (flux_resource_info)' \
  | python3 -I /tmp/flux-fleet-0650/kinds_cmp.py
pq 'count(flux_resource_info{suspended="True"})'; cat /tmp/flux-fleet-0650/suspended-before.txt
```
CONTENTS ASSERTION: the new operator's report of every Flux object is complete and its suspension
labelling unchanged (the reporter is the one operator-binary path 0.65.0 touched, PR 1134) — measured by
`count(flux_resource_info)`, its per-kind breakdown and the `suspended="True"` count from a scrape taken
after the new pod started, compared to the baselines taken in 2 f at window start
(`series-before.txt`, `kinds-before.json`, `suspended-before.txt`). Informational only, never the
comparison: 2026-12-14 read 496 series (Kustomization 167, HelmRelease 129, HelmChart 121, HelmRepository 37,
ImagePolicy 12, ImageRepository 11, ImageUpdateAutomation 10, GitRepository 4, OCIRepository 4, Receiver 1);
2026-12-12 read 485 (Kustomization 163, HelmRelease 127, HelmChart 119, ...). The fleet grows between
authoring and window, which is why the per-kind gate compares against the window-start file.

- **PASS:** count within +/-5 of `series-before.txt` AND the compare prints
  `PASS_KINDS 10 kinds, each within +/-3 of kinds-before.json` (each kind within +/-3 of its value in
  `/tmp/flux-fleet-0650/kinds-before.json`, and the same set of kinds: an `ArtifactGenerator` row would
  falsify premise `no-artifactgenerator-crd`); the `suspended="True"` count equals
  `/tmp/flux-fleet-0650/suspended-before.txt` (EMPTY on both sides is a match only because 4.3's first line
  is non-EMPTY).
- **FAIL looks like:** `EMPTY` (reporter or scrape broken; never a pass here); a count far below the
  baseline; any `FAIL_KINDS <kind> <before> <after>` line (`-` = kind absent on that side), or
  `FAIL_KINDS EMPTY before=N after=M`; a suspended count that moved without a matching `spec.suspend`
  change in git.
- **The compare can fail (dry-tested 2026-12-14** on the live `count by (kind)` output as both baseline and
  result, then on edited copies of the result): unchanged -> `PASS_KINDS 10 kinds`; Kustomization +3 ->
  PASS; Kustomization +4 -> `FAIL_KINDS Kustomization 167 171`; HelmChart removed -> `FAIL_KINDS HelmChart 121 -`;
  an added ArtifactGenerator -> `FAIL_KINDS ArtifactGenerator - 1`; an empty result ->
  `FAIL_KINDS EMPTY before=10 after=0`; an empty baseline -> `FAIL_KINDS EMPTY before=0 after=10`. With the
  old hardcoded 2026-12-12 figures as baseline, the unchanged healthy 2026-12-14 fleet printed
  `FAIL_KINDS Kustomization 163 167`: the defect this baseline fixes.

CONTROL: metric flux_resource_info — the `count()` floor is baseline-5, with the same kinds as kinds-before.json, each within +/-3. This series is also the input to FluxResourceNotReady / FluxSourceStalled / FluxMetricsAbsent.

### 4.4 The six controllers did NOT roll (the plan's central claim)

```bash
kubectl get deploy -n flux-system source-controller kustomize-controller helm-controller \
  notification-controller image-reflector-controller image-automation-controller \
  -o jsonpath='{range .items[*]}{.metadata.name}{" gen="}{.metadata.generation}{" img="}{.spec.template.spec.containers[0].image}{"\n"}{end}' \
  | diff /tmp/flux-fleet-0650/ctrl-before.txt - && echo CONTROLLERS_UNCHANGED
kubectl get pods -n flux-system -l 'app in (source-controller,kustomize-controller,helm-controller,notification-controller,image-reflector-controller,image-automation-controller)' \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.startTime}{"\n"}{end}' \
  | diff /tmp/flux-fleet-0650/ctrl-pods-before.txt - && echo CONTROLLER_PODS_UNCHANGED
kubectl get pods -n flux-system -o 'custom-columns=N:.metadata.name,R:.status.containerStatuses[0].restartCount' \
  | diff /tmp/flux-fleet-0650/restarts-before.txt - ; echo "(restart diff above: informational, see below)"
```
- **PASS:** both `..._UNCHANGED` lines print (after stage A, and again after stage B).
- **FAIL looks like:** a diff hunk showing a higher `gen=`, a different image digest, or a new pod
  name/startTime, and the `_UNCHANGED` line missing. The 0.65.0 operator re-applied the controllers (1.4
  is wrong). Not an outage on its own (check 4.6), but the premise is falsified: stop, record the diff, do
  not start stage B or 3.3, decide revert-vs-keep with the operator. The `diff` is an exact-string
  compare, so any generation or digest change prints. A controller pod rescheduled for an unrelated reason
  (node event) also prints here: check `kubectl get events -n flux-system` before attributing it.
- The restart-count diff is NOT part of PASS: a container restart keeps the pod's `startTime`, and under
  the etcd stall controllers lose leader election on their own (10 restarts each since 2026-10-25). The
  operator pod line always differs (new pod). A controller whose restart count rose: read
  `kubectl logs -n flux-system <pod> --previous | tail -3`; `leader election lost` = etcd, record it;
  anything else = investigate before stage B.

### 4.5 FluxInstance applied the SAME distribution, spec intact

```bash
kubectl get fluxinstance -n flux-system flux \
  -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{" "}{.status.lastAppliedRevision}{"\n"}'
cat /tmp/flux-fleet-0650/fi-rev-before.txt
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.artifact}{" "}{.status.lastArtifactRevision}{"\n"}'
cat /tmp/flux-fleet-0650/fi-artifact-before.txt
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.sync.pullSecret}{"|"}{.spec.distribution.version}{"\n"}'
kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.spec.secretRef.name}{"|"}{.spec.ignore}{"\n"}'
pq 'count(flux_instance_info{ready="True",revision="v2.9.6@sha256:57a1bc1dd355767dbce6a429dfe13fecb8c8cd2910543218861d897bac0d6f15"})'
```
- **PASS:** first line `True v2.9.6@sha256:57a1bc1d...`, identical to the saved revision; the artifact
  line identical to `fi-artifact-before.txt` (same `:latest` URL, same `sha256:` digest); then
  `flux-system-git-auth|v2.9.6`; GitRepository shows `flux-system-git-auth|` followed by an ignore block
  containing `!/kubernetes`; the PromQL returns `1` (measured `1` on 2026-12-12).
- **FAIL looks like:** any `v2.10` revision (the operator moved the distribution: a full controller roll
  this plan does not cover; revert immediately, §5); `False` with an apply error; an empty `pullSecret`
  (silent-prune failure, `docs/sops/flux-image-automation-push-auth.md`); an ignore block without
  `!/kubernetes`; PromQL `EMPTY`.
- **Attribution, artifact line differs:** upstream pushed a new `:latest` manifests artifact during the
  window. That is NOT this plan's change and is not by itself a FAIL. But if 4.4 also failed, the
  controller roll is attributed to the new artifact, not to the v0.65.0 operator binary: a revert of this
  plan would not undo it. Record both digests, do not start stage B or 3.3, decide with the operator. The
  comparison can fail: `:v0.64.0` of the same repo is `sha256:ee4ad1e5...` while `:latest` is
  `sha256:3d3613fd...` (ghcr registry API, 2026-12-12), so any artifact change shows as a different digest.
  Artifact line identical and 4.4 FAIL -> the new binary re-applied the controllers (1.4 wrong), as 4.4 says.

CONTROL: metric flux_instance_info — the `count` with ready="True" and the exact v2.9.6 digest revision label must be 1.

### 4.6 The cluster still reconciles end to end (10-minute soak)

```bash
sleep 600
kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o json \
  | python3 -c 'import sys,json; it=json.load(sys.stdin)["items"]; bad=[i["metadata"]["namespace"]+"/"+i["metadata"]["name"] for i in it if not i["spec"].get("suspend") and not any(c["type"]=="Ready" and c["status"]=="True" for c in i.get("status",{}).get("conditions",[]))]; print("total=%d notready=%d %s" % (len(it), len(bad), bad))' | tee /tmp/flux-fleet-0650/total-after.txt
cat /tmp/flux-fleet-0650/total-before.txt
cat /tmp/flux-fleet-0650/notready-before.txt
curl -s --get http://localhost:19090/api/v1/query --data-urlencode 'query=flux_resource_info{ready="False",suspended="False"}' \
  | python3 -I /tmp/flux-fleet-0650/nr_cmp.py
curl -s --get http://localhost:19090/api/v1/query --data-urlencode 'query=ALERTS{alertname=~"FluxResourceNotReady|FluxSourceStalled|FluxMetricsAbsent",alertstate=~"pending|firing"}' \
  | python3 -I /tmp/flux-fleet-0650/nr_cmp.py
pq 'max(container_memory_working_set_bytes{namespace="flux-system",container="manager",pod=~"flux-operator-.*"})'; cat /tmp/flux-fleet-0650/opmem-before.txt
kubectl get ks -n flux-system flux-system cluster-apps flux-operator flux-instance \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.lastAppliedRevision}{"\n"}{end}'
cat /tmp/flux-fleet-0650/sha-b.txt
kill $PF 2>/dev/null
```
- **PASS:** `notready=0` and `total` within +/-3 of the 2 f baseline; both compare lines print
  `PASS_NOTREADY_SET`, i.e. no not-Ready object and no pending/firing Flux alert on a kind/name outside the
  2 f set in `notready-before.txt` (a pass only because 4.3 proved the series exist and the 2 f positive
  controls proved both queries can match); operator memory below 512 MB (baseline ~203 MiB); all four
  Kustomizations at `refs/heads/main@sha1:<stage B sha or later>`. The last point is the end-to-end proof:
  the stage B commit itself travelled webhook/source -> kustomize -> helm after the operator was replaced.
- **UPSTREAM lines are not a rollback trigger.** A NEW not-Ready HelmRepository / OCIRepository /
  ImageRepository whose reason matches index/fetch/pull/scan (e.g. `IndexationFailed`, the 2026-12-14
  open-webui "empty index.yaml") prints `UPSTREAM <kind> <ns/name> <reason> [alertname]` and still
  `PASS_NOTREADY_SET`: source-controller fetches sources, not the operator, and 4.4 proved
  source-controller did not change. Record the lines in the window record. Any other reason on a source
  kind (e.g. `AuthenticationFailed`) is not exempt.
- **FAIL looks like:** `notready=N [ns/name...]`; `FAIL_NOTREADY_SET <kind> <ns/name> <reason> [alertname]`
  (a new not-Ready Kustomization/HelmRelease/HelmChart, any GitRepository, or a `FluxMetricsAbsent` alert,
  which has no kind/name and prints `? ?/?  FluxMetricsAbsent`); memory approaching the limit; a
  Kustomization still on a pre-stage-B sha (reconciliation stalled). A not-Ready object whose message is
  `etcdserver: request timed out` is the etcd stall: wait one more interval and re-run once before
  calling it a FAIL.
- **The compare can fail (dry-tested 2026-12-14** with the live 08:07Z-08:20Z open-webui series as the 2 f
  set, on edited copies of the query result): same set -> `PASS_NOTREADY_SET`; added
  `Kustomization apps/foo ReconciliationFailed` -> `FAIL_NOTREADY_SET Kustomization apps/foo ReconciliationFailed`;
  added `GitRepository flux-system/flux-system GitOperationFailed` (FluxSourceStalled) -> FAIL; added
  `OCIRepository ... AuthenticationFailed` -> FAIL; a `FluxMetricsAbsent` alert -> FAIL; added
  `HelmRepository flux-system/bar IndexationFailed` -> `UPSTREAM ...` + `PASS_NOTREADY_SET`; an empty
  result -> `PASS_NOTREADY_SET` (the 14d positive control in 2 f is what shows the query can match).
- FluxMetricsAbsent has a long `for:` and cannot fire inside this window; the 4.3 floor guards the metric path.

CONTROL: alertname FluxResourceNotReady — must not be pending or firing after the soak.
CONTROL: alertname FluxSourceStalled — must not be pending or firing (it would mean the GitRepository cannot fetch, so nothing deploys, the revert included).
CONTROL: alertname FluxMetricsAbsent — must not be firing. Informational within the window; 4.3 covers it.
CONTROL: alertname EtcdLeaseRenewalErrorsHigh — must read `inactive` at window start and before the stage B push (2 a0); firing = defer, never a revert trigger on its own.
CONTROL: metric apiserver_request_total — the 2 a0 lease-5xx sum over 6 h must read below 500 at window start and before stage B; `null` = not scraped = FAIL.

## 5. Rollback

Nothing in this plan is forward-only: no CRD schema change, no stored-version change, no data. The 3.3
docs commit has no cluster effect.

**Trigger:** any FAIL in 4.1, 4.2, 4.3, 4.5 or 4.6 not attributed to the etcd stall by the rules in those
gates, or a 4.4 FAIL together with any 4.6 failure.

1. **GitOps revert (preferred; needs source-, kustomize- and helm-controller working).** helm-controller
   applies it, not the operator (1.5), so it works with the operator pod crashlooping as long as 4.4 passed.
   ```bash
   cd /Users/mu/code/cberg-home-nextgen
   git fetch -q origin && git pull --ff-only
   # stage B pushed? revert it first, then stage A (two revert commits, newest first)
   test -s /tmp/flux-fleet-0650/sha-b.txt && git revert --no-edit $(cat /tmp/flux-fleet-0650/sha-b.txt)
   git revert --no-edit $(cat /tmp/flux-fleet-0650/sha-a.txt)
   git log -3 --format=%s && git show --stat HEAD     # only the helmrelease(s) + helmfile.yaml
   ```
   ```bash
   git push origin main
   ```
   helm-controller downgrades the release(s) to 0.64.0 (new helm revisions, e.g. 8 and 12) and the
   operator pod rolls back to v0.64.0. Confirm with step 3. Set this plan to `blocked` with the failure.
   Leave Renovate #721 open (it is the record that 0.65.0 is still pending).

2. **Flux-independent path (Flux cannot apply its own revert).** Use it when step 1 has not converged
   within 10 minutes, when 4.4 AND 4.6 failed, or when source-/kustomize-/helm-controller are not
   Available. Nothing here goes through Flux: `kubectl` and `helm` talk to the apiserver directly and the
   helm release history lives in Secrets in `flux-system`.
   ```bash
   # 2a. stop the operator re-applying anything, and stop helm-controller fighting the manual rollback
   kubectl annotate fluxinstance flux -n flux-system fluxcd.controlplane.io/reconcile=disabled --overwrite
   for hr in flux-operator flux-instance; do kubectl patch hr $hr -n flux-system --type merge -p '{"spec":{"suspend":true}}'; done
   # 2b. roll the releases back to the revisions recorded in §2 e (6 and 10 at authoring; re-read the files)
   tail -1 /tmp/flux-fleet-0650/helm-op-before.txt; tail -1 /tmp/flux-fleet-0650/helm-inst-before.txt
   helm rollback flux-operator 6 -n flux-system
   helm rollback flux-instance 10 -n flux-system      # skip if stage B never ran (helm history shows rev 10 deployed)
   #     operator still not on the old image? pin it directly (container name `manager`, verified live 2026-12-12):
   kubectl set image deploy/flux-operator -n flux-system manager=$(cat /tmp/flux-fleet-0650/operator-before.txt)
   kubectl get pods -n flux-system -l app.kubernetes.io/name=flux-operator \
     -o jsonpath='{range .items[*]}{.spec.containers[0].image}{" ready="}{.status.containerStatuses[0].ready}{"\n"}{end}'
   # 2c. ONLY if a CONTROLLER is still broken after 2b: apply the known-good controller manifests
   #     rendered in §2 e by the v0.64.0 builder from the live FluxInstance spec
   kubectl apply --server-side --force-conflicts -f /tmp/flux-fleet-0650/known-good-controllers.yaml
   kubectl get deploy -n flux-system     # all seven AVAILABLE 1 before continuing
   ```
   Then make git match and hand control back, in this order: push the step 1 revert; wait until
   source-controller reports the revert sha
   (`kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}'`);
   un-suspend both HRs (`kubectl patch hr <name> -n flux-system --type merge -p '{"spec":{"suspend":false}}'`);
   remove the annotation (`kubectl annotate fluxinstance flux -n flux-system fluxcd.controlplane.io/reconcile-`).
   Un-suspending BEFORE git is reverted makes helm-controller upgrade straight back to 0.65.0. If even 2c
   fails, follow `docs/sops/disaster-recovery.md`: the bootstrap helmfile
   (`kubernetes/bootstrap/apps/helmfile.yaml`) re-installs both charts with no Flux involved; make sure the
   local checkout carries the reverted 0.64.0 pins first.

3. **Confirm the cluster is back.**
   - 4.1 shows `0.64.0 deployed True` for both releases.
   - 4.2 shows the pod image `v0.64.0`, `flux_operator_info{version="v0.64.0"}` -> `1` and `v0.65.0` -> `EMPTY`.
   - 4.3, 4.4, 4.5 and 4.6 keep their PASS criteria unchanged.
   - `kubectl get fluxinstance flux -n flux-system -o jsonpath='{.metadata.annotations}'` contains no
     `fluxcd.controlplane.io/reconcile` key, and
     `kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].spec.suspend}'`
     prints nothing or `false false`: a leftover `disabled` / `true` would silently freeze the control plane.
   - `/tmp/flux-fleet-0650/operator-crds-before.yaml` is not expected to be needed (0.65.0 changes CRD
     labels only). It is there for a schema mismatch blocking the 0.64.0 operator; in that case alone,
     `kubectl apply --server-side -f` it.

## 6. Interference notes

- **Supersedes `flux-fleet-0.64.1`** (status superseded 2026-12-12, nothing applied). The older
  `flux-fleet-0.63.0/0.63.1/0.64.0` drafts are superseded too. None of them is in `conflicts_with` (a ref to
  a retired file becomes a DEAD-REF).
- **Reciprocity owed (not edited here, planner contract: one file).** `flux-oci-chart-sources` and
  `helm-drift-detection` list `flux-fleet-0.64.1`; `coredns-1.50.5`, `open-webui-0.14.0`, `talos-linux-1.14.6`
  and `nocodb-2026.10.1` list `flux-fleet-0.63.x`/`0.64.0`. Each should list `flux-fleet-0.65.0` instead.
  `helm-drift-detection`'s comment says the flux-fleet bump "moves the flux distribution off v2.9.6"; that
  is wrong for this plan (1.1, 1.4) and should be corrected when the ref is swapped.
- **etcd is the gating dependency, not a conflict.** `etcd-timeouts-5000-500` (blocked) is in
  `conflicts_with` for same-night attribution; the 2 a0 gate is what actually holds this plan back while
  etcd stalls. If the stall is fixed by another route, the gate passes and no plan edit is needed.
- **Repo correction: `dependsOn` does not order a single-commit bump.** `docs/sops/flux-upgrade.md` §3 says
  ordering "is enforced in-repo"; helm history shows the instance release upgrading first on 2026-11-03 and
  2026-12-01 (1.6). Renovate #721 is such a single commit, which is why it is applied as two commits and
  then closed rather than merged.
- **Control plane, but not a controller roll.** Only `deployment/flux-operator` restarts (~30-60 s). The
  six controllers keep reconciling, which is why this plan is not `exclusive`.
- **The instrument restarts.** Every Flux alert reads `flux_*` series from the operator pod, so its restart
  leaves a scrape gap of about one interval. A co-tenant plan whose gates read `flux_*` must run them after
  4.2 passes.
- **Prometheus the same night.** `kube-prometheus-stack-94.7.1` (draft, `exclusive: true`, PR #678, written
  2026-12-12) is in `conflicts_with`: its helm upgrade of the monitoring stack replaces kube-state-metrics and
  re-applies Prometheus/Alertmanager/rules through the same helm-controller, so it perturbs the instrument that
  2 a0, 2 f and 4.2/4.3/4.5/4.6 read and shares this plan's apply/revert path. Never the same window. Its own
  `conflicts_with` does not list this plan yet (it was written before this one): reciprocity owed at its next
  refresh. §2 h still re-checks at window start for a kps PR merged by Step 0 (the major sibling #735 included).
- **Reciprocity received.** `redis-fleet-8.12.2` lists this plan and is listed back. `float-tag-pinning`
  was dropped 2026-12-14: an earlier draft claimed it listed this plan, but the live file has no flux-fleet
  reference and is `blocked` pending its own Batch O re-plan.
- **mcpo-0.0.22** was dropped from `conflicts_with` 2026-12-14: executed 2026-12-13, plan file retired.
- **Step 0 must not touch these files.** The deny rules keep the flux charts out of the safe-update lane;
  the window must not merge #721 outside this plan.
- **The revert path rides the public edge.** Propagation and revert start from the GitHub webhook
  (`httproute/flux-webhook`). If the webhook is dead, source-controller still polls GitHub
  (`sync.interval: 1m`). `external-dns-1.24.0` (in the 0.64.1 list) is executed and dropped.
- **flux-oci-chart-sources** (`sun-attended:2026-12-20`, stage 3 only, does not touch these two HRs): if a
  later stage moves them to `spec.chartRef`, premise `hrs-use-chart-spec` fails and this plan is refreshed
  in place.
- **helm-drift-detection** (`sat-attended:2026-12-19`, P1 warn mode): it adds `spec.driftDetection` to
  these two HRs via the cluster-apps patch, not by editing their files, so the §3 anchors stay valid. A
  helm upgrade of flux-operator during its >=7-day warn soak shows up in that inventory as one release
  changing revision; note this plan's commit shas in the soak record so it is not read as drift.
- **Out of scope:** the distribution bump to Flux 2.10.x (it is what moves the six controller images; note
  `alerts`/`providers` CRDs are stored `v1beta3` and will need the storage migrator then), and adopting
  any web-UI, MCP or ArtifactGenerator feature.
