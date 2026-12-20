---
plan_id: nuc14-nic-link-hardening
component: talos
pr: null                              # no Renovate PR: operator-requested hardening (chat 2026-12-20, "I go with the recommended")
kind: infra
current: "I226-V uplink (igc, enp86s0, PCI 0000:56:00.0) on all 3 nodes with PCIe ASPM l1_aspm=1, l1_1_aspm=1, l1_2_aspm=0 (driver-disabled), l1_1_pcipm=1, l1_2_pcipm=1, policy [default]; no self-heal for a dead uplink (2026-12-20 live read)"
target: "(1) global Talos patch patches/global/machine-sysfs-nic-aspm.yaml (SysfsConfig: l1_aspm/l1_1_aspm/l1_1_pcipm/l1_2_pcipm = 0), applied hot, one node at a time, nuc14-02 first; (2) new DaemonSet kube-system/nic-link-watchdog (busybox 1.38.0 by digest, hostNetwork) that bounces a dead link at 3 min and, guarded, reboots at 30/60/90 min; (3) PrometheusRule node-network-alerts"
update_type: refactor
risk: medium                          # ASPM write and DS deploy are hot and revertible; the real risk is the new
                                      # autonomous reboot path (§1.4) - a privileged pod that can reboot a node
est_duration_min: 110                 # ESTIMATE: pre-checks 10, DS deploy + self-tests 20, ASPM render/dry-run 10,
                                      # apply 02 + 10 min soak 15, apply 01/03 + 5 min soak each 15, mode flip 5,
                                      # verify 15, docs/commit 10, slack 10
needs_reboot: false                   # no step reboots a node. The watchdog's rung 2 CAN reboot one later, autonomously (§1.4, §6)
exclusive: false
touches:
  namespaces: [kube-system, monitoring]
  resources:
    - talos-machineconfig/k8s-nuc14-01   # SysfsConfig: 4 params added (hot)
    - talos-machineconfig/k8s-nuc14-02
    - talos-machineconfig/k8s-nuc14-03
    - file/kubernetes/bootstrap/talos/patches/global/machine-sysfs-nic-aspm.yaml   # CREATED in §3.3
    - file/kubernetes/bootstrap/talos/talconfig.yaml                              # one line in the global patches list
    - daemonset/nic-link-watchdog        # kube-system, NEW
    - configmap/nic-link-watchdog-mode   # kube-system, NEW
    - configmap/nic-link-watchdog-script # kube-system, NEW (kustomize hash suffix)
    - kustomization/nic-link-watchdog    # flux-system namespace field = kube-system, NEW
    - file/kubernetes/apps/kube-system/kustomization.yaml   # one resources line
    - prometheusrule/node-network-alerts # monitoring, NEW
    - file/kubernetes/apps/monitoring/kube-prometheus-stack/app/kustomization.yaml   # one resources line
    - file/docs/troubleshooting/node-reboot-observability.md   # §3.6 docs
    - file/docs/sops/unifi-device-firmware.md                  # §3.6 docs (pause before switch work)
  shared: [node-uplink, control-plane-vip, etcd, monitoring, logging]   # logging: §4.4 reads ES pod logs; order after any edot-collector bump (edot-collector-0.167.0)
depends_on: []
conflicts_with:
  - talos-hardware-watchdog     # why: both render + hot-apply the same Talos machine config, and its §3.3 forced hang reboots nuc14-03 mid our per-node soak (§4 gate 2 cannot be judged)
  - talos-linux-1.14.6          # why: rolls all 3 nodes (reboots) and re-renders the same machine config
  - talos-power-tuning-ab       # why: applies SysfsConfig (same document) on the same nodes
  - etcd-timeouts-5000-500      # why: applies the same machine config; its etcd restarts make §4 gate 2 (etcd/ping steady) unjudgeable
security_ref: null
capability_change: true               # nodes gain an autonomous link bounce and a guarded self-reboot
rollback_class: git-revert            # mode -> observe is a one-line kill switch; DS/alert removal = git revert; ASPM removal is hot (§5)
restore_proof: "§5: removing the patch makes Talos write each key's recorded DEFAULT back (kernel_param_spec.go resetKernelParam). §4 records that DEFAULT=1 for all four keys before we rely on it; proof = talosctl read of the four files back to 1 and no pci/devices row in kernelparamstatus."
backup_gate: "before the first Talos apply on each node: the .spec of talosctl get machineconfig v1alpha1 -o yaml saved to $W/live-1N.yaml (non-empty, python yaml extract, §2.4) AND talosctl validate --mode metal -c $W/live-1N.yaml prints valid, and the dry-run diff adds ONLY the 4 bus/pci/devices/0000:56:00.0/link/* params and says 'without a reboot'"
finding_refs: [F-8a477d41, F-43f0266f]   # 12-18 nuc14-02 outage (re-diagnosed: link loss, not a hard hang) + the 10-02 nuc14-02 igc link flap
review: ready-for-go@2026-12-20   # plan-reviewer-agent: round 1 needs-fix (4 blockers fixed in baa510f4b), round 2 ready-for-go; rung-2 bounce guard added by coordinator
status: vetted   # HUMAN-GATED: operator GO in chat; OQ-1 default = mode bounce, "watchdog active" only on explicit GO
window: null                          # sun-attended preferred (operator present for the mode flip); scheduler slots it
premises:
  - id: aspm-l1-on-11
    why: "§3.3 disables L1; a 0 here means someone already changed ASPM - re-plan."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/link/l1_aspm --nodes 192.168.55.11
    expect_exact: "1"
  - id: aspm-l1-on-12
    why: "§3.3 disables L1; a 0 here means someone already changed ASPM - re-plan."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/link/l1_aspm --nodes 192.168.55.12
    expect_exact: "1"
  - id: aspm-l1-on-13
    why: "§3.3 disables L1; a 0 here means someone already changed ASPM - re-plan."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/link/l1_aspm --nodes 192.168.55.13
    expect_exact: "1"
  - id: aspm-l11-on-12
    why: "§3.3 disables L1.1; the rollback relies on Talos recording the pre-change value 1."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/link/l1_1_aspm --nodes 192.168.55.12
    expect_exact: "1"
  - id: nic-i226-11
    why: "The global patch hard-codes PCI 0000:56:00.0; it must be the I226-V (0x125c) on every node."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/device --nodes 192.168.55.11
    expect_exact: "0x125c"
  - id: nic-i226-12
    why: "The global patch hard-codes PCI 0000:56:00.0; it must be the I226-V (0x125c) on every node."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/device --nodes 192.168.55.12
    expect_exact: "0x125c"
  - id: nic-i226-13
    why: "The global patch hard-codes PCI 0000:56:00.0; it must be the I226-V (0x125c) on every node."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/device --nodes 192.168.55.13
    expect_exact: "0x125c"
  - id: aspm-policy-default-12
    why: "With policy [default] the per-link sysfs knobs are what decides; another policy would re-enable states."
    run: talosctl read /sys/module/pcie_aspm/parameters/policy --nodes 192.168.55.12
    expect_contains: "[default]"
  - id: iface-enp86s0-12
    why: "The watchdog script and the alert key on enp86s0."
    run: talosctl list /sys/class/net --nodes 192.168.55.12 | grep -c enp86s0
    expect_exact: "1"
  - id: carrier-up-12
    why: "The watchdog arms only on a healthy link; start from carrier 1."
    run: talosctl read /sys/class/net/enp86s0/carrier --nodes 192.168.55.12
    expect_exact: "1"
  - id: no-pci-kernelparam-12
    why: "No pci/devices sysfs param applied yet (a hit = already applied: report, retire)."
    run: talosctl get kernelparamstatus --nodes 192.168.55.12 | grep -c pci/devices
    expect_exact: "0"
  - id: patch-not-in-talconfig
    why: "The patch is created in §3.3, never before (an early commit would leak into another plan's genconfig)."
    run: grep -c machine-sysfs-nic-aspm kubernetes/bootstrap/talos/talconfig.yaml
    expect_exact: "0"
  - id: ds-absent
    why: "§3.1 creates the DaemonSet; an existing one means this ran already."
    run: kubectl get ds -n kube-system -o name | grep -c nic-link-watchdog
    expect_exact: "0"
  - id: busybox-digest-in-repo
    why: "§3.1 reuses the busybox digest already pinned (and Renovate-tracked) for kmsg-heartbeat."
    run: grep -c 'busybox:1.38.0@sha256:a46257e06c82ad85242d0d38077d0a52d9896389ca60a1a59d3463db586e5fa4' kubernetes/apps/monitoring/edot-collector/app/kmsg-heartbeat-daemonset.yaml
    expect_exact: "1"
sops_refs: [docs/sops/talos-upgrade.md, docs/sops/monitoring.md, docs/sops/unifi-device-firmware.md, docs/troubleshooting/node-reboot-observability.md]
generated: "2026-12-20"
---

