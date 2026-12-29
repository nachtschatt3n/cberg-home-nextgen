---
plan_id: traccar-6.18.1
component: traccar
pr: 668
kind: image
current: "6.18.0"
target: "6.18.1"
update_type: patch
risk: low
est_duration_min: 40              # ~5 pre-checks, ~5 merge + Recreate roll, up to 20 ingest poll, 10 rollback budget
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/traccar
    - deployment/traccar          # replicas 1, strategy Recreate: a short full outage (web UI + tracker port 5055)
  shared: []                      # HTTPRoute, Services and traccar-postgres are not changed
depends_on: []
conflicts_with:
  - app-template-5.4.0            # same object and file: its B3 batch edits this helmrelease.yaml (chart pin) and re-versions this HR; one revert would sit on top of the other
exclusive: false
capability_change: false          # patch on the same line: bug fixes, no new route/permission/config key; schema directory unchanged
rollback_class: git-revert        # schema/ is byte-identical in both images, so nothing forward-only runs (section 1)
finding_refs: [F-c14308b7]        # version row "traccar 6.18.0 -> 6.18.1 (patch)"
security_ref: F-c2c33192
review: null
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-29"
premises:
  - id: pin-is-current-in-git
    why: The plan changes exactly one line. If main no longer pins 6.18.0 with this digest, the plan is stale.
    run: git show origin/main:kubernetes/apps/home-automation/traccar/app/helmrelease.yaml
    expect_contains: 'tag: "6.18.0@sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc"'
  - id: live-digest-is-current
    why: The rollback target is the digest that runs now.
    run: kubectl get pods -n home-automation -l app.kubernetes.io/instance=traccar -o jsonpath='{.items[*].status.containerStatuses[*].imageID}'
    expect_exact: docker.io/traccar/traccar@sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc
  - id: live-api-reports-current
    why: Verification V2 reads the version from this endpoint, so it must answer with the old version first.
    run: kubectl get --raw /api/v1/namespaces/home-automation/services/traccar-main:8082/proxy/api/server
    expect_contains: '"version":"6.18.0"'
  - id: app-and-db-ready
    why: Do not start on an unhealthy workload. One traccar and one traccar-postgres container must be ready.
    run: kubectl get deploy traccar traccar-postgres -n home-automation -o jsonpath='{.items[*].status.readyReplicas}'
    expect_exact: "1 1"
  - id: strategy-is-recreate
    why: V5 relies on the old pod being gone before the new one starts, so no old-pod write can satisfy it.
    run: kubectl get deploy traccar -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: last-db-dump-ok
    why: The nightly logical dump of the traccar database is the safety copy. Its last run must have succeeded (age is checked in section 2).
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=db_dump_last_run_ok%7Bdbinstance%3D%22traccar-postgres%22%2Cdatabase%3D%22traccar%22%7D'
    expect_matches: '"value":\[[0-9.]+,"1"\]'
---

# traccar 6.18.0 -> 6.18.1

## 1. Summary & why held

