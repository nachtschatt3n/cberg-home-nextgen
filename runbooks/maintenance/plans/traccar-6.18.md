---
plan_id: traccar-6.18
component: traccar
pr: 644                               # Renovate "update traccar/traccar ( 6.17.0 -> 6.18.0 )", OPEN. It rewrites the tag to a
                                      # BARE 6.18.0 (drops the @sha256 pin the house keeps); this plan lands the digest-pinned
                                      # form by direct edit instead (Step 3.3) and expects Renovate to close/rebase #644 once
                                      # main carries 6.18.0 (confirm in 4.7).
kind: image
current: "6.17.0@sha256:b32d9346adf46df7c33c58577e17ad60f6feadd1f3cd87c876041f6c79317ef1"
                                      # live-verified 2026-12-01: deploy image traccar/traccar:6.17.0@sha256:b32d9346...,
                                      # pod imageID docker.io/traccar/traccar@sha256:b32d9346..., /api/server version 6.17.0
target: "6.18.0@sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc (fixed 3-component pin; the held target was the 2-component series pointer 6.18)"
                                      # Leading 6.18.0 = what gets pinned. Trailing "6.18" keeps target_covers() matching the
                                      # held `new: 6.18` (token {"6.18.0"} alone does not intersect {"6.18"}).
                                      # Digest = the multi-arch OCI image index (amd64 + arm64). Docker Hub on 2026-12-01
                                      # serves the IDENTICAL index digest for 6.18.0, 6.18, 6 and latest.
update_type: minor
risk: medium                          # NOT a pure image swap: 6.18.0 ships a FORWARD-ONLY Liquibase changelog (changelog-6.18.0:
                                      # data update on tc_users, two dropIndex, two createTable). Measured blast radius on live
                                      # data is tiny (section 1) but the migration is applied to the only copy of 270k+ positions.
est_duration_min: 60                  # active ~20 min: premises + 2.x ~5, 3.1 baselines + 3.2 pg_dump of a 92 MB DB ~4,
                                      # 3.3 push + reconcile + Recreate roll with a Liquibase run ~6, 4.1/4.2/4.4/4.5 ~5;
                                      # PLUS 4.3 capped at 40 min in-window (leave awaiting-soak on INCONCLUSIVE, do not extend).
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/traccar             # image tag edit (the only git change)
    - deployment/traccar              # strategy Recreate -> ~1-3 min full outage of UI/API + osmand listener
    - service/traccar-osmand          # NOT edited; LB 192.168.55.31:5055 has no endpoint during the roll
    - service/traccar-main            # NOT edited; backend of httproute/traccar
    - httproute/traccar               # NOT edited; public hostname 503s for the outage only
    - deployment/traccar-postgres     # NOT edited; Liquibase WRITES to it (tc_users, tc_devices indexes, two new tables, databasechangelog)
    - pvc/traccar-postgres-data       # schema + one data UPDATE applied by the app; pg_dump (read) taken first
  shared: []                          # envoy-external is not reconfigured (route unchanged); LB-IPAM IP unchanged; the DB is dedicated
                                      # (traccar-postgres, not a shared engine). External consumer: findmy-traccar-sync on the Mac
                                      # mini (retries failed uploads, lossless - see 4.3).
depends_on: []
conflicts_with:
  - flux-oci-chart-sources            # repoints the bjw-s chart source helmrelease/traccar renders from; a same-night move makes a failed upgrade ambiguous
  - flux-reconciler-impersonation     # blocked, exclusive; changes how Flux applies in home-automation
  - helm-drift-detection              # adds a spec field to every HelmRelease incl. helmrelease/traccar - two writers, one object
  - kube-prometheus-stack-93.3.0      # 4.5 reads findmy_sync_* through Prometheus - the window's instrument is shared infra
  - coredns-1.50.5                    # rolls CoreDNS; traccar resolves traccar-postgres by DNS at JDBC connect on start
  - postgres-fleet-18.7-bookworm      # PR #504 (the 18.7 pin) carries a traccar-postgres hunk; both write one DB engine's pod
  - postgres-fleet-18.7-alpine        # restarts traccar-postgres's sibling dump CronJob family; same-night DB restarts make a failed Liquibase run unattributable
  - postgres-fleet-19.0               # touches cronjob/home-automation/db-dump-traccar-postgres and the traccar-postgres dump client
  - postgres-digest-refresh-2026-11   # floating-tag servers incl. traccar-postgres are re-rolled by it; a postgres restart mid-migration is the worst case
exclusive: false
security_ref: F-aa844d04              # image-CVE driver on 6.17.0 (finding says a newer upstream tag exists). Detail is on the finding
                                      # record only. Do NOT close it on this plan's execution; let the next security sweep
                                      # re-evaluate against the running 6.18.0.
capability_change: true               # DECLARED true on facts, not caution: 6.18.0 adds new authenticated API surface that this
                                      # install exposes on envoy-external (tc_points/tc_user_point + PointResource, file-management
                                      # APIs, device-icon upload endpoint), flips the position-insert batching default 0 -> 100 ms,
                                      # and normalises logins/emails to lower case. We use none of them (2 users, 0 mixed-case).
                                      # Human-gated is the right class for a forward-only schema migration on a public-facing app.
rollback_class: backup-restore        # the Liquibase changeset is forward-only; the honest rollback is the 3.2 pg_dump (see 5.2).
                                      # git revert alone restores the binary, NOT the schema (5.1).
