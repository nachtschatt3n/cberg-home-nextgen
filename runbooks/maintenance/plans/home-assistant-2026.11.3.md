---
plan_id: home-assistant-2026.11.3        # id kept on re-plan (2026-12-03, 2026-12-08); the target is now 2026.12.1
component: home-assistant
pr: null                          # no Renovate PR for 2026.12.1 yet (gh pr list, 2026-12-08 03:08 CET: empty). Section 3 takes the PR if one exists, else a direct two-pin edit.
kind: image
current: "2026.12.0"
target: "2026.12.1"
update_type: patch
risk: medium                      # whole-house Recreate restart; the patch also swaps the bundled go2rtc binary (1.9.15 -> 1.10.0); the gate needs a judgement call on the onkyo artifact (4.2)
est_duration_min: 40              # +10 for the voice-link gate (SOP Step 9; up to ~25 extra with device repairs)
needs_reboot: false
post_apply_gates: [ha-voice-link]   # mandatory after every HA restart (docs/sops/home-assistant-updates.md Step 9)
capability_change: false          # bug fixes and dependency bumps only; no new integration, route, permission or exposure (section 1)
rollback_class: git-revert        # no recorder, registry or config-entry version change for any domain we run (section 1); /config restore is the contingency only
security_ref: F-4547841c
finding_refs: [F-4547841c, F-ec028485]
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/home-assistant
    - deployment/home-assistant
    - pvc/home-assistant-config   # not edited; written by HA on start
  shared:
    - home-assistant-smarthome    # automations are off during the restart
    - mqtt
    - public-edge
    - monitoring
depends_on: []
conflicts_with:
  - talos-linux-1.14.6
  - longhorn-1.13.0
  - flux-reconciler-impersonation
  - helm-drift-detection
  - flux-oci-chart-sources
  - otbr-0.4.0
  - otbr-0.5.0
  - otbr-thread-rcp-recovery
  - teslamate-4.5
  - frigate-reolink-go2rtc-flv
  - dashcast-1.6.64
  - mealie-3.32.0
sops_refs:
  - docs/sops/home-assistant-updates.md
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
status: executed   # 2026-12-14 final scheduler: RETIRED executed: HA 2026.12.2 (newer than the 2026.12.1 target, newest upstream) live and stable ~2.9 days
window: null   # 2026-12-14: retired, no window
generated: "2026-12-08"
premises:
  - id: live-2026-12-0-recreate
    why: "Plan assumes this delta and a Recreate strategy (RWO volume). If this already reads 2026.12.1 the auto lane got there first: retire the plan."
    run: >-
      kubectl get deploy home-assistant -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}{" "}{.spec.strategy.type}'
    expect_exact: "ghcr.io/home-assistant/home-assistant:2026.12.0 Recreate"
  - id: live-init-2026-12-0
    why: "The certifi-patch init runs the same image and must move with the app."
    run: >-
      kubectl get deploy home-assistant -n home-automation -o jsonpath='{.spec.template.spec.initContainers[0].image}'
    expect_exact: "ghcr.io/home-assistant/home-assistant:2026.12.0"
  - id: git-pins-twice
    why: "App and certifi-patch init pins move together."
    run: >-
      grep -c 'tag: 2026.12.0' kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml
    expect_exact: "2"
  - id: hr-ready
    why: "A failing release would mask the result."
    run: >-
      kubectl get helmrelease home-assistant -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: config-volume-healthy
    why: "Restore contingency rests on this volume and its backup."
    run: >-
      kubectl get volume home-assistant-config -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
---

# home-assistant 2026.12.0 -> 2026.12.1

## 1. Summary and why held

**Re-plan, 2026-12-08.** The previous text of this file targeted 2026.12.0. That
version is live: both pins were moved by the operator-approved commit
`f74e66af3` (2026-12-03), and the running pod (started 2026-12-06 13:47 UTC by
the Ring patch commit `b3b656bda`) reports `.HA_VERSION` 2026.12.0. The file
keeps its id and now covers the next step, the patch **2026.12.1**.

**The target is the stable-channel head.** `plan-refine.py` flagged this plan
`channel-unresolved` because coverage could not confirm that. Measured
2026-12-08 03:06 CET:

- GitHub `home-assistant/core` `releases/latest` is `2026.12.1`, published
  2026-12-07 18:38 UTC, `prerelease=false`, `draft=false`.
- GHCR tags `stable`, `latest`, `2026.12` and `2026.12.1` all resolve to the same
  index digest (`sha256:fabc5f84...`); `2026.12.0` resolves to a different one
  (`sha256:c9919da0...`, the digest the live pod runs).
