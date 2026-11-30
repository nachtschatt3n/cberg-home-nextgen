---
plan_id: redis-fleet-8.12.0
component: immich-redis                 # coverage key of this plan group (image-fleet, lockstep over all nine consumers: coverage
                                        # 2026-11-30 groups every redis consumer under this plan). Not `component: redis`
                                        # (that is databases/redis, one of the nine legs), so no leg is orphaned (F-8792dba3).
also_covers: [redis, superset-redis-official, affine-redis, open-webui, tube-archivist-redis, sure-redis, paperless-redis, nextcloud-redis]
supersedes: redis-fleet-8.10.3          # operator decision 2026-11-30, OPTION B: skip 8.10.3, go straight to 8.12.0 in ONE restart pass.
                                        # 8.10.3 (and 8.10.2 before it) are marked status: superseded; their legs, gates and traps are
                                        # carried into this plan and re-measured live 2026-11-30.
pr: null                                # direct-bump lane (coverage), no Renovate PR for the fleet
kind: image
current: "redis:8.10.1-alpine on 8 consumers (databases/redis, databases/superset-redis-official, download/tube-archivist-redis, media/immich-redis, office/nextcloud-redis, office/paperless-redis, office/sure-redis, ai/open-webui-redis sidecar); redis:8.10.2-alpine on office/affine-redis"
target: "redis:8.12.0-alpine on all nine (tag in git, index digest sha256:5af80107c1eeecb484a2269b80a26d12bfa6521787da4663bd9f19f60a163483 / amd64 manifest sha256:bf33e63600ae8240c9f8b553c8fae427550dae17042bc24b06bbe06d3057c9bc, verified at execution in section 2 b)"
update_type: minor
risk: medium                            # Each non-persistent leg is low. Medium because (a) two consumers hold DURABLE state and 8.12 is
                                        # forward-only for it (RDB_VERSION 15 -> 17, section 1.2): databases/redis (AOF) and
                                        # tube-archivist-redis (RDB incl. the durable ta:cookie), both backed up and restore-proven first;
                                        # (b) nextcloud-redis signs every user out; (c) the sure-redis leg SILENTLY EMPTIES Sure's
                                        # sidekiq-cron schedule unless sure-worker is restarted (section 1.4, scripted gate);
                                        # (d) nine restarts of shared session/broker stores in one slot, on a minor server line.
est_duration_min: 135                   # pre-checks 22 (incl. the rollback-pin record and the marker chain) · durable backups + restore + forward-load proofs 15 · 9 legs x ~7 (the pre-commit
                                        # hook alone is ~3 min per leg commit, plus a possible revert) = 63 · sure-worker restart +3 ·
                                        # waits the gates absorb (nextcloud-cron <=5, immich poll <=3, notify-push <=3, open-webui <=2,
                                        # affine <=3) · controls 7 · attended checks (paperless PDF, open-webui chat, Nextcloud login) ~8.
                                        # 135 exceeds the 70-min sat-attended budget: this plan needs a SUNDAY attended slot (180 schedulable).
needs_reboot: false
touches:
  namespaces: [databases, download, media, office, ai]
  resources:
    - helmrelease/redis                         # databases - app-template 5.3.0, AOF on pvc/redis-data (durable)
    - deployment/redis
    - pvc/redis-data                            # remounted by the Recreate, AOF re-loaded; never deleted (Longhorn dynamic PV, reclaim Delete: storage-safety rule 1 applies to any rollback restore)
    - deployment/superset-redis-official        # databases - plain manifest (superset Kustomization), requirepass
    - helmrelease/affine-redis                  # office - app-template 5.3.0, non-persistent BullMQ store (8.10.2 -> 8.12.0)
    - deployment/affine-redis
    - helmrelease/open-webui                    # ai - ONLY the redis sidecar tag changes (chart 17.5.0, app v0.13.0 untouched)
    - deployment/open-webui-redis
    - helmrelease/tube-archivist-redis          # download - RDB on pvc/tube-archivist-redis-data (durable)
    - deployment/tube-archivist-redis
    - pvc/tube-archivist-redis-data             # remounted, dump.rdb re-loaded; never deleted (static PV, reclaim Retain)
    - helmrelease/immich-redis                  # media - app-template 5.3.0, non-persistent BullMQ store
    - deployment/immich-redis
    - helmrelease/sure-redis                    # office - app-template 5.3.0, non-persistent sidekiq store
    - deployment/sure-redis
    - deployment/sure-worker                    # office - ROLLOUT RESTART after the swap (section 3 leg 7)
    - deployment/paperless-redis                # office - plain manifest (paperless-ngx Kustomization), requirepass
    - deployment/nextcloud-redis                # office - plain manifest (nextcloud Kustomization), requirepass wrapper
    - secret/nextcloud-config                   # read-only reference (redis auth item); never modified, never printed
    # consumers that reconnect in-process and are NOT restarted (asserted by v_cons in section 4):
    - deployment/superset-worker
    - deployment/superset-celerybeat
    - deployment/affine
    - statefulset/open-webui                    # asserted unchanged by its own leg-4 gate (not in the v_cons set)
    - deployment/tube-archivist
    - deployment/immich-server
    - deployment/sure-web
    - deployment/paperless-ngx
    - deployment/nextcloud
    - deployment/nextcloud-notify-push          # may restart itself on redis loss (did twice 2026-09-27)
    - cronjob/nextcloud-cron                    # next tick after the swap is the leg-9 contents gate
  shared: [monitoring]                  # section 4 reads Prometheus (the window's instrument). The two durable PVCs are only remounted by
                                        # their own Recreate pod; no gateway, storage-class, DNS or CNI change.
depends_on: []
conflicts_with:
  # Same consumers / same files:
  - nextcloud-12.0.2                    # draft - nextcloud chart; restarts nextcloud + notify-push, the leg-9 consumers
  - nextcloud-9.4.5                     # draft - same (helmrelease/nextcloud, cronjob/nextcloud-cron)
  - nextcloud-mcp-0.211.1               # blocked - its gates call into Nextcloud; lists the nextcloud-redis restart
  - nextcloud-mcp-0.213.2               # blocked - successor chain, same
  - nextcloud-mcp-0.218.0               # draft - same
  - nextcloud-mcp-0.202.1               # blocked - its section 4 contents gates call into Nextcloud; names this plan (reciprocal); restarts nextcloud-redis (all sessions drop)
  - nextcloud-mcp-0.206.0               # blocked - same, names this plan (reciprocal)
  - nocodb-2026.10.1                    # draft - names this plan (reciprocal); its alert gate is scoped to ns databases, where legs 1 and 2 roll redis
  - bitnamilegacy-exit-nextcloud-db     # blocked - quiesces Nextcloud; never stack a session-store restart on a DB cutover
  - paperless-ngx-fleet-3.5.0           # draft - restarts paperless-ngx, the leg-8 consumer
  - redisinsight-3.10                   # draft - databases namespace, an operator client of the redis instances
  - postgres-digest-refresh-2026-11     # vetted sun-attended:2026-12-20 - restarts the immich/sure/nextcloud/superset DB servers
  - postgres-fleet-19.0                 # draft - immich/sure/paperless/superset database majors (shared consumer surface)
  - postgres-fleet-18.7-bookworm        # draft - office DBs (nextcloud/sure side)
  # Platform serialisation (a roll of these confounds every reconnect gate in section 4):
  - helm-drift-detection                # awaiting-go - asserts Helm revisions identical; this plan upgrades six releases
  - flux-oci-chart-sources              # vetted sun-attended:2026-12-13 - re-points the app-template + open-webui chart sources
  - flux-reconciler-impersonation       # blocked - changes WHO applies the HelmReleases/Kustomizations this plan relies on
  - flux-fleet-0.63.0                   # draft - Flux controllers roll: the GitOps apply path this plan depends on
  - flux-fleet-0.63.1                   # draft - same
  - flux-fleet-0.64.0                   # draft - same
  - talos-linux-1.14.6                  # draft - node reboots
  - etcd-timeouts-5000-500              # blocked - control-plane timing change under nine rolling Deployments
  - cilium-1.20.5                       # draft - CNI datapath: every consumer reconnects over it
  - coredns-1.50.5                      # draft - cluster DNS: every consumer re-resolves its redis Service on reconnect
  - envoy-gateway-1.10.0                # awaiting-go - edge roll hides the open-webui/affine/sure/nextcloud/immich reachability gates
  - envoy-proxy-config-distroless-v1.40.0  # blocked - same
  - envoy-proxy-config-distroless-v1.40.2  # blocked - same
  - longhorn-1.13.0                     # draft - two Longhorn PVCs are remounted here; never stack on a storage upgrade
  # The window's instrument (section 4 reads Prometheus /api/v1/query, /rules, /alerts):
  - kube-prometheus-stack-93.3.0        # draft - a same-night roll confounds the controls
  - otel-operator-0.27.2                # draft - monitoring stack, same reason
exclusive: false
capability_change: false                # Same behaviour for every consumer. 8.12 adds commands/encodings (section 1.2) that no consumer
                                        # calls and nothing exposes; no route, permission, auth, persistence or config change.
                                        # One deliberate exception inside the swap commits of legs 1 and 5: upgrade.remediation.retries goes 3 -> 0 (so Helm
                                        # cannot roll back over a v17 file), restored to 3 by an explicit follow-up commit after each leg gate (section 3);
                                        # a rollback (section 5, Script B1) keeps 0. It is a transient, reverted deviation, not a permanent config change.
autonomy_override: human-gated          # a fresh operator GO is required (banner), the sure schedule gate and the two durable-state legs
                                        # need a human reading the gate output, and legs 4/5/8/9 have attended checks.
rollback_class: git-revert              # one commit per leg, each reverted alone. The two durable legs ALSO carry a file backup with a
                                        # scratch-restore proof (section 2 g) because the 8.12 on-disk RDB format is forward-only
                                        # (section 1.2): after the new server has saved once, a git revert alone does not restart them.
backup_gate: "Completed Longhorn backup < 26h for volume tube-archivist-redis-data and for the volume behind pvc databases/redis-data (section 2 g1, runbooks/longhorn-backup-age.py exit 0); PLUS, immediately before legs 1 and 5, a fresh file backup of each durable redis (AOF tar for databases/redis, RDB snapshot for tube-archivist-redis) whose scratch-restore proof prints RESTORE_PROOF_OK on the pre-change 8.10.1 binary (section 2 g2/g3). Legs 1 and 5 do not start without both."
finding_refs: [F-7fcaa999, F-49bd6dc8, F-e3d69562, F-23bcd941, F-6d091215, F-abbae087, F-b6e91984, F-6762cdc1, F-734faac1, F-8792dba3, F-4072d262]
                                        # the nine open per-consumer "-> 8.12.0-alpine" version findings (redis, superset-redis-official,
                                        # affine-redis, open-webui, tube-archivist-redis, immich-redis, sure-redis, paperless-redis,
                                        # nextcloud-redis; policy-cli finding list --grep redis, 2026-11-30) plus F-8792dba3 (lockstep scope,
                                        # resolved by carrying all nine here) and F-4072d262 (persistent redis on 8.12 needs backup +
                                        # rollback, section 2 g and section 5). Not security-driven; no vulnerability detail is recorded here.
status: draft
review: null
window: null                            # the scheduler slots it. NEEDS a Sunday attended slot (135 min > sat-attended 70). Do not use
                                        # sun-attended:2026-12-13 (flux-oci-chart-sources) or sun-attended:2026-12-20 (postgres-digest-refresh-2026-11).
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md               # two Longhorn PVCs remounted, none deleted; rollback restore uses a scratch pod, not a PVC delete
  - docs/sops/paperless.md
  - docs/sops/immich.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-11-30"
premises:
  # Read-verb only (no exec, no curl: the premise runner refuses them; the upstream digest is checked in section 2 b).
  # Each was measured 2026-11-30 and returned the expected value.
  - id: databases-images-current
    why: >-
      `current:` claims 8.10.1-alpine on both databases redis Deployments (order redis, superset). A different
      value means Step 0 or a hand edit moved one: that leg's sed matches nothing. Drop the leg, do not force it.
      8.12.0 means it is already done.
    run: kubectl get deploy -n databases redis superset-redis-official -o jsonpath='{.items[*].spec.template.spec.containers[0].image}'
    expect_exact: redis:8.10.1-alpine redis:8.10.1-alpine
  - id: office-images-current
    why: Same, for affine (8.10.2), nextcloud, paperless and sure (order as listed).
    run: kubectl get deploy -n office affine-redis nextcloud-redis paperless-redis sure-redis -o jsonpath='{.items[*].spec.template.spec.containers[0].image}'
    expect_exact: redis:8.10.2-alpine redis:8.10.1-alpine redis:8.10.1-alpine redis:8.10.1-alpine
  - id: immich-redis-image-current
    why: Same, for immich-redis.
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: redis:8.10.1-alpine
  - id: tube-archivist-redis-image-current
    why: Same, for tube-archivist-redis.
    run: kubectl get deploy -n download tube-archivist-redis -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: redis:8.10.1-alpine
  - id: open-webui-redis-image-current
    why: Same, for the open-webui redis sidecar (rendered by the chart from redis.image.tag).
    run: kubectl get deploy -n ai open-webui-redis -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: redis:8.10.1-alpine
  - id: open-webui-app-is-a-0-13-release
    why: >-
      Leg 4 must change ONLY the sidecar tag. The app is v0.13.0 (chart 17.5.0). Any v0.13.x passes because Step 0 may
      legitimately land Renovate #505 (v0.13.5) first; section 2 j then proves git and the live StatefulSet agree, which is
      what keeps leg 4 from rolling the app. A v0.14 or other minor/major shift fails and means re-plan.
    run: kubectl get sts -n ai open-webui -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: '^ghcr\.io/open-webui/open-webui:v0\.13\.\d+$'
  - id: open-webui-chart-current
    why: >-
      Leg 4 must not carry a chart bump (its one-line render diff was measured at chart 17.5.0). If a chart major lands
      first the redis values path may move: re-plan leg 4.
    run: kubectl get hr -n ai open-webui -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: 17.5.0
  - id: open-webui-redis-default-config
    why: >-
      The sidecar runs the image defaults (no command override, no volume, RDB snapshots to the container filesystem).
      The literal prefix keeps output non-empty; a command after `cmd=` means persistence changed.
    run: kubectl get deploy -n ai open-webui-redis -o jsonpath='{"cmd="}{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: 'cmd= vols='
  - id: databases-redis-is-aof-on-pvc
    why: >-
      databases/redis is one of TWO durable instances (AOF on pvc redis-data). The leg-1 backup, the sentinel gate and the
      rollback restore all rest on this command line and this claim. If persistence changed, re-read section 1.2 and 5.
    run: kubectl get deploy -n databases redis -o jsonpath='{.spec.template.spec.containers[0].command}{" claim="}{.spec.template.spec.volumes[?(@.persistentVolumeClaim)].persistentVolumeClaim.claimName}'
    expect_exact: '["redis-server","--appendonly","yes","--save",""] claim=redis-data'
  - id: databases-redis-volume-name
    why: >-
      The Longhorn backup gate (section 2 g1) takes the PV name behind pvc databases/redis-data. A changed name means the
      volume was re-created and the gate would check the wrong volume.
    run: kubectl get pvc -n databases redis-data -o jsonpath='{.spec.volumeName}'
    expect_exact: pvc-77167e86-f960-4f51-8ec1-c79c82684b06
  - id: tube-archivist-redis-default-config-on-pvc
    why: >-
      tube-archivist-redis is the SECOND durable instance: the image's DEFAULT config (RDB snapshots, no command override)
      with /data on pvc tube-archivist-redis-data. The literal prefix keeps output non-empty.
    run: kubectl get deploy -n download tube-archivist-redis -o jsonpath='{"cmd="}{.spec.template.spec.containers[0].command}{" claim="}{.spec.template.spec.volumes[?(@.persistentVolumeClaim)].persistentVolumeClaim.claimName}'
    expect_exact: cmd= claim=tube-archivist-redis-data
  - id: tube-archivist-redis-backed-up
    why: The Longhorn backup of the RDB volume exists. Freshness (< 26 h) is asserted by the section 2 g1 gate.
    run: kubectl get backups.longhorn.io -n storage -o jsonpath='{.items[?(@.status.volumeName=="tube-archivist-redis-data")].status.state}'
    expect_contains: Completed
  - id: superset-redis-non-persistent
    why: >-
      superset-redis-official and immich-redis run `--save "" --appendonly no` with no volume: nothing durable, so a
      restart empties them and the 8.12 RDB format change cannot reach them. If persistence were turned on, the
      "no backup needed" claim for these legs is false.
    run: kubectl get deploy -n databases superset-redis-official -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no","--requirepass","$(REDIS_PASSWORD)"] vols='
  - id: immich-redis-non-persistent
    why: Same, for immich-redis.
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: affine-redis-non-persistent
    why: >-
      affine-redis is non-persistent; its repeating jobs are re-seeded by the app's own 30-second in-process cron (section
      1.6), which is why leg 3 needs no consumer restart.
    run: kubectl get deploy -n office affine-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: sure-redis-non-persistent
    why: >-
      The sure-worker restart in leg 7 is required precisely because this redis loses everything (including the
      sidekiq-cron schedule) on restart.
    run: kubectl get deploy -n office sure-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: paperless-redis-non-persistent
    why: Same reasoning for the paperless celery broker (requirepass via env, no volume).
    run: kubectl get deploy -n office paperless-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no","--requirepass","$(REDIS_PASSWORD)"] vols='
  - id: nextcloud-redis-requirepass-wrapper
    why: >-
      nextcloud-redis starts through an sh wrapper that refuses an empty REDIS_PASSWORD and runs
      `redis-server --save "" --appendonly no --requirepass`. Leg 9 relies on REDISCLI_AUTH and on the NOAUTH control.
    run: kubectl get deploy -n office nextcloud-redis -o jsonpath='{.spec.template.spec.containers[0].command}'
    expect_contains: 'exec redis-server --save'
  - id: nextcloud-redis-auth-env-from-secret
    why: >-
      REDIS_PASSWORD and REDISCLI_AUTH both come from the nextcloud-config Secret (the redis auth item). Output shows
      NAMES only, shaped so the git-history credential scan does not read it as an assignment (F-fe355b6d).
    run: kubectl get deploy -n office nextcloud-redis -o jsonpath='{"ref="}{.spec.template.spec.containers[0].env[*].valueFrom.secretKeyRef.name}{" item="}{.spec.template.spec.containers[0].env[*].valueFrom.secretKeyRef.key}'
    expect_exact: 'ref=nextcloud-config nextcloud-config item=redis-password redis-password'
  - id: recreate-strategy-single-pod-members
    why: >-
      Recreate guarantees the old server is gone before the new one starts, so no consumer can split across two servers
      during a leg (v_floor asserts exactly one pod). Order: redis, tube-archivist-redis, immich-redis, affine, nextcloud,
      paperless, sure.
    run: kubectl get deploy -n office affine-redis nextcloud-redis paperless-redis sure-redis -o jsonpath='{.items[*].spec.strategy.type}'
    expect_exact: Recreate Recreate Recreate Recreate
  - id: superset-redis-rolling-update
    why: >-
      superset-redis-official is NOT Recreate (unlike the premise above): leg 2 briefly runs two requirepass servers side by side.
      Harmless for a non-persistent broker; pinned so a drift in either direction is noticed.
    run: kubectl get deploy -n databases superset-redis-official -o jsonpath='{.spec.strategy.type}'
    expect_exact: RollingUpdate
  - id: databases-redis-recreate
    why: >-
      The two durable members MUST be Recreate:
      A RollingUpdate would run two servers on one RWO volume.
    run: kubectl get deploy -n databases redis -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: tube-archivist-redis-recreate
    why: Same, for tube-archivist-redis.
    run: kubectl get deploy -n download tube-archivist-redis -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: immich-redis-recreate
    why: Same, for immich-redis.
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: sure-worker-surge-zero
    why: >-
      Leg 7 rollout-restarts sure-worker. maxSurge 0 guarantees no second Sidekiq process registers the cron schedule
      concurrently and that its RWO volume is not double-attached.
    run: kubectl get deploy -n office sure-worker -o jsonpath='{.spec.strategy.rollingUpdate.maxSurge}'
    expect_exact: "0"
  - id: manifest-pins-current
    why: >-
      Section 3's seds are anchored on these literals; each of the eight files must hold exactly one line ENDING in
      8.10.1-alpine (the open-webui comment line ends in "is", so it is not counted; its own sed handles it). 0 = that
      leg's commit would be empty; 2 = a second pin the sed would also rewrite.
    run: grep -c "8\.10\.1-alpine$" kubernetes/apps/databases/redis/app/helmrelease.yaml kubernetes/apps/databases/superset/app/redis-deployment.yaml kubernetes/apps/ai/open-webui/app/helmrelease.yaml kubernetes/apps/download/tube-archivist/app/redis-helmrelease.yaml kubernetes/apps/media/immich/app/redis-helmrelease.yaml kubernetes/apps/office/sure/app/redis-helmrelease.yaml kubernetes/apps/office/paperless-ngx/app/redis-deployment.yaml kubernetes/apps/office/nextcloud/app/redis-deployment.yaml
    expect_matches: '(?s)^(?:\S+:1\n?){8}$'
  - id: affine-manifest-pin-current
    why: >-
      Leg 3's sed is anchored on 8.10.2-alpine, so the affine file must hold exactly one line ENDING in it.
    run: grep -c "8\.10\.2-alpine$" kubernetes/apps/office/affine/app/redis-helmrelease.yaml
    expect_matches: '(?s)^1$'
---

# redis fleet to 8.12.0-alpine: all nine consumers in one pass (supersedes redis-fleet-8.10.3 and 8.10.2)

> **A FRESH OPERATOR GO IS REQUIRED.** This plan was rewritten 2026-11-30 after the operator chose Option B (skip
> 8.10.3, one pass to 8.12.0). That choice is a scope decision, not an execution GO. No go/no-go recorded against
> `redis-fleet-8.10.2`, `redis-fleet-8.10.3` or an earlier 3-member draft of this plan_id carries over: the target
> (a minor line), the scope (nine consumers, two durable) and the rollback shape all differ. The GO for THIS plan is
> recorded via `home-operation decide` after a plan-reviewer vets it, and the executor reads it back before leg 1.

## 1. Summary & why held

### 1.1 What moves

