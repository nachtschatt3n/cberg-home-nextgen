---
plan_id: music-assistant-server-2.11.0
component: music-assistant-server
pr: 754                               # Renovate "feat(container): update ghcr.io/music-assistant/server ( 2.10.16 → 2.11.1 )"
                                      # (Renovate retargeted it from 2.11.0), OPEN, MERGEABLE; diff is exactly the one `tag:`
                                      # line (gh pr diff 754, 2026-12-20).
kind: image
current: "2.10.16"                    # MEASURED 2026-12-17, same 2026-12-20: deploy/music-assistant-server container app
                                      # ghcr.io/music-assistant/server:2.10.16 (digest sha256:438e425a...), pod 3/3, 0 restarts,
                                      # on k8s-nuc14-01; GET :8095/info -> server_version 2.10.16, schema_version 65.
target: "2.11.1"                      # RETARGETED 2026-12-20 from 2.11.0 (section 1.0). Stable release, published
                                      # 2026-12-18T23:35:42Z (prerelease false; GitHub releases/latest = 2.11.1). Index digest
                                      # sha256:bc5fc89e943cd4821ee8af1c810a426c95121d9021cc4d8c7fd1105463bf84cc (ghcr.io, amd64 +
                                      # arm64); the tags stable, latest, 2 and 2.11 carry the same digest, beta does not.
                                      # plan_id, file name and the pre-2.11.0 / pre-2-11-0 object names keep the old number.
update_type: minor                    # semver minor, but the app's own notes carry a "Breaking Changes" section and three
                                      # forward-only on-disk migrations (section 1.3).
risk: medium                          # data: forward-only migrations of settings.json, library.db, auth.db (all backed up COLD
                                      # and restore-proven first, step 3.0); behaviour: 6 enabled universal-player wrappers
                                      # converted, 1 removed by design (1.3(a)), three enabled provider configs retired, one
                                      # provider moved to a downloaded community package (1.3(c)).
est_duration_min: 100                 # 2 pre-checks + baselines + HA snapshot + private git worktree + hook smoke 12 . 3.0 cold
                                      # backup (suspend, scale 0, reattach, backup pod, BASE/backup/proof, sync, Longhorn
                                      # snapshot + Backup, pod delete; 9 separate invocations) 14 . 3.1-3.3 edit/commit/push,
                                      # HR-tag gate, resume, ~760 MB image pull (uncached on every node), first-boot migrations
                                      # 14 . 4 gates: contents (up to 3 re-streams 60 s apart) + /mcp + intents 7, HA compare
                                      # (--settle 300; +5 on its one re-run) + registry 8, 3-min settle 3, listening tests incl.
                                      # two voice checks 8, CONTROL window overlap 3 . 3.4 remediation restore + no-roll check +
                                      # worktree removal 5 . slack 26 (the agent's own turn latency between ~25 invocations).
                                      # ESTIMATE, not measured. Outage tails (3.3a webhook miss, helm's default 5 min wait on a
                                      # slow pull, an extra Longhorn detach/attach) can add ~15. Rung 1 rollback adds ~25 (worst
                                      # case ~140 total); ~25-35 by the household notice, longer with no fixed end on Rung 2/3.
needs_reboot: false
touches:
  namespaces: [home-automation, storage]
  resources:                          # every object below verified to EXIST live 2026-12-17 (or stated as created here)
    - helmrelease/music-assistant-server      # git edit: app image tag AND spec.upgrade.remediation.retries 3 -> 0 (3.1);
                                              # retries restored to 3 in a follow-up commit (3.4). Suspended/resumed in 3.0/3.3.
    - kustomization/music-assistant-server    # ns home-automation (NOT flux-system as ks.yaml reads); reconcile fallback only
    - deployment/music-assistant-server      # strategy Recreate (measured); scaled 0 in 3.0, 1 in 3.3
    - service/music-assistant-server         # LoadBalancer 192.168.55.29 (ports 80/8095/8097/5000/8927); no change, no endpoints during the outage
    - pvc/music-assistant-config             # RWO longhorn-static; MIGRATED FORWARD on first boot (rollback class)
    - volume.longhorn.io/music-assistant-config   # ns storage; attached/healthy, 2 replicas; detached/reattached twice
    - volumeattachment.longhorn.io/music-assistant-config   # carries a stale snapshot-controller ticket (1.7); not edited
    - snapshot.longhorn.io/music-assistant-pre-2-11-0   # ns storage; CREATED by 3.0g1 (absent 2026-12-17)
    - backup.longhorn.io/music-assistant-pre-2-11-0     # ns storage; CREATED by 3.0g2 from that snapshot (absent 2026-12-17)
    - pod/ma-backup-pre-2-11-0               # CREATED and DELETED in 3.0 (one-off, 2.10.16 image, sleep 7200)
    - pod/ma-restore-pre-2-11-0              # section 5 Rung 1 only
    - httproute/music-assistant-server       # envoy-internal; unchanged, routes to the restarted pod
    - httproute/music-assistant-sendspin     # unchanged
    - httproute/music-assistant-alexa-api    # envoy-external (public edge); unchanged, serves nothing during the outage
    - httproute/music-assistant-alexa-stream # envoy-external; unchanged
  shared: [longhorn, home-assistant-smarthome, envoy-external, sendspin-speakers, monitoring, ha-voice-pipeline]
                                      # longhorn: RWO detach/attach of music-assistant-config (twice) + one snapshot/backup.
                                      # home-assistant-smarthome: HA's music_assistant integration (27 live entities) reloads
                                      #   on the disconnect; HA is NOT restarted.
                                      # envoy-external: the two public alexa routes serve nothing during the outage.
                                      # sendspin-speakers: Echo Shows / HA Voice / HA Connect AUX lose MA audio during the outage.
                                      # monitoring: section 4 CONTROL lines read kube-state-metrics through Prometheus.
                                      # ha-voice-pipeline: 4.8 checks 5 and 7 speak to a voice satellite; voice-support-0.4.0
                                      #   (draft) declares the same surface. Run-order note, NOT a conflict: never let both
                                      #   plans' voice checks run back to back without a settle, or a voice fail is ambiguous.
depends_on: []
conflicts_with:
  # window-level conflicts only (narrowed rule 2026-12-14); ordering-only overlaps are in touches.shared
  - app-template-5.4.0                # (a) same HelmRelease/file: music-assistant-server/app/helmrelease.yaml chart version line
                                      #     (B-batch member). Its upgrade is label-only and does not roll this pod (its 1.4,
                                      #     measured render diff), but the two commits must not interleave on one file.
  - helm-drift-detection              # (a) same object: its P1 adds spec.driftDetection to helmrelease/music-assistant-server;
                                      #     its P1 must be the window's last HR change and takes its revision baseline after us
  - flux-oci-chart-sources            # (b) any Stage 6 slice rolls longhorn-manager + cilium under this plan's 3.0 snapshot/backup,
                                      #     Rung 2/3 restore and LB IP .29 (the 2026-12-20 Stage 3 slice alone does not; plan-level entry)
  - etcd-timeouts-5000-500            # (b) its re-plan restarts etcd / reboots nodes one at a time: under the 3.0 cold backup
                                      #     (Longhorn snapshot + Backup) or a Rung 1/2 restore that is a window-level conflict.
                                      #     It is blocked today; it lists this plan reciprocally (committed with this plan).
exclusive: false
security_ref: F-2342d86d             # 2026-12-20: the row the sweep opened once a newer tag existed (it replaced F-bf6dd963,
                                      # now resolved). Detail only in the DB. Whether 2.11.1 clears it is UNVERIFIED (section 1.6).
capability_change: true               # NOT a same-behaviour bump. MA side: a builtin MCP server endpoint /mcp is added; the
                                      # enabled fastmcp_server provider is downloaded at runtime from a third-party GitHub repo
                                      # (community catalog, 1.3(c)); three enabled provider configs are retired; guest role loses
                                      # player control; universal-player wrappers are converted and one is removed. HA side
                                      # (HA 2026.12.2 source, read in-pod 2026-12-17): at server schema >= 101 HA adds
                                      # queue_crossfade + queue_autoplay switch entities per MA player (switch.py
                                      # PLAYER_SETTINGS_SCHEMA_VERSION), and at >= 107 HA play_media routes to the picked
                                      # player_id instead of its active (group) queue (media_player.py
                                      # PLAY_MEDIA_ROUTING_SCHEMA_VERSION). 2.11.1 serves 133. Operator GO 2026-12-17 for an
                                      # attended weekend window, accepting this change set incl. keeping fastmcp_server.
rollback_class: backup-restore        # 2.10.16 cannot read the split settings.json and does NOT guard against a NEWER library
                                      # schema (source, section 1.3): a pin revert alone runs old code on migrated data.
backup_gate: "Step 3.0, COLD, before the tag edit is pushed. The HR is suspended and the Deployment scaled to 0 (pod count 0), because MA holds library.db/auth.db with PRAGMA locking_mode=exclusive and no second reader can open them while it runs. A one-off pod ma-backup-pre-2-11-0 (server:2.10.16, `sleep 7200`, PVC at /data) then (a) prints LIBRARY_WAL, BASE/BASE_EXTRA, ROLES, BASE_NONGUEST (sha256 prefixes of the non-guest user_ids), BASE_FAV (sum of favorite=1 over the media tables), BASE_FAV_BY_TYPE (the same per media type, with 2.11's apple_music 'ra.*' playlist->radio move folded in), BASE_PLAYLOG, BASE_PLAYLOG_USERS (sha256 prefixes of the users owning play progress), FILTERS (users with a provider filter) and BASE_PAIR (non-guest pairing records, unpaired approvals, staged PSKs; counts only) from the quiesced DBs, (b) refuses with BACKUP_UNKNOWN_ENTRY on any /data or /data/.cache entry outside the known inventory, then writes /data/pre-2.11.0.tmp under `timeout 240` with the sqlite backup API (library.db, auth.db, .cache/cache.db, WAL folded in), settings.json, sendspin/ (identity.key + pairing_store.json), .cache/collage_images and the small runtime state 2.11 may rewrite (audible_auth_*.json, .alexa/, playlists/, playlist_metadata_images/, webrtc_*.pem; about 7 MB together), then os.rename to /data/pre-2.11.0 as the last step. It prints BACKUP_WRITTEN (group names and counts, never file names) and refuses with BACKUP_DIR_EXISTS when pre-2.11.0 or pre-2.11.0.tmp already exists. (c) After `sync`, a Longhorn Snapshot music-assistant-pre-2-11-0 (readyToUse=true) plus a Backup CR of the same name (labels backup-target=default and backup-volume=music-assistant-config, as on every Completed precedent; spec.snapshotName music-assistant-pre-2-11-0, state Completed, backupCreatedAt < 6 h) are taken while the backup pod holds the attachment and nothing writes, so the snapshot is application-consistent. The gate prints BACKUP_OK. Any failure = 3.0 ABORT branch, nothing pushed."
restore_proof: "Step 3.0f, in the same cold pod before the push: compares /data/pre-2.11.0 against the quiesced source. PRAGMA integrity_check = ok on the library, auth and cache copies; library schema 58, auth schema_version 5; the SAME table set and row count(*) for EVERY table in sqlite_master of library.db (62 tables), auth.db (6) and cache.db (4); the SAME row CONTENTS (sha256 over `select * ... order by rowid`) of the 10 user-data tables (8 media tables with their favorite flags, playlog, users); tracks/albums/artists/playlists/playlog, users and cache rows non-zero; settings.json byte-identical (sha256) and not split; sendspin identity.key and pairing_store.json present, non-empty and byte-identical; every collage_images file sha256-identical; every file of the runtime-state set (audible_auth_*.json, .alexa/, playlists/, playlist_metadata_images/, webrtc_*.pem; 18 files today) sha256-identical. Mismatches print by group, never by file name (the .alexa pickle names carry an account id). Result line RESTORE_PROOF_OK (exit 0) and an IDKEY line (sha256 prefix of identity.key, used by 4.2 and 5). HONEST PROVENANCE: the cold flow could not be run live while planning (it stops MA). Every script was instead run against a copy of today's live /data streamed to the Mac (-wal before the main file), with python3 -I; round 2 re-ran the rewritten scripts on a fresh stream at 08:18Z 2026-12-17. Good copy: LIBRARY_WAL 4408432, BASE 2575 267 21 3 / BASE_EXTRA 248 3 198 / ROLES admin=1 guest=1 user=1 / two BASE_NONGUEST hashes, BACKUP_WRITTEN, RESTORE_PROOF_OK (library 62 / auth 6 / cache 4 tables, no mismatch, extras 18 files). Deliberately broken backup copies each FAILED: provider_mappings emptied (library rows provider_mappings:0!=3748), an auth table dropped (auth table set), audible file changed (extras audible_*), playlist file removed (extras playlists), .alexa removed (extras .alexa), identity.key emptied (sendspin identity.key), settings split (settings bytes; settings already split); round 1 also showed playlists emptied, library.db truncated, schema stamped 76, one cache row deleted, existing pre-2.11.0 or pre-2.11.0.tmp (BACKUP_DIR_EXISTS). A source held with an exclusive-WAL lock made the backup HANG (killed at 20 s, leaving pre-2.11.0.tmp), which is why `timeout 240` and the pod-count-0 gate exist. The Rung 1 restore script was rehearsed under /bin/dash (with /data rewritten to the fixture path) on a copy dressed with 2.11 artefacts (migrated settings/DBs from the REAL 2.11.0 player split run offline, settings.json.pre-player-split, audio_analysis.db, community_providers/, .cache/community_deps/, a new and a changed audible file, changed playlist/webrtc/.alexa files, one metadata image deleted): RESTORE_DONE, after which the proof read RESTORE_PROOF_OK with extras 18 files mismatched none. With an empty backup file it exited 1 before creating the forensic dir; with an unreadable backup file it exited 1 at the copy. The real in-pod run and the Longhorn BACKUP_OK path are NOT rehearsed. The BACKUP_MISSING and BACKUP_WRONG_SNAPSHOT fail paths were shown live. ROUND 3 (fresh stream 07:47Z 2026-12-17, the 3.0d/3.0e/3.0f blocks extracted from this file and run with only the kubectl-exec prefix swapped for a local python3 -I): 3.0d printed BASE 2575 267 21 3, BASE_FAV 1775, BASE_PLAYLOG 198, FILTERS 0, BASE_PAIR 10,1,0 and exits 1 with BASE_PAIR empty when pairing_store.json is missing; 3.0e wrote BACKUP_WRITTEN as groups/counts, then refused BACKUP_DIR_EXISTS on a re-run, BACKUP_UNKNOWN_ENTRY on an added custom_images/ and .cache/community_deps, and on a hex-named file (printed masked), leaving no pre-2.11.0.tmp; 3.0f read RESTORE_PROOF_OK (62/6/4 tables, collage 12 files content identical, extras 18) and RESTORE_PROOF_FAIL collage_images with one collage file truncated in the copy. ROUND 4 (fresh stream 08:28Z 2026-12-17, same method): 3.0d printed BASE_FAV_BY_TYPE artist:162,album:188,track:1395,playlist:1,radio:2,audiobook:27 (FAV_RA_MOVED 0) and two BASE_PLAYLOG_USERS hashes; 3.0f printed content sha 10 tables mismatched none / RESTORE_PROOF_OK, and RESTORE_PROOF_FAIL content library.tracks with every tracks.favorite cleared in the copy (counts unchanged) and content library.playlog with one timestamp changed. The Rung 1 pod script now cmp's the six restored files and diff -r's collage_images under set -eu before RESTORE_DONE (round 4 dash rehearsal: correct restore OK; a one-byte change to the restored library.db or one collage file ended it rc 1 without RESTORE_DONE)."
finding_refs: [F-c79cddb8, F-2342d86d]   # policy-cli finding list --grep music-assistant, 2026-12-20: F-c79cddb8 = the version row
                                      # for image 2.10.16 -> 2.11.1; F-2342d86d = the security row (security_ref). F-2eb36da8 is
                                      # the chart 5.4.0 row (owned by app-template-5.4.0); F-f9225a81 (lockstep monitor, Oct) is
                                      # addressed in 1.4, not owned.
status: vetted   # 2026-12-20 re-review of the 2.11.1 re-plan: ready-for-go, 0 blocking, 14/14 premises PASS. Operator 2026-12-20 in chat: "yes do music assistant now" (2.11.1, on-demand now run). HUMAN-GATED weekend_attended
review: ready-for-go@2026-12-20   # plan-reviewer, 2.11.1 re-plan: 0 blocking; close Renovate PR #754 as superseded after the bump; wait for clean flux before 3.0
window: "sat-attended:2027-01-16"   # 2026-12-17 slot: HUMAN-GATED (capability change, longhorn) -> attended, operator GO. First attended slot with room for 100 min and no exclusive/conflicting plan: 12-19 145/160, 12-20 + 12-26 + 12-27 hold plans that run alone, 01-02 142/160, 01-03 180/220, 01-09 app-template-5.4.0 (conflict), 01-10 165/220. With nextcloud-mcp-0.263.0: 155/160. Run order: this plan FIRST (household outage early in the slot).
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/music-assistant.md
  - docs/sops/longhorn.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-17"               # re-planned 2026-12-20
premises:
  - id: live-image-is-2.10.16
    why: "current: claims 2.10.16. If Step 0 or a hand merge of PR 754 already moved it, the migrations have run and the backup in 3.0 would capture MIGRATED data - STOP and re-plan."
    run: kubectl get deploy music-assistant-server -n home-automation -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}'
    expect_exact: "ghcr.io/music-assistant/server:2.10.16"
  - id: repo-pin-is-2.10.16
    why: "Step 3.1 edits exactly this line; if it already reads 2.11.x the plan is stale."
    run: "grep -c 'tag: 2.10.16$' kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml"
    expect_exact: "1"
  - id: repo-retries-are-3
    why: "Step 3.1 flips the upgrade-remediation retries line (the one after `strategy: rollback`) from 3 to 0; both remediation blocks must read 3 today."
    run: "grep -c '^      retries: 3$' kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml"
    expect_exact: "2"
  - id: hr-remediation-live
    why: "D3: the live HR rolls back a failed upgrade (strategy rollback, retries 3). 3.1 sets retries 0 so a failed first boot is never rolled back onto migrated data."
    run: kubectl get helmrelease music-assistant-server -n home-automation -o jsonpath='{.spec.upgrade.remediation.strategy} {.spec.upgrade.remediation.retries}'
    expect_exact: "rollback 3"
  - id: helm-controller-no-default-retry
    why: "retries 0 means no remediation only while the DefaultToRetryOnFailure feature gate is off (helm-controller v1.6.5 Upgrade.GetRetry); with it on, a failure would loop upgrades instead. Positive anchor: the args must be READ (--events-addr= present) AND lack the gate, so a failed read cannot pass."
    run: kubectl get deploy helm-controller -n flux-system -o jsonpath='{.spec.template.spec.containers[0].args}'
    expect_matches: '^(?!.*DefaultToRetryOnFailure).*--events-addr='
  - id: helmrelease-ready
    why: "Never stack a bump on a failing release."
    run: kubectl get helmrelease music-assistant-server -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: helmrelease-not-suspended
    why: "3.0 suspends it; a release already suspended means an earlier attempt is mid-flight - find out first."
    run: kubectl get helmrelease music-assistant-server -n home-automation -o jsonpath='suspend={.spec.suspend}'
    expect_exact: "suspend="
  - id: kustomization-in-home-automation
    why: "3.3 and 5 fall back to `flux reconcile kustomization music-assistant-server -n home-automation --with-source`; the object lives there, not in flux-system."
    run: kubectl get kustomizations.kustomize.toolkit.fluxcd.io music-assistant-server -n home-automation -o jsonpath='{.spec.path}'
    expect_exact: "./kubernetes/apps/home-automation/music-assistant-server/app"
  - id: strategy-recreate
    why: "RWO Longhorn PVC on a single replica: RollingUpdate would Multi-Attach-block the new pod (docs/sops/longhorn-rwo-multi-attach.md)."
    run: kubectl get deploy music-assistant-server -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: container-set-baseline
    why: "Section 4 asserts the pod keeps exactly these three containers; po-token must keep its loopback-only args."
    run: kubectl get pod -n home-automation -l app.kubernetes.io/name=music-assistant-server -o jsonpath='{.items[*].spec.containers[*].name}'
    expect_exact: "alexa-skill app po-token"
  - id: volume-healthy
    why: "The snapshot/backup gate and the section 5 restore rungs assume the volume is attached and healthy."
    run: kubectl get volume music-assistant-config -n storage -o jsonpath='{.status.state} {.status.robustness}'
    expect_exact: "attached healthy"
  - id: snapshot-name-free
    why: "3.0g1 creates this snapshot; an existing one means an earlier attempt ran and its state must be understood first. Positive anchor: the list must contain other snapshots (83 on 2026-12-17), so a wrong CRD/namespace or a failed read cannot pass."
    run: kubectl get snapshots.longhorn.io -n storage -o name
    expect_matches: '^(?![\s\S]*music-assistant-pre-2-11-0)[\s\S]*snapshot\.longhorn\.io/'
  - id: backup-name-free
    why: "3.0g2 creates this Backup CR; same reasoning and the same positive anchor (948 backups listed on 2026-12-17)."
    run: kubectl get backups.longhorn.io -n storage -o name
    expect_matches: '^(?![\s\S]*music-assistant-pre-2-11-0)[\s\S]*backup\.longhorn\.io/'
  - id: backup-pod-name-free
    why: "3.0c creates pod ma-backup-pre-2-11-0 and Rung 1 ma-restore-pre-2-11-0; a leftover one may still hold the RWO attachment. Positive anchor: the running MA pod must be in the list."
    run: kubectl get pod -n home-automation -o name
    expect_matches: '^(?![\s\S]*ma-backup-pre-2-11-0)(?![\s\S]*ma-restore-pre-2-11-0)[\s\S]*pod/music-assistant-server-'
---

# music-assistant-server: 2.10.16 -> 2.11.1 (forward-only config/library migration, cold backup first)

## 1) Summary & why held

**Held** because the release notes carry a `### ⚠ Breaking Changes` section. The dispatch named two items; the release lists
**four**, and the source diff shows the larger impact is in items the notes do not mark as breaking (1.3). **Operator GO
2026-12-17** for an attended weekend window, accepting the capability change as described in the frontmatter, including keeping
`fastmcp_server` (community-catalog auto-install, 1.3(c)).

### 1.0 Re-plan 2026-12-20: target 2.11.0 -> 2.11.1

**Why 2.11.1.** It is the stable head by upstream's own records: the GitHub release is not a prerelease, `releases/latest`
returns 2.11.1, its notes are headed "Stable Release", and the ghcr.io tags `stable`, `latest`, `2` and `2.11` all carry the
2.11.1 index digest. The next line (2.12.0b1, 2.12.0.dev*) is prerelease. Renovate PR #754 already carries 2.11.1. Staying on
2.11.0 would skip 36 listed bugfixes and buy nothing: the migrations are the same.

**What changes against 2.11.0** (git diff of the two tags; 2.11.0 is an ancestor of 2.11.1):
- **No further migration.** Blob-identical in both tags: `controllers/config/` (incl. `player_split.py`,
  `provider_access_migration.py`), `controllers/music/migrations.py`, `database.py` and `constants.py` (library schema 76),
  `controllers/webserver/` (auth schema 6), `controllers/cache/`, `helpers/database.py`, `constants.py` (API schema 133,
  minimum 28) and `mass.py`.
- **No further capability found.** Also identical: the `alexa`, `mcp_server`, `hass`, `hass_players`, `chromecast`,
  `ytmusic`, `jellyfin`, `audible` and `party` providers, sendspin `security.py` and `manifest.json` (aiosendspin 14.0.0), and
  the community catalog's `constants.py`, `index.py`, `installer.py`, `dependencies.py`. The one server requirement that moves
  is the bundled frontend (2.17.405 -> 2.17.405.post1). Image entrypoint, user, volume and Python (3.14.10) are the same.
- **So every source reading below that names 2.11.0 also holds for 2.11.1.** Two cited places did change, neither in the part
  this plan relies on: `controllers/music/favorites.py` (only the read query `with_user_favorites`; `settle_pending` and
  `release_user` are untouched) and the community catalog `controller.py` (at start it now removes an installed community
  provider whose domain the server ships itself; `fastmcp_server` is not shipped, and the moved-provider install is as before).
- **Changes in providers enabled here**, all listed as bugfixes: sendspin (undecodable artwork; screen-only devices
  no longer listed as audio outputs), sync_group (a member that reconnects quickly rejoins), dlna, plex login, apple_music
  live radio pacing, ambient_sounds (a sound now plays until stopped instead of ending after one 30 s pass; nothing in
  HA's automations, scripts or packages uses them). airplay_receiver only gains a setup form for adding it.
- **Shared playback code also changed** (`controllers/players/grouping_plan.py`: which members move when a group switches
  protocol; `controllers/streams/`: radio reconnect, PCM pass-through; `controllers/music/media/tracks.py`: live and other
  versions are kept apart when duplicates merge). This was read, not run. The section 4.8 listening and group checks cover it;
  the 5% merge tolerance of 4.2 stands, because this change merges less, not more.
- The release's one data step, SiriusXM favourites, runs only in that provider, which is not configured here.

**Operator GO (2026-12-17).** Planner's reading: what it accepted is unchanged (the one-way migration, keeping
`fastmcp_server`, removing `upe5ce1aa6`, the 1.4 behaviour changes), and 2.11.1 adds no migration, capability or higher risk
class. The GO named 2.11.0, so the window agent states the new target in its go/no-go line.

**Re-measured 2026-12-20:** premises 14/14 PASS; 2-A values as recorded (2.10.16, schema 65, 3/3, 0 restarts, k8s-nuc14-01;
same WRAPPERS / EXPECT_REMOVED, CUSTOMISED_NOCHILD empty; no leftovers; BASE_INTENTS 27; /mcp 404/404; po-token not exposed),
except **53 player configs instead of 52**. No gate uses that count. The offline split of 1.3(a) was NOT re-run on the
53-player file. The catalog still lists `fastmcp_server` 2.4.0.

