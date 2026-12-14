---
plan_id: otbr-thread-rcp-recovery
component: otbr
pr: null                              # no open Renovate PR: a sweep FINDING (F-16d94a1b). The image half (Renovate #627,
                                      #   v0.4.0 -> v0.5.0) is already MERGED (bf7e6e8e8, 2026-12-01); this plan carries its first start
kind: infra
current: "SLZB-06P7 192.168.33.238 (MAC 0C:DC:7E:36:F8:04): core v3.3.8.dev3 (fw_channel dev, sel_fw_channel any), radio CC2652P7 zb_type 2 (thread) zb_version 20260304; otbr Deployment replicas 0 since 371bac303 (2026-10-30); image ghcr.io/ownbee/hass-otbr-docker:v0.5.0 in git and in the Deployment spec since bf7e6e8e8 (Renovate #627, 2026-12-01); v0.5.0 has never run"
target: "same unit on core SLZB-OS v3.4.3.dev1 (radio firmware UNCHANGED at 20260304), RCP answers a Spinel PROP_VALUE_GET, otbr back at replicas 1 and attached to the same Thread network; otbr runs v0.5.0 (first start of the new image; otbr-0.5.0 retired 2026-12-12, runtime proof moved here)"
update_type: n/a
risk: medium                          # the device action is a ONE-WAY core flash (v3.3.8.dev3 is no longer on the OTA list),
                                      #   and the scale-up is also the FIRST start of v0.5.0 (new OpenThread stable
                                      #   v2026.10.0, stricter configure step). Its only consumer chain is otbr, which is
                                      #   already at 0: matter-server has 0 commissioned devices and the Thread mesh runs on
                                      #   the Apple border routers. The cluster side is single-file git commits (5.2/5.3)
est_duration_min: 130                 # 15 pre-checks + 5 backup + 10 flash + 5 Spinel probe + 10 commit/reconcile
                                      #   + 5 post-start capture + 30 soak + 10 verification = 90
                                      #   +15 for the one allowed forward firmware fallback (3.4)
                                      #   +25 for the image branch (5.2: tag v0.5.0 -> v0.4.0, Recreate, gates again)
needs_reboot: false                   # no NODE reboot. The SLZB unit reboots itself as part of the core flash
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/otbr                # git: controllers.otbr.replicas 0 -> 1 (reverse of 371bac303's HR hunk ONLY);
                                      #   in branch 5.2 only, one more commit: image tag v0.5.0 -> v0.4.0
    - deployment/otbr                 # 0 -> 1, strategy Recreate (verified live 2026-12-12), pinned to k8s-nuc14-03
    - pvc/otbr-data                   # Longhorn volume pvc-da17b5c6-... is DETACHED today and ATTACHES on scale-up;
                                      #   holds /data/thread. v0.5.0's migrate_otbr_settings.py and the new OT stack
                                      #   run against it on start. Restore point: Longhorn backup-9a33d6613f894baa (2.9)
    - service/otbr                    # not edited
    - httproute/otbr                  # not edited (envoy-internal); BackendsAvailable flips to True with the pod (F-9ee883ad)
  shared:
    - device/slzb-06p7-thread-192.168.33.238   # the ONLY device this plan acts on. UniFi: Guest Room USW SW-8 PORT 7
                                               #   (Ethernet MAC 0c:dc:7e:36:f8:07, UniFi alias "SLZB-06 Router-basement")
    - unifi/guest-room-usw-sw-8       # power-cycle fallback is PORT 7 of the switch that ALSO powers the Zigbee
                                      #   coordinator on PORT 4. Never port 4, never a switch restart
    - thread-mesh                     # our Border Router rejoins the Apple-provisioned Thread network
    - host-netfilter/k8s-nuc14-03     # otbr-agent (hostNetwork) rewrites the node's ip(6)tables on start
    - host-routes/k8s-nuc14-03        # NEW with v0.5.0 (OT v2026.10.0): routes to external networks announced by OTHER
                                      #   BRs are no longer added to the host; matter-server shares this namespace
    - home-assistant/otbr-integration # HA config entry otbr -> http://192.168.55.13:8081 recovers (no HA restart)
    - matter-server                   # same node, consumes Thread routes; 0 commissioned devices today
    - storage/longhorn                # one volume attach (otbr-data)
    - monitoring                      # gate 4.4 cross-checks kube-state-metrics through Prometheus
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): cilium-1.20.5, home-assistant-2026.11.3
  - otbr-0.4.0                        # rolls the SAME Deployment; it depends_on THIS plan and needs a running pod.
                                      #   Never the same slot (and it must be re-targeted to v0.5.0, section 6)
  - talos-linux-1.14.6                # node roll reboots k8s-nuc14-03 (otbr's pinned node) and flushes host netfilter
  - talos-power-tuning-ab             # node-level apply-config on the same node set; keep attribution clean
  - longhorn-1.13.0                   # reciprocal: scale-up ATTACHES otbr-data; never during a Longhorn engine move
  - kube-prometheus-stack-94.7.1      # reciprocal (open draft): gate 4.4 reads Prometheus, the window's shared instrument
                                      #   host networking/netfilter attribution for a hostNetwork pod
  - helm-drift-detection              # injects driftDetection into every HR incl. helmrelease/otbr; the scale-up is a
                                      #   Helm upgrade of that release. Attribution
  - longhorn-priority-class-critical  # reciprocal (exclusive, sun-attended:2026-12-27): same pod/volume
  # otbr-0.5.0 is RETIRED (status executed/obsolete 2026-12-12): v0.5.0 landed via Renovate #627, its runtime proof is
  #   folded into this plan (sections 1.2, 3.6, 4.9-4.11, 5.2). kube-prometheus-stack-93.3.0 removed (superseded).
  # plan-refine 2026-11-26: dead ref(s) music-assistant-skill-b1ef33a, iobroker-v12.0.0-digest-005ba9c pruned
exclusive: false
security_ref: null
capability_change: false              # restores the behaviour that ran 2026-09-03 .. 2026-10-28. The core flash adds no
                                      #   feature we use (socket-server mode, same radio firmware, same RCP role). v0.5.0:
                                      #   "No environment variables were added or removed"; its OT route change REMOVES
                                      #   behaviour (fewer host routes), it adds no feature, route, permission or exposure
rollback_class: one-way               # the core flash cannot return to v3.3.8.dev3 (not offered by the OTA API). The
                                      #   git half (replicas, image tag) is clean reverts, and /data/thread has a named
                                      #   Longhorn restore point (section 5)