- PyPI `homeassistant` latest is `2026.12.1`.

**Is this really a held update?** Mostly not. The deny rule
`*home-assistant/home-assistant*` in `runbooks/auto-update-policy.yaml` is
`max: patch` with `post_apply_gate: ha-integration`, so a patch is AUTO-lane
work. This plan exists because the refiner could not retarget the old plan by
itself, and because an HA patch has been merged and reverted twice on a gate
artifact (F-ec028485, section 4.2). **If Step 0 of a window applies 2026.12.1
first and it stays, premise `live-2026-12-0-recreate` fails with the target
already live: retire this plan, do not re-plan it.**

Security driver: F-4547841c (detail in the DB only). Whether 2026.12.1 changes
that row is not established; the sweep's image scan decides.

### What 2026.12.1 changes, checked against this installation

Source: the 2026.12.1 release notes and `compare/2026.12.0...2026.12.1`
(59 commits, 138 files). The notes list no backward-incompatible change.
Live exposure measured 2026-12-08 against 261 config entries, 99 domains and
32 custom components.

| Upstream change | Our exposure | Verdict |
|---|---|---|
| Dockerfile: bundled go2rtc `1.9.15` -> `1.10.0`; `components/go2rtc/const.py` moves the expected version with it | 1 `go2rtc` config entry with empty data, so HA runs the bundled binary (live: `go2rtc version 1.9.15`). go2rtc 1.10.0 is a large upstream release (MSE player rewrite, WebRTC and RTSP changes) | **the one real risk in this patch**: camera live view in HA. Gated by 4.1 (entry must stay `loaded`) and 4.5 |
| MQTT: "Fix MQTT losing all subscriptions after a wildcard unsubscribe race" (`mqtt/client.py`) | 1 mqtt entry carrying Zigbee2MQTT and the heater/solar sensors | fix, wanted; 4.1 covers entity loss |
| UniFi: "Fix UniFi device temperature scaling" (values above 1000 are divided by 1000) | 2 unifi entries, 5 temperature sensors | values of affected sensors drop by a factor of 1000. Expected; see 4.6 |
| Template: "Restore template cover tilt options" | 1 template cover entity; 18 UI template entries are sensors and binary sensors | fix; 4.1 covers the entity |
| Music Assistant: "Play media on the selected Music Assistant player when it is in a group" | 1 music_assistant entry | behaviour fix; out of scope for this plan's gates (voice/Echo Show items belong to the ha-agent) |
| Matter: "Make Matter contact sensor the device's primary entity" | 1 matter entry | may shorten a friendly name; entity IDs unchanged |
| "Don't let numeric state trigger overwrite the trace of other runs" | 40 `numeric_state` uses in `automations.yaml` | trace-only fix |
| Alexa Devices: to-do items added by voice | `alexa_devices` is a CUSTOM component here and shadows core | no effect |
| Shelly (`aioshelly` 14.8.0, cover calibration), Hue (`aiohue` 4.9.3), ipp (`aioipp` 0.22.0), roborock, xbox, backup, frontend 20261125.5 | 59 shelly entries, 1 each of hue, ipp, roborock, xbox, backup | library and bug-fix bumps; 4.1 and 4.3 cover them |
| Picnic: config entry minor version 1 -> 2 | not configured | none |
| Other touched integrations (bosch_smart_camera, doorbird, duco, emby, eufy, freebox, homewizard, hotspring, icloud, immich, knx, lg_infrared, llama_cpp, motion_blinds, proxmoxve, reolink, solarlog, switchbot_cloud, switcher_kis, tellduslive, teslemetry, waze_travel_time, withings, ...) | no config entry | none |

**Rollback safety, measured on GitHub at both tags:**

- No file under `components/recorder/` is in the diff; the recorder schema
  constants are identical at both tags.
- `requirements_all.txt` changes 19 pins, none of them SQLAlchemy;
  `package_constraints.txt` changes only `home-assistant-frontend`.
- The only config-flow version change is `picnic` (not configured). No storage
  or registry file is touched.

So nothing forward-only happens and a `git revert` restores a loadable
2026.12.0.

**Temporary Ring patch (SOP Step 8).** `fcm_padding_patch.py` applies only to
`firebase-messaging` 0.4.5 with a matching file hash. Live: 0.4.5, init log
`fcm padding patch self-test: APPLIED`, HA log `LOCAL PATCH ACTIVE`. The diff
does not touch the ring manifest (`ring-doorbell==0.9.14` at both tags) nor any
firebase pin, so the patch is expected to keep applying. 4.4 checks it, because
a silent `SKIPPED` means Ring dings and motion pushes are dead again.

