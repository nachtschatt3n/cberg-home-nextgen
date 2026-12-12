---
plan_id: uptime-kuma-2.5.12
component: uptime-kuma
pr: 548                               # Renovate PR, merged as f3e8d8e56 on 2026-11-19 03:32 +0100 (nightly Step 0)
kind: image
current: "2.5.11-slim-rootless"
target: "2.5.12-slim-rootless"
update_type: patch
risk: low
est_duration_min: 10
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources: [helmrelease/uptime-kuma, deployment/uptime-kuma, service/uptime-kuma, httproute/uptime-kuma, pvc/kuma-monitoring-config, servicemonitor/uptime-kuma]
  shared: [monitoring]                # uptime-kuma is the probe source for the kuma-endpoint-availability SLO and the Kuma* alerts
depends_on: []
conflicts_with:
  - kube-prometheus-stack-93.3.0      # V3/V4 read Prometheus; its operator/Prometheus roll would blind the verification
exclusive: false
security_ref: F-af265031
capability_change: false
rollback_class: git-revert
finding_refs: [F-af265031]
review: null
status: executed
window: null
premises:
  - id: live-image-is-2-5-12
    why: "Plan records that the bump already landed; any other live tag means it did not and the plan must be re-vetted."
    run: kubectl get deploy -n monitoring uptime-kuma -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: louislam/uptime-kuma:2.5.12-slim-rootless
generated: 2026-11-19
---

# uptime-kuma 2.5.11-slim-rootless -> 2.5.12-slim-rootless

## 1. Summary & why held

Held by gate G3 (release notes could not be verified), earned-autonomy record 6 green / 1 revert. Patch bump of a single-replica Deployment
(`strategy: Recreate`), data on RWO `pvc/kuma-monitoring-config` (SQLite/embedded, uptime-kuma 2.x data dir). Security driver: see `security_ref` F-af265031 (detail lives in the DB only).

**FINDING FOR THE WINDOW AGENT: the bump has ALREADY LANDED.** Measured 2026-11-19: `origin/main` carries `f3e8d8e56` (PR #548, 03:32 +0100) with
`tag: 2.5.12-slim-rootless`; live `deploy/uptime-kuma` image is `louislam/uptime-kuma:2.5.12-slim-rootless`, pod started 2026-11-19T02:33Z, 0 restarts, Ready;
HelmRelease `monitoring/uptime-kuma` reports "Helm upgrade succeeded ... v27". The local checkout may be behind (`git pull` first). Do NOT re-run any step: this plan is
a record plus a verification checklist. Release notes were still not independently read by the planner (no fetch performed); the 2.5.x line has been patch-bumped
cleanly since 2.5.5 (2.5.7->2.5.8->2.5.9->2.5.11 all landed via Step 0).

Blip note: the Recreate restart takes the monitor probes down for roughly 1-2 min. `kuma-endpoint-availability` SLO is currently OVER BUDGET, so any restart blip counts
against it; no further restarts should be scheduled for this component tonight.

## 2. Pre-checks

1. `git pull --ff-only` then `grep -n "tag:" kubernetes/apps/monitoring/uptime-kuma/app/helmrelease.yaml` must print `tag: 2.5.12-slim-rootless`. If it prints 2.5.11, the PR did not land: stop and re-vet.
2. `kubectl get deploy/uptime-kuma -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'` prints `louislam/uptime-kuma:2.5.12-slim-rootless`. If it prints 2.5.11, treat as not-yet-applied.
3. Backup freshness (only if a re-apply were ever needed): `kubectl get volumes.longhorn.io kuma-monitoring-config -n storage -o jsonpath='{.status.lastBackupAt}'` (can lag one cycle; see docs/sops/backup.md).

## 3. Steps

None required: change already merged and reconciled by the nightly Step 0. If pre-check 1 or 2 shows it did NOT land:
edit `tag:` in `kubernetes/apps/monitoring/uptime-kuma/app/helmrelease.yaml` to `2.5.12-slim-rootless`, commit with `git commit --only <path>`, confirm `git log -1 --format=%s`, push; Flux reconciles via webhook.

## 4. Verification

- V1 image/rollout: live image is 2.5.12 (pre-check 2) and `kubectl get pod -n monitoring -l app.kubernetes.io/name=uptime-kuma` shows 1/1 Running, restarts 0. FAILS (prints 2.5.11 or CrashLoopBackOff/0/1) if the roll did not happen or crashed.
- V2 HelmRelease: `kubectl get helmrelease uptime-kuma -n monitoring` Ready=True. FAILS with "upgrade failed"/"retries exhausted" otherwise.
- V3 metrics scrape (Prometheus instrument, shared infra): query `up{job=~".*uptime-kuma.*"}` must be 1 and `monitor_status` must return series. An unscraped metric reads EMPTY, so require a non-empty result, not just absence of alerts. FAILS on empty result.
- V4 alerts: `KumaMonitorMetricsAbsent` and `KumaMonitorDown` not firing 15 min after restart (rules live in `uptime-kuma-alerts`, loaded; verify via /api/v1/rules). A brief `KumaMonitorDown` right at restart is the expected blip.
- V5 UI: HTTPRoute `kuma` host returns 200 on `/` (LAN) and monitors list populated (non-zero monitors in UI).

## 5. Rollback

Image-only patch, same data dir, no declared schema migration known (release notes unverified, so treat as possible): `git revert f3e8d8e56` (restores `tag: 2.5.11-slim-rootless`), push, confirm V1 with 2.5.11.
Because uptime-kuma 2.x may migrate its embedded DB forward on first start, a downgrade after the new version wrote the DB could fail to boot; if so restore `kuma-monitoring-config`
from the newest Completed Longhorn Backup CR taken BEFORE 2026-11-19 03:30 (daily-backup-all-volumes runs 23:00 UTC, so the 2026-11-18 backup qualifies) per docs/sops/longhorn.md, then revert. Monitor history since the backup is lost on that path.

## 6. Interference notes

- Shared surface `monitoring`: the SLO/alert probe source restarts; do not co-schedule a `kube-prometheus-stack` bump (listed in conflicts_with; add the reciprocal there).
- Authentik references the kuma host (outpost/provider config); a restart does not touch it, but an Authentik roll in the same window would make V5 ambiguous.
- Needs no reboot; no storage change; Recreate strategy avoids Multi-Attach on the RWO PVC.
