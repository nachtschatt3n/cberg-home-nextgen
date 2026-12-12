---
plan_id: flux-fleet-0.64.0
component: flux-fleet                 # chart-family group: flux-operator + flux-instance (ns flux-system)
pr: 577                               # Renovate "feat(container): update flux operator group ( 0.62.1 → 0.64.0 )":
                                      # retargeted 0.63.0 -> 0.63.1 (2026-11-22) -> 0.64.0 (2026-11-26). 3 files (both
                                      # helmrelease.yaml + kubernetes/bootstrap/apps/helmfile.yaml), 4 version lines;
                                      # OPEN, MERGEABLE, checks SUCCESS at authoring (2026-11-28).
kind: chart
current: "flux-operator chart 0.62.1 (operator image v0.62.1) + flux-instance chart 0.62.1; FluxInstance distribution v2.9.6 (unchanged by this plan)"
target: "flux-operator chart 0.64.0 (operator image v0.64.0) + flux-instance chart 0.64.0; distribution stays v2.9.6"
update_type: minor                    # 0.x line: 0.62 -> 0.64 crosses two minors, the breaking axis at major 0
risk: medium                          # Rendered diff is small (1.3) and the six controllers measured NOT to
                                      # re-render with the v0.64.0 builder (1.4, with a positive control).
                                      # Medium = blast radius (the reconcile engine; the operator pod is the only
                                      # exporter of the flux_* series every Flux alert reads) plus the real binary
                                      # delta across 0.63.0 + 0.64.0: two go.mod refreshes (fluxcd/pkg ssa v0.86.0,
                                      # k8s.io v0.37.3), the paginated reporter that produces flux_resource_info,
                                      # and the paginated CRD storage-version migrator, now on the APIReader (1.2).
est_duration_min: 35                  # pre-checks 8 + merge/pull 3 + propagate/roll 7 + verification 13
                                      # (includes a 10-min soak) + docs follow-up 4. Same shape as the
                                      # executed flux-fleet-0.62.1 (d27ff1ef, 2026-11-03).
needs_reboot: false
touches:
  namespaces: [flux-system]
  resources:
    - helmrelease/flux-operator (flux-system)          # chart 0.62.1 -> 0.64.0; helm rev 5 -> 6
    - helmrelease/flux-instance (flux-system)          # chart 0.62.1 -> 0.64.0; helm rev 9 -> 10
    - deployment/flux-operator (flux-system)           # ROLLS: image v0.62.1 -> v0.64.0 (1 replica, container `manager`),
                                                       # + args --metrics-addr=:8080 --health-addr=:8081 (= binary defaults),
                                                       # probes port 8081 -> named port `http` (= containerPort 8081) (1.3)
    - crd/fluxinstances.fluxcd.controlplane.io         # +spec.cluster.sourceWatcher.namespaceManager, +1 CEL rule (1.3)
    - crd/resourcesetinputproviders.fluxcd.controlplane.io  # +namespaceSelector, +1 CEL rule; 0 objects exist
    - "crd/fluxreports + crd/resourcesets (labels only)"
    - fluxinstance/flux (flux-system)                  # labels only; spec byte-identical
    - "clusterrole/{flux-operator-edit,flux-operator-view,flux-web-user,flux-web-admin}, clusterrolebinding/flux-operator, service/flux-operator, serviceaccount/flux-operator, networkpolicy/flux-operator-web, servicemonitor/flux-operator (labels only)"
    - kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml
    - kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml
    - "kubernetes/bootstrap/apps/helmfile.yaml (in PR 577; NOT reconciled by Flux)"
    - "docs/infrastructure.md (follow-up commit, no cluster effect)"
  shared: [flux, monitoring]          # flux: the GitOps control plane every other plan's rollback depends on.
                                      # monitoring: the flux-operator pod is the ONLY exporter of
                                      # flux_resource_info / flux_instance_info / flux_operator_info - the
                                      # instrument behind FluxResourceNotReady, FluxSourceStalled, FluxMetricsAbsent.
depends_on: []                        # flux-fleet-0.62.1 executed 2026-11-03 (d27ff1ef) and is retired.
conflicts_with:                       # Re-derived 2026-11-28 from every non-terminal plan's frontmatter.
  - flux-fleet-0.63.0                 # superseded draft for the SAME PR/files (1.0); must never share a night with this one
  - flux-fleet-0.63.1                 # superseded draft for the SAME PR/files (1.0); same
  - flux-reconciler-impersonation     # rewrites FluxInstance patches + controller identity (blocked, exclusive)
  - flux-oci-chart-sources            # may move these two HRs to an OCIRepository; Stage 10 patches fluxinstance/flux
  - helm-drift-detection              # adds spec.driftDetection to these two HRs; a flux-system helm rev bump would be unattributable
  - etcd-timeouts-5000-500            # apiserver/etcd restarts under the operator's SSA apply + the helm upgrade (attribution)
  - talos-linux-1.14.6                # exclusive node roll; restarts the Flux controllers this plan asserts did NOT restart (4.4)
  - coredns-1.50.5                    # this plan's revert is git push -> source-controller resolving github.com via CoreDNS;
                                      # its own frontmatter says a flux-fleet plan "MUST be added" if one appears (reciprocity owed, §6)
  - kube-prometheus-stack-93.3.0      # exclusive; rolls Prometheus = the instrument §2 f / §4 read (README rule 4)
  - cilium-1.20.5                     # exclusive CNI; names Flux as its rollback machinery
  - envoy-gateway-1.10.0              # exclusive; the GitHub webhook (httproute/flux-webhook -> receiver/github-receiver)
                                      # that starts this plan's propagation AND its revert rides the Envoy edge
  - external-dns-1.24.0               # owns the public record the GitHub webhook resolves; a withdrawn record silently drops
                                      # this plan's webhook-driven propagation and revert (shared public-dns / public-edge)
  - longhorn-1.13.0                   # exclusive storage move; its reconcile storm shares this plan's revert path
exclusive: false                      # the six controllers do NOT roll (1.4, gated in 4.4), so reconciliation
                                      # continues for any co-tenant; only the operator pod restarts (~30-60 s).
security_ref: null                    # No security evidence for this group (sweep cycle a4074f33 brief). The open rows
                                      # on the six CONTROLLER images are NOT addressed here: those images only move
                                      # with a distribution bump, which this plan excludes.
capability_change: false              # 0.63.x/0.64.0 add source-watcher namespaceManager RBAC, an RSIP namespaceSelector,
                                      # a WATCH_CONFIGS_LABEL_SELECTOR env var, a chart `ports` value and MCP-served
                                      # agent skills. None is configured or deployed here: no source-watcher component,
                                      # no spec.cluster.sourceWatcher, 0 RSIP objects, env var not set, `ports` unset
                                      # (the rendered args equal the binary defaults), no MCP server Deployment.
                                      # Rendered controllers byte-identical (1.4). Same-behaviour version bump.
rollback_class: git-revert            # no forward-only step: no stored-version change, no data. The new CRD fields
                                      # are optional with no default, so nothing is persisted into fluxinstance/flux.
finding_refs: [F-60f2b033, F-703d6382]  # the two sweep version rows for this component pair, carried across from
                                      # flux-fleet-0.63.1 (titles still read "0.62.1 -> 0.63.1", last_seen 2026-11-26;
                                      # `finding list --grep flux-operator|flux-instance|0.64.0`, 2026-11-28: no 0.64.0 row
                                      # yet). If the sweep files new 0.64.0 rows, add their ids here.
