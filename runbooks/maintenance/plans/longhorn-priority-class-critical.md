---
plan_id: longhorn-priority-class-critical
component: longhorn
pr: null                              # operator decision 2026-12-12, no Renovate PR
kind: infra
current: "priority-class longhorn-critical (1000000000) on every Longhorn pod; 4 instance-managers (3 x v1.12.2 + 1 x v1.12.1)"
target: "priority-class system-node-critical (2000001000) on instance-managers, CSI, engine-image, share-manager and longhorn-manager; 3 instance-managers (v1.12.2)"
update_type: n/a                      # a setting change, no version moves (chart stays 1.12.2)
risk: high                            # FULL STORAGE DOWNTIME: all 81 attached Longhorn volumes (live 2026-12-21) must
                                      # detach, i.e. 78 running workloads in 14 namespaces go to 0 -- LAN DNS (adguard-home),
                                      # SSO (authentik-pg), Home Assistant + its Zigbee (ZHA), Prometheus/Alertmanager (the
                                      # window's own instrument), every database. Data path is never cut while
                                      # attached (Longhorn refuses to apply until all are detached, §1.3), so the risk
                                      # is reattach/restart failures, not data loss (one ruled exception: voice-support-data, §2.2).
est_duration_min: 180                 # INSIDE the window, after Step 0: rest of the pre-checks 25 + suspend/scale-down 25 + detach
                                      # wait 10 + etcd gate, push, apply, IM gates 20 + tiered scale-up 45 (ES + wazuh-indexer
                                      # recovery dominate) + verification 30 + Flux resume 15 + CI un-pause 10. Usable: 240 - 20
                                      # (Step 0) = 220. NOT counted: the pre-window part (07:30-09:00: GO, premises, backups, CI
                                      # pause and drain). Without it the total would be about 205-235 and would not fit.
needs_reboot: false                   # no node reboot. The Sunday slot is chosen for its 220-min usable budget and the operator's
                                      # presence, not for allow_reboot.
restarts: [home-assistant]            # the scale-down/up restarts the HA pod -> voice-link step (§4.9, §5.4)
post_apply_gates: [ha-voice-link]
autonomy_override: human-gated        # full storage outage, household-visible (DNS, HA, SSO); explicit GO per window
touches:
  namespaces: [storage, ai, backup, databases, download, home-automation, kube-system, media, monitoring,
               my-software-development, my-software-production, my-software-showcase, network, office, security,
               ci-runner, arc-build]       # CI pause only (§3.0)
  resources:
    - helmrelease/longhorn                       # values: defaultSettings.priorityClass + longhornManager.priorityClass (top level)
    - configmap/longhorn-default-setting         # re-rendered: priority-class "system-node-critical"
    - setting/priority-class                     # written by longhorn-manager FROM the ConfigMap, not by git (§1.4)
    - daemonset/longhorn-manager                 # pod template priorityClassName -> rolls (chart-owned)
    - daemonset/longhorn-csi-plugin              # updated by the setting controller
    - "daemonset/engine-image-ei-493e04e7, engine-image-ei-5830480e"   # updated by the setting controller
    - "deployment/csi-attacher, csi-provisioner, csi-resizer, csi-snapshotter"   # updated by the setting controller
    - "instancemanager/* (4 live -> 3: the last v1.12.1 IM, 2da7895c (nuc14-03), is retired)"
    - "pod/share-manager-nextcloud-config, share-manager-oc8-sessions"
    - "volume/* (83 live 2026-12-21: 81 attached -> detached -> attached; 2 stay detached). No PVC, PV or Volume is deleted."
    - "78 workloads scaled 0 and back (80 recorded; otbr + zigbee2mqtt stay at 0), 4 CronJobs suspended and restored (§2.5, helper §7)"
    - "74 Flux objects suspended and resumed (62 HelmReleases + 12 Kustomizations incl. ks monitoring/elasticsearch)"
    - "elasticsearch/elasticsearch (ns monitoring): annotation eck.k8s.elastic.co/managed=false, removed after"
    - "prometheus/kube-prometheus-stack, alertmanager/kube-prometheus-stack (ns monitoring): spec.paused true, restored after"
    - deployment/home-assistant
    - "autoscalingrunnerset/* (5 ARC pools in ci-runner + arc-build): min/maxRunners 0 for the window, then git revert (§3.0, §3.11)"
    - "resourcequota/ci-runner-quota: pods 33 -> 0 for the window, then the same git revert"
    - statefulset/wyoming-ov                     # voice: scaled 0/1 only, by the window executor (GO must name it, §6)
  shared:
    - storage/longhorn                # every stateful app rides it; the whole point of the change
    - longhorn
    - storage
    - monitoring                      # Prometheus + Alertmanager are DOWN for ~45 min of the window
    - dns                             # adguard-home = LAN DNS 192.168.55.5 is down ~20 min (gateway is the secondary)
    - authentik                       # authentik-pg down -> SSO logins fail during the outage
    - flux                            # 74 Flux objects suspended; the longhorn HR reconcile is the change itself
    - home-assistant                  # HA (incl. Zigbee via ZHA), Matter, mosquitto down -> automations stop
    - etcd                            # ~162 attach/detach + ~162 scale writes; 15 leader changes/24 h on 2026-12-21 (F-2bc6acc6), gates in §2.3
depends_on: []
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - absenty-drop-npm-runtime           # (b) full storage detach; scales absenty pods to 0
  - anythingllm-1.20                   # (b) detaches anythingllm volume; scales deployment/anythingllm to 0
  - app-template-5.4.0                 # (a) suspends/scales the same app-template HRs+Deployments; (b) storage roll
  - authentik-2026.11.0                # (b) swaps Longhorn under authentik-pg-data during forward-only migrations
  - bitnamilegacy-exit-nextcloud-db    # (a)+(b) scales nextcloud+DB to 0; detaches nextcloud-mariadb
  - edot-collector-0.167.0             # (a) scales deployment/edot-collector + its PVC; (b) storage roll
  - envoy-gateway-1.10.1               # (c) Prometheus/Alertmanager/DNS down: envoy 4.2/4.5 not-firing gates unjudgeable
  - flux-fleet-0.65.0                  # (b)+(c) suspends Flux objects: breaks gates 4.3 suspended-baseline and 4.6 notready=0
  - flux-oci-chart-sources             # (a)+(b) Stage 6 re-sources the same helmrelease/longhorn
  - flux-reconciler-impersonation      # (c) 74 suspended Flux objects: gate C3 reconcile floors unreachable; (b)
  - grafana-14.9.0                     # (a)+(b) detaches grafana-config, scales deployment/grafana to 0
  - helm-drift-detection               # (b)/(c) suspends HRs: P1 no-suspended-HR/all-ready gates unjudgeable
  - kube-prometheus-stack-94.7.1       # (a) pauses/edits the same prometheus+alertmanager CRs; (b) detaches TSDB
  - longhorn-1.13.0                    # (a) same helmrelease/longhorn, longhorn-manager, instance-managers, volumes
  - talos-linux-1.14.6                 # (b) rolls all nodes, restarts etcd + instance-managers
  - etcd-timeouts-5000-500             # (b) restarts etcd; (c) §2.3 etcd-stall start gate unjudgeable
  - otbr-0.4.0                         # (a)+(c) attaches otbr-data: breaks §3.5/§4 baseline-detached gates
  - otbr-thread-rcp-recovery           # (a)+(c) scales otbr 0->1, attaches otbr-data: breaks §3.5/§4 gates
  - mealie-3.32.0                      # (a)+(b) same deploy/mealie, mealie-pg, cronjob suspend state; storage detach
  - media-naming-p3                    # (b) detaches plex/jellyfin config volumes: 4(b)/4(e) unjudgeable
  - memgraph-3.15.0                    # (a)+(b) detaches memgraph-data, scales deployment/memgraph to 0
  - nextcloud-mcp-0.263.0              # (b) scales Nextcloud+MariaDB to 0 under its §4 live gates
  - redis-fleet-8.12.2                 # (b) detaches redis's durable PVCs and their instance-managers
  - talos-power-tuning-ab              # (b)+(c) storage roll + scales iGPU consumers: A/B gate 4.3 invalid
  - trmnl-ha-0.15.10                   # (a)+(b) detaches trmnl-ha-data, scales deployment/trmnl-ha
  - immich-3.4.3                       # (a) edits the immich deployments this plan scales to 0
  - n8n-2.50.20                        # (a) edits deployment/n8n, which this plan scales to 0
  - alerting-deadman-and-am-ha         # (a) edits the same prometheus/alertmanager CRs this plan pauses
  - cilium-1.20.6                      # (b) CNI roll under a cluster-wide detach/reattach
  - talos-hardware-watchdog            # (b) reboots nuc14-03
  - voice-support-0.4.0                # (b) detaches voice-support-data (no backup) mid-Recreate
  - wazuh-5.0.0                        # (b) detaches the wazuh volumes during its migration
  # plan-refine 2026-12-23: dead ref(s) redisinsight-3.12 pruned
  # plan-refine 2026-12-25: dead ref(s) pgvector-fleet-1.0.0 pruned
exclusive: true                       # nothing else may be in flight while every volume is detached
security_ref: null
capability_change: false              # no feature, route, permission, API or exposure changes. Pods keep the same
                                      # specs except a scheduling priority; the PriorityClass objects already exist
                                      # (system-node-critical is built in). Behavioural side effect, stated not hidden:
                                      # these pods can now preempt lower-priority pods when they are (re)admitted (§1.5).
rollback_class: git-revert            # `git revert` restores the values. CAVEAT (§5): Longhorn re-applies a priority
                                      # class only while ALL volumes are detached, so the revert takes effect for free
                                      # before §3.8 scale-up, and afterwards only at the next full detach.
finding_refs: []                      # none for the 12-11 preemption (checked 2026-12-12). F-2bc6acc6 (etcd stalls caused by CI
                                      # disk load) is NOT listed: this plan pauses CI for one window, it does not fix that finding.
status: vetted   # 2026-12-21 re-planned + reviewed; operator GO with all seven items of 2.1 (incl. CI pause) still required
review: ready-for-go@2026-12-21   # plan-reviewer on 3807646d2, conditional on the clone guard in section 11 (pasted verbatim)
window: "sun-attended:2026-12-27"   # exclusive: true; slot otherwise empty. Operator GO required: the full list is §2.1. It includes the
                                      # CI pause as a step BEFORE the window (by 08:15). NOT GIVEN YET (2026-12-21).
                                      # Between Christmas and New Year: the GO also confirms operator presence.
premises:
  - id: priority-setting-still-longhorn-critical
    why: >-
      The change is not yet applied. Live 2026-12-12: "longhorn-critical". If it prints system-node-critical
      the work is done (or half done): stop and re-plan, do not run a full detach for nothing.
    run: kubectl get settings.longhorn.io priority-class -n storage -o jsonpath='{.value}'
    expect_exact: longhorn-critical
  - id: default-setting-configmap-renders-longhorn-critical
    why: >-
      §1.4: the chart's longhorn-default-setting ConfigMap is the source longhorn-manager copies into the
      Setting CR, and §3.5 changes exactly this line. Live 2026-12-12: the ConfigMap holds priority-class
      "longhorn-critical" and disable-revision-counter only (grep -c prints 1). 0 = rendering changed under the plan.
    run: kubectl get cm longhorn-default-setting -n storage -o jsonpath='{.data.default-setting\.yaml}' | grep -c 'priority-class. "longhorn-critical"'
    expect_exact: "1"
  - id: longhorn-hr-1-12-2-ready
    why: >-
      §1.4's render diff was taken against chart 1.12.2. If longhorn-1.13.0 ran first, re-render before running.
      Live 2026-12-12: "1.12.2 True".
    run: kubectl get helmrelease longhorn -n storage -o jsonpath='{.spec.chart.spec.version} {.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: 1.12.2 True
  - id: system-node-critical-value
    why: >-
      The fix rests on 2000001000 >= 2e9 (kubelet IsCriticalPod) and >= the static pods' 2e9 (Preemptable
      compares with ">"). Live 2026-12-12: 2000001000.
    run: kubectl get priorityclass system-node-critical -o jsonpath='{.value}'
    expect_exact: "2000001000"
  - id: static-pods-are-cluster-critical
    why: >-
      The preemptors on 12-11 were control-plane static pods. They run at 2000000000 (system-cluster-critical),
      so Preemptable(static, IM@2000001000) is false on both branches (§1.2). A value above 2000001000 would
      make the IM preemptable again. Live 2026-12-12: "2000000000 2000000000 2000000000".
    run: kubectl get pod -n kube-system -l component=kube-apiserver -o jsonpath='{range .items[*]}{.spec.priority}{" "}{end}'
    expect_exact: 2000000000 2000000000 2000000000
  - id: kubelet-1-36
    why: >-
      The kubelet code quoted in §1.2 is v1.36.0. A different kubelet minor needs the quote re-read.
      Live 2026-12-12: "v1.36.0 v1.36.0 v1.36.0".
    run: kubectl get nodes -o jsonpath='{range .items[*]}{.status.nodeInfo.kubeletVersion}{" "}{end}'
    expect_matches: '^v1\.36\.\d+ v1\.36\.\d+ v1\.36\.\d+$'
  - id: no-critical-pod-quota-in-storage
    why: >-
      A ResourceQuota scoped to critical priority classes would reject the new IM pods at admission and
      leave every volume unattachable. Live 2026-12-12: 0 quotas in storage, and the apiserver
      AdmissionConfiguration has no limitedResources (§2.4); a server dry-run admitted a system-node-critical
      pod in storage.
    run: kubectl get resourcequota -n storage -o name | wc -l
    expect_matches: '^0$'
  - id: volume-states-baseline
    why: >-
      Every volume is attached/healthy or (the baseline ones, next premise) detached/unknown.
      A degraded/faulted volume adds a token and fails: do not start a full detach on a degraded volume.
      Live 2026-12-21: "attached/healthy detached/unknown". The two iCloud session volumes are filtered out here
      (they may be attaching or detaching at the moment of the read); §2.5 and §3.4 cover them.
    run: kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.metadata.name} {.status.state}/{.status.robustness}{"\n"}{end}' | grep -v -e icloud-docker-mu-session -e pvc-f6ec0213-4b00-49d9-93b4-954d5fee1d31 | cut -d' ' -f2 | sort -u | tr '\n' ' '
    expect_matches: '^attached/healthy( detached/unknown)?$'
  - id: detached-set-is-baseline
    why: >-
      Only two volumes are detached on purpose: pvc-da17b5c6 (home-automation/otbr-data, otbr at 0) and
      zigbee2mqtt-data (zigbee2mqtt at 0 since e7dc372a6: Zigbee moved into Home Assistant). The third one of the
      earlier baseline, the PG14 volume of media/immich-pg-data, was deleted on purpose on 2026-12-21 (6f1b66539).
      The two iCloud session volumes (icloud-docker-mu-session; pvc-f6ec0213 = icloud-docker-andrea-session) are
      filtered out: they detach whenever their Deployment is at 0, e.g. on 2026-12-20 23:00Z.
      Any other detached volume means a workload is already down for another reason: find out before adding a
      full outage on top. One FEWER means a baseline app was started again: re-read §2.5. Live 2026-12-21.
    run: kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[?(@.status.state=="detached")]}{.metadata.name}{"\n"}{end}' | grep -v -e icloud-docker-mu-session -e pvc-f6ec0213-4b00-49d9-93b4-954d5fee1d31 | sort | tr '\n' ' '
    expect_exact: pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d zigbee2mqtt-data
  - id: eck-elasticsearch-exists
    why: >-
      §3.3 pauses ECK on this exact object before scaling its StatefulSet; a wrong name leaves ECK free to
      scale it back up and the volume never detaches. Live 2026-12-12: "elasticsearch green".
    run: kubectl get elasticsearch elasticsearch -n monitoring -o jsonpath='{.metadata.name} {.status.health}'
    expect_matches: '^elasticsearch '
  - id: hr-anchor-present-once
    why: >-
      §3.5's edit asserts this anchor exists exactly once in the inert block and that no top-level
      defaultSettings key exists yet. Live 2026-12-12 (HEAD d38494923, auto-delete edit now committed;
      re-read at HEAD 108460450, worktree file identical to HEAD): 1.
    run: git show HEAD:kubernetes/apps/storage/longhorn/app/helmrelease.yaml | grep -c '^        priorityClass. longhorn-critical$'
    expect_exact: "1"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn.md
  - docs/sops/storage-safety.md
  - docs/sops/backup.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/etcd.md
  - docs/sops/ci-runner.md
  - docs/sops/home-assistant-updates.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-21"
