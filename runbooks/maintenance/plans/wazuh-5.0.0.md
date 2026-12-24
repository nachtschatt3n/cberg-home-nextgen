---
plan_id: wazuh-5.0.0
component: wazuh-manager-master
also_covers: [wazuh-indexer, wazuh-dashboard, wazuh-agent]
pr: 744                               # Renovate "Update Wazuh group ( 4.14.12 -> 5.0.0 )", OPEN 2026-12-24, touches the four image lines
                                      # only. It MUST NOT be merged (section 1.3). Close it as superseded in step C4.
kind: image
current: "4.14.12"                    # all four images, git AND live, measured 2026-12-24 16:27 CET
target: "5.0.0 (wazuh stack: manager, indexer, dashboard, agent) - side-by-side re-platform, NOT an in-place image bump"
                                      # v5.0.0 is still the only 5.x release (2026-12-24). The four Docker Hub 5.0.0 tags were re-read the same day.
update_type: migration
risk: high                            # Upstream: "A 4.x deployment cannot be upgraded in place." Config, decoders, rules, index layout, accounts,
                                      # agent protocol and syslog receiver all change. A 5.0 that indexes nothing looks like "all quiet".
est_duration_min: 210                 # Stage B 80 + Stage C 130. Stage A (authoring) is git work, NOT window time.
                                      # If the Stage B gates are not green by T+90, Stage C moves to another sun-attended window.
needs_reboot: false
touches:
  namespaces: [security, wazuh-5, monitoring]   # wazuh-5 is NEW; monitoring = the PrometheusRule only
  resources:
    - statefulset/security/wazuh-manager-master     # Stage C: replicas 0 (claim kept = rollback)
    - statefulset/security/wazuh-indexer            # Stage C: replicas 0 (claim kept)
    - deployment/security/wazuh-dashboard           # Stage C: replicas 0
    - daemonset/security/wazuh-agent                # Stage C: image 5.0.0, token enrollment, new config, hostPath for agent identity
    - service/security/wazuh-syslog-unifi           # Stage C: removed; 192.168.55.27 moves to wazuh-5 (or is released, decision D2)
    - httproute/security/wazuh-dashboard            # Stage C: hostname moves to the 5.0 dashboard
    - backend/security/wazuh-dashboard-tls          # Stage C: replaced by a Backend in wazuh-5
    - configmap/security/wazuh-config               # NOT edited (the rollback needs it); 5.0 agents get their own ConfigMap
    - pvc/security/wazuh-manager-master-wazuh-manager-master-0   # NOT modified, NOT deleted (rollback)
    - pvc/security/wazuh-indexer-data-wazuh-indexer-0            # NOT modified, NOT deleted (rollback + 4.x alert history)
    - "namespace/wazuh-5 + its manager, indexer, dashboard, syslog/canary agent, secrets and new claims"
    - kustomization/security/wazuh-5                # new Flux Kustomization; lives in ns security, like security/wazuh
    - prometheusrule/monitoring/wazuh-alerts        # Stage B: selectors gain wazuh-5, plus an absence alert
    - runbooks/security-check.py                    # section 13 reads wazuh-alerts-* and agent_control; must read 5.0 indices
  shared:
    - storage/longhorn                # new 120Gi indexer claim (3 replicas) + manager/dashboard claims, several GB of writes a day
    - gateway/envoy                   # HTTPRoute + Backend on envoy-internal (no Gateway edit)
    - authentik                       # dashboard SAML login (existing provider, same hostname and ACS path)
    - monitoring                      # wazuh-alerts PrometheusRule; gates read Prometheus
    - cilium-lb-ipam                  # 192.168.55.27 moves between Services
    - falco                           # Falco JSON file -> agent path is re-implemented under the 5.0 engine
    - sweep-security-section          # every Wazuh-derived finding changes source
depends_on: []
conflicts_with:
  - longhorn-priority-class-critical  # (b) detaches every volume, incl. both 4.x claims (the rollback) and the new claims
  - longhorn-1.13.0                   # (b) one-way storage engine upgrade under claims that are being first-written
  - talos-linux-1.14.6                # (b) rolls all nodes: evicts the agents and both stacks mid-cutover
  - talos-hardware-watchdog           # (b) reboots nodes; gates 4.1 (no restarts) and 4.3 (per-node agents) cannot be judged
  - cilium-1.20.6                     # (b) rolls the CNI and owns LB-IPAM, which must hand over 192.168.55.27
  - envoy-gateway-1.10.1              # (b) swaps the gateway layer; the dashboard/SAML gate 4.6 cannot be judged
  - authentik-2026.11.0               # (c) replaces the SAML identity provider; a failed login in 4.6 could not be attributed
  - kube-prometheus-stack-94.7.1      # (c) restarts Prometheus and resets alert state; 4.1 and the CONTROL lines cannot be judged
  - flux-oci-chart-sources            # (c) re-sources helmrelease/security/falco; the Falco part of 4.3 cannot be judged
exclusive: false
security_ref: F-f6c8f130              # image findings; detail stays in sweep_findings (docs/sops/vulnerability-disclosure.md)
capability_change: true               # XML rules become engine decoders + Sigma rules, "alerts" become "findings" in new indices, the manager
                                      # loses its syslog receiver, accounts and dashboard change. Visible to the user and to the sweep.
rollback_class: backup-restore        # First rollback is a git revert (the 4.x claims are scaled to 0, never written by 5.0). backup-restore
                                      # because those claims are the only copy of the 4.x agent identities, API RBAC and alert history.
backup_gate: "Both 4.x Longhorn volumes (pvc-a7b0cc31-d06f-455d-a0bd-c869b7e79eab manager, pvc-13694b98-5c6d-4fb5-b3a7-cb9837e2cabb
  indexer) have a Completed Backup CR younger than 26h at the Stage C start; if not, take a manual Longhorn backup of each and wait for
  Completed before the Stage C push (section 2.4)."