premises:
  # Read-verb only. All 18 run live 2026-11-28 at authoring.
  - id: operator-image-current
    why: >-
      current claims operator image v0.62.1. If it moved, the diffs in 1.3/1.4 and the helm revision
      numbers in section 5 are wrong - re-derive before running.
    run: kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/controlplaneio-fluxcd/flux-operator:v0.62.1
  - id: both-charts-current
    why: Both HRs must be on 0.62.1 (kubectl lists them in argument order, flux-operator then flux-instance).
    run: kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].status.history[0].chartVersion}'
    expect_exact: 0.62.1 0.62.1
  - id: both-hrs-ready
    why: Never start a control-plane change from a not-Ready control plane.
    run: kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].status.conditions[?(@.type=="Ready")].status}'
    expect_exact: True True
  - id: distribution-v2.9.6-digest
    why: >-
      Gate 4.5 asserts the distribution revision is UNCHANGED after the bump (0.64.0 embeds Flux v2.10.1
      manifests; the exact pin v2.9.6 must hold it back). The baseline digest is the one measured at authoring.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.status.lastAppliedRevision}'
    expect_contains: "v2.9.6@sha256:57a1bc1dd355767dbce6a429dfe13fecb8c8cd2910543218861d897bac0d6f15"
  - id: distribution-pin-exact
    why: >-
      The no-controller-roll claim holds only while distribution.version is the exact string v2.9.6. A
      semver range would let the 0.64.0 operator resolve to v2.10.1 - a full controller roll this plan
      does not cover.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.version}'
    expect_exact: v2.9.6
  - id: distribution-registry-upstream
    why: >-
      0.63.1 and 0.64.0 re-pin image digests ONLY for the controlplane ENTERPRISE variants
      (config/data/flux-images/*/enterprise-*.yaml). They are irrelevant only while the registry is
      upstream ghcr.io/fluxcd.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.registry}'
    expect_exact: ghcr.io/fluxcd
  - id: identity-fields-compatible
    why: >-
      The FluxInstance CRD's CEL rules still apply under 0.64.0; they pass only with multitenant off and
      multitenantWorkloadIdentity false. Another value means the flux-instance helm upgrade could be
      rejected by the apiserver - re-assess.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.cluster.multitenant}{" "}{.spec.cluster.multitenantWorkloadIdentity}'
    expect_exact: false false
  - id: no-source-watcher-config
    why: >-
      0.63.0's new CEL rule rejects spec.cluster.sourceWatcher unless source-watcher is a component, and the
      builder branch (SourceWatcherNamespaceManager) renders extra cluster-wide Namespace RBAC only when it
      is set. Must stay absent.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.cluster}' | grep -c -i sourcewatcher
    expect_exact: "0"
  - id: no-source-watcher-component
    why: >-
      Every 0.63.0 builder change (#1101) is gated on the source-watcher component; the six components
      listed in helm-values.yaml exclude it.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.components}' | grep -c source-watcher
    expect_exact: "0"
  - id: no-resourcesets
    why: >-
      The RSIP/ResourceSet controller changes in 0.63.0 (#1101, #1102, #1105: namespaceSelector, exported
      inputs, CEL escape) are inert ONLY because zero such objects exist.
    run: kubectl get resourcesets.fluxcd.controlplane.io,resourcesetinputproviders.fluxcd.controlplane.io -A -o name | wc -l | tr -d ' '
    expect_exact: "0"
  - id: no-watch-configs-env
    why: >-
      #1095 adds WATCH_CONFIGS_LABEL_SELECTOR, read only if the env var is present (os.LookupEnv). The chart
      does not render it; if someone adds it, the operator's ConfigMap/Secret watch predicate changes.
    run: kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].env[*].name}' | grep -c WATCH_CONFIGS
    expect_exact: "0"
  - id: flux-crds-single-stored-version
    why: >-
      The migrator (fluxinstance_migrator.go: paginated in 0.63.0, moved to the APIReader in 0.64.0 #1112)
      returns early when a CRD has exactly one stored version. With every part-of=flux CRD single-stored,
      neither rewritten code path is entered by this bump.
    run: kubectl get crd -l app.kubernetes.io/part-of=flux -o jsonpath='{range .items[*]}{.status.storedVersions}{"\n"}{end}' | grep -c ','
    expect_exact: "0"
  - id: health-port-named-http-is-8081
    why: >-
      Chart 0.64.0 moves both probes from port 8081 to the named port `http` and adds --health-addr=:8081.
      The probes keep hitting the same socket only while the container port named `http` is 8081.
    run: kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].ports[?(@.name=="http")].containerPort}'
    expect_exact: "8081"
  - id: no-ports-value-override
    why: >-
      The new chart `ports` value (charts 62f1d14d) feeds --metrics-addr/--health-addr, WEB_SERVER_PORT,
      the ServiceMonitor and NetworkPolicy pod ports. Unset, it renders the defaults 8080/8081/9080 that
      equal today's live ports; a value here would change what Prometheus scrapes.
    run: grep -c -e '^ports:' -e '^  metrics:' -e '^  health:' kubernetes/apps/flux-system/flux-operator/app/helm-values.yaml
    expect_exact: "0"
  - id: target-operator-chart-published
    why: The target operator chart must resolve from the OCI registry the HelmRepository points at.
    run: helm show chart oci://ghcr.io/controlplaneio-fluxcd/charts/flux-operator --version 0.64.0 | grep '^version:'
    expect_exact: "version: 0.64.0"
  - id: target-instance-chart-published
    why: Same, for the instance chart.
    run: helm show chart oci://ghcr.io/controlplaneio-fluxcd/charts/flux-instance --version 0.64.0 | grep '^version:'
    expect_exact: "version: 0.64.0"
  - id: cluster-reconciles-clean
    why: >-
      Gate 4.6 asserts notready=0 after the change; a pre-existing not-Ready object would make it fail for a
      reason this plan did not cause. Suspended objects excluded, as in FluxResourceNotReady.
    run: >-
      kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A
      -o jsonpath='{range .items[*]}{.spec.suspend}{"/"}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
      | grep -v -e '^true/' -e '^false/True$' -e '^/True$' | wc -l | tr -d ' '
    expect_exact: "0"          # 281 ks+hr total, notready=0 at authoring; one object mid-upgrade -> re-run once before STOP
  - id: edit-anchor-unique
    why: The section 3.1 fallback sed must match exactly one line per helmrelease (run from the repo root).
    run: >-
      cat kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml
      kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml | grep -c '^      version: 0.62.1$'
    expect_exact: "2"
status: superseded   # 2026-12-12 final scheduler (record-only): superseded by flux-fleet-0.64.1 (itself superseded by upstream 0.65.0)
superseded_by: flux-fleet-0.64.1
review: null
window: null                          # RECOMMENDED: any `nightly` slot after an operator GO (SD-11 floor, §1.6).
                                      # NOT 2026-11-28 (helm-drift-detection), not a night that runs any plan in
                                      # conflicts_with, and not a night whose Step 0 lands a kube-prometheus-stack bump.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/flux-upgrade.md
  - docs/sops/flux-image-automation-push-auth.md
  - docs/sops/maintenance-windows.md
  - docs/sops/disaster-recovery.md
generated: "2026-11-28"
---

# flux-fleet 0.62.1 -> 0.64.0 (flux-operator + flux-instance charts)

## 1. Summary & why held

### 1.0 This plan supersedes `flux-fleet-0.63.0` and `flux-fleet-0.63.1`

Renovate retargeted PR #577 a second time, to **0.64.0**, on 2026-11-26, after upstream published
v0.64.0 (2026-11-26 12:49Z). Two untracked drafts exist for the old targets of the same PR and the
same three files: `flux-fleet-0.63.0.md` (2026-11-21) and `flux-fleet-0.63.1.md` (2026-11-24). Neither
can execute now: their §2 b greps for `version: 0.63.x` in the PR diff and would STOP. This plan
re-uses their research (0.63.0 and 0.63.1 notes, the builder method, gates, the rollback), re-measured
live on 2026-11-28, and adds the 0.63.1 -> 0.64.0 delta (1.2c). Both drafts belong to other sessions
and were not edited; their owner (or the sweep) should set them to `status: superseded` pointing here.
Until then both are in `conflicts_with` and §2 h refuses to run if either holds a dated window.

**Do not run a 0.63.x plan instead of this one, even by hand-pinning 0.63.1.** 0.63.0/0.63.1 carry a
migrator regression (upstream issue #1110, fixed by #1112 in 0.64.0) that matters for the next
distribution bump here; see 1.2c and §6.

### 1.1 What changes

Both halves of the Flux control-plane chart family move together in **one commit**, the squash-merge
of Renovate PR #577.

| HelmRelease (ns flux-system) | chart | effect (measured, 1.3) |
|---|---|---|
| `flux-operator` | 0.62.1 -> 0.64.0 | **operator pod rolls** to image `v0.64.0`, with two new args equal to the binary defaults and probes on the named port `http` (= 8081). `fluxinstances` CRD gains `spec.cluster.sourceWatcher` plus one CEL rule. `resourcesetinputproviders` CRD gains `namespaceSelector` plus one CEL rule. Everything else changes labels only |
| `flux-instance` | 0.62.1 -> 0.64.0 | **labels only** (`helm.sh/chart`, `app.kubernetes.io/version`). FluxInstance spec byte-identical |

PR #577 also bumps `kubernetes/bootstrap/apps/helmfile.yaml` (both charts). Flux does not reconcile
that file, so the DR bootstrap stays in step and the cluster sees nothing.

**The distribution does NOT move with this chart.** `instance.distribution.version: v2.9.6` is an
explicit exact pin in `instance/helm-values.yaml` (not Renovate-tracked, `docs/sops/flux-upgrade.md` §2),
so the six controllers keep their images. operator 0.64.0 *embeds* Flux v2.10.1 manifests, so it is the
operator that would install 2.10.1, but only if the pin moves. That is a separate high-risk plan (a
future `flux-distribution-2.10.x`, which must `depends_on: [flux-fleet-0.64.0]`, see §6).

**The flux CLI pin (PR #471, `.mise.toml` flux2 2.9.6 -> 2.10.1) is NOT coupled.** The CLI follows
the *distribution*, not the operator chart (`flux-upgrade.md` §2; `mac-tooling-pins-2026-11` defers
#471 on exactly that premise). Leave #471 alone.

### 1.2 Why it was held

The hold came from coverage.py (sweep cycle a4074f33, `needs_plan_groups: chart-family`): *"0.x
release-line move - at major 0 the minor is the breaking axis"*. auto-update.py also holds #577 as a
grouped multi-dep PR. Both are structural rules. Neither one detected a breaking change, and no
release in v0.63.0, v0.63.1 or v0.64.0 labels anything breaking. Three releases are crossed:

### 1.2a v0.63.0 (2026-11-20), carried forward from the 0.63.x drafts and re-checked

Non-dependabot items: #1094 / #1107 dependency updates (go.mod +85/-86), #1095 watch-configs selector
env var, #1098 comment fix, #1101 ArtifactGenerator namespace management, #1102 exportedInputs to
RSIP, #1105 CEL keyword escape, #1106 pagination when listing all Flux CRs. Scoped against this
cluster:

- **#1095.** `WATCH_CONFIGS_LABEL_SELECTOR` is read only `if v, ok := os.LookupEnv(...)`. The chart
  does not render it; live env is `RUNTIME_NAMESPACE REPORTING_INTERVAL WEB_SERVER_PORT`. Inert
  (premise `no-watch-configs-env`).
- **#1101.** `source-watcher-namespace-manager.yaml` renders only `if options.SourceWatcherNamespaceManager`,
  set from `spec.cluster.sourceWatcher`, which the new CEL rule ties to source-watcher being a
  component. Neither is the case. Inert (premises `no-source-watcher-config`, `no-source-watcher-component`).
- **#1102 / #1105.** RSIP/ResourceSet only; 0 objects. Inert (premise `no-resourcesets`).
- **#1106 pagination.** `internal/reporter/reconcilers.go` lists each Flux kind in pages of 500 via
  the unstructured client (served by the API server, comment at line 83 of v0.64.0). The largest kind
  here has **157** objects (measured 2026-11-28), so every list is one page; the only behaviour change
  that could reach us is a failed List leaving a kind partly counted. Gate 4.3 compares series and
  kind count to the baseline. The migrator rewrite is covered in 1.2c.

### 1.2b v0.63.1 (2026-11-22): nothing that reaches this cluster

6 files, each +1/-1: new digests for the ENTERPRISE `kustomize-controller v1.9.6` images (never read
with registry `ghcr.io/fluxcd`, premise `distribution-registry-upstream`), the operator tag, and the
CLI image's `flux-schema`. No Go source changed.

### 1.2c v0.64.0 (2026-11-26), read 2026-11-28

`gh release view v0.64.0` and `compare/v0.63.1...v0.64.0` (14 commits, 140 files, most of them new
MCP skill data under `cmd/mcp/skills/`):

| PR | upstream text | reaches us? |
|---|---|---|
| #1111 | *"Serve the Flux agent skills from the MCP server"* | **no.** `cmd/mcp` is the separate MCP server binary; no MCP Deployment runs in `flux-system` (`kubectl get deploy -n flux-system` lists the operator + six controllers only) |
| #1112 | *"Fix storage migration listing through the cache"*: the 0.63.0 paginated migrator listed through the cached client, *"The controller-runtime cache does not support continue tokens ... so the second list failed on every cluster and `status.storedVersions` was never rewritten."* Fix: list pages with `mgr.GetAPIReader()`; also *"avoids starting a cluster-wide metadata informer for each migrated kind"*. Fixes #1110 | **not by this bump** (every Flux CRD single-stored, premise `flux-crds-single-stored-version`, so `migrateCRD` returns early). **Yes for the next distribution bump** — see below |
| #1115 | web UI: node-condition polarity in the Nodes dashboard | cosmetic: the web UI is served on 9080 (`WEB_SERVER_PORT`); no reconcile effect |
| #1116 | *"Update fluxcd/pkg and Kubernetes dependencies"*: runtime v0.124.0, **ssa v0.86.0**, auth v0.74.0, kustomize v1.46.0, apis/meta v1.40.0, `k8s.io/*` v0.37.2 -> v0.37.3, cli-utils v1.4.0 -> v1.5.0 | **yes, the real delta.** `ssa` is the library the operator applies the six controllers with. The builder test (1.4) does not exercise the apply library, so gate 4.4 (controllers did not roll) is what proves the new SSA is a no-op against the live objects |
| #1113 / #1114 | kubectl in the CLI image; GitHub Actions | no |
| — | `config/data/flux-images/{v2.8.8,v2.9.6,v2.10.1}/enterprise-*.yaml` digests | no (upstream registry) |

**Why #1112 matters here even though it is inert tonight.** Issue #1110 is the 2.7 -> 2.10 upgrade where
`alerts.notification.toolkit.fluxcd.io` and `providers.notification.toolkit.fluxcd.io` gain a new
storage version `v1` while objects are still stored as `v1beta3`. Live, on 2026-11-28, **both of those
CRDs here are `storedVersions: ["v1beta3"]`**. So the future v2.9.6 -> v2.10.x distribution bump is
exactly the case where the migrator runs; under a 0.63.x operator it would log and swallow the error
and leave the CRDs double-stored. Under 0.64.0 it works. That is an ordering constraint (§6), and the
reason not to fall back to a 0.63.x plan.

### 1.3 Rendered chart diff with OUR values (measured 2026-11-28)

`helm pull` 0.62.1, 0.63.1 and 0.64.0 of both charts, then `helm template` with `app/helm-values.yaml`
(`--include-crds`) / `instance/helm-values.yaml`:

- **flux-instance 0.62.1 -> 0.64.0:** 51 lines at both versions; the diff is the 2 label lines.
- **flux-operator 0.62.1 -> 0.64.0:** 2520 -> 2591 lines. No object added or removed. Beyond labels:
  - `CRD/fluxinstances`: optional `spec.cluster.sourceWatcher.namespaceManager` (boolean, **no default**)
    and rule `!has(self.cluster) || !has(self.cluster.sourceWatcher) || (has(self.components) && self.components.exists(c, c == 'source-watcher'))`.
    Passes against the live spec.
  - `CRD/resourcesetinputproviders`: `namespaceSelector` + mutual-exclusion rule. 0 objects.
  - `Deployment/flux-operator` (new in chart 0.64.0, controlplaneio-fluxcd/charts `62f1d14d` *"feat(flux-operator): add ports value"*):
    ```
    >             - --metrics-addr=:8080
    >             - --health-addr=:8081
    <           image: "ghcr.io/controlplaneio-fluxcd/flux-operator:v0.62.1"
    >           image: "ghcr.io/controlplaneio-fluxcd/flux-operator:v0.64.0"
    <               port: 8081          (liveness + readiness)
    >               port: http
    ```
    `cmd/operator/main.go` at v0.64.0 declares `metrics-addr` default `":8080"` and `health-addr`
    default `":8081"` (lines 123/125; identical in v0.62.1), and the container port named `http` is
    8081 in both renders and live (premise `health-port-named-http-is-8081`). So the pod listens and is
    probed exactly as today. Containers ports, Service, ServiceMonitor and NetworkPolicy: labels only.
- **0.63.1 -> 0.64.0** contributes only the Deployment hunk above plus labels; the CRD changes are all 0.63.0's.

### 1.4 Will the six controllers re-render? Measured with the v0.64.0 builder: NO

`flux-operator build instance` runs the operator's own builder. v0.62.1 and v0.64.0 `darwin_arm64`
release assets against the **live FluxInstance spec**, 2026-11-28:

| build | lines | `diff` vs v0.62.1 |
|---|---|---|
| v0.62.1 | 7585 | - |
| v0.64.0 | 7585 | **empty (byte-identical)** |
| v0.64.0 `--operator-web-ui-enabled` | 7585 | empty |
| **positive control:** v0.64.0 with `version: v2.10.1` | - | 946 lines |

Expected outcome: a server-side-apply no-op for the controllers, **no controller restart** — provided
ssa v0.86.0 (1.2c) computes no diff against the live objects. Gate 4.4 is the check.

**Verdict:** for breakage, the hold is a **false positive**. What remains is blast radius, the SSA
library bump, and the paginated reporter. 0.57 -> 0.61 (`23a89557`) and 0.61 -> 0.62.1 (`d27ff1ef`)
had the same shape and passed every gate re-used here. Hence risk medium, one commit, gates that read
what the operator reports.

### 1.5 The control-plane recursion: who reverts a broken operator?

**helm-controller** applies both HelmRelease upgrades and their revert, and it is one of the six
controllers that do not roll (1.4, gate 4.4):

- **Operator pod broken** (crashloop, bad reporter), controllers untouched: the git revert converges
  through source-controller -> kustomize-controller -> helm-controller. Loss: `flux_*` metrics while down.
- **Operator re-applied the controllers into a broken state** (4.4 FAIL plus 4.6 FAIL): use the
  Flux-independent path in §5 step 2 (pause the operator, suspend both HRs, `helm rollback`, and if
  needed apply the known-good controller manifests §2 e pre-renders with the v0.62.1 builder).

### 1.6 Execution class

Derived class is AUTO-NIGHT (`capability_change: false` + `git-revert` + no reboot). But `shared: [flux]`
is in the SD-11 in-code floor, and `risk: medium` does not qualify for SD-10, so **an operator GO is
required**. With a GO, any `nightly` will do. `autonomy_override: human-gated` is left out on purpose
(F-1ce18da8: it made a nightly-scoped GO for the 0.60.0 plan lapse for five nights).

## 2. Pre-checks

Run from `/Users/mu/code/cberg-home-nextgen` in zsh. If any check fails, stop and do not merge.

```bash
cd /Users/mu/code/cberg-home-nextgen
# a) premises (all 18 must PASS)
.venv/bin/python3 runbooks/plan-premises.py flux-fleet-0.64.0 --require-premises

# b) PR 577 is still exactly the three-file 0.62.1 -> 0.64.0 bump, and green
gh pr view 577 --json state,mergeable,files,statusCheckRollup \
  -q '"\(.state) \(.mergeable) files=\([.files[].path]|join(",")) checks=\([.statusCheckRollup[]|(.conclusion//.state)]|unique|join(","))"'
# PASS: "OPEN MERGEABLE files=kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml,
#        kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml,kubernetes/bootstrap/apps/helmfile.yaml checks=SUCCESS"
gh pr diff 577 | grep -c '^+.*version: 0.64.0$'      # PASS: 4 (measured 4 at authoring)
gh pr diff 577 | grep -c '^-.*version: 0.62.1$'      # PASS: 4
# Retargeted again (0.64.1 / 0.65.0) or closed -> STOP, refresh THIS plan in place (README "When the held target MOVES").

# c) upstream has not yanked or superseded v0.64.0; the target image exists
gh release view v0.64.0 -R controlplaneio-fluxcd/flux-operator --json isPrerelease,isDraft -q '"\(.isPrerelease) \(.isDraft)"'   # PASS: false false
gh release list -R controlplaneio-fluxcd/flux-operator --limit 2   # informational: anything newer -> read its notes first
TOK=$(curl -s "https://ghcr.io/token?scope=repository:controlplaneio-fluxcd/flux-operator:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.oci.image.index.v1+json' \
  https://ghcr.io/v2/controlplaneio-fluxcd/flux-operator/manifests/v0.64.0      # PASS: 200 (measured 200)

# d) repo is at the revision Flux has applied (no in-flight reconcile of a newer commit)
git fetch -q origin
kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}{"\n"}'
git rev-parse origin/main
# PASS: the sha in the artifact revision equals origin/main (both 4c097e995 at authoring).

# e) snapshot known-good state OUTSIDE the repo (used by 4.4, 4.5 and section 5)
mkdir -p /tmp/flux-fleet-0640 && cd /tmp/flux-fleet-0640
kubectl get deploy -n flux-system source-controller kustomize-controller helm-controller \
  notification-controller image-reflector-controller image-automation-controller \
  -o jsonpath='{range .items[*]}{.metadata.name}{" gen="}{.metadata.generation}{" img="}{.spec.template.spec.containers[0].image}{"\n"}{end}' \
  > ctrl-before.txt
kubectl get pods -n flux-system -l 'app in (source-controller,kustomize-controller,helm-controller,notification-controller,image-reflector-controller,image-automation-controller)' \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.startTime}{"\n"}{end}' > ctrl-pods-before.txt
wc -l ctrl-before.txt ctrl-pods-before.txt        # PASS: 6 and 6 (all six gen=3 at authoring)
kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}' > operator-before.txt
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.status.lastAppliedRevision}{"\n"}' > fi-rev-before.txt
kubectl get crd fluxinstances.fluxcd.controlplane.io fluxreports.fluxcd.controlplane.io \
  resourcesets.fluxcd.controlplane.io resourcesetinputproviders.fluxcd.controlplane.io -o yaml > operator-crds-before.yaml
helm history flux-operator -n flux-system --max 3 > helm-op-before.txt
helm history flux-instance -n flux-system --max 3 > helm-inst-before.txt
tail -1 helm-op-before.txt; tail -1 helm-inst-before.txt
# EXPECT (measured 2026-11-28): flux-operator rev 5 deployed flux-operator-0.62.1;
#                               flux-instance rev 9 deployed flux-instance-0.62.1.
# If the numbers differ, write the real ones down: section 5 step 2 uses them.
# Break-glass material for §5 step 2c: known-good controller manifests from the v0.62.1 builder
gh release download v0.62.1 -R controlplaneio-fluxcd/flux-operator -p 'flux-operator_0.62.1_darwin_arm64.tar.gz' -D cli-0621 --clobber
tar -xzf cli-0621/flux-operator_0.62.1_darwin_arm64.tar.gz -C cli-0621
kubectl get fluxinstance flux -n flux-system -o json \
  | /Users/mu/code/cberg-home-nextgen/.venv/bin/python3 -I -c 'import sys,json,yaml; d=json.load(sys.stdin); print(yaml.safe_dump({"apiVersion":d["apiVersion"],"kind":d["kind"],"metadata":{"name":"flux","namespace":"flux-system"},"spec":d["spec"]}))' > fi.yaml
./cli-0621/flux-operator build instance -f fi.yaml > known-good-controllers.yaml
wc -l known-good-controllers.yaml     # PASS: 7585 (measured 2026-11-28). Other count -> record it; it is only break-glass material.
cd /Users/mu/code/cberg-home-nextgen

# f) Prometheus baseline for the flux_* instrument (port-forward by PID, never kill %1)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
pq() { curl -s --get http://localhost:19090/api/v1/query --data-urlencode "query=$1" \
  | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "EMPTY")'; }
pq 'count(flux_resource_info)' | tee /tmp/flux-fleet-0640/series-before.txt   # 475 on 2026-11-28
pq 'count(count by (kind) (flux_resource_info))'                              # PASS: 10 (measured 10)
pq 'count(flux_resource_info{ready="False",suspended="False"})'               # PASS: EMPTY
pq 'count(flux_operator_info{version="v0.62.1"})'                             # PASS: 1
pq 'count(flux_operator_info{version="v0.64.0"})'                             # PASS: EMPTY  <- negative control for gate 4.2
pq 'max_over_time(count(flux_resource_info{ready="False",suspended="False"})[14d:10m])'   # POSITIVE CONTROL for 4.6: non-EMPTY (39 on 2026-11-28); EMPTY -> the ready="False" gate cannot fail, STOP
pq 'count(count_over_time(ALERTS{alertname="FluxResourceNotReady"}[14d]))'    # POSITIVE CONTROL for the 4.6 ALERTS gate: non-EMPTY (687 on 2026-11-28); EMPTY -> retry [30d]; still EMPTY -> the 4.6 ALERTS line is informational only
pq 'count(ALERTS{alertname=~"Flux.*",alertstate="firing"})'                   # PASS: EMPTY
pq 'max(container_memory_working_set_bytes{namespace="flux-system",container="manager",pod=~"flux-operator-.*"})' | tee /tmp/flux-fleet-0640/opmem-before.txt   # 193019904 (~184 MiB) at authoring; limit 1Gi
kill $PF 2>/dev/null
# Fleet-size baseline for gate 4.6 (never compare against a hardcoded total; 281 at authoring)
kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o json \
  | python3 -c 'import sys,json; it=json.load(sys.stdin)["items"]; bad=[i["metadata"]["namespace"]+"/"+i["metadata"]["name"] for i in it if not i["spec"].get("suspend") and not any(c["type"]=="Ready" and c["status"]=="True" for c in i.get("status",{}).get("conditions",[]))]; print("total=%d notready=%d %s" % (len(it), len(bad), bad))' | tee /tmp/flux-fleet-0640/total-before.txt
# PASS: notready=0. One object mid-upgrade -> wait 2 min and re-run before STOP.

# g) push path works (the rollback is a push)
git push --dry-run origin main && echo PUSH_OK

# h) neither superseded twin is also queued
for p in flux-fleet-0.63.0 flux-fleet-0.63.1; do
  grep -m1 '^window:' runbooks/maintenance/plans/$p.md 2>/dev/null || echo "$p absent (retired) - OK"
done
# PASS: each line is absent, or `window: null` (with comments). A dated window on either -> STOP: two plans for one PR.
```

**Not done, and why.** `flux-upgrade.md` step 2 sets `retries: 0` / `cleanupOnFail: false` so that
helm remediation cannot half-revert a **six-controller roll**. No controller rolls here (1.4). The
only workload that rolls is the operator Deployment, and an automatic helm rollback of it to 0.62.1
is the failure mode we want, not a hazard (live HR: `upgrade.remediation.strategy: rollback, retries: 3`).
Gate 4.1 detects one if it happens.

**mise note.** `mise exec` prints `failed to write cache file ... Permission denied`
(`~/Library/Caches/mise/aqua-*` root-owned dirs; still true 2026-11-28). The commands above call the
PATH binaries directly. The warnings are noise, not a failure.

## 3. Steps

### 3.1 The coordinated bump: merge PR #577 (one squash commit, three files)

```bash
cd /Users/mu/code/cberg-home-nextgen
gh pr merge 577 --squash --delete-branch
git fetch -q origin
git log -1 --format='%H %s' origin/main | tee /tmp/flux-fleet-0640/core.txt
git show --stat origin/main | tail -5
# MUST list exactly: app/helmrelease.yaml, instance/helmrelease.yaml, bootstrap/apps/helmfile.yaml (3 files, 4 +/4 -)
# and the subject MUST contain "0.64.0".
cut -d' ' -f1 /tmp/flux-fleet-0640/core.txt > /tmp/flux-fleet-0640/core-sha.txt
git pull --ff-only     # shared worktree: if this refuses because of others' local changes, do NOT stash theirs;
                       # the cluster reconciles from origin, the local checkout only matters for 3.3
```

**Fallback, ONLY if PR #577 is unmergeable or closed:** apply the same edit directly. Dry-tested on
scratch copies on macOS (BSD sed) on 2026-11-28. Resulting diff: `12c12 <       version: 0.62.1 >       version: 0.64.0`
in each helmrelease, plus `41c41` and `48c48 <     version: 0.62.1 >     version: 0.64.0` in helmfile.yaml.

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's/^      version: 0\.62\.1$/      version: 0.64.0/' \
  kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml \
  kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml
sed -i '' -e '/charts\/flux-operator$/{n;s/^    version: 0\.62\.1$/    version: 0.64.0/;}' \
          -e '/charts\/flux-instance$/{n;s/^    version: 0\.62\.1$/    version: 0.64.0/;}' \
  kubernetes/bootstrap/apps/helmfile.yaml
git diff --stat -- kubernetes/apps/flux-system/flux-operator/ kubernetes/bootstrap/apps/helmfile.yaml   # EXPECT: 3 files, 4 insertions, 4 deletions
kubeconform -summary -ignore-missing-schemas kubernetes/apps/flux-system/flux-operator/
mkdir -p /tmp/flux-fleet-0640
cat > /tmp/flux-fleet-0640/msg-core.txt <<'EOF'
feat(flux): flux-operator + flux-instance charts 0.62.1 -> 0.64.0 (plan flux-fleet-0.64.0)

Operator image v0.62.1 -> v0.64.0. Distribution stays v2.9.6; rendered
FluxInstance spec unchanged and controller manifests byte-identical
(flux-operator build instance, v0.62.1 vs v0.64.0 CLIs). Supersedes
Renovate #577.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml \
  kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml \
  kubernetes/bootstrap/apps/helmfile.yaml -F /tmp/flux-fleet-0640/msg-core.txt
git log -1 --format=%s          # MUST be the subject above (shared-worktree message-swap guard); amend before push if not
git show --stat HEAD            # MUST list exactly the three files
git rev-parse HEAD > /tmp/flux-fleet-0640/core-sha.txt
git push origin main
gh pr close 577 --comment "Applied directly by plan flux-fleet-0.64.0 ($(cat /tmp/flux-fleet-0640/core-sha.txt))"
```

### 3.2 Propagation (observe; do not force unless stalled)

Chain: GitHub webhook -> `httproute/flux-webhook` -> `receiver/github-receiver` -> GitRepository
`flux-system` -> Kustomizations `flux-operator` and `flux-instance` -> helm-controller, which upgrades
`hr/flux-operator` first (CRDs update, operator pod rolls), then `hr/flux-instance` (depends on it).

```bash
for i in $(seq 1 20); do
  R=$(kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].status.history[0].chartVersion}')
  echo "$(date +%T) $R"; [ "$R" = "0.64.0 0.64.0" ] && break; sleep 30
done
[ "$R" = "0.64.0 0.64.0" ] && echo PROPAGATED || echo "PROPAGATION_NOT_COMPLETE after 10 min -> run the reconcile block below"
```

Only if the source has not reached the core sha within 10 minutes (webhook did not fire), run the
ordered reconcile from `docs/sops/flux-upgrade.md` §4 step 4:

```bash
flux reconcile source git flux-system -n flux-system
flux reconcile ks flux-operator -n flux-system && flux reconcile hr flux-operator -n flux-system
flux reconcile ks flux-instance -n flux-system && flux reconcile hr flux-instance -n flux-system
```

`hr/flux-instance` may go `Ready=False` with `x-kubernetes-validations` / `Invalid value`: a CEL rule
(1.3) rejecting the FluxInstance. Not an outage (old FluxInstance stays, controllers keep running).
Go to §5 step 1.

### 3.3 Follow-up commit (ONLY after section 4 is fully green)

`docs/infrastructure.md` says 0.62.1 in three places (lines 113, 114, 136 at authoring). Dry-tested on
a scratch copy (BSD sed) on 2026-11-28; the diff is `113,114c113,114` plus `136c136`, 3 lines changed.

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' -e 's#^\(| [45] | Flux [A-Za-z]* | `oci://ghcr.io/controlplaneio-fluxcd/charts/flux-[a-z]*` | \)0\.62\.1 |#\10.64.0 |#' \
          -e 's#(flux-operator/flux-instance chart 0\.62\.1)#(flux-operator/flux-instance chart 0.64.0)#' \
  docs/infrastructure.md
git diff --stat -- docs/infrastructure.md   # EXPECT: 1 file, 3 insertions, 3 deletions
cat > /tmp/flux-fleet-0640/msg-docs.txt <<'EOF'
docs(flux): infrastructure.md to flux charts 0.64.0

No cluster effect. Plan flux-fleet-0.64.0.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only docs/infrastructure.md -F /tmp/flux-fleet-0640/msg-docs.txt
git log -1 --format=%s && git show --stat HEAD && git push origin main
```

Then retire this plan file per `runbooks/maintenance/plans/README.md` (and the two superseded 0.63.x
drafts if their owner has not), and close the findings (agent-attached rows do not auto-close). Use
the ids in `finding_refs` at execution time — add any 0.64.0 rows the sweep filed after authoring:

```bash
source runbooks/lib/sweep-pg-dsn.sh && sweep_pg_dsn_up || exit 1
.venv/bin/python3 runbooks/policy-cli.py finding close F-60f2b033 --commit $(cat /tmp/flux-fleet-0640/core-sha.txt)
.venv/bin/python3 runbooks/policy-cli.py finding close F-703d6382 --commit $(cat /tmp/flux-fleet-0640/core-sha.txt)
sweep_pg_dsn_down
```

## 4. Verification

Run the gates in order. Each states what its failure prints. Re-establish the Prometheus port-forward
(the `PF=$!` form from 2 f) and re-define `pq` first; the operator restart does not affect it.

### 4.1 Both releases deployed at 0.64.0, no remediation rollback

```bash
kubectl get hr -n flux-system flux-operator flux-instance \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.history[0].chartVersion}{" "}{.status.history[0].status}{" "}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
helm history flux-operator -n flux-system --max 2
helm history flux-instance -n flux-system --max 2
```
- **PASS:** `flux-instance 0.64.0 deployed True` and `flux-operator 0.64.0 deployed True`; helm's latest
  revisions are 6 (`flux-operator-0.64.0`, "Upgrade complete") and 10 (`flux-instance-0.64.0`).
- **FAIL looks like:** chartVersion `0.62.1` with a newer revision described as `Rollback to 5`
  (remediation fired); `Ready False` with `upgrade retries exhausted`; a CEL `Invalid value` on flux-instance.

### 4.2 The operator serving metrics IS the new build, on the same sockets

```bash
kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}{" avail="}{.status.availableReplicas}{" args="}{.spec.template.spec.containers[0].args}{" probe="}{.spec.template.spec.containers[0].livenessProbe.httpGet.port}{"\n"}'
kubectl get pods -n flux-system -l app.kubernetes.io/name=flux-operator \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.phase}{" ready="}{.status.containerStatuses[0].ready}{" restarts="}{.status.containerStatuses[0].restartCount}{"\n"}{end}'
sleep 60   # one scrape interval after the new pod is Ready
pq 'count(flux_operator_info{version="v0.64.0"})'
pq 'count(flux_operator_info{version="v0.62.1"})'
pq 'up{namespace="flux-system",pod=~"flux-operator-.*"}'
kubectl logs deploy/flux-operator -n flux-system --since=10m | grep -c -i -e '"level":"error"' -e 'panic' -e 'failed to migrate' -e 'continue-not-supported'
```
- **PASS:**
  - `...flux-operator:v0.64.0 avail=1 args=["--log-level=info","--metrics-addr=:8080","--health-addr=:8081"] probe=http`;
  - exactly one pod, `Running ready=true restarts=0` (ready=true proves the `http`-named probe port answers);
  - `flux_operator_info` returns `1` for `v0.64.0` and `EMPTY` for `v0.62.1`; `up` returns `1`;
  - the error/panic/migrate count is `0`.
- **FAIL looks like:**
  - `args=["--log-level=info"] probe=8081`: the old chart is still rendered (4.1 would show it too);
  - `ready=false` / rising restarts with `Liveness probe failed` in `kubectl describe pod`: the named
    port does not resolve to the health socket (contradicts premise `health-port-named-http-is-8081`);
  - `v0.64.0` -> `EMPTY`. This gate can fail: at authoring this exact query returned `EMPTY` and the
    v0.62.1 query returned `1`. EMPTY for BOTH, or `up` EMPTY/0: the scrape is broken (the new
    `--metrics-addr` arg or the ServiceMonitor port); treat as FAIL and continue to 4.3;
  - non-zero log count: read the lines. `failed to migrate resources for CRD` / `continue-not-supported`
    means the migrator ran, contradicting premise `flux-crds-single-stored-version`: stop and decide
    with the operator. Any other logged error is not automatically a revert; if 4.3-4.6 pass, record
    it and decide with the operator.

CONTROL: metric flux_operator_info — the `count` with `version="v0.64.0"` must be exactly 1 after the roll, and the v0.62.1 series must be gone.

### 4.3 The operator still reports the whole fleet (contents, not shape)

```bash
pq 'count(flux_resource_info)'; cat /tmp/flux-fleet-0640/series-before.txt
pq 'count by (kind) (flux_resource_info)'
```
CONTENTS ASSERTION: the operator's report of every Flux object is complete, measured by
`count(flux_resource_info)` against the 2 f baseline (475 at authoring) plus the per-kind breakdown.

- **PASS:** count within +/-5 of the baseline AND all 10 kinds present: HelmRelease, HelmChart,
  HelmRepository, Kustomization, GitRepository, OCIRepository, Receiver, ImagePolicy, ImageRepository,
  ImageUpdateAutomation.
- **FAIL looks like:** `EMPTY` (reporter or scrape broken; never a pass here); a count far below the
  baseline or one kind well below its pre-change share (a dropped list, 1.2a); a missing kind.

CONTROL: metric flux_resource_info — the `count()` floor is baseline-5, with all 10 kinds present. This series is also the input to FluxResourceNotReady / FluxSourceStalled / FluxMetricsAbsent.

### 4.4 The six controllers did NOT roll (the plan's central claim; also proves ssa v0.86.0 is a no-op)

```bash
kubectl get deploy -n flux-system source-controller kustomize-controller helm-controller \
  notification-controller image-reflector-controller image-automation-controller \
  -o jsonpath='{range .items[*]}{.metadata.name}{" gen="}{.metadata.generation}{" img="}{.spec.template.spec.containers[0].image}{"\n"}{end}' \
  | diff /tmp/flux-fleet-0640/ctrl-before.txt - && echo CONTROLLERS_UNCHANGED
kubectl get pods -n flux-system -l 'app in (source-controller,kustomize-controller,helm-controller,notification-controller,image-reflector-controller,image-automation-controller)' \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.startTime}{"\n"}{end}' \
  | diff /tmp/flux-fleet-0640/ctrl-pods-before.txt - && echo CONTROLLER_PODS_UNCHANGED
```
- **PASS:** both `..._UNCHANGED` lines print.
- **FAIL looks like:** a diff hunk showing `gen=4`, or a new pod name/startTime. The 0.64.0 operator
  re-applied the controllers (1.4 or the SSA library assumption is wrong). Not an outage on its own
  (check 4.6), but the premise is falsified: stop, record the diff, do not run 3.3, decide
  revert-vs-keep with the operator. The `diff` is an exact-string compare, so any generation or digest
  change prints.

### 4.5 FluxInstance applied the SAME distribution, spec intact

```bash
kubectl get fluxinstance -n flux-system flux \
  -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{" "}{.status.lastAppliedRevision}{"\n"}'
cat /tmp/flux-fleet-0640/fi-rev-before.txt
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.sync.pullSecret}{"|"}{.spec.distribution.version}{"|"}{.spec.cluster.sourceWatcher}{"\n"}'
kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.spec.secretRef.name}{"|"}{.spec.ignore}{"\n"}'
pq 'count(flux_instance_info{ready="True",revision="v2.9.6@sha256:57a1bc1dd355767dbce6a429dfe13fecb8c8cd2910543218861d897bac0d6f15"})'
```
- **PASS:** first line `True v2.9.6@sha256:57a1bc1d...`, identical to the saved revision; second
  `flux-system-git-auth|v2.9.6|` (no `sourceWatcher`); GitRepository shows `flux-system-git-auth|`
  followed by an ignore block containing `!/kubernetes`; the PromQL returns `1` (measured `1` on 2026-11-28).
- **FAIL looks like:** any `v2.10` revision (the operator moved the distribution: a full controller
  roll this plan does not cover; revert immediately, §5); an empty `pullSecret` (silent-prune failure,
  `docs/sops/flux-image-automation-push-auth.md`); an ignore block without `!/kubernetes`; a non-empty
  `sourceWatcher`.

CONTROL: metric flux_instance_info — the `count` with ready="True" and the exact v2.9.6 digest revision label must be 1.

### 4.6 The cluster still reconciles end to end (10-minute soak)

```bash
sleep 600
kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o json \
  | python3 -c 'import sys,json; it=json.load(sys.stdin)["items"]; bad=[i["metadata"]["namespace"]+"/"+i["metadata"]["name"] for i in it if not i["spec"].get("suspend") and not any(c["type"]=="Ready" and c["status"]=="True" for c in i.get("status",{}).get("conditions",[]))]; print("total=%d notready=%d %s" % (len(it), len(bad), bad))' | tee /tmp/flux-fleet-0640/total-after.txt
cat /tmp/flux-fleet-0640/total-before.txt
pq 'count(flux_resource_info{ready="False",suspended="False"})'
pq 'count(ALERTS{alertname=~"FluxResourceNotReady|FluxSourceStalled|FluxMetricsAbsent",alertstate=~"pending|firing"})'
pq 'max(container_memory_working_set_bytes{namespace="flux-system",container="manager",pod=~"flux-operator-.*"})'; cat /tmp/flux-fleet-0640/opmem-before.txt
kubectl get ks -n flux-system flux-system cluster-apps flux-operator flux-instance \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.lastAppliedRevision}{"\n"}{end}'
kill $PF 2>/dev/null
```
- **PASS:** `notready=0` and `total` within +/-3 of the 2 f baseline; both of the first two PromQL lines
  `EMPTY` (a pass only because 4.3 proved the series exist and the 2 f positive controls proved both
  queries can match); operator memory below 512 MB (baseline ~184 MiB, limit 1Gi); all four
  Kustomizations at `refs/heads/main@sha1:<core sha or later>`.
- **FAIL looks like:** `notready=N [ns/name...]`; a non-empty ALERTS count; memory approaching the
  limit; a Kustomization still on the pre-change sha (reconciliation stalled).
- FluxMetricsAbsent has `for: 30m` and cannot fire inside this window; the 4.3 floor guards the metric path.

CONTROL: alertname FluxResourceNotReady — must not be pending or firing after the soak.
CONTROL: alertname FluxSourceStalled — must not be pending or firing (it would mean the GitRepository cannot fetch, so nothing deploys, the revert included).
CONTROL: alertname FluxMetricsAbsent — must not be firing. Informational within the window (30m `for`); 4.3 covers it.

## 5. Rollback

Nothing in this plan is forward-only. No stored-version change, no data. The new CRD fields are
optional with no default, so the apiserver persists nothing new into `fluxinstance/flux`, and the
0.62.1 CRD has nothing to prune. The new Deployment args are binary defaults, so removing them on
downgrade changes nothing. The 3.3 docs commit has no cluster effect.

**Trigger:** any FAIL in 4.1, 4.2, 4.3, 4.5 or 4.6, or a 4.4 FAIL together with any 4.6 failure.

1. **GitOps revert (preferred).** helm-controller applies it, not the operator (1.5). Works even if the
   operator pod is crashlooping, as long as 4.4 passed.
   ```bash
   cd /Users/mu/code/cberg-home-nextgen
   git fetch -q origin && git pull --ff-only
   git revert --no-edit $(cat /tmp/flux-fleet-0640/core-sha.txt)
   git log -1 --format=%s && git show --stat HEAD     # the three PR-577 files only
   git push origin main
   ```
   helm-controller downgrades both releases to 0.62.1 (new revisions, e.g. 7 and 11); the operator pod
   rolls back to v0.62.1 and the CRDs return to the 0.62.1 schema. Renovate will reopen a PR for
   0.64.x. Leave it unmerged and set this plan to `blocked` with the failure.

2. **Flux-independent (the control plane cannot apply its own revert).** Only if step 1 has not
   converged within 10 minutes, or 4.4 AND 4.6 failed. `kubectl`/`helm` talk to the apiserver directly.
   ```bash
   # 2a. stop the operator re-applying anything, and stop helm-controller fighting the manual rollback
   kubectl annotate fluxinstance flux -n flux-system fluxcd.controlplane.io/reconcile=disabled --overwrite
   for hr in flux-operator flux-instance; do kubectl patch hr $hr -n flux-system --type merge -p '{"spec":{"suspend":true}}'; done
   # 2b. roll both releases back (rev numbers from /tmp/flux-fleet-0640/helm-op-before.txt / helm-inst-before.txt)
   helm rollback flux-operator 5 -n flux-system
   helm rollback flux-instance 9 -n flux-system
   #     still crashlooping? pin the known-good operator image (container name `manager`, verified live 2026-11-28):
   kubectl set image deploy/flux-operator -n flux-system manager=$(cat /tmp/flux-fleet-0640/operator-before.txt)
   # 2c. ONLY if a controller is still broken after 2b: apply the known-good controller manifests
   #     rendered in §2 e by the v0.62.1 builder (server-side, same field manager semantics as the operator)
   kubectl apply --server-side --force-conflicts -f /tmp/flux-fleet-0640/known-good-controllers.yaml
   ```
   Then make git match: push the step 1 revert, wait until source-controller reports the revert sha
   (`kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}'`),
   and undo 2a: un-suspend both HRs (`... -p '{"spec":{"suspend":false}}'`) and remove the annotation
   (`kubectl annotate fluxinstance flux -n flux-system fluxcd.controlplane.io/reconcile-`). If even this
   fails, follow `docs/sops/disaster-recovery.md` (the bootstrap helmfile pins 0.64.0 until the revert
   lands; after the revert it pins 0.62.1 again).

3. **Confirm the cluster is back.**
   - 4.1 shows `0.62.1 deployed True` for both releases.
   - 4.2 shows `flux_operator_info{version="v0.62.1"}` -> `1`, `v0.64.0` -> `EMPTY`, and `args=["--log-level=info"] probe=8081`.
   - 4.3, 4.5 and 4.6 keep their PASS criteria unchanged.
   - `kubectl get fluxinstance flux -n flux-system -o jsonpath='{.metadata.annotations}'` contains no
     `reconcile` key: a leftover `disabled` would silently freeze the control plane.
   - `/tmp/flux-fleet-0640/operator-crds-before.yaml` is for one case only: a schema mismatch blocking
     the 0.62.1 operator (not expected: 0.63/0.64 only ADD optional fields and rules). In that case
     alone, apply it with `kubectl apply -f`.

## 6. Interference notes

- **Supersession.** `flux-fleet-0.63.0` and `flux-fleet-0.63.1` drive the same PR and files. Both are in
  `conflicts_with`, and §2 h refuses to run if either holds a dated window. Their owner should mark them
  `status: superseded` (pointing here). Note for the reviewer: `plans/README.md` "When the held target
  MOVES" says to refresh in place under the old `plan_id`; this file was written new by instruction of
  the dispatching sweep, so it carries the 0.63.1 draft's `finding_refs` across by hand.
- **ORDERING: before any Flux distribution bump to v2.10.x.** The future `flux-distribution-2.10.x` plan
  must `depends_on: [flux-fleet-0.64.0]`. Reason (1.2c): `alerts` and `providers` CRDs are stored
  `v1beta3` here, the 2.10 upgrade needs the storage-version migrator, and that migrator is broken in
  operator 0.63.0/0.63.1 (#1110) and fixed only in 0.64.0 (#1112). A 2.10 bump under 0.62.1 uses the
  old non-paginated migrator; under 0.63.x it silently leaves the CRDs double-stored.
- **Control plane, but not a controller roll.** Only `deployment/flux-operator` restarts (~30-60 s).
  The six controllers keep reconciling, which is why this plan is not `exclusive`. If 4.4 shows
  otherwise, treat the window as having had a full controller roll: expect a transient
  `artifact not found` for about one interval (`flux-upgrade.md` Test 2).
- **The instrument restarts.** Every Flux alert reads `flux_*` series from the operator pod, so its
  restart leaves a scrape gap of about one interval. Any co-tenant plan whose gates read `flux_*` must
  run its gates after 4.2 passes. `kube-prometheus-stack-93.3.0` is in `conflicts_with`; if a Step 0
  lands any other Prometheus change the same night, run this plan's gates only after Prometheus is
  Ready again, and re-take the 2 f baseline.
- **The revert path rides the public edge.** Propagation and revert start from the GitHub webhook
  (`httproute/flux-webhook` on the Envoy edge, its public record owned by external-dns), hence
  `envoy-gateway-1.10.0` and `external-dns-1.24.0` in `conflicts_with`. If the webhook is dead, §3.2's
  manual reconcile still works (source-controller pulls from GitHub directly).
- **Reciprocity owed (repo correction for the reviewer/sweep).** `coredns-1.50.5`'s own comment says a
  flux-fleet plan "MUST be added" if one appears. It, and `flux-reconciler-impersonation`,
  `flux-oci-chart-sources`, `helm-drift-detection`, `talos-linux-1.14.6`, `kube-prometheus-stack-93.3.0`,
  `cilium-1.20.5`, `envoy-gateway-1.10.0`, `external-dns-1.24.0`, `longhorn-1.13.0` and
  `etcd-timeouts-5000-500` should list `flux-fleet-0.64.0` (replacing any `flux-fleet-0.63.x` entry).
  Not edited here (planner contract: one file). `--validate` checks only that refs resolve.
- **flux-oci-chart-sources** (`sun-attended:2026-12-13`): if it migrates these two HRs to
  `spec.chartRef` first, the 3.1 edit target changes and this plan must be refreshed.
- **flux-reconciler-impersonation** (blocked): the 0.63/0.64 builder changes are source-watcher-gated,
  so for our non-multitenant, no-source-watcher spec its analysis is unaffected. Its owner should still
  re-read `internal/builder` at v0.64.0 before unblocking.
- **helm-drift-detection** (`sat-attended:2026-11-28`) adds `spec.driftDetection` to these two HRs.
  Its premise `helm-controller-is-v1.6.x` stays true after this plan (controllers byte-identical, 4.4).
  Run this plan on a different night.
- **Not coupled, deliberately out of scope:** the distribution bump to Flux 2.10.x (separate high-risk
  plan; it is what moves the six controller images and their open security rows); the `.mise.toml` flux
  CLI pin (#471), which follows the distribution; adopting any 0.63/0.64 feature (source-watcher
  namespace manager, RSIP namespaceSelector, `WATCH_CONFIGS_LABEL_SELECTOR`, the chart `ports` value,
  the MCP server and its skills).
- **Step 0 interplay.** coverage.py lists this group under `needs_plan_groups`, and auto-update.py holds
  #577 as a multi-dep PR, so the safe-update lane will neither auto-merge #577 nor direct-bump these
  files. The window must not merge #577 outside this plan.
