---
plan_id: talos-rps-udev-cleanup
component: talos
pr: null                              # no Renovate PR: sweep finding F-0bd64736; operator asked for a plan in chat 2026-12-21
kind: infra
current: "patches/global/machine-network-rps.yaml carries two udev RUN+=\"/bin/sh -c ...\" rules (rps_cpus 3ffff, rps_flow_cnt 4096). They are in the LIVE machine config on all 3 nodes (HEAD render dry-run = 'No changes', 2026-12-21; 2026-12-24: content equal on all 3, document order differs on 01) but NEVER run: Talos has no /bin/sh. Live rps_cpus 00000 and rps_flow_cnt 0 on rx-0..3 of enp86s0 on all 3 nodes; rps_sock_flow_entries 0"
target: "machine-network-rps.yaml deleted + its talconfig.yaml line removed, hot-applied (--mode=no-reboot) to all 3 nodes. Kernel RPS state UNCHANGED (stays 00000/0). docs/sops/talos-upgrade.md stops claiming 3ffff. RPS stays off; enabling it is a separate, operator-decided plan (§7)"
update_type: refactor
risk: low                             # the diff removes two rules that never executed; no kernel value, no service, no pod changes.
                                      # Dry-run on all 3 nodes 2026-12-21: diff = exactly those 2 lines, 'Applied configuration without a reboot'
est_duration_min: 80                  # pre-checks 10, render + 3 dry-runs 5, §3.6 trigger demo 5, per node apply + gates <=15 x 3 (natural
                                      # pod/veth add measured 30-60 s on nuc14-02; §3.6 fallback after 10 min), docs + commit + push 10, slack 5
needs_reboot: false                   # dry-run says 'Applied configuration without a reboot' on all 3; the apply uses --mode=no-reboot so
                                      # a render that would need a reboot is REFUSED instead of rebooting
touches:
  namespaces: [kube-system]           # only the optional §3.6 fallback debug pod (node-debugger-*), deleted in the same step
  resources:
    - talos-machineconfig/k8s-nuc14-01  # machine.udev.rules: 2 lines removed (hot)
    - talos-machineconfig/k8s-nuc14-02
    - talos-machineconfig/k8s-nuc14-03
    - file/kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml   # DELETED
    - file/kubernetes/bootstrap/talos/talconfig.yaml                            # one global patch line removed
    - file/docs/sops/talos-upgrade.md                                          # RPS row, Step 4 note, Test 6 (x2), version header
  shared: [talos-machineconfig, talos, node-network]   # apply-config on all 3 control-plane nodes; udevd rule reload
depends_on: []                        # the NIC-link hardening plan (nuc14-nic-link-hardening) was EXECUTED 2026-12-20 and its file
                                      # retired, so it cannot be named here (DEAD-REF). Its 24 h check is gated by premises
                                      # nic-watchdog-no-loss, carrier-changes-*, aspm-still-off-02 and pre-check 2.1 instead.
conflicts_with:
  - talos-linux-1.14.6                # same objects: talconfig.yaml + all 3 machine configs; it rolls nodes (reboot = udev coldplug)
  - talos-hardware-watchdog           # same objects: talconfig.yaml patch list + all 3 machine configs; its hang test reboots nuc14-03
  - talos-power-tuning-ab             # same objects: its A0 rollback is rendered from HEAD; this plan changes HEAD's render
  - etcd-timeouts-5000-500            # same objects: apply-config on all 3 machine configs
  - cilium-1.20.6                     # its own frontmatter treats an all-node Talos machine-config apply as a conflict (talos-power-
                                      # tuning-ab entry); §4.2 here needs a stable veth/lxc add path while it reads udevd. Cilium is exclusive anyway.
