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
                                       # verification 7 | close-out 5. The three restore proofs (2.0) are a PRE-WINDOW prerequisite (read the backup target only), not counted.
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
    - cronjob/databases/sweep-heartbeat                # every 6h at :17 UTC; writes sweep_history
    - deployment/office/affine*, deployment/office/sure-web, deployment/office/sure-worker
  shared:
    - postgresql                       # the shared databases/postgresql server: 7 application databases, including sweep_history (the window's own ledger)
    - sweep-history                    # findings/window/plan ledgers; policy-cli and maintenance-plan.py lose their DB for ~1 min in stage 1
    - monitoring                       # section 4 reads Prometheus (the window's instrument)
depends_on: []
conflicts_with:
  # The window's instrument:
  - kube-prometheus-stack-94.5.0       # draft, exclusive: restarts Prometheus, which every CONTROL in section 4 reads
  # Same shared postgresql server / same dump tooling:
  - nocodb-2026.10.1                   # draft: one-way knex migrations INTO database nocodb on this server; its restore proof also boots "the same pgvector image as live"
  - postgres-fleet-19.0                # draft: edits cronjob/databases/db-dump-postgresql, -affine-pg, -sure-pg - this plan's dump floor
  # One database event per namespace per window (attribution) + office DB plans:
  - postgres-fleet-18.7-bookworm       # draft: restarts mealie-pg in office
  - mealie-3.32.0                      # draft: dump/restore + migration of mealie-pg in office
  - redis-fleet-8.12.1                 # awaiting-go: restarts office redis instances that affine and sure use in the same request paths
  # Platform serialisation:
  - longhorn-1.13.0                    # exclusive: engine upgrade under all three volumes; the restore proofs need a quiet backup target
  - talos-linux-1.14.6                 # exclusive: node roll; all three servers run on k8s-nuc14-01
  - helm-drift-detection               # awaiting-go sat-attended:2026-12-12: switches drift detection on every HelmRelease incl. affine-pg / sure-pg
  - flux-oci-chart-sources             # vetted sun-attended:2026-12-13: re-sources app-template charts (affine-pg / sure-pg use bjw-s app-template)
exclusive: false
security_ref: null                     # not security-driven. The AR-accepted register rows for the 0.8.7-pg16 tag stay in the DB; see section 6.4 for the AR-104 lapse.
capability_change: false               # same PostgreSQL build, same extension catalog version (NO ALTER EXTENSION in this plan), no feature/route/permission/exposure change.
                                       # pgvector 1.0 flips two query defaults (HNSW iterative scan on; IVFFlat probes sqrt(lists)); measured 2026-12-09 they reach no
                                       # user-visible path here: 0 IVFFlat indexes anywhere, HNSW only on AFFiNE's 5 embedding tables holding 2 rows (section 1.4).
rollback_class: git-revert             # on-disk formats proven identical 0.8.7 <-> 1.0.0 (HNSW_VERSION/IVFFLAT_VERSION 1, page/tuple/type structs byte-identical, section 1.3)
                                       # and the extension catalogs are NOT upgraded, so reverting the image is complete. Dumps + Longhorn backups are the floor for a data fault.
backup_gate: "Before stage 1 (section 2.6): pg_dump -Fc of EVERY non-template database on each of the three servers, streamed from the LIVE pod to
  ~/backups/pgvector-fleet-1.0.0/<server>/<db>.dump on the Mac; each archive non-empty and `pg_restore -l` (run in the pod against the
  copied-back file) lists >= 1 TABLE DATA entry for every database that has user tables. PLUS a Completed Longhorn Backup CR < 24h old for each
  of postgresql-data-5g, pvc-27866fc8-77df-4fe6-8397-e69f3fa0fa7d (affine-pg) and pvc-bd4b4e52-0a71-4690-aade-ad99b1cddfe6 (sure-pg), read
  from the Backup CR itself (volume.status.lastBackupAt can lag a cycle). Any miss = NO-GO."
restore_proof: "Section 2.0 (pre-window, reads the backup target only): runbooks/backup-restore-proof.py restores the newest Completed Longhorn
  backup of each of the three volumes into a SCRATCH volume and boots it with the TARGET image pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f8...
  - which also proves the 1.0.0 vector.so preloads (shared_preload_libraries=vector) on a copy of the real PGDATA before the live server sees it.
  Smoke tables: sweep_history.sweep_findings (postgresql), sync_active_users_minutely (affine), rule_runs (sure). RESTORE PROVEN x3 or NO-GO."
