---
plan_id: anythingllm-1.20                 # id kept on purpose (re-planned in place; findings and windows resolve by it)
component: anythingllm
pr: 728                                   # Renovate "1.20.0 -> 1.21.0", OPEN, held by auto-update gate=structural
kind: image
current: "1.20.0"                         # live 2026-12-14: deploy image mintplexlabs/anythingllm:1.20.0, pod
                                          # anythingllm-d8b7dbcc9-shjxh (started 2026-11-30T23:57:49Z, k8s-nuc14-03),
                                          # imageID ...@sha256:3e2b7bc8... (= Docker Hub index digest of 1.20.0)
target: "1.21.0"                          # Docker Hub index digest sha256:7e2815041a52827b60144367091d8d1277548e8ecfb5accd88b1b81f70f26f86
                                          # (tags 1.21.0 and 1.21, pushed 2026-12-11T01:31Z; `latest`/`master` are a
                                          # DIFFERENT digest 3e4502fe... -- pin 1.21.0, never follow latest)
update_type: minor
risk: medium                              # 4 forward-only Prisma migrations at boot (not 2: see §1) + Prisma 5 -> 7
                                          # runtime swap. Data is small and fully covered by a pre-bump tarball (§2.6)
                                          # plus the nightly Longhorn backup (§2.3), so not high.
est_duration_min: 30                      # ~10 pre-checks + backup, ~10 merge/roll (large image pull inside the
                                          # Recreate gap), ~10 verification. Rollback (§5) adds ~20.
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/anythingllm             # image tag 1.20.0 -> 1.21.0 (PR #728) + temporary upgrade.remediation change (§3.1/§3.4)
    - deployment/anythingllm              # Recreate roll (old pod gone before the new one pulls + migrates)
    - pvc/anythingllm-storage-claim       # NOT edited. SQLite schema migrated in place; lancedb compacted by 1.21's
                                          # new optimize-lancedb job. Longhorn dynamic PV pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf.
    - volume/storage/pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf   # detach/re-attach on the roll; restore only in §5
  shared: [longhorn, monitoring, helm-controller]          # longhorn: re-attach of one volume (and §5 restore pod). monitoring: §4.4 reads Prometheus.
depends_on: []
# 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
conflicts_with:
  - longhorn-1.13.0                    # (b) rolls Longhorn engines/CSI incl. this plan's volume; races detach/re-attach
  - flux-oci-chart-sources             # (a)+(b) stage 5 rewrites + rolls the same HelmRelease/Deployment
  - longhorn-priority-class-critical   # (b) detaches all Longhorn volumes, scales ai to 0, rolls storage layer
  - talos-linux-1.14.6                 # (b) node roll evicts pod + re-attaches RWO volume mid-migration
  - etcd-timeouts-5000-500             # (b) etcd restarts stall apiserver mid-roll/census; rollback is backup-restore
  - flux-reconciler-impersonation      # (b) swaps helm-controller identity while §3.3 waits on it
exclusive: false
security_ref: F-1f5eb098                  # security driver on the 1.20.0 image; detail in sweep_findings only.
finding_refs: [F-2d0f09e2]                # version finding 1.20.0 -> 1.21, status new (re-opened), last seen 2026-12-14.
capability_change: true                   # 1.21.0 adds custom roles + permissions in multi-user mode (we run MultiUserMode=true),
                                          # scoped developer API keys, and a redesigned embed widget with threads + thumbs-up
                                          # feedback (new embed_chats.feedbackScore column). New permission/feature surfaces.
rollback_class: backup-restore            # forward-only migrations: a git revert alone leaves 1.20.0 on a 1.21 schema.
                                          # Rollback = revert + restore anythingllm.db + lancedb from the §2.6 tarball (§5).
backup_gate: "Pre-check 2.6: a tarball of anythingllm.db + lancedb taken from the running 1.20.0 pod into $W prints GZ_OK (gzip -t) AND BACKUP_OK, which requires size > 0, the DB sha256 before the tar, after the tar and inside the tarball all equal, and the lancedb/ name-size-mtime fingerprint unchanged across the tar. Second restore point (not gating) is the newest Completed Longhorn Backup CR of the volume, age-gated in 2.3. Both 2.6 lines must print before the PR is merged."
restore_proof: "Pre-check 2.6b, read-only on the Mac: the 2.6 tarball extracts into $W/rp and sqlite3 -readonly on the extracted anythingllm.db prints exactly the two lines ok and 40 (PRAGMA integrity_check plus the count of applied, non-rolled-back _prisma_migrations rows) => RESTORE_PROOF_OK. Shown to fail 2026-12-14 on a half-truncated copy (malformed), a missing file (unable to open) and a copy with one migration row removed (39). RESTORE_PROOF_FAIL is NO-GO."
review: needs-fix@2026-12-14   # plan-reviewer 2026-12-14: needs-fix (see status note)
status: draft   # 2026-12-14 final scheduler: NEEDS-FIX (premises 8/8 PASS): §3.2/§5.1 only `git fetch` -> §5.1 rollback sed matches nothing, commit fails, image never reverted; use `git pull --rebase --autostash` + assert one-line numstat before commit, and pull before every push
window: null   # 2026-12-14: needs-fix, not slotted
premises:
  - id: live-image-is-1.20.0
    why: "If the Deployment already moved, the §2.5 PRE census is not a 1.20.0 baseline and §4 expectations are wrong."
    run: kubectl get deploy -n ai anythingllm -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: mintplexlabs/anythingllm:1.20.0
  - id: running-pod-is-1.20.0-digest
    why: "The §2.6 tarball must be taken from the 1.20.0 schema (40 migrations); another digest means another image runs."
    run: kubectl get pod -n ai -l app.kubernetes.io/name=anythingllm -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'
    expect_matches: 'sha256:3e2b7bc8eb0f73a130fc575f1372bd4e7189e399a63c037497fc183c141fc0ae$'
  - id: pr-728-branch-targets-1.21.0
    why: >-
      The step merges Renovate PR #728. The runner refuses `gh`, so this reads the fetched PR branch.
      A count other than 1 (Renovate moved the PR to another tag) fails. A DELETED branch (PR merged
      or closed) fails ONLY after a pruned fetch: this repo sets neither fetch.prune nor
      remote.origin.prune (checked 2026-12-14), so a plain `git fetch origin` keeps the stale
      origin/renovate/... ref and this premise still prints 1. §2 therefore runs
      `git fetch --prune origin` first. §2.1 (`gh pr view`, state OPEN) is the authoritative check.
    run: >-
      git show origin/renovate/mintplexlabs-anythingllm-1.x:kubernetes/apps/ai/anythingllm/app/helmrelease.yaml | grep -c 'tag: "1.21.0"'
    expect_exact: "1"
  - id: strategy-is-recreate
    why: "RWO Longhorn + replicas 1: RollingUpdate would Multi-Attach-deadlock (docs/sops/longhorn-rwo-multi-attach.md)."
    run: kubectl get deploy -n ai anythingllm -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: data-volume-healthy
    why: "A degraded Longhorn volume turns the roll's re-attach (and any §5 restore) into a data risk."
    run: kubectl get volume -n storage pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf -o jsonpath='{.status.robustness}'
    expect_exact: healthy
  - id: newest-volume-backup-completed
    why: >-
      Second restore point behind the §2.6 tarball. Proves the newest Backup CR of this volume is
      Completed; its AGE is gated in §2.3 (longhorn-backup-age.py, which the runner refuses).
      Measured 2026-12-14: "Completed 2026-12-13T23:05:22Z".
    run: kubectl get backups.longhorn.io -n storage -l backup-volume=pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf --sort-by=.metadata.creationTimestamp -o custom-columns=S:.status.state,T:.status.snapshotCreatedAt --no-headers | tail -1
    expect_matches: '^Completed\s+20\d\d-\d\d-\d\dT'
  - id: backup-recurring-job-retain-7
    why: "§5.3 reasons that the pre-window Longhorn backup survives ~7 nights; a different retain changes that."
    run: kubectl get recurringjobs.longhorn.io -n storage daily-backup-all-volumes -o jsonpath='{.spec.task} {.spec.retain}'
    expect_exact: backup 7
  - id: helmrelease-ready
    why: "A failing HR would make a post-merge failure unattributable."
    run: kubectl get helmrelease -n ai anythingllm -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-18"
