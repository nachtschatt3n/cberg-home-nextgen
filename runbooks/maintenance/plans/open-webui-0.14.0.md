---
plan_id: open-webui-0.14.0
component: open-webui
pr: 695                               # Renovate image PR (v0.13.5 -> v0.14.0). The chart half is #708 (autoclosed 2026-12-14) or its
                                      # successor chart PR, if open (18.5.0 -> 19.0.0), and the redis-sidecar half rides inside Renovate
                                      # #675 (one PR for all nine redis files). This plan lands all three open-webui legs in ONE commit;
                                      # merge NONE of those PRs (section 1.5).
kind: image                           # image + chart + bundled redis in one commit; the image is the migrating half
current: "image ghcr.io/open-webui/open-webui:v0.13.5 + chart open-webui 18.5.0 + bundled redis:8.12.0-alpine (pipelines main@sha256:b48e9bc3... unchanged)"
target: "image ghcr.io/open-webui/open-webui:v0.14.0 (index digest sha256:91698f9fdb11b70a07db780f95a1d4dd06ffdfa36a0830424bb0ff4312e12c10, measured 2026-12-09) + chart open-webui 19.0.0 + bundled redis:8.12.2-alpine (index digest sha256:7c001f908c1ff6b7cb87fabf75dce17abea4de0f4a4a1e26d94a43a7c2a4ddb2, tag RE-PUSHED 2026-12-11T03:05Z, measured 2026-12-12; 2.6 re-reads it as REDIS_INDEX and 4.1 compares against that, never this literal)"
update_type: security                 # security-driven (finding_refs). Semver: image minor at app major 0 (= the breaking axis), chart major
                                      # (appVersion-only, section 1.2), redis patch.
risk: medium                          # 9 forward-only alembic revisions run in place on the only copy of every chat/model/user (sqlite on
                                      # pvc open-webui-20g); two of them rewrite data (a column rename on `chat`, JSON rewrites of model
                                      # meta / config / user settings) and one hashes API keys one-way. Mitigated by the in-pod sqlite
                                      # online-backup copy (3.2) + a fresh Longhorn backup; single replica, so no mixed-version window.
est_duration_min: 45                  # pre-checks 10 . DB copy 3 . commit+pre-commit hook+push 4 . reconcile/pull/9 migrations 6 .
                                      # verification 14 (incl. 600 s timing guard) . retries-restore commit 4 . attended browser check 4
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/open-webui
    - statefulset/open-webui            # image v0.13.5 -> v0.14.0 AND pod-template labels (chart); runs alembic on start; init copy-app-data uses the same image
    - deployment/open-webui-redis       # ROLLS: image 8.12.0 -> 8.12.2-alpine AND chart labels. No volume, no auth, no ACL (ephemeral pub/sub + app cache)
    - pvc/open-webui-20g                # webui.db migrated in place; pre-copy webui.db.pre-0.14.0 written beside it (3.2)
    - httproute/open-webui              # READ only (4.6, the public path through envoy-external); not modified
    # NOT rolled: deployment/open-webui-pipelines (pipelines subchart 0.12.2 in both 18.5.0 and 19.0.0; render diff shows no change to its
    # template), pvc/open-webui-pipelines-new, service/open-webui (LB 192.168.55.28), secret/open-webui-tts-secret (read by env only).
  shared: [monitoring]                  # 4.3 reads Prometheus (kube-state-metrics), the window's instrument. No gateway, storage-class, DNS or CNI change.
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): cilium-1.20.5, coredns-1.50.5, envoy-proxy-config-distroless-v1.40.0, envoy-proxy-config-distroless-v1.40.2
  # Same Renovate PR (#675) / same coverage group (shared redis repo, F-8792dba3):
  - redis-fleet-8.12.2                  # draft - owns the other 8 redis stores (5 still on 8.12.0, 3 on 8.12.1); its CONDITIONAL leg 9 edits
                                        # the SAME open-webui redis tag line when this plan has no window stamp (its 1.5). Separate windows so
                                        # each plan's redis-restart gates are attributable and the #675 rebase is seen in between (section 6).
  # Same app / same release / same chart source:
  # 2026-12-14 review: dead ref mcpo-0.0.22 pruned (executed 2026-12-13, plan file retired).
  - phonon-tts-0.8.2                    # draft - the TTS backend open-webui's Read Aloud uses (operator check step 5)
  - flux-oci-chart-sources              # vetted, sun-attended:2026-12-20 (moved from 12-13 by the operator, etcd) - re-points THIS chart source and rolls statefulset/open-webui + redis (stage 5)
  - helm-drift-detection                # vetted, sat-attended:2026-12-19 - asserts Helm revisions identical; this plan makes open-webui revision N+1 and N+2
  - flux-reconciler-impersonation       # blocked - changes WHO applies the HelmRelease this plan relies on
  - flux-fleet-0.65.0                   # draft (recommends sat-attended:2026-12-26) - Flux controllers roll: the GitOps apply path; lists this plan reciprocally
  # Storage / nodes / network under a forward-only migration:
  - longhorn-1.13.0                     # draft - open-webui-20g is the volume we copy and may restore from
  - talos-linux-1.14.6                  # blocked - node drains/reboots would confound the single-replica pod gates
  - etcd-timeouts-5000-500              # blocked - control-plane timing change during the StatefulSet roll
  - envoy-gateway-1.10.1                # draft 2026-12-14 - rolls the envoy-gateway controller on the public edge 4.6 reads; its own gates
                                        # (its 2.4) read this app's external HTTPRoute. Not yet reciprocal (section 6).
  # The window's instrument (4.3 reads Prometheus):
  - kube-prometheus-stack-94.7.1        # draft - a same-night kube-prometheus-stack roll confounds the 2.9 and 4.3 gates; lists this plan reciprocally
  # plan-refine 2026-12-12: dead ref(s) redis-fleet-8.12.1 pruned (executed + retired 2026-12-12, 5977fefab).
  # 2026-12-12 review fix: superseded kube-prometheus-stack-94.5.0 and flux-fleet-0.63.0/0.63.1/0.64.0/0.64.1 replaced by their live drafts.
exclusive: false
security_ref: F-4030f552              # detail lives in the DB only (docs/sops/vulnerability-disclosure.md)
capability_change: true               # user-visible new capabilities and behaviour changes (section 1.4): Teams/sharing, programmable automations,
                                      # Programmatic Tool Calling and Tool Sandbox (admin opt-in), default tool-output cap 100k chars, legacy
                                      # .doc/.ppt no longer read by the built-in extractor, API keys shown once, renamed built-in tools/API paths.
rollback_class: backup-restore        # FORWARD-ONLY schema: v0.13.5's alembic does not contain revision 3b7e1c9a5f20 (new head), and
                                      # 3b7e1c9a5f20 hashes API keys irreversibly. Rollback = restore webui.db.pre-0.14.0 (section 5), not a revert alone.
restore_proof: "3.2 gate (copy checked for alembic head 5e7a2c9d4b13, chat + chat_message counts equal live, integrity_check ok) + 5.2 sha256 equality to PRE_SHA + 5.2 PASS lines RESTORED_ALEMBIC/CHATS/INTEGRITY"
backup_gate: "Completed Longhorn backup of open-webui-20g < 26h (runbooks/longhorn-backup-age.py --max-hours 26 open-webui-20g exits 0; 12.3h FRESH on 2026-12-09), PLUS the in-pod sqlite online-backup copy /app/backend/data/webui.db.pre-0.14.0 taken in 3.2 immediately before the commit, with COPY_ALEMBIC 5e7a2c9d4b13, COPY_CHATS and COPY_CHAT_MESSAGES equal to the live counts and COPY_INTEGRITY ok."
finding_refs:
  - F-4030f552                        # security: the open-webui v0.13.5 image row (security-driven; COVERED lane). Contextual tier on the record.
  - F-e3f8b7d8                        # security: the redis:8.12.0-alpine image row. This plan moves only ai/open-webui-redis; databases/redis,
                                      # superset, affine, paperless-ngx and tube-archivist are still on 8.12.0-alpine (repo grep 2026-12-12;
                                      # owned by redis-fleet-8.12.2), so the row stays open after this plan (do NOT close it here).
  - F-c4303aae                        # version: open-webui image v0.13.5 -> 0.14.0
  - F-3cdb3585                        # version: open-webui chart 18.5.0 -> 19.0.0 (major)
  - F-e8a41b1b                        # version: open-webui redis 8.12.0-alpine -> 8.12.2-alpine