exclusive: false
security_ref: null                    # no security driver
capability_change: false              # FACT: removes rules that never ran; live rps_cpus/rps_flow_cnt stay 00000/0 (asserted in §4.1)
rollback_class: git-revert            # nothing forward-only: re-apply the HEAD render (before commit) or git revert + render + apply (after)
restore_proof: "§2.4: cfgcmp.py compares the HEAD render ($W/head) with the live config of every node by content (document order ignored) and prints removed_binsh=0 other=0, proven before the first forward apply."
finding_refs: [F-0bd64736]
premises:
  - id: live-rule-present-11
    why: "`get machineconfig -o yaml` prints the config twice (two resources), and only the first of the two rules names rps_cpus, so 2 = the rules are still live (measured 2026-12-21); 0 = already applied (retire the plan); other = drift, re-render and re-read the diff."
    run: talosctl get machineconfig --nodes=192.168.55.11 -o yaml | grep -c rps_cpus
    expect_exact: "2"
  - id: live-rule-present-12
    why: "As live-rule-present-11, for k8s-nuc14-02."
    run: talosctl get machineconfig --nodes=192.168.55.12 -o yaml | grep -c rps_cpus
    expect_exact: "2"
  - id: live-rule-present-13
    why: "As live-rule-present-11, for k8s-nuc14-03."
    run: talosctl get machineconfig --nodes=192.168.55.13 -o yaml | grep -c rps_cpus
    expect_exact: "2"
  - id: rps-off-11
    why: "§1 rests on RPS being OFF today (the rules never ran), so removing them changes no kernel value. Any other value = something else wrote rps_cpus: stop and find it."
    run: talosctl read /sys/class/net/enp86s0/queues/rx-0/rps_cpus --nodes 192.168.55.11
    expect_exact: "00000"
  - id: rps-off-12
    why: "As rps-off-11, for k8s-nuc14-02."
    run: talosctl read /sys/class/net/enp86s0/queues/rx-0/rps_cpus --nodes 192.168.55.12
    expect_exact: "00000"
  - id: rps-off-13
    why: "As rps-off-11, for k8s-nuc14-03."
    run: talosctl read /sys/class/net/enp86s0/queues/rx-0/rps_cpus --nodes 192.168.55.13
    expect_exact: "00000"
  - id: repo-patch-present
    why: "Step 3.2 deletes this file; it must still hold the two /bin/sh rules (2026-12-21)."
    run: grep -c "bin/sh -c" kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml
    expect_exact: "2"
  - id: repo-talconfig-line
    why: "Step 3.2 removes exactly this one line from the global patch list."
    run: grep -c machine-network-rps.yaml kubernetes/bootstrap/talos/talconfig.yaml
    expect_exact: "1"
  - id: talos-dir-clean
    why: "The render must come from HEAD, and the final git commit --only must not carry foreign hunks."
    run: "git status --porcelain kubernetes/bootstrap/talos docs/sops/talos-upgrade.md | wc -l | tr -d ' '"
    expect_exact: "0"
  - id: nodes-on-talos-1.14.1
    why: "The no-reboot dry-run was measured on v1.14.1. After a node roll (talos-linux-1.14.6) the render changes; re-run §2.4 and re-read the diff."
    run: kubectl get nodes -o jsonpath='{.items[*].status.nodeInfo.osImage}'
    expect_exact: "Talos (v1.14.1) Talos (v1.14.1) Talos (v1.14.1)"
  - id: nic-watchdog-no-loss
    why: "Operator brief 2026-12-21: do not land before the NIC-link hardening 24 h check passes. 0 = the nic-link-watchdog journal (replayed at pod start) records no uplink loss and no action since the hardening went live. Non-zero = a link event happened: the operator decides whether this cleanup still goes ahead (it does not touch NIC state, §6)."
    run: kubectl logs -n kube-system -l app.kubernetes.io/name=nic-link-watchdog --prefix --tail=-1 | grep -c -i -e loss-start -e action=
    expect_exact: "0"
  - id: carrier-changes-11
    why: "Baseline recorded at the ASPM apply 2026-12-20 and re-read 2026-12-21 13:19Z: 8. A higher value = the uplink flapped since the hardening."
    run: talosctl read /sys/class/net/enp86s0/carrier_changes --nodes 192.168.55.11
    expect_exact: "8"
  - id: carrier-changes-12
    why: "As carrier-changes-11; k8s-nuc14-02 baseline 2 (booted 2026-12-20 after the power cycle)."
    run: talosctl read /sys/class/net/enp86s0/carrier_changes --nodes 192.168.55.12
    expect_exact: "2"
  - id: carrier-changes-13
    why: "As carrier-changes-11; k8s-nuc14-03 baseline 8."
    run: talosctl read /sys/class/net/enp86s0/carrier_changes --nodes 192.168.55.13
    expect_exact: "8"
  - id: aspm-still-off-02
    why: "The NIC hardening (ASPM L1 off on the I226-V) must still be in force on the node that dropped; this plan's render keeps it (its key is outside the diff)."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/link/l1_aspm --nodes 192.168.55.12
    expect_exact: "0"
  - id: aspm-still-off-01
    why: "As aspm-still-off-02, for k8s-nuc14-01 (the hardening was applied to all 3 nodes)."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/link/l1_aspm --nodes 192.168.55.11
    expect_exact: "0"
  - id: aspm-still-off-03
    why: "As aspm-still-off-02, for k8s-nuc14-03."
    run: talosctl read /sys/bus/pci/devices/0000:56:00.0/link/l1_aspm --nodes 192.168.55.13
    expect_exact: "0"
  - id: nic-24h-check-elapsed
    why: "Operator brief: not before the NIC-link hardening 24 h check (2026-12-21 23:53 CET = 1797893580 = 2026-12-21T22:53Z). The inner srand() seeds with the current epoch, and the outer srand() returns that seed (one expression, because the runner refuses ';'). Prints 1 once that instant has passed and 0 before it (measured 0 at 1797860306; a past threshold of 1766000000 printed 1, BSD awk on the Mac)."
    run: "awk 'BEGIN{print int(srand(srand())/1797893580)}'"
    expect_exact: "1"
  - id: nic-watchdog-heartbeats
    why: "Positive control for nic-watchdog-no-loss: a 0 there means nothing if the journal is empty or the selector matches no pods. Heartbeat 'ok mode=' every 10 min per pod, summed over the 3 pods: 276 at 2026-12-21 14:28Z, about 430 expected by 22:53Z (18/h); >= 390 leaves slack for pod restarts that replay the journal. Fails by design before about 21:00Z on 2026-12-21 (279 at 13:3xZ re-read), so it doubles as a second time gate."
    run: kubectl logs -n kube-system -l app.kubernetes.io/name=nic-link-watchdog --prefix --tail=-1 | grep -c -i "ok mode="
    expect_matches: '^(39\d|[4-9]\d\d|\d{4,})$'
  - id: boot-id-11
    why: "No reboot since the plan was measured (2026-12-21). A reboot resets carrier_changes, which would let carrier-changes-11 pass while hiding a link event, and it re-runs udev coldplug."
    run: talosctl read /proc/sys/kernel/random/boot_id --nodes 192.168.55.11
    expect_exact: "73fe2454-6c52-4325-a5ad-1ad1847b3d03"
  - id: boot-id-12
    why: "As boot-id-11, for k8s-nuc14-02 (booted 2026-12-20 after the power cycle)."
    run: talosctl read /proc/sys/kernel/random/boot_id --nodes 192.168.55.12
    expect_exact: "58759e37-4623-4a95-a1d7-6d42fcdfbd1a"
  - id: boot-id-13
    why: "As boot-id-11, for k8s-nuc14-03."
    run: talosctl read /proc/sys/kernel/random/boot_id --nodes 192.168.55.13
    expect_exact: "4bb61a14-989a-4042-a073-8d7763c962d6"
