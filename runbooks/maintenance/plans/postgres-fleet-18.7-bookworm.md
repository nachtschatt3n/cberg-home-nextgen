---
plan_id: postgres-fleet-18.7-bookworm
component: postgres                    # coverage group postgres-fleet-18.7-bookworm (image-fleet, 2 members): authentik-pg (kube-system), mealie-pg (office)
pr: 504                                # Renovate #504 "update postgres ( 18.6 -> 18.7 )" carries these two hunks AND nine other files (alpine consumers,
                                       # teslamate, traccar, penpot-db). Verified 2026-11-13 with gh pr diff 504. This plan delivers ONLY its two
                                       # bookworm hunks by direct edit; #504 is NOT merged.
kind: image
current: "18.6-bookworm"               # both pods run docker.io/library/postgres@sha256:7d2695c3... (the index the tag pointed at when pulled), PostgreSQL 18.6
target: "18.7-bookworm"                # postgres:18.7-bookworm, index sha256:ece55f78... / amd64 child a197bcc7... (registry, 2026-11-13). Tag-only pin, as #504 writes it.
update_type: minor                     # semver token 18.6 -> 18.7 (Renovate type/minor). In PostgreSQL terms a bug-fix release of major 18, no dump/restore.
risk: medium                           # two stateful databases restart (Recreate); one is the identity plane. Same major, on-disk format unchanged, revert complete.
est_duration_min: 50                   # IN-WINDOW: pre-checks + dumps + snapshots 12 | stage 1 mealie-pg incl. REINDEX 10 | stage 2 authentik-pg 13 | login gate 5 | close-out 10.
                                       # The two restore proofs (2.5) are a PRE-WINDOW prerequisite and are not counted here.
needs_reboot: false
touches:
  namespaces: [kube-system, office]
  resources:
    - deployment/kube-system/authentik-pg              # image tag; strategy Recreate; pod restarts once
    - pvc/kube-system/authentik-pg-data                # longhorn-static 20Gi, PV authentik-pg-data (Retain); detaches and re-attaches, contents untouched
    - deployment/office/mealie-pg                      # image tag; strategy Recreate; pod restarts once
    - pvc/office/mealie-pg-data                        # longhorn-static 10Gi, PV mealie-pg-data (Retain); detaches and re-attaches, contents untouched
    - kustomization/kube-system/authentik              # the Flux Kustomization that applies pg-deployment.yaml (wait false, timeout 5m)
    - kustomization/office/mealie                      # same, for mealie (wait false, timeout 10m)
    # CLIENTS that lose their database for the restart and must reconnect (not edited):
    - deployment/kube-system/authentik-server          # 3 replicas; readiness /-/health/ready/ goes NotReady while the DB is away
    - deployment/kube-system/authentik-worker          # 3 replicas
    - cronjob/kube-system/authentik-db-probe           # hourly at :17, psql client; also this plan's instrument (4.4)
    - cronjob/kube-system/authentik-channels-cleanup   # every 6h at :00, psql client
    - deployment/office/mealie                         # the only application client of mealie-pg
    - cronjob/office/mealie-shopping-sync              # every 5 min, talks to Mealie's API
  shared:
    - authentik                        # identity plane: every forward-auth route (13 SecurityPolicies, 14 ak-outpost pods) and every OIDC client fails while authentik-pg is away
    - monitoring                       # section 4 reads Prometheus (the window's instrument)
    - storage/longhorn                 # two PVs detach and re-attach; the pre-window restore proofs create scratch Longhorn volumes from the backup target
depends_on: []
conflicts_with:
  # Same lines / same Kustomization / same tool:
  - postgres-digest-refresh-2026-11    # vetted, sun-attended:2026-12-20 - edits two CronJobs in the SAME kube-system/authentik Kustomization, restarts databases in office, and uses the same restore-proof tool (which refuses to start over leftovers). Never stack two database-restart plans.
  # The window's instrument:
  - kube-prometheus-stack-93.3.0      # draft, exclusive, window null: restarts Prometheus, which this plan's gates read (retargeted 2026-11-16 from retired 92.22.0)
  # Platform serialisation (each of these moves or confounds the two pods, their volumes, or who applies the Kustomizations):
  - longhorn-1.13.0                    # exclusive, sun-attended:2026-11-15 - engine upgrade under both volumes; the restore proofs need a quiet backup target
  - talos-linux-1.14.5                 # exclusive, sun-attended:2026-11-22 - node roll; both pods run on k8s-nuc14-03
  - etcd-timeouts-5000-500             # blocked - apiserver stalls confound the Recreate and every gate
  - helm-drift-detection               # vetted, sat-attended:2026-11-28 - its phase 2 touches helmrelease/kube-system/authentik (a null-bearing release); do not move authentik twice in one slot
  - flux-oci-chart-sources             # vetted, sun-attended:2026-12-13 - stage 5 rolls authentik-server and authentik-worker
  - flux-reconciler-impersonation      # blocked - changes who applies both Kustomizations
  # The login gate (4.3) and the health reads go THROUGH the gateway and ext_authz:
  - envoy-gateway-1.10.0               # draft, exclusive - the only HTTP data plane; 13 forward-auth SecurityPolicies live in it
  - envoy-proxy-config-distroless-v1.40.0   # blocked - same surface
  - envoy-proxy-config-distroless-v1.40.2   # blocked - same surface
  # Other stateful work in namespace office (one database event per namespace per window keeps attribution clean):
  - nextcloud-12.0.2                   # draft - datadir conversion in office
  - nextcloud-35.0.2-digest-d88929d    # draft - Recreate of the household file server in office; its gates read the public edge
  - bitnamilegacy-exit-nextcloud-db    # blocked - database cutover in office
  - redis-fleet-8.10.3                 # vetted, sun-attended:2026-11-29 - restarts session stores in office; its reachability gates would false-fail during the authentik outage
exclusive: false
security_ref: null                     # not security-driven (coverage security_evidence: none). The register rows for this image tag are cited under finding_refs.
capability_change: false               # same PostgreSQL major, same extensions, same configuration; no feature, route, permission or exposure change
rollback_class: git-revert             # PostgreSQL minor releases keep the on-disk format and are compatible in both directions within a major; reverting the tag is complete.
                                       # The REINDEX in 3.3 is forward-only but lossless (an index is rebuilt from its table). Dump + proven Longhorn backup are the floor for a data fault.
autonomy_override: human-gated         # (1) the operator's *authentik* deny rule (runbooks/auto-update-policy.yaml) asks for an attended window for anything that can take SSO down;
                                       # (2) gate 4.3 is a real login (credentials); (3) step 3.3 is an in-database REINDEX with no GitOps path. See section 6.5 for what would lift this.
finding_refs: [F-5e3fe9d3, F-41f84001] # the two register rows for image postgres:18.6-bookworm (detail stays in the DB). Live 2026-11-16: F-5e3fe9d3 already status=resolved (sweep auto-closed 2026-11-14), F-41f84001 still open; this plan has NO close step and never closes either (the rows are AR-accepted register entries that resolve when the sweep stops seeing the tag). No finding exists for "18.7" or mealie-pg (policy-cli finding list, 2026-11-13).
review: null
status: superseded   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - authentik-pg + mealie-pg already on postgres:19.0-bookworm (PG19 cutover 2026-12-01); 18.7 would be a major downgrade
window: null                           # requested: sat-attended (50 of 90 min, no reboot) or sun-attended. NOT nightly (autonomy_override). May share a window with
                                       # postgres-fleet-18.7-alpine (run this plan first; section 6.2).
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/authentik.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-13"
premises:
  # One allowed read each. Measured against the live cluster and origin/main 2026-11-13.
  - id: authentik-pg-on-current-tag
    why: The stage-2 edit replaces exactly this tag. Anything else means a merge of PR 504 or a hand edit got there first, and the plan must be re-read, not forced.
    run: kubectl get deploy authentik-pg -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "postgres:18.6-bookworm"
  - id: mealie-pg-on-current-tag
    why: Same, for stage 1.
    run: kubectl get deploy mealie-pg -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "postgres:18.6-bookworm"
  - id: main-authentik-pg-still-old-tag
    why: The sed in 3.4 matches this line on origin/main exactly once. 0 means the change already landed. Run git fetch origin first.
    run: git show origin/main:kubernetes/apps/kube-system/authentik/app/pg-deployment.yaml | grep -c 'postgres:18.6-bookworm$'
    expect_exact: "1"
  - id: main-mealie-pg-still-old-tag
    why: Same, for the sed in 3.1.
    run: git show origin/main:kubernetes/apps/office/mealie/app/pg-deployment.yaml | grep -c 'postgres:18.6-bookworm$'
    expect_exact: "1"
  - id: authentik-pg-recreate
    why: Single replica on an RWO Longhorn PVC. Anything but Recreate can wedge the roll on Multi-Attach (docs/sops/longhorn-rwo-multi-attach.md).
    run: kubectl get deploy authentik-pg -n kube-system -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: mealie-pg-recreate
    why: Same, for mealie-pg.
    run: kubectl get deploy mealie-pg -n office -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: authentik-pg-ready
    why: Baseline. A database that is already down makes every gate in section 4 meaningless.
    run: kubectl get deploy authentik-pg -n kube-system -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: mealie-pg-ready
    why: Baseline, for mealie-pg.
    run: kubectl get deploy mealie-pg -n office -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: authentik-clients-ready
    why: Baseline for the client gate 4.2 (server then worker, 3 replicas each). A degraded identity plane before the restart cannot be told apart from one degraded by it.
    run: kubectl get deploy authentik-server authentik-worker -n kube-system -o jsonpath='{.items[*].status.readyReplicas}'
    expect_exact: "3 3"
  - id: authentik-pg-max-connections-arg
    why: max_connections=500 is passed as a container arg and is mandatory (docs/sops/authentik.md). The image edit must not be made on a manifest that lost it.
    run: kubectl get deploy authentik-pg -n kube-system -o jsonpath='{.spec.template.spec.containers[0].args}'
    expect_contains: "max_connections=500"
  - id: volumes-healthy
    why: Both Longhorn volumes are healthy before anything detaches (order authentik, mealie). A degraded volume turns a re-attach into a rebuild.
    run: kubectl get volumes.longhorn.io authentik-pg-data mealie-pg-data -n storage -o jsonpath='{.items[*].status.robustness}'
    expect_exact: "healthy healthy"
  - id: pvs-retain
    why: Storage-safety floor. Nothing in this plan deletes a PVC or PV; Retain means even a mistake could not release the data.
    run: kubectl get pv authentik-pg-data mealie-pg-data -o jsonpath='{.items[*].spec.persistentVolumeReclaimPolicy}'
    expect_exact: "Retain Retain"
  - id: no-restore-proof-leftovers
    why: backup-restore-proof.py refuses to start (exit 2) over scratch volumes labelled restore-proof=true, and a leftover means an earlier proof did not finish.
    run: kubectl get volumes.longhorn.io -n storage -l restore-proof=true -o name | wc -l
    expect_exact: "0"
  - id: authentik-kustomization-ready
    why: Stage 2 is delivered by this Flux Kustomization; it must be healthy before a commit lands in it.
    run: kubectl get kustomization authentik -n kube-system -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: mealie-kustomization-ready
    why: Same, for stage 1.
    run: kubectl get kustomization mealie -n office -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
