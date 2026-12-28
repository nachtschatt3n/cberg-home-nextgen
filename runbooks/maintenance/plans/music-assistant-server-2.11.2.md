---
plan_id: music-assistant-server-2.11.2
component: music-assistant-server
pr: 792                               # Renovate, 2.11.1 -> 2.11.3, open on 2026-12-28, CI green; the plan edits the tag directly and the PR closes itself
kind: image
current: "2.11.1"                     # measured 2026-12-28: deploy container `app`, and GET :8095/info server_version
target: "2.11.3"                      # published 2026-12-27T19:28:21Z, not a prerelease; digest and channel check in section 1.1
update_type: patch
risk: low                             # no database schema change, one small settings migration that 2.11.1 tolerates, Alexa provider code unchanged (section 1.2-1.3)
est_duration_min: 25                  # pre-checks 5, roll 5 (image pull while down), 5 min settle, gates 5, margin 5
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/music-assistant-server   # values.controllers.music-assistant-server.containers.app.image.tag only
    - deployment/music-assistant-server    # Recreate, 1 replica, hostNetwork: all three containers restart
    - pvc/music-assistant-config           # longhorn-static RWO at /data; written by MA as in normal operation
  shared: [home-assistant-smarthome]  # MA entities unavailable during the roll; V4 reads HA. Routes, Service and gateways are not changed; the MA hosts answer 503 during the restart
depends_on: []
conflicts_with:
  - app-template-5.4.0                # why: edits the same HelmRelease (chart version); a failed upgrade could not be attributed
  - helm-drift-detection              # why: edits the same HelmRelease, and its P1 gate requires that no Helm upgrade runs
  - etcd-timeouts-5000-500            # why: etcd restarts stall the apiserver during the Recreate
exclusive: false
security_ref: F-6729bf9e              # detail on the finding record only
capability_change: false              # same features, routes, permissions. The one loss: a REMOVED built-in Alexa provider can no longer
                                      # be added again (section 1.2). This plan removes nothing, so what runs today keeps running.
rollback_class: git-revert            # all database schema versions are identical; the one settings migration leaves values 2.11.1 can read (section 1.3)
finding_refs: [F-cf4da6a7, F-6729bf9e]
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/music-assistant.md
  - docs/sops/backup.md
generated: "2026-12-24"               # re-planned in place 2026-12-28 for 2.11.3; plan_id and filename keep the old number on purpose
premises:
  - id: live-image-is-2.11.1
    why: "current: claims 2.11.1. Anything else means the bump already landed or the plan is stale."
    run: kubectl get deploy music-assistant-server -n home-automation -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}'
    expect_exact: "ghcr.io/music-assistant/server:2.11.1"
  - id: repo-pin-is-2.11.1
    why: "Step 1 edits exactly this line."
    run: "grep -c 'tag: 2.11.1$' kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml"
    expect_exact: "1"
  - id: helmrelease-ready
    why: "Never stack a bump on a failing release."
    run: kubectl get helmrelease music-assistant-server -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: strategy-recreate
    why: "RWO volume on one replica: RollingUpdate could block the new pod on Multi-Attach."
    run: kubectl get deploy music-assistant-server -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: containers-baseline
    why: "The plan changes one of exactly these three containers."
    run: kubectl get pod -n home-automation -l app.kubernetes.io/name=music-assistant-server -o jsonpath='{.items[*].spec.containers[*].name}'
    expect_exact: "alexa-skill app po-token"
  - id: volume-healthy
    why: "The pod must re-attach this volume after the restart."
    run: kubectl get volume music-assistant-config -n storage -o jsonpath='{.status.state} {.status.robustness}'
    expect_exact: "attached healthy"
---

# music-assistant-server 2.11.1 -> 2.11.3

The plan_id still says 2.11.2. Upstream published 2.11.3 before the plan ran, and it was re-planned in place on 2026-12-28.

## 1. Summary & why held

**1.1 What changes.** One image tag in
`kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml`. The sidecars `alexa-skill`
(`ghcr.io/alams154/music-assistant-skill`) and `po-token` (`brainicism/bgutil-ytdlp-pot-provider`) keep their pins, but they
are in the same pod and restart with it.

**Channel and digest.** 2.11.3 is a normal release, and GitHub names it as the latest one. On 2026-12-28 the registry tags `2.11.3`,
`stable` and `latest` all pointed to the index digest `sha256:76c2bbd2aad8557a600a68861ab917f5cbe181daf041500a77a3e6481628744c`, with an
amd64 image. The digest is for reference only. The HelmRelease pins the tag, as before.

