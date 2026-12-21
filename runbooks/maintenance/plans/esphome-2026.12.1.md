---
plan_id: esphome-2026.12.1
component: esphome
pr: 753                               # renovate/ghcr.io-esphome-esphome-2026.x (Renovate retitled it 2026.11.1 -> 2026.12.2), single file: kubernetes/apps/home-automation/esphome/app/helmrelease.yaml
kind: image
current: "2026.11.1"
target: "2026.12.2"                   # re-planned 2026-12-21: stable-channel head (plan_id/filename kept as esphome-2026.12.1)
update_type: minor                    # CalVer month bump; also supersedes the pending 2026.11.3 patch PR #596 (F-ba1b53ad)
risk: low                             # dashboard/compiler container only: no device is reflashed by this plan; none of our 4 configs uses any component on the 2026.12.x breaking list (section 1.3); 2026.12.2 adds no breaking items
est_duration_min: 20
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/esphome             # values.controllers.esphome.containers.app.image.tag
    - deployment/esphome              # strategy Recreate (measured live), hostNetwork, 1 replica: ~30-60 s with no dashboard
    - pvc/esphome-config              # longhorn-static RWO, mounted /config: device YAMLs + .esphome build cache; image writes only the build/package cache
  shared: [authentik]                 # HTTPRoute esphome on envoy-internal behind forward-auth (outpost ak-outpost-esphome-forward-auth); route/policy NOT changed, read by V4 only
depends_on: []
conflicts_with:
  - app-template-5.4.0                # why: edits the SAME object (helmrelease/esphome chart.spec.version); two HR upgrades of one release in one window make a failed upgrade/rollback unattributable
exclusive: false
security_ref: F-a7210e32              # driver: fixable finding on the 2026.11.1 image; detail lives in the findings DB only
capability_change: false              # same dashboard, same port 6052, same route/auth; no device firmware changes until an operator reflashes (out of scope)
rollback_class: git-revert
finding_refs: [F-a7210e32, F-2135641a, F-ba1b53ad]   # security driver, this version finding, and the superseded 2026.11.3 patch finding
status: draft
window: null
premises:
  - id: esphome-live-image
    why: >-
      The plan bumps FROM 2026.11.1. If the live image already reads 2026.12.2 the work is done (retire the plan); any other
      value means the rollback target in section 5 is wrong. Prints a different string and fails.
    run: kubectl get deploy esphome -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/esphome/esphome:2026.11.1"
  - id: esphome-hr-ready
    why: >-
      A HelmRelease that is not Ready before the change would make a post-change failure unattributable. Anything but True fails.
    run: kubectl get helmrelease esphome -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: esphome-strategy-recreate
    why: >-
      RWO Longhorn PVC on a single replica: RollingUpdate would race a second pod onto the volume (Multi-Attach). Prints
      RollingUpdate and fails.
    run: kubectl get deploy esphome -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: esphome-volume-healthy
    why: >-
      The config PVC holds the only copy of the device YAMLs. A degraded/faulted volume before a pod restart is a stop. Prints
      degraded/faulted and fails.
    run: kubectl get volume esphome-config -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn-rwo-multi-attach.md
generated: "2026-12-21"               # re-planned in place (needs_replan channel-unresolved); first drafted 2026-12-18
---

# esphome 2026.11.1 -> 2026.12.2

(plan_id stays `esphome-2026.12.1` so window stamps and findings keep resolving; the target was moved to the stable head on 2026-12-21.)

## 1. Summary & why held

**What changes.** Only the ESPHome dashboard/compiler container (`ghcr.io/esphome/esphome`) in
`kubernetes/apps/home-automation/esphome/app/helmrelease.yaml` (app-template 5.3.0, 1 replica, `hostNetwork: true`,
strategy Recreate, PVC `esphome-config` longhorn-static mounted at `/config`). The container compiles firmware and serves
the dashboard; it does NOT push firmware to devices by itself. Devices keep running their current firmware until someone
presses Install/OTA in the dashboard or in HA. Reflashing devices is out of scope for this plan (see 1.4).

