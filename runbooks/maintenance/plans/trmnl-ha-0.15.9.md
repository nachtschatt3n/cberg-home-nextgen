---
plan_id: trmnl-ha-0.15.9
component: trmnl-ha
pr: 597                               # renovate "0.15.3 -> 0.15.9", OPEN, Flate Render Gate + Flux Local Diff green
kind: image
current: "0.15.3"
target: "0.15.9"
update_type: patch
risk: low                             # stateless screenshot renderer, one Deployment (Recreate), 1Gi PVC holds only regenerable PNG output
est_duration_min: 10
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources: [helmrelease/trmnl-ha, deployment/trmnl-ha, pvc/trmnl-ha-data, httproute/trmnl-ha]
  shared: []
depends_on: []
conflicts_with: [home-assistant-2026.11.3]   # check 4.3 reads HA-dependent logs; do not verify while HA restarts
exclusive: false
security_ref: F-1dcde815
capability_change: false              # six patch releases, all Fixed/Changed log+retry behaviour; no new route, permission, API or exposure
rollback_class: git-revert
finding_refs: [F-1dcde815, F-127a4bdb]
review: ready-for-go@2026-12-01   # plan-reviewer 2026-12-01 (independent reviewer, premises re-run live)
status: vetted
window: null
premises:
  - id: live-image-is-0.15.3
    why: "The plan moves 0.15.3 -> 0.15.9. If live already shows 0.15.9 the work is applied (retire); if anything else, current: is wrong and the plan must be re-planned."
    run: kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.3
  - id: helmrelease-ready
    why: "A Ready=False release means a stuck or rolled-back upgrade; do not stack another bump on it."
    run: kubectl get helmrelease trmnl-ha -n home-automation -o jsonpath='{.status.conditions[0].status}'
    expect_exact: "True"
  - id: strategy-recreate
    why: "RWO Longhorn PVC: a RollingUpdate would Multi-Attach deadlock. Plan time estimate assumes Recreate."
    run: kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: pvc-bound
    why: "The PVC must be Bound before the roll or the new pod sits Pending."
    run: kubectl get pvc trmnl-ha-data -n home-automation -o jsonpath='{.status.phase}'
    expect_exact: Bound
  - id: no-restarts-baseline
    why: "A pod already crash-looping or OOMing before the bump would make the post-bump restart check meaningless (see F-e8348288, 1Gi limit)."
    run: kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].status.containerStatuses[0].restartCount}'
    expect_exact: "0"
sops_refs:
  - docs/sops/application-update.md
generated: "2026-12-01"
---

# trmnl-ha: 0.15.3 -> 0.15.9 (patch; held only because G3 could not fetch release notes)

## 1. Summary & why held

`trmnl-ha` (namespace `home-automation`, bjw-s app-template 5.3.0, `strategy: Recreate`) renders
Home Assistant dashboards to 1-bit PNGs and POSTs them to a TRMNL e-ink display. It holds no
state that matters: `/data` (PVC `trmnl-ha-data`, 1Gi) is regenerable PNG output plus the schedule
config. The updater held the bump because it could not verify upstream release notes.

