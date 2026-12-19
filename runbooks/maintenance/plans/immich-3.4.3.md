---
plan_id: immich-3.4.3
component: immich-server
also_covers: [immich-machine-learning]   # one release, two images, moved in this plan (ML first, then server). coverage.py
                                          # needs_plan groups immich-server-3.4.3 + immich-machine-learning-3.4.3.
pr: 750                               # Renovate "update immich monorepo ( v3.4.1 -> v3.4.3 )", OPEN 2026-12-17, edits BOTH
                                      # helmrelease.yaml and machine-learning-helmrelease.yaml in one commit. Do NOT merge it:
                                      # this plan lands ML and server as two separate commits so each gate can attribute (§3).
                                      # Close #750 after §4 passes (Renovate then sees the tags at target).
kind: image
current: "immich-server v3.4.2 / immich-machine-learning v3.4.1-openvino"
                                      # live 2026-12-17: deploy/immich-server ghcr.io/immich-app/immich-server:v3.4.2, imageID
                                      # @sha256:fc880c1bf665b4aab1e74c15e56ab871225989cd546536e6b77e771869af06bd, node k8s-nuc14-03;
                                      # deploy/immich-machine-learning ...:v3.4.1-openvino, imageID
                                      # @sha256:97f60b06c5938c326d3ba416bcf24bc94d233f34554c05f3b76336f98ffd5ea9, node k8s-nuc14-03.
                                      # (v3.4.2-openvino was never published: registry HEAD 404, measured 2026-12-17.)
target: "immich-server v3.4.3 / immich-machine-learning v3.4.3-openvino"
                                      # ghcr index digests (HEAD 2026-12-17): server v3.4.3 = sha256:28d427a66d98fd2812211fb596639eab213d3450472b458601cf8de8d2e81440,
                                      # ML v3.4.3-openvino = sha256:6f28fddebf819cd1f3e205773789459a622fdfdb2e3d0a76677c7fc26ba1d62e.
                                      # v3.4.3 published 2026-12-16T17:30Z, GitHub `Latest`, isPrerelease=false, isDraft=false.
update_type: patch
risk: low                             # measured: ZERO new DB migrations (server/src/schema/migrations tree sha cbb7ef7e... identical at
                                      # v3.4.2 and v3.4.3), 4 commits, server code = 2 files. The `*immich*` hold is a blanket rule; for this
                                      # hop it is a false positive on its own premise (no forward-only step). Kept conservative anyway: dump +
                                      # scratch-restore proof before the push, as the deny rule demands.
est_duration_min: 55                  # pre-checks 6 + dump 2 + nightly copy-off 2 + scratch restore-proof <=20 (cap) + ML push/roll/verify 7
                                      # + server push/roll 6 + verification 10 + slack 2.
needs_reboot: false
touches:
  namespaces: [media]
  resources:
    - helmrelease/immich-machine-learning     # edit 1 (machine-learning-helmrelease.yaml, main tag)
    - deployment/immich-machine-learning      # strategy Recreate (live): one pod replaced, smart-search/face jobs pause ~1-3 min
    - pvc/immich-ml-cache                     # longhorn RWO, re-attached by the new ML pod (Recreate = no Multi-Attach); model cache kept
    - helmrelease/immich-server               # edit 2 (helmrelease.yaml, main tag). upgrade.remediation.retries NOT touched (§6)
    - deployment/immich-server                # strategy Recreate (live): one pod replaced, ~1-2 min API/web outage
    - service/immich-server                   # unchanged; endpoints move to the new pod
    - service/immich-machine-learning         # unchanged; endpoints move to the new pod
    - httproute/immich-server                 # NOT edited; §4.8 reads the app through it
    - deployment/immich-postgres              # NOT restarted; scratch database `immich_restoretest` created + dropped (§3.2).
                                              # Database `immich` gets NO schema change from this release.
    - pvc/immich-pg-data-16                   # longhorn 20Gi (3.5G used, 17G free 2026-12-17), PV pvc-300bd871-d960-4e7e-be03-ff2179e67e0c;
                                              # scratch DB ~1.2G transient. pvc/immich-pg-data (the retained PG14 copy) is NOT touched.
    - pvc/immich-data                         # CIFS cifs-immich-cache: READ only (nightly dumps under /data/backups)
    - pvc/immich-library                      # CIFS cifs-immich-icloud-backup, mounted ro: read by §4.10 only
  shared: [igpu-i915, monitoring, gateway/envoy-external]
                                              # i915: BOTH pods request+limit gpu.intel.com/i915: 1 (nuc14-03 today); each Recreate frees then
                                              # re-claims a slot. monitoring: §4 reads Prometheus. envoy-external: §4.8 reads the public route.
depends_on: []
conflicts_with:
  - redis-fleet-8.12.2                # same object: its leg 5 restarts deployment/immich-server; its drain gate and our §4.1/§4.7 would
                                      # each read the other's pod replacement as their own.
  - helm-drift-detection              # same object: P1 gives helmrelease/immich-server + immich-machine-learning a new generation (all
                                      # app-template HRs), and its P2 rolls the intel-gpu-plugin under our two i915 re-claims.
  - app-template-5.4.0                # same objects: chart bump of helmrelease/immich-server and helmrelease/immich-machine-learning.
  - flux-oci-chart-sources            # rolls longhorn-manager (storage layer under immich-pg-data-16 during §3.1/§3.2) and swaps the
                                      # chart source under both HRs.
  - intel-fleet-0.37.3                # swaps the i915 device-plugin layer both of our Recreates need to re-claim gpu.intel.com/i915.
  - talos-linux-1.14.6                # node roll (blocked today): reboots nuc14-03 = immich-server, -ml and -postgres.
  - longhorn-1.13.0                   # storage engine bump (blocked today) under immich-pg-data-16 while we dump/restore.
