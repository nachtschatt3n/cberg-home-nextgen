---
plan_id: music-assistant-server-2.11.2
component: music-assistant-server
pr: null                              # no Renovate PR open on 2026-12-24 (release was hours old); the plan edits the tag directly
kind: image
current: "2.11.1"                     # measured 2026-12-24: deploy container `app`, and GET :8095/info server_version
target: "2.11.2"                      # published 2026-12-24T09:16:19Z, not a prerelease; index digest sha256:07fb767987d2589d797416bd5616b72c6f7833776becfeb35bff03117c2effdb
update_type: patch
risk: low                             # no schema change, no config migration, Alexa provider code unchanged (section 1.2-1.3)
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
rollback_class: git-revert            # all on-disk schema versions and the config migration code are identical (section 1.3)
finding_refs: [F-cf4da6a7, F-6729bf9e]
review: ready-for-go@2026-12-24       # plan-reviewer: 4 text blockers, all applied; 6/6 premises PASS
status: vetted
window: "nightly:2026-12-28"          # with n8n-2.50.20, this plan FIRST (section 1.5)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/music-assistant.md
  - docs/sops/backup.md
generated: "2026-12-24"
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
needs_replan: "digest-pinned-target: plan pins a sha256 next to 2.11.2; the digest of 2.11.3 cannot be re-derived here"
needs_replan_since: "2026-12-28"
---

# music-assistant-server 2.11.1 -> 2.11.2

## 1. Summary & why held

**1.1 What changes.** One image tag in
`kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml`. The sidecars `alexa-skill`
(`ghcr.io/alams154/music-assistant-skill`) and `po-token` (`brainicism/bgutil-ytdlp-pot-provider`) keep their pins, but they
are in the same pod and restart with it.

**Why held.** The breaking-change gate matched one line in the 2.11.2 release notes:

> Alexa provider is deprecated. Switch to Alexa Devices from the Community Catalog (by @OzGav in #9181)

We use this provider: `alexa` is enabled, with 11 Echo player records of which 3 are enabled.

**Security driver.** See `security_ref: F-6729bf9e`; the detail is on the finding record. Whether 2.11.2 clears it is decided by the
next security scan, not by this plan.

**1.2 What "deprecated" does in 2.11.2** (read from upstream PR #9181 and a diff of the 2.11.1 and 2.11.2 source trees):

- The PR changes `stage` from `experimental` to `deprecated` in the provider manifest and adds one message text. The provider's
  Python code and its requirement (`alexapy==1.40.1`) are identical in both versions. Nothing is removed.
- The server reads that stage in two places. `config/providers/setup` refuses to **add** a deprecated provider
  (`controllers/config/flows.py`, abort reason `provider_retired`), and the Marketplace stops suggesting it (`helpers/catalog.py`).
- An existing instance still loads. **Reconfigure** (the path for a renewed Amazon login) has no stage check, so it still works.
- The skill API it calls is unchanged, so `alexa-skill` needs no matching bump.
- **The trap:** on 2.11.2 or later, never delete the Alexa provider to "set it up fresh". It cannot be added again. Use Reconfigure.

The PR says the provider "is no longer maintained" and that "Users need to migrate manually". No removal date was found. The
earlier deprecated provider, `local_audio`, now fails at setup with a retirement notice, so expect the same in a later release.
Read the notes of every later MA release for the Alexa provider before bumping.

**1.3 The rest of the release.** Bug fixes and small enhancements.

- Schema versions are identical in both trees: library 76, auth 6, cache 9, audio analysis 1, API 133. The directory
  `controllers/config`, which holds the settings migrations, is also identical. No migration runs, and 2.11.1 can read what
  2.11.2 writes. The downgrade itself has not been exercised.
- Relevant here: a Home Assistant TTS message plays once instead of as a radio station (#9178), DLNA gap fix (#9177), YouTube Music
  Fast profile fix (#9208), queues stuck after a speaker loses its connection (#9275).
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

**1.5 Verdict and slot.** The hold is a false positive for this version: the flagged change does not alter a running setup. Suggested
slot: nightly 2026-12-28. The 24 h patch cooldown ends 2026-12-25T09:16Z; 12-26 is held by `absenty-drop-npm-runtime` alone and 12-27
by `headlamp-0.47.0`. The attended Longhorn plan on Sunday 2026-12-27 restarts this pod and detaches its volume, so take all section 2
baselines fresh on the night. If that Longhorn plan is unfinished or the volume is not `attached healthy`, do not run.

## 2. Pre-checks

**Never open MA's live sqlite files (`library.db`, `auth.db`, `audio_analysis.db`, `cache.db`) in the pod.** The commands below read
only `settings.json`, a plain file. No extra backup is needed: the nightly Longhorn backup is the restore point.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py music-assistant-server-2.11.2 --require-premises     # all PASS, no REFUSED
gh api repos/music-assistant/server/releases/tags/2.11.2 --jq '.prerelease'    # expect false; a 404 = release withdrawn: STOP
kubectl get volume music-assistant-config -n storage -o jsonpath='{.status.lastBackupAt}{"\n"}'   # must be < 26 h old, else STOP
curl -s -m 5 http://192.168.55.29:5000/alexa/intents | python3 -c "import sys,json;print('INTENTS',len(json.load(sys.stdin)['intents']))"
#   2026-12-24: INTENTS 27. Record it.
```

Write the two gate scripts and take the baselines:

```bash
cat > /tmp/ma-2112-prov.py <<'PY'
import json
d = json.load(open("/data/settings.json"))
for c in sorted(d["providers"].values(), key=lambda c: c["domain"]):
    print("PROV", c["domain"], "enabled" if c.get("enabled", True) else "disabled", "ERR" if c.get("last_error") else "ok")
a = [v for v in d["players"].values() if "alexa" in str(v.get("provider", ""))]
print("ALEXA_PLAYERS", len(a), "enabled", sum(1 for v in a if v.get("enabled", True)))
PY
cat > /tmp/ma-2112-ha.py <<'PY'
import importlib.util, json, sys
spec = importlib.util.spec_from_file_location("g", "runbooks/lib/ha-integration-gate.py")
g = importlib.util.module_from_spec(spec); spec.loader.exec_module(g)
st = {s["entity_id"]: s for s in g.HA(*g.load_credentials()).get("/api/states")}
F, OFF = "/tmp/ma-2112-ha.json", ("unavailable", "unknown", "MISSING")
if sys.argv[1] == "base":
    ids = sorted(e for e, s in st.items() if e.startswith("media_player.")
                 and s["attributes"].get("app_id") == "music_assistant" and s["state"] not in OFF)
    json.dump(ids, open(F, "w")); print("BASE", len(ids), *ids)
else:
    ids = json.load(open(F))
    lost = [e for e in ids if st.get(e, {}).get("state", "MISSING") in OFF]
    print("HA-FAIL" if lost or not ids else "HA-PASS", "checked", len(ids), "lost", lost)
PY
kubectl exec -i -n home-automation deploy/music-assistant-server -c app -- python3 - < /tmp/ma-2112-prov.py | tee /tmp/ma-2112-prov-before.txt
#   2026-12-24: 36 PROV lines; `ERR` only on airplay (disabled), smart_fades (disabled), ytmusic; ALEXA_PLAYERS 11 enabled 3
.venv/bin/python3 /tmp/ma-2112-ha.py base
#   2026-12-24: BASE 12, including kids_echo_dot, rest_room_echo_dot and guest_room_echo.
#   Any of those three missing = Alexa is already broken before the change: STOP, V4 could not judge the bump.
```

## 3. Steps

1. Change the tag.
   ```bash
   cd /Volumes/MacOffload/code/cberg-home-nextgen
   F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
   git fetch origin main && git merge --ff-only origin/main
   sed -i '' 's/tag: 2\.11\.1$/tag: 2.11.2/' "$F"
   git diff -- "$F"        # expect exactly: -              tag: 2.11.1  /  +              tag: 2.11.2
   git commit --only "$F" -m 'fix(container): update ghcr.io/music-assistant/server ( 2.11.1 -> 2.11.2 ) (plan music-assistant-server-2.11.2)'
   git log -1 --format=%s  # must be YOUR subject
   git show --stat HEAD    # only helmrelease.yaml
   git push
   ```
   If Renovate has opened a PR for 2.11.2 by then, leave it; it closes itself once the tag is on `main`.
2. Let the Flux webhook roll it out. Wait for the new image on the Deployment first, because `rollout status` reports success for the
   old generation before Flux has applied the change.
   ```bash
   WANT=ghcr.io/music-assistant/server:2.11.2; OK=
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
  PASS = `2.11.2 133 running`. FAIL prints `2.11.1`, or a JSON error when nothing listens.
- **V2 release and pod.** `kubectl get helmrelease music-assistant-server -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'`
  prints `True`, and `kubectl get pod -n home-automation -l app.kubernetes.io/name=music-assistant-server -o jsonpath='{.items[*].status.containerStatuses[*].ready} {.items[*].status.containerStatuses[*].restartCount}'`
  prints `true true true 0 0 0`. A crash loop shows `false` or a count above 0.
  CONTROL: metric kube_deployment_status_replicas_available — `{namespace="home-automation",deployment="music-assistant-server"}` reads 1 over the 5 min after `READY_AT`; 0 = pod not available.
- **V3 providers.**
  ```bash
  kubectl exec -i -n home-automation deploy/music-assistant-server -c app -- python3 - < /tmp/ma-2112-prov.py > /tmp/ma-2112-prov-after.txt
  diff <(grep -v '^PROV ytmusic' /tmp/ma-2112-prov-before.txt) <(grep -v '^PROV ytmusic' /tmp/ma-2112-prov-after.txt) && [ "$(grep -c '^PROV alexa enabled ok$' /tmp/ma-2112-prov-after.txt)" = 1 ] && echo V3-PASS || echo V3-FAIL
  ```
  CONTENTS ASSERTION: every configured provider is still present, enabled and free of a new load error, and all 11 Alexa player records
  remain — measured by the diff above, compared to the section 2 baseline. A provider that fails to load turns `ok` into `ERR`. An error on
  a cloud or metadata provider alone (rate limit, network) can be transient: re-run after 5 min, then record it. It is a rollback
  trigger only for `alexa`, `sendspin`, `hass`, `hass_players`, `chromecast` or `dlna`. `PROV alexa enabled ok` proves the provider
  loaded, not that the Amazon login worked; V4 proves the login.
- **V4 players, including Alexa.** `.venv/bin/python3 /tmp/ma-2112-ha.py check`
  CONTENTS ASSERTION: every MA player that was available in Home Assistant before is available again — measured by the script, compared
  to the section 2 list. PASS = `HA-PASS checked 12 lost []`. The Echo players only register after the Amazon login succeeds and the
  device list is read, so a broken Alexa provider lists the three Echo entities as lost. On `HA-FAIL`, wait 5 min
  and re-run once. Still lost: any of the three Echo entities, or three or more players = V4 FAIL (section 5). One or two non-Alexa players
  only = record and report, no rollback.
- **V5 skill API.** Repeat the `INTENTS` command from section 2. PASS = the baseline number (27).
- **V6 no migration ran.** `kubectl logs -n home-automation deploy/music-assistant-server -c app | grep -E -e 'Starting Music Assistant Server' -e 'Migrating .*database'`
  PASS = one start line with `version 2.11.2` and no `Migrating` line. No start line = the log was not read.
  Known-bad control: on 2026-12-24 the same command on the 2.11.1 pod (started 2026-12-20) printed its start line plus
  `Migrating database from version 58 to 76` and `Migrating auth database from version 5 to 6`, so it does match a migration. A `Migrating` line contradicts
  section 1.3: do not roll back by tag alone, stop and escalate.

Daytime follow-up, not a gate (nobody plays music at 03:30): play something from MA on one Echo and confirm sound, pause and stop.

## 5. Rollback

Trigger: V1, V2 or V4 fails, V3 fails on a named household provider, or the operator reports broken Echo playback.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml
git fetch origin main && git merge --ff-only origin/main
sed -i '' 's/tag: 2\.11\.2$/tag: 2.11.1/' "$F"
git diff -- "$F"           # exactly one changed line, back to 2.11.1
git commit --only "$F" -m 'revert(music-assistant): server back to 2.11.1 (plan music-assistant-server-2.11.2 rollback)'
git log -1 --format=%s && git show --stat HEAD
git push
```

Run the wait loop of step 2 with `WANT=ghcr.io/music-assistant/server:2.11.1`, wait 5 minutes, then repeat V1 (expect
`2.11.1 133 running`), V2, V3 and V4.

Data restore is not expected, because no schema changes. If 2.11.1 does not start on the data, restore `music-assistant-config` from the
last Longhorn backup taken before the change, with the app stopped, following `docs/sops/backup.md`; that is an operator decision. It
loses whatever MA wrote since that backup. **Do not use `/data/pre-2.11.0`**: it holds 2.10.16 data from before the last migration.

## 6. Interference notes

- `app-template-5.4.0` and `helm-drift-detection` both edit this HelmRelease. Neither is scheduled for a nightly.
- Home Assistant is not restarted, so no voice-link gate applies. Its Music Assistant entities are unavailable during the roll. If another
  plan in the same window restarts Home Assistant, let one finish and pass its gates before starting the other, or V4 is ambiguous.
- Echo Shows, HA speakers and the public Alexa skill lose Music Assistant for the few minutes of the restart. `music_follow_*`
  switches itself off if a followed player disappears for over a minute; both were off on 2026-12-24.
- The pod is `hostNetwork` and holds an RWO volume. Do not run it alongside a node drain.