# nuc14 NIC link hardening: ASPM L1 off + per-node link watchdog

## 1. Summary & why

### 1.1 What happened

- k8s-nuc14-02 lost its network link on 2026-12-18 ~21:17Z and 2026-12-20 ~16:47Z.
- Talos stayed alive both times. The PiKVM console showed it Running at ~6 % CPU, logging
  "no route to host" to the VIP 192.168.55.10 and NTP timeouts.
- Basement-SW-24-PoE port 22 showed the physical link DOWN.
- Each time the node came back only after a Shelly power cycle.
- The 12-18 event was first filed as a "hard hang" (F-8a477d41). That diagnosis was wrong: the kernel was alive.
  The vetted plan `talos-hardware-watchdog` therefore does not cover it. A hardware watchdog fires only when
  machined/the kernel stop, and here they did not.
- The same NIC already flapped once on 2026-10-02 (F-43f0266f: clean Down->Up of 3.9 s, no tx-hang).

### 1.2 Hardware (live, 2026-12-20)

- All 3 nodes are NUC14RVK-B with an Intel I226-V NIC (PCI id `0x125c`, driver `igc`), iface `enp86s0`, PCI `0000:56:00.0`.
- They run kernel `6.18.51-talos` with Talos v1.14.1.
- All 3 read the same sysfs values:

| file under `/sys/bus/pci/devices/0000:56:00.0/` | value |
|---|---|
| `link/l1_aspm` | 1 |
| `link/l1_1_aspm` | 1 |
| `link/l1_2_aspm` | 0 |
| `link/l1_1_pcipm` | 1 |
| `link/l1_2_pcipm` | 1 |
| `power/control` | on (no runtime PM) |
| `/sys/module/pcie_aspm/parameters/policy` | `[default]` |

`carrier_changes` since boot: 01=8, 02=2, 03=8.

### 1.3 Change 1: PCIe ASPM L1 off on the NIC (hot)

**Upstream evidence.**
- `drivers/net/ethernet/intel/igc/igc_main.c` (torvalds/linux master) already turns off L1.2 for this exact chip at
  probe: `/* Disable ASPM L1.2 on I226 devices to avoid packet loss */ if (igc_is_device_id_i226(hw))
  pci_disable_link_state(pdev, PCIE_LINK_STATE_L1_2);`. That is why `l1_2_aspm` reads 0.
- Upstream therefore admits that I226 link power states cause loss. Taking L1 and L1.1 off as well goes **one step
  further than upstream**. It is the operator's decision from 2026-12-20, NOT an upstream fix.
- It is a low-cost hypothesis test:
  - cost: a few hundred mW of idle NIC power;
  - success criterion: no further link loss.
- It is **not proven** to be the cause. The cause may also be the port, the cable or the NUC, so §7 runs the
  port/cable swap test as well.

**Kernel semantics** (`drivers/pci/pcie/aspm.c`, `aspm_attr_store_common`):
- Writing 0 to `l1_aspm` sets `link->aspm_disable |= L1` and also `|= PCIE_LINK_STATE_L1SS` (all four substates).
- It then calls `pcie_config_aspm_link()` on both ends of the link.
- So L1 off alone already zeroes `l1_1_*`/`l1_2_*`.
- We still write all four keys explicitly. Talos records a DEFAULT only for keys it manages, so this way the hot
  rollback restores `l1_1_aspm`, `l1_1_pcipm` and `l1_2_pcipm` too. With `l1_aspm` alone, they would stay 0 after a
  rollback.
- We leave `l1_2_aspm` alone: the driver owns it, and it is 0 before and after.

**Talos semantics** (siderolabs/talos v1.14.1):
- Key path (`pkg/machinery/kernel/kernel.go` `Param.Path`):
  - the key's first separator is `/`, so slashes and the dots in `00.0` stay intact (the header of
    `machine-sysfs-power.yaml` explains the same rule);
  - Talos prefixes `/sys`.
- `internal/app/machined/pkg/controllers/runtime/kernel_param_spec.go`:
  - **Recording the default.** `updateKernelParam` reads each key's current value just before it first writes that
    key, and stores it as DEFAULT. It processes the keys in sorted ID order (the live `kernelparamstatus` list is
    sorted: `cpu1, cpu10, cpu11`), so `l1_1_aspm < l1_1_pcipm < l1_2_pcipm < l1_aspm`.
  - **Why that order matters.** `l1_aspm`, whose write cascades to the substates, is written LAST. All four defaults
    are therefore recorded as 1. §4 gate 1 checks this instead of trusting it.
  - **Rollback.** `resetKernelParam` writes the DEFAULT back when a key leaves the config. That is hot.
  - **If a write fails.** The controller collects the error and retries with backoff. The other params are still
    written.
- Rendered and validated on a scratch copy (talhelper genconfig + validate nodeconfig, 2026-12-20). The only diff on
  each node is 4 added lines in the existing `SysfsConfig` document:
  ```
  >   bus/pci/devices/0000:56:00.0/link/l1_1_aspm: "0"
  >   bus/pci/devices/0000:56:00.0/link/l1_1_pcipm: "0"
  >   bus/pci/devices/0000:56:00.0/link/l1_2_pcipm: "0"
  >   bus/pci/devices/0000:56:00.0/link/l1_aspm: "0"
  ```

**Can the OS write it?**
- The files exist, and the kernel creates them only when the OS owns ASPM for the link (`aspm_ctrl_attrs_are_visible`
  needs a link state, and none is built when the firmware denies control).
- Writability is still proven on ONE node first (§3.4).
- A rejected write shows ONLY in the read-back: the file still reads 1. `kernelparamstatus` is no signal here.
  `aspm_attr_store_common` returns `len` (success) for any boolean input, and `pcie_config_aspm_link()` returns
  void. So Talos's `WriteParam` succeeds and writes the status rows (CURRENT 0) even when the hardware state did not
  change. The read-back reports `link->aspm_enabled`, which `pcie_config_aspm_link()` sets.
- In that case: §5 on that node, do not touch the others, and report "BIOS keeps ASPM control". The fallback is a
  boot-time `pcie_aspm=off`, which needs a reboot and is a separate plan.

**Not in scope: EEE.** Talos has no EEE knob (the `EthernetConfig` fields are rings, features, channels and
wakeOnLan), and `talosctl get ethernetstatus` shows no EEE. See §7.

### 1.4 Change 2: nic-link-watchdog DaemonSet (design)

The pod runs on every node, uses `hostNetwork` and is privileged. Every 10 s it pings these targets (1 packet, 2 s
timeout each):
- `192.168.55.1`: the gateway;
- `192.168.55.240`: the NAS (on the other switch);
- the two other nodes (its own IP is dropped).

"Lost" means EVERY target is silent; a single reply resets the whole outage.
- Peers sit on the same Basement-SW-24-PoE. As long as SW-24 works, a gateway reboot, a Basement-SW-48 reboot or a NAS
  outage never counts as "lost".
- The script fails loud (exit 1, CrashLoop, `NicLinkWatchdogNotReady`) if `NODE_IP` is missing. A ping to its own IP
  is answered locally, so a missing `NODE_IP` would make the watchdog blind.

| Rung | Condition | Action |
|---|---|---|
| arm | first successful probe since pod start | none (never acts before it has seen a healthy link) |
| 1 | lost >= 180 s + (ORD-1) x 60 s (3 / 4 / 5 min), once per outage | `ip link set dev enp86s0 down`, 3 s, `up` |
| 2 | lost >= 1800 s + (ORD-1) x 1800 s **and** `carrier`==0 continuously >= 600 s **and** no watchdog reboot in the last 24 h (stamp on hostPath) | write the stamp, `sync &` + 10 s (a sync blocked on a dead CIFS/Longhorn mount must not stall the reboot), sysrq `s`, `u`, `b` |

How the rungs are guarded:
- **ORD stagger.** nuc14-03 = 1, nuc14-02 = 2, nuc14-01 = 3. Rung 1 comes at 3 / 4 / 5 min, so a shared outage
  never bounces all three uplinks in the same second. Rung 2 comes at 30 / 60 / 90 min. nuc14-01 hosts Home
  Assistant (hostNetwork), so it goes last.
- **Why sysrq.** Today's remedy is a Shelly power cut. sysrq `s`+`u`+`b` is strictly gentler: it syncs and
  remounts read-only first.
- **Why not `talosctl reboot`.** The local apid would be reachable over loopback even with the uplink dead, so
  reachability is not the reason. The real reasons:
  - Talos's graceful reboot cordons and drains through the kube API. From an isolated node, the API (VIP, etcd
    quorum) is unreachable, so the drain only waits out its timeout.
  - The pod would need Talos API credentials with the `os:operator` role (`kubernetesTalosAPIAccess` plus a Talos
    ServiceAccount) to call apid at all. That is a standing credential for a single-purpose pod.