backup_gate: "3.2: pg_dump -Fc of database traccar taken inside deploy/traccar-postgres AFTER the pre-checks and BEFORE the tag edit is pushed. PASS = pg_restore -l lists it AND it contains 'TABLE DATA public tc_positions' AND 'TABLE DATA public databasechangelog' AND the in-pod and Mac-side sha256 match AND size > 5 MB (a -Fc dump of the 92 MB database; a ~0 file is a FAIL). Secondary layer (premise-checked, not a gate): Longhorn Backup CR for pvc-1cb9f072-fe84-469e-8a70-2abddd844e02 Completed within 26 h and the NAS db-dump cronjob succeeded within 26 h."
restore_proof: "2.7: BEFORE the tag edit, the 3.2 dump is restored into a SCRATCH database traccar_restoretest on the same traccar-postgres instance (never into traccar); count(*) of tc_positions, tc_devices, tc_users and databasechangelog in the scratch DB must equal the live baseline counts taken in 3.1 (databasechangelog 62, tc_devices 21, tc_users 2, tc_positions within the rows written since the dump). Any mismatch or pg_restore error = STOP and do not push. The scratch DB is dropped by exact name afterwards."
finding_refs: [F-c9119797]            # "traccar: image traccar/traccar 6.17.0@sha256 ..." (version, monitor) - re-queried 2026-12-01
                                      # with policy-cli finding list --grep traccar. F-aa844d04 is cited via security_ref
                                      # (a citation), not claimed here; F-36eb4b81 (FindMy feeder, plan section) is unrelated and stays open.
review: ready-for-go@2026-12-01   # plan-reviewer 2026-12-01 (independent reviewer, premises re-run live)
status: superseded                    # 2026-12-04: 6.18.0 LANDED via Renovate #644 (bce140a65, 2026-12-01) before a window ran this plan; live runs
                                      # traccar/traccar:6.18.0@sha256:6fcefa27... (verified 2026-12-04). The Liquibase 6.18.0 changelog already ran. The next step
                                      # is the patch 6.18.1 (published 2026-12-03): no schema step expected for a patch; it is G5-cooldown HELD (24 h) and will be
                                      # taken by window Step 0 / coverage.py once eligible, so it needs no plan of its own. Verify the post-bump state with the
                                      # section 4 checks only if a regression shows.
window: null
premises:
  - id: live-image-still-6.17.0
    why: >-
      current and every rollback assume 6.17.0@sha256:b32d9346 is what serves. If a Step 0
      direct-bump, a Renovate merge of PR 644 or a hand edit already moved it, the baseline is wrong.
    run: kubectl get deploy traccar -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: traccar/traccar:6.17.0@sha256:b32d9346adf46df7c33c58577e17ad60f6feadd1f3cd87c876041f6c79317ef1
  - id: manifest-pin-still-6.17.0
    why: "The 3.3 sed anchors on the exact current tag string; a changed pin makes it a silent no-op."
    run: 'grep -c "6.17.0@sha256:b32d9346adf46df7c33c58577e17ad60f6feadd1f3cd87c876041f6c79317ef1" /Users/mu/code/cberg-home-nextgen/kubernetes/apps/home-automation/traccar/app/helmrelease.yaml'
    expect_exact: "1"
  - id: traccar-strategy-recreate
    why: >-
      Recreate guarantees one Liquibase runner at a time against the DB and bounds the outage.
      A RollingUpdate would run old and new servers against a half-migrated schema.
    run: kubectl get deploy traccar -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: traccar-hr-ready
    why: "Do not stack an upgrade on a HelmRelease that is already failing."
    run: kubectl get helmrelease traccar -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: osmand-lb-ip
    why: "findmy-traccar-sync posts to the hard-coded http://192.168.55.31:5055; section 4 probes that IP."
    run: kubectl get svc traccar-osmand -n home-automation -o jsonpath='{.status.loadBalancer.ingress[0].ip}'
    expect_exact: 192.168.55.31
  - id: postgres-ready
    why: "Liquibase writes to traccar-postgres on start and the 3.2 dump needs it."
    run: kubectl get deploy traccar-postgres -n home-automation -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-01"
needs_replan: "premise-fail: live-image-still-6.17.0: got 'traccar/traccar:6.18.0@sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389eb; manifest-pin-still-6.17.0: got '0', want exactly '1'"
needs_replan_since: "2026-12-01"
---

# traccar 6.17.0 to 6.18.0 (pinned by digest)

## 1. Summary & why held

Bump the Traccar server image in
`kubernetes/apps/home-automation/traccar/app/helmrelease.yaml` from
`traccar/traccar:6.17.0@sha256:b32d9346adf46df7c33c58577e17ad60f6feadd1f3cd87c876041f6c79317ef1`
to
`traccar/traccar:6.18.0@sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc`.
app-template stays at 5.3.0; `traccar-postgres` (postgres 18.6) is not touched.

**Why it was held.** Two stacked reasons. (1) coverage.py's arity detector refuses a target with fewer version
components than the fixed 3-component pin (`6.18` vs `6.17.0@sha256`), because a series pointer can move with no
commit; this plan pins the concrete release. (2) Unlike the previous Traccar bumps (6.16.0, 6.17.0 patch-class),
**6.18.0 carries a real, forward-only schema migration**, so the swap is not provably reversible by `git revert`.

**Tag/digest evidence (registry, 2026-12-01):**

| tag | index digest | pushed |
|---|---|---|
| `6.18.0` | `sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc` | 2026-11-29T16:02Z |
| `6.18`, `6`, `latest` | identical to `6.18.0` | same |
| `6.17.0` | `sha256:b32d9346...` (= live pod imageID) | 2026-11-01 |

The digest is an OCI **image index** (`application/vnd.oci.image.index.v1+json`: amd64, arm64 plus two attestation
entries), not a per-platform manifest. GitHub release `v6.18.0` is non-prerelease, non-draft, published
2026-11-29T16:01:32Z; its body is empty, so the evidence is the tag comparison `v6.17.0...v6.18.0` (131 commits).

**Upstream evidence: the schema changeset** (`schema/changelog-6.18.0.xml`, included last in
`changelog-master.xml` at `v6.18.0`):

- `update tc_users set email=LOWER(email), login=LOWER(login)`. Live: 2 users, **0** with a mixed-case login or
  email, **0** lower-case collisions (unique constraint `tc_users_email_key` would otherwise abort the migration).