Nine Docker Hub `redis` instances move to `8.12.0-alpine`, one commit per leg, ascending blast radius. Live list
re-derived 2026-11-30 from `kubectl get deploy -A` plus a repo grep of `redis:`/`tag:` pins (no hand list):

| Leg | Instance | Now | Persistence | Holds | Consumers | Restart cost |
|---|---|---|---|---|---|---|
| 1 | databases/redis | 8.10.1 | **AOF on PVC** (`--appendonly yes --save ""`) | nothing yet (0 keys, base file 88 B) | none | none; canary for the persisted-load path |
| 2 | databases/superset-redis-official | 8.10.1 | none, `requirepass` | celery broker + results (1444 keys, 16 clients) | superset-worker, superset-celerybeat | in-flight results lost; reconnect in-process |
| 3 | office/affine-redis | 8.10.2 | none | BullMQ queues (db4, 26 keys, 8 `bzpopmin` workers) | affine | queued jobs dropped; cron re-seeds in <= 30 s |
| 4 | ai/open-webui-redis (sidecar) | 8.10.1 | none, RDB defaults on container fs | websocket/pubsub (4 keys, 5 app connections, 2 subscribers) | open-webui-0 | brief pubsub gap; app NOT rolled |
| 5 | download/tube-archivist-redis | 8.10.1 | **RDB on PVC** (default `save 3600 1 300 100 60 10000`) | celery broker + **durable `ta:cookie`** (53 keys) | tube-archivist | none if dump.rdb reloads |
| 6 | media/immich-redis | 8.10.1 | none | BullMQ queues (66 keys, 19 workers, 83 clients) | immich-server | queued/active jobs dropped |
| 7 | office/sure-redis | 8.10.1 | none | sidekiq queues + **cron schedule (17)** + cache (1002 keys) | sure-worker, sure-web | **schedule lost, worker restart required** |
| 8 | office/paperless-redis | 8.10.1 | none, `requirepass` | celery broker + channels (12 keys) | paperless-ngx | an in-flight consume task is lost: drain first |
| 9 | office/nextcloud-redis | 8.10.1 | none, `requirepass` | PHP sessions, mail cache, locks (674 keys) | nextcloud, notify-push, nextcloud-cron | **every logged-in user signed out** |

`oc8-redis` (ai) runs `redis:7-alpine` from the oc8 chart and `redisinsight` is an operator client: neither is in
scope (not on the 8.10 line, no `8.12.0` finding).

The tag stays in git as `8.12.0-alpine` (house convention, Renovate-tracked); the DIGEST is enforced at execution:
section 2 b verifies the registry still serves the pinned index/amd64 digests and section 4's fleet control proves all nine
running pods report the same image bytes.

### 1.2 Upstream evidence (8.10.1 / 8.10.2 -> 8.12.0)

- Release `8.12.0` (published 2026-11-22; Docker Hub `8.12.0-alpine` last pushed 2026-11-24T06:06Z, amd64 manifest
  unchanged since the 2026-11-23 push). Major changes are **additive**: compressed bitmaps (`bitmap-default-roaring`,
  disabled by default), a B+ tree encoding for large sorted sets, new commands (set-member TTLs, `ZMOVE` family and
  others). Behaviour changes are RediSearch-only (not used here) plus `SLOWLOG GET` gaining a field and Lua scripts with very
  deep string patterns failing with `pattern too complex`; none of BullMQ/ioredis, Sidekiq/redis-client, celery/kombu,
  phpredis, socket.io's redis adapter parses SLOWLOG or relies on that. No changed default for `save`/`appendonly`/`requirepass`.
- **RDB format is forward-only**: `RDB_VERSION` is 15 at tag 8.10.1 and 17 at tag 8.12.0 (planning read of `src/rdb.h`), and
  8.10.1's loader refuses a newer file ("Can't handle RDB format version"). A file WRITTEN by 8.12 therefore cannot be
  loaded by the 8.10.1 binary a `git revert` brings back. This is why the two durable instances carry a backup with a
  restore proof (section 2 g) and a restore-based rollback (section 5), and why a bare "pod Ready" gate is not accepted
  for them (section 4 legs 1 and 5). Measured 2026-11-30: databases/redis' AOF base file is `REDIS0012`; tube-archivist's
  `dump.rdb` is rewritten on every `save` rule and on shutdown, so it WILL be v17 after the first save by the new server.
- 8.12 also REWRITES v14/v15 listpacks on load (`rdbUpgradeListpack` in `rdb.c`, `RDB_VERSION_COMPACT_BACKLEN_MIN/MAX` = 14/15).
  The g4 forward-load exercises that path only if the tube-archivist dump holds listpack-encoded hash/zset/list values, so `fwd_proof`
  PRINTS a required line from the scratch 8.12 server: `FWD_ENCODING_COVERAGE: <count type:encoding ...>` (an `OBJECT ENCODING` sample of up to
  200 keys), then `FWD_LISTPACK_COVERED` or `FWD_LISTPACK_NOT_COVERED`. An empty sample fails closed (FWD_LOAD_FAIL). Copy the
  coverage line into the window notes; on NOT_COVERED the tested surface is strings-only and FWD_LOAD_OK_RDB must not be read as proof
  of listpack conversion.
- The eight non-persistent instances (including the open-webui sidecar and affine) write no file, so the
  format change cannot reach them; their rollback is a plain revert plus consumer re-attach.
- Not security-driven (coverage `security_evidence []`). Item-level vulnerability detail, if any, stays in the DB
  (`docs/sops/vulnerability-disclosure.md`).

### 1.3 Why held, per member

All nine are PLAN lane. Reasons that are real: durable-state forward-only format (legs 1, 5); user sign-out (leg 9);
silent loss of the sure cron schedule (leg 7); dropped queued jobs (legs 3, 6, 8, 2). Reasons that are NOT: the
`*immich*` rule's DB-migration reason does not apply to immich-redis (policy has a dedicated `*immich-redis*` rule).
The lockstep grouping (F-8792dba3) is satisfied by carrying every consumer here: coverage 2026-11-30 shows all nine
`PLAN`, reason "plan exists: redis-fleet-8.12.0".

### 1.4 The trap: Sure's cron schedule

`sure-redis` is non-persistent. Sure's recurring jobs (bank sync, market data, cleanups; `SCARD cron_jobs:default` =
**17** on 2026-11-30, e.g. `cron_job:default:sync_all_accounts`) live ONLY in that redis and are written ONLY at Sidekiq
startup (sidekiq-cron `config.on(:startup) { ... load_schedule }`). Swapping the redis under a running `sure-worker`
leaves a healthy worker with an **empty schedule**: no error, no alert, pods Ready. Leg 7 restarts `sure-worker` after the
new redis is Ready and section 4 asserts the count returns to the section 2 baseline, with the `0` read before the restart
recorded as an observation.

### 1.5 Nextcloud redis auth path (unchanged)

`sh -c` wrapper: exits if `REDIS_PASSWORD` is empty, then `exec redis-server --save "" --appendonly no --requirepass
"$REDIS_PASSWORD"`; `REDIS_PASSWORD` and `REDISCLI_AUTH` come from Secret `nextcloud-config` (item `redis-password`). The
image swap touches none of it. Leg 9 proves it (authenticated round trip AND an unauthenticated `NOAUTH` control). The
restart signs every user out: **accepted interruption** (SD-11, policy rule `*nextcloud-redis*`), announced before the window.

### 1.6 open-webui sidecar and affine (carried over)

open-webui: only the sidecar tag changes. The app re-attaches in-process (`socketio.AsyncRedisManager` plus a
`redis_event_listener()` `while True` retry loop, read at v0.13.0); that is source reading, so leg 4 MEASURES it (client and
subscriber counts return) and names the fallback (`kubectl rollout restart sts/open-webui -n ai`, image and DB unchanged).
affine: a wipe self-heals because the repeating jobs are seeded by in-process `@Cron(EVERY_30_SECONDS)` handlers; leg 3
waits for workers and the db4 keyspace to return, with a `rollout restart deploy/affine` fallback (state lives in affine-pg).

## 2. Pre-checks

**HARD PRECONDITION: Renovate PR #590 ("update redis to v8.12.0", OPEN and mergeable 2026-11-30) must not be merged.** It edits the same nine files one line each. Merged,
it swaps the two durable instances to 8.12.0 with no backup, no forward-load proof and the default `upgrade.remediation.retries: 3` (Helm could roll a failed 8.12 start back
over a v17 file), breaks every sed here (they match 8.10.x) and makes `leg_push`'s rebase conflict. Close it before the window (operator action), or merge it only as part of
this plan, never before or during it. `pr590_ok` (section 2 a) asserts it and `leg_gate` re-runs it live before every leg and push. Any other redis bump PR is the same hazard.

```bash
cd /Users/mu/code/cberg-home-nextgen
# helpers used from here on. Shell state does NOT survive separate tool calls: re-define them (and re-read T0/BASE) in each call.
kx()  { local ns=$1 d=$2; shift 2; kubectl exec -n "$ns" deploy/"$d" -- "$@"; }
kxi() { local ns=$1 d=$2; shift 2; kubectl exec -i -n "$ns" deploy/"$d" -- "$@"; }
umask 077                               # every file below is owner-only: the TA backup contains the ta:cookie login cookie
BK="$HOME/.local/state/redis-fleet812-bk"; mkdir -p "$BK"; chmod 700 "$BK"   # DURABLE (not /tmp: macOS clears it and rollback depends on these files)

# ---- MARKER MECHANISM (design rule of this plan). A gate that only PRINTS (an echo, an `exit 1` in a subshell, "a STOP line means do not
# paste the rest") cannot stop the NEXT command of a paste-block. So every proof writes a marker file under $BK ONLY on success (after deleting
# any stale one at its start), and leg_gate / leg_commit (section 3) REFUSE to commit without the fresh, matching markers. Marker file =
# "<epoch> <sha256 of the backup file the proof read | none>". Names: proof.pre-a|pre-b|pre-e|pre-f2|pre-sure|pre-j, proof.g1, proof.g2
# (RDB restore proof), proof.g3 (AOF restore proof), proof.g4rdb / proof.g4aof (forward-load), proof.leg1-gate / proof.leg5-gate (section 4).
proof_clear() { rm -f "$BK/proof.$1.ok"; }
proof_mark() {   # proof_mark <name> <file|-> [expected-sha]: rc 1 and NO marker if the file is missing/empty or no longer has expected-sha
  local f=$2 want=${3:-} sha=none
  if [ "$f" != - ]; then
    [ -s "$f" ] || return 1
    sha=$(shasum -a 256 "$f" | awk '{print $1}'); [ -n "$sha" ] || return 1
    [ -z "$want" ] || [ "$want" = "$sha" ] || return 1
  fi
  printf '%s %s\n' "$(date -u +%s)" "$sha" > "$BK/proof.$1.ok"
}
proof_fresh() {  # proof_fresh <name>: the marker exists and is <= G1_MAX_MIN minutes old (default 240 = one window). Prints LEG_REFUSED_<reason>.
  local m="$BK/proof.$1.ok" ep sha age
  [ -s "$m" ] || { echo "LEG_REFUSED_MISSING_$1"; return 1; }
  read -r ep sha < "$m"
  age=$(( ( $(date -u +%s) - ${ep:-0} ) / 60 ))
  [ "${ep:-0}" -gt 0 ] 2>/dev/null && [ "$age" -ge 0 ] && [ "$age" -le "${G1_MAX_MIN:-240}" ] || { echo "LEG_REFUSED_STALE_$1 (age ${age} min, max ${G1_MAX_MIN:-240})"; return 1; }
}
proof_matches() {  # proof_matches <name> <backup-file>: the marker's sha equals the file's CURRENT sha256 and the marker is not older than the file
  local m="$BK/proof.$1.ok" ep sha cur mt
  { [ -s "$m" ] && [ -s "$2" ]; } || { echo "LEG_REFUSED_MISSING_$1"; return 1; }
  read -r ep sha < "$m"; cur=$(shasum -a 256 "$2" | awk '{print $1}'); mt=$(stat -f %m "$2")
  { [ -n "$cur" ] && [ "$cur" = "$sha" ]; } || { echo "LEG_REFUSED_BACKUP_CHANGED_$1"; return 1; }
  [ "${ep:-0}" -ge "${mt:-1}" ] 2>/dev/null || { echo "LEG_REFUSED_OLDER_THAN_BACKUP_$1"; return 1; }
}
pre_gate() {     # pre_gate <name> <command...>: clears proof.pre-<name>, runs the command, marks ONLY on rc 0. Its output is the evidence.
  local n=$1; shift; proof_clear "pre-$n"
  "$@" && proof_mark "pre-$n" - && echo "PRE_OK_$n"
}
leg_valid() {    # the ONLY accepted leg ids. `LEG` is local to leg_run, so a bare `leg_push` in a fresh shell has none: refuse instead of running generic gates
  case "$1" in 1|2|3|4|5|6|7|8|9|1b|5b) return 0;; *) echo "LEG_REFUSED_UNKNOWN_LEG [$1] (valid: 1-9, 1b, 5b; re-run as: LEG=N leg_push)"; return 1;; esac
}
pr590_ok() {     # Renovate PR #590 "update redis to v8.12.0" edits all nine files this plan edits (one line each). MERGED = it bypasses the backup, the forward-load
                 # proof and retries 0 on the two durable instances, breaks every sed here (they match 8.10.x) and makes leg_push's rebase conflict. OPEN/CLOSED pass.
  local s; s=$(gh pr view 590 --json state --jq .state 2>/dev/null)
  case "$s" in OPEN|CLOSED) echo "PR590_NOT_MERGED state=$s";; *) echo "LEG_REFUSED_PR590_STATE_[$s] (MERGED or unreadable: do NOT proceed; re-plan, the fleet moved outside this plan)"; return 1;; esac
}
find "$BK" -maxdepth 1 -name 'proof.*.ok' -delete          # a NEW window starts with no marker from an earlier one (rollback markers rb.* are kept)

# a) premises (read-only, fail closed). PASS prints PRE_OK_a (the marker every leg requires); no PRE_OK_a = no leg can commit.
pre_gate a .venv/bin/python3 runbooks/plan-premises.py redis-fleet-8.12.0 --require-premises
#    PRECONDITION (hard): Renovate PR #590 must NOT be merged (see the note above this block). pr590_ok prints PR590_NOT_MERGED state=OPEN|CLOSED; leg_gate re-runs it live
#    before every leg and every push, so a merge between this check and a leg is caught too. Close #590 before the window (operator action) unless it is merged AS this plan.
pr590_ok

# b) target tag exists, cooldown satisfied, AMD64 manifest and the INDEX digest are what this plan was vetted against.
#    PASS prints AGE_OK, DIGEST_MATCH (amd64), then PRE_OK_b (marker). Anything else is a STOP: no PRE_OK_b = no leg can commit.
WANT_AMD64=sha256:bf33e63600ae8240c9f8b553c8fae427550dae17042bc24b06bbe06d3057c9bc
WANT_INDEX=sha256:5af80107c1eeecb484a2269b80a26d12bfa6521787da4663bd9f19f60a163483
check_b() {
  local TOKEN GOT_INDEX
  TOKEN=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/redis:pull" | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])')
  GOT_INDEX=$(curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" https://registry-1.docker.io/v2/library/redis/manifests/8.12.0-alpine | grep -i '^docker-content-digest' | tr -d '\r' | awk '{print $2}')
  [ -n "$GOT_INDEX" ] || { echo "INDEX_FETCH_FAILED (empty registry index digest: fail closed)"; return 1; }
  echo "$GOT_INDEX" > /tmp/redis-fleet812-index
  [ "$GOT_INDEX" = "$WANT_INDEX" ] && echo INDEX_MATCH || echo "INDEX_MOVED got=$GOT_INDEX (benign ONLY if the amd64 check below still matches: re-record it, section 4 compares against what you wrote)"
  curl -s https://hub.docker.com/v2/repositories/library/redis/tags/8.12.0-alpine | WANT_AMD64="$WANT_AMD64" python3 -c '
import sys, json, os, datetime as d
try:
    j = json.load(sys.stdin); t = j["last_updated"]
    amd = [i["digest"] for i in j["images"] if i.get("architecture") == "amd64" and i.get("os") == "linux"]
except Exception:
    print("FETCH_FAILED redis"); sys.exit(1)
a = (d.datetime.now(d.timezone.utc) - d.datetime.fromisoformat(t.replace("Z", "+00:00"))).total_seconds() / 3600
print(("AGE_OK" if a >= 48 else "TOO_NEW"), round(a, 1), "h", t, "AMD64", amd)
match = amd == [os.environ["WANT_AMD64"]]
print("DIGEST_MATCH" if match else "STOP_DIGEST_CHANGED amd64=%s" % amd)
sys.exit(0 if (a >= 48 and match) else 1)'
}
pre_gate b check_b                      # the function's rc is the python verdict (last command of the function)
#    Measured 2026-11-30: last_updated 2026-11-24T06:06:31Z, amd64 bf33e636...3057c9bc, registry index 5af80107...163483 (an earlier
#    read of the same tag on 2026-11-24 saw index ff55e252: another architecture was re-pushed, amd64 identical, so the index
#    alone moving is benign and the amd64 manifest is the real pin). Negative control: WANT_AMD64=sha256:deadbeef prints
#    STOP_DIGEST_CHANGED, exits 1 and no PRE_OK_b/marker is written. FAILS as TOO_NEW, STOP_DIGEST_CHANGED (re-read section 1.2, re-pin), FETCH_FAILED.

# c) nothing newer superseding the target. EXPECT EXACTLY: 8.12.0 -> 200, 8.12.1 -> 404, 8.14.0 -> 404
for t in 8.12.0-alpine 8.12.1-alpine 8.14.0-alpine; do
  curl -s -o /dev/null -w "$t -> %{http_code}\n" https://hub.docker.com/v2/repositories/library/redis/tags/$t
done
#    Measured 2026-11-30: 200 / 404 / 404. FAILS as 8.12.0 -> 404 (withdrawn) or a newer tag -> 200 (refresh this plan).

# d) Flux sane
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
#    PASS: header line only (or unrelated rows you have explained).

# e) this plan is alone in its slot, and Step 0 of THIS window did not land something that confounds section 4.
ME=redis-fleet-8.12.0
check_e() {
  [ -n "$SLOT" ] || { echo "SLOT_UNSET: set SLOT to the window stamped on this plan"; return 1; }
  python3 runbooks/maintenance-plan.py --json --skip-coverage | SLOT="$SLOT" ME="$ME" python3 -c '
import sys, json, os
d = json.load(sys.stdin)
got = d.get("scheduled", {}).get(os.environ["SLOT"])
if got is None: print("SLOT_NOT_FOUND", os.environ["SLOT"]); sys.exit(1)
others = [p for p in got if p != os.environ["ME"]]
ok = os.environ["ME"] in got and not others
print("SLOT_CLEAR" if ok else "SLOT_SHARED %s" % others); sys.exit(0 if ok else 1)'
}
pre_gate e check_e                      # PRE_OK_e only after SLOT_CLEAR
#    PASS: SLOT_CLEAR then PRE_OK_e. FAILS as SLOT_SHARED [...] (STOP, see conflicts_with) or SLOT_NOT_FOUND (plan not stamped / wrong key); no marker, so no leg commits.
#    `scheduled` is keyed on the plan's `window:` field and lists every non-exempt status, so `ME in got` only holds after the
#    reviewer/scheduler has stamped `window:` and while the plan's status stays in that stamped state. SLOT_NOT_FOUND on a plan whose
#    status or window was changed since stamping is a stamping problem, not drift in the slot's other plans: fix the stamp, re-run.
flux get helmreleases -n monitoring kube-prometheus-stack     # a same-night bump = STOP (section 4 reads Prometheus)
kubectl get deploy -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name}{"\t"}{.spec.template.spec.containers[*].image}{"\n"}{end}' | grep 'redis:8\.'
#    Record the list. All nine must still read their section 1.1 "Now" tags; an 8.12.0 here means Step 0 or someone moved it: re-plan.

# f) BASELINE (record every number; section 4 compares). [2026-11-30 values in brackets]
for x in databases/redis databases/superset-redis-official download/tube-archivist-redis media/immich-redis \
         office/nextcloud-redis office/paperless-redis office/sure-redis office/affine-redis ai/open-webui-redis; do
  ns=${x%/*}; d=${x#*/}
  echo "## $x $(kx $ns $d sh -c 'redis-cli info server | grep ^redis_version; redis-cli info clients | grep ^connected_clients; redis-cli dbsize' | tr '\r\n' '  ')"
done
#    [redis 1 client/0 keys · superset 16/1444 · tube-archivist 6/53 · immich 83/66 · nextcloud 14/674 · paperless 20/12 ·
#     sure 12/1002 · affine 14/0 (its keys are in db4) · open-webui-redis 6/4]. Floors-with-slack, not exact.
proof_clear pre-sure
kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r' | tee /tmp/redis-fleet812-sure-cron          # [17]
if [ "$(cat /tmp/redis-fleet812-sure-cron)" -ge 11 ] 2>/dev/null && proof_mark pre-sure -; then echo SURE_BASELINE_OK; else proof_clear pre-sure; echo SURE_BASELINE_BROKEN; fi
#    PASS: SURE_BASELINE_OK (floor 11 = the 2026-11-02 count; writes the marker leg 7 requires). FAILS as SURE_BASELINE_BROKEN: the schedule is ALREADY
#    empty or short; fix first (rollout restart sure-worker, re-read), then re-run this block to re-baseline: leg 7 REFUSES (LEG_REFUSED_MISSING_pre-sure) until it passes.
kx download tube-archivist-redis redis-cli exists ta:cookie                                                         # [1]
kx media immich-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"'                                       # [19]
kx office affine-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"; redis-cli -n 4 dbsize'              # [8, 26]
kx ai open-webui-redis sh -c 'redis-cli client list | grep -c "addr=10\."; redis-cli client list | grep -c "cmd=subscribe"'   # [5, 2]
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8080/api/version').read())" | tee /tmp/redis-fleet812-owui-version
kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.startTime}{" restarts="}{.status.containerStatuses[0].restartCount}{"\n"}' | tee /tmp/redis-fleet812-owui0
#    nextcloud-redis AUTH control BEFORE the roll, so the post-roll NOAUTH result is not first-time evidence
kx office nextcloud-redis sh -c 'env -u REDISCLI_AUTH redis-cli ping; redis-cli ping'                              # [NOAUTH Authentication required. / PONG]
#    durable-state baselines
kx databases redis sh -c 'redis-cli info persistence | grep -E "^(aof_enabled|loading|aof_last_write_status|aof_last_bgrewrite_status|aof_rewrites|aof_last_rewrite_time_sec):"; ls -l /data/appendonlydir; head -c 9 /data/appendonlydir/*base.rdb; echo'
#    [aof_enabled:1 loading:0 both statuses ok; appendonly.aof.1.base.rdb appendonly.aof.1.incr.aof appendonly.aof.manifest; REDIS0012]
kx download tube-archivist-redis sh -c 'redis-cli info persistence | grep -E "^(loading|rdb_last_bgsave_status|rdb_changes_since_last_save):"; head -c 9 /data/dump.rdb; echo'
#    [loading:0 rdb_last_bgsave_status:ok; dump.rdb magic REDIS0015 on 8.10.1]

# f2) CONSUMER BASELINE: the "not restarted" criterion of every leg compares against this file.
T0=$(date -u +%s); echo "$T0" > /tmp/redis-fleet812-T0; echo "T0=$T0"
BASE=/tmp/redis-fleet812-consumers-$T0.txt
#   In every later call:  T0=$(cat /tmp/redis-fleet812-T0); BASE=/tmp/redis-fleet812-consumers-$T0.txt
#   and re-define the helpers (proof_clear, proof_mark, proof_fresh, proof_matches, pre_gate, cons_snap, wait_img, v_floor, v_rt, v_cons, v_fleet, leg_gate, leg_commit, leg_push, leg_run and the legN_edit/leg7_post functions, drain_gate and the helpers it calls, rdb_backup, aof_backup, fwd_proof, g1_run..g4_run, ready_for_legs, retries_restore, pin_of, rec_pin, pin_cached, index_unchanged, pre_binary_ok, magic_le15, hr_ready, durable_img, durable_live, leg5_pin, g1_run, bull_counts, celery_depth, nc_occ_procs, check_b, leg_valid, pr590_ok),
#   `umask 077`, and BK="$HOME/.local/state/redis-fleet812-bk" (mode 700; backups chmod 600).
cons_snap() {   # prints: ns/pod restartCount startTime, one line per consumer pod
  for x in databases/superset-worker databases/superset-celerybeat download/tube-archivist media/immich-server \
           office/paperless-ngx office/nextcloud office/sure-web office/affine; do
    ns=${x%/*}; d=${x#*/}
    sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
    kubectl get pod -n $ns -l "$sel" -o json | python3 -c '
import sys, json
for p in json.load(sys.stdin)["items"]:
    if p["metadata"].get("deletionTimestamp") or p["status"].get("phase") != "Running": continue
    r = sum(c.get("restartCount", 0) for c in p["status"].get("containerStatuses", []))
    print(sys.argv[1] + "/" + p["metadata"]["name"], r, p["status"]["startTime"])' "$ns"
  done
}
proof_clear pre-f2
cons_snap > "$BASE"; cat "$BASE"
if [ "$(wc -l < "$BASE" | tr -d ' ')" -ge 8 ] && proof_mark pre-f2 -; then echo BASELINE_OK; else proof_clear pre-f2; echo BASELINE_INCOMPLETE; fi
#    >= 8 lines (one per consumer Deployment; cons_snap returns exactly 8 today, so this floor is INTENTIONAL: one missing pod blocks the window, extra Running pods only add lines) then BASELINE_OK (marker). An empty baseline would make v_cons pass unchecked: BASELINE_INCOMPLETE = STOP, and
#    every leg REFUSES (LEG_REFUSED_MISSING_pre-f2) until this block is re-run and passes.
#    sure-worker and open-webui-0 are deliberately NOT in the set (restarted on purpose / asserted by their own leg gates).

# g1) Longhorn backups fresh (< 26 h) for BOTH durable volumes: ground truth is the newest Completed Backup CR.
#     g1_run is the FIRST link of the fail-closed chain `ready_for_legs` (end of section 2 g4); a stale/missing backup returns 1 and the chain stops.
g1_run() {
  proof_clear g1
  python3 runbooks/longhorn-backup-age.py tube-archivist-redis-data pvc-77167e86-f960-4f51-8ec1-c79c82684b06 --max-hours 26 && proof_mark g1 - || { echo "ABORT_NO_FRESH_BACKUP"; return 1; }
}
# rec_pin: record, BEFORE any leg, the digest the RUNNING 8.10.1 durable pods use. The tag redis:8.10.1-alpine was re-pushed on Docker Hub (nodes hold
# index becdda6c..., Hub serves ef216d85...), so rollback pod B2 pulls this digest, never the tag.
pin_of() {       # pin_of <ns> <deploy>: prints sha256:<64 hex> of the single running pod, only if it still runs redis:8.10.1-alpine
  local id img
  id=$(kubectl get pod -n $1 -l app.kubernetes.io/instance=$2 -o jsonpath='{.items[0].status.containerStatuses[0].imageID}') || return 1
  img=$(kubectl get pod -n $1 -l app.kubernetes.io/instance=$2 -o jsonpath='{.items[0].status.containerStatuses[0].image}') || return 1
  [ "$img" = docker.io/library/redis:8.10.1-alpine ] || { echo "PIN_NOT_8_10_1 $1/$2 image=[$img]" >&2; return 1; }
  printf '%s' "$id" | grep -Eq '^docker\.io/library/redis@sha256:[0-9a-f]{64}$' || { echo "PIN_BAD_IMAGEID $1/$2 [$id]" >&2; return 1; }
  printf '%s\n' "${id#docker.io/library/redis@}"
}
rec_pin() {
  local A B
  rm -f "$BK/redis-8.10.1.digest"; proof_clear pin
  A=$(pin_of databases redis) && B=$(pin_of download tube-archivist-redis) || { echo PIN_FAIL_STOP; return 1; }
  [ "$A" = "$B" ] || { echo "PIN_SPLIT_STOP databases=$A download=$B"; return 1; }
  printf '%s\n' "$A" > "$BK/redis-8.10.1.digest" && echo "PIN_RECORDED $A" || return 1
  # a failed cache check DELETES the digest file and writes no proof.pin: leg_gate (legs 1 and 5) requires BOTH, so a print-only PIN_NOT_CACHED_STOP cannot be walked past
  pin_cached "$A" && proof_mark pin - || { rm -f "$BK/redis-8.10.1.digest"; proof_clear pin; return 1; }
}
pin_cached() {   # pin_cached <sha256:digest>: EVERY node must hold the rollback image locally. Hub no longer serves it under the tag, and B2's restore pod lands on whichever
                 # node Longhorn attaches the volume to; an uncached node = RESTORE_POD_NOT_READY_STOP with the release suspended and scaled to 0. Fails closed on empty listings.
  local ip n=0
  for ip in $(kubectl get nodes -o jsonpath='{.items[*].status.addresses[?(@.type=="InternalIP")].address}'); do
    n=$((n+1))
    talosctl -n "$ip" image list 2>/dev/null | awk '{print $2}' | grep -qxF "docker.io/library/redis@$1" || { echo "PIN_NOT_CACHED_STOP node=$ip digest=$1 (B2 could not pull it: do NOT start a durable leg)"; return 1; }
  done
  [ "$n" -ge 3 ] && echo "PIN_CACHED_ON_ALL_NODES n=$n" || { echo "PIN_CACHED_NODE_COUNT_STOP n=$n"; return 1; }
}
#    PASS (when the chain runs it): two FRESH lines, exit 0, marker written (measured 2026-11-30: both 1.9 h FRESH via backup-cr). The second argument is the PV name behind
#    pvc databases/redis-data (premise databases-redis-volume-name), not the PVC name. FAILS as a STALE line, "ERROR: no Longhorn
#    volume named ..." (rc 2) or ABORT_NO_FRESH_BACKUP: STOP. (Daily job: CronJob storage/daily-backup-all-volumes 23:00 UTC.)
```

