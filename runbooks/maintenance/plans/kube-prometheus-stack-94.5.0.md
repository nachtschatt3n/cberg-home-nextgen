---
plan_id: kube-prometheus-stack-94.5.0
component: kube-prometheus-stack
pr: 678                           # "feat(container): update kube-prometheus-stack ( 94.4.0 -> 94.6.0 )", branch
                                  # renovate/kube-prometheus-stack-94.x, MERGEABLE (measured 2026-12-09; Renovate retargeted it
                                  # from 94.5.0 after 94.6.0 shipped). Sibling PR #661 (94.4.0 -> 94.4.2, the "now_target 94.4.2"
                                  # stale row) is a subset of this hop and must NOT be landed separately (section 6).
kind: chart
current: "94.4.0"                 # MEASURED 2026-12-09 (unchanged since 2026-12-08): HelmRelease monitoring/kube-prometheus-stack pin 94.4.0, Helm revision 52
                                  # deployed 2026-12-01T18:49:08Z (commit 2fd8db112). Operator v0.95.2, Prometheus v3.16.0-distroless,
                                  # Alertmanager v0.35.1, kube-state-metrics v2.20.0, node-exporter v1.13.1-distroless.
target: "94.6.0"                  # RE-PLANNED 2026-12-09 from 94.5.0 (refiner code minor-or-major-drift; plan_id kept per
                                  # plans/README.md). oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack:94.6.0, pulled
                                  # 2026-12-09, `helm pull` printed Digest: sha256:73d0bdc6a8c033025d652164b3da25cb8f0bc72c8fa35b632c11bf0a59cb184c,
                                  # chart appVersion v0.95.2 (unchanged). Channel confirmed by hand (coverage.py has no channel oracle
                                  # for charts, so it always prints CHANNEL UNRESOLVED): GitHub release kube-prometheus-stack-94.6.0
                                  # published 2026-12-08T15:51:41Z, isPrerelease=false, isDraft=false; `helm show chart` without
                                  # --version resolves 94.6.0, i.e. it is the newest published version.
update_type: minor
risk: low                         # Rendered with the repo values against both charts: no pod template, no CR spec, no rule, no
                                  # ServiceMonitor, no dashboard and no CRD changes (section 1.3). The hold is a POLICY hold on the
                                  # shared instrument, not a detected breaking change. Low is the measured answer, not a courtesy.
est_duration_min: 40              # unchanged by the re-target (same render shape). 10 pre-checks + 3 commit/push + 5 helm upgrade + 15 settle + 7 verification
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:
    - kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml
    - helmrelease/kube-prometheus-stack
    - prometheus/kube-prometheus-stack
    - alertmanager/kube-prometheus-stack
    - statefulset/prometheus-kube-prometheus-stack
    - statefulset/alertmanager-kube-prometheus-stack
    - deployment/kube-prometheus-stack-operator
    - deployment/kube-prometheus-stack-kube-state-metrics
    - daemonset/kube-prometheus-stack-prometheus-node-exporter
    - job/kube-prometheus-stack-admission-create
    - job/kube-prometheus-stack-admission-patch
    - validatingwebhookconfiguration/kube-prometheus-stack-admission
    - mutatingwebhookconfiguration/kube-prometheus-stack-admission
    - "30 chart PrometheusRules, 11 chart ServiceMonitors, 28 chart ConfigMaps (label change only)"
  shared:
    - monitoring                  # the verification instrument of every other plan
depends_on: []                    # deliberately NOT talos-linux-1.14.6 (section 1.4)
conflicts_with:                   # Built 2026-12-08, re-derived 2026-12-09 from every non-terminal plan whose body reads Prometheus or whose touches name
  # 2026-12-14 final scheduler: pruned dead ref (plan file gone, executed 2026-12-13): mcpo-0.0.22
                                  # `monitoring`. Reciprocity is NOT in place: those plans still name the superseded
                                  # kube-prometheus-stack-93.3.0 (section 6); `exclusive: true` below is what actually protects the slot.
  - talos-linux-1.14.6            # EXCLUSIVE node roll; reads Prometheus for its gates with a 24 h lookback
  - talos-power-tuning-ab
  - longhorn-1.13.0
  - cilium-1.20.5
  - coredns-1.50.5
  - etcd-timeouts-5000-500
  - flux-oci-chart-sources        # re-sources every HelmRelease including this one (sun-attended:2026-12-13)
  - flux-reconciler-impersonation
  - flux-fleet-0.63.0
  - flux-fleet-0.63.1
  - flux-fleet-0.64.0
  - helm-drift-detection
  - envoy-proxy-config-distroless-v1.40.0
  - envoy-proxy-config-distroless-v1.40.2
  - external-dns-1.24.0
  - adguard-home-1.0.0
  - anythingllm-1.20
  - authentik-2026.11.0
  - dashcast-1.6.64
  - descheduler-0.37.0
  - frigate-reolink-go2rtc-flv
  - home-assistant-2026.11.3
  - intel-fleet-0.37.2
  - intel-fleet-0.37.3
  - mealie-3.32.0
  - nextcloud-mcp-0.202.1
  - nextcloud-mcp-0.206.0
  - nextcloud-mcp-0.211.1
  - nextcloud-mcp-0.213.2
  - nextcloud-mcp-0.218.0
  - nocodb-2026.10.1
  - otbr-0.4.0
  - otbr-0.5.0
  - otbr-thread-rcp-recovery
  - paperclip-26.04
  - paperless-ngx-fleet-3.5.0
  - phonon-tts-0.8.1
  - plex-1.43.6.11212
  - postgres-fleet-18.7-bookworm
  - postgres-fleet-19.0
  # - redis-fleet-8.12.1 (RESOLVED 2026-12-12: executed now:2026-12-12 + retired 5977fefab; dead ref removed)
  - restic-fleet-0.20.0
  - tube-archivist-0.6.1
  - flux-fleet-0.64.1             # added 2026-12-09: takes a Prometheus baseline for the flux_* instrument (its section 2 f)
  - penpot-cache-9.2              # added 2026-12-09: its section 4 reads kube-state-metrics
