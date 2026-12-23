---
plan_id: wazuh-indexer-credential-rotation
component: wazuh-indexer
pr: null                              # credential rotation, no Renovate PR
kind: config
current: "manager (filebeat + indexer connector) and dashboard share one built-in indexer account; the indexer user list is not in git"
target: "a dedicated service account for manager and dashboard, new generated passwords for the accounts that stay, unused accounts removed, user list in git as a SOPS secret"
update_type: config
risk: medium                          # a wrong credential stops alert indexing; events stay in alerts.json on the manager PVC meanwhile
est_duration_min: 60                  # 10 pre-checks, 10 phase 1, 15 phase 2, 15 phase 3, 10 final gates
needs_reboot: false
touches:
  namespaces: [security]
  resources:
    - secret/wazuh-secret                 # INDEXER_*, DASHBOARD_PASSWORD, opensearch_dashboards.yml; new key ADMIN_PASSWORD
    - secret/wazuh-internal-users         # NEW
    - statefulset/wazuh-manager-master    # one restart (phase 2)
    - deployment/wazuh-dashboard          # one restart (phase 2)
    - statefulset/wazuh-indexer           # one restart (phase 3)
    - runbooks/security-check.py          # reads the username from the secret
    - runbooks/wazuh-retention-policy.sh  # reads the credential from the secret
  shared: [monitoring]                    # WazuhIndexer readiness alert may go pending during the phase 3 restart
depends_on: []
conflicts_with:
  - wazuh-5.0.0                       # replaces the same workloads
exclusive: false
security_ref: F-e23e715e              # detail stays in sweep_history
capability_change: false              # same data, same roles; only the credentials change
rollback_class: git-revert            # plus one securityadmin call with the backup from section 2.3
autonomy_override: human-gated        # secret rotation; the operator also checks the dashboard login
finding_refs:
  - F-e23e715e
review: null
status: draft
window: null                          # suggested: attended Saturday, or on demand; not on the Longhorn day
premises:
  - id: indexer-image
    why: "Tool paths and securityadmin flags were read from this image."
    run: kubectl get sts -n security wazuh-indexer -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: wazuh/wazuh-indexer:4.14.12
  - id: manager-reads-secret
    why: "Phase 2 relies on the manager taking its username from wazuh-secret at start."
    run: kubectl get sts -n security wazuh-manager-master -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="INDEXER_USERNAME")].valueFrom.secretKeyRef.name}'
    expect_exact: wazuh-secret
  - id: single-indexer
    why: "One node: the phase 3 restart is a short full indexer outage."
    run: kubectl get sts -n security wazuh-indexer -o jsonpath='{.spec.replicas}'
    expect_exact: "1"
sops_refs:
  - docs/sops/secret-rotation.md
  - docs/sops/wazuh-siem-recovery.md
  - docs/sops/vulnerability-disclosure.md
---

# Rotate the Wazuh indexer credentials without stopping log collection

Reason and private detail: `runbooks/policy-cli.py finding show F-e23e715e`.
Never copy that detail into this file, a commit message or a chat.

## 1. Approach

Old and new credentials are valid at the same time until every client has moved:

1. **Phase 1** adds a service account. Nothing uses it yet.
2. **Phase 2** moves the manager and the dashboard to it. The old credential still works.
3. **Phase 3** replaces the whole user list. Only now does the old credential stop working.

Safety net: the indexer accepts the client certificate `CN=admin`
(`wazuh-certs`, valid to 2036) for the security API and `securityadmin.sh`,
independent of every password. Checked live 2026-12-23: certificate 200, no
credential 401, and `securityadmin.sh -backup` returned the user list with its
hashes. A wrong password therefore cannot lock us out.

Verified facts that shape the steps:

- The manager writes `INDEXER_USERNAME`/`INDEXER_PASSWORD` into `filebeat.yml`
  and into its keystore only at container start, so it needs a restart.
- It does so with `sed` using `|` and single quotes: **passwords must be
  alphanumeric only**.