finding_refs: [F-ed3b8466, F-002a65ce, F-14bb1e58]
                                       # Queried 2026-12-09 (`finding list --grep pgvector --all`, `--grep ninth-banner`, `finding show`):
                                       # F-ed3b8466 - the ninth-banner-feedback-db-init plan the 23ebada2 hold points at is gone from the tree; this plan is its owner now.
                                       # F-002a65ce / F-14bb1e58 - the immutable-Job revert-loop findings for the ninth-banner-feedback-db pgvector bump; this plan
                                       #   delivers that bump by the Job-rename path they prescribe.
                                       # NOT claimed (context): F-2f4cd8e2 (deny-rule paths miss oc8-db/sweep-history Jobs), F-63bfde8b / F-793d72d5 (auto-update
                                       #   tooling) - their remedies are policy/tooling changes, not this upgrade. No security F-id applies (brief + `--grep pgvector`).
review: null
status: draft
window: null                           # Eligible for nightly under SD-11 after a ready-for-go review (capability false, git-revert, no reboot, no floor token),
                                       # 50 of 70 schedulable min. sat-attended is the conservative alternative (section 6.1).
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
needs_replan: "premise-fail: databases-kustomizations-ready: got 'False True False False True False', want exactly 'True True True True True True'"
needs_replan_since: "2026-12-12"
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
  `PG_FUNCTION_INFO_V1` in 1.0.0 (106 symbols; the only addition is
  `sparsevec_vector_dims`). Negative control: an injected fake symbol was
  reported missing by the same comparison. So the 1.0.0 `.so` serves the old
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

**2.0 PRE-WINDOW (same day or the day before): restore proofs with the TARGET image.**
Reads the Longhorn backup target only; scratch objects only. Run one at a time
(the tool refuses to start over another run's leftovers).

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"
IMG='pgvector/pgvector:1.0.0-pg16-bookworm@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281'
python3 runbooks/backup-restore-proof.py --volume postgresql-data-5g --image "$IMG" \
  --superuser postgres --smoke-table sweep_history.sweep_findings
AU=$(kubectl get secret affine-secret -n office -o jsonpath='{.data.DB_USERNAME}' | base64 -d)
AD=$(kubectl get secret affine-secret -n office -o jsonpath='{.data.DB_DATABASE}' | base64 -d)
python3 runbooks/backup-restore-proof.py --volume pvc-27866fc8-77df-4fe6-8397-e69f3fa0fa7d --namespace office \
  --image "$IMG" --superuser "$AU" --smoke-table "$AD.sync_active_users_minutely"
SU=$(kubectl get secret sure-secret -n office -o jsonpath='{.data.DB_USERNAME}' | base64 -d)
SD=$(kubectl get secret sure-secret -n office -o jsonpath='{.data.DB_DATABASE}' | base64 -d)
python3 runbooks/backup-restore-proof.py --volume pvc-bd4b4e52-0a71-4690-aade-ad99b1cddfe6 --namespace office \
  --image "$IMG" --superuser "$SU" --smoke-table "$SD.rule_runs"
```

PASS = three `RESTORE PROVEN:` lines with a non-zero row count. What a
failure prints: `RESTORE PROOF FAILED: postgres never became ready. tail: ...`
— and with this image that tail is the *exact* thing this proof exists to
catch before the live server sees it (`could not load library
".../vector.so"` under `shared_preload_libraries=vector`, which initdb wrote
into the shared server's `postgresql.conf`; `SHOW shared_preload_libraries`
= `vector`, measured). `INCONCLUSIVE` (exit 2) is not a PASS — re-run with
the right `--superuser`.

**2.1 Premises:** `.venv/bin/python3 runbooks/plan-premises.py pgvector-fleet-1.0.0 --require-premises` → PASS, no `REFUSED`.

**2.2 Target still published, digest unchanged** (upstream re-pushes tags in place):

```bash
curl -s "https://hub.docker.com/v2/repositories/pgvector/pgvector/tags/1.0.0-pg16-bookworm" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['digest'])"
```
PASS = `sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281`.
A different digest = upstream rebuilt the tag; STOP and re-plan (the
PG_VERSION may have moved).

**2.3 PR #707 still unmerged:** `gh pr view 707 --json state -q .state` → `OPEN` (or `CLOSED`). `MERGED` = STOP.

**2.4 No in-flight reconcile / no Flux failures** on the 8 objects:
`flux get kustomizations -n databases` and `flux get kustomizations -n office`
→ the six databases + `affine` + `sure` rows `Ready True`, none `Reconciling`.

**2.5 Nothing else is writing sweep_history right now:** no sweep run active
(`pgrep -fl sweep-run.py` prints nothing) and the `sweep-heartbeat` CronJob is
not due within 20 min (`kubectl get cronjob sweep-heartbeat -n databases`,
schedule `17 */6 * * *` UTC). The window agent itself must hold its own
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
for f in $B/postgresql/sweep_history.dump $B/postgresql/oc8.dump; do
  kubectl exec -i -n databases deploy/postgresql -- sh -c 'cat > /tmp/chk.dump && pg_restore -l /tmp/chk.dump | grep -c "TABLE DATA"; rm -f /tmp/chk.dump' < "$f"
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
3x ninth_banner_*), 2 office dumps; every `pg_restore -l | grep -c "TABLE DATA"`
>= 1 (measured scale: sweep_history has dozens of tables, affine/sure
hundreds of thousands of rows in their largest table); each volume's newest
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
```

