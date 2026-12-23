---
plan_id: bitnamilegacy-exit-nextcloud-db
component: nextcloud-mariadb                     # NOT `nextcloud`: that key collided with the app's own
                                                 # version stream and the scheduler then filed this plan STALE
                                                 # against the app's newest version.
pr: null                                         # no Renovate PR can deliver this: bitnamilegacy/mariadb is an
                                                 # archived registry and Renovate is disabled for it (2377ab55f)
kind: chart                                      # HelmRelease values + new sibling manifests + storage
current: "bitnamilegacy/mariadb:11.8.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31 (server 11.8.3-MariaDB) on PVC nextcloud-mariadb"
target: "mariadb:11.8.10@sha256:2b25eed044d8a905fc485627cd479a424b44561ae5f5a39b63cc3e89edbb20d8 (Docker Official Image) as deployment/nextcloud-db on a NEW volume nextcloud-db-data"
# Registry read 2026-12-23: 11.8.10 is still the newest 11.8.x (11.8.11 = 404) and `11.8` points at the same
# digest. The 11.8.10 tag was REBUILT on 2026-12-16 (same server 1:11.8.10+maria~ubu2404, newer ubuntu:noble
# base), so the pin moved from the 2026-12-02 build to the current one. On 2026-12-12
# `lts` pointed at 12.3.4 and `latest` at 13.1.2. Stay on 11.8: Nextcloud 35 supports MariaDB 11.8 or 12.3 only
# (2377ab55f), and a 12.3 move is a server-major datadir step that belongs in its own
# plan. 11.8.3 -> 11.8.10 is a patch move inside one series (no system-table major).
update_type: migration                           # datastore replatform: image lineage + datadir + uid
risk: high                                       # the household's file server; one-way after maintenance-off
est_duration_min: 90                             # 1053 MB schema; itemised in section 6
needs_reboot: false
exclusive: true                                  # needs an attended slot of its own; nothing else may be in
                                                 # flight while Nextcloud is down and the DB is cut over
capability_change: false                         # same app, same schema, same server series; no new feature,
                                                 # route, permission or exposure
rollback_class: backup-restore                   # no data loss until maintenance-off (step 10): dbhost
                                                 # literal back, then git revert; after that a
                                                 # dump of nextcloud-db restored into the old server (section 5)
backup_gate: "Step 6: utf8mb4 logical dump of the nextcloud schema streamed from the LIVE nextcloud-mariadb-0 to
  ~/db-dumps (0600 in 0700), gated fail-closed on client rc, the `Dump completed` trailer, exactly 215 CREATE TABLE,
  a size floor, a scanner positive control and a 4-byte canary (oc_reactions 4-byte INSERT lines == the source
  multi-byte row count, 6 on 2026-12-23; proven to read 0 on a dump taken without --default-character-set=utf8mb4).
  Second line: the 23:00 UTC Longhorn backup of volume nextcloud-mariadb, gated at WINDOW TIME by pre-check 2c
  (must be under 24h old then; it read 2026-12-22T23:02Z on 2026-12-23). Third: the retained nextcloud-mariadb
  volume itself."
restore_proof: "Step 8, with Nextcloud at 0 replicas and BOTH servers live: the dump restored into nextcloud-db
  must give (1) a silent diff of exact count(*) for all 215 tables, (2) a silent diff of CHECKSUM TABLE for all
  215 tables against the source, (3) the target oc_reactions multi-byte count equal to the source (6), with a
  negative control on the target (a transcoded temporary copy must change the checksum and drop the canary to 0).
  Any difference is a NO-GO before the cutover commit."
touches:
  namespaces: [office, storage, backup]
  resources:
    - helmrelease/nextcloud                      # A0: replicaCount 0 + cron suspend; A1: mariadb.enabled false,
                                                 # externalDatabase.host, wait-for-mariadb, worker MYSQL_HOST
    - kustomization/nextcloud                    # A0: dependsOn nextcloud-db-volume
    - "new: kustomization/nextcloud-db-volume (office) + longhorn volume/nextcloud-db-data (storage)"
    - "new: pv/nextcloud-db-data + pvc/nextcloud-db-data"
    - "new: deployment/nextcloud-db + service/nextcloud-db"
    - secret/nextcloud-config                    # A0: new key nextcloud-db-root-password (SOPS)
    - statefulset/nextcloud-mariadb              # A1: REMOVED by the chart
    - service/nextcloud-mariadb                  # A1: removed by the chart
    - pvc/nextcloud-mariadb                      # kept Bound, no consumer, Retain: the rollback floor
    - deployment/nextcloud                       # held at 0, then restarted; loses initContainer mariadb-isalive
    - cronjob/nextcloud-cron                     # suspended A0 -> B
    - deployment/nextcloud-notify-push           # restarted after the dbhost change (reads config.php)
    - cronjob/db-dump-nextcloud-mariadb          # A1: DB_HOST -> nextcloud-db, password key -> db-password
    - "pvc/nextcloud-config (config.php dbhost literal, in-pod edit through the notify-push pod)"
  shared: [storage, monitoring, flux, office/nextcloud]                # new 2-replica Longhorn volume + ~1 GB restore write burst on
                                                 # the NVMe that etcd shares; verification reads Prometheus alerts
depends_on: []                                   # 2026-12-12: both former deps (nextcloud-redis, paperless-db
                                                 # exits) EXECUTED and their files are retired
# 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
conflicts_with:
  - longhorn-1.13.0                  # (b) storage-layer swap; live-upgrades engines of source + new DB volume mid-restore
  - longhorn-priority-class-critical # (a)(b) detaches all volumes, scales deployment/nextcloud + its DB, suspends nextcloud HR
  - talos-linux-1.14.6               # (b) rolls/reboots all nodes + etcd; 2a etcd GO gate and step 8 restore proof unjudgeable
  - etcd-timeouts-5000-500           # (b)(c) restarts etcd; pre-check 2a etcd lease-health GO gate unreadable mid-flight
  - flux-oci-chart-sources           # (a) stage 5 moves helmrelease/office/nextcloud to chartRef; same HR/file as A0/A1
  - nextcloud-mcp-0.263.0            # (c) 2.4 baseline + 4.5/4.6/4.8 contents gates unjudgeable during the DB cutover
  - cilium-1.20.6                    # (b) swaps the CNI under the DB connections and the volume attach mid-restore
  - flux-reconciler-impersonation    # (b) swaps the reconciler identity; git-revert rollback needs a working reconciler
security_ref: F-8a63e22f                         # detail on the finding record, never here
finding_refs: [F-8a63e22f, F-46ece679, F-6c00d4c6]   # F-8a63e22f security row, F-46ece679 version row,
                                                 # F-6c00d4c6 security row accepted under AR-029; all three on
                                                 # bitnamilegacy/mariadb:11.8.3 and open (policy-cli finding show,
                                                 # 2026-12-23). Close-out resolves all three once the image is gone.
status: draft                                    # re-planned 2026-12-23 (chart 9.4.7 / image 35.0.4, new image digest, dbhost
                                                 # ordering). Needs a fresh plan-reviewer pass before vetting.
window: null
premises:
  - id: source-is-bitnamilegacy-11.8.3
    why: >-
      `current:` and every source-side command (password FILE, /bitnami datadir) assume the bitnami StatefulSet on
      this exact pin. A different image means the plan is stale or already applied.
    run: kubectl get sts nextcloud-mariadb -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "docker.io/bitnamilegacy/mariadb:11.8.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31"
  - id: no-nextcloud-db-deployment-yet
    why: >-
      Step 4 creates deployment/nextcloud-db on an EMPTY datadir. A leftover deployment means an earlier attempt
      ran and the restore target is not empty.
    run: kubectl get deploy nextcloud-db -n office --ignore-not-found -o name | wc -l
    expect_exact: "0"
  - id: no-nextcloud-db-volume-yet
    why: >-
      The 2026-08-19 volume held a LOSSY restore and was removed 2026-08-20. If one exists again, find out what it
      holds before creating anything.
    run: kubectl get volumes.longhorn.io nextcloud-db-data -n storage --ignore-not-found -o name | wc -l
    expect_exact: "0"
  - id: source-pv-retain-longhorn-static
    why: >-
      The retained source volume is the rollback floor; it must survive the StatefulSet removal in step 9.
    run: kubectl get pv nextcloud-mariadb -o jsonpath='{.spec.persistentVolumeReclaimPolicy}/{.spec.storageClassName}'
    expect_exact: "Retain/longhorn-static"
  - id: source-volume-healthy
    why: "The dump is read from this volume and its Longhorn backup is the second line."
    run: kubectl get volumes.longhorn.io nextcloud-mariadb -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
  - id: chart-is-9.4.7
    why: >-
      The edit anchors, the render facts in section 1 and the hold keys (replicaCount, cronjob.cronjob.suspend)
      were verified on chart 9.4.7. A chart move invalidates them.
    run: kubectl get helmrelease nextcloud -n office -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "9.4.7"
  - id: app-image-is-35.0.4
    why: >-
      This window must not carry an app bump (occ migrations). If the image moved again, the baselines
      and the occ expectations here are stale: re-verify before running.
    run: kubectl get deploy nextcloud -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "nextcloud:35.0.4@sha256:5595ae23"
  - id: notify-push-ready
    why: >-
      Every dbhost edit (step 9.1, Rollback R1-R3) runs through this pod, because it mounts the same config.php and
      stays up while the app is held at 0 replicas.
    run: kubectl get deploy nextcloud-notify-push -n office -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: helmrelease-ready
    why: "Do not stack a datastore replatform on a failing release."
    run: kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: chart-cron-not-suspended
    why: >-
      Step 4 suspends cronjob/nextcloud-cron through values and step 10 releases it. Already suspended means
      someone else holds it; find out why first.
    run: kubectl get cronjob nextcloud-cron -n office -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
  - id: new-root-key-absent
    why: >-
      Step 4 adds nextcloud-db-root-password to the SOPS secret. If it exists, the rotation already happened.
      (Counts bytes only, prints no value.)
    run: kubectl get secret nextcloud-config -n office -o jsonpath='{.data.nextcloud-db-root-password}' | wc -c
    expect_exact: "0"
  - id: hr-edit-anchor-replicacount
    why: "The step-4 edit script replaces exactly this line; zero or two matches abort it."
    run: "git show HEAD:kubernetes/apps/office/nextcloud/app/helmrelease.yaml | grep -c '^    replicaCount: 1$'"
    expect_exact: "1"
  - id: hr-edit-anchor-wait-for-mariadb
    why: "The step-9 edit script rewrites this initContainer host."
    run: "git show HEAD:kubernetes/apps/office/nextcloud/app/helmrelease.yaml | grep -c 'until nc -z nextcloud-mariadb 3306'"
    expect_exact: "1"
  - id: db-dump-cron-on-old-host
    why: >-
      Step 9 repoints DB_HOST and the password key of the nightly dump. Three `value: nextcloud-mariadb` lines
      (INSTANCE x2, DB_HOST) is the state the edit expects.
    run: "git show HEAD:kubernetes/apps/backup/db-dumps/office/cronjob-nextcloud-mariadb.yaml | grep -c 'value: nextcloud-mariadb'"
    expect_exact: "3"
# auto_execute RETIRED 2026-08-26 (P2.1b) - execution class is DERIVED from
# capability_change/rollback_class per runbooks/autonomy-policy.yaml. This plan is
# HUMAN-GATED regardless: touches.shared includes storage (SD-11 floor), risk high.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/mariadb-major-upgrade.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-23"
---

# bitnamilegacy exit, last phase: Nextcloud off the bundled Bitnami MariaDB

## 1) Summary & why held

