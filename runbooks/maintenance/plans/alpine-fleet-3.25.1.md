---
plan_id: alpine-fleet-3.25.1
component: alpine                       # coverage image-fleet group alpine-fleet-3.25.1 (2 members); plan_id == group slug
also_covers: [icloud-backup-freshness, longhorn-v2-bench-loopback]
pr: 746                                 # docker.io/library/alpine leg (icloud-backup-freshness). The bench leg is Renovate PR #745 (separate
                                        # branch renovate/alpine-3.25.x, because the bench file spells the image without the docker.io/library prefix).
                                        # Both PRs: Flate Render Gate + Flux Local Diff SUCCESS (gh pr view, 2026-12-18).
kind: image
current: "docker.io/library/alpine:3.25.0@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc on backup/cronjob/icloud-backup-freshness (live imageID of the last 3 Jobs, measured 2026-12-18); alpine:3.25.0 in the NOT-reconciled file kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml (no live object)"
target: "alpine 3.25.1 on both: docker.io/library/alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e (Docker Hub index digest, tag pushed 2026-12-16T05:24Z, == PR #746 diff) for the CronJob; alpine:3.25.1 for the bench file"
update_type: patch
risk: low                               # measured package delta of the two images is apk-tools/libapk 3.0.11 -> 3.0.12 + alpine-release only;
                                        # busybox, musl, openssl, ca-certificates byte-for-byte same versions (section 1.2). The bench leg has no live consumer.
est_duration_min: 20                    # pre-checks 4 . two squash merges + pull 3 . Flux reconcile <= 3 . manual probe Job ~1 (measured 17-19 s) . gates 5 . slack 4
needs_reboot: false
touches:
  namespaces: [backup, storage]
  resources:
    - cronjob/icloud-backup-freshness        # backup - image line only (Kustomization backup/icloud-backup-freshness)
    - job/alpine3251-probe-<HHMMSS>          # backup - ONE verification Job created from the CronJob (section 4.2); ttlSecondsAfterFinished 86400 removes it
    - pvc/icloud-backup-freshness            # backup - mounted READ-ONLY by the probe (class cifs-immich-icloud-backup); never modified, never deleted
    - file/kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml   # storage - documentation-only manifest, NOT in any Kustomization; no live object
  shared: [monitoring, cifs-icloud-backup-share]   # the probe pushes to deploy/prometheus-pushgateway and section 4 reads Prometheus;
                                        # the probe walks the iCloud backup CIFS share read-only (same as its hourly run)
depends_on: []
conflicts_with:
  - talos-linux-1.14.6                  # rolls nodes: evicts the verification Job and remounts the CIFS PVC under it, so gates 4.2-4.4 cannot be judged mid-roll
  - etcd-timeouts-5000-500              # etcd restart on all 3 CP nodes under the roll (plan-reviewer 2026-12-18)
  - flux-reconciler-impersonation       # changes the Flux apply identity for backup/icloud-backup-freshness; gate 4.1 unjudgeable (plan-reviewer 2026-12-18)
exclusive: false
security_ref: null
capability_change: false                # same busybox/musl userland, same script, same mounts/permissions; a base-image patch, no new behaviour
rollback_class: git-revert              # stateless probe; revert restores the 3.25.0 digest (still pullable, still cached on nodes). Nothing forward-only.
finding_refs: []                        # policy-cli finding list --grep alpine / 3.25.1 / icloud-backup / longhorn-v2-bench (2026-12-18): no version or
                                        # security finding exists for either member. The only bench row, F-44304a90, is a stale-SOP doc finding this plan does not answer.
review: ready-for-go@2026-12-18   # plan-reviewer 2026-12-18 (sweep d14e846f): needs-fix on 1 FRONTMATTER-only blocker (2 missing conflicts), applied by the sweep orchestrator; premises 4/4, digests + apk db diff verified. Nonblocking: harden rollback commit lookup for the §3 fallback path; 4.5 is informational. G3 regex fix landed in 60e2afb51.
status: vetted
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/storage-safety.md         # read-only CIFS mount; NO PVC/PV operation is part of this plan
  - docs/sops/longhorn-v2-benchmark.md  # why the bench DaemonSet is manual-apply only
