---
plan_id: postgres-fleet-19.0
component: postgres                    # coverage group postgres-fleet-19.0 (image-fleet, 11 members): the pg_dump CLIENT image of the 11 Postgres db-dump CronJobs
pr: null                               # no Renovate PR for 19.x exists (gh pr list, 2026-11-20). #559 is the 18.7-alpine digest refresh of the same 11 lines.
kind: image
current: "18.7-alpine"                 # docker.io/library/postgres:18.7-alpine@sha256:b6972e11... on initContainer `dump` of all 11 CronJobs (live 2026-11-20)
target: "19.0-alpine"                  # RECOMMENDATION: DO NOT APPLY NOW (section 1). Registry 2026-11-20T02:06Z: the tag resolves to an EMPTY index (0 platform manifests).
update_type: major
risk: medium                           # no server, no schema, revert is complete - but the property at stake is the restorability of every Postgres logical backup
est_duration_min: 60                   # pre-checks 10 | edit+commit+push 5 | reconcile 5 | 3 manual dump Jobs 15 | cross-major restore proof 20 | close-out 5
needs_reboot: false
touches:
  namespaces: [ai, databases, home-automation, kube-system, media, office]   # NOT `backup`: the CronJobs live next to their database; only the Flux Kustomizations are in `backup`
  resources:
    - cronjob/ai/db-dump-paperclip-postgresql
    - cronjob/databases/db-dump-postgresql
    - cronjob/databases/db-dump-superset-pg18
    - cronjob/home-automation/db-dump-teslamate-postgres
    - cronjob/home-automation/db-dump-traccar-postgres
    - cronjob/kube-system/db-dump-authentik-pg
    - cronjob/media/db-dump-immich-postgres
    - cronjob/office/db-dump-affine-pg
    - cronjob/office/db-dump-mealie-pg
    - cronjob/office/db-dump-penpot-db
    - cronjob/office/db-dump-sure-pg
    - kustomization/backup/db-dumps-ai
    - kustomization/backup/db-dumps-databases
    - kustomization/backup/db-dumps-home-automation
    - kustomization/backup/db-dumps-kube-system
    - kustomization/backup/db-dumps-media
    - kustomization/backup/db-dumps-office
    # CLIENT surfaces, read by the Jobs, not edited:
    - pvc/db-dumps (one per namespace above, class cifs-db-dumps, Retain) - written below /dumps/<instance>/ only; NEVER deleted or recreated by this plan
    - service/monitoring/prometheus-pushgateway
  shared:
    - monitoring                       # section 4 reads Prometheus; the Jobs feed the DbDump* alerts
    - cifs-db-dumps                    # NAS backups share, directory db-dumps (shared by all 14 dump Jobs)
    - offsite-backup                   # offsite-backup-core (00:40 UTC) carries the dump tree off-site; offsite-assure reads its freshness
    - postgres-servers                 # every dumped instance is read as a client (11 servers: majors 14, 16, 18)
depends_on: []
conflicts_with:
  - postgres-fleet-18.7-bookworm       # draft: restarts authentik-pg and mealie-pg, two of the servers the section 4 dump Jobs read
  - postgres-digest-refresh-2026-11    # vetted, sun-attended:2026-12-20: restarts shared postgresql, affine-pg, sure-pg, superset-pg18, paperclip-postgresql
  - kube-prometheus-stack-93.3.0       # draft, exclusive: restarts Prometheus, the instrument every gate in section 4 reads
  - longhorn-1.13.0                    # vetted, exclusive, sun-attended:2026-11-22: engine work under every dumped server's volume
  - talos-linux-1.14.6                 # draft, exclusive: node roll moves the database pods mid-dump
