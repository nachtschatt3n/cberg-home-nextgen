---
plan_id: music-assistant-server-2.11.0
component: music-assistant-server
pr: 754                               # Renovate "feat(container): update ghcr.io/music-assistant/server ( 2.10.16 → 2.11.0 )",
                                      # OPEN, MERGEABLE; diff is exactly the one `tag:` line (gh pr diff 754, 2026-12-17).
kind: image
current: "2.10.16"                    # MEASURED 2026-12-17: deploy/music-assistant-server container app
                                      # ghcr.io/music-assistant/server:2.10.16 (digest sha256:438e425a...), pod 3/3, 0 restarts,
                                      # on k8s-nuc14-01; GET :8095/info -> server_version 2.10.16, schema_version 65.
target: "2.11.0"                      # stable release, published 2026-12-16T21:49Z (gh release view 2.11.0, isPrerelease false).
                                      # Index digest sha256:2cb55dec1724650df3c265bae5a5d9af259a32122b749ec39adbd2a6fb2d43fb
                                      # (ghcr.io, amd64 + arm64, read 2026-12-17).
update_type: minor                    # semver minor, but the app's own notes carry a "Breaking Changes" section and three
                                      # forward-only on-disk migrations (section 1.3).
risk: medium                          # data: forward-only migrations of settings.json, library.db, auth.db (all backed up
                                      # and restore-proven first, section 2.6); behaviour: 9 universal-player wrappers
                                      # dissolved (7 enabled, Echo Shows / TECHO dots / HA Connect AUX among them), three of our
                                      # enabled providers retired, one moved to a downloaded community package.
est_duration_min: 60                  # pre-checks + baselines 10, snapshot + Longhorn backup 10, in-pod copy + restore proof 5,
                                      # push + Recreate + first-boot migrations 8, section 4 gates + listening test 15, slack 12.
needs_reboot: false
touches:
  namespaces: [home-automation, storage]
  resources:                          # every object below verified to EXIST live 2026-12-17 (or stated as created here)
    - helmrelease/music-assistant-server      # git edit: values.controllers.music-assistant-server.containers.app.image.tag
    - deployment/music-assistant-server      # strategy Recreate (measured): the one pod (app, alexa-skill, po-token) is replaced
    - service/music-assistant-server         # LoadBalancer 192.168.55.29 (ports 80/8095/8097/5000/8927); no change, no endpoints ~1 min
    - pvc/music-assistant-config             # RWO longhorn-static; MIGRATED FORWARD on first boot (rollback class)
    - volume.longhorn.io/music-assistant-config   # ns storage; attached/healthy, 2 replicas
    - snapshot.longhorn.io/music-assistant-pre-2-11-0   # ns storage; CREATED by 2.5 (absent 2026-12-17)
    - backup.longhorn.io/music-assistant-pre-2-11-0     # ns storage; CREATED by 2.5 from that snapshot (absent 2026-12-17)
    - httproute/music-assistant-server       # envoy-internal; unchanged, routes to the restarted pod
    - httproute/music-assistant-sendspin     # unchanged
    - httproute/music-assistant-alexa-api    # envoy-external (public edge); unchanged, Alexa skill API unreachable during Recreate
    - httproute/music-assistant-alexa-stream # envoy-external; unchanged
  shared: [longhorn, home-assistant-smarthome, alexa-public-edge, sendspin-speakers]
                                      # longhorn: RWO detach/attach of music-assistant-config + one snapshot/backup.
                                      # home-assistant-smarthome: HA's music_assistant integration (15 media_player entities)
                                      #   and hass_players reconnect; HA is NOT restarted.
                                      # alexa-public-edge: the two envoy-external routes serve nothing for ~1 min.
                                      # sendspin-speakers: Echo Shows / HA Voice / HA Connect AUX drop audio during the roll.
depends_on: []
conflicts_with:
  # window-level conflicts only (narrowed rule 2026-12-14); ordering-only overlaps are in touches.shared
  - app-template-5.4.0                # (a) same HelmRelease/file: music-assistant-server/app/helmrelease.yaml chart version line
                                      #     (B-batch member); both roll this pod and section 4 cannot be judged mid-batch
exclusive: false
security_ref: null                    # dispatched with no security driver. See section 1.6 for a related accepted finding.
capability_change: true               # NOT a same-behaviour bump: a builtin MCP server endpoint is added, the enabled fastmcp_server
                                      # provider is downloaded at runtime from a third-party GitHub repo (community catalog),
                                      # three enabled providers are retired, guest role loses player control, universal-player
                                      # wrappers are dissolved. Operator GO required.
rollback_class: backup-restore        # 2.10.16 cannot read the split settings.json and does NOT guard against a NEWER library
                                      # schema (source, section 1.3): a pin revert alone runs old code on migrated data.
