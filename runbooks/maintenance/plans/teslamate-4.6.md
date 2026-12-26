---
plan_id: teslamate-4.6
component: teslamate
pr: 786                               # Renovate PR, one-line diff to the same tag@digest as below; this plan edits the file directly (section 3)
kind: image
current: "4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"
target: "4.6.0@sha256:30d781392e3633f01ef3071fbf1bc771233f69c185abdbe9f45e453992d74c61"   # coverage said the floating "4.6"; both tags carry this index digest on Docker Hub (2026-12-26)
update_type: minor
risk: medium                          # schema part is small; the drive/charge logging code is largely rewritten and a parked car cannot exercise it in the window (section 1.4)
est_duration_min: 35                  # pre-checks 5 | dump 3 | restore proof 10 | edit + rollout 7 | verification 7 | slack 3
needs_reboot: false
touches:
  namespaces: [home-automation, databases]   # databases: only the scratch pod/PVC of the restore proof
  resources:
    - helmrelease/home-automation/teslamate          # edited: image tag only
    - deployment/home-automation/teslamate           # Recreate: one restart, logging gap of about a minute
    - deployment/home-automation/teslamate-postgres  # not edited, not restarted; receives one additive migration
    - pvc/home-automation/teslamate-db               # not edited; contents: one new nullable column + one CHECK constraint
    - job/home-automation/pre-teslamate-4-6-dump     # one-off Job from cronjob/db-dump-teslamate-postgres
    - httproute/home-automation/teslamate            # not edited; no backend during the Recreate
    - deployment/monitoring/grafana                  # not edited; reads this database (section 1.3)
  shared:
    - monitoring                      # gates read Prometheus
    - cifs-db-dumps                   # the pre-change dump is written to the NAS db-dumps share
depends_on: []
conflicts_with:
  - app-template-5.4.0                # why: edits the same two HelmReleases (chart version, batch B3)
  - helm-drift-detection              # why: writes a field to the same HelmRelease; its gate needs no other Helm upgrade
  - longhorn-priority-class-critical  # why: detaches every volume, teslamate-db included; the restore proof needs a working Longhorn
  - longhorn-1.13.0                   # why: swaps the storage engine under teslamate-db and under the restore proof
  - talos-linux-1.14.6                # why: node roll restarts both teslamate pods, so the restart gates cannot be judged
  - cilium-1.20.6                     # why: CNI swap breaks the database and MQTT connections the gates read
