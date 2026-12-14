---
plan_id: longhorn-1.13.0
component: longhorn
pr: 274                               # Renovate PR #274, rebased 2026-11-26T02:47Z to "update longhorn ( 1.12.2 -> 1.13.0 )",
                                      # OPEN, MERGEABLE; only `Labeler` reported on the rebased head (no Flate Render Gate
                                      # result, 2026-11-28). This plan edits the HR directly (A1), it does not merge #274.
kind: chart
current: "1.12.2"                     # RE-PLAN 2026-11-28: 1.12.2 auto-landed at nightly Step 0 2026-11-26 (26ecea724, PR #509),
                                      # was batch-reverted (1067ba2a8) -> helm rev FAILED "downgrading from v1.12.2 to v1.12.1
                                      # is not supported" -> rolled forward by hand (ad208bbc7). F-35cbe783.
target: "1.13.0"                      # still the newest 1.13.x GA on 2026-11-28; see §1 R1 — v1.13.1 is the better target
update_type: minor
risk: high                            # storage engine under all 78 volumes (77 attached + 1 detached, live 2026-11-28); ONE-WAY
                                      # (downgrade refused — measured live on this cluster 2026-11-26, §1); 25 Kustomizations
                                      # dependsOn storage/longhorn (live 2026-11-28) -> 5-15 min cluster-wide Flux amber;
                                      # and 1.13.0 LACKS a V1 data-loss fix that the running 1.12.2 has (§1 R1).
est_duration_min: 100                 # pre-checks 15 + etcd-quiet re-check allowance up to 30 + Phase A 30 + Phase B 25.
                                      # Phase B is SEPARABLE (stop after A if not started by T+45).
needs_reboot: false
touches:
  namespaces: [storage]
  resources:
    - helmrelease/longhorn
    - daemonset/longhorn-manager       # rolls v1.12.2 -> v1.13.0; serves the admission webhook on :9502
    - deployment/longhorn-ui
    - deployment/longhorn-driver-deployer
    - deployment/longhorn-global-manager   # NEW in 1.13.0, 3 replicas (absent live 2026-11-28)
    - "deployment/csi-attacher, csi-provisioner, csi-resizer, csi-snapshotter"   # re-created under the NEW longhorn-csi-service-account;
                                      # tags live(1.12.2) -> 1.13.0: provisioner v5.3.0-20261028 -> v6.3.0, attacher v4.13.0-20261028 -> v4.13.0,
                                      # resizer v2.3.0-20261028 -> v2.2.1 (DOWN), snapshotter v8.7.0-20261028 -> v8.6.0 (DOWN) — §1 R2
    - daemonset/longhorn-csi-plugin    # registrar v2.18.0-20261028 -> v2.18.0, livenessprobe v2.20.0-20261028 -> v2.20.0
    - "daemonset/engine-image-ei-* (new v1.13.0 engine image DaemonSet)"
    - "instancemanager/* (new v1.13.0 instance-manager pod per node; 6 IMs live today: 3 x v1.12.1 + 3 x v1.12.2)"
    - "crd/instancemanagerupgradecontrols.longhorn.io, instancemanagerupgrades.longhorn.io, snapshotgroups.longhorn.io"   # NEW CRDs
    - "clusterrole/longhorn-csi-role, longhorn-csi-secret-role; clusterrolebinding/longhorn-csi-bind, longhorn-csi-secret-bind; role+rolebinding/longhorn-csi-role|longhorn-csi-bind; serviceaccount/longhorn-csi-service-account"   # NEW RBAC (helm template diff)
    - setting/concurrent-automatic-engine-upgrade-per-node-limit   # Phase B: 0 -> 1 -> 0 (CR op, not in git)
    - "volume/* (78 on 2026-11-28, all v1: 77 attached + 1 detached; engines 77 x v1.12.1 + 1 x v1.12.2; Phase B live-upgrades attached, RE-POINTS the detached one, 34abe2bb)"
    - "systembackup/pre-1-13-0-<date>  (created in pre-check §2.6)"
    - "deployment/mealie (ns office) — restarted once in §4.4 as the attach/IO probe"
  shared:
    - storage/longhorn                # every stateful app in the cluster rides it
    - flux                            # 25 Kustomizations dependsOn storage/longhorn (live 2026-11-28) -> storm
    - monitoring                      # §2.5/§2.8/§4.3 read Prometheus; longhorn-backend is a scrape target (3c73a7b0 class)
    - cifs/backups                    # BackupTarget share written by the §2.6 SystemBackup; read (ro) by off-site restic
                                      # (ns backup, PV backup-src-1); no CIFS StorageClass/PVC is touched
    - etcd                            # not perturbed by design; storm + manager roll is an API write burst on a
                                      # control plane with open leader churn (F-8bfd22b9) -> hard gate §2.8
    - auto-update                     # Step 0 batch auto-revert would try to DOWNGRADE longhorn (F-35cbe783) — §6