exclusive: false
security_ref: F-c25dcac4              # security driver on the CURRENT server image (detail DB-only: policy-cli.py finding show F-c25dcac4).
                                      # Upstream also flags v3.4.3 itself as a security release; that is cited, not described, here.
security_driven: true
capability_change: false              # same-behaviour patch: #33480 rewrites how the Prometheus exporter binds (same ports, same
                                      # IMMICH_HOST), #34126 adds an exiftool read argument (`-api IgnoreGroups=JSON`). No new route,
                                      # permission, API field, setting or exposure. ML: version string only.
rollback_class: backup-restore        # the deny rule's contract for every immich server move. For THIS hop the measured primary rollback
                                      # is a plain git revert (no migration, so v3.4.2 starts on the unchanged schema, §5.1); the DB
                                      # restore (§5.3) is the contingency for data damage only.
backup_gate: "§3.1 fresh plain-SQL pg_dump of database immich from deploy/immich-postgres (PostgreSQL 16.10) AFTER the pre-checks and BEFORE either tag edit is pushed, streamed to $HOME/immich-backups/pre-3.4.3/immich.sql.gz on the Mac under set -o pipefail. PASS = gzip -t ok AND size >= 300000000 bytes (Immich's own nightly gzip of the same DB = 422,058,696 B on 2026-12-17) AND the stream ends with '-- PostgreSQL database dump complete' AND the 'COPY public.' block count equals the live public BASE TABLE count (85 on 2026-12-17) AND the dump's newest kysely_migrations row is 1792568637987-AddAssetOwnerIdUpdateIdIndex. Secondary layers: today's Immich 02:00 nightly dump (immich-db-backup-<date>T020000-v3.4.2-pg16.10.sql.gz, copied to the Mac in §3.1) and the 23:00Z Longhorn backup of pvc-300bd871-d960-4e7e-be03-ff2179e67e0c (immich-pg-data-16) FRESH < 26h."
restore_proof: "§3.2: the §3.1 dump is restored into a SCRATCH database immich_restoretest on the same immich-postgres instance (psql -v ON_ERROR_STOP=1, Immich's documented search_path rewrite) and, BEFORE either tag edit is pushed, count(*) of asset, asset_face, person, \"user\", album and library in immich_restoretest must equal the §2.5 live counts, the public BASE TABLE count must be 85, the newest kysely_migrations row must be 1792568637987-AddAssetOwnerIdUpdateIdIndex, and pg_extension must list vchord and vector. Any mismatch or a psql error = STOP, do not push. The scratch DB is dropped at the end of §3.2 by its exact name (never DROP DATABASE immich here)."
finding_refs: [F-c25dcac4, F-162bdc99]  # F-c25dcac4: security, server v3.4.2 fixable findings filed as AR-029 "already newest" - a newer
                                        # tag now exists, so this bump answers it. F-162bdc99: the same shape on ML v3.4.1-openvino.
                                        # Queried 2026-12-17 (`policy-cli.py finding list --grep immich`). No version finding for the
                                        # v3.4.3 images existed yet (release postdates the 2026-12-16 sweep). The chart findings
                                        # F-dd055cec / F-d7e34f0d (app-template 5.4.0) belong to app-template-5.4.0, not here.
review: needs-fix@2026-12-18   # plan-reviewer 2026-12-18 (sweep d14e846f): 2 blocking gates — (1) §4.0 ML log grep reads 680 on today's HEALTHY pod (nightly OCR OpenVINO conversion failure) and 0 on a fresh pod only because nothing ran: add a /predict inference positive control + scoped grep; (2) §4.7 absence gate needs a non-empty demonstration. Also add conflicts envoy-gateway-1.10.1, longhorn-priority-class-critical, kube-prometheus-stack-94.7.1, etcd-timeouts-5000-500, flux-reconciler-impersonation; add refs F-f82121e5, F-df8683aa. Needs a planner pass.
status: draft
window: null
premises:
  - id: server-image-is-v3.4.2
    why: >-
      current, the digests, the baselines and the "no-migration" expectation were captured against
      this pin. If the Deployment already moved, Step 0 or a merge of PR #750 applied it - stop and re-assess.
    run: |-
      kubectl get deploy immich-server -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/immich-app/immich-server:v3.4.2"
  - id: ml-image-is-v3.4.1-openvino
    why: "The §3.3 ML sed is anchored on this tag; a different live tag makes it a silent no-op."
    run: |-
      kubectl get deploy immich-machine-learning -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/immich-app/immich-machine-learning:v3.4.1-openvino"
  - id: server-hr-ready
    why: "A HelmRelease already failing would mask whether the bump itself reconciled."
    run: |-
      kubectl get helmrelease immich-server -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: ml-hr-ready
    why: "Same, for the ML HelmRelease."
    run: |-
      kubectl get helmrelease immich-machine-learning -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: server-strategy-recreate
    why: "Single replica holding an i915 slot; RollingUpdate would run old and new server side by side."
    run: |-
      kubectl get deploy immich-server -n media -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: ml-strategy-recreate
    why: "ML mounts the RWO Longhorn PVC immich-ml-cache; RollingUpdate risks a Multi-Attach hang."
    run: |-
      kubectl get deploy immich-machine-learning -n media -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: server-tag-line-matches-once
    why: "The §3.4 server sed must match exactly one line in the working tree."
    run: |-
      grep -c '^[[:space:]]*tag: v3\.4\.2$' kubernetes/apps/media/immich/app/helmrelease.yaml
    expect_exact: "1"
  - id: ml-tag-line-matches-once
    why: "The §3.3 ML sed must match exactly one line in the working tree."
    run: |-
      grep -c '^[[:space:]]*tag: v3\.4\.1-openvino$' kubernetes/apps/media/immich/app/machine-learning-helmrelease.yaml
    expect_exact: "1"
  - id: immich-postgres-is-pg16
    why: >-
      The dump/restore commands, the 85-table baseline and the nightly dump name (-pg16.10) were
      measured on the PG16 instance (moved 2026-12-01, df4e8cbf5). A different engine line invalidates §3.
    run: |-
      kubectl get deploy immich-postgres -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: '^ghcr\.io/immich-app/postgres:16-'
  - id: immich-alerts-quiet
    why: "Immich alerts must be quiet before the change, or §4.7 cannot attribute a firing."
    run: |-
      kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=ALERTS%7Balertname%3D~%22ImmichServerNotReady%7CImmichMLNotReady%7CImmichPodCrashLooping%22%2Calertstate%3D%22firing%22%7D'
    expect_contains: '"result":[]'
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/immich.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-17"
needs_replan: "premise-fail: immich-alerts-quiet: command failed (rc=1): Error from server (ServiceUnavailable): no endpoints available for "
needs_replan_since: "2026-12-19"
---

