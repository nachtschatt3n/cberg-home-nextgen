---
plan_id: talos-linux-1.14.6
component: talos
supersedes: talos-linux-1.14.5
pr: 248
kind: infra
current: v1.14.1
target: v1.14.7   # RETARGETED IN PLACE 2026-11-27 from v1.14.6 (plan_id kept; §1.0). Kubernetes Phase K is DEFERRED out of this plan (§3.2)
update_type: patch
risk: high
est_duration_min: 180
needs_reboot: true
post_apply_gates: [ha-voice-link]   # a drain evicts the HA pod: voice-link gate after every HA restart (§3.1 item 6, §4.4; docs/sops/home-assistant-updates.md Step 9)
exclusive: true
touches:
  namespaces:
  - flux-system
  - my-software-production
  - my-software-development
  - my-software-showcase
  - kube-system
  - storage
  - network
  - monitoring
  - security
  - home-automation
  - office
  - backup
  - ALL (cluster-wide)
  resources:
  - kubernetes/bootstrap/talos/talconfig.yaml
  - runbooks/auto-update-policy.yaml
  - .mise.toml
  - kubernetes/bootstrap/talos/clusterconfig/
  - node/k8s-nuc14-01
  - node/k8s-nuc14-02
  - node/k8s-nuc14-03
  - 'etcd (3 members, 3.7.1 -> 3.7.4: Talos v1.14.7 DefaultEtcdVersion, NOT pinned in machine config — re-measured 2026-10-31; live 3.7.1 x3 2026-11-27; storage stays 3.7.0; defrag §3.8.0 + snapshot §3.8a)'
  - all Longhorn replicas (154 = 77 volumes x numberOfReplicas 2, re-counted live 2026-11-27)
  - imageupdateautomation (every main-pushing one NOT already suspended — 4 of 6 on 2026-10-31; enumerated live at §2.0b)
  - 'kernel sysctl kernel.modprobe: '''' -> /sbin/modprobe on every node (v1.14.5 Talos default, §1.2; measured empty 2026-10-31)'
  - 'backup/offsite restic Jobs (offsite-seed-*, nightly offsite-backup-apps/-core): must be finished (none Running) before ANY drain, section 2.3; never suspended (a suspended Job counts its deleted pod as failed and backoffLimit is 0); premise offsite-restic-seed-not-running'
  - kernel 6.18.51 -> 6.18.65 on every node (v1.14.7; the v1.14.6 -> v1.14.7 node-visible delta is kernel 6.18.63 -> 6.18.65, etcd 3.7.3 -> 3.7.4, libseccomp 2.6.2, kernel MEMORY_FAILURE on, logind D-Bus broker fix; Flannel 0.28.11 is inert, we run Cilium)
  shared:
  - apiserver
  - flux
  - etcd
  - cni/cilium
  - coredns
  - storage/longhorn
  - gateway/envoy
  - public-edge
  - authentik
  - cert-manager
  - monitoring
  - igpu-i915
  - home-automation-pinned
  - node-power-thermal
  - cifs-share
  - flux-source
  - git-main
  - talos-machineconfig
  - offsite-backup
depends_on:
- longhorn-1.13.0
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
- absenty-drop-npm-runtime   # (b) node roll evicts arc-build runners mid-image-build and both absenty pods
- absenty-production-rebaseline   # (b) drains evict absenty + detach RWO volumes; s4 Ready/served-asset gates unjudgeable mid-roll
- anythingllm-1.20   # (b) node roll evicts anythingllm, RWO re-attach races Recreate roll + boot migration
- app-template-5.4.0   # (b) evicts all 77 consumers, swaps CNI/storage/gateway pods; 4.1 pod-UID gate meaningless
- authentik-2026.11.0   # (b)+(c) drains evict authentik mid forward-only migration; etcd restart breaks pre-check 0b
- bitnamilegacy-exit-nextcloud-db   # (b) re-attaches nextcloud DB volumes + restarts etcd; 2a GO gate / step 8 proof unjudgeable
- edot-collector-0.167.0   # (b)+(c) evicts sole edot replica; per-node kmsg gate 4.4 unjudgeable near a roll
- envoy-gateway-1.10.1   # (b) drains compete for gateway PDB disruptions (s6.2) and restart pods s4.1-4.5 judge
- etcd-timeouts-5000-500   # (b)+(d) etcd 3.7.1->3.7.4 under its etcd restarts; must follow Talos roll + >=24h soak
- float-tag-pinning   # (b) drain before pin reschedules float-tag pods onto new floats, voiding digest premises
- flux-fleet-0.65.0   # (b) restarts six Flux controllers (gate 4.4 asserts none) and etcd under gate 2 a0
- flux-oci-chart-sources   # (b)+(c) restarts source-controller (cold cache) + rebuilds Longhorn under source migration
- flux-reconciler-impersonation   # (b)+(c) restarts kustomize/helm-controller; breaks gates C1/C3 and the revert path
- grafana-14.9.0   # (b) drain evicts grafana (RWO grafana-config) mid Recreate roll and s4 gates
- helm-drift-detection   # (b) restarts helm/kustomize-controller + every HR workload; P1 settled checks unjudgeable
- intel-fleet-0.37.3   # (b)+(c) i915 consumers + plugin DS reschedule; s4.1/4.3/4.6 gates unjudgeable
- kube-prometheus-stack-94.7.1   # (b)+(c) node roll + etcd move; kps 24h lookback gates and no-roll premises fail
- longhorn-1.13.0   # (b)+(d) roll under storage engine change; depends_on with >=2 green backups between
- longhorn-priority-class-critical   # (b)+(c) restarts every instance-manager + rebuilds replicas under this storage change
- mac-tooling-pins-2026-11   # (a) both edit .mise.toml and runbooks/auto-update-policy.yaml
- makemkv-26.12.2   # (b) reboots evict makemkv (i915) and remount its Longhorn+CIFS volumes mid Recreate
- mealie-3.32.0   # (b) roll moves mealie + mealie-pg and their RWO volumes mid-window, restarts etcd
- media-naming-p3   # (b) remounts CATASTROPHIC-tier media shares under in-flight renames; breaks 4(b)/4(e)
- memgraph-3.15.0   # (b) roll + replica rebuild evicts memgraph's single RWO pod
- nextcloud-mcp-0.263.0   # (b) node roll evicts nextcloud-mcp and Nextcloud, restarts etcd
- nextcloud-notify-push-35.0.4   # (b) drain mid occ upgrade/rsync leaves Nextcloud stuck in maintenance, half-migrated DB
- open-webui-0.14.0   # (b) reschedules open-webui-0 + RWO re-attach; voids 4.0 timing guard and 4.3/4.4 gates
- otbr-0.4.0   # (b) reboots nuc14-03 (otbr's node), flushes host netfilter; voids 2.5 baseline + 4.x gates
- otbr-thread-rcp-recovery   # (b)+(c) nuc14-03 reboot near scale-up reads as RCP failure in gates 4.3/4.5/4.6
- otel-operator-0.29.1   # (b)+(c) recreates every daemon-collector pod; 4.4 per-node presence gate unattributable
- pgadmin-9.20.0   # (b) evicts pgadmin + RWO re-attach; our s4.3 assertion reads deploy/pgadmin
- pgvector-fleet-1.0.0   # (b) roll reboots nuc14-01 where all three pgvector servers run
- phonon-tts-0.8.2   # (b) reschedules phonon pod, invalidates V4 canary T0, re-attaches RWO model volume
- plex-1.43.6.11212   # (b) reboots GPU node nuc14-01 (plex), remounts CIFS, rebuilds plex-config replicas
- redis-fleet-8.12.2   # (b) evicts redis pods + two durable RWO volumes mid-leg
- superset-0.23.1   # (b) restarts superset-pg18 and rebuilds replicas under its metadata-DB volume
- talos-power-tuning-ab   # (a)+(d) same 3 nodes' machine config; A/B must re-baseline on new kernel in a later window
- trmnl-ha-0.15.10   # (b) evicts trmnl-ha pod, voiding check 6 (restart=0) and roll attribution
# plan-refine 2026-11-26: dead ref(s) immich-machine-learning-3.4.1, immich-server-3.4.1, iobroker-v12.0.0-digest-005ba9c, music-assistant-skill-b1ef33a, nextcloud-9.4.3, tube-archivist-elasticsearch-9.5.5, unpoller-5.9.5 pruned
capability_change: true
rollback_class: git-revert
security_ref: F-f3f2af15
finding_refs:
- F-27a3f024   # etcd churn (open; the real blocker)
- F-33873912   # etcd churn
- F-94f3d2b3   # churn linked to CI-runner CPU saturation on nuc14-01/02 (cause is not ours)
- F-8bfd22b9   # CI maxRunners saturating nodes
- F-912f4778
- F-f3f2af15
- F-c0de81ca
- F-b2d00c28
- F-2cb2dbc9
- F-e8bb3113
- F-3625b9f6
status: blocked   # 2026-12-14 final scheduler: BLOCKED: etcd leader churn 16-20/24h (limit 5.5); depends_on longhorn-1.13.0 (blocked); target stale (v1.14.8 published) -> re-derive every pinned value, then fresh review. Earliest free sun-attended 2027-01-03
blocked_reason: "2026-12-08 re-plan (section 1.0b): etcd is NOT quiet. Leader changes 46-47 in 24 h and 167-182 in 7 d (limit 5.5 per 24 h, section 2.1a), 4 in the last 2 h (limit 0); the 24 h line was satisfiable in 21 of 169 hourly reads in the last 7 d and in none since 2026-12-02. Owned by F-27a3f024 / F-33873912, not by this plan. Second blocker: depends_on longhorn-1.13.0 is draft and not executed (chart 1.12.2 live). Unblock = both gates of section 2.1a lines 1-2 pass on the morning of a sun-attended slot AND the dependency is executed or dropped by the operator; then status draft and a fresh review."
window: null   # 2026-12-14: blocked, no window
premises:
- id: nodes-on-v1.14.1
  why: '`current:` claims all three nodes run v1.14.1. A node already on v1.14.4/v1.14.5, a node still on something older, or a fourth node prints a different string and fails.'
  run: kubectl get nodes -o jsonpath='{.items[*].status.nodeInfo.osImage}'
  expect_exact: Talos (v1.14.1) Talos (v1.14.1) Talos (v1.14.1)
- id: etcd-protocol-3.7
  why: Pre-window etcd is one server_version group, 3.7.x, count 3 (3.7.1 x3 re-read 2026-10-31 via talosctl etcd status; live 2026-11-27 count 3 at 3.7.1). A mixed cluster (a half-done earlier roll) prints a second group and fails. After this roll the same query must read 3.7.4 x3 (§4.3 CONTENTS ASSERTION 6). Reads Prometheus through the apiserver service proxy.
  run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count%20by%20(server_version)%20(etcd_server_version)'
  expect_matches: ^\{"status":"success","data":\{"resultType":"vector","result":\[\{"metric":\{"server_version":"3\.7\.[0-9]+"\},"value":\[[0-9.]+,"3"\]\}\]\}\}$
- id: etcd-wal-fsync-p99-below-50ms-24h
  why: 'SUSTAINED-shift detector (restated 2026-12-08, section 1.0b): the WORST member''s WAL fsync p99 over 24 h is below 50 ms. It replaces the 10-minute premise, which is a window-moment reading and failed a static check at random (52 burst episodes of 5-30 min in 7 d, so a single 10-min read fails about 1 time in 20, 1 in 5 at 23Z). The 10-minute < 50 ms HARD gate is NOT relaxed: it is section 2.1a line 4 and `etcdquiet.py` (section 2.2) at the GO, twice at window start and before EVERY drain. Measured 2026-12-08 over 7 d at 15-min steps (673 points): 24.1-28.0 ms, never failing; live 0.02652. It CAN fail: the same expression over 1 h read 0.071-0.105 on 2026-12-04 23:06-23:56Z, and a disk whose tail moved into the 32-64 ms bucket for a day prints 0.05+. NaN / null (unscraped histogram) match nothing and fail closed. Regex unchanged from the 10-min premise (dry-tested: "0.0265", "0.0499" pass; "0.0529", "0.05", "0.1189", "NaN", "null" fail).'
  run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=max(histogram_quantile(0.99,sum%20by%20(le,instance)(rate(etcd_disk_wal_fsync_duration_seconds_bucket%5B24h%5D))))' | jq -r '.data.result[0].value[1]'
  expect_matches: ^0\.0[0-4]\d*$
- id: factory-publishes-schematic-v1.14.7
  why: 'The Image Factory serves the OCI index for our schematic at v1.14.7 and its linux/amd64 entry is the digest measured 2026-11-27 (sha256:2db295cf...e8fd; the first request after a release builds the image on demand and can take minutes, so a premise timeout (60 s) on a COLD factory is a retry-once, not a NO-GO; section 3.1 is the hard gate with the v9.9.9 -> 404 control, re-run 2026-11-27: v1.14.7 HTTP 200, v9.9.9 HTTP 404). Content-pinned: an intercepting middlebox answering every path, or a silently re-published tag, fails it.'
  run: kubectl --kubeconfig=/dev/null --server=https://factory.talos.dev --token=none get --raw /v2/installer/43b3cbfc2957259b4588d362709d47387607901d4d3506c1ea46d7ea74cb99a3/manifests/v1.14.7
  expect_matches: '"mediaType":"application/vnd\.oci\.image\.index\.v1\+json".*"digest":"sha256:2db295cf669f2fb7b9f91bebcded5b965656fd17d97eb3dd7c21f89eb0fce8fd","platform":\{"architecture":"amd64","os":"linux"\}'
- id: talos-v1.14.7-installable
  why: The factory still lists v1.14.7 as installable (the 1.14 MINOR LINE at the reviewed patch; a NEWER 1.14.x patch does not fail this premise - it is the in-window section 2.4 decision, default stay on v1.14.7, F-56452df7). Fails when v1.14.7 disappears from the list (pulled release) or the factory answers with something that is not the version array; the closing quote anchors against "v1.14.70". Live 2026-11-27 list ends at "v1.14.7".
  run: kubectl --kubeconfig=/dev/null --server=https://factory.talos.dev --token=none get --raw /versions
  expect_matches: ^\[.*"v1\.14\.7".*\]$
- id: multidoc-migration-applied-on-all-nodes
  why: The 2026-10-04 multidoc migration (a7965251) put a KubeAPIServerConfig document into every node's live machine config. Expect 3; anything else means a node lost the multi-document config — STOP.
  run: 'talosctl --nodes=192.168.55.11,192.168.55.12,192.168.55.13 get machineconfig v1alpha1 -o yaml | grep -c ''kind: KubeAPIServerConfig'''
  expect_exact: '3'
