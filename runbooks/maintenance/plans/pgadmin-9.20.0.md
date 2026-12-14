---
plan_id: pgadmin-9.20.0
component: pgadmin
pr: 720                               # Renovate "update dpage/pgadmin4 ( 9.19 -> 9.20 )", OPEN, MERGEABLE, Flate Render Gate +
                                      # both Flux Local Diff checks pass (gh pr checks 720, 2026-12-14). Diff = exactly one image line.
kind: image
current: "9.19"                       # MEASURED 2026-12-14: deploy/pgadmin image dpage/pgadmin4:9.19, pod pgadmin-5db8d97db6-frmq6 1/1,
                                      # restarts 0, imageID sha256:3591b3d02910dcd817dec6fcaa681c278ba6966945283dd0ea0042731c330c83
                                      # (= Docker Hub 9.19 digest). In-pod config.APP_VERSION 9.19, ConfigDB schema 53.
target: "9.20.0 (image tag dpage/pgadmin4:9.20, the tag PR 720 pins)"
                                      # Docker Hub 2026-12-14: 9.20 = 9.20.0 = latest = sha256:be5b963a2c81bef2aef121e88d0258842b9594f096d83eb95ab6b11f071e1077
                                      # (pushed 2026-12-10). Upstream tag REL-9_20, release date 2026-12-10. 9.21 is "Release date: TBD".
update_type: minor
risk: low                             # internal-only admin UI (envoy-internal), no dependents, 216 KB sqlite config DB on a 5Gi
                                      # longhorn-static RWO PVC. Three forward-only sqlite migrations, read in upstream code and
                                      # measured not to strand a 9.19 rollback (section 1.3). No release-note item applies to our config (1.2).
est_duration_min: 25                  # pre-checks + DB copy 5, merge+pull 2, reconcile+Recreate roll 4 (image pull ~1-2 min), verify 9, slack 5
needs_reboot: false
touches:
  namespaces: [databases]
  resources:                          # every object verified to EXIST live 2026-12-14
    - deployment/pgadmin              # git edit: containers[0].image 9.19 -> 9.20. strategy Recreate (spec AND live), so the old pod
                                      # releases the RWO volume before the new one starts. initContainer busybox:1.38.0 UNCHANGED.
    - pvc/pgadmin-data                # longhorn-static, PV/volumeHandle pgadmin-data; pgadmin4.db migrated 53 -> 56 on first boot
    - service/pgadmin                 # unchanged
    - httproute/pgadmin               # unchanged (envoy-internal, LAN-only)
    - secret/pgadmin                  # unchanged (read: OAuth2 + SERVER_MODE + MASTER_PASSWORD_REQUIRED)
    - kustomization/pgadmin           # Flux Kustomization in ns databases
    - "docker.io/dpage/pgadmin4"
  shared: []                          # DELIBERATE: restarts nothing shared. pgAdmin only opens client connections to Postgres servers
                                      # on demand. Authentik is READ by the login gate (4.5), Prometheus/kube-state-metrics by the
                                      # CONTROL gate -> both expressed in conflicts_with, not shared.
depends_on: []
conflicts_with:                       # checked 2026-12-14 against every non-terminal plan touching databases/monitoring/storage/auth/nodes
  - kube-prometheus-stack-94.7.1      # restarts Prometheus/kube-state-metrics, the instrument the CONTROL gate in section 4 reads
  - authentik-2026.11.0               # the 4.5 login gate is an OAuth2 round-trip through Authentik; a rolling IdP reads as a 9.20 regression
  - pgvector-fleet-1.0.0              # rolls postgresql.databases, the server the 4.5 connection smoke opens
  - longhorn-1.13.0                   # exclusive storage-engine move; the PVC must stay attached through the Recreate roll
  - longhorn-priority-class-critical  # exclusive, detaches every volume including pgadmin-data
  - talos-linux-1.14.6                # node roll (reboot) evicts the pod mid-gate
  - envoy-gateway-1.10.1              # gate 4.4 curls the route through envoy-internal; a same-night gateway roll reads as a pgAdmin failure
  - flux-fleet-0.65.0                 # 3.3 relies on the Flux webhook + pgadmin Kustomization reconcile
