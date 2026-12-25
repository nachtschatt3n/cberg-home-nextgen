---
plan_id: vaultwarden-1.38.0
component: vaultwarden                # HelmRelease office/vaultwarden (bjw-s app-template 5.3.0), image vaultwarden/server
pr: 774                               # Renovate, one-line tag diff, OPEN + MERGEABLE, 3/3 checks SUCCESS (2026-12-23)
kind: image
current: "1.37.5"                     # live 2026-12-23: deploy image, /api/version and `/vaultwarden --version` (Web-Vault 2026.10.1)
target: "1.38.0"                      # GitHub release 2026-12-20T21:12Z, prerelease=false, newest; Docker Hub tag has amd64
update_type: minor
risk: medium                          # forward path is clean (13 migrations applied to an in-memory copy of OUR DB, all counts
                                      # equal, 1.3). Medium because the way back needs a DB restore on the credential store.
est_duration_min: 45                  # 10 pre-checks + restore proof, 5 merge + roll, 12 verification incl. operator login, 18 rollback reserve
needs_reboot: false
touches:
  namespaces: [office]
  resources:                          # all verified live 2026-12-23
    - helmrelease/vaultwarden         # the only edited object (image tag)
    - deployment/vaultwarden          # one pod roll, strategy Recreate
    - pvc/vaultwarden-data            # RWO longhorn-static; db.sqlite3 migrated IN PLACE, plus a VACUUM copy beside it
    - httproute/vaultwarden           # unchanged; 503 during the ~1 min Recreate gap
  shared:
    - monitoring                      # section 4 reads Prometheus
    - credentials                     # household password manager; clients cannot sync during the roll
depends_on: []
conflicts_with:
  - app-template-5.4.0                # edits the same HelmRelease (chart version) and rolls the same pod
  - helm-drift-detection              # adds a spec field to the same HelmRelease
  - flux-oci-chart-sources            # rewrites this HelmRelease's chart source block
  - etcd-timeouts-5000-500            # restarts etcd/apiserver under the DB migration and its rollback
exclusive: false
security_ref: F-8de4940d              # detail on the finding record only
capability_change: true               # V2 account encryption (default for NEW accounts), passkey login, Send controls, new web
                                      # vault, one changed policy default (1.2). A client compatibility floor comes with it.
rollback_class: backup-restore        # NOT git-revert: 1.37.5 cannot serve /api/sync on the migrated DB (1.4, reproduced)
backup_gate: "3.2: `/vaultwarden backup` (VACUUM INTO) of the live DB immediately before the merge, integrity ok, plus 2.5: a Longhorn
  backup of vaultwarden-data <= 26 h old (longhorn-backup-age.py exit 0). Either missing = NO-GO."
restore_proof: "3.3: the 3.2 copy is read back (integrity_check ok, 58 migrations, >=1 user, >=1 cipher); the live 1.37.5 binary boots a
  throwaway instance on a scratch copy (/alive 200, no error lines) while a garbage file fails the same test; and the copy it served has
  counts identical to the 3.3a baseline. Anything else = NO-GO."
finding_refs: [F-f5036c72]            # version row "vaultwarden: image vaultwarden/server 1.37.5 -> 1.38.0 (minor)"
                                      # (F-11bb688f is the separate chart leg, owned by app-template-5.4.0)
