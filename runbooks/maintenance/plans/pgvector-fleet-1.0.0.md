---
plan_id: pgvector-fleet-1.0.0
component: pgvector                    # coverage group pgvector-fleet-1.0.0 (image-fleet, 8 members): databases/postgresql (shared server, DATA),
                                       # databases/{ninth-banner-5-feedback-db-init-v1a, ninth-banner-feedback-db-init-v1b, ninth-banner-preview-feedback-db-init-v1a,
                                       # oc8-db-init-v1b, sweep-history-init-v9b} (one-shot psql Jobs), office/affine-pg + office/sure-pg (app-template HRs, DATA)
pr: 707                                # Renovate #707 "feat(container)!: Update pgvector/pgvector ( 0.8.7 -> 1.0.0 )" (opened 2026-12-08T23:50Z), all 8 hunks verified with
                                       # `gh pr diff 707` 2026-12-09. DO NOT MERGE IT: it moves every member to the bare `1.0.0-pg16` tag, which upstream re-pointed at
                                       # Debian TRIXIE (glibc 2.41). This plan delivers the same version on the `-bookworm` variant by direct edit (section 1.2).
kind: image
current: "0.8.7-pg16"                  # all 8 run pgvector/pgvector:0.8.7-pg16@sha256:484e8380... (index; = 0.8.7-pg16-bookworm), PostgreSQL 16.16 (pgdg12), glibc 2.36
target: "1.0.0-pg16-bookworm"          # pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f8... (index, Docker Hub 2026-12-08T09:59Z; amd64 child 528ab4ba...),
                                       # PG_VERSION=16.16-1.pgdg12+1 - the SAME PostgreSQL build as today; only the pgvector library changes.
update_type: major                     # pgvector 0.8 -> 1.0 (Renovate `feat!`). PostgreSQL major/minor unchanged (16.16 -> 16.16).
risk: medium                           # three data-bearing servers restart (one is shared by 7 databases incl. the sweep's own sweep_history); on-disk formats are
                                       # identical both ways (section 1.3), so revert is complete. Not low: a .so that fails to preload keeps the shared server down until reverted.
est_duration_min: 50                   # IN-WINDOW: pre-checks + 3 logical dumps 12 | stage 1 postgresql 8 | stage 2 five Jobs 6 | stage 3 affine-pg 6 | stage 4 sure-pg 6 |
                                       # verification 7 | close-out 5. The three restore proofs (2.0, ~25 min serial: actual volume data 0.76 / 0.65 / 0.89 GB,
                                       # measured 2026-12-12) do NOT fit 50+25 into the 70 schedulable min of nightly/sat. They are a PRE-WINDOW PREREQUISITE
                                       # with an on-disk pass record that the window agent checks at 2.0b (three RESTORE PROVEN lines run < 24h ago); no record = DEFER.
needs_reboot: false
touches:
  namespaces: [databases, office]
  resources:
    - deployment/databases/postgresql                  # image; strategy RollingUpdate maxSurge 0 / maxUnavailable 1 (= recreate); pod restarts once
    - pvc/databases/postgresql-data-5g                 # longhorn-static 5Gi, PV/volume postgresql-data-5g; detaches + re-attaches, contents untouched
    - job/databases/ninth-banner-5-feedback-db-init-v1a        # pruned -> recreated as ...-v1b (rename; Job .spec.template immutable)
    - job/databases/ninth-banner-feedback-db-init-v1b          # pruned -> recreated as ...-v1c
    - job/databases/ninth-banner-preview-feedback-db-init-v1a  # pruned -> recreated as ...-v1b
    - job/databases/oc8-db-init-v1b                            # pruned -> recreated as ...-v1c
    - job/databases/sweep-history-init-v9b                     # pruned -> recreated as ...-v9c
    - kustomization/databases/postgresql
    - kustomization/databases/ninth-banner-5-feedback-db
    - kustomization/databases/ninth-banner-feedback-db
    - kustomization/databases/ninth-banner-preview-feedback-db
    - kustomization/databases/oc8-db
    - kustomization/databases/sweep-history
    - helmrelease/office/affine-pg                     # app-template 5.3.0; image tag only
    - deployment/office/affine-pg                      # strategy Recreate; pod restarts once
    - pvc/office/affine-pg-data                        # longhorn-static 20Gi, Longhorn volume pvc-27866fc8-77df-4fe6-8397-e69f3fa0fa7d
    - helmrelease/office/sure-pg                       # app-template 5.3.0; image tag only
    - deployment/office/sure-pg                        # strategy Recreate; pod restarts once
    - pvc/office/sure-pg-data                          # longhorn 20Gi, Longhorn volume pvc-bd4b4e52-0a71-4690-aade-ad99b1cddfe6
    - kustomization/office/affine
    - kustomization/office/sure
    # CLIENTS that lose their database for one restart and must reconnect (not edited). Measured from pg_stat_activity 2026-12-09:
    - database/postgresql:{oc8, sweep_history, nocodb, pellets, ninth_banner_feedback, ninth_banner_5_feedback, ninth_banner_preview_feedback}
    - deployment/ai/oc8-*                              # oc8 backend/workers (database oc8)
    - deployment/databases/nocodb
    - deployment/monitoring/grafana                    # sweep_history datasource (sweep_reader)
    - cronjob/databases/sweep-heartbeat                # `17 */6 * * *` timeZone Europe/Berlin (00:17/06:17/12:17/18:17 local); writes sweep_history
    - deployment/office/affine*, deployment/office/sure-web, deployment/office/sure-worker
  shared:
    - postgresql                       # the shared databases/postgresql server: 7 application databases, including sweep_history (the window's own ledger)
    - sweep-history                    # findings/window/plan ledgers; policy-cli and maintenance-plan.py lose their DB for ~1 min in stage 1
    - monitoring                       # section 4 reads Prometheus (the window's instrument)
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): nocodb-2026.10.1, coredns-1.50.5
  # The window's instrument:
  - kube-prometheus-stack-94.7.1       # draft, exclusive (already names this plan): replaces kube-state-metrics, the source of the kube_pod_status_ready /
                                       # kube_job_status_succeeded CONTROLs in section 4. (Replaces the superseded kube-prometheus-stack-94.5.0.)
  # Same shared postgresql server:
  # One database event per namespace per window (attribution) + office plans that restart this plan's gate subjects:
  - redis-fleet-8.12.2                 # draft (already names this plan): restarts office/affine-redis + office/sure-redis and forces a sure-worker restart,
                                       # which trips the 4.3 "AFFiNE pods restart count unchanged" and 4.4 "sure-web / sure-worker no new restarts" gates
  - mealie-3.32.0                      # draft, window null (re-planned in place to v3.33.0 on 2026-12-14; names this plan, reciprocal):
                                       # dump/restore + Alembic migration of mealie-pg in office
  - nextcloud-notify-push-35.0.4       # draft (names this plan: office namespace): occ migrations + Mail gate in office, one office DB event per window
  # Other plans whose gates read this plan's servers / namespace (both name this plan):
  - grafana-14.9.0                     # draft: its datasource-health gate reads the pellets / sweep datasources on the shared postgresql
  - pgadmin-9.20.0                     # draft: its 4.5 connection smoke opens postgresql.databases, which stage 1 restarts
  # Same `databases` namespace (6.1 "no other plan touches databases after stage 1 starts"; neither names this plan yet):
  - superset-0.23.1                    # draft: chart bump in databases (superset-init-db Job also carries app.kubernetes.io/component=init there)
  - memgraph-3.15.0                    # draft: image bump in databases
  # Platform serialisation:
  - longhorn-1.13.0                    # exclusive: engine upgrade under all three volumes; the restore proofs need a quiet backup target
  - talos-linux-1.14.6                 # exclusive: node roll; all three servers run on k8s-nuc14-01
  - helm-drift-detection               # vetted sat-attended:2026-12-19: switches drift detection on every HelmRelease incl. affine-pg / sure-pg
  - flux-oci-chart-sources             # vetted sun-attended:2026-12-20: re-sources app-template charts (affine-pg / sure-pg use bjw-s app-template)
  - flux-fleet-0.65.0                  # draft: moves the Flux distribution; stage 2 depends on Flux pruning the 5 old Jobs and creating the
                                       # renamed ones, and stages 1-4 roll back via git revert -> Flux. Same night = a failed prune is unattributable.
  # Clients of the shared postgresql (added 2026-12-12, review):
  - float-tag-pinning                  # status blocked (Batch O, ai/oc8 init images, not yet planned); does NOT name this plan. Kept one-way:
                                       # once re-planned it rolls ai/oc8 backend/workers, clients of the shared postgresql that stage 1
                                       # restarts, so same-night oc8 health gates would be unattributable
                                       # tooling) reconnects after stage 1 by Service DNS; nocodb-2026.10.1 and float-tag-pinning declare it for
                                       # the same reason
  # Dropped 2026-12-12 (reviewer): postgres-fleet-19.0 (status executed - db-dump clients already on 19.0) and
  # postgres-fleet-18.7-bookworm (status superseded). plan-refine 2026-12-12: dead ref(s) redis-fleet-8.12.1 pruned.
