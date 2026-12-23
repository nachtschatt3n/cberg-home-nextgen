---
plan_id: immich-postgres-vectorchord-1.5.0
component: immich-postgres
pr: null                              # none open for this image (gh pr list, 2026-12-23). The last one was #282 (14 -> 16, merged).
                                      # The vchord/pgvector versions sit in the tag SUFFIX and no PR moved them within major 16.
kind: image
current: "16-vectorchord0.4.3-pgvectors0.2.0 (PostgreSQL 16.10, vchord 0.4.3, vector 0.8.1)"
                                      # live 2026-12-23: deploy/immich-postgres, digest sha256:1a078b237c1d9b420b0ee59147386b4aa60d3a07a8e6a402fc84a57e41b043a4
target: "16-vectorchord1.5.0-pgvector0.8.7 (PostgreSQL 16.16, vchord 1.5.0, vector 0.8.7)"
                                      # index digest sha256:fc1eaea6a72e65e02937abe37e4eb6455909b644ef4f0a52fa4855bb58d7bd64 (ghcr, 2026-12-23)
update_type: major                    # Postgres stays on major 16; the vchord EXTENSION crosses 0.x -> 1.x
risk: medium                          # one-way extension catalog change on the only Immich DB; two rollback paths, both rehearsed first
est_duration_min: 55                  # pre-checks 5 + dump 2 + rehearsal 15 + stop/freeze/dump 6 + image roll 4 + extension/index 5
                                      # + start 4 + verification 8 + slack 6. Immich itself is down ~12 min of that.
needs_reboot: false
touches:
  namespaces: [media]
  resources:
    - helmrelease/immich-postgres             # edit: image tag + digest
    - deployment/immich-postgres              # strategy Recreate (live): one pod replaced
    - pvc/immich-pg-data-16                   # longhorn RWO 20Gi: re-attached, never deleted. Vector and GIN indexes rebuilt inside it
    - helmrelease/immich-server               # edit: replicas 0, then the line is removed again
    - deployment/immich-server                # down for the whole change
    - pod/pg-rehearsal-vchord                 # scratch pod on emptyDir, created and deleted by §3.2
  shared: [igpu-i915, monitoring]             # immich-server frees and re-claims one i915 slot; §4 reads Prometheus
depends_on: []
conflicts_with:
  - immich-3.4.3                       # same object: restarts immich-server and dumps/restores in the DB we freeze here.
  - app-template-5.4.0                 # same objects: chart bump of helmrelease/immich-postgres and immich-server.
  - helm-drift-detection               # same objects: changes how helm-controller treats both HelmReleases.
  - redis-fleet-8.12.2                 # same object: one leg restarts immich-server while §3.3 needs it at 0.
  - longhorn-priority-class-critical   # detaches the volume under immich-pg-data-16 (sun-attended:2026-12-27, exclusive).
  - longhorn-1.13.0                    # storage engine change under immich-pg-data-16.
  - talos-linux-1.14.6                 # node roll evicts immich-postgres mid-change.
