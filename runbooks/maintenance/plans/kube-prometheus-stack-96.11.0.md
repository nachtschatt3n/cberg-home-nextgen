---
plan_id: kube-prometheus-stack-96.11.0
component: kube-prometheus-stack
pr: 735                           # "feat(container)!: Update kube-prometheus-stack ( 94.7.1 → 96.11.1 )", OPEN, MERGEABLE, 3/3 checks green 2026-12-29
kind: chart
current: "94.7.1"                 # MEASURED 2026-12-29: history[0] 94.7.1 deployed, Ready=True (commit ef3227157, 2026-12-26)
target: "96.11.1"                 # appVersion v0.96.0. RE-TARGETED 2026-12-29 from 96.11.0; plan_id and filename kept (section 1.0)
update_type: major
risk: medium                      # restarts the monitoring instrument itself (Prometheus, Alertmanager, operator); no data-format change (section 1.4)
est_duration_min: 55              # 10 pre-checks + 3 commit/push + 12 upgrade and restarts + 20 settle + 10 verification
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:
    - kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml
    - helmrelease/kube-prometheus-stack
    - prometheus/kube-prometheus-stack                    # v3.16.0-distroless -> v3.17.0-distroless
    - statefulset/prometheus-kube-prometheus-stack        # RESTARTS (possibly twice, section 1.3)
    - alertmanager/kube-prometheus-stack                  # v0.35.1 -> v0.35.1-distroless
    - statefulset/alertmanager-kube-prometheus-stack      # RESTARTS (possibly twice)
    - deployment/kube-prometheus-stack-operator           # v0.95.2 -> v0.96.0, RESTARTS
    - job/kube-prometheus-stack-admission-create          # hook, certgen 1.11.2 -> 1.11.4
    - job/kube-prometheus-stack-admission-patch
    - "10 CRDs monitoring.coreos.com (5 with schema changes)"
    - "4 chart PrometheusRules, 19 dashboard ConfigMaps"
    - "status subresource of the ServiceMonitor/PodMonitor/Probe/ScrapeConfig/PrometheusRule/AlertmanagerConfig objects, all namespaces (new operator default)"
  shared:
    - monitoring                  # Prometheus and Alertmanager are DOWN for some minutes
depends_on: []                    # deliberately NOT talos-linux-1.14.6 (section 1.5)
conflicts_with:
  - alerting-deadman-and-am-ha        # (a) edits the same Alertmanager CR/StatefulSet and helmvalues.yaml; see section 6
  - helm-drift-detection              # (a) re-applies prometheus/kube-prometheus-stack and inventories this release
  - longhorn-priority-class-critical  # (a) sets spec.paused on both CRs; (b) detaches all volumes
  - longhorn-1.13.0                   # (b) storage engine under the TSDB and Alertmanager volumes
  - talos-linux-1.14.6                # (b) node roll + etcd; its gates look back 24 h (section 1.5)
  - etcd-timeouts-5000-500            # (b) etcd restarts can strand the Helm upgrade
  - cilium-1.20.6                     # (b) CNI swap under every scrape
  - flux-fleet-0.65.0                 # (b) restarts helm-controller, which applies this upgrade
  - flux-reconciler-impersonation     # (b) rewires helm-controller
  - flux-oci-chart-sources            # (a) changes the chart source of this HelmRelease
  - authentik-2026.11.0               # (c) its alert-inactive gates are unjudgeable after an alert-state restart
  - mealie-3.32.0                     # (c) its pre-check 2.1 refuses a kps roll younger than one hour
exclusive: true                   # the deny rule's wording: "in its own slot, when no plan is mid-flight"
security_ref: F-e2a9baf8          # Prometheus image finding; F-1ed2b324 is the operator image. Detail in the DB only.
capability_change: false          # same rules plus one stock warning alert, same routes, RBAC, scrape config and exposure (section 1.2);
                                  # no feature is lost. The operator's status writes use RBAC that 94.7.1 already grants.
