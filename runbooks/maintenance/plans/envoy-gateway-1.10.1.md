---
plan_id: envoy-gateway-1.10.1
component: envoy-gateway
also_covers:
  - gateway-crds-helm                 # the vendored CRDs under crds/ (revendor.sh 1.10.1), same commit
pr: 717                               # Renovate "fix(container): update gateway-helm ( 1.10.0 → 1.10.1 )". It bumps ONLY the
                                      # chart line (1 file). Executed as one direct commit on main that also re-vendors
                                      # the CRDs (§3); PR #717 is then closed as already-applied (§3.4).
kind: chart
current: "1.10.0"
target: "1.10.1"
update_type: patch
risk: medium                          # Probability low: a patch, data-plane Envoy image is PINNED and does not change,
                                      # Gateway API bundle unchanged (v1.6.1), one EG CRD validation limit relaxed. Impact
                                      # total if wrong: EG is the ONLY HTTP data plane (107 HTTPRoutes, .103 LAN + .104
                                      # public edge) and this still rolls the controller AND all 6 proxy pods (the
                                      # shutdown-manager sidecar is the EG image) AND restarts k8s-gateway twice (§1.3).
est_duration_min: 70                  # §2 15 + §3 edits/commit 8 + reconcile+rolls ~10 + DNS gate x2 ~12 + §4 ~15 + soak 10
needs_reboot: false
exclusive: true                       # every other plan's reachability/auth gate goes THROUGH this data plane and every
                                      # name resolves through the k8s-gateway this restarts: a co-tenant confounds and is
                                      # confounded. Same rule as the executed envoy-gateway-1.10.0.
touches:
  namespaces: [network]
  resources:
    - helmrelease/network/envoy-gateway                     # chart 1.10.0 -> 1.10.1 (controller image v1.10.0 -> v1.10.1)
    - kustomization/network/envoy-gateway-crds              # re-applies crds/; ONE CRD changes (envoyproxies, maxItems 64 -> 512)
    - kustomization/network/envoy-gateway
    - deployment/network/envoy-gateway                      # ROLLS (3 pods, PDB minAvailable 2)
    - deployment/network/envoy-internal                     # ROLLS (3 pods): shutdown-manager sidecar gateway:v1.10.0 -> v1.10.1
    - deployment/network/envoy-external                     # ROLLS (3 pods): same; envoy container image UNCHANGED (pinned)
    - deployment/network/k8s-gateway                        # §3.6 DNS gate: rollout restart TWICE (SOP-mandated, §1.3)
    - crd/envoyproxies.gateway.envoyproxy.io                # generation +1 (schema: loadBalancerSourceRanges maxItems)
    - kubernetes/apps/network/envoy-gateway/app/helmrelease.yaml
    - kubernetes/apps/network/envoy-gateway/crds/envoy-gateway.yaml
    - kubernetes/apps/network/envoy-gateway/crds/gateway-api-standard.yaml   # header + blank lines only (helm 4 render, §1.3)
    - docs/applications.md                                  # optional, §3.3 (F-dd4736a3)
  shared:
    - gateway/envoy                   # envoy-internal (.103) + envoy-external (.104) carry EVERY HTTPRoute
    - envoy-internal
    - envoy-external
    - public-edge                     # envoy-external is the internet-facing data plane (cloudflared wildcard)
    - dns                             # k8s-gateway (192.168.55.101) restarted twice by the gate
    - authentik                       # 15 extAuth SecurityPolicies are enforced inside Envoy; §4.4 reads forward-auth
    - monitoring                      # §2.5/§4.2/§4.5 read Prometheus (the window's instrument)
    - flux
depends_on: []
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - app-template-5.4.0                # (b) swaps gateway layer: rolls EG + envoy-internal/-external; (c) its 4.3 ROUTES_SAME gate unjudgeable mid-roll
  - authentik-2026.11.0               # (b) swaps the gateway data plane carrying every extAuth call to its 17 outposts; its G5/G6 depend on it
  - talos-linux-1.14.6                # (b) rolls/drains all 3 nodes + etcd under the proxies; drains compete for the one PDB disruption (§6.2)
  - longhorn-priority-class-critical  # (c) full storage outage: Prometheus/Alertmanager + LAN DNS down; §4.2/§4.5 'not firing' gates unjudgeable
  - flux-oci-chart-sources            # (b) its Stage 6 rolls cilium (CNI, LB-IPAM for .103/.104) + cert-manager under the data plane
  - helm-drift-detection              # (a) both change helmrelease/network/envoy-gateway; (c) its rev-gate settled() needs every HR Ready
  - flux-reconciler-impersonation     # (b) swaps the identity kustomize/helm-controller use to apply our CRDs and HR
  - etcd-timeouts-5000-500            # (b) restarts etcd on all 3 CP nodes; confounds CRD apply, rolls and the k8s-gateway double restart (§3.6)
  - mealie-3.32.0                     # (b)+(c) swaps gateway layer + DNS under mealie; its gate 4.4 reads the envoy-external Lua polyfill
  - nextcloud-mcp-0.263.0             # (b)+(c) rolls envoy-internal + k8s-gateway, the layer under its gate 4.13 (Claude Desktop half)
  - nextcloud-notify-push-35.0.4      # (b)+(c) rolls envoy-external, sole parent of the nextcloud route; its gate G7 unjudgeable mid-roll
  - open-webui-0.14.0                 # (b)+(c) rolls EG + both data planes; its 4.6 public-path check runs through envoy-external
  # 2026-12-17: dead ref superset-0.23.1 pruned (executed nightly 2026-12-17, retired 5202c3e84)
  # plan-refine 2026-12-15: dead ref(s) pgadmin-9.20.0 pruned
  # plan-refine 2026-12-19: dead ref(s) plex-1.43.6.11212 pruned
capability_change: false              # Same behaviour for OUR configuration, established in §1.4 against live objects: the
                                      # v1.10.1 behaviour changes (DynamicResolver address filter, wildcard-listener
                                      # specificity, telemetry ReferenceGrant flag, global-ratelimit mTLS, weight-0 policy
                                      # rejection, mergeGateways warning) all key on features this cluster does not use
                                      # (0 DynamicResolver Backends, no listener hostnames, no telemetry backendRefs, Local
                                      # rate limits only, no weight-0 refs, no mergeGateways). ONE change keys on a mode we
                                      # DO use (deploy.type GatewayNamespace): stricter proxy-to-controller xDS client auth.
                                      # Our proxies already present what it requires (§1.4 row; gated by §4.2), so it is a
                                      # compatibility risk, not a capability change. The one API change is a RELAXED
                                      # validation limit on a field we do not set. No new route, permission or exposure.