premises:
  - id: live-image-is-1.37.5
    why: "Rollback target and the 58-migration baseline both assume the serving pod is 1.37.5."
    run: kubectl get deploy vaultwarden -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "vaultwarden/server:1.37.5"
  - id: hr-ready-at-current-generation
    why: "No in-flight upgrade to stack on."
    run: kubectl get helmrelease vaultwarden -n office -o jsonpath='{.metadata.generation}={.status.observedGeneration}={.status.conditions[?(@.type=="Ready")].status}'
    expect_matches: '^(\d+)=\1=True$'
  - id: repo-pins-1.37.5-once
    why: "The seds in 3.4 and 5.B assume exactly one matching tag line."
    run: "grep -c '^              tag: \"1.37.5\"$' kubernetes/apps/office/vaultwarden/app/helmrelease.yaml"
    expect_exact: "1"
  - id: strategy-recreate
    why: "Two vaultwarden processes must never open the same SQLite file, and the PVC is RWO."
    run: kubectl get deploy vaultwarden -n office -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: no-env-touched-by-the-release
    why: >-
      DATABASE_URL would mean we are not on the SQLite file that 3.2 backs up. The others are settings whose
      meaning or default is new or changed in 1.38.0. None is set today.
    run: kubectl get deploy vaultwarden -n office -o jsonpath='{range .spec.template.spec.containers[0].env[*]}{.name}{"\n"}{end}' | grep -c -x -e DATABASE_URL -e DATA_FOLDER -e EXPERIMENTAL_CLIENT_FEATURE_FLAGS -e EXPERIMENTAL_CUSTOM_ROLES -e ENFORCE_SINGLE_ORG_WITH_RESET_PW_POLICY -e SSO_ENABLED -e ICON_REDIRECT_CODE
    expect_exact: "0"
  - id: pvc-bound-to-named-volume
    why: "5.B mounts this claim from a helper pod; 5.C restores this Longhorn volume by name."
    run: kubectl get pvc vaultwarden-data -n office -o jsonpath='{.status.phase}={.spec.volumeName}'
    expect_exact: "Bound=vaultwarden-data"
  - id: longhorn-backup-exists
    why: "Second line behind the VACUUM copy. Existence only; freshness is the 2.5 gate (python3 is refused here)."
    run: kubectl get backups.longhorn.io -n storage -l backup-volume=vaultwarden-data -o jsonpath='{.items[*].status.state}'
    expect_contains: Completed
status: vetted
review: ready-for-go@2026-12-24   # plan-reviewer: 3 gates + 5.C, all applied; 7/7 premises PASS. HUMAN-GATED
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-23"
needs_replan: "premise-fail: live-image-is-1.37.5: got 'vaultwarden/server:1.38.0', want exactly 'vaultwarden/server:1.37.5'; repo-pins-1.37.5-once: got '0', want exactly '1'"
needs_replan_since: "2026-12-25"
---

# vaultwarden: image 1.37.5 -> 1.38.0 (13 SQLite migrations; rollback needs a DB restore)

## 1) Summary & why held

`office/vaultwarden` is the household password manager: one Deployment (`Recreate`, 1 replica), SQLite at
`/data/db.sqlite3` on the RWO volume `vaultwarden-data`, exposed on `envoy-internal` only, with its own login.
PR #774 changes one line, the image tag.

**Two things differ from the 1.37.4 and 1.37.5 plans. Do not reuse their assumptions.**

1. **The vault is populated now.** The operator's 2026-10-23 statement ("intentionally empty until the Bitwarden
   migration") no longer holds. A counts-only read on 2026-12-23 found a populated vault;
   the DB file was last written 2026-11-12. An empty `ciphers` table is a STOP signal again.
2. **`git revert` is not a rollback.** See 1.4.

**Why held:** gate G3, breaking-change signal in the release notes.

### 1.1 The upgrade notes, quoted, and what they mean here

| Upstream note | Here |
|---|---|
| "This update is required for clients 2026.12.0+." | Staying on 1.37.5 is what breaks clients: apps auto-update, so waiting has a cost. |
| "Accounts created with 1.38.0 and accounts upgraded to V2 encryption can't be used with clients older than 2026.10.1." | The existing account is V1 and the upgrade does not convert it (1.3). It keeps working with old clients until a client upgrades it. Any NEW account is V2 from its first minute. |
| "`ENFORCE_SINGLE_ORG_WITH_RESET_PW_POLICY` now defaults to `true`" | No effect today: 0 rows in `org_policies`, env not set. |
| "the bundled web vault is now v2026.11.5" | Served by us, meets the 2026.10.1 floor. |

### 1.2 Capability change

New: V2 account encryption, login with passkey, My Items, Sends to specific people, Send controls policy. Off by
default: SSO trusted devices, Custom roles. No setting we use is removed.

### 1.3 Database migration (forward)

Source: `migrations/sqlite/` at tags 1.37.5 (58 migrations) and 1.38.0 (71). The 13 new ones run automatically at
first start:

- nullable or constant-default columns on `users`, `devices`, `collections`, `organizations`, `users_organizations`, `event`;
- new tables `user_signature_key_pairs`, `webauthn_credentials`, `sends_otp`;
- `sends` is **rebuilt**: `organization_uuid` is dropped, `auth_type` is added as NOT NULL without a default;
- `UPDATE users SET key_id = NULL`. Per the upstream comment, clients record it again.

No migration re-encrypts vault data or converts an account to V2. V2 conversion is started by a client later
("clients will upgrade existing accounts in the future").

