---
plan_id: penpot-1.17.0
component: penpot
pr: 723                               # Renovate, OPEN, retargeted to 1.18.0, one line only (chart version). NOT sufficient alone, see section 1.1.
                                      # The plan lands a direct commit on main and closes #723 as superseded.
kind: chart
current: "1.16.0"                     # live 2026-12-31: chart 1.16.0; backend/frontend/exporter pinned to app 2.19.3, admin-console 2.19.5
target: "1.18.0"                      # RE-PLANNED IN PLACE 2026-12-31 from 1.17.0 (plan_id kept). Chart default app is 2.20.1;
                                      # this plan pins all four images to 2.20.2 (section 1.4)
update_type: minor
risk: medium                          # forward-only DB migration and a rollback that needs a DB restore; but a dedicated 14 MB
                                      # database with one profile and one file, and all 7 migrations were rehearsed on a copy of the live schema.
est_duration_min: 45                  # pre-checks 8, dump + restore proof 7, edit/push 3, Flux + roll 8, verification 14, close-out 5.
                                      # Rollback, if needed, adds about 15.
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/penpot              # chart 1.18.0, image pins 2.19.3 -> 2.20.2 plus one for admin-console, fileDataBackend db, upgrade retries 0 then back to 3
    - deployment/penpot-backend       # rolls; its boot runs the 7 migrations
    - deployment/penpot-frontend      # rolls
    - deployment/penpot-exporter      # rolls
    - deployment/penpot-admin-console # rolls
    - statefulset/penpot-db           # NOT restarted; schema changed in place, scratch database created and dropped by 3.2
    - pvc/penpot-db-data              # data of the above (Longhorn volume pvc-280be202-dcc0-4eb6-b959-58ab70711d78)
    - pvc/penpot-assets               # CIFS, mounted by the backend; no migration touches it, the PVC is never edited or deleted
  shared:
    - db-migration/office             # ordering-only: one office DB migration at a time
    - monitoring                      # READ dependency only: section 4 reads Prometheus
    - gateway/envoy                   # READ dependency only: the browser gate goes through envoy-external; no route edit
depends_on: []
conflicts_with:
  - longhorn-1.13.0                   # swaps the storage engine under penpot-db-data while we migrate it
  - longhorn-priority-class-critical  # scales penpot-db and detaches its volume
  - talos-linux-1.14.6                # rolls all nodes: evicts penpot-db and the backend mid-migration
  - etcd-timeouts-5000-500            # restarts etcd under our Flux apply and kubectl-exec dump/restore stream
  - envoy-gateway-1.10.1              # swaps the gateway layer: the browser gate 4.6 cannot be attributed
  - cilium-1.20.6                     # rolls the CNI under the kubectl-exec dump/restore stream and the migrating backend
  - flux-reconciler-impersonation     # swaps the identity that applies namespace office: our delivery and rollback path
exclusive: false
security_ref: F-07a862c6              # partial driver; detail in sweep_findings only
capability_change: true               # app 2.19 -> 2.20: new Plugin API, RPC methods and import/export jobs, WebGL default for new
                                      # accounts, four snapshot RPC methods now require file-id. => operator GO, never unattended.