rollback_class: git-revert            # ESTABLISHED (§1.5): Gateway API bundle stays v1.6.1 so the safe-upgrades VAP floor
                                      # does not move; the committed 1.10.0 CRDs were measured admissible by a server dry-run
                                      # 2026-12-14 (20/20, 0 denied; v1.5.1 control denied=10). §2.7 re-proves it before the change.
autonomy_override: human-gated        # shared gateway/dns/authentik derive HUMAN-GATED anyway; attended window only.
security_ref: null                    # null pending security-agent assessment of F-54934a55; if it is rated real, set
                                      # security_ref: F-54934a55 and re-slot earlier. Upstream notes carry a security section,
                                      # tracked as F-54934a55 (unassessed); its applicability is NOT assessed in this public
                                      # file (vulnerability-disclosure SOP).
finding_refs:
  - F-c63ead4d                        # version finding, this target (chart 1.10.0 -> 1.10.1, first_seen 2026-12-14 02:20 UTC)
  - F-54934a55                        # plan-driver: upstream security section applicability, unassessed
  - F-dd4736a3                        # doc: docs/applications.md (now line 235) still says gateway-helm 1.9.2; §3.3 fixes it
review: needs-fix@2026-12-14   # plan-reviewer 2026-12-14: needs-fix (see status note)
status: draft   # 2026-12-14 final scheduler: NEEDS-FIX (premises 12/12 PASS): §4.1 prints containerStatus image (config digest sha256:...) so the envoy-image check FAILs on a healthy rollout; compare spec image / imageID instead
window: null   # 2026-12-14: needs-fix, not slotted
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/envoy-gateway-upgrade.md
  - docs/sops/k8s-gateway-dns.md
  - docs/sops/gateway-api-httproute.md
  - docs/sops/authentik.md
generated: "2026-12-14"
premises:
  - id: hr-chart-is-1.10.0
    why: "current: and §5's restore target. Any other value means the chart moved by another path; re-plan."
    run: kubectl get helmrelease envoy-gateway -n network -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "1.10.0"
  - id: hr-ready
    why: "Do not upgrade a controller that is already failing; it renders both proxy Deployments."
    run: kubectl get helmrelease envoy-gateway -n network -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: live-controller-v1.10.0
    why: "Git and cluster agree before the edit, so the roll is attributable to this change."
    run: kubectl get deploy envoy-gateway -n network -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "docker.io/envoyproxy/gateway:v1.10.0"
  - id: proxy-sidecar-v1.10.0
    why: "The reason the 6 proxy pods roll (§1.2). If the sidecar is not the EG image, the proxy roll and §4.1 change."
    run: kubectl get deploy envoy-internal -n network -o jsonpath='{.spec.template.spec.containers[?(@.name=="shutdown-manager")].image}'
    expect_exact: "docker.io/envoyproxy/gateway:v1.10.0"
  - id: data-plane-pin-1.40.2
    why: "This plan does NOT touch the Envoy pin; §4.1 asserts it is unchanged after the roll."
    run: kubectl get deploy envoy-external -n network -o jsonpath='{.spec.template.spec.containers[?(@.name=="envoy")].image}'
    expect_exact: "docker.io/envoyproxy/envoy:distroless-v1.40.2@sha256:09ca6f2140a61ad8df11779a4a30d52b48433d444466328494f9188c9c35eded"
  - id: vendored-crds-from-1.10.0
    why: "Both vendored files must come from the current chart, or §3.2's content comparison uses the wrong baseline."
    run: grep -h '^# Source. oci' kubernetes/apps/network/envoy-gateway/crds/gateway-api-standard.yaml kubernetes/apps/network/envoy-gateway/crds/envoy-gateway.yaml | sort -u
    expect_exact: "# Source: oci://docker.io/envoyproxy/gateway-crds-helm:1.10.0"
  - id: vendored-bundle-v1.6.1
    why: "THE rollback premise: git-revert class rests on the Gateway API bundle NOT moving (1.10.1 also ships v1.6.1)."
    run: grep -ho 'bundle-version. v[0-9.]*' kubernetes/apps/network/envoy-gateway/crds/gateway-api-standard.yaml | sort -u
    expect_exact: "bundle-version: v1.6.1"
  - id: safe-upgrades-vap-present
    why: "§1.5 and §2.7 reason about this policy; confirm it is the one in force."
    run: kubectl get validatingadmissionpolicy safe-upgrades.gateway.networking.k8s.io -o name
    expect_exact: "validatingadmissionpolicy.admissionregistration.k8s.io/safe-upgrades.gateway.networking.k8s.io"
  - id: no-dynamic-resolver-backend
    why: "capability_change false rests on this: v1.10.1 changes DynamicResolver behaviour (503/403). Only Endpoints-type Backends may exist."
    run: kubectl get backend -A -o jsonpath='{range .items[*]}{.spec.type} {end}'
    expect_matches: '^(Endpoints\s*)+$'
  - id: both-gateways-programmed
    why: "Start from a serving data plane; a pre-existing Programmed=False would be blamed on the bump."
    run: >-
      kubectl get gateway -n network -o jsonpath='{range .items[*]}{.metadata.name}={.status.conditions[?(@.type=="Programmed")].status} {end}'
    expect_matches: '^envoy-external=True envoy-internal=True\s*$'
  - id: nine-eg-pods-ready
    why: "The surge-first rolls and PDB minAvailable 2 assume 3/3 per Deployment at the start."
    run: >-
      kubectl get deploy envoy-internal envoy-external envoy-gateway -n network -o jsonpath='{range .items[*]}{.metadata.name}={.status.readyReplicas} {end}'
    expect_matches: '^envoy-internal=3 envoy-external=3 envoy-gateway=3\s*$'
  - id: k8s-gateway-3-ready
    why: "The DNS restart gate rolls k8s-gateway twice under PDB minAvailable 2; it must start at 3/3."
    run: kubectl get deploy k8s-gateway -n network -o jsonpath='{.status.readyReplicas}'
    expect_exact: "3"
needs_replan: "premise-fail: nine-eg-pods-ready: got 'envoy-internal=2 envoy-external=2 envoy-gateway=2', want match /^envoy-internal=3 env; k8s-gateway-3-ready: got '2', want exactly '3'"
needs_replan_since: "2026-12-19"
---

# envoy-gateway: chart 1.10.0 -> 1.10.1 (+ re-vendored CRDs, one commit)

## 1. Summary & why held

### 1.1 What changes (one commit, two or three files edited)

1. `app/helmrelease.yaml`: `version: 1.10.0` -> `1.10.1`. The chart diff 1.10.0 -> 1.10.1 (both pulled and
   diffed 2026-12-14) is exactly: `appVersion`/`version`, the controller image `gateway:v1.10.0 -> v1.10.1`,
   the (unused here) ratelimit image `5ae0682e -> a7a61514`, and the bundled EG CRD line below. No template
   changes beyond the ratelimit default tag.