**Known gate artifact (carried over, F-ec028485).** The onkyo mute switches are
created lazily, only after the receiver answers a channel-muting query (analysis
in git history at `bede36a6f`). The entity registry holds 13 of them today. A
restart while the receiver is silent makes gate 4.1 report them gone. 4.2
tolerates exactly that and nothing else.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py home-assistant-2026.11.3 --require-premises   # 5/5, no REFUSED
gh api repos/home-assistant/core/releases/latest --jq '.tag_name'                          # 2026.12.1; anything newer: stop, re-plan
gh pr list --state open --search "home-assistant/home-assistant in:title" --json number,title   # note the PR number if one exists
kubectl exec -n home-automation deploy/home-assistant -c app -- cat /config/.HA_VERSION; echo   # 2026.12.0
kubectl get volume home-assistant-config -n storage -o jsonpath='{.status.lastBackupAt}{"\n"}' # < 26h old (daily 23:00 UTC job)
kubectl logs -n home-automation deploy/home-assistant -c certifi-patch | grep 'fcm padding'    # ... self-test: APPLIED
python3 runbooks/lib/ha-integration-gate.py snapshot --out /tmp/ha-2026.12.1-snap.json        # must exit 0; ~261 entries
python3 -c "import json;print([e for e in json.load(open('/tmp/ha-2026.12.1-snap.json'))['domains']['onkyo']['e'] if 'mute' in e])"
```

If the release head is newer than 2026.12.1, stop: the notes above do not cover
it. Record whether the last line lists any `switch.vsx_1131_mute_*` (4.2).

Then save the pre-roll log signature baseline (script dry-tested 2026-12-03; its
built-in control line must match or it aborts):

```bash
cat > /tmp/ha-sig.py <<'EOF'
import re, sys
pat = re.compile(r"Setup failed for (?:custom integration )?'?([\w\.]+)'?|Error setting up entry .*? for ([\w\.]+)"
                 r"|Unable to install package ([\w\-\.]+)|Migration handler not found for entry .*? for ([\w\.]+)|(Resource busy)", re.I)
sig = set()
for line in open(sys.argv[1], errors="ignore"):
    m = pat.search(re.sub(r"\x1b\[[0-9;]*m", "", line))
    if m:
        sig.add(next(g for g in m.groups() if g))
