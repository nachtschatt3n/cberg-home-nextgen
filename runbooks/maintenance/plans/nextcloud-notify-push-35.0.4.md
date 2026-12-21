---
plan_id: nextcloud-notify-push-35.0.4
component: nextcloud-notify-push      # coverage group id `nextcloud-notify-push-35.0.4` (3 members). The plan moves the nextcloud SERVER
                                      # image too: app + worker + cron + notify-push are ONE lockstep pin. See 1.1 for the member that is EXCLUDED.
pr: 731                               # Renovate `fix(container): update nextcloud ( 35.0.3 → 35.0.4 )`, OPEN, 2 files / 3 lines, digest 5595ae23 (re-pointed after the upstream 2026-12-19 rebuild)
                                      # (gh pr diff 731, 2026-12-14). This plan lands those 3 lines + temporary probe/remediation values in ONE
                                      # commit and closes #731; merging #731 alone would roll without the startup budget (trap 2 in 1.4).
kind: image
current: "nextcloud:35.0.3@sha256:8b59ac6b521409e84ae084429f1cc9e4b381aa39d836ac38f7a03e9fb913fd9f (app, worker, cron, notify-push); chart 9.4.6"
target: "nextcloud:35.0.4@sha256:5595ae2387a168ecb18f68deb26bd6d18da38e10da689a1b229cc74a231a40cc (app, worker, cron, notify-push); chart 9.4.7 (folded from nextcloud-9.4.7, step 3.6)"
update_type: patch                    # server 35.0.3 -> 35.0.4, PHP 8.5.13 -> 8.5.14 (upstream rebuild 2026-12-19); chart 9.4.6 -> 9.4.7 (label-only) folded in 3.6
risk: medium                          # patch, rehearsed shape (executed green as nextcloud-9.4.3 on 2026-11-19), but `occ upgrade` is forward-only
                                      # on the household file/mail/calendar server and the app pre-drain carries one app MAJOR (integration_openai
                                      # 5.0.0 -> 6.0.1, 1.4). Rollback is backup-restore, which keeps it human-gated whatever the risk word says.
est_duration_min: 85                  # pre-checks+baseline 15, dump+config tar+snapshots 10, app pre-drain + Mail gate 15, bump roll (rsync ~5 +
                                      # occ upgrade) 15, gates 15, close-out commit + second roll 10, settle 5. The 35.0.3 precedent went bump ->
                                      # close-out in 8 min (b8f57fe5f 10:32 -> d4c780dec 10:40). Not nightly (risk medium, >70 min). Not
                                      # sat-attended either, even alone: its schedulable budget is 70 (90 - 20 STEP0_RESERVE_MIN,
                                      # runbooks/maintenance-windows.yaml). sun-attended only (180 budget) or an operator on-demand now: slot.
needs_reboot: false
touches:
  namespaces: [office, storage]       # storage: two Longhorn Snapshot objects created in 2.6 (backup artifacts only)
  resources:
    - helmrelease/nextcloud                    # values.image.tag, worker sidecar image, TEMPORARY remediation + startupProbe values (3.3 -> 3.6),
                                               # chart.spec.version 9.4.6 -> 9.4.7 (3.6, folded)
    - deployment/nextcloud                     # Recreate; restarted TWICE (bump commit, close-out commit). ~8-15 min outage, then ~4
    - deployment/nextcloud-notify-push         # image line; RollingUpdate. Also its BINARY moves 1.4.2 -> 1.5.1 via the app pre-drain (1.4)
    - cronjob/nextcloud-cron                   # image from values.image.tag
    - pvc/nextcloud-config                     # WRITTEN: core rsync + version.php + config.php + custom_apps (app pre-drain and occ upgrade)
    - statefulset/nextcloud-mariadb            # NOT restarted; DB WRITTEN one-way by occ upgrade + app migrations
    - pvc/nextcloud-mariadb
    - pvc/nextcloud-data                       # CIFS cifs-nextcloud-data (severe tier): remounted by the new pod, read by gates, NO PVC/PV operation
    - deployment/nextcloud-redis               # READ-ONLY: not restarted
    - snapshot.longhorn.io/nextcloud-config-pre-35-0-4     # new, ns storage (2.6)
    - snapshot.longhorn.io/nextcloud-mariadb-pre-35-0-4    # new, ns storage (2.6)
  shared: [envoy-external, cifs/nextcloud-data, storage/longhorn, monitoring, alertmanager-silence/office, office/nextcloud-redis]
                                      # envoy-external: the nextcloud HTTPRoute's only parent; public hostname 503 during both rolls, G7 reads it.
                                      # storage/longhorn: snapshots + the 5.3 revert. monitoring: G8 reads Prometheus; 2.7 posts a NAMESPACE-WIDE
                                      # Alertmanager silence for office (why every other office plan is in conflicts_with).
depends_on: []
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - bitnamilegacy-exit-nextcloud-db    # (a) same helmrelease/deployment nextcloud; it replaces the DB this plan migrates one-way. (d) re-verify
  - flux-oci-chart-sources             # (a) its stage 5 re-sources helmrelease/nextcloud, the same HR file whose values this plan edits
  - nextcloud-mcp-0.263.0              # (c) its 4.5-4.9 contents gates call this server vs a pre-roll baseline; unjudgeable mid occ upgrade
  - longhorn-1.13.0                    # (b) live-upgrades the storage layer under pvc/nextcloud-config + nextcloud-mariadb, 2.6 snaps, 5.3 revert
  - longhorn-priority-class-critical   # (b) detaches/re-attaches every Longhorn volume this plan writes; scales nextcloud to 0. Exclusive
  - talos-linux-1.14.6                 # (b) node reboot + etcd restart under a pod mid occ upgrade = stuck maintenance mode. needs_reboot
  - etcd-timeouts-5000-500             # (b) restarts etcd under an in-flight helmrelease/nextcloud upgrade; blinds kubectl G1-G9 gates
  - helm-drift-detection               # (a) writes spec.driftDetection onto helmrelease/nextcloud while it carries TEMPORARY values
  - flux-reconciler-impersonation      # (b) rolls helm/kustomize-controller + SA under this HR upgrade and the 5.3 freeze/restore. Exclusive
  - envoy-gateway-1.10.1               # (b)+(c) rolls envoy-external, the nextcloud HTTPRoute's only parent; G7 unjudgeable. Exclusive
exclusive: false
security_ref: F-28a97f50              # open security finding; detail lives on the sweep_findings record only (docs/sops/vulnerability-disclosure.md). Rewritten 2026-12-14 by the final scheduler.
capability_change: false              # same-behaviour server patch. The appstore app updates taken in 3.2 run under the operator's standing
                                      # "always take app updates" rule; this plan adds no route, permission, API or exposure of its own
rollback_class: backup-restore        # entrypoint refuses an older image on newer data (live /entrypoint.sh lines 184-186); DB migrations are
                                      # forward-only. No backup_gate named => HUMAN-GATED, which is what the *nextcloud* deny rule asks for
finding_refs: [F-9f9abd34, F-4a9d6631, F-45b00114]   # open version rows nextcloud 35.0.3 -> 35.0.4 (F-9f9abd34 app image, F-4a9d6631 nextcloud-notify-push),
                                      # both first seen 2026-12-14 (sweep_findings, read 2026-12-14). The mariadb rows F-46ece679/F-8a63e22f belong
                                      # to bitnamilegacy-exit-nextcloud-db, NOT here.
review: ready-for-go@2026-12-21   # plan-reviewer 2026-12-21: needs-fix (G4 positive control blind on an old pod) -> fixed -> ready-for-go, no blocker
status: vetted   # 2026-12-21: amended (section 0: chart 9.4.7 folded, 35.0.4 rebuild digest 5595ae23) + reviewer ready-for-go. HUMAN-GATED: runs only on a recorded operator GO
window: "now:2026-12-21"   # ON-DEMAND NOW run 2026-12-21 (run-now.py stamp; was None)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-14"
premises:
  # Run from the REPO ROOT. All PASS as measured 2026-12-14; each fails when the state drifts.
  - id: chart-is-9.4.6
    why: >-
      The plan keeps the chart. If it moved, a chart carrying appVersion 35.0.4 may exist and the operator's lockstep rule says chart and image go to
      the newest together: re-plan.
    run: kubectl get helmrelease nextcloud -n office -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "9.4.6"
  - id: live-image-is-35.0.3
    why: >-
      Baseline is server 35.0.3 at ANY digest (3.3 rewrites by regex). 35.0.4 already live means the work is applied and the plan is moot.
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "nextcloud:35.0.3@sha256:"
  - id: manifests-have-three-35.0.3-pins
    why: Step 3.3 must rewrite exactly 2 lines in helmrelease.yaml and 1 in notify-push.yaml. Another count means a new consumer or a moved pin.
    run: grep -h -c -e '35\.0\.3@sha256:' kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml
    expect_matches: '(?s)^2\s+1$'
  - id: no-temporary-block-left-behind
    why: A previous run's TEMPORARY remediation/startupProbe block still in the file would make the 3.3 anchor edit fail or double up.
    run: grep -c 'TEMPORARY (plan' kubernetes/apps/office/nextcloud/app/helmrelease.yaml
    expect_exact: "0"
  - id: startup-probe-threshold-is-10
    why: Step 3.3 raises it to 50 for the upgrade and 3.6 restores 10. A different live value means the probe budget in 1.4 is wrong.
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[0].startupProbe.failureThreshold}'
    expect_exact: "10"
  - id: strategy-is-recreate
    why: Old and new app pods must never write the config volume together (two entrypoints rsyncing /var/www/html).
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: app-pod-ready-both-containers
    why: Pre-state is a settled pod. occ-level state (version, maintenance, Mail) needs kubectl exec, which the runner refuses - that is pre-check 2.1.
    run: kubectl get pods -n office -l app.kubernetes.io/component=app -o jsonpath='{.items[*].status.containerStatuses[*].ready}'
    expect_exact: "true true"
  - id: nextcloud-config-volume-healthy
    why: Core, apps and config live here; snapshot 2.6 and rollback 5.3 depend on it.
    run: kubectl get volumes.longhorn.io nextcloud-config -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
  - id: nextcloud-mariadb-volume-healthy
    why: The DB is written one-way by occ upgrade; dump 2.5 and snapshot 2.6 depend on it.
    run: kubectl get volumes.longhorn.io nextcloud-mariadb -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
  - id: db-is-still-bitnami-sidecar-11.8.3
    why: >-
      Every DB command here (nextcloud-mariadb-0, MARIADB_ROOT_PASSWORD_FILE) assumes the bitnami StatefulSet. If bitnamilegacy-exit-nextcloud-db ran
      first the DB is deployment/nextcloud-db and 2.4/2.5/5.3 must be rewritten: re-plan.
    run: kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "bitnamilegacy/mariadb:11.8.3@sha256:ada2a782"