Nextcloud's database still runs in the chart-bundled StatefulSet `nextcloud-mariadb` on
`docker.io/bitnamilegacy/mariadb:11.8.3@sha256:ada2a782…`. The same image also runs as the
`mariadb-isalive` initContainer on `deployment/nextcloud`. `bitnamilegacy` is Bitnami's
**archived** catalog: no updates and no patches, ever. `docker.io/bitnami/mariadb` publishes
digests only, with no semver stream. No version bump can fix this. The only remedy is to
leave the registry. That was confirmed again when `nextcloud-12.0.2` was closed with
"remedy stays bitnamilegacy-exit-nextcloud-db", and Renovate is disabled for the package
(2377ab55f).

This plan moves the data with a **logical dump and restore** into the Docker Official Image
`mariadb:11.8.10` (`deployment/nextcloud-db`, new `longhorn-static` volume
`nextcloud-db-data`), then turns the bundled subchart off.

**Why it is held, two deny rules** (`runbooks/auto-update-policy.yaml`): `*mariadb*` (a
DB-engine change is never unattended-safe) and `*nextcloud*` (occ migrations, the Mail
custom_app / stuck-maintenance trap, operator-supervised only).

> **Security driver: detail withheld from this public repo.**
> Tracked as **F-8a63e22f** (security), **F-46ece679** (version) and **F-6c00d4c6**
> (security, accepted under AR-029), all on `bitnamilegacy/mariadb:11.8.3`. Counts, identifiers and exposure live on the finding
> records. CLI: `runbooks/policy-cli.py finding show F-8a63e22f`.
> See `docs/sops/vulnerability-disclosure.md` before adding any vulnerability detail here.
> The old ref F-cb42f390 is **resolved** (2026-08-16) and no longer cited.
>
> **AR-105** (needle `mariadb:11.8.`) is **disabled** (2026-09-28, verified 2026-12-12 with
> `policy-cli.py risk show AR-105`). Do NOT re-enable it as written. The needle is a
> substring, so it would ALSO match the title of F-8a63e22f
> (`bitnamilegacy/mariadb:11.8.3` contains `mariadb:11.8.`) and silently suppress the
> finding this plan exists to close. After the cutover, the scanner rates
> `mariadb:11.8.10` on its own. Any residual acceptance is a NEW, operator-reviewed AR
> whose needle is previewed with `risk match` first.

### What changes, and what deliberately does not (measured live 2026-12-23)

| | now | after |
|---|---|---|
| image | `bitnamilegacy/mariadb:11.8.3@sha256:ada2a782…` | `mariadb:11.8.10@sha256:2b25eed0…` |
| server | 11.8.3-MariaDB (datadir marker reads **11.3.2**: the bitnami entrypoint never ran mariadb-upgrade; irrelevant here because only the `nextcloud` schema moves, into a fresh 11.8.10 datadir) | 11.8.10, marker 11.8.10 |
| datadir / uid | `/bitnami/mariadb/data` / 1001 | `/var/lib/mysql` / 999 |
| volume | `nextcloud-mariadb` 5Gi, 1.5G used (kept, Retain) | `nextcloud-db-data` 10Gi (new) |
| server defaults | utf8mb3 / utf8mb3_general_ci, REPEATABLE-READ, max_connections 151, file_per_table 1, binlog off | **pinned identical** (charset args; the other values are the image defaults) |
| schema | 215 tables, all `utf8mb4_bin`, 1053 MB; schema default utf8mb3; 0 views/routines/triggers/events | identical (restored) |
| root password | shared with 3 other keys | own key `nextcloud-db-root-password` |
| Nextcloud image / chart | `nextcloud:35.0.4@sha256:5595ae23…` / 9.4.7 | **unchanged, deliberately** |

**The Nextcloud image and chart do not move in this window.** The window must contain zero
occ schema migrations. The app is already on 35.0.4 / 9.4.7 (landed 2026-12-21), and no newer
Nextcloud image or chart is waiting in the 2026-12-23 coverage data. The schema has three
more columns than on 2026-12-14 (now 834 `utf8mb4_bin` + 793 non-text, still 215 tables). The gates compare
before and after, so they do not depend on those totals.

The previous plan pinned `READ-COMMITTED` and `max-connections=200`. The live server runs
REPEATABLE-READ and 151, so both args are **dropped**. This window changes the image and
nothing else.

### Wiring facts the steps depend on (re-verified 2026-12-23)

- **`dbhost` is persisted in `config.php`**, not read from the environment. On the live pod
  `config.php` holds `'dbhost' => 'nextcloud-mariadb'` and `'mysql.utf8mb4' => true`. The
  chart's `autoconfig.php` writes `$AUTOCONFIG['dbhost'] = getenv('MYSQL_HOST')`, and
  `$AUTOCONFIG` is used **at install only**. Changing `externalDatabase.host` alone would
  leave the app pointing at a Service the chart has just deleted. Step 9.1 rewrites the literal.
  No other active config file sets `dbhost` in `$CONFIG`.
- **A dead `dbhost` breaks `occ` completely, even in maintenance mode.** Measured 2026-12-23 on
  the live 35.0.4 pod with environment-only overrides (`NC_dbhost=<unresolvable>`,
  `NC_maintenance=1`, nothing written): `occ config:system:get` exits 1 and `occ status`
  throws, because `OC::initForRequest` reads `oc_appconfig` before any command runs.
  `status.php` takes its exception branch (seen in a CLI run; the code sets HTTP 500 there). The same commands with a live
  `dbhost` exit 0. So an app booted on a dead `dbhost` cannot be repaired with
  `occ config:system:set dbhost`, never passes its startup probe, and is restarted after about
  6 minutes. The literal must be right **before** the app boots, in both directions.
- **`nextcloud-notify-push` mounts the same `config.php`** (PVC `nextcloud-config`, RWX, subPath
  `config`; read back from that pod 2026-12-23, writable by `www-data`, `php` present). It is
  not held in this plan, so it is the one place where the literal can be changed while the app is
  at 0 replicas. The helper `nc_dbhost` (pre-check i) does that.
- `helm template` of chart 9.4.7 (re-rendered 2026-12-23; 9.4.6 -> 9.4.7 differs only in
  `Chart.yaml` version/appVersion) with the real values, `mariadb.enabled=false` and
  `externalDatabase.host=nextcloud-db`: `mariadb-isalive` and every bundled mariadb object
  (StatefulSet, Services, ConfigMap, NetworkPolicy, PDB, ServiceAccount) disappear, and the
  main container's and `nextcloud-cron`'s `MYSQL_HOST` become `nextcloud-db`. The `worker`
  sidecar keeps a **hard-coded** `MYSQL_HOST=nextcloud-mariadb` (helmrelease.yaml:296-297),
  and step 9 edits it.
- The hold keys render as intended: `replicaCount: 0` gives `replicas: 0` (strategy stays
  `Recreate`), and `cronjob.cronjob.suspend: true` gives `nextcloud-cron` `suspend: true`.
- `nextcloud-notify-push` parses `config.php` only at start (`notify-push.yaml`), so it needs a
  restart after the `dbhost` change, once the app is back.
- The nightly `office/db-dump-nextcloud-mariadb` CronJob (21:51 UTC) dumps from
  `DB_HOST=nextcloud-mariadb` with key `mariadb-password`. Step 9 repoints it, otherwise the
  first night after the cut fails `DbDumpInstanceFailed`. `INSTANCE` stays
  `nextcloud-mariadb` on purpose: the NAS dump directory, the 50%-shrink comparison and the
  `dbinstance` metric series continue unbroken.

## 2) Pre-checks

The executor runs zsh on the Mac mini. Every artefact goes to `~/db-dumps`, never `/tmp`
(section 3b). The path is written out literally in every block, because the plan runs in
separate blocks and a fresh shell would resolve an unset variable to `/`.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && eval "$(mise env -s zsh 2>/dev/null)"
.venv/bin/python3 runbooks/plan-premises.py bitnamilegacy-exit-nextcloud-db --require-premises   # all PASS, no REFUSED

# a) GO/NO-GO: etcd. The restore writes ~1 GB onto Longhorn, on the NVMe that etcd shares.
#    Do not start while etcd is already stalling (EtcdLeaseRenewalErrorsHigh, etcd-alerts.yaml).
PORT=$((20000 + RANDOM % 10000))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $PORT:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s "http://localhost:$PORT/api/v1/alerts" | python3 -c "
import sys,json
a=[x['labels']['alertname'] for x in json.load(sys.stdin)['data']['alerts'] if x['state']=='firing']
print('firing alerts:',len(a))
assert 'Watchdog' in a, 'NO-GO: Watchdog not firing - alert reader is blind'
bad=[n for n in a if n in ('EtcdLeaseRenewalErrorsHigh','LonghornVolumeDegraded','LonghornVolumeFaulted','DbDumpRunFailed','DbDumpInstanceFailed')]
print('NO-GO:' if bad else 'GO: none of the blocking alerts firing', bad)"
kill $PF 2>/dev/null
#    Positive control: Watchdog fires permanently, so an empty or rule-less alert list now
#    FAILS with "AssertionError: NO-GO: Watchdog not firing - alert reader is blind" instead
#    of printing GO (proven 2026-12-14 on '{"data":{"alerts":[]}}' and on a list holding only
#    a non-Watchdog alert; live the same day: "firing alerts: 4" + GO). A broken forward
#    raises a JSON error rather than a GO, so it also fails closed. Only a printed GO line
#    is a GO.

# b) Flux is clean and nothing else is mid-change in office
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'

# c) Longhorn backup of the source is fresh (the second line under the logical dump)
kubectl get volumes.longhorn.io -n storage nextcloud-mariadb nextcloud-config \
  -o 'custom-columns=NAME:.metadata.name,STATE:.status.state,ROBUST:.status.robustness,LASTBACKUP:.status.lastBackupAt'
#    nextcloud-mariadb LASTBACKUP must be < 24h old (the 23:00 UTC daily-backup-all-volumes run).
#    If not, trigger one and WAIT (docs/sops/backup.md):
#      kubectl create job --from=cronjob/daily-backup-all-volumes pre-nextcloud-db-$(date +%Y%m%d) -n storage
#      kubectl wait --for=condition=complete job/pre-nextcloud-db-$(date +%Y%m%d) -n storage --timeout=3600s