- id: no-pending-machineconfig-per-node
  why: 'Intent: NO config change is pending that would land on the reboot. On v1.14.1 every node carries exactly two MachineConfig resources: `v1alpha1` (config.ActiveID, the running config) and `persistent` (config.PersistentID, the copy saved to disk). Talos v1.14.1 pkg/machinery/resources/config/machine_config.go documents that PersistentID is AHEAD of the active config after a --mode=staged apply and BEHIND it after --mode=try; the two specs are equal only when nothing is staged. (The 2026-10-01 measurement of a single v1alpha1 id predates the 2026-10-04 multidoc migration + sysfs-caps apply-configs, after which `persistent` reappeared; measured 2026-10-05: persistent v2 / v1alpha1 v3 on all three nodes, specs equal, 16459 chars.) The specs carry machine secrets, so they are compared INSIDE jq and never printed or stored; the output is only node, sorted id list, and spec-equality. plan-premises.py allows no hashing tool, and in-memory equality is stricter than a hash compare anyway.
    AMENDED 2026-11-16 (the carried 1.14.5 regex FAILED live): node .11 now carries ONLY `v1alpha1` (no `persistent` resource) while .12/.13 carry both — most likely the aborted 2026-11-03 etcd-timeouts NOW run apply + rollback on .11; the specs are equal, so nothing is staged. A single `v1alpha1` id is the clean 2026-10-01 form, so the regex now accepts either id list per node. FAILS on: specs differing (true -> false), any extra id (e.g. a third resource), a missing `persistent`, or an unreachable node (pipefail). Negative control 2026-10-05: appending a byte to node .12''s persistent spec in-stream printed false for .12; injecting a third id on .13 printed its 3-id list and false. STOP on failure and find out what staged it.'
  run: talosctl --nodes=192.168.55.11,192.168.55.12,192.168.55.13 get machineconfig -o json | jq -sc 'group_by(.node)[]' | jq -c 'sort_by(.metadata.id)' | jq -c '[.[0].node, map(.metadata.id), unique_by(.spec)[1] == null]'
  expect_matches: ^\["192\.168\.55\.11",\[("persistent",)?"v1alpha1"\],true\]\s+\["192\.168\.55\.12",\[("persistent",)?"v1alpha1"\],true\]\s+\["192\.168\.55\.13",\[("persistent",)?"v1alpha1"\],true\]$
- id: longhorn-all-volumes-replica-2
  why: 'A RULE, not a count: every Longhorn volume has numberOfReplicas 2 (77 volumes on 2026-11-27; 79 on 2026-10-31; 80 on 2026-10-17; 94 on 2026-10-01). §2.5 measures the live set and §3.11 gates against that recording. Any volume at 1 or 3 changes the one-node-down arithmetic; an empty list fails.'
  run: kubectl get volumes.longhorn.io -n storage -o jsonpath='{.items[*].spec.numberOfReplicas}'
  expect_matches: ^2( 2)*$
- id: no-volume-with-stale-replica-timeout-0
  why: 'F-b91ef6e5 (resolved 4af5b6bc) set staleReplicaTimeout 20/30 on every volume so failed replicas after a drain are garbage-collected; on 2026-09-27 two volumes at 0 blocked the replica-total gate. Measured 2026-10-17: 31 volumes at 20, 49 at 30, none at 0. A 0 creeping back means §3.11 will need the manual cleanup of talos-upgrade.md §14.4 — re-price.'
  run: kubectl get volumes.longhorn.io -n storage -o jsonpath='{.items[*].spec.staleReplicaTimeout}'
  expect_matches: ^(20|30)( (20|30))*$
- id: backup-cronjob-exists
  why: §2.6 names storage/daily-backup-all-volumes (NOT the stale backup-of-all-volumes). Schedule is UTC (no timeZone set). Missing object fails.
  run: kubectl get cronjob -n storage daily-backup-all-volumes -o jsonpath='{.metadata.name} {.spec.schedule} tz=[{.spec.timeZone}]'
  expect_exact: daily-backup-all-volumes 0 23 * * * tz=[]
- id: pgadmin-selector
  why: §4.3 CONTENTS ASSERTION 1 writes through deploy/pgadmin (PVC pgadmin-data at /var/lib/pgadmin, measured 2026-10-01; selector re-read 2026-10-17) and selects its pod with app=pgadmin.
  run: kubectl get deploy -n databases pgadmin -o jsonpath='{.spec.selector.matchLabels}'
  expect_exact: '{"app":"pgadmin"}'
- id: etcd-latency-histograms-scraped
  why: §2.3b and §3.10b gate on the worst 5m-p99 of etcd WAL fsync and backend commit. An unscraped histogram reads EMPTY and a "< 50 ms" check would pass on no data. Expects 3 fsync + 3 commit series (6); a lost etcd target prints 4 or 5, no data prints null. Scalar via jq since 2026-11-27 (live 6).
  run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(etcd_disk_wal_fsync_duration_seconds_count)%20%2B%20count(etcd_disk_backend_commit_duration_seconds_count)' | jq -r '.data.result[0].value[1]'
  expect_exact: '6'
- id: kustomize-controller-write-metric-scraped
  why: The < 5 MB/s kustomize-controller gate reads cAdvisor container_fs_writes_bytes_total for container=manager. The filter must select exactly one series; null (not scraped) or 2 (double count) fails here. Scalar via jq since 2026-11-27 (live 1).
  run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(container_fs_writes_bytes_total%7Bnamespace%3D%22flux-system%22%2Ccontainer%3D%22manager%22%2Cpod%3D~%22kustomize-controller-.*%22%7D)' | jq -r '.data.result[0].value[1]'
  expect_exact: '1'
- id: kubelets-on-1.36.0
  why: Kubelet is v1.36.0 x3 and this plan must leave it there (Phase K DEFERRED, section 3.2; a node OS roll does not move kubelet because talconfig pins kubernetesVersion). Anything else means a partial earlier upgrade-k8s run (read PROC §5.5 first) or someone already upgraded.
  run: kubectl get nodes -o jsonpath='{.items[*].status.nodeInfo.kubeletVersion}'
  expect_exact: v1.36.0 v1.36.0 v1.36.0
- id: talconfig-pins-1.36.0
  why: 'The node roll keeps Kubernetes at v1.36.0: talconfig must still pin exactly this line (Renovate PR #233 now proposes v1.36.7 on it; it must NOT land before or during this roll). A different value means the Kubernetes pin moved under the roll and genconfig/§3.6 validation would render a different control plane.'
  run: 'grep -c ''^kubernetesVersion: v1.36.0$'' kubernetes/bootstrap/talos/talconfig.yaml'
  expect_exact: '1'
- id: apiserver-configs-on-1.36.0
  why: 'Talos'' own APIServerConfig resources (what upgrade-k8s patches) carry v1.36.0 on all nodes: 6 image lines across 3 nodes, measured 2026-10-05. Pre-roll fact; Phase K is deferred, so it must still read 6 after the roll too.'
  run: 'talosctl --nodes=192.168.55.11,192.168.55.12,192.168.55.13 get apiserverconfigs -o yaml | grep -c ''image: registry.k8s.io/kube-apiserver:v1.36.0'''
  expect_exact: '6'
- id: build-info-scraped-12
  why: 'kubernetes_build_info at v1.36.0: 12 series (apiserver, kubelet, kube-scheduler, kube-controller-manager x3). Fewer means a scrape job went blind (PROC §4.4 uses it as a floor); more or a different version means a component already moved. Scalar via jq since 2026-11-27 (live 12).'
  run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=count(kubernetes_build_info%7Bgit_version%3D%22v1.36.0%22%7D)' | jq -r '.data.result[0].value[1]'
  expect_exact: '12'
- id: bootstrap-inventory-7
  why: 'upgrade-k8s prunes against this SSA inventory (7 entries, 2026-10-05). Kept although Phase K is deferred: it is the baseline the follow-up Kubernetes plan inherits, and a changed count now means something outside this plan touched the bootstrap set before a node roll.'
  run: kubectl get configmap -n kube-system talos-bootstrap-manifests-inventory -o jsonpath='{.data}'
  expect_matches: ^\{(?:"[^"]+":"[^"]*",?){7}\}$
- id: longhorn-rebuild-limit-2
  why: '§3.11 and §7 price the roll at concurrent-replica-rebuild-per-node-limit 2 — the operator''s 2026-10-13 etcd-protection decision (1696a127), owned by Flux through the Setting CR in kubernetes/apps/storage/longhorn/app/concurrency-settings.yaml. It was 8 when talos-linux-1.14.2 was priced (that plan''s premise longhorn-rebuild-limit-8 FAILS today: got ''2''). A different value means someone moved the knob again: re-price (§7) rather than run. This plan never changes the limit; a value of 8 (or anything but 2) fails the premise so a stale price cannot be executed.'
  run: kubectl get settings.longhorn.io -n storage concurrent-replica-rebuild-per-node-limit -o jsonpath='{.value}'
  expect_exact: '2'
sops_refs:
- docs/sops/talos-upgrade.md
- docs/sops/etcd.md
- docs/sops/application-update.md
- docs/sops/longhorn.md
- docs/sops/storage-safety.md
- docs/sops/backup.md
- docs/sops/disaster-recovery.md
- docs/sops/verification-contents-not-shape.md
- docs/sops/monitoring.md
- docs/sops/unifi-device-firmware.md
- docs/sops/maintenance-windows.md
generated: '2026-11-16'   # re-planned in place 2026-12-08 (see 1.0b: fsync premise restated, status blocked on etcd churn); 2026-12-04 (see 1.0a); earlier 2026-11-27 (upgrade-planner, nightly window Step 0.5): v1.14.6 -> v1.14.7, premises -> scalars, Phase K deferred
---

# Talos Linux node roll — v1.14.1 → v1.14.7 (retargeted in place from v1.14.6, 2026-11-27); Kubernetes Phase K DEFERRED