exclusive: true                   # "in its own slot, when no plan is mid-flight" is the deny rule's own wording. Also covers plans
                                  # not written yet and the missing reciprocal conflicts_with on the other side.
security_ref: null
capability_change: false          # same binaries, same rules, same dashboards; only chart labels and one hook-job image move
rollback_class: git-revert        # nothing forward-only: CRD directory byte-identical between the two charts, no data-dir change
finding_refs: [F-ec382720]        # `policy-cli.py finding list --grep kube-prometheus-stack` 2026-12-09: still the only row
                                  # (title still reads "94.4.0 -> 94.5.0"; if the version section mints a 94.6.0 row, add its id here)
status: superseded   # 2026-12-12 final scheduler: OBSOLETE (round-2 review needs-fix) - target 94.6.0 drifted (PR #678 now 94.4.0->94.7.1, PR #735 96.2.1); nothing applied (live 94.4.0); re-plan from a fresh render (KSM/Prometheus/Alertmanager restarts) and replace absence gate G8
window: null
premises:
  - id: helmrelease-still-pinned-94.4.0
    why: "`current:` claims 94.4.0. If the live pin already moved the work is done or mid-flight; prints the actual pin on failure."
    run: kubectl get helmrelease -n monitoring kube-prometheus-stack -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "94.4.0"
  - id: git-pin-still-94.4.0
    why: "The sed in section 3 matches this exact line; 0 means the file moved under the plan (for example PR #661 was merged)."
    run: "grep -c '^      version: 94.4.0$' kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml"
    expect_exact: "1"
  - id: helmrelease-is-ready
    why: Never start from a HelmRelease that is already failing; a pre-existing Ready=False would be blamed on this bump.
    run: kubectl get helmrelease -n monitoring kube-prometheus-stack -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: chart-label-still-94.4.0
    why: "Section 4 gate G2 asserts this label reads 94.6.0 afterwards; it must read 94.4.0 now or that gate cannot fail."
    run: kubectl get prometheus -n monitoring kube-prometheus-stack -o jsonpath='{.metadata.labels.chart}'
    expect_exact: "kube-prometheus-stack-94.4.0"
  - id: no-node-roll-in-flight
    why: >-
      The sequencing rule of section 1.4: never while the Talos roll is mid-flight. Counts DISTINCT node osImage strings; a
      half-done roll prints 2. Measured 1 on 2026-12-08 (all three v1.14.1). Passes before the roll and after it, by design.
      Empty kubectl output prints 0 and fails.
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
  - id: every-prometheusrule-carries-the-release-label
    why: >-
      A PrometheusRule without release=kube-prometheus-stack is silently never loaded (live ruleSelector matchLabels). Counts
      the objects that do NOT carry it. Measured 0 of 99. Gate G5 proves loading from /api/v1/rules; this is only the floor.
    run: kubectl get prometheusrule -A -l 'release!=kube-prometheus-stack' --no-headers | wc -l
    expect_exact: "0"
  - id: rules-are-loaded-before-we-start
    why: >-
      Never touch the instrument while it is already not evaluating rules. Measured sum(prometheus_rule_group_rules)=631
      (149 groups) on 2026-12-08 and 634 (149 groups) on 2026-12-09. The awk coercion makes an empty result fail closed (RULES_LOW).
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=sum(prometheus_rule_group_rules)' | sed -E 's/.*"value":\[[0-9.]+,"([0-9]+).*/\1/' | awk '{print ($1+0<500)?"RULES_LOW":"RULES_OK"}'
    expect_exact: "RULES_OK"
  - id: watchdog-control-is-firing
    why: >-
      Positive control for every "no new alert" statement in section 4: the always-firing Watchdog must be visible, otherwise
      an empty alert list proves nothing. Measured count 1 on 2026-12-08.
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(ALERTS%7Balertname%3D%22Watchdog%22%2Calertstate%3D%22firing%22%7D)' | grep -c -F ',"1"]'
    expect_exact: "1"
  - id: grafana-preinstall-still-disabled
    why: >-
      This chart does not deploy Grafana (grafana.enabled false; separate HelmRelease monitoring/grafana), but any Grafana
      restart in the same window drops the bundled datasource plugins unless this variable is set. Measured `true`.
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
generated: "2026-12-09"            # re-planned in place from the 2026-12-08 94.5.0 draft
---