**Edits to the steps:** the target strings (tag, image, commit subjects, gates, verdict tokens) now read 2.11.1. The NR gate now
matches any `:2.11.<n>` image, since any 2.11 server migrates the data, and its token is `STOP_2_11_RAN`. Re-run 2026-12-20
with the exact blocks of this file: 3.1-3.2, ABORT-push-a, 3.4b and R1-c against a scratch origin (no hooks, stub `flux`), and
NR, 3.3b and 3.3s with stub `kubectl`/`flux` under zsh and bash; all gave the verdicts written beside them. ABORT-a was not
re-run (its inline NR gate is the same code). The concurrent-push and hook-refusal cases and the 4.2 fixtures were not
repeated: that code is unchanged, and the fixtures were built with the real 2.11.0 migration code, identical in 2.11.1.

### 1.1 Live state (measured 2026-12-17, read-only)

- HR `home-automation/music-assistant-server` (app-template 5.3.0) Ready=True|UpgradeSucceeded, `upgrade.remediation:
  {strategy: rollback, retries: 3}`, `driftDetection` unset, helm-controller v1.6.5 (no feature-gate args beyond
  `ObjectLevelWorkloadIdentity=false`). The Flux Kustomization `music-assistant-server` lives in **home-automation**. ks.yaml
  says `flux-system`, but the live object is in home-automation. GitRepository interval 1m.
- Pod `music-assistant-server-654c654ff7-vt7r7` 3/3 (`alexa-skill app po-token`), 0 restarts, `hostNetwork: true`, strategy
  `Recreate`, node k8s-nuc14-01 (host IP 192.168.55.11). The process is `mass --data-dir /data --cache-dir /data/.cache` (image
  ENTRYPOINT). **MA's cache is on the PVC** at `/data/.cache`: cache.db 40 MB + WAL, thumbnails 504 MB, collage_images 8.5 MB.
  The `/cache` emptyDir is mounted but empty; MA ignores the `MUSIC_ASSISTANT_CACHE_PATH` env. `GET :8095/info` returns
  `2.10.16, schema 65, min 28, status running`.
- **MA holds library.db and auth.db with `PRAGMA locking_mode=exclusive` + WAL** (`helpers/database.py` lines 246-247, the same
  in 2.10.16 and 2.11.0). No `-shm` file exists, and `/proc/locks` shows the mass PID holding write locks. **No second
  connection can open either DB while MA runs** (a `mode=ro` probe gets `database is locked`). This is why every DB read in
  this plan is either cold (3.0, MA scaled to 0) or on a copy streamed to the Mac (2.4, 4, 5).
- PVC `music-assistant-config` -> Longhorn volume of the same name (5Gi, 2 replicas, attached/healthy, 593M used). The newest
  daily Backup is `backup-f2bd842707124e49` (2026-12-16T23:04Z). The incremental dailies of this volume complete in 4-10 s.
  The 2.10.16 image is cached ONLY on k8s-nuc14-01; 2.11.1 is cached nowhere (~760 MB pull).
- `/data` (from a streamed copy) holds:
  - `settings.json`: 38 provider configs, 52 player configs. It carries a top-level `encryption_key` and encrypted
    provider secrets, so copies are kept chmod 700 and deleted after use.
  - `library.db`: schema 58; 2575 tracks, 267 albums, 248 artists, 21 playlists, 3 radios, 198 playlog rows.
  - `auth.db`: schema_version 5, 3 users (1 admin, 1 user, the built-in guest `party_guest`).
  - `sendspin/`: `identity.key` + `pairing_store.json`.
  - also `.alexa/`, the Audible auth file, `playlists/`, `playlist_metadata_images/`, and a stale `library.db.backup`
    from Aug 29.
- Enabled provider configs that the release touches: `fastmcp_server` (mounted at `/mcp/v1`; GET there returns 401), `sendspin`,
  `sendspin_source`, `universal_player`, `builtin_player`, `alexa`, `hass`, `hass_players`, `chromecast`, `dlna`, `ytmusic`,
  `jellyfin`, `plex`, `apple_music`. `last_error` is persisted per provider in settings.json; today only `airplay` and
  `smart_fades` carry one. `msx_bridge` is NOT configured. `POST /mcp` and `GET /mcp` both return 404 today.
- 9 `universal_player` wrapper configs, 7 enabled. **Six** have exactly one enabled Sendspin protocol child whose
  `protocol_parent_id` points back:
  - `up1882a21f` Dining Room Show
  - `up2075a2c1` Living Room Show
  - `up7af9f333` Kitchen Show
  - `up764fc4f3` Master Bedroom TechoDot
  - `up33533710` Living Room aux2
  - `up7dd301e8` Guest Room aux2

  The seventh, **`upe5ce1aa6`**, has no child, `linked_protocol_ids: []`, no name, and only automatic value keys. In HA's
  registry the six map to `media_player.show_dining_room`, `show_living_room`, `show_kitchen`, `master_bedroom_techodot`,
  `home_assistant_connect_aux_2_1755c0` and `..._171d70`. `upe5ce1aa6` maps to `media_player.master_bedroom_techodot_2` and
  its favourite button. HA has 27 live `music_assistant` entities, and the two `_2` entities are NOT among them: both read
  `unavailable` today and are stale registry rows.

### 1.2 The four listed breaking changes, against our config