depends_on: []
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - absenty-drop-npm-runtime          # (b) one-way storage-engine swap under absenty PVCs + Flux storm vs its Flux roll/pod gates
  - absenty-production-rebaseline     # (b) rolls manager/IMs under absenty's 2 longhorn PVCs during its Recreate re-attach
  - anythingllm-1.20                  # (b) storage-layer swap; engine live-upgrade of the same volume anythingllm detaches/re-attaches
  - app-template-5.4.0                # (b) storage swap under 11 chart PVCs/43 RWO consumers; (c) its 4.3/4.1 gates unjudgeable mid-flight
  - authentik-2026.11.0               # (b) one-way storage-layer swap under authentik-pg-data during forward-only migrations
  - bitnamilegacy-exit-nextcloud-db   # (b) engine live-upgrade under source mariadb + new nextcloud-db-data; restore gates unjudgeable
  - edot-collector-0.167.0            # (b) storage swap under edot queue PVC; step-3 HARD GATE (no Multi-Attach) unattributable
  - etcd-timeouts-5000-500            # (c) CR/IM storm bursts etcd disk IO inside its 1h WAL-fsync pre-start gate, either order
  - flux-fleet-0.65.0                 # (b)+(c) storage swap + 25-dependent storm; its gates 4.6/4.3 unjudgeable mid-storm
  - flux-oci-chart-sources            # (a)+(b) both change helmrelease/longhorn (version vs source) and roll longhorn-manager
  - flux-reconciler-impersonation     # (b)+(c) storage swap + storm; its C3 re-reconcile and C5 not-Ready gates unjudgeable
  - grafana-14.9.0                    # (b) storage swap under grafana-config; its backup gate 2.5 and snapshot-revert rollback ride on Longhorn
  - helm-drift-detection              # (b)+(c) 25-dependent storm breaks its all-HR-ready premise, rev-gate and SSA dry-run gate
  - kube-prometheus-stack-94.7.1      # (b) engine upgrade under TSDB/Alertmanager volumes; (c) G4/G6 unjudgeable while re-attaching
  - talos-linux-1.14.6                # (b) node roll restarts IMs; (d) depends_on this plan, later Sunday after >=2 green nightly backups
  - otbr-thread-rcp-recovery          # (a)+(c) same volume otbr-data: attach breaks detached-set premise and 2.5/4.3/4.7 census gates
  - otbr-0.4.0                        # (a)+(c) same volume otbr-data; Recreate attach shifts $DETACHED census in gates 2.5/4.3/4.7
  - longhorn-priority-class-critical  # (a) same objects: helmrelease/longhorn values, longhorn-manager DS, CSI, instancemanagers, volumes
  - talos-power-tuning-ab             # (c)+(d) replica rebuild/IM load contaminates its A/B thermal gates; needs a quiet night between
  - makemkv-26.12.2                   # (b) engine live-upgrade under makemkv-config, which its Recreate detaches/re-attaches
  - mealie-3.32.0                     # (a)+(b) its 4.4 restarts deploy/mealie as IO probe; engine upgrade under mealie volumes
  - media-naming-p3                   # (b) engine upgrade under media-server config volumes; its 4(b)/4(e) re-identification gates unjudgeable
  - memgraph-3.15.0                   # (b)+(a) engine live-upgrade of memgraph-data, the volume its Recreate detaches/re-attaches
  - nextcloud-mcp-0.263.0             # (b) engine upgrade under Nextcloud config/data/DB volumes its 4.5-4.9 contents gates read
  - nextcloud-notify-push-35.0.4      # (b) storage swap under nextcloud-config/mariadb it writes; its 2.6 snapshots and 5.3 revert ride on it
  - open-webui-0.14.0                 # (b) engine upgrade under open-webui-20g, sole copy of webui.db it migrates in place and may restore
  - otel-operator-0.29.1              # (b) engine upgrade under Prometheus/ES PVCs; its 4.1/4.2/4.4 gates unjudgeable across it
  - pgadmin-9.20.0                    # (b) engine upgrade under pgadmin-data, which its Recreate detaches/re-attaches
  - pgvector-fleet-1.0.0              # (b) engine upgrade under its 3 data volumes + loads backup target its restore proofs need
  - phonon-tts-0.8.2                  # (b) engine upgrade under phonon-tts-model that must attach during its Recreate/V1/V3 gates
  - plex-1.43.6.11212                 # (b) storage swap under plex-config holding the library DB plex migrates forward
  - redis-fleet-8.12.2                # (b) one-way engine upgrade under redis-data/tube-archivist-redis-data its legs remount
  - superset-0.23.1                   # (b) engine swap under superset-pg18-data; its 2.4 dump, G3 contents gate and 5.2 restore ride on it
  - trmnl-ha-0.15.10                  # (b) Longhorn control-plane swap under trmnl-ha-data (RWO, Recreate)
exclusive: true                       # the storm fans out to 25 dependents; any other plan's Flux-Ready gate in the
                                      # same slot reads false-red, and a one-way storage change must not share attribution.
security_ref: F-878b4088              # csi-provisioner (highest of the set); detail stays in the DB
capability_change: true               # NOT "to be safe": 1.13.0 adds 3 new CRD kinds (new API surface), a new
                                      # cluster-scoped workload (longhorn-global-manager running the pod/PV controllers)
                                      # and a new ServiceAccount with cluster-wide Secret `get` (longhorn-csi-secret-role).
                                      # No new feature is switched ON by our values.
rollback_class: one-way               # upstream + measured here: helm rev on 2026-11-26 failed with "downgrading from
                                      # v1.12.2 to v1.12.1 is not supported"; same code path refuses 1.13.0 -> 1.12.x.
finding_refs:
  - F-4125346e                        # version: longhorn chart -> 1.13.0 (title still says 1.12.1; base is now 1.12.2)
  - F-723fbe83                        # longhorn-manager v1.12.1 image (no v1.12.1 manager runs since 11-26; expect it to clear at the next scan)
  - F-205433dd                        # longhorn-ui v1.12.1 image (same as above)
  - F-3bc71aff                        # longhorn-engine v1.12.1 image — 77 volumes still on it; clears in Phase B
  - F-21e6a381                        # longhorn-instance-manager v1.12.1 — 3 IMs still on it; clears in Phase B
  - F-23a73fba                        # longhorn-share-manager v1.12.1 — 2 pods still on it; §4.8 (clears on remount)
  - F-878b4088                        # csi-provisioner v5.3.0 line -> v6.3.0 (Phase A; highest)
  - F-8cbf9aa6                        # csi-attacher (named tag no longer runs since 1.12.2; may clear before this plan)
  - F-449e59eb                        # csi-node-driver-registrar (same)
  - F-e5ceb782                        # livenessprobe (same)
  # NOT here, deliberately: F-5281ebca (csi-resizer v2.2.1) and F-05d645cb (csi-snapshotter v8.6.0) — 1.13.0
  # RE-INTRODUCES exactly those tags (§1 R2); this plan would re-open them, not clear them.
  # F-35cbe783 (auto-update batch revert vs downgrade-refusing chart) is an interference input (§6), not cleared here.