---

# postgres-fleet-18.7-bookworm

## 1. Summary & why held

**What changes.** Two one-line image edits, delivered as two commits so each database restarts on its own and is verified before the next:

| stage | file | old | new | what restarts |
|---|---|---|---|---|
| 1 | `kubernetes/apps/office/mealie/app/pg-deployment.yaml` | `postgres:18.6-bookworm` | `postgres:18.7-bookworm` | `deployment/mealie-pg` (office), Mealie's metadata database, 20 MB |
| 2 | `kubernetes/apps/kube-system/authentik/app/pg-deployment.yaml` | `postgres:18.6-bookworm` | `postgres:18.7-bookworm` | `deployment/authentik-pg` (kube-system), the identity plane's only database, 790 MB |

Both are plain `Deployment` manifests (no HelmRelease), `strategy: Recreate`, one replica, one RWO `longhorn-static` volume mounted at
`/var/lib/postgresql` with the image-default data directory `/var/lib/postgresql/18/docker`. Nothing but the tag changes.

**Which PR.** Renovate **#504** (`renovate/postgres-18.x`, open, mergeable, CI green) contains both hunks, but it is a combined PR over
**eleven** files: these two, the four `18.6-alpine` CronJobs, `superset-pg18`, `paperclip-postgresql`, `teslamate`, `traccar` and
`penpot-db`. Merging it would restart seven databases in one reconcile. **Do not merge #504.** This plan applies its two bookworm hunks by
hand; Renovate drops them from the PR on its next rebase. (The alpine hunks belong to `postgres-fleet-18.7-alpine`; six of the files are
also on the line the vetted `postgres-digest-refresh-2026-11` edits, see 6.3.)

**Why it is held, and whether the reason is right.**
- The auto-updater holds #504 as `update_type=major (only patch/minor auto-apply)`. That score is wrong for PostgreSQL (18.6 to 18.7 is a
  bug-fix release of major 18), but the hold itself is correct for a database restart.
- `coverage.py` reports the group with the reason of the `*authentik*` deny rule in `runbooks/auto-update-policy.yaml` ("HELD 2026-09-22 by
  operator decision ..."). Read in full, that rule gives two reasons. The second (chart version and the two `patch-session-settings`
  initContainer pins must move together) is about the authentik **chart** and has nothing to do with a database image. The first (a bad
  authentik roll takes down everything behind forward-auth, so it must not land unattended) does carry over to `authentik-pg`: this
  restart is an SSO outage for its duration. So `authentik-pg` is rightly held, for the first reason only.
- **`mealie-pg` is not covered by that rule at all.** It appears under the authentik reason only because the fleet grouping reports one
  member's reason for the whole group. On its own it is an ordinary same-major database patch for one household app. It stays in this
  plan because it shares the image and makes a cheap first stage (smallest blast radius first, and it measures the real restart time
  before the identity plane is touched), not because the deny rule applies to it.

**Upstream evidence** (PostgreSQL 18.7 release notes, released 2026-11-12, section "Migration to Version 18.7", quoted):

> A dump/restore is not required for those running 18.X.
>
> However, several different bugs have been discovered that could result in index corruption. Examine the changelog entries below that
> mention REINDEX, and reindex any indexes you have that might be affected.
>
> Also, existing incremental backup files should not be trusted [...]

This is what makes the update more than a restart. Every entry that asks for an action was checked against both databases on 2026-11-13
(inventory SQL in 2.8, re-run in the window):

| release-note entry | what it asks | authentik | mealie |
|---|---|---|---|
| "Disable btree index de-duplication support for the bpchar data type" | "users who have btree indexes on bpchar columns should REINDEX them" | 0 bpchar columns, 0 such indexes | 0 and 0 |
| "Fix possible index corruption in contrib/pg_trgm GiST indexes" | "Users should REINDEX existing gist_trgm_ops indexes after updating" | no pg_trgm, 0 GiST indexes | pg_trgm 1.6 is installed, but 0 GiST indexes: its four trigram indexes are **GIN** (`gin_trgm_ops`), a different operator class |
| "Ensure that VACUUM cleans up all dead tuples in a GIN index" and "Fix GIN posting tree page deletion after an incomplete page split" | "REINDEX is recommended if you suspect this has happened" | 0 GIN indexes (824 btree, 3 hash) | **4 GIN indexes**, 88 kB to 608 kB each, on `recipes` and `recipes_ingredients` |
| "Fix failure to update mutable pg_index fields for TOAST-table indexes" | REINDEX repairs it; reachable only after `REINDEX CONCURRENTLY` | 0 invalid indexes, none on TOAST | same |
| "Disallow NOT NULL NO INHERIT constraints on partitioned tables" | a repair query for partitioned tables | 0 partitioned tables | 0 |
| incremental backups | take a new full backup | not used (`summarize_wal=off`; backups are Longhorn volume backups) | same |
| composite-type checks "require rebuilding C-language extensions" | rebuild third-party C extensions | only `plpgsql` | `plpgsql`, `pg_trgm` (contrib, shipped in the image) |

So: **authentik needs no index work. Mealie has four GIN indexes of the class the VACUUM fix is about.** Nothing suggests they are damaged
(a forced-GIN versus forced-sequential comparison agreed on all four on 2026-11-13, see 2.9), but that comparison cannot see every fault,
the indexes total under 2 MB, and a rebuild takes well under a second. Step 3.3 rebuilds them once, after the update, as upstream
recommends. That step is the one action in this plan that is not a git change (an index has no manifest); it is called out in 3.3 and
covered by the operator GO.

**Everything else is unchanged, and gated:** same Debian release (bookworm, glibc 2.36 recorded as the collation version of every
database in both instances, gate G6); the data directory already exists, so the entrypoint does not run initdb; `max_connections=500` on
authentik-pg is a container arg, untouched by the edit (premise and gate G7).

**What restarts, and for how long.**
- Stage 1: the `mealie-pg` pod. Mealie (`deployment/mealie`, public route) errors on database calls until it is back; the
  `mealie-shopping-sync` CronJob (every 5 min) may fail one run.
- Stage 2: the `authentik-pg` pod. While it is away the three `authentik-server` pods fail their readiness probe (`/-/health/ready/`),
  so the login page, every OIDC flow and every forward-auth decision fail: **all 13 forward-auth-protected routes and all SSO logins are
  unavailable for the duration.** Applications that do not sit behind authentik are unaffected.
- Expected duration per stage: **1 to 3 minutes** (stop up to the 30 s grace period, Longhorn detach and re-attach, a first pull of the
  18.7 image, 15 s readiness delay). This is an estimate: the only measured restarts of these pods are node reboots, which are not
  comparable. Stage 1 is the measurement: 3.2 records it, and a stage 1 that took more than 5 minutes is investigated before stage 2 starts.
- Nothing else restarts: no node, no authentik server or worker roll, no outpost roll.

**Baseline fact the executor should know.** Both pods went through **crash recovery** on 2026-11-12 (containers died 13:30:50Z with exit
255, "database system was not properly shut down; automatic recovery in progress" at 13:34Z, restart count 2 each): node `k8s-nuc14-03`
went down under them twice that day. Recovery completed and both databases are serving, so it does not block this plan, but it is why the
logical dump (2.6) and the restore proofs (2.5) are mandatory here rather than optional, and why gate G3 demands a clean-shutdown line
from the new pod.

## 2. Pre-checks

Run from `/Users/mu/code/cberg-home-nextgen` on the Mac. Everything in this section is read-only against the cluster except the scratch
objects of the restore proofs in 2.5 (labelled `restore-proof=true`, in namespace `databases`, removed by the script). Run the helper
script with **bash**.

