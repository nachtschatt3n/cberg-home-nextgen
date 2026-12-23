---
plan_id: wazuh-5.0.0
component: wazuh-manager-master
also_covers: [wazuh-indexer, wazuh-dashboard, wazuh-agent]
pr: 744                               # Renovate "feat(container)!: Update Wazuh group ( 4.14.11 -> 5.0.0 )", OPEN, touches the four
                                      # image lines only. It MUST NOT be merged (section 1.3): a 5.0 image on the 4.x manifests does not
                                      # start on the 4.x claims. This plan replaces it; close #744 as superseded in Stage C.
kind: image
current: "4.14.11"                    # all four images, git AND live (sts/wazuh-manager-master, sts/wazuh-indexer, deploy/wazuh-dashboard,
                                      # ds/wazuh-agent), measured 2026-12-17.
target: "5.0.0 (wazuh stack: manager, indexer, dashboard, agent) - side-by-side re-platform, NOT an in-place image bump"
                                      # GitHub v5.0.0 (wazuh/wazuh) published 2026-12-15T12:52Z, marked Latest, not pre-release.
                                      # Docker Hub tags 5.0.0 exist for all four images (pushed 2026-12-15 09:47-09:55Z).
                                      # wazuh/wazuh-kubernetes v5.0.0 published 2026-12-15T21:19Z.
update_type: migration
risk: high                            # Upstream: "A 4.x deployment cannot be upgraded in place." Every config file, every custom
                                      # decoder/rule, the index layout, the credential model, the agent protocol and the syslog
                                      # receiver change. The SIEM is the household's detection layer and feeds the sweep's
                                      # security section; a silent 5.0 that indexes nothing reads as "all quiet".
est_duration_min: 210                 # Stage B (parallel 5.0 stack, no agents) 80 + Stage C (cutover) 130. Stage A (authoring) is
                                      # NOT window time - it is git work that must be merged and reviewed before this plan is runnable.
                                      # If Stage B's gates are not green by T+90, Stage C moves to the next sun-attended window.
needs_reboot: false
touches:
  namespaces: [security, wazuh-5]     # wazuh-5 is NEW (upstream k8s migration guide: never apply 5.0 in the 4.x namespace)
  resources:
    - statefulset/security/wazuh-manager-master     # Stage C: replicas 0 (claim retained, untouched = rollback)
    - statefulset/security/wazuh-indexer            # Stage C: replicas 0 (claim retained)
    - deployment/security/wazuh-dashboard           # Stage C: replicas 0
    - daemonset/security/wazuh-agent                # Stage C: image 4.14.11 -> 5.0.0, endpoint -> wazuh-5 manager, enrollment token
    - service/security/wazuh-syslog-unifi           # Stage C: removed; LB IP 192.168.55.27 moves to the new rsyslog receiver
    - httproute/security/wazuh-dashboard            # Stage C: hostname wazuh.${SECRET_DOMAIN} moves to the 5.0 dashboard
    - backend/security/wazuh-dashboard-tls          # Stage C: replaced by a wazuh-5 Backend
    - configmap/security/wazuh-config               # agent.conf rewritten for 5.0 (enrollment/server block)
    - pvc/security/wazuh-manager-master-wazuh-manager-master-0   # NOT modified, NOT deleted (rollback)
    - pvc/security/wazuh-indexer-data-wazuh-indexer-0            # NOT modified, NOT deleted (rollback + 4.x alert history)
    - "namespace/wazuh-5 + its sts/wazuh-manager-master, sts/wazuh-indexer, deploy/wazuh-dashboard, deploy/wazuh-syslog (new), new PVCs"
    - kustomization/flux-system/wazuh-5             # new Flux Kustomization
    - runbooks/security-check.py                    # slice 4 queries wazuh-alerts-* and 4.x rule ids; must move to 5.0 indices
  shared:
    - storage/longhorn                # new dynamic PVCs for the 5.0 indexer + manager (StatefulSet claims)
    - gateway/envoy                   # HTTPRoute + Backend for the dashboard on envoy-internal (no Gateway edit)
    - authentik                       # dashboard SAML login; READ dependency + possibly a provider ACS/entity change (section 1.4)
    - monitoring                      # wazuh-alerts PrometheusRule selects by pod/namespace; gates read Prometheus
    - cilium-lb-ipam                  # 192.168.55.27 is re-homed from service/wazuh-syslog-unifi to the rsyslog receiver
    - falco                           # Falco JSON -> agent logcollector -> manager path is re-implemented under the 5.0 engine
    - sweep-security-section          # every Wazuh-derived finding (level>=12, attack/recon/web_scan volume) changes source
