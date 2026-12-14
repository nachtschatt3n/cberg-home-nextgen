---
plan_id: grafana-14.9.0
component: grafana
pr: 705                           # Renovate PR #705 "feat(helm): update grafana ( 14.7.0 → 14.9.0 )", open, MERGEABLE; its diff is exactly
                                  # the one `version:` line in helmrelease.yaml (gh pr diff 705, 2026-12-14). The coverage snapshot
                                  # reported blocked_pr: null; the PR does exist. Step 3 hand-edits the SAME line; Renovate autocloses #705.
kind: chart
current: "14.7.0"                 # MEASURED 2026-12-14: HR spec + history[0] 14.7.0 / app 13.3.2, Ready, lastDeployed 2026-12-01T09:18Z,
                                  # pod grafana-8ff99f457-wmvhj 3/3, 0 restarts, age 12d, image docker.io/grafana/grafana:13.3.2-distroless
target: "14.9.0"                  # appVersion 13.4.0 (helm show chart, 2026-12-14). NOT the newest chart: 15.0.0 (chart MAJOR, same app
                                  # 13.4.0) is open as PR #725 and is out of scope here (section 6).
update_type: minor                # chart minor AND Grafana application minor (13.3.2 -> 13.4.0)
risk: medium
est_duration_min: 55                 # 2026-12-14 review: two pre-flight pod boots (2.8), a fresh snapshot+backup (2.5, always on an
                                     # attended slot), the 2.9 rehearsal, the Recreate roll + 90 s scrape wait, the section 4 script.
needs_reboot: false
touches:
  namespaces: [monitoring, storage]
  resources:                      # every object below verified to EXIST live 2026-12-14
    - helmrelease/grafana         # git edit: spec.chart.spec.version 14.7.0 -> 14.9.0
    - deployment/grafana          # ROLLS ONCE (Recreate): grafana 13.3.2-distroless -> 13.4.0-distroless, init download-dashboards curl 8.23.0 -> 8.24.0
    - pvc/grafana-config          # sqlite; RWO longhorn-static. MIGRATED FORWARD by 13.4.0 on first boot (rollback class)
    - volume.longhorn.io/grafana-config   # ns storage: named snapshot + fresh backup BEFORE the roll; restore path in section 5
    - snapshot.longhorn.io/grafana-pre-14-9-0   # ns storage: CREATED by 2.5 (absent 2026-12-14); deleted after the soak
    - backup.longhorn.io/grafana-pre-14-9-0     # ns storage: CREATED by 2.5 from that snapshot (absent 2026-12-14; precedent CR shape:
                                                # pre-kps-12011947-grafana-config, Completed 2026-12-01)
    - configmap/grafana           # re-rendered; data identical, labels only
    - servicemonitor/grafana      # label only; Prometheus must re-find the new pod
  shared: [monitoring]            # Grafana is a tenant of ns monitoring, not infrastructure; it restarts no shared component.
                                  # Declared because verification READS the shared monitoring instrument (Prometheus) and the
                                  # pellets (shared postgresql) / TeslaMate / InfluxDB / Elasticsearch backends via datasource health.
depends_on: []
conflicts_with:                   # ONLY this field is honoured by the scheduler. Read from every non-terminal plan 2026-12-14.
  - kube-prometheus-stack-94.7.1  # draft, exclusive: replaces kube-state-metrics; section 4 reads Prometheus (count(kube_pod_info) is a KSM series)
  - longhorn-1.13.0               # grafana-config is a Longhorn volume; this plan snapshots/backs it up and may revert/restore it
  - longhorn-priority-class-critical  # vetted sun-attended:2026-12-27, exclusive: detaches every volume incl. grafana-config
  - helm-drift-detection          # vetted sat-attended:2026-12-19: edits spec of every HelmRelease incl. grafana (same object; also
                                  # changes whether the Rung-2 manual scale-to-0 in section 5 is reverted by Flux)
  - flux-oci-chart-sources        # vetted sun-attended:2026-12-20: re-sources charts and its stage 5 ROLLS deployment/grafana
  - talos-linux-1.14.6            # blocked, exclusive: node roll evicts grafana mid-gate
  - pgvector-fleet-1.0.0          # draft: restarts the shared postgresql (pellets datasource) -> section 4 datasource-health gate unattributable
  - edot-collector-0.167.0        # draft: lists grafana-14.9.0 back ("monitoring-namespace attribution"); same namespace, same night = a
                                  # failed gate is unattributable
  - flux-fleet-0.65.0             # draft: rolls flux-operator; Step 4 of this plan depends on Flux reconciling the HR. It also
                                  # recommends sat-attended:2026-12-26: the two must NOT share that window (section 6)
  - authentik-2026.11.0           # draft: lists grafana-14.9.0 back (Grafana is its OIDC login target); this plan's Authentik
                                  # SSO-button gate shares the surface
exclusive: false
security_ref: F-ea1a5d45          # open security warning on the running grafana image ("newer upstream tag available"). Detail stays in the DB.
                                  # 13.4.0 is that newer tag and its release notes carry a Security section, so this bump is the remediation.
capability_change: true           # Grafana application MINOR with user-visible default changes (release notes v13.4.0: "Homepage: Show the
                                  # redesigned homepage to all users", "Folders: Enable starred folders for all users", "Query Editor: Promote
                                  # queryEditorNext to GA") => not a same-behaviour bump.
rollback_class: backup-restore    # 13.4.0 registers a NEW sqlite migration (source-verified, section 1); a pin revert runs 13.3.2 on a forward-migrated DB
backup_gate: "2.5: a named pre-change Longhorn snapshot grafana-pre-14-9-0 with readyToUse=true, PLUS a Longhorn Backup CR grafana-pre-14-9-0 (spec.snapshotName grafana-pre-14-9-0, label backup-volume=grafana-config) in state Completed whose status.backupCreatedAt (never metadata.creationTimestamp, which a re-sync resets) is less than 6 hours old. Both must PASS before the pin is edited. Freshness proof only - NOT a restore proof; acceptable because the plan is human-gated and section 1 states what a total DB loss costs (2 users, 2 service accounts measured 2026-12-14; every dashboard and datasource is provisioned from git)."
finding_refs: [F-c01c08c6, F-ea1a5d45]   # F-c01c08c6 version finding "grafana: chart 14.7.0 -> 14.8.0 (minor)" (PLAN lane; 14.9.0 covers it,
                                  # same appVersion 13.4.0); F-ea1a5d45 the image security warning above. Both open, verified via
                                  # policy-cli finding list --grep grafana, 2026-12-14.
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "sun-attended:2027-01-24"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED capability_change); shares only with mac-tooling-pins-2026-11 (no shared surface, no conflict): 55+90=145/180
                                  # takes LOW risk only). Recommended sat-attended:2026-12-26 (section 6)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/grafana-image-changes.md
  - docs/sops/backup.md
  - docs/sops/longhorn.md
  - docs/sops/monitoring.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-14"
premises:
  - id: live-chart-is-14.7.0
    why: "`current:` claims 14.7.0. If the HR already moved (PR #705 merged, manual bump, the 15.0.0 PR), the diff and rollback baseline are stale."
    run: kubectl get helmrelease grafana -n monitoring -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "14.7.0"
  - id: live-image-is-13.3.2-distroless
    why: "The app-delta analysis assumes the RUNNING app is 13.3.2 with no image.tag override."
    run: kubectl get deploy grafana -n monitoring -o jsonpath='{.spec.template.spec.containers[?(@.name=="grafana")].image}'
    expect_exact: "docker.io/grafana/grafana:13.3.2-distroless"
  - id: helmrelease-ready
    why: "Never stack a bump on an already-failing release (remediation retries 3 would mask the cause)."
    run: kubectl get helmrelease grafana -n monitoring -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: no-image-tag-pin-in-values
    why: "The image follows .Chart.AppVersion only while values carry no `image:` key; a pin would decouple the binary from the chart."
    run: grep -c '^    image:' kubernetes/apps/monitoring/grafana/app/helmrelease.yaml
    expect_exact: "0"
  - id: preinstall-guard-live
    why: "GF_PLUGINS_PREINSTALL_DISABLED=true is load-bearing (2026-09-12: its absence killed the bundled postgres/influxdb backends on one restart, 2.5 days of dead TeslaMate/Pellets panels). 13.4.0 ALSO adds a new preinstall entry (Grafana Assistant Onboarding app); the guard must be live BEFORE the restart."
    run: kubectl get deploy grafana -n monitoring -o jsonpath='{.spec.template.spec.containers[?(@.name=="grafana")].env[?(@.name=="GF_PLUGINS_PREINSTALL_DISABLED")].value}'
    expect_exact: "true"
  - id: target-chart-appversion-is-13.4.0
    why: "THE central fact. If 14.9.0 is repackaged with another appVersion the analysis is void. A failure here can also mean a stale local index: run `helm repo update grafana-community` and re-check before concluding."
    run: helm show chart grafana-community/grafana --version 14.9.0 | grep '^appVersion:'
    expect_exact: "appVersion: 13.4.0"
  - id: container-set-baseline
    why: "Verification asserts the pod keeps exactly these three containers. Baseline must hold before the change."
    run: kubectl get pod -n monitoring -l app.kubernetes.io/name=grafana -o jsonpath='{.items[*].spec.containers[*].name}'
    expect_exact: "grafana-sc-dashboard grafana-sc-datasources grafana"
  - id: grafana-volume-healthy
    why: "The backup gate and the section 5 snapshot revert / restore both assume the Longhorn volume is attached and healthy."
    run: kubectl get volume grafana-config -n storage -o jsonpath='{.status.state} {.status.robustness}'
    expect_exact: "attached healthy"