- `dropIndex idx_devices_uniqueid` and `dropIndex idx_users_email`. Both are plain duplicates of the unique
  indexes that stay (`tc_devices_uniqueid_key`, `tc_users_email_key`; live pg_indexes confirms all four exist).
- `createTable tc_points` and `tc_user_point` (+ two FKs, cascade). Neither exists today (live count 0). Empty
  tables; nothing in 6.17.0 reads them.
- A second changeset `changelog-6.18.0-timescale` runs only if the `timescaledb` extension exists
  (`preConditions onFail=MARK_RAN`). Live: extension count 0, so it is recorded as MARK_RAN and does nothing.
  Expected `databasechangelog` therefore goes 62 to **64** (both rows are written).

**Other behaviour changes checked against this install** (131 commits; decoder fixes for protocols we do not use
are omitted):

- *Normalize user logins to lowercase / Restrict login field changes to administrators*: 0 mixed-case users; the
  admin email in `traccar-secret` is already lower case (measured), so `/api/session` login is unaffected.
- *Add file management APIs*, *device icon upload*, `PointResource`, *Add ability to remove links*: new
  authenticated endpoints on the publicly routed host. Registration is disabled (`server.registration=false` in the
  mounted traccar.xml) and we use none of them. This is why `capability_change` is declared true.
- `database.positionBatchInterval` default 0 to **100 ms** (position inserts are now batched). The mounted
  traccar.xml does not set it, so the new default applies: a position may appear in the DB up to ~100 ms later.
  Immaterial for a 5-minute feeder; section 4.3 polls over minutes.
- `database.throttleUnknown` key removed: not set in our traccar.xml (measured), no effect.
- *Set utf8mb4 defaults for new MySQL/MariaDB databases*: MySQL only; we are PostgreSQL.
- *Validate sessions for WebSocket connections*, *Prevent partial origin matches in CORS*, *Cache successful
  password verifications*: stricter/cheaper auth paths; the browser UI is the only WebSocket client.
- `docker/Dockerfile.*` changed upstream, but our container overrides the entrypoint with a wrapper that runs
  `./jre/bin/java -jar tracker-server.jar conf/traccar.xml`; section 4.1 proves the new image still starts that way.

**Security driver.**

> **Security driver: detail withheld from this public repo.**
> Tracked as **F-aa844d04** (`security` / severity `warning`).
> Full detail lives on the finding record and is deliberately not reproduced here.
>
> - Dashboard: `https://sweep.<DOMAIN>/findings/F-aa844d04`
> - CLI: `runbooks/policy-cli.py finding show F-aa844d04`
>
> See `docs/sops/vulnerability-disclosure.md` before adding any vulnerability detail to a committed file.

This bump is the remediation the finding names (bump to the newer upstream tag). Do not close the finding on
execution; the next security sweep re-evaluates it against the running 6.18.0.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Source the sweep DSN only for the `policy-cli` lines, in its own call.

```bash
cd /Users/mu/code/cberg-home-nextgen
NS=home-automation

# 2.1 Premises (read-only gate). Expect PASS with no REFUSED line.
.venv/bin/python3 runbooks/plan-premises.py traccar-6.18 --require-premises

# 2.2 Target still exists and is still the reviewed bytes. Prints DIGEST_OK, or ABORT if upstream re-tagged.
curl -s "https://hub.docker.com/v2/repositories/traccar/traccar/tags/6.18.0" \
  | python3 -c "import sys,json;d=json.load(sys.stdin)['digest'];print(d);sys.exit(0 if d=='sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc' else 1)" \
  && echo DIGEST_OK || echo "ABORT: 6.18.0 digest moved - re-review before pinning"
# Also confirm no 6.18.1 retarget exists (if it does, the plan target is stale; refresh instead of running):
gh release list -R traccar/traccar --limit 3

# 2.3 Flux + pods healthy, nothing mid-reconcile
flux get helmreleases -n $NS | grep -E '^NAME|traccar'            # both READY True
kubectl get pods -n $NS -l 'app.kubernetes.io/instance in (traccar,traccar-postgres)'

# 2.4 The migration's preconditions on live data. Expect: users 2, upper_login 0, upper_email 0, dup_lower_email 0, dup_lower_login 0.
#     A non-zero dup_* is a STOP: the LOWER() UPDATE would violate tc_users_email_key and abort mid-changeset.
#     A non-zero upper_* is NOT a stop (the UPDATE just rewrites it) but it is a login-behaviour change: tell the operator.
kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At \
  -c "select 'users', count(*) from tc_users;" \
  -c "select 'upper_login', count(*) from tc_users where login <> lower(login);" \
  -c "select 'upper_email', count(*) from tc_users where email <> lower(email);" \
  -c "select 'dup_lower_email', count(*) from (select lower(email) from tc_users group by 1 having count(*)>1) x;" \
  -c "select 'dup_lower_login', count(*) from (select lower(login) from tc_users where login is not null group by 1 having count(*)>1) x;"
# Baseline for the 4.2 arithmetic (premise runner refuses kubectl exec, so it is checked here). MUST print 62; any other
# value means a changeset is already out of band: STOP and re-derive the expected 64 in 4.2 and the rollback class.
kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At -c "select count(*) from databasechangelog;"
# Negative control (must print 1: proves the comparison CAN detect a mixed-case value):
kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At -c "select count(*) from (values ('Ab')) v(u) where u <> lower(u);"

# 2.5 Migration targets are as upstream assumes: the two indexes to drop exist, the two unique indexes that stay exist,
#     the two new tables do not. Expect 4 index rows and new_tables 0.
kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At \
  -c "select indexname from pg_indexes where indexname in ('idx_devices_uniqueid','idx_users_email','tc_devices_uniqueid_key','tc_users_email_key') order by 1;" \
  -c "select 'new_tables', count(*) from information_schema.tables where table_name in ('tc_points','tc_user_point');" \
  -c "select 'timescale', count(*) from pg_extension where extname='timescaledb';"
# expect timescale 0 (so the second changeset is MARK_RAN). If 1, the changeset really runs enable_chunk_skipping: STOP and re-review.

# 2.6 Backups are from last night (daily-backup-all-volumes at 23:00 UTC; nightly db dump at 21:30 UTC)
kubectl get volume pvc-1cb9f072-fe84-469e-8a70-2abddd844e02 -n storage -o jsonpath='{.status.robustness} lastBackupAt={.status.lastBackupAt}{"\n"}'
kubectl get backups.longhorn.io -n storage -l backup-volume=pvc-1cb9f072-fe84-469e-8a70-2abddd844e02 --sort-by=.status.backupCreatedAt | tail -1
kubectl get cronjob db-dump-traccar-postgres -n $NS -o jsonpath='{.status.lastSuccessfulTime}{"\n"}'
# expect robustness=healthy, the newest Backup CR state Completed and < 26 h old, lastSuccessfulTime < 26 h old.
# (lastBackupAt can lag one cycle: docs/sops/backup.md "lastBackupAt Can Lag"; the Backup CR is authoritative.)

# 2.7 RESTORE PROOF (restore_proof frontmatter): do this AFTER 3.2 produced a verified dump and BEFORE 3.3.
#     See 3.2b. It is listed here so a reader of the pre-checks knows the plan cannot proceed without it.

# 2.8 Feeder alive (section 4.3 depends on it): sync daemon has a PID and uploaded today.
launchctl list | grep com.mathiasuhl.findmy-traccar-sync            # PID column is a number, not "-"
grep -c "^\[$(date +%Y-%m-%d).*Found [0-9]* location" /Users/mu/code/findmy-traccar-sync/logs/stdout.log   # > 0

# 2.9 Ordering with other plans: confirm none of the conflicts_with plans is scheduled the same night
.venv/bin/python3 runbooks/maintenance-plan.py --open | grep -E 'traccar|flux-oci|coredns|kube-prometheus|postgres'
```