rollback_class: backup-restore        # upstream: "a failed upgrade is recovered from the backup" (section 1.3)
backup_gate: "RUNTIME GATE, not run yet. Step 3.1: pg_dump -Fc of database penpot streamed from pod penpot-db-0 to the Mac before the push. PASS needs all of: pg_dump exit 0, file over 1000000 bytes, exact per-table counts identical before and after the dump, and the sha256 of the copy sent back into the pod equal to the Mac file. Any miss is NO-GO."
restore_proof: "RUNTIME GATE, not run yet: no verified restore of this database exists as of 2026-12-31 (section 1.6). Step 3.2: that same Mac file is restored with pg_restore --exit-on-error into scratch database penpot_restoretest on the same PostgreSQL 19 server, then exact count(*) of all public tables and the md5 of every file_data blob are diffed against the live database. PASS only prints RESTORE_PROOF_OK on two empty diffs over at least 40 tables; an empty, truncated or partial restore exits non-zero or shows a diff. NO-GO otherwise."
finding_refs: [F-922ffce7]            # sweep version row "penpot: chart 1.16.0 -> 1.18.0"
status: draft
window: null
premises:
  - id: hr-on-chart-1.16.0
    why: The edit in 3.3 and the rollback target both assume chart 1.16.0.
    run: kubectl get helmrelease penpot -n office -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "1.16.0"
  - id: hr-ready
    why: A HelmRelease that is not Ready beforehand makes gate 4.1 meaningless.
    run: kubectl get helmrelease penpot -n office -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: backend-runs-2.19.3
    why: The migration delta in section 1.2 was read for 2.19.3 to 2.20.2.
    run: kubectl get deploy penpot-backend -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: penpotapp/backend:2.19.3
  - id: three-image-pins-in-git
    why: Section 1.1. Step 3.3 rewrites exactly three pins; without that the app does not move.
    run: "git show HEAD:kubernetes/apps/office/penpot/app/helmrelease.yaml | grep -c 'tag: 2.19.3'"
    expect_exact: "3"
  - id: db-is-dedicated-pg19
    why: Dump, restore proof and rollback run inside this pod with its PostgreSQL 19 tools.
    run: kubectl get statefulset penpot-db -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: '^postgres:19\.'
  - id: db-pod-ready
    why: The dump source must be serving.
    run: kubectl get pod penpot-db-0 -n office -o jsonpath='{.status.containerStatuses[0].ready}'
    expect_exact: "true"
  - id: backend-points-at-penpot-db
    why: If the backend used another server, the dump would protect the wrong database.
    run: kubectl get deploy penpot-backend -n office -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="PENPOT_DATABASE_URI")].value}'
    expect_exact: "postgresql://penpot-db:5432/penpot"
  - id: db-volume-healthy
    why: The database is migrated in place on this volume.
    run: kubectl get volumes.longhorn.io pvc-280be202-dcc0-4eb6-b959-58ab70711d78 -n storage -o jsonpath='{.status.robustness}'
    expect_exact: healthy
  - id: nightly-dump-job-active
    why: The nightly NAS dump is the second restore point.
    run: kubectl get cronjob db-dump-penpot-db -n office -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-31"
---

# penpot chart 1.16.0 -> 1.18.0 (app 2.19.3 -> 2.20.2)

## 1. Summary and why held

The engine held PR #723 as "structural": database migrations in the diff. The verdict is right, the
evidence is not. Re-planned on 2026-12-31 because the chart moved from 1.17.0 to 1.18.0; everything
below was measured again on that day unless it carries another date.

**The two migrations the engine names are not new.** `0080-mod-index-names` and
`0081-add-deleted-at-index-to-file-table` have been registered in our live database since 2026-06-27.
The engine looks up the chart version as an app tag, and `penpot/penpot` also has old app tags `1.17.0`
and `1.18.0`. The chart lives in `penpot/penpot-helm`; chart 1.18.0 carries app 2.20.1. The hop does
run migrations, but seven other ones (1.2).

### 1.1 Merging #723 alone does not upgrade Penpot

`helmrelease.yaml` pins backend, frontend and exporter to 2.19.3. Rendering chart 1.18.0 with today's
values gives those three 2.19.3 and only `admin-console` 2.20.1. The HelmRelease would go Ready, no
migration would run, and the versions would be further apart. This plan moves the pins in the same
commit.

What else changes between the rendered charts 1.16.0 and 1.18.0 with the edit from 3.3: the four image
tags, the version labels, `PENPOT_FILE_DATA_BACKEND` (`legacy-db` to `db`, our own edit), and one new
variable: the exporter now also gets `PENPOT_FLAGS`, with the same value as the backend. The exporter
parses it with the shared flag parser, which ignores unknown words. Nothing else.

### 1.2 The migrations that will run

`backend/src/app/migrations.clj`, tag 2.19.3 against 2.20.2. 2.20.2 has the same list and the same SQL
files as 2.20.1. The first four files differ from 2.20.0 only in comments and one error text.