---

# grafana: chart 14.7.0 -> 14.9.0 (Grafana 13.3.2 -> 13.4.0, application minor)

## 1) Summary & why held

**Held by** the `*grafana*` deny rule (`max: patch`) in `runbooks/auto-update-policy.yaml`: "chart minors can move appVersion
... which crosses forward-only sqlite migrations and downgrades the rollback from git-revert to restore-from-backup". For
14.9.0 that hazard is **real, not hypothetical**: the chart minor moves the Grafana application minor.

**(1) Live state (measured 2026-12-14).** HelmRelease `monitoring/grafana` spec + history[0] chart 14.7.0, appVersion 13.3.2,
Ready, lastDeployed 2026-12-01T09:18Z. One pod `grafana-8ff99f457-wmvhj` 3/3, 0 restarts, on k8s-nuc14-02.
`deploymentStrategy: Recreate`, PVC `grafana-config` (1Gi, RWO, `longhorn-static`), volume attached/healthy, newest Completed
backup `backup-e4c2ba93fd5a4937` at 2026-12-13T23:01Z. API: `/api/health` 13.3.2 database ok; 18 datasource plugins;
89 dashboards; 8 datasources (`TeslaMate, alertmanager, elasticsearch, elasticsearch-otel-logs, influxdb, pellets, prometheus,
unpoller-influxdb`), every one `/health` OK except alertmanager (no backend health: "Plugin unavailable", checked via proxy
instead); 5 app plugins (`grafana-advisor-app, grafana-lokiexplore-app, grafana-metricsdrilldown-app, grafana-pyroscope-app,
grafana-exploretraces-app`), all PVC-resident (see (4)); Authentik OAuth button present; 2 users, 2 service accounts. Prometheus: `up{job="grafana"}`=1,
`grafana_build_info{version="13.3.2"}`, `count(grafana_plugin_build_info{plugin_type="datasource"})`=14,
`grafana_stat_totals_dashboard`=89. `[log] mode = console` and `preinstall_auto_update = false` in the live ConfigMap.

**(2) Chart delta 14.7.0 -> 14.9.0** (both pulled from `grafana-community.github.io/helm-charts`, `diff -ru`):
```
14.9.0  appVersion 13.4.0   <- target (PR #705)
14.8.0  appVersion 13.4.0
14.7.1  appVersion 13.3.2   (patch PR #662, also open; superseded by this plan)
14.7.0  appVersion 13.3.2   <- live
15.0.0  appVersion 13.4.0   (chart MAJOR, PR #725 - NOT this plan)
```
Source diff: `Chart.yaml` (appVersion 13.3.2 -> 13.4.0, sources order), README sources line, and `values.yaml` one line
(`curlimages/curl` tag 8.23.0 -> 8.24.0). Templates/RBAC byte-identical. `helm template` with OUR `spec.values`, 14.7.0 vs
14.9.0: only `helm.sh/chart` + `app.kubernetes.io/version` labels and two image lines:
`curlimages/curl:8.23.0 -> 8.24.0` (init container `download-dashboards`, which we use for the url/gnetId dashboards) and
`grafana/grafana:13.3.2-distroless -> 13.4.0-distroless`. Env, volumes, sidecars (k8s-sidecar 2.14.3), selectors, ConfigMap
data unchanged.