### 2 g2/g3. File backups with a RESTORE PROOF (F-4072d262): run now, and again right before legs 1 and 5

A backup that was never restored is a hope. Each function (1) writes a sentinel key (a unique epoch value) so the proof
can tell "my snapshot" from "an old file", (2) takes the backup from the LIVE server, (3) copies it to the Mac, (4) loads
that copy into a SCRATCH redis started inside the same pod on port 6390/6391 (pod `/tmp` only, no PVC path is touched, the
scratch server is the pre-change 8.10.1 binary, i.e. exactly the binary a rollback would start) and reads the data back,
(5) only on a match renames `.new` to the final file. Output must be exactly `RESTORE_PROOF_OK`; anything else leaves the
previous good file in place and is a STOP for that leg. Run by the plan author against a local redis on 2026-11-30 (RDB v14
dump and an AOF directory restored into scratch servers: dbsize, `ta:cookie` and sentinel all read back). NOT re-run live (round 7 verified only the seds): residual risk, not a verification.

```bash
pre_binary_ok() {   # pre_binary_ok <ns> <deploy>: the LIVE pod is still the 8.10.1 server. A backup taken from an 8.12 server holds v17 data an 8.10.1 rollback cannot load.
  kx $1 $2 redis-cli info server 2>/dev/null | tr -d '\r' | grep -qx 'redis_version:8.10.1' || { echo "BACKUP_REFUSED_LIVE_NOT_8_10_1 $1/$2 (re-pasting a backup step after the swap would overwrite the only rollback file)"; return 1; }
}
magic_le15() {      # magic_le15 <9-char magic>: REDIS00NN with NN <= 15 (the 8.10.1 server writes RDB v12-v15; 0017 is the 8.12 format)
  local v n=${1#REDIS}
  case "$n" in [0-9][0-9][0-9][0-9]) ;; *) return 1;; esac
  v=$(printf '%s' "$n" | sed 's/^0*//'); [ "${v:-0}" -le 15 ]
}
rdb_backup() {   # rdb_backup <ns> <deploy> <final-file> <must-exist-key>      (tube-archivist-redis: key ta:cookie)
  local ns=$1 d=$2 out=$3 key=$4 S PRE POST RSZ LSZ RES SD SK SS LO HI
  pre_binary_ok $ns $d || return 1        # BEFORE any marker is cleared or any file is written: a refused re-paste leaves the good backup and its markers intact
  proof_clear g2; proof_clear g4rdb       # a new backup invalidates BOTH the old restore proof and any forward-load proof of the old file
  S=$(date -u +%s)
  kx $ns $d redis-cli set __fleet812_sentinel "$S" >/dev/null || { echo BACKUP_FAIL_SENTINEL; return 1; }
  PRE=$(kx $ns $d redis-cli dbsize | tr -d ' \r')
  # Live dbsize is sampled again AFTER the scratch load (POST). The snapshot was taken between the two samples, and tube-archivist
  # keeps writing/expiring celery-task-meta keys, so exact equality with PRE is not a valid test (it aborted spuriously).
  RSZ=$(kx $ns $d sh -c 'rm -f /tmp/fleet812-pre.rdb; redis-cli --rdb /tmp/fleet812-pre.rdb >/dev/null 2>&1; wc -c < /tmp/fleet812-pre.rdb' | tr -d ' \r')
  kubectl exec -n $ns deploy/$d -- cat /tmp/fleet812-pre.rdb > "$out.new"
  LSZ=$(wc -c < "$out.new" | tr -d ' ')
  echo "sentinel=$S dbsize=$PRE remote=$RSZ local=$LSZ magic=$(head -c 9 "$out.new")"
  [ -n "$RSZ" ] && [ "$RSZ" = "$LSZ" ] && [ "$LSZ" -gt 0 ] || { echo BACKUP_FAIL_COPY; return 1; }
  magic_le15 "$(head -c 9 "$out.new")" || { echo "BACKUP_FAIL_MAGIC_TOO_NEW [$(head -c 9 "$out.new")]: not an 8.10.1-loadable dump; the old good file is untouched"; rm -f "$out.new"; return 1; }
  kxi $ns $d sh -c 'rm -rf /tmp/fleet812-proof; mkdir -p /tmp/fleet812-proof; cat > /tmp/fleet812-proof/pre.rdb' < "$out.new"
  RES=$(kx $ns $d sh -c 'redis-server --port 6390 --dir /tmp/fleet812-proof --dbfilename pre.rdb --save "" --appendonly no --daemonize yes >/dev/null; for i in $(seq 1 30); do [ "$(redis-cli -p 6390 info persistence | grep -c "^loading:0")" = 1 ] && break; sleep 1; done; echo "dbsize=$(redis-cli -p 6390 dbsize) key=$(redis-cli -p 6390 exists '"$key"') sentinel=$(redis-cli -p 6390 get __fleet812_sentinel)"; redis-cli -p 6390 shutdown nosave >/dev/null 2>&1; rm -rf /tmp/fleet812-proof /tmp/fleet812-pre.rdb' | tr -d '\r')
  POST=$(kx $ns $d redis-cli dbsize | tr -d ' \r')
  SD=$(printf '%s' "$RES" | sed -n 's/^dbsize=\([0-9]*\) key=.*/\1/p')
  SK=$(printf '%s' "$RES" | sed -n 's/.* key=\([0-9]*\) sentinel=.*/\1/p')
  SS=$(printf '%s' "$RES" | sed -n 's/.* sentinel=\([0-9]*\)$/\1/p')
  echo "scratch: $RES   live dbsize pre=$PRE post=$POST   want: key=1 sentinel=$S dbsize within [min(pre,post)-10, max(pre,post)+10]"
  LO=$PRE; HI=$POST; [ "$POST" -lt "$PRE" ] 2>/dev/null && { LO=$POST; HI=$PRE; }
  # The sentinel (unique epoch) and the must-exist key are the real proof; dbsize only has to be plausible (+-10 keys of churn).
  if [ -n "$SD" ] && [ -n "$LO" ] && [ -n "$HI" ] && [ "$SK" = 1 ] && [ "$SS" = "$S" ] && [ "$SD" -ge $((LO-10)) ] && [ "$SD" -le $((HI+10)) ]; then
    chmod 600 "$out.new"; mv "$out.new" "$out"; echo "$S" > "$out.sentinel"; echo "$SD" > "$out.dbsize"
    proof_mark g2 "$out" && echo RESTORE_PROOF_OK || { echo RESTORE_PROOF_FAIL; return 1; }       # the marker is written LAST, only on success
  else echo RESTORE_PROOF_FAIL; return 1; fi
}
aof_backup() {   # aof_backup <ns> <deploy> <final-tar>        (databases/redis)
  local ns=$1 d=$2 out=$3 S PRE RES MAGIC
  pre_binary_ok $ns $d || return 1        # BEFORE any marker is cleared or any file is written
  proof_clear g3; proof_clear g4aof
  S=$(date -u +%s)
  kx $ns $d redis-cli set __fleet812_sentinel "$S" >/dev/null || { echo BACKUP_FAIL_SENTINEL; return 1; }
  sleep 3                                             # appendfsync everysec: let the sentinel reach the incr file
  PRE=$(kx $ns $d redis-cli dbsize | tr -d ' \r')
  MAGIC=$(kx $ns $d sh -c 'head -c 9 /data/appendonlydir/*base.rdb' | tr -d '\r')
  [ -n "$MAGIC" ] && [ "$(printf '%s\n' "$MAGIC" | grep -c .)" = 1 ] && magic_le15 "$MAGIC" || { echo "BACKUP_FAIL_BASE_MAGIC [$MAGIC]: not exactly one base file at v<=15"; return 1; }   # the .magic sidecar is only ever written from a verified-old base
  kubectl exec -n $ns deploy/$d -- tar -cf - -C /data appendonlydir > "$out.new"
  echo "sentinel=$S dbsize=$PRE base_magic=$MAGIC tar_entries=$(tar -tf "$out.new" | wc -l | tr -d ' ')"
  tar -tf "$out.new" | grep -q 'appendonly.aof.manifest' || { echo BACKUP_FAIL_TAR; return 1; }
  kxi $ns $d sh -c 'rm -rf /tmp/fleet812-proof; mkdir -p /tmp/fleet812-proof; tar -xf - -C /tmp/fleet812-proof' < "$out.new"
  RES=$(kx $ns $d sh -c 'redis-server --port 6391 --dir /tmp/fleet812-proof --appendonly yes --appenddirname appendonlydir --save "" --daemonize yes >/dev/null; for i in $(seq 1 30); do [ "$(redis-cli -p 6391 info persistence | grep -c "^loading:0")" = 1 ] && break; sleep 1; done; echo "dbsize=$(redis-cli -p 6391 dbsize) sentinel=$(redis-cli -p 6391 get __fleet812_sentinel)"; redis-cli -p 6391 shutdown nosave >/dev/null 2>&1; rm -rf /tmp/fleet812-proof' | tr -d '\r')
  echo "scratch: $RES   want: dbsize=$PRE sentinel=$S"
  if [ "$RES" = "dbsize=$PRE sentinel=$S" ]; then chmod 600 "$out.new"; mv "$out.new" "$out"; echo "$S" > "$out.sentinel"; echo "$PRE" > "$out.dbsize"; echo "$MAGIC" > "$out.magic"
    proof_mark g3 "$out" && echo RESTORE_PROOF_OK || { echo RESTORE_PROOF_FAIL; return 1; }
  else echo RESTORE_PROOF_FAIL; return 1; fi
}
# SHELL SAFETY: nothing in section 2 g2..g4 or section 3 calls `exit` any more: every gate is a FUNCTION that `return 1`s, so an interactive zsh/bash is
# never closed and T0/BK/helper definitions survive. (The only `exit 1`s left are inside the section 5 rollback subshells, audited in the self-audit table.)
# g2/g3 are called through g2_run/g3_run: they return 1 unless the LAST line is RESTORE_PROOF_OK, and the marker proof.g2 / proof.g3 exists only then.
g2_run() {   # tube-archivist-redis (RDB)
  local o rc
  o=$(rdb_backup download tube-archivist-redis "$BK/ta-pre.rdb" ta:cookie); rc=$?
  printf '%s\n' "$o"
  { [ "$rc" = 0 ] && [ "$(printf '%s\n' "$o" | tail -n 1)" = RESTORE_PROOF_OK ]; } || { echo ABORT_NO_RESTORE_PROOF; return 1; }
}
g3_run() {   # databases/redis (AOF)
  local o rc
  o=$(aof_backup databases redis "$BK/redis-aof-pre.tar"); rc=$?
  printf '%s\n' "$o"
  { [ "$rc" = 0 ] && [ "$(printf '%s\n' "$o" | tail -n 1)" = RESTORE_PROOF_OK ]; } || { echo ABORT_NO_RESTORE_PROOF; return 1; }
}
#    dbsize note (tube-archivist-redis): the instance keeps writing/expiring celery-task-meta keys, so rdb_backup samples the live dbsize
#    before AND after the scratch load and accepts a scratch dbsize within +-10 keys of that range, provided the sentinel and ta:cookie
#    read back exactly. `$BK/ta-pre.rdb.dbsize` is written from the SCRATCH dbsize (the number actually in the file), so g4 and the leg-5
#    gate compare against what the file holds, not a drifting live sample. databases/redis (AOF) has no writers: aof_backup keeps exact
#    equality. An ABORT here is retried (the old good file stays); a second ABORT is a STOP, not a manual accept.
#    PASS: RESTORE_PROOF_OK as the LAST line for both (sentinel equals the epoch written, ta:cookie exists, dbsize plausible/exact).
#    FAILS as BACKUP_FAIL_* (copy size mismatch / missing manifest), RESTORE_PROOF_FAIL (scratch server loaded a different data set, or
#    did not load) or ABORT_NO_RESTORE_PROOF: the old good backup is untouched and that leg does NOT start.
#    The sentinel stays in the live instance until its leg gate deletes it; harmless (a key no consumer reads).

# g4) FORWARD-LOAD proof (REQUIRED before leg 1 and before leg 5, against the backup pair taken in the SAME window): the g2/g3 proofs
#     only show the OLD binary reads the OLD file. Prove 8.12.0 reads what 8.10.1 writes at shutdown (v15 RDB / REDIS0012 AOF base) in a
#     scratch pod WITHOUT a PVC. Read-only for the cluster (a throwaway pod, deleted on every exit path). Data stays on the Mac and in
#     the pod's emptyDir /tmp. The verdict is machine-readable: FWD_LOAD_OK_RDB and FWD_LOAD_OK_AOF, or FWD_LOAD_FAIL.
fwd_proof() {
  local OUT RC=0 RV RDBS RDBC RDBD AOFS AOFD WS WD AS AD IMG ENC ok=1 TOL=10 RSHA ASHA
  proof_clear g4rdb; proof_clear g4aof                 # stale forward-load markers die FIRST; they are rewritten only by the two OK lines below
  [ -n "$WANT_AMD64" ] && [ -n "$WANT_INDEX" ] || { echo "FWD_LOAD_FAIL (re-define WANT_AMD64/WANT_INDEX from section 2 b)"; return 1; }
  RSHA=$(shasum -a 256 "$BK/ta-pre.rdb" 2>/dev/null | awk '{print $1}'); ASHA=$(shasum -a 256 "$BK/redis-aof-pre.tar" 2>/dev/null | awk '{print $1}')   # the files THIS proof reads
  [ -n "$RSHA" ] && [ -n "$ASHA" ] || { echo "FWD_LOAD_FAIL (a backup file is missing: run g2_run and g3_run first)"; return 1; }
  kubectl delete pod -n download redis-fwd-proof --ignore-not-found >/dev/null 2>&1
  OUT=$(
    kubectl run redis-fwd-proof -n download --image=redis:8.12.0-alpine --restart=Never --command -- sleep 600 >/dev/null &&
    kubectl wait -n download --for=condition=Ready pod/redis-fwd-proof --timeout=180s >/dev/null &&
    echo "imageid=$(kubectl get pod -n download redis-fwd-proof -o jsonpath='{.status.containerStatuses[0].imageID}')" &&
    kubectl exec -i -n download redis-fwd-proof -- sh -c 'mkdir -p /tmp/p /tmp/a && cat > /tmp/p/pre.rdb' < "$BK/ta-pre.rdb" &&
    kubectl exec -i -n download redis-fwd-proof -- sh -c 'tar -xf - -C /tmp/a' < "$BK/redis-aof-pre.tar" &&
    kubectl exec -n download redis-fwd-proof -- sh -c '
      redis-server --port 6392 --dir /tmp/p --dbfilename pre.rdb --save "" --appendonly no --daemonize yes >/dev/null
      redis-server --port 6393 --dir /tmp/a --appendonly yes --appenddirname appendonlydir --save "" --daemonize yes >/dev/null
      for i in $(seq 1 30); do [ "$(redis-cli -p 6392 info persistence | grep -c ^loading:0)" = 1 ] && [ "$(redis-cli -p 6393 info persistence | grep -c ^loading:0)" = 1 ] && break; sleep 1; done
      echo "ver=$(redis-cli -p 6392 info server | grep ^redis_version)"
      echo "rdb_dbsize=$(redis-cli -p 6392 dbsize)"; echo "cookie=$(redis-cli -p 6392 exists ta:cookie)"; echo "rdb_sentinel=$(redis-cli -p 6392 get __fleet812_sentinel)"
      echo "aof_dbsize=$(redis-cli -p 6393 dbsize)"; echo "aof_sentinel=$(redis-cli -p 6393 get __fleet812_sentinel)"
      echo "enc=$(redis-cli -p 6392 --scan | head -n 200 | while IFS= read -r k; do echo "$(redis-cli -p 6392 type "$k"):$(redis-cli -p 6392 object encoding "$k")"; done | sort | uniq -c | tr "\n" " ")"
      redis-cli -p 6392 shutdown nosave >/dev/null 2>&1; redis-cli -p 6393 shutdown nosave >/dev/null 2>&1'
  ) || RC=1
  kubectl delete pod -n download redis-fwd-proof --ignore-not-found --wait=false >/dev/null 2>&1    # cleanup on EVERY path, incl. failure
  printf '%s\n' "$OUT"
  g() { printf '%s\n' "$OUT" | tr -d '\r' | sed -n "s/^$1=//p" | head -n 1; }
  IMG=$(g imageid)
  GI=$(cat /tmp/redis-fleet812-index 2>/dev/null); [ -n "$GI" ] || { echo "FWD_INDEX_FILE_EMPTY (section 2 b not run in this window: an empty pattern would match any imageID)"; RC=1; }
  # containerd normally reports the INDEX digest as imageID, so the index arms are the effective checks; the amd64 arm may never match
  case "$IMG" in *"$WANT_AMD64"|*"$WANT_INDEX"|*"${GI:-NONE}") ;;
    *) echo "FWD_IMAGE_MISMATCH imageID=$IMG (the throwaway pod did not run the digest pinned in section 2 b)"; RC=1 ;; esac
  ENC=$(g enc)
  # REQUIRED printed line: which type:encoding pairs the dump actually exercised (listpack hash/zset/list is the rdbUpgradeListpack path).
  if [ -z "$(printf '%s' "$ENC" | tr -d ' ')" ]; then echo "FWD_ENCODING_COVERAGE: EMPTY (no sample: fail closed)"; RC=1
  else echo "FWD_ENCODING_COVERAGE: $ENC"
    case "$ENC" in *hash:listpack*|*zset:listpack*|*list:listpack*|*list:quicklist*) echo FWD_LISTPACK_COVERED;;
      *) echo "FWD_LISTPACK_NOT_COVERED (strings-only surface: record it; FWD_LOAD_OK_RDB is NOT proof of listpack conversion)";; esac
  fi
  RV=$(g ver); RDBD=$(g rdb_dbsize); RDBC=$(g cookie); RDBS=$(g rdb_sentinel); AOFD=$(g aof_dbsize); AOFS=$(g aof_sentinel)
  WS=$(cat "$BK/ta-pre.rdb.sentinel" 2>/dev/null); WD=$(cat "$BK/ta-pre.rdb.dbsize" 2>/dev/null)
  AS=$(cat "$BK/redis-aof-pre.tar.sentinel" 2>/dev/null); AD=$(cat "$BK/redis-aof-pre.tar.dbsize" 2>/dev/null)
  echo "want: ver=redis_version:8.12.0 rdb_sentinel=$WS rdb_dbsize=$WD cookie=1 aof_sentinel=$AS aof_dbsize=$AD"
  [ "$RC" = 0 ] && [ "$RV" = "redis_version:8.12.0" ] && [ -n "$WS" ] && [ "$RDBS" = "$WS" ] && [ "$RDBC" = 1 ] && [ -n "$WD" ] \
    && [ "$RDBD" -ge $((WD - TOL)) ] && [ "$RDBD" -le $((WD + TOL)) ] \
    && proof_mark g4rdb "$BK/ta-pre.rdb" "$RSHA" && echo FWD_LOAD_OK_RDB || { echo FWD_LOAD_FAIL; ok=0; }
  [ "$RC" = 0 ] && [ "$RV" = "redis_version:8.12.0" ] && [ -n "$AS" ] && [ "$AOFS" = "$AS" ] && [ -n "$AD" ] && [ "$AOFD" = "$AD" ] \
    && proof_mark g4aof "$BK/redis-aof-pre.tar" "$ASHA" && echo FWD_LOAD_OK_AOF || { echo FWD_LOAD_FAIL; ok=0; }
  [ "$ok" = 1 ]
}
# The chain: ONE fail-closed sequence, each link `&&` the next, ending in READY_FOR_LEG1_5 only if every link passed. Nothing after a failed link runs
# (g1 stale -> ABORT_NO_FRESH_BACKUP -> rec_pin/g2/g3/g4 never start). Legs 1 and 5 re-take their own backup and re-run their own half (section 3);
# this chain is the window-start proof of all four.
ready_for_legs() {
  g1_run && rec_pin && g2_run && g3_run && fwd_proof && echo READY_FOR_LEG1_5 || { echo "NOT_READY_FOR_LEG1_5 (a link above failed; leg_gate refuses every durable leg)"; return 1; }
}
ready_for_legs
#    PASS: BOTH FWD_LOAD_OK_RDB and FWD_LOAD_OK_AOF (each writes its marker proof.g4rdb / proof.g4aof, bound to the sha256 of the file it read), no FWD_LOAD_FAIL,
#    AND a printed FWD_ENCODING_COVERAGE line recorded in the window notes; then READY_FOR_LEG1_5. FAILS as FWD_LOAD_FAIL (empty value, wrong sentinel/dbsize, a loading
#    error, or any setup step failing): STOP before leg 1/5 (8.12 cannot read the 8.10 files; re-read section 1.2). Every compared value is
#    required non-empty. The RDB dbsize is compared with +-10 keys (same tolerance as rdb_backup): WD was captured at g2 time and 8.12 loads
#    minutes later, and expired keys (celery-task-meta TTLs) are dropped on load, so an exact compare would recur as a spurious FAIL; the
#    sentinel and ta:cookie stay exact and the AOF compare stays exact (no TTL keys). The throwaway pod runs the TAG, so the function also
#    checks the pod's imageID ends with the section 2 b amd64 digest or index digest (else FWD_IMAGE_MISMATCH -> FWD_LOAD_FAIL). Negative control: run it with an empty "$BK/ta-pre.rdb.sentinel" (or a wrong .dbsize) and it prints FWD_LOAD_FAIL.
#    The legs RETAKE the g2/g3 backups, so a g4 pass is only valid for the pair it read. This is enforced, not advised: rdb_backup/aof_backup delete the
#    matching g4 marker at their start, and leg_gate requires marker sha == the backup file's current sha256 and marker epoch >= the file's mtime.
```