autonomy_override: human-gated        # operator-attended: the flash is OPERATOR-ONLY in the SLZB web UI
finding_refs: [F-16d94a1b, F-6b96ab0c, F-9ee883ad, F-fd31dccc]
                                      # F-16d94a1b RCP root cause (open). F-6b96ab0c applications.md says otbr re-enabled
                                      #   while live is 0 (closes once replicas is back at 1). F-9ee883ad HTTPRoute otbr
                                      #   BackendsAvailable=False (closes on scale-up). F-fd31dccc predicted the v0.5.0
                                      #   auto-merge; it is REALISED (bf7e6e8e8): update/close it after this run.
                                      #   F-3264f551/F-647d65c6 resolved 10-30
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "sun-attended:2027-01-03"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED, operator-only SLZB flash); 130m needs sun: 12-20 has 80m left, 12-27 is exclusive; ALONE in the slot: nearly every open plan declares touches.shared monitoring, and a shared slot raises an INTERFERENCE warning (SOP maintenance-windows Test 3)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/zigbee2mqtt.md          # 4d-bis (read-only SLZB endpoints; never guess /api2 actions) and 4f rung 5
  - docs/sops/longhorn.md             # the otbr-data attach on scale-up
  - docs/sops/backup.md               # restore point backup-9a33d6613f894baa, restore + Case A bind (5.4)
  - docs/sops/storage-safety.md       # never delete pvc/otbr-data: its PV is reclaim Delete
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-16"               # re-planned 2026-11-30 and 2026-12-12 (reviewer corrections, v0.5.0 folded in)
premises:
  - id: otbr-scaled-to-zero-live
    why: >-
      The plan starts from the 371bac303 state. If replicas is not 0, someone already scaled otbr
      back (or a pod is crash-looping again): re-diagnose before touching the device.
    run: kubectl get deploy otbr -n home-automation -o jsonpath='{.spec.replicas}'
    expect_exact: "0"
  - id: otbr-no-pod
    why: >-
      The Spinel probe in 3.3 needs the SLZB socket free. The socket server serves one client, so a
      running otbr pod would hold it and make the probe meaningless.
    run: kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o name | wc -l
    expect_exact: "0"
  - id: hr-content-equals-renovate-627
    why: >-
      Step 3.5 reverse-applies ONLY the helmrelease hunk of 371bac303 on top of the file as Renovate
      #627 (bf7e6e8e8, v0.4.0 -> v0.5.0) left it. Any later edit (an app-template chart bump such as
      open finding F-cf5d675b, otbr-0.4.0's env pins, a replicas change) makes this fail, which is
      correct: re-measure the 2.1b reverse-apply check and the diff in 3.5, do not re-pin.
    run: git diff bf7e6e8e8b6172ad713bf203819957dc0eacf53e HEAD -- kubernetes/apps/home-automation/otbr/app/helmrelease.yaml | wc -l
    expect_exact: "0"
  - id: repo-replicas-zero
    why: >-
      Git must still say replicas 0, exactly once, so the scale-up commit is the one reviewed change.
    run: "git show HEAD:kubernetes/apps/home-automation/otbr/app/helmrelease.yaml | grep -c 'replicas: 0'"
    expect_exact: "1"
  - id: rcp-target-is-wired-p7
    why: >-
      Every device step is aimed at 192.168.33.238. If NETWORK_DEVICE moved (back to the WiFi P7 at
      .32.70, or anything else) the target device is wrong and the plan must be redone.
    run: kubectl get deploy otbr -n home-automation -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="NETWORK_DEVICE")].value}'
    expect_exact: "192.168.33.238:6638"
  - id: image-is-v0.5.0
    why: >-
      v0.5.0 is accepted as part of this recovery: the scale-up is its first start and sections
      4.9-4.11 and 5.2 are written for exactly v0.4.0 -> v0.5.0. Any other tag means STOP and re-plan
      (a different image would make every gate, and the 5.2 image branch, describe the wrong delta).
    run: kubectl get deploy otbr -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/ownbee/hass-otbr-docker:v0.5.0"
  - id: hr-ready
    why: >-
      The scale-up is a Helm upgrade of this release. A release that is not Ready now would fail the
      upgrade for an unrelated reason.
    run: kubectl get helmrelease otbr -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: otbr-data-bound
    why: >-
      The Thread dataset otbr-agent rejoins with lives on this PVC. It must still be Bound to the same
      volume, or the BR would form/join a different network on scale-up.
    run: kubectl get pvc otbr-data -n home-automation -o jsonpath='{.status.phase} {.spec.volumeName}'
    expect_exact: "Bound pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d"
  - id: restore-point-unchanged
    why: >-
      The pre-scale-up capture of /data/thread IS Longhorn backup-9a33d6613f894baa (section 2.9): the
      volume has been detached since the 2026-10-30 scale-down and the daily recurring job skips
      detached volumes. A volume that is not detached, or a different lastBackup, means it was
      attached (and possibly written) since: re-measure and name the newer restore point.
    run: kubectl get volume pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d -n storage -o jsonpath='{.status.state} {.status.lastBackup}'
    expect_exact: "detached backup-9a33d6613f894baa"
  - id: restore-point-completed
    why: >-
      Section 5.4's floor restores from this Backup CR. If it is gone or not Completed there is no
      captured copy of /data/thread, and the first v0.5.0 start must not run.
    run: kubectl get backups.longhorn.io backup-9a33d6613f894baa -n storage -o jsonpath='{.status.state}'
    expect_exact: "Completed"
---

# otbr-thread-rcp-recovery: core-firmware flash of the Thread SLZB, then scale otbr back to 1 (first start of v0.5.0)

## 1. Summary and why held

**Operator decision 2026-11-16: "go to the firmware flash".** This plan is re-planned around it.

**Re-plan 2026-12-12 (reviewer corrections).** What moved since the 11-30 version:

- **v0.5.0 is in.** F-fd31dccc predicted it on 11-24 and it happened: Renovate **#627**
  (`bf7e6e8e8`, 2026-12-01) merged `ghcr.io/ownbee/hass-otbr-docker` v0.4.0 -> v0.5.0 into git and
  into the Deployment spec, and this time nothing reverted it. Because otbr is at replicas 0, v0.5.0
  has never run. `otbr-0.5.0` was retired today (round-2 review) and its runtime proof moved into
  THIS plan: the scale-up in 3.5 is now both the RCP recovery and the first start of v0.5.0. Section
  1.2 carries v0.5.0's central claims; section 5.2 is the branch that tells an image failure from an
  RCP failure.
- **Premises re-anchored** on the #627 file content (`hr-content-equals-renovate-627`) and on the
  v0.5.0 tag (`image-is-v0.5.0`). `git show 371bac303 -- …/helmrelease.yaml | git apply -R --check`
  still passes at HEAD `a48de5e46`; the reverse-apply changes only the replicas line and its six
  comment lines, and leaves `tag: v0.5.0` alone (dry-run in 3.5).
- **Firmware fallback:** SMLIGHT pruned v3.4.6 from the ESP OTA manifest and shipped **v3.4.7**
  (rev 20261201, release, `dev: false`). Pre-check 2.3 now picks the fallback dynamically (newest
  `dev: false` build newer than the installed v3.3.8) because the previous release was pruned twice in
  four weeks.
- **Gate 4.7 instrument replaced:** `smlight_device_uptime` (milliseconds in an int32) has
  overflowed to NEGATIVE on both SLZB units (coordinator `-1693272727`, Thread unit `-1693186630`,
  2026-12-12 ~16:50Z). A coordinator reset would read as a small positive number, LARGER than the
  negative baseline, so the old gate would print PASS on exactly the reboot it exists to catch. It
  now reads `/ha_sensors` `uptime`/`socket_uptime` (seconds, plain ints).

**Re-measured 2026-12-12 ~16:50Z (read-only):** device `IDENTITY OK 0C:DC:7E:36:F8:04 SLZB-06P7 2
v3.3.8.dev3 20260304` (unchanged); Thread unit `/ha_sensors` `uptime 2601780` s (about 30.1 d, no
reboot since the 11-12 power event), `socket_uptime 0`, `/metrics` `smlight_socket_clients{} 0`;
coordinator `COORD uptime 2601694 socket_uptime 826594`; Deployment `otbr` spec.replicas 0,
strategy Recreate, image `ghcr.io/ownbee/hass-otbr-docker:v0.5.0`, no pod; HR Ready (chart 5.3.0);
HTTPRoute `otbr` `BackendsAvailable=False` (F-9ee883ad); `pvc-da17b5c6-…` `detached unknown`,
`lastBackup backup-9a33d6613f894baa` (2026-10-29T23:03:05Z, Completed, the newest of 7 Backup
CRs); `longhorn-manager v1.12.2`; zigbee2mqtt restartCount `0` (pod recreated 2026-12-03T02:35Z).
Upstream: v0.5.0 index digest `sha256:2f927f06…8206`, v0.4.0 `sha256:790f2183…cfb` (ghcr HEAD,
unchanged since 11-24).

**State (first measured 2026-11-16, still true):**

- `home-automation/otbr` is at **replicas 0** since commit `371bac303` (2026-10-30 22:02Z): the
  CC2652P7 RCP stopped answering Spinel around 2026-10-28 14:4xZ (otbr-agent died at
  `Init() at spinel_driver.cpp:87: Failure` on every attempt, 619 restarts) and a full radio reboot
  did not recover it.
- The device `/ha_info`: `model SLZB-06P7`, `MAC 0C:DC:7E:36:F8:04`, `device_ip 192.168.33.238`,
  `sw_version v3.3.8.dev3`, `fw_channel dev`, `sel_fw_channel any`, `zb_hw CC2652P7`,
  `zb_type 2` (pysmlight `ZB_TYPES[2] = "thread"`), `zb_version 20260304`, `zb_channel 0`.
  `/ha_sensors`: `ethernet:true`, `auto_zigbee:false`.
- **All three SLZB units rebooted at about 2026-11-12 13:31Z** (a power/PoE event, not this plan).
  **Nobody has tested Spinel since**, because otbr is at 0. Pre-check 2.6 tests it before the flash.

