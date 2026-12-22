---
plan_id: scan-inbox-validator-3.6.1
component: scan-inbox-validator       # coverage group `scan-inbox-validator-3.6.1`; this plan is the WHOLE image
                                      # fleet: paperless-ngx (HelmRelease) + scan-inbox-validator (Deployment),
                                      # which coverage.py already marks lockstep (lanes.PLAN paperless-ngx,
                                      # lockstep_image ghcr.io/paperless-ngx/paperless-ngx). Supersedes nothing:
                                      # the predecessor paperless-ngx-fleet-3.5.0 is status executed.
pr: 727                               # Renovate PR #727, now titled 3.5.1 -> 3.6.3 (both files, 3 checks green
                                      # 2026-12-22). DO NOT MERGE it: it lacks the temporary startup-probe/timeout
                                      # raise (1.2). Step 3.3 commits the full change; #727 then closes (1.5).
kind: image
current: "3.5.1"                      # live 2026-12-22 (re-plan): HelmRelease values.image.tag, both pods' imageID
                                      # sha256:8508853b8a0f8394074260957d0be186c8c64f346973b24a7583de4580f306b9
target: "3.6.3"                       # RE-PLANNED 2026-12-22 from 3.6.2 (channel-unresolved, settled from primary
                                      # sources): GitHub releases/latest = v3.6.3, isPrerelease=false, isDraft=false,
                                      # published 2026-12-21T19:31Z; GHCR 3.6.3 -> 200, index digest
                                      # sha256:51992fd0d2b070a52c55b389025ee13d80991f05828f3c07b360e15d6a58b517;
                                      # 3.6.4 and 3.7.0 -> 404. plan_id/filename keep "3.6.1" on purpose.
update_type: minor
risk: medium                          # the DB migration is additive and the rollback is a manifest change, but the
                                      # forced full search-index rebuild at start sits on the edge of the stock 150 s
                                      # startup budget (1.2) and is the most likely way this roll fails.
est_duration_min: 60                  # pre-checks+baselines 8, dump + in-window restore proof 8, edit/commit 5, roll incl.
                                      # ~1 GB pull and index rebuild ~6, verification 20 (one 10-min mail cycle + one
                                      # end-to-end scan), probe/timeout restore commit + no-op roll 7, slack 6.
                                      # Rollback (not included): R1 ~15 min, R2 ~25 min.
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/paperless-ngx                 # image tag + TEMPORARY spec.timeout 15m and probes.startup failureThreshold 90
    - deployment/paperless-ngx                  # Recreate roll x2 (bump, then probe restore); migration 0031 + index rebuild on the first
    - deployment/scan-inbox-validator           # same image, same commit (SOP: never let the tags diverge)
    - pvc/paperless-db-data                     # migration documents.0031: 2 CREATE TABLE + 1 constraint, nothing altered;
                                                # 3.1 also creates and drops the scratch schema/user plxrestoreproof (~50 MB)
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
  - flux-oci-chart-sources            # (b) its paperless leg is DONE (c43ffde8b, 2026-12-20); its remaining stages roll cilium/longhorn and swap the Flux chart-source layer under this HelmRelease roll and its git rollback
  - redis-fleet-8.12.2                # (a)+(c) rolls deployment/paperless-redis; its CONSUMERS_UNCHANGED gate needs paperless-ngx pod identity stable, this plan rolls it twice and R1 deletes keys in that redis
  - talos-linux-1.14.6                # (b) node roll evicts paperless-ngx/paperless-db, possibly mid index rebuild
  - talos-hardware-watchdog           # (b) drains and reboots k8s-nuc14-03, where paperless-ngx, paperless-db and the validator run today
  - etcd-timeouts-5000-500            # (b) restarts etcd on all 3 nodes; a stalled apiserver breaks the Helm roll, its 15m budget and R1/R2
  - longhorn-1.13.0                   # (b) one-way storage-engine swap under paperless-data / paperless-db-data
  - longhorn-priority-class-critical  # (b) detaches every volume and scales these Deployments to 0 (exclusive there too)
  - cilium-1.20.6                     # (b) CNI roll under two Recreate rolls and the CIFS mounts (exclusive there too)
  - helm-drift-detection              # (a) gives helmrelease/paperless-ngx a new generation; (c) its no-Helm-upgrade / revision-identity gate cannot be judged across our two upgrades
  - flux-reconciler-impersonation     # (b) swaps the identity that applies office and rolls the Flux controllers = this plan's delivery and rollback path
  - kube-prometheus-stack-94.7.1      # (c) replaces Prometheus/kube-state-metrics, the instrument both 4.9 CONTROL lines read
exclusive: false
security_ref: F-9a2cba5f                      # security finding on 3.5.1 whose remedy is "newer upstream tag"; detail stays
                                              # in the DB. This plan makes NO claim that 3.6.3 clears it -- re-read the
                                              # security sweep after execution.
capability_change: true                       # new user-facing features: OCR Templates (#14507, new models/API/UI),
                                              # in-app "What's new" (#14835), private-tags UX (#14870), opt-in
                                              # PAPERLESS_COOKIE_SECURE (#14886). Not a same-behaviour bump.
rollback_class: git-revert                    # a manifest change back to 3.5.1 is a working rollback: 0031 only ADDS two
                                              # tables 3.5.1 never reads; 3.5.1 rebuilds its own index (schema 5 != 4) under
                                              # the still-raised startup budget; signed cache keys are deleted. Procedure in
                                              # section 5 (R1), not a bare `git revert`. The in-window dump (3.1) backs R2.
