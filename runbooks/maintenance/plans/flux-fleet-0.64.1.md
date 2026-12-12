---
plan_id: flux-fleet-0.64.1
component: flux-fleet                 # chart-family group: flux-operator + flux-instance (ns flux-system)
pr: null                              # No Renovate PR for 0.64.1 at authoring (2026-12-08; v0.64.1 published 2026-12-07 15:46Z).
                                      # The last group PR, #577 (0.62.1 -> 0.64.0), merged 2026-12-01 as e087d1da6.
                                      # §2 b re-checks; if a group PR has appeared it is closed in favour of §3.
kind: chart
current: "flux-operator chart 0.64.0 (operator image v0.64.0) + flux-instance chart 0.64.0; FluxInstance distribution v2.9.6 (unchanged by this plan)"
target: "flux-operator chart 0.64.1 (operator image v0.64.1) + flux-instance chart 0.64.1; distribution stays v2.9.6"
update_type: patch
risk: low                             # Rendered diff with our values = the operator image tag + chart labels (1.3).
                                      # v0.64.0 and v0.64.1 builders render the six controllers byte-identically (1.4).
                                      # No go.mod/go.sum, api/, internal/builder, internal/controller or internal/reporter
                                      # file changed upstream (1.2). The one operator-binary change is in the web UI's
                                      # inventory handler and is inert here (1.2, premise no-health-check-exprs).
                                      # Low is about likelihood; the blast radius is still the GitOps control plane,
                                      # which is why the policy holds it for an attended window (1.5).
est_duration_min: 30                  # pre-checks 6 + stage A 5 + gates 4 + stage B 3 + 10-min soak + docs 2
needs_reboot: false
touches:
  namespaces: [flux-system]
  resources:
    - helmrelease/flux-operator (flux-system)          # chart 0.64.0 -> 0.64.1; helm rev 6 -> 7
    - helmrelease/flux-instance (flux-system)          # chart 0.64.0 -> 0.64.1; helm rev 10 -> 11
    - deployment/flux-operator (flux-system)           # ROLLS: image v0.64.0 -> v0.64.1 (1 replica, container `manager`)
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
conflicts_with:                       # Derived 2026-12-08 from every non-terminal plan's frontmatter.
  - flux-reconciler-impersonation     # rewrites FluxInstance patches + controller identity (blocked, exclusive)
  - flux-oci-chart-sources            # sun-attended:2026-12-13; may move these two HRs to chartRef (changes the §3 edit target)
  - helm-drift-detection              # adds spec.driftDetection to these two HRs; a same-night flux-system helm rev is unattributable
  - etcd-timeouts-5000-500            # apiserver/etcd restarts under the operator's SSA apply + the helm upgrade (attribution)
  - talos-linux-1.14.6                # exclusive node roll; restarts the controllers gate 4.4 asserts did NOT restart
  - talos-power-tuning-ab             # exclusive; node-level change, same reason
  - coredns-1.50.5                    # the revert is git push -> source-controller resolving github.com via CoreDNS
  - cilium-1.20.5                     # exclusive CNI; names Flux as its rollback machinery
  - external-dns-1.24.0               # owns the public record the GitHub webhook (httproute/flux-webhook) resolves through
  - longhorn-1.13.0                   # exclusive storage move; its reconcile storm shares this plan's revert path
exclusive: false                      # the six controllers do not roll (1.4, gated in 4.4); only the operator pod restarts
security_ref: null                    # no security driver for this group (coverage 2026-12-08: not security-driven)
capability_change: false              # Same-behaviour patch. The only functional change in the operator binary narrows what
                                      # the unauthenticated web UI evaluates (1.2); nothing is added, exposed or routed.
rollback_class: git-revert            # no forward-only step: no CRD schema change, no stored-version change, no data
finding_refs: [F-f9f9c236, F-29578460]  # `finding list --grep flux-operator|flux-instance|flux-fleet|0.64.1` (2026-12-08): NO
                                      # version row exists for 0.64.1 yet. These two are the open doc rows ("Bootstrap chart
                                      # flux-operator / flux-instance version 0.64.0 not in docs/infrastructure.md"), which
                                      # §3.3 answers. If the sweep files 0.64.1 version rows, add their ids here.
