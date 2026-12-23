---
plan_id: cilium-1.20.6
component: cilium
pr: 760                               # Renovate, opened 2026-12-18T02:41Z, OPEN on 2026-12-23: exactly the two version
                                      # lines (HelmRelease + bootstrap helmfile), Flate Render Gate + both diffs green.
                                      # §3.2 edits directly (docs in the same commit); #760 then has nothing left to do.
kind: chart
current: "1.20.5"                     # LIVE, re-verified 2026-12-23: HR Ready, chart 1.20.5, helm revision 27 'deployed'
                                      # (Renovate #552, 6af9d21f7, 2026-12-01 08:39Z); ds + operator on the v1.20.5
                                      # digests (aa72499f / c6e7de66); count by (version)(cilium_version) = {1.20.5: 3}.
target: "1.20.6"                      # Still the newest stable release on 2026-12-23 (GitHub "Latest", 2026-12-17T11:14Z);
                                      # newer than it are only 1.21.0 pre-releases.
update_type: patch                    # sixth patch on the 1.20 line.
risk: medium                          # Measured delta is the smallest yet (§1.3: two image digests, nothing else
                                      # rendered; no Lease rename, no new toleration). Probability low;
                                      # CONSEQUENCE total (the CNI). Consequence is handled by exclusive +
                                      # human-gated + an attended slot, not by inflating this.
est_duration_min: 95                  # 85 for the gated one-node-at-a-time roll (cilium-1.20.4 ran inside that on
                                      # 2026-10-25) + 10 for the stall gate and the CI un-pause (§3.7). The CI pause itself
                                      # (§3.0) is >= 24 h BEFORE the window. Fits sat-attended (160 usable since
                                      # 2026-12-14) and sun-attended (220).
needs_reboot: false                   # HONEST: DaemonSet + operator Deployment roll only. No drain, no Talos change,
                                      # zero files under kubernetes/bootstrap/talos/ (that dir does not pin cilium:
                                      # `grep -rln cilium kubernetes/bootstrap` = only apps/helmfile.yaml).
touches:
  namespaces:
    - kube-system                     # helmrelease/cilium, ds/cilium, deploy/cilium-operator, l2announce leases
    - "ALL (cluster-wide)"            # every pod rides this datapath; agent restart is per node
    - ci-runner                       # CNPs ci-runner-lockdown, the-ninth-banner-runners-egress (L7 DNS + toFQDNs); §4.9 canaries
    - arc-system                      # CNP arc-system-lockdown
    - arc-build                       # CNPs arc-build-egress, absenty-build-egress, rainbow-rescue-build-egress
    - default                         # §4.8 CNI-ADD canaries (created + deleted)
    - monitoring                      # CNP edot-collector-ingress (L3/L4 ingress) + LB VIPs .18/.19
  resources:
    - helmrelease/cilium              # kube-system — the only LIVE pin
    - daemonset/cilium                # 3 nodes; rolled ONE node at a time via temporary updateStrategy OnDelete (§3.4)
    - deployment/cilium-operator      # 1 replica; brief operator gap
    - configmap/cilium-config         # renders IDENTICAL at 1.20.6 (helm template diff, §1.3)
    - kubernetes/apps/kube-system/cilium/app/helmrelease.yaml      # version pin + temporary upgrade.disableWait
    - kubernetes/apps/kube-system/cilium/app/helm-values.yaml      # temporary updateStrategy OnDelete
    - kubernetes/bootstrap/apps/helmfile.yaml                      # bootstrap/DR-only pin (1.20.5), inert at runtime
    - "autoscalingrunnerset/* (5 ARC pools, ci-runner + arc-build): min/maxRunners 0 from §3.0 until §3.7"
    - "resourcequota/ci-runner-quota: pods 33 -> 0 from §3.0 until §3.7"
    - docs/infrastructure.md                                       # 4 Cilium version rows, still say 1.20.4 (F-bbedd327)
    - "15 LoadBalancer Services (VLAN 55 VIPs) announced via CiliumL2AnnouncementPolicy l2-policy"
    - "15 cilium-l2announce-<ns>.<svc> Leases in kube-system (format unchanged by 1.20.6)"
    - "7 CiliumNetworkPolicies (6 egress L7 DNS + toFQDNs; 1 L3/L4 ingress: monitoring/edot-collector-ingress)"
    - "9 k8s NetworkPolicies enforced by the agent (newest: ai/searxng 2026-12-16, my-software-development/splitfairy-test 2026-12-14)"
  shared:
    - cilium                          # the CNI itself
    - cni                             # pod networking, kube-proxy replacement, policy enforcement
    - cni/cilium
    - gateway/envoy                   # Cilium LB-IPAM + L2 supplies 192.168.55.103 (envoy-internal) and .104 (envoy-external)
    - public-edge                     # envoy-external is the internet-facing gateway
    - coredns                         # in-cluster DNS rides the pod datapath; the FQDN proxy forwards to it
    - dns                             # AdGuard VIP .5 and k8s-gateway VIP .101 are Cilium L2 LB IPs
    - etcd                            # agent restarts on the 3 control-plane nodes; §2o/§3.4b gate on etcd
    - flux                            # all Flux controllers are pod-network: the rollback machinery is in the blast radius
    - monitoring                      # §4.2 reads Prometheus over this datapath
    - ci-runner                       # ARC listeners/runners sit behind toFQDNs policies
    - home-automation-pinned          # HA .24, MA .29, mosquitto .15, iobroker .25, dashcast .32, traccar .31 by L2 VIP
    - "LAN service access (VLAN 55)"
depends_on: []
conflicts_with:                       # Narrowed rule (2026-12-14). `exclusive: true` already keeps every plan out of
                                      # this slot in both directions; these name a specific interaction. Each re-read
                                      # from its frontmatter 2026-12-18; all still open on 2026-12-23.
  - flux-oci-chart-sources            # same object: its Stage 6 re-sources helmrelease/cilium (chartRef/OCI) AND rolls ds/cilium
  - talos-linux-1.14.6                # node roll + etcd restart under the CNI: same failure domain
  - talos-power-tuning-ab             # Talos machine-config on all 3 nodes; §2o/§3.4b etcd gates unjudgeable mid-flight
  - etcd-timeouts-5000-500            # restarts etcd; §3.4b is etcd-gated and §5.3 needs a healthy apiserver
  - flux-reconciler-impersonation     # changes the Flux controllers that are this plan's rollback machinery (§5)
  - longhorn-1.13.0                   # swaps the storage layer; this swaps the CNI layer under every volume attach
  - longhorn-priority-class-critical  # detaches/reattaches every volume; a CNI roll under it makes both unattributable
  - envoy-gateway-1.10.1              # swaps the gateway data plane; §3.4b/§4.5 gate on the .103/.104 VIPs
  - coredns-1.50.10                   # §4.9 FQDN canary resolves through coredns; a mid-flight DNS change fails it for the wrong reason
  - kube-prometheus-stack-94.7.1      # replaces §4.2's instrument (README: same-night KPS bump must be listed)
  - otbr-0.4.0                        # host-netfilter change on k8s-nuc14-03, one of the rolled nodes
  - multus-macvlan-foundation         # its own frontmatter: "do NOT co-schedule with any Cilium/Talos plan"
  - ci-git-object-cache               # same object: it edits helmrelease/the-ninth-banner-runners, which §3.0/§3.7 pause and
                                      # revert; its own test needs CI running
exclusive: true                       # README names a CNI bump as the canonical "nothing else in flight" case
security_ref: F-773cd658              # agent image; operator image is F-25063ca3. This plan moves both digests (the
                                      # remedy). Detail stays in DB.
capability_change: false              # FACT: no value, flag or user-visible behaviour changes. Rendered delta against
                                      # our values is two image digests and nothing else (§1.3). The /var/run/cilium
                                      # mode change (0775 -> 0770) has no non-root consumer here (§1.4).
rollback_class: git-revert            # nothing forward-only: no schema/data migration, CRDs managed by the operator
                                      # and unchanged on a patch, Lease names unchanged. Read §5 first: Flux runs on
                                      # this datapath.
autonomy_override: human-gated        # LOAD-BEARING. Without it capability_change:false + git-revert + medium could
                                      # derive AUTO-NIGHT. The *cilium* deny rule requires an attended slot + operator
                                      # GO, and §4.10 is an operator check no cron can perform.
finding_refs: [F-f0816905, F-773cd658, F-25063ca3, F-bbedd327]
                                      # `policy-cli.py finding list --grep cilium`, 2026-12-23:
                                      #   F-f0816905 version  - chart 1.20.5 -> 1.20.6
                                      #   F-773cd658 / F-25063ca3 security - agent / operator image on v1.20.5
                                      #   F-bbedd327 doc      - bootstrap chart version missing in docs/infrastructure.md (§3.2)
                                      # F-4e146faa (claimed before) resolved 2026-12-18 and is replaced by the two security rows.
                                      # Context, NOT claimed: F-2bc6acc6 / F-27a3f024 (etcd leader churn, §1.7), F-cd8ed75e
                                      # (apiserver stalls drop L2 leases; a separate values change), F-f835aded (SOP gap,
                                      # ipBlock netpol bumps), F-57f11938 (stale 1.20.5 plan, retired).
