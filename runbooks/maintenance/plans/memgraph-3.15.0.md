---
plan_id: memgraph-3.15.0
component: memgraph
pr: 714                               # renovate/memgraph-memgraph-mage-3.x, one-line diff, CI green 2026-12-14
                                      # (Flate Render Gate, Flux Local Diff helmrelease + kustomization), MERGEABLE
kind: image
current: "3.14.0"                     # memgraph/memgraph-mage, live imageID sha256:2ad342a011fb463c43af821f72ca627eee2b63a39dc663f5928355a9fd01d20a
                                      # (== Docker Hub 3.14.0 index digest, verified 2026-12-14)
target: "3.15.0"                      # memgraph/memgraph-mage index digest sha256:24ceb9ad0e64a2b0842da2f43d3a46f114b3dbfe10bd43e869ae57e7d4fd3929
                                      # (amd64+arm64, pushed 2026-12-09)
update_type: minor
risk: low                             # sole client is the bundled Lab; no auth/profiles/TTL/triggers/streams in use; durability
                                      # format + auth store version byte-identical to 3.14.0 (see §1); revert is clean
est_duration_min: 30                  # ~5 min change + Recreate rollout, 15 min settle gate, ~10 min verification
needs_reboot: false
touches:
  namespaces: [databases]
  resources: [helmrelease/memgraph, deployment/memgraph, pvc/memgraph-data, service/memgraph]
  shared: [monitoring]                # READ-only: §4.5 reads Prometheus (kube-state-metrics + rule state). No gateway, CNI,
                                      # DNS or shared DB touched. deployment/memgraph-lab spec is unchanged by this diff
                                      # (Lab stays memgraph/lab:3.14.3, the newest Lab release) so it does not roll.
depends_on: []
conflicts_with: [longhorn-1.13.0, longhorn-priority-class-critical, flux-oci-chart-sources, kube-prometheus-stack-94.7.1, helm-drift-detection, talos-linux-1.14.6]
                                      # longhorn-1.13.0 / longhorn-priority-class-critical: Recreate detaches/re-attaches
                                      #   memgraph-data; never during a storage-engine upgrade or the all-volume detach
                                      #   (both are exclusive: true anyway).
                                      # flux-oci-chart-sources: moves the bjw-s app-template source this HR renders from.
                                      # kube-prometheus-stack-94.7.1: §4.5 reads Prometheus; a same-night stack bump restarts
                                      #   the instrument. Serialized here (not by a version premise: only co-landing matters).
                                      # helm-drift-detection: changes HelmRelease drift settings fleet-wide; its fixed slot
                                      #   sat-attended:2026-12-19 is full and §4.2 must read a clean revision (§6).
                                      # talos-linux-1.14.6: node reboots roll this RWO pod (exclusive: true there anyway).
exclusive: false
security_ref: F-83471196              # co-benefit citation only (not the driver): a scanner finding on the CURRENT image whose
                                      # remedy is "newer upstream tag". Detail stays in sweep_findings. Whether 3.15.0 clears
                                      # it is for the next security sweep to confirm, not asserted here.
capability_change: true               # 3.15.0 changes Cypher/admin semantics (*KSHORTEST lambda, unquoted false names,
                                      # SET DATABASE SETTING no longer persisted, apoc.export.json alias outputs, SHOW
                                      # PRIVILEGES format) and adds statements/clauses. New API + changed behaviour by
                                      # definition, though no consumer here exercises any of it (§1).
rollback_class: git-revert            # src/storage/v2/durability/version.hpp is byte-identical v3.14.0 vs v3.15.0
                                      # (sha1 27dc456c...; kVersion{kWalHeader=37}, kOldestSupportedVersion{14}); auth KV
                                      # store kCurrentStoreVersion = kStoreV5 in both. A 3.15.0 snapshot is readable by
                                      # 3.14.0. Longhorn backup is the fallback (§5.3).
finding_refs: [F-9c9749cc]            # `policy-cli.py finding list --grep memgraph` 2026-12-14: F-9c9749cc = "memgraph: image
                                      # memgraph/memgraph-mage 3.14.0 -> 3.15.0 (minor)". F-6164d45d (app-template 5.4.0) is
                                      # a different, chart-level change and is NOT answered here.