premises:
  # All read-only single pipelines, re-measured live 2026-11-28 (re-plan for plan-refine premise-fail, sweep cycle
  # a4074f33). All 9 PASS 2026-11-28 ~10:00Z.
  - id: longhorn-hr-chart-1-12-2-ready
    why: >-
      §3 A1's sed anchors on "1.12.2" and §5 case 1 reverts to it. A failed/in-flight release, or 1.13.0
      already applied behind the plan's back, makes the anchor and the rollback target wrong. Known-bad
      control (live, 2026-11-27): the pre-replan value "1.12.1 1.12.1 True" vs the cluster's
      "1.12.2 1.12.2 True" failed this exact premise and triggered this re-plan.
    run: kubectl get helmrelease -n storage longhorn -o jsonpath='{.spec.chart.spec.version} {.status.lastAttemptedRevision} {.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: 1.12.2 1.12.2 True
  - id: longhorn-settings-pre-state
    why: >-
      Manager v1.12.2 (one minor step to 1.13.0: CheckUpgradePath returns nil for a minor delta of 1,
      longhorn-manager v1.13.0 upgrade/util/util.go), default engine image v1.12.2, V1-only (v2-data-engine
      false, so the "detach all V2 volumes before 1.12.2 -> 1.13.0" upstream item does not apply), and the
      engine drain OFF (Phase B is the deliberate 0->1->0). Any other value prints differently and fails.
    run: kubectl get settings.longhorn.io -n storage current-longhorn-version default-engine-image v2-data-engine concurrent-automatic-engine-upgrade-per-node-limit -o jsonpath='{range .items[*]}{.metadata.name}={.value} {end}'
    expect_exact: current-longhorn-version=v1.12.2 default-engine-image=docker.io/longhornio/longhorn-engine:v1.12.2 v2-data-engine=false concurrent-automatic-engine-upgrade-per-node-limit=0
  - id: k8s-server-minor-ge-34
    why: >-
      Release-notes breaking change: csi-provisioner v6.3.0 requires Kubernetes >= v1.34. Matches 34-39 and
      any 4x+ minor; prints e.g. 33 and fails below the floor. Live 2026-11-28: 36.
    run: kubectl version -o json | jq -r '.serverVersion.minor'
    expect_matches: "^(3[4-9]|[4-9][0-9])$"
  - id: backuptarget-available
    why: >-
      The data net for a one-way upgrade is fresh per-volume backups (§2.4) and the SystemBackup (§2.6);
      both write to this BackupTarget. False/empty means neither exists.
    run: kubectl get backuptarget -n storage default -o jsonpath='{.status.available}'
    expect_exact: "true"
  - id: storage-zero-networkpolicies
    why: >-
      The 1.12.1 trap (3c73a7b0): chart-default NetworkPolicies cut the Prometheus scrape. 1.13.0 renders 6
      without our pin, 0 with it (helm template 2026-11-28). §4.3 compares against 0.
    run: kubectl get networkpolicy -n storage -o name | wc -l | tr -d ' '
    expect_exact: "0"
  - id: longhorn-detached-set-is-otbr-only
    why: >-
      §2.2a asks the operator for ONE ruling: otbr-data (pvc-da17b5c6-…), detached since 2026-10-30. The
      11-16 second ruled volume (icloud-docker-andrea-session, pvc-f6ec0213-…) re-attached and is attached/
      healthy on 2026-11-28, so it is no longer allowed here — if it detaches again it needs a fresh ruling.
      Fails on any other name (an app released its PVC) and on empty output (otbr re-attached -> re-measure,
      drop the ruling). Known-bad controls (Python re): "pvc-da17… pvc-f6ec…" fails; "" fails (runner rule).
    run: kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[?(@.status.state=="detached")]}{.metadata.name}{" "}{end}'
    expect_matches: '^pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d$'
  - id: longhorn-state-robustness-set
    why: >-
      "Avoid upgrading when volumes are in the Faulted status" (upstream). Allowed pairs: attached/healthy and
      (only while otbr-data is detached) detached/unknown. A degraded, faulted or attached/unknown volume adds a
      token and fails. Live 2026-11-28: "attached/healthy detached/unknown" (stripped).
    run: kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.status.state}/{.status.robustness}{"\n"}{end}' | sort -u | tr '\n' ' '
    expect_matches: '^attached/healthy( detached/unknown)?$'
  - id: etcd-all-members-have-leader
    why: >-
      Hard etcd-quiet gate, part 1 (F-8bfd22b9). Counts members reporting etcd_server_has_leader==1 via the
      API-server proxy; fails on "2"/"1" and on an empty result (scrape lost). Live 2026-11-28: "3".
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(etcd_server_has_leader%3D%3D1)'
    expect_matches: '"value":\[[0-9.]+,"3"\]'
  - id: etcd-no-election-last-1h
    why: >-
      Hard etcd-quiet gate, part 2: zero leader changes on every member in the last hour. Live 2026-11-28
      ~10:00Z: "0" (24h: 14.0, down from 43 on 11-16). Known-bad control measured 2026-11-16: 3.03 failed it.
      Empty result fails. Re-checked by hand right before the A2 push (§2.8).
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=max(increase(etcd_server_leader_changes_seen_total%5B1h%5D))'
    expect_matches: '"result":\[\{"metric":\{\},"value":\[[0-9.]+,"0"\]\}\]'
status: blocked   # 2026-12-14 final scheduler: BLOCKED: Longhorn v1.13.1 (V1 rebuild data-loss fix) still unreleased; premise detached-set FAILS (immich-pg-data PG14 rollback copy + otbr-data) with no operator ruling on the new volume
window: null   # 2026-12-14: blocked, no window
                                      # (one-way + capability_change + storage) and §2.0 R1 gate — see §6 "Window choice"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn.md
  - docs/sops/storage-safety.md
  - docs/sops/backup.md
  - docs/sops/flux-dependency-revision-gate.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-28"               # re-plan in place (was 2026-11-18)
---

# Longhorn 1.12.2 -> 1.13.0 (chart + manager, then live engine drain)

## 1) Summary & why held

**What changes.** `kubernetes/apps/storage/longhorn/app/helmrelease.yaml`
`spec.chart.spec.version` `"1.12.2"` -> `"1.13.0"` (appVersion v1.13.0). Then,
in the same window, a live engine upgrade of every volume to
`longhorn-engine:v1.13.0` by temporarily raising
`concurrent-automatic-engine-upgrade-per-node-limit` 0 -> 1 -> 0 (the CR
operation used for the 1.12.1 engine drain, 34abe2bb).

**Why this plan was re-planned (2026-11-28).** Its base moved. Chart 1.12.2
(PR #509, a patch) auto-landed at the nightly Step 0 on 2026-11-26 (26ecea724,
helm rev 22 at 02:38Z). The Step 0 batch gate then failed on unrelated items and
the auto-revert reverted all 12 PRs including longhorn (1067ba2a8): helm rev 23
**failed** at 02:47Z with "downgrading from v1.12.2 to v1.12.1 is not supported",
blocking ~10 dependent Kustomizations until a hand roll-forward (ad208bbc7,
rev 24, 02:57Z). Finding F-35cbe783. Live now (2026-11-28): HR `1.12.2 1.12.2
True`, manager/ui/driver-deployer `v1.12.2`, `current-longhorn-version=v1.12.2`,
default engine image v1.12.2 — **but engines were NOT drained** (limit 0): 77
volumes still run `longhorn-engine:v1.12.1`, 1 (`memory-machine-data`, created
2026-11-27) runs v1.12.2; 3 x v1.12.1 + 3 x v1.12.2 instance-managers run side by
side; both share-managers are still v1.12.1.

**Why held.** The `*longhorn*` deny rule, `max: patch`
(`runbooks/auto-update-policy.yaml`, F-f79c74ac): minors go through a plan.
1.13.0 is one-way, carries a breaking change, moves architecture, and — new
since the base moved — is **behind 1.12.2 on fixes**:

**R1 — BLOCKING CONCERN: 1.13.0 does not contain a V1 data-loss fix that
1.12.2 does.** v1.12.2 release notes, "V1 Data Engine":
> "Data Loss During Replica Rebuilds with Concurrent Unaligned Writes — Fixes a
> bug in which acknowledged writes could be silently lost during a replica
> rebuild. Concurrent writes smaller than 4 KiB to the same 4 KiB sector (for
> example, a database transaction log using 512-byte writes) could overwrite each
> other because the read-modify-write sequence was not locked. … Users running
> such workloads on V1 volumes are strongly encouraged to upgrade."