- **Journal size.** Heartbeats go to stdout only. The journal holds events, and is trimmed to 500 lines at start
  and whenever it passes 1000 lines (checked every heartbeat).
- **No reboot loop.** After a reboot with the link still dead, the kubelet cannot fetch pod specs, so no new
  watchdog pod starts. The 24 h stamp covers the case where the link comes back briefly.

Why each false positive cannot cause a reboot (operator requirement: never two nodes for one shared upstream
outage):

| Shared event | carrier on nodes | Effect |
|---|---|---|
| UDM gateway reboot / firmware | 1 | Peers still answer, so not "lost". No action. |
| Basement-SW-48 reboot (NAS, gateway uplink) | 1 | Peers answer through SW-24. No action. |
| UniFi mis-provisioning / SW-24 software hang with ports up | 1 | Rung 1 bounce at 3 / 4 / 5 min. That is harmless: the links already carry nothing. Rung 2 is **blocked** (carrier 1). |
| SW-24 reboot / firmware upgrade (~2-10 min) | 0 | Rung 1 at 3 / 4 / 5 min, harmless. Rung 2 needs 30 min. No reboot. |
| Planned SW-24 work | - | Set the mode to `paused` first (§3.6 adds this to `unifi-device-firmware.md`). |
| **SW-24 dead / unpowered > 30 min** | 0 | **Residual.** nuc14-03 reboots at 30 min. nuc14-02 reboots at 60 min only if the switch is STILL dark after 60 min; nuc14-01 at 90 min. Each node reboots at most once in 24 h. The cluster is already fully partitioned in this case, so the reboots change nothing, but they break the letter of "never two". Open question OQ-1. |

There is no local signal that tells "my NIC died" from "the whole switch died". Every node hangs off the one SW-24,
and no out-of-band path exists. The stagger plus the 30-minute floor is the closest a node-local design can get.

Rung 2 also needs carrier 0. If, in the real failure mode, the NIC still reports carrier 1 (a stale PHY), rung 2
never fires. The node is then no worse off than today: the alert fires on recovery and a human uses the Shelly. The
journal answers this question on the next drop, because it logs `loss-start carrier=X`.

**Mode** comes from the ConfigMap `nic-link-watchdog-mode`. The pod reads it every loop, so a change needs no
restart.

| Mode | Behaviour |
|---|---|
| `active` | rungs 1 and 2 |
| `bounce` | rung 1 only; rung 2 is logged as WOULD |
| `observe` | log only (also the fallback for a missing or unknown value) |
| `paused` | no probing |

**Logs and trail.** The pod writes every event to three places:
- stdout (shipped to ES as pod logs once the link is back);
- `/dev/kmsg`, with `<12>` for actions and `<14>` for start/arm;
- a journal on hostPath `/var/lib/nic-link-watchdog/events.log`, which survives reboots.

At start, the pod replays the last 20 journal lines to stdout. The kmsg UDP shipping to ES loses whatever is
emitted while the link is dead, so the hostPath journal plus the replay is what gets the events to ES. Heartbeat:
`ok` to stdout every 10 min.

**Image.** `busybox:1.38.0@sha256:a46257e0…` is the same digest that `kmsg-heartbeat` already pins and Renovate
tracks. It has the applets `ip`, `ping`, `timeout`, `sync`, `tail` and `awk` (checked live with `busybox --list` in
the kmsg-heartbeat pod).

**Tests run on the script.**
- `sh -n` passes.
- A stubbed local run (stub `ping`/`ip`, fake sysfs carrier, sysrq to a file) covers these cases:
  - observe -> `WOULD action=bounce`, `WOULD action=reboot`, sysrq untouched;
  - active with carrier 1 -> bounce, then `reboot-blocked reason=carrier-not-down-long-enough`;
  - not armed -> no action;
  - active with carrier 0 -> bounce, then `action=reboot`, sysrq `b` written, stamp created;
  - stamp present -> `reboot-blocked reason=cooldown`;
  - recovery after a bounce -> `recovered after 6s bounced=1`;
  - re-run 2026-12-20 after the review fixes: ORD-staggered rung 1 (`bounce_after=62s` on nuc14-02), `sync &` path, and heartbeats no longer in the journal (0 `ok` lines in it);
  - `NODE_IP` empty -> `FATAL`, rc 1.
- The rendered kustomization passes kubeconform, and `kubectl apply --dry-run=server -n kube-system` was accepted
  (PSA privileged).

### 1.5 Change 3: alerts

The alerts go in a new `node-network-alerts.yaml` with the `release: kube-prometheus-stack` label.

| Alert | Fires when |
|---|---|
| `NodeUplinkCarrierFlap` | `increase(node_network_carrier_changes_total{device="enp86s0"}[30m]) > 0` on a node that has been up for more than 35 min. The boot guard is there because the counter restarts at boot. |
| `NicLinkWatchdogNotReady` | a node has had no ready watchdog pod for 15 min |
| `NicLinkWatchdogAbsent` | the DaemonSet series has been gone for 30 min |

- Checked live: the `NodeUplinkCarrierFlap` expression returns `[]` today. With `>= 0` as the negative control it
  returns 11 and 13 (12 is excluded by the boot guard: booted < 35 min ago), so the join works.
- These alerts can only fire AFTER recovery. While a node's link is dead it cannot be scraped, and Prometheus itself
  may run on that node (blind spot `project_monitoring_single_node_blind_spot`).

## 2. Pre-checks (read-only)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; eval "$(mise env -s zsh)"
W=/private/tmp/claude-501/nic-hardening-YYYYMMDD; mkdir -p $W   # pin the date LITERALLY at GO; set W and T at the top of EVERY bash call
T=/Volumes/MacOffload/code/cberg-home-nextgen/kubernetes/bootstrap/talos
```

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py nuc14-nic-link-hardening --require-premises` prints PASS.
   - A `no-pci-kernelparam-*` or `ds-absent` failure means the work already ran. Report it; do not re-run.
2. Sysfs baseline on every node, saved for §4/§5:
   ```bash
   for n in 11 12 13; do for f in l1_aspm l1_1_aspm l1_2_aspm l1_1_pcipm l1_2_pcipm; do printf "%s %s=" $n $f;
     talosctl -n 192.168.55.$n read /sys/bus/pci/devices/0000:56:00.0/link/$f | tr -d '\n'; echo; done;
     printf "%s carrier_changes=" $n; talosctl -n 192.168.55.$n read /sys/class/net/enp86s0/carrier_changes; done | tee $W/aspm-before.txt
   ```
   Expected values per node: 1 1 0 1 1. Anything else: STOP and re-plan.
3. Cluster health:
   - `kubectl get nodes`: 3 Ready;
   - `talosctl -n 192.168.55.11 etcd members`: 3;
   - `talosctl -n 192.168.55.11,192.168.55.12,192.168.55.13 etcd status`: 3 rows, no errors;
   - `flux get kustomizations -A | awk 'NR==1 || $5 != "True"'`: header only;
   - `kubectl -n storage get volumes.longhorn.io`: no `faulted`.
   - Any failure: STOP.
4. Back up the machine config on each node. Save only the `.spec`: the raw `-o yaml` output is a COSI resource
   wrapper that `apply-config` and `validate` do not accept.
   ```bash
   for n in 1 2 3; do talosctl -n 192.168.55.1$n get machineconfig v1alpha1 -o yaml | python3 -c "import sys,yaml;d=next(yaml.safe_load_all(sys.stdin));sys.stdout.write(d['spec'])" > $W/live-1$n.yaml
     wc -c < $W/live-1$n.yaml; talosctl validate --mode metal -c $W/live-1$n.yaml || echo BACKUP_INVALID_1$n; done
   ```
   **GATE:** three non-zero byte counts and three `is valid for metal mode` lines, and no `BACKUP_INVALID`.
   - A `.machine.files is deprecated` WARNING is expected and fine. It was measured on nuc14-02 on 2026-12-20:
     16559 B, valid.
   - These files hold cluster secrets. `$W` lives under `/private/tmp`; delete it after the window
     (`rm -rf $W`), and never copy it into the repo.
5. Make sure nothing else is in flight:
   - `git -C /Volumes/MacOffload/code/cberg-home-nextgen log origin/main -1`;
   - no other Talos plan active (see `conflicts_with`);
   - no headless window running;
   - nobody is working on the UniFi switches.
6. Note which node holds the VIP, for §4 gate 2: `talosctl get addresses --nodes 192.168.55.11,192.168.55.12,192.168.55.13 | grep 192.168.55.10/`.

## 3. Steps

### 3.1 Watchdog + alerts in `observe` mode (GitOps)

Create these files. They were rendered and validated on a scratch copy; see §1.4.

`kubernetes/apps/kube-system/nic-link-watchdog/ks.yaml`:

```yaml
# yaml-language-server: $schema=https://raw.githubusercontent.com/fluxcd-community/flux2-schemas/main/kustomization-kustomize-v1.json
---
# nic-link-watchdog (plan nuc14-nic-link-hardening, 2026-12): per-node self-heal
# for a dead uplink while the kernel keeps running (k8s-nuc14-02, 12-18 + 12-20).
apiVersion: kustomize.toolkit.fluxcd.io/v1
kind: Kustomization
metadata:
  name: &app nic-link-watchdog
  namespace: &namespace kube-system
  labels:
    # The script uses plain shell variables; no envsubst wanted.
    substitution.flux.home.arpa/disabled: "true"
spec:
  commonMetadata:
    labels:
      app.kubernetes.io/name: *app
  interval: 30m
  path: ./kubernetes/apps/kube-system/nic-link-watchdog/app
  prune: true
  sourceRef:
    kind: GitRepository
    name: flux-system
    namespace: flux-system
  targetNamespace: *namespace
  timeout: 5m
  wait: false
```

`kubernetes/apps/kube-system/nic-link-watchdog/app/kustomization.yaml`:

```yaml
---
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - ./mode-configmap.yaml
  - ./daemonset.yaml
configMapGenerator:
  # Hash-suffixed: a script change rolls the DaemonSet. The mode ConfigMap is
  # NOT generated, so flipping the mode never restarts the pods.
  - name: nic-link-watchdog-script
    files:
      - ./nic-link-watchdog.sh
```

`kubernetes/apps/kube-system/nic-link-watchdog/app/mode-configmap.yaml`:

```yaml
---
# Read by the script on every loop (ConfigMap volume, no subPath, so kubelet
# updates it in place within ~1 min; no pod restart).
#   active  = rung 1 (link bounce) + rung 2 (reboot, guarded)
#   bounce  = rung 1 only; rung 2 logged as WOULD
#   observe = log only (also the fallback for a missing/unknown value)
#   paused  = no probing; set BEFORE planned Basement-SW-24-PoE work
apiVersion: v1
kind: ConfigMap
metadata:
  name: nic-link-watchdog-mode
data:
  mode: observe
```

`kubernetes/apps/kube-system/nic-link-watchdog/app/daemonset.yaml`:

```yaml
---
# nic-link-watchdog: one pod per node. hostNetwork so the probes leave through
# the node's own enp86s0 and `ip link` acts on it; privileged for `ip link`
# (CAP_NET_ADMIN in the host netns), /dev/kmsg and /proc/sysrq-trigger. No
# service account token, read-only root, tiny resources. kube-system enforces
# PodSecurity privileged. Ladder + guards: header of nic-link-watchdog.sh.
apiVersion: apps/v1
kind: DaemonSet
metadata:
  name: nic-link-watchdog
spec:
  selector:
    matchLabels:
      app.kubernetes.io/name: nic-link-watchdog
  updateStrategy:
    type: RollingUpdate
    rollingUpdate:
      maxUnavailable: 1
  template:
    metadata:
      labels:
        app.kubernetes.io/name: nic-link-watchdog
    spec:
      hostNetwork: true
      priorityClassName: system-node-critical
      tolerations:
        - operator: Exists
      automountServiceAccountToken: false
      enableServiceLinks: false
      terminationGracePeriodSeconds: 5
      containers:
        - name: watchdog
          image: busybox:1.38.0@sha256:a46257e06c82ad85242d0d38077d0a52d9896389ca60a1a59d3463db586e5fa4
          command: ["/bin/sh", "/scripts/nic-link-watchdog.sh"]
          env:
            - name: NODE_NAME
              valueFrom:
                fieldRef:
                  fieldPath: spec.nodeName
            - name: NODE_IP
              valueFrom:
                fieldRef:
                  fieldPath: status.hostIP
          securityContext:
            privileged: true
            readOnlyRootFilesystem: true
            runAsUser: 0
          resources:
            requests:
              cpu: 5m
              memory: 8Mi
            limits:
              memory: 32Mi
          volumeMounts:
            - name: script
              mountPath: /scripts
              readOnly: true
            - name: mode
              mountPath: /etc/nic-link-watchdog
              readOnly: true
            - name: state
              mountPath: /state
            - name: tmp
              mountPath: /tmp
      volumes:
        - name: script
          configMap:
            name: nic-link-watchdog-script
        - name: mode
          configMap:
            name: nic-link-watchdog-mode
        - name: state
          # Survives pod restarts and reboots: event journal (replayed to
          # stdout at start, so outage-time events reach ES) + reboot stamp.
          hostPath:
            path: /var/lib/nic-link-watchdog
            type: DirectoryOrCreate
        - name: tmp
          emptyDir:
            medium: Memory
            sizeLimit: 1Mi
```

`kubernetes/apps/kube-system/nic-link-watchdog/app/nic-link-watchdog.sh`. Paste it verbatim. The ks label disables
Flux postBuild substitution, so `$VAR` stays as written; do NOT escape it as `$$`.