premises:                             # Every run: checked against plan-premises.py's allowlist; expected values
                                      # MEASURED live 2026-12-18, all re-run 2026-12-23.
  - id: hr-ready
    why: "An unready HelmRelease cannot be cleanly upgraded; §4.1 asserts this field."
    run: kubectl get hr -n kube-system cilium -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: live-chart-is-1.20.5
    why: "`current:` claims 1.20.5. If the cluster already moved, this plan is stale (or executed)."
    run: kubectl get hr -n kube-system cilium -o jsonpath='{.status.history[0].chartVersion}'
    expect_exact: "1.20.5"
  - id: live-agent-image-is-1.20.5
    why: "§3.4b/§4.1 diff the digest, so the OLD digest must be what is live."
    run: kubectl get ds -n kube-system cilium -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "v1.20.5@sha256:aa72499f"
  - id: live-operator-image-is-1.20.5
    why: "Second of the two digests §1.3 says this plan moves."
    run: kubectl get deploy -n kube-system cilium-operator -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "operator-generic:v1.20.5@sha256:c6e7de66"
  - id: agents-3-of-3-ready
    why: "Rolling a CNI already down a node turns a one-node roll into a two-node outage."
    run: kubectl get ds -n kube-system cilium -o jsonpath='{.status.desiredNumberScheduled} {.status.numberReady}'
    expect_exact: "3 3"
  - id: etcd-leader-changes-24h-below-6
    why: "etcd base-rate rule (docs/sops/etcd.md §4.2: >=6 leader changes/24h = already unstable). Prints the BARE worst-member 24h increase and matches a value below 6. FAILS on >=6, on etcd not scraped (jq prints 'null'), and on an API/proxy error (empty stdout). KEPT UNCHANGED after the 2026-12-23 review: the churn is real, hits Cilium itself and has a known, removable cause (§1.7). MEASURED 2026-12-23 03:12Z: 24.0; lowest value in the last 6 days 7.0, so it does not pass by waiting. §3.0 (CI paused >= 24 h) is what makes it pass."
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=max(increase(etcd_server_leader_changes_seen_total%5B24h%5D))' | jq -r '.data.result[0].value[1]'
    expect_matches: "^[0-5](\\.\\d+)?$"
  - id: updatestrategy-is-rollingupdate
    why: "§3.4a flips the DaemonSet to OnDelete; if it already is OnDelete a previous attempt stopped mid-roll."
    run: kubectl get ds -n kube-system cilium -o jsonpath='{.spec.updateStrategy.type}'
    expect_exact: "RollingUpdate"
  - id: hr-wait-not-disabled
    why: "§3.4a adds upgrade.disableWait temporarily; present already = a previous attempt did not finish §3.4c."
    run: kubectl get hr -n kube-system cilium -o jsonpath='dw=[{.spec.upgrade.disableWait}]'
    expect_exact: "dw=[]"
  - id: chart-1.20.6-is-published
    why: "Never bump to a version that is not there. A stale local repo cache fails this CLOSED; fix with `helm repo update cilium`, never by relaxing the premise."
    run: helm show chart cilium/cilium --version 1.20.6 | grep '^version'
    expect_exact: "version: 1.20.6"
  - id: rollback-revision-present
    why: "§5.3 rolls back to the clean 1.20.5 revision recorded in §2q (measured: 27 deployed, RollingUpdate, 0 OnDelete)."
    run: helm history cilium -n kube-system | grep -c 'cilium-1.20.5'
    expect_matches: "^[1-9]"
  - id: lb-services-are-15
    why: "Staleness detector for the LB/VIP blast radius (15 on 2026-12-18; the SET changed since the 1.20.5 plan, the count did not). §3.4b/§4.4 derive expectations from the §2e baseline file; a moved count means re-check the new Service's eTP before running."
    run: kubectl get svc -A --no-headers | grep -c LoadBalancer
    expect_exact: "15"
  - id: l2-leases-new-format-15
    why: "Baseline for §4.4b: one <ns>.<svc> Lease per LB Service (the 1.20.5 rename completed). Must equal lb-services-are-15; a mismatch means a VIP has no announcer before we start."
    run: kubectl get leases -n kube-system -o custom-columns=N:.metadata.name --no-headers | grep -c 'cilium-l2announce-[a-z0-9-]*\.'
    expect_exact: "15"
  - id: l2-leases-total-15
    why: "No pre-1.20.5 (dash-separated) Lease may linger: total cilium-l2announce-* must equal the new-format count."
    run: kubectl get leases -n kube-system -o custom-columns=N:.metadata.name --no-headers | grep -c '^cilium-l2announce-'
    expect_exact: "15"
  - id: all-lb-services-etp-cluster
    why: "During the roll a VIP's announcer may move to any node. That is functional only while EVERY LB Service is externalTrafficPolicy Cluster (KPR + Maglev forward from any node)."
    run: kubectl get svc -A -o custom-columns=T:.spec.type,E:.spec.externalTrafficPolicy --no-headers | grep LoadBalancer | grep -c -v Cluster
    expect_exact: "0"
  - id: lbipam-pool-not-conflicted
    why: "A pool already in conflict re-allocates unpredictably on operator restart; §4.4 would misread it."
    run: kubectl get ciliumloadbalancerippool pool -o jsonpath='{.status.conditions[?(@.type=="cilium.io/PoolConflict")].status}'
    expect_exact: "False"
  - id: cnp-count-is-7
    why: "§1.4's applicability analysis is written against exactly these 7 CNPs: 6 egress L7-DNS/toFQDNs (ci-runner x2, arc-system, arc-build x3) + monitoring/edot-collector-ingress."
    run: kubectl get cnp -A --no-headers | wc -l
    expect_matches: "^ *7$"
  - id: cnps-all-valid
    why: "Baseline for §4.7b: all CNPs VALID=True before, so a post-upgrade False is attributable."
    run: kubectl get cnp -A --no-headers | awk '$4!="True"' | wc -l
    expect_matches: "^ *0$"
  - id: no-cnp-uses-toservices
    why: "Carried from 1.20.5 (toServices+toPorts tightening); still vacuous only while no CNP uses toServices."
    run: kubectl get cnp -A -o json | grep -c toServices
    expect_exact: "0"
  - id: k8s-netpol-count-is-9
    why: "Baseline for §4.7a. 9 on 2026-12-18 (+ai/searxng, +my-software-development/splitfairy-test since the 1.20.5 plan's 7). None uses ipBlock (measured 0)."
    run: kubectl get netpol -A --no-headers | wc -l
    expect_matches: "^ *9$"
  - id: no-cilium-envoyconfig-crd
    why: "1.20.6 carries several embedded-Envoy / CiliumEnvoyConfig fixes; irrelevant only while Cilium's Envoy-config feature is absent."
    run: kubectl get crd -o name | awk '/envoyconfigs.cilium.io/' | wc -l
    expect_matches: "^ *0$"
  - id: cilium-gateway-api-off
    why: "1.20.6 Gateway API fixes are irrelevant only while enable-gateway-api is ABSENT from cilium-config. Wrapper avoids empty output."
    run: kubectl get cm -n kube-system cilium-config -o jsonpath='gw=[{.data.enable-gateway-api}]'
    expect_exact: "gw=[]"
  - id: repo-pin-still-1.20.5
    why: "§3.2's sed anchors on `version: 1.20.5`; if HEAD already says 1.20.6 the plan is executed or stale; if the line is gone, flux-oci-chart-sources Stage 6 re-sourced the HR and §3.2 must be re-planned."
    run: git show HEAD:kubernetes/apps/kube-system/cilium/app/helmrelease.yaml | grep '^      version'
    expect_exact: "version: 1.20.5"
  - id: bootstrap-pin-still-1.20.5
    why: "§3.2's regex anchors on it; exactly ONE occurrence (measured)."
    run: git show HEAD:kubernetes/bootstrap/apps/helmfile.yaml | grep -c 'version. 1.20.5'
    expect_exact: "1"
  - id: cilium-worktree-clean
    why: "Shared checkout: an uncommitted edit under the cilium dir / helmfile / infra doc would ride into a path-scoped commit."
    run: git status --porcelain kubernetes/apps/kube-system/cilium kubernetes/bootstrap/apps/helmfile.yaml docs/infrastructure.md | wc -l
    expect_matches: "^ *0$"
  - id: no-kustomization-in-flight
    why: "Nothing else may be reconciling. Column 5 is READY."
    run: flux get kustomizations -A | tail -n +2 | awk '$5!="True"' | wc -l
    expect_matches: "^ *0$"
  - id: no-helmrelease-in-flight
    why: "helm-controller must be idle before it is asked to upgrade the CNI."
    run: flux get helmreleases -A | tail -n +2 | awk '$5!="True"' | wc -l
    expect_matches: "^ *0$"
  - id: nodes-on-expected-kubelet
    why: "No node operation mid-flight. If a Talos/k8s roll moved this, re-measure, do not run."
    run: kubectl get nodes -o jsonpath='{.items[*].status.nodeInfo.kubeletVersion}'
    expect_exact: "v1.36.0 v1.36.0 v1.36.0"
  - id: canary-image-cached-on-all-3-nodes
    why: "§4.8/§4.9 canaries use busybox:1.38.0 because ds/security/falco-log-rotate runs it on all 3 nodes, so a CNI failure is never misread as a slow pull."
    run: kubectl get ds -n security falco-log-rotate -o jsonpath='{.status.numberReady} {.spec.template.spec.containers[0].image}'
    expect_exact: "3 busybox:1.38.0"
  - id: canary-target-service-exists
    why: "§4.8 dials svc/echo-server in ns default on 8080."
    run: kubectl get svc -n default echo-server -o jsonpath='{.spec.ports[0].port}'
    expect_exact: "8080"
  - id: canary-namespace-default-unpoliced
    why: "A default-deny in ns default would fail §4.8 for a reason unrelated to this upgrade."
    run: kubectl get netpol,cnp -n default --no-headers --ignore-not-found | wc -l
    expect_matches: "^ *0$"
  - id: fqdn-canary-namespace-policy
    why: "§4.9 relies on ci-runner-lockdown allowing DNS for github.com and denying anything else."
    run: kubectl get cnp -n ci-runner ci-runner-lockdown -o jsonpath='{.spec.egress[0].toPorts[0].rules.dns[0].matchName}'
    expect_exact: "github.com"
status: draft
window: null                          # window agent assigns, only after the premise passes and a review. Exclusive, attended.
                                      # Stamped 2026-12-23: sun 12-27, sat 01-02, sun 01-03, sat 01-09, sun 01-10, sat 01-16.
                                      # sat 12-26 is suggested for kube-prometheus-stack-94.7.1 (exclusive).
                                      # First free: sun-attended 2027-01-17. Never nightly.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/maintenance-windows.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/etcd.md
  - docs/sops/ci-runner.md
generated: "2026-12-23"               # derived from the retired cilium-1.20.5 plan (git show c1450ed73:runbooks/
                                      # maintenance/plans/cilium-1.20.5.md), every number re-measured live; the
                                      # Lease-rename machinery dropped (rename completed on 2026-12-01). Re-planned in place
                                      # 2026-12-23: etcd gate analysed (§1.7), CI pause + stall gate added (§3.0, §2r, §3.7).
needs_replan: "premise-fail: etcd-leader-changes-24h-below-6: got 24.0 on 2026-12-23 (limit < 6). Real condition, caused by CI disk writes; needs the operator's CI pause (3.0) or a lasting CI fix first"
needs_replan_since: "2026-12-18"
---

# cilium chart 1.20.5 → 1.20.6 (CNI datapath — plan lane by standing rule)

## 1) Summary & why held

### 1.1 What this is

Sixth bugfix patch on the Cilium 1.20 line. 1.20.1, 1.20.2 and 1.20.4 ran through this
plan shape: OnDelete, one node at a time, followers first and the etcd leader's node
last, with a CNI-ADD canary. **1.20.5 did not.** Its plan (`cilium-1.20.5`) stayed blocked
on the etcd premise. The operator merged Renovate PR #552 directly on 2026-12-01
(`6af9d21f7`, helm rev 27). Helm then rolled the DaemonSet with the chart default
`maxUnavailable: 2`: agents on nuc14-02 and nuc14-03 restarted together at 08:39:14Z and
nuc14-01 followed at 08:39:45Z. That went fine. HR is still Ready on 2026-12-23. The only
agent restarts since then are two on nuc14-02, when that node rebooted on 2026-12-20, and the Lease rename completed (15/15 new format, 0 old). The result is
one data point that an ungated roll worked at this patch level. It is not a reason to drop
the gated roll for an attended plan. §6 records the operator choice.

### 1.2 Why held — consequence, and the hold is correct

`runbooks/auto-update-policy.yaml` rule `*cilium*` (lane `weekend-attended`):

> "CNI datapath — never an unattended bump. The hold is about CONSEQUENCE, not a
> specific release: a bad cilium roll takes the cluster network with it, and every
> Flux controller that would revert it sits inside the failure domain. [...]
> Requires an attended slot, a plan that exercises a FRESH CNI ADD [...], and an
> operator GO."

Checked against the cluster (authoring rule 8) and still accurate. Nothing in 1.20.6 is
marked breaking or action-required. How the rule maps onto this plan: attended slot + GO
→ `autonomy_override: human-gated` + §4.10; fresh CNI ADD → §4.8, with one canary per node.

### 1.3 What actually changes — measured, not assumed

Both charts rendered against **our** `app/helm-values.yaml` on 2026-12-18, same result on
2026-12-23 (1755 → 1755
lines):

```
$ helm template cilium cilium/cilium --version 1.20.{5,6} -n kube-system \
    -f kubernetes/apps/kube-system/cilium/app/helm-values.yaml
# Non-label delta, in full (agent image repeats across the DaemonSet's init containers: 7x):
-  image: "quay.io/cilium/cilium:v1.20.5@sha256:aa72499f075ad729947ea91b026218aceba24f1a8e4534bf36b8368c7c561526"
+  image: "quay.io/cilium/cilium:v1.20.6@sha256:1c74d06a0214bb81b427a4b1f975834664348aad8519b0a1b070b90a0db6fee7"
-  image: "quay.io/cilium/operator-generic:v1.20.5@sha256:c6e7de6665aa9701db86c4fe46828a75a0d167afe084a9ffb5bce34b2c4fa8c4"
+  image: "quay.io/cilium/operator-generic:v1.20.6@sha256:f921e4fa5085f5b9f4d58778e41abe523c67ddc06903968c28554506fb37ad6c"
```