**Ladder already worked (do not repeat):** radio-only restart (`cmd=1`), full device reboot
(`cmd=3`), plus the 2026-10-30 PANIC reboot from a guessed `action=6` (`zigbee2mqtt.md` 4d-bis) and
the 11-12 power event. The only untried rung is `zigbee2mqtt.md` §4f **rung 5: a core-firmware
change, then retry**. The precedent in §4f: the tub-room router failed the whole remote ladder on
v3.3.3.dev7 and came back with a plain reconnect after the core moved to v3.3.5.dev1.

### 1.1 Target firmware, from the upstream OTA manifest

`https://updates.smlight.tech/services/api/slzb-06x-ota.php?type=ESP`; pysmlight
`catalog.determine_firmware_type()` maps a non-U, non-Ultima model such as SLZB-06P7 to `ESP`, so
this is the list this unit is offered. Re-fetched 2026-12-12:

| build | rev | channel | relevant notes (quoted) |
|---|---|---|---|
| v3.3.8.dev3 | — | dev | **installed; no longer on the list** |
| v3.3.8.dev7 | 20260911 | dev | "Minor socket server improvements." |
| v3.4.1.dev1 | 20260925 | dev | "Increased the keepalive setting for the socket server to 60 seconds." "Added more socket server debug info to device log." |
| **v3.4.3.dev1** | **20261006** | dev | "The OS will now apply adaptive timing and UART FIFO configurations based on the selected baud rate." "Socket Server refactoring — Fixed TCP_NODELAY not being applied … The logic for detecting connection losses has been modified to minimize false positives … A radio frame is now sent as a single TCP packet" |
| v3.4.5.dev0 | 20261028 | dev | Zigbee Hub mode rework, EFR32 transport fixes, script fixes. Nothing for CC26xx or socket mode |
| **v3.4.7** | **20261201** | **release** (`dev: false`) | newest. "This is the stable OS update, which includes all changes from previous DEV releases", then only links v3.4.5.dev0, v3.4.3.dev1, v3.4.1.dev1, v3.3.8.dev5, v3.3.8.dev3 … No change of its own is listed. **Today's forward fallback (3.4)** |
| v3.3.1 | 20260425 | release | **older than installed = a downgrade. NOT proposed** (its OTBR fixes are for "Thread+OTBR running on device" mode, not our RCP-over-TCP mode) |

v3.4.6 (rev 20261127, the 11-30 fallback) is **gone from the manifest**. Its file still answers HTTP
200 but the unit is not offered it: do not use it.

**Chosen target: v3.4.3.dev1** (`https://updates.smlight.tech/firmware/slzb06x/core/slzb-os-v3.4.3.dev1-ota.bin`,
HTTP 200, content-length 2 880 144 on 2026-12-12). Reason: it is the build that rewrote exactly the
path that died (socket server and the UART timing for the selected baud), and it carries less
unrelated change than the cumulative builds.

**Fallback changed 2026-12-12: v3.4.7 (stable, rev 20261201)** replaces v3.4.6
(`https://updates.smlight.tech/firmware/slzb06x/core/slzb-os-v3.4.7-ota.bin`, HTTP 200,
content-length 2 860 752 on 2026-12-12). It is the release-channel build of the same cumulative
line (so it carries the v3.4.3.dev1 socket rewrite). The window uses whatever 2.3 prints on the
day: the newest `dev: false` build newer than v3.3.8. **If 2.3 prints `TARGET GONE`**, the 2.3
fallback becomes the primary and there is NO fallback: a 3.3 FAIL on it goes straight to the STOP in
3.4. **If 2.3 prints `FALLBACK NONE`**, there is no forward fallback this window.

**CC2652P7 compatibility.** A core flash replaces the ESP32 OS only; it does not touch the radio
firmware, its type or its NV (`zigbee-agent`: "An SLZB-OS (core) update reboots the device … it
does not touch the radio, network key, or pairings"). The radio stays on **20260304**, which is
already the newest Thread RCP SMLIGHT publishes for this chip (radio manifest
`?type=ZB&format=slzb&device=3&idx=0`, pysmlight `Devices["SLZB-06p7"] = 3`: `type 2`,
`prod: true`, `baud 460800`, rev 20260304). Its one stated core requirement is "SLZB-OS
v2.8.5.dev12 or higher", which every candidate meets. **No radio reflash or mode change is in this
plan** (`zigbee2mqtt.md` §4d: radio reflash and mode toggles have wiped NV on SMLIGHT units).

### 1.2 The image half: v0.5.0's first start (folded in from the retired otbr-0.5.0)

Primary source: release `ownbee/hass-otbr-docker` v0.5.0 (re-read 2026-12-12 on the release page)
and the v0.5.0 / app 3.4.0 source files, quoted:

- **Base and stack.** "This image is now built from the multi-arch
  `ghcr.io/home-assistant/app-openthread-border-router:3.4.0`". Upstream app 3.4.0: "Update OTBR
  stable to v2026.10.0" (v0.4.0's base ran stable v2026.09.0). We run the STABLE build
  (`enable-check.sh` links `/opt/otbr-stable/sbin/...` unless `THREAD_BETA` is set; we do not set it).
- **Host routes.** "Routes to external networks announced by other Border Routers in the Thread
  network (e.g. Apple/Google) are no longer added to the host, which avoids routing loops and mesh
  congestion on multi Border Router networks. Routes to Thread devices are not affected". This house
  has other BRs (Apple, IKEA), so `k8s-nuc14-03` (shared with `matter-server`) gets FEWER
  `via … dev wpan0` routes than v0.4.0 installed. Expected and benign; recorded, not gated (4.11).
- **Stricter configure.** "If otbr-agent cannot be reached at all, the configuration step now fails
  instead of carrying on silently". Code (`rootfs/etc/s6-overlay/scripts/otbr-agent-configure.sh`
  @v0.5.0): `set -e`; every `ot-ctl` call goes through `otctl()`, which prints
  `ERROR: ot-ctl <args> failed: <output>` (fatal) or `WARNING: ot-ctl <args> failed: <output>`;
  `INFO: Setting OpenThread mDNS local hostname to <host>-otbr.` precedes `otctl mdns localhostname`;
  the LAST command is `otctl txpower 6`. Gate 4.10.
- **Settings migration on /data/thread at every start.** `otbr-agent/run` @v0.5.0 runs
  `python3 /usr/local/bin/migrate_otbr_settings.py --adapter … --data-dir /data/thread/` before
  `exec otbr-agent`. The script (app 3.4.0) first asks the RCP for its HWADDR over Spinel, then
  compares `/data/thread/0_<hwaddr>.data` with the most recent settings file: same file -> prints
  `Adapter settings file … is the most recently used, skipping` and writes nothing; otherwise it
  renames the old file to `*.backup-<ts>` ("appears to be old, archiving") and writes a new file
  keeping only the active/pending dataset and child info ("Wrote new settings file to …"). Same
  RCP chip, same HWADDR -> the skip line is the expected outcome. Gate 4.9.
- "No environment variables were added or removed". Our env (`NETWORK_DEVICE`, `DEVICE`,
  `BAUDRATE`, `BACKBONE_IF`, `OTBR_REST_PORT`, `TZ`) is unchanged by #627.

**Why the 10-29 backup equals today's /data/thread (code-derived, not measured).** The last backup
ran 2026-10-29T23:03Z; the pod crash-looped until the scale-down at 2026-10-30 22:02Z and the volume
has been detached since. In that crash loop nothing could write /data/thread: the migrate script
raises before touching any file when the RCP does not answer the HWADDR query (it is the first thing
`main()` does), and otbr-agent died in `Init()` at `spinel_driver.cpp:87`, before it loads or saves
settings. Premise `restore-point-unchanged` proves no attach since (no newer backup, still detached).

### 1.3 Why this is not unattended, and the device boundary

The flash is one-way and runs in the SLZB web UI: operator-only per `zigbee-agent` ("You do not
flash firmware yourself"). Impact if it all fails: none beyond today (otbr stays at 0;
matter-server has 0 commissioned devices; HA's preferred Thread dataset has `source: iOS-app` and
the Apple BRs carry the mesh).

**DEVICE IDENTITY — the hard boundary of this plan.** Act ONLY on IP `192.168.33.238` + device MAC
`0C:DC:7E:36:F8:04` + `zb_type 2` + `zb_hw CC2652P7`. Do **NOT** touch:

- the **SLZB-06P10 Zigbee coordinator** `192.168.32.20` (MAC `14:2B:2F:DB:AA:C0`, core v3.3.3.dev7,
  UniFi: **Guest Room USW SW-8 port 4** — the SAME switch as this unit). Restarting it drops the
  whole Zigbee mesh and restarts Z2M.
- the **SLZB-06 router** `192.168.32.21` ("Router Tub Room", Basement-SW-48 PoE port 18). It also
  fingerprints as SLZB-06P7, so model strings alone are ambiguous.
- the old WiFi SLZB-06P7 at `192.168.32.70`.

**UniFi naming trap:** UniFi lists this unit as **"SLZB-06 Router-basement"** with Ethernet MAC
**`0c:dc:7e:36:f8:07`** (the ESP32's Ethernet MAC is base+3; `/ha_info` reports the `…:F8:04`
base MAC). Match UniFi on IP `192.168.33.238` plus prefix `0c:dc:7e:36:f8`, never on the alias.

## 2. Pre-checks (all read-only)

2.1 Premises: `.venv/bin/python3 runbooks/plan-premises.py otbr-thread-rcp-recovery --require-premises`.
All ten must PASS. Result at re-plan time (2026-12-12, HEAD `a48de5e46`): `10/10 premises PASS`.

2.1b The 3.5 reverse-apply still applies cleanly to HEAD:
```bash
cd /Users/mu/code/cberg-home-nextgen
git show 371bac303 -- kubernetes/apps/home-automation/otbr/app/helmrelease.yaml | git apply -R --check; echo "APPLY_CHECK rc=$?"
```
PASS (measured 2026-12-12): `APPLY_CHECK rc=0` and no other output. Any other rc (git prints
`error: patch failed: …` / `patch does not apply`) means STOP: the file moved under the hunk;
re-derive the edit before the window continues.

2.2 Device identity. Every field must match before anything else:
```bash
curl -s -m 5 http://192.168.33.238/ha_info | python3 -c "
import sys,json; i=json.load(sys.stdin)['Info']
ok = (i['MAC']=='0C:DC:7E:36:F8:04' and i['model']=='SLZB-06P7' and i['zb_type']==2 and i['zb_hw']=='CC2652P7' and i['device_ip']=='192.168.33.238')
print('IDENTITY', 'OK' if ok else 'MISMATCH', i['MAC'], i['model'], i['zb_type'], i['sw_version'], i['zb_version'])"
```
PASS (measured 2026-12-12): `IDENTITY OK 0C:DC:7E:36:F8:04 SLZB-06P7 2 v3.3.8.dev3 20260304`.
`MISMATCH`, a connection error or a Python traceback means STOP. If `sw_version` already reads
something other than `v3.3.8.dev3`, the unit self-updated: record it and go to 3.3 (probe) first.

2.3 Upstream still offers the target; pick the forward fallback dynamically:
```bash
curl -s -m 15 'https://updates.smlight.tech/services/api/slzb-06x-ota.php?type=ESP' | python3 -c "
import sys,json,re
fw=json.load(sys.stdin)['fw']; v=[f['ver'] for f in fw]
key=lambda s: tuple(int(x) for x in re.findall(r'\d+', s)[:3])
rel=[f for f in fw if f.get('dev') is False and key(f['ver'])>(3,3,8)]
fb=max(rel, key=lambda f: f['rev']) if rel else None
print('TARGET', 'OK' if 'v3.4.3.dev1' in v else 'GONE', 'FALLBACK', (fb['ver']+' '+fb['rev']) if fb else 'NONE', 'NEWEST', v[0])
print('FALLBACK_LINK', fb['link'] if fb else '-')"
```
PASS (measured 2026-12-12): `TARGET OK FALLBACK v3.4.7 20261201 NEWEST v3.4.7` and
`FALLBACK_LINK https://updates.smlight.tech/firmware/slzb06x/core/slzb-os-v3.4.7-ota.bin`.
Known-bad check (2026-12-12, the live manifest with v3.4.7 and v3.4.3.dev1 removed):
`TARGET GONE FALLBACK NONE NEWEST v3.4.5.dev0` — the older release v3.3.1 (`dev: false`) is NOT
picked, because it is not newer than v3.3.8. Write the printed fallback ver/rev/link into the run
log; 3.4 uses exactly that. A `NEWEST` that is neither the target nor the fallback means a new build
shipped: read its notes before flashing; do not silently pick it. `TARGET GONE` / `FALLBACK NONE`:
see section 1.1.

2.4 **PoE port, looked up BEFORE the window (read-only)** — the physical fallback if the unit does
not come back after the flash:
```bash
mise exec -- unifictl local client list --limit 500 -o json | python3 -c "
import sys,json; d=json.load(sys.stdin); d=d.get('data',d) if isinstance(d,dict) else d
for c in d:
    if c.get('ip')=='192.168.33.238' or str(c.get('mac','')).lower().startswith('0c:dc:7e:36:f8'):
        print('PORT', c.get('mac'), c.get('ip'), c.get('last_uplink_name'), 'port', c.get('sw_port'), repr(c.get('name')))"
```
PASS (measured 2026-11-16): `PORT 0c:dc:7e:36:f8:07 192.168.33.238 Guest Room USW SW-8 port 7 'SLZB-06 Router-basement'`.
Port 7 is configured `PoE Out + Data`, `poe_mode auto`. Write the switch and port into the run log.
If the port is 4, or the switch is not SW-8, STOP and re-identify: port 4 is the coordinator.

2.5 Baselines for the collateral gate 4.7. Record both lines and keep the two numbers as
`COORD_UP0` and `COORD_SOCK0`:
```bash
curl -s -m 5 http://192.168.32.20/ha_sensors | python3 -c "import sys,json; s=json.load(sys.stdin)['Sensors']; print('COORD uptime', s['uptime'], 'socket_uptime', s['socket_uptime'])"
kubectl get pod -n home-automation -l app.kubernetes.io/name=zigbee2mqtt -o jsonpath='{.items[0].metadata.name} {.items[0].status.containerStatuses[0].restartCount}{"\n"}'
```
Measured 2026-12-12 ~16:50Z: `COORD uptime 2601694 socket_uptime 826594` (seconds; plain ints),
z2m `zigbee2mqtt-7659dcc849-6zbr7 0` (restartCount 0 because the pod was recreated 2026-12-03;
record the value of the day, do not reuse these). Do NOT use `smlight_device_uptime` from
`/metrics`: it is int32 milliseconds and reads negative on both units today (section 1).

2.6 **Spinel probe on the CURRENT firmware** (pod is at 0, so the socket is free). Script in 3.3.
- `SPINEL SILENT bytes=0` = the 10-28 failure persists: proceed with the flash.
- `SPINEL ANSWERS <version>` = the 11-12 power event revived the radio. The operator's decision
  was taken on the 10-30 evidence. Ask the operator ONE question before flashing: "radio answers
  on v3.3.8.dev3 — flash anyway, or skip to 3.5 scale-up?" Do not decide it yourself.

2.7 Thread network baseline for CONTENTS gate 4.5. Do not write the value into any committed file:
```bash
HA=$(kubectl get pod -n home-automation -l app.kubernetes.io/name=home-assistant -o name | head -1)
kubectl exec -n home-automation $HA -c app -- python3 -c "
import json; d=json.load(open('/config/.storage/thread.datasets'))['data']
t=bytes.fromhex([x for x in d['datasets'] if x['id']==d['preferred_dataset']][0]['tlv']); i=0
while i<len(t):
    ty,l=t[i],t[i+1]
    if ty==2: print('HA_EXT_PANID', t[i+2:i+2+l].hex().upper())
    i+=2+l"
```
Expect exactly one `HA_EXT_PANID <16 hex>` line.

2.8 Nothing else in flight on the same pod, node, volume or namespace: none of the plans in
`conflicts_with` in this slot (in particular no `kube-prometheus-stack-94.7.1`, `cilium-1.20.5`,
Talos or Longhorn plan), and
`kubectl get ds longhorn-manager -n storage -o jsonpath='{.spec.template.spec.containers[0].image}'`
still prints the pre-window Longhorn version (`docker.io/longhornio/longhorn-manager:v1.12.2` on
2026-12-12). Note: since 2026-12-12 (`d38494923`) Longhorn's
`auto-delete-pod-when-volume-detached-unexpectedly` is `true` (verified live): if otbr-data detaches
unexpectedly during the soak, Longhorn deletes the pod and a NEW pod name appears in 4.3. Read that
as a storage event (check `kubectl get events -n home-automation --field-selector involvedObject.kind=Pod`),
not as an otbr crash.

