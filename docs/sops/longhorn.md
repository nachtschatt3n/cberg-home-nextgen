# SOP: Longhorn Storage

> Standard Operating Procedures for Longhorn distributed storage management.
> Reference: `docs/infrastructure.md` for storage overview, `docs/integration.md` for storage class selection.
> Description: Operating Longhorn storage classes, volumes, backups, and lifecycle workflows.
> Version: `2026.12.12`
> Last Updated: `2026-12-12`
> Owner: `Platform`

---

## Description

This SOP defines storage class usage, volume provisioning and troubleshooting for Longhorn-managed
persistent storage in the cluster.

> **Scope note**: this SOP covers Longhorn-only (block-level, single-PVC blast radius). For CIFS / SMB / NFS storage classes (which can wipe an entire shared filesystem on `kubectl delete pvc`), the governing SOP is `docs/sops/storage-safety.md`. Read that before any destructive operation on a CIFS/SMB/NFS PVC.

---

## Overview

Longhorn v1.11.2 provides distributed block storage with replication across all 3 cluster nodes.

| Setting | Value |
|---------|-------|
| Namespace | `storage` |
| Default replicas | 2 |
| Backup target | UNAS-CBERG (192.168.55.240) |
| Backup schedule | Daily CronJob at 23:00 UTC (moved from 03:00 UTC 2026-10-13; clear of the 03:30 Berlin nightly window in both seasons) |
| Storage classes | `longhorn` (dynamic), `longhorn-static` (manual) |
| Default disk reserve | `storageReservedPercentageForDefaultDisk: 20` (was 30; lowered 2026-05-01 in `kubernetes/apps/storage/longhorn/app/helmrelease.yaml` to free scheduling headroom on nuc14-03 — see commit `a48ef1c2`). Changing the helm value only affects newly-discovered disks; existing disks need a per-node `kubectl -n storage patch nodes.longhorn.io <node> --type=merge -p '{"spec":{"disks":{"default-disk-...":{"storageReserved":<bytes>}}}}'`. |

---

## Blueprints

N/A for dedicated Authentik-style blueprints.

Declarative source-of-truth:
- Longhorn deployment config: `kubernetes/apps/storage/longhorn/`
- Application PVC/PV manifests: `kubernetes/apps/**/app/`

---

## Operational Instructions

1. Default to `longhorn-static` with a speaking name; use `longhorn` only
   where a name is impossible (StatefulSet volumeClaimTemplates).
2. Apply the PV + PVC through GitOps. The Longhorn `Volume` CR lives in
   namespace `storage`, so it must NOT share a Flux Kustomization that sets
   `targetNamespace` (it would rewrite the namespace and create a broken
   duplicate). Give it its OWN Kustomization without `targetNamespace` (pattern:
   `kubernetes/apps/ai/phonon-tts/ks.yaml` + `volume/`, annotation
   `kustomize.toolkit.fluxcd.io/prune: disabled` so removing the file never
   deletes data; the app Kustomization `dependsOn` it). Older apps still keep
   `longhorn-volume.yaml` out of `app/kustomization.yaml` and apply it by hand.
3. Validate attachment, mount, and workload readiness.
4. Verify backups and health before major upgrades.

---

## Examples

### Example 1: Dynamic PVC

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: my-app-data
  namespace: my-namespace
spec:
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 10Gi
  storageClassName: longhorn
```

### Example 2: Static PVC Binding

```yaml
spec:
  storageClassName: longhorn-static
  volumeName: my-app-config
```

---

## Verification Tests

### Test 1: Volume Health and Binding

```bash
kubectl get volumes -n storage
kubectl get pv,pvc -A | grep {app-name}
```

Expected:
- Volume robustness/health is normal and PVCs are bound.

If failed:
- Check troubleshooting and event logs.

### Test 2: Backup State

```bash
kubectl get cronjob daily-backup-all-volumes -n storage   # owned by Longhorn RecurringJob daily-backup-all-volumes
kubectl get volumes -n storage -o custom-columns=NAME:.metadata.name,LAST_BACKUP:.status.lastBackupAt
```

Expected:
- Backup job exists and volumes show recent backup timestamps.

> **Caveat:** `lastBackupAt` can lag a full backup cycle even when the backup
> succeeded (backup-store `volume.cfg` rewrite lost under parallel load) —
> confirm via the volume's Completed Backup CRs before declaring it stale.
> See `docs/sops/backup.md` → Troubleshooting: "lastBackupAt Can Lag".

If failed:
- Check Longhorn backup target and controller logs.

---

## Access Longhorn UI

```bash
# Port-forward to Longhorn UI
kubectl port-forward -n storage svc/longhorn-frontend 8080:80 &
# Open http://localhost:8080
```

---

## Storage Class Selection

### Default: `longhorn-static` — volumes MUST have speaking names

**Use `longhorn-static` unless a name is technically impossible.** This is the
house standard and the cluster majority (60 static / 33 dynamic, 58 named PVs,
verified live 2026-09-11).

Why the PV name matters more than it looks: the Longhorn UI, the backup list,
and every restore/DR procedure are keyed on the **PV** name, not the PVC. A
`pvc-<uuid>` PV means that when a volume is degraded or you are restoring from
backup at 02:00, you cannot tell what you are looking at without a `claimRef`
lookup — precisely when you least want an extra indirection.

Applies to: configuration directories, application databases, any volume you
would want to find in a backup list, anything that should survive a namespace
deletion, anything needing specific Longhorn settings.

**PV naming:** human-readable, and the **same identifier everywhere** — the
Longhorn `Volume`, the `PV`, the PVC's `volumeName`, the PV's `volumeHandle`
and the PVC name are all `{app}-{purpose}`.

### Known alias — OpenClaw: PV/PVC `openclaw-data`, Longhorn Volume `clawd-bot-data`

**One volume in this cluster breaks the one-name rule, and a DR lookup keyed on
the PV name will dead-end on it.** Verified live 2026-09-22:

| Object | Name |
|---|---|
| PVC | `ai/openclaw-data` |
| PV | `openclaw-data` (StorageClass `longhorn-static`, reclaim `Retain`) |
| PV `volumeHandle` | **`clawd-bot-data`** |
| Longhorn `Volume` CR | **`clawd-bot-data`** (namespace `storage`) |

So the Kubernetes side says `openclaw-data` and the **Longhorn side says
`clawd-bot-data`** — and the Longhorn UI, the backup list, and every
restore procedure key on the Longhorn/PV-handle name. Searching Longhorn for
`openclaw-data` returns nothing; the backups are filed under `clawd-bot-data`.

```bash
# The lookup that resolves the alias in either direction
kubectl get pv openclaw-data -o jsonpath='{.spec.csi.volumeHandle}{"\n"}'        # -> clawd-bot-data
kubectl get volumes.longhorn.io -n storage clawd-bot-data \
  -o jsonpath='{.status.kubernetesStatus.namespace}/{.status.kubernetesStatus.pvcName}{"\n"}'  # -> ai/openclaw-data
