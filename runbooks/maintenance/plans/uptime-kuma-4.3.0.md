---
plan_id: uptime-kuma-4.3.0
component: uptime-kuma
pr: 793                               # Renovate, OPEN, MERGEABLE, 3/3 checks SUCCESS, helmrelease.yaml +1 -1 (read 2026-12-30)
kind: chart
current: "4.2.0"
target: "4.3.0"
update_type: minor
risk: low                             # with our values only the helm.sh/chart label changes; the pod is not replaced (section 1.2)
est_duration_min: 15                  # baseline 3, merge + reconcile 5, gates 4, margin 3
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:
    - helmrelease/uptime-kuma         # spec.chart.spec.version, one line
    - deployment/uptime-kuma          # metadata label only; spec unchanged, pod not replaced (gated by V2)
    - service/uptime-kuma             # metadata label only; spec unchanged
    - pvc/kuma-monitoring-config      # not changed; holds the Kuma SQLite database
  shared: [monitoring]                # V4 reads Prometheus. No Gateway, Authentik, Longhorn or CIFS change
depends_on: []
conflicts_with:                       # window-level conflicts only; both directions are enforced by the scheduler
  - helm-drift-detection              # why: edits the same HelmRelease, and its gate requires that no other Helm upgrade runs
exclusive: false
security_ref: null
capability_change: false              # the only new chart feature (an optional HTTPRoute) is off by default and stays off
rollback_class: git-revert            # image pinned in our values, same tag before and after: no new app version, no database migration
finding_refs: [F-2f426600]            # sweep version row "uptime-kuma: chart 4.2.0 -> 4.3.0"
status: draft
window: null
premises:
  - id: kuma-live-chart
    why: "Upgrade and rollback both start from chart 4.2.0. 4.3.0 means it is already applied: report and retire, do not run."
    run: kubectl get helmrelease uptime-kuma -n monitoring -o jsonpath='{.status.history[0].chartVersion}'
    expect_exact: "4.2.0"
  - id: kuma-repo-chart-pin
    why: "PR 793 edits exactly this line. 0 means the pin moved and the PR diff is out of date."
    run: "grep -c '^      version: 4.2.0$' kubernetes/apps/monitoring/uptime-kuma/app/helmrelease.yaml"
    expect_exact: "1"
  - id: kuma-image-pinned-in-values
    why: >-
      git-revert is safe only because our values pin the app image, so the chart cannot move it. 0 means the tag changed or the
      pin is gone (the chart would then fall back to its own default tag): re-derive section 1.2 first.
    run: "grep -c 'tag: 2.5.13-slim-rootless' kubernetes/apps/monitoring/uptime-kuma/app/helmrelease.yaml"
    expect_exact: "1"
  - id: kuma-live-image
    why: "The render diff in section 1.2 used this image. A different live image means git and cluster disagree."
    run: kubectl get deploy uptime-kuma -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "louislam/uptime-kuma:2.5.13-slim-rootless"
  - id: kuma-chart-httproute-not-enabled
    why: >-
      The chart's new HTTPRoute would have the same name as our own route and would point at the Kuma Service instead of the
      Authentik outpost. The plan relies on that option being absent from our values.
    run: "grep -c 'httpRoute:' kubernetes/apps/monitoring/uptime-kuma/app/helmrelease.yaml"
    expect_exact: "0"
  - id: kuma-route-backends-are-the-outpost
    why: "Baseline for V2: both rules of the live route go to the Authentik outpost."
    run: kubectl get httproute uptime-kuma -n monitoring -o jsonpath='{.spec.rules[*].backendRefs[*].name}'
    expect_exact: "ak-outpost-uptime-kuma-forward-auth ak-outpost-uptime-kuma-forward-auth"
  - id: kuma-hr-ready
    why: "A release that is failing before the change makes a later failure unattributable."
    run: kubectl get helmrelease uptime-kuma -n monitoring -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: kuma-pod-ready
    why: "The section 2 baseline needs one running pod. Empty output (none ready) also fails."
    run: kubectl get deploy uptime-kuma -n monitoring -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: kuma-strategy-recreate
    why: "If the pod is replaced after all, Recreate keeps the RWO volume from blocking the new pod."
    run: kubectl get deploy uptime-kuma -n monitoring -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: kuma-chart-repo-ready
    why: "Flux fetches chart 4.3.0 from this repository."
    run: kubectl get helmrepository dirsigler -n flux-system -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/uptime-kuma-cli.md
  - docs/sops/auto-update.md