**Rehearsed 2026-12-23 on our data:** the live DB was streamed into an in-memory SQLite on the Mac (nothing written to
disk, only counts printed) and the 13 upstream `up.sql` files were applied. All 13 applied; the counts of 12 tables
were unchanged; `integrity_check` = ok; 0 foreign-key violations. This ran the SQL, not the 1.38.0 binary.

### 1.4 Why the rollback is a restore

- 1.37.5 `GET /api/sync` (`src/api/core/ciphers.rs`) calls `Send::find_by_user`, which selects every column of its own
  `sends` schema including `organization_uuid`, and ends in `.expect("Error loading sends")`.
- Reproduced with the upstream SQL: after the 13 migrations that select fails with `no such column: organization_uuid`.
  It fails with zero Sends too, because it is a missing column and not a missing row.
- So 1.37.5 on the migrated DB boots, `/alive` returns 200, the pod is Ready, and **every client sync fails**.
- diesel only ignores migrations it does not know; it does not run `down.sql`, and the image ships no tool that does.

**The Helm trap:** the HelmRelease has `upgrade.remediation.retries: 3`. If the 1.38.0 pod migrates the DB and then
fails readiness, Helm may put 1.37.5 back by itself, which is exactly the broken state above with green probes. If
4.1 shows 1.37.5 after the merge, go to 5.B.

**Point of no return:** restoring the 3.2 copy discards everything written after it. That is minutes of edits inside
the window. It grows with every day of use, and it becomes a real loss once an account is V2 or a new account exists.

### 1.5 State backup and restore proof

| Layer | Covers | Proven? |
|---|---|---|
| VACUUM copy on the PVC (3.2) | the whole DB, taken minutes before the merge | Yes, in the window by 3.3, before anything changes |
| Nightly Longhorn backup | DB, `rsa_key.pem`, attachments; survives loss of the PVC | Freshness only (4.0 h old on 2026-12-23). No restore drill of THIS volume is on record: `backup-restore-proof.py` boots postgres only. The manual drill in `docs/sops/backup.md` "Longhorn Restore Proof for a SQLite App" fits, and needs the operator's yes for the named scratch objects |

The upgrade does not touch `rsa_key.pem`, so the VACUUM copy is sufficient for 5.B.

## 2) Pre-checks

Any FAIL here or in 3.1-3.3 = stop. Nothing has changed yet at that point.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
W=/tmp/vw-1380; mkdir -p "$W"; chmod 700 "$W"

# 2.1 premises
.venv/bin/python3 runbooks/plan-premises.py vaultwarden-1.38.0 --require-premises

