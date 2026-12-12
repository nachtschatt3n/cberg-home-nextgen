---
plan_id: nextcloud-12.0.2
component: nextcloud
pr: 479
kind: image
current: "11.8.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31"
target: "12.0.2"
# RECOMMENDATION (see 1.3): DO NOT TAKE THIS TARGET. Part A (decline + redirect) is the plan.
# Part B (the in-place bitnamilegacy 11.8 -> 12.0 upgrade) is written out only so an operator
# override is executable and safe, not because it is advised.
update_type: major                    # MariaDB server major 11.8 -> 12.0 (data-dir conversion, one-way)
risk: high                            # Part B: one-way datadir conversion under the household file server's DB.
                                      # Part A alone is risk-free (no cluster change).
est_duration_min: 20                  # Part A: ~20. Part B (override only): ~75, see 3B.
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/nextcloud                     # Part B only: mariadb.image.tag one line
    - statefulset/nextcloud-mariadb             # Part B only: image roll, datadir converted in place
    - pvc/nextcloud-mariadb                     # Part B only: datadir converted IN PLACE (one-way)
    - deployment/nextcloud                      # Part B only: quiesced (scale 0) for the duration
    - deployment/nextcloud-notify-push          # Part B only: restarts with the stack
    - deployment/nextcloud-metrics              # Part B only: restarts with the stack
    - "file: .github/renovate.json5"            # Part A: add a packageRule (repo only, no cluster effect)
  shared: [storage]                             # Part B perturbs a Longhorn volume that has no second copy
                                                # except Longhorn backups + the dump this plan takes
depends_on: []
conflicts_with: [bitnamilegacy-exit-nextcloud-db, nextcloud-mcp-0.204.0]
                                                # bitnamilegacy-exit-nextcloud-db (status blocked) edits the SAME
                                                # helmrelease mariadb block and replaces the SAME statefulset; the two
                                                # are alternatives, never both. nextcloud-mcp-0.204.0 touches the
                                                # office namespace's Nextcloud-facing pods whose verification reads
                                                # Nextcloud; Part B takes Nextcloud down. Declared one-sided here:
                                                # --validate checks refs resolve, not reciprocity, and I may write
                                                # only this file - add the reverse ref when this plan is vetted.
exclusive: false
security_ref: F-8a63e22f
capability_change: false                        # same MariaDB behaviour class; no new feature/route/API/exposure
rollback_class: backup-restore                  # Part B is forward-only (datadir). HUMAN-GATED: no backup_gate named.
finding_refs: [F-8a63e22f, F-46ece679]          # F-8a63e22f security (fixable-CVE bump); F-46ece679 version (the PR itself)
review: null
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - Part A (decline + redirect) done 2026-11-08: PR #479 closed, renovate rule 2377ab55f; Part B (EOL 12.0) declined; remedy stays bitnamilegacy-exit-nextcloud-db
window: null                                    # requested: sun-attended (Part B only). Part A needs no window.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/mariadb-major-upgrade.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn.md
generated: "2026-11-08"
premises:
  # Run from the REPO ROOT. All measured 2026-11-08; each can FAIL (value changes if state drifts).
  - id: live-sidecar-still-on-11.8.3-digest
    why: >-
      The plan is written against 11.8.3@ada2a782. If the statefulset already runs something else
      (e.g. the exit plan ran) this plan is moot. Reads the LIVE object, not the manifest.
    run: kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "bitnamilegacy/mariadb:11.8.3@sha256:ada2a782"
  - id: manifest-pin-is-11.8.3-exactly-once
    why: >-
      Part B step 3B.4 rewrites exactly one line. 0 = already changed / reshaped; 2 = ambiguous.
    run: 'grep -c "tag: 11.8.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31" kubernetes/apps/office/nextcloud/app/helmrelease.yaml'
    expect_exact: "1"
  - id: renovate-has-no-bitnamilegacy-rule-yet
    why: >-
      Part A adds the rule. 0 now (measured 2026-11-08); after Part A this reads 1 and the premise
      correctly stops passing, which is the signal Part A is done.
    run: grep -c bitnamilegacy .github/renovate.json5
    expect_exact: "0"
  - id: exit-plan-is-still-blocked-not-executed
    why: >-
      The redirect target. If bitnamilegacy-exit-nextcloud-db has become executed/vetted the advice in
      1.3 changes (nothing left to redirect to / nothing to decline).
    run: 'grep -c "^status: blocked" runbooks/maintenance/plans/bitnamilegacy-exit-nextcloud-db.md'
    expect_exact: "1"
  - id: nextcloud-app-image-is-35.0.2
    why: >-
      The compatibility reading in 1.2 is against Nextcloud 35. A different major re-opens it.
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "nextcloud:35.0.2"
---