> **RE-PLANNED IN PLACE 2026-11-27 (upgrade-planner, dispatched by the nightly window's Step 0.5).** The `plan_id`
> stays `talos-linux-1.14.6` (other plans, window stamps and findings resolve by it); the **target is now v1.14.7**.
> Read §1.0 first: it is the authoritative statement of what changed against the 2026-11-16 text below. Where
> §1.1–§1.4 say "v1.14.6" they are the history of the previous hop and stay true for it; §2 onward has been rewritten
> to v1.14.7 values (factory digest, talosctl checksum, kernel 6.18.65, etcd 3.7.4).

> **SUPERSEDES `talos-linux-1.14.5`** (written 2026-11-16, upgrade-planner). v1.14.6 shipped 2026-11-11 and
> Renovate PR #248 and finding F-912f4778 now both read `v1.14.1 → v1.14.6`. `talos-linux-1.14.5` is vetted
> (`ready-for-go@2026-11-02`, slot `sun-attended:2026-11-22`) and **was not edited**. **This file is a DELTA PLAN:**
> the roll mechanics (helpers, per-node drain/gate loop, freeze, Phase K, rollback) are NOT re-typed; they are
> carried **by reference** from `talos-linux-1.14.5.md` pinned at commit `1641b605e` (read it with
> `git show 1641b605e:runbooks/maintenance/plans/talos-linux-1.14.5.md`; the file must stay in the tree, or in git
> history, until this plan is executed — never delete it before). What this file adds, in order of consequence:
> (1) the **etcd-quiet hard gate**, which FAILS TODAY (§2.2); (2) the **off-site restic fence** (§2.3); (3) the
> **v1.14.6 substitution table** (§3.0) — every version-bearing value re-derived and dry-run 2026-11-16; (4) the
> **v1.14.5 → v1.14.6 per-commit reading** (§1.2); (5) the verdict on **stacking `etcd-timeouts-5000-500`** (§1.4: do not).

## 1) Summary & why held

### 1.0b Re-plan 2026-12-08 (upgrade-planner, premise-fail flag on the fsync premise): gate kept at 50 ms, premise restated, plan BLOCKED on etcd churn

**Why the flag fired.** `plan-refine` read `etcd-wal-fsync-p99-below-50ms-10m` at 0.0529 (2026-12-07) and 0.0596 (2026-12-08); a third read
during this re-plan (02:05Z) printed 0.1189. Measured 2026-12-08 ~02:05Z through the apiserver service proxy, `histogram_quantile(0.99, sum by
(le,instance)(rate(etcd_disk_wal_fsync_duration_seconds_bucket[10m])))`. Control: 15 bucket series per member x 3 members, 1.63-1.69 million
fsyncs per member in 24 h, so no member is blind.

| Member | 10-min p99, 24 h (min / median / p90 / max) | share of reads < 50 ms, 24 h | same, 7 d (median / max / share) | p99 over the whole 24 h / 7 d | p50 |
|---|---|---|---|---|---|
| `.11` | 15.9 / 24.4 / 27.3 / 125 ms | 99.3 % | 23.6 / 195 ms / 99.2 % | 25.1 / 24.0 ms | 3.7 ms |
| `.12` | 15.9 / 24.1 / 31.3 / 428 ms | 94.8 % | 23.3 / 596 ms / 95.7 % | 26.5 / 26.3 ms | 3.8 ms |
| `.13` | 14.0 / 14.9 / 16.0 / 60 ms | 99.3 % | 14.8 / 84 ms / 99.5 % | 15.2 / 15.1 ms | 3.6 ms |

- **Not a constant shift.** The worst-member median is 24-26 ms on every one of the last 8 days and the 24 h p99 has stayed inside 24.1-28.0 ms
  for 7 d. The histogram's buckets double (16, 32, 64 ms ...), so 52.9 and 59.6 ms are interpolations inside the 32-64 ms bucket: a 10-minute
  window in which a little over 1 % of fsyncs were slow.
- **It is bursts.** 52 episodes in 7 d (about 7 a day) in which some member's 10-min p99 is >= 50 ms, each 5-30 min, peaks 52-596 ms.
  `.12` is in 47 of the 52, `.11` in 12, `.13` in 6. Worst-member reads pass 93.8 % (24 h) and 95.3 % (7 d) of the time.
- **Time of day: one weak pattern, otherwise none.** A burst starts at 23:01-23:11Z on 6 of the last 7 nights (the Longhorn
  `daily-backup-all-volumes` job, 23:00 UTC); 23Z passes 79 % and 22Z 88 % of reads against 93-100 % for every other hour. The other ~45
  episodes are spread over all hours, including 08-12Z (the `sun-attended` hours: 43-48 of 48 reads pass on each of the last 7 days; Sunday
  2026-12-06 44/48, max 225 ms). No hour is burst-free across the week, so "schedule the roll for an hour where it holds" is not available.
- **Was the fsync leg of the start gate satisfiable?** Yes, most of the time: two reads 15 min apart both < 50 ms hold at 1833 of 2017
  five-minute start points in 7 d (91 %). A burst is a wait-and-re-read at window start, not a NO-GO for the day (rule in 2.1a).
- **Not a saturated disk, as far as node metrics can show.** NVMe busy fraction 12-16 % averaged over 24 h (worst 5 min 25-43 %), iowait
  0.006-0.013 cores, backend commit p99 15-20 ms. `.12` writes the most (13.3 MB/s against 5.8 on `.11` and 9.9 on `.13`) and carries load15
  14.5. SMART / NVMe wear was NOT read (no read path used in this re-plan), so a failing drive on `.12` is not excluded.

**Decision: the 50 ms gate is kept as it is; only the place it is checked changed.** A 10-minute reading is a statement about the moment a
node is drained. As a static `premises:` entry it fails about 1 run in 20 for reasons that say nothing about whether the plan's facts are
stale, which is the class of the three gates moved out on 2026-12-04. So:
1. The 10-minute < 50 ms check is now line 4 of section 2.1a, and stays enforced by `etcdquiet.py` (section 2.2, unchanged): at the GO, twice
   >= 15 min apart at window start, and in node mode before EVERY drain. Nothing about when a node may be drained got easier.
2. `premises:` carries `etcd-wal-fsync-p99-below-50ms-24h` instead: same expression, same 50 ms, 24 h window. It answers the question a
   premise can answer (has the disk tail shifted for a day?) and it would have caught a sustained shift, which the measurements above rule out
   for now. Premise count stays 19.
3. Raising the threshold was considered and rejected. `docs/sops/talos-upgrade.md` section 14 records the 2026-09-27 roll: each drain put
   fdatasync stalls on the two SURVIVORS, and its pre-start line is the same < 50 ms. With one member down a 3-member etcd has no spare, so a
   survivor stalling in a burst is exactly the case the gate exists for; the bursts above are a reason to keep it, not to widen it.

**Why the plan is `status: blocked` and not `draft`.** The fsync premise was a plan defect and is repaired. The plan still cannot run:
- **etcd churn is far over the NO-GO line and got worse.** Leader changes per member: 46 / 46 / 47 in 24 h, 167 / 171 / 182 in 7 d, 4 in the
  last 2 h (limits: <= 5.5 and 0). Per day: 12-01 5, 12-02 20, 12-03 20, 12-04 6, 12-05 43, 12-06 46, 12-07 45. The 24 h line held at 21 of 169
  hourly reads in 7 d, none after 2026-12-02; the 2 h line at 288 of 673. Heartbeat send failures 222-286 per member in 24 h. Sunday
  2026-12-06 was therefore a NO-GO and Sunday 2026-12-13 is one too unless the churn stops first. Owner: F-27a3f024 / F-33873912.
- `depends_on: [longhorn-1.13.0]` is still unexecuted (plan `draft`, HelmRelease `longhorn` chart 1.12.2 Ready).

**Target re-checked: stays v1.14.7.** `gh api repos/siderolabs/talos/releases` 2026-12-08: newest stable 1.14.x is v1.14.7 (2026-11-24);
v1.13.13 is another line. PR #248 reads `v1.14.1 -> v1.14.7` (node image line in `talconfig.yaml`); PR #247 is the talosctl CLI pin and runs
last. Nodes 3 x Talos v1.14.1 / 6.18.51 / kubelet v1.36.0; `talosVersion: v1.14.1`, `kubernetesVersion: v1.36.0`.

**Premises 2026-12-08 02:1xZ.** 17 of the 19 old premises passed. Besides the 10-min fsync premise, `build-info-scraped-12` printed `9`;
a re-read minutes later printed 12 (3 each for apiserver, kubelet, scheduler, controller-manager; all 12 targets `up`), and a 3-day range shows
one other dip (11 at 2026-12-06 01:37Z). It is a scrape gap of one job, coinciding with the elections of that hour, not a version change. The
premise is left as it is: it is doing its job as a blind-instrument check, and it will stop flapping when the churn does.

### 1.0a Re-plan 2026-12-04 (upgrade-planner, premise-fail flag): target stays v1.14.7, window-start gates moved out of `premises:`

**Verdict: no retarget.** Live 2026-12-04: `gh api repos/siderolabs/talos/releases` newest stable 1.14.x is still **v1.14.7**
(2026-11-24); v1.14.6 and v1.14.7 are the only patches after the nodes' v1.14.1; v1.15.0-beta.1 is a pre-release (out of scope);
v1.13.13 is a different line. Nodes: 3 x Talos v1.14.1, kernel 6.18.51, kubelet v1.36.0, containerd 2.3.5; `talconfig.yaml`
`talosVersion: v1.14.1`; etcd 3.7.1 x3 (storage 3.7.0), leader `.11`, RAFT TERM 680, no learner; HelmRelease `longhorn` chart 1.12.2
Ready (plan `longhorn-1.13.0` is draft, `current: 1.12.2`, `depends_on: []`, not executed; this plan's dependency stays unsatisfied until it runs
or the operator drops it).

**Why the flag fired and what changed.** `plan-refine` flagged `etcd-elections-24h-below-6` (read 12.0042 today, 14.0049 earlier) and
`offsite-restic-seed-not-running` (1: `offsite-backup-core-29939080` still Running from the 00:40 UTC nightly). Both are the gates WORKING,
not stale facts; they are also window-start-only (they cannot pass again after the canary reboots) and so made the plan re-flag forever
while the premise list also served as a static-facts check. They (and `etcd-elections-last-2h-zero`, same class) are therefore REMOVED from
`premises:` and carried as explicit hard NO-GO gates in section 2.1a below, with the same expectations, to be run at the operator GO and at
window start. This does not weaken them: section 2.2 (script, two reads 15 min apart) and 2.3 (fence) already enforced the same lines. The
remaining 19 premises passed live on 2026-12-04.

**Sunday attended roll.** Next `sun-attended` is Sunday 2026-12-06 (the only reboot-capable window; 180 min budget in
`runbooks/maintenance-windows.yaml`). Honest expectation: the etcd-quiet gate is NOT green today (24 h count 12, 7-day churn still
open under F-27a3f024 / F-33873912), so Sunday 2026-12-06 is a GO only if section 2.1a/2.2 pass at that morning's start; otherwise NO-GO
and the plan waits for the next Sunday. Do not substitute waiting for a green gate on the day. One node at a time, etcd gate
(2.2 node mode) before each of the three drains, as already written below. The plan's 180-min `est_duration_min` is below PROC's own upper
bound (290 min, section 7); the operator must accept that a slow Longhorn rebuild can stop the roll part-rolled (PROC 3.11 split rule).

**New open plans on shared surfaces (conflicts_with extended).** `cilium-1.20.5` (exclusive CNI bump), `authentik-2026.11.0` (high risk,
attended), `intel-fleet-0.37.3` (igpu-i915 on the nodes being rebooted), `flux-fleet-0.63.0/.63.1/.64.0`, `postgres-fleet-19.0`,
`otbr-0.5.0`, `home-assistant-2026.11.3`, `ha-voice-next-gen`: none may share this window; this plan is `exclusive: true`.

### 1.0 Re-plan 2026-11-27: retarget v1.14.6 → v1.14.7, Phase K deferred, premises fixed

**Why it was flagged.** `plan-refine` set `needs_replan: premise-fail` on 2026-11-26 for three premises:
- `etcd-elections-24h-below-6` / `etcd-elections-last-2h-zero` — the flag text showed raw Prometheus JSON, which read as
  a broken extraction. **It was not broken:** the old premises matched a regex against the whole JSON body, and the
  runner echoes the output it compared. Both FAILED on live data. Re-run 2026-11-27 ~09:00Z: 24 h max **11.0038**
  (per member 9.0 / 11.0 / 10.0; 7 d 58-60, down from 152-154 on 2026-11-16), 2 h max **1.0042** on all three.
  Both premises now pipe through `jq -r '.data.result[0].value[1]'` so the runner prints the number (`null` on no
  data fails closed), with regexes re-tested on passing and failing values (frontmatter `why:`). The same
  scalar form is applied to the fsync-p99, latency-series-count, kustomize-metric and build-info premises.
  **They still FAIL today, and they should:** etcd churn (F-27a3f024, F-33873912) is still above this plan's NO-GO
  line. Until they pass, `plan-refine` will keep flagging this plan `premise-fail`. That flag clears itself when
  the premises pass again. It is the blocker working, not a planning defect, so it must not be re-dispatched as a
  re-plan.
- `offsite-restic-seed-not-running` got `1`: a nightly off-site Job was still running when plan-refine checked. The
  fence did its job. Live 2026-11-27: `0` (passes). Three off-site CronJobs were added since 2026-11-16
  (`offsite-assure` 13:15 UTC daily, `offsite-backup-contents` Mon 06:00 UTC, `offsite-restore-proof` 2nd of month
  15:00 UTC). §2.3's fence now asserts their schedules too.

**Retarget to v1.14.7: yes.** Upstream v1.14.7 was published 2026-11-24. Renovate PR #248 (`v1.14.1 → v1.14.7`),
PR #247 (talosctl CLI `1.14.1 → 1.14.7`), finding F-912f4778 and the coverage held group `talos-linux-1.14.7` all
track it. Nothing here was vetted or GO'd at v1.14.6 (`review: null`, no GO), so moving the target loses no
approval. The argument of §1.1 point 3 applies again: one roll, to the newest patch, is better than landing a patch
behind with the PR and finding still open. Release notes v1.14.7 (read 2026-11-24 tag, 5 talos + 7 pkgs commits),
and what reaches OUR nodes:
- **etcd 3.7.3 → 3.7.4** (`4fdb745d4`; `DefaultEtcdVersion = "v3.7.4"` at the tag). etcd v3.7.4 CHANGELOG (2026-11-18),
  server section: *"Fix `--force-new-cluster` permanently bricking a member whose backend consistent index is ahead of
  its WAL"*, *"Define `alarmStore` as an `atomic.Pointer` to avoid race condition"*, *"Fix etcd panics on startup
  replaying legacy v2 member-attribute WAL entries"* (upstream PR #22634: a v3.5 → v3.6 → v3.7 upgrade path can
  replay legacy v2 metadata WAL entries and panic at startup). Our members restart fine on 3.7.1 today, so this is
  not proven to affect us. Still, a member start on every reboot is exactly what this roll does, so the fix is a
  reason FOR 3.7.4, not a risk. No storage-version or WAL-format change: storage stays 3.7.0. The
  `--force-new-cluster` fix matters for the `docs/sops/disaster-recovery.md` path only.
- **Kernel 6.18.63 → 6.18.65** (pkgs `a1a4897`), plus `MEMORY_FAILURE` enabled (`e5ea794`; NUC14 has no ECC, so it is
  inert in practice), libseccomp 2.6.2 (`62c1972`, container seccomp filter library), i40e DCB / DRBD 9.3.5 / Azure
  NVMe udev / virtio UDP-GSO (no such hardware or module here: inert). The hwmon/thermal gate (PROC §4.4 #10) stays
  and covers any kernel sensor rename.
- **`82a8ef3ed` "serve logind D-Bus broker clients independently"** (`v1alpha1_dbus.go`, `logind/broker.go`,
  `cgroup/membership.go`): Talos' logind shim is what kubelet's graceful-node-shutdown inhibitor talks to. A fix
  there touches the drain → reboot path, and in the safe direction. Existing gates cover it: PROC §3.9/§3.10 watch
  the node go down and come back, and pods must be evicted, not killed.
- Flannel 0.28.11: inert (we run Cilium). Go stays 1.26.11. **The v1.14.6...v1.14.7 compare lists no
  upgrade/sequencer/etcd-service file**, so `service etcd restart` is still refused (§1.4 holds), the rollback
  mechanics of PROC §5 are unchanged, and `rollback_class: git-revert` stays honest. A drained
  `talosctl upgrade --image <factory>:v1.14.1` is still the per-node revert, and etcd 3.7.4 → 3.7.1 is a patch
  skew inside one minor.
- Re-derived 2026-11-27 for v1.14.7: factory amd64 index digest `sha256:2db295cf669f…e8fd` (premise
  `factory-publishes-schematic-v1.14.7`); `/image/<schematic>/v1.14.7/metal-amd64.iso` HTTP 200 and `v9.9.9` HTTP
  404; talosctl `darwin-arm64` sha256 `7eb6696ead7f…85b9` (release `sha256sum.txt`); the BSD-sed dry-runs for
  `talconfig.yaml`, `auto-update-policy.yaml` and `.mise.toml` (diffs in §3.0); `gh api` head
  `v1.14.7 2026-11-24T11:59:52Z`.

**Kubernetes Phase K is DEFERRED out of this plan (changed 2026-11-27).** Kubernetes v1.36.7 was published
2026-11-25, and Renovate PR #233 now reads kubelet `v1.36.0 → v1.36.7`. PROC's Phase K is built around v1.36.6
(about 55 PROC lines). Re-deriving it here would double this re-plan's surface for a step that was "expected to
DEFER" anyway (PROC §3.K0). The window therefore takes PROC's designed DEFER branch unconditionally: no PROC
§3.7b pre-pull and no K1–K7. The talosctl CLI pin (PROC §3.12) still runs last. Kubernetes stays v1.36.0, a
supported skew for Talos v1.14.7 (`SupportedKubernetesVersions = 6` back from 1.37.1). **Follow-up owed:** a
separate Kubernetes v1.36.7 plan, written after this roll on the new OS, which reuses PROC Phase K. It is listed
under Open items.

**Dependency status, stated honestly: `depends_on: [longhorn-1.13.0]` is NOT satisfied and that plan cannot run as
written.** Live 2026-11-27: `helmrelease/longhorn` is at chart **1.12.2** (`current-longhorn-version` v1.12.2). The
`longhorn-1.13.0` plan still says `current: 1.12.1`, carries `needs_replan: premise-fail` (its
`longhorn-hr-chart-1-12-1-ready` premise reads `1.12.2 1.12.2 True`) and still holds `window:
sun-attended:2026-11-22`, which has passed. This plan therefore cannot be scheduled until `longhorn-1.13.0` is
re-planned against 1.12.2 and executed, or until the operator explicitly drops the dependency. The rule behind it
stands: never roll nodes while a Longhorn engine/manager move is in flight. The other blocker is etcd churn, which
is not ours to fix in this plan (Open item 2).

### 1.1 What changes, why held, why a NEW plan and not a retarget of 1.14.5

Roll `k8s-nuc14-01/02/03` (192.168.55.11–.13) from Talos **v1.14.1** to **v1.14.6** one node at a time with the
Longhorn and etcd gates between nodes; Kubernetes stays v1.36.0 during the roll. etcd moves 3.7.1 → **3.7.3**
member by member (v1.14.6's `DefaultEtcdVersion` is `v3.7.3`, identical to v1.14.5 — read from
`pkg/machinery/constants/constants.go` at both tags 2026-11-16). Then Phase K: Kubernetes v1.36.0 → v1.36.6, no
reboot (v1.36.6 still the newest 1.36 patch, 2026-10-28; v1.36.5 is the previous one). **Why held:** it reboots
every node of a 3-node hyper-converged control plane; not a false positive. Risk is `high`, exclusive Sunday.

**Retarget 1.14.5 in place, or supersede?** The README's default is *refresh in place, keep the plan_id* (four
things resolve by id). That is the right call when the work and its approvals survive the retarget. Here they do not:
1. The plan's `review: ready-for-go` and its pasted evidence (factory digest, talosctl checksum, kernel string,
   expected seds/diffs) are all derived for v1.14.5 — a retarget is a material amendment that re-reviews anyway.