status: vetted
review: ready-for-go@2026-12-24   # plan-reviewer: 2 blocking, applied and re-checked; 22/22 premises PASS
window: "sun-attended:2027-01-17"   # see §6
sops_refs:
  - docs/sops/talos-upgrade.md
  - docs/troubleshooting/node-reboot-observability.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-21"
---

# Talos RPS udev rules: remove the dead rules, keep RPS off

## 1. Summary & why held

**What is wrong (F-0bd64736).** `kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml`
holds two udev rules of the form `RUN+="/bin/sh -c 'for i in .../rps_cpus; do echo 3ffff > $i; done'"`.
Talos ships no `/bin/sh`, so udevd matches the rule for every net add/change and then fails
(`talosctl logs udevd`: `Failed to find and pin callout binary "/bin/sh"`). The same flaw broke the
earlier iGPU rule, fixed with an `ATTR{}` assignment in `e5b8d296b`. `docs/sops/talos-upgrade.md`
says RPS is on with mask `3ffff`, and Test 6 expects `3ffff`. Both are false and have been since the
rules were written.

**Measured live 2026-12-21 (read-only):**

| Fact | 01 | 02 | 03 |
|---|---|---|---|
| `enp86s0` driver / PCI | igc / 0000:56:00.0 | same | same |
| RX queues | rx-0..3 | rx-0..3 | rx-0..3 |
| `rps_cpus` rx-0..3 | 00000 x4 | 00000 x4 | 00000 x4 |
| `rps_flow_cnt` rx-0..3 | 0 x4 | 0 x4 | 0 x4 |
| `net.core.rps_sock_flow_entries` | 0 | 0 | 0 |
| RSS IRQ pinning TxRx-0/1/2/3 | cpu17/0/1/2 | cpu17/0/1/2 | cpu17/0/1/2 |
| softnet `dropped`, all CPUs | 0 | 0 | 0 |
| softnet `time_squeeze`, sum of all CPUs | ~270 over 39 d | 15 over 20 h | ~355 over 39 d |
| udevd ring buffer lines that are this failure | 7915 / 7949 | 7847 / 7946 | 7839 / 7873 |
| HEAD render vs live (dry-run, 2026-12-21; 2026-12-24: content equal, document order differs on 01) | No changes | No changes | No changes |

**Why removing the rules beats making them work.** The finding offers two fixes: rewrite the rule
without a shell, or drop it. This plan takes the drop and keeps RPS **off**, for these reasons:

1. **Removing them changes nothing at runtime.** RPS has never been on in this cluster, so the
   2.5 GbE uplinks have always run on 4-queue RSS alone. Deleting rules that never ran changes no
   kernel value. That is why `capability_change: false` and `risk: low` are honest here.
2. **The measurements show no need for RPS.** Softnet drops are 0 on every CPU of every node, and
   `time_squeeze` is a few hundred events over 39 days. RSS already spreads the receive path over
   four CPUs.
3. **The planned mask works against the operator's standing preference** (stability over
   performance, power caps PL1 35 W / PL2 55 W). `3ffff` would steer packet processing onto all 18
   CPUs, including the two 2.5 GHz LP-E cores (cpu16/17). It would also add cross-CPU IPIs on nodes
   that are deliberately power-capped.
4. **The original design was incomplete anyway.** `rps_flow_cnt` (RFS) does nothing while
   `net.core.rps_sock_flow_entries` is 0, and no sysctl patch sets it.
5. **Enabling RPS now would confound the NIC-link experiment.** A software-side change to the receive
   path of the I226-V, landing while the ASPM hypothesis test for the nuc14-02 link drops is still
   running, makes any later link event harder to attribute. Removing the rules does not touch the NIC.
6. **Side benefit: it ends the log flood.** About 99 % of each node's udevd ring buffer is this failure,
   8 lines per pod start (`tmp*` and then `lxc*` veth). That buries any real udevd error, such as the
   iGPU rule's.

**Why held (why it is a plan and not a quick fix).** It is a Talos machine-config apply on all 3
control-plane nodes, done with `talosctl` outside Flux. The operator also asked that it not land
before the NIC-link hardening's 24 h check (2026-12-21 23:53 CET) passes. Premises
`nic-watchdog-no-loss`, `carrier-changes-*` and `aspm-still-off-02` enforce that at run time.

**If the operator wants RPS ON instead**, that is a different change: a behaviour change, a mask
decision and a measurement. See §7. It needs a plan amendment and a re-review, not an edit at
execution time.

## 2. Pre-checks

Run from the repo root on the Mac mini, in ONE zsh shell:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
eval "$(mise env -s zsh)"; export _MISE_ACTIVATED=1
export TALOSCONFIG=$PWD/kubernetes/bootstrap/talos/clusterconfig/talosconfig
W=$(mktemp -d /tmp/talos-rps-udev-cleanup.XXXX); echo "W=$W"
```

**2.1 The NIC-link 24 h check passed.** Confirm that the 2026-12-21 23:53 CET verification of the
NIC-link hardening reported PASS: the operator chat or its home-operation issue holds the record. If
no record exists, run the check yourself:

```bash
[ "$(date -u +%s)" -ge 1797893580 ] || exit 1   # not before 2026-12-21T22:53Z (24 h after the ASPM apply)
.venv/bin/python3 runbooks/plan-premises.py talos-rps-udev-cleanup --require-premises   # all PASS, no REFUSED
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:9090/api/v1/query --data-urlencode 'query=max_over_time(ALERTS{alertname="NodeUplinkCarrierFlap"}[36h])' \
  | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print('FLAP_FIRED' if r else 'FLAP_NEVER_FIRED')"   # INFORMATIONAL