# immich v3.4.2 (server) / v3.4.1-openvino (ML) -> v3.4.3 / v3.4.3-openvino

## 1. Summary & why held

Two one-line image-tag bumps for the same upstream release, landed as two commits, ML first:
- `kubernetes/apps/media/immich/app/machine-learning-helmrelease.yaml`: `tag: v3.4.1-openvino` -> `v3.4.3-openvino`
- `kubernetes/apps/media/immich/app/helmrelease.yaml`: `tag: v3.4.2` -> `v3.4.3`

The two `busybox:1.38.0` init containers in the server pod, `immich-postgres` (PG16) and `immich-redis` are
**unchanged and out of scope**. The `IMMICH_HOST=0.0.0.0` env added in `c260ba690` stays (see item 1 below).

**Security driver:** `security_ref: F-c25dcac4` (and `F-162bdc99` for ML), detail on the DB records only.
Upstream marks v3.4.3 as a security release; the specifics are deliberately not repeated in this public file
(`docs/sops/vulnerability-disclosure.md`). This is the "bump to a newer upstream tag" remediation; whether the
target clears the Trivy records is re-rated by the next sweep, not measured here.

**Why held.** Deny rule `*immich*` in `runbooks/auto-update-policy.yaml`: "Immich server applies forward-only DB
migrations; revert after migration crash-loops. Plan lane only: dump + scratch-restore proof first." **For this
hop the rule's premise is false (a false positive)**, measured 2026-12-17:
- `gh api repos/immich-app/immich/compare/v3.4.2...v3.4.3`: 4 commits; server files changed are only
  `server/src/repositories/metadata.repository.ts`, `server/src/repositories/telemetry.repository.ts`, version strings
  in `package.json`s, the OpenAPI spec version, and tests.
- `server/src/schema/migrations` has git tree sha `cbb7ef7eb8eebd78d18a6a90a0a19caabebe0537` at BOTH tags
  (newest migration `1792568637987-AddAssetOwnerIdUpdateIdIndex`, live DB head is the same; 104 kysely rows).
  No migration runs, so a v3.4.2 server can start on the post-upgrade DB: the plain `git revert` works (§5.1).
The plan still honours the rule's contract (fresh dump + scratch-restore proof before the push) because that is
what the rule requires and it is cheap (~25 min); the window agent / operator may decide it is unnecessary for a
zero-migration patch, but that is their call, not this plan's.

**Upstream evidence** (GitHub release `v3.4.3`, 2026-12-16, `Latest`). Bug fixes listed:
1. **#33480 "fix: prometheus exporter listening"** (`telemetry.repository.ts`). v3.4.2 read
   `const { telemetry, host = '::' } = ...getEnv()` and built `new PrometheusExporter({ port, host })`, whose
   base URL `http://::PORT/` broke every scrape here (hence our `IMMICH_HOST=0.0.0.0`, `c260ba690`). v3.4.3 creates its
   own `node:http` server: `createServer(...exporter.getMetricsRequestHandler...).listen(port, host)` with
   `host` from `IMMICH_HOST` and no default, and `PrometheusExporter({ preventServerStart: true })`. With our
   `IMMICH_HOST=0.0.0.0` it listens on IPv4 any on 8081/8082, as today. A listen failure is now only a logged
   `Failed to start metrics server` (no crash) - so §4.6 is the hard gate for the scrape, and §4.11 greps for that line.
   Keeping `IMMICH_HOST` is deliberate (removing it is a separate, later cleanup; out of scope).
2. **#34126 "fix(server): ignore exiftool json tags"** (`metadata.repository.ts`): adds `-api IgnoreGroups=JSON` to
   every exiftool read (stills and videos). Metadata extraction of normal photo/video files is unchanged; this
   deployment is a read-only viewer of the iCloud library (originals on a `ro` CIFS mount, nothing uploaded), so the
   only observable effect is on metadata-extraction jobs, which §4.11 covers by error grep.
3. ML: `machine-learning/pyproject.toml` and `uv.lock` change only the version string `3.4.2 -> 3.4.3`
   (compare v3.4.1...v3.4.3: those two files, +1/-1 each). The server-to-ML wire contract is byte-identical:
   `machine-learning/immich_ml/schemas.py` blob `2364d7cc...` and `server/src/repositories/machine-learning.repository.ts`
   blob `7c52778e...` at both v3.4.1 and v3.4.3. The new ML image differs in base/dependency layers only.

**Why one plan, ML first.** SOP `docs/sops/immich.md`: "server + ML pinned identical". ML is stateless (model
cache PVC only), so it goes first: if the new OpenVINO image fails, we revert ML alone (or use the SOP's
suffix-less CPU tag at the same version) before the server has moved. The server move then carries the only
DB-adjacent risk on its own commit.

**Never merge PR #750 as-is**: it lands both tags in one commit, so a failure could not be attributed to one
image, and it skips the §3.1/§3.2 gate the deny rule requires. Close it after §4 passes.