2026-12-09 values for orientation: sweep_findings 10272 (grows), oc8
`0.8.7 0.8.6`, sync_active_users_minutely 391634 (grows), ai_workspace_embeddings
`2 1024 0`, rule_runs 49700 (grows).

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
- Set `status: executed`, then retire this file in the commit that records
  it (plans/README.md). Do not delete the §2.6 dumps for 7 days.

## 4. Verification

Prometheus via `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3`
(kill with `kill $PF`; re-establish if it dies). Query helper:
`q(){ curl -s -G http://localhost:19090/api/v1/query --data-urlencode "query=$1" | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(len(r)); [print(x['metric'], x['value'][1]) for x in r]"; }`

CONTROL: metric kube_pod_status_ready — `kube_pod_status_ready{namespace=~"databases|office",pod=~"(postgresql|affine-pg|sure-pg)-.*",condition="true"}` must return exactly 3 series, all `1`, after each stage settles (measured 2026-12-09: 3 series, all 1). 0 series = scrape lost = FAIL, not pass.
CONTROL: metric kube_job_status_succeeded — `kube_job_status_succeeded{namespace="databases",job_name=~".*-init-v.*"}` must return exactly the 5 NEW names with value 1 (measured 2026-12-09: the 5 current names, all 1; a non-existent job_name returns 0 series, so an old name still listed or a missing new name is visible).
CONTROL: alertname KubeJobFailed — must not be pending or firing for any `databases/*-init-*` Job (repo rule `ci-runner-alerts.yaml`, `kube_job_failed{namespace!="ci-runner"} > 0` for 15m).
CONTROL: alertname SurePostgresDown — must not be firing after stage 4 settles (repo rule `sure-alerts.yaml`, `for: 5m`).
CONTROL: alertname SweepPipelineDead — must not be firing (repo rule `sweep-pipeline-alerts.yaml`; proves the sweep ledger on the shared server stayed writable for the heartbeat).

**4.1 After stage 1 (shared server).**
- Identity: `kubectl get pod -n databases -l app=postgresql -o jsonpath='{.items[*].status.containerStatuses[0].imageID}'` → exactly one value ending `@sha256:074426f828739ebf16d1f67451d784117337662be1b699f255346cfbfbb7f281` (today it prints `...@sha256:484e8380...`; two values = old pod still terminating, wait). `restartCount` 0 after 5 min.
- CONTENTS ASSERTION: the NEW library is loaded and serves the OLD catalogs — `kubectl exec -n databases deploy/postgresql -- psql -U postgres -d oc8 -tAc "select default_version||' '||installed_version from pg_available_extensions where name='vector'"` → `1.0.0 0.8.6` (baseline `0.8.7 0.8.6`: the first token proves the 1.0.0 control file is in the running image, the second that no catalog upgrade happened), AND `... -d oc8 -tAc "select '[1,2,3]'::vector <-> '[1,2,4]'::vector"` → `1`, AND the same distance query in `-d postgres` (catalog 0.8.1) → `1`. A broken preload prints `could not load library` / `undefined symbol` instead of a number.
- CONTENTS ASSERTION: data intact — `... -d sweep_history -tAc "select count(*) from sweep_findings"` >= the 2.7 baseline (the table only grows; a lower or `0` value is a FAIL).
- `SHOW shared_preload_libraries` → `vector` (unchanged config).
- `runbooks/policy-cli.py finding list --grep pgvector` (DSN up) returns rows — the window's own ledger is reachable again. Only now resume window ledger writes.