# kube-prometheus-stack chart 94.4.0 -> 94.6.0

> **Re-planned in place 2026-12-09** (plan_id `kube-prometheus-stack-94.5.0` kept on purpose: window stamps, the
> go/no-go issue and `finding_refs` resolve by it; `target:` is authoritative). The 2026-12-08 draft targeted 94.5.0;
> upstream shipped 94.6.0 the same afternoon and Renovate retargeted PR #678. Release notes for the new hop re-read,
> both charts re-pulled and re-rendered, every section 2 pre-check and premise re-run live (12/12 PASS).

## 1) Summary & why held

### 1.1 Why it is held

Not a detected breaking change. `runbooks/auto-update-policy.yaml` carries a time-boxed deny rule
`match: "*kube-prometheus-stack*"` (added 2026-11-02, revisit by 2026-12-31): *"the Prometheus stack is the shared
verification instrument of the pending maintenance plans; an unattended Step 0 bump would restart it mid-run and blind
their gates. Apply it deliberately, in its own slot, when no plan is mid-flight."* The rule's own comment adds
"Plans are not affected". So this plan's job is sequencing, and the change itself turned out to be close to a no-op.

### 1.2 Target evidence (measured 2026-12-09)

- Live: HelmRelease `monitoring/kube-prometheus-stack` pin `94.4.0`, Helm revision 52, `deployed`, Ready=True. Git pin
  line 12 of `helmrelease.yaml` reads `      version: 94.4.0`.
- `helm pull oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 94.6.0` succeeded, digest in the
  frontmatter. Chart source in this repo is the OCI HelmRepository `flux-system/prometheus-community`.
- **Stable channel, resolved by hand.** This chart has no beta channel; prereleases would be flagged on the GitHub
  release. `gh release view kube-prometheus-stack-94.6.0 -R prometheus-community/helm-charts` reads
  `isPrerelease=false isDraft=false`, published 2026-12-08T15:51:41Z, and `helm show chart` with no `--version`
  resolves `version: 94.6.0`. 94.6.0 is the newest release; nothing newer existed at 2026-12-09 ~12:45 CET.
- Renovate PR #678 is open, MERGEABLE, titled `( 94.4.0 → 94.6.0 )`. The `now_target 94.4.2` that maintenance-plan.py
  shows is PR #661 on the 94.4.x patch branch, a strict subset of this hop, not the newest stable.

### 1.3 What the bump actually changes

Upstream release notes, read for every version in the hop:

- 94.4.1 and 94.4.2: "Update kube-prometheus-stack dependency non-major updates" (helm-charts PR 7685, 7690).
- 94.5.0: "Update https://github.com/kubernetes-monitoring/kubernetes-mixin digest to b293ea0" (helm-charts PR 7694).
- 94.6.0 (new in this re-plan): "Update kube-prometheus-stack dependency non-major updates" (helm-charts PR 7709). The
  PR body lists exactly two updates: the grafana subchart `14.7.1 -> 14.8.0` (whose only change is "Update
  docker.io/grafana/grafana Docker tag to v13.4.0") and the kubernetes-mixin digest `b293ea0 -> a819073`. Files touched:
  `Chart.yaml`, the two `hack/sync_*.py` scripts and `templates/prometheus/rules-1.14/windows.{node,pod}.rules.yaml`.
  No breaking-change or upgrade note; the chart README's upgrade section has no 94.x entry.

Chart metadata diff (`Chart.yaml` of both pulled charts, 94.4.0 vs 94.6.0):

| Part | 94.4.0 | 94.6.0 | Effect here |
|---|---|---|---|
| appVersion (prometheus-operator) | v0.95.2 | v0.95.2 | none |
| crds subchart | byte-identical (`diff -rq` of `charts/crds` exits 0) | | none: `upgrade.crds: CreateReplace` re-applies the same 10 schemas, no separate CRD step |
| kube-state-metrics subchart | 9.1.0 | 9.1.1 | helper adds a `sha256:` prefix to `image.sha` when missing; we set no `image.sha`; image stays v2.20.0 |
| grafana subchart | 14.7.0 | 14.8.0 | 14.7.1 metadata-only, 14.8.0 moves the default Grafana image to v13.4.0. Inert here: `grafana.enabled: false`, Grafana runs from its own HelmRelease `monitoring/grafana` (chart 14.7.0), which this plan does not change |
| prometheus-node-exporter subchart | 6.0.0 | 6.0.0 | none |
| kube-webhook-certgen (admission hook Jobs) | 1.11.1 | 1.11.2 | dependency-only release (Go module bumps) |
| dashboard templates (28) | only the `Generated from ... kube-prometheus/<sha>/...` source comment changed (verified: every file is equal after stripping hex SHAs) | | rendered ConfigMaps identical |
| `windows.node.rules` / `windows.pod.rules` | PromQL whitespace only (`cluster,instance,volume` -> `cluster, instance, volume`) | | not rendered here (Windows monitoring disabled); render identical |
| `values.yaml` | the only line diff is `admissionWebhooks.patch.image.tag 1.11.1 -> 1.11.2` | | hook Jobs only |

Render diff (re-run 2026-12-09 against 94.6.0, helm v4.3.2): `helm template` of both charts with the values from
`helmvalues.yaml` (key `values.yaml`), `-n monitoring`, `--kube-version v1.36.0` (live server v1.36.0), `--include-crds`. Both render without error to 119 objects with the same kind/name set
(10 CRDs, 30 PrometheusRules = 30 groups / 215 rules, 11 ServiceMonitors, 28 ConfigMaps, 2 Deployments, 1 DaemonSet,
1 Prometheus, 1 Alertmanager, 2 hook Jobs). The complete set of differing lines:

- `chart: kube-prometheus-stack-94.6.0` and `app.kubernetes.io/version: "94.6.0"` on 105 objects (metadata labels);
- `helm.sh/chart: kube-state-metrics-9.1.1` on 6 objects;
- `image: ghcr.io/jkroepke/kube-webhook-certgen:1.11.2` in the two hook Jobs.

Compared object by object (a parser that strips only the `chart`, `app.kubernetes.io/version` and `helm.sh/chart`
labels finds exactly 2 of 119 objects still different: the two admission hook Jobs, by their image tag): the pod templates of `deployment/kube-prometheus-stack-operator`,
`deployment/kube-prometheus-stack-kube-state-metrics` and `daemonset/kube-prometheus-stack-prometheus-node-exporter` are
identical; the `.spec` of the `Prometheus` and `Alertmanager` objects is identical; no PrometheusRule spec, ServiceMonitor
spec, ConfigMap data or CRD spec differs; all 30 chart PrometheusRules still carry `release: kube-prometheus-stack`.
The live StatefulSet pod template carries no chart-version label (it has `app.kubernetes.io/version: 3.16.0-distroless`),
the chart label lives on the StatefulSet object only.

**Expected runtime effect:** helm-controller runs the pre-upgrade hook Job, patches labels on 105 objects, the operator
copies the new label onto the two StatefulSet objects, the post-upgrade hook Job re-patches the webhook `caBundle`.
**No pod of the stack is expected to restart.** That expectation is derived from the render, not observed; gate G3
measures it and section 4 says what to do if it is wrong.

### 1.4 Where it sits relative to the Talos roll

`talos-linux-1.14.6` is `blocked` today (etcd not quiet; its dependency `longhorn-1.13.0` is a draft) and has no date.
All three nodes read `Talos (v1.14.1)`.

This plan is **not chained behind the roll**. It may run before it or after it, under three hard constraints:

1. **Never on the same calendar day as the roll and never while a roll is mid-flight.** The Talos plan says
   "kube-prometheus-stack must not change on the day" and is `exclusive`; this plan is `exclusive` too. Premises
   `no-node-roll-in-flight`, `three-nodes-ready`, `no-node-cordoned` enforce the mid-flight half.
2. **If it runs before the roll, it must finish at least 24 hours before the roll's window start.** The Talos plan's
   longest Prometheus lookback is 24 h (etcd leader-change gates use `[24h]` and `[2h]`). If gate G3 reports that
   Prometheus was restarted after all, the scrape gap sits inside those windows and an `increase()` across a gap
   under-counts, which would make the roll's "etcd is quiet" gate easier to pass than it should be. With no restart
   (the expected case) the 24 h distance is belt and braces. The TSDB is on PVC
   `prometheus-kube-prometheus-stack-db-prometheus-kube-prometheus-stack-0` (PV `prometheus-tsdb`), so history survives
   either way.
3. **If it runs after the roll, only once `talos-linux-1.14.6` is `executed` and its post-roll verification is closed.**

Why not "after the roll only", as the superseded `kube-prometheus-stack-93.3.0` plan did: that plan carried a premise
`talos-roll-has-happened`, failed it at every refresh, was flagged `needs_replan` and never ran as a plan; the chart
went 92.22.0 -> 94.4.0 on 2026-12-01 by merging PR #618 before the roll regardless. Chaining a near-no-op chart bump to
a blocked high-risk plan only lets the chart drift further, and each further release makes the eventual hop larger.
The deny rule protects against an **unattended, unsequenced** restart of the instrument; an exclusive slot with the
premises above satisfies that intent. This is a judgement the reviewer and operator should confirm, not a measured fact.

**The deny rule stays as it is.** This plan does not edit `runbooks/auto-update-policy.yaml`; removing or narrowing the
rule belongs to the Talos plan / the 2026-12-31 revisit.

### 1.5 What could not be proven before the run

- That the operator does not roll the StatefulSets when only the CR's labels change. The render says the pod template is
  unchanged; the operator's behaviour on a label-only CR update was not observed (revision 52 was a two-major hop and
  restarted everything). G3 measures it.
- The contents of the two kubernetes-mixin digest bumps (b293ea0, a819073): they produced no rendered difference with
  our values, which is what matters here; the mixin commits themselves were not read.

## 2) Pre-checks