## 3. Steps

### 3.1 Baselines (read-only)

```bash
NS=home-automation
kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At \
  -c "select 'changelog', count(*) from databasechangelog;" \
  -c "select 'max_pos_id', max(id) from tc_positions;" \
  -c "select 'positions', count(*) from tc_positions;" \
  -c "select 'devices', count(*) from tc_devices;" \
  -c "select 'users', count(*) from tc_users;" \
  | tee /tmp/traccar-pre-6.18.txt
# 2026-12-01 values for orientation: changelog 62, max_pos_id ~273600, devices 21, users 2
ROLL_START=$(date +%Y-%m-%dT%H:%M:%S)      # local time, matches the sync log's timestamp prefix
echo "$ROLL_START" > /tmp/traccar-roll-start.txt
```

### 3.2 Logical dump (the rollback floor; taken regardless of how small the migration looks)

Dump inside the pod, verify it there (client = server by construction), copy out with `kubectl cp` (never
`exec ... cat >`, which truncated a dump on 2026-09-07), checksum both ends.

```bash
NS=home-automation
POD=$(kubectl get pod -n $NS -l app.kubernetes.io/instance=traccar-postgres -o jsonpath='{.items[0].metadata.name}')
mkdir -p ~/backups/traccar && chmod 0700 ~/backups/traccar
DUMP=~/backups/traccar/traccar-pre-6.18.0-$(date +%Y%m%d%H%M).dump

# Wrapped in a function so a STOP is `return 1`, never a bare `exit` (which would close the operator's shell/iTerm tab).
# Paste the whole block, then call it; a non-zero return means STOP, do not run 3.3.
dump32() {
  kubectl exec "$POD" -n $NS -- sh -c 'pg_dump -U traccar -d traccar --no-owner --no-privileges -Fc -f /tmp/traccar-pre-6.18.dump' || { echo "STOP: pg_dump failed"; return 1; }
  # Gate 1: the archive lists (a truncated/corrupt -Fc archive fails here)
  kubectl exec "$POD" -n $NS -- sh -c 'pg_restore -l /tmp/traccar-pre-6.18.dump > /tmp/toc.txt' \
    || { echo "STOP: dump will not list - NOT a rollback. Do not run 3.3."; return 1; }
  # Gate 2: it contains the tables we care about (expect 1 and 1)
  kubectl exec "$POD" -n $NS -- sh -c "grep -c 'TABLE DATA public tc_positions' /tmp/toc.txt; grep -c 'TABLE DATA public databasechangelog ' /tmp/toc.txt"
  # Copy out + checksum both ends (MUST match)
  kubectl cp "$NS/$POD:/tmp/traccar-pre-6.18.dump" "$DUMP" || { echo "STOP: kubectl cp failed"; return 1; }
  kubectl exec "$POD" -n $NS -- sha256sum /tmp/traccar-pre-6.18.dump; shasum -a 256 "$DUMP"
  chmod 0600 "$DUMP"; ls -lh "$DUMP"
  # Gate 3: size sanity (a -Fc dump of the 92 MB DB is well above 5 MB; ~0 is a failed dump)
  test "$(stat -f%z "$DUMP")" -gt 5000000 && echo SIZE_OK || { echo "STOP: dump too small"; return 1; }
  echo "$DUMP" > /tmp/traccar-dump-path.txt
}
dump32 && echo DUMP_OK || echo "DUMP_FAILED: do not run 3.2b or 3.3"
```

### 3.2b Restore proof into a scratch database (restore_proof; BEFORE the tag edit)

Proves the dump restores, into a NEW database so live `traccar` is never touched.