restore_proof: "Section 2.5: restore the newest manager backup into scratch volume wazuh4x-restoretest, mount it read-only in ns security and
  assert that client.keys, global.db, rbac.db and ossec.conf exist with non-zero size. A backup that does not restore is a NO-GO for Stage C."
autonomy_override: human-gated        # new credentials, kubectl exec steps, operator decisions D1-D5
finding_refs: [F-f6c8f130, F-b70b2c8e, F-b1d8f581, F-178904c1, F-30f27c1e, F-66a99f23, F-79b483a8, F-8a3990f4]
                                      # image rows + the four version rows "4.14.12 -> 5.0.0 (major)", re-queried 2026-12-24
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn.md
  - docs/sops/backup.md
  - docs/sops/authentik.md
  - docs/sops/gateway-api-httproute.md
  - docs/sops/wazuh-siem-recovery.md
  - docs/sops/falco.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-17"
replanned: "2026-12-24"
premises:
  - id: manager-live-4.14.12
    why: "The rollback is this exact stack. 5.0.0 here means PR #744 landed: STOP, that image cannot run on the 4.x claims (section 1.3)."
    run: kubectl get statefulset wazuh-manager-master -n security -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "wazuh/wazuh-manager:4.14.12"
  - id: indexer-live-4.14.12
    why: "The 4.x indexer claim is the rollback and the alert history; it must still be served by the 4.x image."
    run: kubectl get statefulset wazuh-indexer -n security -o jsonpath='{.spec.template.spec.containers[?(@.name=="wazuh-indexer")].image}'
    expect_exact: "wazuh/wazuh-indexer:4.14.12"
  - id: dashboard-live-4.14.12
    why: "Stage C moves the hostname away from this Deployment."
    run: kubectl get deployment wazuh-dashboard -n security -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "wazuh/wazuh-dashboard:4.14.12"
  - id: agent-ds-live-4.14.12
    why: "Stage C changes this DaemonSet; Wazuh requires 4.14.0 or later before 5.0.0."
    run: kubectl get daemonset wazuh-agent -n security -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "wazuh/wazuh-agent:4.14.12"
  - id: manager-login-from-secret
    why: "After the 2026-12-24 credential rotation the manager reads its indexer login from wazuh-secret. A different source means the 4.x baseline in section 1.4 is out of date."
    run: kubectl get statefulset wazuh-manager-master -n security -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="INDEXER_USERNAME")].valueFrom.secretKeyRef.name}'
    expect_exact: "wazuh-secret"
  - id: syslog-receiver-still-on-manager
    why: "5.0 refuses to start with a syslog <connection>. 1 = the UniFi receiver still lives on the 4.x manager."
    run: grep -c 'connection.syslog./connection' kubernetes/apps/security/wazuh/app/wazuh-config-configmap.yaml
    expect_exact: "1"
  - id: no-wazuh-5-namespace-yet
    why: "0 = Stage B has not run; 1 = an earlier partial attempt exists and must be inspected first."
    run: kubectl get namespace -o name | grep -c '^namespace/wazuh-5$'
    expect_exact: "0"
  - id: both-4x-claims-bound
    why: "The rollback lives on these two claims."
    run: kubectl get pvc -n security -o jsonpath='{range .items[*]}{.metadata.name}={.status.phase}{"\n"}{end}' | grep -c -e '^wazuh-manager-master-wazuh-manager-master-0=Bound$' -e '^wazuh-indexer-data-wazuh-indexer-0=Bound$'
    expect_exact: "2"
---

# wazuh-5.0.0 - Wazuh 4.14.12 -> 5.0.0 (manager, indexer, dashboard, agent)

## 0. Status: not runnable yet

Three things must happen first, in this order. None of them is window time.

1. The operator picks option B below.
2. Stage A (section 3) is written and merged.
3. A plan-reviewer checks this plan again, with the Stage A files in the repo.

**Options**

- **(A) Stay on 4.14.x until a 5.0.x patch release exists. Recommended.** The 4.x line is maintained:
  4.14.12 was released on 2026-12-21 and is live here. 5.0.0 is the only 5.x release and is nine days old.
  To stop the repeated proposal, close PR #744 and add a Renovate `allowedVersions: "<5.0.0"` rule for the
  four `wazuh/wazuh-*` images. Remove that rule when option B is chosen.
- **(B) Migrate.** Stage A first, then Stages B and C in one nearly empty Sunday window or in two.

**Decisions needed for option B**

| Id | Question | Fact behind it |
|---|---|---|
| D1 | Stay (A) or migrate (B)? | above |
| D2 | Keep the UniFi syslog receiver? | 42 events in five months, the last on 2026-11-20. UniFi threats are already read with `unifictl` in the sweep. Dropping it removes 39 decoders, the UniFi rules and one LoadBalancer IP |
| D3 | How long are findings and events kept in 5.0? | The 4.x retention question (8 days, F-1f9e5ced) is open and is **not** assumed here. 5.0 has its own defaults (section 1.5) |
| D4 | Is the 4.x alert history copied, or only kept on the old claim? | 5.0 does not read 4.x indices. Default here: keep it on the old claim, do not copy |
| D5 | Rebuild the nine frequency rules? | Sigma rules have no counter. They need one Alerting monitor each, or they are lost |

## 1. Summary & why held

Renovate groups the four images in PR #744. It is held as a major. A plain merge would take the SIEM down, so
this plan builds 5.0 next to 4.x in a new namespace, proves it, and then moves agents, syslog and the dashboard.

### 1.1 The six blocking points of the 2026-12-18 review