replanned: "2026-12-14"                   # in place, third time: retarget 1.20.0 -> 1.21.0 (PR #728). Earlier: 2026-11-27
                                          # (remainder plan after #555 landed), 2026-11-30 (restore point by label).
---

# anythingllm: 1.20.0 -> 1.21.0 (PR #728) — 4 forward-only Prisma migrations, Prisma 5 -> 7

## 1. Summary & why held

**What changes.** One line in `kubernetes/apps/ai/anythingllm/app/helmrelease.yaml`:
`tag: "1.20.0"` -> `tag: "1.21.0"` (PR #728, branch `renovate/mintplexlabs-anythingllm-1.x`,
CI `Flate Render Gate` + both Flux Local Diff checks SUCCESS, MERGEABLE on 2026-12-14).
Docker Hub `1.21.0` = index digest `sha256:7e2815041a52827b60144367091d8d1277548e8ecfb5accd88b1b81f70f26f86`
(also tag `1.21`, pushed 2026-12-11T01:31Z). `latest`/`master` resolve to `3e4502fe...`, a later
build: pin `1.21.0` only. GitHub release `v1.21.0` is GA (stable), which resolves the coverage
"CHANNEL UNRESOLVED" drift note.

**Why held (gate=structural), and the hold reason undercounts.** auto-update saw new files under
`server/prisma/migrations/` and named two. The upstream tree diff `v1.20.0..v1.21.0` of
`server/prisma/migrations` (GitHub contents API, 40 -> 44 directories) shows **four**:

| migration | SQL |
|---|---|
| `20261203120000_add_hot_path_indexes` | 10 `CREATE INDEX` on workspace_documents / document_vectors / workspace_chats / workspace_users / embed_chats |
| `20261207120000_add_embed_chat_feedback_score` | `ALTER TABLE "embed_chats" ADD COLUMN "feedbackScore" BOOLEAN` |
| `20261209000000_add_api_key_scopes` | `ALTER TABLE "api_keys" ADD COLUMN "scope" TEXT`, `... "scopeConfig" TEXT` |
| `20261210000000_add_custom_roles` | `ALTER TABLE "invites" ADD COLUMN "role" TEXT`; `CREATE TABLE "roles"` + unique index |

All are additive: no table is rewritten and no existing row is changed. All are forward-only. A
1.20.0 binary on this schema is an untested combination, so the rollback restores data (§5) and
does not rely on a plain revert.

**The other structural change, from the release notes ("Prisma 7 and a round of performance work").**
"We upgraded the database layer from Prisma 5 to Prisma 7.10.1 (#7277). There is no Rust query
engine anymore... The Docker image ships only the generated client and applies pending migrations
on boot." The entrypoint changes from `npx prisma migrate deploy` (1.20.0) to
`node prisma/migrate.js` (1.21.0). That script applies each `migration.sql` with better-sqlite3 and
keeps Prisma's bookkeeping: one `_prisma_migrations` row per migration, and the log line
`Applied N migration(s): ...`. It wraps each migration in no transaction, and a failed migration
"blocks every later run until it is resolved". So a failure mid-migration crash-loops the pod and
needs the §5 restore. `server/utils/prisma` now builds the client with the better-sqlite3 adapter,
so a bare `new PrismaClient()` throws on 1.21. The §4.3 census therefore loads the app's own
`./utils/prisma` module, which was checked live on 1.20.0 today. `@lancedb/lancedb` stays at
0.30.0. The new `optimize-lancedb` background job (every 12 h) compacts the table files on disk,
so the tarball also covers `lancedb/`.

**"Before you upgrade" notes:** Chroma Cloud is removed. We run `VECTOR_DB: lancedb`, so it does
not apply. "Bare-metal installs need Node 20.19 or newer". Docker images are unaffected.