exclusive: false
security_ref: F-b885c3e4
security_driven: true
capability_change: false              # no Immich feature, route, permission or exposure changes; Immich uses the same index type and options
rollback_class: backup-restore        # an image revert alone does NOT undo ALTER EXTENSION (§5)
backup_gate: "§3.4 dump B: plain pg_dump of database immich taken with immich-server at 0 replicas and 0 client connections, streamed to $HOME/immich-backups/pre-vchord-1.5.0/B.sql.gz. PASS = gzip -t ok AND trailer '-- PostgreSQL database dump complete' present AND size >= 300000000 bytes AND the rows counted per COPY block in the dump equal count(*) of all 85 live tables (empty diff). Second layer: Longhorn backup of pvc-300bd871-d960-4e7e-be03-ff2179e67e0c FRESH under 26 h."
restore_proof: "§3.2: dump A (same command, same day) is restored into a scratch pod on emptyDir that first runs the CURRENT digest; all 85 table counts must equal the dump's. The pod is then switched in place to the exact TARGET digest and §3.6 is run on it (ALTER EXTENSION, index rebuild, recall check), and then switched back to the CURRENT digest to prove rollback path A. Any failed gate = STOP before production is touched."
finding_refs: [F-b885c3e4, F-eb4693ac]
review: null
status: draft
window: null                          # suggested: nightly:2026-12-29 (§6). NOT sun-attended:2026-12-27.
premises:
  - id: postgres-image-is-current
    why: "The sed, the rollback digest and the 0.4.3 -> 1.5.0 path were all measured on this pin."
    run: |-
      kubectl get deploy immich-postgres -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/immich-app/postgres:16-vectorchord0.4.3-pgvectors0.2.0@sha256:1a078b237c1d9b420b0ee59147386b4aa60d3a07a8e6a402fc84a57e41b043a4"
  - id: server-is-3.4.2-or-3.4.3
    why: "The accepted extension ranges and the startup behaviour were read from the source of these versions. v4 rebuilds the columns as halfvec and needs a re-plan."
    run: |-
      kubectl get deploy immich-server -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: '^ghcr\.io/immich-app/immich-server:v3\.4\.[23]$'
  - id: postgres-strategy-recreate
    why: "RWO Longhorn volume on a single replica; RollingUpdate can hang on Multi-Attach."
    run: |-
      kubectl get deploy immich-postgres -n media -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: postgres-hr-ready
    why: "A HelmRelease that already fails would hide the result of our change."
    run: |-
      kubectl get helmrelease immich-postgres -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: server-hr-ready
    why: "Same, for the server; the stop and start commits go through this HelmRelease."
    run: |-
      kubectl get helmrelease immich-server -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: postgres-tag-line-once
    why: "The §3.5 sed must match exactly one line."
    run: |-
      grep -c '^[[:space:]]*tag: 16-vectorchord0\.4\.3-pgvectors0\.2\.0@sha256:[0-9a-f]*$' kubernetes/apps/media/immich/app/postgres-helmrelease.yaml
    expect_exact: "1"
  - id: server-strategy-line-once
    why: "The §3.3 sed inserts replicas: 0 above this line and must match exactly once."
    run: |-
      grep -c '^        strategy: Recreate$' kubernetes/apps/media/immich/app/helmrelease.yaml
    expect_exact: "1"
  - id: pg-volume-healthy
    why: "The database volume must be attached and healthy before the pod is replaced."
    run: |-
      kubectl get volumes.longhorn.io pvc-300bd871-d960-4e7e-be03-ff2179e67e0c -n storage -o jsonpath='{.status.state}/{.status.robustness}'
    expect_exact: "attached/healthy"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/immich.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-23"
---

# immich-postgres: 16-vectorchord0.4.3-pgvectors0.2.0 -> 16-vectorchord1.5.0-pgvector0.8.7

## 1. Summary & why held

The Immich database image moves to a newer build on the same Postgres major. Three things change: Postgres
16.10 -> 16.16, VectorChord (`vchord`) 0.4.3 -> 1.5.0, and the pgvector library 0.8.1 -> 0.8.7. The unused
pgvecto.rs library leaves the image.

**Why it is not automatic.** Deny rule `*immich*` (plan lane only). The rule fits here: `ALTER EXTENSION vchord
UPDATE` is one-way, no downgrade scripts exist, and reverting the image does not undo it.
**Driver:** `security_ref: F-b885c3e4`; detail is on the database record only.

**No PVC, PV or Longhorn volume is deleted anywhere in this plan.** The photo library is on CIFS
(`immich-library`, mounted read-only) and is not touched. If anyone wants to delete storage during or after this
work, stop and follow `docs/sops/storage-safety.md` first.

### 1.1 Target: a direct jump to vchord 1.5.0, suffixed tag

- **pgvector in the unsuffixed tag:** `16-vectorchord1.5.0` and `16-vectorchord1.5.0-pgvector0.8.7` are the same
  image today (identical index digest). Its package list shows `postgresql-16-pgvector 0.8.7-2`,
  `postgresql-16-vchord 1.5.0-1`, `postgresql-16 16.16-1`. Use the suffixed tag, because the unsuffixed one can move
  to a pgvector that Immich v3 rejects.
- **Accepted by Immich:** v3.4.2 and v3.4.3 accept vchord `>=0.3 <2` and pgvector `>=0.5 <1`; v4.0.1 accepts
  vchord `>=0.4 <2` and pgvector `>=0.7 <2` (`server/src/constants.ts` at each tag).
- **Why direct:** Postgres runs the whole chain (0.4.3 -> 0.5.0 -> ... -> 1.5.0) in one `ALTER EXTENSION`. The image
  contains every script of that chain, and the ones that do work are byte-identical to the upstream repo. We rebuild
  both indexes anyway, so an intermediate stop adds a second outage and rebuild and removes no risk.
- **Why not 1.1.1:** it has the same Postgres package and Debian base, so it is a valid fallback. But 1.2.0 to 1.5.0
  carry crash-safety and wrong-result fixes, and Immich v4.0.1 ships `19-vectorchord1.5.0` as its default.
- **Known weakness:** since 1.2.0, vchord comes from a fork, `pgsty/vchord` (repo created 2026-11-02); the original
  project's last release is 1.1.1. Immich's image build switched to the fork on 2026-12-03. The fork's notes name
  0.5.3 and later as upgrade sources, not 0.4.3. The rehearsal (§3.2) is what covers that gap.

### 1.2 What Immich does by itself, and why we do it by hand

