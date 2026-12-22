---
plan_id: scan-inbox-validator-3.6.1
component: scan-inbox-validator       # coverage group `scan-inbox-validator-3.6.1`; this plan is the WHOLE image
                                      # fleet: paperless-ngx (HelmRelease) + scan-inbox-validator (Deployment),
                                      # which coverage.py already marks lockstep (lanes.PLAN paperless-ngx,
                                      # lockstep_image ghcr.io/paperless-ngx/paperless-ngx). Supersedes nothing:
                                      # the predecessor paperless-ngx-fleet-3.5.0 is status executed.
pr: 727                               # Renovate PR #727, retitled by Renovate to 3.5.1 -> 3.6.2 (both files; head
                                      # 67fe6075, checks all green 2026-12-18). DO NOT MERGE it: it lacks the
                                      # temporary startup-probe/timeout raise (1.2). Step 3.3 commits the full change
                                      # directly; #727 then closes as a no-op (see 1.5).
kind: image
current: "3.5.1"                      # live 2026-12-18 (re-plan): HelmRelease values.image.tag, both pods' imageID
                                      # sha256:8508853b8a0f8394074260957d0be186c8c64f346973b24a7583de4580f306b9
target: "3.6.2"                       # RE-PLANNED 2026-12-18 from 3.6.1 (plan-refine: target-drift 3.6.1->3.6.2,
                                      # channel-unresolved). GitHub release v3.6.2 = "Latest", isPrerelease=false,
                                      # published 2026-12-17T06:55Z; GHCR 3.6.2 -> HTTP 200, index digest
                                      # sha256:c73251886e7a45378371a3995a8dd29868e2e0473b02caf8c1da40f24df52628;
                                      # 3.6.3 and 3.7.0 -> 404 (2026-12-18). plan_id/filename keep "3.6.1" on purpose.
update_type: minor
risk: medium                          # the DB migration is additive and the rollback is a manifest change, but the
                                      # forced full search-index rebuild at start sits on the edge of the stock 150 s
                                      # startup budget (1.2) and is the most likely way this roll fails.
est_duration_min: 55                  # pre-checks+baselines 8, dump gate 5, edit/commit 5, roll incl. ~1 GB pull and
                                      # index rebuild ~6, verification 20 (one 10-min mail cycle + one end-to-end
                                      # scan), probe/timeout restore commit + no-op roll 6, slack 5.
                                      # Rollback (not included): R1 ~15 min, R2 ~25 min.
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/paperless-ngx                 # image tag + TEMPORARY spec.timeout 15m and probes.startup failureThreshold 90
    - deployment/paperless-ngx                  # Recreate roll x2 (bump, then probe restore); migration 0031 + index rebuild on the first
    - deployment/scan-inbox-validator           # same image, same commit (SOP: never let the tags diverge)
    - pvc/paperless-db-data                     # migration documents.0031: 2 CREATE TABLE + 1 constraint, nothing altered
    - pvc/paperless-data                        # data/index/ is WIPED and rebuilt (tantivy SCHEMA_VERSION 4 -> 5)
    - pvc/paperless-ngx-inbox                   # verification drops one generated PDF through inbox -> consume
    - pvc/paperless-ngx-consume
    - deployment/paperless-redis                # NOT restarted; Django cache entries become HMAC-signed (#14950);
                                                # rollback R1 deletes the `:1:*` cache keys only
  shared: [monitoring, paperless-api-consumers]  # monitoring: section 4 CONTROL lines read Prometheus/Alertmanager.
                                                # paperless-api-consumers: openclaw (ns ai), arag-web (ns office), mcpo
                                                # call the API; down ~2-8 min during each roll, not restarted.
depends_on: []
conflicts_with:
  - flux-oci-chart-sources    # (a) stage 3 edits this same helmrelease.yaml / helmrelease/paperless-ngx (chartRef move); its paperless gate asserts NO-ROLL (pod name + creationTimestamp identical), which this plan's two rolls make unjudgeable
  - redis-fleet-8.12.2        # (c) its CONSUMERS_UNCHANGED gate snapshots deployment/paperless-ngx restarts/pod identity and pings celery through paperless-redis; this plan rolls paperless-ngx twice and its rollback edits paperless-redis keys
exclusive: false
security_ref: F-9a2cba5f                      # security finding on 3.5.1 whose remedy is "newer upstream tag"; detail stays
                                              # in the DB. This plan makes NO claim that 3.6.2 clears it -- re-read the
                                              # security sweep after execution. (The dispatch brief said "Security
                                              # evidence: none"; finding list --grep paperless shows this row.)
capability_change: true                       # new user-facing features: OCR Templates (#14507, new models/API/UI),
                                              # in-app "What's new" (#14835), private-tags UX (#14870), opt-in
                                              # PAPERLESS_COOKIE_SECURE (#14886). Not a same-behaviour bump.
rollback_class: git-revert                    # a manifest change back to 3.5.1 is a working rollback: 0031 only ADDS two
                                              # tables 3.5.1 never reads; 3.5.1 rebuilds its own index (schema 5 != 4) under
                                              # the still-raised startup budget; signed cache keys are deleted. Procedure in
                                              # section 5 (R1), not a bare `git revert`. The in-window dump (3.1) backs R2.
finding_refs: [F-6b6c515a, F-b40c9350, F-9a2cba5f]  # policy-cli finding list --grep paperless / --grep scan-inbox
                                              # (2026-12-16): version findings for paperless-ngx and scan-inbox-validator
                                              # (re-checked 2026-12-18: titled -> 3.6.1; 3.6.2 is the stable head) + the
                                              # security finding above.