exclusive: false
security_ref: null                     # not security-driven, and it does NOT clear the open AR-104 image-scan finding F-50232c7f: checked 2026-12-12 against
                                       # the target digest and against the trixie variant - neither 1.0.0 variant resolves it. Detail stays in the DB; section 6.4.
capability_change: false               # same PostgreSQL build, same extension catalog version (NO ALTER EXTENSION in this plan), no feature/route/permission/exposure change.
                                       # pgvector 1.0 flips two query defaults (HNSW iterative scan on; IVFFlat probes sqrt(lists)); measured 2026-12-09 they reach no
                                       # user-visible path here: 0 IVFFlat indexes anywhere, HNSW only on AFFiNE's 5 embedding tables holding 2 rows (section 1.4).
rollback_class: git-revert             # on-disk formats proven identical 0.8.7 <-> 1.0.0 (HNSW_VERSION/IVFFLAT_VERSION 1, page/tuple/type structs byte-identical, section 1.3)
                                       # and the extension catalogs are NOT upgraded, so reverting the image is complete. Dumps + Longhorn backups are the floor for a data fault.
backup_gate: "Before stage 1 (section 2.6): pg_dump -Fc of EVERY non-template database on each of the three servers, streamed from the LIVE pod to
  ~/backups/pgvector-fleet-1.0.0/<server>/<db>.dump on the Mac; each archive non-empty and `pg_restore -l` (run in the pod against the
  copied-back file, EVERY dump file) lists >= 1 TABLE DATA entry for every database that has user tables (only `postgres` has none and
  prints 0, measured 2026-12-14). PLUS a Completed Longhorn Backup CR < 24h old for each
  of postgresql-data-5g, pvc-27866fc8-77df-4fe6-8397-e69f3fa0fa7d (affine-pg) and pvc-bd4b4e52-0a71-4690-aade-ad99b1cddfe6 (sure-pg), read
  from the Backup CR itself (volume.status.lastBackupAt can lag a cycle). Any miss = NO-GO."
restore_proof: "Section 2.0 (PRE-WINDOW prerequisite, < 24h before the window; pass record checked in-window at 2.0b; reads the backup target only): runbooks/backup-restore-proof.py restores the newest Completed Longhorn
  backup of each of the three volumes into a SCRATCH volume and boots it with the TARGET image pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f8...
  - for postgresql-data-5g ONLY this also proves the 1.0.0 vector.so preloads (shared_preload_libraries=vector there) on a copy of the real
  PGDATA before the live server sees it. affine-pg and sure-pg have an EMPTY shared_preload_libraries (measured 2026-12-14), so their proofs
  never load vector.so; for those two the library check is the live vector queries of gates 4.3 / 4.4.
  Smoke tables: sweep_history.sweep_findings (postgresql), sync_active_users_minutely (affine), rule_runs (sure). RESTORE PROVEN x3 or NO-GO."
finding_refs: [F-2ce7475a, F-abc2af59, F-2d3724bc, F-f3e4efda, F-2ef6f82a, F-1bd02697, F-b66ca10b, F-49b0613f, F-ed3b8466, F-002a65ce, F-14bb1e58, F-5b846265, F-4a15827f]
                                       # Added 2026-12-12 (review), both re-read with `finding show`, both status `new`, unresolved:
                                       # F-5b846265 - "pgvector 1.0.0 (PR #707 ...) has no window plan" (version, first_seen 2026-12-09 11:45Z);
                                       #   this plan IS that remedy. Its metadata.consumers lists exactly the 8 members above (the title's "9" is
                                       #   an overcount). Deliberate deviation from its action text: it suggests `ALTER EXTENSION vector UPDATE`;
                                       #   this plan leaves the catalogs alone to stay git-revertable (section 1.5 / 6.4).
                                       # F-4a15827f - "nightly 2026-10-17 Step 0 batch auto-reverted: PR #362 ... immutable Job
                                       #   ninth-banner-feedback-db-init-v1 with no rename" (plan, first_seen 2026-10-17); same immutable-Job revert
                                       #   family as F-002a65ce / F-14bb1e58; its action names the now-retired plan
                                       #   ninth-banner-feedback-db-init-v1-0.8.7, and this plan delivers the Job-rename path it prescribes (3.2).
                                       # Re-queried 2026-12-12 (sweep_findings by id): the 8 open `version` findings for exactly this upgrade, one per member
                                       # (first_seen 2026-12-09 11:42Z, status unchanged): F-2ce7475a postgresql, F-abc2af59 affine-pg, F-2d3724bc sure-pg,
                                       # F-f3e4efda sweep-history-init-v9b, F-2ef6f82a oc8-db-init-v1b, F-1bd02697 ninth-banner-feedback-db-init-v1b,
                                       # F-b66ca10b ninth-banner-5-feedback-db-init-v1a, F-49b0613f ninth-banner-preview-feedback-db-init-v1a. Their titles name
                                       # the bare `1.0.0-pg16` (trixie) tag; this plan delivers the same pgvector version on -bookworm (section 1.2).
                                       # Queried 2026-12-09 (`finding list --grep pgvector --all`, `--grep ninth-banner`, `finding show`):
                                       # F-ed3b8466 - the ninth-banner-feedback-db-init plan the 23ebada2 hold points at is gone from the tree; this plan is its owner now.
                                       # F-002a65ce / F-14bb1e58 - the immutable-Job revert-loop findings for the ninth-banner-feedback-db pgvector bump; this plan
                                       #   delivers that bump by the Job-rename path they prescribe.
                                       # NOT claimed (context): F-2f4cd8e2 (deny-rule paths miss oc8-db/sweep-history Jobs), F-63bfde8b / F-793d72d5 (auto-update
                                       #   tooling) - their remedies are policy/tooling changes, not this upgrade. F-793d72d5 re-read 2026-12-14 (`finding show`:
                                       #   status new, component auto-update, action "auto-update.py/coverage.py: exclude a PR whose dep is the target of an open
                                       #   vetted plan, and/or flag a PR touching a kind:Job image as a structural change"): stays OPEN after this plan; F-50232c7f (AR-104 image scan) - this upgrade
                                       #   does not clear it (security_ref comment, section 6.4).
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "sat-attended:2027-01-30"   # 2026-12-14 final scheduler: attended, operator GO required at the window (risk medium: attended although class AUTO-NIGHT/pre-approved; slotted explicitly so it is not auto-placed into nightly); ALONE in the slot: nearly every open plan declares touches.shared monitoring, and a shared slot raises an INTERFERENCE warning (SOP maintenance-windows Test 3)
                                       # "risk medium (needs low)" and the unattended nightly dispatcher applies only LOW-risk plans. Either
                                       # sat-attended (2.0 proofs run within 24h before the window, 50 min in-window) or sun-attended (2.0 run
                                       # in-window: 50 + 25 = 75 of 180 min). Section 6.1.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/immutable-job-image-bumps.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-09"
premises:
  # One allowed read each. Every one measured against the live cluster / working tree on 2026-12-09.
  - id: postgresql-on-current-image
    why: Stage 1 replaces exactly this string. Anything else means PR 707 merged or a hand edit got there first; re-read, do not force.
    run: kubectl get deploy postgresql -n databases -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"
  - id: affine-pg-on-current-image
    why: Same, for stage 3.
    run: kubectl get deploy affine-pg -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"
  - id: sure-pg-on-current-image
    why: Same, for stage 4.
    run: kubectl get deploy sure-pg -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"
  - id: repo-old-pin-in-all-8-files
    why: The section 3 seds/script each assert one hit per file; 8 files must still carry the old pin. Fewer = partly landed already.
    run: grep -rl '0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f' kubernetes/apps | wc -l
    expect_exact: "8"
  - id: repo-job-names-current
    why: The stage 2 script renames exactly these five names; a different suffix means another rename landed and the new suffixes must be re-derived.
    run: 'grep -rhoE ''name: [a-z0-9-]+-init-v[0-9]+[a-z]?'' kubernetes/apps/databases --include=init-job.yaml | sort | tr ''\n'' '' '''
    expect_exact: "name: ninth-banner-5-feedback-db-init-v1a name: ninth-banner-feedback-db-init-v1b name: ninth-banner-preview-feedback-db-init-v1a name: oc8-db-init-v1b name: sweep-history-init-v9b"
  - id: postgresql-no-surge
    why: RWO volume, one replica. maxSurge must be 0 or the roll can wedge on Multi-Attach (docs/sops/longhorn-rwo-multi-attach.md).
    run: kubectl get deploy postgresql -n databases -o jsonpath='{.spec.strategy.rollingUpdate.maxSurge}'
    expect_exact: "0"
  - id: office-pg-recreate
    why: Same guarantee for affine-pg and sure-pg.
    run: kubectl get deploy affine-pg sure-pg -n office -o jsonpath='{.items[*].spec.strategy.type}'
    expect_exact: "Recreate Recreate"
  - id: postgresql-ready
    why: Baseline. A server already down makes every gate in section 4 meaningless.
    run: kubectl get deploy postgresql -n databases -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: office-pg-ready
    why: Baseline for affine-pg and sure-pg.
    run: kubectl get deploy affine-pg sure-pg -n office -o jsonpath='{.items[*].status.readyReplicas}'
    expect_exact: "1 1"
  - id: databases-kustomizations-ready
    why: All six Kustomizations that apply the stage 1/2 files must be Ready, or a failure after the push cannot be attributed to this change.
    run: kubectl get kustomization postgresql ninth-banner-5-feedback-db ninth-banner-feedback-db ninth-banner-preview-feedback-db oc8-db sweep-history -n databases -o jsonpath='{.items[*].status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True True True True True True"
  - id: office-releases-ready
    why: Same for the two HelmReleases of stages 3/4.
    run: kubectl get helmrelease affine-pg sure-pg -n office -o jsonpath='{.items[*].status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True True"
