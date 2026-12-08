---
plan_id: dashcast-1.6.64
component: dashcast
pr: null                              # no Renovate PR measured for v1.6.64 at write time (2026-12-05); if one opens, set pr: and close it
                                      # as superseded by the direct edit in section 3 (the 1.6.57 bump used the same path B, 28113b56f).
kind: image
current: "v1.6.57@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273"
target: "v1.6.64@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1"
update_type: patch                    # 1.6.57 -> 1.6.64 are CI release tags of one repo; the dashcast/ source is unchanged across them (section 1.2)
risk: low                             # stateless (emptyDir only), 1 replica, LAN-only TCP, git-revert rollback; image is a rebuild of unchanged server source
est_duration_min: 15
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/dashcast            # values.controllers.dashcast.containers.app.image.tag
    - deployment/dashcast             # strategy is Recreate (measured live): ~20-40 s with no pod, TECHO5 dashboards blank, then devices reconnect
    - service/dashcast                # LoadBalancer 192.168.55.32:9555, unchanged
    - prometheusrule/dashcast-alerts  # read only (ns monitoring): the three alerts are the failure instrument
  shared: [monitoring]                # section 4 reads Prometheus; no HTTPRoute, no Authentik, no Gateway, no Longhorn
depends_on: []
conflicts_with:
  - kube-prometheus-stack-93.3.0      # section 4 V3 reads Prometheus; do not share a night with its restart
  - home-assistant-2026.11.3          # dashcast streams HA dashboards; an HA restart in the same window makes V5 ambiguous (HA down vs new image)
  - cilium-1.20.5                     # re-homes the .32 L2 lease among the LB services; a stream drop would be misattributed
exclusive: false
security_ref: F-4a274126              # image CVE detail lives in the findings DB only; fixed-in-newer-tag is the remedy, not a rebuild
capability_change: false              # same server source, same env contract, same port; no new route, exposure or permission on our side
rollback_class: git-revert
finding_refs: [F-4a274126, F-6a783050]  # open findings for this component (reviewer-verified against the DB 2026-12-05); the earlier F-8217b62a was filed against v1.6.51 and is resolved
review: ready-for-go@2026-12-05
status: awaiting-soak   # nightly:2026-12-08 (cron, SD-10 pre-approved, unsupervised): LANDED e2fd9ab43; V1 PASS (imageID ...ea58416c), V2 PASS (dashcast ready, no forbidden lines), V3 PASS (restart series present = 0, 0 Dashcast alerts firing), V4 PASS (LB 192.168.55.32, pod Ready). OWED at the ~24 h soak (from 2026-12-09T02:41Z): V1-V4 + V6 re-check and V5 (Kitchen Show connect/render - PENDING, no device connected at window time). Then retire this file (executed) or revert e2fd9ab43 per section 5. Pre-check 5 note: upstream was already at v1.6.67; the reviewed v1.6.64 target was executed as written (an unreviewed target is not SD-10 pre-approved). WAS vetted.
window: null
premises:
  - id: dashcast-live-image
    why: >-
      The plan bumps FROM v1.6.57. If the live image already reads v1.6.64 the work is done (retire the plan); if it reads anything
      else, the rollback digest and the diff in section 3 are wrong. Prints a different string and fails.
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/huskerminion/techo5-dashcast:v1.6.57@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273"
  - id: dashcast-hr-ready
    why: >-
      A HelmRelease that is not Ready before the change (failed upgrade, rollback in flight) would make a post-change failure
      unattributable. Anything other than True fails.
    run: kubectl get helmrelease dashcast -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: dashcast-strategy-recreate
    why: >-
      Section 6 and the downtime estimate assume Recreate (single replica). A RollingUpdate would overlap two Chrome instances on
      one :9555 LoadBalancer. Prints RollingUpdate and fails.
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: dashcast-no-restarts
    why: >-
      A pod that is already restarting means the baseline is unhealthy and the soak gate V3 cannot be read. Prints a non-zero count and fails.
    run: kubectl get pod -n home-automation -l app.kubernetes.io/name=dashcast -o jsonpath='{.items[0].status.containerStatuses[0].restartCount}'
    expect_exact: "0"
sops_refs:
  - docs/sops/application-update.md