premises:
  - name: cronjob still on the 3.25.0 digest (else the work is already applied - retire, do not re-run)
    run: "kubectl get cronjob icloud-backup-freshness -n backup -o jsonpath={.spec.jobTemplate.spec.template.spec.containers[0].image}"
    expect_exact: "docker.io/library/alpine:3.25.0@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc"
  - name: Flux Kustomization for the probe is Ready
    run: "kubectl get kustomization icloud-backup-freshness -n backup"
    expect_matches: '\bTrue\b'
  - name: bench file on main still pins alpine 3.25.0
    run: "git show HEAD:kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml | grep -c 'image: alpine:3.25.0'"
    expect_exact: "1"
  - name: the bench DaemonSet is NOT deployed (bench leg is file-only; a live one changes the plan - section 1.3)
    run: "kubectl get ds -n storage -l bench=longhorn-v2 -o name | wc -l"
    expect_exact: "0"
generated: "2026-12-18"
needs_replan: "premise-fail: <unnamed>: got 'docker.io/library/alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25f; <unnamed>: got '0', want exactly '1'"
needs_replan_since: "2026-12-19"
---

# alpine-fleet 3.25.0 -> 3.25.1 (icloud-backup-freshness probe + Longhorn v2 bench file)

## 1. Summary & why held

### 1.1 What changes
Two image lines, one per member:

| Member | File | Live consumer | Change |
|---|---|---|---|
| `backup/icloud-backup-freshness` | `kubernetes/apps/backup/icloud-backup-freshness/app/cronjob.yaml` (Flux Kustomization `backup/icloud-backup-freshness`) | CronJob, hourly at :23, busybox `sh`/`find`/`stat`/`wget` probe that pushes the iCloud-backup recency gauges to Pushgateway | digest-pinned `alpine:3.25.0@sha256:6944...` -> `alpine:3.25.1@sha256:deacde40...` (PR #746) |
| `storage/longhorn-v2-bench-loopback` | `kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml` | **none.** It is documentation, not a deployment | `alpine:3.25.0` -> `alpine:3.25.1` (PR #745) |

### 1.2 Why it was held, and the change surface (G3: "release notes unavailable")
**Upstream notes, now located:** "Alpine 3.25.1 released", 2026-12-15,
`https://alpinelinux.org/posts/alpine-3.25.1-released/`, with the full aports log at
`https://git.alpinelinux.org/aports/log/?h=v3.25.1`. Upstream calls it "a maintenance release of the 3.25
series". It updates the kernels (linux-lts 7.3.9, linux-rpi 6.18.68), cloud-init 26.2.1 and mdev-conf 4.11.1
(which restores the `/dev/disk/by-partuuid` links), and it fixes U-Boot on the Radxa ROCK 5T. The
action-required items are:
- Radxa ROCK 5T boot media must be rewritten;
- the PostgreSQL **OpenRC init script** no longer creates socket dirs other than `/run/postgresql`;
- **new** PostgreSQL clusters default to peer/scram-sha-256 auth instead of trust.

**None of these reach a container built on the `alpine` base image.** That image has no kernel, no
OpenRC, no cloud-init, no mdev, no U-Boot and no postgresql package.

**What the image actually changes, measured instead of inferred.** I pulled both index digests'
amd64 rootfs from Docker Hub and compared `/lib/apk/db/installed`:

| package | 3.25.0 (`sha256:6944...`) | 3.25.1 (`sha256:deacde40...`) |
|---|---|---|
| alpine-release | 3.25.0-r0 | 3.25.1-r0 |
| apk-tools / libapk | 3.0.11-r0 | **3.0.12-r0** |
| busybox, busybox-binsh, ssl_client | 1.38.0-r9 | 1.38.0-r9 (same) |
| musl, musl-utils | 1.2.6-r7 | 1.2.6-r7 (same) |
| libcrypto3 / libssl3 | 3.5.10-r0 | 3.5.10-r0 (same) |
| ca-certificates-bundle, zlib, alpine-baselayout, alpine-keys, scanelf | same | same |

So the icloud probe runs the **same busybox binary**. Only the package manager changed, and the probe
never calls `apk`. The bench script does call `apk add --no-cache util-linux`, but it has no live
consumer (1.3).

**Root cause of the hold (repo correction, not fixed here):** `check-all-versions.py`'s Alpine
distro-notes fetcher (`ALPINE_POSTS_URL` + the regex `Alpine-[0-9][0-9.\-]*-released\.html`, around
line 3357) scrapes the old URL scheme. The live site now links
`/posts/alpine-3.25.1-released/` (lowercase, directory form). The old form
`/posts/Alpine-3.25.1-released.html` returns **404** (measured 2026-12-18). The fetcher finds no slug,
returns `None` (UNKNOWABLE), and G3 holds. **Every Alpine bump will keep being held until that regex is
fixed.** That is a false-positive hold: this update is genuinely trivial.

### 1.3 The bench member: what consumes it, and is it in scope?
The image is used only by the `DaemonSet/longhorn-v2-bench-loopback` defined in
`kubernetes/apps/storage/longhorn/bench/`. The bench `README.md` says that directory must be kept out
of every kustomization tree. The `storage/longhorn` Kustomization watches only `./app`, and the file is
applied by hand with `kubectl apply -f` during the benchmark in `docs/sops/longhorn-v2-benchmark.md`
(last run 2026-05-01). Live state on 2026-12-18:
- `kubectl get ds -n storage longhorn-v2-bench-loopback` returns NotFound;
- no pods carry `bench=longhorn-v2`;
- the Longhorn setting `v2-data-engine` is `false`.

`plan-generate` refused it correctly: no Deployment, StatefulSet or HelmRelease references the image,
because the only consumer is a manual-apply DaemonSet that does not exist.

**In scope as a file-only leg.** Merging #745 has **zero cluster effect**. Flux never reads the file.
It keeps the versioned bench documentation current, and it closes the Renovate PR, which otherwise
re-raises this group on every Alpine patch. Precedent: `237363cd2` direct-bumped the same file in the
2026-10-24 window. The alternative, closing #745 and adding a Renovate `ignorePaths` for `bench/`, is an
operator choice (section 6). It is not part of this plan.

### 1.4 A stale comment found while reading (repo correction)
The `cronjob.yaml` comment says the probe's busybox features were "Verified on this cluster's busybox
(v1.37.0)". The **current** 3.25.0 image already ships busybox 1.38.0-r9, and its hourly Jobs complete
(`icloud-backup-freshness-29959283` Complete in 19 s), so the comment is stale, not the probe. This plan
does not edit it (PR #746 touches only the image line). Gate 4.3 re-proves the features on 3.25.1.

## 2. Pre-checks

Run from the repo root (`/Volumes/MacOffload/code/cberg-home-nextgen`), zsh, no root.

a) The premises pass:
```bash
.venv/bin/python3 runbooks/plan-premises.py alpine-fleet-3.25.1 --require-premises
# PASS: every premise PASS. A FAIL on premise 1 showing the 3.25.1 string = already applied -> retire the plan, do not run.
# A FAIL on the last premise (bench DaemonSet count != 0) = someone is mid-benchmark -> merge the CronJob leg only, leave #745 for later.
```

b) Both PRs are still open, unchanged and green (network checks belong here, not in premises):
```bash
for p in 746 745; do gh pr view $p --json state,mergeable,files,statusCheckRollup \
  -q '"\(.state) \(.mergeable) files=\([.files[].path]|join(",")) checks=\([.statusCheckRollup[]|.conclusion]|unique|join(","))"'; done
# PASS (one line each):
#   OPEN MERGEABLE files=kubernetes/apps/backup/icloud-backup-freshness/app/cronjob.yaml checks=SUCCESS
#   OPEN MERGEABLE files=kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml checks=SUCCESS
# FAIL: MERGED/CLOSED, a second file, or any non-SUCCESS check -> stop and re-read the PR diff (Renovate may have retargeted).
gh pr diff 746 | grep -c '^+.*alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e$'
# PASS: 1.  FAIL: 0 = the PR now carries a different digest -> re-plan (needs_replan digest-pinned-target).
```

c) The target digest still resolves to the tag on Docker Hub:
```bash
curl -s https://hub.docker.com/v2/repositories/library/alpine/tags/3.25.1 | python3 -c "import sys,json;print(json.load(sys.stdin).get('digest'))"
# PASS: sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
# FAIL: another digest = the tag was re-pushed -> stop; the PR digest is still pullable but the plan's evidence (1.2) no longer describes the tag.
```

