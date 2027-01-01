---
plan_id: sure-0.7.7
component: sure
pr: 653
kind: chart
current: "0.7.6"
target: "0.7.7"
update_type: patch
risk: low                         # the rendered diff with our values is two metadata labels; no pod template changes (section 1.1)
est_duration_min: 20              # 4 pre-checks, 4 merge + Helm upgrade + no-op migrate Job, up to 8 schedule tick wait, 4 rollback budget
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/sure
    - service/sure                # labels only
    - deployment/sure-web         # labels only, no roll expected
    - deployment/sure-worker      # labels only, no roll expected
    - job/sure-migrate            # post-upgrade hook, runs db:prepare with the unchanged image: nothing pending
  shared: []                      # no gateway, DNS, auth, storage or shared-DB change; sure-pg and sure-redis are separate HelmReleases and are not edited
depends_on: []
conflicts_with: []                # none at window level. Run order against redis-fleet-8.12.2 and app-template-5.4.0: section 6
exclusive: false
capability_change: false          # same app image (our own pinned build), same env, same routes; the new chart options are all for Pipelock, which we do not deploy
rollback_class: git-revert        # no schema step: the migrate Job runs the image whose migrations are already applied (section 1.1)
security_ref: null
finding_refs: [F-adff57e0]        # version row "sure: chart 0.7.6 -> 0.7.7 (patch)"
status: draft
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-30"
premises:
  - id: pin-is-current-in-git
    why: The plan changes this one line. If main no longer pins 0.7.6, the plan is stale or already done.
    run: git show origin/main:kubernetes/apps/office/sure/app/helmrelease.yaml | grep -c '^      version. 0\.7\.6$'
    expect_exact: "1"
  - id: live-chart-is-current
    why: The rollback target is the release that runs now, and it must be healthy before the start.
    run: kubectl get helmrelease sure -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "0.7.6 deployed True"
  - id: pipelock-not-configured
    why: Every template change in 0.7.7 sits behind Pipelock. The label-only claim holds only while our values do not mention it.
    run: git show origin/main:kubernetes/apps/office/sure/app/helmrelease.yaml | grep -ci pipelock
    expect_exact: "0"
  - id: pipelock-not-running
    why: Same claim, read from the cluster.
    run: kubectl get deploy -n office -o name | grep -c -i pipelock
    expect_exact: "0"
  - id: four-deployments-ready
    why: The schedule gate needs the worker, redis and postgres. Do not start on an unhealthy app.
    run: kubectl get deploy sure-web sure-worker sure-redis sure-pg -n office -o jsonpath='{.items[*].status.readyReplicas}'
    expect_exact: "1 1 1 1"
  - id: app-answers
    why: The health page is the before/after reference for the web pod.
    run: kubectl get --raw /api/v1/namespaces/office/services/sure:80/proxy/up
    expect_contains: "background-color: green"
  - id: no-migrate-job-left-over
    why: A leftover sure-migrate Job means an earlier upgrade hook failed (the hook deletes it on success).
    run: kubectl get jobs -n office -o name | grep -c sure-migrate
    expect_exact: "0"
needs_replan: "channel-unresolved: channel-unresolved: coverage could not confirm 0.7.8 is the stable-channel head"
needs_replan_since: "2027-01-01"
---

# Sure Helm chart 0.7.6 -> 0.7.7

## 1. Summary & why held

