---
plan_id: redis-fleet-8.12.2
component: immich-redis                 # coverage key of the redis image-fleet group (same convention as redis-fleet-8.12.0 / 8.12.1)
also_covers: [redis, superset-redis-official, affine-redis, tube-archivist-redis, paperless-redis, sure-redis, nextcloud-redis]
                                        # NOT open-webui: its redis row is owned by open-webui-0.14.0 (same file, same line, one commit there).
                                        # Leg 9 below covers it ONLY when that plan is not going to (section 1.5).
supersedes: null                        # redis-fleet-8.12.1 EXECUTED 2026-12-12 (retired in 5977fefab); this plan carries its gates, not its id
pr: 675                                 # Renovate "update redis to v8.12.2": ONE PR editing all NINE redis files. Do NOT merge it (section 1.4)
kind: image
current: "redis:8.12.0-alpine on databases/redis, databases/superset-redis-official, download/tube-archivist-redis, office/affine-redis, office/paperless-redis, ai/open-webui-redis; redis:8.12.1-alpine on media/immich-redis, office/sure-redis, office/nextcloud-redis (measured live 2026-12-12)"
target: "redis:8.12.2-alpine on all nine (Docker Hub index digest sha256:7c001f908c1ff6b7cb87fabf75dce17abea4de0f4a4a1e26d94a43a7c2a4ddb2, amd64 manifest sha256:784c64a831a6005c2f37c2a3442beb9713360aa91f4c8c89e85af2a0e8428c1d, tag pushed 2026-12-11T03:05Z, measured 2026-12-12, re-verified in section 2 b)"
update_type: patch
risk: medium                            # every leg alone is low (same minor, same on-disk format: RDB_VERSION 17 in 8.12.0, 8.12.1 and 8.12.2,
                                        # read from src/rdb.h at each tag). Medium for breadth: nine shared broker/session stores in one slot,
                                        # two of them DURABLE (databases/redis AOF, tube-archivist-redis RDB), the silent Sure-schedule trap
                                        # (1.3) and the Nextcloud sign-out. All drain-gated, one commit per leg.
est_duration_min: 85                    # pre-checks 10 . 8 legs x ~6 (pre-commit hook ~3 min per commit + roll + gate) = 48 . conditional leg 9 +6 .
                                        # sure-worker restart 3 . waits the gates absorb (nextcloud-cron <= 5, immich/affine <= 3) . controls 5.
                                        # Fits a 90-min attended slot ONLY alone; a sun-attended slot (200) or a NOW run is the comfortable fit.
needs_reboot: false
touches:
  namespaces: [databases, download, media, office, ai]
  resources:
    - helmrelease/redis                         # databases - app-template 5.3.0, AOF on pvc/redis-data (DURABLE, Recreate)
    - deployment/redis
    - pvc/redis-data                            # remounted by the Recreate pod, AOF re-loaded; never deleted or modified by a step
    - deployment/superset-redis-official        # databases - plain manifest (superset Kustomization), requirepass, RollingUpdate
    - helmrelease/affine-redis                  # office - app-template, non-persistent BullMQ store (db 4)
    - deployment/affine-redis
    - helmrelease/tube-archivist-redis          # download - app-template, image-default RDB on pvc/tube-archivist-redis-data (DURABLE, Recreate)
    - deployment/tube-archivist-redis
    - pvc/tube-archivist-redis-data             # remounted, dump.rdb re-loaded; never deleted or modified by a step
    - helmrelease/immich-redis                  # media - app-template, non-persistent BullMQ store
    - deployment/immich-redis
    - deployment/paperless-redis                # office - plain manifest (paperless-ngx Kustomization), requirepass, celery broker
    - helmrelease/sure-redis                    # office - app-template, non-persistent sidekiq store AND sidekiq-cron schedule
    - deployment/sure-redis
    - deployment/sure-worker                    # ROLLOUT RESTART after the leg-7 swap (1.3); maxSurge 0
    - deployment/nextcloud-redis                # office - plain manifest (nextcloud Kustomization), requirepass wrapper, Recreate
    - secret/nextcloud-config                   # read-only reference (redis-password item); never modified, never printed
    - helmrelease/open-webui                    # ai - CONDITIONAL leg 9 only: the bundled redis tag line; chart 18.5.0 and app v0.13.5 untouched
    - deployment/open-webui-redis               # ai - CONDITIONAL leg 9 only (RollingUpdate, no volume, no auth)
    # consumers that reconnect in-process and are NOT restarted (asserted unchanged by cons_diff in section 4):
    - deployment/superset-worker
    - deployment/superset-celerybeat
    - deployment/affine
    - deployment/tube-archivist
    - deployment/immich-server
    - deployment/paperless-ngx
    - deployment/sure-web
    - deployment/nextcloud
    - deployment/nextcloud-notify-push          # may restart itself on redis loss
    - cronjob/nextcloud-cron                    # the first */5 tick after the leg-8 swap is that leg's contents gate
    - statefulset/open-webui                    # leg 9 only; asserted unchanged
  shared: [monitoring]                  # section 4 reads Prometheus (kube_pod_status_ready + /api/v1/alerts), the window's instrument.
                                        # No gateway, DNS, CNI, storage-class or auth change; the two durable PVCs are only remounted by their own pod.
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): paperless-ngx-fleet-3.5.0, nocodb-2026.10.1, nextcloud-mcp-0.202.1, nextcloud-mcp-0.206.0, nextcloud-mcp-0.213.2, cilium-1.20.5, coredns-1.50.5, envoy-proxy-config-distroless-v1.40.0, envoy-proxy-config-distroless-v1.40.2
  # Same file / same consumers:
  - open-webui-0.14.0                   # draft - edits the SAME open-webui redis tag line in its own one-commit upgrade (1.5); never the same slot
  - pgvector-fleet-1.0.0                # draft - restarts affine/sure-web/sure-worker (legs 3 and 7 consumers) and the databases postgres
  - nextcloud-mcp-0.263.0               # draft - same (its own conflicts_with already names this plan)
  - bitnamilegacy-exit-nextcloud-db     # blocked - quiesces Nextcloud; never stack a session-store restart on a DB cutover
  # Platform serialisation (a roll of these confounds every reconnect gate in section 4):
  - helm-drift-detection                # vetted sat-attended:2026-12-19 - asserts Helm revisions identical; this plan upgrades up to six releases
  - flux-oci-chart-sources              # vetted sun-attended:2026-12-20 - re-points the app-template / open-webui chart sources of the same releases
  - flux-reconciler-impersonation       # blocked - changes WHO applies the HelmReleases/Kustomizations this plan relies on
  - flux-fleet-0.65.0                   # draft - rolls helm-/kustomize-controller, the appliers every leg's wait_img waits on
  - talos-linux-1.14.6                  # blocked - node reboots
  - etcd-timeouts-5000-500              # blocked - control-plane timing change under rolling Deployments
  - longhorn-1.13.0                     # draft - two Longhorn PVCs are remounted here; never stack on a storage upgrade
  - longhorn-priority-class-critical    # vetted sun-attended:2026-12-27 (exclusive) - re-prioritises Longhorn pods under the two durable PVCs
  # The window's instrument (section 4 reads Prometheus):
  - kube-prometheus-stack-94.7.1        # draft (exclusive) - the live kube-prometheus-stack plan; open Renovate #661/#678/#735 must not land in the same slot
exclusive: false
capability_change: false                # same behaviour for every consumer: a patch on the same minor, no new command used, no route, permission,
                                        # auth, persistence or config change. The only file edit is one image tag line per leg.
autonomy_override: human-gated          # nine shared stores incl. two durable ones; the Sure schedule gate and the Nextcloud sign-out need a human
                                        # reading the gate output (same restriction the executed redis-fleet-8.12.1 carried)
rollback_class: git-revert              # one commit per leg, reverted alone. Format-safe in both directions: the previous binaries (8.12.0 / 8.12.1)
                                        # read RDB v17 and the unchanged AOF manifest that 8.12.2 writes (1.2). No forward-only step exists.
backup_gate: "Completed Longhorn backup < 26h for pvc-77167e86-f960-4f51-8ec1-c79c82684b06 (pvc databases/redis-data) and tube-archivist-redis-data (runbooks/longhorn-backup-age.py --max-hours 26, exit 0; section 2 f), re-checked right before legs 1 and 4. Defence in depth only: the rollback is a revert, not a restore (1.2)."
finding_refs: [F-d2bb762b, F-8c50c463, F-d40c9c12, F-625d3a3f, F-c637a09a, F-3a75c9aa, F-2e326f86, F-3fcdca7b, F-e8a41b1b, F-e3f8b7d8, F-8792dba3, F-8f3e68e2]
                                        # the nine per-consumer "redis -> 8.12.2-alpine" version findings (redis, superset-redis-official, affine-redis,
                                        # tube-archivist-redis, immich-redis, paperless-redis, sure-redis, nextcloud-redis, open-webui; policy-cli finding
                                        # list --grep redis, 2026-12-12; F-e8a41b1b is shared with open-webui-0.14.0), the redis image security row
                                        # F-e3f8b7d8 (clears only when no consumer runs the old tag) and F-8792dba3 (lockstep scope, answered by
                                        # carrying the whole fleet here). F-8f3e68e2 ("redis-fleet-8.12.1 target stale, #675 proposes
                                        # 8.12.2") is answered by this plan and is stale (8.12.1 executed + retired 5977fefab): close it on
                                        # execution, or now as answered (section 6).
security_ref: F-e3f8b7d8                # detail lives in the DB only (docs/sops/vulnerability-disclosure.md); nothing about it is written here
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
window: "sun-attended:2027-01-10"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED); 85m needs sun; ALONE in the slot: nearly every open plan declares touches.shared monitoring, and a shared slot raises an INTERFERENCE warning (SOP maintenance-windows Test 3)
                                        # not sun-attended:2026-12-20 (flux-oci-chart-sources), not sun-attended:2026-12-27 (exclusive longhorn plan).
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md               # two Longhorn PVCs remounted, none deleted; no step deletes or edits a PVC/PV
  - docs/sops/longhorn-rwo-multi-attach.md    # the two durable members and the RWO consumers are Recreate / maxSurge 0 (premises)
  - docs/sops/paperless.md
  - docs/sops/immich.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-12"