```

**If you are restoring OpenClaw at 02:00, look for `clawd-bot-data`.** It is
backed up normally (attached, in the `default` recurring-job group,
`lastBackupAt` current) — the defect is purely the name mismatch.

**Do not "fix" this as routine work.** A Longhorn volume cannot be renamed in
place: closing it means restoring the latest `clawd-bot-data` backup into a new
volume named `openclaw-data` (or renaming the PV/PVC to `clawd-bot-data`), with
OpenClaw scaled to 0, in an **attended window**, subject to the RWO
multi-attach rules. That is an operator decision, tracked as `F-1d47c5d1` —
not something to attempt opportunistically. Until then, this alias is the
documented answer.

### Use `longhorn` (Dynamic, UUID PV) only when a name is impossible

- **StatefulSet `volumeClaimTemplates`** — one PVC is generated per replica at
  scale time, so you cannot pre-create PVs for replicas that do not exist yet.
  This is the main legitimate case.
- Genuinely ephemeral or trivially recreatable scratch/cache data.

**PV naming:** auto-generated UUID (e.g. `pvc-df1999c2-…`) — unavoidable here,
and only here.

### The one cost of a static volume — do not let it push you back to dynamic

The Longhorn `Volume` CR cannot live in the app Kustomization: its
`targetNamespace` silently overrides the CR's `namespace: storage`, producing a
duplicate in the app namespace that Longhorn does not manage. Two ways out:
**(preferred, since 2026-12-03)** a second Flux Kustomization WITHOUT
`targetNamespace` that owns only the Volume (`phonon-tts-volume`; set
`kustomize.toolkit.fluxcd.io/prune: disabled` on the Volume, and no `namespace:`
in that directory's `kustomization.yaml`), with the app Kustomization
`dependsOn` it; or the older manual route: keep `longhorn-volume.yaml` in the
app folder as version-controlled source, apply it by hand once, and let Flux
manage `pv.yaml` and the PVC.

If you skip it the PVC sits `Pending` — that is the expected failure mode and a
prompt to apply the Volume, **not** a reason to switch to dynamic provisioning.

### Naming Standards

For new PVCs, use descriptive names: `{app}-{purpose}`.

- ✅ `home-assistant-config` (`longhorn-static` → clean PV name) — the default
- ✅ `elasticsearch-data-elasticsearch-es-default-0` (StatefulSet `volumeClaimTemplates` → UUID PV is expected)
- ❌ Reaching for `longhorn` just to avoid the manual Volume-CR apply
- ❌ Manually creating UUID-like PV names for static volumes

---

## Creating a Dynamic Volume (longhorn)

Simply create a PVC — Longhorn provisions the volume automatically:

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: my-app-data
  namespace: my-namespace
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 10Gi
  storageClassName: longhorn
```

---

## Creating a Static Volume (longhorn-static)

Static volumes require 3 steps: Longhorn Volume → PersistentVolume → PersistentVolumeClaim.

### Step 1: Create Longhorn Volume (via UI or CRD)

```yaml
apiVersion: longhorn.io/v1beta2
kind: Volume
metadata:
  name: my-app-config
  namespace: storage
spec:
  size: "10737418240"    # 10Gi in bytes (N * 1024^3)
  numberOfReplicas: 2
  staleReplicaTimeout: 30   # minutes; Longhorn CR default is 0 = never GC failed replicas
  dataEngine: v1
  accessMode: rwo        # rwo = ReadWriteOnce, rw = ReadWriteMany
  frontend: blockdev     # Required!
  migratable: false
  encrypted: false
```

Wait for volume to be in `detached` or `available` state before proceeding.

### Step 2: Create PersistentVolume

```yaml
apiVersion: v1
kind: PersistentVolume
metadata:
  name: my-app-config    # Must match Longhorn volume name
spec:
  capacity:
    storage: 10Gi
  volumeMode: Filesystem
  accessModes:
    - ReadWriteOnce
  persistentVolumeReclaimPolicy: Retain
  storageClassName: longhorn-static
  csi:
    driver: driver.longhorn.io
    fsType: ext4
    volumeAttributes:
      numberOfReplicas: "2"
      staleReplicaTimeout: "30"
    volumeHandle: my-app-config    # Must exactly match Longhorn volume name!
```

### Step 3: Create PersistentVolumeClaim

```yaml
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: my-app-config
  namespace: my-namespace
spec:
  accessModes:
    - ReadWriteOnce
  resources:
    requests:
      storage: 10Gi
  storageClassName: longhorn-static
  volumeName: my-app-config    # Bind to specific PV
```

---

## Volume Operations

### Expand a Volume

1. Edit the PVC to increase `resources.requests.storage`
2. Longhorn will expand the underlying volume online (no downtime for Filesystem volumes)
3. The pod may need to be restarted for the OS to recognize the new size

```bash
kubectl patch pvc {pvc-name} -n {namespace} \
  -p '{"spec":{"resources":{"requests":{"storage":"20Gi"}}}}'
```

**Per-disk provisioning ceiling (read this BEFORE requesting an expansion).** An
expansion is REFUSED, not queued, when it would push a replica's disk past the
schedulable ceiling, which is `storageMaximum - storageReserved` (about 880Gi per
disk here), NOT free disk space. `storageScheduled` is the sum of the *requested*
sizes of all replicas on that disk (thin provisioning is not credited). A volume
with N replicas needs the extra size as headroom on EACH node holding a replica.
On 2026-08-25 ignoring this cost three commits of thrash (`39b63d1b` 75 to 150Gi,
`7797f878` to 120Gi, `85200c41` revert to 75Gi) and left the Immich thumbnail,
faces and OCR queues paused. `storageReservedPercentageForDefaultDisk` (Overview)
sets the reserve for new disks only.

Headroom pre-flight (read-only; verified against the live cluster 2026-10-23):

```bash
kubectl -n storage get nodes.longhorn.io -o json | python3 -c '
import sys, json
GI = 1024**3
for n in json.load(sys.stdin)["items"]:
    spec = n["spec"].get("disks", {})
    for d, st in (n.get("status", {}).get("diskStatus") or {}).items():
        ceil = st.get("storageMaximum", 0) - spec.get(d, {}).get("storageReserved", 0)
        sch = st.get("storageScheduled", 0)
        name = n["metadata"]["name"]
        print(f"{name:14} ceiling={ceil/GI:5.0f}Gi scheduled={sch/GI:5.0f}Gi headroom={(ceil-sch)/GI:5.0f}Gi")
'
```

Proceed only if `headroom` on every node holding a replica of the volume is at
least the size increase (`kubectl -n storage get replicas.longhorn.io -l longhornvolume=<vol> -o wide`
names the nodes). If not, pick a smaller size or free scheduled space first; do
not retry the patch hoping it is queued.

### Shrink a Volume — you cannot; migrate to a new, smaller one

**Longhorn can only EXPAND. There is no shrink path** (longhorn/longhorn#1132 is
still open). Neither can you get there by backup/restore, clone, or `DataSource`:
every block-level copy recreates the volume at the *backup's recorded
`volumeSize`*, so restoring a 100Gi backup gives you another 100Gi volume. The
only mechanism that changes geometry is a **file-level copy into a separately
created smaller volume.**