exclusive: false
security_ref: F-00832350
capability_change: true               # FACT: 4.6.0 adds a user-facing per-car setting ("Usable Capacity When New") with a new stored field, and changes how drives and charges are recorded. Nothing is removed; no route, permission or exposure changes.
rollback_class: backup-restore        # FACT: a forward-only migration runs at boot and git revert does not undo it. The image revert alone is expected to work (section 5.1, reasoned, not tested); the dump is the guaranteed path.
backup_gate: "Section 2.4: Job pre-teslamate-4-6-dump, created in this window from cronjob/db-dump-teslamate-postgres, reaches Complete, its dump log has exactly one '] OK   teslamate: ' line (printed only after pg_restore --list and the 50 percent size quarantine pass) and the dump file name is recorded; AND the section 2.5 restore proof passes. Anything else stops the plan before the edit."
restore_proof: "Section 2.5: .venv/bin/python3 runbooks/backup-restore-proof.py --volume teslamate-db --image postgres:19.0@sha256:4ea94de574c17f0372722806c949757050fbb1cd7648410fe45d6bba275cc00e --pgdata /var/lib/postgresql/data/19/data --superuser teslamate --smoke-table teslamate.drives exits 0 AND its output carries as superuser 'teslamate', teslamate.drives=N rows with N at least the section 2.3 closed-drive count minus 20. A bare RESTORE PROVEN line is not enough: without --pgdata the probe boots an empty cluster and still says PROVEN."
finding_refs: [F-00832350, F-6ac1847a]   # security driver; version row "image teslamate 4.5.0 -> 4.6 (minor)"
status: draft
window: null
generated: "2026-12-26"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
premises:
  - id: live-image-is-4-5-0
    why: "The migration diff was read for 4.5.0 -> 4.6.0 only. 4.6.0 here = already applied, retire the plan; anything else = re-plan."
    run: kubectl get deploy teslamate -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "teslamate/teslamate:4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"
  - id: git-pin-is-4-5-0
    why: "The section 3 sed must hit exactly one line."
    run: "git show HEAD:kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml | grep -c 'tag: \"4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4\"'"
    expect_exact: "1"
  - id: strategy-recreate
    why: "Two app versions must never run against one database during a migration."
    run: kubectl get deploy teslamate -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: helmrelease-ready
    why: "Do not stack a bump on a failed release."
    run: kubectl get helmrelease teslamate -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: helmrelease-not-suspended
    why: "longhorn-priority-class-critical suspends HelmReleases; a suspended one still reads Ready=True and ignores the push."
    run: "kubectl get helmrelease teslamate -n home-automation -o yaml | grep -c 'suspend: true'"
    expect_exact: "0"
  - id: postgres-image-digest
    why: "The restore proof must boot the binary that runs live. Docker Hub has re-pushed the 19.0 tag since, so the proof pins this digest."
    run: kubectl get pod -n home-automation -l app.kubernetes.io/instance=teslamate-postgres -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'
    expect_contains: "sha256:4ea94de574c17f0372722806c949757050fbb1cd7648410fe45d6bba275cc00e"
  - id: postgres-pgdata-path
    why: "The --pgdata value of the restore proof is derived from this path."
    run: kubectl get deploy teslamate-postgres -n home-automation -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="PGDATA")].value}'
    expect_exact: /var/lib/postgresql/19/data
  - id: postgres-ready
    why: "The migration runs at app boot against this database."
    run: kubectl get deploy teslamate-postgres -n home-automation -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: dump-cronjob-active
    why: "Section 2.4 creates its Job from this CronJob."
    run: kubectl get cronjob db-dump-teslamate-postgres -n home-automation -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
  - id: volume-healthy
    why: "A degraded volume makes its newest backup suspect."
    run: kubectl get volumes.longhorn.io teslamate-db -n storage -o jsonpath='{.status.robustness}'
    expect_exact: healthy
  - id: no-restore-proof-leftovers
    why: "backup-restore-proof.py refuses to start (exit 2) when a scratch volume of an earlier run exists."
    run: kubectl get volumes.longhorn.io -n storage -o jsonpath='{.items[*].metadata.labels.restore-proof} end' | grep -c true
    expect_exact: "0"
---

# teslamate: image 4.5.0 -> 4.6.0 (one additive migration)

## 1) Summary & why held

**What changes.** One line: the image tag in
`kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml`. The held target `4.6` is a moving
alias. `4.6` and `4.6.0` carry the same index digest `sha256:30d78139...74c61` on Docker Hub
(pushed 2026-12-23, checked 2026-12-26). The plan pins `4.6.0@sha256:30d78139...`, which is also
exactly what PR #786 contains (CI green). Never write a bare `4.6`.

> **Security driver: detail withheld from this public repo.**
> Tracked as **F-00832350** (`security` / severity `warning`). Full detail is on the finding record:
> `runbooks/policy-cli.py finding show F-00832350`. See `docs/sops/vulnerability-disclosure.md`.

**Why held.** The engine found a new schema migration (lane AUTO-BACKUP-GATED).

### 1.1 The migration

Comparing `elixir/priv/repo/migrations` at tags v4.5.0 and v4.6.0 gives one new file,
`20261208120000_add_usable_kwh_new_to_car_settings.exs`:

```elixir
alter table(:car_settings) do
  add :usable_kwh_new, :decimal, precision: 5, scale: 2
end
create constraint(:car_settings, :positive_usable_kwh_new, check: "usable_kwh_new > 0")
```

It adds a nullable column with no default, plus a CHECK that NULL satisfies. `car_settings` has one
row here. No existing data is rewritten or dropped. One old file
(`20190330190000_create_charging_processes.exs`) was also edited, but that affects fresh databases only;
this database applied it long ago. The newest applied version is `20261102130000`. The container
entrypoint runs the migration before it starts the app.

### 1.2 What else in 4.6.0 can reach this deployment

- **PostgreSQL 19 is now officially supported.** This cluster has run TeslaMate on 19.0 since
  2026-12-01, which 4.5.0 only tolerates with a warning.
- **Home Assistant entity names** change for newly discovered entities. Not applicable:
  `MQTT_HOME_ASSISTANT_DISCOVERY` is not set in the Deployment, and Home Assistant's entity registry
  holds no TeslaMate MQTT entity (both checked 2026-12-26).