review: needs-fix@2026-12-14   # plan-reviewer 2026-12-14: needs-fix (see status note)
status: draft   # 2026-12-14 final scheduler: NEEDS-FIX: rollback 5.3 needs chart 18.5.0 from helm.openwebui.com, which served it 0-byte on 2026-12-14; add a pre-check gating the 18.5.0 artifact (or a cached copy) before the window
window: null   # 2026-12-14: needs-fix, not slotted
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-09"
premises:
  # Read-verb only. Each was run 2026-12-09 and returned the expected value.
  - id: app-image-current
    why: >-
      current: claims v0.13.5 on the StatefulSet. v0.14.0 means the work is already applied (retire the plan); anything else means the
      alembic baseline in 2.3, the migration chain in 1.3 and the rollback image in 5.2 are wrong. Stop and re-plan.
    run: kubectl get sts open-webui -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/open-webui/open-webui:v0.13.5
  - id: chart-current
    why: >-
      The live HelmRelease must still pin chart 18.5.0. 19.0.0 means the chart PR (#708, autoclosed 2026-12-14, or its successor) was merged ahead of the image (label-only, harmless,
      but 3.3's chart sed then matches nothing: drop that one -e and re-run the dry test).
    run: kubectl get helmrelease open-webui -n ai -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: 18.5.0
  - id: redis-image-current
    why: >-
      The bundled redis must still be 8.12.0-alpine. 8.12.2-alpine means either redis-fleet-8.12.2 leg 9 carried it or Renovate #675
      was merged (section 1.5): drop the redis -e from 3.3 and record which.
    run: kubectl get deploy open-webui-redis -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: redis:8.12.0-alpine
  - id: redis-non-persistent
    why: >-
      The redis leg's rollback is a plain revert ONLY because this redis holds no durable state (no volume, no command flags, chart
      default). A volume appearing means it became durable and needs a backup first.
    run: kubectl get deploy open-webui-redis -n ai -o jsonpath='{.spec.template.spec.volumes}{"vols-end"}'
    expect_exact: vols-end
  - id: repo-image-pin-unique
    why: 3.3 edits by exact-line sed. The image tag line must occur exactly once or the sed misses or double-hits.
    run: 'grep -c -E ''^      tag: v0\.13\.5$'' kubernetes/apps/ai/open-webui/app/helmrelease.yaml'
    expect_exact: "1"
  - id: repo-chart-pin-unique
    why: Same, for the chart version line.
    run: 'grep -c -E ''^      version: 18\.5\.0$'' kubernetes/apps/ai/open-webui/app/helmrelease.yaml'
    expect_exact: "1"
  - id: repo-redis-pin-unique
    why: Same, for the bundled redis tag line.
    run: 'grep -c -E ''^          tag: 8\.12\.0-alpine$'' kubernetes/apps/ai/open-webui/app/helmrelease.yaml'
    expect_exact: "1"
  - id: hr-ready
    why: A HelmRelease that is already failing would mask whether this upgrade broke it.
    run: kubectl get helmrelease open-webui -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: chart-source-ready
    why: >-
      Flux must be able to fetch chart 19.0.0; a failing HelmRepository leaves the HelmRelease Ready=True on 18.5.0 and 3.4 times out
      (hr-ready cannot see it). Can fail: flux-system/open-webui logged IndexationFailed ("empty index.yaml file") at 2026-12-14T08:13Z
      and was Ready=False from ~08:07Z until 08:20:14Z. Necessary, not sufficient: at 09:30 CET it read True while the 19.0.0 tarball
      was still empty, so the 2.6 CHART_GATE digest check is the gate for the artifact itself. Re-measured 2026-12-14 (review
      round 2): HTTP 200, content-length 204250, Last-Modified 2026-12-13T20:57Z, sha256 7fcd078bb6bd4259725f866b8c2adbea4c3b06b0ef23681313f111b5555027dc
      = index digest -> CHART_GATE PASS; HelmRepository Ready=True. Both gates stay as they are.
    run: kubectl get helmrepository open-webui -n flux-system -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: volume-healthy
    why: The migration writes the only copy of the DB. Do not run it on a degraded volume.
    run: kubectl get volume open-webui-20g -n storage -o jsonpath='{.status.robustness}'
    expect_exact: healthy
  - id: longhorn-backup-exists
    why: >-
      A Completed Longhorn backup must exist. Freshness (< 26h) is the 2.2 longhorn-backup-age.py gate, because the premise runner
      refuses python3.
    run: kubectl get backups.longhorn.io -n storage -o jsonpath='{.items[?(@.status.volumeName=="open-webui-20g")].status.state}'
    expect_contains: Completed
---

# open-webui app v0.13.5 -> v0.14.0 + chart 18.5.0 -> 19.0.0 + bundled redis 8.12.0 -> 8.12.2-alpine (one commit, nine migrations, one roll)

## 1. Summary & why held

### 1.1 What changes

One commit to `kubernetes/apps/ai/open-webui/app/helmrelease.yaml` (four lines, dry-tested in 3.3):

- `spec.values.image.tag: v0.13.5 -> v0.14.0` (Renovate #695)
- `spec.chart.spec.version: 18.5.0 -> 19.0.0` (Renovate #708, autoclosed 2026-12-14, or its successor chart PR, if open)
- `spec.values.websocket.redis.image.tag: 8.12.0-alpine -> 8.12.2-alpine` (the open-webui line of Renovate #675)
- `spec.upgrade.remediation.retries: 1 -> 0` for the attempt only (application-update SOP Step 2), restored to `1` in a second commit
  after section 4 passes.

Held by `coverage.py` as PLAN: "0.x release-line move (0.13 -> 0.14), at major 0 the minor IS the breaking axis". The chart is PLAN only
by lockstep ("a chart bump must move WITH it in the same window"); the bundled redis row is HELD by the G5 release-age cooldown
(age unknown) and folded into this group through the shared image repo. **Security-driven**: see `finding_refs` (detail on the DB
records only).

**Pipelines** (`ghcr.io/open-webui/pipelines:main@sha256:b48e9bc3...`) is listed as an image member by coverage but has no versioned
target: upstream publishes only the floating `main`, the pin is a digest, and its image rows are AR-029 accepted. It is not moved
and its pod does not roll (1.2).

**Not in this plan:** the other eight redis stores. Coverage folded them into this group through the shared `redis` repo (F-8792dba3).
`redis-fleet-8.12.1` was EXECUTED and retired on 2026-12-12 (5977fefab): it moved immich-redis, nextcloud-redis and sure-redis to
**8.12.1** (not 8.12.2). Still on 8.12.0-alpine (repo grep 2026-12-12): databases/redis, databases/superset, office/affine,
office/paperless-ngx, download/tube-archivist. All eight are owned by the draft `redis-fleet-8.12.2`, whose CONDITIONAL leg 9 would
also take the open-webui line if this plan is unscheduled when it runs. Planning them here would double-own them; see `conflicts_with`
and section 6.

### 1.2 Chart 19.0.0 is appVersion-only: measured

Chart tarballs 18.5.0 and 19.0.0 pulled from the chart repo on 2026-12-09; `diff -r` (excluding subcharts) shows only `CHANGELOG.md`,
`Chart.yaml` (`appVersion 0.13.5 -> 0.14.0`, `version`) and the README badge. The 19.0.0 CHANGELOG entry, verbatim:

> ### Changed
> - Updated chart appVersion to v0.14.0.
>
> ### ⚠ BREAKING CHANGES
> - Open WebUI v0.14.0 is a major (0.x) release and may include breaking migrations. Review the upstream release notes before upgrading

The pipelines subchart is 0.12.2 in both. `helm template` of both versions with this release's exact `spec.values` differs ONLY in the
`helm.sh/chart` and `app.kubernetes.io/version` labels (7 hunks: Services/ServiceAccount metadata, the redis Deployment metadata + pod
template, the StatefulSet metadata + pod template). So the chart bump alone would roll `statefulset/open-webui` and
`deployment/open-webui-redis`, and nothing else. Landing it in the same commit as the image means one roll instead of two. The ordering
hazard is the reverse: never let a chart move drop the `image.tag` pin (the chart default would then follow appVersion).

### 1.3 Why held: 9 forward-only DB migrations, three of them rewriting data

Live head read read-only from `webui.db` on 2026-12-09: **`5e7a2c9d4b13`** (move_chat_history_to_chat_message, the 0.13.x head).
Migration directory listings via the GitHub contents API (NOT the compare API, which truncates at 300 files): **76 files at v0.13.5,
85 at v0.14.0**; the 9 additions form one linear chain from our head (`revision`/`down_revision` read from each file at tag v0.14.0):

| # | revision | name | what it does on our SQLite (rows measured 2026-12-09) |
|---|---|---|---|
| 1 | `c4e1a7f9b2d3` | add_memory_folder_id | `memory` += `folder_id` TEXT NULL + index (0 memory rows) |
| 2 | `68fed817af47` | automation_triggers_and_actions | `automation` += `state`, `automation_run` += `output`; **rewrites `automation.data`** row by row (0 automation rows) |
| 3 | `7a0951ce0fe5` | add_automation_expires_at | `automation` += `expires_at` |
| 4 | `59d393357c0c` | rename_notification_events | **rewrites** `notification.event_type` and `user.settings.notifications.targets[].events` (0 notification rows, 3 users) |
| 5 | `96798982c779` | add_team_tables | CREATE TABLE `team`, `team_member` (+ indexes) |
| 6 | `b7e4c2a9d1f3` | rename_chat_tasks_to_todos | **renames column `chat.tasks` -> `chat.todos`** (present today; 137 chats) and rewrites `builtinTools` keys in `model.meta` and two `config` rows (0 of 127 models carry `builtinTools` today) |
| 7 | `d8f2a6c41e7b` | add_tasks | CREATE TABLE `task`, `task_history`; `folder` += `task_counter` NOT NULL DEFAULT 0; `chat` += `task_id` + index |
| 8 | `8c91f49f5dfb` | add_calendar_event_alert_at | `calendar_event` += `alert_at` + index (0 rows) |
| 9 | `3b7e1c9a5f20` | hash_api_keys | **one-way**: replaces every `sk-%` key with its sha256 (0 api_key rows today). **New head.** |

The image's SQLite is 3.46.1 (native `RENAME COLUMN`). The downgrade() functions exist, but the OLD image does not contain these revision
files, so a plain revert makes v0.13.5 fail at start with alembic "Can't locate revision 3b7e1c9a5f20" (same failure class as the
0.12.3 / 0.13.0 plans), and revision 9 cannot be undone at all once a key exists. Hence `rollback_class: backup-restore` and section 5 is a
procedure.

Upstream's own warning (v0.14.0 release notes, published 2026-12-07T23:23Z, "Changed", verbatim):

> Database Migrations: This release includes database schema changes; we strongly recommend backing up your database and all associated
> data before upgrading in production environments. If you are running a multi-worker, multi-server, or load-balanced deployment, all
> instances must be updated simultaneously, rolling updates are not supported and will cause application failures due to schema
> incompatibility.

We run one replica in a StatefulSet (RollingUpdate, partition 0, `replicaCount: 1`): the old pod is deleted before `-0` is recreated,
so there is no mixed-version window and no RWO Multi-Attach (StatefulSets are immune, `docs/sops/longhorn-rwo-multi-attach.md`).

### 1.4 v0.14.0 behaviour changes checked against our wiring

Source: release notes v0.14.0 and the `v0.13.5...v0.14.0` Dockerfile/requirements patches.

- **Workspace functions must use `async def`** (upstream converts compatible ones on load). Our only function, `n8n_pipe` (type `pipe`,
  active), already has `async def pipe(` and `async def emit_status(`; its plain `def` lines are a module-level helper and `__init__`.
  `tool` has 0 rows. 4.4 greps the load error anyway.
- **Env renames** (`RAG_*` -> unprefixed, `TASK_MODEL` -> `SYSTEM_MODEL`): we set none of them. `RAG_EMBEDDING_MODEL` /
  `RAG_RERANKING_MODEL` on the pod come from the image's own Dockerfile `ENV` (kept under the old names on purpose upstream). Old names
  keep working.
- **API path moves** (`/api/v1/tasks` -> `/api/v1/system_model`, `/api/tasks` -> `/api/v1/runs`), **webhook event renames**, **built-in tool
  renames**: no in-repo consumer calls open-webui's API (repo search 2026-12-09 for the service name, LB IP and the old paths: only the
  HelmRelease itself); `channel_webhook` 0 rows, `notification` 0 rows. External clients the operator runs by hand would need the new paths.
- **Default tool-output cap 100,000 chars** (`TOOL_OUTPUT_MAX_CHARS`, `0` = unlimited): behaviour change for long web/tool results. Not
  set by this plan.
- **Legacy .doc/.ppt** are no longer read by the built-in extractor; the image also drops `pandoc`. Operator-visible only.
- **API keys shown once** (hashing migration, revision 9): no keys exist today, so nothing to re-issue.
- **New opt-in features**: Teams, automations, Programmatic Tool Calling, Tool Sandbox: admin-enabled, default off. Hence
  `capability_change: true`.
- **Redis**: 0.14.0 leans more on Redis (reply recovery snapshots, chat-list status, model-list cache). Our redis has no ACL and no
  persistence; 4.5 asserts the app is actually writing keys.
- **Logging defaults quieter**: we already run `GLOBAL_LOG_LEVEL=INFO` (F-d03bf70c). The 4.4 positive control (alembic "Running upgrade"
  lines) is printed by alembic at INFO, which still shows.

### 1.5 Redis 8.12.2 and the three Renovate PRs

Redis 8.12.2 (published 2026-12-08T07:23Z, Docker Hub `8.12.2-alpine` updated 2026-12-08T21:07Z): update urgency `SECURITY`; the listed
fixes are in the Lua debugger, Sentinel config writing, ACL user revocation and Vector Sets. No format, config or behaviour change is
listed. Our instance uses none of those paths (no ACL users, no Sentinel), and holds nothing on disk (premise `redis-non-persistent`),
so the bump is pure hygiene and its rollback is a plain revert.

**Do not merge #695, #708 (autoclosed 2026-12-14) or its successor chart PR, if open, or #675.** #695 alone or the chart PR alone each rolls the StatefulSet without the section 3.2 copy (#695 runs the
nine migrations unguarded). #675 edits all nine redis files in one commit with no drain gates (the reason `redis-fleet-8.12.2` exists).
After this commit lands, Renovate closes #695 and #708 (autoclosed 2026-12-14) or its successor chart PR, if open, and rebases #675
down to the remaining files (2.6 records which).

### 1.6 Security driver (no detail here)

`finding_refs` F-4030f552 (app image) and F-e3f8b7d8 (redis image) are the drivers. A local Trivy scan of both app tags on 2026-12-09
showed the bump removes part of the fixable set but not all of it; the residual is upstream's (third-party image: we bump, we never
rebuild) and will be assessed by the next sweep's security check against v0.14.0, on its own DB row. v0.14.1 did not exist at planning time (registry 404). Expect F-4030f552 to resolve on the
next sweep and any v0.14.0 residual to re-form under its own row. F-e3f8b7d8 stays open after this plan: databases/redis, superset,
affine, paperless-ngx and tube-archivist are still on 8.12.0-alpine (repo grep 2026-12-12) until `redis-fleet-8.12.2` lands.

