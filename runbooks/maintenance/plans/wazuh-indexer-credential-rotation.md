---
plan_id: wazuh-indexer-credential-rotation
component: wazuh-indexer
pr: null                              # credential rotation, no Renovate PR
kind: config
current: "see security_ref"
target: "the manager uses a dedicated service account, new generated passwords, the indexer user list managed in git as a SOPS secret"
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
    - statefulset/wazuh-indexer           # one restart (phase 3)
    - deployment/wazuh-dashboard          # one restart (phase 3)
    - runbooks/security-check.py          # reads the username from the secret
  shared: [monitoring]                    # WazuhIndexer readiness alert may go pending during the phase 3 restart
depends_on: []
conflicts_with:
  - wazuh-5.0.0                       # replaces the same workloads
  - longhorn-priority-class-critical  # detaches the Wazuh volumes
  - longhorn-1.13.0                   # storage engine work under the same volumes
  - talos-linux-1.14.6                # node rolls restart the same pods
exclusive: false
security_ref: F-e23e715e              # detail stays in sweep_history
capability_change: false              # same data, same roles; only the credentials change
rollback_class: git-revert            # plus one securityadmin call with the backup from the end of phase 1
autonomy_override: human-gated        # secret rotation; the operator also checks the dashboard login
finding_refs:
  - F-e23e715e
review: ready-for-go@2026-12-23   # plan-reviewer, delta 2026-12-23: ready-for-go once the SIEM gate is replaced (done, tested)
status: vetted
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

Old and new credentials are valid at the same time until the manager has moved:

1. **Phase 1** adds a service account. Nothing uses it yet.
2. **Phase 2** moves the manager (filebeat and indexer connector) to it.
3. **Phase 3** replaces the whole user list and gives the dashboard its new
   password. The dashboard keeps its own limited account, `kibanaserver`.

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
- The dashboard takes its indexer login from its keystore, which the image builds at
  start. The keystore overrides `opensearch_dashboards.yml`, so do not use that file
  as a gate.
- Neither workload has a Reloader annotation. The pod template must change in
  the same commit (annotation bump).
- The indexer reads `internal_users.yml` from disk only when its security index
  does not exist. Mounting a file changes nothing until `securityadmin.sh` runs.
  The mount makes a rebuild on an empty volume use the list from git.
- Flux substitutes variables in the decrypted Secret: every `$` of a bcrypt hash
  must be written `$$` (`docs/sops/secret-rotation.md`).
- `runbooks/security-check.py` must read the username as well as the password from
  `wazuh-secret`. Change it in phase 2, or the sweep loses its SIEM section.

## 2. Pre-checks

Work in a private directory. Never print a value and never pass one on a command
line; use stdin or a `0600` file.