```bash
# h) drain checks: record; each is re-run immediately before its own leg.
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- celery --app paperless inspect active 2>&1 | tail -5
for c in active reserved scheduled; do kubectl exec -n download deploy/tube-archivist -- sh -c "cd /app && celery -A task inspect $c 2>&1 | tail -5"; done
#    PASS: "- empty -" for each node and each of the three (tube-archivist is durable, but reserved/scheduled tasks are worth a look too).
#    A running consume/download task means WAIT, not proceed.
#    Sure (leg 7): Sidekiq keeps its schedule/retry/dead sets and queue lists ONLY in sure-redis; the swap wipes them all, not just
#    cron_jobs:default. Gate: every value below must be 0 before the swap (a retry or scheduled one-off job would be dropped silently).
#    Re-run immediately before leg 7. Non-zero = WAIT for it to drain, or record the count and have the operator accept the loss.
kx office sure-redis sh -c 'echo "schedule=$(redis-cli zcard schedule) retry=$(redis-cli zcard retry) dead=$(redis-cli zcard dead)"; for q in $(redis-cli smembers queues); do echo "queue:$q=$(redis-cli llen queue:$q)"; done'
#    [2026-11-30: all 0]. PASS: all values 0.
#    Sure also: no Sidekiq job may be BUSY when the worker restarts (leg 7). A worker heartbeat writes `busy` per process hash:
kx office sure-redis sh -c 'B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "processes=$(redis-cli scard processes) busy_total=$B"'
#    [2026-11-30: processes=1 busy_total=0]. PASS: busy_total=0.
#    BullMQ (immich leg 6, affine leg 3): empty queues have NO key, so count active/wait/paused/prioritized/delayed over every matching key.
bull_counts() {   # bull_counts <ns> <deploy> <db>
  kx $1 $2 sh -c 'db='"$3"'; for s in active wait paused prioritized delayed; do n=0; for k in $(redis-cli -n $db --scan --pattern "*:$s"); do t=$(redis-cli -n $db type $k); case $t in list) c=$(redis-cli -n $db llen $k);; zset) c=$(redis-cli -n $db zcard $k);; *) c=0;; esac; n=$((n+c)); done; printf "%s=%s " $s $n; done; echo'
}
bull_counts media immich-redis 0     # [2026-11-30: active=0 wait=0 paused=0 prioritized=0 delayed=0]. PASS (leg 6 gate): ALL five 0, re-run at window time.
bull_counts office affine-redis 4    # [2026-11-30: active=0 wait=0 paused=0 prioritized=0 delayed=2]. PASS (leg 3): active=0 wait=0 paused=0 prioritized=0; delayed is
                                     # scheduled nightly work (recorded, not a gate).
#    Superset (leg 2): celery queue and unacked empty, no running task:
celery_depth databases superset-redis-official     # PASS: celery_total=0 unacked=0 (celery_total sums LLEN over EVERY celery* list key, below)
kubectl exec -n databases deploy/superset-worker -c superset -- celery --app=superset.tasks.celery_app:app inspect active 2>&1 | tail -3   # PASS: "- empty -"
#    Non-zero on any of these = WAIT for it to drain (or the operator records the accepted loss); never proceed silently.
#    Paperless (leg 8): the broker also holds delivered-but-unacked messages that `llen celery` misses:
celery_depth office paperless-redis     # PASS: celery_total=0 unacked=0 (every celery* list key, not just `celery`)
kx office paperless-redis sh -c 'echo "unacked_index=$(redis-cli zcard unacked_index)"'   # PASS: 0
nc_occ_procs      # Nextcloud (leg 9): PASS occ_procs=0 (a /proc scan: needs no `ps`; NO_PROC_STOP or a missing line = STOP, never read as 0)

# THE GATES ABOVE ARE ONLY AS FRESH AS THEIR RUN. A leg's commit goes through the ~3 min pre-commit audit, then pull/push, then the
# webhook: a consume task, BullMQ job or Sidekiq cron job can start in that gap and be dropped by the swap. So every leg re-runs its gate
# BETWEEN `git commit` and `git push` (leg_push in section 3 calls this), and the gate fails CLOSED (empty/unreadable = WAIT).
celery_depth() {   # celery_depth <ns> <deploy>: LLEN summed over EVERY list key matching celery*. kombu priority sub-queues
                   # (`celery`, `celery<0x06><0x16>3`, ...6, ...9) are separate keys that a bare `llen celery` misses.
  kx $1 $2 sh -c 'n=0; for k in $(redis-cli --scan --pattern "celery*"); do [ "$(redis-cli type "$k")" = list ] && n=$((n+$(redis-cli llen "$k"))); done; echo "celery_total=$n unacked=$(redis-cli hlen unacked)"' | tr -d '\r'
}
nc_occ_procs() {   # running `occ` processes in the nextcloud container, scanned via /proc (the image may not ship `ps`; a `ps | grep -c` prints 0 when ps is missing)
  kubectl exec -n office deploy/nextcloud -c nextcloud -- sh -c '[ -r /proc/self/cmdline ] || { echo NO_PROC_STOP; exit 0; }; n=0; for f in /proc/[0-9]*/cmdline; do tr "\0" " " < $f 2>/dev/null | grep -q "[o]cc " && n=$((n+1)); done; echo occ_procs=$n' | tr -d '\r'
}
drain_gate() {   # drain_gate <leg 1-9>: prints what it read; returns 1 (= WAIT) on anything non-zero, empty or unreadable
  local leg=$1 o="" bad=0 c
  leg_valid "$leg" || return 1
  case $leg in
    2) o=$(celery_depth databases superset-redis-official); [ "$o" = "celery_total=0 unacked=0" ] || bad=1
       kubectl exec -n databases deploy/superset-worker -c superset -- celery --app=superset.tasks.celery_app:app inspect active 2>&1 | tail -3 | grep -q -- '- empty -' || { echo "superset: inspect active not empty"; bad=1; };;
    3) o=$(bull_counts office affine-redis 4 | tr -d '\r'); case "$o" in "active=0 wait=0 paused=0 prioritized=0 "*) ;; *) bad=1;; esac;;
    5) for c in active reserved scheduled; do
         kubectl exec -n download deploy/tube-archivist -- sh -c "cd /app && celery -A task inspect $c 2>&1 | tail -5" | grep -q -- '- empty -' || { echo "tube-archivist: inspect $c not empty"; bad=1; }
       done;;
    6) o=$(bull_counts media immich-redis 0 | tr -d '\r'); case "$o" in "active=0 wait=0 paused=0 prioritized=0 delayed=0"*) ;; *) bad=1;; esac;;
    7) o=$(kx office sure-redis sh -c 'echo "schedule=$(redis-cli zcard schedule) retry=$(redis-cli zcard retry) dead=$(redis-cli zcard dead)"; for q in $(redis-cli smembers queues); do echo "queue:$q=$(redis-cli llen queue:$q)"; done; B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "processes=$(redis-cli scard processes) busy_total=$B"' | tr -d '\r')
       printf '%s\n' "$o" | grep -q '^schedule=0 retry=0 dead=0$' || bad=1
       printf '%s\n' "$o" | grep -Eq '^queue:[^=]*=[1-9]' && bad=1
       printf '%s\n' "$o" | grep -q 'busy_total=0$' || bad=1;;     # BUSY check: a job mid-execution when the process hashes are wiped is lost with no trace
    8) o=$(celery_depth office paperless-redis); [ "$o" = "celery_total=0 unacked=0" ] || bad=1
       [ "$(kx office paperless-redis redis-cli zcard unacked_index | tr -d ' \r')" = 0 ] || { echo "paperless: unacked_index non-zero or unreadable"; bad=1; }
       kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- celery --app paperless inspect active 2>&1 | tail -5 | grep -q -- '- empty -' || { echo "paperless: inspect active not empty"; bad=1; };;
    9) o=$(nc_occ_procs); [ "$o" = "occ_procs=0" ] || bad=1
       c=$(kubectl get jobs -n office -o jsonpath='{range .items[?(@.status.active)]}{.metadata.name}{"\n"}{end}') || { echo "nextcloud: kubectl get jobs failed (fail closed)"; bad=1; }
       printf '%s\n' "$c" | grep -q nextcloud && { echo "nextcloud: a Job is active"; bad=1; };;
    1|4|1b|5b) o="no drain gate for this step (no consumer state, an ephemeral pubsub store, or a config-only follow-up)";;
    *) echo "DRAIN_REFUSED_UNKNOWN_LEG [$leg]"; return 1;;
  esac
  echo "drain_gate leg $leg: $o"
  if [ "$bad" = 0 ]; then echo DRAIN_OK; else echo "DRAIN_WAIT (leg $leg)"; fi
  [ "$bad" = 0 ]
}

# i) Prometheus reachable for section 4
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s -G http://127.0.0.1:9090/api/v1/query --data-urlencode 'query=count(kube_pod_container_status_restarts_total{namespace="office"})' | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print("PROM_OK" if r and float(r[0]["value"][1])>0 else "PROM_EMPTY")'
kill $PF 2>/dev/null

# j) open-webui: git and the live StatefulSet agree on the APP tag, so leg 4's HelmRelease upgrade cannot roll the app.
GIT=$(grep -E '^[[:space:]]*tag:[[:space:]]*v[0-9]' kubernetes/apps/ai/open-webui/app/helmrelease.yaml | awk '{print $2}')
LIVE=$(kubectl get sts -n ai open-webui -o jsonpath='{.spec.template.spec.containers[0].image}' | sed 's/.*://')
echo "git=[$GIT] live=[$LIVE]"; proof_clear pre-j
if [ -n "$GIT" ] && [ "$GIT" = "$LIVE" ] && proof_mark pre-j -; then echo OWUI_APP_IN_SYNC; else proof_clear pre-j; echo STOP_OWUI_APP_DRIFT; fi
#    PASS (writes the marker leg 4 requires): OWUI_APP_IN_SYNC (measured 2026-11-30: git=[v0.13.0] live=[v0.13.0]). FAILS as STOP_OWUI_APP_DRIFT (an open-webui bump is
#    merged but not rolled: leg 4 would roll the app too; let it settle first). The grep must match exactly one line.
```

Proceed only if: (a) all premises PASS, (b) AGE_OK + DIGEST_MATCH (+ INDEX_MATCH or a recorded benign index move), (c) 200/404/404,
(d) clean, (e) SLOT_CLEAR and no kube-prometheus-stack bump, (f) SURE_BASELINE_OK, the pre-roll NOAUTH/PONG pair, AOF/RDB
baselines, (f2) >= 8 baseline lines, (g1) two FRESH lines AND (g2)+(g3) `RESTORE_PROOF_OK`, (g4) `FWD_LOAD_OK_RDB` and `FWD_LOAD_OK_AOF` (together: `READY_FOR_LEG1_5`), (i) PROM_OK, (j) OWUI_APP_IN_SYNC.
The markers behind PRE_OK_a/b/e, BASELINE_OK, SURE_BASELINE_OK, OWUI_APP_IN_SYNC and the g1..g4 proofs are what section 3 actually enforces: `leg_gate`
refuses (prints `LEG_REFUSED_<reason>`, commits nothing) for every leg without the fresh markers, however the blocks were pasted. (c), (d) and (i) are
operator judgement ("explained rows", Prometheus reachable) and are NOT marker-gated: read them before the first leg.
For (h) proceed per leg when that leg's drain check is empty. **Announce** the Nextcloud sign-out before starting.
Optional silence (SOP section 4 Step 1), one per namespace, 2 h TTL; the section 4 alert gates read Prometheus `/api/v1/alerts`,
which a silence does not change.

## 3. Steps (GitOps, one commit per leg, in this order)