kill $PF 2>/dev/null
```

PASS: the time check does not exit and every premise passes. The hard gates are the exact
`carrier-changes-*` values (pinned to the current boot by `boot-id-*`), `nic-watchdog-no-loss` with
its positive control `nic-watchdog-heartbeats`, and `aspm-still-off-*`. The `FLAP_*` line is
INFORMATIONAL only. The alert needs a node up for more than 35 min and a successful scrape, so an
empty result is weak evidence. Record it in the execution record, but do not gate on it. Any premise
FAIL means a link event happened or the instrument is blind: STOP and ask the operator. This cleanup does not touch the NIC, but the brief makes the
24 h check a hard precondition.

**2.2 Cluster healthy.** All 3 nodes Ready, etcd 3/3, no Flux reconcile in flight:

```bash
kubectl get nodes --no-headers | awk '{print $1,$2}'            # 3 x Ready
talosctl etcd status --nodes 192.168.55.11,192.168.55.12,192.168.55.13   # 3 members, no ERRORS column text
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'        # header only
```

**2.3 Render HEAD (the rollback artifact) BEFORE editing anything:**

```bash
( cd kubernetes/bootstrap/talos && talhelper genconfig >/dev/null ) && mkdir -p $W/head \
  && cp kubernetes/bootstrap/talos/clusterconfig/kubernetes-k8s-nuc14-0{1,2,3}.yaml $W/head/ && ls -l $W/head
```

**2.4 Restore proof: HEAD equals live on every node.**

```bash
cat > $W/cfgcmp.py <<'EOF'
import subprocess, sys, yaml
ip, render = sys.argv[1], sys.argv[2]
def docs(text):
    out = {}
    for d in yaml.safe_load_all(text):
        if d:
            key = (d.get("kind", "v1alpha1"), d.get("name", ""))
            if key in out: sys.exit(f"ABORT duplicate document {key}")
            out[key] = d
    return out
raw = subprocess.run(["talosctl", "get", "machineconfig", "v1alpha1", "--nodes", ip, "-o", "yaml"],
                     capture_output=True, text=True, check=True).stdout
live = docs(next(d for d in yaml.safe_load_all(raw) if d)["spec"])
new = docs(open(render).read())
if len(live) < 2 or len(new) < 2: sys.exit("ABORT: a config was not read")
K = ("v1alpha1", "")
lr, nr = live[K]["machine"]["udev"]["rules"], new[K]["machine"]["udev"]["rules"]
binsh = [r for r in lr if r not in nr and "/bin/sh -c" in r]
live[K]["machine"]["udev"]["rules"] = [r for r in lr if r not in binsh]
other = sorted("/".join(k) for k in set(live) | set(new) if live.get(k) != new.get(k))
print(f"{ip} docs={len(live)} removed_binsh={len(binsh)} other={len(other)} {other}")
EOF
for n in 1 2 3; do .venv/bin/python3 $W/cfgcmp.py 192.168.55.1$n $W/head/kubernetes-k8s-nuc14-0$n.yaml; done
```

PASS: all three print `docs=20 removed_binsh=0 other=0 []`. The comparison ignores document ORDER on purpose:
since 2026-12-22 nuc14-01 holds SysfsConfig and KmsgLogConfig in the other order, so a plain dry-run diff is not
empty there although the content is identical. It prints document names only, never values. Shown to fail on
2026-12-24: a render with the old `ip_local_port_range` gave `other=1 ['v1alpha1/']`, and a changed kmsg URL gave
`other=1 ['KmsgLogConfig/ship-kmsg-to-otel']`. Anything else means an undeployed change is in HEAD. STOP: this plan
must not apply someone else's change.

## 3. Steps

**3.1 Snapshot the pre-state for §4:**

```bash
for n in 1 2 3; do ip=192.168.55.1$n
  for q in 0 1 2 3; do echo "$ip rx-$q $(talosctl read /sys/class/net/enp86s0/queues/rx-$q/rps_cpus --nodes $ip) $(talosctl read /sys/class/net/enp86s0/queues/rx-$q/rps_flow_cnt --nodes $ip)"; done
  echo "$ip carrier $(talosctl read /sys/class/net/enp86s0/carrier_changes --nodes $ip)"
done | tee $W/pre-state.txt
kubectl get pods -A | grep -c -v -e Running -e Completed > $W/pods-pre.txt
```

**3.2 Edit the repo** (dry-tested on a scratch copy 2026-12-21; BSD sed):

```bash
sed -i '' '/machine-network-rps\.yaml/d' kubernetes/bootstrap/talos/talconfig.yaml
rm kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml
git diff -- kubernetes/bootstrap/talos/talconfig.yaml
```

Expected diff, the only hunk:
```
   - "@./patches/global/machine-network.yaml"
-  - "@./patches/global/machine-network-rps.yaml"
   - "@./patches/global/no-filesystem-trim.yaml"
```

**3.3 Render and dry-run the new config:**

```bash
( cd kubernetes/bootstrap/talos && talhelper genconfig >/dev/null )
for n in 1 2 3; do f=kubernetes/bootstrap/talos/clusterconfig/kubernetes-k8s-nuc14-0$n.yaml
  talosctl apply-config --dry-run --nodes 192.168.55.1$n -f $f > $W/dry-0$n.txt 2>&1
  echo "0$n reboot_line=$(grep -c 'Applied configuration without a reboot' $W/dry-0$n.txt)"
  .venv/bin/python3 $W/cfgcmp.py 192.168.55.1$n $f