# nextcloud-12.0.2 — Nextcloud MariaDB sidecar, bitnamilegacy/mariadb 11.8.3 -> 12.0.2 (PR #479)

## 1. Summary & why held

### 1.1 What this is

Renovate PR #479 (`feat(container)!: Update docker.io/bitnamilegacy/mariadb (11.8.3 -> 12.0.2)`,
branch `renovate/docker.io-bitnamilegacy-mariadb-12.x`, labels `type/major`) bumps the MariaDB
sidecar of the Nextcloud chart: `kubernetes/apps/office/nextcloud/app/helmrelease.yaml` line 452,
`mariadb.image.tag` (statefulset `office/nextcloud-mariadb`, PVC `nextcloud-mariadb`, 5Gi, Longhorn
static, 2 replicas, ~1.4 GB datadir). It was pinned to 11.8.3 on 2026-11-03 (`e58e62e4`, F-96bf2bcd)
with the explicit note "12.0.x is a non-LTS major jump, deliberately not taken".

It is held by two deny rules (`runbooks/auto-update-policy.yaml`): `*mariadb*` (max: patch) and
`*nextcloud*` (chart+image lockstep, occ migrations, Mail custom_app / stuck-maintenance trap).

### 1.2 Measured facts (live, 2026-11-08)

| Fact | Value | Why it matters |
|---|---|---|
| live server | `11.8.3-MariaDB` | matches pin |
| datadir marker `/bitnami/mariadb/data/mariadb_upgrade_info` | **`11.3.2-MariaDB`** | the Bitnami entrypoint has NEVER run `mariadb-upgrade` across 11.3 -> 11.8 (the documented skip, `docs/sops/mariadb-major-upgrade.md`). System tables are old-format TODAY, before any 12.0 bump. A further major stacks a second skipped upgrade on the first. |
| server default charset | `utf8mb3` / `utf8mb3_general_ci` | NOT the storage encoding |
| `nextcloud` tables | 214, **all `utf8mb4_bin`** | the dump MUST use `--default-character-set=utf8mb4` or 4-byte data is silently flattened to `?` (this destroyed the 2026-08-19 exit attempt) |
| `oc_filecache` rows | 35030 | baseline canary for restore proofs |
| Longhorn volume | `nextcloud-mariadb` attached/healthy, `lastBackupAt` 2026-11-08T00:25Z | the daily 23:00 UTC backup is the floor |
| statefulset updateStrategy | RollingUpdate (single replica, StatefulSet: no multi-attach lottery) | fine |
| Nextcloud | image 35.0.2, chart 9.4.1 | |

**Version compatibility.** Nextcloud's admin manual (system_requirements, master) lists supported
databases as `MariaDB 10.11 / 11.4 / **11.8** / 12.3 (recommended)`. **12.0 is not on the list.**
MariaDB's own lifecycle (endoflife.date): 12.0 GA 2025-08-07, **EOL 2025-11-18** (rolling, short
term); 11.8 LTS supported to 2028-06-04; 12.3 LTS supported to 2029-06-12. So 12.0.2 is both
unsupported by Nextcloud 35 and already end-of-life upstream.

### 1.3 Why the PR should be DECLINED, not executed (explicit recommendation)

