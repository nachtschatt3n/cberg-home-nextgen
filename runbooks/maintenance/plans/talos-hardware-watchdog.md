---
plan_id: talos-hardware-watchdog
component: talos
pr: null                              # no Renovate PR: operator-requested after the 2026-12-18 nuc14-02 hard hang (chat 2026-12-19,
                                      # "yes 1 and 2 ... careful that the reboot is not triggered unintended")
kind: infra
current: "no WatchdogTimerConfig on any node (talosctl get watchdogtimerstatus -> empty, 2026-12-19). /dev/watchdog0 exists on all 3 nodes: identity wdat_wdt (ACPI WDAT), state inactive, timeout 30, min 2, max_timeout 613 s, nowayout 0, bootstatus 0"
target: "global Talos patch patches/global/machine-watchdog.yaml = WatchdogTimerConfig {device: /dev/watchdog0, timeout: 5m}, applied hot (no reboot) to all 3 nodes, one node at a time, after a forced-hang test on ONE drained node proves the WDAT reset actually works"
update_type: refactor
risk: medium                          # apply/remove are hot and reversible; the only intended reboot is the §3.3 hang test on one
                                      # drained node. Risk is the opposite failure: a watchdog that resets when it should not (§1.3).
est_duration_min: 120                 # ESTIMATE: pre-checks 10, render+dry-run 10, arm nuc14-03 5, drain 15, hang test 15 (incl.
                                      # boot), uncordon + Longhorn rebuild wait 20, arm 01 + 02 with 10-min soak each 25, verify 10, slack 10
needs_reboot: true                    # ONE intended reboot (the hang test, nuc14-03 only). The config apply itself is hot.
exclusive: true                       # no other plan in the slot: a second node going down during the hang test = etcd 1/3 lost
                                      # while one member is already down
touches:
  namespaces: [kube-system, storage]
  resources:
    - talos-machineconfig/k8s-nuc14-01   # new WatchdogTimerConfig document (hot)
    - talos-machineconfig/k8s-nuc14-02
    - talos-machineconfig/k8s-nuc14-03   # plus the hang-test reboot
    - file/kubernetes/bootstrap/talos/patches/global/machine-watchdog.yaml   # CREATED by §3.1 (deliberately NOT committed before the window)
    - file/kubernetes/bootstrap/talos/talconfig.yaml                         # one line added to the global patches list
    - pod/node-debugger-k8s-nuc14-03-*   # kube-system, privileged, hang test only (§3.3); deleted in §3.3 step 7
    - file/docs/troubleshooting/node-reboot-observability.md   # §4 docs
    - file/docs/sops/talos-upgrade.md                          # §4 docs
  shared: [node-reboot, etcd, longhorn-storage, control-plane-vip]