**2.1 Working directory and the gate script.** `$W` will hold two database dumps (role password hashes included): mode 700, outside the
repo, deleted in 4.6.

```bash
export W="$HOME/.cache/pg187-$(date +%Y%m%d)"; mkdir -p -m 700 "$W"
cat > "$W/pg187.sh" <<'PG187_EOF'
#!/usr/bin/env bash
# pg187.sh selftest | snap <mealie|authentik> | verify <mealie|authentik> <target-index-digest-hex> [server-version]
# Read-only against the cluster (kubectl get/logs/exec + SELECTs in the live pod). Needs $W (mode-700 scratch dir).
set -uo pipefail
W=${W:?set W first}
MODE=${1:?mode}; INST=${2:-}; WANT=${3:-}; WANTVER=${4:-18.7}
CRASH_RE='automatic recovery in progress'
CLEAN_RE='database system was shut down at'
if [ "$MODE" = selftest ]; then   # proves the G3 gates CAN fail (known-bad replay)
  echo 'LOG:  database system was not properly shut down; automatic recovery in progress' | grep -qi "$CRASH_RE" || { echo "SELFTEST FAIL: crash line not detected"; exit 1; }
  echo 'LOG:  database system was shut down at 2026-11-13 09:18:59 UTC' | grep -qi "$CRASH_RE" && { echo "SELFTEST FAIL: clean line flagged as crash"; exit 1; }
  echo 'LOG:  database system was shut down at 2026-11-13 09:18:59 UTC' | grep -qi "$CLEAN_RE" || { echo "SELFTEST FAIL: clean anchor missed"; exit 1; }
  echo 'LOG:  database system was not properly shut down; automatic recovery in progress' | grep -qi "$CLEAN_RE" && { echo "SELFTEST FAIL: crash line matched the clean anchor"; exit 1; }
  echo "SELFTEST OK (crash line trips G3; clean line passes; anchors do not cross-match)"; exit 0
fi
case $INST in
  mealie)    NS=office;      D=mealie-pg;    ROLE=mealie;    DB=mealie;    VOL=mealie-pg-data;    MAXCONN=100
             STATIC='^public\.(alembic_version|users|groups|households|recipes|recipes_ingredients|recipe_instructions|ingredient_foods|ingredient_units|tags|categories|long_live_tokens) '
             VOLATILE='^$^'
             MARK="select 'alembic='||version_num from alembic_version;";;
  authentik) NS=kube-system; D=authentik-pg; ROLE=authentik; DB=authentik; VOL=authentik-pg-data; MAXCONN=500
             STATIC='^public\.(django_migrations|authentik_core_user|authentik_core_group|authentik_core_application|authentik_core_provider|authentik_core_source|authentik_flows_flow|authentik_outposts_outpost|authentik_policies_policybinding|authentik_providers_oauth2_oauth2provider|authentik_providers_proxy_proxyprovider|authentik_crypto_certificatekeypair|authentik_brands_brand|authentik_tenants_tenant|authentik_blueprints_blueprintinstance|authentik_stages_authenticator_totp_totpdevice|authentik_stages_authenticator_webauthn_webauthndevice) '
             VOLATILE='^public\.(authentik_tasks_|authentik_core_session |authentik_core_authenticatedsession |django_channels_postgres_)'
             MARK="select 'django_migrations_max_id='||max(id) from django_migrations;";;
  *) echo "unknown instance '$INST' (mealie|authentik)"; exit 2;;
esac
SEL="app=$D"
q() { kubectl exec -i -n "$NS" "deploy/$D" -- psql -v ON_ERROR_STOP=1 -U "$ROLE" -d "$1" -At; }
TBL="select schemaname||'.'||tablename||' '||(xpath('/row/c/text()', query_to_xml(format('select count(*) as c from %I.%I', schemaname, tablename), false, true, '')))[1]::text from pg_tables where schemaname not in ('pg_catalog','information_schema') order by 1;"
COLL="select datname||' '||coalesce(datcollversion,'-')||' '||coalesce(pg_database_collation_actual_version(oid),'-') from pg_database where not datistemplate order by 1;"
START="select extract(epoch from pg_postmaster_start_time())::bigint;"
COMMITS="select xact_commit from pg_stat_database where datname='$DB';"
BACKENDS="select count(*) from pg_stat_activity where datname='$DB' and backend_type='client backend' and pid<>pg_backend_pid();"
INV="select 'max_connections='||current_setting('max_connections'); select 'data_checksums='||current_setting('data_checksums'); select 'data_directory='||current_setting('data_directory'); select 'invalid_indexes='||count(*) from pg_index where not indisvalid; select 'extensions='||string_agg(extname||':'||extversion, ',' order by extname) from pg_extension; $MARK"
tblcmp() {   # live per-table counts vs the snapshot; 0 pass, 1 fail
  echo "$TBL" | q "$DB" > "$W/$INST.tbl.now" || { echo "   TBLCMP FAILED: query"; return 1; }
  python3 - "$W/$INST.tbl" "$W/$INST.tbl.now" "$STATIC" "$VOLATILE" <<'PY'
import sys, re
def load(p): return {l.rsplit(" ", 1)[0]: int(l.rsplit(" ", 1)[1]) for l in open(p) if l.strip()}
a, b = load(sys.argv[1]), load(sys.argv[2])
static, volatile = re.compile(sys.argv[3]), re.compile(sys.argv[4])
bad = []
if not a or not b: bad.append("empty table list (snapshot or live)")
if set(a) != set(b): bad.append(f"table set differs: missing={sorted(set(a)-set(b))} new={sorted(set(b)-set(a))}")
nstatic = 0
for t in sorted(set(a) & set(b)):
    x, y = a[t], b[t]
    if static.search(t + " "):
        nstatic += 1
        if x != y: bad.append(f"STATIC {t}: {x} -> {y}")
    elif volatile.search(t + " "):
        pass
    elif y < x - max(2, x // 10): bad.append(f"{t}: {x} -> {y} (shrank more than max(2, 10%))")
    if x != y: print(f"   changed {t}: {x} -> {y}")
if nstatic < 10: bad.append(f"only {nstatic} STATIC tables matched (expected >= 10): the exact-count gate is not measuring")
print("   tables=%d static=%d total rows %d -> %d" % (len(b), nstatic, sum(a.values()), sum(b.values())))
for m in bad: print("   BAD " + m)
sys.exit(1 if bad else 0)
PY
}
if [ "$MODE" = snap ]; then
  echo "$TBL"   | q "$DB"     > "$W/$INST.tbl"   || { echo "SNAP FAILED $INST: table counts"; exit 1; }
  [ -s "$W/$INST.tbl" ] || { echo "SNAP FAILED $INST: empty table list"; exit 1; }
  echo "$COLL"  | q postgres  > "$W/$INST.coll"  || { echo "SNAP FAILED $INST: coll"; exit 1; }
  echo "$START" | q postgres  > "$W/$INST.start" || { echo "SNAP FAILED $INST: start"; exit 1; }
  echo "$INV"   | q "$DB"     > "$W/$INST.inv"   || { echo "SNAP FAILED $INST: invariants"; exit 1; }
  [ "$(wc -l < "$W/$INST.inv" | tr -d ' ')" -eq 6 ] || { echo "SNAP FAILED $INST: expected 6 invariant lines"; exit 1; }
  echo "SNAP OK $INST: tables=$(wc -l < "$W/$INST.tbl" | tr -d ' ') rows=$(awk '{s+=$NF} END{print s}' "$W/$INST.tbl") start=$(cat "$W/$INST.start") $(tr '\n' ' ' < "$W/$INST.inv")"; exit 0
fi
[ "$MODE" = verify ] || { echo "unknown mode $MODE"; exit 2; }
[ -n "$WANT" ] || { echo "verify needs the target index digest hex (64 chars, from pre-check 2.3)"; exit 2; }
[ -s "$W/$INST.tbl" ] && [ -s "$W/$INST.start" ] && [ -s "$W/$INST.inv" ] || { echo "no snapshot for $INST in $W: run snap first"; exit 2; }
FAIL=0; bad() { echo "GATE FAIL [$INST] $*"; FAIL=1; }
# G1 exactly one pod, running the TARGET image, and the server reports the target version (rollout status green-lights the old generation)
PODS=$(kubectl get pod -n "$NS" -l "$SEL" -o jsonpath='{.items[*].metadata.name}')
[ "$(echo $PODS | wc -w | tr -d ' ')" -eq 1 ] || bad "G1 expected 1 pod, got: '$PODS'"
IMG=$(kubectl get pod -n "$NS" -l "$SEL" -o jsonpath='{.items[0].status.containerStatuses[0].imageID}')
case $IMG in *"$WANT"*) echo "G1 ok imageID=$IMG";; *) bad "G1 imageID=$IMG does not contain $WANT";; esac
[ "$(kubectl get pod -n "$NS" -l "$SEL" -o jsonpath='{.items[0].status.containerStatuses[0].ready}')" = true ] || bad "G1 container not ready"
VER=$(echo "select version();" | q postgres)
case $VER in "PostgreSQL $WANTVER "*) echo "G1 ok $VER";; *) bad "G1 server version is '$VER', wanted PostgreSQL $WANTVER";; esac
# G2 the postmaster really restarted
NEW=$(echo "$START" | q postgres); OLD=$(cat "$W/$INST.start")
[ "${NEW:-0}" -gt "$OLD" ] && echo "G2 ok postmaster start $OLD -> $NEW" || bad "G2 postmaster start did not advance ($OLD -> ${NEW:-none})"
# G3 POSITIVE anchor (clean shutdown + ready lines) AND absence of crash recovery / collation warnings. Fresh pod only.
kubectl logs -n "$NS" -l "$SEL" --tail=-1 > "$W/$INST.log" || bad "G3 could not read the pod log"
[ -s "$W/$INST.log" ] || bad "G3 pod log is empty"
# grep reads the FILE, never a pipe: `echo "$LOG" | grep -q` under pipefail turns an early grep exit (SIGPIPE on a long log) into a
# failed pipeline, which reads as "pattern absent" and would PASS the crash-recovery absence check (observed 2026-11-13 on authentik-pg).
grep -qi "$CLEAN_RE" "$W/$INST.log" && echo "G3 ok clean-shutdown line present" || bad "G3 no '$CLEAN_RE' line (not a clean start, or not a fresh pod)"
grep -qi "$CRASH_RE" "$W/$INST.log" && bad "G3 crash recovery ran" || echo "G3 ok no crash recovery"
grep -qi 'database system is ready to accept connections' "$W/$INST.log" || bad "G3 no ready line"
grep -qi 'collation version' "$W/$INST.log" && bad "G3 collation-version warning in log"
# G4 the data directory is on the Longhorn device, not the container layer
DEV=$(kubectl exec -n "$NS" "deploy/$D" -- df -P /var/lib/postgresql | tail -1 | awk '{print $1}')
[ "$DEV" = "/dev/longhorn/$VOL" ] && echo "G4 ok /var/lib/postgresql is on $DEV" || bad "G4 /var/lib/postgresql is on '$DEV', wanted /dev/longhorn/$VOL"
# G5 contents, PER TABLE
echo "G5 $DB:"; tblcmp || bad "G5 per-table comparison failed (see BAD lines above)"
# G6 collation versions unchanged (glibc 2.36 recorded and actual)
BADC=$(echo "$COLL" | q postgres | awk '($2!="2.36" || $3!="2.36")')
[ -z "$BADC" ] && echo "G6 ok collation versions recorded=actual=2.36" || bad "G6 collation drift: $BADC"
# G7 invariants identical to the snapshot (max_connections, checksums, data_directory, invalid indexes, extensions, migration marker)
echo "$INV" | q "$DB" > "$W/$INST.inv.now"
if diff "$W/$INST.inv" "$W/$INST.inv.now" > "$W/$INST.inv.diff"; then echo "G7 ok invariants unchanged: $(tr '\n' ' ' < "$W/$INST.inv.now")"; else bad "G7 invariants changed: $(tr '\n' ' ' < "$W/$INST.inv.diff")"; fi
grep -q "^max_connections=$MAXCONN$" "$W/$INST.inv.now" || bad "G7 max_connections is not $MAXCONN"
grep -q '^invalid_indexes=0$' "$W/$INST.inv.now" || bad "G7 invalid indexes present"
# G8 the application reconnected: client backends on the app database, and its commit counter GROWS (read from db postgres, so this session does not count)
END=$(( $(date +%s) + ${G8_MAX:-600} )); C0=$(echo "$COMMITS" | q postgres)
while :; do
  sleep 20; C1=$(echo "$COMMITS" | q postgres); NB=$(echo "$BACKENDS" | q postgres)
  if [ "${C1:-0}" -gt "${C0:-0}" ] && [ "${NB:-0}" -ge 1 ]; then echo "G8 ok $DB: $NB client backends, xact_commit $C0 -> $C1"; break; fi
  [ "$(date +%s)" -ge "$END" ] && { bad "G8 application not back on $DB after ${G8_MAX:-600}s (client backends=${NB:-none}, xact_commit $C0 -> ${C1:-none})"; break; }
done
[ $FAIL -eq 0 ] && echo "STAGE GATE PASS [$INST]" || { echo "STAGE GATE FAIL [$INST]"; exit 1; }
PG187_EOF
bash -n "$W/pg187.sh" && echo SYNTAX-OK        # expect SYNTAX-OK
bash "$W/pg187.sh" selftest                    # expect SELFTEST OK ...
```