rollback_class: git-revert        # no TSDB/WAL/index format change between v3.16.0 and v3.17.0 (section 1.4)
finding_refs: [F-ec382720, F-e2a9baf8, F-1ed2b324]   # F-ec382720: version finding of this component (still titled with the 94.7.1 hop on 2026-12-26)
status: draft
window: null
premises:
  - id: helmrelease-still-pinned-94.7.1
    why: "`current:` claims 94.7.1; anything else means the work is done or mid-flight."
    run: kubectl get helmrelease -n monitoring kube-prometheus-stack -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "94.7.1"
  - id: git-pin-still-94.7.1
    why: "The sed in section 3 matches this exact line."
    run: "grep -c '^      version: 94.7.1$' kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml"
    expect_exact: "1"
  - id: values-unchanged-since-render
    why: "The section 1.2 render used helmvalues.yaml at ac1df5ab1. A later values commit makes it stale: re-render."
    run: git log -1 --format=%h -- kubernetes/apps/monitoring/kube-prometheus-stack/app/helmvalues.yaml
    expect_exact: "ac1df5ab1"
  - id: helmrelease-is-ready
    why: Never start from a failing HelmRelease.
    run: kubectl get helmrelease -n monitoring kube-prometheus-stack -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: prometheus-still-3.16.0
    why: "Gate G3 asserts 3.17.0 afterwards; it must read 3.16.0 now or that gate cannot fail."
    run: kubectl get prometheus -n monitoring kube-prometheus-stack -o jsonpath='{.spec.version}'
    expect_exact: "v3.16.0-distroless"
  - id: operator-crs-not-paused
    why: >-
      longhorn-priority-class-critical sets spec.paused on both CRs and restores it. If one is still paused, the operator
      ignores the new version: Helm reports success and nothing rolls. Counts "paused true"; measured 0.
    run: kubectl get prometheus,alertmanager -n monitoring -o yaml | grep -c 'paused:.true'
    expect_exact: "0"
  - id: stack-volumes-healthy
    why: Both pods re-attach their RWO volume. Measured 2 healthy of 2 (prometheus-tsdb, alertmanager-kube-prometheus-stack).
    run: kubectl get volumes.longhorn.io -n storage prometheus-tsdb alertmanager-kube-prometheus-stack -o jsonpath='{.items[*].status.robustness}'
    expect_exact: "healthy healthy"
  - id: no-node-roll-in-flight
    why: "Section 1.5. Counts distinct node osImage strings; a half-done roll prints 2. Measured 1."
    run: kubectl get nodes -o jsonpath='{range .items[*]}{.status.nodeInfo.osImage}{"\n"}{end}' | sort -u | wc -l
    expect_exact: "1"
  - id: three-nodes-ready
    why: Measured 3; a cordoned node prints "Ready,SchedulingDisabled" and is not counted.
    run: kubectl get nodes --no-headers | grep -c ' Ready '
    expect_exact: "3"
  - id: watchdog-control-is-firing
    why: Positive control for the "no new alert" gate.
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(ALERTS%7Balertname%3D%22Watchdog%22%2Calertstate%3D%22firing%22%7D)' | grep -c -F ',"1"]'
    expect_exact: "1"
  - id: all-monitoring-pods-settled
    why: A Pending or crash-looping pod left by Step 0 would confuse every gate. Measured 0.
    run: kubectl get pods -n monitoring --no-headers | grep -c -v -e Running -e Completed
    expect_exact: "0"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/monitoring.md
  - docs/sops/maintenance-windows.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-29"
needs_replan: "minor-or-major-drift: upstream moved 96.11.1 -> 96.13.1 (minor); a re-assessment is needed"
needs_replan_since: "2026-12-30"
---

# kube-prometheus-stack chart 94.7.1 -> 96.11.1 (stage 2 of 2)

Stage 1 (94.4.0 -> 94.7.1) ran green on 2026-12-26 (`ef3227157`, retired in `27aa33bad`). It replaced only
kube-state-metrics. This stage restarts Prometheus, Alertmanager and the operator.

## 1) Summary & why held

### 1.0 Re-targeted from 96.11.0 to 96.11.1 (2026-12-29)

- **96.11.1 is the newest stable chart.** It is the highest version in the upstream `index.yaml` (read 2026-12-29; the index
  lists no prerelease of this chart), its GitHub release (2026-12-28) has `prerelease: false`, and it resolves from the OCI
  repository Flux uses. The downloaded package matches the index digest.
- **96.11.0 -> 96.11.1 changes only the bundled `prometheus-windows-exporter` subchart**, 0.14.1 -> 0.14.2 (an explicit
  `false` is now honoured for two PodMonitor settings; upstream PR 7800). `appVersion`, images, CRDs, rules and our upgrade notes are the same.
- **Inert here:** rendered with our values, the two charts differ only in the chart and version labels. All evidence below
  that was gathered for 96.11.0 therefore holds for 96.11.1.

### 1.1 Why it is held

Two majors, plus the deny rule `match: "*kube-prometheus-stack*"` in `runbooks/auto-update-policy.yaml`: *"TIME-BOXED HOLD
until the Talos roll (revisit by 2026-12-31): the Prometheus stack is the shared verification instrument of the pending
maintenance plans; an unattended Step 0 bump would restart it mid-run and blind their gates. Apply it deliberately, in its
own slot, when no plan is mid-flight."* Section 1.5 assesses whether that ordering still applies.

Upstream breaking notes (chart `UPGRADE.md`), checked against our values:

- **94.x to 95.x:** *"This version upgrades the Grafana helm chart to v15.0.0"* (sidecar credential handling; rendering fails
  if `REQ_USERNAME`/`REQ_PASSWORD` overrides are set). **Inert:** `grafana.enabled: false`; the running Grafana is the
  separate HelmRelease `monitoring/grafana` (plan `grafana-14.9.0`), which this plan does not change.