done
```

GATE: every node prints `reboot_line=1` and `docs=20 removed_binsh=2 other=0 []`. The only content change is the two
`SUBSYSTEM=="net" ... RUN+="/bin/sh -c ..."` rules under `machine.udev.rules`. On nuc14-01 the raw dry-run file may
also show SysfsConfig/KmsgLogConfig changing places. That is order only, and the apply normalises it. The `renderD*` and i915 `ATTR{gt/gt0/rps_max_freq_mhz}` rules stay.
Any other value: STOP, `git reset -q HEAD -- kubernetes/bootstrap/talos && git checkout -- kubernetes/bootstrap/talos`,
then render again with `talhelper genconfig` (nothing has been applied yet).

**3.4 Apply one node at a time: 03, then 01, then 02** (02 is the node with the NIC history, so it
goes last). For each node, run §3.5 and the §4.2 gate before the next node.

```bash
ip=192.168.55.13; f=kubernetes/bootstrap/talos/clusterconfig/kubernetes-k8s-nuc14-03.yaml
talosctl apply-config --mode=no-reboot --nodes $ip -f $f 2>&1 | tee $W/apply-$ip.txt
date -u +%FT%TZ > $W/applied-$ip.txt
grep -c -i error $W/apply-$ip.txt     # must print 0
```

`--mode=no-reboot` makes Talos refuse rather than reboot if the config needed one. GATE:
`grep -c -i error` prints `0`. Otherwise STOP and run §5 for this node. Then repeat with `ip=192.168.55.11` / `-01.yaml`, then `ip=192.168.55.12` / `-02.yaml`.

**3.5 Per-node immediate checks** (right after each apply):

```bash
talosctl get machineconfig --nodes=$ip -o yaml | grep -c rps_cpus          # 0 (was 2: the yaml prints the config twice)
talosctl get machineconfig --nodes=$ip -o yaml | grep -c 'rps_max_freq_mhz' # 2 (the iGPU rule survived, x2 copies)
kubectl get node k8s-nuc14-0${ip: -1} --no-headers | awk '{print $2}'        # Ready
talosctl read /sys/class/net/enp86s0/carrier_changes --nodes $ip            # unchanged vs $W/pre-state.txt
```

**3.6 uevent trigger: demonstrate it ONCE before any apply, then use it as the §4.2 fallback.**
Natural churn measured 2026-12-21: about 24 pod starts/h on nuc14-02, fewer on 01/03. The trigger
sends a `change` uevent to one existing lxc veth (the recipe from `project_talhelper_apply_recipe`).
The debug pod uses hostNetwork, so it creates no lxc of its own. The udevd ring buffer still holds
`Failed` lines for every CURRENT lxc (re-review 2026-12-21: 131/50/94 lxc, 0 with a clean full
log), so the lxc is chosen by RECENCY. It must have 0 matches in the last 40 udevd lines, and the
count after the trigger reads the same `--tail 40` window. Each event writes 8 lines at most
(tmp + lxc), so the trigger's 4 lines stay inside 40:

```bash
trigger() {   # usage: trigger <ip>; prints the udevd failure-line count the uevent produced
  local ip=$1 node=k8s-nuc14-0${1: -1} LXC="" DBG=""
  talosctl logs udevd --nodes $ip --tail 40 > $W/udevd-pre-$ip.log
  talosctl list /sys/class/net --nodes $ip | awk '{print $NF}' | grep -e '^lxc' > $W/lxc-$ip.txt
  while read -r n; do [ "$(grep -c "$n: Failed" $W/udevd-pre-$ip.log)" = 0 ] && { LXC=$n; break; }; done < $W/lxc-$ip.txt
  [ -n "$LXC" ] || { echo "NO_CLEAN_LXC"; return 1; }
  DBG=$(kubectl debug node/$node -n kube-system --profile=sysadmin --image=busybox:1.37 -- sh -c "echo change > /sys/class/net/$LXC/uevent" 2>&1 | sed -n 's/.*debugging pod \([^ ]*\).*/\1/p')
  kubectl wait pod/$DBG -n kube-system --for=jsonpath='{.status.phase}'=Succeeded --timeout=120s || { echo "DEBUG_POD_NOT_SUCCEEDED $DBG"; return 1; }
  sleep 5; echo "$LXC trigger_lines=$(talosctl logs udevd --nodes $ip --tail 40 | grep -c "$LXC: Failed")"
  kubectl delete pod/$DBG -n kube-system
}
```

- **Demonstration, BEFORE the first apply in §3.4 (old rules live), on 192.168.55.13:** `trigger 192.168.55.13`
  must print `trigger_lines=4`. That is the rps_cpus and rps_flow_cnt rules, 2 lines each ("Failed to find and pin
  callout binary" + "Failed to execute"), the same 4 lines measured for a natural add on nuc14-02 2026-12-21.
  Any other value means the instrument is not proven: STOP and do not apply.
- **Fallback after an apply:** `trigger $ip` must print `trigger_lines=0`. A non-zero value is a §4.2 GATE_FAIL.
- `NO_CLEAN_LXC` / `DEBUG_POD_NOT_SUCCEEDED`: the trigger did not run. That is not a pass; retry once, then STOP.
- The function deletes only its own `node-debugger-*` pod.

**3.7 Docs, after all three nodes pass §4.2.** The script is dry-tested on a scratch copy
2026-12-21. Its 8 replacements plus the version header each matched exactly once. A second run
ABORTS, so it refuses to double-apply.

```bash
cat > $W/edit-doc.py <<'EOF'
import sys, datetime, pathlib, re
p = pathlib.Path(sys.argv[1]); t = p.read_text(); today = datetime.date.today()
R = [
 ("kubelet reservations, RPS mask, hugepages)",
  "kubelet reservations, hugepages; the RPS udev rules never ran and were removed 2026-12, see the RPS row)"),
 ("| RPS mask | ✅ `3ffff` (18 logical CPUs, Core Ultra 5 125H) |",
  "| RPS | ❌ deliberately OFF (`rps_cpus` 00000). The old `RUN+=\"/bin/sh -c ...\"` udev rules never ran (Talos has no `/bin/sh`) and were removed by plan `talos-rps-udev-cleanup`; RSS spreads the 4 igc queues, 0 softnet drops measured 2026-12-21 |"),
 ("### Step 4 — Fix RPS mask\n",
  "### Step 4 — Fix RPS mask\n\n> **Superseded 2026-12 (plan `talos-rps-udev-cleanup`).** The rules below never executed on Talos (no `/bin/sh`: udevd logs \"Failed to find and pin callout binary /bin/sh\") and `machine-network-rps.yaml` was removed. Kept as history; do not re-add. If RPS is ever wanted, use `ATTR{queues/rx-N/rps_cpus}=\"...\"` assignment, never `RUN`.\n"),
 ("**Expected**: `3ffff` (not `ffff`).\n\n**If failed**: Udev rule didn't run. Run manually: `echo 3ffff | tee /sys/class/net/*/queues/rx-*/rps_cpus` via toolbox pod.",
  "**Expected**: `00000` (RPS deliberately off since 2026-12, plan `talos-rps-udev-cleanup`).\n\n**If failed**: something re-enabled RPS. Find the source (`talosctl get machineconfig -o yaml | grep -i rps_`) before changing anything."),
 ("| Test 6 — RPS mask | `3ffff` |", "| Test 6 — RPS mask | `00000` (RPS off) |"),
 ("| `patches/global/machine-network-rps.yaml` | Change mask `ffff` → `3ffff` |",
  "| ~~`patches/global/machine-network-rps.yaml`~~ | Removed 2026-12 (plan `talos-rps-udev-cleanup`): its RUN rules never ran on Talos |"),
 ('  - "@./patches/global/machine-network-rps.yaml"\n',
  '  # machine-network-rps.yaml removed 2026-12 (plan talos-rps-udev-cleanup): its RUN rules never ran\n'),
 ("(sysctls, kubelet reservations, RPS mask, `machine-intelgpu.yaml`, `machine-udev.yaml`)",
  "(sysctls, kubelet reservations, `machine-intelgpu.yaml`, `machine-udev.yaml`; the RPS-mask patch was removed 2026-12, plan `talos-rps-udev-cleanup`)"),
]
for old, new in R:
    n = t.count(old)
    if n != 1: sys.exit(f"ABORT: expected 1 occurrence, found {n}: {old[:60]!r}")
    t = t.replace(old, new)