The script was run against the live pods on 2026-11-13: `snap` returned `SNAP OK` for both, and `verify` was run as a **negative
control** against the unchanged pods. It failed exactly where it must: G1 (digest and version, when given the 18.7 target), G2 (postmaster
start did not advance) and G3 (the current pods carry the 2026-11-12 crash-recovery line and no clean-shutdown line), and passed G4 to G8.

**2.2 Repo state and the PR.**

```bash
git fetch origin && git merge --ff-only origin/main
git status --short -- kubernetes/apps/kube-system/authentik kubernetes/apps/office/mealie
# ADVISORY: prints nothing. Anything printed is another session's edit in these folders: find the owner first (shared worktree).
gh pr view 504 --json state -q .state
# PASS: OPEN. MERGED means all eleven files moved at once: stop, re-run the premises, and treat the cluster as mid-incident until 4.1 passes for both.
gh pr diff 504 | grep -c '^+.*postgres:18.7-bookworm'
# PASS: 2 (the two hunks this plan delivers are still what Renovate proposes). Any other count: the PR was retargeted, re-read section 1 for the new target.
```

**2.3 The target tag exists, and which digest it resolves to today.** The manifests pin the tag only, so the digest the kubelet will pull
is whatever the registry serves at window time. Record it; gate G1 compares the running pod against it.

```bash
python3 - <<'PY' | tee "$W/target-digest.txt"
import json, urllib.request
tok = json.load(urllib.request.urlopen("https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/postgres:pull"))["token"]
acc = "application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json"
for tag in ("18.7-bookworm", "18.6-bookworm"):
    r = urllib.request.Request(f"https://registry-1.docker.io/v2/library/postgres/manifests/{tag}", method="HEAD", headers={"Authorization": "Bearer " + tok, "Accept": acc})
    print(tag, urllib.request.urlopen(r).headers["docker-content-digest"])
PY
export TARGET=$(awk '$1=="18.7-bookworm"{sub("sha256:","",$2); print $2}' "$W/target-digest.txt"); echo "TARGET=$TARGET"
```
PASS: two lines, each a `sha256:` digest, and `TARGET` is 64 hex characters. Measured 2026-11-13:
`18.7-bookworm sha256:ece55f7868da684e400f82f1030a050718adbdd65c23aa500c486f6e2950dc0f` and
`18.6-bookworm sha256:f1ea2a1a4fb7b68d4836be1fdcb8a6466a89b072158bf9d97663600538c294c5` (the rollback tag is still published; the running
pods hold an older build of it, `7d2695c3...`). An HTTP error for `18.7-bookworm` means the tag is gone: stop. A different 18.7 digest is
fine (the tag was rebuilt): use the new one, and note that a restore proof taken on the old digest (2.5) must be repeated.

**2.4 Cluster baseline.**

```bash
python3 runbooks/plan-premises.py postgres-fleet-18.7-bookworm --require-premises     # PASS: every premise PASS, no REFUSED line
kubectl get pods -A --field-selector=status.phase!=Running,status.phase!=Succeeded
# PASS: "No resources found". Anything listed: explain it before continuing.
flux get ks -A | awk 'NR==1 || $5 != "True"'
# PASS: only the header line. A NotReady Kustomization masks a stage failure.
kubectl get pod -n kube-system -l app=authentik-pg -o wide; kubectl get pod -n office -l app=mealie-pg -o wide
# RECORD the node of each pod and the restart counts (2 and 2 on 2026-11-13, both on k8s-nuc14-03).
```

**2.5 PRE-WINDOW prerequisite: the newest backup of each volume restores and boots on the 18.7 image.** Any quiet day in the 14 days
before the window, not during a sweep, the 23:00Z backup run or another restore proof, strictly one at a time. The proof restores the
newest Completed Longhorn backup into a NEW scratch volume and starts a scratch pod on it in namespace `databases`; the live volumes and
pods are never touched. Because it boots the **18.7** image on a copy of the real data directory, it is also the rehearsal of this
upgrade.

```bash
kubectl get volumes.longhorn.io -n storage -l restore-proof=true -o name | wc -l            # PASS: 0 before each run
python3 runbooks/backup-restore-proof.py --volume mealie-pg-data --superuser mealie --namespace databases --pgdata /var/lib/postgresql/data/18/docker --smoke-table mealie.recipes --image postgres:18.7-bookworm@sha256:ece55f7868da684e400f82f1030a050718adbdd65c23aa500c486f6e2950dc0f
python3 runbooks/backup-restore-proof.py --volume authentik-pg-data --superuser authentik --namespace databases --pgdata /var/lib/postgresql/data/18/docker --smoke-table authentik.authentik_core_user --image postgres:18.7-bookworm@sha256:ece55f7868da684e400f82f1030a050718adbdd65c23aa500c486f6e2950dc0f
kubectl get volumes.longhorn.io -n storage -l restore-proof=true -o name | wc -l            # PASS: 0 after each run (scratch removed)
```

- `--pgdata` is `/var/lib/postgresql/data/18/docker` because the script mounts the restored volume at `/var/lib/postgresql/data` and
  these two volumes hold their data directory under `18/docker` (verified in the live pods: the volume root contains `18` and
  `lost+found`; `data_directory` is `/var/lib/postgresql/18/docker`). The script default (`.../data/pgdata`) is wrong for them.