2. **No operator GO exists to lapse**: the 1.14.5 plan itself states a *fresh GO* is still owed (its §6.2) and the
   roll has not started, so superseding destroys no approval. (When v1.14.4 → v1.14.5 happened the same way, the
   precedent was supersede.)
3. The operator's instruction for this task forbade editing the 1.14.5 file; PR #248, F-912f4778 and the
   reconciler's STALE check all already track v1.14.6, so leaving 1.14.5 as the "plan of record" lands the cluster
   one patch behind with the PR and finding still open.
4. Counter-argument, stated honestly: the 1.14.5 plan's own §2.2b says *default stay on the reviewed patch* and
   v1.14.6 carries nothing urgent for us (§1.2). If the operator prefers the least-new-evidence path, **executing
   1.14.5 as vetted is also defensible** — but then PR #248 and F-912f4778 must be re-dispositioned by hand, and a
   second roll for 1.14.6 follows later. We recommend one roll, to 1.14.6.

**Cost of superseding (the coordinator owns these edits; this file does none of them):** set `talos-linux-1.14.5`
to `status: superseded`, `superseded_by: talos-linux-1.14.6`, `window: null`; move the operator-chosen slot
`sun-attended:2026-11-22` to THIS plan only after plan-reviewer `ready-for-go` AND a fresh GO AND §2.2 passing; every
non-terminal plan that names `talos-linux-1.14.5` in its `conflicts_with` (list in the frontmatter here, 33 entries)
must add `talos-linux-1.14.6` (reciprocity owed; `maintenance-plan.py --validate` checks refs resolve, not
reciprocity). `grafana-chart-14.4.0`, named in the 1.14.5 conflicts, matches no plan file (DEAD-REF in 1.14.5; dropped
here).

### 1.2 v1.14.5 → v1.14.6, read per commit (20 talos + 11 pkgs + 1 tools; release 2026-11-11)

Component updates upstream: **Linux 6.18.58 → 6.18.63**, Flannel 0.28.10 (we run Cilium: inert), Go 1.26.11. etcd
3.7.3 and containerd 2.3.7 do NOT move. What reaches OUR nodes:
- **Kernel 6.18.63** (pkgs `e6ad19d`): five stable bumps on the NVMe/igc/i915 stack that carries etcd, Longhorn and
  the iGPU. Read-only risk: a hwmon/thermal rename like 6.18.51 → gate §4.4 #10 (`hwmon.py compare`) stays.
- **`8f6c141db` "don't zero the discovered volume partition offset"** (`block/discovery.go`): touches how Talos
  tracks partitions after a re-probe. New gate **CA8** (§4.1): per node, every `nvme0n1pN` DiscoveredVolume keeps a
  non-zero `offset` (live read: p1@1048576 … p6@1261436928 on all three nodes today).
- **`a16555ed5` "log lifecycle service actions to console"**: informational — a node's service stop/start lines now
  reach the console, which narrows the open "reboot cause is blind" gap. Record, do not gate.
- **`cc384acab` aescbc provider in the etcd-encryption GENERATOR** (`generate/kubernetes.go`): fires only when a
  secrets bundle carries an AES-CBC secret and only in `generate`/`genconfig`. Ours is a pinned patch
  (`patches/controller/kube-etcd-encryption.yaml`: secretbox `key2` + identity), Phase B writes no config. **Check
  anyway** at Phase K's re-render (§3.K3): the rendered `KubeEtcdEncryptionConfig` must still show `secretbox` /
  `key2` / `identity` (gate in §4.1 CA9) — unreadable Secrets would be the cost of being wrong.
- **`a02b84749` drop `kubernetes.io/arch` from affinity rules** (`k8stemplates/affinity.go`, flannel, coredns/
  kube-proxy test data): changes the Talos-rendered bootstrap manifests that `upgrade-k8s` diffs. **Phase K's
  dry-run (1.14.5 §3.K4, "7 objects, all configured, zero deletes") must be re-read action by action** — an
  affinity hunk on a bootstrap object is expected here and was not in the 1.14.5 evidence.
- Inert for us (no config uses them): GoBGP 4.10.0 / BGP peer updates, OpenStack MAC matching, SELinux mdadm/udev
  types, SideroLink token masking, log-sender reconnect, applesmc/ionic/Pensando/amdxdna/Grace modules, K8s CA
  rotation wait. `service etcd restart` is **still refused** (see §1.4): `ServiceRestart`/etcd service sources are
  untouched between the tags (compare of v1.14.5...v1.14.6 listed only `machined.go` and `udev.cil` under
  `*service*`/`*etcd*` names).
- Everything in 1.14.5 §1.1–§1.2 (WBT on NVMe, kubelet state-file deletion, KubePrism LB recovery, on-demand module
  loading, ACPI power button, kernel.modprobe sysctl) still applies: the hop is cumulative from v1.14.1.

`capability_change: true` (carried: node behaviour changes — WBT, on-demand module loading, power button). Never
unattended. `rollback_class: git-revert` carried with the same honesty as 1.14.5: nothing forward-only crosses the
hop (etcd 3.7.1 → 3.7.3 stays inside storage version 3.7.0; the real per-node revert is a DRAINED
`talosctl upgrade --image <factory>:v1.14.1`, 1.14.5 §5.1).

### 1.3 State measured 2026-11-16 (why this plan cannot run today)

> **Re-measured 2026-11-27 ~09:00Z:** nodes 3 × Talos v1.14.1 / kernel 6.18.51 / kubelet v1.36.0; etcd 3.7.1 ×3,
> leader `.11`; elections 24 h 9 / 11 / 10, 2 h 1.0 ×3, 7 d 58-60 (NO-GO on both lines); WAL fsync 10-min p99 worst
> 26.6 ms (passes); Longhorn 77 volumes all `numberOfReplicas` 2, rebuild limit 2; HelmRelease longhorn 1.12.2; no
> off-site Job running (`offsite-backup-core-29929000` from 00:40 UTC ended Failed, owned by the backup tier, not
> this plan). The 2026-11-16 bullets below are history.

- Nodes: 3 × Talos v1.14.1, kernel 6.18.51, kubelet v1.36.0, no reboot since 2026-09-27.
- **etcd is NOT quiet over 24 h, and its quiet is bursty.** `increase(etcd_server_leader_changes_seen_total[24h])` = **41.01** earlier on 2026-11-16 and **51-54**
  at 07:05Z (7 d: 154; F-27a3f024, F-33873912); the 2 h count read 11-15 per member earlier and **0** at 07:00Z, WAL fsync p99 over 5 m reached **88 ms** on `.11`
  earlier (10 m: 23-28 / 25 / 14-15 ms at 07:05Z), backend commit p99 up to 54 ms earlier (16 / 16 / 14 ms now). Leader is `.11`; `etcd status` shows 3.7.1 x3,
  storage 3.7.0, no learner, RAFT INDEX converged. The 1.14.5 plan's own NO-GO line is >= 6 per 24 h: **today is a NO-GO by 8-9x** on that line.
- Off-site restic: **two Jobs Running on `k8s-nuc14-01`** at 07:05Z - the 00:40 UTC nightly `offsite-backup-core-29913160` (6 h 25 m old) and `job/offsite-seed-core`
  (re-created 2026-11-16T06:44Z, image `restic 0.19.1`, `backoffLimit: 0`, `activeDeadlineSeconds: 172800`, 3 `backup-src-N` PVCs); `offsite-backup-apps-29913150` Completed.
  The earlier-read seed pod (running since 2026-11-15T22:07Z) is gone, so the seed was restarted. Nightly `offsite-backup-apps` 00:30 UTC, `-core` 00:40 UTC, prune Sun 04:30
  UTC, check Wed 04:30 UTC. `sun-attended` starts 09:00 Europe/Berlin = 08:00 UTC (CET), so only a still-running Job can overlap (§2.3).
- `longhorn-1.13.0` (the plan this one `depends_on`) is `vetted`, slot `sun-attended:2026-11-15` has passed and
  `helmrelease/longhorn` in `storage` still reads chart 1.12.1: **it did not execute**. `etcd-timeouts-5000-500` is
  `blocked` (its 2026-11-03 NOW run aborted, §1.4).
- Longhorn `concurrent-replica-rebuild-per-node-limit` = 2 (premise), Renovate #248 (this), #247 (talosctl pin, last),
  #233 (kubelet = Phase K's line).

### 1.4 Should the v1.14.6 roll carry the `etcd-timeouts-5000-500` change? **No — do not stack.**

Facts: Talos v1.14.1 *and* v1.14.6 refuse `talosctl service etcd restart` (the 2026-11-03 NOW run proved it on 1.14.1;
the service sources are untouched in v1.14.6), and etcd's args are computed from `EtcdSpec` when the service
(re)starts, so **a node reboot is the only mechanism** that makes `cluster.etcd.extraArgs`
`election-timeout: "5000"` / `heartbeat-interval: "500"` take effect. The roll reboots each node anyway, so it
*could* carry the flags: `apply-config` (no reboot) to a node immediately before that node's `talosctl upgrade`.
It **should not**, for four reasons:
1. **Mixed timeouts for hours.** etcd's tuning documentation: *"The heartbeat interval and election timeout value
   should be the same for all members in one cluster. Setting different values for etcd members may disrupt cluster
   stability"* (etcd-io/website `tuning.md`, read 2026-11-16). `etcd-timeouts-5000-500` exposes that state for ~35 min
   with no drain; a roll holds it for the whole of three rebuild-and-settle cycles (this plan prices 165–290 min) — on
   a cluster already electing 41×/24 h.
2. **Blind gates.** This plan's churn gates (elections, leaderless probe `probe.py`, RAFT TERM) measure whether the
   *OS roll* disturbed etcd. A simultaneous 1–2 s → 5–10 s failover-time change makes every election-count and
   leaderless-window reading ambiguous, and a half-applied timeout set is itself an election source.
3. **Rollback is no longer one-dimensional.** Phase B today writes no machine config (§1.2 rollback honesty). With
   flags stacked, a per-node revert to v1.14.1 reboots into a config that still carries the flags, and
   `no-pending-machineconfig-per-node` stops being a clean precondition for the *next* window. The operator's own
   rule in the etcd-timeouts plan: one risky change per window.
4. **It does not fix today's blocker.** Churn is the reason the roll cannot start (§1.3); stacking the remedy into the
   thing the churn gate guards is circular.

**What to do instead (for the operator, and the owner of `etcd-timeouts-5000-500`):** the ordering decision of
2026-11-02 (*etcd-timeouts first*) was made when that plan was executable; it is now `blocked`, so `depends_on`
here is `[longhorn-1.13.0]` only (the etcd-timeouts dependency is DROPPED; operator to confirm — Open item 1). When
etcd is quiet enough to pass §2.2, run this roll, soak ≥ 24 h with zero elections, then re-plan etcd-timeouts as a
**reboot-based** plan on the already-new OS: apply-config to all three nodes first (EtcdSpec only), then a rolling
`talosctl reboot` per node with exactly this plan's per-node drain/gate loop (the canary here MEASURES R and the
leader-rollover behaviour on 3.7.3). If the operator overrides and wants them in one slot anyway, the only shape that
is not worse: apply-config on all three nodes **before** Phase B (one commit, its own gates), accept the mixed state
until the third reboot, and re-price at ≥ 290 min (it will not fit 180 — it would need a NOW-class exclusive day).

## 2) Pre-checks

Run **inside the window, after Step 0, before touching a node.** Also run §2.1–§2.3 at the operator GO. Any failure
= NO-GO for the day — not a waiver, not a re-run-until-green.

### 2.0 Setup (scratch is local-only, mode 700)

```bash
cd /Users/mu/code/cberg-home-nextgen
export KUBECONFIG="$PWD/kubeconfig"
export TALOSCONFIG="$PWD/kubernetes/bootstrap/talos/clusterconfig/talosconfig"
SCR="$HOME/.cache/talos-1146"; mkdir -p "$SCR"; chmod 700 "$SCR"; stat -f '%Lp %N' "$SCR"     # MUST print 700
git show 1641b605e:runbooks/maintenance/plans/talos-linux-1.14.5.md > "$SCR/PROC-1.14.5.md"   # the carried procedure, pinned
wc -l "$SCR/PROC-1.14.5.md"                                                                    # MUST print 3096 (git show of 1641b605e, measured 2026-11-16; wc counts newlines)
awk 'NR>=600 && /1\.14\.5|1145|6\.18\.58|c865077b/ {printf "%d ", NR}' "$SCR/PROC-1.14.5.md"; echo   # MUST equal the 117 numbers listed under section 3.0 (a different list = PROC changed under you: STOP)
awk 'NR>=619 && /3\.7\.3/ {printf "%d ", NR}' "$SCR/PROC-1.14.5.md"; echo     # MUST print the 32 numbers of row S27 (section 3.0)
```
`PROC` below = `$SCR/PROC-1.14.5.md`; "PROC §x" = that section. Everything not listed in §3.0/§2.2/§2.3/§3.1/§4.1 CA8–CA9 is
executed exactly as PROC says, with the §3.0 table applied row by row (the table is complete: section 3.0 proves it with the awk line above).