| # | Point | Resolution |
|---|---|---|
| 1 | Flux Kustomization namespace | It is `security/wazuh-5`. `kubernetes/apps/security/kustomization.yaml` sets `namespace: security`, which overrides the `flux-system` written in `ks.yaml`. Live proof: `security/wazuh`. Fixed in `touches`, B2 and B3 |
| 2 | macOS `logger` cannot send UDP to a host | Replaced by a Python UDP sender (4.4), tested on this Mac against a local socket |
| 3 | Indexer login gives 401 | No password is used any more. `idx` (2.3) uses the admin client certificate inside the indexer pod. Run live on 2026-12-24: three node buckets, `BASE PASS` |
| 4 | `wazuh-alerts` rule only matches ns `security`, passes on absence, file not in a commit | The file is part of the Stage B commit. Five selectors become `namespace=~"security\|wazuh-5"`, and a new alert fires when no Ready indexer or manager exists in either namespace. The gates read positive metrics (4.1) |
| 5 | Gates 4.2, 4.5, 4.7 were prose | Now commands with an exit code. They read `content/manifest.json`, whose format is fixed in A3. The judge was tested with a missing index, an unauthorized reply and an empty wanted list: all three print `FAIL` |
| 6 | Missing conflict `authentik-2026.11.0` | Added, together with `cilium-1.20.6`, `talos-hardware-watchdog` and `kube-prometheus-stack-94.7.1` |

The operator choice in section 0 was the seventh remark. It is still open.

### 1.2 Upstream evidence (v5.0.0 tags, read 2026-12-24)

- `wazuh-kubernetes` `docs/ref/migration.md`: "A 4.x deployment cannot be upgraded in place." and "Do not apply
  the 5.0 overlay in the namespace of the 4.x deployment."
- `wazuh` `rules-4x-to-5x.md`: "the manager no longer evaluates rules at all"; "There is no automatic conversion
  tool. Rules must be manually rewritten." `xml-decoders-migration.md`: "the XML format is not read at all".
- `syslog-input-4x-to-5x.md`: with `<connection>` or `<allowed-ips>` under `<remote>` "the manager refuses to start".
- `manager-configuration-migration.md`: `<global>` accepts exactly one element, `<agents_disconnection_time>`.
  Every other element is a startup error.
- `wazuh-indexer-plugins` migration guide: "Wazuh indexer 4.x data is not migrated to 5.x."

### 1.3 What merging PR #744 would do

The 5.0 manager uses `/var/wazuh-manager` and `/etc/wazuh-manager`, which are not on our claim, and does not read
our mounted `ossec.conf`. The indexer would open a 4.x data directory with a new major version. The agents would
speak a protocol the 4.x manager does not have. Result: the SIEM is dark and the 4.x index data may be changed.

### 1.4 Does 5.0 keep our mechanisms?

| Today (4.14.12) | 5.0.0 | What it means here |
|---|---|---|
| Indexer user list mounted from git (`wazuh-internal-users`) | **Not kept.** The image writes its own digests into `internal_users.yml` at start | Do not mount ours. Git keeps the passwords in a SOPS secret in `wazuh-5` |
| Accounts `wazuh-svc`, `admin`, `kibanaserver` | `admin`, `kibanaserver`, `wazuh-manager`. `INDEXER_USERNAME` is ignored | `wazuh-svc` disappears; the manager always logs in as `wazuh-manager` |
| `DASHBOARD_USERNAME` / `DASHBOARD_PASSWORD` by env | User is always `kibanaserver`; the password comes from the credentials file | Drop the username variable |
| Alphanumeric passwords | 12-64 characters, with lower case, upper case, digit **and** one of `. , _ + : @ % ^ = ~ -` | Today's values would be refused; generate new ones |
| Never run `securityadmin.sh -cd` | `/securityadmin.sh` **without arguments does the same thing** as `-cd`; `indexer-security-init.sh` too | The ban stays and covers both. Rotate with `/password-tool.sh --user <name>` |
| Admin client certificate route | Kept (`config/certs/admin.pem`, same path) | All gates below use it |
| Filebeat: `alerts.json` -> indexer | **Removed.** The manager sends events itself | `docs/sops/wazuh-siem-recovery.md` needs a rewrite. The manager stays Ready even when its login is refused, so only contents gates count |
| SAML through Authentik | Kept: same plugin, same path `/_opendistro/_security/saml/acs` | Same hostname, so no Authentik change is expected. `config.yml` is carried. `roles_mapping.yml` must start from the 5.0 file, plus our `authentik Admins` entry |
| `wazuh.yml` with `run_as: false` | File gone; `wazuh_core.hosts` in `opensearch_dashboards.yml`, `run_as` defaults to true | Set `RUN_AS=false` to keep today's behaviour |
| 41 XML decoders, 64 XML rules | Not read | Rewrite: 39 plain alerting rules at most. 16 level-0 rules become filters or are dropped. 9 frequency rules: D5 |
| `wazuh-alerts-*`, `rule.level` 0-15, `rule.groups`, `agent.name` | Events `wazuh-events-v5-<category>`, findings `wazuh-findings-v5-<category>`; `wazuh.rule.level` is `informational` to `critical`; `wazuh.rule.title`; `wazuh.agent.name` | Every query in `security-check.py` section 13 changes. `agent_control -l` is replaced by the manager API |
| Agents: 1514/1515, no agent state, new enrollment on each pod start | HTTPS on 1517, enrollment token | Identity must survive a pod restart, see A6 |
| Manager UDP 514 receiver | Removed | rsyslog + a 5.0 agent, or nothing (D2) |

### 1.5 Capacity: the 5.0 indexer needs far more disk