- PASS per proof: exit 0 and `RESTORE PROVEN: backup <name> (<ts>) boots postgres with 4 databases as superuser '<role>', <table>=<n> rows`,
  with `mealie.recipes` near 185 and `authentik.authentik_core_user` near 19 (2026-11-13 values).
- What a failure prints: exit 1 `RESTORE PROOF FAILED: postgres never became ready ...` (the backup does not boot on 18.7, or the
  `--pgdata` path is wrong: the log tail it prints says which), exit 1 `table smoke failed` (the restored database lacks the table), exit 2
  `INCONCLUSIVE` or `PRECONDITION` (role, leftovers, no backup). **Anything but exit 0 means that database is not restarted in the window.**
- **TO BE RUN pre-window - NOT RUN (2026-11-16).** Running it creates scratch Longhorn volumes/PVs/pods, which a read-only planner may not do (live check: 0 `restore-proof=true` leftovers, so it can start). It is a hard pre-window gate: no `PROVEN` row in the table below, no window. The planner could not execute this; the `--pgdata` value is derived from the script source and the
  live layout, not from a run. If the first proof fails on the path, re-run once with `--keep`, look at the scratch pod's log, and fix the
  flag; that re-run is the proof.

RECORD THE RESULTS HERE (the window does not start with a row that is not `PROVEN`, older than 14 days, or taken on a digest other than 2.3 resolves):

| volume | image digest used | backup name / snapshot time | result (exit, RESTORE PROVEN line) | date |
|---|---|---|---|---|
| `mealie-pg-data` (10Gi) | | | | |
| `authentik-pg-data` (20Gi) | | | | |

**2.6 IN-WINDOW: the backups are fresh, and a logical dump is on the Mac.**

```bash
python3 runbooks/longhorn-backup-age.py authentik-pg-data mealie-pg-data --max-hours 26 > "$W/backup-age.txt"; echo "rc=$?"; cat "$W/backup-age.txt"
grep -c ' FRESH ' "$W/backup-age.txt"
# PASS: 2 and rc=0 (measured 2026-11-13: both FRESH, 3.8 h). A STALE or NONE line exits 1: stop, the 23:00Z backup did not run.
kubectl exec -n office deploy/mealie-pg -- pg_dumpall -U mealie > "$W/mealie.sql"
kubectl exec -n kube-system deploy/authentik-pg -- pg_dumpall -U authentik > "$W/authentik.sql"
for f in mealie authentik; do printf '%s bytes=%s trailer=%s\n' "$f" "$(wc -c < "$W/$f.sql" | tr -d ' ')" "$(tail -c 300 "$W/$f.sql" | grep -c 'database cluster dump complete')"; done
```
PASS: both `trailer=1` (a stream cut short by a lost exec lacks the trailer comment) and `bytes` at least `mealie 1200000`,
`authentik 600000000` (about half of the sizes measured 2026-11-13: 2,355,723 and 1,286,482,619 bytes). A `trailer=0` or a short file:
dump that instance again; do not proceed on a partial dump. The authentik dump takes about a minute and is 1.3 GB.

**2.7 Alert silence (docs/sops/application-update.md step 1, default for attended updates).** `AuthentikPostgresDown` is critical with
`for: 2m`, and a restart at the upper end of the estimate would page. One narrow, short silence; the gates in 4.4 read Prometheus **rule
state**, which a silence does not change.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-alertmanager 9093:9093 >/dev/null 2>&1 & AMPF=$!; sleep 2
NOW=$(python3 -c "from datetime import *;print(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z'))")
END=$(python3 -c "from datetime import *;print((datetime.now(timezone.utc)+timedelta(minutes=60)).strftime('%Y-%m-%dT%H:%M:%S.000Z'))")
curl -s -X POST localhost:9093/api/v2/silences -H 'Content-Type: application/json' -d '{
  "matchers":[{"name":"alertname","value":"AuthentikPostgresDown|AuthentikPodNotReady|AuthentikServerDown|AuthentikWorkerDown|AuthentikIngressAuthFailures|AuthentikIngressAuthBackendError|AuthentikOutpostDisconnected|AuthentikOutpostPodDown|MealiePostgresNotReady|MealiePodNotReady|MealiePodRestarted","isRegex":true,"isEqual":true}],
  "startsAt":"'$NOW'","endsAt":"'$END'","createdBy":"maintenance-window",
  "comment":"postgres-fleet-18.7-bookworm: mealie-pg and authentik-pg restart. Expires after 60 min."}' | tee "$W/silence.json"