- **95.x to 96.x:** *"This version enables the `distroless` variant of the `alertmanager` image by default."* **Applies.** The
  image has no shell; no script, probe or SOP here execs into Alertmanager (repo grep). The pod keeps runAsUser 1000 /
  fsGroup 2000 from the CR, so file ownership on its volume does not change.

### 1.2 Render evidence (re-run for 96.11.1 on 2026-12-29, helm v4.3.2)

Both charts rendered with the `values.yaml` key of `helmvalues.yaml` @ `ac1df5ab1`, `-n monitoring --kube-version v1.36.0
--include-crds`. Both exit 0 with the same 123 objects (nothing added or removed). No values key we set was renamed or
removed. Differences, ignoring chart/version labels:

| Object | Change |
|---|---|
| `Prometheus` CR | image/version v3.16.0-distroless -> v3.17.0-distroless, nothing else |
| `Alertmanager` CR | image/version v0.35.1 -> v0.35.1-distroless, nothing else |
| `Deployment` operator | operator and config-reloader v0.95.2 -> v0.96.0; no other argument changes |
| admission Jobs | certgen 1.11.2 -> 1.11.4 |
| CRDs | schema changes in alertmanagerconfigs, alertmanagers, prometheuses, prometheusagents, thanosrulers: new optional fields and validation for new remote-write fields. The other 5 change only the version annotation |
| `PrometheusRule` x4 | kubernetes-apps (HPA expression), kubelet (summary text), prometheus (remote-write expression; unused here), prometheus-operator (**+4 rules**, all named `PrometheusOperatorResourceError`, warning, `for: 5m`) |
| Dashboard ConfigMaps x19 | content only |

**Unchanged:** selectors (`serviceMonitorSelector`, `ruleSelector`, all namespace selectors), storage templates, retention
(7d / 20GB), RBAC, ServiceMonitors. The kube-state-metrics and node-exporter pod templates are identical, so those pods do
not restart. Rule groups stay 30 in the chart; rules go 214 -> 218.

### 1.3 What happens at runtime

1. The hook Job runs, CRDs are replaced (`upgrade.crds: CreateReplace`), then the operator Deployment and the CRs change.
2. The reloader sidecar version comes from the operator's arguments and the main image from the CR. The **old operator may
   still be running when the CR changes**, so Prometheus and Alertmanager can each restart **twice** (new image first, new
   sidecar second). That is expected. Do not judge before both have settled.
3. Each Prometheus restart is a scrape and alerting gap: shutdown (grace 600 s), volume mount, WAL replay (last replay
   20.6 s, 386k head series). Expect 1 to 5 minutes per restart. Alert `for:` timers are restored from `ALERTS_FOR_STATE`
   for longer timers; short ones start again. Firing alerts may send one resolved/re-fired Telegram pair.
4. Operator v0.96.0 enables `StatusForConfigurationResources` by default: it writes `status.bindings` on every selected
   monitoring object. RBAC and the CRD status schema already exist in 94.7.1. This is a one-time burst of under 200 small
   writes to the apiserver, and it gives gate G7 a new, direct proof of what the operator accepts.

### 1.4 Release notes read: operator v0.96.0, Prometheus v3.17.0

**Operator v0.96.0.** Its `[CHANGE]` entries are the status default (above) and a PromQL parser update for the admission
webhook; the notes recommend Prometheus >= v3.16.0, which holds before and after. Several fixes reject input that was
accepted before (invalid `AlertmanagerConfig` matcher regexes, empty TLS/OAuth2 secret references, invalid remote-write
settings). We have 3 AlertmanagerConfigs and no remote-write; whether all objects are accepted is measured by G7 and G8,
not assumed.

**Prometheus v3.17.0.** Its `[CHANGE]` entries:

- Kubernetes SD `__meta_kubernetes_service_loadbalancer_ip` reads `spec.loadBalancerIP` again: 0 uses in `kubernetes/`.
- Reserved `__type__` / `__unit__` labels in relabeling and alert labels: 0 uses.
- `info(v, {})` rejected: experimental function, needs a feature flag; the render sets none.
- OTLP flag deprecation: `enableOTLPReceiver: false`.

**TSDB, forwards and backwards.** The v3.16.0 and v3.17.0 sources were compared: `tsdb/index/index.go`, `tsdb/block.go` and
`tsdb/chunkenc/chunk.go` show no format or encoding change; `tsdb/chunks/*` keeps the same magic numbers and format version
(only file numbering changes); `tsdb/record/record.go` gains an encoder helper, no new record type. XOR2 encoding stays
opt-in and we do not set it. So v3.16.0 can read what v3.17.0 wrote, and the rollback is a plain revert. The release also
fixes several sample-loss cases during WAL replay.