4.x stores only alerts: about 28,000 a day. 5.0 stores every classified **event**. Measured on 2026-12-24, the
manager processed 2.33 million events in 13.9 hours, about 4 million a day. At the upstream figure of 0.6 KB each,
that is up to 2.4 GB a day. The 10Gi size of the 4.x claim would fill in four days.

The 5.0 defaults delete events one hour after an index reaches 20 GB, and findings 90 days after that. One busy
category therefore takes up to 40 GB. **A1 uses a 120Gi indexer claim.** Longhorn stores three copies. Free space
per node was 414, 484 and 423 GiB. Stage A also decides whether noisy sources are filtered out.

`allowVolumeExpansion` is on, so the claim can grow. It cannot shrink.

## 2. Pre-checks

2.0 D1 is recorded as **B** and D2-D5 are answered in the go/no-go issue. Without that, stop.

2.1 **Stage A is merged and reviewed.** These files exist, and the cutover patch still applies:
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
ls kubernetes/apps/security/wazuh-5/ks.yaml kubernetes/apps/security/wazuh-5/content/manifest.json \
   kubernetes/apps/security/wazuh-5/cutover.patch
git apply --check kubernetes/apps/security/wazuh-5/cutover.patch && echo PATCH-OK      # must print PATCH-OK
```

2.2 Health floor:
```bash
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'      # header only
kubectl get sts,deploy,ds -n security | grep -i wazuh           # 1/1, 1/1, 1/1 and 3 ready agents
kubectl get volumes.longhorn.io -n storage pvc-a7b0cc31-d06f-455d-a0bd-c869b7e79eab pvc-13694b98-5c6d-4fb5-b3a7-cb9837e2cabb \
  -o custom-columns=N:.metadata.name,ROB:.status.robustness,LAST:.status.lastBackupAt     # both healthy