```bash
NS=home-automation
POD=$(kubectl get pod -n $NS -l app.kubernetes.io/instance=traccar-postgres -o jsonpath='{.items[0].metadata.name}')
PSQL_ADMIN() { kubectl exec "$POD" -n $NS -- psql -U traccar -d postgres -At -c "$1"; }
# Function guard: every exit path (PASS or STOP) drops the scratch DB by exact name; STOP is `return 1`, never `exit`.
# Live-verified 2026-12-01: role traccar has rolcreatedb=t, and traccar_restoretest does not exist yet.
restore32b() {
  PSQL_ADMIN "create database traccar_restoretest;" || { echo "STOP: cannot create scratch DB (CREATEDB missing? ask the operator; never restore into live traccar)"; return 1; }
  kubectl exec "$POD" -n $NS -- pg_restore -U traccar -d traccar_restoretest --no-owner --no-privileges /tmp/traccar-pre-6.18.dump \
    || { echo "STOP: pg_restore into scratch failed"; PSQL_ADMIN "drop database if exists traccar_restoretest;"; return 1; }
  local T L S RC=0
  for T in databasechangelog tc_devices tc_users tc_positions; do
    L=$(kubectl exec "$POD" -n $NS -- psql -U traccar -d traccar -At -c "select count(*) from $T")
    S=$(kubectl exec "$POD" -n $NS -- psql -U traccar -d traccar_restoretest -At -c "select count(*) from $T")
    echo "$T live=$L scratch=$S"
    case $T in
      tc_positions) { [ -n "$S" ] && [ "$S" -gt 0 ] && [ "$S" -le "$L" ]; } || RC=1 ;;
      *) [ "$S" = "$L" ] || RC=1 ;;
    esac
  done
  # PASS: databasechangelog, tc_devices, tc_users equal live exactly; tc_positions scratch <= live and live - scratch is only
  # the handful of rows ingested since the dump (a few minutes' worth). An empty scratch table = STOP.
  PSQL_ADMIN "drop database if exists traccar_restoretest;"
  [ $RC -eq 0 ] || { echo "STOP: restore proof mismatch; scratch DB dropped; do not push"; return 1; }
}
restore32b && echo RESTORE_PROOF_PASS || echo "RESTORE_PROOF_FAIL: do not run 3.3"
```

### 3.3 Mark the update, bump the pin (GitOps)

```bash
cd /Users/mu/code/cberg-home-nextgen
runbooks/update-marker.sh add traccar home-automation 3 "traccar 6.17.0->6.18.0"

F=kubernetes/apps/home-automation/traccar/app/helmrelease.yaml
sed -i '' 's|tag: "6.17.0@sha256:b32d9346adf46df7c33c58577e17ad60f6feadd1f3cd87c876041f6c79317ef1"|tag: "6.18.0@sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc"|' "$F"
git diff -- "$F"
```

Dry-tested 2026-12-01 on a scratch copy (macOS BSD sed, literal match, no `\s`); the diff is exactly one line:

```
36c36
<               tag: "6.17.0@sha256:b32d9346adf46df7c33c58577e17ad60f6feadd1f3cd87c876041f6c79317ef1"
---
>               tag: "6.18.0@sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc"
```

No Alertmanager silence is needed: the Recreate outage is 1-3 min, shorter than the `for:` of the pod/deployment alerts and
of `FindMyTraccarSyncFailing` (>3 errors/h sustained 10 min). The update-marker covers anything that slips through.

```bash
printf '%s\n' "feat(traccar): pin image 6.17.0 -> 6.18.0@sha256 (schema migration changelog-6.18.0)" "" \
  "Plan: runbooks/maintenance/plans/traccar-6.18.md. Forward-only Liquibase changeset; pg_dump taken first." \
  "finding: F-c9119797  security_ref: F-aa844d04" > /tmp/traccar-msg.txt
# append the session attribution lines to /tmp/traccar-msg.txt here
git commit --only "$F" -F /tmp/traccar-msg.txt
git log -1 --format=%s      # MUST be the subject above (shared-worktree message-swap guard)
git show --stat HEAD        # MUST list only helmrelease.yaml
git push
```

Flux picks it up via the webhook (Kustomization `traccar`, then HelmRelease `traccar`). No manual `flux reconcile`
unless 4.1 shows the HR still on the old spec after 10 minutes. The new pod runs Liquibase on start; the liveness probe
allows 60 s initial delay plus 5 x 30 s, ample for a migration that touches 2 user rows, two indexes and two empty tables.

## 4. Verification

### 4.1 Floor: rolled, running the pinned bytes, reporting the new version

```bash
NS=home-automation
kubectl get helmrelease traccar -n $NS -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.conditions[?(@.type=="Ready")].message}{"\n"}'
# imageID, NOT tag and NOT rollout status (rollout status green-lights the old generation):
kubectl get pod -n $NS -l app.kubernetes.io/instance=traccar -o jsonpath='{range .items[*]}{.metadata.name} {.status.containerStatuses[0].imageID} restarts={.status.containerStatuses[0].restartCount}{"\n"}{end}'
# PASS: exactly one pod, imageID ends in @sha256:6fcefa27e42e9a1ecc1834776e82bfdb88e42a9ee71ab5dc29389ebfa6ea7ffc, restarts=0
# FAIL shapes: two lines (old pod still there) or ...@sha256:b32d9346... (still 6.17.0).

kubectl port-forward -n $NS svc/traccar-main 18082:8082 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:18082/api/server | python3 -c "import sys,json;v=json.load(sys.stdin).get('version');print(v);sys.exit(0 if v=='6.18.0' else 1)" && echo VERSION_OK || echo VERSION_FAIL
# Measured 2026-12-01 on the running 6.17.0 pod: prints 6.17.0 then VERSION_FAIL, so this gate can fail.

# Absence gate, read from the new pod's file log (the wrapper tails logs/tracker-server.log on an emptyDir, so
# `kubectl logs` of the new pod holds exactly this pod's startup):
kubectl logs deploy/traccar -n $NS | grep -i -E 'invalid device identifier|liquibase.*(error|fail)|exception' | head -20
# PASS: no output. This is only meaningful if the reader can see the log at all, so run the presence control FIRST:
kubectl logs deploy/traccar -n $NS | grep -c -i 'Reading from public.databasechangelog'
# PASS == a number >= 1 (measured 2026-12-01 on the 6.17.0 pod: 1 or more). 0 = the log wrapper/tail is blind or this is
# the wrong pod: the absence gate above proves nothing; fall back to 4.2, which reads the DB directly.
# NOTE: unlike 6.17.0's steady-state no-op ("Database is up to date, no changesets to execute"), THIS roll is expected to
# execute changesets, so that no-op line is NOT expected here and its absence is not a failure.

# Run these two lines only once the PASS conditions above hold (new pod, 6.18.0 digest). They mark the start of the
# NEW pod's ingestion window for 4.3 (rows / uploads handled by the old 6.17.0 pod before this instant must not count).
READY_AT=$(date +%Y-%m-%dT%H:%M:%S); echo "$READY_AT" > /tmp/traccar-ready-at.txt
kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At -c "select max(id) from tc_positions;" > /tmp/traccar-ready-maxid.txt
cat /tmp/traccar-ready-maxid.txt    # MUST be a number; empty = STOP, 4.3 cannot be gated
```