| Upstream item | Touches us? | Evidence |
|---|---|---|
| "Update FastMCP Server provider to v2.1.22" (#5175): twelve curated MCP tools replaced by three dynamic tools; "a **breaking change** for clients that call the old tool names directly" | **Provider: yes (enabled). Clients: none found.** | `grep -rn fastmcp\|/mcp` over the repo finds no MA MCP consumer (mcpo's `fastmcp` is an unrelated package); the MA log shows only the mount line. In 2.11.0 this provider is no longer in the server at all (1.3(c)). |
| "Update MSX Bridge provider from v1.4.9 to v1.6.2" (#5868) | **No.** | No `msx_bridge` provider config in `settings.json`. |
| "Bump aiosendspin to 12.0.0 and remove legacy device management" (#8397): "Paired devices that still use the Sendspin protocol from before 1.0 lose 'Manage device settings' ... Pairing, playback and grouping work as before for every device." | **Yes, cosmetic.** | Sendspin is our main path to the Echo Shows / TECHO dots. The release actually pins `aiosendspin[server]==14.0.0` (2.10.16 pinned 11.0.0; `requirements_all.txt` and the sendspin `manifest.json` of both tags). MA's sendspin `security.py` is byte-identical in both tags (same sha256), so `identity.key` is not rewritten. The live `pairing_store.json` sections are `records` (10), `staged_pairing_psks` (0), `trusted_unpaired_clients` (1). VERIFIED 2026-12-17 from the aiosendspin 11.0.0 and 14.0.0 sdists (PyPI, sha256-checked): `noise/trust_store.py` `_load`/`_save` read and write the same three sections with the same record fields; the 86-line diff between the two files is class/method renames only (`TrustedUnpairedClient` -> `UnpairedApproval`). Both MA tags evict `guest-`-owned pairing records at every provider start (`_evict_stale_pairings`); an unpaired approval is dropped when that client pairs (it becomes a record); expired staged PSKs are not re-saved. 3.0d/4.2 count pairings with exactly those rules. Playback is asserted in section 4; the identity key is asserted unchanged. |
| "Guest accounts can no longer control players and queues" (#8437) | **No.** | The only guest user is the built-in `party_guest` (join codes). |

### 1.3 What the release notes do not mark as breaking (from the 2.11.0 source)

(a) **Settings migration, one-way.** `controllers/config/player_split.py`: "An older version that runs on a split config stores
the players it finds in the shape from before the split ... **The copy of the settings from before the split is the way back to
an older version.**" MA writes that copy itself as `settings.json.pre-player-split` (only if none exists). Wrappers are
converted in place by `_convert_wrapper`. The record keeps its player_id and takes the provider of its best protocol child. A
wrapper with no child that is not customised (`_is_customised`: no name, enabled, only `AUTOMATIC_KEYS` values, no dsp/queue
entry) is dropped with the INFO log line "Removing the stored player %s, which has no protocol left".

- **Six of the seven enabled wrappers survive with their ids, so their HA unique_ids survive.**
- **`upe5ce1aa6` is removed by design.** When the HA integration reconnects it removes that device, which takes
  `media_player.master_bedroom_techodot_2` and `button.master_bedroom_techodot_favorite_current_song_2` with it (HA
  `music_assistant/__init__.py` stale-device cleanup).
- **This is an accepted change, and not a user-visible loss:** both entities are already `unavailable` and not live today
  (1.1).
- **Nothing in HA YAML refers to them**, VERIFIED 2026-12-17. A grep of the 79 `*.yaml` under `/config` (depth 3, excluding
  `.storage`, deps, custom_components) found nothing. The lovelace, automation and script storage files have no match.
  `homeassistant.exposed_entities` has no entry for them.
- The three Echo Show (TECHO5) ESPHome device records list `media_player.master_bedroom_techodot_2` as one of 38 options of
  their `Now Playing follows` select. None selects it (all three read `None`). Whether the Show firmware refreshes that option
  list is UNVERIFIED, and Echo Shows are observe-only here.
- **The split also deletes the records of 11 session-only Sendspin players** (`migrate_player_split` ->
  `_migrate_session_only_players`): 5 `ma_*` browser players and 6 app/display clients, all non-customised. The source says
  they "come back by themselves, with the same id, when they connect". Together with 11 protocol records moved out
  (9 Sendspin, 2 Chromecast) and `upe5ce1aa6`, `players` goes **52 -> 30**, and `player_protocols` gets **32** records.
  MEASURED: the real 2.11.0 `migrate_player_split` run offline (python3 -I, tag source) on a copy of today's settings.json,
  2026-12-17. None of the 11 deleted session-only ids is a unique_id of any of the 27 live HA `music_assistant` entities.

**Disposition of all 27 live HA `music_assistant` entities** (registry read 2026-12-17; "after split" = the same offline run):

| Entities | MA player id (unique_id base) | Count | After the split |
|---|---|---|---|
| 6 wrapper media_players + their 6 favourite buttons (`show_dining_room`, `show_living_room`, `show_kitchen`, `master_bedroom_techodot`, the two `home_assistant_connect_aux_2_*`) | `up1882a21f`, `up2075a2c1`, `up7af9f333`, `up764fc4f3`, `up33533710`, `up7dd301e8` | 12 | kept under `players`, provider `sendspin` |
| 3 sync-group media_players + 3 buttons (`downstairs`, `upstairs`, `uberall`) | `syncgroup_9igteemg`, `syncgroup_rtu6xvsz`, `syncgroup_id2gop4v` | 6 | kept, provider `sync_group` |
| 3 Alexa media_players + 3 buttons (`kids_echo_dot`, `rest_room_echo_dot`, `guest_room_echo`) | Alexa player ids (device names) | 6 | all 11 Alexa player records kept |
| HA Voice media_player + its button (`home_assistant_voice_09c778_media_player_2`) | the `hass_players` id of that device | 2 | kept, provider `hass_players` |
| Chromecast dashboard media_player (`70pus8556_12_4`) | `dashboard:chromecast_<uuid>` | 1 | not a settings.json record before or after (created at runtime). The reviewer read the same id format in `providers/chromecast/dashboard.py` of both tags; I could not locate the format string myself: UNVERIFIED |

Live survival of every row is UNVERIFIED until 4.5 (HA compare) and 4.6 (wrapper ids) run.

(b) **Retired providers.** `migrations.py`: `RETIRED_BUILTIN_PROVIDER_DOMAINS = ("builtin_player", "universal_player",
"sendspin_source")`. Their configs are deleted at startup. All three are enabled here.
- Universal players are replaced by the split above.
- `sendspin_source` is replaced by "Play a Sendspin device's line-in without a separate plugin (#7909)".
- **`builtin_player` had no code already in 2.10.16** (no `providers/builtin_player` in the 2.10.16 tree). Only its stale
  config entry is deleted, so nothing a user can see changes. Browser playback already runs as Sendspin web players.

(c) **fastmcp_server moved to the community catalog, which installs it by itself.** `community_catalog/constants.py`:
`MOVED_PROVIDER_DOMAINS = {"fastmcp_server", "kion_music", "msx_bridge", "yandex_smarthome"}`; "a server installs one from the
catalog by itself, once, where it has a settings entry of it".
- **Index.** `https://catalog.music-assistant.io/v1/<channel>.json`, where the channel is `2.11` for a stable 2.11.x.
  Every hop must be https (`index.py`). Read from the Mac 2026-12-17: HTTP 200. The `fastmcp_server` entry has repository
  `trudenboy/ma-provider-mcp` (single maintainer), latest `2.4.0`, stage `experimental`, requirements `fastmcp==4.2.9`.
- **Archive.** `https://codeload.github.com/<repo>/tar.gz/<commit>` at the commit the index lists. It is verified against the
  index `content_hash` (sha256 over the folder, `installer.py`) and installed into `/data/community_providers/` (PVC).
- **Dependencies.** Resolved and installed with `uv pip` from the package index into `<cache>/community_deps` =
  `/data/.cache/community_deps` (PVC, `dependencies.py`). They persist across pod starts. They are re-resolved only when the
  server packages, Python or requirements change (inputs hash).
- **Every start.** Each installed provider folder is re-hashed. A mismatch reinstalls it from the catalog, which needs
  egress. While anything is installed, the index is checked daily. Auto-update is off by default (hidden setting, needs the
  catalog switch).
- **Background task.** `community_catalog.start()` runs after the server's own providers load (`mass.py` line 481). A failed
  install logs "Could not install %s from the community catalog, where it moved" and keeps waiting. MA runs on, with
  fastmcp_server down.
- **Disabling does not stop the install.** `_waiting_moves()` keys on configured domains regardless of `enabled`. Only
  deleting the settings entry before the bump would.
- **Operator GO 2026-12-17 accepted keeping fastmcp_server.** This is runtime third-party code on our PVC.
- **Egress.** In-pod egress to the catalog, codeload and PyPI was reported reachable by the review; I did not re-measure it
  (UNVERIFIED).

Separately, a **new builtin `mcp_server`** (`builtin: true`, `allow_disable: true`) mounts `/mcp` on the webserver and announces
itself via discovery. It answers non-POST with 405 before any auth. A POST is checked against the Origin header (absent = allowed),
then refused 401 "Authentication required" without a valid bearer token (`providers/mcp_server/transport.py`). It is a new
endpoint on the LAN (`192.168.55.29:8095`, node IP) and on the internal route. Gate 4.3 asserts the 401.

(d) **Library DB schema 58 -> 76**, and audio analysis moves out to `audio_analysis.db`.
- On a version mismatch, 2.11.0 `controllers/music/database.py` copies `library.db` (main file only) to `library.db.backup`.
- If the migration then fails, **MA deletes library.db, clears the cache DB and starts empty** ("Database migration failed -
  starting with a fresh library database"). The step `prev_version <= 61` also deletes `<cache>/collage_images`.
- **2.10.16 has no newer-schema guard.** `migrate_database()` runs only `if prev_version <= N` steps, so with prev 76 it runs
  none and then **stamps 58** over a 76-shaped DB. A plain pin revert therefore silently runs old code on a new schema,
  which is why `rollback_class: backup-restore`.

(e) **Auth DB schema 5 -> 6** (`webserver/auth.py` `DB_SCHEMA_VERSION`).
- API schema 65 -> 133, but `MIN_SCHEMA_VERSION` stays 28, so HA 2026.12.2's integration and the iPhone app still pass the
  version handshake.
- That covers the handshake only. HA deserialises with `music_assistant_models 1.1.242`, while 2.11.0 pins 1.1.264 (2.10.16
  pinned 1.1.205). Payload compatibility is UNVERIFIED and is gated by the ha-integration-gate compare in 4.5.

### 1.4 Alexa / HA path (memory: alexa ma skill architecture)

The Alexa provider in 2.11.0 calls two new skill endpoints, `/alexa/playback-state` and `/ma/control`. Both are written to
fail soft against older skills. Source comments: "lacks the endpoint (older skill versions) ... this is quiet", and "An older
skill has no /ma/control: only try once it has shown it keeps its screen open". #8252 adds only optional `/ma/push-url` fields.
`/alexa/intents` and `/ma/push-url` are unchanged. Our `alexa-skill` sidecar stays on its pinned digest. **No lockstep skill
bump is required.** Section 4 checks that `/alexa/intents` still serves the de-DE intent set (27 today) and runs one Alexa
listening test.

**HA-side behaviour changes at the new server schema** (HA 2026.12.2 source, read in the HA pod 2026-12-17):
- `switch.py`, `PLAYER_SETTINGS_SCHEMA_VERSION = 101`: at schema >= 101 HA adds `queue_crossfade` and `queue_autoplay` switch
  entities for every MA player (new entities; ha-integration-gate tolerates new entities).
- `media_player.py`, `PLAY_MEDIA_ROUTING_SCHEMA_VERSION = 107`: at schema >= 107 `play_media` sends to the picked `player_id`
  instead of the player's active (group) queue. An HA automation that plays on a syncgroup member now targets that member.
  Which automations do that was NOT audited (UNVERIFIED). Functional check (4) exercises the HA -> MA play_media path once.

HA is not restarted (its integration reloads its own config entry on the disconnect), so the ha-voice-link gate does not apply.

### 1.5 Data at risk and the honest cost of total loss

Most of the library is rebuilt from providers on resync. What would be lost without the backup: the 21 MA playlists, play
history, favourites, the player/group/DSP settings for 52 players, Sendspin pairings (the Shows would need re-pairing), and
provider logins (Audible, Apple Music, YouTube Music cookie, Jellyfin/Plex tokens; re-entering them is owner-only). Hence two
backup layers, both taken cold in 3.0 (file copy + Longhorn snapshot/Backup), and the restore proof.

**What the file layer (`/data/pre-2.11.0`, Rung 1) covers, exactly:** `settings.json` (provider configs and their encrypted
secrets, including the Apple Music / YouTube Music / Jellyfin / Plex credentials), `library.db`, `auth.db`, `.cache/cache.db`,
`.cache/collage_images/`, `sendspin/` (identity.key + pairing_store.json), and the runtime state 2.11 may rewrite:
`audible_auth_*.json` (2.11's audible library 0.13.1 calls `auth.to_file` when the token is expired; the live file is from
Dec 11), `.alexa/*.pickle` (alexapy 1.30 -> 1.40.1), `playlists/*.m3u`, `playlist_metadata_images/` and `webrtc_*.pem`.
NOT covered (Rung 2/3 snapshot only): `.cache/thumbnails` (504 MB, regenerable), `musicassistant.log*`, `settings.json.backup`
(MA rewrites it on every save) and `lost+found`. Whether 2.10.16 can read an Audible auth file written by the newer library
is UNVERIFIED, which is why Rung 1 puts the pre-2.11.0 copy back rather than relying on compatibility.

### 1.6 Related findings (citation only)

`F-2342d86d` (security, see `security_ref`) and `F-790246f7` (AR-029 accepted) are about the 2.10.16 image. `F-bf6dd963`, cited
here before, is resolved and replaced by `F-2342d86d`. Once 2.11.1 runs, the next sweep re-rates them; check there that
`F-2342d86d` closes. Detail stays in the DB.

### 1.7 Longhorn attachment quirk (read from Longhorn v1.12.2 source, not exercised)

The VolumeAttachment `music-assistant-config` carries an unsatisfied `snapshot-controller` ticket for k8s-nuc14-02
(`disableFrontend: any`, "attached to different node k8s-nuc14-01"). No VolumeSnapshot references the volume.
- In `controller/volume_attachment_controller.go`, once MA's CSI ticket goes away, Longhorn attaches to the highest-priority
  remaining ticket. That is the snapshot-controller ticket (priority 800), so the volume may attach to nuc14-02.
- A CSI ticket (900) from another node then interrupts it (`hasUninterruptibleTicket` treats snapshot/backup tickets as
  interruptible), giving one extra detach/attach cycle.
- This costs time, not correctness. It applies equally to the backup pod (3.0), MA's return (3.3) and the Rung 1 restore pod.
  The 180 s Pending budget in 3.0c covers it.
- **PRE-WINDOW OPERATOR DECISION (not part of this plan):** whether to clear that stale ticket. It may compete with the
  Longhorn UI's maintenance-mode attach in the unrehearsed Rung 2. Clearing it is a separate change the operator decides
  and schedules; this plan never edits the VolumeAttachment. Rung 2 reads the tickets first (section 5). Live 2026-12-17:
  `csi-attacher` on k8s-nuc14-01 + `snapshot-controller` on k8s-nuc14-02 (`disableFrontend: any`).

## 2) Pre-checks

All of section 2 runs WARM (MA still serving). Record every value in the window log; a new shell can recover from there.
Section 2 is THREE invocations, in order, each self-contained: **2-A** (2.1-2.4), **2-B** (2.5) and **2-C** (2.6). Run
2-B only when every 2-A check passed. 2-C re-runs the premises itself and refuses on a failure, and it reuses the
worktree of an earlier run instead of adding a second one.

**2-A** (2.1-2.4)
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
NS=home-automation
F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
P=$(kubectl get pod -n $NS -l app.kubernetes.io/name=music-assistant-server --field-selector=status.phase=Running -o name | head -1); echo $P

# 2.1 Premises (all must PASS)
.venv/bin/python3 runbooks/plan-premises.py music-assistant-server-2.11.0 --require-premises

# 2.2 Target still the stable 2.11.1 and the PR unchanged.
gh release view 2.11.1 -R music-assistant/server --json isPrerelease,publishedAt -q '"\(.isPrerelease) \(.publishedAt)"'
#   expect: false 2026-12-18T23:35:42Z
gh pr diff 754 | grep -E '^[-+] +tag:'
#   expect exactly: "-              tag: 2.10.16" / "+              tag: 2.11.1". A retargeted PR (2.11.2 ...) = refresh the plan first.

# 2.3 Release Ready, pod 3/3, 0 restarts, server answers 2.10.16; record the node (its image cache holds server:2.10.16).
kubectl get pod -n $NS -l app.kubernetes.io/name=music-assistant-server \
  -o 'custom-columns=NAME:.metadata.name,READY:.status.containerStatuses[*].ready,RESTARTS:.status.containerStatuses[*].restartCount'
curl -s -m 5 http://192.168.55.29:8095/info | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['server_version'],d['schema_version'],d['status'])"
#   expect: 2.10.16 65 running
MA_NODE=$(kubectl get pod -n $NS -l app.kubernetes.io/name=music-assistant-server --field-selector=status.phase=Running -o jsonpath='{.items[0].spec.nodeName}'); echo "MA_NODE=$MA_NODE"
#   2026-12-17: k8s-nuc14-01. Empty = STOP.

# 2.4 BASELINES (warm). settings.json is a plain file and readable in-pod; the DBs are NOT (exclusive lock): their
#     BASE line is taken COLD in 3.0d. Run with `kubectl exec -i` and a heredoc, never piped through head/tail.
kubectl exec -i -n $NS $P -c app -- timeout 60 python3 - /data/settings.json <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
pl, pv = s["players"], s["providers"]
print("split", "player_split_tree" in s, "providers", len(pv), "players", len(pl))
print("fastmcp", pv.get("fastmcp_server", {}).get("enabled"))
AUTO = {"created_at", "device_identifiers", "device_info", "linked_protocol_ids", "protocol_parent_id",
        "cached_arp_mac", "reported_mac", "identifiers", "last_seen"}
up = sorted(k for k, v in pl.items() if v.get("provider") == "universal_player" and v.get("enabled"))
def vals(r): return r.get("values") or {}
def kids(k):
    return sorted({c for c, r in pl.items() if vals(r).get("protocol_parent_id") == k}
                  | {c for c in vals(pl[k]).get("linked_protocol_ids") or [] if c in pl})
plain = lambda k: pl[k].get("name") is None and set(vals(pl[k])) <= AUTO
print("WRAPPERS", *[k for k in up if kids(k)])
print("EXPECT_REMOVED", *[k for k in up if not kids(k) and plain(k)])
print("CUSTOMISED_NOCHILD", *[k for k in up if not kids(k) and not plain(k)])
PY
#   2026-12-17 (run in-pod exactly like this, rc 0):
#     split False providers 38 players 52 / fastmcp True   (2026-12-20: players 53, all else the same; not a STOP)
#     WRAPPERS up1882a21f up2075a2c1 up33533710 up764fc4f3 up7af9f333 up7dd301e8
#     EXPECT_REMOVED upe5ce1aa6 / CUSTOMISED_NOCHILD (empty)
#   STOP if split is True (a 2.11 already ran on this volume - re-plan).
#   STOP if WRAPPERS / EXPECT_REMOVED differ from those lists or CUSTOMISED_NOCHILD is non-empty: the 4.2 gate hard-codes
#   them (re-plan; do not hand-edit the gate in the window).
kubectl exec -n $NS $P -c app -- sh -c 'ls -d /data/pre-2.11.0 /data/pre-2.11.0.tmp /data/post-2.11.0-rollback-* 2>/dev/null; echo END'
#   PASS = the single line END (live 2026-12-17: END). Any path printed = a leftover of an earlier attempt: 3.0e would
#   refuse with BACKUP_DIR_EXISTS only after MA is already down, so STOP here while MA still serves; the operator decides
#   (never rm it). Shown able to FAIL: the same `sh -c` line with /data pointed at a scratch dir holding pre-2.11.0.tmp and
#   post-2.11.0-rollback-1 printed both paths and END.
curl -s -m 5 http://192.168.55.29:5000/alexa/intents | python3 -c "import sys,json;print('BASE_INTENTS',len(json.load(sys.stdin)['intents']))"
#   record BASE_INTENTS (2026-12-17: 27; non-zero, de-DE set)
for m in GET POST; do printf "$m /mcp: "; curl -s -m 5 -o /dev/null -w '%{http_code}\n' -X $m -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' --data '{}' http://192.168.55.29:8095/mcp; done
#   2026-12-17: GET 404, POST 404 (endpoint absent). Record.
HIP=$(kubectl get $P -n $NS -o jsonpath='{.status.hostIP}'); echo "HIP=$HIP"
printf 'po-token control (8095/info on host IP): '; curl -s -m 3 -o /dev/null -w '%{http_code}\n' http://$HIP:8095/info
curl -s -m 3 http://$HIP:4416/ping >/dev/null && echo EXPOSED || echo not-exposed
#   2026-12-17: 192.168.55.11 / 200 / not-exposed. (po-token answers 200 on 127.0.0.1:4416 in-pod, so a wider bind
#   WOULD print EXPOSED.) Control not 200 = the probe proves nothing: fix before going on.
# 2.4b Music follow-me state (read-only HA GET). The `music_follow_mover` automation (HA automations.yaml, read
#      2026-12-17) runs every 15 s while a person's input_boolean.music_follow_<p> is on, and turns that boolean OFF when
#      the followed MA player is no longer playing/buffering for > 60 s. MA's outage does exactly that (the players go
#      unavailable), so follow-me is switched off ~1 min after 3.0a and does NOT come back by itself. It is not an MA error
#      path: the transfer_queue branch only runs while the followed player plays, which it cannot during the outage.
.venv/bin/python3 - <<'PY'
import importlib.util
spec = importlib.util.spec_from_file_location("hagate", "runbooks/lib/ha-integration-gate.py")
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
st = [s for s in g.HA(*g.load_credentials()).get("/api/states") if s["entity_id"].startswith("input_boolean.music_follow_")]
print("FOLLOW_ME booleans", len(st), "on", sum(1 for s in st if s["state"] == "on"))
PY
#   2026-12-17: "FOLLOW_ME booleans 2 on 0". Record it. on > 0 = the household notice adds "music follow-me is switched
#   off by the outage; say 'music follow me' again afterwards". booleans 0 = the automation changed: record, not a STOP.
```

**2-B** (2.5) HA integration snapshot: the last warm reading of HA before 3.0 (2-C only adds a git worktree). Run only
when every 2-A check passed.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/lib/ha-integration-gate.py snapshot --out /private/tmp/ma211-ha-snap.json; echo "ha snap rc=$?"
```
- Must be rc 0 (2026-12-17 test: 273 entries, 4255 entities, 337 already unavailable). rc 2 = credentials/API: fix first.
- Re-running it is harmless: it overwrites the snapshot with a newer pre-stop state.

**2-C** (2.6) Private git worktree (WARM, before MA goes down). Every git step of this plan runs in it, never in the shared
checkout, so other sessions' dirty files and staged hunks in the shared index can neither block a pull/revert nor ride into
our commit.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
.venv/bin/python3 runbooks/plan-premises.py music-assistant-server-2.11.0 --require-premises >/dev/null 2>&1; PRC=$?
OLD=$(git worktree list --porcelain | awk '$1 == "worktree" && $2 ~ /^\/private\/tmp\/ma211-wt\./ {print $2}')
echo "premises rc=$PRC existing ma211 worktrees: ${OLD:-none}"
if [ "$PRC" != 0 ]; then
  echo "STOP_PREMISES rc=$PRC"   # back to 2-A; nothing created
elif [ "$(printf '%s' "$OLD" | grep -c .)" -gt 1 ]; then
  echo STOP_W_MULTIPLE           # more than one earlier worktree: the operator picks one; none is created or removed here
else
  if [ -n "$OLD" ]; then W=$OLD; echo "W_REUSED=$W"
  else git fetch -q origin && W=$(mktemp -d /private/tmp/ma211-wt.XXXXXX) && git worktree add -q --detach "$W" origin/main && echo "W=$W"
  fi
  ( : "${W:?STOP_NO_W}"; [ -e "$W/.git" ] || { echo STOP_NO_W; exit 1; }
    git -C "$W" checkout -q --detach origin/main || { echo STOP_W_NOT_CLEAN; exit 1; }
    [ -z "$(git -C "$W" status --porcelain)" ] && [ "$(grep -c 'tag: 2.10.16$' "$W/$F")" = 1 ] || { echo STOP_W_NOT_CLEAN; exit 1; }
    # hook smoke: the repo's pre-commit (secret scan against cluster literals) + commit-msg hooks resolve to $W/.githooks
    git -C "$W" commit -q --allow-empty -m 'chore: hook smoke (never pushed)' || { echo HOOK_SMOKE_FAIL; exit 2; }
    git -C "$W" reset -q --hard origin/main && echo "W_READY hook smoke ok" )
fi
git status --porcelain -- "$F"    # informational: a dirty $F in the SHARED checkout means another session is editing the
                                  # same file - tell it, because our push will land under its edit (not a blocker for us)
```
- PASS = "W_READY hook smoke ok". Record W (from `W=` or `W_REUSED=`) in the window log.
- The subshell's `exit` ends only the subshell, and `${W:?}` keeps an empty W from ever becoming `git -C ""` (= the
  shared checkout).
- STOP_PREMISES = back to 2-A. STOP_W_MULTIPLE / STOP_* / HOOK_SMOKE_FAIL = fix it NOW while MA is up (the first real
  commit happens with MA down).
- Rehearsed 2026-12-17 (round 4) with this exact block in a scratch clone (repo path and the premises runner stubbed):
  premises rc 1 -> STOP_PREMISES and no worktree; rc 0 -> `W=` + W_READY; a re-run -> `W_REUSED=` (the same path) +
  W_READY, still exactly one ma211 worktree; two ma211 worktrees -> STOP_W_MULTIPLE, none added.
- Earlier rehearsal (2026-12-17) in a scratch repo whose main checkout had a dirty file AND a foreign staged hunk:
  detached worktree commit, push rejected by a concurrent push, `pull --rebase origin main`, push OK, `revert --no-edit`
  pushed, `worktree remove`; the shared checkout's dirty file and staged hunk were untouched. Measured in a scratch
  worktree of this repo: the empty commit rc 0, and a real-shaped bump commit of $F (the 3.1 sed + the 3.2 subject) passed
  pre-commit + commit-msg in ~5 s, 1 file.

Section 2.5/2.6 of the earlier draft (warm Longhorn snapshot + in-pod file backup) are **replaced by step 3.0**. Both opened
the live DBs, which MA locks exclusively, so the backup hung and the proof failed (review 2026-12-17).

## 3) Steps

**Shell state (contract).** The window agent's Bash tool keeps no shell variables between calls. So **every fenced block
in sections 3, 4 and 5 is ONE invocation and is self-contained**. In 3.0, 3.3, 3.4 and 5 Rung 1, each lettered sub-step is
its own fenced block. Every block:
- starts with `cd /Volumes/MacOffload/code/cberg-home-nextgen` and `NS=home-automation`. The git blocks instead start with
  `cd /private/tmp`: they never run in, or `cd` into, the shared checkout.
- re-derives from the cluster what it can (`P`, `HIP`, `H`, `T`, `X`, `MA_NODE`, pod counts), and uses `${NS:?}` /
  `${P:?}` so an empty value aborts the command loudly instead of dropping a flag.
- takes what it cannot re-derive from the window log, pasted as assignments at the top of the invocation: `W`, `BASE_*`
  (incl. `BASE_NONGUEST BASE_FAV BASE_PLAYLOG FILTERS BASE_PAIR BASE_FAV_BY_TYPE BASE_PLAYLOG_USERS`), `IDKEY`, `BASE_INTENTS`, `DOWN_AT`, `PUSHED_AT`,
  `BUMP_SHA`, `ROLLED_AT`, `GEN`, `POD`, `REVERTED_AT`. Each consumer fails closed when one is empty: `${W:?}` or
  recreate-if-missing in the git blocks, `${GEN:?}`/`${POD:?}` in 3.4c, "baselines not exported" in 4.2 and the
  section-5 confirm, `${DOWN_AT:?}` in 4.5b.

**How a block stops (which construct where).**
- `${VAR:?}`: a non-interactive `zsh -c`/`bash -c` exits; an interactive shell abandons the command line.
- Git blocks run in a `( ... )` subshell. Its `exit` ends only the subshell, never the caller's shell.
- Cluster gates are `if` branches or `&&` chains that print a `STOP_*` token and skip the action.

Every block's worst-case wait stays below the Bash tool's 600 s cap. Call each block with `timeout: 600000`.

**Household notice first** (HA/household channel). From 3.0a until 3.3 PASSES, **no music plays through MA on any speaker**:
Echo Shows and Dots, HA Voice, HA Connect AUX, Alexa-via-MA. Tell them:
- **typically 20-30 minutes, up to ~45**;
- **if we roll back, a second outage of ~25-35 minutes**; longer, with no fixed end, if the file restore itself fails
  (Rung 2/3 are manual Longhorn restores);
- **anything liked, played or paired on the new version before a rollback is lost**: the rollback returns to the state
  at the start of the outage (3.0);
- if 2.4b read a follow-me boolean `on`: music follow-me is switched off by the outage; say "music follow me" again
  afterwards.

NOT measured. The normal path, excluding the agent's own turn latency between the ~15 invocations from 3.0a to 3.3c:
- scale-down + reattach ~2
- cold backup + proof + Longhorn snapshot/Backup ~4 (the dailies of this volume take 4-10 s)
- commit/push/Flux ~3
- 2.11.1 pull (~760 MB, uncached) + first-boot migrations ~4-8

The tail to ~45:
- the agent's turn latency;
- 3.3a waits up to ~2.5 min before forcing a reconcile (Kustomization interval 30m; the push is followed by a source
  reconcile, so it normally does not wait);
- the HR has no `spec.timeout`, so helm waits its default 5 min during a slow pull;
- MA's terminationGracePeriod is 30 s;
- an extra Longhorn detach/attach cycle (1.7).

Do not start during the morning-briefing cron.

### 3.0 COLD BACKUP (before any edit). Any failure here = ABORT branch below; nothing is pushed.

**3.0a** Record the node, freeze Flux for this HR and stop MA, so nothing holds the sqlite lock or writes /data.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
# MA_NODE: the node whose image cache holds server:2.10.16 (3.0c pins the backup pod there). Read while MA still runs.
MA_NODE=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server --field-selector=status.phase=Running -o jsonpath='{.items[0].spec.nodeName}')
if [ -z "$MA_NODE" ]; then
  echo STOP_NO_MA_NODE   # MA is still up and nothing changed: find the node first, run nothing further
else
  echo "MA_NODE=$MA_NODE"
  flux suspend helmrelease music-assistant-server -n "${NS:?}" && \
    kubectl scale deployment/music-assistant-server -n "${NS:?}" --replicas=0 && \
    kubectl wait --for=delete pod -l app.kubernetes.io/name=music-assistant-server -n "${NS:?}" --timeout=180s
  echo "MA_PODS=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o go-template='{{len .items}}')"
  echo "DOWN_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
fi
```
- PASS = `MA_PODS=0`. Record MA_NODE and DOWN_AT.
- `kubectl wait --for=delete` exits 0 when nothing matches (measured, kubectl v1.36), so the count is the gate.
- The `go-template` count prints nothing when kubectl fails (measured: a bad context printed an empty string), so an
  API error reads `MA_PODS=` and never 0.
- `MA_PODS=` (empty) or not 0, or a suspend/scale error = ABORT branch.

**3.0b** Longhorn volume state (informational + one STOP condition).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
sleep 15; kubectl get volumes.longhorn.io music-assistant-config -n storage -o jsonpath='{.status.state} {.status.currentNodeID} {.status.robustness}{"\n"}'
```
- Expected: "detached  unknown", "detaching ...", or "attached k8s-nuc14-02 healthy" (the stale snapshot-controller
  ticket, 1.7; the backup pod's CSI ticket interrupts it).
- "faulted" = ABORT: never start a pod on a faulted volume.

**3.0c** One-off backup pod on the same PVC, pinned to MA_NODE (2.10.16 is cached there; elsewhere a ~760 MB pull). It is
applied ONLY when no MA pod exists.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
# MA_NODE from the window log (3.0a). If lost: MA is down now, so derive it from the node image caches (Rung 1 query).
MA_NODE=${MA_NODE:-$(kubectl get nodes -o json | python3 -c "
import sys,json
w='ghcr.io/music-assistant/server:2.10.16'
print(next((n['metadata']['name'] for n in json.load(sys.stdin)['items'] if any(w in i.get('names',[]) for i in n['status'].get('images',[]))),''))")}
N=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o go-template='{{len .items}}')
echo "MA_NODE=${MA_NODE:-<none>} MA_PODS=${N:-<read failed>}"
if [ -z "$MA_NODE" ]; then
  echo STOP_NO_MA_NODE
elif [ "$N" != 0 ]; then
  echo STOP_MA_STILL_RUNNING   # RWO allows a second pod on the same node: never put a reader next to a running MA
else
  sed "s/__NODE__/$MA_NODE/" <<'YAML' | kubectl apply -f - && kubectl wait --for=condition=Ready pod/ma-backup-pre-2-11-0 -n "${NS:?}" --timeout=180s
apiVersion: v1
kind: Pod
metadata:
  name: ma-backup-pre-2-11-0
  namespace: home-automation
spec:
  restartPolicy: Never
  terminationGracePeriodSeconds: 5
  nodeSelector:
    kubernetes.io/hostname: __NODE__
  containers:
    - name: backup
      image: ghcr.io/music-assistant/server:2.10.16
      imagePullPolicy: IfNotPresent
      command: ["sleep", "7200"]   # > worst case of 3.0d-3.0g (3x240 s + 150 s + 540 s) plus attended pauses; 3.0h deletes it
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: music-assistant-config
YAML
fi
```
- PASS = "condition met".
- ABORT branch on: STOP_NO_MA_NODE, STOP_MA_STILL_RUNNING (nothing applied), `MA_PODS=<read failed>`, or a timeout
  (Pending / ContainerCreating > 180 s: attachment or image).
- `command` overrides the image ENTRYPOINT (tini + mass), so MA does NOT start in this pod. Namespace PSA is privileged.
- Shown with stub `kubectl`/`flux` on PATH (2026-12-17): MA_PODS 1 -> STOP_MA_STILL_RUNNING and no apply; an empty count
  -> STOP_MA_STILL_RUNNING; no node -> STOP_NO_MA_NODE; MA_PODS 0 -> apply + wait.

**3.0d** BASE from the quiesced DBs (MA is gone, nothing holds the lock).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
BASEOUT=$(kubectl exec -i -n "${NS:?}" ma-backup-pre-2-11-0 -- timeout 240 python3 - /data <<'PY'
import sqlite3, os, sys, hashlib, json
DATA = sys.argv[1]
w = os.path.join(DATA, "library.db-wal")
print("LIBRARY_WAL", os.path.getsize(w) if os.path.exists(w) else "absent")   # read before any open
def ro(p): return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
l, a = ro(os.path.join(DATA, "library.db")), ro(os.path.join(DATA, "auth.db"))
print("SCHEMA library", l.execute("select value from settings where key='version'").fetchone()[0],
      "auth", a.execute("select value from settings where key='schema_version'").fetchone()[0])
print("BASE", *[l.execute(f"select count(*) from {t}").fetchone()[0] for t in ("tracks", "albums", "playlists")],
      a.execute("select count(*) from users").fetchone()[0])
print("BASE_EXTRA", *[l.execute(f"select count(*) from {t}").fetchone()[0] for t in ("artists", "radios", "playlog")])
print("ROLES", *sorted(f"{r}={n}" for r, n in a.execute("select role, count(*) from users group by role")))
ng = sorted(hashlib.sha256(u.encode()).hexdigest()[:8] for u, r in a.execute("select user_id, role from users") if r != "guest")
print("BASE_NONGUEST", ",".join(ng) or "none")   # sha256 prefixes of non-guest user_ids: no names in the log
fav, by = 0, {}   # 2.11 step 60 moves exactly these favorite=1 flags into the favorites table (migrations.py, prev_version <= 60)
for mt, t in (("artist", "artists"), ("album", "albums"), ("track", "tracks"), ("playlist", "playlists"), ("radio", "radios"),
              ("audiobook", "audiobooks"), ("podcast", "podcasts"), ("genre", "genres")):   # MediaType values = favorites.media_type
    if "favorite" in [r[1] for r in l.execute(f"pragma table_info({t})")]:
        n = l.execute(f"select count(*) from {t} where favorite = 1").fetchone()[0]
        fav += n; by[mt] = by.get(mt, 0) + n
# step 69 (_move_apple_music_stations_to_radios) turns library playlists mapped to an apple_music 'ra.*' id into radios,
# and moves their favorites rows from media_type playlist to radio: fold that move into the per-type expectation
ra = l.execute("select count(*) from playlists where favorite = 1 and item_id in (select item_id from provider_mappings"
               " where media_type = 'playlist' and provider_domain = 'apple_music' and provider_item_id glob 'ra.*')").fetchone()[0]
by["playlist"] = by.get("playlist", 0) - ra; by["radio"] = by.get("radio", 0) + ra
print("BASE_FAV", fav, "| FAV_RA_MOVED", ra)
print("BASE_FAV_BY_TYPE", ",".join(f"{k}:{v}" for k, v in by.items() if v) or "none")
print("BASE_PLAYLOG", l.execute("select count(*) from playlog").fetchone()[0])
pu = sorted({hashlib.sha256(str(u).encode()).hexdigest()[:8] for (u,) in l.execute("select distinct userid from playlog")})
print("BASE_PLAYLOG_USERS", ",".join(pu) or "none")   # hashes of the users that own play progress (4.2: none may lose all)
def restricted(f):
    try: return bool(json.loads(f or "[]"))
    except ValueError: return True
print("FILTERS", sum(1 for (f,) in a.execute("select provider_filter from users") if restricted(f)))
ps = json.load(open(os.path.join(DATA, "sendspin", "pairing_store.json")))
kept = sum(1 for r in (ps.get("records") or {}).values() if not str(r.get("owner") or "").startswith("guest-"))
print("BASE_PAIR", f"{kept},{len(ps.get('trusted_unpaired_clients') or {})},{len(ps.get('staged_pairing_psks') or {})}")
PY
); echo "base rc=$?"; echo "$BASEOUT"
v() { echo "$BASEOUT" | awk -v k="$1" -v n="$2" '$1 == k {print $n}'; }
echo "BASE_TRACKS=$(v BASE 2) BASE_ALBUMS=$(v BASE 3) BASE_PLAYLISTS=$(v BASE 4) BASE_USERS=$(v BASE 5)" \
     "BASE_NONGUEST=$(v BASE_NONGUEST 2) BASE_FAV=$(v BASE_FAV 2) BASE_PLAYLOG=$(v BASE_PLAYLOG 2)" \
     "FILTERS=$(v FILTERS 2) BASE_PAIR=$(v BASE_PAIR 2) BASE_FAV_BY_TYPE=$(v BASE_FAV_BY_TYPE 2)" \
     "BASE_PLAYLOG_USERS=$(v BASE_PLAYLOG_USERS 2)"
```
- PASS = rc 0, "SCHEMA library 58 auth 5", and the last line carries eleven non-empty values: BASE_NONGUEST one or more
  8-hex hashes (not "none"), BASE_PAIR `n,n,n`, BASE_FAV_BY_TYPE `type:n,...`. Record that whole last line in the window
  log; 4.2 and section 5 read it.
- Expected (streamed copy 2026-12-17):
  - LIBRARY_WAL 4408432;
  - BASE 2575 267 21 3; BASE_EXTRA 248 3 198; ROLES admin=1 guest=1 user=1; two BASE_NONGUEST hashes;
  - BASE_FAV 1775 | FAV_RA_MOVED 0;
  - BASE_FAV_BY_TYPE artist:162,album:188,track:1395,playlist:1,radio:2,audiobook:27;
  - BASE_PLAYLOG 198; BASE_PLAYLOG_USERS two hashes (196 + 2 rows); FILTERS 0;
  - BASE_PAIR 10,1,0 (7 owner-less + 3 `user-` records, 0 `guest-`).
- rc 124 = something still holds the lock = ABORT.
- LIBRARY_WAL tells whether 2.10.16 checkpointed on shutdown. "absent" (or 0) means the main file is complete, so the
  library.db.backup that 2.11 writes on first boot (a copy of the MAIN file only) is current. A non-zero size means that
  fallback layer misses the WAL content (section 5, last paragraph). Informational, not a gate.
- With MA stopped, a leftover library.db-wal (unclean shutdown) is replayed by the mode=ro open. sqlite may create a
  -shm next to it, which is benign (shown on the streamed copy: wal without shm opened and counted correctly).

**3.0e** File backup into pre-2.11.0.tmp, renamed to pre-2.11.0 as the last step. It refuses on anything in /data it does
not know.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
kubectl exec -i -n "${NS:?}" ma-backup-pre-2-11-0 -- timeout 240 python3 - /data <<'PY'
import sqlite3, json, shutil, os, sys, glob, fnmatch, re
DATA = sys.argv[1]
D, TMP = os.path.join(DATA, "pre-2.11.0"), os.path.join(DATA, "pre-2.11.0.tmp")
for p in (D, TMP):
    if os.path.exists(p):
        print("BACKUP_DIR_EXISTS", os.path.basename(p)); raise SystemExit(1)
# every top-level entry must be one the backup + restore know about (2026-12-17 inventory); anything new = refuse
TOP = (".alexa", ".cache", "audible_auth_*.json", "auth.db*", "library.db*", "lost+found", "musicassistant.log*",
       "playlist_metadata_images", "playlists", "sendspin", "settings.json", "settings.json.backup", "webrtc_*.pem")
CACHE = ("cache.db*", "collage_images", "thumbnails")
mask = lambda n: re.sub(r"[0-9a-fA-F]{8,}", "<hex>", n)   # no account ids in the log
unknown = [mask(n) for n in os.listdir(DATA) if not any(fnmatch.fnmatchcase(n, g) for g in TOP)]
unknown += [".cache/" + mask(n) for n in os.listdir(os.path.join(DATA, ".cache")) if not any(fnmatch.fnmatchcase(n, g) for g in CACHE)]
if unknown:
    print("BACKUP_UNKNOWN_ENTRY", *sorted(unknown)); raise SystemExit(1)
os.makedirs(os.path.join(TMP, ".cache"))
for db in ("library.db", "auth.db", ".cache/cache.db"):
    src = sqlite3.connect(f"file:{os.path.join(DATA, db)}?mode=ro", uri=True, timeout=5)
    dst = sqlite3.connect(os.path.join(TMP, db))
    src.backup(dst)   # MA is scaled to 0: nothing holds the exclusive lock; the WAL is folded in
    dst.close(); src.close()
shutil.copy2(os.path.join(DATA, "settings.json"), os.path.join(TMP, "settings.json"))
json.load(open(os.path.join(TMP, "settings.json")))   # a torn copy fails here
shutil.copytree(os.path.join(DATA, "sendspin"), os.path.join(TMP, "sendspin"))
shutil.copytree(os.path.join(DATA, ".cache", "collage_images"), os.path.join(TMP, ".cache", "collage_images"))
# small runtime state 2.11 may rewrite (audible token refresh, alexapy pickles, playlist files/images, webrtc cert)
for d in (".alexa", "playlists", "playlist_metadata_images"):
    if os.path.isdir(os.path.join(DATA, d)):
        shutil.copytree(os.path.join(DATA, d), os.path.join(TMP, d))
for f in sorted(glob.glob(os.path.join(DATA, "audible_auth_*.json")) + glob.glob(os.path.join(DATA, "webrtc_*.pem"))):
    shutil.copy2(f, TMP)
os.rename(TMP, D)   # last step: a run that dies earlier leaves only pre-2.11.0.tmp, never a half pre-2.11.0
def groups(root):   # group names + file counts only: file names can carry account ids
    out = {}
    for n in os.listdir(root):
        g = next((x for x in ("audible_auth_*", "webrtc_*") if fnmatch.fnmatchcase(n, x)), n)
        p = os.path.join(root, n)
        k = sum(len(fs) for _, _, fs in os.walk(p)) if os.path.isdir(p) else 1
        out[g + ("/" if os.path.isdir(p) else "")] = out.get(g + ("/" if os.path.isdir(p) else ""), 0) + k
    return " ".join(f"{g}:{n}" for g, n in sorted(out.items()))
print("BACKUP_WRITTEN", groups(D), "|", ".cache:", groups(os.path.join(D, ".cache")))
PY
echo "backup rc=$?"
```
- PASS = rc 0 and a line of the shape `BACKUP_WRITTEN .alexa/:<n> .cache/:<n> audible_auth_*:1 auth.db:1 library.db:1
  playlist_metadata_images/:<n> playlists/:<n> sendspin/:2 settings.json:1 webrtc_*:2 | .cache: cache.db:1
  collage_images/:<n>` (shape shown on the streamed copy). Group names and counts only, never file names.
- rc 124 = lock held (impossible after the 3.0a count gate) = ABORT.
- BACKUP_DIR_EXISTS = an earlier attempt's dir: ABORT (never rm it; the operator decides).
- BACKUP_UNKNOWN_ENTRY `<entry>` = /data holds something the backup and Rung 1 do not cover: ABORT. The entry is printed
  with 8+ hex runs masked. Shown able to FAIL on a scratch copy with `custom_images/` added (top) and
  `.cache/community_deps` added (.cache).
- Thumbnails (504 MB) are NOT copied: regenerable cache. The extra runtime state is ~7 MB (du 2026-12-17;
  playlist_metadata_images 7.0M).

**3.0f** Restore proof: copy vs the quiesced source.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
PROOF=$(kubectl exec -i -n "${NS:?}" ma-backup-pre-2-11-0 -- timeout 240 python3 - /data <<'PY'
import sqlite3, json, os, sys, hashlib, glob
DATA = sys.argv[1]
D = os.path.join(DATA, "pre-2.11.0")
fail = []
def ro(p): return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=5)
def sha(p): return hashlib.sha256(open(p, "rb").read()).hexdigest()
def tables(db): return [r[0] for r in db.execute("select name from sqlite_master where type='table' order by name")]
def cnt(db, t): return db.execute(f'select count(*) from "{t}"').fetchone()[0]
def tree(root, sub):   # relpath -> sha256 of every file under root/sub
    out = {}
    for dp, _, fs in os.walk(os.path.join(root, sub)):
        for f in fs: out[os.path.relpath(os.path.join(dp, f), root)] = sha(os.path.join(dp, f))
    return out
def extras(root):   # relpath -> sha256 of the small runtime-state files backed up in 3.0e
    out = {}
    for d in (".alexa", "playlists", "playlist_metadata_images"):
        out.update(tree(root, d))
    for p in glob.glob(os.path.join(root, "audible_auth_*.json")) + glob.glob(os.path.join(root, "webrtc_*.pem")):
        out[os.path.basename(p)] = sha(p)
    return out
try:
    c, l = ro(os.path.join(D, "library.db")), ro(os.path.join(DATA, "library.db"))
    a, la = ro(os.path.join(D, "auth.db")), ro(os.path.join(DATA, "auth.db"))
    k, lk = ro(os.path.join(D, ".cache", "cache.db")), ro(os.path.join(DATA, ".cache", "cache.db"))
    for name, db in (("library", c), ("auth", a), ("cache", k)):
        r = db.execute("pragma integrity_check").fetchone()[0]
        print(name, "integrity", r); r == "ok" or fail.append(name + " integrity")
    v = c.execute("select value from settings where key='version'").fetchone()[0]
    print("library schema", v); v == "58" or fail.append("library schema " + v)
    v = a.execute("select value from settings where key='schema_version'").fetchone()[0]
    print("auth schema", v); str(v) == "5" or fail.append("auth schema " + str(v))
    for name, cp, src in (("library", c, l), ("auth", a, la), ("cache", k, lk)):   # EVERY table, copy vs source
        ts = tables(src)
        tables(cp) == ts or fail.append(name + " table set")
        bad = [f"{t}:{cnt(cp, t)}!={cnt(src, t)}" for t in ts if t in tables(cp) and cnt(cp, t) != cnt(src, t)]
        print(name, "tables", len(ts), "row-count mismatches", bad or "none"); bad and fail.append(name + " rows " + " ".join(bad))
    # row CONTENTS of the user-data tables (favorite flags, play progress, users), not just their counts
    def rows_sha(db, t): return hashlib.sha256(repr(db.execute(f'select * from "{t}" order by rowid').fetchall()).encode()).hexdigest()
    ud = [("library", c, l, t) for t in ("artists", "albums", "tracks", "playlists", "radios", "audiobooks", "podcasts",
                                          "genres", "playlog") if t in tables(l)] + [("auth", a, la, "users")]
    diff = [f"{n}.{t}" for n, cp, src, t in ud if rows_sha(cp, t) != rows_sha(src, t)]
    print("content sha", len(ud), "user-data tables, mismatched", diff or "none"); diff and fail.append("content " + " ".join(diff))
    for t in ("tracks", "albums", "artists", "playlists", "playlog"):
        x = cnt(c, t); print(f"{t} {x}"); x > 0 or fail.append(t + " empty")
    x = cnt(a, "users"); print("users", x); x >= 1 or fail.append("users empty")
    x = cnt(k, "cache"); print("cache rows", x); x > 0 or fail.append("cache empty")
    s = json.load(open(os.path.join(D, "settings.json")))
    print("settings providers", len(s["providers"]), "players", len(s["players"]), "split", "player_split_tree" in s)
    sha(os.path.join(D, "settings.json")) == sha(os.path.join(DATA, "settings.json")) or fail.append("settings bytes")
    "player_split_tree" in s and fail.append("settings already split")
    for f in ("identity.key", "pairing_store.json"):
        p = os.path.join(D, "sendspin", f)
        ok = os.path.isfile(p) and os.path.getsize(p) > 0 and sha(p) == sha(os.path.join(DATA, "sendspin", f))
        print("sendspin", f, ok); ok or fail.append("sendspin " + f)
    print("IDKEY", sha(os.path.join(D, "sendspin", "identity.key"))[:16])
    cc, cs = tree(D, ".cache/collage_images"), tree(DATA, ".cache/collage_images")
    print(f"collage_images copy={len(cc)} source={len(cs)} content", "identical" if cc == cs else "DIFFERENT")
    cc == cs or fail.append("collage_images")
    ec, es = extras(D), extras(DATA)
    grp = lambda p: p.split("/")[0] if "/" in p else p.split("_")[0] + "_*"   # no file names (they carry account ids)
    diff = sorted({grp(p) for p in set(ec) | set(es) if ec.get(p) != es.get(p)})
    print("extras files", len(es), "mismatched", diff or "none"); (es and not diff) or fail.append("extras " + " ".join(diff))
except Exception as e:
    fail.append(repr(e))
print("RESTORE_PROOF_OK" if not fail else "RESTORE_PROOF_FAIL " + "; ".join(fail))
raise SystemExit(1 if fail else 0)
PY
); PRC=$?; echo "$PROOF"; echo "proof rc=$PRC"
echo "IDKEY=$(echo "$PROOF" | awk '/^IDKEY /{print $2}')"
```
- PASS = rc 0 and last line RESTORE_PROOF_OK, with:
  - "library tables 62 / auth tables 6 / cache tables 4 row-count mismatches none";
  - "content sha 10 user-data tables, mismatched none" (sha256 over every row, `order by rowid`, of the 8 media tables,
    playlog and users: the favorite flags, play progress and users are compared by content, not count);
  - "collage_images copy=N source=N content identical" (every collage file sha256-compared, not just counted);
  - "extras files 18 mismatched none" (counts as of 2026-12-17);
  - a 16-hex IDKEY.
- RESTORE_PROOF_FAIL = ABORT (NO-GO).
- Record IDKEY in the window log. 4.2 and section 5 compare against it; it is a hash prefix, not the key.
- Shown able to FAIL: frontmatter restore_proof, e.g. provider_mappings emptied in the copy -> "library rows
  provider_mappings:0!=3748", and (round 3) one collage file truncated in the copy -> "collage_images".
- Round 4 (fresh stream 08:28Z 2026-12-17, this block's python run locally on the 3.0e output): RESTORE_PROOF_OK with
  "content sha 10 user-data tables, mismatched none". Every `tracks.favorite` flag cleared in the backup copy (row counts
  unchanged) -> `RESTORE_PROOF_FAIL content library.tracks`; one playlog `timestamp` changed by 1 s -> `content
  library.playlog`. Neither changes a row count, so the round-3 count-only proof could not see them (the round-4
  verifier showed the favourite case printing RESTORE_PROOF_OK there).

**3.0g1** Longhorn snapshot, taken while the backup pod holds the attachment and nothing writes (application-consistent).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
kubectl exec -n "${NS:?}" ma-backup-pre-2-11-0 -- sync && cat <<'YAML' | kubectl apply -f -
apiVersion: longhorn.io/v1beta2
kind: Snapshot
metadata:
  name: music-assistant-pre-2-11-0
  namespace: storage
spec:
  volume: music-assistant-config
  createSnapshot: true
YAML
for i in $(seq 1 30); do r=$(kubectl get snapshots.longhorn.io music-assistant-pre-2-11-0 -n storage -o jsonpath='{.status.readyToUse}'); [ "$r" = true ] && break; sleep 5; done
kubectl get snapshots.longhorn.io music-assistant-pre-2-11-0 -n storage -o jsonpath='{.status.readyToUse} {.status.creationTime}{"\n"}'
```
- Longhorn does not fsfreeze here (freeze-filesystem-for-snapshot=false); the `sync` + the stopped MA make it consistent.
- PASS = "true <ts>". Anything else after 150 s = ABORT.

**3.0g2** Longhorn Backup of that snapshot.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
cat <<'YAML' | kubectl apply -f -
apiVersion: longhorn.io/v1beta2
kind: Backup
metadata:
  name: music-assistant-pre-2-11-0
  namespace: storage
  labels:
    backup-target: default
    backup-volume: music-assistant-config
spec:
  snapshotName: music-assistant-pre-2-11-0
YAML
for i in $(seq 1 54); do st=$(kubectl get backups.longhorn.io music-assistant-pre-2-11-0 -n storage -o jsonpath='{.status.state}'); [ "$st" = Completed ] && break; [ "$st" = Error ] && break; sleep 10; done
python3 - music-assistant-pre-2-11-0 <<'PY'
import subprocess, json, sys, datetime as d
name, max_h = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 6
o = json.loads(subprocess.check_output(["kubectl", "get", "backups.longhorn.io", "-n", "storage", "-l", "backup-volume=music-assistant-config", "-o", "json"], text=True))
ts = lambda s: d.datetime.fromisoformat(s.replace("Z", "+00:00")); now = d.datetime.now(d.timezone.utc)
b = [x for x in o["items"] if x["metadata"]["name"] == name]
if not b: print("BACKUP_MISSING", name); raise SystemExit(1)
s = b[0].get("status", {})
if s.get("state") != "Completed" or not s.get("backupCreatedAt"): print("BACKUP_NOT_COMPLETED", name, s.get("state")); raise SystemExit(1)
if b[0]["spec"].get("snapshotName") != "music-assistant-pre-2-11-0": print("BACKUP_WRONG_SNAPSHOT", b[0]["spec"].get("snapshotName")); raise SystemExit(1)
age = (now - ts(s["backupCreatedAt"])).total_seconds() / 3600
print(name, "backupCreatedAt", s["backupCreatedAt"], "age %.1f h" % age); print("BACKUP_OK" if age < max_h else "BACKUP_TOO_OLD"); raise SystemExit(0 if age < max_h else 1)
PY
```
- PASS = last line BACKUP_OK (exit 0). Anything but BACKUP_OK = ABORT.
- Same CR shape as the Completed precedents pre-kps-12011947-grafana-config and pre-upd-12011940-n8n-config (labels
  backup-target: default + backup-volume, read live 2026-12-17; snapshotName = CR name).
- Shown live 2026-12-17 that it CAN fail: BACKUP_MISSING (name absent) and BACKUP_WRONG_SNAPSHOT (pointed at a daily
  backup).
- The wait is 54 x 10 s, so the block stays under the 600 s tool cap. A Backup still InProgress after it = re-run only
  the loop and the python check once (the CR already exists: `kubectl apply` is idempotent), then ABORT.

**3.0h** Release the volume.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
kubectl delete pod ma-backup-pre-2-11-0 -n "${NS:?}" --wait=true
echo "BACKUP_POD_LEFT=$(kubectl get pod -n "${NS:?}" --field-selector=metadata.name=ma-backup-pre-2-11-0 -o go-template='{{len .items}}')"
```
PASS = `BACKUP_POD_LEFT=0` (empty = read failed: re-run).

**3.0 ABORT branch** (any 3.0 gate failed and nothing was pushed; or reached from "ABORT after push" once the revert is on
the HR). Two invocations. ABORT-a never assumes "nothing migrated": its first step is the NEVER_RAN gate (NR, defined
under "ABORT after push" below; the same code inline).

**ABORT-a** NEVER_RAN gate, then the precondition (main and the HR still carry 2.10.16), then resume, and scale only if the
resume succeeded.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
kubectl delete pod ma-backup-pre-2-11-0 -n "${NS:?}" --ignore-not-found --wait=true
# --- NR gate (identical to block NR): did a 2.11.1 ReplicaSet or pod ever exist, and is the HR suspended? ---
L=app.kubernetes.io/name=music-assistant-server
RS=$(kubectl get rs -n "${NS:?}" -l $L -o jsonpath='{range .items[*]}{.metadata.name} {.spec.template.spec.containers[?(@.name=="app")].image}{"\n"}{end}'); RRC=$?
PODS=$(kubectl get pod -n "${NS:?}" -l $L -o jsonpath='{range .items[*]}{.metadata.name} {.spec.containers[?(@.name=="app")].image}{"\n"}{end}'); PRC=$?
SUS=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='suspend={.spec.suspend}'); SRC=$?
printf 'RS:\n%s\nPODS:\n%s\nHR %s\n' "${RS:-<none>}" "${PODS:-<none>}" "${SUS:-<read failed>}"
if [ "$RRC" != 0 ] || [ "$PRC" != 0 ] || [ "$SRC" != 0 ] || [ -z "$RS" ] || [ -z "$SUS" ]; then G=STOP_RS_READ_FAILED
elif printf '%s\n%s\n' "$RS" "$PODS" | grep -Eq ':2\.11\.[0-9]+($|@)'; then G=STOP_2_11_RAN
elif [ "$SUS" != suspend=true ]; then G=STOP_HR_NOT_SUSPENDED
else G=NEVER_RAN_PASS
fi
echo "$G"
# --- end NR gate ---
if [ "$G" != NEVER_RAN_PASS ]; then
  echo "STOP_ABORT_A_GATE"     # nothing resumed, nothing scaled: route by the gate token (below)
elif ! git fetch -q origin; then   # read-only for the shared checkout (remote-tracking refs only)
  echo STOP_FETCH_FAILED       # a stale origin/main could hide a landed bump: never resume on it; re-run the block
else
  M=$(git show "origin/main:$F" | grep -c 'tag: 2.10.16$')
  T=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.values.controllers.music-assistant-server.containers.app.image.tag}')
  echo "MAIN_PIN_2_10_16=$M HR_TAG=${T:-<read failed>}"
  if [ -z "$T" ]; then
    echo STOP_HR_READ_FAILED   # instrument failure: re-run this block, never resume blind
  elif [ "$M" = 1 ] && [ "$T" = 2.10.16 ]; then
    flux resume helmrelease music-assistant-server -n "${NS:?}" --timeout=3m && \
      kubectl scale deployment/music-assistant-server -n "${NS:?}" --replicas=1 && echo ABORT_SCALED || echo STOP_RESUME_FAILED
  else
    echo STOP_BUMP_ON_MAIN   # the bump reached main or the HR: take "ABORT after push" first, never resume on it
  fi
fi
```
- PASS = NEVER_RAN_PASS, then ABORT_SCALED. With the spec unchanged, helm is in sync and the resume does not touch
  replicas.
- Gate tokens (nothing resumed or scaled on any of them):
  - STOP_2_11_RAN = a 2.11.1 ReplicaSet or pod exists, so 2.11.1 may have migrated the data: **section 5 Rung 1**,
    never this ABORT branch.
  - STOP_RS_READ_FAILED = re-run the block; never resume on a failed read.
  - STOP_HR_NOT_SUSPENDED = run block 3.3s (suspend + settle), then this block again.
- STOP_FETCH_FAILED = re-run the block (network); never resume on a stale origin/main.
- Shown with stub `kubectl`/`flux`/`git` (round 4, 2026-12-17), with no resume and no scale on any STOP path:
  - all 2.10.x RS, suspend=true, main and HR 2.10.16 -> NEVER_RAN_PASS, resume + scale + ABORT_SCALED;
  - a 2.11.1 RS -> STOP_2_11_RAN; a 2.11.1 pod only -> STOP_2_11_RAN;
  - an empty RS read -> STOP_RS_READ_FAILED; suspend= (not suspended) -> STOP_HR_NOT_SUSPENDED;
  - `git fetch` rc 1 -> STOP_FETCH_FAILED;
  - HR 2.11.1 -> STOP_BUMP_ON_MAIN; resume rc 1 -> STOP_RESUME_FAILED; an empty HR read -> STOP_HR_READ_FAILED.
- STOP_HR_READ_FAILED = re-run the block.
- STOP_RESUME_FAILED = do NOT scale by hand. MA stays down at replicas 0; read `kubectl get hr ... -o yaml` status and
  call the operator.
- STOP_BUMP_ON_MAIN = a push you believed failed did land: run "ABORT after push" (below), then this block again.

**ABORT-b** Wait for MA (run after ABORT_SCALED).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
kubectl rollout status deployment/music-assistant-server -n "${NS:?}" --timeout=540s
curl -s -m 5 http://192.168.55.29:8095/info | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['server_version'],d['status'])"
```
- PASS = "2.10.16 running". A rollout timeout (e.g. a pull on a node without the cached image) = re-run this block once.
- Then `git -C /Volumes/MacOffload/code/cberg-home-nextgen worktree remove --force "${W:?}"`, with W re-exported from the
  window log. Nothing was pushed from it, though a commit may exist in it.
- Set this plan `status: blocked` with the failing 3.0 output, and tell the household.
- Leftovers are evidence and are never rm'd:
  - /data/pre-2.11.0.tmp (a died backup);
  - /data/pre-2.11.0 (a complete one);
  - the Longhorn snapshot/Backup CRs.

  They make the next attempt's premises / 2.4 / BACKUP_DIR_EXISTS refuse. The operator decides whether to move them aside or
  re-plan with new names.

### 3.1-3.2 Edit, commit, push (HR still suspended: nothing rolls yet)

All git steps run in the private worktree `$W` from 2.6, never in the shared checkout. The block runs in a `( ... )`
subshell: every refusal `exit`s the subshell only, and the source reconcile after it runs only on success (`&&`).
- **W guard:** paste `W=...` from the window log as the first line of the invocation. If it is empty or the worktree is
  gone, the block recreates one (MA is down, so no stop for that). `${W:?}` makes an empty W impossible after that.
- **Ownership gate before EVERY push, and again after every `pull --rebase` in the retry loop:** exactly one commit ahead
  of origin/main, exactly `$F` changed, exactly the subject below. Otherwise STOP_COMMIT_NOT_OURS. So a failed commit (e.g. a
  hook refusal) can never turn into a no-op "successful" push of someone else's tip.
- **Attribution:** the executing session appends its own trailer lines as a further `-m`, per its own rules. The plan
  hard-codes none; the gate compares the subject only.

```bash
cd /private/tmp   # never the shared checkout
( REPO=/Volumes/MacOffload/code/cberg-home-nextgen
  F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
  SUBJ='feat(music-assistant): server 2.10.16 -> 2.11.1 (plan music-assistant-server-2.11.0)'
  if [ -z "$W" ] || [ ! -e "$W/.git" ]; then
    git -C "$REPO" fetch -q origin && W=$(mktemp -d /private/tmp/ma211-wt.XXXXXX) && \
      git -C "$REPO" worktree add -q --detach "$W" origin/main || { echo STOP_NO_W; exit 1; }
    echo "W_RECREATED=$W"
  fi
  : "${W:?STOP_NO_W}"; echo "W=$W"
  git -C "$W" fetch -q origin && git -C "$W" checkout -q --detach origin/main && \
    [ -z "$(git -C "$W" status --porcelain)" ] || { echo STOP_W_NOT_CLEAN; exit 1; }
  # 3.1 two lines: the app image tag (the line PR #754 changes) AND upgrade.remediation.retries 3 -> 0 (D3: a failed first
  #     boot must never be rolled back by helm onto migrated data; restored in 3.4)
  sed -i '' -e 's/^\(              tag: \)2\.10\.16$/\12.11.1/' -e '/^      strategy: rollback$/{n;s/^\(      retries: \)3$/\10/;}' "$W/$F"
  [ "$(git -C "$W" diff --numstat -- "$F")" = "$(printf '2\t2\t%s' "$F")" ] && [ "$(grep -c 'tag: 2.11.1$' "$W/$F")" = 1 ] && \
    [ "$(grep -A1 '^      strategy: rollback$' "$W/$F" | tail -1)" = '      retries: 0' ] || \
    { echo STOP_EDIT_NOT_AS_TESTED; git -C "$W" checkout -q -- "$F"; exit 1; }
  # 3.2 commit in the private index (nothing foreign can ride along), gate, push with a bounded rejected-push route
  git -C "$W" commit -q -m "$SUBJ" -m "Supersedes Renovate PR #754. Forward-only settings/library/auth migrations; cold
backup /data/pre-2.11.0 + Longhorn snapshot/backup music-assistant-pre-2-11-0 taken
first. upgrade.remediation.retries 3 -> 0 until verified, so a failed first boot is
not rolled back onto migrated data (restored in a follow-up commit)." -- "$F" || { echo STOP_COMMIT_FAILED; git -C "$W" checkout -q -- "$F"; exit 1; }
  ours() { [ "$(git -C "$W" rev-list --count origin/main..HEAD)" = 1 ] && \
           [ "$(git -C "$W" diff --name-only origin/main HEAD)" = "$F" ] && \
           [ "$(git -C "$W" log -1 --format=%s)" = "$SUBJ" ]; }
  n=0
  until ours && git -C "$W" push -q origin HEAD:main; do
    ours || { echo STOP_COMMIT_NOT_OURS; exit 1; }
    n=$((n + 1)); [ "$n" -lt 3 ] || { echo PUSHED=NO; exit 1; }
    echo "push rejected ($n)"
    git -C "$W" pull -q --rebase origin main || { echo REBASE_CONFLICT; git -C "$W" rebase --abort; exit 1; }
  done
  echo "PUSHED=1 BUMP_SHA=$(git -C "$W" rev-parse HEAD) PUSHED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
) && { flux reconcile source git flux-system -n flux-system --timeout=60s; echo "source reconcile rc=$? (informational)"; }
```
- The sed was dry-tested on a scratch copy with BSD sed; diff:
  - `24c24 <       retries: 3   >       retries: 0` (the line after `strategy: rollback`; install.remediation untouched);
  - `35c35 <               tag: 2.10.16   >               tag: 2.11.1`.
- PASS = `PUSHED=1 BUMP_SHA=<sha> PUSHED_AT=<ts>`. Record all three (after a rebase, BUMP_SHA is the rebased commit).
- Every refusal prints one token and nothing reached main: STOP_NO_W, STOP_W_NOT_CLEAN, STOP_EDIT_NOT_AS_TESTED,
  STOP_COMMIT_FAILED (e.g. a hook refusal), STOP_COMMIT_NOT_OURS, PUSHED=NO (3 rejections), REBASE_CONFLICT. Take
  the 3.0 ABORT branch. Its ABORT-a precondition re-reads main and the HR, so a push that landed despite an error is
  caught there.
- The worktree is clean, so `pull --rebase` cannot refuse for dirtiness. A rebase onto someone else's change to another
  file is normal; the gate re-runs before the retried push.
- Rehearsed 2026-12-17 (round 3) with this exact block (extracted from this file), with REPO pointed at a scratch clone
  of a scratch bare origin. The clone had a dirty file and a foreign staged hunk, and test hooks were active in the
  worktree:
  - W unset -> recreated;
  - a concurrent push to another file -> rejected once -> rebased -> gate -> PUSHED=1;
  - a concurrent change to the same tag line -> REBASE_CONFLICT, rebase aborted, nothing of ours pushed;
  - a commit-msg hook that refuses -> STOP_COMMIT_FAILED, nothing pushed, the worktree left clean, and the same W
    reused -> PUSHED=1. The round-2 loop would have printed PUSHED=1 for the refusal itself (verifier B2);
  - a post-commit hook adding a second commit -> STOP_COMMIT_NOT_OURS, nothing pushed;
  - the shared clone's `status --porcelain` and `diff --cached` byte-identical before and after all cases.
- The source reconcile pulls the new commit now instead of waiting for the webhook. 3.3a's HR_TAG read is the gate
  either way.

**ABORT after push** (3.3a never reaches 2.11.1, 3.3b ends with `NEXT=ABORT_AFTER_PUSH`, or ABORT-a printed
STOP_BUMP_ON_MAIN). This branch is only for the case where 2.11.1 NEVER ran, and it does not assume that: its first block
(NR) reads and prints it. Only on NEVER_RAN_PASS: do NOT resume on the pushed spec; revert in the worktree, wait until the
HR carries the reverted spec, then run the 3.0 ABORT branch (whose ABORT-a re-runs the same gate before any resume or
scale). This is not section 5, unless NR says 2.11.1 ran.

**NR** NEVER_RAN gate (read-only; first step of this branch, inline in ABORT-a, so it runs again after ABORT-push-b).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
L=app.kubernetes.io/name=music-assistant-server
RS=$(kubectl get rs -n "${NS:?}" -l $L -o jsonpath='{range .items[*]}{.metadata.name} {.spec.template.spec.containers[?(@.name=="app")].image}{"\n"}{end}'); RRC=$?
PODS=$(kubectl get pod -n "${NS:?}" -l $L -o jsonpath='{range .items[*]}{.metadata.name} {.spec.containers[?(@.name=="app")].image}{"\n"}{end}'); PRC=$?
SUS=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='suspend={.spec.suspend}'); SRC=$?
printf 'RS:\n%s\nPODS:\n%s\nHR %s\n' "${RS:-<none>}" "${PODS:-<none>}" "${SUS:-<read failed>}"
if [ "$RRC" != 0 ] || [ "$PRC" != 0 ] || [ "$SRC" != 0 ] || [ -z "$RS" ] || [ -z "$SUS" ]; then G=STOP_RS_READ_FAILED
elif printf '%s\n%s\n' "$RS" "$PODS" | grep -Eq ':2\.11\.[0-9]+($|@)'; then G=STOP_2_11_RAN
elif [ "$SUS" != suspend=true ]; then G=STOP_HR_NOT_SUSPENDED
else G=NEVER_RAN_PASS
fi
echo "$G"
```
- **NEVER_RAN_PASS** = the RS list is non-empty, no RS and no pod carries a `:2.11.<n>` tag (also as `:2.11.1@sha256:...`),
  and `suspend=true`. Go on with ABORT-push-a.
- **STOP_2_11_RAN** = a 2.11.1 ReplicaSet or pod exists: 2.11.1 may have started and migrated. Go to **section 5
  Rung 1**, never to an ABORT block (a pin revert alone would run 2.10.16 on migrated data, 1.3(d)).
- **STOP_RS_READ_FAILED** = the read was empty or failed. Re-run NR; never resume or scale on it.
- **STOP_HR_NOT_SUSPENDED** = run block 3.3s (suspend + settle), then NR again.
- The Deployment keeps `revisionHistoryLimit: 3` old ReplicaSets (live 2026-12-17: 2.10.16 at 1 replica, 2.10.15 x2 and
  2.10.14 at 0), so a 2.11.1 RS created by helm survives a later rollback of the template and stays visible here, even
  if its pod never started (the gate then routes to Rung 1, which is safe on unmigrated data: it restores a byte copy
  of the same files). On a LATER re-attempt of this plan after a Rung 1, that old RS makes NR read STOP_2_11_RAN
  forever: re-plan the gate first (compare pod-template-hash and creation time against DOWN_AT).
- Shown with stub `kubectl` (round 4, 2026-12-17; live shapes): today's four RS + suspend=true -> NEVER_RAN_PASS; plus a
  `music-assistant-server-<hash> ghcr.io/music-assistant/server:2.11.1` RS at 0 replicas -> STOP_2_11_RAN; a 2.11.1
  pod only -> STOP_2_11_RAN; an empty RS list -> STOP_RS_READ_FAILED; an RS read rc 1 -> STOP_RS_READ_FAILED;
  `suspend=` -> STOP_HR_NOT_SUSPENDED. Live read-only run against today's cluster: the four RS, one 2.10.16 pod,
  `HR suspend=` -> STOP_HR_NOT_SUSPENDED (correct: nothing is suspended today).

**ABORT-push-a** Revert and push (subshell; same W guard and ownership gate as 3.2):
```bash
cd /private/tmp   # never the shared checkout
( REPO=/Volumes/MacOffload/code/cberg-home-nextgen
  F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
  BSUBJ='feat(music-assistant): server 2.10.16 -> 2.11.1 (plan music-assistant-server-2.11.0)'
  SUBJ='revert(music-assistant): server 2.11.1 -> 2.10.16 before any migration (plan music-assistant-server-2.11.0 ABORT)'
  if [ -z "$W" ] || [ ! -e "$W/.git" ]; then
    git -C "$REPO" fetch -q origin && W=$(mktemp -d /private/tmp/ma211-wt.XXXXXX) && \
      git -C "$REPO" worktree add -q --detach "$W" origin/main || { echo STOP_NO_W; exit 1; }
    echo "W_RECREATED=$W"
  fi
  : "${W:?STOP_NO_W}"; echo "W=$W"
  git -C "$W" fetch -q origin && git -C "$W" checkout -q --detach origin/main && \
    [ -z "$(git -C "$W" status --porcelain)" ] || { echo STOP_W_NOT_CLEAN; exit 1; }
  B=$(git -C "$W" log -1 --format=%H --grep '^feat(music-assistant): server 2\.10\.16 -> 2\.11\.1' origin/main -- "$F")
  [ -n "$B" ] && [ "$(git -C "$W" log -1 --format=%s "$B")" = "$BSUBJ" ] && \
    [ "$(git -C "$W" show --name-only --format= "$B")" = "$F" ] || { echo STOP_BUMP_NOT_FOUND; exit 1; }
  echo "BUMP_SHA=$B (window log: ${BUMP_SHA:-not set})"
  git -C "$W" revert --no-commit "$B" && git -C "$W" commit -q -m "$SUBJ" -- "$F" && \
    [ "$(git -C "$W" rev-list --count origin/main..HEAD)" = 1 ] && \
    [ "$(git -C "$W" diff --name-only origin/main HEAD)" = "$F" ] && \
    [ "$(grep -c 'tag: 2.10.16$' "$W/$F")" = 1 ] && [ "$(grep -c '^      retries: 3$' "$W/$F")" = 2 ] || \
    { echo STOP_REVERT_NOT_AS_EXPECTED; git -C "$W" revert --abort 2>/dev/null; git -C "$W" reset -q --hard origin/main; exit 1; }
  ours() { [ "$(git -C "$W" rev-list --count origin/main..HEAD)" = 1 ] && \
           [ "$(git -C "$W" diff --name-only origin/main HEAD)" = "$F" ] && \
           [ "$(git -C "$W" log -1 --format=%s)" = "$SUBJ" ]; }
  n=0
  until ours && git -C "$W" push -q origin HEAD:main; do
    ours || { echo STOP_COMMIT_NOT_OURS; exit 1; }
    n=$((n + 1)); [ "$n" -lt 3 ] || { echo PUSHED=NO; exit 1; }
    echo "push rejected ($n)"
    git -C "$W" pull -q --rebase origin main || { echo REBASE_CONFLICT; git -C "$W" rebase --abort; exit 1; }
  done
  echo "PUSHED=1 REVERT_SHA=$(git -C "$W" rev-parse HEAD)"
) && { flux reconcile source git flux-system -n flux-system --timeout=60s; echo "source reconcile rc=$? (informational)"; }
```
- BUMP_SHA is derived from origin/main by subject and refused unless its subject and its single file match. The logged
  value is printed beside it for comparison only.
- The revert must leave exactly one commit and one file, with tag 2.10.16 and both `retries: 3` lines, before the push
  loop runs.
- Any STOP_* / PUSHED=NO / REBASE_CONFLICT = keep replicas 0 and the HR suspended, and call the operator.
- Rehearsed with the 3.2 rehearsal (same scratch origin, this exact block):
  - no bump on main -> STOP_BUMP_NOT_FOUND (an unrelated tip is never reverted);
  - with a newer decoy commit whose subject starts the same, on another file, pushed after the bump -> the bump was
    found (path-limited grep), and the pushed revert left `tag: 2.10.16` and both `retries: 3` lines;
  - running it again on the already-reverted main -> STOP_REVERT_NOT_AS_EXPECTED, nothing pushed.

**ABORT-push-b** Wait for the reverted spec (run only after PUSHED=1).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
T=""; for i in $(seq 1 40); do T=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.values.controllers.music-assistant-server.containers.app.image.tag}'); [ "$T" = 2.10.16 ] && break; [ "$i" = 15 ] && flux reconcile kustomization music-assistant-server -n "${NS:?}" --with-source --timeout=90s; sleep 10; done
X=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.upgrade.remediation.retries}'); echo "HR_TAG=$T HR_RETRIES=${X:-unset}"
```
- PASS = `HR_TAG=2.10.16 HR_RETRIES=3`. Then the 3.0 ABORT branch: ABORT-a runs the NR gate AGAIN before its resume +
  scale 1 (a 2.11.1 RS that appeared meanwhile routes to Rung 1 there), then ABORT-b, then the worktree removal.
- Worst case 40 x (10 s + one kubectl read) + the 90 s fallback reconcile = about 530 s, under the 600 s tool cap.
- Anything else = re-run this block once. If it is still wrong, keep replicas 0 and the HR suspended, and call the
  operator.

### 3.3 Land the change: HR spec first, then resume, then the pod

**3.3a** Gate: the Kustomization must have applied the NEW HR spec while the HR is still suspended.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
T=""; for i in $(seq 1 40); do T=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.values.controllers.music-assistant-server.containers.app.image.tag}'); [ "$T" = 2.11.1 ] && break; [ "$i" = 15 ] && flux reconcile kustomization music-assistant-server -n "${NS:?}" --with-source --timeout=90s; sleep 10; done
X=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.upgrade.remediation.retries}'); echo "HR_TAG=$T HR_RETRIES=${X:-unset}"
```
- How the spec gets there:
  - A suspended HR still takes spec updates; resume only reconciles the spec it has.
  - `flux reconcile helmrelease --with-source` refreshes only the chart's HelmRepository and CANNOT pull a git change.
    The git path is the Kustomization (ns home-automation).
  - The Kustomization may show not-Ready meanwhile (wait: true, 5m health timeout, and the HR it health-checks is
    suspended). That is not a failure signal. It is also why the fallback reconcile carries --timeout=90s and its exit
    code is ignored: without it the call can block ~5 min waiting for Ready. The HR_TAG read is the gate.
- PASS = `HR_TAG=2.11.1` with `HR_RETRIES=0` or `HR_RETRIES=unset`. `retries` is `omitempty`, so an omitted field
  means the same as 0 (no remediation).
- HR_TAG still 2.10.16 after the loop (40 x 10 s, ~7 min; worst case ~530 s with the 90 s fallback, under the 600 s
  tool cap) = STOP, ABORT after push (its NR gate confirms nothing ran).
- HR_TAG=2.11.1 with any other retries value = STOP: the commit is not the tested one. Do not resume.

**3.3b** Resume (blocks until helm's upgrade has finished or failed, at most 4 min), then check the rendered image BEFORE
any scale. T and X are re-read here, so this block does not depend on 3.3a's shell. **Any outcome other than DEPLOY_OK
re-suspends the HR at once and waits until no reconcile is in flight**, because a resume that timed out does NOT cancel
helm's running upgrade: without that, STOP_TEMPLATE_NOT_2_11_1 could be printed while helm-controller is still about to
apply 2.11.1 (verifier round 4, B1).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
T=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.values.controllers.music-assistant-server.containers.app.image.tag}')
X=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.upgrade.remediation.retries}')
echo "HR_TAG=${T:-<read failed>} HR_RETRIES=${X:-unset}"
if [ "$T" = 2.11.1 ] && [ "${X:-0}" = 0 ]; then
  flux resume helmrelease music-assistant-server -n "${NS:?}" --timeout=4m; echo "resume rc=$?"
  D=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}')
  R=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.replicas}')
  echo "DEPLOY_APP=${D:-<empty>} REPLICAS=${R:-<empty>}"
  if [ -n "$D" ] && [ -n "$R" ] && [ "$D" = ghcr.io/music-assistant/server:2.11.1 ]; then
    { [ "$R" != 0 ] || kubectl scale deployment/music-assistant-server -n "${NS:?}" --replicas=1; } && V=DEPLOY_OK || V=STOP_SCALE_FAILED
  elif [ -z "$D" ] || [ -z "$R" ]; then
    V=STOP_DEPLOY_READ_EMPTY         # never scale on an empty read
  else
    V=STOP_TEMPLATE_NOT_2_11_1       # never scale up while the template is not 2.11.1
  fi
  echo "$V"
  if [ "$V" != DEPLOY_OK ]; then
    # --- suspend + settle (identical to block 3.3s, 24 polls here so the block stays under the 600 s tool cap) ---
    flux suspend helmrelease music-assistant-server -n "${NS:?}"; SURC=$?; echo "suspend rc=$SURC"
    S=""; GN=""; HS=""
    if [ "$SURC" = 0 ]; then
      for i in $(seq 1 24); do
        GN=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.metadata.generation} {.status.observedGeneration} {.spec.suspend} {.status.conditions[?(@.type=="Reconciling")].status}')
        HS=$(kubectl get secret -n "${NS:?}" -l owner=helm,name=music-assistant-server -o jsonpath='{range .items[*]}{.metadata.labels.version} {.metadata.labels.status}{"\n"}{end}' | sort -n | tail -1)
        OK=$(printf '%s|%s\n' "$GN" "$HS" | awk -F'|' '{split($1,a," "); split($2,b," "); print (a[1] != "" && a[1] == a[2] && a[3] == "true" && b[2] != "" && b[2] !~ /^pending/) ? "yes" : "no"}')
        [ "$OK" = yes ] && { S=settled; break; }
        sleep 10
      done
    fi
    echo "SETTLE=${S:-timeout} hr(gen obs suspend reconciling)=[$GN] helm_last=[$HS]"
    D2=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}')
    R2=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.replicas}')
    echo "AFTER_SETTLE DEPLOY_APP=${D2:-<empty>} REPLICAS=${R2:-<empty>}"
    kubectl get rs -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o jsonpath='{range .items[*]}RS {.metadata.name} {.spec.replicas} {.spec.template.spec.containers[?(@.name=="app")].image}{"\n"}{end}'
    if [ "$SURC" != 0 ]; then echo NEXT=STOP_SUSPEND_FAILED
    elif [ -z "$S" ] || [ -z "$D2" ] || [ -z "$R2" ]; then echo NEXT=RUN_3_3S
    elif [ "$D2" = ghcr.io/music-assistant/server:2.11.1 ]; then echo NEXT=RERUN_3_3B
    else echo NEXT=ABORT_AFTER_PUSH
    fi
  fi
else
  echo STOP_3_3B_PRECONDITION          # 3.3a has not passed: never resume on another spec
fi
```
- PASS = `DEPLOY_APP=ghcr.io/music-assistant/server:2.11.1` and DEPLOY_OK. Helm's 3-way merge normally restores
  replicas 1 itself; the guarded scale covers the case where it does not, and a failed scale prints STOP_SCALE_FAILED,
  never DEPLOY_OK.