t, k = re.subn(r"> Version: `\d{4}\.\d{2}\.\d{2}`\n> Last Updated: `\d{4}-\d{2}-\d{2}`",
               f"> Version: `{today:%Y.%m.%d}`\n> Last Updated: `{today:%Y-%m-%d}`", t, count=1)
if k != 1: sys.exit("ABORT: version header not found")
p.write_text(t); print("EDITED", p)
EOF
python3 $W/edit-doc.py docs/sops/talos-upgrade.md && git diff --stat -- docs/sops/talos-upgrade.md   # 1 file, ~10 lines
```

**3.8 Commit (shared worktree rules) and push.** The same commit retires this plan file:

```bash
git rm -q runbooks/maintenance/plans/talos-rps-udev-cleanup.md
cat > $W/msg.txt <<'EOF'
fix(talos): drop the RPS udev rules that never ran (Talos has no /bin/sh)

machine-network-rps.yaml used RUN+="/bin/sh -c ..." rules; udevd matched them
on every net add and failed ("Failed to find and pin callout binary /bin/sh"),
so rps_cpus stayed 00000 on all nodes while docs claimed 3ffff. Removed rather
than rewritten: RSS spreads the 4 igc queues, 0 softnet drops measured. Kernel
state unchanged (rps_cpus 00000 before and after). Hot-applied with
--mode=no-reboot to 03, 01, 02; dry-run diff = the 2 rule lines only.
Plan talos-rps-udev-cleanup, finding F-0bd64736.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only kubernetes/bootstrap/talos/talconfig.yaml \
  kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml \
  docs/sops/talos-upgrade.md runbooks/maintenance/plans/talos-rps-udev-cleanup.md -F $W/msg.txt
git log -1 --format=%s     # must be the subject above; amend before push if not
git show --stat HEAD       # exactly these 4 paths
git push
```

**3.8b Retire the plan the way the window agent retires every plan** (`.claude/agents/maintenance-window-agent.md`
Step 4, item 4). The landing commit above already deletes the plan file (record `status: executed`
in the execution record, since the file is gone). Then ack OpenClaw:

```bash
kubectl -n ai exec deploy/openclaw -c app -- \
  /home/node/.openclaw/bin/home-operation resolve --issue talos-rps-udev-cleanup --by executed --note $(git rev-parse --short HEAD)
```

A failed `resolve` (OpenClaw pod rolling) MUST NOT trigger a rollback. Retry it once; if it still
fails, leave it, because the next sweep's `reconcile` closes the issue.

**3.9 Close the finding** (agent-authored rows never auto-close):

```bash
source runbooks/lib/sweep-pg-dsn.sh && sweep_pg_dsn_up >/dev/null 2>&1
.venv/bin/python3 runbooks/policy-cli.py finding close F-0bd64736 --commit $(git rev-parse --short HEAD) \
  --reason 'dead RPS udev rules removed and hot-applied to all 3 nodes; rps_cpus 00000 unchanged; docs corrected (plan talos-rps-udev-cleanup)'