needs_replan: "premise-fail: detached-set-is-baseline: got 'pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d restoretest-vaultwarden-data zigbee2mqtt-dat"
needs_replan_since: "2026-12-25"
---

# Longhorn priority class -> system-node-critical (full-detach window)

## 1) Summary & why held

**What changes.** Longhorn's system-managed pods (instance-managers, CSI
deployments and plugin DaemonSet, engine-image DaemonSets, share-managers) and
the longhorn-manager DaemonSet move from PriorityClass `longhorn-critical`
(1000000000) to the built-in `system-node-critical` (2000001000). UI and
driver-deployer stay on `longhorn-critical` (not on the data path). No version
moves; chart stays 1.12.2.

**Why (operator decision 2026-12-12, RCA verified).** On 2026-12-11 15:40:14Z a
Talos etcd health-fail removed and re-added the control-plane static pods on
nuc14-01. A CI runner had been scheduled into the CPU they released. To re-admit
the static pods the kubelet preempted the lowest-priority pod that covered the
CPU shortfall: the Longhorn instance-manager (Burstable, cpu request 1360m, no
memory request, priority 1e9). Its 12 engines died. Longhorn restarted them
elsewhere and reported every volume `attached/healthy`, while 10 pods ran about
16 h on shut-down ext4 mounts (`docs/sops/longhorn.md` "Dead mount after an
instance-manager loss"). With etcd still stalling (1,000-1,700 failed lease
calls per 6 h on 12-11/12, alert `EtcdLeaseRenewalErrorsHigh`), it recurs.

**This plan deletes no PVC, PV or Longhorn volume**, in no step and no rollback.
Rule for anyone tempted to clean up on the way: "No CIFS/SMB/NFS PVC deletes
without 3-step pre-flight. Inspect spec.csi.volumeAttributes.subdir,
spec.persistentVolumeReclaimPolicy, and the StorageClass before the action. If
subdir is /, empty or ..-traversed: STOP, regardless of reclaimPolicy."
(`docs/sops/storage-safety.md`)

### 1.1 Why this is a held, attended, full-outage job

Longhorn applies this setting ONLY while every volume is detached. Upstream
evidence, longhorn-manager **v1.12.2** (fetched 2026-12-12):

- `types/setting.go`: `SettingDefinitionPriorityClass` has
  `Category: SettingCategoryDangerZone`. Its description (quoted):
  *"The name of the Priority Class to set on the Longhorn components. This can
  help prevent Longhorn components from being evicted under Node Pressure.
  Longhorn system contains user deployed components (e.g, Longhorn manager,
  Longhorn driver, Longhorn UI) and system managed components (e.g, instance
  manager, engine image, CSI driver, etc.) Note that this setting only sets
  Priority Class for system managed components. Depending on how you deployed
  Longhorn, you need to set Priority Class for user deployed components in Helm
  chart or deployment YAML file."* The v1.12.2 text does NOT carry the older
  "WARNING: DO NOT CHANGE THIS SETTING WITH ATTACHED VOLUMES" line the brief
  mentioned; the guard moved into code:
- `controller/setting_controller.go`: `dangerSettingsRequiringAllVolumesDetached`
  lists `SettingNamePriorityClass`. `updatePriorityClass()` collects the
  system-managed Deployments/DaemonSets plus all instance-manager, share-manager
  and backing-image-manager pods, then: *"if !detached { return
  &types.ErrorInvalidState{Reason: "failed to apply priority-class setting to
  Longhorn components when there are attached volumes. It will be eventually
  applied"}}"*. Only then does it patch the DaemonSet/Deployment templates and
  **delete** the IM/SM/BIM pods so they come back with the new class.
- `datastore/longhorn.go` `AreAllVolumesDetachedState()`: *every* Volume CR must
  be in state `detached`; one attached volume blocks it.

So the change costs a full storage outage, and it can never apply by accident
while volumes are attached (the setting would sit with `status.applied=false`).

### 1.2 Why system-node-critical makes the IMs immune (kubelet v1.36.0)

`pkg/kubelet/types/pod_update.go` at v1.36.0 (the live kubelet):

```go
func IsCriticalPod(pod *v1.Pod) bool { if IsStaticPod(pod) { return true } ...
    if pod.Spec.Priority != nil && IsCriticalPodBasedOnPriority(*pod.Spec.Priority) { return true } }
func IsCriticalPodBasedOnPriority(priority int32) bool { return priority >= scheduling.SystemCriticalPriority } // 2e9
func Preemptable(preemptor, preemptee *v1.Pod) bool {
    if IsCriticalPod(preemptor) && !IsCriticalPod(preemptee) { return true }
    if (preemptor...Priority != nil) && (preemptee...Priority != nil) { return *preemptor.Priority > *preemptee.Priority }
    return false }
```

Today the IM is at 1e9: non-critical, so the first branch makes it preemptable
by any static pod. At 2000001000 it is critical (first branch false), and the
static pods run at 2000000000 (premise `static-pods-are-cluster-critical`), so
`2000000000 > 2000001000` is false: never preemptable by them. Cilium agents are
also 2000001000 (equal, not greater).

### 1.3 Two traps found while planning (both shape the steps)

1. **A git `Setting` CR alone would not hold.** The pattern used for
   `guaranteed-instance-manager-cpu` and the concurrency caps does not work for
   this setting. The chart renders `priority-class: "longhorn-critical"` (chart
   default, `values.yaml` line 322) into ConfigMap `longhorn-default-setting`
   (live: that key plus `disable-revision-counter`, nothing else). longhorn-manager
   v1.12.2 `UpdateCustomizedSettings()` (on every manager start and every
   ConfigMap event, `controller/kubernetes_configmap_controller.go:211`) copies
   it into the Setting CR whenever `setting.Value != value`
   (`shouldApplyCustomizedSettingValue`). A Flux-owned Setting CR would flip back
   to longhorn-critical at the next manager restart and then fight Flux. The
   only durable path is the chart value **at the top level of `values:`** (the
   `longhorn:` block is inert): `defaultSettings.priorityClass`.
2. **The manager DaemonSet is not covered by the setting.** It is
   "user-deployed"; its class comes from chart value
   `longhornManager.priorityClass`, a YAML anchor to the chart default that our
   override of `defaultSettings.priorityClass` does NOT move. Set it explicitly.

Render proof (helm template of chart 1.12.2, current HR values vs edited
values, 2026-12-12): exactly four lines change and nothing else:

```
ConfigMap longhorn-default-setting:  priority-class: "longhorn-critical" -> "system-node-critical"
DaemonSet longhorn-manager:          priorityClassName: "longhorn-critical" -> "system-node-critical"
Job longhorn-post-upgrade (hook):    priorityClassName  -> "system-node-critical"
Job longhorn-uninstall (hook):       priorityClassName  -> "system-node-critical"
```

### 1.4 Side effects stated up front

- **The last v1.12.1 instance-manager is retired.** `instance-manager-2da7895c…`
  (nuc14-03; 5 engines and 3 replicas live on 2026-12-21). The second one,
  `9e95d755…` on nuc14-02, disappeared with the nuc14-02 outage of 2026-12-18/19.
  With all volumes detached 2da7895c hosts no running instance, and
  `controller/node_controller.go` (v1.12.2, ~line 1185) deletes a non-default
  image IM with no running/starting instance. On re-attach every engine starts
  in the v1.12.2 IM of its node. 4 IMs -> 3. The engine *binary* stays the
  volume's `spec.image` (76 volumes on engine image v1.12.1;
  `concurrent-automatic-engine-upgrade-per-node-limit` is 0). This plan does NOT
  upgrade engines; that remains longhorn-1.13.0 Phase B.
- **Admission and preemption.** Server dry-run on 2026-12-12 admitted a
  `system-node-critical` pod in `storage` (no quota, apiserver
  AdmissionConfiguration has only PodSecurity, and `storage` is PSA
  `privileged`). A recreated IM can now preempt lower-priority pods (CI runners
  first) when a node is short of CPU. That is intended: storage first.
- **`auto-delete-pod-when-volume-detached-unexpectedly`.** Live `true` since
  2026-12-12 (`auto-delete-setting.yaml`, operator decision; re-read 2026-12-20).
  It acts only on an UNEXPECTED detach (an engine dying while attached, which
  sets `remountRequestedAt`). In this plan every pod is gone BEFORE its volume
  detaches, and the setting cannot delete IM pods while anything is attached
  (§1.1), so no pod is auto-deleted. §2.6 records the live value; §4.6 checks
  that no `remountRequestedAt` is newer than its pod's start.

### 1.5 Why separate from longhorn-1.13.0 (not bundled)

longhorn-1.13.0 is a one-way chart upgrade with a live engine drain and its own
25-Kustomization storm. This plan is a git-revertable setting change whose cost
is a full outage. Bundling would put a one-way upgrade and a full outage into
one attribution and one rollback. Order: **this plan first** is better: the
1.13.0 instance-managers then come up critical from their first start, and the
v1.12.1 IMs it plans around (`F-21e6a381`) are already gone. Neither needs
the other, so `depends_on: []`. Both are `exclusive: true` and
name each other in `conflicts_with`. Note that a chart upgrade re-renders the
ConfigMap from the top-level `defaultSettings` this plan adds, so 1.13.0 keeps
the value.

### 1.6 Re-plan of 2026-12-21: what changed

The change itself (§3.5, §3.6, §3.7) is the same as before.

- **Detached baseline is now two volumes**, otbr-data and zigbee2mqtt-data. The
  PG14 volume of `media/immich-pg-data` was deleted on purpose on 2026-12-21
  (6f1b66539); Immich runs on `immich-pg-data-16`. Totals: 83 volumes, 81 attached.
- **The iCloud session volumes no longer decide a premise.** They detach when their
  Deployment is at 0. That also made the 12-20 backup skip them, so §2.2 now has its
  own rule for them, and §2.5 checks that no re-login is in progress.
- **CI is paused for the window and etcd is gated** at the start, right before the change, and
  between tiers (§1.7, §3.0, §2.3, §3.5). This adds one item to the GO.
- **All git steps run through one tested script in a private clone** (§11, tests listed there), so no
  other session's commit or edit can mix with them. Every way
  out of the plan un-pauses CI (§3.11).
- References to plans that no longer exist are gone, and six open plans that change the
  same objects or the layer below were added to `conflicts_with`.

Kept from 2026-12-20: zigbee2mqtt is at 0 on purpose and is never started here (Zigbee
runs inside Home Assistant as ZHA, checked in §4.7); gates read the inventory instead of
typed counts; the kmsg channel is not a gate (§4.8).

### 1.7 etcd and CI: why CI must be paused

Measured 2026-12-21: 15 leader changes in 24 h, 180 in 7 days. The trigger is known
(F-2bc6acc6): CI pods write to the same NVMe that holds etcd. At 15:39-15:44Z nuc14-02
showed WAL fsync p99 up to 2.9 s, and at 15:42Z the lost leases restarted 12 controller
containers, among them csi-attacher, csi-provisioner, csi-resizer and csi-snapshotter:
the components that must work through §3.4 and §3.8.

`docs/sops/etcd.md` §4.2 says: 6 or more changes in 24 h = no big Longhorn operation
until explained. It is explained, and pausing CI removes the trigger. **So: pause CI, and
do not start without the pause**, even if etcd happens to be quiet. Two more reasons:

- The scale-down frees the CPU of 78 workloads. Queued CI would move into it and
  write to the etcd disks during the outage, then hold the CPU that §3.8 needs back.
- CI jobs would run without LAN DNS and lose their results.

The 24 h count is not a gate: it still contains the CI hours before the pause. The gates
measure the time after it.

## 2) Pre-checks (read-only; every one must PASS)

Run on the Mac mini, zsh. **Every new shell starts with these three lines**:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
W=/tmp/longhorn-priority-class-critical; mkdir -p $W
P=runbooks/maintenance/plans/longhorn-priority-class-critical.md
```

Write the five helpers from §7-§11 once (they only print, read, or run the git steps):

```bash
for f in lh-fulldetach.py etcd-gate.py tier-volumes.py edit.py lhpc-git.sh; do
  awk -v n="$f" '/^## / && index($0,"Appendix: `" n "`"){s=1} s&&/^```(python|bash)$/{f=1;next} f&&/^```$/{exit} f' $P > $W/$f
