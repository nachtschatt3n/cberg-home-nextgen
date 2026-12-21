---
plan_id: open-webui-0.14.3
component: open-webui
pr: 695                               # Renovate image PR, now titled v0.13.5 -> v0.14.3. The chart half is Renovate #708 (re-opened,
                                      # now 18.5.0 -> 19.3.0). This plan lands both in ONE commit; merge NEITHER PR (section 1.6).
kind: image                           # image + chart in one commit; the image is the migrating half
current: "image ghcr.io/open-webui/open-webui:v0.13.5 + chart open-webui 18.5.0 (bundled redis:8.12.0-alpine and pipelines main@sha256:b48e9bc3... NOT touched)"
target: "image ghcr.io/open-webui/open-webui:v0.14.3 (index digest sha256:49abb55aed2a250949a39c37078a997b8ab3df6a4dee1affc3e52f706349d076, measured 2026-12-20; 2.6 re-reads it) + chart open-webui 19.3.0 (sha256 0b04bd373e0da65f61c6a052812da92ef392fc41c5369246ee99b89a6b4b7a9f = index digest, measured 2026-12-20)"
update_type: security                 # security-driven (finding_refs). Semver: image minor at app major 0 (= the breaking axis), chart
                                      # major (appVersion-only, section 1.3).
risk: medium                          # 15 forward-only alembic revisions in place on the only copy of every chat/model/user (sqlite on
                                      # pvc open-webui-20g); one REBUILDS the `auth` table (batch drop of auth.active), one renames
                                      # chat.tasks -> chat.todos, one hashes API keys one-way; plus every browser user must sign in
                                      # again (0.14.2). Mitigated by the in-pod sqlite online-backup copy (3.2), a fresh Longhorn backup,
                                      # single replica (no mixed-version window), and a rollback that needs no chart download (5.3).
est_duration_min: 50                  # pre-checks 10 . DB copy 3 . commit + pre-commit hook + push 4 . reconcile/pull/15 migrations 6 .
                                      # verification 14 (incl. 600 s timing guard) . retries-restore commit 4 . attended browser check 6 . slack 3
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/open-webui            # chart 18.5.0 -> 19.3.0, values.image.tag v0.13.5 -> v0.14.3, upgrade.remediation.retries 1 -> 0 -> 1
    - helmchart/ai-open-webui           # flux-system: source-controller pulls 19.3.0 (rollback in 5.3 keeps using this artifact)
    - statefulset/open-webui            # ROLLS: image + chart labels; alembic runs on start; init copy-app-data uses the same image
    - deployment/open-webui-redis       # ROLLS ONCE, labels only (chart helm.sh/chart + app.kubernetes.io/version); image unchanged 8.12.0-alpine
    - pvc/open-webui-20g                # webui.db migrated in place; pre-copy webui.db.pre-0.14.3 written beside it (3.2)
    - httproute/open-webui              # READ only (4.6, public path through envoy-external); not modified
    # NOT rolled: deployment/open-webui-pipelines (pipelines subchart identical in 18.5.0 and 19.3.0; render diff shows no change to its
    # template, 1.3), pvc/open-webui-pipelines-new, service/open-webui (LB 192.168.55.28, labels only), secret/open-webui-tts-secret.
  shared: [monitoring, flux, envoy-external]   # monitoring: 2.9/4.3 read Prometheus. flux: one HelmRelease upgrade. envoy-external:
                                               # 4.6 reads the app through the public Gateway (no gateway object changed).
depends_on: []
conflicts_with:
  - helm-drift-detection              # (a) same helmrelease/open-webui gains spec.driftDetection; (c) its no-upgrade gate cannot be judged during this upgrade
  # Window-level conflicts only (narrowed rule 2026-12-14). Read-only overlaps are in touches.shared.
  - flux-oci-chart-sources              # (a) re-sources helmrelease/open-webui (same object) and rolls statefulset/open-webui
  - redis-fleet-8.12.2                  # (a) its leg 9 edits the redis tag line of the same helmrelease/open-webui and rolls open-webui-redis
  - flux-reconciler-impersonation       # (b) swaps the Flux apply identity this forward-only upgrade and its 5.3 rollback rely on
  - longhorn-1.13.0                     # (b) engine upgrade under open-webui-20g, sole copy of webui.db that 3.2-5.2 migrate/restore
  - longhorn-priority-class-critical    # (b) full storage downtime detaches open-webui-20g during the forward-only migration
  - talos-linux-1.14.6                  # (b) node drains/reboots reschedule open-webui-0 mid-migration; void the 4.0 timing guard
  - talos-hardware-watchdog             # (b) reboot-capable node change; same reschedule-mid-migration hazard
  - etcd-timeouts-5000-500              # (b)+(c) restarts etcd; the 2.9 ETCD_GATE cannot be judged during or just after it
  - envoy-gateway-1.10.1                # (b)+(c) rolls the gateway layer; 4.6 reads open-webui through envoy-external
  - cilium-1.20.6                       # (b) CNI swap under the pod <-> redis / Ollama paths that 4.5/4.6 assert
  # plan-refine 2026-12-21: dead ref(s) phonon-tts-0.10.0 pruned
exclusive: false
security_ref: F-4030f552              # detail lives in the DB only (docs/sops/vulnerability-disclosure.md)
capability_change: true               # user-visible behaviour/capability changes (1.5): forced re-login + cookie-only browser sessions,
                                      # session max-age semantics, Teams/automations/canvas/artifacts/machines features, renamed
                                      # built-in tools + API paths, default tool-output cap, API keys shown once.
rollback_class: backup-restore        # FORWARD-ONLY schema: v0.13.5's alembic tree has no revision a8c3e5f2d917 (new head) nor the 14
                                      # before it; revision 3b7e1c9a5f20 hashes API keys irreversibly. Rollback = restore
                                      # webui.db.pre-0.14.3 (section 5), never a revert alone.
restore_proof: "3.2 gate (copy at alembic 5e7a2c9d4b13, chat + chat_message counts equal live, integrity_check ok, PRE_SHA recorded) + 5.2 sha256 equality to PRE_SHA + 5.2 RESTORED_ALEMBIC/CHATS/INTEGRITY + 5.4 snapshot equal to 2.3"
backup_gate: "Completed Longhorn backup of open-webui-20g < 26h (runbooks/longhorn-backup-age.py --max-hours 26 open-webui-20g exits 0; 13.0h FRESH on 2026-12-20), PLUS the in-pod sqlite online-backup copy /app/backend/data/webui.db.pre-0.14.3 taken in 3.2 immediately before the commit, with COPY_ALEMBIC 5e7a2c9d4b13, COPY_CHATS and COPY_CHAT_MESSAGES equal to the live counts and COPY_INTEGRITY ok."
finding_refs:
  - F-4030f552                        # security: the open-webui v0.13.5 image row (security driver). Contextual tier on the record.
  - F-c4303aae                        # version: open-webui image v0.13.5 -> 0.14.3
  - F-3cdb3585                        # version: open-webui chart 18.5.0 -> 19.3.0 (major)
  # NOT claimed here: F-e8a41b1b (open-webui bundled redis 8.12.0 -> 8.12.2) and F-e3f8b7d8 (redis image row) are owned by
  # redis-fleet-8.12.2 (vetted, sat-attended:2027-01-16), whose leg 9 takes the open-webui redis line (section 1.6).