```

(`--reason` is required by the CLI. Do not skip the close.)

## 4. Verification

**4.1 Kernel RPS state is unchanged.** CONTENTS ASSERTION: for all 3 nodes x rx-0..3, `rps_cpus` and
`rps_flow_cnt` are measured by re-running the §3.1 loop into `$W/post-state.txt` and compared to
`$W/pre-state.txt`:

```bash
diff <(grep rx- $W/pre-state.txt) <(for n in 1 2 3; do ip=192.168.55.1$n; for q in 0 1 2 3; do echo "$ip rx-$q $(talosctl read /sys/class/net/enp86s0/queues/rx-$q/rps_cpus --nodes $ip) $(talosctl read /sys/class/net/enp86s0/queues/rx-$q/rps_flow_cnt --nodes $ip)"; done; done) && echo RPS_STATE_UNCHANGED
```

Then, as an absolute check (the diff alone would pass if both sides were wrong the same way):

```bash
grep -c ' 00000 0$' $W/post-state.txt     # must print 12 (3 nodes x 4 queues)
```

(Write `$W/post-state.txt` with the same loop as §3.1, without the carrier line.)

PASS: `RPS_STATE_UNCHANGED` and `12`. This gate fails if anything wrote RPS
during the change. For example, a render that accidentally carried a working rule would print a diff
line such as `3ffff 4096`.

**4.2 The rules are gone from udevd, not just from the config file.** This is the property the change
exists for. CONTENTS ASSERTION: a net-device add AFTER the apply produces 0 `/bin/sh` failure lines.
It is measured per node by snapshotting the lxc set 60 s after the apply (after the rule reload),
waiting for a NEW lxc veth (natural pod churn; §3.6 fallback after 10 min), then counting that
interface's failure lines in the udevd log:

```bash
sleep 60
talosctl list /sys/class/net --nodes $ip | awk '{print $NF}' | grep -e '^lxc' | sort > $W/b-$ip.txt
for i in $(seq 1 20); do
  talosctl list /sys/class/net --nodes $ip | awk '{print $NF}' | grep -e '^lxc' | sort > $W/a-$ip.txt
  comm -13 $W/b-$ip.txt $W/a-$ip.txt > $W/new-$ip.txt; [ -s $W/new-$ip.txt ] && break; sleep 30
done
talosctl logs udevd --nodes $ip > $W/udevd-$ip.log
if [ ! -s $W/new-$ip.txt ]; then echo "INCONCLUSIVE: no new lxc in 10 min -> run trigger $ip (§3.6)"; else
  while read -r name; do c=$(grep -c "$name: Failed" $W/udevd-$ip.log); echo "$name binsh_lines=$c"; [ "$c" = 0 ] || echo "GATE_FAIL $ip"; done < $W/new-$ip.txt
fi
```

PASS: at least one new lxc, every one with `binsh_lines=0`, and no `GATE_FAIL`. **On `GATE_FAIL`:
STOP before the next node.** Do not apply further nodes. Run §5 (before-commit branch) on the nodes
already applied, and report it: the rules are still being executed from somewhere. **The gate can fail,
and this was measured.** On 2026-12-21 the identical loop, run on nuc14-02 with the old rules still
live, caught new interface `lxce9d6fd7cce54` within 60 s and printed `binsh_lines=4`: the rps_cpus
and rps_flow_cnt failures, 2 lines each. `INCONCLUSIVE` is not a pass. Use the §3.6 trigger, which
is judged the same way.

**4.3 Other rules still apply** (removing lines from the list must not have dropped neighbours):

```bash
for n in 1 2 3; do talosctl get machineconfig --nodes=192.168.55.1$n -o yaml | grep -c -e 'renderD\*' -e 'rps_max_freq_mhz'; done   # 4 per node (2 rules x 2 printed copies; measured 4 on all 3 nodes 2026-12-21)
for n in 1 2 3; do talosctl read /sys/class/drm/card1/gt/gt0/rps_max_freq_mhz --nodes 192.168.55.1$n 2>/dev/null || talosctl read /sys/class/drm/card0/gt/gt0/rps_max_freq_mhz --nodes 192.168.55.1$n; done  # 1500 each
```

PASS: `4` and `1500` on every node. A wrongly cut rule list would print `2`/`0`, or the iGPU would
show its uncapped RP0 of `2200`. The apply replays `add` for all devices, so the iGPU rule is
evaluated again. The value was already 1500, so this check proves it was not lost, not that the rule fired.

**4.4 No link disturbance.** Carrier counters are unchanged versus `$W/pre-state.txt` (§3.5, repeated
at the end), and no uplink alert fires:

CONTROL: metric node_network_carrier_changes_total — `increase(node_network_carrier_changes_total{device="enp86s0"}[2h])` must be 0 on all 3 instances at the end of the window (live 2026-12-21: 8 / 2 / 8, one series per node, so an empty result is a scrape failure, not a pass).
CONTROL: alertname NodeUplinkCarrierFlap — INFORMATIONAL only, not a gate: record whether it fired between the first apply and 45 min after the last. It is boot-guarded (> 35 min uptime) and scrape-dependent. The gates are the increase query below and the exact carrier_changes values in §3.5.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:9090/api/v1/query --data-urlencode 'query=increase(node_network_carrier_changes_total{device="enp86s0"}[2h])' \
  | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(len(r), [round(float(x['value'][1]),2) for x in r]); sys.exit(0 if len(r)==3 and all(float(x['value'][1])==0 for x in r) else 1)" && echo CARRIER_OK
kill $PF 2>/dev/null
```

**4.5 Floor:** 3 nodes Ready, `talosctl etcd status` 3 members, and `kubectl get pods -A | grep -c -v -e Running -e Completed` no higher than `$W/pods-pre.txt` (§3.1).

## 5. Rollback

Nothing in this plan is forward-only. Removing the rules has no runtime effect to undo, so rollback
restores the dead rules exactly as they were.