backup_gate: "2.5 + 2.6, both BEFORE the tag edit is pushed: (a) a named Longhorn snapshot music-assistant-pre-2-11-0 on volume music-assistant-config with readyToUse=true, PLUS a Longhorn Backup CR music-assistant-pre-2-11-0 (spec.snapshotName music-assistant-pre-2-11-0, label backup-volume=music-assistant-config) in state Completed whose status.backupCreatedAt is < 6 h old (script prints BACKUP_OK, exit 0); (b) the in-pod file backup /data/pre-2.11.0/ (library.db + auth.db via the sqlite online-backup API, settings.json, sendspin/) written by the 2.6 script, which prints BACKUP_WRITTEN and refuses (exit 1, BACKUP_DIR_EXISTS) to overwrite an earlier copy."
restore_proof: "2.6 proof script, run in-pod immediately after the backup and before the push: opens /data/pre-2.11.0/library.db and auth.db read-only and requires PRAGMA integrity_check = ok on both, library schema version 58, auth schema_version 5, tracks/albums/artists/playlists/radios/playlog and users each within max(2, 1 percent) of the live DB (and non-zero, radios excepted), settings.json parseable with the live provider count, a player count within 2 of live and NO player_split_tree key, and sendspin/pairing_store.json present => RESTORE_PROOF_OK exit 0. Shown to FAIL 2026-12-17 on a scratch copy: playlists emptied (RESTORE_PROOF_FAIL playlists), version set to 76 (library schema 76), file truncated (database disk image is malformed), pre-existing backup dir (BACKUP_DIR_EXISTS). RESTORE_PROOF_FAIL is NO-GO. It proves the copy is complete and at the pre-change schema; the copy-back itself (section 5 Rung 2) is a file move and was not rehearsed."
finding_refs: []                      # policy-cli finding list --grep music-assistant (2026-12-17): no version finding for
                                      # 2.11.0 exists (F-2eb36da8 is the chart 5.4.0 row, owned by app-template-5.4.0).
                                      # F-f9225a81 (lockstep monitor, Oct) is addressed in 1.4 but not owned here.
review: null
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/music-assistant.md
  - docs/sops/longhorn.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-17"
premises:
  - id: live-image-is-2.10.16
    why: "current: claims 2.10.16. If Step 0 or a hand merge of PR 754 already moved it, the migrations have run and the backup in 2.6 would capture MIGRATED data - STOP and re-plan."
    run: kubectl get deploy music-assistant-server -n home-automation -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}'
    expect_exact: "ghcr.io/music-assistant/server:2.10.16"
  - id: repo-pin-is-2.10.16
    why: "Step 3 edits exactly this line; if it already reads 2.11.0 the plan is stale."
    run: "grep -c 'tag: 2.10.16$' kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml"
    expect_exact: "1"
  - id: helmrelease-ready
    why: "Never stack a bump on a failing release (remediation rollback retries would mask the cause)."
    run: kubectl get helmrelease music-assistant-server -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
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
    why: "2.5 creates this snapshot; an existing one means an earlier attempt ran and its state must be understood first."
    run: kubectl get snapshots.longhorn.io -n storage -o name | grep -c music-assistant-pre-2-11-0
    expect_exact: "0"
---

# music-assistant-server: 2.10.16 -> 2.11.0 (forward-only config/library migration, three of our providers retired)

## 1) Summary & why held

**Held** because the release notes carry a `### ⚠ Breaking Changes` section. The dispatch named two items; the release lists
**four**, and the source diff shows the larger impact is in items the notes do not mark as breaking (1.3).

### 1.1 Live state (measured 2026-12-17, read-only)

- HR `home-automation/music-assistant-server` (app-template 5.3.0) Ready; pod `music-assistant-server-654c654ff7-vt7r7` 3/3
  (`alexa-skill app po-token`), 0 restarts, `hostNetwork: true`, strategy `Recreate`. `GET http://192.168.55.29:8095/info`:
  `server_version 2.10.16, schema_version 65, min_supported_schema_version 28`.
- PVC `music-assistant-config` -> Longhorn volume of the same name (5Gi, 2 replicas, attached/healthy, 12% used). Newest
  Completed backup `backup-f2bd842707124e49` at 2026-12-16T23:04Z (`longhorn-backup-age.py`: 3.7 h FRESH via backup-cr).
- `/data` holds: `settings.json` (38 provider configs, 52 player configs, 38 enabled), `library.db` (schema version 58;
  2575 tracks, 267 albums, 248 artists, 21 playlists, 3 radios, 198 playlog rows), `auth.db` (schema_version 5, 3 users:
  1 admin, 1 user, 1 guest = the built-in `party_guest`), `sendspin/` (identity key + pairing store), `.alexa/`, Audible auth.
- Enabled providers that the release touches: `fastmcp_server` (logs "MCP server mounted at .../mcp/v1"; GET `/mcp/v1` -> 401),
  `sendspin`, `sendspin_source`, `universal_player`, `builtin_player`, `alexa`, `hass`, `hass_players`, `chromecast`, `dlna`,
  `ytmusic`, `jellyfin`, `plex`, `apple_music` (all enabled, none with `last_error`). `msx_bridge` is NOT configured.
- 9 `universal_player` wrapper player configs, 7 enabled: `up1882a21f` (Dining Room Show), `up2075a2c1` (Living Room Show),
  `up7af9f333` (Kitchen Show), `up764fc4f3` and `upe5ce1aa6` (Master Bedroom TechoDot), `up33533710` / `up7dd301e8`
  (HA Connect AUX-2 x2). HA's entity registry has 15 `music_assistant` media_player entities, and these 7 unique_ids map to
  `media_player.show_living_room`, `show_kitchen`, `show_dining_room`, `master_bedroom_techodot(_2)`,
  `home_assistant_connect_aux_2_171d70`, `..._1755c0`.