exclusive: false
security_ref: F-ca43d87e              # security-lane finding on the 9.19 tag, remediated by this bump; detail on the DB record only
capability_change: false              # FACT: rendered delta is one image tag. No new route, listener, permission, Secret, env var or
                                      # exposure. 9.20's new features (OAuth/Entra DB-server auth, OAuth2 role claim, Gunicorn header-limit
                                      # env) are all opt-in config we do not set; the role-claim setting defaults to None (config.py diff).
rollback_class: git-revert            # 9.19 boots against the migrated schema-56 DB (code path cited in 1.3); the pre-change DB copy
                                      # (3.1) and pgAdmin's own pgadmin4.db.prev.bak are the belt (5.2).
finding_refs: [F-bb540008]            # version-lane finding "pgadmin 9.19 -> 9.20.0 (minor)", open; closed after section 4 (step 4.7)
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "nightly:2026-12-15"   # 2026-12-14 final scheduler: nightly, AUTO-NIGHT low-risk pre-approved; spread one plan per night (window-scheduler dry-run would have packed 3 into 12-15)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-14"
premises:
  - id: live-image-is-9.19
    why: "`current:` claims 9.19. Any other tag means the bump already landed (or the plan is mis-based): verify per section 4 and retire, do not execute."
    run: kubectl get deploy pgadmin -n databases -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "dpage/pgadmin4:9.19"
  - id: git-pin-is-9.19-once
    why: "Step 3.2 (PR merge or the sed fallback) changes exactly ONE image line. Zero or two matches = the file moved; re-derive the edit."
    run: "git show HEAD:kubernetes/apps/databases/pgadmin/app/deployment.yaml | grep -c '^        image: dpage/pgadmin4:9[.]19$'"
    expect_exact: "1"
  - id: strategy-recreate
    why: "Single replica on an RWO Longhorn PVC: the roll is Multi-Attach-safe only because the LIVE Deployment uses Recreate."
    run: kubectl get deploy pgadmin -n databases -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: deployment-available
    why: "Never stack a bump on an already-unavailable app; a pre-existing failure would be misread as a 9.20 regression."
    run: kubectl get deploy pgadmin -n databases -o jsonpath='{.status.availableReplicas}'
    expect_exact: "1"
  - id: flux-ks-ready
    why: "The change lands via the pgadmin Kustomization; it must be Ready before the push."
    run: kubectl get kustomization pgadmin -n databases -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: volume-healthy
    why: "Recreate detaches and re-attaches pgadmin-data; start only from a healthy, attached volume."
    run: kubectl get volume pgadmin-data -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
---

# pgadmin 9.19 -> 9.20.0

## 1. Summary & why held

**What changes:** one line in `kubernetes/apps/databases/pgadmin/app/deployment.yaml`,
`image: dpage/pgadmin4:9.19` -> `image: dpage/pgadmin4:9.20`. That is exactly the diff of
Renovate PR #720 (`gh pr diff 720`, 2026-12-14). The busybox `fix-permissions`
initContainer stays `busybox:1.38.0` (it is listed in the coverage member only because it
lives in the same component; nothing is bumped there).

### 1.1 Why it was held

Coverage group `pgadmin-9.20.0`: *"G3 could not verify the release notes (unverified
(release notes unavailable))"*, with the earned-autonomy lane OFF (no `SWEEP_PG_DSN`).
That was a tooling miss, not a signal: pgAdmin publishes its notes as an RST file in the
repo, not as a GitHub release (`gh release list -R pgadmin-org/pgadmin4` is empty). The
notes exist and were read: `docs/en_US/release_notes_9_20.rst` at tag `REL-9_20`,
*"Release date: 2026-12-10 ... a number of bug fixes and new features since the release
of pgAdmin 4 v9.19."* So the hold is a **false positive in substance**; it remains a
minor bump carrying three forward-only config-DB migrations, which is why it gets an
assessed window rather than being waved through. Risk: low.

