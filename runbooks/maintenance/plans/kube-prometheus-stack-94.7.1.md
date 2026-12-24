---
plan_id: kube-prometheus-stack-94.7.1
component: kube-prometheus-stack
pr: 678                           # "feat(container): update kube-prometheus-stack ( 94.4.0 → 94.7.1 )", branch
                                  # renovate/kube-prometheus-stack-94.x, OPEN, 3/3 checks green (`gh pr view 678` 2026-12-22);
                                  # Renovate still offers 94.7.1 as the newest 94.x, so NO retarget. The MAJOR sibling PR #735
                                  # (now 94.4.0 -> 96.9.1) is NOT this plan: it is stage 2 and needs its own plan (section 1.5).
                                  # PATCH sibling PR #661 (94.4.0 -> 94.4.2) is SUBSUMED by this bump; Renovate should close
                                  # it once 94.7.1 lands. maintenance-plan.py may match #661 and #735 to this plan and list it
                                  # under STALE; that listing is report-only, the target stays 94.7.1.
kind: chart
current: "94.4.0"                 # MEASURED 2026-12-12: HelmRelease monitoring/kube-prometheus-stack pin 94.4.0, history[0]
                                  # 94.4.0 deployed, Ready=True; git pin line 12 of helmrelease.yaml (commit 2fd8db112, #618).
                                  # Operator v0.95.2, Prometheus v3.16.0-distroless, Alertmanager v0.35.1, KSM v2.20.0.
target: "94.7.1"                  # STAGE 1 of 2 (minor line, newest 94.x). oci://ghcr.io/prometheus-community/charts/
                                  # kube-prometheus-stack:94.7.1, `helm pull` 2026-12-12 printed Digest:
                                  # sha256:1b402fdd40635f62e483b7bdbee2003eaa7a8e89269a254d89aae52c22caf61a, appVersion v0.95.2.
                                  # GitHub release kube-prometheus-stack-94.7.1 published 2026-12-10T07:22:58Z, isPrerelease=false.
update_type: minor
risk: low                         # One stateless Deployment (kube-state-metrics) is replaced; Prometheus, Alertmanager,
                                  # operator and node-exporter pod templates / CR specs render IDENTICAL (section 1.3).
                                  # KSM v2.21.0 carries upstream-declared breaking changes; every one was checked against
                                  # this cluster's flags, rules, dashboards and scripts and none applies (section 1.4).
est_duration_min: 40              # 10 pre-checks + 3 commit/push + 5 helm upgrade + 15 settle + 7 verification
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:
    - kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml
    - helmrelease/kube-prometheus-stack
    - deployment/kube-prometheus-stack-kube-state-metrics            # image v2.20.0 -> v2.21.0: the ONLY pod replaced
    - job/kube-prometheus-stack-admission-create                     # hook Job, certgen 1.11.1 -> 1.11.2
    - job/kube-prometheus-stack-admission-patch                      # hook Job, certgen 1.11.1 -> 1.11.2
    - validatingwebhookconfiguration/kube-prometheus-stack-admission # caBundle re-patched by the hook
    - mutatingwebhookconfiguration/kube-prometheus-stack-admission
    - prometheus/kube-prometheus-stack                               # chart label only (spec identical)
    - alertmanager/kube-prometheus-stack                             # chart label only (spec identical)
    - statefulset/prometheus-kube-prometheus-stack                   # chart label only, copied by the operator
    - statefulset/alertmanager-kube-prometheus-stack                 # chart label only
    - deployment/kube-prometheus-stack-operator                      # chart label only
    - daemonset/kube-prometheus-stack-prometheus-node-exporter       # chart label only
    - "30 chart PrometheusRules, 11 chart ServiceMonitors, 28 chart ConfigMaps, 10 CRDs (label change only; CRD schemas identical)"
  shared:
    - monitoring                  # kube_* series (KSM) are read by the gates of many other plans; Prometheus itself is not restarted
    - gateway/envoy
    - flux
    - grafana
    - node-power-thermal
depends_on: []                    # deliberately NOT talos-linux-1.14.6 (section 1.6)
# 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
conflicts_with:
  - alerting-deadman-and-am-ha        # (a) edits the same helmvalues.yaml/HelmRelease/CRs; runs AFTER this plan (its depends_on)
  - authentik-2026.11.0               # (c) kps restarts Prom rules; its 0b alert-inactive + G4/G6 alert gates unjudgeable after
  - flux-oci-chart-sources            # (c) kps re-applies rules/KSM under its etcd gate 2(0); its 1.00 rule 5 forbids kps in slot
  - helm-drift-detection              # (a) both touch prometheus/kube-prometheus-stack (its P2 3.2.0 re-applies it)
  - etcd-timeouts-5000-500            # (b) restarts etcd on all CP nodes -> helm-controller restart; kps pre-check 3 refuses
  - flux-reconciler-impersonation     # (b) rewires/restarts helm+kustomize-controller that apply kps; (c) pre-check 3
  - longhorn-1.13.0                   # (b) storage swap under Prom TSDB/AM volumes; (c) G4/G6 unjudgeable during re-attach
  - longhorn-priority-class-critical  # (a) edits prometheus/alertmanager CR spec kps re-applies; (b) re-attaches all volumes
  - mealie-3.32.0                     # (c) KSM replaced = source of its 4.6 CONTROL kube_pod_status_ready; its pre-check 2.1
  # 2026-12-24: dead ref pgvector-fleet-1.0.0 pruned (executed nightly 2026-12-23, retired ef5e87b6d)
  - talos-linux-1.14.6                # (b) node roll + etcd bump; (c) 24h Prom lookback, never same day (section 1.6)
  - redis-fleet-8.12.2                # (c) KSM replaced = source of its section-4 GATING CONTROL (9 ready pods)
  # 2026-12-17: dead ref superset-0.23.1 pruned (executed nightly 2026-12-17, retired 5202c3e84)
exclusive: true                   # The deny rule's own wording: "Apply it deliberately, in its own slot, when no plan is
                                  # mid-flight." Also covers plans not written yet.
security_ref: F-679e160b          # a security finding exists on the CURRENT kube-state-metrics image (detail in the DB only).
                                  # Whether v2.21.0 clears it is re-measured by the next sweep's image scan, not asserted here.
capability_change: false          # same Prometheus/Alertmanager/operator binaries, same rules, same dashboards, same scrape config.
                                  # KSM v2.21.0 adds metric families and removes some labels on metrics nothing here reads
                                  # (section 1.4); no new route, permission, API or exposure.
rollback_class: git-revert        # nothing forward-only: CRD schemas identical, KSM is stateless, no data directory touched
finding_refs: [F-ec382720, F-679e160b]   # `policy-cli.py finding list --grep kube-prometheus` / `--grep kube-state-metrics`
                                         # F-ec382720 (version, PLAN lane; live title 2026-12-14 "kube-prometheus-stack:
                                         # chart 94.4.0 → 94.7.1 (minor)", no longer "94.4.0 -> 94.6.0") and
                                         # F-679e160b (security, KSM v2.20.0 image). F-fc936789 is a plan-template finding about
                                         # alert-gate keys (honoured in section 4, G6), not something this plan answers.
status: vetted    # HUMAN-GATED: needs an operator GO before Saturday 2026-12-26 09:00
review: ready-for-go@2026-12-24   # plan-reviewer 2026-12-24: needs-fix with 2 text fixes, applied verbatim (G6 triage, dead ref); 15/15 premises PASS
window: "sat-attended:2026-12-26"   # exclusive; released on the 2026-12-22 re-plan, re-assigned after the review. Earlier note: SUGGESTED slot after
                 # review: sat-attended:2026-12-26 again (section 6). exclusive: true -> alone in the slot; 40/160 min.
                 # Attended with an operator GO: derived class is HUMAN-GATED (matches no pre-approved class).