premises:
  # Read-verb only (the runner refuses exec/curl/gh: the registry digest, the PR state, the drain and backup checks are section 2).
  # Each was measured 2026-12-12 and returned the expected value.
  - id: databases-images-current
    why: >-
      Legs 1 and 2 are anchored on 8.12.0-alpine (order redis, superset-redis-official). 8.12.2 means already done (drop that leg);
      anything else means Renovate #675 was merged or a hand edit moved it: re-plan.
    run: kubectl get deploy -n databases redis superset-redis-official -o jsonpath='{.items[*].spec.template.spec.containers[0].image}'
    expect_exact: redis:8.12.0-alpine redis:8.12.0-alpine
  - id: office-images-current
    why: >-
      Legs 3, 6, 7, 8 (order affine, nextcloud, paperless, sure). affine/paperless are on 8.12.0, nextcloud/sure on 8.12.1 since
      redis-fleet-8.12.1 executed today. The leg seds are anchored on exactly these values.
    run: kubectl get deploy -n office affine-redis nextcloud-redis paperless-redis sure-redis -o jsonpath='{.items[*].spec.template.spec.containers[0].image}'
    expect_exact: redis:8.12.0-alpine redis:8.12.1-alpine redis:8.12.0-alpine redis:8.12.1-alpine
  - id: immich-redis-image-current
    why: Leg 5 is anchored on 8.12.1-alpine (redis-fleet-8.12.1 leg 1, 61aa8b532).
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: redis:8.12.1-alpine
  - id: tube-archivist-redis-image-current
    why: Leg 4 is anchored on 8.12.0-alpine.
    run: kubectl get deploy -n download tube-archivist-redis -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: redis:8.12.0-alpine
  - id: open-webui-redis-image-known
    why: >-
      Leg 9 is conditional (1.5). 8.12.0 = still to do (by open-webui-0.14.0 or by leg 9); 8.12.2 = open-webui-0.14.0 already carried it.
      Anything else is an unplanned move: re-plan leg 9.
    run: kubectl get deploy -n ai open-webui-redis -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: '^redis:8\.12\.[02]-alpine$'
  - id: databases-redis-is-aof-on-pvc
    why: >-
      databases/redis is DURABLE (AOF on pvc redis-data). The backup gate, the leg-1 sentinel gate and the revert-only rollback rest on
      this exact command line. A change means re-read 1.2 and section 5.
    run: kubectl get deploy -n databases redis -o jsonpath='{.spec.template.spec.containers[0].command}{" claim="}{.spec.template.spec.volumes[?(@.persistentVolumeClaim)].persistentVolumeClaim.claimName}'
    expect_exact: '["redis-server","--appendonly","yes","--save",""] claim=redis-data'
  - id: databases-redis-volume-name
    why: The backup gate checks the PV name behind pvc databases/redis-data. A different name means the volume was re-created and the gate would read the wrong volume.
    run: kubectl get pvc -n databases redis-data -o jsonpath='{.spec.volumeName}'
    expect_exact: pvc-77167e86-f960-4f51-8ec1-c79c82684b06
  - id: tube-archivist-redis-default-config-on-pvc
    why: >-
      tube-archivist-redis is the second DURABLE member: image-default config (RDB save points, no command override) with /data on
      pvc tube-archivist-redis-data. The literal prefix keeps the output non-empty.
    run: kubectl get deploy -n download tube-archivist-redis -o jsonpath='{"cmd="}{.spec.template.spec.containers[0].command}{" claim="}{.spec.template.spec.volumes[?(@.persistentVolumeClaim)].persistentVolumeClaim.claimName}'
    expect_exact: cmd= claim=tube-archivist-redis-data
  - id: superset-redis-non-persistent
    why: Leg 2 needs no backup only because this broker writes nothing (--save "" --appendonly no, no volume).
    run: kubectl get deploy -n databases superset-redis-official -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no","--requirepass","$(REDIS_PASSWORD)"] vols='
  - id: immich-redis-non-persistent
    why: Same, for immich-redis (leg 5).
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: affine-redis-non-persistent
    why: Same, for affine-redis (leg 3); its repeating jobs are re-seeded by the app's own in-process cron.
    run: kubectl get deploy -n office affine-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: paperless-redis-non-persistent
    why: Same, for the paperless celery broker (leg 6).
    run: kubectl get deploy -n office paperless-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no","--requirepass","$(REDIS_PASSWORD)"] vols='
  - id: sure-redis-non-persistent
    why: The leg-7 worker restart is required precisely because this redis loses everything, including the sidekiq-cron schedule (1.3).
    run: kubectl get deploy -n office sure-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: nextcloud-redis-requirepass-wrapper
    why: Leg 8 relies on the sh wrapper (refuses an empty password, then exec redis-server --requirepass) and on the NOAUTH control.
    run: kubectl get deploy -n office nextcloud-redis -o jsonpath='{.spec.template.spec.containers[0].command}'
    expect_contains: 'exec redis-server --save'
  - id: office-members-recreate
    why: >-
      Recreate guarantees the old server is gone before the new one starts, so no consumer splits across two servers (v_floor asserts
      exactly one pod). Order affine, nextcloud, paperless, sure.
    run: kubectl get deploy -n office affine-redis nextcloud-redis paperless-redis sure-redis -o jsonpath='{.items[*].spec.strategy.type}'
    expect_exact: Recreate Recreate Recreate Recreate
  - id: databases-redis-recreate
    why: A durable member on an RWO Longhorn volume MUST be Recreate (a RollingUpdate would run two servers on one volume or block on Multi-Attach).
    run: kubectl get deploy -n databases redis -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: tube-archivist-redis-recreate
    why: Same, for tube-archivist-redis.
    run: kubectl get deploy -n download tube-archivist-redis -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: immich-redis-recreate
    why: Same reasoning as the office members (single server during the swap).
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: superset-redis-rolling-update
    why: >-
      superset-redis-official is RollingUpdate: leg 2 briefly runs two servers; harmless for a non-persistent broker, and v_floor waits
      for exactly one. Pinned so a drift in either direction is noticed.
    run: kubectl get deploy -n databases superset-redis-official -o jsonpath='{.spec.strategy.type}'
    expect_exact: RollingUpdate
  - id: sure-worker-surge-zero
    why: Leg 7 restarts sure-worker once; maxSurge 0 means two Sidekiq processes never load the cron schedule against one redis.
    run: kubectl get deploy -n office sure-worker -o jsonpath='{.spec.strategy.rollingUpdate.maxSurge}'
    expect_exact: "0"
  - id: manifest-pins-8-12-0
    why: >-
      Legs 1-4, 6 and 9 rewrite exactly one line ending in 8.12.0-alpine per file (the open-webui comment line ends in "is", not counted).
      0 = that leg's commit would be empty; 2 = a second pin the sed would also rewrite.
    run: grep -c "8\.12\.0-alpine$" kubernetes/apps/databases/redis/app/helmrelease.yaml kubernetes/apps/databases/superset/app/redis-deployment.yaml kubernetes/apps/download/tube-archivist/app/redis-helmrelease.yaml kubernetes/apps/office/affine/app/redis-helmrelease.yaml kubernetes/apps/office/paperless-ngx/app/redis-deployment.yaml kubernetes/apps/ai/open-webui/app/helmrelease.yaml
    expect_matches: '(?s)^(?:\S+:1\n?){6}$'
  - id: manifest-pins-8-12-1
    why: Legs 5, 7 and 8 rewrite exactly one line ending in 8.12.1-alpine per file.
    run: grep -c "8\.12\.1-alpine$" kubernetes/apps/media/immich/app/redis-helmrelease.yaml kubernetes/apps/office/sure/app/redis-helmrelease.yaml kubernetes/apps/office/nextcloud/app/redis-deployment.yaml
    expect_matches: '(?s)^(?:\S+:1\n?){3}$'
  - id: tube-archivist-redis-backed-up
    why: A Longhorn backup of the RDB volume exists. Freshness (< 26 h) is asserted in section 2 f.
    run: kubectl get backups.longhorn.io -n storage -o jsonpath='{.items[?(@.status.volumeName=="tube-archivist-redis-data")].status.state}'
    expect_contains: Completed
  - id: databases-redis-backed-up
    why: Same, for the AOF volume behind pvc databases/redis-data.
    run: kubectl get backups.longhorn.io -n storage -o jsonpath='{.items[?(@.status.volumeName=="pvc-77167e86-f960-4f51-8ec1-c79c82684b06")].status.state}'
    expect_contains: Completed
---

# redis-fleet-8.12.2: all nine redis:*-alpine consumers to 8.12.2-alpine (one commit per leg)

## 1. Summary & why held

### 1.1 What moves

Nine Docker Hub `redis` instances move to `8.12.2-alpine`, one commit per leg, in ascending blast radius. Live state measured 2026-12-12
(`kubectl get deploy -A`, `redis-cli` in each pod):

| Leg | Instance | Now | Persistence | Holds (2026-12-12) | Consumers | Restart cost |
|---|---|---|---|---|---|---|
| 1 | databases/redis | 8.12.0 | **AOF on PVC** (`--appendonly yes --save ""`) | 0 keys, 1 client | none | none; canary for the persisted-load path |
| 2 | databases/superset-redis-official | 8.12.0 | none, `requirepass`, RollingUpdate | celery broker + results, 1444 keys, 16 clients | superset-worker, superset-celerybeat | in-flight results lost; drain-gated |
| 3 | office/affine-redis | 8.12.0 | none | BullMQ db 4 (30 keys, 8 `bzpopmin` workers) | affine | queued jobs dropped; re-seeded by in-process cron |
| 4 | download/tube-archivist-redis | 8.12.0 | **RDB on PVC** (image defaults, `save 3600 1 300 100 60 10000`, dump magic `REDIS0017`) | celery broker + durable `ta:cookie`, 40 keys | tube-archivist | none if dump.rdb reloads |
| 5 | media/immich-redis | 8.12.1 | none | BullMQ, 40 keys, 19 workers, 83 clients | immich-server | queued/active jobs dropped; drain-gated |
| 6 | office/paperless-redis | 8.12.0 | none, `requirepass` | celery broker, 13 keys, 15 clients | paperless-ngx | an in-flight consume task is lost; drain-gated |
| 7 | office/sure-redis | 8.12.1 | none | sidekiq queues + **cron schedule (17)**, 138 keys | sure-worker, sure-web | **schedule lost until sure-worker restarts** (1.3) |
| 8 | office/nextcloud-redis | 8.12.1 | none, `requirepass` wrapper | sessions, locks, cache, 126 keys | nextcloud, notify-push, nextcloud-cron | **every user signed out** (accepted, SD-11) |
| 9 | ai/open-webui-redis (bundled, CONDITIONAL) | 8.12.0 | none (image defaults on container fs) | websocket pub/sub, 6 keys, 11 clients, 2 subscribers | open-webui-0 | brief pub/sub gap; app NOT rolled |

`oc8-redis` (`redis:7-alpine`, its own finding), `penpot-cache` (valkey) and `redisinsight` are out of scope.

### 1.2 Upstream evidence (8.12.0 / 8.12.1 -> 8.12.2)

- Release `8.12.2`, published 2026-12-08 (GitHub release `redis/redis` 8.12.2); Docker Hub `8.12.2-alpine` last pushed 2026-12-11T03:05Z
  (an image re-push after the release; the index digest moved since the open-webui-0.14.0 plan measured it on 2026-12-09, see section 6).
- Upstream marks the release update urgency SECURITY. Its four fixes are listed in the upstream release notes; what they mean for the
  instances we run is recorded on the finding (`security_ref: F-e3f8b7d8`) and is deliberately not repeated here.
- Compare `8.12.1...8.12.2` (GitHub compare API, 2026-12-12): 5 commits, 16 files (the four fixes, `src/version.h`, tests).
  **No change to `src/rdb.c`, `src/rdb.h` or `src/aof.c`.**
- On-disk format: `#define RDB_VERSION 17` at tags 8.12.0, 8.12.1 and 8.12.2 (read from `src/rdb.h` at each tag, 2026-12-12). The live
  tube-archivist dump already reads `REDIS0017` (written by 8.12.0). The one persistence-adjacent change is in `src/sds.c` (`sdsneedsrepr`
  now also escapes a single quote), exercised by a new test for an AOF `appendfilename` that CONTAINS a single quote; ours is the default
  `appendonly.aof` (`config get appendfilename`, measured), so the manifest the new server writes is byte-for-byte the same shape the old
  server reads. Conclusion: no forward-only step exists in either direction, and the 8.12.0 / 8.12.1 binary a revert brings back loads
  what 8.12.2 wrote. This is why the rollback is a plain revert (section 5) and why `upgrade.remediation.retries` stays at 3 (contrast
  redis-fleet-8.12.0, which had to zero it because 8.10 could not read RDB v17; application-update SOP step 2 is not needed here).