1. **bitnamilegacy is frozen.** `bitnamilegacy/mariadb:12.0.2` was pushed 2025-08-23, the same
   batch as the current 11.8.3 (index digest `ada2a782...` pushed 2025-08-23T00:17Z; `12.0.2`
   `888cdaae...` 2025-08-23T00:11Z). Hub shows no later tag in that repo. It is an archived catalog
   that "receives no updates or patches, ever" (`bitnamilegacy-exit-nextcloud-db` 1).
2. **It does not remediate F-8a63e22f.** That finding says "newer upstream tag available, bump the
   image". The "newer tag" is a same-day build of the same frozen base on an EOL branch, so the
   bump trades a supported LTS for an unsupported short-term release with no expected CVE gain.
   **Repo correction owed to the security check:** `_newer_upstream_tag_exists()` (security-check.py)
   must not count a newer tag in an archived registry whose build date equals the current tag's
   as "newer upstream"; here it manufactures a fixable-CVE finding whose only action (this PR)
   is wrong. Measure the claim against the live finding before editing the check.
3. **The real remedy already has a plan.** `bitnamilegacy-exit-nextcloud-db` (status `blocked`,
   rolled back 2026-08-19 on the 4-byte dump defect, 3c there) moves the DB to the Docker Official
   `mariadb` image on the 11.8 LTS line with a new volume. That is the answer to "leave
   bitnamilegacy"; this PR is the wrong direction (stays on the archived registry).
4. **Recommended target when that plan is unblocked: official `mariadb:11.8.x` (as written
   there) or `mariadb:12.3.x`.** 12.3 is Nextcloud-recommended and LTS to 2029, and
   `paperless-db` already runs the official image (13.0.2, executed 2026-10-21) so the pattern is
   proven here. Taking 12.3 in the same move would add a second major on top of the replatform;
   the exit plan deliberately made "image and nothing else" its invariant. Recommend: exit plan
   first on 11.8.x (unchanged invariant), 11.8 -> 12.3 as a later separate plan on the official
   image (where `MARIADB_AUTO_UPGRADE=1` actually runs `mariadb-upgrade`). That is an operator
   preference, not decided here.
5. **The dormant marker problem rides along either way.** Because the datadir marker still says
   11.3.2, whichever path is chosen must run `mariadb-upgrade --protocol=socket --skip-ssl` once
   (or get it for free by restoring the dump into a fresh datadir, which is what the exit plan does).

**Decision for this plan:** Part A (decline + redirect). Part B is the operator-override path.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
set -u
# a) PR still open and still the same bump
gh pr view 479 --json state,title,headRefName --jq '.state + " " + .title'
#    PASS: OPEN + title contains 11.8.3 -> 12.0.2.  FAIL (merged/closed/retargeted): stop, re-plan.
# b) nothing else changed the pin since this plan (prints the one pin line)
grep -n "tag: " kubernetes/apps/office/nextcloud/app/helmrelease.yaml | sed -n '1,10p'
#    PASS: contains the line 'tag: 11.8.3@sha256:ada2a782...'  (premise manifest-pin-is-11.8.3-exactly-once)
# c) registry claim: no bitnamilegacy mariadb tag newer than 12.0.2 / later than 2025-08-23
curl -s "https://hub.docker.com/v2/repositories/bitnamilegacy/mariadb/tags?page_size=3&ordering=last_updated" \
  | python3 -c "import sys,json; [print(t['name'],t['last_updated']) for t in json.load(sys.stdin)['results']]"
