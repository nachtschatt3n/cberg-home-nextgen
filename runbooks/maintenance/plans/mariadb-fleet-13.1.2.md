---
plan_id: mariadb-fleet-13.1.2
component: mariadb                     # coverage group mariadb-fleet-13.1.2: every MariaDB 13.x consumer moved to one target (5 members, 3 legs)
pr: 638                                # paperless-db server 13.0.2 -> 13.1.2. Sibling PR #637 = the 3 dump-client CronJobs. The Bitnami digest has NO PR (Renovate cannot see a digest-only pin).
kind: image
current: "13.0.2 (paperless-db server + 3 db-dump client images); 13.1.1 (databases/mariadb, Bitnami digest 354e5aec...)"
target: "13.1.2"
update_type: minor                     # 13.0 -> 13.1 is a new rolling series for paperless-db; databases/mariadb is a 13.1.1 -> 13.1.2 patch
risk: high                             # leg C is a ONE-WAY datadir conversion (MARIADB_AUTO_UPGRADE=1) on the household document library; no abort point once the image starts
est_duration_min: 80                   # pre-checks 10 | leg A dump clients 12 | leg B databases/mariadb 20 | leg C paperless-db 33 | close-out 5. Legs are independent stop points.
needs_reboot: false
touches:
  namespaces: [databases, office, backup, my-software-showcase]   # backup = the Flux Kustomizations db-dumps-databases / db-dumps-office; my-software-showcase = tenants of databases/mariadb (may restart once during the bounce)
  resources:
    - statefulset/databases/mariadb                    # leg B: image digest roll (bitnami chart 28.1.6, values only)
    - helmrelease/databases/mariadb                    # leg B: one digest line + its comment
    - pvc/databases/mariadb-data-5g                    # leg B: datadir, patch-level (13.1.1 -> 13.1.2), Retain
    - deployment/office/paperless-db                   # leg C: image bump, datadir converted IN PLACE (one-way)
    - pvc/office/paperless-db-data                     # leg C: Retain, longhorn-static
    - deployment/office/paperless-ngx                  # leg C: quiesced (scale 0) for the DB roll
    - kustomization/office/paperless-ngx               # leg C: suspended during the quiesce
    - helmrelease/office/paperless-ngx                 # leg C: suspended during the quiesce (no edit)
    - cronjob/databases/db-dump-mariadb                # leg A: client image only
    - cronjob/office/db-dump-nextcloud-mariadb         # leg A: client image only; its SERVER (nextcloud-mariadb 11.8.3) is NOT changed
    - cronjob/office/db-dump-paperless-db              # leg A: client image only
    - kustomization/backup/db-dumps-databases
    - kustomization/backup/db-dumps-office
    - deployment/databases/phpmyadmin                  # client of databases/mariadb, read-only observation
  shared:
    - monitoring                       # section 4 reads Prometheus; the dump Jobs feed the DbDump* alerts
    - cifs-db-dumps                    # NAS backups share (directory db-dumps); three manual Jobs write to it
    - mariadb-databases-tenants        # databases/mariadb serves 3 showcase PHP/Rails tenants + phpMyAdmin; a bounce is a short outage for them
depends_on: []
conflicts_with:
  - paperless-ngx-fleet-3.5.0          # draft: touches deployment/paperless-db (migrations) and suspends the same paperless-ngx Kustomization/HelmRelease; its gates need a live, writable paperless-db that leg C removes. Never the same slot, either order.
  - nextcloud-12.0.2                   # draft: alternative path for the nextcloud MariaDB (Part B converts the nextcloud datadir); leg A edits the dump of that same DB and verification reads its dump metric
  - bitnamilegacy-exit-nextcloud-db    # blocked: replaces nextcloud-mariadb; leg A changes the CronJob that dumps it (cronjob-nextcloud-mariadb.yaml), and both are backup-restore class
  - kube-prometheus-stack-93.3.0       # draft, exclusive: restarts Prometheus, the instrument every gate in section 4 reads
  - longhorn-1.13.0                    # vetted, exclusive: engine work under mariadb-data-5g and paperless-db-data while this plan snapshots and rolls them
  - postgres-fleet-19.0                # draft: edits the same db-dumps Kustomizations/CronJob family and reads the same Pushgateway series
  - postgres-fleet-18.7-alpine         # vetted: same db-dumps surface as above
  - postgres-fleet-18.7-bookworm       # draft: same db-dumps surface as above
exclusive: false
security_ref: F-8b45a23d               # image mariadb:13.0.2 finding on the sweep DB; detail stays there. Post-window: rescan must show this finding closed (a zero is publishable).
capability_change: false               # same engine family, same service, same behaviour for our schemas: charset pins are explicit (paperless args, bitnami old_mode). No feature, route, permission or exposure change.
rollback_class: backup-restore         # leg C is forward-only; legs A and B revert by git (leg B patch-level, see section 5 for the honest limit)
backup_gate: "per-leg logical dump taken in-window with --default-character-set=utf8mb4 and proven by a fail-closed script (trailer, CREATE TABLE floor vs measured baseline, named table present, size floor, 4-byte positive control for paperless) PLUS a Longhorn snapshot readyToUse on the same volume; both are section 3 steps that exit non-zero before any image changes"
finding_refs: [F-8b45a23d, F-c537e5d5, F-300aef18, F-08042915, F-ce55f7fd]   # F-8b45a23d security (13.0.2 image); F-c537e5d5 paperless-db 13.0.2->13.1.2; F-300aef18 / F-08042915 / F-ce55f7fd = db-dump-paperless-db / -nextcloud-mariadb / -mariadb client images. Listed via policy-cli finding list --grep mariadb on 2026-12-01.
review: ready-for-go@2026-12-01   # plan-reviewer 2026-12-01 (independent reviewer, premises re-run live)
status: vetted
window: "now:2026-12-01"   # ON-DEMAND NOW run 2026-12-01 (run-now.py stamp; was None)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/mariadb-major-upgrade.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn.md
  - docs/sops/paperless.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-01"
premises:
  - id: paperless-db-on-13.0.2
    why: Leg C is 13.0.2 -> 13.1.2. If the image already moved, the dump baseline, rollback target and this leg are wrong. Measured 2026-12-01.
    run: kubectl get deploy paperless-db -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "mariadb:13.0.2"
  - id: auto-upgrade-is-armed
    why: The most load-bearing fact of leg C. MARIADB_AUTO_UPGRADE=1 means the 13.1.2 container converts the datadir on its FIRST start with no look-first step. Anything but "1" inverts the failure to a new binary over old-format system tables. Measured 2026-12-01 "1".
    run: kubectl get deploy paperless-db -n office -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="MARIADB_AUTO_UPGRADE")].value}'
    expect_exact: "1"
  - id: paperless-charset-pin-intact
    why: The utf8mb4 server pin is what keeps 13.1's new meaning of the utf8 alias irrelevant to paperless, and what prevents a repeat of the OperationalError 1366 history. If it is gone, stop.
    run: kubectl get deploy paperless-db -n office -o jsonpath='{.spec.template.spec.containers[0].args}'
    expect_contains: "utf8mb4_general_ci"
  - id: dump-clients-on-13.0.2
    why: Leg A edits exactly three CronJobs carrying the 13.0.2 digest. Any other count means the fleet moved (or a job was added) and the sed in section 3 must be re-read. Measured 2026-12-01 "3".
    run: kubectl get cronjob -A -o jsonpath='{range .items[*]}{.metadata.name}={.spec.jobTemplate.spec.template.spec.initContainers[0].image}{"\n"}{end}' | grep -c '^db-dump-.*=docker.io/library/mariadb:13.0.2@sha256:0e4bb0f3'
    expect_exact: "3"
  - id: bitnami-mariadb-on-13.1.1-digest
    why: Leg B replaces the digest 354e5aec... (MariaDB 13.1.1). If the live pod runs another digest, the plan's current-state assumption and its marker expectation are wrong. Measured 2026-12-01.
    run: kubectl get sts mariadb -n databases -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "sha256:354e5aec20455bce931a05fa791c51e4a45879015bee09591295c76fe88c037e"
  - id: bitnami-digest-in-git
    why: The leg B edit is a one-line digest replacement; it needs exactly one match in the manifest.
    run: grep -c 'sha256:354e5aec20455bce931a05fa791c51e4a45879015bee09591295c76fe88c037e' kubernetes/apps/databases/mariadb/app/helmrelease.yaml
    expect_exact: "1"
  - id: nextcloud-mariadb-server-out-of-scope
    why: The nextcloud MariaDB server stays on bitnamilegacy 11.8.3 (no newer legacy tag exists, archived registry; replacement is the blocked plan bitnamilegacy-exit-nextcloud-db). If it ever reads anything else, this plan's scope statement is stale.
    run: kubectl get sts nextcloud-mariadb -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "bitnamilegacy/mariadb:11.8.3"
  - id: db-dumps-kustomizations-ready
    why: Leg A is delivered by db-dumps-databases and db-dumps-office; both must be Ready before a commit lands in them.
    run: kubectl get kustomization -n backup db-dumps-databases db-dumps-office -o jsonpath='{range .items[*]}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
    expect_matches: '(?m)\A(True\s+True)\Z'
  - id: volumes-attached-healthy
    why: Both data volumes must be attached/healthy before a roll. Measured 2026-12-01 both attached/healthy.
    run: kubectl get volume -n storage paperless-db-data mariadb-data-5g -o jsonpath='{range .items[*]}{.status.state}/{.status.robustness}{"\n"}{end}'
    expect_matches: '(?m)\A(attached/healthy\s+attached/healthy)\Z'
  - id: no-leftover-m132-jobs
    why: Section 3 creates Jobs named *-m132; a leftover from an aborted run would be mistaken for this run's evidence.
    run: kubectl get jobs -A -o name | grep -c m132
    expect_exact: "0"