```

2.3 **Helpers and 4.x baseline.** Run the whole plan in one `bash` shell. No password is read or printed.
```bash
export W=$(mktemp -d); chmod 700 $W
C=/usr/share/wazuh-indexer/config/certs
idx() { kubectl exec -i -n "$1" wazuh-indexer-0 -c wazuh-indexer -- curl -s --max-time 30 --cacert $C/root-ca.pem --cert $C/admin.pem --key $C/admin-key.pem -H 'Content-Type: application/json' -X "$2" "https://localhost:9200$3" -d @-; }
# judge NAME wantedfile : every line of the file needs a bucket > 0 in aggregation "a"
judge() { python3 -c '
import sys, json
name, wf = sys.argv[1:3]
want = [l.strip() for l in open(wf) if l.strip()]
try:
    got = {b["key"]: b["doc_count"] for b in json.load(sys.stdin)["aggregations"]["a"]["buckets"]}
except Exception as e:
    sys.exit(f"{name} FAIL no usable reply: {type(e).__name__}")
miss = [w for w in want if got.get(w, 0) < 1]
ok = bool(want) and not miss
print(name, "PASS" if ok else "FAIL", f"wanted={len(want)} missing={miss}")
sys.exit(0 if ok else 1)' "$1" "$2"; }
printf 'k8s-nuc14-01\nk8s-nuc14-02\nk8s-nuc14-03\n' > $W/nodes.txt
echo '{"size":0,"query":{"range":{"@timestamp":{"gte":"now-30m"}}},"aggs":{"a":{"terms":{"field":"agent.name","size":20}}}}' \
  | idx security POST '/wazuh-alerts-*/_search' | judge BASE $W/nodes.txt
```
Must print `BASE PASS wanted=3 missing=[]`. On 2026-12-24 each node had 184-199 alerts in 30 minutes. The manager
itself has no bucket, and that is normal. A login or index problem prints `BASE FAIL no usable reply`.

2.4 **backup_gate**: newest backup of each volume is `Completed` and younger than 26 h.
```bash
kubectl get backups.longhorn.io -n storage -o custom-columns=N:.metadata.name,VOL:.status.volumeName,STATE:.status.state,AT:.status.backupCreatedAt \
  | grep -e pvc-a7b0cc31 -e pvc-13694b98 | sort -k4 | tail -4
```
Source: CronJob `storage/daily-backup-all-volumes`, 23:00 UTC. Otherwise take a manual backup in the Longhorn UI.

2.5 **restore_proof** (do it before the window; it can take a while). In the Longhorn UI, restore the newest manager
backup to the new volume `wazuh4x-restoretest` with one replica. Create a PV and PVC of the same name in ns `security`
(`longhorn-static`, see `docs/sops/longhorn.md`) and a `busybox:1.38.0` pod `wazuh4x-restoretest` that mounts it
read-only at `/r`. Then:
```bash
kubectl exec -n security wazuh4x-restoretest -- sh -c 'cd /r/wazuh/var/ossec; for f in etc/client.keys etc/ossec.conf queue/db/global.db api/configuration/security/rbac.db; do test -s $f && echo OK || echo MISSING $f; done'
```
PASS = four `OK`. Any `MISSING` = no Stage C. Afterwards delete the pod, PVC, PV and scratch volume. First check that
the PV's `volumeHandle` is `wazuh4x-restoretest`.

2.6 No plan from `conflicts_with` runs in the same window or is half finished.

## 3. Steps

### Stage A - authoring (git only, days before the window)

The new directory is not listed in `kubernetes/apps/security/kustomization.yaml` until B1, so nothing deploys.

- **A1 Manifests** in `kubernetes/apps/security/wazuh-5/` from `wazuh-kubernetes` v5.0.0, single node.
  - `ks.yaml`: Kustomization `wazuh-5`, `targetNamespace: wazuh-5`, the same `dependsOn` as `wazuh/ks.yaml`, plus the
    `decryption` and `postBuild` that the parent adds.
  - Keep these object names, the gates use them: `statefulset/wazuh-manager-master`, `statefulset/wazuh-indexer`
    (container `wazuh-indexer`), `deployment/wazuh-dashboard`, `deployment/wazuh-syslog`, `service/wazuh-agents` (1517).
  - The namespace needs the label `pod-security.kubernetes.io/enforce: privileged`: an init container sets
    `vm.max_map_count` as privileged, and the containers must start as root. Do not add `runAsUser`.
  - Indexer claim 120Gi, StorageClass `longhorn` (StatefulSet claims).
  - `opensearch.yml` must not contain `compatibility.override_main_response_version`: the node would not boot.
  - Dashboard: own claim for its config, `strategy: Recreate`, no read-only `subPath` over its config file.
- **A2 Manager config** `wazuh-manager.conf`: `<remote><legacy>` off, `<global>` with only
  `<agents_disconnection_time>`, `<cluster>` with a key of exactly 32 alphanumeric characters, `<indexer><hosts>` + CA.
  In `<auth>` set `use_password` to `no` and carry today's 30-second `force` times; the 5.0 default is one hour.
  There is no Docker on the Mac. B3 validates the file in the cluster.
- **A3 Detection content** in `wazuh-5/content/`: decoders (YAML), rules (Sigma), a loader script that uses the content
  API (Draft -> Test -> Custom, then a detector, at most 50 rules each), and **`manifest.json`**:
  ```json
  {"decoders": ["decoder/<name>/0"], "rules": ["<rule title>"], "monitors": ["<monitor name>"],
   "samples": [{"rule": "<rule title>", "event": "<one raw log line, may contain @ID@>"}]}
  ```
  - Every rule has at least one sample. Titles contain no placeholder, because the gates compare them literally.
  - One rule is titled `cberg canary` and matches `WAZUH5-CANARY-`. Its decoder must set `message`. The original log
    line is not searchable in 5.0, and events without a decoder are not stored at all.
  - Must be covered: the Envoy scan and path-probe rules, and the Falco rules 100400-100417 with their exceptions.
    The UniFi rules only if D2 = keep. No Falco integration was found in the upstream repositories: write one.
  - Samples are committed to a public repo: use invented addresses and names.
- **A4 `deployment/wazuh-syslog`**: a 5.0 agent named `wazuh-canary` that reads `/var/log/remote/*.log` from an emptyDir,
  with `/var/ossec/etc` on a small Longhorn claim, `strategy: Recreate`, `replicas: 0`. If D2 = keep, add an rsyslog
  container and a LoadBalancer Service `wazuh-syslog`; its `lbipam.cilium.io/ips` value arrives with the Stage C patch.
- **A5 Secrets** (SOPS, namespace `wazuh-5`): the `wazuh-credentials` env files for indexer, manager and dashboard;
  certificates with SANs for the new service names, incl. `wazuh-agents.wazuh-5.svc.cluster.local` on the agent listener
  and an admin client pair; the SAML `config.yml` and the 5.0-based `roles_mapping.yml`. Mount them under
  `config/wazuh-indexer-security/`, which replaces `opensearch-security/`. Also an empty `wazuh-enrollment` secret in
  `wazuh-5` and one in `security`. Values are read once, at the first start.
- **A6 Agent for Stage C**: a new ConfigMap `wazuh-agent5-config` with the 11 `<localfile>` blocks of today.
  - Keep the literal `CHANGE_MANAGER_ENDPOINT` in `<agent><manager><endpoint>`. Without it the token is silently ignored.
  - Set only `WAZUH_ENROLLMENT_TOKEN`. With `WAZUH_MANAGER_ENDPOINT` or `WAZUH_MANAGER_SERVER` as well, the container exits.
  - Put `/var/ossec/etc` on the hostPath `/var/lib/wazuh-agent/etc` (`DirectoryOrCreate`), so that a pod restart keeps
    the agent's identity and a later token expiry does no harm. Keep the agent name = node name.
- **A7 Consumers**: `security-check.py` section 13 gets a constant `WAZUH_MAJOR = 4`. With 5 it reads the new indices and
  fields in ns `wazuh-5`. Unit test `runbooks/tests/test-wazuh5-section13.py`: a fixture with findings gives findings, an
  empty or failed reply gives a **degraded** row, never a clean one. Prepare the SOP rewrite.
- **A8 `cutover.patch`**: the Stage C diff (listed in C1), without any secret in it.
- **A9 PrometheusRule** edit, prepared and committed in B1. The `sed` was dry-run on a copy on macOS: 5 lines change.

### Stage B - 5.0 next to 4.x (about 80 min). 4.x keeps running.

B1. Edit two files:
```bash
R=kubernetes/apps/monitoring/kube-prometheus-stack/app/wazuh-alerts.yaml
yq -i '.resources += ["./wazuh-5/ks.yaml"]' kubernetes/apps/security/kustomization.yaml
sed -i '' 's/namespace="security", pod=~"wazuh-/namespace=~"security|wazuh-5", pod=~"wazuh-/' $R
git diff kubernetes/apps/security/kustomization.yaml     # one added line under resources:   +  - ./wazuh-5/ks.yaml
git diff $R | grep -c '^+  '                               # 5
```
Then add this rule to group `wazuh.pods.health` in `$R`. It works before, during and after the cutover. Both halves were
tested against Prometheus: no result today, a result for a namespace that does not exist.
```yaml
        - alert: WazuhSiemNotServing
          expr: |
            (sum(kube_statefulset_status_replicas_ready{namespace=~"security|wazuh-5",statefulset="wazuh-indexer"}) or vector(0)) == 0
            or
            (sum(kube_statefulset_status_replicas_ready{namespace=~"security|wazuh-5",statefulset="wazuh-manager-master"}) or vector(0)) == 0
          for: 15m
          labels:
            severity: warning
          annotations:
            summary: "No Ready Wazuh indexer or manager in either namespace"
```

B2. Commit and push:
```bash
git commit --only kubernetes/apps/security/kustomization.yaml $R \
  -m "feat(wazuh): stand up Wazuh 5.0.0 in ns wazuh-5 next to 4.x (plan wazuh-5.0.0 stage B)"
git log -1 --format=%s; git show --stat HEAD              # the subject above, exactly two files
git push; B2=$(git rev-parse HEAD); echo $B2              # write it in the execution record
```

B3. Wait for Flux, then validate the manager config:
```bash
flux get kustomization wazuh-5 -n security                 # READY True, revision = $B2
kubectl rollout status sts/wazuh-indexer sts/wazuh-manager-master -n wazuh-5 --timeout=15m
kubectl exec -n wazuh-5 wazuh-manager-master-0 -c wazuh-manager -- /var/wazuh-manager/bin/wazuh-manager-conf validate; echo rc=$?    # rc=0
```

B4. Check for default passwords, with `tools/tests/check-default-credentials.sh --namespace wazuh-5` from a
`wazuh-kubernetes` v5.0.0 checkout. Exit code 0 is required.

B5. Create the enrollment token. It is never printed. `--address` must be a SAN of the agent listener certificate.
```bash
kubectl exec -n wazuh-5 wazuh-manager-master-0 -c wazuh-manager -- /var/wazuh-manager/bin/wazuh-manager-authd \
  --create-enrollment-token --address wazuh-agents.wazuh-5.svc.cluster.local --ttl 30d > $W/tok 2> $W/tok.err
chmod 600 $W/tok; wc -l < $W/tok; test -s $W/tok && echo TOKEN-OK       # one line, TOKEN-OK
for f in kubernetes/apps/security/wazuh-5/app/wazuh-enrollment.sops.yaml kubernetes/apps/security/wazuh/app/wazuh-enrollment.sops.yaml; do
  python3 -c 'import json,sys;print(json.dumps(open(sys.argv[1]).read().strip()))' $W/tok | sops set --value-stdin $f '["stringData"]["token"]'
  grep -c 'token: ENC\[' $f                                 # 1
done
yq -i '.spec.replicas = 1' kubernetes/apps/security/wazuh-5/app/wazuh-syslog-deployment.yaml
git commit --only kubernetes/apps/security/wazuh-5/app/wazuh-enrollment.sops.yaml kubernetes/apps/security/wazuh/app/wazuh-enrollment.sops.yaml \
  kubernetes/apps/security/wazuh-5/app/wazuh-syslog-deployment.yaml -m "feat(wazuh): enrollment token and canary agent for wazuh-5 (plan wazuh-5.0.0 stage B)"
git show --stat HEAD; git push; B5=$(git rev-parse HEAD); echo $B5; rm -f $W/tok
```

B6. Load the content with the A3 loader script, then run gates 4.1, 4.2 and 4.5.

B7. Identity test: the canary must keep its agent id across a pod restart. Define `f` from 4.3 first.
```bash
kubectl rollout restart deploy/wazuh-syslog -n wazuh-5 && kubectl rollout status deploy/wazuh-syslog -n wazuh-5 --timeout=5m
# run gate 4.5 again (it sets a new T0 and must PASS), then:
f now-2h wazuh.agent.id ',{"term":{"wazuh.agent.name":"wazuh-canary"}}' | idx wazuh-5 POST '/wazuh-events-v5-*/_search' \
  | python3 -c 'import sys,json;b=json.load(sys.stdin)["aggregations"]["a"]["buckets"];print("IDENTITY","PASS" if len(b)==1 else "FAIL",len(b))'
```
Two ids, or a 4.5 that no longer passes (enrollment refused), mean that A6 would fail on the nodes too.

If a gate fails: 5.1, and stop. If all pass after T+90, stop here as well. Both stacks may run in parallel for a week.

### Stage C - cutover (about 130 min). Needs green Stage B gates, 2.4 today and 2.5.

C1. Apply the prepared patch and check that it contains this and nothing else:
- `wazuh-manager-statefulset.yaml`, `wazuh-indexer-statefulset.yaml`, `wazuh-dashboard-deployment.yaml`: `replicas: 0`.
- `wazuh-agents-daemonset.yaml`: image 5.0.0; the token from secret `wazuh-enrollment`; all `WAZUH_MANAGER_*` and
  `WAZUH_REGISTRATION_*` variables removed; `wazuh-agent5-config` and the hostPath from A6.
- `wazuh-manager-services.yaml`: `wazuh-syslog-unifi` removed.
- `httproute.yaml`: HTTPRoute and Backend removed; the same hostname and Homepage entries appear in `wazuh-5`.
- `security-check.py`: `WAZUH_MAJOR = 5`.
- If D2 = keep: `lbipam.cilium.io/ips: "192.168.55.27"` on `service/wazuh-syslog`.
```bash
git apply kubernetes/apps/security/wazuh-5/cutover.patch
git diff --stat
git commit --only kubernetes/apps/security/wazuh/app kubernetes/apps/security/wazuh-5 runbooks/security-check.py \
  -m "feat(wazuh): cut over agents, syslog and dashboard to Wazuh 5.0.0; scale 4.x to 0 (plan wazuh-5.0.0 stage C)"
git log -1 --format=%s; git show --stat HEAD               # only the files listed above
export MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); git push; C1=$(git rev-parse HEAD); echo $C1 $MERGED_AT
```
The 4.x claims are not in this commit. Flux does not own StatefulSet claims, so `prune` cannot remove them.

C2. Confirm that the new pods are really the new version, not only that a rollout finished:
```bash
kubectl rollout status ds/wazuh-agent -n security --timeout=15m
kubectl get pods -n security -l app=wazuh-agent -o jsonpath='{range .items[*]}{.spec.nodeName}{" "}{.spec.containers[0].image}{" "}{.status.containerStatuses[0].ready}{"\n"}{end}'
```
Three lines, each with `wazuh/wazuh-agent:5.0.0 true`. If D2 = keep, `kubectl get svc wazuh-syslog -n wazuh-5` shows
192.168.55.27. The address stays pending until Flux has removed the old Service.

C3. Run gates 4.3 to 4.7. If one fails after its waiting time: 5.2.

C4. `gh pr close 744 --comment "Superseded by the side-by-side migration."` Commit the SOP rewrite from A7.

## 4. Verification

4.1 **Stack health** (Stage B, and again after Stage C). Both numbers must be 1; an absent series prints nothing and fails.
```bash
for s in wazuh-indexer wazuh-manager-master; do kubectl exec -n monitoring prometheus-kube-prometheus-stack-0 -c prometheus -- \
  promtool query instant http://localhost:9090 "kube_statefulset_status_replicas_ready{namespace=\"wazuh-5\",statefulset=\"$s\"}" | grep -o '=> 1 ' || echo "$s FAIL"; done