- The dashboard has the credential in `opensearch_dashboards.yml` inside
  `wazuh-secret`, mounted with `subPath`, so it needs a restart too.
- Neither workload has a Reloader annotation. The pod template must change in
  the same commit (annotation bump).
- The indexer reads `internal_users.yml` from disk only when its security index
  does not exist. Mounting a file changes nothing until `securityadmin.sh` runs.
  Without the mount, an indexer that ever starts on an empty volume would come
  back with the image's own user list.
- Flux substitutes variables in the decrypted Secret: every `$` of a bcrypt hash
  must be written `$$` (`docs/sops/secret-rotation.md`).
- `runbooks/security-check.py` has the username hard-coded and
  `runbooks/wazuh-retention-policy.sh` has the credential hard-coded. Both must
  change in phase 2, or the sweep loses its SIEM section.

## 2. Pre-checks

Work in a private directory. Never print a value and never pass one on a command
line; use stdin or a `0600` file.

```bash
umask 077; W=$(mktemp -d); cd /Volumes/MacOffload/code/cberg-home-nextgen
git pull --rebase --autostash
IDX="kubectl exec -i -n security wazuh-indexer-0 -c wazuh-indexer --"
CERT='-sk --cert /usr/share/wazuh-indexer/config/certs/admin.pem --key /usr/share/wazuh-indexer/config/certs/admin-key.pem'
```

**2.1 Healthy start.** Health `green`; three agents `Active`:

```bash
$IDX sh -c "curl $CERT https://localhost:9200/_cluster/health" | grep -c '"status":"green"'                      # 1
kubectl exec -n security wazuh-manager-master-0 -- /var/ossec/bin/agent_control -l | grep -cE 'k8s-nuc14-0[123].*, Active$'   # 3
```

**2.2 Alert baseline.** Alerts indexed in the last 60 minutes, must be > 100
(2026-12-23: about 1,000 to 1,300 per hour):

```bash
cnt() { $IDX sh -c "curl $CERT 'https://localhost:9200/wazuh-alerts-*/_count' -H 'Content-Type: application/json' -d '{\"query\":{\"range\":{\"@timestamp\":{\"gte\":\"now-$1\"}}}}'" | python3 -c 'import sys,json; print(json.load(sys.stdin)["count"])'; }
cnt 60m
```

**2.3 Backup of the user list** (contains hashes: stays in `$W`, never in git):

```bash
$IDX bash -c 'umask 077; export JAVA_HOME=/usr/share/wazuh-indexer/jdk; C=/usr/share/wazuh-indexer/config/certs; D=$(mktemp -d)
  bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/securityadmin.sh -backup $D -icl -nhnv -cacert $C/root-ca.pem -cert $C/admin.pem -key $C/admin-key.pem >&2
  cat $D/internal_users.yml; rm -rf $D' > $W/users-before.yml 2>$W/backup.log
grep -c 'hash:' $W/users-before.yml      # equals the number of accounts the next line prints
$IDX sh -c "curl $CERT https://localhost:9200/_plugins/_security/api/internalusers" | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))'
sops -d kubernetes/apps/security/wazuh/app/secret.sops.yaml > $W/secret-before.yaml
```

**2.4 New values.** Three passwords, 40 alphanumeric characters each, and their
bcrypt hashes from the indexer's own tool:

```bash
for n in svc admin dash; do LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 40 > $W/$n.pw
  { cat $W/$n.pw; echo; } | $IDX bash -c 'read -r P; export P JAVA_HOME=/usr/share/wazuh-indexer/jdk PATH=$PATH:/usr/share/wazuh-indexer/jdk/bin
    bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/hash.sh -env P 2>/dev/null | tail -1' > $W/$n.hash
  echo "$n $(wc -c < $W/$n.pw | tr -d ' ') $(cut -c1-7 $W/$n.hash)"; done      # each line: 40 $2y$12$
```

STOP if any pre-check differs.