#    PASS: newest last_updated is 2025-08-23. FAIL (a 2026 date): the repo is NOT frozen - re-open 1.3 point 1-2.
# d) Part B ONLY: Flux healthy, backup fresh, Nextcloud healthy
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
kubectl get volume.longhorn.io nextcloud-mariadb -n storage -o jsonpath='{.status.robustness} {.status.lastBackupAt}{"\n"}'
#    PASS: healthy + lastBackupAt within 24h. (CronJob storage/daily-backup-all-volumes 23:00 UTC.)
kubectl exec -n office deploy/nextcloud -c nextcloud -- php occ status
#    PASS: maintenance: false
```

## 3. Steps

### 3A. Decline + redirect (RECOMMENDED; repo only, no window, no cluster change)

1. Close the PR with the reason (do not merge):
   ```bash
   gh pr close 479 --comment "Declined: 12.0 is EOL upstream (2025-11-18) and not on Nextcloud 35's supported list (11.8/12.3); bitnamilegacy is a frozen archive so this is not a fix for F-8a63e22f. Remedy is plan bitnamilegacy-exit-nextcloud-db (official mariadb image). Plan: nextcloud-12.0.2."
   ```
2. Stop Renovate re-opening it: add ONE rule to `packageRules` in `.github/renovate.json5`
   (hand edit, JSON5 comments allowed; place near the other rules):
   ```json5
   {
     "description": ["bitnamilegacy is an archived registry (frozen 2025-08-23): no update from it is a real update. Leave via plan bitnamilegacy-exit-nextcloud-db, not by bumping."],
     "matchPackageNames": ["docker.io/bitnamilegacy/mariadb", "bitnamilegacy/mariadb"],
     "enabled": false
   }
   ```
   Validate it parses: `npx --yes json5@2.2.3 .github/renovate.json5 > /dev/null && echo PARSE_OK`
   (renovate-config-validator is not installed on this Mac - measured). Confirm after the next
   Renovate run that PR #479's branch is not recreated.
3. Do NOT touch the manifest, the statefulset or the PVC.
4. Feed the correction in 1.3 point 2 to the finding: record on F-8a63e22f that the action is
   "decline; remedy = bitnamilegacy-exit-nextcloud-db" via
   `runbooks/policy-cli.py finding detail F-8a63e22f` (detail stays in the DB, not in git).
5. Commit with `git commit --only .github/renovate.json5 -F <msgfile>`, then confirm
   `git log -1 --format=%s` is YOUR subject before pushing.

### 3B. Operator-override ONLY: in-place bitnamilegacy 11.8.3 -> 12.0.2 (NOT recommended)

Run attended in sun-attended, operator present, ONLY after an explicit GO that acknowledges 1.3.
Use zsh-safe literal paths (separate blocks; no path lists in scalars).

1. **Quiesce Nextcloud** (Flux would otherwise restore replicas): `flux suspend helmrelease nextcloud -n office`
   then `kubectl scale deploy nextcloud nextcloud-notify-push nextcloud-metrics -n office --replicas=0`
   and suspend `cronjob/nextcloud-cron`:
   `kubectl patch cronjob nextcloud-cron -n office -p '{"spec":{"suspend":true}}'`. Wait for the
   cron pods to finish. Writes after the baseline would not be in the dump.
2. **Baseline** (literal `~/db-dumps`, `umask 077`, `chmod 700`): record `select table_name,
   table_rows` is NOT exact - take exact `select count(*)` per table for the 214 tables, the
   `oc_filecache` count (expect 35030 if nothing wrote), `@@version`, and the table_collation
   histogram (expect `utf8mb4_bin 214`). The root password is a file:
   `mariadb -uroot -p"$(cat /opt/bitnami/mariadb/secrets/mariadb-root-password)"` inside container
   `mariadb` of `nextcloud-mariadb-0`.
3. **Dump with a fail-closed proof** (`set -euo pipefail`; model on `paperless-db-13.0.2` 3.2):
   `mariadb-dump --default-character-set=utf8mb4 --single-transaction --routines --events --triggers --databases nextcloud`
   to `~/db-dumps/nextcloud-pre-12.0.2.sql` (mode 0600). Abort unless: the file ends
   `-- Dump completed`; `grep -c '^CREATE TABLE'` equals 214; size is plausible (> several hundred MB);
   the 4-byte scan `LC_ALL=C grep -c $'[\xf0-\xf4]'` is > 0 AND its positive control
   (`printf '\xf0\x9f\x98\x80' | LC_ALL=C grep -c $'[\xf0-\xf4]'` must print 1) passes. A dump
   with zero 4-byte content cannot prove the round trip: stop and ask.
4. **Scratch restore proof (never touches live data).** Start a throwaway pod `scratch-mariadb-12`
   in `office` on image `docker.io/bitnamilegacy/mariadb:12.0.2` with `emptyDir` and
   `ALLOW_EMPTY_PASSWORD=yes` (no PVC mounted, no Service selecting it). Restore the dump with
   `--default-character-set=utf8mb4`. Assert: all 214 tables present, the per-table counts equal step 2,
   `oc_filecache` 35030, and the 4-byte canary rows (`char_length(col) <> octet_length(col)`) count
   and `hex(col)` for 5 rows equal source vs scratch. Run `mariadb-upgrade --protocol=socket --skip-ssl`
   in the scratch pod once and record that it completes all phases (it is a free rehearsal of the
   conversion). Delete the pod. FAIL anywhere = abort, nothing live has changed.
5. **Bump** (BSD sed, dry-tested on a scratch copy 2026-11-08; the diff was exactly this one line):
   ```bash
   sed -i '' 's|tag: 11\.8\.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31|tag: 12.0.2@sha256:888cdaae3cb996c4d28f7916106511de553545929957dd1d35221112df631e19|' kubernetes/apps/office/nextcloud/app/helmrelease.yaml
   # 452c452: tag: 11.8.3@sha256:ada2a782...  ->  tag: 12.0.2@sha256:888cdaae...
   ```
   Also update the two comment lines above it (they say 12.0.x is deliberately not taken). Commit with
   `git commit --only` the one file; verify `git log -1 --format=%s`; push. `flux resume helmrelease nextcloud -n office`
   (it is suspended from step 1) and reconcile Kustomization then HelmRelease, not the reverse.
6. **Run the conversion by hand** (the entrypoint skips it, proven by the 11.3.2 marker):
   `kubectl exec -n office nextcloud-mariadb-0 -c mariadb -- mariadb-upgrade --protocol=socket --skip-ssl -uroot -p"$(cat /opt/bitnami/mariadb/secrets/mariadb-root-password)"`
   (the password file must be read inside the container: wrap in `sh -c`). Expect all phases to
   complete. Two runs failing at different lines = transport, not data.
7. **Scale Nextcloud back explicitly** (reconcile does not restore replicas): `kubectl scale deploy nextcloud
   nextcloud-notify-push nextcloud-metrics -n office --replicas=1`, un-suspend `nextcloud-cron`. The app
   image does not change in this window, so NO `occ upgrade` and no Mail-app migration should run;
   if `php occ status` shows `needsDbUpgrade: true`, stop - something else moved.

## 4. Verification

Part A:
- `gh pr view 479 --json state --jq .state` prints `CLOSED`. FAIL prints `OPEN`/`MERGED`.
- CONTENTS ASSERTION: `grep -c bitnamilegacy .github/renovate.json5` prints `1` (FAIL: `0` = rule missing, or `2` = duplicated) and the JSON5 parse prints `PARSE_OK`.
- CONTENTS ASSERTION (nothing changed live): `kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.spec.template.spec.containers[0].image}'` still contains `11.8.3@sha256:ada2a782`. FAIL would mean something outside this plan rolled the DB.
- CONTROL: kubectl live read above (no Prometheus used by Part A, so no kube-prometheus-stack conflict).