**4.2 After stage 2 (Jobs).**
- `kubectl get job -n databases -o custom-columns='N:.metadata.name,DONE:.status.succeeded,IMG:.spec.template.spec.containers[0].image' | grep -- '-init-v'` → exactly 5 rows, names `ninth-banner-5-feedback-db-init-v1b`, `ninth-banner-feedback-db-init-v1c`, `ninth-banner-preview-feedback-db-init-v1b`, `oc8-db-init-v1c`, `sweep-history-init-v9c`, each `DONE 1` and image `...1.0.0-pg16-bookworm@sha256:074426f8...`. An old name still present = prune did not run (Kustomization failed); a `DONE <none>` after 5 min = bootstrap failing (read `kubectl logs job/<name> -n databases`).
- CONTENTS ASSERTION: the bootstraps did their job against live data — `kubectl logs job/oc8-db-init-v1c -n databases | tail -1` → `==> Done. vector: 0.8.6` (the script's own final line; still 0.8.6 because `CREATE EXTENSION IF NOT EXISTS` does not upgrade), and `kubectl logs job/sweep-history-init-v9c -n databases | grep -ci error` → `0` with a non-empty log (`kubectl logs ... | wc -l` > 0; an empty log makes the zero meaningless — measured on today's v9b: 73 lines, 0 matches; oc8's last line today reads exactly `==> Done. vector: 0.8.6`).
- The six databases Kustomizations `Ready True` at the pushed SHA (`flux get kustomizations -n databases`).

**4.3 After stage 3 (affine-pg).**
- Identity as 4.1 with `-n office -l app.kubernetes.io/instance=affine-pg`; HR `affine-pg` Ready at a new revision (`helm history affine-pg -n office | tail -1` shows `deployed`).
- CONTENTS ASSERTION: `select count(*)||chr(32)||max(vector_dims(embedding))||chr(32)||min(embedding <-> embedding) from ai_workspace_embeddings` → equals the 2.7 baseline (`2 1024 0` on 2026-12-09) — reads stored vectors through the new library; `sync_active_users_minutely` count >= baseline; `pg_available_extensions` for vector → `1.0.0 0.8.1`.
- AFFiNE app pods Ready and their restart count unchanged since before stage 3 (`kubectl get pods -n office | grep -i affine`).

**4.4 After stage 4 (sure-pg).**
- Identity as 4.1 with `-l app.kubernetes.io/instance=sure-pg`; HR `sure-pg` Ready.
- CONTENTS ASSERTION: `rule_runs` count >= baseline; `pg_available_extensions` → `1.0.0 0.8.6`; `select '[1,2,3]'::vector <-> '[1,2,4]'::vector` → `1`.
- `SurePostgresDown` not firing; `sure-web` / `sure-worker` Ready, no new restarts.

**4.5 Soak (15 min after stage 4)** — the three CONTROL series above unchanged;
no `KubeJobFailed`, `SurePostgresDown`, `SweepPipelineDead`; `kubectl get
events -n databases --field-selector type=Warning` and `-n office` show nothing
newer than the push that names postgresql/affine-pg/sure-pg/`-init-v`.
`kubectl logs deploy/postgresql -n databases --since=20m | grep -ci -e "collation version" -e "could not load" -e "undefined symbol"` → `0`
with a non-empty log (the `-bookworm` pin's whole point; a non-zero here means
the wrong variant landed).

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

**6.1 Window.** Not reboot-capable, 50 min. Eligible for the nightly window
under SD-11 once reviewed (capability false, git-revert, no reboot, no
storage/etcd/cni/dns/flux floor token). Choose sat-attended instead if the
operator wants eyes on the first pgvector major. Never in the same window as
anything in `conflicts_with`. Sequence it so no other plan in the window
touches `databases` after stage 1 starts.

**6.2 The window's own ledger lives on this server.** `sweep_history`
(findings, window runs, plan executions, policy tables) is one of the seven
databases stage 1 restarts. For ~30–60 s every `policy-cli.py` /
`maintenance-plan.py` / `sweep-run.py` DB call fails. The window agent must
not write its ledger between the stage 1 push and gate 4.1 passing, and must
not start this plan while a sweep is running (2.5). The `sweep-heartbeat`
CronJob runs at `:17` past every 6th UTC hour; neither nightly (≈02:30Z) nor
sat/sun-attended (08:00Z) overlaps it, nor the db-dumps (21:15–21:54Z) or the
Longhorn backups (23:00Z).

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
  0.8 line and lapses for the new tag by design; the image-scan rows for
  `1.0.0-pg16-bookworm` will surface at their own contextual severity on the
  next sweep (detail stays in the DB).
- **Renovate lane.** Future `-pg16-bookworm` patch bumps will again touch the
  five Jobs; the `*ninth-banner*feedback-db*` deny rule still covers only two
  of the five Job paths (F-2f4cd8e2). Until that or a force annotation lands,
  every pgvector bump needs this rename procedure.