generated: "2026-12-05"
---

# dashcast v1.6.57 -> v1.6.64

## 1. Summary & why held

**What it is.** dashcast (`dashcast/` in HuskerMinion/techo5, MIT) is a headless-Chrome server that renders Home Assistant dashboards
and streams them to TECHO5 screens (Echo Show) over a Noise-encrypted TCP protocol on :9555. Ours:
`kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml`, app-template 5.3.0, 1 replica, strategy Recreate, no PVC, LoadBalancer
192.168.55.32 (Cilium L2, LAN only), uid 65534, read-only root fs, secret `dashcast-secret`. One screen is known to connect
("Kitchen Show", path `/dashboard-basement`, from the IoT VLAN; last connection logged 2026-12-05 09:10).

**Why it was held.** Gate G3 could not verify the release notes: upstream GitHub releases (v1.6.64 has 31 assets) describe the whole
TECHO5 firmware project, not the `dashcast/` subdirectory, and there is no dashcast CHANGELOG. An unverified bump goes to an assessed
window plan, not the unattended lane.

**Who builds the image (the remedy question).** NOT us. `ghcr.io/huskerminion/techo5-dashcast` is published by upstream CI
(`.github/workflows/dashcast.yml` in HuskerMinion/techo5, on every `v*.*.*` tag, attested). `nachtschatt3n/techo5` is a fork of that
repo (the house `echod` builds), but the running image is the upstream package, so the operator rule applies: we bump to the newer
upstream tag, we do not rebuild. Nothing in the fork has to be rebuilt for this plan.

### 1.1 Live state measured 2026-12-05 (read-only)

- `deploy/dashcast` image `v1.6.57@sha256:7e12745e...` (imageID identical), pod `dashcast-7d97d8bdd6-zcrt4` started 2026-12-01T02:53Z,
  restartCount 0, `kubectl top` 72Mi (limit 1Gi), HelmRelease Ready=True, `prometheusrule/dashcast-alerts` loaded in `monitoring`.
- Newest upstream tag: `v1.6.64` (published 2026-12-04T21:19Z); registry manifest digest for `v1.6.64` =
  `sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1` (measured via ghcr, `docker-content-digest`).
- Log holds one handshake WARN on 2026-12-04T19:21 from the screen's IP (`failed=1`, `err=EOF`): a pre-existing device-side
  reconnect/probe, not caused by this plan. V2/V5 must be compared against it, not read as new.