2.9 **The pre-scale-up capture of /data/thread = Longhorn backup `backup-9a33d6613f894baa`.** The
volume is detached and cannot be read without attaching it, and the first attach IS the v0.5.0 start
that runs the migration. So the capture is the last backup taken while it was attached, proven
unchanged since (section 1.2):
```bash
kubectl get backups.longhorn.io backup-9a33d6613f894baa -n storage -o jsonpath='{.status.state} {.status.backupCreatedAt} {.status.volumeName} {.status.size}{"\n"}'
kubectl get volume pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d -n storage -o jsonpath='{.status.state} {.status.lastBackup}{"\n"}'
```
PASS (measured 2026-12-12): `Completed 2026-10-29T23:03:05Z pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d 167772160`
and `detached backup-9a33d6613f894baa`. FAIL shapes: `Error from server (NotFound): backups.longhorn.io
"…" not found` (measured with a non-existent name 2026-12-12) = the restore point is gone: STOP, no
scale-up; a state other than `detached`, or a different `lastBackup` = the volume was attached since:
STOP and re-plan the restore point. Write the backup name into the run log as `RESTORE_POINT`.

## 3. Steps

Roles: **[OPERATOR-ONLY]** = the operator at the SLZB web UI. **[zigbee-agent]** = read-only device
checks. **[cberg-agent]** = the git change and any cluster action in section 5. No agent issues any
`/api2?action=` call in this plan: `zigbee2mqtt.md` 4d-bis, a guessed `action=6` panic-rebooted this
radio on 2026-10-30.

**3.1 [OPERATOR-ONLY] Device config backup, stored OUTSIDE the repo.**
Open `http://192.168.33.238`, confirm the header shows hostname `SLZB-06 Matter-over-Thread`, then
Settings → Backup/Restore → download the config backup. Save it to
`~/Documents/slzb-backups/slzb-06p7-thread-192.168.33.238-2026MMDD.<ext as saved>` (any path outside
`/Users/mu/code/cberg-home-nextgen`; it holds network config). Note in the run log the file name and
size. While in the UI, read and write into the run log the **radio mode** (Thread) and the
**radio baud rate**. Do not change either.
PASS: a non-empty file exists at that path. No file = do not flash.

**3.2 [OPERATOR-ONLY] Flash the CORE to v3.4.3.dev1.**
SLZB web UI → Settings → Firmware update → **Core / SLZB-OS** (NOT the Zigbee/radio section) →
select **v3.4.3.dev1** and install. If the UI only offers the newest build, use its local-file
upload with `https://updates.smlight.tech/firmware/slzb06x/core/slzb-os-v3.4.3.dev1-ota.bin`
(download it first; the size must equal `curl -sI <link> | grep -i content-length` of the day, 2 880 144
bytes on 2026-12-12). Do not touch "Zigbee Flash Mode", radio firmware, or the channel selector. Do
not power the unit off during the flash; it reboots itself. Wait until `http://192.168.33.238`
answers again (usually 1–2 min), then re-run 2.2.
PASS: `IDENTITY OK 0C:DC:7E:36:F8:04 SLZB-06P7 2 v3.4.3.dev1 20260304`. Gate 4.1 states the fails.

If the unit does not answer within 10 min: **[OPERATOR-ONLY]** PoE power-cycle **Guest Room USW SW-8
port 7** in the UniFi UI (Devices → SW-8 → Port 7 → Power Cycle). Re-read the port label against
2.4 first. NEVER port 4 (coordinator) and NEVER `unifictl local device restart` on the switch (that
drops the coordinator too). `unifictl` has no per-port power-cycle command, so this is UI-only.

**3.3 [zigbee-agent] Spinel probe, pod still at 0.** A raw `PROP_VALUE_GET(PROP_NCP_VERSION)` over
TCP 6638. `zigbee2mqtt.md` 4d-bis classes a Spinel property get as read-only. The frame is
`7e 81 02 02 5e 80 7e` (HDLC-lite, FCS CRC-16/X.25; encoder and decoder dry-tested offline on
2026-11-16: FCS of `123456789` = `0x906e`, the standard check value, and a synthetic
`PROP_VALUE_IS` reply round-trips). Never send `RESET` or any write from this script.
```bash
python3 -I - 192.168.33.238 6638 <<'EOF'
import socket, sys, time
def fcs(b):
    c = 0xFFFF
    for x in b:
        c ^= x
        for _ in range(8):
            c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
    return c ^ 0xFFFF
def frame(p):
    c = fcs(p); raw = p + bytes([c & 0xFF, c >> 8]); out = bytearray([0x7E])
    for x in raw:
        out += bytes([0x7D, x ^ 0x20]) if x in (0x7E, 0x7D) else bytes([x])
    return bytes(out + b'\x7e')
def unframe(buf):
    res = []
    for chunk in buf.split(b'\x7e'):
        if not chunk: continue
        d = bytearray(); esc = False
        for x in chunk:
            if esc: d.append(x ^ 0x20); esc = False
            elif x == 0x7D: esc = True
            else: d.append(x)
        if len(d) > 2 and fcs(bytes(d[:-2])) == (d[-2] | d[-1] << 8): res.append(bytes(d[:-2]))
    return res
host, port = sys.argv[1], int(sys.argv[2])
s = socket.create_connection((host, port), timeout=5); s.sendall(frame(bytes([0x81, 0x02, 0x02])))
buf = b''; end = time.time() + 5
while time.time() < end:
    try:
        r = s.recv(512)
        if not r: break
        buf += r
        if any(f[1:3] == b'\x06\x02' for f in unframe(buf)): break
    except socket.timeout: break
s.close()
hits = [f for f in unframe(buf) if f[1:3] == b'\x06\x02']
print('SPINEL ANSWERS', hits[0][3:].split(b'\0')[0].decode(errors='replace')) if hits else print('SPINEL SILENT bytes=%d' % len(buf))
EOF
```
Run it twice, 30 s apart. PASS: both print `SPINEL ANSWERS <RCP version string>`; record the string
as `RCP_VERSION`. FAIL: `SPINEL SILENT bytes=0` (the 10-28 signature: TCP accepts, radio silent), or
`ConnectionRefusedError` (socket server down). **Do not scale up on a FAIL.**

**3.4 Forward fallback, once: the 2.3 `FALLBACK` build [OPERATOR-ONLY flash].** Only if 3.3 FAILS
on v3.4.3.dev1. Today that is **v3.4.7** (`slzb-os-v3.4.7-ota.bin`, rev 20261201; measure its size
fresh with `curl -sI https://updates.smlight.tech/firmware/slzb06x/core/slzb-os-v3.4.7-ota.bin | grep -i content-length`,
2 860 752 on 2026-12-12). Same procedure as 3.2, then 2.2 must print `<fallback ver> 20260304`
(today `v3.4.7 20260304`), then 3.3 again. If 3.3 still FAILS: **STOP.** Leave otbr at 0, write the
result into F-16d94a1b, and re-route to DECIDE (repair/RMA vs replace the unit vs retire OTBR).
Radio reflash is NOT the next rung here; that is an operator decision of its own (§4d NV risk).
If 2.3 printed `FALLBACK NONE`, there is no 3.4: a 3.3 FAIL goes straight to that STOP.