exclusive: false
security_ref: null
capability_change: false               # same tool (pg_dump/pg_dumpall/pg_restore/psql), same script, same outputs; no feature, route, permission or exposure change
rollback_class: git-revert             # custom-archive format is 1.16 in BOTH REL_18_STABLE and REL_19_STABLE (pg_backup_archiver.h), so an 18.x pg_restore still reads 19-made dumps
finding_refs: []                       # `policy-cli.py finding list --grep db-dump | postgres:19 | 19.0-alpine` returned no rows on 2026-11-20 (see report: DSN state not independently confirmed)
review: null
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - db-dump client 19.0-alpine landed via Renovate #575 (9da1e35b0, 2026-12-01); 11/11 CronJobs on 19.0, dumps green
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-20"
premises:
  - id: dump-jobs-on-18-alpine
    why: The sed in section 3 matches an 18.x-alpine digest pin on all 11 Postgres dump CronJobs. Any other count means the fleet moved or a job was added or removed, and the plan must be re-read.
    run: kubectl get cronjob -A -o jsonpath='{range .items[*]}{.metadata.name}={.spec.jobTemplate.spec.template.spec.initContainers[0].image}{"\n"}{end}' | grep -c '^db-dump-.*=docker.io/library/postgres:18\.'
    expect_exact: "11"
  - id: no-dump-job-on-19-yet
    why: A dump job already on 19 means this plan (or a merge) already landed in part.
    run: kubectl get cronjob -A -o jsonpath='{range .items[*]}{.metadata.name}={.spec.jobTemplate.spec.template.spec.initContainers[0].image}{"\n"}{end}' | grep -c 'postgres:19'
    expect_exact: "0"
  - id: no-server-on-major-19
    why: The client bump must land BEFORE any dumped server reaches major 19 (pg_dump refuses a newer server). A server already on 19 means its dump is already failing - that is an incident, not this plan's window step.
    run: kubectl get pods -A -o jsonpath='{range .items[*]}{.spec.containers[*].image}{"\n"}{end}' | grep -c -e 'postgres:19' -e 'pg19'
    expect_exact: "0"
  - id: db-dumps-kustomizations-ready
    why: The change is delivered by the seven db-dumps Flux Kustomizations in namespace backup; all must be Ready before a commit lands in them.
    run: kubectl get kustomization -n backup -o jsonpath='{range .items[*]}{.metadata.name}={.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' | grep -c '^db-dumps-.*=True'
    expect_exact: "7"
  - id: pushgateway-service-present
    why: Every gate in section 4 reads what the Jobs push to prometheus-pushgateway.monitoring port 9091.
    run: kubectl get svc prometheus-pushgateway -n monitoring -o jsonpath='{.spec.ports[0].port}'
    expect_exact: "9091"
  - id: no-leftover-verification-jobs
    why: Section 4 creates Jobs named pg19v-*; a leftover from an aborted run would be mistaken for this run's evidence.
    run: kubectl get jobs -A -o name | grep -c pg19v-
    expect_exact: "0"
---

# postgres 18.7-alpine -> 19.0-alpine on the 11 Postgres db-dump CronJobs (recommendation: HOLD on 18.x)

## 1. Summary & why held