Upstream issue longhorn/longhorn#14447 cites the bug at
`longhorn-engine/blob/v1.13.0/pkg/controller/control.go`; the backports are
#14451 (milestone **v1.12.2**, closed) and #14449 (milestone **v1.13.1**,
closed). v1.13.1 is NOT released (milestone open, due 2026-11-18, 3 open issues;
`gh api repos/longhorn/longhorn/releases` 2026-11-28 lists v1.13.0 as the only
1.13.x). The 1.12.2 notes also state "Longhorn v1.13.0 was released before
several critical V2 rebuild and live-upgrade fixes (which are included in v1.12.2
and v1.13.1)". Meaning for us: the fix lives in the engine binary, so today it
protects only the one volume on the v1.12.2 engine. Phase B of THIS plan would
move all 78 volumes onto the v1.13.0 engine — which still has the bug — and the
upgrade cannot be undone. The workloads it describes (database WALs with sub-4K
writes during a rebuild) are exactly what this cluster runs on Longhorn (the
postgres/mariadb fleet), and rebuilds happen on every node roll.
**This plan therefore hard-gates on §2.0: run it only as 1.13.1 (retarget in
place once GA) or with an explicit, recorded operator acceptance of R1.** The
planner's recommendation is to NOT accept, wait for 1.13.1, and meanwhile drain
the engines to v1.12.2 (a separate, CR-only change; see "Repo corrections /
recommendations" at the end).

**R2 — CSI sidecar regression.** The 1.12.2 chart ships rebuilt sidecar tags
(`-20261028`); 1.13.0 ships older plain tags (`helm show values`, both versions,
2026-11-28):

| sidecar | live (chart 1.12.2) | chart 1.13.0 |
|---|---|---|
| csi-provisioner | v5.3.0-20261028 | v6.3.0 (up) |
| csi-attacher | v4.13.0-20261028 | v4.13.0 (same line, older build) |
| csi-resizer | v2.3.0-20261028 | **v2.2.1 (down)** |
| csi-snapshotter | v8.7.0-20261028 | **v8.6.0 (down)** |
| csi-node-driver-registrar | v2.18.0-20261028 | v2.18.0 (older build) |
| livenessprobe | v2.20.0-20261028 | v2.20.0 (older build) |

v2.2.1 and v8.6.0 are exactly the images of the open findings F-5281ebca and
F-05d645cb: 1.13.0 would re-open those findings rather than clear them. Only the
provisioner moves forward (F-878b4088). Detail stays in the DB
(`runbooks/policy-cli.py finding show <id>`; `docs/sops/vulnerability-disclosure.md`).

**Still true from the original plan (re-verified 2026-11-28):**
1. **One-way.** Upstream upgrade doc: "Once you successfully upgrade to v1.13.0,
   you will not be allowed to revert to the previously installed version." Code:
   longhorn-manager v1.13.0 `upgrade/util/util.go` `CheckUpgradePath` returns nil
   for a minor delta of 1 (so 1.12.2 -> 1.13.0 is accepted) and otherwise errors
   "downgrading from %v to %v is not supported" — the exact message this cluster
   hit on 2026-11-26.
2. **Breaking change:** "Because the CSI external-provisioner is upgraded to
   v6.3.0, all clusters must be running Kubernetes v1.34 or later". Live server
   minor 36. Met. The legacy-V2-linked-clone item and the "detach all V2 volumes
   when upgrading 1.12.2 -> 1.13.0" item do not apply: `v2-data-engine=false`,
   78/78 volumes `dataEngine=v1`. (`breaking_ack` for "Legacy V2 Linked Clone"
   already exists in the policy, until 2027-02-28.)
3. **Architecture moves inside a minor** (`helm template` of both charts with
   OUR `spec.values`, `--kube-version 1.36.0`, 2026-11-28): 47 -> 58 objects. New
   `Deployment longhorn-global-manager` (3 replicas; "Before upgrading, make sure
   at least one of its pods can be scheduled"); new `longhorn-csi-service-account`
   with ClusterRoles `longhorn-csi-role`, `longhorn-csi-secret-role`, their
   ClusterRoleBindings, Role/RoleBinding `longhorn-csi-role`/`longhorn-csi-bind`;
   3 new CRDs (`instancemanagerupgradecontrols`, `instancemanagerupgrades`,
   `snapshotgroups`).
4. **The 1.12.1 NetworkPolicy trap:** 1.13.0 renders 6 NetworkPolicies with chart
   defaults and **0 with our values** (`networkPolicies.restrictInternalTraffic:
   false`, 3c73a7b0). 1.12.2 likewise renders 0. Do not flip it here.

**Freshness.** 1.13.0 published 2026-09-29; newest GA list 2026-11-28:
v1.10.5, v1.12.2, v1.13.0. No 1.13.1 tag or rc. Enforced in §2.0.

## 2) Pre-checks (all read-only except 2.6; every one must PASS)

Run from the repo root on the Mac mini (zsh). The frontmatter premises
(`.venv/bin/python3 runbooks/plan-premises.py longhorn-1.13.0`) cover the HR/
setting/server/backup-target/NetworkPolicy pre-state, the detached set, the
state/robustness set and the etcd gate; 2.1-2.8 re-read them with context.

2.0 **HARD GATE R1 — target and fix content.**
```bash
gh api repos/longhorn/longhorn/releases --jq '[.[]|select(.prerelease|not)|.tag_name|select(startswith("v1.13."))]|join(" ")'
# 2026-11-28: "v1.13.0". Empty output / gh error = FAIL (not a pass).
```
- Prints a `v1.13.1` (or later): **STOP. Retarget THIS plan in place** (keep the
  plan_id; README "When the held target MOVES"): `target`, A1's replacement
  string, every `v1.13.0` expectation in §2.6/§3/§4, the R2 table (re-read
  `helm show values longhorn/longhorn --version 1.13.1`), and confirm from the
  1.13.1 release notes that #14449 is listed. Then re-review. Do NOT run 1.13.0
  once 1.13.1 exists.
- Prints only `v1.13.0`: proceed ONLY if the window's GO record contains the
  operator's explicit acceptance, verbatim: "accept R1 (1.13.0 lacks the
  V1 unaligned-write rebuild fix present in 1.12.2; one-way) and R2 (resizer/
  snapshotter sidecar downgrade)". No recorded acceptance = end the window
  before Phase A. The window agent must not infer it from a general GO.
- Also read https://github.com/longhorn/longhorn/wiki/Release-Known-Issues for the
  target version — a listed V1 data-path issue = STOP.

2.1 **Chart and cluster at the expected pre-state.**
```bash
kubectl get hr longhorn -n storage -o jsonpath='{.spec.chart.spec.version} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'
# PASS: 1.12.2 True (2026-11-28)
kubectl version -o json | python3 -c "import sys,json;v=json.load(sys.stdin)['serverVersion'];print(v['major'],v['minor'])"
# PASS: minor >= 34 (2026-11-28: 1 36)
kubectl get settings.longhorn.io -n storage current-longhorn-version default-engine-image v2-data-engine concurrent-automatic-engine-upgrade-per-node-limit -o custom-columns=N:.metadata.name,V:.value --no-headers
# PASS: v1.12.2 / ...longhorn-engine:v1.12.2 / false / 0
kubectl get engineimages.longhorn.io -n storage -o custom-columns=IMG:.spec.image,STATE:.status.state,INCOMPAT:.status.incompatible,REF:.status.refCount --no-headers
# PASS (2026-11-28): two rows, both "deployed false": v1.12.1 (refCount 308) and v1.12.2 (refCount 4).
# A third row or INCOMPAT=true -> STOP.
```

2.2 **Volume census** (upstream: "Avoid upgrading when volumes are in the
Faulted status").
```bash
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.spec.dataEngine} {.status.state} {.status.robustness} {.status.currentImage}{"\n"}{end}' | sort | uniq -c
# PASS (2026-11-28), exactly these lines (counts may shift by new volumes on v1.12.2):
#   76 v1 attached healthy docker.io/longhornio/longhorn-engine:v1.12.1
#    1 v1 attached healthy docker.io/longhornio/longhorn-engine:v1.12.2
#    1 v1 detached unknown docker.io/longhornio/longhorn-engine:v1.12.1
# FAILS (STOP + triage) on: attached degraded/faulted/unknown, any v2 line, any other engine tag.
CENSUS=$(kubectl get volumes.longhorn.io -n storage -o name | grep -c .)
ATTACHED=$(kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[?(@.status.state=="attached")]}{.metadata.name}{"\n"}{end}' | grep -c .)
DETACHED=$(kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[?(@.status.state=="detached")]}{.metadata.name}{"\n"}{end}' | grep -c .)
echo "CENSUS=$CENSUS ATTACHED=$ATTACHED DETACHED=$DETACHED"
# PASS: CENSUS == ATTACHED + DETACHED and DETACHED <= 1 (2026-11-28: 78 = 77 + 1). A transitional
# state breaks the sum -> wait 5 min, re-run; still off -> STOP. These variables are used in §2.4/§2.5/§4.
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[?(@.status.state=="attached")]}{.metadata.name} {.status.robustness}{"\n"}{end}' | grep -vc ' healthy$'
# PASS: 0 (2026-11-28: 0). Counts attached volumes that are not healthy.
```

2.2a **Operator ruling for the detached volume — required before Phase A,
hard-gates B2.** Phase B re-points a detached volume's `spec.image` without
attaching it (34abe2bb), and a detached volume is never backed up
(`allow-recurring-job-while-volume-detached=false`, live 2026-11-28). The 11-16
rulings are void (that window never ran; andrea-session has re-attached).

| Volume | Consumer / why detached | Detached since (`lastPodRefAt`) | Newest backup | Ruling asked |
|---|---|---|---|---|
| `pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d` | `home-automation/otbr-data`; otbr scaled to 0 in git 2026-10-30 (RCP stopped answering Spinel), waits on the otbr plans | 2026-10-30T22:02:39Z | 2026-10-29T23:03:03Z (`lastBackupAt`, ~23 h before detach; F-e98a7f3b) | Accept the ~23 h gap (Thread dataset is also in HA `thread.datasets`) and the engine re-point. Keep all three otbr plans out of the slot. |

2.3 **No BackingImage** (upstream manual check).
```bash
kubectl get backingimages.longhorn.io -n storage --no-headers 2>/dev/null | wc -l   # PASS: 0 (2026-11-28: 0)
```

2.4 **Backups fresh** ("Always back up volumes before upgrading"). Schedule
(UTC, no timeZone, `kubectl get cronjob -n storage` 2026-11-28): trim `0 22`,
snapshot-cleanup `30 22`, `daily-backup-all-volumes` `0 23`.

2.4a — ATTACHED volumes:
```bash
.venv/bin/python3 runbooks/longhorn-backup-age.py $(kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[?(@.status.state=="attached")]}{.metadata.name}{" "}{end}') --max-hours 14 > /tmp/lh-pre-backup.txt; echo rc=$?
echo "FRESH=$(grep -c ' FRESH ' /tmp/lh-pre-backup.txt) other=$(grep -vc ' FRESH ' /tmp/lh-pre-backup.txt)"
# PASS: rc=0, FRESH == $ATTACHED, other=0. Measured 2026-11-28 ~10:00Z: rc=0 FRESH=77 other=0.
# Exits 1 on STALE/NONE, 2 on lookup error or an empty volume list (fails closed). Known-bad: the same
# command over ALL volumes reads rc=1 (otbr-data STALE), which is why the set is split.
kubectl get backuptarget -n storage default -o jsonpath='{.status.available}{"\n"}'   # PASS: true
```
2.4b — DETACHED volume has a confirmed backup:
```bash
.venv/bin/python3 runbooks/longhorn-backup-age.py pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d --max-hours 2400 >/dev/null; echo detached-confirmed-rc=$?
# PASS: rc=0 (a Completed backup exists; 2026-10-29T23:03:03Z). rc=1 = NONE -> STOP. Its age vs. the
# detach is covered by the §2.2a ruling, not by this check.
```

2.5 **Scrape baseline** (the instrument §4 reads). `longhorn_volume_robustness`
is one-hot over `state`; health is read per state.
```bash
P='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query='
for q in 'count(up{job="longhorn-backend"}==1)' 'count(longhorn_volume_robustness{state="healthy"}==1)' 'count(longhorn_volume_robustness{state="unknown"}==1)' 'count(longhorn_volume_robustness{state=~"degraded|faulted"}==1) or vector(0)' 'count(longhorn_volume_robustness==1)' 'count(longhorn_instance_manager_cpu_usage_millicpu)'; do
  e=$(python3 -c 'import sys,urllib.parse;print(urllib.parse.quote(sys.argv[1]))' "$q")
  echo "$q => $(kubectl get --raw "$P$e" | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"];print(r[0]["value"][1] if r else "EMPTY")')"; done
# PASS, in order: 3 / $ATTACHED / $DETACHED / 0 / $CENSUS / >=3
# Measured 2026-11-28 ~10:00Z: 3 / 77 / 1 / 0 / 78 / 6 (6 = v1.12.1 + v1.12.2 IMs side by side).
# EMPTY on any line = STOP (if $DETACHED is 0 the unknown line legitimately reads EMPTY).
# Live control that the healthy line can fail: the detached volume is absent from it (77, not 78).
kubectl get networkpolicy -n storage -o name | wc -l    # PASS: 0
```

2.6 **Longhorn SystemBackup** (upstream recommendation). Existing ones
(`unas-v1`, `unas-v2`) are v1.6.2 from 2025 — useless.
```bash
D=$(date +%Y%m%d)
cat <<EOF | kubectl apply -f -
apiVersion: longhorn.io/v1beta2
kind: SystemBackup
metadata:
  name: pre-1-13-0-$D
  namespace: storage
spec:
  volumeBackupPolicy: disabled
EOF
kubectl get systembackups.longhorn.io -n storage pre-1-13-0-$D -o jsonpath='{.status.state} {.status.version}{"\n"}'
# PASS: "Ready v1.12.2" (typically < 2 min). "Error" or stuck > 10 min -> STOP (backup target broken).
```

2.7 **No in-flight storage work.** No otbr plan, no `talos-*`, no engine drain:
```bash
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.status.currentImage}{" "}{.spec.image}{"\n"}{end}' | awk '$1!=$2' | wc -l   # PASS: 0 (2026-11-28: 0)
kubectl get jobs -n backup -o custom-columns=N:.metadata.name,ACTIVE:.status.active,DONE:.status.succeeded --no-headers
# Informational: an offsite-* Job still ACTIVE: proceed, do NOT delete/suspend it; §2.6 may take longer.
# Never touch backup-src-* PVCs: whole-share SMB PVs, storage-safety rule 1 applies verbatim.
```
Never run 22:00-00:00 UTC (trim/cleanup/backup chain).

2.8 **HARD etcd-quiet gate (F-8bfd22b9).**
```bash
P='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query='
for q in 'count(etcd_server_has_leader%3D%3D1)' 'max(increase(etcd_server_leader_changes_seen_total%5B1h%5D))' 'max(increase(etcd_server_leader_changes_seen_total%5B24h%5D))'; do
  echo "$q => $(kubectl get --raw "$P$q" | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"];print(r[0]["value"][1] if r else "EMPTY")')"; done
# HARD PASS: has_leader = 3 AND 1h increase = exactly "0". 24h is informational.
# Measured 2026-11-28 ~10:00Z: 3 / 0 / 14.0 (PASS). Known-bad measured 2026-11-16: 3 / 3.03 / 43.0.
# EMPTY = FAIL.
```
On FAIL: re-check every 15 min until T+30 min; still failing -> no Phase A,
re-window. **Re-run the 1h line immediately before the A2 push.** During Phase B,
>= 2 leader changes -> stop the drain (B4).

## 3) Steps

### Phase A — chart 1.12.2 -> 1.13.0 (GitOps)

A1. Edit the version (dry-tested 2026-11-28 on a scratch copy, BSD sed; the file
has exactly one `version:` line):
```bash
sed -i '' 's/^\([[:space:]]*version:[[:space:]]*\)"1\.12\.2"$/\1"1.13.0"/' kubernetes/apps/storage/longhorn/app/helmrelease.yaml
git diff kubernetes/apps/storage/longhorn/app/helmrelease.yaml
# Expected, exactly one hunk (scratch-copy diff 2026-11-28):
# -      version: "1.12.2"
# +      version: "1.13.0"
```
Do NOT touch `networkPolicies.restrictInternalTraffic: false` or the inert
`longhorn:` block. Do NOT add `spec.upgrade.remediation`/rollback — a Flux
rollback after a successful upgrade is a downgrade Longhorn refuses (measured
2026-11-26).

A2. Commit + push (shared worktree rules), after re-running the §2.8 1h line:
```bash
git commit --only kubernetes/apps/storage/longhorn/app/helmrelease.yaml -m "feat(longhorn): chart 1.12.2 -> 1.13.0 (plan longhorn-1.13.0)"
git show --stat HEAD
git log -1 --format=%s    # only the helmrelease; the subject must be yours (amend before push if not)
git push
```

A3. **Push nothing else until §4.1 converges** — every commit re-arms the
`dependsOn` revision gate for 25 Kustomizations. Expect 5-15 min of Flux amber;
judge only `storage/longhorn` and revision convergence (§4.1).

If the HR reports `pre-upgrade hooks failed`: the upgrade did NOT happen. Read
`kubectl get events -n storage --field-selector reason=FailedUpgradePreCheck`
and `kubectl get hr longhorn -n storage -o jsonpath='{.status.conditions[?(@.type=="Ready")].message}'`
within ~1 h (the pre-upgrade Job is hook-deleted on failure, so its logs are
gone), confirm `current-longhorn-version` still reads v1.12.2, go to §5 case 1.
If it failed on `timeout` while §4.2 shows all new pods Ready: operator-present,
`flux reconcile hr longhorn -n storage --force` once.

### Phase B — live engine drain -> v1.13.0 (CR operation)

Start only if §4.1-§4.6 PASS and the clock is <= T+45 min (T = §2.8 pass).

B1. New engine image deployed and default:
```bash
kubectl get engineimages.longhorn.io -n storage -o custom-columns=N:.metadata.name,IMG:.spec.image,STATE:.status.state,INCOMPAT:.status.incompatible,REF:.status.refCount
kubectl get settings.longhorn.io -n storage default-engine-image -o jsonpath='{.value}{"\n"}'
# PASS: a v1.13.0 row state=deployed incompatible=false; default = ...longhorn-engine:v1.13.0
```
B2. Enable the drain (one volume per node at a time; needs the §2.2a ruling):
```bash
kubectl patch settings.longhorn.io -n storage concurrent-automatic-engine-upgrade-per-node-limit --type merge -p '{"value":"1"}'
```
B3. Watch (each live upgrade is a brief per-volume IO pause):
```bash
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.status.currentImage} {.status.robustness}{"\n"}{end}' | sort | uniq -c
```
Both the v1.12.1 volumes (77) and the v1.12.2 one(s) drain. otbr-data prints
`unknown` throughout (expected). Abort (§5 Phase B): any volume `faulted`; > 2
`degraded` for > 10 min; `unknown` count above $DETACHED; app IO errors; >= 2
etcd leader changes since B2.

B4. When all volumes report v1.13.0 (or at window end), **always** reset:
```bash
kubectl patch settings.longhorn.io -n storage concurrent-automatic-engine-upgrade-per-node-limit --type merge -p '{"value":"0"}'
kubectl get settings.longhorn.io -n storage concurrent-automatic-engine-upgrade-per-node-limit -o jsonpath='{.value}{"\n"}'   # PASS: 0
```

## 4) Verification

4.1 **Storm converged.**
```bash
kubectl get endpoints -n storage longhorn-admission-webhook -o jsonpath='{range .subsets[*].addresses[*]}{.ip}{" "}{end}{"\n"}' | wc -w   # PASS: 3 (baseline 2026-11-28: 3)
kubectl get ds longhorn-manager -n storage -o jsonpath='{.status.desiredNumberScheduled} {.status.numberReady} {.status.updatedNumberScheduled}{"\n"}'   # PASS: 3 3 3
REV=$(kubectl get gitrepository flux-system -n flux-system -o jsonpath='{.status.artifact.revision}' | sed 's/.*sha1://' | cut -c1-8); echo "artifact=$REV"
flux get kustomizations -A | tail -n +2 | grep 'refs/heads/main@sha1:' | grep -cv "sha1:$REV"   # PASS: 0 within 20 min
```
Compare against the GitRepository ARTIFACT, never local HEAD (shared worktree);
confirm the artifact is the A2 commit or a descendant
(`git merge-base --is-ancestor <sha-of-A2> $REV && echo ok`). Fails if the
webhook has < 3 endpoints or the DS sits below desired > 10 min (diagnose
`kubectl logs ds/longhorn-manager -n storage --previous`).

4.2 **CONTENTS: manager is 1.13.0, old engines still compatible, CSI rolled.**
```bash
kubectl get settings.longhorn.io -n storage current-longhorn-version -o jsonpath='{.value}{"\n"}'   # PASS: v1.13.0 (pre: v1.12.2)
kubectl get ds longhorn-manager -n storage -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'   # PASS: ...longhorn-manager:v1.13.0
kubectl get engineimages.longhorn.io -n storage -o custom-columns=IMG:.spec.image,STATE:.status.state,INCOMPAT:.status.incompatible --no-headers
# PASS: v1.12.1, v1.12.2 and v1.13.0 rows all "deployed false". INCOMPAT=true on an old row -> start Phase B at once.
kubectl get deploy longhorn-global-manager -n storage -o jsonpath='{.status.readyReplicas}/{.spec.replicas}{"\n"}'   # PASS: 3/3 (pre: NotFound)
kubectl get deploy csi-provisioner csi-attacher csi-resizer csi-snapshotter -n storage -o jsonpath='{range .items[*]}{.metadata.name} {.spec.template.spec.containers[0].image} {.spec.template.spec.serviceAccountName} {.status.readyReplicas}/{.status.updatedReplicas}{"\n"}{end}'
# PASS, exactly:
#   csi-provisioner docker.io/longhornio/csi-provisioner:v6.3.0 longhorn-csi-service-account 3/3
#   csi-attacher docker.io/longhornio/csi-attacher:v4.13.0 longhorn-csi-service-account 3/3
#   csi-resizer docker.io/longhornio/csi-resizer:v2.2.1 longhorn-csi-service-account 3/3
#   csi-snapshotter docker.io/longhornio/csi-snapshotter:v8.6.0 longhorn-csi-service-account 3/3
# Pre-state (2026-11-28) prints the -20261028 tags and longhorn-service-account -> the gate can fail.
# Still the old SA/tags => driver deployer has not re-created CSI (wait <= 10 min, then
# `kubectl logs deploy/longhorn-driver-deployer -n storage`); Ready < 3 => the new SA lacks a permission.
kubectl get ds longhorn-csi-plugin -n storage -o jsonpath='{range .spec.template.spec.containers[*]}{.name} {.image}{"\n"}{end}{.status.numberReady}/{.status.desiredNumberScheduled} upd={.status.updatedNumberScheduled}{"\n"}'
# PASS: csi-node-driver-registrar:v2.18.0, livenessprobe:v2.20.0 (no -20261028 suffix), longhorn-manager:v1.13.0, "3/3 upd=3"
kubectl get pod -n storage -l app=csi-provisioner -o jsonpath='{range .items[*]}{.spec.containers[0].image} {.status.phase}{"\n"}{end}' | sort | uniq -c
# PASS: one line "3 docker.io/longhornio/csi-provisioner:v6.3.0 Running" — the POD image, not only the template.
```

4.3 **Prometheus still scrapes longhorn-manager (3c73a7b0 class).**
`kubectl get networkpolicy -n storage -o name | wc -l` -> 0, then re-run the §2.5
block >= 5 min after 4.1. PASS: 3 / $ATTACHED / $DETACHED / 0 / $CENSUS / >= 3
(IM count reads 9 while v1.12.1+v1.12.2+v1.13.0 IMs coexist before Phase B —
PASS). Run again after Phase B.
CONTROL: `up{job="longhorn-backend"}` must be 1 on all three NEW manager pods;
3c73a7b0 is the measured negative (all three 0 with NetworkPolicies present).
CONTROL: the health gate is `{state="healthy"}==1` count == $ATTACHED, never the
unfiltered count (one-hot; it reads $CENSUS even with every volume degraded).
CONTROL: alertname LonghornManagerDown must NOT fire 10 min after 4.1
(`kubernetes/apps/monitoring/kube-prometheus-stack/app/longhorn-alerts.yaml`).
`LonghornVolumeDegraded` is deliberately not a gate (inert, F-ff6e6d43).

4.4 **CONTENTS: detach -> attach -> mount -> write/read through the NEW CSI
layer** on `office/mealie` (`mealie-data`, longhorn-static RWO, strategy
`Recreate`, container `main`, mount `/app/data`; verified 2026-11-28).
```bash
kubectl rollout restart deploy/mealie -n office
kubectl rollout status deploy/mealie -n office --timeout=300s
N=lh113-$(date +%s)
kubectl exec -n office deploy/mealie -c main -- sh -c "echo $N > /app/data/.lh-upgrade-probe && sync && cat /app/data/.lh-upgrade-probe && rm /app/data/.lh-upgrade-probe"
# PASS: prints exactly the nonce. FAILS on ContainerCreating timeout (attach/mount broken),
# "Read-only file system"/"Input/output error" (non-zero exit), or a different string.
kubectl get pod -n office -l app.kubernetes.io/name=mealie -o jsonpath='{.items[0].status.startTime}{"\n"}'   # must be AFTER the push
```
Run again after Phase B. Residual: the provision path (csi-provisioner v6.3.0)
is not exercised (no scratch PVC, by rule); its gate is the §4.2 image/readiness
line. `kubectl logs deploy/csi-provisioner -n storage --since=30m | grep -i error | tail -5`
is informational only.

4.5 **UI talks to the 1.13.0 manager** (contents, not 200).
```bash
kubectl port-forward -n storage svc/longhorn-frontend 18080:80 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:18080/v1/settings/current-longhorn-version | python3 -c "import sys,json;print(json.load(sys.stdin).get('value'))"
kill $PF 2>/dev/null
# PASS: v1.13.0 (pre-change the same path reads v1.12.2). HTML/JSON error -> traceback = FAIL.
```

4.6 **Backups still work.**
- Now: `kubectl get backuptarget -n storage default -o jsonpath='{.status.available} {.status.lastSyncedAt}{"\n"}'` -> `true` and a timestamp after the push.
- Deferred (next morning 07:00-12:00 Europe/Berlin; first 1.13.0 backup is the
  23:00Z run on the window day): re-run the §2.4a command with
  `/tmp/lh-post-backup.txt`. PASS rc=0, FRESH == $ATTACHED, other=0; a 1.13.0
  backup regression leaves ~33 h-old backups -> STALE, rc=1.
  CONTROL: alertname LonghornBackupFailed not firing. Upstream fixed recurring-
  job pods reporting false success (#13587) in 1.13.0 — a NEW failure is signal,
  triage it, not upgrade breakage.

4.7 **Phase B result.**
```bash
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.status.state} {.status.robustness} {.status.currentImage}{"\n"}{end}' | sort | uniq -c
# PASS: exactly two lines:
#   <$ATTACHED> attached healthy docker.io/longhornio/longhorn-engine:v1.13.0
#   <$DETACHED> detached unknown docker.io/longhornio/longhorn-engine:v1.13.0
# FAILS on any attached line on v1.12.1/v1.12.2 (drain incomplete -> finish next slot) or any attached
# degraded/faulted/unknown. otbr-data left on v1.12.1 = a NAMED residual (record on F-3bc71aff).
kubectl get instancemanagers.longhorn.io -n storage -o custom-columns=IMG:.spec.image,ST:.status.currentState --no-headers | sort | uniq -c
# PASS (minutes after the last volume): 3 x instance-manager:v1.13.0 running, 0 x v1.12.1, 0 x v1.12.2
kubectl get engineimages.longhorn.io -n storage -o custom-columns=IMG:.spec.image,REF:.status.refCount --no-headers
# PASS: v1.12.1 and v1.12.2 refCount 0 (then GC'd). Non-zero = name the volumes.
```

4.8 **Share-managers (F-23a73fba) — observe, do not force.**
```bash
kubectl get pod -n storage -l longhorn.io/component=share-manager -o jsonpath='{range .items[*]}{.metadata.name} {.spec.containers[0].image}{"\n"}{end}'
# 2026-11-28: share-manager-nextcloud-config and share-manager-oc8-sessions, both :v1.12.1. Still :v1.12.1
# right after the window is NORMAL; a third line = an RWX volume was attached.
```
They are re-created only on the next remount; do NOT restart Nextcloud or oc8
for it. F-23a73fba closes when both print `:v1.13.0`.

## 5) Rollback

**No chart rollback after a successful upgrade** (downgrade prevention — this
cluster hit it on 2026-11-26 at 1.12.2 -> 1.12.1).

**Case 1 — pre-upgrade hook refused (upgrade never happened).**
`current-longhorn-version` still v1.12.2:
```bash
git revert --no-edit <sha-of-A2>    # restores version: "1.12.2"
git show --stat HEAD
git log -1 --format=%s
git push
kubectl get hr longhorn -n storage -o jsonpath='{.status.history[0].chartVersion} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # PASS: 1.12.2 True
```
Then confirm §2.2 and §2.5 match their baselines.

**Case 2 — upgraded, regression.** Forward-fix only; never revert the version
(it reproduces the 2026-11-26 failed-release + blocked-dependents state):
- Scrape lost / NetworkPolicies appeared: confirm `networkPolicies.restrictInternalTraffic: false`
  is still top-level in `spec.values`; if semantics changed, set
  `networkPolicies.metricsScrapeSources` (monitoring ns + Prometheus selector, from the
  chart values comment) in a separate commit after reading the rendered policy.
- CSI attach/provision failing under the new SA: collect
  `kubectl logs deploy/csi-attacher -n storage` and `kubectl describe deploy/csi-attacher -n storage`;
  track upstream; take 1.13.1 (patch, `max: patch` allows it — and it brings the R1 fix).
- Volumes faulted/data loss (last resort): restore affected attached volumes from
  the 23:00Z backups verified in §2.4a, otbr-data from its 2026-10-29 backup (the
  §2.2a ruling) — `docs/sops/backup.md` restore section; Longhorn resources from
  SystemBackup `pre-1-13-0-<date>` via a `SystemRestore` CR (disaster recovery,
  not a downgrade; version-gated upstream).

**Phase B — partial or misbehaving drain.**
1. Patch the limit back to 0 (B4). In-flight upgrades finish; none start.
2. A volume misbehaving on v1.13.0 can be live-upgraded BACK to the **v1.12.2**
   engine (prefer it over v1.12.1: it carries the R1 fix) while that EngineImage
   is still deployed (refCount > 0) — Longhorn UI -> volume -> Upgrade Engine,
   one volume at a time, attended. Once the old EngineImages GC this path is gone;
   that is why B4 runs before window end and 4.7 is read before declaring B done.
3. Confirm: rerun 4.4 and the 4.3 block.

## 6) Interference notes

- **Exclusive slot.** The manager roll takes the admission webhook (:9502) down
  per pod and fans out to 25 `dependsOn: storage/longhorn` Kustomizations (live
  2026-11-28). Any other plan's Flux-Ready gate in the slot reads false-red.
- **Auto-update Step 0 batch revert (F-35cbe783) — NEW, must be respected.** On
  2026-11-26 Step 0 reverted a longhorn bump that had nothing to do with the gate
  failure and Longhorn refused the downgrade. The window agent runs Step 0 first:
  (a) if Step 0's batch fails its gate in this window, do NOT start Phase A until
  the batch is fully settled and Flux is green again; (b) the A2 commit must never
  be included in any later auto-revert set — after a successful Phase A, a revert
  of A2 re-creates the failed-release/blocked-dependents state cluster-wide. Until
  `auto-update.py` excludes downgrade-refusing charts (F-35cbe783 action), the
  window agent must exclude it by hand.
- **Window choice.** HUMAN-GATED (one-way + capability_change + storage) and
  §2.0 R1-gated, so `window: null`. The old `sun-attended:2026-11-22` stamp was not
  run. Sunday-attended, exclusive, never 22:00-00:00 UTC, never `nightly`. Sensible
  sequencing: (1) engine drain to v1.12.2 now (separate change), (2) this plan
  retargeted to 1.13.1 once GA, (3) the Talos roll (`talos-linux-1.14.6`,
  depends_on this plan) a later Sunday with >= 2 green nightly backups between.
  `redis-fleet-8.10.3` holds `sun-attended:2026-11-29` and conflicts with this plan.
- **Prometheus is shared instrument.** §2.5/§2.8/§4.3 read it.
  `kube-prometheus-stack-93.3.0` (draft) is in `conflicts_with`; if it ever lands
  the same day, re-measure §2.5 after it.
- **etcd (F-8bfd22b9).** 24h elections down to 14 (2026-11-28) from 43 (11-16);
  the 1h gate passed at measurement. Still a hard start gate and Phase B abort.
- **Detached-volume actions.** Any otbr plan (scales 0 -> 1) attaches otbr-data:
  fine BEFORE the window (the premise then fails on empty -> re-measure, ruling
  dropped), not DURING. A new detached volume fails the premise -> re-measure +
  re-rule. If `icloud-docker-andrea-session` detaches again it needs a new ruling.
- **Off-site restic (ns `backup`).** Mounts only `backup-src-1..5` (SMB, ro,
  Retain); no Longhorn volume. `backup-src-1` is the share holding the
  BackupTarget, so a concurrent restic read may catch a half-written §2.6
  SystemBackup (harmless, next night catches it).
- **Storage safety.** No PVC/PV is created or deleted. No CIFS StorageClass is
  touched; the BackupTarget (CIFS) is only written by §2.6. The `mealie` restart
  in 4.4 is the only deliberate app restart. Any delete of `backup-src-*` (whole-
  share, no subdir) is forbidden by storage-safety rule 1; this plan never touches them.
- **Not in this plan (deliberate):** adopting `restrictInternalTraffic`/
  `metricsScrapeSources`; `csi.allowControllerSecretAccess`; age-based retention;
  un-nesting the inert `longhorn:` values block.

**Repo corrections / recommendations found while re-planning** (not made here —
the planner writes only this plan):
1. **Recommend a separate CR-only change now: drain engines v1.12.1 -> v1.12.2**
   (same 0 -> 1 -> 0 limit mechanism as B2-B4, attended). The 1.12.2 manager and
   engine image are already live; 77 volumes still run the v1.12.1 engine without
   the R1 fix. It also clears F-3bc71aff/F-21e6a381 without a one-way step. It is
   not in this plan because it is valuable whether or not 1.13.x ever runs.
2. `auto-update.py` batch revert must exclude downgrade-refusing charts (longhorn)
   — F-35cbe783.
3. `docs/sops/longhorn.md` "Longhorn Version Upgrade via Flux" still says
   `deployment/longhorn-manager` (it is a DaemonSet), omits downgrade prevention
   and the separate engine-drain step, and says 36 dependents (live 25).
4. The `*longhorn*` `max: patch` rule let 1.12.2 land while engines stay on the
   old line (limit 0 by design) — a patch auto-apply moves the manager but not the
   data path. Worth a note in the policy reason / SOP.
5. F-4125346e's title still reads "1.12.1 -> 1.13.0".