premises:
  - id: helmrelease-still-pinned-94.4.0
    why: "`current:` claims 94.4.0. If the live pin already moved the work is done or mid-flight; prints the actual pin on failure."
    run: kubectl get helmrelease -n monitoring kube-prometheus-stack -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "94.4.0"
  - id: git-pin-still-94.4.0
    why: "The sed in section 3 matches this exact line; 0 means the file moved under the plan (for example PR #678 or #735 was merged)."
    run: "grep -c '^      version: 94.4.0$' kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml"
    expect_exact: "1"
  - id: values-unchanged-since-render
    why: >-
      Section 1.3 render diff was RE-taken 2026-12-22 with helmvalues.yaml at ac1df5ab1 (Frigate ServiceMonitor selector and
      path; the only values commit since ee6e1c58c). A later values commit could add an image override or flag that
      changes what restarts (for example a Prometheus version pin); then the render claims are stale: re-plan.
    run: git log -1 --format=%h -- kubernetes/apps/monitoring/kube-prometheus-stack/app/helmvalues.yaml
    expect_exact: "ac1df5ab1"
  - id: kqe-loaded-exactly-once
    why: >-
      ee6e1c58c disables the chart's stock KubeQuotaExceeded and re-declares it in ci-runner-alerts.yaml; G5b asserts the
      rule is still loaded exactly ONCE after the chart bump (94.7.1 dropping the disable key would load it twice). It must
      read 1 now or that gate cannot fail. Measured 2026-12-16 ~08:40 CET and again 2026-12-22: 1 (group kubernetes-resources.overrides, file
      monitoring-ci-runner-alerts-*, health ok, inactive); the same read for the nonexistent name KubeQuotaExceededX
      printed 0 (negative control: the count is not constant).
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules?rule_name%5B%5D=KubeQuotaExceeded' | grep -o -F '"name":"KubeQuotaExceeded"' | wc -l
    expect_exact: "1"
  - id: helmrelease-is-ready
    why: Never start from a HelmRelease that is already failing; a pre-existing Ready=False would be blamed on this bump.
    run: kubectl get helmrelease -n monitoring kube-prometheus-stack -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: chart-label-still-94.4.0
    why: "Gate G2 asserts this label reads 94.7.1 afterwards; it must read 94.4.0 now or that gate cannot fail."
    run: kubectl get prometheus -n monitoring kube-prometheus-stack -o jsonpath='{.metadata.labels.chart}'
    expect_exact: "kube-prometheus-stack-94.4.0"
  - id: ksm-image-still-v2.20.0
    why: "Gate G3 asserts the KSM pod runs v2.21.0 afterwards; it must run v2.20.0 now or that gate cannot fail."
    run: kubectl get deploy -n monitoring kube-prometheus-stack-kube-state-metrics -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.20.0"
  - id: ksm-node-label-series-present
    why: >-
      Gate G3 asserts that kube_pod_init_container_resource_requests carries NO node label afterwards (v2.21.0 removes it).
      It must carry one now, or that gate cannot fail. Measured count 118 on 2026-12-12, 82 on 2026-12-22; an empty result prints 0.
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(kube_pod_init_container_resource_requests%7Bnode!%3D%22%22%7D)' | grep -c -F '"result":[{'
    expect_exact: "1"
  - id: no-node-roll-in-flight
    why: >-
      Section 1.6: never while the Talos roll is mid-flight. Counts DISTINCT node osImage strings; a half-done roll prints 2.
      Measured 1 on 2026-12-22 (all three Talos v1.14.1). Empty kubectl output prints 0 and fails.
    run: kubectl get nodes -o jsonpath='{range .items[*]}{.status.nodeInfo.osImage}{"\n"}{end}' | sort -u | wc -l
    expect_exact: "1"
  - id: three-nodes-ready
    why: A NotReady node means something else is in flight. Measured 3.
    run: kubectl get nodes --no-headers | grep -c ' Ready '
    expect_exact: "3"
  - id: no-node-cordoned
    why: A cordon means a node roll or drain is still in flight. Measured 0.
    run: kubectl get nodes --no-headers | grep -c SchedulingDisabled
    expect_exact: "0"
  - id: rules-are-loaded-before-we-start
    why: >-
      Never touch the instrument while it is already not evaluating rules. Measured 654 rules
      (155 groups, 103 files) on 2026-12-22. The awk coercion makes an empty result fail closed (RULES_LOW).
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=sum(prometheus_rule_group_rules)' | sed -E 's/.*"value":\[[0-9.]+,"([0-9]+).*/\1/' | awk '{print ($1+0<500)?"RULES_LOW":"RULES_OK"}'
    expect_exact: "RULES_OK"
  - id: watchdog-control-is-firing
    why: >-
      Positive control for every "no new alert" statement in section 4: the always-firing Watchdog must be visible,
      otherwise an empty alert list proves nothing. Measured count 1 on 2026-12-12.
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(ALERTS%7Balertname%3D%22Watchdog%22%2Calertstate%3D%22firing%22%7D)' | grep -c -F ',"1"]'
    expect_exact: "1"
  - id: grafana-preinstall-still-disabled
    why: >-
      This chart does not deploy Grafana (grafana.enabled false; separate HelmRelease monitoring/grafana), but gate G7 reads
      the Grafana datasource-plugin count, and any Grafana restart in the window drops bundled plugins unless this is set.
    run: kubectl get deploy -n monitoring grafana -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="GF_PLUGINS_PREINSTALL_DISABLED")].value}'
    expect_exact: "true"
  - id: all-monitoring-pods-settled
    why: A pod already CrashLooping or Pending in monitoring (left by Step 0) would confuse every gate. Measured 0.
    run: kubectl get pods -n monitoring --no-headers | grep -c -v -e Running -e Completed
    expect_exact: "0"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/monitoring.md
  - docs/sops/maintenance-windows.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-22"            # first written 2026-12-12; re-planned in place 2026-12-16 (values ee6e1c58c) and
                                   # 2026-12-22 (values ac1df5ab1), both after premise-fail values-unchanged-since-render
---

# kube-prometheus-stack chart 94.4.0 -> 94.7.1 (stage 1 of 2)

> Successor of the superseded `kube-prometheus-stack-94.5.0` (target drifted twice; round-2 review asked for a fresh
> render covering KSM/Prometheus/Alertmanager restarts and for the absence-gate G8 to be replaced). Fresh plan, fresh
> render, fresh release-note read. Renovate offers two hops: PR #678 (94.x minor, **this plan**) and PR #735 (96.9.1,
> two majors, **stage 2, separate plan**, section 1.5).

## 1) Summary & why held

### 1.1 Why it is held

Policy, not a detected breaking change in the chart. `runbooks/auto-update-policy.yaml` carries the time-boxed deny
rule `match: "*kube-prometheus-stack*"` (no `max:`, so patch, minor and major are all blocked; verified 2026-12-12 with
`auto-update.policy_rule()` for both `kube-prometheus-stack` and the OCI URL: BLOCKED, lane `plan`). Reason: *"the
Prometheus stack is the shared verification instrument of the pending maintenance plans; an unattended Step 0 bump would
restart it mid-run and blind their gates. Apply it deliberately, in its own slot, when no plan is mid-flight."* So
`coverage.py` would NOT treat this as a safe Step 0 update; a plan is required. This plan does not edit the deny rule.

There IS, however, an upstream breaking-change signal inside the hop: the kube-state-metrics subchart moves the KSM
image to v2.21.0, whose release notes open with "This release contains breaking changes" (section 1.4).

### 1.2 Target choice: stage 94.7.1 now, 96.x later

**Relation to PR #735 (re-checked 2026-12-22):** 94.7.1 stays the target; it is the small first step that replaces only
KSM, and 96.9.1 (rendered from 94.7.1 with the current values) then brings no further KSM image change.