```sh
#!/bin/sh
# nic-link-watchdog (plan nuc14-nic-link-hardening, 2026-12). One pod per node,
# hostNetwork, privileged. Heals a node whose OWN link died while its kernel
# kept running (k8s-nuc14-02, 2026-12-18 and 2026-12-20).
#
# Ladder, per outage ("lost" = EVERY target silent; one answer resets all):
#   rung 1  lost >= BOUNCE_AFTER + (ORD-1)*60    -> ip link down/up, once
#   rung 2  lost >= REBOOT_AFTER + (ORD-1)*STAGGER
#           AND carrier==0 for >= CARRIER_DOWN_MIN
#           AND no watchdog reboot in REBOOT_COOLDOWN -> sysrq s,u,b
# Never acts before the first successful probe since pod start (armed=0).
# mode file: active (both rungs) | bounce (rung 1 only) | observe (log only)
# | paused (no probing). Missing/unknown = observe.
IFACE="${IFACE:-enp86s0}"
TARGETS="${TARGETS:-192.168.55.1 192.168.55.240 192.168.55.11 192.168.55.12 192.168.55.13}"
INTERVAL="${INTERVAL:-10}"
BOUNCE_AFTER="${BOUNCE_AFTER:-180}"
REBOOT_AFTER="${REBOOT_AFTER:-1800}"
STAGGER="${STAGGER:-1800}"
CARRIER_DOWN_MIN="${CARRIER_DOWN_MIN:-600}"
REBOOT_COOLDOWN="${REBOOT_COOLDOWN:-86400}"
HEARTBEAT="${HEARTBEAT:-600}"
MODE_FILE="${MODE_FILE:-/etc/nic-link-watchdog/mode}"
STATE_DIR="${STATE_DIR:-/state}"
KMSG="${KMSG:-/dev/kmsg}"
SYSRQ="${SYSRQ:-/proc/sysrq-trigger}"
SYSNET="${SYSNET:-/sys/class/net}"
MAX_LOOPS="${MAX_LOOPS:-0}"
NODE_NAME="${NODE_NAME:-unknown}"
NODE_IP="${NODE_IP:-}"

# Reboot order in a SHARED outage (all ports dark): nuc14-03 first, nuc14-01
# (Home Assistant, hostNetwork) last. Unknown name = last.
case "$NODE_NAME" in
  *-03) ORD=1 ;;
  *-02) ORD=2 ;;
  *) ORD=3 ;;
esac

# Fail loud without our own IP: it would stay in TARGETS and mask a dead link.
[ -n "$NODE_IP" ] || { echo "FATAL: NODE_IP unset" >&2; exit 1; }

# Drop our own address: a ping to it is answered locally and would mask a dead link.
T=""
for t in $TARGETS; do
  [ "$t" = "$NODE_IP" ] || T="$T $t"
done
TARGETS="${T# }"

mkdir -p "$STATE_DIR"

log() {
  # $1 = kmsg priority (12 warning, 14 info, "" = stdout + journal only)
  pri="$1"; shift
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  msg="cberg-nic-link-watchdog node=$NODE_NAME $*"
  echo "$ts $msg"
  # Heartbeats (pri "") go to stdout only; the journal keeps events.
  [ -n "$pri" ] || return 0
  echo "$ts $msg" >> "$STATE_DIR/events.log"
  echo "<$pri>$msg" > "$KMSG" 2>/dev/null
  return 0
}

mode() {
  if [ -n "$MODE_OVERRIDE" ]; then m="$MODE_OVERRIDE"; else m=$(cat "$MODE_FILE" 2>/dev/null); fi
  case "$m" in active|bounce|observe|paused) echo "$m" ;; *) echo observe ;; esac
}

carrier() {
  c=$(cat "$SYSNET/$IFACE/carrier" 2>/dev/null)
  [ "$c" = 1 ] && echo 1 || echo 0
}

probe() {
  for t in $TARGETS; do
    ping -c 1 -W 2 "$t" >/dev/null 2>&1 && return 0
  done
  return 1
}

# Keep the journal bounded, then replay its tail to stdout so events written
# while the link was dead reach Elasticsearch once it is back.
if [ -f "$STATE_DIR/events.log" ]; then
  tail -n 500 "$STATE_DIR/events.log" > "$STATE_DIR/events.tmp" && mv "$STATE_DIR/events.tmp" "$STATE_DIR/events.log"
  tail -n 20 "$STATE_DIR/events.log" | while read -r line; do echo "replay: $line"; done
fi

NEED=$((REBOOT_AFTER + (ORD - 1) * STAGGER))
BNEED=$((BOUNCE_AFTER + (ORD - 1) * 60))
log 14 "start mode=$(mode) ord=$ORD iface=$IFACE targets=[$TARGETS] bounce_after=${BNEED}s reboot_after=${NEED}s carrier_down_min=${CARRIER_DOWN_MIN}s"

armed="${START_ARMED:-0}"; lost_since=0; bounced=0; cdown_since=0; last_hb=0; last_block=""; last_block_t=0; loops=0
while :; do
  now=$(date +%s); m=$(mode)
  if [ "$m" = paused ]; then
    lost_since=0; bounced=0; cdown_since=0
  elif probe; then
    [ "$armed" = 0 ] && log 14 "armed mode=$m"
    armed=1
    [ "$lost_since" != 0 ] && log 12 "recovered after $((now - lost_since))s bounced=$bounced carrier=$(carrier)"
    lost_since=0; bounced=0; cdown_since=0; last_block=""
  elif [ "$armed" = 1 ]; then
    c=$(carrier)
    [ "$lost_since" = 0 ] && { lost_since=$now; log 12 "loss-start carrier=$c mode=$m"; }
    if [ "$c" = 0 ]; then [ "$cdown_since" = 0 ] && cdown_since=$now; else cdown_since=0; fi
    lost=$((now - lost_since))
    if [ "$bounced" = 0 ] && [ "$lost" -ge "$BNEED" ]; then
      bounced=1
      if [ "$m" = active ] || [ "$m" = bounce ]; then
        log 12 "action=bounce lost=${lost}s carrier=$c"
        ip link set dev "$IFACE" down; rc1=$?
        sleep 3
        ip link set dev "$IFACE" up; rc2=$?
        log 12 "bounce-done rc_down=$rc1 rc_up=$rc2"
      else
        log 12 "WOULD action=bounce lost=${lost}s carrier=$c mode=$m"
      fi
    fi
    if [ "$lost" -ge "$NEED" ]; then
      cd_s=0; [ "$cdown_since" != 0 ] && cd_s=$((now - cdown_since))
      lastr=$(cat "$STATE_DIR/last-reboot" 2>/dev/null); lastr="${lastr:-0}"
      reason=""
      if [ "$bounced" != 1 ]; then reason="no-bounce-yet"
      elif [ "$cd_s" -lt "$CARRIER_DOWN_MIN" ]; then reason="carrier-not-down-long-enough(${cd_s}s,carrier=$c)"
      elif [ $((now - lastr)) -lt "$REBOOT_COOLDOWN" ]; then reason="cooldown(last=$lastr)"
      fi
      if [ -n "$reason" ]; then
        if [ "$reason" != "$last_block" ] || [ $((now - last_block_t)) -ge "$HEARTBEAT" ]; then
          log 12 "reboot-blocked reason=$reason lost=${lost}s"
          last_block="$reason"; last_block_t=$now
        fi
      elif [ "$m" = active ]; then
        echo "$now" > "$STATE_DIR/last-reboot"
        log 12 "action=reboot lost=${lost}s carrier_down=${cd_s}s bounced=$bounced"
        # sync can block on a dead CIFS/iSCSI mount: never let it stall the reboot
        sync &
        sleep 10
        echo s > "$SYSRQ"; sleep 5
        echo u > "$SYSRQ"; sleep 2
        echo b > "$SYSRQ"
        sleep 60
      else
        if [ "$last_block" != would ]; then
          log 12 "WOULD action=reboot lost=${lost}s carrier_down=${cd_s}s mode=$m"
          last_block=would
        fi
      fi
    fi
  fi
  if [ $((now - last_hb)) -ge "$HEARTBEAT" ]; then
    log "" "ok mode=$m armed=$armed lost_since=$lost_since carrier=$(carrier)"
    last_hb=$now
    # keep the journal bounded while running, not only at start
    if [ "$(wc -l < "$STATE_DIR/events.log" 2>/dev/null || echo 0)" -gt 1000 ]; then
      tail -n 500 "$STATE_DIR/events.log" > "$STATE_DIR/events.tmp" && mv "$STATE_DIR/events.tmp" "$STATE_DIR/events.log"
    fi
  fi
  loops=$((loops + 1))
  [ "$MAX_LOOPS" != 0 ] && [ "$loops" -ge "$MAX_LOOPS" ] && exit 0
  sleep "$INTERVAL"
done
```

`kubernetes/apps/monitoring/kube-prometheus-stack/app/node-network-alerts.yaml`:

```yaml
---
# Node uplink alerts (plan nuc14-nic-link-hardening, 2026-12). k8s-nuc14-02
# lost its enp86s0 link twice (12-18, 12-20) with the kernel alive; the
# nic-link-watchdog DaemonSet (kube-system) now bounces the link / reboots.
# These fire AFTER recovery (the node is unscrapeable while its link is dead,
# and Prometheus itself may live on that node): they make every self-heal
# visible instead of silent.
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  labels:
    app.kubernetes.io/name: kube-prometheus-stack
    app.kubernetes.io/part-of: kube-prometheus-stack
    release: kube-prometheus-stack  # required — Prometheus ruleSelector matchLabels
  name: node-network-alerts
  namespace: monitoring
spec:
  groups:
    - name: node.network.rules
      rules:
        - alert: NodeUplinkCarrierFlap
          # Boot guard: the counter restarts at boot and link-up at boot counts
          # as an increase; only judge nodes up > 35 min (window 30m + slack).
          expr: |
            (increase(node_network_carrier_changes_total{device="enp86s0"}[30m]) > 0)
            and on(instance)
            (time() - node_boot_time_seconds > 2100)
          for: 0m
          labels:
            severity: warning
            category: node-hardware
            component: node
          annotations:
            summary: "Uplink enp86s0 lost carrier on {{ $labels.instance }}"
            description: >-
              enp86s0 on {{ $labels.instance }} changed carrier state {{ $value }} times in 30 min
              (a real link drop, or a nic-link-watchdog bounce). Read the watchdog journal:
              kubectl logs -n kube-system -l app.kubernetes.io/name=nic-link-watchdog --prefix --tail=-1 | grep -i -e loss-start -e action= -e recovered
        - alert: NicLinkWatchdogNotReady
          expr: |
            (kube_daemonset_status_desired_number_scheduled{namespace="kube-system",daemonset="nic-link-watchdog"}
            - kube_daemonset_status_number_ready{namespace="kube-system",daemonset="nic-link-watchdog"}) > 0
          for: 15m
          labels:
            severity: warning
            category: node-hardware
            component: node
          annotations:
            summary: "nic-link-watchdog not running on every node"
            description: "{{ $value }} node(s) have no ready nic-link-watchdog pod for 15 min: those nodes have no self-heal for a dead uplink."
        - alert: NicLinkWatchdogAbsent
          expr: absent(kube_daemonset_status_number_ready{namespace="kube-system",daemonset="nic-link-watchdog"})
          for: 30m
          labels:
            severity: warning
            category: node-hardware
            component: node
          annotations:
            summary: "nic-link-watchdog DaemonSet missing"
            description: "kube-state-metrics reports no nic-link-watchdog DaemonSet for 30 min (deleted, or the series stopped being scraped)."
```

Make the two list edits. Each one is dry-tested on a scratch copy and anchors on a unique line:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
python3 - <<'EOF'
from pathlib import Path
for p, anchor, new in [
  ("kubernetes/apps/kube-system/kustomization.yaml", "  - ./crash-ghost-reaper/ks.yaml\n", "  - ./nic-link-watchdog/ks.yaml\n"),
  ("kubernetes/apps/monitoring/kube-prometheus-stack/app/kustomization.yaml", "  - ./node-hardware-alerts.yaml\n", "  - ./node-network-alerts.yaml\n"),
]:
    f = Path(p); s = f.read_text(); assert s.count(anchor) == 1, p
    f.write_text(s.replace(anchor, anchor + new))