**Recommendation: do not run this now.** Keep the dump client on `18.x-alpine` and take its 18.x patch/digest updates (PR #559). Sections
2-5 are the procedure for the day a trigger below fires; until then the plan is a recorded decision, and the reviewer should consider
moving it to `status: blocked` rather than `vetted`.

**What the group is.** Not database servers. Each member is the `dump` initContainer of a `db-dump-<instance>` CronJob (deployed
2026-11-17, `kubernetes/apps/backup/db-dumps/`), which uses the image only as a client toolbox: `psql` (list databases), `pg_dump
--format=custom`, `pg_dumpall --globals-only`, `pg_restore --list` (validation), all from `base/db-dump.sh`. The dispatch said namespace
`backup`; live, the CronJobs sit in the database's own namespace and only the seven Flux Kustomizations are in `backup`.

| CronJob | ns | Server workload | Server image (live 2026-11-20) | Major |
|---|---|---|---|---|
| db-dump-immich-postgres | media | deploy/immich-postgres | ghcr.io/immich-app/postgres:14-vectorchord0.4.3-pgvectors0.2.0 | 14 |
| db-dump-postgresql | databases | deploy/postgresql | pgvector/pgvector:0.8.7-pg16 | 16 |
| db-dump-affine-pg | office | deploy/affine-pg | pgvector/pgvector:0.8.7-pg16 | 16 |
| db-dump-sure-pg | office | deploy/sure-pg | pgvector/pgvector:0.8.7-pg16 | 16 |
| db-dump-superset-pg18 | databases | deploy/superset-pg18 | postgres:18.6-alpine | 18 |
| db-dump-paperclip-postgresql | ai | deploy/paperclip-postgresql | postgres:18.6-alpine | 18 |
| db-dump-authentik-pg | kube-system | deploy/authentik-pg | postgres:18.6-bookworm | 18 |
| db-dump-mealie-pg | office | deploy/mealie-pg | postgres:18.6-bookworm | 18 |
| db-dump-penpot-db | office | statefulset/penpot-db | postgres:18.6 | 18 |
| db-dump-teslamate-postgres | home-automation | deploy/teslamate-postgres | postgres:18.6 | 18 |
| db-dump-traccar-postgres | home-automation | deploy/traccar-postgres | postgres:18.6 | 18 |

No server is on major 19 and no open plan moves one there (`postgres-fleet-18.7-bookworm` and `postgres-digest-refresh-2026-11` stay
inside 18 and 16).

**Why it is held.** `coverage.py` routes every major to PLAN ("major - needs an assessed window plan"). No deny rule is involved.

**Finding 1 - the target tag cannot be pulled today.** PostgreSQL 19.0 is GA (`postgresql.org/versions.json`: major 19, `firstRelDate`
2026-11-19, `current: true`; the docs banner reads "November 19, 2026: PostgreSQL 19 Released!"). The Docker Hub tag exists and is not
a beta/rc name, but on 2026-11-20T02:06Z the registry answered `19.0-alpine`, `19.0-alpine3.24`, `19.0` and `19-alpine` (index
`sha256:eb37f586...`, pushed 01:08Z) with an 89-byte body `{"manifests":[],...}`: zero platform manifests. The same request for
`18.7-alpine` and `19rc2-alpine` returns 16 manifests with one `amd64` child. Hub metadata agrees (`images: []`, `full_size: 0`).
A pin to that digest would leave all 11 dump pods unable to pull, and the first signal would be `DbDumpStale` after 36 h. Pre-check 2.2
is the gate; it fails today.

**Finding 2 - version rules (upstream source and docs, not inferred).**

- `pg_dump` 19 docs (`docs/19/app-pgdump.html`, Notes): "pg_dump can also dump from PostgreSQL servers older than its own version.
  (Currently, servers back to version 9.2 are supported.) However, pg_dump cannot dump from PostgreSQL servers newer than its own major
  version; it will refuse to even try". Source: `pg_dump.c` sets `minRemoteVersion = 90200`, `maxRemoteVersion = (PG_VERSION_NUM / 100)
  * 100 + 99`, and `pg_backup_db.c` aborts with "aborting because of server version mismatch". So a 19 client can dump the 14, 16 and
  18 servers, and an 18 client can dump all of them too. The client must be at least the highest server major: today that is 18.
- Same Notes paragraph: "it is not guaranteed that pg_dump's output can be loaded into a server of an older major version - not even if
  the dump was taken from a server of that version." That is the cost: after the bump, the seven major-18 instances (authentik, mealie,
  penpot, teslamate, traccar, superset, paperclip) move from a same-major dump to a newer-client dump whose restore into the server it
  came from is no longer covered by upstream's guarantee. Today that exposure exists only for the four 14/16 instances.
- Archive header: `K_VERS_MINOR 16` (format 1.16) in both `REL_18_STABLE` and `REL_19_STABLE` `pg_backup_archiver.h`. An 18.x
  `pg_restore` can still open a 19-made custom dump, which is what makes the rollback a plain revert.
- 19.0 release notes, dump-related entries: `standard_conforming_strings` forced on in the server (affects loading pre-19 dumps into a
  19 server, not this direction), "Allow pg_dump to include restorable extended statistics", and large-object access for
  `pg_read_all_data`. None is needed by `db-dump.sh`.

**Why hold.** The bump buys nothing while every server is at 18 or below, 18 is supported until 2030-11-14, and it widens the
unguaranteed restore direction from 4 instances to 11 on a backup pipeline that is three days old and has one Postgres restore proof
(teslamate, same major, `docs/sops/backup.md` "Restore proof (2026-11-17)").

**Triggers for revisiting (any one):**

1. A plan is drafted that moves any dumped server to major 19. This plan then becomes that plan's `depends_on` (client first: an 18
   client aborts against a 19 server).
2. PostgreSQL 18 approaches end of support (2030-11-14).
3. A defect fixed only in the 19 client affects these dumps.

In every case pre-check 2.2 must pass and the target should be re-read as the then-current 19.x (refresh in place, keep the plan_id).

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Stop on any FAIL.

2.1 A trigger from section 1 has fired and is named in the window notes. No trigger: stop, this plan does not run.

2.2 The target tag carries a pullable amd64 image. Prints the amd64 child count; PASS is `1`. Measured 2026-11-20: `0` (the failure
this gate exists for).

```bash
TOKEN=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/postgres:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -s -D /tmp/pg19.hdr -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json" \
  https://registry-1.docker.io/v2/library/postgres/manifests/19.0-alpine -o /tmp/pg19.idx
grep -o '"architecture":"amd64"' /tmp/pg19.idx | wc -l | tr -d ' '
grep -i docker-content-digest /tmp/pg19.hdr      # the index digest to pin in section 3
```

2.3 Premises: `.venv/bin/python3 runbooks/plan-premises.py postgres-fleet-19.0 --require-premises` prints PASS for all six.

2.4 Last night's dumps are good for all 14 instances (baseline for 4.2). PASS: `14` and no `0` value.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:19090/api/v1/query --data-urlencode 'query=db_dump_instance_last_run_ok{job="db-dumps"}' | python3 -c "
import sys,json
r=json.load(sys.stdin)['data']['result']
print(len(r)); [print(x['metric'].get('dbinstance'),x['value'][1]) for x in r]"
curl -s http://localhost:19090/api/v1/query --data-urlencode 'query=db_dump_size_bytes{job="db-dumps"}' > /tmp/pg19-size-before.json
kill $PF 2>/dev/null
```

2.5 Not between 21:00 and 01:00 UTC (dump Jobs 21:15-21:54, Longhorn backup 23:00, off-site core 00:40), and none of the plans in
`conflicts_with` ran in this window.

2.6 No open PR rewrites the same 11 lines unmerged: `gh pr list --state open --search "postgres in:title"`; if #559 (or its successor)
is open, let Step 0 or the operator settle it first.

## 3. Steps

3.1 Set the digest from 2.2 and rewrite the 11 pins (digest-agnostic match, so an intervening 18.x digest refresh does not make it a
no-op). The `report` container's python image is not matched.

```bash
NEW=sha256:<index digest printed by 2.2>
grep -rlE 'docker\.io/library/postgres:18\.[0-9]+-alpine@sha256:[0-9a-f]{64}' kubernetes/apps/backup/db-dumps | while read -r f; do
  sed -i '' -E "s#docker\.io/library/postgres:18\.[0-9]+-alpine@sha256:[0-9a-f]{64}#docker.io/library/postgres:19.0-alpine@${NEW}#" "$f"
done
git diff --stat -- kubernetes/apps/backup/db-dumps      # must list exactly 11 files, 11 insertions, 11 deletions
```

Dry-tested 2026-11-20 on a scratch copy of `office/cronjob-sure-pg.yaml` (BSD sed, placeholder digest); the selector matched 11 files:

```
39c39
<               image: docker.io/library/postgres:18.7-alpine@sha256:b6972e11...
---
>               image: docker.io/library/postgres:19.0-alpine@sha256:0000...
```

3.2 Commit only those 11 files (shared worktree: write the message file first, `git commit --only <the 11 paths> -F <msg>`, then
`git show --stat HEAD` and `git log -1 --format=%s`), push, and let the Flux webhook reconcile. No manual `flux reconcile`.

3.3 Wait until premise `no-dump-job-on-19-yet`'s command prints `11`.

## 4. Verification

CONTROL: metric db_dump_last_success_timestamp_seconds - newest good dump on disk per database; each gate requires a value newer than T0
CONTROL: metric db_dump_instance_last_run_ok - 1 per instance after its run
CONTROL: metric db_dump_size_bytes - per database, within 50-200 % of the 2.4 baseline
CONTROL: alertname DbDumpRunFailed - not firing
CONTROL: alertname DbDumpInstanceFailed - not firing

4.1 Negative control first. Record `T0=$(date +%s)` and run the 4.2 gate BEFORE creating any Job: it must print FAIL for all three
instances (their newest dump predates T0). A PASS here means the gate cannot fail; stop.

4.2 One manual run per server major (`docs/sops/backup.md` "Manual run"; one at a time):

```bash
kubectl create job -n media pg19v-immich --from=cronjob/db-dump-immich-postgres            # major 14
kubectl create job -n office pg19v-sure --from=cronjob/db-dump-sure-pg                     # major 16, pgvector
kubectl create job -n home-automation pg19v-teslamate --from=cronjob/db-dump-teslamate-postgres   # major 18
```

Gate, per instance (`I` = `immich-postgres`, `sure-pg`, `teslamate-postgres`), over the port-forward from 2.4:

```bash
curl -s http://localhost:19090/api/v1/query --data-urlencode "query=min(db_dump_last_success_timestamp_seconds{job=\"db-dumps\",dbinstance=\"$I\"})" | T0=$T0 python3 -c "
import sys,json,os
r=json.load(sys.stdin)['data']['result']
if not r: print('FAIL no series'); sys.exit(1)
v=float(r[0]['value'][1]); print('PASS' if v>=float(os.environ['T0'])-120 else 'FAIL newest dump predates T0', v)"
```

`min()` over the instance makes one stale database (or `_globals`) fail the instance. A failed dump prints `FAIL newest dump predates
T0`, because the script derives the metric from the newest GOOD file on disk; `db_dump_instance_last_run_ok` for the instance reads `0`
and the Job ends Failed (`kubectl logs -n <ns> job/pg19v-<x> -c dump` shows `RESULT FAIL:`).

4.3 The pod really ran the new image: `kubectl get pods -n media -l job-name=pg19v-immich -o jsonpath='{.items[0].status.initContainerStatuses[0].imageID}'`
contains the digest from 2.2. The old image prints `...b6972e11...` (or the then-current 18.x digest).

4.4 CONTENTS ASSERTION: a dump written by the 19 client restores into a scratch server of the major it was taken from, with row counts
equal to the live source - measured by `pg_restore` (19 client) into a scratch pod per the SOP's "Restore (always into a SCRATCH
instance first)" pattern (engine image of the SOURCE server, `emptyDir` data, the namespace's `db-dumps` PVC mounted `readOnly: true`),
then `count(*)` on the largest tables against the live database. Run it for teslamate (18) and sure-pg (16) at minimum. PASS: no
`pg_restore: error:` line other than ones attributable to a client-emitted `SET` the older server does not know, and identical counts.
FAIL prints `pg_restore: error:` on object creation or data load, or a count mismatch. **Not yet written in this draft:** the scratch
pod manifest and the exact restore command line; they must be added and dry-run before this plan can be vetted (see open questions).