## 2. Pre-checks

Run from `/Users/mu/code/cberg-home-nextgen` (zsh on the Mac mini).

2.1 Premises: `.venv/bin/python3 runbooks/plan-premises.py immich-3.4.3 --require-premises` -> all PASS. Any FAIL or REFUSED = do not run.

2.2 Flux sanity, nothing in flight in media:
```bash
flux get helmreleases -n media | grep immich      # all four Ready=True
kubectl get pods -n media -o wide | grep immich   # server, ml, postgres, redis Running (+ a Completed db-dump job pod is fine)
```

2.3 DB disk headroom for the scratch restore (needs > 5G free; 17G free on 2026-12-17):
```bash
kubectl exec -n media deploy/immich-postgres -- df -h /var/lib/postgresql/data   # device /dev/longhorn/pvc-300bd871-...
```

2.4 No library scan / bulk job running (counts in 2.5 would drift):
```bash
kubectl logs -n media deploy/immich-server -c main --since=10m | grep -ciE 'library.*scan|queue.*active'
```
Non-zero is not a stop by itself; note it and treat `asset` / `asset_face` as ">= baseline" in §4.3.

2.5 Baseline (keep in the window log; §3.2, §4 and §5 compare against `/tmp/immich-baseline.txt`):
```bash
kubectl exec -n media deploy/immich-postgres -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -F" " \
  -c "select (select count(*) from asset),(select count(*) from asset_face),(select count(*) from person),(select count(*) from \"user\"),(select count(*) from album),(select count(*) from library)" \
  -c "select count(*) from information_schema.tables where table_schema=\$\$public\$\$ and table_type=\$\$BASE TABLE\$\$" \
  -c "select name from kysely_migrations order by name desc limit 1" \
  -c "select count(*) from kysely_migrations"' | tee /tmp/immich-baseline.txt
```
Measured 2026-12-17: `80269 61992 2426 2 0 2` / `85` / `1792568637987-AddAssetOwnerIdUpdateIdIndex` / `104`.

2.6 Checks the premise runner cannot express. ANY failure = STOP, do not push:
```bash
# (a) DB head as expected: line 3 of /tmp/immich-baseline.txt = 1792568637987-AddAssetOwnerIdUpdateIdIndex and line 4 = 104.
#     A newer name = something newer than v3.4.2 already ran against this DB; plan is stale.
# (b) today's Immich nightly dump exists (absence also means the job queue is unhealthy):
kubectl exec -n media deploy/immich-server -c main -- ls /data/backups | grep -c "immich-db-backup-$(TZ=Europe/Berlin date +%Y%m%d)T020000-v3.4.2-pg16"   # 1 (measured 1 on 2026-12-17); 0 = STOP
# (c) Longhorn backup of the immich-pg-data-16 volume under 26h:
.venv/bin/python3 runbooks/longhorn-backup-age.py pvc-300bd871-d960-4e7e-be03-ff2179e67e0c --max-hours 26   # must contain FRESH (2026-12-17: "3.6h FRESH via backup-cr")
# (d) target still the published, non-prerelease tag; still no migration between v3.4.2 and v3.4.3:
gh release view v3.4.3 -R immich-app/immich --json isPrerelease,isDraft,tagName       # isPrerelease false, isDraft false
gh api repos/immich-app/immich/compare/v3.4.2...v3.4.3 --jq '[.files[].filename|select(startswith("server/src/schema/migrations/"))]|length'   # 0
gh release list -R immich-app/immich -L 5     # a newer v3.4.x = note it, do NOT retarget in the window. v4.0.0-rc.* are prereleases: ignore.
# (e) open regressions against the target (judgement call for the operator, not an automatic stop):
gh issue list -R immich-app/immich --search 'v3.4.3 in:title,body created:>2026-12-16 sort:reactions-+1-desc' -L 15
```

2.7 Registry digests unchanged since planning (a re-pushed tag would invalidate §4.1). Control: the second read
of each pair is the CURRENT tag and must print a different, known digest, proving the grep reads per-tag values:
```bash
for r in immich-server:v3.4.3 immich-server:v3.4.2 immich-machine-learning:v3.4.3-openvino immich-machine-learning:v3.4.1-openvino; do
  repo=${r%%:*}; tag=${r#*:}
  T=$(curl -s "https://ghcr.io/token?scope=repository:immich-app/$repo:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
  echo "$r $(curl -sI -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json' https://ghcr.io/v2/immich-app/$repo/manifests/$tag | grep -i docker-content-digest | tr -d '\r')"
done
# expected: server v3.4.3 28d427a6...1440, v3.4.2 fc880c1b...06bd, ML v3.4.3-openvino 6f28fdde...d62e, v3.4.1-openvino 97f60b06...5ea9
```

## 3. Steps

### 3.1 Fresh pre-upgrade dump to the Mac (backup_gate)
```bash
set -o pipefail
mkdir -p "$HOME/immich-backups/pre-3.4.3" && chmod 700 "$HOME/immich-backups"
D="$HOME/immich-backups/pre-3.4.3/immich.sql.gz"
kubectl exec -n media deploy/immich-postgres -- sh -c \
  'pg_dump --clean --if-exists -U "$POSTGRES_USER" -d "$POSTGRES_DB" | gzip -1' > "$D" \
  || { echo "DUMP FAILED"; exit 1; }
gzip -t "$D" && echo GZIP_OK
stat -f %z "$D"                                                        # >= 300000000
gunzip -c "$D" | tail -5 | grep -c -- '-- PostgreSQL database dump complete'   # 1
gunzip -c "$D" | grep -c '^COPY public\.'                              # == 85 (line 2 of the 2.5 baseline)
gunzip -c "$D" | awk '/^COPY public.kysely_migrations /{f=1;next} f&&/^\\\./{exit} f' | sort | tail -1
#   last line must contain 1792568637987-AddAssetOwnerIdUpdateIdIndex
```
Any check failing = STOP (no push). Can fail: a truncated stream fails `gzip -t` and lacks the "dump complete"
trailer; a wrong database prints a COPY count far from 85.