### 1.5 Does "wait for the Talos roll" still apply? No.

- `talos-linux-1.14.6` is `blocked`, without a window: it waits for etcd to calm down and for `longhorn-1.13.0`, which is
  itself `blocked`. All three nodes still run v1.14.1. It cannot happen by 2026-12-31, and waiting has no known end.
- The hold protects plans from an **unattended Step 0** restart in the middle of their run. A plan that runs alone in its slot
  (`exclusive: true`) meets that purpose without the Talos roll.
- What remains is a **distance rule, not an order**: never while a roll is in flight (premises), and at least 24 h between this
  Prometheus restart and the start of the Talos window, because that plan's gates look back 24 h.
- The date in the rule is text only; nothing releases the hold on 2026-12-31. **Operator decision, not part of this plan:**
  after this lands, remove the rule, narrow it, or extend its date.

## 2) Pre-checks

After Step 0 of the window has passed its health gate. From the repo root, read-only.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export SCR=${TMPDIR:-/tmp}/kps9611-window-$(date +%Y%m%d); mkdir -p "$SCR"
.venv/bin/python3 runbooks/plan-premises.py kube-prometheus-stack-96.11.0 --require-premises   # every premise PASS
```

1. **Target:**
   ```bash
   gh pr view 735 --json state,title -q '.state+" "+.title'      # OPEN ... ( 94.7.1 → 96.11.1 )
   helm show chart oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack --version 96.11.1 | grep -E '^(version|appVersion):'
   # appVersion: v0.96.0 / version: 96.11.1
   ```
   A newer 96.x on the PR does not block: this plan pins 96.11.1. A new major (97.x) is out of scope.
2. **Talos distance:** `grep -E '^(status|window):' runbooks/maintenance/plans/talos-linux-1.14.6.md`. Stop if its window
   starts within 24 h.
3. **Nothing in flight, helm-controller stable:**
   ```bash
   flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
   flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
   kubectl get pods -n flux-system -l app=helm-controller -o 'custom-columns=N:.metadata.name,R:.status.containerStatuses[0].restartCount,LAST:.status.containerStatuses[0].lastState.terminated.finishedAt' --no-headers
   ```
   Only header lines from the first two. Stop if `LAST` is within the last 60 minutes (measured 2026-12-29: 0 restarts,
   `<none>`): a controller that loses its leader lease can strand the release in `pending-upgrade`.
4. **Last volume backup** (a safety net, not needed by the rollback):
   ```bash
   kubectl get volumes.longhorn.io -n storage prometheus-tsdb alertmanager-kube-prometheus-stack -o custom-columns=N:.metadata.name,B:.status.lastBackupAt --no-headers
   ```
   Both within 26 hours (measured: 2026-12-28T23:09Z and 23:03Z).
5. **Write the helper scripts.** Tested live on 2026-12-27: `snap.py` printed `SNAPSHOT_OK`; comparing the baseline with
   itself in `forward` mode printed `COMPARE_FAIL` with 7 lines (G2, G3 x3, G6, G7, G9), so those gates can fail; two live
   snapshots in `rollback` mode printed `COMPARE_PASS`. Doctored snapshots: a clean target-version result printed
   `COMPARE_PASS`; lost history, lost silences with a changed config, a rejected Probe, missing new rules, a pod that is not
   Ready and a new firing alert each printed their own failure line.

```bash
cat > "$SCR/snap.py" <<'PY'
import hashlib, json, subprocess, sys, time, urllib.parse
P = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy"
A = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-alertmanager:9093/proxy"
def raw(p): return json.loads(subprocess.check_output(["kubectl", "get", "--raw", p], text=True))
def kj(*a): return json.loads(subprocess.check_output(["kubectl", "get", *a, "-o", "json"], text=True))
def q(expr, at=None):
    u = P + "/api/v1/query?query=" + urllib.parse.quote(expr, safe="") + (f"&time={at}" if at else "")
    r = raw(u)["data"]["result"]
    return -1 if not r else int(float(r[0]["value"][1]))
# argv: <out.json> [<before.json>]: with a baseline, history is re-read at the SAME timestamps
base = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else None
now = int(time.time())
at = base["hist_at"] if base else {"d3": now - 3 * 86400, "h6": now - 6 * 3600, "m40": now - 2400}
t = raw(P + "/api/v1/targets?state=active")["data"]["activeTargets"]
g = raw(P + "/api/v1/rules")["data"]["groups"]
r = [x for y in g for x in y["rules"]]
pods = [p for p in kj("pods", "-n", "monitoring")["items"] if p["metadata"]["name"].startswith(
    ("prometheus-kube-prometheus-stack-", "alertmanager-kube-prometheus-stack-", "kube-prometheus-stack-", "grafana-"))]