4.5 Next morning: pre-check 2.4 again prints `14` instances all `1`, every Postgres database's timestamp is from the 21:15-21:54 run,
and `offsite-assure` (13:15) reports the dump canary fresh. Sizes compared to `/tmp/pg19-size-before.json`.

4.6 Clean up: `kubectl delete job -n media pg19v-immich`, `-n office pg19v-sure`, `-n home-automation pg19v-teslamate`, and the scratch pod.
Never the `db-dumps` PVCs or PVs.

## 5. Rollback

Trigger: any FAIL in 4.2-4.5.

1. `git revert <sha of 3.2>`; `git commit` already made by revert, verify subject, push. Flux restores the 18.x pins.
2. Confirm: premise `dump-jobs-on-18-alpine` prints `11`.
3. Re-run the three manual Jobs under new names (`pg19v-rb-*`) and the 4.2 gate with a fresh T0; expect PASS.
4. Dumps the 19 client already wrote stay on the share. They carry the same 1.16 archive header, so the 18.x `pg_restore --list`
   validation and an 18.x restore can read them; they age out through the normal 7-daily retention. The script never prunes on a
   failed run, so the pre-change good dumps are still there. Do not delete anything on the share by hand, and do not touch the PVCs.
5. If a 19-made dump of a database is the ONLY good copy and it will not restore into its older-major server, the fallback is the last
   18-made daily (up to 7 days back on the NAS, older in restic) or the instance's Longhorn backup.

## 6. Interference notes

- The dump Jobs read 11 live database servers. Any plan that restarts one of them in the same window makes 4.2 fail for a reason that
  is not this change; hence `conflicts_with` on the two postgres plans, the Longhorn upgrade and the node roll. Those plans do not list
  this one yet (reciprocity is owed in their files; not edited here).
- Every gate reads Prometheus, so the kube-prometheus-stack major is a conflict in both directions.
- PR #559 (18.7-alpine digest refresh) edits the same 11 lines. It is the right update to take while this plan is on hold; the 3.1
  sed tolerates whichever 18.x digest is current.
- Storage: the plan only writes files below `/dumps/<instance>/` through the existing claims. Class `cifs-db-dumps` is `Retain` with a
  non-root subdir; no PVC, PV or StorageClass is created, deleted or edited.
- The three MariaDB dump Jobs (`db-dump-mariadb`, `db-dump-nextcloud-mariadb`, `db-dump-paperless-db`) are not part of this group.