At startup v3.4.2 compares the installed vchord with the one in the image (`database.service.ts`). If the image is
newer it drops `clip_index` and `face_index`, runs `ALTER EXTENSION vchord UPDATE TO`, and rebuilds both indexes
(`updateVectorExtension` in `database.repository.ts`). It does not update `vector`.

This plan does the same work by hand with the server stopped, in ONE transaction. A failure then leaves the old state
intact, the startup probe (10 min) cannot kill the server mid-rebuild, and each step has its own gate. When Immich
starts it finds matching versions and does nothing, which §4.2 checks.

The `vector` extension stays registered at 0.8.1 on purpose. The 0.8.1 -> 0.8.7 scripts contain only comments, so
nothing is gained in the window, and leaving it keeps rollback path A exact.

### 1.3 Other differences between the images

| Item | Finding | Action |
|---|---|---|
| Collation / glibc | glibc 2.36 in both (`deb12u10` -> `deb12u14`); `locale-archive` has the same sha256 in both | No collation REINDEX. §3.5 checks the recorded and actual versions |
| `shared_preload_libraries` | `vchord.so, vectors.so` -> `vchord.so` | None: extension `vectors` is not installed. §3.5 checks the value |
| `search_path` | loses `vectors` | None: that schema does not exist in the database |
| Config file | same tuning values; an optional extra override file is now read | None: we have no override file |
| Entrypoint | refuses unsafe filesystems; looks for an existing cluster | Our volume is ext4 and `PGDATA/PG_VERSION` exists, so it starts in place |
| Postgres 16.11-16.16 notes | reindex advice for btree_gist, ltree, `gist_trgm_ops` and unconstrained `bpchar` btree indexes: we have none. 16.16 also fixes GIN bugs that could leave wrong entries | Rebuild our 7 GIN trigram indexes (~86 MB) as a precaution (§3.6) |

### 1.4 Time and memory

- Tables: `smart_search` 409 MB (73,419 rows), `face_search` 348 MB (62,525 rows), both `vector(512)`.
  Indexes: `clip_index` 207 MB, `face_index` 176 MB. Whole database 1.2 GB; volume 20 GB with 17 GB free.
- On 2026-12-01 a full restore of this database, including both vector indexes on 0.4.3, took under 2 min 40 s
  (from first ready to Immich up). So expect the rebuild to take 1 to 3 min. 1.5.0 is not measured; §3.2 measures it.
- Memory: limit 2 GiB, live use ~580 MiB, `maintenance_work_mem` 64 MB, `/dev/shm` 64 MB. The new version may use
  parallel index workers, which need `/dev/shm`. The scratch pod has the same limits, so the rehearsal shows it.

## 2. Pre-checks