kubectl get deploy wazuh-dashboard -n wazuh-5 -o jsonpath='{.status.readyReplicas}{"\n"}'                    # 1
kubectl get pods -n wazuh-5                                                                                   # no restarts in 15 min
echo '{}' | idx wazuh-5 GET /_cluster/health | python3 -c 'import sys,json;print(json.load(sys.stdin)["status"])'     # green or yellow
```

4.2 **CONTENTS ASSERTION: our detection content is loaded** - measured by the names in `manifest.json`, compared to the
`wazuh-threatintel-*` indices, space `custom`. Stock content only prints `FAIL` with the missing names.
```bash
M=kubernetes/apps/security/wazuh-5/content/manifest.json
python3 -c '
import json, sys
m = json.load(open(sys.argv[1])); w = sys.argv[2]
assert {s["rule"] for s in m["samples"]} == set(m["rules"]), "a rule has no sample"
assert "cberg canary" in m["rules"], "canary rule missing"
for k in ("rules", "decoders"): open(f"{w}/{k}.txt", "w").write("\n".join(m[k]) + "\n")' $M $W && echo MANIFEST-OK
q() { echo "{\"size\":0,\"query\":{\"bool\":{\"filter\":[{\"term\":{\"space.name\":\"custom\"}},{\"term\":{\"document.enabled\":true}}]}},\"aggs\":{\"a\":{\"terms\":{\"field\":\"$1\",\"size\":500}}}}"; }
q document.metadata.title | idx wazuh-5 POST /wazuh-threatintel-rules/_search    | judge RULES $W/rules.txt
q document.name           | idx wazuh-5 POST /wazuh-threatintel-decoders/_search | judge DECODERS $W/decoders.txt
```
If D5 = rebuild, also compare `monitors` in the manifest with the monitors in the dashboard under Alerting.

4.3 **CONTENTS ASSERTION: events of every node arrive** - T+20 min, compared to the three node names of 2.3.
```bash
f() { echo "{\"size\":0,\"query\":{\"bool\":{\"filter\":[{\"range\":{\"@timestamp\":{\"gte\":\"$1\"}}}$3]}},\"aggs\":{\"a\":{\"terms\":{\"field\":\"$2\",\"size\":500}}}}"; }
f $MERGED_AT wazuh.agent.name "" | idx wazuh-5 POST '/wazuh-events-v5-*/_search' | judge NODES $W/nodes.txt
f $MERGED_AT wazuh.agent.name ',{"term":{"wazuh.protocol.location":"/var/run/falco/falco.log"}}' | idx wazuh-5 POST '/wazuh-events-v5-*/_search' | judge FALCO $W/nodes.txt
```
An agent that runs but is not enrolled has no bucket, so the gate fails. Falco was the largest 4.x source, about 15,000
alerts a day in total. If only `FALCO` fails for one node, wait another 20 minutes once before judging.

4.4 **CONTENTS ASSERTION: the syslog path works end to end** (only if D2 = keep) - one UDP line from the Mac, compared to the
index by its unique number. A receiver that binds but does not forward gives `0`.
```bash
export ID=$(date +%s)
python3 -c 'import os,socket;s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.sendto(("<134>WAZUH5-CANARY-"+os.environ["ID"]+" udp").encode(),("192.168.55.27",514))'
sleep 180
echo "{\"query\":{\"match_phrase\":{\"message\":\"WAZUH5-CANARY-$ID\"}}}" | idx wazuh-5 POST '/wazuh-events-v5-*/_count' \
  | python3 -c 'import sys,json;n=json.load(sys.stdin).get("count",0);print("SYSLOG","PASS" if n>0 else "FAIL",n)'