- **"Settled" means no reconcile is in flight any more**, read from two independent records:
  - the HR's `status.observedGeneration` equals `metadata.generation` with `spec.suspend` true. `flux suspend` bumps
    the generation, which queues a reconcile (`GenerationChangedPredicate`, helmrelease_manager.go 125-127); a
    reconcile that sees suspend returns early and its deferred patch records that generation (helmrelease_controller.go:
    the suspend early return at line 198, `WithStatusObservedGeneration` at 153-154; both files fetched at tag v1.6.5,
    the live helm-controller image, 2026-12-17).
    controller-runtime never runs two reconciles of one object at once, so that can only happen after an in-flight
    upgrade has returned;
  - helm's own newest release record (`sh.helm.release.v1.music-assistant-server.vN`, label `status`, metadata only) is
    not `pending-*`.
  - The `Reconciling` condition is printed but NOT required: a suspended reconcile returns before touching conditions,
    so an upgrade that failed with `Reconciling=True` (atomic_release.go 236-300 mark it on the error/retry paths) keeps
    it True while suspended, and a poll on it alone could never end.
- Routing after a non-DEPLOY_OK verdict (the last line, `NEXT=`):
  - `NEXT=ABORT_AFTER_PUSH` = settled and the template is still not 2.11.1: run "ABORT after push" (its NR gate
    first).
  - `NEXT=RERUN_3_3B` = settled and the template IS 2.11.1 (helm applied it late, or STOP_SCALE_FAILED): the change
    landed as intended. Re-run 3.3b: its resume is idempotent, and it then reads DEPLOY_OK.
  - `NEXT=RUN_3_3S` = not settled within 24 polls (e.g. helm still waits its 5 min on a slow pull), or an empty read:
    run block 3.3s, which polls 36 more times. Never take an ABORT block on an unsettled HR.
  - `NEXT=STOP_SUSPEND_FAILED` = the HR may still be live: call the operator, nothing else.