---

# nextcloud-notify-push-35.0.4 - Nextcloud server 35.0.3 -> 35.0.4 (app, worker, cron, notify-push) in lockstep

## 0. Amendment 2026-12-21 (on-demand NOW run, operator-requested) - lockstep fold + rebuilt digest

Three facts changed since this plan was written; all are handled IN this plan:
1. **Chart 9.4.7 exists** (`nextcloud.github.io/helm/index.yaml` newest entry, appVersion 35.0.4, created 2026-12-18; Renovate PR #764). Pre-check
   2.2's own rule ("if 35.0.4, re-plan to take chart and image in lockstep") fired. Plan `nextcloud-9.4.7` measured the 9.4.6 -> 9.4.7 chart diff as
   Chart.yaml `version` + `appVersion` only; with our values the render differs ONLY in 28 top-level `metadata.labels` lines on 7 objects (no pod
   template, image, ConfigMap data or selector; the server image is pinned in values). It is therefore FOLDED into the 3.6 close-out commit (which
   rolls the app pod anyway for the probe restore): one line `version: 9.4.6 -> 9.4.7`, gated by that plan's label-count contents check.
   `nextcloud-9.4.7` is superseded by this plan. Premise `chart-is-9.4.6` still guards the PRE-state.
2. **Upstream rebuilt the 35.0.4 tag** on 2026-12-19: index digest `sha256:5595ae23...` (amd64 `sha256:83198f89...`), config blob
   `NEXTCLOUD_VERSION=35.0.4`, `PHP_VERSION=8.5.14` (8.5.13 in the earlier f5c16074 build), entrypoint/cmd unchanged; 35.0.5 = 404. Per 2.2's
   "prefer the newer digest" rule it is the target, and Renovate re-pointed PR #731 to the same digest. Section 1.2 measurements were taken on
   the earlier build; the digest is replaced throughout the executable steps.
3. Pending app updates re-read 2026-12-21: spreed 25.0.10, richdocuments 12.0.4, calendar 6.7.1, richdocumentscode 26.4.603, integration_openai
   6.0.1, integration_overleaf 2.1.0 (new in the list), mail 5.13.7, contacts 8.10.2, assistant 4.3.0, notify_push 1.5.1. Same shape as 1.4.

## 1. Summary & why held

### 1.1 What moves, and the group member that does NOT

| Member (coverage group `nextcloud-notify-push-35.0.4`) | File / line | From | To | In this plan? |
|---|---|---|---|---|
| image `nextcloud` (main container + `nextcloud-cron`) | `kubernetes/apps/office/nextcloud/app/helmrelease.yaml` `values.image.tag` | `35.0.3@sha256:8b59ac6b...` | `35.0.4@sha256:f5c16074...` | yes |
| image `nextcloud` (`worker` sidecar) | same file, `extraSidecarContainers[0].image` | same | same | yes |
| image `nextcloud` (`nextcloud-notify-push`) | `kubernetes/apps/office/nextcloud/app/notify-push.yaml` | same | same | yes |
| image `bitnamilegacy/mariadb` (component `nextcloud`) | helmrelease `mariadb.image.tag` | `11.8.3@sha256:ada2a782...` | `12.0.2` | **NO - excluded, see below** |

**Why held:** the `*nextcloud*` deny rule in `runbooks/auto-update-policy.yaml` ("image rebuilds run occ migrations on start and can break custom apps
(Mail) or stick maintenance mode"), surfaced by coverage as "chart+image must bump together and run occ migrations (Mail custom_app / stuck-maintenance
trap) - operator-supervised only". The reason is TRUE for this bump: OC_Version 35.0.3.2 -> 35.0.4 makes the entrypoint rsync core onto the PVC and run
`occ upgrade`. The "chart" half does not apply this time: `https://nextcloud.github.io/helm/index.yaml` (read 2026-12-14) has 9.4.6 (appVersion 35.0.3,
2026-11-25) as the newest chart and no chart carries 35.0.4, so per the operator's lockstep rule ("chart and image go to the newest together") the chart
stays at 9.4.6 and only the image moves. Premise `chart-is-9.4.6` re-opens this if a newer chart lands before the window.

**The MariaDB 11.8.3 -> 12.0.2 member is not part of this plan and must not be.** It was co-grouped only because the version-check detail row
(F-46ece679) is keyed on component `nextcloud`. It is already decided and planned elsewhere:
- `nextcloud-12.0.2` (status `executed`): Part A declined 12.0.2 - PR #479 closed, Renovate disabled for `bitnamilegacy` (2377ab55f). 12.0 is a non-LTS
  major, bitnamilegacy is an archived registry, and per that plan Nextcloud 35 supports MariaDB 11.8 or 12.3, not 12.0.
- `bitnamilegacy-exit-nextcloud-db` (status `draft`, exclusive, 90 min): the actual remedy - moves to the Docker Official `mariadb:11.8.10` on a new
  volume. It carries both mariadb findings (F-8a63e22f, F-46ece679).
- Folding a server-major datadir conversion into a Nextcloud app patch would put two forward-only migrations on the same DB in one window with no way to
  attribute a failure. **This plan does not edit `mariadb.image.tag`, and the two plans are `conflicts_with`, never `depends_on`** (either order works; 6).
- Repo correction (reported, not fixed here): coverage keeps re-listing this member as unplanned because the exit plan's `component` is
  `nextcloud-mariadb` (renamed on purpose to stop colliding with PR #731) and the 12.0.2 plan is terminal. The join should go by `finding_refs`
  (F-46ece679 is on the exit plan) or by image repo, otherwise every Nextcloud server plan will be dispatched with a mariadb major attached.

### 1.2 Image 35.0.3 -> 35.0.4: the tag exists and `occ upgrade` WILL run (measured 2026-12-14)

| | LIVE `35.0.3@8b59ac6b` | TARGET `35.0.4@f5c16074` |
|---|---|---|
| amd64 manifest | (live) | `sha256:8f6f90db7785e2c7698792ab17c2b5ce0b88fc05c491403dcb982e6d59359660` |
| image created | - | 2026-12-10T23:03Z |
| `NEXTCLOUD_VERSION` / `PHP_VERSION` | 35.0.3 / 8.5.13 (pod env) | 35.0.4 / 8.5.13 (image config blob) |
| PVC `version.php` | `array(35,0,3,2)` | written by the entrypoint after rsync |

Registry: `registry-1.docker.io/v2/library/nextcloud/manifests/35.0.4` -> `docker-content-digest: sha256:f5c16074...` = PR #731's digest; Hub
`last_updated` 2026-12-13T04:50Z with the same digest. `35.0.5` = 404. Upstream release `v35.0.4` published 2026-12-10T14:07Z (`nextcloud/server`, not a
pre-release; changelog on `nextcloud-releases/server`, 159 entries).

Live entrypoint (`/entrypoint.sh` in the running pod, re-read 2026-12-14): line 189 `if version_greater "$image_version" "$installed_version"` -> line 206
`rsync ... --delete --exclude-from=/upgrade.exclude /usr/src/nextcloud/ /var/www/html/`, line 212 copies `version.php` last, line 294 `occ upgrade`. Lines
184-186 refuse an image OLDER than the data: after this bump a bare `git revert` crash-loops (5).

What 35.0.4 changes that touches upgrade/DB (quotes from the upstream changelog): "Fix(upgrade): skip disabled apps in post-upgrade schema check
(server#66828)", "Fix(core): skip existing columns and indexes in re-run migrations (server#67360)", "Fix: collation repair job (server#67418)",
"Fix(orm): handle binary columns properly (server#67043)", "Feat: Allow to limit the amount of preview migration job running (server#66689)". No
breaking-change, manual-step, PHP or DB-requirement note. The collation repair (#67418 = backport of #64185) only widens the accepted charset list for
legacy `utf8` installs and surfaces errors to the output; on this DB (`mysql.utf8mb4` true) it selects tables whose collation is not `utf8mb4_bin`:
measured **0 tables and 0 columns** (`information_schema`, 215 tables), so the repair is a no-op here and no table is rebuilt during the upgrade.
Pre-check 2.1 re-measures it (a non-zero count would mean an ALTER of a possibly large table inside `occ upgrade`).

### 1.3 Chart (2026-12-14 text, superseded by section 0: 9.4.7 is folded into 3.6)
9.4.6 is live (Renovate #526, 5d2a5179b) and newest. `helm template` of chart 9.4.6 with today's values vs the 3.3-edited values (2026-12-14): both 1459
lines, rc 0; the diff is exactly 3 image lines (app `docker.io/nextcloud:35.0.4@...`, worker, cron) and `failureThreshold: 10 -> 50`. Nothing else renders
differently.

### 1.4 The traps this plan defuses (all seen on this instance)

1. **`occ upgrade` swaps appstore apps, including Mail.** `Updater` updates every enabled app with an update available inside the core upgrade. Pending today
   (`occ app:update --showonly`, 2026-12-14): spreed 25.0.9, richdocuments 12.0.3, calendar 6.7.1, richdocumentscode 26.4.603, **integration_openai
   6.0.1 (from 5.0.0: an app MAJOR)**, **mail 5.13.6 (from 5.13.3)**, contacts 8.10.1, assistant 4.2.0, **notify_push 1.5.1 (from 1.4.2)**. Left alone, Mail
   would be replaced inside the core upgrade - the 2026-06-06 failure (incomplete `mail/vendor/`, every `occ` and cron pod dead, `status.php` still 200).
   **Defusal: step 3.2 takes the app updates first, on 35.0.3, and gates Mail before the image moves.** Standing operator rule
   (2026-09-20): app updates, majors included, are always take-able; Mail is the hard gate. Two of them need their own check, both in 3.2:
   - `integration_openai` 6.0.0 is upstream-flagged BREAKING: "Providers are now registered per service and selected model ... their IDs and names
     changed. The provider preferences chosen in the AI admin settings are migrated to the new IDs automatically" and "The single service configuration
     was replaced by a list of connected services ... migrated to services automatically". 6.0.1 is "Fix the upgrade from 5.x to 6.0 failing during the
     migration" (CHANGELOG.md). So take 6.0.1 only (never a 6.0.0 the appstore might still serve), and gate that the app is still enabled and its
     migration ran (3.2). The Assistant/AI settings page is an attended look (G4b), not an automatic gate.
   - `notify_push` 1.5.1: the push daemon runs the binary FROM THE PVC (`custom_apps/notify_push/bin/x86_64/notify_push`, live `--version` 1.4.2), so
     after the pre-drain the running daemon is older than the app and `notify_push:self-test` reports "push server is running the same version as the
     app" as a failure until the pod restarts. The 3.3 commit rolls the deployment anyway (image line), which fixes it; G7 asserts it. `src/config.rs`
     is unchanged between v1.4.2 and v1.5.1 (`gh api .../compare/v1.4.2...v1.5.1`), so the `REDIS_URL` override documented in `notify-push.yaml`
     still holds. `info.xml` of 1.5.1: `min-version="30" max-version="35"`.
2. **Startup probe vs rsync + `occ upgrade`.** startupProbe = 60 s + 10 x 30 s = 360 s; a patch upgrade's rsync alone took ~289 s on 2026-09-26 and the probe
   killed the container inside `occ upgrade`. **Defusal: the bump commit sets `startupProbe.failureThreshold: 50`** (60 + 50 x 30 = 1560 s < HelmRelease
   `timeout: 30m`), restored in 3.6. Same shape as the executed 35.0.3 rollout (b8f57fe5f / d4c780dec).
3. **Flux remediation vs a half-run upgrade.** With `retries: 3` a timed-out upgrade is rolled back to 35.0.3 on 35.0.4 data, which the entrypoint refuses.
   **Defusal: `upgrade.remediation.retries: 0` + `remediateLastFailure: false` for the attempt**, restored in 3.6.

### 1.5 Live baseline (read-only, 2026-12-14)

| Fact | Value |
|---|---|
| HelmRelease | chart 9.4.6, Ready True, history[0] 9.4.6 deployed |
| `occ status` | 35.0.3.2, maintenance false, needsDbUpgrade false |
| pods | `nextcloud` 2/2 (`nextcloud` + `worker`), 0 restarts, Recreate, initContainers `wait-for-mariadb wait-for-redis install-openclaw-mail mariadb-isalive`; `nextcloud-notify-push` 1/1; all on k8s-nuc14-01 except redis/metrics/mcp/whiteboard |
| apps | 69 enabled / 9 disabled; mail 5.13.3, calendar 6.7.0, contacts 8.10.0, whiteboard 2.1.3, google_synchronization 4.3.2, notify_push 1.4.2, richdocuments 12.0.2, openclaw_mail 0.1.0, spreed 25.0.8, assistant 4.1.0, integration_openai 5.0.0 |
| Mail | `occ mail:mailbox:list` 10 / 9 / 12 = 31 (DB `oc_mail_mailboxes` 31, `oc_mail_accounts` 3); `mail:account:diagnose 1` -> `IMAP connection test passed`; `mail/vendor/autoload.php` loads |
| DB (11.8.3) | 215 tables, 0 non-`utf8mb4_bin`; `oc_migrations` 578, `oc_filecache` 35341, `oc_mail_messages` 54595, `oc_calendarobjects` 2906; calendars per user 1/2/4 |
| push | `notify_push:self-test` 6 x `✓`, 0 x `✗` |
| Longhorn | `nextcloud-config`, `nextcloud-mariadb` healthy, lastBackupAt 2026-12-13T23:06Z (CronJob `storage/daily-backup-all-volumes`, `0 23 * * *`) |
| Prometheus | `nextcloud_up` 1, `up{job="nextcloud-metrics"}` 1, `nextcloud_files_total` 35341, `nextcloud_users_total` 3, `nextcloud_up == 0` empty |
| other restore line | CronJob `office/db-dump-nextcloud-mariadb` (`51 21 * * *` UTC, PVC `db-dumps`), last Job Completed 2026-12-14 |

Counts drift with normal use: the SAME-DAY snapshot (2.4) is the baseline, never this table.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). `occ` is always called in the direct form `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ ...`
(never through a variable: zsh does not word-split it). Working files live in a mode-700 directory outside the repo:

```sh
umask 077; X=~/db-dumps/nextcloud-35.0.4-exec; mkdir -p $X; chmod 700 $X
```

**2.1 Nothing in flight, instance healthy, collation repair is a no-op.**
```sh
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ status        # EXPECT versionstring 35.0.3, maintenance false, needsDbUpgrade false
flux get helmrelease nextcloud -n office                                       # EXPECT READY True
kubectl get pods -n office | grep -i nextcloud                                 # app 2/2 Running; cron pods Completed, none Error
git status --short kubernetes/apps/office/nextcloud                            # EXPECT empty (no other session mid-edit on these files)
kubectl exec nextcloud-mariadb-0 -n office -c mariadb -- sh -c 'mariadb -uroot -p"$(cat $MARIADB_ROOT_PASSWORD_FILE)" -N -e "select count(*), sum(table_collation<>\"utf8mb4_bin\") from information_schema.tables where table_schema=\"nextcloud\""' 2>/dev/null
#   EXPECT `215<TAB>0` (measured `215\t0` live 2026-12-14). Column 1 is the POSITIVE CONTROL: it proves the reader saw the schema.
#   EMPTY output = the exec failed (wrong pod/container/password): STOP - an absence gate must never pass on no reading.
#   `0<TAB>NULL` = wrong schema / nothing read (measured with table_schema="nextcloudX"): STOP.
#   Second column > 0 => 35.0.4's collation repair will ALTER those tables inside occ upgrade: list them and let the operator decide.
#   (Shown to fail: comparing against "utf8mb4_general_ci" instead prints `215<TAB>215`.) First column != 215 => a table appeared/vanished: re-check 2.5.
```
G1 known-bad baseline (the instrument must read the OLD state before it is trusted on the new one):
```sh
kubectl get pods -n office -l app.kubernetes.io/name=nextcloud,app.kubernetes.io/component=app -o jsonpath='{range .items[*]}{.metadata.name}{" "}{range .status.containerStatuses[*]}{.name}{"="}{.imageID}{" "}{end}{"\n"}{end}' > $X/imageids-pre.txt
kubectl get pods -n office -l app=nextcloud-notify-push -o jsonpath='{range .items[*]}{.metadata.name}{" "}{range .status.containerStatuses[*]}{.name}{"="}{.imageID}{" "}{end}{"\n"}{end}' >> $X/imageids-pre.txt
grep -o 'sha256:5595ae23' $X/imageids-pre.txt | wc -l    # EXPECT 0
grep -o 'sha256:8b59ac6b' $X/imageids-pre.txt | wc -l    # EXPECT 3
```
ABORT on maintenance true, needsDbUpgrade true, any cron pod in `Error`, or a dirty file.

**2.2 Upstream target still what section 1 measured** (network reads; deliberately not premises).
```sh
curl -s --max-time 30 https://nextcloud.github.io/helm/index.yaml | grep -m1 -E '^    version: '
#   EXPECT '    version: 9.4.7' (newest, appVersion 35.0.4; measured 2026-12-21, folded in 3.6 - section 0). 9.4.8+ = newer chart: re-plan.
#   (2026-12-14 rule, now applied:) if a chart carries 35.0.4, re-plan to take
#   chart and image in lockstep. Shown to fail: a synthetic index whose first entry is 9.4.7 prints '    version: 9.4.7'. Empty output = fetch failed: re-run.
# Registry reads (NOT hub.docker.com/v2: it answered `Rate limit exceeded` on 2026-12-14, which raised KeyError on the digest line and made a
# `grep -c 'not found'` print 0 = a false "35.0.5 exists").
T=$(curl -s --max-time 20 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/nextcloud:pull' | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])')
for tag in 35.0.4 35.0.5; do echo "== $tag"; curl -sI --max-time 20 -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' https://registry-1.docker.io/v2/library/nextcloud/manifests/$tag | grep -i -E '^HTTP|docker-content-digest'; done
#   EXPECT  == 35.0.4 / HTTP/2 200 / docker-content-digest: sha256:5595ae2387a168ecb18f68deb26bd6d18da38e10da689a1b229cc74a231a40cc
#           == 35.0.5 / HTTP/2 404                    (both measured 2026-12-14)
#   35.0.5 -> 200 = a newer patch exists: re-plan to the newest. HTTP/2 401 on either = the token line failed (measured: the same read without
#   the Bearer header prints 401): re-run, never read a 401 as "absent". No HTTP line at all = network failure: re-run.
#   35.0.4 with a digest OTHER than 5595ae23 (itself the 2026-12-19 rebuild of f5c16074): PREFER IT (an upstream rebuild may carry the fixed base packages that F-28a97f50 is about), after the
#   config-blob check below.
gh pr view 731 --json state,title,files --jq '.state, .title, ([.files[].path]|join(" "))'
#   EXPECT OPEN / fix(container): update nextcloud ( 35.0.3 → 35.0.4 ) / .../helmrelease.yaml .../notify-push.yaml
gh pr diff 731 | grep -c '^+.*35\.0\.4@sha256:5595ae23'                       # EXPECT 3
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:update --showonly | grep -i integration_openai
#   EXPECT "integration_openai new version available: 6.0.1" (or newer 6.0.x). 6.0.0 => STOP: that is the release whose 5.x migration fails
```
If the 35.0.4 tag now resolves to a digest OTHER than 5595ae23 (upstream rebuilt it, as happened with 35.0.2 and 35.0.3): **prefer it** - an upstream
rebuild may carry the fixed Debian base packages - and use it in 3.3 (`NEW=`) and G1 (first 8 hex chars), after confirming its config blob still says
`NEXTCLOUD_VERSION=35.0.4` (same `$T`; re-run 2026-12-14: f5c16074 -> amd64 `sha256:8f6f90db...` -> `['NEXTCLOUD_VERSION=35.0.4']`; CONTROL the
`35.0.3` tag prints `['NEXTCLOUD_VERSION=35.0.3']`, so the reader discriminates):
```sh
R=https://registry-1.docker.io/v2/library/nextcloud
AM=$(curl -s --max-time 20 -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json' $R/manifests/35.0.4 | python3 -c 'import sys,json; print([m["digest"] for m in json.load(sys.stdin)["manifests"] if m.get("platform",{}).get("architecture")=="amd64" and m["platform"].get("os")=="linux"][0])')
CF=$(curl -s --max-time 20 -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json' $R/manifests/$AM | python3 -c 'import sys,json; print(json.load(sys.stdin)["config"]["digest"])')
curl -sL --max-time 30 -H "Authorization: Bearer $T" $R/blobs/$CF | python3 -c 'import sys,json; print([e for e in json.load(sys.stdin)["config"]["Env"] if e.startswith("NEXTCLOUD_VERSION")])'
#   EXPECT ['NEXTCLOUD_VERSION=35.0.4']. A `35.0.5` or `36.` value is a different upgrade: re-plan.
```

**2.3 Longhorn backups fresh (floor) + negative control.**
```sh
python3 runbooks/longhorn-backup-age.py nextcloud-config nextcloud-mariadb --max-hours 26     # EXPECT exit 0, both FRESH
python3 runbooks/longhorn-backup-age.py nextcloud-config nextcloud-mariadb --max-hours 0.1    # CONTROL: EXPECT exit 1 (both STALE)
```
Not FRESH: wait for CronJob `storage/daily-backup-all-volumes` (23:00 UTC) per `docs/sops/backup.md`. Do not proceed on STALE.

**2.4 Gate tooling + same-day baseline.** The gate below is the one that gated the executed 35.0.3 rollout; re-run live 2026-12-14 against this
instance: `pre` vs `pre` with `35.0.3` -> `GATE PASS` rc 0; with `35.0.4` -> one `FAIL status.txt lacks /versionstring: 35\.0\.4\s*$/` + `GATE FAIL`, rc 1.
One change since (reviewer, 2026-12-14): a shrinking `filecache` / `mail_messages` / `calendarobjects` / `migrations` count is now a non-failing `LOOK`
line, because ordinary deletes and cron expiry shrink these tables (oc_filecache went 35341 -> 35336 between two same-day reads). Dry-run of the edited
gate on synthetic snapshots (scratch, 2026-12-14): post 35.0.4 -> PASS rc 0; same post read as 35.0.3 -> FAIL versionstring rc 1; filecache
35341 -> 35336 -> `LOOK db filecache shrank` + PASS rc 0 (the old gate printed `FAIL db filecache shrank` rc 1 on the same input); mail_mailboxes
31 -> 30 -> `FAIL db mail_mailboxes: 31 -> 30 (must be EXACT)` rc 1; `maintenance: true` -> FAIL rc 1.

```sh
cat > $X/nc_gate.py <<'PY'
import json, os, re, sys
pre, post, ver = sys.argv[1:4]
bad = []
def rd(d, f):
    p = os.path.join(d, f)
    return open(p).read() if os.path.exists(p) else ""
st = rd(post, "status.txt")
for pat in (r"versionstring: %s\s*$" % re.escape(ver), r"needsDbUpgrade: false", r"maintenance: false"):
    if not re.search(pat, st, re.M):
        bad.append("status.txt lacks /%s/ (an EMPTY status.txt means occ itself cannot load)" % pat)
def apps(d):
    try:
        return json.loads(rd(d, "apps.json"))
    except ValueError:
        return None
a, b = apps(pre), apps(post)
if not a or not b or not a.get("enabled") or not b.get("enabled"):
    bad.append("apps.json unreadable or empty (occ app:list failed)")
else:
    for k in ("enabled", "disabled"):
        lost, new = sorted(set(a[k]) - set(b[k])), sorted(set(b[k]) - set(a[k]))
        if lost or new:
            bad.append("%s app SET changed: lost=%s new=%s" % (k, lost, new))
    for app in ("mail", "calendar", "contacts", "google_synchronization", "notify_push", "whiteboard", "openclaw_mail", "integration_openai", "assistant"):
        if app not in b["enabled"]:
            bad.append("app %s is not enabled" % app)
    for app in sorted(set(a["enabled"]) & set(b["enabled"])):
        if a["enabled"][app] != b["enabled"][app]:
            print("INFO app version moved: %s %s -> %s" % (app, a["enabled"][app], b["enabled"][app]))
for f in ("mailboxes.txt", "cals.txt"):
    x, y = rd(pre, f), rd(post, f)
    if not x.strip() or not y.strip():
        bad.append("%s empty" % f)
    elif x != y:
        bad.append("%s differs: %r -> %r" % (f, x.split(), y.split()))
    if f == "mailboxes.txt" and re.search(r"mailboxes=0\b", y):
        bad.append("an account lists 0 mailboxes")
def db(d):
    return {l.split("\t")[0]: int(l.split("\t")[1]) for l in rd(d, "db.txt").splitlines() if "\t" in l}
x, y = db(pre), db(post)
if len(x) != 6 or len(y) != 6:
    bad.append("db.txt incomplete (mariadb unreadable): %d/%d rows" % (len(x), len(y)))
else:
    for k in ("mail_accounts", "mail_mailboxes"):
        if x[k] != y[k]:
            bad.append("db %s: %d -> %d (must be EXACT)" % (k, x[k], y[k]))
    for k in ("filecache", "mail_messages", "calendarobjects", "migrations"):
        if y[k] < x[k]:
            print("LOOK db %s shrank: %d -> %d (operator look, NOT a fail: deletes and cron expiry shrink it)" % (k, x[k], y[k]))
    print("INFO migrations %d -> %d" % (x["migrations"], y["migrations"]))
for m in bad:
    print("FAIL " + m)
print("GATE FAIL" if bad else "GATE PASS")
sys.exit(1 if bad else 0)
PY
nc_snap() {
  d="$1"; mkdir -p "$d"
  kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ status 2>/dev/null > "$d/status.txt"
  kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:list --output=json 2>/dev/null > "$d/apps.json"
  for n in 1 2 3; do echo "acct$n mailboxes=$(kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:mailbox:list $n 2>/dev/null | grep -c '^| [0-9]')"; done > "$d/mailboxes.txt"
  kubectl exec deploy/nextcloud -n office -c nextcloud -- sh -c 'for u in $(php occ user:list --output=json | php -r "echo implode(\" \", array_keys(json_decode(stream_get_contents(STDIN),true)));"); do echo "cals=$(php occ dav:list-calendars $u | awk "/^\\| /{n++} END{print n-1}")"; done | sort' 2>/dev/null > "$d/cals.txt"
  kubectl exec nextcloud-mariadb-0 -n office -c mariadb -- sh -c 'mariadb -uroot -p"$(cat $MARIADB_ROOT_PASSWORD_FILE)" -N -e "select \"filecache\",count(*) from nextcloud.oc_filecache union all select \"mail_accounts\",count(*) from nextcloud.oc_mail_accounts union all select \"mail_mailboxes\",count(*) from nextcloud.oc_mail_mailboxes union all select \"mail_messages\",count(*) from nextcloud.oc_mail_messages union all select \"calendarobjects\",count(*) from nextcloud.oc_calendarobjects union all select \"migrations\",count(*) from nextcloud.oc_migrations"' 2>/dev/null > "$d/db.txt"
}
nc_snap $X/pre; cat $X/pre/mailboxes.txt $X/pre/cals.txt $X/pre/db.txt
python3 $X/nc_gate.py $X/pre $X/pre 35.0.3; echo "positive control rc=$?"       # EXPECT GATE PASS, rc=0
python3 $X/nc_gate.py $X/pre $X/pre 35.0.4; echo "negative control rc=$?"       # EXPECT one FAIL (versionstring) + GATE FAIL, rc=1
```
EXPECT today: `acct1 mailboxes=10 / acct2 9 / acct3 12`, `cals=1 / cals=2 / cals=4`, six db rows (`mail_accounts 3`, `mail_mailboxes 31`, `migrations 578`)
- all measured 2026-12-14. Do not continue if the negative control returns 0 (blind gate) or the positive control returns 1 (a `nc_snap` reader failed).

Mail-specific baseline (the hard gate's instruments must work before anything changes):
```sh
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:diagnose 1 | grep -c -i 'IMAP connection test passed'      # EXPECT 1 (measured 1)
kubectl exec deploy/nextcloud -n office -c nextcloud -- php -r 'require "/var/www/html/custom_apps/mail/vendor/autoload.php"; echo "MAIL_AUTOLOAD_OK\n";'   # EXPECT MAIL_AUTOLOAD_OK (measured)
kubectl exec deploy/nextcloud -n office -c nextcloud -- php -r 'require "/var/www/html/custom_apps/mail/vendor/nope/autoload.php"; echo "MAIL_AUTOLOAD_OK\n";' ; echo "CONTROL rc=$?"
#   CONTROL: EXPECT a PHP fatal "Failed opening required" and rc=255 - this is what the incomplete-vendor failure prints
```

**2.5 DB dump + config tar (the restore points for 5.3).** `--default-character-set=utf8mb4` is load-bearing (tables are `utf8mb4_bin`).
```sh
kubectl exec nextcloud-mariadb-0 -n office -c mariadb -- sh -c 'mariadb-dump -uroot -p"$(cat $MARIADB_ROOT_PASSWORD_FILE)" --default-character-set=utf8mb4 --single-transaction --routines --events --triggers --databases nextcloud' > $X/nextcloud-pre-35.0.4.sql
tail -c 200 $X/nextcloud-pre-35.0.4.sql | grep -c 'Dump completed'                 # EXPECT 1 (a truncated dump has no trailer)
grep -c '^CREATE TABLE' $X/nextcloud-pre-35.0.4.sql                                # EXPECT 215 (information_schema count, 2026-12-14)
ls -l $X/nextcloud-pre-35.0.4.sql | awk '{print ($5 > 100000000) ? "SIZE_OK" : "SIZE_TOO_SMALL"}'   # EXPECT SIZE_OK (~1 GB DB)
kubectl exec deploy/nextcloud -n office -c nextcloud -- tar cf - -C /var/www/html config > $X/config-pre-35.0.4.tar
tar tf $X/config-pre-35.0.4.tar | grep -c -E '^config/(config|custom\.config)\.php$'                 # EXPECT 2
tar xOf $X/config-pre-35.0.4.tar config/config.php | grep -c "'version' => '35\.0\.3"                # EXPECT 1 (the archive is the 35.0.3 config)
```
Any EXPECT missed => no usable restore point: ABORT. Both files hold application data and secrets: never into the repo, deleted at close-out.

**2.6 Longhorn snapshots (same-day fast path for 5.3).** Backup artifacts only, the procedure the executed 35.0.2/35.0.3 rollouts used.
```sh
for V in nextcloud-config nextcloud-mariadb; do kubectl apply -f - <<EOF
apiVersion: longhorn.io/v1beta2
kind: Snapshot
metadata:
  name: ${V}-pre-35-0-4
  namespace: storage
spec:
  volume: ${V}
  createSnapshot: true
EOF
done
sleep 10
kubectl get snapshots.longhorn.io nextcloud-config-pre-35-0-4 nextcloud-mariadb-pre-35-0-4 -n storage -o custom-columns=NAME:.metadata.name,READY:.status.readyToUse
```
EXPECT `true` on both. False/empty => 5.3 has no fast path (only the 23:00 backup): operator decides. Take these BEFORE 3.2 so they predate the app pre-drain
and stay consistent with the 2.5 dump.

**2.7 Active-update marker + silence** (`docs/sops/application-update.md` step 1; 4 h TTL).
```sh
runbooks/update-marker.sh add nextcloud office 4 "35.0.3->35.0.4 (plan nextcloud-notify-push-35.0.4)"
kubectl port-forward -n monitoring svc/kube-prometheus-stack-alertmanager 19093:9093 >/dev/null 2>&1 & PF=$!; sleep 3
python3 - <<'PY' > $X/silence.json
import json, urllib.request
from datetime import datetime, timedelta, timezone
now = datetime.now(timezone.utc); f = "%Y-%m-%dT%H:%M:%S.000Z"
body = {"matchers": [{"name": "namespace", "value": "office", "isRegex": False, "isEqual": True}], "startsAt": now.strftime(f),
        "endsAt": (now + timedelta(hours=4)).strftime(f), "createdBy": "maintenance-window-agent",
        "comment": "nextcloud 35.0.3->35.0.4 (plan nextcloud-notify-push-35.0.4). auto-expires 4h"}
r = urllib.request.Request("http://localhost:19093/api/v2/silences", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
print(urllib.request.urlopen(r).read().decode())
PY
python3 -c "import json,sys; print('silenceID', json.load(open(sys.argv[1]))['silenceID'])" $X/silence.json      # KeyError / traceback => NOT silenced: fix first
kill $PF 2>/dev/null
```
The silence is namespace-wide, which is why every other open `office` plan is in `conflicts_with`. This block is the executed 35.0.3 plan's, names changed;
not dry-run by me (it writes to Alertmanager).

## 3. Steps

**3.1 Go/no-go.** All premises PASS, 2.1-2.7 clean, operator present (sun-attended or NOW run). Otherwise STOP.

**3.2 App pre-drain on 35.0.3, then the Mail gate (before the image moves).** Appstore app state lives on the `nextcloud-config` volume + DB and has no
GitOps path (no ConfigMap or repo file projects `custom_apps/<appstore app>`), so in-pod `occ` is the only route; 2.5/2.6 cover it and were taken first.
```sh
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:update --showonly        # EXPECT the 9 apps in 1.4 (drift is fine). EMPTY => already drained, go to the gate
date -u +%Y-%m-%dT%H:%M:%SZ > $X/gate-start.txt          # G4 log window for the pre-drain gate
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:update --all > $X/predrain.txt 2>&1; echo "app:update rc=$?"; cat $X/predrain.txt
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:update --showonly > $X/left.txt; echo "rc=$? left=$(wc -l < $X/left.txt)"  # EXPECT rc=0 left=0 (rc!=0 = the read failed, not "drained")
nc_snap $X/predrain; python3 $X/nc_gate.py $X/pre $X/predrain 35.0.3; echo "predrain gate rc=$?"
grep -c -i -e 'integration_openai' -e 'exception' -e 'error' $X/predrain.txt                    # report: any line naming an error is read by the executor before going on
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ config:app:get integration_openai installed_version   # EXPECT 6.0.1 (or the 6.0.x 2.2 saw). 5.0.0 = its migration did not complete
```
PASS = rc 0, `GATE PASS` (that includes `integration_openai`, `assistant` and `notify_push` still ENABLED), `INFO app version moved: mail 5.13.3 -> 5.13.6`
(or newer) among the INFO lines, `installed_version` 6.0.x for integration_openai. Then the Mail hard gate, section 4 **G4** in full, plus the next cron run:
```sh
date -u +%Y-%m-%dT%H:%M:%SZ > $X/predrain-done.txt       # wait >= 6 min, then:
kubectl get jobs -n office --sort-by=.metadata.creationTimestamp -o custom-columns=NAME:.metadata.name,CREATED:.metadata.creationTimestamp,SUCCEEDED:.status.succeeded,FAILED:.status.failed | grep nextcloud-cron | tail -2
#   PASS: a Job CREATED after predrain-done.txt with SUCCEEDED 1 and FAILED <none>. FAILED >= 1 is the Mail-vendor failure shape: kubectl logs job/<name> -n office
```
Expected and NOT a failure here: `notify_push:self-test` now shows `✗ push server is running the same version as the app` (daemon 1.4.2, app 1.5.1); the
3.3 roll fixes it and G7 asserts it. HOW IT FAILS: `GATE FAIL`, an autoload error naming `custom_apps/mail`, integration_openai disabled or still 5.0.0, or a
failed cron Job => recover with 5.1 ON 35.0.3 (nothing core-side is migrated yet). If Mail cannot be made green here, STOP: do not start 3.3 (5.4).
`$X/predrain` is the baseline for every gate after the bump.

**3.3 The bump commit - three image lines + temporary remediation-off and startup budget.** Work on `main`.
```sh
cd /Users/mu/code/cberg-home-nextgen
git fetch origin main; git merge --ff-only origin/main
NEW='35.0.4@sha256:5595ae2387a168ecb18f68deb26bd6d18da38e10da689a1b229cc74a231a40cc'     # or the digest re-resolved in 2.2
sed -i '' -E "s|^      tag: 35\.0\.3@sha256:[0-9a-f]{64}$|      tag: $NEW|" kubernetes/apps/office/nextcloud/app/helmrelease.yaml
sed -i '' -E "s|^          image: nextcloud:35\.0\.3@sha256:[0-9a-f]{64}$|          image: nextcloud:$NEW|" kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml
python3 - <<'PY'
p = "kubernetes/apps/office/nextcloud/app/helmrelease.yaml"
s = open(p).read()
a = "  upgrade:\n    cleanupOnFail: true\n    remediation:\n      retries: 3\n"
b = ("  upgrade:\n    cleanupOnFail: true\n    remediation:\n"
     "      retries: 0                 # TEMPORARY (plan nextcloud-notify-push-35.0.4 step 3.3) - restore 3 in step 3.6\n"
     "      remediateLastFailure: false\n")
c = ("    startupProbe:\n      enabled: true\n      initialDelaySeconds: 60\n      periodSeconds: 30\n"
     "      timeoutSeconds: 5\n      failureThreshold: 10\n")
d = ("    startupProbe:\n      enabled: true\n      initialDelaySeconds: 60\n      periodSeconds: 30\n"
     "      timeoutSeconds: 5\n      failureThreshold: 50               # TEMPORARY (plan nextcloud-notify-push-35.0.4 step 3.3) - restore 10 in step 3.6\n")
assert s.count(a) == 1 and s.count(c) == 1, ("anchor blocks not found exactly once", s.count(a), s.count(c))
open(p, "w").write(s.replace(a, b, 1).replace(c, d, 1)); print("temporary blocks written")
PY
git diff -- kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml | grep '^[-+][^-+]'
```
EXPECT exactly (dry-run on scratch copies of today's two files with BSD sed on macOS, 2026-12-14):
```
-      retries: 3
+      retries: 0                 # TEMPORARY (plan nextcloud-notify-push-35.0.4 step 3.3) - restore 3 in step 3.6
+      remediateLastFailure: false
-      tag: 35.0.3@sha256:8b59ac6b521409e84ae084429f1cc9e4b381aa39d836ac38f7a03e9fb913fd9f
+      tag: 35.0.4@sha256:5595ae2387a168ecb18f68deb26bd6d18da38e10da689a1b229cc74a231a40cc
-          image: nextcloud:35.0.3@sha256:8b59ac6b521409e84ae084429f1cc9e4b381aa39d836ac38f7a03e9fb913fd9f
+          image: nextcloud:35.0.4@sha256:5595ae2387a168ecb18f68deb26bd6d18da38e10da689a1b229cc74a231a40cc
-      failureThreshold: 10
+      failureThreshold: 50               # TEMPORARY (plan nextcloud-notify-push-35.0.4 step 3.3) - restore 10 in step 3.6
-          image: nextcloud:35.0.3@sha256:8b59ac6b521409e84ae084429f1cc9e4b381aa39d836ac38f7a03e9fb913fd9f
+          image: nextcloud:35.0.4@sha256:5595ae2387a168ecb18f68deb26bd6d18da38e10da689a1b229cc74a231a40cc
```
(`helm template` of chart 9.4.6 with the edited values (2026-12-14, f5c16074 build; same shape with 5595ae23): rc 0, 3 rendered `nextcloud:35.0.4@sha256:...` lines (app, worker, cron), `failureThreshold: 50`;
no other rendered difference - 1.3.) A different diff => `git checkout -- <both files>` and stop. Then:
```sh
grep -c -e '35\.0\.3@sha256' kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml    # EXPECT :0 and :0
printf '%s\n\n%s\n\n%s\n%s\n\n%s\n' 'feat(nextcloud): 35.0.3 -> 35.0.4 lockstep app/worker/cron/notify-push (plan nextcloud-notify-push-35.0.4)' \
  'Chart 9.4.6 -> 9.4.7 follows in the close-out commit (step 3.6, lockstep fold of plan nextcloud-9.4.7). Supersedes Renovate PR #731. TEMPORARY for this rollout: upgrade.remediation.retries 0 and startupProbe.failureThreshold 50; both restored in the follow-up commit. MariaDB sidecar untouched (bitnamilegacy-exit-nextcloud-db).' \
  'finding_refs: F-9f9abd34 F-4a9d6631 F-45b00114 (chart, lands in the close-out commit)' 'security_ref: F-28a97f50 (not cleared by this digest)' 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' > $X/msg-bump.txt
git commit --only kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml -F $X/msg-bump.txt
git show --stat HEAD; git log -1 --format=%s        # ONLY the two files; the subject must be THIS one (amend before push if not)
git rev-parse HEAD > $X/bump-sha.txt; date -u +%Y-%m-%dT%H:%M:%SZ > $X/gate-start.txt; git push origin main
gh pr close 731 --comment "Superseded by $(cat $X/bump-sha.txt) (plan nextcloud-notify-push-35.0.4: same three lines + temporary rollout values)"
gh pr view 731 --json state --jq .state            # EXPECT CLOSED
```

**3.4 Watch the rollout (attended).** Recreate: the old pod goes, the new one runs initContainers -> rsync -> `occ upgrade`. Budget 1560 s from container start.
Flux is webhook-driven; do not force a reconcile unless nothing has started after 10 min.
```sh
flux get helmrelease nextcloud -n office
POD=$(kubectl get pod -n office -l app.kubernetes.io/name=nextcloud,app.kubernetes.io/component=app -o jsonpath='{.items[0].metadata.name}')
kubectl logs "$POD" -n office -c nextcloud --timestamps --tail=40
```
Re-issue about every 60 s (bounded reads, no follow). Expected shape: `Initializing nextcloud 35.0.4...` / `Upgrading nextcloud from 35.0.3.2 ...` /
`Initializing finished` / `Turned on maintenance mode` / `Updating database schema` / `Updated database` / `Update successful` / `Turned off maintenance
mode`. HOW IT FAILS: a `Disabled incompatible app:` line or a non-empty `The following apps have been disabled:` => 5.1; still inside `occ upgrade` 22 min
after container start => prepare 5.2; do NOT delete the pod, scale, or re-push while it is upgrading. A HelmRelease that reports Failed on timeout while
section 4 is green is NOT a rollback trigger (retries 0: no auto-rollback; 3.6 re-reconciles it).
```sh
kubectl rollout status deploy/nextcloud -n office --timeout=9m                 # re-issue while the log shows progress
kubectl rollout status deploy/nextcloud-notify-push -n office --timeout=5m
```
`rollout status` green is not proof (it can report the old generation): G1 checks the running digest.

**3.5 Verify** - section 4, G1-G8, against `$X/predrain`.

**3.6 Close out (only after section 4 is green).**
```sh
cd /Users/mu/code/cberg-home-nextgen; git fetch origin main; git merge --ff-only origin/main
python3 - <<'PY'
p = "kubernetes/apps/office/nextcloud/app/helmrelease.yaml"
s = open(p).read()
a = ("      retries: 0                 # TEMPORARY (plan nextcloud-notify-push-35.0.4 step 3.3) - restore 3 in step 3.6\n"
     "      remediateLastFailure: false\n")
c = "      failureThreshold: 50               # TEMPORARY (plan nextcloud-notify-push-35.0.4 step 3.3) - restore 10 in step 3.6\n"
assert s.count(a) == 1 and s.count(c) == 1, "temporary blocks not found - check by hand"
v = "      version: 9.4.6\n"
assert s.count(v) == 1, "chart pin 9.4.6 not found exactly once - check by hand"
open(p, "w").write(s.replace(a, "      retries: 3\n", 1).replace(c, "      failureThreshold: 10\n", 1).replace(v, "      version: 9.4.7\n", 1)); print("restored retries 3 + startup failureThreshold 10; chart 9.4.6 -> 9.4.7")
PY
grep -c 'TEMPORARY (plan' kubernetes/apps/office/nextcloud/app/helmrelease.yaml          # EXPECT 0
grep -c -e '^      version: 9\.4\.7$' kubernetes/apps/office/nextcloud/app/helmrelease.yaml   # EXPECT 1 (the folded chart line, section 0)
git diff -- kubernetes/apps/office/nextcloud/app/helmrelease.yaml | grep -c '^[-+] '      # EXPECT 7 (4 removed + 3 added)
printf '%s\n\n%s\n\n%s\n' 'chore(nextcloud): chart 9.4.7 + restore remediation retries 3 / startupProbe 10 after the 35.0.4 rollout (plan nextcloud-notify-push-35.0.4 step 3.6)' 'Folds plan nextcloud-9.4.7 (label-only chart patch, appVersion 35.0.4). Supersedes Renovate PR #764.' 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' > $X/msg-close.txt
git commit --only kubernetes/apps/office/nextcloud/app/helmrelease.yaml -F $X/msg-close.txt
git show --stat HEAD; git log -1 --format=%s; git push origin main
gh pr close 764 --comment "Folded into $(git rev-parse HEAD) (plan nextcloud-notify-push-35.0.4 step 3.6)"   # Renovate would also close it once main has 9.4.7
```
(3.3 edit -> commit -> this restore -> commit was dry-run in a scratch git repo seeded with today's files on 2026-12-14: printed `restored retries 3 +
startup failureThreshold 10`, TEMPORARY count 0, diff count 5.) This commit changes the pod template, so the app pod rolls once more: a plain 35.0.4 ->
35.0.4 restart (no rsync, no `occ upgrade`, ~4 min). After it is Ready re-run **G1 (chart now EXPECT `9.4.7 deployed`), G2 and G4**, plus the folded chart's
contents gate (plan nextcloud-9.4.7 G3):
```sh
kubectl get deploy,svc,cm,cronjob -n office -l helm.sh/chart=nextcloud-9.4.7 -o name | wc -l       # EXPECT 7
kubectl get deploy,svc,cm,cronjob -n office -l helm.sh/chart=nextcloud-9.4.6 -o name | wc -l       # EXPECT 0 (CONTROL: reads 7 before 3.6)
kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.metadata.labels.helm\.sh/chart} {.metadata.generation}{"\n"}'   # EXPECT `mariadb-20.5.5 3` (read live 2026-12-21; DB StatefulSet not touched)
```
then:
```sh
runbooks/update-marker.sh clear nextcloud
kubectl port-forward -n monitoring svc/kube-prometheus-stack-alertmanager 19093:9093 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s -X DELETE "http://localhost:19093/api/v2/silence/$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['silenceID'])" $X/silence.json)" -o /dev/null -w 'DELETE -> HTTP %{http_code}\n'   # EXPECT 200
kill $PF 2>/dev/null
kubectl delete snapshots.longhorn.io nextcloud-config-pre-35-0-4 nextcloud-mariadb-pre-35-0-4 -n storage     # only after G9 is green; the plan's own objects
```
Version rows F-9f9abd34 / F-4a9d6631 and the folded chart row F-45b00114 (only once HR history[0] reads `9.4.7 deployed`) ONLY: first confirm the live pin moved -
```sh
kubectl get deploy nextcloud -n office -o jsonpath='{.spec.template.spec.containers[0].image}' | grep -c 'nextcloud:35\.0\.4@sha256:'   # EXPECT 1 (prints 0 on 35.0.3, measured 2026-12-14)
```
then let the next sweep re-scan; agent-authored rows never auto-close, so if either is still open after that sweep, close it with
`runbooks/policy-cli.py finding close <id> --reason 'nextcloud 35.0.4 live (plan nextcloud-notify-push-35.0.4)' --commit "$(cat $X/bump-sha.txt)"`.
**F-28a97f50 / its 35.0.4 successor is expected to stay open after this bump** (state on the sweep_findings record); never hand-close or accept it here. Retire this plan file in the
commit that records the window. Keep `$X` until the next 23:00 Longhorn backup covers the 35.0.4 state, then delete the dump and the config tar (secrets).

## 4. Verification

`nc_snap $X/post` first. Baseline is `$X/predrain` (after the app pre-drain, before the image moved). Every gate states what a failure prints.

**G1 - the new digest runs everywhere, the old one nowhere.** (Live imageIDs carry the index digest: measured `docker.io/library/nextcloud@sha256:8b59ac6b...`
on all three containers today.) Pods are selected by LABEL, never by a pod-name regex: the pod-template-hash uses the alphabet `bcdfghjklmnpqrstvwxz2456789`,
so a hex-only name filter (`^nextcloud-[0-9a-f]{6,}`) drops the new app pod as soon as its hash contains g/h/k/... (dry-tested: `nextcloud-6c4d7hkq9-...`
is dropped, today's `8b99fc685` matched by chance).
```sh
kubectl get pods -n office -l app.kubernetes.io/name=nextcloud,app.kubernetes.io/component=app -o jsonpath='{range .items[*]}{.metadata.name}{" "}{range .status.containerStatuses[*]}{.name}{"="}{.imageID}{" "}{end}{"\n"}{end}' > $X/imageids.txt
kubectl get pods -n office -l app=nextcloud-notify-push -o jsonpath='{range .items[*]}{.metadata.name}{" "}{range .status.containerStatuses[*]}{.name}{"="}{.imageID}{" "}{end}{"\n"}{end}' >> $X/imageids.txt
wc -l < $X/imageids.txt                                  # EXPECT 2 (one app pod, one notify-push pod; 3+ = an old pod still terminating: re-read)
grep -o 'sha256:5595ae23' $X/imageids.txt | wc -l        # EXPECT 3 (main + worker in one pod, notify-push). If 2.2 re-resolved the digest, use its first 8 hex chars
grep -o 'sha256:8b59ac6b' $X/imageids.txt | wc -l        # EXPECT 0. >=1 = the old generation still serves or a pull failed
kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}'     # EXPECT 9.4.6 deployed after 3.3; 9.4.7 deployed after 3.6
```
Known-bad baseline (measured live 2026-12-14 on the 35.0.3 pods with exactly these two commands): `wc -l` 2, `5595ae23` (then `f5c16074`) count **0**, `8b59ac6b` count
**3** - i.e. run before the bump, the EXPECT 3 and EXPECT 0 lines both fail. They are run in 2.1 (known-bad baseline) before the bump; a post-bump PASS is only trusted after that baseline read 0 / 3.

**G2 - CONTENTS ASSERTION: the instance is Nextcloud 35.0.4, fully migrated, out of maintenance, with its data.**
```sh
python3 $X/nc_gate.py $X/predrain $X/post 35.0.4; echo "gate rc=$?"                    # EXPECT GATE PASS, rc=0, "INFO migrations 578 -> N" with N >= 578
python3 $X/nc_gate.py $X/predrain $X/post 35.0.3; echo "CONTROL rc=$?"                 # CONTROL: EXPECT FAIL versionstring + rc=1 (the gate reads the post state)
kubectl logs deploy/nextcloud -n office -c nextcloud | grep -c -i -e 'Update successful'           # EXPECT >=1 on the FIRST pod after 3.3 (0 after the 3.6 restart: expected there)
kubectl exec deploy/nextcloud -n office -c nextcloud -- grep -c "OC_Version = array(35,0,4," /var/www/html/version.php   # EXPECT 1 (the PVC copy, written last by the entrypoint)
```
HARD FAIL shapes: `status.txt lacks /versionstring.../`, `status.txt lacks /maintenance: false/` (stuck maintenance -> 5.1/5.2), `status.txt lacks
/needsDbUpgrade: false/` (upgrade interrupted -> 5.2); all three `status.txt lacks` lines plus `apps.json unreadable` (occ cannot load: the Mail vendor
failure -> 5.1); `db mail_accounts` / `db mail_mailboxes ... (must be EXACT)`. NOT a 5.x trigger: a `LOOK db filecache/mail_messages/calendarobjects/
migrations shrank` line is an operator look only - ordinary deletes and cron expiry shrink these tables (the reviewer saw oc_filecache go 35341 -> 35336
between two reads on 2026-12-14); read the size of the drop and decide, do not roll back on it. A migrations count that did not grow is INFO: the version
and needsDbUpgrade lines are the proof.

**G3 - app-set parity (silently re-disabled apps).** In `nc_gate` (`enabled app SET changed`, `app <x> is not enabled` for mail, calendar, contacts,
google_synchronization, notify_push, whiteboard, openclaw_mail, integration_openai, assistant). Plus:
```sh
kubectl logs deploy/nextcloud -n office -c worker | grep -i openclaw_mail                                   # INFO only, not a gate
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:update --showonly | wc -l               # report only: a 35.0.4-only app release may appear; take it with 3.2's commands + G4
```
The worker line is INFO: the worker's 60 s enable loop (30 x 2 s) usually gives up while `occ upgrade` holds maintenance mode (today's healthy pod logged
`openclaw_mail: gave up enabling after 60s` while `occ app:list` shows `openclaw_mail 0.1.0` enabled). `openclaw_mail` being enabled is gated by `nc_gate`
(required-enabled list). If `nc_gate` reports `app openclaw_mail is not enabled`: `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:enable
openclaw_mail` (idempotent; `app:enable` only, never `app:install` - it is not an appstore app), then re-run `nc_snap $X/post; python3 $X/nc_gate.py $X/predrain
$X/post 35.0.4`.

**G4 - Mail (the operator's HARD GATE; contents, not a smoke test).** CONTENTS ASSERTION: Mail still holds all three accounts and every cached mailbox, its
code loads, and it can talk to its server - `nc_gate` (`mailboxes.txt` per account exact against the same-day baseline; DB `mail_accounts` and
`mail_mailboxes` exact; a shrinking `mail_messages` is a `LOOK` line, not a fail) plus:
```sh
kubectl exec deploy/nextcloud -n office -c nextcloud -- php -r 'require "/var/www/html/custom_apps/mail/vendor/autoload.php"; echo "MAIL_AUTOLOAD_OK\n";'    # EXPECT MAIL_AUTOLOAD_OK. FAILS as "Failed opening required", rc 255 (control in 2.4)
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:diagnose 1 | grep -c -i 'IMAP connection test passed'     # EXPECT 1
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:sync 1; echo "sync1 rc=$?"                                # EXPECT rc=0
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:sync 999; echo "CONTROL sync999 rc=$?"                    # CONTROL: EXPECT "does not exist", rc=1
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:sync 3; echo "sync3 rc=$?"                                # EXPECT rc=0 (second provider)
kubectl logs deploy/nextcloud -n office -c nextcloud --since-time="$(cat $X/gate-start.txt)" > $X/g4-log.txt; echo "logs rc=$? lines=$(wc -l < $X/g4-log.txt)"     # EXPECT rc=0, lines > 0
#   $X/gate-start.txt = the timestamp written right before the change this G4 run judges (3.2: before app:update --all; post-bump: before 3.3's push)
grep -v -E '" [0-9]{3} [0-9-]+ "' $X/g4-log.txt | grep -c -i -e 'custom_apps/mail' -e 'Failed opening required'   # EXPECT 0 (access-log lines dropped first: browsing Mail requests /custom_apps/mail/js/... - reviewer 2026-12-21)
grep -c 'GET /status.php' $X/g4-log.txt                                                           # POSITIVE CONTROL (pod of any age): EXPECT >= 1 (probe/exporter traffic; measured 7542 on 2026-12-21)
printf '%s\n' "PHP Fatal error:  Uncaught Error: Failed opening required '/var/www/html/custom_apps/mail/vendor/autoload.php'" > $X/g4-replay.txt
grep -v -E '" [0-9]{3} [0-9-]+ "' $X/g4-replay.txt | grep -c -i -e 'custom_apps/mail' -e 'Failed opening required'   # REPLAY: EXPECT 1 (the filtered grep still detects the failure string)
```
The container stream carries the entrypoint/`occ upgrade` output and Apache's error log; it does NOT carry `kubectl exec ... occ` stderr (those surface in the
autoload and `mail:account:sync` lines) nor `data/nextcloud.log`. The autoload line, not the log grep, is the primary Mail code gate. Not gates (known, benign):
account 2 (iCloud) intermittent STATUS errors; `mail:account:diagnose` exiting 2 on a Gmail account (`[Google Mail]` container); message counts moving with
traffic. Never run `mail:clean-up`. The `sync 999` / `sync 3` lines are carried from the executed 35.0.3 plan and were not re-run by me on 2026-12-14
(`diagnose 1` and the autoload pair were).

**G4b - attended look (executor in Chrome; passwords and 2FA are operator-only).** Open Mail, open the INBOX of account 1 and one message body, open the
compose window. A blank Mail page or a 500 on the body is a FAIL even with every command above green. Then Administration settings -> Artificial
intelligence: the OpenAI/LocalAI integration lists one connected service (migrated from the 5.x single config) and the task-type provider choices are not
blank. A blank provider list is an integration_openai migration issue: report it to the operator; it does NOT trigger 5.3 (no data path, the app
re-reads its config), it is fixed in that settings page.

**G5 - cron runs on the new image.**
```sh
T=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo $T          # wait >= 6 min, then:
kubectl get jobs -n office --sort-by=.metadata.creationTimestamp -o custom-columns=NAME:.metadata.name,CREATED:.metadata.creationTimestamp,SUCCEEDED:.status.succeeded,FAILED:.status.failed | grep nextcloud-cron | tail -2
#   PASS: a Job CREATED after $T with SUCCEEDED 1, FAILED <none>. FAILED >= 1 = every-occ-fails shape (5.1)
NOW=$(date +%s); LC=$(kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ config:app:get core lastcron 2>/dev/null); echo "lastcron age $((NOW-LC))s"
[ $((NOW-LC)) -lt 600 ] && echo CRON_FRESH || echo CRON_STALE          # EXPECT CRON_FRESH
[ $((NOW-LC)) -lt 1 ] && echo CRON_FRESH || echo "CONTROL: CRON_STALE"  # CONTROL: must print CRON_STALE
```

**G6 - files are there (CIFS data mount readable through the new pod).** `datadirectory` is `/var/www/html/data` (read live 2026-12-14).
```sh
kubectl exec deploy/nextcloud -n office -c nextcloud -- sh -c 'ls /var/www/html/data | wc -l'                       # EXPECT >= 5 (user dirs + appdata + log); 0 = data volume not mounted
kubectl exec deploy/nextcloud -n office -c nextcloud -- sh -c 'ls /var/www/html/data-nope 2>/dev/null | wc -l'      # CONTROL: EXPECT 0
```
`nc_gate` prints a `LOOK` line if `oc_filecache` shrank (operator look; a mass drop of thousands alongside a G6 FAIL is the real signal).

**G7 - public edge, login page, push.** Host from the live route (never typed into the repo):
```sh
H=$(kubectl get httproute nextcloud -n office -o jsonpath='{.spec.hostnames[0]}')
curl -s --max-time 15 https://$H/status.php | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['versionstring'], d['maintenance'], d['needsDbUpgrade'])"   # EXPECT 35.0.4 False False
curl -s --max-time 15 https://$H/login | grep -c -i data-requesttoken             # EXPECT 1 (the rendered login shell, not an Envoy error page)
curl -s --max-time 15 https://$H/robots.txt | grep -c -i data-requesttoken        # CONTROL: EXPECT 0
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ notify_push:self-test | grep -c '✗'      # EXPECT 0 (fails as "✗ push server is running the same version as the app" if the daemon did not restart onto 1.5.1)
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ notify_push:self-test | grep -c '✓'      # EXPECT 6 (measured 6 today; 0 = the reader, not the app, is broken)
kubectl exec deploy/nextcloud-notify-push -n office -- /var/www/html/custom_apps/notify_push/bin/x86_64/notify_push --version             # EXPECT notify_push 1.5.1 (1.4.2 today)
```
Login is Nextcloud-native; there is no Authentik path to verify.

**G8 - the metrics still arrive.**
```sh
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
q() { curl -s --max-time 10 --data-urlencode "query=$1" http://localhost:19090/api/v1/query | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(len(r), [x['value'][1] for x in r][:2])"; }
q 'nextcloud_up == 1'                        # EXPECT 1 ['1']
q 'up{job="nextcloud-metrics"} == 1'         # EXPECT 1 ['1']
q 'nextcloud_files_total > 35000'            # EXPECT 1 [...]  (baseline 35341)
q 'nextcloud_users_total == 3'               # EXPECT 1 ['3']
q 'nextcloud_up == 0'                        # CONTROL: EXPECT 0 []
kill $PF 2>/dev/null
```
CONTROL: metric nextcloud_up - the exporter's own login against the upgraded server; one series equal to 1 (0 or absent = the exporter cannot read the app).
CONTROL: metric up - scrape target `nextcloud-metrics` is 1 (the exporter pod is not restarted by this plan).
CONTROL: metric nextcloud_files_total - floor 35000 against 35341; an empty library would pass a bare "series present" check.
CONTROL: metric nextcloud_users_total - exact 3.
(All five queries were run live on 2026-12-14 with the values above. Do not gate on `nextcloud_scrape_errors_total`: lazily-born counter, F-a6b4b30c.)

**G9 - settle.** 15 minutes after the 3.6 restart: all `nextcloud*` pods Running/Completed, `restartCount` 0 on the app pod, and a fresh
`nc_snap $X/post2; python3 $X/nc_gate.py $X/predrain $X/post2 35.0.4` still `GATE PASS`.

## 5. Rollback

A bare `git revert` of the bump is NOT a rollback once the new pod has started: the 35.0.3 image refuses 35.0.4 data (entrypoint lines 184-186) and crash-loops.
Recover FORWARD first (5.1/5.2); go back in time (5.3) only on an operator decision.

**5.1 Stuck maintenance mode, a broken app (Mail), or a disabled app after `occ upgrade` / the pre-drain.** Symptoms: `maintenance: true`; every `occ` dies
with an autoload error naming `custom_apps/<app>`; cron Jobs FAILED; `nc_gate` reports a lost app.
```sh
# 1. only if an autoload error names the app: move it aside so occ can load at all
kubectl exec deploy/nextcloud -n office -c nextcloud -- mv /var/www/html/custom_apps/mail /var/www/html/custom_apps/mail.broken
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ status
# 2. finish the interrupted upgrade, leave maintenance
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ upgrade
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ maintenance:mode --off
# 3. reinstall the app cleanly from the appstore
kubectl exec deploy/nextcloud -n office -c nextcloud -- rm -rf /var/www/html/custom_apps/mail.broken
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:install mail
# 4. anything that moved to Disabled: re-enable (google_synchronization needs --force; openclaw_mail is NOT an appstore app - app:enable only, never app:install)
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:enable --force google_synchronization
```
Mail accounts and cached mailboxes live in the DB, not in `custom_apps/mail`, so the reinstall keeps them - G4's exact mailbox counts prove it. Same recipe
for `integration_openai` (substitute the app id) if its 6.0.x migration leaves it unloadable; its provider/service config lives in `oc_appconfig`, which the
reinstall does not touch. Then section 4 in full. If only maintenance is stuck: step 2 alone. This is the 2026-06-06 recovery (memory
`project_nextcloud_upgrade_mailapp`), written for the `nextcloud-config` volume (`custom_apps` subPath).

**5.2 The startup probe (26 min budget) or a node event killed the container mid-upgrade.** The kubelet restarts it. Killed during the rsync (no `Initializing
finished` in `kubectl logs --previous`): nothing was migrated, the restart re-runs the upgrade. Killed during `occ upgrade`: `version.php` is already 35.0.4 on
the PVC, the entrypoint skips the upgrade branch and starts Apache with maintenance still on: run 5.1 step 2, then section 4. With `retries: 0` Flux does not
roll anything back underneath you.

**5.3 Full rollback to 35.0.3 - operator decision only (data written since 2.5 is lost from the DB).** The CIFS data PVC `nextcloud-data` is not touched in any
step; no PVC or PV is deleted (storage-safety rules). Files uploaded during the window survive on the share and are re-indexed by a later `occ files:scan --all`.
```sh
# (a) freeze GitOps and stop every writer of the two Longhorn volumes
flux suspend kustomization nextcloud -n office; flux suspend helmrelease nextcloud -n office
kubectl scale deploy/nextcloud deploy/nextcloud-notify-push -n office --replicas=0
kubectl patch cronjob nextcloud-cron -n office -p '{"spec":{"suspend":true}}'
kubectl wait --for=delete pod -l app.kubernetes.io/name=nextcloud,app.kubernetes.io/component=app -n office --timeout=5m
kubectl get pods -n office --field-selector=status.phase=Running -o name | grep -c nextcloud-cron     # EXPECT 0 before going on
# (b) DB back to the 2.5 dump - CHECK THE FILE FIRST, the DROP is irreversible
tail -c 200 $X/nextcloud-pre-35.0.4.sql | grep -c 'Dump completed'                                      # 1 or STOP
kubectl exec nextcloud-mariadb-0 -n office -c mariadb -- sh -c 'mariadb -uroot -p"$(cat $MARIADB_ROOT_PASSWORD_FILE)" -e "DROP DATABASE nextcloud; CREATE DATABASE nextcloud CHARACTER SET utf8mb4 COLLATE utf8mb4_bin"'
kubectl exec -i nextcloud-mariadb-0 -n office -c mariadb -- sh -c 'mariadb -uroot -p"$(cat $MARIADB_ROOT_PASSWORD_FILE)" --default-character-set=utf8mb4' < $X/nextcloud-pre-35.0.4.sql
```
If `$X`'s dump is unusable, the fallbacks in order:
1. Longhorn snapshot **`nextcloud-mariadb-pre-35-0-4`** (2.6, same instant as the dump, predates the pre-drain): with `nextcloud-mariadb` stopped
   (`kubectl scale statefulset/nextcloud-mariadb -n office --replicas=0` after (a), wait for its pod to be gone so the volume detaches), Longhorn UI ->
   Volume `nextcloud-mariadb` -> Attach in Maintenance Mode -> Snapshots -> Revert to `nextcloud-mariadb-pre-35-0-4` -> Detach, then scale it back to 1 and
   skip the DROP/import above. Revert it TOGETHER with `nextcloud-config` in (c). Check it is still there first:
   `kubectl get snapshots.longhorn.io nextcloud-mariadb-pre-35-0-4 -n storage -o jsonpath='{.status.readyToUse}'` (EXPECT true; NotFound => next line).
2. The daily `office/db-dump-nextcloud-mariadb` output on PVC `db-dumps` (21:51 UTC the evening before: loses the day's writes).
3. The 23:00 Longhorn backup of `nextcloud-mariadb`, restored per `docs/sops/backup.md`.
(c) Code, apps and config: revert Longhorn volume `nextcloud-config` (detached after (a)) to snapshot `nextcloud-config-pre-35-0-4` - Longhorn UI -> Volume ->
Attach in Maintenance Mode -> Snapshots -> Revert -> Detach. Snapshot gone: restore the last 23:00 backup into the volume per `docs/sops/backup.md` and
`docs/sops/longhorn.md`; then put the exact pre-window `config/` back from `$X/config-pre-35.0.4.tar` once a 35.0.3 pod runs. The snapshot predates the app
pre-drain, consistent with the dump (apps return to the 1.5 versions, notify_push to 1.4.2). DB and config volume go back TOGETHER.
```sh
# (d) git: restore both manifests from the commit before the bump (whole-file restore; check nothing else landed on them since)
cd /Users/mu/code/cberg-home-nextgen; git fetch origin main; git merge --ff-only origin/main
git log --format='%h %s' "$(cat $X/bump-sha.txt)^..HEAD" -- kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml
#   EXPECT only the bump (and the 3.6 restore). Any other subject => STOP and hand-merge with the operator.
for P in kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml; do git show "$(cat $X/bump-sha.txt)^:$P" > "$P.rollback-tmp"; mv "$P.rollback-tmp" "$P"; done
grep -c -e '35\.0\.3@sha256' kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml     # EXPECT :2 and :1
printf '%s\n\n%s\n' 'revert(nextcloud): back to 35.0.3 after DB dump + nextcloud-config snapshot restore (plan nextcloud-notify-push-35.0.4 5.3)' 'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' > $X/msg-rollback.txt
git commit --only kubernetes/apps/office/nextcloud/app/helmrelease.yaml kubernetes/apps/office/nextcloud/app/notify-push.yaml -F $X/msg-rollback.txt
git show --stat HEAD; git log -1 --format=%s; git push origin main
kubectl patch cronjob nextcloud-cron -n office -p '{"spec":{"suspend":false}}'
flux resume helmrelease nextcloud -n office; flux resume kustomization nextcloud -n office
```
Confirm back: `occ status` 35.0.3.2 with maintenance false; HelmRelease Ready; `nc_snap $X/rb; python3 $X/nc_gate.py $X/pre $X/rb 35.0.3` = `GATE PASS`
(against `$X/pre`, the pre-drain baseline); G4, G5, G7 green (G7 status.php expecting 35.0.3). The old digest `8b59ac6b` is cached on k8s-nuc14-01 and
still the Hub `35.0.3` tag (read 2026-12-14). The direct `kubectl scale/patch` and `flux suspend` in (a) are the one place this plan leaves GitOps, as in the
executed 35.0.3 plan. **(d) was dry-run 2026-12-14** in a scratch git repo seeded with today's two manifests (pre -> 3.3 edits -> bump -> 3.6 restore ->
close, then (d) verbatim): `git log` listed exactly `close` and `bump`, greps printed `helmrelease.yaml:2` / `notify-push.yaml:1`, `git diff` against
"pre" EMPTY. (a)-(c) are not rehearsed (neither precedent needed them).

**5.4 Abandon before 3.3** (after 3.2): nothing in git to revert. The app updates stay (standing policy) unless Mail could not be made green on 35.0.3 -
then 5.3 (b)+(c) return the apps to the pre-window state. Restart `deploy/nextcloud-notify-push` once (`kubectl rollout restart`, the documented post-change
step in `notify-push.yaml`) so the daemon matches the 1.5.1 app. Clear the marker and the silence, delete the two snapshots.

## 6. Interference notes

- **Blast radius.** Namespace `office` only. `deployment/nextcloud` restarts twice (~8-15 min with rsync + `occ upgrade`, then ~4 min); the public hostname
  behind `envoy-external` answers 503 meanwhile. `nextcloud-notify-push` rolls once (desktop/mobile live notifications drop and reconnect). NOT restarted:
  `nextcloud-mariadb`, `nextcloud-redis`, `nextcloud-metrics`, `nextcloud-whiteboard`, `nextcloud-mcp`. Clients (`nextcloud-mcp`, OpenClaw mail/calendar
  integration incl. the `openclaw_mail` draft route, sync clients) see errors during the outage and reconnect. Do not start within ~10 min before a
  scheduled OpenClaw briefing that reads Nextcloud mail or calendar.
- **`bitnamilegacy-exit-nextcloud-db`** (draft, exclusive): never the same window. Either order works. If THIS plan runs first, the exit plan's fixed
  figures (`exactly 215 CREATE TABLE`, row/CHECKSUM baselines) must be re-measured on 35.0.4 before it runs - a 35.0.4 or app migration that adds a
  table makes its fail-closed dump gate stop it (safe, but a wasted window). If the exit plan runs first, premise `db-is-still-bitnami-sidecar-11.8.3`
  fails and this plan must be re-planned (DB commands name `nextcloud-mariadb-0`). Reciprocity: the WORKING-TREE draft of the exit plan (edited
  2026-12-14 09:22) now lists `nextcloud-notify-push-35.0.4` in its `conflicts_with`; HEAD does not yet. The scheduler must commit that side together
  with this file (`--validate` does not check reciprocity).
- **Other open office plans** (`mealie-3.32.0`, `paperless-ngx-fleet-3.5.0`, `penpot-cache-9.2`, `pgvector-fleet-1.0.0`, `app-template-5.4.0`, the
  `nextcloud-mcp-*` drafts/blocked): conflicts only because of the namespace-wide silence and because the nextcloud-mcp gates read Nextcloud.
  `app-template-5.4.0` rolls ~10 office HelmReleases (affine, affine-pg/-redis, arag-web, mealie, nextcloud-mcp, penpot-cache/-db, sure-pg/-redis,
  vaultwarden); the 2.7 silence (4 h TTL) would hide their alerts, and nextcloud-mcp's readiness depends on this outage. Reciprocity: its HEAD/working-tree
  `conflicts_with` does NOT yet list this plan - the scheduler must add `nextcloud-notify-push-35.0.4` there in the same commit. `redis-fleet-8.12.2` restarts `nextcloud-redis`
  (file locks + the notify_push bus).
- **Step 0 of the window (safe auto-updates) runs first as always**; the `*nextcloud*` deny rule keeps PR #731 out of it. Nothing else in `office` may be
  mid-roll when 3.2 starts.
- **integration_openai 6.x** changes the AI provider IDs the Assistant uses (1.4). Anything that pins a provider by ID (none found in this repo:
  `rg integration_openai kubernetes/` is the check the executor may repeat) would need re-selecting in the AI admin settings - G4b.
- **Operator option, not decided here:** every Nextcloud server bump needs the temporary `failureThreshold: 50` and costs a second pod roll to restore it.
  Leaving the startup budget permanently high would remove both, at the price of a slower restart of a genuinely hung pod.
- **Cleanup:** the two Longhorn snapshots, the silence, the update marker, and `$X` (dump + config tar hold application data and secrets; never commit them).
- No reboot, no node drain, no PVC/PV operation, no Authentik or Homepage change, no HA restart (no voice-link gate applies).