depends_on: []
conflicts_with:
  - longhorn-priority-class-critical  # (b) scales down/detaches every volume incl. both wazuh claims and the new wazuh-5 claims
  - longhorn-1.13.0                   # (b) one-way storage engine upgrade under the new indexer claim while it is first-written
  - talos-linux-1.14.6                # (b) rolls all nodes: evicts the agent DaemonSet and both stacks mid-cutover
  - envoy-gateway-1.10.1              # (b)+(c) swaps the gateway layer; the 4.4 dashboard/SAML gate cannot be attributed
  - flux-oci-chart-sources            # (c) its stage 3 re-sources helmrelease/security/falco; the 4.3 Falco-ingest gate cannot be judged
exclusive: false
security_ref: F-f6c8f130              # image findings on the 4.14.11 stack; detail stays in sweep_findings (docs/sops/vulnerability-disclosure.md)
capability_change: true               # HONEST: the syslog receiver leaves the manager (rsyslog + agent instead), XML rules become
                                      # engine decoders + Sigma detectors, "alerts" become "findings" in new indices, new dashboard
                                      # (health check, AI assistant key), new API RBAC defaults. User- and sweep-visible behaviour changes.
rollback_class: backup-restore        # Primary rollback is a git revert of the Stage C commit: the 4.x claims are scaled to 0, never
                                      # written by 5.0, never deleted. backup-restore (not git-revert) because the manager claim is the
                                      # only copy of 4.x agent identity/RBAC and the indexer claim of 4.x alert history: if either is
                                      # lost the revert alone does not restore them.
backup_gate: "Both 4.x Longhorn volumes (pvc-a7b0cc31-d06f-455d-a0bd-c869b7e79eab manager, pvc-13694b98-5c6d-4fb5-b3a7-cb9837e2cabb
  indexer) have a Completed Backup CR created AFTER the Stage C start minus 26h; if not, take a manual Longhorn backup of each (UI or
  Backup CR) and wait for state Completed before the Stage C push (section 2.4)."
restore_proof: "Section 2.5: restore the newest manager backup into scratch Longhorn volume wazuh4x-restoretest, mount it read-only in
  a busybox pod in ns security, and assert wazuh/var/ossec/etc/client.keys and wazuh/var/ossec/queue/db/global.db exist with non-zero
  size and wazuh/var/ossec/etc/ossec.conf contains '<connection>syslog</connection>'; then delete pod, PVC, PV and scratch volume. A
  backup that does not restore is a NO-GO for Stage C."
autonomy_override: human-gated        # credentials (enrollment token, new indexer/API passwords), kubectl exec steps, operator decision
finding_refs: [F-f6c8f130, F-b70b2c8e, F-b1d8f581, F-178904c1, F-30f27c1e, F-66a99f23, F-79b483a8, F-8a3990f4]
                                      # security image rows (manager/indexer/dashboard/agent) + the four version rows "4.14.11 -> 5.0.0
                                      # (major)", queried 2026-12-17 via policy-cli finding list --grep wazuh.