### 4.2 Contents: the migration applied exactly what upstream's changelog says

**CONTENTS ASSERTION:** the schema is exactly what changelog-6.18.0 defines and the data survived: measured by direct
reads of `databasechangelog`, `pg_indexes`, `information_schema.tables` and the `tc_*` row counts, compared to the 3.1
baselines. A pod that is `Ready` while Liquibase failed half-way, or applied nothing, fails here.

```bash
NS=home-automation; Q="kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At"
$Q -c "select 'changelog', count(*) from databasechangelog;"                                     # PASS 64 (62 + 2). 62 = migration did not run; any other = STOP, section 5.2
$Q -c "select id||' '||exectype from databasechangelog where id like 'changelog-6.18.0%' order by id;"
# PASS exactly two rows: 'changelog-6.18.0 EXECUTED' and 'changelog-6.18.0-timescale MARK_RAN'
$Q -c "select count(*) from pg_indexes where indexname in ('idx_devices_uniqueid','idx_users_email');"   # PASS 0 (dropped). Was 2 before.
$Q -c "select count(*) from pg_indexes where indexname in ('tc_devices_uniqueid_key','tc_users_email_key');"  # PASS 2 (the unique indexes must SURVIVE the cleanup)
$Q -c "select count(*) from information_schema.tables where table_name in ('tc_points','tc_user_point');"     # PASS 2 (was 0)
# No data loss: users and devices unchanged, positions only grew.
$Q -c "select 'users', count(*) from tc_users;" -c "select 'devices', count(*) from tc_devices;" -c "select 'positions', count(*) from tc_positions;"
grep -E 'users|devices|positions' /tmp/traccar-pre-6.18.txt
# PASS: users == baseline (2), devices == baseline (21), positions >= baseline.
```

CONTROL: the changelog row count has a built-in negative control: it reads 62 on every build before this change
(measured 2026-12-01), so a no-op pod is distinguishable from the migrated state.

### 4.3 Contents: positions are still being ingested through osmand

**CONTENTS ASSERTION:** new positions land after the roll, measured by `max(id) from tc_positions` against the 3.1
`max(id)` re-baselined at `READY_AT` (4.1, the moment the new pod was Ready; NOT the 3.1 baseline, because the old
6.17.0 pod kept ingesting between 3.1 and the roll and would satisfy the gate by itself); PASS only when it is
**strictly greater** AND the Mac-mini sync logged at least one `Upload status: 200` at or after `READY_AT` AND zero
`upload failed` or non-200 lines after `READY_AT` (failures before `READY_AT` are the expected outage and are retried).
`ROLL_START` (3.1) is kept only for the timeline; it is not used in any gate.

Use `id`, not `servertime`: `servertime` is stored as Berlin local time without zone while the DB session is UTC, so a
`now() - interval` window silently widens by 2 h and would count pre-roll rows as post-roll.

```bash
NS=home-automation
BASE=$(cat /tmp/traccar-ready-maxid.txt); READY_AT=$(cat /tmp/traccar-ready-at.txt)
case "$BASE" in ''|*[!0-9]*) echo "STOP: no READY_AT max(id) baseline (4.1 not completed)"; false;; esac
# Poll every 5 min (the sync runs every 300 s), up to 40 min:
kubectl exec deploy/traccar-postgres -n $NS -- psql -U traccar -d traccar -At \
  -c "select max(id), count(*) filter (where id > $BASE) from tc_positions;"
awk -v t="[$READY_AT" '$0 >= t' /Users/mu/code/findmy-traccar-sync/logs/stdout.log | grep -c 'Upload status: 200'
awk -v t="[$READY_AT" '$0 >= t' /Users/mu/code/findmy-traccar-sync/logs/stdout.log | grep -i -E 'upload failed|Upload status: [^2]' | tail -5
# PASS: second query count >= 1, 200-count >= 1, last command prints nothing.
```