This matters because Longhorn schedules replicas against **declared** size, not
actual usage, and `storage-over-provisioning-percentage: 100` caps total
commitment at physical usable capacity. An over-declared volume therefore
reserves cluster scheduling it never uses, and the only way back is this
procedure. Executed 2026-09-06 on the Prometheus TSDB (100Gi → 30Gi, freeing
~140 GiB of scheduling across two replicas).

Shape of the migration (full worked example: git history of
`runbooks/maintenance/plans/prometheus-volume-rightsize.md`, retired in the same
commit that added this section):

1. **Confirm the existing PV is `persistentVolumeReclaimPolicy: Retain`.** Under
   `Delete`, deleting the PVC destroys your rollback. If it is not `Retain`,
   patch it before anything else.
2. Create the new Longhorn `Volume` CR + `PV` at the target size (§"Creating a
   Static Volume"). **Gate on the new volume's `Scheduled` condition being
   `True` before you touch the running app** — if the cluster cannot place the
   new replicas alongside the old ones, abort here at zero cost.
3. Bind a temporary *seed* PVC to the new PV so a Job can mount it.
4. Stop the workload. For a StatefulSet owned by an operator, pause the operator
   first (for prometheus-operator: `spec.paused: true` on the `Prometheus` CR),
   **then** delete the StatefulSet — otherwise it is recreated under you.
5. Copy with a Job mounting both PVCs: `cp -a /src/. /dst/`, then `chown -R` to
   the app's runtime uid:gid.
6. **Gate on CONTENTS before deleting anything** — identical file count, byte-exact
   `du -sb`, and a full content checksum. Do this while the source is still
   authoritative and the abort is still free.
7. Delete the old PVC (safe only because of step 1), release the new PV from the
   seed claim (`kubectl patch pv <new> --type json -p
   '[{"op":"remove","path":"/spec/claimRef"}]'`), then let the app rebuild.
8. **Re-check RecurringJob enrolment — it does NOT follow the data.** Enrolment
   is a label on the *volume* (`recurring-job-group.longhorn.io/<group>` or
   `recurring-job.longhorn.io/<job-name>: enabled`), so a new volume inherits
   only what you or Longhorn's defaults put on it. Confirm the new volume is in
   the `default` group (which buys trim 22:00Z, snapshot-cleanup 22:30Z and backup
   23:00Z), and either re-enrol it in, or delete, any per-volume job that named
   the old one. The first nightly backup of the new volume is unproven until it
   runs — until then your recovery floor is still the *old* volume's backup set,
   which survives in the backupstore even after the source volume is deleted:

   ```bash
   kubectl get volume -n storage <new-volume> -o json \
     | python3 -c "import sys,json;print({k:v for k,v in json.load(sys.stdin)['metadata']['labels'].items() if 'recurring-job' in k})"
   # next morning: prove the first backup landed
   kubectl get volume -n storage <new-volume> -o jsonpath='{.status.lastBackupAt}{"\n"}'
   ```

**Two traps this procedure exists to teach:**

- **A StatefulSet `volumeClaimTemplate` is immutable.** Editing
  `storageClassName`/`size` in Helm values changes *nothing* on a live
  StatefulSet — the edit sits inert and git silently disagrees with the cluster,
  sometimes for months. You only find out the day the PVC is deleted and
  regenerated from the (wrong) template. **Before deleting any StatefulSet PVC,
  diff the live PVC against the rendered volumeClaimTemplate.** In the 2026-09-06
  case git said `longhorn` while the live PVC had always been `longhorn-static`;
  had that not been corrected in the same operation, the recreate would have
  provisioned a fresh, empty, *dynamic*, `Delete`-reclaim volume.
- **A detached volume still counts against `storageScheduled`.** Keeping the old
  volume as a rollback means the new reservation is *added* to the old one until
  you delete it, so the capacity win does not appear until reclamation. Decide
  before you start whether you are soaking (and accept temporarily worse
  headroom) or reclaiming immediately (and accept backup-restore as the only
  rollback).

### Detach and Reattach a Volume

```bash
# Check current attachment
kubectl get volume {volume-name} -n storage -o jsonpath='{.status.state}'

# Detach: scale down the workload first
kubectl scale deployment {name} -n {namespace} --replicas=0

# Volume should auto-detach after pod terminates
# Re-attach by scaling back up
kubectl scale deployment {name} -n {namespace} --replicas=1
```

### Dead mount after an instance-manager loss (`remountRequestedAt`, alert `NodeKernelFilesystemIOError`)

If an instance-manager pod dies, every engine it hosted dies with it. Longhorn
restarts those engines in another instance-manager, sets
`status.remountRequestedAt` and reports the volume `attached/healthy`. Until
2026-12-12 `auto-delete-pod-when-volume-detached-unexpectedly` was `false` here,
so **the pods did not restart**: they kept running on an ext4 mount that had
shut down (`shutdown` appears in `/proc/mounts`; reads return `Input/output
error`). Since 2026-12-12 the setting is `true`
(`kubernetes/apps/storage/longhorn/app/auto-delete-setting.yaml`): Longhorn
deletes controller-managed pods and their controllers recreate them on a fresh
mount. The procedure below is still needed for pods without a controller, and
if the auto-delete does not happen (check `NodeKernelFilesystemIOError`).

Incident 2026-12-11 15:40Z: the kubelet preempted the instance-manager on
nuc14-01 to admit control-plane static pods. A CI runner had been scheduled into
the CPU they released during a Talos etcd health-fail cycle. 10 pods stayed on
dead mounts for about 16 h. Three of them crash-looped. The others showed Running
and silently failed every write, including mosquitto persistence and the
wazuh-indexer.

Find affected volumes: a remount request newer than the start time of its pod.

```bash
kubectl -n storage get volumes.longhorn.io -o json | python3 -c "
import sys,json
for v in json.load(sys.stdin)['items']:
    s=v['status']; r=s.get('remountRequestedAt')
    if r: print(v['metadata']['name'], s.get('currentNodeID'), r,
              [w.get('podName') for w in (s.get('kubernetesStatus',{}).get('workloadsStatus') or [])])"
# then compare with: kubectl -n <ns> get pod <pod> -o jsonpath='{.status.startTime}'
# confirm: kubectl -n <ns> exec <pod> -- grep <mountpath> /proc/mounts   # "shutdown" in options
```

Fix, one workload at a time. First take a snapshot (a `Snapshot` CR with
`spec.createSnapshot: true`). Then:

1. `kubectl -n <ns> scale <deploy|sts>/<name> --replicas=0`
2. Wait until `volumes.longhorn.io/<vol>` shows `state=detached`.
3. Scale back to the original replica count.

Deleting the pod alone can reuse the stale staging mount. Verify afterwards: the
mount has no `shutdown` flag, and `find <mount> -maxdepth 2` returns no `I/O error`.

RWX (share-manager/NFS) volumes recover by themselves. Kernel lines saying
`failed to convert unwritten extents ... potential data loss` name a device and
inodes. Locate the files with `find <mount> -xdev -inum <n>` in each candidate
pod. Inode numbers repeat across filesystems, so use the mtimes to tell the
candidates apart.

### RWO Multi-Attach on Rollout — see dedicated SOP

A single-replica **Deployment** mounting a ReadWriteOnce volume will stall on
`FailedAttachVolume` / `Multi-Attach error` when rolled under the default
`RollingUpdate` strategy: at `replicas: 1`, `maxSurge: 25%` rounds **up** to 1
(a second pod is created) while `maxUnavailable: 25%` rounds **down** to 0 (the
old pod may not be released) — a circular wait on the volume.

It clears **nondeterministically** (the retry has to land the new pod on the node
already holding the attachment), so it looks different every time. The old pod
keeps serving throughout, so it is a stuck rollout, not an outage.

Durable fix is `spec.strategy.type: Recreate`. StatefulSets are immune to the
deadlock (they terminate before recreating).

**Do not** delete the old pod, scale to 0, or force-detach the volume to "unstick"
it — the old pod is the one still serving, and forcing a detach on a live
read-write volume risks data-path damage.

Full procedure, per-chart values paths, diagnose flows and the cluster-wide sweep:
**[`docs/sops/longhorn-rwo-multi-attach.md`](longhorn-rwo-multi-attach.md)**.

### Delete a Volume

⚠️ **Irreversible if reclaimPolicy is Delete.** Always verify backups first.

```bash
# For dynamic volumes (longhorn): deleting PVC deletes PV and data
kubectl delete pvc {pvc-name} -n {namespace}

# For static volumes (longhorn-static): PV reclaimPolicy is Retain
# Must delete PV and Longhorn volume separately
kubectl delete pvc {pvc-name} -n {namespace}
kubectl delete pv {pv-name}
kubectl delete volume {volume-name} -n storage
```

---

## Backup Procedures

### Recurring Jobs (Longhorn-native, not Kubernetes CronJobs)

Longhorn's own RecurringJob CRDs handle backup, snapshot-cleanup, and
filesystem-trim. They live in `kubernetes/apps/storage/longhorn/recurringjobs/`
and apply to every volume in Longhorn's `default` group (which is every
volume by default — no explicit `recurring-job-selector` annotation needed).