review: needs-fix@2026-12-18   # plan-reviewer 2026-12-18 (sweep d14e846f): 6 blocking — B3 Kustomization namespace is security not flux-system; §4.4 macOS logger lacks -n/-P/-d (use python UDP); §2.3/4.3/5.2 indexer creds live only in manager pod (401); wazuh-alerts PrometheusRule hardcodes namespace=security (passes on absence, file outside commit); gates 4.2/4.5/4.7 are prose pending Stage A; missing conflict authentik-2026.11.0. Operator §0 choice (stay 4.14.x vs migrate) still open.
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
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-17"
premises:
  - id: manager-live-4.14.11
    why: "current: and the whole migration path assume the 4.x manager is what runs. 5.0.0 here means PR #744 or a hand edit landed: STOP, that stack cannot start on the 4.x claims (section 1.3)."
    run: kubectl get statefulset wazuh-manager-master -n security -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "wazuh/wazuh-manager:4.14.11"
  - id: indexer-live-4.14.11
    why: "The 4.x indexer claim is the rollback and the alert history; it must still be served by the 4.x image."
    run: kubectl get statefulset wazuh-indexer -n security -o jsonpath='{.spec.template.spec.containers[?(@.name=="wazuh-indexer")].image}'
    expect_exact: "wazuh/wazuh-indexer:4.14.11"
  - id: dashboard-live-4.14.11
    why: "Stage C moves the hostname from this Deployment; a different image means the starting point changed."
    run: kubectl get deployment wazuh-dashboard -n security -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "wazuh/wazuh-dashboard:4.14.11"
  - id: agent-ds-live-4.14.11
    why: "The agent IS pinned and live: a DaemonSet (wazuh-agents-daemonset.yaml), which plan-generate does not scan (it reads Deployment/StatefulSet/HelmRelease only)."
    run: kubectl get daemonset wazuh-agent -n security -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "wazuh/wazuh-agent:4.14.11"
  - id: syslog-receiver-still-on-manager
    why: "5.0 removes <connection>syslog</connection> (startup error). 1 = the UniFi receiver still lives on the manager and Stage A's rsyslog replacement is still required."
    run: grep -c 'connection.syslog./connection' kubernetes/apps/security/wazuh/app/wazuh-config-configmap.yaml
    expect_exact: "1"
  - id: no-wazuh-5-namespace-yet
    why: "0 = Stage B has not run; 1 = a partial earlier attempt exists and must be inspected before re-running Stage B."
    run: kubectl get namespace -o name | grep -c '^namespace/wazuh-5$'
    expect_exact: "0"
  - id: both-4x-claims-bound
    why: "The rollback lives on these two claims; both must be Bound before anything is scaled to 0."
    run: kubectl get pvc -n security -o jsonpath='{range .items[*]}{.metadata.name}={.status.phase}{"\n"}{end}' | grep -c -e '^wazuh-manager-master-wazuh-manager-master-0=Bound$' -e '^wazuh-indexer-data-wazuh-indexer-0=Bound$'
    expect_exact: "2"
needs_replan: "premise-fail: manager-live-4.14.11: got 'wazuh/wazuh-manager:4.14.12', want exactly 'wazuh/wazuh-manager:4.14.11'; indexer-live-4.14.11: got 'wazuh/wazuh-indexer:4.14.12', want exactly 'wazuh/wazuh-indexer:4.14.11'; dashboard-live-4.14.11: got 'wazuh/wazuh-dashboard:4.14.12', want exactly 'wazuh/waz"
needs_replan_since: "2026-12-23"
---

# wazuh-5.0.0 - Wazuh 4.14.11 -> 5.0.0 (manager, indexer, dashboard, agent)

## 0. Operator decision required BEFORE this plan is scheduled

This is not a version bump. It is a re-platform of the SIEM with capability changes, and the
alternative is real: Wazuh is still shipping 4.x patch lines (`v4.14.12-rc2` published
2026-12-15, `v4.10.6-rc2` 2026-12-16; Docker Hub `wazuh/wazuh-manager:4.14.12` not yet published,
404 on 2026-12-17). The image findings this plan answers are rated **medium** on the contextual
board (internal exposure, not KEV - see the finding records). Whether 4.14.12 clears them is not
known until it is published and scanned.

Two options, operator picks one:

- **(A) Stay on 4.14.x for now.** Close PR #744. Let 4.14.12 land as an ordinary patch (auto-update
  Step 0). Keep this plan `draft` as the record of the 5.0 assessment. Stop Renovate from proposing
  5.x for the group (a `allowedVersions: "<5.0.0"` packageRule for `wazuh/wazuh-*`), so coverage stops
  re-dispatching. The findings then re-rate against 4.14.12.
- **(B) Migrate now.** Do Stage A (git authoring, not window time), get it reviewed, then run
  Stages B and C below in one attended Sunday window (or two).

The planner's recommendation is **(A) until 4.14.12 GA is scanned**, then (B) as a planned project.
Reason: (B) removes the UniFi syslog receiver and every custom rule unless Stage A is done
completely, and the 5.0.0 release is 2 days old with heavy churn (its notes carry fixes for
upgrade paths that were broken in the RCs).

## 1. Summary & why held