**(3) Grafana 13.4.0 release notes** (`gh release view v13.4.0 -R grafana/grafana`, published 2026-12-08):
- **Security** section (one fix; identifier intentionally not copied; see `security_ref` F-ea1a5d45).
- **Breaking changes**, exactly one: *"Annotations: Drop deprecated alertId annotations query parameter and add support for
  alertUID (#135813)"*. Impact here: none found - `grep -rn -i alertId kubernetes runbooks` and `grep -rn api/annotations`
  return nothing outside plans, and we run 0 Grafana alert rules (`handleGrafanaManagedAlerts: false`).
- *"Plugins: Preinstall Grafana Assistant Onboarding app (#139549)"* - a NEW preinstall entry. With
  `GF_PLUGINS_PREINSTALL_DISABLED=true` it must NOT be installed; section 4 asserts the app-plugin set is unchanged and the
  log holds no read-only-fs/unlinkat lines (the 2026-09-12 failure signature).
- *"Server: Prefer the system time zone database over a bundled copy (#139395)"* - on distroless the bundled copy remains the
  fallback; dashboards render in browser time. No action; noted so a TZ oddity after the roll is attributed correctly.
- User-visible defaults: redesigned homepage for all users, starred folders for all users, queryEditorNext GA,
  Jaeger exporter deprecated (we configure no tracing). Hence `capability_change: true`.
- **Schema.** The notes do not say; the source does. `pkg/services/sqlstore/migrations/migrations.go` at `v13.3.2` vs
  `v13.4.0` (`gh api .../contents/...?ref=`): one added registration, `accesscontrol.AddReceiverUIDPermissionsMigration(mg)`
  (migration id "copy receiver permissions to the uids of receivers",
  `pkg/services/sqlstore/migrations/accesscontrol/receiver_uid_permissions.go`). It is a code migration that runs on sqlite,
  COPIES receiver-scoped permission rows to uid scopes and *"The previous permissions are kept"* - additive. So the first
  13.4.0 boot WILL record at least one new migration (`performed>=1` on the main migrator), and the rollback class is
  backup-restore by consequence. The additive shape makes it likely (not proven) that 13.3.2 still boots on the migrated DB,
  which is why Rung 1 of section 5 is expected to suffice. Sub-migrations registered inside other packages were not diffed;
  the section 4 gate therefore requires `>=1`, not an exact number.

**(4) Plugin trap (memory: grafana preinstall kills bundled plugins).** Every Grafana restart on this distroless,
read-only-root image is non-neutral unless the preinstall guard is live. It is live (premise), and section 2.8 measures what
the 13.4.0 IMAGE ships off-PVC against a 13.3.2 control. That pre-flight measures what the live pod counts for the DATASOURCE
COUNT only (18 both ways; the 13.3.2 control proves it); a drop to 13 is the measured 2026-09-12 signature. It does NOT
measure the APP plugins: all 5 live apps sit on the PVC, not in the image (measured 2026-12-14:
`kubectl exec deploy/grafana -c grafana -- grafana cli --pluginsDir /var/lib/grafana/plugins plugins ls` lists the 5 apps plus
`mysql`, `zipkin`, `elasticsearch`; the image's `/usr/share/grafana/data/plugins-bundled` holds 15 plugins and no app). An
emptyDir pre-flight pod therefore reports none of them, so section 4 compares the app set to the LIVE 2.7 baseline
`BASE_APPS`, never to the pre-flight.

**PVC copies shadow the bundled backends.** The live API reports `elasticsearch` 12.8.2, `mysql` 13.1.2, `zipkin` 12.4.6 (the
PVC copies), while the 13.3.2 image bundles 12.9.7, 13.1.4 and 12.4.13 (measured 2026-12-14). Grafana loads the PVC copy and
skips the bundled one, so this bump does NOT update those three datasource backends; it updates every other bundled backend.
Pruning the stale PVC copies is out of scope (a plugin-dir change on a PVC is its own plan; the preinstall guard is why they
are not refreshed).

**Data at stake if the sqlite DB is lost:** 2 users (re-created on next SSO login), 2 service accounts + their tokens
(names recorded in 2.7, must be re-issued), per-user stars/preferences. All dashboards, all datasources and SSO come from git
or the sidecars.

**Verdict.** `risk: medium`, `capability_change: true`, `rollback_class: backup-restore`, no reboot, ~55 min.
Derives HUMAN-GATED: operator GO required, attended slot only; never the unattended nightly (low risk only), never SD-10.

## 2) Pre-checks

Run the premises first: `.venv/bin/python3 runbooks/plan-premises.py grafana-14.9.0 --require-premises` (all PASS).
Then in order; do not start section 3 unless each prints the stated result:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen

# 2.1 Refresh the helm index and confirm the target.
helm repo update grafana-community
helm show chart grafana-community/grafana --version 14.9.0 | grep -E '^(version|appVersion):'
# expect exactly: appVersion: 13.4.0 / version: 14.9.0   (anything else: STOP, plan is void)

# 2.2 Target images exist (Docker Hub rate-limited the planning session with 429, so this was NOT verified in planning).
for i in grafana/grafana:13.4.0-distroless curlimages/curl:8.24.0; do
  r=${i%%:*}; t=${i##*:}
  T=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$r:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
  curl -s -o /dev/null -w "$i %{http_code}\n" -I -H "Authorization: Bearer $T" \
    -H 'Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json' \
    "https://registry-1.docker.io/v2/$r/manifests/$t"
done
# PASS = both lines end in 200. 404 = STOP. 429/000 = retry later; never proceed on an unverified tag (2.8 also pulls it).

# 2.3 Renovate PRs. #705 exists ON PURPOSE and proposes exactly this plan's line.
gh pr list --state open --search grafana --json number,title --jq '.[]|[.number,.title]|@tsv'
# PASS = the grafana lines are a subset of: 705 (14.7.0 → 14.9.0), 662 (14.7.0 → 14.7.1), 725 (14.7.0 → 15.0.0).
# STOP = #705 retargeted to anything other than 14.9.0 (refresh the plan first), or a new grafana PR not in that list.
# Do NOT merge #705 AND hand-edit; do NOT close #705/#662 first. #725 (chart major) stays open, untouched.

# 2.4 Release Ready, pod healthy, zero restarts.
flux get helmrelease grafana -n monitoring
kubectl get pod -n monitoring -l app.kubernetes.io/name=grafana -o jsonpath='{.items[0].status.containerStatuses[*].restartCount}{"\n"}'   # 0 0 0

# 2.5 BACKUP GATE (rollback class backup-restore). Nightly Longhorn backups run 23:00 UTC (CronJob storage/daily-backup-all-volumes,
#     schedule `0 23 * * *`, verified 2026-12-14). An attended 09:00 slot sees that backup ~10 h old, so this plan ALWAYS takes
#     its own: (a) a named snapshot, (b) a single-volume Backup CR FROM that snapshot, (c) a freshness gate on the named backup.
#     Do NOT trigger the all-volumes CronJob just for this. Executor-owned applies (two longhorn.io CRs, ns storage).
#     Freshness is keyed on status.backupCreatedAt, NEVER metadata.creationTimestamp: 5 of the 13 grafana-config Backup CRs
#     (2026-12-14) carry a creationTimestamp of 2026-01-05 over a backupCreatedAt from 2025-05 .. 2026-01-04 (re-synced CRs), so
#     a re-sync can make a stale backup look fresh.
# (a) Named pre-change snapshot (CRD snapshots.longhorn.io verified to exist 2026-12-14).
cat <<'YAML' | kubectl apply -f -
apiVersion: longhorn.io/v1beta2
kind: Snapshot
metadata:
  name: grafana-pre-14-9-0
  namespace: storage
spec:
  volume: grafana-config
  createSnapshot: true
YAML
for i in $(seq 1 30); do
  r=$(kubectl get snapshots.longhorn.io grafana-pre-14-9-0 -n storage -o jsonpath='{.status.readyToUse}'); [ "$r" = true ] && break; sleep 5
done
kubectl get snapshots.longhorn.io grafana-pre-14-9-0 -n storage -o jsonpath='{.status.readyToUse} {.status.creationTime}{"\n"}'
# PASS (a) = "true <timestamp>". Otherwise STOP.
# (b) Backup of exactly that snapshot. Same CR shape as the Completed precedent pre-kps-12011947-grafana-config (2026-12-01).
cat <<'YAML' | kubectl apply -f -
apiVersion: longhorn.io/v1beta2
kind: Backup
metadata:
  name: grafana-pre-14-9-0
  namespace: storage
  labels:
    backup-volume: grafana-config
spec:
  snapshotName: grafana-pre-14-9-0
YAML
for i in $(seq 1 60); do
  st=$(kubectl get backups.longhorn.io grafana-pre-14-9-0 -n storage -o jsonpath='{.status.state}'); [ "$st" = Completed ] && break
  [ "$st" = Error ] && break; sleep 10
done
kubectl get backups.longhorn.io grafana-pre-14-9-0 -n storage -o jsonpath='{.status.state} {.status.backupCreatedAt} {.status.error}{"\n"}'
# (c) Freshness gate on the NAMED backup, by status.backupCreatedAt.
python3 - grafana-pre-14-9-0 <<'PY'
import subprocess,json,sys,datetime as d
name=sys.argv[1]
o=json.loads(subprocess.check_output(["kubectl","get","backups.longhorn.io","-n","storage","-l","backup-volume=grafana-config","-o","json"],text=True))
ts=lambda s:d.datetime.fromisoformat(s.replace("Z","+00:00"))
now=d.datetime.now(d.timezone.utc)
done=sorted([b for b in o["items"] if b.get("status",{}).get("state")=="Completed" and b["status"].get("backupCreatedAt")],key=lambda b:ts(b["status"]["backupCreatedAt"]))
if done: print("newest Completed by backupCreatedAt:",done[-1]["metadata"]["name"],"age %.1f h"%((now-ts(done[-1]["status"]["backupCreatedAt"])).total_seconds()/3600))
b=[x for x in o["items"] if x["metadata"]["name"]==name]
if not b: print("BACKUP_MISSING",name); raise SystemExit(1)
s=b[0].get("status",{})
if s.get("state")!="Completed" or not s.get("backupCreatedAt"): print("BACKUP_NOT_COMPLETED",name,s.get("state")); raise SystemExit(1)
age=(now-ts(s["backupCreatedAt"])).total_seconds()/3600
print(name,"backupCreatedAt",s["backupCreatedAt"],"(metadata.creationTimestamp",b[0]["metadata"]["creationTimestamp"]+", NOT used) age %.1f h"%age)
print("BACKUP_OK" if age<6 else "BACKUP_TOO_OLD"); raise SystemExit(0 if age<6 else 1)
PY
# PASS 2.5 = snapshot "true <ts>" AND the last line BACKUP_OK (exit 0). BACKUP_MISSING / BACKUP_NOT_COMPLETED / BACKUP_TOO_OLD
# or a state of Error = STOP, edit nothing. Gate proven to fail 2026-12-14 (same code, name as argument): the newest daily
# backup-e4c2ba93fd5a4937 printed "age 9.4 h / BACKUP_TOO_OLD" exit 1; the re-synced backup-fd6016141e714c0a printed
# BACKUP_TOO_OLD (age 8252.9 h) although its creationTimestamp is a re-sync date; a synthetic CR with creationTimestamp=now and
# an old backupCreatedAt printed BACKUP_TOO_OLD (the old creationTimestamp-keyed gate would have printed BACKUP_OK); the absent
# name printed BACKUP_MISSING exit 1; a synthetic fresh CR printed BACKUP_OK exit 0.

# 2.6 Prometheus settled (it is this plan's instrument; Step 0 of the same window may have applied a kps bump).
python3 - <<'PY'
import subprocess,json,datetime as d
def k(*a): return subprocess.check_output(["kubectl",*a],text=True)
h=json.loads(k("get","helmrelease","kube-prometheus-stack","-n","monitoring","-o","json"))["status"]["history"][0]
age=(d.datetime.now(d.timezone.utc)-d.datetime.fromisoformat(h["lastDeployed"].replace("Z","+00:00"))).total_seconds()/60
cs=json.loads(k("get","pod","prometheus-kube-prometheus-stack-0","-n","monitoring","-o","json"))["status"]["containerStatuses"]
ready=bool(cs) and all(c["ready"] for c in cs)
print("kps",h["chartVersion"],h["status"],"deployed %.0f min ago"%age,"| prometheus ready:",ready)
print("KPS_SETTLED" if h["status"]=="deployed" and age>30 and ready else "KPS_NOT_SETTLED - wait 30 min or defer")
PY

# 2.7 BASELINES - taken AFTER Step 0 of this window (record every line).
U=$(kubectl get secret grafana-admin-secret -n monitoring -o jsonpath='{.data.admin-user}' | base64 -d)
PW=$(kubectl get secret grafana-admin-secret -n monitoring -o jsonpath='{.data.admin-password}' | base64 -d)
kubectl port-forward -n monitoring svc/grafana 33001:80 >/dev/null 2>&1 &
PF=$!; sleep 5
echo "BASE_PLUGINS=$(curl -s -u "$U:$PW" 'http://127.0.0.1:33001/api/plugins?embedded=0&type=datasource' | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))')"   # 2026-12-14: 18
echo "BASE_DASH=$(curl -s -u "$U:$PW" 'http://127.0.0.1:33001/api/search?type=dash-db&limit=1000' | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))')"       # 2026-12-14: 89
echo "BASE_APPS=$(curl -s -u "$U:$PW" 'http://127.0.0.1:33001/api/plugins?embedded=0&type=app' | python3 -c 'import sys,json; print(",".join(sorted(x["id"] for x in json.load(sys.stdin))))')"
#   2026-12-14: grafana-advisor-app,grafana-exploretraces-app,grafana-lokiexplore-app,grafana-metricsdrilldown-app,grafana-pyroscope-app
#   (PVC-resident apps; section 4 compares against THIS value in every mode)
curl -s -u "$U:$PW" 'http://127.0.0.1:33001/api/serviceaccounts/search?perpage=100' | python3 -c 'import sys,json; print("SERVICE_ACCOUNTS:",[s["name"] for s in json.load(sys.stdin)["serviceAccounts"]])'
kill $PF; wait $PF 2>/dev/null
P=/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query
echo "BASE_PROMDS=$(kubectl get --raw "$P?query=count%28grafana_plugin_build_info%7Bplugin_type%3D%22datasource%22%7D%29" | python3 -c 'import sys,json; print(json.load(sys.stdin)["data"]["result"][0]["value"][1])')"   # 2026-12-14: 14
# GATE: BASE_PLUGINS must be 18. Lower = Grafana is ALREADY degraded (09-12 signature is 13): STOP, fix first.
# GATE: BASE_APPS must be non-empty and contain no id matching *assistant*. Otherwise STOP (the guard is already bypassed).

# 2.8 PRE-FLIGHT the candidate image OFF the live PVC (docs/sops/grafana-image-changes.md section 8 B, distroless form).
#     Throwaway pods with NO grafana-config mount: what they report is what the IMAGE ships. 13.3.2 is the CONTROL and must
#     equal BASE_PLUGINS: that proves the method counts what the live pod counts for the DATASOURCE COUNT ONLY. It does NOT
#     hold for app plugins (all 5 live apps are on the PVC, none in the image), so the app list printed here is
#     INFORMATION ONLY and section 4 compares apps to BASE_APPS from 2.7. Same hardening as the live container so a
#     read-only-fs installer failure reproduces; GF_LOG_MODE=console because the default file log path is on the RO root.
#     Executor-owned cluster mutation (kubectl run); NOT rehearsed in this read-only planning session. Same script passed review
#     in grafana-14.1.0 (2026-10-30) with tags 13.2.4/13.3.0; only the TAG list changed.
S=${TMPDIR:-/tmp}
cat > "$S/grafana-preflight.sh" <<'EOF2'
#!/usr/bin/env bash
set -u
S=${S:-${TMPDIR:-/tmp}}
ADMINPW=$(python3 -c 'import secrets; print(secrets.token_urlsafe(18))')
PF=
cleanup() {
  [ -n "$PF" ] && kill "$PF" 2>/dev/null
  kubectl delete pod -n monitoring -l app.kubernetes.io/component=grafana-preflight --ignore-not-found --wait=false >/dev/null 2>&1
  rm -f "$S"/grafana-preflight-*.json
}
trap cleanup EXIT
for TAG in 13.3.2 13.4.0; do
  N=grafana-preflight-${TAG//./-}
  python3 - "$N" "$TAG" "$ADMINPW" > "$S/$N.json" <<'PY'
import json,sys
n,tag,pw=sys.argv[1:4]
print(json.dumps({"spec":{
 "securityContext":{"runAsUser":472,"runAsGroup":472,"runAsNonRoot":True,"fsGroup":472},
 "containers":[{"name":n,"image":"docker.io/grafana/grafana:%s-distroless"%tag,
  "env":[{"name":"GF_PLUGINS_PREINSTALL_DISABLED","value":"true"},{"name":"GF_LOG_MODE","value":"console"},{"name":"GF_SECURITY_ADMIN_PASSWORD","value":pw},
         {"name":"GF_PATHS_DATA","value":"/var/lib/grafana"},{"name":"GF_UNIFIED_STORAGE_INDEX_PATH","value":"/var/lib/grafana-search"}],
  "ports":[{"containerPort":3000}],
  "readinessProbe":{"httpGet":{"path":"/api/health","port":3000},"periodSeconds":5,"failureThreshold":30},
  "securityContext":{"readOnlyRootFilesystem":True,"allowPrivilegeEscalation":False,"privileged":False,
                     "capabilities":{"drop":["ALL"]},"seccompProfile":{"type":"RuntimeDefault"}},
  "volumeMounts":[{"name":"tmp","mountPath":"/tmp"},{"name":"data","mountPath":"/var/lib/grafana"},{"name":"search","mountPath":"/var/lib/grafana-search"}]}],
 "volumes":[{"name":"tmp","emptyDir":{}},{"name":"data","emptyDir":{}},{"name":"search","emptyDir":{}}]}}))
PY
  kubectl run "$N" -n monitoring --image="docker.io/grafana/grafana:${TAG}-distroless" --restart=Never \
    --labels=app.kubernetes.io/component=grafana-preflight --overrides="$(cat "$S/$N.json")" || exit 1
  kubectl wait pod/"$N" -n monitoring --for=condition=Ready --timeout=180s || { kubectl logs "$N" -n monitoring --tail=30; echo "PREFLIGHT_NOT_READY $TAG - infrastructure failure, NOT a plugin verdict"; exit 1; }
  kubectl port-forward -n monitoring pod/"$N" 33002:3000 >/dev/null 2>&1 &
  PF=$!
  code=000
  for i in $(seq 1 60); do code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:33002/api/health); [ "$code" = 200 ] && break; sleep 2; done
  [ "$code" = 200 ] || { kubectl logs "$N" -n monitoring --tail=30; echo "PREFLIGHT_NOT_READY $TAG (/api/health=$code) - NOT a plugin verdict"; exit 1; }
  n=$(curl -s -u admin:"$ADMINPW" 'http://127.0.0.1:33002/api/plugins?embedded=0&type=datasource' | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))')
  apps=$(curl -s -u admin:"$ADMINPW" 'http://127.0.0.1:33002/api/plugins?embedded=0&type=app' | python3 -c 'import sys,json; print(",".join(sorted(x["id"] for x in json.load(sys.stdin))) or "-")')
  shadow=$(curl -s -u admin:"$ADMINPW" 'http://127.0.0.1:33002/api/plugins?embedded=0&type=datasource' | python3 -c 'import sys,json; i={x["id"] for x in json.load(sys.stdin)}; print(",".join(p for p in ("elasticsearch","mysql","zipkin") if p not in i) or "-")')
  ro=$(kubectl logs "$N" -n monitoring | grep -i -c -e 'read-only file system' -e 'unlinkat')
  echo "PREFLIGHT $TAG datasource plugins: $n   read-only-fs/unlinkat log lines: $ro   PVC-shadowed ids absent from image: $shadow   apps (info only): $apps"
  kill "$PF" 2>/dev/null; PF=
  kubectl delete pod "$N" -n monitoring --wait=true
done
EOF2
bash -n "$S/grafana-preflight.sh" && S="$S" bash "$S/grafana-preflight.sh"
# PASS = 13.3.2 control datasource count == BASE_PLUGINS (18) AND 13.4.0 count >= 18 AND both read-only-fs counts 0 AND
# 13.4.0 "PVC-shadowed ids absent from image: -".
# Record the 13.4.0 datasource count as PREFLIGHT_PLUGINS (section 4 expect mode requires it).
# 13.4.0 BELOW 18 = it ships fewer datasource backends: STOP. A PVC-shadowed id (elasticsearch/mysql/zipkin) ABSENT from the
# 13.4.0 image = the live pod would still load the PVC copy, so the live count would exceed the pre-flight: STOP and re-plan
# (do not hand-adjust PREFLIGHT_PLUGINS in the window). The app list is NOT a gate here (emptyDir pod, apps are PVC-resident);
# an *assistant* id in it would only show the image BUNDLES that app - section 4 still FAILs if it appears on the live pod,
# which is an operator decision, not a silent accept. PREFLIGHT_NOT_READY = infrastructure failure: re-run once, then STOP.

# 2.9 Save the section 4 script (file write only) and rehearse it on the CURRENT state. MIGRATIONS=skip is for THIS rehearsal
#     ONLY: the long-running pod's log has rotated past its boot (2026-12-14: 4,4xx lines starting 2026-12-13T06:38Z, 0
#     'migrations completed' lines, no unified-storage line), so `none` would FAIL a healthy pod.
#   EXPECT_CHART=14.7.0 EXPECT_APP=13.3.2 MIGRATIONS=skip BASE_PLUGINS=<2.7> BASE_DASH=<2.7> BASE_PROMDS=<2.7> BASE_APPS=<2.7> bash "$S/grafana-verify.sh"
# It must print ALL GATES PASS and one "SKIP  migrations/unified-storage (log rotated: N lines since <ts>)" line. If not, the
# pre-state is already degraded: STOP, edit nothing. (Rehearsed read-only 2026-12-14 with this exact script: ALL GATES PASS, exit 0.)
```

## 3) Steps (GitOps)

No alert silence: no Grafana-specific PrometheusRule exists in the repo; outage is ~1-3 min (Recreate, first-boot migration,
init-container dashboard fetch).

1. Edit the chart pin. Dry-tested 2026-12-14 on a scratch copy with macOS BSD sed; resulting diff is exactly:
   ```
   11c11
   <       version: 14.7.0
   ---
   >       version: 14.9.0
   ```
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   sed -i '' 's/^\(      version: \)14\.7\.0$/\114.9.0/' kubernetes/apps/monitoring/grafana/app/helmrelease.yaml
   git diff --stat kubernetes/apps/monitoring/grafana/app/helmrelease.yaml    # 1 file, 1 insertion, 1 deletion
   ```
2. With the Edit tool add to the dated history block, directly above `    deploymentStrategy:` (keep all prior history):
   ```
       # 2026-12-xx: chart 14.9.0 - Grafana 13.3.2 -> 13.4.0 (APPLICATION minor: new sqlite migration
       # "copy receiver permissions to the uids of receivers" runs on first boot; rollback class backup-restore).
       # Render diff under our values = labels + grafana image + download-dashboards curl 8.23.0 -> 8.24.0.
       # Pre-change Longhorn snapshot grafana-pre-14-9-0. Plan grafana-14.9.0, PR #705.
   ```
   `git diff` must show only the version line and these comment lines.
3. Commit (shell WITHOUT `SWEEP_PG_DSN` sourced), verify subject, push:
   ```bash
   git commit --only kubernetes/apps/monitoring/grafana/app/helmrelease.yaml \
     -m "chore(grafana): chart 14.7.0 -> 14.9.0 (Grafana 13.3.2 -> 13.4.0, forward-only sqlite migration) [plan grafana-14.9.0, PR #705, findings F-c01c08c6 F-ea1a5d45]"
   git log -1 --format=%s     # must be exactly the line above; amend BEFORE push if another session's message landed
   git show --stat HEAD       # exactly one file
   git push
   ```
4. Confirm the pin landed: `kubectl get helmrelease grafana -n monitoring -o jsonpath='{.spec.chart.spec.version}{"\n"}'` -> `14.9.0`.
   Only if still 14.7.0 after 10 min: `flux reconcile helmrelease grafana -n monitoring --with-source`.
5. Watch the single Recreate roll:
   ```bash
   kubectl rollout status deployment/grafana -n monitoring --timeout=420s
   kubectl get pods -n monitoring -l app.kubernetes.io/name=grafana     # NEW pod name, 3/3, restarts 0
   ```
   `rollout status` can green-light the old generation; section 4 independently asserts image, `/api/health` version, the
   pod's `app.kubernetes.io/version` label (exactly one pod, `13.4.0`) and the Deployment's `helm.sh/chart` label
   (`grafana-14.9.0`). The pod template carries no `helm.sh/chart` label since chart 14.4.0 (live pod and the 14.9.0 render,
   both checked 2026-12-14), so the chart is read from the Deployment.
6. Wait 90 s after the pod is Ready (scrape interval), then run section 4.
7. After a green section 4: `gh pr view 705 --json state --jq .state` -> `CLOSED` after Renovate's next run (also #662). If still
   OPEN with the 14.9.0 title after that run, close it with a comment naming the bump commit. Leave #725 (15.0.0) alone.

## 4) Verification

Floor: HR Ready at 14.9.0, new pod 3/3. The CONTENTS gates are in one script so none can be skipped; it exits non-zero on any FAIL.

```bash
S=${TMPDIR:-/tmp}; cat > "$S/grafana-verify.sh" <<'EOF'
#!/usr/bin/env bash
# post-change:
#   EXPECT_CHART=14.9.0 EXPECT_APP=13.4.0 MIGRATIONS=expect BASE_PLUGINS=18 BASE_DASH=89 BASE_PROMDS=14 BASE_APPS=<2.7> PREFLIGHT_PLUGINS=<2.8> bash grafana-verify.sh
# 2.9 rehearsal against the LONG-RUNNING pod (log rotated, migration lines gone):
#   EXPECT_CHART=14.7.0 EXPECT_APP=13.3.2 MIGRATIONS=skip BASE_PLUGINS=18 BASE_DASH=89 BASE_PROMDS=14 BASE_APPS=<2.7> bash grafana-verify.sh
# rollback check (FRESH 13.3.2 pod after a revert):
#   EXPECT_CHART=14.7.0 EXPECT_APP=13.3.2 MIGRATIONS=none BASE_PLUGINS=18 BASE_DASH=89 BASE_PROMDS=14 BASE_APPS=<2.7> bash grafana-verify.sh
fail=0
ok()  { echo "PASS  $1"; }
bad() { echo "FAIL  $1"; fail=1; }
: "${EXPECT_CHART:?}" "${EXPECT_APP:?}" "${MIGRATIONS:?none|skip|expect}" "${BASE_PLUGINS:?}" "${BASE_DASH:?}" "${BASE_PROMDS:?}" "${BASE_APPS:?record in 2.7}"
case "$MIGRATIONS" in none|skip|expect) ;; *) echo "MIGRATIONS must be none|skip|expect, got '$MIGRATIONS'"; exit 2;; esac
[ "$MIGRATIONS" = expect ] && : "${PREFLIGHT_PLUGINS:?run 2.8 first}"

# V1 identity: release, image, pod generation, container set, readiness, restarts
c=$(kubectl get helmrelease grafana -n monitoring -o jsonpath='{.status.history[0].chartVersion} {.status.conditions[?(@.type=="Ready")].status}')
[ "$c" = "$EXPECT_CHART True" ] && ok "HR chart/Ready: $c" || bad "HR chart/Ready: got '$c' want '$EXPECT_CHART True'"
img=$(kubectl get deploy grafana -n monitoring -o jsonpath='{.spec.template.spec.containers[?(@.name=="grafana")].image}')
[ "$img" = "docker.io/grafana/grafana:$EXPECT_APP-distroless" ] && ok "image $img" || bad "image '$img' want docker.io/grafana/grafana:$EXPECT_APP-distroless"
# The pod template carries NO helm.sh/chart label since chart 14.4.0: identify the pod by its app version label
# (single word = exactly one pod) and the chart by the Deployment's own helm.sh/chart label.
pav=$(kubectl get pod -n monitoring -l app.kubernetes.io/name=grafana -o jsonpath='{.items[*].metadata.labels.app\.kubernetes\.io/version}')
[ "$pav" = "$EXPECT_APP" ] && ok "pod app version label $pav" || bad "pod app version label '$pav' want $EXPECT_APP (old pod, or two pods)"
dcl=$(kubectl get deploy grafana -n monitoring -o jsonpath='{.metadata.labels.helm\.sh/chart}')
[ "$dcl" = "grafana-$EXPECT_CHART" ] && ok "deployment chart label $dcl" || bad "deployment chart label '$dcl' want grafana-$EXPECT_CHART"
names=$(kubectl get pod -n monitoring -l app.kubernetes.io/name=grafana -o jsonpath='{.items[*].spec.containers[*].name}')
[ "$names" = "grafana-sc-dashboard grafana-sc-datasources grafana" ] && ok "containers: $names" || bad "container set changed: '$names'"
rdy=$(kubectl get pod -n monitoring -l app.kubernetes.io/name=grafana -o jsonpath='{.items[*].status.containerStatuses[*].ready}')
[ "$rdy" = "true true true" ] && ok "3/3 ready" || bad "readiness '$rdy'"
rc=$(kubectl get pod -n monitoring -l app.kubernetes.io/name=grafana -o jsonpath='{.items[*].status.containerStatuses[*].restartCount}')
[ "$rc" = "0 0 0" ] && ok "restartCount 0 0 0" || bad "restartCount '$rc'"

# V2 the preinstall guard survived
pv=$(kubectl get deploy grafana -n monitoring -o jsonpath='{.spec.template.spec.containers[?(@.name=="grafana")].env[?(@.name=="GF_PLUGINS_PREINSTALL_DISABLED")].value}')
[ "$pv" = "true" ] && ok "GF_PLUGINS_PREINSTALL_DISABLED=true" || bad "GF_PLUGINS_PREINSTALL_DISABLED='$pv'"
kubectl get cm grafana -n monitoring -o jsonpath='{.data.grafana\.ini}' | grep -q '^preinstall_auto_update = false' && ok "ini preinstall_auto_update=false" || bad "ini preinstall_auto_update missing"

# V3 migrations + plugin-installer errors (log must be non-empty: each migrator prints a 'migrations completed' line)
L=$(kubectl logs -n monitoring deploy/grafana -c grafana)
nz=$(printf '%s\n' "$L" | grep -c 'migrations completed.*performed=[1-9]')
z=$(printf '%s\n' "$L" | grep -c 'migrations completed.*performed=0')
tot=$(printf '%s\n' "$L" | grep -c 'migrations completed.*performed=')
errm=$(printf '%s\n' "$L" | grep -i -c -e 'level=error.*migrat' -e 'migrat.*level=error' -e 'migration failed')
if [ "$MIGRATIONS" = skip ]; then
  # 2.9 rehearsal ONLY: the long-running pod's log has rotated past its boot, so the boot lines cannot be read.
  first=$(printf '%s\n' "$L" | head -1 | grep -o 't=[^ ]*' | head -1)
  echo "SKIP  migrations/unified-storage (log rotated: $(printf '%s\n' "$L" | wc -l | tr -d ' ') lines since ${first#t=})"
elif [ "$MIGRATIONS" = none ]; then
  { [ "$nz" = 0 ] && [ "$z" -ge 4 ]; } && ok "migrations: performed=0 x$z, nonzero x$nz" || bad "migrations: performed=0 x$z nonzero x$nz (need 0 and >=4)"
else
  echo "INFO  migrations this boot: lines=$tot performed=0 x$z performed>0 x$nz errors=$errm (RECORD in the window report)"
  { [ "$tot" -ge 4 ] && [ "$nz" -ge 1 ] && [ "$errm" = 0 ]; } && ok "migrations: $tot migrators completed, $nz did work, no errors" || bad "migrations: lines=$tot nonzero=$nz errors=$errm (need >=4, >=1, 0)"
fi
if [ "$MIGRATIONS" != skip ]; then
  printf '%s\n' "$L" | grep -q 'Unified storage migrations completed successfully' && ok "unified storage migrations completed" || bad "no 'Unified storage migrations completed successfully' line"
fi
ro=$(printf '%s\n' "$L" | grep -i -c -e 'read-only file system' -e 'unlinkat')
[ "$ro" = 0 ] && ok "no read-only-fs plugin-installer errors" || bad "plugin-installer read-only-fs errors x$ro"

# V4 CONTENTS via the API
U=$(kubectl get secret grafana-admin-secret -n monitoring -o jsonpath='{.data.admin-user}' | base64 -d)
PW=$(kubectl get secret grafana-admin-secret -n monitoring -o jsonpath='{.data.admin-password}' | base64 -d)
kubectl port-forward -n monitoring svc/grafana 33001:80 >/dev/null 2>&1 &
PF=$!; sleep 5
A="http://127.0.0.1:33001"
hv=$(curl -s -u "$U:$PW" "$A/api/health" | python3 -c 'import sys,json; print(json.load(sys.stdin).get("version"))' 2>/dev/null)
[ "$hv" = "$EXPECT_APP" ] && ok "/api/health version $hv" || bad "/api/health version '$hv' want $EXPECT_APP"
np=$(curl -s -u "$U:$PW" "$A/api/plugins?embedded=0&type=datasource" | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))' 2>/dev/null)
if [ "$MIGRATIONS" = expect ]; then want=$PREFLIGHT_PLUGINS; else want=$BASE_PLUGINS; fi
{ [ "$np" = "$want" ] && [ "$np" -ge "$BASE_PLUGINS" ] 2>/dev/null; } && ok "datasource plugins = $np (want $want, baseline $BASE_PLUGINS)" || bad "datasource plugins = '$np' want $want (13 = the 2026-09-12 preinstall-killer signature)"
apps=$(curl -s -u "$U:$PW" "$A/api/plugins?embedded=0&type=app" | python3 -c 'import sys,json; print(",".join(sorted(x["id"] for x in json.load(sys.stdin))))' 2>/dev/null)
# Compared to the LIVE 2.7 baseline in every mode: the 5 apps live on the PVC (/var/lib/grafana/plugins), not in the image.
adiff=$(python3 -c 'import sys; a=set(filter(None,sys.argv[1].split(","))); b=set(filter(None,sys.argv[2].split(","))); print("added=%s removed=%s" % (",".join(sorted(a-b)) or "-", ",".join(sorted(b-a)) or "-"))' "$apps" "$BASE_APPS")
if [ "$apps" = "$BASE_APPS" ]; then ok "app plugins = BASE_APPS ($apps)"
else case "$apps" in *assistant*) bad "app plugins changed: $adiff - an *assistant* app = preinstall guard BYPASSED";; *) bad "app plugins changed: $adiff (want '$BASE_APPS')";; esac; fi
for uid in prometheus elasticsearch elasticsearch-otel-logs influxdb unpoller-influxdb pellets TeslaMate; do
  s=$(curl -s -u "$U:$PW" "$A/api/datasources/uid/$uid/health" | python3 -c 'import sys,json; print(json.load(sys.stdin).get("status"))' 2>/dev/null)
  [ "$s" = "OK" ] && ok "datasource $uid health OK" || bad "datasource $uid health='$s'"
done
am=$(curl -s -u "$U:$PW" "$A/api/datasources/proxy/uid/alertmanager/api/v2/status" | python3 -c 'import sys,json; print("cluster" in json.load(sys.stdin))' 2>/dev/null)
[ "$am" = "True" ] && ok "alertmanager proxy returns status" || bad "alertmanager proxy: '$am'"
q=$(curl -s -u "$U:$PW" -H 'Content-Type: application/json' -X POST "$A/api/ds/query" -d '{"from":"now-5m","to":"now","queries":[{"refId":"A","datasource":{"uid":"prometheus","type":"prometheus"},"expr":"count(kube_pod_info)","instant":true,"range":false}]}' | python3 -c '
import sys,json
d=json.load(sys.stdin); f=d["results"]["A"]["frames"][0]["data"]["values"]; print(int(f[1][-1]))' 2>/dev/null)
case "$q" in ''|*[!0-9]*) bad "ds/query count(kube_pod_info)='$q'";; *) [ "$q" -gt 50 ] && ok "ds/query count(kube_pod_info)=$q" || bad "ds/query suspiciously low: $q";; esac
nd=$(curl -s -u "$U:$PW" "$A/api/search?type=dash-db&limit=1000" | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))' 2>/dev/null)
[ "$nd" = "$BASE_DASH" ] && ok "dashboards = $nd" || bad "dashboards = '$nd' want $BASE_DASH"
ds=$(curl -s -u "$U:$PW" "$A/api/datasources" | python3 -c 'import sys,json; print(",".join(sorted(x["uid"] for x in json.load(sys.stdin))))' 2>/dev/null)
[ "$ds" = "TeslaMate,alertmanager,elasticsearch,elasticsearch-otel-logs,influxdb,pellets,prometheus,unpoller-influxdb" ] && ok "8 datasources: $ds" || bad "datasource set: '$ds'"
ob=$(curl -s -u "$U:$PW" "$A/api/frontend/settings" | python3 -c 'import sys,json; print(json.load(sys.stdin).get("oauth",{}).get("generic_oauth",{}).get("name"))' 2>/dev/null)
[ "$ob" = "Authentik" ] && ok "Authentik SSO button present" || bad "Authentik oauth block: '$ob'"
kill $PF 2>/dev/null; wait $PF 2>/dev/null

# V5 Prometheus sees the new pod (caller waits >= 90 s after Ready)
P=/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query
pq() { kubectl get --raw "$P?query=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$1")" | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "EMPTY")'; }
u=$(pq 'up{job="grafana"}'); [ "$u" = "1" ] && ok "up{job=grafana}=1" || bad "up{job=grafana}='$u'"
bv=$(kubectl get --raw "$P?query=grafana_build_info" | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print(",".join(sorted(x["metric"]["version"] for x in r)))')
[ "$bv" = "$EXPECT_APP" ] && ok "grafana_build_info version=$bv" || bad "grafana_build_info versions='$bv' want exactly $EXPECT_APP"
pm=$(pq 'count(grafana_plugin_build_info{plugin_type="datasource"})')
case "$pm" in ''|EMPTY|*[!0-9]*) bad "datasource plugins in metrics='$pm'";; *) [ "$pm" -ge "$BASE_PROMDS" ] && ok "datasource plugins in metrics=$pm (>= $BASE_PROMDS)" || bad "datasource plugins in metrics=$pm below $BASE_PROMDS";; esac
sd=$(pq 'grafana_stat_totals_dashboard'); [ "$sd" = "$BASE_DASH" ] && ok "grafana_stat_totals_dashboard=$sd" || bad "grafana_stat_totals_dashboard='$sd' want $BASE_DASH"
echo; [ $fail = 0 ] && echo "ALL GATES PASS" || echo "GATE FAILURE - see FAIL lines (rollback per section 5)"
exit $fail
EOF
EXPECT_CHART=14.9.0 EXPECT_APP=13.4.0 MIGRATIONS=expect BASE_PLUGINS=<2.7> BASE_DASH=<2.7> BASE_PROMDS=<2.7> BASE_APPS=<2.7> PREFLIGHT_PLUGINS=<2.8> bash "$S/grafana-verify.sh"
```

Why the gates can fail (measured/derived 2026-12-14, not assumed):
- Identity gates against the still-old pod: the `expect` invocation was RUN read-only against the live 13.3.2 pod on
  2026-12-14 and printed (exit 1): `FAIL HR chart/Ready: got '14.7.0 True' want '14.9.0 True'`, `FAIL image
  'docker.io/grafana/grafana:13.3.2-distroless' want ...13.4.0-distroless`, `FAIL pod app version label '13.3.2' want 13.4.0
  (old pod, or two pods)`, `FAIL deployment chart label 'grafana-14.7.0' want grafana-14.9.0`, `FAIL /api/health version
  '13.3.2' want 13.4.0`, `FAIL grafana_build_info versions='13.3.2' want exactly 13.4.0`. During a Recreate overlap the pod
  label reads two words (`13.3.2 13.4.0`) and cannot equal `13.4.0`.
- The same run with the rehearsal values and `MIGRATIONS=skip` printed `ALL GATES PASS` (exit 0), so the gates are not
  failing by construction.
- The migration gate in `expect` mode needs a `performed>=1` line; the same 2026-12-14 run on the rotated old log printed
  `FAIL migrations: lines=0 nonzero=0 errors=0 (need >=4, >=1, 0)` and `FAIL no 'Unified storage migrations completed
  successfully' line`. `MIGRATIONS=none` on that rotated log printed `FAIL migrations: performed=0 x0 nonzero x0 (need 0 and
  >=4)` - which is why the rehearsal uses `skip`, while `none` (fresh pod after a revert) and `expect` stay hard. 13.4.0 has a
  new registered migration (section 1), so a real 13.4.0 first boot must print >= 1. `MIGRATIONS=bogus` exits 2; a missing
  `BASE_APPS` aborts at the parameter check.
- App gate, run on the comparison block with `BASE_APPS` = the 2026-12-14 live value: observed == baseline -> `PASS`;
  observed + `grafana-assistant-app` -> `FAIL app plugins changed: added=grafana-assistant-app removed=- - an *assistant* app =
  preinstall guard BYPASSED`; observed minus `grafana-pyroscope-app` -> `FAIL ... removed=grafana-pyroscope-app`; an empty API
  answer -> `FAIL ... removed=<all 5>`.
- The read-only-fs gate's pipeline prints 1 on the 2026-09-12 failure line and 0 on a clean line:
  ```bash
  printf 'logger=plugin.backgroundinstaller level=error msg="unlinkat /usr/share/grafana/data/plugins-bundled/postgres: read-only file system"\n' | grep -i -c -e 'read-only file system' -e 'unlinkat'   # 1
  printf 'logger=settings level=info msg="ok"\n' | grep -i -c -e 'read-only file system' -e 'unlinkat'   # 0
  ```
- Datasource `/health` via GET was measured today: 7 return `OK`; alertmanager returns `Plugin unavailable`, which is why it is
  checked through the proxy instead (a health loop including it would fail on a healthy Grafana).
- The `/api/ds/query` body carries `from`/`to`; without them a healthy Grafana returns an empty frame and the gate would read
  `''` (FAIL), which is the correct direction.

| Gate | Guards against | Failure prints |
|---|---|---|
| HR `14.9.0 True`, image `13.4.0-distroless`, pod `app.kubernetes.io/version` == `13.4.0` (one pod), Deployment `helm.sh/chart` == `grafana-14.9.0` | Flux still on old chart / remediation rollback / measuring the old pod / two pods | `FAIL pod app version label '13.3.2' want 13.4.0 (old pod, or two pods)`, `FAIL deployment chart label 'grafana-14.7.0' want grafana-14.9.0` |
| `/api/health` + `grafana_build_info` == `13.4.0` (single series) | old binary serving; stale series | `FAIL /api/health version '13.3.2' want 13.4.0` |
| 3 named containers, 3/3, restarts `0 0 0` | crash-loop on migrated DB; chart adds a sidecar | `FAIL restartCount '0 0 2'` |
| preinstall env + ini | guard lost (next restart = 09-12 outage) | `FAIL GF_PLUGINS_PREINSTALL_DISABLED=''` |
| migrations >=4 lines, >=1 did work, 0 errors, unified storage line (`expect`/`none` hard; `skip` only in the 2.9 rehearsal) | migration half-done / not run (old binary) | `FAIL migrations: lines=0 nonzero=0 errors=0` |
| no `read-only file system`/`unlinkat` (case-insensitive) | background installer killing bundled backends | `FAIL plugin-installer read-only-fs errors x3` |
| datasource plugins == PREFLIGHT_PLUGINS and >= 18 | stripped/killed backends (13 = 09-12 signature) | `FAIL datasource plugins = '13' want 18` |
| app plugins == BASE_APPS (live 2.7 baseline, every mode) | new 13.4.0 preinstall (Assistant Onboarding) installed despite the guard; a PVC app lost | `FAIL app plugins changed: added=grafana-assistant-app removed=- - an *assistant* app = preinstall guard BYPASSED` |
| 7 datasource `/health` OK + alertmanager proxy + real `ds/query` | dead plugin backend; ES secret 401 after restart (F-03d0843d); DB unreachable | `FAIL datasource pellets health='ERROR'` |
| dashboards == 89 (baseline) and 8 datasource uids exact | `download-dashboards` fetch failure (new curl 8.24.0 init image); sidecar provisioning broken | `FAIL dashboards = '62' want 89` |
| Authentik oauth button | SSO wiring lost | `FAIL Authentik oauth block: 'None'` |
| Prometheus `up`, plugin series, `grafana_stat_totals_dashboard` | ServiceMonitor lost the target; provisioning drift | `FAIL up{job=grafana}='EMPTY'` |

CONTENTS ASSERTION: the bundled datasource backends, the provisioned datasources and the dashboards survived the app upgrade
and restart - measured by `/api/plugins?embedded=0&type=datasource` count (== off-PVC pre-flight of the 13.4.0 image, >= 18),
the app-plugin id set == the live 2.7 `BASE_APPS` (no preinstalled app added, no PVC app lost), seven `/api/datasources/uid/<uid>/health` == OK plus a real `/api/ds/query`
returning a numeric `count(kube_pod_info)` > 50, and the dashboard count == the 2.7 baseline (89 on 2026-12-14).

CONTROL: metric up - `up{job="grafana"}` must be 1 on the new pod (live 2026-12-14: 1)
CONTROL: metric grafana_build_info - `version` label must be exactly `13.4.0` after the roll (live now: `13.3.2`, so the gate can fail today)
CONTROL: metric grafana_plugin_build_info - `count(...{plugin_type="datasource"})` >= the 2.7 baseline (live 2026-12-14: 14)
CONTROL: metric grafana_stat_totals_dashboard - must equal the 2.7 dashboard baseline (live 2026-12-14: 89)

No alertname control: the repo carries no Grafana-specific PrometheusRule; a generic alert could not fail on the property under change.

**PASS** = `ALL GATES PASS` (exit 0) and the `INFO migrations this boot:` line recorded in the window report.

**Soak:** re-run the script in `expect` mode once more >= 2 h after the roll, then delete snapshot `grafana-pre-14-9-0` (within 7
days; it pins Longhorn space). Owner: the window agent files a reminder at the end of its execution step (source `plan-soak`, NOT
`maintenance`, so the window close-out reconcile does not close it):
```bash
kubectl -n ai exec deploy/openclaw -c app -- /home/node/.openclaw/bin/home-operation ingest --json '{"key":"grafana-14-9-0-soak","kind":"window_warning","source":"plan-soak","severity":"warning","action":"ack","component":"grafana","plan_path":"runbooks/maintenance/plans/grafana-14.9.0.md","title":"grafana 14.9.0: re-run the section-4 soak at T+2h, then delete snapshot grafana-pre-14-9-0","detail":"Re-run the section-4 script in expect mode >=2h after the roll, then delete the Longhorn snapshot within 7 days."}'
# after the soak passes and the snapshot is deleted:
kubectl -n ai exec deploy/openclaw -c app -- /home/node/.openclaw/bin/home-operation resolve --issue grafana-14-9-0-soak --by executed --note "<sha>"
```

## 5) Rollback

**Class backup-restore.** The pin reverts trivially; the DB was migrated forward (section 1). Ladder - stop at the first rung
whose section 4 run with `EXPECT_CHART=14.7.0 EXPECT_APP=13.3.2 MIGRATIONS=none` and the SAME 2.7 baselines (`BASE_PLUGINS`,
`BASE_DASH`, `BASE_PROMDS`, `BASE_APPS`) prints ALL GATES PASS. `none` (not `skip`) is correct here: every rung ends on a FRESH
13.3.2 pod whose boot lines are in the log. Trigger: any FAIL that
persists after one further 3-minute settle. Do not debug in place (`grafana-image-changes.md` section 4 step 7).

**Rung 1 - revert the pin (always first).**
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git revert --no-edit <bump-commit-sha>
git log -1 --format=%s        # confirm the subject is yours, then
git push
# only if not picked up after 10 min: flux reconcile helmrelease grafana -n monitoring --with-source
kubectl rollout status deployment/grafana -n monitoring --timeout=300s
```
Then section 4 with the 14.7.0/13.3.2 values (the revert is a SECOND restart; the plugin gates apply equally). The 13.4.0
migration is additive (copied permission rows, originals kept), so 13.3.2 is expected to boot. If every gate passes, record
"13.3.2 tolerated the 13.4.0 schema" and re-plan the upgrade; do not leave it silent. If 13.3.2 crash-loops (schema error in
`kubectl logs -n monitoring deploy/grafana -c grafana --previous`), go to Rung 2.
This plan runs only in an attended slot (risk medium). Rungs 2-3 need the Longhorn UI and operator judgement: if the operator
is not at the console when Rung 1 fails, stop after Rung 1 and escalate via the window's `blocked`/`reverted` notification.

**Rung 2 - revert the volume to snapshot `grafana-pre-14-9-0`** (pin stays reverted):
1. `kubectl scale deployment/grafana -n monitoring --replicas=0`; wait for the pod to terminate and the volume to detach
   (`kubectl get volume grafana-config -n storage -o jsonpath='{.status.state}'` -> `detached`). `spec.driftDetection` on
   HelmRelease `grafana` is empty today (measured 2026-12-14), so Flux does not undo the manual scale. If `helm-drift-detection`
   has landed since, `flux suspend helmrelease grafana -n monitoring` FIRST and `flux resume` after step 3.
2. Longhorn UI (`kubectl port-forward -n storage svc/longhorn-frontend 8080:80`) -> Volume `grafana-config` -> attach in
   Maintenance mode -> Snapshots -> `grafana-pre-14-9-0` -> Revert -> detach. (Not rehearsed in planning.)
3. `kubectl scale deployment/grafana -n monitoring --replicas=1`; `kubectl rollout status deployment/grafana -n monitoring --timeout=420s`;
   confirm 3/3 then run section 4 with the 14.7.0/13.3.2 values.

**Rung 3 - snapshot unusable.** Restore the Backup `grafana-pre-14-9-0` (taken in 2.5 from the pre-change snapshot; 2.5 proved
it Completed with `status.backupCreatedAt` < 6 h old; its URL: `kubectl get backups.longhorn.io grafana-pre-14-9-0 -n storage
-o jsonpath='{.status.url}'`) per
`docs/sops/backup.md` "Restore from Backup / Bind Restored Volume to Application" (restore to a new volume name, repoint the
git-tracked PV/PVC). Total-loss fallback: re-initialise an empty DB; cost = 2 service accounts (names from 2.7) and their tokens
re-issued, 2 users re-created on next SSO login, per-user stars/preferences lost. Dashboards/datasources/SSO re-provision from git.

**Confirm the cluster is back:** section 4 (old-app values) ALL GATES PASS, `grafana_build_info{version="13.3.2"}` single series,
HR history[0] 14.7.0 Ready.

## 6) Interference notes

- **Suggested slot: sat-attended:2026-12-26** with an operator GO. Never a nightly: risk medium + capability_change, and the
  unattended nightly dispatcher applies LOW-risk plans only. Excluded: sat-attended:2026-12-19 (full: est 100 min in 90, and
  holds helm-drift-detection, a conflict), sun-attended:2026-12-20 (holds flux-oci-chart-sources, a conflict whose stage 5
  rolls grafana), sun-attended:2026-12-27 (longhorn-priority-class-critical, exclusive). `flux-fleet-0.65.0` ALSO recommends
  sat-attended:2026-12-26 and the two must not share a window (declared conflict): whichever the scheduler gives 12-26, the
  other takes the next attended slot holding none of its conflicts (sat-attended:2027-01-02). 55 min, no reboot. The window
  agent assigns it.
- **Shared infra:** none restarted. kube-prometheus-stack runs `grafana.enabled: false`; this HelmRelease alone owns Grafana.
  `shared: [monitoring]` because the gates READ Prometheus and five backends (pellets on the shared `databases/postgresql`).
- **kube-prometheus-stack.** Draft plan `kube-prometheus-stack-94.7.1` is exclusive and replaces kube-state-metrics, whose
  `kube_pod_info` the ds/query gate reads: declared conflict. An AUTO-lane kps patch could still land at Step 0 of the same
  window: 2.6 (settle) + 2.7 (baselines AFTER Step 0) handle that; kps also ships `grafana_dashboard` ConfigMaps the sidecar
  loads, which can move the dashboard count, so the baseline must not be carried over from another day.
- **pgvector-fleet-1.0.0** restarts the shared postgresql (pellets datasource) - a same-window restart would make the pellets
  health gate unattributable. Its own frontmatter names `deployment/monitoring/grafana` as a "sweep_history datasource
  (sweep_reader)" consumer; no such datasource exists in the live set of 8 (measured 2026-12-14) - a repo correction for that
  plan, not for this one.
- **Renovate.** #705 (this target), #662 (14.7.1 patch, same app 13.3.2; would be auto-safe but becomes moot) and #725
  (15.0.0, chart MAJOR, same app 13.4.0). After this lands, #705/#662 autoclose; #725 remains and needs its own plan (chart
  major = values/templates review; the app delta will then be zero, so it may be git-revert class). Do not bundle it here.
- **Deny rule.** `*grafana*` `max: patch` worked as intended: this chart minor IS an app minor with a new migration. Keep it.
  Repo correction for the coverage snapshot: it reported `blocked_pr: None` while PR #705 is open and mergeable.
- **Old plans** `grafana-14.1.0` and `grafana-chart-13.2.3` are `superseded`; nothing depends on them.
- **edot-collector-0.167.0 / flux-fleet-0.65.0 / authentik-2026.11.0** are declared conflicts: edot and authentik list this
  plan back (monitoring-namespace attribution; Grafana is authentik's OIDC login target), and flux-fleet rolls the Flux operator
  that Step 4 relies on to reconcile the HR.
- **No node reboot, no HA restart.** Single replica, `Recreate`, RWO PVC; no voice-link gate applies.
- **PVC-resident plugins shadow the bundled backends.** `/var/lib/grafana/plugins` on `grafana-config` holds `elasticsearch`
  12.8.2, `mysql` 13.1.2 and `zipkin` 12.4.6 (live API versions, 2026-12-14) while the 13.3.2 image bundles 12.9.7, 13.1.4 and
  12.4.13. Grafana loads the PVC copy, so this bump does NOT update those three datasource backends (the `elasticsearch` one
  serves two live datasources). 2.8 STOPs if 13.4.0 no longer bundles one of them. Cleaning up the stale PVC copies is a
  separate decision for the operator, not a step of this plan; a repo correction worth a finding.