review: needs-fix@2026-12-18   # plan-reviewer 2026-12-18 (sweep d14e846f) on the 3.6.2 re-plan: 3 blocking — (1) gate 4.7 always FAILs: 4.5's bogus.invalid Host probe writes the DisallowedHost/Traceback lines 4.7 greps for (run 4.7 first, --since-time=<Ready>, baseline the mail-login tracebacks, anchor '\\(1366,'); (2) missing conflicts talos-linux-1.14.6, etcd-timeouts-5000-500, longhorn-1.13.0, longhorn-priority-class-critical, helm-drift-detection, flux-reconciler-impersonation; (3) R2 can leave paperless-ngx at 0 replicas: explicit scale --replicas=1 + readyReplicas gate after resume. Needs a planner pass.
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/paperless.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-16"                       # re-planned in place 2026-12-18 for target 3.6.2 (sweep d14e846f)
premises:
  - id: hr-on-current-tag
    why: The plan bumps 3.5.1. If the HelmRelease already moved (PR 727 merged), 0031 and the index rebuild already happened and this plan is stale.
    run: kubectl get helmrelease paperless-ngx -n office -o jsonpath='{.spec.values.image.tag}'
    expect_exact: "3.5.1"
  - id: validator-on-current-tag
    why: The validator moves in the same commit; a different live tag means someone bumped one half already.
    run: kubectl get deploy scan-inbox-validator -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/paperless-ngx/paperless-ngx:3.5.1"
  - id: main-hr-anchor
    why: Step 3.2's sed matches exactly one quoted 3.5.1 tag line in helmrelease.yaml.
    run: git show origin/main:kubernetes/apps/office/paperless-ngx/app/helmrelease.yaml | grep -c -e '^      tag. "3.5.1"$'
    expect_exact: "1"
  - id: main-validator-anchor
    why: Step 3.2's second sed anchor.
    run: git show origin/main:kubernetes/apps/office/paperless-ngx/app/validator-deployment.yaml | grep -c -F -e 'paperless-ngx:3.5.1'
    expect_exact: "1"
  - id: no-temporary-block-yet
    why: Step 3.2 inserts spec.timeout and values.probes; the python refuses if either exists, and step 3.6 removes exactly what 3.2 added.
    run: git show origin/main:kubernetes/apps/office/paperless-ngx/app/helmrelease.yaml | grep -c -e '^  timeout.' -e '^    probes.$'
    expect_exact: "0"
  - id: allowed-hosts-present
    why: 3.6.x keeps the 3.5.x ALLOWED_HOSTS narrowing; the Service-name consumers only work because this var is set.
    run: git show origin/main:kubernetes/apps/office/paperless-ngx/app/helmrelease.yaml | grep -c -e '^      PAPERLESS_ALLOWED_HOSTS. '
    expect_exact: "1"
  - id: app-ready
    why: Baselines and the dump need a healthy 3.5.1 app, DB and validator.
    run: kubectl get deploy paperless-ngx paperless-db scan-inbox-validator -n office -o jsonpath='{.items[*].status.readyReplicas}'
    expect_exact: "1 1 1"
  - id: app-strategy-recreate
    why: Single replica on RWO longhorn-static paperless-data; RollingUpdate would Multi-Attach-deadlock the roll.
    run: kubectl get deploy paperless-ngx -n office -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: startup-probe-stock
    why: Section 1.2 sizes the temporary raise against the stock tcpSocket 8000 startupProbe of 30 x 5 s; a different live probe changes the budget maths.
    run: kubectl get deploy paperless-ngx -n office -o jsonpath='{.spec.template.spec.containers[0].startupProbe.tcpSocket.port} {.spec.template.spec.containers[0].startupProbe.failureThreshold} {.spec.template.spec.containers[0].startupProbe.periodSeconds}'
    expect_exact: "8000 30 5"
  - id: nightly-dump-has-succeeded
    why: Second, independent restore source behind the in-window dump. Freshness (under 26h) is checked in pre-check 2.2.
    run: kubectl get cronjob db-dump-paperless-db -n office -o jsonpath='{.status.lastSuccessfulTime}'
    expect_matches: '^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$'
needs_replan: "channel-unresolved: channel-unresolved: coverage could not confirm 3.6.3 is the stable-channel head"
needs_replan_since: "2026-12-22"
---

# paperless-ngx 3.5.1 -> 3.6.2 (app + scan-inbox-validator, one image fleet)

## 1. Summary & why held

**What changes.** `ghcr.io/paperless-ngx/paperless-ngx` 3.5.1 -> 3.6.2 on both
consumers of the image in `office`: the `paperless-ngx` HelmRelease
(`values.image.tag`) and `deployment/scan-inbox-validator`
(`validator-deployment.yaml`). Plus, for the duration of the roll only, a
raised startup budget (`spec.timeout: 15m`, `probes.startup.spec.failureThreshold: 90`)
that step 3.6 removes again.

### 1.0 Does the validator share DB/index with paperless? Must both move together? (brief question)
- **It shares nothing stateful.** `validator-deployment.yaml` runs
  `python3 /scripts/validator.py` from the paperless image only for python3 +
  pikepdf; the script (`validator-configmap.yaml`) imports `logging, os, shutil,
  time, uuid, pikepdf` and calls only `pikepdf.open()`. Its only volumes are the
  `scan-inbox-validator` ConfigMap and the CIFS PVCs `paperless-ngx-inbox` /
  `paperless-ngx-consume`. No DB credentials, no Redis URL, no `paperless-data`
  mount -> it never sees migration 0031, the search index or the cache change.
  Live in the validator today: pikepdf `10.13.0.post1`, Python `3.14.10`;
  3.6.2's `pyproject.toml` pins `pikepdf>=10.13` (now a direct dependency).
- **So lockstep is a house rule, not a technical coupling.** `docs/sops/paperless.md`
  says never let the two tags diverge (one image to pull, scan and reason about);
  coverage.py enforces the same (`lockstep_with`). Both move in ONE commit here.
  The validator half alone would be a trivial bump; the paperless half is what
  carries the risk.