kill $AMPF 2>/dev/null
```
PASS: the response carries a `silenceID`. Crash-loop alerts are deliberately NOT silenced: a crash-looping database must page.

**2.8 Index inventory (the basis of the release-note table in section 1), re-measured in the window.**

```bash
cat > "$W/inv.sql" <<'SQL'
select 'gin '||count(*) from pg_index i join pg_class c on c.oid=i.indexrelid join pg_am am on am.oid=c.relam where am.amname='gin';
select 'gist '||count(*) from pg_index i join pg_class c on c.oid=i.indexrelid join pg_am am on am.oid=c.relam where am.amname='gist';
select 'bpchar_btree '||count(distinct i.indexrelid) from pg_index i join pg_class c on c.oid=i.indexrelid join pg_am am on am.oid=c.relam join pg_attribute a on a.attrelid=i.indexrelid where am.amname='btree' and a.atttypid='bpchar'::regtype;
select 'partitioned '||count(*) from pg_partitioned_table;
select 'invalid '||count(*) from pg_index where not indisvalid;
select 'summarize_wal '||current_setting('summarize_wal');
SQL
kubectl exec -i -n kube-system deploy/authentik-pg -- psql -v ON_ERROR_STOP=1 -U authentik -d authentik -At < "$W/inv.sql"
kubectl exec -i -n office deploy/mealie-pg -- psql -v ON_ERROR_STOP=1 -U mealie -d mealie -At < "$W/inv.sql"
```
PASS: authentik prints `gin 0`, `gist 0`, `bpchar_btree 0`, `partitioned 0`, `invalid 0`, `summarize_wal off`; mealie prints the same except
`gin 4`. **Any other number changes the plan:** a non-zero `gist` or `bpchar_btree` means upstream says "should REINDEX" for those indexes
(add them to 3.3, list them with `\di+` first); a non-zero `gin` on authentik means an authentik upgrade added one (add it to 3.3 after
stage 2); `invalid` above 0 is a pre-existing fault to explain before any restart.

**2.9 Mealie GIN indexes agree with their tables (pre-change evidence).** Each query is run twice inside one read-only transaction: once
with only bitmap scans allowed, which forces the GIN index (the `Bitmap Index Scan on ix_..._gin` plan lines prove it), once with only
sequential scans. An index that lost entries returns a smaller count than the table scan.

```bash
cat > "$W/gin.sql" <<'SQL'
\set ON_ERROR_STOP on
begin read only;
set local enable_seqscan=off; set local enable_indexscan=off; set local enable_indexonlyscan=off; set local enable_bitmapscan=on;
select 'gin recipes.name '||count(*) from recipes where name_normalized like '%sal%';
select 'gin recipes.desc '||count(*) from recipes where description_normalized like '%mit%';
select 'gin ingr.note '||count(*) from recipes_ingredients where note_normalized like '%sal%';
select 'gin ingr.orig '||count(*) from recipes_ingredients where original_text_normalized like '%sal%';
explain (costs off) select count(*) from recipes where name_normalized like '%sal%';
explain (costs off) select count(*) from recipes where description_normalized like '%mit%';
explain (costs off) select count(*) from recipes_ingredients where note_normalized like '%sal%';
explain (costs off) select count(*) from recipes_ingredients where original_text_normalized like '%sal%';
set local enable_seqscan=on; set local enable_bitmapscan=off;
select 'seq recipes.name '||count(*) from recipes where name_normalized like '%sal%';
select 'seq recipes.desc '||count(*) from recipes where description_normalized like '%mit%';
select 'seq ingr.note '||count(*) from recipes_ingredients where note_normalized like '%sal%';
select 'seq ingr.orig '||count(*) from recipes_ingredients where original_text_normalized like '%sal%';
rollback;
SQL
kubectl exec -i -n office deploy/mealie-pg -- psql -U mealie -d mealie -At < "$W/gin.sql" | tee "$W/gin.pre"
grep -c 'Bitmap Index Scan on ix_.*_gin' "$W/gin.pre"                                                    # PASS: 4 (all four GIN indexes were really used)
diff <(grep '^gin ' "$W/gin.pre" | sed 's/^gin //') <(grep '^seq ' "$W/gin.pre" | sed 's/^seq //') && echo GIN-AGREES    # PASS: GIN-AGREES, no diff lines
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -Atc "select c.relname||' '||c.relfilenode from pg_class c join pg_am am on am.oid=c.relam where am.amname='gin' order by 1" | tee "$W/gin.relfilenode.pre"
```
PASS (measured 2026-11-13): counts `46`, `160`, `49`, `1` on both sides, four `Bitmap Index Scan` lines, `GIN-AGREES`, and four
`relfilenode` lines. A count of 4 plan lines matters: the first version of this check used an index-only scan on a **btree** index and
never touched the GIN indexes at all. A diff line here is a damaged index found before the update: record it, continue (3.3 rebuilds it),
and tell the operator. Fewer than four non-zero counts would make the comparison weak; all four were non-zero on 2026-11-13.

**2.10 Timing and overlap.**

```bash
date -u +%H:%M
# Start stage 2 between :20 and :10 past the hour. authentik-db-probe runs at :17 and authentik-channels-cleanup at :00 of 00/06/12/18 UTC:
# a probe that meets a restarting database exits non-zero and raises a Job-failed alert for a reason that is not a fault.
ps -axo pid,command | grep -E 'sweep-run\.py|auto-update\.py --apply' | grep -v grep
# ADVISORY (it only sees this Mac): empty. A running sweep or Step-0 apply: wait for it, then re-run 2.4.
python3 runbooks/maintenance-plan.py --open | grep -E 'postgres-digest-refresh-2026-11|longhorn-1.13.0|talos-linux-1.14.5|helm-drift-detection|envoy-gateway-1.10.0|redis-fleet-8.10.3'
# PASS: none of these carries TODAY's window.
```

## 3. Steps

GitOps only: edit, commit, push `main`, let the Flux webhook reconcile (no manual `flux reconcile`). Two commits. Each uses
`git commit --only <path> -F <msgfile>`; after each, `git log -1 --format=%s` must show YOUR subject before `git push` (shared worktree,
CLAUDE.md). The `sed` lines are BSD syntax (`sed -i ''`), dry-tested 2026-11-13 on scratch copies of the two `origin/main` files; each
changed exactly one line and left no `18.6` behind in the file.

### Stage 1 - mealie-pg

**3.1 Snapshot, edit, commit, push.**

```bash
bash "$W/pg187.sh" snap mealie                 # PASS: SNAP OK mealie: tables=70 rows=<about 9600> ... max_connections=100 ... alembic=<rev>
date -u +%FT%TZ | tee "$W/mealie.t0"
sed -i '' 's|image: postgres:18\.6-bookworm$|image: postgres:18.7-bookworm|' kubernetes/apps/office/mealie/app/pg-deployment.yaml
git diff --stat -- kubernetes/apps/office/mealie/app/pg-deployment.yaml      # PASS: 1 file changed, 1 insertion(+), 1 deletion(-)
printf 'fix(container): update mealie-pg postgres ( 18.6-bookworm -> 18.7-bookworm )\n\nPlan postgres-fleet-18.7-bookworm, stage 1. Same major, bug-fix release; Recreate restart of deployment/mealie-pg.\nDelivers one hunk of Renovate #504, which is not merged as a whole.\n' > "$W/msg1.txt"
git commit --only kubernetes/apps/office/mealie/app/pg-deployment.yaml -F "$W/msg1.txt"
git log -1 --format=%s        # PASS: fix(container): update mealie-pg postgres ( 18.6-bookworm -> 18.7-bookworm )
git show --stat HEAD          # PASS: exactly one file
git push origin main
```
The diff, as dry-tested:
```
<           image: postgres:18.6-bookworm
---
>           image: postgres:18.7-bookworm
```

**3.2 Wait for the roll, measure it, run the gate.**

```bash
kubectl get pod -n office -l app=mealie-pg -o wide      # repeat until ONE pod, READY 1/1, AGE in seconds (the Recreate is done)
kubectl get pod -n office -l app=mealie-pg -o jsonpath='{.items[0].status.containerStatuses[0].state.running.startedAt}{"\n"}' | tee "$W/mealie.t1"
bash "$W/pg187.sh" verify mealie "$TARGET"              # PASS: last line STAGE GATE PASS [mealie]
```
The outage is the time from `mealie.t0` to `mealie.t1` plus about 15 s (readiness delay). RECORD it. **Abort criteria:** no new pod after
5 minutes, a pod that is not Ready 10 minutes after the push, or `STAGE GATE FAIL`: go to 5.1. `ImagePullBackOff` here is a registry
problem and is the cheap place to find it: revert, the old image is still on the node.

**3.3 Rebuild Mealie's four GIN indexes (the one non-GitOps action; upstream-recommended, see section 1).** Run only after 3.2 passed, so
the rebuild is done by the fixed 18.7 code. Plain `REINDEX INDEX`, not `CONCURRENTLY`: each index is under 1 MB, the write lock on the
table lasts well under a second, and a plain rebuild cannot leave an invalid `_ccnew` index behind.

```bash
kubectl exec -i -n office deploy/mealie-pg -- psql -v ON_ERROR_STOP=1 -U mealie -d mealie <<'SQL'
select version();
reindex (verbose) index ix_recipes_name_normalized_gin;
reindex (verbose) index ix_recipes_description_normalized_gin;
reindex (verbose) index ix_recipes_ingredients_note_normalized_gin;
reindex (verbose) index ix_recipes_ingredients_original_text_normalized_gin;
SQL
```
PASS: `version()` says `PostgreSQL 18.7`, then four `INFO:  index "..." was reindexed` and four `REINDEX` lines. An `ERROR` stops the
script at that statement (`ON_ERROR_STOP`); the old index stays in place, nothing is half-built. Verification is 4.1b. If the operator
prefers not to run it, skip 3.3 and 4.1b and record that the four GIN indexes were left as built under 18.6.

### Stage 2 - authentik-pg (only after stage 1 and 4.1b passed)

**3.4 Snapshot, edit, commit, push.** Check the clock first (2.10: between :20 and :10).

```bash
bash "$W/pg187.sh" snap authentik              # PASS: SNAP OK authentik: tables=230 rows=<about 670000> ... max_connections=500 ... django_migrations_max_id=<n>
kubectl get pods -n kube-system -l app.kubernetes.io/name=authentik -o custom-columns='NAME:.metadata.name,RESTARTS:.status.containerStatuses[0].restartCount' --no-headers | tee "$W/authentik.clients.pre"
date -u +%FT%TZ | tee "$W/authentik.t0"
sed -i '' 's|image: postgres:18\.6-bookworm$|image: postgres:18.7-bookworm|' kubernetes/apps/kube-system/authentik/app/pg-deployment.yaml
git diff --stat -- kubernetes/apps/kube-system/authentik/app/pg-deployment.yaml   # PASS: 1 file changed, 1 insertion(+), 1 deletion(-)
printf 'fix(container): update authentik-pg postgres ( 18.6-bookworm -> 18.7-bookworm )\n\nPlan postgres-fleet-18.7-bookworm, stage 2. Same major, bug-fix release; Recreate restart of deployment/authentik-pg.\nDelivers one hunk of Renovate #504, which is not merged as a whole.\n' > "$W/msg2.txt"
git commit --only kubernetes/apps/kube-system/authentik/app/pg-deployment.yaml -F "$W/msg2.txt"
git log -1 --format=%s        # PASS: fix(container): update authentik-pg postgres ( 18.6-bookworm -> 18.7-bookworm )
git show --stat HEAD          # PASS: exactly one file
git push origin main
```
PASS for the client list: six lines (3 `authentik-server-*`, 3 `authentik-worker-*`). The diff is the same single line as in 3.1 (line 31
of this file).

**3.5 Wait for the roll, run the gate.**

```bash
kubectl get pod -n kube-system -l app=authentik-pg -o wide     # repeat until ONE pod, READY 1/1, AGE in seconds
kubectl get pod -n kube-system -l app=authentik-pg -o jsonpath='{.items[0].status.containerStatuses[0].state.running.startedAt}{"\n"}' | tee "$W/authentik.t1"
bash "$W/pg187.sh" verify authentik "$TARGET"                  # PASS: last line STAGE GATE PASS [authentik]
```
Same abort criteria as 3.2, with a shorter fuse because this is the identity plane: **no Ready pod 6 minutes after the push, or
`STAGE GATE FAIL` on G1 to G7: go to 5.1 at once.** A G8 failure alone (database healthy, clients not back) is 5.2, not a revert.

**3.6 Close-out (after section 4 passed).** Delete the silence, update the one doc line that names the tag, retire the plan file.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-alertmanager 9093:9093 >/dev/null 2>&1 & AMPF=$!; sleep 2
curl -s -X DELETE "localhost:9093/api/v2/silence/$(python3 -c "import json,sys;print(json.load(open(sys.argv[1]))['silenceID'])" "$W/silence.json")"; kill $AMPF 2>/dev/null
grep -n '18.6-bookworm' docs/sops/authentik.md      # one line (the "Core database" row): change the tag to 18.7-bookworm in the close-out commit
```
Per `runbooks/maintenance/plans/README.md`, delete this plan file in the commit that records the execution. Leave #504 open: Renovate
rebases it and the two bookworm hunks disappear from it.

## 4. Verification

**4.1 Per-stage gate** (`bash "$W/pg187.sh" verify <inst> "$TARGET"`, run in 3.2 and 3.5). What each gate proves and what its failure prints:

| gate | asserts | failure prints |
|---|---|---|
| G1 | one pod; its `imageID` contains the digest 2.3 resolved; container ready; `select version()` starts with `PostgreSQL 18.7 ` | `G1 imageID=... does not contain <hex>` (old generation still running, or a different build) / `G1 server version is 'PostgreSQL 18.6 ...'` |
| G2 | `pg_postmaster_start_time()` is later than the snapshot | `G2 postmaster start did not advance` (the pod never restarted) |
| G3 | the new pod's log has `database system was shut down at` and `ready to accept connections`, and has neither `automatic recovery in progress` nor a `collation version` warning | `G3 no '...shut down at' line`, `G3 crash recovery ran`, `G3 collation-version warning in log` |
| G4 | `/var/lib/postgresql` is the device `/dev/longhorn/<volume>` | `G4 /var/lib/postgresql is on 'overlay'` (data directory on the container layer: an empty new cluster) |
| G5 | per-table `count(*)` of every user table against the snapshot (below) | `BAD STATIC <table>: x -> y`, `BAD table set differs`, `BAD ... shrank` |
| G6 | recorded and actual collation version are both `2.36` for every database | `G6 collation drift: <db> <recorded> <actual>` |
| G7 | `max_connections`, `data_checksums`, `data_directory`, invalid-index count, extension list and the migration marker are identical to the snapshot; `max_connections` is 500 (authentik) or 100 (mealie) | `G7 invariants changed: ...`, `G7 max_connections is not 500` |
| G8 | at least one client backend on the application database and its `xact_commit` grows within 10 minutes (read from database `postgres`, so the gate's own session does not count) | `G8 application not back on <db> after 600s` |

Each gate was seen to fail on purpose on 2026-11-13 (2.1), except G4 to G7, whose failure text comes from the script's own comparisons.
G3 reads the log from a **file**: piping a long log into `grep -q` under `pipefail` reports "absent" when grep exits early, which would
have passed the crash-recovery check on authentik-pg (190 kB log); that was observed and fixed while writing this plan.

CONTENTS ASSERTION: both databases still hold their data, per table - measured by G5 (`SELECT count(*)` over every user table via `query_to_xml`), compared to the `snap` taken minutes earlier in 3.1 / 3.4. The table set must be identical (70 tables for mealie, 230 for authentik); the STATIC tables must match exactly (mealie: `recipes` 185, `recipes_ingredients` 2427, `recipe_instructions` 1091, `ingredient_foods` 3141, `users` 2, `alembic_version` 1 and six more; authentik: `django_migrations` 777, `authentik_core_user` 19, `authentik_core_application` 21, `authentik_core_provider` 21, `authentik_flows_flow` 17, `authentik_outposts_outpost` 15, `authentik_policies_policybinding` 16 and ten more; 2026-11-13 values, the snapshot is the reference); every other table may not shrink by more than max(2, 10%), except authentik's task, session and channel tables, which the workers prune on their own. An empty schema recreated by a migration, or a data directory on the wrong mount, fails here with every STATIC table at 0 while the pod is Ready.

**4.1b Mealie GIN indexes after the rebuild (run after 3.3).**

```bash
kubectl exec -i -n office deploy/mealie-pg -- psql -U mealie -d mealie -At < "$W/gin.sql" | tee "$W/gin.post"
grep -c 'Bitmap Index Scan on ix_.*_gin' "$W/gin.post"                                                   # PASS: 4
diff <(grep '^gin ' "$W/gin.post" | sed 's/^gin //') <(grep '^seq ' "$W/gin.post" | sed 's/^seq //') && echo GIN-AGREES     # PASS: GIN-AGREES
diff <(grep '^seq ' "$W/gin.pre") <(grep '^seq ' "$W/gin.post") && echo TABLES-UNCHANGED                 # PASS: TABLES-UNCHANGED (or a difference of a recipe edited in between: explain it)
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -Atc "select c.relname||' '||c.relfilenode from pg_class c join pg_am am on am.oid=c.relam where am.amname='gin' order by 1" | tee "$W/gin.relfilenode.post"
comm -12 "$W/gin.relfilenode.pre" "$W/gin.relfilenode.post" | wc -l                                       # PASS: 0 (every one of the four indexes has a new relfilenode, i.e. was really rebuilt)
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -Atc "select count(*) from pg_index where not (indisvalid and indisready and indislive)"   # PASS: 0
```
CONTENTS ASSERTION: Mealie's trigram search indexes return what the tables hold - measured by the forced-GIN versus forced-sequential counts in `gin.post`, compared to each other and to `gin.pre`. What a failure prints: a `diff` line such as `< recipes.name 44` / `> recipes.name 46` (index misses rows), fewer than 4 plan lines (the planner did not use the GIN index, the comparison measured nothing), or a `comm` count above 0 (an index kept its old relfilenode: its REINDEX did not run).

**4.2 Clients are back.**

```bash
# Mealie (after stage 1)
MH=$(kubectl get httproute mealie -n office -o jsonpath='{.spec.hostnames[0]}')
curl -s -m 10 -o "$W/mealie.about" -w '%{http_code}\n' "https://$MH/api/app/about"; grep -c '"version"' "$W/mealie.about"     # PASS: 200 and 1
kubectl get deploy mealie -n office -o jsonpath='{.status.readyReplicas}{"\n"}'                                              # PASS: 1
kubectl get cronjob mealie-shopping-sync -n office -o jsonpath='{.status.lastSuccessfulTime}{"\n"}'                          # PASS: a time LATER than the one in $W/mealie.t1 (wait up to 6 min)
# Authentik (after stage 2)
AH=$(kubectl get httproute authentik-server -n kube-system -o jsonpath='{.spec.hostnames[0]}')
curl -s -m 10 -o /dev/null -w '%{http_code}\n' "https://$AH/-/health/ready/"                                                 # PASS: 200 (measured 200 on 2026-11-13; 503 or 000 = server pods not ready)
kubectl get deploy authentik-server authentik-worker -n kube-system -o jsonpath='{.items[*].status.readyReplicas}{"\n"}'    # PASS: 3 3
kubectl get pods -n kube-system -l app.kubernetes.io/name=authentik -o custom-columns='NAME:.metadata.name,RESTARTS:.status.containerStatuses[0].restartCount' --no-headers | diff "$W/authentik.clients.pre" - && echo CLIENTS-UNCHANGED
# PASS: CLIENTS-UNCHANGED (same six pods, same restart counts: the clients reconnected instead of crash-looping). A diff line shows which pod restarted or was replaced.
```
`/api/app/about` and `/-/health/ready/` are the floor (the first does not prove a database read). The database-side proof that each
application is really using its database again is G8.

**4.3 A real login (the auth row of the README's exemplar table). Needs the operator, or the operator's Chrome session.**
1. In a private browser window open `https://<authentik host>/` and log in with password and second factor. The user dashboard must list the applications.
2. Open one forward-auth-protected application (for example the sweep dashboard) and one OIDC application (for example Grafana) from a session that was NOT logged in before; both must complete the redirect and load.
3. Then prove the logins were written to the restarted database:

```bash
T1=$(cat "$W/authentik.t1")
kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d authentik -Atc "select action||' '||count(*) from authentik_events_event where created > '$T1' and action in ('login','authorize_application') group by action order by 1"
```
CONTENTS ASSERTION: a login performed after the restart is recorded in the live database - measured by the query above, compared to the pod start time in `authentik.t1`. PASS: a `login` line with a count of at least 1 and an `authorize_application` line with at least 1. What a failure prints: no rows at all (nobody logged in, or authentik is not writing events to this database), or only one of the two lines (the OIDC path was not exercised).

**4.4 Instruments and alerts** (`kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 2; ...; kill $PF`; all five metrics and all five rules were present on 2026-11-13).

CONTROL: metric kube_deployment_status_replicas_available - `{namespace="kube-system",deployment="authentik-pg"}` and `{namespace="office",deployment="mealie-pg"}` each read `1` after their stage; an EMPTY result is a FAIL (both series exist today and read 1).
CONTROL: metric kube_pod_container_status_restarts_total - the NEW pod of each database reads `0` ten minutes after its stage (the old pods' series, value 2, disappear with them); a crash-looping database counts up.
CONTROL: metric authentik_db_probe_last_success_timestamp_seconds - after the first `authentik-db-probe` run that follows stage 2 (the next :17), the value is LATER than the epoch of `authentik.t1`. A probe that cannot query the restarted database pushes nothing and the value stays older. If the window ends before :17, the window agent re-reads this once after :20 and records it.
CONTROL: metric authentik_audit_event_rows - after that same probe run, the value is at least the pre-change `authentik_events_event` count in `$W/authentik.tbl` (12,356 on 2026-11-13); a probe reading an empty table would push a small number.
CONTROL: metric kube_pod_status_ready - `{namespace="kube-system",pod=~"authentik-server-.*",condition="true"}` reads `1` for three pods.
CONTROL: alertname AuthentikPostgresDown - rule state `inactive` (not `pending`, not `firing`) 10 min after stage 2, read from `/api/v1/rules` (the silence in 2.7 does not alter rule state).
CONTROL: alertname AuthentikServerDown - rule state `inactive` 10 min after stage 2.
CONTROL: alertname AuthentikAuditFreshnessProbeStale - rule state `inactive` after the first probe run following stage 2.
CONTROL: alertname MealiePostgresNotReady - rule state `inactive` 10 min after stage 1.
CONTROL: alertname MealiePostgresCrashLooping - rule state `inactive` 15 min after stage 1.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 2
curl -s localhost:9090/api/v1/rules | python3 -c "
import sys, json
want = {'AuthentikPostgresDown','AuthentikServerDown','AuthentikAuditFreshnessProbeStale','MealiePostgresNotReady','MealiePostgresCrashLooping'}
seen = {r['name']: r['state'] for g in json.load(sys.stdin)['data']['groups'] for r in g['rules'] if r.get('name') in want}
for n in sorted(want): print(n, seen.get(n, 'MISSING'))
sys.exit(0 if len(seen) == 5 and set(seen.values()) == {'inactive'} else 1)"; echo "rc=$?"
for q in 'kube_deployment_status_replicas_available{deployment=~"authentik-pg|mealie-pg"}' 'kube_pod_container_status_restarts_total{pod=~"authentik-pg-.*|mealie-pg-.*"}' 'authentik_db_probe_last_success_timestamp_seconds' 'authentik_audit_event_rows'; do
  echo "## $q"; curl -s --data-urlencode "query=$q" localhost:9090/api/v1/query | python3 -c "
import sys, json
r = json.load(sys.stdin)['data']['result']
print('EMPTY (FAIL)' if not r else '\n'.join(str({k: v for k, v in x['metric'].items() if k in ('deployment','pod','namespace')}) + ' ' + x['value'][1] for x in r))"
done; kill $PF 2>/dev/null
```
PASS: five `<rule> inactive` lines and `rc=0` (a rule that is absent prints `MISSING` and exits 1, so a renamed rule cannot pass as
"not firing"); no `EMPTY (FAIL)` line; values as stated in the CONTROL lines.

**4.5 End state.**

```bash
kubectl get deploy authentik-pg -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'   # PASS: postgres:18.7-bookworm
kubectl get deploy mealie-pg -n office -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'           # PASS: postgres:18.7-bookworm
flux get ks -A | awk 'NR==1 || $5 != "True"'                                                                  # PASS: header only
kubectl get volumes.longhorn.io authentik-pg-data mealie-pg-data -n storage -o jsonpath='{.items[*].status.robustness}{"\n"}'   # PASS: healthy healthy
```
The next 23:00Z Longhorn backup is the first one taken on 18.7. Check it the morning after with
`python3 runbooks/longhorn-backup-age.py authentik-pg-data mealie-pg-data --max-hours 12` (PASS: two FRESH lines).

**4.6 Clean up the Mac.** `rm -rf "$W"` once 4.5 passed and at least one post-change Longhorn backup is FRESH (the dumps hold password
hashes). Until then keep it: it is the rollback floor.

## 5. Rollback

**5.1 A stage fails its gate, or the pod does not come up: revert that stage's commit.** PostgreSQL minor releases do not change the
on-disk format and are compatible in both directions within a major, so 18.6 starts on a data directory that 18.7 has run on.

```bash
git revert --no-edit <sha of the stage commit>      # one file, one line back to postgres:18.6-bookworm
git log -1 --format=%s                              # PASS: Revert "fix(container): update <name> postgres ( 18.6-bookworm -> 18.7-bookworm )"
git show --stat HEAD                                # PASS: exactly one file
git push origin main
kubectl get pod -n <ns> -l app=<name> -o wide       # repeat until ONE pod, READY 1/1
kubectl exec -n <ns> deploy/<name> -- psql -U <role> -d postgres -Atc 'select version()'     # PASS: PostgreSQL 18.6 ...
OLD=$(awk '$1=="18.6-bookworm"{sub("sha256:","",$2); print $2}' "$W/target-digest.txt")
bash "$W/pg187.sh" verify <inst> "$OLD" 18.6
```
`<ns>/<name>/<role>/<inst>` are `office/mealie-pg/mealie/mealie` or `kube-system/authentik-pg/authentik/authentik`. The last line re-runs
the same gate against the pre-change snapshot with the 18.6 expectations; PASS is `STAGE GATE PASS`. One expected difference: G1's digest. The node may still hold the older build
of the tag (`7d2695c3...`, `imagePullPolicy: IfNotPresent`) instead of today's `f1ea2a1a...`; a G1 digest mismatch **with** `PostgreSQL 18.6`
in the version line is acceptable on a rollback, every other gate must pass. Then run 4.2 (and 4.3 for authentik).
A reverted stage 1 does not need the REINDEX undone: an index rebuilt by 18.7 is an ordinary index to 18.6.
If stage 1 was reverted, do not run stage 2. If stage 2 was reverted, stage 1 may stay on 18.7 (the two databases are independent).

**5.2 The database is healthy on 18.7 but its clients did not come back (G8 or 4.2 fails, G1 to G7 pass).** Reverting the database does
not help. First give the clients the time their own retry needs (authentik-server readiness is polled every 10 s). If they are still
down after 5 minutes, this is an application incident: capture `kubectl logs -n kube-system deploy/authentik-server --tail=100`
(or `-n office deploy/mealie`), and hand it to the operator with the recommendation to restart that client Deployment. A client restart
is a cluster mutation outside this plan: it needs the operator's word and goes through cberg-agent.

**5.3 A data fault (STATIC table counts wrong, tables missing, or the server refuses to start on the volume under BOTH versions).** This
change cannot produce it by design, so treat it as an incident, not as a rollback step: **stop, do not retry, do not delete or recreate
anything.** In particular no PVC or PV is deleted (CLAUDE.md "Storage Safety"; both PVs are `Retain`, their `volumeHandle` is immutable,
and the volume still holds the evidence). Hand the operator these three assets and let them choose:
1. the logical dump from 2.6, `$W/<inst>.sql` (minutes old, trailer-checked): restore target is a NEW empty database server, never the damaged one;
2. the Longhorn backup named in the 2.5 table, proven to boot on 18.7, restored into a NEW volume per `docs/sops/backup.md` section "Restore from Backup";
3. the untouched damaged volume, for diagnosis.
For authentik, `docs/sops/authentik.md` applies: only `authentik-pg-data` backups hold current data; the backups of the retired 17.11
StatefulSet must never be used.

## 6. Interference notes

**6.1 What the window agent must keep out of the slot.** Everything in `conflicts_with`, for the reasons written there. Two items cannot
be listed because they have no plan file: a merge of Renovate #504 itself (it would restart seven databases at once and void every
premise here), and any Step-0 safe-update that touches `kube-system/authentik` or `office/mealie` between the stages. Step 0 runs first
as always; start this plan only after its health gate has settled. Do not start during a sweep, during the 23:00Z Longhorn backup, or
while another restore proof is running.

**6.2 Sibling `postgres-fleet-18.7-alpine` (the two authentik CronJobs).** Independent change: those Jobs are `psql` clients of
`authentik-pg`, and an 18.7 client against an 18.6 server (or the reverse) is fine, so neither plan depends on the other and neither is
listed in the other's `conflicts_with`. **They may share a window and it is the economical choice** (both reconcile the same
`kube-system/authentik` Kustomization), in this order: **this plan first, the alpine plan after 4.4 passed.** Reason: `authentik-db-probe`
is one of this plan's instruments, and changing the instrument's image before the measurement would make a failed probe ambiguous. The
alpine plan's own premise `authentik-pg-ready` already stops it while this database is down, and its section 4 runs the probe by hand,
which serves as the probe evidence 4.4 otherwise waits for until :17. If this plan aborts and leaves authentik-pg unhealthy, the alpine
plan does not start.

**6.3 `postgres-digest-refresh-2026-11` (vetted, sun-attended:2026-12-20).** No shared database: that plan explicitly leaves
`authentik-pg` and `mealie-pg` alone. It conflicts because it edits two CronJobs in the same authentik Kustomization, restarts databases
in namespace office, and uses the same restore-proof tool. Separately, and not this plan's to fix: Renovate #504 now proposes
`18.7-alpine` for the same lines that plan moves to a newer `18.6-alpine` digest, so its alpine half is being overtaken by upstream.

**6.4 Reciprocal `conflicts_with` entries are owed.** The scheduler honours only the declared field and `--validate` does not check
reciprocity. This planner writes one file, so the fifteen plans listed above do not yet name `postgres-fleet-18.7-bookworm`; add the
reciprocal line to each when this plan is vetted.

**6.5 Autonomy.** The facts (`capability_change: false`, `rollback_class: git-revert`, no reboot) are declared truthfully. The plan
restricts itself with `autonomy_override: human-gated` for three reasons that are not about downtime: the operator's deny rule on
authentik asks for an attended window, the login gate needs credentials, and 3.3 writes inside a database. If the operator wants
`mealie-pg` to move unattended in future patch releases, the clean way is to split the group (mealie-pg alone has no deny rule, no login
gate, and would only need the REINDEX question answered once), not to lift the override here.

**6.6 Repo corrections found while planning (not fixed here).**
1. `runbooks/auto-update.py` scores `postgres 18.6 -> 18.7` as `update_type=major`. For PostgreSQL the second number is the bug-fix
   level; the hold is right, the label is not, and it makes every PostgreSQL patch look like a major migration.
2. `coverage.py` reports a fleet group under ONE member's deny reason. `mealie-pg` (office) is shown as held by the `*authentik*` rule,
   which does not match it and whose reasoning (chart and initContainer pins) does not concern a database image at all.
3. The gate script in `postgres-digest-refresh-2026-11` (`pgdr.sh`, G3) pipes the pod log into `grep -q` under `set -o pipefail`. On a
   long log, grep's early exit fails the pipeline, which that script reads as "pattern absent": its crash-recovery check can pass on a
   pod that did run crash recovery. Observed here on authentik-pg and fixed in this plan's script by grepping a file. That plan restarts
   the shared server, whose log is the longest of all; it needs the same fix before its window.
4. `runbooks/backup-restore-proof.py` defaults `--pgdata` to `/var/lib/postgresql/data/pgdata`, which matches none of the postgres:18
   image-default layouts (`18/docker`). The flag is passed explicitly in 2.5; a wrong default fails as "postgres never became ready",
   which reads like a bad backup.
5. Both database pods ran crash recovery twice on 2026-11-12 (node `k8s-nuc14-03`). No finding for that event was found under
   `authentik-pg` or `mealie-pg`; it should be traced by the sweep, independent of this plan.
6. `docs/sops/authentik.md` (Core database row) names the tag `18.6-bookworm`; 3.6 updates it.