## 3. Steps

### Phase 1: add the service account

```bash
python3 -c 'import json,sys; print(json.dumps({"hash":open(sys.argv[1]).read().strip(),"backend_roles":["admin"],"description":"Service account for Wazuh manager and dashboard"}))' $W/svc.hash \
 | $IDX sh -c "curl $CERT -X PUT https://localhost:9200/_plugins/_security/api/internalusers/wazuh-svc -H 'Content-Type: application/json' -d @-"
login() { { printf 'user = "%s:' "$1"; cat "$2"; printf '"\n'; } | $IDX curl -sk -K - -o /dev/null -w '%{http_code}\n' https://localhost:9200/_cluster/health; }
login wazuh-svc $W/svc.pw      # 200
login wazuh-svc $W/dash.pw     # 401 (control: a wrong password is refused)
```

STOP unless 200 and 401.

### Phase 2: move the clients (one commit)

1. `secret.sops.yaml`, edited with an `EDITOR` script so only changed values are
   re-encrypted: `INDEXER_USERNAME` = `wazuh-svc`, `INDEXER_PASSWORD` = svc, and in
   `opensearch_dashboards.yml` the two lines `opensearch.username` and
   `opensearch.password`. Leave `API_*` and `CLUSTER_KEY` alone.
2. Add `checksum/indexer-credential: "<date>"` to the pod template annotations of
   `wazuh-manager-statefulset.yaml` and `wazuh-dashboard-deployment.yaml`.
3. `runbooks/security-check.py`, class `WazuhPortForward`: decode
   `INDEXER_USERNAME` next to the password and use it in `query()`.
   `runbooks/wazuh-retention-policy.sh`: read both from `wazuh-secret`. Update the
   manual examples in `runbooks/security-check.md` and
   `kubernetes/apps/security/wazuh/app/dashboards/README.md`.
4. Commit with `git commit --only <paths>`, check `git show --stat HEAD`, push, wait
   for the `wazuh` Kustomization, then for both rollouts.

Gate 2, all required:

```bash
kubectl rollout status -n security sts/wazuh-manager-master --timeout=10m
kubectl rollout status -n security deploy/wazuh-dashboard --timeout=10m
kubectl exec -n security wazuh-manager-master-0 -- grep -c "username: 'wazuh-svc'" /etc/filebeat/filebeat.yml     # 1
kubectl exec -n security wazuh-manager-master-0 -- filebeat test output 2>&1 | grep -c 'talk to server... OK'      # 1
kubectl exec -n security deploy/wazuh-dashboard -- grep -c '^opensearch.username: wazuh-svc' /usr/share/wazuh-dashboard/config/opensearch_dashboards.yml   # 1
sleep 600; cnt 5m      # > 0
```

Also: agents 3/3 as in 2.1, `python3 runbooks/security-check.py` prints Wazuh data in
its SIEM section without a credential error, and the **operator logs in to the
dashboard through SSO** and sees current events.

Do not start phase 3 unless every item passes. Stopping here is safe.

### Phase 3: retire the old credential (one commit, then one command)

1. New `kubernetes/apps/security/wazuh/app/wazuh-internal-users.sops.yaml`, Secret
   `wazuh-internal-users`, `stringData` key `internal_users.yml`. Content: the
   `_meta` block (`type: internalusers`, `config_version: 2`) and exactly three
   accounts: `wazuh-svc` (as in phase 1), `admin` (`reserved: true`, backend role
   `admin`, new hash) and `kibanaserver` (`reserved: true`, new hash). **Every `$`
   written as `$$`.** Encrypt in place, add it to `kustomization.yaml`.
2. In `secret.sops.yaml`: new key `ADMIN_PASSWORD` (break-glass) and a new
   `DASHBOARD_PASSWORD`.
3. `wazuh-indexer-statefulset.yaml`: volume from that Secret, mounted with
   `subPath: internal_users.yml` at
   `/usr/share/wazuh-indexer/config/opensearch-security/internal_users.yml`,
   read-only; bump `checksum/indexer-config`.
