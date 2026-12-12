---
plan_id: trmnl-ha-0.15.1
component: trmnl-ha
pr: 547                               # renovate "0.15.0 -> 0.15.1", MERGED 2026-11-19 (main 90fb79ab2)
kind: image
current: "0.15.0"
target: "0.15.1"
update_type: patch
risk: low                             # stateless screenshot renderer, one Deployment (Recreate), 1Gi PVC holds only regenerable PNG output
est_duration_min: 5
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources: [helmrelease/trmnl-ha, deployment/trmnl-ha, pvc/trmnl-ha-data, httproute/trmnl-ha]
  shared: []
depends_on: []
conflicts_with: []
exclusive: false
security_ref: F-d7091b59
capability_change: false              # same-behaviour patch; upstream notes only reword an error message
rollback_class: git-revert
finding_refs: [F-d7091b59]
review: null
status: executed                      # ALREADY LANDED: see section 1. Retire this file in the commit that records the close-out.
window: null
premises:
  - id: live-image-is-0.15.1
    why: "The bump already landed; if the live image is not 0.15.1 this plan's status executed is wrong and it must be re-opened."
    run: kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.1
  - id: helmrelease-ready
    why: "A Ready=False release means the 0.15.1 upgrade rolled back or is stuck."
    run: kubectl get helmrelease trmnl-ha -n home-automation -o jsonpath='{.status.conditions[0].status}'
    expect_exact: "True"
sops_refs:
  - docs/sops/application-update.md
generated: "2026-11-19"
---

# trmnl-ha: 0.15.0 -> 0.15.1 (patch; ALREADY APPLIED, plan is verify-and-retire)

## 1. Summary & why held

`trmnl-ha` (namespace `home-automation`, bjw-s app-template 5.3.0, `strategy: Recreate`) renders
Home Assistant dashboards to 1-bit PNGs for a TRMNL e-ink display. G3 could not verify release
notes, so the bump was classed an unverified update needing an assessed window.

**Finding at planning time (2026-11-19): the bump has already landed.** Renovate PR #547 merged
(`90fb79ab2` on origin/main, `helmrelease.yaml` now `tag: 0.15.1`); the HelmRelease is Ready
(`app-template@5.3.0`), the pod started 02:33Z on `ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.1`
(imageID `sha256:2fc15cc9...`), 0 restarts, and the 07:10Z scheduler run logged
`Webhook success: HTTP 200`. The local checkout's manifest still read 0.15.0 only because it was
not pulled. Re-running this plan against the live cluster would be a no-op, so no editing steps are
given; the status is `executed`.

**Upstream evidence (PR #547 body, upstream release v0.15.1, the release G3 could not fetch itself).**
Single entry under "Changed": the refusal message on port 10000 now also says where to enable
"Show in sidebar" in Home Assistant when TRMNL HA is missing from the sidebar. No behaviour,
config, env, schema or storage change; no breaking-change section. Images published: amd64 and
aarch64 `0.15.1`. Earned-autonomy history: 5 green, 1 revert (the 0.11.1 hop, `fadc0c75b`).

Vulnerability detail is on the finding record `F-d7091b59` (`security_ref`), not here. The finding
named 0.15.0 and a newer upstream tag; the bump is the only remediation (we never rebuild third-party images).

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
git fetch origin main && git show origin/main:kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml | grep -n 'tag:'
# PASS: "tag: 0.15.1". FAIL: 0.15.0 (reverted) -> re-open this plan (status: draft) and re-plan.
.venv/bin/python3 runbooks/plan-premises.py trmnl-ha-0.15.1 --require-premises
```

## 3. Steps

No change to apply. Window agent: confirm section 4, then retire (step 3.1).

3.1 After section 4 passes, delete this file and close the finding record in the same turn:
`runbooks/policy-cli.py finding close F-d7091b59 --commit 90fb79ab2` only once the sweep's next
Trivy pass no longer lists 0.15.0 (the finding is script-owned and may auto-resolve; check first).

## 4. Verification

1. Live image: `kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'`
   PASS `...trmnl-ha-amd64:0.15.1`. FAIL prints `0.15.0` (reverted by Step 0 auto-revert).
2. Running generation, not the old one:
   `kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].status.containerStatuses[0].image}{" "}{.items[0].status.containerStatuses[0].restartCount}'`
   PASS image tag 0.15.1 and restartCount 0 (or stable across two reads 2 min apart). FAIL: old tag, or count rising.
3. The function that could silently break (screenshot + webhook delivery), asserted on contents:
   `kubectl logs deploy/trmnl-ha -n home-automation --since=2h | grep -i -c 'webhook success: http 200'`
   PASS >= 1 (schedules fire at least hourly; 2026-11-19 07:10Z showed one). FAIL: 0, or
   `kubectl logs ... | grep -i -E 'error|timeout|unauthorized'` returning navigation/auth failures
   (HA token in `trmnl-ha-secret` unusable). A 0 with no errors means no schedule fired yet: wait one interval.
4. Route reachable: `kubectl get httproute trmnl-ha -n home-automation -o jsonpath='{.status.parents[0].conditions[?(@.type=="Accepted")].status}'` PASS `True`.

## 5. Rollback

Config-only service, no persistence that 0.15.1 could have written incompatibly (`/data` holds
regenerable PNG output plus the schedule config already readable by 0.15.0 and by 0.14.x, which
ran against the same PVC). Procedure: `git revert 90fb79ab2` (restores `tag: 0.15.0`), commit with
`git commit --only kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml`, check
`git log -1 --format=%s`, push. Confirm with section 4 expecting tag `0.15.0`. Note a revert
re-opens F-d7091b59.

## 6. Interference notes

Touches only `home-automation`; Recreate gives a ~30-60 s render gap (the e-ink display keeps its
last image). Reads HA at `home-assistant.home-automation.svc` but does not restart it. Open
`home-assistant` update PR #508 (2026.11.0 -> .2) is independent; do not run section 4 check 3 while
Home Assistant is restarting (auth/navigation errors would be false failures). No Prometheus reads,
so no `kube-prometheus-stack` conflict.

Repo correction: the local checkout trails origin/main when the planner runs; the planner brief
(`current: 0.15.0`) was stale by the time it was dispatched. Held-update detection should re-read
origin/main before dispatching a planner.