Shell state does not survive between agent tool calls: note the printed path and
`source <path>/env.sh` at the start of every call.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && git pull --rebase --autostash
umask 077; W=$(mktemp -d); echo "$W"
cat > $W/env.sh <<EOF
W=$W
cd /Volumes/MacOffload/code/cberg-home-nextgen
EOF
cat >> $W/env.sh <<'EOF'
CERT='-sk --cert /usr/share/wazuh-indexer/config/certs/admin.pem --key /usr/share/wazuh-indexer/config/certs/admin-key.pem'
idx() { kubectl exec -i -n security wazuh-indexer-0 -c wazuh-indexer -- "$@"; }
cnt() { idx sh -c "curl $CERT 'https://localhost:9200/wazuh-alerts-*/_count' -H 'Content-Type: application/json' -d '{\"query\":{\"range\":{\"@timestamp\":{\"gte\":\"now-$1\"}}}}'" </dev/null | python3 -c 'import sys,json; print(json.load(sys.stdin)["count"])'; }
login() { { printf 'user = "%s:' "$1"; cat "$2"; printf '"\n'; } | idx curl -sk -K - -o /dev/null -w '%{http_code}\n' https://localhost:9200/_cluster/health; }
backup() { idx bash -c 'umask 077; export JAVA_HOME=/usr/share/wazuh-indexer/jdk; C=/usr/share/wazuh-indexer/config/certs; D=$(mktemp -d)
  bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/securityadmin.sh -backup $D -icl -nhnv -cacert $C/root-ca.pem -cert $C/admin.pem -key $C/admin-key.pem >&2
  cat $D/internal_users.yml; rm -rf $D' </dev/null; }
clients() { kubectl get pods -A -o wide --no-headers | grep -E 'wazuh-(manager|dashboard)'
  idx sh -c 'cat /proc/net/tcp /proc/net/tcp6' </dev/null | python3 -c '
import sys,socket,struct
from collections import Counter
c=Counter()
for l in sys.stdin:
  f=l.split()
  if len(f)<4 or not f[1].endswith(":23F0") or f[3]!="01": continue
  c[socket.inet_ntoa(struct.pack("<I",int(f[2].split(":")[0][-8:],16)))]+=1
print(dict(c))'; }
siem() { _MISE_ACTIVATED=1 .venv/bin/python3 -c 'import runpy
m=runpy.run_path("runbooks/security-check.py")
with m["WazuhPortForward"]() as w: r=w.query({"size":0,"query":{"match_all":{}}})
print("data" if r and "hits" in r else "NO DATA")'; }
EOF
source $W/env.sh
```

**2.1 Healthy start.** Health `green`; three agents `Active`:

```bash
idx sh -c "curl $CERT https://localhost:9200/_cluster/health" | grep -c '"status":"green"'                      # 1
kubectl exec -n security wazuh-manager-master-0 -- /var/ossec/bin/agent_control -l | grep -cE 'k8s-nuc14-0[123].*, Active$'   # 3
```

**2.2 Alert baseline.** Alerts indexed in the last 60 minutes, must be > 100
(2026-12-23: about 1,000 to 1,300 per hour):

```bash
cnt 60m
```

**2.3 Backup of the user list** (contains hashes: stays in `$W`, never in git):

```bash
backup > $W/users-before.yml 2>$W/backup.log
grep -c 'hash:' $W/users-before.yml      # equals the number of accounts the next line prints
idx sh -c "curl $CERT https://localhost:9200/_plugins/_security/api/internalusers" | python3 -c 'import sys,json; print(len(json.load(sys.stdin)))'
sops -d kubernetes/apps/security/wazuh/app/secret.sops.yaml > $W/secret-before.yaml
```

**2.4 New values.** Three passwords, 40 alphanumeric characters each, and their
bcrypt hashes from the indexer's own tool:

```bash
for n in svc admin dash; do LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 40 > $W/$n.pw
  { cat $W/$n.pw; echo; } | idx bash -c 'read -r P; export P JAVA_HOME=/usr/share/wazuh-indexer/jdk PATH=$PATH:/usr/share/wazuh-indexer/jdk/bin
    bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/hash.sh -env P 2>/dev/null | tail -1' > $W/$n.hash
  echo "$n $(wc -c < $W/$n.pw | tr -d ' ') $(cut -c1-7 $W/$n.hash)"; done      # each line: 40 $2y$12$
```

**2.5 Clients of the indexer.** `clients` must show exactly the manager and the
dashboard pod IPs. Any other address is a client this plan does not know: STOP.
It is a snapshot, so run it three times, a minute apart.

STOP if any pre-check differs.

## 3. Steps

### Phase 1: add the service account

```bash
python3 -c 'import json,sys; print(json.dumps({"hash":open(sys.argv[1]).read().strip(),"backend_roles":["admin"],"description":"Service account for the Wazuh manager"}))' $W/svc.hash \
 | idx sh -c "curl $CERT -X PUT https://localhost:9200/_plugins/_security/api/internalusers/wazuh-svc -H 'Content-Type: application/json' -d @-"
login wazuh-svc $W/svc.pw      # 200
login wazuh-svc $W/dash.pw     # 401 (control: a wrong password is refused)
backup > $W/users-phase1.yml 2>>$W/backup.log; grep -c '^wazuh-svc:' $W/users-phase1.yml      # 1
```

STOP unless 200, 401 and 1. `users-phase1.yml` is the rollback file for phase 3.

### Phase 2: move the manager (one commit)

1. `secret.sops.yaml`, edited with an `EDITOR` script so only changed values are
   re-encrypted: `INDEXER_USERNAME` = `wazuh-svc`, `INDEXER_PASSWORD` = svc. Leave
   everything else alone.
2. Add `checksum/indexer-credential: "<date>"` to the pod template annotations of
   `wazuh-manager-statefulset.yaml`.
3. `runbooks/security-check.py`, class `WazuhPortForward`: decode
   `INDEXER_USERNAME` next to the password and use it in `query()`. Update the
   manual example in `runbooks/security-check.md`. The one in
   `kubernetes/apps/security/wazuh/app/dashboards/README.md` logs in to the dashboard
   as `admin`: point it at the key `ADMIN_PASSWORD` in phase 3.
4. Commit with `git commit --only <paths>`, check `git show --stat HEAD`, push. Wait
   until Kustomization `security/wazuh` reports the pushed commit as applied, then
   check the rollout. A rollout check before that passes on the old generation.

Gate 2, all required (run waits longer than 9 minutes in the background):

```bash
kubectl rollout status -n security sts/wazuh-manager-master --timeout=9m
kubectl exec -n security wazuh-manager-master-0 -- grep -c "username: 'wazuh-svc'" /etc/filebeat/filebeat.yml     # 1
kubectl exec -n security wazuh-manager-master-0 -- filebeat test output 2>&1 | grep -c 'talk to server... OK'      # 1
kubectl exec -n security wazuh-manager-master-0 -- grep 'IndexerConnector initialized successfully' /var/ossec/logs/ossec.log | tail -1   # time later than the manager restart
cnt 5m      # ten minutes after the restart: > 0
```

Also: agents 3/3 as in 2.1; and `siem` prints `data`. It uses the sweep's own query class
and writes no findings.

Do not start phase 3 unless every item passes and `clients` (2.5) still shows only
the two pods. Stopping here is safe.

### Phase 3: retire the old credential (one commit, then one command)

1. New `kubernetes/apps/security/wazuh/app/wazuh-internal-users.sops.yaml`, Secret
   `wazuh-internal-users`, `stringData` key `internal_users.yml`. Content: the
   `_meta` block (`type: internalusers`, `config_version: 2`) and exactly three
   accounts: `wazuh-svc` (as in phase 1), `admin` (`reserved: true`, backend role
   `admin`, new hash) and `kibanaserver` (`reserved: true`, new hash). **Every `$`
   written as `$$`.** Encrypt in place, add it to `kustomization.yaml`.
2. In `secret.sops.yaml`: new key `ADMIN_PASSWORD` (break-glass) and a new
   `DASHBOARD_PASSWORD`.
3. `wazuh-dashboard-deployment.yaml`: set the dashboard login through the two env
   entries below and add the pod template annotation `checksum/indexer-credential`. In `opensearch_dashboards.yml`
   (`wazuh-secret`) delete the lines `opensearch.username` and `opensearch.password`.
   The new dashboard pod cannot log in to the indexer before step 7, so expect a few
   minutes without the dashboard.

```yaml
- name: DASHBOARD_USERNAME
  valueFrom: {secretKeyRef: {name: wazuh-secret, key: DASHBOARD_USERNAME}}
- name: DASHBOARD_PASSWORD
  valueFrom: {secretKeyRef: {name: wazuh-secret, key: DASHBOARD_PASSWORD}}
```

4. `wazuh-indexer-statefulset.yaml`: volume from that Secret, mounted with
   `subPath: internal_users.yml` at
   `/usr/share/wazuh-indexer/config/opensearch-security/internal_users.yml`,
   read-only; bump `checksum/indexer-config`.
5. Commit, push, wait for the applied revision as in phase 2, then for
   `kubectl rollout status -n security sts/wazuh-indexer` (in the background, up to 15 minutes)
   and for health `green` (2.1). The indexer is down for a few minutes; filebeat
   retries and keeps its position.
6. Check the file in the pod **before** applying it:

```bash
idx sh -c 'F=/usr/share/wazuh-indexer/config/opensearch-security/internal_users.yml; grep -c "hash:" $F; grep -cE "hash: \"?\\\$2y\\\$12\\\$[./A-Za-z0-9]{53}\"?\$" $F'      # 3 and 3
```

7. Apply only the user list. **Never `-cd`** (it would push every file in the
   directory, including ones that are not from git):

```bash
idx bash -c 'export JAVA_HOME=/usr/share/wazuh-indexer/jdk; S=/usr/share/wazuh-indexer/config; C=$S/certs
  bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/securityadmin.sh -f $S/opensearch-security/internal_users.yml -t internalusers -icl -nhnv -cacert $C/root-ca.pem -cert $C/admin.pem -key $C/admin-key.pem' </dev/null > $W/apply.log 2>&1; grep -c 'Done with success' $W/apply.log      # 1, otherwise roll back
kubectl rollout status -n security deploy/wazuh-dashboard --timeout=9m      # Ready does not prove the login; V6 does
```

## 4. Verification

| # | Check | Pass |
|---|---|---|
| V1 | `login wazuh-svc $W/svc.pw`, `login admin $W/admin.pw`, `login kibanaserver $W/dash.pw` | 200, 200, 200 |
| V2 | The negative login list in the private detail of F-e23e715e, through `login` | all 401 |
| V3 | Account names from the security API (as in 2.3) | exactly the three above |
| V4 | `cnt 5m`, ten minutes after phase 3 | > 0 |
| V5 | `cnt 60m`, one hour after phase 3 | at least half of the 2.2 baseline |
| V6 | `idx sh -c "curl $CERT 'https://localhost:9200/wazuh-statistics-*/_search?size=1&sort=timestamp:desc&_source=timestamp'"`, 15 minutes after step 7. This is the proof that the dashboard logged in | newest timestamp is later than step 7 |
| V7 | `clients` (2.5), 20 minutes after step 7. Failed logins are not logged on this setup, so do not grep the log for them | only the manager and dashboard pods |
| V8 | Operator: dashboard SSO login and current events | works |
| V9 | `siem` | `data` |

Only after V5 has passed: `rm -rf $W`; close F-e23e715e; disable AR-024 with a reason; correct
`docs/sops/authentik.md` (step that runs `securityadmin.sh -cd`), and add the
mounted user list and the certificate route to `docs/sops/wazuh-siem-recovery.md`; add
`wazuh-internal-users` and the dashboard keystore note to `docs/sops/secret-rotation.md`.

## 5. Rollback

| Where | Do |
|---|---|
| Phase 1 fails | `DELETE` the `wazuh-svc` account through the security API with the certificate |
| Gate 2 fails | `git revert` the phase 2 commit, push, bump the manager annotation. The old credential is still valid |
| Phase 3 fails before step 7 | `git revert` the phase 3 commit. The live user list was not changed |
| After step 7 | Restore `users-phase1.yml` (below), check `login wazuh-svc $W/svc.pw` = 200, then `git revert` the phase 3 commit and push; indexer and dashboard restart once more. Use `users-before.yml` only if phase 2 is reverted too |

```bash
idx bash -c 'umask 077; export JAVA_HOME=/usr/share/wazuh-indexer/jdk; C=/usr/share/wazuh-indexer/config/certs; F=$(mktemp); cat > $F
  bash /usr/share/wazuh-indexer/plugins/opensearch-security/tools/securityadmin.sh -f $F -t internalusers -icl -nhnv -cacert $C/root-ca.pem -cert $C/admin.pem -key $C/admin-key.pem ; rm -f $F' < $W/users-phase1.yml > $W/restore.log 2>&1; grep -c 'Done with success' $W/restore.log      # 1
```

Events collected meanwhile are in
`/var/ossec/logs/alerts/alerts.json` on the manager volume and are sent when
filebeat reconnects; if the SIEM stays silent, follow
`docs/sops/wazuh-siem-recovery.md` section 4.

Do not run `runbooks/wazuh-retention-policy.sh` in this plan: it deletes old alert
indices and is a separate decision.

## 6. Abort criteria

Stop and roll back the current phase if the indexer is not `green` within 15
minutes, if `cnt 5m` is 0 for 15 minutes, or if fewer than three agents are Active
ten minutes after the manager restart.