d) The probe is healthy right now, so a later failure can be attributed to the change:
```bash
kubectl get jobs -n backup --sort-by=.metadata.creationTimestamp -o custom-columns=N:.metadata.name,C:.status.succeeded | grep icloud-backup-freshness- | tail -3
# PASS: the last 3 rows end in 1 (measured 2026-12-18: 29959163/29959223/29959283 all 1).  FAIL: a recent failed run -> investigate the CIFS mount first (not this plan's cause); do not proceed.
```

e) Timing: do **not** start section 3 between hh:18 and hh:28. The hourly tick at :23 would race the
verification Job, which makes gate 4.4 ambiguous (two pushes).

## 3. Steps

GitOps only. Two squash merges, one per leg, CronJob leg first.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
gh pr merge 746 --squash --delete-branch      # leg 1: icloud-backup-freshness CronJob
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo "MERGED_AT=$MERGED_AT"
gh pr merge 745 --squash --delete-branch      # leg 2: bench file (no cluster effect)
git pull --ff-only
git log -2 --format='%h %s'
# PASS: the two subjects are "fix(container): update docker.io/library/alpine ( 3.25.0 → 3.25.1 ) (#746)" and "fix(container): update alpine ( 3.25.0 → 3.25.1 ) (#745)".
```
The GitHub push webhook triggers Flux. No manual `flux reconcile` is needed.

**Fallback (only if a PR was closed or retargeted and section 2 b failed):** use a direct edit.
Dry-tested on scratch copies on macOS 2026-12-18:
```bash
sed -i '' 's|docker.io/library/alpine:3.25.0@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc|docker.io/library/alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e|' kubernetes/apps/backup/icloud-backup-freshness/app/cronjob.yaml
sed -i '' 's|image: alpine:3.25.0$|image: alpine:3.25.1|' kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml
git diff --stat   # 2 files, 1 insertion(+) 1 deletion(-) each. Resulting lines:
#   98: image: docker.io/library/alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
#   62: image: alpine:3.25.1
git commit --only kubernetes/apps/backup/icloud-backup-freshness/app/cronjob.yaml kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml \
  -m 'fix(container): alpine 3.25.0 -> 3.25.1 (plan alpine-fleet-3.25.1)'
git log -1 --format=%s     # must be YOUR subject (shared-worktree message swap); amend before push if not
git show --stat HEAD       # exactly those 2 files
git push
```

## 4. Verification

**4.1 The CronJob spec carries the target** (wait up to 5 min for the Flux Kustomization):
```bash
for i in $(seq 1 30); do
  IMG=$(kubectl get cronjob icloud-backup-freshness -n backup -o jsonpath='{.spec.jobTemplate.spec.template.spec.containers[0].image}')
  [ "$IMG" = "docker.io/library/alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e" ] && { echo "SPEC_OK"; break; }
  sleep 10
