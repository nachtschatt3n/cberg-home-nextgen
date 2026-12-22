# SOP: Talos Linux Upgrade with Performance Tuning

> Description: Rolling Talos Linux upgrade procedure for this homelab cluster (3-node hyper-converged). Sections 1–12 are the reusable single-minor-version reference. Section 13 documents the completed two-stage `v1.11.0 → v1.13.0` upgrade (executed 2026-04-30) with 13 lessons learned. Section 14 records the `v1.13.10 → v1.14.1` roll (2026-09-27) and its lessons; section 15 is the post-roll verification and expected-transient list. **Current cluster state: Talos v1.14.1 + Kubernetes v1.36.0 (kernel 6.18.51-talos, Clang/ThinLTO; containerd 2.3.5; etcd 3.7.1) — rolled 2026-09-27.**
> Version: `2026.12.22`
> Last Updated: `2026-12-22`
> Owner: `homelab-ops`

> **Cluster state (2026-09-27):** All three nodes (`k8s-nuc14-01/02/03`) are running Talos `v1.14.1` + Kubernetes `v1.36.0` (kernel `6.18.51-talos`, containerd `2.3.5`, etcd `3.7.1` / storage `3.7.0`). **History: `talhelper genconfig` could not render v1.14 configs for this cluster from 2026-09-27 until the multi-document config migration landed 2026-10-04 (plan `talconfig-multidoc-migration`, talhelper 3.1.17, §14.2).** Performance sweep (BBR, conntrack, kubelet reservations, RPS mask, hugepages), intelgpu/udev patches, and Longhorn v2 OS prerequisites are all wired in. See §13 for the full two-stage traversal record and lessons learned.

---

## 1) Description

Full-cluster Talos upgrade combined with a performance tuning sweep. Performs a rolling node upgrade using `talhelper`-generated configs, then re-enables OTBR which is currently blocked by a missing kernel option.

- **Scope**: All 3 control-plane nodes (`k8s-nuc14-01/02/03`), Kubernetes version, Longhorn v1 volumes migrate automatically through rolling upgrade.
- **Prerequisites**:
  - `talosctl`, `talhelper`, `kubectl`, `flux`, `mise`, `sops` available via `mise`
  - Healthy cluster: 0 firing Prometheus alerts, all Longhorn volumes `healthy`, all Flux kustomizations `Ready`
  - Backups verified: last `daily-backup-all-volumes` Longhorn job `Complete` within 24h
  - Maintenance window: ~60-90 minutes (one node at a time, replicas rebuild ~10-15 min per node)
- **Out of scope**: Longhorn v2 data engine enablement (still Technical Preview, see section 12 for notes)

---

## 2) Overview

**Current cluster state (2026-09-27, after the v1.14.1 roll):**

| Setting | Value |
|---------|-------|
| Talos version | `v1.14.1` ✅ |
| Kubernetes version | `v1.36.0` ✅ |
| Kernel | `6.18.51-talos` (Clang/ThinLTO) ✅ |
| containerd | `2.3.5` |
| etcd | `3.7.1` (storage `3.7.0`); `/var/lib/etcd` is a directory on EPHEMERAL, shared with Longhorn — see `docs/sops/etcd.md` |
| `CONFIG_IPV6_MROUTE` | `=y` ✅ |
| CPU governor | `powersave` |
| `machine-intelgpu.yaml` | ✅ wired (i915.enable_guc=3, hugepages=1024) |
| `machine-udev.yaml` | ✅ wired (drm renderD* permissions) |
| Kubelet reservations | ✅ `systemReserved` + `kubeReserved` (500m CPU + 1Gi each) |
| RPS mask | ✅ `3ffff` (18 logical CPUs, Core Ultra 5 125H) |
| Conntrack tuning | ✅ `nf_conntrack_max=1048576` |
| BBR congestion control | ✅ on (`tcp_congestion_control=bbr`) |
| Longhorn v2 OS prereqs | ✅ `hugepages=1024`, `vfio_pci` + `uio_pci_generic` modules |
| NPU (IVPU) | ✅ exposed at `/sys/class/accel/accel0` on all 3 nodes |
| Source of truth | `kubernetes/bootstrap/talos/talconfig.yaml` |

**For next upgrade:** bump `talosVersion` and `kubernetesVersion` in `talconfig.yaml`, regenerate schematic at factory.talos.dev (same extension set), run steps 1–9. For a two-minor jump, use §13's two-stage pattern. **Since v1.14 read §14 first:** the installer is published only by the Image Factory, `talhelper genconfig` no longer works for this cluster (roll with the existing configs), and the etcd drain/defrag gates there are mandatory.

---

## 3) Blueprints

Declarative source of truth is `talhelper`-managed. Regenerate cluster configs after editing `talconfig.yaml` or any patch.

- **Source of truth**: `kubernetes/bootstrap/talos/talconfig.yaml`
- **Generated configs**: `kubernetes/bootstrap/talos/clusterconfig/kubernetes-k8s-nuc14-0{1,2,3}.yaml` — **gitignored plaintext** (`clusterconfig/.gitignore`), never committed; they hold machine secrets. The local copies are still the v1.13.10-contract generation, which equals what the nodes run (§14.2).
- **Patches**: `kubernetes/bootstrap/talos/patches/global/*.yaml` and `patches/controller/*.yaml`

### Files to create/modify

| File | Action |
|------|--------|
| `talconfig.yaml` | Bump versions, add 2 missing patches |
| `patches/global/machine-sysctls.yaml` | Add BBR, conntrack, fd, vm.max_map_count |
| `patches/global/machine-kubelet.yaml` | Add systemReserved, kubeReserved |
| `patches/global/machine-network-rps.yaml` | Change mask `ffff` → `3ffff` |
| `patches/global/machine-intelgpu.yaml` | (already exists, just wire it in) |
| `patches/global/machine-udev.yaml` | (already exists, just wire it in) |
| `kubernetes/apps/home-automation/kustomization.yaml` | Uncomment `./otbr/ks.yaml` (after upgrade) |

---

## 4) Operational Instructions

### Step 0 — Pre-flight checks

```bash
# All run from repo root
cd /Users/mu/code/cberg-home-nextgen

# 0.1 Verify cluster healthy
mise exec -- kubectl get nodes
mise exec -- flux get kustomizations -A | grep -vE "True|^NAMESPACE"  # should be empty
mise exec -- kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 &
sleep 2
curl -s http://localhost:9090/api/v1/alerts | python3 -c "
import sys,json
a=[x for x in json.load(sys.stdin)['data']['alerts'] if x['state']=='firing' and x['labels']['alertname'] not in ('Watchdog','InfoInhibitor')]
print(f'Firing alerts: {len(a)}')"
kill %1 2>/dev/null

# 0.2 Verify recent Longhorn backup
mise exec -- kubectl get jobs -n storage | grep daily-backup-all-volumes | tail -1

# 0.3 Record current Talos versions
mise exec -- talosctl version --nodes 192.168.55.11,192.168.55.12,192.168.55.13 --short
```

### Step 0.4 — Pre-roll etcd snapshot (MANDATORY before the first node)

Longhorn backups protect volume data; they do **not** protect the cluster's control-plane
state. Until 2026-09-26 this SOP had no etcd snapshot step at all, so the only disaster-
recovery path for a broken etcd was "rebuild from git + Longhorn backups". Take one
immediately before the first node is touched, from the current etcd **leader**:

```bash
# scratch dir: local only, mode 700, never inside the repo, never synced
SCR=$(mktemp -d /tmp/talos-roll.XXXXXX); chmod 700 "$SCR"
LEADER_IP=<ip of the member whose MEMBER id equals its LEADER column>   # from: talosctl etcd status
mise exec -- talosctl -n "$LEADER_IP" etcd snapshot "$SCR/etcd-pre-roll.db"
chmod 600 "$SCR/etcd-pre-roll.db"
stat -f '%Lp %z %N' "$SCR/etcd-pre-roll.db"     # macOS/BSD stat
```

**PASS:** mode `600` and a size in the same order as the `DB SIZE` column of
`talosctl etcd status` (hundreds of MB here). A 0-byte or tiny file is a FAIL — do not start
the roll. The snapshot contains every Secret in the cluster: keep it in `$SCR` only (not the
repo, not iCloud/Nextcloud-synced paths), and delete it (`rm -P`) once the roll has verified
green and soaked 24h.

**Restore path** (disaster recovery only — see §11.4): `talosctl bootstrap --recover-from`.

**Expected**: `Firing alerts: 0`, daily backup `Complete` within last 24h, all nodes on v1.11.0.

### Step 1 — Edit `talconfig.yaml`

Bump versions and wire in the two missing patches:

```yaml
# kubernetes/bootstrap/talos/talconfig.yaml
talosVersion: v1.12.6          # was v1.11.6
kubernetesVersion: v1.35.6     # was v1.34.6 (use latest 1.35.x — check siderolabs/kubelet tags)

# ...

patches:
  - "@./patches/global/machine-files.yaml"
  - "@./patches/global/machine-intelgpu.yaml"     # NEW
  - "@./patches/global/machine-kubelet.yaml"
  - "@./patches/global/machine-network.yaml"
  - "@./patches/global/machine-network-rps.yaml"
  - "@./patches/global/machine-sysctls.yaml"
  - "@./patches/global/machine-time.yaml"
  - "@./patches/global/machine-udev.yaml"         # NEW
```

Also update the `talosImageURL` installer hash if you regenerate schematic via factory.talos.dev (keep current hash if intelgpu extras are already baked in).

> **Before the first node is cordoned, prove the factory publishes your
> schematic for the target tag — WITH A NEGATIVE CONTROL.** On 2026-09-06 this
> check "passed" only because a TLS-intercepting middlebox forced `curl -k` and
> returned 302 for every tag, *including a nonsense `v9.9.9`*. It could not tell
> a real tag from a fabricated one.
>
> ```bash
> SCHEM=<your-schematic-hash>
> for TAG in <target> v9.9.9; do
>   printf "%-10s HTTP %s\n" "$TAG" "$(curl -s -o /dev/null -w '%{http_code}' \
>     "https://factory.talos.dev/v2/installer/$SCHEM/manifests/$TAG")"
> done
> # EXPECT EXACTLY: <target> -> 200 AND v9.9.9 -> 404.
> # Control also 200, or both 3xx? You are behind an intercepting proxy and the
> # result is INVALID. Never add -k to make it "work" — that removes the check's
> # ability to fail.
> ```
>
> Full rule: [`verification-contents-not-shape.md`](verification-contents-not-shape.md) §2b.

### Step 2 — Enhance `machine-sysctls.yaml`

