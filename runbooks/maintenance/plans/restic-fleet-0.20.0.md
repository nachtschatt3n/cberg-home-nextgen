---
plan_id: restic-fleet-0.20.0
component: restic                      # coverage group restic-fleet-0.20.0 (image-fleet, 7 members, all CronJobs in ns backup)
pr: null                               # no Renovate PR carries this bump (gh pr list --search restic, 2026-11-20: none). Direct edit.
kind: image
current: "0.19.1"                      # docker.io/restic/restic:0.19.1@sha256:136600b6... on all 7 CronJobs (verified live 2026-11-20)
target: "0.20.0"                       # docker.io/restic/restic:0.20.0@sha256:93999df8... (OCI index, registry HEAD 2026-11-20)
update_type: minor                     # 0.x line move; at major 0 the minor is the breaking axis
risk: medium                           # the off-site backup chain. No repository-format, lock or exit-code change (section 1), revert is
                                       # complete, but the tool holds the only off-site copy and the admin (prune) key; a .0 release.
est_duration_min: 70                   # pre-checks 5 | stage A edit+push+reconcile 6 | apps backup 1 | check 50 (stage B and the
                                       # restore proofs run INSIDE the check's 50 min) | close-out 5. Check measured 49m16s on 2026-11-18.
needs_reboot: false
touches:
  namespaces: [backup]
  resources:                           # every object below verified to EXIST live 2026-11-20
    - cronjob/backup/offsite-backup-apps        # image only (stage A)
    - cronjob/backup/offsite-backup-core        # image only (stage A)
    - cronjob/backup/offsite-backup-prune       # image only (stage A); admin key, the one destructive job
    - cronjob/backup/offsite-backup-check       # image only (stage A); admin key, exclusive repo lock while it runs
    - cronjob/backup/offsite-backup-contents    # image only (stage A)
    - cronjob/backup/offsite-assure             # image only (stage B)
    - cronjob/backup/offsite-restore-proof      # image only (stage B)
    - kustomization/backup/offsite-backup       # applies cronjobs.yaml (stage A)
    - kustomization/backup/offsite-assurance    # applies cronjob-assure.yaml + cronjob-restore-proof.yaml (stage B)
    # READ or WRITTEN by the Jobs, not edited:
    - configmap/backup/offsite-backup-script
    - configmap/backup/offsite-backup-contents-script
    - configmap/backup/offsite-assure-script
    - configmap/backup/offsite-restore-proof-script
    - service/monitoring/prometheus-pushgateway # every job pushes its gauges here
  shared:
    - offsite-restic-repos             # both restic repositories (core, apps) on the hosted storage box: the only off-site copy
    - monitoring                       # section 4 reads Prometheus; the jobs feed the Offsite* alert inputs
    - nas-cifs-share                   # PVCs backup-src-1..9 are mounted READ-ONLY by the jobs; nothing here deletes or edits a PVC/PV
depends_on: []
conflicts_with:                        # built 2026-11-20 from every non-terminal plan's frontmatter. Reciprocity is OWED on the
                                       # other side (this planner may only write this file) - see section 6.
  - kube-prometheus-stack-93.3.0       # draft, exclusive: restarts Prometheus, the instrument section 4 reads
  - talos-linux-1.14.6                 # draft, exclusive node roll: evicts a running Job (backoffLimit 0 = the 50-min check is lost)
  - cilium-1.20.5                      # draft, exclusive: agent restart can drop the check Job's long-lived SSH session
  - longhorn-1.13.0                    # vetted, exclusive, sun-attended:2026-11-22: the core tier backs up the Longhorn backup store
exclusive: false
security_ref: F-2def66db               # citation only: the [AR-029] "already newest" register row for restic/restic:0.19.1. Its premise
                                       # lapsed when 0.20.0 was published. Detail stays in the DB.
capability_change: false               # same repository format, same commands and flags, same job behaviour; the new upstream features
                                       # (prune --json, S3/B2 options) are not used by any script here
rollback_class: git-revert             # repository format version, lock-file format and exit codes are identical in 0.19.1 and 0.20.0
                                       # (source diff, section 1.3); /tmp/cache is a per-pod emptyDir. Gate 4.3 PROVES in-window that
                                       # 0.19.1 restores a snapshot 0.20.0 wrote, before the last 0.19.1 job is bumped.
finding_refs: [F-2def66db]             # the only open finding for this image/target. policy-cli finding list --section version
                                       # --grep restic / --grep offsite returned no rows on 2026-11-20 (no version-section row exists).