The rest of the diff is the `helm.sh/chart` / version labels. No config-checksum line
changed, so `cm/cilium-config` renders **identical**. The two digests match the v1.20.6
release's "Docker Manifests" section. No new tolerations, RBAC, CRDs or values keys.

### 1.4 Upstream content, read against THIS cluster

Primary source: GitHub release `v1.20.6` (`gh release view v1.20.6 -R cilium/cilium`).
It has four "Minor changes", about 37 bugfixes and dependency bumps (several tagged
`[security]`, assessed on the finding record). There are no breaking or upgrade notes.

Fixes that land on our configuration (`kubeProxyReplacement`, native routing,
`bpf.masquerade`, `l2announcements`, L7 DNS proxy for 6 toFQDNs CNPs, one ingress CNP
with `fromCIDR`):

- *"Fix issue in StateDB impacting the load-balancer sub-system where during the start of
  the agent load-balancing BPF state may have been temporarily pruned before being
  reapplied which may have caused short temporary disruption to service traffic"*
  (upstream #50148). This sits on the agent-restart path this roll exercises, and the
  INCOMING 1.20.6 agent is the one that starts, so this roll already benefits from it.
- *"Fix two services ending up with the same service ID after an agent restart, and repair
  nodes where this already happened"* (#49224). On first start a 1.20.6 agent may rewrite
  a duplicated service ID. That is a one-off LB-map change, and §4.4/§4.5/§4.6 would see
  any service it broke.
- *"Address a performance issue in the FQDN subsystem causing stalls..."* (#49891). This is
  the toFQDNs path, and §4.9 exercises it.
- *"Fix reference counting error triggering ipcache leak of CIDRs used in policies"*
  (#50143) and *"Fixes cilium-agent crash due to malformed policy CIDR rules"* (#50346).
  `edot-collector-ingress` uses `fromCIDR`, and §4.7c checks that its endpoint still
  enforces.
- *"http: Updated HTTP servers with timeouts and header limits"* (#50434). This covers the
  agent's Prometheus metrics server and the KPR healthz on `0.0.0.0:10256`. Scrapes are
  short GETs, so §4.2 `up{job="cilium-agent"}` would show a regression.
- *"[v1.20] Revert 'bpf: fix ICMP sample checksum accumulation'"* (#50128) backs out the
  1.20.5 ICMP-checksum fix. Nothing here depends on ICMP error checksums.

Behaviour changes that **could** have mattered. Each was checked live and each is
**vacuous here**:

| 1.20.6 change | Live state (2026-12-18) | Verdict |
|---|---|---|
| `/var/run/cilium` default mode `0o775` → `0o770` (#50436, `pkg/defaults/defaults.go`) | the only pods with a hostPath under `/var/run/cilium` are the 3 cilium agents (kubectl get pods -A, all volumes); repo grep outside the cilium dir: 0; the dir is root:root | vacuous (CNI plugin + agent run as root) |
| Gateway API route / status fixes; Envoy NACK / xDS fixes; "Prometheus scrapes the embedded Envoy metrics endpoint when the standalone Envoy DaemonSet is disabled" | `enable-gateway-api` absent; no `envoyconfigs.cilium.io` CRD; rendered chart unchanged (no new scrape config) | vacuous |
| Mutual Auth marked deprecated | `mesh-auth-enabled` false (policy rule text, re-checked) | vacuous |
| LocalRedirectPolicy fixes; identity-management-mode operator; clustermesh; IPsec; BGP; netkit; Hubble exporters; `trafficDistribution: PreferSameNode` | none in use (`hubble.enabled: false`, no LRP, no clustermesh, no encryption, no BGP, veth not netkit) | vacuous |
| L2 Lease name format | unchanged from 1.20.5 (`<ns>.<svc>`); 15/15 new format, 0 old | no rename this time |

### 1.5 Numbers that moved since the 1.20.5 plan (do not copy from it)

| Fact | 1.20.5 plan (2026-11-30) | Live 2026-12-18 |
|---|---|---|
| L2 Lease format | 15 old (`<ns>-<svc>`) / 0 new | **0 old / 15 new** (rename done) |
| LB Services | 15 | 15, but a **different set**: now includes ai/open-webui .28, traccar-osmand .31, edot-collector-talos-kmsg .18, security/wazuh-syslog-unifi .27 |
| k8s NetworkPolicies | 7 | **9** (+ai/searxng, +my-software-development/splitfairy-test) |
| CNPs | 7 | 7 (unchanged) |
| helm revision holding the current chart | 26 (1.20.4) | **27 (1.20.5, deployed, RollingUpdate, 0 OnDelete)** |
| DaemonSet updateStrategy | RollingUpdate | RollingUpdate `maxSurge 0, maxUnavailable 2` |
| etcd leader changes / 24h (worst member) | 11.0 — premise FAILS | **41.0 — premise FAILS**, raft term 1517. On 2026-12-23: **24.0**, term 1627 (§1.7) |
| Policy-enforced endpoints (`grep -c Enabled`) | window baseline | 21 (window baseline, re-measure in §2m) |

### 1.6 Security

The records are `F-773cd658` (agent image) and `F-25063ca3` (operator image). This plan moves
both digests. Which rows the new images clear is assessed on the records, not here.

### 1.7 The etcd gate: right as written, and why it fails

Reviewed 2026-12-23 because the premise had failed since 2026-12-18. **Verdict: it measures a
real condition. It stays at < 6 per 24 h.** All numbers are Prometheus, 2026-12-16 03:10Z to
2026-12-23 03:10Z, in 5-minute buckets (1868 of 2016; the rest was lost to a Prometheus gap
2026-12-18/19).

**The elections are real.** All three members count the same events, and the raft term rose from
1517 (12-18) to 1627 (12-23). In the etcd log of nuc14-01, the leader stepped down at 00:57:51Z
on 12-23 ("quorum is not active") and the next leader was elected 3 seconds later.

**They hit Cilium.** At 22:53Z on 12-22 `cilium-operator` lost its lease and exited ("Leader
election lost"), one of 5 restarts in 7 days. All three agents logged `Failed to renew lease`
for the VIP leases in the same minutes as the elections (22:53, 23:01, 00:32, 01:50Z). A roll in
such a minute cannot tell a bad agent from a stalled apiserver, and §3.4b would stop halfway.

**The cause is CI disk writes on the NVMe that also holds etcd** (F-2bc6acc6):

| CI writes, cluster total (highest of the last two buckets) | Buckets | With an election | Election buckets per hour |
|---|---|---|---|
| under 10 MB/s | 1186 | 2 | 0.02 |
| 10-30 MB/s | 279 | 9 | 0.4 |
| 30-60 MB/s | 165 | 19 | 1.4 |
| 60-100 MB/s | 178 | 37 | 2.5 |
| 100 MB/s and more | 60 | 26 | 5.2 |

82 of the 93 election buckets fall into the 22 % of the time with 30 MB/s or more. WAL fsync p99
is 50 ms or worse in 34 % of those buckets, and in 0.6 % of the buckets under 10 MB/s. The network
is not the cause: peer round-trip p99 is 6 ms. Longhorn is not the main cause either: with CI
under 10 MB/s, its busiest 10 % (179 buckets) had 1 election. This is a correlation with a known
mechanism, not a controlled test. §3.0 is that test.

**Would another gate be better?**
- *A shorter look-back: no.* After a full hour without an election, one still followed within
  85 minutes in 36 % of cases. After six quiet hours: 34 %. The quiet hour of 03:10Z proves nothing.
- *A higher threshold: no.* Nothing measured supports one.
- *Its blind spot:* it counts the past. It could pass on a day with little CI, and a CI burst could
  still hit the roll. So §2r adds a second gate: CI idle and etcd quiet right before the roll.

**What has to happen first.** Waiting does not work: with a full 24 h of data behind it, the value
never dropped below 7.0. One of these does:
1. The operator approves a CI pause of at least 24 h before the window (§3.0). At 0.02 election
   buckets per hour, about 0.5 are expected in 24 h, so the unchanged gate should pass.
2. A lasting fix (F-2bc6acc6): less CI writing (`ci-git-object-cache` is a first step, its effect on
   etcd is unproven) or CI work directories off the etcd disk.

---

## 2) Pre-checks

Run from `/Users/mu/code/cberg-home-nextgen`, **after Step 0 of the window has
settled**. Baselines taken before Step 0 make §4 diff against stale state. Two things come
earlier: **§2n runs directly before the CI pause, and §3.0 (the pause) at least 24 h before the
window.** With the pause, the `ci-runner` pod quota is 0 and refuses the §2n canaries.

```bash
cd /Users/mu/code/cberg-home-nextgen
helm repo update cilium >/dev/null   # premise chart-1.20.6-is-published reads the LOCAL cache
.venv/bin/python3 runbooks/plan-premises.py cilium-1.20.6 --require-premises
#   PASS: every premise PASS, exit 0.
#   A first FAIL naming only no-kustomization-in-flight / no-helmrelease-in-flight is Step 0
#   still settling: wait ~60s and re-run ONCE. Any other FAIL, or a second FAIL, is a stop.
#   KNOWN 2026-12-23: etcd-leader-changes-24h-below-6 FAILS (24.0). Do NOT relax it. It should pass
#   after 24 h of paused CI (§1.7, §3.0). Anything else is an operator override, recorded in the
#   window close-out (§6).
```

The gates below use `$( )`, `>`, loops or `gh`, which the premise runner refuses, so run
them by hand. Each one states its PASS and FAIL.

```bash
# a) Agent health on EVERY node.
for p in $(kubectl get pods -n kube-system -l k8s-app=cilium -o name); do
  echo -n "$p: "; kubectl -n kube-system exec "$p" -c cilium-agent -- cilium-dbg status --brief
done
#   PASS: 3x OK (measured 2026-12-18).   FAIL: any non-OK line — STOP.

# b) Module health baseline — gate is Stopped(0) Degraded(0) on all three.
for p in $(kubectl get pods -n kube-system -l k8s-app=cilium -o name); do
  echo -n "$p "; kubectl -n kube-system exec "$p" -c cilium-agent -- cilium-dbg status | grep -E 'Modules Health'
done
#   PASS: "Stopped(0) Degraded(0) OK(n)" x3 (measured OK(341) on nuc14-02).

# c) Renovate PR #760 must still be open and unmerged, with nothing but the two version lines.
gh pr view 760 --json state,title
gh pr diff 760 | grep -E '^[+-][^+-]'
#   PASS: OPEN, and exactly: -      version: 1.20.5 / +      version: 1.20.6 / -    version: 1.20.5 / +    version: 1.20.6
#   FAIL: MERGED = the change is already live, stop and retire the plan. Another version in the diff =
#   the target moved, re-plan. Do not merge #760: §3.2 makes the same edit plus the docs.

# e) LB table baseline (domain-free, VIPs only).
kubectl get svc -A -o json | .venv/bin/python3 -c "
import sys, json
d = json.load(sys.stdin)
rows = sorted((i['metadata']['namespace'] + '/' + i['metadata']['name'],
               (i['status'].get('loadBalancer', {}).get('ingress') or [{}])[0].get('ip'))
              for i in d['items'] if i['spec']['type'] == 'LoadBalancer')
[print(n, ip) for n, ip in rows]
" > /tmp/cilium-lb-before.txt
wc -l < /tmp/cilium-lb-before.txt                      # PASS: 15 (= premise lb-services-are-15)
grep -c -E ' 192\.168\.55\.(103|104|5)$' /tmp/cilium-lb-before.txt   # PASS: 3 (envoy-internal, envoy-external, adguard)
grep -c ' None$' /tmp/cilium-lb-before.txt              # PASS: 0 (every LB Service has an IP)

# f) L2 lease holder + transition baseline (F-cd8ed75e context; informational, not a gate).
kubectl get leases -n kube-system -o 'custom-columns=N:.metadata.name,H:.spec.holderIdentity,T:.spec.leaseTransitions' --no-headers \
  | grep '^cilium-l2announce-' > /tmp/cilium-leases-before.txt; wc -l < /tmp/cilium-leases-before.txt   # 15

# h) LAN reachability baseline through both gateway VIPs + DNS VIP (measured 200/200/answer 2026-12-18).
HINT=$(kubectl get httproute -n default echo-server -o jsonpath='{.spec.hostnames[0]}')
HEXT=$(kubectl get httproute -n office mealie -o jsonpath='{.spec.hostnames[0]}')
curl -sk --resolve "$HINT:443:192.168.55.103" -o /dev/null -w 'envoy-internal .103 -> %{http_code}\n' --max-time 10 "https://$HINT/"
curl -sk --resolve "$HEXT:443:192.168.55.104" -o /dev/null -w 'envoy-external .104 -> %{http_code}\n' --max-time 10 "https://$HEXT/"
if dig +short +time=2 +tries=1 @192.168.55.5 kubernetes.io | grep -q '[0-9]'; then echo 'DNS VIP .5 OK'; else echo 'DNS VIP .5 FAIL'; fi
#   PASS: 200, 200, 'DNS VIP .5 OK'. FAIL: anything else — the edge is already broken; do not start.

# l) OPERATOR — no active Music Assistant stream / Plex playback, no CI job the operator
#    cares about mid-run (CI pods' DNS proxy restarts with their node's agent).

# m) Policy-enforcement baseline FROM THE DATAPATH.
for p in $(kubectl get pods -n kube-system -l k8s-app=cilium -o name); do
  kubectl -n kube-system exec "$p" -c cilium-agent -- cilium-dbg endpoint list
done | grep -c 'Enabled' | tee /tmp/cilium-enf-before.txt
for n in ci-runner arc-system arc-build; do kubectl get pods -n $n --no-headers; done | wc -l | tee /tmp/cilium-ci-pods-before.txt
kubectl get pods -n media -l app.kubernetes.io/name=memory-machine --no-headers | wc -l | tee /tmp/cilium-mm-pods-before.txt
#   A WINDOW baseline (ARC runners scale with jobs; memory-machine-sort Job adds +1 at 02:30), never a
#   constant (21 at authoring). `grep -c 'Enabled'` does not match "Disabled".
#   Then run the §4.7c block (edot-collector ingress enforcement) once as a baseline.
#   PASS: "edot ingress=Enabled". A baseline FAIL makes §4.7c informational; record why.

# n) FQDN canary BASELINE — run the §4.9 block unchanged, BEFORE the CI pause (§3.0). PASS: ALLOW PASS and DENY PASS
#    on all three nodes. If the baseline itself fails, §4.9 is INFORMATIONAL for this window:
#    record why; never let a pre-existing state trigger a CNI rollback.

# o) etcd gate — talks to Talos on the node IPs (NOT the pod network), so it still answers
#    when the CNI is sick.
cat > /tmp/cilium-etcd-gate.sh <<'GATE'
#!/bin/bash
# cilium-etcd-gate: exit 0 = etcd healthy; exit 1 = STOP. Reads Talos (not the pod network).
cd /Users/mu/code/cberg-home-nextgen
N=192.168.55.11,192.168.55.12,192.168.55.13
OUT=$(talosctl -n "$N" etcd status 2>&1) || { echo "GATE-FAIL talosctl: $OUT"; exit 1; }
echo "$OUT" | .venv/bin/python3 -c "
import sys, re
rows = [l for l in sys.stdin if re.match(r'^192\.168\.55\.1[123]\s', l)]
ok = len(rows) == 3
leaders, members, errs = set(), set(), []
for l in rows:
    h = re.findall(r'\b[0-9a-f]{16}\b', l)
    if len(h) < 2: ok = False; continue
    members.add(h[0]); leaders.add(h[1])
    if not re.search(r'\s3\.\d+\.\d+\s*$', l): errs.append(l.strip())  # ERRORS column non-empty
if not ok or len(leaders) != 1 or not leaders <= members or errs:
    print('GATE-FAIL rows=%d leaders=%s errs=%s' % (len(rows), leaders, errs)); sys.exit(1)
lead = [l.split()[0] for l in rows if re.findall(r'\b[0-9a-f]{16}\b', l)[0] in leaders][0]
print('GATE-OK 3 members, 1 leader, LEADER_IP=' + lead)
"
GATE
chmod +x /tmp/cilium-etcd-gate.sh
bash /tmp/cilium-etcd-gate.sh
#   PASS: "GATE-OK 3 members, 1 leader, LEADER_IP=192.168.55.1x". Talos output read 2026-12-18:
#         3 rows, one leader 187ea782cbe2f8d1 (= .11), rows end in STORAGE "3.7.0" with ERRORS
#         empty — the shape the regex expects. FAIL (exit 1): <3 rows, split leader view, non-empty
#         ERRORS, talosctl unreachable. Negative control (1.20.4 run): N set to one IP prints "GATE-FAIL rows=1".
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=max(etcd_server_leader_changes_seen_total)' \
  | .venv/bin/python3 -c "import sys,json;print(json.load(sys.stdin)['data']['result'][0]['value'][1])" | tee /tmp/cilium-etcd-lc-before.txt
#   PASS: a number. FAIL: IndexError/empty (etcd not scraped) - STOP.

# p) Pre-pull the 1.20.6 images at NODE level (containerd, host network - CNI-independent).
for ip in 192.168.55.11 192.168.55.12 192.168.55.13; do
  talosctl -n $ip image pull quay.io/cilium/cilium:v1.20.6@sha256:1c74d06a0214bb81b427a4b1f975834664348aad8519b0a1b070b90a0db6fee7
  talosctl -n $ip image pull quay.io/cilium/operator-generic:v1.20.6@sha256:f921e4fa5085f5b9f4d58778e41abe523c67ddc06903968c28554506fb37ad6c
done
for ip in 192.168.55.11 192.168.55.12 192.168.55.13; do
  talosctl -n $ip image list | grep -c -E 'sha256:(1c74d06a0214bb81|f921e4fa5085f5b9)'
done
#   PASS: 3 lines, each >= 2.  FAIL: any 0/1 — STOP, do not start a CNI roll that must pull.
#   (Same grep against the 1.20.5 digests read 4 on .11 at authoring, so the pattern can match.)

# q) Pin the ROLLBACK revision NOW, before §3.4a adds a 1.20.5-chart revision rendered with OnDelete.
helm history cilium -n kube-system -o json | .venv/bin/python3 -c "
import sys, json
d = [x for x in json.load(sys.stdin) if x['status'] == 'deployed']
assert len(d) == 1 and d[0]['chart'] == 'cilium-1.20.5', d
print(d[0]['revision'])" | tee /tmp/cilium-rollback-rev.txt
helm get manifest cilium -n kube-system --revision "$(cat /tmp/cilium-rollback-rev.txt)" | grep -c 'type: OnDelete'
#   PASS: revision printed (27 at authoring) AND OnDelete count 0 (measured 0 for rev 27).
#   FAIL: AssertionError, or count != 0 — STOP; the rollback target is not a clean RollingUpdate 1.20.5.
```

**r) Stall gate: CI idle and etcd quiet for the last 30 minutes.** Run it as the last check before
§3.4a, and again before §3.4b if the last PASS is older than 10 minutes.

```bash
cat > /tmp/cilium-stall-gate.py <<'GATE'
import json, subprocess, sys, urllib.parse
# cilium-1.20.6 stall gate: exit 0 = CI idle and etcd quiet for the last 30 min; exit 1 = do not roll.
AT = sys.argv[1] if len(sys.argv) > 1 else ''          # optional unix time = negative control in the past
B = '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query='
def q(e):
    p = subprocess.run(['kubectl', 'get', '--raw', B + urllib.parse.quote(e, safe='') + ('&time=' + AT if AT else '')],
                       capture_output=True, text=True)
    if p.returncode: return []
    return [float(x['value'][1]) for x in json.loads(p.stdout)['data']['result']]
bad = 0
def chk(name, vals, n, ok):
    global bad
    good = len(vals) == n and all(v == v and ok(v) for v in vals); bad += not good
    print('ok  ' if good else 'BAD ', name, [round(v, 3) for v in vals])
CI = 'namespace=~"ci-runner|arc-build",container!=""'
chk('leader changes 30m, 3 members, 0', q('increase(etcd_server_leader_changes_seen_total[30m])'), 3, lambda v: v == 0)
chk('every member always had a leader', q('min_over_time(etcd_server_has_leader[30m])'), 3, lambda v: v == 1)
chk('WAL fsync worst 5m-p99 < 0.050 s', q('max_over_time(histogram_quantile(0.99,sum by(instance,le)(rate(etcd_disk_wal_fsync_duration_seconds_bucket[5m])))[30m:1m])'), 3, lambda v: v < .05)
chk('CI disk writes, worst 5m < 10 MB/s', q('max_over_time((sum(rate(container_fs_writes_bytes_total{%s}[5m]))/1e6 or vector(0))[30m:1m])' % CI), 1, lambda v: v < 10)
chk('cadvisor is scraped (control)', q('count(count by(instance)(container_fs_writes_bytes_total{namespace="monitoring"}))'), 1, lambda v: v == 3)
if not AT:
    r = subprocess.run(['kubectl', 'get', 'autoscalingrunnersets', '-A', '-o', 'jsonpath={.items[*].spec.maxRunners}'], capture_output=True, text=True)
    chk('5 runner pools at maxRunners 0', [float(x) for x in r.stdout.split()], 5, lambda v: v == 0)
print('STALL-GATE ' + ('FAIL' if bad else 'PASS')); sys.exit(1 if bad else 0)
GATE
python3 -I /tmp/cilium-stall-gate.py
#   PASS: last line "STALL-GATE PASS", exit 0. FAIL: any "BAD" line; missing data also counts as BAD.
#   On FAIL wait 10 min and run it again, for at most 30 min. Then defer the plan and do §3.7.
```

Both ways of failing were measured on 2026-12-23. Now, with CI not paused: two BAD lines (CI writes
12.0 MB/s, pools not at 0). For 2026-12-21 15:50Z (unix time as argument): three BAD lines (5 leader
changes, fsync 1.226 s, CI writes 162 MB/s). A full PASS has not been seen yet, because CI was never
paused. The 10 MB/s limit is the edge of the table in §1.7.

---

## 3) Steps

**Mandatory order: 3.0 (>= 24 h before) → 3.1 → 3.4a → 3.2 → 3.4b → 3.4c → §4.1-§4.8 → 3.7 → §4.9
→ rest of §4 → 3.6.** If the plan stops, is deferred or rolls back at any point after §3.0, do §3.7.

### 3.0 Pause CI, at least 24 h before the window (needs the operator's OK)

Every GitHub job for The Ninth Banner, Absenty and Rainbow Rescue then waits in GitHub's queue, and
new test shards are refused. Running jobs finish. Ask the operator first and name the end time; tell
the Ninth Banner session. The 24 h start when the last running job
has ended, up to 3.5 h after the pause. They must be over at the 03:30 nightly before the window: its
Step 0a runs `plan-refine.py`, which clears a `premise-fail` flag once all premises pass. The plan
then still needs a review, a slot and a GO. For a Sunday window: pause by Friday 23:00.

```bash
(
set -e
cd /Users/mu/code/cberg-home-nextgen
B=kubernetes/apps
P1=$B/arc-build/absenty-build-runners/app/helmrelease.yaml
P2=$B/arc-build/rainbow-rescue-build-runners/app/helmrelease.yaml
P3=$B/arc-build/the-ninth-banner-build-runners/app/helmrelease.yaml
P4=$B/ci-runner/the-ninth-banner-browser-runners/app/helmrelease.yaml
P5=$B/ci-runner/the-ninth-banner-runners/app/helmrelease.yaml
Q=$B/ci-runner/the-ninth-banner-tests/app/resource-limits.yaml
test -z "$(git status --porcelain -- $P1 $P2 $P3 $P4 $P5 $Q)" || { echo 'STOP: someone is editing these files'; exit 1; }
sed -i '' -e 's/^    minRunners: [0-9][0-9]*$/    minRunners: 0/' -e 's/^    maxRunners: [0-9][0-9]*$/    maxRunners: 0/' $P1 $P2 $P3 $P4 $P5
sed -i '' 's/^    pods: "33"$/    pods: "0"/' $Q
test "$(cat $P1 $P2 $P3 $P4 $P5 | grep -c '^    m[ai][xn]Runners: 0$')" = 10 || { echo 'STOP: not all pools at 0'; exit 1; }
grep -q '^    pods: "0"$' $Q || { echo 'STOP: shard quota not at 0'; exit 1; }
git diff --stat -- $P1 $P2 $P3 $P4 $P5 $Q          # PASS: 6 files, 8 insertions, 8 deletions
git commit --only $P1 $P2 $P3 $P4 $P5 $Q -m 'chore(ci-runner): pause CI before the cilium 1.20.6 roll (plan cilium-1.20.6)'
git log -1 --format=%s; git show --stat HEAD         # subject must be yours; exactly these 6 files
git rev-parse HEAD > /tmp/cilium-ci-pause-sha.txt
git push origin main
)
cat /tmp/cilium-ci-pause-sha.txt                     # copy it into the window record: /tmp may be gone tomorrow
# within 5 min: 0 on all 5 pools
kubectl get autoscalingrunnersets -A -o custom-columns='N:.metadata.name,MIN:.spec.minRunners,MAX:.spec.maxRunners'
# empty once the running jobs have ended (test shards up to 90 min, simulations up to 3.5 h)
kubectl get pods -A | grep -e '^ci-runner ' -e '^arc-build ' | grep -v Completed
```

If a `STOP:` line appears after the `sed`, nothing was committed: undo with `git checkout --` on the
six files. The two `sed` lines were dry-tested on copies on 2026-12-23: 8 changed lines in 6 files.
`longhorn-priority-class-critical` uses the same six edits. If its pause is still active, do not add a second one.

### 3.1 Active-update marker (application-update.md §Step 1b)

```bash
cd /Users/mu/code/cberg-home-nextgen
runbooks/update-marker.sh add cilium kube-system 2 "chart 1.20.5 -> 1.20.6 CNI patch"
```

### 3.4a Commit OnDelete + disableWait FIRST, separately (no pod may restart)

With the DaemonSet on `OnDelete`, helm's wait never completes after the template changes
(0 of 3 updated reads InProgress). The HelmRelease upgrade would then time out and
remediation would roll it back (1.20.4 run, helm rev 23). `upgrade.disableWait: true` goes in
the same commit as OnDelete, and §3.4c reverts both together. The strategy change alone
does not touch the pod template, so this commit's own helm wait still completes.

Dry-tested on scratch copies with BSD sed and helm on 2026-12-18:
- the helm-values append gives diff `91a92,93 > updateStrategy: / >   type: OnDelete`;
- rendered against chart 1.20.5 it gives exactly `1025c1025 < type: RollingUpdate / > type: OnDelete`
  (the chart's `rollingUpdate` block stays alongside it, as in the executed 1.20.4 run);
- the helmrelease sed gives diff exactly `21a22 > disableWait: true`.

The anchor `^    cleanupOnFail: true$` occurs exactly once, and `updateStrategy:` / `disableWait`
occur 0 times (all measured).

```bash
(   # subshell + set -e: a failing line ends THIS block, never your terminal
set -e
cd /Users/mu/code/cberg-home-nextgen
kubectl get pods -n kube-system -l k8s-app=cilium --no-headers -o custom-columns=N:.metadata.name,S:.status.startTime > /tmp/cilium-pod-start-before.txt
V=kubernetes/apps/kube-system/cilium/app/helm-values.yaml
H=kubernetes/apps/kube-system/cilium/app/helmrelease.yaml
test "$(grep -c '^updateStrategy:' $V)" = 0 || { echo "STOP: updateStrategy already in $V"; exit 1; }
test "$(grep -c 'disableWait' $H)" = 0 || { echo "STOP: disableWait already in $H"; exit 1; }
printf 'updateStrategy:\n  type: OnDelete\n' >> $V
sed -i '' 's/^    cleanupOnFail: true$/    cleanupOnFail: true\
    disableWait: true/' $H
git diff --stat -- $V $H        # PASS: 2 files, 2 + 1 insertions, 0 deletions
# PRE-PUSH GATE: render the real values + appended key against the CURRENT chart 1.20.5
helm template cilium cilium/cilium --version 1.20.5 -n kube-system -f $V > /tmp/cilium-od-render.yaml
test "$(grep -c 'type: OnDelete' /tmp/cilium-od-render.yaml)" = 1 || { echo 'STOP: OnDelete count != 1'; exit 1; }
.venv/bin/python3 -c "import yaml; d=yaml.safe_load(open('$H')); assert d['spec']['upgrade']['disableWait'] is True; print('HR disableWait OK')"
printf 'chore(cilium): temporary OnDelete + upgrade.disableWait for a gated one-node-at-a-time roll (plan cilium-1.20.6)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/cilium-od-msg.txt
git commit --only $V $H -F /tmp/cilium-od-msg.txt
git log -1 --format=%s ; git show --stat HEAD     # subject must be YOURS; exactly these 2 files
git push origin main
git rev-parse HEAD > /tmp/cilium-od-sha.txt
flux reconcile source git flux-system && flux reconcile ks cilium -n kube-system && flux reconcile hr cilium -n kube-system
kubectl wait hr/cilium -n kube-system --for=condition=Ready --timeout=10m
kubectl get ds -n kube-system cilium -o jsonpath='{.spec.updateStrategy.type}{"\n"}'   # PASS: OnDelete
kubectl get hr -n kube-system cilium -o jsonpath='{.spec.upgrade.disableWait}{"\n"}'     # PASS: true
kubectl get pods -n kube-system -l k8s-app=cilium --no-headers -o custom-columns=N:.metadata.name,S:.status.startTime | diff - /tmp/cilium-pod-start-before.txt && echo PODS-UNTOUCHED
#   PASS: PODS-UNTOUCHED. FAIL: any pod restarted -> OnDelete did not hold; STOP, go to §5.
)
```

(The cilium Kustomization lives in `kube-system` (verified: `ks/cilium` and `ks/cilium-config`
in kube-system, Ready), not `flux-system`.)

### 3.2 Land the version pins + docs (direct edit)

Dry-tested on scratch copies 2026-12-18, pins again 2026-12-23. Each pin edit changed exactly one line
(`12c12 version: 1.20.5 → 1.20.6` in the HelmRelease, `21c21` in the helmfile). The docs
edit changed exactly the 4 Cilium rows (`20c20`, `110c110`, `127c127`, `211c211`), which
still say 1.20.4 (F-bbedd327). The docs regex accepts 1.20.4 or 1.20.5, so a concurrent doc
fix to 1.20.5 does not break it.

```bash
(
set -e
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's/^      version: 1\.20\.5$/      version: 1.20.6/' kubernetes/apps/kube-system/cilium/app/helmrelease.yaml
.venv/bin/python3 - <<'PY'
import re
p = 'kubernetes/bootstrap/apps/helmfile.yaml'
s = open(p).read()
new = re.sub(r'(- name: cilium\n    namespace: kube-system\n    chart: cilium/cilium\n    version: )1\.20\.5',
             r'\g<1>1.20.6', s)
assert s != new, 'helmfile anchor did not match — STOP and inspect the file'
open(p, 'w').write(new)
p = 'docs/infrastructure.md'
L = open(p).read().split('\n'); n = 0
for i, l in enumerate(L):
    if 'Cilium' in l and re.search(r'1\.20\.[45]\b', l):
        if '| 1 | Cilium |' in l:
            l = "| 1 | Cilium | `cilium/cilium` | 1.20.6 | kube-system | (bootstrap seed and Flux HelmRelease both pin 1.20.6 — plan cilium-1.20.6) |"
        else:
            l = re.sub(r'1\.20\.[45]\b', '1.20.6', l)
        L[i] = l; n += 1
assert n == 4, 'expected 4 Cilium rows in docs/infrastructure.md, got %d — STOP and inspect' % n
open(p, 'w').write('\n'.join(L))
PY
git diff -- kubernetes/apps/kube-system/cilium/app/helmrelease.yaml kubernetes/bootstrap/apps/helmfile.yaml | grep -E '^[+-][^+-]'
#   PASS: exactly 4 lines: -/+ "      version: 1.20.5/6" and -/+ "    version: 1.20.5/6"
git diff --stat -- docs/infrastructure.md      # PASS: 1 file, 4 insertions(+), 4 deletions(-)
cat > /tmp/cilium-msg.txt <<'EOF'
feat(cilium): chart 1.20.5 -> 1.20.6 (CNI patch; plan cilium-1.20.6)

Bugfix patch on the 1.20 line. Rendered delta against our values: agent +
operator-generic image digests only; cilium-config unchanged. Carries the
StateDB early-prune fix on agent start, duplicate service-ID repair, FQDN
stall fix and policy-CIDR ipcache leak/crash fixes. Bootstrap helmfile pin
and docs/infrastructure.md Cilium rows moved in the same commit (F-bbedd327).

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only kubernetes/apps/kube-system/cilium/app/helmrelease.yaml kubernetes/bootstrap/apps/helmfile.yaml docs/infrastructure.md -F /tmp/cilium-msg.txt
git log -1 --format=%s     # MUST be the subject above; else git commit --amend -F /tmp/cilium-msg.txt (before push)
git show --stat HEAD       # MUST list exactly the three files
git push origin main
git rev-parse HEAD > /tmp/cilium-bump-sha.txt
flux reconcile source git flux-system && flux reconcile ks cilium -n kube-system && flux reconcile hr cilium -n kube-system
kubectl wait hr/cilium -n kube-system --for=condition=Ready --timeout=10m
kubectl get hr -n kube-system cilium -o jsonpath='{.status.history[0].chartVersion}{"\n"}'   # PASS: 1.20.6
kubectl get ds -n kube-system cilium -o jsonpath='{.spec.template.spec.containers[?(@.name=="cilium-agent")].image}{"\n"}' | grep -c '1c74d06a'   # PASS: 1
kubectl get ds -n kube-system cilium -o jsonpath='{.spec.updateStrategy.type}{"\n"}'          # PASS: OnDelete
kubectl get pods -n kube-system -l k8s-app=cilium --no-headers -o custom-columns=N:.metadata.name,S:.status.startTime | diff - /tmp/cilium-pod-start-before.txt && echo AGENTS-UNTOUCHED
#   PASS: AGENTS-UNTOUCHED. Expected side effect: cilium-operator restarts (1 replica; ~1 min with no
#   new LB-IPAM allocations / identity GC; no datapath effect).
kubectl -n kube-system rollout status deploy/cilium-operator --timeout=5m
)
```

Do not merge PR #760 as well. Once `main` has the new version, Renovate should close it by itself;
if it is still open the next day, close it by hand.

### 3.3 (none — the config Kustomization is out of scope)

`kubernetes/apps/kube-system/cilium/config/` (LB pool, L2 policy) is a separate
Kustomization (`ks/cilium-config`). Never bundle a pool edit or the F-cd8ed75e lease-timing
change into a version bump: a bad pool and a bad agent look identical from the LAN.

### 3.4b Per-node roll — followers first, etcd leader's node last

```bash
cat > /tmp/cilium-roll.sh <<'ROLL_EOF'
#!/usr/bin/env bash
# Run as a child so `exit 1` STOPs end this script, never your terminal.
set -u
cd /Users/mu/code/cberg-home-nextgen
NEW=1c74d06a0214bb81
HINT=$(kubectl get httproute -n default echo-server -o jsonpath='{.spec.hostnames[0]}')
HEXT=$(kubectl get httproute -n office mealie -o jsonpath='{.spec.hostnames[0]}')
test -n "$HINT" && test -n "$HEXT" || { echo 'STOP: empty HINT/HEXT'; exit 1; }
WANT=$(wc -l < /tmp/cilium-lb-before.txt | tr -d ' ')
[ "$WANT" -ge 1 ] || { echo 'STOP: §2e baseline missing'; exit 1; }
bash /tmp/cilium-etcd-gate.sh > /tmp/cilium-gate-out.txt 2>&1; GRC=$?
cat /tmp/cilium-gate-out.txt
[ $GRC -eq 0 ] || { echo "STOP: etcd gate rc=$GRC"; exit 1; }
LEADER=$(grep -o 'LEADER_IP=[0-9.]*' /tmp/cilium-gate-out.txt | cut -d= -f2)
ORDER=""
for ip in 192.168.55.11 192.168.55.12 192.168.55.13; do [ "$ip" != "$LEADER" ] && ORDER="$ORDER $ip"; done
ORDER="$ORDER $LEADER"
echo "roll order: $ORDER"
for ip in $ORDER; do
  NODE=$(kubectl get nodes -o wide --no-headers | awk -v ip=$ip '$6==ip{print $1}')
  echo "=== $NODE ($ip) ==="
  bash /tmp/cilium-etcd-gate.sh || { echo "STOP before $NODE: etcd gate"; exit 1; }
  kubectl -n kube-system delete pod -l k8s-app=cilium --field-selector spec.nodeName=$NODE --wait=true
  n=0
  until kubectl -n kube-system get pods -l k8s-app=cilium --field-selector spec.nodeName=$NODE \
        -o jsonpath='{.items[0].status.containerStatuses[0].imageID} {.items[0].status.containerStatuses[0].ready}' | grep -q "$NEW.* true"; do
    n=$((n+1)); [ $n -gt 60 ] && { echo "STOP: $NODE agent not Ready on 1.20.6 after 5 min"; exit 1; }; sleep 5
  done
  P=$(kubectl -n kube-system get pods -l k8s-app=cilium --field-selector spec.nodeName=$NODE -o name)
  kubectl -n kube-system exec $P -c cilium-agent -- cilium-dbg status --brief | grep -qx OK || { echo "STOP: $NODE cilium-dbg not OK"; exit 1; }
  kubectl get node $NODE --no-headers | grep -q ' Ready' || { echo "STOP: $NODE NotReady"; exit 1; }
  sleep 60
  bash /tmp/cilium-etcd-gate.sh || { echo "STOP after $NODE: etcd gate"; exit 1; }
  LC=$(kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=max(etcd_server_leader_changes_seen_total)' | .venv/bin/python3 -c "import sys,json;print(int(float(json.load(sys.stdin)['data']['result'][0]['value'][1])))")
  B=$(cut -d. -f1 /tmp/cilium-etcd-lc-before.txt)
  [ $((LC-B)) -le 1 ] || { echo "STOP: etcd leader changes +$((LC-B)) since baseline"; exit 1; }
  curl -sk -o /dev/null -w "envoy-internal .103 -> %{http_code}\n" --max-time 10 --resolve "$HINT:443:192.168.55.103" "https://$HINT/" | grep -q ' 200' || { echo "STOP: .103 not 200"; exit 1; }
  curl -sk -o /dev/null -w "envoy-external .104 -> %{http_code}\n" --max-time 10 --resolve "$HEXT:443:192.168.55.104" "https://$HEXT/" | grep -q ' 200' || { echo "STOP: .104 not 200"; exit 1; }
  dig +short +time=2 +tries=1 @192.168.55.5 kubernetes.io | grep -q '[0-9]' || { echo "STOP: AdGuard VIP .5 not answering"; exit 1; }
  # every L2 lease held AND renewed within 2 lease periods (leaseDuration 15s): a VIP whose announcer
  # stopped renewing fails this, whichever node holds it.
  kubectl get leases -n kube-system -o json | .venv/bin/python3 -c "
import sys, json, datetime
want = int('$WANT')
now = datetime.datetime.now(datetime.timezone.utc)
L = [l for l in json.load(sys.stdin)['items'] if l['metadata']['name'].startswith('cilium-l2announce-')]
fresh = [l for l in L if l['spec'].get('holderIdentity') and
         (now - datetime.datetime.fromisoformat(l['spec']['renewTime'].replace('Z', '+00:00'))).total_seconds() <= 30]
print('l2 leases total=%d fresh=%d want=%d' % (len(L), len(fresh), want))
sys.exit(0 if len(L) == want and len(fresh) == want else 1)
" || { echo "STOP: an L2 lease is missing, unheld or stale after $NODE"; exit 1; }
done
ROLL_EOF
bash /tmp/cilium-roll.sh; echo "roll rc=$?"      # PASS: rc=0 and 3 nodes rolled.
```

Why the per-node lease check can fail, and its limit: it reads every Lease's `renewTime`.
Renew-deadline is 5 s on a 15 s lease (chart defaults, F-cd8ed75e), so a held Lease is
normally under 5 s old (measured max 1 s on 2026-12-18). A Lease older than 30 s means its
holder stopped renewing, and that VIP is about to go dark. Limit: while other nodes still
run 1.20.5 they may hold every Lease, so this check proves continuity, not that the NEW
agent's announcer works. §4.4b proves that once all three are on 1.20.6. An apiserver stall
during the roll (F-cd8ed75e) can make this check fail without the upgrade being at fault.
Re-run the check once after 30 s before treating it as a STOP.

A STOP leaves the cluster **mixed 1.20.5/1.20.6 and stable**: patch skew, with OnDelete
holding the remaining agents. No Lease format differs between the two versions, so there
is no dual-announcer state this time. Do NOT continue, and do NOT auto-rollback. Hand it
to the operator (§5.2/§5.3b).

### 3.4c Restore RollingUpdate + helm wait (zero pod restarts)

```bash
cd /Users/mu/code/cberg-home-nextgen
kubectl get pods -n kube-system -l k8s-app=cilium --no-headers -o custom-columns=N:.metadata.name,S:.status.startTime > /tmp/cilium-pod-start-after-roll.txt
git revert --no-edit "$(cat /tmp/cilium-od-sha.txt)"     # removes BOTH OnDelete and disableWait
git log -1 --format=%s; git show --stat HEAD              # your revert; exactly helm-values.yaml + helmrelease.yaml
git push origin main
flux reconcile source git flux-system && flux reconcile ks cilium -n kube-system && flux reconcile hr cilium -n kube-system
kubectl wait hr/cilium -n kube-system --for=condition=Ready --timeout=10m
kubectl get ds -n kube-system cilium -o jsonpath='{.spec.updateStrategy.type} {.status.numberReady}/{.status.desiredNumberScheduled} {.status.updatedNumberScheduled}{"\n"}'
kubectl get hr -n kube-system cilium -o jsonpath='dw=[{.spec.upgrade.disableWait}]{"\n"}'
kubectl get pods -n kube-system -l k8s-app=cilium --no-headers -o custom-columns=N:.metadata.name,S:.status.startTime | diff - /tmp/cilium-pod-start-after-roll.txt && echo REVERT-DID-NOT-RESTART-AGENTS
#   PASS: "RollingUpdate 3/3 3", "dw=[]", REVERT-DID-NOT-RESTART-AGENTS.
#   FAIL: updatedNumberScheduled < 3 (an agent would roll unattended at maxUnavailable 2) — STOP.
```

### 3.5 Watch the roll

§3.4b IS the watch: it blocks and gates. `rollout status ds/cilium` is meaningless
under OnDelete.

### 3.6 On success

```bash
runbooks/update-marker.sh clear cilium
```

### 3.7 Un-pause CI (after §4.8, and on every stop, deferral or rollback)

It comes before §4.9 because the FQDN canaries need the `ci-runner` pod quota back.

```bash
cd /Users/mu/code/cberg-home-nextgen
git log -1 --format='%H %s' "$(cat /tmp/cilium-ci-pause-sha.txt)"   # must be the §3.0 commit; if the file is gone: git log --grep='pause CI before the cilium'
git revert --no-edit "$(cat /tmp/cilium-ci-pause-sha.txt)"
git log -1 --format=%s; git show --stat HEAD                       # your revert; the same 6 files, 8 insertions, 8 deletions
git push origin main
kubectl get autoscalingrunnersets -A -o custom-columns='N:.metadata.name,MIN:.spec.minRunners,MAX:.spec.maxRunners'
#   PASS within 5 min: absenty 0/1, ninth-banner-build 1/2, rainbow-rescue 0/1, browser 0/1, ninth-banner 1/5
kubectl get resourcequota -n ci-runner ci-runner-quota -o jsonpath='{.spec.hard.pods}{"\n"}'   # PASS: 33
```

Tell the operator and the Ninth Banner session that CI runs again. Queued jobs start at once, so expect
a write burst and possibly elections. The roll is finished by then; do not read them as a Cilium fault.

---

## 4) Verification

Every gate states its failure. A gate that cannot fail is not in this section.

**4.1 — The version moved, on every node.**

```bash
kubectl get hr -n kube-system cilium \
  -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.history[0].chartVersion}{"\n"}'
#   PASS: True 1.20.6     FAIL: UpgradeFailed / still 1.20.5
kubectl -n kube-system get pods -l k8s-app=cilium \
  -o jsonpath='{range .items[*]}{.spec.nodeName} {.status.containerStatuses[0].imageID}{"\n"}{end}'
#   PASS: 3 lines, each ending sha256:1c74d06a0214bb81...   FAIL: any line on aa72499f... (never rolled)
kubectl -n kube-system get pods -l name=cilium-operator \
  -o jsonpath='{.items[*].status.containerStatuses[0].imageID}{"\n"}'
#   PASS: contains sha256:f921e4fa5085f5b9...   (measured before: c6e7de6665aa9701)
```

**4.2 — CONTENTS: every agent is scraped and reports 1.20.6; the FQDN proxy is forwarding.**

```
CONTENTS ASSERTION: all 3 agents report version 1.20.6 and none 1.20.5 — measured by
count by (version)(cilium_version), compared to the 2026-12-18 baseline {1.20.5: 3}.
CONTENTS ASSERTION: the DNS proxy forwards real queries after the roll — increase of
cilium_policy_l7_total{proxy_type="fqdn",rule="forwarded"} over 10 min starting AFTER the
roll, floor > 0. Read it AFTER §4.9: with CI idle the 10-min increase was 0 in 62 of 264 samples (7 d to
2026-12-23), so without the canaries' own lookups this gate can fail for no reason.
CONTROL: metric cilium_version — count by version; gate: ==3 at 1.20.6, EMPTY at 1.20.5
CONTROL: metric up — job="cilium-agent"; gate: count(up==1) == 3 (measured 3)
CONTROL: metric cilium_policy_l7_total — proxy_type="fqdn", rule="forwarded"; gate: increase > 0
CONTROL: metric cilium_endpoint_state — gate: waiting-for-identity + regenerating + restoring == 0 (measured 0), ready > 0 (measured 274)
```

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!
sleep 3
q() { curl -s --get http://localhost:9090/api/v1/query --data-urlencode "query=$1" \
  | .venv/bin/python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print([x['value'][1] for x in r] or 'EMPTY')"; }
q 'count(cilium_version{version="1.20.6"})'        # PASS: ['3']
q 'count(cilium_version{version="1.20.5"})'        # PASS: EMPTY
q 'count(up{job="cilium-agent"} == 1)'             # PASS: ['3']  (also guards the #50434 metrics-server change)
# >= 10 min after §3.4b completed AND within 5 min after the §4.9 canaries finished:
q 'sum(increase(cilium_policy_l7_total{proxy_type="fqdn",rule="forwarded"}[10m]))'   # PASS: > 0
q 'sum(cilium_endpoint_state{endpoint_state=~"waiting-for-identity|regenerating|restoring"})'  # PASS: ['0']
q 'sum(cilium_endpoint_state{endpoint_state="ready"})'                                # PASS: > 0
kill $PF 2>/dev/null
```

*Why these can fail:* `up` alone passes with agents stuck on the old image.
`cilium_version` alone goes EMPTY (not red) if scraping broke. Together the three fail on a
wrong version, a missing node and a dead scrape. `q` prints `EMPTY` instead of nothing. The
`increase()` gate handles the counter reset on restart, and it reads 0 if the proxy stopped
forwarding.

**4.3 — Agent + module health on every node.** Re-run §2a and §2b.
PASS: 3x OK and `Stopped(0) Degraded(0)` on all three. FAIL: any non-OK, or Degraded(n>0).
Both are read because the brief line can say OK while a module is degraded.

**4.4 — LB table byte-identical.**

```bash
kubectl get svc -A -o json | .venv/bin/python3 -c "
import sys, json
d = json.load(sys.stdin)
rows = sorted((i['metadata']['namespace'] + '/' + i['metadata']['name'],
               (i['status'].get('loadBalancer', {}).get('ingress') or [{}])[0].get('ip'))
              for i in d['items'] if i['spec']['type'] == 'LoadBalancer')
[print(n, ip) for n, ip in rows]
" > /tmp/cilium-lb-after.txt
if diff /tmp/cilium-lb-before.txt /tmp/cilium-lb-after.txt; then echo 'LB TABLE UNCHANGED'; else echo 'LB TABLE CHANGED — FAIL'; fi
#   PASS: LB TABLE UNCHANGED (15 rows).   FAIL: an IP empty or changed (LB-IPAM lost a pin).
```

**4.4b — CONTENTS: every VIP is announced by a 1.20.6 agent.**

```
CONTENTS ASSERTION: every LB Service has exactly one held, freshly-renewed <ns>.<svc> Lease
AND its holder node now runs 1.20.6 — measured by the lease + pod-image join below,
compared to the premise baseline new=15 / total=15 and the §2e baseline file.
```

```bash
kubectl -n kube-system get pods -l k8s-app=cilium \
  -o jsonpath='{range .items[*]}{.spec.nodeName} {.status.containerStatuses[0].imageID}{"\n"}{end}' > /tmp/cilium-node-img.txt
kubectl get leases -n kube-system -o json | .venv/bin/python3 -c "
import sys, json, datetime
want = sum(1 for _ in open('/tmp/cilium-lb-before.txt'))
assert want >= 1, 'no §2e baseline'
new_nodes = {l.split()[0] for l in open('/tmp/cilium-node-img.txt') if '1c74d06a0214bb81' in l}
now = datetime.datetime.now(datetime.timezone.utc)
L = [l for l in json.load(sys.stdin)['items'] if l['metadata']['name'].startswith('cilium-l2announce-')]
ok = [l for l in L if '.' in l['metadata']['name'] and l['spec'].get('holderIdentity') in new_nodes and
      (now - datetime.datetime.fromisoformat(l['spec']['renewTime'].replace('Z', '+00:00'))).total_seconds() <= 30]
print('want=%d total=%d held-by-1.20.6-and-fresh=%d new_nodes=%d' % (want, len(L), len(ok), len(new_nodes)))
print('L2-LEASES OK' if len(L) == want and len(ok) == want and len(new_nodes) == 3 else 'L2-LEASES FAIL')
"
#   PASS: "want=15 total=15 held-by-1.20.6-and-fresh=15 new_nodes=3" + L2-LEASES OK.
#   FAIL: fewer fresh leases -> a Service's announcer is not renewing: its VIP is dark on the LAN even
#         though the Service still shows an IP (§4.4 cannot see this). new_nodes<3 -> re-read §4.1.
#         total != want -> a lease vanished or an extra one appeared.
```

Compare the holder distribution against `/tmp/cilium-leases-before.txt`. This is
informational only, because the election is free to move holders. Also compare
`leaseTransitions` (F-cd8ed75e). A jump of +1..3 per lease is the roll itself. A larger
jump means apiserver stalls during the window.

**4.5 — Both gateway VIPs and the DNS VIP still serve.** Re-run §2h verbatim.
PASS: 200, 200, 'DNS VIP .5 OK'. `--resolve` pins the connection to the VIP. Against an
unused VLAN-55 address the same probe returns `000`/exit 28 (measured on the 1.20.2 run),
so a dark VIP is a hard failure.

**4.6 — LAN VIP surface beyond the gateways.**

```bash
curl -sk -o /dev/null -w 'HA .24:8123 -> %{http_code}\n' --max-time 8 http://192.168.55.24:8123
curl -sk -o /dev/null -w 'MA .29:8095 -> %{http_code}\n' --max-time 8 http://192.168.55.29:8095
#   PASS: 200, 200 (measured 2026-12-18).   FAIL: 000 or anything else.
```

**4.7 — Policy enforcement survived (datapath, not API server).**

```bash
# a) enforcement count
for p in $(kubectl get pods -n kube-system -l k8s-app=cilium -o name); do
  kubectl -n kube-system exec "$p" -c cilium-agent -- cilium-dbg endpoint list
done | grep -c 'Enabled'
for n in ci-runner arc-system arc-build; do kubectl get pods -n $n --no-headers; done | wc -l
kubectl get pods -n media -l app.kubernetes.io/name=memory-machine --no-headers | wc -l
#   PASS: enforcement count == /tmp/cilium-enf-before.txt. If it differs, compare the CI-pod count
#   against /tmp/cilium-ci-pods-before.txt (runner scaling moves it legitimately) and the memory-machine
#   count against /tmp/cilium-mm-pods-before.txt (the 02:30 sort Job adds +1). A DROP with UNCHANGED CI and
#   memory-machine counts is a FAIL: agents came up without policy and print "Disabled".
# b) CNP validity
kubectl get cnp -A --no-headers | awk '$4!="True"{print "INVALID: "$0}' ; kubectl get cnp -A --no-headers | wc -l
#   PASS: no INVALID line, count 7.   FAIL: any INVALID line.

# c) The one ingress CNP (fromCIDR) still enforces on its endpoint (1.20.6 policy-CIDR fixes, §1.4).
EPOD=$(kubectl get pods -n monitoring -l app=edot-collector -o jsonpath='{.items[0].metadata.name}')
EIP=$(kubectl get pod -n monitoring "$EPOD" -o jsonpath='{.status.podIP}')
ENODE=$(kubectl get pod -n monitoring "$EPOD" -o jsonpath='{.spec.nodeName}')
AG=$(kubectl get pods -n kube-system -l k8s-app=cilium --field-selector spec.nodeName="$ENODE" -o name)
echo "edot pod=$EPOD ip=$EIP node=$ENODE agent=$AG"
kubectl -n kube-system exec "$AG" -c cilium-agent -- cilium-dbg endpoint list \
  | awk -v ip="$EIP" 'index($0, " " ip " ") {print "edot ingress=" $2; f=1} END {if (!f) print "edot ingress=NOT-FOUND"}'
#   PASS: "edot ingress=Enabled" (pod edot-collector-* exists, label app=edot-collector, 2026-12-18).
#   FAIL: "edot ingress=Disabled" -> the restored endpoint lost its ingress policy; "NOT-FOUND" -> empty
#         pod/IP/agent variable or the endpoint is not managed on that node. Either is a §5 trigger if the
#         §2m baseline PASSed.
```

**4.8 — A FRESH POD GETS NETWORKING, on every node.** The deny rule requires this gate.
Existing pods keep networking from in-kernel BPF state, so every gate above can pass while
`CNI ADD` is broken.

```bash
for N in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do
  kubectl -n default delete pod "cni-canary-$N" --ignore-not-found
  kubectl -n default run "cni-canary-$N" --restart=Never --image=busybox:1.38.0 \
    --overrides="{\"spec\":{\"nodeName\":\"$N\"}}" --command -- sh -c \
    'wget -q -T 5 -O- http://echo-server.default.svc.cluster.local:8080/ >/dev/null && echo CNI_CANARY_OK || echo CNI_CANARY_FAIL'
done
for N in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do
  POD="cni-canary-$N"; echo "===== $N ====="
  kubectl -n default wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$POD" --timeout=120s \
    || { echo "GATE1 FAIL $N"; kubectl -n default describe pod "$POD" | tail -20; }
  IP=$(kubectl -n default get pod "$POD" -o jsonpath='{.status.podIP}')
  case "$IP" in 10.69.*) echo "GATE2 PASS podIP=$IP";; *) echo "GATE2 FAIL podIP='$IP'";; esac
  kubectl -n default logs "$POD" | grep -qx CNI_CANARY_OK && echo "GATE3 PASS" \
    || { echo "GATE3 FAIL"; kubectl -n default logs "$POD"; }
done
for N in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do kubectl -n default delete pod "cni-canary-$N" --ignore-not-found; done
#   PASS: per node "condition met", GATE2 PASS, GATE3 PASS.
#   FAIL: any line containing FAIL. READ THE OUTPUT, NOT THE EXIT CODE (a loop's status is the last
#   iteration's). Gate-1 failure signature: FailedCreatePodSandBox naming cilium-cni; rule out
#   OutOfcpu/OutOfmemory in describe first (nodeName bypasses the scheduler).
```

Objects verified live 2026-12-18 (premises re-run 2026-12-23): nodes `k8s-nuc14-01/02/03`, `svc/echo-server` :8080 in
`default`, 0 netpol / 0 CNP in `default`, and `busybox:1.38.0` cached on all 3 nodes via
`ds/security/falco-log-rotate` (3 ready). The pod CIDR is `10.69.0.0/16` (`cilium-dbg status`
Masquerading line).

**4.9 — The L7 DNS / toFQDNs path works and still ENFORCES, on every node.** The 1.20.6
FQDN-stall fix sits on this path (§1.4), and no other gate exercises it. The canary runs in
`ci-runner`, where CNP `ci-runner-lockdown` allows DNS only for `github.com`,
`registry.npmjs.org` and `**.cluster.local`. Needs CI un-paused (§3.7): with the pod quota at 0 the
canaries are refused.

```bash
for N in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do
  kubectl -n ci-runner delete pod "fqdn-canary-$N" --ignore-not-found
  kubectl -n ci-runner run "fqdn-canary-$N" --restart=Never --image=busybox:1.38.0 \
    --overrides="{\"spec\":{\"nodeName\":\"$N\",\"securityContext\":{\"runAsNonRoot\":true,\"runAsUser\":65534,\"runAsGroup\":65534,\"seccompProfile\":{\"type\":\"RuntimeDefault\"}},\"containers\":[{\"name\":\"fqdn-canary-$N\",\"image\":\"busybox:1.38.0\",\"command\":[\"sh\",\"-c\",\"if nslookup github.com >/dev/null 2>&1; then echo FQDN_ALLOW_OK; else echo FQDN_ALLOW_FAIL; fi; if nslookup example.org >/dev/null 2>&1; then echo FQDN_DENY_FAIL; else echo FQDN_DENY_OK; fi\"],\"securityContext\":{\"allowPrivilegeEscalation\":false,\"capabilities\":{\"drop\":[\"ALL\"]}},\"resources\":{\"requests\":{\"cpu\":\"10m\",\"memory\":\"16Mi\",\"ephemeral-storage\":\"16Mi\"},\"limits\":{\"cpu\":\"100m\",\"memory\":\"32Mi\",\"ephemeral-storage\":\"32Mi\"}}}]}}"
done
for N in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do
  POD="fqdn-canary-$N"; echo "===== $N ====="
  kubectl -n ci-runner wait --for=jsonpath='{.status.phase}'=Succeeded "pod/$POD" --timeout=120s || echo "FQDN GATE0 FAIL $N"
  L=$(kubectl -n ci-runner logs "$POD")
  echo "$L" | grep -qx FQDN_ALLOW_OK && echo "ALLOW PASS" || echo "ALLOW FAIL: $L"
  echo "$L" | grep -qx FQDN_DENY_OK  && echo "DENY PASS"  || echo "DENY FAIL: $L"
done
for N in k8s-nuc14-01 k8s-nuc14-02 k8s-nuc14-03; do kubectl -n ci-runner delete pod "fqdn-canary-$N" --ignore-not-found; done
#   PASS (per node): ALLOW PASS and DENY PASS, and the §2n baseline read the same.
#   FAIL: ALLOW FAIL => DNS proxy not forwarding allowed names on that node.
#         DENY FAIL  => L7 DNS policy NOT ENFORCED on that node (silent security regression).
```

This block ran unchanged in the 1.20.4 window (2026-10-25: baseline and post both
PASS/PASS on 3 nodes). Both markers use `grep -qx`, so empty output fails both. The
`ci-runner` ResourceQuota is shared with The Ninth Banner shards. If a full test run holds
the quota, GATE0 fails at admission (`exceeded quota` in `kubectl get events -n ci-runner`).
That is the §2l operator check, not a CNI fault.

**4.10 — OPERATOR GATE.** Play a stream through Music Assistant and open the Home
Assistant dashboard. Both must work. No cron can perform this check, which is why the plan
is `autonomy_override: human-gated`. Do not close the window without it.

**4.11 — Settle.** Wait 15 minutes. Confirm no new firing alerts compared with the
pre-window set (port-forward Prometheus per CLAUDE.md, filter `Watchdog|InfoInhibitor`).
At the end, re-read §4.2's `increase()` gate and §4.4b. No `CONTROL: alertname` is named:
the repo's PrometheusRules define no Cilium alert. The §4.2 metric CONTROLs are the binding
gates, and 4.11 is a firing-set diff.

---

## 5) Rollback

### 5.1 The honest verdict

`rollback_class: git-revert` is honest, since nothing here is forward-only. Lease names
are identical in both versions. The only first-start mutation is the duplicate service-ID
repair (#49224), which only resolves a pre-existing ID collision. A 1.20.5 agent restores
service IDs from whatever BPF map it finds, so no forward-only state is expected. That
was read from the release note and the PR's file list, not proven by a downgrade test,
so §5.2 re-runs §4.4/§4.5 after any rollback. But the machinery that executes a git revert runs **on the
datapath this plan changes**: all Flux controllers are pod-network. Two things survive a
broken CNI. `kube-apiserver` is hostNetwork on .11/.12/.13 behind the Talos VIP, so
`kubectl`/`helm` from the Mac keep working. Existing pods keep flowing on in-kernel BPF
state, which buys minutes. **When in doubt use §5.3 first and reconcile git after.**

### 5.2 Limb A — regression, Flux healthy, roll NOT started or finished cleanly

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit "$(cat /tmp/cilium-bump-sha.txt)"   # the version bump (+ docs rows) only
git log -1 --format=%s; git show --stat HEAD              # your revert; helmrelease.yaml + helmfile.yaml (+ docs/infrastructure.md)
git push origin main
flux reconcile source git flux-system && flux reconcile ks cilium -n kube-system && flux reconcile hr cilium -n kube-system
```

- **If OnDelete is still on** (§3.4c not yet run): the template goes back to 1.20.5 and
  nothing restarts. Use §5.3b's per-node loop with the image check pointed at
  `aa72499f075ad729`, then run §3.4c.
- **If §3.4c already ran** (RollingUpdate back): the revert rolls agents up to **two at a
  time** (`maxUnavailable: 2`), which is exactly how 1.20.5 landed on 2026-12-01 without
  incident. To keep one-at-a-time anyway, first re-apply §3.4a (a new OnDelete + disableWait
  commit), then revert the bump, loop per node, then run §3.4c again.

Confirm with §4.1 (expect chart 1.20.5, agent `sha256:aa72499f…`, operator
`sha256:c6e7de66…`), §4.3, §4.4, §4.4b with the image needle set to `aa72499f075ad729`,
§4.5, §4.8 and §4.9.

### 5.3 Limb B — break-glass: datapath broken, Flux cannot act (works without Flux)

```bash
cd /Users/mu/code/cberg-home-nextgen        # REQUIRED: helm/flux are mise shims pinned here
flux suspend helmrelease cilium -n kube-system     # else helm-controller re-applies 1.20.6 when it recovers
REV=$(cat /tmp/cilium-rollback-rev.txt)            # recorded in §2q: the DEPLOYED clean 1.20.5 revision (27)
helm history cilium -n kube-system | awk -v r="$REV" '$1==r'
#   MUST show chart cilium-1.20.5. Do NOT pick "the latest cilium-1.20.5 revision": §3.4a creates one
#   rendered with OnDelete, and rolling back to it restarts nothing.
helm rollback cilium "$REV" -n kube-system --wait --timeout 10m
kubectl -n kube-system rollout status ds/cilium --timeout=10m
#   rev 27 is RollingUpdate maxUnavailable 2: agents restart up to two at a time. Acceptable ONLY
#   because this limb is for an already-broken datapath (nothing left to protect).
# prove the datapath is back: §4.3, §4.4 (diff vs /tmp/cilium-lb-before.txt), §4.5, §4.8
git revert --no-edit "$(cat /tmp/cilium-bump-sha.txt)"
test -f /tmp/cilium-od-sha.txt && git revert --no-edit "$(cat /tmp/cilium-od-sha.txt)"   # drop OnDelete+disableWait too
git log -2 --format=%s; git push origin main
flux resume helmrelease cilium -n kube-system     # own line: resume even if the push failed
```

If `/tmp/cilium-rollback-rev.txt` is lost, check the revision you choose:
`helm get manifest cilium -n kube-system --revision <N> | grep -c 'type: OnDelete'` must print
0, and `helm history` must show it as chart cilium-1.20.5. Rev 27 met both on 2026-12-18.

A HelmRelease left suspended is itself an incident, because an unreconciled CNI drifts
silently. If you must stop before `flux resume`, record that in the window close-out.

### 5.3b Rollback DURING the gated roll (OnDelete still on)

Reverting the bump commit with `git revert` changes the template but restarts nothing.
Revert only the bump commit (leave the OnDelete commit), push, and wait for HR Ready. Then
delete the agent pod one node at a time, only on nodes already on 1.20.6, and run
`/tmp/cilium-etcd-gate.sh` before and after each. Use the same loop as §3.4b with
`NEW=aa72499f075ad729`, and keep the per-node STOP as it is. Then run §3.4c. Nodes not yet
rolled need nothing.

### 5.3c What still works when the pod network is degraded

- `kubectl`/`helm` from the Mac (Talos VIP → hostNetwork apiserver; no CoreDNS involved).
- `talosctl` (etcd status, image pull, service restart, reboot as a last resort) against
  node IPs. The etcd gate and image pre-pull never depend on the CNI.
- NOT working: Flux controllers (a pushed revert is not applied, so use §5.3), CoreDNS,
  the FQDN proxy for the ci-runner/arc namespaces, Prometheus (§4.2 reads empty, so judge by
  `cilium-dbg`), and the AdGuard / k8s-gateway VIPs.
- The 1.20.5 images are still in each node's containerd cache (they are running now), so
  a rollback does not wait on the registry.

### 5.4 Cost

A rollback is another full agent roll with the same per-node blips. Pull it for a real
regression: a crash-loop, a dark VIP, §4.4b fresh<15, or a failed §4 gate whose baseline
passed. Never pull it for a transient blip during the roll.

---

## 6) Interference notes

- **CURRENTLY NOT RUNNABLE: etcd gate.** 24.0 leader changes in 24 h on 2026-12-23, limit < 6.
  Cause and evidence in §1.7. Operator decision:
  - (a) **CI pause of at least 24 h** (§3.0). The gate stays as it is and should pass. Cost: no CI
    builds or tests for that time.
  - (b) **Short CI pause (from about 4 h before) and an explicit override of the 24 h count.** §2r and
    the per-node gates in §3.4b then carry the etcd check. `longhorn-priority-class-critical` does it
    this way, because the 24 h count still contains the CI hours before the pause. Measured support:
    0.02 election buckets per hour with CI under 10 MB/s. The premise would then have to be replaced by a
    planner and reviewed; this plan does not do it on its own.
  - (c) Wait for the lasting CI fix (F-2bc6acc6). No date.
  - (d) Merge #760 directly, as with #552: no gates, up to two agents at a time.

  Under (d), run §4.4b/§4.5/§4.8/§4.9 afterwards anyway.
- **Attended + solo, both hard.** `exclusive: true` keeps every other plan out of the slot
  in both directions, and `autonomy_override: human-gated` keeps it out of `nightly`. 95 min fits
  sat-attended (160 usable) and sun-attended (220). First free slot: **sun-attended 2027-01-17**.
- **`flux-oci-chart-sources` Stage 6 touches the same HelmRelease.** It ran
  partially on 2026-12-20 and did not touch cilium (the premise passes). If Stage 6 runs first
  and moves `helmrelease/cilium` to a `chartRef`/OCI source, premise
  `repo-pin-still-1.20.5` fails, because the `version:` line moves or disappears. §3.2 must
  then be re-planned against the new layout. Do not hand-patch the sed.
- **Reciprocity owed.** `talos-linux-1.14.6`, `envoy-gateway-1.10.1` and `otbr-0.4.0` still name the
  retired `cilium-1.20.5`; it should read `cilium-1.20.6`. `exclusive` makes that non-blocking.
- **No dual-announcer window this time.** Lease names are identical in 1.20.5 and 1.20.6.
  A VIP moves only when its holder's agent restarts, so expect one ARP flip per VIP held by
  the rolling node. Long-lived TCP to VIPs (mosquitto .15, HA .24 websockets, MA .29
  streams, Plex .30) may reset once. That is an interruption, not data loss.
- **F-cd8ed75e is NOT bundled.** Lengthening `l2announcements.leaseDuration` /
  `k8sClientRateLimit` is a separate values change, and it needs its own plan and evidence.
  Mixing it into a version bump would make §4.4b unattributable (§3.3).
- **Blip profile otherwise** is the same as 1.20.4. Established flows survive, and new-flow
  setup and policy updates pause for seconds per node. CI pods under the 6 toFQDNs CNPs may
  lose DNS for the restart duration on their node.
- **Step 0 ordering.** Take every §2 baseline after Step 0 settles.
- **Monitoring is the instrument.** §4.2 reads Prometheus over the datapath being changed,
  which is why `kube-prometheus-stack-94.7.1` is in `conflicts_with`.
- **Repo corrections noted (not planned around):**
  - (1) `docs/infrastructure.md` still says Cilium v1.20.4 in 4 rows, two patches stale.
    §3.2 fixes it and claims F-bbedd327.
  - (2) The brief for this plan said the docs "list cilium 1.20.5 as a bootstrap chart".
    They list 1.20.4. The 1.20.5 pin lives only in `kubernetes/bootstrap/apps/helmfile.yaml`.
  - (3) `kubernetes/bootstrap/talos/` pins no cilium version. The CNI is installed by the
    helmfile seed only.