Second copy for the §5.3 fallback - today's Immich nightly dump, read through the server pod (the only pod that
mounts `/data`; read-only use of the CIFS share):
```bash
set -o pipefail
N="immich-db-backup-$(TZ=Europe/Berlin date +%Y%m%d)T020000-v3.4.2-pg16.10.sql.gz"
kubectl exec -n media deploy/immich-server -c main -- cat "/data/backups/$N" > "$HOME/immich-backups/pre-3.4.3/nightly.sql.gz" \
  || echo "NIGHTLY COPY FAILED"
gzip -t "$HOME/immich-backups/pre-3.4.3/nightly.sql.gz" && stat -f %z "$HOME/immich-backups/pre-3.4.3/nightly.sql.gz"   # ~422 MB (422,058,696 B on 2026-12-17)
```
A failed nightly copy is a note, not a stop (the fresh dump is the gate; this is the spare).

### 3.2 Restore proof into a SCRATCH database (restore_proof)
```bash
set -o pipefail
D="$HOME/immich-backups/pre-3.4.3/immich.sql.gz"
kubectl exec -n media deploy/immich-postgres -- sh -c \
  'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE immich_restoretest OWNER \"$POSTGRES_USER\""'
gunzip -c "$D" \
 | sed "s/SELECT pg_catalog.set_config('search_path', '', false);/SELECT pg_catalog.set_config('search_path', 'public, pg_catalog', true);/g" \
 | kubectl exec -i -n media deploy/immich-postgres -- sh -c \
   'psql -U "$POSTGRES_USER" -d immich_restoretest -v ON_ERROR_STOP=1 -q' > /tmp/immich-restoretest.log 2>&1 \
 && echo RESTORE_OK || echo RESTORE_FAILED
kubectl exec -n media deploy/immich-postgres -- sh -c 'psql -U "$POSTGRES_USER" -d immich_restoretest -At -F" " \
  -c "select (select count(*) from asset),(select count(*) from asset_face),(select count(*) from person),(select count(*) from \"user\"),(select count(*) from album),(select count(*) from library)" \
  -c "select count(*) from information_schema.tables where table_schema=\$\$public\$\$ and table_type=\$\$BASE TABLE\$\$" \
  -c "select name from kysely_migrations order by name desc limit 1" \
  -c "select count(*) from kysely_migrations" \
  -c "select string_agg(extname, \$\$,\$\$ order by extname) from pg_extension where extname in (\$\$vchord\$\$,\$\$vector\$\$)"' \
  | tee /tmp/immich-restoretest.txt
diff <(head -4 /tmp/immich-baseline.txt) <(head -4 /tmp/immich-restoretest.txt) && echo COUNTS_MATCH
grep -c '^vchord,vector$' /tmp/immich-restoretest.txt   # 1
```
PASS = `RESTORE_OK`, `COUNTS_MATCH`, extensions line `1`. If 2.4 showed active jobs and only `asset` / `asset_face`
differ, re-take 2.5 and the restoretest counts back-to-back once; a second mismatch = STOP. A real failure prints a
psql `ERROR:` in `/tmp/immich-restoretest.log` (ON_ERROR_STOP aborts) or a count of 0. If the restore exceeds 20 min,
abort it, drop the scratch DB and STOP (window budget).

Then drop the scratch DB **by its exact name**:
```bash
kubectl exec -n media deploy/immich-postgres -- sh -c \
  'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE immich_restoretest"'
```

### 3.3 Commit 1 - machine-learning tag (stateless half first)
Dry-tested on a scratch copy (BSD sed, macOS, 2026-12-17); matches exactly one line, diff `51c51 <               tag: v3.4.1-openvino --- >               tag: v3.4.3-openvino`:
```bash
F=kubernetes/apps/media/immich/app/machine-learning-helmrelease.yaml
sed -i '' 's|^\([[:space:]]*tag: \)v3\.4\.1-openvino$|\1v3.4.3-openvino|' "$F"
git diff -- "$F" | grep -c '^[-+] '      # 2 (one line out, one in); anything else = git checkout -- "$F" and STOP
MLOLD=$(kubectl get pod -n media -l app.kubernetes.io/instance=immich-machine-learning -o jsonpath='{.items[0].metadata.name}')
git commit --only "$F" -m "fix(immich-ml): v3.4.1-openvino -> v3.4.3-openvino (plan immich-3.4.3)"
git log -1 --format=%s     # must be the subject above; amend before push if not
git show --stat HEAD       # exactly one file
git push
```
Record the SHA as `$BUMP_ML`. Then run §4.0 (ML gate) BEFORE commit 2. ML gate fails = §5.2, and do NOT push commit 2.

### 3.4 Commit 2 - server tag
Dry-tested on a scratch copy (BSD sed, macOS, 2026-12-17); matches exactly one line, diff `77c77 <               tag: v3.4.2 --- >               tag: v3.4.3`:
```bash
F=kubernetes/apps/media/immich/app/helmrelease.yaml
sed -i '' 's|^\([[:space:]]*tag: \)v3\.4\.2$|\1v3.4.3|' "$F"
git diff -- "$F" | grep -c '^[-+] '      # 2; anything else = git checkout -- "$F" and STOP
OLDPOD=$(kubectl get pod -n media -l app.kubernetes.io/instance=immich-server -o jsonpath='{.items[0].metadata.name}')
git commit --only "$F" -m "fix(immich): immich-server v3.4.2 -> v3.4.3 (plan immich-3.4.3; security_ref F-c25dcac4)"
git log -1 --format=%s && git show --stat HEAD
git push
PUSH_TS=$(date -u +%s)     # take IMMEDIATELY after push; §4.7 reads it
```
Record the SHA as `$BUMP`. Flux webhook reconciles; Recreate replaces the pod. `upgrade.remediation.retries` stays
`3` on purpose (§6).