review: null
premises:
  - id: fleet-on-0.19.1
    why: >-
      current claims all 7 CronJobs run the 0.19.1 digest. A partial earlier bump or a digest refresh prints another number.
    run: >-
      kubectl get cronjob -n backup -o jsonpath='{range .items[*]}{.spec.jobTemplate.spec.template.spec.containers[0].image}{"\n"}{end}' | grep -c 'restic/restic:0.19.1@sha256:136600b6'
    expect_exact: "7"
  - id: no-offsite-job-running
    why: >-
      A CronJob image edit never touches a running Job, but section 3 starts a check that takes an EXCLUSIVE repository lock; a
      backup still in flight would make one of the two fail with exit 11. FAILED on 2026-11-20 01:25Z while the nightly core
      backup was running (prints 1) - that is the gate working.
    run: >-
      kubectl get jobs -n backup -o jsonpath='{range .items[*]}{.metadata.name}{" active="}{.status.active}{"\n"}{end}' | grep offsite | grep -c 'active=1'
    expect_exact: "0"
  - id: prune-has-run-on-0.19.1
    why: >-
      The weekly forget --prune (admin key) has NEVER run (first schedule Sun 2026-11-22 04:30Z). Its first run must happen on the
      known version so a prune fault is not confounded with the bump. Empty output today = FAIL by design.
    run: >-
      kubectl get cronjob -n backup offsite-backup-prune -o jsonpath='{.status.lastSuccessfulTime}'
    expect_matches: '^\d{4}-\d{2}-\d{2}T'
  - id: restore-proof-baseline-exists
    why: >-
      offsite-restore-proof has NEVER run (no Job, no pushed metric, 2026-11-20). Pre-check 2.4 runs it once on 0.19.1 so that a
      failure in section 4 is attributable to 0.20.0 and not to a never-exercised script. Empty output today = FAIL by design.
    run: >-
      kubectl get cronjob -n backup offsite-restore-proof -o jsonpath='{.status.lastSuccessfulTime}'
    expect_matches: '^\d{4}-\d{2}-\d{2}T'
  - id: kustomization-offsite-backup-ready
    why: A Kustomization that is not Ready would not apply the edit; the image gate in 3.3 would then read the old tag.
    run: >-
      kubectl get kustomization -n backup offsite-backup -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: kustomization-offsite-assurance-ready
    why: Same, for the two assurance CronJobs (stage B).
    run: >-
      kubectl get kustomization -n backup offsite-assurance -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - restic 0.20.0 live on all 7 CronJobs since Renovate #571 at Step 0 2026-11-21 (135664c06); prune+check+restore-proof green
window: null                           # requested: sat-attended (09:00 Berlin = 08:00Z; est 70 of the 70 schedulable). NOT nightly: the
                                       # nightly window opens 02:30Z, the core backup ended 02:13Z on 11-19 and ran past 02:05Z on 11-20.
                                       # sun-attended only if the Sunday 04:30Z prune has finished. Earliest sensible date 2026-11-28 (2.1, 2.3).
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-20"
---

# restic 0.19.1 -> 0.20.0 on the seven off-site backup CronJobs

## 1. Summary & why held

### 1.1 What changes

One image line in each of seven CronJob templates, all in namespace `backup`:

| Stage | File | CronJobs | Schedule (UTC) | Key |
|---|---|---|---|---|
| A | `kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml` (5 lines) | `offsite-backup-apps` | daily 00:30 | append-only |
| A | same | `offsite-backup-core` | daily 00:40, runs about 93 min | append-only |
| A | same | `offsite-backup-prune` | Sun 04:30 | admin |
| A | same | `offsite-backup-check` | Wed 04:30, about 49 min | admin |
| A | same | `offsite-backup-contents` | Mon 06:00 | append-only, `--no-lock` |
| B | `kubernetes/apps/backup/offsite-assurance/app/cronjob-assure.yaml` | `offsite-assure` | daily 13:15 | append-only, `--no-lock` |
| B | `kubernetes/apps/backup/offsite-assurance/app/cronjob-restore-proof.yaml` | `offsite-restore-proof` | 2nd of month 15:00 | append-only, `--no-lock` |

`docker.io/restic/restic:0.19.1@sha256:136600b6ff6843d61d355f7f71f460a166429f35de6fd11b568fece3c9a4d510`
becomes
`docker.io/restic/restic:0.20.0@sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a`.

Both digests were read from the registry on 2026-11-20 (`HEAD /v2/restic/restic/manifests/<tag>`, `docker-content-digest`;
0.20.0 is an OCI image index, pushed 2026-11-19T11:55Z). The GitHub release `v0.20.0` was published 2026-11-19T12:11Z.

No script, Secret, PVC, PV or schedule changes. Nothing in this plan deletes or edits a PVC or PV.

### 1.2 Why held

`coverage.py`: "0.x release-line move (0.19 -> 0.20) - at major 0 the minor IS the breaking axis; needs an assessed window plan".
The hold is right in kind (this is the only off-site copy) even though the assessment below found no breaking change.

### 1.3 Upstream evidence (primary sources, read 2026-11-20)

Changelog for restic 0.20.0 (GitHub release body): two restore hardening items, twelve fixes, one build change
("Require Go 1.26.10 or newer"), and enhancements. **It lists no repository-format change, no removed command or flag, and no
migration.** Source comparison of the two tags (`raw.githubusercontent.com/restic/restic/<tag>/...`):