### 2.1 Premises

```bash
.venv/bin/python3 runbooks/plan-premises.py talos-linux-1.14.6 --require-premises
```
**PASS:** every premise passes. **Run it at the operator GO and once at window start, NEVER mid-roll:** the premises describe the
PRE-roll world (`nodes-on-v1.14.1`, etcd `3.7.1` x3, `kubelets-on-1.36.0`) and several of them
[2026-12-04 correction: the election and off-site gates are no longer premises; `plan-premises.py --require-premises` must print PASS for ALL 19 premises. The election and off-site gates run as section 2.1a (window agent, at the GO and at window start) and are enforced by 2.2/2.3. The 2026-11 FAIL history below is retained as history only.] legitimately FAIL after the canary reboots. **At 2026-11-27 ~09:00Z it prints FAIL for exactly two premises:** `etcd-elections-24h-below-6` (got `11.003820771101076`) and
`etcd-elections-last-2h-zero` (got `1.00418410041841`); `offsite-restic-seed-not-running` passes (`0`). History: **At 2026-11-16 07:05Z it prints FAIL for exactly two premises:**
`etcd-elections-24h-below-6` (54.02) and `offsite-restic-seed-not-running` (2) - each a gate that can and does fail on live data.
(Earlier the same day `etcd-elections-last-2h-zero` and `etcd-wal-fsync-p99-below-50ms-10m` also failed; by 07:00Z both read clean, which is
why section 2.2 demands two reads 15 minutes apart.) The factory premise can take > 60 s on a cold tag: retry ONCE; a second failure is NO-GO.

### 2.1a Window-start-only hard gates (moved out of `premises:` on 2026-12-04, fsync line 4 on 2026-12-08; run at the operator GO and at window start, NEVER mid-roll)

```bash
Q='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query='
kubectl get --raw "${Q}max(increase(etcd_server_leader_changes_seen_total%5B24h%5D))" | jq -r '.data.result[0].value[1]'   # PASS: value <= 5.5 (same limit etcdquiet.py enforces; NOT merely < 6) ; FAIL (NO-GO): 12.0042 on 2026-12-04, null (no data) also fails
kubectl get --raw "${Q}max(increase(etcd_server_leader_changes_seen_total%5B2h%5D))" | jq -r '.data.result[0].value[1]'    # PASS: exactly 0 ; FAIL: any non-zero float or null
kubectl get pods -n backup --field-selector=status.phase=Running -o name | grep -c offsite                                 # PASS: exactly 0 ; FAIL: 1 on 2026-12-04 (offsite-backup-core-29939080)
kubectl get --raw "${Q}max(histogram_quantile(0.99,sum%20by%20(le,instance)(rate(etcd_disk_wal_fsync_duration_seconds_bucket%5B10m%5D))))" | jq -r '.data.result[0].value[1]'   # line 4 (moved from premises 2026-12-08): PASS: value < 0.05 ; FAIL: 0.0529 / 0.0596 / 0.1189 on 2026-12-07..08, NaN or null (no data) also fails
```
**Line 4 is the former premise `etcd-wal-fsync-p99-below-50ms-10m`, same expression, same 50 ms (section 1.0b).** It differs from lines 1-3 in
one way: a fsync burst lasts 5-30 min, so a FAIL on line 4 alone at window start means wait and re-read, and the start is allowed only after
two consecutive PASS reads >= 15 min apart (that is `etcdquiet.py` start mode, section 2.2). No pair of passing reads by 60 min after window
start = NO-GO for the day. Before a drain (node mode) a FAIL is a hold on that drain until it passes, and the PROC 3.11 split rule decides
whether the roll stops part-rolled. The limit itself is never waived or widened on the day.
Any FAIL on lines 1-3 = NO-GO for the day (not a waiver). These are the former premises `etcd-elections-24h-below-6`, `etcd-elections-last-2h-zero` and
`offsite-restic-seed-not-running`, verbatim. The 24 h and 2 h reads are also what `etcdquiet.py` start mode (2.2) reports per member.
**Execution hook (2026-12-04 review): the window agent runs all four 2.1a lines at the GO and again at window start, and section 3.1 item 1 re-runs them before the canary; any FAIL = NO-GO. 2.1a is prose by design: the scripted enforcement is 2.2 (`etcdquiet.py`) and 2.3 (`offsite_fence.py`).**

### 2.2 The etcd-quiet HARD gate (new; reads Prometheus through the apiserver service proxy, no port-forward to die)

**Two modes, because one absolute gate cannot serve both moments.** A first draft of this plan required "zero leader changes in
2 h and < 6 in 24 h" before EVERY drain. That cannot pass after the first node: each reboot of a 3-member etcd produces at least
one election/leader observation, so the 2 h count is non-zero for ~2 h after node 1 returns and the 24 h count stays above 5.5 for
a day - the roll would be blocked by its own canary, or the operator would be tempted to waive the gate. The correct reading is
relative to the event that is allowed to disturb etcd:

| Moment | Mode | What must hold |
|---|---|---|
| operator GO and window start (twice, >= 15 min apart) | `start` | 2 h elections = 0 and 24 h < 6 on every member; fsync p99 < 50 ms, commit p99 < 100 ms; 3/3 series; `etcd_server_has_leader` = 1 x3 |
| before the CANARY drain | `node --since-epoch <QUIET>` | zero elections on every member since the last thing this plan did to etcd (QUIET = the stamp written after PROC 3.8.0 defrag / 3.8a snapshot) |
| before node 2 and node 3 drains | `node --since-epoch <RETURNED-prev>` | zero elections on all three members since the previous node returned `Ready` (this covers its Longhorn rebuild and settle, not only the settle) |

The rebooted member's own counter restarts at its boot, so the election it logs while rejoining happens BEFORE `Ready` and is
outside the window; a second election after `Ready`, on any member, is a real signal and fails the gate. The 24 h and 2 h absolute
lines are **window-start only** (they are also the premises of section 2.1; never re-run those mid-roll).

```bash
cat > "$SCR/etcdquiet.py" <<'PY'
import json, subprocess, sys, argparse, time
ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["start", "node"], default="start")
ap.add_argument("--since-epoch", type=int, default=0)             # node mode: the PREVIOUS node's settle-start (or the start-gate time)
ap.add_argument("--max-elections", type=float, default=0.0)       # node mode: elections since --since-epoch (quiet = exactly zero)
ap.add_argument("--max-elections-2h", type=float, default=0.0)    # start mode
ap.add_argument("--max-elections-24h", type=float, default=5.5)   # start mode, < 6
ap.add_argument("--max-fsync-ms", type=float, default=50.0)
ap.add_argument("--max-commit-ms", type=float, default=100.0)
a = ap.parse_args()
P = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query="
def q(expr):
    raw = subprocess.check_output(["kubectl", "get", "--raw", P + expr.replace(" ", "%20").replace("[", "%5B").replace("]", "%5D")])
    return json.loads(raw)["data"]["result"]
bad = []
def one(label, expr, limit, scale=1.0, want=3, floor=None):
    r = q(expr)
    vals = {(x["metric"].get("instance") or "all"): float(x["value"][1]) * scale for x in r}
    print(f"  {label:34s} series={len(vals)}/{want} " + " ".join(f"{k.split(':')[0]}={v:.3f}" for k, v in sorted(vals.items())))
    if len(vals) != want: bad.append(f"{label}: expected {want} series, got {len(vals)} (blind instrument)")
    for k, v in vals.items():
        if v != v or (limit is not None and v > limit) or (floor is not None and v < floor):
            bad.append(f"{label}: {k} = {v:.3f} outside limit")
if a.mode == "start":
    one("leader changes, last 2h", "max by (instance)(increase(etcd_server_leader_changes_seen_total[2h]))", a.max_elections_2h)
    one("leader changes, last 24h", "max by (instance)(increase(etcd_server_leader_changes_seen_total[24h]))", a.max_elections_24h)
else:
    n = int(time.time()) - a.since_epoch
    print(f"  node mode: window since --since-epoch = {n} s")
    if a.since_epoch <= 0:
        bad.append("--since-epoch missing")
    elif n < 600:
        bad.append(f"window {n} s < 600 s: too short to read, refusing to pass")
    else:
        one(f"leader changes, last {n}s", "max by (instance)(increase(etcd_server_leader_changes_seen_total[%ds]))" % n, a.max_elections)
one("etcd_server_has_leader", "etcd_server_has_leader", None, floor=1.0)
one("WAL fsync p99 10m (ms)", "histogram_quantile(0.99,sum by (le,instance)(rate(etcd_disk_wal_fsync_duration_seconds_bucket[10m])))", a.max_fsync_ms, 1000.0)
one("backend commit p99 10m (ms)", "histogram_quantile(0.99,sum by (le,instance)(rate(etcd_disk_backend_commit_duration_seconds_bucket[10m])))", a.max_commit_ms, 1000.0)
print("VERDICT FAIL" if bad else "VERDICT PASS")
for b in bad: print("  -", b)
sys.exit(1 if bad else 0)
PY
.venv/bin/python3 "$SCR/etcdquiet.py"                                                          # GATE (start mode), at GO and at window start
.venv/bin/python3 "$SCR/etcdquiet.py" --max-elections-2h 999 --max-elections-24h 999 --max-fsync-ms 99999 --max-commit-ms 99999 | tail -1   # CONTROL A: VERDICT PASS (the read works, the pass path is reachable)
.venv/bin/python3 "$SCR/etcdquiet.py" --max-elections-2h 999 --max-elections-24h 999 --max-fsync-ms 0.001 --max-commit-ms 99999 | tail -5   # CONTROL B: VERDICT FAIL naming the three fsync rows
# --- per-node mode (before each drain; see the table). Example for node 2 after node 1 returned Ready at §3.10 ---
.venv/bin/python3 "$SCR/etcdquiet.py" --mode node --since-epoch "$(cat "$SCR/returned-<prev-node>.epoch")"             # GATE
.venv/bin/python3 "$SCR/etcdquiet.py" --mode node --since-epoch "$(( $(date +%s) - 900 ))" --max-elections -1 --max-fsync-ms 99999 --max-commit-ms 99999 | tail -4   # CONTROL C: must print VERDICT FAIL naming the three election rows (limit -1 can never hold, so the election check can fail on a quiet day too)
.venv/bin/python3 "$SCR/etcdquiet.py" --mode node --since-epoch "$(( $(date +%s) - 60 ))" --max-fsync-ms 99999 --max-commit-ms 99999 | tail -2   # CONTROL D: must print VERDICT FAIL "window 6x s < 600 s" (an unreadable window never passes)
```
**Stamps this plan writes (all `date +%s` into `$SCR`, so they survive separate Bash calls):** `quiet.epoch` immediately after PROC 3.8.0/3.8a
finish and BEFORE the canary gate; `returned-<node>.epoch` at the moment PROC 3.10 sees the node `Ready` (the first line of 3.10). The gate
refuses a window shorter than 600 s, so it cannot be run "early".

**PASS (start mode):** `VERDICT PASS`, twice, >= 15 min apart. **PASS (node mode):** `VERDICT PASS` - zero elections on 3/3 members since the
stamp, `etcd_server_has_leader` 1 x3, 10-min WAL fsync p99 < 50 ms, commit p99 < 100 ms. In every mode a series count other than 3/3 fails as a
*blind instrument*, so an unscraped etcd never reads as quiet. PROC 3.10b's `etcdgate.py` and `etcdstat.py converged` stay on top of this gate.
**Dry-run 2026-11-16 07:05Z (live, this exact script):** start mode printed `VERDICT FAIL` on the three 24 h rows only (51.0 / 51.0 / 54.0; the 2 h rows read 0.000
x3, fsync 24.9 / 25.5 / 14.8 ms, commit 15.8 / 15.7 / 14.0 ms, has_leader 1 x3); CONTROL A `VERDICT PASS`; node mode with `--since-epoch now-900` printed `VERDICT PASS`
(0.000 x3 over 901 s) and with `--max-elections -1` printed `VERDICT FAIL` on the three election rows (control C); a 61-s window printed `VERDICT FAIL`
`window 61 s < 600 s` (control D); a missing `--since-epoch` printed `VERDICT FAIL` `--since-epoch missing`. **Rule:** a failing start read is NO ROLL TODAY. The
churn's cause is not this plan's to fix (F-33873912, F-27a3f024); do not substitute a longer wait for a green gate on the day. A failing node-mode read before a
later node = STOP part-rolled (PROC 3.11 split rule, PROC 5.2); never roll a second node into an etcd that has elected since the last node returned.

### 2.3 Off-site restic fence (new): NO off-site Job may be running at ANY drain

**Why.** The off-site Jobs run on `k8s-nuc14-01` today. `backoffLimit` is 0 on every off-site CronJob and on the hand-created seed Job, so a drain that evicts the
pod leaves the Job `Failed` with a part-written restic repository and a lock; the seed (~16 h) restarts from the repository's dedup state and the nightly tier
misses a night (`OffsiteBackupStale` fires after 36 h). **Why the fence is "none Running", not "suspended".** `kubectl patch job ... suspend=true` is NOT a
pause for these Jobs: Kubernetes v1.36.0 `pkg/controller/job/job_controller.go` deletes the active pods of a suspended Job (`manageJob`, ~line 1785), counts a
deleted pod as FAILED (`isPodFailed`, ~line 2169-2178: "Count deleted Pods as failures") and fails the Job when `failed > backoffLimit` (line 1067, 1086), i.e.
immediately at `backoffLimit: 0`. A suspend therefore ends the Job as `BackoffLimitExceeded`, the same outcome as the eviction it was meant to avoid (read from
source 2026-11-16; NOT executed against the cluster, which is read-only here). The previous draft's "pause it" and the earlier "Flux reverts a kubectl pause" were both
wrong: Flux never touches a hand-created Job, and suspend is not a pause. The fence is therefore (1) wait for completion, or (2) an operator-approved knowing stop.