depends_on: []
conflicts_with: [talos-linux-1.14.6, talos-power-tuning-ab, etcd-timeouts-5000-500, nuc14-nic-link-hardening]   # all four render + apply the same machine config; never in the same slot
security_ref: null
capability_change: true               # nodes gain self-reset on a hard hang
rollback_class: git-revert            # remove the patch line + hot apply (§5); no data state to restore
post_apply_gates: [ha-voice-link]     # §3.3/§3.4 reboot nuc14-03, which evicts Home Assistant if it runs there (§3.6, §5)
restore_proof: "§5: removing the WatchdogTimerConfig document is hot; Talos closes the device with the magic close 'V' (watchdog_timer.go wdClose) and the driver advertises WDIOF_MAGICCLOSE with nowayout=0, so the timer stops. Proof = /sys/class/watchdog/watchdog0/state back to 'inactive' and watchdogtimerstatus empty."
backup_gate: "before the first apply on each node: talosctl get machineconfig v1alpha1 -o yaml saved to $W/live-<ip>.yaml (non-empty) and the dry-run diff contains ONLY the WatchdogTimerConfig document and says 'Applied configuration without a reboot'"
finding_refs: [F-8a477d41]   # the 2026-12-18 nuc14-02 hard hang this plan answers
review: ready-for-go@2026-12-19   # 2 rounds by plan-reviewer-agent (round 1: 7 blockers fixed; round 2: 1 blocker = pre-check order, fixed mechanically by coordinator)
status: vetted   # HUMAN-GATED: operator GO in chat for §3.3 (forced hang) incl. the etcd-churn call; reboot-capable attended slot
window: null                          # needs a reboot-capable attended slot (sun-attended); scheduler to slot
premises:
  - id: wdat-identity-11
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/identity --nodes 192.168.55.11
    expect_exact: wdat_wdt
  - id: wdat-max-timeout-11
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/max_timeout --nodes 192.168.55.11
    expect_matches: '^(3\d\d|[4-9]\d\d|\d{4,})$'
  - id: wdat-nowayout-11
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/nowayout --nodes 192.168.55.11
    expect_exact: "0"
  - id: wdat-state-11
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/state --nodes 192.168.55.11
    expect_exact: inactive
  - id: wdat-identity-12
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/identity --nodes 192.168.55.12
    expect_exact: wdat_wdt
  - id: wdat-max-timeout-12
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/max_timeout --nodes 192.168.55.12
    expect_matches: '^(3\d\d|[4-9]\d\d|\d{4,})$'
  - id: wdat-nowayout-12
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/nowayout --nodes 192.168.55.12
    expect_exact: "0"
  - id: wdat-state-12
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/state --nodes 192.168.55.12
    expect_exact: inactive
  - id: wdat-identity-13
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/identity --nodes 192.168.55.13
    expect_exact: wdat_wdt
  - id: wdat-max-timeout-13
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/max_timeout --nodes 192.168.55.13
    expect_matches: '^(3\d\d|[4-9]\d\d|\d{4,})$'
  - id: wdat-nowayout-13
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/nowayout --nodes 192.168.55.13
    expect_exact: "0"
  - id: wdat-state-13
    why: "§1.1/§1.3 rest on /dev/watchdog0 being wdat_wdt, timeout 300 within max_timeout, magic close allowed (nowayout 0), and not yet armed."
    run: talosctl read /sys/class/watchdog/watchdog0/state --nodes 192.168.55.13
    expect_exact: inactive
  - id: kexec-disabled
    why: "§1.3: with kexec disabled every reboot is a firmware reboot that re-initialises the timer."
    run: talosctl read /proc/cmdline --nodes 192.168.55.13
    expect_matches: 'sysctl\.kernel\.kexec_load_disabled=1'
  - id: panic-10
    why: "a panic already reboots in 10 s; §3.3 temporarily sets 0 and must restore 10."
    run: talosctl read /proc/sys/kernel/panic --nodes 192.168.55.13
    expect_exact: "10"
sops_refs: [docs/sops/talos-upgrade.md, docs/troubleshooting/node-reboot-observability.md]
generated: "2026-12-19"
---

# Talos hardware watchdog: self-reset a hard-hung node

## 1. Summary & why

On 2026-12-18 21:23Z k8s-nuc14-02 froze solid: every pod stopped in the same second, the plug drew a flat
~16 W, no panic and no kernel error. It stayed dead for ~12 h until a manual Shelly power cycle. A
StatefulSet pod on a NotReady node is never rescheduled on its own, so Prometheus + Alertmanager stayed
down the whole time. A hardware watchdog turns "dead until a human notices" into "back in ~6 min".

### 1.1 How it works

- Talos machined opens `/dev/watchdog0`, sets the timeout and pets it every `timeout/3` (100 s at 5m).
- If machined or the kernel stops running, the countdown expires in the firmware's WDAT timer, and the
  firmware resets the board. That is the same as a power cycle.
- On these nodes the timer is driven by the ACPI WDAT driver (`wdat_wdt`). The reset action is programmed
  by firmware (`SET_REBOOT` at probe). Whether it really resets this NUC on a frozen kernel is **not
  proven by any source**, so §3.3 tests it before we rely on it.

### 1.2 What it does NOT cover

- A GPU-only hang where the kernel and machined still run: the node stays "alive", nothing resets.
- A hang before machined loads its config during boot: the timer is not armed yet.
- A hung shutdown after Talos has already disarmed the watchdog.

### 1.3 Unintended-reset analysis (operator requirement)