| Step | What it does | Effect here |
|---|---|---|
| `0154-add-job-table` | New `job` table; old `task` table stays | additive, `task` is empty |
| `0158-partition-file-change` | Renames `file_change`, creates it again with 16 hash partitions, copies the rows, new primary key `(file_id, id)`, drops `data_backend` and `data_ref_id`, drops the old table if it was empty. Refuses above 10 GB or 2 million rows | **not reversible**; 0 rows here, so the old table is dropped at once |
| `0159-add-file-data-storage-object-id` | Moves the pointer from `metadata` into a new column with a foreign key | **not reversible** where rows exist; 0 of our rows use the `storage` backend |
| `0159-consumer-generalization` | `audit_log` gets `seq`, `xid` and NOT NULL `source`; adds a cursor table and indexes; drops `audit_log_pending` | 2 rows |
| `0160-add-profile-delete-indexes` | Five indexes | additive |
| `0161-mod-file-table-cleanup` | Drops `file.data_backend`, `file.data_ref_id` and their indexes; fillfactor back to 100 | **not reversible**; our one `file` row has neither `data` nor `data_ref_id` set |
| `0162-mod-storage-object-fillfactor` | Fillfactor back to 100 | setting only |

All steps run in one transaction at backend boot (`app.util.migrations/impl-migrate`), so a failing
step rolls back all of them. The backend startup probe allows 300 s.

**Rehearsed 2026-12-31:** the live schema plus the live rows of `migrations`, `file`, `file_data`,
`audit_log` and `storage_object` were loaded into a throwaway local PostgreSQL 16. The seven upstream
files ran in order in one transaction: exit 0, steps 173 to 180, 16 partitions, no `file_change_legacy`,
the two `file` columns gone, row counts unchanged, md5 of the stored file unchanged and equal to live.
Limits: the server was 16, not 19; the other tables were empty; this was the SQL, not the backend.
**It is not a restore proof** (1.6).

### 1.3 Release notes 2.20.0 to 2.20.2, breaking changes

All of them are in 2.20.0; 2.20.1 and 2.20.2 list none.

- "The storage pointer has no schema rollback [...] a failed upgrade is recovered from the backup."
  Hence `rollback_class: backup-restore`.
- The manual upgrade runbook is "only for large instances". Not us: do not follow it.
- The consumer handover applies only if `:audit-log-archive` or `:audit-log-gc` was on. Neither is in
  our flags or in the 2.19.3 defaults, and 0 `audit_log` rows are archived.
- `PENPOT_FILE_DATA_BACKEND=legacy-db` becomes read-only and is treated as `db`. **The chart default
  still sets `legacy-db`, and our pod has it.** Upstream says to set `db`; step 3.3 does.
- API clients: four snapshot methods need `file-id`, and import errors have new codes. The web app
  needs no change.

### 1.4 Why app 2.20.2 and not the chart default

Chart 1.18.0 (2026-12-29) ships app 2.20.1. Upstream released 2.20.2 a few hours later, with no chart
yet. It adds no migration and no configuration, and all four images exist for amd64. So this plan pins
all four components to 2.20.2, the same way 2.19.3 was pinned before. `admin-console` gets a pin too,
otherwise it would stay on 2.20.1. See `security_ref`.