Tag: `9.20`, `9.20.0` and `latest` are the same digest
(`sha256:be5b963a...1077`, pushed 2026-12-10). PR #720 pins `9.20`, matching the
existing two-component convention (`9.19`, `9.18`); verification asserts the digest, so
a moved tag fails the gate (4.1).

### 1.2 Release-note items that could bite, measured against our config

Our config (read 2026-12-14 from `secret.sops.yaml` and the live config DB):
`SERVER_MODE=True`, `AUTHENTICATION_SOURCES` = the single source `oauth2` (Authentik),
`MASTER_PASSWORD_REQUIRED=True`, 2 users, 5 registered servers, 0 SSH tunnels,
0 shared servers, 0 password-exec commands, 4 with saved passwords, no TLS in the
container (plain HTTP behind envoy-internal).

| 9.20 item (quoted) | Applies? |
|---|---|
| #10965 *"Use a random key, created at each login, to encrypt the database passwords pgAdmin keeps for the session of OAuth2 and Kerberos users in server mode when `MASTER_PASSWORD_REQUIRED` is off ... anything encrypted under an old key is no longer decrypted, so pgAdmin prompts for the password again."* | **No** - we run with `MASTER_PASSWORD_REQUIRED=True`, so saved passwords are keyed by the master password, not the token. Worst case if wrong: a one-time password re-prompt in the UI (4.5 catches it; not data loss). |
| #10966 *"paramiko 5 with sshtunnel 0.5.1 or later. SSH tunnels can no longer use a DSA identity file."* | **No** - 0 servers use an SSH tunnel. |
| Dockerfile: `postgres:13-alpine` builder and `pg-13` binary path removed; `pg-19` added, default `pg` -> 19 | **No** - no PG13 server in the cluster (live images: 16, 19). Positive: 9.20 bundles PG 19 client tools; several of our servers now run postgres 19.0. |
| entrypoint: `--limit-request-fields` / `--limit-request-field_size` now passed only when the env var is set (else Gunicorn's own defaults) | **No** - we set neither; Gunicorn's defaults equal the old hard-coded 100 / 8190. |
| #8115 OAuth2 role claim (`OAUTH2_ROLE_CLAIM`, default `None`) | **No** - opt-in, not in our `OAUTH2_CONFIG`; roles stay as set in the UI. |
| #9228 / #10896 recovery link and email 2FA hidden when email is off | Cosmetic; login is OAuth2-only. |
| 9.21 (unreleased) TLS 1.3 minimum for outbound OAuth2 | Not this target. Flagged for whoever plans 9.21: Authentik's TLS policy must then be checked. |

The rest of 9.20 is UI features and bug fixes, plus a block of upstream server-mode
hardening fixes; assessed as beneficial, none needs a config change from us.

### 1.3 Config-DB migrations (forward-only) and why a 9.19 rollback still boots

`compare/REL-9_19...REL-9_20` adds three Alembic revisions on top of our live head
`server_passexec_name` (read from `alembic_version` in the live DB): `server_auth_method`
(adds `auth_method VARCHAR(32) NOT NULL DEFAULT 'password'` to `server`/`sharedserver`),
`sharedserver_drop_sslpassword` and `sharedserver_drop_owner_secrets` (delete copied owner
secrets from `sharedserver` rows - we have 0 such rows). All three `downgrade()` bodies are
`pass` ("pgAdmin only upgrades"). `SCHEMA_VERSION` goes 53 -> 56
(`web/pgadmin/model/__init__.py`).

Rollback safety, from 9.19's own startup code (`web/pgadmin/__init__.py` at `REL-9_19`,
~lines 536-562): migrations run only `if CURRENT_SCHEMA_VERSION > schema_version`; with a
DB at 56 and code at 53 that is false, so 9.19 only runs `check_db_tables()` (all its
tables still exist) and starts. The extra `auth_method` column is invisible to 9.19's
models and has a server default for inserts. So `git revert` alone is a working rollback;
the DB copy is a belt. Before migrating, pgAdmin itself copies the DB to
`/var/lib/pgadmin/pgadmin4.db.prev.bak` (same code path, still present at `REL-9_20`
line 578) - that file currently holds the 9.18->9.19 copy from 2026-10-31 and will be
overwritten with the pre-9.20 state.