---

# MariaDB 13.1.2 across every 13.x consumer (3 legs; recommendation: run, attended)

## 1. Summary & why held

**What changes.** Every MariaDB 13.x member is moved to the 13.1.2 build:

| Leg | Object | Now | Target | Delivered by |
|---|---|---|---|---|
| A | CronJobs `databases/db-dump-mariadb`, `office/db-dump-nextcloud-mariadb`, `office/db-dump-paperless-db` (initContainer `dump`, the `mariadb-dump` CLIENT) | `docker.io/library/mariadb:13.0.2@sha256:0e4bb0f3...` | `docker.io/library/mariadb:13.1.2@sha256:b7738e01f283ab4d79d96777a587bb8dc2ad057554a11231e7c8d363a5892e6d` | PR #637 content, three one-line edits |
| B | `statefulset/databases/mariadb` (Bitnami chart 28.1.6, image by digest) | digest `354e5aec...` = 13.1.1 (built 2026-09-30) | digest `fc2433a4a070678e0806ccde650a03a481375fc82c57c13bb6da4b5dbc789f59` = 13.1.2 (label `org.opencontainers.image.version=13.1.2`, built 2026-11-29) | one digest line, no PR exists |
| C | `deployment/office/paperless-db` (official image, plain Deployment, `strategy: Recreate`) | `mariadb:13.0.2` | `mariadb:13.1.2` | PR #638 content, one-line edit |