done; wc -l $W/lh-fulldetach.py $W/etcd-gate.py $W/tier-volumes.py $W/edit.py $W/lhpc-git.sh   # none of them 0
```

**Blocks that can take longer than 10 minutes** (the tier loops in §3.3 and §3.8, the waits in
§3.4 and §3.7): a foreground call ends after 10 minutes at most. Run them in the background with the
output in a file, or run gate, scale and wait as separate calls. Never start the next tier before
the last one has ended.

**Order and times** (Europe/Berlin, 2026-12-27):

| When | What |
|---|---|
| 07:30-08:15 | The `daily-operation` session on the Mac: helper files (above), §2.0, §2.2, asks for the GO (§2.1). All before the pause is pushed. |
| by 08:15 | The same session: §3.0, pause CI. Needs the operator's approval (§2.1 item 6). Step 0 stays the first step of the window itself. |
| 09:00 | It hands over to the window agent: the GO text, the pause SHA, the §2.0/§2.2 results and `$W`. Window opens: Step 0. |
| about 09:20 | §2.0 again, then §2.3-§2.7 and §3.1. |
| **10:25** | **Cut-off: §3.2 has started, or the plan is deferred and §3.11 runs.** From §3.2 on the plan needs 155 min; 10:25 + 155 min = 13:00, the end of the window. |

If the GO for the pause is not there by 08:15, the plan does not run on this date. Until the
window agent has confirmed the handover, the `daily-operation` session owns the un-pause (§3.11).
**Any STOP or FAIL in this section after §3.0, a failed premise, or a failed Step 0: do
§3.11 (un-pause CI), then defer the plan.**

2.0 **Premises**: `.venv/bin/python3 runbooks/plan-premises.py longhorn-priority-class-critical --require-premises`
-> PASS, no `REFUSED`.

2.1 **Operator GO, recorded before §3.0.** It is one GO and must name every item:

1. Full storage outage: every app on Longhorn is down for 60-75 min, alerting included.
2. LAN DNS outage (adguard-home), about 20 min or more.
3. Restart of Home Assistant (with Zigbee) and of `wyoming-ov` / voice.
4. A reattach failure on `voice-support-data` is unrecoverable (no backup, §2.2).
5. Voice-link gate exit 1 = notify only: no HA restart and no revert (§5.4).
6. **CI pause as a step before the window**: pushed by 08:15, un-paused by §3.11 (§3.0).
7. The operator is present 09:00-13:00.

**Status 2026-12-21: not given.** Without all seven, nothing in §3 runs.

OpenClaw (home-operation), the sweep_history Postgres (`databases/postgresql`) and
Alertmanager are all on Longhorn and are DOWN during §3.3-§3.8: write every window record /
issue update that needs them before §3.3, and again after §3.8.

2.2 **Backups fresh for every attached volume** (window starts 09:00 Berlin;
the nightly backup runs 23:00Z):

```bash
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[?(@.status.state=="attached")]}{.metadata.name}{"\n"}{end}' > $W/attached.txt
xargs .venv/bin/python3 runbooks/longhorn-backup-age.py --max-hours 26 < $W/attached.txt > $W/backup-age.txt; echo rc=$?
grep -vc ' FRESH ' $W/backup-age.txt   # PASS: 0, or only volumes ruled below
```

voice-support-data is excluded from backup by policy
(`runbooks/backup-coverage-policy.yaml` `longhorn.excluded`;
`kubernetes/apps/home-automation/voice-support/volume/volume.yaml` header:
household audio must not leave the house). Expected `NONE`. PASS = every
non-FRESH line names a volume in `longhorn.excluded`, or an iCloud one within its limit (below). Any other STALE/NONE:
STOP. The GO acknowledges that a reattach failure on voice-support-data is
unrecoverable (model cache re-downloads; any kept recordings are lost).
**iCloud session volumes** (`icloud-docker-mu-session` and
`pvc-f6ec0213-4b00-49d9-93b4-954d5fee1d31`): STALE is accepted up to 192 h, the policy
limit for detached volumes (`docs/sops/backup.md`). The backup job skips a detached
volume. They hold only an Apple login session; the worst case is a new login by
`docs/sops/icloud-docker-reauth.md`, no photos or files are on them.

Live 2026-12-21: 78 FRESH, 1 `NONE` (voice-support-data), 2 STALE at 46 h (the two iCloud
ones, skipped on 12-20 as "volume in state detached"). `rc=1` is expected for these
lines. Backups finish around 00:15, so a check at 07:30 is valid for the whole window. `home-assistant-config` must be among the FRESH ones: it also holds the
Zigbee network (live: 22 h).

2.3 **etcd healthy, with CI paused.** Needs §3.0 done at least 30 min earlier.

```bash
python3 -I $W/etcd-gate.py start   # PASS: last line "ETCD-GATE start PASS", exit 0
```

It looks back 30 min and requires all of: every member always had a leader; 0 leader
changes; WAL fsync and backend commit p99 below 50 ms on all three members
(`docs/sops/etcd.md` §4.1); the lease metric exists and shows at most 50 failed calls (no
failed call at all reads as 0, a lost scrape reads as WAIT); `talosctl etcd status` with
3 members, one leader, one term, no errors; no live CI pod; all 5 runner pools at
`maxRunners` 0; the shard quota at 0. Missing data counts as WAIT.

On WAIT: run it again every 10 min for up to 30 min, but not past the 10:25 cut-off. Then
defer the plan and do §3.11.
Run it again directly before §3.2 if the last PASS is older than 10 min.

Tested 2026-12-21: at 22:35 CET all etcd lines were ok (fsync 15-23 ms, 0 leader changes,
0 failed lease calls) and the three CI lines were BAD, because CI was not paused. Evaluated
at 15:50Z the same day (`start 30 <unix time>`), four etcd lines were BAD: 5 leader
changes, fsync 1226 ms, commit 1702 ms, 133 failed lease calls.

2.4 **Admission still accepts the class in `storage`.** This is the dry-run that
passed 2026-12-12, 12-20 and 12-21, and persists nothing:

```bash
kubectl run pc-admission-probe -n storage --image=registry.k8s.io/pause:3.10 --restart=Never --dry-run=server \
  --overrides='{"spec":{"priorityClassName":"system-node-critical"}}' -o jsonpath='{.spec.priority}'; echo
# PASS: 2.000001e+09 (or 2000001000). An admission error = STOP.
talosctl read /system/config/kubernetes/kube-apiserver/admission-control-config.yaml --nodes=192.168.55.11 | grep -c 'kind: AdmissionConfiguration'   # PASS: 1 (proves the file was read)
talosctl read /system/config/kubernetes/kube-apiserver/admission-control-config.yaml --nodes=192.168.55.11 | grep -c limitedResources   # PASS: 0
```

The first talosctl line is the positive control for the second: a wrong path
or an unreachable node prints 0 on both (talosctl error on stderr, `grep -c` on
empty input), so the absence read counts only when the first prints 1.
Live 2026-12-21: 1 and 0; a nonexistent path under the same directory printed 0.

2.4b **Render proof BEFORE the outage** (the §3.5 edit on a scratch copy; nothing
in the repo changes). Must print exactly the 4 changed lines of §1.3:

```bash
bash $W/lhpc-git.sh sync                       # PASS: "sync OK ..."; $W/repo is now exactly origin/main
git -C $W/repo show HEAD:kubernetes/apps/storage/longhorn/app/helmrelease.yaml > $W/hr-head.yaml
git -C $W/repo rev-parse HEAD > $W/head-render.txt
cp $W/hr-head.yaml $W/hr-scratch.yaml
python3 -I $W/edit.py $W/hr-scratch.yaml
yq '.spec.values' $W/hr-head.yaml > $W/v-before.yaml
yq '.spec.values' $W/hr-scratch.yaml > $W/v-after.yaml
for x in before after; do helm template longhorn longhorn --repo https://charts.longhorn.io --version 1.12.2 -n storage -f $W/v-$x.yaml > $W/r-$x.yaml; done
diff $W/r-before.yaml $W/r-after.yaml | grep -c '^>'   # PASS: 4
```

Live 2026-12-21 (scratch run at HEAD 454f114bd; same result as before): `edit.py` applied cleanly
(23 changed diff lines in the HR file: 1 replaced + 21 appended), and the render
diff printed exactly 4 `>` lines: `priority-class: "system-node-critical"` (ConfigMap)
and 3 x `priorityClassName: "system-node-critical"` (longhorn-manager DS,
post-upgrade and uninstall hook Jobs). Anything other than 4 = STOP before §3. The script in
§3.5 refuses to edit a file that differs from `hr-head.yaml`, so run this block again whenever
the file moved.

2.5 **Inventory**, the record the whole run is driven from. It uses the helper
from §7 (read-only; it only prints commands):

```bash
python3 -I $W/lh-fulldetach.py inventory $W/inv.json
```

Live 2026-12-21 printed `workloads=80 cronjobs=4 owners=74 volumes=83
attached=81 detached=2` plus the five tiers. Other totals are fine if a plan that
ran since explains them; the gates below read the inventory, not these numbers.

```bash
python3 -c "
import json
r=json.load(open('$W/inv.json')); s=set(); [s.update(x['volumes']) for x in r['rows']]
u=sorted(set(r['attached'])-s); print('UNCOVERED', u, 'FAIL' if u else 'PASS')
z=sorted(x['ns']+'/'+x['name'] for x in r['rows'] if x['kind']!='cronjob' and not x['state'])
print('ZERO', z, 'PASS' if z==['home-automation/otbr','home-automation/zigbee2mqtt'] else 'FAIL')
n=len(r['attached'])+len(r['detached']); print('STATES', n, r['volumes_total'], 'PASS' if n==r['volumes_total'] else 'FAIL')"
# PASS: three lines ending PASS. UNCOVERED: such a volume would keep the setting from ever applying.
# ZERO: a third name = a workload that is down by accident and would be recorded as "leave at 0". STOP.
python3 -I $W/lh-fulldetach.py verify-up $W/inv.json   # PASS: MISMATCHES=0 (start from a healthy state)
```

**No iCloud re-login in progress.** During one, a person scales the iCloud Deployment to
0 and a hand-made pod mounts the session volume. The inventory cannot see that pod, and
the volume would never detach:

```bash
kubectl get volumes.longhorn.io -n storage -o json | python3 -c "
import sys,json
n=0
for v in json.load(sys.stdin)['items']:
    for w in v['status'].get('kubernetesStatus',{}).get('workloadsStatus') or []:
        if w.get('podStatus') in ('Running','Pending') and w.get('workloadType') not in ('ReplicaSet','StatefulSet'):
            n+=1; print(v['metadata']['name'], w)
print('LOOSE_PODS=%d' % n)"
# PASS: LOOSE_PODS=0 (live 2026-12-21: 0). A running CronJob pod: wait for it to end.
```

The two iCloud volumes must be at rest, not halfway:

```bash
kubectl get volumes.longhorn.io icloud-docker-mu-session pvc-f6ec0213-4b00-49d9-93b4-954d5fee1d31 -n storage -o jsonpath='{range .items[*]}{.status.state}/{.status.robustness}{"\n"}{end}' | grep -c -x -e attached/healthy -e detached/unknown   # PASS: 2 (live 2026-12-21: 2)
```

If ZERO above also names `backup/icloud-docker-mu` or `-andrea`, or a pod
`icloud-reauth-*` is listed: ask the operator to finish the re-login, then repeat §2.5.

2.6 **Record the pre-state** for §4/§5:

```bash
kubectl get settings.longhorn.io -n storage priority-class auto-delete-pod-when-volume-detached-unexpectedly -o custom-columns=N:.metadata.name,V:.value,A:.status.applied > $W/settings-pre.txt
kubectl get pods -n storage -o custom-columns='N:.metadata.name,PC:.spec.priorityClassName,P:.spec.priority' > $W/storage-pods-pre.txt
kubectl get instancemanagers.longhorn.io -n storage -o custom-columns='N:.metadata.name,NODE:.spec.nodeID,IMG:.spec.image,S:.status.currentState' > $W/im-pre.txt
git -C $W/repo rev-parse HEAD > $W/head-pre.txt
kubectl exec deploy/postgresql -n databases -- psql -U postgres -Atc 'select count(*) from pg_database' > $W/pg-dbcount-pre.txt   # 2026-12-21: 10
kubectl get cronjob -A -o jsonpath='{range .items[?(@.spec.suspend==true)]}{.metadata.namespace}/{.metadata.name}{"\n"}{end}' | sort > $W/cj-susp-pre.txt   # 2026-12-21: 5, all in media
.venv/bin/python3 runbooks/lib/ha-integration-gate.py snapshot --out $W/ha-pre.json   # read-only; must print entry/entity counts and exit 0
python3 -c "import json; z=json.load(open('$W/ha-pre.json'))['domains']['zha']; print('zha', len(z['e']), 'unavailable', len(z['u']))"   # 2026-12-21: zha 299 unavailable 68
```

Exit 2 from the snapshot = §4.7 would have no Zigbee baseline: fix that before §3.

2.7 **No other change in flight**: `flux get kustomizations -A | awk 'NR==1 || $5 != "True"'`
and `flux get helmreleases -A | awk 'NR==1 || $5 != "True"'` print only the header;
`exclusive: true` holds the slot.

## 3) Steps

Cluster mutations in §3.2-§3.4 and §3.8-§3.10 (Flux suspend/resume, kubectl
scale, CronJob suspend, the ECK/operator pause) are the documented
detach/reattach procedure of `docs/sops/longhorn.md` §"Detach and Reattach a
Volume", made cluster-wide. Flux would undo a scale within its interval, so the
owning Flux objects are suspended first. The setting change itself (§3.5) is
GitOps only, and so is the CI pause (§3.0, §3.11).

3.0 **Pause CI, before the window (by 08:15), after §2.0, §2.2 and the GO.** Jobs then end
while Step 0 and §2 run. No GO for the pause = the plan does not start.

It sets the 5 GitHub runner pools to 0 and the pod quota for test shards to 0. Neither
kills a running pod. New GitHub jobs wait in GitHub's queue, and
`scripts/ninth-banner-test.sh` prints `queued:` and waits up to 4 h.

First tell the Ninth Banner session, and send the operator this text, in the GO chat **and**
through home-operation (still up now). It works even if this session is gone:

```text
CI is paused for the Longhorn window. Deadline: 2026-12-27 13:30. If nobody has told you by then
that CI runs again, run this on the Mac:
  cd /Volumes/MacOffload/code/cberg-home-nextgen
  sed -n '/^#!\/bin\/bash$/,/^echo "\$1 OK/p' runbooks/maintenance/plans/longhorn-priority-class-critical.md > /tmp/lhpc-git.sh
  bash /tmp/lhpc-git.sh unpause
The last line must start with "unpause OK". If it says STOP, send me that line.
```

Then pause:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
W=/tmp/longhorn-priority-class-critical; mkdir -p $W
bash $W/lhpc-git.sh pause     # PASS: 6 files, 8 insertions, 8 deletions; last line "pause OK HEAD=..."
cat $W/ci-pause.txt           # one SHA. Copy it into the window record.
kubectl get autoscalingrunnersets -A -o custom-columns='N:.metadata.name,MIN:.spec.minRunners,MAX:.spec.maxRunners'   # within 5 min: 0 0 on all 5
kubectl get pods -A | grep -e '^ci-runner ' -e '^arc-build ' | grep -v Completed   # empty once the running jobs have ended
```