### 1.4 Findings

`F-bb540008` (version lane) and `F-ca43d87e` (security lane, detail on the DB record only)
are open and closed by this bump (bookkeeping in 4.7).

## 2. Pre-checks

Run from the repo root on the Mac mini.

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py pgadmin-9.20.0 --require-premises`
   must PASS (live image 9.19, one git pin, strategy Recreate, 1 available, Kustomization
   Ready, volume healthy). A failed `live-image-is-9.19` with the live image already at
   `dpage/pgadmin4:9.20` = already applied: run section 4, then retire the plan.
2. PR still open, unchanged and green:
   `gh pr view 720 --json state,mergeable -q '.state+" "+.mergeable'` -> `OPEN MERGEABLE`;
   `gh pr diff 720 | grep -c '^[-+]        image: dpage/pgadmin4:9[.]'` -> `2`;
   `gh pr checks 720` -> every row `pass`. If the PR is closed/changed, use the 3.2 fallback.
3. Tag still points at the vetted digest:
   `curl -s https://hub.docker.com/v2/repositories/dpage/pgadmin4/tags/9.20 | python3 -c "import sys,json; print(json.load(sys.stdin)['digest'])"`
   -> `sha256:be5b963a2c81bef2aef121e88d0258842b9594f096d83eb95ab6b11f071e1077`.
   A different digest = upstream re-pushed / shipped a point release under `9.20`: stop
   and re-read the notes before going on.
4. Fresh Longhorn backup of the volume (nightly `storage/daily-backup-all-volumes`):
   `kubectl get backups.longhorn.io -n storage -o custom-columns=V:.status.volumeName,S:.status.state,T:.status.backupCreatedAt --no-headers | grep '^pgadmin-data ' | sort -k3 | tail -1`
   -> `Completed` and < 30 h old (2026-12-14 measurement: `2026-12-13T23:08:08Z`).
5. Baseline of the config DB (read-only open, saved for the 4.3 diff):
   ```bash
   kubectl exec -n databases deploy/pgadmin -c pgadmin -- /venv/bin/python3 -c "
   import sqlite3
   c=sqlite3.connect('file:/var/lib/pgadmin/pgadmin4.db?mode=ro',uri=True)
   print('schema',c.execute('select value from version where name=\"ConfigDB\"').fetchone()[0])
   print('alembic',c.execute('select version_num from alembic_version').fetchone()[0])
   print('users',c.execute('select count(*) from user').fetchone()[0])
   print('servers',c.execute('select count(*) from server').fetchone()[0])
   print('saved_pw',c.execute('select count(*) from server where save_password IN (1)').fetchone()[0])
   " | tee /tmp/pgadmin-9.20.0-before.txt
   ```
   Expected 2026-12-14: `schema 53`, `alembic server_passexec_name`, `users 2`, `servers 5`,
   `saved_pw 4`. Different counts are fine (operator may have added servers) - the
   baseline file is what 4.3 compares against; a schema other than 53 is not fine (stop).

## 3. Steps

### 3.1 Copy the config DB off-cluster (belt for 5.2)

```bash
mkdir -p /tmp/pgadmin-9.20.0-pre
POD=$(kubectl get pod -n databases -l app=pgadmin -o jsonpath='{.items[0].metadata.name}')
kubectl cp -c pgadmin "databases/$POD:/var/lib/pgadmin/pgadmin4.db" /tmp/pgadmin-9.20.0-pre/pgadmin4.db
ls -l /tmp/pgadmin-9.20.0-pre/pgadmin4.db          # must be non-zero (~216 KB)
python3 -c "import sqlite3; print(sqlite3.connect('/tmp/pgadmin-9.20.0-pre/pgadmin4.db').execute('select count(*) from server').fetchone()[0])"
```
The last line must print the same `servers` number as the 2.5 baseline. A copy that does
not open or counts 0 = no belt: stop.

### 3.2 Land the bump