4. Commit, push, wait for `kubectl rollout status -n security sts/wazuh-indexer --timeout=15m`
   and for health `green` (2.1). The indexer is down for a few minutes; filebeat
   retries and keeps its position.
5. Check the file in the pod **before** applying it:

```bash
$IDX sh -c 'F=/usr/share/wazuh-indexer/config/opensearch-security/internal_users.yml; grep -c "hash:" $F; grep -cE "hash: \"?\\\$2y\\\$12\\\$[./A-Za-z0-9]{53}\"?\$" $F'      # 3 and 3
```

6. Apply only the user list. **Never `-cd`** (it would push every file in the
   directory, including ones that are not from git):

```bash
$IDX bash -c 'export JAVA_HOME=/usr/share/wazuh-indexer/jdk; S=/usr/share/wazuh-indexer/config; C=$S/certs
  bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/securityadmin.sh -f $S/opensearch-security/internal_users.yml -t internalusers -icl -nhnv -cacert $C/root-ca.pem -cert $C/admin.pem -key $C/admin-key.pem' | tail -4
```

## 4. Verification

| # | Check | Pass |
|---|---|---|
| V1 | `login wazuh-svc $W/svc.pw`, `login admin $W/admin.pw`, `login kibanaserver $W/dash.pw` | 200, 200, 200 |
| V2 | Every credential listed in the private detail of F-e23e715e, through `login` | all 401 |
| V3 | Account names from the security API (as in 2.3) | exactly the three above |
| V4 | `cnt 5m`, ten minutes after phase 3 | > 0 |
| V5 | `cnt 60m`, one hour after phase 3 | at least half of the 2.2 baseline |
| V6 | Newest document in `wazuh-statistics-*` | younger than 20 minutes |
| V7 | `kubectl logs -n security wazuh-indexer-0 -c wazuh-indexer --since=15m \| grep -c 'Authentication finally failed'`, 20 minutes after V2 | 0; a hit names a client that was missed. V2 itself must have produced hits, otherwise this check is blind |
| V8 | Operator: dashboard SSO login and current events | works |
| V9 | `python3 runbooks/security-check.py`, SIEM section | data, no credential error |

Afterwards: `rm -rf $W`; close F-e23e715e; disable AR-024 with a reason; correct
`docs/sops/authentik.md` (step that runs `securityadmin.sh -cd`), and add the
mounted user list and the certificate route to `docs/sops/wazuh-siem-recovery.md`.

## 5. Rollback

| Where | Do |
|---|---|
| Phase 1 fails | `DELETE` the `wazuh-svc` account through the security API with the certificate |
| Gate 2 fails | `git revert` the phase 2 commit, push, bump both annotations. The old credential is still valid |
| Phase 3 fails before step 6 | `git revert` the phase 3 commit. The live user list was not changed |
| After step 6 | Restore the backup, then decide whether to revert the commits: |

```bash
$IDX bash -c 'umask 077; export JAVA_HOME=/usr/share/wazuh-indexer/jdk; C=/usr/share/wazuh-indexer/config/certs; F=$(mktemp); cat > $F
  bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/securityadmin.sh -f $F -t internalusers -icl -nhnv -cacert $C/root-ca.pem -cert $C/admin.pem -key $C/admin-key.pem | tail -4; rm -f $F' < $W/users-before.yml
```

The backup does not contain `wazuh-svc`. If phase 2 stays in place, repeat phase 1
right after the restore. Events collected meanwhile are in
`/var/ossec/logs/alerts/alerts.json` on the manager volume and are sent when
filebeat reconnects; if the SIEM stays silent, follow
`docs/sops/wazuh-siem-recovery.md` section 4.

## 6. Abort criteria

Stop and roll back the current phase if the indexer is not `green` within 15
minutes, if `cnt 5m` is 0 for 15 minutes, or if fewer than three agents are Active
ten minutes after the manager restart.