| Path | Could it reset unintentionally? | Why not / guard |
|---|---|---|
| Normal load spikes, CPU at 100 %, I/O stall | Only if machined cannot run for **5 full minutes** | Timeout 5m, pet every 100 s. A node that cannot schedule machined for 5 min is effectively dead. Never shorter than 5m. |
| `talosctl reboot`, `shutdown`, upgrade | No | The Talos controller sends the magic close on context end (source: `watchdog_timer.go`). The kernel driver sets `watchdog_stop_on_reboot`. kexec is disabled (`kexec_load_disabled=1`), so the firmware re-initialises the timer on every boot. **Tested in §3.4** with one controlled reboot. |
| First boot of an upgraded Talos image | Only if that boot hangs (kernel/machined dead) > 5 min after config load | **No automatic A/B rollback** (source: revertBootloader runs only on a machined fatal error, not after a reset). A watchdog reset reboots the SAME new image, so a broken image that hangs every boot gives a reset loop about every 6 min. Recovery: PiKVM, pick the previous slot in the GRUB menu, or `talosctl rollback` once the API answers. Without the watchdog the same image would simply stay hung, so this is no worse, but it is visible as repeated reboots. |
| Removing or changing the config | No | Magic close, `nowayout=0` (read in §2.1); verified in §5. |
| Applying the config | No | Hot apply. The dry-run must print "without a reboot", otherwise STOP. |
| BIOS setup / PiKVM console work | No | The firmware owns the timer at POST. Talos is not running. |
| Firmware WDAT countdown runs faster than the declared 300 s (scaling bug) | **Yes: the one real unintended-reset path.** sysfs `timeout` is the software value, and `timeleft` does not exist on these nodes, so the hardware rate cannot be read. | §3.3 step 4 has a LOWER bound: the reset must come at T0 + 200 s or later. Earlier = FAIL "hardware countdown shorter than configured": run §5 on nuc14-03 and do not arm the others. The boot_id soaks in §3.2/§3.5 catch a countdown under the 100 s pet interval. |
| Two nodes at once | Only with two independent hangs | No shared trigger. Rollout is one node at a time with a soak, so a bad interaction shows on one node first. |
| Patch committed early and picked up by another plan's genconfig | Yes, if the patch were committed before this window | The patch file is **created in §3.1, not before**. `conflicts_with` keeps the Talos roll and power A/B out of the slot. |

## 2. Pre-checks (read-only)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen; eval "$(mise env -s zsh)"
W=/private/tmp/claude-501/wd-YYYYMMDD; mkdir -p $W   # pin the date LITERALLY at GO (survives midnight + separate bash calls)
T=/Volumes/MacOffload/code/cberg-home-nextgen/kubernetes/bootstrap/talos
# Set W and T at the top of EVERY bash call: shell state does not persist between the agent's calls.
```

1. Read the watchdog device on every node. Required: identity `wdat_wdt`, `max_timeout` >= 300, `nowayout` 0, `state` inactive.
   ```bash
   for n in 11 12 13; do for f in identity max_timeout nowayout state; do printf "%s.%s=" $n $f;
     talosctl -n 192.168.55.$n read /sys/class/watchdog/watchdog0/$f | tr -d '\n'; echo; done; done
   ```
2. Read `/proc/cmdline`: it must contain `kexec_load_disabled=1`. Read `kernel.panic`: it must be 10.
3. Cluster health:
   - `kubectl get nodes`: 3 Ready.
   - `talosctl -n 192.168.55.11 etcd members`: 3 members (members is cluster-wide; status is per node, see 5).
   - `talosctl -n 192.168.55.11,192.168.55.12,192.168.55.13 etcd status`: 3 rows, no errors.
   - `kubectl -n storage get volumes.longhorn.io`: no volume `degraded` or `faulted`.
   - Any of these fails: STOP.
4. Back up each node's config: `talosctl -n 192.168.55.1N get machineconfig v1alpha1 -o yaml > $W/live-1N.yaml`. Each file must be non-empty.
5. VIP and etcd churn:
   - `talosctl get addresses --nodes 192.168.55.13 | grep 192.168.55.10/`: if nuc14-03 holds the control-plane VIP, the
     §3.3 crash forces a VIP failover; expect API errors for up to ~1 min after T0.
   - etcd: `talosctl -n 192.168.55.11,192.168.55.12,192.168.55.13 etcd status`; all 3 healthy. Leader churn was 41/24 h on
     2026-12-19 (F-27a3f024). The operator judges at GO whether a deliberate member crash is acceptable at that churn.
   - Shelly fallback: `curl http://192.168.33.51/rpc/Switch.GetStatus?id=0` answers, `apower` ~ NUC draw.
   - PiKVM input IN4 = nuc14-03 was observed in chat 2026-12-19 only; confirm with one snapshot before §3.3.
   - If home-assistant runs on nuc14-03 at drain time, add the ha-voice-link post-apply gate.