```
Do not use "UniFi events > 0" as a gate: 4.x itself has received none since 2026-11-20.

4.5 **CONTENTS ASSERTION: every rule still detects** - all samples are written to the canary agent's log file, and each
rule title must appear as a finding of that agent. Run in Stage B, after B7, and once after Stage C.
```bash
T0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
python3 -c 'import json,sys,time;print("\n".join(s["event"].replace("@ID@",str(int(time.time()))) for s in json.load(open(sys.argv[1]))["samples"]))' $M \
  | kubectl exec -i -n wazuh-5 deploy/wazuh-syslog -c wazuh-agent -- sh -c 'cat >> /var/log/remote/canary.log'
sleep 300
f $T0 wazuh.rule.title ',{"term":{"wazuh.agent.name":"wazuh-canary"}}' | idx wazuh-5 POST '/wazuh-findings-v5-*/_search' | judge DETECT $W/rules.txt
```
A stack that stores events but matches no rule prints `FAIL`. For a missing title, use
`POST /_plugins/_content_manager/logtest` to see which decoder or rule does not match.

4.6 **Dashboard and SAML.** The first command proves that the 5.0 dashboard hands over to Authentik. It must print `302 1`.
```bash
D=$(kubectl get httproute wazuh-dashboard -n wazuh-5 -o jsonpath='{.spec.hostnames[0]}')
curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' "https://$D/auth/saml/login?redirectHash=false" | python3 -c 'import sys;a=sys.stdin.read().split();print(a[0],sum("/application/saml/" in x for x in a[1:]))'
```
Then the operator signs in through Authentik. PASS = the overview opens, the account has the admin role, "About" shows
5.0.0, and the health check page has no failed check. Test the `302` line against 4.x first, as a control (same path).

4.7 **CONTENTS ASSERTION: the sweep reads the new indices** - measured by the unit test and by a real run without the database.
```bash
.venv/bin/python3 runbooks/tests/test-wazuh5-section13.py; echo rc=$?          # rc=0
env -u SWEEP_PG_DSN .venv/bin/python3 runbooks/security-check.py > $W/sec.txt 2>&1
grep -i wazuh $W/sec.txt | head -40
```
PASS = all three node agents are listed as active and no line says silent, degraded or query failed. The run also
rewrites the script-owned markdown report; do not commit that file with this plan.

CONTROL: metric kube_statefulset_status_replicas_ready - 1 for both StatefulSets in `wazuh-5` (4.1).
CONTROL: metric kube_daemonset_status_number_ready - 3 for `wazuh-agent` in ns `security`, 15 min after C2.
CONTROL: alertname WazuhAgentDaemonSetNotReady - not firing 15 min after C2.
CONTROL: alertname WazuhPodCrashLooping - not firing in either namespace at the end of the window.

The alerts WazuhIndexerPodNotReady, WazuhManagerPodNotReady and WazuhDashboardDown are not used as gates, because they
stay silent when a pod does not exist. The new `WazuhSiemNotServing` covers that case.

**Next day:** repeat 4.3 with `now-1h`, and read the indexer disk use (`echo '{}' | idx wazuh-5 GET '/_cat/allocation?v'`).
More than 5 GB of growth in a day means the estimate in 1.5 is wrong: filter sources or grow the claim.

## 5. Rollback

5.1 **Stage B fails** (4.x was never touched):
```bash
git revert --no-edit $B5 $B2 && git push        # only $B2 if B5 was not reached
```
This also restores the PrometheusRule. Flux removes the `wazuh-5` objects. If Flux also removes the namespace, its claims
go with it. That is acceptable: they hold only test data, and the 4.x claims are in ns `security`. Check for leftovers with
`kubectl get pvc -n wazuh-5`. Then run 2.2 and 2.3 again.

5.2 **Stage C fails.** Revert everything in one push, because the new Service holds 192.168.55.27:
```bash
git revert --no-edit $C1 $B5 $B2 && git push; export REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
```
Before pushing, copy anything needed for the analysis (`kubectl logs`, 4.x is not affected): the 5.0 data is deleted.
The cluster is back when all of this is true:
- `kubectl get sts,deploy,ds -n security | grep -i wazuh`: everything ready, images 4.14.12.
- `kubectl get svc wazuh-syslog-unifi -n security` shows 192.168.55.27.
- 20 minutes later, the 2.3 query with `"gte":"$REVERTED_AT"` instead of `now-30m` prints `BASE PASS`.
- The 4.6 `302` line works again.

4.x agents enroll again by node name; `force` is on, so no manual step is needed. The files left in
`/var/lib/wazuh-agent/etc` on the nodes are not read by 4.x. Remove them before a second attempt, or the agents present
an identity the new manager does not know. Events from the 5.0 period are not in the 4.x index; note the gap.

5.3 **A 4.x claim is lost or damaged.** Restore its 2.4 backup in Longhorn to a new volume. Create a static PV for it and a
PVC with the exact claim name of the StatefulSet (`docs/sops/longhorn.md`), then do 5.2. Section 2.5 proves this path.

5.4 **After a few days on 5.0**, 5.2 still works as long as the two 4.x claims exist, but 5.0 findings are lost. Export what
is needed first.

## 6. Interference notes

- **Slot**: `sun-attended` only. It needs about 210 of the 220 usable minutes, so nothing larger than a trivial plan fits
  next to it. The Sundays up to 2027-01-10 are taken. Splitting B and C over two Sundays is the calmer choice.
- **Load**: the first days write several GB a day to a three-replica volume. Do not combine with etcd or disk-latency work.
- **Alerts**: 4.x at zero replicas raises no pod alert. WazuhPodRestarted may fire once during C2.
- **Sweep**: do not run Stage C during a sweep. Level-based findings (F-2804f72b, F-16ccc9da, F-b8c563f5, F-91e289fa) and
  the Falco tuning findings change meaning and need a review afterwards.
- **Reciprocal entries** are missing in `authentik-2026.11.0`, `cilium-1.20.6`, `talos-hardware-watchdog`,
  `envoy-gateway-1.10.1`, `longhorn-1.13.0`, `talos-linux-1.14.6` and `kube-prometheus-stack-94.7.1`.
- **Afterwards, not in this plan**: a `wazuh-4x-decommission` plan at least 14 days later removes the 4.x manifests and
  claims (storage-safety pre-flight). Until then coverage still sees the 4.14.x pins: add a row to "Known phantoms" in
  `plans/README.md` when Stage C lands.