`STOP:` instead of `pause OK` = CI is not paused by us: read the line, fix it, run it again,
or do not start the plan. What the script does (§11): it works in its own clone `$W/repo`, sets it
to origin/main, edits, commits only these 6 files, pushes (after a rejected push: rebase and push
again, 3 times), and only then records the SHA, found by its subject and checked for exactly
these 6 files. The shared checkout is not touched and does not need to be clean.

Dry-tested 2026-12-21 on scratch copies: 8 changed lines in 6 files; chart 0.15.1 renders
`minRunners: 0` and `maxRunners: 0` for all 5; with `pods: "0"` the shard trigger's own
check answers `quota ci-runner-quota pods: used 0 + 1 > hard 0`, so it queues. In runner
controller 0.15.1, 0 means zero runners (`cmd/ghalistener/scaler/scaler.go`:
`min(MinRunners+count, MaxRunners)`), not unlimited.

If jobs still run when §2.3 is due: wait, at most until the 10:25 cut-off. Shards can run 90 min, simulations
3.5 h. Stopping them (`kubectl delete jobs -n ci-runner --all`, `docs/sops/ci-runner.md`
§11) loses their results and is the operator's decision. It deletes Jobs, no volume.

3.1 Generate and **review** the four command lists (read-only):

```bash
for p in suspend down up resume; do python3 -I $W/lh-fulldetach.py cmds $p $W/inv.json > $W/cmds-$p.txt; done
grep -vc '^#' $W/cmds-*.txt
# 2026-12-21: suspend 78 / resume 78 (62 HelmReleases + 12 Kustomizations + 4 CronJobs);
#             down 81 / up 81 (78 scales + 3 ECK/operator pause|restore lines). Each pair must be equal.
grep '^# skip' $W/cmds-down.txt                        # exactly 2 lines: home-automation/otbr, home-automation/zigbee2mqtt
grep -c -e zigbee2mqtt -e 'deployment otbr' $W/cmds-up.txt   # 0: neither is ever started
```

Read every line before running it. The lists contain only `flux suspend|resume`,
`kubectl scale`, `kubectl patch cronjob|prometheus|alertmanager` and
`kubectl annotate elasticsearch`. No `delete`, and nothing in namespace
`storage`.

3.2 **Suspend Flux owners and the 4 CronJobs** (paperclip-backup-cleanup,
memory-machine-sort, nextcloud-cron, elasticsearch-obs-recovery). The last one
does not mount Longhorn, but it rolls over/deletes ES indices it judges failed,
so it must not run while ES restarts.

**Not after 10:25.** First pull once, while nothing is suspended:

```bash
bash $W/lhpc-git.sh sync      # PASS: "sync OK ...". STOP = fix it before going on
git -C $W/repo show HEAD:kubernetes/apps/storage/longhorn/app/helmrelease.yaml | cmp - $W/hr-head.yaml && [ "$(git -C $W/repo rev-parse HEAD)" = "$(cat $W/head-render.txt)" ] && echo SAME || echo "HEAD moved: run 2.4b again"
```

```bash
zsh -x $W/cmds-suspend.txt 2>&1 | tee $W/log-suspend.txt
for k in helmrelease kustomization; do
  want=$(grep -c "^flux suspend $k " $W/cmds-suspend.txt); got=$(flux get ${k}s -A --no-header | awk '$4=="True"' | wc -l | tr -d ' ')
  [ "$want" -gt 0 ] && [ "$got" = "$want" ] && echo "$k $got PASS" || echo "$k got=$got want=$want FAIL"
done   # PASS twice (2026-12-20: want 62 and 12)
kubectl get cronjob -A -o jsonpath='{range .items[?(@.spec.suspend==true)]}{.metadata.namespace}/{.metadata.name}{"\n"}{end}' | sort | comm -13 $W/cj-susp-pre.txt -
# PASS: exactly ai/paperclip-backup-cleanup, media/memory-machine-sort, monitoring/elasticsearch-obs-recovery, office/nextcloud-cron
```

Baseline 2026-12-20: 0 HelmReleases and 0 Kustomizations suspended, so the
counts are exactly what §3.2 did (run before it, both lines print `got=0 ... FAIL`).
A lower count means a suspend failed and Flux would scale that workload back up
mid-detach. Fix it before §3.3. If something was already suspended before §3.2,
find out why first: `cmds-resume.txt` would resume it.

3.3 **Scale down, tier 4 -> 0** (apps, then home core, monitoring, data stores,
DNS last).

**Before the first tier**, tell the `home-assitant` session (that is its spelling) that Home
Assistant, voice and OpenClaw go down now, and when they are expected back. The window
records that need OpenClaw or Postgres must be written by now (§2.1).

```bash
# split once into per-tier files (same for "up" in 3.8)
for d in down up; do for t in 0 1 2 3 4; do
  awk -v m="# --- tier $t $d" 'index($0,m)==1{f=1;next} /^# --- tier/{f=0} f' $W/cmds-$d.txt > $W/$d-t$t.txt
done; done
wc -l $W/down-t*.txt $W/up-t*.txt   # scratch run 2026-12-20: down t4 43 (incl. "# skip otbr"), t3 8 (incl. "# skip zigbee2mqtt"), t2 8, t1 23, t0 1;
                                    #                         up   t4 42, t3 7, t2 8, t1 23, t0 1
```

Then for `t=4`, `3`, `2`, `1`, `0`, one at a time:

```bash
t=4
ok=; for i in $(seq 1 15); do python3 -I $W/etcd-gate.py live 30 && { ok=1; break; }; sleep 30; done    # at most 15 min
if [ -n "$ok" ]; then
  zsh -x $W/down-t$t.txt 2>&1 | tee -a $W/log-down.txt
  for i in $(seq 1 40); do python3 -I $W/tier-volumes.py $W/inv.json $t detached/unknown > $W/tv.txt && break; sleep 15; done; tail -20 $W/tv.txt
else echo "HELD: tier $t not scaled down. Go to 5.5"; fi
# PASS: "TIER4 volumes=45 bad=0 PASS" (t3 7, t2 6, t1 22, t0 1). FAIL after 10 min names each volume that is still attached.
```

etcd still on WAIT after 15 min = abort by §5.5. A detached volume means that its pods are
gone and unmounted. After tier 0:

```bash
python3 -I $W/lh-fulldetach.py verify-down $W/inv.json | tail -3
```

Gate: `verify-down` -> `MISMATCHES=0 of 80`. Negative control, live 2026-12-21
with everything running: `MISMATCHES=78` (otbr and zigbee2mqtt are already 0). If a workload
will not terminate or a volume stays attached for 10 min: investigate (finalizer, stuck CSI unmount). Do
NOT force-delete pods holding RWO volumes (`docs/sops/longhorn-rwo-multi-attach.md`).
From the moment adguard-home stops, LAN clients and the Mac resolve through the
secondary resolver 192.168.30.1 (Mac `scutil --dns`, 2026-12-12). Nodes use
192.168.55.1/1.1.1.1 (Talos resolvers), so Flux still reaches GitHub.

3.4 **Wait for all volumes detached**:

```bash
until [ "$(kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.status.state}{"\n"}{end}' | sort -u | tr '\n' ' ')" = "detached " ]; do sleep 10; done
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.status.state}{"\n"}{end}' | sort | uniq -c | python3 -c 'import sys,json; n=json.load(open(sys.argv[1]))["volumes_total"]; t=sys.stdin.read().split(); print(" ".join(t) or "<empty>", "PASS" if t==[str(n),"detached"] else "FAIL")' $W/inv.json
# PASS: "83 detached PASS" (n = volumes_total recorded by §2.5 inventory, 83 on 2026-12-21)
kubectl get instancemanagers.longhorn.io -n storage -o custom-columns='N:.metadata.name,IMG:.spec.image' --no-headers
# EXPECT within ~2 min: only the 3 v1.12.2 IMs (00cbba92, 285aa609, dde61a7c). The v1.12.1 IM
# 2da7895c is deleted by the node controller (§1.4). If it lingers in state unknown, note it: its pod is
# deleted by §3.6 anyway, and the node controller skips non-default IMs in state unknown.
```

The count reads `.status.state` by jsonpath. The previous form
(`--no-headers | awk '{print $2}'`) read the DATA ENGINE column (`v1`) and printed
`82 v1` whatever the state, so its PASS could never be reached (round-2 review).
Fail-proof of the new line, 2026-12-20 (84 volumes then): live cluster -> `81 attached 3 detached FAIL`;
83 detached + 1 detaching -> `83 detached 1 detaching FAIL`; 83 detached (a volume
missing vs the inventory) -> `83 detached FAIL`; empty input (kubectl error) ->
`<empty> FAIL`; 84 x detached -> `84 detached PASS`.

Timeout 10 min, then §5.5. A volume stuck `detaching` -> `kubectl describe volumes.longhorn.io <v> -n storage`
and its VolumeAttachment. Never force-detach a volume whose pod is still Running.

3.5 **GitOps change** (only now, with everything detached, so §3.6 applies at once).

**First the etcd gate, right before the change.** Prometheus is down now, so this mode
reads the three etcd members directly and compares two readings 120 s apart:

```bash
python3 -I $W/etcd-gate.py live 120   # PASS: last line "ETCD-GATE live PASS", exit 0
```

It requires per member: has a leader, 0 leader changes and fsync p99 below 50 ms during
the 120 s; and a clean `talosctl etcd status`. Tested 2026-12-21: PASS (24 / 15 / 13 ms);
a delta with slow writes gives 832 ms and a delta without writes gives infinity, both BAD.
On WAIT: repeat for up to 15 min. Still WAIT: end the outage by §5.5. Nothing is
committed before the PASS.

**After the PASS**, edit, commit and push in one step:

```bash
bash $W/lhpc-git.sh change    # PASS: 1 file, 22 insertions, 1 deletion; last line "change OK HEAD=..."
cat $W/head-change.txt        # one SHA. Copy it into the window record.
```

It sets `$W/repo` to origin/main, checks that `kubernetes/apps/storage/longhorn/app/helmrelease.yaml` is still the
file from §2.4b, runs `edit.py` (§10), checks that the result equals the rendered scratch
copy, commits only this file, pushes, and records the SHA by subject. The edit changes the
inert mirror line and appends the top-level block; it asserts both anchors.

- `STOP: edit or commit failed` with "moved since the render proof": run §2.4b again, then this.
- `STOP: push failed; nothing changed` or `GitHub not reachable ...; nothing changed`: try again for
  10 min, then §5.5.
- `STOP: PUSH STATE UNKNOWN`: GitHub went away during the push, so the commit may or may not be on
  origin. Go to §5.5. It tries the undo for 5 min at most and then ends the outage in any case.

If the webhook has not moved `storage/longhorn` to the new revision within 5 min,
run `flux reconcile kustomization longhorn -n storage --with-source`. That is
allowed here because the outage clock is running.

3.6 **Gate: the change applied.** Each line must print what is shown. A failing gate stops the plan and goes to §5.1:

```bash
kubectl get helmrelease longhorn -n storage -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.history[0].status}'; echo   # True deployed
kubectl get cm longhorn-default-setting -n storage -o jsonpath='{.data.default-setting\.yaml}' | grep -c 'priority-class: "system-node-critical"'   # 1
kubectl get settings.longhorn.io priority-class -n storage -o jsonpath='{.value} {.status.applied}'; echo   # system-node-critical true
```

If the Setting shows `system-node-critical false` for more than 3 min with all
volumes detached, read `kubectl logs -n storage -l app=longhorn-manager --since=10m | grep -i priority`.
Most likely a volume re-attached (check §3.4 again). Do not edit the Setting by hand.

3.7 **Gate: pods recreated with 2000001000** (contents of the change):

```bash
kubectl rollout status ds/longhorn-manager -n storage --timeout=5m
until [ "$(kubectl get pods -n storage -l longhorn.io/component=instance-manager -o jsonpath='{range .items[*]}{.spec.priority}{" "}{.status.phase}{"\n"}{end}' | sort -u | tr '\n' ' ')" = "2000001000 Running " ]; do sleep 10; done
kubectl get pods -n storage -o custom-columns='N:.metadata.name,PC:.spec.priorityClassName,P:.spec.priority,S:.status.phase' | tee $W/storage-pods-post.txt
```

PASS, all of:
- 3 instance-manager pods (one per node), `system-node-critical 2000001000 Running`;
  `kubectl get instancemanagers.longhorn.io -n storage --no-headers | wc -l` = 3, all v1.12.2, `running`.
- `longhorn-manager-*` (3), `longhorn-csi-plugin-*` (3), `csi-attacher|provisioner|resizer|snapshotter-*` (12),
  `engine-image-ei-*` (6): `2000001000`.
- `longhorn-ui-*`, `longhorn-driver-deployer-*`: still `1000000000` (deliberate).
- Negative control: `$W/storage-pods-pre.txt` (and the live listing of
  2026-12-20) shows `1000000000` on every one of these pods, so the gate fails
  while the change has not applied.

3.8 **Scale up, tier 0 -> 4, gate between tiers.** For `t=0`, `1`, `2`, `3`, `4`, one at a time:

```bash
t=0
ok=; for i in $(seq 1 10); do python3 -I $W/etcd-gate.py live 30 && { ok=1; break; }; sleep 30; done    # at most 10 min
if [ -n "$ok" ]; then
  zsh -x $W/up-t$t.txt 2>&1 | tee -a $W/log-up.txt
  for i in $(seq 1 40); do python3 -I $W/tier-volumes.py $W/inv.json $t attached/healthy > $W/tv.txt && break; sleep 15; done; tail -20 $W/tv.txt
  python3 -I $W/lh-fulldetach.py verify-up $W/inv.json | tail -1   # MISMATCHES after tiers 0-4: 77, 55, 49, 42, 0 (repeat until the pods are Ready)
else echo "HELD: tier $t not scaled up, see below"; fi
# PASS: "TIER0 volumes=1 bad=0 PASS" (t1 22, t2 6, t3 7, t4 45). FAIL after 10 min names each stuck volume: §5.2
```

`HELD` after 10 min: if every member line shows `has_leader=1`, run the three lines
inside `then` by hand and go on, because the outage must end. If a member has no leader, wait for it. A volume that is stuck detached, attaching or degraded fails the tier gate.
Counts computed 2026-12-21 from the live inventory; another inventory gives other numbers.
Tested the same day: all five tiers PASS on the running cluster; asking tier 2 for
`detached/unknown` printed 6 volumes and FAIL; an unknown tier (no volumes) is a FAIL.

- Tier 0 (adguard-home): then `dig @192.168.55.5 github.com +short | head -1`
  must print an IP before tier 1 starts.