### 1.2 The four listed breaking changes, against our config

| Upstream item | Touches us? | Evidence |
|---|---|---|
| "Update FastMCP Server provider to v2.1.22" (#5175): twelve curated MCP tools replaced by three dynamic tools; "a **breaking change** for clients that call the old tool names directly" | **Provider: yes (enabled). Clients: none found.** | `grep -rn fastmcp\|/mcp` over the repo finds no MA MCP consumer (mcpo's `fastmcp` is an unrelated package); the MA log shows only the mount line, no MCP sessions. More important, see 1.3(c): in 2.11.0 this provider is no longer in the server at all. |
| "Update MSX Bridge provider from v1.4.9 to v1.6.2" (#5868) | **No.** | No `msx_bridge` provider config in `settings.json`. |
| "Bump aiosendspin to 12.0.0 and remove legacy device management" (#8397): "Paired devices that still use the Sendspin protocol from before 1.0 lose 'Manage device settings' ... Pairing, playback and grouping work as before for every device." | **Yes, cosmetic.** | Sendspin is our main path to the Echo Shows / TECHO dots. Only the device-settings page of pre-1.0 clients is lost; playback is asserted in section 4 anyway. |
| "Guest accounts can no longer control players and queues" (#8437) | **No.** | The only guest user is the built-in `party_guest` (join codes). Household and TECHO tokens belong to admin/user accounts. |

### 1.3 What the release notes do not mark as breaking (from the 2.11.0 source)

(a) **Settings migration, one-way.** `controllers/config/player_split.py`: "An older version that runs on a split config stores
the players it finds in the shape from before the split ... **The copy of the settings from before the split is the way back to
an older version.**" MA writes that copy itself as `settings.json.pre-player-split` (only if none exists). Universal-player
wrappers are converted in place (`_convert_wrapper`): the record keeps its player_id and takes the provider of its best
protocol (`airplay < squeezelite < chromecast < sendspin < dlna`). A wrapper with no protocol left and no customisation is
removed ("Removing the stored player %s"). So HA entity unique_ids are expected to survive. Section 4 checks this.

(b) **Retired providers.** `migrations.py`: `RETIRED_BUILTIN_PROVIDER_DOMAINS = ("builtin_player", "universal_player",
"sendspin_source")`. Their configs are deleted at startup. All three are enabled here. Replacements: universal players are
replaced by the split above, `sendspin_source` by "Play a Sendspin device's line-in without a separate plugin (#7909)", and the
browser player by Sendspin web players (already in use: 10+ `Web (...)` sendspin players).

(c) **fastmcp_server moved to the community catalog.** `community_catalog/constants.py`: `MOVED_PROVIDER_DOMAINS =
{"fastmcp_server", "kion_music", "msx_bridge", "yandex_smarthome"}`. In the catalog README, a moved provider with a settings
entry "is installed the way an admin's install does, **without the switch**". The server downloads it from the maintainer's
GitHub repo into `<data>/community_providers/` and pip-installs its requirements into `<cache>/community_deps/`. This is runtime
third-party code on our PVC. If the catalog does not offer it or the install fails, "a warning is logged ... and it keeps
waiting", and the provider stays down. Separately, a **new builtin `mcp_server`** (`"builtin": true`) mounts `/mcp` on
the webserver and announces itself via discovery. That is a new endpoint on the LAN (`192.168.55.29:8095`, node IP) and on the
internal route.

(d) **Library DB schema 58 -> 76**, and audio analysis moves out to `audio_analysis.db`. In 2.11.0 `database.py`, on a version
mismatch MA copies `library.db` to `library.db.backup`. If the migration then fails, **MA deletes library.db and starts empty**
("Database migration failed - starting with a fresh library database"). **2.10.16 has no newer-schema guard**: `migrate_database()`
runs only `if prev_version <= N` steps, so with prev 76 it runs none and then **overwrites the version to 58** over a
76-shaped DB. A plain pin revert therefore silently runs old code on a new schema. That is the reason for `rollback_class:
backup-restore`.

(e) **Auth DB schema 5 -> 6** (`webserver/auth.py` `DB_SCHEMA_VERSION` 5 -> 6). API schema 65 -> 133, but
`MIN_SCHEMA_VERSION` stays 28, so older clients (the HA 2026.12.2 integration, the iPhone app) are still accepted.

### 1.4 Alexa / HA path (memory: alexa ma skill architecture)

The Alexa provider in 2.11.0 calls two new skill endpoints, `/alexa/playback-state` and `/ma/control`. Both are written to
fail soft against older skills. Source comments: "lacks the endpoint (older skill versions) ... this is quiet", and "An older
skill has no /ma/control: only try once it has shown it keeps its screen open". #8252 adds only optional `/ma/push-url` fields
("All fields are additive; a skill that does not know them ignores them"). `/alexa/intents` and `/ma/push-url` are unchanged.
Our `alexa-skill` sidecar stays on its pinned digest; upstream skill `master` has not changed since 2026-10-15, and the
skill-side 2.11 work (PR #103) is still OPEN. **No lockstep skill bump is required.** Section 4 checks that `/alexa/intents` still
serves the de-DE intent set and runs one Alexa listening test. HA is not restarted, so the ha-voice-link gate does not apply.

### 1.5 Data at risk and the honest cost of total loss

Most of the library is rebuilt from providers on resync. What would be lost without the backup: the 21 MA playlists, play
history, favourites, the player/group/DSP settings for 52 players, Sendspin pairings (the Shows would need re-pairing), and
provider logins (Audible, Apple Music, YouTube Music cookie, Jellyfin/Plex tokens; re-entering them is owner-only). Hence two
backup layers (2.5 Longhorn, 2.6 in-pod) and the restore proof.

### 1.6 Related finding (citation only)

`F-bf6dd963` (security, AR-029 accepted, "already on the newest upstream tag") is about the 2.10.16 image. Now that 2.11.0
exists, its premise is void. The sweep should re-rate it; this plan does not own it. Detail stays in the DB.

## 2) Pre-checks

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
NS=home-automation
P=$(kubectl get pod -n $NS -l app.kubernetes.io/name=music-assistant-server -o name | head -1); echo $P

# 2.1 Premises (all must PASS)
.venv/bin/python3 runbooks/plan-premises.py music-assistant-server-2.11.0 --require-premises

# 2.2 Target still the stable 2.11.0 and the PR unchanged.
gh release view 2.11.0 -R music-assistant/server --json isPrerelease,publishedAt -q '"\(.isPrerelease) \(.publishedAt)"'
#   expect: false 2026-12-16T21:49:15Z
gh pr diff 754 | grep -E '^[-+] +tag:'
#   expect exactly: "-              tag: 2.10.16" / "+              tag: 2.11.0". A retargeted PR (2.11.1 ...) = refresh the plan first.

# 2.3 Release Ready, pod 3/3, 0 restarts, server answers 2.10.16.
kubectl get pod -n $NS -l app.kubernetes.io/name=music-assistant-server \
  -o 'custom-columns=NAME:.metadata.name,READY:.status.containerStatuses[*].ready,RESTARTS:.status.containerStatuses[*].restartCount'
curl -s -m 5 http://192.168.55.29:8095/info | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['server_version'],d['schema_version'])"
#   expect: 2.10.16 65

# 2.4 BASELINES (record every number; section 4 compares against THESE, not the 2026-12-17 values)
kubectl exec -n $NS $P -c app -- python3 -c "
import sqlite3,json
l=sqlite3.connect('file:/data/library.db?mode=ro',uri=True,timeout=60); a=sqlite3.connect('file:/data/auth.db?mode=ro',uri=True,timeout=60)
print('BASE', *[l.execute(f'select count(*) from {t}').fetchone()[0] for t in ('tracks','albums','playlists')], a.execute('select count(*) from users').fetchone()[0])
s=json.load(open('/data/settings.json')); print('split', 'player_split_tree' in s, 'providers', len(s['providers']), 'players', len(s['players']))
print('fastmcp', s['providers'].get('fastmcp_server',{}).get('enabled'))
"
#   2026-12-17: BASE 2575 267 21 3 / split False providers 38 players 52 / fastmcp True
#   STOP if split is True (a 2.11 already ran on this volume - re-plan).
#   Export: BASE_TRACKS BASE_ALBUMS BASE_PLAYLISTS BASE_USERS from the BASE line.
curl -s -m 5 http://192.168.55.29:5000/alexa/intents | python3 -c "import sys,json;print(len(json.load(sys.stdin)['intents']))"
#   record BASE_INTENTS (non-zero; de-DE set)

# 2.5 BACKUP GATE (a) - named Longhorn snapshot + Backup from it, freshness on status.backupCreatedAt.
#     Same CR shapes as grafana-14.9.0 2.5 (precedent pre-kps-12011947-grafana-config, Completed).
cat <<'YAML' | kubectl apply -f -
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
#   PASS = "true <ts>"
cat <<'YAML' | kubectl apply -f -
apiVersion: longhorn.io/v1beta2
kind: Backup
metadata:
  name: music-assistant-pre-2-11-0
  namespace: storage
  labels:
    backup-volume: music-assistant-config
spec:
  snapshotName: music-assistant-pre-2-11-0
YAML
for i in $(seq 1 60); do st=$(kubectl get backups.longhorn.io music-assistant-pre-2-11-0 -n storage -o jsonpath='{.status.state}'); [ "$st" = Completed ] && break; [ "$st" = Error ] && break; sleep 10; done
python3 - music-assistant-pre-2-11-0 <<'PY'
import subprocess,json,sys,datetime as d
name=sys.argv[1]
o=json.loads(subprocess.check_output(["kubectl","get","backups.longhorn.io","-n","storage","-l","backup-volume=music-assistant-config","-o","json"],text=True))
ts=lambda s:d.datetime.fromisoformat(s.replace("Z","+00:00")); now=d.datetime.now(d.timezone.utc)
b=[x for x in o["items"] if x["metadata"]["name"]==name]
if not b: print("BACKUP_MISSING",name); raise SystemExit(1)
s=b[0].get("status",{})
if s.get("state")!="Completed" or not s.get("backupCreatedAt"): print("BACKUP_NOT_COMPLETED",name,s.get("state")); raise SystemExit(1)
age=(now-ts(s["backupCreatedAt"])).total_seconds()/3600
print(name,"backupCreatedAt",s["backupCreatedAt"],"age %.1f h"%age); print("BACKUP_OK" if age<6 else "BACKUP_TOO_OLD"); raise SystemExit(0 if age<6 else 1)
PY
#   PASS = last line BACKUP_OK (exit 0). Anything else = STOP, edit nothing.

# 2.6 BACKUP GATE (b) + RESTORE PROOF - in-pod file copy, then prove it. Run each with `kubectl exec -i`, NOT piped
#     through head/tail (the exit code is the gate). Scripts dry-tested 2026-12-17 on a scratch copy on macOS (see restore_proof).
kubectl exec -i -n $NS $P -c app -- python3 - /data <<'PY'
import sqlite3, json, shutil, os, sys
DATA = sys.argv[1] if len(sys.argv) > 1 else "/data"
D = os.path.join(DATA, "pre-2.11.0")
if os.path.exists(D):
    print("BACKUP_DIR_EXISTS", D); raise SystemExit(1)
os.makedirs(D)
for db in ("library.db", "auth.db"):
    src = sqlite3.connect(f"file:{DATA}/{db}?mode=ro", uri=True, timeout=60)
    dst = sqlite3.connect(os.path.join(D, db))
    src.backup(dst)      # online-backup API: consistent incl. the live WAL
    dst.close(); src.close()
shutil.copy2(os.path.join(DATA, "settings.json"), os.path.join(D, "settings.json"))
json.load(open(os.path.join(D, "settings.json")))   # a torn copy fails here
shutil.copytree(os.path.join(DATA, "sendspin"), os.path.join(D, "sendspin"))
print("BACKUP_WRITTEN", sorted(os.listdir(D)))
PY
#   PASS = BACKUP_WRITTEN ['auth.db', 'library.db', 'sendspin', 'settings.json'] (exit 0)
kubectl exec -i -n $NS $P -c app -- python3 - /data <<'PY'
import sqlite3, json, os, sys
DATA = sys.argv[1] if len(sys.argv) > 1 else "/data"
D = os.path.join(DATA, "pre-2.11.0")
fail = []
def ro(p): return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=60)
try:
    c, l = ro(os.path.join(D, "library.db")), ro(os.path.join(DATA, "library.db"))
    a, la = ro(os.path.join(D, "auth.db")), ro(os.path.join(DATA, "auth.db"))
    for name, db in (("library", c), ("auth", a)):
        r = db.execute("pragma integrity_check").fetchone()[0]
        print(name, "integrity", r); r == "ok" or fail.append(name + " integrity")
    v = c.execute("select value from settings where key='version'").fetchone()[0]
    print("library schema", v); v == "58" or fail.append("library schema " + v)
    v = a.execute("select value from settings where key='schema_version'").fetchone()[0]
    print("auth schema", v); str(v) == "5" or fail.append("auth schema " + str(v))
    for t in ("tracks", "albums", "artists", "playlists", "radios", "playlog"):
        x, y = c.execute(f"select count(*) from {t}").fetchone()[0], l.execute(f"select count(*) from {t}").fetchone()[0]
        print(f"{t} copy={x} live={y}"); (abs(x - y) <= max(2, y // 100) and (x > 0 or t == "radios")) or fail.append(t)
    x, y = a.execute("select count(*) from users").fetchone()[0], la.execute("select count(*) from users").fetchone()[0]
    print(f"users copy={x} live={y}"); (x == y and x >= 1) or fail.append("users")
    s, ls = json.load(open(os.path.join(D, "settings.json"))), json.load(open(os.path.join(DATA, "settings.json")))
    print("settings providers", len(s["providers"]), "players", len(s["players"]), "split", "player_split_tree" in s)
    (len(s["providers"]) == len(ls["providers"]) and abs(len(s["players"]) - len(ls["players"])) <= 2 and len(s["players"]) >= 1) or fail.append("settings counts")
    "player_split_tree" in s and fail.append("settings already split")
    os.path.isfile(os.path.join(D, "sendspin", "pairing_store.json")) or fail.append("sendspin")
except Exception as e:
    fail.append(repr(e))
print("RESTORE_PROOF_OK" if not fail else "RESTORE_PROOF_FAIL " + "; ".join(fail))
raise SystemExit(1 if fail else 0)
PY
#   PASS = last line RESTORE_PROOF_OK (exit 0). RESTORE_PROOF_FAIL = NO-GO: do not push.
#   Re-run after a FAIL: move the dir aside first (mv /data/pre-2.11.0 /data/pre-2.11.0.bad-<ts>), never rm.
```

## 3) Steps

Operator GO is required before step 3.1 (`capability_change: true`). Tell the household or HA channel first: music
playback on all speakers stops for about 1-2 minutes.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git pull --rebase --autostash
F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml

# 3.1 The one-line edit (same line PR #754 changes). Dry-tested 2026-12-17 with BSD sed on a scratch copy:
#     diff ->  <               tag: 2.10.16   >               tag: 2.11.0
sed -i '' 's/^\(              tag: \)2\.10\.16$/\12.11.0/' "$F"
git diff --numstat -- "$F"        # expect exactly: 1	1	<F>
grep -n 'tag: 2.11.0$' "$F"       # expect exactly one line (the app container)

# 3.2 Commit only this path, verify ownership, push.
git commit --only "$F" -m "feat(music-assistant): server 2.10.16 -> 2.11.0 (plan music-assistant-server-2.11.0)

Supersedes Renovate PR #754. Forward-only settings/library/auth migrations; pre-change
Longhorn snapshot+backup music-assistant-pre-2-11-0 and /data/pre-2.11.0 taken first.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git log -1 --format=%s            # must be the subject above; amend before push if not
git show --stat HEAD              # exactly one file
git push
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo $MERGED_AT
BUMP_SHA=$(git rev-parse HEAD); echo $BUMP_SHA

# 3.3 Wait for Flux (webhook). Only if the HR has not picked up 2.11.0 after 10 min:
#     flux reconcile helmrelease music-assistant-server -n home-automation --with-source
kubectl rollout status deployment/music-assistant-server -n home-automation --timeout=420s
# First boot runs the three migrations + the community-catalog install of fastmcp_server; allow 2-3 min before section 4.
```

Renovate closes PR #754 by itself once main carries 2.11.0. Do not merge the PR as well.

## 4) Verification

Run all of it. Any FAIL that persists after one 3-minute settle means section 5.

```bash
NS=home-automation
P=$(kubectl get pod -n $NS -l app.kubernetes.io/name=music-assistant-server -o name | head -1)

# 4.1 Pod shape: 3/3, the three containers, 0 restarts after 5 min, new generation running 2.11.0.
kubectl get $P -n $NS -o jsonpath='{range .status.containerStatuses[*]}{.name} {.ready} {.restartCount} {.image}{"\n"}{end}'
#   PASS = alexa-skill/app/po-token all true, restarts 0, app image ghcr.io/music-assistant/server:2.11.0
curl -s -m 5 http://192.168.55.29:8095/info | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['server_version'],d['schema_version'],d['status'])"
#   PASS = "2.11.0 133 running". FAIL shape: connection refused / 2.10.16 (old pod) / status not running.
```

**CONTENTS ASSERTION (core).** The migrated data is still there and the wrappers HA depends on survived. The measure is the
script below (in-pod, read-only), compared against the 2.4 baselines. It FAILS on: an emptied library (the
"migration failed -> fresh library.db" path in 1.3(d) leaves tracks near 0), any of the 7 enabled wrapper ids dropped or
still `universal_player`, retired provider configs left behind, any of the 10 core providers disabled or with a
`last_error`, and a log line for a failed DB migration or a removed wrapper. Dry-tested 2026-12-17 on scratch data in both
directions: a pre-migration fixture printed `MA_211_CONTENTS_FAIL library schema 58; auth schema 5; not split; wrapper ...`
exit 1, and a migrated fixture printed `MA_211_CONTENTS_OK` exit 0.

```bash
kubectl exec -i -n $NS $P -c app -- python3 - /data $BASE_TRACKS $BASE_ALBUMS $BASE_PLAYLISTS $BASE_USERS <<'PY'
import sqlite3, json, os, sys
DATA = sys.argv[1] if len(sys.argv) > 1 else "/data"
B = dict(tracks=int(sys.argv[2]), albums=int(sys.argv[3]), playlists=int(sys.argv[4]), users=int(sys.argv[5]))
WRAPPERS = ["up1882a21f", "up2075a2c1", "up33533710", "up764fc4f3", "up7af9f333", "up7dd301e8", "upe5ce1aa6"]
MUST_RUN = ["alexa", "sendspin", "hass", "hass_players", "chromecast", "dlna", "jellyfin", "plex", "ytmusic", "apple_music"]
RETIRED = {"universal_player", "sendspin_source", "builtin_player"}
fail = []
def ro(p): return sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=60)
try:
    l, a = ro(os.path.join(DATA, "library.db")), ro(os.path.join(DATA, "auth.db"))
    v = l.execute("select value from settings where key='version'").fetchone()[0]
    print("library schema", v); v == "76" or fail.append("library schema " + v)
    v = a.execute("select value from settings where key='schema_version'").fetchone()[0]
    print("auth schema", v); str(v) == "6" or fail.append("auth schema " + str(v))
    for t in ("tracks", "albums"):
        n = l.execute(f"select count(*) from {t}").fetchone()[0]
        print(f"{t} {n} (baseline {B[t]}, floor {int(B[t] * 0.95)})"); n >= int(B[t] * 0.95) or fail.append(t)
    n = l.execute("select count(*) from playlists").fetchone()[0]
    print(f"playlists {n} (baseline {B['playlists']})"); n >= B["playlists"] or fail.append("playlists")
    n = a.execute("select count(*) from users").fetchone()[0]
    print(f"users {n} (baseline {B['users']})"); n == B["users"] or fail.append("users")
    s = json.load(open(os.path.join(DATA, "settings.json")))
    print("player_split_tree", s.get("player_split_tree")); s.get("player_split_tree") is True or fail.append("not split")
    pl = s.get("players", {})
    for w in WRAPPERS:
        prov = (pl.get(w) or {}).get("provider")
        print("wrapper", w, "->", prov)
        (prov and prov != "universal_player") or fail.append("wrapper " + w)
    provs = s.get("providers", {})
    left = sorted(k for k, c in provs.items() if c.get("domain") in RETIRED)
    print("retired provider configs left", left); left and fail.append("retired left")
    for dom in MUST_RUN:
        c = [c for c in provs.values() if c.get("domain") == dom]
        err = [x.get("last_error") for x in c if x.get("last_error")]
        print("provider", dom, "configs", len(c), "enabled", [x.get("enabled") for x in c], "last_error", err)
        (c and all(x.get("enabled") for x in c) and not err) or fail.append("provider " + dom)
    log = open(os.path.join(DATA, "musicassistant.log"), errors="replace").read().lower()
    for needle in ["database migration failed"] + [f"removing the stored player {w}" for w in WRAPPERS]:
        k = log.count(needle); print(f"log '{needle}': {k}"); k == 0 or fail.append("log " + needle)
except Exception as e:
    fail.append(repr(e))
print("MA_211_CONTENTS_OK" if not fail else "MA_211_CONTENTS_FAIL " + "; ".join(fail))
raise SystemExit(1 if fail else 0)
PY
#   PASS = last line MA_211_CONTENTS_OK, exit 0. Tracks/albums may DROP up to 5% legitimately (2.11 merges duplicate
#   artists/albums via MusicBrainz); playlists may only grow. musicassistant.log rotates per boot (.log.1 = previous run),
#   so the log needles read the 2.11.0 boot only. Two DISABLED wrappers (up6ab630e414bc, upbb7e08714246) may be removed
#   legitimately and are not checked.
```

**CONTENTS ASSERTION (Alexa path).** The skill API still serves the de-DE intent set that MA's Alexa provider reads. The
measure: `curl -s -m 5 http://192.168.55.29:5000/alexa/intents | python3 -c "import sys,json;print(len(json.load(sys.stdin)['intents']))"`.
It must equal BASE_INTENTS. FAIL shapes: connection refused (skill container down), a JSON error (HTML error page), 0.

**CONTENTS ASSERTION (HA entities).** The 7 wrapper unique_ids are still registered to HA's `music_assistant` integration
and not orphaned. Read-only, in the HA pod:
```bash
H=$(kubectl get pod -n $NS -l app.kubernetes.io/name=home-assistant -o name | head -1)
kubectl exec -n $NS $H -c app -- python3 -c "
import json
r=json.load(open('/config/.storage/core.entity_registry'))['data']['entities']
ids={'up1882a21f','up2075a2c1','up33533710','up764fc4f3','up7af9f333','up7dd301e8','upe5ce1aa6'}
m=[e for e in r if e['platform']=='music_assistant' and e['unique_id'] in ids and not e.get('disabled_by')]
print(len(m))"
#   PASS = 7 (2026-12-17: 7). A wrapper whose id changed shows up here as a missing row.
```

**Functional (attended, operator).** Takes 2 minutes and must PASS. (1) In the MA UI, play a TuneIn/radio station to
`Kitchen Show` (Sendspin path) and confirm audio. (2) Say "Alexa, spiele Musik von Music Assistant" (or the household's
usual utterance) on `Kids Echo Dot` and confirm audio. (3) Settings > Providers: `fastmcp_server` shows "moved" and installed,
OR a "could not install" reason. Either result is recorded. Not-installed is NOT a rollback trigger (no consumer, 1.2); report it.

**Sidecar invariants.** po-token is still loopback-only (`docs/sops/music-assistant.md` Example B):
`curl -s -m 3 http://$(kubectl get $P -n $NS -o jsonpath='{.status.hostIP}'):4416/ping && echo EXPOSED || echo not-exposed`
PASS = `not-exposed`.

CONTROL: metric kube_deployment_status_replicas_available - `kube_deployment_status_replicas_available{namespace="home-automation",deployment="music-assistant-server"}` must read 1 for the 10 min after rollout (0 = pod not Ready; an empty result means the instrument is broken, not a pass).
CONTROL: metric kube_pod_container_status_restarts_total - `increase(kube_pod_container_status_restarts_total{namespace="home-automation",pod=~"music-assistant-server-.*"}[10m])` must be 0 for every container of the new pod (a crash-looping `app` after a failed migration shows here before the pod goes NotReady).

## 5) Rollback

**Class backup-restore.** A pin revert alone is NOT a rollback (1.3(d)): 2.10.16 would stamp schema 58 over a
76-shaped library.db and would read the split settings.json as unknown shapes. Trigger: any section 4 FAIL that persists after
one 3-minute settle, or a failed listening test. Do not debug in place.

**Rung 1 - file restore from `/data/pre-2.11.0`, then revert the pin (the normal path).**
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
NS=home-automation
# 1. Freeze Flux and stop MA so nothing writes /data. driftDetection on this HR is empty (measured 2026-12-17).
flux suspend helmrelease music-assistant-server -n $NS
kubectl scale deployment/music-assistant-server -n $NS --replicas=0
kubectl wait --for=delete pod -l app.kubernetes.io/name=music-assistant-server -n $NS --timeout=180s
# 2. One-off restore pod on the same PVC (RWO: only after the MA pod is gone). Moves 2.11 artefacts aside, never deletes.
cat <<'YAML' | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: ma-restore-pre-2-11-0
  namespace: home-automation
spec:
  restartPolicy: Never
  containers:
    - name: restore
      image: ghcr.io/music-assistant/server:2.10.16
      command: ["/bin/sh", "-c"]
      args:
        - |
          set -eu
          cd /data
          test -s pre-2.11.0/settings.json && test -s pre-2.11.0/library.db && test -s pre-2.11.0/auth.db
          mkdir -p post-2.11.0-rollback
          for f in settings.json settings.json.backup settings.json.pre-player-split library.db library.db-wal library.db-shm library.db.backup auth.db auth.db-wal auth.db-shm audio_analysis.db audio_analysis.db-wal audio_analysis.db-shm community_providers sendspin; do
            if [ -e "$f" ]; then mv "$f" post-2.11.0-rollback/; fi
          done
          cp -a pre-2.11.0/settings.json pre-2.11.0/library.db pre-2.11.0/auth.db pre-2.11.0/sendspin .
          ls -la /data
          echo RESTORE_DONE
      volumeMounts:
        - name: data
          mountPath: /data
  volumes:
    - name: data
      persistentVolumeClaim:
        claimName: music-assistant-config
YAML
kubectl wait --for=jsonpath='{.status.phase}'=Succeeded pod/ma-restore-pre-2-11-0 -n $NS --timeout=300s
kubectl logs ma-restore-pre-2-11-0 -n $NS | tail -1      # must be RESTORE_DONE
kubectl delete pod ma-restore-pre-2-11-0 -n $NS
# 3. Revert the pin, resume Flux, bring MA back.
git pull --rebase --autostash
git revert --no-edit $BUMP_SHA
git log -1 --format=%s          # must be "Revert ..." of YOUR bump; amend before push if not
git push
REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
flux resume helmrelease music-assistant-server -n $NS
kubectl scale deployment/music-assistant-server -n $NS --replicas=1   # helm's 3-way merge may already have done this
kubectl rollout status deployment/music-assistant-server -n $NS --timeout=420s
```
The cache emptyDir is recreated with the pod and needs no restore. Leave `/data/post-2.11.0-rollback/` and `/data/pre-2.11.0/`
in place until the operator decides. They are the forensic record.

**Confirm the cluster is back:** `GET :8095/info` -> `2.10.16 65 running`. In-pod, `library.db` schema version is `58`,
`auth.db` schema_version is `5`, and `settings.json` has no `player_split_tree`, with 38 providers. Track/playlist/user
counts equal the 2.4 BASE line. The HA entity check prints 7, and the Kitchen Show + Echo Dot listening test passes.

**Rung 2 - `/data/pre-2.11.0` unusable** (restore pod exits non-zero on the `test -s` line). With the HR still suspended and
replicas 0, revert the volume to snapshot `music-assistant-pre-2-11-0`. In the Longhorn UI (`kubectl port-forward -n storage
svc/longhorn-frontend 8080:80`): Volume `music-assistant-config` -> attach in Maintenance mode -> Snapshots ->
`music-assistant-pre-2-11-0` -> Revert -> detach. Then step 3 of Rung 1. This was not rehearsed in planning.

**Rung 3 - snapshot unusable.** Restore Backup `music-assistant-pre-2-11-0` (proven Completed and < 6 h old in 2.5; URL from
`kubectl get backups.longhorn.io music-assistant-pre-2-11-0 -n storage -o jsonpath='{.status.url}'`). Follow
`docs/sops/backup.md` "Restore from Backup / Bind Restored Volume to Application". Fallback layers MA writes itself:
`settings.json.pre-player-split` and `library.db.backup` (both now in `post-2.11.0-rollback/`, both pre-change by the source
in 1.3). Use them only if all three rungs fail. `library.db.backup` is a plain file copy taken while the WAL may hold
uncheckpointed pages.

**After a rollback:** set the plan `status: blocked` with the failing gate's output. Report which gate failed. Do not retry
in the same window.

## 6) Interference notes

- **app-template-5.4.0** edits the chart line of the same `helmrelease.yaml` and rolls this pod. That is why it is in
  `conflicts_with`. That plan does not list this one yet. The window agent should add the reciprocal entry or simply not slot
  both on the same day. If app-template lands first, this plan's premises still hold (they read the image, not the chart).
- **Longhorn-layer plans** (`longhorn-1.13.0`, `longhorn-priority-class-critical`) and the Talos node roll are `exclusive`, so
  they cannot share a slot with this one. A Longhorn engine upgrade between 2.5 and a rollback would invalidate Rung 2.
  Do not run this plan in the window after one of those without re-taking 2.5.
- **HA plans:** HA is not restarted here. A same-window HA restart (`home-assistant` bump, `app-template-5.4.0` B3) would
  make the HA entity gate ambiguous. Run this plan first and finish its section 4 before any HA-restarting plan starts. That
  is a run-order note, not a conflict.
- **Sendspin speakers / Alexa / HA Voice**: the roll drops audio on every MA-driven speaker for 1-2 min. Echo Shows on
  TECHO5 reconnect by themselves. Do not run this during the morning-briefing cron (feedback: no openclaw roll during crons).
  The briefing plays through HA/Phonon rather than MA, but the household hears both. An attended Saturday slot is the
  intended placement.
- **Step 0 of the same window:** PR #754 is held, so Step 0 must not apply it. If it ever does, the first premise fails and
  this plan stops.
- **Repo corrections to report** (not done here): `docs/sops/music-assistant.md` needs a 2.11 note. `builtin_player`,
  `universal_player` and `sendspin_source` are gone, and `fastmcp_server` is a community-catalog download. The
  "alexa ma skill architecture" memory should record that the 2.11 Alexa provider calls `/alexa/playback-state` and
  `/ma/control` on the skill, and that it degrades silently without them.