- Breaking changes, changed defaults (`save`, `appendonly`, `requirepass`), removed commands: none listed and none in the diff.

### 1.3 The trap: Sure's cron schedule (carried from redis-fleet-8.12.1, which executed it green today)

`sure-redis` is non-persistent. Sure's recurring jobs (bank sync, market data, cleanups) live ONLY in `cron_jobs:default` there
(`SCARD` = 17, measured 2026-12-12) and are written ONLY at Sidekiq startup (sidekiq-cron loads them in the `on(:startup)` hook). A
redis swap under a running `sure-worker` leaves a healthy worker with an EMPTY schedule: no error, no alert, every probe green. Leg 7
restarts `sure-worker` once, after the new redis is the single Running pod, and the gate asserts `SCARD cron_jobs:default` returns to
the pre-swap count. The set name is `cron_jobs:default`, NOT `cron_jobs` (the bare key is 0 and would pass against anything).

### 1.4 Why held, and the trap in Renovate #675

`coverage.py --json` (2026-12-12) puts all nine in the PLAN lane: immich-redis, sure-redis and nextcloud-redis by their own deny rules
(dropped queued jobs, the Sure schedule, the sign-out), and the six others **by lockstep** ("immich-redis is PLAN on the SAME image redis
at the same target"), i.e. Step 0 will NOT apply any of them by itself. This is not a false positive: Step 0 cannot drain-gate, and
two members are durable.

**Do not merge Renovate #675** (open, all checks green, nine files). It edits all nine in one commit, so Flux would roll nine stores at
once with no drain gate, no backup check and no Sure worker restart: a silently empty Sure schedule is the likely result. This is how
8.12.0 landed (Renovate #590). When these legs are pushed, the PR conflicts file by file and Renovate rebases it down to whatever is
left (nothing, or the open-webui file if leg 9 is skipped), then closes it.

### 1.5 The open-webui bundled redis (leg 9 is conditional)

`open-webui-0.14.0` (draft, security-driven, medium risk) lands the app image, the chart major AND this redis tag line in ONE commit
and asserts `redis:8.12.0-alpine` as a premise. Two plans editing one line would make whichever runs second fail its premises. Rule:

- live `open-webui-redis` already reads 8.12.2 -> leg 9 is DONE (open-webui-0.14.0 carried it); record it.
- `open-webui-0.14.0` is still an open plan WITH a `window:` stamp -> leg 9 is SKIPPED; that plan owns the line. Record it.
- `open-webui-0.14.0` has no `window:` (still unscheduled), or is `superseded`/`blocked`/gone -> leg 9 RUNS here, so the fleet does not
  wait on an unrelated app major. Then open-webui-0.14.0's premise `redis-image-current` will fail on its next run; report that in the
  execution record so its 3.3 redis `-e` is dropped (its own premise text already prescribes exactly that).

Section 2 g prints which branch applies. Either way, all nine consumers are accounted for.

## 2. Pre-checks

Run in one zsh shell in the repo root: `cd /Volumes/MacOffload/code/cberg-home-nextgen && eval "$(mise env -s zsh 2>/dev/null)"`.
Each block prints something that can FAIL; read it, do not skim. Scratch files go to `/tmp/redis-fleet8122-*`; a NEW window starts with
`rm -f /tmp/redis-fleet8122-*`.

**a. Premises.**
```bash
.venv/bin/python3 runbooks/plan-premises.py redis-fleet-8.12.2 --require-premises
```
PASS: every premise PASS, no `REFUSED`. A member already on 8.12.2 fails its premise: drop THAT leg (record it), keep the rest.

**b. The registry still serves the tag and the bytes this plan was written against.**
```bash
curl -s https://hub.docker.com/v2/repositories/library/redis/tags/8.12.2-alpine | python3 -c '
import sys, json
d = json.load(sys.stdin)
amd = [i["digest"] for i in d.get("images", []) if i.get("architecture") == "amd64"]
print("index", d.get("digest"), "amd64", amd, "last_updated", d.get("last_updated"))
ok = amd == ["sha256:784c64a831a6005c2f37c2a3442beb9713360aa91f4c8c89e85af2a0e8428c1d"]
print("DIGEST_MATCH" if ok else "STOP_DIGEST_CHANGED_OR_TAG_MISSING"); sys.exit(0 if ok else 1)'
for t in 8.12.3-alpine 8.14.0-alpine; do curl -s -o /dev/null -w "$t -> %{http_code}\n" https://hub.docker.com/v2/repositories/library/redis/tags/$t; done
```
PASS: `DIGEST_MATCH`; both newer tags `404` (measured 2026-12-12). FAIL: `STOP_DIGEST_CHANGED_OR_TAG_MISSING` (a missing tag has no
`images`, so `amd` is `[]` and it fails closed). A Hub re-push of the same release (newer `last_updated`, same `8.12.2`) is benign:
record the new amd64 digest in the window notes and continue; the leg floors prove `redis_version:8.12.2` from the server itself. A newer
tag answering `200` means refresh this plan before running it.

**c. Renovate #675 still OPEN, files clean.**
```bash
gh pr view 675 --json state,mergeable --jq '.state+" "+.mergeable'
git status --short -- kubernetes/apps/databases/redis/app/helmrelease.yaml kubernetes/apps/databases/superset/app/redis-deployment.yaml kubernetes/apps/download/tube-archivist/app/redis-helmrelease.yaml kubernetes/apps/office/affine/app/redis-helmrelease.yaml kubernetes/apps/office/paperless-ngx/app/redis-deployment.yaml kubernetes/apps/media/immich/app/redis-helmrelease.yaml kubernetes/apps/office/sure/app/redis-helmrelease.yaml kubernetes/apps/office/nextcloud/app/redis-deployment.yaml kubernetes/apps/ai/open-webui/app/helmrelease.yaml
```
PASS: `OPEN ...` and no `git status` output. A dirty file is "not mine to commit": STOP that leg. `MERGED` = all nine rolled un-gated:
skip to section 4, run every gate against 8.12.2 (above all the leg-7 Sure schedule gate, restarting sure-worker first) and record what was lost.

**d. Flux sane and quiet.**
```bash
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
```
PASS: header only (or rows you have explained and that are not in the five namespaces).

**e. Baselines (record everything; section 4 compares). Brackets = 2026-12-12 values.**
```bash
kx() { local ns=$1 d=$2; shift 2; kubectl exec -n "$ns" deploy/"$d" -- "$@"; }
for x in databases/redis databases/superset-redis-official office/affine-redis download/tube-archivist-redis media/immich-redis \
         office/paperless-redis office/sure-redis office/nextcloud-redis ai/open-webui-redis; do
  echo "## $x $(kx ${x%/*} ${x#*/} sh -c 'redis-cli info server | grep ^redis_version; redis-cli info clients | grep ^connected_clients; redis-cli dbsize' | tr '\r\n' '  ')"
done | tee /tmp/redis-fleet8122-baseline
#   [redis 8.12.0 1/0 . superset 8.12.0 16/1444 . affine 8.12.0 14/0 (keys in db 4) . tube-archivist 8.12.0 8/40 . immich 8.12.1 83/40 .
#    paperless 8.12.0 15/13 . sure 8.12.1 11/138 . nextcloud 8.12.1 12/126 . open-webui-redis 8.12.0 12/6]
kx office sure-redis sh -c 'echo "cron_jobs:default=$(redis-cli scard cron_jobs:default)"' | tr -d '\r' | tee /tmp/redis-fleet8122-sure-cron-baseline   # [17]
kx download tube-archivist-redis sh -c 'echo "ta_cookie=$(redis-cli exists ta:cookie) dbsize=$(redis-cli dbsize)"; head -c 9 /data/dump.rdb; echo' | tr -d '\r'   # [ta_cookie=1 dbsize=40, REDIS0017]
kx databases redis sh -c 'redis-cli info persistence | grep -E "^(aof_enabled|loading|aof_last_write_status|aof_last_bgrewrite_status):"; redis-cli config get appendfilename | tail -1' | tr -d '\r'
#   [aof_enabled:1 loading:0 aof_last_write_status:ok aof_last_bgrewrite_status:ok, appendonly.aof]
kx office nextcloud-redis sh -c 'env -u REDISCLI_AUTH redis-cli ping; redis-cli ping' | tr -d '\r'                                   # [NOAUTH Authentication required. / PONG]
cons_snap() {   # one line per consumer pod: ns/pod restartCounts startTime. sure-worker is excluded (restarted on purpose in leg 7).
  kubectl get pods -n databases -o json > /tmp/redis-fleet8122-p1; kubectl get pods -n office -o json > /tmp/redis-fleet8122-p2
  kubectl get pods -n media -o json > /tmp/redis-fleet8122-p3; kubectl get pods -n download -o json > /tmp/redis-fleet8122-p4; kubectl get pods -n ai -o json > /tmp/redis-fleet8122-p5
  python3 -c '
import sys, json
want = ("superset-worker-", "superset-celerybeat-", "affine-", "tube-archivist-", "immich-server-", "paperless-ngx-", "sure-web-", "nextcloud-", "open-webui-0")
for f in sys.argv[1:]:
    for p in json.load(open(f))["items"]:
        n = p["metadata"]["name"]
        if p["status"].get("phase") != "Running" or "redis" in n or "-pg" in n or "cron" in n: continue
        if n.startswith(want) and not n.startswith(("nextcloud-mcp", "affine-migration", "nextcloud-mariadb", "nextcloud-metrics", "nextcloud-whiteboard", "tube-archivist-elasticsearch")):
            print(p["metadata"]["namespace"] + "/" + n, [c["restartCount"] for c in p["status"].get("containerStatuses", [])], p["status"].get("startTime"))
' /tmp/redis-fleet8122-p1 /tmp/redis-fleet8122-p2 /tmp/redis-fleet8122-p3 /tmp/redis-fleet8122-p4 /tmp/redis-fleet8122-p5 | sort
}
cons_snap | tee /tmp/redis-fleet8122-consumers-before; wc -l < /tmp/redis-fleet8122-consumers-before
```
PASS: every `redis_version` reads the section 1.1 "Now" value (the server, not the tag: `rollout status` can green-light an old generation);
`cron_jobs:default=` positive (17); `ta_cookie=1` and magic `REDIS0017`; AOF lines as bracketed; NOAUTH then PONG; the consumer baseline has
**at least 10 lines** (one per consumer Deployment/StatefulSet listed in `touches`, minus sure-worker; measured 2026-12-12: exactly 10 —
open-webui-0, superset-worker, superset-celerybeat, tube-archivist, immich-server, affine, nextcloud, nextcloud-notify-push, paperless-ngx,
sure-web). The name-prefix match also catches four NON-redis-consumer pods, excluded by name so an unrelated restart (e.g. a descheduler
eviction) does not read `CONSUMERS_CHANGED`: `nextcloud-mariadb`, `nextcloud-metrics`, `nextcloud-whiteboard`, `tube-archivist-elasticsearch`
(without the exclusion the baseline read 14 lines). Dry-tested 2026-12-12 on the live pod JSON: a synthetic +1 restart of
`nextcloud-mariadb-0` leaves the snapshot unchanged (it changed under the old filter); a +1 restart of `paperless-ngx` still changes it. FAIL: a version mismatch (premise
drift), `cron_jobs:default=0` (the schedule is already empty: `kubectl rollout restart deploy/sure-worker -n office` and re-baseline before
leg 7, else its gate passes trivially), fewer than 10 consumer lines (an empty baseline would make the "not restarted" check pass unchecked).

**f. Backups of the two durable members fresh (the plan's `backup_gate`).**
```bash
.venv/bin/python3 runbooks/longhorn-backup-age.py --max-hours 26 pvc-77167e86-f960-4f51-8ec1-c79c82684b06 tube-archivist-redis-data; echo "rc=$?"
```
PASS: two `FRESH` lines, `rc=0` (measured 2026-12-12: both 16.8 h via backup-cr). FAIL: a `STALE` line or `rc=1` (STOP legs 1 and 4;
the other legs may run), `ERROR: no Longhorn volume named ...` with `rc=2` (negative control measured 2026-12-12 with a bogus name). Daily
source: CronJob `storage/daily-backup-all-volumes` (23:00 UTC).

**g. Leg-9 branch (1.5).**
```bash
python3 -c '
import re, yaml, os, subprocess
live = subprocess.run(["kubectl","get","deploy","-n","ai","open-webui-redis","-o","jsonpath={.spec.template.spec.containers[0].image}"],capture_output=True,text=True).stdout.strip()
p = "runbooks/maintenance/plans/open-webui-0.14.0.md"
fm = yaml.safe_load(re.match(r"---\n(.*?)\n---", open(p).read(), re.S).group(1)) if os.path.exists(p) else {}
st, win = str(fm.get("status") or "gone"), fm.get("window")
print("live", live, "open-webui-0.14.0 status", st, "window", win)
if live == "redis:8.12.2-alpine": print("LEG9_DONE")
elif live != "redis:8.12.0-alpine": print("LEG9_STOP_UNEXPECTED_IMAGE")
elif st in ("gone", "superseded", "blocked", "executed") or not win: print("LEG9_RUN")
else: print("LEG9_SKIP_OWNED_BY_OPEN_WEBUI_0_14_0")'
```
Record the verdict. `LEG9_RUN` is the only one that lets leg 9 commit (the leg-9 block re-runs this check itself).

**h. Window state quiet.** No firing alert in the five namespaces other than Watchdog/InfoInhibitor; Prometheus actually answering.
```bash
P=$((20000 + RANDOM % 9999)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s http://127.0.0.1:$P/api/v1/targets | python3 -c 'import sys,json; t=json.load(sys.stdin)["data"]["activeTargets"]; u=sum(1 for x in t if x["health"]=="up"); print("targets_up", u); sys.exit(0 if u > 0 else 1)'
curl -s http://127.0.0.1:$P/api/v1/alerts | python3 -c '
import sys, json
a = [x for x in json.load(sys.stdin)["data"]["alerts"] if x["state"] == "firing" and x["labels"].get("alertname") not in ("Watchdog", "InfoInhibitor") and x["labels"].get("namespace") in ("databases", "download", "media", "office", "ai")]
print("FIRING_IN_SCOPE", sorted({(x["labels"]["alertname"], x["labels"].get("namespace")) for x in a}))
sys.exit(1 if a else 0)'
curl -s http://127.0.0.1:$P/api/v1/rules | NEED="ImmichRedisNotReady SupersetRedisDown SureRedisDown" python3 -c '
import sys, json, os
need = os.environ["NEED"].split()
r = {x["name"]: x for g in json.load(sys.stdin)["data"]["groups"] for x in g["rules"] if x.get("type") == "alerting"}
st = {n: (r[n]["health"], r[n]["state"]) if n in r else ("MISSING", "-") for n in need}
print("REDIS_RULES", st)
ok = all(v[0] == "ok" for v in st.values())
print("REDIS_RULES_LOADED" if ok else "REDIS_RULES_NOT_LOADED_STOP"); sys.exit(0 if ok else 1)'
kill $PF 2>/dev/null
flux get helmreleases -n monitoring kube-prometheus-stack
```
PASS: `targets_up` > 0, `FIRING_IN_SCOPE []` (measured 2026-12-12: `[]`; the cluster-scoped `EtcdLeaseRenewalErrorsHigh` was firing and is
known context, not in scope; record it), `REDIS_RULES_LOADED` with all three rules `('ok', 'inactive')` (measured 2026-12-12; negative
control the same day: with `SureRedisDown` replaced by a bogus name the read printed `'MISSING'` and `REDIS_RULES_NOT_LOADED_STOP`, rc=1 —
a rule Prometheus never loaded, e.g. a missing `release: kube-prometheus-stack` label, reads exactly like that), and `kube-prometheus-stack`
NOT upgraded in this window (open Renovate #661/#678/#735). A loaded rule is only a precondition: section 4 explains why these three
alerts are supplementary, not gating. A
firing alert in scope: attribute it before touching anything. Announce the Nextcloud sign-out (leg 8) before starting. Optional per
`application-update.md` step 1: one alertmanager silence per namespace (4 h TTL) plus `runbooks/update-marker.sh add redis-fleet <ns> 4 "redis 8.12.2"`;
the section 4 gates read `/api/v1/alerts`, which a silence does not change.

## 3. Steps (GitOps, one commit per leg, in this order)

Step 0 of the window runs first as always; it cannot move these nine (PLAN lane, 1.4). Do NOT `flux reconcile` by hand and do NOT merge
Renovate #675: the push webhook applies each leg. Each leg is ONE block: drain gate -> edit -> local commit -> drain gate AGAIN (after the
~3 min pre-commit hook and the rebase) -> push -> wait for the rolled pod. A leg's section 4 gate must PASS before the next leg starts.
The edits were dry-run on scratch copies of all nine real files with macOS BSD sed on 2026-12-12; each produced exactly the one-line diff
shown in its block and nothing else (every file has exactly one matching line, premises `manifest-pins-*`).

Shared helpers (paste once per shell; they define functions only and change nothing). They need `kx` and `cons_snap` from section 2 e.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
kx() { local ns=$1 d=$2; shift 2; kubectl exec -n "$ns" deploy/"$d" -- "$@"; }
bull_counts() {   # bull_counts <ns> <deploy> <db>: empty BullMQ queues have NO key, so sum the five states over every matching key
  kx $1 $2 sh -c 'db='"$3"'; for s in active wait paused prioritized delayed; do n=0; for k in $(redis-cli -n $db --scan --pattern "*:$s"); do t=$(redis-cli -n $db type $k); case $t in list) c=$(redis-cli -n $db llen $k);; zset) c=$(redis-cli -n $db zcard $k);; *) c=0;; esac; n=$((n+c)); done; printf "%s=%s " $s $n; done; echo' | tr -d '\r'
}
celery_depth() {  # celery_depth <ns> <deploy>: LLEN over EVERY celery* list key (kombu priority sub-queues are separate keys) + unacked
  kx $1 $2 sh -c 'n=0; for k in $(redis-cli --scan --pattern "celery*"); do [ "$(redis-cli type "$k")" = list ] && n=$((n+$(redis-cli llen "$k"))); done; echo "celery_total=$n unacked=$(redis-cli hlen unacked)"' | tr -d '\r'
}
inspect_empty() {  # inspect_empty <ns> <deploy> <container|-> <celery app args...>: the "- empty -" verdict of celery inspect active
  local ns=$1 d=$2 c=$3; shift 3
  if [ "$c" = - ]; then kubectl exec -n $ns deploy/$d -- sh -c "cd /app && celery $* inspect active 2>&1 | tail -5"
  else kubectl exec -n $ns deploy/$d -c $c -- celery "$@" inspect active 2>&1 | tail -5; fi | grep -q -- '- empty -'
}
drain_gate() {    # drain_gate <1-9>: prints what it read; returns 1 (WAIT) on anything non-zero, empty or unreadable
  local o bad=0 j c
  case $1 in
    1|9) o="no consumer state to drain (canary AOF store with 0 keys / ephemeral pub-sub)";;
    2) o=$(celery_depth databases superset-redis-official); [ "$o" = "celery_total=0 unacked=0" ] || bad=1
       inspect_empty databases superset-worker superset --app=superset.tasks.celery_app:app || { o="$o superset-inspect-active-NOT-empty"; bad=1; };;
    3) o=$(bull_counts office affine-redis 4); case "$o" in "active=0 wait=0 paused=0 prioritized=0 "*) ;; *) bad=1;; esac
       # delayed = scheduled nightly work, recorded not gated. CONTROL: the scan must SEE the queue keyspace (db4 has >= 10 keys; 30 on 2026-12-12)
       j=$(kx office affine-redis redis-cli -n 4 dbsize | tr -d ' \r'); o="$o db4_keys=$j"; [ "${j:-0}" -ge 10 ] || bad=1;;
    4) for c in active reserved scheduled; do
         kubectl exec -n download deploy/tube-archivist -- sh -c "cd /app && celery -A task inspect $c 2>&1 | tail -5" | grep -q -- '- empty -' || { o="$o ta-inspect-$c-NOT-empty"; bad=1; }
       done; o="tube-archivist inspect active/reserved/scheduled:${o:- all empty}";;
    5) o=$(bull_counts media immich-redis 0); case "$o" in "active=0 wait=0 paused=0 prioritized=0 delayed=0 "*) ;; *) bad=1;; esac
       j=$(kx media immich-redis sh -c 'redis-cli --scan --pattern "immich_bull:*:meta" | wc -l' | tr -d ' \r'); o="$o queues_seen=$j"; [ "${j:-0}" -ge 15 ] || bad=1;;   # 19 on 2026-12-12
    6) o=$(celery_depth office paperless-redis); [ "$o" = "celery_total=0 unacked=0" ] || bad=1
       j=$(kx office paperless-redis redis-cli zcard unacked_index | tr -d ' \r'); o="$o unacked_index=$j"; [ "$j" = 0 ] || bad=1
       inspect_empty office paperless-ngx paperless-ngx --app paperless || { o="$o paperless-inspect-active-NOT-empty"; bad=1; };;
    7) o=$(kx office sure-redis sh -c 'echo "schedule=$(redis-cli zcard schedule) retry=$(redis-cli zcard retry) dead=$(redis-cli zcard dead)"; for q in $(redis-cli smembers queues); do echo "queue:$q=$(redis-cli llen queue:$q)"; done; B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "processes=$(redis-cli scard processes) busy_total=$B"' | tr -d '\r')
       printf '%s\n' "$o" | grep -q '^schedule=0 retry=0 dead=0$' || bad=1
       printf '%s\n' "$o" | grep -Eq '^queue:[^=]*=[1-9]' && bad=1
       printf '%s\n' "$o" | grep -q 'busy_total=0$' || bad=1;;
    8) # the [o]/[a] bracket keeps the scanning shell's OWN cmdline (which contains this text) from matching itself
       o=$(kubectl exec -n office deploy/nextcloud -c nextcloud -- sh -c '[ -r /proc/self/cmdline ] || { echo NO_PROC_STOP; exit 0; }; n=0; for f in /proc/[0-9]*/cmdline; do tr "\0" " " < $f 2>/dev/null | grep -q "[o]cc " && n=$((n+1)); done; a=0; for f in /proc/[0-9]*/cmdline; do tr "\0" " " < $f 2>/dev/null | grep -q "[a]pache2" && a=$((a+1)); done; echo "occ_procs=$n apache2_procs=$a"' | tr -d '\r')
       case "$o" in "occ_procs=0 apache2_procs="[1-9]*) ;; *) bad=1;; esac      # CONTROL: the /proc scan must see apache2 at all (11 on 2026-12-05)
       j=$(kubectl get jobs -n office -o json | python3 -c 'import sys,json; print(sum(1 for x in json.load(sys.stdin)["items"] if x["metadata"]["name"].startswith("nextcloud") and x["status"].get("active")))')
       o="$o active_nextcloud_jobs=$j"; [ "$j" = 0 ] || bad=1;;
    *) echo "DRAIN_GATE_UNKNOWN_LEG"; return 1;;
  esac
  echo "drain_gate leg $1: $o"
  [ $bad = 0 ] && echo DRAIN_OK && return 0
  echo "DRAIN_WAIT (non-zero, empty or unreadable: nothing is pushed)"; return 1
}
wait_img() {      # wait_img <ns> <kind/name> <expected spec image>: spec must match FIRST, then rollout status
  local ns=$1 obj=$2 want=$3 i got
  for i in $(seq 1 30); do
    got=$(kubectl get -n $ns $obj -o jsonpath='{.spec.template.spec.containers[0].image}')
    if [ "$got" = "$want" ]; then kubectl rollout status -n $ns $obj --timeout=240s || { echo "ROLLOUT_FAILED $obj"; return 1; }; echo "ROLLED $obj"; return 0; fi
    sleep 10
  done
  echo "NOT_ROLLED $obj (spec=$got)"; return 1
}
v_floor() {       # v_floor <ns> <deploy> <version>: exactly ONE Running pod (Deployment's own selector) on redis:<version>-alpine AND the server reports <version>
  local ns=$1 d=$2 v=$3 sel i ok=0
  sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
  for i in $(seq 1 12); do   # RollingUpdate (superset, open-webui) can show the terminating old pod for a few seconds
    if kubectl get pod -n $ns -l "$sel" -o json | V=$v python3 -c '
import sys, json, os
ps = [p for p in json.load(sys.stdin)["items"] if p["status"].get("phase") == "Running" and not p["metadata"].get("deletionTimestamp")]
imgs = sorted({c["image"] for p in ps for c in p["status"].get("containerStatuses", [])})
print("PODS", len(ps), imgs)
sys.exit(0 if len(ps) == 1 and imgs == ["docker.io/library/redis:" + os.environ["V"] + "-alpine"] else 1)'; then ok=1; break; fi
    sleep 5
  done
  [ $ok = 1 ] || { echo "FLOOR_FAIL $ns/$d (not exactly one Running pod on redis:$v-alpine after 60 s)"; return 1; }
  kx $ns $d redis-cli info server | tr -d '\r' | grep -q "^redis_version:${v}\$" && echo "FLOOR_OK $ns/$d redis_version:$v" || { echo "FLOOR_FAIL $ns/$d (server version is not $v)"; return 1; }
}
v_rt() { kx $1 $2 sh -c 'redis-cli -n 15 set __plan_verify ok EX 60 >/dev/null; redis-cli -n 15 get __plan_verify; redis-cli -n 15 del __plan_verify >/dev/null' | tr -d '\r'; }
cons_diff() {     # consumers NOT restarted: CONSUMERS_UNCHANGED or CONSUMERS_CHANGED + diff. A missing/short baseline fails closed.
  [ "$(wc -l < /tmp/redis-fleet8122-consumers-before 2>/dev/null | tr -d ' ')" -ge 10 ] 2>/dev/null || { echo "CONSUMER_BASELINE_MISSING_STOP"; return 1; }
  cons_snap > /tmp/redis-fleet8122-consumers-after
  diff /tmp/redis-fleet8122-consumers-before /tmp/redis-fleet8122-consumers-after && echo CONSUMERS_UNCHANGED || { echo CONSUMERS_CHANGED; return 1; }
}
leg_edit() {      # leg_edit <from-version>: rewrites the ONE tag:/image: line of $FILE ending in <from>-alpine
  local f; f=$(printf '%s' "$1" | sed 's/\./\\./g')
  sed -i '' -e "s/^\([[:space:]]*tag:[[:space:]]*\)${f}-alpine\$/\18.12.2-alpine/" -e "s/^\([[:space:]]*image:[[:space:]]*redis:\)${f}-alpine\$/\18.12.2-alpine/" "$FILE"
  [ "$(git diff --numstat -- "$FILE" | awk '{print $1" "$2}')" = "1 1" ] || { echo "EDIT_NOT_ONE_LINE: git restore --source=HEAD --staged --worktree -- $FILE"; return 1; }
}
leg_commit() {    # needs FILE SUBJ LEG; LOCAL commit only. --only = HEAD + this one path (shared worktree)
  local msg; msg=$(mktemp /tmp/redis-fleet8122-leg$LEG.XXXXXX)
  printf '%s\n\n%s\n\n%s\n' "$SUBJ" "Plan redis-fleet-8.12.2, leg $LEG." "<the executing session's own attribution trailer lines>" > "$msg"
  git diff -- "$FILE"
  git commit --only "$FILE" -F "$msg" || { echo "COMMIT_FAILED: edit still UNCOMMITTED: git restore --source=HEAD --staged --worktree -- $FILE"; return 1; }
  [ "$(git log -1 --format=%s)" = "$SUBJ" ] || { echo "SUBJECT_MISMATCH - amend before push"; return 1; }
  git show --stat HEAD
}
leg_push() {      # needs LEG FILE; re-runs the drain gate AFTER the pre-commit hook and the rebase, right before the push
  # --autostash stashes OTHER sessions' dirty files in this shared worktree and re-applies them; on a conflicting pop, STOP and resolve by hand, never drop the stash.
  git pull --rebase --autostash -q origin main || { echo PULL_REBASE_FAILED; return 1; }
  drain_gate $LEG || { echo "WAIT: NOT pushed, commit stays LOCAL. Re-run: LEG=$LEG FILE=$FILE leg_push   (abandon: confirm git log -1 --format=%s is YOURS, then git reset --soft HEAD~1 && git restore --source=HEAD --staged --worktree -- $FILE)"; return 1; }
  git push -q origin main && date -u +%Y-%m-%dT%H:%M:%SZ > /tmp/redis-fleet8122-leg$LEG-pushed
}
leg_run() {       # leg_run <leg> <ns> <kind/name> <from-version> ; needs FILE SUBJ. Prints LEG<n>_APPLIED only at the very end.
  LEG=$1
  drain_gate $1 || { echo "LEG$1_NOT_APPLIED (drain)"; return 1; }
  [ -z "$(git status --porcelain -- "$FILE")" ] || { echo "LEG$1_NOT_APPLIED (file dirty: not mine)"; return 1; }
  leg_edit $4 && leg_commit && leg_push && wait_img $2 $3 redis:8.12.2-alpine && echo "LEG$1_APPLIED" || { echo "LEG$1_NOT_APPLIED_OR_NOT_ROLLED (read the line above; if only the push waited: LEG=$1 FILE=$FILE leg_push, then wait_img $2 $3 redis:8.12.2-alpine)"; return 1; }
}
```
After each `leg_commit` the helper itself compares `git log -1 --format=%s` with the leg's subject (two sessions committing in the same second
can swap message files; amend before push if it ever prints `SUBJECT_MISMATCH`).

### Leg 1: databases/redis (canary, AOF-durable, no consumers)

Re-run section 2 f first (`FRESH`, `rc=0`). A sentinel written BEFORE the swap and read back AFTER it proves the 8.12.2 server reloaded the AOF
the 8.12.0 server wrote; `0 keys` alone would pass against an empty, non-loaded server.
```bash
#   32c32
#   <               tag: 8.12.0-alpine
#   >               tag: 8.12.2-alpine
date -u +%s > /tmp/redis-fleet8122-aof-sentinel
kx databases redis redis-cli set __plan_sentinel_8122 "$(cat /tmp/redis-fleet8122-aof-sentinel)" | tr -d '\r'     # PASS: OK
[ "$(kx databases redis redis-cli get __plan_sentinel_8122 | tr -d '\r')" = "$(cat /tmp/redis-fleet8122-aof-sentinel)" ] && echo SENTINEL_WRITTEN || echo SENTINEL_WRITE_FAIL_STOP
[ "$(kx databases redis redis-cli get __plan_sentinel_8122_negative_control | tr -d '\r')" = "$(cat /tmp/redis-fleet8122-aof-sentinel)" ] && echo NEG_CONTROL_BROKEN_STOP || echo NEG_CONTROL_OK   # a missing key must NOT compare equal
FILE=kubernetes/apps/databases/redis/app/helmrelease.yaml
SUBJ="chore(redis): redis 8.12.0-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 1)"
leg_run 1 databases deploy/redis 8.12.0
```
Proceed to the leg-1 gate only on `SENTINEL_WRITTEN`, `NEG_CONTROL_OK` and `LEG1_APPLIED`.

### Leg 2: databases/superset-redis-official
```bash
#   37c37
#   <         image: redis:8.12.0-alpine
#   >         image: redis:8.12.2-alpine
FILE=kubernetes/apps/databases/superset/app/redis-deployment.yaml
SUBJ="chore(superset): redis 8.12.0-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 2)"
leg_run 2 databases deploy/superset-redis-official 8.12.0
```

### Leg 3: office/affine-redis
```bash
#   36c36
#   <               tag: 8.12.0-alpine
#   >               tag: 8.12.2-alpine
FILE=kubernetes/apps/office/affine/app/redis-helmrelease.yaml
SUBJ="chore(affine): redis 8.12.0-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 3)"
leg_run 3 office deploy/affine-redis 8.12.0
```

### Leg 4: download/tube-archivist-redis (RDB-durable)

Re-run section 2 f first. The sentinel is written and a foreground `SAVE` puts it into dump.rdb, so the post-swap read proves the 8.12.2
server loaded the file (the shutdown save of the old pod would also write it; `SAVE` removes the dependency on that).
```bash
#   39c39
#   <               tag: 8.12.0-alpine
#   >               tag: 8.12.2-alpine
date -u +%s > /tmp/redis-fleet8122-rdb-sentinel
kx download tube-archivist-redis sh -c 'redis-cli set __plan_sentinel_8122 '"$(cat /tmp/redis-fleet8122-rdb-sentinel)"'; redis-cli save; redis-cli info persistence | grep -E "^rdb_last_bgsave_status:|^rdb_changes_since_last_save:"; echo "ta_cookie=$(redis-cli exists ta:cookie) dbsize=$(redis-cli dbsize)"' | tr -d '\r' | tee /tmp/redis-fleet8122-ta-pre
#   PASS: OK / OK / rdb_last_bgsave_status:ok / rdb_changes_since_last_save:0 / ta_cookie=1 dbsize=<n>. Anything else: STOP leg 4.
grep -q '^rdb_changes_since_last_save:0$' /tmp/redis-fleet8122-ta-pre && grep -q '^ta_cookie=1 ' /tmp/redis-fleet8122-ta-pre && echo TA_PRE_OK || echo TA_PRE_FAIL_STOP
FILE=kubernetes/apps/download/tube-archivist/app/redis-helmrelease.yaml
SUBJ="chore(tube-archivist): redis 8.12.0-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 4)"
grep -q '^rdb_changes_since_last_save:0$' /tmp/redis-fleet8122-ta-pre && grep -q '^ta_cookie=1 ' /tmp/redis-fleet8122-ta-pre && leg_run 4 download deploy/tube-archivist-redis 8.12.0 || echo LEG4_NOT_APPLIED
```

### Leg 5: media/immich-redis
```bash
#   40c40
#   <               tag: 8.12.1-alpine
#   >               tag: 8.12.2-alpine
FILE=kubernetes/apps/media/immich/app/redis-helmrelease.yaml
SUBJ="chore(immich): redis 8.12.1-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 5)"
leg_run 5 media deploy/immich-redis 8.12.1
```

### Leg 6: office/paperless-redis
```bash
#   37c37
#   <         image: redis:8.12.0-alpine
#   >         image: redis:8.12.2-alpine
FILE=kubernetes/apps/office/paperless-ngx/app/redis-deployment.yaml
SUBJ="chore(paperless): redis 8.12.0-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 6)"
leg_run 6 office deploy/paperless-redis 8.12.0
```

### Leg 7: office/sure-redis, THEN restart sure-worker (1.3)

The busy check MUST be read before the swap (the process hashes are wiped by it). The worker restart runs only as the `then` branch, so a
refused/failed/WAIT chain never reaches it, and it first re-proves the new pod (`v_floor`). The `rollout restart` is the one imperative
step: there is no GitOps way to order a restart after another Deployment's rollout.
```bash
#   36c36
#   <               tag: 8.12.1-alpine
#   >               tag: 8.12.2-alpine
rm -f /tmp/redis-fleet8122-sure-restarted /tmp/redis-fleet8122-sure-cron-empty
WANT=$(sed -n 's/^cron_jobs:default=//p' /tmp/redis-fleet8122-sure-cron-baseline); echo "baseline cron_jobs:default=$WANT"
FILE=kubernetes/apps/office/sure/app/redis-helmrelease.yaml
SUBJ="chore(sure): redis 8.12.1-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 7)"
if [ "${WANT:-0}" -ge 1 ] 2>/dev/null && leg_run 7 office deploy/sure-redis 8.12.1 && v_floor office sure-redis 8.12.2; then
  kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r' | tee /tmp/redis-fleet8122-sure-cron-empty    # observation: expect 0 (the schedule vanished with the old pod)
  R=; for i in $(seq 1 12); do
    R=$(kx office sure-redis sh -c 'B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "$(redis-cli scard processes) $B"' | tr -d '\r')
    echo "t=$((i*5))s processes/busy_total=$R"; [ "${R%% *}" -ge 1 ] 2>/dev/null && [ "${R##* }" = 0 ] && { echo SIDEKIQ_IDLE; break; }; sleep 5
  done
  if [ "${R%% *}" -ge 1 ] 2>/dev/null && [ "${R##* }" = 0 ]; then
    kubectl rollout restart deploy/sure-worker -n office && kubectl rollout status deploy/sure-worker -n office --timeout=300s && date -u +%s > /tmp/redis-fleet8122-sure-restarted && echo LEG7_WORKER_RESTARTED
  else echo "LEG7_PUSHED_WORKER_NOT_RESTARTED (sidekiq busy or unseen: wait, then run only the restart + rollout status line; never restart a busy worker)"; fi