```bash
cat > "$SCR/offsite_fence.py" <<'PY'
import json, subprocess, sys
src = sys.argv[1] if len(sys.argv) > 1 else None   # test hook only: a saved `kubectl get jobs -n backup -o json`
def get(args):
    return subprocess.check_output(["kubectl", "get"] + args + ["-o", "json"], text=True)
jobs = json.loads(open(src).read() if src else get(["jobs", "-n", "backup"]))["items"]
cjs = json.loads(get(["cronjobs", "-n", "backup"]))["items"]
want = {"offsite-backup-apps": "30 0 * * *", "offsite-backup-core": "40 0 * * *",
        "offsite-backup-prune": "30 4 * * 0", "offsite-backup-check": "30 4 * * 3",
        # added 2026-11-27 (live CronJobs created after 2026-11-16):
        "offsite-assure": "15 13 * * *", "offsite-backup-contents": "0 6 * * 1", "offsite-restore-proof": "0 15 2 * *"}
got = {c["metadata"]["name"]: (c["spec"]["schedule"], c["spec"].get("timeZone"), bool(c["spec"].get("suspend")))
       for c in cjs if c["metadata"]["name"].startswith("offsite-")}
bad = []
for n, s in want.items():
    if n not in got: bad.append(f"cronjob {n} missing (blind instrument)")
    elif got[n] != (s, "Etc/UTC", False): bad.append(f"cronjob {n} reads {got[n]}, expected {(s, 'Etc/UTC', False)}: re-derive the overlap with the window")
for j in jobs:
    n = j["metadata"]["name"]
    if not n.startswith("offsite-"): continue
    st = j.get("status", {}); act = st.get("active") or 0
    print(f"  job {n:36s} active={act} succeeded={st.get('succeeded', 0)} failed={st.get('failed', 0)}")
    if act > 0: bad.append(f"job {n} is ACTIVE: a drain kills its pod and (backoffLimit 0) fails the Job")
print("VERDICT FAIL" if bad else "VERDICT CLEAR")
for b in bad: print("  -", b)
sys.exit(1 if bad else 0)
PY
.venv/bin/python3 "$SCR/offsite_fence.py"                      # GATE: VERDICT CLEAR
kubectl get pods -n backup --field-selector=status.phase=Running -o name | grep -c offsite     # second reader: must print 0 (this is gate 2.1a line 3, formerly premise offsite-restic-seed-not-running)
```
**Handles "no such Job".** The script lists Jobs (`kubectl get jobs -n backup`) instead of reading `job/offsite-seed-core` by name, so a seed Job that already
finished and was garbage-collected (`ttlSecondsAfterFinished: 604800`) or was never re-created reads as "no active job" = no fence, not as a `NotFound` error
that would turn into a false NO-GO. (The earlier draft's `kubectl get job offsite-seed-core -o jsonpath=...` errored with `NotFound` in exactly that case.)
Its blind-instrument guard is different: the seven off-site CronJobs must exist with schedules `30 0 * * *`, `40 0 * * *`, `30 4 * * 0`, `30 4 * * 3`, and (since 2026-11-27) `15 13 * * *` (assure), `0 6 * * 1` (contents), `0 15 2 * *` (restore-proof), timeZone
`Etc/UTC`, not suspended - a missing or changed one prints `VERDICT FAIL` because the "nothing fires inside the window" argument below depended on them.
**Dry-run 2026-11-16 07:05Z:** live printed `VERDICT FAIL` naming the two ACTIVE jobs (`offsite-backup-core-29913160`, `offsite-seed-core`; `offsite-backup-apps-29913150`
Complete); a saved copy of that Job list with `status.active` set to 0 printed `VERDICT CLEAR`; an EMPTY Job list printed `VERDICT CLEAR` (the NotFound-equivalent case).
**Scheduled Jobs cannot start inside the window by construction:** daily 00:30 / 00:40 UTC, prune Sun 04:30 UTC, check Wed 04:30 UTC, contents Mon 06:00 UTC, restore-proof the 2nd at 15:00 UTC, against `sun-attended` 09:00
Europe/Berlin = 08:00 UTC (CET) to at most 11:20 UTC; only a Job that is still running from before 08:00 can overlap, and that is what the gate reads. **One exception to watch:** `offsite-assure` fires daily at 13:15 UTC. A roll that overruns toward PROC §7's 290-min upper bound (08:00 + Step 0 + 290 min, about 13:10 UTC) can reach it. If the third drain has not started by 12:45 UTC, re-run the fence immediately before it. The fence reads ACTIVE Jobs, so it catches assure if it has started.

**If the gate is not CLEAR at the GO (days ahead):** nothing to do - the seed finishes on its own (the Job allows 48 h; a long nightly core run is the same Job class).
**If it is not CLEAR at window start:** the default is NO-GO until it is. The only alternative is an OPERATOR-APPROVED KNOWING STOP, recorded in the run log with the
operator's go: `kubectl delete job -n backup <name> --wait=true` (a direct mutation of a hand-created or CronJob-spawned Job, not Flux-managed; the pod gets SIGTERM and a
30 s grace, and restic's SIGTERM handler removes its repository lock - `cmd/restic/cleanup.go` in v0.19.1 registers SIGINT and SIGTERM). Then re-run the gate (CLEAR), record
the stop in the window report, and AFTER the window re-create the Job per `docs/sops/backup.md` ("Seed or run now": `kubectl create job -n backup <new-name> --from=cronjob/offsite-backup-core`)
and run its lock check; restic dedups, so the cost is time, not data. The nightly 00:40 core Job re-creates itself; the seed does not.
**Before EVERY drain (canary, node 2, node 3) re-run both lines above**: a Job created since window start would die with the node. Also record the nightly Longhorn backup state: PROC 2.6
(`storage/daily-backup-all-volumes`, 23:00 UTC).

### 2.4 Newer 1.14.x patch? (PROC §2.2b, retargeted)

```bash
gh api repos/siderolabs/talos/releases --jq '[.[] | select(.prerelease==false) | select(.tag_name|test("^v1[.]14[.]"))] | .[0] | "\(.tag_name)  \(.published_at)"'
gh api repos/siderolabs/talos/releases --jq '[.[] | select(.prerelease==false) | select(.tag_name|test("^v1[.]13[.]"))] | .[0] | "\(.tag_name)  \(.published_at)"'   # control: a DIFFERENT line
```
*Dry-run 2026-11-27:* first line `v1.14.7  2026-11-24T11:59:52Z`; control line `v1.13.13  2026-11-26T10:47:36Z`. Decision table exactly as PROC §2.2b: `v1.14.7` → proceed;
newer `v1.14.N` → **default stay on v1.14.7**, retarget only under SD-6 with the operator present and every §3.0 row
re-derived. A stable v1.15.x is out of scope.

### 2.5 Everything else (executed as PROC §2, in order)

PROC §2.0 helper files (ten helpers: `lh_gate.py`, `etcdstat.py`, `nodegate.py`, `probe.py`, `hwmon.py`, `cifsproof.py`,
…) written with their negative controls; §2.0b freeze + ImageUpdateAutomation enumeration; §2.1 baselines (Longhorn
census 77 volumes / 154 replicas live on 2026-11-27, re-read after `longhorn-1.13.0`); §2.3b/§3.10b latency gates; §2.4 roll
order read from LIVE etcd leader (the leader is `.11` today, not the 1.14.5 comment's `.13`); §2.5 Longhorn arithmetic;
§2.6 backup freshness; §2.8 hwmon/alerts baselines; §2.12b node-pinned workloads (frigate@02, matter-server+otbr@03).
`kube-prometheus-stack` must not change on the day: the deny rule `*kube-prometheus-stack*` in
`runbooks/auto-update-policy.yaml` holds Renovate's PR out of Step 0 and has no expiry field (comment: revisit by 2026-12-31) — re-check it covers the
slot; `kube-prometheus-stack-93.3.0` (draft) is in `conflicts_with`.

## 3) Steps

### 3.0 Substitution table - v1.14.5 -> v1.14.7 (retargeted 2026-11-27 from v1.14.6; rows re-derived, S10 changed, S27 added) (COMPLETE: every PROC line that carries a v1.14.5-bearing value, 117 of them, is a row below)

PROC lines 1-433 are its frontmatter and banner and 434-618 its section 1 narrative: **replaced by this file's own frontmatter and section 1**, never executed.
Lines 619-3096 (sections 2-7 and the open items) are executed or read; the awk line in section 2.0 lists every line there that matches
`1.14.5|1145|6.18.58|c865077b`, and the expected output is EXACTLY these 117 numbers:

```
630 633 642 648 650 651 652 653 992 1065 1112 1436 1440 1449 1462 1474 1485 1501 1502 1509 1510 1511 1512 1515 1516 1518 1520 1528 1553 1561 1567 1569 1573 1574 1575 1578 1589 1591 1597 1599 1611 1618 1621 1714 1715 1795 1797 1803 1912 1940 1941 1942 1947 1948 1950 1951 1955 1957 1982 2058 2083 2086 2108 2129 2133 2141 2157 2165 2167 2170 2175 2217 2218 2237 2244 2302 2346 2357 2370 2430 2521 2612 2620 2631 2635 2649 2663 2666 2682 2685 2695 2704 2763 2771 2809 2868 2870 2871 2877 2878 2890 2891 2894 2896 2901 2906 2923 2925 2937 2949 3017 3056 3072 3076 3085 3095 3096
```
Every number is covered by one row below or by the "read as the new target" group. Rows S1-S12 keep the numbering of the first draft; S13-S26 were added by review
(the first draft's table listed 13 rows and skipped, among others, the freeze announcement, the etcd snapshot name, the commit and revert messages, the K2/K3/K4
expected strings and the 5.5 grep). **Value rows** mean the executing session applies the new reading when it reaches that PROC line; where a row says "sed below" the
substitution is a literal edit whose diff is pasted below. Everything not on the list is the CURRENT state (v1.14.1, etcd 3.7.1, kubelet v1.36.0) or does not move (containerd 2.3.7, K8s v1.36.0 - Phase K is DEFERRED, section 3.2 -, rollback target v1.14.1).
etcd DOES move (3.7.1 -> 3.7.4): row S10 and the new row S27 cover every PROC line that names 3.7.3.

| Row | PROC lines | v1.14.5 text in PROC | v1.14.7 reading | Evidence |
|---|---|---|---|---|
| S13 | 630, 1112, 1982 | `SCR="$HOME/.cache/talos-1145"` (setup and the two per-call re-sets) | `talos-1146` | scratch dir only; this file's section 2.0 already uses it |
| S14 | 633 | `plan-premises.py talos-linux-1.14.5 --require-premises` | `talos-linux-1.14.6` | this plan's section 2.1 runs it |
| S15 | 642, 648, 650, 651, 652, 653 | PROC 2.2b newer-patch check (`v1.14.5` is the head) | replaced by THIS file's section 2.4 (head must read `v1.14.7`) | `gh api` 2026-11-27 printed `v1.14.7  2026-11-24T11:59:52Z` |
| S16 | 992, 2302 | `talos-1145-` nonce / probe string (`etcdstat.py` canary nonce; the pgadmin write-read probe in CA1) | `talos-1146-` | a label written to a file and read back; any unique string works, the compare is against itself |
| S17 | 1065 | freeze announcement `... until the talos-linux-1.14.5 window ends` | `... until the talos-linux-1.14.6 window ends` | text read by the other sessions; they must see the new plan id |
| S1 / S4 | 1436, 1440, 1501, 1502 | `for TAG in v1.14.5 v9.9.9`; PASS `v1.14.5 HTTP 200`; 3.4 head `v1.14.5` | `v1.14.7`; PASS `v1.14.7 HTTP 200` and `v9.9.9 HTTP 404`; 3.4 head `v1.14.7` (a newer patch follows 2.4) | re-measured 2026-11-27 (v9.9.9 HTTP 404, v1.14.7 HTTP 200 on `/image/<schematic>/<tag>/metal-amd64.iso`); amd64 index digest `sha256:2db295cf669f2fb7b9f91bebcded5b965656fd17d97eb3dd7c21f89eb0fce8fd`, pinned by premise `factory-publishes-schematic-v1.14.7` |
| S2 / S3 | 1449, 1462, 1474, 1485 | `talosVersion: v1.14.5` and the deny-rule `currently v1.14.5)` text (seds and the pasted diff) | `v1.14.7` (seds and diff below) | BSD-sed dry-run 2026-11-16, diff pasted below |
| S5 | 1509, 1510, 1511, 1512, 1515, 1516 | `talosctl-1.14.5`, `.../v1.14.5/talosctl-darwin-arm64`, `sha256sum.txt` URL, `shasum`, `version --client` ; hash `c865077b...3096`; client says `Talos v1.14.5` | `talosctl-1.14.7`, `.../v1.14.7/...`; hash **`7eb6696ead7f6b1a2451fc50f022f4634cdaf7298af963e13c290c5583e185b9`**; client says `Talos v1.14.7` | `sha256sum.txt` of release v1.14.7 read 2026-11-27 (`talosctl-darwin-arm64` line); PASS only if published line AND `shasum -a 256` agree |
| S6 | 1518, 1520, 1528, 1553, 1561, 1567, 1569, 1573, 1574, 1575, 1578 | `T2="$SCR/talosctl-1.14.5"`; both `--image=...:v1.14.5` flags in the talhelper line; the PASS text naming 1.14.5 (`is valid for metal mode`, `DIFFERENT = v1.14.5 has something new`, `1.14.5-only line`, `negA NOT yet run with v1.14.5`) | `talosctl-1.14.7`; `--image=...:v1.14.7` (both flags, same value); every `1.14.5` in that PASS text reads `1.14.7` | controls A and B are re-run in-window, never assumed; `wn145.txt` / `wn141.txt` are only file names, keep them |
| S7 | 1589, 1591, 1597, 1599, 1611 | commit message: file `talos-1145-commit-msg.txt`; subject `node image v1.14.1 -> v1.14.5`; `validates identically under talosctl 1.14.1 and 1.14.5`; `v1.14.2..v1.14.5: kernel 6.18.58`; `Plan: ...talos-linux-1.14.5.md` | `talos-1146-commit-msg.txt`; `-> v1.14.7`; `1.14.1 and 1.14.7`; `v1.14.2..v1.14.7: kernel 6.18.65`; the message's `etcd 3.7.1 -> 3.7.3` reads `3.7.1 -> 3.7.4` (row S27); containerd 2.3.7 stays as written; `Plan: ...talos-linux-1.14.6.md` | `Supersedes Renovate PR #248` stays true: #248 now carries `talosVersion: v1.14.7` |
| S18 | 1618, 1621 | PR #248 `rebased to v1.14.5`; `gh pr close 248 --comment "landed via <sha> (plan talos-linux-1.14.5 §3.7)"` | `rebased to v1.14.7`; `... (plan talos-linux-1.14.6 §3.7)` | `gh pr view 248` 2026-11-27: `update siderolabs/talos ( v1.14.1 → v1.14.7 )`, OPEN |
| S19 | 1714, 1715 | `etcd-pre-v1.14.5.db` (snapshot, chmod, stat: three uses) | `etcd-pre-v1.14.7.db` | file name |
| S8 / S9 | 1795, 1797, 1803, 2430, 2521, 2058, 2346, 2357 | `Tag: v1.14.5`; `Talos (v1.14.5)`; kernel `6.18.58-talos`; "a canary that came back on v1.14.5" | `Tag: v1.14.7`; `Talos (v1.14.7)`; kernel **`6.18.65-talos`**; containerd `containerd://2.3.7` unchanged | v1.14.7 release notes `Linux: 6.18.65` (pkgs `a1a4897`), read 2026-11-27; PASS compares against the live `kernelVersion` column |
| S12 | 1940, 1941, 1942, 1947, 1948, 1950, 1951, 1955, 1957 | 3.12 CLI pin: heading `-> 1.14.5`; `grep -c 'Talos (v1.14.5)'`; the `.mise.toml` sed; `talos-1145-cli-msg.txt`; commit text `1.14.1 -> 1.14.5`, `report Talos v1.14.5`; `Client v1.14.5, servers v1.14.5`; `Fewer than 3 nodes on v1.14.5` | `1.14.7` everywhere (sed and diff below); PR #247 now reads `1.14.1 -> 1.14.7`; still LAST, after 5.4 | BSD-sed dry-run re-run 2026-11-27 on a scratch copy of `.mise.toml`, diff pasted below; `gh pr view 247` 2026-11-27: `1.14.1 → 1.14.7` |
| S20 | 2083, 2086, 2108 | k8s-1.36.5 follow-up text `accepts a uniform v1.14.5`; K3 line count `12` = installer pair `:v1.14.1 -> :v1.14.5`; `client v1.14.1, servers v1.14.5` | `v1.14.7` in all three; the count stays `12` | shape only (two installer-image lines plus the five K8s pairs); re-measured in-window at 3.K3 - **Phase K DEFERRED (section 3.2): row not executed in this plan.** |
| S21 | 2129, 2133, 2141 | 3.K2 expected diff: context line `talosVersion: v1.14.5` (three places in the block) | `talosVersion: v1.14.7` | the only context line that moves - **Phase K DEFERRED (section 3.2): row not executed in this plan.** |
| S22 | 2157 | 3.K3 PASS: installer pair `:v1.14.1 -> :v1.14.5` | `:v1.14.1 -> :v1.14.7` | same shape: 12 lines per node, 0 non-image lines - **Phase K DEFERRED (section 3.2): row not executed in this plan.** |
| S23 | 2165, 2167, 2170, 2175 | 3.K4 `(now v1.14.5)` and the grep `'Talos version 1.14.5 is compatible with Kubernetes version 1.36.6'`; PASS text `names 1.14.5` | `Talos version 1.14.7 is compatible with Kubernetes version 1.36.6` (count 3); `names 1.14.7`; `1.14.1` still means a node is not on the target | string measured on the same code path as 1.14.5; confirmed in-window by the count of 3 - **Phase K DEFERRED (section 3.2): row not executed in this plan.** |
| S24 | 2217, 2218 | 3.K7 commit text `plan talos-linux-1.14.5, Phase K` and `after the v1.14.5 node roll` | `talos-linux-1.14.6` / `v1.14.7` | text - **Phase K DEFERRED (section 3.2): row not executed in this plan.** |
| S25 | 2244 | `did not boot v1.14.5's machined` | `v1.14.7's machined`; expectation `/sbin/modprobe` unchanged | the sysctl default is the same in v1.14.7 |
| S26 | 2635, 2649, 2704, 2763 | 5.1 `Tag: v1.14.5` (two reads); 5.3 revert message `talos-1145-revert-msg.txt`, `Revert Talos v1.14.5 node config`, `Plan: talos-linux-1.14.5`; 5.5 `grep -c '^talosVersion: v1.14.5$'` expecting 1 | `v1.14.7` / `talos-1146-` / `talos-linux-1.14.6`; the grep expects `^talosVersion: v1.14.7$` | rollback target stays **v1.14.1** (`Tag: v1.14.1` after the downgrade-upgrade) |
| S10 / S11 | (none) | etcd target on rolled members; rollback image `:v1.14.1` | etcd target is now **3.7.4** (was 3.7.3 for v1.14.5/v1.14.6); rollback image `:v1.14.1` unchanged | `DefaultEtcdVersion = "v3.7.4"` in `pkg/machinery/constants/constants.go` at tag v1.14.7 (read 2026-11-27; it was `v3.7.3` at v1.14.5 and v1.14.6); the v1.14.6...v1.14.7 compare lists no upgrade/sequencer/etcd-service file (only `v1alpha1_dbus.go`, `cgroup/membership.go`, `logind/broker.go`, constants, gendata, docs) |
| S27 | 652, 893, 920, 921, 1049, 1050, 1051, 1052, 1600, 1710, 1793, 1796, 1797, 1798, 2275, 2383, 2388, 2395, 2396, 2399, 2400, 2402, 2431, 2432, 2445, 2461, 2609, 2610, 2611, 2830, 2917, 3089 (32 lines; section 2.0's second awk line lists them) | every `3.7.3` (the etcd version a rolled member must report: `etcdstat.py rolled` `want = "3.7.3"` at 921, its controls 1049-1052, PROC 3.10 / 4.3 CA6 / 4.4 #2 expectations, the commit text, rollback prose) | `3.7.4` | v1.14.7 `DefaultEtcdVersion`. **Fail-safe if missed:** an un-substituted `want = "3.7.3"` makes `etcdstat.py rolled` print `PROTOCOL 3.7.4 != 3.7.3 (rolled)` + `VERDICT FAIL` on the canary = STOP, never a false pass. Storage version stays 3.7.0 (etcd 3.7.4 CHANGELOG lists no storage/WAL-format change; its server fixes are the `--force-new-cluster` consistent-index fix, an alarmStore race, and the legacy v2 WAL metadata replay panic on startup) |

**Read as the new target, no edit needed (prose, history or reciprocity text that merely names the plan or version):** PROC lines 1912, 2612, 2631, 2663, 2666, 2682,
2685, 2695, 2771 (rollback/abort prose: "v1.14.5" means the roll's target, read it as v1.14.7), 2809, 2868, 2870, 2871, 2877, 2878, 2890, 2891, 2894, 2896, 2901, 2906 (reciprocity and
sibling-plan prose; this plan's section 6 supersedes it), 2923, 2925 (kernel `6.18.58` in the risk table: read `6.18.65`), 2937, 2949, 3017, 3056, 3072, 3076, 3085, 3095, 3096
(open-item history). **Kept as written because still true for v1.14.7:** 2237 (on-demand module loading arrived in v1.14.5 and persists), 2370 (the `/etc/hosts` rendering change arrived in
v1.14.5), 2620 (the `Rollback` source files are unchanged between v1.14.4, v1.14.5 and v1.14.7; the v1.14.5...v1.14.7 compare listed no upgrade/sequencer file).

**S2/S3 dry-tests (BSD sed, scratch copies of the live files, re-run for v1.14.7 on 2026-11-27):**
```bash
sed -i '' -e 's|^talosVersion: v1\.14\.1$|talosVersion: v1.14.7|' kubernetes/bootstrap/talos/talconfig.yaml
git --no-pager diff kubernetes/bootstrap/talos/talconfig.yaml
sed -i '' -e 's|kubernetes/bootstrap/talos/talconfig.yaml, currently v1\.14\.1), so it must|kubernetes/bootstrap/talos/talconfig.yaml, currently v1.14.7), so it must|' runbooks/auto-update-policy.yaml
git --no-pager diff runbooks/auto-update-policy.yaml
```
Resulting `-`/`+` pairs (the only lines that may differ; assert `1 insertion(+), 1 deletion(-)` per file, then bump the
policy file's `version:` to the day's date, currently `"2026.11.25"` (re-read 2026-11-27); `@@` numbers drift, never assert them):
```diff
-talosVersion: v1.14.1
+talosVersion: v1.14.7
-      kubernetes/bootstrap/talos/talconfig.yaml, currently v1.14.1), so it must
+      kubernetes/bootstrap/talos/talconfig.yaml, currently v1.14.7), so it must
```
**S12 dry-test (BSD sed on a scratch copy of the live `.mise.toml`, re-run for v1.14.7 on 2026-11-27; the CLI-pin line carries a trailing comment that the sed leaves alone):**
```bash
sed -i '' -e 's|^"aqua:siderolabs/talos" = "1\.14\.1"  # CLI pin|"aqua:siderolabs/talos" = "1.14.7"  # CLI pin|' .mise.toml
git --no-pager diff .mise.toml          # exactly ONE -/+ pair
```
```diff
-"aqua:siderolabs/talos" = "1.14.1"  # CLI pin — track the CLUSTER (talosVersion in
+"aqua:siderolabs/talos" = "1.14.7"  # CLI pin — track the CLUSTER (talosVersion in
```
Preconditions measured clean 2026-11-16 (re-check in-window): `git status --porcelain kubernetes/bootstrap/talos runbooks/auto-update-policy.yaml`
printed nothing. If either file has foreign uncommitted edits in-window: STOP, let that session land first, commit with
`git commit --only <path>`, and confirm `git log -1 --format=%s` is yours before pushing.

### 3.1 Phase A - PREP (PROC §3 Phase A, 3.1 -> 3.12 with §3.0 applied) and Phase B - THE ROLL (PROC §3 Phase B)

Execute PROC Phase A and Phase B **step by step as written**, with §3.0 substituted, plus these insertions (each is a gate that can fail; none replaces a PROC gate):
1. **Fence and quiet, in this order, before the canary drain.** (a) §2.3 `offsite_fence.py` must print `VERDICT CLEAR` and the `grep -c offsite` line `0`.
   (b) After PROC 3.8.0 (defrag) and 3.8a (snapshot) finish: `date +%s > "$SCR/quiet.epoch"`; wait >= 10 min (use it for PROC 3.8's re-check and the canary
   go/no-go reads); then `etcdquiet.py --mode node --since-epoch "$(cat "$SCR/quiet.epoch")"` must print `VERDICT PASS`. The start-mode gate (§2.2) was already
   passed twice at window start; it is NOT re-run here.
2. **Before node 2 and node 3 (each drain):** `etcdquiet.py --mode node --since-epoch "$(cat "$SCR/returned-<previous node>.epoch")"` must print `VERDICT PASS`, AND
   §2.3 re-run (CLEAR, `0`). The previous node's `returned-<node>.epoch` is written at the first line of PROC 3.10 (`date +%s`, node seen `Ready`). A FAIL with a node
   already on v1.14.7 = STOP part-rolled (PROC §3.11 split rule; PROC §5.2). Never roll a second node into an etcd that has elected since the last node returned.
3. **After each node returns:** run CA8 (§4.1) on that node, in addition to PROC §4.1.
4. **Never re-run `plan-premises.py` mid-roll** (§2.1): `nodes-on-v1.14.1`, the etcd `3.7.1` group and the etcd election gates (2.1a/2.2) are pre-roll facts.
5. **Skip PROC §3.7b (the Kubernetes 1.36.6 image pre-pull)** and take PROC §3.K0's DEFER branch without running its clock (section 3.2). Nothing is pre-pulled onto the nodes for Phase K in this plan.
6. **HA voice link (added 2026-12-12, mandatory; `docs/sops/home-assistant-updates.md` Step 9).** The HA pod is not node-pinned (RWO volume, Recreate), so
   any drain can evict it, and it can land on a node that is drained later. Before EACH drain read its node:
   `kubectl get pod -n home-automation -l app.kubernetes.io/name=home-assistant -o jsonpath='{.items[0].spec.nodeName}'`. If it is the node about to be drained,
   stamp `HA_EVICTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)` just before the drain, and after that node returns run §4.4 with that stamp (it can overlap the
   >= 10 min quiet wait before the next drain; the gate only presses a listed satellite restart button, nothing on the nodes). The next drain waits for
   the gate's exit. A node whose drain did not host HA needs no gate run.

### 3.2 Phase K — DEFERRED (changed 2026-11-27; PROC §3.7b and §3.K1–§3.K7 are NOT executed)

Kubernetes stays **v1.36.0** through and after this window. PROC's Phase K targets v1.36.6, but v1.36.7 has been
published (2026-11-25) and Renovate PR #233 tracks it, so running Phase K as written would land a superseded patch
with no re-derived evidence (§1.0). At the point where PROC runs §3.K0, record `K0 DEFER (Phase K split out by
plan, 2026-11-27)` in the run log and go straight to PROC §5.4 (lift the freeze), then PROC §3.12 (talosctl CLI pin
→ 1.14.7, last). CA9 below and the `bootstrap-inventory-7` / `apiserver-configs-on-1.36.0` / `build-info-scraped-12`
premises stay. They now assert that the node roll did NOT move Kubernetes, and they are the baseline the follow-up
Kubernetes v1.36.7 plan inherits. **Do not merge PR #233 before or during this roll:** premise
`talconfig-pins-1.36.0` fails if it lands. The earlier Phase-K-only notes (affinity hunks from `a02b84749` in
§3.K4's dry-run, the `siderolabs/kubelet` deny-rule reason defect, PROC Open item 7) move to that follow-up plan.

## 4) Verification

PROC §4.1–§4.6 apply (§4.7 is Phase K verification: not run, Phase K is deferred), with §3.0 S9–S10/S27 expectations (kernel `6.18.65-talos`, etcd 3.7.4 on rolled members). New and
changed gates:

### 4.1 CONTENTS ASSERTIONS added by this plan

**CA8 — partition table intact after the kernel/discovery change** (per node, after it returns; baseline = the same read
before the roll):
```bash
cat > "$SCR/voloffset.py" <<'PY'
import sys, subprocess, yaml
ip, zero_inject = sys.argv[1], (len(sys.argv) > 2 and sys.argv[2] == "--inject-zero")
out = subprocess.check_output(["talosctl", "-n", ip, "get", "discoveredvolumes", "-o", "yaml"], text=True)
rows = [d for d in yaml.safe_load_all(out) if d]
parts = [(d["metadata"]["id"], d["spec"].get("offset"), d["spec"].get("size"), d["spec"].get("partition_label")) for d in rows
         if str(d["metadata"]["id"]).startswith("nvme") and "p" in str(d["metadata"]["id"])[4:]]
if zero_inject and parts: parts[-1] = (parts[-1][0], 0) + parts[-1][2:]
bad = [p for p in parts if not p[1]]
print(ip, "partitions=%d" % len(parts), " ".join(f"{p[0]}@{p[1]}" for p in parts))
print("VERDICT", "FAIL (zero/absent offset: %s)" % [p[0] for p in bad] if bad or len(parts) < 4 else "PASS")
PY
.venv/bin/python3 "$SCR/voloffset.py" 192.168.55.12              # per node; repeat for .11 / .13
.venv/bin/python3 "$SCR/voloffset.py" 192.168.55.12 --inject-zero | tail -1   # CONTROL: must print VERDICT FAIL naming nvme0n1p6
```
CONTENTS ASSERTION: every `nvme0n1pN` DiscoveredVolume on the returned node has a non-zero `offset` and ≥ 4 partitions —
measured by `voloffset.py`, compared to the 2026-11-16 baseline on all three nodes (`p1@1048576 p2@105906176
p3@106954752 p4@1155530752 p5@1156579328 p6@1261436928`, six partitions, `VERDICT PASS`). Guards the one change of the hop
that touches disk bookkeeping (`8f6c141db`, arrived in v1.14.6, carried by v1.14.7). It fails on a zeroed offset (control proves it) and on a missing partition
table (`partitions=0` < 4). It is a floor on the *discovery view*, not a data-integrity proof: Longhorn and CIFS proofs in
PROC §4.1–§4.2 remain the data-path gates.

**CA9 — encryption layout untouched** (run once at the end of the roll; with Phase K deferred nothing re-renders, so this is the no-change proof for the hop):
```bash
grep -c -E '^ +- secretbox:|^ +- name: key2|^ +- identity:' kubernetes/bootstrap/talos/patches/controller/kube-etcd-encryption.yaml     # expect 3
talosctl --nodes=192.168.55.11 get machineconfig v1alpha1 -o yaml | grep -c -E '^ +- secretbox:|^ +- name: key2|^ +- identity:'   # expect 3
talosctl --nodes=192.168.55.11 get machineconfig v1alpha1 -o yaml | grep -c -i aescbc                                           # expect 0
echo '- aescbc:' | grep -c -i aescbc                                                                                          # CONTROL: must print 1 (the detector can fire)
```
CONTENTS ASSERTION: the live encryption providers are still `secretbox key2` + `identity` and **no** `aescbc` provider
exists — the first two lines each print `3`, the third `0`, the control `1` (measured 2026-11-16: `3`, `3`, `0`, `1`). A
render that silently switched providers would print a different count on line 2 or non-zero on line 3 and would make every
stored Secret unreadable. Measured on the live machine config and the repo patch, not a status flag. `grep -c` exits 1 when
it prints `0`: read the printed number, not `$?` (pipefail aside).

### 4.2 CONTROLs (named instruments; `plan-premises.py --controls talos-linux-1.14.6` checks them)

CONTROL: metric etcd_server_leader_changes_seen_total — §2.2 reads `increase()` per member: start mode over 2 h and 24 h (ceiling 0 / 5.5), node mode since the last QUIET/RETURNED stamp (ceiling 0, window >= 600 s); floor: exactly 3 series.
CONTROL: metric etcd_disk_wal_fsync_duration_seconds_bucket — §2.2 p99 over 10 m per member, ceiling 50 ms, 3/3 series (an unscraped histogram prints no series and fails).
CONTROL: metric etcd_disk_backend_commit_duration_seconds_bucket — §2.2 p99 over 10 m, ceiling 100 ms, 3/3 series.
CONTROL: metric etcd_server_version — PROC §4.4 #2: server_version count by group 3.7.1 ×3 before, 3.7.4 ×3 after (premise `etcd-protocol-3.7`).
CONTROL: metric kubernetes_build_info — 12 series at v1.36.0 before AND after the roll (premise `build-info-scraped-12`; Phase K deferred, so any series at another version after the roll is a FAIL).
CONTROL: alertname etcdDatabaseHighFragmentationRatio — not firing at the end of the window (PROC §3.8.0 defrags before the roll; a firing alert afterwards means the db grew back or the defrag was skipped); PROC §4.4 #11 compares the whole alert SET against §2.8.

### 4.3 Whole-cluster verification

PROC §4.4 #1–#11 as written (S9: kernel `6.18.65-talos`, S27: etcd 3.7.4 ×3), then PROC §4.5–§4.6 (§4.7 skipped: Phase K deferred), then **a 24 h soak read** the
next morning: `etcdquiet.py` with `--max-elections-2h 999` is NOT the soak gate; the soak gate is the 24 h election line
< 6 **and** no pattern-(ii) triage record (PROC §3.10). The roll itself MAY raise elections on each reboot (the
expected, pre-recorded ones per PROC §3.10a); only an *unrecorded* election is a FAIL.

### 4.4 HA voice-link gate (mandatory, added 2026-12-12; `docs/sops/home-assistant-updates.md` Step 9)

Run after every drain that evicted the HA pod (§3.1 item 6), and confirm at the end of the roll that the last HA restart has a passing run
(the HA pod's `status.startTime` is earlier than that run's stamp). The gate waits for the HA start after the stamp, then 6.5 min:

```bash
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before "$HA_EVICTED_AT" --record "$SCR/talos-linux-1.14.6-voice-<node>.json"; echo "voice rc=$?"
```

Exit 0 = PASS or REPAIRED: continue. **Exit 1 = FAIL: §5 "voice-link FAIL"** (notify-only for this plan: a Talos unwind is more HA restarts and
cannot fix an ESPHome startup race). Exit 2 = UNKNOWN: the gate has notified; NO rollback on an unknown. Never restart HA core as a repair.
Record each run's last stdout line (`HA-VOICE-LINK: ...`) in `autonomy-record.py record --notes` and keep the `--record` JSONs with the run notes.

## 5) Rollback

PROC §5 applies unchanged: **§5.1 per-node, DRAINED** (`talosctl upgrade --image <factory installer>:v1.14.1` on a Ready
node; bare `talosctl rollback` is only for a NotReady node and does not drain), **§5.2 stop, don't unwind** (a part-rolled
cluster, nodes on mixed v1.14.1/v1.14.7, is a supported steady state while etcd is healthy), §5.2a window aborted before the
canary, §5.3 git revert only after no node runs v1.14.7 (the commit is inert; Flux does not reconcile
`kubernetes/bootstrap/talos/`), **§5.4 lift the push freeze on EVERY exit path**; §5.5 (Phase K → 1.36.0) does not apply, since Phase K is deferred and Kubernetes never leaves v1.36.0. Additions for this plan:
- **etcd gate trips mid-roll (§2.2 node-mode FAIL before node N+1):** STOP, do not roll further, lift the freeze per PROC §5.4,
  record the node list and the stamp used; the cluster is safe part-rolled. The etcd snapshot of PROC §3.8a is the defence in depth
  (`talosctl etcd snapshot`, mode 600, in `$SCR`; restore path `docs/sops/etcd.md` / `docs/sops/disaster-recovery.md`).
- **Off-site Job killed (by a drain, or by the operator-approved stop of §2.3):** `kubectl get jobs -n backup | grep offsite` reads `Failed`/absent for the seed or the
  nightly core Job; follow `docs/sops/backup.md` "Seed or run now" (`kubectl create job -n backup <new-name> --from=cronjob/offsite-backup-core`; apps likewise), then run its
  restic lock check before the next nightly. No data is lost (append-only restic repo, dedup); the cost is time. Do NOT use `suspend` on these Jobs (§2.3: it fails them).
- Confirm back on target: `kubectl get nodes -o jsonpath='{.items[*].status.nodeInfo.osImage}'` prints the intended
  per-node versions and `etcdstat.py converged` passes (PROC helpers).
- **Voice-link FAIL (§4.4 exit 1, added 2026-12-12):** STOP before the next drain (the same part-rolled stop as an etcd trip, freeze lifted per PROC
  §5.4). No per-node unwind for it and no HA core restart; the gate has notified and the operator decides.
- **HA restarted by a rollback (added 2026-12-12):** if a §5.1 per-node rollback drains the node hosting HA, stamp
  `REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)` before that drain and, after the node returns, run the gate in its rollback form:

  ```bash
  python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$REVERTED_AT" --record "$SCR/talos-linux-1.14.6-voice-rollback.json"; echo "voice rc=$?"
  ```

  Exit 0 = pass. Exit 1 or 2 = already notified; NO further rollback and NO HA core restart. Record the last line
  (`HA-VOICE-LINK: ... (after rollback)`) in `autonomy-record.py record --notes`.

## 6) Interference notes

- **Exclusive Sunday.** `exclusive: true`; the slot is the operator's call. Slot facts re-read 2026-11-27
  (`maintenance-plan.py --open`): `sun-attended:2026-11-29` redis-fleet-8.10.3 (draft), `12-13` flux-oci-chart-sources,
  `12-20` postgres-digest-refresh-2026-11. `longhorn-1.13.0` still names the PAST slot 11-22 and is needs_replan.
  The earliest this plan can take is the first free exclusive Sunday AFTER `longhorn-1.13.0` has executed, with
  plan-reviewer `ready-for-go`, a fresh operator GO, and §2.2 passing twice. A hard-churn day is NO ROLL: the plan
  returns to the queue, it is not rescheduled into a Saturday (needs `allow_reboot`, Sunday only).
- **Reciprocity owed** (conflicts here, not named back): every plan in this file's `conflicts_with` still names
  `talos-linux-1.14.5` only. `etcd-timeouts-5000-500` (blocked) must name `talos-linux-1.14.6` and its owner must pick up
  §1.4. `talos-power-tuning-ab` baselines (kernel 6.18.51) will be re-baselined on 6.18.65.
- **Shared surfaces** (`touches.shared`): apiserver, etcd, cilium, coredns, longhorn, envoy gateway + public edge,
  authentik, cert-manager, `monitoring` (the window's instrument — no Prometheus change same day), `igpu-i915`,
  `cifs-share`, `flux-source`/`git-main` (push freeze), `offsite-backup` (§2.3), node-pinned home-automation
  (frigate@02, matter-server+otbr@03).
- **`depends_on: [longhorn-1.13.0]`** — never roll nodes with a Longhorn engine/manager move in flight, and the rebuild
  gates are priced at the limit 2 that plan leaves alone.
- **Duration:** 180 = the sun-attended schedulable cap (200 − 20 Step 0), priced as PROC §7 (OS roll 165–290 depending on
  rebuild time R at limit 2, UNMEASURED; the canary measures it; Phase K is deferred, 0 min). v1.14.7 changes no mechanics. §2.2's two
  15-minute-apart reads add ≤ 20 min at window start and are inside Step 0's slack only if Step 0 finishes early: if
  the window cannot afford them, that is a reason not to start. The §4.4 voice-link gate (>= 6.5 min after each HA restart, up to
  ~25 min with device repairs) is meant to overlap the >= 10 min node-mode quiet wait; it is not priced on top, so a gate run that outlasts the
  quiet wait delays the next drain by the difference.

## Open items / repo corrections (reported, not worked around)

0. **(2026-11-27) Follow-ups from the in-place re-plan.** (a) **Kubernetes v1.36.7** needs its own plan (Renovate PR #233), written after
   this roll and reusing PROC Phase K with v1.36.7 values; until then #233 must stay unmerged (premise `talconfig-pins-1.36.0`).
   (b) **`longhorn-1.13.0` must be re-planned against live chart 1.12.2** before this plan can be scheduled (§1.0). (c) The dispatch brief
   called the etcd premises' extraction "broken". It was not: a regex over raw JSON fails with the raw JSON echoed back. Converting them to
   scalars fixes the readability, not a bug. A `premise-fail` on the two etcd premises is the designed churn gate and clears itself;
   the dispatcher should not send it to re-plan again (repo correction for whatever routes `premise-fail` to Step 0.5 supply (b)).

1. **Operator decision owed:** `etcd-timeouts-5000-500` was ordered BEFORE the roll on 2026-11-02; it is now `blocked`
   (Talos refuses `service etcd restart`). This plan drops it from `depends_on` and recommends the reboot-based follow-up of
   §1.4. The operator must confirm or reverse; if it should instead gate this roll, the roll cannot be scheduled until
   that plan is re-planned and executed (3 reboots of its own).
2. **The churn is the real blocker** (41 elections / 24 h, 154 / 7 d, 88 ms fsync spikes on shared consumer NVMe). No plan in
   the queue removes the cause; F-33873912 / F-27a3f024 own it. Rolling three drained nodes into it is the F-2cb2dbc9 failure
   pattern; §2.2 is the guard, not the fix.
3. **`talos-linux-1.14.5` `conflicts_with` carries `grafana-chart-14.4.0`, which matches no plan file** (DEAD-REF there).
4. **`docs/sops/talos-upgrade.md` §14.x etcd-restart guidance and the `etcd-timeouts-5000-500` §3.4 `service etcd restart`
   step are wrong on Talos ≥ 1.14.1** (F-be3f5bf0): the mechanism is a reboot. Reported, not edited.
5. **PROC Open items 1–14 still stand** (stale `talos-upgrade.md` §14.2 live-config text, ImageUpdateAutomation suspend rule,
   `siderolabs/kubelet` deny-rule reason, `talos-power-tuning-ab` premise, …); this file re-derives none of them.
6. Premise `factory-publishes-schematic-v1.14.7` can exceed the runner's 60 s on a cold factory tag (measured: > 2 min for the
   first v1.14.7 request, then instant). Warm it once at Phase A (§3.1 does).
7. **Repo correction (found while fencing the off-site Jobs): `suspend` is not a pause for a `backoffLimit: 0` Job.** Kubernetes v1.36.0
   `job_controller.go` deletes a suspended Job's active pods, counts a deleted pod as failed (`isPodFailed`, "Count deleted Pods as failures") and fails the Job when
   `failed > backoffLimit` (lines 1067 and 1086). Any SOP, plan or agent advice that says "suspend the seed Job before maintenance" would fail it exactly as an eviction does. Read from
   source, not executed (cluster read-only); verify on a scratch Job before ever relying on the opposite. `docs/sops/backup.md` has no such advice today; the first draft of this
   plan did, and the same draft's "Flux reverts a kubectl pause" was wrong too (Flux never touches a hand-created Job). Not edited in the SOP; reported.
8. **Per-node absolute etcd election gates cannot pass after the first reboot** (first-draft defect of this plan, fixed in §2.2). The same shape is worth checking in
   `talos-linux-1.14.5` (PROC 2.3's "< 6 in 24 h" is a start-of-window rule; its per-node gate is PROC 3.10b) - reported, that file was not edited.