- STOP_3_3B_PRECONDITION = back to 3.3a (nothing resumed).
- Worst case: resume 240 s + 24 x (10 s + two reads) + reads = about 560 s, under the 600 s tool cap.
- Shown with stub `kubectl`/`flux`/`sleep` (round 4, 2026-12-17), this exact block under zsh and bash; `scale` is called
  only where it says so:
  - tag 2.10.16 -> STOP_3_3B_PRECONDITION (no resume, no suspend);
  - 2.11.1 template, replicas 0 -> scale + DEPLOY_OK (no suspend); replicas 1 -> DEPLOY_OK, no scale;
  - replicas 0 and the scale fails -> STOP_SCALE_FAILED, suspend, settled, NEXT=RERUN_3_3B;
  - template 2.10.16 -> STOP_TEMPLATE_NOT_2_11_1, suspend, settled on poll 3, NEXT=ABORT_AFTER_PUSH;
  - template 2.10.16 at first and 2.11.1 after the settle (helm late) -> NEXT=RERUN_3_3B;
  - empty template read with resume rc 1 -> STOP_DEPLOY_READ_EMPTY, suspend, settled, re-read 2.10.16 ->
    NEXT=ABORT_AFTER_PUSH;
  - observedGeneration never catching up, or the newest helm record `pending-upgrade` -> SETTLE=timeout, NEXT=RUN_3_3S;
  - suspend rc 1 -> NEXT=STOP_SUSPEND_FAILED, no settle polls.
  - 3.3s, same harness: settled + 2.10.16 -> NEXT=ABORT_AFTER_PUSH; settled + 2.11.1 -> NEXT=RERUN_3_3B; never
    settling -> NEXT=CALL_OPERATOR; suspend rc 1 -> NEXT=STOP_SUSPEND_FAILED.

**3.3s** Suspend + settle, standalone (from 3.3b `NEXT=RUN_3_3S`, or a STOP_HR_NOT_SUSPENDED of the NR gate). Same code
as the 3.3b tail, 36 polls.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
flux suspend helmrelease music-assistant-server -n "${NS:?}"; SURC=$?; echo "suspend rc=$SURC"
S=""; GN=""; HS=""
if [ "$SURC" = 0 ]; then
  for i in $(seq 1 36); do
    GN=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.metadata.generation} {.status.observedGeneration} {.spec.suspend} {.status.conditions[?(@.type=="Reconciling")].status}')
    HS=$(kubectl get secret -n "${NS:?}" -l owner=helm,name=music-assistant-server -o jsonpath='{range .items[*]}{.metadata.labels.version} {.metadata.labels.status}{"\n"}{end}' | sort -n | tail -1)
    OK=$(printf '%s|%s\n' "$GN" "$HS" | awk -F'|' '{split($1,a," "); split($2,b," "); print (a[1] != "" && a[1] == a[2] && a[3] == "true" && b[2] != "" && b[2] !~ /^pending/) ? "yes" : "no"}')
    [ "$OK" = yes ] && { S=settled; break; }
    sleep 10
  done
fi
echo "SETTLE=${S:-timeout} hr(gen obs suspend reconciling)=[$GN] helm_last=[$HS]"
D2=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}')
R2=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.replicas}')
echo "AFTER_SETTLE DEPLOY_APP=${D2:-<empty>} REPLICAS=${R2:-<empty>}"
kubectl get rs -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o jsonpath='{range .items[*]}RS {.metadata.name} {.spec.replicas} {.spec.template.spec.containers[?(@.name=="app")].image}{"\n"}{end}'
if [ "$SURC" != 0 ]; then echo NEXT=STOP_SUSPEND_FAILED
elif [ -z "$S" ] || [ -z "$D2" ] || [ -z "$R2" ]; then echo NEXT=CALL_OPERATOR
elif [ "$D2" = ghcr.io/music-assistant/server:2.11.1 ]; then echo NEXT=RERUN_3_3B
else echo NEXT=ABORT_AFTER_PUSH
fi
```
- Same verdicts as 3.3b, except that a second timeout is `NEXT=CALL_OPERATOR` (60 polls, ~12 min, without the HR
  settling): keep the HR suspended, take no ABORT block, read `kubectl get hr music-assistant-server -n home-automation
  -o yaml` status with the operator.
- From the NR gate (ABORT path): after `NEXT=ABORT_AFTER_PUSH` or `NEXT=RERUN_3_3B`, go back to NR, not to 3.3b. NR
  decides between ABORT and Rung 1 by what actually ran.
- Live read-only check 2026-12-17 of the two settle reads (suspend not run): `gen obs suspend reconciling` =
  `<g> <g>  ` (equal, not suspended, no Reconciling condition), newest helm record `71 deployed`. So a settled HR after
  a suspend reads `<g'> <g'> true` + a non-pending record, and today's unsuspended HR reads "no".
- Worst case 36 x (10 s + two reads) + reads = about 470 s.

**3.3c** Rollout, release state, the one pod.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
kubectl rollout status deployment/music-assistant-server -n "${NS:?}" --timeout=420s
kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{range .status.conditions[?(@.type=="Ready")]}{.status}|{.reason}{end} hist0={.status.history[0].status}{"\n"}'
kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o jsonpath='{range .items[*]}{.metadata.name} {.status.phase} {.spec.containers[?(@.name=="app")].image}{"\n"}{end}'
echo "ROLLED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
```
- PASS = "True|UpgradeSucceeded hist0=deployed", and exactly one pod, Running, ghcr.io/music-assistant/server:2.11.1.
  Record ROLLED_AT.
- HR Ready means helm applied the manifests and the containers STARTED. The app container has no readiness/liveness/
  startup probe (live Deployment spec), so it does not mean the migrations finished or the data is intact. Section 4 is
  the health judgement.
- With retries 0 a failed upgrade stays failed and is NOT rolled back (helm-controller v1.6.5 atomic_release.go:
  RetriesExhausted && !MustRemediateLastFailure -> ErrExceededMaxRetries, Stalled RetriesExceeded).
- On "False|...Failed":
  - the app container crash-loops -> section 5;
  - the pod is Running on 2.11.1 with 0 restarts (e.g. a slow pull hit helm's 5 min wait) -> run section 4. 3.4 then
    repairs the release record.
- First boot runs the three migrations and the community-catalog install of fastmcp_server (in the background). Allow
  3 min after ROLLED_AT before section 4.

Renovate closes PR #754 by itself once main carries 2.11.1. Do not merge the PR as well.

### 3.4 Restore the helm remediation - ONLY after section 4 PASSES

**3.4a** The release must be DEPLOYED first. Restoring retries 3 on a FAILED release would make RetriesExhausted false, and
helm-controller would run the rollback remediation onto migrated data (atomic_release.go ReleaseStatusFailed branch).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{range .status.conditions[?(@.type=="Ready")]}{.status}|{.reason}{end} hist0={.status.history[0].status}{"\n"}'
echo "GEN=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.metadata.generation}') POD=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o name)"
```
- PASS = "True|UpgradeSucceeded hist0=deployed". Record GEN and POD; 3.4c compares against them.
- Otherwise, first run `flux reconcile helmrelease music-assistant-server -n home-automation --force`. That is a plain
  upgrade with the same values (forceRequested): identical manifest, no pod roll, still retries 0, so a failure stays
  failed. Then re-run 3.4a until it PASSES.
- Never push 3.4b on a failed release.

**3.4b** retries 0 -> 3 in the private worktree (subshell; same W guard and ownership gate as 3.2).
```bash
cd /private/tmp   # never the shared checkout
( REPO=/Volumes/MacOffload/code/cberg-home-nextgen
  F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
  if [ -z "$W" ] || [ ! -e "$W/.git" ]; then
    git -C "$REPO" fetch -q origin && W=$(mktemp -d /private/tmp/ma211-wt.XXXXXX) && \
      git -C "$REPO" worktree add -q --detach "$W" origin/main || { echo STOP_NO_W; exit 1; }
    echo "W_RECREATED=$W"
  fi
  : "${W:?STOP_NO_W}"; echo "W=$W"
  git -C "$W" fetch -q origin && git -C "$W" checkout -q --detach origin/main && \
    [ -z "$(git -C "$W" status --porcelain)" ] || { echo STOP_W_NOT_CLEAN; exit 1; }
  # the subject says which path this is, read from the pinned tag on main (forward path or section 5 Rung 1)
  case "$(grep -c 'tag: 2.11.1$' "$W/$F"),$(grep -c 'tag: 2.10.16$' "$W/$F")" in
    1,0) CTX='after verified 2.11.1' ;;
    0,1) CTX='after rollback to 2.10.16' ;;
    *) echo STOP_TAG_UNKNOWN; exit 1 ;;
  esac
  SUBJ="chore(music-assistant): restore upgrade remediation retries 3 $CTX (plan music-assistant-server-2.11.0)"
  echo "SUBJ=$SUBJ"
  sed -i '' '/^      strategy: rollback$/{n;s/^\(      retries: \)0$/\13/;}' "$W/$F"
  [ "$(git -C "$W" diff --numstat -- "$F")" = "$(printf '1\t1\t%s' "$F")" ] && \
    [ "$(grep -A1 '^      strategy: rollback$' "$W/$F" | tail -1)" = '      retries: 3' ] || \
    { echo STOP_EDIT_NOT_AS_TESTED; git -C "$W" checkout -q -- "$F"; exit 1; }
  git -C "$W" commit -q -m "$SUBJ" -- "$F" || { echo STOP_COMMIT_FAILED; git -C "$W" checkout -q -- "$F"; exit 1; }
  ours() { [ "$(git -C "$W" rev-list --count origin/main..HEAD)" = 1 ] && \
           [ "$(git -C "$W" diff --name-only origin/main HEAD)" = "$F" ] && \
           [ "$(git -C "$W" log -1 --format=%s)" = "$SUBJ" ]; }
  n=0
  until ours && git -C "$W" push -q origin HEAD:main; do
    ours || { echo STOP_COMMIT_NOT_OURS; exit 1; }
    n=$((n + 1)); [ "$n" -lt 3 ] || { echo PUSHED=NO; exit 1; }
    echo "push rejected ($n)"
    git -C "$W" pull -q --rebase origin main || { echo REBASE_CONFLICT; git -C "$W" rebase --abort; exit 1; }
  done
  echo "PUSHED=1 RETRIES_SHA=$(git -C "$W" rev-parse HEAD)"
) && { flux reconcile source git flux-system -n flux-system --timeout=60s; echo "source reconcile rc=$? (informational)"; }
```
- Dry-tested on a scratch copy: exactly `24c24 <       retries: 0  >       retries: 3`. Rehearsed with the 3.2 rehearsal
  (this exact block): pushed `retries: 3` under `strategy: rollback` with the tag still 2.11.1; a second run, with
  nothing to change, gave STOP_EDIT_NOT_AS_TESTED and nothing pushed.
- After a Rung 1 rollback the same sed reads `retries: 0` in the reverted file as well, and the subject reads "... after
  rollback to 2.10.16 ...", derived from the tag on main, so the history never claims a verified 2.11.1 that was rolled
  back. A tag that is neither (or both) = STOP_TAG_UNKNOWN, nothing edited.
- Round 4 rehearsal (scratch origin, this exact block): main at 2.11.1 + retries 0 -> pushed with subject "after
  verified 2.11.1"; main at 2.10.16 + retries 0 -> pushed with "after rollback to 2.10.16"; a file with no tag line ->
  STOP_TAG_UNKNOWN, nothing pushed.
- Any STOP_* / PUSHED=NO / REBASE_CONFLICT does no harm: MA is verified and running, and retries 0 only means no
  auto-remediation. Resolve with the operator, then retry 3.4b. Never leave the plan done with retries 0 unreported.

**3.4c** Does NOT roll the pod. helm-controller's state check (v1.6.5 internal/reconcile/state.go) goes OutOfSync only on
chart, values, post-renderer or commonMetadata digests, and the pod template is a function of chart + values only.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
# GEN and POD from the window log (3.4a)
: "${GEN:?re-export GEN from 3.4a}" "${POD:?re-export POD from 3.4a}"
for i in $(seq 1 40); do X=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.upgrade.remediation.retries}'); [ "$X" = 3 ] && break; [ "$i" = 15 ] && flux reconcile kustomization music-assistant-server -n "${NS:?}" --with-source --timeout=90s; sleep 10; done; echo "HR_RETRIES=$X"
sleep 60; echo "GEN_NOW=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.metadata.generation}') (was $GEN) POD_NOW=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o name) (was $POD)"
```
- PASS = HR_RETRIES=3, GEN_NOW = GEN, POD_NOW = POD.
- A changed generation or pod = record it and re-run 4.1 + 4.2. The template would still be 2.11.1, so there is nothing
  to roll back. Report it as a contradiction of the source reading.