Preferred (PR intact per 2.2):
```bash
gh pr merge 720 --squash
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
MERGE_SHA=$(gh pr view 720 --json mergeCommit -q '.mergeCommit.oid // ""')
test -n "$MERGE_SHA" && echo "MERGE_SHA=$MERGE_SHA" || echo "MERGE_SHA EMPTY - PR not merged, STOP"
git pull --rebase --autostash
```
`--autostash` is required: the shared worktree carries uncommitted plan edits, and a plain
`git pull --rebase` refuses (`error: cannot pull with rebase: You have unstaged changes`;
dry-tested on a scratch clone 2026-12-14, `--autostash` pulls and restores the dirty file).
The `test -n` guard was run against PR 720 while still OPEN (2026-12-14): `mergeCommit` is
null, `MERGE_SHA` empty, guard prints the STOP line - so a merge that did not happen cannot
leave 5.1 with an empty revert target.

Fallback (PR closed/changed) - dry-tested on a scratch copy with BSD sed 2026-12-14:
```bash
sed -i '' 's|^        image: dpage/pgadmin4:9\.19$|        image: dpage/pgadmin4:9.20|' \
  kubernetes/apps/databases/pgadmin/app/deployment.yaml
git diff kubernetes/apps/databases/pgadmin/app/deployment.yaml
#  -        image: dpage/pgadmin4:9.19
#  +        image: dpage/pgadmin4:9.20
git commit --only kubernetes/apps/databases/pgadmin/app/deployment.yaml \
  -m "feat(pgadmin): dpage/pgadmin4 9.19 -> 9.20 (plan pgadmin-9.20.0)"
git log -1 --format=%s        # must be YOUR subject (shared worktree) - amend before push if not
git show --stat HEAD          # exactly one file
git push
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)   # the 4.6 CONTROL gate keys on this
MERGE_SHA=$(git rev-parse HEAD)            # the commit 5.1 reverts
```

### 3.3 Let Flux roll it

The GitHub webhook reconciles the `pgadmin` Kustomization (interval 30m is the backstop;
no manual `flux reconcile` per the SOP unless the webhook has not fired after 5 min - then
`flux reconcile kustomization pgadmin -n databases --with-source` once). Recreate: the old
pod terminates, the volume detaches/re-attaches, the init container chowns, 9.20 starts and
migrates the DB on first boot (seconds for a 216 KB DB). Wait:
```bash
kubectl rollout status deploy/pgadmin -n databases --timeout=300s
```
Per `feedback_rollout_status_old_generation`: confirm it is the NEW generation (4.1), do not
trust this line alone.

## 4. Verification

### 4.1 New image, new digest, new generation
```bash
kubectl get deploy pgadmin -n databases -o jsonpath='{.spec.template.spec.containers[0].image} {.status.observedGeneration}/{.metadata.generation} {.status.availableReplicas}{"\n"}'
kubectl get pod -n databases -l app=pgadmin -o jsonpath='{range .items[*]}{.metadata.name} {.status.containerStatuses[0].imageID} {.status.containerStatuses[0].restartCount}{"\n"}{end}'
```
PASS: image `dpage/pgadmin4:9.20`, observedGeneration == generation, available `1`, exactly
one pod, imageID ends `be5b963a2c81bef2aef121e88d0258842b9594f096d83eb95ab6b11f071e1077`,
restartCount 0. Fails on: tag moved (different digest), crash-loop on migration
(restartCount > 0 / not available), old pod still serving (old imageID `3591b3d0...`).

### 4.2 The running code is 9.20
```bash
kubectl exec -n databases deploy/pgadmin -c pgadmin -- sh -c 'cd /pgadmin4 && /venv/bin/python3 -c "import config; print(config.APP_VERSION)"'
```
PASS: `9.20`. Measured pre-change: prints `9.19`, so this gate distinguishes the two.