6. Make sure nothing else is running: `git log origin/main -1`, no other Talos plan active, no headless window running.

## 3. Steps

### 3.1 Create the patch (local only, not committed yet)

`kubernetes/bootstrap/talos/patches/global/machine-watchdog.yaml`:

```yaml
# Hardware watchdog (plan talos-hardware-watchdog, 2026-12). machined pets
# /dev/watchdog0 (wdat_wdt) every timeout/3; if the node hard-hangs for 5 min
# the firmware resets it. Hot apply/remove (magic close). Do NOT shorten below
# 5m: see the unintended-reset table in the plan.
apiVersion: v1alpha1
kind: WatchdogTimerConfig
device: /dev/watchdog0
timeout: 5m
```

Add `- "@./patches/global/machine-watchdog.yaml"` to the global `patches:` list in `talconfig.yaml`. Then:

```bash
T=/Volumes/MacOffload/code/cberg-home-nextgen/kubernetes/bootstrap/talos
(cd $T && talhelper genconfig && talhelper validate talconfig talconfig.yaml && \
  for n in 1 2 3; do talhelper validate nodeconfig clusterconfig/kubernetes-k8s-nuc14-0$n.yaml || exit 1; done) || echo VALIDATE_FAIL
# `talhelper validate clusterconfig/` only prints usage and exits 0; never use it as a gate.
# Use absolute paths from here on ($T); cwd and $W do not persist between the agent's bash calls,
# so set W=/private/tmp/claude-501/wd-<date> as a fixed path in §2.
```

### 3.2 Arm nuc14-03 first (hot)

```bash
talosctl read /proc/sys/kernel/random/boot_id --nodes 192.168.55.13 > $W/bootid-13   # baseline for the soak
talosctl -n 192.168.55.13 apply-config --dry-run -f $T/clusterconfig/kubernetes-k8s-nuc14-03.yaml | tee $W/dry-13.txt
```

**GATE:** the diff adds only the `WatchdogTimerConfig` document and says "Applied configuration without a
reboot". Anything else (for example, drift from an unrelated patch): STOP and report.

Then drop `--dry-run` and verify:

```bash
talosctl -n 192.168.55.13 get watchdogtimerstatus       # DEVICE /dev/watchdog0 TIMEOUT 5m0s
talosctl -n 192.168.55.13 read /sys/class/watchdog/watchdog0/state    # active
talosctl -n 192.168.55.13 read /sys/class/watchdog/watchdog0/timeout  # 300
```

Wait 10 min, then run the step-2.3 checks again. **GATE (can fail):**
`talosctl read /proc/sys/kernel/random/boot_id --nodes 192.168.55.13 | diff - $W/bootid-13` must print nothing.
A changed boot_id = an unintended reset: run §5 on this node and STOP.

### 3.3 Forced-hang test on nuc14-03 (the one intended reset)

The operator says GO for this sub-step in chat. If they decline, skip it and record "reset path
unproven".

1. Drain the node:
   ```bash
   kubectl cordon k8s-nuc14-03
   kubectl drain k8s-nuc14-03 --ignore-daemonsets --delete-emptydir-data --timeout=15m
   ```
   Longhorn `node-drain-policy` is `always-allow`. Wait until every Longhorn volume is `healthy`, or
   `degraded` only because of its nuc14-03 replica, and not `faulted`. Check etcd 3/3 again.
2. Point the PiKVM at nuc14-03:
   ```bash
   ssh root@192.168.30.154 "printf 'EZS OUT1 VS IN4\n' > /dev/ttyUSB0"   # twice
   ```
   Take a ustreamer snapshot before the test and once a minute during it.