- **Before the commit (§3.8 not yet run):** re-apply the proven HEAD render on every node already applied:
  ```bash
  talosctl apply-config --mode=no-reboot --nodes $ip -f $W/head/kubernetes-k8s-nuc14-0N.yaml
  git checkout -- kubernetes/bootstrap/talos/talconfig.yaml docs/sops/talos-upgrade.md
  git reset -q HEAD kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml && git checkout -- kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml
  ( cd kubernetes/bootstrap/talos && talhelper genconfig >/dev/null )   # clusterconfig/ is gitignored: bring it back to HEAD
  ```
- **After the commit:** `git revert --no-edit <sha>`, then `git show --stat HEAD` (4 paths, plan file restored), `git push`, then
  `( cd kubernetes/bootstrap/talos && talhelper genconfig >/dev/null )` and
  `talosctl apply-config --mode=no-reboot --nodes 192.168.55.1N -f kubernetes/bootstrap/talos/clusterconfig/kubernetes-k8s-nuc14-0N.yaml`
  for N = 3, 1, 2. Reopen the finding. policy-cli has no `reopen`. `finding add` with the IDENTICAL
  section/subsection/title re-derives the same fingerprint. The original row has an EMPTY subsection: do not pass
  `--subsection` (with `--subsection plan_driver` the id becomes F-023a7798, verified via `_finding_fingerprint`). It creates a new open row under the same id `F-0bd64736`:
  ```bash
  .venv/bin/python3 runbooks/policy-cli.py finding add --section plan --severity deferred --component talos \
    --plan talos-rps-udev-cleanup \
    --title 'Talos RPS udev rules never run: Talos has no /bin/sh, rps_cpus stays 00000 (docs claim 3ffff)'
  ```
  Confirm with `finding show F-0bd64736` (status `new`, `resolved_at None`).
- **Confirm the cluster is back:** `talosctl get machineconfig --nodes=<ip> -o yaml | grep -c rps_cpus` reads `2` on every node, and
  `cfgcmp.py` against the HEAD render prints `removed_binsh=0 other=0 []` (as in §2.4). `rps_cpus` reads 00000 both before and after the rollback. That is expected:
  the restored rules are dead again.
- No HA voice-link gate: no step restarts Home Assistant or reboots a node.

## 6. Interference notes

- **No reboot, no pod restarts.** The content change is confined to `machine.udev.rules`. Talos then
  reloads udevd AND replays an `add` event for every device on that node (`udevadm trigger --type=devices --action=add`,
  then subsystems, then `settle`; v1.14.1 `controllers/files/udev.go`), including enp86s0, the disks and the iGPU. No
  service restarts. Precedent: the iGPU rule change of 2026-12-21 03:20-03:24Z took the same path on all 3 nodes with 0
  carrier changes and 0 etcd leader changes. This is why §3.5 re-reads `carrier_changes` after each node. A rollback apply
  replays the events too, so the old `Failed` lines return in a burst. That is expected. The §3.6 fallback adds
  one short-lived hostNetwork debug pod per node at most.
- **HEAD and live must move together.** Every Talos plan renders from HEAD and asserts its own
  dry-run diff. Between §3.2 and the end of §3.4, HEAD and the live config differ, so no other
  `talosctl apply-config` may run in that span. Hence the same-object `conflicts_with` entries. After
  §3.8 lands, HEAD equals live again and other Talos plans see an unchanged diff. Their `current:`
  text does not mention RPS, so they need no edit.
- **NIC-link experiment:** this plan changes no I226-V, ASPM, link or watchdog setting; enp86s0 only
  receives a replayed udev `add` event. nuc14-03's clean-day count restarts at 2026-12-22 17:31Z (ASPM A/B test). The operator's precondition (the 24 h check passes first) is enforced by
  pre-check 2.1 and the four NIC premises. A future ENABLE-RPS plan (§7) is different: it changes the
  receive path of the NIC under test and should wait for the full ASPM soak (link drops came every
  1-2 days, so wait at least 7 clean days), not only the 24 h check.
- **cilium-1.20.6** is `exclusive: true`, so the two can never share a slot. The entry is kept for
  symmetry with that plan's own Talos-machine-config conflicts. Reciprocity is not written into the
  other plans' files (planner scope: this file only).
- **Window: `sun-attended:2027-01-17`.** The 2026-12-21 23:53 CET check passed (reviewed 2026-12-24).
  `sat-attended:2026-12-26` went to kube-prometheus-stack-94.7.1 and `sun-attended:2026-12-27` to
  longhorn-priority-class-critical, both exclusive; `sun-attended:2027-01-03` is wanted by trmnl-ha next to
  otbr-thread-rcp-recovery (no room for 80 more). 80 min does not fit a nightly (~70 schedulable minutes). No reboot is
  needed, so any attended window works.

## 7. Not in this plan: turning RPS on (operator decision)

If the operator wants RPS **enabled** rather than removed, amend this plan or write a new one. Either
path requires a re-review and `capability_change: true`. It must cover:

- **A mask decision.** `3ffff` includes the LP-E cores cpu16/17. `0ffff` (cpu0-15) keeps them out.
  Note that RSS queue 0 is already pinned to cpu17.
- **The rule shape.** `ATTR{}` assignments per queue, e.g.
  `SUBSYSTEM=="net", ACTION=="add|change", KERNEL=="enp86s0", ATTR{queues/rx-0/rps_cpus}="<mask>"`,
  repeated for rx-1..3. Scope it to the physical NIC, not every lxc veth.
- **RFS.** `net.core.rps_sock_flow_entries` in `machine-sysctls.yaml` if RFS is wanted, otherwise
  drop `rps_flow_cnt`.
- **A trigger.** New udev rules are not re-run for existing devices, so a `change` uevent per node
  is needed (the §3.6 recipe).
- **A before/after measurement** that can fail: softnet drops/squeeze and node power, against the
  power caps.
- **Timing.** It waits for the full ASPM soak (see §6).