### 3.5 After §4 passes
`gh pr close 750 -c "Applied by plan immich-3.4.3 ($BUMP_ML, $BUMP)"`. Renovate recreates nothing because both tags are at target.

## 4. Verification

4.0 ML gate (after commit 1, before commit 2):
```bash
NEWML=6f28fddebf819cd1f3e205773789459a622fdfdb2e3d0a76677c7fc26ba1d62e
for i in $(seq 1 40); do   # 10 min cap
  ID=$(kubectl get pod -n media -l app.kubernetes.io/instance=immich-machine-learning -o jsonpath='{.items[*].status.containerStatuses[?(@.name=="main")].imageID}')
  case "$ID" in *"$NEWML"*) echo "ML_NEW_DIGEST after $((i*15))s"; break;; esac; sleep 15
done
case "$ID" in *"$NEWML"*) ;; *) echo "ML_DIGEST_NOT_CHANGED: $ID";; esac
MLPOD=$(kubectl get pod -n media -l app.kubernetes.io/instance=immich-machine-learning -o jsonpath='{.items[0].metadata.name}')
test "$MLPOD" != "$MLOLD" && echo ML_POD_REPLACED
kubectl wait pod/"$MLPOD" -n media --for=condition=Ready --timeout=10m
kubectl get pod "$MLPOD" -n media -o jsonpath='{.status.containerStatuses[0].restartCount}'; echo   # 0
kubectl port-forward -n media svc/immich-machine-learning 23003:3003 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s -w ' HTTP %{http_code}\n' localhost:23003/ping    # pong HTTP 200 (measured on v3.4.1-openvino 2026-12-17)
kill $PF 2>/dev/null
kubectl logs -n media "$MLPOD" | grep -ciE 'traceback|openvino.*(error|fail)|exception'   # 0
```
PASS = `ML_NEW_DIGEST`, `ML_POD_REPLACED`, Ready, restartCount `0`, `pong HTTP 200`, grep `0`. Can fail: an OpenVINO
iGPU-init regression shows as CrashLoopBackOff / restartCount > 0 / a traceback (SOP immich.md troubleshooting row);
a pod stuck Pending on `gpu.intel.com/i915` shows `ML_DIGEST_NOT_CHANGED` after 10 min. The grep's `0` only counts
together with the `pong` positive control. CONTROL: alertname ImmichMLNotReady - not firing 10 min after the push.

4.1 Server rollout + digest (floor; do NOT trust `rollout status`, it green-lights the old generation):
```bash
NEW=28d427a66d98fd2812211fb596639eab213d3450472b458601cf8de8d2e81440
for i in $(seq 1 40); do
  ID=$(kubectl get pod -n media -l app.kubernetes.io/instance=immich-server -o jsonpath='{.items[*].status.containerStatuses[?(@.name=="main")].imageID}')
  case "$ID" in *"$NEW"*) echo "NEW_DIGEST after $((i*15))s"; break;; esac; sleep 15
done
case "$ID" in *"$NEW"*) ;; *) echo "DIGEST_NOT_CHANGED: $ID";; esac
NEWPOD=$(kubectl get pod -n media -l app.kubernetes.io/instance=immich-server -o jsonpath='{.items[0].metadata.name}')
test "$NEWPOD" != "$OLDPOD" && echo POD_REPLACED
kubectl wait pod/"$NEWPOD" -n media --for=condition=Ready --timeout=10m
```
PASS = `NEW_DIGEST after ...`, `POD_REPLACED`, condition met. Can fail: after 10 min the old pod still prints
`sha256:fc880c1b...` (`DIGEST_NOT_CHANGED`); check `flux get helmrelease immich-server -n media` first.

4.2 CONTENTS ASSERTION: the schema did NOT move (the false-positive claim of §1, measured on the live DB):
```bash
kubectl exec -n media deploy/immich-postgres -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At \
  -c "select name from kysely_migrations order by name desc limit 1" \
  -c "select count(*) from kysely_migrations" \
  -c "select count(*) from information_schema.tables where table_schema=\$\$public\$\$ and table_type=\$\$BASE TABLE\$\$"'
```
PASS = `1792568637987-AddAssetOwnerIdUpdateIdIndex` / `104` / `85` (identical to lines 3, 4, 2 of the baseline). Can
fail: any migration in the new image adds a kysely row (count `105`+, a newer name) - then the plain revert of §5.1 is
NO LONGER safe and only §5.3 applies. Record the output in the window log either way.

4.3 CONTENTS ASSERTION: no data lost. Re-run the first 2.5 query; PASS = `person`, `user`, `album`, `library` equal
the baseline (`2426 2 0 2`); `asset` and `asset_face` `>=` baseline (night jobs add, never remove). Any decrease = STOP
and assess before anything else.

4.4 API answers as v3.4.3, features unchanged:
```bash
kubectl port-forward -n media svc/immich-server 22830:2283 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s localhost:22830/api/server/version; echo
curl -s localhost:22830/api/server/ping; echo
curl -s localhost:22830/api/server/features; echo
kill $PF 2>/dev/null
```
PASS = version contains `"major":3,"minor":4,"patch":3` (pre-state `"patch":2`, measured 2026-12-17), ping
`{"res":"pong"}`, and features byte-equal to the pre-state measured 2026-12-17:
`{"smartSearch":true,"facialRecognition":true,"duplicateDetection":true,"map":true,"backups":false,"reverseGeocoding":true,"importFaces":false,"sidecar":true,"search":true,"trash":true,"oauth":true,"oauthAutoLaunch":false,"ocr":true,"passwordLogin":true,"configFile":false,"email":false,"realtimeTranscoding":false}`.
A changed flag = a capability moved that §1 says does not; stop and read it before declaring PASS.