3a. Mutation-free pre-check, in its own debug pod, BEFORE anything is written:
   ```bash
   kubectl debug node/k8s-nuc14-03 -n kube-system --profile=sysadmin -it --image=busybox:1.37 -- \
     sh -c 'test -w /proc/sys/kernel/panic && test -w /proc/sysrq-trigger && echo WRITABLE'
   ```
   No `WRITABLE`: STOP before touching anything.
3b. Freeze the kernel without a reboot. `kernel.panic=0` means the kernel halts forever after the panic,
   so only the watchdog can bring the node back. This must run at least 15 min before §3.4 is checked;
   see the `changes()` window there.
   ```bash
   kubectl debug node/k8s-nuc14-03 -n kube-system --profile=sysadmin -it --image=busybox:1.37 -- \
     sh -c 'cat /proc/sys/kernel/panic; echo 0 > /proc/sys/kernel/panic && cat /proc/sys/kernel/panic && sync && echo c > /proc/sysrq-trigger; echo 10 > /proc/sys/kernel/panic; cat /proc/sys/kernel/panic'
   ```
   - The tail after `;` runs only if the crash did NOT happen, and puts `kernel.panic` back to 10.
   - `kernel.panic` and `sysrq-trigger` are not namespaced. In the privileged (sysadmin) debug pod, `/proc`
     is writable, so both writes hit the host kernel.
   - The pod must print `10` and then `0` before the crash. If it prints anything else, or a write is
     refused, STOP: do not improvise another hang method.
   - `/proc/sysrq-trigger` works whatever `kernel.sysrq` is set to.
   - Note the time T0 and save it for the voice-link gate (§3.4b): `date -u +%Y-%m-%dT%H:%M:%SZ > $W/t0-utc` (run the moment the crash is triggered).
4. Expected (PASS window, from ping/ustreamer timestamps to the first POST frame):
   - ping stops at T0;
   - the reset comes **no earlier than T0 + 200 s and no later than T0 + 300 s** (+ a few s). The last pet was 0-100 s
     before T0. **Earlier than 200 s = FAIL** "hardware countdown shorter than configured": §5 on nuc14-03, do not arm 01/02;
   - the node is Ready about 1 min later.
5. **Fallback if the node is still down at T0 + 8 min:**
   - power-cycle it via its Shelly plug:
     ```bash
     curl "http://192.168.33.51/rpc/Switch.Set?id=0&on=false&toggle_after=15"
     ```
   - verdict: **WDAT reset does NOT work on this hardware**;
   - go to §5 and remove the config from nuc14-03;
   - do not arm the other nodes, and report. A watchdog that does not reset is worse than none, because
     it gives a false sense of cover.
6. After boot:
   - `kernel.panic` is back to 10 (Talos re-applies sysctls on boot);
   - `watchdogtimerstatus` shows 5m again;
   - read `bootstatus` and note the value (some firmwares report `WDIOF_CARDRESET`=32);
   - Prometheus `node_boot_time_seconds` jumped;
   - `NodeUnexpectedReboot` (node-hardware-alerts.yaml) fired (expected, it proves detection).
7. Delete the debug pods: `kubectl -n kube-system get pods -o name | grep node-debugger-k8s-nuc14-03 | xargs -r kubectl -n kube-system delete`.
   `kubectl uncordon k8s-nuc14-03`. Wait until Longhorn has no `degraded` volume, up to 20 min. Check etcd 3/3.

### 3.4 Controlled reboot with the watchdog armed (proves "no unintended reset on reboot")

Run `talosctl -n 192.168.55.13 reboot`.

Pass: the node is Ready within its usual time (about 2 min). Then record the new boot_id into `$W/bootid-13` and
**soak 10 min**: the boot_id must be unchanged, and `changes(node_boot_time_seconds{instance=~"192.168.55.13.*"}[15m])`
must read 1, not 2. Query:
`kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=changes(node_boot_time_seconds%7Binstance%3D~%22192.168.55.13.*%22%7D%5B15m%5D)'`.
Start this check at least 15 min after the §3.3 Ready, otherwise it reads 2 (fail-closed false FAIL). A timer left running across the reboot would fire within 5 min after shutdown; an early check
cannot see that. Skip this if §3.3 ran in the same hour and
the operator wants a shorter window. §3.3's reboot already covers the boot side, but not the
controlled-shutdown side. Recommended: do not skip.