# 2.2 target tag still published for amd64
T=$(curl -s 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:vaultwarden/server:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -s -H "Authorization: Bearer $T" -H 'Accept: application/vnd.oci.image.index.v1+json' https://registry-1.docker.io/v2/vaultwarden/server/manifests/1.38.0 \
  | python3 -c "import sys,json; print('TAG_OK' if any(m['platform']['architecture']=='amd64' for m in json.load(sys.stdin).get('manifests',[])) else 'TAG_MISSING')"
# PASS: TAG_OK

# 2.3 PR is still the one-line diff, and green
gh pr diff 774 | grep -c '^[-+] *tag: "1.3[78].[05]"$'     # PASS: 2
gh pr checks 774                                            # PASS: every row "pass"

# 2.4 pod, and no admin-panel overrides
kubectl -n office get pods -l app.kubernetes.io/name=vaultwarden \
  -o 'custom-columns=N:.metadata.name,READY:.status.containerStatuses[0].ready,RESTARTS:.status.containerStatuses[0].restartCount' | tee "$W/pod-before"
# PASS: exactly one pod, READY true
kubectl -n office exec deploy/vaultwarden -- sh -c 'test -e /data/config.json && echo CONFIG_JSON_PRESENT || echo no-config-json'
# PASS: no-config-json. If present, check it for the settings named in the premise no-env-touched-by-the-release first.

# 2.5 Longhorn backup freshness (second line)
.venv/bin/python3 runbooks/longhorn-backup-age.py vaultwarden-data --max-hours 26 | tee "$W/longhorn-backup"
# PASS: "... FRESH ... backup=<name>"
```

**2.6 Operator questions (part of the GO):**

- Every client in use is version 2026.10.1 or newer, or will be updated. Older ones keep working only while the account stays V1.
- Nobody creates an account, rotates the account key or accepts an encryption-upgrade prompt until the soak (4.7) is over.
- Run the Longhorn SQLite restore drill (1.5) for `vaultwarden-data`, or the operator explicitly accepts in the GO that 5.C is unproven.
- The original Bitwarden account or its export still exists as an independent copy (recommended, not a gate).

## 3) Steps

### 3.1 Announce
Tell the household that sync pauses for a few minutes. Clients keep their offline copy; ask them not to edit entries.

### 3.2 Restore point: VACUUM copy on the PVC

```bash
cat > "$W/count.py" <<'PY'
# Reads a SQLite file on stdin into memory. Prints counts only; never row contents; writes nothing to disk.
import sys, sqlite3
b = bytearray(sys.stdin.buffer.read())
b[18:20] = b"\x01\x01"            # in-memory copy only: clear the WAL flag so deserialize accepts it
c = sqlite3.connect(":memory:"); c.deserialize(bytes(b))
one = lambda q: c.execute(q).fetchone()[0]
print("integrity", one("pragma integrity_check"))
for t in ("users ciphers folders attachments collections ciphers_collections organizations "
          "users_organizations twofactor sends").split():
    print(t, one(f'select count(*) from "{t}"'))
print("#migrations", one("select count(*) from __diesel_schema_migrations"),
      one("select max(version) from __diesel_schema_migrations"))
cols = [r[1] for r in c.execute("pragma table_info(users)")]
print("#v2_accounts", one("select count(*) from users where security_version is not null")
      if "security_version" in cols else "n/a")
PY

POD=$(kubectl -n office get pod -l app.kubernetes.io/name=vaultwarden -o jsonpath='{.items[0].metadata.name}')
kubectl -n office exec "$POD" -- /vaultwarden backup | tee "$W/backup-pre.out"
# PASS: Backup to '/data/db_<UTC>.sqlite3' was successful     FAIL prints "Backup failed."
PRE=$(sed -n "s/^Backup to '\(.*\)' was successful$/\1/p" "$W/backup-pre.out"); echo "$PRE" | tee "$W/pre-path"
# PASS: a /data/db_*.sqlite3 path. Empty = STOP.
```

### 3.3 Restore proof (before the merge)

```bash
# a) the copy reads back and holds the real vault
kubectl -n office exec "$POD" -- cat "$PRE" | python3 -I "$W/count.py" | tee "$W/counts-before"
# PASS: integrity ok; users >= 1; ciphers >= 1; "#migrations 58 20261007120000"; "#v2_accounts n/a"
# ciphers 0 = wrong file or lost vault: STOP. 71 migrations = 1.38.0 already ran: STOP.

# b) 1.37.5 boots on a scratch copy; the same test on a garbage file must fail (negative control)
kubectl -n office exec "$POD" -- sh -c '
  run() {
    D=/tmp/vw-restoretest; rm -rf $D; mkdir -m 700 $D
    cp "$2" $D/db.sqlite3 && cmp "$2" $D/db.sqlite3 || { echo "$1 COPY_FAILED"; return 1; }
    DATA_FOLDER=$D I_REALLY_WANT_VOLATILE_STORAGE=true JOB_POLL_INTERVAL_MS=0 WEB_VAULT_ENABLED=false \
      ROCKET_ADDRESS=127.0.0.1 ROCKET_PORT=18080 timeout 25 /vaultwarden > $D/log 2>&1 &
    sleep 10
    echo "$1 alive $(curl -s -o /dev/null -w "%{http_code}" -m 5 http://127.0.0.1:18080/alive)"
    wait
    echo "$1 badlines $(grep -i -c -E "panic|error running migrations|error loading|no such (column|table)" $D/log)"
  }
  run good "$1" && cp /tmp/vw-restoretest/db.sqlite3 /tmp/vw-good.sqlite3
  head -c 8192 /dev/urandom > /tmp/vw-bad; run bad /tmp/vw-bad
  rm -rf /tmp/vw-restoretest /tmp/vw-bad' sh "$PRE"
# PASS, all four: "good alive 200", "good badlines 0", "bad alive 000", "bad badlines" >= 1.
# "bad badlines 0" = the pattern (also used in 4.3) cannot match: STOP and fix the test.

# c) the DB that 1.37.5 just served still holds the real vault
kubectl -n office exec "$POD" -- cat /tmp/vw-good.sqlite3 | python3 -I "$W/count.py" | diff "$W/counts-before" - && echo SERVED_COPY_SAME
kubectl -n office exec "$POD" -- rm -f /tmp/vw-good.sqlite3
# PASS: SERVED_COPY_SAME
```

`/alive` takes a DB connection (`src/api/web.rs`, `fn alive(_conn: DbConn)`), so 200 means 1.37.5 opened the copy.
Step b was derived from the 1.37.5 source and **not** executed during planning, which is read-only. If it fails for a
reason unrelated to the DB (port, `timeout` missing), stop and fix the test; do not skip it.

### 3.4 GitOps change

```bash
gh pr merge 774 --squash && git pull --ff-only
```

Fallback if the PR is gone (sed tested on a scratch copy; the diff is exactly `tag: "1.37.5"` -> `tag: "1.38.0"`):

```bash
F=kubernetes/apps/office/vaultwarden/app/helmrelease.yaml
sed -i '' 's/^\([[:space:]]*tag: \)"1\.37\.5"$/\1"1.38.0"/' "$F"; git diff --stat -- "$F"     # 1 file, +1 -1
git commit --only "$F" -m 'fix(vaultwarden): 1.37.5 -> 1.38.0 (plan vaultwarden-1.38.0)'
git log -1 --format=%s; git show --stat HEAD     # your subject, one file
git push
```

Both paths: record the commit, and prove it is the bump:

```bash
F=kubernetes/apps/office/vaultwarden/app/helmrelease.yaml
git log -1 --format='%H %s' -- "$F" | tee "$W/merge-sha"
git show "$(cut -d' ' -f1 "$W/merge-sha")" -- "$F" | grep -c '^+ *tag: "1.38.0"$'
# PASS: 1. On 0, fix the pull first; 5.A must not use this file.
```

The webhook reconciles. Watch `kubectl -n office get helmrelease vaultwarden -w` until Ready at the new revision.

## 4) Verification

```bash
# 4.1 one NEW pod on the target
kubectl -n office get pods -l app.kubernetes.io/name=vaultwarden \
  -o 'custom-columns=N:.metadata.name,IMG:.spec.containers[0].image,READY:.status.containerStatuses[0].ready,RESTARTS:.status.containerStatuses[0].restartCount'
# PASS: one pod, name differs from 2.4, vaultwarden/server:1.38.0, true, 0
# FAIL: 1.37.5 after the HR settled = Helm rolled back onto a possibly migrated DB -> 5.B

# 4.2 the server behind DNS, Envoy and the route reports the target
H=$(kubectl -n office get httproute vaultwarden -o jsonpath='{.spec.hostnames[0]}')
curl -s -m 10 "https://$H/api/version"; echo                                   # PASS: "1.38.0"

# 4.3 startup log, with a positive control so an empty log cannot pass
kubectl -n office logs deploy/vaultwarden > "$W/log"
grep -c 'Version 1.38.0' "$W/log"                                              # PASS: 1
grep -i -E 'panic|error running migrations|error loading|no such (column|table)' "$W/log" || echo NO_ERRORS   # PASS: NO_ERRORS
# Do not widen this to "error|failed": any unauthenticated request logs both words (seen 2026-12-23). Rerun after 4.5.

# 4.4 vault contents survived, and the migration ran on THIS database
POD=$(kubectl -n office get pod -l app.kubernetes.io/name=vaultwarden -o jsonpath='{.items[0].metadata.name}')
kubectl -n office exec "$POD" -- /vaultwarden backup | tee "$W/backup-post.out"
POST=$(sed -n "s/^Backup to '\(.*\)' was successful$/\1/p" "$W/backup-post.out")
kubectl -n office exec "$POD" -- cat "$POST" | python3 -I "$W/count.py" | tee "$W/counts-after"
diff <(grep -v '^#' "$W/counts-before") <(grep -v '^#' "$W/counts-after") && echo COUNTS_SAME   # PASS: COUNTS_SAME
grep '^#' "$W/counts-after"      # PASS: "#migrations 71 20261208120000" and "#v2_accounts 0"
```

CONTENTS ASSERTION: every user, cipher, collection link and organization row present before the upgrade is present after
it, measured by 4.4 against the 3.3a baseline taken from the same DB. A fresh or wrong DB prints 0 rows and `diff` shows
them. `#migrations 58` means the new binary is not using this file.

**4.5 Operator login (BLOCKING; the counts cannot prove that clients can still decrypt).** In a private browser window
log in with 2FA, open one personal item and one organization item, and confirm both decrypt. On a phone or in the
browser extension, force a sync and confirm the "last sync" time moves. This exercises `/api/sync`, the route that
breaks in the bad state of 1.4. If the client offers an encryption upgrade, decline it. Do not create a test account:
it would be a V2 account in the live vault.

**4.6 Controls**

CONTROL: metric probe_success — `min_over_time(probe_success{probe_component="vaultwarden"}[5m])`, read 6+ min after the roll, = 1 (1 series, value 1 on 2026-12-23). An empty result is a FAIL.
CONTROL: metric kube_deployment_status_replicas_available — for `namespace="office",deployment="vaultwarden"` = 1.
CONTROL: alertname VaultwardenHttpProbeFailing — not firing 10 min after the roll.
CONTROL: alertname VaultwardenHttpProbeAbsent — not firing.

These four stay green in the bad state of 1.4. They never replace 4.5.

**4.7 Soak and cleanup.** Next morning: rerun 4.2 and the controls, and confirm that a Longhorn backup newer than the
upgrade exists (`longhorn-backup-age.py vaultwarden-data --max-hours 26`). Then lift the 2.6 restrictions; from that
moment 5.B costs real data. Remove `$W` (it holds counts and paths, no vault data). Keep the 3.2 copy on the PVC for
14 days.

## 5) Rollback

| Situation | Path |
|---|---|
| The 1.38.0 container never started (ImagePullBackOff, ContainerCreating) | 5.A |
| It started at least once, whatever happened next, including a Helm auto-rollback | **5.B** |
| The PVC or volume itself is unusable | 5.C |
| Healthy, but one feature annoys | none; stay on 1.38.0 and fix forward |

Clients keep their offline copy in every case.

### 5.A Never started: git revert

```bash
git revert --no-edit "$(cut -d' ' -f1 "$W/merge-sha")"
git log -1 --format=%s; git show --stat HEAD; git push
```
Confirm: 4.2 prints `"1.37.5"`; rerun the 4.4 block: COUNTS_SAME and `#migrations 58 ...`. If it shows more than 58, go to 5.B.

### 5.B Migrated: stop, restore the 3.2 copy, start 1.37.5

Loses every write since 3.2. If `#v2_accounts` is above 0, or an account was created since, ask the operator first.
Step 2 is a direct cluster action: SQLite file contents have no GitOps path. The GO for this plan must cover it.

1. Old tag and zero replicas in one commit, so 1.37.5 never runs on the migrated file:
   ```bash
   F=kubernetes/apps/office/vaultwarden/app/helmrelease.yaml
   sed -i '' 's/^\([[:space:]]*tag: \)"1\.38\.0"$/\1"1.37.5"/' "$F"
   sed -i '' 's/^          reloader.stakater.com\/auto: "true"$/&\n        replicas: 0/' "$F"
   git diff -- "$F"      # exactly: the tag line, and "        replicas: 0" under controllers.main
   git commit --only "$F" -m 'revert(vaultwarden): 1.38.0 -> 1.37.5, scale 0 for DB restore'
   git log -1 --format=%s; git show --stat HEAD; git push
   kubectl -n office wait --for=delete pod -l app.kubernetes.io/name=vaultwarden --timeout=300s
   kubectl -n office get helmrelease vaultwarden -o jsonpath='{.metadata.generation}={.status.observedGeneration}={.status.conditions[?(@.type=="Ready")].status}{"\n"}'
   # must be: N=N=True (same number twice)
   kubectl -n office get deploy vaultwarden -o jsonpath='{.spec.replicas}={.status.replicas}{"\n"}'     # must be: 0=   (1=1 while running)
   kubectl -n office get pods -l app.kubernetes.io/name=vaultwarden     # must be: No resources found
   # All three must hold together. No pod while spec.replicas is 1 is only the Recreate gap: wait and repeat. Do NOT start step 2.
   ```
   Both seds were tested on macOS, and `helm template` of app-template 5.3.0 renders `replicas: 0`. If Helm
   auto-rolled back, the tag is still 1.38.0 in git, so the same commands apply.
2. Swap the file from a helper pod (uid 1000, as the app). The damaged DB is moved aside, not deleted:
   ```bash
   PRE=$(cat "$W/pre-path"); test -n "$PRE" || echo STOP
   kubectl -n office run vw-restore --image=vaultwarden/server:1.37.5 --restart=Never --overrides='{"spec":{"securityContext":{"runAsUser":1000,"runAsGroup":1000,"runAsNonRoot":true,"fsGroup":1000,"fsGroupChangePolicy":"OnRootMismatch"},"containers":[{"name":"vw-restore","image":"vaultwarden/server:1.37.5","command":["sleep","3600"],"volumeMounts":[{"name":"d","mountPath":"/data"}]}],"volumes":[{"name":"d","persistentVolumeClaim":{"claimName":"vaultwarden-data"}}]}}'
   kubectl -n office wait pod/vw-restore --for=condition=Ready --timeout=180s
   kubectl -n office exec vw-restore -- sh -ec '
     test -s "$1"; B=/data/broken-$(date -u +%Y%m%d_%H%M%S); mkdir "$B"
     for f in db.sqlite3 db.sqlite3-wal db.sqlite3-shm; do if [ -e "/data/$f" ]; then mv "/data/$f" "$B/"; fi; done
     cp -p "$1" /data/db.sqlite3; cmp "$1" /data/db.sqlite3; echo SWAPPED' sh "$PRE"
   # PASS: SWAPPED. Leaving the old -wal beside the restored file would corrupt it, hence the move of all three.
   kubectl -n office exec vw-restore -- cat /data/db.sqlite3 | python3 -I "$W/count.py" | diff "$W/counts-before" - && echo RESTORED_OK
   kubectl -n office delete pod vw-restore
   ```
   Go on only with RESTORED_OK.
3. Start it: delete the `replicas: 0` line, `git commit --only "$F"`, check the subject and `git show --stat HEAD`, push.
4. Confirm: 4.1 shows 1.37.5 Ready; 4.2 prints `"1.37.5"`; the 4.4 block gives COUNTS_SAME and `#migrations 58`; **the
   operator repeats 4.5**. Clients that synced with 1.38.0 may have to log out and in again.
5. Add a hold for 1.38.0 in `runbooks/auto-update-policy.yaml`, otherwise Renovate offers the same bump again.

### 5.C Volume unusable: Longhorn restore

Operator decision, because this path is not drilled for this volume. Scale to 0 on 1.37.5 first (5.B step 1), because the backup
named in `$W/longhorn-backup` predates the upgrade. The restored volume must be named exactly `vaultwarden-data` (the PV's
`volumeHandle` is immutable), so the existing volume must be removed first. That is destructive and needs its own operator yes.

`runbooks/longhorn-bulk-restore.py --only vaultwarden-data` (dry-run by default) always takes the NEWEST Completed backup. Use it only
while `longhorn-backup-age.py vaultwarden-data --max-hours 26` still prints the backup name in `$W/longhorn-backup`. Once a newer
backup exists, restore the named one by hand in the Longhorn UI (`docs/sops/longhorn.md`, "Restore a Volume from Backup").

Before starting 1.37.5, read the restored DB with the helper pod and `count.py` as in 5.B step 2. It must show `#migrations 58`.
If it shows 71, do NOT start 1.37.5 on it: either restore the older backup, or run 1.38.0. Then 5.B steps 3 to 5.

## 6) Interference notes

- **HUMAN-GATED, attended.** `capability_change: true`, and 4.5 needs the operator's credentials. Not for the nightly.
- **Suggested slot:** on-demand `now:<date>` with the operator present throughout. `sat-attended:2026-12-26` and
  `sun-attended:2026-12-27` are held by exclusive plans. Start by 22:00 Europe/Berlin at the latest, so that a rollback also ends before
  the 22:00 UTC Longhorn jobs. Do not overlap the 2026-12-26 kube-prometheus-stack plan: 4.6 and 4.7 read Prometheus.
  Clients 2026.12.0+ require this version, and the `security_ref` applies, so earlier is better.
- **conflicts_with:** three plans edit the same HelmRelease and one restarts etcd. The node, CNI, gateway and Longhorn
  plans that are `exclusive: true` already exclude this one. `app-template-5.4.0` (2027-01-09) should run after this plan.
  Reciprocal entries on the other plans are still to be added by the coordinator.
- **Run order:** keep it apart from any plan that silences or rolls `office` workloads (for example `mealie-3.32.0`).
- **Do not start between 22:00 and 23:59 UTC:** the Longhorn trim, snapshot cleanup and backup jobs touch this volume.
- No shared infrastructure is restarted. Vaultwarden shares no database, cache or secret with other `office` apps.