done; [ "$IMG" = "docker.io/library/alpine:3.25.1@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e" ] || echo "SPEC_FAIL: $IMG"
kubectl get kustomization icloud-backup-freshness -n backup
# PASS: SPEC_OK, and READY True at the merge revision.
# FAIL: SPEC_FAIL printing the 3.25.0 string = Flux has not applied (check `flux get kustomizations -n backup`). Do NOT continue to 4.2, because a Job made now runs the OLD image and would pass vacuously.
```

**4.2 Run the probe once on the new image.** Same precedent as `postgres-fleet-18.7-alpine` §4.2: one
Job created from the CronJob template, not Flux-managed, and removed by its own TTL.
```bash
J=alpine3251-probe-$(date -u +%H%M%S); echo "J=$J"
kubectl create job --from=cronjob/icloud-backup-freshness "$J" -n backup
kubectl wait --for=condition=complete "job/$J" -n backup --timeout=300s
# PASS: "job.batch/alpine3251-probe-... condition met" (baseline run time 17-19 s on 3.25.0).
# FAIL: "timed out waiting for the condition". Read the cause:
#   kubectl get pod -n backup -l job-name=$J -o wide   (ErrImagePull = digest not pullable; Error = script failed -> 4.3 logs)
kubectl get pod -n backup -l job-name=$J -o jsonpath='{.items[0].status.containerStatuses[0].imageID}{"\n"}'
# PASS: docker.io/library/alpine@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
# FAIL: ...@sha256:69447917... = the Job ran the OLD image (the spec was not applied when it was created) -> back to 4.1.
```

**4.3 CONTENTS ASSERTION: on the new busybox userland the probe resolved a numeric newest-mtime for BOTH
accounts and pushed.** Measured by the Job log, compared to the 3.25.0 baseline from Job
`icloud-backup-freshness-29959283`: two `account=` lines and one `pushed to pushgateway` line.
```bash
kubectl logs "job/$J" -n backup | grep -c -i -E '^account=(mu|andrea) dir=/icloud-backup/(mu|andrea)/photos newest_mtime=[0-9]+ age_seconds=-?[0-9]+$'
# PASS: 2.  FAIL: 0 or 1. The script hit a FATAL branch ("is not a directory" / "could not determine a numeric
#   newest mtime"), which is how a broken `find -exec +` or `stat -c %Y` in a new busybox would show up. It pushes nothing and exits 1.
kubectl logs "job/$J" -n backup | grep -c -i '^pushed to pushgateway job=icloud-backup-freshness at [0-9]\+$'
# PASS: 1.  FAIL: 0. busybox `wget --post-file` failed (HTTP 400 for an unterminated body, or a DNS/connect error), under set -eu.
PUSHED=$(kubectl logs "job/$J" -n backup | sed -n 's/^pushed to pushgateway job=icloud-backup-freshness at \([0-9]*\)$/\1/p'); echo "PUSHED=$PUSHED"
```

**4.4 The pushed value is what Prometheus now serves.** This proves end-to-end that the new image's push
reached the store the alerts read.
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 &
PF=$!; sleep 3
sleep 60   # one Pushgateway scrape interval
curl -s 'http://localhost:19090/api/v1/query?query=max(icloud_backup_probe_last_success_timestamp_seconds)' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"
curl -s 'http://localhost:19090/api/v1/query?query=count(icloud_backup_newest_file_timestamp_seconds)' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"
# PASS: the first value equals $PUSHED exactly; the second is 2 (mu + andrea; measured 2 on 2026-12-18).
# FAIL: an older timestamp = the push did not land (or the :23 tick ran after it; section 2 e prevents that).
#   EMPTY = the metric is gone. A count of 1 = one account's gauge was dropped by a partial push.
```
CONTROL: metric icloud_backup_probe_last_success_timestamp_seconds — must equal the Job's printed `$PUSHED` (fails on an older value or EMPTY).
CONTROL: metric icloud_backup_newest_file_timestamp_seconds — `count()` must be exactly 2 (one series per account).

**4.5 No probe alert fires:**
```bash
curl -s http://localhost:19090/api/v1/alerts | python3 -c "
import sys,json
a=[x['labels']['alertname'] for x in json.load(sys.stdin)['data']['alerts'] if x['labels']['alertname'].startswith('ICloudBackupFreshness') and x['state']=='firing']
print('FIRING', a) if a else print('NONE')"
kill $PF
# PASS: NONE.  FAIL: FIRING [...]. ProbeJobFailed = a failed Job (4.2 would already have failed). MetricMissing* = a gauge vanished.
```
CONTROL: alertname ICloudBackupFreshnessProbeJobFailed — must not be firing.
CONTROL: alertname ICloudBackupFreshnessProbeStale — must not be firing (it would only fire hours later; this read is a floor, 4.4 is the gate).

**4.6 Bench leg: file-only, with no live object to verify.**
```bash
git show HEAD:kubernetes/apps/storage/longhorn/bench/loopback-daemonset.yaml | grep -c 'image: alpine:3.25.1$'
# PASS: 1.  FAIL: 0 = the #745 merge did not land on main.
kubectl get ds -n storage -l bench=longhorn-v2 -o name | wc -l
# PASS: 0. This confirms there is still no consumer, so no runtime gate is owed. FAIL: >0 = someone applied the bench mid-window.
#   That is outside this plan: the running pods keep their old image until re-applied. Note it in the record.
```