### 4.3 CONTENTS ASSERTION - config DB migrated with nothing lost
CONTENTS ASSERTION: the config DB is at schema 56 / alembic head `sharedserver_drop_owner_secrets`
AND still holds the same users, registered servers and saved-password servers as before -
measured by re-running the 2.5 command into `/tmp/pgadmin-9.20.0-after.txt`, compared to
`/tmp/pgadmin-9.20.0-before.txt`:
```bash
diff /tmp/pgadmin-9.20.0-before.txt /tmp/pgadmin-9.20.0-after.txt
```
PASS: the diff shows ONLY the two lines `schema 53` -> `schema 56` and
`alembic server_passexec_name` -> `alembic sharedserver_drop_owner_secrets`; `users`,
`servers`, `saved_pw` identical. Fails on: migration not run (schema still 53), a migration
that errored half-way (alembic at an intermediate revision), a fresh/empty DB created
because the PVC was not mounted or the file unreadable (`servers 0`, `users` 1).

### 4.4 Served through the route, OAuth2 login page rendered
```bash
H=$(kubectl get httproute pgadmin -n databases -o jsonpath='{.spec.hostnames[0]}')
curl -s "https://$H/misc/ping"; echo
curl -s "https://$H/login" | grep -c '"authSources": \["oauth2"\]'
```
PASS: `PING`, then `1`. Measured pre-change on 9.19: `PING` / `1` (the login page embeds
`window.renderSecurityPage('login_user', {...})` with an `authSources` list holding only `"oauth2"`; the grep above matches its exact rendering). Fails on: route
or backend down (no `PING`), app falling back to internal auth or a broken login page
because the env-driven config was not applied (`0`).