Every leg is ONE call, `if <proofs>; then leg_run ...; else echo LEG<N>_NOT_APPLIED; fi`. `leg_run` is a single function whose every step `return 1`s:
`leg_gate` (marker proofs, section 2) -> `drain_gate` -> clean-file check -> the leg's `legN_edit` function -> `leg_commit` (local; refuses again without
fresh markers) -> `leg_push` (re-runs `leg_gate` AND the leg's `drain_gate` AFTER the ~3 min pre-commit audit and the rebase; pushes only on `DRAIN_OK`) ->
`wait_img`. It prints `LEG<N>_APPLIED` only at the very end; any other `LEG<N>_*` line means nothing after that step ran. On `DRAIN_WAIT` nothing is
pushed: wait, re-run `LEG=<n> leg_push` alone (`LEG` is local to `leg_run`, so it is unset afterwards and a bare `leg_push` refuses with `LEG_UNSET_REFUSED`; every
gate refuses an id outside 1-9/1b/5b). The gate inside `leg_push` is the one that counts. `LEG_MSG` is a plain global of `leg_commit`, lost only with the shell; the
abandon recipe (`git reset --soft HEAD~1`) does not need it.
Each leg's section 4 gates must PASS before the next leg starts. ENFORCED in code only for the durable legs: `leg_gate` requires `proof.leg1-gate` for legs 2-9 and
`proof.leg5-gate` for legs 6-9 (so `AOF_STATE_LOST` / `TA_STATE_LOST` blocks every later leg). Everything else is OPERATOR JUDGEMENT, print-only: section 2 c, d, e (the
`redis:8.` listing) and i, and every per-leg section 4 verdict except legs 1 and 5. Read them before pasting the next leg. Every leg is its own commit so a failure reverts ONE
consumer. Do NOT `flux reconcile` by hand: the webhook applies it. Step 0 of the window runs first as always; it cannot touch
these nine (all PLAN lane via lockstep, section 1.3).

```bash
cd /Users/mu/code/cberg-home-nextgen
# Two steps, NOT one: the pre-commit audit takes ~3 min, so a drain gate checked BEFORE the sed is stale by the time the swap lands
# (a paperless consume task, an immich BullMQ job or a sure cron job can start in that gap and is then dropped). leg_commit is LOCAL
# and harmless; leg_push re-runs the leg's drain_gate (section 2 h) right before the push and refuses (WAIT) on anything non-zero.
# Residual gap: the seconds between push and webhook apply, which no pre-push check can close.
index_unchanged() {   # the registry index for the 8.12.0 tag equals the one section 2 b recorded and fwd_proof proved. Fails closed (empty = refuse).
  local TOKEN NOW GI
  GI=$(cat /tmp/redis-fleet812-index 2>/dev/null); [ -n "$GI" ] || { echo "LEG_REFUSED_NO_PROVEN_INDEX (section 2 b not run in this window)"; return 1; }
  TOKEN=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/redis:pull" | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])' 2>/dev/null)
  NOW=$(curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" https://registry-1.docker.io/v2/library/redis/manifests/8.12.0-alpine | grep -i '^docker-content-digest' | tr -d '\r' | awk '{print $2}')
  [ -n "$NOW" ] && [ "$NOW" = "$GI" ] || { echo "LEG_REFUSED_INDEX_MOVED_SINCE_PROOF now=[$NOW] proven=[$GI] (re-run section 2 b and fwd_proof)"; return 1; }
}
leg_gate() {     # leg_gate <leg>: prints LEG_REFUSED_<reason> and returns 1 unless EVERY proof this leg depends on has a fresh, matching marker.
                 # A follow-up commit ("1b"/"5b", retries_restore) is config-only and exempt from this check (it has its own marker test).
  local leg=$1 n
  leg_valid "$leg" || return 1
  case "$leg" in 1b|5b) return 0;; esac
  pr590_ok >/dev/null || { pr590_ok; return 1; }      # live, not a marker: a merge after section 2 must stop the next leg
  for n in pre-a pre-b pre-e pre-f2 g1; do proof_fresh $n || return 1; done
  # INTER-LEG GATE: leg N+1 does not start until the section 4 gate of the durable leg(s) before it wrote its marker (AOF_STATE_RESTORED / TA_STATE_RESTORED).
  case "$leg" in 1) ;; *) proof_fresh leg1-gate || return 1;; esac
  case "$leg" in 6|7|8|9) proof_fresh leg5-gate || return 1;; esac
  case "$leg" in
    1|5) grep -Eq '^sha256:[0-9a-f]{64}$' "$BK/redis-8.10.1.digest" 2>/dev/null || { echo LEG_REFUSED_NO_ROLLBACK_PIN_DIGEST; return 1; }
         proof_fresh pin || return 1                    # rec_pin wrote it only after pin_cached passed on EVERY node
         index_unchanged || return 1;; esac             # the tag still resolves to the index fwd_proof proved (a re-push after the proof would run untested bytes)
  case "$leg" in
    1) proof_fresh g3 && proof_matches g3 "$BK/redis-aof-pre.tar" && proof_fresh g4aof && proof_matches g4aof "$BK/redis-aof-pre.tar" || return 1;;
    5) proof_fresh g2 && proof_matches g2 "$BK/ta-pre.rdb" && proof_fresh g4rdb && proof_matches g4rdb "$BK/ta-pre.rdb" || return 1;;
    4) proof_fresh pre-j || return 1;;
    7) proof_fresh pre-sure || return 1;;
  esac
  return 0
}
leg_commit() {   # LOCAL commit only. needs LEG, FILE, SUBJ set; message file unique (shared worktree). Trailers are in the printf; the window agent substitutes its own trailer set if it differs.
  leg_valid "$LEG" || { echo "COMMIT_REFUSED (LEG unset or unknown): nothing committed"; return 1; }
  leg_gate "$LEG" || { echo "COMMIT_REFUSED (LEG_REFUSED_* above): nothing committed"; return 1; }       # the last line of defence: runs even if a block was pasted piecemeal
  LEG_MSG=$(mktemp /tmp/redis-fleet812-leg$LEG.XXXXXX)
  printf '%s\n\n%s\n\n%s\n%s\n' "$SUBJ" "Plan redis-fleet-8.12.0, leg $LEG." \
    "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" "Claude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD" > "$LEG_MSG"
  git diff -- "$FILE"                  # must be exactly the diff shown for the leg
  git commit --only "$FILE" -F "$LEG_MSG" || { echo COMMIT_FAILED; return 1; }
  [ "$(git log -1 --format=%s)" = "$SUBJ" ] || { echo "SUBJECT_MISMATCH - amend before push"; return 1; }
  git show --stat HEAD                 # exactly one file
}
leg_push() {     # needs LEG (and LEG_MSG from leg_commit). Re-run the leg's drain gate AFTER the commit and the rebase, immediately before the push.
                 # LEG is `local` to leg_run: after LEG<N>_NOT_PUSHED the shell has none, so a bare `leg_push` REFUSES; run `LEG=<n> leg_push`.
  leg_valid "$LEG" || { echo "LEG_UNSET_REFUSED: nothing pushed; the commit stays LOCAL (run: LEG=N leg_push)"; return 1; }
  git pull --rebase --autostash -q origin main || { echo PULL_REBASE_FAILED; return 1; }
  leg_gate "$LEG" || { echo "PUSH_REFUSED (LEG_REFUSED_* above): the commit stays LOCAL"; return 1; }
  drain_gate "$LEG" || { echo "WAIT: NOT pushed; the commit stays LOCAL. Re-run: LEG=N leg_push (replace N with the leg id; LEG is not visible outside leg_run) when the gate reads DRAIN_OK. To abandon: confirm 'git log -1 --format=%s' is YOUR subject, then git reset --soft HEAD~1 and git restore --source=HEAD --staged --worktree -- \"\$FILE\"."; return 1; }
  git push -q origin main && rm -f "$LEG_MSG"
}
leg_run() {      # leg_run <leg> <ns> <deploy/obj> <want image> <edit-fn>; needs FILE and SUBJ. ONE function = one chain: every step `return 1`s, so nothing
                 # after a refusal/failure runs, and the caller's `if leg_run ...; then <follow-on>; else ...; fi` cannot reach the follow-on.
  local LEG=$1 ns=$2 obj=$3 want=$4 edit=$5
  leg_gate "$LEG" || { echo "LEG${LEG}_NOT_APPLIED (proof gate)"; return 1; }
  drain_gate "$LEG" || { echo "LEG${LEG}_NOT_APPLIED (drain gate)"; return 1; }
  [ -z "$(git status --porcelain -- "$FILE")" ] || { echo "LEG${LEG}_NOT_APPLIED (LEG_REFUSED_FILE_DIRTY: $FILE already has uncommitted changes; not mine to commit)"; return 1; }
  { "$edit" && [ -n "$(git status --porcelain -- "$FILE")" ]; } || { echo "LEG${LEG}_NOT_APPLIED (edit did not apply cleanly; inspect git diff -- $FILE, undo with git restore -- $FILE)"; return 1; }
  leg_commit || { echo "LEG${LEG}_NOT_APPLIED (commit refused or failed; nothing pushed)"; return 1; }
  leg_push || { echo "LEG${LEG}_NOT_PUSHED (local commit stays; re-run: LEG=${LEG} leg_push (alone), then wait_img)"; return 1; }
  wait_img "$ns" "$obj" "$want" || { echo "LEG${LEG}_PUSHED_NOT_ROLLED (pushed; the rollout did not reach $want)"; return 1; }
  echo "LEG${LEG}_APPLIED"
}
wait_img() {   # wait_img <ns> deploy/<name> <expected spec image>   (zsh-safe: no variable named `path`)
  local ns=$1 obj=$2 want=$3 i got
  for i in $(seq 1 30); do
    got=$(kubectl get -n $ns $obj -o jsonpath='{.spec.template.spec.containers[0].image}')
    [ "$got" = "$want" ] && kubectl rollout status -n $ns $obj --timeout=180s && echo "ROLLED $obj" && return 0
    sleep 10
  done
  echo "NOT_ROLLED $obj (spec=$got)"; return 1
}
```

Tag edits were dry-run by the plan author on scratch copies of every target file on macOS (BSD sed), 2026-11-30; the diff lines shown are that
output. Round 7 reviewer re-ran all nine seds and the two retries 3->0->3 round trips plus the B1 hand-merge path on BSD sed copies of the real files: every result matched the diffs shown. The g2/g3 proofs below still need a live run. (`rollout status` alone can green-light the old generation; the section 4 floor reads the live pod's image.)

**Plan lint (run before every review round; a clean result is empty output; trailing comments are stripped, a backtick in a comment is harmless).** A backtick inside a double-quoted string EXECUTES in `echo`, and neither `bash -n` nor `zsh -n` sees it (round 7 found two):
```bash
awk '/^\140\140\140bash/{b=1;next} /^\140\140\140/{b=0} b && !/^[[:space:]]*#/ {sub(/[[:space:]]#.*/,""); print NR": "$0}' runbooks/maintenance/plans/redis-fleet-8.12.0.md | grep "$(printf '\140')"     # PASS: no output
```

### Leg 1: databases/redis (canary, AOF-durable, no consumers)

**Preconditions (ENFORCED by `leg_gate`, not advice):** (1) a fresh `g3_run` (re-takes the AOF backup; last line `RESTORE_PROOF_OK`; marker `proof.g3` bound to the new tar's sha256);
(2) a fresh `fwd_proof` against that new tar (`FWD_LOAD_OK_RDB` and `FWD_LOAD_OK_AOF`; markers `proof.g4rdb`/`proof.g4aof`); (3) section 2 `ready_for_legs` printed `READY_FOR_LEG1_5`
(g1 marker younger than `G1_MAX_MIN`, default 240, plus the pre-check markers and the recorded rollback pin). The `if` below runs (1) and (2) itself and stops at the first failure.
**Helm remediation trap (verified live 2026-11-30: `spec.upgrade.remediation.retries: 3` on `redis` and `tube-archivist-redis`):** if the 8.12 pod loads the data but fails readiness, helm-controller rolls the release back to 8.10.1 BY ITSELF, over an AOF base / dump the 8.12 server may already have rewritten as v17. The swap commit below therefore also sets `upgrade.remediation.retries: 0` (the follow-up commit after the leg gate restores 3; a rollback keeps 0), so Helm cannot roll back by itself; keep `flux suspend helmrelease -n databases redis` ready regardless. On ANY failed durable leg, run it FIRST, before touching anything else, then follow section 5.
Then:
```bash
leg1_edit() {
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE" &&
  #   32c32
  #   <               tag: 8.10.1-alpine
  #   >               tag: 8.12.0-alpine
  # no Helm auto-rollback over a possibly-v17 base: zero the UPGRADE remediation retries in the SAME commit (restored to 3 by the follow-up commit after the leg gate; section 5 keeps 0)
  sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)3$/\10/' "$FILE" &&
  [ "$(grep -c '^      retries: 0$' "$FILE")" = 1 ] &&          # PASS: 1 (the install block keeps 3)
  [ "$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.12\.0-alpine$' "$FILE")" = 1 ]
}
FILE=kubernetes/apps/databases/redis/app/helmrelease.yaml
SUBJ="chore(redis): databases/redis 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 1)"
if g3_run && fwd_proof; then leg_run 1 databases deploy/redis redis:8.12.0-alpine leg1_edit; else echo LEG1_NOT_APPLIED; fi
```
Then section 4 leg 1 (only after a `LEG1_APPLIED` line).

### Leg 2: databases/superset-redis-official

Live `superset-redis-official` is `RollingUpdate` (as is `open-webui-redis`), so two `requirepass` servers briefly coexist during this leg. That is
harmless for a non-persistent broker, and `wait_img` (spec image, then `rollout status`) covers it; premise `superset-redis-rolling-update` pins it.
The superset drain gate (`celery_depth`: `celery_total=0 unacked=0` over every `celery*` key, `inspect active` empty) is run by `leg_run` before the edit and
again by `leg_push` before the push; non-zero = `LEG2_NOT_APPLIED (drain gate)`.
```bash
leg2_edit() {
  sed -i '' 's/^\([[:space:]]*image:[[:space:]]*redis:\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"
  #   37c37
  #   <         image: redis:8.10.1-alpine
  #   >         image: redis:8.12.0-alpine
}
FILE=kubernetes/apps/databases/superset/app/redis-deployment.yaml
SUBJ="chore(superset): redis 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 2)"
if leg_gate 2; then leg_run 2 databases deploy/superset-redis-official redis:8.12.0-alpine leg2_edit; else echo LEG2_NOT_APPLIED; fi
```

### Leg 3: office/affine-redis (the one member on 8.10.2; sed anchored on 8.10.2)

`leg_run` runs `drain_gate 3` (`bull_counts office affine-redis 4`: active, wait, paused and prioritized must all be 0; delayed = scheduled nightly
work, recorded only) before the edit and again before the push; non-zero = `LEG3_NOT_APPLIED (drain gate)`.
```bash
leg3_edit() {
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.2-alpine$/\18.12.0-alpine/' "$FILE"
  #   36c36
  #   <               tag: 8.10.2-alpine
  #   >               tag: 8.12.0-alpine
}
FILE=kubernetes/apps/office/affine/app/redis-helmrelease.yaml
SUBJ="chore(affine): redis 8.10.2-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 3)"
if leg_gate 3; then leg_run 3 office deploy/affine-redis redis:8.12.0-alpine leg3_edit; else echo LEG3_NOT_APPLIED; fi
```

### Leg 4: ai/open-webui, redis sidecar tag ONLY (chart 17.5.0 and app v0.13.0 untouched)

No sqlite pre-copy or alembic assertion is needed: the app image and DB are not touched. Two substitutions in one file (`leg_gate 4` also requires the
section 2 j marker `proof.pre-j`, i.e. OWUI_APP_IN_SYNC):
```bash
leg4_edit() {
  sed -i '' -e 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' \
            -e 's/ 8\.10\.1-alpine is$/ 8.12.0-alpine is/' "$FILE"
  #   100c100
  #   <       # only — no persistence, no ACL/auth, no modules. 8.10.1-alpine is
  #   >       # only — no persistence, no ACL/auth, no modules. 8.12.0-alpine is
  #   106c106
  #   <           tag: 8.10.1-alpine
  #   >           tag: 8.12.0-alpine
  #   (`tag: v0.13.0` at the app image is NOT matched: it has no 8.10.1 text)
}
FILE=kubernetes/apps/ai/open-webui/app/helmrelease.yaml
SUBJ="chore(open-webui): redis sidecar 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 4)"
if leg_gate 4; then leg_run 4 ai deploy/open-webui-redis redis:8.12.0-alpine leg4_edit; else echo LEG4_NOT_APPLIED; fi
```
(open-webui-redis is `RollingUpdate`: a new pod may briefly coexist with the old; harmless for an ephemeral pubsub store.) The
Helm release moves from revision 61 to 62.

### Leg 5: download/tube-archivist-redis (RDB-durable)

**Preconditions (ENFORCED by `leg_gate`):** a fresh `g2_run` (re-takes the RDB backup; `RESTORE_PROOF_OK`; marker `proof.g2` bound to the new file's sha256) AND a fresh
`fwd_proof` against it (`proof.g4rdb`/`proof.g4aof`), plus `READY_FOR_LEG1_5` earlier in the window. The TA drain check (section 2 h, `drain_gate 5`) runs inside `leg_run`
and must be empty. The `if` below runs g2_run, fwd_proof and the pin-copy itself and stops at the first failure.
**Helm remediation trap (verified live 2026-11-30: `spec.upgrade.remediation.retries: 3` on `tube-archivist-redis`):** if the 8.12 pod loads the dump but fails readiness, helm-controller auto-rolls back to 8.10.1 over a dump 8.12 may already have saved as v17 (crash-loop). The swap commit below also sets `upgrade.remediation.retries: 0` (the follow-up commit after the leg gate restores 3; a rollback keeps 0). On ANY failed durable leg, `flux suspend helmrelease -n download tube-archivist-redis` FIRST, then section 5.
Take the fresh backup + proof, pin the pre-swap numbers, then swap:
```bash
leg5_pin() {     # the pre-swap numbers section 4 leg 5 compares against; both files must exist and be non-empty
  cp "$BK/ta-pre.rdb.dbsize" /tmp/redis-fleet812-ta-pre && cp "$BK/ta-pre.rdb.sentinel" /tmp/redis-fleet812-ta-sentinel &&
  [ -s /tmp/redis-fleet812-ta-pre ] && [ -s /tmp/redis-fleet812-ta-sentinel ] &&
  cat /tmp/redis-fleet812-ta-pre /tmp/redis-fleet812-ta-sentinel         # [pre-swap dbsize incl. the sentinel; epoch]
}
leg5_edit() {
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE" &&
  #   39c39
  #   <               tag: 8.10.1-alpine
  #   >               tag: 8.12.0-alpine
  # no Helm auto-rollback over a possibly-v17 dump: zero the UPGRADE remediation retries in the SAME commit (restored to 3 by the follow-up commit after the leg gate; section 5 keeps 0)
  sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)3$/\10/' "$FILE" &&
  [ "$(grep -c '^      retries: 0$' "$FILE")" = 1 ] &&          # PASS: 1 (the install block keeps 3)
  [ "$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.12\.0-alpine$' "$FILE")" = 1 ]
}
FILE=kubernetes/apps/download/tube-archivist/app/redis-helmrelease.yaml
SUBJ="chore(tube-archivist): redis 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 5)"
if g2_run && fwd_proof && leg5_pin; then leg_run 5 download deploy/tube-archivist-redis redis:8.12.0-alpine leg5_edit; else echo LEG5_NOT_APPLIED; fi
```
The `Recreate` sends SIGTERM; with `save` configured the OLD (8.10.1) server writes a final v15 snapshot containing the sentinel
and the 8.12 server loads it. From then on ANY 8.12 shutdown (including the revert's own Recreate) and every save rule writes v17: only
the Longhorn backup or `$BK/ta-pre.rdb` can restore an 8.10.1-loadable file, so the rollback of this leg is ALWAYS restore-based (section 5).

### Follow-up after legs 1 and 5: restore `upgrade.remediation.retries: 3` (explicit, NOT optional)

The swap commits of legs 1 and 5 set `upgrade.remediation.retries: 0` so Helm cannot roll a failed 8.12 start back over a v17 file. After
the leg's section 4 gate has PASSED (the 8.12 pod is Ready and holds its own v17 file, so the "rollback over v17" hazard is no longer
what the setting guards against) restore `3`, or the zero stays in git permanently and silently drops the house remediation default.
`retries_restore` REFUSES unless the leg's section 4 gate wrote its marker (`proof.leg1-gate` / `proof.leg5-gate`, written only by `AOF_STATE_RESTORED` / `TA_STATE_RESTORED`).
Do it as its own commit, per file, after leg 9 or whenever each durable leg has passed; the subject deliberately avoids the string `leg N`
so Script B1's SHA lookup never matches it. If a rollback is needed AFTER this follow-up, `git revert` of the swap commit can conflict on
the neighbouring `retries` lines (the exact 0 -> 3 follow-up reverts cleanly because the revert target equals the current value; any other edit of those lines does not): Script B1 handles it (`git revert --abort`, then a hand-merge of the tag line only, keeping `retries: 0`), so no
revert-in-progress state is ever left in the shared worktree.
```bash
retries_restore() {   # retries_restore <1|5> <file> <label>   (explicit arguments: never a path list in a zsh scalar)
  local LEG=${1}b FILE=$2 SUBJ="chore(redis): $3 restore upgrade.remediation.retries 3 (plan redis-fleet-8.12.0 follow-up $1)"
  [ -s "$BK/proof.leg$1-gate.ok" ] || { echo "RETRIES_RESTORE_REFUSED_NO_LEG_GATE_MARKER (run section 4 leg $1 until its STATE_RESTORED line)"; return 1; }
  durable_live "${3%/*}" "${3#*/}" || { echo "RETRIES_RESTORE_REFUSED_NOT_LIVE_8_12 (the pod must run the proven 8.12.0 digest and the HelmRelease must be Ready: restoring retries 3 over a pending or failed upgrade re-opens the Helm rollback)"; return 1; }
  [ "$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.12\.0-alpine$' "$FILE")" = 1 ] || { echo "RETRIES_RESTORE_REFUSED_TAG_NOT_8_12_0 (a rolled-back file must keep retries 0)"; return 1; }
  [ -z "$(git status --porcelain -- "$FILE")" ] || { echo "RETRIES_RESTORE_REFUSED_FILE_DIRTY"; return 1; }
  sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)0$/\13/' "$FILE" &&
  [ "$(grep -c '^      retries: 3$' "$FILE")" = 2 ] || { echo "RETRIES_SHAPE_WRONG_STOP (want 2: install + upgrade; undo with git restore -- $FILE)"; return 1; }
  leg_commit && leg_push && echo "RETRIES_RESTORED $1" || { echo "RETRIES_RESTORE_NOT_DONE $1"; return 1; }
}
retries_restore 1 kubernetes/apps/databases/redis/app/helmrelease.yaml databases/redis
retries_restore 5 kubernetes/apps/download/tube-archivist/app/redis-helmrelease.yaml download/tube-archivist-redis
```

### Leg 6: media/immich-redis

`leg_run` runs `drain_gate 6` (`bull_counts media immich-redis 0` must print `active=0 wait=0 paused=0 prioritized=0 delayed=0`) before the edit and again before the
push. Non-zero = `LEG6_NOT_APPLIED (drain gate)`: wait for the queues to drain (or the operator records the accepted loss; the swap drops them).
```bash
leg6_edit() {
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"
  #   40c40
  #   <               tag: 8.10.1-alpine
  #   >               tag: 8.12.0-alpine
}
FILE=kubernetes/apps/media/immich/app/redis-helmrelease.yaml
SUBJ="chore(immich): redis 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 6)"
if leg_gate 6; then leg_run 6 media deploy/immich-redis redis:8.12.0-alpine leg6_edit; else echo LEG6_NOT_APPLIED; fi
```

### Leg 7: office/sure-redis, THEN restart sure-worker

`drain_gate 7` (run by `leg_run` before the edit and again by `leg_push`) is the sure gate: schedule/retry/dead/queue:* all 0 AND `busy_total=0`. Non-zero is a
STOP (`LEG7_NOT_APPLIED (drain gate)`; wait, or the operator records the accepted loss): the swap deletes those sets and lists with no recovery, and a Sidekiq job that is
mid-execution when sure-redis is replaced is lost with no trace (sure has 17 cron jobs, so a busy worker is plausible). The busy check
MUST be taken before the swap: after it the process hashes are wiped and `busy_total` is meaningless.
The worker restart is a FUNCTION (`leg7_post`) that only runs as the `then` branch of `if leg_run 7 ...`, so a refused/failed/`DRAIN_WAIT` chain can never reach it,
and it re-checks (`v_floor`) that sure-redis really is the new 8.12 server before restarting anything. It writes `/tmp/redis-fleet812-sure-restarted` only at its very end; the section 4 leg 7 gate refuses to
judge `SURE_SCHEDULE_RESTORED` without that file (otherwise the check would pass trivially against the OLD redis, whose schedule is still full).
```bash
leg7_edit() {
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"
  #   36c36
  #   <               tag: 8.10.1-alpine
  #   >               tag: 8.12.0-alpine
}
leg7_post() {    # only after LEG7_APPLIED. The schedule is now EMPTY (section 1.4); re-register it by restarting the worker ONCE, never while a job is busy.
  local i R=
  rm -f /tmp/redis-fleet812-sure-restarted
  v_floor office sure-redis || { echo "LEG7_POST_REFUSED (sure-redis is not the single 8.12.0 pod: do NOT restart the worker against the old redis)"; return 1; }
  # Record the empty schedule as an observation (positive control; not a STOP condition):
  kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r' | tee /tmp/redis-fleet812-sure-cron-empty    # expect 0 (record whatever it is)
  # The swap wiped the process hashes, so wait for the worker's heartbeat to re-register (<= ~60 s), then require busy_total=0:
  for i in $(seq 1 12); do
    R=$(kx office sure-redis sh -c 'B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "$(redis-cli scard processes) $B"')
    echo "t=$((i*5))s processes/busy_total=$R"; [ "${R%% *}" -ge 1 ] 2>/dev/null && [ "${R##* }" = 0 ] && { echo SIDEKIQ_IDLE; break; }; sleep 5
  done
  { [ "${R##* }" = 0 ] && [ "${R%% *}" -ge 1 ] 2>/dev/null; } || { echo "SIDEKIQ_BUSY_OR_UNSEEN: wait, re-run leg7_post; never restart a busy worker"; return 1; }
  # (The one imperative step: no GitOps way to order a restart AFTER another Deployment's rollout. maxSurge 0 - premise sure-worker-surge-zero.)
  kubectl rollout restart deploy/sure-worker -n office || return 1
  kubectl rollout status deploy/sure-worker -n office --timeout=300s || return 1
  date -u +%s > /tmp/redis-fleet812-sure-restarted && echo SURE_WORKER_RESTARTED
}
FILE=kubernetes/apps/office/sure/app/redis-helmrelease.yaml
SUBJ="chore(sure): redis 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 7)"
rm -f /tmp/redis-fleet812-sure-restarted
if leg_gate 7 && leg_run 7 office deploy/sure-redis redis:8.12.0-alpine leg7_edit; then leg7_post
else echo "LEG7_NOT_APPLIED_OR_NOT_ROLLED: sure-worker restart SKIPPED (if the line above says LEG7_PUSHED_NOT_ROLLED: wait_img office deploy/sure-redis redis:8.12.0-alpine, then run leg7_post by hand)"; fi
```

### Leg 8: office/paperless-redis

`leg_run` runs `drain_gate 8` (paperless `celery inspect active` `- empty -`, `celery_depth` `celery_total=0 unacked=0` over every `celery*` list incl. kombu priority
sub-queues, `unacked_index` 0) before the edit and again before the push; non-zero = `LEG8_NOT_APPLIED (drain gate)` = WAIT.
```bash
leg8_edit() {
  sed -i '' 's/^\([[:space:]]*image:[[:space:]]*redis:\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"
  #   37c37
  #   <         image: redis:8.10.1-alpine
  #   >         image: redis:8.12.0-alpine
}
FILE=kubernetes/apps/office/paperless-ngx/app/redis-deployment.yaml
SUBJ="chore(paperless): redis 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 8)"
if leg_gate 8; then leg_run 8 office deploy/paperless-redis redis:8.12.0-alpine leg8_edit; else echo LEG8_NOT_APPLIED; fi
```

### Leg 9: office/nextcloud-redis (last; signs every user out)

Announce first. The password, wrapper and NetworkPolicy are NOT edited: only the image line changes, so `requirepass` is
re-applied by the same wrapper from the same Secret item (never print it). Pick a moment right AFTER a `nextcloud-cron` Job
completed (schedule `*/5`) so the next tick lands on the new redis.
**In-flight check (file-locking state lives in this redis, and the swap drops it):** `drain_gate 9` (run by `leg_run`, twice) blocks on any running `occ` process
(`occ_procs=0`, a /proc scan; `NO_PROC_STOP` or any other output = WAIT) and on any active nextcloud Job. The operator also confirms no large WebDAV/desktop-client upload is mid-transfer (the request log carries no method lines, so this cannot be
measured from the cluster; a lock lost mid-upload fails that request). Either wait for it, or explicitly ACCEPT that an in-flight upload can
fail with a lock error and the client must retry (record the acceptance in the report). Users are signed out anyway (accepted, SD-11).
```bash
leg9_edit() {
  sed -i '' 's/^\([[:space:]]*image:[[:space:]]*redis:\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"
  #   52c52
  #   <         image: redis:8.10.1-alpine
  #   >         image: redis:8.12.0-alpine
}
kubectl get jobs -n office --sort-by=.metadata.creationTimestamp | grep nextcloud-cron | tail -2      # informational: when did the last cron Job complete
FILE=kubernetes/apps/office/nextcloud/app/redis-deployment.yaml
SUBJ="chore(nextcloud): redis 8.10.1-alpine -> 8.12.0-alpine (plan redis-fleet-8.12.0 leg 9)"
if leg_gate 9; then leg_run 9 office deploy/nextcloud-redis redis:8.12.0-alpine leg9_edit; else echo LEG9_NOT_APPLIED; fi
```

## 4. Verification (per leg, before the next leg starts)

`PONG` and Ready are what an EMPTY redis nobody talks to also shows, so each leg's contents gate is the consumer's own
state reappearing in the new server, and each names what it prints when it fails (`docs/sops/verification-contents-not-shape.md`).

**Floor for every leg** (shape only: proves the new binary runs, nothing more):
```bash
v_floor() {   # v_floor <ns> <deploy> - selects pods by the Deployment's OWN selector (a name prefix would also catch redisinsight-*)
  local ns=$1 d=$2 sel
  sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
  kubectl get pod -n $ns -l "$sel" -o json | python3 -c '
import sys, json
ps = [p for p in json.load(sys.stdin)["items"]
      if p["status"].get("phase") == "Running" and not p["metadata"].get("deletionTimestamp")]
imgs = sorted({c["image"] for p in ps for c in p["status"].get("containerStatuses", [])})
print("PODS", len(ps), imgs)
ok = len(ps) == 1 and imgs == ["docker.io/library/redis:8.12.0-alpine"]
print("FLOOR_OK" if ok else "FLOOR_FAIL"); sys.exit(0 if ok else 1)' \
  && kx $ns $d redis-cli info server | grep -i '^redis_version'
}
# PASS: "PODS 1 ['docker.io/library/redis:8.12.0-alpine']", FLOOR_OK, "redis_version:8.12.0".
# FAILS as PODS 2 (old pod still serving), an 8.10.x status image, or redis_version:8.10.x.
hr_ready() { [ "$(kubectl get helmrelease -n $1 $2 -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)" = True ]; }
durable_img() {   # durable_img <ns> <deploy>: the running pod's imageID is the digest section 2 b / fwd_proof proved (index or amd64). Prints what it read.
  local ns=$1 d=$2 sel id GI
  sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))') || return 1
  id=$(kubectl get pod -n $ns -l "$sel" -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'); GI=$(cat /tmp/redis-fleet812-index 2>/dev/null)
  echo "imageID=$id"
  [ -n "$id" ] && { case "$id" in *"$WANT_INDEX"|*"$WANT_AMD64") return 0;; esac; [ -n "$GI" ] && case "$id" in *"$GI") return 0;; esac; return 1; }
}
durable_live() {  # durable_live <ns> <deploy>: the 8.12 pod is the ONLY Running pod (v_floor), runs the proven digest, and the HelmRelease is Ready. A pre-swap or failed-upgrade state fails all of it.
  v_floor $1 $2 >/dev/null && durable_img $1 $2 && hr_ready $1 $2
}
v_rt() { kx $1 $2 sh -c 'redis-cli -n 15 set __plan_verify ok EX 60 >/dev/null; redis-cli -n 15 get __plan_verify; redis-cli -n 15 del __plan_verify >/dev/null'; }
# Round trip (scratch db 15, 60 s TTL). FAILS as (nil) / NOAUTH / connection refused instead of `ok`.
# superset, paperless and nextcloud carry REDISCLI_AUTH in the container env, so the same command authenticates there.
v_cons() { cons_snap > /tmp/redis-fleet812-consumers-now.txt; if diff "$BASE" /tmp/redis-fleet812-consumers-now.txt; then echo CONSUMERS_UNCHANGED; else echo CONSUMERS_CHANGED; fi; }
# Consumers NOT restarted (end of EVERY leg). PASS CONSUMERS_UNCHANGED; FAILS as CONSUMERS_CHANGED with the diff lines (a recreated
# pod or a raised restartCount). If a consumer is restarted deliberately under a leg's fallback, record it and re-baseline
# (`cons_snap > "$BASE"`) before the next leg.
```

### CONTENTS ASSERTIONS, per leg

**Leg 1: databases/redis (durable).** `v_floor databases redis; v_rt databases redis`, then the AOF the OLD server wrote was
LOADED by the new binary (a fresh empty server shows a 0 sentinel and would also pass `aof_enabled:1`):
```bash
S=$(cat "$BK/redis-aof-pre.tar.sentinel"); PRE=$(cat "$BK/redis-aof-pre.tar.dbsize"); : "${S:?backup sentinel missing}"
kx databases redis sh -c 'redis-cli info persistence | grep -E "^(aof_enabled|loading|aof_last_write_status|aof_last_bgrewrite_status|aof_rewrites|aof_last_rewrite_time_sec):"; ls -l /data/appendonlydir; head -c 9 /data/appendonlydir/*base.rdb; echo'
GOT=$(kx databases redis redis-cli get __fleet812_sentinel | tr -d '\r'); DB=$(kx databases redis redis-cli dbsize | tr -d ' \r')
echo "sentinel want=$S got=$GOT dbsize want=$PRE got=$DB"
proof_clear leg1-gate
if durable_live databases redis && [ -n "$S" ] && [ "$GOT" = "$S" ] && [ "$DB" = "$PRE" ] && proof_mark leg1-gate -; then echo AOF_STATE_RESTORED; else proof_clear leg1-gate; echo AOF_STATE_LOST; fi   # the marker is what retries_restore 1 requires
RW=$(kx databases redis redis-cli info persistence | tr -d '\r' | sed -n 's/^aof_rewrites://p')
[ "${RW:-x}" = 0 ] && echo AOF_NO_REWRITE_SINCE_START || echo "AOF_REWRITE_SEEN_OR_UNREAD aof_rewrites=${RW:-unread}: treat the base as REWRITTEN, section 5 leg 1 uses the tar"
```
PASS: `aof_enabled:1`, `loading:0`, both statuses `ok`, `appendonly.aof.manifest` present, **`AOF_STATE_RESTORED`** (the sentinel
written BEFORE the swap reads back and the key count is unchanged; a fresh server prints `got=` empty and `dbsize` 0). Record the
base-file magic line AND the rewrite evidence (`aof_rewrites`, `aof_last_rewrite_time_sec`, and the `ls -l` mtimes of the base file and
manifest against the pre-roll listing of section 2 f; the counter is per process, so an mtime change also counts): the pre-8.10
`REDIS0012` base is never rewritten unless a BGREWRITEAOF ran, so `REDIS0012` with `AOF_NO_REWRITE_SINCE_START` and unchanged mtimes
means a plain revert of the AOF leg may still restart 8.10.1; `REDIS0017` means 8.12 rewrote the base
and section 5 leg 1 must use the tar. FAILS as `AOF_STATE_LOST`, `aof_enabled:0`, an `err` status, or an empty directory.
Then delete the sentinel: `kx databases redis redis-cli del __fleet812_sentinel`. Then `v_cons`.

**Leg 2: superset.** `v_floor databases superset-redis-official; v_rt databases superset-redis-official`, then the celery worker
reconnected in-process and re-declared its queue:
```bash
kubectl exec -n databases deploy/superset-worker -c superset -- celery --app=superset.tasks.celery_app:app inspect ping 2>&1 | grep -c pong   # PASS: >= 1
kx databases superset-redis-official redis-cli exists _kombu.binding.celery                                                                 # PASS: 1
kx databases superset-redis-official redis-cli info clients | grep ^connected_clients                                                       # PASS: >= 8 [16]
```
FAILS as `inspect ping` printing `Error: No nodes replied within time constraint` (0 pong), `exists` -> 0 (worker not bound to this
broker), clients 1-2. Then `v_cons`.

**Leg 3: affine.** `v_floor office affine-redis; v_rt office affine-redis`, then the BullMQ workers re-attached and the queue
keyspace is back (db4 holds the `affine_job:*` keys; a fresh server has 0 there). Poll up to 3 min:
```bash
for i in $(seq 1 18); do
  W=$(kx office affine-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"')
  K=$(kx office affine-redis redis-cli -n 4 dbsize | tr -d ' \r')
  echo "t=$((i*10))s blocking_workers=$W db4_keys=$K"; [ "$W" -ge 6 ] && [ "$K" -ge 10 ] && { echo AFFINE_GATE_PASS; break; }; sleep 10
done
[ "$W" -ge 6 ] && [ "$K" -ge 10 ] || echo AFFINE_GATE_FAIL
#   PASS: workers >= 6 [8] AND db4 keys >= 10 [26]. FAILS as workers 0 / db4_keys 0 -> `kubectl rollout restart deploy/affine -n office`
#   ONCE (Recreate; state in affine-pg), re-baseline `cons_snap > "$BASE"`, re-run; still failing -> section 5.
kubectl port-forward -n office svc/affine 13010:3010 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s http://127.0.0.1:13010/info; echo      # PASS: JSON containing "AFFiNE". FAILS as empty / connection refused
kill $PF 2>/dev/null
```
Then `v_cons`.

**Leg 4: open-webui (sidecar only).** `v_floor ai open-webui-redis; v_rt ai open-webui-redis`, then
```bash
kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8080/api/version').read())" | diff - /tmp/redis-fleet812-owui-version && echo OWUI_VERSION_UNCHANGED
#   PASS: OWUI_VERSION_UNCHANGED. FAILS as a diff / connection error (app rolled or down).
kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.startTime}{" restarts="}{.status.containerStatuses[0].restartCount}{"\n"}' | diff - /tmp/redis-fleet812-owui0 && echo OWUI_APP_UNCHANGED
#   PASS: OWUI_APP_UNCHANGED. FAILS as a diff: the app pod was recreated (acceptable only if /api/version above is unchanged;
#   record it); a restart-count increase is a FAIL.
for i in $(seq 1 12); do
  C=$(kx ai open-webui-redis sh -c 'redis-cli client list | grep -c "addr=10\."')
  S=$(kx ai open-webui-redis sh -c 'redis-cli client list | grep -c "cmd=subscribe"')
  echo "t=$((i*10))s app_connections=$C subscribers=$S"; [ "$C" -ge 3 ] && [ "$S" -ge 2 ] && { echo OWUI_REATTACHED; break; }; sleep 10
done; [ "$C" -ge 3 ] && [ "$S" -ge 2 ] || echo OWUI_NOT_REATTACHED
#   PASS: OWUI_REATTACHED within 2 min (baseline 5 app connections, 2 `cmd=subscribe`). A fresh redis starts at 0 subscribers and only
#   the app's own listeners subscribe, so the gate cannot pass by itself. FAILS as OWUI_NOT_REATTACHED -> `kubectl rollout restart
#   sts/open-webui -n ai` once (image/DB unchanged), re-run the loop; still failing -> section 5.
```
CONTENTS ASSERTION, attended: sign in, open an existing chat (history renders; an empty list for an existing user is a FAIL), send
one message to an Ollama model and receive a streamed reply (the websocket -> redis path).

**Leg 5: tube-archivist (durable).** `v_floor download tube-archivist-redis; v_rt download tube-archivist-redis`, then the persisted
state came back, including the sentinel written minutes ago (proves the OLD server's shutdown save was loaded, not an hour-old file):
```bash
PRE=$(cat /tmp/redis-fleet812-ta-pre); S=$(cat /tmp/redis-fleet812-ta-sentinel); : "${PRE:?pre-swap dbsize file missing}" "${S:?sentinel missing}"
C=$(kx download tube-archivist-redis redis-cli exists ta:cookie | tr -d ' \r')
GOT=$(kx download tube-archivist-redis redis-cli get __fleet812_sentinel | tr -d '\r')
POST=$(kx download tube-archivist-redis redis-cli dbsize | tr -d ' \r')
kx download tube-archivist-redis sh -c 'redis-cli info persistence | grep -E "^(loading|rdb_last_bgsave_status):"; head -c 9 /data/dump.rdb; echo'
echo "cookie=$C sentinel want=$S got=$GOT pre=$PRE post=$POST floor=$((PRE*7/10))"
proof_clear leg5-gate
if durable_live download tube-archivist-redis && [ "$C" = 1 ] && [ -n "$S" ] && [ "$GOT" = "$S" ] && [ "$POST" -ge $((PRE*7/10)) ] && proof_mark leg5-gate -; then echo TA_STATE_RESTORED; else proof_clear leg5-gate; echo TA_STATE_LOST; fi   # the marker is what retries_restore 5 requires
```
PASS: `TA_STATE_RESTORED` (cookie=1, sentinel equal, post >= 70% of pre), `loading:0`, `rdb_last_bgsave_status:ok`. A dump that did NOT
load leaves ~3-6 fresh celery keys, no cookie and an empty sentinel, so the gate can fail on three independent counts. Record
the `dump.rdb` magic line (informational only: `REDIS0015` right after load is NOT a reason to trust a plain revert, because the revert's own
shutdown of the 8.12 pod writes `REDIS0017`; section 5 leg 5 is ALWAYS restore-based).
FAILS as `TA_STATE_LOST` / cookie 0 -> section 5 leg 5. Then
`kubectl exec -n download deploy/tube-archivist -- sh -c 'cd /app && celery -A task inspect ping 2>&1' | grep -c pong` (PASS: >= 1),
delete the sentinel (`kx download tube-archivist-redis redis-cli del __fleet812_sentinel`), then `v_cons`.

**Leg 6: immich.** `v_floor media immich-redis; v_rt media immich-redis`, then BullMQ workers re-attached. Poll up to 3 min:
```bash
for i in $(seq 1 18); do
  W=$(kx media immich-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"')
  S=$(kx media immich-redis sh -c 'redis-cli --scan --pattern "immich_bull:*:stalled-check" | wc -l' | tr -d ' ')
  echo "t=$((i*10))s blocking_workers=$W stalled_check_keys=$S"; [ "$W" -ge 15 ] && [ "$S" -ge 10 ] && { echo IMMICH_GATE_PASS; break; }; sleep 10
done
[ "$W" -ge 15 ] && [ "$S" -ge 10 ] || echo IMMICH_GATE_FAIL
#   PASS: workers >= 15 [19] and stalled-check keys >= 10 (they carry a ~30 s TTL, hence a poll with a floor). A fresh server starts at
#   0 for both. FAILS as workers 0 (ioredis did not reconnect) -> `kubectl rollout restart deploy/immich-server -n media` ONCE,
#   re-baseline, re-run; still failing -> section 5.
kubectl port-forward -n media svc/immich-server 12283:2283 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s http://127.0.0.1:12283/api/server/ping; echo    # PASS: {"res":"pong"}. FAILS as empty / connection refused
kill $PF 2>/dev/null
```
Attended (optional): Immich admin -> Jobs shows queues with workers; re-run "Missing" for any job type mid-flight at the swap. Then `v_cons`.

**Leg 7: sure.** `v_floor office sure-redis; v_rt office sure-redis`, then the schedule is re-registered and a worker heartbeats. The block REFUSES to judge unless
sure-redis is the new 8.12.0 pod AND `leg7_post` completed the worker restart (its `/tmp/redis-fleet812-sure-restarted` file): without both, the full 17-member schedule of the
OLD redis would make `SURE_SCHEDULE_RESTORED` pass trivially:
```bash
if v_floor office sure-redis && [ -s /tmp/redis-fleet812-sure-restarted ] && [ -s /tmp/redis-fleet812-sure-cron ]; then
  WANT=$(cat /tmp/redis-fleet812-sure-cron); EMPTY=$(cat /tmp/redis-fleet812-sure-cron-empty 2>/dev/null); GOT=
  # sidekiq-cron writes the schedule at Sidekiq startup, AFTER the pod is Ready: poll up to 60 s instead of reading once.
  for i in $(seq 1 12); do
    GOT=$(kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r'); echo "t=$((i*5))s cron_jobs:default=$GOT want=$WANT"
    [ "$GOT" = "$WANT" ] && break; sleep 5
  done
  echo "schedule before=$WANT after-swap=$EMPTY after-restart=$GOT"
  if [ "$GOT" = "$WANT" ]; then echo SURE_SCHEDULE_RESTORED; else echo SURE_SCHEDULE_FAIL; fi
else echo "SURE_SCHEDULE_NOT_ASSESSED_STOP (sure-redis is not the 8.12.0 pod, or leg7_post never finished: the old redis still holds the schedule)"; fi
#   PASS: SURE_SCHEDULE_RESTORED (before 17 -> after-swap 0 -> after-restart 17). FAILS as after-restart 0 (worker restart missing / did
#   not load the schedule) or a different count (read `smembers cron_jobs:default` before proceeding; never pass silently).
#   EMPTY (after-swap) is recorded as an observation/positive control, NOT a gate: if sidekiq-cron reloaded its schedule on its own the
#   value may be non-zero on a healthy run. STOP only if the FINAL count differs from the baseline.
kx office sure-redis redis-cli scard processes                          # PASS: >= 1 (Sidekiq heartbeat). FAILS as 0
kx office sure-redis redis-cli exists cron_job:default:sync_all_accounts # PASS: 1. FAILS as 0 (bank sync not scheduled)
kubectl port-forward -n office svc/sure 18085:80 >/dev/null 2>&1 & PF=$!; sleep 5
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:18085/up     # PASS: 200. FAILS as 000/5xx
kill $PF 2>/dev/null
```
Then `v_cons` (sure-web unchanged; sure-worker is not in the set).

**Leg 8: paperless.** `v_floor office paperless-redis; v_rt office paperless-redis`, then the consumer is bound to the new broker:
```bash
kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- celery --app paperless inspect ping 2>&1 | grep -c pong   # PASS: >= 1
kx office paperless-redis redis-cli exists _kombu.binding.celery                                                         # PASS: 1
```
FAILS as 0 pong or `exists` -> 0. Attended: drop one test PDF into the consume path per `docs/sops/paperless.md` and confirm it becomes
a document (`inspect ping` alone does not prove a task is delivered). Then `v_cons`.

**Leg 9: nextcloud.** `v_floor office nextcloud-redis; v_rt office nextcloud-redis` (`ok` proves the password in the Secret matches the one the
server enforces), then the AUTH CONTROL pair:
```bash
kx office nextcloud-redis sh -c 'env -u REDISCLI_AUTH redis-cli ping'
#   PASS: "NOAUTH Authentication required." FAILS as PONG: the server came up unauthenticated - STOP, section 5 leg 9.
#   Positive control: the same command printed NOAUTH on the 8.10.1 pod in section 2 f.
kx office nextcloud-redis redis-cli ping      # PASS: PONG (auth'd). FAILS as NOAUTH: password mismatch with the Secret.
```
Notify-push reconnect (positive signal paired with the absence grep; run in ONE call):
```bash
SINCE=$(kubectl get pod -n office -l app=nextcloud-redis -o jsonpath='{.items[0].status.startTime}')
NPIP=$(kubectl get pod -n office -l app=nextcloud-notify-push -o jsonpath='{.items[0].status.podIP}')
echo "since=$SINCE notify-push-ip=$NPIP"
for i in $(seq 1 18); do
  C=$(kx office nextcloud-redis redis-cli client list | grep -c "addr=$NPIP:")
  echo "t=$((i*10))s notify_push_clients=$C"; [ "$C" -ge 1 ] && { echo NOTIFY_PUSH_CONNECTED; break; }; sleep 10
done; [ "$C" -ge 1 ] || echo NOTIFY_PUSH_NOT_CONNECTED
kubectl logs -n office deploy/nextcloud-notify-push --since-time="$SINCE" | grep -ciE 'NOAUTH|WRONGPASS|AUTH failed|connection refused'
#   PASS: NOTIFY_PUSH_CONNECTED within 3 min AND the grep prints 0. FAILS as NOTIFY_PUSH_NOT_CONNECTED or a non-zero grep.
#   (If notify-push restarted itself on redis loss, the labelled lookup takes the NEW pod's IP; one self-restart is expected, CrashLoop is not.)
kubectl port-forward -n office svc/nextcloud 18082:8080 >/dev/null 2>&1 & PF=$!; sleep 5
curl -s http://127.0.0.1:18082/status.php     # PASS: "installed":true,"maintenance":false. FAILS as empty or "maintenance":true
kill $PF 2>/dev/null
kubectl get deploy -n office nextcloud-notify-push -o jsonpath='{.status.readyReplicas}{"\n"}'   # PASS: 1 within 3 min
```
CONTENTS ASSERTION: Nextcloud is writing to the new server.
1. The first `nextcloud-cron` Job created after `$SINCE` completes. `tail -1` of a sorted listing would show the PREVIOUS Job's `1/1`,
   so compare creationTimestamps (ISO-8601 UTC strings compare lexically). `cronjob/nextcloud-cron` is `*/5` with
   concurrencyPolicy Forbid and successfulJobsHistoryLimit 3, so one Job lands within about 5 min and the poll below allows 6 min.
   Re-derive `SINCE` if this is a new shell call (same expression as above):
```bash
SINCE=${SINCE:-$(kubectl get pod -n office -l app=nextcloud-redis -o jsonpath='{.items[0].status.startTime}')}; : "${SINCE:?}"
R=NEXTCLOUD_CRON_FAIL
for i in $(seq 1 36); do
  N=$(kubectl get jobs -n office -o json | SINCE="$SINCE" python3 -c '
import sys, json, os
j = [x for x in json.load(sys.stdin)["items"] if x["metadata"]["name"].startswith("nextcloud-cron-")
     and x["metadata"]["creationTimestamp"] > os.environ["SINCE"] and x["status"].get("succeeded") == 1]
print(len(j))')
  echo "t=$((i*10))s nextcloud-cron jobs succeeded after SINCE: $N"; [ "${N:-0}" -ge 1 ] && { R=NEXTCLOUD_CRON_OK; break; }; sleep 10
done; echo "$R"
```
   PASS: `NEXTCLOUD_CRON_OK` within 6 min. FAILS as `NEXTCLOUD_CRON_FAIL` (a failed or never-created Job; cron.php takes its file locks in
   this redis): read `kubectl get jobs -n office | grep nextcloud-cron` and the newest Job's logs before acting.
2. `dbsize >= 1`. A new server starts at 0, so 0 with a connected notify-push means Nextcloud is not writing here, BUT a first cron
   run that only takes and releases file locks can leave a healthy server at 0 (baseline 674 keys). So poll for about 2 min AFTER
   the cron Job, and let item 3 (the attended sign-in creating `PHPREDIS_SESSION:*`) satisfy it if the poll still reads 0:
```bash
for i in $(seq 1 12); do D=$(kx office nextcloud-redis redis-cli dbsize | tr -d ' \r'); echo "t=$((i*10))s dbsize=$D"; [ "${D:-0}" -ge 1 ] && { echo NC_DBSIZE_OK; break; }; sleep 10; done
[ "${D:-0}" -ge 1 ] || echo "NC_DBSIZE_ZERO (not yet a failure: decide after item 3)"
```
3. Attended: sign in, open one file, then `kx office nextcloud-redis sh -c 'redis-cli --scan --pattern "PHPREDIS_SESSION:*" | wc -l'` reads
   `>= 1`. FAILS as `0` after a successful sign-in; that FAIL (not a 0 at item 2) is what means Nextcloud is not writing to this redis.
   Record the post-roll `dbsize` in the report.

Then `v_cons` (nextcloud and sure-web pods unchanged; notify-push is not in the set).

### CONTROLS, window-wide

- CONTROL: **fleet uniformity and digest.** All nine pods must run the same bytes, and those bytes must be the index digest recorded in
  section 2 b. A mid-window tag re-push, or a node holding an older cached `8.12.0-alpine`, would split the fleet while every per-leg
  gate stays green. Run after leg 9. PASS `FLEET_IMAGE_UNIFORM` and `FLEET_MATCHES_PRECHECK_INDEX`; FAILS as `FLEET_IMAGE_SPLIT` (two
  digests: STOP, decide whether to re-pull the odd pod) or `FLEET_INDEX_DIFFERS_OR_UNRECORDED` (the tag moved since section 2 b, or the
  file is missing).
  Note: the index compare is against the registry INDEX digest recorded in section 2 b. A tag re-push between the pre-check and the pull
  gives `FLEET_INDEX_DIFFERS_OR_UNRECORDED` with a UNIFORM fleet; that is benign when the amd64 manifest pin (section 2 b) still matches. (The
  `8.10.1-alpine` tag was re-pushed after the nodes pulled it: nodes hold index `becdda6c...`, Docker Hub now serves `ef216d85...`, Hub
  `last_updated` 2026-09-21; relevant to rollback pulls, so compare the amd64 manifest there too.)
  Positive control: run BEFORE leg 1 it prints `FLEET_IMAGE_SPLIT` (8 pods on one 8.10.1 digest, affine on another,
  measured 2026-11-30: `becdda6c...` x8 and `38117873...` x1), so it is not blind.
  ```bash
  v_fleet() {
    for x in databases/redis databases/superset-redis-official download/tube-archivist-redis media/immich-redis office/nextcloud-redis \
             office/paperless-redis office/sure-redis office/affine-redis ai/open-webui-redis; do
      ns=${x%/*}; d=${x#*/}
      sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
      kubectl get pod -n $ns -l "$sel" -o json | python3 -c '
import sys, json
for p in json.load(sys.stdin)["items"]:
    if p["metadata"].get("deletionTimestamp") or p["status"].get("phase") != "Running": continue
    for c in p["status"].get("containerStatuses", []): print(c["imageID"])'
    done | sort | uniq -c | tee /tmp/redis-fleet812-fleet.txt
    if [ "$(wc -l < /tmp/redis-fleet812-fleet.txt | tr -d ' ')" = 1 ] && grep -q "^ *9 docker.io/library/redis@sha256:" /tmp/redis-fleet812-fleet.txt; then echo FLEET_IMAGE_UNIFORM; else echo FLEET_IMAGE_SPLIT; fi
    if [ -s /tmp/redis-fleet812-index ] && grep -q "$(cat /tmp/redis-fleet812-index)" /tmp/redis-fleet812-fleet.txt; then echo FLEET_MATCHES_PRECHECK_INDEX; else echo FLEET_INDEX_DIFFERS_OR_UNRECORDED; fi
  }
  ```
- CONTROL: metric `kube_pod_container_status_restarts_total` over the run (range = minutes since `T0`). PASS `NO_RESTARTS` or only
  `nextcloud-notify-push-*` (<= 2). FAILS as any other `RESTARTED <ns> <pod> <n>` line: explain it (predates T0, unrelated by its logs) or
  treat it as this plan's failure. The deliberate sure-worker roll creates a NEW pod (restartCount 0) and does not show.
  ```bash
  kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
  T0=$(cat /tmp/redis-fleet812-T0); M=$(( ( $(date -u +%s) - T0 ) / 60 + 5 ))
  curl -s -G http://127.0.0.1:9090/api/v1/query \
    --data-urlencode "query=increase(kube_pod_container_status_restarts_total{namespace=~\"databases|download|media|office|ai\"}[${M}m]) > 0" \
    | python3 -c '
import sys, json
r = json.load(sys.stdin)["data"]["result"]
for x in r: print("RESTARTED", x["metric"]["namespace"], x["metric"]["pod"], round(float(x["value"][1]), 1))
print("NO_RESTARTS") if not r else None' | tee /tmp/redis-fleet812-restarts.txt
  [ -s /tmp/redis-fleet812-restarts.txt ] || echo RESTART_QUERY_EMPTY_STOP     # no output at all = the query itself failed, not "no restarts"
  kill $PF 2>/dev/null
  ```
- CONTROL: alertnames `ImmichPodRestarted`, `ImmichRedisNotReady` (after leg 6), `SureRedisDown`, `SurePodRestarted` (10 min after leg 7) not
  firing. Confirm they are LOADED first (a rule Prometheus never loaded is silent forever). There is no dedicated alert for the other
  seven; their legs are covered by their own gates.
  ```bash
  kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
  curl -s http://127.0.0.1:9090/api/v1/rules | python3 -c '
import sys, json
names = {"ImmichPodRestarted","ImmichRedisNotReady","SureRedisDown","SurePodRestarted"}
got = {r["name"] for g in json.load(sys.stdin)["data"]["groups"] for r in g["rules"] if r.get("name") in names}
print("RULES_LOADED", len(got))' | tee /tmp/redis-fleet812-rules.txt   # PASS: RULES_LOADED 4 (fewer = NONE_FIRING below is not evidence)
  n=$(awk '/^RULES_LOADED/{print $2}' /tmp/redis-fleet812-rules.txt)
  if [ "$n" = 4 ]; then       # the alerts query only runs when all four rules are loaded: a missing rule can never be read as NONE_FIRING
    curl -s http://127.0.0.1:9090/api/v1/alerts | python3 -c '
import sys, json
names = {"ImmichPodRestarted","ImmichRedisNotReady","SureRedisDown","SurePodRestarted"}
a = [x for x in json.load(sys.stdin)["data"]["alerts"] if x["labels"].get("alertname") in names and x["state"] == "firing"]
print("FIRING", [(x["labels"]["alertname"], x["labels"].get("pod")) for x in a]) if a else print("NONE_FIRING")'
  else echo RULES_NOT_LOADED_STOP; fi                          # STOP and load the rules first
  kill $PF 2>/dev/null
  ```

Success = every leg's floor + round trip + contents assertion PASS, `CONSUMERS_UNCHANGED` after each leg, `AOF_STATE_RESTORED`,
`TA_STATE_RESTORED`, `SURE_SCHEDULE_RESTORED`, `FLEET_IMAGE_UNIFORM`, and the controls clean. Then delete both sentinels if a leg
did not, and keep `$BK` (the two backups, durable 0700 dir, files 0600) for 7 days; the TA backup holds the `ta:cookie` login cookie, so
remove it with a secure delete afterwards (`rm -P "$BK"/*; rmdir "$BK"` on macOS; a plain `rm` is not enough).

## 5. Rollback

Per leg, newest first, each leg reverted ALONE (one commit per leg). Seven of the nine instances are non-persistent: their
rollback is a revert plus the same consumer re-attach work as the forward leg. The two DURABLE ones are different because the
8.12 on-disk format is forward-only (section 1.2): read the magic line recorded by the leg gate FIRST.

**Script A: NON-DURABLE legs only (2, 3, 4, 6, 7, 8, 9). NEVER paste this for legs 1 or 5: those use Script B below, which does
the suspend, scale-down and restore BEFORE any push (Script A refuses them: `DURABLE_LEG_USE_SCRIPT_B`).**
It selects the commit BY THE LEG'S PLAN SUBJECT (`(plan redis-fleet-8.12.0 leg <N>)`), never by "newest commit touching the file": a Renovate PR (open-webui #505 is an
AUTO-lane PR on leg 4's file) can touch the same file and would otherwise be reverted by mistake. It validates the subject and that the commit touches exactly that one
file, and it PAUSES: the first pass prints the commit and its stat and stops with `A_PAUSED_REVIEW_STAT`; you re-run it with `CONFIRM=<the 8-char sha it printed>` after reading the stat.
A conflicting revert is aborted (`git revert --abort`), never left half-done in the shared worktree. Every `exit 1` below is inside the subshell, and nothing after it is part of the block.
```bash
LEGN=6          # the leg to roll back: 2|3|4|6|7|8|9
CONFIRM=        # pass 1: empty (prints the stat and stops). pass 2: CONFIRM=<8 chars printed by pass 1>
(   # subshell: `exit 1` must not close your shell
cd /Users/mu/code/cberg-home-nextgen
case $LEGN in
  2) FILE=kubernetes/apps/databases/superset/app/redis-deployment.yaml;;
  3) FILE=kubernetes/apps/office/affine/app/redis-helmrelease.yaml;;
  4) FILE=kubernetes/apps/ai/open-webui/app/helmrelease.yaml;;
  6) FILE=kubernetes/apps/media/immich/app/redis-helmrelease.yaml;;
  7) FILE=kubernetes/apps/office/sure/app/redis-helmrelease.yaml;;
  8) FILE=kubernetes/apps/office/paperless-ngx/app/redis-deployment.yaml;;
  9) FILE=kubernetes/apps/office/nextcloud/app/redis-deployment.yaml;;
  1|5) echo "DURABLE_LEG_USE_SCRIPT_B"; exit 1;;
  *) echo "BAD_LEG_STOP ($LEGN)"; exit 1;;
esac
[ -z "$(git status --porcelain -- "$FILE")" ] || { echo "FILE_DIRTY_STOP ($FILE has uncommitted changes)"; exit 1; }
SHA=$(git log -1 --format=%H --fixed-strings --grep="(plan redis-fleet-8.12.0 leg $LEGN)" -- "$FILE"); [ -n "$SHA" ] || { echo NO_LEG_COMMIT_STOP; exit 1; }
S=$(git log -1 --format=%s "$SHA")
case "$S" in chore*"(plan redis-fleet-8.12.0 leg $LEGN)") ;; *) echo "BAD_SHA_STOP (subject: $S) - if this is a 'revert:' subject the leg is ALREADY reverted"; exit 1;; esac
[ "$(git show --name-only --format= "$SHA")" = "$FILE" ] || { echo "BAD_SHA_STOP (commit does not touch exactly $FILE)"; exit 1; }
grep -q '8\.12\.0-alpine' "$FILE" || { echo "NOT_ON_8_12_STOP ($FILE no longer carries 8.12.0-alpine)"; exit 1; }
git show --stat "$SHA"          # that leg's 8.12.0 commit, and ONLY that file
SHORT=$(printf '%s' "$SHA" | cut -c1-8)
[ "$CONFIRM" = "$SHORT" ] || { echo "A_PAUSED_REVIEW_STAT: read the stat above, then re-run with CONFIRM=$SHORT"; exit 1; }
MSG=$(mktemp /tmp/redis-fleet812-revert.XXXXXX)
printf 'revert: %s\n\n%s\n%s\n' "$S" "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" "Claude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD" > "$MSG"
git diff --cached --quiet || { echo "STAGED_PATHS_PRESENT_STOP (another session has staged paths in the shared index; a revert would sweep them in)"; exit 1; }
git revert --no-commit "$SHA" || { echo "REVERT_CONFLICT_STOP: aborting the half-done revert"; git revert --abort; exit 1; }
git commit --only "$FILE" -F "$MSG" || { echo REVERT_COMMIT_FAILED_STOP; exit 1; }
[ "$(git log -1 --format=%s)" = "$(head -n 1 "$MSG")" ] || { echo SUBJECT_MISMATCH_STOP; exit 1; }     # a concurrent session swapped the message: do not push
git show --stat HEAD          # exactly that one file
git pull --rebase --autostash -q origin main && git push -q origin main || { echo PUSH_FAILED_STOP; exit 1; }
rm -f "$MSG"; echo "ROLLBACK_PUSHED leg $LEGN"
)
# then (only after ROLLBACK_PUSHED): wait_img <ns> deploy/<that redis> redis:8.10.1-alpine     (affine: redis:8.10.2-alpine)
```
Then re-run that leg's section 4 CONTENTS ASSERTION against the reverted pod (`v_floor` correctly prints FLOOR_FAIL because it expects
8.12.0; check `redis_version:` 8.10.x instead). A rollback is done only when the consumer is back on its old version AND its gate passes.

**Durable legs: restore procedure.** For **tube-archivist-redis (leg 5) the restore is UNCONDITIONAL, not a fallback**: any 8.12
shutdown (including the Recreate the revert itself causes, and the `scale 0` below) writes the RDB as v17, which 8.10.1 cannot load
(RDB_VERSION 15 at 8.10.1, 17 at 8.12.0), so a plain revert never works for it. For **databases/redis (leg 1, AOF)** use it when the base
file magic reads `REDIS0017`, when the reverted 8.10.1 pod crash-loops with `Can't handle RDB format version` (check: `kubectl logs -n <ns>
<redis deploy> --previous | grep -i 'format version'`), or when a leg gate reported `AOF_STATE_LOST`. It is the only imperative path in this
plan, it never deletes a PVC (storage-safety: `pvc/redis-data` is a Longhorn dynamic PV with reclaim `Delete`, so deleting that PVC would
destroy it; do not), and it restores the file the section 2 g proof already loaded successfully.

**FIRST ACTION on any failed durable leg: `flux suspend helmrelease`** (step 1 below), before reading logs or touching anything else. Both
HelmReleases carry `upgrade.remediation.retries: 3` and no `timeout` (5 min default) on main, verified live 2026-11-30, and both
Deployments are `Recreate` with exec probes. If the 8.12 pod loads its data, saves v17 and then fails probes, helm-controller rolls back
to 8.10.1 over a file 8.12 already saved as v17, which crash-loops while holding the RWO volume, all inside the same 5 minutes in which
the pre-commit hook, `wait_img` and the gates also run. Prevention is in the forward legs: the swap commit of legs 1 and 5 ALSO sets
`upgrade.remediation.retries: 0`, and the section 5 revert KEEPS it at 0 (Script B1 re-applies the zero after `git revert`; the success path restores 3
in the explicit follow-up commit after leg 5). Otherwise a double fault (the restored 8.10.1 pod failing readiness after resume) would make
helm-controller roll back to the last good revision, which is the 8.12.0 release when the 8.12 upgrade had `deployed` (a gate-detected data
failure, not a probe failure): the 8.12 spec would run again over restored data. Recovery from `$BK` exists either way.

**ORDER MATTERS (three races), and Script B's parts B1 -> B2 -> B3 are ordered so the order is structure, not a comment.** (1) Suspend the HelmRelease and scale
to 0 BEFORE pushing the revert: if the revert reconciles first, Flux starts an 8.10.1 pod against a v17 dump/AOF. (2) While the
HelmRelease is suspended the in-cluster HelmRelease object may still carry the 8.12.0 spec (until the Kustomization applies the revert).
**The 8.12 spec must never run again against restored data.** (3) `flux resume` makes helm-controller reconcile whatever spec the
cluster holds RIGHT NOW. If the revert push has not yet been applied by the child Kustomization (`tube-archivist` / `redis`), the HelmRelease still says
`8.12.0-alpine`, and helm-controller upgrades to 8.12 on resume; Helm's three-way merge ALSO resets `replicas` from the chart default
(1) in that same patch, overwriting the `kubectl scale` to 0. An 8.12 pod then starts on the freshly restored v15 data, and its SIGTERM
save during the later revert upgrade rewrites it as v17. So `replicas: 0` is NOT a safety property across a resume: the gate before
`flux resume` is on the in-cluster HELMRELEASE SPEC tag (must read exactly `8.10.1-alpine`), and the script aborts without resuming
otherwise. Because Helm re-sets replicas to 1 on resume, the Deployment normally starts the 8.10.1 pod by itself and the final
"scale to 1 only if still 0" is a no-op safety net, not the mechanism. The remediation setting is also reverted by the revert (section 3
legs 1 and 5 set `upgrade.remediation.retries: 0` in the swap commit; the section 5 revert keeps it `0`, a later commit restores `3`).

Substitution table (the commands below are written for tube-archivist-redis; for databases/redis use the right-hand column):

| | tube-archivist-redis | databases/redis |
|---|---|---|
| namespace | `download` | `databases` |
| HelmRelease / Deployment | `tube-archivist-redis` | `redis` |
| pod label | `app.kubernetes.io/instance=tube-archivist-redis` | `app.kubernetes.io/instance=redis` |
| claimName | `tube-archivist-redis-data` | `redis-data` |
| restore step | 3a (RDB file), ALWAYS | 3b (AOF tar), per the conditions above |
| PASS line | `dump.rdb` reads `REDIS0015` | `ls /data/appendonlydir` lists the manifest, base and incr files; base magic equals `$(cat "$BK/redis-aof-pre.tar.magic")` |

**Script B: DURABLE legs 1 and 5, in THREE parts, each a subshell `( ... )` (so `exit 1` never closes your shell and the helper functions
`wait_img` etc. stay visible), run in this order: B1 (suspend, scale 0, wait for delete, revert and push), B2 (restore pod and file
restore), B3 (HelmRelease-spec gate, resume, wait_img).** Paste the B0 variable block at the top of EACH part, in the same call (shell state
does not survive separate calls). The order is ENFORCED, not advised: B1 writes `$BK/rb.<release>.b1.ok` only as its very last line (after the revert is pushed or
found already pushed), B2 refuses to start (`B2_REFUSED_B1_NOT_DONE`) without it and writes `rb.<release>.b2.ok` only after the restored file is verified, and B3 refuses
(`B3_REFUSED_B2_NOT_DONE`) without that. Each part deletes its own marker and every later one at its start, so a stale marker from an earlier rollback never counts.
A STOP line therefore cannot be followed by the next part, however the blocks are pasted. Part-by-part rerun rules:
- **B1 is idempotent**: if the file already holds the `8.10.1-alpine` tag and `retries: 0`, it skips the revert and only checks the push. It
  never re-reverts its own revert commit (that would re-introduce the 8.12.0 tag in git): the SHA it picks must carry a `chore(...) (plan
  redis-fleet-8.12.0 leg 1|5)` subject and touch only that one file, else BAD_SHA_STOP. If a `retries_restore` follow-up commit landed after the swap and the
  `git revert` of the swap commit CONFLICTS on the neighbouring `retries` lines, B1 runs `git revert --abort` (no revert-in-progress state is ever left in the shared worktree),
  verifies the file is clean, then hand-merges: it rewrites ONLY the `tag: 8.12.0-alpine` line back to `8.10.1-alpine` and re-applies `retries: 0`, and the same shape checks apply.
- **B2** deletes any leftover `redis-restore` pod first, so it can be re-run after a failed `kubectl run` or wait timeout. It pulls the 8.10.1 binary BY DIGEST
  (`$BK/redis-8.10.1.digest`, recorded from the running 8.10.1 pods by `rec_pin` in section 2, because the tag `redis:8.10.1-alpine` was re-pushed on Docker Hub: nodes hold index
  `becdda6c...`, Hub serves `ef216d85...`), then records the pod's `imageID` and compares it to that digest and the binary's `redis-server --version` to `v=8.10.1`
  BEFORE any file is written to the PVC (`RESTORE_IMAGE_MISMATCH_STOP` / `RESTORE_VERSION_WRONG_STOP` delete the pod and stop).
- **B3's first action is the HelmRelease-spec gate; resume comes only after it passes.** After `HR_STILL_8_12_DO_NOT_RESUME` re-run ONLY B3
  (the gate loop, then resume); never B1 again (the revert is already pushed; the gate is waiting for the child Kustomization to apply it).
```bash
# ---- B0: per-leg variables (paste at the top of B1, B2 and B3). TA = leg 5 (default); for databases/redis (leg 1) use the second line
BK="$HOME/.local/state/redis-fleet812-bk"; cd /Users/mu/code/cberg-home-nextgen
NS=download; REL=tube-archivist-redis; CLAIM=tube-archivist-redis-data; CKEY=main; KS=tube-archivist
FILE=kubernetes/apps/download/tube-archivist/app/redis-helmrelease.yaml
#   leg 1: NS=databases REL=redis CLAIM=redis-data CKEY=redis KS=redis FILE=kubernetes/apps/databases/redis/app/helmrelease.yaml
case "$NS/$REL/$CKEY/$KS" in download/tube-archivist-redis/main/tube-archivist|databases/redis/redis/redis) ;; *) echo BAD_LEG_VARS; false;; esac
RB1="$BK/rb.$REL.b1.ok"; RB2="$BK/rb.$REL.b2.ok"       # rollback-order markers (B1 -> B2 -> B3)
```
**B1: suspend, scale 0, wait, revert (keeping `retries: 0`) and push.**
```bash
(
# <paste B0 here, then:>
[ "$NS/$REL" = download/tube-archivist-redis ] || [ "$NS/$REL" = databases/redis ] || { echo BAD_LEG_VARS; exit 1; }
rm -f "$RB1" "$RB2"          # B1 starts a new rollback: no earlier B1/B2 completion counts any more
case "$REL" in redis) LGM=leg1-gate;; tube-archivist-redis) LGM=leg5-gate;; *) echo BAD_LEG_VARS; exit 1;; esac
rm -f "$BK/proof.$LGM.ok"    # this leg's forward gate marker is now false: retries_restore must not see it, and legs after it must refuse (inter-leg gate)
# 1. FIRST: stop Helm from acting, then free the PVC, BEFORE anything is pushed
flux suspend helmrelease -n $NS $REL || exit 1
kubectl scale -n $NS deploy/$REL --replicas=0 || exit 1
kubectl wait -n $NS --for=delete pod -l app.kubernetes.io/instance=$REL --timeout=180s 2>/dev/null
#   `kubectl wait` errors with "no matching resources found" when the pod is ALREADY gone; that is success, not a stuck pod. Count instead:
PODS=$(kubectl get pod -n $NS -l app.kubernetes.io/instance=$REL -o name) || { echo KUBECTL_FAILED_STOP; exit 1; }
[ "$(printf '%s' "$PODS" | grep -c . || true)" = 0 ] || { echo POD_NOT_GONE_STOP; exit 1; }
# 2. revert the leg commit and push (the release is suspended, so nothing acts on it yet). IDEMPOTENT: skip when already reverted.
git fetch -q origin main
T=$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.10\.1-alpine$' "$FILE"); Z=$(grep -c '^      retries: 0$' "$FILE")
if [ "$T" = 1 ]; then
  [ "$Z" = 1 ] || { echo "REVERTED_WITHOUT_RETRIES_ZERO_STOP: set the upgrade retries to 0 in $FILE and commit that alone"; exit 1; }
  [ -z "$(git diff origin/main -- "$FILE")" ] || { echo "REVERT_PRESENT_BUT_NOT_PUSHED_STOP: git pull --rebase --autostash -q origin main && git push -q origin main"; exit 1; }
  echo "REVERT_ALREADY_APPLIED_AND_PUSHED (skipping the revert)"
else
  SHA=$(git log -1 --format=%H --grep='plan redis-fleet-8.12.0 leg ' -- "$FILE"); [ -n "$SHA" ] || { echo NO_LEG_COMMIT_STOP; exit 1; }
  S=$(git log -1 --format=%s "$SHA")
  case "$S" in chore*"(plan redis-fleet-8.12.0 leg "[15]")") ;; *) echo "BAD_SHA_STOP (subject: $S)"; exit 1;; esac
  [ "$(git show --name-only --format= "$SHA" | grep -c .)" = 1 ] || { echo "BAD_SHA_STOP (commit touches more than one file)"; exit 1; }
  git show --stat "$SHA"          # that leg's 8.12.0 commit, ONLY that file
  MSG=$(mktemp /tmp/redis-fleet812-revert.XXXXXX)
  printf 'revert: %s\n\n%s\n\n%s\n%s\n' "$S" "Restores the 8.10.1 tag; upgrade.remediation.retries stays 0 until a follow-up commit restores 3 (plan redis-fleet-8.12.0 section 5)." \
    "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" "Claude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD" > "$MSG"
  git diff --cached --quiet || { echo "STAGED_PATHS_PRESENT_STOP (another session has staged paths in the shared index)"; exit 1; }
  if ! git revert --no-commit "$SHA"; then
    # a retries_restore follow-up after the swap can make the revert conflict on the neighbouring retries lines: never leave a revert-in-progress state
    echo "REVERT_CONFLICT: aborting the revert, hand-merging the tag line only"
    git revert --abort || { echo REVERT_ABORT_FAILED_STOP; exit 1; }
    [ -z "$(git status --porcelain -- "$FILE")" ] || { echo "FILE_DIRTY_AFTER_ABORT_STOP"; exit 1; }
    sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.12\.0-alpine$/\18.10.1-alpine/' "$FILE"
    sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)[0-9][0-9]*$/\10/' "$FILE"      # whatever the follow-up left there: the rollback keeps 0
  fi
  sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)3$/\10/' "$FILE"      # the revert (or the follow-up) left 3: keep 0 (double-fault guard)
  [ "$(grep -c '^      retries: 0$' "$FILE")" = 1 ] && [ "$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.10\.1-alpine$' "$FILE")" = 1 ] || { echo REVERT_SHAPE_WRONG_STOP; exit 1; }
  git commit --only "$FILE" -F "$MSG" || { echo REVERT_COMMIT_FAILED_STOP; exit 1; }
  [ "$(git log -1 --format=%s)" = "$(head -n 1 "$MSG")" ] || { echo SUBJECT_MISMATCH_STOP; exit 1; }
  case "$(git log -1 --format=%s)" in *"plan redis-fleet-8.12.0 leg "*) ;; *) echo "SUBJECT_LACKS_PLAN_MARKER_STOP"; exit 1;; esac
  git show --stat HEAD          # exactly that one file
  git pull --rebase --autostash -q origin main && git push -q origin main || { echo PUSH_FAILED_STOP; exit 1; }; rm -f "$MSG"
fi
date -u +%s > "$RB1" && echo "B1_DONE $REL"     # LAST line: reached only if no `exit 1` above fired
)
```
**B2: one-shot restore pod on the SAME PVC with the ROLLBACK binary** (client-side dry-run of this exact override was checked 2026-11-30).
```bash
(
# <paste B0 here, then:>
case "$NS/$REL/$CKEY/$KS" in download/tube-archivist-redis/main/tube-archivist|databases/redis/redis/redis) ;; *) echo BAD_LEG_VARS; exit 1;; esac
[ -s "$RB1" ] || { echo "B2_REFUSED_B1_NOT_DONE (run B1 to its B1_DONE line first)"; exit 1; }
rm -f "$RB2"
# the ROLLBACK binary, by DIGEST: the tag redis:8.10.1-alpine was re-pushed on Docker Hub (nodes hold index becdda6c..., Hub serves ef216d85...)
DIG=$(cat "$BK/redis-8.10.1.digest" 2>/dev/null); printf '%s' "$DIG" | grep -Eq '^sha256:[0-9a-f]{64}$' || { echo NO_PIN_DIGEST_STOP; exit 1; }
IMG="docker.io/library/redis@$DIG"
kubectl delete pod -n $NS redis-restore --ignore-not-found --wait=true >/dev/null 2>&1       # re-run safe
kubectl run redis-restore -n $NS --image="$IMG" --restart=Never --overrides='{"spec":{"containers":[{"name":"redis-restore","image":"'"$IMG"'","command":["sleep","900"],"volumeMounts":[{"name":"d","mountPath":"/data"}]}],"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"'"$CLAIM"'"}}]}}' || exit 1
kubectl wait -n $NS --for=condition=Ready pod/redis-restore --timeout=180s || { kubectl delete pod -n $NS redis-restore --wait=false; echo RESTORE_POD_NOT_READY_STOP; exit 1; }
# record and compare what actually runs, BEFORE anything is written to the PVC
RID=$(kubectl get pod -n $NS redis-restore -o jsonpath='{.status.containerStatuses[0].imageID}')
case "$RID" in *"@$DIG") echo "RESTORE_IMAGE_MATCH imageID=$RID";; *) echo "RESTORE_IMAGE_MISMATCH_STOP imageID=[$RID] want=...@$DIG"; kubectl delete pod -n $NS redis-restore --wait=false; exit 1;; esac
V=$(kubectl exec -n $NS redis-restore -- redis-server --version | tr -d '\r')
case "$V" in *"v=8.10.1"*) echo "RESTORE_VERSION_OK $V";; *) echo "RESTORE_VERSION_WRONG_STOP [$V]"; kubectl delete pod -n $NS redis-restore --wait=false; exit 1;; esac
# 3a. tube-archivist (RDB, ALWAYS): put the proven v15 snapshot back, owner redis, mode 600 (as the live file was)
if [ "$REL" = tube-archivist-redis ]; then
  kubectl exec -i -n $NS redis-restore -- sh -c 'cat > /data/dump.rdb && chown redis:redis /data/dump.rdb && chmod 600 /data/dump.rdb' < "$BK/ta-pre.rdb" || exit 1
  kubectl exec -n $NS redis-restore -- sh -c 'ls -l /data'
  M=$(kubectl exec -n $NS redis-restore -- sh -c 'head -c 9 /data/dump.rdb' | tr -d '\r'); RS=$(kubectl exec -n $NS redis-restore -- sh -c 'wc -c < /data/dump.rdb' | tr -d ' \r')
  { [ "$M" = "$(head -c 9 "$BK/ta-pre.rdb")" ] && [ "$M" != REDIS0017 ] && [ "$RS" = "$(wc -c < "$BK/ta-pre.rdb" | tr -d ' ')" ]; } || { echo "RESTORE_FILE_WRONG_STOP (magic=[$M] size=[$RS])"; exit 1; }     # PASS: REDIS0015 and the backup's size
else
# 3b. databases/redis (AOF), per the conditions above: replace the whole appendonlydir from the tar
  kubectl exec -i -n $NS redis-restore -- sh -c 'rm -rf /data/appendonlydir && tar -xf - -C /data' < "$BK/redis-aof-pre.tar" || exit 1
  kubectl exec -n $NS redis-restore -- sh -c 'ls -l /data/appendonlydir'
  M=$(kubectl exec -n $NS redis-restore -- sh -c 'head -c 9 /data/appendonlydir/*base.rdb' | tr -d '\r'); N=$(kubectl exec -n $NS redis-restore -- sh -c 'ls /data/appendonlydir | grep -c .' | tr -d ' \r')
  { [ -n "$M" ] && [ "$M" = "$(cat "$BK/redis-aof-pre.tar.magic")" ] && [ "${N:-0}" -ge 3 ]; } || { echo "RESTORE_FILE_WRONG_STOP (magic=[$M] files=[$N])"; exit 1; }  # PASS: manifest + base + incr; magic equals the recorded one. (There is NO dump.rdb here.)
fi
# 4. remove the scratch pod
kubectl delete pod -n $NS redis-restore || exit 1
date -u +%s > "$RB2" && echo "B2_DONE $REL"     # LAST line: only after the file was verified and the pod removed
)
```
**B3: GATE ON THE IN-CLUSTER HELMRELEASE SPEC, then resume, then wait_img.** The hard gate is the HelmRelease spec itself (tag AND upgrade
retries 0). The secondary line reads the CHILD Kustomization that applies this HelmRelease (`tube-archivist` in `download`, `redis` in `databases`),
NOT `cluster-apps`: `cluster-apps` reaching the SHA does not mean the child applied the spec. Re-runnable (the gate is first).
```bash
(
# <paste B0 here, then:>
case "$NS/$REL/$CKEY/$KS" in download/tube-archivist-redis/main/tube-archivist|databases/redis/redis/redis) ;; *) echo BAD_LEG_VARS; exit 1;; esac
[ -s "$RB2" ] || { echo "B3_REFUSED_B2_NOT_DONE (run B2 to its B2_DONE line first)"; exit 1; }
HRTAG=; HRRET=
for i in $(seq 1 30); do
  HRTAG=$(kubectl get helmreleases.helm.toolkit.fluxcd.io -n $NS $REL -o jsonpath="{.spec.values.controllers.$CKEY.containers.app.image.tag}")
  HRRET=$(kubectl get helmreleases.helm.toolkit.fluxcd.io -n $NS $REL -o jsonpath='{.spec.upgrade.remediation.retries}')
  [ "$HRTAG" = 8.10.1-alpine ] && [ "$HRRET" = 0 ] && break; sleep 10                  # wait up to 5 min for the child Kustomization to apply the pushed revert
done
[ "$HRTAG" = 8.10.1-alpine ] && [ "$HRRET" = 0 ] || { echo "HR_STILL_8_12_DO_NOT_RESUME (spec tag=$HRTAG upgrade retries=$HRRET)"; echo "check: kubectl get kustomization.kustomize.toolkit.fluxcd.io -n $NS $KS (revision must reach the pushed SHA); the release stays suspended and scaled to 0; re-run ONLY B3"; exit 1; }
echo "HR_SPEC_OK tag=$HRTAG retries=$HRRET child-kustomization=$NS/$KS applied-revision=$(kubectl get kustomization.kustomize.toolkit.fluxcd.io -n $NS $KS -o jsonpath='{.status.lastAppliedRevision}') pushed=$(git rev-parse HEAD)"
#   (secondary only: the applied revision should be, or descend from, the pushed SHA; the spec gate above is the hard gate.
#    The tag key is `controllers.main` for tube-archivist-redis and `controllers.redis` for databases/redis; CKEY selects it.)
# 5. resume. Helm re-sets replicas to 1 here, so the 8.10.1 pod starts by itself; the loop below is the SECONDARY check.
flux resume helmrelease -n $NS $REL || exit 1
WANT=redis:8.10.1-alpine; GOT=; REP=
for i in $(seq 1 60); do
  GOT=$(kubectl get deploy -n $NS $REL -o jsonpath='{.spec.template.spec.containers[0].image}')
  REP=$(kubectl get deploy -n $NS $REL -o jsonpath='{.spec.replicas}')
  [ "$GOT" = "$WANT" ] && break
  [ "${REP:-0}" != 0 ] && { echo "REPLICAS_NOT_ZERO_BEFORE_SPEC_REVERTED (replicas=$REP spec=$GOT): scale to 0 NOW and restore again"; break; }
  sleep 10
done
if [ "$GOT" = "$WANT" ]; then
  [ "${REP:-0}" = 0 ] && kubectl scale -n $NS deploy/$REL --replicas=1      # normally a no-op: resume already reset replicas to 1
  wait_img $NS deploy/$REL redis:8.10.1-alpine
else echo "SPEC_NOT_REVERTED (spec=$GOT): do NOT scale up; check the revert push and the HelmRelease"; fi
)
```
After a rollback the HelmRelease keeps `upgrade.remediation.retries: 0`: restore `3` in a follow-up commit once the leg gate below has passed.
Then the leg gate again: leg 5 `TA_STATE_RESTORED` evaluates against the BACKUP's sentinel/dbsize (`$BK/ta-pre.rdb.sentinel`, `.dbsize`),
leg 1 `AOF_STATE_RESTORED` likewise. Data written after the backup (celery task keys; for databases/redis nothing, it holds no consumer
data) is lost by design; the only durable app value is `ta:cookie`. Last resort for the whole volume: restore from the section 2 g1
Longhorn backup per `docs/sops/backup.md` "Restore from Backup". Delete the sentinel key afterwards.

Leg-specific additions:
- **Leg 7 (sure):** the revert swaps redis again, so the schedule is empty again: `kubectl rollout restart deploy/sure-worker -n office` once
  more, then assert `scard cron_jobs:default` equals `/tmp/redis-fleet812-sure-cron` (17). Forgetting this is the one way a rollback here
  causes silent harm (no bank sync until the next worker restart).
- **Leg 6 (immich):** after the revert re-run the leg-6 poll; `kubectl rollout restart deploy/immich-server -n media` is the fallback.
  Queued jobs lost in either direction are re-run from the admin Jobs page ("Missing").
- **Leg 4 (open-webui):** the revert is complete (sidecar has no volume, app/DB never touched). Re-run the leg-4 re-attach loop; if the app
  is stuck, `kubectl rollout restart sts/open-webui -n ai`. No sqlite restore path exists or is needed.
- **Leg 3 (affine):** revert, re-run the leg-3 loop; `kubectl rollout restart deploy/affine -n office` is safe (Recreate, state in affine-pg).
- **Leg 9 (nextcloud-redis, auth path):** only the image line reverts; wrapper, Secret and NetworkPolicy are identical on both sides.
  Assert NOAUTH unauth'd, PONG auth'd, notify-push CONNECTED. If the server is up but `PONG` fails with NOAUTH while auth'd, the Secret and
  the running server disagree: `kubectl rollout restart deploy/nextcloud-redis -n office` (re-reads the Secret); never disable `requirepass`,
  never edit or print the Secret. Users sign in again either way.
- **Helm wedged `pending-upgrade`** on any app-template leg: `docs/sops/application-update.md` section 11 (`helm rollback <rel> <rev> -n <ns>
  --wait=false`, then `flux reconcile helmrelease -n <ns> <rel> --force`). Revisions on 2026-11-30 (chart app-template 5.3.0): redis 16,
  tube-archivist-redis 17, immich-redis 13, sure-redis 15, affine-redis 16; open-webui 61 (chart open-webui-17.5.0). Read them fresh at the window.

Cleanup after a successful window (not a rollback): `rm -f /tmp/redis-fleet812-*` and `find "$BK" -maxdepth 1 -name 'proof.*.ok' -delete` (the next window deletes them at its start anyway); keep `$BK` (`$HOME/.local/state/redis-fleet812-bk`, 0700) 7 days,
then secure-delete it: `rm -P "$BK"/*; rmdir "$BK"` (the TA backup contains the `ta:cookie` login cookie).

## 6. Interference notes

- **Blast radius is per leg**: each redis serves one app. No shared storage, no gateway/DNS/CNI change, no reboot. Two Longhorn PVCs are
  remounted by their own Recreate (no delete): the storage-safety CIFS/NFS pre-flight is N/A, the Longhorn rules in section 5 apply.
- **Nextcloud users are signed out** at leg 9 (accepted, SD-11); announce first. The plan still stays human-gated (durable legs, sure
  schedule gate, attended checks, fresh GO).
- **Window.** Sunday attended (135 min of a 180-min budget; sat-attended 70 does not fit). Avoid the slots holding `flux-oci-chart-sources`
  (2026-12-13) and `postgres-digest-refresh-2026-11` (2026-12-20); section 2 e reads the scheduler and fails loudly if the slot is shared.
- **Same-night Step 0**: it cannot touch these nine (lockstep PLAN lane). A kube-prometheus-stack bump it lands that night is a STOP (section 4
  reads Prometheus). Other redis consumers are not auto-moved, so section 2 e expects all nine on their section 1.1 tags.
- **open-webui Renovate PRs**: #505 (app v0.13.0 -> v0.13.5) touches the same HelmRelease file and is AUTO lane. If Step 0 lands it the same
  night, section 2 j fails until it has rolled (wait, then proceed: the `v0.13.x` premise still passes). A chart major (17.5.0 -> 18.x)
  fails premise `open-webui-chart-current`: re-plan leg 4.
- **Superseded plans.** `redis-fleet-8.10.3` and `redis-fleet-8.10.2` are marked `superseded` (files kept). Their refs in other plans are
  INERT (the scheduler guard matches only a plan that names 8.12.0 or is named by it). Reciprocal `redis-fleet-8.12.0` entries were added
  2026-11-30 to the live plans that still named only 8.10.x: nextcloud-mcp-0.202.1 (blocked), nextcloud-mcp-0.206.0 (blocked),
  nocodb-2026.10.1 (draft). Other plans naming 8.10.x are superseded/executed.
- **Order around Nextcloud:** any Nextcloud chart/server plan must be serialized BEFORE leg 9 in a different night, never the same hour.
- **Same HelmReleases, out of scope:** app-template chart bumps for redis / tube-archivist-redis / immich-redis / sure-redis / affine-redis and
  any open-webui chart bump: serialize with this plan.
- **Repo corrections found while planning (not made here, planner writes only plan files, except item 1):**
  1. DONE (committed with this plan revision): `runbooks/auto-update-policy.yaml` `*sure-redis*` deny reason said `cron_jobs:default` "has 11
     members"; live is 17. It now says "equals the pre-swap count", as this plan's gate does.
  2. `*immich-redis*` deny reason still says the redis image "moves as ONE lockstep fleet through the redis-fleet window plan". True while the
     lockstep rule groups all nine under one plan; keep it in step if the lockstep scope is narrowed again (F-8792dba3 history).
  3. Once this plan executes, F-8792dba3 and F-4072d262 can be closed against the final leg commit
     (`policy-cli.py finding close <id> --commit <sha>`); the nine per-consumer version findings close by themselves on the next sweep.
  4. There is no deny rule for `databases/redis` and `tube-archivist-redis` against a FUTURE redis minor once they are on 8.12 (a later
     auto bump plus an auto-revert would hit the same forward-only RDB trap). Consider a `max: patch` deny for both, or an RDB-version
     check in Step 0's revert path, after this plan lands.