- **The importer** can now delete unfinished drives and charges. Not reachable: `IMPORT_DIR` is not set
  and `/opt/app/import` does not exist. This matters because the database holds 4 old unfinished drives
  and 3 unfinished charges, which must survive.
- The Grafana 13.4.1 items concern upstream's own Grafana image, which is not used here.

### 1.3 Readers of the database: Grafana

Grafana in `monitoring` has a `TeslaMate` datasource pointing at `teslamate-postgres`. Its TeslaMate
dashboards are not tied to our image version: `grafana/app/helmrelease.yaml` downloads them from
upstream's `master` URL at every Grafana pod start. The upstream **Battery Health** dashboard has queried
`car_settings.usable_kwh_new` since 2026-12-12, and the Grafana pod last started on 2026-12-20. So on
4.5.0 the live Battery Health dashboard should already be broken (inferred from those dates, not opened
in a browser). Measured 2026-12-26 on the live database: the v4.6.0 dashboard query fails with
`column "usable_kwh_new" does not exist`. The same query with that column replaced by NULL returns
plausible values. **This upgrade repairs that dashboard**, and section 4.4 uses it as a gate.
Grafana needs no change or restart for this plan.

### 1.4 Main risk

`vehicle.ex`, which records drives and charges, changed by more than 700 lines (463 added, 265
removed). The point where a drive or charge starts or ends is now stored as one position instead of two.
A parked car does not exercise this, so the window proves schema, data and connectivity, not drive
logging. Section 4.7 is the follow-up after the next drive. Data the car sends while logging is broken
cannot be recovered later.

## 2) Pre-checks

Work directory for all sections: `W=/private/tmp/teslamate-4.6` (set it again in each shell).

2.1 Premises, and a quiet Flux:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
W=/private/tmp/teslamate-4.6; mkdir -p "$W" && chmod 700 "$W"
.venv/bin/python3 runbooks/plan-premises.py teslamate-4.6 --require-premises
kubectl get kustomization teslamate -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'
```
PASS: all premises pass, then `True`.

2.2 The tag still has the reviewed digest:

```bash
curl -s "https://hub.docker.com/v2/repositories/teslamate/teslamate/tags/4.6.0" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['name'], d['digest'])"
```
PASS: `4.6.0 sha256:30d781392e3633f01ef3071fbf1bc771233f69c185abdbe9f45e453992d74c61`. A different digest
means the tag was re-pushed: stop and re-plan. A `KeyError` means Docker Hub returned an error: retry.

2.3 Record the baseline. The cutoff keeps the later comparison exact even if the car drives meanwhile.

```bash
W=/private/tmp/teslamate-4.6
CUT=$(date -u '+%Y-%m-%d %H:%M:%S'); echo "$CUT" > "$W/cut"
cat > "$W/content.sql" <<EOF
select 'drives_closed', count(*), round(sum(distance)::numeric,1) from drives where end_date < '$CUT'
union all select 'charges_closed', count(*), round(sum(charge_energy_added)::numeric,1) from charging_processes where end_date < '$CUT'
union all select 'positions', count(*), max(id) from positions where date < '$CUT'
union all select 'open_drives', count(*), max(id) from drives where end_date is null and start_date < '2026-12-26'
union all select 'open_charges', count(*), max(id) from charging_processes where end_date is null and start_date < '2026-12-26'
union all select 'cars', count(*), max(id) from cars order by 1;
EOF
kubectl exec -i deploy/teslamate-postgres -n home-automation -- psql -v ON_ERROR_STOP=1 -U teslamate -d teslamate -tA < "$W/content.sql" | tee "$W/content.before"
kubectl exec deploy/teslamate-postgres -n home-automation -- psql -U teslamate -d teslamate -tAc "select max(version) from schema_migrations" -c "select state from states order by start_date desc limit 1"
```
PASS: six rows, then `20261102130000`. On 2026-12-26 the values were about 1992 closed drives, 413 closed
charges, 5345281 positions, 4 open drives, 3 open charges, 1 car. If the last line (car state) is
`online`, check whether the car is driving or charging and wait until it is parked and idle.

2.4 **Fresh logical dump (`backup_gate`).**

```bash
W=/private/tmp/teslamate-4.6
kubectl create job pre-teslamate-4-6-dump -n home-automation --from=cronjob/db-dump-teslamate-postgres
kubectl wait -n home-automation --for=condition=complete job/pre-teslamate-4-6-dump --timeout=5m
kubectl logs -n home-automation job/pre-teslamate-4-6-dump -c dump | tee "$W/dump.log"
grep -c '\] OK   teslamate: ' "$W/dump.log"
TS=$(sed -n 's/.* instance=teslamate-postgres engine=postgres .* ts=\([0-9]\{8\}T[0-9]\{6\}Z\)$/\1/p' "$W/dump.log")
test -n "$TS" && echo "$TS.daily.dump" | tee "$W/dumpfile" || echo "FAIL no ts in job log"
```
PASS: the wait prints `condition met`, the count is `1`, and a file name is printed. The scheduled run of
2026-12-25 took 56 s and wrote 100716592 bytes. A dump that fails validation, or is below half the size
of the previous one, logs `FAIL teslamate:`, fails the Job and makes the wait time out: stop.
The file is `/dumps/teslamate-postgres/teslamate/<TS>.daily.dump` on PVC `db-dumps`, with a `.sha256`
sidecar. The nightly job prunes it after about 7 days. Never delete the `db-dumps` PVC or its PV.
The Job removes itself after 7 days.

2.5 **Restore proof (`restore_proof`).** It restores the newest Longhorn backup into a new scratch
volume and never touches `teslamate-db`.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; W=/private/tmp/teslamate-4.6
python3 runbooks/longhorn-backup-age.py teslamate-db --max-hours 26
set -o pipefail
.venv/bin/python3 runbooks/backup-restore-proof.py --volume teslamate-db \
  --image postgres:19.0@sha256:4ea94de574c17f0372722806c949757050fbb1cd7648410fe45d6bba275cc00e \
  --pgdata /var/lib/postgresql/data/19/data --superuser teslamate \
  --smoke-table teslamate.drives 2>&1 | tee "$W/proof.log"; echo "rc=$?"
grep -c -E "RESTORE PROVEN: .* as superuser 'teslamate', teslamate\.drives=[1-9][0-9]* rows" "$W/proof.log"
```
PASS: `FRESH`, `rc=0`, count `1`, and the `drives` number is no more than 20 below `drives_closed` from
2.3 (live total 1996 on 2026-12-26). Exit 1 (FAILED) and exit 2 (INCONCLUSIVE) both stop the plan.