One-line chart bump in `kubernetes/apps/office/sure/app/helmrelease.yaml` (Renovate PR #653). The app image is our
own build (`ghcr.io/nachtschatt3n/sure`), pinned by `values.image.tag`, and does not move.

**Why it was held:** gate `breaking-unverified`: the engine could not read release notes for this chart. The
component also has no earned autonomy (1 green, 2 reverts in 90 days; it needs 3 green and 0 reverts).

The upstream release for this chart (`v2026.11.30`, alias `v0.7.7`) does say "This release includes database
migrations". That is about the **app image**, which we do not take from the chart. It does not apply to this bump.

### 1.1 What the chart changes for us (measured 2026-12-30)

Both charts were pulled from the upstream repository and rendered with our values (`helm template --is-upgrade`).

| Question | Result |
|---|---|
| Rendered difference | Only `helm.sh/chart` and `app.kubernetes.io/version`, in the metadata of the Service, both Deployments, the migrate Job and the (unused) test Pod |
| `spec` of both Deployments and of the Job | Identical in 0.7.6 and 0.7.7. They also equal the live release manifest, apart from our two `wait-for-*` init containers, which our post-renderer adds |
| Pod roll | None expected: the changed labels are not in the pod templates |
| Template changes in the chart | All in the Pipelock files and helpers. Pipelock is optional and we do not enable it |
| `appVersion` 0.7.6 -> 2026.11.30 | Upstream moved to calendar versions. For us it is label text only |
| Migrate Job | Every upgrade runs `rake db:prepare` with the pinned image. Live DB and image both have 496 migrations, so nothing is pending |

### 1.2 The two earlier reverts were not caused by this chart

Both were the bump 0.7.4 -> 0.7.5, taken back as part of a whole nightly batch:

- **2026-10-08** (PR #251): 11 PRs reverted. Culprit: the pgvector PR #238, which changed Jobs whose template is immutable.
- **2026-10-12** (PR #321): 17 PRs reverted. Culprit: the `opentelemetry-kube-stack` chart, whose new NetworkPolicy cut its operator off from the API server; a postgres roll added noise.

The same 0.7.5 bump then went in alone on 2026-10-12 (`8d47e179c`) and stayed, and 0.7.6 landed green on
2026-11-02. Sources: `window_runs` and `component_autonomy`.

### 1.3 The trap this plan checks for

Sure's recurring jobs, bank sync included, exist only in the `cron_jobs:default` set in `sure-redis`, which keeps
nothing on disk. The worker writes them only when it starts. If redis restarts and the worker does not, the
schedule is empty while every probe is green. This bump touches neither pod, so the risk is small, but V3 reads
the schedule itself and waits for a real tick, so an empty schedule cannot pass.

## 2. Pre-checks

Run sections 2 to 5 in one zsh or bash shell. Load the helpers first (read-only):

```bash
rq() { kubectl exec -n office deploy/sure-redis -- sh -c "$1" | tr -d '\r'; }
sched() { rq 'for j in $(redis-cli smembers cron_jobs:default | sort); do echo "$j|$(redis-cli hget $j cron)|$(redis-cli hget $j status)"; done'; }
hashes() { kubectl get pods -n office -l app.kubernetes.io/instance=sure -o jsonpath='{range .items[*]}{.metadata.labels.app\.kubernetes\.io/component}{" "}{.metadata.labels.pod-template-hash}{"\n"}{end}' | grep -e '^web ' -e '^worker ' | sort; }
migs() { kubectl exec -n office deploy/sure-pg -- sh -c 'psql -U "$POSTGRES_USER" -d "${POSTGRES_DB:-sure}" -Atc "select count(*), max(version) from schema_migrations"'; }
hr() { kubectl get helmrelease sure -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.conditions[?(@.type=="Ready")].status}'; }
sched_gate() {   # $1 = "YYYY-MM-DD HH:MM:SS" in UTC; needs a schedule equal to the baseline AND a tick after $1
  sched > /tmp/sure-0.7.7-sched-after
  [ -s /tmp/sure-0.7.7-sched-base ] && diff /tmp/sure-0.7.7-sched-base /tmp/sure-0.7.7-sched-after && echo SCHEDULE-SAME || { echo SCHEDULE-FAIL; return 1; }
  for i in $(seq 1 24); do
    LAST=$(rq 'redis-cli hget cron_job:default:process_financekit_inbox last_enqueue_time')
    [[ -n "$LAST" && "$LAST" > "$1" ]] && { echo "TICK-OK $LAST"; return 0; }
    sleep 20
  done
  echo "TICK-FAIL last=$LAST want>$1"; return 1
}
```

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py sure-0.7.7 --require-premises` exits 0.
2. The PR still changes only this line, and is green:
   ```bash
   gh pr view 653 --json state,mergeable --jq '.state+" "+.mergeable'      # OPEN MERGEABLE
   gh pr diff 653 | grep -E '^[+-] '                                        # exactly: -version: 0.7.6 / +version: 0.7.7
   gh pr checks 653                                                         # Flate Render Gate: pass
   ```
   Any other version or a second changed line: STOP, the plan was not reviewed for it.
3. The published chart is still the reviewed file:
   ```bash
   D=$(mktemp -d); helm pull sure --repo https://we-promise.github.io/sure --version 0.7.7 -d "$D"; shasum -a 256 "$D/sure-0.7.7.tgz"
   ```
   Expect `2ed66a385df84c6ccceeb86f3669df43907ad9f48e7e0b21e29f1a1b7c32a89f`. Anything else: STOP, render and compare again.
4. Baselines:
   ```bash
   sched | tee /tmp/sure-0.7.7-sched-base; wc -l < /tmp/sure-0.7.7-sched-base
   hashes | tee /tmp/sure-0.7.7-hash-base
   migs   | tee /tmp/sure-0.7.7-migs-base
   grep -c '^cron_job:default:sync_all_accounts|.*|enabled$' /tmp/sure-0.7.7-sched-base     # 1
   ```
   On 2026-12-30: 17 schedule lines, one `web` and one `worker` line, `496|20261116120000`.
   Fewer than 17 lines, or no enabled `sync_all_accounts`: STOP. The schedule is already damaged; repair it first
   (section 5, "Schedule repair") and take the baseline again.

## 3. Steps

1. Merge and record the commit:
   ```bash
   gh pr merge 653 --squash
   git fetch origin main
   SHA=$(gh pr view 653 --json mergeCommit --jq .mergeCommit.oid); echo "$SHA"
   git show --stat "$SHA"        # one file, 1 insertion, 1 deletion
   ```
   Flux applies it through the webhook. Do not reconcile by hand.
2. Wait for the new release, up to 10 min:
   ```bash
   OK=no
   for i in $(seq 1 60); do [ "$(hr)" = "0.7.7 deployed True" ] && { OK=yes; break; }; sleep 10; done
   echo "CHART-APPLIED: $OK ($(hr))"
   T1=$(kubectl get helmrelease sure -n office -o jsonpath='{.status.history[0].lastDeployed}' | tr 'T' ' ' | tr -d 'Z'); echo "$T1"
   ```
   `no`: go to section 5.

## 4. Verification

- **V1 release:** step 3.2 printed `CHART-APPLIED: yes`. Helm waits for the migrate Job, so a failed Job shows here
  as not `deployed`. If Flux rolls back by itself, the first field reads `0.7.6` again and the check stays `no`.
- **V2 no roll, no migration:**
  ```bash
  hashes | diff /tmp/sure-0.7.7-hash-base - && echo TEMPLATES-SAME
  migs   | diff /tmp/sure-0.7.7-migs-base - && echo MIGRATIONS-SAME
  ```
  PASS: both lines print. A changed hash means the pods rolled, so section 1.1 was wrong: continue with V3, which
  decides, and record it. A changed migration count means the schema moved: do NOT revert, report it.
- **V3 schedule complete and running:**
  ```bash
  sched_gate "$T1"; echo "rc=$?"
  kubectl logs -n office deploy/sure-worker -c sidekiq --since=10m | grep -c 'Performed FinancekitInboxJob'     # 1 or more
  ```
  PASS: `SCHEDULE-SAME`, `TICK-OK` with a time after the upgrade, `rc=0`. The job runs every 5 minutes, so allow up
  to 8 min. Tested 2026-12-30: a missing entry and an empty baseline both give `SCHEDULE-FAIL`, and a time
  with no later tick gives `TICK-FAIL`, each with rc 1. Print only the count from the log, never its lines.
  On FAIL use "Schedule repair" in section 5, not the revert.
- **V4 app and pods:**
  ```bash
  kubectl get --raw /api/v1/namespaces/office/services/sure:80/proxy/up | grep -c 'background-color: green'     # 1
  kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=sum(kube_pod_status_ready%7Bnamespace%3D%22office%22%2Cpod%3D~%22sure-(web%7Cworker%7Credis%7Cpg)-.%2A%22%2Ccondition%3D%22true%22%7D)'
  kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query?query=ALERTS%7Balertname%3D~%22Sure.%2A%22%2Calertstate%3D%22firing%22%7D'
  ```
  PASS: `1`, value `"4"`, and an empty `result` for the alerts.

CONTENTS ASSERTION: Sure's recurring schedule, bank sync included, is complete and firing after the upgrade - measured by `sched_gate`, compared to the pre-check 4 baseline and to the upgrade time.
CONTROL: metric kube_pod_status_ready - V4 reads exactly 4 ready Sure pods
CONTROL: alertname SurePodNotReady - V4 asserts it is not firing
CONTROL: alertname SurePodCrashLooping - V4 asserts it is not firing

**Later the same day (does not hold the window):** the daily bank sync is due at 02:22 UTC. After the next run,
`rq 'redis-cli hget cron_job:default:sync_all_accounts last_enqueue_time'` must show a time after `$T1`.

**Close-out:** F-adff57e0 closes by itself on the next version check.

## 5. Rollback

**Revert** for a FAIL in V1, or in V4 when the cause is the new release:

1. ```bash
   git pull --ff-only origin main
   git revert --no-edit "$SHA"
   git show --stat HEAD          # only kubernetes/apps/office/sure/app/helmrelease.yaml
   git push origin main
   ```
   If the pull is refused because of other local work, resolve that first; never reset the shared worktree.
2. Wait until `hr` prints `0.7.6 deployed True` (same loop as step 3.2).
3. Confirm with `sched_gate "$(date -u '+%Y-%m-%d %H:%M:%S')"`, V2 and V4.

No database restore belongs to this rollback, because no migration runs.

**Schedule repair** for a FAIL in V3. A chart revert does not bring a lost schedule back; only a worker start does:

1. Wait until no job is running. Every number must be 0:
   ```bash
   rq 'for p in $(redis-cli smembers processes); do redis-cli hget $p busy; done'
   ```
2. ```bash
   kubectl rollout restart deploy/sure-worker -n office
   kubectl rollout status deploy/sure-worker -n office --timeout=300s
   ```
3. Run `sched_gate` with the current UTC time. Still failing: revert the chart, then report to the operator that bank sync is not scheduled.

## 6. Interference notes

- **`redis-fleet-8.12.2`** replaces the redis that holds the schedule and restarts `sure-worker` (its leg 7). The
  two can share a window, one after the other. Never start this plan between the redis swap and the worker
  restart: the baseline would be empty (pre-check 4 stops on that). If redis-fleet runs later, it takes its own baseline.
- **`app-template-5.4.0`** edits the `sure-redis` and `sure-pg` HelmReleases. `sure` depends on both, so Flux
  delays this upgrade while either is not Ready. Finish one plan before starting the other.
- No user-visible downtime is expected.
- `sure` is pinned to the exact version 0.7.7. The newer `0.7.7-hotfix.1` chart renders the same with our values, apart from the two version labels, so nothing is lost by not taking it.