**Not in scope, on purpose.** `office/nextcloud-mariadb` (server) is `bitnamilegacy/mariadb:11.8.3`. That registry is archived and has no
13.x; the server moves only through the blocked plan `bitnamilegacy-exit-nextcloud-db`. Only its dump CLIENT (leg A) changes here. The
Bitnami chart bump 28.1.6 -> 28.1.10 (PR #613, finding F-b44b0d1e) is a separate change: 28.1.9 was merged and reverted on 2026-11-2x
(`d89e55433`, no reason recorded in the commit); do not fold it in.

**Why held (not auto-safe).** `runbooks/auto-update-policy.yaml` denies `*mariadb*` ("mariadb-upgrade is never run by the entrypoint; a
rebuilt binary can leave old-format system tables"), and the SOP `docs/sops/mariadb-major-upgrade.md` documents the two silent failure
modes: (1) the Bitnami entrypoint calls the non-existent `mariadb_upgrade` and logs "already upgraded" on EVERY start; (2)
`mariadb-upgrade` over TLS/TCP loopback resets mid-run. The official image used by paperless-db runs the upgrade only because
`MARIADB_AUTO_UPGRADE=1` is set, which also makes leg C irreversible from the first second.

**Why do it.** 13.0 is a rolling series whose community support ends 2026-12-31 (recorded in the executed plan `paperless-db-13.0.2`);
upstream ships no patches on 13.0, so staying patched means moving to 13.1. The sweep also carries a security finding on the 13.0.2
image (`security_ref`); the 13.1.2 tag is the newer upstream tag that finding names.

**Upstream evidence (MariaDB 13.1.2 release notes, fetched 2026-12-01).** 13.1.2 is "Stable (GA)", dated 2026-11-23; 13.1 is a rolling
release that evolves from 13.0. The notes list no changes to `mysql` schema tables. Behaviour changes that matter here, each handled:

- "`utf8` now means `utf8mb4`; the default `old_mode` no longer includes `UTF8_IS_UTF8MB3`." Handled: databases/mariadb pins
  `old_mode=UTF8_IS_UTF8MB3` explicitly in its `[mysqld]` block and is ALREADY on 13.1.1 (live `@@old_mode` = `UTF8_IS_UTF8MB3`, measured
  2026-12-01); paperless-db pins `--character-set-server=utf8mb4` / `utf8mb4_general_ci`, all 75 paperless tables are utf8mb4 (measured). The
  CHANGE is observable on paperless-db: its `@@old_mode` reads `UTF8_IS_UTF8MB3` today and will not after leg C. That is expected, not a failure; the
  gate is the collation and 4-byte assertions, not `@@old_mode`.
- "`mariadb-dump`: generated column values are no longer dumped (written as `DEFAULT`); pre-5.7 version comments are no longer written;
  `SHOW CREATE DATABASE` output changed." Handled: leg A's clients dump with `--single-transaction --routines --events --triggers --hex-blob
  --default-character-set=utf8mb4` (`base/db-dump.sh`, pinned charset). Generated columns on all three servers: 0 (measured:
  `count(*) from information_schema.columns where extra like '%GENERATED%'` = 0 on mariadb, nextcloud-mariadb and paperless-db, 2026-12-01).
- "A `DENY` is removed only by `REVOKE DENY`." No `DENY` in use; the `_users` dump uses `--system=users`.

**Gotchas that shaped the steps.**

1. Leg B's SOP trap is live: the Bitnami `mariadb_upgrade_info` marker must read 13.1.2 after the roll (it reads `13.1.1-MariaDB` now; binary
   `13.1.1-MariaDB`). A patch roll leaves the marker stale exactly like a major would, and `Ready=True` + `SELECT VERSION()` hide it.
2. Leg C has NO abort point. The only floors are the dump (section 3.C2) and the Longhorn snapshot (3.C3).
3. Repo correction found while investigating (not part of this plan): the `nextcloud-mariadb` datadir marker reads **11.3.2-MariaDB** under
   an **11.8.3** binary (`kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- cat /bitnami/mariadb/data/mariadb_upgrade_info`, 2026-12-01).
   That is the SOP's failure mode 1 already happened once on that server: its system tables were never upgraded. Any future work on that DB
   (`bitnamilegacy-exit-nextcloud-db`, `nextcloud-12.0.2`) should run `mariadb-upgrade --protocol=socket --skip-ssl` first or at least know it.
4. `databases/mariadb` is a StatefulSet (`RollingUpdate`), immune to the Longhorn Multi-Attach trap; `paperless-db` is `Recreate`, correct for an RWO PVC.
5. Dump retention: each manual leg-A Job consumes one retention slot per database (the script prunes the oldest). Harmless, but do not run
   the Jobs more than the steps say.

## 2. Pre-checks

Run `.venv/bin/python3 runbooks/plan-premises.py mariadb-fleet-13.1.2 --require-premises` first (fails closed). The gates below cover what a
premise may not do (`exec`, `curl`, `date`). All run on the Mac (zsh). A non-zero exit means STOP before section 3.

```bash
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
kubectl get pods -n databases -l app.kubernetes.io/name=mariadb       # 1/1 Running
kubectl get pods -n office -l app=paperless-db                         # 1/1 Running
```

```bash
set -euo pipefail
cd /Users/mu/code/cberg-home-nextgen

# --- Gate 1: both volumes have a Longhorn backup < 26h (reads the Backup CRs; rc 1 = STALE, 2 = lookup error) ---
python3 runbooks/longhorn-backup-age.py mariadb-data-5g   --max-hours 26 || { echo "ABORT: mariadb-data-5g backup stale"; exit 1; }
python3 runbooks/longhorn-backup-age.py paperless-db-data --max-hours 26 || { echo "ABORT: paperless-db-data backup stale"; exit 1; }
# Dry-run 2026-12-01: "mariadb-data-5g 2.0h FRESH ... rc 0"; --max-hours 1 -> "STALE" rc 1.

# --- Gate 2: the three TARGET images are pullable (resolve before ANY roll; paperless-db is Recreate, an unpullable tag = no pod) ---
tok() { curl -s --max-time 20 "https://auth.docker.io/token?service=registry.docker.io&scope=repository:$1:pull" \
        | /usr/bin/python3 -c 'import sys,json
try:
    print(json.load(sys.stdin)["token"])
except Exception:
    pass' || true; }
dig() { curl -s --max-time 20 -D - -o /dev/null -H "Authorization: Bearer $1" \
        -H 'Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json' \
        "https://registry-1.docker.io/v2/$2/manifests/$3" | awk 'tolower($1)=="docker-content-digest:"{print $2}' | tr -d '\r'; }
T1=$(tok library/mariadb); T2=$(tok bitnami/mariadb)
[ -n "$T1" ] && [ -n "$T2" ] || { echo "ABORT: no registry token"; exit 1; }
D1=$(dig "$T1" library/mariadb 13.1.2)
D2=$(dig "$T1" library/mariadb sha256:b7738e01f283ab4d79d96777a587bb8dc2ad057554a11231e7c8d363a5892e6d)
D3=$(dig "$T2" bitnami/mariadb sha256:fc2433a4a070678e0806ccde650a03a481375fc82c57c13bb6da4b5dbc789f59)
echo "tag13.1.2=$D1 pinned=$D2 bitnami=$D3"
[ "$D1" = "sha256:b7738e01f283ab4d79d96777a587bb8dc2ad057554a11231e7c8d363a5892e6d" ] || { echo "ABORT: mariadb:13.1.2 tag no longer resolves to the pinned digest (re-pin from the new digest, re-read release notes)"; exit 1; }
[ "$D2" = "$D1" ] || { echo "ABORT: pinned digest not pullable"; exit 1; }
[ "$D3" = "sha256:fc2433a4a070678e0806ccde650a03a481375fc82c57c13bb6da4b5dbc789f59" ] || { echo "ABORT: bitnami digest not pullable"; exit 1; }
# Dry-run 2026-12-01: all three resolved to the expected digests. Negative control: an unknown tag returns an empty digest and fails
# the string compare. LIMIT: proves the registry resolves from the Mac, not that the node's containerd can pull right now.

# --- Gate 3: the Bitnami digest really is 13.1.2 (digests are opaque; the label is the evidence) ---
M=$(curl -s --max-time 20 -H "Authorization: Bearer $T2" -H 'Accept: application/vnd.docker.distribution.manifest.list.v2+json' \
    https://registry-1.docker.io/v2/bitnami/mariadb/manifests/sha256:fc2433a4a070678e0806ccde650a03a481375fc82c57c13bb6da4b5dbc789f59 \
  | /usr/bin/python3 -c 'import sys,json
print([x["digest"] for x in json.load(sys.stdin)["manifests"] if x["platform"]["architecture"]=="amd64"][0])')
C=$(curl -s --max-time 20 -H "Authorization: Bearer $T2" -H 'Accept: application/vnd.docker.distribution.manifest.v2+json' \
    https://registry-1.docker.io/v2/bitnami/mariadb/manifests/$M | /usr/bin/python3 -c 'import sys,json;print(json.load(sys.stdin)["config"]["digest"])')
V=$(curl -sL --max-time 30 -H "Authorization: Bearer $T2" https://registry-1.docker.io/v2/bitnami/mariadb/blobs/$C \
  | /usr/bin/python3 -c 'import sys,json;print(json.load(sys.stdin)["config"]["Labels"].get("org.opencontainers.image.version",""))')
echo "bitnami digest version label=$V"
[ "$V" = "13.1.2" ] || { echo "ABORT: bitnami digest reports '$V', not 13.1.2"; exit 1; }
# Dry-run 2026-12-01 printed 13.1.2 (the `latest` tag resolved to this same digest that day; a later `latest` may differ,
# which is why the plan pins the digest and re-checks it here).

# --- Gate 4: measured BASELINES, written to files so section 4 compares to measurements, never to typed literals ---
mkdir -p ~/backups/mariadb-fleet && chmod 0700 ~/backups/mariadb-fleet
B=~/backups/mariadb-fleet
BPW=$(kubectl get secret mariadb -n databases -o jsonpath='{.data.mariadb-root-password}' | base64 -d)
kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e \
  "select table_schema, count(*) from information_schema.tables where table_schema not in ('information_schema','performance_schema','mysql','sys') group by 1 order by 1" > $B/bitnami-tables-pre.txt
BN=$(wc -l < $B/bitnami-tables-pre.txt | tr -d ' ')
[ "$BN" -ge 6 ] || { echo "ABORT: bitnami table baseline has $BN schemas, expected >= 6 (measured 2026-12-01: 6 user schemas, 212 tables)"; exit 1; }
for S in $(cut -f1 $B/bitnami-tables-pre.txt); do
  kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e \
   "select table_name from information_schema.tables where table_schema='$S' and table_type='BASE TABLE'" \
   | while read -r T; do printf '%s.%s %s\n' "$S" "$T" "$(kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e "select count(*) from \`$S\`.\`$T\`")"; done
done | sort > $B/bitnami-rows-pre.txt
NR=$(wc -l < $B/bitnami-rows-pre.txt | tr -d ' ')
[ "$NR" -ge 150 ] || { echo "ABORT: bitnami row-count baseline has $NR tables (measured table total 212 incl. views); the diff in section 4 would compare nothing"; exit 1; }
kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e "select count(*) from mysql.global_priv" > $B/bitnami-users-pre.txt
kubectl exec -n databases mariadb-0 -c mariadb -- cat /bitnami/mariadb/data/mariadb_upgrade_info > $B/bitnami-marker-pre.txt
[ "$(tr -d '[:space:]' < $B/bitnami-marker-pre.txt)" = "13.1.1-MariaDB" ] || { echo "ABORT: bitnami marker is $(cat $B/bitnami-marker-pre.txt), plan assumes 13.1.1-MariaDB"; exit 1; }
echo "bitnami baseline: schemas=$BN tables(base)=$NR users=$(cat $B/bitnami-users-pre.txt) marker=$(cat $B/bitnami-marker-pre.txt)"
# The empty-file control matters: if the exec fails mid-loop the file is short, NR < 150 aborts here, and section 4 never diffs two empty files
# (diff of two empty files is silent and exits 0 = a false green).

# --- Gate 5: dump-metric baseline: how many series each instance has today (section 4's freshness gate compares to this) ---
# Measured 2026-12-01: mariadb=9 series, nextcloud-mariadb=1, paperless-db=1. The gate script in section 4 recomputes it live.

# --- Gate 6: paperless-db collation, table count, canary, docs baseline (what a premise cannot exec) ---
PPW=$(kubectl get secret paperless-ngx-secret -n office -o jsonpath='{.data.mariadb-root-password}' | base64 -d)
PQ() { kubectl exec -n office deploy/paperless-db -- env MYSQL_PWD="$PPW" mariadb -uroot -N -B -e "$1"; }
NT=$(PQ "select count(*) from information_schema.tables where table_schema='paperless'" | tr -d '[:space:]')
NB=$(PQ "select count(*) from information_schema.tables where table_schema='paperless' and table_collation not like 'utf8mb4%'" | tr -d '[:space:]')
CAN=$(PQ "select count(*) from paperless.paperless_mail_processedmail where hex(subject) like '%F09F%'" | tr -d '[:space:]')
echo "paperless tables=$NT non-utf8mb4=$NB canary=$CAN (measured 2026-12-01: 75 / 0 / 2)"
[ -n "$NT" ] && [ -n "$NB" ] && [ -n "$CAN" ] || { echo "ABORT: empty query result, the gate could not measure"; exit 1; }
[ "$NT" -ge 70 ] || { echo "ABORT: only $NT paperless tables"; exit 1; }
[ "$NB" -eq 0 ]  || { echo "ABORT: $NB paperless tables are not utf8mb4: regression of the 2026-08-30 fix; fix that first"; exit 1; }
[ "$CAN" -gt 0 ] || { echo "ABORT: 4-byte canary baseline is 0, section 4's canary gate could not fail"; exit 1; }
```

**ABORT the whole plan if** any gate exits non-zero, or if a conflicting plan (frontmatter) is `scheduled` into the same window.
Operator-present is required for leg C (human-gated: `risk: high`, `backup-restore`, one-way).

## 3. Steps

Cluster writes are done by the window agent / cberg-agent. Manifest changes are GitOps. One commit per leg, so a revert is leg-scoped.
Shared worktree: always `git commit --only <paths> -F <msgfile>`, then `git log -1 --format=%s` and confirm the subject is yours before pushing.

### Leg A: dump clients to 13.1.2 (no server touched, runs first, doubles as the dump rehearsal)

**A1. Edit three CronJobs.** Dry-tested on a scratch copy on macOS (BSD sed) 2026-12-01; the diff line is exactly:

```diff
< image: docker.io/library/mariadb:13.0.2@sha256:0e4bb0f339feba125d1154fbacd36c16ec8518f52e44e1f82ecec7d6771caf39
> image: docker.io/library/mariadb:13.1.2@sha256:b7738e01f283ab4d79d96777a587bb8dc2ad057554a11231e7c8d363a5892e6d
```

```bash
cd /Users/mu/code/cberg-home-nextgen
git fetch origin main && git merge --ff-only origin/main
F="kubernetes/apps/backup/db-dumps/databases/cronjob-mariadb.yaml kubernetes/apps/backup/db-dumps/office/cronjob-nextcloud-mariadb.yaml kubernetes/apps/backup/db-dumps/office/cronjob-paperless-db.yaml"
for f in ${=F}; do
  sed -i '' 's|mariadb:13\.0\.2@sha256:0e4bb0f339feba125d1154fbacd36c16ec8518f52e44e1f82ecec7d6771caf39|mariadb:13.1.2@sha256:b7738e01f283ab4d79d96777a587bb8dc2ad057554a11231e7c8d363a5892e6d|' $f
done
git diff --stat -- ${=F}                      # 3 files, 1 line each
[ "$(grep -c 'mariadb:13.1.2@sha256:b7738e01' ${=F} | grep -c ':1$')" = "3" ] || { echo "ABORT: expected exactly one new pin in each of 3 files"; exit 1; }
git commit --only ${=F} -F /tmp/mariadb-fleet-legA.msg      # write the message file BEFORE this line, no CVE ids or counts in it
git log -1 --format=%s; git show --stat HEAD                # only the 3 CronJob files
git push origin main
```

**A2. Reconcile, then run each dump once by hand with the NEW client against the still-OLD servers** (this is the rehearsal AND the pre-change
logical rollback floor for the Bitnami server; the paperless floor in 3.C2 is taken separately):

```bash
flux reconcile kustomization db-dumps-databases -n backup --with-source
flux reconcile kustomization db-dumps-office    -n backup --with-source
[ "$(kubectl get cronjob -A -o jsonpath='{range .items[*]}{.metadata.name}={.spec.jobTemplate.spec.template.spec.initContainers[0].image}{"\n"}{end}' | grep -c '^db-dump-.*=docker.io/library/mariadb:13.1.2@sha256:b7738e01')" = "3" ] \
  || { echo "ABORT: the three CronJobs are not on 13.1.2 yet"; exit 1; }

T0=$(date +%s); echo "T0=$T0"      # keep this value; section 4 gate 1 needs it
kubectl create job --from=cronjob/db-dump-mariadb            db-dump-mariadb-m132            -n databases
kubectl create job --from=cronjob/db-dump-nextcloud-mariadb  db-dump-nextcloud-mariadb-m132 -n office
kubectl create job --from=cronjob/db-dump-paperless-db       db-dump-paperless-db-m132       -n office
kubectl wait --for=condition=complete job/db-dump-mariadb-m132 -n databases --timeout=300s
kubectl wait --for=condition=complete job/db-dump-nextcloud-mariadb-m132 -n office --timeout=300s
kubectl wait --for=condition=complete job/db-dump-paperless-db-m132 -n office --timeout=300s
```

**A3. Hold leg A's verdict (section 4.A) before leg B.** If any Job fails or section 4.A fails: `git revert` the leg A commit (section 5) and stop; no server has been touched.

### Leg B: databases/mariadb 13.1.1 -> 13.1.2 (Bitnami digest)

**B1. Logical dump of the instance, the rollback floor.** One fail-closed script; every assertion exits non-zero.

```bash
set -euo pipefail
B=~/backups/mariadb-fleet; mkdir -p $B && chmod 0700 $B
BPW=$(kubectl get secret mariadb -n databases -o jsonpath='{.data.mariadb-root-password}' | base64 -d)
DUMP=$B/mariadb-pre-13.1.2-$(date +%Y%m%d%H%M).sql
kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb-dump --default-character-set=utf8mb4 --single-transaction \
  --all-databases --routines --events --triggers --hex-blob -uroot > "$DUMP"
chmod 0600 "$DUMP"
tail -1 "$DUMP" | grep -q -- '-- Dump completed' || { echo "ABORT: dump incomplete (no trailer)"; exit 1; }
T=$(grep -c '^CREATE TABLE' "$DUMP" || true); echo "CREATE TABLE=$T"
BASE=$(awk '{s+=$2} END{print s+0}' $B/bitnami-tables-pre.txt)     # tables+views in user schemas, from gate 4
[ "$T" -ge "$((BASE - 20))" ] || { echo "ABORT: $T CREATE TABLE, user schemas alone hold up to $BASE objects"; exit 1; }
grep -qE '^CREATE TABLE `?[A-Za-z0-9_]+`?' "$DUMP" && grep -q '^CREATE DATABASE.*showcase_uzeit_de_prod' "$DUMP" || { echo "ABORT: largest tenant schema missing from the dump"; exit 1; }
S=$(wc -c < "$DUMP" | tr -d ' '); echo "bytes=$S"; [ "$S" -gt 200000 ] || { echo "ABORT: $S bytes is implausibly small"; exit 1; }
echo "GATE PASSED: $DUMP"
```

The dump carries `mysql.global_priv` password hashes: `0600` in a `0700` directory, never committed. Note `BASE-20` allows for views counted
by `information_schema.tables` but emitted as `CREATE VIEW`/`CREATE ALGORITHM`; the named-schema check is the part that cannot be met by a
partial dump. (Dry-test this block against a truncated copy before the window: a file cut to 500 KB must exit 1 at the trailer line.)

**B2. Longhorn snapshot (fast-path insurance; the DB keeps serving, so this is crash-consistent, which is why B1 is the real floor).**

```bash
kubectl apply -f - <<'EOF'
apiVersion: longhorn.io/v1beta2
kind: Snapshot
metadata:
  name: mariadb-data-5g-pre-13-1-2
  namespace: storage
spec:
  volume: mariadb-data-5g
  createSnapshot: true
EOF
kubectl -n storage wait --for=jsonpath='{.status.readyToUse}'=true snapshot.longhorn.io/mariadb-data-5g-pre-13-1-2 --timeout=120s
```

**B3. GitOps change.** One digest line plus its comment. Dry-tested 2026-12-01 on a scratch copy; the diff is exactly:

```diff
46c46
<     # pinned BY DIGEST. This digest is MariaDB 13.1.1 (built 2026-09-30).
---
>     # pinned BY DIGEST. This digest is MariaDB 13.1.2 (built 2026-11-29).
60c60
<       digest: "sha256:354e5aec20455bce931a05fa791c51e4a45879015bee09591295c76fe88c037e"
---
>       digest: "sha256:fc2433a4a070678e0806ccde650a03a481375fc82c57c13bb6da4b5dbc789f59"
```

```bash
cd /Users/mu/code/cberg-home-nextgen
H=kubernetes/apps/databases/mariadb/app/helmrelease.yaml
sed -i '' 's|sha256:354e5aec20455bce931a05fa791c51e4a45879015bee09591295c76fe88c037e|sha256:fc2433a4a070678e0806ccde650a03a481375fc82c57c13bb6da4b5dbc789f59|; s|This digest is MariaDB 13\.1\.1 (built 2026-09-30)|This digest is MariaDB 13.1.2 (built 2026-11-29)|' $H
git diff --stat -- $H       # 1 file, 2 lines
git commit --only $H -F /tmp/mariadb-fleet-legB.msg
git log -1 --format=%s; git show --stat HEAD; git push origin main
```

**B4. Reconcile Kustomization THEN HelmRelease** (SOP: a HelmRelease reconciled first upgrades with stale values and reports Ready):

```bash
flux reconcile kustomization mariadb -n databases --with-source
flux reconcile helmrelease mariadb -n databases
kubectl rollout status sts/mariadb -n databases --timeout=300s
```

**B5. Run the upgrade by hand (the entrypoint will not; SOP failure mode 1), over the socket with TLS off (failure mode 2):**

```bash
kubectl exec -n databases mariadb-0 -c mariadb -- sh -c 'mariadb-upgrade --protocol=socket --skip-ssl -uroot -p"$MARIADB_ROOT_PASSWORD"'
kubectl exec -n databases mariadb-0 -c mariadb -- cat /bitnami/mariadb/data/mariadb_upgrade_info     # expect 13.1.2-MariaDB
```

If the marker still reads 13.1.1 after a clean run, add `--force` once (the HelmRelease comment's own recipe) and re-read it.

**B6. Hold leg B's verdict (section 4.B) before leg C.**

### Leg C: paperless-db 13.0.2 -> 13.1.2 (one-way datadir conversion, operator present)

**C1. Quiesce the app.** `strategy: Recreate` destroys the working pod BEFORE the new image is pulled; gate 2 in section 2 (tag pullable) must have passed.

```bash
flux suspend kustomization paperless-ngx -n office
flux suspend helmrelease   paperless-ngx -n office
kubectl scale deploy/paperless-ngx -n office --replicas=0
kubectl wait --for=delete pod -l app.kubernetes.io/name=paperless-ngx -n office --timeout=120s
```

**C2. Logical dump, the ONLY rollback after C5.** (Structure proven by the executed plan `paperless-db-13.0.2` section 3.2; reproduced here so this plan
stands alone.)

```bash
set -euo pipefail
B=~/backups/paperless-db; mkdir -p $B && chmod 0700 $B
DUMP=$B/paperless-db-pre-13.1.2-$(date +%Y%m%d%H%M).sql
kubectl exec -n office deploy/paperless-db -- sh -c \
  'mariadb-dump --default-character-set=utf8mb4 --single-transaction --all-databases --routines --events -uroot -p"$MARIADB_ROOT_PASSWORD"' > "$DUMP"
chmod 0600 "$DUMP"
HC=$B/my-healthcheck.cnf.pre-13.1.2
kubectl exec -n office deploy/paperless-db -- cat /var/lib/mysql/.my-healthcheck.cnf > "$HC"; chmod 0600 "$HC"
grep -q '^user=healthcheck' "$HC" || { echo "ABORT: healthcheck cnf not captured"; exit 1; }
tail -1 "$DUMP" | grep -q -- '-- Dump completed' || { echo "ABORT: dump incomplete"; exit 1; }
NT=$(cat /tmp/paperless-db-tables-pre.txt)       # written by 3.C3a below; if absent, run 3.C3a first
T=$(grep -c 'CREATE TABLE' "$DUMP" || true); echo "CREATE TABLE=$T"
[ "$T" -ge "$NT" ] || { echo "ABORT: only $T CREATE TABLE, paperless alone has $NT"; exit 1; }
grep -qE '^CREATE TABLE `?documents_document`?[^a-zA-Z0-9_]' "$DUMP" || { echo "ABORT: documents_document missing, partial dump"; exit 1; }
S=$(wc -c < "$DUMP" | tr -d ' '); [ "$S" -gt 10000000 ] || { echo "ABORT: $S bytes, paperless dumps are tens of MB"; exit 1; }
FB(){ /usr/bin/python3 -c "import sys;print(sum(1 for l in open(sys.argv[1],'rb') if any(0xf0<=b<=0xf4 for b in l)))" "$1"; }
printf 'ascii\nemoji \xf0\x9f\x93\x84 here\n' > /tmp/ctl.txt
[ "$(FB /tmp/ctl.txt)" -eq 1 ] || { echo "ABORT: 4-byte checker broken (positive control failed)"; exit 1; }
[ "$(FB "$DUMP")" -gt 0 ]      || { echo "ABORT: dump lost 4-byte content, NOT a valid rollback"; exit 1; }
echo "GATE PASSED: $DUMP"
```

The `S` floor (10 MB) comes from the executed 13.0.2 plan (its dump was tens of MB for `--all-databases`); the nightly per-database dump is 5.9 MB compressed
(Prometheus `db_dump_size_bytes{dbinstance="paperless-db"}`, 2026-12-01), so re-derive the floor from this run's own uncompressed size in the
dry-run and lower it if this DB is genuinely smaller, rather than skipping the check. Never drop `--default-character-set=utf8mb4` (without it
4-byte data becomes `?`; the 2026-08-19 Nextcloud failure).

**C3a. Baselines (measured, not typed):**

```bash
set -euo pipefail
PPW=$(kubectl get secret paperless-ngx-secret -n office -o jsonpath='{.data.mariadb-root-password}' | base64 -d)
PQ() { kubectl exec -n office deploy/paperless-db -- env MYSQL_PWD="$PPW" mariadb -uroot -N -B -e "$1"; }
PQ "select count(*) from information_schema.tables where table_schema='paperless'" | tr -d '[:space:]' > /tmp/paperless-db-tables-pre.txt
kubectl exec -n office deploy/paperless-db -- env MYSQL_PWD="$PPW" sh -c '
  for t in $(mariadb -N -uroot -e "select table_name from information_schema.tables where table_schema=\"paperless\" and table_type=\"BASE TABLE\""); do
    echo "$t $(mariadb -N -uroot -e "select count(*) from paperless.\`$t\`")"; done' | sort > /tmp/paperless-db-counts-pre.txt
N=$(wc -l < /tmp/paperless-db-counts-pre.txt | tr -d ' '); echo "tables counted=$N"
[ "$N" -ge 70 ] || { echo "ABORT: baseline has $N rows (measured table total 75)"; exit 1; }
awk '$1=="documents_document"{print $2}' /tmp/paperless-db-counts-pre.txt > /tmp/paperless-db-docs-pre.txt
[ -s /tmp/paperless-db-docs-pre.txt ] && [ "$(cat /tmp/paperless-db-docs-pre.txt)" -gt 0 ] || { echo "ABORT: no documents_document baseline"; exit 1; }
PQ "select count(*) from paperless.paperless_mail_processedmail where hex(subject) like '%F09F%'" | tr -d '[:space:]' > /tmp/paperless-db-canary-pre.txt
[ "$(cat /tmp/paperless-db-canary-pre.txt)" -gt 0 ] || { echo "ABORT: canary baseline 0, the 4-byte gate could not fail"; exit 1; }
CHK=$(kubectl exec -n office deploy/paperless-db -- env MYSQL_PWD="$PPW" mariadb-check --protocol=socket --all-databases -uroot) || { echo "ABORT: mariadb-check exec failed"; exit 1; }
NOK=$(printf '%s\n' "$CHK" | grep -ciE '[[:space:]]ok$' || true)
[ "$NOK" -ge 70 ] || { echo "ABORT: only $NOK OK lines at baseline"; exit 1; }
printf '%s\n' "$CHK" | grep -ivE '[[:space:]]ok$' | grep -c . > /tmp/paperless-db-check-bad-pre.txt || true
echo "docs=$(cat /tmp/paperless-db-docs-pre.txt) canary=$(cat /tmp/paperless-db-canary-pre.txt) check-OK=$NOK"
```

Run 3.C3a BEFORE 3.C2 (C2 reads `/tmp/paperless-db-tables-pre.txt`); order on the day: C1, C3a, C2, C3b.

**C3b. Longhorn snapshot (the DB is idle, the app is at 0):**

```bash
kubectl apply -f - <<'EOF'
apiVersion: longhorn.io/v1beta2
kind: Snapshot
metadata:
  name: paperless-db-data-pre-13-1-2
  namespace: storage
spec:
  volume: paperless-db-data
  createSnapshot: true
EOF
kubectl -n storage wait --for=jsonpath='{.status.readyToUse}'=true snapshot.longhorn.io/paperless-db-data-pre-13-1-2 --timeout=120s
```

**C4. GitOps change** (one line; the header comment may keep "13.0.2" wording, leave it or update it in the same commit).
Dry-tested 2026-12-01 on a scratch copy: `41c41` `<         image: mariadb:13.0.2` -> `>         image: mariadb:13.1.2`.

```bash
cd /Users/mu/code/cberg-home-nextgen
D=kubernetes/apps/office/paperless-ngx/app/db-deployment.yaml
sed -i '' 's|^        image: mariadb:13\.0\.2$|        image: mariadb:13.1.2|' $D
git diff --stat -- $D       # 1 line
git commit --only $D -F /tmp/mariadb-fleet-legC.msg
git log -1 --format=%s; git show --stat HEAD; git push origin main
```

`MARIADB_AUTO_UPGRADE=1` is already in the manifest (do not remove it). Line 41 only: line 61's comment `13.0.2 binary` is prose and is not edited by this sed.

**C5. Roll the DB (point of no return) and WATCH the conversion:**

```bash
flux resume kustomization paperless-ngx -n office
flux reconcile kustomization paperless-ngx -n office --with-source
kubectl rollout status deploy/paperless-db -n office --timeout=300s
kubectl logs deploy/paperless-db -n office | grep -iE 'upgrade|phase|version' | head -40
# EXPECT a "Major version upgrade detected from 13.0.2-MariaDB to 13.1.2-MariaDB" line (or equivalent) followed by phases.
# "MariaDB upgrade not required" on the FIRST 13.1.2 start means the datadir was not converted: run by hand:
#   kubectl exec -n office deploy/paperless-db -- sh -c 'mariadb-upgrade --protocol=socket --skip-ssl -uroot -p"$MARIADB_ROOT_PASSWORD"'
```

Caveat on the log expectation: the official entrypoint may not call a 13.0 -> 13.1 move a "major" upgrade; the AUTHORITATIVE signal is the
marker in 4.C.1, not this log line.

**C6. Un-quiesce only after 4.C.1 to 4.C.4 pass:**

```bash
flux resume helmrelease paperless-ngx -n office
flux reconcile helmrelease paperless-ngx -n office
kubectl scale deploy/paperless-ngx -n office --replicas=1      # the reconcile does NOT restore replicas (no driftDetection)
kubectl rollout status deploy/paperless-ngx -n office --timeout=300s
```

### Cleanup (after section 4 passes everywhere)

```bash
kubectl delete job db-dump-mariadb-m132 -n databases
kubectl delete job db-dump-nextcloud-mariadb-m132 db-dump-paperless-db-m132 -n office
```

Keep the Longhorn snapshots `mariadb-data-5g-pre-13-1-2` and `paperless-db-data-pre-13-1-2` and the dumps under `~/backups` until the next
03:00-window-adjacent nightly Longhorn backup (23:00 UTC `daily-backup-all-volumes`) of each volume is `Completed` AND one natural 21:xx dump cycle has
passed on 13.1.2. Close the PRs (#637, #638) if Renovate has not auto-closed them, and run `finding close` for the version findings with the commit sha.

## 4. Verification

Each gate names the failure it can catch. Read instruments, not exit codes of the apply.

CONTROL: metric db_dump_last_success_timestamp_seconds, per-database series for dbinstance mariadb / nextcloud-mariadb / paperless-db; floor: every series newer than T0 and the series count unchanged from before.
CONTROL: metric db_dump_instance_last_run_ok, min() per instance must read 1.
CONTROL: metric db_dump_last_run_ok, count of series equal to 0 must read 0 per instance.
CONTROL: alertname DbDumpStale, not firing after the window (36 h threshold, so a broken new client surfaces here only the next day; the gates below catch it now).
CONTROL: alertname DbDumpRunFailed, not firing.
CONTROL: alertname DbDumpInstanceFailed, not firing.
CONTROL: alertname DbDumpJobFailed, not firing.

CONTENTS ASSERTION: every MariaDB dump produced by the 13.1.2 client is non-empty, validated and complete — measured by the Job's own `validate()` (`gzip -t` plus the `Dump completed` trailer, `base/db-dump.sh`) surfacing as `RESULT ok` with one `OK` line per database, and by `db_dump_size_bytes` per database within 0.8x-1.25x of the pre-window value, compared to the baseline captured in 4.A.1.
CONTENTS ASSERTION: databases/mariadb still holds the same data after 13.1.2 — measured by a per-table row-count diff against `bitnami-rows-pre.txt` (4.B.3).
CONTENTS ASSERTION: paperless-db still holds the same data and the 4-byte class survived — per-table row-count diff, collation count, and the F09F canary compared to the baselines measured in 3.C3a, never to literals (4.C.3, 4.C.4).

### 4.A Dump clients

```bash
# 4.A.1 each manual Job: all databases OK, RESULT ok, expected OK-line count
set -euo pipefail
chk() { L=$(kubectl logs "job/$1" -n "$2" -c dump); N=$(printf '%s\n' "$L" | grep -c ' OK   ' || true); R=$(printf '%s\n' "$L" | grep -c 'RESULT ok' || true); F=$(printf '%s\n' "$L" | grep -ciE 'FAIL|FATAL|suspect' || true)
  echo "$1 OK-lines=$N RESULT-ok=$R fail-lines=$F (expect OK-lines=$3)"
  [ "$R" -eq 1 ] && [ "$F" -eq 0 ] && [ "$N" -eq "$3" ] || { echo "ABORT: $1 not clean"; exit 1; }; }
chk db-dump-mariadb-m132 databases 9
chk db-dump-nextcloud-mariadb-m132 office 1
chk db-dump-paperless-db-m132 office 1
# CATCHES: a 13.1.2 client that cannot talk to the 11.8.3 / 13.0.2 / 13.1.1 servers (--skip-ssl, auth plugin, protocol), a validate() failure
# (truncated gzip, missing trailer), and the script's own "<50% of previous dump" quarantine (logs `suspect`, RESULT fail). Expected OK-lines
# measured 2026-12-01 from the last scheduled run: mariadb 9 (8 databases + _users), nextcloud 1, paperless 1.
```

```bash
# 4.A.2 Prometheus: fresh series for every instance (gate dry-tested 2026-12-01: T0=0 -> GATE-PASS rc 0; T0=now -> "ABORT ... only EMPTY newer than T0" rc 1)
set -euo pipefail
T0=<the value printed in A2>
sleep 60        # Pushgateway -> Prometheus scrape lag
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!
trap 'kill $PF 2>/dev/null || true' EXIT
sleep 3
q() { curl -s --max-time 20 http://localhost:19090/api/v1/query --data-urlencode "query=$1" | /usr/bin/python3 -c 'import sys,json
try:
    r=json.load(sys.stdin)["data"]["result"]; print(r[0]["value"][1] if r else "EMPTY")
except Exception:
    print("ERR")'; }
for I in mariadb nextcloud-mariadb paperless-db; do
  TOT=$(q "count(db_dump_last_success_timestamp_seconds{dbinstance=\"$I\"})")
  FRESH=$(q "count(db_dump_last_success_timestamp_seconds{dbinstance=\"$I\"} > $T0)")
  OK=$(q "min(db_dump_instance_last_run_ok{dbinstance=\"$I\"})")
  BAD=$(q "count(db_dump_last_run_ok{dbinstance=\"$I\"} == 0) or vector(0)")
  echo "$I series=$TOT fresh=$FRESH instance_ok=$OK failed_dbs=$BAD"
  case "$TOT" in EMPTY|ERR) echo "ABORT: no series for $I"; exit 1;; esac
  [ "$TOT" = "$FRESH" ] || { echo "ABORT: $I has $TOT series, only $FRESH newer than T0"; exit 1; }
  [ "$OK" = "1" ] && [ "$BAD" = "0" ] || { echo "ABORT: $I last run not ok"; exit 1; }
done
echo GATE-PASS
# CATCHES: a Job that "completed" without pushing metrics (series stay older than T0 -> FRESH=EMPTY -> abort), a lost database (TOT != FRESH), a
# failed run (OK != 1). Floor AND ceiling: TOT must be non-empty, so a vanished metric cannot read as success.
```

If 4.A fails: do not start leg B; `git revert` the leg A commit (section 5, leg A).

### 4.B databases/mariadb

```bash
# 4.B.1 binary AND marker agree on 13.1.2 (the SOP's failure mode 1: new VERSION(), stale marker, everything else green)
BPW=$(kubectl get secret mariadb -n databases -o jsonpath='{.data.mariadb-root-password}' | base64 -d)
V=$(kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e 'select version()' | tr -d '[:space:]')
M=$(kubectl exec -n databases mariadb-0 -c mariadb -- cat /bitnami/mariadb/data/mariadb_upgrade_info | tr -d '[:space:]')
echo "version=$V marker=$M"
case "$V" in 13.1.2-MariaDB*) ;; *) echo "ABORT: version $V"; exit 1;; esac
[ "$M" = "13.1.2-MariaDB" ] || { echo "ABORT: marker $M, binary $V: mariadb-upgrade did not run"; exit 1; }
# Also: the image really is the pinned digest (a stale ReplicaSet/pod would show the old one):
kubectl get pod mariadb-0 -n databases -o jsonpath='{.status.containerStatuses[0].imageID}{"\n"}' | grep -c 'sha256:fc2433a4a070678e0806ccde650a03a481375fc82c57c13bb6da4b5dbc789f59'   # expect 1
```

```bash
# 4.B.2 integrity across every schema, compared to a floor so an empty result cannot pass
CHK=$(kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb-check --protocol=socket --all-databases -uroot) || { echo "ABORT: exec failed"; exit 1; }
NOK=$(printf '%s\n' "$CHK" | grep -ciE '[[:space:]]ok$' || true); BAD=$(printf '%s\n' "$CHK" | grep -ivE '[[:space:]]ok$' | grep -c . || true)
echo "OK-lines=$NOK non-OK-lines=$BAD"; [ "$NOK" -ge "$(cat ~/backups/mariadb-fleet/bitnami-rows-pre.txt | wc -l | tr -d ' ')" ] || { echo "ABORT: mariadb-check did not cover the user schemas"; exit 1; }
printf '%s\n' "$CHK" | grep -ivE '[[:space:]]ok$' | head    # inspect any non-OK: a `note :` line is benign, `error`/`Corrupt` is not
```

```bash
# 4.B.3 CONTENTS: same per-table rows and users as before the roll (same loop as gate 4 of section 2)
set -euo pipefail
B=~/backups/mariadb-fleet
for S in $(cut -f1 $B/bitnami-tables-pre.txt); do
  kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e \
   "select table_name from information_schema.tables where table_schema='$S' and table_type='BASE TABLE'" \
   | while read -r T; do printf '%s.%s %s\n' "$S" "$T" "$(kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e "select count(*) from \`$S\`.\`$T\`")"; done
done | sort > $B/bitnami-rows-post.txt
[ "$(wc -l < $B/bitnami-rows-pre.txt)" -ge 150 ] && [ "$(wc -l < $B/bitnami-rows-post.txt)" -eq "$(wc -l < $B/bitnami-rows-pre.txt)" ] || { echo "ABORT: pre/post table sets differ in size or the baseline is empty"; exit 1; }
diff $B/bitnami-rows-pre.txt $B/bitnami-rows-post.txt && echo COUNTS-MATCH
U=$(kubectl exec -n databases mariadb-0 -c mariadb -- env MYSQL_PWD="$BPW" mariadb -uroot -N -B -e "select count(*) from mysql.global_priv" | tr -d '[:space:]')
[ "$U" = "$(tr -d '[:space:]' < $B/bitnami-users-pre.txt)" ] || { echo "ABORT: user count $U != pre"; exit 1; }
# NOTE: tenants write continuously only if their apps are active; the showcase tenants are low-traffic PHP. A small row-count delta from a live
# tenant write is a judgement call: re-run the diff once and read the differing table before treating it as loss. A mismatch that is a
# DROP (post < pre) is never benign.
```

```bash
# 4.B.4 tenants and a real read path: rerun the dump Job against the NEW server (it reads every table over the Service as root)
T1=$(date +%s); kubectl create job --from=cronjob/db-dump-mariadb db-dump-mariadb-m132b -n databases
kubectl wait --for=condition=complete job/db-dump-mariadb-m132b -n databases --timeout=300s
kubectl logs job/db-dump-mariadb-m132b -n databases -c dump | grep -c ' OK   '        # expect 9
kubectl logs job/db-dump-mariadb-m132b -n databases -c dump | grep -c 'RESULT ok'     # expect 1
kubectl get pods -n my-software-showcase -o jsonpath='{range .items[*]}{.metadata.name}={.status.containerStatuses[0].restartCount}{"\n"}{end}'   # <= 1 restart each, Ready
kubectl get pods -n databases -l app.kubernetes.io/name=phpmyadmin 2>/dev/null; kubectl get deploy phpmyadmin -n databases
# Tenant bounce tolerance: <= 1 restart per consumer (docs/sops/mariadb-major-upgrade.md, Health Check, F-9ab5f80f). Delete the -m132b Job in cleanup.
```

CATCHES (4.B): marker/version split (4.B.1); tables needing repair (4.B.2); silent row loss or an empty datadir under a healthy pod (4.B.3: a ceiling without
this floor would read an empty DB as success); an app-level read failure (4.B.4).

### 4.C paperless-db

```bash
# 4.C.1 binary AND marker agree on 13.1.2 (new VERSION() over a 13.0.2 marker = old-format system tables, nothing else goes red)
PPW=$(kubectl get secret paperless-ngx-secret -n office -o jsonpath='{.data.mariadb-root-password}' | base64 -d)
PQ() { kubectl exec -n office deploy/paperless-db -- env MYSQL_PWD="$PPW" mariadb -uroot -N -B -e "$1"; }
V=$(PQ 'select version()' | tr -d '[:space:]'); M=$(kubectl exec -n office deploy/paperless-db -- cat /var/lib/mysql/mariadb_upgrade_info | tr -d '[:space:]')
echo "version=$V marker=$M"
case "$V" in 13.1.2-MariaDB*) ;; *) echo "ABORT: version $V"; exit 1;; esac
[ "$M" = "13.1.2-MariaDB" ] || { echo "ABORT: marker $M, datadir not converted: run mariadb-upgrade by hand (C5) and re-check"; exit 1; }
```

```bash
# 4.C.2 integrity (same fail-closed form as the baseline in 3.C3a)
CHK=$(kubectl exec -n office deploy/paperless-db -- env MYSQL_PWD="$PPW" mariadb-check --protocol=socket --all-databases -uroot) || { echo "ABORT: exec failed"; exit 1; }
NOK=$(printf '%s\n' "$CHK" | grep -ciE '[[:space:]]ok$' || true); BAD=$(printf '%s\n' "$CHK" | grep -ivE '[[:space:]]ok$' | grep -c . || true)
echo "OK-lines=$NOK non-OK=$BAD (pre: $(cat /tmp/paperless-db-check-bad-pre.txt))"
[ "$NOK" -ge 70 ] && [ "$BAD" -le "$(cat /tmp/paperless-db-check-bad-pre.txt)" ] || { printf '%s\n' "$CHK" | grep -ivE '[[:space:]]ok$'; echo "ABORT"; exit 1; }
```

```bash
# 4.C.3 CONTENTS: per-table row counts equal the baseline (the app is at 0, so the set must be identical, no drift allowance)
set -euo pipefail
kubectl exec -n office deploy/paperless-db -- env MYSQL_PWD="$PPW" sh -c '
  for t in $(mariadb -N -uroot -e "select table_name from information_schema.tables where table_schema=\"paperless\" and table_type=\"BASE TABLE\""); do
    echo "$t $(mariadb -N -uroot -e "select count(*) from paperless.\`$t\`")"; done' | sort > /tmp/paperless-db-counts-post.txt
NPRE=$(wc -l < /tmp/paperless-db-counts-pre.txt | tr -d ' '); NPOST=$(wc -l < /tmp/paperless-db-counts-post.txt | tr -d ' ')
[ "$NPRE" -ge 70 ] && [ "$NPRE" -eq "$NPOST" ] || { echo "ABORT: pre=$NPRE post=$NPOST: a diff of two broken files proves nothing"; exit 1; }
diff /tmp/paperless-db-counts-pre.txt /tmp/paperless-db-counts-post.txt && echo COUNTS-MATCH
```

```bash
# 4.C.4 CONTENTS: 4-byte canary and collation unchanged (row counts cannot see transcoding; 1366 history). Compared to 3.C3a's measured values.
set -euo pipefail
CP=$(PQ "select count(*) from paperless.paperless_mail_processedmail where hex(subject) like '%F09F%'" | tr -d '[:space:]'); CB=$(cat /tmp/paperless-db-canary-pre.txt)
echo "canary pre=$CB post=$CP"; [ -n "$CP" ] && [ "$CP" = "$CB" ] || { echo "ABORT: 4-byte canary moved"; exit 1; }
NT=$(PQ "select count(*) from information_schema.tables where table_schema='paperless'" | tr -d '[:space:]')
NB=$(PQ "select count(*) from information_schema.tables where table_schema='paperless' and table_collation not like 'utf8mb4%'" | tr -d '[:space:]')
[ "$NT" = "$(cat /tmp/paperless-db-tables-pre.txt)" ] && [ "$NB" = "0" ] || { echo "ABORT: tables=$NT (pre $(cat /tmp/paperless-db-tables-pre.txt)) non-utf8mb4=$NB"; exit 1; }
```

```bash
# 4.C.5 the dependent app works (after C6). A DB its app cannot use is the failure worth catching.
kubectl get pods -n office -l app.kubernetes.io/name=paperless-ngx          # 1/1 Running
LOG=$(kubectl logs deploy/paperless-ngx -n office -c paperless-ngx --since=15m); NL=$(printf '%s\n' "$LOG" | grep -c . || true)
[ "$NL" -gt 0 ] || { echo "ABORT: 0 log lines in 15m, the check cannot see anything"; exit 1; }
HITS=$(printf '%s\n' "$LOG" | grep -ciE '1366|OperationalError|mailbox.login' || true); echo "lines=$NL db-error-hits=$HITS"; [ "$HITS" -eq 0 ] || { echo "ABORT: DB errors in app log"; exit 1; }
# pattern control: printf 'django.db.utils.OperationalError: (1366, x)\n' | grep -ciE '1366|OperationalError|mailbox.login'  -> 1
cat /tmp/paperless-db-docs-pre.txt     # the dashboard document count MUST equal this MEASURED baseline (do not type a number); open one existing document
# A 401 on the API canary (docs/sops/paperless.md) is a TOKEN failure, never read it as data loss.
```

Attended ingestion round-trip (exercises a DB WRITE on 13.1): drop a throwaway PDF in the scanner SMB inbox, watch it become a document (`kubectl logs deploy/paperless-ngx -n office -f --tail=20`), then delete it from the UI.

### 4.D Next day (follow-up, not a window gate)

After the natural 21:xx UTC dump cycle on 13.1.2: `db_dump_last_success_timestamp_seconds{dbinstance=~"mariadb|nextcloud-mariadb|paperless-db"}` all newer than the
window, `DbDump*` alerts not firing, the nightly Longhorn backup of both volumes `Completed`
(`python3 runbooks/longhorn-backup-age.py <vol> --max-hours 26`), and the security finding re-scan clean (`policy-cli.py finding show F-8b45a23d`; state a zero only).

## 5. Rollback

**Legs differ; be honest about which one you are in.**

**Leg A (clients only): `git revert`, complete.** No server was touched; the CronJobs go back to the 13.0.2 client.
```bash
git revert --no-edit <leg-A-commit>; git push origin main
flux reconcile kustomization db-dumps-databases -n backup --with-source; flux reconcile kustomization db-dumps-office -n backup --with-source
kubectl get cronjob -A -o jsonpath='{range .items[*]}{.metadata.name}={.spec.jobTemplate.spec.template.spec.initContainers[0].image}{"\n"}{end}' | grep -c '^db-dump-.*mariadb:13.0.2@sha256:0e4bb0f3'   # expect 3
```
A manual `-m132` Job that already wrote dumps leaves valid files; they age out by retention.

**Leg B (databases/mariadb patch 13.1.1 -> 13.1.2): `git revert` is EXPECTED to work, not proven.** A patch roll inside one GA series changes no
system-table layout (release notes list none), so the 13.1.1 image should open a datadir the 13.1.2 binary touched. Upstream does not
guarantee patch downgrades, so the floors are the B1 dump and the B2 Longhorn snapshot. Order of preference:
1. `git revert <leg-B-commit>; git push`, reconcile Kustomization then HelmRelease, `rollout status sts/mariadb`. Confirm: `SELECT VERSION()` = 13.1.1, marker, 4.B.2 and the 4.B.3 diff against `bitnami-rows-pre.txt` silent.
2. If the pod will not start or integrity fails: scale `sts/mariadb` to 0 (suspend the HelmRelease first: `flux suspend helmrelease mariadb -n databases`), revert the volume to snapshot `mariadb-data-5g-pre-13-1-2` via Longhorn (maintenance-mode attach), revert the manifest, resume, scale up. Do NOT delete or recreate the PVC (`mariadb-data-5g`, Retain, longhorn-static; run the CLAUDE.md storage pre-flight if any step seems to call for it).
3. Last resort: restore the B1 dump into a freshly initialised datadir: `mariadb --default-character-set=utf8mb4 -uroot < "$DUMP"` (re-derive `$DUMP` in a fresh shell with `ls -t ~/backups/mariadb-fleet/mariadb-pre-13.1.2-*.sql | head -1`, abort on empty), then `FLUSH PRIVILEGES`, then the nightly dump of `_users` is NOT needed because `--all-databases` carries `mysql.global_priv`.
Tenants lose writes made after B1 in paths 2 and 3; they are low-traffic showcase sites (state this to the operator before choosing).

**Leg C (paperless-db): there is NO in-place downgrade and a manifest revert alone is harmful.** Never run `mariadb:13.0.2` against a datadir 13.1.2
has started on. Trigger: server will not start, `mariadb-upgrade` cannot finish, 4.C.3 or 4.C.4 fails, or paperless cannot serve its library.
1. Quiesce again: `flux suspend kustomization paperless-ngx -n office; flux suspend helmrelease paperless-ngx -n office; kubectl scale deploy/paperless-ngx deploy/paperless-db -n office --replicas=0`.
2. Revert the manifest (necessary, not sufficient; keep the Kustomization suspended until step 3 or 4 completes): `git revert <leg-C-commit>; git push origin main`.
3. Fast path, Longhorn snapshot revert to `paperless-db-data-pre-13-1-2` (taken with the server idle): detach, revert in the Longhorn UI/API (maintenance-mode attach), re-attach, `flux resume kustomization paperless-ngx -n office`, scale up. That returns a 13.0-format datadir the reverted 13.0.2 image opens. **STORAGE SAFETY:** snapshot revert, not a PVC delete; `paperless-db-data` is Retain/longhorn-static; if any step seems to need a PVC delete, STOP and run the 3-step pre-flight.
4. Fallback, dump restore into a fresh datadir (only if 3 fails). Re-derive the dump fail-closed first (fresh shell, `$DUMP` is NOT inherited):
   ```bash
   set -euo pipefail
   DUMP=$(ls -t "$HOME"/backups/paperless-db/paperless-db-pre-13.1.2-*.sql 2>/dev/null | head -1 || true)
   [ -n "$DUMP" ] && [ -s "$DUMP" ] || { echo "ABORT: no pre-upgrade dump, do NOT wipe the datadir"; exit 1; }
   ```
   With the Deployment reverted and at 0, clear the datadir CONTENTS via a one-off debug pod mounting `paperless-db-data` (`rm -rf /var/lib/mysql/*`, this claim only; PVC and PV stay), scale up so the entrypoint re-initialises, then
   `kubectl exec -i -n office deploy/paperless-db -- sh -c 'mariadb --default-character-set=utf8mb4 -uroot -p"$MARIADB_ROOT_PASSWORD"' < "$DUMP"`,
   restore the healthcheck credentials (`kubectl exec -i -n office deploy/paperless-db -- sh -c 'cat > /var/lib/mysql/.my-healthcheck.cnf' < ~/backups/paperless-db/my-healthcheck.cnf.pre-13.1.2`), then `FLUSH PRIVILEGES` or `rollout restart deploy/paperless-db` (the dump rewrites `mysql.*` on disk under a running server).
5. Last resort: newest Completed Longhorn backup of `paperless-db-data` (`python3 runbooks/longhorn-backup-age.py paperless-db-data`), restore per `docs/sops/backup.md`; costs up to 24 h of documents.
6. Confirm the back-state, do not assume: `SELECT VERSION()` = 13.0.2, marker `13.0.2-MariaDB`, 4.C.3 diff silent against `/tmp/paperless-db-counts-pre.txt`, 4.C.4 passes, paperless serves, ingestion round-trip passes. Set this plan `status: blocked` with the failure recorded.

## 6. Interference notes

- **Shared surfaces.** `monitoring` (section 4 reads Prometheus/Pushgateway; a same-night `kube-prometheus-stack-93.3.0` bump is listed in `conflicts_with` and
  must list this plan back, `--validate` checks refs resolve, not reciprocity), `cifs-db-dumps` (three manual Jobs write to the NAS share),
  `mariadb-databases-tenants` (databases/mariadb bounce affects the showcase PHP/Rails tenants and phpMyAdmin for ~1 minute; tenants may restart once).
- **Why each conflict.** `paperless-ngx-fleet-3.5.0`: same Kustomization/HelmRelease suspend, and its gates need a live paperless-db that leg C removes.
  `nextcloud-12.0.2` and `bitnamilegacy-exit-nextcloud-db`: they act on the nextcloud MariaDB whose dump client leg A edits, and both are one-way or backup-restore class
  (two backup-restore rollbacks in one slot leave no rollback capacity). `longhorn-1.13.0` and `kube-prometheus-stack-93.3.0` are exclusive plans (engine work under both
  volumes; the instrument). The three `postgres-fleet-*` plans edit the same `db-dumps-*` Kustomization family and read the same Pushgateway series; do not stack their gates on mine.
- **Ordering inside the plan.** A (clients, free) -> B (Bitnami patch) -> C (paperless, one-way). Each leg ends in its own verdict; stop at the first red. Legs A and B may run in an earlier
  window than C if capacity requires (a plan is one `window:` today, so splitting means the window agent runs the legs in two consecutive attended windows and
  records the split in `status`); C needs an operator present and a 33-minute uninterrupted block.
- **Bitnami `latest` floats.** The digest pin is the point; gate 3 re-proves that the pinned digest is 13.1.2. If a later window runs this plan, re-check for a newer 13.1.x digest and re-read the release notes instead of reusing this one.
- **Nightly timing.** The scheduled dump CronJobs run 21:21 / 21:51 / 21:54 UTC and the Longhorn backup at 23:00 UTC; a 03:30 UTC nightly or attended window does not overlap them. Do not run this plan between 21:00 and 23:30 UTC.
- **Not covered, deliberately.** `office/nextcloud-mariadb` server (11.8.3) and Bitnami chart 28.1.10 (PR #613): separate changes. The marker drift in gotcha 3 is a repo correction owed to `bitnamilegacy-exit-nextcloud-db`.