**Do not shorten this command to the form in `auto-update-policy.yaml`.** The probe mounts the volume at
`/var/lib/postgresql/data`, but this cluster lives in `19/data` on the volume. With the default
`--pgdata`, Postgres finds nothing there, creates an empty cluster, and the probe reports PROVEN for a
database it never opened. The smoke table and the `teslamate` role make that case fail: an empty cluster
has neither.

2.6 Save the Battery Health query from the target release and confirm it fails today:

```bash
W=/private/tmp/teslamate-4.6
curl -sfL https://raw.githubusercontent.com/teslamate-org/teslamate/v4.6.0/grafana/dashboards/battery-health.json -o "$W/bh.json"
python3 - "$W/bh.json" > "$W/bh.sql" <<'EOF'
import json,sys
v=[x for x in json.load(open(sys.argv[1]))["templating"]["list"] if x["name"]=="aux"][0]
print(v["query"].replace("${preferred_range}","rated").replace("$length_unit","km").replace("$car_id","1"))
EOF
grep -c usable_kwh_new "$W/bh.sql"
kubectl exec -i deploy/teslamate-postgres -n home-automation -- psql -v ON_ERROR_STOP=1 -U teslamate -d teslamate -tA < "$W/bh.sql"
```
Expected: `3`, then `ERROR: column "usable_kwh_new" does not exist`. JSON output instead means the
migration is already applied: stop and find out why.

## 3) Steps