**2026-12-21 re-plan: target is 2026.12.2, the stable-channel head.** Primary sources, read 2026-12-21:
`gh release list -R esphome/esphome` shows 2026.12.2 (published 2026-12-20T23:53Z, `isPrerelease: false`) as Latest, and on
ghcr the `:stable`, `:latest` and `:2026.12.2` manifests resolve to the same index digest. So 2026.12.2 IS the stable head; coverage
had not seen it yet (it was 6 h old when plan-refine ran). Renovate has already retitled PR #753 to `2026.11.1 → 2026.12.2`
(diff: one line, `tag: "2026.11.1"` -> `tag: "2026.12.2"`). PR #596 (2026.11.3) is superseded by it.
2026.12.2 release notes contain 12 bug-fix items and **no breaking-change item**. Checked against our configs:
`[esp32_ble] Keep the BLE memory on Arduino 4` (#24451) applies to Arduino builds only, and g32-display-bt is `framework: esp-idf`.
`[core] Replace invalid UTF-8 when escaping JSON strings` (#24473), `[mdns] espressif/mdns 1.16.1` (#24484) and
`[core] Export std::abs to user lambdas` (#24604) are firmware-side and behaviour-preserving. The rest (remote_transmitter on ESP8266,
ESP32-C5 RAM line, ESP8266 web_server_base warning, store_yaml gfonts, sx127x, hub75, openthread on P4) name components or chips
we do not use. Everything in 1.3 below still applies: 2026.12.2 contains every 2026.12.0/12.1 change.

**Why it was held.** G3 breaking-change signal. The 2026.12.1 notes carry one item tagged breaking:
"[esp32_camera_web_server] Stop other sites from reading the camera stream (esphome#24431, breaking-change)". 2026.12.0
(published 2026-12-16) adds 24 breaking items. The security driver is cited as `security_ref: F-a7210e32` (detail is in the DB only).

**1.3 Impact on OUR device configs (measured live 2026-12-18 in the running pod; re-checked 2026-12-21: same 4 configs + secrets.yaml, camera grep still empty).** `/config` contains 4 active configs:
`apollo-plant-sensor-1.yaml`, `apollo-pump-plant-1.yaml` (both are thin wrappers around remote `github://ApolloAutomation/...`
packages), `g32-display-bt.yaml` and `test-screen1.yaml` (ESP32-S3, `framework: esp-idf`, lvgl/spi/psram/ledc/ble_client/
esp32_ble_tracker). Plus `archive/test.yaml` (inactive).
- `esp32_camera` / `esp32_camera_web_server`: a case-insensitive `grep -ril camera /config --include=*.yaml` returns **nothing**.
  Our configs do not use it, so the 2026.12.1 breaking item does not apply.
- 2026.12.0 breaking items against our components:
  - `[esp32][esp32_ble][bluetooth_proxy] Reject BLE feature settings that break connections or the build` (#23548). g32-display-bt
    uses `esp32_ble_tracker` + `ble_client`. This is a config-validation change, so V3 below (`esphome config`) will fail if it
    rejects our settings. It cannot break a running device.
  - `Raise the ESP-IDF minimum to 5.4.3` (#23545) / `Drop ESP-IDF 5.1` (#23520). Our esp-idf configs pin no framework `version:`,
    so they take the default. No config edit is needed, but the next compile is a full rebuild (cache miss, several minutes, burst to the 4Gi limit).
  - `[esp32][preferences] Store small preferences as single NVS entries; downgrades reset preferences` (#22127). This is
    **forward-only on the DEVICE side**. Once a device is flashed with >=2026.12.0 firmware, flashing it back to older firmware
    resets its saved preferences (g32-display-bt has a `restore_value: true` global and `restore_mode` lights). The image bump
    does not trigger it; reflashing a device does.
  - `[core] Hash entity keys from the raw name again` (#23400). This affects API entity keys after a device is reflashed, not the
    dashboard. Out of scope for this plan; flag for the operator before any reflash.
  - The rest (remote_base Toto, canbus, nrf52, openthread, wifi enable_sae_pk, TLS curves, tx20, havells_solar, cover on_open,
    combination, hm3301, light addressable_set, espnow/udp, mmc5983, haier, api on_client_synced, sx126x/127x, epaper_spi) name
    components that none of our configs use.
- 2026.12.1 non-breaking items of note: `[wifi] Turn off ESP-IDF 6's WPA3 compatible mode by default`. Our SSID is WPA2, and the
  change only takes effect after a reflash.

**1.4 Verdict.** For the dashboard image this is effectively a false-positive hold, so `risk: low`. The real risk sits in the
device reflash afterwards, which this plan does not do. Operator note: when reflashing devices onto 2026.12.x, do it one device
at a time, attended, and treat it as one-way (#22127).

## 2. Pre-checks

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py esphome-2026.12.1 --require-premises     # all PASS, no REFUSED
gh pr view 753 --json state,mergeable,statusCheckRollup -q '.state, .mergeable, [.statusCheckRollup[] | select(.name=="Flate Render Gate") | .conclusion]'
#   expect OPEN, MERGEABLE, ["SUCCESS"]
gh pr diff 753          # expect exactly one hunk: tag: "2026.11.1" -> tag: "2026.12.2". Any other tag: STOP, the notes review in section 1 does not cover it
kubectl get volume esphome-config -n storage -o jsonpath='{.status.lastBackupAt}{"\n"}'   # must be < 26 h old (was 2026-12-20T23:02Z on 2026-12-21)
# Baseline config validation on the CURRENT image, so a V3 failure can be attributed to the new version.
# Each line should end in "Configuration is valid!"; record any that do not. A config that already fails here is pre-existing, not a regression.
for f in apollo-plant-sensor-1 apollo-pump-plant-1 g32-display-bt test-screen1; do
  printf '%s: ' "$f"; kubectl exec -n home-automation deploy/esphome -- esphome config "/config/$f.yaml" 2>&1 | grep -iE 'configuration is valid|failed config|error' | tail -1
done | tee /tmp/esphome-2026.12.1-baseline.txt
```
Stop if any premise fails, CI is not green, or the Longhorn backup is stale.

## 3. Steps

1. Merge the Renovate PR (single-line change, already CI-gated):
   ```bash
   gh pr merge 753 --squash
   MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo "$MERGED_AT"
   git -C /Volumes/MacOffload/code/cberg-home-nextgen pull --ff-only
   grep -n 'tag: "2026.12.2"' /Volumes/MacOffload/code/cberg-home-nextgen/kubernetes/apps/home-automation/esphome/app/helmrelease.yaml
   #   expect one line: tag: "2026.12.2"
   gh pr view 596 --json state -q .state   # Renovate closes the superseded 2026.11.3 PR on its next run; if still OPEN, leave it (never merge it after 753)
   ```
2. Let the Flux webhook roll it out (no manual reconcile). Wait for the new pod:
   ```bash
   kubectl rollout status deploy/esphome -n home-automation --timeout=300s
   ```
   (Recreate: expect 30-60 s with no dashboard; the image pull is about 1 GB.)

## 4. Verification

- **V1 CONTENTS ASSERTION, running image.**
  `kubectl get pod -n home-automation -l app.kubernetes.io/name=esphome -o jsonpath='{.items[*].spec.containers[0].image}'`
  PASS = exactly `ghcr.io/esphome/esphome:2026.12.2`. FAIL prints `:2026.11.1` (HR not upgraded or remediated back) or two
  images (stuck rollout). `rollout status` alone can green-light the old generation (feedback_rollout_status_old_generation).
- **V2 HR and pod health.** `kubectl get helmrelease esphome -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.lastAttemptedRevision}'`
  must be `True 5.3.0`, and the pod `restartCount` must be `0` after 5 min. FAIL: `False` plus an upgrade-failed message, or the
  restart count climbing (crash loop).
  CONTROL: metric kube_deployment_status_replicas_available{namespace="home-automation",deployment="esphome"}. This must read 1
  over the 5 min after `$MERGED_AT`; it reads 0 during a crash loop.
- **V3 CONTENTS ASSERTION, the new compiler accepts our device configs.** Re-run the section-2 loop against the new pod and diff:
  ```bash
  for f in apollo-plant-sensor-1 apollo-pump-plant-1 g32-display-bt test-screen1; do
    printf '%s: ' "$f"; kubectl exec -n home-automation deploy/esphome -- esphome config "/config/$f.yaml" 2>&1 | grep -iE 'configuration is valid|failed config|error' | tail -1
  done | tee /tmp/esphome-2026.12.1-after.txt
  diff /tmp/esphome-2026.12.1-baseline.txt /tmp/esphome-2026.12.1-after.txt && echo V3-PASS
  ```
  PASS = no diff (every baseline-valid config still prints "Configuration is valid!"). FAIL: a line flips to "Failed config" or
  an `ERROR` line. That is how the #23548 BLE rejection or a removed option would show up, and it blocks the next firmware build.
  The grep is case-insensitive on purpose, and the exit code is not used. A V3 FAIL with V1/V2 green is **not** a rollback
  trigger: the dashboard works and the devices are untouched. Record it and raise it to the operator as a config fix needed
  before any reflash. Roll back only if the operator wants the old compiler available right away.
- **V4 dashboard serves.** `POD_IP=$(kubectl get pod -n home-automation -l app.kubernetes.io/name=esphome -o jsonpath='{.items[0].status.podIP}'); curl -s -m 10 "http://$POD_IP:6052/" | grep -ci esphome`
  PASS = count >= 1 (hostNetwork, so the pod IP is the node IP and is reachable from the Mac on VLAN 55). FAIL: curl prints
  nothing or reports connection refused, and the count is 0. Also open `https://esphome.<domain>` in Chrome through Authentik and
  confirm the device list shows all 4 configs. That page is the only check of the route and forward-auth path, which this plan
  does not change.

## 5. Rollback

Trigger: V1, V2 or V4 fails, or the operator asks after a V3 fail.
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git pull --ff-only
SHA=$(git log -1 --format=%H --grep='esphome' -- kubernetes/apps/home-automation/esphome/app/helmrelease.yaml); git show --stat "$SHA"   # confirm it is the PR 753 squash
git revert --no-edit "$SHA"
git log -1 --format=%s        # confirm the subject is YOUR revert (shared worktree)
git push
kubectl rollout status deploy/esphome -n home-automation --timeout=300s
kubectl get pod -n home-automation -l app.kubernetes.io/name=esphome -o jsonpath='{.items[*].spec.containers[0].image}'   # expect ghcr.io/esphome/esphome:2026.11.1
```
Then re-run V2 and V4. The image writes only the build/package cache under `/config/.esphome`, and 2026.11.1 rebuilds that
cache on its next compile, so nothing on the PVC has to be restored. If device YAMLs turn out to be damaged (not expected),
restore `esphome-config` from last night's Longhorn backup (CronJob `storage/daily-backup-all-volumes`) following
`docs/sops/backup.md`. **No device firmware has to be rolled back, because none was flashed.** If an operator did reflash a
device on 2026.12.x during the window, do not downgrade that device casually: #22127 resets its saved preferences.

## 6. Interference notes

- `conflicts_with: app-template-5.4.0`: that plan edits the chart version of this same HelmRelease. Do not run both in one
  window. app-template is vetted for sat-attended 2027-01-09; this plan fits the nightly.
- `multus-macvlan-foundation` also touches this HelmRelease (it drops hostNetwork), but its status is `reference` with no window,
  so no conflict is declared. Re-check if it gets scheduled.
- Shared: Authentik forward-auth (`ak-outpost-esphome-forward-auth`, kube-system) and the envoy-internal route are only read by
  V4. An authentik plan in the same window would make the Chrome check in V4 ambiguous, but not V1-V3. That is a run-order note,
  not a conflict.
- No HA restart, no node reboot, no device OTA. HA's ESPHome integration talks to the devices directly, so a 30-60 s dashboard
  gap has no effect on HA.
- The first compile after the bump is a full rebuild (ESP-IDF minimum raised) and bursts to the 4Gi/4 CPU limit on the node.
  Do not start one during the window.