Part B (each gate states what it catches):
- CONTENTS ASSERTION - conversion actually happened: `cat /bitnami/mariadb/data/mariadb_upgrade_info` (via `kubectl exec ... -c mariadb`) must print `12.0.2-MariaDB`. FAIL prints `11.3.2-MariaDB` (today's stale marker) - the Ready=True / `SELECT VERSION()` pair CANNOT catch this; it is the documented silent failure.
- CONTENTS ASSERTION - integrity: `mariadb-check --protocol=socket --all-databases -uroot -p...` every line `OK`; any `error`/`Corrupt` fails.
- CONTENTS ASSERTION - data: 214 tables, `utf8mb4_bin 214` in the collation histogram, per-table counts equal step 2, `oc_filecache` = 35030 (or higher only if the app was up), 4-byte canary count and `hex()` equal the pre-bump values. Counts alone cannot see encoding loss: the canary is the gate.
- App: `php occ status` -> `maintenance: false`, `needsDbUpgrade: false`; `nextcloud-cron` pods `Completed`
  (`kubectl get pods -n office | grep nextcloud-cron`; an `Error` fails); `kubectl get hr nextcloud -n office` Ready.
- **Mail gate (operator's hard gate)**: take the same-day mailbox baseline BEFORE step 1 and compare after:
  `php occ mail:mailbox:list <N>` for N in `select id from oc_mail_accounts` (existence signal, not success signal).
  Mailbox counts per account must be unchanged vs same-day baseline (do not use the 2026-09 numbers); message
  counts may drift. `mail:account:diagnose` exit 2 on Gmail and iCloud STATUS errors are known benign.
  `occ app:list`: the enabled/disabled split equals the pre-bump split; `google_synchronization` enabled.
- Restarts: `nextcloud` pods Ready, restart count <= 1 per consumer.
- CONTROL: kubectl reads above and `occ`/`mariadb` output are the instruments; no Prometheus metric is
  claimed here. If a same-night `kube-prometheus-stack` bump is scheduled, do not rely on Prometheus for this plan.

## 5. Rollback

Part A: nothing forward-only. Revert the renovate commit (`git revert <sha>`), reopen PR #479 if wanted.

Part B is a PROCEDURE, not a revert - a 12.0 datadir is not readable by 11.8, and a revert alone leaves
the old binary on a converted datadir.
1. Suspend again, scale `nextcloud*` deployments to 0.
2. Scale `statefulset/nextcloud-mariadb` to 0. Run a one-shot helper pod mounting PVC `nextcloud-mariadb`
   that RENAMES (`mv`, never `rm`) `/bitnami/mariadb/data` to `data.failed-12.0.2` so the evidence survives.
   (Storage safety: this is a Longhorn RWO PVC, not CIFS; do not delete the PVC.)
3. `git revert` the bump commit and push; reconcile; the 11.8.3 pod initialises a fresh datadir and the chart
   creates database `nextcloud` and the app user from `nextcloud-config`.
4. Restore the dump: `mariadb --default-character-set=utf8mb4 < ~/db-dumps/nextcloud-pre-12.0.2.sql`
   (via port-forward to svc `nextcloud-mariadb`; the dump carries `CREATE DATABASE`/data, grants come from the chart).
5. Re-run the Part B verification gates (counts, collation, canary). If the dump is bad, last resort is the
   Longhorn backup of volume `nextcloud-mariadb` (restore procedure `docs/sops/backup.md`), which would
   also revert any data written between backup and bump.
6. Scale Nextcloud back up explicitly; resume cron.

## 6. Interference notes

- Part A touches only `.github/renovate.json5`: no window, no interference.
- Part B restarts the Nextcloud DB and takes Nextcloud, notify-push, metrics and cron down; consumers are the
  household's files/calendar/contacts/mail. Serialise against `bitnamilegacy-exit-nextcloud-db` (same helmrelease
  block and statefulset; they are mutually exclusive alternatives) and `nextcloud-mcp-0.204.0`
  (Nextcloud-facing pod, verification reads Nextcloud). `paperless-db-13.0.2` is executed and does not
  collide (separate PVC, separate DB), but both are `backup-restore`-class plans in `office`.
- Part B is exclusive within `office` and must not share a window with a Longhorn engine/chart change
  (`longhorn-1.13.0`): the plan's only floor is the volume's backup.
- Repo corrections owed (not made here): (1) security-check `_newer_upstream_tag_exists()` counts frozen
  archived-registry tags as upstream updates (1.3 point 2); (2) `bitnamilegacy-exit-nextcloud-db` should
  mention that the 11.3.2 marker means the source DB's system tables were never upgraded, so its dump/restore
  into a fresh datadir is also the cure for that.