status: vetted   # 2026-12-20 plan-reviewer: needs-fix, 3 mechanical blockers applied by the orchestrator (4.2 NEW_TABLES sort order; conflict phonon-tts-0.10.0; conflict helm-drift-detection). Premises 12/12 PASS. HUMAN-GATED; recommended sun-attended:2027-01-03 (not 01-10)
review: ready-for-go@2026-12-20   # after the 3 mechanical fixes; nonblocking: 5.3 wait for image.tag v0.13.5 before flux resume once helm-drift reaches enabled; touches.shared add ollama + phonon-tts
window: "now:2026-12-20"   # ON-DEMAND NOW run 2026-12-20 (run-now.py stamp; was None)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-20"
supersedes: open-webui-0.14.0         # same work, retargeted 0.14.0 -> 0.14.3 / chart 19.0.0 -> 19.3.0; fixes its 2026-12-14 needs-fix (5.3)
premises:
  # Read-verb only. Each was run 2026-12-20 and returned the expected value.
  - id: app-image-current
    why: >-
      current claims v0.13.5 on the StatefulSet. v0.14.3 means the work is already applied (retire the plan); anything else means the
      alembic baseline (2.3), the 15-revision chain (1.2) and the rollback image (5.2) are wrong. Stop and re-plan.
    run: kubectl get sts open-webui -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/open-webui/open-webui:v0.13.5
  - id: chart-current
    why: >-
      The live HelmRelease must still pin chart 18.5.0. 19.3.0 means Renovate #708 was merged ahead of the image (label-only roll,
      harmless), and 3.3's chart -e then matches nothing: drop that -e and re-run the 3.3 diff check.
    run: kubectl get helmrelease open-webui -n ai -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: 18.5.0
  - id: helmchart-artifact-current
    why: >-
      source-controller holds the 18.5.0 artifact today. After 3.3 it must pull 19.3.0, and 5.3 relies on that artifact staying
      cached (the rollback keeps the chart, section 5). A different revision here means another change moved the chart source.
    run: kubectl get helmchart ai-open-webui -n flux-system -o jsonpath='{.status.artifact.revision}'
    expect_exact: 18.5.0
  - id: redis-image-known
    why: >-
      This plan does not touch the redis line. 8.12.0 = redis-fleet-8.12.2 leg 9 has not run yet, 8.12.2 = it has; both are fine
      (the redis pod rolls once on labels either way). Anything else is an unplanned move: re-check 4.5.
    run: kubectl get deploy open-webui-redis -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: '^redis:8\.12\.[02]-alpine$'
  - id: repo-image-pin-unique
    why: 3.3 edits by exact-line sed. The image tag line must occur exactly once or the sed misses or double-hits.
    run: "grep -c -E '^      tag: v0\\.13\\.5$' kubernetes/apps/ai/open-webui/app/helmrelease.yaml"
    expect_exact: "1"
  - id: repo-chart-pin-unique
    why: Same, for the chart version line.
    run: "grep -c -E '^      version: 18\\.5\\.0$' kubernetes/apps/ai/open-webui/app/helmrelease.yaml"
    expect_exact: "1"
  - id: repo-upgrade-retries-one
    why: >-
      3.3 flips upgrade.remediation.retries 1 -> 0 inside the upgrade block only; the file holds exactly one "retries: 1" (upgrade)
      and one "retries: 3" (install).
    run: "grep -c -E '^      retries: 1$' kubernetes/apps/ai/open-webui/app/helmrelease.yaml"
    expect_exact: "1"
  - id: hr-ready
    why: A HelmRelease that is already failing would mask whether this upgrade broke it.
    run: kubectl get helmrelease open-webui -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: chart-source-ready
    why: >-
      Flux must be able to fetch 19.3.0. Necessary, not sufficient: helm.openwebui.com once served Ready=True with a 0-byte tarball
      (2026-12-14), so the 2.6 CHART_GATE sha256 check is the gate for the artifact itself.
    run: kubectl get helmrepository open-webui -n flux-system -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: volume-healthy
    why: The migration writes the only copy of the DB. Do not run it on a degraded volume.
    run: kubectl get volume open-webui-20g -n storage -o jsonpath='{.status.robustness}'
    expect_exact: healthy
  - id: pvc-bound
    why: 3.2 and 5.2 both mount this claim; it must be Bound to its named volume.
    run: kubectl get pvc open-webui-20g -n ai -o jsonpath='{.status.phase}/{.spec.volumeName}'
    expect_exact: Bound/open-webui-20g
  - id: longhorn-backup-exists
    why: >-
      A Completed Longhorn backup must exist (the last-resort restore). Freshness (< 26h) is the 2.2 gate, because the premise
      runner refuses python3.
    run: kubectl get backups.longhorn.io -n storage -o jsonpath='{.items[?(@.status.volumeName=="open-webui-20g")].status.state}'
    expect_contains: Completed
needs_replan: "premise-fail: app-image-current: got 'ghcr.io/open-webui/open-webui:v0.14.3', want exactly 'ghcr.io/open-webui/open-webui:v; chart-current: got '19.3.0', want exactly '18.5.0'; helmchart-artifact-current: got '19.3.0', want exactly '18.5.0'"
needs_replan_since: "2026-12-21"
---

# open-webui app v0.13.5 -> v0.14.3 + chart 18.5.0 -> 19.3.0 (one commit, fifteen migrations, one roll)

## 1. Summary & why held

### 1.1 What changes, and how this differs from open-webui-0.14.0

One commit to `kubernetes/apps/ai/open-webui/app/helmrelease.yaml` (three lines, dry-tested in 3.3):