premises:
  # One allowed read each. All run live at authoring 2026-12-08.
  - id: operator-image-current
    why: current claims operator image v0.64.0. If it moved, the diffs in 1.3/1.4 and the helm revisions in section 5 are wrong.
    run: kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/controlplaneio-fluxcd/flux-operator:v0.64.0
  - id: both-charts-current
    why: Both HRs must be on 0.64.0 (kubectl lists them in argument order, flux-operator then flux-instance).
    run: kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].status.history[0].chartVersion}'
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
      The no-controller-roll claim holds only while distribution.version is the exact string v2.9.6. The
      operator embeds Flux v2.10.1 manifests; a semver range would let it roll all six controllers.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.version}'
    expect_exact: v2.9.6
  - id: distribution-registry-upstream
    why: >-
      0.64.1 re-pins image digests ONLY for the ENTERPRISE variants (config/data/flux-images/*/enterprise-*.yaml).
      They are irrelevant only while the registry is upstream ghcr.io/fluxcd.
    run: kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.distribution.registry}'
    expect_exact: ghcr.io/fluxcd
  - id: no-health-check-exprs
    why: >-
      The one operator-binary change in 0.64.1 (web UI, upstream PR 1128) alters how spec.healthCheckExprs of a
      Kustomization/HelmRelease are evaluated for the UI. It is inert only while no object declares any.
    run: kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o jsonpath='{range .items[*]}{.spec.healthCheckExprs}{"\n"}{end}' | grep -c 'apiVersion'
    expect_exact: "0"
  - id: operator-web-ui-not-routed
    why: >-
      The web UI (container port 9080) is the only surface whose behaviour changes. It must not be behind
      any HTTPRoute, or the change becomes user-visible and capability_change needs re-assessing.
    run: kubectl get httproute -A -o jsonpath='{range .items[*]}{.spec.rules[*].backendRefs[*].name}{"\n"}{end}' | grep -c 'flux-operator'
    expect_exact: "0"
  - id: flux-crds-single-stored-version
    why: >-
      The operator's storage-version migrator returns early when a CRD has exactly one stored version, so the
      restart of the operator pod migrates nothing.
    run: kubectl get crd -l app.kubernetes.io/part-of=flux -o jsonpath='{range .items[*]}{.status.storedVersions}{"\n"}{end}' | grep -c ','
    expect_exact: "0"
  - id: target-operator-chart-published
    why: The target operator chart must resolve from the OCI registry the HelmRepository points at.
    run: helm show chart oci://ghcr.io/controlplaneio-fluxcd/charts/flux-operator --version 0.64.1 | grep '^version:'
    expect_exact: "version: 0.64.1"
  - id: target-instance-chart-published
    why: Same, for the instance chart.
    run: helm show chart oci://ghcr.io/controlplaneio-fluxcd/charts/flux-instance --version 0.64.1 | grep '^version:'
    expect_exact: "version: 0.64.1"
  - id: cluster-reconciles-clean
    why: >-
      Gate 4.6 asserts notready=0 after the change; a pre-existing not-Ready object would fail it for a
      reason this plan did not cause. Suspended objects excluded, as in FluxResourceNotReady.
    run: >-
      kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A
      -o jsonpath='{range .items[*]}{.spec.suspend}{"/"}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
      | grep -v -e '^true/' -e '^false/True$' -e '^/True$' | wc -l | tr -d ' '
    expect_exact: "0"          # 289 ks+hr total, notready=0 at authoring; one object mid-upgrade -> re-run once before STOP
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
status: superseded   # 2026-12-12 final scheduler: OBSOLETE (round-2 review needs-fix) - upstream v0.65.0 (2026-12-10, Renovate #721) supersedes 0.64.1; nothing applied (live 0.64.0); re-plan as flux-fleet-0.65.0 and re-measure 1.2-1.4 (api/v1 + possible CRD schema change)
window: null                          # RECOMMENDED: sat-attended or sun-attended (the deny rule asks for an attended window).
                                      # Not sun-attended:2026-12-13 (flux-oci-chart-sources holds it), not a night that runs
                                      # any plan in conflicts_with, not a night whose Step 0 lands a kube-prometheus-stack bump.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/flux-upgrade.md
  - docs/sops/flux-image-automation-push-auth.md
  - docs/sops/maintenance-windows.md
  - docs/sops/disaster-recovery.md
generated: "2026-12-08"
---

# flux-fleet 0.64.0 -> 0.64.1 (flux-operator + flux-instance charts)

## 1. Summary & why held

### 1.1 What changes

Both halves of the Flux control-plane chart family move 0.64.0 -> 0.64.1, **operator first, then
instance, in two commits** (1.6).

| HelmRelease (ns flux-system) | chart | effect (measured, 1.3) |
|---|---|---|
| `flux-operator` | 0.64.0 -> 0.64.1 | **operator pod rolls** to image `v0.64.1`. Everything else: labels only. No CRD schema change |
| `flux-instance` | 0.64.0 -> 0.64.1 | **labels only** (`helm.sh/chart`, `app.kubernetes.io/version`). FluxInstance spec byte-identical |

`kubernetes/bootstrap/apps/helmfile.yaml` (the DR bootstrap pins) moves with each stage. Flux does not
reconcile that file.

**The distribution does NOT move.** `instance.distribution.version: v2.9.6` is an exact pin in
`instance/helm-values.yaml` (not Renovate-tracked, `docs/sops/flux-upgrade.md` §2), so the six
controllers keep their images. The distribution bump to v2.10.x is a separate high-risk plan and is
out of scope here.

### 1.2 Why it was held, and what v0.64.1 contains

The hold is structural, not a detected breaking change. `runbooks/auto-update-policy.yaml` denies
`*flux-operator*` and `*flux-instance*`: *"the GitOps controllers that would revert a bad change are
the thing being changed — attended window, sequenced by the flux-fleet plan (docs/sops/flux-upgrade.md)"*.

Upstream v0.64.1 (published 2026-12-07 15:46Z, not a prerelease), `gh release view v0.64.1` and
`compare/v0.64.0...v0.64.1` (10 commits, 22 files), read 2026-12-08:

| PR | upstream text | reaches us? |
|---|---|---|
| #1122 | *"mcp: default to localhost for http transport when not in-cluster"* (`cmd/mcp/main.go`) | **no.** Separate MCP server binary; no MCP Deployment runs in `flux-system` |
| #1127 | *"cli: migrate `distro mirror` to `cpar.dev`"* (`cmd/cli/distro_mirror.go`) | **no.** CLI subcommand; not the operator binary, not used here |
| #1128 | *"web: use impersonation for CEL health checks"*: *"The Web UI no longer evaluates Kustomization/HelmRelease `healthCheckExprs` with the operator's cluster-admin client: unauthenticated requests now impersonate the owner's (or tenant default) service account (fetched from the FluxInstance), skip evaluation if none exists, and no longer return CEL error text."* (`internal/web/inventory_objects.go` +141/-23) | **inert.** It is the only change compiled into the operator pod. It runs only when the web UI's inventory endpoint is asked about an owner that declares `spec.healthCheckExprs`. Live: 0 of 289 Kustomizations/HelmReleases declare any (premise `no-health-check-exprs`), and the UI on port 9080 is behind no HTTPRoute (premise `operator-web-ui-not-routed`). The direction of the change is a privilege reduction |
| #1124 | GitHub Actions bumps | no |
| — | `config/data/flux-images/{v2.8.8,v2.9.6,v2.10.1}/enterprise-*.yaml` digests | no (registry is upstream `ghcr.io/fluxcd`, premise `distribution-registry-upstream`) |
| — | `config/manager/kustomization.yaml` tag `v0.64.0 -> v0.64.1` | this is the image bump |

Not touched upstream (queried on the compare file list, count 0): `go.mod`, `go.sum`, `api/`,
`cmd/operator`, `internal/builder`, `internal/controller`, `internal/reporter`. So the libraries the
operator applies the controllers with, the builder, the reconcilers and the `flux_*` reporter are the
same code as v0.64.0.

### 1.3 Rendered chart diff with OUR values (measured 2026-12-08)

`helm template` of both charts at 0.64.0 and 0.64.1 with `app/helm-values.yaml` (`--include-crds`) and
`instance/helm-values.yaml`:

- **flux-operator:** 2605 lines at both versions. 62 changed lines: 30 `helm.sh/chart`, 30
  `app.kubernetes.io/version`, and
  ```
  <           image: "ghcr.io/controlplaneio-fluxcd/flux-operator:v0.64.0"
  >           image: "ghcr.io/controlplaneio-fluxcd/flux-operator:v0.64.1"
  ```
  No object added or removed; no CRD schema line changed; args, ports, probes, RBAC rules unchanged.
- **flux-instance:** 51 lines at both versions; the diff is the 2 label lines.

### 1.4 Will the six controllers re-render? Measured with the v0.64.1 builder: NO

`flux-operator build instance` (the operator's own builder), `darwin_arm64` release assets, against
the **live FluxInstance spec**, 2026-12-08:

| build | lines | `diff` vs v0.64.0 |
|---|---|---|
| v0.64.0 | 7585 | - |
| v0.64.1 | 7585 | **empty (byte-identical)** |
| **positive control:** v0.64.1 with `version: v2.10.1` | - | 945 lines |

Expected: when the new operator pod starts and re-applies the FluxInstance, the server-side apply is
a no-op and **no controller restarts**. Gate 4.4 is the check.

**Verdict:** for breakage, the hold is a **false positive**; risk low. The plan exists because of
what is being changed, not because of what the change does.

### 1.5 The control-plane recursion: who reverts a broken operator?

**helm-controller** applies both HelmRelease upgrades and their revert, and it is one of the six
controllers that do not roll:

- **Operator pod broken** (crashloop, bad reporter), controllers untouched: the git revert converges
  through source-controller -> kustomize-controller -> helm-controller. The live HR also carries
  `upgrade.remediation.strategy: rollback, retries: 3`, so helm-controller rolls a failed operator
  upgrade back by itself. Loss while down: the `flux_*` metrics.
- **Operator re-applied the controllers into a broken state** (4.4 FAIL plus 4.6 FAIL): Flux cannot
  apply its own revert. Use the Flux-independent path in §5 step 2.

Execution: the deny rule asks for an attended window and `shared: [flux]` keeps the plan out of the
unattended pre-approved lane regardless of `risk: low`. The plan needs an operator GO.

### 1.6 Order: operator first, then instance — and why two commits

Evidence that operator-first is the intended order:

- The operator chart ships the `fluxinstances.fluxcd.controlplane.io` CRD and the controller that
  reads it; the instance chart renders exactly one `FluxInstance` object (51 lines, 1.3).
- `kubernetes/bootstrap/apps/helmfile.yaml`: `flux-instance` has `needs: ['flux-system/flux-operator']`.
- `instance/helmrelease.yaml`: `dependsOn: flux-operator`; `docs/sops/flux-upgrade.md` §3 and §4 step 4
  drive `hr flux-operator` before `hr flux-instance`.

Evidence that **one commit does not produce that order here** (repo correction, see §6):
`helm history` shows the instance release upgraded BEFORE the operator on both previous single-commit
bumps: 2026-12-01 instance rev 10 at 21:42:35, operator rev 6 at 21:42:43; 2026-11-03 instance rev 9
at 18:40:15, operator rev 5 at 18:40:18. The two HRs are applied by two independent Kustomizations,
and `dependsOn` only waits for the dependency to be Ready, which the not-yet-updated operator HR still
is. For 0.64.1 the order is immaterial to correctness (no CRD schema change, instance chart is labels
only), but two commits cost about two minutes, make the order deterministic, and attribute gates
4.1-4.4 to the operator alone.

## 2. Pre-checks

Run from `/Users/mu/code/cberg-home-nextgen` in zsh. If any check fails, stop and do not commit.

```bash
cd /Users/mu/code/cberg-home-nextgen
# a) premises (all 14 must PASS)
.venv/bin/python3 runbooks/plan-premises.py flux-fleet-0.64.1 --require-premises

# b) no Renovate PR and no local edit is already moving these files
gh pr list --state open --search "flux operator group" --json number,title -q '.[]|"\(.number) \(.title)"'
# PASS: no line naming flux-operator / flux-instance (only unrelated hits such as #503 "flate group").
# A flux group PR for 0.64.1 exists -> do not merge it; run §3 as written, then close it (§3.3).
# A PR for anything NEWER than 0.64.1 -> STOP, refresh this plan in place (README "When the held target MOVES").
git status --short kubernetes/apps/flux-system/flux-operator kubernetes/bootstrap/apps/helmfile.yaml docs/infrastructure.md
# PASS: empty (another session's uncommitted edit to these files -> STOP)

# c) upstream has not yanked or superseded v0.64.1; the target image exists
gh release view v0.64.1 -R controlplaneio-fluxcd/flux-operator --json isPrerelease,isDraft -q '"\(.isPrerelease) \(.isDraft)"'   # PASS: false false
gh release list -R controlplaneio-fluxcd/flux-operator --limit 2   # informational: anything newer -> read its notes first
TOK=$(curl -s "https://ghcr.io/token?scope=repository:controlplaneio-fluxcd/flux-operator:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -s -o /dev/null -w '%{http_code}\n' -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.oci.image.index.v1+json' \
  https://ghcr.io/v2/controlplaneio-fluxcd/flux-operator/manifests/v0.64.1      # PASS: 200 (measured 200 on 2026-12-08)

# d) repo is at the revision Flux has applied (no in-flight reconcile of a newer commit)
git fetch -q origin
kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}{"\n"}'
git rev-parse origin/main
# PASS: the sha in the artifact revision equals origin/main.

# e) snapshot known-good state OUTSIDE the repo (used by 4.4, 4.5 and section 5)
mkdir -p /tmp/flux-fleet-0641 && cd /tmp/flux-fleet-0641
kubectl get deploy -n flux-system source-controller kustomize-controller helm-controller \
  notification-controller image-reflector-controller image-automation-controller \
  -o jsonpath='{range .items[*]}{.metadata.name}{" gen="}{.metadata.generation}{" img="}{.spec.template.spec.containers[0].image}{"\n"}{end}' \
  > ctrl-before.txt
kubectl get pods -n flux-system -l 'app in (source-controller,kustomize-controller,helm-controller,notification-controller,image-reflector-controller,image-automation-controller)' \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.startTime}{"\n"}{end}' > ctrl-pods-before.txt
wc -l ctrl-before.txt ctrl-pods-before.txt        # PASS: 6 and 6
kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}' > operator-before.txt
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.status.lastAppliedRevision}{"\n"}' > fi-rev-before.txt
kubectl get crd fluxinstances.fluxcd.controlplane.io fluxreports.fluxcd.controlplane.io \
  resourcesets.fluxcd.controlplane.io resourcesetinputproviders.fluxcd.controlplane.io -o yaml > operator-crds-before.yaml
helm history flux-operator -n flux-system --max 3 > helm-op-before.txt
helm history flux-instance -n flux-system --max 3 > helm-inst-before.txt
tail -1 helm-op-before.txt; tail -1 helm-inst-before.txt
# EXPECT (measured 2026-12-08): flux-operator rev 6 deployed flux-operator-0.64.0;
#                               flux-instance rev 10 deployed flux-instance-0.64.0.
# If the numbers differ, write the real ones down: section 5 step 2 uses them.
# Break-glass material for §5 step 2c: known-good controller manifests from the v0.64.0 builder
gh release download v0.64.0 -R controlplaneio-fluxcd/flux-operator -p 'flux-operator_0.64.0_darwin_arm64.tar.gz' -D cli-0640 --clobber
tar -xzf cli-0640/flux-operator_0.64.0_darwin_arm64.tar.gz -C cli-0640
kubectl get fluxinstance flux -n flux-system -o json \
  | /Users/mu/code/cberg-home-nextgen/.venv/bin/python3 -I -c 'import sys,json,yaml; d=json.load(sys.stdin); print(yaml.safe_dump({"apiVersion":d["apiVersion"],"kind":d["kind"],"metadata":{"name":"flux","namespace":"flux-system"},"spec":d["spec"]}))' > fi.yaml
./cli-0640/flux-operator build instance -f fi.yaml > known-good-controllers.yaml
wc -l known-good-controllers.yaml     # PASS: 7585 (measured 2026-12-08). 0 or an error -> STOP: no break-glass material.
cd /Users/mu/code/cberg-home-nextgen

# f) Prometheus baseline for the flux_* instrument (port-forward by PID, never kill %1)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
pq() { curl -s --get http://localhost:19090/api/v1/query --data-urlencode "query=$1" \
  | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "EMPTY")'; }
pq 'count(flux_resource_info)' | tee /tmp/flux-fleet-0641/series-before.txt   # 484 on 2026-12-08
pq 'count(count by (kind) (flux_resource_info))'                              # PASS: 10 (measured 10)
pq 'count(flux_resource_info{ready="False",suspended="False"})'               # PASS: EMPTY
pq 'count(flux_operator_info{version="v0.64.0"})'                             # PASS: 1
pq 'count(flux_operator_info{version="v0.64.1"})'                             # PASS: EMPTY  <- negative control for gate 4.2
pq 'max_over_time(count(flux_resource_info{ready="False",suspended="False"})[14d:10m])'   # POSITIVE CONTROL for 4.6: non-EMPTY (35 on 2026-12-08); EMPTY -> the ready="False" gate cannot fail, STOP
pq 'count(count_over_time(ALERTS{alertname="FluxResourceNotReady"}[14d]))'    # POSITIVE CONTROL for the 4.6 ALERTS gate: non-EMPTY (1284 on 2026-12-08); EMPTY -> retry [30d]; still EMPTY -> the 4.6 ALERTS line is informational only
pq 'count(ALERTS{alertname=~"Flux.*",alertstate="firing"})'                   # PASS: EMPTY
pq 'max(container_memory_working_set_bytes{namespace="flux-system",container="manager",pod=~"flux-operator-.*"})' | tee /tmp/flux-fleet-0641/opmem-before.txt   # 217067520 (~207 MiB) at authoring
kill $PF 2>/dev/null
# Fleet-size baseline for gate 4.6 (never compare against a hardcoded total; 289 at authoring)
kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o json \
  | python3 -c 'import sys,json; it=json.load(sys.stdin)["items"]; bad=[i["metadata"]["namespace"]+"/"+i["metadata"]["name"] for i in it if not i["spec"].get("suspend") and not any(c["type"]=="Ready" and c["status"]=="True" for c in i.get("status",{}).get("conditions",[]))]; print("total=%d notready=%d %s" % (len(it), len(bad), bad))' | tee /tmp/flux-fleet-0641/total-before.txt
# PASS: notready=0. One object mid-upgrade -> wait 2 min and re-run before STOP.

# g) push path works (the rollback is a push)
git push --dry-run origin main && echo PUSH_OK
```

**Not done, and why.** `flux-upgrade.md` §4 step 2 sets `retries: 0` / `cleanupOnFail: false` so that
helm remediation cannot half-revert a **six-controller roll**. No controller rolls here (1.4). The
only workload that rolls is the operator Deployment, and an automatic helm rollback of it to 0.64.0
is the failure mode we want, not a hazard. Gate 4.1 detects one if it happens. The SOP's distribution
edit, CRD storage migration (Example B) and strict-substitution handling (Example C) do not apply:
the distribution does not move.

## 3. Steps

All three edits were dry-tested on scratch copies on macOS (BSD sed) on 2026-12-08; the resulting
diff lines are quoted with each step.

### 3.1 Stage A: flux-operator chart 0.64.0 -> 0.64.1

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's/^      version: 0\.64\.0$/      version: 0.64.1/' \
  kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml
sed -i '' -e '/charts\/flux-operator$/{n;s/^    version: 0\.64\.0$/    version: 0.64.1/;}' \
  kubernetes/bootstrap/apps/helmfile.yaml
git diff --stat -- kubernetes/apps/flux-system/flux-operator/ kubernetes/bootstrap/apps/helmfile.yaml
# EXPECT: 2 files, 2 insertions, 2 deletions:
#   app/helmrelease.yaml  12c12  <       version: 0.64.0  >       version: 0.64.1
#   helmfile.yaml         41c41  <     version: 0.64.0    >     version: 0.64.1
kubeconform -summary -ignore-missing-schemas kubernetes/apps/flux-system/flux-operator/
cat > /tmp/flux-fleet-0641/msg-a.txt <<'EOF'
fix(flux): flux-operator chart 0.64.0 -> 0.64.1 (plan flux-fleet-0.64.1, stage A)

Operator image v0.64.0 -> v0.64.1. Rendered diff is the image tag plus
chart labels; no CRD schema change. Distribution stays v2.9.6.

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
EOF
git commit --only kubernetes/apps/flux-system/flux-operator/app/helmrelease.yaml \
  kubernetes/bootstrap/apps/helmfile.yaml -F /tmp/flux-fleet-0641/msg-a.txt
git log -1 --format=%s          # MUST be the subject above (shared-worktree message-swap guard); amend before push if not
git show --stat HEAD            # MUST list exactly the two files
git rev-parse HEAD > /tmp/flux-fleet-0641/sha-a.txt
```
```bash
git push origin main
```

Propagation: GitHub webhook -> `httproute/flux-webhook` -> `receiver/github-receiver` -> GitRepository
`flux-system` -> Kustomization `flux-operator` -> helm-controller upgrades `hr/flux-operator`.
Observe; do not force unless stalled:

```bash
for i in $(seq 1 20); do
  R=$(kubectl get hr -n flux-system flux-operator -o jsonpath='{.status.history[0].chartVersion}')
  echo "$(date +%T) $R"; [ "$R" = "0.64.1" ] && break; sleep 30
done
[ "$R" = "0.64.1" ] && echo PROPAGATED_A || echo "NOT_PROPAGATED after 10 min -> run the reconcile lines below"
# Only if not propagated (webhook did not fire); order per docs/sops/flux-upgrade.md §4 step 4:
#   flux reconcile source git flux-system -n flux-system
#   flux reconcile ks flux-operator -n flux-system
#   flux reconcile hr flux-operator -n flux-system
```

**Run gates 4.1 (operator row), 4.2, 4.3 and 4.4 now.** Any FAIL -> §5, and do not start stage B.

### 3.2 Stage B: flux-instance chart 0.64.0 -> 0.64.1

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's/^      version: 0\.64\.0$/      version: 0.64.1/' \
  kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml
sed -i '' -e '/charts\/flux-instance$/{n;s/^    version: 0\.64\.0$/    version: 0.64.1/;}' \
  kubernetes/bootstrap/apps/helmfile.yaml
git diff --stat -- kubernetes/apps/flux-system/flux-operator/ kubernetes/bootstrap/apps/helmfile.yaml
# EXPECT: 2 files, 2 insertions, 2 deletions:
#   instance/helmrelease.yaml  12c12  <       version: 0.64.0  >       version: 0.64.1
#   helmfile.yaml              48c48  <     version: 0.64.0    >     version: 0.64.1
grep -c '^    version: 0.64.0$' kubernetes/bootstrap/apps/helmfile.yaml    # EXPECT: 0 (both flux pins moved)
cat > /tmp/flux-fleet-0641/msg-b.txt <<'EOF'
fix(flux): flux-instance chart 0.64.0 -> 0.64.1 (plan flux-fleet-0.64.1, stage B)

Labels only; FluxInstance spec unchanged, distribution stays v2.9.6.

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
EOF
git commit --only kubernetes/apps/flux-system/flux-operator/instance/helmrelease.yaml \
  kubernetes/bootstrap/apps/helmfile.yaml -F /tmp/flux-fleet-0641/msg-b.txt
git log -1 --format=%s          # MUST be the stage B subject; amend before push if not
git show --stat HEAD            # MUST list exactly the two files
git rev-parse HEAD > /tmp/flux-fleet-0641/sha-b.txt
```
```bash
git push origin main
```
```bash
for i in $(seq 1 20); do
  R=$(kubectl get hr -n flux-system flux-instance -o jsonpath='{.status.history[0].chartVersion}')
  echo "$(date +%T) $R"; [ "$R" = "0.64.1" ] && break; sleep 30
done
[ "$R" = "0.64.1" ] && echo PROPAGATED_B || echo "NOT_PROPAGATED after 10 min -> flux reconcile source git flux-system / ks flux-instance / hr flux-instance (all -n flux-system)"
```

**Run gates 4.1 (both rows), 4.4 again, 4.5 and 4.6.**

### 3.3 Follow-up commit (ONLY after section 4 is fully green)

`docs/infrastructure.md` still says 0.62.1 in three places (lines 113, 114, 136 at authoring; this is
what findings F-f9f9c236 and F-29578460 report). Dry-tested: 3 lines change, each to `0.64.1`.

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' -e 's#^\(| [45] | Flux [A-Za-z]* | `oci://ghcr.io/controlplaneio-fluxcd/charts/flux-[a-z]*` | \)0\.62\.1 |#\10.64.1 |#' \
          -e 's#(flux-operator/flux-instance chart 0\.62\.1)#(flux-operator/flux-instance chart 0.64.1)#' \
  docs/infrastructure.md
git diff --stat -- docs/infrastructure.md   # EXPECT: 1 file, 3 insertions, 3 deletions. 0 -> the lines moved; edit by hand
cat > /tmp/flux-fleet-0641/msg-docs.txt <<'EOF'
docs(flux): infrastructure.md to flux charts 0.64.1

No cluster effect. Plan flux-fleet-0.64.1.

Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>
EOF
git commit --only docs/infrastructure.md -F /tmp/flux-fleet-0641/msg-docs.txt
git log -1 --format=%s && git show --stat HEAD
```
```bash
git push origin main
```

Then: close any Renovate flux group PR for 0.64.1 found in §2 b
(`gh pr close <n> --comment "Applied by plan flux-fleet-0.64.1"`), retire this plan file per
`runbooks/maintenance/plans/README.md`, and close the findings in `finding_refs` (agent-attached rows
do not auto-close), in a call separate from any `git commit`:

```bash
source runbooks/lib/sweep-pg-dsn.sh && sweep_pg_dsn_up || exit 1
.venv/bin/python3 runbooks/policy-cli.py finding close F-f9f9c236 --commit $(git rev-parse HEAD)
.venv/bin/python3 runbooks/policy-cli.py finding close F-29578460 --commit $(git rev-parse HEAD)
sweep_pg_dsn_down
```

## 4. Verification

Each gate states what its failure prints. Re-establish the Prometheus port-forward (the `PF=$!` form
from 2 f) and re-define `pq` first.

### 4.1 Releases deployed at 0.64.1, no remediation rollback

```bash
kubectl get hr -n flux-system flux-operator flux-instance \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.history[0].chartVersion}{" "}{.status.history[0].status}{" "}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
helm history flux-operator -n flux-system --max 2
helm history flux-instance -n flux-system --max 2
```
- **PASS after stage A:** `flux-operator 0.64.1 deployed True` (helm rev 7, `flux-operator-0.64.1`,
  "Upgrade complete") and `flux-instance 0.64.0 deployed True`.
- **PASS after stage B:** both rows `0.64.1 deployed True`; instance helm rev 11 `flux-instance-0.64.1`.
- **FAIL looks like:** chartVersion `0.64.0` with a newer revision described as `Rollback to 6`
  (remediation fired); `Ready False` with `upgrade retries exhausted`; a HelmChart fetch error for 0.64.1.

### 4.2 The operator serving metrics IS the new build

```bash
kubectl get deploy -n flux-system flux-operator -o jsonpath='{.spec.template.spec.containers[0].image}{" avail="}{.status.availableReplicas}{"\n"}'
kubectl get pods -n flux-system -l app.kubernetes.io/name=flux-operator \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.containers[0].image}{" "}{.status.phase}{" ready="}{.status.containerStatuses[0].ready}{" restarts="}{.status.containerStatuses[0].restartCount}{" started="}{.status.startTime}{"\n"}{end}'
sleep 60   # one scrape interval after the new pod is Ready
pq 'count(flux_operator_info{version="v0.64.1"})'
pq 'count(flux_operator_info{version="v0.64.0"})'
pq 'up{namespace="flux-system",pod=~"flux-operator-.*"}'
kubectl logs deploy/flux-operator -n flux-system --since=10m | grep -c -i -e '"level":"error"' -e 'panic'
```
- **PASS:**
  - Deployment line `ghcr.io/controlplaneio-fluxcd/flux-operator:v0.64.1 avail=1`;
  - exactly one pod, its own image `...:v0.64.1`, `Running ready=true restarts=0`, `started=` later
    than the stage A push (the pod line, not the Deployment line, proves the NEW generation is the
    one that is Ready);
  - `flux_operator_info` returns `1` for `v0.64.1` and `EMPTY` for `v0.64.0`; `up` returns `1`;
  - the error/panic count is `0` (measured `0` over 24 h on v0.64.0 at authoring).
- **FAIL looks like:**
  - a pod line still showing `v0.64.0`, or two pod lines (rollout stuck; `ImagePullBackOff` in `kubectl describe pod`);
  - `ready=false` or rising restarts;
  - `v0.64.1` -> `EMPTY`. This gate can fail: at authoring this exact query returned `EMPTY` and the
    `v0.64.0` query returned `1`. EMPTY for BOTH, or `up` EMPTY/0: the scrape is broken; treat as FAIL;
  - a non-zero log count: read the lines. Not automatically a revert; if 4.3-4.4 pass, record it and
    decide with the operator.

CONTROL: metric flux_operator_info — the `count` with `version="v0.64.1"` must be exactly 1 after the roll, and the v0.64.0 series must be gone.

### 4.3 The operator still reports the whole fleet (contents, not shape)

```bash
pq 'count(flux_resource_info)'; cat /tmp/flux-fleet-0641/series-before.txt
curl -s --get http://localhost:19090/api/v1/query --data-urlencode 'query=count by (kind) (flux_resource_info)' \
  | python3 -c 'import sys,json; print(sorted((r["metric"]["kind"],r["value"][1]) for r in json.load(sys.stdin)["data"]["result"]))'
```
CONTENTS ASSERTION: the new operator's report of every Flux object is complete — measured by
`count(flux_resource_info)` and its per-kind breakdown from a scrape taken after the new pod started,
compared to the 2 f baseline (484 series; Kustomization 162, HelmRelease 127, HelmChart 119,
HelmRepository 37, ImagePolicy 11, ImageRepository 10, ImageUpdateAutomation 9, GitRepository 4,
OCIRepository 4, Receiver 1 on 2026-12-08).

- **PASS:** count within +/-5 of the baseline AND all 10 kinds present, each within +/-3 of its
  authoring figure.
- **FAIL looks like:** `EMPTY` or `[]` (reporter or scrape broken; never a pass here); a count far
  below the baseline; a missing kind or one kind well below its figure.

CONTROL: metric flux_resource_info — the `count()` floor is baseline-5, with all 10 kinds present. This series is also the input to FluxResourceNotReady / FluxSourceStalled / FluxMetricsAbsent.

### 4.4 The six controllers did NOT roll (the plan's central claim)

```bash
kubectl get deploy -n flux-system source-controller kustomize-controller helm-controller \
  notification-controller image-reflector-controller image-automation-controller \
  -o jsonpath='{range .items[*]}{.metadata.name}{" gen="}{.metadata.generation}{" img="}{.spec.template.spec.containers[0].image}{"\n"}{end}' \
  | diff /tmp/flux-fleet-0641/ctrl-before.txt - && echo CONTROLLERS_UNCHANGED
kubectl get pods -n flux-system -l 'app in (source-controller,kustomize-controller,helm-controller,notification-controller,image-reflector-controller,image-automation-controller)' \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.startTime}{"\n"}{end}' \
  | diff /tmp/flux-fleet-0641/ctrl-pods-before.txt - && echo CONTROLLER_PODS_UNCHANGED
```
- **PASS:** both `..._UNCHANGED` lines print (after stage A, and again after stage B).
- **FAIL looks like:** a diff hunk showing a higher `gen=`, a different image digest, or a new pod
  name/startTime, and the `_UNCHANGED` line missing. The 0.64.1 operator re-applied the controllers
  (1.4 is wrong). Not an outage on its own (check 4.6), but the premise is falsified: stop, record the
  diff, do not start stage B or 3.3, decide revert-vs-keep with the operator. The `diff` is an
  exact-string compare, so any generation or digest change prints. A controller pod that restarted
  for an unrelated reason (node event) also prints here: check `kubectl get events -n flux-system`
  before attributing it.

### 4.5 FluxInstance applied the SAME distribution, spec intact

```bash
kubectl get fluxinstance -n flux-system flux \
  -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{" "}{.status.lastAppliedRevision}{"\n"}'
cat /tmp/flux-fleet-0641/fi-rev-before.txt
kubectl get fluxinstance -n flux-system flux -o jsonpath='{.spec.sync.pullSecret}{"|"}{.spec.distribution.version}{"\n"}'
kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.spec.secretRef.name}{"|"}{.spec.ignore}{"\n"}'
pq 'count(flux_instance_info{ready="True",revision="v2.9.6@sha256:57a1bc1dd355767dbce6a429dfe13fecb8c8cd2910543218861d897bac0d6f15"})'
```
- **PASS:** first line `True v2.9.6@sha256:57a1bc1d...`, identical to the saved revision; second
  `flux-system-git-auth|v2.9.6`; GitRepository shows `flux-system-git-auth|` followed by an ignore
  block containing `!/kubernetes`; the PromQL returns `1` (measured `1` on 2026-12-08).
- **FAIL looks like:** any `v2.10` revision (the operator moved the distribution: a full controller
  roll this plan does not cover; revert immediately, §5); `False` with an apply error; an empty
  `pullSecret` (silent-prune failure, `docs/sops/flux-image-automation-push-auth.md`); an ignore block
  without `!/kubernetes`; PromQL `EMPTY`.

CONTROL: metric flux_instance_info — the `count` with ready="True" and the exact v2.9.6 digest revision label must be 1.

### 4.6 The cluster still reconciles end to end (10-minute soak)

```bash
sleep 600
kubectl get kustomizations.kustomize.toolkit.fluxcd.io,helmreleases.helm.toolkit.fluxcd.io -A -o json \
  | python3 -c 'import sys,json; it=json.load(sys.stdin)["items"]; bad=[i["metadata"]["namespace"]+"/"+i["metadata"]["name"] for i in it if not i["spec"].get("suspend") and not any(c["type"]=="Ready" and c["status"]=="True" for c in i.get("status",{}).get("conditions",[]))]; print("total=%d notready=%d %s" % (len(it), len(bad), bad))' | tee /tmp/flux-fleet-0641/total-after.txt
cat /tmp/flux-fleet-0641/total-before.txt
pq 'count(flux_resource_info{ready="False",suspended="False"})'
pq 'count(ALERTS{alertname=~"FluxResourceNotReady|FluxSourceStalled|FluxMetricsAbsent",alertstate=~"pending|firing"})'
pq 'max(container_memory_working_set_bytes{namespace="flux-system",container="manager",pod=~"flux-operator-.*"})'; cat /tmp/flux-fleet-0641/opmem-before.txt
kubectl get ks -n flux-system flux-system cluster-apps flux-operator flux-instance \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.lastAppliedRevision}{"\n"}{end}'
cat /tmp/flux-fleet-0641/sha-b.txt
kill $PF 2>/dev/null
```
- **PASS:** `notready=0` and `total` within +/-3 of the 2 f baseline; both of the first two PromQL
  lines `EMPTY` (a pass only because 4.3 proved the series exist and the 2 f positive controls proved
  both queries can match); operator memory below 512 MB (baseline ~207 MiB); all four Kustomizations
  at `refs/heads/main@sha1:<stage B sha or later>`. The last point is the end-to-end proof: the stage B
  commit itself travelled webhook/source -> kustomize -> helm after the operator was replaced.
- **FAIL looks like:** `notready=N [ns/name...]`; a non-empty ALERTS count; memory approaching the
  limit; a Kustomization still on a pre-stage-B sha (reconciliation stalled).
- FluxMetricsAbsent has a long `for:` and cannot fire inside this window; the 4.3 floor guards the metric path.

CONTROL: alertname FluxResourceNotReady — must not be pending or firing after the soak.
CONTROL: alertname FluxSourceStalled — must not be pending or firing (it would mean the GitRepository cannot fetch, so nothing deploys, the revert included).
CONTROL: alertname FluxMetricsAbsent — must not be firing. Informational within the window; 4.3 covers it.

## 5. Rollback

Nothing in this plan is forward-only: no CRD schema change, no stored-version change, no data. The
3.3 docs commit has no cluster effect.

**Trigger:** any FAIL in 4.1, 4.2, 4.3, 4.5 or 4.6, or a 4.4 FAIL together with any 4.6 failure.

1. **GitOps revert (preferred; needs source-, kustomize- and helm-controller working).** helm-controller
   applies it, not the operator (1.5), so it works with the operator pod crashlooping as long as 4.4 passed.
   ```bash
   cd /Users/mu/code/cberg-home-nextgen
   git fetch -q origin && git pull --ff-only
   # stage B pushed? revert it first, then stage A (two revert commits, newest first)
   test -s /tmp/flux-fleet-0641/sha-b.txt && git revert --no-edit $(cat /tmp/flux-fleet-0641/sha-b.txt)
   git revert --no-edit $(cat /tmp/flux-fleet-0641/sha-a.txt)
   git log -3 --format=%s && git show --stat HEAD     # only the helmrelease(s) + helmfile.yaml
   ```
   ```bash
   git push origin main
   ```
   helm-controller downgrades the release(s) to 0.64.0 (new helm revisions, e.g. 8 and 12) and the
   operator pod rolls back to v0.64.0. Confirm with step 3. Set this plan to `blocked` with the failure.

2. **Flux-independent path (Flux cannot apply its own revert).** Use it when step 1 has not converged
   within 10 minutes, when 4.4 AND 4.6 failed, or when source-/kustomize-/helm-controller are not
   Available. Nothing here goes through Flux: `kubectl` and `helm` talk to the apiserver directly and
   the helm release history lives in Secrets in `flux-system`.
   ```bash
   # 2a. stop the operator re-applying anything, and stop helm-controller fighting the manual rollback
   kubectl annotate fluxinstance flux -n flux-system fluxcd.controlplane.io/reconcile=disabled --overwrite
   for hr in flux-operator flux-instance; do kubectl patch hr $hr -n flux-system --type merge -p '{"spec":{"suspend":true}}'; done
   # 2b. roll the releases back to the revisions recorded in §2 e (6 and 10 at authoring; re-read the files)
   tail -1 /tmp/flux-fleet-0641/helm-op-before.txt; tail -1 /tmp/flux-fleet-0641/helm-inst-before.txt
   helm rollback flux-operator 6 -n flux-system
   helm rollback flux-instance 10 -n flux-system      # skip if stage B never ran (helm history shows rev 10 deployed)
   #     operator still not on the old image? pin it directly (container name `manager`, verified live 2026-12-08):
   kubectl set image deploy/flux-operator -n flux-system manager=$(cat /tmp/flux-fleet-0641/operator-before.txt)
   kubectl get pods -n flux-system -l app.kubernetes.io/name=flux-operator \
     -o jsonpath='{range .items[*]}{.spec.containers[0].image}{" ready="}{.status.containerStatuses[0].ready}{"\n"}{end}'
   # 2c. ONLY if a CONTROLLER is still broken after 2b: apply the known-good controller manifests
   #     rendered in §2 e by the v0.64.0 builder from the live FluxInstance spec
   kubectl apply --server-side --force-conflicts -f /tmp/flux-fleet-0641/known-good-controllers.yaml
   kubectl get deploy -n flux-system     # all seven AVAILABLE 1 before continuing
   ```
   Then make git match and hand control back, in this order: push the step 1 revert; wait until
   source-controller reports the revert sha
   (`kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}'`);
   un-suspend both HRs (`kubectl patch hr <name> -n flux-system --type merge -p '{"spec":{"suspend":false}}'`);
   remove the annotation (`kubectl annotate fluxinstance flux -n flux-system fluxcd.controlplane.io/reconcile-`).
   Un-suspending BEFORE git is reverted makes helm-controller upgrade straight back to 0.64.1.
   If even 2c fails, follow `docs/sops/disaster-recovery.md`: the bootstrap helmfile
   (`kubernetes/bootstrap/apps/helmfile.yaml`) re-installs both charts with no Flux involved; make
   sure the local checkout carries the reverted 0.64.0 pins first.

3. **Confirm the cluster is back.**
   - 4.1 shows `0.64.0 deployed True` for both releases.
   - 4.2 shows the pod image `v0.64.0`, `flux_operator_info{version="v0.64.0"}` -> `1` and `v0.64.1` -> `EMPTY`.
   - 4.3, 4.4, 4.5 and 4.6 keep their PASS criteria unchanged.
   - `kubectl get fluxinstance flux -n flux-system -o jsonpath='{.metadata.annotations}'` contains no
     `fluxcd.controlplane.io/reconcile` key, and
     `kubectl get hr -n flux-system flux-operator flux-instance -o jsonpath='{.items[*].spec.suspend}'`
     prints nothing or `false false`: a leftover `disabled` / `true` would silently freeze the control plane.
   - `/tmp/flux-fleet-0641/operator-crds-before.yaml` is not expected to be needed (0.64.1 changes CRD
     labels only). It is there for a schema mismatch blocking the 0.64.0 operator; in that case alone,
     `kubectl apply --server-side -f` it.

## 6. Interference notes

- **The three older flux-fleet drafts are obsolete.** `flux-fleet-0.63.0`, `flux-fleet-0.63.1` and
  `flux-fleet-0.64.0` (untracked drafts) all targeted PR #577, which merged on 2026-12-01 (`e087d1da6`);
  0.64.0 is live. Their premises fail (`operator-image-current` expects v0.62.1) and their edit anchors
  (`version: 0.62.1`) match nothing, so none can execute. They are deliberately NOT in
  `conflicts_with`: a ref to a file that is about to be retired becomes a `DEAD-REF`. Not edited here.
- **Repo correction: `dependsOn` does not order a single-commit bump.** `docs/sops/flux-upgrade.md` §3
  says ordering "is enforced in-repo"; helm history shows the instance release upgrading first on
  2026-11-03 and 2026-12-01 (1.6). Harmless for label-only instance charts, but a future bump whose
  instance chart needs a new CRD field must use two commits (as here) or it will race.
- **Reciprocity owed.** `coredns-1.50.5` lists `flux-fleet-0.63.0/0.63.1` in its `conflicts_with`; it
  and the other nine plans in this plan's `conflicts_with` should list `flux-fleet-0.64.1` instead.
  Not edited here (planner contract: one file).
- **Control plane, but not a controller roll.** Only `deployment/flux-operator` restarts (~30-60 s).
  The six controllers keep reconciling, which is why this plan is not `exclusive`.
- **The instrument restarts.** Every Flux alert reads `flux_*` series from the operator pod, so its
  restart leaves a scrape gap of about one interval. A co-tenant plan whose gates read `flux_*` must
  run them after 4.2 passes.
- **Prometheus the same night.** Never share a night with a kube-prometheus-stack bump: it rolls the
  instrument §2 f and §4 read. At authoring a `kube-prometheus-stack-94.5.0.md` draft was being written
  by another session and did not yet parse, so its plan_id could not be put in `conflicts_with` without
  risking a DEAD-REF; the reviewer should add it on BOTH sides once it validates. Renovate PR #661 (a
  kube-prometheus-stack patch) is also open and may land at Step 0. If either lands the same night,
  run this plan only after Prometheus is Ready again and re-take the 2 f baseline.
- **Step 0 must not touch these files.** The deny rules keep the flux charts out of the safe-update
  lane; if a Renovate group PR for 0.64.1 appears, the window must not merge it outside this plan.
- **The revert path rides the public edge.** Propagation and revert start from the GitHub webhook
  (`httproute/flux-webhook`, public record owned by external-dns), hence `external-dns-1.24.0` in
  `conflicts_with`. If the webhook is dead, source-controller still polls GitHub (`sync.interval: 1m`).
- **flux-oci-chart-sources** (`sun-attended:2026-12-13`): if it runs first and moves these two HRs to
  `spec.chartRef`, the §3 edit target and premises `edit-anchor-*` change; refresh this plan in place.
- **Out of scope:** the distribution bump to Flux 2.10.x (it is what moves the six controller images;
  note `alerts`/`providers` CRDs are stored `v1beta3` and will need the storage migrator then), and
  adopting any web-UI or MCP feature.