**Capability change (re-assessed against the notes): true.** Multi-user mode is on
(`api_multiuser=true` in the census). 1.21.0 adds admin-defined custom roles and permissions
(#7561), scoped developer API keys (#7227/#7589; "Existing keys keep full access"; we have 0 keys),
and an embed widget with threads and thumbs-up feedback (#7279; we have 0 embed configs). No
existing role, key or route changes. The app stays on `envoy-internal` only.

**Driver.** Security finding `security_ref: F-1f5eb098` on the 1.20.0 image ("newer upstream tag
available"; detail in sweep_findings only), plus version finding F-2d0f09e2 (1.20.0 -> 1.21). That
finding is open again (status `new`, last seen 2026-12-14), so it is not the "already resolved"
row the previous revision cited.

**History, and why the old storage-recovery content is gone.** This plan was the 1.19.0 -> 1.20.0
plan (#555, auto-merged 2026-11-19, `a7cfb7560`). It was re-planned twice as a remainder plan for
an ext4 `shutdown` fault on the data volume (2026-11-21). The fault's baseline evidence, measured
2026-11-27 on pod `anythingllm-d8b7dbcc9-rvgmj`: mount `rw,relatime,shutdown`, `ls` gave
`Input/output error`, the census printed `unable to open database file`, and the pod log held a
**non-zero** EIO / `unable to open database` line count (7 failing job runs a day from
2026-11-21T02:37Z). **The volume recovered outside this plan.** The pod was re-created on
2026-11-30T23:57:49Z, with no git commit for it, and now runs as `anythingllm-d8b7dbcc9-shjxh` on
k8s-nuc14-03. Read-only checks on 2026-12-14:
- `/proc/mounts`: `/dev/longhorn/pvc-b32f29a6-... /app/server/storage ext4 rw,relatime 0 0`, with no `shutdown`.
- `ls` of the storage dir works, `lost+found` is empty (fsck dropped nothing), and `lancedb/` was last written 2026-12-12.
- The EIO / `unable to open database` count over the whole pod log is `0`, and it was `>0` on the faulted pod.
- 104 `Worker for job "cleanup-...` lines, each `exited with code 0`.
- restartCount `0`, and the Longhorn volume is `attached/healthy`.
- The census today matches the 2026-11-18 baseline: 2 workspaces, 293 workspace documents, 8 chats,
  2 users (1 admin), 5 system settings, 40 migrations, `lance_paperless=1241` with 3 search hits.

The fsck reasoning, the pre-fsck restore and the restic/pre-fault options are therefore deleted.
What carries over is the never-run §4.3 contents census, now run as PRE vs POST around this bump.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
git fetch --prune origin    # --prune: without it a deleted PR branch survives as a stale ref (premise pr-728-...)
W="$HOME/maintenance-backups/anythingllm-1.21.0-$(date -u +%Y%m%d)"   # DURABLE, outside the repo (holds app data; never commit)
mkdir -p "$W" && chmod 700 "$W"
P=$(kubectl get pod -n ai -l app.kubernetes.io/name=anythingllm -o jsonpath='{.items[0].metadata.name}')
echo "W=$W P=$P"

# 2.0 Premises: all eight must PASS.
.venv/bin/python3 runbooks/plan-premises.py anythingllm-1.20 --require-premises

# 2.1 The PR is still OPEN, still green, still the 1-line tag change.
#     PASS: state OPEN, mergeable MERGEABLE, every check SUCCESS, diff = exactly the tag line.
#     Measured 2026-12-14: OPEN / MERGEABLE / Flate Render Gate + 2x Flux Local Diff SUCCESS, head 5e12d00fe.
gh pr view 728 --json state,mergeable,headRefOid,statusCheckRollup \
  -q '{state,mergeable,head:.headRefOid[0:9],checks:[.statusCheckRollup[]|{n:(.name // .context),c:(.conclusion // .state)}]}'
git diff HEAD...origin/renovate/mintplexlabs-anythingllm-1.x --stat     # PASS: "1 file changed, 1 insertion(+), 1 deletion(-)"

# 2.2 Tag 1.21.0 still resolves to the reviewed digest. Upstream can re-push a tag.
#     PASS: prints sha256:7e2815041a52827b60144367091d8d1277548e8ecfb5accd88b1b81f70f26f86.
#     It can fail: the same call for tag `latest` prints sha256:3e4502fe... (measured 2026-12-14).
#     Any other digest => STOP and re-plan. Do not merge.
T=$(curl -s 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:mintplexlabs/anythingllm:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -sI -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json' \
  https://registry-1.docker.io/v2/mintplexlabs/anythingllm/manifests/1.21.0 | grep -i docker-content-digest

# 2.3 Second restore point: a FRESH Longhorn backup of the volume (the 23:00 UTC RecurringJob).
#     PASS: rc 0 and "FRESH via backup-cr backup=backup-<id>". Measured 2026-12-14:
#     "9.3h FRESH via backup-cr backup=backup-c5beeb6f0ec04a6f at=2026-12-13T23:05:22Z" rc 0;
#     the same call with --max-hours 1 printed STALE rc 1, so the gate can fail.
#     STALE => do not take a manual all-volumes backup for this plan: the §2.6 tarball is the
#     primary restore point. Record STALE in the window log and continue only if §2.6 passes.
.venv/bin/python3 runbooks/longhorn-backup-age.py pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf --max-hours 26; echo "rc=$?"
LH_BACKUP=$(kubectl get backups.longhorn.io -n storage -l backup-volume=pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf \
  --sort-by=.metadata.creationTimestamp -o jsonpath='{.items[-1:].metadata.name}')
kubectl get backups.longhorn.io -n storage "$LH_BACKUP" -o jsonpath='LH_BACKUP={.metadata.name} {.status.state} {.status.size} {.status.snapshotCreatedAt}{"\n"}'
#     Record LH_BACKUP in the window log. Measured: "backup-c5beeb6f0ec04a6f Completed 574619648 2026-12-13T23:05:22Z".

# 2.4 No Longhorn work in flight on this volume.
#     PASS: two replica lines and one engine line, all "running".
kubectl get replicas.longhorn.io -n storage -l longhornvolume=pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf \
  -o custom-columns=N:.metadata.name,NODE:.spec.nodeID,STATE:.status.currentState --no-headers
kubectl get engines.longhorn.io -n storage -l longhornvolume=pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf \
  -o custom-columns=N:.metadata.name,NODE:.spec.nodeID,STATE:.status.currentState --no-headers

# 2.5 PRE contents census, live on 1.20.0 (replaces the hard-coded 2026-11-18 baseline).
#     Writes the three helper files used by §4 and §5 into $W.
cat > "$W/allm-census.js" <<'EOF'
// Read-only census of AnythingLLM state. Prints one KEY=VALUE per line.
// Uses the app's own Prisma module: 1.21.0 (Prisma 7) needs the better-sqlite3 adapter that
// server/utils/prisma wires up; a bare `new PrismaClient()` throws there. Works on 1.20.0 too.
const p = require("./utils/prisma");
const lancedb = require("@lancedb/lancedb");
(async () => {
  const out = {};
  out.workspaces = await p.workspaces.count();
  out.workspace_documents = await p.workspace_documents.count();
  out.workspace_chats = await p.workspace_chats.count();
  out.users = await p.users.count();
  out.users_admin = await p.users.count({ where: { role: "admin" } });
  out.system_settings = await p.system_settings.count();
  out.api_keys = await p.api_keys.count();
  out.embed_configs = await p.embed_configs.count();
  const m = await p.$queryRawUnsafe("SELECT migration_name FROM _prisma_migrations WHERE finished_at IS NOT NULL AND rolled_back_at IS NULL ORDER BY migration_name");
  out.prisma_migrations = m.length;
  out.prisma_migration_names = m.map(r => r.migration_name).join(",");
  await p.$disconnect();
  const db = await lancedb.connect("/app/server/storage/lancedb");
  for (const n of (await db.tableNames()).sort()) {
    const t = await db.openTable(n);
    out["lance_" + n] = await t.countRows();
    const rows = await t.query().limit(1).toArray();
    const hits = rows.length ? await t.search(Array.from(rows[0].vector)).limit(3).toArray() : [];
    out["lance_" + n + "_search_hits"] = hits.length;
  }
  const s = (await (await fetch("http://127.0.0.1:3001/api/setup-complete")).json()).results;
  out.api_vectordb = s.VectorDB; out.api_llm = s.LLMProvider; out.api_multiuser = s.MultiUserMode;
  for (const k of Object.keys(out)) console.log(k + "=" + out[k]);
})().catch(e => { console.log("CENSUS_ERROR=" + e.message); process.exit(1); });
EOF
cat > "$W/allm-compare.py" <<'EOF'
import sys
# 1.21.0 adds exactly these four (upstream tree v1.20.0..v1.21.0, server/prisma/migrations).
EXPECTED_NEW = {
    "20261203120000_add_hot_path_indexes",
    "20261207120000_add_embed_chat_feedback_score",
    "20261209000000_add_api_key_scopes",
    "20261210000000_add_custom_roles",
}
if sys.argv[1] == "--rollback":   # after a §5 restore to 1.20.0: no new migration may remain
    EXPECTED_NEW = set(); sys.argv.pop(1)
def load(p):
    d = {}
    for line in open(p):
        line = line.strip()
        if "=" in line and not line.startswith("prisma:"):
            k, v = line.split("=", 1); d[k] = v
    return d
pre, post = load(sys.argv[1]), load(sys.argv[2])
bad = []
if not pre or "CENSUS_ERROR" in pre: bad.append("PRE census empty/errored")
if not post: bad.append("POST census empty")
if "CENSUS_ERROR" in post: bad.append("POST census error: " + post["CENSUS_ERROR"])
for k, v in pre.items():
    if k not in post: bad.append(f"MISSING {k} (pre={v})")
    elif k == "workspace_chats":
        if int(post[k]) < int(v): bad.append(f"{k} shrank {v}->{post[k]}")
    elif k == "prisma_migrations":
        if int(post[k]) != int(v) + len(EXPECTED_NEW):
            bad.append(f"{k} {v}->{post[k]} (want exactly pre+{len(EXPECTED_NEW)})")
    elif k == "prisma_migration_names":
        a, b = set(v.split(",")), set(post[k].split(","))
        if a - b: bad.append(f"migrations VANISHED: {sorted(a - b)}")
        if (b - a) != EXPECTED_NEW: bad.append(f"new migrations {sorted(b - a)} != expected {sorted(EXPECTED_NEW)}")
    elif post[k] != v: bad.append(f"{k} changed {v}->{post[k]}")
for k in post:
    if k not in pre: bad.append(f"NEW {k}={post[k]}")
print("CENSUS_FAIL\n  " + "\n  ".join(bad) if bad else f"CENSUS_OK ({len(pre)} keys; +{len(EXPECTED_NEW)} migrations as expected)")
sys.exit(1 if bad else 0)
EOF
kubectl exec -n ai -i "$P" -c anythingllm -- sh -c 'cd /app/server && node -' < "$W/allm-census.js" \
  | grep -v '^prisma:' > "$W/allm-pre.txt"
grep -v '^prisma_migration_names=' "$W/allm-pre.txt"
python3 "$W/allm-compare.py" --rollback "$W/allm-pre.txt" "$W/allm-pre.txt"
#     PASS: "CENSUS_OK (15 keys; +0 migrations as expected)", and allm-pre.txt shows prisma_migrations=40
#     with no CENSUS_ERROR. Measured live 2026-12-14 on 1.20.0: 15 keys, prisma_migrations=40,
#     workspaces=2, workspace_documents=293, workspace_chats=8, users=2, users_admin=1, system_settings=5,
#     api_keys=0, embed_configs=0, lance_paperless=1241, lance_paperless_search_hits=3,
#     api_vectordb=lancedb, api_llm=ollama, api_multiuser=true.
#     NOTE: filter with '^prisma:' (colon). A '^prisma' filter also eats the prisma_migrations keys.

# 2.6 PRIMARY restore point: data tarball of anythingllm.db + lancedb, taken on 1.20.0 BEFORE the merge.
#     L1/L2 fingerprint lancedb/ (every file's name, size, mtime) before and after the tar, so a
#     LanceDB write during the copy (e.g. a Paperless sync embedding) is caught like a DB write is.
LQ='cd /app/server/storage && find lancedb -type f -exec stat -c "%n %s %Y" {} + | sort | sha256sum'
H1=$(kubectl exec -n ai "$P" -c anythingllm -- sha256sum /app/server/storage/anythingllm.db | cut -d' ' -f1)
L1=$(kubectl exec -n ai "$P" -c anythingllm -- sh -c "$LQ" | cut -d' ' -f1)
kubectl exec -n ai "$P" -c anythingllm -- sh -c 'cd /app/server/storage && tar czf - anythingllm.db lancedb' > "$W/allm-pre-bump.tgz"
H2=$(kubectl exec -n ai "$P" -c anythingllm -- sha256sum /app/server/storage/anythingllm.db | cut -d' ' -f1)
L2=$(kubectl exec -n ai "$P" -c anythingllm -- sh -c "$LQ" | cut -d' ' -f1)
HT=$(tar xzOf "$W/allm-pre-bump.tgz" anythingllm.db | shasum -a 256 | cut -d' ' -f1)
SZ=$(stat -f %z "$W/allm-pre-bump.tgz"); SHA=$(shasum -a 256 "$W/allm-pre-bump.tgz" | cut -d' ' -f1)
gzip -t "$W/allm-pre-bump.tgz" && echo GZ_OK
echo "TARBALL=$W/allm-pre-bump.tgz size=$SZ sha256=$SHA db_sha256=$HT lance_fp=$L1" | tee "$W/allm-pre-bump.sha"
[ "$SZ" -gt 0 ] && [ -n "$H1" ] && [ "$H1" = "$H2" ] && [ "$H1" = "$HT" ] \
  && [ -n "$L1" ] && [ "$L1" = "$L2" ] && echo BACKUP_OK || echo "BACKUP_FAIL (H1=$H1 H2=$H2 HT=$HT L1=$L1 L2=$L2)"
#     PASS: GZ_OK and BACKUP_OK. That means the size is >0, the DB checksum before the tar, after
#     the tar, and inside the tarball are identical, and the lancedb/ fingerprint did not move
#     during the tar, so no write landed mid-copy. Record the TARBALL line in the window log.
#     Measured 2026-12-14 (read-only dry run): size=5074013, 891 entries (882 lancedb files in the
#     tar = 882 from `find lancedb -type f`), the three DB checksums equal, L1 = L2
#     (5b5eae0f...), BACKUP_OK.
#     It can fail: an empty file printed "gzip: ... unexpected end of file" and BACKUP_FAIL (size=0).
#     The L check can fail: the same listing with one file left out (what a file added mid-tar
#     looks like) hashed dd3e1b35... != 5b5eae0f... and printed the FAIL branch (2026-12-14).
#     BACKUP_FAIL with H1 != H2 or L1 != L2 => a write raced the copy. Re-run 2.6 once. Still
#     failing => STOP.

# 2.6b RESTORE PROOF (read-only, on the Mac): the tarball extracts and its DB opens, passes SQLite's
#     own integrity check, and carries the 40 applied 1.20.0 migrations. A backup that exists is
#     not a backup that restores; this is the `restore_proof` gate in the frontmatter.
mkdir -p "$W/rp" && tar xzf "$W/allm-pre-bump.tgz" -C "$W/rp"
RP=$(sqlite3 -readonly "$W/rp/anythingllm.db" 'PRAGMA integrity_check; SELECT count(*) FROM _prisma_migrations WHERE finished_at IS NOT NULL AND rolled_back_at IS NULL;' 2>&1)
[ "$RP" = "$(printf 'ok\n40')" ] && echo RESTORE_PROOF_OK || echo "RESTORE_PROOF_FAIL [$RP]"
#     PASS: RESTORE_PROOF_OK (the output is exactly the two lines `ok` and `40`). /usr/bin/sqlite3
#     ships with macOS. Measured 2026-12-14 on a read-only copy of the live DB: RESTORE_PROOF_OK.
#     It can fail (same day, scratch copies): a copy truncated to half printed "database disk
#     image is malformed"; a missing file printed "unable to open database"; a copy with one
#     migration row removed printed `ok` / `39`. All three printed RESTORE_PROOF_FAIL.
#     Compare BOTH lines, never `ok` alone: without -readonly, sqlite3 on a MISSING path creates an
#     empty DB and still prints `ok` (measured). RESTORE_PROOF_FAIL => STOP; do not merge.
#     $W/rp holds app data: it goes with $W (kept 7 days, never committed).

# 2.7 Baseline of the §4.2/§4.4 log gates on the OLD pod (proves they read something).
kubectl logs -n ai "$P" -c anythingllm | grep -c 'Applied 4 migration(s)'           # measured 0 (1.20 logs "No pending migrations to apply.")
kubectl logs -n ai "$P" -c anythingllm | grep -c -i -E 'EIO|unable to open database'  # measured 0 (was >0 on the 2026-11-27 faulted pod)
```

## 3. Steps

Follow `docs/sops/application-update.md` (attended, startup-migration app). The work splits into
three commits on `main`, plus the PR merge. Commit with `git commit --only <path>` and check
`git log -1 --format=%s` before every push (shared worktree).

```bash
cd /Users/mu/code/cberg-home-nextgen
HR=kubernetes/apps/ai/anythingllm/app/helmrelease.yaml

# 3.0 Silence + update marker (SOP Step 1). Use a 4 h TTL.
runbooks/update-marker.sh add anythingllm ai 4 "1.20.0->1.21.0 (plan anythingllm-1.20)"
#     Alertmanager silence per SOP Step 1: matchers namespace=ai, alertname=~"AnythingLLM.*|Kube(Pod|Deployment).*".

# 3.1 Disable Flux upgrade remediation for this attempt (SOP Step 2). With retries: 1, a slow
#     image pull + migration past the 10m upgrade timeout triggers a Helm rollback to 1.20.0 on a
#     migrated DB, and maxHistory: 1 makes even that unreliable. This changes no values, so no pod rolls.
python3 -c "
import sys;p=sys.argv[1];s=open(p).read();old='    remediation:\n      retries: 1\n';assert s.count(old)==1,s.count(old)
open(p,'w').write(s.replace(old,'    remediation:\n      retries: 0\n      remediateLastFailure: false\n'))" "$HR"
git diff "$HR"
#     Expected diff (dry-tested on a scratch copy 2026-12-14):
#     -      retries: 1
#     +      retries: 0
#     +      remediateLastFailure: false
git commit --only "$HR" -m "chore(anythingllm): disable upgrade remediation for the 1.21.0 migration (plan anythingllm-1.20)"
git log -1 --format=%s && git push
kubectl get pod -n ai -l app.kubernetes.io/name=anythingllm -o jsonpath='{.items[0].metadata.name}{"\n"}'   # same name as $P: no roll

# 3.2 Merge PR #728 (only after §2.6 printed GZ_OK + BACKUP_OK and §2.6b printed RESTORE_PROOF_OK).
gh pr merge 728 --squash --delete-branch
git fetch origin main
MERGE_SHA=$(git log origin/main -1 --format=%H -- "$HR"); MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
git log -1 --format='%h %s' "$MERGE_SHA"    # PASS: subject names mintplexlabs/anythingllm 1.20.0 -> 1.21.0 (#728)
echo "MERGE_SHA=$MERGE_SHA MERGED_AT=$MERGED_AT"   # record in the window log; §5 reverts it

# 3.3 Wait for the NEW generation. Do not trust rollout status until the spec says 1.21.0
#     (rollout status green-lights the old generation). Poll the spec for up to 15 min.
for i in $(seq 1 30); do
  IMG=$(kubectl get deploy -n ai anythingllm -o jsonpath='{.spec.template.spec.containers[0].image}')
  [ "$IMG" = "mintplexlabs/anythingllm:1.21.0" ] && break; sleep 30
done; echo "spec image: $IMG"
if [ "$IMG" != "mintplexlabs/anythingllm:1.21.0" ]; then
  echo 'STOP: spec not 1.21.0 after 15 min - check flux get hr -n ai anythingllm; this is NOT a §5 trigger (no migration ran)'
else
  kubectl rollout status deploy/anythingllm -n ai --timeout=900s
fi
#     The guard exists because rollout status green-lights the OLD generation when the spec never
#     moved; §4.1 would then FAIL and route to a §5 data restore that is not needed. Dry-tested
#     2026-12-14: IMG=1.20.0 and IMG="" both print STOP; IMG=1.21.0 reaches rollout status.
#     On STOP: confirm $P still runs with imageID ...3e2b7bc8 (the 1.20.0 pod never stopped, so
#     no migration ran) and hand to the operator. If the bump is abandoned, a plain
#     `git revert $MERGE_SHA` plus the 3.4 remediation restore is the whole rollback; no data restore.
#     Recreate: the outage starts when the old pod terminates. It covers the image pull (large image)
#     plus the boot migration.
#     Pod in CrashLoopBackOff, or rollout timeout => read the log, then go to §5:
P2=$(kubectl get pod -n ai -l app.kubernetes.io/name=anythingllm -o jsonpath='{.items[0].metadata.name}')
kubectl logs -n ai "$P2" -c anythingllm --previous 2>/dev/null | grep -i -E 'migration|failed' | head
#     "Migration <name> failed: ..." or "Failed migration(s) must be resolved first" => §5 (data restore).
#     "Multi-Attach" in `kubectl describe pod` => the strategy premise lied. STOP, see longhorn-rwo-multi-attach.md.

# 3.4 Only after §4.1-§4.4 PASS: restore remediation (inverse edit, also dry-tested), then clear the marker.
python3 -c "
import sys;p=sys.argv[1];s=open(p).read();old='    remediation:\n      retries: 0\n      remediateLastFailure: false\n';assert s.count(old)==1,s.count(old)
open(p,'w').write(s.replace(old,'    remediation:\n      retries: 1\n'))" "$HR"
git diff "$HR"            # expected: the exact inverse of 3.1
git commit --only "$HR" -m "chore(anythingllm): restore upgrade remediation after 1.21.0 (plan anythingllm-1.20)"
git log -1 --format=%s && git push
runbooks/update-marker.sh clear anythingllm   # and delete the Alertmanager silence
```

## 4. Verification

**4.1 Artifact + mount.**
```bash
P2=$(kubectl get pod -n ai -l app.kubernetes.io/name=anythingllm -o jsonpath='{.items[0].metadata.name}')
kubectl get pod -n ai "$P2" -o jsonpath='{.status.containerStatuses[0].imageID}{"\n"}'
kubectl exec -n ai "$P2" -c anythingllm -- printenv DEPLOYMENT_VERSION
kubectl exec -n ai "$P2" -c anythingllm -- grep /app/server/storage /proc/mounts
kubectl exec -n ai "$P2" -c anythingllm -- sh -c 'ls /app/server/storage >/dev/null && touch /app/server/storage/.rw-probe && rm /app/server/storage/.rw-probe && echo RW_OK'
```
PASS requires all four:
- The imageID ends in `sha256:7e2815041a52827b60144367091d8d1277548e8ecfb5accd88b1b81f70f26f86`.
  It can fail: today's pod ends in `3e2b7bc8...`, and a re-pushed tag would end in something else.
- `DEPLOYMENT_VERSION` is `1.21.0`. It comes from `ENV DEPLOYMENT_VERSION=1.21.0` in the upstream
  `docker/Dockerfile` at v1.21.0. Today it prints `1.20.0`.
- The mount line contains `rw` and does NOT contain `shutdown` or `ro,`. The 2026-11-27 fault
  printed `rw,relatime,shutdown`.
- `RW_OK` is printed.

**4.2 The boot migration ran exactly the four.**
```bash
kubectl logs -n ai "$P2" -c anythingllm | grep -c 'Applied 4 migration(s)'
kubectl logs -n ai "$P2" -c anythingllm | grep -i 'Applied .* migration' | head -2
```
PASS: count `1`, and the line lists the four names from §1. It can fail: the 1.20.0 pod counts
`0` (§2.7, it logs "No pending migrations to apply."). "Applied 2 ..." or "Applied 5 ..." means
the DB or the image is not what was reviewed.

**4.3 CONTENTS census, POST vs the live PRE of §2.5.**
```bash
kubectl exec -n ai -i "$P2" -c anythingllm -- sh -c 'cd /app/server && node -' < "$W/allm-census.js" \
  | grep -v '^prisma:' > "$W/allm-post.txt"
grep -v '^prisma_migration_names=' "$W/allm-post.txt"
python3 "$W/allm-compare.py" "$W/allm-pre.txt" "$W/allm-post.txt"
```
CONTENTS ASSERTION: SQLite row counts (workspaces, workspace_documents, users, users_admin,
system_settings, api_keys, embed_configs) are identical to PRE, and workspace_chats is >= PRE. The
LanceDB `paperless` row count is identical and a vector search returns 3 hits. The vector DB, LLM
and multi-user settings read through the app's API are unchanged. `prisma_migrations` == PRE + 4
exactly, and the set of new migration names == the four from §1. Measured by
`$W/allm-census.js` (run in the pod, read-only), compared to `$W/allm-pre.txt` (§2.5, live on
1.20.0 at window start).

PASS: `CENSUS_OK (15 keys; +4 migrations as expected)`, exit 0. Negative controls, run 2026-12-14
on the live PRE file plus synthetic POSTs:

| POST | result |
|---|---|
| PRE + the 4 migrations | OK, rc 0 |
| the same with workspace_chats 8 -> 9 | OK, rc 0 |
| POST == PRE (+0, migrations did not run) | FAIL `prisma_migrations 40->40 (want exactly pre+4)`, rc 1 |
| +2 only | FAIL, rc 1 |
| +4 plus an unknown 5th | FAIL, rc 1 |
| `lance_paperless` 1241 -> 1200 | FAIL, rc 1 |
| `users_admin` 1 -> 0 (roles remap) | FAIL, rc 1 |
| empty POST | FAIL `POST census empty`, rc 1 |
| `CENSUS_ERROR=unable to open database file` | FAIL, rc 1 |

`--rollback` mode: PRE vs PRE gives OK; PRE vs a +4 POST gives FAIL. Before this revision, the
script flagged every migration delta as `changed`, so it would have false-failed on the four
expected migrations.

What each failure points to:
- `CENSUS_ERROR` naming Prisma or the adapter (pod Ready): the client cannot open the DB. Go to §5.
- A migration delta other than +4: a partial or unexpected migration. Go to §5.
- Any SQLite count changed, or `users_admin` changed: go to §5.
- A lance count changed, or `search_hits` is not 3: go to §5. The table is derived and could be
  re-embedded from Paperless, but restore first.

**4.4 No I/O errors, no restarts, the instrument answers.**
```bash
kubectl logs -n ai "$P2" -c anythingllm | grep -c -i -E 'EIO|unable to open database'
kubectl get pod -n ai "$P2" -o jsonpath='{.status.containerStatuses[0].restartCount}{"\n"}'
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=kube_deployment_status_replicas_available%7Bnamespace%3D%22ai%22%2Cdeployment%3D%22anythingllm%22%7D' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print('AVAIL', r[0]['value'][1] if r else 'ABSENT')"
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=ALERTS%7Balertname%3D~%22AnythingLLM.%2A%22%2Calertstate%3D%22firing%22%7D' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print('FIRING', sorted(x['metric']['alertname'] for x in r))"
```
PASS: `0` I/O-error lines, restartCount `0`, `AVAIL 1`, `FIRING []`. The GATING signals are the
EIO count, restartCount `0` and `AVAIL 1`; `FIRING []` is supplementary.
- The EIO grep can fail: the 2026-11-27 faulted pod gave a non-zero count with this same command (§1).
- `AVAIL ABSENT` is a FAIL: Prometheus did not answer, so `FIRING []` proves nothing. Measured
  2026-12-14: `AVAIL 1` for `anythingllm`, `AVAIL ABSENT` for a non-existent deployment name.
- `FIRING []` is an absence gate whose bad case has never been seen: measured 2026-12-14,
  `max_over_time(ALERTS{alertname=~"AnythingLLM.*"}[30d])` returns 0 series (never fired). The
  rules are loaded (health ok) and their input series
  `kube_pod_container_status_restarts_total{namespace="ai",pod=~"anythingllm-.*"}` exists, so
  the rules CAN fire, but that is why restartCount and AVAIL gate, not this line. Query-shape
  control, run it in the same minute; it must print `FIRING ['Watchdog']` (measured 2026-12-14),
  which proves the ALERTS query and the parsing return firing alerts at all:
```bash
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=ALERTS%7Balertname%3D~%22Watchdog%22%2Calertstate%3D%22firing%22%7D' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print('FIRING', sorted(x['metric']['alertname'] for x in r))"
```
  The control printing `FIRING []` => the ALERTS read is broken; do not count `FIRING []` above as
  evidence (the gating signals still decide).

CONTROL: metric kube_deployment_status_replicas_available — `{namespace="ai",deployment="anythingllm"}` must read 1 (ABSENT = FAIL).
CONTROL: alertname AnythingLLMPodCrashLooping — not firing after the roll.
CONTROL: alertname AnythingLLMPodRestarted — not firing after the roll.
CONTROL: alertname AnythingLLMPodNotReady — not firing after the roll.

**4.5 Deferred (record it in the execution record; the next sweep or the operator runs it).** The
background jobs run on wall-clock intervals: cleanup-orphan-documents every 12 h, generated-files
every 8 h, generated-images every 9 h, and the NEW `optimize-lancedb` every 12 h. Within 12 h of the
merge, re-run the §4.3 census and the first two §4.4 greps. Add these:
```bash
kubectl logs -n ai "$P2" -c anythingllm | grep -c -i 'Worker for job "cleanup-'                  # (A) >= 1 so the EIO 0 is not vacuous
kubectl logs -n ai "$P2" -c anythingllm | grep -c 'Worker for job "optimize-lancedb"'            # (B) >= 1: the job ran
kubectl logs -n ai "$P2" -c anythingllm | grep 'optimize-lancedb' \
  | grep -c -E 'Optimized [1-9][0-9]* LanceDB tables \(0 skipped\)'                             # (C) >= 1: it compacted every table
kubectl logs -n ai "$P2" -c anythingllm | grep 'optimize-lancedb' | grep -c 'errored with'       # (D) == 0
```
**Do NOT read optimize-lancedb's exit code: it cannot fail.** In upstream v1.21.0
`server/jobs/optimize-lancedb.js` wraps `VectorDb.optimizeTables()` in try/catch; on any error it
calls `log(\`errored with ${e.message}\`)` and then, in `finally`, `conclude()`, which
(`server/jobs/helpers/index.js`) posts `done` or calls `process.exit(0)`. A failed compaction
therefore prints the same `Worker for job "optimize-lancedb" exited with code 0` as a good one.
Worse, a per-table failure never reaches that catch: `optimizeTables()` in
`server/utils/vectorDbProviders/lance/index.js` counts it as `skipped` and the job logs
`Optimized 0 LanceDB tables (1 skipped) ...`, so (D) alone also misses it. (C) is the positive
success line (logged only when optimized+skipped > 0; we have one table, `paperless`).

Why the greps can match: a job's `log()` line reaches the container log tagged with the job name,
`[bg-worker][<job-name>] info: [<ppid>:<pid>]: <message>` (ANSI-coloured). Proven from Elastic
(logs-generic-default) for this pod family: `[bg-worker][cleanup-orphan-documents] info:
[87:1238]: No direct uploads path found - exiting.` Every 1.20.0 job returns silently when it has
nothing to do, so the live pod log has no such line today.

They can fail (run 2026-12-14 on synthetic lines in that exact format, and on the live 1.20.0 log):

| input | (B) ran | (C) optimized | (D) errored |
|---|---|---|---|
| success: `Optimized 1 LanceDB tables (0 skipped) and freed ...` + `exited with code 0` | 1 | 1 | 0 |
| catch path: `errored with ...` + `exited with code 0` | 1 | **0** | **1** |
| per-table skip: `Optimized 0 LanceDB tables (1 skipped) ...` + `exited with code 0` | 1 | **0** | 0 |
| live 1.20.0 pod log (365 lines, no optimize job exists) | **0** | 0 | 0 |

PASS: the census is still `CENSUS_OK` (this is the data gate: lance count identical and 3 search
hits, after compaction because (B) >= 1), (A) >= 1 (104 on the old pod), (B) >= 1, (C) >= 1,
(D) == 0, and the EIO count is 0.
- Census FAIL or EIO > 0 => §5, which still works (the tarball is kept for 7 days). The data cost
  is any chat written since the merge.
- (B) == 0 after 12 h => the job never ran; re-check later, the census is not yet post-compaction.
- (C) == 0 or (D) > 0 with `CENSUS_OK` => compaction failed but the table is intact. NOT a §5
  trigger (a restore would lose data to fix nothing). Record the matching lines in the execution
  record and open a finding against anythingllm.

**4.6 Close-out.** Set `status: executed` in this plan and record MERGE_SHA, the TARBALL line,
the §2.6b RESTORE_PROOF line, LH_BACKUP and the §4.3 output. F-2d0f09e2 (version) and F-1f5eb098 (security) are sweep-owned and
re-evaluate against the live image on the next sweep. Confirm they resolve, and do not close them
by hand.

## 5. Rollback

**Triggers:** a §3.3 crash-loop or migration failure, or a FAIL in §4.1, §4.2, §4.3 or §4.4, or a
§4.5 census FAIL / EIO > 0. NOT a trigger: the §3.3 `STOP: spec not 1.21.0` (no migration ran;
see there) and a §4.5 (C)/(D) compaction failure with `CENSUS_OK`.
`git revert` alone is NOT a rollback. The 1.21 migrations stay in `anythingllm.db`, and 1.20.0
(Prisma 5, `npx prisma migrate deploy`) would then run on a schema it has never seen. The DB and
lancedb are restored from the §2.6 tarball.

```bash
cd /Users/mu/code/cberg-home-nextgen
HR=kubernetes/apps/ai/anythingllm/app/helmrelease.yaml
# 5.1 Revert the image tag (edit dry-tested 2026-12-14 on a scratch copy of the PR file; the result
#     was byte-identical to HEAD's 1.20.0 file). Remediation stays disabled (3.1) until 5.6.
sed -i '' 's/^      tag: "1\.21\.0"$/      tag: "1.20.0"/' "$HR"
git diff "$HR"            # expected: -      tag: "1.21.0" / +      tag: "1.20.0" (one line)
git commit --only "$HR" -m "revert(anythingllm): 1.21.0 -> 1.20.0, data restored from pre-bump tarball (plan anythingllm-1.20 rollback)"
git log -1 --format=%s && git push
REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
#     Wait until the spec reads 1.20.0 (same poll as 3.3). The 1.20.0 pod may start or crash-loop
#     on the migrated DB. Either way, continue.

# 5.2 Scale to 0, so nothing holds the SQLite file (delegated to cberg-agent).
#     FIRST: if `kubectl get hr -n ai anythingllm -o jsonpath='{.spec.driftDetection.mode}'` prints
#     "enabled" (helm-drift-detection may have landed by then), a kubectl scale is reverted. Use
#     `replicaCount: 0` in git instead. Live 2026-12-14: no driftDetection anywhere in the repo.
kubectl scale deploy/anythingllm -n ai --replicas=0
kubectl wait --for=delete pod -n ai -l app.kubernetes.io/name=anythingllm --timeout=180s
kubectl get volume -n storage pvc-b32f29a6-e7d3-49d7-879a-5c3808c6dadf -o jsonpath='{.status.state}{"\n"}'   # detached

# 5.3 Restore anythingllm.db + lancedb into the PVC from the tarball, using a throwaway pod (uid 1000,
#     the busybox image the chart's init container already uses). Move the migrated copies aside.
#     Do not delete them. The spec was rendered with --dry-run=client on 2026-12-14.
kubectl run allm-restore -n ai --restart=Never \
  --image=busybox:1.38.0@sha256:a46257e06c82ad85242d0d38077d0a52d9896389ca60a1a59d3463db586e5fa4 \
  --overrides='{"apiVersion":"v1","spec":{"securityContext":{"runAsUser":1000,"runAsGroup":1000,"fsGroup":1000},"containers":[{"name":"allm-restore","image":"busybox:1.38.0@sha256:a46257e06c82ad85242d0d38077d0a52d9896389ca60a1a59d3463db586e5fa4","command":["sleep","3600"],"volumeMounts":[{"name":"storage","mountPath":"/storage"}]}],"volumes":[{"name":"storage","persistentVolumeClaim":{"claimName":"anythingllm-storage-claim"}}]}}'
kubectl wait --for=condition=Ready pod/allm-restore -n ai --timeout=180s
TS=$(date -u +%Y%m%dT%H%M%SZ)
#     anythingllm.db* (glob): also moves any -journal / -wal / -shm left by the migrated 1.21 DB.
#     Upstream 1.21.0 server/utils/prisma builds the better-sqlite3 adapter and sets no
#     journal_mode, so SQLite's default rollback journal applies; a hot journal left by a 1.21
#     process killed mid-write, sitting next to the restored 1.20 file, would be replayed into it
#     (SQLite documents a mispaired hot journal as a corruption cause).
kubectl exec -n ai allm-restore -- sh -c "mkdir /storage/.rollback-$TS && mv /storage/anythingllm.db* /storage/lancedb /storage/.rollback-$TS/"
kubectl exec -n ai allm-restore -- ls -a /storage | grep -c '^anythingllm\.db'
#     PASS: 0 (no anythingllm.db* entry left before extracting). It can fail: the same count on the
#     live 1.20.0 storage dir prints 1 (measured 2026-12-14). Non-zero => STOP, do not extract.
gunzip -c "$W/allm-pre-bump.tgz" | kubectl exec -i -n ai allm-restore -- tar xf - -C /storage
kubectl exec -n ai allm-restore -- sha256sum /storage/anythingllm.db
#     PASS: equals db_sha256 in $W/allm-pre-bump.sha. Mismatch => STOP (operator). Restore point 2
#     is LH_BACKUP (§2.3) via docs/sops/backup.md "Restore from Backup". This PVC is chart-created on
#     a dynamic UUID PV, so that path is the operator-attended rebind described there.
kubectl delete pod -n ai allm-restore

# 5.4 Scale back up.
kubectl scale deploy/anythingllm -n ai --replicas=1
kubectl rollout status deploy/anythingllm -n ai --timeout=600s

# 5.5 Confirm the cluster is back: 1.20.0 digest + census identical to PRE with ZERO new migrations.
P3=$(kubectl get pod -n ai -l app.kubernetes.io/name=anythingllm -o jsonpath='{.items[0].metadata.name}')
kubectl get pod -n ai "$P3" -o jsonpath='{.status.containerStatuses[0].imageID}{"\n"}'   # ends 3e2b7bc8eb0f...
kubectl exec -n ai -i "$P3" -c anythingllm -- sh -c 'cd /app/server && node -' < "$W/allm-census.js" \
  | grep -v '^prisma:' > "$W/allm-rollback.txt"
python3 "$W/allm-compare.py" --rollback "$W/allm-pre.txt" "$W/allm-rollback.txt"   # PASS: CENSUS_OK (... +0 ...)
#     Then run §4.4 on $P3: 0 EIO, restartCount 0, AVAIL 1.

# 5.6 Restore remediation (the 3.4 inverse edit + commit), clear the marker, and set the plan
#     to `status: blocked`, recording the failure output.
```
**Data cost of a rollback:** chats and settings written between §2.6 and §5.3. Only data written
during the window is lost. The migrated copies stay in `/storage/.rollback-<TS>/` for forensics.
Delete them in a later, operator-approved step. Keep `$W` (tarball + census files) for 7 days after
a successful run, then delete it. It holds app data and never goes into git.

## 6. Interference notes

- **Outage:** Recreate. AnythingLLM's UI/API is down from the old pod's termination until the new
  pod is Ready. That covers the image pull (a large image, not pre-pulled on any node) plus the boot
  migration: expect several minutes. Nothing in-cluster calls AnythingLLM. The route is on
  `envoy-internal` only.
- **Longhorn:** one volume detaches and re-attaches. The §5 restore pod mounts the same RWO claim
  while the Deployment is at 0. Do not share a window with `longhorn-1.13.0` (conflicts_with), and
  do not run while §2.4 shows a rebuild.
- **Ordering:** run after the 23:00 UTC Longhorn backup job has finished, so its snapshot does not
  race the detach and §2.3 reads FRESH. Any slot after about 23:30 UTC meets the 26 h gate.
- **Slots:** `sat-attended:2026-12-19` is full and holds helm-drift-detection (conflict).
  `sun-attended:2026-12-20` holds flux-oci-chart-sources (conflict). `sun-attended:2026-12-27` is
  exclusive to longhorn-priority-class-critical. The execution class is HUMAN-GATED with
  weekend_attended (shared surface longhorn), so the next free attended weekend slot needs an
  operator GO. The scheduler assigns it, and this plan sets no window.
- **Same-window apps:** the plan restarts no Home Assistant, so no ha-voice-link gate applies.
- **Repo corrections (not acted on; for the sweep/operator):**
  1. **auto-update hold reasons truncate silently.** `runbooks/auto-update.py` (~line 1553) joins
     only `s_sigs[:2]` with no "+N more", so the #728 hold named 2 of the 4 new migrations. The
     brief for this re-plan carried the wrong count forward. Append `(+N more)` when the list is
     cut.
  2. **F-1201ce34** (storage EIO since 2026-11-21) is agent-authored and still `new`. The fault
     cleared when the pod was re-created on 2026-11-30T23:57Z (the §1 evidence). Close it with
     `policy-cli.py finding close F-1201ce34`. It is no longer in this plan's `finding_refs`.
  3. **F-4e9b4d10** and **F-3f5d6d06** (anythingllm-1.19 / icloud-drive-fleet-2.3.0 supersede
     bookkeeping) are still `new`, but anythingllm-1.19 is `status: superseded`. Close both.
  4. **Who re-created the pod on 2026-11-30T23:57Z** is not in git (no commit) and not in this
     plan's evidence. The Longhorn `auto-delete-pod-when-volume-detached-unexpectedly` setting
     only became true on 2026-12-12, so it is not that. Worth one line in the storage owner's
     record.
  5. The monitoring blind spot from the previous revision still stands: a `shutdown` ext4 under a
     Ready pod is invisible to `/api/ping` and the AnythingLLM alert rules. `NodeKernelFilesystemIOError`
     now exists (node-hardware-alerts). Whether it would have fired on 2026-11-21 is unverified.
  6. `kubernetes/apps/ai/anythingllm/app/pvc.yaml` (PVC `anythingllm-storage`) is not listed in
     the app kustomization and does not exist live (NotFound, re-checked 2026-12-14). The real
     claim is the chart-created `anythingllm-storage-claim`. Delete the dead file.
  7. `runbooks/maintenance/plans/kube-prometheus-stack-94.5.0.md` still lists `mcpo-0.0.22` in
     `conflicts_with` (line ~72). That plan was executed 2026-12-13 and its file is gone; the
     dead ref makes `maintenance-plan.py --validate` fail. Delete it with a dated comment.
  8. Item 2/3 status re-checked 2026-12-14 in sweep_findings: F-1201ce34 (last seen 2026-11-24),
     F-4e9b4d10 and F-3f5d6d06 are all still `new`. The volume is `attached/healthy`, restarts 0,
     and `/proc/mounts` in the running pod reads `ext4 rw,relatime` with no `shutdown`
     (re-run 2026-12-14). Close all three with `policy-cli.py finding close <id>` and a reason.