Run from the repo root on the Mac. All read-only.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export SCR=${TMPDIR:-/tmp}/kps945-window-$(date +%Y%m%d); mkdir -p "$SCR"
.venv/bin/python3 runbooks/plan-premises.py kube-prometheus-stack-94.5.0 --require-premises   # every premise PASS, no REFUSED
```

(The plan_id still says 94.5.0; that is the identifier, not the target. Every version in the commands below is 94.6.0.)

1. **Target still exists and is still the plan's target** (network checks live here, not in premises):
   ```bash
   gh pr view 678 --json state,title,mergeable -q '.state+" "+.mergeable+" "+.title'
   # expect: OPEN MERGEABLE feat(container): update kube-prometheus-stack ( 94.4.0 → 94.6.0 )
   helm show chart oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 94.6.0 | grep -E '^(version|appVersion):'
   # expect: appVersion: v0.95.2 / version: 94.6.0
   helm show chart oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack | grep -E '^version:'
   # expect: version: 94.6.0   (anything newer = the target drifted again: stop and re-plan in place)
   ```
   If PR #678 has been retargeted to a newer version, stop: this plan covers 94.6.0 only (re-plan in place). Run helm
   from the repo root: the mise shim refuses `helm` from a directory outside the trusted config.
2. **Sequencing check against the Talos roll** (section 1.4):
   ```bash
   grep -E '^(status|window):' runbooks/maintenance/plans/talos-linux-1.14.6.md
   ```
   Stop if `window:` names today or tomorrow, or if `status:` is `scheduled`/`awaiting-go` for a slot less than 24 h away.
3. **No other change in flight:**
   ```bash
   flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
   flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
   ```
   Only header lines expected. A HelmRelease mid-upgrade elsewhere means another plan or Step 0 is still settling: wait.
4. **Write the two helper scripts** (dry-run 2026-12-08 against the live cluster: `snap.py` printed `SNAPSHOT_OK`
   twice; `cmp.py` printed `COMPARE_FAIL` on an unchanged cluster for the chart-label gate and the Alertmanager refresh
   gate, and on a doctored snapshot for `targets_up 118 -> 116`, `rule_groups 149 -> 148`, a missing Watchdog and a new
   firing alert. Every gate was seen failing.)
   ```bash
   cat > "$SCR/snap.py" <<'PY'
   import json, subprocess, sys
   P = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy"
   A = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-alertmanager:9093/proxy"
   def raw(p): return json.loads(subprocess.check_output(["kubectl", "get", "--raw", p], text=True))
   def kj(*a): return json.loads(subprocess.check_output(["kubectl", "get", *a, "-o", "json"], text=True))
   t = raw(P + "/api/v1/targets?state=active")["data"]["activeTargets"]
   g = raw(P + "/api/v1/rules")["data"]["groups"]
   r = [x for y in g for x in y["rules"]]
   pods = kj("pods", "-n", "monitoring")["items"]
   keep = ("prometheus-kube-prometheus-stack-", "alertmanager-kube-prometheus-stack-", "kube-prometheus-stack-", "grafana-")
   wd = raw(A + "/api/v2/alerts?filter=alertname%3D%22Watchdog%22")
   q = raw(P + "/api/v1/query?query=count(grafana_plugin_build_info%7Bplugin_type%3D%22datasource%22%7D)")["data"]["result"]
   s = {
     "targets_total": len(t), "targets_up": sum(1 for x in t if x["health"] == "up"),
     "pools": sorted(set(x["scrapePool"] for x in t)),
     "down_pools": sorted(set(x["scrapePool"] for x in t if x["health"] != "up")),
     "rule_groups": len(g), "rules": len(r), "rule_files": len(set(y["file"] for y in g)),
     "rules_not_ok": sorted(x["name"] for x in r if x["health"] != "ok"),
     "firing": sorted(set(x["name"] for x in r if x.get("state") == "firing")),
     "prometheusrule_objects": len(kj("prometheusrule", "-A")["items"]),
     "pod_uids": {p["metadata"]["name"]: p["metadata"]["uid"] for p in pods if p["metadata"]["name"].startswith(keep)},
     "am_watchdog": len(wd), "am_watchdog_updated": wd[0]["updatedAt"] if wd else None,
     "grafana_ds_plugins": int(q[0]["value"][1]) if q else -1,
     "dash_cms": len(kj("cm", "-n", "monitoring", "-l", "grafana_dashboard")["items"]),
     "cr_chart_label": kj("prometheus", "-n", "monitoring", "kube-prometheus-stack")["metadata"]["labels"].get("chart"),
     "sts_chart_label": kj("sts", "-n", "monitoring", "prometheus-kube-prometheus-stack")["metadata"]["labels"].get("chart"),
   }
   for k in ("targets_total", "rule_groups", "rules", "prometheusrule_objects"):
       if not s[k]: sys.exit("SNAPSHOT_EMPTY " + k)
   json.dump(s, open(sys.argv[1], "w"), indent=1, sort_keys=True)
   print("SNAPSHOT_OK", {k: s[k] for k in ("targets_total", "targets_up", "rule_groups", "rules", "rule_files", "prometheusrule_objects", "am_watchdog", "grafana_ds_plugins", "dash_cms", "cr_chart_label")})
   PY
   cat > "$SCR/cmp.py" <<'PY'
   import json, sys
   b, a = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
   want = sys.argv[3]
   bad = []
   def chk(ok, msg):
       if not ok: bad.append(msg)
   chk(a["cr_chart_label"] == want and a["sts_chart_label"] == want, f"chart label CR={a['cr_chart_label']} STS={a['sts_chart_label']} want {want}")
   chk(a["targets_total"] >= b["targets_total"], f"targets_total {b['targets_total']} -> {a['targets_total']}")
   chk(a["targets_up"] >= b["targets_up"], f"targets_up {b['targets_up']} -> {a['targets_up']}")
   chk(not set(b["pools"]) - set(a["pools"]), f"scrape pools LOST {sorted(set(b['pools']) - set(a['pools']))}")
   chk(not set(a["down_pools"]) - set(b["down_pools"]), f"NEW down pools {sorted(set(a['down_pools']) - set(b['down_pools']))}")
   for k in ("rule_groups", "rules", "rule_files", "prometheusrule_objects", "dash_cms", "grafana_ds_plugins"):
       chk(a[k] == b[k], f"{k} {b[k]} -> {a[k]}")
   chk(a["rule_files"] == a["prometheusrule_objects"], f"loaded rule files {a['rule_files']} != PrometheusRule objects {a['prometheusrule_objects']}")
   chk(not a["rules_not_ok"], f"rules not ok {a['rules_not_ok'][:10]}")
   chk("Watchdog" in a["firing"], "Watchdog NOT firing (positive control lost: the alert pipeline returns nothing)")
   chk(a["am_watchdog"] >= 1 and (a["am_watchdog_updated"] or "") > (b["am_watchdog_updated"] or ""), f"Alertmanager Watchdog not refreshed: {b['am_watchdog_updated']} -> {a['am_watchdog_updated']}")
   new = sorted(set(a["firing"]) - set(b["firing"]))
   chk(not new, f"NEW firing alerts {new}")
   moved = sorted(n for n, u in b["pod_uids"].items() if a["pod_uids"].get(n) != u)
   print("PODS_REPLACED", moved if moved else "none")
   print("COMPARE_FAIL" if bad else "COMPARE_PASS")
   for m in bad: print("  -", m)
   sys.exit(1 if bad else 0)
   PY
   ```
   (The heredoc bodies are indented here for Markdown; strip the three leading spaces when pasting, or the Python fails
   with an IndentationError before it measures anything.)
5. **Record the baseline:**
   ```bash
   python3 "$SCR/snap.py" "$SCR/before.json"
   ```
   Must print `SNAPSHOT_OK`. Reference values re-measured 2026-12-09 ~12:40 CET with these exact scripts:
   `targets_total 121`, `targets_up 121` (79 scrape pools, none down; on 2026-12-08 the Mac-hosted scrapeConfigs
   `arag-scrape`, `findmy-traccar-sync`, `headless-cron-path` were down, so 118 is also a normal baseline),
   `rule_groups 149`, `rules 634` (all `health: ok`), `rule_files 99` = `prometheusrule_objects 99`,
   `grafana_ds_plugins 14`, `dash_cms 34`, `cr_chart_label kube-prometheus-stack-94.4.0`. Firing at baseline:
   `Watchdog`, `KubeCPUOvercommit`, `VoiceShowWrongBuild` (the last is the Home Assistant agent's work in progress,
   not this plan's). A same-snapshot self-compare (`cmp.py base base kube-prometheus-stack-94.6.0`) printed
   `COMPARE_FAIL` on the chart-label gate and the Alertmanager-refresh gate, as it must. The gates compare against `before.json` taken in the window, not
   against these numbers; a baseline far from them (for example fewer than 140 rule groups) is a reason to stop and look
   before changing anything.

## 3) Steps

All cluster changes are GitOps. No `flux reconcile`, no `helm`, no `kubectl apply/delete` in the happy path.

1. **Edit the pin** (BSD sed re-dry-tested 2026-12-09 on a scratch copy of `helmrelease.yaml`; resulting diff was
   `12c12` / `<       version: 94.4.0` / `>       version: 94.6.0`, one line):
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   F=kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml
   sed -i '' 's/^\(      version: \)94\.4\.0$/\194.6.0/' "$F"
   git diff -U0 -- "$F" | grep '^[-+] '      # expect exactly:  -      version: 94.4.0   /   +      version: 94.6.0
   ```
   An empty `git diff` means the pin was not 94.4.0: stop.