### 3.4b Voice link (mandatory after the §3.3/§3.4 reboots, `docs/sops/home-assistant-updates.md` voice-link step)

The two nuc14-03 reboots evict the Home Assistant pod if it runs there (and can reschedule it even if not).
Run the gate once, after the §3.4 soak, with `--not-before` = the §3.3 T0:

```bash
W=/private/tmp/claude-501/talos-watchdog-2027   # same W as the rest of the run; set literally at the top of each bash call
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before "$(cat $W/t0-utc)" --record "$W/voice.json"; echo "rc=$?"
```

exit 0 (PASS/REPAIRED) -> §3.5. exit 1 (a satellite still without link) -> stop, §5, then the after-rollback gate there.
exit 2 (UNKNOWN) -> the owner is already notified; no rollback on an unknown. Never restart HA core as a repair.
Record the gate's last line (`HA-VOICE-LINK: ...`) in the execution record.

### 3.5 Arm nuc14-01, then nuc14-02 (hot, no reboot)

For each node, in that order:
- record the boot_id baseline (`$W/bootid-1N`), as in §3.2;
- dry-run with the same gate as §3.2;
- apply;
- verify `state` active and timeout 300;
- soak 10 min: the boot_id diff must be empty and step 2.3 still green.

Then commit:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git commit --only kubernetes/bootstrap/talos/patches/global/machine-watchdog.yaml kubernetes/bootstrap/talos/talconfig.yaml -F msg.txt
git show --stat HEAD
git push
```

## 4. Verification

- All 3 nodes:
  - `talosctl get watchdogtimerstatus` = `/dev/watchdog0 5m0s`;
  - sysfs `state` active, `timeout` 300;
  - `talosctl get machineconfig` contains the document.
- Nodes Ready, etcd 3/3, Longhorn healthy.
- 24 h later, `talosctl read /proc/sys/kernel/random/boot_id` on each node equals the `$W/bootid-1N` taken after arming
  (nuc14-03: the one taken after §3.4). `changes(node_boot_time_seconds[24h])` = 0 for 01/02 and only the
  §3.3/§3.4 boots for 03.
- Record: §3.3 proved the reset after a panic halt, not after a SoC/PCH-level freeze like 12-18.
- §3.3 result recorded: time from T0 to reset, `bootstatus`.
- Docs (same change set):
  - `docs/troubleshooting/node-reboot-observability.md` gets a "Hardware watchdog" section: what a
    watchdog reset looks like (abrupt cutoff and reboot ~5 min after the last pod log, no shutdown
    sequence, `bootstatus`), and how to disable it;
  - `docs/sops/talos-upgrade.md` notes that upgrades are unaffected (magic close, no kexec).

## 5. Rollback

Per node, hot:
1. Remove the `@./patches/global/machine-watchdog.yaml` line, run `talhelper genconfig`, then dry-run.
   The diff must remove only the WatchdogTimerConfig document.
2. Apply.
3. Verify `state` is `inactive` and `watchdogtimerstatus` is empty.

If a rollback follows a reboot in this window (§3.3/§3.4), run the voice-link gate in its rollback form once the
node is back:

```bash
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$(cat $W/t0-utc)" --record "$W/voice-rollback.json"; echo "rc=$?"
```

If talhelper or the repo is unavailable, use break-glass: `talosctl apply-config -f $W/live-1N.yaml`
(the §2.4 copy).

## 6. Interference notes

- **Exclusive:** one node is down for ~6-10 min in §3.3. A second outage (another plan, a Talos roll)
  would cost etcd quorum.
- **Talos roll plans:** once this is committed, every later `talhelper genconfig` includes the watchdog,
  which is intended. A Talos upgrade disarms and re-arms it through the normal reboot path; §1.3 covers this.
- **GPU CI on nuc14-02:** the freeze trigger suspect. No change here. Proposal 4 (GPU job limits) stays separate.
- **Plan alerting-deadman-and-am-ha:** independent. Together they cover "node hangs" (this plan: auto-recovery)
  and "alerting path silent" (that plan: someone gets told).