Patterns merged from:
- [tyriis/home-ops talconfig.yaml](https://github.com/tyriis/home-ops/blob/main/talos/utility/talconfig.yaml) — `tcp_fastopen`, `vm.nr_hugepages` (deferred)
- [marcolongol/homelab-cluster machine-sysctls.yaml](https://github.com/marcolongol/homelab-cluster/blob/main/talos/patches/global/machine-sysctls.yaml) — BBR, conntrack, fd limits, keepalives
- [OneUptime: Tune Network Performance](https://oneuptime.com/blog/post/2026-03-03-tune-network-performance-on-talos-linux/view) — conntrack sizing rationale
- [Talos discussion #12313](https://github.com/siderolabs/talos/discussions/12313) — conntrack table full prevention
- [Kubernetes sysctl docs](https://kubernetes.io/docs/tasks/administer-cluster/sysctl-cluster/) — allowed safe sysctls

Replace the file with:

```yaml
# kubernetes/bootstrap/talos/patches/global/machine-sysctls.yaml
machine:
  sysctls:
    # --- File watching (existing) ---
    fs.inotify.max_user_watches: "1048576"    # Watchdog
    fs.inotify.max_user_instances: "8192"     # Watchdog

    # --- File descriptors (new) — Elasticsearch, Nextcloud, Postgres ---
    # Source: marcolongol/homelab-cluster, common Elasticsearch requirements
    fs.file-max: "2097152"
    fs.nr_open: "1048576"

    # --- Network core (existing + new) ---
    net.core.rmem_max: "16777216"
    net.core.wmem_max: "16777216"
    net.core.rmem_default: "262144"
    net.core.wmem_default: "262144"
    net.core.netdev_max_backlog: "5000"
    net.core.netdev_budget: "600"
    net.core.netdev_budget_usecs: "8000"
    net.core.somaxconn: "65535"               # NEW — listen() backlog (marcolongol)
    net.core.default_qdisc: "fq"              # NEW — pairs with BBR (oneuptime)

    # --- TCP tuning (existing + new) ---
    net.ipv4.tcp_rmem: "4096 87380 16777216"
    net.ipv4.tcp_wmem: "4096 65536 16777216"
    net.ipv4.tcp_congestion_control: "bbr"    # NEW — Google BBR (oneuptime, marcolongol)
    net.ipv4.tcp_fastopen: "3"                # NEW — client + server TFO (tyriis)
    # ip_local_port_range "1024 65535" REMOVED 2026-12-22: overlapped the NodePort range (F-26f83d0d); keep the kernel default
    net.ipv4.tcp_max_syn_backlog: "8192"       # NEW (marcolongol)
    net.ipv4.tcp_fin_timeout: "30"             # NEW (marcolongol)
    net.ipv4.tcp_keepalive_time: "600"         # NEW (marcolongol)
    net.ipv4.tcp_keepalive_intvl: "60"         # NEW (marcolongol)
    net.ipv4.tcp_keepalive_probes: "3"         # NEW (marcolongol)

    # --- Conntrack (new) — prevents silent drops under load ---
    # Source: siderolabs/talos discussion #12313, oneuptime blog
    net.netfilter.nf_conntrack_max: "1048576"
    net.netfilter.nf_conntrack_buckets: "262144"
    net.netfilter.nf_conntrack_tcp_timeout_established: "86400"

    # --- Memory (existing + new) ---
    vm.dirty_ratio: "10"
    vm.dirty_background_ratio: "5"
    vm.max_map_count: "262144"                # NEW — required by Elasticsearch (elastic.co docs)
    vm.swappiness: "10"                        # NEW — no swap, but explicit (marcolongol)
    vm.vfs_cache_pressure: "50"                # NEW — balance VFS cache (marcolongol)

    # --- Process limits (new) ---
    kernel.pid_max: "4194304"                  # marcolongol
```

### Step 3 — Update `machine-kubelet.yaml`

Pattern reference:
- [tyriis/home-ops](https://github.com/tyriis/home-ops/blob/main/talos/utility/talconfig.yaml) — `serializeImagePulls: false`, `defaultRuntimeSeccompProfileEnabled`
- [Kubernetes kubelet config reference](https://kubernetes.io/docs/reference/config-api/kubelet-config.v1beta1/) — `systemReserved`, `kubeReserved`, `maxParallelImagePulls`
- [Kubernetes Reserve Compute Resources](https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/) — rationale for system/kube reservations

```yaml
# kubernetes/bootstrap/talos/patches/global/machine-kubelet.yaml
machine:
  kubelet:
    nodeIP:
      validSubnets:
        - 192.168.55.0/24
    extraConfig:
      # Reserve resources so kubelet/containerd don't starve under burst load.
      # NUC14 has 18 CPUs / 62 GiB — 1 CPU + 2 GiB is ~5% overhead.
      # Ref: https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/
      systemReserved:
        cpu: 500m
        memory: 1Gi
        ephemeral-storage: 2Gi
      kubeReserved:
        cpu: 500m
        memory: 1Gi
        ephemeral-storage: 2Gi
      # Parallel image pulls (speed up cold-start after upgrade). Ref: tyriis/home-ops
      serializeImagePulls: false
      maxParallelImagePulls: 5
```

### Step 4 — Fix RPS mask

```yaml
# kubernetes/bootstrap/talos/patches/global/machine-network-rps.yaml
machine:
  files:
    - path: /var/etc/udev/rules.d/50-rps.rules
      permissions: 0644
      op: create
      content: |
        # Enable RPS on all network interfaces (18 CPUs for NUC14 Meteor Lake)
        # 3ffff = 18 bits = all 18 CPUs; was ffff (16) which missed 2 cores
        SUBSYSTEM=="net", ACTION=="add", RUN+="/bin/sh -c 'for i in /sys/class/net/%k/queues/rx-*/rps_cpus; do echo 3ffff > $$i; done'"
        SUBSYSTEM=="net", ACTION=="add", RUN+="/bin/sh -c 'for i in /sys/class/net/%k/queues/rx-*/rps_flow_cnt; do echo 4096 > $$i; done'"
```

**Note**: Also remove the duplicate RPS udev rule from `machine-files.yaml` if present — `machine-files.yaml` historically contained the same rule and may conflict.

### Step 5 — Verify `machine-intelgpu.yaml` content

Pattern reference:
- [tyriis/home-ops talconfig.yaml](https://github.com/tyriis/home-ops/blob/main/talos/utility/talconfig.yaml) — exact same `apparmor=0`, `init_on_alloc=0`, `intel_iommu=on`, `iommu=pt`, `mitigations=off`, `security=none`, `talos.auditd.disabled=1` set
- [Intel GuC/HuC firmware guide](https://gist.github.com/Brainiarc7/aa43570f512906e882ad6cdd835efe57) — `i915.enable_guc=3` enables both GuC submission and HuC authentication
- [Talos performance tuning docs](https://docs.siderolabs.com/talos/v1.12/configure-your-talos-cluster/system-configuration/performance-tuning) — official Talos recommendations
- [Arch Wiki: Intel graphics](https://wiki.archlinux.org/title/Intel_graphics) — GuC/HuC caveats

The existing file at `kubernetes/bootstrap/talos/patches/global/machine-intelgpu.yaml` should contain:

```yaml
machine:
  install:
    extraKernelArgs:
      - i915.enable_guc=3                     # Meteor Lake GPU (GuC + HuC firmware loading)
      - apparmor=0                             # Perf: disable LSM AppArmor
      - init_on_alloc=0                        # Perf: disable memory init on alloc
      - init_on_free=0                         # Perf: disable memory init on free
      - intel_iommu=on                         # PCI passthrough prerequisite
      - iommu=pt                               # IOMMU passthrough mode (faster)
      - mitigations=off                        # Perf: disable Spectre/Meltdown mitigations
      - security=none                          # Perf: disable LSM
      - sysctl.kernel.kexec_load_disabled=1    # Security
      - talos.auditd.disabled=1                # Perf: no audit
      # NOT adding: cpufreq.default_governor=performance (keep powersave for idle power)
      # NOT adding: intel_idle.max_cstate=1 (only if a latency problem is measured)
```

No changes needed unless you want to tune — we're just wiring it into talconfig.

### Step 6 — Verify `machine-udev.yaml`

Existing content is correct:

```yaml
machine:
  udev:
    rules:
      # Intel GPU device node permissions for pods
      - SUBSYSTEM=="drm", KERNEL=="renderD*", GROUP="44", MODE="0660"
```

### Step 7 — Regenerate Talos cluster configs

```bash
# From repo root
mise exec -- bash -c 'cd kubernetes/bootstrap/talos && talhelper genconfig'
# Or if there's a task for it:
mise exec -- task talos:generate-config

# Verify generated configs have the new kernel args
grep -A15 "extraKernelArgs" kubernetes/bootstrap/talos/clusterconfig/kubernetes-k8s-nuc14-01.yaml | head -20
```

**Expected**: `extraKernelArgs` section contains `i915.enable_guc=3`, `intel_iommu=on`, `mitigations=off`, `init_on_alloc=0`.

**SOPS note**: `talhelper genconfig` decrypts `talsecret.sops.yaml`/`talenv.sops.yaml`, so `SOPS_AGE_KEY_FILE` must be exported (handled by `.mise.toml`); its OUTPUT is plaintext and gitignored.

> **History (2026-09-27 → 2026-10-04): this step FAILED on v1.14** — talhelper emitted the 1.14 multi-document docs on top of our v1alpha1 fields and the machinery rejected the mix. Fixed by the multi-doc migration (plan `talconfig-multidoc-migration`, a7965251, applied to all three nodes 2026-10-04; F-59b12b2b closed). `task talos:generate-config` succeeds again and the regenerated configs semdiff to 0 against the live nodes.

### Step 8 — Commit and push

```bash
git add kubernetes/bootstrap/talos/
git commit -m "Talos v1.11.0 → v1.12.6 upgrade + performance tuning

- Bump Talos v1.11.6 → v1.12.6, Kubernetes v1.34.6 → v1.35.6
- Wire machine-intelgpu.yaml and machine-udev.yaml into talconfig
  (were on disk but not applied — Intel GPU GuC, mitigations=off,
  intel_iommu, init_on_alloc=0 now active)
- Add BBR, conntrack, fd limits, vm.max_map_count to sysctls
- Add kubelet systemReserved/kubeReserved (1 CPU + 2 GiB)
- Fix RPS mask ffff → 3ffff (was only using 16 of 18 CPUs)
- Keep CPU governor as powersave for idle power profile

Unblocks OTBR (CONFIG_IPV6_MROUTE=y in Talos v1.12.x kernel)."
git push
```

### Step 9 — Rolling node upgrade

**One node at a time. Wait for Longhorn replicas to rebuild between nodes.**

```bash
# 9.1 First node: k8s-nuc14-01
mise exec -- task talos:upgrade-node IP=192.168.55.11

# Wait until node Ready + all Longhorn replicas on that node show healthy:
mise exec -- kubectl get nodes
mise exec -- kubectl get replica -n storage -o json | python3 -c "
import sys,json
rs = json.load(sys.stdin)['items']
degraded = [r for r in rs if r['spec'].get('nodeID','?')=='k8s-nuc14-01' and r['status'].get('currentState')!='running']
print(f'nuc14-01 replicas degraded: {len(degraded)}')"

# 9.2 Second node
mise exec -- task talos:upgrade-node IP=192.168.55.12
# wait for Ready + replicas healthy (same check with k8s-nuc14-02)

# 9.3 Third node
mise exec -- task talos:upgrade-node IP=192.168.55.13
# wait for Ready + replicas healthy

# 9.4 Upgrade Kubernetes (after all nodes on new Talos)
mise exec -- task talos:upgrade-k8s
```

#### The Longhorn `instance-manager` PDB drain block — what it actually is

`talosctl upgrade` installs the new image FIRST, then cordons + drains, then
reboots. During the drain the task will sit for a while on:

```
k8s-nuc14-0N: evicting pod storage/instance-manager-<hash>
```

repeated many times, while all three `instance-manager-*` PDBs report
**ALLOWED DISRUPTIONS = 0**. **That is normal and is not a fault.** Do not
delete the PDBs, and do not reach for `EXTRA_FLAGS='--drain=false'`.

**Why `0` is the steady state.** Each instance-manager PDB's selector pins
`longhorn.io/node`, so it matches exactly one pod. With `expectedPods: 1`,
`currentHealthy: 1` and `minAvailable: 1`, `disruptionsAllowed` is
arithmetically always `0` — on every node, at all times, including nodes that
upgrade without any incident, and including a PDB that is weeks old. Reading
`ALLOWED DISRUPTIONS = 0` as "stale / orphaned PDB" is a misdiagnosis. Likewise,
a *recently created* instance-manager PDB is not evidence of a leak: the PDB is
recreated whenever its instance-manager pod is recreated (i.e. after any node
reboot or cordon/uncordon), so its age tracks the last disruption, not a fault.
Before concluding anything about these PDBs, check they each still have a live
pod behind them:

```bash
kubectl -n storage get pdb | grep instance-manager
kubectl -n storage get pods -l longhorn.io/component=instance-manager -o wide
```

**What actually gates the drain** is Longhorn's own removal logic. With
`node-drain-policy: always-allow`, longhorn-manager deletes a node's
instance-manager PDB as soon as that node is unschedulable **AND** has **zero
attached engines**. Until then it logs, once per reconcile:

```
Node instance-manager-<hash> is marked unschedulable but removing <node> PDB
is blocked: some volumes are still attached InstanceEngines count N ...
```

So the drain is waiting for volumes to **detach**, not for a stuck PDB. Watch
the engine count fall to zero (substitute the node under upgrade):

```bash
kubectl -n storage get engines.longhorn.io -o json | python3 -c "
import sys,json
print(len([e for e in json.load(sys.stdin)['items']
           if e['spec'].get('nodeID')=='k8s-nuc14-02']))"
```

When it reaches `0`, Longhorn logs `Removing ... PDB since Node ... is marked
unschedulable`, the PDB disappears, the instance-manager is evicted, and the
drain completes within seconds. Confirmed on 2026-08-16 for both node 02 and
node 03: engines went 8 -> 0 in ~75s, the PDB self-deleted, and the drain
succeeded with **no manual intervention**.

**The real failure mode is a race, not a stale object.** The instance-manager
pod is bound with an explicit `spec.nodeName`, so it bypasses the scheduler
entirely and a cordon cannot stop Longhorn recreating it. Once the evicted
instance-manager finally terminates, Longhorn recreates it under the *same
name* ~1s later, which recreates its PDB. If the drain still has other pods to
clear at that moment, its next re-list finds the new instance-manager behind a
fresh `disruptionsAllowed: 0` PDB and can never converge, failing with:

```
error when waiting for pod "instance-manager-<hash>" in namespace "storage"
to terminate: context deadline exceeded
```

Whether this bites is **load-dependent** — it turns on how many engines and
pods the node still holds when the instance-manager is evicted — which is why
it has hit different nodes on different runs and looks non-deterministic. It is
not node-specific.

**If a drain does time out this way:** uncordon the node first (the cordon
itself is what blocks its instance-manager from settling), then delete the
`Pending` pods so the scheduler spreads the attach load across all nodes. Do
not wait it out — it does not self-resolve. Only if that fails should
`--drain=false` even be discussed, and never unattended.

#### Post-upgrade check: node cannot attach ANY Longhorn volume (stale iSCSI record)

**Seen on 2026-08-16 after the v1.13.8 roll, on node 03 only.** The node came
back `Ready` and Longhorn reported every volume healthy, but the node could not
attach a single Longhorn volume. It is easy to miss, because the scheduler
simply places volume-backed pods on the other two nodes and the cluster *looks*
green — the only visible symptom was one pod stuck in `ContainerCreating` with
its volume cycling `attaching` -> engine dies -> `Detached` -> retry.

**Detection — always run this after the last node:**

```bash
# Volumes attached per node. A node showing 0 (while others show dozens)
# and holding no volume-backed pods is the smoking gun.
kubectl get volumes -n storage -o custom-columns=NODE:.status.currentNodeID \
  --no-headers | sort | uniq -c
```

The instance-manager on the affected node logs, repeatedly:

```
Failed to startup frontend ... iscsiadm -m node -T iqn.2019-10.io.longhorn:<vol> -p <ip> -o show
iSCSI ERROR: Unknown parameter name node.session.conn_reopen_log_freq
iSCSI ERROR: config file /var/lib/iscsi/nodes/iqn.2019-10.io.longhorn:<OTHER-volume>/<ip>,3260,1/default invalid.  exit status 7
```

**Cause.** `iscsiadm` parses *every* record under `/var/lib/iscsi/nodes/` before
acting on any target. One record containing a key the node's current
libopeniscsiusr does not recognise (`node.session.conn_reopen_log_freq`) makes
iscsiadm exit 7 for **all** targets on that node. Note the failing record names
a *different, unrelated* volume than the one you are trying to attach — do not
chase the volume in the pod's error, chase the one named in the `config file
... invalid` line.

**Why only one node.** Records under `nodes/` are (re)written when a volume
attaches. On 2026-08-16 the counts were exactly `39 / 40 / 1` records against
`39 / 40 / 1` attached volumes — nodes 01 and 02 each re-attached ~40 volumes
after their reboots, which rewrote every record in the current format. Node 03
came back holding records for volumes that had since moved elsewhere, so nothing
ever rewrote them and they stayed in the old format. **Any node that reboots
while holding records for volumes it no longer owns is exposed.** A node whose
record count far exceeds its attached-volume count is the tell. (5 of node 03's
6 records were poisoned, not just one — check them all, don't stop at the first.)

**Inspect (read-only, no workload needed) — the easy way:**

```bash
talosctl -n <node-ip> list /var/lib/iscsi/nodes
talosctl -n <node-ip> read /var/lib/iscsi/nodes/<target>/<portal>/default | grep conn_reopen
```

**Fix.** Remove only the unparseable records under `/var/lib/iscsi/nodes/`.
These are client-side connection records; Longhorn recreates them on the next
attach, so removal is safe and needs no GitOps change.

> **Do not reach for a plain `hostPath: /var/lib/iscsi` pod — it does not work
> here.** Although `talosctl` shows `/var/lib/iscsi` as a normal directory on the
> host root, the kubelet's hostPath admission check fails it
> (`hostPath type check failed: /var/lib/iscsi is not a directory`), because the
> directory is owned by the `ext-iscsid` extension's mount namespace. Use a pod
> with `hostPID: true` reaching it via `/proc/<iscsid-pid>/root/var/lib/iscsi`
> (verified working), or stay read-only with `talosctl read` above.

Pre-flight before deleting any record: confirm the volumes those records name are
attached on *other* nodes (or gone), and that `iscsiadm -m session` reports no
active session for them. Then verify by re-running the attached-per-node count
above and confirming the node now holds a volume.

**Do not** reboot, cordon, drain, or reset the node for this, and do not delete
any PV/PVC/Longhorn Volume or Replica — it is a host-state file problem only.

#### Host-state issue 2 — leaked kubelet pod directory, endless unmount retry

**Symptom.** One node's kubelet retries an unmount every ~2m2s, forever, for a
pod UID that no longer exists, failing with `directory not empty`:

```
UnmountVolume.TearDown failed for volume "..." pod "<uid>" :
  ... failed to remove mount point /var/lib/kubelet/pods/<uid>/volumes/kubernetes.io~csi/<vol>/mount:
  directory not empty
```

Seen 2026-08-16 on `k8s-nuc14-01` for a retired Nextcloud pod whose SMB PV
pointed at `192.168.31.230` — the NAS address on **Servers VLAN 10, retired
2026-06-07**. Pre-existing, not caused by the Talos roll. It is log noise, not
data risk — but see the trap below before "just deleting the directory".

**Enumerate every volume in the loop before acting — there is usually more than
one.** The brief that opened this said "an SMB PV"; the pod UID was actually
retrying **two** volumes on an alternating cycle, and the second was a **live,
healthy, attached Longhorn RWX volume** (`nextcloud-config`). Grep the whole
loop, not the first message:

```bash
mise exec -- talosctl -n <node-ip> logs kubelet --tail 400 \
  | grep '<pod-uid>' | grep -o 'volumeName:[^ ]*' | sort -u
```

**Pre-flight (all read-only, no workload needed):**

```bash
UID=<pod-uid>; N=<node-ip>
kubectl get pods -A -o json | jq -r ".items[]|select(.metadata.uid==\"$UID\")"   # must be empty
mise exec -- talosctl -n $N read /proc/mounts | grep -c "$UID"                     # must be 0
mise exec -- talosctl -n $N read /proc/$(pgrep-kubelet)/mounts | grep -c "$UID"    # kubelet ns, must be 0
mise exec -- talosctl -n $N list -lr /var/lib/kubelet/pods/$UID/volumes
```

Two checks decide whether it is genuinely orphaned:

1. **Nothing mounted underneath** — check the **host** namespace *and* the
   **kubelet's own** (`/proc/<kubelet-pid>/mounts`; find the pid with
   `talosctl ps | grep -w kubelet`). Sanity-check the grep by confirming the
   kubelet ns *does* show a mount you know is live, so a zero is a real zero and
   not a broken query.
2. **Stub vs. real data** — an orphaned mountpoint stub is root:root, 6-byte
   (empty) subdirs with a frozen mtime. The live volume's staging mount is
   app-owned (e.g. `0:33`), 4096-byte dirs, has `lost+found`, and an mtime that
   advances while you watch. Compare them side by side with `talosctl list -l`
   before believing either.

For any **live** volume caught in the loop, confirm it has **no live consumer on
that node** (`kubectl get pods --field-selector spec.nodeName=<node> -o json`,
match `spec.volumes[].persistentVolumeClaim.claimName`). RWX Longhorn volumes
routinely show `currentNodeID` = the node running their **share-manager**, which
is *not* the same as having a consumer there — do not read `currentNodeID` as
"in use here".

> **Trap — do NOT `rm -rf` the pod directory.** Deleting it removes the
> `vol_data.json` files, which is what the CSI unmounter loads *first*. The
> retry then fails earlier, in `UnmountVolume.NewUnmounter`, **before** the
> operation is registered with `nestedpendingoperations` — so it never gets a
> backoff. Measured on 2026-08-16: the loop went from ~2 messages per 2 minutes
> to **~230 messages per minute**, a ~230x amplification, and kubelet's
> in-memory actual-state entry can then never be cleared because the teardown
> can never complete. Removing the directory makes this strictly worse.

**Fix — let kubelet finish its own teardown.** The blocker is only that
`mount/` is a non-empty stub, so kubelet's final `rmdir` fails. Recreate the
volume dir with its `vol_data.json` and an **empty** `mount/`:

```yaml
# hostPID pod pinned with nodeName: <node>, privileged, image with GNU coreutils
B=/proc/1/root/var/lib/kubelet/pods/<uid>/volumes/kubernetes.io~csi
mkdir -p "$B/<vol>/mount"                 # EMPTY - this is the whole fix
cat > "$B/<vol>/vol_data.json" <<'J'
{"attachmentID":"...","driverName":"...","nodeName":"...","specVolID":"...","volumeHandle":"...","volumeLifecycleMode":"Persistent"}
J
```

Capture `vol_data.json` verbatim with `talosctl read` **before** touching
anything — it is the only copy, and you cannot reconstruct `attachmentID` from
the API. Confirm both CSI node plugins are `Running` on that node first, or the
teardown RPCs have nobody to answer them.

Kubelet then completes `NodeUnpublish` + `NodeUnstage`, removes the directory
itself, and drops the actual-state entry. Success looks like this — kubelet, not
you, logging the cleanup:

```
{"caller":"kubelet/kubelet_volumes.go:161","msg":"Cleaned up orphaned pod volumes dir","podUID":"<uid>"}
```

Verify by re-grepping the UID and confirming the **newest** occurrence predates
that line, waiting out **at least two** 2m2s intervals. Count occurrences
per-minute rather than totals — the kubelet ring buffer keeps the historical
burst and a raw `grep -c` will look unchanged long after the loop has stopped.

Expect the node's now-unreferenced staging mount to be unstaged as part of the
teardown; that is correct, and consumers on other nodes are unaffected (they
hold their own staging mounts). **Do not** reboot, drain, or restart kubelet for
this, and do not touch the live `globalmount` path or anything under
`/var/lib/longhorn`.

### Step 10 — Re-enable OTBR

```bash
# Edit kubernetes/apps/home-automation/kustomization.yaml
# Uncomment the ./otbr/ks.yaml line
```

Change:
```yaml
 - ./node-red/ks.yaml
 # otbr disabled: ...
 # - ./otbr/ks.yaml
 - ./scrypted-nvr/ks.yaml
```

To:
```yaml
 - ./node-red/ks.yaml
 - ./otbr/ks.yaml
 - ./scrypted-nvr/ks.yaml
```

```bash
git add kubernetes/apps/home-automation/kustomization.yaml
git commit -m "Re-enable OTBR after Talos v1.12.6 upgrade (CONFIG_IPV6_MROUTE=y)"
git push
```

---

## 5) Examples

### Example A: Full upgrade path (happy path)

```bash
cd /Users/mu/code/cberg-home-nextgen
# Edit files per sections 1-6 above
mise exec -- task talos:generate-config
git add kubernetes/bootstrap/talos/ && git commit -m "Talos upgrade + perf tuning" && git push
mise exec -- task talos:upgrade-node IP=192.168.55.11  # wait for Ready + healthy replicas
mise exec -- task talos:upgrade-node IP=192.168.55.12  # wait
mise exec -- task talos:upgrade-node IP=192.168.55.13  # wait
mise exec -- task talos:upgrade-k8s
# Re-enable OTBR in home-automation/kustomization.yaml
```

### Example B: Upgrade single node (recovery / one at a time)

```bash
# Override the installer image if needed
mise exec -- task talos:upgrade-node IP=192.168.55.11 IMAGE=factory.talos.dev/installer/<hash>:v1.12.6
```

---

## 6) Verification Tests

### Test 1: Node running Talos v1.12.6

```bash
mise exec -- talosctl version --nodes 192.168.55.11,192.168.55.12,192.168.55.13 --short
```

**Expected**: Three `Tag: v1.12.6` lines.

**If failed**: Check `task talos:upgrade-node` output for errors. Node may need reboot with `talosctl reboot --mode force -n <ip>`.

### Test 2: Kernel command-line contains new args

```bash
mise exec -- talosctl read /proc/cmdline -n 192.168.55.11
```

**Expected**: Contains `intel_iommu=on`, `iommu=pt`, `mitigations=off`, `i915.enable_guc=3`, `init_on_alloc=0`, `apparmor=0`.

**If failed**: `machine-intelgpu.yaml` not in `talconfig.yaml` patches list, or node not yet upgraded (kernel args only apply after install/upgrade, not runtime apply).

### Test 3: `CONFIG_IPV6_MROUTE` is set

```bash
mise exec -- talosctl read /proc/config.gz -n 192.168.55.11 | gunzip | grep IPV6_MROUTE
```

**Expected**:
```
CONFIG_IPV6_MROUTE=y
CONFIG_IPV6_MROUTE_MULTIPLE_TABLES=y
CONFIG_IPV6_PIMSM_V2=y
```

**If failed**: Node still on old Talos kernel (6.12). Re-run upgrade.

### Test 4: New sysctls active

```bash
for key in net.ipv4.tcp_congestion_control net.core.default_qdisc net.netfilter.nf_conntrack_max vm.max_map_count fs.file-max; do
  val=$(mise exec -- talosctl read /proc/sys/$(echo $key | tr . /) -n 192.168.55.11 2>/dev/null)
  echo "$key = $val"
done
```

**Expected**:
```
net.ipv4.tcp_congestion_control = bbr
net.core.default_qdisc = fq
net.netfilter.nf_conntrack_max = 1048576
vm.max_map_count = 262144
fs.file-max = 2097152
```

**If failed**: Sysctl rejected (typo or wrong format), or node hasn't re-applied config. Check `talosctl dmesg -n <ip> | grep sysctl`.

### Test 5: Kubelet reservations applied

```bash
mise exec -- kubectl describe node k8s-nuc14-01 | grep -A2 "Allocatable:"
```

**Expected**: Allocatable CPU ~17000m (18000m − 1000m reservation), Memory ~60 GiB (62 − 2 GiB).

**If failed**: Kubelet extraConfig not parsed. Check `talosctl service kubelet status -n <ip>`.

### Test 6: RPS mask applied

```bash
mise exec -- talosctl read /sys/class/net/enp86s0/queues/rx-0/rps_cpus -n 192.168.55.11
```

**Expected**: `3ffff` (not `ffff`).

**If failed**: Udev rule didn't run. Run manually: `echo 3ffff | tee /sys/class/net/*/queues/rx-*/rps_cpus` via toolbox pod.

### Test 7: OTBR running after re-enable

```bash
mise exec -- kubectl get pods -n home-automation -l app.kubernetes.io/name=otbr
mise exec -- kubectl logs -n home-automation -l app.kubernetes.io/name=otbr --tail=20 | grep -E "InitMulticast|backbone|otbr-agent"
```

**Expected**: Pod `Running 1/1`, no `InitMulticastRouterSock() Protocol not available` errors, `otbr-agent` active.

**If failed**: Confirm `CONFIG_IPV6_MROUTE=y` (Test 3). If kernel option missing, OTBR can't be re-enabled — Talos didn't actually upgrade.

### Test 8: Longhorn volumes healthy after rolling upgrade

```bash
mise exec -- kubectl get volume -n storage -o json | python3 -c "
import sys,json
vs = json.load(sys.stdin)['items']
degraded = [v['metadata']['name'] for v in vs if v['status'].get('robustness') != 'healthy']
print(f'Degraded volumes: {len(degraded)}')
for v in degraded[:10]: print(f'  - {v}')"
```

**Expected**: `Degraded volumes: 0`. Rebuild time: 10-15 min per node.

**If failed**: Wait longer (replicas are rebuilding). If stuck > 30 min, check Longhorn UI and replica CR status.

### Test 9: Zero Prometheus alerts

```bash
mise exec -- kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 &
sleep 2
curl -s http://localhost:9090/api/v1/alerts | python3 -c "
import sys,json
a=[x for x in json.load(sys.stdin)['data']['alerts'] if x['state']=='firing' and x['labels']['alertname'] not in ('Watchdog','InfoInhibitor')]
print(f'Firing alerts: {len(a)}')
for x in a: print(f'  - {x[\"labels\"][\"alertname\"]}: {x[\"labels\"].get(\"pod\",\"-\")}')"
kill %1 2>/dev/null
```

**Expected**: `Firing alerts: 0`.

**If failed**: See section 7 Troubleshooting.

---

## 7) Troubleshooting

| Symptom | Likely Cause | First Fix |
|---------|--------------|-----------|
| `task talos:upgrade-node` fails with "no config" | `talhelper genconfig` not run after talconfig edit | Run `talhelper genconfig`, commit, re-run upgrade |
| Kernel cmdline missing new args after upgrade | `install.extraKernelArgs` only applies at install time; node kept old boot | Run `talosctl upgrade` with `--preserve=false` to force reinstall |
| Node stuck in `NotReady` after upgrade | Kubelet can't start (misconfigured `extraConfig`) | `talosctl service kubelet status -n <ip>`, check validation errors |
| Longhorn volumes degraded > 30 min | Replica rebuild queue saturated or engine image mismatch | Check `kubectl get engineimage -n storage`, ensure all healthy. Increase `concurrent-replica-rebuild-per-node-limit` if needed |
| OTBR still crashing with `InitMulticastRouterSock` | Node didn't actually upgrade (kernel still 6.12) | Verify with Test 3. Re-run upgrade-node with force reboot |
| sysctl rejected at boot | Unknown parameter in new kernel version | `talosctl dmesg -n <ip> \| grep sysctl`. Remove unknown keys |
| `intel_iommu=on` causes boot failure | Rare firmware/BIOS incompatibility | Remove `intel_iommu=on` and `iommu=pt` from intelgpu patch, regenerate config |
| Elasticsearch crashes with `max virtual memory` error | `vm.max_map_count` not applied | Confirm sysctl is active (Test 4). ES needs at least 262144 |
| BBR not active (`tcp_congestion_control` still cubic) | `CONFIG_TCP_CONG_BBR` not built in | Check `/proc/sys/net/ipv4/tcp_available_congestion_control`. Talos v1.12 kernel has BBR; v1.11 may be module-only |

```bash
# Quick debug commands
mise exec -- talosctl dmesg -n 192.168.55.11 | tail -50
mise exec -- talosctl service kubelet status -n 192.168.55.11
mise exec -- talosctl get machineconfig -n 192.168.55.11 -o yaml | grep -A20 extraKernelArgs
```

---

## 8) Diagnose Examples

### Diagnose Example 1: Upgrade didn't change kernel cmdline

```bash
# Check what the config says vs. what the kernel uses
diff <(mise exec -- talosctl get machineconfig -n 192.168.55.11 -o yaml | grep -A15 extraKernelArgs) \
     <(mise exec -- talosctl read /proc/cmdline -n 192.168.55.11 | tr ' ' '\n' | sort)
```

**Expected**: Cmdline contains every arg in `extraKernelArgs`.

**If unclear**: The node boots from its installed image; `install.extraKernelArgs` only affects new installs/upgrades. Force reinstall:
```bash
mise exec -- talosctl upgrade --nodes 192.168.55.11 --image factory.talos.dev/installer/<hash>:v1.12.6 --preserve=false
```

### Diagnose Example 2: Longhorn replicas stuck rebuilding

```bash
# Find replicas on the upgraded node
mise exec -- kubectl get replica -n storage -o custom-columns=NAME:.metadata.name,NODE:.spec.nodeID,STATE:.status.currentState | grep k8s-nuc14-01

# Check instance manager status
mise exec -- kubectl get instancemanager -n storage | grep nuc14-01
```

**Expected**: All replicas on node → `running`, instance managers → `running`.

**If unclear**: Check Longhorn manager logs:
```bash
mise exec -- kubectl logs -n storage -l app=longhorn-manager --since=30m | grep -iE "error|rebuild|fail"
```

### Diagnose Example 3: OTBR still failing after upgrade

```bash
# 1. Confirm kernel has mroute
mise exec -- talosctl read /proc/config.gz -n 192.168.55.13 | gunzip | grep IPV6_MROUTE
# Expected: CONFIG_IPV6_MROUTE=y

# 2. Check OTBR agent logs
mise exec -- kubectl logs -n home-automation -l app.kubernetes.io/name=otbr --tail=30 | grep -iE "init|mroute|backbone|error"
# Expected: No "InitMulticastRouterSock" or "Protocol not available"

# 3. Check pod events
mise exec -- kubectl describe pod -n home-automation -l app.kubernetes.io/name=otbr | tail -30
```

**Expected**: OTBR pod `Running 1/1`, mDNS service active, Thread backbone initialized.

**If unclear**: OTBR image may have other issues unrelated to mroute. Try without `BACKBONE_IF` env var to isolate.

---

## 9) Health Check

Run weekly or after any cluster change:

```bash
# Version consistency across nodes
mise exec -- talosctl version --nodes 192.168.55.11,192.168.55.12,192.168.55.13 --short | grep Tag | sort -u

# All kustomizations applied
mise exec -- flux get kustomizations -A | grep -cv "True"  # should print 1 (just the header)

# All Longhorn volumes healthy
mise exec -- kubectl get volume -n storage -o json | python3 -c "
import sys,json
n=sum(1 for v in json.load(sys.stdin)['items'] if v['status'].get('robustness')!='healthy')
print(f'Unhealthy: {n}')"

# No Prometheus alerts
mise exec -- bash -c 'kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 &>/dev/null &
sleep 2
curl -s http://localhost:9090/api/v1/alerts | python3 -c "
import sys,json
a=[x for x in json.load(sys.stdin)[\"data\"][\"alerts\"] if x[\"state\"]==\"firing\" and x[\"labels\"][\"alertname\"] not in (\"Watchdog\",\"InfoInhibitor\")]
print(f\"Firing: {len(a)}\")"
kill %1 2>/dev/null'
```

**Expected**:
- 1 unique Tag line (all on v1.12.6)
- 1 line from flux kustomizations grep (just header)
- `Unhealthy: 0`
- `Firing: 0`

---

## 10) Security Check

After the upgrade, verify that performance-vs-security trade-offs are as intended:

```bash
# 1. Confirm mitigations are intentionally off
mise exec -- talosctl read /proc/cmdline -n 192.168.55.11 | grep mitigations
# Expected: mitigations=off (intentional for home-lab perf)

# 2. Confirm SOPS-encrypted configs haven't leaked
head -20 kubernetes/bootstrap/talos/clusterconfig/kubernetes-k8s-nuc14-01.yaml | grep -E "sops:|ENC\["
# Expected: Sops metadata present (file is encrypted)

# 3. Confirm no new privileged pods created
mise exec -- kubectl get pods -A -o json | python3 -c "
import sys,json
pods=[p for p in json.load(sys.stdin)['items'] for c in p['spec'].get('containers',[]) if c.get('securityContext',{}).get('privileged')]
print(f'Privileged pods: {len(pods)}')"
# Expected: same count as before upgrade (baseline 6)

# 4. Verify sops-age key still valid for Flux
mise exec -- kubectl get secret -n flux-system sops-age -o jsonpath='{.data}' | wc -c
# Expected: non-zero (secret exists)

# 5. Run security-check runbook
mise exec -- python3 runbooks/security-check.py
```

**Expected**:
- `mitigations=off` present (intentional)
- clusterconfig files show SOPS encryption headers
- Privileged pod count unchanged from baseline
- Security check runbook completes with no new criticals

---

## 11) Rollback Plan

Talos supports rolling back the installed image. **Longhorn replicas remain on the old version during rollback** so data is safe.

### 11.1 Single-node rollback (during upgrade)

```bash
# Check previous image
mise exec -- talosctl get machinestatus -n 192.168.55.11 -o yaml | grep image

# Rollback to previous
mise exec -- talosctl rollback --nodes 192.168.55.11
```

> **WARNING — `talosctl rollback` is UNDRAINED (hard reboot).** In Talos v1.14.2
> `Server.Rollback` runs `SequenceReboot`, whose phases are `StopAllPods → preShutdown →
> stopAll → reboot` — there is no `CordonAndDrainNode` phase (that exists only in the
> `Upgrade` and `Shutdown` sequences; `internal/app/machined/pkg/runtime/v1alpha1/v1alpha1_sequencer.go`).
> On a `Ready` node it kills Longhorn engines un-migrated and bypasses every PDB. Therefore:
> - **Node `Ready`:** drain first (`kubectl drain` with the same instance-manager PDB wait as a
>   normal upgrade, §9), or — preferred — downgrade with a drained upgrade to the previous
>   image: `talosctl -n <ip> upgrade --image factory.talos.dev/installer/<schematic>:<previous-tag>`
>   (not `task talos:upgrade-node`, which reads the already-bumped `talosVersion`).
> - **Node `NotReady`** (kubelet/CRI never came up — nothing to drain): bare `talosctl rollback`
>   is acceptable; treat it as a hard reboot and budget a full Longhorn recovery (§14.4) for it.

### 11.2 Full cluster rollback

```bash
# Revert the Talos upgrade commit
cd /Users/mu/code/cberg-home-nextgen
git log --oneline -10 kubernetes/bootstrap/talos/
git revert <upgrade-commit-sha>
mise exec -- task talos:generate-config
git add kubernetes/bootstrap/talos/
git commit -m "Rollback Talos upgrade"
git push

# Re-upgrade each node to old version
mise exec -- task talos:upgrade-node IP=192.168.55.11  # uses old talconfig
mise exec -- task talos:upgrade-node IP=192.168.55.12
mise exec -- task talos:upgrade-node IP=192.168.55.13
mise exec -- task talos:upgrade-k8s  # roll back K8s too
```

### 11.4 etcd disaster recovery from the Step 0.4 snapshot

Use ONLY when etcd has lost quorum permanently (not for a single broken node — that is
§11.1). Upstream procedure: Talos docs, "Disaster Recovery" (etcd). Operator-present only.

```bash
# 1. on every control-plane node, confirm etcd is not running / not healthy
mise exec -- talosctl -n <ip> service etcd
# 2. wipe the broken etcd state on each control-plane node. EPHEMERAL holds /var/lib/etcd
#    AND — on this cluster — /var/lib/longhorn (Longhorn disk path, on the ~1 TB EPHEMERAL
#    partition nvme0n1p6; measured 2026-09-26 via `talosctl get volumestatus` + the
#    Longhorn node's spec.disks). THIS WIPE DESTROYS EVERY LONGHORN REPLICA ON THAT NODE.
#    Doing it on all three nodes means restoring every volume from the off-site Longhorn
#    backups afterwards (docs/sops/backup.md, docs/sops/disaster-recovery.md).
#    Operator decision only; never inside a normal window.
mise exec -- talosctl -n <ip> reset --graceful=false --reboot --system-labels-to-wipe=EPHEMERAL
# 3. wait until `talosctl -n <ip> service etcd` reports state Preparing on all nodes, then
#    bootstrap ONE node from the snapshot (a real snapshot: no --recover-skip-hash-check)
mise exec -- talosctl -n <one-ip> bootstrap --recover-from=$SCR/etcd-pre-roll.db
# 4. the other members rejoin on their own; verify
mise exec -- talosctl -n 192.168.55.11,192.168.55.12,192.168.55.13 etcd status
```

A snapshot from before the roll rewinds the cluster to that moment: any object created
during the window is lost and Flux re-applies git on top. That is the intended trade.

### 11.3 Disable OTBR again if mroute broken

If v1.12.6 somehow still doesn't fix OTBR, comment it back out:

```bash
# Edit kubernetes/apps/home-automation/kustomization.yaml
# - ./otbr/ks.yaml  →  # - ./otbr/ks.yaml
git add kubernetes/apps/home-automation/kustomization.yaml
git commit -m "Re-disable OTBR (mroute issue persists)"
git push
```

---

## 12) References

### Related SOPs
- `docs/sops/etcd.md` — etcd latency thresholds, leader-change triage (pattern (ii)), defrag, snapshot/restore, shared-NVMe contention.
- `docs/sops/home-assistant-updates.md` — **run its post-restart checklist after every rolling reboot**: HA reinstalls HACS requirements on each boot (certifi/EBUSY class failures) and restarts tend to wedge the HmIP cloud session.

### Official Talos documentation
- [Talos v1.12.0 release notes](https://github.com/siderolabs/talos/releases/tag/v1.12.0) — What's new, kernel 6.18, K8s 1.35
- [Talos v1.12.6 release notes](https://github.com/siderolabs/talos/releases/tag/v1.12.6) — Latest patch
- [Talos performance tuning (v1.12)](https://docs.siderolabs.com/talos/v1.12/configure-your-talos-cluster/system-configuration/performance-tuning) — Official perf guide
- [Talos performance tuning (v1.11)](https://docs.siderolabs.com/talos/v1.11/configure-your-talos-cluster/system-configuration/performance-tuning) — Current version
- [Talos upgrade guide](https://www.talos.dev/v1.12/talos-guides/upgrading-talos/)
- [Talos discussion #12313: conntrack table full](https://github.com/siderolabs/talos/discussions/12313) — Why we tune conntrack
- [Talos issue #8332: kube-proxy IPVS + externalIP](https://github.com/siderolabs/talos/issues/8332) — Why kube-proxy is disabled
- [siderolabs/pkgs kernel config (main)](https://raw.githubusercontent.com/siderolabs/pkgs/main/kernel/build/config-amd64) — Kernel options (v1.12+)
- [siderolabs/pkgs kernel config (v1.11.0)](https://raw.githubusercontent.com/siderolabs/pkgs/v1.11.0/kernel/build/config-amd64) — Kernel options (v1.11)

### Community Talos homelab repos (pattern sources)
- [tyriis/home-ops](https://github.com/tyriis/home-ops/blob/main/talos/utility/talconfig.yaml) — Source for most kernel args (`mitigations=off`, `init_on_alloc=0`, `intel_iommu=on`, `iommu=pt`, `apparmor=0`, `security=none`, `talos.auditd.disabled=1`), `tcp_fastopen`, `serializeImagePulls: false`
- [marcolongol/homelab-cluster](https://github.com/marcolongol/homelab-cluster/blob/main/talos/patches/global/machine-sysctls.yaml) — Source for BBR, conntrack sizing, TCP keepalives, file descriptors, pid_max, vm/swappiness/vfs_cache_pressure
- [onedr0p/cluster-template](https://github.com/onedr0p/cluster-template) — General structure and `cluster.sample.yaml` patterns

### Tuning guides (external)
- [OneUptime: Tune Kernel Parameters on Talos](https://oneuptime.com/blog/post/2026-03-03-tune-kernel-parameters-on-talos-linux/view)
- [OneUptime: Tune Network Performance on Talos](https://oneuptime.com/blog/post/2026-03-03-tune-network-performance-on-talos-linux/view)
- [OneUptime: Configure Extra Kernel Arguments](https://oneuptime.com/blog/post/2026-03-03-configure-extra-kernel-arguments-in-talos-linux/view)
- [OneUptime: Set Machine Sysctls](https://oneuptime.com/blog/post/2026-03-03-set-machine-sysctls-in-talos-linux/view)
- [OneUptime: Kernel Module Parameters](https://oneuptime.com/blog/post/2026-03-03-set-machine-kernel-module-parameters-in-talos-linux/view)
- [OneUptime: Talos on Intel NUC](https://oneuptime.com/blog/post/2026-03-03-set-up-talos-linux-on-intel-nuc/view)

### Kernel and GPU references
- [Intel GuC/HuC firmware guide](https://gist.github.com/Brainiarc7/aa43570f512906e882ad6cdd835efe57) — `i915.enable_guc=3` rationale
- [Intel GuC/HuC PDF](https://cdrdv2-public.intel.com/609249/609249-final-enabling-intel-guc-huc-advanced-gpu-features-v1-1-1.pdf) — Official Intel doc
- [Arch Wiki: Intel graphics](https://wiki.archlinux.org/title/Intel_graphics) — i915 driver tuning
- [drm/i915 kernel docs](https://docs.kernel.org/gpu/i915.html) — Upstream driver reference
- [Phoronix: GuC firmware for ADL-P](https://www.phoronix.com/news/GuC-Firmware-ADL-P-Linux-5.19) — Context for `enable_guc=3`

### Kubernetes references
- [Using sysctls in a Kubernetes Cluster](https://kubernetes.io/docs/tasks/administer-cluster/sysctl-cluster/) — Allowed safe sysctls
- [Kubelet config (v1beta1)](https://kubernetes.io/docs/reference/config-api/kubelet-config.v1beta1/) — `systemReserved`, `kubeReserved`, `maxParallelImagePulls`
- [Reserve Compute Resources](https://kubernetes.io/docs/tasks/administer-cluster/reserve-compute-resources/) — Rationale for node reservations

### Longhorn v2 (deferred, see section 12 Longhorn note)
- [Longhorn v2 data engine](https://longhorn.io/docs/1.11.1/v2-data-engine/) — Overview
- [Longhorn v2 prerequisites](https://longhorn.io/docs/1.11.1/v2-data-engine/prerequisites/) — Kernel modules, hugepages, CPU
- [Longhorn v2 features](https://longhorn.io/docs/1.11.1/v2-data-engine/features/) — Feature support matrix (still Tech Preview)

### Local repo files
- `runbooks/health-check.sh` — Post-upgrade verification
- `runbooks/security-check.py` — Security validation
- `runbooks/check-all-versions.py` — Talos version check (added in session 2026-04-11)
- `docs/sops/longhorn.md` — Longhorn storage SOP (replica concepts)
- `docs/sops/backup.md` — Backup verification procedure
- `kubernetes/bootstrap/talos/talconfig.yaml` — Source of truth
- `kubernetes/bootstrap/talos/patches/global/` — All performance patches

### Longhorn v2 note (deferred)

Longhorn v2 data engine is **not** part of this upgrade. Kernel support is already present in v1.11 (NVMe TCP, VFIO PCI, UIO), but v2 is still Technical Preview in Longhorn v1.11.1 and is missing:
- Online replica rebuilding
- Replica count adjustment
- RWX access mode

Re-evaluate when Longhorn v2 reaches GA. Prerequisites to add at that time:
- `hugepages=1024` kernel arg (2 GiB of 2 MiB pages per node)
- Preload kernel modules: `vfio_pci`, `uio_pci_generic`
- Enable `v2-data-engine: true` in Longhorn Helm values
- Reserve 1 CPU per node for `spdk_tgt` polling (already set via `data-engine-cpu-mask: 0x1`)

### CPU governor decision

`cpufreq.default_governor=performance` was considered and **rejected**. Reason: NUC14 `intel_pstate` with `powersave` governor + `balance_performance` EPP already ramps up quickly on demand, and the `performance` governor would add ~3-4 W/node at idle (~10 W/cluster, ~€30-100/year). Current cluster load is 5-9% CPU; no throughput problem exists.

If a latency-sensitive workload later demands it, prefer `intel_idle.max_cstate=1` as a targeted change (lower idle power cost, fixes wake-up latency).

---

## 13) Stage A → Stage B path (v1.11.0 → v1.13.0)

> **Status:** Executed 2026-04-30. Cluster is now on Talos `v1.13.0` + Kubernetes `v1.36.0`. The single-step path in sections 1–12 above remains the canonical reference for one-minor upgrades; this section documents the actual two-stage traversal that crosses **two** minor versions and the lessons learned.

### 13.1 Strategy & rationale

Talos enforces single-minor traversal — there is no supported direct path from `v1.11.x → v1.13.x`. The same constraint applies to Kubernetes (`v1.34 → v1.36` must go through `v1.35`). The cluster therefore upgraded in two stages, back-to-back inside one maintenance window:

| Stage | Talos | Kubernetes | Notes |
|-------|-------|------------|-------|
| A | `v1.11.0` → `v1.12.7` | `v1.34.x` → `v1.35.4` | Performance sweep from sections 2–6 was applied here. |
| B | `v1.12.7` → `v1.13.0` | `v1.35.4` → `v1.36.0` | Pure version bump. No new patches. |

**Mandatory settle gate between A and B**: ≥10 minutes with all Flux kustomizations `Ready`, all pods running, all Longhorn volumes `healthy`. If Stage B has to be deferred (suspect alerts, replica rebuild lag, or operator on-call constraints), `v1.12.7` is a safe long-term resting point — leave the cluster there and run Stage B in a follow-up window.

**Do not skip the gate.** Back-to-back `apply-config` cycles across all three nodes within a few minutes was observed to cause etcd churn → brief cluster `NotReady` (lesson #12 below).

### 13.2 Operational instructions (delta vs. sections 4–9)

The single-step procedure already covers regenerating configs, the rolling node upgrade, and `upgrade-k8s`. For the two-stage path, run that procedure **twice** with the following deltas:

#### Stage A — execute sections 1–9 as written, with three additions

1. The performance patches from sections 2–6 (sysctls, kubelet reservations, RPS mask, `machine-intelgpu.yaml`, `machine-udev.yaml`) are wired in during Stage A. Stage B does not touch them.
2. `machine-intelgpu.yaml` also wires the Longhorn v2 OS prerequisites (`hugepages=1024` kernel arg, plus `vfio_pci` and `uio_pci_generic` kernel modules). These are inert until Longhorn v2 is enabled but must be in the schematic from Stage A onward — re-doing the schematic mid-cycle is error-prone.
3. After Stage A passes Test 1–9 (section 6) and the settle gate has elapsed, proceed to Stage B in the same window.

#### Stage B — minimal config change, same rolling pattern

```yaml
# kubernetes/bootstrap/talos/talconfig.yaml
talosVersion: v1.13.0          # was v1.12.7
kubernetesVersion: v1.36.0     # was v1.35.4
```

Regenerate, commit, push, then run the same rolling upgrade (one node at a time, wait for Ready + Longhorn healthy between each) followed by `task talos:upgrade-k8s`. Re-run section 6 verification tests at the end.

#### Bumping the `talosctl` client

`talosctl` is roughly `n±1` compatible with the cluster. After Stage B the repo-pinned `talosctl 1.12.4` will succeed for `apply-config` against a `v1.13` cluster but **fails** on `upgrade-k8s` (lesson #6 below). Before Stage B's `upgrade-k8s` step, merge the Renovate PR that bumps `talosctl` to a `v1.13.x` client and run `mise install`. Re-run `mise exec -- talosctl version --short` to confirm the client is now `v1.13.x`.

### 13.3 Pitfalls and lessons learned (Stage A + Stage B)

The numbered items below are observed regressions or footguns from the actual run. They extend section 7 (Troubleshooting) — items there still apply, these are additional.

#### 1. `talosctl reboot --mode powercycle` stuck on node 03

`talosctl reboot --mode powercycle --nodes 192.168.55.13` returned successfully but `talosctl get machinestatus` reported `stage: rebooting` indefinitely; cri/etcd/kubelet/trustd never restarted. Observed twice during this upgrade, both times on `k8s-nuc14-03` only.

**Recovery:** re-issue `talosctl reboot --mode default --nodes 192.168.55.13 --wait`. The graceful default reboot completes and the node returns to `Ready`.

Full reproduction notes, dmesg, and analysis are in `docs/troubleshooting/talos-powercycle-stuck.md` — do not duplicate here.

#### 2. KSPP filters `install.extraKernelArgs` in v1.12+

In Talos `v1.12+`, kernel args set in `machine.install.extraKernelArgs` are silently dropped by the KSPP (Kernel Self-Protection Project) filter for any arg KSPP considers redundant or conflicting. Examples seen: `i915.enable_guc=3`, `intel_iommu=on`. Verify with:

```bash
mise exec -- talosctl read /proc/cmdline -n 192.168.55.11
```

If args are missing, **move them into the schematic itself** at https://factory.talos.dev (extension config / kernel args field in the schematic) rather than the install patch. The schematic-injected cmdline survives KSPP filtering.

#### 3. `grubUseUKICmdline` default flips on v1.12+

When kernel args are set via the schematic, the v1.12+ default for `install.grubUseUKICmdline` causes grub to override the schematic-injected cmdline. Fix:

```yaml
machine:
  install:
    grubUseUKICmdline: false
```

Set this explicitly any time you rely on schematic-side kernel args.

#### 4. JSON6902 patches in multi-doc machineconfig fail in v1.12+

The previously-working `admission-controller-patch.yaml` (a JSON6902 `op: add` injecting Pod Security Admission config into the kube-apiserver static pod manifest) breaks in `v1.12+`. The patch silently fails to apply, leaving PSA defaults in place.

**Resolution applied this cluster:** removed the JSON6902 patch entirely and switched to per-namespace PSA labels via kustomize patches. See:
- `kubernetes/flux/components/common/namespace.yaml` — base namespace template
- `patches:` blocks in each `kubernetes/apps/{namespace}/kustomization.yaml` (e.g. `kubernetes/apps/databases/kustomization.yaml`) — per-namespace PSA enforcement

#### 5. `talhelper` Go-template ate `$patch` and `$i`

`talhelper` runs the patch YAML through Go templating before handing it to Talos. Tokens like `$patch` (kustomize directive) and `$i` (shell variable in udev RUN) get interpreted as missing template vars and emit empty strings, breaking the patch. Quote them:

```yaml
# inside the udev RPS rule patch
RUN+="/bin/sh -c 'for i in /sys/...; do echo 3ffff > '$i'; done'"
# becomes (escaped for talhelper)
RUN+="/bin/sh -c 'for i in /sys/...; do echo 3ffff > '$$i'; done'"
```

Use `'$patch'` and `'$$i'` (or equivalent escaping) wherever a literal dollar-prefixed token appears in patch YAML.

#### 6. talosctl client compatibility window

`talosctl 1.12.4` against a `v1.13` cluster: `apply-config` works, `upgrade-k8s` fails. Cluster-side gRPC API contract changed.

**Rule of thumb:** keep the client within `n±1` of the cluster. Bump the Renovate `talosctl` PR before running `upgrade-k8s` against a freshly-bumped cluster.

#### 7. Drain rate-limiter errors during node 01 (Stage B)

During Stage B's first node (`k8s-nuc14-01`), the drain phase hit a rate-limiter error from the eviction API. Workaround applied:

```bash
mise exec -- task talos:upgrade-node IP=192.168.55.11 EXTRA_FLAGS="--drain=false"
```

Pods that would have been evicted by drain are subsequently evicted by `descheduler` and standard kubelet eviction once the node returns Ready. Longhorn replicas re-attach normally. Reserve `--drain=false` for the case where drain is itself the failure point — do not use it as a default.

#### 8. PV cascade-deleted despite `Retain` on backup-restore

When restoring a Longhorn volume from backup using the operator's `fromBackup` flow, an intermediate failure can cause the operator to delete the failed `Volume` CR **and** the bound `PersistentVolume` together — even when `reclaimPolicy: Retain` is set on the PV. This nullifies the documented expectation that `Retain` protects the PV.

**Resolution applied this cluster:** pre-create the `PersistentVolume` and `PersistentVolumeClaim` manifests pointing to the desired restored volume name, then create the Longhorn `Volume` CR from backup with that exact name. The PVC binds to the pre-existing PV instead of the operator generating a new one. This isolates the restore from the operator's PV lifecycle.

#### 9. Intel device-plugin operator `--devices` argument format

`--devices=gpu,npu` (single flag, comma-separated) crashes the `intel-device-plugin-operator` immediately on startup. Use one flag per device:

```yaml
controllerExtraArgs:
  - --devices=gpu
  - --devices=npu
```

#### 10. NPU plugin DaemonSet unscheduled — missing NFD label

`node-feature-discovery` does not auto-emit `intel.feature.node.kubernetes.io/npu=true` for Meteor Lake NPUs out of the box, which leaves the NPU plugin DaemonSet unscheduled. Add an explicit `NodeFeatureRule` matching PCI class `0x1200` + vendor `0x8086`:

- `kubernetes/apps/kube-system/node-feature-discovery/rules/intel-npu-device.yaml`

After NFD reconciles, `kubectl get nodes -L intel.feature.node.kubernetes.io/npu` shows the label and the plugin DaemonSet schedules normally.

#### 11. OTBR helmrelease hardcoded `replicas: 0`

Discovered during the post-Stage-A re-enable of OTBR: the helmrelease values had `replicas: 0` hardcoded from a previous incident. Setting the field back to `1` is required — uncommenting the kustomization entry is not sufficient.

#### 12. `apply-config` back-to-back caused etcd churn

Issuing `talosctl apply-config` against all three nodes within a few seconds (no per-node health gate) caused etcd leader election storms and a brief cluster `NotReady`. Always serial across nodes with a health gate (node `Ready` + etcd member healthy) between each `apply-config`.

```bash
mise exec -- kubectl get nodes
mise exec -- talosctl etcd members --nodes 192.168.55.11
# wait for full membership before touching the next node
```

#### 13. Hugepages cmdline lost after apply-config churn (node 02)

After the etcd-churn incident in #12, `k8s-nuc14-02` came back without `hugepages=1024` on `/proc/cmdline`. Re-upgrading the node with the same schematic restored it. Always verify per-node post-window:

```bash
for ip in 192.168.55.11 192.168.55.12 192.168.55.13; do
  echo "=== $ip ==="
  mise exec -- talosctl read /proc/cmdline -n $ip | tr ' ' '\n' | grep -E 'hugepages|i915|intel_iommu|mitigations'
  mise exec -- talosctl read /proc/meminfo -n $ip | grep HugePages_Total
done
```

**Expected per node:** `hugepages=1024` on cmdline, `HugePages_Total: 1024` in meminfo. Anything else means the node booted from an older install — re-run `task talos:upgrade-node` for that IP with the current schematic.

### 13.4 Verification (post Stage B)

Re-run section 6 tests with the updated expected values:

| Test | Expected after Stage B |
|------|-----------------------|
| Test 1 — Talos version | All three nodes report `Tag: v1.13.0` |
| Test 2 — `/proc/cmdline` | Contains all schematic-side args (#2 above) including `hugepages=1024` |
| Test 3 — `CONFIG_IPV6_MROUTE` | Still `=y` (kernel 6.18+) |
| Test 4 — sysctls | Unchanged from Stage A |
| Test 5 — kubelet reservations | Unchanged from Stage A |
| Test 6 — RPS mask | `3ffff` |
| Test 8 — Longhorn | `Degraded volumes: 0` |
| Test 9 — alerts | `Firing alerts: 0` |

Add the hugepages-per-node check from #13 above, plus:

```bash
mise exec -- kubectl version --short
# Server Version expected: v1.36.0
```

### 13.5 Rollback in two-stage mode

The single-step rollback in section 11 still applies, but with one nuance: rolling back **across two minor versions** (e.g. `v1.13.0 → v1.11.x`) is not supported in one operation. To unwind from a failed Stage B:

1. **Stop at v1.12.7.** Revert the Stage B commit only. `talosctl rollback --nodes <ip>` per node returns each to the v1.12.7 image (Talos keeps the previous installed image).
2. **Only continue rolling back to v1.11.x if Stage A also needs to be reverted.** This is a fresh full-window operation, not a hot rollback — replica rebuild on every node, K8s downgrade, full verification.

In practice, if Stage B fails: stop at `v1.12.7`, file the issue, plan Stage B retry for a later window. Do **not** chain a v1.13→v1.11 rollback inside the same window.

---

## 14) v1.13.10 → v1.14.1 roll (2026-09-27): lessons

> **Status:** Executed in `sun-attended:2026-09-27` (extended by the operator to ~12:00Z).
> Roll order `k8s-nuc14-03` (canary) → `k8s-nuc14-02` → `k8s-nuc14-01`. Config commit
> `cad2bd3f`; talosctl CLI pin (Renovate PR #212) merged LAST in `a6704ad6`; plan retired in
> `40ca20d6`. Result: 3× Ready on v1.14.1, kernel 6.18.51, containerd 2.3.5, kubelet v1.36.0
> unchanged, etcd 3.7.1 on all members (storage 3.7.0), Longhorn 93/93 healthy at 186
> replicas. The full executed plan, including the gate helpers (`etcdgate.py`, `etcdstat.py`,
> `lh_gate.py`, `nodegate.py`, `notready.py`, `alerts.py`), lives only in git history:
> `git show 40ca20d6^:runbooks/maintenance/plans/talos-1.14.1.md`. Reuse those helpers for
> the next roll instead of rewriting them. Findings: F-2cb2dbc9, F-b91ef6e5, F-59b12b2b,
> F-3625b9f6, F-e8bb3113, F-b7f34c39.

### 14.1 What v1.14 changes on upgrade (not opt-in)

| Change | Impact here |
|---|---|
| Installer published **only** by the Image Factory since v1.14.0 (`ghcr.io/siderolabs/installer` stopped) | Already on `factory.talos.dev`. The Renovate annotation on `talosVersion` was repointed to `github-releases/siderolabs/talos` in `cad2bd3f`. |
| etcd 3.6 → **3.7** | **One-way.** `talosctl rollback` reverts the boot partition only; it does not unwind etcd. Past the canary there is no clean revert — stop part-rolled or DR from the pre-roll snapshot (§11.4). |
| etcd + kube-apiserver minimum TLS 1.3 | No custom cipher suites here; no effect observed. |
| etcd default metrics port 2379 → 2383 | We set `listen-metrics-urls: http://0.0.0.0:2381` explicitly (`patches/controller/cluster.yaml`), so scraping is unaffected. Re-check if that patch is ever removed. |
| containerd 2.2.7 → 2.3.5, NRI enabled by default | No NRI consumer known. |
| `net.ipv4.conf.*.send_redirects=0` default | Automatic. |
| v1alpha1 Kubernetes/`sysctls`/`udev`/`files` fields deprecated (still honoured) | Only a `.machine.files is deprecated` warning. This is what breaks talhelper (§14.2). |
| Workload isolation (`SecurityProfileConfig`) is **opt-in** and breaks the in-tree iSCSI plugin | NOT enabled. Verify after every roll (§15.1 step 9). |

### 14.2 talhelper cannot render v1.14 configs — upgrade with the EXISTING configs

With `talosVersion: v1.14.1`, every talhelper release emits the 1.14 multi-document
Kubernetes/network docs on top of our v1alpha1 fields, and the machinery rejects the mix
(3.1.11: 3 errors; 3.1.17: 6 `already set in v1alpha1` errors for discovery, nameservers,
apiServer, controllerManager, scheduler, proxy). talhelper is end-of-life (3.1.17 is the last
release) and embeds only **alpha** 1.14 machinery, so its "might not be compatible" warning
fires on the version string forever.

**It was never on the roll's critical path.** `task talos:upgrade-node` runs
`talhelper gencommand upgrade`, which only prints `talosctl upgrade --image <factory>:<tag>`,
and Talos's `Upgrade()` handler takes the image from the request and **does not write the
machine config**. Each node keeps its live v1alpha1 config through the roll ("option B").

Procedure that worked:

1. Pull each node's live config into a mode-700 local scratch dir (never the repo, never a
   synced folder — it holds machine secrets). Name the resource ID: a node has **two**
   `MachineConfig` resource. **On v1.14 there is exactly ONE id, `v1alpha1`** — `persistent`
   returns NotFound on a healthy v1.14.1 node (measured 2026-10-01 on all three), so the old
   two-id `DIFFER` comparison (written for v1.13, where `persistent` held what the node boots
   from STATE) prints `DIFFER` on a healthy node and must not be used. Check
   `talosctl -n <ip> get machineconfig | awk 'NR>1{print $4}' | sort -u` (the ID column of the
   table; `-o json` is pretty-printed multi-line, so a per-line JSON parse fails): PASS = the
   single line `v1alpha1` (measured 2026-10-01 on .11). **Any extra id = a config is
   staged (e.g. `apply-config --mode staged`) → STOP.** Pull the config with
   `get machineconfig v1alpha1 -o yaml` (name the id; a bare get + a single-document YAML load
   leaves 0-byte files).
2. Validate each live config with the **target** talosctl client (downloaded into scratch,
   checksum verified — not the mise pin, which moves last):
   `talosctl-<target> validate --config live-<ip>.yaml --mode metal`, one exit code per node.
   Run a negative control (append a doc the validator must reject) so a validator that
   cannot fail is caught.
3. Bump `talosVersion` only, commit (Flux does not reconcile `kubernetes/bootstrap/talos/`),
   then `task talos:upgrade-node IP=<ip>` per node.
4. Merge the talosctl CLI pin PR **after the last node** (a client ahead of the servers is not
   "up to date"; F-9a58f400).

**History — consequences until the multi-doc migration (F-59b12b2b) landed 2026-10-04, plan `talconfig-multidoc-migration`:**
- `task talos:generate-config` **fails on `main`** — known and intended. Do not hand-patch
  around it and do not `apply-config` regenerated files.
- The gitignored local `clusterconfig/` files stay the v1.13.10-contract generation, which
  equals live. Any machine-config change (patch, sysctl, kernel arg) is blocked until then.
- The migration is its own reviewed plan, **due before 1.15**, and needs a **semantic diff
  against the live machineconfig**. A scratch trial on 2026-09-27 showed talhelper 3.1.17's
  auto-migration validates cleanly (`exit 0`) yet is NOT equivalent: it renames the etcd
  secretbox key (`key2` → `key1`) and drops the `identity` provider (**fatal if applied** —
  stored Secrets carry the key name), drops apiserver cert SANs, turns anonymous auth on for
  health endpoints, and enables `FilesystemTrimConfig` by default. Validation passing is not
  equivalence (`docs/sops/verification-contents-not-shape.md`).
- A fifth auto-migration default the plan refuses: `KubeAPIServerConfig` with `startupProbes`
  unset turns apiserver startup/liveness/readiness probes ON. They are anonymous `/livez`/`/readyz`
  requests; with anonymous auth off they get 401, and ~250s after start the kubelet kills the
  apiserver (CrashLoop on every node). The v1alpha1 shim kept them off, so the plan pins
  `startupProbes: false` in `patches/controller/kube-apiserver.yaml`.

### 14.3 Drain-driven etcd stalls and the pattern (ii) rule

**Observed:** during each node's drain the two **survivors** saw WAL fdatasync stalls — worst
1.8 s (canary) → 3.6 s → 7.3 s — and etcd leader elections, although the drained node was not
the leader. Cause: etcd, container images and Longhorn share one consumer NVMe per node
(no power-loss protection); a drain is a mass eviction plus Longhorn engine moves and replica
rebuilds plus a cold `kustomize-controller` re-extracting artifacts, all on the disks carrying
quorum. Mechanism and thresholds: `docs/sops/etcd.md`.

**Rule — pattern (ii).** An etcd leader change on the survivors that the rolled node's own
reboot does not explain (+1 is allowed only when the rolled node WAS the leader, and is
pre-recorded before the upgrade) = **STOP and triage**. The operator may continue ONLY when
ALL of these hold; otherwise stop part-rolled (a supported transient):

1. **No NIC carrier change** on any node — `node_network_carrier_changes_total{device=~"en.*"}`
   unchanged (+0) on the survivors across the drain. A carrier change means the network
   moved (switch, cabling, firmware push): not a Talos problem.
2. **Never leaderless** — `min_over_time(etcd_server_has_leader[15m]) = 1` on both survivors
   (a re-election, not a quorum loss).
3. **Slow fdatasync only inside the drain window, clean after** — worst 5m-p99 WAL fsync and
   backend commit back under 50 ms once the drain/rebuild finished.
4. `talosctl etcd status` clean on all three: one leader, no learner, empty ERRORS, raft index
   converged.

On 2026-09-27: canary accepted (operator option A), node 02 accepted under pattern (ii),
node 01's two changes are a RECORDED EXCEPTION because condition 2 could not be measured
(§14.5).

**Mandatory etcd gates for a roll** (all from the retired plan, all fail-closed):
- **Push freeze** on `main` for the window; `origin/main` must equal the recorded freeze SHA
  before every node (commit bursts drive the disk; see `docs/sops/etcd.md`). Suspend every
  `ImageUpdateAutomation` that pushes to `main` **and is not already suspended**: record the
  pre-state `(namespace, name, spec.suspend)` first, suspend only the `false`/unset rows, and at
  the end resume ONLY those — an automation that is `suspend: true` in git (e.g. both
  `absenty-image-updates`, 2026-10-01) is an operator hold, and a blanket resume overrides it.
  End-of-window PASS = resumed set `false` AND pre-suspended set still `true`. Do NOT suspend the `flux-system`
  GitRepository (source-controller storage is emptyDir; a suspended source loses its artifact
  when a drain moves that pod).
- **Pre-start:** worst 5m-p99 WAL fsync and backend commit < 50 ms over 1 h, no unexplained
  leader change in 2 h, `kustomize-controller` writes < 5 MB/s over 10 min, and < 6 leader
  changes in 24 h (≥ 6 with no reboots = etcd already unstable: NO-GO).
- **Defrag first** if IN USE < 50 % of DB SIZE on any member (`docs/sops/etcd.md` §4.3),
  then the §0.4 snapshot.
- **Between nodes:** ≥ 10 min settle after the Longhorn gate passes, then the same latency
  gates over the 10-min settle window and raft index converged.
- **Node-down tripwire:** a node not back `Ready` within 10 min of its reboot = Longhorn starts
  FULL rebuilds on the two quorum disks; watch the survivors every 2 min; any survivor
  election or p99 ≥ 50 ms = no next node today.

**Mitigations for the next roll (F-2cb2dbc9):** lower
`concurrent-replica-rebuild-per-node-limit` 8 → 2 for the window via a **top-level**
`values.defaultSettings.concurrentReplicaRebuildPerNodeLimit` in the Longhorn HelmRelease
(the `values.longhorn:` block is INERT — the chart has no such subchart) and restore `8`
**explicitly** afterwards (`git revert` leaves the Setting CR at 2), or raise
`replicaReplenishmentWaitInterval` so full rebuilds never start during a reboot. Price the
extra rebuild time first (§14.6). Root fix: dedicated etcd partition (C2, `docs/sops/etcd.md`).

### 14.4 Failed Longhorn replica cleanup after each node

After each node returned, some volumes kept **failed** replica CRs on the rolled node and the
replica-total gate (186 = 93 × 2) never converged. Cause: those volumes have
`staleReplicaTimeout: 0`, so Longhorn never garbage-collects a failed replica (F-b91ef6e5;
on 2026-09-27 two app volumes, 4 CRs across the roll — the rest auto-GC'd).

Standing operator rule (2): delete **only failed replicas on the rolled node**, and only
after confirming the volume already has 2 healthy running replicas elsewhere.

```bash
NODE=<rolled-node>
mise exec -- kubectl -n storage get replicas.longhorn.io -o json | python3 -c "
import sys, json
from collections import defaultdict
items = json.load(sys.stdin)['items']
ok = defaultdict(int)
for r in items:
    if r['status'].get('currentState') == 'running' and not r['spec'].get('failedAt'):
        ok[r['spec']['volumeName']] += 1
for r in items:
    s = r['spec']
    if s.get('nodeID') == '$NODE' and s.get('failedAt'):
        v = s['volumeName']
        print(('DELETE-OK ' if ok[v] >= 2 else 'KEEP(<2 healthy) ') + r['metadata']['name'], v, 'healthy=%d' % ok[v])"
# delete ONLY the DELETE-OK names, one by one:
# mise exec -- kubectl -n storage delete replicas.longhorn.io <replica-name>
```

Never delete a replica of a volume with fewer than 2 healthy replicas, and never touch
Volume/PV/PVC objects for this (`docs/sops/storage-safety.md`). Durable fix: a sane
`staleReplicaTimeout` (20–30 min) on every volume / StorageClass default.

### 14.5 The Prometheus blind spot — a roll blinds its own instrument

`prometheus-kube-prometheus-stack-0` ran on `k8s-nuc14-01`. Draining 01 left **no samples
~08:50–08:56Z — exactly the reboot window** — so pattern (ii) condition 2 could not be
verified for the last node, and the survivors' etcd logs had already rotated past it
(`apply request took too long` spam fills talosctl's log ring) (F-e8bb3113).

Next roll:
- Find Prometheus's node before choosing the order and **roll that node FIRST** (a canary
  whose gaps are covered by the later nodes' data), or move Prometheus off before draining it:
  `kubectl -n monitoring get pod prometheus-kube-prometheus-stack-0 -o wide`.
- During every drain, capture survivor etcd logs continuously so elections stay recoverable:
  `talosctl -n <survivor-ip> logs etcd -f > "$SCR/etcd-<survivor>-<node>.log" &` (local
  scratch only).

### 14.6 Kernel hwmon renumbering

Kernel 6.18.51 renamed the thermal hwmon chip `thermal_thermal_zone0` → `thermal_thermal_zone1`
on all three nodes (and added `i2c_0_0_0050`/`i2c_0_0_0052` DIMM sensors). The Uptime Kuma
"Cluster GPU Temp" monitor's PromQL pinned `thermal_thermal_zone0`, returned NaN, and
`KumaMonitorDown` fired — a real, roll-caused regression, not reboot noise (F-b7f34c39; the
monitor lives only in Uptime Kuma's DB). After any kernel bump:

```promql
count by (chip) (node_hwmon_temp_celsius)          # run before AND after; diff the chip set
```

Never pin a zone/hwmon index in a regex (`thermal_thermal_zone[0-9]+`, or select by label).

### 14.7 Timings (measured, for pricing the next roll)

| Item | Measured 2026-09-26/27 | Was priced |
|---|---|---|
| Per node, drain → Longhorn gate PASS | **~23 min**: drain ~2, reboot ~1, **Longhorn rebuild ~20 (dominates)** | 45 min (F-3625b9f6) |
| Inter-node settle | ≥ 10 min (fixed gate) | 10 |
| etcd defrag, 3 members incl. gates | ~4–7 min; each defrag < 1 s; DB ~370 → 151 MB in-window | 7 |
| Pre-roll etcd snapshot | ~3 min (~150–300 MB after defrag) | 3 |
| Prep (client download, live-config validation, baselines) | ~25 min, before the window, Flux-inert | — |
| End-of-window alert settle | ≥ 15 min | 15 |

Rule of thumb: **~25 min per node + 10 min settle between nodes + ~40 min fixed** (defrag,
snapshot, final verification). The whole roll was priced at 187 min against the slot; it
needed the operator's window extension, so the next one should either use the measured
figures above or split prep into the evening before.

---

## 15) Post-roll verification and expected transients

Run after the LAST node, inside the ≥ 15-min alert settle, and again at the next sweep.
The rule for every row below: **a transient explains a signal only while its "transient if"
condition holds.** Anything else is a regression — report it, don't absorb it.

### 15.1 Verification

```bash
# 1. every node on the target (OS, kernel, runtime, kubelet)
mise exec -- kubectl get nodes -o custom-columns=N:.metadata.name,OS:.status.nodeInfo.osImage,K:.status.nodeInfo.kernelVersion,CR:.status.nodeInfo.containerRuntimeVersion,KL:.status.nodeInfo.kubeletVersion
# 2. etcd: 3 members, one leader, no learner, empty ERRORS, raft converged, SAME protocol on all
mise exec -- talosctl -n 192.168.55.11,192.168.55.12,192.168.55.13 etcd status
# 3. the VIP (192.168.55.10) is held by exactly one node
for ip in 192.168.55.11 192.168.55.12 192.168.55.13; do echo -n "$ip vip="; mise exec -- talosctl -n $ip get addresses 2>/dev/null | grep -c '192.168.55.10/32'; done
# 4. pods: phase AND container readiness (a CrashLoopBackOff pod still reports phase Running)
mise exec -- kubectl get pods -A --field-selector status.phase!=Running,status.phase!=Succeeded
# 5. Flux
mise exec -- flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
mise exec -- flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
# 6. Longhorn: all healthy, replica total == pre-roll baseline, AND volumes attached on every node (§9 iSCSI trap)
mise exec -- kubectl get volumes -n storage -o custom-columns='NODE:.status.currentNodeID' --no-headers | sort | uniq -c
# 7. DaemonSets: desired == ready everywhere
mise exec -- kubectl get ds -A | awk 'NR==1 || $3 != $5'   # DESIRED vs READY. With -A the columns are NAMESPACE NAME DESIRED CURRENT READY UP-TO-DATE; the old $4 != $6 compared CURRENT with UP-TO-DATE and missed a not-Ready pod (verified 2026-11-02)
# 8. device plugins re-registered on every node (i915=5, npu accel=1)
mise exec -- kubectl get nodes -o custom-columns='N:.metadata.name,GPU:.status.allocatable.gpu\.intel\.com/i915,NPU:.status.allocatable.npu\.intel\.com/accel'
# 9. workload isolation NOT silently enabled: securityprofileconfig=0 AND positive control >= 1 on every node
#    (a grep against a failed talosctl call also prints 0; `sandboxd` existing on v1.14 proves nothing)
for ip in 192.168.55.11 192.168.55.12 192.168.55.13; do
  echo -n "$ip securityprofileconfig="; mise exec -- talosctl -n $ip get machineconfig -o yaml | grep -ci 'securityprofileconfig'
  echo -n "   positive-control(machine:)="; mise exec -- talosctl -n $ip get machineconfig -o yaml | grep -ci 'machine:'
done
# 10. kernel bump: hwmon chip set unchanged (§14.6) — Prometheus: count by (chip) (node_hwmon_temp_celsius)
```

Alerts: compare the firing SET with the pre-roll baseline after ≥ 15 min, and require the
`Watchdog` to be firing (positive control — an empty set cannot distinguish a healthy
cluster from a dead Prometheus → Alertmanager path).

### 15.2 Expected transients

| Signal | Why it happens during a roll | Transient if | NOT transient if |
|---|---|---|---|
| **etcd leader changes** (sweep `etcd-leader-changes`, e.g. 9 in 24 h vs ~6/7 d background on 2026-09-27) and the kube-system error-log spike `watch chan error: etcdserver: no leader` | One election per rolled node that was leader, plus drain-driven survivor elections (§14.3). The sweep's 24 h / 7 d windows keep counting them for a day / a week after the roll. | Every change falls inside a drain/reboot window, pattern (ii) held for it, and `etcd_server_leader_changes_seen_total - etcd_server_leader_changes_seen_total offset 1h` is 0 on all members once the roll ended. | Any election after the roll ended, or a leaderless period (`min_over_time(etcd_server_has_leader[15m]) < 1`) → `docs/sops/etcd.md` §7. |
| **ES rejection tail** (sweep `edot ES per-doc rejections`, e.g. ~21k/6h split `internal_server_error` + `timeout` on 2026-09-27) | Elasticsearch data pods are evicted and restarted with their nodes; bulk requests time out or 5xx while shards recover. The health check sums a **6 h** window, so the finding persists up to ~6 h after ES is green again. | Only server-side outcomes (`timeout`, `internal_server_error`, `failed_server`, `too_many`); **zero `failed_client`** (parse/mapping); ES health green; the 1 h increase back near 0. | Any `failed_client` / `document_parsing_exception` (a real schema problem) or rejections still climbing an hour after ES is green → `docs/sops/monitoring.md` "ES Rejected Documents". |
| **iSCSI connection resets** in `talosctl dmesg` / `ext-iscsid` logs | Longhorn instance-managers restart and engines move with each drain; initiators on the rolled node and on survivors see sessions drop and reconnect. | All volumes `healthy`, replica total == baseline, and step 6 above shows attached volumes on **every** node. | A node with **0** attached volumes while the others hold dozens = the stale iSCSI record trap (§9 "node cannot attach ANY Longhorn volume") — fix the records, do not reboot/drain. |
| **`FailedDaemonPod` events** (`Found failed daemon pod <ns>/<pod> on node <node>, will try to kill it`) | The node's DaemonSet pods end `Failed` across the shutdown; the DaemonSet controller deletes and recreates them. Events expire after 1 h, so look promptly. | Step 7 shows desired == ready for every DaemonSet after the node is `Ready`, and no new `FailedDaemonPod` event for that DaemonSet after that. | Repeats for the same DaemonSet after the node is `Ready` (a crash loop, e.g. falco's eBPF probe against a new kernel = FAIL). |
| otel daemon collector `memory_limiter` refusals on the rolled node | It sheds the telemetry buffered during the reboot. | DaemonSet 3/3 and no OOMKill. | Restarts / OOMKilled. |
| `KubeJobFailed` for a CronJob run that overlapped a drain | Its pod was evicted mid-run. | Subsequent runs of that CronJob succeed. | The next scheduled run fails too. |
| Node-level alerts (NodeNotReady, target down, `KubeDaemonSetRolloutStuck`) | The node is away for ~1–3 min. | Cleared within the 15-min settle. | Still firing after the settle. |

**Not a transient, even though it appeared during the roll:** `KumaMonitorDown` from the hwmon
rename (§14.6). A roll-caused alert that does not clear on its own is a regression the roll
introduced — record it as a finding, do not wait it out.

---

## Version History

- `2026.09.28`: Recorded the executed `v1.13.10 → v1.14.1` roll (2026-09-27, `cad2bd3f`/`a6704ad6`/`40ca20d6`). Header, reader note and §2 table now v1.14.1 / kernel 6.18.51 / containerd 2.3.5 / etcd 3.7.1. New §14 (lessons): v1.14 upgrade-time changes incl. Image-Factory-only installer and one-way etcd 3.7; talhelper cannot render v1.14 configs, so the roll used the existing live configs (option B) and `task talos:generate-config` fails on main until the multi-doc migration (F-59b12b2b); drain-driven survivor fsync stalls and the operator's pattern (ii) continue-rule (F-2cb2dbc9); failed-replica cleanup for `staleReplicaTimeout: 0` volumes (F-b91ef6e5); the Prometheus blind spot (F-e8bb3113); hwmon chip renumbering (F-b7f34c39); measured timings (~23 min/node, F-3625b9f6). New §15: post-roll verification and an expected-transient table (etcd leader changes, ES rejection tail, iSCSI resets, `FailedDaemonPod`). Fixed §3/Step 7: generated configs are gitignored plaintext, not SOPS-encrypted. Linked `docs/sops/etcd.md`.
- `2026.08.16b`: Added §9 "Host-state issue 2 — leaked kubelet pod directory, endless unmount retry". Documents the 2026-08-16 `k8s-nuc14-01` orphan (retired VLAN-10 NAS `192.168.31.230`) and three traps: (a) the loop covered **two** volumes, the second a *live* Longhorn RWX volume, so enumerate every volumeName before acting; (b) `rm -rf` of the pod dir is an anti-fix — losing `vol_data.json` moves the failure earlier than `nestedpendingoperations`, removing the backoff and amplifying the loop ~230x (2/2min → 230/min) while permanently wedging kubelet's actual-state; the fix is to restore `vol_data.json` with an **empty** `mount/` and let kubelet finish its own teardown; (c) verify by per-minute counts, not `grep -c`, since the ring buffer retains the historical burst. Also records the stub-vs-real-data tell (root:root 6-byte dirs vs app-owned 4096-byte dirs with `lost+found`) and that RWX `currentNodeID` means share-manager placement, not local consumption.
- `2026.05.03`: Updated to reflect completed state — cluster is on Talos v1.13.0 + K8s v1.36.0. Rewrote header description and §2 Overview table from "Current → Target" planning format to "current cluster state" reference. Reader's note updated to cluster-state note.
- `2026.04.30`: Documented the actual Stage A → Stage B path (`v1.11.0 → v1.12.7 → v1.13.0`, K8s `v1.34 → v1.35.4 → v1.36.0`) executed in this cluster. Added 13 lessons learned: powercycle-stuck on node 03 (cross-link to `docs/troubleshooting/talos-powercycle-stuck.md`), KSPP filtering of `install.extraKernelArgs` in v1.12+, `grubUseUKICmdline` default flip, JSON6902 PSA patch breaking, `talhelper` `$patch`/`$i` escaping, `talosctl` client `n±1` compatibility window, drain rate-limiter workaround, Longhorn `Retain` PV cascade-delete on backup-restore, intel-device-plugin operator `--devices` flag format, NPU NFD rule requirement, OTBR `replicas: 0` hardcode, etcd churn from concurrent `apply-config`, hugepages cmdline loss recovery. Section 2–6 perf sweep reframed as "applied during Stage A 2026-04-30". Longhorn v2 OS prereqs (hugepages=1024, `vfio_pci`, `uio_pci_generic`) recorded as wired in during Stage A via `machine-intelgpu.yaml`.
- `2026.04.12`: Initial SOP — Talos v1.11.0 → v1.12.6 upgrade path combined with performance tuning sweep. Unblocks OTBR via `CONFIG_IPV6_MROUTE=y`. Keeps `powersave` governor.