generated: "2026-12-30"
needs_replan: "premise-fail: kuma-image-pinned-in-values: got '0', want exactly '1'; kuma-live-image: got 'louislam/uptime-kuma:2.5.14-slim-rootless', want exactly 'louislam/uptime-kuma:2.5.13"
needs_replan_since: "2027-01-02"
---

# uptime-kuma chart 4.2.0 -> 4.3.0

## 1. Summary & why held

The Helm chart for Uptime Kuma gets one new optional feature, which we do not use. With our values the upgrade changes one label
on two objects. Kuma itself keeps version 2.5.13, its pod keeps running and its database is not touched.

**Why it was held.** Neither reason is a breaking change:

1. Gate `breaking-unverified`: the release notes hold only the chart description, so there was nothing to check.
2. Earned autonomy could not cover for that: the ledger reads 7 green / 1 revert in 90 days, and 0 reverts are needed.

### 1.1 What upstream changed (read 2026-12-30)

- `uptime-kuma-4.3.0` was published 2026-12-24T20:42:39Z, is not a prerelease, and is the newest version in the chart repository.
- The comparison of the two tags holds one feature, "feat: Add Gateway API HTTPRoute support": "Disabled by default".
- Both packaged charts were downloaded and compared. Changed: `Chart.yaml` (version), README, `NOTES.txt`, `values.yaml` (new
  `httpRoute` block, `enabled: false`). Added: `templates/httproute.yaml` and its test. All other templates are identical.
- `appVersion` is 2.5.0 in both charts.

### 1.2 What changes for us

`helm template` with our `spec.values`, 4.2.0 against 4.3.0:

- Same set of objects. The only differing line is `helm.sh/chart: uptime-kuma-4.2.0` -> `4.3.0`, on the Service, the Deployment and
  the chart's test pod (a Helm test hook, which Flux does not run here).
- Deployment `spec` (pod template included) and Service `spec` are identical, so Kubernetes has no reason to replace the pod.
- **No database migration.** Kuma migrates its SQLite database when a new app version starts. Our values pin the image at
  `2.5.13-slim-rootless`, so the app version does not move. This is what makes `rollback_class: git-revert` correct.

**Do not enable the new `httpRoute` option.** Our own `app/httproute.yaml` sends all traffic to the Authentik outpost. The chart's
route has the same name and by default points straight at the Kuma Service. This plan leaves the option out.

### 1.3 The one revert in the ledger was not an Uptime Kuma fault

- Ledger row 36: image 2.5.6, PR #329, `reverted`, 2026-10-12. The merge is `37e36d1bc`, the revert `8226aa3d0`.
- That nightly's Step 0 merged 17 PRs as one batch. The health gate failed and the engine reverted all 17. The `window_runs` note
  names the cause: the otel-operator chart 0.24.3 blocked its own access to the API server, plus a brief postgres restart.
  Uptime Kuma is not named.