backup_gate: "Step 3.1 part A, IN the window, last action before the commit: mariadb-dump of schema paperless to the Mac; PASS = '-- Dump completed' trailer, >= 75 CREATE TABLE, documents_document present, > 20 MB, 4-byte UTF-8 content present (each check aborts on failure)."
restore_proof: "Step 3.1 part B, IN the window, run by the window executor right after part A (~3 min, no pre-window run needed or accepted): the same dump file is restored into scratch schema plxrestoreproof on the running paperless-db by a throwaway user that has no rights on schema paperless; PASS = 13 fingerprint lines (row counts + CRC32 sums of content, titles, tags, mail subjects, migrations; table and FK counts) identical to live. Schema and user are dropped on exit. FAIL = no commit."
finding_refs: [F-6b6c515a, F-b40c9350, F-9a2cba5f]  # re-checked 2026-12-22: both version findings are open and
                                              # titled 3.5.1 -> 3.6.3; third = the security finding above.
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/paperless.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-16"                       # re-planned in place 2026-12-18 (3.6.2) and 2026-12-22 (3.6.3)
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
---

# paperless-ngx 3.5.1 -> 3.6.3 (app + scan-inbox-validator, one image fleet)

## 1. Summary & why held

**What changes.** `ghcr.io/paperless-ngx/paperless-ngx` 3.5.1 -> 3.6.3 on both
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
  3.6.3's `pyproject.toml` pins `pikepdf>=10.13` (now a direct dependency).
- **So lockstep is a house rule, not a technical coupling.** `docs/sops/paperless.md`
  says never let the two tags diverge (one image to pull, scan and reason about);
  coverage.py enforces the same (`lockstep_with`). Both move in ONE commit here.
  The validator half alone would be a trivial bump; the paperless half is what
  carries the risk.