wd = raw(A + "/api/v2/alerts?filter=alertname%3D%22Watchdog%22")
am = raw(A + "/api/v2/status")
mon = kj("servicemonitor,podmonitor,probe,scrapeconfig,prometheusrule,alertmanagerconfig", "-A")["items"]
bound = [x for x in mon if (x.get("status") or {}).get("bindings")]
rej = sorted({f'{x["kind"]}/{x["metadata"]["namespace"]}/{x["metadata"]["name"]}' for x in bound for b in x["status"]["bindings"]
              for c in b.get("conditions", []) if c.get("status") != "True"})
crs = {k: kj(k, "-n", "monitoring", "kube-prometheus-stack") for k in ("prometheus", "alertmanager")}
s = {
  "taken_at": now, "hist_at": at,
  "hist": {k: q("sum(count_over_time(up[30m]))", v) for k, v in at.items()},
  "targets_total": len(t), "targets_up": sum(x["health"] == "up" for x in t),
  "pools": sorted({x["scrapePool"] for x in t}), "down_pools": sorted({x["scrapePool"] for x in t if x["health"] != "up"}),
  "rule_groups": len(g), "rules": len(r), "rule_files": len({y["file"] for y in g}),
  "rules_not_ok": sorted(x["name"] for x in r if x["health"] != "ok"),
  "kqe_rules": sum(x["name"] == "KubeQuotaExceeded" for x in r),
  "opres_rules": sum(x["name"] == "PrometheusOperatorResourceError" for x in r),
  "firing": sorted({x["name"] for x in r if x.get("state") == "firing"}),
  "prometheusrule_objects": sum(x["kind"] == "PrometheusRule" for x in mon),
  "sm_total": sum(x["kind"] == "ServiceMonitor" for x in mon), "sm_bound": sum(x["kind"] == "ServiceMonitor" for x in bound),
  "not_accepted": rej,
  "prom_version": raw(P + "/api/v1/status/buildinfo")["data"]["version"], "am_version": am["versionInfo"]["version"],
  "operator_versions": sorted(x["metric"]["version"] for x in raw(P + "/api/v1/query?query=prometheus_operator_build_info")["data"]["result"]),
  "am_config_sha": hashlib.sha256(am["config"]["original"].encode()).hexdigest()[:16],
  "am_silences": sum(x["status"]["state"] == "active" for x in raw(A + "/api/v2/silences")),
  "am_watchdog": len(wd), "am_watchdog_updated": wd[0]["updatedAt"] if wd else "",
  "reload_ok": [q("min(prometheus_config_last_reload_successful)"), q("min(alertmanager_config_last_reload_successful)")],
  "wal_corruptions": q("sum(prometheus_tsdb_wal_corruptions_total)"),
  "images": sorted({c["image"] for p in pods for c in p["spec"]["containers"] if "quay.io/prom" in c["image"]}),
  "restarts": {p["metadata"]["name"]: sum(c["restartCount"] for c in p["status"].get("containerStatuses", [])) for p in pods},
  "pod_uids": {p["metadata"]["name"]: p["metadata"]["uid"] for p in pods},
  "ready": all(c["ready"] for p in pods for c in p["status"].get("containerStatuses", [{"ready": False}])),
  "cr_conditions": sorted(f'{k}:{c["type"]}={c["status"]}' for k, o in crs.items() for c in o["status"]["conditions"]),
  "chart_label": crs["prometheus"]["metadata"]["labels"].get("chart"),
  "ksm_pod_info": q("count(kube_pod_info)"),
  "dash_cms": len(kj("cm", "-n", "monitoring", "-l", "grafana_dashboard")["items"]),
  "grafana_ds_plugins": q('count(grafana_plugin_build_info{plugin_type="datasource"})'),
}
for k in ("targets_total", "rule_groups", "rules", "prometheusrule_objects", "sm_total"):
    if s[k] <= 0: sys.exit("SNAPSHOT_EMPTY " + k)
if min(s["hist"].values()) <= 0: sys.exit(f"SNAPSHOT_EMPTY hist {s['hist']}")
json.dump(s, open(sys.argv[1], "w"), indent=1, sort_keys=True)
print("SNAPSHOT_OK", {k: v for k, v in s.items() if k not in ("pools", "pod_uids", "hist_at")})
PY
cat > "$SCR/cmp.py" <<'PY'
import json, sys
b, a, mode = json.load(open(sys.argv[1])), json.load(open(sys.argv[2])), sys.argv[3]   # forward | rollback
F = mode == "forward"
W = {"chart": "96.11.1", "prom": "3.17.0", "op": "0.96.0", "am_tag": "v0.35.1-distroless"} if F else \
    {"chart": "94.7.1", "prom": "3.16.0", "op": "0.95.2", "am_tag": "v0.35.1"}
bad = []
def chk(ok, msg):
    if not ok: bad.append(msg)