2.0 Open `bash` (the executor's default is zsh) and use that ONE shell through §5:

```bash
bash
cd /Users/mu/code/cberg-home-nextgen
set -o pipefail
export W="$HOME/immich-backups/pre-vchord-1.5.0"; mkdir -p "$W"; chmod 700 "$HOME/immich-backups" "$W"
LIVE=deploy/immich-postgres; SCR=pg-rehearsal-vchord
OLD=16-vectorchord0.4.3-pgvectors0.2.0@sha256:1a078b237c1d9b420b0ee59147386b4aa60d3a07a8e6a402fc84a57e41b043a4
NEW=16-vectorchord1.5.0-pgvector0.8.7@sha256:fc1eaea6a72e65e02937abe37e4eb6455909b644ef4f0a52fa4855bb58d7bd64

# P <target> [psql args]: run SQL from stdin, stop on the first error
P() { local t=$1; shift; kubectl exec -i -n media "$t" -- sh -c 'psql -v ON_ERROR_STOP=1 -qAt -F" " -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"' _ "$@"; }
# exact row count of every public table
COUNTS() { echo "select table_name, (xpath('/row/c/text()', query_to_xml(format('select count(*) c from public.%I',table_name),false,true,'')))[1]::text from information_schema.tables where table_schema='public' and table_type='BASE TABLE'" | P "$1" | LC_ALL=C sort; }
# rows per COPY block inside a dump, same format
DUMPCOUNTS() { gunzip -c "$1" | awk '/^COPY public\./{t=$2; sub(/^public\./,"",t); gsub(/"/,"",t); n=0; f=1; next} f&&/^\\\.$/{print t, n; f=0; next} f{n++}' | LC_ALL=C sort; }
VEXT() { echo "select extname, extversion from pg_extension where extname in ('vchord','vector') order by 1" | P "$1" | paste -sd, -; }
IDX() { echo "select indexname||' '||regexp_replace(indexdef,'[[:space:]]+',' ','g') from pg_indexes where indexname in ('clip_index','face_index') order by 1" | P "$1"; }
BADIDX() { echo "select count(*) from pg_index where not indisvalid" | P "$1"; }
CLIENTS() { echo "select count(*) from pg_stat_activity where datname=current_database() and pid<>pg_backend_pid() and backend_type='client backend'" | P "$1"; }
OOM() { kubectl exec -n media "$1" -- grep '^oom_kill ' /sys/fs/cgroup/memory.events; }
WAITPG() { local i v; for i in $(seq 1 60); do v=$(echo "show server_version" | P "$1" 2>/dev/null); case "$v" in "$2 "*) echo "UP $v"; return 0;; esac; sleep 5; done; echo "NOT UP (last: $v)"; return 1; }
DUMP() { kubectl exec -n media "$LIVE" -- sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" | gzip -1' > "$1" && gzip -t "$1" && echo "GZIP_OK $(stat -f %z "$1") trailer=$(gunzip -c "$1" | tail -5 | grep -c 'PostgreSQL database dump complete')"; }
# restore a dump (stdin of psql) with Immich's documented search_path rewrite
RESTORE() { gunzip -c "$2" | sed "s/SELECT pg_catalog.set_config('search_path', '', false);/SELECT pg_catalog.set_config('search_path', 'public, pg_catalog', true);/g" | P "$1"; }
# neighbours of 20 fixed rows: NN <target> <table> <key> <index on|off> <offset>
NN() { local s=on; [ "$4" = on ] && s=off; printf '%s\n' "begin read only;" "set local vchordrq.probes = 1;" "set local enable_indexscan = $4;" "set local enable_seqscan = $s;" "with q as materialized (select \"$3\" k, embedding e from $2 order by \"$3\" limit 20) select q.k||' '||n.k from q cross join lateral (select s.\"$3\" k from $2 s order by s.embedding <=> q.e limit 10 offset $5) n;" "rollback;" | P "$1" | LC_ALL=C sort; }
RECALL() { local x t k; for x in "smart_search assetId" "face_search faceId"; do t=${x% *}; k=${x#* }
  NN "$1" $t $k on 0 > "$W/i"; NN "$1" $t $k off 0 > "$W/e"; NN "$1" $t $k off 10 > "$W/c"
  echo "$t rows=$(wc -l < "$W/i" | tr -d ' ') overlap=$(comm -12 "$W/i" "$W/e" | wc -l | tr -d ' ') control=$(comm -12 "$W/i" "$W/c" | wc -l | tr -d ' ')"; done; }
```

2.1 Premises: `.venv/bin/python3 runbooks/plan-premises.py immich-postgres-vectorchord-1.5.0 --require-premises`.
All PASS, or do not run.

2.2 Longhorn backup: `.venv/bin/python3 runbooks/longhorn-backup-age.py pvc-300bd871-d960-4e7e-be03-ff2179e67e0c --max-hours 26`
must print `FRESH` (2026-12-23: 18.1 h). Otherwise STOP.

2.3 Baseline of the live database:

```bash
VEXT $LIVE                       # vchord 0.4.3,vector 0.8.1
IDX $LIVE | tee "$W/idx.base"    # 2 lines, both 'USING vchordrq' with lists = [1]
BADIDX $LIVE                     # 0
CLIENTS $LIVE                    # NOT 0 (4 on 2026-12-23). This is the control for the §3.3 gate
OOM $LIVE                        # oom_kill 0
RECALL $LIVE                     # both tables: rows=200 overlap=200 control=0 (measured 2026-12-23)
kubectl exec -n media $LIVE -- df -h /var/lib/postgresql/data    # more than 5G free
```

`RECALL` compares the index's top 10 with an exact scan for 20 fixed rows. `control` compares against ranks 11-20, so
it must be 0; that shows the overlap number can drop. Any other result = STOP.

2.4 The target tag still points at the planned digest. The second line is the control and must differ:

```bash
T=$(curl -s "https://ghcr.io/token?scope=repository:immich-app/postgres:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
for t in 16-vectorchord1.5.0-pgvector0.8.7 16-vectorchord0.4.3-pgvectors0.2.0; do echo "$t $(curl -sI -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json' https://ghcr.io/v2/immich-app/postgres/manifests/$t | grep -i docker-content-digest | tr -d '\r')"; done
# expected: fc1eaea6...bd64 then 1a078b23...43a4
```

An empty value is usually rate limiting (HTTP 429): wait 2 min and retry. A changed target digest means upstream
rebuilt the tag. We pin the digest, so the plan stays valid; note it for a later bump.

## 3. Steps

### 3.1 Dump A (Immich still running)

```bash
DUMP "$W/A.sql.gz"                         # GZIP_OK, >= 300000000 bytes, trailer=1  (2026-12-23: 24 s, 469733961 bytes)
DUMPCOUNTS "$W/A.sql.gz" > "$W/A.counts"; wc -l < "$W/A.counts"      # 85
```

The dumps hold personal metadata and login hashes. Keep them in `$W` (mode 700); never copy them into the repo.

### 3.2 Rehearsal on a scratch pod (nothing in production changes)

The pod starts on the CURRENT digest, so the restore creates vchord 0.4.3 as in production. It is then switched in
place to the TARGET digest and keeps its emptyDir. Restoring straight into the new image would install 1.5.0 directly
and never test the upgrade. The pod accepts only local socket connections, so it needs no secret.

```bash
NODE=$(kubectl get pod -n media -l app.kubernetes.io/instance=immich-postgres -o jsonpath='{.items[0].spec.nodeName}'); echo "$NODE"
cat > "$W/pod.yaml" <<EOF
apiVersion: v1
kind: Pod
metadata: {name: $SCR, namespace: media}
spec:
  nodeSelector: {kubernetes.io/hostname: $NODE}
  automountServiceAccountToken: false
  terminationGracePeriodSeconds: 120
  restartPolicy: Always
  containers:
    - name: main
      image: ghcr.io/immich-app/postgres:$OLD
      args: ["postgres", "-c", "config_file=/etc/postgresql/postgresql.conf", "-c", "listen_addresses="]
      env:
        - {name: POSTGRES_USER, value: immich}
        - {name: POSTGRES_DB, value: immich}
        - {name: POSTGRES_HOST_AUTH_METHOD, value: trust}
        - {name: PGDATA, value: /var/lib/postgresql/data/pgdata}
        - {name: POSTGRES_INITDB_ARGS, value: "--data-checksums"}
      resources: {requests: {cpu: 250m, memory: 512Mi}, limits: {memory: 2Gi}}
      volumeMounts: [{name: data, mountPath: /var/lib/postgresql/data}]
  volumes:
    - name: data
      emptyDir: {sizeLimit: 10Gi}
EOF
kubectl apply -f "$W/pod.yaml"
until kubectl logs -n media $SCR 2>/dev/null | grep -q 'init process complete'; do sleep 3; done; sleep 5
WAITPG $SCR 16.10
time RESTORE $SCR "$W/A.sql.gz" > "$W/restore.log" 2>&1 && echo RESTORE_OK
COUNTS $SCR > "$W/scr.counts"; diff "$W/A.counts" "$W/scr.counts" && echo COUNTS_MATCH
VEXT $SCR                                       # vchord 0.4.3,vector 0.8.1
```

Gate: `RESTORE_OK`, `COUNTS_MATCH`, and the OLD extension version. If it shows 1.5.0 the rehearsal is void.
A failed restore prints `ERROR:` in `restore.log`; an empty table shows as a diff line. If the `until` loop runs
longer than 3 min, stop it and read `kubectl describe pod -n media pg-rehearsal-vchord`.

Write the two SQL files that the rehearsal and production both use:

```bash
cat > "$W/idx.sql" <<'EOF'
CREATE INDEX clip_index ON public.smart_search USING vchordrq (embedding vector_cosine_ops) WITH (options = $$
        residual_quantization = false
        [build.internal]
        lists = [1]
        spherical_centroids = true
        build_threads = 4
        sampling_factor = 1024
        $$);
CREATE INDEX face_index ON public.face_search USING vchordrq (embedding vector_cosine_ops) WITH (options = $$
        residual_quantization = false
        [build.internal]
        lists = [1]
        spherical_centroids = true
        build_threads = 4
        sampling_factor = 1024
        $$);
EOF
{ echo "SET lock_timeout='30s'; DROP INDEX public.clip_index; DROP INDEX public.face_index; ALTER EXTENSION vchord UPDATE TO '1.5.0';"; cat "$W/idx.sql"; } > "$W/up.sql"
cat > "$W/gin.sql" <<'EOF'
SELECT format('REINDEX INDEX public.%I', c.relname) FROM pg_class c JOIN pg_am a ON a.oid=c.relam WHERE a.amname='gin' AND c.relnamespace='public'::regnamespace ORDER BY 1 \gexec
VACUUM ANALYZE public.smart_search;
VACUUM ANALYZE public.face_search;
EOF
```

Forward rehearsal:

```bash
kubectl set image -n media pod/$SCR main=ghcr.io/immich-app/postgres:$NEW
WAITPG $SCR 16.16
VEXT $SCR                                       # still vchord 0.4.3 (new library, old catalog) = the state production will be in
time P $SCR --single-transaction < "$W/up.sql" && echo UP_OK
time P $SCR < "$W/gin.sql" && echo GIN_OK
VEXT $SCR                                       # vchord 1.5.0,vector 0.8.1
IDX $SCR | diff "$W/idx.base" - && echo IDX_SAME
BADIDX $SCR; OOM $SCR                           # 0 ; oom_kill 0
COUNTS $SCR | diff "$W/A.counts" - && echo COUNTS_MATCH
RECALL $SCR                                     # rows=200, overlap >= 190, control=0, both tables
```

Every line must pass, and `up.sql` must finish within 10 min. Write both `time` values down: they are the production
estimate. If `up.sql` fails with `could not resize shared memory segment`, add
`SET max_parallel_maintenance_workers=0;` as the first line of `up.sql`, run it again here, and use that file in
production. Any other failure = STOP.

Rollback path A rehearsal:

```bash
echo "DROP INDEX public.clip_index; DROP INDEX public.face_index; DROP EXTENSION vchord;" > "$W/down1.sql"
{ echo "CREATE EXTENSION vchord;"; cat "$W/idx.sql"; } > "$W/down2.sql"
P $SCR --single-transaction < "$W/down1.sql" && echo DOWN1_OK
kubectl set image -n media pod/$SCR main=ghcr.io/immich-app/postgres:$OLD
WAITPG $SCR 16.10
P $SCR --single-transaction < "$W/down2.sql" && echo DOWN2_OK
VEXT $SCR                                       # vchord 0.4.3,vector 0.8.1
COUNTS $SCR | diff "$W/A.counts" - && echo COUNTS_MATCH
RECALL $SCR                                     # same limits as above
kubectl delete pod -n media $SCR                # pod with an emptyDir only; there is no PVC behind it
```

`DROP EXTENSION` runs without CASCADE, so it refuses if anything besides the two indexes depends on vchord
(live check 2026-12-23: nothing does). If this rehearsal fails, STOP: do not go on with only path B proven.

### 3.3 Stop Immich

Dry-tested on macOS; `helm template` with app-template 5.3.0 renders `replicas: 0`. Diff: `33a34 > replicas: 0`.

```bash
F=kubernetes/apps/media/immich/app/helmrelease.yaml
sed -i '' 's|^        strategy: Recreate$|        replicas: 0\
        strategy: Recreate|' "$F"
git diff --stat -- "$F"; grep -c '^        replicas: 0$' "$F"      # 1 insertion ; 1
git commit --only "$F" -m "chore(immich): stop immich-server for the database image change (plan immich-postgres-vectorchord-1.5.0)"
git log -1 --format=%s; git show --stat HEAD       # your subject, one file
git push
for i in $(seq 1 40); do n=$(CLIENTS $LIVE); echo "clients=$n"; [ "$n" = 0 ] && break; sleep 10; done
kubectl get deploy -n media immich-server -o jsonpath='{.spec.replicas}{"\n"}'     # 0
```

Gate: `clients=0` and `0`. The database itself is asked, and it showed a non-zero number in §2.3. An empty value is
an error, not a pass. Not 0 after 7 min = undo with §3.7 and STOP.

### 3.4 Dump B, the frozen state (backup_gate)

```bash
COUNTS $LIVE > "$W/B.live"
DUMP "$W/B.sql.gz"                               # GZIP_OK, >= 300000000 bytes, trailer=1
DUMPCOUNTS "$W/B.sql.gz" > "$W/B.counts"
wc -l < "$W/B.live"; diff "$W/B.live" "$W/B.counts" && echo B_MATCH    # 85 ; B_MATCH
diff "$W/A.counts" "$W/B.counts" | head          # information only: what changed since dump A
CLIENTS $LIVE                                    # still 0
```

Anything else = run §3.7 (start Immich again) and STOP.

### 3.5 Move the image

Dry-tested on macOS: exactly line 43 changes.

```bash
F=kubernetes/apps/media/immich/app/postgres-helmrelease.yaml
sed -i '' 's|^\([[:space:]]*tag: \)16-vectorchord0\.4\.3-pgvectors0\.2\.0@sha256:[0-9a-f]\{64\}$|\116-vectorchord1.5.0-pgvector0.8.7@sha256:fc1eaea6a72e65e02937abe37e4eb6455909b644ef4f0a52fa4855bb58d7bd64|' "$F"
git diff -- "$F" | grep -c '^[-+] '              # 2; anything else = git checkout -- "$F" and STOP
git commit --only "$F" -m "feat(immich): postgres image to 16-vectorchord1.5.0-pgvector0.8.7 (plan immich-postgres-vectorchord-1.5.0; security_ref F-b885c3e4)"
git log -1 --format=%s; git show --stat HEAD
git push
WAITPG $LIVE 16.16
echo "show data_directory; show shared_preload_libraries; select datcollversion, pg_database_collation_actual_version(oid) from pg_database where datname=current_database()" | P $LIVE
kubectl exec -n media $LIVE -- sh -c 'grep " /var/lib/postgresql/data " /proc/mounts | cut -d" " -f1,2'
VEXT $LIVE                                       # vchord 0.4.3,vector 0.8.1
COUNTS $LIVE | diff "$W/B.live" - && echo COUNTS_MATCH
CLIENTS $LIVE                                    # 0
```

Expected: `/var/lib/postgresql/data/pgdata`, `vchord.so`, `2.36 2.36`, mount device
`/dev/longhorn/pvc-300bd871-...`, `COUNTS_MATCH`. A fresh empty cluster would fail the count diff. If the pod does not
start, helm-controller puts the old image back after its 15 min timeout; do not wait for that, go to §5.1.

### 3.6 Update the extension and rebuild the indexes

This is the one-way step.

```bash
time P $LIVE --single-transaction < "$W/up.sql" && echo UP_OK
```

`UP_OK` missing = the transaction rolled back and the catalog is still 0.4.3 (confirm with `VEXT $LIVE`): §5.1.
If it runs longer than twice the rehearsed time, look at `pg_stat_progress_create_index` and `OOM $LIVE` before you
interrupt it. Cancelling is safe, because it is one transaction.

```bash
time P $LIVE < "$W/gin.sql" && echo GIN_OK
VEXT $LIVE                                       # vchord 1.5.0,vector 0.8.1
IDX $LIVE | diff "$W/idx.base" - && echo IDX_SAME
BADIDX $LIVE; OOM $LIVE                          # 0 ; oom_kill 0
COUNTS $LIVE | diff "$W/B.live" - && echo COUNTS_MATCH
RECALL $LIVE                                     # rows=200, overlap >= 190, control=0
```

Any failed gate = §5.2, before Immich starts.

### 3.7 Start Immich

```bash
F=kubernetes/apps/media/immich/app/helmrelease.yaml
sed -i '' '/^        replicas: 0$/d' "$F"
git diff -- "$F" | grep -c '^[-+] '              # 1 (one line removed)
git commit --only "$F" -m "chore(immich): start immich-server again (plan immich-postgres-vectorchord-1.5.0)"
git log -1 --format=%s; git show --stat HEAD
git push
for i in $(seq 1 60); do r=$(kubectl get deploy -n media immich-server -o jsonpath='{.status.readyReplicas}'); [ "$r" = 1 ] && echo SERVER_READY && break; sleep 10; done
```

## 4. Verification

4.1 `flux get helmreleases -n media | grep immich`: all four Ready=True. `kubectl get pods -n media | grep immich`:
server, ML, postgres and redis Running, restart count 0 on the two new pods.

4.2 Immich accepted the database and had nothing left to do:

```bash
kubectl logs -n media deploy/immich-server -c main > "$W/server.log"
grep -c 'targetLists=1, current=1 for clip_index' "$W/server.log"        # >= 1 (2 on the old pod). Control: the log is readable
grep -c 'No schema drift detected' "$W/server.log"                       # >= 1
grep -cE 'Reindexing (clip|face)_index|Updating VectorChord' "$W/server.log"   # 0
grep -ciE 'extension version is|could not run vector|need [0-9]+ probes' "$W/server.log"    # 0
kubectl get --raw /api/v1/namespaces/media/services/immich-server:2283/proxy/api/server/ping   # {"res":"pong"}
```

If the third count is not 0, Immich rebuilt the indexes itself. That is harmless: wait for `Reindexed` and repeat 4.3.

4.3 Contents, with Immich running:

- CONTENTS ASSERTION: vector search returns the right rows, measured by `RECALL $LIVE`, compared to the §2.3 baseline
  (rows=200, overlap >= 190, control=0 for both tables). An empty table gives rows=0.
- CONTENTS ASSERTION: no rows were lost, measured by `COUNTS $LIVE`, compared to `$W/B.live`. `asset`, `asset_exif`,
  `asset_face`, `smart_search`, `face_search`, `person`, `album` and `user` must be equal or higher.

4.4 Instruments (query Prometheus as in `docs/sops/monitoring.md`):

- CONTROL: metric `up` -- `up{namespace="media",service=~"immich.*"}` returns 2 series, both 1, for the new server pod.
- CONTROL: metric `kube_pod_status_ready` -- 1 for the new `immich-postgres-*` and `immich-server-*` pods, condition="true".
- CONTROL: alertname ImmichPostgresNotReady -- not firing 10 min after §3.7.
- CONTROL: alertname ImmichServerNotReady -- not firing 10 min after §3.7.
- CONTROL: alertname ImmichPodCrashLooping -- not firing 10 min after §3.7.

4.5 A person or face search and a text search in the web UI return pictures. This is the only check of the full path
through Immich and ML. In an unattended run, leave it for the morning report.

4.6 Next day: CONTROL: metric `db_dump_instance_last_run_ok` -- `{dbinstance="immich-postgres"}` is 1 and
`db_dump_instance_run_timestamp_seconds` is newer than this change (job runs 21:36 UTC).

Close-out after 4.6: let the security sweep re-rate F-b885c3e4 and F-eb4693ac. Accepted risk AR-057 matches the image
NAME, not the tag, so it would also hide findings on the new image: re-review or retire it. Keep `$W` for 14 days,
then delete the dumps, which contain personal data.

## 5. Rollback

**An image revert alone is not a rollback once §3.6 printed `UP_OK`.** The catalog then says 1.5.0 while the old
library is 0.4.3. Keep Immich stopped (§3.3) for every path. If §3.7 already ran, stop it again first.

| Situation | Path |
|---|---|
| §3.6 not run, or its transaction rolled back (`VEXT` shows 0.4.3) | 5.1 |
| Extension updated, database runs, search or Immich is broken | 5.2 (path A, loses nothing) |
| Data damaged, or the new image no longer starts after §3.6 | 5.3 (path B, dump B) |

**5.1 Image only.** `git revert --no-edit <sha of §3.5> && git push`, then `WAITPG $LIVE 16.10`; `VEXT $LIVE` shows
0.4.3; `COUNTS $LIVE | diff "$W/B.live" -` is empty; `RECALL $LIVE` as in §2.3. Then §3.7.

**5.2 Path A: remove the new extension, go back, recreate the old one.** The vectors live in ordinary table columns
of pgvector type, so only the two indexes are rebuilt. Rehearsed in §3.2.

```bash
P $LIVE --single-transaction < "$W/down1.sql" && echo DOWN1_OK     # on the NEW image
git revert --no-edit <sha of §3.5> && git push
WAITPG $LIVE 16.10
P $LIVE --single-transaction < "$W/down2.sql" && echo DOWN2_OK     # on the OLD image
VEXT $LIVE; BADIDX $LIVE; IDX $LIVE | diff "$W/idx.base" - && echo IDX_SAME ; RECALL $LIVE
COUNTS $LIVE | diff "$W/B.live" -    # empty if Immich never started; otherwise only equal or higher counts
```

Then §3.7 and §4.

**5.3 Path B: restore dump B next to the damaged database.** This loses everything Immich wrote after §3.4; if
Immich never started, that is nothing. The damaged database is renamed, not dropped. Space needed: ~1.3 GB of 17 GB.

```bash
git revert --no-edit <sha of §3.5> && git push      # skip if already on the old image
WAITPG $LIVE 16.10 ; CLIENTS $LIVE                  # 0
kubectl exec -i -n media $LIVE -- sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres' <<'EOF'
ALTER DATABASE immich RENAME TO immich_failed;
CREATE DATABASE immich OWNER immich;
EOF
RESTORE $LIVE "$W/B.sql.gz" > "$W/restoreB.log" 2>&1 && echo RESTORE_OK
COUNTS $LIVE | diff "$W/B.live" - && echo COUNTS_MATCH
VEXT $LIVE; BADIDX $LIVE; RECALL $LIVE              # vchord 0.4.3,vector 0.8.1 ; 0 ; as in §2.3
```

Then §3.7 and §4. Dropping `immich_failed` later is an operator decision.

If neither image starts on this volume, stop and hand over to the operator. The next layer is the Longhorn backup from
§2.2 restored into a NEW volume (`docs/sops/backup.md`), or dump B restored into a new volume. Do not delete or
overwrite `immich-pg-data-16`; read `docs/sops/storage-safety.md` first.

## 6. Interference notes

- **Suggested slot: `nightly:2026-12-29`, alone.** That is two nights after the Longhorn maintenance, 55 min fits the
  70 usable minutes, and nobody uses Immich then. Fallback: `nightly:2026-12-30`. It needs a plan review first.
- **Never `sun-attended:2026-12-27`:** `longhorn-priority-class-critical` is exclusive there and detaches every volume.
  Run this only after that work is closed and the volume is `attached/healthy` with a fresh backup (§2.2).
- **`immich-3.4.3` (draft, needs a planner pass):** no required order, but never the same window. Its database code is
  the same as v3.4.2 (only the metadata and telemetry repositories change). If this plan runs first, `immich-3.4.3`
  must replace `pg16.10` in its nightly-dump file name (§3.1) with `pg16.16`, and should list this plan in its
  `conflicts_with`.
- **`immich-server-3.3.5`:** already executed (2026-10-23); no interaction, the file only awaits removal.
- **Immich v4 (PR #767):** run this plan before it. v4.0.1 would accept vchord 0.4.3, but it converts both vector
  columns to `halfvec` and rebuilds the indexes itself on first start. Doing the extension change earlier keeps two
  one-way steps apart. v4 needs its own plan, and after v4 the SQL files here no longer apply.
- **Alerts:** `ImmichServerNotReady` and `ImmichPostgresNotReady` need a pod that exists and is not ready for 5 min, so
  they should stay quiet; an Immich uptime monitor may still report the ~12 min outage. The scratch pod name
  does not match the `immich-.*` alert rules on purpose.
- **Shared worktree:** three commits, each with `git commit --only`. If the run dies between §3.3 and §3.7, Immich
  stays down until the `replicas: 0` line is removed.