| Hop | What restarts (rendered with our values, section 1.3) | Upstream breaking notes |
|---|---|---|
| 94.4.0 -> **94.7.1** | **kube-state-metrics only** (v2.20.0 -> v2.21.0) + the two admission hook Jobs | KSM v2.21.0 (section 1.4) |
| 94.7.1 -> 96.9.1 (rendered 2026-12-22) | **Prometheus** (v3.16.0 -> v3.17.0, the shared instrument, StatefulSet with TSDB on Longhorn), **Alertmanager** (v0.35.1 -> v0.35.1-distroless) and the **operator** (v0.95.2 -> v0.96.0, with schema changes in several CRDs); also 4 chart PrometheusRules and 19 dashboard ConfigMaps change | 95.x: grafana subchart 15.0.0 (sidecar credential change; inert here, `grafana.enabled: false`). 96.x: "enables the `distroless` variant of the `alertmanager` image by default" (UPGRADE.md) |

Staging is chosen because the two hops have different blast radii. Stage 1 never restarts Prometheus or Alertmanager, so
the instrument every other plan reads keeps its TSDB head, its rule `for:` timers and its Alertmanager silences/state.
Stage 2 restarts both and moves the operator and its CRDs; the Prometheus v3.17.0 and operator v0.96.0 release notes were
NOT read for this plan and belong to the stage-2 plan. Landing 94.7.1 first shrinks PR #735 to a pure
94.7.1 -> 96.x diff (Renovate rebases it).

### 1.3 Render evidence (first measured 2026-12-12, RE-RENDERED 2026-12-22 with the current values)

**Re-plan 2026-12-22.** The premise `values-unchanged-since-render` failed: `ee6e1c58c` -> `ac1df5ab1`. That commit
(2026-12-20, "scrape Frigate metrics again and alert on dead camera streams") is the only one touching
`helmvalues.yaml` since. It changes two fields of the `frigate` ServiceMonitor (selector label `app.kubernetes.io/name`,
path `/api/metrics`) and adds the standalone `frigate-alerts.yaml`. The live ConfigMap
`monitoring/kube-prometheus-stack-values` equals the file at HEAD (only a trailing newline differs). Two other commits
since then added standalone rule files outside the chart values: `f0c210a81` (`searxng-alerts.yaml`) and `4fc8b9f46`
(`node-network-alerts.yaml`).

Re-render 2026-12-22: `helm pull` printed the same digests (`sha256:e7ca07e1...` for 94.4.0, `sha256:1b402fdd...` for
94.7.1); helm v4.3.2, server v1.36.0, `--include-crds`; all exit 0 with identical kind/name sets. Object-by-object
compare with the label/sha stripping described below:

| Compare | Differing objects |
|---|---|
| 94.4.0 @ee6e1c58c values vs 94.4.0 @ac1df5ab1 values | 1: `ServiceMonitor/frigate`, selector and path (already live) |
| 94.7.1 @ee6e1c58c vs 94.7.1 @ac1df5ab1 | 1: the same ServiceMonitor change |
| **94.4.0 @ac1df5ab1 vs 94.7.1 @ac1df5ab1 (this plan)** | **3: KSM Deployment image v2.20.0 -> v2.21.0; admission-create / -patch Jobs certgen 1.11.1 -> 1.11.2** |
| 94.4.0 @ee6e1c58c vs 94.7.1 @ee6e1c58c (previous baseline) | the same 3 |

Conclusion: the Frigate change does not alter what this plan restarts. The chart hop changes no CRD schema, chart
PrometheusRule, ServiceMonitor or dashboard; Prometheus, Alertmanager, operator and node-exporter specs are identical.

**Earlier values change, still relevant to G5b.** `ee6e1c58c` (2026-12-15) set `defaultRules.disabled.KubeQuotaExceeded`
and re-declared the rule in `ci-runner-alerts.yaml` (group `kubernetes-resources.overrides`). `KubeQuotaExceeded` renders
0 times in both the 94.4.0 and the 94.7.1 output (re-checked 2026-12-22), so 94.7.1 honours the key. The re-declared rule
reads `kube_resourcequota` from KSM (section 6, alert re-keying). Original 2026-12-12 evidence follows.

Pulled `oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack` 94.4.0 (digest
`sha256:e7ca07e1...`), 94.7.1 (`sha256:1b402fdd...`) and 96.2.1 (`sha256:72ab66b5...`). Rendered each with
`helm template kube-prometheus-stack <chart> -n monitoring -f <values.yaml key of helmvalues.yaml @ 9c78ae847>
--kube-version v1.36.0 --include-crds` (helm v4.3.2, live server v1.36.0). All three render without error to 119
objects (123 when the ServiceMonitor `List` is expanded) with the same kind/name set. Object-by-object comparison after stripping only the `chart`,
`app.kubernetes.io/version` and `helm.sh/chart` labels and the hex `kube-prometheus/<sha>` source comment:

94.4.0 -> 94.7.1, the complete set of differing objects:

- `Deployment/kube-prometheus-stack-kube-state-metrics`: `image: registry.k8s.io/kube-state-metrics/kube-state-metrics:v2.20.0` -> `:v2.21.0`. Args unchanged.
- `Job/kube-prometheus-stack-admission-create` and `-patch`: `ghcr.io/jkroepke/kube-webhook-certgen:1.11.1` -> `1.11.2`.

Everything else (10 CRD schemas, 30 PrometheusRules, 11 ServiceMonitors, 28 dashboard ConfigMaps, the operator
Deployment, the node-exporter DaemonSet, the `Prometheus` and `Alertmanager` CR specs) is identical. Subchart metadata:
kube-state-metrics 9.1.0 -> 9.2.0, grafana 14.7.0 -> 14.9.0 (inert: `grafana.enabled: false`; the running Grafana is
the separate HelmRelease `monitoring/grafana` and is NOT changed), node-exporter 6.0.0 unchanged. Chart release notes in
the hop: 94.5.0 kubernetes-mixin digest; 94.6.0 and 94.7.0 "dependency non-major updates" (94.7.0 = helm-charts PR 7716:
grafana 14.8.0 -> 14.9.0, kube-state-metrics 9.1.1 -> 9.2.0); 94.7.1 "Fix typo in kube-scheduler resource relabelings"
(PR 7708) which renders no ServiceMonitor difference with our values.

94.7.1 -> 96.x (stage 2): see the table in section 1.2, re-rendered 2026-12-22 against 96.9.1.

**Expected runtime effect of this plan:** pre-upgrade hook Job, label patches on ~105 objects, the KSM Deployment rolls
(RollingUpdate, maxSurge 25% at replicas 1 = surge one new pod first, so KSM series continue through the switch), the
post-upgrade hook re-patches the webhook `caBundle`. **Prometheus, Alertmanager, operator and node-exporter pods are not
expected to restart** (derived from the render; G3b measures it).

### 1.4 KSM v2.21.0 breaking changes, checked against this cluster

Release v2.21.0 (published 2026-12-09T17:06:20Z, not a prerelease). Its notes list, as `[CHANGE]`:

1. *"The deprecated `custom_resource_config_file` key has been removed from the `--config` options file ... unknown
   keys ... are rejected."* -> We pass no `--config` (rendered args: `--port=8080`, `--resources=...`,
   `--metric-labels-allowlist=deployments=[*],persistentvolumeclaims=[*],pods=[*]`). Not applicable.
2. *"Command line options are now validated at startup ... an `--auto-gomemlimit-ratio` outside (0, 1], a negative
   `--object-limit`, a `--shard`/`--total-shards` combination that matches no objects, and `--node` combined with
   resources other than pods ... Malformed `--metric-labels-allowlist` ... values such as `pods=[app` are rejected."*
   -> We set none of the first four; our allowlist is three well-formed `kind=[*]` entries. Expected not to trip; if
   it does, KSM exits at start and G3 prints a CrashLoop/0-series failure within minutes (rollback is a revert).
3. *"Fail scrapes with 503 until auto-sharding is configured"* -> auto-sharding is off (KSM renders as a Deployment,
   not a StatefulSet). Not applicable.