premises:
  - id: mage-pin-is-3.14.0
    why: "Step 2 fallback sed anchors on this exact line; 0 means the bump already landed or the file moved."
    run: >-
      grep -c '^[[:space:]]*tag: "3\.14\.0"$' kubernetes/apps/databases/memgraph/app/helmrelease.yaml
    expect_exact: "1"
  - id: live-image-is-3.14.0
    why: "current: and every §4 baseline (2677 nodes / 11967 rels / 12 index rows / 3 MAGE procs / settings hash) were measured on this image. memgraph/memgraph-mage:3.15.0 here means the work is ALREADY APPLIED -> retire, do not run."
    run: kubectl get deploy memgraph -n databases -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}'
    expect_exact: "memgraph/memgraph-mage:3.14.0"
  - id: hr-ready
    why: "A HelmRelease already failing would mask whether the bump itself reconciled (and its upgrade remediation is the first-line rollback)."
    run: kubectl get helmrelease memgraph -n databases -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: strategy-recreate
    why: "Single replica on an RWO Longhorn PVC; RollingUpdate would risk Multi-Attach (docs/sops/longhorn-rwo-multi-attach.md). Live 2026-12-14: Recreate."
    run: kubectl get deploy memgraph -n databases -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: data-volume-healthy
    why: "The Recreate detaches and re-attaches memgraph-data; it must be healthy before we bounce it."
    run: kubectl get volumes.longhorn.io pvc-2455ee11-6ed4-4d6d-bc5e-f98ec7701b5b -n storage -o jsonpath='{.status.state}/{.status.robustness}'
    expect_exact: attached/healthy
  - id: prometheus-ready
    why: "§4.5 reads Prometheus, so the instrument must be up. Pod name verified live 2026-12-14 (prometheus-kube-prometheus-stack-0; the name prometheus-kube-prometheus-stack-prometheus-0 does NOT exist and prints NotFound). Same-night kps co-landing is serialized by conflicts_with, not by a chart-version pin that would fail permanently after any kps bump."
    run: kubectl get pod prometheus-kube-prometheus-stack-0 -n monitoring -o jsonpath='{.status.containerStatuses[?(@.name=="prometheus")].ready}'
    expect_exact: "true"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn-rwo-multi-attach.md
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: null   # 2026-12-14 final scheduler: vetted but NOT slotted: no interference-free attended slot before 2027-01-31 (every weekend slot to 01-30 holds one monitoring-sharing plan or is fixed/exclusive); HUMAN-GATED so the scheduler will not auto-place it; operator may take an on-demand now: slot or the next free weekend (sun 2027-01-31 / sat 2027-02-06)
generated: "2026-12-14"
---

# memgraph (database server) 3.14.0 -> 3.15.0

## 1. Summary & why held