**3.5 [cberg-agent] Scale otbr back to 1 — reviewed GitOps commit.** Only after 3.3 PASSES.
This is also the first start of v0.5.0 (already in git). Do NOT `git revert 371bac303`: that commit
also added `docs/sops/zigbee2mqtt.md` §4d-bis, which must stay. Reverse-apply only its helmrelease
hunk (2.1b passed):
```bash
cd /Users/mu/code/cberg-home-nextgen
git show 371bac303 -- kubernetes/apps/home-automation/otbr/app/helmrelease.yaml | git apply -R --check
git show 371bac303 -- kubernetes/apps/home-automation/otbr/app/helmrelease.yaml | git apply -R
git diff -- kubernetes/apps/home-automation/otbr/app/helmrelease.yaml
```
The resulting diff (dry-run on a scratch copy of the HEAD file, 2026-12-12) removes the six
`# 2026-10-30: scaled to 0 …` comment lines and changes one line; `tag: v0.5.0` is untouched:
```
37,43c37
<         # 2026-10-30: scaled to 0. The radio's CC2652P7 stopped answering Spinel
  … (5 more comment lines)
<         replicas: 0
---
>         replicas: 1
```
Commit and push it as its own change (shared worktree rules from CLAUDE.md). Write the message
file first, then commit in a separate shell call from any DSN sourcing:
```bash
cd /Users/mu/code/cberg-home-nextgen
git commit --only kubernetes/apps/home-automation/otbr/app/helmrelease.yaml -F /path/to/msg.txt
git log -1 --format=%s          # must be YOUR subject, else amend before push
git show --stat HEAD            # exactly one file: kubernetes/apps/home-automation/otbr/app/helmrelease.yaml
git push
```
Suggested subject: `fix(otbr): scale back to 1 after SLZB core v3.4.3.dev1 revived the Thread RCP (first v0.5.0 start)`.
Flux picks it up by webhook; no manual reconcile. Record the commit SHA (`SCALEUP_SHA`) and the
time the pod starts (`T0`).