All four images move together (Renovate group PR #744, one commit for four image lines). Held by
coverage as `major - needs an assessed window plan`. The assessment is that a plain merge would take
the SIEM down.

### 1.1 Where each image is pinned (and the agent question)

| Image | File | Object | Live |
|---|---|---|---|
| `wazuh/wazuh-manager:4.14.11` | `kubernetes/apps/security/wazuh/app/wazuh-manager-statefulset.yaml:91` | `statefulset/wazuh-manager-master` | yes |
| `wazuh/wazuh-indexer:4.14.11` | `.../wazuh-indexer-statefulset.yaml:64` | `statefulset/wazuh-indexer` | yes |
| `wazuh/wazuh-dashboard:4.14.11` | `.../wazuh-dashboard-deployment.yaml:19` | `deployment/wazuh-dashboard` | yes |
| `wazuh/wazuh-agent:4.14.11` | `.../wazuh-agents-daemonset.yaml:41` | `daemonset/wazuh-agent` (3/3 Ready, one per node) | yes |

`plan-generate` reported "no Deployment/StatefulSet/HelmRelease references the image" for the
agent. That is a scanner gap, not an unused pin: the agent is a **DaemonSet**, which plan-generate
does not read. Repo correction suggested in the report.

### 1.2 Upstream evidence (quoted)

From `wazuh/wazuh-kubernetes` v5.0.0 `docs/ref/migration.md`:

> A 4.x deployment cannot be upgraded in place. The 5.0 manager uses other paths
> (`/var/wazuh-manager` and `/etc/wazuh-manager` instead of `/var/ossec`), a new configuration format
> and a new agent protocol [...] The manager claims use the `wazuh/var/ossec/*` subPaths, where 5.0
> uses `wazuh/var/wazuh-manager/*`. A 5.0 manager on a 4.x claim does not see the 4.x state.
> [...] Do not apply the 5.0 overlay in the namespace of the 4.x deployment.

From `wazuh/wazuh-docker` v5.0.0 `docs/ref/migration.md`: "5.0 does not read any 4.x configuration
file"; "The 5.0 indexer does not read the 4.x indices"; there is no `wazuh.yml` for the dashboard
in 5.x.

From `wazuh/wazuh` v5.0.0 release notes and `docs/guide/migration/`:

- `#29585`: the Wazuh Engine replaces 4.x `analysisd` "end to end", with a new ruleset.
- `rules-4x-to-5x.md`: "the manager no longer evaluates rules at all" - decoders run in the engine,
  detection runs as Sigma-format rules in the indexer, matches become **findings** in
  `wazuh-findings-v5-<category>`, events in `wazuh-events-v5-<category>`. "There is no automatic
  conversion tool. Rules must be manually rewritten."
- `xml-decoders-migration.md`: "the XML format is not read at all".
- `syslog-input-4x-to-5x.md`: "this syslog input capability has been removed from
  `wazuh-manager-remoted` [...] a `<connection>`, `<allowed-ips>` or `<denied-ips>` element under
  `<remote>` is an unknown option, and the manager refuses to start with it." Replacement: rsyslog
  on a collection host + a Wazuh agent reading its output.
- `#33124`: Filebeat removed; the manager ships to the indexer natively.
- `#38589`: `<global><agents_disconnection_alert_time>` removed - "A configuration that still
  includes it fails to start."
- `#39554`: no shipped default passwords; credentials are resolved at install time.
- `#38465`: agent enrollment moves from TCP/1515 to HTTPS `POST /enroll`; `#38091` raises authd to
  TLS 1.3 only.

### 1.3 What merging PR #744 would do here (why it must be closed, not merged)

The manager would start a 5.0 image whose state paths (`/var/wazuh-manager`, `/etc/wazuh-manager`)
are not on the claim (our subPaths are `wazuh/var/ossec/*`), with `ossec.conf` mounted at a path 5.0
does not read, so it runs on the ephemeral overlay or refuses to start. The indexer would start a
different security plugin fork against a 4.x data directory, the dashboard would look for a
`wazuh.yml` that no longer exists, and the agents would speak a protocol and enrollment path the
4.x manager does not have. Result: SIEM dark, and possibly a modified 4.x indexer data dir.

### 1.4 What this household's Wazuh actually does (inventory that Stage A must carry)

- **Manager config** (`wazuh-config` ConfigMap `master.conf`): 2 `<remote>` blocks (agents on 1514,
  UniFi syslog on UDP 514 with allowed-ips), `<vulnerability-detection>`, `<indexer>`, cluster block.
- **Custom content**: `unifi-decoder` CM (39 decoders, 50 rules), `envoy-decoder` CM (2 decoders,
  9 rules), `wazuh-local-rules` CM (5 rules incl. the 100404/100415/100417 Falco/CI tuning that open
  findings reference), plus the Socfortress Falco ruleset on the `falco-json` decoder.
- **Agent** (`agent.conf`, 16 `<localfile>` blocks incl. Falco `/var/run/falco/falco.log`), identity
  pinned to the node name, enrolls on every pod start (no agent PVC).
- **Syslog**: `service/wazuh-syslog-unifi` LoadBalancer 192.168.55.27/UDP 514, see
  `runbooks/wazuh-unifi-syslog.md`.
- **Dashboard**: SAML via Authentik (`wazuh-saml-config.sops.yaml`, indexer security `config.yml` +
  `roles_mapping.yml`), HTTPRoute on envoy-internal via an Envoy `Backend` with
  `insecureSkipVerify` (dashboard cert has no SAN). 5.0 dashboard defaults
  `OPENSEARCH_SSL_VERIFICATION_MODE=full` toward the indexer, so the SAN-less cert chain must be
  reissued with SANs anyway.
- **Consumers**: `runbooks/security-check.py` slice 4 (`wazuh-alerts-*`, rule ids, `agent_control
  -l`), `runbooks/wazuh-retention-policy.sh`, `docs/sops/wazuh-siem-recovery.md` (filebeat-based),
  PrometheusRule `kubernetes/apps/monitoring/kube-prometheus-stack/app/wazuh-alerts.yaml` (pod/DS
  readiness, namespace-scoped), sweep findings F-2804f72b / F-16ccc9da / F-b8c563f5 / F-91e289fa /
  F-e96edabf (all computed from 4.x alert levels and groups).

## 2. Pre-checks

2.0 **Operator decision (section 0) is recorded as (B)** in the go/no-go issue. Without it, stop.

2.1 **Stage A is merged and reviewed** (UNBLOCK condition for Stage B). Deliverables, all in git:
- A1 `kubernetes/apps/security/wazuh-5/` (new dir, `ks.yaml` with `targetNamespace: wazuh-5`,
  `dependsOn: longhorn, cert-manager`) derived from `wazuh/wazuh-kubernetes` v5.0.0 (single-node
  shape: 1 manager, 1 indexer, 1 dashboard), Longhorn `longhorn` class for the StatefulSet claims,
  heap per upstream (indexer 2 GB default; cluster has ~25 GB free per node, measured 2026-12-17).
  NOT yet listed in `kubernetes/apps/security/kustomization.yaml`.
- A2 `wazuh-manager.conf` rewritten per `manager-configuration-migration.md`; `<remote><legacy>`
  for 1514, no `<connection>`/`<allowed-ips>`, no `agents_disconnection_alert_time`;
  `bin/wazuh-manager-conf validate` passes in a throwaway 5.0.0 container (`docker run --rm
  --entrypoint /var/wazuh-manager/bin/wazuh-manager-conf wazuh/wazuh-manager:5.0.0 validate`
  against the mounted file).
- A3 UniFi + Envoy decoders rewritten as engine YAML decoders of a custom integration, the 64 XML
  rules (50 + 9 + 5) rewritten as Sigma rules, each with a sample log line and an expected
  finding; Falco: confirm the 5.0 default content ships a Falco JSON integration, otherwise write it.
- A4 rsyslog receiver: `deployment/wazuh-syslog` in `wazuh-5` (rsyslog writing
  `/var/log/remote/<host>.log` to an emptyDir + a 5.0 agent sidecar with a `<localfile>` block,
  upstream Option B) and a LoadBalancer Service that takes over `lbipam.cilium.io/ips:
  "192.168.55.27"` in Stage C.
- A5 credentials: one SOPS secret for the 5.0 stack (indexer admin, manager API `wazuh` and
  `wazuh-internal-client`, agent enrollment token) with strong generated values; certificates with
  SANs for indexer, dashboard and manager (fixes the SAN-less dashboard cert at the same time).
- A6 SAML for the 5.0 dashboard against the existing Authentik provider (blueprint change if the
  ACS/entity id moves), see `docs/sops/authentik.md`.
- A7 `runbooks/security-check.py` slice 4 and `runbooks/wazuh-retention-policy.sh` able to read
  `wazuh-events-v5-*` / `wazuh-findings-v5-*` (behind a switch so the change can merge before Stage
  C), with a test that injects a fixture document and fails when the index is empty;
  `docs/sops/wazuh-siem-recovery.md` rewritten for the filebeat-less path.
- A8 Agent `agent.conf` for 5.0: server/enrollment block via `WAZUH_MANAGER_ENDPOINT` +
  `WAZUH_ENROLLMENT_TOKEN`, the 16 `<localfile>` blocks carried, deprecated FIM/SCA options removed.

2.2 Health floor (read-only):
```bash
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'        # expect only the header
kubectl get sts,deploy,ds -n security | grep -i wazuh             # all READY n/n
kubectl get volumes.longhorn.io -n storage pvc-a7b0cc31-d06f-455d-a0bd-c869b7e79eab pvc-13694b98-5c6d-4fb5-b3a7-cb9837e2cabb \
  -o custom-columns=N:.metadata.name,ROB:.status.robustness,LAST:.status.lastBackupAt   # both healthy
```

2.3 Baseline for the contents gates (record the numbers in the execution record):
```bash
# 4.x events per node, last 30 min (the floor the 5.0 stack must reach):
kubectl exec -n security wazuh-indexer-0 -c wazuh-indexer -- sh -c \
  'curl -sk -u "$INDEXER_USERNAME:$INDEXER_PASSWORD" "https://localhost:9200/wazuh-alerts-*/_search?size=0" -H "Content-Type: application/json" \
   -d "{\"query\":{\"range\":{\"timestamp\":{\"gte\":\"now-30m\"}}},\"aggs\":{\"a\":{\"terms\":{\"field\":\"agent.name\",\"size\":20}}}}"'
```
Expected: buckets for `k8s-nuc14-01/02/03` and the manager, each `doc_count > 0`. (If the env
var names differ in the indexer container, read them from `secret.sops.yaml` keys with `sops -d
--extract`; never echo the value.) Also count UniFi events: same query filtered on
`decoder.name: unifi*` over `now-1h`, expect > 0.

2.4 **backup_gate**: for each of the two 4.x volumes, newest `backups.longhorn.io` in `storage`
with `status.state=Completed` and `status.backupCreatedAt` within 26 h:
```bash
kubectl get backups.longhorn.io -n storage -o custom-columns=N:.metadata.name,VOL:.status.volumeName,STATE:.status.state,AT:.status.backupCreatedAt \
  | grep -e pvc-a7b0cc31 -e pvc-13694b98 | sort -k4 | tail -4
```
Older than 26 h or not Completed: create a manual backup in the Longhorn UI for each and re-check.
(Nightly source: CronJob `storage/daily-backup-all-volumes`, 23:00 UTC; verified to exist by
the executor with `kubectl get cronjob daily-backup-all-volumes -n storage`.)

2.5 **restore_proof**: restore the newest manager backup into scratch Longhorn volume
`wazuh4x-restoretest` (Longhorn UI: Backup -> Restore, name `wazuh4x-restoretest`, 1 replica),
create PV/PVC `wazuh4x-restoretest` in ns `security` (static, `longhorn-static`, per
`docs/sops/longhorn.md`), mount read-only in a `busybox:1.38.0` pod, then:
```bash
kubectl exec -n security wazuh4x-restoretest -- sh -c 'for f in etc/client.keys queue/db/global.db etc/ossec.conf; do test -s /r/wazuh/var/ossec/$f && echo OK $f || echo MISSING $f; done; grep -c "<connection>syslog</connection>" /r/wazuh/var/ossec/etc/ossec.conf'
```
PASS = three `OK` lines and `1`. Any `MISSING` = NO-GO. Then delete pod, PVC, PV and the scratch
Longhorn volume (Longhorn-class, not CIFS - storage-safety pre-flight still: confirm the PV's
`volumeHandle` is `wazuh4x-restoretest` before deleting).

2.6 No interfering plan in flight (section 6) and `kubectl get pods -A | grep -v -e Running -e Completed`
shows nothing new.

## 3. Steps

### Stage B - parallel 5.0 stack, no agents, no syslog (~80 min). 4.x keeps running throughout.

B1. Add the Kustomization (the only edit):
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
yq -i '.resources += ["./wazuh-5/ks.yaml"]' kubernetes/apps/security/kustomization.yaml
git diff kubernetes/apps/security/kustomization.yaml     # exactly one added line:  +  - ./wazuh-5/ks.yaml
```
Check the line landed under `resources:`, not `patches:` (feedback_kustomization_append_wrong_key).
Also ensure the `wazuh-5` namespace carries the PSA `privileged` labels only if the syslog agent
sidecar needs them (it should not: it reads an emptyDir).

B2. Commit + push:
```bash
git commit --only kubernetes/apps/security/kustomization.yaml -m "feat(wazuh): stand up Wazuh 5.0.0 stack in ns wazuh-5 alongside 4.x (plan wazuh-5.0.0 stage B)"
git log -1 --format=%s     # must be the subject above
git show --stat HEAD       # one file
git push
```

B3. Wait for Flux (webhook) - `flux get kustomization wazuh-5 -n flux-system` Ready=True; pods
`wazuh-manager-master-0`, `wazuh-indexer-0`, `wazuh-dashboard-*` Running in `wazuh-5`.

B4. Run the credential check shipped by upstream (`check-default-credentials.sh --namespace
wazuh-5` from the v5.0.0 `wazuh-kubernetes` checkout) - expect no default credential reported.

B5. Verify gates 4.1 and 4.2 (stack-only gates). If they fail: Stage B rollback (section 5.1) and stop.

### Stage C - cutover (~130 min). Only after Stage B gates pass and 2.4/2.5 passed today.

C1. One commit, five edits (all prepared in Stage A as a ready diff, applied here):
- `wazuh-manager-statefulset.yaml`, `wazuh-indexer-statefulset.yaml`: `replicas: 0`.
- `wazuh-dashboard-deployment.yaml`: `replicas: 0`.
- `wazuh-agents-daemonset.yaml`: image `wazuh/wazuh-agent:5.0.0`, env
  `WAZUH_MANAGER_ENDPOINT` -> the `wazuh-5` manager service, `WAZUH_ENROLLMENT_TOKEN` from the 5.0
  SOPS secret, 1515/registration env removed, `checksum/wazuh-config` bumped for the new agent.conf.
- `wazuh-manager-services.yaml`: delete `service/wazuh-syslog-unifi` (the A4 Service in `wazuh-5`
  takes 192.168.55.27 in the same commit; Cilium LB-IPAM refuses a duplicate IP, so the old one
  must go in this commit).
- `httproute.yaml`: remove the 4.x `HTTPRoute` + `Backend`; the A1 manifests carry the 5.0 route
  for `wazuh.${SECRET_DOMAIN}` with the same Homepage annotations.
- `runbooks/security-check.py`: flip the A7 switch to the 5.0 indices.
```bash
git commit --only kubernetes/apps/security/wazuh/app kubernetes/apps/security/wazuh-5 runbooks/security-check.py \
  -m "feat(wazuh): cut over agents, syslog and dashboard to Wazuh 5.0.0; scale 4.x to 0 (plan wazuh-5.0.0 stage C)"
git log -1 --format=%s ; git show --stat HEAD
git push
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
```
The 4.x PVCs are NOT in this commit and are NOT deleted. `prune: true` on Kustomization `wazuh`
removes the deleted Service/HTTPRoute/Backend only; StatefulSet claims are not owned by Flux.

C2. Watch: `kubectl rollout status ds/wazuh-agent -n security --timeout=10m` (then confirm the
pod template generation, feedback_rollout_status_old_generation), `kubectl get svc -n wazuh-5`
shows the syslog LB with EXTERNAL-IP 192.168.55.27.

C3. Close PR #744 with a comment pointing at this plan (`gh pr close 744 --comment ...`).

C4. Run section 4.3-4.7.

## 4. Verification

4.1 (Stage B) Stack health: `kubectl get pods -n wazuh-5` all Running/Ready, no restarts in 15 min;
indexer `_cluster/health` status `green` or `yellow` (single node), from inside the pod with the
5.0 admin credential.

4.2 (Stage B) **CONTENTS ASSERTION: the engine has our content loaded.** Count the custom
integration's decoders and rules in the indexer's `wazuh-threatintel-*` indices (query by the
integration name set in A3); PASS = decoders >= 41 and rules >= 64 (the 4.x counts). An install
that only has stock content prints the stock counts with no custom integration and fails.

4.3 (Stage C) **CONTENTS ASSERTION: every node agent's events arrive.** Same terms aggregation as
2.3, against `wazuh-events-v5-*` on the 5.0 indexer, `@timestamp >= MERGED_AT`, at T+20 min.
PASS = a bucket for each of `k8s-nuc14-01`, `k8s-nuc14-02`, `k8s-nuc14-03` with `doc_count > 0`,
and at least one Falco-sourced event (filter on the Falco integration). An agent that is `Running`
but not enrolled (token refused) produces no bucket -> FAIL. (Upstream `#2796`: the 5.0 agent
container now exits non-zero on a refused enrollment, so it also shows as CrashLoopBackOff.)