**3.4d** Remove the worktree (last step of the plan; W from the window log):
```bash
cd /private/tmp; ( : "${W:?re-export W}"; git -C /Volumes/MacOffload/code/cberg-home-nextgen worktree remove "$W" && echo WORKTREE_REMOVED )
```

**3.4e Retention of the pre-change copies (success path).** The plan leaves three things behind on purpose:
`/data/pre-2.11.0` (holds copies of settings.json with MA's `encryption_key`, auth.db with the JWT secret, and
library.db), and the Longhorn Snapshot and Backup `music-assistant-pre-2-11-0`. They are the only way back to the
pre-change state, so they stay **for 7 days of green operation**.
- Owner: the operator. Record one line in the window log:
  `RETENTION /data/pre-2.11.0 + snapshot/backup music-assistant-pre-2-11-0 until <ROLLED_AT date + 7 d> (operator removes)`.
- Removal is a separate operator action after that date, never part of this plan or of a later window by default:
  `/data/pre-2.11.0` is on the live PVC, and deleting the Backup CR is expected to remove the backup-store copy too
  (Longhorn behaviour, UNVERIFIED here).
- Until they are removed, this plan's premises `snapshot-name-free` / `backup-name-free` and the 2-A leftover check
  refuse a re-run, by design (a second run would otherwise reuse names that already hold the last good state).
- After a section 5 rollback the same three, plus `/data/post-2.11.0-rollback-<ts>`, stay until the operator decides
  (section 5).

## 4) Verification

Run all of it, and only after 3.3 printed HR_TAG=2.11.1, DEPLOY_APP=...:2.11.1 and one Running 2.11.1 pod. Any FAIL that
persists after one 3-minute settle means section 5.

**Exception:** a reading of 2.10.16 / schema 65 while the Deployment template still shows 2.10.16 means the change never
landed. That is a STOP back to 3.3, never a section-5 restore.

Each block is one self-contained invocation (contract in section 3). Paste from the window log, as assignments at the top
of the block that reads them:
- the 3.0d last line (`BASE_TRACKS ... BASE_PLAYLOG_USERS`);
- `IDKEY`, `BASE_INTENTS`, `DOWN_AT`, `ROLLED_AT`.

**4.1** Pod shape: 3/3, the three containers, 0 restarts after 5 min, new generation running 2.11.1.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
P=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server --field-selector=status.phase=Running -o name | head -1); echo "P=$P"
kubectl get "${P:?no running MA pod}" -n "${NS:?}" -o jsonpath='{range .status.containerStatuses[*]}{.name} {.ready} {.restartCount} {.image}{"\n"}{end}'
curl -s -m 5 http://192.168.55.29:8095/info | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['server_version'],d['schema_version'],str(d['status']).lower())"
```
- PASS = alexa-skill/app/po-token all true, restarts 0, app image ghcr.io/music-assistant/server:2.11.1. This
  restartCount is the authoritative restart gate.
- PASS = "2.11.1 133 running". 2.11.1 sets CoreState.RUNNING at mass.py:485; its string value in models 1.1.264 was not
  read, hence `.lower()`.
- FAIL shape: connection refused, or status not running. 2.10.16 here AFTER 3.3 passed = FAIL.

**4.2 CONTENTS ASSERTION (core).** This checks that the migrated data is still there, including favourites, play progress
and Sendspin pairings, and that the wrappers HA depends on converted. The measure is the script below. It runs on the Mac
against a copy of `/data` streamed out (`-wal` BEFORE the main file), because MA 2.11.1 holds the same exclusive lock, so no
in-pod reader can open the DBs. It is compared against the 3.0d baselines and the 3.0f IDKEY.

It FAILS on:
- an emptied library: the "migration failed -> fresh library.db" path in 1.3(d) leaves tracks near 0;
- schema not 76/6, or settings not split;
- fewer users than BASE_USERS, or any non-guest user from the 3.0d baseline missing (matched by the BASE_NONGUEST hashes
  of user_id). Extra users with role `guest` are informational: 2.10.16 and 2.11.1 both create guest users on demand
  (`get_or_create_guest_user` for dashboard_viewer, music_quiz_guest, party), e.g. when a dashboard is re-cast. The auth
  5 -> 6 step only deletes `user_auth_providers` rows of those built-in guests (`webserver/auth.py`, `from_version < 6`), so
  user_ids are untouched;
- **favourites** (2.11.0 tag source, files sha256-identical to the tag):
  - Step 60 (`migrations.py`, `prev_version <= 60`) copies every `favorite = 1` flag of the 8 media tables into the
    new `favorites` table under user `__pending__`, then DROPs the column.
  - `FavoritesStore.settle_pending()` (`favorites.py`) hands them out on the same start, then `release_user` deletes
    every pending row. A favourite no user "holds" is therefore gone.
  - `mass.py` 459-465 swallows a settle failure with a WARNING, so MA still reaches RUNNING.
  - Step 60 copies one table at a time and SKIPS a table whose favorite column is already gone (migrations.py
    1141-1143). So the shape a migration defect would take is a whole category lost, which a 95% total cannot see
    (verifier round 4: all 27 audiobook favourites deleted, and even 89 across four types, still passed the total).
  - The gate FAILS on: any `__pending__` row left; **per media type** (`BASE_FAV_BY_TYPE` from 3.0d, with step 69's
    apple_music `ra.*` playlist -> radio move already folded in there) distinct favourites below `n - floor(n/20)`,
    which is EXACT for any type with fewer than 20; distinct (media_type, item_id) favourites below 95% of BASE_FAV;
    and, when FILTERS == 0 (every source converts to EVERYONE, so every user gets the full set), any BASE_NONGUEST user
    below that floor. The offline real-code run gave exactly 1775, so the 5% only covers 2.11's duplicate merging in
    the large types.
- **play progress:** step 65 renames `playlog` to `media_progress` and creates an empty `play_history`.
  - FAIL when media_progress is below 95% of BASE_PLAYLOG, or the table is missing.
  - FAIL when a user that owned play progress in 3.0d (`BASE_PLAYLOG_USERS`, sha256 prefixes of `userid`) owns no
    `media_progress` row: today 196 rows belong to one user and 2 to the other, so the total alone cannot see the
    second user's history vanish.
  - The 5% covers 2.11's cleanup, which deletes rows older than 90 days and rows of removed library items, as 2.10.16
    already did daily at 05:00. Measured 2026-12-17: the oldest playlog row is 87.0 days old, and at most 1 row crosses
    90 days in any 6 h slice of the next 14 days; the floor allows 10.
  - play_history is printed for information only: it is created empty by design;
- any of the six wrappers dropped or still `universal_player`;
- `upe5ce1aa6` NOT removed, or its removal line absent from musicassistant.log and .log.1. This positive needle proves the
  log needles can match on the real boot. The line is INFO and the file handler logs INFO, as measured: the 2.10.16 log
  opens with INFO lines;
- retired provider configs left behind;
- a **household-path** provider (`sendspin`, `hass`, `hass_players`, `alexa`, `chromecast`, `dlna`) disabled or carrying a
  persisted `last_error`;
- in the current boot log, "database migration failed" or a removal line for one of the six;
- in either log (strings that exist only in 2.11.0 code, VERIFIED absent from the 2.10.16 tree, so .log.1 cannot carry an
  old one):
  - "could not hand out the migrated favorites" (`mass.py:465`);
  - "unable to convert the access of music source" (`provider_access_migration.py:78`). This precedes the per-source
    PRIVATE fallback that silently drops that source's favourites; apple_music alone holds most of ours;
  - "unable to convert the music source restrictions" (`provider_access_migration.py:95`);
- a changed Sendspin identity key;
- **Sendspin pairings shrunk:**
  - non-`guest-` pairing records below the 3.0d count, or records + unpaired approvals below the 3.0d sum;
  - `guest-` records are evicted on every start by design, and an approval becomes a record when its client pairs
    (aiosendspin 14.0.0 `noise/pairing.py`);
  - staged PSKs are printed only, because expired ones are dropped on save;
  - counts only, no ids;
- missing baselines.

**RECORD, not FAIL:** a cloud music source (`jellyfin`, `plex`, `ytmusic`, `apple_music`) disabled or carrying a
`last_error` prints `CLOUD_SOURCES_DEGRADED <domains>`. A transient first-boot error there (ytmusic's runtime pip install,
an expired apple_music token) must not restore the whole library.
1. Notify the owner.
2. Re-run 4.2 after the 3-minute settle.
3. Roll back only on the owner's word.

**INCONCLUSIVE, not FAIL (exit 3):** any of these.
- a `COPY_FAIL`;
- a copy whose `quick_check` is not ok;
- a "malformed", "not a database" or "disk i/o error" error.

Under 2.11's first-boot write load the WAL and the main file are copied separately while MA checkpoints, so a copy can
tear. That says nothing about the live data, and must not roll back a healthy upgrade.
- The loop re-streams up to 3 more times, 60 s apart.
- Still INCONCLUSIVE after the 4th copy = **STOP_CONTENTS_INCONCLUSIVE, an operator decision, NOT an automatic
  section 5.** Rolling back a possibly healthy upgrade (~25-35 min, the household's 2.11 changes lost) on an instrument
  failure is the worse default. The operator chooses:
  - (a) wait and re-run 4.2 (first-boot checkpointing is over after some minutes);
  - (b) a cold read: 3.3s (suspend), scale to 0, a one-off `server:2.11.1` pod with `sleep` on the PVC (the 3.0c shape),
    the same python run in-pod against /data with the baselines, delete the pod, scale to 1, resume. Not rehearsed,
    and it is a second short outage;
  - (c) section 5, when other evidence (4.1 restarts, 4.5, the listening tests) already says the upgrade is broken.
- Any torn indicator makes the whole run INCONCLUSIVE, even with other reasons present, because every other reading came
  from the same untrustworthy copy. The next clean copy judges them.

**Shown 2026-12-17.**
- Round 3 used a fresh stream at 07:47Z. Its fixture was built by running the REAL 2.11.0 code offline (python3 -I, tag
  source) on that copy:
  - `migrate_database(prev_version=58)` -> schema 76, `favorites` 1775 rows per user for all 3 users, `__pending__` 0
    after `FavoritesStore.settle_pending()`, `media_progress` 198, `play_history` 0;
  - `migrate_player_split` on settings.json;
  - auth stamped 6, one removal log line.
  - The stub `mass` supplied users and provider configs; `migrate_provider_access` did not run. With FILTERS 0 it would
    write EVERYONE records, which `access_allows` treats like none.
- On that fixture the gate printed `MA_211_CONTENTS_OK` (rc 0). It also stayed OK in these cases:
  - media_progress reduced 198 -> 189 (above the 188 floor);
  - an extra `guest-` pairing record in the post-state (3.0d and 4.2 both leave `guest-` records out of the count, so
    one present before and evicted at start reads the same);
  - an approval converted to a record;
  - FILTERS=1 with one user's favourites emptied (per-user check skipped, distinct count intact);
  - an extra guest user;
  - apple_music with a `last_error` -> OK plus `CLOUD_SOURCES_DEGRADED apple_music`.
- Each break FAILED (rc 1):
  - one `__pending__` row left -> `favourites parked`;
  - one non-guest user's favourites deleted -> `favourites user <hash>`;
  - 10% of favourites deleted for every user -> `favourites`;
  - media_progress cut to 180 -> `media_progress`;
  - media_progress dropped -> `no such table: media_progress`;
  - each of the three log needles in the current log -> `log <needle>`;
  - the favourites needle only in .log.1 -> FAIL;
  - one non-guest pairing record removed -> `sendspin pairings`;
  - hass with a `last_error` -> `provider hass`;
  - the round-2 breaks (non-guest user deleted, tracks emptied, wrapper deleted, removal line missing, "Database migration
    failed", identity changed) still FAIL;
  - the old 6-argument call -> `baselines not exported`.
- Torn copies gave INCONCLUSIVE (rc 3):
  - library.db with its 16-byte header overwritten -> `file is not a database`;
  - a truncated library.db -> malformed;
  - a COPY_FAIL marker.
- Round 4 (fresh stream 08:28Z 2026-12-17; fixture rebuilt by the REAL 2.11.0 `migrate_database(58)` +
  `settle_pending()` + `migrate_player_split`; this file's python run unchanged with the twelve 3.0d values; per type
  the migration gave exactly artist 162, album 188, track 1395, playlist 1, radio 2, audiobook 27):
  - baseline -> `MA_211_CONTENTS_OK`, every type at its expected count, both play-progress users present;
  - all 27 audiobook favourites deleted -> `MA_211_CONTENTS_FAIL favourites type audiobook`;
  - all audiobook, radio and playlist favourites plus 59 artist favourites (89; distinct 1686 = exactly the total
    floor, so the total check passes) -> `favourites type artist,audiobook,playlist,radio`;
  - one of the 2 radio favourites deleted -> `favourites type radio` (exact below 20);
  - 9 track favourites deleted (1386, floor 1326) -> OK; 70 deleted (1325) -> `favourites type track`;
  - the 2-row user's media_progress deleted (total 196, above the 188 floor) -> `media_progress user <hash>`;
  - the old 10-value call and a malformed BASE_FAV_BY_TYPE -> `baselines not exported`;
  - regressions still behave: a `__pending__` row -> `favourites parked`; removal line missing -> `expected removal`;
    media_progress 180 -> `media_progress`; apple_music `last_error` -> OK + CLOUD_SOURCES_DEGRADED; header
    overwritten -> INCONCLUSIVE rc 3.
- Round 2 (still valid; the loop and stream lines are unchanged apart from the added pairing_store.json):
  - against the live 2.10.16 pod -> `contents try=1 rc=1`, `CONTENTS_FINAL rc=1` (no retry on a real FAIL), no
    `/private/tmp/ma211-post.*` left;
  - with a stub exiting 3 -> `try=1..4 rc=3`, `CONTENTS_FINAL rc=3`, no temp dirs left.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
set -o pipefail
# paste the 3.0d last line and IDKEY from the window log above this line
P=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server --field-selector=status.phase=Running -o name | head -1); echo "P=${P:?no running MA pod}"
echo "BASE: $BASE_TRACKS $BASE_ALBUMS $BASE_PLAYLISTS $BASE_USERS $IDKEY $BASE_NONGUEST $BASE_FAV $BASE_PLAYLOG $FILTERS $BASE_PAIR $BASE_FAV_BY_TYPE $BASE_PLAYLOG_USERS"
CRC=""
for TRY in 1 2 3 4; do
  S=$(mktemp -d /private/tmp/ma211-post.XXXXXX); chmod 700 $S; mkdir $S/sendspin
  for f in library.db-wal library.db auth.db-wal auth.db settings.json musicassistant.log musicassistant.log.1 sendspin/identity.key sendspin/pairing_store.json; do
    kubectl exec -n "${NS:?}" "${P:?}" -c app -- sh -c "test ! -e /data/$f || cat /data/$f" > $S/$f || echo $f >> $S/COPY_FAIL
  done
  python3 -I - $S $BASE_TRACKS $BASE_ALBUMS $BASE_PLAYLISTS $BASE_USERS $IDKEY $BASE_NONGUEST $BASE_FAV $BASE_PLAYLOG $FILTERS $BASE_PAIR $BASE_FAV_BY_TYPE $BASE_PLAYLOG_USERS <<'PY'
import sqlite3, json, os, sys, hashlib, re
a_ = sys.argv[2:]
if (len(a_) < 12 or not all(x.isdigit() for x in a_[:4] + a_[6:9]) or not re.fullmatch(r"[0-9a-f]{16}", a_[4])
        or not re.fullmatch(r"[0-9a-f]{8}(,[0-9a-f]{8})*", a_[5]) or not re.fullmatch(r"\d+,\d+,\d+", a_[9])
        or not re.fullmatch(r"none|[a-z_]+:\d+(,[a-z_]+:\d+)*", a_[10])
        or not re.fullmatch(r"none|[0-9a-f]{8}(,[0-9a-f]{8})*", a_[11])):
    print("MA_211_CONTENTS_FAIL baselines not exported (BASE_TRACKS BASE_ALBUMS BASE_PLAYLISTS BASE_USERS IDKEY"
          " BASE_NONGUEST BASE_FAV BASE_PLAYLOG FILTERS BASE_PAIR BASE_FAV_BY_TYPE BASE_PLAYLOG_USERS)")
    raise SystemExit(1)
DATA = sys.argv[1]
B = dict(tracks=int(a_[0]), albums=int(a_[1]), playlists=int(a_[2]), users=int(a_[3]), fav=int(a_[6]), playlog=int(a_[7]))
IDKEY, NONGUEST, FILTERS = a_[4], set(a_[5].split(",")), int(a_[8])
BP_REC, BP_APPR, BP_STAGED = (int(x) for x in a_[9].split(","))
FAV_BY = {} if a_[10] == "none" else {k: int(v) for k, v in (x.split(":") for x in a_[10].split(","))}
PLAYLOG_USERS = set() if a_[11] == "none" else set(a_[11].split(","))
WRAPPERS = ["up1882a21f", "up2075a2c1", "up33533710", "up764fc4f3", "up7af9f333", "up7dd301e8"]
EXPECT_REMOVED = ["upe5ce1aa6"]
HOUSEHOLD = ["sendspin", "hass", "hass_players", "alexa", "chromecast", "dlna"]   # FAIL -> section 5
CLOUD = ["jellyfin", "plex", "ytmusic", "apple_music"]                          # RECORD -> owner decides
RETIRED = {"universal_player", "sendspin_source", "builtin_player"}
TORN = ("copy_fail", "copy quick_check", "malformed", "not a database", "disk i/o error")   # torn copy: no verdict
NEEDLES_211 = ["could not hand out the migrated favorites", "unable to convert the access of music source",
               "unable to convert the music source restrictions"]   # 2.11-only strings: read both logs
fail, cloud = [], []
h8 = lambda u: hashlib.sha256(u.encode()).hexdigest()[:8]
def rd(p): return open(p, errors="replace").read().lower() if os.path.exists(p) else ""
try:
    if os.path.exists(os.path.join(DATA, "COPY_FAIL")):
        fail.append("COPY_FAIL " + rd(os.path.join(DATA, "COPY_FAIL")).replace("\n", " ").strip())
    l = sqlite3.connect(os.path.join(DATA, "library.db"), timeout=5)   # a local copy: a plain open replays the copied WAL
    a = sqlite3.connect(os.path.join(DATA, "auth.db"), timeout=5)
    for n, c in (("library", l), ("auth", a)):
        q = c.execute("pragma quick_check").fetchone()[0]
        print(n, "copy quick_check", q); q == "ok" or fail.append(n + " copy quick_check " + q)
    v = l.execute("select value from settings where key='version'").fetchone()[0]
    print("library schema", v); v == "76" or fail.append("library schema " + v)
    v = a.execute("select value from settings where key='schema_version'").fetchone()[0]
    print("auth schema", v); str(v) == "6" or fail.append("auth schema " + str(v))
    for t in ("tracks", "albums"):
        n = l.execute(f"select count(*) from {t}").fetchone()[0]
        print(f"{t} {n} (baseline {B[t]}, floor {int(B[t] * 0.95)})"); n >= int(B[t] * 0.95) or fail.append(t)
    n = l.execute("select count(*) from playlists").fetchone()[0]
    print(f"playlists {n} (baseline {B['playlists']})"); n >= B["playlists"] or fail.append("playlists")
    rows = a.execute("select user_id, role from users").fetchall()
    have = {h8(u) for u, r in rows if r != "guest"}
    guests = sum(1 for _, r in rows if r == "guest")
    print(f"users {len(rows)} (baseline {B['users']}; guests {guests}, informational) non-guest missing:", sorted(NONGUEST - have) or "none")
    len(rows) >= B["users"] or fail.append("users")
    NONGUEST <= have or fail.append("non-guest user missing")
    # favourites: step 60 parks them under '__pending__', settle_pending hands them out on the same start
    pend = l.execute("select count(*) from favorites where user_id = '__pending__'").fetchone()[0]
    print("favourites parked (__pending__)", pend); pend == 0 or fail.append("favourites parked")
    floor = int(B["fav"] * 0.95)
    fav = l.execute("select count(distinct media_type || ':' || item_id) from favorites"
                    " where user_id != '__pending__' and favorite = 1").fetchone()[0]
    print(f"favourites distinct {fav} (baseline {B['fav']}, floor {floor})"); fav >= floor or fail.append("favourites")
    got_t = dict(l.execute("select media_type, count(distinct item_id) from favorites"
                           " where user_id != '__pending__' and favorite = 1 group by media_type"))
    low_t = []
    for mt, n in sorted(FAV_BY.items()):   # per type: a whole category lost must FAIL, whatever the total says
        ft = n - n // 20                   # n - floor(5% of n): exact for any n < 20
        print(f"favourites {mt} {got_t.get(mt, 0)} (expected {n}, floor {ft})"); got_t.get(mt, 0) >= ft or low_t.append(mt)
    low_t and fail.append("favourites type " + ",".join(low_t))
    per = {h8(u): k for u, k in l.execute("select user_id, count(*) from favorites"
                                          " where user_id != '__pending__' and favorite = 1 group by user_id")}
    if FILTERS == 0:
        low = sorted(h for h in NONGUEST if per.get(h, 0) < floor)
        print("favourites per non-guest user", {h: per.get(h, 0) for h in sorted(NONGUEST)}, "below floor:", low or "none")
        low and fail.append("favourites user " + ",".join(low))
    else:
        print(f"favourites per user: not asserted (FILTERS {FILTERS}: sources may be owned by one user)")
    mp = l.execute("select count(*) from media_progress").fetchone()[0]   # missing table raises -> FAIL
    print(f"media_progress {mp} (baseline playlog {B['playlog']}, floor {int(B['playlog'] * 0.95)})")
    mp >= int(B["playlog"] * 0.95) or fail.append("media_progress")
    mpu = {h8(str(u)) for (u,) in l.execute("select distinct userid from media_progress")}
    gone_u = sorted(PLAYLOG_USERS - mpu)   # a user who had play progress before must still have some
    print("media_progress users", len(mpu), "baseline users without rows now:", gone_u or "none")
    gone_u and fail.append("media_progress user " + ",".join(gone_u))
    try:
        print("play_history", l.execute("select count(*) from play_history").fetchone()[0], "(informational, created empty)")
    except sqlite3.Error as e:
        print("play_history unreadable (informational):", e)
    s = json.load(open(os.path.join(DATA, "settings.json")))
    print("player_split_tree", s.get("player_split_tree")); s.get("player_split_tree") is True or fail.append("not split")
    pl = s.get("players", {})
    for w in WRAPPERS:
        prov = (pl.get(w) or {}).get("provider")
        print("wrapper", w, "->", prov)
        (prov and prov != "universal_player") or fail.append("wrapper " + w)
    log, log1 = rd(os.path.join(DATA, "musicassistant.log")), rd(os.path.join(DATA, "musicassistant.log.1"))
    for w in EXPECT_REMOVED:
        k = (log + log1).count(f"removing the stored player {w}")
        print("expected removal", w, "in players:", w in pl, "log lines:", k)
        (w not in pl and k >= 1) or fail.append("expected removal " + w)
    provs = s.get("providers", {})
    left = sorted(k for k, c in provs.items() if c.get("domain") in RETIRED)
    print("retired provider configs left", left); left and fail.append("retired left")
    for dom in HOUSEHOLD + CLOUD:
        c = [c for c in provs.values() if c.get("domain") == dom]
        err = [x.get("last_error") for x in c if x.get("last_error")]
        ok = bool(c) and all(x.get("enabled") for x in c) and not err
        print("provider", dom, "configs", len(c), "enabled", [x.get("enabled") for x in c], "last_error", err)
        ok or (fail.append("provider " + dom) if dom in HOUSEHOLD else cloud.append(dom))
    # library/auth migration failure only: 2.11's "Cache database migration failed: ..., resetting cache"
    # (cache/controller.py) resets a regenerable cache and must not trigger a data restore.
    k = sum(1 for ln in log.splitlines() if "database migration failed" in ln and "cache database migration failed" not in ln)
    print(f"log 'database migration failed' (excl. cache reset): {k}"); k == 0 or fail.append("log database migration failed")
    for needle in [f"removing the stored player {w}" for w in WRAPPERS]:
        k = log.count(needle); print(f"log '{needle}': {k}"); k == 0 or fail.append("log " + needle)
    for needle in NEEDLES_211:
        k = (log + log1).count(needle); print(f"log+log.1 '{needle}': {k}"); k == 0 or fail.append("log " + needle)
    ik = os.path.join(DATA, "sendspin", "identity.key")
    got = hashlib.sha256(open(ik, "rb").read()).hexdigest()[:16] if os.path.isfile(ik) and os.path.getsize(ik) else "missing"
    print("sendspin identity.key", "unchanged" if got == IDKEY else "CHANGED/" + got); got == IDKEY or fail.append("sendspin identity")
    ps = json.load(open(os.path.join(DATA, "sendspin", "pairing_store.json")))   # missing file raises -> FAIL
    rec = sum(1 for r in (ps.get("records") or {}).values() if not str(r.get("owner") or "").startswith("guest-"))
    appr, staged = len(ps.get("trusted_unpaired_clients") or {}), len(ps.get("staged_pairing_psks") or {})
    print(f"sendspin pairings: records {rec} (baseline {BP_REC}), approvals {appr} (baseline {BP_APPR}),"
          f" staged {staged} (baseline {BP_STAGED}, informational)")
    (rec >= BP_REC and rec + appr >= BP_REC + BP_APPR) or fail.append("sendspin pairings")
except Exception as e:
    fail.append(repr(e))
if fail and any(t in x.lower() for x in fail for t in TORN):
    print("MA_211_CONTENTS_INCONCLUSIVE " + "; ".join(fail)); raise SystemExit(3)
if cloud:
    print("CLOUD_SOURCES_DEGRADED " + ",".join(cloud) + " (record + notify; re-read after the settle; owner decides)")
print("MA_211_CONTENTS_OK" if not fail else "MA_211_CONTENTS_FAIL " + "; ".join(fail))
raise SystemExit(1 if fail else 0)
PY
  CRC=$?
  case "$S" in /private/tmp/ma211-post.*) rm -rf "$S";; esac   # settings.json holds MA's encryption_key; auth.db the JWT secret
  echo "contents try=$TRY rc=$CRC"
  [ "$CRC" = 3 ] || break
  [ "$TRY" = 4 ] || sleep 60
done
echo "CONTENTS_FINAL rc=$CRC"
[ "$CRC" = 3 ] && echo "STOP_CONTENTS_INCONCLUSIVE (operator decides: wait + re-run, cold read, or section 5; never automatic)"
```
- PASS = CONTENTS_FINAL rc=0, with the last python line MA_211_CONTENTS_OK.
- rc 1 = FAIL -> after one 3-minute settle, section 5. EXCEPTION: `MA_211_CONTENTS_FAIL baselines not exported` is an
  instrument/paste slip, not a verdict on the upgrade: re-export the 3.0d/IDKEY values from the window log and re-run 4.2.
  Never route it to section 5.