| Question | Evidence | Result |
|---|---|---|
| Repository format | `internal/restic/config.go`: `MinRepoVersion = 1`, `MaxRepoVersion = 2`, `StableRepoVersion = 2` in both tags; the only diff is an optional chunker-polynomial argument to `CreateConfig` (used at `init`, never on an existing repo) | identical |
| Lock file format | `Lock` struct JSON fields (`time, exclusive, hostname, username, pid, uid, gid`) are the same seven in 0.19.1 `internal/restic/lock.go` and 0.20.0 `internal/repository/lock_file.go` (the file moved packages) | identical |
| `unlock` (used by check and prune since `323369d04`) | `cmd/restic/cmd_unlock.go` differs only in the printer constructor import | same behaviour |
| Exit codes the scripts branch on (`0`, `3`; anything else fails) | `cmd/restic/main.go` mapping: 0, 3 (`ErrInvalidSourceData`, forget-failed), 10, 11, 12, 130, 1 - same in both tags (package rename only) | identical |
| Image contents the scripts need (`jq`, `ssh`, busybox `wget`/`cmp`/`od`) | `docker/Dockerfile` diff is the builder line only (`golang:1.26-alpine` -> `golang:1.27-alpine`); `apk add ... openssh-client ... jq` unchanged. Base is `alpine:latest`, so tool versions float - gate 4.2 and 4.3 exercise them for real | same recipe |
| Cache | every job uses `--cache-dir /tmp/cache` on a per-pod `emptyDir` | no cross-version cache exists |

Behaviour changes that touch what we run:

- **`restore` is stricter.** Quote: "Restic now rejects trees whose node names are not strictly increasing during restore and
  reports an error instead of restoring such a snapshot." A snapshot 0.19.1 restores could in principle be refused by 0.20.0.
  Gate 4.5 (restore proof on 0.20.0, both tiers) is the test. Assessment of the driver stays on `security_ref`.