4.4 (Stage C) **CONTENTS ASSERTION: syslog path round-trip.** From a node on VLAN 55 (or the
executor's Mac on the trusted VLAN if routed), send one canary line:
```bash
CANARY="WAZUH5-CANARY-$(date +%s)"
logger -n 192.168.55.27 -P 514 -d "$CANARY"
```
Within 5 min, a search of `wazuh-events-v5-*` for `$CANARY` returns `hits.total.value >= 1`. And
real UniFi traffic: UniFi events since `MERGED_AT` > 0. A receiver that binds but never reaches the
agent returns 0 -> FAIL.

4.5 (Stage C) **CONTENTS ASSERTION: detection still fires.** Feed one sample line per A3 rule class
(at least: a UniFi IPS line, an Envoy scan line, a Falco 100404-equivalent) through the canary path
and assert a document in `wazuh-findings-v5-*` for each. A stack that indexes events but matches
no rules prints events and zero findings -> FAIL. This is the gate that protects the sweep from
reading "all quiet".

4.6 (Stage C) Dashboard: SAML login through Authentik at `https://wazuh.${SECRET_DOMAIN}` lands on
the 5.0 dashboard (About page shows 5.0.0) and the health-check page reports no failed check.

4.7 (Stage C) Sweep consumer: `python3 runbooks/security-check.py` slice 4 (or its unit entry
point) against the 5.0 indices reports per-agent recency for all three nodes, NOT "silent > 2h",
and the fixture test from A7 passes.

CONTROL: alertname WazuhManagerPodNotReady - must be inactive for the namespace that serves agents after Stage C (selector must include wazuh-5; A1 updates the rule).
CONTROL: alertname WazuhIndexerPodNotReady - inactive for wazuh-5.
CONTROL: alertname WazuhDashboardDown - inactive for wazuh-5.
CONTROL: alertname WazuhAgentDaemonSetNotReady - inactive (security ns) 15 min after C2.
CONTROL: metric kube_daemonset_status_number_ready - `{namespace="security",daemonset="wazuh-agent"}` == 3 at T+15.

## 5. Rollback

5.1 **Stage B failure** (4.x never touched): `git revert --no-edit <B2 sha> && git push`. Flux
prunes the `wazuh-5` Kustomization objects. The 5.0 StatefulSet claims are not pruned by Flux;
delete them only after the storage-safety pre-flight (Longhorn class, so no CIFS risk):
`kubectl get pvc -n wazuh-5` then delete each, then the namespace. Confirm 4.x unaffected:
section 2.2 and 2.3 numbers unchanged.

5.2 **Stage C failure** (any of 4.3-4.7 FAIL): `git revert --no-edit <C1 sha> && git push`.
This restores 4.x replicas, the 4.14.11 agent image + 1515 enrollment, `service/wazuh-syslog-unifi`
and the 4.x route. The `wazuh-5` syslog Service still holds 192.168.55.27, so revert B2 in the SAME
push (`git revert --no-edit <C1 sha> <B2 sha> && git push`): Flux then prunes the whole `wazuh-5`
stack and LB-IPAM can hand the IP back to `service/wazuh-syslog-unifi`. Then 5.1's PVC cleanup.
Confirm the cluster is back:
- `kubectl get sts,deploy,ds -n security | grep -i wazuh` all n/n on 4.14.11,
- `kubectl get svc wazuh-syslog-unifi -n security` EXTERNAL-IP 192.168.55.27,
- section 2.3 query on `wazuh-alerts-*` with `timestamp >= revert time` shows all three nodes > 0
  at T+20. Agents re-enroll by node name (no agent PVC) so no identity step is needed.
- Events generated during the 5.0 period stay only in the 5.0 indexer (accepted loss of SIEM
  continuity for that interval; note it in the execution record).

5.3 **4.x claim lost or corrupted** (backup-restore path): restore the 2.4 backup of the affected
volume through Longhorn into a new volume, repoint per `docs/sops/longhorn.md` (dynamic claim:
recreate the PVC bound to a static PV of the restored volume with the StatefulSet's claim name),
then 5.2. The restore_proof in 2.5 is what makes this path known-good.

## 6. Interference notes

- **Never pair with a node roll or storage-layer change** (conflicts_with): the cutover's gates are
  per-node agent buckets and a first write to new Longhorn claims.
- **Falco**: the 4.3 Falco gate reads Falco's file output via the agent; a Falco chart change in the
  same window makes a 0 unattributable.
- **Authentik / Envoy**: listed in `shared`, not conflicts, unless the envoy-gateway or authentik
  plan is mid-flight (then 4.6 cannot be judged - envoy-gateway-1.10.1 is declared).
- **Sweep**: run Stage C before a sweep, not during one; the sweep's Wazuh-derived findings
  (F-2804f72b, F-16ccc9da, F-b8c563f5, F-91e289fa, F-e96edabf, and the 100404/100415/100417 plan
  findings) will re-baseline under 5.0 and need review afterwards - rule ids change.
- **Decommission is owed, not in this plan**: a `wazuh-4x-decommission` plan after >= 14 days soak
  removes the 4.x manifests, deletes the two 4.x claims (storage-safety pre-flight), and the
  `wazuh/` app dir. Until then the 4.x pins are a known phantom for coverage (add a row to
  `plans/README.md` "Known phantoms" when Stage C lands).
- **Reciprocal conflicts**: the five plans in `conflicts_with` do not yet list this plan; the
  reviewer/window agent should add the reciprocal entries.