3.1 Edit the pin (dry-tested with BSD sed on a scratch copy; one changed line):

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml
git pull --ff-only
sed -i '' 's|tag: "4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"|tag: "4.6.0@sha256:30d781392e3633f01ef3071fbf1bc771233f69c185abdbe9f45e453992d74c61"|' "$F"
git diff -U0 "$F"
```
Expected, and nothing else:
```
-              tag: "4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"
+              tag: "4.6.0@sha256:30d781392e3633f01ef3071fbf1bc771233f69c185abdbe9f45e453992d74c61"
```
An empty diff means the pin was different: stop.

3.2 Commit and push (add the attribution lines the session requires):

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; W=/private/tmp/teslamate-4.6
F=kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml
printf 'chore(teslamate): 4.5.0 -> 4.6.0 (plan teslamate-4.6)\n\nRefs F-00832350, F-6ac1847a\n' > "$W/msg.txt"
git commit --only "$F" -F "$W/msg.txt"
git log -1 --format=%s; git show --stat --format= HEAD
```
Push only if the subject is the one above and the stat lists only that file:
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; W=/private/tmp/teslamate-4.6
git rev-parse HEAD > "$W/sha"; git push origin main
```
Flux reconciles through the webhook. Renovate closes PR #786 by itself once `main` holds the new tag;
do not merge it as well.

3.3 Wait for the new generation, not only for a Ready status:

```bash
for i in $(seq 1 40); do
  IMG=$(kubectl get deploy teslamate -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}')
  case "$IMG" in *4.6.0@sha256:30d78139*) echo "NEW SPEC"; break;; esac; sleep 10
done
kubectl rollout status deploy/teslamate -n home-automation --timeout=5m
```
PASS: `NEW SPEC`, then `successfully rolled out`. No `NEW SPEC` after about 7 minutes means Flux has not
applied the push: look at `kubectl get helmrelease teslamate -n home-automation` before anything else.

## 4) Verification

4.1 The new version is running. If the Helm upgrade fails, `upgrade.remediation` puts 4.5.0 back while
git still says 4.6.0; this check catches that.

```bash
kubectl get pod -n home-automation -l app.kubernetes.io/instance=teslamate -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[0].imageID}{" "}{.status.containerStatuses[0].ready}{" "}{.status.containerStatuses[0].restartCount}{"\n"}{end}'
kubectl exec deploy/teslamate -n home-automation -- /opt/app/bin/teslamate version
```
PASS: one pod, digest `sha256:30d78139...74c61`, `true`, `0`, then `teslamate 4.6.0`. FAIL shows the
`a285b021` digest or `teslamate 4.5.0`.

4.2 The migration is applied, column and constraint both:

```bash
kubectl exec deploy/teslamate-postgres -n home-automation -- psql -U teslamate -d teslamate -tAc "select (select max(version) from schema_migrations), (select count(*) from information_schema.columns where table_name='car_settings' and column_name='usable_kwh_new'), (select count(*) from pg_constraint where conname='positive_usable_kwh_new')"
```
PASS: `20261208120000|1|1`. Today it prints `20261102130000|0|0`.

4.3 History is unchanged:

```bash
W=/private/tmp/teslamate-4.6
kubectl exec -i deploy/teslamate-postgres -n home-automation -- psql -v ON_ERROR_STOP=1 -U teslamate -d teslamate -tA < "$W/content.sql" > "$W/content.after"
wc -l < "$W/content.after"; diff "$W/content.before" "$W/content.after" && echo SAME
```
PASS: `6` and `SAME`. Any diff line is a changed or lost row before the cutoff: go to section 5.

CONTENTS ASSERTION: closed drives, closed charges, positions and the old unfinished sessions from before the change are identical in number and in total distance / energy — measured by `content.sql`, compared to `$W/content.before`.

4.4 The new Battery Health query returns real values:

```bash
W=/private/tmp/teslamate-4.6
kubectl exec -i deploy/teslamate-postgres -n home-automation -- psql -v ON_ERROR_STOP=1 -U teslamate -d teslamate -tA < "$W/bh.sql" > "$W/bh.out"
python3 -c "import json;d=json.load(open('$W/bh.out'));print(d);print('OK' if d['CurrentCapacity']>10 and d['UsableNew']>10 else 'BAD')"
```
PASS: `OK`. The NULL simulation of 2026-12-26 gave CurrentCapacity about 64 and UsableNew about 76. FAIL:
a JSON error (empty file, the query failed) or `BAD` (1 is the query's fallback for "no data").

CONTENTS ASSERTION: the Grafana Battery Health query runs on the migrated schema and computes a real capacity — measured by `bh.sql`, compared to the column error in section 2.6.

4.5 The app serves the new settings field, through the route:

```bash
H=$(kubectl get httproute teslamate -n home-automation -o jsonpath='{.spec.hostnames[0]}')
curl -s "https://$H/settings" | grep -c 'car_settings_1\[usable_kwh_new\]'
```
PASS: 1 or more. On 4.5.0 it prints `0`; an unreachable route also prints `0`.

4.6 Logs of the new pod, at least 5 minutes after it became Ready:

```bash
W=/private/tmp/teslamate-4.6
kubectl logs deploy/teslamate -n home-automation > "$W/app.log"
grep -c 'Version: 4.6.0' "$W/app.log"
grep -c 'MQTT connection has been established' "$W/app.log"
grep -ciE '\[error\]|\*\* \(' "$W/app.log"
```
PASS: at least 1, at least 1, and `0`. Known noise: 4.5.0 logged one MQTT `:ping_timeout` crash with
reconnect on 2026-12-25. If the only errors are `Tortoise311` lines followed by a new
`MQTT connection has been established`, note them and pass. Any other error is a FAIL.

CONTROL: metric kube_deployment_status_replicas_available — `{namespace="home-automation",deployment="teslamate"}` must read 1.
CONTROL: metric kube_pod_container_status_restarts_total — `{namespace="home-automation",pod=~"teslamate-.*",container="main"}` must read 0 for the new pod 10 minutes after the rollout.
CONTROL: metric db_dump_last_success_timestamp_seconds — `{dbinstance="teslamate-postgres",database="teslamate"}` must be newer than the start of section 2.4.

4.7 **Follow-up after the next drive** (not a window gate). Report it as PENDING at window close.

```bash
CUT=$(cat /private/tmp/teslamate-4.6/cut)
kubectl exec deploy/teslamate-postgres -n home-automation -- psql -U teslamate -d teslamate -tAc "select id, start_date, end_date, round(distance::numeric,1), start_position_id is not null, end_position_id is not null from drives where start_date > '$CUT' order by id"
```
PASS: each finished drive has an end date, a plausible distance and `t|t`. If the car has clearly been
driven and there is no row, or a drive never closes, use section 5.1 soon, because unlogged drives are lost.

## 5) Rollback

### 5.1 Image revert (first choice)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git revert --no-edit "$(cat /private/tmp/teslamate-4.6/sha)" && git log -1 --format=%s && git push origin main
```
Leave the new column in place. 4.5.0 does not know it: its queries name their columns, and the column is
nullable, so inserts still work. The migrator only runs migrations missing from `schema_migrations` and
ignores a version it has no file for. This is reasoned from the code, not tested. Drives logged by 4.6.0
stay valid rows. Do not drop the column by hand: Grafana's Battery Health dashboard needs it (section 1.3).