- `git log` for the component: 1.6.51 -> 1.6.54 (#591) was reverted (`1944427d0`). Reviewer finding: that was one of 12 reverts committed
  together at 03:45 on 2026-11-26 (a batch auto-revert by the window regression gate, see `ad208bbc7`), not a dashcast defect. 1.6.57
  (28113b56f) then landed and has run cleanly for 4 days. The revert is not a risk signal for this plan.

### 1.2 Release-note assessment (from upstream source, since the notes are not usable)

`compare/v1.6.57...v1.6.64` = 112 commits (the API truncates the file list at 300). Path-filtered history for `dashcast/`
(`commits?path=dashcast`) shows the last change to the server source is `5db0f23a` on 2026-11-21, BEFORE v1.6.57 (2026-11-30). So:

- **`dashcast/` Go source, Dockerfile, env contract, port, user: unchanged across the range** (the upstream release workflow's Go version may differ; that is CI-side). The Dockerfile (`golang:1.26` build stage,
  `chromedp/headless-shell:stable` runtime, `USER 65534`, `LISTEN=:9555`) matches what our securityContext, probes and mounts assume.
- **What does change is the image build, not the code.** Each tag republishes the image, so it moves with `chromedp/headless-shell:stable`
  (Chrome) and the OS packages: this is the only runtime delta, and the reason a real-screen check (V5) is the gate that matters.
- The 112 commits are device firmware, docs, add-on API, Dot/Spot/Show features. The v1.6.64 notes (voice reply rate, Music Assistant
  stop, Show 8 clock, library daily limit) are DEVICE-side; they apply only after a device firmware update, which this plan does NOT do.
- **Not verified:** the Chrome major version inside v1.6.64 vs v1.6.57 (not readable without pulling the image), and the firmware
  version of the connected Kitchen Show.

### 1.3 Verdict

`risk: low`. Hold reason is "unverified", not "breaking". Residual risk: a Chrome/CDP regression from the moved base image, visible only with a
screen attached.

### 1.4 Relationship to dashcast-1.6.45.md (supersede it)

`runbooks/maintenance/plans/dashcast-1.6.45.md` (untracked draft by another session) is already `status: superseded` in its own
frontmatter and is stale on every load-bearing fact: its premises pin `v1.6.45@sha256:c7f9a2c0...` (live is v1.6.57, so
`--require-premises` fails on it), it says strategy is RollingUpdate (live is Recreate), and its rollback names `git revert cfae4e9bc`
(that would now reach back past five later bumps). Its source analysis of 1.2.14 -> 1.6.45 (container contract, `DASHCAST_PAGES`,
additive wire protocol, device-side `/screen.png` change) remains valid background and is reused here. Recommendation: this plan
supersedes it; the other session should drop (delete/not commit) the 1.6.45 file rather than let it carry failing premises into `--open`.

## 2. Pre-checks

1. `git pull --rebase`, then `grep -n 'tag:' kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml` must show the v1.6.57 line.
   If it already shows v1.6.64, stop: retire this plan.
2. `.venv/bin/python3 runbooks/plan-premises.py dashcast-1.6.64 --require-premises` - no `REFUSED`, all pass.
3. Re-confirm the registry still serves the target digest (a retagged image would change it):
   `gh api repos/HuskerMinion/techo5/releases/tags/v1.6.64 --jq .tag_name` prints `v1.6.64`; and
   `TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:huskerminion/techo5-dashcast:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])'); curl -sI -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.oci.image.index.v1+json' https://ghcr.io/v2/huskerminion/techo5-dashcast/manifests/v1.6.64`
   returns `docker-content-digest: sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1`. A different digest = stop and re-plan.
4. Home Assistant healthy: `kubectl get deploy home-assistant -n home-automation` READY 1/1 (dashcast logs in through `HA_URL`).
5. Newer tag check: if upstream has published past v1.6.64 by the window, re-measure and prefer the newest (the plan_id then changes).
6. Operator question (not readable from the cluster): is the Kitchen Show reachable to look at after the window? This is a nightly (03:30,
   unattended) plan, so V5's visual check cannot run in the window: see V5 for the unattended fallback.

## 3. Steps

GitOps only, direct to main (repo convention). On macOS the edit is a literal-string BSD `sed`; dry-run on a scratch copy produced exactly:

```
41c41
<               tag: v1.6.57@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273
---
>               tag: v1.6.64@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1
```

1. Edit:
   ```
   sed -i '' 's|tag: v1.6.57@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273|tag: v1.6.64@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1|' kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml
   git diff --stat -- kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml
   ```
   The diff must be exactly 1 line changed in 1 file.
2. Commit with `git commit --only kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml -F <msgfile>` (message
   `fix(dashcast): update image v1.6.57 -> v1.6.64 (plan dashcast-1.6.64)`, write the message file first), then
   `git log -1 --format=%s` and `git show --stat HEAD` to confirm the subject and the single file are yours, then push in its own call.
3. Flux reconciles via the webhook (no manual reconcile). Recreate: the old pod terminates, then the new one starts; expect 20-40 s with no
   dashcast endpoint.
4. Do NOT delete this plan yet. Delete it (plans are transient, per `plans/README.md`) only after the section 4 soak re-check (about 24 h) passes V1-V4 and V6, and V5 has been confirmed or explicitly waived by the operator.

## 4. Verification

Run after reconcile, and again after ~24 h (soak).

- **V1 image (CONTENTS ASSERTION):**
  `kubectl get pod -n home-automation -l app.kubernetes.io/name=dashcast -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'`
  must end `@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1`. FAIL: prints `...7e12745e...` (old generation;
  `rollout status` would not catch it).
- **V2 startup log:** `kubectl logs deploy/dashcast -n home-automation --since-time=<pod startTime>` (never `--tail`, so old lines cannot count) must contain `dashcast ready` and `home_assistant=`,
  V2 is a STARTUP gate only: Chrome failures surface at stream time, not at startup, so its absence patterns cannot prove Chrome works (V5 does). It must NOT match (case-insensitive) `HA_URL, HA_TOKEN and DASHCAST_KEY all have to be set`, `DASHCAST_PAGES:`, `chrome.*fail`, or `panic`.
  The pre-existing `a device failed the handshake` line from 12-04 is old; only a NEW one after the pod's start time counts.
- **V3 (CONTROL: alerts DashcastPodNotReady / DashcastPodCrashLooping / DashcastPodRestarted; metric
  `kube_pod_container_status_restarts_total{namespace="home-automation",pod=~"dashcast-.*"}`):** 0 firing and the counter stays 0 for the soak.
  First confirm the metric returns a series (not scraped = empty both sides, a vacuous pass). A restart/OOM moves the counter, so it can fail.
- **V4 service:** `kubectl get svc dashcast -n home-automation` shows EXTERNAL-IP `192.168.55.32`, and the pod is Ready (the exec probe reads the
  :2553 listen socket; an unbound port keeps it NotReady).
- **V5 end-to-end with the real screen (the only gate that exercises Chrome/CDP):** wake the Kitchen Show dashboard. Expected log lines
  `device connected name="Kitchen Show" ... path=/dashboard-basement` then a stream with no `opening the dashboard failed`,
  `could not ask Home Assistant what its dashboards are`, or repeated `failed the handshake` (wrong key). The device must not show "NOT LIVE"
  more than once an hour. Look at the dashboard (kiosk header hidden, picture refreshes). If nobody can look, say so: V1-V4 prove the server is up, not that it renders.
  **Unattended (nightly) fallback:** the window agent gates on V1-V4 only and records V5 as PENDING (not failed). Automatable proxy: after the
  pod startTime, `kubectl logs deploy/dashcast -n home-automation --since-time=<pod startTime>` should show a
  `device connected name="Kitchen Show"` line and no `opening the dashboard failed`. The device reconnects on its own at unpredictable times
  (seen 12-02 00:16 and 12-05 09:10), so an absent line at window time is NOT a failure: re-check it at the 24 h soak. V5 is then a post-window
  operator check with a deadline of the soak re-check; if it fails, run the section 5 revert.
- **V6 memory (soak):** `kubectl top pod -n home-automation -l app.kubernetes.io/name=dashcast` stays well under 1Gi with the screen attached
  (baseline today 72Mi idle). A rising baseline or an OOMKilled restart is a FAIL for the soak (raise the limit separately; do not roll back for that alone).

## 5. Rollback

Stateless (emptyDir only, no PVC, no schema, no one-way step), so a git revert is complete:

1. `git revert --no-edit <sha of the section 3 commit>` (restores `v1.6.57@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273`), push.
   Do not revert by hand-editing the digest; the revert is exact.
2. Renovate may re-propose the bump: add a deny rule in `runbooks/auto-update-policy.yaml` if it must be held.
3. Confirm: V1 with the OLD digest as imageID, HelmRelease Ready=True, `dashcast ready` in the log, V4.
4. Cost: the old image keeps the fixable finding F-4a274126 open; a rollback needs an owner and a date.
A failed Helm upgrade auto-rolls back (`upgrade.remediation.strategy: rollback`, retries 3; `cleanupOnFail: true`).

## 6. Interference notes

- Namespace `home-automation` is shared with Home Assistant (one-way dependency: dashcast needs HA, HA does not need dashcast). Do not run in the
  same window as `home-assistant-2026.11.3` (declared in `conflicts_with`).
- Recreate means a 20-40 s blank on the Kitchen Show; interruption is acceptable (nightly window is fine), no data at risk.
- `cilium-1.20.5` re-homes the Cilium L2 lease for 192.168.55.32 among the LB services and would drop the stream too: keep them in different windows.
- Reads Prometheus (V3): serialize with `kube-prometheus-stack-93.3.0`. No Gateway/HTTPRoute, Authentik, Longhorn, CIFS or node reboot is involved.
- Repo correction noticed: `dashcast-1.6.45.md` is stale (see 1.4). The old 1.6.45 draft's note that Renovate automerge can bypass the PLAN lane
  is still unanswered in `docs/sops/auto-update.md`.