**3.6 [cberg-agent, read-only] Post-start capture, within the first 5 min.** The migration has run
by now (it precedes `exec otbr-agent`); this captures what v0.5.0 started with, for 5.2 and 5.4.
The output holds the Thread network key: mode-700 dir outside the repo, deleted in 5.5.
```bash
B=$(mktemp -d /tmp/otbr-rcp.XXXXXX); chmod 700 $B; echo "B=$B"
kubectl -n home-automation exec deploy/otbr -- tar -C /data -cf - thread > $B/data-thread-t0.tar
tar -tvf $B/data-thread-t0.tar | tee $B/ls-t0.txt
kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset active -x | head -1 > $B/dataset-t0.hex
kubectl -n home-automation exec deploy/otbr -- sh -c 'ip -6 route show dev wpan0 | wc -l; ip -6 route show | grep -c "via .* dev wpan0"' | tee $B/routes-t0.txt
chmod 600 $B/*
```
PASS: the tar lists `thread/` with at least one `0_<hex>.data` file, and `dataset-t0.hex` is one
non-empty hex line. FAIL: `error: unable to upgrade connection` / container not running (the pod is
crash-looping: go to 4.3's FAIL handling), or an empty `thread/` (the dataset is gone: 5.4).

**3.7 [zigbee-agent / cberg-agent, read-only]** Run section 4 at T0 + 5 min and again at T0 + 30 min.

## 4. Verification (positive gates; every gate below has a measured or code-derived FAIL)

**4.1 CONTENTS ASSERTION — the device runs the target core and the SAME radio.** Re-run 2.2 after
3.2 (or 3.4). PASS: `IDENTITY OK 0C:DC:7E:36:F8:04 SLZB-06P7 2 v3.4.3.dev1 20260304`
(or the 2.3 fallback, today `v3.4.7`). FAIL shapes: `v3.3.8.dev3` (the flash did not take), a
`zb_type` other than `2` or a `zb_version` other than `20260304` (the radio was touched: STOP, do
not scale up, and restore the 3.1 backup via Backup/Restore), `MISMATCH` (wrong device answered at
that IP).

**4.2 Radio answers Spinel at replicas 0.** Section 3.3. PASS/FAIL as stated there. This is the
only gate before the git change and it decides 3.5. It is also what makes 5.2 decidable: a PASS here
proves the RCP answers WITHOUT the new image in the path.

**4.3 Pod up and STAYS up (positive, measured on the live object).**
CONTROL: metric kube_pod_container_status_restarts_total (raw counter read via kubectl here; cross-checked in 4.4).
```bash
kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o jsonpath='{range .items[*]}{.metadata.name} ready={.status.containerStatuses[0].ready} restarts={.status.containerStatuses[0].restartCount} started={.status.containerStatuses[0].state.running.startedAt} node={.spec.nodeName} {.status.containerStatuses[0].imageID}{"\n"}{end}'
```
At T0 + 5 min: exactly one line, `ready=true`, `restarts=0`, `node=k8s-nuc14-03`, imageID contains
`sha256:2f927f06f803c5dd16f97f8aad752c53d92e2c3b1de90fe4273f278fc6cc8206` (the v0.5.0 index digest,
ghcr HEAD 2026-12-12); record `started=`. At T0 + 30 min: same pod name, `ready=true`, `restarts=`
equal to the T0 + 5 value (expected `0`), and `started=` unchanged. The container has NO readiness
or liveness probe (verified live), so `ready=true` alone only means "process running"; the gate is
the unchanged `restarts`/`started` pair. FAIL shapes: measured 10-28..10-30, otbr-agent exits about
13 s after each start, so `restarts` climbs within the first minute (131 in 24 h, 619 total) and
`started=` moves or is empty (`state.waiting`); imageID `sha256:790f2183…` = helm-controller rolled
the release back to an older revision (counts as a FAIL: 5.2). Classify a crash loop with
`kubectl logs -n home-automation deploy/otbr --previous | grep -i -c 'spinel_driver'`: a count >= 1
is the RCP shape (see 5.2 for what that means after a 4.2 PASS).

**4.4 Soak cross-check in Prometheus.**
CONTROL: metric kube_pod_container_status_restarts_total
`increase(kube_pod_container_status_restarts_total{namespace="home-automation",container="app",pod=~"otbr-.*"}[30m]) == 0`
read at T0 + 30 min. PASS: the query returns the otbr series with value 0. FAIL: a value above 0,
or NO series at all (the new pod is not scraped yet, which proves nothing: fall back to 4.3 and
re-read 10 min later).

**4.5 CONTENTS ASSERTION — the BR rejoined the SAME Thread network as an active node.**
otbr REST API (hostNetwork on k8s-nuc14-03, the endpoint HA uses):
```bash
curl -s -m 5 http://192.168.55.13:8081/node/state
curl -s -m 5 http://192.168.55.13:8081/node/ext-panid
```
PASS: state is `"router"`, `"leader"` or `"child"`, and ext-panid equals `HA_EXT_PANID` from 2.7
(case-insensitive). FAIL: connection refused (agent dead), `"disabled"` or `"detached"` for more
than 5 min, or a different ext-panid. A different ext-panid means the BR formed or joined another
network: dataset incident, 5.4.

**4.6 Device side: the socket client stays connected.**
```bash
curl -s -m 5 http://192.168.33.238/metrics | grep -e smlight_socket_clients -e smlight_socket_uptime
```
PASS: `smlight_socket_clients{} 1`, and `smlight_socket_uptime` larger on a second read 60 s later.
FAIL: `smlight_socket_clients{} 0` / `smlight_socket_uptime{} 0` (measured 2026-12-12 with no
client, and during the crashloop the device log showed `Client disconnected (connection lost)` about
13 s after each `New client`). `smlight_socket_uptime` is still sane (small seconds values); only
`smlight_device_uptime` overflowed.

**4.7 Collateral: the Zigbee side was untouched.** Run, with the 2.5 values:
```bash
curl -s -m 5 http://192.168.32.20/ha_sensors | python3 -c 'import sys,json; s=json.load(sys.stdin)["Sensors"]; u0,k0=int(sys.argv[1]),int(sys.argv[2]); ok=s["uptime"]>u0 and s["socket_uptime"]>k0; print("COORD", "PASS" if ok else "FAIL", "uptime", s["uptime"], "base", u0, "socket_uptime", s["socket_uptime"], "base", k0)' $COORD_UP0 $COORD_SOCK0
kubectl get pod -n home-automation -l app.kubernetes.io/name=zigbee2mqtt -o jsonpath='{.items[0].metadata.name} {.items[0].status.containerStatuses[0].restartCount}{"\n"}'
```
PASS: `COORD PASS …` and the z2m pod name and restartCount equal to the 2.5 line of the day.
Measured 2026-12-12: live with the real baseline prints `COORD PASS uptime 2601896 base 2601694
socket_uptime 826797 base 826594`; with a baseline above the live value (`99999999`) it prints
`COORD FAIL`, and a synthetic reset (`uptime 42 socket_uptime 40`) prints `COORD FAIL`. A reset of
either counter, or a changed z2m pod/restartCount, means the wrong device or switch port was hit:
escalate (5.6).

**4.8 Storage and HA.** `kubectl get volume -n storage pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d -o jsonpath='{.status.state} {.status.robustness}'`
PASS: `attached healthy`. FAIL: `attached degraded` or `faulted` (today `detached unknown`, the
expected pre-state). Then `kubectl get httproute otbr -n home-automation -o jsonpath='{range .status.parents[*].conditions[*]}{.type}={.status} {end}'`:
PASS contains `BackendsAvailable=True` (today `BackendsAvailable=False`, F-9ee883ad). Then
ha-agent, read-only: HA config entry `otbr` state `loaded` (FAIL: `setup_retry`).

**4.9 CONTENTS ASSERTION (v0.5.0) — the settings migration found OUR file and wrote nothing.**
```bash
kubectl logs -n home-automation deploy/otbr | grep -i -c 'is the most recently used, skipping'
kubectl logs -n home-automation deploy/otbr | grep -i -c -e 'wrote new settings file' -e 'appears to be old, archiving' -e 'no existing settings files found'
```
PASS: first count `1`, second count `0`. Code path: `migrate_otbr_settings.py` (app 3.4.0), quoted
in section 1.2. FAIL shapes: second count >= 1 with `Wrote new settings file` / `archiving` = the
RCP reported a different HWADDR than the file on /data/thread (a different radio identity: record
it, then 4.5 decides whether the dataset survived); `No existing settings files found` = /data/thread
held no valid settings file: dataset incident, 5.4; first count `0` and second `0` = the migration
did not run or crashed (look for a Python traceback in the same log).

**4.10 CONTENTS ASSERTION (v0.5.0) — the stricter configure step ran to the end, on the stable stack.**
```bash
kubectl logs -n home-automation deploy/otbr | grep -i -c 'ot-ctl .* failed'
kubectl logs -n home-automation deploy/otbr | grep -i -c 'setting openthread mdns local hostname'
kubectl -n home-automation exec deploy/otbr -- sh -c 'ot-ctl txpower; ot-ctl version; readlink /usr/sbin/otbr-agent'
```
PASS: first count `0`, second count `1`, txpower `6 dBm`, `readlink` prints
`/opt/otbr-stable/sbin/otbr-agent`; record the `ot-ctl version` line in the run log (the v2026.10.0
stable build; no earlier string exists to diff against). Code path:
`otbr-agent-configure.sh` @v0.5.0 (section 1.2): `ERROR:`/`WARNING: ot-ctl <cmd> failed:` lines,
the `INFO: Setting OpenThread mDNS local hostname` line, and `otctl txpower 6` as the LAST command,
so a `set -e` abort anywhere earlier leaves the RCP's default TX power. FAIL shapes: count >= 1
(each printed line names the failing command), hostname count `0` (configure never ran),
txpower != `6 dBm` (aborted before the end), `/opt/otbr-beta/...` (THREAD_BETA leaked in), empty
output (agent not reachable). All greps are case-insensitive.

**4.11 v0.5.0 host routes (recorded; one floor gated).** Re-run the route line of 3.6 into
`$B/routes-t30.txt` at T0 + 30 min. PASS: the first number (on-link `dev wpan0` routes) is >= 1.
The second number (`via … dev wpan0`, routes learned from other BRs) is recorded only: with OT
v2026.10.0 it is expected to be low or `0` (upstream note in 1.2), and there is no v0.4.0 baseline
to diff against. FAIL: first number `0` (wpan0 has no route at all: the BR is not routing to its own
Thread prefix).

## 5. Rollback

**5.1 The core flash is one-way.** v3.3.8.dev3 is not on the OTA list, and v3.3.1 (the release
build) is a downgrade this plan does not authorise. The only firmware move left is forward
(3.4). If the flash resets device settings, restore the 3.1 backup via Settings → Backup/Restore
(operator-only), then re-run 2.2. The Thread dataset is NOT on the device: it lives in
`pvc/otbr-data` (`/data/thread`) and in HA's `thread.datasets`.

**5.2 Image branch: 4.2 Spinel PASSED, but 4.3, 4.5, 4.9 or 4.10 FAIL on v0.5.0.** This is the case
that must not be confused with a dead RCP: the radio answered with no pod in the path, so suspect
the new image first. Within 10 min (each crash rewrites host netfilter on k8s-nuc14-03), ONE commit
sets the tag back to v0.4.0 with replicas still 1 (dry-tested 2026-12-12 on a scratch copy of the
post-3.5 file: diff `47c47 < tag: v0.5.0 > tag: v0.4.0`, YAML parses to replicas `1` and
`{'repository': 'ghcr.io/ownbee/hass-otbr-docker', 'tag': 'v0.4.0'}`; a second run aborts with
`AssertionError: v0.5.0 tag anchor not found exactly once`; on the pre-3.5 file it aborts with
`AssertionError: replicas is not 1`):
```bash
cd /Users/mu/code/cberg-home-nextgen
cat > $B/otbr-tag-v040.py <<'PYEOF'
import sys, pathlib
p = pathlib.Path(sys.argv[1]); s = p.read_text()
old = "              repository: ghcr.io/ownbee/hass-otbr-docker\n              tag: v0.5.0\n"
assert s.count(old) == 1, "v0.5.0 tag anchor not found exactly once"
assert s.count("        replicas: 1\n") == 1, "replicas is not 1: run this only after the 3.5 scale-up"
p.write_text(s.replace(old, old.replace("v0.5.0", "v0.4.0"))); print("edited", p)
PYEOF
python3 $B/otbr-tag-v040.py kubernetes/apps/home-automation/otbr/app/helmrelease.yaml
git diff -- kubernetes/apps/home-automation/otbr/app/helmrelease.yaml        # exactly: - tag: v0.5.0 / + tag: v0.4.0
git commit --only kubernetes/apps/home-automation/otbr/app/helmrelease.yaml -F /path/to/msg-tag.txt
git log -1 --format=%s; git show --stat HEAD                                  # yours, exactly the HR file
git push
```
Subject: `fix(otbr): pin v0.4.0, v0.5.0 failed its first start (plan otbr-thread-rcp-recovery 5.2)`.
Record `TAG_SHA`. Recreate rolls the pod; T0 is reset to the new start. Re-run 4.3 (imageID now
`sha256:790f21835c86e0d9b9071f21b042ca77ef0ff70e714e8454903982a00df83cfb`), 4.4, 4.5, 4.6, 4.7, 4.8
(4.9-4.11 are v0.5.0-specific; skip them).
- **v0.4.0 PASSES:** the image is the fault. Stay at v0.4.0, replicas 1. Record the failing v0.5.0
  gate and its log lines in a new finding. **Before the window closes, flag to the operator** that
  nightly Step 0 merged this very bump three times (#589, #614, #627): without a deny rule for
  `ghcr.io/ownbee/hass-otbr-docker` in `runbooks/auto-update-policy.yaml` it will land v0.5.0 again.
  That rule is a reviewed policy change, not a window step.
- **v0.4.0 ALSO FAILS** with the same `spinel_driver` shape: it is the RCP/socket path after all,
  not the image. Go to 5.3.
- If v0.5.0 restored settings that v0.4.0 then rejects (4.5 FAIL on v0.4.0 only): 5.4 step 3 first.

**5.3 Scale back to 0 — the git half.** If the pod fails on BOTH images (5.2), or 4.3/4.8 fail in a
way 5.2 does not cover, revert every commit of this window, newest first, back to the exact
pre-window state (v0.5.0, replicas 0), so every premise passes again for a later re-run:
```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit $TAG_SHA            # only if 5.2 ran
git revert --no-edit $SCALEUP_SHA        # single-file commit, so the revert is single-file too
git log -2 --format=%s; git show --stat HEAD HEAD~1    # Revert subjects, only the HR file
git push
```
Confirm: premises `otbr-scaled-to-zero-live` (`0`), `otbr-no-pod` (`0`), `image-is-v0.5.0` and
`hr-content-equals-renovate-627` pass again, and HelmRelease `otbr` is Ready. The Longhorn volume
detaches again; that is expected. Then write the outcome into F-16d94a1b and re-route to DECIDE.

**5.4 Dataset changed or lost (4.5 different ext-panid, 4.9 `No existing settings files found`, or
3.6 empty `thread/`).** The Thread network itself lives on the Apple/IKEA BRs: a lost dataset
detaches only our BR. Restore in order, operator-present, via cberg-agent:
1. **From HA:** Settings -> Devices & Services -> Thread -> our OTBR -> use the preferred network
   (HA holds it, 2.7). Re-run 4.5.
2. **From the 3.6 TLV:** `kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset set active "$(cat $B/dataset-t0.hex)"`,
   then `ot-ctl ifconfig up` and `ot-ctl thread start`; re-run 4.5. (Only if 3.6 captured the
   dataset BEFORE it changed; otherwise skip.)
3. **From the 3.6 tar** (e.g. after 5.2, so v0.4.0 reads the files v0.5.0 started with):
   `kubectl -n home-automation exec -i deploy/otbr -- tar -C /data -xf - < $B/data-thread-t0.tar`,
   then one pod delete via cberg-agent; re-run 4.5.
4. **Floor: Longhorn `RESTORE_POINT` = `backup-9a33d6613f894baa`** (2026-10-29T23:03:05Z, the
   pre-scale-up capture, 2.9). File-level restore; NEVER delete `pvc/otbr-data`: its PV
   `pvc-da17b5c6-…` is reclaim **Delete** (verified live), and the chart-managed PVC has no
   `helm.sh/resource-policy: keep`, so switching the HR to `existingClaim` would also make Helm
   delete it. Steps:
   a. 5.3 first (otbr at 0, volume `detached`).
   b. Restore into a NEW Longhorn volume (server dry-run passed 2026-12-12:
      `volume.longhorn.io/otbr-data-r20261029 created (server dry run)`). The URL contains `&`, so
      substitute with Python, never `sed` (`docs/sops/backup.md`):
      ```bash
      cat > $B/restore-vol.tmpl <<'EOF'
      apiVersion: longhorn.io/v1beta2
      kind: Volume
      metadata:
        name: otbr-data-r20261029
        namespace: storage
      spec:
        fromBackup: "__BACKUP_URL__"
        size: "1073741824"
        numberOfReplicas: 2
        dataEngine: v1
        frontend: blockdev
        accessMode: rwo
      EOF
      URL=$(kubectl get backups.longhorn.io backup-9a33d6613f894baa -n storage -o jsonpath='{.status.url}') \
        URL="$URL" python3 -c 'import os,sys;sys.stdout.write(sys.stdin.read().replace("__BACKUP_URL__",os.environ["URL"]))' < $B/restore-vol.tmpl > $B/restore-vol.yaml
      kubectl apply --dry-run=server -f $B/restore-vol.yaml && kubectl apply -f $B/restore-vol.yaml
      kubectl get volume otbr-data-r20261029 -n storage -o jsonpath='{.status.restoreRequired} {.status.state}{"\n"}'   # wait for: false detached
      ```
   c. Bind it read-only per `docs/sops/backup.md` "Bind Restored Volume", **Case A** (ad-hoc PV
      `otbr-data-r20261029`, `longhorn-static`, reclaim `Retain`, `volumeHandle: otbr-data-r20261029`,
      1Gi, plus a PVC of the same name in `home-automation`).
   d. One short-lived copy pod on `k8s-nuc14-03` mounting `otbr-data` at `/dst` and
      `otbr-data-r20261029` at `/src` (read-only): `mv /dst/thread /dst/thread.pre-restore-<ts>`, then
      `cp -a /src/thread /dst/thread`, then `ls -la /dst/thread`. Delete the pod.
   e. Scale back up by reverting the 5.3 reverts (or re-running 3.5), then 4.3-4.9.
   f. After 4.5 passes: delete the ad-hoc PVC, then the `Retain` PV, then Longhorn volume
      `otbr-data-r20261029` (it is a copy; the original stays on `otbr-data`). Keep
      `/data/thread.pre-restore-<ts>` until the next sweep is green.

**5.5 Cleanup (success or rollback).** `rm -rf "$B"` after the soak (it holds the Thread network
key and the scratch edit script).

**5.6** If 4.7 shows the coordinator or z2m was disturbed, this plan stops there: hand the Zigbee
side to zigbee-agent's coordinator playbook. Do not continue to 3.5 (or, if already scaled up, do
not run further otbr steps).

## 6. Interference notes

- **v0.5.0 landed under this plan (realised 2026-12-01).** As F-fd31dccc predicted on 11-24, nightly
  Step 0 merged Renovate #627 (`bf7e6e8e8`) for real after #589 and #614 had been merged and
  reverted. With otbr at 0 there was no pod to fail the gate, so it stayed. The plan now carries
  v0.5.0's first start deliberately (1.2, 4.9-4.11) and splits image from RCP failures with 4.2
  plus 5.2. Close or update F-fd31dccc after this re-plan. The earlier "add a deny rule for the
  image until this plan has run" correction is withdrawn: the bump it would have held has already
  landed. A deny rule becomes relevant again only in the 5.2 "v0.4.0 PASSES" outcome.
- **App-template chart bump on otbr (open finding F-cf5d675b, 5.3.0 -> 5.4.0):** already held by the
  `*app-template*` deny rule (`max: patch`) in `runbooks/auto-update-policy.yaml`, so nightly Step 0
  will not land the minor. A 5.3.x PATCH could still auto-land; that changes the HR file and fails
  premise `hr-content-equals-renovate-627`, which is correct: re-measure 2.1b and the 3.5 diff, do
  not re-pin blindly. No new deny rule is needed.
- **`otbr-0.4.0` must be re-targeted.** It `depends_on` this plan and its premises assume the
  v0.4.0 image; with v0.5.0 in git (or v0.4.0 after a 5.2 outcome) its premise on the live image
  decides which. Its env-pin analysis carries over to v0.5.0 (the scripts that read the four vars are
  byte-unchanged in v0.5.0 per the retired otbr-0.5.0 §1.1). **Repo correction:** re-plan
  `otbr-0.4.0` for the image this plan leaves running. Never the same slot as this plan.
- **Talos / node:** `talos-linux-1.14.6` reboots k8s-nuc14-03 (otbr's node) and flushes host
  netfilter; `talos-power-tuning-ab` applies node config on the same node set. Not the same day: a
  node reboot would read as an RCP failure.
- **`cilium-1.20.5`** rolls the CNI agent on k8s-nuc14-03; it lists `otbr-0.4.0` but not this plan.
  **Repo correction:** add the reciprocal `otbr-thread-rcp-recovery` entry there.
- **Longhorn / Prometheus:** `longhorn-1.13.0` and `longhorn-priority-class-critical` already list
  this plan (scale-up attaches `otbr-data`). `kube-prometheus-stack-94.7.1` already lists it (gate
  4.4 reads Prometheus). Not in the same slot.
- **etcd stalls (EtcdLeaseRenewalErrorsHigh, ongoing 2026-12-12):** the scale-up is a Helm upgrade
  plus a Longhorn attach, both API-heavy. If the alert is firing at window start, expect a slower
  reconcile; it is not a reason for the gates to pass or fail differently.
- **Home Assistant:** this plan does not restart HA (no `ha-voice-link` gate needed). An HA restart
  in the same slot would flap the otbr/thread integration that 4.8 reads:
  `home-assistant-2026.11.3` is in `conflicts_with`.
- **Physical shared surface:** the fallback PoE cycle is on Guest Room USW SW-8, which also powers
  the Zigbee coordinator (port 4). Only port 7 is in scope.
- **Window fit:** human-gated and operator-attended (the flash is operator-only in a web UI). Not
  `nightly`. About 90 min, 105 with the 3.4 firmware fallback, 130 with the 5.2 image branch.
  Fits an attended slot that holds none of the conflicts.
- Related, NOT answered here: F-59a2a2ce (no OTBR/Thread SOP). After this run, sections 3.3/4.x
  are the raw material for it. **Repo correction for the SOP:** `zigbee2mqtt.md` §4f describes the
  tub-room router only; it should say that rung 5 also applies to the Thread unit, and record the
  UniFi alias/MAC trap for `192.168.33.238` (alias "SLZB-06 Router-basement", Ethernet MAC `…:f8:07`)
  and the `smlight_device_uptime` int32 overflow (negative after ~24.8 days of uptime).