else echo "LEG7_NOT_APPLIED_OR_NO_BASELINE: sure-worker restart SKIPPED"; fi
```

### Leg 8: office/nextcloud-redis (signs every user out)

Announced in section 2 h. Pick a moment right AFTER a `nextcloud-cron` Job completed (schedule `*/5`). The operator confirms no large
WebDAV/desktop upload is mid-transfer (not measurable from the cluster) or records the accepted retry. Only the image line changes; the
password wrapper, the Secret item and the NetworkPolicy are untouched (never print the password).
```bash
#   52c52
#   <         image: redis:8.12.1-alpine
#   >         image: redis:8.12.2-alpine
kubectl get jobs -n office --sort-by=.metadata.creationTimestamp | grep nextcloud-cron | tail -2      # informational
FILE=kubernetes/apps/office/nextcloud/app/redis-deployment.yaml
SUBJ="chore(nextcloud): redis 8.12.1-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 8)"
leg_run 8 office deploy/nextcloud-redis 8.12.1
```

### Leg 9: ai/open-webui bundled redis (CONDITIONAL, 1.5)

Runs only on `LEG9_RUN` (section 2 g re-evaluated here). Only the redis tag line changes; the chart (18.5.0) and the app tag (v0.13.5) are
untouched, so helm-controller rolls `deployment/open-webui-redis` only (the StatefulSet template does not reference the redis tag).
The comment line ("8.12.0-alpine is already proven...") is deliberately left as is: it documents history, and `leg_edit` refuses any
diff that is not exactly one line.
```bash
#   106c106
#   <           tag: 8.12.0-alpine
#   >           tag: 8.12.2-alpine
kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.startTime}{" restarts="}{.status.containerStatuses[0].restartCount}{"\n"}' | tee /tmp/redis-fleet8122-owui0
V9=$(python3 -c '
import re, yaml, os, subprocess
live = subprocess.run(["kubectl","get","deploy","-n","ai","open-webui-redis","-o","jsonpath={.spec.template.spec.containers[0].image}"],capture_output=True,text=True).stdout.strip()
p = "runbooks/maintenance/plans/open-webui-0.14.0.md"
fm = yaml.safe_load(re.match(r"---\n(.*?)\n---", open(p).read(), re.S).group(1)) if os.path.exists(p) else {}
st, win = str(fm.get("status") or "gone"), fm.get("window")
print("LEG9_DONE" if live == "redis:8.12.2-alpine" else "LEG9_STOP_UNEXPECTED_IMAGE" if live != "redis:8.12.0-alpine" else "LEG9_RUN" if (st in ("gone","superseded","blocked","executed") or not win) else "LEG9_SKIP_OWNED_BY_OPEN_WEBUI_0_14_0")')
echo "$V9"
FILE=kubernetes/apps/ai/open-webui/app/helmrelease.yaml
SUBJ="chore(open-webui): bundled redis 8.12.0-alpine -> 8.12.2-alpine (plan redis-fleet-8.12.2 leg 9)"
[ "$V9" = LEG9_RUN ] && leg_run 9 ai deploy/open-webui-redis 8.12.0 || echo "LEG9_NOT_RUN ($V9)"
```

## 4. Verification (per leg, before the next leg starts)

Every gate can fail; the failure it guards against is named. A leg whose gate has not printed PASS blocks every later leg.

**Leg 1 (databases/redis, AOF).**
```bash
v_floor databases redis 8.12.2
G=$(kx databases redis redis-cli get __plan_sentinel_8122 | tr -d '\r'); echo "sentinel got=[$G] want=[$(cat /tmp/redis-fleet8122-aof-sentinel)]"
[ -n "$G" ] && [ "$G" = "$(cat /tmp/redis-fleet8122-aof-sentinel)" ] && echo AOF_STATE_RESTORED || echo AOF_STATE_LOST
kx databases redis sh -c 'redis-cli info persistence | grep -E "^(aof_enabled|loading|aof_last_write_status):"' | tr -d '\r'
[ "$(v_rt databases redis)" = ok ] && echo ROUNDTRIP_OK || echo ROUNDTRIP_FAIL
kx databases redis redis-cli del __plan_sentinel_8122 | tr -d '\r'      # cleanup: prints 1
flux get hr -n databases redis
```
CONTENTS ASSERTION: the AOF the 8.12.0 server wrote is loaded by 8.12.2 — measured by reading `__plan_sentinel_8122` back, compared to
the epoch written before the swap (`AOF_STATE_RESTORED`; `AOF_STATE_LOST` = empty or different value = the AOF was not loaded: section 5
immediately). PASS also needs `FLOOR_OK ... 8.12.2`, `aof_enabled:1 loading:0 aof_last_write_status:ok`, `ROUNDTRIP_OK`, HR Ready.

**Leg 2 (superset-redis-official).**
```bash
v_floor databases superset-redis-official 8.12.2
[ "$(v_rt databases superset-redis-official)" = ok ] && echo ROUNDTRIP_OK || echo ROUNDTRIP_FAIL
for i in $(seq 1 18); do
  P=$(kubectl exec -n databases deploy/superset-worker -c superset -- celery --app=superset.tasks.celery_app:app inspect ping 2>&1 | grep -c pong)
  B=$(kx databases superset-redis-official redis-cli exists _kombu.binding.celery | tr -d ' \r')
  echo "t=$((i*10))s inspect_ping_pong=$P kombu_binding=$B"; [ "${P:-0}" -ge 1 ] && [ "$B" = 1 ] && { echo SUPERSET_WORKER_BACK; break; }; sleep 10
done
C=$(kx databases superset-redis-official redis-cli info clients | tr -d '\r' | sed -n 's/^connected_clients://p'); echo "connected_clients=$C (floor 8, baseline 16)"
cons_diff
```
CONTENTS ASSERTION: the celery worker consumes from the NEW broker — `inspect ping` is a real broadcast round trip through this redis
(`pong` >= 1) and the worker re-declared its queue binding (`_kombu.binding.celery` = 1, baseline 1). A worker still attached to nothing
prints 0 pongs. PASS: `FLOOR_OK`, `ROUNDTRIP_OK`, `SUPERSET_WORKER_BACK`, clients >= 8, `CONSUMERS_UNCHANGED`. FAIL `SUPERSET_WORKER_BACK`
never printed: `kubectl rollout restart deploy/superset-worker -n databases` ONCE (image unchanged), re-baseline `cons_snap >
/tmp/redis-fleet8122-consumers-before`, re-run.

**Leg 3 (affine-redis).**
```bash
v_floor office affine-redis 8.12.2
[ "$(v_rt office affine-redis)" = ok ] && echo ROUNDTRIP_OK || echo ROUNDTRIP_FAIL
for i in $(seq 1 18); do
  W=$(kx office affine-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"' | tr -d ' \r'); K=$(kx office affine-redis redis-cli -n 4 dbsize | tr -d ' \r')
  echo "t=$((i*10))s blocking_workers=$W db4_keys=$K"; [ "${W:-0}" -ge 6 ] && [ "${K:-0}" -ge 10 ] && { echo AFFINE_WORKERS_BACK; break; }; sleep 10
done
P=$((20000 + RANDOM % 9999)); kubectl port-forward -n office svc/affine $P:3010 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s http://127.0.0.1:$P/info | grep -q AFFiNE && echo AFFINE_INFO_OK || echo AFFINE_INFO_FAIL; kill $PF 2>/dev/null
cons_diff
```
CONTENTS ASSERTION: AFFiNE's BullMQ workers re-attached and re-seeded their queues — `bzpopmin` clients >= 6 (baseline 8) AND db 4 keys
>= 10 (baseline 30), both of which read 0 on a fresh empty server with no consumer. PASS: those, `FLOOR_OK`, `ROUNDTRIP_OK`,
`AFFINE_INFO_OK`, `CONSUMERS_UNCHANGED`. Fallback: `kubectl rollout restart deploy/affine -n office` ONCE (state lives in affine-pg), re-baseline, re-run.

**Leg 4 (tube-archivist-redis, RDB).**
```bash
v_floor download tube-archivist-redis 8.12.2
kx download tube-archivist-redis sh -c 'echo "sentinel=$(redis-cli get __plan_sentinel_8122) ta_cookie=$(redis-cli exists ta:cookie) dbsize=$(redis-cli dbsize)"; redis-cli info persistence | grep -E "^(loading|rdb_last_bgsave_status):"; head -c 9 /data/dump.rdb; echo' | tr -d '\r' | tee /tmp/redis-fleet8122-ta-post
S=$(sed -n 's/^sentinel=\([0-9]*\) .*/\1/p' /tmp/redis-fleet8122-ta-post); PRE=$(sed -n 's/.*dbsize=//p' /tmp/redis-fleet8122-ta-pre); POST=$(sed -n 's/.*dbsize=//p' /tmp/redis-fleet8122-ta-post)
echo "sentinel=[$S] want=[$(cat /tmp/redis-fleet8122-rdb-sentinel)] dbsize pre=$PRE post=$POST"
[ -n "$S" ] && [ "$S" = "$(cat /tmp/redis-fleet8122-rdb-sentinel)" ] && grep -q 'ta_cookie=1 ' /tmp/redis-fleet8122-ta-post && [ "${POST:-0}" -ge $(( ${PRE:-0} - 10 )) ] && echo TA_STATE_RESTORED || echo TA_STATE_LOST
for i in $(seq 1 18); do
  P=$(kubectl exec -n download deploy/tube-archivist -- sh -c "cd /app && celery -A task inspect ping 2>&1" | grep -c pong); echo "t=$((i*10))s ta_inspect_ping_pong=$P"
  [ "${P:-0}" -ge 1 ] && { echo TA_WORKER_BACK; break; }; sleep 10
done
kx download tube-archivist-redis redis-cli del __plan_sentinel_8122 | tr -d '\r'     # cleanup: prints 1
cons_diff
```
CONTENTS ASSERTION: the dump.rdb the 8.12.0 server wrote is loaded by 8.12.2 — sentinel equals the epoch written before the swap, the durable
`ta:cookie` exists, dbsize >= pre - 10 (celery result keys expire), magic `REDIS0017` (`TA_STATE_RESTORED`; `TA_STATE_LOST` = section 5
immediately). The celery worker answers through the new broker (`TA_WORKER_BACK`). PASS also needs `FLOOR_OK`, `loading:0`,
`rdb_last_bgsave_status:ok`, `CONSUMERS_UNCHANGED`.

**Leg 5 (immich-redis).**
```bash
v_floor media immich-redis 8.12.2
[ "$(v_rt media immich-redis)" = ok ] && echo ROUNDTRIP_OK || echo ROUNDTRIP_FAIL
for i in $(seq 1 18); do
  W=$(kx media immich-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"' | tr -d ' \r'); S=$(kx media immich-redis sh -c 'redis-cli --scan --pattern "immich_bull:*:stalled-check" | wc -l' | tr -d ' \r')
  echo "t=$((i*10))s blocking_workers=$W stalled_check_keys=$S"; [ "${W:-0}" -ge 15 ] && [ "${S:-0}" -ge 10 ] && { echo IMMICH_WORKERS_BACK; break; }; sleep 10
done
P=$((20000 + RANDOM % 9999)); kubectl port-forward -n media svc/immich-server $P:2283 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s http://127.0.0.1:$P/api/server/ping | grep -q '"res":"pong"' && echo IMMICH_PING_OK || echo IMMICH_PING_FAIL; kill $PF 2>/dev/null
cons_diff
```
CONTENTS ASSERTION: Immich's BullMQ workers re-attached — `bzpopmin` clients >= 15 and `stalled-check` keys >= 10 (both 19 on 2026-12-12;
both 0 on an empty server with no worker). PASS: those, `FLOOR_OK`, `ROUNDTRIP_OK`, `IMMICH_PING_OK`, `CONSUMERS_UNCHANGED`. Fallback:
`kubectl rollout restart deploy/immich-server -n media` ONCE (image and DB unchanged), re-baseline, re-run.

**Leg 6 (paperless-redis).**
```bash
v_floor office paperless-redis 8.12.2
[ "$(v_rt office paperless-redis)" = ok ] && echo ROUNDTRIP_OK || echo ROUNDTRIP_FAIL
for i in $(seq 1 18); do
  P=$(kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- celery --app paperless inspect ping 2>&1 | grep -c pong)
  B=$(kx office paperless-redis redis-cli exists _kombu.binding.celery | tr -d ' \r')
  echo "t=$((i*10))s inspect_ping_pong=$P kombu_binding=$B"; [ "${P:-0}" -ge 1 ] && [ "$B" = 1 ] && { echo PAPERLESS_WORKER_BACK; break; }; sleep 10
done
cons_diff
```
CONTENTS ASSERTION: the paperless consume worker answers through the new broker (`inspect ping` pong >= 1) and re-declared its binding
(`_kombu.binding.celery` = 1); both are 0/absent on a broker no worker reached. PASS: `PAPERLESS_WORKER_BACK`, `FLOOR_OK`, `ROUNDTRIP_OK`,
`CONSUMERS_UNCHANGED`. Fallback: `kubectl rollout restart deploy/paperless-ngx -n office` ONCE (docs/sops/paperless.md), re-baseline, re-run.
Optional attended: drop one test PDF into the consume path and see it appear (records the end-to-end path; not gating).

**Leg 7 (sure-redis).** Refuses to judge unless the worker-restart marker exists.
```bash
[ -s /tmp/redis-fleet8122-sure-restarted ] && echo SURE_RESTART_MARKER_OK || echo "SURE_SCHEDULE_NOT_ASSESSED_STOP (leg 7 never finished the worker restart)"
v_floor office sure-redis 8.12.2
WANT=$(sed -n 's/^cron_jobs:default=//p' /tmp/redis-fleet8122-sure-cron-baseline); echo "before-swap=$WANT after-swap=$(cat /tmp/redis-fleet8122-sure-cron-empty 2>/dev/null)"
for i in $(seq 1 12); do GOT=$(kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r'); echo "t=$((i*5))s cron_jobs:default=$GOT want=$WANT"; [ "$GOT" = "$WANT" ] && break; sleep 5; done
[ -n "$WANT" ] && [ "$GOT" = "$WANT" ] && echo SURE_SCHEDULE_RESTORED || echo "SURE_SCHEDULE_FAIL (read smembers cron_jobs:default; never pass silently)"
kx office sure-redis redis-cli exists cron_job:default:sync_all_accounts | tr -d ' \r'     # PASS: 1
kx office sure-redis redis-cli scard processes | tr -d ' \r'                               # PASS: >= 1 (Sidekiq heartbeat)
P=$((20000 + RANDOM % 9999)); kubectl port-forward -n office svc/sure $P:80 >/dev/null 2>&1 & PF=$!; sleep 5; curl -s -o /dev/null -w 'sure /up http=%{http_code}\n' http://127.0.0.1:$P/up; kill $PF 2>/dev/null
cons_diff
```
CONTENTS ASSERTION: Sure's recurring schedule is back — `SCARD cron_jobs:default` equals the pre-swap baseline (17), and the bank-sync job
key exists; the after-swap read (expect 0) proves the check can see the wipe. If after-swap reads the full count, record it: the gate is
then not measuring a wipe and the sync-key and heartbeat lines carry the verdict. PASS also: `SURE_RESTART_MARKER_OK`, `FLOOR_OK`, `/up`
200, `CONSUMERS_UNCHANGED` (sure-web unchanged; sure-worker is excluded by design).

**Leg 8 (nextcloud-redis).** Takes up to ~9 min (waits for the first nextcloud-cron Job after the swap; give the call a timeout >= 600000 ms).
```bash
v_floor office nextcloud-redis 8.12.2
kx office nextcloud-redis sh -c 'env -u REDISCLI_AUTH redis-cli ping' | grep -q NOAUTH && echo NOAUTH_CONTROL_OK || echo NOAUTH_CONTROL_FAIL
[ "$(kx office nextcloud-redis redis-cli ping | tr -d '\r')" = PONG ] && echo AUTH_PONG_OK || echo AUTH_PONG_FAIL
SINCE=$(kubectl get pod -n office -l app=nextcloud-redis -o jsonpath='{.items[0].status.startTime}'); NPIP=$(kubectl get pod -n office -l app=nextcloud-notify-push -o jsonpath='{.items[0].status.podIP}'); echo "since=$SINCE notify-push-ip=$NPIP"
for i in $(seq 1 18); do C=$(kx office nextcloud-redis redis-cli client list | grep -c "addr=$NPIP:"); echo "t=$((i*10))s notify_push_clients=$C"; [ "${C:-0}" -ge 1 ] && { echo NOTIFY_PUSH_CONNECTED; break; }; sleep 10; done
kubectl logs -n office deploy/nextcloud-notify-push --since-time="$SINCE" | grep -ciE 'NOAUTH|WRONGPASS|AUTH failed'      # INFORMATIONAL (absence, not gating): the auth proof is NOAUTH_CONTROL_OK + AUTH_PONG_OK + NOTIFY_PUSH_CONNECTED
for i in $(seq 1 36); do
  N=$(kubectl get jobs -n office -o json | SINCE="$SINCE" python3 -c '
import sys, json, os
print(len([x for x in json.load(sys.stdin)["items"] if x["metadata"]["name"].startswith("nextcloud-cron-") and x["metadata"]["creationTimestamp"] > os.environ["SINCE"] and x["status"].get("succeeded") == 1]))')
  echo "t=$((i*10))s nextcloud-cron jobs succeeded after SINCE: $N"; [ "${N:-0}" -ge 1 ] && { echo NEXTCLOUD_CRON_OK; break; }; sleep 10
done
cons_diff
```
CONTENTS ASSERTION: Nextcloud writes to and authenticates against the new store — the NOAUTH/PONG pair (guards a server that came up open
or with the wrong password), notify-push holds a connection from its pod IP, and the first post-swap `nextcloud-cron` Job succeeds.
PASS set: `FLOOR_OK`, `NOAUTH_CONTROL_OK`, `AUTH_PONG_OK`, `NOTIFY_PUSH_CONNECTED`, `NEXTCLOUD_CRON_OK`, `cons_diff` as below. The
notify-push log grep is NOT in the PASS set: it is an absence check with no demonstration that notify-push ever logs those strings on an
auth failure, so it reads 0 identically against a log that never mentions auth. A non-zero count is still worth attributing. Attended:
sign in, open one file, then `kx office nextcloud-redis sh -c 'redis-cli --scan --pattern "PHPREDIS_SESSION:*" | wc -l'` >= 1 (0 after a
successful sign-in means Nextcloud is not writing here). Expected `cons_diff` difference: `nextcloud-notify-push` may have restarted itself
(record it); a restart of `nextcloud-*` other than notify-push is a failure to attribute.

**Leg 9 (open-webui bundled redis, only if it ran).**
```bash
v_floor ai open-webui-redis 8.12.2
[ "$(v_rt ai open-webui-redis)" = ok ] && echo ROUNDTRIP_OK || echo ROUNDTRIP_FAIL
for i in $(seq 1 12); do
  C=$(kx ai open-webui-redis sh -c 'redis-cli client list | grep -c "addr=10\."' | tr -d ' \r'); S=$(kx ai open-webui-redis sh -c 'redis-cli client list | grep -c "cmd=subscribe"' | tr -d ' \r')
  echo "t=$((i*10))s app_connections=$C subscribers=$S"; [ "${C:-0}" -ge 3 ] && [ "${S:-0}" -ge 2 ] && { echo OWUI_REATTACHED; break; }; sleep 10
done
kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.startTime}{" restarts="}{.status.containerStatuses[0].restartCount}{"\n"}' | diff /tmp/redis-fleet8122-owui0 - && echo OWUI_APP_UNCHANGED || echo OWUI_APP_RESTARTED
kubectl get sts -n ai open-webui -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'      # PASS: still ghcr.io/open-webui/open-webui:v0.13.5
```
CONTENTS ASSERTION: open-webui re-attached its websocket pub/sub — app connections >= 3 (baseline 11) and `subscribe` clients >= 2
(baseline 2), both 0 on a server no app reached. PASS also `OWUI_APP_UNCHANGED` (same start time and restart count: the app was not rolled).
Fallback: `kubectl rollout restart sts/open-webui -n ai` ONCE (image and DB unchanged), then re-run.

**Window-wide controls (after the last leg).**
```bash
kubectl get deploy -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name}{"\t"}{.spec.template.spec.containers[*].image}{"\t"}{.status.readyReplicas}{"\n"}{end}' | grep 'redis:8\.'
P=$((20000 + RANDOM % 9999)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s -G http://127.0.0.1:$P/api/v1/query --data-urlencode 'query=count(kube_pod_status_ready{condition="true",namespace=~"databases|download|media|office|ai",pod=~"(redis|superset-redis-official|tube-archivist-redis|immich-redis|affine-redis|paperless-redis|sure-redis|nextcloud-redis|open-webui-redis)-.*"} == 1)' | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; n=int(float(r[0]["value"][1])) if r else 0; print("redis_pods_ready", n); sys.exit(0 if n == 9 else 1)'
curl -s http://127.0.0.1:$P/api/v1/alerts | python3 -c '
import sys, json
a = [x for x in json.load(sys.stdin)["data"]["alerts"] if x["state"] in ("firing", "pending") and x["labels"].get("alertname") not in ("Watchdog", "InfoInhibitor") and not x["labels"].get("alertname", "").startswith("Mealie") and (x["labels"].get("namespace") in ("databases", "download", "media", "office", "ai") or x["labels"].get("alertname") in ("ImmichRedisNotReady", "SupersetRedisDown", "SureRedisDown"))]
print("ALERTS_IN_SCOPE", sorted({(x["labels"]["alertname"], x["labels"].get("namespace"), x["state"]) for x in a}))
sys.exit(1 if a else 0)'
kill $PF 2>/dev/null
gh pr view 675 --json state,files --jq '.state+" files="+(.files|length|tostring)'
git log --oneline -12 | grep 'redis-fleet-8.12.2 leg'
```
CONTROL (GATING readiness control): metric kube_pod_status_ready — `count(... == 1)` over the nine redis pods must be exactly 9 (measured 9
on 2026-12-12); 8 or fewer = a member that did not come back; an empty result reads 0 and fails. Demonstrated to fail 2026-12-12: the same
query with `open-webui-redis` dropped from the pod regex printed `redis_pods_ready 8` rc=1, and a regex matching no pod printed
`redis_pods_ready 0` rc=1.
Supplementary (absence; cannot be demonstrated: did not fire on the 2026-12-12 swaps): alertname ImmichRedisNotReady (`immich-alerts.yaml`, leg 5).
Supplementary (absence; cannot be demonstrated: did not fire on the 2026-12-12 swaps): alertname SupersetRedisDown (`superset-alerts.yaml`, leg 2).
Supplementary (absence; cannot be demonstrated: did not fire on the 2026-12-12 swaps): alertname SureRedisDown (`sure-alerts.yaml`, leg 7).
Why supplementary: `max_over_time(ALERTS{alertname=~"SureRedisDown|ImmichRedisNotReady|SupersetRedisDown"}[24h])` returned NO series on
2026-12-12, a window that includes the real Recreate swaps of immich-redis and sure-redis by redis-fleet-8.12.1, so these rules do not trip
on a pod swap and their silence proves nothing about this window. Section 2 h only proves they are loaded (`REDIS_RULES_LOADED`).
`ALERTS_IN_SCOPE` is therefore INFORMATIONAL: a non-empty list can show a regression and every entry must be attributed before the window is
closed (measured 2026-12-12 it already listed four `ai` pending alerts, all on the openclaw pod / `openclaw-data` PVC, unrelated to redis), but an empty list is not
evidence. `Mealie*` alertnames are excluded from it (mealie-3.32.0 step 3.6 induces a `MealiePodNotReady` pending alert in `office` on
purpose; synthetic test 2026-12-12: a `MealiePodNotReady` pending/office input printed `[]`, the same input plus a firing `SureRedisDown`
printed `[('SureRedisDown', 'office', 'firing')]` rc=1).
PASS: every member that ran shows `redis:8.12.2-alpine` with `readyReplicas` 1 (leg 9 may legitimately still read 8.12.0 when skipped),
`redis_pods_ready 9` (the gating readiness control), every `ALERTS_IN_SCOPE` entry attributed (not gating), Renovate #675 `CLOSED`/rebased
to 0 or 1 file (1 only if leg 9 was skipped; 9 means the pushes did not land), and one `redis-fleet-8.12.2 leg N` commit per leg that ran.
Clear the marker/silences from section 2 h if set (`runbooks/update-marker.sh clear redis-fleet`).

## 5. Rollback

No forward-only step exists (1.2): the previous binaries read RDB v17 and the default-name AOF manifest 8.12.2 writes, so every leg's
rollback is the revert of that leg alone; earlier passed legs stay. Helm `upgrade.remediation.retries: 3` stays in place for the same reason
(a Helm-driven rollback to the previous tag is format-safe).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git log --oneline -15 -- <that leg's FILE>                   # find "plan redis-fleet-8.12.2 leg N"
git revert --no-edit <sha> && git log -1 --format=%s        # the subject must be the revert of YOUR leg before you push
git push origin main
wait_img <ns> deploy/<name> redis:<previous>-alpine && v_floor <ns> <name> <previous>   # <previous> = 8.12.0 for legs 1-4, 6, 9; 8.12.1 for legs 5, 7, 8
```
Then re-run that leg's section 4 gate with `<previous>` in the `v_floor` line. Per leg:
- **Leg 1 / leg 4 (durable):** the revert reloads the same AOF / dump.rdb. Re-write a fresh sentinel before the revert push (same commands as the
  leg's step) so the gate again proves a load, not an empty server. If the reverted server still does not load the data
  (`AOF_STATE_LOST` / `TA_STATE_LOST` on 8.12.0 too): `flux suspend helmrelease -n <ns> <name>`, then restore the volume from the Longhorn
  backup that section 2 f proved fresh, per `docs/sops/backup.md` "Restore from Backup" (Longhorn UI restore into a NEW volume, bind per
  "Bind Restored Volume to Application"). Never delete `pvc/redis-data` or `pvc/tube-archivist-redis-data` or their PVs to do it
  (storage-safety; `redis-data` is a dynamic `longhorn` PV whose reclaim follows its class). `flux resume` after the restore.
- **Legs 2, 3, 5, 6 (non-persistent brokers):** the revert swap drops queued work again; the leg's consumer gate (worker pong / bzpopmin)
  is the proof, with the same single-restart fallback.
- **Leg 7:** the revert swap wipes the Sure schedule AGAIN: once the reverted pod is the single Running pod, run the leg-7 idle check and
  `kubectl rollout restart deploy/sure-worker -n office` once, then the leg-7 gate against the baseline.
- **Leg 8:** users are signed out again; run the leg-8 gate.
- **Leg 9:** a revert of the one tag line; run the leg-9 gate.
If a leg's HelmRelease shows Failed: `flux get hr -n <ns> <name>` and `kubectl describe hr -n <ns> <name>`; the revert commit is still the fix.
If Renovate #675 got merged during the window: revert the merge commit as a whole only after every leg's gate has been read, then
re-do the Sure worker restart (leg 7 rollback bullet).

## 6. Interference notes

- **Renovate #675** is the live hazard (1.4): never merge it; it disappears as the legs land.
- **open-webui-0.14.0** owns the same tag line (1.5): `conflicts_with` keeps the two out of one slot, and section 2 g decides who moves it.
  Observation for that plan (not edited from here): its `target:` pins the 8.12.2-alpine index digest `sha256:1393c3a0...` measured
  2026-12-09; Docker Hub re-pushed the tag on 2026-12-11 and the index now reads `sha256:7c001f90...` (amd64 `sha256:784c64a8...`).
- **Step 0 in the same window** cannot move any of the nine (PLAN lane by deny rule or lockstep). Renovate #712 (app-template 5.3.0 -> 5.4.0
  for the five app-template redis releases) is held by the chart max-rule fallback; if anyone merges it in the same slot it re-rolls these
  same pods and confounds every gate: serialise.
- **Shared surfaces:** `monitoring` (the controls read Prometheus; no kube-prometheus-stack bump, plan kube-prometheus-stack-94.7.1 /
  Renovate #661/#678/#735, in the same slot),
  the Nextcloud user population (sign-out), the Sure cron schedule (bank sync), the Immich/AFFiNE/paperless/superset/tube-archivist job
  pipelines (drained per leg). No gateway, DNS, CNI, storage-class or auth change.
- **Durable PVCs:** both are only remounted by their own Recreate pod (RWO, Recreate premises). The nightly Longhorn backup runs at 23:00 UTC
  and finishes before any window; a fresh backup is required by section 2 f, so do not start legs 1/4 inside the backup job's run.
- **Cluster context 2026-12-12:** `EtcdLeaseRenewalErrorsHigh` is firing cluster-wide (etcd stalls). Nine Deployment rolls are light API
  load, but a stalled apply shows up as `NOT_ROLLED` in `wait_img`: wait and re-run `wait_img`, never `flux reconcile` by hand.
  `descheduler-0.37.0` is in soak: an eviction of a redis pod mid-gate reads as a failed floor; check `kubectl get events -n <ns>` before
  attributing it to the bump.
- **mealie-3.32.0** (vetted sun-attended:2026-12-13): no shared redis or consumer, but its step 3.6 deliberately induces a
  `MealiePodNotReady` PENDING alert in namespace `office`, which this plan's window-wide `ALERTS_IN_SCOPE` read would otherwise count.
  Handled two ways: the section 4 filter excludes `Mealie*` alertnames, and if both plans share a slot, run this plan only after
  mealie-3.32.0 has settled (its 4.6 green). False-FAIL direction only, so not a `conflicts_with` entry.
- **Not serialised against:** mcpo-0.0.22, plex-1.43.6.11212 (no shared redis, consumer or gate).
- **Repo corrections noticed while planning (not acted on):** (1) `runbooks/lib/redis-fleet-8.12.0-helpers.sh` hard-codes 8.10.1/8.12.0 tags
  and must not be sourced for this plan; (2) finding `F-4072d262` (persistent redis would direct-bump 8.10.1 -> 8.12.0; status `new`,
  last_seen 2026-11-24, re-read 2026-12-12) describes a state that no longer exists: both durable members already run 8.12.0 live with
  RDB v17. Close it with `runbooks/policy-cli.py finding close F-4072d262` (operator/sweep action, not a plan step).
- **Finding hygiene:** `F-8f3e68e2` ("redis-fleet-8.12.1 was not run on 12-09 ... target stale"; status `new`, re-read 2026-12-12) is stale:
  redis-fleet-8.12.1 executed and was retired today (5977fefab). It stays in `finding_refs` because this plan answers it; close it when this
  plan executes, or now as answered (`runbooks/policy-cli.py finding close F-8f3e68e2`).