EOF
git diff --stat kubernetes/apps/kube-system/kustomization.yaml kubernetes/apps/monitoring/kube-prometheus-stack/app/kustomization.yaml   # 2 files, +1 each
kubectl kustomize kubernetes/apps/kube-system/nic-link-watchdog/app | kubeconform -summary -ignore-missing-schemas   # Valid: 3
kubeconform -summary -ignore-missing-schemas kubernetes/apps/monitoring/kube-prometheus-stack/app/node-network-alerts.yaml
```

The `kube-system/kustomization.yaml` edit puts the new ks line under `resources:`. It must NOT land under
`patches:` (see `feedback_kustomization_append_wrong_key`): `git diff` must show the `+` line directly after
`./crash-ghost-reaper/ks.yaml`.

Commit and push. Never use `git add -A`. `git commit --only` refuses untracked paths, so `git add` every NEW
file first:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
printf '%s\n' 'feat(kube-system): nic-link-watchdog DaemonSet (observe) + node-network-alerts' '' \
  'Plan nuc14-nic-link-hardening: per-node uplink self-heal for nuc14-02 link loss' '(12-18, 12-20). Ships in mode observe.' '' \
  'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' > $W/msg-ds.txt
git add kubernetes/apps/kube-system/nic-link-watchdog kubernetes/apps/monitoring/kube-prometheus-stack/app/node-network-alerts.yaml   # the NEW paths
git commit --only kubernetes/apps/kube-system/nic-link-watchdog kubernetes/apps/kube-system/kustomization.yaml \
  kubernetes/apps/monitoring/kube-prometheus-stack/app/node-network-alerts.yaml \
  kubernetes/apps/monitoring/kube-prometheus-stack/app/kustomization.yaml -F $W/msg-ds.txt
git log -1 --format=%s     # must be YOUR subject; amend before push if not
git show --stat HEAD       # exactly these 8 files: 5 under nic-link-watchdog/, 2 kustomization.yaml, node-network-alerts.yaml
git push
```

### 3.2 Self-tests in the live pods (mutation-free)

Wait for the rollout. Don't trust `rollout status` alone (`feedback_rollout_status_old_generation`):

```bash
kubectl get ds nic-link-watchdog -n kube-system -o jsonpath='{.status.desiredNumberScheduled} {.status.numberReady} {.status.updatedNumberScheduled}'; echo   # 3 3 3
kubectl get pods -n kube-system -l app.kubernetes.io/name=nic-link-watchdog -o wide   # one per node, Running, 0 restarts
```

For EACH pod, run the four checks below.

```bash
for P in $(kubectl get pods -n kube-system -l app.kubernetes.io/name=nic-link-watchdog -o name); do echo "== $P"; kubectl logs -n kube-system $P --tail=-1 | grep -i -e "start mode=" -e armed; done
```

**GATE A (can fail).** For each pod:
- a `start mode=observe` line whose `targets=[...]` lists exactly 4 IPs and NOT that node's own IP;
- an `armed` line within 1 min.

A missing `armed` means no target answers ICMP from the host netns. Then STOP and investigate. Possible causes are a
Cilium host policy or the gateway dropping ICMP. Do not activate.

```bash
for P in $(kubectl get pods -n kube-system -l app.kubernetes.io/name=nic-link-watchdog -o name); do echo "== $P";
  kubectl exec -n kube-system $P -- sh -c 'for t in 192.168.55.1 192.168.55.240 192.168.55.11 192.168.55.12 192.168.55.13; do ping -c 1 -W 2 $t >/dev/null 2>&1 && echo "OK $t" || echo "NO $t"; done; test -w /proc/sysrq-trigger && echo SYSRQ_W; echo "operstate=$(cat /sys/class/net/enp86s0/operstate)"; ip link show dev enp86s0 | grep -c LOWER_UP; cat /sys/class/net/enp86s0/carrier'; done
```

**GATE B (can fail).** For each pod:
- `OK` for at least 4 of the 5 targets (its own IP always answers locally);
- `SYSRQ_W`;
- `operstate=up`, and the `LOWER_UP` count is `1`. busybox 1.38 `ip -o link` prints no `state` field, so do not
  grep for it;
- carrier `1`.

Each failure blocks a specific path:
- no `SYSRQ_W`: rung 2 could never work. Keep the mode at `bounce` and report.
- `ip` errors: the pod is not in the host netns. Then STOP.

Ladder dry run in observe mode. It uses unreachable TEST-NET targets, a fake carrier 0 and sysrq redirected to
/dev/null, all in a separate state dir. It cannot act: MODE_OVERRIDE wins over the mode file, and SYSRQ points at
/dev/null.

```bash
P=$(kubectl get pods -n kube-system -l app.kubernetes.io/name=nic-link-watchdog -o name | head -1)
# NODE_NAME=selftest-03 forces ORD=1 (rung 1 at BOUNCE_AFTER+0) whichever node the pod runs on
kubectl exec -n kube-system $P -- sh -c 'mkdir -p /tmp/fake/enp86s0 && echo 0 > /tmp/fake/enp86s0/carrier && env NODE_NAME=selftest-03 MODE_OVERRIDE=observe START_ARMED=1 TARGETS="192.0.2.1 192.0.2.2" STATE_DIR=/tmp/st KMSG=/dev/null SYSRQ=/dev/null SYSNET=/tmp/fake INTERVAL=1 BOUNCE_AFTER=3 REBOOT_AFTER=6 STAGGER=0 CARRIER_DOWN_MIN=3 HEARTBEAT=999 MAX_LOOPS=12 /bin/sh /scripts/nic-link-watchdog.sh' | tee $W/selftest-1.txt
kubectl exec -n kube-system $P -- sh -c 'env NODE_NAME=selftest-03 MODE_OVERRIDE=observe START_ARMED=1 TARGETS="192.0.2.1 192.0.2.2" STATE_DIR=/tmp/st2 KMSG=/dev/null SYSRQ=/dev/null INTERVAL=1 BOUNCE_AFTER=3 REBOOT_AFTER=6 STAGGER=0 CARRIER_DOWN_MIN=3 HEARTBEAT=999 MAX_LOOPS=12 /bin/sh /scripts/nic-link-watchdog.sh' | tee $W/selftest-2.txt
grep -c -i -e "WOULD action=bounce" -e "WOULD action=reboot" $W/selftest-1.txt     # 2
grep -c -i "reboot-blocked reason=carrier-not-down" $W/selftest-2.txt                # 1 (real carrier is 1 -> guard holds)
grep -h -i "action=" $W/selftest-1.txt $W/selftest-2.txt | grep -v -c -i would                                # 0 (every action line is a WOULD)
```

**GATE C (can fail).**
- selftest-1 must show both WOULD lines. A missing line means the ladder logic is broken in the image's busybox sh.
- selftest-2 must show the carrier guard blocking.
- In both files, every `action=` line must be prefixed `WOULD`.

The `kubectl exec` instance is a second process. It does not disturb the running watchdog and writes only /tmp
(an emptyDir) inside the pod.

Check that the alerts loaded:

```bash
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules?type=alert' | python3 -c "import sys,json;n=[r['name'] for g in json.load(sys.stdin)['data']['groups'] for r in g['rules']];print([x for x in n if 'Uplink' in x or 'NicLink' in x])"
```

Expected: `['NodeUplinkCarrierFlap', 'NicLinkWatchdogNotReady', 'NicLinkWatchdogAbsent']`. An empty list means the
rule was not picked up (`project_prometheusrule_silent_ignore`). Fix the label and do not continue.

### 3.3 Create the ASPM patch (local, not committed yet)

`kubernetes/bootstrap/talos/patches/global/machine-sysfs-nic-aspm.yaml`:

```yaml
# PCIe ASPM L1 off on the Intel I226-V uplink NIC (plan nuc14-nic-link-hardening, 2026-12).
# k8s-nuc14-02 lost its uplink twice (12-18, 12-20) with the kernel alive. igc
# already disables L1.2 on I226 at probe ("to avoid packet loss"); this turns
# L1 + L1.1 off too (operator decision, a hypothesis test, not an upstream fix).
# Writing l1_aspm=0 also clears the substates in the kernel; all four keys are
# listed so Talos records each DEFAULT and a hot rollback restores all of them.
# l1_2_aspm is driver-owned and left alone. SLASH-separated keys on purpose
# (see machine-sysfs-power.yaml); PCI 0000:56:00.0 = I226-V on all 3 nodes.
apiVersion: v1alpha1
kind: SysfsConfig
params:
  bus/pci/devices/0000:56:00.0/link/l1_aspm: "0"
  bus/pci/devices/0000:56:00.0/link/l1_1_aspm: "0"
  bus/pci/devices/0000:56:00.0/link/l1_1_pcipm: "0"
  bus/pci/devices/0000:56:00.0/link/l1_2_pcipm: "0"
```

Add it to `talconfig.yaml` right after the power patch. This was dry-tested on a scratch copy; the diff is
`105a106 > - "@./patches/global/machine-sysfs-nic-aspm.yaml"`.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
python3 - <<'EOF'
from pathlib import Path
p = Path("kubernetes/bootstrap/talos/talconfig.yaml"); s = p.read_text()
a = '  - "@./patches/global/machine-sysfs-power.yaml"\n'; assert s.count(a) == 1
p.write_text(s.replace(a, a + '  - "@./patches/global/machine-sysfs-nic-aspm.yaml"\n'))
EOF
T=/Volumes/MacOffload/code/cberg-home-nextgen/kubernetes/bootstrap/talos
(cd $T && talhelper genconfig && talhelper validate talconfig talconfig.yaml && \
  for n in 1 2 3; do talhelper validate nodeconfig clusterconfig/kubernetes-k8s-nuc14-0$n.yaml || exit 1; done) || echo VALIDATE_FAIL