- Tier 1 (22 data stores incl. ECK Elasticsearch and wazuh-indexer): the ECK
  annotation removal line runs inside `up-t1.txt` straight after the ES scale
  line (harmless: ECK resumes managing a StatefulSet already at its recorded
  replicas). After the tier, wait for
  `kubectl get elasticsearch elasticsearch -n monitoring -o jsonpath='{.status.health}'`
  = `green` (yellow is acceptable for 10 min while shards recover). Give
  the Postgres/MariaDB pods Ready before tier 2.
- Tier 2 (monitoring + wazuh-manager): Prometheus/Alertmanager come back, so
  the window instrument is live again from here.
- Tier 3 (home core; zigbee2mqtt is NOT in it any more; Zigbee comes back with HA): note `MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)`
  when the home-assistant scale line runs (input to §4.9).
- Tier 4 (the rest, incl. voice-support, wyoming-ov, music-assistant, trmnl-ha after HA). When
  `deployment/openclaw` in `ai` is Ready again, tell the `home-assitant` session.

The ES annotation and the Prometheus/Alertmanager `paused` restores are emitted
by the helper right after their scale lines. Prometheus had no `paused` field
before, so the JSON-patch `remove` restores it exactly. Alertmanager is set back
to `false`, its live value on 2026-12-20.