assert pat.search("ERROR [homeassistant.setup] Setup failed for custom integration 'wyzeapi': x"), "control failed"
print("\n".join(sorted(sig)))
EOF
POD=$(kubectl get pods -n home-automation -l app.kubernetes.io/name=home-assistant --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
START=$(kubectl get pod -n home-automation "$POD" -o jsonpath='{.status.startTime}')
kubectl logs -n home-automation "$POD" -c app --since-time="$START" > /tmp/ha-pre.log
wc -l < /tmp/ha-pre.log                                  # control: >= 1000 lines
python3 /tmp/ha-sig.py /tmp/ha-pre.log > /tmp/ha-pre.sig ; cat /tmp/ha-pre.sig
```

The pod has been up since 2026-12-06, so the kubelet may have rotated the boot
lines out of `/tmp/ha-pre.log`. That only makes the baseline smaller, which
makes 4.3 stricter, never laxer.

Do not power the receiver on or off during the window.

## 3. Steps

1. Move both pins. Use whichever applies:
   - **A Renovate PR for 2026.12.1 exists** (section 2): check it touches only
     `kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml`, both
     pins, checks green, then `gh pr merge <n> --squash` and `git pull --rebase`.
   - **No PR**: direct edit (dry-tested on macOS 2026-12-08 against a scratch
     copy; it changes exactly lines 49 and 82):

     ```bash
     F=kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml
     sed -i '' 's/tag: 2026\.12\.0$/tag: 2026.12.1/' "$F"
     git diff --stat -- "$F"        # 1 file changed, 2 insertions(+), 2 deletions(-)
     ```

     Resulting diff lines: `-              tag: 2026.12.0` /
     `+              tag: 2026.12.1`, twice. Commit with
     `git commit --only "$F" -F <msgfile>`, check `git log -1 --format=%s`, push.
2. `grep -c 'tag: 2026.12.1' kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml`
   must print `2`.
3. Wait for the Flux webhook rollout (Recreate; HA is down for a few minutes).
   If the HelmRelease is not `Ready` after 15 min, follow the SOP's Flux
   debugging; do not force anything.

The `*/5` CronJob `office/mealie-shopping-sync` calls HA and can leave Failed
pods during the restart. That alone is not a regression; gate 4.7 decides. Do
not run this in one health-gated batch with other updates (F-5c26f490).

## 4. Verification

CONTENTS ASSERTION: the running core reports 2026.12.1, every previously healthy
config entry and entity is still provided, the boot log has no new setup failure
signature, and the Ring patch still applies.

CONTROL: metric kube_deployment_status_replicas_available — 1 for home-automation/home-assistant after the roll

```bash
kubectl get pod -n home-automation -l app.kubernetes.io/name=home-assistant -o jsonpath='{..status.containerStatuses[*].image}{"\n"}{..status.initContainerStatuses[*].image}{"\n"}'  # both :2026.12.1
kubectl exec -n home-automation deploy/home-assistant -c app -- cat /config/.HA_VERSION; echo   # 2026.12.1 (2026.12.0 = the old pod is still serving)
python3 runbooks/lib/ha-integration-gate.py compare --snapshot /tmp/ha-2026.12.1-snap.json --settle 300; echo "gate rc=$?"
```

- **4.1 Gate.** Exit 0 = PASS. Exit 2 = not verified, never a pass. A failed
  entry prints as a row naming the domain; `go2rtc` not `loaded` is a roll back.
- **4.1a Voice link (mandatory, `docs/sops/home-assistant-updates.md` Step 9).**
  Run after the integration gate. `MERGED_AT` is the UTC time the bump was
  pushed (stamp `MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)` right after the push
  in section 3); the gate waits for the rollout's HA start, then 6.5 min:

  ```bash
  python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before "$MERGED_AT" --record /tmp/home-assistant-2026.11.3-voice.json; echo "voice rc=$?"
  ```

  Exit 0 = PASS or REPAIRED. **Exit 1 = FAIL: roll back (section 5).** Exit 2 =
  UNKNOWN: the gate has notified; do NOT roll back on an unknown. The only
  repair is the gate's own per-device restart button; never restart HA core as
  a repair. Record the gate's last stdout line (`HA-VOICE-LINK: ...`) in
  `autonomy-record.py record --notes` and keep the `--record` JSON with the run
  notes.
- **4.2 Onkyo tolerance.** Exit 1 is tolerated only if every row meets all of
  these:
  - the row is `entity-gone`, integration `onkyo`, entity `switch.vsx_1131_mute_*`;
  - the onkyo config entry is `loaded`;
  - `media_player.vsx_1131` exists without `restored: true` (read via `hactl`).

  Any other row, including any other onkyo entity: roll back.
- **4.3 Boot log.** A config entry can sit in `setup_retry` without changing
  entity rows, so read the log as well:

  ```bash
  POD=$(kubectl get pods -n home-automation -l app.kubernetes.io/name=home-assistant --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
  START=$(kubectl get pod -n home-automation "$POD" -o jsonpath='{.status.startTime}')
  kubectl logs -n home-automation "$POD" -c app --since-time="$START" > /tmp/ha-post.log
  wc -l < /tmp/ha-post.log                                   # >= 1000, else not verified
  python3 /tmp/ha-sig.py /tmp/ha-post.log > /tmp/ha-post.sig
  comm -13 /tmp/ha-pre.sig /tmp/ha-post.sig                  # PASS = no output
  ```

  - Any new signature (a domain name, a package name, `Resource busy`) is a
    regression. Trace it to what it controls in the house before deciding, and
    roll back unless the cause is plainly external (e.g. a vendor cloud 5xx).
    Record that reasoning; do not dismiss it as noise.
  - Check the four SOP canaries explicitly: `alexa_devices`, `dirigera_platform`,
    `dwd_weather`, `custom_conversation`.
- **4.4 Ring patch (SOP Step 8).**

  ```bash
  kubectl logs -n home-automation "$POD" -c certifi-patch | grep 'fcm padding'           # APPLIED
  kubectl exec -n home-automation "$POD" -c app -- pip show firebase-messaging | head -2  # Version: 0.4.5
  grep -ciE 'LOCAL PATCH ACTIVE' /tmp/ha-post.log                                         # >= 1
  grep -ciE 'LOCAL PATCH SKIPPED|Incorrect padding' /tmp/ha-post.log                      # 0
  ```

  `SKIPPED`, a version other than 0.4.5, or `Incorrect padding`: the bump is not
  the fault, but Ring pushes are down. Do not roll back for this alone; follow
  SOP Step 8 (check upstream, remove or re-port the patch) and report it.
- **4.5 go2rtc.** `kubectl exec -n home-automation "$POD" -c app -- /bin/go2rtc -version`
  prints `1.10.0` (it prints `1.9.15` today), and
  `kubectl exec -n home-automation "$POD" -c app -- sh -c 'ps | grep -c "[g]o2rtc"'`
  prints `1` (`0` = HA could not start the binary). Then open one camera live
  view in the HA frontend in Chrome and confirm the picture moves. A blank or
  frozen live view with the entry `loaded`: roll back.
- **4.6 Observations, not gates.** The 5 UniFi device temperature sensors may
  read lower by a factor of 1000 (the upstream fix). If an automation or
  dashboard threshold was tuned to the old scale, hand that to the ha-agent.
- **4.7 Mealie sync.** After HA is up, the newest `mealie-shopping-sync` Job
  must be Complete:
  `kubectl get jobs -n office --sort-by=.metadata.creationTimestamp | grep mealie-shopping-sync | tail -3`.
  A run that started after HA was ready and still fails: roll back.
- **4.8 SOP checks.** Run `docs/sops/home-assistant-updates.md` Steps 2, 3 (HmIP
  within 15 min), 4 (Alexa todo round-trip, removing by the STORED summary) and
  7. Step 5 is at discretion for a patch.

On success: note the result on F-ec028485. Leave F-4547841c to the sweep's
re-scan.

## 5. Rollback

1. `git log --format='%h %s' -3 -- kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml`
2. `git revert <bump-sha>` and push. Both pins return to 2026.12.0.
   Stamp `REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)` at the push. The revert
   is itself an HA restart, so once it has rolled out run the voice-link gate
   in its rollback form (replaces 4.1a):

   ```bash
   python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$REVERTED_AT" --record /tmp/home-assistant-2026.11.3-voice-rollback.json; echo "voice rc=$?"
   ```

   Exit 0 = pass. Exit 1 or 2 = the gate has already notified; NO second
   rollback and NO HA core restart. Record the gate's last line
   (`HA-VOICE-LINK: ... (after rollback)`) in `autonomy-record.py record --notes`.
3. Confirm the following:
   - `.HA_VERSION` reads `2026.12.0`.
   - `comm -13 /tmp/ha-pre.sig <new post.sig>` is empty.
   - Gate compare against the same snapshot passes (4.2 applies).
   - 4.4 reads `APPLIED` and `/bin/go2rtc -version` reads `1.9.15`.
4. No leftovers are expected: no config entry, registry or recorder version
   changes for a domain we run (section 1).
5. Contingency, operator present: an entry shows `migration_error`, or `/config`
   is damaged. The git revert is not enough. Stop, scale nothing by hand, and
   restore `/config` from the newest Longhorn backup of volume
   `home-assistant-config`, per `docs/sops/home-assistant-updates.md` section 11.
   Section 2 checked that the backup is less than 26h old.

## 6. Interference notes

- One Recreate restart of the whole smart home. Serialize with the plans in
  `conflicts_with`:
  - the otbr plans flap the HA thread/otbr integrations, and their gates run in
    the HA pod;
  - longhorn and talos move the RWO `/config` volume;
  - `frigate-reolink-go2rtc-flv` changes camera streams the same night this plan
    swaps HA's go2rtc, which would make 4.5 ambiguous;
  - `dashcast-1.6.64` and `mealie-3.32.0` already name this plan; the entries
    here make that symmetric.
- Dropped from `conflicts_with`: `postgres-digest-refresh-2026-11` and
  `kube-prometheus-stack-93.3.0` (both `superseded`). Any NEW same-night
  kube-prometheus-stack bump still conflicts: Prometheus is the window
  instrument (CONTROL line above).
- Repo corrections, not made by this plan:
  - (a) `docs/sops/home-assistant-updates.md` Step 1 points at
    `runbooks/maintenance/plans/home-assistant-2026.10.1.md` section 4.3 for the
    dry-tested log gate. That file no longer exists. The `/tmp/ha-sig.py`
    signature diff above is a replacement candidate for the SOP.
  - (b) `ha-integration-gate.py` should handle the lazily created onkyo mute
    switches, narrowly. A blanket `restored` tolerance would hide real removals.
    Until then, every HA bump can be reverted on this artifact (F-ec028485).
  - (c) F-18d893b4 ("25 integration errors") is the standing baseline. This plan
    gates on the delta, not on that count.