---

# pgvector-fleet-1.0.0 — pgvector 0.8.7 -> 1.0.0 on all 8 members, on the `-bookworm` variant

## 1. Summary & why held

**What changes.** The `pgvector/pgvector` image moves from `0.8.7-pg16` to
`1.0.0-pg16-bookworm` (digest-pinned) on all eight members of the fleet: the
shared `databases/postgresql` server (7 application databases), the five
one-shot init Jobs that talk to it, and the two dedicated servers
`office/affine-pg` and `office/sure-pg`. The extension catalogs are **not**
upgraded (`ALTER EXTENSION` is deliberately out of scope; 1.5).

**Why it was held.** Three independent gates, all correct:

1. **Major** (Renovate `feat(container)!`, 0.8 -> 1.0) on a stateful engine
   image: `auto-update-policy.yaml` stateful rule `*pgvector*` ("a same-tag
   rebuild can move the extension version under live data").
2. **Immutable Jobs.** Five members are `batch/v1` Jobs. Their
   `.spec.template` is immutable and they carry no
   `kustomize.toolkit.fluxcd.io/force` annotation, so a bare tag bump makes
   the six databases Kustomizations fail their dry-run. This is the exact
   failure that merged-and-reverted the 0.8.7 bump four times in October
   (#238, #316, #340, #362; findings F-002a65ce, F-14bb1e58, F-793d72d5) and
   needed the `2807a8a45` rename after the #463 digest re-pin. Delivery is the
   `vN` rename convention of `docs/sops/immutable-job-image-bumps.md`.
   F-002a65ce / F-14bb1e58 are claimed and closed by this plan (3.5).
   F-793d72d5 is cited only as history and **stays open**: it is the
   tooling-side record of #238 (component `auto-update`), and its action is an
   `auto-update.py` / `coverage.py` change (exclude a PR whose dep is an open
   plan's target, route kind:Job image bumps to the PLAN lane), which this
   upgrade does not deliver.
3. `plan-generate` refused the template path (six manifests pin the tag
   under `databases`).

### 1.1 Upstream evidence (pgvector CHANGELOG 1.0.0, 2026-12-08, and README "Upgrade Notes / 1.0")

Quoted items that matter here:

- "Enabled iterative index scans by default for HNSW" — README: "this can
  cause a performance regression for queries with a distance filter ...
  Before upgrading, update these queries to use a materialized CTE ... Or you
  can disable iterative index scans by default
  `ALTER DATABASE dbname SET hnsw.iterative_scan = off;`"
- "Changed default probes to `sqrt(lists)` for IVFFlat"
- "Added asynchronous I/O for indexes" — README: make sure
  `effective_io_concurrency` is set correctly.
- "Fixed index scans being used without `LIMIT`"
- "Switched to compiling for portability by default"
- **"Updated Docker tags to use Trixie by default"** — README: "Docker tags
  now use Trixie by default to match the Postgres image. Tags for Bookworm
  are still supported."
- "Dropped support for Postgres 13 and 14" (we run 16).

Upgrade procedure (README "Upgrading"): install the new version, then
`ALTER EXTENSION vector UPDATE;` per database. The 0.8.7 -> 1.0.0 script
(`sql/vector--0.8.7--1.0.0.sql`) contains exactly one statement:
`CREATE FUNCTION vector_dims(sparsevec) ...`.

### 1.2 The trap in PR #707: the bare tag changed operating system

Measured against Docker Hub 2026-12-09:

| tag | index digest | base | PG_VERSION |
|---|---|---|---|
| `0.8.7-pg16` (live) | `484e8380...` | **bookworm** (= `0.8.7-pg16-bookworm`) | `16.16-1.pgdg12+1` |
| `1.0.0-pg16` (PR #707) | `e6d8e5e3...` | **trixie** (= `1.0.0-pg16-trixie`) | `16.16-1.pgdg13+1` |
| `1.0.0-pg16-bookworm` (this plan) | `074426f8...` | bookworm | `16.16-1.pgdg12+1` |

All three servers run glibc 2.36 today, every database is `en_US.utf8` with
`datcollversion = 2.36` (measured on all 15 databases). Merging #707 moves
them to trixie's glibc 2.41 under unchanged data: PostgreSQL then reports a
collation version mismatch on every database, and any text index whose sort
order changed between the two glibc versions is silently mis-ordered until
`REINDEX` + `ALTER DATABASE ... REFRESH COLLATION VERSION`. That is a separate,
forward-only migration, not part of a pgvector bump. **This plan pins the
`-bookworm` variant**, which is the same PostgreSQL build byte-for-byte at the
OS layer as today, so the only thing that changes is the pgvector library.
The trixie move is left for an operator decision (6.4).

### 1.3 Data compatibility, proven (not assumed)

Source tarballs of v0.8.7 and v1.0.0 compared 2026-12-09:

- `HNSW_VERSION 1`, `HNSW_MAGIC_NUMBER 0xA953A953`, `IVFFLAT_VERSION 1`,
  `IVFFLAT_MAGIC_NUMBER 0x14FF1A7` in both; `HnswMetaPageData`,
  `HnswElementTupleData`, `IvfflatMetaPageData` struct definitions identical;
  the `Vector`, `HalfVector`, `SparseVector` storage structs identical. Index
  pages and column values written by either version are read by the other.
- Every C symbol referenced by the installed catalogs (104 in database
  `postgres` at catalog 0.8.1, 104 in `oc8` at 0.8.6) is declared
  `PG_FUNCTION_INFO_V1` in 1.0.0. v0.8.7 and v1.0.0 both declare exactly
  105 `PG_FUNCTION_INFO_V1` symbols and the two sets are identical
  (re-measured 2026-12-12 from the tag tarballs: `sort -u` of both lists,
  `diff` empty). `sparsevec_vector_dims` already exists in 0.8.7
  (`src/sparsevec.c:1064`); 1.0.0 adds only the SQL-level wrapper
  `CREATE FUNCTION vector_dims(sparsevec)` (`sql/vector--0.8.7--1.0.0.sql`),
  which binds to that pre-existing symbol. Negative control: an injected
  fake symbol was reported missing by the same comparison. So the 1.0.0 `.so` serves the old
  catalogs without `ALTER EXTENSION`, exactly as the 0.8.7 `.so` has served
  0.8.1/0.8.6 catalogs for months.

### 1.4 Where 1.0's behaviour changes could reach (measured 2026-12-09)

| server / db | catalog | vector columns | HNSW | IVFFlat |
|---|---|---|---|---|
| postgresql / postgres | 0.8.1 | 0 | 0 | 0 |
| postgresql / oc8 | 0.8.6 | 2 (`kb_chunk`, `memory_record`; both 0 rows) | 0 | 0 |
| postgresql / nocodb, pellets, sweep_history, 3x ninth_banner_* | none | 0 | 0 | 0 |
| affine-pg / affine | 0.8.1 | 5 | 5 (2 rows total, zero-norm vectors) | 0 |
| sure-pg / sure | 0.8.6 | 1 (`vector_store_chunks`, 0 rows) | 0 | 0 |

No IVFFlat index exists, so the probes default is inert. The HNSW
iterative-scan default can only affect AFFiNE's embedding search over 2 rows.
No `hnsw.iterative_scan` / `ivfflat.probes` pin is needed.
`effective_io_concurrency` is 1 on the shared server; async I/O only changes
how index pages are prefetched.

### 1.5 Explicitly NOT in this plan

- `ALTER EXTENSION vector UPDATE` (catalogs stay at 0.8.1 / 0.8.6). It is
  forward-only (pgvector ships no downgrade scripts) and would turn this
  git-revert plan into a one-way. Not needed for function (1.3).
- The Debian trixie / glibc 2.41 move (6.4).
- `ai/oc8` HelmRelease's own `pgvector/pgvector:pg15` pin (different
  PostgreSQL major, not in PR #707, not a member of this group).

## 2. Pre-checks

Run from the repo root on the Mac (zsh). Any FAIL = NO-GO.

**2.0 PRE-WINDOW PREREQUISITE (within 24 h before the window start): restore proofs with the TARGET image.**
Not in `est_duration_min`: ~25 min serial (volume data 0.76 / 0.65 / 0.89 GB,
measured 2026-12-12; ~9 min per restore on comparable volumes) would push the
plan to ~75 min, past the 70 schedulable min of nightly / sat-attended.
**Owner:** whoever stamps `window:` on this plan (the scheduling session /
operator) runs this block in the ops console within 24 h before a
**sat-attended** start (09:00 Berlin), outside the Longhorn
`daily-backup-all-volumes` run (RecurringJob `0 23 * * *` UTC writes the same
backup target; measured 23:00–23:11Z on 2026-12-10/11, the whole job can run
~30 min): i.e. Friday after ~00:45 CET or Saturday morning before 09:00, once
the night's Backup CRs for the three volumes show `Completed` with today's
`backupCreatedAt` (the 2.6 Longhorn loop). Each proof writes a pass record under
`~/backups/pgvector-fleet-1.0.0/`, which the window agent checks at **2.0b**;
it never runs the proofs itself in a sat slot. (Not nightly: this plan is
risk medium and the unattended nightly dispatcher applies only LOW-risk plans; 6.1.)

**Scope of what the proof proves.** On `postgresql-data-5g` the restored
PGDATA has `shared_preload_libraries = vector`, so its boot loads the 1.0.0
`vector.so`. On `affine-pg` and `sure-pg` `SHOW shared_preload_libraries` is
EMPTY (measured 2026-12-14), so their proofs prove the data restores and
boots under the target image but **never load `vector.so`**; for those two
servers the library check is the live vector queries of gates 4.3
(`ai_workspace_embeddings` distance/dims read, `pg_available_extensions`)
and 4.4 (`'[1,2,3]'::vector <-> '[1,2,4]'::vector` → `1`). Reads the Longhorn
backup target only; scratch objects only. Run one at a time (the tool refuses
to start over another run's leftovers).

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"
IMG='pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281'
R=~/backups/pgvector-fleet-1.0.0; mkdir -p $R
stamp(){ echo "PROOF-RUN-AT: $(date -u +%Y-%m-%dT%H:%M:%SZ) IMAGE: $IMG"; }
{ stamp; python3 runbooks/backup-restore-proof.py --volume postgresql-data-5g --image "$IMG" \
  --superuser postgres --smoke-table sweep_history.sweep_findings 2>&1; } | tee $R/restore-proof-postgresql.log
AU=$(kubectl get secret affine-secret -n office -o jsonpath='{.data.DB_USERNAME}' | base64 -d)
AD=$(kubectl get secret affine-secret -n office -o jsonpath='{.data.DB_DATABASE}' | base64 -d)
{ stamp; python3 runbooks/backup-restore-proof.py --volume pvc-27866fc8-77df-4fe6-8397-e69f3fa0fa7d --namespace office \
  --image "$IMG" --superuser "$AU" --smoke-table "$AD.sync_active_users_minutely" 2>&1; } | tee $R/restore-proof-affine-pg.log
SU=$(kubectl get secret sure-secret -n office -o jsonpath='{.data.DB_USERNAME}' | base64 -d)
SD=$(kubectl get secret sure-secret -n office -o jsonpath='{.data.DB_DATABASE}' | base64 -d)
{ stamp; python3 runbooks/backup-restore-proof.py --volume pvc-bd4b4e52-0a71-4690-aade-ad99b1cddfe6 --namespace office \
  --image "$IMG" --superuser "$SU" --smoke-table "$SD.rule_runs" 2>&1; } | tee $R/restore-proof-sure-pg.log
```

PASS = three `RESTORE PROVEN:` lines with a non-zero row count. What a
failure prints: `RESTORE PROOF FAILED: postgres never became ready. tail: ...`
— and for the shared server's proof that tail is the *exact* thing this
proof exists to catch before the live server sees it (`could not load library
".../vector.so"` under `shared_preload_libraries=vector`, which initdb wrote
into the shared server's `postgresql.conf`; `SHOW shared_preload_libraries`
= `vector`, measured; affine-pg / sure-pg: empty, see scope above). `INCONCLUSIVE` (exit 2) is not a PASS — re-run with
the right `--superuser`.

**2.0b IN-WINDOW: the pass record exists, is fresh, and is for the target digest.**

```bash
python3 - ~/backups/pgvector-fleet-1.0.0 <<'EOF'
import sys, pathlib, re, datetime as dt
d = pathlib.Path(sys.argv[1]).expanduser()
DIG = "sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281"
now = dt.datetime.now(dt.timezone.utc); ok = 0
for s in ("postgresql", "affine-pg", "sure-pg"):
    f = d / f"restore-proof-{s}.log"
    t = f.read_text() if f.exists() else ""
    m = re.search(r"^PROOF-RUN-AT: (\S+) IMAGE: (\S+)$", t, re.M)
    p = re.search(r"^RESTORE PROVEN: .*=(\d+) rows$", t, re.M)
    age = (now - dt.datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))).total_seconds() / 3600 if m else None
    good = bool(m and p and m.group(2).endswith(DIG) and age < 24 and int(p.group(1)) > 0)
    ok += good
    print(s, "OK" if good else "MISSING-OR-BAD", "age_h=%s" % (round(age, 1) if age is not None else None))
print("RESTORE-RECORD", "PASS" if ok == 3 else "FAIL")
EOF
```

PASS = last line `RESTORE-RECORD PASS`. Anything else = **DEFER the plan**
(not a failure; nothing has changed yet): record why and leave it for the
next slot. Dry-tested 2026-12-12 on scratch records: a good set prints
`PASS`; each of these prints `FAIL` — a record 50 h old, a record whose
proof line is `RESTORE PROOF FAILED: postgres never became ready ...`, only
2 of 3 files present, and a `RESTORE PROVEN` record made with the OLD
`0.8.7-pg16` image (the digest check). In a sun-attended slot (180
schedulable min) the window agent MAY instead run 2.0 in-window as its first
step (+25 min) and then re-run 2.0b.

**2.1 Premises:** `.venv/bin/python3 runbooks/plan-premises.py pgvector-fleet-1.0.0 --require-premises` → PASS, no `REFUSED`.
`databases-kustomizations-ready` can read `False` transiently during a Flux
reconcile wave (observed at review 2026-12-12: `True False True False True False`,
then all `True` ~2 min later). If that is the ONLY failing premise, wait 2 min
and re-run the whole command once; a second FAIL (or any other premise failing)
= NO-GO. Fail-closed: there is no third try.

**2.2 Target still published, digest unchanged** (upstream re-pushes tags in place):

Registry HEAD, not the Docker Hub tags API (that API returned HTTP 429
"Rate limit exceeded" on 2026-12-12, and the old one-liner then printed a
`KeyError` traceback — a false STOP in an unattended window; registry HEAD
requests are not counted against the pull limit):

```bash
TOK=$(curl -s 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:pgvector/pgvector:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -sI -H "Authorization: Bearer $TOK" -H 'Accept: application/vnd.oci.image.index.v1+json' \
  https://registry-1.docker.io/v2/pgvector/pgvector/manifests/1.0.0-pg16-bookworm | grep -i docker-content-digest
```
PASS = `docker-content-digest: sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281`
(measured 2026-12-12, `HTTP/2 200`). A different digest = upstream rebuilt
the tag; STOP and re-plan (the PG_VERSION may have moved). **No line at all**
= the HEAD did not return 200 (measured: a non-existent tag -> `HTTP/2 404`
with no digest header; a bad token -> no digest header, grep exit 1): retry
once after 2 min, then STOP — an unproven digest is never a PASS.

**2.3 PR #707 still unmerged:** `gh pr view 707 --json state -q .state` → `OPEN` (or `CLOSED`). `MERGED` = STOP.

**2.4 No in-flight reconcile / no Flux failures** on the 8 objects:
`flux get kustomizations -n databases` and `flux get kustomizations -n office`
→ the six databases + `affine` + `sure` rows `Ready True`, none `Reconciling`.

**2.5 Nothing else is writing sweep_history right now:** no sweep run active
(`pgrep -fl sweep-run.py` prints nothing) and the `sweep-heartbeat` CronJob is
not due within 20 min (`kubectl get cronjob sweep-heartbeat -n databases`,
schedule `17 */6 * * *` with `timeZone: Europe/Berlin` — 00:17, 06:17,
12:17, 18:17 local, measured 2026-12-12; no overlap with nightly 03:30 or
sat/sun 09:00 Berlin). The window agent itself must hold its own
ledger writes until gate 4.1 passes (6.2).

**2.6 backup_gate — logical dumps + Longhorn backup age.**

```bash
B=~/backups/pgvector-fleet-1.0.0; mkdir -p $B/postgresql $B/affine-pg $B/sure-pg
# shared server: every non-template database
for db in $(kubectl exec -n databases deploy/postgresql -- psql -U postgres -d postgres -tAc \
    "select datname from pg_database where not datistemplate order by 1"); do
  kubectl exec -n databases deploy/postgresql -- pg_dump -U postgres -Fc -d "$db" > "$B/postgresql/$db.dump"
  echo "$db $(wc -c < "$B/postgresql/$db.dump")"
done
# affine-pg / sure-pg: the application database (name from the same secret as 2.0)
kubectl exec -n office deploy/affine-pg -- sh -c 'pg_dump -U "$POSTGRES_USER" -Fc -d "$POSTGRES_DB"' > $B/affine-pg/app.dump
kubectl exec -n office deploy/sure-pg   -- sh -c 'pg_dump -U "$POSTGRES_USER" -Fc -d "$POSTGRES_DB"' > $B/sure-pg/app.dump
ls -l $B/*/
# archive readable: copy one back and list it IN the pod (same pg_restore major as the dump)
for f in $B/postgresql/*.dump; do
  echo "$(basename "$f" .dump) $(kubectl exec -i -n databases deploy/postgresql -- sh -c 'cat > /tmp/chk.dump && pg_restore -l /tmp/chk.dump | grep -c "TABLE DATA"; rm -f /tmp/chk.dump' < "$f")"
done
kubectl exec -i -n office deploy/affine-pg -- sh -c 'cat > /tmp/chk.dump && pg_restore -l /tmp/chk.dump | grep -c "TABLE DATA"; rm -f /tmp/chk.dump' < $B/affine-pg/app.dump
kubectl exec -i -n office deploy/sure-pg   -- sh -c 'cat > /tmp/chk.dump && pg_restore -l /tmp/chk.dump | grep -c "TABLE DATA"; rm -f /tmp/chk.dump' < $B/sure-pg/app.dump
# Longhorn: newest Completed Backup CR per volume, from the CR itself
for v in postgresql-data-5g pvc-27866fc8-77df-4fe6-8397-e69f3fa0fa7d pvc-bd4b4e52-0a71-4690-aade-ad99b1cddfe6; do
  kubectl get backups.longhorn.io -n storage -l backup-volume=$v \
    -o custom-columns='B:.metadata.name,S:.status.state,AT:.status.backupCreatedAt' --no-headers | sort -k3 | tail -1
done
```

PASS = 8 non-zero dump files on the shared server (one per non-template
database, measured 2026-12-09: postgres, nocodb, oc8, pellets, sweep_history,
3x ninth_banner_*), 2 office dumps; the shared-server loop prints 8 lines
`<db> <n>` and every `n` >= 1 EXCEPT `postgres 0`, the only database without
user tables (measured 2026-12-14, `count(*) from pg_stat_user_tables` per
database: ninth_banner_5_feedback 6, ninth_banner_feedback 7,
ninth_banner_preview_feedback 7, nocodb 205, oc8 71, pellets 10,
sweep_history 11, postgres 0); the affine/sure lines each >= 1. Dry-tested
2026-12-14 on scratch dumps with the identical loop: `pellets 10`,
`postgres 0`, and a 0-byte file printed `pg_restore: error: input file is too
short (read 0, expected 5)` + `0` (the truncated-archive FAIL). Fewer than 8
lines = a dump is missing = FAIL. Each volume's newest
Backup CR `Completed` and `backupCreatedAt` < 24h old (nightly 23:00Z job;
2026-12-08 23:26–23:29Z on the day of planning). What a failure prints:
`0` from `grep -c` (an empty/truncated archive), `error: ... connection to
server` in place of a size, or a Backup row older than 24h / not
`Completed`.

**2.7 Baselines for section 4** (record the outputs in the window log):

```bash
kubectl exec -n databases deploy/postgresql -- psql -U postgres -d sweep_history -tAc "select count(*) from sweep_findings"
kubectl exec -n databases deploy/postgresql -- psql -U postgres -d oc8 -tAc \
  "select default_version||' '||installed_version from pg_available_extensions where name='vector'"
kubectl exec -n office deploy/affine-pg -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from sync_active_users_minutely"'
kubectl exec -n office deploy/affine-pg -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*)||chr(32)||max(vector_dims(embedding))||chr(32)||min(embedding <-> embedding) from ai_workspace_embeddings"'
kubectl exec -n office deploy/sure-pg -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "select count(*) from rule_runs"'
# office app-pod restart baseline for the 4.3 / 4.4 "no new restarts" checks (quote the custom-columns: zsh globs `[0]` unquoted
# and prints "no matches found")
kubectl get pods -n office -o 'custom-columns=N:.metadata.name,R:.status.containerStatuses[0].restartCount' | grep -iE 'affine|sure'
```

2026-12-09 values for orientation: sweep_findings 10272 (grows), oc8
`0.8.7 0.8.6`, sync_active_users_minutely 391634 (grows), ai_workspace_embeddings
`2 1024 0`, rule_runs 49700 (grows). Restart baseline measured 2026-12-14:
`affine-...`, `sure-web-...`, `sure-worker-...` all `0` (the grep also lists
`affine-pg`, `affine-redis`, `sure-pg`, `sure-redis` and any `db-dump-*`
pods; the app rows are what 4.3 / 4.4 compare by NAME and count — a pod
whose name changed was recreated, which is also a change to explain).

## 3. Steps

Four stages, **one commit each**, each verified (section 4) before the next,
so each is independently revertible. Work on `main`; the worktree is shared —
use `git commit --only <paths>`, then `git show --stat HEAD` and
`git log -1 --format=%s` before every push (CLAUDE.md "Committing in a SHARED
worktree"). Delivery is the Flux webhook; only if a Kustomization's
`lastAppliedRevision` has not reached the pushed SHA after 5 min run
`flux reconcile kustomization <name> -n <ns> --with-source` (the step
`docs/sops/immutable-job-image-bumps.md` §4 names).

### 3.1 Stage 1 — shared server `databases/postgresql`

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/databases/postgresql/app/deployment.yaml
sed -i '' -e 's#pgvector/pgvector:0\.8\.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f#pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281#' $F
git diff $F
```
Dry-tested on a scratch copy 2026-12-09 (BSD sed), resulting diff:
```
-        image: pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f
+        image: pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281
```
Commit (`fix(postgresql): pgvector 0.8.7-pg16 -> 1.0.0-pg16-bookworm (plan pgvector-fleet-1.0.0)`) with `git commit --only $F -F <msgfile>`, verify, push.
Expect ~30–60 s with no server (maxSurge 0): oc8, nocodb, pellets, grafana's
sweep datasource and the ninth-banner apps see connection errors and reconnect.
Run gate **4.1** now; do not start stage 2 until it passes.

### 3.2 Stage 2 — the five init Jobs (rename + image)

Per `docs/sops/immutable-job-image-bumps.md` §4a: all five bootstraps were
read and are create-if-not-exists / guarded role+db creation / GRANTs (oc8:
`CREATE EXTENSION IF NOT EXISTS vector`; sweep-history: `DROP CONSTRAINT IF
EXISTS` + `ADD` inside one transaction, v5a). Live proof of idempotency: all
five re-ran against production on 2026-12-08 09:20–09:21Z (TTL 604800 s
expiry -> Flux recreate) and completed in 4 s each. The image only supplies
`psql` 16.16, the same client build as today.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
python3 - <<'EOF'
import re, pathlib
OLD = "pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f"
NEW = "pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281"
RENAMES = {
    "ninth-banner-5-feedback-db": ("ninth-banner-5-feedback-db-init-v1a", "ninth-banner-5-feedback-db-init-v1b"),
    "ninth-banner-feedback-db": ("ninth-banner-feedback-db-init-v1b", "ninth-banner-feedback-db-init-v1c"),
    "ninth-banner-preview-feedback-db": ("ninth-banner-preview-feedback-db-init-v1a", "ninth-banner-preview-feedback-db-init-v1b"),
    "oc8-db": ("oc8-db-init-v1b", "oc8-db-init-v1c"),
    "sweep-history": ("sweep-history-init-v9b", "sweep-history-init-v9c"),
}
for app, (old_name, new_name) in RENAMES.items():
    p = pathlib.Path(f"kubernetes/apps/databases/{app}/app/init-job.yaml")
    lines = p.read_text().split("\n")
    assert sum(OLD in l for l in lines) == 1, (app, "image line count != 1")
    name_idx = [i for i, l in enumerate(lines) if re.match(rf"^  name: {re.escape(old_name)}(\s|$)", l)]
    assert len(name_idx) == 1, (app, "name line count != 1")
    vers = [i for i, l in enumerate(lines) if re.match(r"^#   v\d+[a-z]? ", l)]
    assert vers, (app, "no History entry")
    j = vers[-1] + 1
    while j < len(lines) and re.match(r"^#\s{4,}\S", lines[j]):
        j += 1
    sep = "—" if "—" in lines[vers[-1]] else "--"
    suffix = new_name.rsplit("-init-", 1)[1]
    hist = (f"#   {suffix} {sep} image pgvector 0.8.7-pg16 -> 1.0.0-pg16-bookworm (digest-pinned; plan\n"
            f"#         pgvector-fleet-1.0.0). psql client only, no script change; the bootstrap is\n"
            f"#         idempotent (it re-runs every 7 days via ttlSecondsAfterFinished + Flux recreate).")
    out = []
    for i, l in enumerate(lines):
        if i == j:
            out.extend(hist.split("\n"))
        if i == name_idx[0]:
            l = f"  name: {new_name}  # pgvector 1.0.0-pg16-bookworm (plan pgvector-fleet-1.0.0); rename forces recreate (Job spec immutable)"
        out.append(l.replace(OLD, NEW))
    p.write_text("\n".join(out))
    print("edited", p)
EOF
git diff --stat kubernetes/apps/databases/*/app/init-job.yaml
kubeconform -summary -exit-on-error -ignore-missing-schemas kubernetes/apps/databases
```
Dry-tested on scratch copies 2026-12-09: 5 x `edited`, each file gains one
3-line `History:` entry after its last entry, and changes exactly two lines,
e.g. for sweep-history:
```
+#   v9c — image pgvector 0.8.7-pg16 -> 1.0.0-pg16-bookworm (digest-pinned; plan
+#         pgvector-fleet-1.0.0). psql client only, no script change; the bootstrap is
+#         idempotent (it re-runs every 7 days via ttlSecondsAfterFinished + Flux recreate).
-  name: sweep-history-init-v9b  # pgvector digest re-pin only (PR #463, 2026-12-01); rename forces recreate (Job spec immutable)
+  name: sweep-history-init-v9c  # pgvector 1.0.0-pg16-bookworm (plan pgvector-fleet-1.0.0); rename forces recreate (Job spec immutable)
-          image: pgvector/pgvector:0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f
+          image: pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281
```
kubeconform on the edited scratch tree: `Valid: 7, Invalid: 0, Errors: 0`.
An `AssertionError` = the file is not in the expected state; STOP (do not
hand-edit around it).

Commit the five files together (`fix(databases): rename 5 init Jobs for pgvector 1.0.0-pg16-bookworm (plan pgvector-fleet-1.0.0)`) with `git commit --only <5 paths>`, verify, push. Flux prunes each old Job and creates the new one. Run gate **4.2**.

### 3.3 Stage 3 — `office/affine-pg`

```bash
F=kubernetes/apps/office/affine/app/postgres-helmrelease.yaml
sed -i '' \
  -e 's#tag: 0\.8\.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f#tag: 1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281#' \
  -e 's#(PG 16\.x + pgvector 0\.8\.7)$#(PG 16.x + pgvector 1.0.0). Pinned to the -bookworm variant: the bare 1.0.0-pg16 tag moved to Debian trixie (glibc collation change); plan pgvector-fleet-1.0.0#' $F
git diff $F
```
Dry-tested diff:
```
-              # Digest-pinned: upstream rebuilds pg16 tags in place (PG 16.x + pgvector 0.8.7)
-              tag: 0.8.7-pg16@sha256:484e838076e04939d27d3e176e91c86eea96236126023be8d3059761122e579f
+              # Digest-pinned: upstream rebuilds pg16 tags in place (PG 16.x + pgvector 1.0.0). Pinned to the -bookworm variant: the bare 1.0.0-pg16 tag moved to Debian trixie (glibc collation change); plan pgvector-fleet-1.0.0
+              tag: 1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281
```
Commit (`fix(affine): affine-pg pgvector 1.0.0-pg16-bookworm (plan pgvector-fleet-1.0.0)`), verify, push. Run gate **4.3**.

### 3.4 Stage 4 — `office/sure-pg`

Identical to 3.3 with `F=kubernetes/apps/office/sure/app/postgres-helmrelease.yaml`
(the two HelmReleases are textually identical apart from the app name; the
same dry-tested diff results). Commit (`fix(sure): sure-pg pgvector 1.0.0-pg16-bookworm (plan pgvector-fleet-1.0.0)`), verify, push. Run gate **4.4**, then **4.5**.

### 3.5 Close-out

- `grep -rl '0.8.7-pg16@sha256:484e83' kubernetes/apps | wc -l` → `0`; `grep -rl '1.0.0-pg16-bookworm@sha256:074426f8' kubernetes/apps | wc -l` → `8`.
- PR #707: Renovate drops it once no manifest carries `0.8.7-pg16`; if it is
  still open after the next Renovate run, `gh pr close 707 --comment "Delivered as 1.0.0-pg16-bookworm by plan pgvector-fleet-1.0.0; the bare 1.0.0-pg16 tag is trixie (glibc change)."`.
- Close every claimed finding (only after 4.5 PASSED; DSN up per
  `runbooks/lib/sweep-pg-dsn.sh`, main shell). Literal ids in the loop, never
  a zsh scalar; read each command's FULL output, not `tail -1`:
  ```bash
  for f in F-2ce7475a F-abc2af59 F-2d3724bc F-f3e4efda F-2ef6f82a F-1bd02697 F-b66ca10b F-49b0613f \
           F-ed3b8466 F-002a65ce F-14bb1e58 F-5b846265 F-4a15827f; do
    .venv/bin/python3 runbooks/policy-cli.py finding close $f --commit <stage-4-sha> \
      --reason "pgvector 1.0.0-pg16-bookworm delivered on all 8 members by plan pgvector-fleet-1.0.0 (Job-rename path for the 5 init Jobs)"
  done
  ```
  Each id prints `closed F-... [...]` (exit 0). `... is already resolved —
  nothing to do.` (exit 1) is acceptable only for the 8 version rows, which
  the sweep may have closed first; `not found` or `resolves to ... via a
  recorded prior id` = re-read that finding (`finding show`) before closing
  anything else under it.
- Set `status: executed`, then retire this file in the commit that records
  it (plans/README.md). Do not delete the §2.6 dumps for 7 days.

## 4. Verification

Prometheus via a port-forward on a RANDOM local port (a fixed port collides
with another session's forward), opened and killed in the same shell block
for each gate read:

```bash
P=$((20000 + RANDOM % 9999))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 3
q(){ curl -s -G http://localhost:$P/api/v1/query --data-urlencode "query=$1" | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(len(r)); [print(x['metric'], x['value'][1]) for x in r]"; }
# ... the q '<expr>' reads of this gate ...
kill $PF; wait $PF 2>/dev/null
```
Dry-run 2026-12-12 (port 28678): the 3-pod CONTROL below printed `3`; the
same expression against `namespace="nonexistent-ns"` printed `0`; after
`kill` a `curl http://localhost:$P/-/ready` failed with exit 7 (forward gone).
If `q` prints a Python traceback instead of a count, the forward died:
re-open it, never read that as `0`.

CONTROL: metric kube_pod_status_ready — `kube_pod_status_ready{namespace=~"databases|office",pod=~"(postgresql|affine-pg|sure-pg)-.*",condition="true"}` must return exactly 3 series, all `1`, after each stage settles (measured 2026-12-09: 3 series, all 1). 0 series = scrape lost = FAIL, not pass.
CONTROL: metric kube_job_status_succeeded — `kube_job_status_succeeded{namespace="databases",job_name=~".*-init-v.*"}` must return exactly the 5 NEW names with value 1 (measured 2026-12-09: the 5 current names, all 1; a non-existent job_name returns 0 series, so an old name still listed or a missing new name is visible).
INFORMATIONAL, NOT A GATE: alertname KubeJobFailed (repo rule `ci-runner-alerts.yaml`, `kube_job_failed{job="kube-state-metrics",namespace!="ci-runner"} > 0`, `for: 15m`; loaded, inactive/ok 2026-12-14). It cannot fail inside this window: `count by (namespace,condition)(kube_job_failed)` returned **0 series in the whole cluster** on 2026-12-14, and all 5 init Jobs run `restartPolicy: OnFailure` + `backoffLimit: 6` (measured live), so a failing bootstrap restarts its container in the SAME pod and the Job only gets a `Failed` condition after the backoff ladder runs out — then another 15 min of `for:`. A broken bootstrap and a healthy one read the same here. Record it; the Job gate is 4.2 (`DONE 1` within 5 min + the positive per-pod restart read) and the `kube_job_status_succeeded` CONTROL above.
CONTROL: alertname SurePostgresDown — must not be firing (`ALERTS{alertname="SurePostgresDown"}` → `0`) when read **at least 5 min after stage 4 settles** (`for: 5m`); the 4.5 soak read, 15 min after stage 4, satisfies that, so the 4.4 read is a first look and the 4.5 read is the gate. Why an absent series means "healthy" here and not "not evaluated" — measured 2026-12-14 through the random-port forward above:
  (a) the rule is loaded and evaluating: `curl -s http://localhost:$P/api/v1/rules` lists `SurePostgresDown` (file `monitoring-sure-alerts-*.yaml`) with `state: inactive`, `health: ok`, `duration: 300`, expr `sum by (namespace, pod) (kube_pod_status_ready{condition="true",namespace="office",pod=~"sure-pg-.*"}) == 0`. Re-read it in the window (`health` must be `ok`; anything else = the alert cannot fire = FAIL this CONTROL);
  (b) the expression can match: bad-case replay with the same shape on the series that IS 0 for a healthy pod, `q 'sum by (namespace,pod)(kube_pod_status_ready{condition="false",namespace="office",pod=~"sure-pg-.*"}) == 0'` → `1` (`{'namespace': 'office', 'pod': 'sure-pg-75db4cfd89-smccq'} 0`), while the real expr on `condition="true"` → `0`. So whenever the ready series reads 0 for the sure-pg pod, the rule's expr returns a series and the alert goes pending, then firing after 5 min;
  (c) the input series exists: `kube_pod_status_ready{condition="true",namespace="office",pod=~"sure-pg-.*"}` → exactly 1 series, value `1` (0 series = KSM scrape lost = FAIL, not pass — same as the 3-pod CONTROL).
INFORMATIONAL, NOT A GATE: alertname SweepPipelineDead. Its rule (`sweep-pipeline-alerts.yaml`) is `(time() - kube_cronjob_status_last_successful_time{cronjob="sweep-heartbeat"}) > 8*3600 or absent(...)` with `for: 30m`, and the heartbeat runs every 6 h, so a ~50 min window can never move it from healthy to firing — it reads the same on a dead ledger as on a healthy one. The ledger proof is 4.1's positive `policy-cli.py finding list` read plus `sweep_findings` count >= baseline, and the window agent's first ledger write after 4.1 must exit 0 (non-zero = FAIL: do not start stage 2; a connection/permission error from the server = roll back stage 1).

**4.1 After stage 1 (shared server).**
- Identity: `kubectl get pod -n databases -l app=postgresql -o jsonpath='{.items[*].status.containerStatuses[0].imageID}'` → exactly one value ending `@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281` (today it prints `...@sha256:484e8380...`; two values = old pod still terminating, wait). `restartCount` 0 after 5 min.
- CONTENTS ASSERTION: the NEW library is loaded and serves the OLD catalogs — `kubectl exec -n databases deploy/postgresql -- psql -U postgres -d oc8 -tAc "select default_version||' '||installed_version from pg_available_extensions where name='vector'"` → `1.0.0 0.8.6` (baseline `0.8.7 0.8.6`: the first token proves the 1.0.0 control file is in the running image, the second that no catalog upgrade happened), AND `... -d oc8 -tAc "select '[1,2,3]'::vector <-> '[1,2,4]'::vector"` → `1`, AND the same distance query in `-d postgres` (catalog 0.8.1) → `1`. A broken preload prints `could not load library` / `undefined symbol` instead of a number.
- CONTENTS ASSERTION: data intact — `... -d sweep_history -tAc "select count(*) from sweep_findings"` >= the 2.7 baseline (the table only grows; a lower or `0` value is a FAIL).
- `SHOW shared_preload_libraries` → `vector` (unchanged config).
- `runbooks/policy-cli.py finding list --grep pgvector` (DSN up) returns rows — the window's own ledger is reachable again. Only now resume window ledger writes; the first one must exit 0 (write proof, see the INFORMATIONAL note above).
- Warning events, read NOW (event TTL is 1h; the 4.5 soak comes 45–75+ min after stage 1, so stage-1 events can have expired by then): `kubectl get events -n databases --field-selector type=Warning` → record the full output in the window log. See "Warning-event reads" below for PASS.

**4.2 After stage 2 (Jobs).**
- `kubectl get job -n databases -o custom-columns='N:.metadata.name,DONE:.status.succeeded,IMG:.spec.template.spec.containers[0].image' | grep -- '-init-v'` → exactly 5 rows, names `ninth-banner-5-feedback-db-init-v1b`, `ninth-banner-feedback-db-init-v1c`, `ninth-banner-preview-feedback-db-init-v1b`, `oc8-db-init-v1c`, `sweep-history-init-v9c`, each `DONE 1` and image `...1.0.0-pg16-bookworm@sha256:074426f8...`. An old name still present = prune did not run (Kustomization failed); a `DONE <none>` after 5 min = bootstrap failing (read `kubectl logs job/<name> -n databases`).
- Positive restart check — run IMMEDIATELY after the five rows show `DONE 1` (it replaces `KubeJobFailed`, which cannot fire in-window; section 4 header):
  ```bash
  kubectl get pods -n databases \
    -l 'app.kubernetes.io/component=init,app.kubernetes.io/name in (ninth-banner-5-feedback-db,ninth-banner-feedback-db,ninth-banner-preview-feedback-db,oc8-db,sweep-history)' \
    -o 'custom-columns=N:.metadata.name,R:.status.containerStatuses[0].restartCount'
  ```
  PASS = exactly 5 pod rows, one per NEW Job name (`<job-name>-<suffix>`), each `R` = `0`. A non-zero `R` means an attempt failed even though `DONE` reached 1 later (`restartPolicy: OnFailure` restarts the container in the same pod): read that pod's log (`kubectl logs <pod> -n databases --previous`) before stage 3 and treat a SQL/permission error there as a FAIL. Only the header `N R` (no rows) = the pods were already collected = NOT a pass (same rule as the log read below). Why the name-set selector: `databases/superset-init-db` also carries `app.kubernetes.io/component=init` (measured 2026-12-14), so a bare `component=init` selector can add a sixth row. Shown to be able to fail, 2026-12-14: the selector form returns only the header today (the old pods are gone, so "no rows" is a real outcome), and the identical `custom-columns` form printed non-zero `R` for live pods elsewhere (`-n ai`: `oc8-backend-... 2`). The command MUST be quoted as written: unquoted, zsh globs `[0]` and prints `no matches found` (hit while measuring).
- Warning events, read NOW (stage-2 Job events expire with the 1h TTL before the soak): `kubectl get events -n databases --field-selector type=Warning` → record the full output. PASS rule under "Warning-event reads" below.
- CONTENTS ASSERTION — run IMMEDIATELY after the five rows show `DONE 1`, before anything else: completed init-Job pods do not survive long here (measured 2026-12-12: the Jobs of 2026-12-08 still exist, but their pods are gone and `kubectl logs job/sweep-history-init-v9b -n databases` prints `error: ... timeout` / `No resources found`). The bootstraps did their job against live data — `kubectl logs job/oc8-db-init-v1c -n databases | tail -1` → `==> Done. vector: 0.8.6` (the script's own final line; still 0.8.6 because `CREATE EXTENSION IF NOT EXISTS` does not upgrade), and `kubectl logs job/sweep-history-init-v9c -n databases | grep -ci error` → `0` with a non-empty log (`kubectl logs job/sweep-history-init-v9c -n databases | wc -l` > 0; an empty log makes the zero meaningless. Bad-case replay: `printf 'psql:/init.sql:12: ERROR:  permission denied for schema public\n' | grep -ci error` → `1`). The line counts / final line were measured on the v9b / v1b runs on 2026-12-09 (non-empty, 0 `error` matches; oc8 last line exactly `==> Done. vector: 0.8.6`) and cannot be re-measured now that those pods are gone. An unreadable log (pod already collected) is NOT a pass: stop before stage 3 (stages 1–2 stay, they are proven by 4.1 and `DONE 1`) and hand to the operator.
- The six databases Kustomizations `Ready True` at the pushed SHA (`flux get kustomizations -n databases`).

**4.3 After stage 3 (affine-pg).**
- Identity as 4.1 with `-n office -l app.kubernetes.io/instance=affine-pg`; HR `affine-pg` Ready at a new revision (`helm history affine-pg -n office | tail -1` shows `deployed`).
- CONTENTS ASSERTION: `select count(*)||chr(32)||max(vector_dims(embedding))||chr(32)||min(embedding <-> embedding) from ai_workspace_embeddings` → equals the 2.7 baseline (`2 1024 0` on 2026-12-09) — reads stored vectors through the new library; `sync_active_users_minutely` count >= baseline; `pg_available_extensions` for vector → `1.0.0 0.8.1`.
- AFFiNE app pods Ready and their restart count unchanged versus the 2.7 baseline (`kubectl get pods -n office -o 'custom-columns=N:.metadata.name,R:.status.containerStatuses[0].restartCount' | grep -iE 'affine|sure'`; the `affine-...` app row still `0`, same pod name).
- Warning events, read NOW: `kubectl get events -n office --field-selector type=Warning` → record the full output (PASS rule below).

**4.4 After stage 4 (sure-pg).**
- Identity as 4.1 with `-l app.kubernetes.io/instance=sure-pg`; HR `sure-pg` Ready.
- CONTENTS ASSERTION: `rule_runs` count >= baseline; `pg_available_extensions` → `1.0.0 0.8.6`; `select '[1,2,3]'::vector <-> '[1,2,4]'::vector` → `1`.
- `SurePostgresDown` first look (not yet the gate: `for: 5m`, see the CONTROL); `sure-web` / `sure-worker` Ready, same pod names and restart count as the 2.7 baseline (both `0` on 2026-12-14), same custom-columns read as 4.3.
- Warning events, read NOW: `kubectl get events -n office --field-selector type=Warning` → record the full output (PASS rule below).

**Warning-event reads (after 4.1, 4.2, 4.3, 4.4; recorded each time).**
Read at each gate, not only at the soak: the default event TTL is 1h, and the
soak comes ~45 min after stage 1 in a sat-attended run and 75+ min after it
when 2.0 runs inside a Sunday window, so a soak-only read could pass because
stage 1's events had expired. The command form can return rows: on
2026-12-14 `kubectl get events -A --field-selector type=Warning` returned a
`flux-system ... Warning IndexationFailed helmrepository/...` row, while
`-n databases` / `-n office` each printed `No resources found` (the healthy
baseline). PASS = no Warning row newer than that stage's push whose OBJECT
names `postgresql`, `affine-pg`, `sure-pg`, a `*-init-v*` Job/pod, or the
three PVCs/volumes, OTHER than `Unhealthy` probe rows ("Readiness/Startup
probe failed") dated before that pod became Ready — those are expected while
PostgreSQL starts (readiness `initialDelaySeconds` 15 / 10, office pods also
have a `startupProbe`), are recorded, and are covered by the
`kube_pod_status_ready` CONTROL. Any `BackOff`, `Failed`, `FailedMount`,
`FailedAttachVolume` / `Multi-Attach`, `FailedScheduling`,
`BackoffLimitExceeded`, or an `Unhealthy` row AFTER Ready = FAIL for that
stage → section 5 for that stage.

**4.5 Soak (15 min after stage 4)** — the CONTROL series above unchanged;
`SurePostgresDown` gate read (`ALERTS{alertname="SurePostgresDown"}` → `0`,
rule `health: ok`, input series present — the CONTROL's (a)/(c)); `KubeJobFailed`
recorded only (INFORMATIONAL, section 4 header); one more
`kubectl get events -n databases` / `-n office --field-selector type=Warning`
read for anything new since the 4.4 read (same PASS rule).

Server logs — no `--since`: each of the three pods is new since its own stage,
so its WHOLE log is the post-change log, startup included (a `--since=20m`
read 15 min after stage 4 would miss stage 1's startup entirely, and the
postgres log has measured 0 lines in the 03:00–03:59Z hour on each of the last
5 nights, so a windowed read can be empty on a healthy upgrade).

```bash
for x in "databases postgresql" "office affine-pg" "office sure-pg"; do set -- ${=x}
  echo "$1/$2 ready=$(kubectl logs deploy/$2 -n $1 | grep -c 'database system is ready to accept connections') bad=$(kubectl logs deploy/$2 -n $1 | grep -ci -e 'collation version' -e 'could not load' -e 'undefined symbol')"
done
```
PASS = three lines, each `ready=` >= 1 AND `bad=0`. The `ready` count is
the non-empty proof (measured 2026-12-12 on the current 0.8.7 pods, whole
log: postgresql 543 lines / ready=1 / bad=0, affine-pg 6519 / 1 / 0,
sure-pg 2978 / 1 / 0). Bad-case replays of the identical greps:
`printf 'WARNING:  database "oc8" has a collation version mismatch\nFATAL:  could not load library "/usr/lib/postgresql/16/lib/vector.so": undefined symbol: x\n' | grep -ci -e 'collation version' -e 'could not load' -e 'undefined symbol'`
→ `2` (measured); `printf 'LOG:  checkpoint starting: time\n' | grep -c 'database system is ready to accept connections'`
→ `0` (measured; a server that never came up has no ready line). A `bad`
> 0 means the wrong variant (trixie) or a broken `.so` landed: roll back that
server's stage (section 5).

## 5. Rollback

Every stage is its own commit; revert newest-first, only as far as needed.
Nothing forward-only happens in this plan (no `ALTER EXTENSION`, same
PostgreSQL build, identical index/type formats — 1.3), so a revert restores
the previous state completely.

```bash
git revert --no-edit <stage-4-sha>   # sure-pg back to 0.8.7-pg16
git revert --no-edit <stage-3-sha>   # affine-pg
git revert --no-edit <stage-2-sha>   # Jobs back to their old names + image; Flux prunes the new names and CREATES the old
                                     # names fresh (a create, not an edit of an immutable template), bootstrap re-runs idempotently
git revert --no-edit <stage-1-sha>   # shared server back to 0.8.7-pg16
git push                             # commit with --only / verify subject as in section 3
```

Confirm: `imageID` of each reverted pod ends `@sha256:484e8380...`;
`pg_available_extensions` default_version back to `0.8.7`; the 4.1/4.3/4.4
CONTENTS ASSERTIONS pass with the old values; the five Job names back to
`...-v1a / -v1b / -v1a / -v1b / -v9b` with `succeeded 1`.

**If the shared server will not start after the revert either** (data fault,
not an image fault): stop and follow `docs/sops/backup.md` — first choice is
`pg_restore` of the affected database from `~/backups/pgvector-fleet-1.0.0/postgresql/<db>.dump`
into the running server (`pg_restore -U postgres -d <db> --clean --if-exists`,
piped through `kubectl exec -i`); last resort is a Longhorn restore of the
2.6 Backup CR into a NEW volume per `docs/sops/longhorn.md` (the volume
`postgresql-data-5g` itself is never deleted or overwritten — storage-safety).
Same shape for affine-pg / sure-pg with their app dumps.

## 6. Interference notes

**6.1 Window.** Not reboot-capable, 50 min in-window. **Attended only, with
an operator GO.** Not nightly: `maintenance-plan.json` (2026-12-14) fails
preapproval on `risk medium (needs low)`, and the unattended nightly
dispatcher applies only LOW-risk plans. Two shapes:
- **sat-attended** — the 2.0 restore proofs run within 24 h before the
  window (owner/timing in 2.0), 2.0b checks the record, 50 min in-window.
  `sat-attended:2026-12-19` is already full (plex-1.43.6.11212 first +
  helm-drift-detection, est 100 of 90 min) and helm-drift-detection is in
  `conflicts_with` anyway; the next free Saturday is the earliest.
- **sun-attended** — 2.0 run in-window as the first step: 50 + 25 = 75 of
  180 min. `sun-attended:2026-12-20` carries flux-oci-chart-sources (in
  `conflicts_with`) and `sun-attended:2026-12-27` is exclusive
  (longhorn-priority-class-critical), so neither of those two Sundays.
Never in the same window as anything in `conflicts_with`. Within the window,
no other plan touches `databases` after stage 1 starts (superset-0.23.1 and
memgraph-3.15.0 are in `conflicts_with` for exactly this reason).

**6.2 The window's own ledger lives on this server.** `sweep_history`
(findings, window runs, plan executions, policy tables) is one of the seven
databases stage 1 restarts. For ~30–60 s every `policy-cli.py` /
`maintenance-plan.py` / `sweep-run.py` DB call fails. The window agent must
not write its ledger between the stage 1 push and gate 4.1 passing, and must
not start this plan while a sweep is running (2.5). The `sweep-heartbeat`
CronJob is `17 */6 * * *` with `timeZone: Europe/Berlin` (00:17, 06:17,
12:17, 18:17 Berlin; measured 2026-12-12); neither nightly (03:30–05:00
Berlin) nor sat/sun-attended (from 09:00 Berlin) overlaps it, nor the db-dumps
(`db-dump-postgresql` / `-affine-pg` / `-sure-pg` at 21:15 / 21:39 / 21:48
`Etc/UTC`) or the Longhorn `daily-backup-all-volumes` (23:00, no timeZone =
controller UTC).

**6.3 Shared surfaces.** All three servers run on k8s-nuc14-01 (measured);
their volumes detach/re-attach on the same node. The scratch restore proofs
(2.0) load the NAS backup target and Longhorn's manager but cannot touch the
source volumes; they are deliberately run pre-window and are not declared as
a `storage/longhorn` shared surface — a reviewer who disagrees should add it,
which makes the plan HUMAN-GATED. `nocodb-2026.10.1`'s restore proof boots
"the same pgvector image as the live deployment": after this plan that is the
1.0.0-bookworm image — re-read that plan before it runs.

**6.4 Left for the operator (not executed here).**
- **Debian trixie / glibc 2.41.** Upstream's default tags moved to trixie;
  bookworm is "still supported". Staying on `-bookworm` is the zero-migration
  choice today. Moving later is its own forward-only plan (REINDEX of text
  indexes + `ALTER DATABASE ... REFRESH COLLATION VERSION` on 15 databases
  across 3 servers, dump-gated). The sweep should carry this as a finding.
- **Extension catalogs** sit at 0.8.1 (postgres, affine) and 0.8.6 (oc8,
  sure). `ALTER EXTENSION vector UPDATE` is forward-only and adds only
  `vector_dims(sparsevec)`; worth doing once, after a soak, as a separate
  small change.
- **AR-104** (`pgvector/pgvector:0.8.`, expires 2026-12-27) is scoped to the
  0.8 line and lapses for the new tag by design. This upgrade does **not**
  clear the open AR-104 image-scan finding (security_ref F-50232c7f): checked
  2026-12-12 against the target digest and the trixie `1.0.0-pg16` tag —
  the item it names is present unchanged in both 1.0.0 variants. So after
  stage 4 the AR-104 needle no longer matches and the equivalent rows for
  `1.0.0-pg16-bookworm` re-surface at their own contextual severity on the
  next sweep; AR-104's lapse on 2026-12-27 has the same effect if this plan
  has not run by then. Neither is a regression caused by this plan, and
  neither is fixed by choosing trixie. Detail stays in the DB.
- **Renovate lane.** Future `-pg16-bookworm` patch bumps will again touch the
  five Jobs; the `*ninth-banner*feedback-db*` deny rule still covers only two
  of the five Job paths (F-2f4cd8e2). Until that or a force annotation lands,
  every pgvector bump needs this rename procedure.