2. **Commit only that file and verify the subject** (shared worktree; run the commit in a shell that has NOT sourced the
   sweep DSN):
   ```bash
   printf 'chore(monitoring): kube-prometheus-stack 94.4.0 -> 94.6.0 (plan kube-prometheus-stack-94.5.0)\n' > "$SCR/msg.txt"
   git commit --only "$F" -F "$SCR/msg.txt"
   git log -1 --format=%s
   git show --stat HEAD | tail -3
   date -u +%Y-%m-%dT%H:%M:%SZ > "$SCR/commit-time.txt"
   ```
   The subject must be the one above and the stat must list only `helmrelease.yaml`; otherwise amend before pushing.
3. **Push:** `git push origin main`. The Flux webhook reconciles the Kustomization and helm-controller upgrades the
   release. Do not force-reconcile unless the HelmRelease still shows 94.4.0 after 5 minutes. PRs #678 and #661 close
   themselves once Renovate sees the pin on main.
4. **Watch the upgrade** (about 2 to 5 minutes; two hook Jobs plus label patches):
   ```bash
   for i in $(seq 1 30); do kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'; sleep 10; done
   ```
   Done when it prints `94.6.0 deployed True`.
5. **Settle 15 minutes**, then section 4. Do not run `runbooks/health-check.sh` during the upgrade.