Daily schedule (UTC; moved 2026-10-13 from 02:00 / 02:30 / 03:00 so the jobs finish before the 03:30 Berlin nightly maintenance window in both CEST and CET — backup runtime is ~10 min):

| Time  | Job                       | Effect |
|-------|---------------------------|--------|
| 22:00 | `global-filesystem-trim`  | `fstrim` inside every volume — releases freed-but-still-allocated blocks back to Longhorn |
| 22:30 | `global-snapshot-cleanup` | Deletes user-created snapshots that aren't kept by `retain` rules — picks up orphans the per-backup auto-cleanup misses |
| 23:00 | `daily-backup-all-volumes`| Backs up all volumes to the CIFS target (`192.168.55.240/backups`), `retain: 7` |

#### A DETACHED volume gets NO recurring backup — `allow-recurring-job-while-volume-detached=false`

**This setting is `false` in this cluster** (verified live 2026-09-22:
`kubectl get settings.longhorn.io -n storage
allow-recurring-job-while-volume-detached -o jsonpath='{.value}'` → `false`,
`status.applied: true`).

**Consequence:** a volume that is **detached** at 23:00Z is skipped by
`daily-backup-all-volumes` entirely. It is not an error and nothing is logged
against the volume — the job simply does not run for it, and its
`status.lastBackupAt` **freezes at the last time it happened to be attached**.

Measured 2026-09-22, the two detached volumes in the cluster both show exactly
this — a `lastBackupAt` two days old while every attached volume backed up that
morning:

```bash
# The two-column read that tells you whether a "stale backup" is real
kubectl get volumes.longhorn.io -n storage \
  -o custom-columns=NAME:.metadata.name,STATE:.status.state,LAST_BACKUP:.status.lastBackupAt \
  --no-headers | awk '$2!="attached"'
```

**This is why a stale `lastBackupAt` on a detached volume is usually
harmless**, and why `runbooks/health-check.sh` scopes its backup-staleness
assertion to **attached** volumes. Do not "fix" a frozen `lastBackupAt` by
flipping this setting: running recurring jobs against detached volumes attaches
them on Longhorn's schedule, which is a much larger change than it looks.

**The real risk it hides.** A volume *orphaned* by a migration — the app moved
to a new PVC but the old one was never deleted — stays `Bound`, keeps consuming
pool space, and **can never be backed up again** while it sits detached. It
reads as "quiet", not as "unprotected". Note this is a different thing from the
orphaned *engine/replica instances* reaped below: Longhorn's
`orphanResourceAutoDeletion` does **not** reap orphaned **volumes**, so nothing
cleans these up for you.

**Post-migration checklist** — whenever you move an app to a new volume:

1. Confirm the old volume is genuinely unused (no pod mounts its PVC).
2. Take one final **manual** backup if the data still matters, *while it is
   still attached* — once detached it cannot be backed up.
3. Delete the PVC/PV/Volume, or deliberately accept it and record why.
4. Re-check `kubectl get volumes.longhorn.io -n storage` for anything detached
   that you did not expect.

**Continuous, not scheduled — orphan reaping.** Longhorn also deletes orphaned
resources on its own, governed by `orphanResourceAutoDeletion` (grace period
`orphan-resource-auto-deletion-grace-period: 300`s). It is set to
**`replica-data;instance`** as of 2026-09-06:

| Value | Reaps | Enabled |
|-------|-------|---------|
| `replica-data` | replica DIRECTORIES with no owning volume, left by rebuilds and node reboots | since 2026-08-09 |
| `instance` | orphaned ENGINE/REPLICA instances left in an instance-manager | since 2026-09-06 |

`instance` was added after the three-node Talos v1.13.10 roll left exactly one:
an engine instance for `n8n-config-e-0` on nuc14-02, which survived precisely
because the list omitted `instance`. Node rolls produce these, and they
accumulate silently.

**Do not mistake this for data loss mid-incident.** Longhorn only deletes
orphans whose `DataCleanable` condition is True, and an orphan is by definition
not referenced by a live volume. If you are debugging a storage problem and see
orphan records disappear, that is this setting working, not your data going
away. Check with:

```bash
kubectl get orphans.longhorn.io -n storage          # should normally be empty
kubectl get settings.longhorn.io -n storage orphan-resource-auto-deletion -o jsonpath='{.value}'
```

Note the live value is authoritative: the `longhorn:` block in the HelmRelease
is INERT (nested under a key the chart has no subchart for, so Helm discards
it), and git mirrors the live settings CR rather than driving it.

```bash
# Inspect the recurring job pipeline
kubectl get recurringjobs.longhorn.io -n storage

# View recent backup CR state
kubectl get backups.longhorn.io -n storage --sort-by='.status.snapshotCreatedAt' | tail -10

# Check the auto-cleanup setting that complements snapshot-cleanup
kubectl get setting.longhorn.io -n storage auto-cleanup-recurring-job-backup-snapshot
```