3.9 **Resume Flux and the CronJobs** (restores each CronJob's recorded `suspend`):

```bash
zsh -x $W/cmds-resume.txt 2>&1 | tee $W/log-resume.txt
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'; flux get helmreleases -A | awk 'NR==1 || $5 != "True"'   # header only, within 15 min
```

3.10 Re-run `python3 -I $W/lh-fulldetach.py verify-up $W/inv.json` after the
resume. A Flux re-apply must not have moved anything: `MISMATCHES=0`.

3.11 **Un-pause CI. When: §4 is finished, pass or fail, or the plan stops for any reason
after §3.0.** That includes a STOP in §2, a failed Step 0, a failed premise, the 10:25
cut-off, §5.1, §5.5, a volume incident (§5.2), a ZHA FAIL (§4.7) and voice-link exit 1 (§5.4).

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
W=/tmp/longhorn-priority-class-critical; mkdir -p $W
bash $W/lhpc-git.sh unpause   # PASS: last line "unpause OK HEAD=..."; the revert has the same 6 files
kubectl get autoscalingrunnersets -A -o custom-columns='N:.metadata.name,MIN:.spec.minRunners,MAX:.spec.maxRunners' --no-headers | sort
# within 5 min (live values 2026-12-21): absenty-build-k8s 0 1 / ninth-banner-browser-k8s 0 1 / ninth-banner-build-k8s 1 2 / ninth-banner-k8s 1 5 / rainbow-rescue-build-k8s 0 1
kubectl get resourcequota ci-runner-quota -n ci-runner -o jsonpath='{.spec.hard.pods}'; echo   # 33
```

The script stops if it finds no pause commit while CI is still paused in git, or if the
commit does not hold exactly the 6 files. It never undoes "the last commit". Running it
twice is safe. If it says "clone damaged" and GitHub answers, `rm -rf $W/repo` and run it again: the
clone holds nothing that is needed.

Queued jobs start at once. So if volumes are still rebuilding (§4.8 `degraded|faulted` above
0), wait with this step, but only until 13:00. **At the end of the window CI is un-paused**,
unless the operator explicitly says to keep the pause; then write down who ends it and when.
Tell the operator and the Ninth Banner session that CI runs again: this cancels the 13:30 deadline.

## 4) Verification

4.1 **CONTENTS ASSERTION: every instance-manager runs at 2000001000**, measured by
`kubectl get pods -n storage -l longhorn.io/component=instance-manager -o jsonpath='{range .items[*]}{.spec.nodeName} {.spec.priorityClassName} {.spec.priority}{"\n"}{end}'`
-> exactly 3 lines, one per node, each `system-node-critical 2000001000`.
Compared to the pre-state, 4 lines at `longhorn-critical 1000000000` (live
2026-12-21, `$W/storage-pods-pre.txt`), which fails this gate.

4.2 **CONTENTS ASSERTION: the setting is durable**, i.e. it survives a
manager restart (the §1.3 trap). Measure `kubectl get settings.longhorn.io priority-class -n storage -o jsonpath='{.value} {.status.applied}'`
-> `system-node-critical true`, re-read 10 min after §3.7, i.e. after the
longhorn-manager roll of §3.7 had already re-run `UpdateCustomizedSettings`. A
Setting fed only from git would have flipped back to `longhorn-critical` at
that roll.

4.3 **CONTENTS ASSERTION: real write/read round-trip through a re-attached RWO volume** (mealie-data, mounted at `/app/data`, ext4 rw on 2026-12-12):

```bash
kubectl exec deploy/mealie -n office -c main -- sh -c 'f=/app/data/.lhpc-probe; date +%s > $f && sync && cat $f && rm $f && grep " /app/data " /proc/mounts | cut -d" " -f4'
# PASS: an epoch line, then mount options starting "rw," with no "shutdown". A dead mount prints
# "Input/output error" or "Read-only file system" (the 12-11 failure) and fails.
```

4.4 **All volumes back**, by name against the inventory:

```bash
kubectl get volumes.longhorn.io -n storage -o jsonpath='{range .items[*]}{.metadata.name} {.status.state}/{.status.robustness}{"\n"}{end}' | python3 -c "
import sys,json
r=json.load(open('$W/inv.json')); now=dict(l.split() for l in sys.stdin if l.strip())
bad=['%s %s' % (v, now.get(v,'MISSING')) for v in r['attached'] if now.get(v)!='attached/healthy']
bad+=['%s %s' % (v, now.get(v,'MISSING')) for v in r['detached'] if now.get(v)!='detached/unknown']
print('\n'.join(bad)); print('VOLUMES_BAD=%d of %d' % (len(bad), len(r['attached'])+len(r['detached'])))"
# PASS: VOLUMES_BAD=0 of 83
```

Any line above the total names the incident volume: §5.2. The 2 detached ones
(otbr-data, zigbee2mqtt-data) must stay detached. Negative control: empty input
prints every volume as MISSING (`VOLUMES_BAD=83 of 83`).

4.5 **All workloads back**: `python3 -I $W/lh-fulldetach.py verify-up $W/inv.json` -> `MISMATCHES=0 of 80`
(zigbee2mqtt and otbr count as correct at 0; negative control: `verify-down` on the
running cluster printed 78, §3.3).

4.6 **No dead mount** (SOP recipe, `docs/sops/longhorn.md`): no volume's
`remountRequestedAt` is newer than its pod's start:

```bash
kubectl -n storage get volumes.longhorn.io -o json | python3 -c "
import sys,json,subprocess
bad=0
for v in json.load(sys.stdin)['items']:
    s=v['status']; r=s.get('remountRequestedAt')
    for w in (s.get('kubernetesStatus',{}).get('workloadsStatus') or []):
        if not r or not w.get('podName'): continue
        ns=s['kubernetesStatus']['namespace']
        st=subprocess.run(['kubectl','get','pod',w['podName'],'-n',ns,'-o','jsonpath={.status.startTime}'],capture_output=True,text=True).stdout
        if st and r > st: bad+=1; print('DEAD?', v['metadata']['name'], w['podName'], r, st)
print('DEAD_MOUNT_SUSPECTS=%d' % bad)"
# PASS: DEAD_MOUNT_SUSPECTS=0
```

Negative control (demonstrated): the identical query run live 2026-12-12 and 2026-12-20 printed
`DEAD_MOUNT_SUSPECTS=2`: volume `oc8-sessions`, pods `oc8-backend` and
`oc8-worker` (started 2026-11-03, `remountRequestedAt` 2026-12-11T15:41:05Z),
so the gate can fail. `oc8-sessions` is RWX (share-manager); RWX volumes are
false positives for this query because they recover by themselves
(`docs/sops/longhorn.md` "Dead mount after an instance-manager loss"). After
the window both pods are recreated, so 0 is expected. A suspect on an RWO volume
after the window is a real dead mount: SOP fix (scale 0, wait detached, scale back).

4.7 **App-level spot checks** (contents, not shape):
- DNS: `dig @192.168.55.5 github.com +short | head -1` prints an IP.
- SSO: a real login through Authentik to one app (Grafana) succeeds.
- Postgres: `kubectl exec deploy/postgresql -n databases -- psql -U postgres -Atc 'select count(*) from pg_database'` -> equal to
  `$W/pg-dbcount-pre.txt` (10 on 2026-12-20). An empty or freshly initialised data dir prints a smaller number.
- Elasticsearch: `kubectl get elasticsearch elasticsearch -n monitoring -o jsonpath='{.status.health}'` -> `green`.
- Zigbee (ZHA in Home Assistant; do NOT look for a zigbee2mqtt pod), run after §4.9:

```bash
cat > $W/zha-check.py <<'ZHA'
import json, sys
b, n = (json.load(open(p)) for p in sys.argv[1:3])
ent = [(i, e) for i, e in b["entries"].items() if e["domain"] in ("zha", "homeassistant_connect_zbt2") and e["state"] == "loaded"]
bad = ["entry %s %s" % (e["domain"], n["entries"].get(i, {}).get("state", "GONE")) for i, e in ent if n["entries"].get(i, {}).get("state") != "loaded"]
z0 = b["domains"].get("zha", {"e": [], "u": []}); z1 = n["domains"].get("zha", {"e": [], "u": []})
was_ok = set(z0["e"]) - set(z0["u"]); lost = sorted(was_ok - (set(z1["e"]) - set(z1["u"])))
print("\n".join(bad + lost))
ok = ent and was_ok and not bad and not lost
print("ZHA entries=%d available_before=%d lost=%d %s" % (len(ent), len(was_ok), len(lost), "PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)
ZHA
for i in $(seq 1 10); do
  rm -f $W/ha-post.json $W/zha.txt   # a failed read leaves no file = FAIL, never a stale PASS
  .venv/bin/python3 runbooks/lib/ha-integration-gate.py snapshot --out $W/ha-post.json >/dev/null && python3 -I $W/zha-check.py $W/ha-pre.json $W/ha-post.json > $W/zha.txt && break
  sleep 60
done; cat $W/zha.txt; tail -1 $W/zha.txt
```

  PASS: the last line ends `PASS` (2026-12-20: `entries=2 available_before=255`). FAIL
  after 10 min = the printed config entry or entities did not come back. If ALL of
  them are lost, first look at the ESPHome entry that carries the radio (title
  "Home Assistant Connect AUX-2 ..."). Report to the operator; as in §5.4: no HA
  restart, no revert, and no radio, pairing or zigbee2mqtt action (outside the GO).

4.8 **Instruments** (Prometheus is back from tier 2). Read every query below with:

```bash
pq() { kubectl get --raw "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=$(python3 -c 'import sys,urllib.parse; print(urllib.parse.quote(sys.argv[1],safe=""))' "$1")" \
  | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; [print(x["metric"], x["value"][1]) for x in r] or print("NO SERIES")'; }
pq 'count by (priority_class) (kube_pod_info{namespace="storage"})'
pq 'sum by (net_peer_ip) (count_over_time(talos_service_kernel_lines_total[15m]))'
pq 'sum(longhorn_volume_robustness{state="healthy"})'
pq 'sum(longhorn_volume_robustness{state=~"degraded|faulted"})'
pq 'ALERTS{alertname=~"TalosKmsgPipelineDown|NodeKernelFilesystemIOError|EtcdLeaseRenewalErrorsHigh",alertstate="firing"}'   # NO SERIES = not firing
```

CONTROL: metric kube_pod_info — `count by (priority_class) (kube_pod_info{namespace="storage"})` must show
`system-node-critical` >= 27 (3 IM + 3 manager + 3 csi-plugin + 12 csi + 6 engine-image) and `longhorn-critical`
only for UI/driver-deployer/jobs. On 2026-12-20 the same query printed `longhorn-critical 44` and no
system-node-critical row (same on 12-21), so it fails before the change.

CONTROL: metric talos_service_kernel_lines_total — kernel-log liveness, read 15 min after tier 4:
`sum by (net_peer_ip) (count_over_time(talos_service_kernel_lines_total[15m]))` must return a row > 0 for each of
192.168.55.11/.12/.13 (scale-up mounts ext4 on every node, which logs kernel lines). Read with
`pq` above. Live 2026-12-20: 44 / 15 / 45. A dead pipeline returns no row for the
node. This is the Talos service-log channel (port 5173), which re-dials after a collector restart and which the
kernel error alerts also read. Use `count_over_time`, not `increase()`: the count connector reports a value of 1
per node that never increments (node-hardware-alerts.yaml, TalosKmsgNodeSilent removal note).

INFORMATIONAL: the kmsg channel (port 5171, `talos_kernel_kmsg_lines_total`) and its alerts TalosKmsgSenderStalled
and TalosKernelLogsMissingFromNode are NOT gates. Both alerts were already firing for 192.168.55.12 on 2026-12-20,
and this plan restarts edot-collector, the known cause of that stall on any node
(`docs/troubleshooting/node-reboot-observability.md`). Record which nodes are silent 40 min after tier 4 and hand them
to the operator. The repair is a Talos machine-config toggle: not part of this plan and not covered by its GO.

CONTROL: alertname TalosKmsgPipelineDown — not firing (rule loaded, health ok, not firing on 2026-12-20).

CONTROL: alertname NodeKernelFilesystemIOError — not firing 15 min after tier 4. BACKSTOP only: its input
`talos_kernel_storage_errors_total` exists only after a first error (no series live 2026-12-20), so "not
firing" means something only together with the two liveness controls above. §4.6 and §4.3 are the gates.

CONTROL: metric longhorn_volume_robustness — 30 min after tier 4,
`sum(longhorn_volume_robustness{state="healthy"})` = the number of attached volumes in `$W/inv.json` (81 on 2026-12-21) and
`sum(longhorn_volume_robustness{state=~"degraded|faulted"})` = 0. Read with
`pq` above. Negative control: during §3.4 (all detached) the healthy sum reads 0; live
2026-12-20 it reads 81 (count_values: 84 series at 1, 252 at 0; label is `state`, there is no `robustness`
label). A replica rebuild after reattach may run; degraded still > 0 at 30 min = investigate replicas.
(The repo alerts LonghornVolumeDegraded/LonghornVolumeFaulted match `robustness=` and are inert; not used.)

INFORMATIONAL: alertname LonghornInstanceManagerDown — not a gate. Its expr
(`longhorn_instance_manager_cpu_usage_millicpu == 0`) cannot fire for a crashed IM, because a dead IM drops its
series instead of reporting 0. §4.1 is the IM gate.

CONTROL: alertname EtcdLeaseRenewalErrorsHigh — read, not gated: if it fires during the window, note it in the
execution record (§2.3 is the start gate).

Etcd after the window: `python3 -I $W/etcd-gate.py start 15`, 30 min after tier 4 and before §3.11. The reattach
writes a lot, so a WAIT here is recorded and delays only §3.11; it is no reason to roll back.

4.9 **HA voice-link gate** (mandatory, `docs/sops/home-assistant-updates.md` Step 9; the HA pod restarted in §3.3/§3.8):

```bash
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before "$MERGED_AT" --record /tmp/longhorn-priority-class-critical-voice.json
```

Exit 0 = pass. **Exit 1 => §5.4** (notify-only: no HA restart, no revert; the operator decides).
Exit 2 => notified, NO rollback on an unknown. Record the gate's last line
(`HA-VOICE-LINK: ...`) in the execution record. Never restart HA core as a
repair.

## 5) Rollback

5.1 **Change did not apply or applied wrongly, still in the outage (before §3.8).** Cheapest point, everything is still detached:

```bash
bash $W/lhpc-git.sh unchange  # PASS: 1 file, 1 insertion, 22 deletions; last line "unchange OK HEAD=..."
```

The script finds the commit by its subject and stops if it is missing although §3.5 recorded
one, or if it holds any other file than `helmrelease.yaml`. If it is not OK within 5 min (GitHub not
reachable), do not wait: go on with §3.8 and undo later, as in §5.5.

Longhorn re-applies `longhorn-critical` immediately because all volumes are
still detached. Confirm with the §3.6/§3.7 gates inverted: Setting
`longhorn-critical true`, IM pods `1000000000`, manager DS rolled back. Then
continue with §3.8 (scale-up), §3.9 and §3.11 unchanged. The outage ends either way.

The scale-up after the revert restarts Home Assistant, so the voice-link step
runs as the rollback form, replacing §4.9. In tier 3 note
`REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)` when the home-assistant scale line
runs (not `MERGED_AT`), and after tier 4:

```bash
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$REVERTED_AT" --record /tmp/longhorn-priority-class-critical-voice-rollback.json
```

Exit 0 = pass. Exit 1 or 2 = the gate has already notified; NO second rollback
and NO HA core restart. Record the last line (`HA-VOICE-LINK: ... (after rollback)`)
in the execution record.

5.2 **A volume will not attach/health after scale-up.** This is not a reason to
revert the priority class (it does not touch the data path). Treat it as a
Longhorn volume incident: `kubectl describe volumes.longhorn.io <v> -n storage`,
its replicas (`kubectl get replicas.longhorn.io -n storage -l longhornvolume=<v>`)
and engine. If the volume's data is unusable, restore it from the backup
verified in §2.2 with `runbooks/longhorn-bulk-restore.py --only '<v>'` (see
`docs/sops/longhorn.md` "Total-loss Longhorn restore"). Its safety rules apply:
restore under a scratch prefix first and compare before you repoint anything.
voice-support-data has no backup by policy (`runbooks/backup-coverage-policy.yaml`
`longhorn.excluded`, §2.2), so a loss there is unrecoverable: the model cache
re-downloads, kept recordings are lost. The GO must acknowledge this (§2.1).
The incident does not keep CI paused: §3.11 runs at 13:00 at the latest.

5.3 **The change applied but must be undone after scale-up** (e.g. the new
critical IMs preempt workloads in a way the operator does not accept). `lhpc-git.sh unchange`
(as 5.1) puts the values back, and the Setting goes to `longhorn-critical` with
`applied=false`. The pods keep 2000001000 until the NEXT full detach. To finish
the rollback, re-run §3.1-§3.4 and §3.8-§3.9 of this plan in a later attended
window (the revert commit replaces §3.5). Do not hand-edit pod priorities.
The revert itself restarts nothing in `home-automation`; the later
window's scale-up does, so that window runs the §5.1 `--after-rollback` gate
(REVERTED_AT = its home-assistant scale-up line) instead of §4.9.
Do not delete an instance-manager pod by hand to speed this up: every volume with an engine or
replica on that node would lose it. (A pod that is rebuilt for another reason, for example a node
reboot, does come back with the current Setting value, applied or not: `createGenericManagerPodSpec`.)

5.4 **Voice-link gate exit 1** (§4.9), notify-only. Exit 1 after the gate's
own button repairs (max 2 presses per device) => NO Home Assistant restart of
any kind (core or pod, not even on request inside this window) and NO revert.
The gate has already notified (`--notify`); record the `HA-VOICE-LINK: ...`
line in the execution record; the operator decides outside this plan. §3.11 still runs.

Why this plan does not run its rollback on exit 1, as
`docs/sops/home-assistant-updates.md` Step 9.3 otherwise prescribes: Step 9.3
assumes the plan changed Home Assistant, so reverting removes the cause. Here
HA is only restarted by the scale-down/up; nothing about HA changed. The plan's
rollback after scale-up is §5.3, which needs a SECOND full detach: that is
another HA restart, the exact event that triggers the ESPHome race, and it
cannot cure it. An HA restart offered "as the repair" is forbidden by Step 9.2
("Never restart HA core as the repair: that recreates the race"); the previous
draft's "only if the operator orders an HA pod restart" branch was exactly that
and is removed (round-2 review). Repo correction reported: Step 9.3 and the
planner rule should say what exit 1 means for a plan that restarts HA without
changing it.

5.5 **Aborting mid-scale-down** (e.g. etcd storm, a pod that will not stop).
**The outage must end, with or without GitHub.** First undo a Longhorn commit, if there can be one:

```bash
if [ -e $W/head-change.pre ]; then            # written by `change` just before it commits, removed when undone
  end=$(( $(date +%s) + 300 ))
  until bash $W/lhpc-git.sh unchange; do
    [ $(date +%s) -ge $end ] && { echo "NOT UNDONE YET: scale up now, undo later"; break; }; sleep 20
  done
else echo "nothing was pushed, nothing to undo"; fi
ls $W/head-change.pre    # nothing left to undo = "No such file or directory"
```

(If `$W` was lost, run `lhpc-git.sh unchange` in any case: it finds the commit by its subject.)

Then run the `up` list for the tiers already taken down, in tier order 0 -> 4 with the same gates
(§3.8), then `cmds-resume.txt` (§3.9). If the undo was still open, run `unchange` again now, after
the last tier, and repeat it until it says OK. Then un-pause CI (§3.11). Confirm with §4.4/§4.5.
Do not run `change` again in this window once a tier has been scaled up.

Why a late undo is safe (longhorn-manager v1.12.2, read 2026-12-21):

- `updatePriorityClass` checks `AreAllVolumesDetachedState` before it touches any pod. With one
  volume attached it returns an error and changes nothing; the Setting then shows the new value
  with `applied=false`.
- One exception: the instance-manager controller replaces an instance-manager pod by itself if its
  class differs and **no** engine or replica runs on it (`areDangerZoneSettingsSyncedToIMPod`).
  Such a pod serves no volume, so nothing is interrupted.
- What a late undo does restart is the `longhorn-manager` DaemonSet, because the chart sets its
  class directly. Running volumes keep their engines, but attaching is slower meanwhile. That is
  why the undo waits until after the last tier.
- If the commit reached the cluster while everything was detached, the pods already have
  2000001000 and keep it until the next full detach. That is harmless; §5.3 describes how to finish.

Voice link: decide BEFORE the first `up` tier whether Home Assistant was stopped:

```bash
grep -c 'scale deployment home-assistant -n home-automation' $W/log-down.txt
# 1 = HA was scaled down (tier 3 ran) -> its scale-up is a restart: run the gate below
# 0 = the abort came during tier 4; HA never stopped -> no gate, record "HA not restarted"
```

(The pattern omits `--replicas=0` on purpose: `zsh -x` traces it as
`'--replicas=0'`, quoted, so a pattern that includes it matched 0 on a scratch
`zsh -x` run that DID scale home-assistant down. Dry-tested 2026-12-12 with a
stand-in `kubectl` on PATH: tier-4-only log -> 0, tier-4 + tier-3 log -> 1.)
On 1: in tier 3 of the scale-up note `REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)`
when the home-assistant scale line runs, and after the last tier:

```bash
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$REVERTED_AT" --record /tmp/longhorn-priority-class-critical-voice-rollback.json
```

Exit 1 or 2 = already notified; no second rollback, no HA core restart. Record
the `HA-VOICE-LINK: ...` line in the execution record.

5.6 **CI pause.** Every way out of this plan ends with §3.11 (its trigger list is there). The
un-pause is independent of the Longhorn commit.

## 6) Interference notes

- **Exclusive, full outage.** Every Longhorn-backed service is down from
  §3.3 to §3.8 (about 60-75 min). That includes LAN DNS (adguard-home; clients
  fall back to their secondary resolver if DHCP hands one out, the Mac does:
  192.168.30.1), SSO (authentik-pg), Home Assistant incl. Zigbee (ZHA), Matter, MQTT,
  Vaultwarden web, Nextcloud, OpenClaw/home-operation, the sweep_history
  Postgres, Prometheus/Alertmanager (no alerting at all during the outage) and
  Elasticsearch/Wazuh (no logs). The operator accepted interruption
  (SD-11 spirit). The GO must still name it, because it is household-visible
  for over an hour.
- **GO scope.** The complete list is §2.1, not given yet on 2026-12-21. Zigbee stops because Home
  Assistant stops, not because zigbee2mqtt does. Outside the GO, so hand over instead of doing
  it: starting zigbee2mqtt or otbr, any Zigbee radio or pairing action, the Talos kmsg toggle
  (§4.8), and any PVC/PV/Volume deletion (none belongs here).
- **edot-collector** was OOM-killed repeatedly during the nuc14-02 outage; on 2026-12-21 it had
  run 28 h without a restart. If it is not Ready at §2.5, `verify-up` fails: fix that first. If it
  crash-loops after tier 2, continue with tier 3, then treat it as its own incident.
- **wyoming-ov and voice.** This plan scales `home-automation/wyoming-ov`
  (STS, volume `data-wyoming-ov-0`) and `voice-support` like any other
  workload, because Longhorn cannot apply the setting while their volumes are
  attached. These belong to the voice/Home scope. The window executor does it
  only with the GO naming it. The Echo Shows are not touched.
- **`helm-drift-detection`** is slotted 2027-01-10, after this window. If it is moved forward and
  lands with drift correction enabled, helm-controller would undo `kubectl scale`
  on HR-managed workloads. Suspending the HRs (§3.2) prevents that either way,
  but re-read that plan's final mode before the window. Hence `conflicts_with`.
- **`flux-oci-chart-sources`** (Stage 3 partly done on 2026-12-20, no window now) moves the longhorn HelmRepository source (Stage 6)
  and rolls longhorn-manager. If Stage 6 lands first, §1.3's render proof must be
  re-run against the new source (same chart version, so it is expected to be identical).
- **`longhorn-1.13.0`**: recommended AFTER this plan (§1.5). Both plans list each
  other in `conflicts_with`.
- **kube-prometheus-stack**: §2.3/§4.8 read Prometheus, and §3.3 pauses its
  CRs, so no KPS bump in the same window. `kube-prometheus-stack-94.7.1` is slotted
  sat-attended:2026-12-26, the day before: after it, re-read
  `kubectl get prometheus,alertmanager -n monitoring -o custom-columns=N:.metadata.name,P:.spec.paused`.
  The §3.8 restores assume Prometheus has no `paused` field (or false) and Alertmanager `false`
  (live 2026-12-21: empty and `false`).
- **Nightly plans before 12-27** (pgvector-fleet 12-22, absenty-drop-npm-runtime 12-23, esphome 12-24) touch
  inventoried workloads. The inventory is taken fresh in §2.5, so no edit is needed here.
- **Auto-update Step 0** runs first in every window; only the CI pause comes earlier, as a
  step that needs the operator's approval, before the window opens (§2.1 item 6). If Step 0 fails, do §3.11. It must not merge a
  Longhorn, kube-prometheus-stack, ECK or Flux bump into this slot, and any
  Step-0 auto-revert must complete BEFORE §3.2 starts. If Step 0 touched any
  workload in the inventory, re-run §2.5 (`inventory`) so the recorded replica
  counts are current.
- **CI runners** are paused by §3.0 and resumed by §3.11 (reason: §1.7). `ARCRunnerJobsWaiting`
  can fire after 30 min if GitHub jobs queue up; it clears after §3.11. No other plan or
  auto-update may edit the 6 files between the two commits, or the revert conflicts.
- **Old engine image stays.** 76 volumes keep engine image v1.12.1
  (`ei-493e04e7`, refCount 304). A full detach would be the cheapest moment for
  an OFFLINE engine upgrade, but it is deliberately NOT in scope (separate risk,
  belongs to longhorn-1.13.0 Phase B).
- **Backups during the window**: the nightly backup is 23:00Z, trim/snapshot
  cleanup 22:00/22:30Z. Nothing Longhorn-scheduled runs at 09:00-12:20 Berlin,
  and `allow-recurring-job-while-volume-detached=false` keeps recurring jobs
  from attaching a detached volume.
- **Probe CronJobs that will fail during the outage** (they do not mount
  Longhorn, so they are not suspended): openclaw-probe, phonon-tts-canary,
  icloud-sync-probe, authentik-db-probe, stt-probe, mealie-shopping-sync,
  sweep-heartbeat (12:17 Berlin, near the window end). Expect red runs and
  alerts once Alertmanager returns. Do not treat them as regressions unless
  they persist 30 min after §3.9.

## 7) Appendix: `lh-fulldetach.py` (read-only helper; extracted by the block in §2)

Dry-tested live 2026-12-21: `inventory` -> 80 workloads / 4 CronJobs / 74
owners / 83 volumes; `verify-up` -> `MISMATCHES=0 of 80`; `verify-down` on the
running cluster -> 78 (negative control). It never mutates: it prints commands
and reads state.

```python
#!/usr/bin/env python3
"""Full-detach helper for plan longhorn-priority-class-critical.

READ-ONLY. It never mutates the cluster: `inventory` reads live state and writes a
JSON record; `cmds <phase>` PRINTS the kubectl/flux commands for that phase from
the record, in tier order, for the executor to review and then run.

  lh-fulldetach.py inventory OUT.json
  lh-fulldetach.py cmds suspend|down|up|resume OUT.json
  lh-fulldetach.py verify-up|verify-down OUT.json

Tiers (scale-UP order; scale-DOWN runs them in reverse):
  0 dns        adguard-home (LAN DNS 192.168.55.5): last down, first up
  1 data       databases, brokers, search/index stores
  2 monitoring Prometheus/Alertmanager/Grafana/Kuma/edot + wazuh-manager
  3 home-core  zigbee2mqtt (at 0 since 2026-12-20: recorded, never started), matter, esphome, iobroker, node-red, n8n, frigate, home-assistant
  4 rest       everything else (voice-support, wyoming-ov, music-assistant ... after HA)
"""
import json, subprocess, sys

T_DNS = {("network", "adguard-home")}
T_DATA = {
    ("databases", "postgresql"), ("databases", "mariadb"), ("databases", "redis"),
    ("databases", "influxdb-influxdb2"), ("databases", "memgraph"), ("databases", "superset-pg18"),
    ("kube-system", "authentik-pg"), ("office", "affine-pg"), ("office", "mealie-pg"),
    ("office", "paperless-db"), ("office", "sure-pg"), ("office", "penpot-db"),
    ("office", "nextcloud-mariadb"), ("media", "immich-postgres"),
    ("home-automation", "teslamate-postgres"), ("home-automation", "traccar-postgres"),
    ("home-automation", "mosquitto"), ("ai", "paperclip-postgresql"),
    ("download", "tube-archivist-redis"), ("download", "tube-archivist-elasticsearch"),
    ("monitoring", "elasticsearch-es-default"), ("security", "wazuh-indexer"),
}
T_MON = {
    ("monitoring", "prometheus-kube-prometheus-stack"), ("monitoring", "alertmanager-kube-prometheus-stack"),
    ("monitoring", "grafana"), ("monitoring", "uptime-kuma"), ("monitoring", "edot-collector"),
    ("security", "wazuh-manager-master"),
}
T_HOME = {(("home-automation", n)) for n in (
    "zigbee2mqtt", "matter-server", "esphome", "iobroker", "node-red", "n8n", "frigate", "home-assistant")}
# Operator-managed StatefulSets: the operator would undo a direct scale.
SPECIAL = {
    ("monitoring", "elasticsearch-es-default"): (
        ["kubectl annotate elasticsearch elasticsearch -n monitoring eck.k8s.elastic.co/managed=false --overwrite"],
        ["kubectl annotate elasticsearch elasticsearch -n monitoring eck.k8s.elastic.co/managed-"]),
    ("monitoring", "prometheus-kube-prometheus-stack"): (
        ["kubectl patch prometheus kube-prometheus-stack -n monitoring --type merge -p '{\"spec\":{\"paused\":true}}'"],
        ["kubectl patch prometheus kube-prometheus-stack -n monitoring --type json -p '[{\"op\":\"remove\",\"path\":\"/spec/paused\"}]'"]),
    ("monitoring", "alertmanager-kube-prometheus-stack"): (
        ["kubectl patch alertmanager kube-prometheus-stack -n monitoring --type merge -p '{\"spec\":{\"paused\":true}}'"],
        ["kubectl patch alertmanager kube-prometheus-stack -n monitoring --type merge -p '{\"spec\":{\"paused\":false}}'"]),
}
# Not Longhorn-mounting, but acts on ES while it is down: suspend with the rest.
EXTRA_CRONJOBS = [("monitoring", "elasticsearch-obs-recovery")]
EXTRA_OWNERS = ["ks:monitoring/elasticsearch"]


def k(*a):
    return json.loads(subprocess.check_output(["kubectl", *a, "-o", "json"]))


def tier(ns, name):
    key = (ns, name)
    return 0 if key in T_DNS else 1 if key in T_DATA else 2 if key in T_MON else 3 if key in T_HOME else 4


def inventory(out):
    vols = k("get", "volumes.longhorn.io", "-n", "storage")["items"]
    pvc2vol = {}
    for v in vols:
        ks = v["status"].get("kubernetesStatus", {})
        if ks.get("pvcName"):
            pvc2vol[(ks["namespace"], ks["pvcName"])] = v["metadata"]["name"]
    rows = []
    for kind in ("deployments", "statefulsets", "cronjobs"):
        for o in k("get", kind, "-A")["items"]:
            ns, name = o["metadata"]["namespace"], o["metadata"]["name"]
            if kind == "cronjobs":
                spec = o["spec"]["jobTemplate"]["spec"]["template"]["spec"]
                state = bool(o["spec"].get("suspend", False))
            else:
                spec = o["spec"]["template"]["spec"]
                state = o["spec"].get("replicas")
            claims = [x["persistentVolumeClaim"]["claimName"] for x in (spec.get("volumes") or []) if "persistentVolumeClaim" in x]
            if kind == "statefulsets":
                for t in o["spec"].get("volumeClaimTemplates") or []:
                    for i in range(o["spec"].get("replicas") or 0):
                        claims.append("%s-%s-%d" % (t["metadata"]["name"], name, i))
            lh = sorted({pvc2vol[(ns, c)] for c in claims if (ns, c) in pvc2vol})
            extra = kind == "cronjobs" and (ns, name) in EXTRA_CRONJOBS
            if not lh and not extra:
                continue
            lab = o["metadata"].get("labels", {})
            if lab.get("helm.toolkit.fluxcd.io/name"):
                owner = "hr:%s/%s" % (lab["helm.toolkit.fluxcd.io/namespace"], lab["helm.toolkit.fluxcd.io/name"])
            elif lab.get("kustomize.toolkit.fluxcd.io/name"):
                owner = "ks:%s/%s" % (lab["kustomize.toolkit.fluxcd.io/namespace"], lab["kustomize.toolkit.fluxcd.io/name"])
            else:
                owner = "operator"
            rows.append(dict(kind=kind[:-1], ns=ns, name=name, state=state, owner=owner,
                             tier=tier(ns, name), volumes=lh))
    rec = dict(rows=rows, volumes_total=len(vols),
               attached=sorted(v["metadata"]["name"] for v in vols if v["status"].get("state") == "attached"),
               detached=sorted(v["metadata"]["name"] for v in vols if v["status"].get("state") == "detached"))
    json.dump(rec, open(out, "w"), indent=1)
    wl = [r for r in rows if r["kind"] != "cronjob"]
    print("workloads=%d cronjobs=%d owners=%d volumes=%d attached=%d detached=%d" % (
        len(wl), len(rows) - len(wl), len({r["owner"] for r in rows if r["owner"] != "operator"}),
        len(vols), len(rec["attached"]), len(rec["detached"])))
    for t in range(5):
        print("tier%d: %s" % (t, " ".join("%s/%s" % (r["ns"], r["name"]) for r in wl if r["tier"] == t)))


def cmds(phase, path):
    rec = json.load(open(path))
    rows = rec["rows"]
    owners = sorted({r["owner"] for r in rows if r["owner"] != "operator"} | set(EXTRA_OWNERS))
    wl = [r for r in rows if r["kind"] != "cronjob"]
    cj = [r for r in rows if r["kind"] == "cronjob"]
    out = []
    if phase in ("suspend", "resume"):
        verb = phase
        for o in owners:
            t, rest = o.split(":")
            ns, name = rest.split("/")
            out.append("flux %s %s %s -n %s" % (verb, "helmrelease" if t == "hr" else "kustomization", name, ns))
        if phase == "suspend":
            for r in cj:
                out.append("kubectl patch cronjob %s -n %s --type merge -p '{\"spec\":{\"suspend\":true}}'" % (r["name"], r["ns"]))
        else:
            for r in cj:
                out.append("kubectl patch cronjob %s -n %s --type merge -p '{\"spec\":{\"suspend\":%s}}'" % (
                    r["name"], r["ns"], "true" if r["state"] else "false"))
    elif phase == "down":
        for t in (4, 3, 2, 1, 0):
            out.append("# --- tier %d down" % t)
            for r in sorted((r for r in wl if r["tier"] == t), key=lambda r: (r["ns"], r["name"])):
                if not r["state"]:
                    out.append("# skip %s/%s (replicas already %s)" % (r["ns"], r["name"], r["state"]))
                    continue
                out += SPECIAL.get((r["ns"], r["name"]), ([], []))[0]
                out.append("kubectl scale %s %s -n %s --replicas=0" % (r["kind"], r["name"], r["ns"]))
    elif phase == "up":
        for t in (0, 1, 2, 3, 4):
            out.append("# --- tier %d up (gate before the next tier: section 3.8)" % t)
            for r in sorted((r for r in wl if r["tier"] == t), key=lambda r: (r["ns"], r["name"])):
                if not r["state"]:
                    continue
                out.append("kubectl scale %s %s -n %s --replicas=%d" % (r["kind"], r["name"], r["ns"], r["state"]))
                out += SPECIAL.get((r["ns"], r["name"]), ([], []))[1]
    else:
        sys.exit("unknown phase " + phase)
    print("\n".join(out))


def verify(path, want_zero):
    """Read-only: every recorded workload at its target replica count, READY.
    want_zero=True checks the scaled-down state instead (0 pods left)."""
    rec = json.load(open(path))
    bad = 0
    for r in rec["rows"]:
        if r["kind"] == "cronjob":
            continue
        o = k("get", r["kind"], r["name"], "-n", r["ns"])
        spec, ready = o["spec"].get("replicas"), o["status"].get("readyReplicas") or 0
        cur = o["status"].get("replicas") or 0
        want = 0 if want_zero else (r["state"] or 0)
        ok = (cur == 0) if want_zero else (spec == want and ready == want)
        if not ok:
            bad += 1
            print("MISMATCH %s/%s/%s spec=%s pods=%s ready=%s want=%s" % (r["kind"], r["ns"], r["name"], spec, cur, ready, want))
    print("MISMATCHES=%d of %d workloads" % (bad, len([r for r in rec["rows"] if r["kind"] != "cronjob"])))
    return bad


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("verify-up", "verify-down"):
        sys.exit(1 if verify(sys.argv[2], sys.argv[1] == "verify-down") else 0)
    if len(sys.argv) == 3 and sys.argv[1] == "inventory":
        inventory(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == "cmds":
        cmds(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
```

## 8) Appendix: `etcd-gate.py` (read-only)

Used by §2.3, §3.3, §3.5, §3.8 and §4.8. Needs `kubectl` and `talosctl` on PATH (repo mise environment).

```python
#!/usr/bin/env python3
"""etcd + CI gate for plan longhorn-priority-class-critical. READ-ONLY.

  etcd-gate.py start [LOOKBACK_MIN=30] [AT_UNIX]   Prometheus history + etcd status + CI idle
  etcd-gate.py live  [SECONDS=120]                 no Prometheus: member /metrics delta + etcd status

Exit 0 = PASS, 1 = WAIT. Missing data is WAIT, never PASS.
AT_UNIX evaluates the Prometheus part at a past time (negative control only)."""
import json, re, subprocess, sys, time, urllib.parse, urllib.request

IPS = ["192.168.55.11", "192.168.55.12", "192.168.55.13"]
PROM = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?"
bad = []


def check(name, ok, detail):
    print("%-4s %-22s %s" % ("ok" if ok else "BAD", name, detail))
    if not ok:
        bad.append(name)


def run(*a):
    r = subprocess.run(a, capture_output=True, text=True, timeout=60)
    return r.stdout if r.returncode == 0 else ""


def prom(expr, at):
    q = {"query": expr}
    if at:
        q["time"] = at
    out = run("kubectl", "get", "--raw", PROM + urllib.parse.urlencode(q))
    try:
        return [float(r["value"][1]) for r in json.loads(out)["data"]["result"]]
    except (ValueError, KeyError):
        return []


def etcd_status():
    rows = [l.split() for l in run("talosctl", "-n", ",".join(IPS), "etcd", "status").splitlines()[1:]]
    ok = (len(rows) == 3 and all(len(r) == 14 for r in rows)          # a 15th token = ERRORS not empty
          and len({r[7] for r in rows}) == 1 and len({r[9] for r in rows}) == 1
          and all(r[11] == "false" for r in rows))
    check("etcd-status", ok, "members=%d leaders=%d terms=%s" % (len(rows), len({r[7] for r in rows if len(r) > 9}),
                                                               sorted({r[9] for r in rows if len(r) > 9})))


def ci_idle():
    n = 0
    for ns in ("ci-runner", "arc-build"):
        out = run("kubectl", "get", "pods", "-n", ns, "-o", "json")
        if not out:
            return check("ci-idle", False, "cannot read pods in " + ns)
        n += sum(p["status"].get("phase") not in ("Succeeded", "Failed") for p in json.loads(out)["items"])
    check("ci-idle", n == 0, "%d live CI pods" % n)
    out = run("kubectl", "get", "autoscalingrunnersets", "-A", "-o", "json")
    sets = json.loads(out)["items"] if out else []
    up = [s["metadata"]["name"] for s in sets if s["spec"].get("maxRunners") != 0]
    check("ci-paused", len(sets) == 5 and not up, "%d scale sets, not at maxRunners 0: %s" % (len(sets), up))
    h = run("kubectl", "get", "resourcequota", "ci-runner-quota", "-n", "ci-runner", "-o", "jsonpath={.status.hard.pods}")
    check("ci-shard-quota", h == "0", "ci-runner-quota pods hard=%s" % (h or "<unreadable>"))


def start(look, at):
    r = prom("min_over_time(etcd_server_has_leader[%dm])" % look, at)
    check("has-leader", len(r) == 3 and min(r) == 1, r)
    r = prom("increase(etcd_server_leader_changes_seen_total[%dm])" % look, at)
    check("leader-changes", len(r) == 3 and max(r) == 0, r)
    for m in ("wal_fsync", "backend_commit"):
        r = prom("max_over_time(histogram_quantile(0.99, sum by (instance,le) "
                 "(rate(etcd_disk_%s_duration_seconds_bucket[5m])))[%dm:1m])" % (m, look), at)
        check(m + "-p99", len(r) == 3 and max(r) < 0.050, ["%.0f ms" % (x * 1000) for x in r])
    r = prom('count(apiserver_request_total{resource="leases"})', at)      # no 5xx series is normal; no series at all is not
    check("lease-metric", len(r) == 1 and r[0] > 0, r)
    r = prom('sum(increase(apiserver_request_total{resource="leases",code=~"5.."}[%dm])) or vector(0)' % look, at)
    check("lease-5xx", len(r) == 1 and r[0] <= 50, r)
    etcd_status()
    ci_idle()


def scrape(ip):
    try:
        t = urllib.request.urlopen("http://%s:2381/metrics" % ip, timeout=5).read().decode()
    except OSError:
        return None
    g = lambda n: float(re.search(r"^%s (\S+)$" % n, t, re.M).group(1))
    b = {float(k): float(v) for k, v in re.findall(
        r'^etcd_disk_wal_fsync_duration_seconds_bucket\{le="([^"]+)"\} (\S+)$', t, re.M)}
    return g("etcd_server_has_leader"), g("etcd_server_leader_changes_seen_total"), b


def quantile99(d):
    """p99 from a histogram delta, linear inside the bucket (as PromQL); no samples = inf = BAD."""
    want, lo, seen = 0.99 * d[float("inf")], 0.0, 0.0
    for k in sorted(d):
        if d[k] > 0 and d[k] >= want:
            return lo + (k - lo) * (want - seen) / max(d[k] - seen, 1) if k != float("inf") else k
        lo, seen = k, d[k]
    return float("inf")


def live(secs):
    a = [scrape(ip) for ip in IPS]
    time.sleep(secs)
    b = [scrape(ip) for ip in IPS]
    for ip, x, y in zip(IPS, a, b):
        if not x or not y:
            check(ip, False, "metrics unreadable")
            continue
        d = {k: y[2][k] - x[2][k] for k in y[2]}
        n = d[float("inf")]
        p99 = quantile99(d)
        check(ip, x[0] == y[0] == 1 and y[1] == x[1] and p99 < 0.050,
              "has_leader=%d leader_changes=+%d fsyncs=%d p99=%.0f ms" % (y[0], y[1] - x[1], n, p99 * 1000))
    etcd_status()


if len(sys.argv) < 2 or sys.argv[1] not in ("start", "live"):
    sys.exit(__doc__)
arg = int(sys.argv[2]) if len(sys.argv) > 2 else None
start(arg or 30, sys.argv[3] if len(sys.argv) > 3 else None) if sys.argv[1] == "start" else live(arg or 120)
print("ETCD-GATE %s %s" % (sys.argv[1], "WAIT: " + ", ".join(bad) if bad else "PASS"))
sys.exit(1 if bad else 0)
```

## 9) Appendix: `tier-volumes.py` (read-only)

Used by §3.3 and §3.8.

```python
#!/usr/bin/env python3
"""READ-ONLY per-tier volume gate: tier-volumes.py INV.json TIER WANT
WANT = attached/healthy (scale-up) or detached/unknown (scale-down).
Exit 0 only if every volume of that tier's running-by-design workloads is in WANT."""
import json, subprocess, sys

inv, tier, want = sys.argv[1], int(sys.argv[2]), sys.argv[3]
if want not in ("attached/healthy", "detached/unknown"):
    sys.exit("bad WANT " + want)
need = sorted({v for r in json.load(open(inv))["rows"]
               if r["kind"] != "cronjob" and r["tier"] == tier and r["state"] for v in r["volumes"]})
p = subprocess.run(["kubectl", "get", "volumes.longhorn.io", "-n", "storage", "-o", "json"], capture_output=True, text=True)
now = {}
if p.returncode == 0:
    for v in json.loads(p.stdout)["items"]:
        s = v.get("status", {})
        now[v["metadata"]["name"]] = "%s/%s" % (s.get("state"), s.get("robustness"))
bad = [v for v in need if now.get(v) != want]
for v in bad:
    print("  ", v, now.get(v, "MISSING"))
ok = bool(need) and not bad
print("TIER%d volumes=%d bad=%d %s" % (tier, len(need), len(bad), "PASS" if ok else "FAIL"))
sys.exit(0 if ok else 1)
```

## 10) Appendix: `edit.py` (the Longhorn edit)

Run on a scratch copy in §2.4b and on the real file only by `lhpc-git.sh change` in §3.5.
Dry-tested 2026-12-21: 1 line replaced, 21 appended.

```python
import sys, pathlib
p = pathlib.Path(sys.argv[1]); t = p.read_text()
old1 = "        priorityClass: longhorn-critical\n"
assert t.count(old1) == 1, "anchor 1 not unique"
t = t.replace(old1, "        priorityClass: system-node-critical   # mirrors the top-level value below (plan longhorn-priority-class-critical)\n")
old2 = "    networkPolicies:\n      restrictInternalTraffic: false\n"
assert t.count(old2) == 1 and t.endswith(old2), "anchor 2 not at end of file"
t += """    # Longhorn priority class -> system-node-critical (operator decision 2026-12-12,
    # plan longhorn-priority-class-critical). WHY: on 2026-12-11 the kubelet's
    # critical-pod admission preempted the nuc14-01 instance-manager (priority
    # longhorn-critical = 1e9 < 2e9, so "non-critical" to the kubelet) and 10 pods
    # ran ~16 h on dead ext4 mounts. A pod at >= 2e9 is critical and the kubelet
    # never preempts it for a static pod (k8s pkg/kubelet/types Preemptable()).
    # TOP LEVEL on purpose (the `longhorn:` block above is INERT). Two keys:
    #  - defaultSettings.priorityClass renders priority-class into the
    #    longhorn-default-setting ConfigMap, which longhorn-manager syncs INTO the
    #    `priority-class` Setting CR (datastore UpdateCustomizedSettings). A
    #    git Setting CR alone would be overwritten from that ConfigMap
    #    ("longhorn-critical", chart default) on the next manager start.
    #    Longhorn applies it to IMs, CSI, engine-image and share-manager pods
    #    ONLY while every volume is detached (setting_controller
    #    updatePriorityClass) -- never change it outside a full-detach window.
    #  - longhornManager.priorityClass: the manager DaemonSet is user-deployed and
    #    is not covered by the setting. UI and driver-deployer stay longhorn-critical.
    defaultSettings:
      priorityClass: system-node-critical
    longhornManager:
      priorityClass: system-node-critical
"""
p.write_text(t)
```

## 11) Appendix: `lhpc-git.sh` (all git steps)

Used by §2.4b, §3.0, §3.2, §3.5, §3.11, §5.1 and §5.5. It works in a private clone, `$W/repo`, and
starts every action from origin/main, so leftovers of an earlier run never reach GitHub. Tested
2026-12-21 under bash 3.2 against a scratch origin (GitHub was only read):

- **Shared checkout** with a foreign unpushed commit, a staged and a dirty file: none of it reached
  origin, and the checkout was unchanged after all runs.
- **Rejected push** for pause, unpause and change: rebased, pushed again, recorded SHA is on origin.
  The same line changed by someone else in between: STOP, nothing of ours on origin.
- **Offline**: before the start, STOP and no `.pre` file. During the push, once with the commit landed
  and once not: STATE UNKNOWN, undo STOPs while offline and is OK afterwards; origin is as before. The
  §5.5 block gave up at its time limit and was OK later. An unreachable address fails in 10 s per try.
- **`$W` wiped** after pause and after change: found by subject and undone. Wiped and offline: STOP.
- Every action twice in a row: no second commit. A crash with an uncommitted edit or an unpushed
  commit: thrown away, and `unpause` did not send the unpushed Longhorn commit.
- File moved since the render proof, the same lines edited later by someone else, CI paused by an
  unknown commit, damaged clone: STOP. After `rm -rf $W/repo` the damaged clone worked again.
- All four actions with the real files and the real commit hooks, pushed to a local copy of this
  repo: 6 and 1 files as expected, net change 0. The first clone from GitHub took 6 s (42 MB).

```bash
#!/bin/bash
# Git steps of plan longhorn-priority-class-critical, in a private clone ($W/repo).
#   lhpc-git.sh sync | pause | unpause | change | unchange
# Last line is "<action> OK ..." (exit 0) or "STOP: ..." (exit 1). It never force-pushes, never
# touches the shared checkout, and only commits the files listed below. Every action starts from
# origin's state: whatever an earlier run left unpushed in the clone is thrown away.
W=${W:-/tmp/longhorn-priority-class-critical}; mkdir -p "$W"
unset SWEEP_PG_DSN GIT_INDEX_FILE GIT_DIR GIT_WORK_TREE
export GIT_SSH_COMMAND='ssh -o BatchMode=yes -o ConnectTimeout=10 -o ServerAliveInterval=10 -o ServerAliveCountMax=3'   # offline = fail fast
SHARED=${SHARED:-/Volumes/MacOffload/code/cberg-home-nextgen}; REPO=$W/repo      # private clone: no other session commits here
[ -d "$REPO/.git" ] || { git clone -q --reference-if-able "$SHARED" "$(git -C "$SHARED" remote get-url origin)" "$REPO" \
  && git -C "$REPO" config core.hooksPath .githooks; } || { echo "STOP: clone failed, nothing changed"; exit 1; }
cd "$REPO" || { echo "STOP: no repo"; exit 1; }
[ ! -L "$REPO" ] && [ "$(git rev-parse --absolute-git-dir 2>/dev/null)" = "$(pwd -P)/.git" ] \
  || { echo "STOP: clone damaged, or $REPO is not our own clone; nothing changed"; exit 1; }
B=kubernetes/apps
CI=("$B/arc-build/absenty-build-runners/app/helmrelease.yaml" "$B/arc-build/rainbow-rescue-build-runners/app/helmrelease.yaml"
    "$B/arc-build/the-ninth-banner-build-runners/app/helmrelease.yaml" "$B/ci-runner/the-ninth-banner-browser-runners/app/helmrelease.yaml"
    "$B/ci-runner/the-ninth-banner-runners/app/helmrelease.yaml" "$B/ci-runner/the-ninth-banner-tests/app/resource-limits.yaml")
LH=("$B/storage/longhorn/app/helmrelease.yaml")
S_PAUSE='chore(ci-runner): pause CI for the Longhorn full-detach window'
S_CHANGE='feat(longhorn): priority class system-node-critical for system pods'
stop() { echo "STOP: $*"; exit 1; }
abort_rebase() { if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then git rebase --abort; fi; }

sync() {                                   # clone = origin, exactly
  abort_rebase
  git fetch -q || return 1
  git reset -q --hard '@{u}'
}
push() {                                   # a rejected push: rebase onto origin, then push again, 3 tries
  local i
  for i in 1 2 3; do
    git push -q && return 0
    echo "push rejected, try $i"; git pull -q --rebase || { abort_rebase; return 1; }
  done
  return 1
}
files_of() { git show --format= --name-only "$1" | sort; }
find_ours() {                              # find_ours SUBJECT SINCE FILE... -> SHA, only if it holds exactly these files
  local s=$1 since=$2 c; shift 2
  c=$(git log -1 --format=%H --grep="^$s" ${since:+"$since.."}HEAD)
  [ -n "$c" ] || return 1
  [ "$(files_of "$c")" = "$(printf '%s\n' "$@" | sort)" ] || return 2
  echo "$c"
}
reverses() { git show --format= "$1" | git apply -R --check 2>/dev/null; }      # is the commit still in effect?

apply_and_push() {                         # apply_and_push RECORD SUBJECT EDIT_FN FILE...
  local rec=$1 subj=$2 fn=$3 c; shift 3
  sync || stop "GitHub not reachable or clone damaged; nothing changed"
  if [ -s "$W/$rec.pre" ] && c=$(find_ours "$subj" "$(cat "$W/$rec.pre")" "$@") && reverses "$c"; then
    echo "already on origin"; echo "$c" > "$W/$rec.txt"; git show --stat --format='%H %s' "$c"; return 0
  fi
  git rev-parse HEAD > "$W/$rec.pre"; rm -f "$W/$rec.txt"      # .pre exists = from here on a commit of ours may be on origin
  if ! $fn "$@" || ! git commit -q --only "$@" -m "$subj (plan longhorn-priority-class-critical)" -m "Co-Authored-By: Claude Code <noreply@anthropic.com>"; then
    git reset -q --hard '@{u}'; rm -f "$W/$rec.pre"; stop "edit or commit failed; nothing changed"
  fi
  if ! push; then
    git fetch -q || stop "PUSH STATE UNKNOWN: GitHub is not reachable"
    if ! git merge-base --is-ancestor HEAD '@{u}'; then
      git reset -q --hard '@{u}'; rm -f "$W/$rec.pre"; stop "push failed; nothing changed"
    fi
  fi
  c=$(find_ours "$subj" "$(cat "$W/$rec.pre")" "$@") || stop "pushed, but the commit is not found by subject; read git -C $REPO log -5 --stat"
  echo "$c" > "$W/$rec.txt"; git show --stat --format='%H %s' "$c"
}
undo() {                                   # undo RECORD SUBJECT FILE...
  local rec=$1 subj=$2 c since=; shift 2
  sync || stop "GitHub not reachable or clone damaged; nothing undone"
  [ -s "$W/$rec.pre" ] && since=$(cat "$W/$rec.pre")
  c=$(find_ours "$subj" "$since" "$@")
  case $? in
    1) if [ "$rec" = ci-pause ]; then git grep -q -e '^    maxRunners: 0$' -e '^    pods: "0"$' HEAD -- "$@" && stop "CI is paused in git, but no pause commit is found by subject"
       elif [ -s "$W/$rec.txt" ]; then stop "$(cat "$W/$rec.txt") was recorded, but is not found by subject"; fi
       rm -f "$W/$rec.pre"; echo "no commit to undo"; return 0;;
    2) stop "commit found, but its file list is not the expected one";;
  esac
  if ! reverses "$c"; then
    git show --format= "$c" | git apply --check 2>/dev/null || stop "$c does not reverse cleanly; someone edited these files"
    echo "$c is already undone"; rm -f "$W/$rec".{pre,txt}; return 0
  fi
  git show --format= "$c" | git apply -R || stop "reverse apply failed"
  git commit -q --only "$@" -m "Revert: $subj" -m "Undoes $c (plan longhorn-priority-class-critical)." || stop "revert commit failed; nothing undone"
  [ "$(files_of HEAD)" = "$(printf '%s\n' "$@" | sort)" ] || stop "revert commit has the wrong files; not pushed"
  push || stop "revert NOT PUSHED; run this action again"
  rm -f "$W/$rec".{pre,txt}; git log -1 --stat --format='%H %s' --grep="^Revert: $subj" HEAD
}

edit_ci() {
  sed -i '' -e 's/^    minRunners: [0-9][0-9]*$/    minRunners: 0/' -e 's/^    maxRunners: [0-9][0-9]*$/    maxRunners: 0/' "${CI[@]:0:5}"
  sed -i '' 's/^    pods: "33"$/    pods: "0"/' "${CI[5]}"
  [ "$(grep -h -c '^    m[ai][xn]Runners: 0$' "${CI[@]:0:5}" | tr '\n' ' ')" = "2 2 2 2 2 " ] && [ "$(grep -c '^    pods: "0"$' "${CI[5]}")" = 1 ]
}
edit_lh() {                                # the file must equal the one whose render was proven in 2.4b
  cmp -s "$W/hr-head.yaml" "$1" || { echo "helmrelease.yaml moved since the render proof: run 2.4b again"; return 1; }
  python3 -I "$W/edit.py" "$1" && cmp -s "$W/hr-scratch.yaml" "$1"
}

case "$1" in
  sync)     sync || stop "GitHub not reachable or clone damaged; nothing changed";;
  pause)    apply_and_push ci-pause "$S_PAUSE" edit_ci "${CI[@]}";;
  unpause)  undo ci-pause "$S_PAUSE" "${CI[@]}";;
  change)   apply_and_push head-change "$S_CHANGE" edit_lh "${LH[@]}";;
  unchange) undo head-change "$S_CHANGE" "${LH[@]}";;
  *) stop "usage: lhpc-git.sh sync|pause|unpause|change|unchange";;
esac || exit 1
echo "$1 OK HEAD=$(git rev-parse HEAD) origin=$(git rev-parse '@{u}')"
```