## 4) Verification

```bash
python3 "$SCR/snap.py" "$SCR/after.json"
python3 "$SCR/cmp.py" "$SCR/before.json" "$SCR/after.json" kube-prometheus-stack-94.6.0
```

PASS = `COMPARE_PASS` (exit 0) **and** G1 below. Each gate, what it reads, and what its failure prints:

- **G1 Helm release (floor).**
  `kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}'`
  must print `94.6.0 deployed True`. A failed upgrade prints `94.6.0 failed False`, or `94.4.0 deployed False` after
  helm-controller's own remediation rollback (`upgrade.remediation.retries: 3`).
- **G2 CONTENTS ASSERTION: the new chart was really applied and the operator reconciled it** — measured by the `chart`
  label on `prometheus/kube-prometheus-stack` (written by Helm) and on `statefulset/prometheus-kube-prometheus-stack`
  (copied by the operator), compared to `kube-prometheus-stack-94.6.0`. Both read `kube-prometheus-stack-94.4.0` today
  (premise `chart-label-still-94.4.0`); a stuck operator leaves the StatefulSet label at 94.4.0 while the HelmRelease
  reads Ready. Failure prints `chart label CR=... STS=... want ...`.
- **G3 Pods replaced (measurement, not pass/fail).** `PODS_REPLACED none` is the expected line. If it lists
  `prometheus-kube-prometheus-stack-0` or `alertmanager-kube-prometheus-stack-0`, the section 1.3 expectation was wrong:
  wait a further 20 minutes (alert `for:` windows up to 15 m), re-run both commands, report the restart time in the
  window report, and treat the 24 h distance to the Talos roll (section 1.4, constraint 2) as mandatory from that
  restart. A replaced `grafana-*` pod is not caused by this chart; check G7 with extra care.
- **G4 Scrape targets, hard numbers.** `targets_total` and `targets_up` not below `before.json` (121 / 121 on
  2026-12-09), no scrape pool lost, no pool newly down. Failure prints for example `targets_up 118 -> 116` or
  `scrape pools LOST [...]`. Read from `/api/v1/targets`, not from HelmRelease status.
  CONTROL: metric up — active targets and their health, compared to the in-window baseline
- **G5 CONTENTS ASSERTION: every PrometheusRule object is a loaded rule file and nothing was dropped** — measured by
  `/api/v1/rules` (groups, rules, distinct files) compared to `before.json` (149 groups / 634 rules / 99 files on 2026-12-09) and by
  `rule_files == prometheusrule_objects` (99 = 99). A PrometheusRule that lost its `release` label disappears from
  `/api/v1/rules` while its object still exists, which prints `loaded rule files 98 != PrometheusRule objects 99` and
  `rule_groups 149 -> 148`. `rules_not_ok` must be empty.
  CONTROL: metric prometheus_rule_group_rules — premise floor (634 on 2026-12-09); the gate itself reads `/api/v1/rules`
- **G6 Alerts, with a control.** No alertname firing that was not firing in `before.json`, AND `Watchdog` still firing in
  Prometheus, AND Alertmanager holds a Watchdog alert whose `updatedAt` is newer than the baseline's (proves the
  Prometheus -> Alertmanager path delivered after the change; it refreshes about every 90 s, measured). Without the
  Watchdog control an empty "new alerts" list would also be printed by a Prometheus that evaluates nothing. Failures
  print `NEW firing alerts [...]`, `Watchdog NOT firing ...`, `Alertmanager Watchdog not refreshed: ...`. A new firing
  alert is triaged, not waved through: only an alert with a cause outside this change (name it) may be accepted.
  CONTROL: metric ALERTS — the always-firing Watchdog series (chart rule group `general.rules`, so it is not in the
  repo-manifest alert oracle of `plan-premises.py --controls`) must be FIRING in Prometheus and present and refreshed in
  Alertmanager; it is the positive control that the alert selector returns data
- **G7 Grafana untouched.** `grafana_ds_plugins` equals the baseline (14) and `dash_cms` equals the baseline (34).
  A Grafana that restarted and lost its bundled datasource plugins prints `grafana_ds_plugins 14 -> <lower>`.
  CONTROL: metric grafana_plugin_build_info — `count(...{plugin_type="datasource"})` equals the baseline