If 40 minutes pass with no CHANGED fix at all (0 uploads, 0 failures: nobody moved; the feeder logs "uploaded 0, N
unchanged"), the result is INCONCLUSIVE, not PASS: do NOT extend inside the window. Set `status: awaiting-soak` and hand
the same three reads (same BASE / READY_AT, kept in /tmp/traccar-ready-*.txt) to the next sweep. Upload failures during the ~1-3 min outage are lossless:
the sync only stamps `lastUploadedFixAt` on a 2xx (`is_unchanged_fix`, findmy_json_traccar_bridge.py) and re-sends next cycle.
Reference rate 2026-12-01: 135 positions in the last 26 h (about 5/h), so a 40-minute silence is plausible at night:
awaiting-soak is a real path, not an exotic one. 4.4 is the gate that cannot be starved by an idle night.

### 4.4 osmand port and API login answer on the new build

Run in the SAME shell session as 4.1: it uses `NS` and the `localhost:18082` port-forward (`PF`) started there. If the
shell was closed, re-create both first (below) before the curls.

```bash
NS=home-automation
kill -0 $PF 2>/dev/null || { kubectl port-forward -n $NS svc/traccar-main 18082:8082 >/dev/null 2>&1 & PF=$!; sleep 3; }
# osmand handler is live: a param-less request returns 400 from Traccar. Measured 2026-12-01 on 6.17.0: 400.
# A dead listener / no endpoint prints 000.
curl -s -o /dev/null -w 'osmand %{http_code}\n' --max-time 5 http://192.168.55.31:5055/

# Real login through the API with a negative control. Measured 2026-12-01 on 6.17.0: good 200, bad 401, devices 21.
E=$(kubectl get secret traccar-secret -n $NS -o jsonpath='{.data.ADMIN_EMAIL}' | base64 -d)
P=$(kubectl get secret traccar-secret -n $NS -o jsonpath='{.data.ADMIN_PASSWORD}' | base64 -d)
curl -s -o /dev/null -w 'login-good %{http_code}\n' --data-urlencode "email=$E" --data-urlencode "password=$P" http://localhost:18082/api/session
BADPW=$(python3 -c 'import secrets;print(secrets.token_hex(12))')   # random wrong credential for the negative control
curl -s -o /dev/null -w 'login-bad %{http_code}\n'  --data-urlencode "email=$E" --data-urlencode "password=$BADPW" http://localhost:18082/api/session
curl -s -u "$E:$P" http://localhost:18082/api/devices | python3 -c "import sys,json;print('api_devices',len(json.load(sys.stdin)))"
# 6.18.0-specific: the new tables are reachable through the API layer (an unmigrated or half-migrated schema 500s here).
curl -s -o /dev/null -w 'points-api %{http_code}\n' -u "$E:$P" http://localhost:18082/api/points
unset E P BADPW
kill $PF 2>/dev/null
# PASS: osmand 400, login-good 200, login-bad 401, api_devices == baseline (21), points-api 200.
```

`points-api` is stated as a measured-after expectation: `/api/points` does not exist on 6.17.0 (the endpoint is new in
6.18.0, `PointResource`), so before this change it cannot return 200, and it returns 200 only if tc_points exists and
the mapper works. If it returns 404 on 6.18.0, the route name differs from upstream's openapi.yaml: check
`openapi.yaml` at v6.18.0 and treat the 4.2 table check as the gate for the schema, not this line.

**CONTENTS ASSERTION:** every device and user survived the 6.18 login normalisation and the dropped indexes: `api_devices`
from `/api/devices` equals the 3.1 `devices` count (21), and the admin login that depends on the lower-cased `tc_users.email`
returns 200 (a bad credential returns 401, so the pair can fail both ways).

### 4.5 Feeder liveness: a PRECONDITION for 4.3, not an upgrade gate

`findmy_json_traccar_bridge.py` catches per-device upload failures and the cycle still counts as a success, so these
instruments cannot detect a broken Traccar. They prove the feeder is alive and fetching from Apple, without which 4.3's
"no new rows" cannot be told apart from "nothing was sent". A FAIL here makes 4.3 INCONCLUSIVE, never PASS.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PPF=$!; sleep 3
for q in 'increase(findmy_sync_errors_total[30m])' 'time() - findmy_sync_last_success_timestamp_seconds' 'ALERTS{alertname="FindMyTraccarSyncFailing",alertstate="firing"}' 'ALERTS{alertname="FindMyTraccarSyncStale",alertstate="firing"}'; do
  echo "== $q"; curl -s --get http://localhost:19090/api/v1/query --data-urlencode "query=$q" \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];[print(x['metric'].get('alertname',''),x['value'][1]) for x in r] or print('EMPTY')"
done
kill $PPF 2>/dev/null
```

CONTROL: metric findmy_sync_errors_total — counter of failed sync CYCLES; gate reads `increase(...[30m]) == 0`. EMPTY = scrape broken, precondition FAIL (not pass).
CONTROL: metric findmy_sync_last_success_timestamp_seconds — `time() - value` < 600 means a cycle completed in the last two intervals.
CONTROL: alertname FindMyTraccarSyncFailing — not firing (EMPTY on this ALERTS query is the pass state; EMPTY on the other three queries is the fail state).
CONTROL: alertname FindMyTraccarSyncStale — not firing.

### 4.6 Close-out

```bash
runbooks/update-marker.sh clear traccar
kubectl exec deploy/traccar-postgres -n home-automation -- rm -f /tmp/traccar-pre-6.18.dump /tmp/toc.txt   # the Mac copy in ~/backups/traccar stays
```

Keep `~/backups/traccar/traccar-pre-6.18.0-*.dump` for 7 days, then delete it. In the executing commit delete this plan file
(plans are transient) and run `runbooks/policy-cli.py finding close F-c9119797 --commit <sha>`. Leave F-aa844d04 to the next
security sweep.

### 4.7 Renovate PR

After the push, confirm PR #644 is closed or rebased to a no-op by Renovate (`gh pr view 644 --json state`). If it is
still OPEN with a bare `6.18.0` tag after one Renovate run, close it with a comment pointing at the plan commit: merging it
would strip the digest pin.

## 5. Rollback

### 5.1 What `git revert` does and does not do (read before choosing)

`git revert` of the 3.3 commit puts the 6.17.0 binary back. It does **not** undo the schema migration. 6.17.0 started
against a database that already carries the 6.18.0 changelog rows, the two new (empty) tables and without the two duplicate
indexes. Liquibase's `update` runs only changesets missing from `databasechangelog`; extra applied rows are ignored, and
6.17.0 neither reads `tc_points` nor needs the dropped duplicate indexes. So a plain revert is **expected** to work for a
fault in the new binary, but that behaviour is inferred from Liquibase semantics and upstream's diff, not proven on this
cluster. The class is therefore `backup-restore`, and 5.2 is the guaranteed path.

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit <sha-of-the-3.3-commit>
git log -1 --format=%s        # confirm the revert subject
git show --stat HEAD          # only helmrelease.yaml
git push
```

Confirm the cluster is back:

```bash
kubectl get pod -n home-automation -l app.kubernetes.io/instance=traccar -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID}{"\n"}{end}'
# expect ...@sha256:b32d9346adf46df7c33c58577e17ad60f6feadd1f3cd87c876041f6c79317ef1 (6.17.0), exactly one pod
```

Then re-run 4.1 (expect `6.17.0` from `/api/server`), 4.3 and 4.4 (skip `points-api`; it 404s on 6.17.0). If the
HelmRelease wedges in `pending-upgrade`, follow `application-update.md` section 11 (`maxHistory: 1` means `helm rollback`
cannot reach the old revision; the git revert is the path).

### 5.2 Restore the pre-change dump (use when 4.2 shows a wrong count, a failed changeset, or 6.17.0 refuses the migrated DB)

Restore AFTER the revert has Traccar on 6.17.0 but BEFORE it takes writes, so stop Traccar first:

```bash
NS=home-automation
DUMP=$(cat /tmp/traccar-dump-path.txt)
# 1. Revert per 5.1 AND in the same commit set `controllers.main.replicas: 0` for traccar in helmrelease.yaml; push;
#    wait until no traccar pod exists (kubectl get pod -n $NS -l app.kubernetes.io/instance=traccar).
# 2. Restore into the existing database (roles unchanged, --no-owner dump):
POD=$(kubectl get pod -n $NS -l app.kubernetes.io/instance=traccar-postgres -o jsonpath='{.items[0].metadata.name}')
kubectl cp "$DUMP" "$NS/$POD:/tmp/restore.dump"
kubectl exec "$POD" -n $NS -- sha256sum /tmp/restore.dump; shasum -a 256 "$DUMP"     # MUST match
kubectl exec "$POD" -n $NS -- pg_restore -U traccar -d traccar --clean --if-exists --no-owner --no-privileges /tmp/restore.dump
# tc_user_point / tc_points did not exist at dump time (live-verified 2026-12-01: 0 rows in information_schema), so --clean does
# not drop them; left behind they would make a later 6.18 retry fail on createTable. Child first (FK to tc_points):
kubectl exec "$POD" -n $NS -- psql -U traccar -d traccar -At -c "drop table if exists tc_user_point, tc_points;"
kubectl exec "$POD" -n $NS -- psql -U traccar -d traccar -At -c "select count(*) from databasechangelog;" -c "select max(id) from tc_positions;" -c "select count(*) from pg_indexes where indexname in ('idx_devices_uniqueid','idx_users_email');"
kubectl exec "$POD" -n $NS -- psql -U traccar -d traccar -At -c "select count(*) from information_schema.tables where table_name in ('tc_points','tc_user_point');"   # expect 0
# expect changelog == the 3.1 baseline (62), max(id) >= the 3.1 max_pos_id (3.2 was taken after 3.1) and equal to the dump's max, 2 (the duplicate indexes are back), 0 new tables
# 3. Remove the replicas: 0 line, commit, push; re-run 4.1-4.4 against 6.17.0.
# 4. Re-feed the positions lost between dump and restore: the sync believes Traccar already has them. Per its own docstring,
#    delete `lastUploadedFixAt` from each entry in /Users/mu/code/findmy-traccar-sync/data/findmy-resume.json (daemon stopped:
#    launchctl unload/load ~/Library/LaunchAgents/com.mathiasuhl.findmy-traccar-sync.plist) so the latest fix per device is
#    re-sent. Intermediate fixes in that gap are lost (bounded by the minutes between 3.2 and the roll).
```

Slower alternative for the same case: restore the Longhorn backup of `pvc-1cb9f072-fe84-469e-8a70-2abddd844e02` from
the 23:00 UTC run (`docs/sops/backup.md`), which loses everything since that backup.

**What a total loss costs if both restores fail:** the position history (about 270k rows since 2026-03) of 21 Find My
devices; 2 user accounts; device/geofence configuration. The off-site restic copy of the NAS db-dumps share carries the nightly
dump as a third layer.

## 6. Interference notes

- **Outage:** Recreate strategy gives ~1-3 min with no traccar pod: the public hostname on `envoy-external` returns 503
  and 192.168.55.31:5055 refuses connections. Gateway and HTTPRoute are not modified, so no other app is affected,
  hence `shared: []`.
- **Database writes:** this is the one plan in the namespace where the app mutates its DB on start. Nothing else may
  restart `traccar-postgres` during the roll (see `conflicts_with`: the four postgres plans, which touch the same engine
  pod or its dump client). `postgres-fleet-18.7-alpine`, `-bookworm`, `-19.0` and `postgres-digest-refresh-2026-11` are in
  `conflicts_with` for that reason; reciprocity is not yet declared on their side (`--validate` does not check it): add it
  when each is next edited.
- **Nightly dump timing:** `db-dump-traccar-postgres` runs 21:30 UTC and Longhorn backups 23:00 UTC; the 03:30 nightly
  window is clear of both. Do not schedule this into a slot that overlaps them.
- **Mac-mini feeder:** findmy-traccar-sync runs every 300 s; one cycle may log `upload failed` and retries next cycle
  (lossless). It must be running for 4.3; if the Mac mini itself is being worked on in the same window, run this plan
  before or after, not during. Separate open finding F-36eb4b81 (FindMyTraccarNoDevicesFound, 0/18 since 2026-10-20) is
  a Mac-side source problem, not this change, but if the feeder is back in that state during the window 4.3 is
  INCONCLUSIVE (4.5 reads the alert), never PASS.
- **Chart:** the app-template 5.3.0 chart is already applied; this plan changes no chart version. Do not batch any chart
  or postgres bump into the same commit: a chart or engine change plus a schema migration in one reconcile makes a failure
  unattributable.
- No node reboot, no PVC change, no secret change.