### 4.5 Real login + a real server connection (attended; operator)
In a browser: open pgAdmin, "Login with Authentik", enter the master password when asked
(MASTER_PASSWORD_REQUIRED=True; this prompt is normal after every restart), expand
`postgresql.databases.svc.cluster.local` -> Databases. PASS: login succeeds, the server
expands WITHOUT a password prompt (its password is saved), the database list is non-empty.
Fails on: OAuth2 callback error (#10733/#10860 code paths changed), saved password not
decryptable (the #10965 risk, 1.2 - shows as a password prompt). In an unattended window
this gate is carried to the operator's next login and recorded as PENDING, not PASS;
4.1-4.4 + 4.6 are the automated floor.

### 4.6 Instrument gate (Prometheus / kube-state-metrics)
CONTROL: metric kube_deployment_status_replicas_available - `{namespace="databases",deployment="pgadmin"}` must read `1` at T+10 min after `MERGED_AT` (measured live 2026-12-14: series present, value 1).
CONTROL: metric kube_pod_container_status_restarts_total - `{namespace="databases",container="pgadmin"}` for the NEW pod must read `0` at T+10 min (measured live 2026-12-14: series present, value 0 on the 9.19 pod).
```bash
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=kube_deployment_status_replicas_available%7Bnamespace%3D%22databases%22%2Cdeployment%3D%22pgadmin%22%7D' \
 | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(r[0]['value'][1] if r else 'EMPTY')"
kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=kube_pod_container_status_restarts_total%7Bnamespace%3D%22databases%22%2Ccontainer%3D%22pgadmin%22%7D' \
 | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print([(x['metric']['pod'],x['value'][1]) for x in r] or 'EMPTY')"
```
PASS: `1`, and the new pod's restarts `0`. `EMPTY` is a FAIL of the instrument (the series
exists today), not a pass.

Any gate in 4.1-4.4 or 4.6 failing -> section 5.

### 4.7 Findings bookkeeping (only after 4.1-4.6 PASS)
Per the close-plan-findings rule, close the version-lane finding with the bump commit:
```bash
.venv/bin/python3 runbooks/policy-cli.py finding close F-bb540008 --commit "$MERGE_SHA" \
  --reason "pgadmin bumped to dpage/pgadmin4:9.20 by plan pgadmin-9.20.0; 4.1-4.6 PASS"
```
PASS: `closed F-bb540008 ...`, OR `F-bb540008 is already resolved (...) - nothing to do.`
(exit 1; the version producer auto-closes by absence once live is 9.20, so the sweep may
get there first). Anything else (`not found`, `resolves to ... via a recorded prior id`)
= do NOT pass `--follow-rename`; record it for the operator. The refusal path was exercised
2026-12-14 on an already-resolved pgadmin row: printed `already resolved ... nothing to do`,
exit 1, no write.

Do NOT close `F-ca43d87e` by hand. The next security sweep re-scans the 9.20 digest and
re-evaluates it; close it manually only if that scan confirms the fix and the row stayed
open.

## 5. Rollback

### 5.1 Revert the image (the rollback)
```bash
test -n "$MERGE_SHA" || echo "MERGE_SHA unset - recover it: git log --format='%H %s' -5 -- kubernetes/apps/databases/pgadmin/app/deployment.yaml"
git revert --no-edit "$MERGE_SHA"               # restores image: dpage/pgadmin4:9.19 (MERGE_SHA from 3.2)
git log -1 --format=%s                          # must be YOUR revert subject
git show --stat HEAD                            # only deployment.yaml
git push
kubectl rollout status deploy/pgadmin -n databases --timeout=300s
```
9.19 starts against the schema-56 DB (1.3). Confirm the cluster is back:
- 4.1 with image `dpage/pgadmin4:9.19`, imageID ending `3591b3d02910dcd817dec6fcaa681c278ba6966945283dd0ea0042731c330c83`, available `1`;
- 4.2 prints `9.19`;
- 4.4 prints `PING` / `1`;
- 2.5 command: `servers`/`users`/`saved_pw` equal to the before-file (schema stays 56; that is expected).

### 5.2 Only if 9.19 does NOT come up against the migrated DB (belt)
The config DB is app data on the PVC with no GitOps path (the CLAUDE.md in-pod exception
applies). With 9.19 running (or crash-looping) after 5.1:
```bash
POD=$(kubectl get pod -n databases -l app=pgadmin -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n databases "$POD" -c pgadmin -- cp /var/lib/pgadmin/pgadmin4.db /var/lib/pgadmin/pgadmin4.db.backup.$(date +%Y%m%d_%H%M%S)
kubectl cp -c pgadmin /tmp/pgadmin-9.20.0-pre/pgadmin4.db "databases/$POD:/var/lib/pgadmin/pgadmin4.db"
kubectl delete pod -n databases "$POD"          # Recreate brings up a fresh 9.19 pod on the restored file
```
(If the pod never stays up long enough to `kubectl cp`, pgAdmin's own
`/var/lib/pgadmin/pgadmin4.db.prev.bak` written by 9.20 before migrating is the same pre-9.20
state; last resort is a Longhorn restore of `pgadmin-data` from the 2.4 backup per
`docs/sops/longhorn.md`.) Confirm with 2.5: `schema 53`, `alembic server_passexec_name`,
counts equal to the before-file; then 4.4.

Nothing else is forward-only: no PV/volumeHandle change, no Secret change, no route change.

## 6. Interference notes

- Single-replica Deployment on an RWO Longhorn PVC: `strategy: Recreate` is set in git AND
  live (premise `strategy-recreate`), so no Multi-Attach risk; expect ~1-2 min of pgAdmin
  downtime. pgAdmin has no dependents (it is a client to the Postgres servers, nothing calls it).
- Nothing shared is restarted. `conflicts_with` covers the instruments the gates read:
  Prometheus (kube-prometheus-stack-94.7.1), Authentik (authentik-2026.11.0, 4.5),
  `postgresql.databases` (pgvector-fleet-1.0.0, 4.5), the route path 4.4 reads
  (envoy-gateway-1.10.1, envoy-internal), the delivery path 3.3 relies on (flux-fleet-0.65.0),
  and the volume/node movers (longhorn-1.13.0, longhorn-priority-class-critical,
  talos-linux-1.14.6).
- Not an HA-restarting plan (no voice-link gate).
- Best fit: a sat/sun attended window so 4.5 runs live. In the nightly window 4.1-4.4 + 4.6
  are a complete automated floor and 4.5 rolls to the operator's next login.
- Repo correction for the reporter: the G3 "release notes unavailable" hold for pgAdmin is
  structural - upstream publishes notes only as `docs/en_US/release_notes_<maj>_<min>.rst`
  (no GitHub releases). Every pgAdmin minor will be held the same way until G3 learns that path.