# d) the pinned image is still pullable. GATE = the reviewed digest itself, not the tag: Docker
#    rebuilds official tags in place (11.8.10 was rebuilt 2026-12-16), and a moved tag does not
#    invalidate the reviewed pin. Registry HEAD reads are not rate-counted.
T=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/mariadb:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
PIN=sha256:2b25eed044d8a905fc485627cd479a424b44561ae5f5a39b63cc3e89edbb20d8
hd() { curl -sI -H "Authorization: Bearer $T" \
  -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' \
  "https://registry-1.docker.io/v2/library/mariadb/manifests/$1" | tr -d '\r' | awk 'tolower($1)=="docker-content-digest:"{print $2}'; }
[ "$(hd $PIN)" = "$PIN" ] && echo "PIN PULLABLE" || echo "PIN NOT SERVED - STOP"
[ "$(hd 11.8.10)" = "$PIN" ] && echo "tag unchanged" || echo "INFO: tag rebuilt since review; keep the pin, Renovate proposes the new digest"
#    Only "PIN PULLABLE" is a GO. A failed token fetch or an unknown digest returns no header -> STOP.

# e) the persisted DB host and charset flag the steps assume
kubectl exec -n office deploy/nextcloud -c nextcloud -- \
  sh -c "grep -h \"'dbhost'\\|'mysql.utf8mb4'\\|'maintenance'\" /var/www/html/config/config.php"
#    expect: 'dbhost' => 'nextcloud-mariadb', 'mysql.utf8mb4' => true, 'maintenance' => false (live 2026-12-23)

# f) APPLICATION baseline: the numbers section 4 must reproduce
umask 077 && mkdir -p ~/db-dumps && chmod 700 ~/db-dumps
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c \
  'php occ status; php occ user:list | wc -l; php occ app:list' > ~/db-dumps/nextcloud-app-baseline.txt
grep -c 'openclaw_mail' ~/db-dumps/nextcloud-app-baseline.txt      # >= 1 and listed under Enabled
grep -i 'version' ~/db-dumps/nextcloud-app-baseline.txt | head -3  # 35.0.4.3 / 35.0.4
#    Missing-index baseline. 35.0.4 leaves 8 optional indices un-added (measured 2026-12-23), so the
#    list is NOT empty and Verification (g) compares it. --dry-run prints "updated successfully" but
#    executes nothing (AddMissingIndices.php -> generateChangeScript; confirmed against
#    information_schema.statistics: none of the 8 exist after a dry run).
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ db:add-missing-indices --dry-run' \
  | grep '^CREATE INDEX' | sort > ~/db-dumps/nextcloud-indices-baseline.txt
wc -l < ~/db-dumps/nextcloud-indices-baseline.txt                  # 8 on 2026-12-23; record it

# g) nobody is mid-upload
kubectl logs -n office deploy/nextcloud -c nextcloud --since=10m | grep -ciE 'PUT /remote.php'

# h) BASELINE for Verification (f): the exact same read, BEFORE step 3, while the bundled
#    server and the app's mariadb-isalive init container still exist.
kubectl get pods -n office -o json | python3 -c "
import sys, json
h=[(p['metadata']['name'],c['image']) for p in json.load(sys.stdin)['items'] for c in p['spec'].get('containers',[])+p['spec'].get('initContainers',[]) if 'bitnamilegacy' in c['image']]
print('bitnamilegacy containers in office:', len(h), h)
assert len(h)>=1, 'STOP: baseline 0 - the query is blind'"
#    MUST read >= 1 (3 on 2026-12-14: the nextcloud pod init mariadb-isalive plus
#    nextcloud-mariadb-0 x2). 0 here means the query is blind, so STOP. Record the number in
#    the execution record. Known-bad proven 2026-12-14: the same read against a namespace
#    with no bitnamilegacy image (flux-system) prints 0 and raises the AssertionError.

# i) helpers used by steps 9-10 and by every rollback. Written once to a file, because the plan
#    runs in separate shells; each later block sources it.
cat > ~/db-dumps/nc-lib.sh <<'LIB'
# nc_dbhost FROM TO: rewrite the dbhost literal in config.php through the notify-push pod,
# which mounts the same RWX volume, so it works while the app is held at 0 replicas.
nc_dbhost() {
  kubectl exec -i -n office deploy/nextcloud-notify-push -c notify-push -- \
    su -s /bin/sh www-data -c "sh -s $1 $2" <<'POD'
set -e; umask 077; cd /var/www/html/config
n() { grep -c "^  'dbhost' => '$1',\$" config.php || true; }
if [ "$(n "$2")" = 1 ] && [ "$1" != "$2" ]; then echo "DBHOST OK (already $2)"; exit 0; fi
[ "$(n "$1")" = 1 ] || { echo "DBHOST ABORT: literal is not $1"; exit 1; }
B=config.php.backup.$(date +%Y%m%d_%H%M%S); cp -p config.php "$B"
sed "s/^  'dbhost' => '$1',\$/  'dbhost' => '$2',/" "$B" > .dbhost.tmp
php -l .dbhost.tmp >/dev/null || { rm -f .dbhost.tmp; echo "DBHOST ABORT: lint"; exit 1; }
cat .dbhost.tmp > config.php; rm -f .dbhost.tmp
[ "$(n "$2")" = 1 ] && echo "DBHOST OK (now $2; backup $B)" || { echo "DBHOST FAIL: read-back"; exit 1; }
POD
}
# nc_wait_replicas N: spec AND ready must reach N (a bare `rollout status` passes at once on the old 0-replica spec).
nc_wait_replicas() {
  for i in $(seq 1 120); do
    R=$(kubectl get deploy nextcloud -n office -o jsonpath='{.spec.replicas}/{.status.readyReplicas}')
    [ "$R" = "$1/$1" ] && { echo "APP OK: $R"; return 0; }; sleep 10
  done; echo "APP NO-GO: reads $R after 20 min"; return 1
}
# nc_wait_source: the bundled StatefulSet exists again and is ready.
nc_wait_source() {
  for i in $(seq 1 90); do
    R=$(kubectl get sts nextcloud-mariadb -n office -o jsonpath='{.status.readyReplicas}' 2>/dev/null)
    [ "$R" = 1 ] && { echo "SOURCE OK"; return 0; }; sleep 10
  done; echo "SOURCE NO-GO: not ready after 15 min"; return 1
}
LIB
. ~/db-dumps/nc-lib.sh
nc_wait_replicas 1 && nc_wait_source      # both must print OK now (live 2026-12-23: "APP OK: 1/1", "SOURCE OK")
```
`nc_dbhost` was dry-tested 2026-12-23 in zsh and bash on a scratch file: change, re-run
(`already`), change back, wrong FROM (`ABORT`, rc 1, file untouched) and lint failure (`ABORT`,
rc 1, file untouched). Its `sed` was also run read-only against the live file: exactly one
line differs and the result lints clean. Editing `config.php` in-pod is the CLAUDE.md exception
(app config on a PVC, no GitOps path); each change leaves a `config.php.backup.<timestamp>` beside it.

## 3a) Sequencing: three commits, two Flux-native holds, both servers live while verifying

Learned on the paperless sibling and in attempt 1 (2026-08-19): **`kubectl scale --replicas=0`
does not hold**, because the next Helm upgrade restores `replicas`. The hold must be the
**desired state**.

| Commit | Content | State after reconcile |
|---|---|---|
| **A0, hold + standup** | HR `replicaCount: 0` + `cronjob.cronjob.suspend: true`; new `nextcloud-db` Deployment/Service, PV/PVC, `nextcloud-db-volume` Flux Kustomization with the Longhorn Volume; SOPS key `nextcloud-db-root-password` | app at 0, cron suspended, **old server untouched and live**, new server live and empty |
| (dump, restore, binding verification) | | source and target compared **side by side**, both live, nothing writing |
| **A1, cutover** | (first, in-pod: `dbhost` literal -> `nextcloud-db`) HR `mariadb.enabled: false`, `externalDatabase.host`, wait-for-mariadb + worker host; db-dump CronJob repointed; 3 docs | bundled StatefulSet removed, PVC `nextcloud-mariadb` kept Bound with no consumer, app still at 0 |
| **B, release** | undo exactly the two A0 holds | app up **in maintenance mode** (persisted) on the right `dbhost`, checks, then maintenance OFF = **point of no return** |

This is the corollary in `plans/README.md`: the contents comparison runs **before** the
repoint, while the old source is still authoritative and rollback is free.

**Why `dbhost` changes between the restore proof and A1:** the app is at 0 replicas and cron is
suspended, so nothing acts on the literal, and both servers are live, so `notify-push` stays up
whichever one it is pointed at. When commit B starts the app, it boots on the right server. The
earlier draft booted the app on the dead host and repaired it afterwards with `occ`; section 1
shows why that cannot work. The price is that **every rollback from step 9.1 on must first put the
literal back** (R1-R3 all start with it, and `nc_dbhost` is a no-op when nothing changed).

## 3b) Sensitive artefacts

The dump holds `oc_users` password hashes and app tokens. Treat it as a credential store.

| | |
|---|---|
| **Location** | `~/db-dumps/nextcloud-<date>.sql` on the operator's Mac, never a git path, never `/tmp` |
| **Mode** | `umask 077`, directory `0700`, file `0600` |
| **Into the pod** | never; step 7 streams it over stdin |
| **Removed when** | after the first nightly Longhorn backup of `nextcloud-db-data` and the first good `db-dump` of `nextcloud-db` are both confirmed (section 4, i) |
| **Removed how** | `rm -P ~/db-dumps/nextcloud-*.sql ~/db-dumps/nextcloud-*.txt ~/db-dumps/nextcloud-*.log ~/db-dumps/nc-lib.sh`, then `ls ~/db-dumps` |

Do not paste any part of it into a report; inspect it with structural greps only.

## 3c) The 2026-08-19 blocker: lossy dump, RESOLVED and proven 2026-12-12

Attempt 1 (`c01b71e2`, reverted `d1dbbdd1`) was rolled back mid-restore, before the app came
up, and no data was lost. **Root cause:** `mariadb-dump` ran without
`--default-character-set`, so the connection negotiated the server default `utf8mb3`.
Every table is `utf8mb4_bin`, so 4-byte characters were transcoded to `?` on the way out.
It was caught only because two `oc_reactions` rows that differed in one emoji collided on a
UNIQUE index. Without that index, the restore would have passed every row-count check.

**Proof the fix works (read-only, live, 2026-12-12)**, `oc_reactions` only, streamed to a local
pipe and nothing written:

- with `--default-character-set=utf8mb4 --skip-extended-insert`, `LC_ALL=C /usr/bin/grep -c $'[\xf0-\xf4]'`
  counts **6** INSERT lines with 4-byte lead bytes, equal to the source's
  `char_length(reaction) <> octet_length(reaction)` count of **6**;
- **without** the flag the same count is **0**, so the known-bad case reproduces and the gate
  can fail;
- the simulated transcode `convert(convert(reaction using utf8mb3) using utf8mb4)` drops the
  target-side canary query to **0**, so the restore canary can fail too;
- the nightly `db-dump-*` CronJobs already dump with `--default-character-set=utf8mb4 --hex-blob`
  (`kubernetes/apps/backup/db-dumps/base/db-dump.sh:187`).

Required and now built into the steps: (1) the utf8mb4 flag on dump **and** restore; (2) the
4-byte canary on the dump, with a positive control for the scanner; (3) the canary and the
CHECKSUM TABLE diff on the target; (4) **rotate the reused credential** (operator decision
2026-08-19). Four keys in `nextcloud-config` still share one value (re-checked 2026-12-12
by hash comparison, no value printed). The new server gets its **own root key**. The
`mariadb-*` keys are deliberately left alone, because the rollback StatefulSet's probes
authenticate with them. Rotating the **app** password (`db-password`) is out of scope: it
is persisted as `dbpassword` in `config.php` and needs its own change. The Nextcloud admin
login is the operator's and is never rotated by an agent.

The attempt-1 standup (deployment, PV/PVC, volume `nextcloud-db-data`) was removed on
2026-08-20, and the premises assert that it is still absent.

## 3) Steps

1. **Marker, silence, household notice.** Files, calendars, contacts and mail are down for
about 60 minutes.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && eval "$(mise env -s zsh 2>/dev/null)"
runbooks/update-marker.sh add nextcloud office 3 "mariadb: bitnamilegacy 11.8.3 -> official mariadb:11.8.10"
```
Silence `namespace=office` rollout alerts for 3h per `docs/sops/application-update.md`.

2. **Run section 2 (a)-(i).** Any NO-GO, STOP or AssertionError stops here. Record the
(h) baseline count: Verification (f) is read against it.

3. **Maintenance mode ON** while the app can still answer cleanly:
```bash
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ maintenance:mode --on'
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ status' | grep -i maintenance   # true
```

4. **Commit A0: hold + standup + root key.**
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
# 4.1 new root key (strong, generated, never echoed). sops set re-indents the file to 4 spaces:
#     expected diff = whitespace + one new ENC key + mac/lastmodified (dry-tested on a copy 2026-12-12).
sops set kubernetes/apps/office/nextcloud/app/secrets.sops.yaml '["stringData"]["nextcloud-db-root-password"]' \
  "\"$(openssl rand -base64 48 | tr -d '/+=\n' | cut -c1-40)\""
sops -d --extract '["stringData"]["nextcloud-db-root-password"]' kubernetes/apps/office/nextcloud/app/secrets.sops.yaml | wc -c   # 40
```
4.2 Holds in the HelmRelease. The script aborts unless each anchor matches exactly once.
Dry-tested on a copy, and the resulting diff is `replicaCount: 1` -> a HOLD comment +
`replicaCount: 0`, plus a HOLD comment + `suspend: true` under `schedule: "*/5 * * * *"`:
```bash
python3 - kubernetes/apps/office/nextcloud/app/helmrelease.yaml <<'EOF'
import sys, pathlib
hr = pathlib.Path(sys.argv[1]); t = hr.read_text()
def once(t, old, new, what):
    n = t.count(old)
    if n != 1: sys.exit(f"ABORT {what}: expected 1 match, found {n}")
    return t.replace(old, new)
t = once(t, "    replicaCount: 1\n    nextcloud:\n",
            "    # HOLD (plan bitnamilegacy-exit-nextcloud-db): 0 while the DB is replatformed.\n    replicaCount: 0\n    nextcloud:\n", "replicaCount")
t = once(t, '        schedule: "*/5 * * * *"\n',
            '        schedule: "*/5 * * * *"\n        # HOLD (plan bitnamilegacy-exit-nextcloud-db): no cron.php during the cut.\n        suspend: true\n', "cron suspend")
hr.write_text(t); print("OK A0: replicaCount 0 + cronjob suspend true")
EOF
```
4.3 New manifests. Volume Kustomization pattern of 2026-12-03 (`ai/phonon-tts`): the
Longhorn `Volume` is owned by its own Flux Kustomization with no `targetNamespace` and
`prune: disabled`, and the app Kustomization `dependsOn` it. Nothing is applied by hand.
```bash
D=kubernetes/apps/office/nextcloud
mkdir -p $D/volume
cat > $D/volume/kustomization.yaml <<'EOF'
# yaml-language-server: $schema=https://json.schemastore.org/kustomization
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
# No `namespace:` here on purpose: the Volume carries namespace: storage.
resources:
  - ./volume.yaml
EOF
cat > $D/volume/volume.yaml <<'EOF'
---
# Longhorn Volume for the official-image Nextcloud MariaDB (plan
# bitnamilegacy-exit-nextcloud-db). Owned by its OWN Flux Kustomization
# (nextcloud-db-volume, ../ks.yaml) WITHOUT targetNamespace: the app
# Kustomization's targetNamespace (office) would rewrite `namespace: storage`
# and create a broken duplicate Longhorn ignores. prune is disabled so removing
# this file from git can never delete the data.
apiVersion: longhorn.io/v1beta2
kind: Volume
metadata:
  name: nextcloud-db-data
  namespace: storage
  annotations:
    kustomize.toolkit.fluxcd.io/prune: disabled
spec:
  size: "10737418240"  # 10Gi in bytes
  numberOfReplicas: 2
  staleReplicaTimeout: 30
  dataEngine: v1
  accessMode: rwo
  frontend: blockdev
  migratable: false
  encrypted: false
EOF
cat > $D/app/db-pv.yaml <<'EOF'
---
apiVersion: v1
kind: PersistentVolume
metadata:
  name: nextcloud-db-data
spec:
  capacity:
    storage: 10Gi
  volumeMode: Filesystem
  accessModes:
    - ReadWriteOnce
  persistentVolumeReclaimPolicy: Retain
  storageClassName: longhorn-static
  csi:
    driver: driver.longhorn.io
    fsType: ext4
    volumeAttributes:
      numberOfReplicas: "2"
      staleReplicaTimeout: "30"
    volumeHandle: nextcloud-db-data
EOF
cat > $D/app/db-pvc.yaml <<'EOF'
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: nextcloud-db-data
  namespace: office
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 10Gi
  storageClassName: longhorn-static
  volumeName: nextcloud-db-data
EOF
cat > $D/app/db-deployment.yaml <<'EOF'
---
# Official MariaDB image replacing the chart-bundled bitnamilegacy mariadb
# (archived registry; security driver F-8a63e22f). Plan
# bitnamilegacy-exit-nextcloud-db. Plain Deployment + Service, same shape as
# office/paperless-db.
#
# Replatform, not an upgrade: bitnamilegacy 11.8.3 -> official 11.8.10 stays
# inside the 11.8 series (Nextcloud 35 supports MariaDB 11.8 or 12.3 only;
# never 13.x here). Data came across as a utf8mb4 logical dump into the fresh
# volume nextcloud-db-data; the retired volume nextcloud-mariadb is kept
# (Retain) as the rollback floor.
apiVersion: apps/v1
kind: Deployment
metadata:
  name: nextcloud-db
  namespace: office
  labels:
    app: nextcloud-db
spec:
  replicas: 1
  # Recreate: single replica on an RWO Longhorn PVC; RollingUpdate would surge
  # a second pod and deadlock on Multi-Attach (docs/sops/longhorn-rwo-multi-attach.md).
  strategy:
    type: Recreate
  selector:
    matchLabels:
      app: nextcloud-db
  template:
    metadata:
      labels:
        app: nextcloud-db
    spec:
      containers:
      - name: mariadb
        image: mariadb:11.8.10@sha256:2b25eed044d8a905fc485627cd479a424b44561ae5f5a39b63cc3e89edbb20d8
        imagePullPolicy: IfNotPresent
        # Server defaults PINNED to what the retired server ran (measured
        # 2026-12-12: utf8mb3 / utf8mb3_general_ci; REPEATABLE-READ and 151
        # connections are the image defaults, so not repeated). Every nextcloud
        # TABLE is utf8mb4_bin and config.php sets mysql.utf8mb4=true; only the
        # server/schema DEFAULTS are utf8mb3. Changing them is a separate plan.
        args:
        - --character-set-server=utf8mb3
        - --collation-server=utf8mb3_general_ci
        - --innodb-file-per-table=1
        env:
        # The official entrypoint runs mariadb-upgrade only when this is set
        # (docs/sops/mariadb-major-upgrade.md, official-image path).
        - name: MARIADB_AUTO_UPGRADE
          value: "1"
        - name: MARIADB_DATABASE
          value: nextcloud
        - name: MARIADB_USER
          valueFrom:
            secretKeyRef:
              name: nextcloud-config
              key: db-username
        - name: MARIADB_PASSWORD
          valueFrom:
            secretKeyRef:
              name: nextcloud-config
              key: db-password
        # Own key: ends the four-key password reuse for root. The mariadb-* keys
        # stay untouched: the rollback (bitnami STS) authenticates with them.
        - name: MARIADB_ROOT_PASSWORD
          valueFrom:
            secretKeyRef:
              name: nextcloud-config
              key: nextcloud-db-root-password
        ports:
        - containerPort: 3306
          name: mariadb
        resources:
          requests:
            cpu: 100m
            memory: 512Mi
          limits:
            cpu: 1000m
            memory: 2Gi
        volumeMounts:
        - name: data
          mountPath: /var/lib/mysql
        readinessProbe:
          exec:
            command:
            - healthcheck.sh
            - --connect
            - --innodb_initialized
          initialDelaySeconds: 30
          timeoutSeconds: 5
          periodSeconds: 10
        livenessProbe:
          exec:
            command:
            - healthcheck.sh
            - --connect
            - --innodb_initialized
          initialDelaySeconds: 45
          timeoutSeconds: 5
          periodSeconds: 10
          failureThreshold: 6
      volumes:
      - name: data
        persistentVolumeClaim:
          claimName: nextcloud-db-data
---
apiVersion: v1
kind: Service
metadata:
  name: nextcloud-db
  namespace: office
  labels:
    app: nextcloud-db
spec:
  type: ClusterIP
  ports:
  - port: 3306
    targetPort: 3306
    protocol: TCP
    name: mariadb
  selector:
    app: nextcloud-db
EOF
```
4.4 Register them: the app `dependsOn` the volume Kustomization, and the stale
"standup was removed" comment in `app/kustomization.yaml` is replaced. Dry-tested
2026-12-12. The diff is one `dependsOn` line plus the appended Kustomization in
`ks.yaml`, and the 8-line comment becomes 3 comment lines plus `db-pv/db-pvc/db-deployment`
in `kustomization.yaml`.
```bash
python3 - kubernetes/apps/office/nextcloud/ks.yaml kubernetes/apps/office/nextcloud/app/kustomization.yaml <<'EOF'
import sys, pathlib
ks, kz = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
def once(t, old, new, what):
    n = t.count(old)
    if n != 1: sys.exit(f"ABORT {what}: expected 1 match, found {n}")
    return t.replace(old, new)
t = ks.read_text()
t = once(t, "  dependsOn:\n    - name: longhorn\n      namespace: storage\n",
            "  dependsOn:\n    - name: longhorn\n      namespace: storage\n    - name: nextcloud-db-volume\n", "app dependsOn")
t += """---
# The Longhorn Volume for nextcloud-db lives in namespace `storage`, so it needs
# a Kustomization WITHOUT targetNamespace (see volume/volume.yaml).
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: &app nextcloud-db-volume
  namespace: office
spec:
  commonMetadata:
    labels:
      app.kubernetes.io/name: *app
  dependsOn:
    - name: longhorn
      namespace: storage
  path: ./kubernetes/apps/office/nextcloud/volume
  prune: true
  sourceRef:
    kind: GitRepository
    name: flux-system
    namespace: flux-system
  wait: false
  interval: 30m
  retryInterval: 1m
  timeout: 5m
"""
ks.write_text(t)
z = kz.read_text()
old = z[z.index("  # The replacement-database standup"):z.index("  - ./helmrelease.yaml\n")]
z = once(z, old,
         "  # Official-image Nextcloud MariaDB (plan bitnamilegacy-exit-nextcloud-db).\n"
         "  # Its Longhorn Volume is NOT listed here: it is owned by the separate\n"
         "  # nextcloud-db-volume Flux Kustomization (../volume, see ../ks.yaml).\n"
         "  - ./db-pv.yaml\n  - ./db-pvc.yaml\n  - ./db-deployment.yaml\n", "standup comment")
kz.write_text(z); print("OK ks.yaml + kustomization.yaml")
EOF
```

4.5 Validate, commit, then push ONLY after the subject and file list are yours (shared
worktree). `git commit --only` cannot see untracked files, so the five new files get
`git add -N` first. Otherwise the whole commit fails with "pathspec did not match".
Each line is chained, so a failed render or validation commits nothing:
```bash
kubectl kustomize kubernetes/apps/office/nextcloud/app >/dev/null \
  && kubectl kustomize kubernetes/apps/office/nextcloud/volume | grep -c 'namespace: storage' \
  && kubeconform -summary -exit-on-error -ignore-missing-schemas kubernetes/apps/office/nextcloud \
  && git add -N kubernetes/apps/office/nextcloud/volume/kustomization.yaml kubernetes/apps/office/nextcloud/volume/volume.yaml \
       kubernetes/apps/office/nextcloud/app/db-pv.yaml kubernetes/apps/office/nextcloud/app/db-pvc.yaml \
       kubernetes/apps/office/nextcloud/app/db-deployment.yaml \
  && git commit --only kubernetes/apps/office/nextcloud/ks.yaml \
       kubernetes/apps/office/nextcloud/volume/kustomization.yaml kubernetes/apps/office/nextcloud/volume/volume.yaml \
       kubernetes/apps/office/nextcloud/app/kustomization.yaml kubernetes/apps/office/nextcloud/app/helmrelease.yaml \
       kubernetes/apps/office/nextcloud/app/secrets.sops.yaml kubernetes/apps/office/nextcloud/app/db-pv.yaml \
       kubernetes/apps/office/nextcloud/app/db-pvc.yaml kubernetes/apps/office/nextcloud/app/db-deployment.yaml \
       -m "feat(nextcloud): hold app + stand up official mariadb:11.8.10 nextcloud-db (plan bitnamilegacy-exit-nextcloud-db A0)" \
  && git log -1 --format=%s && git show --stat HEAD
# subject must be the A0 subject and the stat exactly these 9 files; amend before pushing if not. Then:
git push
```
4.6 **Verify the holds and the standup reconciled.** Do not proceed on a guess.
```bash
for i in $(seq 1 90); do R=$(kubectl get deploy nextcloud -n office -o jsonpath='{.spec.replicas}/{.status.replicas}'); [ "$R" = "0/" ] && break; sleep 10; done
[ "$R" = "0/" ] && echo "HOLD LANDED: $R" || echo "NO-GO: hold not landed after 15 min (reads $R) - STOP"
#   bounded at 90 x 10 s; only "HOLD LANDED: 0/" is a GO. Known-bad proven 2026-12-14 against
#   the live (un-held) app: "NO-GO: hold not landed (reads 1/1) - STOP".
kubectl get pods -n office -l app.kubernetes.io/component=app --no-headers | wc -l              # 0
kubectl get cronjob nextcloud-cron -n office -o jsonpath='{.spec.suspend}{"\n"}'                # true
kubectl get pods -n office --no-headers | grep -c '^nextcloud-cron-.*Running'                    # 0 running cron pods
kubectl get volumes.longhorn.io nextcloud-db-data -n storage -o jsonpath='{.metadata.namespace} {.status.robustness}{"\n"}'   # storage healthy
kubectl get pvc nextcloud-db-data -n office -o jsonpath='{.status.phase}{"\n"}'                 # Bound
kubectl rollout status deploy/nextcloud-db -n office --timeout=600s
kubectl get sts nextcloud-mariadb -n office -o jsonpath='{.status.readyReplicas}{"\n"}'         # 1 - source untouched
```
If `spec.replicas` never reaches `0`, the hold did not land: stop and read
`flux get hr -n office nextcloud`. **Do not dump while the app can still write.**

5. **Source baselines with nothing writing** (app 0, cron suspended):
```bash
umask 077
kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c '
  export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"
  mariadb -uroot -N -B -e "select @@character_set_server, @@collation_server, @@innodb_file_per_table, @@transaction_isolation, @@max_connections;
    select default_character_set_name, default_collation_name from information_schema.schemata where schema_name=\"nextcloud\";
    select table_collation, count(*) from information_schema.tables where table_schema=\"nextcloud\" group by 1;
    select collation_name, count(*) from information_schema.columns where table_schema=\"nextcloud\" group by 1 order by 1;"' \
  > ~/db-dumps/nextcloud-vars-before.txt
cat ~/db-dumps/nextcloud-vars-before.txt
#   live 2026-12-23: utf8mb3 utf8mb3_general_ci 1 REPEATABLE-READ 151 / utf8mb3 utf8mb3_general_ci /
#   utf8mb4_bin 215 / NULL 793 / utf8mb4_bin 834 (the last two are COLUMN collations: table_collation
#   alone misses column-level drift; a one-column change was simulated on a copy and the diff reports it)
# table integrity baseline on the source. stderr is captured, so an auth/connect failure lands in the file
# as a non-OK line and the OK count drops to 0 (proven 2026-12-14 with a wrong password: 0 OK, 1 non-OK).
kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c '
  export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"
  mariadb-check --protocol=socket --databases nextcloud -uroot 2>&1' > ~/db-dumps/nextcloud-check-before.txt
grep -c ' OK$' ~/db-dumps/nextcloud-check-before.txt                             # MUST be 215
grep -v ' OK$' ~/db-dumps/nextcloud-check-before.txt | grep -cv '^$'             # MUST be 0
# exact row counts, all base tables (table_rows is an estimate and does not count)
kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c '
  export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"
  for T in $(mariadb -uroot -N -B -e "select table_name from information_schema.tables where table_schema=\"nextcloud\" and table_type=\"BASE TABLE\" order by table_name"); do
    printf "%s=%s\n" "$T" "$(mariadb -uroot -N -B nextcloud -e "select count(*) from \`$T\`")"
  done' > ~/db-dumps/nextcloud-rows-before.txt
wc -l < ~/db-dumps/nextcloud-rows-before.txt                                     # 215
grep -c '=$' ~/db-dumps/nextcloud-rows-before.txt                                # 0 (an empty count = a failed query)
# content checksums, all base tables
kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c '
  export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"
  mariadb -uroot -N -B -e "select concat(\"CHECKSUM TABLE nextcloud.\", table_name, \";\") from information_schema.tables where table_schema=\"nextcloud\" and table_type=\"BASE TABLE\" order by table_name" | mariadb -uroot -N -B' \
  > ~/db-dumps/nextcloud-checksum-before.txt
wc -l < ~/db-dumps/nextcloud-checksum-before.txt                                 # 215
grep -ci 'null\|error' ~/db-dumps/nextcloud-checksum-before.txt                  # 0
# the 4-byte canary
kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c '
  export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"
  mariadb -uroot -N -B nextcloud -e "select count(*) from oc_reactions where char_length(reaction) <> octet_length(reaction)"' \
  > ~/db-dumps/nextcloud-canary-before.txt
cat ~/db-dumps/nextcloud-canary-before.txt      # 6 on 2026-12-23; must be > 0 or the canary cannot fail
```

6. **Dump + fail-closed gate** (this is the `backup_gate`). Under `pipefail`, a failed
`kubectl exec` is not masked:
```bash
setopt pipefail 2>/dev/null || set -o pipefail
umask 077; D=~/db-dumps/nextcloud-$(date +%F).sql; FAIL=0
kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c '
  export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"
  mariadb-dump -uroot --default-character-set=utf8mb4 --hex-blob \
    --single-transaction --routines --triggers --events --databases nextcloud' > "$D" \
  || { echo "GATE FAIL: dump client exit status"; FAIL=1; }
chmod 600 "$D"; ls -l "$D"
tail -1 "$D" | grep -q 'Dump completed' || { echo "GATE FAIL: no 'Dump completed' trailer"; FAIL=1; }
[ "$(grep -c '^CREATE TABLE' "$D")" = "215" ] || { echo "GATE FAIL: CREATE TABLE count != 215"; FAIL=1; }
[ "$(stat -f%z "$D")" -gt 104857600 ] || { echo "GATE FAIL: dump under 100 MB (nightly gzip alone is ~113 MB)"; FAIL=1; }
# scanner positive control: the grep below MUST see a real 4-byte character
[ "$(printf '\xf0\x9f\x98\x80\n' | LC_ALL=C /usr/bin/grep -c $'[\xf0-\xf4]')" = "1" ] || { echo "GATE FAIL: 4-byte scanner is blind"; FAIL=1; }
# the canary: oc_reactions, one row per INSERT line, must carry every multi-byte row
SRC4=$(cat ~/db-dumps/nextcloud-canary-before.txt)
DUMP4=$(kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c '
  export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"
  mariadb-dump -uroot --default-character-set=utf8mb4 --hex-blob --single-transaction --skip-extended-insert \
    --no-create-info --skip-comments nextcloud oc_reactions' | LC_ALL=C /usr/bin/grep -c $'[\xf0-\xf4]')
echo "source multi-byte rows=$SRC4  oc_reactions 4-byte INSERT lines=$DUMP4"
[ "$SRC4" -gt 0 ] && [ "$DUMP4" = "$SRC4" ] || { echo "GATE FAIL: 4-byte canary mismatch - dump is LOSSY"; FAIL=1; }
[ "$(LC_ALL=C /usr/bin/grep -c $'[\xf0-\xf4]' "$D")" -gt 0 ] || { echo "GATE FAIL: full dump has no 4-byte sequences"; FAIL=1; }
[ "$FAIL" = 0 ] && echo "DUMP GATE PASS" || echo "DUMP GATE FAIL - STOP. Do not restore. Rollback R1."
```
How each line fails: on 2026-12-12 the canary without `--default-character-set=utf8mb4`
read **0** against a source count of 6. A truncated stream has no trailer. A partial
schema has fewer than 215 `CREATE TABLE`. A `/usr/bin/grep` that cannot see bytes fails
the positive control. Use `/usr/bin/grep` with `LC_ALL=C` and do not replace it with a
GNU grep from mise.

7. **Restore into nextcloud-db over stdin.** No copy lands on the pod filesystem. The
client's exit status is checked:
```bash
setopt pipefail 2>/dev/null || set -o pipefail
D=~/db-dumps/nextcloud-$(date +%F).sql
NEW=$(kubectl get pods -n office -l app=nextcloud-db -o jsonpath='{.items[0].metadata.name}')
kubectl exec -i -n office "$NEW" -- sh -c 'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; mariadb -uroot --default-character-set=utf8mb4' \
  < "$D" > ~/db-dumps/nextcloud-restore.log 2>&1
RC=$?; echo "restore rc=$RC"; tail -20 ~/db-dumps/nextcloud-restore.log
[ "$RC" = 0 ] && ! grep -q '^ERROR' ~/db-dumps/nextcloud-restore.log && echo "RESTORE OK" || echo "RESTORE FAILED - STOP. Rollback R1."
kubectl exec -n office "$NEW" -- sh -c 'ls /tmp/*.sql 2>/dev/null || echo "no dump on pod fs (expected)"'
```
(The dump's own `/*!40101 SET NAMES utf8mb4 */` header also sets the session. The client
flag is belt and braces.)

8. **Run Verification (a)-(d) now, with the app at 0 and both servers live.** Every gate
must pass, otherwise Rollback R1. This is the `restore_proof`.

9. **Repoint `dbhost`, then commit A1: cutover.**

9.1 `dbhost` first, through the notify-push pod, with the app at 0:
```bash
. ~/db-dumps/nc-lib.sh
nc_dbhost nextcloud-mariadb nextcloud-db      # MUST print "DBHOST OK (now nextcloud-db; backup ...)"
```
Anything else (`ABORT`, `FAIL`, no output): do not commit A1. Take R1.

9.2 The cutover commit. Each anchor must match exactly once. Dry-tested again 2026-12-23 on a
clone of `main` (chart 9.4.7 values, all scripts of 4.2-4.4, 9.2 and 10 in order); the
diff is `# host:` -> `host: nextcloud-db`, `wait-for-mariadb` host and echo ->
`nextcloud-db`, worker `MYSQL_HOST` -> `nextcloud-db`, the whole bundled `mariadb:` block
-> the retirement comment + `enabled: false`, and in the CronJob `DB_HOST` ->
`nextcloud-db` and `key: mariadb-password` -> `key: db-password`. The value is the same
today (hash-compared). `db-password` is the key the new server actually provisions the
user from.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
python3 - kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/backup/db-dumps/office/cronjob-nextcloud-mariadb.yaml <<'EOF'
import re, sys, pathlib
hr, cj = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
def once(t, old, new, what):
    n = t.count(old)
    if n != 1: sys.exit(f"ABORT {what}: expected 1 match, found {n}")
    return t.replace(old, new)
t = hr.read_text()
t = once(t, "      ## Database host\n      # host:\n", "      ## Database host\n      host: nextcloud-db\n", "externalDatabase.host")
t = once(t, '              until nc -z nextcloud-mariadb 3306; do\n                echo "waiting for nextcloud-mariadb:3306..."\n',
            '              until nc -z nextcloud-db 3306; do\n                echo "waiting for nextcloud-db:3306..."\n', "wait-for-mariadb")
t = once(t, "            - name: MYSQL_HOST\n              value: nextcloud-mariadb\n",
            "            - name: MYSQL_HOST\n              value: nextcloud-db\n", "worker MYSQL_HOST")
if t.count("## MariaDB chart configuration") != 1: sys.exit("ABORT mariadb block header not found exactly once")
m = re.search(r"    ##\n    ## MariaDB chart configuration\n.*?(?=\n    cronjob:\n)", t, re.S)
if not m: sys.exit("ABORT mariadb block not delimited by the cronjob: key")
t = t[:m.start()] + """    # Bundled Bitnami mariadb retired (plan bitnamilegacy-exit-nextcloud-db):
    # bitnamilegacy is an ARCHIVED registry and docker.io/bitnami/mariadb has no
    # semver tags. Security driver: F-8a63e22f. Nextcloud now uses the official
    # mariadb image in db-deployment.yaml (this folder), reached via
    # externalDatabase.host above AND the `dbhost` literal persisted in
    # config.php on the nextcloud-config PVC (chart env MYSQL_HOST is read
    # only at install). Disabling this also drops the chart's mariadb-isalive
    # initContainer. The retained volume nextcloud-mariadb (Retain) is the
    # rollback floor until the decommission follow-up.
    mariadb:
      enabled: false
""" + t[m.end():]
hr.write_text(t)
c = cj.read_text()
c = once(c, "                - name: DB_HOST\n                  value: nextcloud-mariadb\n",
            "                - name: DB_HOST\n                  value: nextcloud-db\n", "db-dump DB_HOST")
c = once(c, "                      name: nextcloud-config\n                      key: mariadb-password\n",
            "                      name: nextcloud-config\n                      key: db-password\n", "db-dump password key")
cj.write_text(c); print("OK A1: 4 helmrelease edits + 2 db-dump edits")
EOF
```

Repo corrections in the same commit (the three docs that still name the retired server;
dry-tested 2026-12-12, 4 lines):
```bash
python3 - <<'EOF'
import sys, pathlib
def once(p, old, new):
    p = pathlib.Path(p); t = p.read_text(); n = t.count(old)
    if n != 1: sys.exit(f"ABORT {p}: expected 1 match, found {n}")
    p.write_text(t.replace(old, new))
once("docs/sops/backup.md",
     "| nextcloud-mariadb | office | MariaDB 11.8 | mariadb-dump per database | app user (ALL on its own database) |",
     "| nextcloud-db (CronJob/label still `nextcloud-mariadb` for dump continuity) | office | MariaDB 11.8 (official image) | mariadb-dump per database | app user (ALL on its own database) |")
once("docs/sops/container-dependencies.md", "- `office/nextcloud` (nextcloud-mariadb, nextcloud-redis)",
     "- `office/nextcloud` (nextcloud-db, nextcloud-redis)")
once("docs/sops/container-dependencies.md", "- `nextcloud` waits for `nextcloud-mariadb` + `nextcloud-redis`",
     "- `nextcloud` waits for `nextcloud-db` + `nextcloud-redis`")
once("docs/sops/total-loss-recovery.md", "+ `nextcloud-mariadb` volume or dump |", "+ `nextcloud-db-data` volume or dump |")
print("OK docs: 4 lines")
EOF
```
Commit only if BOTH scripts printed `OK` (an `ABORT` writes nothing). Push only after the
subject and file check:
```bash
git diff --stat -- kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/backup/db-dumps/office/cronjob-nextcloud-mariadb.yaml docs/sops | tail -1
#   expect "5 files changed"; anything less means a script aborted - STOP
kubeconform -summary -exit-on-error -ignore-missing-schemas kubernetes/apps/office/nextcloud kubernetes/apps/backup/db-dumps/office \
  && git commit --only kubernetes/apps/office/nextcloud/app/helmrelease.yaml \
       kubernetes/apps/backup/db-dumps/office/cronjob-nextcloud-mariadb.yaml \
       docs/sops/backup.md docs/sops/container-dependencies.md docs/sops/total-loss-recovery.md \
       -m "feat(nextcloud): cut over to official mariadb nextcloud-db, retire bundled bitnamilegacy (plan bitnamilegacy-exit-nextcloud-db A1)" \
  && git log -1 --format=%s && git show --stat HEAD
git push   # only after the subject/stat above are exactly yours
```
Then confirm the cut landed and the rollback floor survived:
```bash
for i in $(seq 1 90); do S=$(kubectl get sts nextcloud-mariadb -n office --ignore-not-found -o name) && [ -z "$S" ] && break; S=pending; sleep 10; done
[ -z "$S" ] && echo "bundled STS removed" || echo "NO-GO: STS still present (or API unreadable) after 15 min - R2"
kubectl get hr nextcloud -n office -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # True
kubectl get deploy nextcloud -n office -o jsonpath='{.spec.replicas}{"\n"}'                              # still 0
kubectl get pvc nextcloud-mariadb -n office -o jsonpath='{.status.phase}{"\n"}'                          # Bound (kept)
kubectl get pv nextcloud-mariadb -o jsonpath='{.spec.persistentVolumeReclaimPolicy}{"\n"}'               # Retain
```

10. **Commit B: release the holds, check, leave maintenance.**
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
python3 - kubernetes/apps/office/nextcloud/app/helmrelease.yaml <<'EOF' \
  && git commit --only kubernetes/apps/office/nextcloud/app/helmrelease.yaml \
       -m "feat(nextcloud): release replatform holds (plan bitnamilegacy-exit-nextcloud-db B)" \
  && git log -1 --format=%s && git show --stat HEAD
import sys, pathlib
hr = pathlib.Path(sys.argv[1]); t = hr.read_text()
def once(t, old, new, what):
    n = t.count(old)
    if n != 1: sys.exit(f"ABORT {what}: expected 1 match, found {n}")
    return t.replace(old, new)
t = once(t, "    # HOLD (plan bitnamilegacy-exit-nextcloud-db): 0 while the DB is replatformed.\n    replicaCount: 0\n",
            "    replicaCount: 1\n", "replicaCount")
t = once(t, "        # HOLD (plan bitnamilegacy-exit-nextcloud-db): no cron.php during the cut.\n        suspend: true\n", "", "cron suspend")
hr.write_text(t); print("OK B: replicaCount 1, suspend line removed")
EOF
git push   # only after the subject/stat above are exactly yours (an ABORT commits nothing)
. ~/db-dumps/nc-lib.sh && nc_wait_replicas 1      # MUST print "APP OK: 1/1"; "APP NO-GO" -> Rollback R2
```
Do not use a bare `kubectl rollout status` here: right after the push the live spec still says 0
replicas, and it reports success at once.

The app boots in maintenance mode (persisted) on `nextcloud-db`. Check, then restart the one
consumer that parses `config.php` itself, before opening the doors:
```bash
kubectl exec -n office deploy/nextcloud -c nextcloud -- sh -c "grep -h \"'dbhost'\|'maintenance'\" /var/www/html/config/config.php"
#   MUST print 'dbhost' => 'nextcloud-db' and 'maintenance' => true
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ status'
#   installed: true, maintenance: true, version 35.0.4.3, needsDbUpgrade: false. An exception here means the DB is
#   not reachable on the literal: Rollback R2. If it ASKS for an upgrade, the restore is wrong: STOP and run
#   Rollback R2. Never `occ upgrade` / `db:add-missing-*` / `maintenance:repair` here.
kubectl rollout restart deploy/nextcloud-notify-push -n office
kubectl rollout status deploy/nextcloud-notify-push -n office --timeout=300s
```
**POINT OF NO RETURN, next command.** From here Nextcloud writes to `nextcloud-db`, and
a `git revert` back to the bundled server silently drops every write since this moment
(section 5, R3):
```bash
date -u +%FT%TZ | tee ~/db-dumps/nextcloud-cutover-at.txt
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ maintenance:mode --off'
```

11. **Run Verification (e)-(i).**

12. **Clear the marker** on success: `runbooks/update-marker.sh clear nextcloud`. Remove the
silence.

## 4) Verification

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && eval "$(mise env -s zsh 2>/dev/null)"
NEW=$(kubectl get pods -n office -l app=nextcloud-db -o jsonpath='{.items[0].metadata.name}')
```

**(a)-(d) run at step 8: app at 0, both servers live, before the cutover commit.**

```bash
# a) the standup is what the plan says
kubectl get deploy nextcloud-db -n office -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'
#   mariadb:11.8.10@sha256:2b25eed044d8a905fc485627cd479a424b44561ae5f5a39b63cc3e89edbb20d8
kubectl get volumes.longhorn.io nextcloud-db-data -n storage -o jsonpath='{.status.state} {.status.robustness}{"\n"}'   # attached healthy

# b) datadir marker + table integrity (version alone is not sufficient: SOP mariadb-major-upgrade)
kubectl exec -n office "$NEW" -- cat /var/lib/mysql/mariadb_upgrade_info; echo     # 11.8.10-MariaDB...
kubectl exec -n office "$NEW" -- sh -c 'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; mariadb-check --protocol=socket --databases nextcloud -uroot 2>&1' \
  > ~/db-dumps/nextcloud-check-after.txt
grep -c ' OK$' ~/db-dumps/nextcloud-check-after.txt                                  # MUST be 215
grep -v ' OK$' ~/db-dumps/nextcloud-check-after.txt | grep -cv '^$'                  # MUST be 0
#   Both numbers are binding. The positive count of 215 is what lets this fail on a check that never ran:
#   measured 2026-12-14 against the source with a deliberately wrong password, the OLD form (stderr not
#   captured) printed 0 non-OK lines = a false PASS; this form captures "mariadb-check: Got error: 1045:
#   Access denied ..." and reads 0 OK / 1 non-OK. A corrupt/unreadable table prints its name + "error"
#   lines, so the non-OK count goes > 0 and the OK count < 215. Line shape (live, one empty table):
#   `nextcloud.oc_talk_reminders                        OK`. Compare with ~/db-dumps/nextcloud-check-before.txt.
#   If the marker lags, upgrade over the SOCKET only: mariadb-upgrade --protocol=socket --skip-ssl (never TLS/TCP loopback).

# c) server defaults did not drift (compare to ~/db-dumps/nextcloud-vars-before.txt)
kubectl exec -n office "$NEW" -- sh -c 'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; mariadb -uroot -N -B -e "
  select @@character_set_server, @@collation_server, @@innodb_file_per_table, @@transaction_isolation, @@max_connections;
  select default_character_set_name, default_collation_name from information_schema.schemata where schema_name=\"nextcloud\";
  select table_collation, count(*) from information_schema.tables where table_schema=\"nextcloud\" group by 1;
  select collation_name, count(*) from information_schema.columns where table_schema=\"nextcloud\" group by 1 order by 1;"' \
  > ~/db-dumps/nextcloud-vars-after.txt
diff ~/db-dumps/nextcloud-vars-before.txt ~/db-dumps/nextcloud-vars-after.txt && echo "VARS IDENTICAL"
#   Any diff output is a NO-GO (R1). The last query is per-COLUMN collation: a column that came back
#   with a different collation changes a count here even when every table_collation still reads utf8mb4_bin.

# d) CONTENTS - the binding gate (restore_proof). Same commands as step 5, against the target.
kubectl exec -n office "$NEW" -- sh -c '
  export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"
  for T in $(mariadb -uroot -N -B -e "select table_name from information_schema.tables where table_schema=\"nextcloud\" and table_type=\"BASE TABLE\" order by table_name"); do
    printf "%s=%s\n" "$T" "$(mariadb -uroot -N -B nextcloud -e "select count(*) from \`$T\`")"
  done' > ~/db-dumps/nextcloud-rows-after.txt
diff ~/db-dumps/nextcloud-rows-before.txt ~/db-dumps/nextcloud-rows-after.txt && echo "ROWS: 215/215 IDENTICAL"
kubectl exec -n office "$NEW" -- sh -c '
  export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"
  mariadb -uroot -N -B -e "select concat(\"CHECKSUM TABLE nextcloud.\", table_name, \";\") from information_schema.tables where table_schema=\"nextcloud\" and table_type=\"BASE TABLE\" order by table_name" | mariadb -uroot -N -B' \
  > ~/db-dumps/nextcloud-checksum-after.txt
diff ~/db-dumps/nextcloud-checksum-before.txt ~/db-dumps/nextcloud-checksum-after.txt && echo "CHECKSUMS: 215/215 IDENTICAL"
kubectl exec -n office "$NEW" -- sh -c 'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; mariadb -uroot -N -B nextcloud -e "
  select count(*) from oc_reactions where char_length(reaction) <> octet_length(reaction)"' > ~/db-dumps/nextcloud-canary-after.txt
diff ~/db-dumps/nextcloud-canary-before.txt ~/db-dumps/nextcloud-canary-after.txt && echo "CANARY IDENTICAL ($(cat ~/db-dumps/nextcloud-canary-after.txt))"
# negative control ON THE TARGET (ours, app at 0; temporary tables die with the session):
kubectl exec -n office "$NEW" -- sh -c 'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; mariadb -uroot -N -B nextcloud -e "
  create temporary table ctl_same as select * from oc_reactions;
  create temporary table ctl_bad  as select * from oc_reactions;
  update ctl_bad set reaction = convert(convert(reaction using utf8mb3) using utf8mb4);
  select (select count(*) from ctl_bad where char_length(reaction) <> octet_length(reaction)) as canary_on_bad;
  checksum table ctl_same, ctl_bad;"'
#   canary_on_bad MUST be 0 and the two checksums MUST differ: this proves the canary and
#   CHECKSUM TABLE both see a 4-byte transcode (the 2026-08-19 corruption class). If they are
#   equal, the gate above is blind: STOP.
```

CONTENTS ASSERTION: every one of the 215 `nextcloud` base tables holds the same rows with
the same content on `nextcloud-db` as on the live source. This is measured by the exact
`count(*)` diff, the `CHECKSUM TABLE` diff and the 4-byte canary (6 multi-byte rows in
`oc_reactions`), each compared to the step-5 baseline taken with nothing writing. All three
must be silent, and the negative control must show the checksum and the canary react to a
transcode. **Any output from any diff is a NO-GO: Rollback R1.** If the checksum diff
differs while row counts and canary match, the cause could also be a checksum algorithm
difference between 11.8.3 and 11.8.10. It still fails closed. Investigate before deciding,
and never proceed on an unexplained diff.

**(e)-(i) run after step 10.**

```bash
# e) the pod lost its bitnamilegacy initContainer and gained nothing else
kubectl get deploy nextcloud -n office -o json | python3 -c "
import sys, json
s = json.load(sys.stdin)['spec']['template']['spec']
for c in s.get('initContainers', []): print('INIT', c['name'], c['image'])
for c in s['containers']: print('MAIN', c['name'], [e.get('value') for e in c.get('env', []) if e['name']=='MYSQL_HOST'])"
#   expect INIT exactly wait-for-mariadb, wait-for-redis, install-openclaw-mail (the 9.4.7 render, 2026-12-23);
#   NO mariadb-isalive; MYSQL_HOST nextcloud-db on BOTH nextcloud and worker.
kubectl get deploy nextcloud -n office -o jsonpath='{.spec.template.spec.initContainers[0].command[2]}' | grep -c 'nc -z nextcloud-db 3306'   # 1

# f) no bitnamilegacy container left in office
kubectl get pods -n office -o json | python3 -c "
import sys, json
h=[(p['metadata']['name'],c['image']) for p in json.load(sys.stdin)['items'] for c in p['spec'].get('containers',[])+p['spec'].get('initContainers',[]) if 'bitnamilegacy' in c['image']]
print('bitnamilegacy containers in office:', len(h), h)"                             # 0
#   (baseline >= 1 from pre-check h; this 0 is only meaningful against that baseline:
#   3 -> 0 is the pass, 0 -> 0 proves nothing and is a FAIL of this gate)

# g) THE application check
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ status'   # maintenance false, needsDbUpgrade false, 35.0.4
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c \
  'php occ status; php occ user:list | wc -l; php occ app:list' > ~/db-dumps/nextcloud-app-after.txt
diff <(grep -v -i 'maintenance' ~/db-dumps/nextcloud-app-baseline.txt) <(grep -v -i 'maintenance' ~/db-dumps/nextcloud-app-after.txt) && echo "APP STATE IDENTICAL"
#   user count, every app and its enabled/disabled state (openclaw_mail Enabled) must match the pre-check.
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ db:add-missing-indices --dry-run' \
  | grep '^CREATE INDEX' | sort | diff ~/db-dumps/nextcloud-indices-baseline.txt - && echo "INDEX STATE IDENTICAL"
#   DRY RUN only, never run it for real in this window. An EXTRA line means the restore lost an index: NO-GO. The 8
#   baseline lines are 35.0.4's own optional indices, not a defect of this plan.
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ notify_push:self-test'   # all checks green (6 on 2026-12-23)
#   The APP STATE diff above is binding on its own: against an unreachable DB `occ status/user:list/app:list`
#   error out, so the diff is non-empty and "APP STATE IDENTICAL" is not printed.
# Log gate: Nextcloud logs to the FILE /var/www/html/data/nextcloud.log (config.php `logfile`, loglevel 2,
# JSON lines, `time` ISO-8601 +00:00), NOT to stdout - `kubectl logs` shows Apache access lines only and
# cannot see a stale-dbhost error. Read the file, keep entries at/after the cutover, match the whole entry:
kubectl exec -n office deploy/nextcloud -c nextcloud -- tail -n 5000 /var/www/html/data/nextcloud.log | python3 -c '
import sys, json, datetime as dt
cut = dt.datetime.fromisoformat(open(sys.argv[1]).read().strip().replace("Z", "+00:00"))
L = [json.loads(l) for l in sys.stdin if l.strip()]
s = [x for x in L if dt.datetime.fromisoformat(x["time"].replace("Z", "+00:00")) >= cut]
bad = [x for x in s if any(k in json.dumps(x).lower() for k in ("sqlstate", "getaddrinfo", "nextcloud-mariadb"))]
print("lines read", len(L), "| entries since cut", len(s), "| db errors", len(bad))
for x in bad[:3]: print("  ", x["time"], x.get("app"), str(x.get("message"))[:100])
sys.exit(0 if L and not bad else 1)' ~/db-dumps/nextcloud-cutover-at.txt && echo "LOG GATE PASS" || echo "LOG GATE FAIL"
#   PASS = "LOG GATE PASS": a NON-EMPTY read (lines read > 0) AND db errors == 0. "entries since cut" may be 0
#   (loglevel 2 is quiet). Fails closed on: an empty read (missing file / failed exec), a non-JSON line, a
#   missing cutover file. Dry-tested 2026-12-14 on the live file (5000 lines, 0 matches in the whole tail):
#   live -> PASS; + one synthetic stale-dbhost entry ("SQLSTATE[HY000] [2002] ... getaddrinfo for
#   nextcloud-mariadb failed") after the cut -> FAIL with db errors 1; same entry BEFORE the cut -> ignored;
#   empty input -> FAIL; a garbage line -> FAIL. In a rollback use the revert time instead: write
#   `date -u +%FT%TZ > ~/db-dumps/nextcloud-revert-at.txt` once the app is back and pass that file instead.

# h) operator smoke test - the paths that fail silently:
#    1. web UI: file tree renders with real content, a thumbnail loads
#    2. upload, rename, delete, restore from trash (locking + filecache writes)
#    3. Mail: accounts list, a folder loads (benign IMAP errors: memory project_nextcloud_mail_account_quirks)
#    4. Calendar and Contacts open; 5. a desktop/mobile client syncs
#    6. sidecars reconnected:
kubectl logs -n office deploy/nextcloud-notify-push --since=15m | tail -5
kubectl logs -n office deploy/nextcloud-mcp --since=15m | tail -5
#    7. OpenClaw's draft route (openclaw_mail custom app) still answers.

# i) the backup chain covers the NEW server (next morning, before deleting the dump)
kubectl get volumes.longhorn.io nextcloud-db-data -n storage -o jsonpath='{.metadata.labels.recurring-job-group\.longhorn\.io/default} {.status.lastBackupAt}{"\n"}'
#   "enabled <timestamp after cutover>" - Longhorn adds the default group label itself (as on paperless-db-data)
kubectl logs -n office -l app=db-dump-nextcloud-mariadb -c dump --tail=5 | grep -E 'host=nextcloud-db|OK   nextcloud|RESULT'
#   host=nextcloud-db, "OK   nextcloud: <bytes>", RESULT ok. The 50%-shrink guard compares against the old server's
#   dumps in the same directory, so a wrong/empty restore would also be quarantined as .suspect here.
```

CONTROL: alertname DbDumpInstanceFailed — must NOT fire for `dbinstance=nextcloud-mariadb`
after the first 21:51 UTC run following the cut. It fires on login refused or host
unreachable, which is exactly what a CronJob still aimed at the removed Service prints.

CONTROL: alertname DbDumpRunFailed — must NOT fire for `database=nextcloud`. It fires on a
failed or `.suspect` (under 50% of the previous) dump, which is what an empty or partial
`nextcloud-db` would produce.

CONTROL: metric db_dump_last_success_timestamp_seconds — the
`{dbinstance="nextcloud-mariadb",database="nextcloud"}` series must advance past
`~/db-dumps/nextcloud-cutover-at.txt` within 36 h.

CONTROL: alertname LonghornVolumeDegraded — must NOT fire for `nextcloud-db-data` (new
2-replica volume) or `nextcloud-mariadb` (the rollback floor).

CONTROL: alertname EtcdLeaseRenewalErrorsHigh — must not be firing at the pre-check 2a GO.
If it starts firing mid-window, pause before the restore and before each commit.

Success = the (d) diffs silent before A1; (e)-(g) as stated; no bitnamilegacy container in
`office`; the dbhost literal `nextcloud-db`; the index list unchanged; the first nightly dump of `nextcloud-db` OK and
the first Longhorn backup of `nextcloud-db-data` present (i), after which section 3b's
dump removal may run.

## 5) Rollback

Three regimes, by how far the window got. Storage safety holds throughout:
`nextcloud-mariadb` and `nextcloud-db-data` are `longhorn-static`, reclaim `Retain`, and not
CIFS. **Delete neither in this window.** Before ANY PVC delete, run the pre-flight one-liner
in `docs/sops/storage-safety.md`.

Every regime starts by putting the `dbhost` literal back, **before** any revert or hold is pushed.
`nc_dbhost` runs in the notify-push pod, so it works with the app at 0 replicas. An app that
boots on a dead `dbhost` cannot be repaired with `occ` (section 1). `git revert` refuses to run if
another session has staged changes to the same files: clear that up first, never force it. The
revert orders below were dry-run on a clone 2026-12-23: no conflict, and the tree returns to
exactly the A0 state, then exactly the original.

**R1: before commit A1 (steps 4-9.1 failed).** The source was never touched.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && . ~/db-dumps/nc-lib.sh
nc_dbhost nextcloud-db nextcloud-mariadb      # MUST print "DBHOST OK (...)"; "already nextcloud-mariadb" if 9.1 never ran
git revert --no-edit <A0-sha> && git log -1 --format=%s && git push
#   Flux prunes deploy/svc nextcloud-db and the PV/PVC; the Longhorn Volume survives (prune: disabled) - leave it,
#   record it, and remove it deliberately later. App back to 1 replica, cron unsuspended.
nc_wait_replicas 1                            # MUST print "APP OK: 1/1"
kubectl rollout restart deploy/nextcloud-notify-push -n office && kubectl rollout status deploy/nextcloud-notify-push -n office --timeout=300s
date -u +%FT%TZ > ~/db-dumps/nextcloud-revert-at.txt
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ maintenance:mode --off; php occ status'
```
Confirmed back = `occ status` maintenance false on 35.0.4 and Verification (g) against the
untouched source (log gate with `~/db-dumps/nextcloud-revert-at.txt`, see (g)).

**R2: after A1, before maintenance-off (steps 9.2-10 failed).** Nothing has written to
`nextcloud-db` and the source PVC was never opened by another binary. Order matters: literal,
then the revert that brings the source back, then the hold release.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && . ~/db-dumps/nc-lib.sh
# 1. the literal, FIRST. GATE: do not push anything unless this prints "DBHOST OK (...)".
nc_dbhost nextcloud-db nextcloud-mariadb
# 2. source back, app still (or again) held at 0. Reverting B re-applies both holds.
git revert --no-edit <B-sha-if-pushed> <A1-sha> && git log -2 --format=%s && git push
#   reverting A1 brings the bundled StatefulSet back on the UNTOUCHED PVC nextcloud-mariadb, restores the
#   worker/wait-for host, the db-dump host/key and the docs.
nc_wait_source                                # MUST print "SOURCE OK"
kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- sh -c 'export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"; mariadb -uroot -N -B -e "
  select version(); select count(*) from information_schema.tables where table_schema=\"nextcloud\";"'   # 11.8.3, 215
#   then re-run the row-count block of step 5 into ~/db-dumps/nextcloud-rows-revert.txt:
#   diff ~/db-dumps/nextcloud-rows-before.txt ~/db-dumps/nextcloud-rows-revert.txt   # MUST be silent
# 3. release: revert A0 (app to 1, cron unsuspended, nextcloud-db pruned, its Longhorn Volume kept)
git revert --no-edit <A0-sha> && git log -1 --format=%s && git push
nc_wait_replicas 1                            # MUST print "APP OK: 1/1"
# 4. notify-push re-reads config.php only at start, so restart it AFTER the app is back
kubectl rollout restart deploy/nextcloud-notify-push -n office && kubectl rollout status deploy/nextcloud-notify-push -n office --timeout=300s
# 5. doors open (maintenance mode has been persisted since step 3)
date -u +%FT%TZ > ~/db-dumps/nextcloud-revert-at.txt
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ maintenance:mode --off; php occ status'
```
Confirmed back = the row diff silent and Verification (g) passes on 35.0.4 (log gate with
`~/db-dumps/nextcloud-revert-at.txt`; `notify_push:self-test` all green).

**R3: after maintenance-off (the point of no return).** Nextcloud has written to
`nextcloud-db`. **A plain `git revert` silently drops every write since
`~/db-dumps/nextcloud-cutover-at.txt`.** First decide whether to fix forward, which is the
default for anything short of data damage. To go back:
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && . ~/db-dumps/nc-lib.sh; setopt pipefail 2>/dev/null || set -o pipefail; umask 077
# 1. maintenance ON while the app still runs, then the literal. GATE: "DBHOST OK (...)" before anything is pushed.
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ maintenance:mode --on'
nc_dbhost nextcloud-db nextcloud-mariadb
# 2. hold: reverting B is exactly the hold of 4.2. Record this commit as <HOLD-sha>.
git revert --no-edit <B-sha> && git log -1 --format='%h %s' && git push
#    now run the bounded HOLD loop of step 4.6 plus its two cron checks: "HOLD LANDED: 0/", suspend true, 0 running.
# 3. contents of the CURRENT server with nothing writing, then the dump
nc_contents() {   # $1 pod  $2 container  $3 output file; works on both images' password forms
  kubectl exec -n office "$1" -c "$2" -- sh -c '
    export MYSQL_PWD="${MARIADB_ROOT_PASSWORD:-$(cat "$MARIADB_ROOT_PASSWORD_FILE" 2>/dev/null)}"; Q="mariadb -uroot -N -B"
    T=$($Q -e "select table_name from information_schema.tables where table_schema=\"nextcloud\" and table_type=\"BASE TABLE\" order by table_name")
    for t in $T; do printf "%s=%s\n" "$t" "$($Q nextcloud -e "select count(*) from \`$t\`")"; $Q -e "checksum table nextcloud.\`$t\`"; done
    printf "canary=%s\n" "$($Q nextcloud -e "select count(*) from oc_reactions where char_length(reaction) <> octet_length(reaction)")"' > "$3"; }
NEW=$(kubectl get pods -n office -l app=nextcloud-db -o jsonpath='{.items[0].metadata.name}')
nc_contents "$NEW" mariadb ~/db-dumps/nextcloud-contents-postcut.txt
wc -l < ~/db-dumps/nextcloud-contents-postcut.txt                       # 431 = 215 counts + 215 checksums + canary
grep -cE '=$|NULL|ERROR' ~/db-dumps/nextcloud-contents-postcut.txt      # MUST be 0
D=~/db-dumps/nextcloud-postcut-$(date +%F).sql
kubectl exec -n office "$NEW" -- sh -c 'export MYSQL_PWD="$MARIADB_ROOT_PASSWORD"; mariadb-dump -uroot --default-character-set=utf8mb4 \
  --hex-blob --single-transaction --routines --triggers --events --databases nextcloud' > "$D" && tail -1 "$D" | grep 'Dump completed' \
  && [ "$(grep -c '^CREATE TABLE' "$D")" = 215 ] && [ "$(LC_ALL=C /usr/bin/grep -c $'[\xf0-\xf4]' "$D")" -gt 0 ] \
  && echo "POSTCUT DUMP PASS" || echo "POSTCUT DUMP FAIL - STOP (nextcloud-db still holds everything)"
# 4. source server back (app stays held)
git revert --no-edit <A1-sha> && git log -1 --format=%s && git push
nc_wait_source                                # MUST print "SOURCE OK"
# 5. restore over the OLD server: --databases + DROP TABLE IF EXISTS replace every table
kubectl exec -i -n office nextcloud-mariadb-0 -c mariadb -- sh -c 'export MYSQL_PWD="$(cat "$MARIADB_ROOT_PASSWORD_FILE")"; mariadb -uroot --default-character-set=utf8mb4' \
  < "$D" > ~/db-dumps/nextcloud-restore-back.log 2>&1; echo "rc=$?"; grep -c '^ERROR' ~/db-dumps/nextcloud-restore-back.log   # rc=0 and 0
nc_contents nextcloud-mariadb-0 mariadb ~/db-dumps/nextcloud-contents-restored.txt
diff ~/db-dumps/nextcloud-contents-postcut.txt ~/db-dumps/nextcloud-contents-restored.txt && echo "CONTENTS IDENTICAL"
#    Any diff: STOP with the app held. nextcloud-db is still live and intact.
# 6. release the hold (nextcloud-db stays deployed as the evidence copy; do NOT revert A0 here)
git revert --no-edit <HOLD-sha> && git log -1 --format=%s && git push
nc_wait_replicas 1                            # MUST print "APP OK: 1/1"
kubectl rollout restart deploy/nextcloud-notify-push -n office && kubectl rollout status deploy/nextcloud-notify-push -n office --timeout=300s
date -u +%FT%TZ > ~/db-dumps/nextcloud-revert-at.txt
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ maintenance:mode --off; php occ status'
```
Confirmed back = `CONTENTS IDENTICAL` and Verification (g) with the revert timestamp.

If `nextcloud-mariadb` itself is damaged: restore the step-6 dump into a fresh datadir on
the previous image (`docs/sops/mariadb-major-upgrade.md` §Rollback Plan), or else the
Longhorn backup from pre-check 2c (`docs/sops/backup.md` §Restore from Backup -> §Bind
Restored Volume to Application). `nextcloud-config` and `nextcloud-data` are never touched
by this plan except the `dbhost` line, and every change of it left a
`config.php.backup.<timestamp>` in the same directory.

**Stuck maintenance mode** after any regime: `occ config:system:set maintenance --value=false --type=boolean`
(memory `project_nextcloud_upgrade_mailapp` has the Mail custom_app recovery).

## 6) Interference notes

- **Duration, itemised (1053 MB schema, the nightly dump of it took 76 s on 2026-12-22):**
  pre-checks 10, maintenance + A0 + reconcile + image pull + datadir init 12, source baselines
  (215 counts + 215 checksums + mariadb-check over 1 GB) 8, dump + gate 6, restore 12,
  Verification (a)-(d) 12, dbhost + A1 + reconcile 6, B + boot + notify-push 8, (e)-(h) 8.
  That is about 82, so **90 minutes**. It fits both attended slots (usable 160 min on Saturday,
  220 on Sunday), and `exclusive: true` needs the slot empty. Never `nightly`: HUMAN-GATED, risk
  high, shared storage.
- **Reachable slots (plan set read 2026-12-23):** sat-attended 2026-12-26 is empty, but see the
  next bullet. sun-attended 2026-12-27, sat 2027-01-02, sun 01-03, sat 01-09, sun 01-10 and sat
  01-16 all hold plans. **The first clean slot after `longhorn-priority-class-critical` is
  sun-attended 2027-01-17.** The scheduler decides.
- **Order against `longhorn-priority-class-critical` (vetted, sun-attended 2026-12-27).** Its
  tiered shutdown script names `("office", "nextcloud-mariadb")` in the data tier. If this plan
  lands first, that object is gone and `office/nextcloud-db` is missing from the tier, so that
  plan must be edited and re-reviewed. Letting it go first avoids that.
- **`flux-oci-chart-sources` stage 5** has a gate worded around the MariaDB StatefulSet of this
  release. If this plan lands first, that gate must be re-pointed to `deployment/nextcloud-db`.
- **The Nextcloud app stream:** 35.0.4 / chart 9.4.7 landed 2026-12-21. A later Nextcloud bump
  **must not share this window or land between A0 and B**. Whichever lands second re-verifies its
  premises and baselines. An app bump runs forward-only `occ upgrade`, so it would also void the
  rollback comparison against the retained source volume.
- **etcd history:** `EtcdLeaseRenewalErrorsHigh` fired around 2026-12-12 (1,000-1,300 failed
  lease calls per 6 h that week; etcd shares the NVMe with Longhorn). It has since calmed:
  84 in the 6 h to 2026-12-14 ~09:00 against the alert's 500 threshold, alert `inactive`.
  The restore is still a sustained ~1 GB Longhorn write onto 2 replicas, so the
  pre-check 2a GO gate stays as written. Each `conflicts_with` entry carries its own reason in the
  frontmatter. `exclusive: true` already keeps every other plan out of this slot.
- **Longhorn `auto-delete-pod-when-volume-detached-unexpectedly` is TRUE since 2026-12-12.**
  An unexpected detach of `nextcloud-db-data` mid-restore makes Longhorn delete the pod.
  The restore then fails with a non-zero rc (gate in step 7). Re-run the restore into a
  re-initialised datadir only after confirming the datadir is empty, or take R1.
- **After the cut**, `nextcloud-mariadb` sits Bound with no consumer. `LonghornVolumeDetached`
  does not fire for that (it joins on pod references), and it is the rollback floor.
  Retire it in a follow-up decommission after 7 clean days. That follow-up also removes the
  now-unused `mariadb-password` / `mariadb-replication-password` / `mariadb-root-password`
  keys and the Renovate disable rule for `bitnamilegacy/mariadb`.
- **Renovate will start tracking `mariadb:11.8.10`** in `db-deployment.yaml`. It proposes
  11.8.x patches (deny-listed `*mariadb*`, so planned) and 12.x/13.x majors. Nextcloud 35
  supports only 11.8 or 12.3. A 13.x proposal must never be taken, and 12.3 is its own
  datadir-major plan (`docs/sops/mariadb-major-upgrade.md`, official-image path).
- **Coverage will keep listing** `bitnamilegacy/mariadb 11.8.3 -> 12.0.2` under `needs_plan`
  until the cut. That row is not deliverable by any plan, because the remedy removes the
  image rather than bumping it. It disappears once the image is gone from the manifests.
- Downstream noise while Nextcloud is down: `nextcloud-notify-push` (reconnect loop after
  A1 until its restart in step 10), `nextcloud-metrics`, `nextcloud-mcp`, `nextcloud-whiteboard`, and
  OpenClaw's draft path through `openclaw_mail`. No manual restarts are needed other than
  notify-push in step 10.
- **Out of scope, and must stay out:** the Nextcloud image/chart (35.0.4 / 9.4.7), the 8 optional
  indices `db:add-missing-indices` would add, any `occ`
  migration helper, the utf8mb3 -> utf8mb4 server-default change, a MariaDB major
  (12.3/13.x), rotating the app password (`db-password`, persisted in `config.php`), and
  deleting `nextcloud-mariadb`. Each is its own plan.