- **`--json` status cadence is now documented** ("emitted at a regular interval ... by default about ten times per second,
  regardless of whether the output is a terminal or a pipe"). `script.sh` already pins `RESTIC_PROGRESS_FPS=0.05` on the backup,
  so `/tmp/backup.json` stays a few hundred lines; unchanged.
- **`prune` gained `--json`.** Quote: "When using the `--prune` option, its output is appended in the JSON lines format." Our
  `forget ... --prune` is called WITHOUT `--json`, so its output is text as before.
- "Reduce memory usage of the in-memory index ... roughly 12% less memory" - headroom only (`GOMEMLIMIT` values stay).

### 1.4 The four questions the dispatch asked

1. **Can a mixed fleet run mid-rollout?** Yes. Same repo version (2), same lock JSON; restic clients of different versions
   interoperate on one repository by design. The mix exists by design between stage A and stage B (about 15 min), and a Job
   already running keeps its image (a Job's pod template is immutable; only the NEXT Job reads the CronJob template).
2. **Is rollback real (0.19.1 reads what 0.20.0 wrote)?** By source: yes (table above). By measurement: gate 4.3 restores,
   with 0.19.1, the apps snapshot that 0.20.0 wrote minutes earlier, and byte-compares it. Stage B does not start unless it passes.
3. **CLI flags / exit codes the scripts rely on?** Unchanged (table). Every restic subcommand the scripts use is exercised
   in-window except `forget --prune` (4.7 soak gate; see 6.3 for why it is not run ad hoc).
4. **Ordering vs the schedule?** Section 6.1. In short: start between 02:30Z and 12:00Z on a day that is not Sun/Mon/Wed
   morning, with no off-site Job active. Saturday 08:00Z fits.

### 1.5 Three things that are NOT about 0.20.0 but decide the date

- **The restore-proof job has never run** (no Job object, no `offsite_restore_proof_*` series in Prometheus, 2026-11-20). Its
  first-ever run must be a 0.19.1 baseline (pre-check 2.4), otherwise a red in 4.5 cannot be attributed.
- **The prune job has never run** (first schedule Sun 2026-11-22 04:30Z). Premise `prune-has-run-on-0.19.1`.
- **The release is one day old.** Pre-check 2.1 requires 7 days of age and retargets if a 0.20.1 exists.

Together: earliest sensible slot is `sat-attended:2026-11-28`.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Stop on the first FAIL; nothing has changed yet.

### 2.1 Target still right, and old enough (network; not a premise)

```bash
curl -s https://api.github.com/repos/restic/restic/releases/latest | python3 -c "
import sys, json, datetime
d = json.load(sys.stdin)
tag = d['tag_name']; pub = datetime.datetime.fromisoformat(d['published_at'].replace('Z', '+00:00'))
age = (datetime.datetime.now(datetime.timezone.utc) - pub).days
print('latest', tag, 'age_days', age)
print('TARGET_OK' if tag == 'v0.20.0' and age >= 7 else 'TARGET_STOP')"
```

PASS: `TARGET_OK`. `TARGET_STOP` with a newer tag (0.20.1...) = refresh this plan in place (README "When the held target
MOVES"); with `age_days` below 7 = defer. A rate-limited API prints a Python `KeyError` traceback, which is also a stop.

```bash
TOKEN=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:restic/restic:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json" \
  https://registry-1.docker.io/v2/restic/restic/manifests/0.20.0 | grep -i docker-content-digest
```

PASS: `sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a`. Any other digest = the tag was re-pushed;
stop and re-review (do not paste the new digest blindly).

### 2.2 Premises

```bash
.venv/bin/python3 runbooks/plan-premises.py restic-fleet-0.20.0 --require-premises
```

All six PASS, no `REFUSED`. On 2026-11-20 three of them FAIL by design (`no-offsite-job-running` during the nightly core
backup, `prune-has-run-on-0.19.1`, `restore-proof-baseline-exists`).

### 2.3 Schedule clearance

```bash
date -u +"%a %H:%M"
```

PASS: the UTC time is between 02:30 and 12:00, and it is not Sun, Mon or Wed before 08:00 (prune Sun 04:30, contents Mon 06:00,
check Wed 04:30). The in-window work must END before 13:15Z (`offsite-assure`) so no scheduled Job overlaps the manual ones.

### 2.4 Restore-proof baseline on 0.19.1 (any time in the 7 days before the window, outside 23:00Z-04:00Z)

This is the documented on-demand run (`docs/sops/backup.md`, "Run on demand"); it is read-only against the repositories
(`--no-lock`, append-only keys) and restores into an `emptyDir`.

```bash
kubectl create job -n backup rp-baseline-0191 --from=cronjob/offsite-restore-proof
kubectl logs -n backup job/rp-baseline-0191 -f | grep -v '^rclone'
kubectl get job -n backup rp-baseline-0191 -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type}{" "}{end}'
```

PASS: the last command prints `... Complete`, and the log holds two lines `pushed restore-proof metrics tier=core ok=1` and
`... tier=apps ok=1`. Note the wall time (it is unmeasured today and sizes section 3). A FAIL here (`Failed`, or `ok=0`, or
`FAIL: only N file(s) comparable`) is a defect in the restore-proof job itself: file it, fix it, and do NOT run this plan
until a baseline passes. The same run satisfies premise `restore-proof-baseline-exists` (a manual `--from` Job is owned by
the CronJob and updates `status.lastSuccessfulTime`; measured on `offsite-backup-contents`, 2026-11-20).

### 2.5 Baselines to write down

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'offsite_backup_snapshots' 'offsite_backup_files_processed' 'time()-offsite_backup_last_success_timestamp_seconds' 'ALERTS{alertname=~"Offsite.*",alertstate="firing"}'; do
  echo "## $q"; curl -s --get http://localhost:19090/api/v1/query --data-urlencode "query=$q" | python3 -c "
import sys, json
r = json.load(sys.stdin)['data']['result']
print('EMPTY' if not r else '\n'.join(str({k: v for k, v in x['metric'].items() if k in ('tier','kind','alertname')}) + ' ' + x['value'][1] for x in r))"
done; kill $PF 2>/dev/null
```

PASS: the first three print rows for `tier=core` and `tier=apps` (2026-11-20: snapshots apps 6 / core 4; apps files 3131),
the fourth prints `EMPTY`. A firing `Offsite*` alert = stop; the chain must be green before it is changed. Record
`APPS_SNAPS_BEFORE` = the `kind=backup, tier=apps` value of `offsite_backup_snapshots`.

## 3. Steps

Two commits. Stage A moves the five `offsite-backup` jobs; the two assurance jobs stay on 0.19.1 until 0.19.1 has proven it
can restore what 0.20.0 wrote. Work on `main`, `git commit --only`.

Shell helper used below (define once in the executor's shell):

```bash
jobwait() {  # jobwait <job> <timeout-seconds>; prints JOB_OK / JOB_FAILED / JOB_TIMEOUT
  local n=$1 t=$2 s=0 c
  while [ $s -lt $t ]; do
    c=$(kubectl get job -n backup "$n" -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type}{" "}{end}')
    case "$c" in *Complete*) echo "JOB_OK $n"; return 0 ;; *Failed*) echo "JOB_FAILED $n ($c)"; return 1 ;; esac
    sleep 15; s=$((s + 15))
  done
  echo "JOB_TIMEOUT $n"; return 1
}
jobimage() { kubectl get pod -n backup -l job-name="$1" -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'; echo; }
```

(The jsonpath prints `SuccessCriteriaMet Complete` for a finished Job and the `imageID` form
`docker.io/restic/restic@sha256:136600b6...` for a 0.19.1 pod - both measured live on `offsite-backup-apps-29918910`.)

### 3.1 Stage A edit

```bash
OLD='restic/restic:0.19.1@sha256:136600b6ff6843d61d355f7f71f460a166429f35de6fd11b568fece3c9a4d510'
NEW='restic/restic:0.20.0@sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a'
sed -i '' "s|$OLD|$NEW|" kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml
git diff --stat -- kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml
grep -c "$NEW" kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml
grep -c 'restic/restic:0.19.1' kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml
```

Dry-tested on a scratch copy (BSD sed, 2026-11-20): 5 changed lines, first hunk

```
36c36
<               image: docker.io/restic/restic:0.19.1@sha256:136600b6ff6843d61d355f7f71f460a166429f35de6fd11b568fece3c9a4d510
---
>               image: docker.io/restic/restic:0.20.0@sha256:93999df80d4ac6cb148e82d2ef1fe6a81996f17ff535e772723538211b31555a
```

PASS: `1 file changed, 5 insertions(+), 5 deletions(-)`, then `5`, then `0`. Anything else: `git checkout -- <file>` and stop.

### 3.2 Stage A commit and push

```bash
kubeconform -summary -ignore-missing-schemas kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml
printf 'chore(backup): restic 0.19.1 -> 0.20.0 on the five offsite-backup CronJobs (stage A)\n\nPlan restic-fleet-0.20.0. Assurance jobs follow in stage B after the 0.19.1 read-back proof.\n' > /tmp/restic-a.msg
git commit --only kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml -F /tmp/restic-a.msg
git log -1 --format=%s
git show --stat HEAD
git push
```

PASS: the subject is the stage A subject and the stat names exactly one file. (Add the attribution trailer the session requires.)

### 3.3 Stage A landed (webhook reconcile; no manual `flux reconcile`)

```bash
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
  n=$(kubectl get cronjob -n backup -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.jobTemplate.spec.template.spec.containers[0].image}{"\n"}{end}' | grep -c 'restic/restic:0.20.0@sha256:93999df8')
  echo "on-0.20.0: $n"; [ "$n" = "5" ] && break; sleep 15
done
kubectl get cronjob -n backup offsite-assure offsite-restore-proof -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.spec.jobTemplate.spec.template.spec.containers[0].image}{"\n"}{end}'
```

PASS: `on-0.20.0: 5` within 3 min, and the two assurance CronJobs still print `0.19.1@sha256:136600b6...`. A count stuck at 0 =
the Kustomization did not apply (`kubectl get kustomization -n backup offsite-backup`); a count of 7 = stage B was applied
early, which voids gate 4.3 - stop and say so.

### 3.4 Run the in-window jobs (order matters)

```bash
# (a) real backup on 0.20.0 - needs a normal (non-exclusive) lock, so BEFORE the check
kubectl create job -n backup r020-backup-apps --from=cronjob/offsite-backup-apps
jobwait r020-backup-apps 600; jobimage r020-backup-apps                      # gate 4.2

# (b) integrity check on 0.20.0, both tiers - about 50 min, exclusive lock; let it run
kubectl create job -n backup r020-check --from=cronjob/offsite-backup-check

# (c) while (b) runs: restore proof STILL ON 0.19.1 against the snapshot (a) wrote (--no-lock reader)
kubectl create job -n backup r020-proof-on-0191 --from=cronjob/offsite-restore-proof
jobwait r020-proof-on-0191 2400; jobimage r020-proof-on-0191                 # gate 4.3 - STOP here if it fails
```

Do not start a second backup while (b) holds the exclusive lock (it would exit 11). No scheduled backup falls in this span
(pre-check 2.3).

### 3.5 Stage B edit, commit, push (only after gate 4.3 PASSES)

```bash
sed -i '' "s|$OLD|$NEW|" kubernetes/apps/backup/offsite-assurance/app/cronjob-assure.yaml kubernetes/apps/backup/offsite-assurance/app/cronjob-restore-proof.yaml
git diff --stat -- kubernetes/apps/backup/offsite-assurance/app/
grep -c "$NEW" kubernetes/apps/backup/offsite-assurance/app/cronjob-assure.yaml kubernetes/apps/backup/offsite-assurance/app/cronjob-restore-proof.yaml
printf 'chore(backup): restic 0.19.1 -> 0.20.0 on offsite-assure and offsite-restore-proof (stage B)\n\nPlan restic-fleet-0.20.0. 0.19.1 restored a 0.20.0-written snapshot before this commit (gate 4.3).\n' > /tmp/restic-b.msg
git commit --only kubernetes/apps/backup/offsite-assurance/app/cronjob-assure.yaml kubernetes/apps/backup/offsite-assurance/app/cronjob-restore-proof.yaml -F /tmp/restic-b.msg
git log -1 --format=%s
git show --stat HEAD
git push
```

PASS: `2 files changed, 2 insertions(+), 2 deletions(-)`; each grep prints `:1` (dry-tested 2026-11-20); subject is stage B's.
Then repeat the 3.3 loop expecting `on-0.20.0: 7`.

### 3.6 Remaining jobs on 0.20.0 (still inside the check's runtime; all `--no-lock` readers)

```bash
kubectl create job -n backup r020-proof    --from=cronjob/offsite-restore-proof
kubectl create job -n backup r020-assure   --from=cronjob/offsite-assure
kubectl create job -n backup r020-contents --from=cronjob/offsite-backup-contents
jobwait r020-assure 900;   jobimage r020-assure                               # gate 4.6
jobwait r020-contents 900; jobimage r020-contents                             # gate 4.6
jobwait r020-proof 2400;   jobimage r020-proof                                # gate 4.5
jobwait r020-check 4500;   jobimage r020-check                                # gate 4.4
```

The manual Jobs carry the CronJobs' `ttlSecondsAfterFinished: 604800` and remove themselves after 7 days. Each one produces a
"Root uid=0" sweep row like the existing ones; that is expected, not a regression.

## 4. Verification

Every gate names what its failure prints. Flux Ready and Job `Complete` are the floor; 4.2-4.5 assert contents.

CONTROL: metric offsite_backup_last_success_timestamp_seconds - 4.2 and 4.4 read its age for `kind=backup,tier=apps` and `kind=check`, both tiers; must be younger than the window
CONTROL: metric offsite_backup_snapshots - 4.2 reads `kind=backup,tier=apps`; must be `APPS_SNAPS_BEFORE + 1`
CONTROL: metric offsite_assure_last_success_timestamp_seconds - 4.6 reads its age for both tiers
CONTROL: alertname OffsiteBackupJobFailed - not firing at close-out (4.6)
CONTROL: alertname OffsiteAssureJobFailed - not firing at close-out (4.6)
CONTROL: alertname OffsiteRestoreProofFailed - not firing at close-out (4.6)

CONTENTS ASSERTION: a snapshot written by 0.20.0 exists and holds the apps tier's files - measured by the `snapshot_id` and `total_files_processed` in the `r020-backup-apps` log and by `offsite_backup_snapshots`, compared to `APPS_SNAPS_BEFORE` and to the 2.5 file count.
CONTENTS ASSERTION: that exact snapshot restores byte-identically under 0.19.1 (rollback is real) and under 0.20.0 - measured by the restore-proof log line `restored= missing= compared= equal= mismatch=` for tier apps in `r020-proof-on-0191` and `r020-proof`, compared to `mismatch=0 missing=0` with `compared` above the script's `MIN_COMPARED` floor.

### 4.1 Image actually used (not the old generation)

Every `jobimage <job>` line. PASS: `docker.io/restic/restic@sha256:93999df8...` for `r020-backup-apps`, `r020-check`,
`r020-proof`, `r020-assure`, `r020-contents`; `...@sha256:136600b6...` for `r020-proof-on-0191` (deliberately the old one).
FAIL looks like the other digest: the Job was created before the CronJob template changed - delete nothing, create a new
Job under a new name and gate on that one.

### 4.2 Real backup on 0.20.0

```bash
kubectl logs -n backup job/r020-backup-apps | grep -v '^rclone'
```

PASS, all three:
- `JOB_OK r020-backup-apps` from `jobwait`;
- a line `restic exit=0 read_errors=0` and a JSON line carrying `"snapshot_id":"<64 hex>"` with `total_files_processed`
  within 10 percent of the 2.5 baseline (3131 on 2026-11-20). Record the first 8 hex as `SNAP020`;
- `offsite_backup_snapshots{kind="backup",tier="apps"}` equals `APPS_SNAPS_BEFORE + 1` (re-run the 2.5 query; allow one
  scrape interval).

FAIL prints: `JOB_FAILED` (script paths: `FATAL: no summary from restic backup` when 0.20.0's `--json` output lacks a
`summary` message; `restic exit=<n>` with n not 0; a failed `wget` push), or a file count far from baseline (an empty source
reads as a tiny count, not as an error). Do not lean on `read_errors` alone: that gauge is known blind to stderr
(finding F-ffa3a85f) - the exit code and the file count are the instruments here.

### 4.3 ROLLBACK PROOF - 0.19.1 restores what 0.20.0 wrote (gates stage B)

```bash
kubectl logs -n backup job/r020-proof-on-0191 | grep -v '^rclone' | grep -e '^== tier=' -e '^restored=' -e 'restore --verify exit' -e 'pushed restore-proof' -e FAIL -e FATAL -e MISMATCH -e MISSING
```

PASS, all of:
- `JOB_OK r020-proof-on-0191`, `jobimage` shows the **0.19.1** digest;
- the line `== tier=apps restore proof of snapshot <8 hex>` shows exactly `SNAP020` (the script takes the newest snapshot
  by time; this proves it read the 0.20.0-written one);
- for both tiers `restic restore --verify exit=0`, `restored=N missing=0 compared=M equal=M mismatch=0` with N and M above 0,
  and `pushed restore-proof metrics tier=<t> ok=1`.

FAIL prints: a different 8-hex id (0.19.1 did not see the new snapshot - treat as "cannot read", stop), `exit=` non-zero,
`CONTENT MISMATCH in tier=...`, `MISSING after restore`, `FAIL: only N file(s) comparable`, `ok=0`, or `JOB_FAILED`.
**Any FAIL here: do not apply stage B; go to Rollback 5.1 while the two assurance jobs are still on 0.19.1.**

Honest limit: the 0.20.0 run changed few files (the nightly apps run adds about 1.5 MB), so this proves the snapshot file,
the new index and the newly added packs are readable by 0.19.1, plus a full restore path through older packs. It does not
prove a large 0.20.0-written data set; the format identity in 1.3 is the argument for that.

### 4.4 Integrity check on 0.20.0 (unlock, exclusive lock, 5 percent data read)

```bash
kubectl logs -n backup job/r020-check | grep -v '^rclone' | grep -i -e '^== check' -e 'no errors were found' -e 'pushed metrics' -e FAILED -e error -e fatal -e locked
```

PASS: `JOB_OK r020-check`; for each of `== check tier=core` and `== check tier=apps` one `no errors were found` and one
`pushed metrics kind=check tier=<t>` (so exactly two of each); no `FAILED: check tier=`. Reference output of the 0.19.1 run
on 2026-11-18: `[48:10] 100.00%  9477 / 9477 packs` then `no errors were found`. The line "N additional files were found in
the repo ... non-critical" also appeared on 0.19.1 and is not a failure.
FAIL prints: `FAILED: check tier=<t>` and `JOB_FAILED` (the script returns 1 when `unlock` or `check` exits non-zero), or a
count of 1 instead of 2 (one tier never reached its check), or `repository is already locked` (something else was running:
premise breach, not a 0.20.0 fault - re-run once after it ends).

### 4.5 Restore proof on 0.20.0 (the stricter restore path)

Same grep as 4.3 on `job/r020-proof`. PASS: same criteria, with the **0.20.0** digest from `jobimage`, tier apps again on
`SNAP020`, and `unifi autobackup: ... ok=1` in tier core. FAIL prints as in 4.3; additionally a non-zero
`restic restore --verify exit=` with an error about tree node order would be the 1.3 behaviour change biting a real snapshot.
In that case the backups are intact and 0.19.1 still restores them (4.3 just proved it): roll back (5.1) and report upstream.

### 4.6 Readers and alerts

```bash
kubectl logs -n backup job/r020-assure   | grep -v '^rclone' | grep -e '^== tier=' -e 'canary ' -e 'pushed assurance' -e FATAL -e FAILED
kubectl logs -n backup job/r020-contents | grep -v '^rclone' | tail -15
```

PASS: `JOB_OK` for both; assure prints `== tier=apps snapshot <id> files ...` with ratio near 1.0, three `canary <name>: ...
ok=1` lines and `pushed assurance metrics tier=core` / `tier=apps`. FAIL prints `CANARY FAILED: <name>`, `FATAL: ...` or
`FAILED: tier=<t>`. Then re-run the 2.5 query block. PASS: `time()-offsite_backup_last_success_timestamp_seconds` is below
5400 for `kind=backup,tier=apps` and for `kind=check` on both tiers, and the `ALERTS` query prints `EMPTY`. A firing
`Offsite*` alert prints its name instead of `EMPTY`. (Negative control for the query: on 2026-11-20 the same loop printed
`EMPTY` for `offsite_restore_proof_last_run_ok`, a series that did not exist yet - an absent series is visible as `EMPTY`,
never as a silent pass, which is why the gates above demand rows.)

### 4.7 Soak gates (set `status: awaiting-soak` after the window; retire the plan when all three are green)

| Gate | When | Instrument | PASS |
|---|---|---|---|
| Core backup on 0.20.0 | next 00:40Z run (about 93 min) | `kubectl get cronjob -n backup offsite-backup-core -o jsonpath='{.status.lastSuccessfulTime}'` and the Job log | time is after the window; log has `restic exit=0` and a `snapshot_id`; `total_files_processed` within 10 percent of the previous night |
| Prune on 0.20.0 | next Sun 04:30Z | Job log of `offsite-backup-prune` + `offsite_backup_snapshots` | no `FAILED: prune tier=`; snapshots per tier not below what `--keep-daily 7 --keep-weekly 4 --keep-monthly 12` allows; the Wed check after it prints `no errors were found` twice |
| Scheduled assure | next 13:15Z | `OffsiteBackupCanaryFailed`, `OffsiteBackupSourceShrunk` | not firing |

A red soak gate is handled by 5.2, not by waiting.

## 5. Rollback

Rollback is a `git revert` and it is complete: nothing forward-only happens (no repository upgrade, no migration, no cache
that outlives a pod). Snapshots written by 0.20.0 stay valid and readable by 0.19.1 (1.3; measured by 4.3). The old digest
`sha256:136600b6...` is still served by the registry (HEAD 200 on 2026-11-20) and is cached on the nodes.

### 5.1 Revert

```bash
git log --oneline -5 -- kubernetes/apps/backup/offsite-backup/app/cronjobs.yaml kubernetes/apps/backup/offsite-assurance/app/
git revert --no-edit <stage-B-sha>     # only if stage B was pushed
git revert --no-edit <stage-A-sha>
git log -2 --format=%s
git push
```

Confirm the cluster is back (expect `7`; same loop shape as 3.3):

```bash
kubectl get cronjob -n backup -o jsonpath='{range .items[*]}{.spec.jobTemplate.spec.template.spec.containers[0].image}{"\n"}{end}' | grep -c 'restic/restic:0.19.1@sha256:136600b6'
```

Then prove the chain works on 0.19.1 again, with real work rather than the image string:

```bash
kubectl create job -n backup r0191-backup-apps --from=cronjob/offsite-backup-apps
jobwait r0191-backup-apps 600; jobimage r0191-backup-apps
kubectl logs -n backup job/r0191-backup-apps | grep -e 'restic exit=' -e snapshot_id
```

PASS: `JOB_OK`, the 0.19.1 digest, `restic exit=0 read_errors=0`.

### 5.2 If a 0.20.0 job was killed or failed mid-run

- A running Job is not affected by the revert; let it finish or fail on its own. Do not delete a running `r020-check` or
  prune Job to "speed up" the rollback: an interrupted prune is the one way to leave the repository needing repair.
- A stale lock left by a dead pod is cleared by the next check/prune run (`r unlock` removes stale locks only; same lock
  format in both versions). A backup that meets a live exclusive lock exits 11 and is retried by the next schedule.
- If `check` reports errors AFTER a 0.20.0 prune (soak gate 2): stop all writers by reverting (5.1), do NOT run
  `repair` commands unattended, and escalate to the operator with the check log. The on-site copies (NAS, Longhorn backup
  store) are the primary data; the off-site repository is the third copy, so there is time to decide.

### 5.3 What rollback does not need

No PVC, PV, Secret or StorageClass is touched in either direction. Never delete `backup-src-1..9` or their PVs as part of
"cleaning up" - they are CIFS mounts of live shares (`docs/sops/storage-safety.md`).

## 6. Interference notes

### 6.1 Schedule map (UTC) and why the slot matters

| Time | Job | Lock |
|---|---|---|
| 21:15-22:00 | db-dump jobs (not restic) | - |
| 22:00-23:10 | Longhorn trim / cleanup / backup | - |
| 00:30 | `offsite-backup-apps` (about 15 s) | shared |
| 00:40 - about 02:15 | `offsite-backup-core` (93 min on 11-19; still running at 02:05 on 11-20) | shared |
| 02:30 | nightly window opens (03:30 Berlin, CET) | |
| Sun 04:30 | `offsite-backup-prune` (duration unknown, never run) | exclusive |
| Wed 04:30 | `offsite-backup-check` (about 49 min) | exclusive |
| Mon 06:00 | `offsite-backup-contents` | none (`--no-lock`) |
| 08:00 | sat/sun attended windows open (09:00 Berlin) | |
| 13:15 | `offsite-assure` | none |
| 2nd, 15:00 | `offsite-restore-proof` | none |

- An image edit never disturbs a Job in flight. The reason not to bump mid-run is the in-window **check**: it takes an
  exclusive lock and would collide with a running backup (exit 11 on one side). Premise `no-offsite-job-running` enforces it.
- **Nightly is the wrong window**: it opens 15-25 min after the core backup usually ends and some nights before it ends, and
  the plan needs the whole 70-minute budget. **Saturday 08:00Z is clean** (nothing scheduled between about 02:15Z and
  13:15Z). Sunday works only once the 04:30Z prune has finished; the premise gate defers it otherwise.
- Do not run this plan on the 2nd of a month after 14:00Z (scheduled restore proof) - pre-check 2.3 already bounds it to 12:00Z.

### 6.2 Why `conflicts_with` is set

- `kube-prometheus-stack-93.3.0`: restarts Prometheus, the instrument of 4.2/4.4/4.6 (authoring rule 4).
- `talos-linux-1.14.6`, `cilium-1.20.5`: a node drain or agent restart kills or stalls the 50-minute check Job, and
  `backoffLimit: 0` means it does not retry; the failure would read as a restic fault.
- `longhorn-1.13.0`: the core tier's largest source is the Longhorn backup store; a storage-engine change the same day makes
  a changed file count in the next core backup (soak gate 1) unattributable.
- All four are `exclusive: true` already, so the scheduler keeps this plan out of their slots; the entries record the reason.
  **Reciprocity is owed**: none of the four lists `restic-fleet-0.20.0` back (this planner may write only this file). The
  sweep or the reviewer should add it, at least on `kube-prometheus-stack-93.3.0`.

### 6.3 Why `forget --prune` is not exercised in-window

There is no GitOps path for an ad-hoc `--dry-run` (the mode and flags are fixed in `script.sh`), and running the real prune
Job by hand would execute the destructive operation as the very first 0.20.0 action with the admin key. The plan instead
requires one successful prune on 0.19.1 before the bump (premise), lets the scheduled Sunday run be the first 0.20.0 prune,
and gates it with the following Wednesday check (4.7). With 7 daily / 4 weekly / 12 monthly retention on repositories that
are about a week old, that first prune forgets little or nothing.

### 6.4 Other notes for the window agent

- Step 0 (safe updates) still runs first. If Step 0 itself touches `kubernetes/apps/backup/**`, re-run premise
  `fleet-on-0.19.1` before 3.1.
- No Renovate PR exists for this bump; if one appears before the window (same digest), prefer this plan's two-stage direct
  edit and let Renovate rebase - merging a single 7-file PR would skip gate 4.3.
- The check and prune Jobs use the admin key; everything else here uses append-only keys. Nothing in this plan reads or
  prints a Secret.
- `F-2def66db` is sweep-owned: do not close it by hand; it resolves when the scanner no longer sees `0.19.1`.
- Bandwidth: the check is not rate-limited and the restore proofs are capped at 25 MB/s; running them together (3.4, 3.6)
  lengthens each a little. If `r020-check` has not finished 75 min after it started, keep waiting (its
  `activeDeadlineSeconds` is 12 h) and tell the operator the window overran rather than cancelling it.