- **No existing plan covers 3.6.x.** `paperless-ngx-fleet-3.5.0` is `status:
  executed` (3.5.1 live since 2026-12-01, Renovate #554) and its own status line
  says "successor 3.5.1 -> 3.6.0 needs a fresh plan". This is that plan, drafted
  at 3.6.1 and re-planned in place to 3.6.2 (2026-12-18) and 3.6.3 (2026-12-22, section 1.6).
  Nothing to fold in; `depends_on: []`.

### 1.1 Why held (coverage.py G3) -- and what it actually means here
Two structural signals in the v3.5.1...v3.6.3 diff:

**(a) `src/documents/migrations/0031_ocrtemplate_ocrtemplatezone.py`** (OCR
Templates, #14507). Read at tag v3.6.3: depends on `0030_note_format`; operations
are two `CreateModel` (`OcrTemplate`, `OcrTemplateZone`, FKs to user, document,
custom field) and one `AddConstraint` on the new zone table. **No AlterField,
RemoveField or data migration on any existing table.** Purely additive, and
Django-reversible (`migrate documents 0030_note_format` drops the two tables).
Live head today: `documents.0030_note_format` (so exactly 0031 runs).
3.5.1 has no model for those tables, so it ignores them if we go back.

**(b) `src/documents/search/_schema.py`: `SCHEMA_VERSION` 4 -> 5** (tantivy
0.26 -> 0.27, #14989). Upstream comment at v3.6.3:
> `# v5 - tantivy 0.27 replaced its Snowball English stemmer, so stored terms such as "univers" (now "universiti") no longer match what a query stems to.`

`_settings_mismatch()` compares `.index_settings.json` `schema_version` with
`SCHEMA_VERSION`; on mismatch the s6 service `init-search-index` runs
`manage.py document_index reindex --if-needed`, which wipes `data/index/` and
rebuilds it from every document **before `svc-webserver` binds port 8000**
(SOP §6a.4). Live index today: `{"schema_version": 4, "language": "de", ...}`,
12 MB, **1280 documents** on 2026-12-22 (= DB `documents_document` with
`deleted_at IS NULL`).

The AI vector store is untouched: `src/paperless_ai/vector_store.py` keeps
`SCHEMA_VERSION = 2`, `VEC0_CHUNK_SIZE = 32`, `DB_PAGE_SIZE = 65536` in both tags
-> **no re-embed**.

### 1.2 The real risk: the index rebuild vs the startup probe
SOP §6a.4 (measured 2026-09-26): a schema-bump rebuild of 977 documents took the
roll to `READY_AFTER` 115 s; stock startupProbe budget is 150 s (`tcpSocket 8000`,
`failureThreshold 30` x `periodSeconds 5`, premise `startup-probe-stock`), and the
SOP states that a library ~30% larger would exceed it and the threshold must be
raised for the roll. We are at 1280 indexed documents (977 x 1.30 = 1270), on a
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
  and treated as a miss (code at v3.6.3, `src/paperless/cache.py`) -- expected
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
  on the next scheduled run (4.7 fails on it).
- 3.6.1 bumped Django 5.2.18 -> 5.2.20 and filelock for upstream security fixes
  (#15060); 3.6.3 keeps both pins (`django~=5.2.20`, `filelock>=4.3.3,<4.4`),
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
- **Re-measured 2026-12-22 (this re-plan):** head `0030_note_format`, documents 1280
  (max id 1517, none trashed), tables 75, foreign keys 126; index `4 / 1280 / False`;
  dump CronJob last success 2026-12-21T21:54Z; Longhorn backups 2026-12-21T23:03Z, both
  healthy; HelmRelease Ready, no `spec.timeout`, now on `chartRef` (OCIRepository,
  same chart 0.24.1). A full dump is 30.6 MB and took 1.3 s; the 3.1 fingerprint query
  0.2 s, identical on two consecutive runs. paperless-db: 4.6 GB free, binary log off.
- Consumers green on 3.5.1: openclaw `paperless search ARAG` -> 10 hits;
  arag-web in-pod GET `/documents/?page_size=1` -> `200`.

### 1.5 Renovate PR #727
#727 edits the same two lines but not the temporary budget (1.2). **Do not
merge it**; step 3.3 commits the complete change and #727 becomes a no-op.
Renovate has since retargeted it to `3.5.1 -> 3.6.3`; on 2026-12-22 its three checks
(`Flate Render Gate`, both `Flux Local Diff` jobs) are green. Green CI does not make it
mergeable here: the hold is the schema/index change (1.1), not CI.

### 1.6 Re-plan deltas since 3.6.1

**3.6.1 -> 3.6.2 (published 2026-12-17):** bug-fix release. No new migration, search
schema still v5, vector store unchanged. Workflow actions keep their `order, pk`
execution order (#15087 only moves the sort into the prefetch); versioned documents get
clearer version suffixes in filenames (#15081).

**3.6.2 -> 3.6.3 (published 2026-12-21T19:31Z, "Latest", not a pre-release):** 9 app
changes, read against the tags (GitHub compare v3.6.2...v3.6.3, 18 commits):
- **No new migration.** Heads are `documents` 0031 (blob `4f2ed61e`, the file analysed in
  1.1(a)), `paperless_mail` 0004, `paperless` 0018.
- **Rebuild path byte-identical** at both tags: `search/_schema.py` (`SCHEMA_VERSION` 5),
  `search/_backend.py`, `management/commands/document_index.py`. Also identical:
  `paperless/cache.py` and `paperless_ai/vector_store.py`. 1.1(b), 1.2 and 1.3 hold as
  written, and there is no re-embed.
- **Search queries are stricter (#15105):** a term the analyzer splits (`ORD-2003`,
  `123.50`) now needs every part to match, so such searches return fewer hits. This is a
  query-parser setting, not an index field. The 4.3 canary is a single plain word and is
  not affected.
- **Mail (#15109, #15128):** items without a UID are skipped and NUL characters are
  stripped from subjects. Both are on the path 4.7 watches; no configuration change.
- **API:** a note's `user` is `null` for callers without `view_user` permission (#15116);
  OCR-template owner rules (#15125). No consumer listed here reads either.
- **Dockerfile:** static assets are now owned by root so that `usermod` does not re-chown
  them; we already run as uid 1000. `pyproject.toml` changes only the version string.

**Review of 2026-12-18 (needs-fix), all three points fixed here:** (1) the log gate 4.7
runs before the 4.5 Host probe, is split at the pod's Ready time and compares against a
baseline of the 3.5.1 pod (2.6); (2) `conflicts_with` completed; (3) R2 scales both
Deployments back explicitly and gates on `readyReplicas`, and it no longer resumes Flux
before the revert commit has reached the cluster.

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
gh release list -R paperless-ngx/paperless-ngx -L 3     # v3.6.3 "Latest"; a v3.6.4 / v3.7.x -> re-plan, do not run
kubectl get cronjob db-dump-paperless-db -n office -o jsonpath='{.status.lastSuccessfulTime}{"\n"}'
kubectl get volume paperless-db-data paperless-data -n storage -o custom-columns=NAME:.metadata.name,LAST:.status.lastBackupAt,ROB:.status.robustness
```
PASS: lastSuccessfulTime within 26 h; both volumes `healthy`.

**2.3 Baselines (the CONTENTS reference for section 4) -- save to a file**
```bash
mkdir -p ~/backups/paperless-db && chmod 0700 ~/backups/paperless-db
BASE=~/backups/paperless-db/pre-3.6.3-baseline.txt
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
Expected (2026-12-22): head `0030_note_format`, live 1280, tables 75,
`INDEX_SCHEMA 4`, `INDEX_DOCS 1280`, `REBUILD_MARKER False`. head other than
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

**2.6 Log baseline of the running 3.5.1 pod (reference for 4.7)**

The 3.5.1 pod logs known noise: failed consumes of oversized images, CIFS watcher errors
and, 6 times in 20 days, a transient GMX login error. 4.7 must not fail on those, and it
must fail on anything new. This writes the classifier and the baseline:
```bash
W=~/backups/paperless-db
cat > "$W/logclass.py" <<'EOF'
import re,sys,json
mode,ready,basef=sys.argv[1],sys.argv[2],sys.argv[3]
HARD=("DisallowedHost","OperationalError","ProgrammingError","IntegrityError","UnpicklingError","ClassifierModelCorruptError")
cls=re.compile(r"^((?:\w+\.)*\w*(?:Error|Exception|DisallowedHost))(?::|$)")
c={"INIT":{},"RUN":{}}; mail=n=0
for l in sys.stdin.buffer:
    ts,_,t=l.decode("utf-8","replace").rstrip("\r\n").partition(" ")
    ph="INIT" if ts[:19]<ready[:19] else "RUN"; n+=1
    if "process_mail_accounts" in t and "succeeded" in t and ph=="RUN": mail+=1
    m=cls.match(t); k=m.group(1).split(".")[-1] if m else None
    if "(1366," in t: k="MYSQL-1366"
    if k: c[ph][k]=c[ph].get(k,0)+1
if mode=="baseline":
    s=sorted(set(c["INIT"])|set(c["RUN"])); json.dump(s,open(basef,"w")); print("LINES",n,"BASELINE",s); sys.exit(0 if n else 1)
base=json.load(open(basef)); bad=[]
for ph in (("RUN",) if mode=="gate-run" else ("INIT","RUN")):
    for k,v in sorted(c[ph].items()):
        v_=("FAIL" if k in HARD or k=="MYSQL-1366" or k not in base else "FAIL-MAIL" if k in("MailboxLoginError","MailError") else "known")
        print(ph,k,v,v_); bad+= [k] if v_!="known" else []
print("LINES",n,"MAIL_CYCLES_OK",mail)
print("LOGS-OK" if n and mail and not bad else "LOGS-FAIL %s"%(bad or "no lines or no mail cycle"))
EOF
PLOG(){ kubectl logs --timestamps -n office deploy/paperless-ngx -c paperless-ngx; }
READY(){ kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}'; }
PLOG | /usr/bin/python3 "$W/logclass.py" baseline "$(READY)" "$W/logbase-3.5.1.json"
```
PASS: `LINES` greater than 0 and a class list. Measured 2026-12-22 (29552 lines):
CommandError, ConnectionError, ConsumerError, DecompressionBombError, DisallowedHost,
MailError, MailboxLoginError, ParseError, WatchfilesRustInternalError. DisallowedHost
comes from earlier Host probes; the gate treats it as a failure regardless of the baseline.

## 3. Steps

**3.1 Backup gate and restore proof (fail-closed; the LAST thing before the commit)**

Both run inside the window, by the window executor. Nothing has to be proven beforehand:
the dump takes seconds and the restore is about 30 MB, so there is no pre-window run that
could be forgotten, and an earlier run does not count (the data has moved on since).

Part A takes the dump that R2 restores. Part B restores that same file into a scratch
schema on `paperless-db` and compares contents with live. The dump names the live schema
(`DROP DATABASE`, `CREATE DATABASE`, `USE`), so part B strips exactly those three lines
and restores as a throwaway user without rights on `paperless`: even a missed line cannot
reach the live data. The scratch schema and user are dropped on every exit path.
```bash
cat > /tmp/plx363-gate.sh <<'GATE'
#!/bin/bash
set -euo pipefail
umask 077
W=~/backups/paperless-db; mkdir -p "$W"; S=plxrestoreproof
die(){ echo "ABORT: $*"; exit 1; }
Q(){ kubectl exec -i -n office deploy/paperless-db -- sh -c 'mariadb --default-character-set=utf8mb4 -N -uroot -p"$MARIADB_ROOT_PASSWORD"'; }
# --- Part A: dump (backup_gate)
DUMP=$W/paperless-pre-3.6.3-$(date +%Y%m%d%H%M).sql
kubectl exec -n office deploy/paperless-db -- sh -c \
  'mariadb-dump --default-character-set=utf8mb4 --single-transaction --routines --events \
   --databases paperless --add-drop-database -uroot -p"$MARIADB_ROOT_PASSWORD"' > "$DUMP"
tail -1 "$DUMP" | grep -q -- '-- Dump completed' || die "no '-- Dump completed' trailer"
T=$(grep -a -c '^CREATE TABLE' "$DUMP" || true); echo "CREATE TABLE=$T"
[ "$T" -ge 75 ] || die "only $T CREATE TABLE (live schema has 75)"
grep -a -q '^CREATE TABLE `documents_document` ' "$DUMP" || die "no documents_document"
B=$(wc -c < "$DUMP" | tr -d ' '); echo "bytes=$B"
[ "$B" -gt 20000000 ] || die "$B bytes (30.6 MB on 2026-12-22)"
FB(){ /usr/bin/python3 -c "import sys;print(sum(1 for l in open(sys.argv[1],'rb') if any(0xf0<=b<=0xf4 for b in l)))" "$1"; }
printf 'ascii\nemoji \xf0\x9f\x93\x84 here\n' > "$W/ctl.txt"
[ "$(FB "$W/ctl.txt")" -eq 1 ] || die "4-byte checker broken (positive control)"
[ "$(FB "$DUMP")" -gt 0 ] || die "dump lost 4-byte content (live has emoji mail subjects)"
echo "BACKUP-GATE PASSED $DUMP"
# --- Part B: restore the same file into a scratch schema (restore_proof)
cat > "$W/fp.sql" <<'SQL'
SELECT "document", COUNT(*), MAX(id), SUM(CRC32(content)), SUM(CRC32(title)), SUM(CRC32(IFNULL(checksum,""))) FROM @S@.documents_document;
SELECT "doctags", COUNT(*), SUM(CRC32(CONCAT(document_id,":",tag_id))) FROM @S@.documents_document_tags;
SELECT "tag", COUNT(*), SUM(CRC32(name)) FROM @S@.documents_tag;
SELECT "corr", COUNT(*), SUM(CRC32(name)) FROM @S@.documents_correspondent;
SELECT "dtype", COUNT(*), SUM(CRC32(name)) FROM @S@.documents_documenttype;
SELECT "cfi", COUNT(*) FROM @S@.documents_customfieldinstance;
SELECT "mailrule", COUNT(*), SUM(CRC32(name)) FROM @S@.paperless_mail_mailrule;
SELECT "token", COUNT(*), SUM(CRC32(user_id)) FROM @S@.authtoken_token;
SELECT "appcfg", COUNT(*), SUM(CRC32(IFNULL(llm_model,""))) FROM @S@.paperless_applicationconfiguration;
SELECT "migr", COUNT(*), SUM(CRC32(CONCAT(app,name))) FROM @S@.django_migrations;
SELECT "mail4b", COUNT(*), SUM(CRC32(subject)), SUM(OCTET_LENGTH(subject)) FROM @S@.paperless_mail_processedmail WHERE id <= @M@;
SELECT "tables", COUNT(*) FROM information_schema.tables WHERE table_schema="@S@";
SELECT "fks", COUNT(*) FROM information_schema.referential_constraints WHERE constraint_schema="@S@";
SQL
/usr/bin/python3 - "$DUMP" "$W/rp.sql" <<'PY' || die "expected exactly 3 schema lines in the dump"
import sys
drop={b"DROP DATABASE IF EXISTS `paperless`;\n",b"USE `paperless`;\n",
      b"CREATE DATABASE IF NOT EXISTS `paperless` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;\n"}
n=0
with open(sys.argv[1],"rb") as i, open(sys.argv[2],"wb") as o:
    for l in i:
        if l in drop: n+=1
        else: o.write(l)
print("STRIPPED",n); sys.exit(0 if n==3 else 1)
PY
cleanup(){ rm -f "$W/rp.sql" "$W/ctl.txt"; echo "DROP DATABASE IF EXISTS $S; DROP USER IF EXISTS '$S'@'localhost';" | Q || echo "WARN: drop schema/user $S by hand"; }
trap cleanup EXIT
RPW=$(openssl rand -hex 16)
echo "DROP DATABASE IF EXISTS $S; DROP USER IF EXISTS '$S'@'localhost';
CREATE DATABASE $S CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
CREATE USER '$S'@'localhost' IDENTIFIED BY '$RPW'; GRANT ALL PRIVILEGES ON $S.* TO '$S'@'localhost';" | Q
RP(){ kubectl exec -i -n office deploy/paperless-db -- sh -c "MYSQL_PWD=$RPW mariadb --default-character-set=utf8mb4 -N -u$S $S"; }
echo 'SELECT "RP-USER-OK";' | RP                    # the scratch user can log in ...
if echo 'SELECT 1 FROM paperless.documents_document LIMIT 1;' | RP 2>/dev/null; then die "scratch user can read live"; fi   # ... but not reach live
RP < "$W/rp.sql"
M=$(echo "SELECT IFNULL(MAX(id),0) FROM $S.paperless_mail_processedmail;" | Q)
sed -e "s/@S@/$S/g" -e "s/@M@/$M/g" "$W/fp.sql" | Q > "$W/fp-dump.txt"
sed -e "s/@S@/paperless/g" -e "s/@M@/$M/g" "$W/fp.sql" | Q > "$W/fp-live.txt"
[ "$(grep -c . "$W/fp-dump.txt")" -eq 13 ] || die "fingerprint has not 13 lines"
diff "$W/fp-dump.txt" "$W/fp-live.txt" || die "restored contents differ from live"
echo "$M" > "$W/fp-mailmax.txt"; echo "$DUMP" > "$W/LATEST-pre-3.6.3"      # section 5 reads these; written only on PASS
echo "RESTORE-PROOF PASSED"
GATE
bash /tmp/plx363-gate.sh; echo "gate rc=$?"
```
PASS: `BACKUP-GATE PASSED`, `RESTORE-PROOF PASSED` and `gate rc=0`. Anything else: stop,
nothing has changed yet. If the only failure is a fingerprint `diff`, a document or an edit
arrived between the dump and the comparison: run the script once more. A second mismatch
is a real failure. Failure shapes: a partial restore gives lower counts or an `ERROR` from
the client; a lossy charset changes the `content` and `mail4b` sums.

What was tested on 2026-12-22 (read-only): part A end to end, the line stripper on a real
schema dump (3 removed; a second pass prints `STRIPPED 0`, exit 1), and the fingerprint
query on live. The scratch restore itself has not been run, because that writes to the DB.

**3.2 Edit (dry-tested again 2026-12-22 on scratch copies of origin/main with BSD sed + /usr/bin/python3)**
```bash
cd "$(git rev-parse --show-toplevel)"
HR=kubernetes/apps/office/paperless-ngx/app/helmrelease.yaml
VAL=kubernetes/apps/office/paperless-ngx/app/validator-deployment.yaml
sed -i '' 's/^      tag: "3\.5\.1"$/      tag: "3.6.3"/' "$HR"
sed -i '' 's#image: ghcr.io/paperless-ngx/paperless-ngx:3\.5\.1$#image: ghcr.io/paperless-ngx/paperless-ngx:3.6.3#' "$VAL"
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
     '    # the webserver binds 8000. Stock budget 30 x 5 s = 150 s; ~1280 docs is past the\n'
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
Dry-run diff on the scratch copies: `timeout: 15m` added under `interval`, the tag line
`"3.5.1"` -> `"3.6.3"`, 4 comment lines plus the 4 `probes` lines before `env:`; validator
one image line. `helm template` of chart 0.24.1 (OCI) with these values renders image
`3.6.3`, `startupProbe` 90 x 5 s, `replicas: 1`, `Recreate` (2026-12-22).

Optional doc fix in the same commit (clears doc finding F-da5de40c, SOP still names 3.4.1):
```bash
sed -i '' 's/app image `3\.4\.1`/app image `3.6.3`/' docs/sops/paperless.md
```

**3.3 Validate, commit, push (shared worktree rules)**
```bash
kubeconform -summary -ignore-missing-schemas kubernetes/apps/office/paperless-ngx/app/
cat > /tmp/plx363-msg.txt <<'EOF'
feat(paperless): paperless-ngx 3.5.1 -> 3.6.3 (app + scan-inbox-validator)

Runs documents migration 0031 (OCR templates: two new tables, additive) and a
full tantivy search-index rebuild at start (SCHEMA_VERSION 4 -> 5, tantivy 0.27).
Temporarily raises the startup probe to 90 x 5 s and the HelmRelease timeout to
15m so the rebuild of ~1280 documents cannot be killed mid-way; both are
removed again after the roll. Plan: scan-inbox-validator-3.6.1.

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
EOF
git commit --only "$HR" "$VAL" -F /tmp/plx363-msg.txt      # add docs/sops/paperless.md if 3.2's optional fix was made
git log -1 --format=%s     # must be the subject above -- amend before push if not
git show --stat HEAD       # only the 2 (or 3) files above
git push
date -u +%Y-%m-%dT%H:%M:%SZ > /tmp/plx363-merged-at
```
No manual `flux reconcile` -- the webhook drives it (SOP application-update).
After the push, `gh pr view 727 --json state,files`: if still open with a diff,
close it with a comment pointing at this commit -- never merge it. Note the
commit SHA for section 5.

**3.4 Watch the roll** (Recreate: old pod terminates, new pod pulls ~1 GB, init
waits for db/redis, `init-migrations` applies 0031, `init-search-index` rebuilds,
then the webserver)
```bash
# bounded wait for the NEW generation (an old Ready pod does not satisfy it):
for i in $(seq 1 90); do
  R=$(kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx -o jsonpath='{range .items[*]}{.spec.containers[0].image}={.status.containerStatuses[0].ready}/{.status.containerStatuses[0].restartCount}{"\n"}{end}')
  echo "$(date +%H:%M:%S) $R"; [ "$R" = "ghcr.io/paperless-ngx/paperless-ngx:3.6.3=true/0" ] && { echo ROLLED; break; }; sleep 10
done      # no ROLLED within 15 min -> section 5
kubectl logs -n office deploy/paperless-ngx -c paperless-ngx --since=15m | grep -i -E "apply|migrat|init-index|index|error|traceback" | head -40
kubectl get pod -n office -l app.kubernetes.io/name=paperless-ngx -o jsonpath='{range .items[0].status.conditions[*]}{.type}={.lastTransitionTime}{"\n"}{end}{.items[0].status.containerStatuses[0].state.running.startedAt}{"\n"}'
```
Expected: `Applying documents.0031_ocrtemplate_ocrtemplatezone... OK` and
`[init-index] Checking search index...` followed by the rebuild. Record
container-start -> Ready seconds (SOP §6a.4 measurement; compare with 37 s no-op).
If the pod restarts (`restartCount` > 0) during init: read
`kubectl logs --previous`; a startup-probe kill at 450 s means the rebuild is
much slower than modelled -> section 5. A `Traceback` in `init-migrations` -> section 5.

**3.5 Run section 4 now, in this order: 4.1, 4.2, 4.3, 4.4, 4.6, 4.7, 4.5, 4.8, 4.9.**
4.7 reads the pod log and must run before 4.5, whose `bogus.invalid` probe writes the very
`DisallowedHost` lines 4.7 fails on. The sections below are printed in that order.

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
printf 'chore(paperless): restore stock startup probe and timeout after 3.6.3 index rebuild\n\nPlan: scan-inbox-validator-3.6.1 step 3.6.\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\n' > /tmp/plx363-msg2.txt
git commit --only "$HR" -F /tmp/plx363-msg2.txt && git log -1 --format=%s && git show --stat HEAD && git push
```
Dry-run 2026-12-22: applied to the 3.2 output, the result differs from origin/main
only in the `tag: "3.6.3"` line. This commit rolls the pod once more (pod-template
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
PASS: both imageIDs end in `51992fd0d2b070a52c55b389025ee13d80991f05828f3c07b360e15d6a58b517`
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
(1280 on 2026-12-22 + anything ingested since; run the two reads back to back); openclaw count
equal to the 2.5 baseline (10 on 2026-12-16). Failure shapes this catches:
rebuild never ran -> `INDEX_SCHEMA 4`; rebuild interrupted / empty index stamped
current (the upstream "corrupted index" path) -> `REBUILD_MARKER True` and
`INDEX_DOCS` far below `DB_LIVE`; index fine but query path broken -> search count
`0`. Dry-run on 3.5.1 (2026-12-22): `INDEX_SCHEMA 4 / INDEX_DOCS 1280 / False`, DB_LIVE
1280; search 10 on 2026-12-18 -- so the schema line differs before vs after and cannot pass on
the old generation. If the search count is LOWER but non-zero, check whether
the hits differ by English stemming (upstream's stated v5 change); our index
language is `de`, so a drop is not expected -- report it either way.

**4.4 Data intact -- counts vs baseline**
```bash
B=~/backups/paperless-db/pre-3.6.3-baseline.txt; P=~/backups/paperless-db/post-3.6.3.txt
MAXDOC=$(awk '$1=="maxdoc"{print $2}' "$B"); echo "MAXDOC=$MAXDOC"   # must be a number (1517 on 2026-12-22)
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

**4.6 Real consumers (SOP §6a.1 token canary + arag-web)**
Re-run 2.5. PASS: openclaw count >= 1 (also used in 4.3); arag-web `200`.

**4.7 Logs clean (init, mail cycle, cache, classifier) -- BEFORE 4.5**
Wait until at least one mail cycle (every 10 min) has completed after Ready, then, in the
shell of 2.6 (or re-define `W`, `PLOG`, `READY`):
```bash
PLOG | /usr/bin/python3 "$W/logclass.py" gate "$(READY)" "$W/logbase-3.5.1.json"
PLOG | grep -c "invalid signature"
```
PASS: last line `LOGS-OK` and `MAIL_CYCLES_OK` at least 1. The script splits the new pod's
log at its Ready time (`INIT` = migrations and index rebuild, `RUN` = after) and counts
exception classes at the start of a line. It fails on any class the 3.5.1 pod did not log,
and always on DisallowedHost, OperationalError, ProgrammingError, IntegrityError,
UnpicklingError, ClassifierModelCorruptError and the MariaDB error `(1366,`. An empty log
or a log without a finished mail cycle also fails.

`FAIL-MAIL` (GMX login) alone is not yet a failure: it happened 6 times in 20 days on
3.5.1 and cleared by itself. Wait for the next cycle, then judge only from that point:
`PLOG | /usr/bin/python3 "$W/logclass.py" gate-run "<UTC time after the first error, YYYY-MM-DDTHH:MM:SSZ>" "$W/logbase-3.5.1.json"`.
A second login error in a row is a FAIL.

Measured 2026-12-22 on the 3.5.1 pod: last 48 h `LOGS-OK` with 288 mail cycles; the whole
20-day log `LOGS-FAIL` on DisallowedHost, MailError and MailboxLoginError; empty input
`LOGS-FAIL`. The old grep matched `1366` inside task ids and could never pass after 4.5.

The second count is informational: a few `Ignoring cache entry with an invalid signature`
lines right after the roll are expected (#14950, 1.3). If it still grows 10 min later,
something keeps writing unsigned entries: report it.

**4.5 ALLOWED_HOSTS unchanged in effect**
Only after 4.7 has passed. Re-run the 2.4 script. PASS: three Service-name hosts `200`, `bogus.invalid`
`400`. A Service-name `400` means the #14846 rewrite of `_get_allowed_hosts()`
changed our effective list -> fix forward (`PAPERLESS_ALLOWED_HOSTS`) or section 5.
`bogus.invalid` `200` means ALLOWED_HOSTS became `*` -- not the code read at v3.6.3; do not pass.

**4.8 End-to-end scan pipeline on the new image (validator + consume + OCR)**
Generates a ~3 KB text PDF inside the validator pod with the NEW image's pikepdf
(> `MIN_SIZE_BYTES` 2048) and drops it in the inbox:
```bash
kubectl exec -n office deploy/scan-inbox-validator -- python3 -c '
import pikepdf
p=pikepdf.new(); p.add_blank_page(page_size=(595,842)); pg=p.pages[0]
font=p.make_indirect(pikepdf.Dictionary(Type=pikepdf.Name.Font,Subtype=pikepdf.Name.Type1,BaseFont=pikepdf.Name.Helvetica))
pg.Resources=pikepdf.Dictionary(Font=pikepdf.Dictionary(F1=font))
pg.Contents=p.make_stream(b"".join(b"BT /F1 14 Tf 50 %d Td (PLAN VERIFY PAPERLESS 363 LINE %d) Tj ET\n" % (800-i*20,i) for i in range(38)))
p.save("/inbox/.plan-verify-363.tmp", compress_streams=False)
import os; os.rename("/inbox/.plan-verify-363.tmp","/inbox/plan-verify-363.pdf"); print("dropped")'
sleep 120   # validator: 2 stable polls x 15 s + 20 s mtime age; consumer polls 10 s; 1-page OCR ~30-60 s
kubectl logs -n office deploy/scan-inbox-validator --since=5m | grep -i "plan-verify-363"
kubectl exec -n office deploy/paperless-db -- sh -c 'mariadb -uroot -p"$MARIADB_ROOT_PASSWORD" -N paperless -e "SELECT COUNT(*), SUM(content LIKE \"%PLAN VERIFY%\") FROM documents_document WHERE title LIKE \"plan-verify-363%\" AND deleted_at IS NULL;"' 2>/dev/null
```
PASS: validator logs `moved -> consume: plan-verify-363.pdf` (a `FAILED (...) ->
_failed/` line means the new image's pikepdf rejected it); DB prints `1 1` -- one
document whose OCR'd content contains the text (OCR_MODE=force, so tesseract +
ocrmypdf ran on 3.6.3). `0 NULL` after 3 min = consume broken. Then re-run the
first command of 4.3: `INDEX_DOCS` must have grown by 1 (new documents reach the
v5 index, not just the rebuild). Clean-up (to trash, restorable):
```bash
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- sh -c 'cd /usr/src/paperless/src && python3 manage.py shell -c "from documents.models import Document; print(Document.objects.filter(title__startswith=\"plan-verify-363\").delete())"'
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
- The 3.6.3 pod never becomes Ready, or 4.2/4.3/4.4/4.8 fail and are not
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
# 1. (optional, only if the 3.6.3 pod is Running) drop the two empty 0031 tables so the
#    schema is exactly 3.5.1-shaped. Skip if anyone created an OCR template you want to keep.
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- sh -c 'cd /usr/src/paperless/src && python3 manage.py migrate documents 0030_note_format'
#    expect "Unapplying documents.0031_ocrtemplate_ocrtemplatezone... OK". If skipped, the two
#    tables stay; 3.5.1 has no model for them and ignores them (harmless, re-used on re-upgrade).
# 2. tag back to 3.5.1 on BOTH files; leave the TEMPORARY timeout/probe in place
#    (3.5.1 sees schema_version 5 != 4 and rebuilds the index again on start):
sed -i '' 's/^      tag: "3\.6\.3"$/      tag: "3.5.1"/' "$HR"
sed -i '' 's#image: ghcr.io/paperless-ngx/paperless-ngx:3\.6\.3$#image: ghcr.io/paperless-ngx/paperless-ngx:3.5.1#' "$VAL"
git diff --stat -- "$HR" "$VAL"     # expect 1/1 line each
printf 'revert(paperless): back to 3.5.1 (plan scan-inbox-validator-3.6.1 R1)\n\nKeeps the temporary startup budget for the 3.5.1 index rebuild.\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\n' > /tmp/plx363-rb.txt
git commit --only "$HR" "$VAL" -F /tmp/plx363-rb.txt && git log -1 --format=%s && git show --stat HEAD && git push
# 3. once the 3.5.1 pod is Ready: delete the HMAC-signed Django cache keys 3.6.3 wrote
#    (3.5.1's plain pickle serializer cannot read them). Celery/broker keys are NOT ':1:*'.
kubectl exec -n office deploy/paperless-redis -- sh -c 'redis-cli --scan --pattern ":1:*" | wc -l'
kubectl exec -n office deploy/paperless-redis -- sh -c 'redis-cli --scan --pattern ":1:*" | xargs -r redis-cli del'
kubectl exec -n office deploy/paperless-redis -- sh -c 'redis-cli --scan --pattern ":1:*" | wc -l'   # expect 0
# 4. then restore the stock budget exactly as step 3.6 (same python; the file then equals pre-plan origin/main).
```
(Measured 2026-12-16: `redis-cli` in the paperless-redis pod answers without an
explicit `-a`; `--scan --pattern ":1:*"` returned 0 keys on 3.5.1.)
Confirm R1: 4.1 imageIDs end `8508853b...`; 4.3 prints `INDEX_SCHEMA 4`,
`REBUILD_MARKER False`, `INDEX_DOCS` == `DB_LIVE`; 4.2 head `0030_note_format` (or
`0031...` if step 1 was skipped). Then the log gate, judged only from the moment step 3
finished (the 3.5.1 pod may log UnpicklingError before the keys are gone), after one mail
cycle and before 2.4:
`PLOG | /usr/bin/python3 "$W/logclass.py" gate-run "<UTC time step 3 finished>" "$W/logbase-3.5.1.json"`
-> `LOGS-OK` (an UnpicklingError here means step 3 missed keys: re-run it). Last, 2.4 and
2.5 as baseline.

**R2 -- restore the in-window dump (~25 min; loses DB rows written after 3.1)**
```bash
DUMP=$(cat ~/backups/paperless-db/LATEST-pre-3.6.3); ls -l "$DUMP"
W=~/backups/paperless-db; GR=kubernetes/apps/office/paperless-ngx/app
# 1. record what will be lost (documents ingested after the dump; their ORIGINAL
#    files stay on the CIFS media share and can be re-consumed afterwards):
MAXDOC=$(awk '$1=="maxdoc"{print $2}' "$W/pre-3.6.3-baseline.txt")
kubectl exec -n office deploy/paperless-db -- sh -c "mariadb -uroot -p\"\$MARIADB_ROOT_PASSWORD\" -N paperless -e 'SELECT id, original_filename FROM documents_document WHERE id > $MAXDOC'" 2>/dev/null | tee "$W/post-dump-docs-363.txt"
# 2. stop the app writing (Flux would scale it back, so suspend first):
flux suspend kustomization paperless-ngx -n office
flux suspend helmrelease paperless-ngx -n office
kubectl scale deploy paperless-ngx scan-inbox-validator -n office --replicas=0
kubectl wait --for=delete pod -n office -l app.kubernetes.io/name=paperless-ngx --timeout=180s
# 3. restore (the dump carries DROP DATABASE IF EXISTS / CREATE DATABASE / USE):
kubectl exec -i -n office deploy/paperless-db -- sh -c 'mariadb --default-character-set=utf8mb4 -uroot -p"$MARIADB_ROOT_PASSWORD"' < "$DUMP"
# 4. verify BEFORE starting the app: same 13 fingerprint lines as the restore proof took from this dump
sed -e "s/@S@/paperless/g" -e "s/@M@/$(cat "$W/fp-mailmax.txt")/g" "$W/fp.sql" | \
  kubectl exec -i -n office deploy/paperless-db -- sh -c 'mariadb --default-character-set=utf8mb4 -N -uroot -p"$MARIADB_ROOT_PASSWORD"' > "$W/fp-r2.txt"
diff "$W/fp-dump.txt" "$W/fp-r2.txt" && echo R2-DATA-OK      # not OK -> do not start the app; next restore source below
# 5. put 3.5.1 into git: R1 step 2 (skip it if R1 already pushed that commit; budget stays raised). Then
#    wait until Flux HAS that commit. Resuming earlier would re-apply 3.6.3 and migrate the restored DB again.
RB=$(git log -1 --format=%H -- "$GR/helmrelease.yaml"); git show "$RB:$GR/helmrelease.yaml" | grep -c '^      tag: "3.5.1"$'   # must print 1
for i in $(seq 1 30); do
  REV=$(kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}'); REV=${REV##*:}
  git fetch -q origin; git merge-base --is-ancestor "$RB" "$REV" && { echo FLUX-HAS-REVERT; break; }; sleep 10
done      # no FLUX-HAS-REVERT -> do not resume; fix the source first
flux resume kustomization paperless-ngx -n office
kubectl get helmrelease paperless-ngx -n office -o jsonpath='{.spec.values.image.tag}{"\n"}'     # must print 3.5.1 before the next line
flux resume helmrelease paperless-ngx -n office
# 6. scale back EXPLICITLY. Helm patches the difference between two releases, so an unchanged
#    `replicas: 1` is not guaranteed to undo the manual scale to 0:
kubectl scale deploy paperless-ngx scan-inbox-validator -n office --replicas=1
for i in $(seq 1 60); do
  R=$(kubectl get deploy paperless-ngx scan-inbox-validator -n office -o jsonpath='{range .items[*]}{.spec.replicas}/{.status.readyReplicas}/{.spec.template.spec.containers[0].image} {end}')
  echo "$R"; [ "$R" = "1/1/ghcr.io/paperless-ngx/paperless-ngx:3.5.1 1/1/ghcr.io/paperless-ngx/paperless-ngx:3.5.1 " ] && { echo R2-READY; break; }; sleep 10
done      # no R2-READY within 10 min = R2 has FAILED: page the operator, paperless is down
flux get kustomizations -n office | grep paperless; flux get helmreleases -n office | grep paperless   # both Ready True, Suspended False
# 7. R1 step 3 (cache keys), the "Confirm R1" checks, then R1 step 4 (restore stock budget).
```
If the in-window dump is unusable, the nightly `db-dump-paperless-db` output on
the NAS is next (loses up to a day), then the Longhorn backup of
`paperless-db-data` (whole-volume restore per `docs/sops/longhorn.md`). After R2,
re-consume the files listed in `post-dump-docs-363.txt` (paperless-agent).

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
- **conflicts_with:** reasons are on the frontmatter lines. None of the eleven plans lists
  this one yet; the scheduler checks both directions, so one side is enough, but the
  README asks for both.
- **Slot (suggestion, `window` stays null):** HUMAN-GATED because `capability_change` is
  true, so it needs an attended window and a GO. From the plans' `window:` lines on
  2026-12-22, every attended slot up to sun-attended:2027-01-10 is exclusive, too full or
  holds a conflicting plan, and sat-attended:2027-01-16 holds `redis-fleet-8.12.2`.
  First fit: **sun-attended:2027-01-17**. Earlier: an attended on-demand NOW run.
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
  3. `docs/sops/paperless.md` §6a.2 greps the log for a bare `1366`, which also matches
     task ids. Use `(1366,`.