### 1.7 Live facts (2026-12-09)

- `sts/open-webui` 1/1 on v0.13.5, imageID `sha256:e0dc5a8b...a22`, up 5d13h, 0 restarts. **No readiness/liveness/startup probe** on
  the app container: "Ready" is meaningless as a gate; section 4 never relies on it. `deploy/open-webui-redis` 1/1 (RollingUpdate, no
  volume), `deploy/open-webui-pipelines` 1/1 (Recreate, RWO PVC).
- Helm release `open-webui` revision 65 `deployed`, chart 18.5.0, `maxHistory: 1`.
- Data: alembic `5e7a2c9d4b13`; user 3, auth 3, chat 137, chat_message 711, model 127, model_history 127, group 2, file 7, function 1,
  config 479, knowledge/tool/api_key/automation/notification/memory/channel 0; `quick_check ok`. `/app/backend/data` 4.3 GiB of 20 GiB
  (16 GiB free); `webui.db` 85 MB plus WAL. Older copies `webui.db.pre-0.12.3`, `webui.db.pre-0.13.0`,
  `webui.db.bak-mlx-migration-20260904214756` sit beside it (85 MB each).
- Newest Longhorn backup 2026-12-08T23:26Z (12.3 h at check time, FRESH); volume `healthy`, 2 replicas.
- Database is SQLite (no `DATABASE_URL` in env or secret keys).

## 2. Pre-checks

**Unattended / operator-away rule (stop-safe).** `capability_change: true` makes this HUMAN-GATED; it needs an operator GO. If the
operator is absent once running, any FAIL in 3.4 or section 4 (except the host-side Ollama drift note in 4.6, a 4.4c NOT-RUN, and a
4.4c-only FAIL, see 4.4) runs section 5 immediately and stops with the result recorded. A failed pre-check before 3.3 simply STOPs with nothing changed.

Run from the repo root in zsh. Any FAIL means do not proceed.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen

# 2.1 premises (read-only)
.venv/bin/python3 runbooks/plan-premises.py open-webui-0.14.0 --require-premises
#   PASS: all premises PASS, no REFUSED line.

# 2.2 backup freshness (Longhorn daily-backup-all-volumes lands ~23:00 UTC)
.venv/bin/python3 runbooks/longhorn-backup-age.py --max-hours 26 open-webui-20g; echo "exit=$?"
#   PASS: "open-webui-20g <N>h FRESH ..." and exit=0. FAIL prints STALE/MISSING and exits non-zero.

# 2.3 alembic baseline + row-count snapshot (read-only sqlite URI)
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "
import sqlite3; c=sqlite3.connect('file:/app/backend/data/webui.db?mode=ro',uri=True)
print('ALEMBIC', c.execute('select version_num from alembic_version').fetchone()[0])
for t in ('user','auth','chat','chat_message','model','model_history','tool','function','group','file','knowledge','memory','api_key','automation'):
    print('COUNT', t, c.execute(f'select count(*) from \"{t}\"').fetchone()[0])