**Upstream evidence read by the planner** (Renovate PR #597 body, which embeds upstream releases
v0.15.4 .. v0.15.9; the live version is 0.15.3 because 0.15.3 merged via PR #585). Six patch
releases, no breaking-change section, no config/env/schema/storage change:

- 0.15.4 (Changed): a scheduled capture identical to the last one sent is no longer uploaded; the same image is still sent every four hours, Send Now always sends. **Consequence for verification: an unchanged dashboard may log no "Webhook success" for up to four hours.** Check 4.3 is written around this.
- 0.15.5 (Fixed): clearer "screen not delivered" reasons for BYOS (Terminus); fewer HA calls (no more redundant notice-removal on each successful send).
- 0.15.6 (Fixed): BYOS auth-forgotten loop stops retrying every minute; clearer App URL notice.
- 0.15.7 (Fixed): capture skipped while HA restarts (no "starting, please wait" screen); upload retries at 5/15/40 s; graceful stop no longer cuts off an upload or hangs on the browser.
- 0.15.8 (Fixed): failed screenshot returns an error with the reason at once instead of timing out.
- 0.15.9 (Fixed): first BYOS upload after restart updates the existing screen instead of failing 422.

Only the webhook path is configured here (`webhook success: HTTP 200` hourly at :10, schedule
"Energy Dashboard"), so the BYOS fixes are inert; the upload dedup (0.15.4) is the one behaviour
this install can observe. Env and secret (`ACCESS_TOKEN` only) are unchanged by any note.

Registry verified 2026-12-01: `ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.9` exists (digest
`sha256:767754477a3dc59adee7a1b247ffc5547e2e258d46e7bc01c3c538b82f266434`, HTTP 200); 0.15.3 live
imageID digest `sha256:1c67f788fc169c649f6e0dd99d4b2d0c3d75edadf73d61df971805e84c1cd999`.

Vulnerability detail lives on `F-1dcde815` (`security_ref`), not here; the finding names 0.15.3 with
a newer upstream tag available, so the bump is the only remediation (we never rebuild third-party
images). Side note: F-e8348288 records a 1Gi OOMKill on 2026-10-25; the pod has 0 restarts since
2026-11-24 and this bump does not change resources, so memory is watched in check 4.2, not changed.

Risk low; capability_change false. Earned-autonomy history on this component: 0.15.1 / 0.15.2 / 0.15.3 all landed clean.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
git fetch origin main
git show origin/main:kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml | grep -n 'tag:'
# PASS: "tag: 0.15.3". FAIL: 0.15.9 -> already applied, retire plan; anything else -> re-plan.
gh pr view 597 --json state,mergeable,statusCheckRollup -q '.state,.mergeable,([.statusCheckRollup[]|select(.conclusion!="SUCCESS")]|length)'
# PASS: OPEN, MERGEABLE, 0. FAIL: MERGED/CLOSED (retargeted: re-read the PR for the new target) or non-zero.
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:usetrmnl/trmnl-ha-amd64:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json" https://ghcr.io/v2/usetrmnl/trmnl-ha-amd64/manifests/0.15.9 | grep -i '^HTTP'
# PASS: HTTP/2 200. FAIL: 404 (a bare Accept header also 404s; send the full list above).
.venv/bin/python3 runbooks/plan-premises.py trmnl-ha-0.15.9 --require-premises
# Do not start while home-assistant-2026.11.3 is mid-roll (see section 6).
```

## 3. Steps

3.1 Merge PR #597 (it is exactly the one-line tag change; the Flux Local Diff checks passed):
`gh pr merge 597 --squash` (repo convention for Renovate PRs; operator go required for held updates).
Equivalent manual edit if the PR was closed: set `tag: 0.15.9` in
`kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml` line 33, then
`git commit --only kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml -m "fix(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.3 -> 0.15.9 )"`,
`git log -1 --format=%s` (confirm the subject is yours), `git push`.

3.2 Let the Flux webhook reconcile (no manual `flux reconcile`). Expect a ~30-60 s Recreate gap;
the display keeps its last image.

## 4. Verification

1. Live image: `kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'`
   PASS `ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.9`. FAIL prints `...:0.15.3` (reverted / not reconciled).
2. The RUNNING pod is the new generation, stable, not OOMing:
   `kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].status.containerStatuses[0].image}{" "}{.items[0].status.containerStatuses[0].restartCount}{" "}{.items[0].status.containerStatuses[0].lastState.terminated.reason}'`
   PASS image tag 0.15.9, restartCount 0, empty reason; repeat after 10 min, still 0. FAIL: old tag
   (old generation, rollout status alone would not catch this), count rising, or `OOMKilled`.
3. The function that can silently break (capture + upload), asserted on log contents, after at
   least one :10 schedule tick has passed since the new pod started:
   `kubectl logs deploy/trmnl-ha -n home-automation --since=90m | grep -i -c 'Completed: Energy Dashboard'`
   PASS >= 1 (capture + save works). Then
   `kubectl logs deploy/trmnl-ha -n home-automation --since=90m | grep -i -E 'webhook failed|http (4|5)[0-9][0-9]|unauthorized|timeout|Error:' | grep -v -i 'webhook success'`
   PASS: no output. FAIL: any line (auth with `trmnl-ha-secret`, HA navigation, or a regressed upload).
   Upload: because of 0.15.4 dedup, `grep -i -c 'webhook success: http 200'` may legitimately be 0 on an
   unchanged dashboard; the first capture after restart should upload (no previous image). If the count is 0
   and no skip/dedupe line is visible, wait until the 4-hourly forced resend, and only then FAIL.
   (This check was run live against 0.15.3 today: 4 "Completed" + "Webhook success" lines in 6 h, so the grep patterns match real output.)
4. Route: `kubectl get httproute trmnl-ha -n home-automation -o jsonpath='{.status.parents[0].conditions[?(@.type=="Accepted")].status}'`
   PASS `True`.
5. HelmRelease: `kubectl get helmrelease trmnl-ha -n home-automation -o jsonpath='{.status.conditions[0].status}'` PASS `True`.

## 5. Rollback

Nothing forward-only: `/data` holds regenerable PNG output plus schedule config that 0.15.3 (and
0.14.x before it) read from the same PVC. No migration, no appstore pull. Rollback class
git-revert: `git revert <merge-sha-of-PR-597>` (restores `tag: 0.15.3`), commit with
`git commit --only kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml`, check
`git log -1 --format=%s`, push, wait for reconcile, then re-run section 4 expecting tag `0.15.3`.
A revert re-opens F-1dcde815. The HelmRelease also has `upgrade.remediation.strategy: rollback`,
so a failed Helm upgrade reverts itself before any manual step is needed.

## 6. Interference notes

Touches only `home-automation`, no shared infra. It reads Home Assistant at
`home-assistant.home-automation.svc` but does not restart it. Serialize with `home-assistant-2026.11.3`
(declared in `conflicts_with`): HA is down during its Recreate roll, which would give false auth/navigation
failures in check 4.3 (0.15.7 now skips the capture during an HA restart, which would also hide upload
success). Run this plan before or well after HA, never concurrently. No Prometheus reads, so no
`kube-prometheus-stack` conflict. Do not edit or rely on `trmnl-ha-0.15.1` (stale draft from another
session; the live image already passed it). Repo note: held-update detection re-dispatched a planner for
a component whose previous plan targets were two releases behind; the planner brief should carry the
live image, as `current:` here was taken from the cluster.