4. Label removals on experimental/other metrics: `kube_pod_resourceclaim_info` label renames; `namespace` removed from
   admission-webhook-configuration / admission-policy metrics; `node` removed from
   `kube_pod_init_container_resource_{requests,limits}`; `uid` restricted to `kube_serviceaccount_info`. ->
   `grep -rn` over `kubernetes/ runbooks/ docs/` (`*.yaml *.json *.py *.sh`, plans excluded) for
   `kube_pod_resourceclaim`, `kube_(validating|mutating)webhookconfiguration`, `kube_validatingadmissionpolic`,
   `kube_pod_init_container_resource_(requests|limits)`, `kube_serviceaccount`, `kube_cronjob_next_schedule`: **0
   hits** (re-run 2026-12-22 on HEAD: still 0; the new override rule reads `kube_resourcequota`, which v2.21.0
   does not change). The rendered 94.7.1 chart (rules + dashboards) references none of these metrics either (re-checked
   on the 2026-12-22 render: 0 matches). G3 uses the
   `node`-label removal as its proof that the new binary is the one being scraped.
5. *"Parse CronJob schedules like `robfig/cron`"* -> only affects `kube_cronjob_next_schedule_time`, read by nothing
   here (same grep).

New metric families appear (DRA, ClusterTrustBundle, VolumeAttributesClass, `kube_job_status_failure_reason`,
`kube_replicaset_status_available_replicas`); additive, slightly more series. G3 uses
`kube_replicaset_status_available_replicas` as the positive proof of v2.21.0.

**Pre-existing condition to know about (not caused by this plan):** KSM is restarted now and then by its own liveness
probe. The pod seen on 2026-12-12 had 16 restarts since 2026-11-10 (`/livez`, exit code 2) during the etcd stall period.
The current pod (`kube-prometheus-stack-kube-state-metrics-7b6ccf5b96-smnqg`, node k8s-nuc14-01, since 2026-12-18) has
one restart, 2026-12-21T15:42Z, exit code 2; an event about 50 minutes before the 2026-12-22 measurement still says
`Liveness probe failed: HTTP probe failed with statuscode: 503`. The etcd reading is much better (lease 5xx over 6 h: 24,
was 1,257 on 2026-12-12). The new pod may inherit the same churn; G3 handles that explicitly.

### 1.5 Stage 2 (not this plan)