2. `crds/` re-vendored with `revendor.sh 1.10.1` (SOP step 4).
3. Optional: `docs/applications.md` stale chart version (F-dd4736a3).

The Envoy data-plane image is PINNED in `app/gatewayclass.yaml` (`distroless-v1.40.2@sha256:09ca6f21…`) and is
NOT changed by this plan.

### 1.2 Why held, and what actually rolls

Held by the `*gateway-helm*` / Envoy-Gateway catch-all rule in `runbooks/auto-update-policy.yaml`: EG bumps are
reviewed-only because EG is the only data plane and v1.7.0 once shipped an ext-auth regression. That reason
still holds for a patch, because a patch still rolls everything that carries traffic:

- `deploy/envoy-gateway` (controller, 3 pods) -> `gateway:v1.10.1`.
- `deploy/envoy-internal` and `deploy/envoy-external` (3 pods each). Their `shutdown-manager` sidecar IS the
  EG image (`gateway:v1.10.0`, measured live), so the controller re-renders both Deployments and all 6 proxy
  pods roll. The `envoy` container image does not change.
- `deploy/k8s-gateway` twice, by the SOP's DNS gate (§1.3).

PR #717 touches only `helmrelease.yaml` (1 file, CI green: Flate Render Gate, Flux Local Diff). Merging it
alone would leave the vendored CRDs at 1.10.0; that is why this plan executes one direct commit instead.

### 1.3 The CRD question: does this patch qualify for the header-only exception? NO.