> **`filesystem-trim` only reclaims space the *application* has freed.**
> The live fill alert is **`LonghornVolumeFilesystemUsageHigh`** (80% of
> `kubelet_volume_stats_used_bytes / ..._capacity_bytes`). There is no
> `LonghornVolumeUsage{Warning,Critical,Emergency}` alert and no 80/90/99
> `actualSize / capacity` ladder — that naming is retired. Because the alert now
> measures the **mounted filesystem**, trim cannot move it at all: `fstrim`
> returns blocks to Longhorn's *allocation*, which is no longer what is alerted
> on. The `df` vs `actualSize` split below is still the right diagnosis, but
> `actualSize` is now a diagnostic, not the alerting signal:
>
> - **`df` high AND actualSize high** → real data; fix the app's
>   retention (don't just trim). 2026-05-29 incident: the ES OTel
>   datastreams (`metrics-generic.otel-default`, `logs-generic-default`)
>   carried `index.lifecycle.prefer_ilm: true` under the Elastic built-in
>   `logs`/`metrics` ILM policies (no delete phase), so their DSL
>   `data_retention` was silently ignored and indices grew unbounded back
>   ~48 days. Fix: `prefer_ilm: false` so Data Stream Lifecycle governs
>   deletion (see `kubernetes/apps/monitoring/elasticsearch/app/otel-ilm-job.yaml`).
> - **`df` low BUT actualSize high** → data already deleted, blocks not
>   yet reclaimed. The 22:00Z `global-filesystem-trim` fixes this nightly;
>   for an immediate reclaim, trigger it via the Longhorn API:
>   `POST /v1/volumes/<pv-name>?action=trimFilesystem` (port-forward
>   `svc/longhorn-frontend:80`). In-pod `fstrim` fails — the workload
>   container lacks `CAP_SYS_ADMIN`.

### Manual Backup (via UI)

1. Open Longhorn UI: `kubectl port-forward -n storage svc/longhorn-frontend 8080:80`
2. Navigate to Volumes → select volume → Create Backup
3. Verify backup appears in Backup page

### Check Backup Status

```bash
# Volume backup timestamps (NOTE: lastBackupAt can lag one cycle — cross-check
# Backup CRs, see docs/sops/backup.md "lastBackupAt Can Lag")
kubectl get volumes -n storage \
  -o custom-columns=NAME:.metadata.name,SIZE:.spec.size,LAST_BACKUP:.status.lastBackupAt

# List all backups (via Longhorn CLI or UI)
kubectl exec -n storage deploy/longhorn-manager -- \
  longhorn-manager backup list 2>/dev/null || echo "Use UI instead"
```

### Restore a Volume from Backup

One or a few volumes: scripted, same-name or scratch-prefixed, see
"Total-loss Longhorn restore" below (`runbooks/longhorn-bulk-restore.py`).
By hand:

1. Open Longhorn UI
2. Navigate to Backup
3. Select backup → Restore → provide new volume name
4. After restore, create PV and PVC pointing to the restored volume

### Backup target and recurring group are declared in git

- `kubernetes/apps/storage/longhorn/app/backup-target.yaml` adopts the
  Longhorn-created `BackupTarget/default` (URL host from `${NAS_HOSTNAME}`,
  `credentialSecret: longhorn-backup-credentials` from
  `backup-credentials.sops.yaml`, `pollInterval: 5m0s`). Flux owns only those
  three fields, so Longhorn's own writes to `spec.syncRequestedAt` do not drift.
  It carries `kustomize.toolkit.fluxcd.io/prune: disabled` on purpose: deleting
  the CR drops every BackupVolume/Backup CR (NAS data survives, the cluster
  forgets it). Adoption was verified a no-op with a server-side dry-run
  against the live object (identical spec and status) before the commit.
- The recurring group lives in `app/recurring-backup-job.yaml`
  (`daily-backup-all-volumes`, group `default`, 23:00 UTC, retain 7,
  concurrency 2); trim and snapshot-cleanup jobs are in `recurringjobs/`.
  Live values were compared to git on 2026-11-17: identical.
- Backup gaps (2026-11-17): all 76 live volumes have a Completed backup. Two
  detached volumes lag (`allowRecurringJobWhileVolumeDetached: false`, so a
  detached volume is skipped by the nightly job): `otbr-data` (18 days) and
  `icloud-docker-andrea-session` (2 days). Retired volumes (about 42
  BackupVolumes older than a month) and one empty BackupVolume
  (`superset-postgresql-data`) remain in the store; the restore tool skips
  them as STALE/NOBACKUP.

### Total-loss Longhorn restore

Scenario: cluster rebuilt (or Longhorn state gone), NAS backupstore intact or
restored from the off-site restic `core` tier (`docs/sops/backup.md`
"Off-site Backup"; broader context `docs/sops/disaster-recovery.md`).
Tool: `runbooks/longhorn-bulk-restore.py` (dry-run by default). It recreates
each Longhorn Volume under its ORIGINAL name from the newest Completed backup,
so the speaking-name rule (Volume == PV == PVC) makes the normal Flux apply
bind to the restored data with no manifest change.

Order matters. A PVC that Flux applies before its volume exists is `Pending`
for static volumes (harmless) but for dynamic `pvc-<uuid>` volumes the
provisioner creates a NEW EMPTY volume. Restore first, then let the apps start.

```bash
# 0. If the backupstore is gone from the NAS: restic-restore the Longhorn
#    `backupstore/` directory of the `backups` share first (tier core, see backup.md;
#    Longhorn's fixed layout under the share root; confirm with `restic ls`).

# 1. Bootstrap cluster + Flux + SOPS key (docs/sops/disaster-recovery.md), let
#    Longhorn come up, then hold the rest of the apps until volumes exist:
mise exec -- flux get kustomization -n storage longhorn            # Ready
mise exec -- flux suspend kustomization cluster-apps -n flux-system # hold other apps

# 2. backup-target.yaml (in git) re-creates the target; force a sync and wait for CRs
mise exec -- kubectl -n storage get backuptargets.longhorn.io default \
  -o jsonpath='{.status.available}{"\n"}'                           # true
mise exec -- kubectl -n storage get backupvolumes.longhorn.io --no-headers | wc -l   # ~125

# 3. Plan (read-only). Review PLAN / STALE / NOBACKUP, pick exclusions.
mise exec -- ./runbooks/longhorn-bulk-restore.py

# 4. Restore, critical state first, ONE at a time (etcd-sensitive, and Longhorn
#    serialises restores anyway: restore-concurrent-limit=1). --create-pv also
#    creates the PV; dynamic pvc-<uuid> PVs are pre-bound to their old PVC.
mise exec -- ./runbooks/longhorn-bulk-restore.py --apply --create-pv --parallel 1 \
  --only 'authentik-pg-data' --only 'postgresql-data-5g' --only 'mariadb-data-5g' \
  --only 'vaultwarden-data' --only 'home-assistant-config' --only 'paperless-*'
mise exec -- ./runbooks/longhorn-bulk-restore.py --apply --create-pv --parallel 1 \
  --exclude 'prometheus-tsdb' --exclude 'pvc-528f68b3-*'       # rest; existing are refused

# 5. Verify, then release the apps
mise exec -- kubectl -n storage get volumes.longhorn.io --no-headers | grep -vc healthy
mise exec -- flux resume kustomization cluster-apps -n flux-system
mise exec -- kubectl get pvc -A | grep -v Bound                      # none Pending/Lost
```

What to exclude (candidates only, the operator decides): rebuildable or
derived data, which restores last or never: `prometheus-tsdb`,
`elasticsearch-data` (the `pvc-528f68b3-*` volume, 62 GiB, the largest),
`immich-ml-cache`, `tube-archivist-cache-2g`, `ai-sre-cache`,
`edot-collector-queue`, `*-redis*`. Do NOT exclude `*-session` volumes
(iCloud sessions need interactive 2FA to recreate).

Time estimate (measured 2026-11-17, scratch restores under a `restoretest-`
prefix while the off-site core upload was reading the NAS): 415 MB in 25 s and
4.16 GB in 100 s, i.e. about 40 MB/s sustained plus about 10 s attach/detach
overhead per volume. The 76 live volumes' newest backups total 271 GiB, so a
full restore is roughly 2 h sequential (about 3 h with 76 x overhead and slower
NAS); skipping the 62 GiB Elasticsearch volume saves about 25 min.

Safety properties of the tool: dry-run unless `--apply`; refuses a volume that
already exists; `--force` (delete a detached same-name volume first, needs
`--yes`) is only permitted with a `restoretest-` or `scratch-` `--name-prefix` and only deletes volumes carrying this tool's `bulk-restore=true` label;
`--create-pv` sets `Retain` and never `Delete`; exit code non-zero on any
failure. Scratch restore recipe (what the 2026-11-17 proof did):
`--name-prefix restoretest- --create-pv --apply`, mount read-only in a
throwaway pod via a `restoretest-*` PVC, compare, then delete the pod, PVC, PV
and `restoretest-*` Longhorn Volume only (check the name prefix and the
`bulk-restore=true` label before every delete).

Proof record (2026-11-17, three scratch restores, production untouched):
`zigbee2mqtt-data` 37 files, 34 identical by path/size/mtime to the live
volume, 3 changed since the snapshot (expected), `database.db` parses, 0 live
paths missing; `esphome-config` 72,178 files identical by path/size/mtime,
150-file sha256 sample identical, 1 file changed since; `grafana-config`
`grafana.db` `integrity_check` ok (96 tables, 81 dashboards), `--force`
re-restore over a `restoretest-` volume exercised. etcd leader changes moved
+2 per member over the 35-minute proof (121/124/126 to 123/126/128), a
single change after each of the two larger restores, so restore one volume
at a time and watch `etcd_server_leader_changes_seen_total`.

---

## Troubleshooting

### PV `Released` / PVC `Pending` — "volume already bound to a different claim"

Happens when the PVC was deleted+recreated (helm chart renamed the generated
PVC, a rollback recreated it, etc.): the PV keeps the DELETED claim's uid in
`spec.claimRef`, so the same-named new PVC cannot bind. With `Retain` PVs the
data is safe; the fix is one patch — clear the stale binding, never delete:

```bash
kubectl patch pv <pv-name> --type json \
  -p '[{"op":"remove","path":"/spec/claimRef/uid"},{"op":"remove","path":"/spec/claimRef/resourceVersion"}]'
# PV -> Available; the Pending PVC (with matching volumeName/name) binds within seconds.
```

Prevention: chart-generated PVC names can CHANGE across chart majors
(app-template 5.x drops `-<key>` for single-item persistence — pin with
`persistence.<key>.suffix`). Flux-static PVC manifests are immune and match
the house speaking-name convention — prefer them. Details:
`docs/sops/application-update.md` §7b.

### Volume Stuck in Attaching State

```bash
# Check pod events
kubectl describe pod {pod-name} -n {namespace} | grep -A10 "Events:"

# Check volume state
kubectl get volume {volume-name} -n storage -o yaml | grep -A5 "status:"

# Force detach (use with care)
# Via Longhorn UI: Volume → Force Detach
```

### Volume Not Mounting (Access Mode Mismatch)

```bash
# Check PVC access modes
kubectl get pvc {pvc-name} -n {namespace} -o jsonpath='{.spec.accessModes}'

# Check Longhorn volume access mode
kubectl get volume {volume-name} -n storage -o jsonpath='{.spec.accessMode}'

# PV and PVC access modes must match the Longhorn volume access mode
```

### Common Mistakes

| Mistake | Error | Fix |
|---------|-------|-----|
| Creating PV before Longhorn Volume | "volume not found" | Create Longhorn Volume first |
| Mismatched `volumeHandle` | Volume fails to attach | PV's `volumeHandle` must exactly match Longhorn volume name |
| Missing `frontend: blockdev` | "invalid volume frontend" | Add `frontend: blockdev` to Volume spec |
| StatefulSet with `longhorn-static` | Provisioning fails | Use `longhorn` (dynamic) for StatefulSets |

### Debugging Commands

```bash
# All volumes with status
kubectl get volumes -n storage

# PV/PVC binding overview
kubectl get pv,pvc -A | grep {app-name}

# Volume detail
kubectl describe volume {volume-name} -n storage

# Storage events
kubectl get events -n {namespace} --field-selector type=Warning

# Volume attachment to pod
kubectl describe pod {pod-name} -n {namespace} | grep -A10 "Volumes:"

# Longhorn manager logs
kubectl logs -n storage -l app=longhorn-manager --tail=50 | grep -i error
```

### Replica Rebuild Loop (cleanupReplicaInUnstableEnv)

**Symptom:** A volume has more replicas than `numberOfReplicas` specifies, or a replica is repeatedly rebuilt, deleted, and rebuilt on the same node.

**Root cause:** When a cluster node experiences a Kubernetes Ready condition transition (even a brief blip), Longhorn marks that node as "unstable" by comparing the `lastTransitionTime` of each node's Ready condition. Any replica on a node whose Ready transition is 30+ minutes newer than the oldest-transitioned node is considered suspect and deleted by `cleanupReplicaInUnstableEnv`. If auto-balance then places a new replica on a node that already has a healthy replica (because the "unstable" node is the only remaining option), a duplicate forms — which triggers another cleanup cycle.

**Identify the loop:**

```bash
# List all replicas and their current state
kubectl get replicas.longhorn.io -n storage | grep -E "stopped|error"

# See which volumes have extra/duplicate replicas (more than spec)
kubectl get replicas.longhorn.io -n storage -o json | python3 -c "
import sys, json
from collections import defaultdict
data = json.load(sys.stdin)
vol = defaultdict(list)
for r in data['items']:
    vol[r['spec']['volumeName']].append((r['metadata']['name'], r['spec']['nodeID'], r['status'].get('currentState','?')))
for v, replicas in vol.items():
    nodes = [r[1] for r in replicas if r[2] == 'running']
    if len(nodes) != len(set(nodes)):
        print(f'{v}: DUPLICATE NODE - {[(r[0], r[1], r[2]) for r in replicas]}')
"

# Check Longhorn manager logs for cleanup trigger
kubectl logs -n storage -l app=longhorn-manager --tail=200 | grep -i "cleanupReplicaInUnstableEnv\|kube node ready transition"
```

**Fix — delete the duplicate replica:**

```bash
# Identify which replica is the duplicate (same node as another healthy replica)
kubectl get replicas.longhorn.io -n storage -l longhornvolume={volume-name} \
  -o custom-columns=NAME:.metadata.name,NODE:.spec.nodeID,STATE:.status.currentState

# Delete the stopped/duplicate replica (NOT the healthy running one)
kubectl delete replica.longhorn.io {replica-name} -n storage

# Longhorn will then rebuild one healthy replica per node (no duplicate = no cleanup loop)
```

**Confirm rebuild completion:**

```bash
# Wait for volume to return to healthy/robust state
kubectl get volume {volume-name} -n storage -o jsonpath='{.status.robustness}'
# Expected: "healthy"

# Verify replica count matches spec (one per distinct node)
kubectl get replicas.longhorn.io -n storage -l longhornvolume={volume-name} \
  -o custom-columns=NAME:.metadata.name,NODE:.spec.nodeID,STATE:.status.currentState
# Expected: numberOfReplicas rows, each on a distinct node, all state=running
```

### Chart Upgrade Storm — dozens of Kustomizations go not-Ready at once

**Symptom.** Minutes into a routine Longhorn chart upgrade, `flux get
kustomizations -A` shows a cluster-wide failure — 60 Kustomizations not-Ready
in the 2026-08-19 window — across namespaces that have nothing to do with each
other:

```
databases    memgraph        False   dependency 'storage/longhorn' is not ready
monitoring   grafana         False   dependency 'storage/longhorn' is not ready
office       vaultwarden     False   dependency 'storage/longhorn' is not ready
...
```

with `storage` events showing:

```
Warning  Unhealthy  pod/longhorn-manager-<id>  Readiness probe failed:
         Get "https://10.x.x.x:9502/v1/healthz": connect: connection refused
Warning  FailedPreStopHook  pod/longhorn-csi-plugin-<id>  PreStopHook failed
```

**This is expected and self-clearing. Do not roll it back.** Nothing is
broken, no PVC is lost, and no running workload is evicted.

**Why it happens.** The Longhorn **admission webhook is served by
`longhorn-manager` itself on port 9502** — there is no separate webhook
Deployment to check (`kubectl get deploy -n storage | grep webhook` returns
nothing, which misleads people into thinking the webhook is gone). A chart
upgrade rolls the `longhorn-manager` **DaemonSet**, so for the span of that
roll the `longhorn-admission-webhook` Service has **no healthy endpoints**, and
`longhorn-webhook-validator` / `longhorn-webhook-mutator` have nothing to call.

That produces a two-layer cascade, and the second layer is what makes it look
catastrophic:

1. Manager pods fail readiness → the `storage/longhorn` HelmRelease and
   Kustomization go not-Ready.
2. **36 Kustomizations declare `dependsOn: storage/longhorn`**, and Flux fans
   the failure out to every one of them plus their transitive dependents
   (`monitoring/grafana` → `monitoring/unpoller`, and so on). Those downstream
   Kustomizations never touched a Longhorn object — they are reporting their
   *dependency's* state, which is why the blast radius looks unrelated to
   storage.

**Confirm it is CLEARING, not wedged.** Check the storage layer first, then
judge recovery by REVISION CONVERGENCE — not by the not-Ready count:

```bash
# 1) The webhook must repopulate to one endpoint per node (3 here).
mise exec -- kubectl get endpoints -n storage longhorn-admission-webhook
#    healthy: 10.69.0.157:9502,10.69.1.246:9502,10.69.2.183:9502
#    mid-roll: fewer, or <none>  -> still rolling, keep waiting

# 2) The DaemonSet must converge to DESIRED == READY.
mise exec -- kubectl get ds -n storage longhorn-manager

# 3) The HelmRelease.
mise exec -- flux get helmrelease -n storage longhorn

# 4) THE clearing test: how many Kustomizations are not yet at HEAD.
HEAD=$(git rev-parse --short HEAD)
mise exec -- flux get kustomizations -A | grep -cv "$HEAD"
```

**Steps 1-3 are necessary but NOT sufficient, and the gap is large enough to
fool you.** Measured in the 2026-08-19 window: the manager pods came up at
05:55:36Z and the webhook endpoints were fully repopulated within a minute —
yet **27 Kustomizations were still not-Ready at 06:09, and 26 at 06:10**. The
storm ran for roughly **15 minutes after the "load-bearing" signal went
green.** An operator who expects the dependents to follow the endpoints
promptly will read that tail as wedged and roll back a healthy cluster.

**Do not use the not-Ready COUNT as the clearing test.** It does not fall
monotonically — it churns, with near-total membership turnover between polls.
Across one 90-second interval in that window, 12 Kustomizations left the
not-Ready set and 12 *different* ones entered it, while the count moved only
27 → 26. Kustomizations were going not-Ready **while the webhook was already
healthy**, which is the observation that exposes a second mechanism:

> **Flux's `dependsOn` is revision-gated, not merely readiness-gated**, and a
> new revision makes every Kustomization re-reconcile — including the ones
> others depend on. A dependent will not proceed until its dependency has
> applied *the same source revision the dependent is at*, and any dependent
> that evaluates the gate while the dependency is mid-reconcile records a
> failure. **Both** `revision is not up to date` **and** `is not ready` appear
> during this, and neither implies a fault: the messages are last-attempt
> snapshots, so a healthy `storage/longhorn` can be advertised as broken by a
> dozen dependents for a full reconcile interval. Never triage on the
> dependents' text — ask `storage/longhorn` itself. So **every new commit you
> push re-arms the gate** for all
> 36 direct dependents plus their transitive dependents, staggered by each
> one's own reconcile interval. Three commits in 190 seconds (as happened here)
> will keep the set rotating long after Longhorn is fine — with *zero* Longhorn
> involvement. Full mechanism, including why this is not Longhorn-specific:
> [`docs/sops/flux-dependency-revision-gate.md`](flux-dependency-revision-gate.md).

Practical consequence: **stop pushing commits while you are trying to judge
whether the storm has cleared**, or you are re-arming the thing you are
measuring. Revision convergence (step 4) is monotonic per-revision and is the
signal to trust.

Flux retries dependents on its own interval, so they recover without
intervention — resist the urge to `flux reconcile` each one, which only adds
load while the webhook is still down.

**When it IS wedged** (act only if these hold):

- `longhorn-manager` DaemonSet stuck below DESIRED for **more than ~10 minutes**
  with no progress, or
- the webhook endpoint list stays empty while manager pods report Ready
  (a Service selector / label mismatch, not an upgrade artefact), or
- the not-Ready set stops *changing membership* between polls (a static set is
  a stall; a rotating set is progress) **and** manager pods are
  `CrashLoopBackOff` rather than `Terminating`/`ContainerCreating`.

Then diagnose the manager roll itself (`kubectl -n storage logs ds/longhorn-manager
--previous`), not the downstream Kustomizations — every one of those is a
symptom.

**`FailedPreStopHook` on `longhorn-csi-plugin` is noise here.** The plugin pods
are being replaced in the same roll and their pre-stop hook tries to reach the
manager that is already gone. It does not indicate data-path damage.

**Planning note.** Because the dependency fan-out is this wide, a Longhorn
chart upgrade is not a "storage-only" window — schedule it where a 5-15 minute
cluster-wide Flux amber is acceptable, and tell whoever is watching the board,
or they will page on a healthy cluster.

### Stale Stopped Replicas

After a node failure or replacement, stopped replicas may accumulate on the old node without triggering an active rebuild loop.

```bash
# Find all stopped replicas
kubectl get replicas.longhorn.io -n storage | grep stopped

# Identify the volume and node for each stopped replica
kubectl get replicas.longhorn.io -n storage -o custom-columns=\
NAME:.metadata.name,VOLUME:.spec.volumeName,NODE:.spec.nodeID,STATE:.status.currentState \
| grep stopped

# Delete stopped replica — Longhorn will schedule a rebuild on a healthy node
kubectl delete replica.longhorn.io {replica-name} -n storage
```

Only delete replicas whose volume still has `numberOfReplicas` healthy `running` replicas elsewhere — otherwise deleting a stopped replica reduces redundancy below spec and Longhorn will immediately begin a rebuild, which is fine if you have healthy replicas remaining.

---

## Maintenance

### Pre-upgrade Checks (before Longhorn upgrade)

```bash
# Ensure all volumes are healthy
kubectl get volumes -n storage | grep -v healthy

# Ensure no degraded replicas
kubectl get volumes -n storage -o jsonpath='{.items[*].status.robustness}' | tr ' ' '\n' | sort | uniq -c

# Take manual backups of critical volumes
# Run the daily-backup-all-volumes job manually if needed
kubectl create job --from=cronjob/daily-backup-all-volumes manual-backup-$(date +%Y%m%d) -n storage
```

### Longhorn Version Upgrade via Flux

1. Update chart version in HelmRelease: `kubernetes/apps/storage/longhorn/app/helmrelease.yaml`
2. Commit and push — Flux will apply the upgrade
3. Monitor: `kubectl rollout status -n storage deployment/longhorn-manager`
4. Verify volumes return to healthy state after upgrade

---

## Diagnose Examples

### Diagnose Example 1: Volume Stuck Attaching

```bash
kubectl describe pod {pod-name} -n {namespace} | rg -A10 "Events:"
kubectl get volume {volume-name} -n storage -o yaml | rg -A8 "status:"
```

Expected:
- Events/status point to node, access mode, or attachment conflict.

If unclear:
- Check `longhorn-manager` logs for attach/detach errors.

### Diagnose Example 2: PVC Not Binding

```bash
kubectl get pv {pv-name} -o yaml | rg "storageClassName|volumeHandle|accessModes"
kubectl get pvc {pvc-name} -n {namespace} -o yaml | rg "storageClassName|volumeName|accessModes"
```

Expected:
- Matching storageClass/access modes and valid `volumeHandle`.

If unclear:
- Validate Longhorn volume exists and is ready.

### Diagnose Example 3: Replica Rebuild Loop After Node Readiness Blip

**Incident (2026-04-30):** Volumes `memgraph-data` and `otbr-data` entered a rebuild loop after node `k8s-nuc14-02` had a brief Ready condition transition at 20:08:30Z.

```bash
# Step 1: Identify duplicate replicas
kubectl get replicas.longhorn.io -n storage | grep -v running

# Step 2: Confirm it's a duplicate (same volume, same node, two replicas)
kubectl get replicas.longhorn.io -n storage -l longhornvolume=memgraph-data \
  -o custom-columns=NAME:.metadata.name,NODE:.spec.nodeID,STATE:.status.currentState

# Step 3: Confirm loop in manager logs
kubectl logs -n storage -l app=longhorn-manager --tail=200 \
  | grep "kube node ready transition"
# Output: "Deleting replica ... on node k8s-nuc14-02 since its kube node ready
#          transition time 2026-04-30T20:08:30Z is over 30 minutes later than others"

# Step 4: Delete the stopped duplicate (the one on nuc14-03 created by auto-balance)
kubectl delete replica.longhorn.io pvc-2455ee11...-r-6ab39efe -n storage
kubectl delete replica.longhorn.io pvc-e90ffdf6...-r-1bb03f00 -n storage

# Step 5: Verify loop broken — all volumes reach robustness=healthy within ~30s
kubectl get volumes -n storage -o custom-columns=NAME:.metadata.name,ROBUSTNESS:.status.robustness
```

---


### Alert response — the eight Longhorn alerts

Added by `a2f663e3`; live and loaded (verify with `/api/v1/rules`, never from the
manifest). Grouped by what they actually measure, because the fill alert and the
capacity alert key on **different metric families**.

| Alert | Fires on | First response |
|---|---|---|
| `LonghornVolumeFilesystemUsageHigh` | `kubelet_volume_stats_used_bytes / ..._capacity_bytes` ≥ 80%, `min_over_time` over a day, `for: 30m` | `df -h` in the pod. This is the **mounted filesystem**, so trim will not move it — fix app retention or expand |
| `LonghornVolumeSnapshotChainNotPruned` | ≥168 snapshots held for 30h+ (`longhorn_snapshot_actual_size_bytes`) | Check the volume's RecurringJob enrolment; the fill alert is snapshot-blind, which is why this exists separately |
| `LonghornDiskUsageHigh` / `…Critical` | `longhorn_disk_usage_bytes / …_capacity_bytes` ≥ 85 / 95% | **Node-level**, not per-volume. Rebalance replicas or add disk |
| `LonghornVolumeFilesystemStatsMissing` | a Longhorn PVC has no kubelet stats | Per-PVC blindness — fill alerting is off for *that* volume |
| `LonghornVolumeFilesystemMetricsAbsent` | `absent(kubelet_volume_stats_capacity_bytes)` | Whole-signal blindness — fill alerting is off **cluster-wide** |
| `LonghornVolumeStorageClassMetricsAbsent` | `absent(kube_persistentvolumeclaim_info{storageclass=~"longhorn.*"})` | kube-state-metrics is gone; the fill alert cannot select volumes |
| `LonghornSnapshotMetricsAbsent` | `absent(longhorn_snapshot_actual_size_bytes)` | Snapshot pruning is unmonitored |

Four of the eight are **blindness detectors**, not fault detectors. That is
deliberate: a fill alert that silently matches no series sits at `inactive` and is
indistinguishable from healthy, so each signal is paired with an `absent()` guard.
Treat a `*MetricsAbsent` alert as *"the control is off"*, which is more urgent than
a volume being 80% full.

## Health Check

```bash
kubectl get volumes -n storage
kubectl get jobs -n storage --sort-by='.status.startTime' | tail -10
kubectl get events -n storage --field-selector type=Warning --sort-by='.lastTimestamp' | tail -20
```

Expected:
- Volumes healthy, recent backup jobs successful, and no unresolved warning events.

---

## Security Check

```bash
# Ensure Longhorn-related secrets remain encrypted in Git
find kubernetes/apps/storage/longhorn -name '*.sops.yaml' -print
```

Expected:
- Sensitive credentials/config remain SOPS-encrypted.

---

## Rollback Plan

```bash
# Revert Longhorn config changes if storage regressions occur
git log -- kubernetes/apps/storage/longhorn
git revert <commit-sha>
git push
```

Rollback validation:
- Re-run `Verification Tests` and `Health Check`.