print('USERS_NO_AUTH', c.execute('select count(*) from user u left join auth a on a.id=u.id where a.id is null').fetchone()[0])
print('CHAT_COLS', sorted(r[1] for r in c.execute('pragma table_info(chat)') if r[1] in ('tasks','todos','task_id')))
print('HAS_NEW', c.execute(\"select count(*) from sqlite_master where name in ('team','team_member','task','task_history')\").fetchone()[0])
" | tee /tmp/owui-pre-counts.txt
#   PASS: ALEMBIC 5e7a2c9d4b13, USERS_NO_AUTH 0, CHAT_COLS ['tasks'], HAS_NEW 0.
#   ALEMBIC 3b7e1c9a5f20 = already migrated (stop, retire the plan); any other head or HAS_NEW > 0: STOP, 1.3 and 5 no longer describe this DB.
#   COUNT api_key > 0: NOT a stop, but tell the operator before 3.3 that revision 9 hashes those keys one-way (they keep working on 0.14.0;
#   a rollback past 3.2 restores them in plaintext from the copy).

# 2.4 baseline: app answers, imageID recorded, logs clean
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8080/api/version').read().decode())"
#   PASS: {"version":"0.13.5",...}
OLD_IMAGEID=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.containerStatuses[0].imageID}'); echo "OLD_IMAGEID=$OLD_IMAGEID"
#   expect ...@sha256:e0dc5a8bf5c71cadf339d1e7b9408b357da75fb2854f82cad57a1609fadf2a22 (2026-12-09)
kubectl logs -n ai open-webui-0 -c open-webui > /tmp/owui-pre.log; wc -l /tmp/owui-pre.log
BASELINE_ERR=$(grep -i -c -e "error running migrations" -e "can't locate revision" -e "traceback" -e "noperm" /tmp/owui-pre.log)
BASELINE_TS=$(awk 'tolower(p) ~ /could not fetch tool server spec/ && tolower($0) ~ /traceback/ {n++} {p=$0} END{print n+0}' /tmp/owui-pre.log)
echo "BASELINE_ERR=$BASELINE_ERR BASELINE_TS=$BASELINE_TS BASELINE_NET=$((BASELINE_ERR-BASELINE_TS))"
#   Measured 2026-12-14: BASELINE_ERR=2 BASELINE_TS=2 BASELINE_NET=0. BASELINE_TS counts only the Traceback lines that DIRECTLY follow a
#   "Could not fetch tool server spec" line (upstream tools.py logs that with log.exception -> the traceback is the next line; the
#   connection-error variant uses log.error and has no traceback, so a plain grep -c of the message would over-subtract, see 4.4a).
#   Recorded. Not a stop; 4.4 compares against it. WHOLE log of the old container, no --since, because 4.4 reads the
#   whole log of the new one and both must include a container START: every start prints two "Traceback" blocks from
#   open_webui.utils.tools get_tool_server_data ("Could not fetch tool server spec" for mcpo /time and /memory, 404). Measured
#   2026-12-12: whole log 2, but --since=24h 0 (the start was 9 days earlier), so a 24h baseline would make a healthy 0.14.0 start FAIL 4.4.

# 2.5 nothing in flight on the release / Flux
helm history open-webui -n ai --max 1          # PASS: STATUS deployed
flux get helmreleases -n ai open-webui         # PASS: READY True, no "in progress"
git fetch -q && git status -sb | head -1       # main not behind origin

# 2.6 target still the newest stable, PRs still open, artifacts exist (not premise-able: gh/curl)
#   The gh token is SHARED (5000/h core). It hit 0 remaining at 17:04 CET on 2026-12-12; `gh api .../releases/latest` then fails with
#   HTTP 403 "API rate limit exceeded" (and the unauthenticated api.github.com 60/h per IP was exhausted too). Check first:
gh api rate_limit --jq '.resources|"core \(.core.remaining) graphql \(.graphql.remaining)"'
#   core > 0: use the gh line below. core 0: SKIP it and use the two unauthenticated fallbacks (they do not touch api.github.com).
#   `gh pr view` uses GraphQL (separate budget, 4953 left while core was 0); if graphql is 0 too, record the PR lines as UNKNOWN (not a stop).
gh api repos/open-webui/open-webui/releases/latest --jq '.tag_name+" "+(.prerelease|tostring)'   # PASS: v0.14.0 false
#   Fallback A: newest entries of the public release feed (includes pre-releases; an rc title is recorded, not a stop)
curl -s https://github.com/open-webui/open-webui/releases.atom | python3 -c "import sys,re;print('ATOM_TITLES',re.findall(r'<entry>.*?<title>(.*?)</title>',sys.stdin.read(),re.S)[:3])"
#   PASS: first title 'v0.14.0' (2026-12-12: ['v0.14.0', 'v0.13.5', 'v0.13.4']). A stable v0.14.x/v0.15.x first = STOP (below).
#   An empty list (feed unreachable/changed) is NOT a pass: use fallback B alone and say so in the report.
#   Fallback B: the next patch tag must not exist on ghcr (anonymous ghcr pull token; no GitHub API budget)
TOKEN=$(curl -s 'https://ghcr.io/token?scope=repository:open-webui/open-webui:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -sI -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.oci.image.index.v1+json' https://ghcr.io/v2/open-webui/open-webui/manifests/v0.14.1 | grep -i '^HTTP'
#   PASS: HTTP/2 404 (measured 2026-12-12). HTTP/2 200 = v0.14.1 is published: STOP (below). The same request for v0.14.0 returns 200,
#   so the check is able to fail.
gh pr view 695 --json state,title -q '.state+" "+.title'      # PASS: OPEN ... v0.13.5 -> v0.14.0 (leave UNMERGED)
gh pr view 708 --json state,title -q '.state+" "+.title'      # PASS: OPEN, or CLOSED and not merged (Renovate autoclosed #708 2026-12-14T05:29Z during the helm.openwebui.com empty-index outage; it may reopen or come back under a new number, record which). MERGED = STOP (premise chart-current would already fail).
#   Re-measured 2026-12-14: "CLOSED feat(helm)!: Update open-webui ( 18.5.0 → 19.0.0 ) - autoclosed", mergedAt empty = PASS.
#   A successor: gh pr list --state open --search 'open-webui in:title' (2026-12-14 listed only #695); record its number, leave it UNMERGED.
gh pr view 675 --json state,title -q '.state+" "+.title'      # record; MERGED here means premise redis-image-current already failed
#   If a newer v0.14.x is latest: STOP, refresh THIS file in place (re-list migrations by the contents API; do not just bump the number).
TOKEN=$(curl -s 'https://ghcr.io/token?scope=repository:open-webui/open-webui:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -sI -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.oci.image.index.v1+json' https://ghcr.io/v2/open-webui/open-webui/manifests/v0.14.0 | grep -i -e '^HTTP' -e 'docker-content-digest'
#   PASS: HTTP/2 200 and docker-content-digest sha256:91698f9fdb11b70a07db780f95a1d4dd06ffdfa36a0830424bb0ff4312e12c10.
#   A DIFFERENT digest means the tag was re-pushed: record it as NEW_INDEX for 4.1 and note it in the report.
REDIS_INDEX=$(curl -s 'https://hub.docker.com/v2/repositories/library/redis/tags/8.12.2-alpine' | python3 -c "import sys,json;d=json.load(sys.stdin);print(d.get('digest') or '')"); echo "REDIS_INDEX=$REDIS_INDEX"
#   Fallback when the Docker Hub tags API is rate-limited (seen 2026-12-14: HTTP 429 {"detail": "Rate limit exceeded"}, which prints an
#   empty REDIS_INDEX above): read the same index digest from the registry itself (anonymous pull token + HEAD, no tags API):
[ -n "$REDIS_INDEX" ] || { DT=$(curl -s 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/redis:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])'); REDIS_INDEX=$(curl -sI -H "Authorization: Bearer $DT" -H 'Accept: application/vnd.oci.image.index.v1+json' -H 'Accept: application/vnd.docker.distribution.manifest.list.v2+json' https://registry-1.docker.io/v2/library/redis/manifests/8.12.2-alpine | python3 -c "import sys,re;m=re.search(r'(?im)^docker-content-digest:\s*(sha256:[0-9a-f]{64})',sys.stdin.read());print(m.group(1) if m else '')"); echo "REDIS_INDEX(registry)=$REDIS_INDEX"; }
#   Dry-tested 2026-12-14 (zsh, scratch copy): with REDIS_INDEX empty it prints REDIS_INDEX(registry)=sha256:7c001f908c1ff6b7cb87fabf75dce17abea4de0f4a4a1e26d94a43a7c2a4ddb2
#   (= the hub value); the same line for a nonexistent tag 8.12.99-nonexistent prints an empty REDIS_INDEX(registry)= (-> STOP below);
#   with REDIS_INDEX already set by the hub line it does nothing.
#   PASS: a non-empty sha256:<64 hex> after the fallback. Measured 2026-12-12: sha256:7c001f908c1ff6b7cb87fabf75dce17abea4de0f4a4a1e26d94a43a7c2a4ddb2
#   (the tag was RE-PUSHED 2026-12-11T03:05Z; the 2026-12-09 value 1393c3a0...4740 is dead). A different value again = another re-push:
#   record it, not a stop. 4.1 compares the pod's imageID against $REDIS_INDEX, never against a literal (this Docker Hub field is the
#   index digest the kubelet reports as imageID: verified 2026-12-12 on 8.12.0-alpine, both read sha256:5af80107...3483).
#   Empty after the fallback = Docker Hub API AND registry both unreachable: STOP (4.1 would have nothing to compare against).
#   Chart 19.0.0 artifact must be downloadable from the URL source-controller fetches. The HelmRepository is https://helm.openwebui.com/
#   and the index lists `urls: [open-webui-19.0.0.tgz]` (relative), so Flux pulls helm.openwebui.com/open-webui-19.0.0.tgz. The GitHub
#   release asset is NOT a fallback without a source change (out of scope here).
CHART_SHA=$(curl -sL -m 60 https://helm.openwebui.com/open-webui-19.0.0.tgz | shasum -a 256 | cut -d' ' -f1); echo "CHART_SHA=$CHART_SHA"
[ "$CHART_SHA" = 7fcd078bb6bd4259725f866b8c2adbea4c3b06b0ef23681313f111b5555027dc ] && echo "CHART_GATE PASS" || echo "CHART_GATE STOP"
#   PASS: CHART_GATE PASS (7fcd078b... = the index.yaml digest for 19.0.0 and the sha256 of the GitHub release asset, 204250 bytes).
#   STOP before 3.1 on anything else. Measured 2026-12-14 ~09:30 CET: helm.openwebui.com served HTTP 200 with content-length 0
#   (Last-Modified 2026-12-13T20:57Z) -> CHART_SHA=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 (the empty file),
#   CHART_GATE STOP. The same line fed the GitHub asset prints CHART_GATE PASS, and 18.5.0 from helm.openwebui.com hashes to its index
#   digest 20f797d3...5d53, so the check passes on a good artifact and fails on the broken one. Pushed while it STOPs, the HelmRelease
#   never upgrades and 3.4 times out into section 5 for nothing.
#   Re-measured 2026-12-14 (review round 2): HTTP 200, content-length 204250, Last-Modified 2026-12-13T20:57Z, sha256
#   7fcd078bb6bd4259725f866b8c2adbea4c3b06b0ef23681313f111b5555027dc = index digest -> CHART_GATE PASS; HelmRepository Ready=True.
#   The gate stays: it must pass again on the night.

# 2.7 Ollama baseline (4.6 compares)
curl -s -m 10 http://192.168.30.111:11434/api/tags | python3 -c "import sys,json;print(sorted(m['name'] for m in json.load(sys.stdin)['models']))"
#   Record as OLLAMA_BASE. Unreachable/other list is NOT a stop; 4.6 then records "baseline differs".

# 2.8 conflicts: none of these may be mid-run or stamped into this window
.venv/bin/python3 runbooks/maintenance-plan.py --open | grep -e redis-fleet-8.12 -e envoy-gateway-1.10 -e flux-oci-chart-sources -e helm-drift-detection -e kube-prometheus-stack-94 -e phonon-tts-0.8.2 -e flux-fleet-0.65
#   PASS: none shows the same window as this plan.

# 2.9 control plane not stalling (context 2026-12-12: etcd lease stalls, alert EtcdLeaseRenewalErrorsHigh, rule group etcd-stalls,
#     expr sum(increase(apiserver_request_total{code=~"5..",resource="leases"}[6h])) > 500). This plan applies a HelmRelease upgrade with
#     upgrade retries 0 and nine forward-only migrations: a partial apply during API-server lease stalls is the hardest case to diagnose.
P=$((20000+RANDOM%10000)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s localhost:$P/api/v1/rules > /tmp/owui-rules.json; curl -s localhost:$P/api/v1/alerts > /tmp/owui-alerts.json; kill $PF 2>/dev/null
python3 - /tmp/owui-rules.json /tmp/owui-alerts.json <<'PY'
import sys,json
rules=[r for g in json.load(open(sys.argv[1]))['data']['groups'] for r in g['rules'] if r.get('name')=='EtcdLeaseRenewalErrorsHigh']
al=json.load(open(sys.argv[2]))['data']['alerts']
names={a['labels'].get('alertname') for a in al if a['state']=='firing'}
fire=[a for a in al if a['labels'].get('alertname')=='EtcdLeaseRenewalErrorsHigh' and a['state'] in ('firing','pending')]
print('WATCHDOG', int('Watchdog' in names)); print('ETCD_RULE', len(rules)); print('ETCD_LEASE_ALERT', len(fire))
print('ETCD_GATE', 'PASS' if ('Watchdog' in names and len(rules)==1 and not fire) else 'STOP')
PY
rm -f /tmp/owui-rules.json /tmp/owui-alerts.json
#   PASS: ETCD_GATE PASS (WATCHDOG 1, ETCD_RULE 1, ETCD_LEASE_ALERT 0). Anything else: STOP before 3.1, nothing changed.
#   Can fail, measured: run live 2026-12-12 ~17:20 CET it printed WATCHDOG 1 / ETCD_RULE 1 / ETCD_LEASE_ALERT 1 / ETCD_GATE STOP (the alert
#   was firing). Fed empty rule+alert lists (dead port-forward / Prometheus down) it prints WATCHDOG 0 / ETCD_RULE 0 / ETCD_GATE STOP, so
#   a dead instrument never reads as "not firing"; a renamed or unloaded rule (ETCD_RULE 0) STOPs for the same reason. Fed Watchdog firing +
#   the rule present + no etcd alert it prints PASS.
```

## 3. Steps

### 3.1 Update marker (application-update SOP Step 1)

```bash
runbooks/update-marker.sh add open-webui ai 2 "open-webui 0.13.5->0.14.0 + chart 19.0.0 + redis 8.12.2"
```

The Alertmanager silence from the SOP is optional: no app-specific PrometheusRule exists; expected restarts are the StatefulSet pod and
the redis pod once each.

### 3.2 Pre-change DB copy (the rollback artifact, taken immediately before the commit)

The sqlite online-backup API is WAL-safe while the app runs (the same method executed for 0.13.0 on 2026-11-09; its file
`webui.db.pre-0.13.0` is still on the volume):

```bash
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "
import sqlite3, os
p='/app/backend/data/webui.db.pre-0.14.0'
s=sqlite3.connect('/app/backend/data/webui.db'); d=sqlite3.connect(p)
s.backup(d); d.close()
c=sqlite3.connect('file:'+p+'?mode=ro',uri=True)
print('COPY_BYTES', os.path.getsize(p))
print('COPY_ALEMBIC', c.execute('select version_num from alembic_version').fetchone()[0])
print('COPY_CHATS', c.execute('select count(*) from chat').fetchone()[0])
print('COPY_CHAT_MESSAGES', c.execute('select count(*) from chat_message').fetchone()[0])
print('COPY_INTEGRITY', c.execute('pragma integrity_check').fetchone()[0])"
PRE_SHA=$(kubectl exec -n ai open-webui-0 -c open-webui -- sha256sum /app/backend/data/webui.db.pre-0.14.0 | cut -d' ' -f1); echo "PRE_SHA=$PRE_SHA"
```

- **PASS** requires all of: `COPY_BYTES` > 0; `COPY_ALEMBIC 5e7a2c9d4b13`; `COPY_CHATS` and `COPY_CHAT_MESSAGES` equal to the `COUNT chat`
  / `COUNT chat_message` lines of `/tmp/owui-pre-counts.txt` (or larger, if a user wrote in between: then re-take 2.3 and compare to that);
  `COPY_INTEGRITY ok`; a non-empty 64-hex `PRE_SHA`.
- Anything else: **STOP before the 3.3 edit** (nothing changed yet). Without this file there is no rollback.

### 3.3 The edit (image + chart + redis + retries 0)

Dry-tested 2026-12-09 on a scratch copy of the live file on macOS (BSD sed). `diff hr-orig.yaml hr-scratch.yaml` printed exactly these
four hunks:

```
11c11   <       version: 18.5.0        >       version: 19.0.0
25c25   <       retries: 1             >       retries: 0        (upgrade: block only; install retries: 3 untouched)
106c106 <           tag: 8.12.0-alpine >           tag: 8.12.2-alpine
120c120 <       tag: v0.13.5           >       tag: v0.14.0
```

`yq` on the scratch copy then printed `19.0.0 / v0.14.0 / 0 / 3 / 8.12.2-alpine / main@sha256:b48e9bc3...` (chart, image, upgrade retries,
install retries, redis tag, pipelines tag): the pipelines pin is untouched.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/ai/open-webui/app/helmrelease.yaml
sed -i '' \
  -e 's/^      version: 18\.5\.0$/      version: 19.0.0/' \
  -e 's/^      tag: v0\.13\.5$/      tag: v0.14.0/' \
  -e 's/^          tag: 8\.12\.0-alpine$/          tag: 8.12.2-alpine/' \
  -e '/^  upgrade:$/,/^  uninstall:$/s/^      retries: 1$/      retries: 0/' \
  "$F"
git diff --stat -- "$F"         # PASS: 1 file changed, 4 insertions(+), 4 deletions(-)
yq '.spec.chart.spec.version, .spec.values.image.tag, .spec.upgrade.remediation.retries, .spec.install.remediation.retries, .spec.values.websocket.redis.image.tag, .spec.values.pipelines.image.tag' "$F"
#   PASS, in order: 19.0.0 / v0.14.0 / 0 / 3 / 8.12.2-alpine / main@sha256:b48e9bc3...

MSG=$(mktemp /tmp/owui-msg.XXXXXX)
cat > "$MSG" <<'EOF'
feat(open-webui): app v0.13.5 -> v0.14.0, chart 18.5.0 -> 19.0.0, redis 8.12.2-alpine

Plan open-webui-0.14.0. 9 forward-only alembic migrations
(head 5e7a2c9d4b13 -> 3b7e1c9a5f20). Chart bump is label-only (render diff
verified); rolls the sts + bundled redis once. Pre-change copy
webui.db.pre-0.14.0 taken in-pod. upgrade.remediation.retries 0 for the
attempt (restored after verification). Supersedes Renovate #695 and #708
and the open-webui line of #675. security_ref: F-4030f552.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD
EOF
git commit --only "$F" -F "$MSG"
git log -1 --format=%s          # MUST be the subject above (shared-worktree message-swap guard); amend before push if not
git show --stat HEAD            # exactly that one file
git push; rm -f "$MSG"
```

Flux applies via the push webhook. No manual reconcile unless nothing happened after 10 minutes; then
`flux reconcile helmrelease -n ai open-webui --with-source`.

### 3.4 Watch the roll

```bash
for i in $(seq 1 40); do
  IMG=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.spec.containers[0].image}' 2>/dev/null)
  PH=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.phase}' 2>/dev/null)
  echo "$IMG $PH"; [ "$IMG" = "ghcr.io/open-webui/open-webui:v0.14.0" ] && [ "$PH" = "Running" ] && break
  sleep 15
done
kubectl logs -n ai open-webui-0 -c open-webui --since=10m | grep -i -e "running upgrade" -e "error" | head -30
#   Expect 9 alembic lines "Running upgrade 5e7a2c9d4b13 -> c4e1a7f9b2d3" ... "-> 3b7e1c9a5f20".
```

If the pod is not on v0.14.0 and Running after 10 min, or the log shows `Error running migrations`, go to section 5.

### 3.5 After section 4 passes: restore remediation retries (second commit)

```bash
sed -i '' -e '/^  upgrade:$/,/^  uninstall:$/s/^      retries: 0$/      retries: 1/' "$F"
git diff -- "$F" | grep -e '^-  ' -e '^+  '   # PASS: exactly "-      retries: 0" / "+      retries: 1" (dry-tested 2026-12-09: diff 25c25)
MSG=$(mktemp /tmp/owui-msg.XXXXXX); printf 'chore(open-webui): restore upgrade remediation retries after 0.14.0\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD\n' > "$MSG"
git commit --only "$F" -F "$MSG"; git log -1 --format=%s; git show --stat HEAD; git push; rm -f "$MSG"
runbooks/update-marker.sh clear open-webui
```

This changes only HelmRelease spec fields that do not render into the manifest: a Helm revision, no pod roll. Confirm afterwards that
`open-webui-0` startTime is unchanged.

Then: confirm Renovate closes #695 and #708 (autoclosed 2026-12-14) or its successor chart PR, if open, and rebases #675 on its next
run (close #695 and that successor chart PR by hand only if still open after 24 h;
NEVER close #675, it still carries the other redis consumers); retire this plan file in the commit that records execution; close the
version findings it owns (`runbooks/policy-cli.py finding close F-c4303aae --commit <sha>`, same for F-3cdb3585 and F-e8a41b1b); leave
F-4030f552 to the next sweep's security check and F-e3f8b7d8 open until `redis-fleet-8.12.2` also lands (five stores still on 8.12.0).

## 4. Verification

Run every gate after 3.4. Each gate can FAIL; the failure output is noted.

**4.0 Timing guard (run first; later gates are vacuous before this passes).**
```bash
S=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.startTime}')
AGE=$(python3 -c "import sys,datetime as d;print(int((d.datetime.now(d.timezone.utc)-d.datetime.fromisoformat(sys.argv[1].replace('Z','+00:00'))).total_seconds()))" "$S")
echo "POD_AGE_S $AGE"
[ "$AGE" -ge 600 ] || { echo "WAIT $((600-AGE))s"; sleep $((600-AGE)); }
```
PASS: the pod is at least 600 s old before 4.3/4.4 are read; an early read of the restart counter or logs would pass vacuously.

**4.1 Version actually served**
```bash
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8080/api/version').read().decode())"
kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.containerStatuses[0].imageID}'; echo
kubectl get sts -n ai open-webui -o jsonpath='{.spec.template.metadata.labels.helm\.sh/chart}'; echo
kubectl get pod -n ai -l app.kubernetes.io/component=open-webui-redis -o jsonpath='{.items[0].spec.containers[0].image} {.items[0].status.containerStatuses[0].imageID}'; echo
R_ID=$(kubectl get pod -n ai -l app.kubernetes.io/component=open-webui-redis -o jsonpath='{.items[0].status.containerStatuses[0].imageID}')
[ -n "$REDIS_INDEX" ] && [ "${R_ID##*@}" = "$REDIS_INDEX" ] && echo REDIS_DIGEST_MATCH || echo "REDIS_DIGEST_MISMATCH ${R_ID##*@} != ${REDIS_INDEX:-<unset>}"
```
- PASS: `"version":"0.14.0"`; an app imageID that differs from `OLD_IMAGEID` (2.4) and ends in the 2.6 index digest `91698f9f...2c10`
  (or the NEW_INDEX 2.6 recorded); chart label `open-webui-19.0.0`; redis `redis:8.12.2-alpine` AND `REDIS_DIGEST_MATCH` (the pod's
  imageID equals the `REDIS_INDEX` that 2.6 read from Docker Hub in this same run; no hard-coded digest, because the 8.12.2-alpine tag was
  re-pushed on 2026-12-11 and a literal from the planning day would fail a correct roll).
- FAIL: `"version":"0.13.5"` (stale pod / image edit lost); chart label still `open-webui-18.5.0` (chart edit not applied); redis still
  8.12.0 (redis edit lost, or #675 conflict resolved the wrong way); `REDIS_DIGEST_MISMATCH` (measured 2026-12-12 against today's live
  8.12.0 pod it prints `REDIS_DIGEST_MISMATCH sha256:5af80107...3483 != sha256:7c001f90...4ddb2`; `<unset>` means 2.6 was skipped or
  ran in another shell: re-run the 2.6 REDIS_INDEX line, do not pass the gate on it). If REDIS_INDEX changed between 2.6 and the pull
  (a re-push mid-window), re-read it once; a match then is a PASS, recorded.

**4.2 Schema migrated and data intact** (CONTENTS ASSERTION)

CONTENTS ASSERTION: every user/auth/model/chat/chat_message row survives the 9 migrations and the data-rewriting revisions applied:
measured by the read-only sqlite query below, compared to the 2.3 snapshot.

```bash
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "
import sqlite3; c=sqlite3.connect('file:/app/backend/data/webui.db?mode=ro',uri=True)
print('ALEMBIC', c.execute('select version_num from alembic_version').fetchone()[0])
for t in ('user','auth','chat','chat_message','model','model_history','tool','function','group','file','knowledge','memory','api_key','automation'):
    print('COUNT', t, c.execute(f'select count(*) from \"{t}\"').fetchone()[0])
print('USERS_NO_AUTH', c.execute('select count(*) from user u left join auth a on a.id=u.id where a.id is null').fetchone()[0])
print('CHAT_COLS', sorted(r[1] for r in c.execute('pragma table_info(chat)') if r[1] in ('tasks','todos','task_id')))
print('NEW_TABLES', sorted(r[0] for r in c.execute(\"select name from sqlite_master where type='table' and name in ('team','team_member','task','task_history')\")))
print('MEMORY_FOLDER', int('folder_id' in [r[1] for r in c.execute('pragma table_info(memory)')]))
print('API_KEY_PLAINTEXT', c.execute(\"select count(*) from api_key where key like 'sk-%'\").fetchone()[0])
print('INTEGRITY', c.execute('pragma integrity_check').fetchone()[0])" | tee /tmp/owui-post-counts.txt
diff <(grep -e '^COUNT' -e '^USERS_NO_AUTH' /tmp/owui-pre-counts.txt) <(grep -e '^COUNT' -e '^USERS_NO_AUTH' /tmp/owui-post-counts.txt)
```
- PASS needs all of: `ALEMBIC 3b7e1c9a5f20`; the `diff` empty or differing only by chat / chat_message / file GROWTH during the window
  (`user`, `auth`, `model`, `model_history`, `function`, `group` identical; nothing shrinks); `USERS_NO_AUTH 0`;
  `CHAT_COLS ['task_id', 'todos']` (no `tasks`); `NEW_TABLES ['task', 'task_history', 'team', 'team_member']`; `MEMORY_FOLDER 1`;
  `API_KEY_PLAINTEXT 0`; `INTEGRITY ok`.
- FAIL looks like: `ALEMBIC 5e7a2c9d4b13` (no migration ran); any intermediate head from the 1.3 table (chain stopped half-way);
  `CHAT_COLS ['task_id', 'tasks']` or `['tasks']` (revision 6 rename failed: chat todos would be lost); a short `NEW_TABLES` list;
  a shrunken COUNT (data loss: section 5 immediately). A chat-count-only check would stay green on a DB whose model registry or auth rows
  were emptied; hence model, model_history and user/auth are asserted. Every line of this block was dry-run read-only on 2026-12-09 and
  printed the pre-state (`ALEMBIC 5e7a2c9d4b13`, `CHAT_COLS ['tasks']`, `NEW_TABLES []`, `MEMORY_FOLDER 0`), so each PASS value above
  differs from today's reading and the gate can fail. Not gated, deliberately: revision 6's `model.meta.builtinTools` rewrite and
  revision 9's key hashing have nothing to act on here (0 models carry `builtinTools`, 0 api_key rows, measured 2026-12-09), so any
  assertion on them would read the same before and after.

**4.3 No crash loop.** The pod has no probes, so this is the only liveness evidence.

CONTROL: metric kube_pod_container_status_restarts_total - `{namespace="ai",pod="open-webui-0",container="open-webui"}` must read 0 at least 10 min after the new pod started. FAIL: >=1, which is how an import-time migration crash shows on a probe-less pod.

CONTROL: metric kube_statefulset_status_replicas_ready - `{namespace="ai",statefulset="open-webui"}` == 1. Shape check only, kept to catch a pod that never started.

CONTROL: metric kube_deployment_status_replicas_available - `{namespace="ai",deployment="open-webui-redis"}` == 1 (the redis pod rolls in this plan; proves it came back) and `{namespace="ai",deployment="open-webui-pipelines"}` == 1 (it must not have been disturbed).

```bash
P=$((20000+RANDOM%10000)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 4
for q in 'kube_pod_container_status_restarts_total{namespace="ai",pod="open-webui-0",container="open-webui"}' \
         'kube_statefulset_status_replicas_ready{namespace="ai",statefulset="open-webui"}' \
         'kube_deployment_status_replicas_available{namespace="ai",deployment="open-webui-redis"}' \
         'kube_deployment_status_replicas_available{namespace="ai",deployment="open-webui-pipelines"}'; do
  curl -s -G localhost:$P/api/v1/query --data-urlencode "query=$q" | python3 -c "import sys,json;s=sys.stdin.read();r=json.loads(s)['data']['result'] if s.strip() else [];print('N',len(r),[x['value'][1] for x in r])"
done
kill $PF 2>/dev/null
kubectl get pod -n ai -l app.kubernetes.io/component=pipelines -o jsonpath='{.items[0].metadata.creationTimestamp}'; echo
```
- PASS: `N 1 ['0']`, then `N 1 ['1']`, `N 1 ['1']`, `N 1 ['1']`; the pipelines pod creationTimestamp is OLDER than the 3.3 push
  (1.2: its template does not change; a newer one means the render claim was wrong and must be reported).
- `N 0 []` is a FAIL (the instrument read nothing), never a pass: the parser prints the series count separately from the value.
  Random port (as 2.9), so a leftover port-forward cannot shadow it; an empty curl body (dead port-forward) prints `N 0 []` instead of a
  traceback. Dry-run 2026-12-14 on v0.13.5: `N 1 ['0']`, `N 1 ['1']` x3; a nonexistent deployment and a killed port-forward both print `N 0 []`.

**4.4 Logs clean, with a positive control**
Reads the WHOLE log of the current (new) container, no `--since`: 4.0 plus 4.1-4.3 can push this read more than 30 min past the pod
start, and a time-boxed window would then miss the alembic lines and read 0 on a healthy upgrade (false route to section 5). The whole
log of a fresh container is small (the old one held 434 lines after 9 days). 4.3 already guarantees 0 restarts, so "current container"
is the one that ran the migrations.

```bash
kubectl logs -n ai open-webui-0 -c open-webui > /tmp/owui-post.log; wc -l /tmp/owui-post.log
ERR=$(grep -i -c -e "error running migrations" -e "can't locate revision" -e "traceback" -e "noperm" /tmp/owui-post.log)   # a: ERR
TS=$(awk 'tolower(p) ~ /could not fetch tool server spec/ && tolower($0) ~ /traceback/ {n++} {p=$0} END{print n+0}' /tmp/owui-post.log)   # a: TS
echo "ERR=$ERR TS=$TS NET=$((ERR-TS))"; [ $((ERR-TS)) -le $((BASELINE_ERR-BASELINE_TS)) ] && echo "4.4a PASS" || echo "4.4a FAIL"
grep -i -c "running upgrade" /tmp/owui-post.log                                                                  # b: UPG
grep -i -c -e "error loading module" -e "must be defined with async def" /tmp/owui-post.log                     # c: PLUGIN_ERR
grep -i -c "loaded module: function_n8n_pipe_" /tmp/owui-post.log                                                # d: PLUGIN_LOADED (control for c)
```
- **a** PASS: `4.4a PASS`, i.e. ERR - TS <= BASELINE_ERR - BASELINE_TS from 2.4 (2 - 2 = 0 on 2026-12-14). FAIL: `4.4a FAIL`.
  `<unset>` baselines (2.4 ran in another shell) make the arithmetic read 0: re-run the 2.4 log lines, do not pass the gate on it.
  Why TS is subtracted: the two enabled mcpo tool servers still return 404 for their openapi.json (re-checked 2026-12-14 from the
  pod), and in v0.14.0 `utils/tools.py` `get_tool_servers()` treats a cached EMPTY list in the redis key `open-webui:tool_servers` as a
  miss while an enabled openapi connection exists (`if tool_servers or not any(...)`), so it calls `set_tool_servers()`, which
  re-fetches and logs 2 more tool-server Tracebacks. The startup prefetch (`main.py` `prefetch_tool_servers`) caches `[]` because both
  servers fail, so every `GET /api/v1/tools/` (`routers/tools.py`, loaded by the UI) re-fetches, as does a redis roll that drops the key.
  One browser page load would push the raw count to 4 > 2 and route a healthy upgrade to the section 5 DB restore. Dry-tested
  2026-12-14 on scratch copies of the live log: live log `ERR=2 TS=2 NET=0` PASS; plus two extra tool-server pairs `ERR=4 TS=4` PASS;
  plus an `Error running migrations` + Traceback `ERR=4 TS=2 NET=2` FAIL; plus a connection-error "Could not fetch tool server spec"
  line (no traceback) and an unrelated Traceback two lines later `ERR=3 TS=2 NET=1` FAIL (a plain `grep -c 'could not fetch tool
  server spec'` would read 3 there and pass the gate: that is why TS is the adjacent-line pairing, not a message count).
- **b** PASS: >= 9 (one alembic `INFO  [alembic.runtime.migration] Running upgrade <from> -> <to>, <name>` line per revision; alembic logs
  through its own logger at INFO, and the live v0.13.5 log shows that logger at INFO: `INFO  [alembic.runtime.migration] Context impl
  SQLiteImpl.`). FAIL: < 9. Can fail, measured: today's whole live log (v0.13.5, started at head, no migration) reads **0**; a synthetic
  file of nine alembic lines reads 9.
- **c** PASS: 0. FAIL: >= 1. These are the two strings upstream v0.14.0 emits when a function does not load
  (`backend/open_webui/utils/plugin.py`: `load_function_module_by_id` logs `log.error(f'Error loading module: {function_id}: {e}')` at
  line 381, and `require_async_methods` raises `HTTPException(400, 'Methods must be defined with async def: ...')` at line 255, which
  is that `{e}`). Can fail, measured: today's live log reads 0; the same log plus one synthetic line
  `... ERROR ... Error loading module: n8n_pipe: 400: Methods must be defined with async def: pipe` (ANSI colour codes included, as
  loguru prints them) reads 1.
  The previous form of this count (`-e "async def" -e "n8n_pipe"`) was WRONG and is withdrawn: it matches the SUCCESS line
  `Loaded module: function_n8n_pipe_<hex>` (plugin.py:363, `log.info('Loaded module: %s', module.__name__)` with
  `module_name = f'function_{function_id}_{uuid.uuid4().hex}'`) and the model-profile request `GET .../profile/image?id=n8n_pipe`; on
  today's healthy v0.13.5 log it read 2, so a healthy upgrade would have FAILed into a section 5 DB restore.
- **d** is the control that makes c non-vacuous. Functions are loaded LAZILY, not at startup: on 2026-12-03 the one load came 110 s
  after start, triggered by the first `get_all_models()` (a user opening the UI). So:
  - d >= 1 and c 0: PASS (the function was loaded and loaded cleanly). Note plugin.py:363 prints `Loaded module` BEFORE the class
    lookup and `require_async_methods` (line 378), so a failing load prints BOTH d and c: d alone proves a load was attempted, c decides.
  - d 0 and c 0: **NOT-RUN, not a pass and not a rollback trigger.** Nobody has opened the UI yet, so the async-def path has not executed.
    Attended: do operator check step 1 below (log in; that lists models and loads `n8n_pipe`), then re-run the `kubectl logs` line and
    c/d. Unattended/nightly: record `4.4c NOT-RUN (no function load yet)` for the morning report; the operator's first login settles it.
  - c >= 1 (any d): FAIL. The workspace function no longer loads on 0.14.0. This is a function-content problem, not a schema one: the
    operator decides between fixing the function in the admin UI (it is DB-stored, no GitOps path) and section 5; do NOT run section 5
    automatically for a c-only failure while a, b and 4.2 PASS.

Case-insensitive because upstream mixes `Error`/`ERROR`; `-e` alternatives instead of `-E 'a|b'` (BSD-safe and premise-safe). The file
is in `/tmp` and holds no secrets beyond what `kubectl logs` shows; delete it after the window (`rm -f /tmp/owui-post.log`).

**4.5 Redis: real round-trip and the app is writing to it**
```bash
kubectl get pod -n ai -l app.kubernetes.io/component=open-webui-redis -o jsonpath='{.items[0].metadata.creationTimestamp}'; echo   # newer than the 3.3 push
kubectl exec -n ai deploy/open-webui-redis -- redis-cli set owui-plan-probe ok EX 60
kubectl exec -n ai deploy/open-webui-redis -- redis-cli get owui-plan-probe
kubectl exec -n ai deploy/open-webui-redis -- redis-cli --scan --pattern 'open-webui:*' | wc -l
kubectl exec -n ai deploy/open-webui-redis -- redis-cli info server | grep -i redis_version
```
- PASS: pod creationTimestamp after the push; `OK`; `ok`; >= 1 `open-webui:*` key 5 min after app start (6 on the live instance
  2026-12-09, so the scan can see them); `redis_version:8.12.2`.
- FAIL: 0 `open-webui:*` keys 5 min after app start (the app is not talking to redis; a bare `PONG` would not reveal it); `redis_version`
  other than 8.12.2.

**4.6 Real path through the public edge, and Ollama reachability**
```bash
H=$(kubectl get httproute -n ai open-webui -o jsonpath='{.spec.hostnames[0]}')
curl -s -o /dev/null -w '%{http_code}\n' "https://$H/health"
curl -s "https://$H/api/version"
curl -s "https://$H/api/config" | python3 -c "
import sys,json; d=json.load(sys.stdin)
print('VERSION', d.get('version')); print('AUTH', d['features']['auth']); print('OAUTH', sorted(d.get('oauth',{}).get('providers',{}).keys()))"
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "
import urllib.request,json,os
u=os.environ['OLLAMA_BASE_URLS'].split(';')[0].rstrip('/')
print('OLLAMA_MODELS', sorted(m['name'] for m in json.load(urllib.request.urlopen(u+'/api/tags',timeout=10))['models']))"
```
- PASS: `200`; `"version":"0.14.0"` from the public route; `VERSION 0.14.0 / AUTH True / OAUTH []`; `OLLAMA_MODELS` equals the 2.7 baseline.
- FAIL: a 5xx from envoy (backend down); `"version":"0.13.5"` (stale pod behind the route); non-JSON `/api/config` (app broken);
  `AUTH False` (auth disabled: open instance on the public edge, roll back); a non-empty OAUTH list; a connection error to Ollama.
  Host-side Ollama drift when 2.7 already differed is recorded, not a failure.

Operator/Chrome check (attended windows; nightly records it as pending for the morning report):
1. Log in with the existing session cookie; it must still be valid (WEBUI_SECRET_KEY comes from the SOPS secret, unchanged).
2. Open an existing chat; its history must render.
3. Send one short prompt to an Ollama model; it must stream a reply. Reload mid-reply once: the reply must recover (0.14.0 Redis recovery).
4. Select the `n8n_pipe` model and send one prompt; it must answer (the only workspace function, async-def requirement).
5. Read Aloud on one reply (TTS via phonon-tts); audio must play.

## 5. Rollback

**Decision rule:**
- If 4.2 shows ALEMBIC `5e7a2c9d4b13` (no migration ran), a plain revert of the 3.3 commit (plus the 3.5 commit if landed) is a complete
  rollback.
- In every other failure case the schema has moved forward and the DB restore below is **required** before v0.13.5 can start.
- A redis-only failure (4.5 FAIL, 4.1-4.4 PASS): revert only the redis line (`8.12.2-alpine -> 8.12.0-alpine`) in a new commit; no DB
  restore (redis holds nothing durable; premise `redis-non-persistent`).

Chats written between the 3.2 copy and the restore are lost; tell the users (typically minutes).

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/ai/open-webui/app/helmrelease.yaml

# 5.1 stop Flux from re-applying 0.14.0 and release the RWO volume
flux suspend helmrelease -n ai open-webui
kubectl scale sts -n ai open-webui --replicas=0
kubectl wait -n ai pod/open-webui-0 --for=delete --timeout=180s

# 5.2 restore through a throw-away pod mounting the PVC (open-webui-0 does NOT exist at replicas 0)
kubectl run -n ai owui-restore --restart=Never --image=ghcr.io/open-webui/open-webui:v0.13.5 \
  --overrides='{"apiVersion":"v1","spec":{"containers":[{"name":"owui-restore","image":"ghcr.io/open-webui/open-webui:v0.13.5","command":["sleep","3600"],"volumeMounts":[{"name":"d","mountPath":"/app/backend/data"}]}],"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"open-webui-20g"}}]}}'
kubectl wait -n ai pod/owui-restore --for=condition=Ready --timeout=300s
kubectl exec -n ai owui-restore -c owui-restore -- sha256sum /app/backend/data/webui.db.pre-0.14.0
#   PASS: equals PRE_SHA from 3.2. Different = the copy changed; STOP and use the Last resort below.
kubectl exec -n ai owui-restore -c owui-restore -- python3 -c "
import sqlite3, os, shutil, time
src='/app/backend/data/webui.db.pre-0.14.0'; dst='/app/backend/data/webui.db'
shutil.copy2(dst, dst+'.failed-0.14.0.'+time.strftime('%Y%m%d_%H%M%S'))   # keep the migrated DB for diagnosis
for ext in ('-wal','-shm'):
    p=dst+ext
    if os.path.exists(p): os.remove(p)                                   # app is down; a stale WAL must not replay onto the restored file
s=sqlite3.connect(src); d=sqlite3.connect(dst); s.backup(d); d.close()
c=sqlite3.connect('file:'+dst+'?mode=ro',uri=True)
print('RESTORED_ALEMBIC', c.execute('select version_num from alembic_version').fetchone()[0])
print('RESTORED_CHATS', c.execute('select count(*) from chat').fetchone()[0])
print('RESTORED_INTEGRITY', c.execute('pragma integrity_check').fetchone()[0])"
#   PASS: RESTORED_ALEMBIC 5e7a2c9d4b13, RESTORED_CHATS == COPY_CHATS from 3.2, RESTORED_INTEGRITY ok
kubectl delete pod -n ai owui-restore --wait=true

# 5.3 revert the manifest (image + chart + redis + retries) and resume
SHA=$(git log -1 --format=%H --grep='^feat(open-webui): app v0.13.5 -> v0.14.0, chart 18.5.0 -> 19.0.0, redis 8.12.2-alpine$' -- "$F")
SHA2=$(git log -1 --format=%H --grep='^chore(open-webui): restore upgrade remediation retries after 0.14.0$' -- "$F")   # empty if 3.5 never landed
git show --stat "$SHA"          # confirm it is the 3.3 commit and ONLY that file
MSG=$(mktemp /tmp/owui-revert.XXXXXX); printf 'revert: open-webui back to v0.13.5 / chart 18.5.0 / redis 8.12.0 (plan open-webui-0.14.0 rollback)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD\n' > "$MSG"
# if 3.5 landed, revert BOTH, newest first (a lone revert of the first commit conflicts on the retries hunk)
git revert --no-commit ${SHA2:+$SHA2} "$SHA" && git commit --only "$F" -F "$MSG"
git log -1 --format=%s; git show --stat HEAD; git push; rm -f "$MSG"
yq '.spec.chart.spec.version, .spec.values.image.tag, .spec.values.websocket.redis.image.tag, .spec.upgrade.remediation.retries' "$F"   # expect 18.5.0 / v0.13.5 / 8.12.0-alpine / 1
flux resume helmrelease -n ai open-webui        # the reconcile restores replicas 1 on v0.13.5 (redis reverts too)
```

If `retries` prints 0, fix it in the same commit before pushing (the prior-state value is 1).

**5.4 Confirm the cluster is back.**
- Re-run 4.1: expect `0.13.5`, chart label `open-webui-18.5.0`, `OLD_IMAGEID` from 2.4, redis `redis:8.12.0-alpine`.
- Re-run 4.2: expect ALEMBIC `5e7a2c9d4b13`, `CHAT_COLS ['tasks']`, `NEW_TABLES []`, and COUNT lines equal to the 2.3 snapshot.
- Re-run 4.3/4.4 (the "running upgrade" count is then expected to be 0, and 4.4a prints `4.4a PASS`), and
  `kubectl get sts,deploy,pod -n ai | grep open-webui` shows 1/1 on all three.

**Last resort** (the pre-0.14.0 copy is missing or fails integrity): restore volume `open-webui-20g` from the 2.2 Longhorn backup per
`docs/sops/backup.md` "Restore from Backup" (loses up to ~24 h of chats). `webui.db.pre-0.13.0` on the same volume is a 0.13.0-head copy
and is NOT a valid restore for v0.13.5 (different alembic head); do not use it.

**Helm wedged `pending-upgrade`:** application-update SOP. `helm rollback open-webui <prev> -n ai --wait=false` only if the previous
revision still exists (`maxHistory: 1` may have pruned it). A Helm rollback restores the manifest only, **never** the DB, so 5.1-5.2 still
apply.

**Cleanup after success (not a rollback):** keep `webui.db.pre-0.14.0` for 7 days, then
`kubectl exec -n ai open-webui-0 -c open-webui -- rm /app/backend/data/webui.db.pre-0.14.0`. The older `webui.db.pre-0.12.3*`,
`webui.db.pre-0.13.0*` and `webui.db.bak-mlx-migration-20260904214756` (85 MB each) are past their usefulness; the operator may remove them
in the same sitting.

## 6. Interference notes

- **Biggest gotcha: the migration chain is forward-only (and revision 9 is irreversible); take the 3.2 in-pod copy BEFORE the commit and
  keep `retries: 0` for the attempt.** With `retries: 1` Helm would auto-roll back the manifest to v0.13.5 against a migrated DB and
  crash-loop on "Can't locate revision".
- **Never merge #695, #708 (autoclosed 2026-12-14) or its successor chart PR, or #675** (1.5). Each one alone is either an unguarded migration or a nine-store redis roll.
- **redis-fleet boundary.** `redis-fleet-8.12.1` was executed and retired on 2026-12-12 (5977fefab): immich, sure and nextcloud redis
  now run **8.12.1**. The draft `redis-fleet-8.12.2` owns the remaining eight stores (databases/redis, superset, affine, paperless-ngx,
  tube-archivist on 8.12.0; immich, sure, nextcloud on 8.12.1) and lists this plan reciprocally. Its leg 9 edits THIS file's redis tag
  line ONLY when this plan carries no `window:` stamp when it runs (its 1.5): once this plan is slotted, leg 9 skips. If leg 9 lands first,
  premise `redis-image-current` fails with 8.12.2-alpine: drop the redis `-e` from 3.3 and record it (not a re-plan). Both plans are
  partial executions of Renovate #675; whichever lands first makes Renovate rebase it.
- **Reciprocity owed** (validate checks refs, not reciprocity): `flux-oci-chart-sources`, `helm-drift-detection` and
  `envoy-gateway-1.10.1` should list this plan in their own `conflicts_with` at their next amendment (envoy-gateway-1.10.1 reads this
  app's external HTTPRoute in its 2.4 and lists neither this plan nor its own read of it). `kube-prometheus-stack-94.7.1`,
  `flux-fleet-0.65.0`, `redis-fleet-8.12.2` and `phonon-tts-0.8.2` already do.
- **Chart source health (2026-12-14).** helm.openwebui.com served an empty index.yaml (HelmRepository Ready=False ~08:07-08:20Z) and
  served a 0-byte `open-webui-19.0.0.tgz` at ~09:30 CET. Re-measured 2026-12-14 (review round 2): HTTP 200, content-length 204250,
  Last-Modified 2026-12-13T20:57Z, sha256 7fcd078bb6bd4259725f866b8c2adbea4c3b06b0ef23681313f111b5555027dc = index digest ->
  CHART_GATE PASS; HelmRepository Ready=True. Renovate autoclosed #708 during the outage (2026-12-14T05:29Z); 2.6 accepts that state.
  Premise `chart-source-ready` and the 2.6 CHART_GATE both still have to pass on the night; if the tarball is broken again, the plan
  cannot run (re-slot, do not work around it).
- **Restarts**: the app pod and the redis pod once each; websocket/streaming sessions drop for about a minute; chats persist in sqlite.
  No in-cluster consumer is affected. The LB IP 192.168.55.28 is unchanged.
- **Window sizing**: 45 min fits a `sat-attended` slot and the `nightly` slot by duration. `capability_change: true` derives the class to
  HUMAN-GATED, so an operator GO is required either way; there is no SD-10 pre-approval route. Prefer an attended slot so the
  operator browser check (4.6) is done live.
- **Do not co-schedule** with anything in `conflicts_with`. Slots as of 2026-12-14: `helm-drift-detection` sat-attended:2026-12-19
  (asserts identical Helm revisions across releases; that window is also already full, est 100 min in 90); `flux-oci-chart-sources`
  sun-attended:2026-12-20 (moved from 12-13 by the operator because of the etcd stalls; it will re-roll `statefulset/open-webui` and
  redis again, a no-migration restart: never the same night); `flux-fleet-0.65.0` recommends sat-attended:2026-12-26;
  sun-attended:2026-12-27 is exclusive (`longhorn-priority-class-critical`). None of 12-19, 12-20, 12-26 or 12-27 may carry this plan.
  **Recommended slot: sat-attended:2027-01-02**, the earliest clean attended slot; sat-attended:2026-12-26 becomes usable only if
  `flux-fleet-0.65.0` lands elsewhere. 2.9 additionally STOPs the run on any night `EtcdLeaseRenewalErrorsHigh` is firing (it was firing
  on 2026-12-12).
- **Repo correction noticed (not applied):** the rendered app env sets `OPENAI_API_BASE_URL` to `open-webui-pipelines.ai.svc.example.com`
  because `values.clusterDomain` is the chart placeholder `example.com`. Pre-existing and unchanged by this plan (the PersistentConfig DB
  value likely wins); reported separately, not fixed here.