4.5 Smart search reaches the NEW ML (server -> ML wire contract, §1 item 3): in Chrome, logged in, run one smart
search (free-text, e.g. "beach") and confirm results render; then
`kubectl logs -n media "$MLPOD" | grep -ciE 'loading textual model'` >= 1 (the request reached the NEW ML pod: a
fresh pod has no model in memory, so the first text query must load the CLIP textual model; ML does not log requests
otherwise - measured 2026-12-17, `loading visual model` reads 5 over 120h on the live pod, through the ANSI codes).
Can fail: a server/ML contract break shows as an empty result, `0` here, and a server log line naming the ML request
failure. In an unattended run this step is SKIPPED and says so (needs a logged-in browser).

4.6 Metrics still scraped after the restart - the gate for the #33480 exporter rewrite (§1 item 1):
CONTROL: metric up - `up{job="immich-server",pod="$NEWPOD"}` returns two series (endpoints `metrics-api`,
`metrics-ms`), both `1` (measured on the v3.4.2 pod 2026-12-17: two series, both 1). A failed listener reads `0` or
no series for the new pod.
```bash
kubectl get --raw "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=up%7Bjob%3D%22immich-server%22%2Cpod%3D%22$NEWPOD%22%7D"
```
CONTROL: metric immich_users_total - CONTENTS ASSERTION: the series carrying the NEW pod name reads `2` (the `"user"`
count of the baseline; measured `2` on 2026-12-17). Empty or only the old pod name = the API exporter is not emitting.
```bash
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=immich_users_total'
```
Allow up to 3 scrape intervals (60 s each) before calling it failed.

4.7 Alerts quiet, measured from the push, not from Ready. Read no earlier than `$PUSH_TS + 15 min` AND the new pod's
`.status.startTime + 10 min`, whichever is later:
CONTROL: alertname ImmichServerNotReady - not firing.
CONTROL: alertname ImmichMLNotReady - not firing.
CONTROL: alertname ImmichPodCrashLooping - not firing.
(Same query as the `immich-alerts-quiet` premise; PASS = `"result":[]`.) Also
`kubectl get pod "$NEWPOD" -n media -o jsonpath='{.status.containerStatuses[?(@.name=="main")].restartCount}'` = `0`:
a pod that crash-looped before going Ready spends its alert `for:` window before Ready.

4.8 Public route still serves the app (hostname read from the route, not written here):
```bash
H=$(kubectl get httproute immich-server -n media -o jsonpath='{.spec.hostnames[0]}')
curl -s "https://$H/api/server/version"; echo      # "major":3,"minor":4,"patch":3
curl -s -o /dev/null -w '%{http_code}\n' "https://$H/"   # 200
```

4.9 One real view in Chrome (executor does this itself): open `https://$H/`, log in via the OAuth button, timeline
thumbnails load, open one photo (EXIF panel shows camera/date - the exiftool path, §1 item 2) and one video.

4.10 Mounts and GPU unchanged (SOP T2):
```bash
kubectl exec -n media deploy/immich-server -c main -- sh -c 'touch /libraries/x; ls /dev/dri'
```
PASS = `touch` fails with `Read-only file system` and the listing contains `renderD128`.

4.11 No startup/DB/exporter errors in the NEW pod's whole log (absence gate with its controls in the same step):
```bash
RE='downgrades are not supported|migration.*(fail|error)|QueryFailedError|error: relation|column .* does not exist|failed to start metrics server'
test "$NEWPOD" != "$OLDPOD" && echo POD_IS_NEW
kubectl logs -n media "$NEWPOD" -c main | wc -l                                   # > 0
kubectl logs -n media "$NEWPOD" -c main | grep -c 'Finished running migrations'   # positive control: >= 2 (old pod read 3 on 2026-12-17)
echo 'Failed to start metrics server: Error: listen EADDRINUSE' | grep -ciE "$RE"  # replay control: 1
kubectl logs -n media "$NEWPOD" -c main | grep -ciE "$RE"                         # GATE: 0 (old v3.4.2 pod: 0, 2026-12-17)
```
PASS = `POD_IS_NEW`, line count > 0, `Finished running migrations` >= 2, replay `1`, gate `0`. A line count of 0
makes the gate meaningless: re-read after 60 s, and if still empty use `--previous` and treat it as FAIL. (Note the
log carries ANSI colour codes; the patterns above match through them - measured on the live log.)

4.12 Next morning (not a window gate): `/data/backups` holds `immich-db-backup-<date>T020000-v3.4.3-pg16.10.sql.gz` of
roughly 422 MB. Then, once the sweep re-scans both images and agrees, close `F-c25dcac4` and `F-162bdc99` with
`runbooks/policy-cli.py finding close <id> --commit $BUMP` (resp. `$BUMP_ML`).

## 5. Rollback

**Decision first.** If v3.4.3 boots and serves (4.1-4.4 pass) but something minor is off, prefer leaving it and
reporting: the release is a security fix, and going back re-opens it.

5.1 **Server fails, §4.2 showed the schema unchanged (expected case)** - plain revert is safe, because no
migration ran and v3.4.2 starts on this schema:
```bash
git revert --no-edit $BUMP
git log -1 --format=%s && git show --stat HEAD     # one file, tag v3.4.3 -> v3.4.2
git push
```
Helm `upgrade.remediation.retries: 3` (rollback strategy) may already have rolled the Deployment back to v3.4.2 on its
own if the upgrade timed out (20m); that is harmless here for the same reason. Confirm per 5.4.

5.2 **ML fails (§4.0)** - do not push commit 2. Either `git revert --no-edit $BUMP_ML && git push` (back to
v3.4.1-openvino, imageID `97f60b06...`), or, if the failure is an OpenVINO/iGPU init regression and the operator
prefers moving forward, the SOP's suffix-less CPU tag at the same version (`v3.4.3`) as a new commit. ML is stateless;
the model cache on `immich-ml-cache` is reused by either image.