One-line image bump in `kubernetes/apps/home-automation/traccar/app/helmrelease.yaml` (Renovate PR #668).
The PostgreSQL deployment, chart version, config secret and routing do not change.

**Why it was held:** gate `breaking-unverified`, "release notes could not be read". The notes are not
unreachable, they are EMPTY: the GitHub release `v6.18.1` (2026-12-03) has no body. A retry will not help, so
this plan reads the code and the images instead (all measured 2026-12-29).

| Question | Evidence | Result |
|---|---|---|
| Database migration? | Git tree of `schema/` is the same object (`21171e30`) at both tags. All 32 `schema/` files in the two amd64 images have equal SHA-256 sums | None. Liquibase has nothing to run |
| Database code change? | `DatabaseStorage.addObjects` gains a branch only for `Microsoft SQL Server` | Not on our path (PostgreSQL) |
| Startup, paths, user? | Entrypoint, command, working directory, Alpine 3.24.4 base and JRE 25.0.5.1 are equal. `tracker-server.jar`, `jre/` and `conf/` are where our `command:` wrapper expects them | No manifest change needed |
| Protocol we use (OsmAnd, 5055)? | The compare `v6.18.0...v6.18.1` (14 commits, 21 files) changes the decoders gl200, jt808, t800x and teltonika only | Not touched |
| Position forwarding (MQTT, AMQP)? | Rewritten, but our `traccar.xml` has no `forward.*` key | Not used here |
| Libraries? | `build.gradle` moves to BOMs. The jar set is 373 in both; the only name changes are transitive netty modules 4.2.19 -> 4.2.21 (netty core was already 4.2.21) and tcnative 2.0.84 -> 2.0.85 | Aligned versions; low risk |
| Web UI? | `traccar-web`: dependency bumps plus one fix for saving the default language as a read-only user | No removed function |

No breaking change and no migration were found, so the hold is a missing-evidence hold, not a real one.
Risk is `low`. The remaining risk is an ordinary startup or ingest regression.

Security driver: `security_ref: F-c2c33192`. Assessment stays on the finding record. The change in that
finding is **not** a success criterion here (see section 4, close-out).

**Rollback and the database.** Because the schema is identical, 6.18.0 can read everything 6.18.1 writes.
Live state: 64 rows in `databasechangelog`, newest `changelog-6.18.0-timescale`, lock free. This does NOT hold for
a later target: if the plan is retargeted, compare `schema/` again before trusting `git-revert`.

## 2. Pre-checks (all must pass, else STOP)

Run everything from the repo root, in one shell session (variables are reused).

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py traccar-6.18.1 --require-premises` exits 0.
2. The PR still changes only this line, to the reviewed digest, and is green:
   ```bash
   gh pr view 668 --json state,mergeable --jq '.state+" "+.mergeable'      # OPEN MERGEABLE
   gh pr diff 668 | grep -E '^[+-] '
   ```
   Expect exactly one `-` line (`6.18.0@sha256:6fcefa27...`) and one `+` line:
   `tag: "6.18.1@sha256:8fb8b477131f9f46987c53e10cc67be98e9d9757acb11402421feaeb39be8b34"`.
   Any other version or digest: STOP, the plan was not reviewed for it.
3. The logical dump is younger than 26 h (the CronJob runs at 21:30 UTC):
   ```bash
   kubectl get cronjob -n home-automation db-dump-traccar-postgres -o jsonpath='{.status.lastSuccessfulTime}{"\n"}'; date -u
   ```
4. Database baseline. Keep the output for V3 and V4:
   ```bash
   tq() { kubectl exec -n home-automation deploy/traccar-postgres -- sh -c 'PGPASSWORD=$POSTGRES_PASSWORD psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -c "$1"' _ "$1"; }
   tq 'select (select count(*) from databasechangelog), (select count(*) from tc_devices), (select count(*) from tc_positions), (select max(id) from tc_positions)'
   ```
   On 2026-12-29: `64|21|~276000|~276100`. An empty result or an error: STOP, the gates cannot be measured.
5. Tracker-port baseline. An unknown device id must be refused; this stores nothing:
   ```bash
   curl -s -m 10 -o /dev/null -w '%{http_code}\n' -d 'id=plan-probe-unknown&lat=0&lon=0' http://192.168.55.31:5055/
   ```
   Expect `400` (upstream: `OsmAndProtocolDecoder` answers BAD_REQUEST when the device lookup finds nothing;
   automatic device registration is off by default and not enabled in our config). The planner did not send
   this request. If the baseline is not `400`, STOP: V4 would have no valid reference.

## 3. Steps

1. Merge the PR and record the commit and time:
   ```bash
   gh pr merge 668 --squash
   git fetch origin main
   SHA=$(gh pr view 668 --json mergeCommit --jq .mergeCommit.oid); echo "$SHA"
   git show --stat "$SHA"        # exactly one file, 1 insertion, 1 deletion
   ```
   Flux applies it through the webhook. Do not reconcile by hand. Do not edit other lines of the file.
2. Wait for the NEW image, not only for "rolled out" (that can report the old generation). Up to 10 min:
   ```bash
   NEW=sha256:8fb8b477131f9f46987c53e10cc67be98e9d9757acb11402421feaeb39be8b34
   OK=no
   for i in $(seq 1 60); do
     S=$(kubectl get pods -n home-automation -l app.kubernetes.io/instance=traccar -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID} {.status.containerStatuses[0].ready}{"\n"}{end}')
     if [ "$S" = "docker.io/traccar/traccar@$NEW true" ]; then OK=yes; break; fi
     sleep 10
   done
   echo "NEW-IMAGE-READY: $OK"
   ```
   `no` after 10 min: go to section 5. Expect about 1 to 2 minutes of downtime: the shell wrapper does not
   pass SIGTERM to Java, so the old pod can use its full 30 s grace period, and readiness starts after 30 s.

## 4. Verification

- **V1 image:** the loop above printed `NEW-IMAGE-READY: yes`, and `kubectl get helmrelease traccar -n home-automation`
  shows Ready `True`. The HelmRelease has upgrade remediation, so a failed upgrade can put 6.18.0 back by itself;
  the digest test catches that case.
- **V2 version in the running app:**
  ```bash
  kubectl get --raw /api/v1/namespaces/home-automation/services/traccar-main:8082/proxy/api/server | grep -o '"version":"[^"]*"'
  ```
  PASS: `"version":"6.18.1"`. A stale pod prints `6.18.0`; a broken app prints an error.
- **V3 no migration, data intact:** repeat the query from pre-check 4 and read the startup log:
  ```bash
  tq 'select (select count(*) from databasechangelog), (select count(*) from tc_devices), (select count(*) from tc_positions), (select max(id) from tc_positions)'
  tq 'select locked from databasechangeloglock'
  kubectl exec -n home-automation deploy/traccar -c main -- sh -c 'grep -hE "INFO: (Run|Version): " /opt/traccar/logs/tracker-server.log*'
  ```
  PASS: changelog rows and devices equal the baseline, positions and max id are not lower, lock is `f`, and the log
  has `Version: 6.18.1` and `Run: 0` (spaces before the 0). Read the file, not `kubectl logs`: the wrapper starts its
  `tail` 3 s after Java, so the first lines (the version line among them) are missing from `kubectl logs`. A changelog count above the baseline means a
  migration ran, so the central claim of this plan is wrong: do NOT revert; keep 6.18.1 and report.
- **V4 tracker port:** repeat the `curl` from pre-check 5. PASS: `400`. `000` means the port is not served, `200` or
  `5xx` means the decoder or database lookup behaves differently: FAIL. Then
  `kubectl logs -n home-automation deploy/traccar | grep -c 'Unknown device - plan-probe-unknown'` must be 1 or more.
- **V5 positions are stored by the new pod.** Poll for up to 20 min:
  ```bash
  START=$(kubectl get pods -n home-automation -l app.kubernetes.io/instance=traccar -o jsonpath='{.items[0].status.startTime}'); echo "$START"
  N=0
  for i in $(seq 1 40); do
    N=$(tq "select count(*) from tc_positions where servertime > timestamptz '$START' at time zone 'Europe/Berlin'")
    [ "${N:-0}" -gt 0 ] && break
    sleep 30
  done
  echo "NEW-POSITIONS: $N"
  kubectl logs -n home-automation deploy/traccar | grep -cE 'INFO: \[[^]]*\] id: '
  kubectl logs -n home-automation deploy/traccar | grep -E ' (WARN|ERROR|SEVERE): ' | tail
  ```
  Traccar writes `servertime` in **Berlin local time without a zone**. Comparing it with a UTC time would count
  up to an hour of old rows as new, so keep the `at time zone` part.

  | New positions | Decoded `id:` lines in the log | Verdict |
  |---|---|---|
  | 1 or more | any | PASS |
  | 0 | 1 or more | Look at the log. Duplicate fixes are dropped on purpose (`filter.duplicate`). With a storage or SQL error: FAIL, section 5. Without one: PENDING |
  | 0 | 0 | PENDING if V1 to V4 pass: the sender had nothing new |

  PENDING is not a failure and not a pass. New fixes arrive irregularly: over 21 days the median gap was 8 min,
  90% were under 31 min, 99% under about 2 h, the longest 6 h. Do not roll back for PENDING. Record it, and repeat
  the V5 query later the same day; still 0 after 7 h with the sync daemon healthy is a FAIL.
- **V6 sender healthy:** `FindMyTraccarSyncDown`, `FindMyTraccarSyncFailing` and `FindMyTraccarSyncStale` are not
  firing 10 min after the roll, and the last sync is newer than `$START`:
  ```bash
  kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=ALERTS%7Balertname%3D~%22FindMyTraccarSync.*%22%2Calertstate%3D%22firing%22%7D'
  kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=findmy_sync_last_success_timestamp_seconds'
  ```
  This proves only the sender. It can be green while nothing is stored, so it never replaces V5.

CONTENTS ASSERTION: positions received after the new pod started are stored in `tc_positions` - measured by the V5 query, compared to 0 rows at pod start; existing rows are kept - measured by V3, compared to the pre-check 4 baseline.
CONTROL: metric findmy_sync_last_success_timestamp_seconds - V6 reads that it is newer than the pod start
CONTROL: metric db_dump_last_run_ok - premise `last-db-dump-ok` reads 1 for traccar-postgres
CONTROL: alertname FindMyTraccarSyncDown - V6 asserts it is not firing
CONTROL: alertname FindMyTraccarSyncFailing - V6 asserts it is not firing
CONTROL: alertname FindMyTraccarSyncStale - V6 asserts it is not firing

**Close-out:** the version finding F-c14308b7 closes by itself on the next version check. Do not close F-c2c33192 by
hand: the next security scan re-evaluates it against the new image, and its result does not decide this plan.

## 5. Rollback

Use for: no new image after 10 min, or a FAIL in V1, V2, V4 or V5. (V3 with extra changelog rows: do not revert.)

1. ```bash
   git pull --ff-only origin main
   git revert --no-edit "$SHA"
   git show --stat HEAD          # only kubernetes/apps/home-automation/traccar/app/helmrelease.yaml
   git push origin main
   ```
   If the pull is refused because of other local work, stop and resolve that first; never reset the shared worktree.
2. Run the loop from step 3.2 with `NEW=sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc`.
3. Confirm: V2 prints `"version":"6.18.0"`, the V3 counts are not below the baseline, V4 gives `400`.

No database restore belongs to this rollback, and a restore would lose the positions received since the dump.
Only if V3 shows LOST rows (devices or positions below the baseline): stop the window work on traccar and hand
over to the operator with the 21:30 UTC dump (`db-dumps/traccar-postgres`, procedure in `docs/sops/backup.md`).

## 6. Interference notes

- Only traccar restarts. Location lookups and the web UI are away for 1 to 2 minutes. Fixes sent in that time can
  be lost.
- `traccar-postgres` must not roll while V3 to V5 run. The postgres HelmRelease chart bump (PR #712) is therefore
  not part of this plan and should not run at the same time.
- `app-template-5.4.0` edits the same file, hence `conflicts_with`. Either order works in separate windows.
- `kubectl logs` goes silent after the first midnight (Berlin) of a pod's life: traccar rotates its log file and the
  wrapper's `tail -f` stays on the old one. For a pod older than that, read `/opt/traccar/logs/tracker-server.log`
  with `kubectl exec`. The log contains locations and device ids: never paste its lines into a commit or report.