- rc 3 after the 4th try = STOP_CONTENTS_INCONCLUSIVE: the operator decides (see INCONCLUSIVE above). Not a section 5
  by itself.
- A `CLOUD_SOURCES_DEGRADED` line with rc 0 = record, not a rollback (see RECORD above).
- Tolerances: tracks/albums may DROP up to 5% (2.11 merges duplicates; claim UNVERIFIED); playlists may only grow.
- Logs: the log rotates per boot (.log.1 = previous run). The absence needles that also exist in 2.10.16 read the
  current boot only; the expected removal and the three 2.11-only needles read both logs.
- The two DISABLED wrappers (up6ab630e414bcc87c3fa049a18b9b04b7, upbb7e087142461500f53124a55f3f3c8c) each have a protocol
  child and convert; they are not checked.

**4.3 CONTENTS ASSERTION (MCP endpoints refuse anonymous use).** The same unauthenticated POST (JSON body, no
Authorization, no Origin) goes to the new builtin `/mcp` and to the community fastmcp_server's `/mcp/v1`:
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
# NOT `for path in ...`: in zsh `path` is the array tied to PATH (curl would vanish and no code would print).
for ep in /mcp /mcp/v1; do c=$(curl -s -m 5 -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' --data '{}' "http://192.168.55.29:8095$ep"); echo "MCP_POST $ep ${c:-NONE}"; done
```
- **Instrument rule first:** a value that is not a 3-digit code, or is `000`/`NONE`, is an INSTRUMENT FAILURE, not a
  result. Re-run the block once; if it persists print `STOP_MCP_PROBE_INCONCLUSIVE` and the operator decides. Positive
  control: `/mcp/v1` must return a real code (401 today, 404 if the community provider is not installed yet).
- **`/mcp` (builtin `mcp_server`):**
  - **PASS = 401.** Source: non-POST returns 405 before auth; a POST without a bearer token returns 401 after the Origin
    check, and an absent Origin is allowed.
  - **2xx = FAIL** (unauthenticated MCP on the LAN). Disable `mcp_server` in MA Settings > Providers (it is
    `allow_disable`) and report. This is not a rollback.
  - **Any other code** (404 = the builtin did not mount, 403 Origin, 503 "Setup required", 415, 406) = record. Not
    a rollback.
- **`/mcp/v1` (community fastmcp_server v2.4.0, kept by operator GO):**
  - **2xx = FAIL:** disable `fastmcp_server` in MA Settings > Providers and report. Not a rollback.
  - **401/403/404 or any other code** = record. 404 also means "not installed yet", which matches the 4.8 provider check.
- Baselines 2026-12-17 on 2.10.16, re-measured by the coordinator with this exact zsh loop: `MCP_POST /mcp 404` (absent),
  `MCP_POST /mcp/v1 401`.

**4.4 CONTENTS ASSERTION (Alexa path).** The skill API still serves the de-DE intent set that MA's Alexa provider reads. The
measure: `curl -s -m 5 http://192.168.55.29:5000/alexa/intents | python3 -c "import sys,json;print(len(json.load(sys.stdin)['intents']))"`.
It must equal BASE_INTENTS (27 on 2026-12-17). FAIL shapes: connection refused (skill container down), a JSON error (HTML error
page), 0.

**4.5 CONTENTS ASSERTION (HA integration loaded, entities available).** Run it after the 3-minute settle. It is read-only
(`--no-reload`) and judges HA's own reload after the disconnect. The registry count in 4.6 cannot see a failed load: rows
persist through `setup_retry`.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/lib/ha-integration-gate.py compare --snapshot /private/tmp/ma211-ha-snap.json --settle 300 --no-reload --json > /private/tmp/ma211-ha-cmp.out; HRC=$?; tail -3 /private/tmp/ma211-ha-cmp.out; echo "ha gate rc=$HRC"
python3 -I - $HRC /private/tmp/ma211-ha-cmp.out <<'PY'
import json, sys
rc, out = int(sys.argv[1]), sys.argv[2]
EXPECTED_GONE = {"media_player.master_bedroom_techodot_2", "button.master_bedroom_techodot_favorite_current_song_2"}
VOICE = {"media_player.home_assistant_voice_09c778_media_player_2",   # hass_players: flaps without MA (06:36Z 2026-12-17)
         "button.home_assistant_voice_09c778_media_player_favorite_current_song"}
if rc not in (0, 1):
    print("HA_GATE_PRECONDITION rc", rc); raise SystemExit(2)
rep = json.loads(open(out).readline())
rows = [r for r in rep["regressions"] if r[1] == "music_assistant" and r[2] not in EXPECTED_GONE]
other = sorted({r[1] for r in rep["regressions"] if r[1] != "music_assistant"})
for r in rows: print("MA_ROW", *r)
print("other domains:", other or "none", "| expected-gone rows:", [r[2] for r in rep["regressions"] if r[2] in EXPECTED_GONE])
if rows and all(r[2] in VOICE for r in rows): print("HA_GATE_FAIL_MA_VOICE_ONLY")
else: print("HA_GATE_FAIL_MA" if rows else ("HA_GATE_OTHER_DOMAINS" if other else "HA_GATE_PASS"))
raise SystemExit(1 if rows else 0)
PY
```
Verdicts:
- **HA_GATE_PASS** = PASS.
- **HA_GATE_FAIL_MA** or **HA_GATE_FAIL_MA_VOICE_ONLY** on the first run = re-run this whole block ONCE (another
  `--settle 300`) before routing anything. The pre-stop snapshot is ~30-45 min old, and a slow device reconnect clears
  on the re-run. On the re-run:
  - **HA_GATE_FAIL_MA** (the music_assistant entry is not `loaded`, or an entity that was available is now unavailable
    or gone) = section 5.
  - **HA_GATE_FAIL_MA_VOICE_ONLY** = the only MA rows are the HA Voice `hass_players` entity and its button. Run 4.5b:
    `VOICE_FLAPS_24H_BEFORE_DOWN` >= 1 = it flaps on its own, so record it, not a rollback. 0 = treat as HA_GATE_FAIL_MA
    (section 5).
- **HA_GATE_OTHER_DOMAINS** = record it; not an MA rollback trigger.
- **HA_GATE_PRECONDITION** (rc 2: credentials or API) = STOP and fix, never a pass.
- `compare` waits the full 300 s whenever any regression exists.

**4.5b** History check for the voice entity (read-only GET of HA history for the 24 h before DOWN_AT):
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
# DOWN_AT from the window log (3.0a)
.venv/bin/python3 - "${DOWN_AT:?re-export DOWN_AT from 3.0a}" <<'PY'
import importlib.util, sys, datetime as dt, urllib.parse
spec = importlib.util.spec_from_file_location("hagate", "runbooks/lib/ha-integration-gate.py")
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
ha = g.HA(*g.load_credentials())
E = "media_player.home_assistant_voice_09c778_media_player_2"
down = dt.datetime.fromisoformat(sys.argv[1].replace("Z", "+00:00"))
q = urllib.parse.quote
h = ha.get(f"/api/history/period/{q((down - dt.timedelta(hours=24)).isoformat())}"
           f"?filter_entity_id={E}&end_time={q(down.isoformat())}&minimal_response&no_attributes")
st = [s["state"] for s in (h[0] if h else [])]
flaps = sum(1 for a, b in zip(st, st[1:]) if b == "unavailable" and a != "unavailable")
print("VOICE_FLAPS_24H_BEFORE_DOWN", flaps, "(states read:", len(st), ")")
PY
```
- Shown live 2026-12-17: with DOWN_AT = now it read 1 flap (the 06:36Z one). With DOWN_AT = 06:00Z it read 0. So it can
  return both answers.
- A GateError (credentials or HA API) = STOP and fix, never a pass.

**Shown 2026-12-17** (classifier), all live and read-only except the crafted cases:
- A fresh snapshot compared against now: rc 0, HA_GATE_PASS.
- The same snapshot with a fake available `music_assistant` entity added: rc 1, `MA_ROW entity-gone music_assistant
  media_player.fake_gone_player`, HA_GATE_FAIL_MA.
- With only `media_player.master_bedroom_techodot_2` added: HA_GATE_PASS (expected removal).
- Round 3, on crafted compare outputs:
  - only the two VOICE rows -> HA_GATE_FAIL_MA_VOICE_ONLY (rc 1);
  - VOICE plus one Show row -> HA_GATE_FAIL_MA;
  - a non-MA domain only -> HA_GATE_OTHER_DOMAINS (rc 0);
  - rc 2 -> HA_GATE_PRECONDITION.

The two `_2` techodot entities are unavailable today, so they are not in the snapshot's available set at all.

**4.6 CONTENTS ASSERTION (HA entity ids).** The six wrapper unique_ids are still registered to HA's `music_assistant`
integration. This read-only check runs in the HA pod after 4.5, so HA has reconnected and saved the registry:
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
H=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=home-assistant --field-selector=status.phase=Running -o name | head -1)
if [ -z "$H" ]; then echo STOP_NO_HA_POD; else
kubectl exec -n "${NS:?}" "$H" -c app -- python3 -c "
import json
r=json.load(open('/config/.storage/core.entity_registry'))['data']['entities']
ids={'up1882a21f','up2075a2c1','up33533710','up764fc4f3','up7af9f333','up7dd301e8'}
m=[e for e in r if e['platform']=='music_assistant' and e['unique_id'] in ids and not e.get('disabled_by')]
gone=[e['entity_id'] for e in r if e['platform']=='music_assistant' and e['unique_id'].startswith('upe5ce1aa6')]
print('HA_WRAPPER_IDS', len(m), 'upe5ce1aa6_left', gone)"; echo "exec rc=$?"; fi
```
- PASS = HA_WRAPPER_IDS 6. On 2026-12-17 it printed "HA_WRAPPER_IDS 6 upe5ce1aa6_left [button..._2, media_player..._2]".
  With one id replaced by a bogus one, the same command printed 5, so it CAN fail.
- upe5ce1aa6_left is informational, never a FAIL. It is [] once HA has removed the device, and the old ids before that.
- STOP_NO_HA_POD, a non-zero exec rc, or no `HA_WRAPPER_IDS` line = the instrument failed. Re-run the block; this is
  NOT a section-5 FAIL.

**4.7 Sidecar invariant** (po-token still loopback-only, `docs/sops/music-assistant.md` Example B), with a positive
control:
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
P=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server --field-selector=status.phase=Running -o name | head -1)
HIP=$([ -n "$P" ] && kubectl get "$P" -n "${NS:?}" -o jsonpath='{.status.hostIP}')
if [ -z "$HIP" ]; then echo STOP_NO_HIP; else
  printf 'control: '; curl -s -m 3 -o /dev/null -w '%{http_code}\n' "http://$HIP:8095/info"
  curl -s -m 3 "http://$HIP:4416/ping" >/dev/null && echo EXPOSED || echo not-exposed
fi
```
- PASS = "control: 200" AND "not-exposed". Without the 200, "not-exposed" proves nothing (wrong IP, routing).
- STOP_NO_HIP = no pod or no host IP was read: re-run, never a pass.