**Why held.** The breaking-change gate matched one line in the 2.11.2 release notes, which PR #792 also carries:

> Alexa provider is deprecated. Switch to Alexa Devices from the Community Catalog (by @OzGav in #9181)

The 2.11.3 notes have no breaking-changes section. We use this provider: `alexa` is enabled, with 11 Echo player records of which 3
are enabled.

**Security driver.** See `security_ref: F-6729bf9e`; the detail is on the finding record. Whether 2.11.3 clears it is decided by the
next security scan, not by this plan.

**1.2 What "deprecated" does in 2.11.3** (read from upstream PR #9181 and a diff of the 2.11.1, 2.11.2 and 2.11.3 source trees):

- 2.11.2 changed `stage` from `experimental` to `deprecated` in the provider manifest and added one message text. 2.11.3 changes
  nothing in the provider directory. Its Python code and its requirement (`alexapy==1.40.1`) are identical in all three versions.
- The server reads that stage in two places. `config/providers/setup` refuses to **add** a deprecated provider
  (`controllers/config/flows.py`, abort reason `provider_retired`), and the Marketplace stops suggesting it (`helpers/catalog.py`).
  Both files are identical in 2.11.2 and 2.11.3.
- An existing instance still loads. **Reconfigure** (the path for a renewed Amazon login) has no stage check, so it still works.
- The skill API it calls is unchanged, so `alexa-skill` needs no matching bump.
- **The trap:** on 2.11.2 or later, never delete the Alexa provider to "set it up fresh". It cannot be added again. Use Reconfigure.

The PR says the provider "is no longer maintained" and that "Users need to migrate manually". No removal date was found. The
earlier deprecated provider, `local_audio`, now fails at setup with a retirement notice, so expect the same in a later release.
Read the notes of every later MA release for the Alexa provider before bumping.

**1.3 The rest of the two releases.** Bug fixes and small enhancements.

- **Database schemas:** identical in 2.11.1, 2.11.2 and 2.11.3: library 76, auth 6, cache 9, audio analysis 1, API 133. No database
  migration runs.
- **Settings: 2.11.3 adds one migration** (`_migrate_library_sync_schedule` in `controllers/config/migrations.py`); 2.11.2 had none.
  It runs once at the first start. It sets `library_sync_schedule_migrated` in `settings.json` and a temporary
  `library_sync_schedule_pending` marker on every music provider except `apple_music` (10 here). When a marked provider loads,
  its stored library sync moves from every 12 hours to every 24 if it is a streaming service, and the marker is removed.
- **Effect here:** four sync tasks go from 12 to 24 hours: `tunein` radio, `itunes_podcasts` podcast, `audible` audiobook and podcast.
  `jellyfin` and `plex` stay at 12, `builtin` at 3, `apple_music` is already at 24. `ytmusic` does not load today, so its marker
  probably stays and its five tasks stay at 12 until the owner fixes its login. New items from those services can appear up to a day
  later than now; a manual sync still works at any time.
- **Downgrade:** 2.11.1 reads only the provider settings it knows (`Config.parse` in `music-assistant-models`, checked in the running
  pod), so leftover markers are ignored. The four tasks would stay at 24 hours, which 2.11.1 already accepts for `apple_music`. The
  downgrade itself has not been exercised.
- **Dependencies, 2.11.2 to 2.11.3:** only the bundled web frontend changes. The Dockerfile is the same.
- Relevant here, from 2.11.2: a Home Assistant TTS message plays once instead of as a radio station (#9178), DLNA gap fix (#9177),
  YouTube Music Fast profile fix (#9208), queues stuck after a speaker loses its connection (#9275).
- Relevant here, from 2.11.3: lossless playback silent on some Google Cast speakers (#9488), music continues after an announcement to
  an idle group (#9429), volume from Home Assistant and DLNA players is rounded instead of cut off, so it can read 1 % higher (#9485),
  slow radio stations start (#9510).
- `ytmusic` is already in error on 2.11.1 because its login cookies expired. This release does not fix that; the owner has to
  reconfigure it (`docs/sops/music-assistant.md` 4.2). Section 4 therefore ignores it.

**1.4 What the operator has to do.** Nothing for this bump. The migration is separate, can wait, and needs the operator because it
uses the Amazon login:

1. Enable the community catalog in the MA UI and install **Alexa Devices** (domain `alexa_devices`, v1.0.0 of 2026-12-15,
   labelled experimental; the catalog index our server holds for 2.11 lists it).
2. Add it with the Amazon e-mail, password and a one-time code. It requires two-step verification through an authenticator app.
3. Point it at the same skill API, `http://localhost:5000`. The provider's README says it uses the same companion skill, so our
   sidecar and both public Alexa routes stay.
4. Test it before deleting the old provider, because the old one cannot be added back. Whether player ids and the HA entities
   (`media_player.kids_echo_dot`, `rest_room_echo_dot`, `guest_room_echo`) survive the switch is untested; check automations.

**1.5 Verdict.** The hold is a false positive for this version: the flagged change does not alter a running setup. The timing is in
section 6.

## 2. Pre-checks

**Never open MA's live sqlite files (`library.db`, `auth.db`, `audio_analysis.db`, `cache.db`) in the pod.** The commands below read
only `settings.json`, a plain file. No extra backup is needed: the nightly Longhorn backup is the restore point.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py music-assistant-server-2.11.2 --require-premises     # all PASS, no REFUSED
gh api repos/music-assistant/server/releases/tags/2.11.3 --jq '.prerelease'    # expect false; a 404 = release withdrawn: STOP
kubectl get volume music-assistant-config -n storage -o jsonpath='{.status.lastBackupAt}{"\n"}'   # must be < 26 h old, else STOP
curl -s -m 5 http://192.168.55.29:5000/alexa/intents | python3 -c "import sys,json;print('INTENTS',len(json.load(sys.stdin)['intents']))"
#   2026-12-28: INTENTS 27. Record it.
```

Write the three gate scripts and take the baselines:

```bash
cat > /tmp/ma-2113-prov.py <<'PY'
import json
d = json.load(open("/data/settings.json"))
for c in sorted(d["providers"].values(), key=lambda c: c["domain"]):
    print("PROV", c["domain"], "enabled" if c.get("enabled", True) else "disabled", "ERR" if c.get("last_error") else "ok")
a = [v for v in d["players"].values() if "alexa" in str(v.get("provider", ""))]
print("ALEXA_PLAYERS", len(a), "enabled", sum(1 for v in a if v.get("enabled", True)))
PY
cat > /tmp/ma-2113-ha.py <<'PY'
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("g", "runbooks/lib/ha-integration-gate.py")
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
st = {s["entity_id"]: s for s in g.HA(*g.load_credentials()).get("/api/states")}
F, OFF = "/tmp/ma-2113-ha.json", ("unavailable", "unknown", "MISSING")
if sys.argv[1] == "base":
    ids = sorted(e for e, s in st.items() if e.startswith("media_player.")
                 and s["attributes"].get("app_id") == "music_assistant" and s["state"] not in OFF)
    json.dump(ids, open(F, "w")); print("BASE", len(ids), *ids)
else:
    ids = json.load(open(F))
    lost = [e for e in ids if st.get(e, {}).get("state", "MISSING") in OFF]
    print("HA-FAIL" if lost or not ids else "HA-PASS", "checked", len(ids), "lost", lost)
PY
cat > /tmp/ma-2113-mig.py <<'PY'
import json
d = json.load(open("/data/settings.json"))
p = d["providers"].values()
print("SETTINGS_MIGRATED", bool(d.get("library_sync_schedule_migrated")),
      "PENDING", sorted(c["domain"] for c in p if (c.get("values") or {}).get("library_sync_schedule_pending")))
for k, s in sorted(d["core"]["tasks"]["scheduled_task_states"].items()):
    if k.startswith("music_sync_"):
        print("SYNC", k, (s.get("schedule") or {}).get("every"))
PY
kubectl exec -i -n home-automation deploy/music-assistant-server -c app -- python3 - < /tmp/ma-2113-prov.py | tee /tmp/ma-2113-prov-before.txt
#   2026-12-28: 36 PROV lines; `ERR` only on airplay (disabled), smart_fades (disabled), ytmusic; ALEXA_PLAYERS 11 enabled 3
kubectl exec -i -n home-automation deploy/music-assistant-server -c app -- python3 - < /tmp/ma-2113-mig.py | tee /tmp/ma-2113-mig-before.txt
#   2026-12-28: SETTINGS_MIGRATED False PENDING [], then 24 SYNC lines; tunein, itunes_podcasts and both audible tasks at 12
.venv/bin/python3 /tmp/ma-2113-ha.py base
#   2026-12-28: BASE 12, including kids_echo_dot, rest_room_echo_dot and guest_room_echo.
#   Any of those three missing = Alexa is already broken before the change: STOP, V4 could not judge the bump.
```

## 3. Steps

1. Change the tag.
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
   git fetch origin main && git merge --ff-only origin/main
   sed -i '' 's/tag: 2\.11\.1$/tag: 2.11.3/' "$F"
   git diff -- "$F"        # expect exactly: -              tag: 2.11.1  /  +              tag: 2.11.3
   git commit --only "$F" -m 'fix(container): update ghcr.io/music-assistant/server ( 2.11.1 -> 2.11.3 ) (plan music-assistant-server-2.11.2)'
   git log -1 --format=%s  # must be YOUR subject
   git show --stat HEAD    # only helmrelease.yaml
   git push
   ```
   Do not merge Renovate PR #792 as well. It makes the same one-line change and closes itself once the tag is on `main`.
2. Let the Flux webhook roll it out. Wait for the new image on the Deployment first, because `rollout status` reports success for the
   old generation before Flux has applied the change.
   ```bash
   WANT=ghcr.io/music-assistant/server:2.11.3; OK=
   for i in $(seq 1 60); do
     [ "$(kubectl get deploy music-assistant-server -n home-automation -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].image}')" = "$WANT" ] && OK=1 && break
     sleep 10
   done
   if [ -n "$OK" ]; then kubectl rollout status deploy/music-assistant-server -n home-automation --timeout=600s && echo "READY_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
   else echo "STOP: Deployment image is not $WANT after 10 min; check the Flux kustomization and helmrelease"; fi
   ```
   Music is down for a few minutes, because the pull happens after the old pod stops. If the HelmRelease times out during a slow pull,
   Helm does not undo it (`upgrade.remediation.retries: 0`). Look at the pod before deciding on a rollback.

## 4. Verification

Wait 5 minutes after `READY_AT`: Home Assistant and the players reconnect, and the community MCP provider reinstalls its packages.

- **V1 version served.** `curl -s -m 5 http://192.168.55.29:8095/info | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['server_version'],d['schema_version'],d['status'])"`
  PASS = `2.11.3 133 running`. FAIL prints `2.11.1`, or a JSON error when nothing listens.
- **V2 release and pod.** `kubectl get helmrelease music-assistant-server -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'`
  prints `True`, and `kubectl get pod -n home-automation -l app.kubernetes.io/name=music-assistant-server -o jsonpath='{.items[*].status.containerStatuses[*].ready} {.items[*].status.containerStatuses[*].restartCount}'`
  prints `true true true 0 0 0`. A crash loop shows `false` or a count above 0.
  CONTROL: metric kube_deployment_status_replicas_available — `{namespace="home-automation",deployment="music-assistant-server"}` reads 1 over the 5 min after `READY_AT`; 0 = pod not available.
- **V3 providers.**
  ```bash
  kubectl exec -i -n home-automation deploy/music-assistant-server -c app -- python3 - < /tmp/ma-2113-prov.py > /tmp/ma-2113-prov-after.txt
  diff <(grep -v '^PROV ytmusic' /tmp/ma-2113-prov-before.txt) <(grep -v '^PROV ytmusic' /tmp/ma-2113-prov-after.txt) && [ "$(grep -c '^PROV alexa enabled ok$' /tmp/ma-2113-prov-after.txt)" = 1 ] && echo V3-PASS || echo V3-FAIL
  ```
  CONTENTS ASSERTION: every configured provider is still present, enabled and free of a new load error, and all 11 Alexa player records
  remain — measured by the diff above, compared to the section 2 baseline. A provider that fails to load turns `ok` into `ERR`. An error on
  a cloud or metadata provider alone (rate limit, network) can be transient: re-run after 5 min, then record it. It is a rollback
  trigger only for `alexa`, `sendspin`, `hass`, `hass_players`, `chromecast` or `dlna`. `PROV alexa enabled ok` proves the provider
  loaded, not that the Amazon login worked; V4 proves the login.
- **V4 players, including Alexa.** `.venv/bin/python3 /tmp/ma-2113-ha.py check`
  CONTENTS ASSERTION: every MA player that was available in Home Assistant before is available again — measured by the script, compared
  to the section 2 list. PASS = `HA-PASS checked 12 lost []`. The Echo players only register after the Amazon login succeeds and the
  device list is read, so a broken Alexa provider lists the three Echo entities as lost. On `HA-FAIL`, wait 5 min
  and re-run once. Still lost: any of the three Echo entities, or three or more players = V4 FAIL (section 5). One or two non-Alexa players
  only = record and report, no rollback.
- **V5 skill API.** Repeat the `INTENTS` command from section 2. PASS = the baseline number (27).
- **V6 no database migration ran.** `kubectl logs -n home-automation deploy/music-assistant-server -c app | grep -E -e 'Starting Music Assistant Server' -e 'Migrating .*database'`
  PASS = one start line with `version 2.11.3` and no `Migrating` line. No start line = the log was not read.
  Known-bad control: on 2026-12-24 the same command on the 2.11.1 pod (started 2026-12-20) printed its start line plus
  `Migrating database from version 58 to 76` and `Migrating auth database from version 5 to 6`, so it does match a migration. A `Migrating` line contradicts
  section 1.3: do not roll back by tag alone, stop and escalate.
- **V7 the settings migration did what section 1.3 says.**
  ```bash
  kubectl exec -i -n home-automation deploy/music-assistant-server -c app -- python3 - < /tmp/ma-2113-mig.py > /tmp/ma-2113-mig-after.txt
  head -1 /tmp/ma-2113-mig-after.txt; diff /tmp/ma-2113-mig-before.txt /tmp/ma-2113-mig-after.txt
  ```
  PASS = `SETTINGS_MIGRATED True` with `PENDING ['ytmusic']` or `PENDING []`, and the only changed `SYNC` lines are 12 -> 24 on `tunein`,
  `itunes_podcasts`, `audible` and possibly `ytmusic`. `SETTINGS_MIGRATED False` = the migration did not run or was not saved. Another
  domain in `PENDING` = that provider did not load; V3 judges it. Anything else is recorded and reported. V7 alone never triggers a
  rollback, because it only covers how often libraries sync.

Daytime follow-up, not a gate (nobody plays music at 03:30): play something from MA on one Echo and confirm sound, pause and stop.

## 5. Rollback

Trigger: V1, V2 or V4 fails, V3 fails on a named household provider, or the operator reports broken Echo playback.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
git fetch origin main && git merge --ff-only origin/main
sed -i '' 's/tag: 2\.11\.3$/tag: 2.11.1/' "$F"
git diff -- "$F"           # exactly one changed line, back to 2.11.1
git commit --only "$F" -m 'revert(music-assistant): server back to 2.11.1 (plan music-assistant-server-2.11.2 rollback)'
git log -1 --format=%s && git show --stat HEAD
git push
```

Run the wait loop of step 2 with `WANT=ghcr.io/music-assistant/server:2.11.1`, wait 5 minutes, then repeat V1 (expect
`2.11.1 133 running`), V2, V3 and V4.

After a rollback, V7 does not apply: the sync times and the migration flag stay as 2.11.3 wrote them, and that is harmless (section 1.3).

Data restore is not expected, because no database schema changes. If 2.11.1 does not start on the data, restore `music-assistant-config` from the
last Longhorn backup taken before the change, with the app stopped, following `docs/sops/backup.md`; that is an operator decision. It
loses whatever MA wrote since that backup. **Do not use `/data/pre-2.11.0`**: it holds 2.10.16 data from before the last migration.

## 6. Interference notes

- **Wanted slot: nightly 2026-12-29**, once a reviewer has passed this version. The 24 h patch cooldown ends 2026-12-28T19:28Z. The
  Longhorn plan on Sunday 2027-01-24 restarts this pod and detaches its volume; do not run this plan next to it.

- `app-template-5.4.0` and `helm-drift-detection` both edit this HelmRelease. Neither is scheduled for a nightly.
- Home Assistant is not restarted, so no voice-link gate applies. Its Music Assistant entities are unavailable during the roll. If another
  plan in the same window restarts Home Assistant, let one finish and pass its gates before starting the other, or V4 is ambiguous.
- Echo Shows, HA speakers and the public Alexa skill lose Music Assistant for the few minutes of the restart. `music_follow_*`
  switches itself off if a followed player disappears for over a minute; both were off on 2026-12-28.
- The pod is `hostNetwork` and holds an RWO volume. Do not run it alongside a node drain.