This removes the reason the 1.17.0 plan gave for waiting: 2.20.1 fixed the error page after the 2.20
update (#13552) and the failing file export (#12272). Pre-check 2.2 looks for anything newer.

### 1.5 Database hosting

Penpot does not share a database server. `statefulset/penpot-db` (`postgres:19.0`, namespace office)
holds only `penpot`, 14 MB, 43 tables, one profile, one file. No other app is in the blast radius.

### 1.6 Dump and restore proof: what exists and what is missing

| Item | State on 2026-12-31 |
|---|---|
| Nightly logical dump | **Exists.** CronJob `office/db-dump-penpot-db`; the run of 2026-12-30 21:45 UTC logged `OK penpot: 2892890B`. The job checks the size and that `pg_restore --list` can read the file, not a restore |
| Longhorn backup of the volume | **Exists.** `longhorn-backup-age.py` says FRESH, 2026-12-30 23:07 UTC |
| A restore of either one, with contents compared | **Missing.** No record in `docs/sops/backup.md`, no `$HOME/backups/penpot`, no other trace found |
| Entry in `data_protection` (`runbooks/auto-update-policy.yaml`) | **Missing.** This is what the engine means by "no verified dump + restore proof declared" |

**How this plan closes the gap:** 3.1 and 3.2 take a fresh dump and restore it into a scratch database
in the same window, before the push. They write to the database server, so they were not run while
planning. Until 3.2 prints `RESTORE_PROOF_OK`, there is no proof and no push.

The `data_protection` entry is not needed for this plan, because `capability_change: true` keeps it
human-gated anyway. To add it later, first run the proof tool once and see it pass (never run for this
volume; it creates scratch objects in the cluster). The defaults for data directory and role do not
fit this database:
`runbooks/backup-restore-proof.py --volume pvc-280be202-dcc0-4eb6-b959-58ab70711d78 --image postgres:19.0 --pgdata /var/lib/postgresql/data/pgdata19 --superuser penpot --smoke-table penpot.file`

## 2. Pre-checks

Run everything from the repo root in one shell. Any unexpected result is NO-GO.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export W="$HOME/backups/penpot/$(date -u +%Y%m%dT%H%M%SZ)"; umask 077; mkdir -p "$W"
export HR=kubernetes/apps/office/penpot/app/helmrelease.yaml
export HOST=$(kubectl get httproute penpot -n office -o jsonpath='{.spec.hostnames[0]}')
q() { kubectl exec -n office penpot-db-0 -c app -- psql -U penpot -d "$1" -At -v ON_ERROR_STOP=1 -c "$2"; }
cat > "$W/counts.sql" <<'SQL'
select c.relname||'|'||(xpath('/row/c/text()', query_to_xml(format('select count(*) as c from public.%I', c.relname), false, true, '')))[1]::text from pg_class c join pg_namespace n on n.oid=c.relnamespace where n.nspname='public' and c.relkind in ('r','p') and not c.relispartition order by 1
SQL
BLOB="select file_id,id,type,length(data),md5(data) from file_data order by 1,2"
```

1. **Premises and git state.**
   ```bash
   .venv/bin/python3 runbooks/plan-premises.py penpot-1.17.0 --require-premises
   git status --short -- "$HR"          # expect: no output
   git log -1 --format=%H -- "$HR" | tee "$W/pre.sha"
   ```
2. **Newest chart.**
   ```bash
   curl -fsS https://helm.penpot.app/index.yaml | grep -E '^ +(version|appVersion):' | head -2
   ```
   Expect `2.20.1` and `1.18.0`. Then the newest app release:
   ```bash
   gh release list -R penpot/penpot -L 8 | grep -E '^2\.(2[0-9]|[3-9][0-9])\.'      # first line expected: 2.20.2
   ```
   A newer chart or app: STOP and re-plan, because it can bring more migrations and changes the counts
   in 4.2.
3. **Migration baseline.**
   ```bash
   q penpot "select count(*) from migrations"                                       # expect 173
   q penpot "select count(*) from file_data where backend='storage'"                # expect 0
   q penpot "select pg_total_relation_size('file_change') < 10::bigint*1024^3"      # expect t
   q penpot "select count(*) from file where data is not null or data_ref_id is not null"   # expect 0
   q postgres "select datname from pg_database where datname like 'penpot_%'"       # expect no output
   ```
4. **Second restore points are fresh.**
   ```bash
   .venv/bin/python3 runbooks/longhorn-backup-age.py pvc-280be202-dcc0-4eb6-b959-58ab70711d78   # expect FRESH, exit 0
   kubectl get job -n office -o name | grep db-dump-penpot-db
   ```
5. **Nobody is working in Penpot.** Edits made between the dump and the roll are lost in a rollback.
   ```bash
   q penpot "select max(modified_at) from file"      # expect older than one hour (2026-10-23 when planned)
   ```

## 3. Steps

### 3.1 Dump (backup_gate)

```bash
q penpot "$(cat "$W/counts.sql")" > "$W/counts.before"
q penpot "$BLOB" > "$W/blob.before"
kubectl exec -n office penpot-db-0 -c app -- pg_dump -U penpot -d penpot -Fc > "$W/penpot.dump" && echo DUMP_RC_OK
q penpot "$(cat "$W/counts.sql")" > "$W/counts.after"
[ "$(wc -c < "$W/penpot.dump")" -gt 1000000 ] && diff "$W/counts.before" "$W/counts.after" && echo DUMP_STABLE
kubectl exec -i -n office penpot-db-0 -c app -- sh -c 'umask 077; cat > /tmp/penpot.dump' < "$W/penpot.dump"
A=$(shasum -a 256 "$W/penpot.dump" | cut -d' ' -f1)
B=$(kubectl exec -n office penpot-db-0 -c app -- sha256sum /tmp/penpot.dump | cut -d' ' -f1)
[ -n "$A" ] && [ "$A" = "$B" ] && echo SHA_OK
```

Need all three: `DUMP_RC_OK`, `DUMP_STABLE`, `SHA_OK`. If only the diff fails, a background job wrote
in between: repeat 3.1. The dump was 2.9 MB on 2026-12-29.

Do not pipe the dump into `pg_restore --list` through `kubectl exec -i`. It closes stdin early and
`kubectl` hangs (measured 2026-12-29). Always copy the file into the pod first.

### 3.2 Restore proof (restore_proof)

```bash
q postgres "create database penpot_restoretest owner penpot template template0"
kubectl exec -n office penpot-db-0 -c app -- pg_restore -U penpot -d penpot_restoretest --no-owner --exit-on-error /tmp/penpot.dump && echo RESTORE_RC_OK
q penpot_restoretest "$(cat "$W/counts.sql")" > "$W/counts.restored"
q penpot_restoretest "$BLOB" > "$W/blob.restored"
[ "$(wc -l < "$W/counts.restored")" -ge 40 ] && [ -s "$W/blob.restored" ] \
  && diff "$W/counts.before" "$W/counts.restored" && diff "$W/blob.before" "$W/blob.restored" && echo RESTORE_PROOF_OK
q postgres "drop database penpot_restoretest"
```

Need `RESTORE_RC_OK` and `RESTORE_PROOF_OK`, otherwise NO-GO. Drop the scratch database either way,
or the nightly dump job picks it up.

### 3.3 Edit

`retries: 0` stops Flux from automatically rolling back to 2.19.3 on an already migrated database.

```bash
cat > "$W/edit.py" <<'PY'
import re,sys
p=sys.argv[1]; s=open(p).read()
pin=re.compile(r"      # Pinned past the chart's appVersion \(2\.19\.1\): 2\.19\.3 is the upstream patch\n      # release\. Drop this override once a chart bump carries 2\.19\.3 or later\.\n      image:\n        tag: 2\.19\.3\n")
new="      # Pinned past the chart's appVersion (2.20.1): 2.20.2 is the upstream patch\n      # release. Drop this override once a chart bump carries 2.20.2 or later.\n      image:\n        tag: 2.20.2\n"
s,n=pin.subn(new,s); assert n==3,n
s,n=re.subn(r"(?m)^      version: 1\.16\.0$","      version: 1.18.0",s); assert n==1,n
s,n=re.subn(r"(  upgrade:\n    cleanupOnFail: true\n    remediation:\n      retries: )3\n",r"\g<1>0\n",s); assert n==1,n
s,n=re.subn(r"(?m)^      objectsStorage:\n","      # 2.20 treats the chart default legacy-db as db and warns; say what is used.\n      fileDataBackend: \"db\"\n      objectsStorage:\n",s); assert n==1,n
s,n=re.subn(r"(?m)^    # Persistence for assets",lambda m:"    # Admin console\n    adminConsole:\n"+new+"\n"+m.group(0),s); assert n==1,n
open(p,"w").write(s); print("EDIT_OK")
PY
python3 "$W/edit.py" "$HR" && git diff -- "$HR"
```

Expect `EDIT_OK` and this diff only (dry-tested 2026-12-31): chart `1.16.0` to `1.18.0`, `retries` 3 to
0, two added lines for `fileDataBackend`, three pins `2.19.3` to `2.20.2` with their comments, and a new
`adminConsole` block with the same pin. The result renders with chart 1.18.0: four images at 2.20.2.

### 3.4 Commit and push

```bash
task kubeconform
git commit --only "$HR" -m "feat(penpot): chart 1.16.0 -> 1.18.0, app 2.20.2 (plan penpot-1.17.0)"
git show --stat HEAD && git log -1 --format=%s      # only this file, and your subject
git push
```

Flux applies through the webhook. Wait for the backend; the first command must print the new image
before the second one means anything:

```bash
kubectl get deploy penpot-backend -n office -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'   # penpotapp/backend:2.20.2
kubectl rollout status deploy/penpot-backend -n office --timeout=8m
```

If the new backend pod does not become Ready within 8 minutes, go to section 5.

### 3.5 After section 4 passes

1. In `$HR` set `upgrade.remediation.retries` back to `3`, commit with `--only`, push.
2. `gh pr close 723 --comment "Superseded by a direct commit on main (plan penpot-1.17.0)."`
3. `kubectl exec -n office penpot-db-0 -c app -- rm -f /tmp/penpot.dump`
4. Keep `$W` for 14 days. It holds password hashes: do not copy it elsewhere.

## 4. Verification

Run 4.1 to 4.5 before anyone opens a file in the browser.

1. **Versions.** All four lines must end in `2.20.2`. A leftover `2.19.3` is the failure from 1.1.
   ```bash
   for d in backend frontend exporter admin-console; do kubectl rollout status deploy/penpot-$d -n office --timeout=3m; kubectl get deploy penpot-$d -n office -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'; done
   kubectl get helmrelease penpot -n office     # Ready True, chart penpot@1.18.0
   ```
2. **Migrations ran.** A backend still on 2.19.3 prints 0, 173, 0, t and 2.
   ```bash
   q penpot "select count(*) from migrations where step in ('0154-add-job-table','0158-partition-file-change','0159-add-file-data-storage-object-id','0159-consumer-generalization','0160-add-profile-delete-indexes','0161-mod-file-table-cleanup','0162-mod-storage-object-fillfactor')"   # 7
   q penpot "select count(*) from migrations"                                              # 180
   q penpot "select count(*) from pg_inherits where inhparent='file_change'::regclass"     # 16
   q penpot "select to_regclass('job') is null"                                            # f
   q penpot "select count(*) from information_schema.columns where table_schema='public' and table_name='file' and column_name in ('data_ref_id','data_backend')"   # 0
   ```
3. **The data survived.**
   CONTENTS ASSERTION: every design file, project, team and profile row, and the bytes of every stored
   file, are unchanged by the migration. Measured by exact counts and md5, compared to the baseline
   from 3.1.
   ```bash
   T='^(file|file_data|file_media_object|project|team|profile|team_profile_rel|project_profile_rel)[|]'
   q penpot "$(cat "$W/counts.sql")" > "$W/counts.new"; q penpot "$BLOB" > "$W/blob.new"
   [ "$(grep -cE "$T" "$W/counts.new")" = 8 ] && diff <(grep -E "$T" "$W/counts.before") <(grep -E "$T" "$W/counts.new") \
     && diff "$W/blob.before" "$W/blob.new" && echo DATA_OK
   ```
   Need `DATA_OK`. An empty table or a missing file shows up as a diff.
4. **Backend log.**
   ```bash
   kubectl logs deploy/penpot-backend -n office -c penpot-backend > "$W/backend.log"
   grep -c 'starting http server' "$W/backend.log"                                    # at least 1
   grep -E '\] [EW] ' "$W/backend.log" | grep -v 'app.tasks.telemetry'                # expect no output
   ```
   The `telemetry` warnings ("unable to send legacy report") are there before the upgrade too. Do not
   filter by year: Penpot logs the week year, so 2026-12-29 is printed as `2027-12-29`.
5. **Reachable and stable, 10 minutes after the roll.**
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' "https://$HOST/"                          # 200
   kubectl get pods -n office -l app.kubernetes.io/instance=penpot                    # 4 pods Ready, 0 restarts
   ```
   CONTROL: metric kube_deployment_status_replicas_available — 1 for each of the four penpot deployments
   (`namespace="office"`); an empty result is a failure.
   CONTROL: alertname ContainerOOMKilled — not firing for `penpot-*` containers in office.
6. **Real use, in the browser with a signed-in account.** The operator, or Chrome with the operator's
   session.
   - Log in, open the dashboard and the existing file: the canvas shows its content, no error page.
     An error page here was a 2.20.0 bug, fixed in 2.20.1 (1.4).
   - Create a draft file, draw a rectangle, wait for "saved", reload: the rectangle is still there.
   - Export the board as PNG and as PDF: both open. This is the exporter gate.
   - Then `q penpot "select count(*) from file_change"` prints at least 1. This proves a write into the
     new partitioned table; the baseline is 0.
   - Delete the draft file.
7. **Next morning.** The nightly dump of the migrated database worked.
   CONTROL: metric db_dump_last_success_timestamp_seconds — `dbinstance="penpot-db"`, `database="penpot"`,
   newer than the upgrade.
   CONTROL: alertname DbDumpRunFailed — not firing for `penpot-db`.

## 5. Rollback

First find out whether the schema moved:

```bash
q penpot "select count(*) from migrations"
```

**Prints 173** (the backend never migrated, or the transaction rolled back): the database is
untouched. Run 5.1 without its `rb.py` line, then check 5.4. Skip 5.2 and 5.3.

**Prints 180:** a plain `git revert` is NOT enough. 2.19.3 would start, because it ignores unknown
steps, but it would run on `file` and `file_change` tables without two of their columns. Upstream supports only a
restore. Everything changed in Penpot since 3.1 is lost: tell the operator first if someone has worked
in it.

### 5.1 Old version back, backend stopped

```bash
cat > "$W/rb.py" <<'PY'
import re,sys
p=sys.argv[1]; s=open(p).read()
s,n=re.subn(r"(    backend:\n      replicaCount: )1\n",r"\g<1>0\n",s); assert n==1,n
s,n=re.subn(r"(  upgrade:\n    cleanupOnFail: true\n    remediation:\n      retries: )3\n",r"\g<1>0\n",s); assert n==1,n
open(p,"w").write(s); print("RB_OK")
PY
git show "$(cat "$W/pre.sha"):$HR" > "$HR"
python3 "$W/rb.py" "$HR"            # RB_OK (dry-tested 2026-12-31); chart 1.16.0 renders replicas 0
git commit --only "$HR" -m "revert(penpot): chart 1.18.0 -> 1.16.0, backend at 0 for DB restore (plan penpot-1.17.0)" && git push
kubectl get pods -n office | grep penpot-backend      # wait until there is no output
```

### 5.2 Put the dump back

The migrated database is renamed, not dropped, so nothing is destroyed. The swap SQL was tested on a
local PostgreSQL with an open client connection. If the pod restarted, `/tmp/penpot.dump` is gone:
repeat the copy and sha256 lines from 3.1 first.

```bash
q postgres "alter database penpot with allow_connections false"
q postgres "select count(pg_terminate_backend(pid)) from pg_stat_activity where datname='penpot'"
q postgres "alter database penpot rename to penpot_failed_220"
q postgres "create database penpot owner penpot template template0"
kubectl exec -n office penpot-db-0 -c app -- pg_restore -U penpot -d penpot --no-owner --exit-on-error /tmp/penpot.dump && echo RESTORE_RC_OK
q penpot "$(cat "$W/counts.sql")" | diff "$W/counts.before" - && q penpot "$BLOB" | diff "$W/blob.before" - && echo ROLLBACK_DATA_OK
```

Need `RESTORE_RC_OK` and `ROLLBACK_DATA_OK` before 5.3. If the Mac dump is unusable, use the newest
nightly dump on the NAS (`db-dumps/penpot-db/penpot/`, `docs/sops/backup.md`, "Restore").

### 5.3 Start the backend

```bash
git show "$(cat "$W/pre.sha"):$HR" > "$HR"
git commit --only "$HR" -m "revert(penpot): backend back to 1 replica on 2.19.3 (plan penpot-1.17.0)" && git push
```

### 5.4 Confirm

- Images: backend, frontend and exporter 2.19.3, admin-console 2.19.5; HelmRelease Ready on
  `penpot@1.16.0`.
- `q penpot "select count(*) from migrations"` prints 173.
- Log in and open the existing file.
- After 7 good days: `q postgres "drop database penpot_failed_220"`.

The CIFS asset files are not part of the dump. No migration touches them. After a restore, check that
images in the file still display.

## 6. Interference notes

- **HUMAN-GATED** (`capability_change: true`): needs an operator GO and an attended window, because 4.6
  needs a signed-in browser.
- **Do not let Step 0 or anyone merge #723 on its own**, see 1.1.
- If someone moves the 2.19.3 pins to another 2.19.x release first, two premises and `edit.py` fail on
  purpose. Update both to that tag and compare its migration list with 2.19.3 before running.
- Penpot is down for one to two minutes while the backend starts. No other app uses this database.
- `penpot-db` and `penpot-cache` are separate app-template releases. `app-template-5.4.0` changes only
  their labels; if both share a window, run that plan completely before or after this one.
- The nightly dump runs at 21:45 UTC. Do not start 3.1 or 5.2 around that time.
- During the roll the old 2.19.3 backend serves next to the migrating one for a moment. With 0
  `file_change` rows and nobody editing (pre-check 2.5) that is harmless.