Answered with the actual bytes (scratch git repo seeded with the committed `crds/`, then
`mise exec -- bash revendor.sh 1.10.1` with the repo's pinned helm 4.3.2, 2026-12-14). The script printed:

```
  gateway-api-standard.yaml: content CHANGED -- review before proceeding
  envoy-gateway.yaml: content CHANGED -- review before proceeding
  bundle-version(s) now vendored: bundle-version: v1.6.1
```

Both lines say CHANGED, for two different reasons:

- **`envoy-gateway.yaml`: a real content change, one line.** The `envoyproxies.gateway.envoyproxy.io` CRD
  raises `spec.provider.kubernetes.envoyService.loadBalancerSourceRanges` `maxItems: 64 -> 512`
  (upstream PR envoyproxy/gateway#10715, "api: raise loadBalancerSourceRanges MaxItems to 512"). A parsed-YAML
  comparison of all 8 EG CRDs differs in exactly `envoyproxies` and nothing else. That CRD's
  `metadata.generation` (4 today) will become 5.
- **`gateway-api-standard.yaml`: no content change.** The diff is the `# Source:` header plus 13 added blank
  lines between YAML documents. Cause: `.mise.toml` moved helm 3.22.1 -> 4.3.2 on 2026-12-01 (`443ce4d76`), and
  helm 4's `template` output separates documents differently. Rendering the 1.10.0 chart with helm 4.3.2 gives
  the same 25-line blank-only diff against the committed file, and 1.10.0 and 1.10.1 render byte-identical
  under the same helm. `diff -B` shows 0 content lines, and the 12 parsed documents are equal (`yaml.safe_load_all`
  equality: True). So none of the 10 Gateway API CRD generations can change (server-side apply of an equal
  object is a no-op), and the bundle stays `v1.6.1`.

The SOP's header-only exception requires BOTH files UNCHANGED and says "Any CRD generation change … reverts
to the full restart-twice gate". `envoyproxies` gets a new generation, so **this plan runs the full
k8s-gateway restart-twice gate (§3.6).** The k8s-gateway failure mode is in the `gateway.networking.k8s.io`
group, which is unchanged here, so the gate is expected to pass. It is run because the SOP says so, not because
a failure is likely (see §6.5 repo corrections).

### 1.4 Upstream changes, checked against what we run

Source: `release-notes/v1.10.1.yaml` at tag `v1.10.1` (envoyproxy/gateway, released 2026-12-10) and the GitHub
release. Upstream labels one item a breaking change:

> "The `DynamicResolverProtection` runtime flag is enabled by default. `DynamicResolver` backends can no longer
> route to loopback addresses or cloud instance-metadata (IMDS) endpoints; such requests are rejected with a
> 503 status code."

Each behaviour change, checked live 2026-12-14:

| Upstream change | Applies here? | Evidence |
|---|---|---|
| DynamicResolver address filter (503) and repeated host-rewrite header now 403 | No | 1 Backend in the cluster (`security/wazuh-dashboard-tls`), `type: Endpoints`; premise `no-dynamic-resolver-backend` |
| Concrete hostname now programmed only on the most specific wildcard listener | No | neither Gateway sets a listener `hostname:` (`app/gateways.yaml` header comment + listeners) |
| `PermissiveTelemetryReferenceGrant` (cross-ns telemetry backendRefs) | No | EnvoyProxy `envoy-proxy-config` telemetry = Prometheus metrics only, no backendRefs |
| Global rate-limit service now needs client mTLS | No | both rate-limit BTPs are `type: Local`; no ratelimit Deployment exists |
| SecurityPolicy/EEP with all `weight: 0` backendRefs now rejected | No | 0 of 15 SecurityPolicies carry `weight: 0` |
| `mergeGateways` on a Gateway-level EnvoyProxy now warns | No | 1 EnvoyProxy, no `mergeGateways` |
| loadBalancerSourceRanges maxItems 64 -> 512 | No (relaxation) | our EnvoyProxy does not set the field |
| ExtAuth: endpoint changes of 2nd+ backendRefs now reconciled | Benign fix | all 15 SecurityPolicies are `extAuth` (Authentik outpost) |
| Controller readiness now waits for the xDS server | Benign | the controller roll takes a little longer to go Ready |
| Status updater no longer skips its own previous write | Benign | may refresh `observedGeneration`; §4.3 compares condition sets only |
| Shutdown-manager returns a response when the drain wait exceeds the write timeout | Benign fix | applies to every proxy pod on termination |
| Proxy-to-controller xDS client authentication tightened (`GatewayNamespace` deploy mode: the proxy's service-account token must be pod-bound and match the Gateway's service account) | Yes, this mode is ours (HelmRelease `provider.kubernetes.deploy.type: GatewayNamespace`). Expected to pass: both proxies mount a kubelet-projected (pod-bound) `sa-token`, SA = Gateway name (`envoy-internal`/`envoy-external`), namespace `network` = the controller's (measured 2026-12-14) | gate = §4.2 third query `count(envoy_listener_manager_lds_update_success > 0)` = 6. A proxy that fails it never gets listeners: the bootstrap sets LDS/CDS `initial_fetch_timeout: 0s` and its only static listener is stats `:19001`, so the `:19003/ready` listener also arrives over xDS. It never goes Ready, and the roll (`maxSurge 25%`/`maxUnavailable 25%` of 3 = surge 1 / unavailable 0) stalls with the old pods serving. Known-bad shapes measured: one Gateway excluded reads `['3']`, no listeners reads `FAIL_EMPTY` |

The release also carries a "security updates" section, tracked as F-54934a55 (unassessed); `security_ref` is
set to it if security-agent rates it applicable. Whether any item applies to this cluster is NOT assessed in
this committed file (`docs/sops/vulnerability-disclosure.md`). Until then `security_ref: null`.

### 1.5 Rollback class: established

- The Gateway API bundle stays `v1.6.1` (§1.3), so the `safe-upgrades.gateway.networking.k8s.io` VAP floor does
  not move and cannot deny a revert.
- Reverting `envoyproxies` to `maxItems: 64` tightens validation of a field no live object sets (1 EnvoyProxy,
  field absent), so existing objects stay valid.
- Measured 2026-12-14, server dry-run (writes nothing): the committed 1.10.0 files
  (`applied=20/20 denied=0`), the 1.10.1 re-vendor (`applied=20/20 denied=0`), and the v1.5.1 control
  (`denied=10`). The gate discriminates, so it can fail.
- The controller and sidecar images `gateway:v1.10.0` are tag-published and cached on all 3 nodes.

One commit, one revert. §2.7 re-proves admissibility before the change and §4.6 after it.

## 2. Pre-checks (executor; may use gh/curl/loops)

Run in ONE zsh session from the repo root (`cd /Users/mu/code/cberg-home-nextgen`).

2.1 **Premises**: `.venv/bin/python3 runbooks/plan-premises.py envoy-gateway-1.10.1 --require-premises` -> PASS, no `REFUSED`.

2.2 **Upstream unchanged since planning** (stop if any differs):
```bash
gh release view v1.10.1 -R envoyproxy/gateway --json tagName,isPrerelease -q '.tagName+" "+(.isPrerelease|tostring)'   # v1.10.1 false
gh release list -R envoyproxy/gateway --limit 5     # if a newer v1.10.x exists, retarget (README "When the held target MOVES")
gh pr view 717 --json state,files -q '.state+" "+([.files[].path]|join(","))'   # OPEN kubernetes/apps/network/envoy-gateway/app/helmrelease.yaml
```

2.3 **Baseline, in writing** (the §4 comparisons read these files):
```bash
B=/tmp/eg1101-baseline; mkdir -p $B
kubectl get pods -n network -l app.kubernetes.io/name=k8s-gateway -o custom-columns='N:.metadata.name,START:.status.startTime,RC:.status.containerStatuses[0].restartCount' --no-headers > $B/k8sgw.txt; cat $B/k8sgw.txt   # 3 rows
kubectl get httproute -A -o json | python3 -c "
import json,sys
it=json.load(sys.stdin)['items']
bad=[r['metadata']['namespace']+'/'+r['metadata']['name'] for r in it if not r.get('status',{}).get('parents') or any(c['type'] in ('Accepted','ResolvedRefs') and c['status']!='True' for p in r['status']['parents'] for c in p['conditions'])]
print(len(it), len(bad), bad)" | tee $B/routes.txt      # measured 2026-12-14: 107 0 []
kubectl get securitypolicy,clienttrafficpolicy,backendtrafficpolicy,envoyextensionpolicy -A -o json | python3 -c "
import json,sys
for i in json.load(sys.stdin)['items']:
  a=(i.get('status',{}).get('ancestors') or [{}])
  print(i['kind'], i['metadata']['namespace']+'/'+i['metadata']['name'], sorted({c['type']+'='+c['status'] for x in a for c in x.get('conditions',[])}))" | sort | tee $B/policies.txt
# measured 2026-12-14: 15 SecurityPolicy [Accepted=True], 2 CTP [Accepted=True], 5 BTP [Accepted=True, Merged=True], 1 EEP [Accepted=True]
kubectl get crd -o json | python3 -c "
import sys,json
for x in sorted(json.load(sys.stdin)['items'], key=lambda x:x['metadata']['name']):
  if x['spec']['group'] in ('gateway.networking.k8s.io','gateway.envoyproxy.io'):
    print(x['metadata']['name'], x['metadata'].get('annotations',{}).get('gateway.networking.k8s.io/bundle-version','-'), x['metadata']['generation'])" > $B/crds.txt
wc -l < $B/crds.txt      # 18
grep '^envoyproxies' $B/crds.txt   # envoyproxies.gateway.envoyproxy.io - 4   (measured 2026-12-14)
```

2.4 **Sample hosts** (derived at run time; no hostnames in this public file):
```bash
HI=$(kubectl get httproute -n monitoring prometheus -o jsonpath='{.spec.hostnames[0]}')   # internal, forward-auth protected
HE=$(kubectl get httproute -n ai open-webui -o jsonpath='{.spec.hostnames[0]}')           # external
test -n "$HI" && test -n "$HE" && echo HOSTS_OK
dig +short @192.168.55.101 "$HI"   # 192.168.55.103
dig +short @192.168.55.101 "$HE"   # 192.168.55.104
curl -sk -m 10 -o /dev/null -w '%{http_code} %{redirect_url}\n' --resolve "$HI:443:192.168.55.103" "https://$HI/" | grep -c '^302 .*/application/o/authorize/'   # 1 (measured 2026-12-14)
curl -sk -m 10 -o /dev/null -w '%{http_code}\n' --resolve "$HE:443:192.168.55.104" "https://$HE/"   # 200 (measured 2026-12-14)
```

2.5 **Prometheus instrument up** (shared infra; nothing in `kube-prometheus-stack` may be mid-change):
```bash
P=$((20000 + RANDOM % 10000))   # random local port (house convention; avoids a concurrent session's port-forward)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 3
# EXECUTOR RULE: an EMPTY (or errored / port-forward-down) answer is a FAIL, never a pass. Only the ALERTS query may be EMPTY.
q(){ curl -sf http://localhost:$P/api/v1/query --data-urlencode "query=$1" | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"]
if not r: print("FAIL_EMPTY"); sys.exit(1)
print([x["value"][1] for x in r])' || echo "FAIL_NO_DATA: $1"; }
q 'count(envoy_server_live == 1)'                                                                    # ['6']   (measured 2026-12-14)
q 'sum(envoy_listener_manager_lds_update_rejected) + sum(envoy_cluster_manager_cds_update_rejected)'  # ['0']
q 'count(envoy_listener_manager_lds_update_success > 0)'                                             # ['6']
q 'count(probe_success{probe_class="dns"} == 1)'                                                     # ['2']
curl -s http://localhost:$P/api/v1/query --data-urlencode 'query=ALERTS{alertstate="firing",alertname=~"EnvoyGateway.*|InternalDns.*|BlackboxProbesAbsent"}' | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["data"]["result"]))'   # 0
kill $PF 2>/dev/null
```

2.6 **Flux clean, no node event in flight**:
```bash
flux get kustomizations -n network | grep -E 'envoy-gateway'          # envoy-gateway + envoy-gateway-crds both Ready True
kubectl get nodes --no-headers | awk '{print $2}' | sort | uniq -c       # 3 Ready, none SchedulingDisabled
kubectl get pdb -n network envoy-gateway envoy-internal envoy-external k8s-gateway   # each ALLOWED DISRUPTIONS 1
```

2.7 **Rollback admissibility proof, BEFORE the change** (server dry-run, writes nothing). The committed 1.10.0
files ARE the rollback target:
```bash
D=kubernetes/apps/network/envoy-gateway/crds; S=$(mktemp -d)
n=$(( $(grep -c '^kind: ' $D/gateway-api-standard.yaml) + $(grep -c '^kind: ' $D/envoy-gateway.yaml) ))   # 20 (12 + 8)
kubectl apply --server-side --dry-run=server --force-conflicts --field-manager=eg1101-dryrun -f $D/gateway-api-standard.yaml -f $D/envoy-gateway.yaml > $S/good.out 2>&1
echo "applied=$(grep -c 'serverside-applied (server dry run)' $S/good.out)/$n denied=$(grep -ciE 'denied|forbidden|error' $S/good.out)"
# PASS = applied=20/20 AND denied=0.
sed 's/bundle-version: v1.6.1/bundle-version: v1.5.1/' $D/gateway-api-standard.yaml > $S/gw-bad.yaml
kubectl apply --server-side --dry-run=server --force-conflicts --field-manager=eg1101-dryrun -f $S/gw-bad.yaml > $S/bad.out 2>&1
echo "control denied=$(grep -ciE 'denied|forbidden|error' $S/bad.out)"    # must be >= 1; 0 = the gate cannot fail -> STOP
```
Measured 2026-12-14: `applied=20/20 denied=0`, control `denied=10`. Any other result = STOP; the rollback class
is wrong.

2.8 **Backups**: none required. No PVC, database or stateful object is touched; the state is git (§5).

## 3. Steps (GitOps)

3.1 **Chart bump.** Dry-tested on a scratch copy with BSD sed 2026-12-14; diff = `23c23 <       version: 1.10.0 --- >       version: 1.10.1`.
```bash
sed -i '' 's/^      version: 1\.10\.0$/      version: 1.10.1/' kubernetes/apps/network/envoy-gateway/app/helmrelease.yaml
grep -c '^      version: 1.10.1$' kubernetes/apps/network/envoy-gateway/app/helmrelease.yaml   # 1
```

3.2 **Re-vendor CRDs with the script** (never by hand):
```bash
mise exec -- bash kubernetes/apps/network/envoy-gateway/crds/revendor.sh 1.10.1
```
EXPECTED output (reproduced in a scratch git repo 2026-12-14). Both files say CHANGED (§1.3), and that is expected:
```
  gateway-api-standard.yaml: content CHANGED -- review before proceeding
  envoy-gateway.yaml: content CHANGED -- review before proceeding
  bundle-version(s) now vendored: bundle-version: v1.6.1
```
The script's verdict cannot separate a helm-4 blank-line artifact from a real change, so decide with these
three checks. Each must print exactly the value shown. Anything else = STOP:
`git checkout -- kubernetes/apps/network/envoy-gateway/`, do not commit, re-plan.
```bash
D=kubernetes/apps/network/envoy-gateway/crds
# (a) Gateway API file: zero non-blank content lines differ (header excluded)
diff -B <(git show HEAD:$D/gateway-api-standard.yaml | tail -n +4) <(tail -n +4 $D/gateway-api-standard.yaml) | grep -c '^[<>]'   # 0
# (b) EG file: exactly the one maxItems line, - and +
diff -B <(git show HEAD:$D/envoy-gateway.yaml | tail -n +4) <(tail -n +4 $D/envoy-gateway.yaml) | grep '^[<>]'
#   < maxItems: 64        (indented)
#   > maxItems: 512
# (c) parsed equality: Gateway API docs equal; EG docs differ in envoyproxies ONLY
.venv/bin/python3 -I - <<'PY'
import subprocess, yaml
D = "kubernetes/apps/network/envoy-gateway/crds"
for f in ("gateway-api-standard.yaml", "envoy-gateway.yaml"):
    old = [d for d in yaml.safe_load_all(subprocess.check_output(["git", "show", f"HEAD:{D}/{f}"])) if d]
    new = [d for d in yaml.safe_load_all(open(f"{D}/{f}")) if d]
    print(f, len(old), len(new), [a["metadata"]["name"] for a, b in zip(old, new) if a != b])
PY
# gateway-api-standard.yaml 12 12 []
# envoy-gateway.yaml 8 8 ['envoyproxies.gateway.envoyproxy.io']
```
Measured on the scratch re-vendor 2026-12-14: (a) `0`; (b) the two `maxItems` lines; (c) exactly the two lines
above. (a) can fail: the same command against the 1.10.0 -> 1.10.1 `envoy-gateway.yaml` prints `2`.

3.3 **Optional doc line** (closes F-dd4736a3). `docs/applications.md` line 235 says "chart `gateway-helm` 1.9.2".
Dry-tested on a scratch copy 2026-12-14 (BSD sed, one-line diff):
```bash
sed -i '' 's/Envoy Gateway (chart `gateway-helm` 1\.9\.2)/Envoy Gateway (chart `gateway-helm` 1.10.1)/' docs/applications.md
grep -c 'Envoy Gateway (chart `gateway-helm` 1.10.1)' docs/applications.md   # 1
```
If the line has changed since planning, skip this step and leave the finding open.

3.4 **Validate + commit** (shared worktree rules, CLAUDE.md):
```bash
kubeconform -summary -ignore-missing-schemas kubernetes/apps/network/envoy-gateway/
git status --short kubernetes/apps/network/envoy-gateway/   # exactly: M app/helmrelease.yaml, M crds/envoy-gateway.yaml, M crds/gateway-api-standard.yaml
PRE=$(git rev-parse HEAD); echo $PRE > /tmp/eg1101-baseline/pre-sha.txt
cat > /tmp/eg1101-msg.txt <<EOF
fix(envoy-gateway): chart 1.10.0 -> 1.10.1 + re-vendor CRDs

Patch. Controller + shutdown-manager sidecar v1.10.0 -> v1.10.1 (all 6 proxy pods roll;
Envoy data-plane pin unchanged at distroless-v1.40.2). CRDs: envoyproxies maxItems 64 -> 512
(only content change); gateway-api-standard.yaml is header + helm-4 blank lines, bundle v1.6.1.
Supersedes Renovate PR #717 (chart line only).
Plan: runbooks/maintenance/plans/envoy-gateway-1.10.1.md
Pre-change-HEAD: $PRE
EOF
# Append the attribution trailers OUTSIDE the heredoc: a blank line, then the Co-Authored-By (and any other)
# lines EXACTLY as the attribution reminder given to the executing session states them at execution time.
# Do not copy a model name from this plan. Then confirm the message is complete before committing:
#   printf '\n%s\n' '<trailer line 1>' '<trailer line 2>' >> /tmp/eg1101-msg.txt
grep -c '^Co-Authored-By: ' /tmp/eg1101-msg.txt   # >= 1; 0 = trailers not pasted -> STOP, do not commit
grep -ci '<trailer' /tmp/eg1101-msg.txt           # 0; >= 1 = the placeholder was pasted verbatim -> fix the file first
git commit --only kubernetes/apps/network/envoy-gateway/app/helmrelease.yaml \
  kubernetes/apps/network/envoy-gateway/crds/gateway-api-standard.yaml \
  kubernetes/apps/network/envoy-gateway/crds/envoy-gateway.yaml \
  -F /tmp/eg1101-msg.txt          # add docs/applications.md to this list if §3.3 was applied
git log -1 --format=%s     # must be the subject above (EDITMSG race, authoring rule 10); amend before push if not
git show --stat HEAD       # exactly these 3 files (+ docs/applications.md if included)
git rev-parse HEAD > /tmp/eg1101-baseline/sha.txt
git push
gh pr close 717 --comment "Applied directly on main together with the re-vendored CRDs (plan envoy-gateway-1.10.1)."
```

3.5 **Reconcile in SOP order** (the SOP calls for it: Kustomization, then HelmRelease):
```bash
flux reconcile source git flux-system -n flux-system
flux reconcile kustomization envoy-gateway-crds -n network      # wait: true; must report Ready
flux reconcile kustomization envoy-gateway -n network
flux reconcile helmrelease envoy-gateway -n network
kubectl rollout status deploy/envoy-gateway -n network --timeout=300s
kubectl rollout status deploy/envoy-internal -n network --timeout=600s
kubectl rollout status deploy/envoy-external -n network --timeout=600s
```
`rollout status` can green-light the OLD generation. §4.1 checks the live images, not this output. If the proxies
have not rolled ~3 min after the controller is Ready, read
`kubectl get deploy envoy-internal -n network -o jsonpath='{.spec.template.spec.containers[?(@.name=="shutdown-manager")].image}'`.

3.6 **DNS gate: k8s-gateway restart, TWICE** (`docs/sops/envoy-gateway-upgrade.md`; the header-only exception
does not apply, §1.3). First confirm what moved:
```bash
B=/tmp/eg1101-baseline
kubectl get crd -o json | python3 -c "
import sys,json
for x in sorted(json.load(sys.stdin)['items'], key=lambda x:x['metadata']['name']):
  if x['spec']['group'] in ('gateway.networking.k8s.io','gateway.envoyproxy.io'):
    print(x['metadata']['name'], x['metadata'].get('annotations',{}).get('gateway.networking.k8s.io/bundle-version','-'), x['metadata']['generation'])" > $B/crds.after.txt
diff $B/crds.txt $B/crds.after.txt
# EXPECTED exactly one changed row:  < envoyproxies.gateway.envoyproxy.io - 4   > envoyproxies.gateway.envoyproxy.io - 5
# Any gateway.networking.k8s.io row changing (generation or bundle-version) contradicts §1.3 -> STOP, §5.
# No diff at all = the CRD Kustomization did not apply the new file -> STOP, check `flux get ks envoy-gateway-crds -n network`.
```
Then the gate:
```bash
# $HI / $HE from §2.4. Read the whole life of the fresh pods (--since), AND require a positive marker: k8s-gateway logs
# one line per query, so a `--tail` grep misses the startup sync lines (measured on the 1.10.0 plan, 2026-11-15).
for i in 1 2; do
  kubectl rollout restart deploy/k8s-gateway -n network
  kubectl rollout status deploy/k8s-gateway -n network --timeout=180s
  sleep 20
  N=$(kubectl get pods -n network -l app.kubernetes.io/name=k8s-gateway --field-selector=status.phase=Running -o name | wc -l | tr -d ' '); echo "pods=$N"   # 3 (re-read after 10 s if > 3: a terminating pod still reports Running)
  for k in 1 2 3 4 5 6; do dig +short @192.168.55.101 "$HI" >/dev/null; done
  L=$(for p in $(kubectl get pods -n network -l app.kubernetes.io/name=k8s-gateway -o name); do kubectl logs -n network $p --since=10m; done)
  echo "errs=$(echo "$L" | grep -ciE 'could not sync|failed to list|servfail')"        # 0
  echo "marker=$(echo "$L" | grep -F "$HI" | grep -c ' NOERROR ')"                    # >= 1
  dig +short @192.168.55.101 "$HI"; dig +short @192.168.55.101 "$HE"                  # exactly 192.168.55.103 then 192.168.55.104
done
```
PASS per round = `pods=3` AND `errs=0` AND `marker>=1` AND both exact VIPs. `marker=0` means the stream was unread
or the digs never reached a pod. `errs=0` next to it proves nothing, so treat it as FAIL and re-read. The failure text
(`plugin/k8s_gateway: Could not sync required resources` + SERVFAIL) is the one recorded in the 2026-08-15 outage
(`docs/sops/k8s-gateway-dns.md`). The 1.10.0 plan replayed it: `errs=2 marker=0`. Any non-zero `errs`, or an
empty/SERVFAIL dig, means go to §5 immediately.

## 4. Verification

4.1 **Live versions: check the contents, not the rollout status.**
```bash
kubectl get pods -n network -l app.kubernetes.io/name=gateway-helm -o jsonpath='{range .items[*]}{.status.containerStatuses[0].image}{"\n"}{end}' | sort | uniq -c
#   3 docker.io/envoyproxy/gateway:v1.10.1
for d in envoy-internal envoy-external; do
  kubectl get pods -n network -l "gateway.envoyproxy.io/owning-gateway-name=$d" -o json | python3 -c "
import sys,json
for p in json.load(sys.stdin)['items']:
  print(p['metadata']['name'], p['status'].get('phase'), sorted((c['name'], c['image'].split('/')[-1][:40], c['ready']) for c in p['status'].get('containerStatuses',[])))"
done
```
PASS: 3 controller pods on `v1.10.1`. 3+3 proxy pods, each with `shutdown-manager` = `gateway:v1.10.1` and
`envoy` = `envoy:distroless-v1.40.2@…` (unchanged), all ready. FAIL shapes: any `gateway:v1.10.0` (an old
ReplicaSet is still serving), fewer than 3 rows per gateway, or an `envoy` image other than the 1.40.2 pin.

4.2 **xDS accepted by the rolled data plane.** The documented failure is a SILENT rejection with pods Ready:
```bash
P=$((20000 + RANDOM % 10000))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 3
# re-define q() from §2.5 first (it reads $P); wait >= 2 scrape intervals after the last proxy pod went Ready
q 'count(envoy_server_live == 1)'                                                                    # ['6']
q 'sum(envoy_listener_manager_lds_update_rejected) + sum(envoy_cluster_manager_cds_update_rejected)'  # ['0']
q 'count(envoy_listener_manager_lds_update_success > 0)'                                             # ['6']
kill $PF 2>/dev/null
```
CONTENTS ASSERTION: the rolled data plane runs the new controller code with the unchanged Envoy pin and accepted config. Measured by §4.1 (3 controller pods `gateway:v1.10.1`; 3+3 proxy pods with `shutdown-manager` `gateway:v1.10.1` and `envoy` `distroless-v1.40.2@sha256:09ca6f21...`) and §4.2 (6 proxies with LDS success > 0, 0 rejected). Compared to the §2.5 baseline 6/0/6 and the §2.3 `crds.txt` (only the envoyproxies generation moves, 4 -> 5).
CONTROL: metric envoy_server_live — `count(envoy_server_live == 1)` must equal 6; FAIL_EMPTY is a FAIL
CONTROL: metric envoy_listener_manager_lds_update_success — `count(... > 0)` must equal 6 (catches a proxy rejected by the stricter 1.10.1 xDS client auth)
CONTROL: metric envoy_listener_manager_lds_update_rejected — summed with the cds counter, must be 0
CONTROL: metric envoy_cluster_manager_cds_update_rejected — summed with the lds counter, must be 0
CONTROL: metric probe_success — `count(probe_success{probe_class="dns"} == 1)` must equal 2 (floor only; the exact-VIP dig is the gate)
CONTROL: alertname EnvoyGatewayPodNotReady — not firing after the 10-min soak
CONTROL: alertname EnvoyGatewayPodCrashLooping — not firing
CONTROL: alertname EnvoyGateway5xxSustained — not firing
CONTROL: alertname EnvoyGatewayMetricsAbsent — not firing
CONTROL: alertname InternalDnsResolutionFailing — not firing
CONTROL: alertname InternalDnsResolverDown — not firing
CONTROL: alertname BlackboxProbesAbsent — not firing

`count(envoy_server_live == 1)` = 6 guards against the rejection sum reading 0 only because the series vanished
(`FAIL_EMPTY` = FAIL). A proxy that never received a listener is not counted, so the third query reads < 6; that includes a proxy
rejected by 1.10.1's stricter xDS client authentication (§1.4 last row). Measured pre-change 2026-12-14: 6 / 0 / 6.
Known-bad inputs measured the same day: the third query with `{pod!~"envoy-internal-.*"}` reads `['3']`, with
`> 1e15` (no proxy qualifies) prints `FAIL_EMPTY`, and with the port-forward down prints `FAIL_NO_DATA`.

4.3 **Gateway API objects not regressed** (compare against the §2.3 files):
```bash
kubectl get gateway -n network -o jsonpath='{range .items[*]}{.metadata.name}={.status.conditions[?(@.type=="Programmed")].status} {end}'; echo   # both True
# re-run the §2.3 routes and policies one-liners into $B/routes.after.txt / $B/policies.after.txt
diff $B/routes.txt $B/routes.after.txt && echo ROUTES_SAME        # 107 0 []
diff $B/policies.txt $B/policies.after.txt && echo POLICIES_SAME
```
A new condition type in `policies.after` (for example a `Warning`) prints a diff. Read it: it is not a failure
by itself, but `Accepted=False` on any row IS a failure. The routes one-liner fails on any route with
`Accepted`/`ResolvedRefs` != True, so a regression prints a non-empty `bad` list.

4.4 **Forward-auth still enforced (Authentik).** The ext-auth regression in EG 1.7.0 is why this chart is held:
```bash
curl -sk -m 10 -o /dev/null -w '%{http_code} %{redirect_url}\n' --resolve "$HI:443:192.168.55.103" "https://$HI/" | grep -c '^302 .*/application/o/authorize/'   # 1
```
FAIL shapes: `200` (auth bypassed), `403`/`500` (the ext-auth backend is broken), or a 302 to anywhere else, which
prints `0`. Then complete one real login on that host in Chrome (operator present) and confirm the app page loads.

4.5 **Public edge + DNS end-to-end**:
```bash
curl -sk -m 10 -o /dev/null -w '%{http_code}\n' --resolve "$HE:443:192.168.55.104" "https://$HE/"   # 200
dig +short @192.168.55.101 "$HI"; dig +short @192.168.55.101 "$HE"                                 # exactly .103 / .104
```
Then open one envoy-external host from outside the LAN (a phone on mobile data). The blackbox DNS probes accept
any `192.168.x.x` answer, so the exact-VIP dig is the check and the probe is only the floor:
- `count(probe_success{probe_class="dns"} == 1)` = 2;
- not firing: `InternalDnsResolutionFailing`, `InternalDnsResolverDown`, `EnvoyGatewayPodNotReady`,
  `EnvoyGatewayPodCrashLooping`, `EnvoyGateway5xxSustained`, `EnvoyGatewayMetricsAbsent`, `BlackboxProbesAbsent`
  (all defined in `kubernetes/apps/monitoring/kube-prometheus-stack/app/{envoy-gateway,gateway-availability,blackbox-exporter}-alerts.yaml`).
  `EnvoyGatewayPodRestarted` may fire briefly because of the roll itself; it is informational.

4.6 **Rollback still admissible AFTER the change.** Same gate as §2.7, now against the PRE-change files:
```bash
PRE=$(cat /tmp/eg1101-baseline/pre-sha.txt)     # fallback: the change commit's `Pre-change-HEAD:` footer
S=$(mktemp -d); for f in gateway-api-standard envoy-gateway; do git show "$PRE:kubernetes/apps/network/envoy-gateway/crds/$f.yaml" > $S/$f.yaml; done
kubectl apply --server-side --dry-run=server --force-conflicts --field-manager=eg1101-dryrun -f $S/gateway-api-standard.yaml -f $S/envoy-gateway.yaml > $S/good.out 2>&1
echo "applied=$(grep -c 'serverside-applied (server dry run)' $S/good.out)/20 denied=$(grep -ciE 'denied|forbidden|error' $S/good.out)"   # 20/20 denied=0
sed 's/bundle-version: v1.6.1/bundle-version: v1.5.1/' $S/gateway-api-standard.yaml > $S/gw-bad.yaml
kubectl apply --server-side --dry-run=server --force-conflicts --field-manager=eg1101-dryrun -f $S/gw-bad.yaml > $S/bad.out 2>&1
echo "control denied=$(grep -ciE 'denied|forbidden|error' $S/bad.out)"     # >= 1
```

4.7 **Soak 10 min**, then re-run 4.2 and 4.5. Close-out: set `status: executed`, delete this file in the retire
commit (README), and close F-dd4736a3 with the commit SHA if §3.3 was applied
(`runbooks/policy-cli.py finding close F-dd4736a3 …`).

## 5. Rollback

Trigger: any FAIL in §3.2 after the commit, §3.6, or §4.1-4.5, or any user-visible loss of routing or auth.

```bash
git log -3 --oneline                   # READ IT: a concurrent session may have committed after ours
SHA=$(git log -n1 --format=%H --grep='^fix(envoy-gateway): chart 1.10.0 -> 1.10.1')
test "$SHA" = "$(cat /tmp/eg1101-baseline/sha.txt)" || echo "MISMATCH: /tmp vs git log -- trust git log + the Pre-change-HEAD footer"
git log --oneline "$SHA"..HEAD -- kubernetes/apps/network/envoy-gateway/    # must be EMPTY; else revert by hand, not blind
git status --short kubernetes/apps/network/envoy-gateway/                   # must be clean
git revert --no-edit "$SHA"            # reverts chart + CRDs (+ doc line) together
git log -1 --format=%s                 # 'Revert "fix(envoy-gateway): chart 1.10.0 -> 1.10.1 + re-vendor CRDs"'
git push
flux reconcile source git flux-system -n flux-system
flux reconcile kustomization envoy-gateway-crds -n network
flux reconcile kustomization envoy-gateway -n network
flux reconcile helmrelease envoy-gateway -n network
kubectl rollout status deploy/envoy-gateway -n network --timeout=300s
kubectl rollout status deploy/envoy-internal -n network --timeout=600s
kubectl rollout status deploy/envoy-external -n network --timeout=600s
```
If the HelmRelease is stuck because its remediation retries are exhausted, run
`flux suspend hr envoy-gateway -n network && flux resume hr envoy-gateway -n network` once the revert is in git.
If the revert's CRD apply is denied by the VAP (§2.7/§4.6 say it will not be), follow the SOP path: remove the VAP
and its binding from `crds/gateway-api-standard.yaml` in a follow-up commit, reconcile, then re-apply the older
CRDs.

Confirm the cluster is back:
- `kubectl get deploy envoy-gateway -n network -o jsonpath='{.spec.template.spec.containers[0].image}'` = `docker.io/envoyproxy/gateway:v1.10.0`;
- the §4.1 loop shows `shutdown-manager` `gateway:v1.10.0` on 3+3 pods;
- `grep -h '^# Source: oci' kubernetes/apps/network/envoy-gateway/crds/*.yaml | sort -u` = `# Source: oci://docker.io/envoyproxy/gateway-crds-helm:1.10.0`;
- the `envoyproxies` CRD generation moved again (5 -> 6), so re-run §3.6 (DNS gate, twice) and §4.2-4.5.
- Reopen PR #717 if it should stay as the tracking item, or let Renovate recreate it.

No data is at risk. The cost of a rollback is a second roll of the controller and proxies.

## 6. Interference notes

6.1 **Exclusive.** Every HTTP(S) request and every in-cluster name lookup crosses the surfaces this plan rolls
(both Gateways, the controller, k8s-gateway twice). Do not co-schedule anything. 70 min fits a sat-attended or
sun-attended slot. It is NOT for nightly: HUMAN-GATED, and §4.4/§4.5 need an operator for the Chrome login and
the off-LAN check. The attended slots already taken: sat 12-19 (`helm-drift-detection`), sun 12-20
(`flux-oci-chart-sources`), and sun 12-27 (`longhorn-priority-class-critical`). All three are in
`conflicts_with`.

6.2 **PDB arithmetic.** envoy-gateway, envoy-internal, envoy-external and k8s-gateway each have
`minAvailable: 2` of 3, which allows one voluntary disruption each. The proxy Deployments roll `maxSurge 25%`
(= 1) / `maxUnavailable 25%` (= 0 at 3 replicas). A node drain in the same window would compete for that single
disruption, hence the talos plans are in `conflicts_with`.

6.3 **Prometheus is the instrument** (§2.5, §4.2, §4.5). `kube-prometheus-stack-94.7.1` (draft, exclusive) is
in `conflicts_with`. Never run them the same night, and never in a window where either one has run unverified.

6.4 **Bookkeeping owed (one-file rule: not done here):**
- Reciprocal `conflicts_with: envoy-gateway-1.10.1` on the plans listed above. `cilium-1.20.5`, `coredns-1.50.5`,
  `mealie-3.32.0` and `talos-linux-1.14.6` already reference an `envoy-gateway-1.10.x` id. Check that it is not the
  executed `-1.10.0` (a dead ref for plan-refine to repoint).
- `envoy-proxy-config-distroless-v1.40.2` / `-v1.40.0` are still `blocked`, but their unblock was delivered by the
  executed envoy-gateway-1.10.0 (live pin = distroless-v1.40.2). Set them `superseded`.
- `envoy-gateway-1.10.0.md` is `status: executed` and is still on disk. README says to delete it.

6.5 **Repo corrections (for the operator / SOP owner, not acted on here):**
- **`crds/revendor.sh` content check now false-positives under helm 4.** Since `.mise.toml` moved to helm 4.3.2
  (`443ce4d76`, 2026-12-01), `helm template` emits extra blank lines between documents. The script's
  `diff -q … | tail -n +4` therefore reports `gateway-api-standard.yaml: content CHANGED` even for a
  byte-identical chart (reproduced with 1.10.0). The next planner will either STOP on a no-op or learn to ignore
  the line. Both are bad. Fix: `diff -B -q`, or a parsed-YAML equality check like §3.2(c). Committing the
  blank lines once (this plan) makes the NEXT re-vendor clean again, as long as helm stays at 4.x.
- `docs/sops/envoy-gateway-upgrade.md`, header-only exception: it keys on BOTH files and on "any CRD generation
  change". k8s_gateway informs only on `gateway.networking.k8s.io`, so an `envoy-gateway.yaml`-only change (this
  patch) cannot trigger the k8s-gateway failure mode. The exception could key on the Gateway API CRD
  fingerprint alone. The 1.10.0 plan raised the same point. This plan still runs the full gate as written.
- `docs/applications.md:235` route count says 93. It is 107 live (2026-12-14).