Confirm: 4.1 shows the `a285b021` digest and `teslamate 4.5.0`; 4.3 prints `SAME`; 4.6 shows an MQTT
connection and no new errors (its version line then reads 4.5.0); the UI answers 200.

### 5.2 Database restore (only if 4.3 fails or 5.1 does not boot; operator present)

This loses everything logged after the dump of section 2.4. It restores into a new database and swaps
names, so the current database survives until the result is checked.

1. Revert the image and stop the app in one commit (perl edit dry-tested; the chart renders `replicas: 0`):
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   F=kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml
   sed -i '' 's|tag: "4.6.0@sha256:30d781392e3633f01ef3071fbf1bc771233f69c185abdbe9f45e453992d74c61"|tag: "4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"|' "$F"
   perl -0pi -e 's/(    controllers:\n      main:\n)/$1        replicas: 0\n/' "$F"
   git diff -U0 "$F"      # the tag line (unless 5.1 already reverted it) and "+        replicas: 0"
   git commit --only "$F" -m "revert(teslamate): 4.6.0 -> 4.5.0, scale to 0 for DB restore" && git push origin main
   kubectl wait -n home-automation --for=delete pod -l app.kubernetes.io/instance=teslamate --timeout=10m
   ```
2. Start a scratch pod that mounts the dumps read-only (server dry-run passed 2026-12-26):
   ```bash
   kubectl apply -f - <<'EOF'
   apiVersion: v1
   kind: Pod
   metadata: {name: tm-dump-fetch, namespace: home-automation, labels: {app: tm-dump-fetch, plan: teslamate-4.6}}
   spec:
     restartPolicy: Never
     automountServiceAccountToken: false
     securityContext: {runAsUser: 1000, runAsGroup: 1000, runAsNonRoot: true, seccompProfile: {type: RuntimeDefault}}
     containers:
       - name: fetch
         image: docker.io/library/postgres:19.0-alpine@sha256:cac45fb483caee3668946088a1c0532db89d5285c28dbfeac889b4068296e06f
         command: ["sleep", "3600"]
         env:
           - {name: PGHOST, value: teslamate-postgres}
           - {name: PGUSER, valueFrom: {secretKeyRef: {name: teslamate-secret, key: DATABASE_USER}}}
           - {name: PGPASSWORD, valueFrom: {secretKeyRef: {name: teslamate-secret, key: DATABASE_PASS}}}
         securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}}
         resources: {requests: {cpu: 50m, memory: 64Mi}, limits: {memory: 512Mi}}
         volumeMounts: [{name: dumps, mountPath: /dumps, readOnly: true}]
     volumes: [{name: dumps, persistentVolumeClaim: {claimName: db-dumps, readOnly: true}}]
   EOF
   kubectl wait -n home-automation --for=condition=Ready pod/tm-dump-fetch --timeout=3m
   ```
3. Check the dump and restore it into a new database (the volume had 7.5 GB free, the database is 715 MB):
   ```bash
   D=$(cat /private/tmp/teslamate-4.6/dumpfile)
   kubectl exec -n home-automation tm-dump-fetch -- sh -c 'cd /dumps/teslamate-postgres/teslamate && sha256sum -c "$1.sha256"' _ "$D"
   kubectl exec -n home-automation tm-dump-fetch -- createdb -T template0 teslamate_restore
   kubectl exec -n home-automation tm-dump-fetch -- pg_restore --exit-on-error -d teslamate_restore "/dumps/teslamate-postgres/teslamate/$D"; echo "rc=$?"
   ```
   PASS: `OK` and `rc=0`.
4. Compare before swapping:
   ```bash
   W=/private/tmp/teslamate-4.6
   kubectl exec -i deploy/teslamate-postgres -n home-automation -- psql -v ON_ERROR_STOP=1 -U teslamate -d teslamate_restore -tA < "$W/content.sql" | diff "$W/content.before" - && echo SAME
   ```
   Continue only on `SAME`.
5. Swap the names (Grafana holds connections, so close them first):
   ```bash
   kubectl exec deploy/teslamate-postgres -n home-automation -- psql -v ON_ERROR_STOP=1 -U teslamate -d postgres \
     -c "select pg_terminate_backend(pid) from pg_stat_activity where datname='teslamate'" \
     -c "alter database teslamate rename to teslamate_failed46" \
     -c "alter database teslamate_restore rename to teslamate"
   ```
   "is being accessed by other users" means Grafana reconnected in between: run it again.
6. Remove the `replicas: 0` line, commit with `--only`, push, and wait for the pod. Confirm with 4.1
   (4.5.0), 4.2 (`20261102130000|0|0`), 4.3 (`SAME`) and 4.6. If TeslaMate shows its sign-in page, the
   restored Tesla tokens are too old and the operator must sign in again.
7. Delete the scratch pod only: `kubectl delete pod tm-dump-fetch -n home-automation`. Keep
   `teslamate_failed46` until the operator agrees to drop it. Until then the nightly job dumps it too.

If the dump is unusable, the Longhorn backup proven in section 2.5 is the last resort
(`docs/sops/longhorn.md`); it is up to a day old.

## 6) Interference notes

- **Class.** `capability_change: true` makes the policy derive HUMAN-GATED, so the plan needs an attended
  window and a GO. Both backup gates are declared, so it would derive AUTO-BACKUP-GATED if a reviewer
  judges the optional new setting not to be a capability change.
- **Run order.** `grafana-14.9.0` restarts Grafana and downloads the newest TeslaMate dashboards. Running
  this plan first is better, because those dashboards expect the 4.6.0 schema. It is not a conflict.
- **conflicts_with** is declared here only; the other plans do not list this one back yet.
- Plans marked `exclusive` (kube-prometheus-stack, envoy-gateway, talos-hardware-watchdog and others)
  cannot share a slot anyway and are not listed.
- Do not run while `cronjob/db-dump-teslamate-postgres` (21:27 UTC) or the Longhorn backup (23:00 UTC) runs.
- Restore proofs of other plans use the same probe, which refuses to start while another one runs. Run
  them one after the other.
- If the car is driving at restart time, about a minute of positions is lost. Choose a parked car.
- Home Assistant is not restarted and holds no TeslaMate entities, so the voice-link step does not apply.
- Optional after success, operator only: enter the car's usable capacity when new on the settings page.
  Until then Battery Health estimates it, as before.
- When finished, delete `/private/tmp/teslamate-4.6` only after 4.7 has passed (it holds the rollback inputs).