chk(a["chart_label"] == "kube-prometheus-stack-" + W["chart"], f"G2 chart label {a['chart_label']}")
chk(a["prom_version"] == W["prom"], f"G3 running Prometheus {a['prom_version']} (want {W['prom']})")
chk(a["operator_versions"] == [W["op"]], f"G3 scraped operator {a['operator_versions']} (want {W['op']})")
want = {f"quay.io/prometheus/prometheus:v{W['prom']}-distroless", f"quay.io/prometheus/alertmanager:{W['am_tag']}",
        f"quay.io/prometheus-operator/prometheus-operator:v{W['op']}", f"quay.io/prometheus-operator/prometheus-config-reloader:v{W['op']}"}
chk(want <= set(a["images"]), f"G3 images missing {sorted(want - set(a['images']))}")
new = [n for n, u in a["pod_uids"].items() if b["pod_uids"].get(n) != u]
chk(a["ready"] and all(a["restarts"][n] == 0 for n in new), f"G3 not Ready or restarting: ready={a['ready']} {[(n, a['restarts'][n]) for n in new]}")
chk(a["hist"] == b["hist"], f"G4 TSDB history changed at the same timestamps {b['hist']} -> {a['hist']}")
chk(a["wal_corruptions"] == 0, f"G4 WAL corruptions {a['wal_corruptions']}")
chk(a["targets_total"] >= b["targets_total"] and a["targets_up"] >= b["targets_up"], f"G5 targets {b['targets_up']}/{b['targets_total']} -> {a['targets_up']}/{a['targets_total']}")
chk(set(b["pools"]) <= set(a["pools"]), f"G5 scrape pools LOST {sorted(set(b['pools']) - set(a['pools']))}")
chk(set(a["down_pools"]) <= set(b["down_pools"]), f"G5 NEW down pools {sorted(set(a['down_pools']) - set(b['down_pools']))}")
d = 4 if F else 0
chk(a["rules"] == b["rules"] + d and a["opres_rules"] == b["opres_rules"] + d, f"G6 rules {b['rules']} -> {a['rules']}, PrometheusOperatorResourceError {b['opres_rules']} -> {a['opres_rules']} (want +{d})")
for k in ("rule_groups", "rule_files", "prometheusrule_objects"): chk(a[k] == b[k], f"G6 {k} {b[k]} -> {a[k]}")
chk(a["rule_files"] == a["prometheusrule_objects"], f"G6 loaded files {a['rule_files']} != objects {a['prometheusrule_objects']}")
chk(not a["rules_not_ok"], f"G6 rules not ok {a['rules_not_ok'][:10]}")
chk(a["kqe_rules"] == 1, f"G6 KubeQuotaExceeded loaded {a['kqe_rules']} times (want 1)")
if F: chk(a["sm_bound"] == a["sm_total"], f"G7 ServiceMonitors with status.bindings {a['sm_bound']}/{a['sm_total']}")
if F: chk(not a["not_accepted"], f"G7 NOT accepted by operator {a['not_accepted']}")
chk(all(c.endswith("=True") for c in a["cr_conditions"]), f"G7 CR conditions {a['cr_conditions']}")
chk(a["reload_ok"] == [1, 1], f"G8 config reload Prometheus/Alertmanager {a['reload_ok']}")
chk(a["am_config_sha"] == b["am_config_sha"], f"G8 Alertmanager config changed {b['am_config_sha']} -> {a['am_config_sha']}")
chk(a["am_silences"] >= b["am_silences"], f"G8 active silences {b['am_silences']} -> {a['am_silences']}")
chk("Watchdog" in a["firing"] and a["am_watchdog"] >= 1 and a["am_watchdog_updated"] > b["am_watchdog_updated"],
    f"G9 Watchdog path: firing={'Watchdog' in a['firing']} am={a['am_watchdog']} {b['am_watchdog_updated']} -> {a['am_watchdog_updated']}")
n = sorted(set(a["firing"]) - set(b["firing"]))
chk(not n, f"G9 NEW firing alerts {n}")
chk(a["ksm_pod_info"] >= 0.9 * b["ksm_pod_info"], f"G5 kube_pod_info {b['ksm_pod_info']} -> {a['ksm_pod_info']}")
for k in ("dash_cms", "grafana_ds_plugins"): chk(a[k] == b[k], f"G10 {k} {b[k]} -> {a[k]}")
print("PODS_REPLACED", sorted(new) or "none")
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
kubectl create --dry-run=server -f "$SCR/bad-rule.yaml" 2>&1 | grep -c -i 'could not parse expression'   # must print 1
kubectl create --dry-run=server -f "$SCR/good-rule.yaml" 2>&1 | grep -c 'created (server dry run)'       # must print 1
```

6. **Baseline, directly before section 3:** `python3 "$SCR/snap.py" "$SCR/before.json"` must print `SNAPSHOT_OK`.
   Reference 2026-12-29: targets 123/123, 157 groups, 659 rules, 105 files = 105 objects, 58 ServiceMonitors with 0
   bindings, 2 active silences, `kqe_rules 1`, `opres_rules 0`, 36 dashboards, 14 Grafana datasource plugins, all four CR
   conditions True. Stop if `sm_bound` is not 0 or `opres_rules` is not 0 (G6/G7 could then not fail).

## 3) Steps

Re-export `SCR` in every new shell. GitOps only: no `flux reconcile`, no `helm upgrade`.

1. **Edit the pin** (BSD sed, dry-tested on a scratch copy: exactly `12c12`, 94.7.1 -> 96.11.1):
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   F=kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml
   sed -i '' 's/^\(      version: \)94\.7\.1$/\196.11.1/' "$F"
   git diff -U0 -- "$F" | grep '^[-+] '      # exactly one - line (94.7.1) and one + line (96.11.1)
   ```