- **No existing plan covers 3.6.x.** `paperless-ngx-fleet-3.5.0` is `status:
  executed` (3.5.1 live since 2026-12-01, Renovate #554) and its own status line
  says "successor 3.5.1 -> 3.6.0 needs a fresh plan". This is that plan, drafted
  at 3.6.1 and re-planned in place to 3.6.2 on 2026-12-18 (section 1.6).
  Nothing to fold in; `depends_on: []`.

### 1.1 Why held (coverage.py G3) -- and what it actually means here
Two structural signals in the v3.5.1...v3.6.2 diff:

**(a) `src/documents/migrations/0031_ocrtemplate_ocrtemplatezone.py`** (OCR
Templates, #14507). Read at tag v3.6.2: depends on `0030_note_format`; operations
are two `CreateModel` (`OcrTemplate`, `OcrTemplateZone`, FKs to user, document,
custom field) and one `AddConstraint` on the new zone table. **No AlterField,
RemoveField or data migration on any existing table.** Purely additive, and
Django-reversible (`migrate documents 0030_note_format` drops the two tables).
Live head today: `documents.0030_note_format` (so exactly 0031 runs).
3.5.1 has no model for those tables, so it ignores them if we go back.

**(b) `src/documents/search/_schema.py`: `SCHEMA_VERSION` 4 -> 5** (tantivy
0.26 -> 0.27, #14989). Upstream comment at v3.6.2:
> `# v5 - tantivy 0.27 replaced its Snowball English stemmer, so stored terms such as "univers" (now "universiti") no longer match what a query stems to.`

`_settings_mismatch()` compares `.index_settings.json` `schema_version` with
`SCHEMA_VERSION`; on mismatch the s6 service `init-search-index` runs
`manage.py document_index reindex --if-needed`, which wipes `data/index/` and
rebuilds it from every document **before `svc-webserver` binds port 8000**
(SOP §6a.4). Live index today: `{"schema_version": 4, "language": "de", ...}`,
12 MB, **1274 documents** (= DB `documents_document` with `deleted_at IS NULL`;
1275 rows incl. 1 trashed).

The AI vector store is untouched: `src/paperless_ai/vector_store.py` keeps
`SCHEMA_VERSION = 2`, `VEC0_CHUNK_SIZE = 32`, `DB_PAGE_SIZE = 65536` in both tags
-> **no re-embed**.

### 1.2 The real risk: the index rebuild vs the startup probe
SOP §6a.4 (measured 2026-09-26): a schema-bump rebuild of 977 documents took the
roll to `READY_AFTER` 115 s; stock startupProbe budget is 150 s (`tcpSocket 8000`,
`failureThreshold 30` x `periodSeconds 5`, premise `startup-probe-stock`), and the
SOP states that a library ~30% larger would exceed it and the threshold must be
raised for the roll. We are at 1274 indexed documents (977 x 1.30 = 1270), on a
new tantivy major-ish version. A startup-probe kill mid-rebuild leaves the
`.rebuilding` marker, so every restart starts the rebuild from zero: a crashloop,
not a slow start.

Second budget: the HelmRelease has no `spec.timeout` (live: empty -> Flux default
5m) and `upgrade.remediation.retries: 1`, so a roll slower than 5 min would be
"failed", retried, then auto-rolled-back by helm-controller to the previous
release (3.5.1 **with the stock probe**), which would itself rebuild (schema 5 !=
4) under 150 s. Hence both temporary values:

- `probes.startup.spec.failureThreshold: 90` -> 450 s. Verified with
  `helm template` of chart `gabe565/paperless-ngx 0.24.1` (bjw-s common 1.5.1) on
  the live values: renders `startupProbe: failureThreshold: 90, periodSeconds: 5,
  tcpSocket` (partial `spec` merges with the library defaults).
- `spec.timeout: 15m`.

Both are removed in step 3.6 once the index is rebuilt (that restore is a no-op
restart: the index is already v5). For scale: the last no-op start (3.5.1 roll,
2026-12-01) went container-start 23:31:34Z -> Ready 23:32:11Z = **37 s**.

### 1.3 Other changes that touch our setup (no manifest action)
- **Signed Redis cache entries** (#14950): 3.6.x installs
  `paperless.cache.SignedRedisSerializer` for both Django caches. On read, an old
  unsigned entry is logged as `Ignoring cache entry with an invalid signature`
  and treated as a miss (code at v3.6.2, `src/paperless/cache.py`) -- expected
  noise after the roll, NOT a failure string. Sessions use `cached_db`, so the
  DB copy survives a cache miss. Upstream warns users may be logged out once.
  The reverse is the rollback hazard: 3.5.1's default pickle serializer would try
  to unpickle a signed entry, so R1 deletes the `:1:*` keys (Django key format
  `<prefix>:<version>:<key>`, `PAPERLESS_REDIS_PREFIX` unset). Live today:
  paperless-redis db0 has 13 keys, **0** matching `:1:*` (all celery-task-meta /
  broker keys, which R1 does not touch).
- **ALLOWED_HOSTS** (#14846): `_get_allowed_hosts()` now appends `localhost`,
  `127.0.0.1`, `[::1]` when the list is not `*`. Our
  `PAPERLESS_ALLOWED_HOSTS: ".svc.cluster.local,.svc,paperless-ngx"` (+ the
  PAPERLESS_URL host) is unchanged in meaning. Measured now on 3.5.1: the three
  Service-name Hosts `200`, `bogus.invalid` `400`.
- **Consume folder filename reuse** (#14991) and NUL-char stripping (#15056):
  both on the path the validator feeds; 4.8 exercises it.
- **Classifier pickle**: #14896 refactors the HMAC signing into
  `paperless.signed_pickle` with the same SHA-256/SECRET_KEY scheme -- no retrain
  expected; a mismatch would only log `ClassifierModelCorruptError` and retrain
  on the next scheduled run (4.7 greps for it).
- 3.6.1 bumped Django 5.2.18 -> 5.2.20 and filelock for upstream security fixes
  (#15060); 3.6.2 keeps both pins (`django~=5.2.20`, `filelock>=4.3.3,<4.4`),
  `tantivy~=0.27.0` and `pikepdf>=10.13`; ocrmypdf stays `>=17.12,<17.13`.

### 1.4 Measured on our data (read-only, 2026-12-16)
- DB `paperless` (MariaDB, `paperless-db` image `mariadb:13.1.2`): 75 tables,
  all `utf8mb4_general_ci`; head `0030_note_format`; documents 1275 (max id 1511),
  1274 not trashed.
- Backups: CronJob `office/db-dump-paperless-db` last success 2026-12-15T21:54Z;
  Longhorn `paperless-db-data` / `paperless-data` backed up 2026-12-15T23:06Z, healthy.
- **Re-measured 2026-12-18 (re-plan):** head `0030_note_format`, maxdoc 1511,
  live 1274, tables 75; index `INDEX_SCHEMA 4 / INDEX_DOCS 1274 / REBUILD_MARKER
  False`; paperless-redis `:1:*` keys 0; dump CronJob last success
  2026-12-17T21:54Z; Longhorn backups 2026-12-17T23:04Z / 23:03Z, both healthy;
  startupProbe `8000 30 5`, strategy `Recreate`, HelmRelease Ready, no
  `spec.timeout`. Every baseline number used in sections 2-4 is unchanged.
- Consumers green on 3.5.1: openclaw `paperless search ARAG` -> 10 hits;
  arag-web in-pod GET `/documents/?page_size=1` -> `200`.

### 1.5 Renovate PR #727
#727 edits the same two lines but not the temporary budget (1.2). **Do not
merge it**; step 3.3 commits the complete change and #727 becomes a no-op.
Renovate has since retargeted it to `3.5.1 -> 3.6.2` (head `67fe6075`); on
2026-12-18 its checks are all green (`Flate Render Gate`, both `Flux Local Diff`
jobs) -- the earlier red render gate (ai/oc8, ai/open-webui, unrelated to
paperless) no longer applies. Green CI does not make it mergeable here: the
hold is the schema/index change (1.1), not CI.

### 1.6 Re-plan delta 3.6.1 -> 3.6.2 (2026-12-18)
v3.6.2 (published 2026-12-17) is a bug-fix release: 14 app changes, all
`Fix:`/`Tweak:`/`Performance:` (workflow filters, notes prefetch, OCR-zone date
field, name-uniqueness on update, `view_note` permission, saved-view display
field validation, archive email mime type, version page count in the index,
UI navigation). Read against the tags (GitHub compare v3.6.1...v3.6.2, 33
commits):
- **No new migration**: `src/documents/migrations` tops out at
  `0031_ocrtemplate_ocrtemplatezone.py` in both tags, and that file's blob is
  byte-identical (`4f2ed61e`); `paperless_mail` (0004) and `paperless` (0018)
  heads unchanged. Section 1.1(a) holds as written.
- **Search schema unchanged from 3.6.1**: `SCHEMA_VERSION: Final[int] = 5` in
  `src/documents/search/_schema.py` at both tags, so the 4 -> 5 rebuild in 1.1(b)
  still happens exactly once, on this roll. AI vector store unchanged (2 / 32 /
  65536).
- **One change on the rebuild path** (#15071): `_build_tantivy_doc` now reads
  `latest_version(document).page_count`. `latest_version()` uses the prefetched
  `versions` cache when present and otherwise issues a query; the `document_index
  reindex` command (unchanged between tags) prefetches `versions`, so the full
  rebuild gets no extra per-document query and the 1.2 timing model stands.
- **Behaviour changes worth knowing, none needing a manifest change**: workflow
  actions now iterate `workflow.actions.all()` instead of
  `order_by("order","pk")` (#15087 performance refactor). Execution order is
  unchanged: `get_workflows_for_trigger()` in `src/documents/workflows/utils.py`
  (v3.6.2) prefetches `actions` with `order_by("order", "pk")`, and
  `WorkflowAction.Meta` has no ordering of its own; versioned-document filenames now use
  `_v{version_index + 1}` (#15081 "clearer version numbering" -- affects only
  documents that have uploaded versions, and only on their next rename).
  4.8 exercises a fresh consume through workflows.
- `pyproject.toml` diff is the version string only; no dependency moved.
- Cache (`src/paperless/cache.py`), settings (ALLOWED_HOSTS) and the Docker/s6
  tree are not in the diff (`src/paperless/` changed only `version.py`), so 1.3
  holds as written.

Net: the 3.6.1 analysis, risk and steps carry over unchanged except the tag
string and the expected digest (4.1).

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Abort the plan on any failure.

**2.1 Premises + no in-flight work**
```bash
.venv/bin/python3 runbooks/plan-premises.py scan-inbox-validator-3.6.1 --require-premises
flux get kustomizations -n office | awk 'NR==1 || /paperless/'
flux get helmreleases -n office | awk 'NR==1 || /paperless/'
gh pr view 727 --json state -q .state        # OPEN is fine; MERGED -> STOP (premise hr-on-current-tag will also fail)
# Inbox and consume dirs empty (nothing mid-ingest). Expect "0 0":
kubectl exec -n office deploy/scan-inbox-validator -- python3 -c "import os;print(len([f for f in os.listdir('/inbox') if not f.startswith(('.','_'))]), len([f for f in os.listdir('/consume') if not f.startswith('.')]))"
```
If either count is non-zero, wait ~2 min and re-run (validator polls every 15 s,
consumer every 10 s). Do not start while a document is in flight.

**2.2 Target still the stable head + backup freshness**
```bash
gh release list -R paperless-ngx/paperless-ngx -L 3     # v3.6.2 "Latest"; a v3.6.3 / v3.7.x -> re-plan, do not run
kubectl get cronjob db-dump-paperless-db -n office -o jsonpath='{.status.lastSuccessfulTime}{"\n"}'
kubectl get volume paperless-db-data paperless-data -n storage -o custom-columns=NAME:.metadata.name,LAST:.status.lastBackupAt,ROB:.status.robustness
```
PASS: lastSuccessfulTime within 26 h; both volumes `healthy`.

**2.3 Baselines (the CONTENTS reference for section 4) -- save to a file**
```bash
mkdir -p ~/backups/paperless-db && chmod 0700 ~/backups/paperless-db
BASE=~/backups/paperless-db/pre-3.6.2-baseline.txt
kubectl exec -n office deploy/paperless-db -- sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N paperless -e "
SELECT \"head\", name FROM django_migrations WHERE app=\"documents\" ORDER BY id DESC LIMIT 1;
SELECT \"maxdoc\", MAX(id) FROM documents_document;
SELECT \"live\", COUNT(*) FROM documents_document WHERE deleted_at IS NULL;
SELECT \"tags\", COUNT(*) FROM documents_tag;
SELECT \"doctags_old\", COUNT(*) FROM documents_document_tags WHERE document_id <= (SELECT MAX(id) FROM documents_document);
SELECT \"corr\", COUNT(*) FROM documents_correspondent;
SELECT \"dtypes\", COUNT(*) FROM documents_documenttype;
SELECT \"mailrules\", COUNT(*) FROM paperless_mail_mailrule;
SELECT \"tokens\", COUNT(*) FROM authtoken_token;
SELECT \"tables\", COUNT(*) FROM information_schema.tables WHERE table_schema=\"paperless\";"' 2>/dev/null | tee "$BASE"
grep -c . "$BASE"   # must print 10 -- fewer means a query failed silently
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- python3 -c '
import json,os,tantivy
d="/usr/src/paperless/data/index"
ix=tantivy.Index.open(d); ix.reload()
print("INDEX_SCHEMA", json.load(open(d+"/.index_settings.json"))["schema_version"])
print("INDEX_DOCS", ix.searcher().num_docs)
print("REBUILD_MARKER", os.path.exists(d+"/.rebuilding"))' | tee -a "$BASE"
```
Expected today (2026-12-16): head `0030_note_format`, live 1274, tables 75,
`INDEX_SCHEMA 4`, `INDEX_DOCS 1274`, `REBUILD_MARKER False`. head other than
0030 or INDEX_SCHEMA other than 4 -> STOP (plan stale). The index read is
raw `tantivy.Index.open` (read-only); never call paperless's
`open_or_rebuild_index()` here -- on a mismatch it wipes the index.

**2.4 Host-header baseline**
```bash
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- python3 -c '
import urllib.request as u, urllib.error as e
for h in ("paperless-ngx.office.svc.cluster.local:8000","paperless-ngx.office.svc:8000","paperless-ngx:8000","bogus.invalid"):
    r=u.Request("http://127.0.0.1:8000/api/", headers={"Host": h})
    try: c=u.urlopen(r,timeout=10).status
    except e.HTTPError as x: c=x.code
    print(h,c)'
```
Measured 2026-12-16 on 3.5.1: three `200`, `bogus.invalid 400`.

**2.5 Consumer canaries (green BEFORE, or a later failure is not ours)**
```bash
OPOD=$(kubectl get pod -n ai -l app.kubernetes.io/name=openclaw -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n ai "$OPOD" -c app -- paperless search ARAG | grep -c '"id"'      # measured 10
kubectl exec -n office deploy/arag-web -- sh -c 'ruby -e "require %q(net/http); u=URI(ENV[%q(PAPERLESS_API_URL)]+%q(/documents/?page_size=1)); r=Net::HTTP::Get.new(u); r[%q(Authorization)]=%q(Token )+ENV[%q(PAPERLESS_API_KEY)]; puts Net::HTTP.start(u.host,u.port){|h| h.request(r)}.code"'   # measured 200
```
Write the openclaw count down: it is the full-text search baseline for 4.3.

## 3. Steps

**3.1 Logical dump -- the R2 floor (fail-closed; take it LAST before the commit)**

Same proven shape as the executed `paperless-ngx-fleet-3.5.0` §3.1.
```bash
set -euo pipefail
DUMP=~/backups/paperless-db/paperless-pre-3.6.2-$(date +%Y%m%d%H%M).sql
echo "$DUMP" > ~/backups/paperless-db/LATEST-pre-3.6.2   # section 5 reads the path from here
kubectl exec -n office deploy/paperless-db -- sh -c \
  'mariadb-dump --default-character-set=utf8mb4 --single-transaction --routines --events \
   --databases paperless --add-drop-database -uroot -p"$MARIADB_ROOT_PASSWORD"' > "$DUMP"
chmod 0600 "$DUMP"
tail -1 "$DUMP" | grep -q -- '-- Dump completed' || { echo "ABORT: no '-- Dump completed' trailer"; exit 1; }
T=$(grep -c 'CREATE TABLE' "$DUMP" || true); echo "CREATE TABLE=$T"
[ "$T" -ge 75 ] || { echo "ABORT: only $T CREATE TABLE (live schema has 75)"; exit 1; }
grep -qE '^CREATE TABLE `?documents_document`?[^a-zA-Z0-9_]' "$DUMP" || { echo "ABORT: no documents_document"; exit 1; }
S=$(wc -c < "$DUMP" | tr -d ' '); echo "bytes=$S"
[ "$S" -gt 20000000 ] || { echo "ABORT: $S bytes (schema is ~45 MB on disk)"; exit 1; }
FB(){ /usr/bin/python3 -c "import sys;print(sum(1 for l in open(sys.argv[1],'rb') if any(0xf0<=b<=0xf4 for b in l)))" "$1"; }
printf 'ascii\nemoji \xf0\x9f\x93\x84 here\n' > /tmp/ctl.txt
[ "$(FB /tmp/ctl.txt)" -eq 1 ] || { echo "ABORT: 4-byte checker broken (positive control)"; exit 1; }
[ "$(FB "$DUMP")" -gt 0 ] || { echo "ABORT: dump lost 4-byte content (live has emoji mail subjects)"; exit 1; }
echo "GATE PASSED -- $DUMP"
set +euo pipefail
```
Run it in a subshell or a dedicated terminal so `set -e` cannot kill the
executor's session. Any `ABORT` -> stop; nothing has changed yet.

**3.2 Edit (dry-tested 2026-12-16 on scratch copies of origin/main with BSD sed + /usr/bin/python3)**
```bash
cd "$(git rev-parse --show-toplevel)"
HR=kubernetes/apps/office/paperless-ngx/app/helmrelease.yaml
VAL=kubernetes/apps/office/paperless-ngx/app/validator-deployment.yaml
sed -i '' 's/^      tag: "3\.5\.1"$/      tag: "3.6.2"/' "$HR"
sed -i '' 's#image: ghcr.io/paperless-ngx/paperless-ngx:3\.5\.1$#image: ghcr.io/paperless-ngx/paperless-ngx:3.6.2#' "$VAL"
/usr/bin/python3 - "$HR" <<'EOF'
import sys
p=sys.argv[1]; s=open(p).read()
a1='spec:\n  interval: 30m\n'
a2='      pullPolicy: IfNotPresent\n    env:\n'
assert s.count(a1)==1 and s.count(a2)==1, "anchor not unique"
assert '\n  timeout:' not in s and '\n    probes:\n' not in s, "temporary block already present"
s=s.replace(a1, a1+'  timeout: 15m  # TEMPORARY (plan scan-inbox-validator-3.6.1): search-index rebuild roll; restored in step 3.6\n')
s=s.replace(a2, '      pullPolicy: IfNotPresent\n'
     '    # TEMPORARY (plan scan-inbox-validator-3.6.1): 3.6.x bumps the tantivy search\n'
     '    # SCHEMA_VERSION 4 -> 5, so s6 init-search-index rebuilds the whole index before\n'
     '    # the webserver binds 8000. Stock budget 30 x 5 s = 150 s; ~1275 docs is past the\n'
     '    # SOP 6a.4 measured limit. 90 x 5 s = 450 s for this roll; restored in step 3.6.\n'
     '    probes:\n'
     '      startup:\n'
     '        spec:\n'
     '          failureThreshold: 90\n'
     '    env:\n')
open(p,'w').write(s)
EOF
git diff --stat -- "$HR" "$VAL"     # expect: helmrelease +10/-1, validator +1/-1
```
Dry-run diff (scratch copy):
```
helmrelease.yaml   8a9    >   timeout: 15m  # TEMPORARY (plan scan-inbox-validator-3.6.1): ...
                   33c34  <       tag: "3.5.1"   >       tag: "3.6.2"
                   34a36,43  > (4 comment lines) probes: / startup: / spec: / failureThreshold: 90
validator          34c34  <           image: ghcr.io/paperless-ngx/paperless-ngx:3.5.1   >  ...:3.6.2
```
`helm template paperless-ngx <gabe565 paperless-ngx-0.24.1.tgz> -f <live values + these edits>`
renders `image: ghcr.io/paperless-ngx/paperless-ngx:3.6.2` and
`startupProbe: failureThreshold: 90 / periodSeconds: 5 / tcpSocket` (verified 2026-12-16).

Optional doc fix in the same commit (clears doc finding F-da5de40c, SOP still names 3.4.1):
```bash
sed -i '' 's/app image `3\.4\.1`/app image `3.6.2`/' docs/sops/paperless.md
```

**3.3 Validate, commit, push (shared worktree rules)**
```bash
kubeconform -summary -ignore-missing-schemas kubernetes/apps/office/paperless-ngx/app/
cat > /tmp/plx362-msg.txt <<'EOF'
feat(paperless): paperless-ngx 3.5.1 -> 3.6.2 (app + scan-inbox-validator)

Runs documents migration 0031 (OCR templates: two new tables, additive) and a
full tantivy search-index rebuild at start (SCHEMA_VERSION 4 -> 5, tantivy 0.27).
Temporarily raises the startup probe to 90 x 5 s and the HelmRelease timeout to
15m so the rebuild of ~1275 documents cannot be killed mid-way; both are
removed again after the roll. Plan: scan-inbox-validator-3.6.1.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only "$HR" "$VAL" -F /tmp/plx362-msg.txt      # add docs/sops/paperless.md if 3.2's optional fix was made
git log -1 --format=%s     # must be the subject above -- amend before push if not
git show --stat HEAD       # only the 2 (or 3) files above
git push
date -u +%Y-%m-%dT%H:%M:%SZ > /tmp/plx362-merged-at
```
No manual `flux reconcile` -- the webhook drives it (SOP application-update).
After the push, `gh pr view 727 --json state,files`: if still open with a diff,
close it with a comment pointing at this commit -- never merge it. Note the
commit SHA for section 5.

**3.4 Watch the roll** (Recreate: old pod terminates, new pod pulls ~1 GB, init
waits for db/redis, `init-migrations` applies 0031, `init-search-index` rebuilds,
then the webserver)
```bash
kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx -w   # Ctrl-C once 1/1 Running
kubectl logs -n office deploy/paperless-ngx -c paperless-ngx --since=15m | grep -i -E "apply|migrat|init-index|index|error|traceback" | head -40
kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx -o jsonpath='{range .items[0].status.conditions[*]}{.type}={.lastTransitionTime}{"\n"}{end}{.items[0].status.containerStatuses[0].state.running.startedAt}{"\n"}'
```
Expected: `Applying documents.0031_ocrtemplate_ocrtemplatezone... OK` and
`[init-index] Checking search index...` followed by the rebuild. Record
container-start -> Ready seconds (SOP §6a.4 measurement; compare with 37 s no-op).
If the pod restarts (`restartCount` > 0) during init: read
`kubectl logs --previous`; a startup-probe kill at 450 s means the rebuild is
much slower than modelled -> section 5. A `Traceback` in `init-migrations` -> section 5.

**3.5 Run section 4 now** (4.1-4.9 against this generation).

**3.6 Restore the stock startup budget (only after section 4 PASSED)**
```bash
cd "$(git rev-parse --show-toplevel)"
HR=kubernetes/apps/office/paperless-ngx/app/helmrelease.yaml
/usr/bin/python3 - "$HR" <<'EOF'
import sys,re
p=sys.argv[1]; s=open(p).read()
t='  timeout: 15m  # TEMPORARY (plan scan-inbox-validator-3.6.1): search-index rebuild roll; restored in step 3.6\n'
pat=re.compile(r'    # TEMPORARY \(plan scan-inbox-validator-3\.6\.1\):.*?\n    probes:\n      startup:\n        spec:\n          failureThreshold: 90\n', re.S)
assert s.count(t)==1 and len(pat.findall(s))==1, "temporary blocks not found exactly once"
open(p,'w').write(pat.sub('', s.replace(t,'')))
EOF
git diff -- "$HR"          # expect exactly -1 timeout line and -8 probe lines, nothing else
printf 'chore(paperless): restore stock startup probe and timeout after 3.6.2 index rebuild\n\nPlan: scan-inbox-validator-3.6.1 step 3.6.\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/plx362-msg2.txt
git commit --only "$HR" -F /tmp/plx362-msg2.txt && git log -1 --format=%s && git show --stat HEAD && git push
```
Dry-run 2026-12-16: applied to the 3.2 output, the result differs from origin/main
only in the `tag: "3.6.2"` line. This commit rolls the pod once more (pod-template
change); the index is already v5, so it is a no-op start. Gate:
```bash
kubectl get deploy paperless-ngx -n office -o jsonpath='{.spec.template.spec.containers[0].startupProbe.failureThreshold} {.status.readyReplicas}{"\n"}'
kubectl get helmrelease paperless-ngx -n office -o jsonpath='{.spec.timeout}|{.status.conditions[?(@.type=="Ready")].status}{"\n"}'
```
PASS: `30 1` and `|True` (timeout empty again). Then re-run 4.3 once: the index
must still read `INDEX_SCHEMA 5` with the same `INDEX_DOCS` (a second full rebuild
here would mean the sentinel is not being written -- report it).

## 4. Verification

**4.1 Both workloads on the new digest** (not the old generation)
```bash
kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID}{"\n"}{end}'
kubectl get pod -n office -l app.kubernetes.io/name=scan-inbox-validator -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID}{"\n"}{end}'
kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx -o jsonpath='{.items[0].status.containerStatuses[0].restartCount}{"\n"}'
```
PASS: both imageIDs end in `c73251886e7a45378371a3995a8dd29868e2e0473b02caf8c1da40f24df52628`
(today both end in `8508853b...`, so this fails if either roll did not happen);
restartCount `0` (a startup-probe kill mid-rebuild shows here as >= 1).

**4.2 Migration applied -- schema CONTENTS, not "pod Ready"**
```bash
kubectl exec -n office deploy/paperless-db -- sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N paperless -e "
SELECT name FROM django_migrations WHERE app=\"documents\" ORDER BY id DESC LIMIT 1;
SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=\"paperless\" AND table_name IN (\"documents_ocrtemplate\",\"documents_ocrtemplatezone\");
SELECT table_collation, COUNT(*) FROM information_schema.tables WHERE table_schema=\"paperless\" GROUP BY 1;"' 2>/dev/null
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- sh -c 'cd /usr/src/paperless/src && python3 manage.py showmigrations --plan' | grep -c '\[ \]'
```
PASS: `0031_ocrtemplate_ocrtemplatezone`; new tables `2` (was 0); one collation
row `utf8mb4_general_ci 77` (75 + 2; a wrong-charset table created by the
migration shows a second row -- SOP §6a.3, fix per the SOP); unapplied `0`.

**4.3 Search index rebuilt and complete -- CONTENTS ASSERTION**

CONTENTS ASSERTION: the wiped-and-rebuilt tantivy index is stamped v5, holds every
non-trashed document, and answers a real full-text query through the API path a
consumer uses.
```bash
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- python3 -c '
import json,os,tantivy
d="/usr/src/paperless/data/index"
ix=tantivy.Index.open(d); ix.reload()
print("INDEX_SCHEMA", json.load(open(d+"/.index_settings.json"))["schema_version"])
print("INDEX_DOCS", ix.searcher().num_docs)
print("REBUILD_MARKER", os.path.exists(d+"/.rebuilding"))'
kubectl exec -n office deploy/paperless-db -- sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N paperless -e "SELECT \"DB_LIVE\", COUNT(*) FROM documents_document WHERE deleted_at IS NULL;"' 2>/dev/null
OPOD=$(kubectl get pod -n ai -l app.kubernetes.io/name=openclaw -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n ai "$OPOD" -c app -- paperless search ARAG | grep -c '"id"'
```
PASS: `INDEX_SCHEMA 5`; `REBUILD_MARKER False`; `INDEX_DOCS` == `DB_LIVE`
(1274 + anything ingested since; run the two reads back to back); openclaw count
equal to the 2.5 baseline (10 on 2026-12-16). Failure shapes this catches:
rebuild never ran -> `INDEX_SCHEMA 4`; rebuild interrupted / empty index stamped
current (the upstream "corrupted index" path) -> `REBUILD_MARKER True` and
`INDEX_DOCS` far below `DB_LIVE`; index fine but query path broken -> search count
`0`. Dry-run on 3.5.1 today: `INDEX_SCHEMA 4 / INDEX_DOCS 1274 / False`, DB_LIVE
1274, search 10 -- so the schema line differs before vs after and cannot pass on
the old generation. If the search count is LOWER but non-zero, check whether
the hits differ by English stemming (upstream's stated v5 change); our index
language is `de`, so a drop is not expected -- report it either way.

**4.4 Data intact -- counts vs baseline**
```bash
B=~/backups/paperless-db/pre-3.6.2-baseline.txt; P=~/backups/paperless-db/post-3.6.2.txt
MAXDOC=$(awk '$1=="maxdoc"{print $2}' "$B"); echo "MAXDOC=$MAXDOC"   # must be a number (1511 on 2026-12-16)
kubectl exec -n office deploy/paperless-db -- sh -c "mariadb -uroot -p\"\$MARIADB_ROOT_PASSWORD\" -N paperless -e '
SELECT \"tags\", COUNT(*) FROM documents_tag;
SELECT \"doctags_old\", COUNT(*) FROM documents_document_tags WHERE document_id <= $MAXDOC;
SELECT \"corr\", COUNT(*) FROM documents_correspondent;
SELECT \"dtypes\", COUNT(*) FROM documents_documenttype;
SELECT \"mailrules\", COUNT(*) FROM paperless_mail_mailrule;
SELECT \"tokens\", COUNT(*) FROM authtoken_token;'" 2>/dev/null | tee "$P"
grep -c . "$P"   # must print 6
diff <(grep -E '^(tags|doctags_old|corr|dtypes|mailrules|tokens)[[:space:]]' "$B") \
     <(grep -E '^(tags|doctags_old|corr|dtypes|mailrules|tokens)[[:space:]]' "$P") && echo COUNTS-OK
```
PASS: `6` and `COUNTS-OK`. An empty `$P` fails the `grep -c` first. A lost API
token (reads to consumers as "documents missing", SOP §6a.1) prints a diff line.
(A legitimate user edit during the window also prints one -- inspect before acting.)

**4.5 ALLOWED_HOSTS unchanged in effect**
Re-run the 2.4 script. PASS: three Service-name hosts `200`, `bogus.invalid`
`400`. A Service-name `400` means the #14846 rewrite of `_get_allowed_hosts()`
changed our effective list -> fix forward (`PAPERLESS_ALLOWED_HOSTS`) or section 5.
`bogus.invalid` `200` means ALLOWED_HOSTS became `*` -- not the code read at v3.6.2; do not pass.

**4.6 Real consumers (SOP §6a.1 token canary + arag-web)**
Re-run 2.5. PASS: openclaw count >= 1 (also used in 4.3); arag-web `200`.

**4.7 Logs clean (mail cycle, migrations, cache, classifier)**
Wait at least one mail cycle (10 min) after Ready, then:
```bash
kubectl logs -n office deploy/paperless-ngx -c paperless-ngx --since=30m | grep -i -c -E "1366|OperationalError|mailbox.login|login failed|DisallowedHost|UnpicklingError|ClassifierModelCorrupt|traceback"
kubectl logs -n office deploy/paperless-ngx -c paperless-ngx --since=30m | grep -i -c "invalid signature"
```
PASS: first count `0`. The second is informational: a handful of
`Ignoring cache entry with an invalid signature` lines right after the roll are
the expected #14950 behaviour (1.3); a count that keeps growing over a second
read 10 min later means something is still writing unsigned entries -- report it.

**4.8 End-to-end scan pipeline on the new image (validator + consume + OCR)**
Generates a ~3 KB text PDF inside the validator pod with the NEW image's pikepdf
(> `MIN_SIZE_BYTES` 2048) and drops it in the inbox:
```bash
kubectl exec -n office deploy/scan-inbox-validator -- python3 -c '
import pikepdf
p=pikepdf.new(); p.add_blank_page(page_size=(595,842)); pg=p.pages[0]
font=p.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.Font,Subtype=pikepdf.Name.Type1,BaseFont=pikepdf.Name.Helvetica))
pg.Resources=pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
pg.Contents=p.make_stream(b"".join(b"BT /F1 14 Tf 50 %d Td (PLAN VERIFY PAPERLESS 362 LINE %d) Tj ET\n" % (800-i*20,i) for i in range(38)))
p.save("/inbox/.plan-verify-362.tmp", compress_streams=False)
import os; os.rename("/inbox/.plan-verify-362.tmp","/inbox/plan-verify-362.pdf"); print("dropped")'
sleep 120   # validator: 2 stable polls x 15 s + 20 s mtime age; consumer polls 10 s; 1-page OCR ~30-60 s
kubectl logs -n office deploy/scan-inbox-validator --since=5m | grep -i "plan-verify-362"
kubectl exec -n office deploy/paperless-db -- sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N paperless -e "SELECT COUNT(*), SUM(content LIKE \"%PLAN VERIFY%\") FROM documents_document WHERE title LIKE \"plan-verify-362%\" AND deleted_at IS NULL;"' 2>/dev/null
```
PASS: validator logs `moved -> consume: plan-verify-362.pdf` (a `FAILED (...) ->
_failed/` line means the new image's pikepdf rejected it); DB prints `1 1` -- one
document whose OCR'd content contains the text (OCR_MODE=force, so tesseract +
ocrmypdf ran on 3.6.2). `0 NULL` after 3 min = consume broken. Then re-run the
first command of 4.3: `INDEX_DOCS` must have grown by 1 (new documents reach the
v5 index, not just the rebuild). Clean-up (to trash, restorable):
```bash
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- sh -c 'cd /usr/src/paperless/src && python3 manage.py shell -c "from documents.models import Document; print(Document.objects.filter(title__startswith=\"plan-verify-362\").delete())"'
```
Also SOP §6.7: validator heartbeat advances (two reads ~20 s apart differ).

**4.9 Instruments**

CONTROL: alertname ContainerOOMKilled -- must NOT be firing for `office` for 30 min after Ready (the index rebuild and 4.8's OCR are the loads that would trip it; rule in `kubernetes/apps/monitoring/kube-prometheus-stack/app/container-memory-alerts.yaml`).
CONTROL: metric kube_deployment_status_replicas_available -- `{namespace="office",deployment=~"paperless-ngx|scan-inbox-validator"}` must read 1 for both, sampled after 4.8; an empty result is a FAIL (the instrument is down, not the app healthy).
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 2
curl -s 'http://localhost:9090/api/v1/query' --data-urlencode 'query=kube_deployment_status_replicas_available{namespace="office",deployment=~"paperless-ngx|scan-inbox-validator"}' | /usr/bin/python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(len(r),[x['value'][1] for x in r])"
curl -s http://localhost:9090/api/v1/alerts | /usr/bin/python3 -c "import sys,json;a=[x for x in json.load(sys.stdin)['data']['alerts'] if x['labels'].get('alertname')=='ContainerOOMKilled' and x['labels'].get('namespace')=='office'];print('OOM-firing',len(a))"
kill $PF 2>/dev/null
```
PASS: `2 ['1', '1']` and `OOM-firing 0`.

## 5. Rollback

**Decide first:**
- Only 4.5/4.6 fail (Host header / token): fix forward (`PAPERLESS_ALLOWED_HOSTS`
  or the token per SOP §6b); schema and index are fine.
- The 3.6.2 pod never becomes Ready, or 4.2/4.3/4.4/4.8 fail and are not
  fixable in the window: **R1**. If R1 errors at any step, or 4.4 shows data
  damage: **R2**.
- If helm-controller already auto-rolled-back (HelmRelease `Released=False`,
  pod back on 3.5.1 with the STOCK probe and crashlooping in `init-index`):
  go straight to R1 step 2 -- the git change re-applies 3.5.1 WITH the raised
  budget and ends the loop.

**R1 -- back to 3.5.1, keeping the raised budget (~15 min; keeps everything ingested since)**
```bash
cd "$(git rev-parse --show-toplevel)"
HR=kubernetes/apps/office/paperless-ngx/app/helmrelease.yaml
VAL=kubernetes/apps/office/paperless-ngx/app/validator-deployment.yaml
# 1. (optional, only if the 3.6.2 pod is Running) drop the two empty 0031 tables so the
#    schema is exactly 3.5.1-shaped. Skip if anyone created an OCR template you want to keep.
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- sh -c 'cd /usr/src/paperless/src && python3 manage.py migrate documents 0030_note_format'
#    expect "Unapplying documents.0031_ocrtemplate_ocrtemplatezone... OK". If skipped, the two
#    tables stay; 3.5.1 has no model for them and ignores them (harmless, re-used on re-upgrade).
# 2. tag back to 3.5.1 on BOTH files; leave the TEMPORARY timeout/probe in place
#    (3.5.1 sees schema_version 5 != 4 and rebuilds the index again on start):
sed -i '' 's/^      tag: "3\.6\.2"$/      tag: "3.5.1"/' "$HR"
sed -i '' 's#image: ghcr.io/paperless-ngx/paperless-ngx:3\.6\.2$#image: ghcr.io/paperless-ngx/paperless-ngx:3.5.1#' "$VAL"
git diff --stat -- "$HR" "$VAL"     # expect 1/1 line each
printf 'revert(paperless): back to 3.5.1 (plan scan-inbox-validator-3.6.1 R1)\n\nKeeps the temporary startup budget for the 3.5.1 index rebuild.\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/plx362-rb.txt
git commit --only "$HR" "$VAL" -F /tmp/plx362-rb.txt && git log -1 --format=%s && git show --stat HEAD && git push
# 3. once the 3.5.1 pod is Ready: delete the HMAC-signed Django cache keys 3.6.2 wrote
#    (3.5.1's plain pickle serializer cannot read them). Celery/broker keys are NOT ':1:*'.
kubectl exec -n office deploy/paperless-redis -- sh -c 'redis-cli --scan --pattern ":1:*" | wc -l'
kubectl exec -n office deploy/paperless-redis -- sh -c 'redis-cli --scan --pattern ":1:*" | xargs -r redis-cli del'
kubectl exec -n office deploy/paperless-redis -- sh -c 'redis-cli --scan --pattern ":1:*" | wc -l'   # expect 0
# 4. then restore the stock budget exactly as step 3.6 (same python; the file then equals pre-plan origin/main).
```
(Measured 2026-12-16: `redis-cli` in the paperless-redis pod answers without an
explicit `-a`; `--scan --pattern ":1:*"` returned 0 keys on 3.5.1.)
Confirm R1: 4.1 imageIDs end `8508853b...`; 4.3 prints `INDEX_SCHEMA 4`,
`REBUILD_MARKER False`, `INDEX_DOCS` == `DB_LIVE`; 4.2 head `0030_note_format`
(or `0031...` if step 1 was skipped); 2.4 / 2.5 as baseline; 4.7 first count `0`
(an `UnpicklingError` there means step 3 missed keys -- re-run it).

**R2 -- restore the in-window dump (~25 min; loses DB rows written after 3.1)**
```bash
DUMP=$(cat ~/backups/paperless-db/LATEST-pre-3.6.2); ls -l "$DUMP"
# 1. record what will be lost (documents ingested after the dump; their ORIGINAL
#    files stay on the CIFS media share and can be re-consumed afterwards):
MAXDOC=$(awk '$1=="maxdoc"{print $2}' ~/backups/paperless-db/pre-3.6.2-baseline.txt)
kubectl exec -n office deploy/paperless-db -- sh -c "mariadb -uroot -p\"\$MARIADB_ROOT_PASSWORD\" -N paperless -e 'SELECT id, original_filename FROM documents_document WHERE id > $MAXDOC'" 2>/dev/null | tee ~/backups/paperless-db/post-dump-docs-362.txt
# 2. stop the app writing (Flux would scale it back, so suspend first):
flux suspend kustomization paperless-ngx -n office
flux suspend helmrelease paperless-ngx -n office
kubectl scale deploy paperless-ngx scan-inbox-validator -n office --replicas=0
# 3. restore (the dump carries DROP DATABASE IF EXISTS / CREATE DATABASE / USE):
kubectl exec -i -n office deploy/paperless-db -- sh -c 'mariadb --default-character-set=utf8mb4 -uroot -p"$MARIADB_ROOT_PASSWORD"' < "$DUMP"
# 4. verify BEFORE starting the app: re-run the DB part of 2.3 -> every line identical
#    to pre-3.6.2-baseline.txt (head 0030_note_format, tables 75).
# 5. R1 step 2 (tag back, budget kept), then resume Flux (resume re-applies replicas: 1):
flux resume kustomization paperless-ngx -n office
flux resume helmrelease paperless-ngx -n office
# 6. R1 step 3 (cache keys) and step 4 (restore stock budget).
```
If the in-window dump is unusable, the nightly `db-dump-paperless-db` output on
the NAS is next (loses up to a day), then the Longhorn backup of
`paperless-db-data` (whole-volume restore per `docs/sops/longhorn.md`). After R2,
re-consume the files listed in `post-dump-docs-362.txt` (paperless-agent).

## 6. Interference notes

- **Downtime:** two Recreate rolls. First: paperless UI/API down for pull (~1 GB,
  image not cached on any node) + migration + full index rebuild -- expect 2-6 min,
  budgeted up to 450 s of startup. Second (3.6): ~1 min. Scans landing meanwhile
  wait in the inbox/consume share; mail is picked up next cycle. openclaw /
  arag-web / mcpo calls fail during the gaps -- do not run while the openclaw
  morning briefing or an arag-web sync is due.
- **Users may be logged out once** (#14950 signed cache; 1.3).
- **Not restarted:** paperless-db, paperless-redis, openclaw, arag-web, mcpo. The
  DB takes two CREATE TABLE on an idle schema (sub-second).
- **Step 0 interplay:** open Renovate PR #658 (`docker.io/library/mariadb` digest
  bump for `paperless-db`) and #675 (redis 8.12.2) may land in the same window's
  Step 0 or via `redis-fleet-8.12.2`. Run this plan only after Step 0's health gate
  is green, and re-take 2.3 after any paperless-db restart.
- **conflicts_with:** `flux-oci-chart-sources` (same helmrelease.yaml/HelmRelease;
  its stage-3 paperless gate asserts NO-ROLL); `redis-fleet-8.12.2` (its consumer
  gate snapshots paperless-ngx restarts and celery through paperless-redis; this
  plan rolls paperless-ngx twice and R1 deletes redis keys). Neither plan lists
  this one yet -- reciprocity is for the reviewer/scheduler to add.
- **Memory:** unchanged (8Gi limit, THREADS_PER_WORKER=2). The index rebuild runs
  in the init phase, before celery workers start; 4.9 watches for OOM.
- **Repo corrections (report, not done here):**
  1. coverage.py's `backup_gate` for this group names
     `runbooks/backup-restore-proof.py --volume paperless-db-data --image <running postgres image>`,
     but `paperless-db` is MariaDB and that probe is postgres-only (`--pgdata`,
     `POSTGRES_PASSWORD`) -- the declared gate cannot run. This plan uses the
     mariadb-dump gate in 3.1 instead.
  2. `docs/sops/paperless.md` §6a.4 quotes a 96 s no-op restart; the 2026-12-01
     3.5.1 roll measured 37 s container-start -> Ready. Update it with the 3.4
     measurement from this roll.
  3. Version findings F-6b6c515a / F-b40c9350 are titled `-> 3.6.1` (2026-12-18);
     the stable head is 3.6.2 -- the next version sweep should retitle them.