**4.8 Functional (attended, operator).** Takes about 10 minutes. Checks 1-3 and 5 must PASS; 6 and 7 are recorded.
1. In the MA UI, play a radio station to `Kitchen Show` (Sendspin path) and confirm audio.
2. Say "Alexa, spiele Musik von Music Assistant" (or the household's usual utterance) on `Kids Echo Dot` and confirm audio.
3. In HA, start playback of a radio station on `media_player.show_kitchen` (HA -> MA play_media path, 1.4) and confirm audio.
4. In MA Settings > Providers, check `fastmcp_server`: it shows installed, OR a "could not install" reason. Record either.
   Not-installed is NOT a rollback trigger (no consumer, 1.2).
5. **Voice "play" on a satellite.** With no group playing, say the household's usual "play <a radio station / artist>"
   phrase to a voice satellite (e.g. the Kitchen Show). This exercises the HA `voice_play_media` automation ->
   `music_assistant.play_media` on the speaking satellite's MA player. PASS = audio on that satellite.
6. **"Add to queue" while a group plays** (record only). Start the downstairs sync group from the MA UI. Then ask a
   satellite that is a member of that group to add a track to the queue. At server schema >= 107, HA's `play_media`
   targets the picked player instead of its active group queue (1.4). Record where the track lands:
   - `group` = the old behaviour;
   - `own-queue` = the accepted routing change;
   - `fail` = nothing happened.

   It is not a rollback trigger by itself; the owner decides whether the automation needs a follow-up.
7. **"Move the music" (record only).** Two live HA automations call `music_assistant.transfer_queue` (read 2026-12-17):
   `voice_media_transfer` ("Voice - move the music to another speaker": the Shows, Echos, HA Voice, the hi-fi AUX and
   the downstairs/upstairs/uberall groups; `continue_on_error: true`) and `music_follow_mover` (follow-me). HA's MA routing changes at server schema
   >= 107 (1.4), and nothing above exercises transfer_queue. With music playing on one Show, say the household's "move
   the music to <another room>" phrase and record where it plays: `ok` (it moved), `fail` (it did not). Not a rollback
   trigger by itself; a fail is reported to the owner. (Follow-me itself was switched off by the outage, 2.4b.)

Record one line in the window log:
`LISTEN kitchen_show=<ok|fail> kids_echo_dot=<ok|fail> ha_show_kitchen=<ok|fail> fastmcp=<installed|reason> voice_play=<ok|fail> group_add_queue=<group|own-queue|fail> move_music=<ok|fail>`.
Any fail in checks 1-3 or 5 = section 5.

CONTROL: metric kube_deployment_status_replicas_available - `kube_deployment_status_replicas_available{namespace="home-automation",deployment="music-assistant-server"}` must read 1 for the 10 min after ROLLED_AT (0 = pod not Ready; an empty result means the instrument is broken, not a pass).
CONTROL: metric kube_pod_container_status_restarts_total - `increase(kube_pod_container_status_restarts_total{namespace="home-automation",pod=~"music-assistant-server-.*"}[10m])` must be 0 for every container of the new pod, read 10 min after ROLLED_AT (a crash-looping `app` after a failed migration shows here before the pod goes NotReady). This increase() cannot see a restart that happened before the new pod's first scrape: 4.1's restartCount read is the authoritative restart gate, this line corroborates it.

After everything above PASSES: run 3.4.

## 5) Rollback

**Class backup-restore.** A pin revert alone is NOT a rollback (1.3(d)): 2.10.16 would stamp schema 58 over a 76-shaped
library.db and would read the split settings.json as unknown shapes.

Trigger: any section 4 FAIL that persists after one 3-minute settle, a failed listening test, or HR `False` with a
crash-looping app. Do not debug in place. Rung 1 applies only BEFORE 3.4. After 3.4 a regression is a new decision, not this
plan. Helm cannot interfere: the pushed spec has retries 0, so no remediation rollback runs.

**Rung 1 - file restore from `/data/pre-2.11.0`, then revert the pin (the normal path).** Six invocations (shell contract,
section 3).

**R1-a** Node for the restore pod; freeze Flux and stop MA so nothing writes /data.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
# RS_NODE: MA_NODE from the window log (2.10.16 cached there); otherwise a node whose image cache holds it
RS_NODE=${MA_NODE:-$(kubectl get nodes -o json | python3 -c "
import sys,json
w='ghcr.io/music-assistant/server:2.10.16'
print(next((n['metadata']['name'] for n in json.load(sys.stdin)['items'] if any(w in i.get('names',[]) for i in n['status'].get('images',[]))),''))")}; echo "RS_NODE=${RS_NODE:-<none>}"
flux suspend helmrelease music-assistant-server -n "${NS:?}"; SURC=$?; echo "suspend rc=$SURC"
[ "$SURC" = 0 ] && kubectl scale deployment/music-assistant-server -n "${NS:?}" --replicas=0 && \
  kubectl wait --for=delete pod -l app.kubernetes.io/name=music-assistant-server -n "${NS:?}" --timeout=180s
echo "MA_PODS=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o go-template='{{len .items}}')"
```
- PASS = `suspend rc=0` AND `MA_PODS=0`. Record RS_NODE.
- `suspend rc` not 0 = nothing was scaled (the chain stops): re-run R1-a; a scale under a live HR could be undone by
  the next helm upgrade.
- RS_NODE `<none>` = pick any node from `kubectl get nodes` and accept a ~760 MB pull (R1-b then needs a second run of
  its wait loop).
- Every scale here happens while the HR is suspended, so whatever `spec.driftDetection` the HR carries at window time
  (helm-drift-detection P1 may have added it) cannot undo it.

**R1-b** One-off restore pod on the same PVC, applied ONLY when no MA pod exists. RWO would allow it next to a running MA on
the same node, and it moves files out from under MA.
- It moves the 2.11 artefacts aside into a timestamped forensic dir and never deletes anything.
- It restores the DBs, settings, sendspin, cache.db, collage_images AND the runtime state backed up in 3.0e (.alexa,
  playlists, playlist_metadata_images, audible_auth_*, webrtc_*.pem). A file 2.11 created that the backup lacks (e.g. a
  new audible_auth file) is moved aside, not restored.
- `diff -r` (present in the image, /usr/bin/diff) checks the restored dirs under set -e.
- Rehearsed 2026-12-17 (round 2) under /bin/dash, on a streamed copy dressed with 2.11 artefacts (frontmatter
  restore_proof):
  - RESTORE_DONE, after which the 3.0f proof read RESTORE_PROOF_OK, extras 18 files mismatched none;
  - an emptied backup file -> exit 1 before the forensic dir exists;
  - an unreadable backup file -> exit 1 at the copy (PHASE=Failed -> Rung 2).
- The earlier `test -s a && test -s b && test -s c` line did NOT abort: under `set -e` only the LAST test of an && list
  aborts (shown under dash).
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
# RS_NODE from the window log (R1-a)
N=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server -o go-template='{{len .items}}')
echo "RS_NODE=${RS_NODE:-<none>} MA_PODS=${N:-<read failed>}"
if [ -z "$RS_NODE" ]; then echo STOP_NO_RS_NODE
elif [ "$N" != 0 ]; then echo STOP_MA_STILL_RUNNING
else
sed "s/__NODE__/$RS_NODE/" <<'YAML' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: ma-restore-pre-2-11-0
  namespace: home-automation
spec:
  restartPolicy: Never
  terminationGracePeriodSeconds: 5
  nodeSelector:
    kubernetes.io/hostname: __NODE__
  containers:
    - name: restore
      image: ghcr.io/music-assistant/server:2.10.16
      imagePullPolicy: IfNotPresent
      command: ["/bin/sh", "-c"]
      args:
        - |
          set -eu
          cd /data
          for f in settings.json library.db auth.db .cache/cache.db sendspin/identity.key sendspin/pairing_store.json; do
            test -s "pre-2.11.0/$f"
          done
          RB=post-2.11.0-rollback-$(date +%s)
          mkdir "$RB" "$RB/.cache"
          for f in settings.json settings.json.backup settings.json.pre-player-split library.db library.db-wal library.db-shm library.db.backup auth.db auth.db-wal auth.db-shm audio_analysis.db audio_analysis.db-wal audio_analysis.db-shm community_providers sendspin .alexa playlists playlist_metadata_images audible_auth_*.json webrtc_*.pem; do
            if [ -e "$f" ]; then mv "$f" "$RB"/; fi
          done
          for f in cache.db cache.db-wal cache.db-shm community_deps collage_images; do
            if [ -e ".cache/$f" ]; then mv ".cache/$f" "$RB/.cache/"; fi
          done
          cp -a pre-2.11.0/settings.json pre-2.11.0/library.db pre-2.11.0/auth.db pre-2.11.0/sendspin .
          cp -a pre-2.11.0/.cache/cache.db pre-2.11.0/.cache/collage_images .cache/
          for f in pre-2.11.0/.alexa pre-2.11.0/playlists pre-2.11.0/playlist_metadata_images pre-2.11.0/audible_auth_*.json pre-2.11.0/webrtc_*.pem; do
            if [ -e "$f" ]; then cp -a "$f" .; fi
          done
          for f in .alexa playlists playlist_metadata_images; do
            if [ -e "pre-2.11.0/$f" ]; then diff -r "pre-2.11.0/$f" "$f"; fi
          done
          for f in library.db auth.db .cache/cache.db; do
            if [ -s "pre-2.11.0/$f-wal" ]; then cp -a "pre-2.11.0/$f-wal" "$f-wal"; fi
          done
          for f in settings.json library.db auth.db .cache/cache.db sendspin/identity.key sendspin/pairing_store.json; do
            cmp "pre-2.11.0/$f" "$f"
          done
          diff -r pre-2.11.0/.cache/collage_images .cache/collage_images
          echo RESTORE_CMP_OK
          echo "FORENSIC_DIR=/data/$RB"
          ls -la /data /data/.cache
          echo RESTORE_DONE
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: music-assistant-config
YAML
PH=""; for i in $(seq 1 60); do PH=$(kubectl get pod ma-restore-pre-2-11-0 -n "${NS:?}" -o jsonpath='{.status.phase}'); case "$PH" in Succeeded|Failed) break;; esac; sleep 5; done; echo "PHASE=$PH"
kubectl logs ma-restore-pre-2-11-0 -n "${NS:?}" | grep -E '^(RESTORE_CMP_OK|FORENSIC_DIR|RESTORE_DONE)'
fi
```
- PASS = PHASE=Succeeded and all three lines. Record FORENSIC_DIR.
- **The restore is proven byte-exact BEFORE MA starts:** under `set -eu`, `cmp` of settings.json, library.db, auth.db,
  .cache/cache.db, sendspin/identity.key and sendspin/pairing_store.json against `pre-2.11.0`, and `diff -r` of
  .cache/collage_images (plus the runtime-state dirs above). Any difference ends the pod `Failed` (Rung 2) with no
  RESTORE_DONE. `cmp` is GNU diffutils 3.10 at /usr/bin/cmp in server:2.10.16 (read in-pod 2026-12-17). This matters
  because the post-start confirm below can only be judged against a moving target: 2.10.16 purges playlog rows older
  than 90 days and rows of removed items on the cleanup after its first provider sync (INITIAL_SYNC_DELAY 10 s,
  `_handle_sync_completion_check`).
- Round 4 rehearsal under /bin/dash on a synthetic fixture: correct restore -> RESTORE_CMP_OK + RESTORE_DONE; a `cp`
  wrapper that appended one byte to the restored library.db -> exit 1 at `cmp`, no RESTORE_DONE; one collage file
  changed in the restored dir -> exit 1 at `diff -r`.
- STOP_MA_STILL_RUNNING / STOP_NO_RS_NODE / `MA_PODS=<read failed>` = nothing applied: back to R1-a.
- Shown with stub `kubectl` (2026-12-17), with no apply on any STOP path:
  - MA_PODS 1 -> STOP_MA_STILL_RUNNING;
  - an empty count -> STOP_MA_STILL_RUNNING;
  - no node -> STOP_NO_RS_NODE;
  - MA_PODS 0 -> apply, then the phase loop.
- PHASE=Failed = Rung 2 (the backup is unusable).
- Still Pending/Running after 300 s = `kubectl describe pod`, resolve attach/pull, then re-run only the PH loop line.
  Never start MA meanwhile.
- After PASS: `kubectl delete pod ma-restore-pre-2-11-0 -n home-automation --wait=true`.

**R1-c** Revert the tag but KEEP retries 0 until the confirm passes. A failed 2.10.16 upgrade under retries 3 would be
"remediated" by rolling back to the last deployed revision, which may be 2.11.1. Subshell; same W guard and ownership gate
as 3.2.
```bash
cd /private/tmp   # never the shared checkout
( REPO=/Volumes/MacOffload/code/cberg-home-nextgen
  F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
  BSUBJ='feat(music-assistant): server 2.10.16 -> 2.11.1 (plan music-assistant-server-2.11.0)'
  SUBJ='revert(music-assistant): server 2.11.1 -> 2.10.16, keep upgrade retries 0 (plan music-assistant-server-2.11.0 Rung 1)'
  if [ -z "$W" ] || [ ! -e "$W/.git" ]; then
    git -C "$REPO" fetch -q origin && W=$(mktemp -d /private/tmp/ma211-wt.XXXXXX) && \
      git -C "$REPO" worktree add -q --detach "$W" origin/main || { echo STOP_NO_W; exit 1; }
    echo "W_RECREATED=$W"
  fi
  : "${W:?STOP_NO_W}"; echo "W=$W"
  git -C "$W" fetch -q origin && git -C "$W" checkout -q --detach origin/main && \
    [ -z "$(git -C "$W" status --porcelain)" ] || { echo STOP_W_NOT_CLEAN; exit 1; }
  B=$(git -C "$W" log -1 --format=%H --grep '^feat(music-assistant): server 2\.10\.16 -> 2\.11\.1' origin/main -- "$F")
  [ -n "$B" ] && [ "$(git -C "$W" log -1 --format=%s "$B")" = "$BSUBJ" ] && \
    [ "$(git -C "$W" show --name-only --format= "$B")" = "$F" ] || { echo STOP_BUMP_NOT_FOUND; exit 1; }
  echo "BUMP_SHA=$B (window log: ${BUMP_SHA:-not set})"
  git -C "$W" revert --no-commit "$B" && \
    sed -i '' '/^      strategy: rollback$/{n;s/^\(      retries: \)3$/\10/;}' "$W/$F" && \
    git -C "$W" commit -q -m "$SUBJ" -m "Data restored from /data/pre-2.11.0 first. Retries restored after the rollback is confirmed." -- "$F" && \
    [ "$(git -C "$W" diff --numstat origin/main HEAD)" = "$(printf '1\t1\t%s' "$F")" ] && \
    [ "$(grep -c 'tag: 2.10.16$' "$W/$F")" = 1 ] && \
    [ "$(grep -A1 '^      strategy: rollback$' "$W/$F" | tail -1)" = '      retries: 0' ] || \
    { echo STOP_REVERT_NOT_AS_EXPECTED; git -C "$W" revert --abort 2>/dev/null; git -C "$W" reset -q --hard origin/main; exit 1; }
  ours() { [ "$(git -C "$W" rev-list --count origin/main..HEAD)" = 1 ] && \
           [ "$(git -C "$W" diff --name-only origin/main HEAD)" = "$F" ] && \
           [ "$(git -C "$W" log -1 --format=%s)" = "$SUBJ" ]; }
  n=0
  until ours && git -C "$W" push -q origin HEAD:main; do
    ours || { echo STOP_COMMIT_NOT_OURS; exit 1; }
    n=$((n + 1)); [ "$n" -lt 3 ] || { echo PUSHED=NO; exit 1; }
    echo "push rejected ($n)"
    git -C "$W" pull -q --rebase origin main || { echo REBASE_CONFLICT; git -C "$W" rebase --abort; exit 1; }
  done
  echo "PUSHED=1 REVERT_SHA=$(git -C "$W" rev-parse HEAD) REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
) && { flux reconcile source git flux-system -n flux-system --timeout=60s; echo "source reconcile rc=$? (informational)"; }
```
- PASS = `PUSHED=1 ... REVERTED_AT=<ts>`. The net diff against main is the tag line only (1 1); retries stays 0.
- Any STOP_* / PUSHED=NO / REBASE_CONFLICT = STOP. Replicas stay 0 and the HR stays suspended; the data is already
  restored and safe. Resolve with the operator, then repeat R1-c.
- Rehearsed 2026-12-17 (round 3), this exact block in the 3.2 scratch rehearsal, with the bump on main:
  - PUSHED=1, and main read `tag: 2.10.16` with `retries: 0` after `strategy: rollback`;
  - a second run -> STOP_REVERT_NOT_AS_EXPECTED, nothing pushed.

**R1-d** Gate: the Kustomization must have applied the REVERTED HR spec before Flux resumes or anything scales up.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
T=""; for i in $(seq 1 40); do T=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.values.controllers.music-assistant-server.containers.app.image.tag}'); [ "$T" = 2.10.16 ] && break; [ "$i" = 15 ] && flux reconcile kustomization music-assistant-server -n "${NS:?}" --with-source --timeout=90s; sleep 10; done; echo "HR_TAG=$T"
```
- PASS = HR_TAG=2.10.16. The fallback reconcile carries --timeout=90s and its exit code is ignored (see 3.3a). Worst
  case ~530 s, under the 600 s tool cap.
- HR_TAG=2.11.1 = STOP: replicas stay 0; re-run this block. Never continue on 2.11.1.

**R1-e** Resume (blocks until helm has upgraded with the reverted values), then verify the rendered image before scaling.
T is re-read here.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
T=$(kubectl get hr music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.values.controllers.music-assistant-server.containers.app.image.tag}'); echo "HR_TAG=${T:-<read failed>}"
[ "$T" = 2.10.16 ] && flux resume helmrelease music-assistant-server -n "${NS:?}" --timeout=8m && \
  D=$(kubectl get deploy music-assistant-server -n "${NS:?}" -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}') && echo "DEPLOY_APP=$D" && \
  [ "$D" = ghcr.io/music-assistant/server:2.10.16 ] && \
  kubectl scale deployment/music-assistant-server -n "${NS:?}" --replicas=1 || echo STOP_NOT_REVERTED
```
- PASS = DEPLOY_APP=ghcr.io/music-assistant/server:2.10.16, then scaled. This is an &&/|| chain with no `exit`: a failed
  gate blocks the scale without closing the shell.
- STOP_NOT_REVERTED = do not scale by hand, and do NOT assume replicas are 0. During the resume, helm's 3-way merge sets
  replicas back to 1 as part of the upgrade, so a resume that timed out after the template changed may already have a
  pod starting. Read the state before deciding:
  `kubectl get deploy music-assistant-server -n home-automation -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image} replicas={.spec.replicas}{"\n"}'`.
  - 2.10.16 with replicas 1 = go on to R1-f.
  - 2.11.1 with replicas 1 = scale to 0 at once, then call the operator.
  - Anything else = investigate the HR with the operator.

**R1-f** Rollout.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
kubectl rollout status deployment/music-assistant-server -n "${NS:?}" --timeout=420s
```
Leave the forensic dir `/data/post-2.11.0-rollback-<ts>/` and `/data/pre-2.11.0/` in place until the operator decides; they are
the forensic record. Thumbnails (`/data/.cache/thumbnails`, 504 MB, not backed up) stay as 2.11 left them. They are a
regenerable cache; whether 2.10.16 reuses 2.11's thumbnails cleanly is UNVERIFIED.

**Confirm the cluster is back** (on a streamed copy; the in-pod DBs are locked by MA). Paste the 3.0d last line and IDKEY
from the window log above the block.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; NS=home-automation
P=$(kubectl get pod -n "${NS:?}" -l app.kubernetes.io/name=music-assistant-server --field-selector=status.phase=Running -o name | head -1); echo "P=${P:?no running MA pod}"
curl -s -m 5 http://192.168.55.29:8095/info | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['server_version'],d['schema_version'],d['status'])"
set -o pipefail
S=$(mktemp -d /private/tmp/ma211-rb.XXXXXX); chmod 700 $S; mkdir $S/sendspin
for f in library.db-wal library.db auth.db-wal auth.db settings.json sendspin/identity.key sendspin/pairing_store.json; do
  kubectl exec -n "${NS:?}" "${P:?}" -c app -- sh -c "test ! -e /data/$f || cat /data/$f" > $S/$f || echo $f >> $S/COPY_FAIL
done
# the 3.0e backup copy itself (no WAL: written with the sqlite backup API; MA never opens it, so it is not locked)
kubectl exec -n "${NS:?}" "${P:?}" -c app -- cat /data/pre-2.11.0/library.db > $S/pre-library.db || echo pre-library.db >> $S/COPY_FAIL
python3 -I - $S $BASE_TRACKS $BASE_ALBUMS $BASE_PLAYLISTS $BASE_USERS $IDKEY $BASE_NONGUEST $BASE_FAV $BASE_PLAYLOG $BASE_PAIR <<'PY'
import sqlite3, json, os, sys, hashlib, re, time
a_ = sys.argv[2:]
if (len(a_) < 9 or not all(x.isdigit() for x in a_[:4] + a_[6:8]) or not re.fullmatch(r"[0-9a-f]{16}", a_[4])
        or not re.fullmatch(r"[0-9a-f]{8}(,[0-9a-f]{8})*", a_[5]) or not re.fullmatch(r"\d+,\d+,\d+", a_[8])):
    print("MA_ROLLBACK_FAIL baselines not exported"); raise SystemExit(1)
DATA, IDKEY, NONGUEST = sys.argv[1], a_[4], set(a_[5].split(","))
B = dict(tracks=int(a_[0]), albums=int(a_[1]), playlists=int(a_[2]), users=int(a_[3]), fav=int(a_[6]), playlog=int(a_[7]))
BP_REC, BP_APPR, _ = (int(x) for x in a_[8].split(","))
WRAPPERS = ["up1882a21f", "up2075a2c1", "up33533710", "up764fc4f3", "up7af9f333", "up7dd301e8", "upe5ce1aa6"]
MEDIA = {"artist": "artists", "album": "albums", "track": "tracks", "playlist": "playlists", "radio": "radios",
         "audiobook": "audiobooks", "podcast": "podcasts", "genre": "genres"}
fail = []
try:
    if os.path.exists(os.path.join(DATA, "COPY_FAIL")):
        fail.append("COPY_FAIL")
    l = sqlite3.connect(os.path.join(DATA, "library.db"), timeout=5)
    a = sqlite3.connect(os.path.join(DATA, "auth.db"), timeout=5)
    pre = sqlite3.connect(os.path.join(DATA, "pre-library.db"), timeout=5)
    for n, c in (("library", l), ("auth", a), ("pre", pre)):
        q = c.execute("pragma quick_check").fetchone()[0]; q == "ok" or fail.append(n + " copy quick_check " + q)
    v = l.execute("select value from settings where key='version'").fetchone()[0]
    print("library schema", v); v == "58" or fail.append("library schema " + v)
    v = a.execute("select value from settings where key='schema_version'").fetchone()[0]
    print("auth schema", v); str(v) == "5" or fail.append("auth schema " + str(v))
    for t in ("tracks", "albums"):
        n = l.execute(f"select count(*) from {t}").fetchone()[0]
        print(f"{t} {n} (baseline {B[t]})"); abs(n - B[t]) <= max(2, B[t] // 100) or fail.append(t)
    n = l.execute("select count(*) from playlists").fetchone()[0]
    print(f"playlists {n} (baseline {B['playlists']})"); n >= B["playlists"] or fail.append("playlists")
    tabs = lambda db: {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
    col = lambda db, t: [r[1] for r in db.execute(f"pragma table_info({t})")]
    ids = {t: {r[0] for r in l.execute(f"select item_id from {t}")} for t in MEDIA.values() if t in tabs(l)}
    # favourites: every baseline favourite is still one, unless 2.10.16's cleanup removed the item itself
    pre_fav = fav = gone = 0; unliked = []
    for t in MEDIA.values():
        if t in tabs(pre) and "favorite" in col(pre, t):
            live = dict(l.execute(f"select item_id, favorite from {t}")) if t in ids and "favorite" in col(l, t) else {}
            for (i,) in pre.execute(f"select item_id from {t} where favorite = 1"):
                pre_fav += 1
                if i not in ids.get(t, set()): gone += 1
                elif live.get(i) != 1: unliked.append(t)
            fav += l.execute(f"select count(*) from {t} where favorite = 1").fetchone()[0] if live else 0
    print(f"favourites {fav} (baseline {B['fav']}, in the backup copy {pre_fav}; baseline items removed since {gone},"
          f" baseline favourites not favourite now {len(unliked)})")
    pre_fav == B["fav"] or fail.append(f"backup copy favourites {pre_fav}!={B['fav']}")
    unliked and fail.append("favourites lost " + ",".join(sorted(set(unliked))))
    # playlog: every baseline row is still there, unless older than 90 days now or of a removed library item
    cut = int(time.time()) - 90 * 86400
    live_pl = {r[0] for r in l.execute("select id from playlog")}   # missing table (still media_progress) raises -> FAIL
    pre_pl = pre.execute("select id, timestamp, provider, media_type, item_id from playlog").fetchall()
    aged = removed = lost = 0
    for i, ts, prov, mt, item in pre_pl:
        if i in live_pl: continue
        if (ts or 0) < cut: aged += 1
        elif prov == "library" and MEDIA.get(mt) in ids and str(item) not in {str(x) for x in ids[MEDIA[mt]]}: removed += 1
        else: lost += 1
    print(f"playlog {len(live_pl)} (baseline {B['playlog']}, in the backup copy {len(pre_pl)}; baseline rows purged:"
          f" older than 90 d {aged}, removed item {removed}, unexplained {lost})")
    len(pre_pl) == B["playlog"] or fail.append(f"backup copy playlog {len(pre_pl)}!={B['playlog']}")
    lost and fail.append(f"playlog lost {lost}")
    ps = json.load(open(os.path.join(DATA, "sendspin", "pairing_store.json")))   # missing file raises -> FAIL
    rec = sum(1 for r in (ps.get("records") or {}).values() if not str(r.get("owner") or "").startswith("guest-"))
    appr = len(ps.get("trusted_unpaired_clients") or {})
    print(f"sendspin pairings: records {rec} (baseline {BP_REC}), approvals {appr} (baseline {BP_APPR})")
    (rec >= BP_REC and rec + appr >= BP_REC + BP_APPR) or fail.append("sendspin pairings")
    rows = a.execute("select user_id, role from users").fetchall()
    have = {hashlib.sha256(u.encode()).hexdigest()[:8] for u, r in rows if r != "guest"}
    print(f"users {len(rows)} (baseline {B['users']}) non-guest missing:", sorted(NONGUEST - have) or "none")
    (len(rows) >= B["users"] and NONGUEST <= have) or fail.append("users")
    s = json.load(open(os.path.join(DATA, "settings.json")))
    print("player_split_tree", s.get("player_split_tree")); "player_split_tree" in s and fail.append("still split")
    bad = [w for w in WRAPPERS if (s["players"].get(w) or {}).get("provider") != "universal_player"]
    print("wrappers back on universal_player:", 7 - len(bad), "of 7"); bad and fail.append("wrappers " + " ".join(bad))
    ik = os.path.join(DATA, "sendspin", "identity.key")
    got = hashlib.sha256(open(ik, "rb").read()).hexdigest()[:16] if os.path.isfile(ik) and os.path.getsize(ik) else "missing"
    print("sendspin identity.key", "restored" if got == IDKEY else "DIFFERENT"); got == IDKEY or fail.append("sendspin identity")
except Exception as e:
    fail.append(repr(e))
print("MA_ROLLBACK_CONFIRMED" if not fail else "MA_ROLLBACK_FAIL " + "; ".join(fail))
raise SystemExit(1 if fail else 0)
PY
echo "confirm rc=$?"
case "$S" in /private/tmp/ma211-rb.*) rm -rf "$S";; esac
```
- PASS = "2.10.16 65 running" and MA_ROLLBACK_CONFIRMED.
- The byte-exactness of the restore is already proven by R1-b's `cmp` BEFORE MA started. This confirm judges the
  running 2.10.16 against the backup copy row by row, because 2.10.16's first cleanup (10 s after start, then after
  each sync) deletes playlog rows older than 90 days and rows of removed items. Measured 2026-12-17: one row crosses 90
  days between 00:00 and 09:00 local on 2026-12-20, so an exact-count confirm would FAIL a correct restore.
- Users: at least BASE_USERS, and every BASE_NONGUEST hash present (guests that 2.10.16 creates on demand do not fail it).
- Favourites: the backup copy must hold exactly BASE_FAV (it is the 3.0d state); every one of them must still be a
  favourite unless its item was removed by the cleanup. A baseline favourite on an item that still exists but is no
  longer favourite = `favourites lost` (or the household un-liked it after REVERTED_AT: record and ask, then decide).
- Playlog: the backup copy must hold exactly BASE_PLAYLOG rows; every one must still be there unless it is older than
  90 days now or belonged to a removed library item. Anything else = `playlog lost <n>`. New rows are fine.
- Sendspin pairings: non-`guest-` records >= the BASE_PAIR records, and records + approvals >= their sum (the 4.2 rule).
- If the ONLY reasons are "copy quick_check" / "malformed" / "not a database" / COPY_FAIL, re-stream (up to 3 times, 60 s
  apart) before treating it as a failed rollback.
- Shown 2026-12-17, round 4 (fresh stream 08:28Z; "live" = that copy, the backup copy = its 3.0e
  `pre-2.11.0/library.db`; this block's python unchanged):
  - restored == backup -> MA_ROLLBACK_CONFIRMED (favourites 1775, playlog 198, purged 0/0/0, pairings 10/1);
  - one playlog row made 91 days old (in both) and purged in live -> CONFIRMED, "older than 90 d 1";
  - a library-provider track and its playlog row removed in live -> CONFIRMED, "removed item 1";
  - a favourite track item removed in live -> CONFIRMED, "baseline items removed since 1";
  - the newest playlog row deleted in live -> `MA_ROLLBACK_FAIL playlog lost 1`;
  - a favourite track un-liked in live -> `favourites lost tracks`;
  - pairing_store.json records emptied -> `sendspin pairings` (the round-3 confirm passed this);
  - the backup copy with one favourite cleared -> `backup copy favourites 1774!=1775`;
  - the real-2.11.0-migrated fixture of 4.2 as live -> `library schema 76; auth schema 6; favourites lost
    albums,artists,audiobooks,playlists,radios,tracks; OperationalError('no such table: playlog')`;
  - the old 8-value call -> "baselines not exported".
  - Round 2: a changed identity key -> "sendspin identity".

Then:
- Re-run 4.5 (HA integration gate compare against the warm 2.x snapshot). 4.6 alone cannot see a failed integration load
  (registry rows persist through setup_retry), and HA must reconnect to a schema-65 server here. 2.11-era entities that
  go away again (per-player queue switches) are expected and are record-only, not a FAIL.
- Re-run 4.6. PASS = HA_WRAPPER_IDS 6. The upe5ce1aa6 entities are not expected back: they were stale, non-live rows before
  the change (1.1).
- Re-run 4.4.
- Re-run functional checks 1-3 of 4.8.

**After the confirm passes:** restore `retries: 3` with the 3.4 procedure (3.4a deployed-release gate first, then 3.4b in
the worktree, 3.4c, and 3.4d to remove the worktree). Its sed reads `retries: 0` in the reverted file as well, and its
subject reads "... after rollback to 2.10.16 ..." (derived from the tag on main).

**Rung 2 - `/data/pre-2.11.0` unusable** (the restore pod ends `Failed` on the `test -s` loop, or the confirm fails on data).
With the HR still suspended, replicas 0 and no restore pod, revert the volume to snapshot `music-assistant-pre-2-11-0`. The
snapshot is application-consistent: it was taken cold after `sync`, and it already contains `/data/pre-2.11.0`. Steps:
1. Read the VolumeAttachment tickets first (read-only):
   `kubectl get volumeattachments.longhorn.io music-assistant-config -n storage -o jsonpath='{range .spec.attachmentTickets.*}{.id} {.type} {.nodeID} {.parameters}{"\n"}{end}'`.
   - Live 2026-12-17: `csi-attacher` on k8s-nuc14-01, plus the stale `snapshot-controller` ticket on k8s-nuc14-02
     (`{"disableFrontend":"any"}`, 1.7).
   - With MA at 0 and no restore pod, only that stale ticket should remain. If anything else holds the volume, STOP and
     call the operator.
   - Whether to clear the stale ticket is the operator's decision (1.7), never improvised here. If the maintenance-mode
     attach in step 3 does not take, stop and ask.
2. Open the Longhorn UI: start `kubectl port-forward -n storage svc/longhorn-frontend 8080:80` with the Bash tool's
   `run_in_background` (a `& PF=$!` would not survive to the next invocation under the shell contract of section 3).
3. Volume `music-assistant-config` -> attach in Maintenance mode.
4. Snapshots -> `music-assistant-pre-2-11-0` -> Revert -> detach.
5. Stop the port-forward: `pkill -f 'port-forward -n storage svc/longhorn-frontend'`, then
   `pgrep -f 'port-forward -n storage svc/longhorn-frontend' || echo PF_STOPPED` must print PF_STOPPED. (Pattern
   checked 2026-12-17 against a dummy process carrying that exact argv: pgrep found it, pkill ended it, PF_STOPPED.)
6. Then R1-c to R1-f of Rung 1.

This was not rehearsed in planning.

**Rung 3 - snapshot unusable.** Restore Backup `music-assistant-pre-2-11-0` (proven Completed and < 6 h old in 3.0g2; URL from
`kubectl get backups.longhorn.io music-assistant-pre-2-11-0 -n storage -o jsonpath='{.status.url}'`). Follow
`docs/sops/backup.md` "Restore from Backup" / "Bind Restored Volume to Application" (a longhorn-static PV with a speaking
name: `docs/sops/longhorn.md`).

Fallback layers MA writes itself: `settings.json.pre-player-split` and `library.db.backup`. Both are now in the forensic dir,
and both are pre-change by the source in 1.3. Use them only if all three rungs fail.
- `library.db.backup` is written by 2.11 on first boot with `shutil.copyfile` of the MAIN file only, after it opened the
  DB, replacing the stale Aug-29 file.
- It is current only if the 3.0a shutdown checkpointed the WAL. Check the `LIBRARY_WAL` line from 3.0d: "absent" or 0 =
  current; a non-zero size = it lacks the WAL content. On today's live stream the main file was 10.4 MB with a 4.4 MB WAL
  beside it, and a main-only copy of that pair lacked the WAL content.
- Not rehearsed.

**After a rollback:** set the plan `status: blocked` with the failing gate's output. Report which gate failed. Do not retry
in the same window.

## 6) Interference notes

- **app-template-5.4.0** edits the chart line of the same `helmrelease.yaml`. Its upgrade is label-only and does NOT roll this
  pod: that plan's 1.4 measured the rendered diff as the `helm.sh/chart` label on top-level metadata only. The conflict is the
  shared file and HelmRelease: the two commits must not interleave, and its fleet gates must not read this HR mid-change.
  It lists this plan reciprocally, reason (a) same file/HR (added and committed with this plan, 2026-12-17).
- **helm-drift-detection** (P1 gives this HR a new generation; P1 must be the window's last HR change) and
  **flux-oci-chart-sources** (a Stage 6 slice rolls longhorn-manager and cilium under the 3.0 backup and the section 5
  restore). Both list `music-assistant-server-2.11.0` reciprocally (committed with this plan, 2026-12-17).
  This plan's own `conflicts_with` entries for them stand: they are real window-level conflicts (same file/HR, and a
  Longhorn/Cilium roll under the backup and rollback).
- **etcd-timeouts-5000-500** (blocked; to be re-planned around per-node reboots / etcd restarts after the Talos roll). An
  etcd restart or a node reboot under the 3.0 cold backup (backup pod attach, Longhorn snapshot + Backup) or under a
  Rung 1/2 restore is a window-level conflict, so this plan lists it in `conflicts_with`, and it lists this plan
  reciprocally (committed with this plan, 2026-12-17); its re-plan must keep that entry.
- **Longhorn-layer plans** (`longhorn-1.13.0`, `longhorn-priority-class-critical`) and Talos node rolls are `exclusive`, so
  they cannot share a slot with this one. A Longhorn engine upgrade between 3.0g1 and a rollback would invalidate Rung 2. Do
  not run this plan in the window after one of those without re-taking 3.0g1/3.0g2.
- **HA plans:** HA is not restarted here.
  - A same-window HA core restart (a `home-assistant` image bump, or any plan with `restarts: [home-assistant]` or
    `needs_reboot: true`) would make 4.5/4.6 ambiguous. Run this plan first and finish its section 4 before such a plan
    starts. That is a run-order note, not a conflict.
  - app-template-5.4.0 B3 does NOT restart HA (label-only). It only carries the voice-link step by the owner rule.
- **Sendspin speakers / Alexa / HA Voice:** MA is down from 3.0a to 3.3 (typically 20-30 min, up to ~45; a second ~25-35
  min outage if Rung 1 runs, open-ended on Rung 2/3; household notice in section 3).
- **voice-support-0.4.0** (draft) declares `ha-voice-pipeline`, which 4.8 checks 5 and 7 use. Run-order note, not a
  conflict: finish this plan's 4.8 before that plan's voice checks start (or the reverse), so a voice fail is
  attributable to one plan.
  Echo Shows on TECHO5 reconnect by themselves. Do not run this during the morning-briefing cron (feedback: no openclaw roll
  during crons). An attended weekend slot (09:00 start) is the intended placement. The Longhorn recurring backup runs at
  23:00 UTC and does not overlap.
- **Step 0 of the same window:** PR #754 is held, so Step 0 must not apply it. If it ever does, the first premise fails and
  this plan stops.
- **Repo corrections to report** (not done here):
  - `docs/sops/music-assistant.md` needs a 2.11 note: `builtin_player`, `universal_player` and `sendspin_source` are gone;
    `fastmcp_server` is a community-catalog download; MA's cache is `/data/.cache` on the PVC; the DBs are
    exclusive-locked, so no in-pod reader can open them.
  - The HR's `MUSIC_ASSISTANT_CACHE_PATH=/cache` / `MUSIC_ASSISTANT_CONFIG_PATH=/config` env vars are dead. The image
    entrypoint passes `--cache-dir /data/.cache`, and the `cache` emptyDir is unused.
  - `ks.yaml` declares the Kustomization in `flux-system`, while the live object is in `home-automation`.
  - The "alexa ma skill architecture" memory should record that the 2.11 Alexa provider calls `/alexa/playback-state` and
    `/ma/control` on the skill, and that it degrades silently without them.