2. **Commit only that file** (in a shell that has not sourced the sweep DSN) and check the subject:
   ```bash
   printf 'chore(monitoring): kube-prometheus-stack 94.7.1 -> 96.11.1 (plan kube-prometheus-stack-96.11.0)\n' > "$SCR/msg.txt"
   git commit --only "$F" -F "$SCR/msg.txt"
   git log -1 --format=%s; git show --stat HEAD | tail -3
   date -u +%Y-%m-%dT%H:%M:%SZ > "$SCR/commit-time.txt"
   ```
3. **Push:** `git push origin main`. The Flux webhook reconciles. PR #735 closes itself.
4. **Watch** (5 to 12 minutes):
   ```bash
   for i in $(seq 1 40); do kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'; sleep 15; done
   kubectl get pods -n monitoring -o wide | grep -E 'prometheus-kube-prometheus-stack-0|alertmanager-kube|stack-operator'
   kubectl logs -n monitoring prometheus-kube-prometheus-stack-0 -c prometheus --tail=30
   ```
   **HelmRelease Ready does not mean Prometheus is back:** Helm does not wait for the StatefulSets the operator owns.
   Continue only when `prometheus-kube-prometheus-stack-0` and `alertmanager-kube-prometheus-stack-0` are both `2/2` on
   the new images and their age has stopped resetting.
5. **Settle 20 minutes** from the last pod restart.

## 4) Verification

```bash
python3 "$SCR/snap.py" "$SCR/after.json" "$SCR/before.json"      # second argument: re-reads history at the baseline's timestamps
python3 "$SCR/cmp.py" "$SCR/before.json" "$SCR/after.json" forward
```

PASS = G1 and G11, and `COMPARE_PASS`; a lone G9 "NEW firing alerts" line is acceptable only through the G9 triage.

- **G1 Helm release (floor):** the HelmRelease line of step 3.4 prints `96.11.1 deployed True`.
- **G2** chart label on the Prometheus CR is 96.11.1.
- **G3 CONTENTS ASSERTION: the new binaries are the ones running.** Prometheus's own `/api/v1/status/buildinfo` says 3.17.0; the
  scraped `prometheus_operator_build_info` says only 0.96.0; the four expected images are on the pods; replaced pods are
  Ready with 0 restarts. A stuck or paused operator prints `G3 running Prometheus 3.16.0` although Helm is green.
  CONTROL: metric prometheus_operator_build_info — reads 0.95.2 at baseline
- **G4 CONTENTS ASSERTION: the metric history survived.** The sample count of `up` over 30 minutes, read at three fixed
  timestamps (3 days, 6 hours and 40 minutes before the baseline), is identical before and after. The first two read
  blocks, the last one the replayed WAL. A new empty TSDB prints -1; a lost WAL changes the last number. WAL corruptions are 0.
  CONTROL: metric up — 7470 / 7470 / 7470 samples at baseline
- **G5 Scraping:** targets not below baseline, no scrape pool lost or newly down, `kube_pod_info` at least 90%.
  CONTROL: metric kube_pod_info — 378 at baseline
- **G6 Rules:** exactly +4 rules, all `PrometheusOperatorResourceError`; groups, files and objects unchanged; no unhealthy rule;
  `KubeQuotaExceeded` still loaded once (the ci-runner override).
  CONTROL: metric prometheus_rule_group_rules — 659 at baseline
- **G7 CONTENTS ASSERTION: the new operator accepts every monitoring object.** All ServiceMonitors carry `status.bindings` (0 of
  58 before), no binding condition differs from `True`, and the Prometheus/Alertmanager CR conditions are True. An object
  that v0.96.0's stricter validation rejects prints `G7 NOT accepted by operator [...]`. If the ONLY failing line is an
  incomplete binding count and G5/G6 pass, do not roll back: record it and check the operator log.
  CONTROL: metric prometheus_operator_prometheus_status_condition — Available and Reconciled True at baseline