- The same version 2.5.6 landed the same day (PR #336, `1c319ce6d`, green), followed by six more green updates up to 2.5.13.

This plan runs the chart as its own change with gates that read only Uptime Kuma, so an unrelated failure cannot revert it.

The revert leaves the 90-day ledger window on 2027-01-10. After that, Step 0 may land PR 793 by itself. The premise
`kuma-live-chart` then fails with 4.3.0: retire this plan.

### 1.4 Live baseline (2026-12-30)

- One pod, 0 restarts, running since 2026-12-18. Deployment generation 29. Newest Longhorn backup of the volume 2026-12-29T23:00Z.
- 73 monitors, 6 of them paused (30, 58, 71, 73, 83, 84). Prometheus holds 67 `monitor_status` series, because Kuma exports only
  active monitors.
- **Monitor 73 is paused on purpose until January 2027 and must stay paused.**
- **AutoKuma is already failing.** It has logged `EngineIO Error` on every sync since 2026-12-19T09:32Z. This upgrade neither
  causes nor fixes that, so AutoKuma health is not a gate here. It manages one object, the group `GitOps (AutoKuma)`; the other 72
  monitors exist only in Kuma's database.

## 2. Pre-checks

Run from the repo root, in one shell that stays open until section 4 is done. Any mismatch is a STOP: change nothing and report.

1. `.venv/bin/python3 runbooks/plan-premises.py uptime-kuma-4.3.0 --require-premises` prints only PASS.
2. The PR is still the one-line change, and its checks are green:

   ```bash
   gh pr view 793 --json state,mergeable,title,files,statusCheckRollup --jq '.state, .mergeable, .title, (.files[]|"\(.path) +\(.additions) -\(.deletions)"), (.statusCheckRollup[]|"\(.name) \(.conclusion)")'
   ```

   Expected: `OPEN`, `MERGEABLE`, a title ending in `( 4.2.0 → 4.3.0 )`, one file with `+1 -1`, three `SUCCESS` lines. A higher
   target in the title means Renovate moved it: re-plan.
3. Take the baseline. The files hold device names and addresses, so they stay in a temporary directory and never go into git.

   ```bash
   W=$(mktemp -d); echo "$W"
   snap() {
     { kubectl get deploy uptime-kuma -n monitoring -o jsonpath='gen={.metadata.generation}{"\n"}spec={.spec}{"\n"}'
       kubectl get pods -n monitoring -l app.kubernetes.io/name=uptime-kuma -o jsonpath='{range .items[*]}pod={.metadata.uid} restarts={.status.containerStatuses[0].restartCount}{"\n"}{end}'
       kubectl get svc uptime-kuma -n monitoring -o jsonpath='svc={.spec}{"\n"}'
       kubectl get httproute uptime-kuma -n monitoring -o jsonpath='route={.metadata.uid} {.spec}{"\n"}'
     } > "$1.k8s"
     runbooks/kuma.sh --format json monitor list | python3 -c 'import json, sys; d = json.load(sys.stdin); print("\n".join("%s %s %s" % (m["id"], "active" if m["active"] else "PAUSED", json.dumps(m, sort_keys=True)) for m in sorted(d.values() if isinstance(d, dict) else d, key=lambda m: m["id"])))' > "$1.monitors"
     echo "monitors=$(grep -c . "$1.monitors") paused=$(grep -c "^[0-9]* PAUSED" "$1.monitors") k8s-lines=$(grep -c . "$1.k8s")"
     grep -o "^73 [a-zA-Z]*" "$1.monitors"
   }
   snap "$W/before"
   ```

   Expected on 2026-12-30: `monitors=73 paused=6 k8s-lines=5` and `73 PAUSED`. Other monitor counts are fine if somebody added or
   paused one since. STOP if `monitors=0`, if `k8s-lines` is not 5, or if 73 is not `PAUSED`.

No alert silence is needed, because the pod is not expected to restart.

## 3. Steps

1. Merge the PR. Do not hand-edit the version.

   ```bash
   gh pr merge 793 --squash --subject "feat(helm): update uptime-kuma ( 4.2.0 → 4.3.0 ) (#793)"
   MERGE_SHA=$(gh pr view 793 --json mergeCommit --jq .mergeCommit.oid); echo "$MERGE_SHA"
   git pull --rebase --autostash origin main
   git show --stat --format=%s "$MERGE_SHA"     # one file: uptime-kuma/app/helmrelease.yaml, 1 insertion, 1 deletion
   ```

   If the merge is refused, STOP and report. Do not work around it.
2. Flux reconciles from the webhook. Wait until the release runs the new chart:

   ```bash
   for i in $(seq 1 60); do [ "$(kubectl get helmrelease uptime-kuma -n monitoring -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}')" = "4.3.0 deployed" ] && break; sleep 10; done
   ```

3. Run section 4.

## 4. Verification

A failed gate goes to section 5. "Could not measure" (API, Kuma login or Prometheus not answering) is not a failure: retry, then
report it as unknown without reverting.

- **V1 the new chart is deployed.**

  ```bash
  kubectl get helmrelease uptime-kuma -n monitoring -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} ready={.status.conditions[?(@.type=="Ready")].status}{"\n"}'
  kubectl get deploy,svc uptime-kuma -n monitoring -o jsonpath='{range .items[*]}{.kind} {.metadata.labels.helm\.sh/chart}{"\n"}{end}'
  ```

  PASS: `4.3.0 deployed ready=True`, then `Deployment uptime-kuma-4.3.0` and `Service uptime-kuma-4.3.0`. FAIL: a `failed` status or
  `ready=False`. Still `4.2.0` with no failed attempt means Flux did not try yet: report it, do not revert.

- **V2 nothing but the label changed.** Same pod, same Deployment, Service and route:

  ```bash
  snap "$W/after"
  diff "$W/before.k8s" "$W/after.k8s" && echo K8S-SAME
  ```

  PASS: `K8S-SAME`. On a difference, read which line it is:
  - `route=`: FAIL. The public route must keep both backends on the Authentik outpost.
  - `spec=` or `svc=`: FAIL, with one exception. If the only difference is the old `kubectl.kubernetes.io/restartedAt` annotation
    disappearing, the pod was replaced once and that is harmless. Continue with V3 and V4 once it is Ready.
  - only `pod=`: the pod moved or restarted without a spec change, so the chart did not cause it. Do not revert; continue with V3
    and V4 and report it.

- **V3 the monitors are intact and 73 is still paused.**

  ```bash
  diff "$W/before.monitors" "$W/after.monitors" >/dev/null && echo MONITORS-SAME
  grep -o "^73 [a-zA-Z]*" "$W/after.monitors"
  sed 's/^73 PAUSED/73 active/' "$W/after.monitors" | diff "$W/before.monitors" - >/dev/null || echo CONTROL-OK
  ```

  CONTENTS ASSERTION: every monitor keeps its full definition and its paused or active state — measured by `runbooks/kuma.sh monitor
  list`, compared to the baseline from section 2. PASS: `MONITORS-SAME`, `73 PAUSED`, `CONTROL-OK`. The last line proves that the
  comparison notices a resumed monitor 73. An empty Kuma would print neither of the first two lines.

  If only 73 changed to active, pause it again with `runbooks/kuma.sh monitor pause 73` and report it. That is not a reason to revert.

- **V4 Prometheus still receives the monitors.** Run at least 2 minutes after V1 passes:

  ```bash
  kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19097:9090 >/dev/null 2>&1 & PF=$!; sleep 3
  for q in 'up{job="uptime-kuma"}' 'count(monitor_status)' 'time() - max(timestamp(monitor_status))' 'ALERTS{alertname="KumaMonitorMetricsAbsent"}'; do curl -s -G http://127.0.0.1:19097/api/v1/query --data-urlencode "query=$q" | python3 -c 'import sys,json; print([x["value"][1] for x in json.load(sys.stdin)["data"]["result"]])'; done; kill $PF 2>/dev/null
  grep -c '^[0-9]* active' "$W/after.monitors"
  ```

  PASS: `['1']`; then a count equal to the last line (67 on 2026-12-30); then an age below 60 seconds; then `[]`. FAIL: `['0']`, a
  lower count or an empty second list on two reads one minute apart.

  CONTROL: metric up — target job="uptime-kuma" is 1
  CONTROL: metric monitor_status — series count equals the number of active monitors, newest sample under 60 seconds old
  CONTROL: alertname KumaMonitorMetricsAbsent — not firing

  `KumaMonitorDown` is not a gate: it reports the watched devices, not this upgrade.

When all gates pass, delete the baseline with `rm -r "$W"`. F-2f426600 should close on the next sweep. Retire this file per
`plans/README.md`.

## 5. Rollback

Nothing here is forward-only: same app version, no database migration, no volume change.

1. ```bash
   git pull --rebase --autostash origin main
   MERGE_SHA=$(gh pr view 793 --json mergeCommit --jq .mergeCommit.oid); echo "$MERGE_SHA"
   git revert --no-edit "$MERGE_SHA"
   git show --stat HEAD      # only uptime-kuma/app/helmrelease.yaml, and the subject is this revert
   git push origin main
   ```

2. Wait with the loop of section 3 step 2, using `4.2.0 deployed`. Then run V1 expecting 4.2.0, and V2 to V4 against the same baseline.
3. If the upgrade failed, the git revert is still needed; otherwise Flux tries 4.3.0 again.
4. If monitors are missing after the revert, STOP and tell the operator. This change does not write to the database, so the cause
   is something else. The nightly Longhorn backup of `kuma-monitoring-config` is the restore source (`docs/sops/backup.md`), and a
   restore is the operator's decision.

## 6. Interference notes

- **Downtime:** none expected. If the pod is replaced after all, monitoring by Kuma pauses until the new pod is ready.
- **`helm-drift-detection` is the only conflict.** It edits every HelmRelease, this one included, and its gate requires that no
  other Helm upgrade runs. Its own `conflicts_with` does not list this plan; one side is enough for the scheduler.
- **Run order, not a conflict:** do not run it while Prometheus (`kube-prometheus-stack-96.11.0`) or the Flux controllers
  (`flux-fleet-0.65.0`) are restarting. V4 reads the first, step 3.2 needs the second. `app-template-5.4.0` changes AutoKuma's
  release, not this one. `authentik-2026.11.0` rolls the outpost in front of Kuma, which no gate here uses.
- **Take the baseline right before the merge.** Any plan that restarts nodes or moves pods in between makes V2 show a new pod.
- **Not part of this plan:** the `env:` block in our values has no effect, because this chart reads `podEnv`. Correcting it would
  replace the pod and change its settings. Leave it alone here.