- **G8 Admission webhook still has a CA** (the post-upgrade hook re-patches it with the new certgen image):
  ```bash
  kubectl get validatingwebhookconfiguration kube-prometheus-stack-admission -o jsonpath='{.webhooks[0].clientConfig.caBundle}' | wc -c
  kubectl get events -n monitoring --field-selector type=Warning --sort-by=.lastTimestamp | grep -i -e admission -e certgen | tail -5
  ```
  First line must be greater than 0 (756 today); an emptied bundle prints 0. The second must print nothing newer than
  `commit-time.txt`. Both webhooks are `failurePolicy: Ignore`, so a broken webhook does not block rule changes; this
  gate exists so a failed hook Job is seen rather than inferred.

Do not accept "HelmRelease Ready" as the result: on its own it is G1, the floor.

## 5) Rollback

Nothing in this change is forward-only (CRDs identical, no data directory or schema change, same images for every
long-running pod), so the rollback is a plain revert and is symmetric with the upgrade.

1. Trigger: `COMPARE_FAIL` on G2, G4, G5, G6 or G7 that is still present after one re-run 10 minutes later, or G1 not
   `94.6.0 deployed True` 15 minutes after the push.
2. Revert and push (separate calls; verify the subject):
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   git log -1 --format='%H %s' -- kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml   # must be this plan's commit
   git revert --no-edit <that sha>
   git log -1 --format=%s        # Revert "chore(monitoring): kube-prometheus-stack 94.4.0 -> 94.6.0 ..."
   git push origin main
   ```
3. If helm-controller already rolled the release back by itself (G1 printed `94.4.0 ... False`), the revert is still
   required: without it the HelmRelease keeps retrying 94.6.0.
4. Confirm the cluster is back:
   ```bash
   kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # 94.4.0 deployed True
   python3 "$SCR/snap.py" "$SCR/rollback.json"
   python3 "$SCR/cmp.py" "$SCR/before.json" "$SCR/rollback.json" kube-prometheus-stack-94.4.0                                    # COMPARE_PASS
   ```
5. If the HelmRelease stays `False` after the revert (exhausted remediation), this is the one case where the SOP's
   manual path applies: `flux reconcile helmrelease kube-prometheus-stack -n monitoring --force`, delegated to
   cberg-agent, then step 4 again. Record the finding against F-ec382720 instead of closing it.

## 6) Interference notes

- **Shared instrument.** Every plan in `conflicts_with` reads this Prometheus or touches `monitoring`. `exclusive: true`
  gives this plan its slot alone. Step 0 (safe updates) still runs first in the same window as always; wait for its
  health gate to finish before pre-check 5 so the baseline is taken on a settled cluster.
- **Reciprocity gap (repo correction, not fixed by this plan):** 30 non-terminal plans list
  `kube-prometheus-stack-93.3.0` in their `conflicts_with` (re-counted 2026-12-09: still 30, and 0 name this plan);
  that plan is `superseded`, so the reference protects nothing. The scheduler reads the field in both directions, so the
  list in this plan plus `exclusive: true` covers scheduling today, but each of those plans should replace the dead ref
  with `kube-prometheus-stack-94.5.0` (this plan's id) at its next refresh. This planner did not edit them.
- **Plans checked and deliberately NOT added to `conflicts_with` (2026-12-09):** `makemkv-26.12.1`, `teslamate-4.5`,
  `mac-tooling-pins-2026-11`, `nextcloud-12.0.2` and `nextcloud-9.4.5` each state explicitly that no gate reads Prometheus;
  `bitnamilegacy-exit-nextcloud-db` mentions kube-prometheus-stack only in schedule history. `exclusive: true` keeps
  them out of this slot regardless.
- **Talos roll:** see section 1.4. Not the same day, at least 24 h before it or after it is executed. The Talos plan is
  being re-planned concurrently; if its new text changes its Prometheus lookback beyond 24 h, constraint 2 moves with it.
- **`flux-oci-chart-sources`** is scheduled for `sun-attended:2026-12-13` and re-sources this HelmRelease. Do not share
  that slot; whichever runs second must re-run its premises.
- **Same-night window tonight:** `redis-fleet-8.12.1` is `awaiting-go` for `nightly:2026-12-09` and is in
  `conflicts_with`; do not schedule this plan into that window.
- **PR #661 (94.4.2)** is a subset of this hop. Landing it first would break premises `helmrelease-still-pinned-94.4.0`
  and `git-pin-still-94.4.0` for no benefit; the deny rule holds it out of Step 0.
- **Deny rule untouched.** `*kube-prometheus-stack*` stays in `runbooks/auto-update-policy.yaml`. After this plan the
  next chart release is held again and needs its own plan or the rule's 2026-12-31 revisit.
- **Grafana** is a separate HelmRelease (`monitoring/grafana`, chart 14.7.0, re-read 2026-12-09) and is not changed by
  this plan; the grafana subchart bump inside this chart (14.7.0 -> 14.8.0, Grafana v13.4.0 default image) is inert
  because `grafana.enabled: false`. It does NOT upgrade the running Grafana; that needs its own plan. `GF_PLUGINS_PREINSTALL_DISABLED=true` is
  guarded by a premise only because any Grafana restart in the same window would otherwise read as a failure here.
- **No node reboot, no storage operation, no Secret change.** The two Longhorn volumes of the stack stay attached.