```

`talhelper validate talconfig` prints a talosVersion compatibility WARNING. It was there before this change and is
not a failure. `VALIDATE_FAIL` is.

### 3.4 Apply on nuc14-02 first (hot), then prove the write took

```bash
talosctl -n 192.168.55.12 apply-config --mode=no-reboot --dry-run -f $T/clusterconfig/kubernetes-k8s-nuc14-02.yaml | tee $W/dry-12.txt
```

**GATE (can fail).**
- The diff adds ONLY the four `bus/pci/devices/0000:56:00.0/link/*: "0"` lines in the SysfsConfig document.
- The output says "Applied configuration without a reboot".
- Anything else (drift from another patch, or "reboot"): STOP.

Then apply. Run the same command without `--dry-run`, and keep `--mode=no-reboot`: if Talos ever decided this
change needs a reboot, it refuses instead of rebooting. Then read back:

```bash
for f in l1_aspm l1_1_aspm l1_2_aspm l1_1_pcipm l1_2_pcipm; do printf "%s=" $f; talosctl -n 192.168.55.12 read /sys/bus/pci/devices/0000:56:00.0/link/$f; done
talosctl get kernelparamstatus --nodes 192.168.55.12 | grep pci/devices
talosctl -n 192.168.55.12 read /sys/class/net/enp86s0/carrier_changes
```

**GATE (can fail).**
- All five files read `0`.
- `kernelparamstatus` shows 4 rows with CURRENT 0 and DEFAULT 1. The rows are written even when the hardware
  ignores the write (§1.3), so only the read-back proves the write took; the DEFAULT column is what the rollback
  relies on.
- `carrier_changes` equals the §2.2 baseline. An ASPM control write does not retrain the link, so a changed value
  means the link dropped during the apply.

Failure modes:
- **A file still reads 1:** the write was rejected (BIOS keeps control). Run §5 on nuc14-02, do
  not touch 01/03, and report.
- **A DEFAULT reads 0:** the hot rollback could not restore that key. Record it, and tell the operator that a §5 on
  this node would need a reboot to restore it. That is not a stop: the forward change is still correct.

Soak 10 min. During the soak:
- `kubectl logs -n kube-system <watchdog pod on nuc14-02> --tail=-1 --since=11m | grep -c -i loss-start` must
  print 0;
- positive control, the identical command with `grep -c -i "ok mode="` must print >= 1 (a heartbeat every 10 min).
  A 0 there means the log query sees nothing, so the 0 above proves nothing;
- §2.3 must stay green.

### 3.5 Apply on nuc14-01, then nuc14-03

Same dry-run gate, `--mode=no-reboot` apply, read-back gate and `carrier_changes` gate, each followed by a 5-min
soak. Then commit the patch:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
printf '%s\n' 'feat(talos): PCIe ASPM L1/L1.1 off on the I226-V uplink (SysfsConfig, hot)' '' \
  'Plan nuc14-nic-link-hardening. Applied with talosctl --mode=no-reboot on 02, 01, 03; read back 0.' '' \
  'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' > $W/msg-aspm.txt
git add kubernetes/bootstrap/talos/patches/global/machine-sysfs-nic-aspm.yaml   # NEW file
git commit --only kubernetes/bootstrap/talos/patches/global/machine-sysfs-nic-aspm.yaml kubernetes/bootstrap/talos/talconfig.yaml -F $W/msg-aspm.txt
git log -1 --format=%s; git show --stat HEAD   # 2 files, your subject
git push
```

### 3.6 Activate the watchdog + docs

**Before activating, check (can fail):**
- the observe journal from deploy until now shows no `loss-start` and no `WOULD` line on any node:
  `kubectl logs -n kube-system -l app.kubernetes.io/name=nic-link-watchdog --prefix --tail=-1 --since=2h | grep -c -i -e loss-start -e WOULD`
  must print 0. Gate C ran in separate exec processes, which do not reach the pod log.
- positive control, the identical command with `grep -c -i -e "start mode=" -e armed` must print >= 6 (a `start`
  and an `armed` line per pod). A lower count means the query does not see the logs, so the 0 above proves nothing.

If a line shows up, a false positive happened on a healthy link (or a real flap). Stay in `observe` and report.

Then set the mode. **The default is `bounce`**: link bounce only, no autonomous reboot. OQ-1 is undecided as of
2026-12-20, so the plan never turns rung 2 on by itself.
- Set `active` ONLY if the operator's GO line explicitly says "watchdog active" (accepting the OQ-1 residual).
  Record that line in the execution record.
- Without it, use `bounce`. Turning rung 2 on later is a one-line commit (`mode: active`) once the operator decides.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
python3 - <<'EOF'
from pathlib import Path
p = Path("kubernetes/apps/kube-system/nic-link-watchdog/app/mode-configmap.yaml"); s = p.read_text()
assert s.count("  mode: observe\n") == 1
p.write_text(s.replace("  mode: observe\n", "  mode: bounce\n"))   # "active" ONLY with the operator's explicit GO for OQ-1
EOF
```

In the same commit, add the docs:
- `docs/troubleshooting/node-reboot-observability.md` gets a "Uplink loss with a live kernel" section. It covers:
  - the symptom: switch port down, console "no route to host";
  - the watchdog journal: `/var/lib/nic-link-watchdog/events.log`, `kubectl logs -n kube-system -l app.kubernetes.io/name=nic-link-watchdog --prefix --tail=-1 | grep -i -e loss-start -e action= -e recovered`;
  - that a watchdog reboot shows `action=reboot` in the replayed journal, plus `NodeUnexpectedReboot`;
  - how to pause it.
- `docs/sops/unifi-device-firmware.md`: before any Basement-SW-24-PoE firmware or reboot work, commit
  `mode: paused`, wait about 2 min (kubelet ConfigMap sync), check one pod's next heartbeat shows `mode=paused`, and
  restore the previous mode afterwards.

Commit and push:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
printf '%s\n' 'feat(kube-system): nic-link-watchdog mode bounce + uplink-loss docs' '' \
  'Plan nuc14-nic-link-hardening. Mode bounce (rung 2 off until the operator decides OQ-1).' '' \
  'Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>' > $W/msg-mode.txt   # say "active" instead if the GO said so
git commit --only kubernetes/apps/kube-system/nic-link-watchdog/app/mode-configmap.yaml \
  docs/troubleshooting/node-reboot-observability.md docs/sops/unifi-device-firmware.md -F $W/msg-mode.txt
git log -1 --format=%s; git show --stat HEAD   # 3 files, your subject
git push
```

Wait about 2 min, then check that every pod picked up the new mode:
`kubectl logs -n kube-system -l app.kubernetes.io/name=nic-link-watchdog --prefix --tail=-1 --since=15m | grep -i "ok mode="`.
The heartbeat comes every 10 min, so wait for the next one. Each of the 3 pods must show at least one line with the
new mode (`mode=bounce`, or `mode=active`). A pod with no `ok mode=` line at all is a failed query, not a pass:
re-run it after the next heartbeat.

## 4. Verification

1. ASPM, all 3 nodes:
   - CONTENTS ASSERTION: the link's ASPM L1 state is OFF on the I226-V. Measured with `talosctl read` of the five
     `link/*` files: all `0`, compared with the §2.2 baseline `1 1 0 1 1`. `kernelparamstatus` shows 4
     `sys.bus/pci/devices/0000:56:00.0/link/*` rows with CURRENT `0` and DEFAULT `1`.
   - This fails if the BIOS rejects the write (a file stays 1; the status rows appear either way, §1.3). It also fails if a later Talos
     render drops the patch.
2. No link disturbance from the change. `carrier_changes` per node is unchanged against `$W/aspm-before.txt`, and etcd
   stays 3/3 with no leader change during the applies:
   `talosctl -n 192.168.55.11,192.168.55.12,192.168.55.13 etcd status` before and after.
   - CONTROL: metric `node_network_carrier_changes_total`. The gate reads
     `increase(node_network_carrier_changes_total{device="enp86s0"}[2h])` = 0 on all 3 instances after the window.
     Any value > 0 means a drop during the window: read the watchdog journal.
3. Watchdog alive with the right config:
   - CONTENTS ASSERTION: each node's pod logged `start mode=<active|bounce>` (or a heartbeat `ok mode=...`) with 4
     non-self targets, and `armed`. Gates A, B and C passed: the ladder fires in observe, the carrier guard blocks,
     and `SYSRQ_W` is present.
   - CONTROL: metric `kube_daemonset_status_number_ready`.
     `kube_daemonset_status_number_ready{namespace="kube-system",daemonset="nic-link-watchdog"}` = 3 and equals
     `desiredNumberScheduled`.
4. Logs reach ES (floor, not ceiling). Query `logs-generic-default` filtered on
   `resource.attributes.k8s.namespace.name: kube-system` and `resource.attributes.k8s.container.name: watchdog`, over
   the window since §3.1. The count must be >= 3: one `start` per node at least.
   - A 0 means the pod logs are not shipped. Then the outage replay has no destination. Report it; this is not a
     rollback.
5. Alerts loaded (§3.2 rules query lists all three). No `NicLinkWatchdog*` alert is firing:
   - CONTROL: alertname `NodeUnexpectedReboot`. Not firing for any node during or after the window. This plan
     reboots nothing, so a firing alert means something else happened (stop, investigate).
6. 24 h later:
   - `boot_id` unchanged on all 3 nodes (`talosctl read /proc/sys/kernel/random/boot_id`, compared with a value taken
     at §3.6);
   - `kubectl logs -n kube-system -l app.kubernetes.io/name=nic-link-watchdog --prefix --tail=-1 --since=24h | grep -c -i -e "action=" -e loss-start` = 0, unless a real event happened. If one
     did, record its journal lines; they are the evidence §7 needs.
   - positive control, the identical command with `grep -c -i "ok mode="` must print >= 360 (one heartbeat
     every 10 min per pod is 3 x 144; slack for a pod restart). A lower count means the pods restarted or the query is blind.

## 5. Rollback

**Watchdog (fastest first).**
1. Kill switch. Commit `mode: observe` in `mode-configmap.yaml` and push. Within about 2 min no pod acts any more; it
   keeps logging. Confirm with the heartbeat `ok mode=observe`.
2. Full removal:
   - `git revert <§3.6 commit> <§3.1 commit>` (the docs revert together with the mode). Flux prunes the DaemonSet,
     the ConfigMaps and the PrometheusRule.
   - Confirm `kubectl get ds -n kube-system nic-link-watchdog` returns NotFound, and the §3.2 rules query returns `[]`.
   - Leftover: `/var/lib/nic-link-watchdog/` on each node holds a few KB journal plus maybe a stamp. It is harmless.
     Leave it, or delete it with a later privileged debug pod.

**ASPM, per node, hot.**
1. Remove the `machine-sysfs-nic-aspm.yaml` line from `talconfig.yaml` and delete the patch file (or `git revert` the
   §3.5 commit). Run `talhelper genconfig`.
2. Dry-run. The diff must REMOVE only the four lines and say "without a reboot".
3. Apply. Talos `resetKernelParam` writes the recorded DEFAULT back.
4. Read back: `l1_aspm`, `l1_1_aspm`, `l1_1_pcipm` and `l1_2_pcipm` = 1, `l1_2_aspm` = 0 (driver-owned). The
   `grep pci/devices` on `kernelparamstatus` is empty.
5. If §3.4 recorded a DEFAULT of 0 for a key, that key stays 0 after the hot rollback. The BIOS/driver state comes
   back only with a reboot of that node, and only in a reboot-capable window. That reboot evicts Home Assistant if it
   runs on the node, so it must then carry the `ha-voice-link` gate (`docs/sops/home-assistant-updates.md` Step 9).
   It is not part of this plan.

Break-glass if talhelper or the repo is unavailable: `talosctl -n 192.168.55.1N apply-config --mode=no-reboot -f $W/live-1N.yaml`. This uses the §2.4 `.spec` copy, which was validated there.

## 6. Interference notes

- **Not exclusive.** Both changes are hot, and only the uplink of one node is touched at a time.
- **conflicts_with:** the four Talos plans that render or apply the same machine config, or reboot nodes mid-soak.
  `talos-hardware-watchdog` lists this plan back (3efa76f0a).
- **Logging.** §4.4 reads pod logs in ES. Run this plan after any edot-collector bump in the same slot
  (`edot-collector-0.167.0`), not before it: a collector roll mid-window would read as "logs not shipped".
- **The two plans are complementary.** `talos-hardware-watchdog` covers "kernel dead". This plan covers "kernel
  alive, link dead". If both run, a WDAT reset and a sysrq reboot never compete: a dead kernel runs no watchdog pod.
- **Home Assistant.** No step restarts HA. nuc14-01 runs HA with `hostNetwork`.
  - A future rung-1 bounce on nuc14-01 only happens when its link is already dead.
  - A future rung-2 reboot evicts HA. That recovery is an incident, not a window: run
    `python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before <reboot time>` afterwards. Add
    this to the troubleshooting doc in §3.6.
- **Planned switch work.** UniFi firmware on Basement-SW-24-PoE should set `mode: paused` first. Even without it, a
  switch outage shorter than 30 min triggers only harmless bounces.
- **Talos rolls.** The DaemonSet pod dies and returns with its node. The 24 h stamp is not touched by an orderly
  reboot.
- **cilium-1.20.6 (exclusive) or any CNI change.** Not in the same slot (exclusive already enforces that). A Cilium
  agent roll does not touch ICMP from the host netns, so no conflict is declared beyond that.

## 7. Follow-ups (diagnostic, not window steps)

1. **On the next drop, before power-cycling**, take a PiKVM console snapshot:
   ```bash
   ssh root@192.168.30.154 "curl -s --unix-socket /run/kvmd/ustreamer.sock http://localhost/snapshot -o /tmp/nuc-snap.jpg"
   scp root@192.168.30.154:/tmp/nuc-snap.jpg $W/
   ```
   - Verified 2026-12-20: the PiKVM showed the k8s-nuc14-02 Talos dashboard at 16:04Z (uptime 1d7h, link dead) and
     at 17:47Z (uptime 36m34s, matching the 17:10Z Shelly power cycle). The KVM switch input can still be changed by
     hand, so confirm the hostname in the dashboard header on the first frame.
   - With the watchdog in place, first wait for rung 1 (3 min) or rung 2 (60 min on nuc14-02). After recovery, read
     the replayed journal for `loss-start carrier=X`. This answers whether the NIC still reports carrier: carrier 0
     means a physical layer or PHY problem; carrier 1 means the driver or MAC is wedged.
   - Then also read `talosctl dmesg --nodes 192.168.55.12 | grep -i -e igc -e "link is" -e pcie` BEFORE any reboot.
     The ring buffer is lost on a reboot.
2. **Cable/port swap test** (tells the port or cable apart from the NUC). nuc14-02 is on SW-24 port 22, nuc14-01 on
   port 24.
   - Before you start, check that ports 22, 24 and one free port X have identical port profiles (native VLAN 55):
     `unifictl local device get <SW-24 MAC>`, port_table.
   - Move ONE cable at a time, and wait for the node Ready and etcd 3/3 between moves. Pulling two at once costs etcd
     quorum.
   - Step A, ports only (cables stay with their NUCs): nuc14-02 22 -> X, nuc14-01 24 -> 22, nuc14-02 X -> 24.
   - Step B, a few weeks later if needed: swap the patch cables between the two NUCs the same way.
   - Reading: the drops follow nuc14-02, so the NUC is the suspect. The drops stay on port 22, so the port is. The
     drops follow the cable, so the cable is.
   - Each move is a ~5 s link loss on one node. Set the watchdog `mode: paused` first, or accept that the 3-min rung
     cannot trigger within 5 s anyway.
   - The drops are about 2 days apart, so give each step at least 2 weeks.
3. **EEE.** Talos cannot set it. If ASPM-off does not stop the drops, disable Energy Efficient Ethernet on the SW-24
   ports 22-24 instead, from the UniFi side. That is a separate operator change.
4. **If ASPM-off works** (no drop for 30 days), consider a boot-time `pcie_aspm.policy=performance` instead of the
   per-device sysfs. That needs a reboot, so it is a separate plan.

## Open questions for the operator

- **OQ-1.** If Basement-SW-24-PoE is dead or unpowered for more than 60 min, rung 2 reboots nuc14-03 (at 30 min) and
  nuc14-02 (at 60 min), each once. The cluster is already fully partitioned then, so this changes nothing, but it is
  "two nodes for one shared outage". **Undecided as of 2026-12-20, so the plan ends in mode `bounce` (no autonomous
  reboots).** Options for the operator's GO:
  - accept this residual: the GO line says "watchdog active", and §3.6 sets `active`;
  - keep rung 2 off (mode `bounce`, the default), so a dead link that the bounce does not fix still needs the Shelly;
  - lengthen `STAGGER`.
- **OQ-2.** Rung 2 requires carrier 0. If the real failure keeps carrier 1, rung 2 never fires. Today's evidence (the
  switch port is DOWN) suggests carrier 0, but it is unproven. The journal will tell after the next drop.