96.x (PR #735, 96.9.1 as of 2026-12-22) needs its own plan, `depends_on: [kube-prometheus-stack-94.7.1]`, with the Prometheus v3.17.0 and operator v0.96.0 release notes read,
a check of the CRD schema changes,
a TSDB-safe restart procedure (PVC `prometheus-kube-prometheus-stack-db-prometheus-kube-prometheus-stack-0`, PV
`prometheus-tsdb`), an Alertmanager restart gate (silences/notification log survive on its own volume or not), and the
24 h Talos-lookback rule of section 1.6 as a hard constraint (there a Prometheus restart is certain, not hypothetical).

### 1.6 Relative to the Talos roll

`talos-linux-1.14.6` is `blocked` with no window (all three nodes still `Talos (v1.14.1)`). This plan is not chained
behind it. Constraints: never on the same calendar day as the roll and never while a roll is mid-flight (premises
`no-node-roll-in-flight`, `three-nodes-ready`, `no-node-cordoned`; both plans are `exclusive`). Because Prometheus is
not restarted, the 24 h lookback of the roll's gates is not perturbed; if G3b nevertheless reports a Prometheus restart,
keep at least 24 h between that restart and the roll's window start.

## 2) Pre-checks

Run from the repo root on the Mac, after Step 0 of the window has finished its own health gate. All read-only.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export SCR=${TMPDIR:-/tmp}/kps9471-window-$(date +%Y%m%d); mkdir -p "$SCR"
.venv/bin/python3 runbooks/plan-premises.py kube-prometheus-stack-94.7.1 --require-premises   # every premise PASS, no REFUSED
```

1. **Target still exists and is still the plan's target** (network checks live here, not in premises):
   ```bash
   gh pr view 678 --json state,title -q '.state+" "+.title'
   # expect: OPEN feat(container): update kube-prometheus-stack ( 94.4.0 → 94.7.1 )
   helm show chart oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 94.7.1 | grep -E '^(version|appVersion):'
   # expect: appVersion: v0.95.2 / version: 94.7.1
   helm show values oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 94.7.1 | grep -c 'kube-state-metrics'
   # expect: a number > 0 (sanity: the chart pulled)
   ```
   If PR #678 has been retargeted to a 94.x newer than 94.7.1, stop and re-plan in place (keep this plan_id). A newer
   96.x/97.x on PR #735 does not affect this plan. Run helm from the repo root (mise shim refuses it elsewhere).
2. **Sequencing against the Talos roll** (section 1.6):
   ```bash
   grep -E '^(status|window):' runbooks/maintenance/plans/talos-linux-1.14.6.md
   ```
   Stop if `window:` names today or tomorrow.
3. **Nothing else in flight, helm-controller stable:**
   ```bash
   flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
   flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
   kubectl get pods -n flux-system -l app=helm-controller -o 'custom-columns=N:.metadata.name,R:.status.containerStatuses[0].restartCount,LAST:.status.containerStatuses[0].lastState.terminated.finishedAt' --no-headers
   ```
   Only header lines from the two `flux get`. For helm-controller: record `R`; **stop if `LAST` is within the last 60
   minutes** (a controller that just lost its leader lease is the one failure mode that can strand this upgrade in
   `pending-upgrade`). Measured 2026-12-22: restartCount 0, `LAST` `<none>`
   (which passes).
4. **etcd reading (recorded, not a hard gate; see section 6 for why):**
   ```bash
   P='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1'
   kubectl get --raw "$P/query?query=sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%2Ccode%3D~%225..%22%7D%5B6h%5D))" | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print('lease5xx_6h', r[0]['value'][1] if r else 'EMPTY')"
   ```
   Paste the value into the window record. 1,257 on 2026-12-12 16:00Z, 24 on 2026-12-22 02:50Z.
5. **Write the two helper scripts.** Dry-run 2026-12-12 against the live cluster: `snap.py` printed `SNAPSHOT_OK`;
   `cmp.py before before kube-prometheus-stack-94.7.1 v2.21.0 v2.20.0` printed `COMPARE_FAIL` with 7 lines (G2 chart
   label, G3 pod image, G3 restarts, G3 self-report, G3 v2.21-only metric, G3 node label, G6 Alertmanager refresh), and
   on doctored snapshots: a clean v2.21.0 result printed `COMPARE_PASS`; a crash-looping KSM (restarts 3, not Ready,
   `up`=0, no `kube_pod_info`) printed four G3 failures. Every gate was seen failing.
   **Re-run 2026-12-22 03:50 CET, both scripts extracted unchanged from this file** (live, read-only): `snap.py` printed
   `SNAPSHOT_OK`; `cmp.py before before ...` printed `COMPARE_FAIL` with the same 7 lines (G2, G3 x5, G6 Alertmanager
   refresh). Doctored from that live baseline: v2.21.0-clean -> `COMPARE_PASS`; `kqe_rules 2` -> `G5 rules 654 -> 655` +
   `G5b KubeQuotaExceeded loaded 2 times ...`; Frigate scrape pool removed -> three G4 lines including `G4 scrape pools
   LOST ['serviceMonitor/monitoring/frigate/0']`; `frigate-alerts` rule file dropped -> four G5 lines including `G5 loaded
   rule files 102 != PrometheusRule objects 103`; `firing + FrigateMetricsMissing` -> `G6 NEW firing alerts
   ['FrigateMetricsMissing']`. Seen failing on 2026-12-16: Watchdog removed -> `G6 Watchdog NOT firing`; `kqe_rules 0` ->
   three G5 lines + `G5b ... loaded 0 times`.

```bash
cat > "$SCR/snap.py" <<'PY'
import json, subprocess, sys, urllib.parse
P = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy"
A = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-alertmanager:9093/proxy"
def raw(p): return json.loads(subprocess.check_output(["kubectl", "get", "--raw", p], text=True))
def kj(*a): return json.loads(subprocess.check_output(["kubectl", "get", *a, "-o", "json"], text=True))
def q(expr):
    r = raw(P + "/api/v1/query?query=" + urllib.parse.quote(expr, safe=""))["data"]["result"]
    return -1 if not r else int(float(r[0]["value"][1]))
t = raw(P + "/api/v1/targets?state=active")["data"]["activeTargets"]
g = raw(P + "/api/v1/rules")["data"]["groups"]
r = [x for y in g for x in y["rules"]]
pods = kj("pods", "-n", "monitoring")["items"]
keep = ("prometheus-kube-prometheus-stack-", "alertmanager-kube-prometheus-stack-", "kube-prometheus-stack-", "grafana-")
ksm = [p for p in pods if p["metadata"]["name"].startswith("kube-prometheus-stack-kube-state-metrics-")]
wd = raw(A + "/api/v2/alerts?filter=alertname%3D%22Watchdog%22")
KC = 'kube_pod_container_info{namespace="monitoring",container="kube-state-metrics",image=~".*:%s"}'
s = {
  "targets_total": len(t), "targets_up": sum(1 for x in t if x["health"] == "up"),
  "pools": sorted(set(x["scrapePool"] for x in t)),
  "down_pools": sorted(set(x["scrapePool"] for x in t if x["health"] != "up")),
  "rule_groups": len(g), "rules": len(r), "rule_files": len(set(y["file"] for y in g)),
  "rules_not_ok": sorted(x["name"] for x in r if x["health"] != "ok"),
  "kqe_rules": sum(1 for x in r if x["name"] == "KubeQuotaExceeded"),
  "firing": sorted(set(x["name"] for x in r if x.get("state") == "firing")),
  "prometheusrule_objects": len(kj("prometheusrule", "-A")["items"]),
  "pod_uids": {p["metadata"]["name"]: p["metadata"]["uid"] for p in pods if p["metadata"]["name"].startswith(keep)},
  "ksm_pods": [[p["metadata"]["name"], p["spec"]["containers"][0]["image"], sum(c["restartCount"] for c in p["status"].get("containerStatuses", [])),
                all(c.get("ready") for c in p["status"].get("containerStatuses", [{}]))] for p in ksm],
  "ksm_series_v2_20": q("count(" + KC % "v2.20.0" + ")"),
  "ksm_series_v2_21": q("count(" + KC % "v2.21.0" + ")"),
  "ksm_new_metric": q("count(kube_replicaset_status_available_replicas)"),
  "ksm_init_node_label": q('count(kube_pod_init_container_resource_requests{node!=""})'),
  "ksm_pod_info": q("count(kube_pod_info)"),
  "ksm_node_info": q("count(kube_node_info)"),
  "ksm_up": q('sum(up{job="kube-state-metrics"})'),
  "am_watchdog": len(wd), "am_watchdog_updated": wd[0]["updatedAt"] if wd else None,
  "grafana_ds_plugins": q('count(grafana_plugin_build_info{plugin_type="datasource"})'),
  "dash_cms": len(kj("cm", "-n", "monitoring", "-l", "grafana_dashboard")["items"]),
  "cr_chart_label": kj("prometheus", "-n", "monitoring", "kube-prometheus-stack")["metadata"]["labels"].get("chart"),
  "sts_chart_label": kj("sts", "-n", "monitoring", "prometheus-kube-prometheus-stack")["metadata"]["labels"].get("chart"),
}
for k in ("targets_total", "rule_groups", "rules", "prometheusrule_objects"):
    if s[k] <= 0: sys.exit("SNAPSHOT_EMPTY " + k)
json.dump(s, open(sys.argv[1], "w"), indent=1, sort_keys=True)
print("SNAPSHOT_OK", {k: s[k] for k in ("targets_total", "targets_up", "rule_groups", "rules", "rule_files", "prometheusrule_objects",
      "ksm_pods", "ksm_series_v2_20", "ksm_series_v2_21", "ksm_new_metric", "ksm_init_node_label", "ksm_pod_info", "ksm_node_info",
      "ksm_up", "am_watchdog", "grafana_ds_plugins", "dash_cms", "cr_chart_label", "kqe_rules")})
PY
cat > "$SCR/cmp.py" <<'PY'
import json, sys
b, a = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
want, ksm_tag, old_tag = sys.argv[3], sys.argv[4], sys.argv[5]
fwd = ksm_tag == "v2.21.0"
bad = []
def chk(ok, msg):
    if not ok: bad.append(msg)
chk(a["cr_chart_label"] == want and a["sts_chart_label"] == want, f"G2 chart label CR={a['cr_chart_label']} STS={a['sts_chart_label']} want {want}")
kp = a["ksm_pods"]
chk(len(kp) == 1 and kp[0][1].endswith(":" + ksm_tag) and kp[0][3], f"G3 KSM pod set {kp} (want exactly one Ready pod on :{ksm_tag})")
chk(all(p[2] == 0 for p in kp), f"G3 KSM restarts {[(p[0], p[2]) for p in kp]} (want 0)")
cur = a["ksm_series_v2_21"] if fwd else a["ksm_series_v2_20"]
old = a["ksm_series_v2_20"] if fwd else a["ksm_series_v2_21"]
chk(cur == 1 and old == -1, f"G3 KSM self-report: series on {ksm_tag}={cur} (want 1), on {old_tag}={old} (want none)")
if fwd:
    chk(a["ksm_new_metric"] > 0, f"G3 v2.21-only metric kube_replicaset_status_available_replicas count={a['ksm_new_metric']} (want >0)")
    chk(a["ksm_init_node_label"] == -1, f"G3 node label still on kube_pod_init_container_resource_requests count={a['ksm_init_node_label']} (want none)")
else:
    chk(a["ksm_new_metric"] == -1, f"G3 v2.21-only metric still present count={a['ksm_new_metric']} (want none after rollback)")
    chk(a["ksm_init_node_label"] > 0, f"G3 node label series count={a['ksm_init_node_label']} (want >0 after rollback)")
chk(a["ksm_up"] == 1, f"G3 up{{job=kube-state-metrics}} sum={a['ksm_up']} (want 1)")
chk(a["ksm_node_info"] == 3, f"G3 kube_node_info count={a['ksm_node_info']} (want 3)")
chk(a["ksm_pod_info"] >= 0.95 * b["ksm_pod_info"], f"G3 kube_pod_info {b['ksm_pod_info']} -> {a['ksm_pod_info']} (want >= 95%)")
chk(a["targets_total"] >= b["targets_total"], f"G4 targets_total {b['targets_total']} -> {a['targets_total']}")
chk(a["targets_up"] >= b["targets_up"], f"G4 targets_up {b['targets_up']} -> {a['targets_up']}")
chk(not set(b["pools"]) - set(a["pools"]), f"G4 scrape pools LOST {sorted(set(b['pools']) - set(a['pools']))}")
chk(not set(a["down_pools"]) - set(b["down_pools"]), f"G4 NEW down pools {sorted(set(a['down_pools']) - set(b['down_pools']))}")
for k in ("rule_groups", "rules", "rule_files", "prometheusrule_objects"):
    chk(a[k] == b[k], f"G5 {k} {b[k]} -> {a[k]}")
chk(a["rule_files"] == a["prometheusrule_objects"], f"G5 loaded rule files {a['rule_files']} != PrometheusRule objects {a['prometheusrule_objects']}")
chk(not a["rules_not_ok"], f"G5 rules not ok {a['rules_not_ok'][:10]}")
chk(a["kqe_rules"] == 1, f"G5b KubeQuotaExceeded loaded {a['kqe_rules']} times (want exactly 1: the ci-runner-alerts override)")
chk("Watchdog" in a["firing"], "G6 Watchdog NOT firing (positive control lost)")
chk(a["am_watchdog"] >= 1 and (a["am_watchdog_updated"] or "") > (b["am_watchdog_updated"] or ""), f"G6 Alertmanager Watchdog not refreshed: {b['am_watchdog_updated']} -> {a['am_watchdog_updated']}")
new = sorted(set(a["firing"]) - set(b["firing"]))
chk(not new, f"G6 NEW firing alerts {new}")
for k in ("grafana_ds_plugins", "dash_cms"):
    chk(a[k] == b[k], f"G7 {k} {b[k]} -> {a[k]}")
moved = sorted(n for n, u in b["pod_uids"].items() if a["pod_uids"].get(n) != u)
other = [n for n in moved if not n.startswith("kube-prometheus-stack-kube-state-metrics-")]
print("PODS_REPLACED", moved if moved else "none")
print("NON_KSM_PODS_REPLACED", other if other else "none")
print("COMPARE_FAIL" if bad else "COMPARE_PASS")
for m in bad: print("  -", m)
sys.exit(1 if bad else 0)
PY
cat > "$SCR/newalerts.py" <<'PY'
import json, subprocess, sys
P = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules?type=alert"
b, a = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
new = sorted(set(a["firing"]) - set(b["firing"]))
g = json.loads(subprocess.check_output(["kubectl", "get", "--raw", P], text=True))["data"]["groups"]
print("NEW_ALERTS", new if new else "none")
for x in (r for y in g for r in y["rules"] if r["name"] in new):
    at = sorted(z["activeAt"] for z in x.get("alerts", []))
    print("-", x["name"], "| state", x["state"], "| activeAt", at[0] if at else "none", "| expr", " ".join(x["query"].split()))
PY
```

6. **Webhook probe manifests** (used by G8; a server-side dry run persists nothing):

```bash
cat > "$SCR/bad-rule.yaml" <<'Y'
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: kps-webhook-probe
  namespace: monitoring
  labels:
    release: kube-prometheus-stack
spec:
  groups:
    - name: kps-webhook-probe
      rules:
        - alert: KpsWebhookProbe
          expr: sum(up{job="x"}
Y
sed 's/sum(up{job="x"}$/sum(up{job="x"})/' "$SCR/bad-rule.yaml" > "$SCR/good-rule.yaml"
kubectl create --dry-run=server -f "$SCR/bad-rule.yaml" 2>&1 | grep -c -i 'could not parse expression'   # expect 1
kubectl create --dry-run=server -f "$SCR/good-rule.yaml" 2>&1 | grep -c 'created (server dry run)'        # expect 1
```
   Measured 2026-12-12: the bad rule is rejected with `... "KpsWebhookProbe": could not parse expression: 1:16: parse
   error: unclosed left parenthesis` (the CRD schema cannot parse PromQL; this is the operator's
   `prometheusrulevalidate.monitoring.coreos.com` webhook), the good one prints `created (server dry run)`, and
   `kubectl get prometheusrule -n monitoring kps-webhook-probe` stays NotFound. Both must print `1` before the change.

7. **Record the baseline:**
   ```bash
   python3 "$SCR/snap.py" "$SCR/before.json"
   ```
   Must print `SNAPSHOT_OK`, **and `before.json` must read `ksm_new_metric -1`** (gate G3c can only fail if the v2.21-only
   metric is absent before the change; if it is already present, the old binary is no longer what runs: stop and look).
   Reference values 2026-12-22 03:50 CET (same `snap.py`, read-only): `targets_total 123`, `targets_up 123`,
   `rule_groups 155`, `rules 654`, `rule_files 103` = `prometheusrule_objects 103`, `kqe_rules 1`, KSM on `:v2.20.0`
   (restarts 1, Ready), `ksm_series_v2_20 1`, `ksm_series_v2_21 -1`, `ksm_new_metric -1`, `ksm_init_node_label 82`,
   `ksm_pod_info 371`, `ksm_node_info 3`, `ksm_up 1`, `am_watchdog 1`, `grafana_ds_plugins 14`, `dash_cms 36`,
   `cr_chart_label kube-prometheus-stack-94.4.0`; no down pools; `rules_not_ok` empty. `pools` contains
   `serviceMonitor/monitoring/frigate/0` (new since ac1df5ab1). Firing: Watchdog, VoiceShowWrongBuild,
   LonghornVolumeSnapshotChainNotPruned, ICloudBackupAuthRequired, ICloudBackupSyncStalled(+Critical),
   ICloudDriveSyncStalled(+Critical); none of them reads a `kube_*` series.
   Change since 2026-12-16 (122 targets / 151 groups / 641 rules / 100 files): the net +1 target includes Frigate; the three rule
   files are `frigate-alerts` (1 group, 2 rules), `searxng-alerts` (2 groups, 8 rules) and `node-network-alerts` (1 group,
   3 rules). `ksm_init_node_label` and `ksm_pod_info` move with pod churn. The gates compare against `before.json` taken in the window, not against these numbers; a baseline far
   from them (for example fewer than 140 rule groups) is a reason to stop and look first.

## 3) Steps

Re-export SCR (section 2) and F (step 3.1) in every new shell.

All cluster changes are GitOps. No `flux reconcile`, no `helm upgrade`, no `kubectl apply/delete` in the happy path.

1. **Edit the pin.** BSD sed dry-tested 2026-12-12 and 2026-12-22 on a scratch copy of `helmrelease.yaml`; `diff` printed exactly
   `12c12` / `<       version: 94.4.0` / `>       version: 94.7.1`.
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   F=kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml
   sed -i '' 's/^\(      version: \)94\.4\.0$/\194.7.1/' "$F"
   git diff -U0 -- "$F" | grep '^[-+] '      # expect exactly:  -      version: 94.4.0   /   +      version: 94.7.1
   ```
   An empty `git diff` means the pin was not 94.4.0: stop.
2. **Commit only that file and verify the subject** (shared worktree; in a shell that has NOT sourced the sweep DSN):
   ```bash
   printf 'chore(monitoring): kube-prometheus-stack 94.4.0 -> 94.7.1 (plan kube-prometheus-stack-94.7.1)\n' > "$SCR/msg.txt"
   git commit --only "$F" -F "$SCR/msg.txt"
   git log -1 --format=%s
   git show --stat HEAD | tail -3
   date -u +%Y-%m-%dT%H:%M:%SZ > "$SCR/commit-time.txt"
   ```
   The subject must be the one above and the stat must list only `helmrelease.yaml`; otherwise amend before pushing.
3. **Push:** `git push origin main`. The Flux webhook reconciles and helm-controller upgrades the release. Do not
   force-reconcile unless the HelmRelease still shows 94.4.0 after 5 minutes. PR #678 closes itself once Renovate sees
   the pin on main; PR #735 rebases to 94.7.1 -> 96.x (leave it open for stage 2).
4. **Watch the upgrade** (about 2 to 5 minutes):
   ```bash
   for i in $(seq 1 30); do kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'; sleep 10; done
   kubectl get pods -n monitoring -l app.kubernetes.io/name=kube-state-metrics -o wide
   ```
   Done when it prints `94.7.1 deployed True` and exactly one KSM pod is Running. A KSM pod in `CrashLoopBackOff` here
   is the section 1.4 item 2 failure: read `kubectl logs -n monitoring <pod>` for the rejected flag, then go to section 5.
5. **Settle 15 minutes**, then section 4. Do not run `runbooks/health-check.sh` during the upgrade.

## 4) Verification

Re-export SCR (section 2) and F (step 3.1) in every new shell.

```bash
python3 "$SCR/snap.py" "$SCR/after.json"
python3 "$SCR/cmp.py" "$SCR/before.json" "$SCR/after.json" kube-prometheus-stack-94.7.1 v2.21.0 v2.20.0
```

PASS = G1 **and** G8 **and** either `COMPARE_PASS` (exit 0), or `COMPARE_FAIL` whose ONLY line is `G6 NEW firing alerts [...]`
with every listed alert accepted by the G6 triage below. Each gate, what it reads, and what its failure prints:

- **G1 Helm release (floor).**
  `kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}'`
  must print `94.7.1 deployed True`. A failed upgrade prints `94.7.1 failed False`, or `94.4.0 deployed False` after
  helm-controller's own remediation (`upgrade.remediation.retries: 3`).
- **G2 CONTENTS ASSERTION: the new chart was applied and the operator reconciled it** — measured by the `chart` label
  on `prometheus/kube-prometheus-stack` (written by Helm) and on `statefulset/prometheus-kube-prometheus-stack` (copied
  by the operator), compared to `kube-prometheus-stack-94.7.1`. Both read `...-94.4.0` today (premise
  `chart-label-still-94.4.0`). A stuck operator leaves the StatefulSet at 94.4.0 while the HelmRelease reads Ready.
  Failure prints `G2 chart label CR=... STS=... want ...`.
- **G3 CONTENTS ASSERTION: the new kube-state-metrics binary is the one Prometheus ingests** — measured through the
  instrument itself, not through the Deployment spec:
  (a) exactly one KSM pod, Ready, image `:v2.21.0`, restartCount 0;
  (b) KSM's own `kube_pod_container_info{namespace="monitoring",container="kube-state-metrics"}` reports image
  `:v2.21.0` and no longer `:v2.20.0` (the old pod's series go stale when its target disappears);
  (c) `count(kube_replicaset_status_available_replicas) > 0` — a metric that only exists from v2.21.0 (pre-check 7
  proves it is absent today: `ksm_new_metric -1`; deliberately not a premise, because `--controls` correctly reports a
  metric that does not exist yet as nonexistent);
  (d) `count(kube_pod_init_container_resource_requests{node!=""})` is empty — v2.21.0 removes that label (82 series
  carried it on 2026-12-22, premise `ksm-node-label-series-present`);
  (e) `sum(up{job="kube-state-metrics"}) == 1`, `count(kube_node_info) == 3`, `count(kube_pod_info)` at least 95% of
  baseline (371 on 2026-12-22).
  Failure lines start with `G3`, for example `G3 KSM self-report: series on v2.21.0=-1 (want 1), on v2.20.0=1` (old
  binary still scraped) or `G3 up{job=kube-state-metrics} sum=0` (new pod not serving).
  **Restart churn caveat:** the current KSM pod is occasionally restarted by its liveness probe (section 1.4). If
  the ONLY failing line is `G3 KSM restarts [(..., 1)]` and `kubectl get events -n monitoring --field-selector
  involvedObject.name=<new pod>` shows `failed liveness probe` (not `Back-off restarting failed container` and not a
  start-up error in `kubectl logs --previous`), re-run section 4 once after 15 minutes; 2 or more restarts in the
  settle window, or any restart with a start-up error, is a FAIL.
  CONTROL: metric kube_pod_container_info — KSM's self-reported image tag, baseline `:v2.20.0` count 1
- **G3b Non-KSM pods replaced (measurement).** `NON_KSM_PODS_REPLACED none` is the expected line. If it lists
  `prometheus-kube-prometheus-stack-0` or `alertmanager-kube-prometheus-stack-0`, section 1.3's expectation was wrong:
  wait a further 20 minutes (rule `for:` windows up to 15 m), re-run section 4, report the restart time in the window
  record, and apply section 1.6's 24 h distance to the Talos roll from that restart. Not a rollback trigger by itself.
- **G4 Scrape targets, hard numbers.** `targets_total` and `targets_up` not below `before.json` (123 / 123 on
  2026-12-22), no scrape pool lost, no pool newly down. The pool check also covers the repaired Frigate ServiceMonitor
  (`serviceMonitor/monitoring/frigate/0`). Failure prints for example `G4 targets_up 123 -> 121` or
  `G4 scrape pools LOST [...]`. Read from `/api/v1/targets`, not from HelmRelease status.
  CONTROL: metric up — active targets and their health, compared to the in-window baseline
- **G5 CONTENTS ASSERTION: every PrometheusRule object is a loaded rule file and nothing was dropped** — measured by
  `/api/v1/rules` (groups, rules, distinct files) compared to `before.json` (155 / 654 / 103 on 2026-12-22) and by
  `rule_files == prometheusrule_objects` (103 = 103). A PrometheusRule that lost its `release` label disappears from
  `/api/v1/rules` while its object still exists, which prints `G5 loaded rule files 102 != PrometheusRule objects 103`.
  `rules_not_ok` must be empty.
  CONTROL: metric prometheus_rule_group_rules — premise floor (654 on 2026-12-22); the gate itself reads `/api/v1/rules`
- **G5b CONTENTS ASSERTION: the ee6e1c58c override survives the chart bump** — `KubeQuotaExceeded` is loaded exactly
  once (`kqe_rules == 1`, the `ci-runner-alerts` copy). Guards against 94.7.1 ignoring `defaultRules.disabled.KubeQuotaExceeded`
  (the stock rule would come back next to the override, re-introducing the ci-runner farm-quota false page) and against
  the override being dropped. The render shows 94.7.1 honours the key; this gate measures it in Prometheus. Failure prints
  `G5b KubeQuotaExceeded loaded 2 times ...` (and `G5 rules 654 -> 655`) or `... loaded 0 times`. Seen failing on doctored
  snapshots (pre-check 5); premise `kqe-loaded-exactly-once` proves it reads 1 before the change, and the same read for a
  nonexistent rule name prints 0 (negative control).
  CONTROL: metric prometheus_rule_group_rules — rule-name read of `/api/v1/rules`, 1 at baseline
- **G6 Alerts, with a control.** No alertname firing that was not firing in `before.json`, AND `Watchdog` still firing
  in Prometheus, AND Alertmanager holds a Watchdog alert whose `updatedAt` is newer than the baseline's (proves the
  Prometheus -> Alertmanager path delivered after the change). **Keyed by alertname on purpose** (F-fc936789): the KSM
  pod move changes the `instance` label of every `kube_*` series, so an instance-keyed comparison would report every
  pre-existing KSM-derived alert as "new". Failures print `G6 NEW firing alerts [...]`, `G6 Watchdog NOT firing ...`,
  `G6 Alertmanager Watchdog not refreshed: ...`. A new firing alert is triaged, not waved through. Run
  `python3 "$SCR/newalerts.py" "$SCR/before.json" "$SCR/after.json"`; it prints each new alert's state, `activeAt` and `expr`.
  Accept an alert only if BOTH hold: (i) its `expr` reads no `kube_*`, `prometheus_*` or `alertmanager_*` series and no
  `up`/`absent()` of a target in this stack, OR its `activeAt` is earlier than `$SCR/commit-time.txt`; (ii) the outside
  cause is named in the window record. `InfoInhibitor` is accepted if the info-severity alert behind it is accepted.
  Anything else is a G6 FAIL. Expect this: replayed over 2026-12-19..24 with no change running, a new alertname appeared
  within 30 minutes in 23% of start times and was still there at the 10-minute re-run in 17%. The etcd alerts
  (`EtcdLeaseRenewalErrorsHigh`, `etcdHighNumberOfLeaderChanges`) are plausible here and read no series of this stack. The two Frigate rules (both `critical`) read Frigate's own metrics,
  not KSM: if one fires, check the Frigate pod and G4's Frigate pool first.
  CONTROL: metric ALERTS — the always-firing Watchdog series (chart rule group `general.rules`, shipped by the chart, so
  it is not in the repo-manifest alert oracle of `plan-premises.py --controls`; premise `watchdog-control-is-firing`
  proves it live) must be firing in Prometheus and present and refreshed in Alertmanager
- **G7 Grafana untouched.** `grafana_ds_plugins` equals the baseline (14) and `dash_cms` equals the baseline (36 on 2026-12-22).
  Failure prints `G7 grafana_ds_plugins 14 -> <lower>`.
  CONTROL: metric grafana_plugin_build_info — `count(...{plugin_type="datasource"})` equals the baseline
- **G8 CONTENTS ASSERTION: the admission webhook still validates after the hook re-patched its CA** (replaces the
  superseded plan's absence check). Both webhooks are `failurePolicy: Ignore`, so a broken CA bundle does not block
  anything; it silently lets invalid rules through. The positive probe:
  ```bash
  kubectl create --dry-run=server -f "$SCR/bad-rule.yaml" 2>&1 | grep -c -i 'could not parse expression'   # must print 1
  kubectl create --dry-run=server -f "$SCR/good-rule.yaml" 2>&1 | grep -c 'created (server dry run)'        # must print 1
  kubectl get validatingwebhookconfiguration kube-prometheus-stack-admission -o jsonpath='{.webhooks[0].clientConfig.caBundle}' | wc -c   # > 0 (756 today)
  ```
  A webhook that is unreachable or has a wrong CA is skipped under `Ignore`, the bad rule is then accepted, and the
  first line prints `0` (its output becomes `created (server dry run)`). Nothing is persisted by either dry run.

Do not accept "HelmRelease Ready" as the result: on its own it is G1, the floor.

## 5) Rollback

Re-export SCR (section 2) and F (step 3.1) in every new shell.

Nothing in this change is forward-only: CRD schemas are identical, KSM is stateless (no PVC), no data directory or
schema changes, Prometheus and Alertmanager are not restarted. The rollback is a plain revert and is symmetric.

1. Trigger: `COMPARE_FAIL` on G2, G3 (beyond the single-liveness-restart caveat), G4, G5, G5b, G7, a G6 Watchdog line, or a
   G6 new alert that the section 4 triage does NOT accept, or G8 printing `0`,
   still present after one re-run 10 minutes later; or G1 not `94.7.1 deployed True` 15 minutes after the push; or a
   KSM CrashLoopBackOff in step 3.4 (do not wait 15 minutes for that one).
2. Revert and push (separate calls; verify the subject):
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   git log -1 --format='%H %s' -- kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml   # must be this plan's commit
   git revert --no-edit <that sha>
   git log -1 --format=%s        # Revert "chore(monitoring): kube-prometheus-stack 94.4.0 -> 94.7.1 ..."
   git push origin main
   ```
3. If helm-controller already rolled the release back by itself (G1 printed `94.4.0 ... False`), the revert is still
   required: without it the HelmRelease keeps retrying 94.7.1.
4. Confirm the cluster is back (after a 10-minute settle; the rolled-back KSM pod is a NEW pod, so restarts read 0):
   ```bash
   kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # 94.4.0 deployed True
   python3 "$SCR/snap.py" "$SCR/rollback.json"
   python3 "$SCR/cmp.py" "$SCR/before.json" "$SCR/rollback.json" kube-prometheus-stack-94.4.0 v2.20.0 v2.21.0   # COMPARE_PASS
   ```
   A `G6 NEW firing alerts` line here is triaged with `newalerts.py before.json rollback.json` under the same rule.
   In rollback mode `cmp.py` asserts the reverse: KSM self-reports `:v2.20.0`, the v2.21-only metric is gone and the
   `node` label series are back.
5. If the HelmRelease stays `False` after the revert (exhausted remediation), the SOP's manual path applies:
   `flux reconcile helmrelease kube-prometheus-stack -n monitoring --force`, delegated to cberg-agent, then step 4
   again. Record the outcome against F-ec382720 instead of closing it.

## 6) Interference notes

- **Shared instrument, lightly perturbed.** Prometheus and Alertmanager keep running; only the `kube_*` series source
  (KSM) is replaced. Every plan in `conflicts_with` reads Prometheus or touches `monitoring`; `exclusive: true` keeps
  this plan alone in its slot as the deny rule demands. Step 0 still runs first in the window; wait for its health gate
  before pre-check 7 so the baseline is taken on a settled cluster.
- **Alert re-keying side effect.** Any `kube_*`-based alert that is firing at the time re-keys onto the new KSM pod's
  `instance` label: the old instance resolves and the new one goes through its `for:` again, which can produce one
  resolved+re-fired Telegram pair per such alert. On 2026-12-22 none of the eight firing alerts reads a `kube_*`
  series, so none is expected. The `KubeQuotaExceeded` override (ee6e1c58c) reads `kube_resourcequota` but aggregates
  `max without (instance, job, type)` / `max by (cluster, namespace, resourcequota)`, so it does not double-count during
  the surge overlap of old and new KSM pod. The rules added since read KSM too: `searxng-alerts` (pod readiness summed,
  `== 0`) and `NicLinkWatchdogNotReady` / `NicLinkWatchdogAbsent` (`for:` 15 m / 30 m); a brief overlap of two KSM pods
  cannot make either fire falsely. The Frigate rules read no `kube_*` series.
- **coredns-1.50.10 (repo correction, not edited here):** its `conflicts_with` entry for this plan says "restarts
  Prometheus". The render (section 1.3, re-taken 2026-12-22) shows this plan replaces only the KSM pod; Prometheus is
  not restarted. Its `kube_*`-based gates are still perturbed by the KSM swap, so the entry may stand on that ground,
  but its stated reason is wrong.
- **Window suggestion (the scheduler assigns, after review):** `sat-attended:2026-12-26`, the slot this plan held until the
  2026-12-22 re-plan; no other plan is stamped there. It needs a `ready-for-go` review and an operator GO before Saturday.
  Reasons to keep it: `alerting-deadman-and-am-ha` waits for this plan (`depends_on`), `helm-drift-detection`
  (sun-attended:2027-01-10) then takes its baseline on 94.7.1, and the deny rule is up for its 2026-12-31 revisit. Not
  `sun-attended:2026-12-27` (longhorn-priority-class-critical, exclusive). If Saturday is missed: a later attended slot
  without a plan from `conflicts_with`; `sat-attended:2027-01-02` holds mealie-3.32.0, which is one.
- **etcd stall (context 2026-12-12, eased by 2026-12-22) and why it is not a hard gate here.** `flux-oci-chart-sources` carries a hard etcd
  gate because it edits `cluster-meta` and rolls six releases. This plan is one HelmRelease upgrade of a few minutes
  whose only exposure to an etcd stall is a helm-controller leader loss mid-upgrade; pre-check 3 refuses to start within
  60 minutes of a helm-controller restart (0 restarts on the current pod, 2026-12-22), and
  HelmRelease upgrades have kept completing under the same condition (e.g. `ci-runner/the-ninth-banner-browser-runners`
  deployed 2026-12-12T10:14Z). Do NOT copy the flux-oci hard gate here: on 2026-12-24 each member showed about 50 leader changes in 24 h
(its limit is 6), so it would be unreachable, while helm-controller stayed at 0 restarts. Pre-check 3 is the gate. The KSM restart re-lists all
  watched resources once; the current KSM pod already does this whenever its liveness probe restarts it.
- **Reciprocity (re-measured 2026-12-22 over every open plan's frontmatter):** no open plan names a superseded kps plan in
  `conflicts_with` any more. `cilium-1.20.6` and `coredns-1.50.10` list this plan without being listed here; the scheduler
  reads the field in both directions and this plan is `exclusive`, so nothing is uncovered.
- **alerting-deadman-and-am-ha** edits the same `helmvalues.yaml` and depends on this plan. If its values commit landed
  first, premise `values-unchanged-since-render` would fail here, by design.
- **Talos roll:** section 1.6. Not the same day; not while mid-flight.
- **PR #735 (96.x)** must not be merged before this plan runs (it would break premises `helmrelease-still-pinned-94.4.0`
  and `git-pin-still-94.4.0`). The deny rule keeps it out of Step 0.
- **Deny rule untouched.** `*kube-prometheus-stack*` stays in `runbooks/auto-update-policy.yaml`; stage 2 needs its own
  plan or the rule's 2026-12-31 revisit.
- **Grafana** is a separate HelmRelease and is not changed; the grafana subchart bump inside this chart is inert
  (`grafana.enabled: false`). `GF_PLUGINS_PREINSTALL_DISABLED=true` is guarded only so an unrelated Grafana restart in
  the window cannot read as a G7 failure of this plan.
- **No node reboot, no Home Assistant restart, no storage operation, no Secret change.** The stack's Longhorn volumes
  (Prometheus TSDB, Alertmanager) stay attached; KSM has no volume. No `ha-voice-link` gate is required.