Bumps the `memgraph` controller's `app` container in `kubernetes/apps/databases/memgraph/app/helmrelease.yaml`
from `memgraph/memgraph-mage:3.14.0` to `3.15.0` (Renovate PR #714, one-line diff at line 51, CI green).
The `lab` controller in the same HelmRelease stays on `memgraph/lab:3.14.3`: `lab.memgraph.com/public/versions`
and Docker Hub both list 3.14.3 (2026-11-19) as the newest Lab, so there is no Lab 3.15 to pair with yet.
`busybox` (init containers) is unchanged. The `image_repos` list in coverage names all three because they share
the component; only `memgraph-mage` moves.

**Why held.** coverage.py G3 could not verify the release notes. That was a true fact on 2026-12-10, and it is still
true today: the `v3.15.0` git tag exists (commit `a4b8f74e`, 2026-12-09), but **no GitHub Release object has been
published for it**. `gh release view v3.15.0 -R memgraph/memgraph` returns "release not found", and the latest
GitHub Release is still v3.14.0. The notes live only in the docs site source: `memgraph/documentation`, file
`pages/release-notes.mdx` on `main`, section "Memgraph v3.15.0 - December 9th, 2026". This plan assesses that
section. Its "Breaking changes" block has **17 items** (re-read on `main` 2026-12-14: 17 top-level bullets between
the "Breaking changes" header and the next header). Each one is checked against the live instance below
(read-only, 2026-12-14).

| # | Breaking item (upstream PR) | Applies here? |
|---|---|---|
| 1 | `apoc.export.json.all/graph` aliases now call the new `export` module (different columns, `apoc.import.json` cannot read the files) (#4531) | No. Lab is the only client and it is operator-interactive. No stored procedure calls, triggers or streams. |
| 2 | A single lambda after `*KSHORTEST` is now the weight lambda; filter-only form errors (#4861) | No stored queries. |
| 3, 9 | `SHOW PRIVILEGES` reports `STRONG/WEAK DENY`; per-rule resolved rows (#4912, #5182) | No. `SHOW USERS` / `SHOW ROLES` return zero rows. |
| 4 | **`SET DATABASE SETTING` values no longer survive a restart.** The first start after the upgrade applies stored values once, and they are lost at the second restart (#5013) | Effectively no, and THIS evidence is the guard. Re-verified live 2026-12-14: `log.level=WARNING` and `storage.snapshot.interval=300` come from `--log-level=WARNING` / `--storage-snapshot-interval-sec=300` in the image's `/etc/memgraph/memgraph.conf`, and `query.timeout=600` is the built-in default (the HR args set none of the three). A value that is a flag or a default comes back from that source on every start, so losing the stored copy changes nothing. §4.6 cannot observe the #5013 loss (it runs after the first 3.15 start, when stored values are still applied once); it only catches 3.15 changing a default or dropping a setting. |
| 5 | HA/replication metrics relabelled by `mg_instance` (#5060) | No. No replication, and nothing scrapes Memgraph metrics. `memgraph-alerts` reads kube-state-metrics only. |
| 6 | Promotion to MAIN no longer resumes a stopped TTL (#5073) | No. `MATCH (n:TTL)` returns 0 and there is no replication or promotion. |
| 7 | `{*}` property privilege no longer clears named grants (#5160) | No auth in use. |
| 8 | `memgraph_internal` name reserved (#5170). Upgrade guide: rename such users/roles first | No. Zero users and zero roles. `--system-user-internal-hash-file` is not set. |
| 10 | Unquoted `false` used as a name keeps its spelling. Previously it was stored as `true` (#5187). Upgrade guide: check data, triggers, users and roles for such names | No. Over all distinct labels, relationship types and property keys, `grep -ciE '^(true\|false)$'` returned **0**. There are no triggers, users or roles. |
| 11 | Without a licence, non-default databases are read-only (#5208) | No. Only the default `memgraph` DB exists, and multi-tenancy is unlicensed. |
| 12 | `link_prediction` loads weights only; old saved models cannot be loaded (#5299) | No. No saved models; MAGE is used ad-hoc only. |
| 13 | Profile assignments become case-insensitive (#5305) | No. `SHOW USERS FOR PROFILE` is refused ("requires an enterprise ... license"), so profiles do not exist here. |
| 14 | Database-name rules (#5336) | No. Default DB only. |
| 15 | MAGE CUDA / cuGraph Linux packages need CUDA Toolkit 13.4 and RAPIDS 26.10 (#5445) | No. We run the plain `memgraph/memgraph-mage:3.15.0` Docker tag (PR #714 diff), not a `-cuda`/`-cugraph` variant and not a Linux package. |
| 16 | Text search rejects a `/…/` term as a regular expression (`Regex queries are not allowed.`) (#5526) | No. `SHOW INDEX INFO` (live 2026-12-14) lists 6 `label` and 6 `label+property` indexes and **no text index**, so `text_search.*` has nothing to search; Lab is the only, operator-interactive client. |
| 17 | A single-term phrase prefix on a named property (`data.title:"wolf"*`) now fails (#5526) | No. Same evidence as 16: no text index exists. |

The non-breaking items checked for start-up risk:

- `--query-execution-timeout-sec` is now range-checked, and the server refuses to start out of range. It is not
  set here and the default 600 is in range.
- Images now start in `/home/memgraph`. All our args and paths are absolute.
- Fatal-exit status changes to 134. This is cosmetic.
- `mgconsole` is updated to 1.7.3. §4 drives it; the §4.3 controls show that a changed output format makes the
  gates FAIL rather than pass.
- MAGE ships a new PyTorch / `openai` 3.x. Only MAGE's own modules are installed, and §4.3/§4.4 count them.
- Snapshots are now written as `.tmp` and renamed when complete. This is relevant to rollback only if 3.15 crashes
  mid-snapshot. 3.14 would then see a leftover `.tmp` and fall back to the previous complete snapshot (retention
  is 3). §5.2 covers it.

**Storage and snapshot format compatibility (the rollback hinge).** The tags were compared at source on
2026-12-14:

- `https://raw.githubusercontent.com/memgraph/memgraph/<tag>/src/storage/v2/durability/version.hpp` is
  **byte-identical** at `v3.14.0` and `v3.15.0`: sha1 `27dc456c168c1015a492ca3eb442a052cc4b83af`, `kWalHeader{37}`,
  `kVersion{kWalHeader}`, `kOldestSupportedVersion{14}`. So 3.15.0 recovers the current 3.14.0 snapshot
  (`..._timestamp_237`, 1.1 MB), and 3.14.0 recovers the on-exit snapshot that 3.15.0 writes during a rollback.
- `src/auth/auth.cpp` declares `kStoreV1`..`kStoreV5` and `kCurrentStoreVersion = kStoreV5` in both tags. The
  auth store is not migrated.
- The only on-disk semantic change is #4 above: the settings KV in `/var/lib/memgraph/settings`. It is a no-op
  here because every live value equals an image flag or a built-in default (table row 4); §4.6 is a secondary
  check for changed defaults, not a guard against #5013.

**Data.** The data is a 6-label sample dataset: 2677 nodes, 11967 relationships and 12 index rows. The only WAL is
`20260404225328373941_from_181_to_237`, and all three snapshots are `_timestamp_237`, so **nothing has been
committed since April 2026**. The nightly Longhorn backup therefore holds exactly the live contents.

**Verdict.** The hold was procedural (missing GitHub Release), not a real breaking signal for this deployment.
`risk: low`. The plan is human-gated only because `capability_change: true` is the honest value.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
# 2.1 premises (all 6 must PASS)
.venv/bin/python3 runbooks/plan-premises.py memgraph-3.15.0

# 2.2 PR still the one-line mage bump and green
gh pr view 714 --json state,files,statusCheckRollup -q '{s:.state, f:[.files[].path], c:[.statusCheckRollup[]|.conclusion]}'
#   expect: s=OPEN, f=["kubernetes/apps/databases/memgraph/app/helmrelease.yaml"], all c=SUCCESS
gh pr diff 714 | grep -E '^[-+][[:space:]]+tag:'
#   expect exactly two lines:  -              tag: "3.14.0"   /   +              tag: "3.15.0"

# 2.3 BACKUP GATE: fresh Longhorn backup of memgraph-data (RecurringJob storage/daily-backup-all-volumes, 23:00 UTC)
kubectl get backups.longhorn.io -n storage -l backup-volume=pvc-2455ee11-6ed4-4d6d-bc5e-f98ec7701b5b \
  --sort-by=.status.backupCreatedAt -o custom-columns='N:.metadata.name,S:.status.state,T:.status.backupCreatedAt' | tail -1
#   expect: state Completed, backupCreatedAt within the last 26 h. RECORD the name as $BK for §5.3.
#   (2026-12-14 baseline: backup-b0371a842d124a44, Completed, 2026-12-13T23:09:12Z.)
#   Stale or not Completed -> ABORT (do not take an ad-hoc backup by hand; that is a cluster mutation, so let the
#   23:00 job run and re-slot). The graph has not changed since April, so any Completed backup in the last 26 h is
#   a full copy of the live contents.

# 2.4 nothing has started using the features the §1 table relies on being unused
#   Sentinel form: mgconsole CSV prints NOTHING for an empty result and sends connection errors only to stderr, so a
#   bare "| wc -l == 0" passes on a dead read (measured 2026-12-14: port 7687 AND dead port 7999 both printed 0 lines).
#   The trailing RETURN proves the session actually ran the four SHOWs.
set -o pipefail; kubectl exec -n databases deploy/memgraph -c app -- sh -c 'echo "SHOW USERS; SHOW ROLES; SHOW TRIGGERS; SHOW STREAMS; RETURN 1 AS sentinel;" | mgconsole --host 127.0.0.1 --port 7687 --output-format=csv' | tr -d '"' | tr '\n' ' '; echo rc=$?
#   PASS: exactly `sentinel 1 rc=0`  (single spaces; od -c on 2026-12-14: "sentinel 1 rc=0\n").
#   Any extra field before `sentinel` -> a user, role, trigger or stream exists: STOP, redo §1 items 3/7/8/9/10/13.
#   Empty output and/or rc=1 -> the read failed: STOP (it proves nothing either way).
#   Controls measured 2026-12-14 on live 3.14.0:
#     port 7687                                   -> `sentinel 1 rc=0`
#     dead port 7999 (same command)               -> `rc=1`, nothing before it
#     extra row (SHOW USERS; RETURN "bob" AS user; RETURN 1 AS sentinel;) -> `user bob sentinel 1 rc=0` (= STOP)
kubectl exec -n databases deploy/memgraph -c app -- sh -c \
  'echo "MATCH (n:TTL) RETURN count(n) AS ttl;" | mgconsole --host 127.0.0.1 --port 7687 --output-format=csv' | tr -d '"' | tail -1
#   expect: 0  (item 6)

# 2.5 SETTINGS BASELINE (guards breaking item 4), kept for §4.6
kubectl exec -n databases deploy/memgraph -c app -- sh -c \
  'echo "SHOW DATABASE SETTINGS;" | mgconsole --host 127.0.0.1 --port 7687 --output-format=csv' | tr -d '"' | sort > /tmp/memgraph-3.15.0-settings-before.txt
wc -l < /tmp/memgraph-3.15.0-settings-before.txt; shasum < /tmp/memgraph-3.15.0-settings-before.txt
#   expect: 24 lines (header + 23 settings), sha1 6757b421ac51cd38f4c69f7453196d9765afbb66 (2026-12-14). A different
#   hash is not an abort by itself: someone changed a setting. Read the file; if a value is NOT a flag/default,
#   §4.6 will catch it being dropped on the 2nd restart.

# 2.6 contents baseline: run the §4.3 block now; it must print rc=0, 2677, 11967, 12, 3, 1.
```

## 3. Steps

1. **Silence + marker** (application-update.md Step 1). Create a 4 h Alertmanager silence on
   `namespace=databases, alertname=~"MemgraphPod.*|KubePod.*|KubeDeployment.*"`, then run
   `runbooks/update-marker.sh add memgraph databases 4 "mage 3.14.0->3.15.0"`.
   Leave `upgrade.remediation.retries: 3` in place. There is no forward-only migration, so Helm's automatic
   rollback to 3.14.0 is a format-safe first line of defence (§1).
2. **Land the bump. Preferred path: merge the Renovate PR.**
   ```bash
   cd /Users/mu/code/cberg-home-nextgen
   gh pr merge 714 --squash --delete-branch && git pull --ff-only
   git show --stat HEAD | grep -c 'kubernetes/apps/databases/memgraph/app/helmrelease.yaml'   # expect 1
   MERGED_SHA=$(git rev-parse HEAD); echo "$MERGED_SHA"   # record for §5.2
   ```
   **Fallback, if #714 is closed, unmergeable or retargeted: direct edit.** The sed was dry-tested on a scratch copy
   of the live file (BSD sed, macOS, 2026-12-14). It changes exactly one line:
   `51c51  <               tag: "3.14.0"  ---  >               tag: "3.15.0"`.
   ```bash
   sed -i '' 's/^\([[:space:]]*tag: \)"3\.14\.0"$/\1"3.15.0"/' kubernetes/apps/databases/memgraph/app/helmrelease.yaml
   git diff --stat kubernetes/apps/databases/memgraph/app/helmrelease.yaml   # 1 file, 1 insertion, 1 deletion
   git commit --only kubernetes/apps/databases/memgraph/app/helmrelease.yaml \
     -m "feat(container): update memgraph/memgraph-mage ( 3.14.0 -> 3.15.0 )"
   git log -1 --format=%s   # confirm the subject is THIS commit before pushing (shared worktree)
   git show --stat HEAD     # only the one helmrelease.yaml
   git push
   ```
3. Let the Flux webhook reconcile; do not run a manual `flux reconcile`. Watch with
   `kubectl get pods -n databases -l app.kubernetes.io/controller=memgraph` (repeat by hand; not a gate). Expect the
   old pod to terminate first (Recreate), which writes the on-exit snapshot. Then `init-sysctl` and `init-chown`
   run, and the new pod reaches `1/1`. It needs about 10-20 s to load the MAGE modules and recover the 1.1 MB
   snapshot.
4. When §4 passes, delete the silence, run `runbooks/update-marker.sh clear memgraph`, and close the Renovate PR if
   the fallback path was used.

## 4. Verification

All mgconsole calls go through the **Service DNS name**, so they also prove that `service/memgraph` re-bound to the
new pod. Each command was run against the live 3.14.0 pod on 2026-12-14 to capture its baseline and to show that
it can fail.

**4.1 The running version, not just a green rollout** (`rollout status` can green-light the old generation).
```bash
kubectl get pod -n databases -l app.kubernetes.io/controller=memgraph -o jsonpath='{.items[*].status.containerStatuses[?(@.name=="app")].imageID}'; echo
#   PASS: exactly one ID, ending sha256:24ceb9ad0e64a2b0842da2f43d3a46f114b3dbfe10bd43e869ae57e7d4fd3929
#   FAIL: sha256:2ad342a0... (still 3.14.0, the live value today), or two IDs (old pod stuck terminating).
set -o pipefail; kubectl exec -n databases deploy/memgraph -c app -- sh -c \
  'echo "SHOW VERSION;" | mgconsole --host memgraph.databases.svc.cluster.local --port 7687 --output-format=csv' | tr -d '"' | tail -1
#   PASS: 3.15.0     FAIL: 3.14.0 (printed today), or a non-zero exit (bolt not serving).
```

**4.2 The HelmRelease reconciled to the new revision, and Lab is untouched.**
```bash
kubectl get helmrelease -n databases memgraph -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.history[0].status}'; echo
#   PASS: "True deployed". FAIL: False, or "failed"/"uninstalled" (Helm remediation rolled back; see §5.1).
kubectl get pod -n databases -l app.kubernetes.io/controller=lab -o jsonpath='{.items[*].metadata.name} {.items[*].status.startTime}'; echo
#   PASS: memgraph-lab-589b8bf596-hphdq 2026-11-21T02:33:10Z (same pod as before; a new name = Lab rolled = diff not as reviewed)
```

**4.3 CONTENTS ASSERTION: the graph, its indexes and the MAGE modules survived recovery on 3.15.0.**
Compared against the 2026-12-14 baseline: `nodes 2677`, `rels 11967`, 12 index rows, `mage 3`,
`IN_MEMORY_TRANSACTIONAL`.
```bash
MG=$(mktemp) && set -o pipefail; kubectl exec -n databases deploy/memgraph -c app -- sh -c 'echo "MATCH (n) RETURN count(n) AS nodes; MATCH ()-[r]->() RETURN count(r) AS rels; SHOW INDEX INFO; CALL mg.procedures() YIELD name WITH name WHERE name IN [\"pagerank.get\",\"community_detection.get\",\"betweenness_centrality.get\"] RETURN count(name) AS mage; SHOW STORAGE INFO;" | mgconsole --host memgraph.databases.svc.cluster.local --port 7687 --output-format=csv' | tr -d '"' > "$MG"; echo rc=$?
grep -A1 -x 'nodes' "$MG" | tail -1      # PASS: 2677
grep -A1 -x 'rels'  "$MG" | tail -1      # PASS: 11967
grep -cE '^label(\+property)?,' "$MG"    # PASS: 12
grep -A1 -x 'mage'  "$MG" | tail -1      # PASS: 3
grep -ci 'global_storage_mode,IN_MEMORY_TRANSACTIONAL' "$MG"   # PASS: 1
rm -f "$MG"
```
Failure modes this catches:

- A snapshot that failed to recover. With `--data-recovery-on-startup=true` that comes up as an empty graph:
  `nodes 0` while the pod reads `1/1 Ready`.
- Lost indexes: fewer than 12 rows.
- A MAGE module broken by the PyTorch/openai bump: `mage` < 3.
- A changed default storage mode: 0.
- A changed mgconsole 1.7.3 CSV shape: the `-x` header greps print nothing, which is a FAIL.

Controls, measured 2026-12-14 against live 3.14.0:

- The block printed `rc=0`, `2677`, `11967`, `12`, `3`, `1`, so the greps parse real output.
- The same greps over an EMPTY file print nothing / `0` / `0`, so a failed read cannot pass.
- `rc` must be 0, because mgconsole exits 1 on any failed query (observed 2026-12-14 on `SHOW TTL`).

**4.4 No new module-load failures, no errors.**
```bash
# FLOOR first: proves the log read is non-empty, from the server pod, in the bracketed-level format the greps below parse.
kubectl logs -n databases deploy/memgraph -c app | grep -ciE '\[warning\]'
#   PASS: >= 5.  FAIL: 0 or < 5 (empty/rotated log, wrong pod/container, or a changed log format) -> the two greps
#   below are then meaningless; do not read them as a pass.
#   Baseline 2026-12-14 on 3.14.0 (log.level=WARNING): 93 warning lines in a 42 h old pod, 47 of them written in the
#   start-up minute alone ("Unknown query module file" / "Failed to load query module" / non-SSL Bolt), plus 2 per
#   mgconsole session (principal/credentials), so a fresh 3.15 pod clears the floor after start-up + §4.1/§4.3.
#   Control: the same grep on deploy/memgraph-lab prints 0, and on empty input prints 0 -> wrong pod / empty log FAIL.
kubectl logs -n databases deploy/memgraph -c app | grep -ciE 'failed to load query module'
#   PASS: <= 6 (baseline 2026-12-14 = 6, all "requires a valid enterprise license": *_online etc.). More -> MAGE regression.
kubectl logs -n databases deploy/memgraph -c app | grep -iE '\[(error|critical)\]' | head
#   PASS: no output (baseline 2026-12-14: 0 lines), valid ONLY with the floor above passing.
#   Control: a synthetic line `[2026-12-14 09:00:00.000] [memgraph_log] [error] synthetic` is printed by this grep
#   (rc=0); a `[warning]`-only line is not (rc=1).
```
The former `memgraph_internal` log grep is dropped: breaking item 8 is closed by the §2.4 sentinel read (zero users
and zero roles), and an absence grep without a positive control proves nothing.

**4.5 Stable after settle (15 min after the new pod went Ready), read from Prometheus.**
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s localhost:19090/api/v1/query --data-urlencode 'query=kube_pod_status_ready{namespace="databases",pod=~"memgraph-[a-z0-9]+-[a-z0-9]+",condition="true"}' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(len(r),[x['value'][1] for x in r])"
#   PASS: "1 ['1']"   (the regex excludes memgraph-lab-*; "0 []" is a FAIL, not a pass)
curl -s localhost:19090/api/v1/query --data-urlencode 'query=sum(increase(kube_pod_container_status_restarts_total{namespace="databases",container="app",pod=~"memgraph-[a-z0-9]+-[a-z0-9]+"}[15m]))' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"
#   PASS: 0 (or 0.0). EMPTY = FAIL (series missing -> instrument broken, not "no restarts")
curl -s localhost:19090/api/v1/rules | python3 -c "import sys,json;print(sorted(r['name']+':'+r['state'] for g in json.load(sys.stdin)['data']['groups'] for r in g['rules'] if r['name'].startswith('Memgraph')))"
#   PASS: MemgraphPodCrashLooping, MemgraphPodNotReady, MemgraphPodRestarted all listed and all 'inactive'.
#   Fewer than 3 names = rule not loaded = FAIL. (MemgraphPodRestarted may read 'pending'/'firing' from the planned
#   Recreate itself; it is under the §3.1 silence. Accept it ONLY if 4.5's restart increase above is 0.)
kill $PF 2>/dev/null
```
CONTROL: metric kube_pod_status_ready -- exactly one memgraph server pod with value 1.
CONTROL: metric kube_pod_container_status_restarts_total -- the 15 m increase for the server container is 0, and the series must be present.
CONTROL: alertname MemgraphPodNotReady (rule loaded and `inactive`).
CONTROL: alertname MemgraphPodCrashLooping (rule loaded and `inactive`).

**4.6 Settings unchanged by 3.15 (catches 3.15 changing a default or dropping a setting).**
This gate runs after the FIRST 3.15 start, when #5013 still applies the stored values once, so it CANNOT observe
the #5013 loss (that happens at the second restart). The real guard for breaking item 4 is the §1 row-4 evidence:
every live value equals an image flag (`--log-level=WARNING`, `--storage-snapshot-interval-sec=300` in
`/etc/memgraph/memgraph.conf`) or a built-in default (`query.timeout=600`), re-verified 2026-12-14.
```bash
kubectl exec -n databases deploy/memgraph -c app -- sh -c \
  'echo "SHOW DATABASE SETTINGS;" | mgconsole --host memgraph.databases.svc.cluster.local --port 7687 --output-format=csv' | tr -d '"' | sort > /tmp/memgraph-3.15.0-settings-after.txt
comm -23 /tmp/memgraph-3.15.0-settings-before.txt /tmp/memgraph-3.15.0-settings-after.txt
#   PASS: no output. Every baseline setting/value is still present. New 3.15 setting names may appear only in -after
#   (comm -13), which is fine.
#   FAIL: any printed line is a setting whose value changed or vanished in 3.15 -> set the matching flag in the HR
#   args (upstream "what to do" for #5013 says the same), or roll back.
wc -l < /tmp/memgraph-3.15.0-settings-after.txt   # must be >= 24; an empty/short file (failed query) is a FAIL, not a pass
```
Control: the empty `-after` case. `comm -23` against an empty `-after` file prints all 24 baseline lines, so a
failed read fails loudly.

## 5. Rollback

**5.1 Automatic.** If the new pod never becomes Ready, the HelmRelease upgrade remediation (`retries: 3`) rolls the
release back to the previous revision on 3.14.0. §1 shows that is format-safe. Git still says 3.15.0, though, so do
5.2 to stop it retrying.

**5.2 Git revert (the standard path).** This is valid because the durability format and the auth store version are
identical between the two tags (§1).
```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit "$MERGED_SHA"     # the #714 squash commit or the fallback commit from §3.2
git log -1 --format=%s                 # confirm: Revert "...memgraph/memgraph-mage ( 3.14.0 -> 3.15.0 )"
git show --stat HEAD                   # only kubernetes/apps/databases/memgraph/app/helmrelease.yaml
git push
```
When 3.15.0 stops, it writes an on-exit snapshot (`--storage-snapshot-on-exit=true`), and 3.14.0 recovers from it.
If 3.15.0 had crashed mid-snapshot, a `*.tmp` file is left behind. How 3.14.0 treats that file is NOT verified at
source (the release note says pre-3.15 such files "look like a corrupted snapshot"). If §4.3 then fails, go to 5.3.
Deleting the `.tmp` by hand is not part of this plan.

To confirm the cluster is back:

- Re-run §4.1 expecting `3.14.0` and imageID `sha256:2ad342a011fb463c43af821f72ca627eee2b63a39dc663f5928355a9fd01d20a`.
- Re-run §4.3 (same baseline numbers), §4.5 and §4.6 (still no `comm -23` output).

**5.3 Backup restore (only if 5.2 comes back with §4.3 failing, i.e. data lost or corrupted).**
The graph has not changed since April, so the §2.3 backup `$BK` holds exactly the pre-change contents.
1. Keep git at 3.14.0 (5.2). Scale the server to 0 via git: add `replicas: 0` under `controllers.memgraph` in the
   HelmRelease, then commit with `--only`, check `git log -1`, and push. Wait until
   `kubectl get volumes.longhorn.io -n storage pvc-2455ee11-6ed4-4d6d-bc5e-f98ec7701b5b -o jsonpath='{.status.state}'`
   prints `detached`.
2. Restore `$BK` to a **NEW** Longhorn volume named `restored-memgraph-data` (`docs/sops/backup.md` "Restore a
   Volume via Longhorn UI", 2 replicas, size 10Gi). Longhorn restores only under a FREE name, so restoring "in place"
   would first mean deleting the original volume, PV and PVC (the SOP's "Same-name alternative"): never use that path
   here. Confirm `kubectl get volumes.longhorn.io restored-memgraph-data -n storage` exists and finished restoring
   (it does not exist today, verified 2026-12-14, so the name is free).
3. Bind it per `docs/sops/backup.md` "Bind Restored Volume to Application", **Case B**, in git:
   - new file `kubernetes/apps/databases/memgraph/app/pv.yaml`: PV `restored-memgraph-data`,
     `storageClassName: longhorn-static`, `persistentVolumeReclaimPolicy: Retain`, `capacity.storage: 10Gi`,
     `accessModes: [ReadWriteOnce]`, `csi.driver: driver.longhorn.io`, `csi.fsType: ext4`,
     `csi.volumeHandle: restored-memgraph-data` (name == volumeHandle == Longhorn volume);
   - `kubernetes/apps/databases/memgraph/app/kustomization.yaml`: add `- pv.yaml` under `resources:`;
   - `kubernetes/apps/databases/memgraph/app/pvc.yaml`: keep `name: memgraph-data`, set
     `storageClassName: longhorn-static` and `volumeName: restored-memgraph-data` (today it is `storageClassName:
     longhorn` with no `volumeName`; a PVC binds only to a PV of the same class).
   - `git commit --only kubernetes/apps/databases/memgraph/app/pv.yaml kubernetes/apps/databases/memgraph/app/pvc.yaml kubernetes/apps/databases/memgraph/app/kustomization.yaml -m "..."`,
     then `git log -1 --format=%s` (shared worktree), `git show --stat HEAD`, push. Expect `kubectl get pv
     restored-memgraph-data` -> `Available`; the PVC update is rejected (immutable `volumeName`/class): expected.
4. **Before deleting the old PVC: storage-safety pre-flight AND Retain.** The old PV
   `pvc-2455ee11-6ed4-4d6d-bc5e-f98ec7701b5b` is dynamic and its reclaim policy is **`Delete`** (live 2026-12-14,
   class `longhorn` reclaim `Delete`): deleting the PVC as-is would delete the PV and the Longhorn volume, i.e. the
   fallback. Run the pre-flight (`kubectl get pvc memgraph-data -n databases -o jsonpath='{.spec.volumeName}'`,
   then the PV's `spec.csi.volumeAttributes`, `spec.persistentVolumeReclaimPolicy` and StorageClass; Longhorn block
   volume, no `subdir`), then have cberg-agent patch that PV to `Retain` (dynamic PV, no git path; this is the
   storage-safety rule's own "patch the PV to Retain first") and confirm
   `kubectl get pv pvc-2455ee11-6ed4-4d6d-bc5e-f98ec7701b5b -o jsonpath='{.spec.persistentVolumeReclaimPolicy}'`
   prints `Retain`. Only then delete PVC `databases/memgraph-data`; Flux (`prune: true`, PVC in git) recreates it
   bound to `restored-memgraph-data`.
5. Remove the `replicas: 0` override, commit (`--only`) and push. Re-run §4.3 against the baseline.
6. Keep the old PV `pvc-2455ee11-…` and its Longhorn volume (now Released, Retain) as the fallback. Remove them only
   in a later, separate commit/action after the restored data has been verified for a week.

## 6. Interference notes

- **Scope:** one Deployment in `databases` and one RWO Longhorn volume (`memgraph-data`, on k8s-nuc14-01 today).
  Downtime is about 30-60 s of Bolt and Lab connectivity. There is no household-facing consumer. The memgraph-3.14.0 scan (2026-10-24) of
  every pod spec, ConfigMap and Secret for `memgraph`/`7687`/`bolt://` found only Lab's `QUICK_CONNECT_MG_HOST` and
  the PrometheusRule. It was not re-run for this plan; the reviewer may repeat it.
- **Same Helm release as Lab.** This diff touches only the `memgraph` controller. Do not batch any Lab change into
  the same commit, because §4.2 asserts the Lab pod did not roll.
- **Do not co-land app-template 5.4.0 (PR #712, held, deny `*app-template*` max patch).** It re-renders this same
  HelmRelease, so both controllers would roll and §4.2 would be voided. It has no plan file, so it cannot be a
  `conflicts_with` id. If Step 0 or anyone merges #712 the same night, run this plan on another night.
- **conflicts_with:**
  - `longhorn-1.13.0` and `longhorn-priority-class-critical` (volume re-attach during storage-wide work; both are
    exclusive).
  - `flux-oci-chart-sources` (changes the chart source this HR renders from).
  - `kube-prometheus-stack-94.7.1` (the §4.5 instrument). That plan should list `memgraph-3.15.0` reciprocally;
    `--validate` does not check reciprocity.
  - `helm-drift-detection` (fixed slot sat-attended 2026-12-19, already full, P1 only as the last HelmRelease
    change): changes HelmRelease drift settings fleet-wide. Keep this plan out of that slot so §4.2 reads a clean
    revision.
  - `talos-linux-1.14.6` (node reboots roll this RWO pod mid-verification; that plan is exclusive anyway).
- **No reboot, no node changes.** `init-sysctl` (privileged, `vm.max_map_count`) is unchanged and already applied on
  the node.
- **Nightly suitability:** `risk: low`, `rollback_class: git-revert`, no reboot, no storage-wide surface. Only
  `capability_change: true` keeps it out of AUTO-NIGHT, so the operator GO is a formality. It is the same shape as
  memgraph-3.14.0, which was executed green on 2026-11-05.
- Memgraph's ingress is the Lab HTTPRoute `memgraph` on `envoy-internal`. It is unchanged; no Authentik or Homepage
  change.