5.3 **Contingency only: data damaged (4.3 decrease) or §4.2 showed a schema move and v3.4.2 will not start.**
Then a plain revert is NOT enough. In order:
```bash
flux suspend helmrelease immich-server -n media                # rollback-only direct actions
kubectl scale deploy/immich-server -n media --replicas=0
kubectl get pods -n media -l app.kubernetes.io/instance=immich-server   # none
set -o pipefail
D="$HOME/immich-backups/pre-3.4.3/immich.sql.gz"
kubectl exec -n media deploy/immich-postgres -- sh -c \
  'psql -U "$POSTGRES_USER" -d postgres -v ON_ERROR_STOP=1 -c "DROP DATABASE \"$POSTGRES_DB\" WITH (FORCE)" -c "CREATE DATABASE \"$POSTGRES_DB\" OWNER \"$POSTGRES_USER\""'
gunzip -c "$D" \
 | sed "s/SELECT pg_catalog.set_config('search_path', '', false);/SELECT pg_catalog.set_config('search_path', 'public, pg_catalog', true);/g" \
 | kubectl exec -i -n media deploy/immich-postgres -- sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -v ON_ERROR_STOP=1 -q' \
 && echo RESTORE_OK
```
Re-run the 2.5 query: PASS = identical to `/tmp/immich-baseline.txt` (85 tables, 104 migrations, head
`1792568637987-AddAssetOwnerIdUpdateIdIndex`). Then `git revert --no-edit $BUMP`, check subject + `--stat`, `git push`,
`flux resume helmrelease immich-server -n media`, and confirm replicas `1`
(`kubectl get deploy immich-server -n media -o jsonpath='{.spec.replicas}'`; if 0, `kubectl scale deploy/immich-server -n media --replicas=1`).
Fallbacks if the Mac dump is unusable, in order: `$HOME/immich-backups/pre-3.4.3/nightly.sql.gz` (copied in §3.1 on
purpose: `/data/backups` is only mounted in the server pod, which this step scales to zero; **never** restore a dump
whose name carries `-v3.4.3-`), then the Longhorn backup of `pvc-300bd871-d960-4e7e-be03-ff2179e67e0c` per
`docs/sops/backup.md` (restore to a NEW volume; never delete `immich-pg-data-16`, and never touch the retained PG14
volume `immich-pg-data`).

5.4 Confirm back: server image `...immich-server:v3.4.2`, imageID `sha256:fc880c1b...06bd`, `/api/server/version`
`"patch":2`, 4.11 gate `0`, 4.6 both `up` series `1` for the reverted pod (still needs `IMMICH_HOST=0.0.0.0`, which
this plan never removes), 4.7 alerts quiet, HR Ready. ML per 5.2: `...:v3.4.1-openvino` (or left on v3.4.3-openvino:
the wire contract is identical, §1 item 3).

Data-loss bound (5.3 only): DB writes between §3.1 and the restore (job output, album/share edits on a read-only
viewer; regenerable by re-queuing jobs). Originals sit on a `ro` mount and are never at risk. No PVC or PV is created,
deleted or patched, and nothing is removed from either CIFS share (`docs/sops/storage-safety.md`).

Cleanup (any time later): `rm -rf "$HOME/immich-backups/pre-3.4.3"` after a 7-day soak.

## 6. Interference notes

- **No retries guard this time, on purpose.** Earlier immich plans set `upgrade.remediation.retries: 3 -> 0` because
  a Helm auto-rollback onto a MIGRATED DB crash-loops the old server (2026-10-12). With zero migrations in this hop, a
  Helm rollback to v3.4.2 lands on an unchanged schema and is the desired outcome, so the guard (and its follow-up
  restore commit) is dropped. §4.2 verifies the "no migration" premise live; if it ever reads a new kysely row, the
  guard reasoning applies again and only §5.3 is a valid rollback.
- **Step 0 must not touch immich.** The `*immich*` deny rule holds both images; PR #750 must not be merged by
  auto-update (finding `F-2efa3b1f`, the grouped-PR bypass). If Step 0 somehow applied it, premise
  `server-image-is-v3.4.2` fails and this plan is stale.
- **i915 / nuc14-03.** Both pods (and jellyfin, memory-machine-app) hold `gpu.intel.com/i915` on k8s-nuc14-03
  (allocatable 5 today). Each Recreate frees then re-claims a slot; ML first, then server, never both at once. Hence
  the intel-fleet / helm-drift-detection conflicts. Other i915 plans (plex, makemkv) are ordering-only (`shared`).
- **Thermal:** server `cpu: "4"` and ML `cpu: "3"` limits are standing thermal bounds - do not touch them.
  (`talos-power-tuning-ab`, blocked, changes the power envelope; not a window conflict for this plan.)
- **immich-postgres on nuc14-03** takes the scratch-restore load (index builds, ~1.2 GB); no other plan in this window
  should be measuring nuc14-03 thermals.
- **Prometheus is this plan's instrument.** `kube-prometheus-stack-94.7.1` is `exclusive: true` and cannot share the slot.
- **Public route** (`envoy-external`) is unchanged; users see a 1-2 min outage per pod.
- **Execution class:** `capability_change: false`, `rollback_class: backup-restore` with `backup_gate` +
  `restore_proof`, `risk: low` -> eligible for an unattended night once reviewed (SD-10/SD-11), except §4.5/§4.9 need a
  browser: an unattended run records them as SKIPPED and relies on 4.4/4.6/4.8/4.11.
- **Reciprocity:** none of the seven `conflicts_with` plans list `immich-3.4.3` (new plan_id); `window-scheduler.py`
  honours a one-sided declaration, so serialisation holds from this side.