- `spec.values.image.tag: v0.13.5 -> v0.14.3` (Renovate #695, retitled to v0.14.3)
- `spec.chart.spec.version: 18.5.0 -> 19.3.0` (Renovate #708, re-opened, now 19.3.0)
- `spec.upgrade.remediation.retries: 1 -> 0` for the attempt only (application-update SOP Step 2), restored to `1` in a second commit
  after section 4 passes.

Held by `coverage.py` as PLAN: "0.x release-line move (0.13 -> 0.14), at major 0 the minor is the breaking axis". The chart is PLAN by
lockstep. **Security-driven**: see `finding_refs` (detail on the DB record only).

This plan **supersedes `open-webui-0.14.0`** (draft, review `needs-fix@2026-12-14`). Upstream shipped v0.14.1 (2026-12-17), v0.14.2
(2026-12-18T01:23Z) and v0.14.3 (2026-12-18T17:17Z), adding six more migrations and a session-model change, so this is a re-review
and not a number bump. Changes against that draft:

1. **The review blocker is removed structurally.** 0.14.0's rollback 5.3 reverted the chart to 18.5.0, which needs a fresh download
   from helm.openwebui.com (0-byte on 2026-12-14). Here the rollback **keeps chart 19.3.0** and moves only `image.tag` back to v0.13.5.
   That works because 19.x is appVersion-only: the 18.5.0 and 19.3.0 renders with our values differ only in labels (1.3), and the
   19.3.0 artifact is already cached by source-controller (`helmchart/ai-open-webui`) once 3.3 lands. A chart revert to 18.5.0 is an
   optional follow-up outside the window, gated on its own sha256 check (5.5).
2. **Redis is no longer in this plan.** The bundled redis line is owned by `redis-fleet-8.12.2` (vetted, sat-attended:2027-01-16, F-e8a41b1b
   in its `finding_refs`). Its leg 9 runs when `open-webui-0.14.0` is superseded or has no window (its 1.5). Taking the line here as
   well would give it two owners. The redis pod still rolls once on the chart's label change.
3. Six more migrations (1.2), one of which rebuilds the `auth` table; 4.2 now asserts the auth rows byte-for-byte.
4. Forced re-login for every browser user (0.14.2). Operator check step 1 now expects a sign-in, not a surviving cookie.

**Pipelines** (`ghcr.io/open-webui/pipelines:main@sha256:b48e9bc3...`) is a coverage member with no versioned target: upstream publishes
only the floating `main`, the pin is a digest, and its image rows are AR-029 accepted. It does not move, and its pod does not roll.

### 1.2 Why held: 15 forward-only DB migrations

Live head, read read-only from `webui.db` on 2026-12-20: **`5e7a2c9d4b13`** (the 0.13.x head). Migration directory listings via the
GitHub contents API: **76 files at v0.13.5, 85 at v0.14.0, 91 at v0.14.3**. None of the 85 v0.14.0 files changed by v0.14.3 (blob shas
compared). The 15 additions form one linear chain from our head (`revision`/`down_revision` read from each file):

| # | revision | name | effect on our SQLite (rows measured 2026-12-20) |
|---|---|---|---|
| 1 | `c4e1a7f9b2d3` | add_memory_folder_id | `memory` += `folder_id` + index (0 memory rows) |
| 2 | `68fed817af47` | automation_triggers_and_actions | `automation` += `state`, `automation_run` += `output`; rewrites `automation.data` (0 rows) |
| 3 | `7a0951ce0fe5` | add_automation_expires_at | `automation` += `expires_at` |
| 4 | `59d393357c0c` | rename_notification_events | rewrites `notification.event_type` and `user.settings` notification targets (0 notifications, 3 users) |
| 5 | `96798982c779` | add_team_tables | CREATE `team`, `team_member` |
| 6 | `b7e4c2a9d1f3` | rename_chat_tasks_to_todos | **renames column `chat.tasks` -> `chat.todos`** (137 chats); rewrites `builtinTools` keys in `model.meta` / config |
| 7 | `d8f2a6c41e7b` | add_tasks | CREATE `task`, `task_history`; `folder` += `task_counter`; `chat` += `task_id` + index |
| 8 | `8c91f49f5dfb` | add_calendar_event_alert_at | `calendar_event` += `alert_at` |
| 9 | `3b7e1c9a5f20` | hash_api_keys | **one-way**: replaces every `sk-%` key with its sha256 (0 api_key rows) |
| 10 | `b475faffe76a` | archive_users | `user` += `archived_at`, `archived_by`; sets `archived_at` for every user whose `auth.active` is not true; then **rebuilds `auth` without `active`** (`batch_alter_table`) |
| 11 | `99c4f364b9c2` | add_note_link_and_note_history | CREATE `note_link`, `note_history` |
| 12 | `c4a9e2f71b36` | add_canvas | CREATE `canvas` |
| 13 | `e3b7a1c95d24` | add_artifact_tables | CREATE `artifact`, `artifact_history` |
| 14 | `7d2f4b9c1e60` | add_resource_pin_table | CREATE `resource_pin`; copies `pinned_note` rows in, then **DROPs `pinned_note`** (0 rows) |
| 15 | `a8c3e5f2d917` | add_nonce_table | CREATE `nonce`. **New head.** |

Revision 10, verbatim from `b475faffe76a_archive_users.py` at v0.14.3:

```python
    if 'active' in {c['name'] for c in inspector.get_columns('auth')}:
        op.execute(
            sa.update(user)
            .where(user.c.id.in_(sa.select(auth.c.id).where(auth.c.active.is_not(True))))
            .values(archived_at=int(time.time()))
        )
        # Batch mode rebuilds the table where SQLite can't drop a column itself.
        with op.batch_alter_table('auth') as batch:
            batch.drop_column('active')
```

Live: `auth.active` is `1` for all 3 rows (`AUTH_INACTIVE 0`), so no user is archived. The table rebuild copies all three password hashes
into a new `auth` table: that is the one step that could lock everyone out, so 4.2 compares a digest of `(id, email, password)` before
and after.

A plain revert makes v0.13.5 fail at start with alembic "Can't locate revision a8c3e5f2d917" (same failure class as the 0.12.3 / 0.13.0
upgrades), and revision 9 cannot be undone once a key exists. Hence `rollback_class: backup-restore`, and section 5 is a procedure.

Upstream's warning, repeated verbatim in v0.14.0, v0.14.1 and v0.14.2 ("Changed"):

> Database Migrations: This release includes database schema changes; we strongly recommend backing up your database and all associated
> data before upgrading in production environments. If you are running a multi-worker, multi-server, or load-balanced deployment, all
> instances must be updated simultaneously, rolling updates are not supported and will cause application failures due to schema
> incompatibility.

We run one replica in a StatefulSet (RollingUpdate, partition 0, `replicaCount: 1`). The old pod is deleted before `-0` is recreated, so
there is no mixed-version window and no RWO Multi-Attach (StatefulSets are immune, `docs/sops/longhorn-rwo-multi-attach.md`).

### 1.3 Chart 19.3.0 is appVersion-only: measured

Tarballs 18.5.0 and 19.3.0 were pulled from https://helm.openwebui.com/ on 2026-12-20. Their sha256 equals the index digests
(`20f797d3...5d53` and `0b04bd37...7a9f`). `diff -r` outside `charts/` shows only `CHANGELOG.md`, `Chart.yaml` (`appVersion`, `version`) and
the README badge. The subchart directories (ollama, pipelines, terminals, tika) are identical. CHANGELOG 19.1.0 / 19.2.0 / 19.3.0 each say
only "Updated chart appVersion to v0.14.x"; 19.0.0 carries the "may include breaking migrations" note. `helm template` of both with this
release's exact `spec.values` differs ONLY in `helm.sh/chart` and `app.kubernetes.io/version` labels (7 metadata + 2 pod-template sites).
So the chart bump alone rolls `statefulset/open-webui` and `deployment/open-webui-redis` and nothing else, and **v0.13.5 under chart
19.3.0 renders the same objects as today** apart from those labels. That is the basis of the 5.3 rollback. Hazard to avoid: never let a
chart move drop the `image.tag` pin, or the image would follow appVersion.

The index also lists `19.x.y-dev.N` charts. The HelmRelease pins an exact version, so these are never selected.

### 1.4 Release-line evidence v0.14.1..v0.14.3 (read 2026-12-20 from the GitHub releases)

v0.14.3 "Fixed" opens with a security advisory ("strongly recommend updating ... as soon as possible"). Detail goes to the DB record
only. The behaviour changes that touch our wiring, each checked:

- **0.14.2 Browser sign-in (verbatim):** "If you were signed in through a browser, sign in again after upgrading. Open WebUI now keeps
  browser tokens in HTTP-only cookies and renews short-lived access tokens without interrupting an open chat." All 3 users get a
  sign-in page once. This is not a failure, but every user needs to be told.
- **0.14.2 Browser session binding (verbatim):** "If a reverse proxy handles HTTPS, forward the original HTTPS scheme to Open WebUI."
  We sit behind envoy-external (TLS terminated at Envoy). The image's `start.sh` (v0.14.3, line 74) runs uvicorn with
  `--forwarded-allow-ips "${FORWARDED_ALLOW_IPS:-*}"` (we set none, so `*`), so uvicorn takes the scheme from Envoy's
  `X-Forwarded-Proto`. This cannot be asserted without a sign-in, so operator check step 1 is the gate. Its failure (a sign-in that
  loops back to the login page) is a rollback trigger (4.7).
- **0.14.2 Session lifetime:** "A value of 0 or -1 now uses SESSION_MAX_AGE instead of keeping you signed in indefinitely." Our DB has
  `auth.jwt_expiry "-1"`, so sessions now expire at upstream's default and are no longer unlimited. This is a behaviour change, not a
  failure.
- **0.14.1 TTS (verbatim):** "Text to speech also requires an enabled OpenAI connection." Per PR #36405 this guards
  `routers/openai.py` `/openai/audio/speech` (`if not enable_openai_api: 503`). Read Aloud uses `routers/audio/__init__.py`
  `_tts_openai`, which reads `audio.tts.openai.api_base_url` / `api_key` from the DB, not the OpenAI connection list. Live DB:
  `audio.tts.engine "openai"`, base URL host `phonon-tts`, `openai.enable true`. So Read Aloud is unaffected either way. The TTS
  PersistentConfig keys keep the same names at v0.14.3 (`audio/__init__.py` lines 82-84), so the DB value still wins over the
  `AUDIO_TTS_*` env seed.
- **0.14.1 Folder memories become shared:** 0 memory rows and 0 folders, so nothing is exposed.
- **0.14.1 ColBERT reranker no longer bundled:** `rag.reranking_model ""` and `RAG_RERANKING_MODEL` empty, so not used.
- **0.14.1 `ENABLE_ORJSON` ignored:** not set.
- **API/tool renames** (0.14.0 `/api/v1/tasks` -> `/api/v1/system_model`; 0.14.1 `/api/v1/folders/shared`, `create_tool`, `view_note`,
  `/api/v1/utils/code/format` removed; 0.14.2 no JWT copy from Profile, `/openai/models` shape): a repo search on 2026-12-20 for the
  service DNS name, the LB IP and `OPEN_WEBUI` found no consumer outside the app's own directory. Only hand-run external clients are
  affected.
- **0.14.0 workspace functions must be `async def`:** our only function `n8n_pipe` has `async def pipe(` and `async def emit_status(`.
  Its plain `def`s are `__init__` and a module-level helper (re-read 2026-12-20). 4.4c/d gate the load.
- **Default tool-output cap 100,000 chars, legacy .doc/.ppt extraction dropped (pandoc removed from the image):** visible to the
  operator only, not set by this plan.
- **Image (Dockerfile v0.13.5..v0.14.3 diff):** same `WORKDIR /app/backend`, `UID 0`, data dir; `pandoc` removed, `zstd` always
  installed, bytecode precompiled. No change to the PVC layout.

### 1.5 Capability change

Teams, automations, canvas, artifacts, machine tabs (admin opt-in), the cookie-only session model and the renamed APIs make this
`capability_change: true`. The derived class is **HUMAN-GATED**: it needs an operator GO and is not eligible for SD-10 / the
unattended nightly.

### 1.6 Renovate PRs and the redis boundary

**Do not merge #695 or #708.** Either one alone rolls the StatefulSet without the 3.2 copy, and #695 runs the 15 migrations unguarded.
After this commit lands, Renovate closes both. **Never touch #675** (redis, all consumers); `redis-fleet-8.12.2` carries the open-webui
redis line through its leg 9.

### 1.7 Live facts (2026-12-20)

- `sts/open-webui` 1/1 on v0.13.5, imageID `sha256:e0dc5a8b...2a22`, pod started 2026-12-19T09:26:55Z, 0 restarts. **No
  readiness/liveness probe** on the app container, so "Ready" is meaningless as a gate and section 4 never relies on it.
  `deploy/open-webui-redis` 1/1 on `redis:8.12.0-alpine` (no volume). `deploy/open-webui-pipelines` 1/1.
- HelmRelease Ready True, chart 18.5.0, `maxHistory: 1`. `helmchart/ai-open-webui` artifact 18.5.0. HelmRepository Ready True.
- Data: alembic `5e7a2c9d4b13`; user 3 (1 admin), auth 3 (all active), chat 137, chat_message 711, model 127, model_history 127, function 1,
  group 2, file 7; tool/knowledge/memory/api_key/automation/note/folder/pinned_note 0; `integrity_check ok`. `/app/backend/data` 4.3 GiB
  of 20 GiB; `webui.db` 85 MB. Older copies `webui.db.pre-0.12.3`, `.pre-0.13.0`, `.bak-mlx-migration-20260904214756` sit beside it.
- Newest Longhorn backup 2026-12-19T23:04Z (13.0h, FRESH). Volume `healthy`.
- SQLite (no `DATABASE_URL`). Public route on envoy-external answers `/health` 200, `/api/config` version 0.13.5, auth True, no OAuth
  providers.
- Log baseline of the current container (121 lines): ERR 2, TS 2 (the two mcpo tool-server tracebacks at start, see 4.4a).

## 2. Pre-checks

**Operator-away rule (stop-safe).** HUMAN-GATED: needs an operator GO. If the operator is absent once running, any FAIL in 3.4 or
section 4 runs section 5 immediately and stops with the result recorded. The exceptions are a 4.4c NOT-RUN, a 4.4c-only FAIL and
host-side Ollama drift in 4.6. A failed pre-check before 3.3 simply STOPs with nothing changed.

Run every step in ONE zsh session from the repo root (later gates read variables set here).

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen

# 2.1 premises (read-only)
.venv/bin/python3 runbooks/plan-premises.py open-webui-0.14.3 --require-premises
#   PASS: all premises PASS, no REFUSED line.

# 2.2 backup freshness (Longhorn daily-backup-all-volumes lands ~23:00 UTC)
.venv/bin/python3 runbooks/longhorn-backup-age.py --max-hours 26 open-webui-20g; echo "exit=$?"
#   PASS: "open-webui-20g <N>h FRESH ..." and exit=0 (2026-12-20: 13.0h FRESH). FAIL prints STALE/MISSING, exits non-zero.

# 2.3 snapshot script (also used by 4.2 and 5.4), then the pre-snapshot (read-only sqlite URI)
cat > /tmp/owui-snap.py <<'PY'
import sqlite3, hashlib
c = sqlite3.connect('file:/app/backend/data/webui.db?mode=ro', uri=True)
q = lambda s: c.execute(s).fetchall()
tabs = {r[0] for r in q("select name from sqlite_master where type='table'")}
cols = lambda t: [r[1] for r in q(f'pragma table_info("{t}")')] if t in tabs else []
print('ALEMBIC', q('select version_num from alembic_version')[0][0])
for t in ('user','auth','chat','chat_message','model','model_history','function','tool','group','file','knowledge','memory','api_key','automation','note','folder'):
    print('COUNT', t, q(f'select count(*) from "{t}"')[0][0] if t in tabs else 'ABSENT')
print('USERS_NO_AUTH', q('select count(*) from user u left join auth a on a.id=u.id where a.id is null')[0][0])
h = hashlib.sha256()
for row in q('select id, email, password from auth order by id'):
    h.update(repr(row).encode())
print('AUTH_DIGEST', h.hexdigest()[:16])
print('AUTH_HAS_ACTIVE', int('active' in cols('auth')))
print('AUTH_INACTIVE', q('select count(*) from auth where active is not 1')[0][0] if 'active' in cols('auth') else 'n/a')
print('USER_ARCHIVED', q('select count(*) from user where archived_at is not null')[0][0] if 'archived_at' in cols('user') else 'n/a')
print('ADMINS', q("select count(*) from user where role='admin'")[0][0])
print('CHAT_COLS', sorted(x for x in cols('chat') if x in ('tasks','todos','task_id')))
print('MEMORY_FOLDER', int('folder_id' in cols('memory')))
new = ('team','team_member','task','task_history','canvas','artifact','artifact_history','resource_pin','nonce','note_link','note_history')
print('NEW_TABLES', sorted(t for t in new if t in tabs))
print('PINNED_NOTE', q('select count(*) from pinned_note')[0][0] if 'pinned_note' in tabs else 'ABSENT')
print('API_KEY_PLAINTEXT', q("select count(*) from api_key where key like 'sk-%'")[0][0] if 'api_key' in tabs else 'ABSENT')
print('TTS_CFG', q("select value from config where key='audio.tts.engine'")[0][0], q("select value from config where key='audio.tts.openai.api_base_url'")[0][0].split('//')[-1].split('.')[0])
print('INTEGRITY', q('pragma integrity_check')[0][0])
PY
kubectl exec -i -n ai open-webui-0 -c open-webui -- python3 - < /tmp/owui-snap.py | tee /tmp/owui-pre-snap.txt
#   PASS (dry-run 2026-12-20 printed exactly this shape): ALEMBIC 5e7a2c9d4b13, USERS_NO_AUTH 0, AUTH_HAS_ACTIVE 1, AUTH_INACTIVE 0,
#   USER_ARCHIVED n/a, ADMINS 1, CHAT_COLS ['tasks'], MEMORY_FOLDER 0, NEW_TABLES [], PINNED_NOTE 0, TTS_CFG "openai" phonon-tts,
#   INTEGRITY ok, and a 16-hex AUTH_DIGEST (recorded in the file only, never in a commit or report).
#   STOP on: ALEMBIC a8c3e5f2d917 (already migrated: retire the plan); any other head or NEW_TABLES non-empty (1.2 and 5 no longer
#   describe this DB); AUTH_INACTIVE > 0 (revision 10 would ARCHIVE those users: tell the operator which accounts and get an explicit
#   GO; 4.2's USER_ARCHIVED expectation then becomes that number); INTEGRITY not ok.
#   COUNT api_key > 0 is NOT a stop, but tell the operator before 3.3 that revision 9 hashes those keys one-way (they keep working on
#   0.14.3; a rollback restores them from the copy).

# 2.4 baseline: app answers, imageID recorded, log baseline
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8080/api/version').read().decode())"
#   PASS: {"version":"0.13.5"...}
OLD_IMAGEID=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.containerStatuses[0].imageID}'); echo "OLD_IMAGEID=$OLD_IMAGEID"
#   expect ...@sha256:e0dc5a8bf5c71cadf339d1e7b9408b357da75fb2854f82cad57a1609fadf2a22 (2026-12-20)
kubectl logs -n ai open-webui-0 -c open-webui > /tmp/owui-pre.log; wc -l < /tmp/owui-pre.log
BASELINE_ERR=$(grep -i -c -e "error running migrations" -e "can't locate revision" -e "traceback" -e "noperm" /tmp/owui-pre.log)
BASELINE_TS=$(awk 'tolower(p) ~ /could not fetch tool server spec/ && tolower($0) ~ /traceback/ {n++} {p=$0} END{print n+0}' /tmp/owui-pre.log)
echo "BASELINE_ERR=$BASELINE_ERR BASELINE_TS=$BASELINE_TS BASELINE_NET=$((BASELINE_ERR-BASELINE_TS))"
#   Measured 2026-12-20: 121 lines, BASELINE_ERR=2 BASELINE_TS=2 BASELINE_NET=0. Recorded, not a stop; 4.4a compares NET.
#   WHOLE log, no --since: 4.4 reads the whole log of the new container, and both must include a container start (each start prints
#   two "Could not fetch tool server spec" tracebacks for the mcpo /time and /memory servers, log.exception at utils/tools.py:2149).
OLD_REDIS_POD=$(kubectl get pod -n ai -l app.kubernetes.io/component=open-webui-redis -o jsonpath='{.items[0].metadata.name}'); echo "OLD_REDIS_POD=$OLD_REDIS_POD"
PIPE_CREATED=$(kubectl get pod -n ai -l app.kubernetes.io/component=pipelines -o jsonpath='{.items[0].metadata.creationTimestamp}'); echo "PIPE_CREATED=$PIPE_CREATED"

# 2.5 nothing in flight on the release / Flux
helm history open-webui -n ai --max 1          # PASS: STATUS deployed
flux get helmreleases -n ai open-webui         # PASS: READY True, no "in progress"
git fetch -q && git status -sb | head -1       # main not behind origin

# 2.6 target still newest stable, PRs still open, artifacts exist (gh/curl: not premise-able)
gh api rate_limit --jq '.resources|"core \(.core.remaining) graphql \(.graphql.remaining)"'
#   The gh token is shared. core 0: skip the gh lines and use fallback B; graphql 0: record the PR lines as UNKNOWN (not a stop).
gh api repos/open-webui/open-webui/releases/latest --jq '.tag_name+" "+(.prerelease|tostring)'   # PASS: v0.14.3 false
#   Fallback B (no GitHub API budget): the next patch tag must not exist on ghcr
TOKEN=$(curl -s 'https://ghcr.io/token?scope=repository:open-webui/open-webui:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
for t in v0.14.4 v0.15.0 v0.14.3; do echo "$t $(curl -sI -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.oci.image.index.v1+json' https://ghcr.io/v2/open-webui/open-webui/manifests/$t | grep -i -e '^HTTP' -e 'docker-content-digest' | tr -d '\r' | tr '\n' ' ')"; done
#   PASS (measured 2026-12-20): "v0.14.4 HTTP/2 404", "v0.15.0 HTTP/2 404",
#   "v0.14.3 HTTP/2 200 docker-content-digest: sha256:49abb55aed2a250949a39c37078a997b8ab3df6a4dee1affc3e52f706349d076".
#   v0.14.4 or a stable v0.15.0 returning 200 = STOP: refresh THIS file in place (re-list migrations by the contents API).
#   A different v0.14.3 digest = tag re-pushed: record it as NEW_INDEX for 4.1 (not a stop).
gh pr view 695 --json state,title -q '.state+" "+.title'      # PASS: OPEN ... v0.13.5 → v0.14.3 (leave UNMERGED). MERGED = STOP.
gh pr view 708 --json state,title -q '.state+" "+.title'      # PASS: OPEN ... 18.5.0 → 19.3.0 (leave UNMERGED). MERGED = premise chart-current already failed.
#   Chart 19.3.0 artifact must be the real tarball at the URL source-controller fetches (index lists relative urls: [open-webui-19.3.0.tgz])
CHART_SHA=$(curl -sL -m 60 https://helm.openwebui.com/open-webui-19.3.0.tgz | shasum -a 256 | cut -d' ' -f1); echo "CHART_SHA=$CHART_SHA"
[ "$CHART_SHA" = 0b04bd373e0da65f61c6a052812da92ef392fc41c5369246ee99b89a6b4b7a9f ] && echo "CHART_GATE PASS" || echo "CHART_GATE STOP"
#   PASS: CHART_GATE PASS (measured 2026-12-20: HTTP 200, 204271 bytes, sha = index digest). Can fail, measured on the 0.14.0 plan:
#   on 2026-12-14 the same host served a 0-byte 19.0.0 (sha e3b0c442... = empty file) -> STOP. STOP before 3.1 on anything else.
#   Pushed while it STOPs, the HelmRelease never upgrades and 3.4 times out for nothing.
#   NOTE: 18.5.0 is NOT gated here. The rollback (5.3) keeps chart 19.3.0, so a broken 18.5.0 download can no longer block it (the
#   0.14.0 review blocker). 5.5 gates the optional later chart revert separately.

# 2.7 Ollama baseline (4.6 compares)
curl -s -m 10 http://192.168.30.111:11434/api/tags | python3 -c "import sys,json;print(sorted(m['name'] for m in json.load(sys.stdin)['models']))" | tee /tmp/owui-ollama-base.txt
#   Recorded. Unreachable / other list is NOT a stop; 4.6 then records "baseline differs".

# 2.8 conflicts: none of these may be mid-run or stamped into this window
.venv/bin/python3 runbooks/maintenance-plan.py --open | grep -e flux-oci-chart-sources -e redis-fleet-8.12.2 -e phonon-tts-0.9.0 -e flux-reconciler-impersonation -e longhorn-1.13.0 -e longhorn-priority-class-critical -e talos-linux-1.14.6 -e talos-hardware-watchdog -e etcd-timeouts -e envoy-gateway-1.10.1 -e cilium-1.20.6
#   PASS: none shows the same window as this plan.

# 2.9 control plane not stalling (EtcdLeaseRenewalErrorsHigh): a partial HelmRelease apply with retries 0 and 15 forward-only
#     migrations during API-server lease stalls is the hardest case to diagnose.
P=$((20000+RANDOM%10000)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s localhost:$P/api/v1/rules > /tmp/owui-rules.json; curl -s localhost:$P/api/v1/alerts > /tmp/owui-alerts.json; kill $PF 2>/dev/null
python3 - /tmp/owui-rules.json /tmp/owui-alerts.json <<'PY'
import sys,json
def load(p):
    try: return json.load(open(p))['data']
    except Exception: return {}
rules=[r for g in load(sys.argv[1]).get('groups',[]) for r in g['rules'] if r.get('name')=='EtcdLeaseRenewalErrorsHigh']
al=load(sys.argv[2]).get('alerts',[])
names={a['labels'].get('alertname') for a in al if a['state']=='firing'}
fire=[a for a in al if a['labels'].get('alertname')=='EtcdLeaseRenewalErrorsHigh' and a['state'] in ('firing','pending')]
print('WATCHDOG', int('Watchdog' in names)); print('ETCD_RULE', len(rules)); print('ETCD_LEASE_ALERT', len(fire))
print('ETCD_GATE', 'PASS' if ('Watchdog' in names and len(rules)==1 and not fire) else 'STOP')
PY
rm -f /tmp/owui-rules.json /tmp/owui-alerts.json
#   PASS: ETCD_GATE PASS. Anything else: STOP before 3.1, nothing changed. Can fail, measured: on 2026-12-12 it printed
#   ETCD_LEASE_ALERT 1 / ETCD_GATE STOP (alert firing). Empty files (dead port-forward) give WATCHDOG 0 / ETCD_RULE 0 / STOP, so a
#   dead instrument never reads as "not firing".
```

## 3. Steps

### 3.1 Update marker (application-update SOP Step 1)

```bash
runbooks/update-marker.sh add open-webui ai 2 "open-webui 0.13.5->0.14.3 + chart 19.3.0"
```

The Alertmanager silence from the SOP is optional: no app-specific PrometheusRule exists. Expected restarts are the StatefulSet pod and
the redis pod (labels), once each.

Tell the users now (operator): Open WebUI will be down for about 2 minutes, and everyone must sign in again afterwards (0.14.2).

### 3.2 Pre-change DB copy (the rollback artifact, taken immediately before the commit)

The sqlite online-backup API is WAL-safe while the app runs. The same method produced `webui.db.pre-0.13.0` for the 0.13.0 upgrade on
2026-11-09.

```bash
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "
import sqlite3, os
p='/app/backend/data/webui.db.pre-0.14.3'
s=sqlite3.connect('/app/backend/data/webui.db'); d=sqlite3.connect(p)
s.backup(d); d.close()
c=sqlite3.connect('file:'+p+'?mode=ro',uri=True)
print('COPY_BYTES', os.path.getsize(p))
print('COPY_ALEMBIC', c.execute('select version_num from alembic_version').fetchone()[0])
print('COPY_CHATS', c.execute('select count(*) from chat').fetchone()[0])
print('COPY_CHAT_MESSAGES', c.execute('select count(*) from chat_message').fetchone()[0])
print('COPY_INTEGRITY', c.execute('pragma integrity_check').fetchone()[0])"
PRE_SHA=$(kubectl exec -n ai open-webui-0 -c open-webui -- sha256sum /app/backend/data/webui.db.pre-0.14.3 | cut -d' ' -f1); echo "PRE_SHA=$PRE_SHA"
```

- **PASS** requires all of: `COPY_BYTES` > 0; `COPY_ALEMBIC 5e7a2c9d4b13`; `COPY_CHATS` and `COPY_CHAT_MESSAGES` equal to the `COUNT chat` /
  `COUNT chat_message` lines of `/tmp/owui-pre-snap.txt` (larger only if a user wrote in between: then re-run 2.3 and compare to that);
  `COPY_INTEGRITY ok`; a 64-hex `PRE_SHA`.
- Anything else: **STOP before 3.3** (nothing has changed yet). Without this file there is no rollback.

### 3.3 The edit (image + chart + retries 0)

Dry-tested 2026-12-20 on a scratch copy of the live file with BSD sed. `diff hr-orig.yaml hr.yaml` printed exactly these three hunks:

```
11c11   <       version: 18.5.0     >       version: 19.3.0
25c25   <       retries: 1          >       retries: 0        (upgrade: block only; install retries: 3 untouched)
120c120 <       tag: v0.13.5        >       tag: v0.14.3
```

`yq` on the scratch copy printed `19.3.0 / v0.14.3 / 0 / 3 / 8.12.0-alpine / main@sha256:b48e9bc3...` (chart, image, upgrade retries,
install retries, redis tag, pipelines tag), so redis and pipelines are untouched.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/ai/open-webui/app/helmrelease.yaml
sed -i '' \
  -e 's/^      version: 18\.5\.0$/      version: 19.3.0/' \
  -e 's/^      tag: v0\.13\.5$/      tag: v0.14.3/' \
  -e '/^  upgrade:$/,/^  uninstall:$/s/^      retries: 1$/      retries: 0/' \
  "$F"
git diff --stat -- "$F"         # PASS: 1 file changed, 3 insertions(+), 3 deletions(-)
yq '.spec.chart.spec.version, .spec.values.image.tag, .spec.upgrade.remediation.retries, .spec.install.remediation.retries, .spec.values.pipelines.image.tag' "$F"
#   PASS, in order: 19.3.0 / v0.14.3 / 0 / 3 / main@sha256:b48e9bc3...   (redis line: whatever 2.1 premise redis-image-known read)

MSG=$(mktemp /tmp/owui-msg.XXXXXX)
cat > "$MSG" <<'EOF'
feat(open-webui): app v0.13.5 -> v0.14.3, chart 18.5.0 -> 19.3.0

Plan open-webui-0.14.3. 15 forward-only alembic migrations
(head 5e7a2c9d4b13 -> a8c3e5f2d917). Chart bump is label-only (render
diff verified). Pre-change copy webui.db.pre-0.14.3 taken in-pod.
upgrade.remediation.retries 0 for the attempt (restored after
verification). Supersedes Renovate #695 and #708. security_ref: F-4030f552.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD
EOF
git commit --only "$F" -F "$MSG"
git log -1 --format=%s          # MUST be the subject above (shared-worktree message-swap guard); amend before push if not
git show --stat HEAD            # exactly that one file
git push; rm -f "$MSG"
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo "MERGED_AT=$MERGED_AT"
```

Flux applies via the push webhook. No manual reconcile unless nothing has happened after 10 minutes; then
`flux reconcile helmrelease -n ai open-webui --with-source`.

### 3.4 Watch the roll

```bash
for i in $(seq 1 40); do
  IMG=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.spec.containers[0].image}' 2>/dev/null)
  PH=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.phase}' 2>/dev/null)
  echo "$IMG $PH"; [ "$IMG" = "ghcr.io/open-webui/open-webui:v0.14.3" ] && [ "$PH" = "Running" ] && break
  sleep 15
done
kubectl get helmchart ai-open-webui -n flux-system -o jsonpath='{.status.artifact.revision}'; echo   # expect 19.3.0 (5.3 relies on it)
kubectl logs -n ai open-webui-0 -c open-webui | grep -i -e "running upgrade" -e "error" | head -40
#   Expect 15 alembic lines "Running upgrade 5e7a2c9d4b13 -> c4e1a7f9b2d3" ... "-> a8c3e5f2d917".
```

If the pod is not on v0.14.3 and Running after 10 minutes, or the log shows `Error running migrations`, go to section 5.

### 3.5 After section 4 passes: restore remediation retries (second commit)

```bash
sed -i '' -e '/^  upgrade:$/,/^  uninstall:$/s/^      retries: 0$/      retries: 1/' "$F"
git diff -- "$F" | grep -e '^-  ' -e '^+  '   # PASS: exactly "-      retries: 0" / "+      retries: 1" (dry-tested 2026-12-20: diff 25c25)
MSG=$(mktemp /tmp/owui-msg.XXXXXX); printf 'chore(open-webui): restore upgrade remediation retries after 0.14.3\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD\n' > "$MSG"
git commit --only "$F" -F "$MSG"; git log -1 --format=%s; git show --stat HEAD; git push; rm -f "$MSG"
runbooks/update-marker.sh clear open-webui
```

This changes only a HelmRelease spec field that does not render into the manifest. Expect a Helm revision but no pod roll: confirm
afterwards that the `open-webui-0` startTime is unchanged.

Then confirm that Renovate closes #695 and #708 on its next run (close them by hand only if still open after 24 h; NEVER close #675). Retire
this plan file in the commit that records execution. Close the version findings it owns
(`runbooks/policy-cli.py finding close F-c4303aae --commit <sha>`, same for F-3cdb3585). Leave F-4030f552 to the next sweep's security
check, because any residual on v0.14.3 re-forms under its own row.

## 4. Verification

Run every gate after 3.4, in the same shell as section 2. Each gate can FAIL; the failure output is stated.

**4.0 Timing guard (run first; later gates are vacuous before it passes).**
```bash
S=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.startTime}')
AGE=$(python3 -c "import sys,datetime as d;print(int((d.datetime.now(d.timezone.utc)-d.datetime.fromisoformat(sys.argv[1].replace('Z','+00:00'))).total_seconds()))" "$S")
echo "POD_AGE_S $AGE"; [ "$AGE" -ge 600 ] || { echo "WAIT $((600-AGE))s"; sleep $((600-AGE)); }
```
PASS: the pod is at least 600 s old before 4.3/4.4 are read. An earlier read of the restart counter or logs would pass vacuously.

**4.1 Version actually served**
```bash
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "import urllib.request;print(urllib.request.urlopen('http://localhost:8080/api/version').read().decode())"
NEW_IMAGEID=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.containerStatuses[0].imageID}'); echo "NEW_IMAGEID=$NEW_IMAGEID"
[ "$NEW_IMAGEID" != "$OLD_IMAGEID" ] && [ "${NEW_IMAGEID##*@}" = "${NEW_INDEX:-sha256:49abb55aed2a250949a39c37078a997b8ab3df6a4dee1affc3e52f706349d076}" ] && echo APP_DIGEST_MATCH || echo APP_DIGEST_MISMATCH
kubectl get sts -n ai open-webui -o jsonpath='{.spec.template.metadata.labels.helm\.sh/chart}'; echo
```
- PASS: `"version":"0.14.3"`; `APP_DIGEST_MATCH`; chart label `open-webui-19.3.0`.
- FAIL: `"version":"0.13.5"` (stale pod / edit lost); `APP_DIGEST_MISMATCH` (wrong image, or the tag was re-pushed after 2.6: re-read the
  2.6 v0.14.3 line once, set NEW_INDEX, re-run, and record it); chart label `open-webui-18.5.0` (chart edit not applied). Can fail,
  measured 2026-12-20: against today's pod, the same comparison prints `APP_DIGEST_MISMATCH` (`e0dc5a8b...` is not `49abb55a...`).

**4.2 Schema migrated and data intact** (CONTENTS ASSERTION)

CONTENTS ASSERTION: every user/auth/model/chat/chat_message row survives the 15 migrations, the `auth` table rebuild keeps every
`(id, email, password)` tuple byte-identical, no account is archived, and the schema reached the new head. Measured by the 2.3 snapshot
script, compared to `/tmp/owui-pre-snap.txt`.

```bash
kubectl exec -i -n ai open-webui-0 -c open-webui -- python3 - < /tmp/owui-snap.py | tee /tmp/owui-post-snap.txt
diff <(grep -e '^COUNT' -e '^USERS_NO_AUTH' -e '^AUTH_DIGEST' -e '^ADMINS' -e '^TTS_CFG' /tmp/owui-pre-snap.txt) \
     <(grep -e '^COUNT' -e '^USERS_NO_AUTH' -e '^AUTH_DIGEST' -e '^ADMINS' -e '^TTS_CFG' /tmp/owui-post-snap.txt)
```
- PASS needs all of: `ALEMBIC a8c3e5f2d917`; the `diff` empty, or differing only by chat / chat_message / file GROWTH during the window
  (`user`, `auth`, `model`, `model_history`, `function`, `group` identical, nothing shrinks); `AUTH_DIGEST` identical; `ADMINS 1`;
  `USERS_NO_AUTH 0`; `AUTH_HAS_ACTIVE 0`; `USER_ARCHIVED 0`; `CHAT_COLS ['task_id', 'todos']`;
  `NEW_TABLES ['artifact', 'artifact_history', 'canvas', 'nonce', 'note_history', 'note_link', 'resource_pin', 'task', 'task_history', 'team', 'team_member']`;
  `PINNED_NOTE ABSENT`; `MEMORY_FOLDER 1`; `API_KEY_PLAINTEXT 0`; `TTS_CFG "openai" phonon-tts` (PersistentConfig TTS survived);
  `INTEGRITY ok`.
- FAIL looks like this. `ALEMBIC 5e7a2c9d4b13`: no migration ran. Any intermediate head from the 1.2 table: the chain stopped part-way.
  A changed `AUTH_DIGEST` or a shrunken `COUNT auth`: the revision 10 rebuild lost or altered credentials, so nobody can sign in
  (section 5 now). `USER_ARCHIVED` > 0: accounts archived. `AUTH_HAS_ACTIVE 1` with `ALEMBIC a8c3e5f2d917`: inconsistent schema.
  `CHAT_COLS` still holding `tasks`: the revision 6 rename failed. A short `NEW_TABLES`. Any shrunken COUNT: data loss, section 5 now.
  Can fail, measured: the dry-run on 2026-12-20 printed the pre-state (`ALEMBIC 5e7a2c9d4b13`, `AUTH_HAS_ACTIVE 1`,
  `USER_ARCHIVED n/a`, `CHAT_COLS ['tasks']`, `NEW_TABLES []`, `PINNED_NOTE 0`, `MEMORY_FOLDER 0`). Every PASS value above differs
  from that reading except the invariants that must not move (counts, digest, ADMINS, TTS_CFG).
  Not gated, deliberately: revision 6's `builtinTools` rewrite and revision 9's hashing have nothing to act on (0 models carry
  `builtinTools`, 0 api_key rows), so an assertion on them would read the same before and after.

**4.3 No crash loop.** The pod has no probes, so this is the only liveness evidence.

CONTROL: metric kube_pod_container_status_restarts_total - `{namespace="ai",pod="open-webui-0",container="open-webui"}` must read 0 at least 10 min after the new pod started. FAIL: >=1, which is how an import-time crash shows on a probe-less pod.

CONTROL: metric kube_statefulset_status_replicas_ready - `{namespace="ai",statefulset="open-webui"}` == 1. Shape check only, kept to catch a pod that never started.

CONTROL: metric kube_deployment_status_replicas_available - `{namespace="ai",deployment="open-webui-redis"}` == 1 (the redis pod rolls on labels) and `{namespace="ai",deployment="open-webui-pipelines"}` == 1 (must not have been disturbed).

```bash
P=$((20000+RANDOM%10000)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 4
for q in 'kube_pod_container_status_restarts_total{namespace="ai",pod="open-webui-0",container="open-webui"}' \
         'kube_statefulset_status_replicas_ready{namespace="ai",statefulset="open-webui"}' \
         'kube_deployment_status_replicas_available{namespace="ai",deployment="open-webui-redis"}' \
         'kube_deployment_status_replicas_available{namespace="ai",deployment="open-webui-pipelines"}'; do
  curl -s -G localhost:$P/api/v1/query --data-urlencode "query=$q" | python3 -c "import sys,json;s=sys.stdin.read();r=json.loads(s)['data']['result'] if s.strip() else [];print('N',len(r),[x['value'][1] for x in r])"
done
kill $PF 2>/dev/null
echo "PIPE_CREATED was $PIPE_CREATED now $(kubectl get pod -n ai -l app.kubernetes.io/component=pipelines -o jsonpath='{.items[0].metadata.creationTimestamp}')"
```
- PASS: `N 1 ['0']`, then `N 1 ['1']` three times; the pipelines creationTimestamp is unchanged (1.3: its template does not change. A
  newer one means the render claim was wrong and must be reported, but it is not a rollback trigger).
- `N 0 []` is a FAIL (the instrument read nothing), never a pass: the parser prints the series count separately from the value. A dead
  port-forward prints `N 0 []` too, not a traceback (dry-run behaviour carried from the 0.14.0 plan, 2026-12-14).

**4.4 Logs clean, with a positive control.** Reads the WHOLE log of the current container (no `--since`; 4.3 guarantees 0 restarts, so
this is the container that ran the migrations).

```bash
kubectl logs -n ai open-webui-0 -c open-webui > /tmp/owui-post.log; wc -l < /tmp/owui-post.log
ERR=$(grep -i -c -e "error running migrations" -e "can't locate revision" -e "traceback" -e "noperm" /tmp/owui-post.log)
TS=$(awk 'tolower(p) ~ /could not fetch tool server spec/ && tolower($0) ~ /traceback/ {n++} {p=$0} END{print n+0}' /tmp/owui-post.log)
echo "ERR=$ERR TS=$TS NET=$((ERR-TS))"; [ -n "$BASELINE_ERR" ] && [ $((ERR-TS)) -le $((BASELINE_ERR-BASELINE_TS)) ] && echo "4.4a PASS" || echo "4.4a FAIL"
echo "UPG $(grep -i -c 'running upgrade' /tmp/owui-post.log)"                                                          # b
echo "PLUGIN_ERR $(grep -i -c -e 'error loading module' -e 'must be defined with async def' /tmp/owui-post.log)"      # c
echo "PLUGIN_LOADED $(grep -i -c 'loaded module: function_n8n_pipe_' /tmp/owui-post.log)"                            # d
```
- **a** PASS: `4.4a PASS` (NET <= baseline NET, 0 on 2026-12-20). FAIL: `4.4a FAIL`, which is also what it prints when the 2.4
  baselines are unset (another shell): then re-run the 2.4 log lines against `/tmp/owui-pre.log`, do not pass on it. TS is subtracted
  because each tool-list request re-fetches the two failing mcpo specs (log.exception at `utils/tools.py:2149`, v0.14.3), so one browser
  page load adds a traceback pair. TS pairs only a Traceback that directly follows that message; the connection-error variant
  (`log.error`, line 2146) has no traceback and is not subtracted.
- **b** PASS: >= 15 (one alembic `Running upgrade <from> -> <to>` INFO line per revision). FAIL: < 15. Can fail, measured: today's
  whole live log reads 0.
- **c** PASS: 0. FAIL: >= 1. These are the two strings v0.14.3 emits when a function fails to load (`utils/plugin.py` line 381
  `log.error(f'Error loading module: {function_id}: {e}')` and line 255 `'Methods must be defined with async def: ...'`, which is that
  `{e}`). Measured: today's log reads 0.
- **d** is the control that keeps c from passing vacuously. Functions load lazily on the first model listing (a UI login), so:
  - d >= 1 and c 0: PASS. plugin.py:363 prints `Loaded module` BEFORE the async check, so a failing load prints both d and c, and c
    decides.
  - d 0 and c 0: **NOT-RUN**, which is neither a pass nor a rollback trigger. Do operator check step 1 (sign in), then re-run the
    `kubectl logs` line and c/d.
  - c >= 1: FAIL. This is a function-content problem, not a schema one: the operator decides between fixing `n8n_pipe` in the admin UI
    (it is DB-stored) and section 5. Do NOT run section 5 automatically for a c-only failure while a, b and 4.2 pass.

Greps are case-insensitive because upstream mixes `Error`/`ERROR`. Alternatives use `-e`, not `-E 'a|b'`. Delete the `/tmp/owui-*.log`
files after the window.

**4.5 Redis: the app is writing to it after the label roll**
```bash
NEW_REDIS_POD=$(kubectl get pod -n ai -l app.kubernetes.io/component=open-webui-redis -o jsonpath='{.items[0].metadata.name}'); echo "old=$OLD_REDIS_POD new=$NEW_REDIS_POD"
kubectl exec -n ai deploy/open-webui-redis -- redis-cli set owui-plan-probe ok EX 60
kubectl exec -n ai deploy/open-webui-redis -- redis-cli get owui-plan-probe
kubectl exec -n ai deploy/open-webui-redis -- redis-cli --scan --pattern 'open-webui:*' | wc -l
```
- PASS: `new` differs from `old` (the chart's label change rolled it, 1.3); `OK`; `ok`; >= 1 `open-webui:*` key at least 5 min after app
  start.
- FAIL: 0 `open-webui:*` keys (the app is not talking to redis; a bare PONG would not reveal that). `new` equal to `old` is not a
  failure of the app, but it means the label claim in 1.3 was wrong: report it. A redis-only failure has no DB impact: see 5.0.

**4.6 Real path through the public edge, and Ollama reachability**
```bash
H=$(kubectl get httproute -n ai open-webui -o jsonpath='{.spec.hostnames[0]}')
curl -s -o /dev/null -w '%{http_code}\n' "https://$H/health"
curl -s "https://$H/api/config" | python3 -c "
import sys,json; d=json.load(sys.stdin)
print('VERSION', d.get('version')); print('AUTH', d['features']['auth']); print('OAUTH', sorted(d.get('oauth',{}).get('providers',{}).keys()))"
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "
import urllib.request,json,os
u=os.environ['OLLAMA_BASE_URLS'].split(';')[0].rstrip('/')
print('OLLAMA_MODELS', sorted(m['name'] for m in json.load(urllib.request.urlopen(u+'/api/tags',timeout=10))['models']))"
```
- PASS: `200`; `VERSION 0.14.3 / AUTH True / OAUTH []`; `OLLAMA_MODELS` equals `/tmp/owui-ollama-base.txt`.
- FAIL: a 5xx from Envoy (backend down); `VERSION 0.13.5` (stale pod behind the route); non-JSON `/api/config` (app broken); `AUTH False`
  (authentication disabled on a public-edge app: roll back now); a non-empty OAUTH list; a connection error to Ollama. Host-side Ollama
  drift where 2.7 already differed is recorded, not a failure. Can fail, measured 2026-12-20: today the same block prints
  `VERSION 0.13.5`.

**4.7 Operator / Chrome check** (attended; the operator does it in Chrome):
1. **Sign in.** Expect the sign-in page, not a surviving session (0.14.2). Signing in with the admin account must land on the chat
   view, and a reload must stay signed in. FAIL: a sign-in that returns to the login page, or a reload that signs you out. That is the
   session-binding / forwarded-scheme failure from 1.4, there is no GitOps fix inside the window, so run section 5.
2. Open an existing chat; its history must render (revision 6/7 touched `chat`).
3. Send one short prompt to an Ollama model; it must stream a reply.
4. Select the `n8n_pipe` model and send one prompt; it must answer. Then re-run 4.4 c/d.
5. Read Aloud on one reply (TTS through phonon-tts); audio must play.

Steps 2-5 failing with 4.1-4.6 green: record and let the operator decide (fix-forward in the admin UI or section 5). Step 1 failing is a
rollback.

## 5. Rollback

**5.0 Decision rule**
- 4.2 shows `ALEMBIC 5e7a2c9d4b13` (no migration ran): 5.3 alone is a complete rollback (skip 5.1-5.2).
- Any other failure: the schema has moved forward and the DB restore (5.1-5.2) is **required** before v0.13.5 can start.
- Redis-only symptom (4.5 FAIL, 4.1-4.4 PASS): redis holds nothing durable and its image did not change (labels only), so a redis
  failure is not this plan's redis change. Read `kubectl logs -n ai deploy/open-webui-redis` and the pod events. If redis itself is
  healthy (probe `OK`/`ok`) but the app writes no `open-webui:*` keys after 10 min, treat it as an app failure and run the full section 5.
  If redis is the broken side, stop and report: no DB restore, and no redis change is in scope here.

**The rollback keeps chart 19.3.0** and moves only `image.tag` back to v0.13.5 (1.3: identical objects apart from labels). Source-controller
already holds the 19.3.0 artifact (3.4 printed it), so nothing has to be downloaded from helm.openwebui.com. This replaces the 0.14.0
plan's chart revert, which its review blocked because 18.5.0 was served 0-byte on 2026-12-14. Chats written between the 3.2 copy and the
restore are lost (typically minutes): tell the users.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/ai/open-webui/app/helmrelease.yaml

# 5.1 stop Flux re-applying v0.14.3 and release the RWO volume (direct actions sanctioned by the DB-restore procedure)
flux suspend helmrelease -n ai open-webui
kubectl scale sts -n ai open-webui --replicas=0
kubectl wait -n ai pod/open-webui-0 --for=delete --timeout=180s

# 5.2 restore through a throw-away pod mounting the PVC (open-webui-0 does NOT exist at replicas 0)
kubectl run -n ai owui-restore --restart=Never --image=ghcr.io/open-webui/open-webui:v0.13.5 \
  --overrides='{"apiVersion":"v1","spec":{"containers":[{"name":"owui-restore","image":"ghcr.io/open-webui/open-webui:v0.13.5","command":["sleep","3600"],"volumeMounts":[{"name":"d","mountPath":"/app/backend/data"}]}],"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"open-webui-20g"}}]}}'
kubectl wait -n ai pod/owui-restore --for=condition=Ready --timeout=300s
kubectl exec -n ai owui-restore -c owui-restore -- sha256sum /app/backend/data/webui.db.pre-0.14.3
#   PASS: equals PRE_SHA from 3.2. Different = the copy changed: STOP and use the Last resort below.
kubectl exec -n ai owui-restore -c owui-restore -- python3 -c "
import sqlite3, os, shutil, time
src='/app/backend/data/webui.db.pre-0.14.3'; dst='/app/backend/data/webui.db'
shutil.copy2(dst, dst+'.failed-0.14.3.'+time.strftime('%Y%m%d_%H%M%S'))   # keep the migrated DB for diagnosis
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

# 5.3 image back to v0.13.5, chart STAYS 19.3.0, retries 0 for the rollback roll (dry-tested 2026-12-20, both start states:
#     after 3.3 only -> diff 120c120 (tag) ; after 3.5 too -> diff 25c25 (retries 1->0) + 120c120 (tag))
sed -i '' -e 's/^      tag: v0\.14\.3$/      tag: v0.13.5/' -e '/^  upgrade:$/,/^  uninstall:$/s/^      retries: 1$/      retries: 0/' "$F"
yq '.spec.chart.spec.version, .spec.values.image.tag, .spec.upgrade.remediation.retries' "$F"   # expect 19.3.0 / v0.13.5 / 0
MSG=$(mktemp /tmp/owui-revert.XXXXXX); printf 'revert(open-webui): image back to v0.13.5 on chart 19.3.0 (plan open-webui-0.14.3 rollback, DB restored from webui.db.pre-0.14.3)\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD\n' > "$MSG"
git commit --only "$F" -F "$MSG"; git log -1 --format=%s; git show --stat HEAD; git push; rm -f "$MSG"
REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
flux resume helmrelease -n ai open-webui        # the upgrade restores replicas 1 on v0.13.5 under chart 19.3.0
```

**5.4 Confirm the cluster is back** (then a last commit restoring `retries: 1` exactly as 3.5, message `chore(open-webui): restore
upgrade remediation retries after rollback`).
- 4.1: expect `"version":"0.13.5"`, imageID equal to `OLD_IMAGEID` from 2.4, chart label `open-webui-19.3.0` (expected: the chart stays).
- Snapshot: `kubectl exec -i -n ai open-webui-0 -c open-webui -- python3 - < /tmp/owui-snap.py`. Expect `ALEMBIC 5e7a2c9d4b13`,
  `CHAT_COLS ['tasks']`, `NEW_TABLES []`, `AUTH_HAS_ACTIVE 1`, `AUTH_DIGEST` and COUNT lines equal to `/tmp/owui-pre-snap.txt` (chats
  may differ only by the lost window). FAIL: any 0.14 table present, meaning the wrong file was restored.
- 4.3, and 4.4a/b (`UPG` is then expected to be 0); `kubectl get sts,deploy,pod -n ai | grep open-webui` shows 1/1 on all three.
- 4.6: expect `VERSION 0.13.5 / AUTH True`.

**Last resort** (the pre-0.14.3 copy is missing or fails its sha/integrity): restore volume `open-webui-20g` from the 2.2 Longhorn backup
per `docs/sops/backup.md` "Restore from Backup" (loses up to ~24 h of chats). `webui.db.pre-0.13.0` on the same volume is a 0.13.0-head
copy and is NOT a valid restore for v0.13.5 (different alembic head). Do not use it.

**Helm wedged `pending-upgrade`:** follow the application-update SOP. `helm rollback` restores the manifest only, never the DB, so 5.1-5.2
still apply. With `maxHistory: 1` the previous revision may be pruned anyway; prefer the 5.3 commit path.

**5.5 Optional, outside the window: chart back to 18.5.0.** Not needed for a working v0.13.5 (1.3). If wanted, first gate it:
`curl -sL -m 60 https://helm.openwebui.com/open-webui-18.5.0.tgz | shasum -a 256` must print
`20f797d3daa89081aa96a8aea7bdf893029d6ec121e5b0af9d6c33a0e3385d53` (the index digest; measured 2026-12-20, 204231 bytes). Then change the
version line in its own commit. On any other hash, leave 19.3.0 in place.

**Cleanup after success (not a rollback):** keep `webui.db.pre-0.14.3` for 7 days, then
`kubectl exec -n ai open-webui-0 -c open-webui -- rm /app/backend/data/webui.db.pre-0.14.3`. The older `webui.db.pre-0.12.3*`,
`webui.db.pre-0.13.0*` and `webui.db.bak-mlx-migration-20260904214756` (85 MB each) have no restore value left. The operator may remove
them in the same sitting.

## 6. Interference notes

- **Biggest gotcha: the 15 migrations are forward-only (revision 9 irreversible, revision 10 rebuilds `auth`).** Take the 3.2 copy
  BEFORE the commit and keep `retries: 0` for the attempt. With `retries: 1`, Helm would auto-roll the manifest back to v0.13.5 against
  a migrated DB, and v0.13.5 would crash-loop on "Can't locate revision".
- **Never merge #695 or #708**, and never touch #675 (1.6).
- **Redis boundary.** This plan does not edit the redis line; `redis-fleet-8.12.2` (sat-attended:2027-01-16) owns it via leg 9 and owns
  F-e8a41b1b / F-e3f8b7d8. Either order works: the premise `redis-image-known` accepts 8.12.0 or 8.12.2. Its leg-9 rule still names
  `open-webui-0.14.0` (it runs when that plan is superseded or unslotted), which is the intended outcome once 0.14.0 is marked
  superseded.
- **Restarts:** the app pod and the redis pod once each. Streaming sessions drop for about a minute. **All users must sign in again
  once** (0.14.2). No in-cluster consumer is affected. LB IP 192.168.55.28 unchanged.
- **Scheduling:** HUMAN-GATED (`capability_change: true`). An attended slot is needed for the 4.7 sign-in check, which is a rollback
  gate. 50 minutes. Already taken: sat-attended:2026-12-26 (kube-prometheus-stack, exclusive), sun-attended:2026-12-27
  (longhorn-priority-class-critical, exclusive). Slot load as recorded on 2026-12-20 in the redis-fleet-8.12.2 window note: 01-02
  142/180, 01-03 180/240, 01-09 150/180, 01-10 165/240. **Candidates: sun-attended:2027-01-03 (60 min free) or sun-attended:2027-01-10
  (75 min free; flux-fleet-0.65.0 and helm-drift-detection there are run-order notes, not conflicts: run this plan before or after
  them, never during).** Not 01-16 (redis-fleet-8.12.2, a declared conflict).
- **Reciprocity owed** (validate checks refs, not reciprocity): the plans that name `open-webui-0.14.0` in `conflicts_with`
  (envoy-gateway-1.10.1, etcd-timeouts-5000-500, flux-oci-chart-sources, flux-reconciler-impersonation, longhorn-1.13.0,
  longhorn-priority-class-critical, phonon-tts-0.9.0, redis-fleet-8.12.2, talos-linux-1.14.6) should rename the ref to
  `open-webui-0.14.3` at their next amendment. talos-hardware-watchdog and cilium-1.20.6 are new on this side.
- **Chart source:** helm.openwebui.com republished its whole index on 2026-12-19T12:14Z (every entry carries that `created`) and lists
  hundreds of `-dev` charts. The exact pin is unaffected, but the 2.6 CHART_GATE must pass on the night.
- **Repo correction noticed (not applied, pre-existing):** the rendered `OPENAI_API_BASE_URL` env points at
  `open-webui-pipelines.ai.svc.example.com` because `values.clusterDomain` is the chart placeholder `example.com`. The PersistentConfig
  DB list (`openai.api_base_urls`) carries the correct `.svc.cluster.local` URL and wins, so it is harmless today but wrong on a fresh PVC.