**4.7 The next scheduled run (soft, non-blocking):** the first hourly `icloud-backup-freshness-*` Job after
the merge shows `succeeded=1`. Record it in the morning report if the window has ended by then.

## 5. Rollback

Trigger: any FAIL in 4.1-4.5. The bench leg never needs rollback: it has no cluster effect. Revert it only
if the operator chooses to.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && git pull --ff-only
C=$(git log --format=%h -1 --grep='update docker.io/library/alpine ( 3.25.0 → 3.25.1 )' -- kubernetes/apps/backup/icloud-backup-freshness/app/cronjob.yaml); echo "C=$C"
git revert --no-edit "$C"
git log -1 --format=%s     # must read: Revert "fix(container): update docker.io/library/alpine ( 3.25.0 → 3.25.1 ) (#746)"
git show --stat HEAD       # exactly kubernetes/apps/backup/icloud-backup-freshness/app/cronjob.yaml
git push
REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
```
Confirm the cluster is back:
- rerun the 4.1 loop with the 3.25.0 string
  (`docker.io/library/alpine:3.25.0@sha256:69447917796609cfd4bc55d0e4989e311549510ca3c5ee4eb768e25dce5f78bc`)
  and expect `SPEC_OK`;
- then rerun 4.2-4.4 with a new Job name `alpine3250-rollback-<HHMMSS>`;
- the imageID must read `sha256:69447917...`, 4.3 must print 2 and 1, and 4.4 must match.

The 3.25.0 digest is still on Docker Hub, and with `imagePullPolicy: IfNotPresent` it is cached on the
nodes that ran it today. No state is involved: the probe is read-only on the share and replaces its
Pushgateway group wholesale on its next success.

If rollback also fails 4.3, the cause is the CIFS mount, not the image. Follow the
`ICloudBackupFreshnessProbeJobFailed` description and `docs/sops/storage-safety.md` (read-only
diagnosis only; **no PVC/PV delete**).

## 6. Interference notes

- **Blast radius is one hourly read-only probe.** If it is broken, the iCloud-backup staleness
  detection degrades: the gauges freeze, and `ICloudBackupFreshnessProbeStale` fires after 6 h. No user
  service, gateway, DNS, CNI, Longhorn volume or auth surface is touched. No HA restart, so there is no
  voice-link gate. No reboot.
- **`conflicts_with: talos-linux-1.14.6`:** a node roll evicts the verification Job and remounts the CIFS
  PVC under gates 4.2-4.4.
- **`touches.shared: monitoring`:** 4.4/4.5 read Prometheus. If `kube-prometheus-stack-94.7.1` (sat-attended
  2026-12-26) shares a slot, run this plan **before** it or after its gates are green. That is a run-order
  note, not a conflict.
- **`cifs-icloud-backup-share`:** the same read-only walk as every hourly run (~30 s). It does not compete
  with icloud-docker writers.
- **Execution class:** `risk: low`, `capability_change: false`, `rollback_class: git-revert`, with no HA
  restart and no reboot. Once a reviewer passes it, it should derive AUTO-NIGHT and is SD-10
  pre-approvable. It fits a single nightly slot with ample margin.
- **Bench leg, an operator option rather than plan work:** instead of merging #745, close it and add
  `kubernetes/apps/storage/longhorn/bench/**` to Renovate `ignorePaths`. The cost is that the bench
  manifest goes stale between benchmarks; today Renovate keeps it current. The doc finding F-44304a90
  (the bench SOP is 230 days old) is separate and is not answered here.
- **Repo corrections surfaced (not applied):**
  - (1) the `check-all-versions.py` Alpine post regex (1.2) causes this hold on every Alpine bump;
  - (2) the stale "busybox v1.37.0" comment in `cronjob.yaml` (1.4);
  - (3) `plan-generate` cannot express a file-only fleet member. It refused the bench leg correctly, but
    the coverage group still lists it as a member that needs a plan.