- **G8 CONTENTS ASSERTION: Alertmanager kept its config and state.** The hash of the loaded config (from its status API, secrets
  masked) is unchanged, active silences are not fewer, both config reloads report success. If only the hash differs, the
  new operator rendered the config differently: compare the routes and receivers in the Alertmanager UI and roll back if a
  route or receiver is missing. If a silence is missing, check first whether it simply expired.
  CONTROL: metric alertmanager_config_last_reload_successful — 1 at baseline
- **G9 Alerts:** Watchdog fires in Prometheus and was refreshed in Alertmanager after the change; no new alertname is firing.
  Triage a new one with `python3 "$SCR/newalerts.py" "$SCR/before.json" "$SCR/after.json"`. Accept it only if its `expr` reads no
  `prometheus_*`, `alertmanager_*` or `up`/`absent()` series of this stack (or its `activeAt` is before
  `commit-time.txt`) AND the outside cause is named in the record. `PrometheusOperatorResourceError` during a restart longer
  than 5 minutes is expected but must be gone at the re-run 10 minutes later.
  CONTROL: metric ALERTS — Watchdog, premise `watchdog-control-is-firing`
- **G10 Grafana untouched:** dashboard ConfigMap count (36) and datasource plugins (14) unchanged.
  CONTROL: metric grafana_plugin_build_info — 14 datasource plugins at baseline
- **G11 Admission webhook still validates** (`failurePolicy: Ignore`, so a broken CA silently lets bad rules through). Both
  must print `1`; a skipped webhook makes the first print `0`:
  ```bash
  kubectl create --dry-run=server -f "$SCR/bad-rule.yaml" 2>&1 | grep -c -i 'could not parse expression'
  kubectl create --dry-run=server -f "$SCR/good-rule.yaml" 2>&1 | grep -c 'created (server dry run)'
  ```

If `snap.py` itself fails with a connection error, Prometheus or Alertmanager is not serving: that is a FAIL, not a tool
problem. Go to step 3.4's log command.

## 5) Rollback

**Trigger:** any gate failure not excused above that is still present after one re-run 10 minutes later; G1 not reached 20
minutes after the push; or Prometheus or Alertmanager in `CrashLoopBackOff` (do not wait for that one).

1. Revert and push:
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   git log -1 --format='%H %s' -- kubernetes/apps/monitoring/kube-prometheus-stack/app/helmrelease.yaml   # must be this plan's commit
   git revert --no-edit <that sha>
   git log -1 --format=%s
   git push origin main
   ```
   The revert is required even if helm-controller already rolled back by itself; otherwise it retries 96.11.1.
2. Prometheus, Alertmanager and the operator restart again (once or twice). v3.16.0 opens the same TSDB (section 1.4). The
   CRDs go back to the v0.95.2 schema. `status.bindings` written by v0.96.0 may stay on the objects; this is harmless.
3. After 20 minutes of settling:
   ```bash
   kubectl get hr -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # 94.7.1 deployed True
   python3 "$SCR/snap.py" "$SCR/rollback.json" "$SCR/before.json"
   python3 "$SCR/cmp.py" "$SCR/before.json" "$SCR/rollback.json" rollback      # COMPARE_PASS
   ```
4. HelmRelease still `False` after the revert: `flux reconcile helmrelease kube-prometheus-stack -n monitoring --force`,
   delegated to cberg-agent, then step 3 again.
5. **Only if Prometheus cannot open its data directory:** stop and involve the operator. The `prometheus-tsdb` volume holds 7
   days of metrics and has a daily Longhorn backup; restore it by `docs/sops/backup.md`. Never delete the PVC or PV.

## 6) Interference notes

- **Monitoring is blind for some minutes.** No alert is evaluated while Prometheus restarts. Nothing else may be in flight.
- **alerting-deadman-and-am-ha (draft)** changes the same Alertmanager. Whichever runs second needs a re-plan: its premise
  `hr-version` accepts only 94.4.0 or 94.7.1, and its values commit breaks `values-unchanged-since-render` here.
- **longhorn-priority-class-critical** (awaiting-go, sun-attended:2027-01-24) pauses both CRs and restores them. Premise
  `operator-crs-not-paused` catches a missed restore.
- **helm-drift-detection** (sun-attended:2027-01-10) inventories this release. Landing before it is cleaner; do not
  share the slot.
- **Talos:** section 1.5. At least 24 h apart.
- **Slot.** `exclusive: true` needs an empty slot. By the plan stamps of 2026-12-29, every attended slot from 2027-01-02 to
  2027-01-17 and sun-attended:2027-01-24 already hold a plan; sat-attended:2027-01-23 is free. The estimate (55 min) fits a nightly
  slot (70 min schedulable). Whether it may run there is decided by the derived execution class and the review, not here.
- **Step 0:** the deny rule keeps the bump out of Step 0. Do not merge PR #735 by hand; that breaks the premises.
- **No reboot, no Home Assistant restart, no storage or Secret change.** No `ha-voice-link` gate is required.
