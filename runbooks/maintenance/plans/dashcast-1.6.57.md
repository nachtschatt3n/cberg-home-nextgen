---
plan_id: dashcast-1.6.57
component: dashcast
pr: 612                               # Renovate "update ghcr.io/huskerminion/techo5-dashcast ( v1.6.51 -> v1.6.57 )", OPEN, automerge disabled
kind: image
current: "v1.6.51@sha256:df8041d546b0b18d94799188cebffbf1ba539265e67e95963fe7124c3a16011b"
target: "v1.6.57@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273"
update_type: patch                    # six patch tags on one product repo (firmware + server); dashcast/ source UNCHANGED across them (section 1.1)
risk: low                             # stateless (emptyDir only), 1 replica, strategy Recreate, LAN-only TCP service, git-revert rollback
est_duration_min: 15
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/dashcast            # values.controllers.dashcast.containers.app.image.tag (one line)
    - deployment/dashcast             # strategy Recreate: ~20-40 s with no pod, TECHO5 dashboards blank meanwhile
    - service/dashcast                # LoadBalancer 192.168.55.32:9555, unchanged
    - prometheusrule/dashcast-alerts  # read only (ns monitoring): the failure instrument
  shared: [monitoring]                # section 4 reads Prometheus; no HTTPRoute, no Authentik, no Gateway, no Longhorn
depends_on: []
conflicts_with:
  - kube-prometheus-stack-93.3.0      # section 4 V3 reads Prometheus; do not share a night with its restart
  - home-assistant-2026.11.3          # dashcast opens HA dashboards; an HA restart in the same slot blanks V5 and muddies V2
  - cilium-1.20.5                     # re-homes the 192.168.55.32 L2 lease and drops the stream (exclusive plan anyway)
exclusive: false
supersedes: dashcast-1.6.45           # that draft (untracked, another session) is status: superseded; it assessed 1.2.14 -> 1.6.45, which is long live
security_ref: F-8217b62a
capability_change: false              # no dashcast/ source change in the range; no new env, port, route or permission on our side
rollback_class: git-revert
finding_refs: [F-8217b62a, F-90e27a84]   # F-90e27a84 = version finding v1.6.51 -> v1.6.57 (status unchanged), closed by this bump
review: ready-for-go@2026-12-01   # plan-reviewer 2026-12-01 (independent reviewer, premises re-run live)
status: vetted
window: null
premises:
  - id: dashcast-live-image
    why: >-
      Section 1 assumes the live image is still v1.6.51. If someone already rolled 1.6.57 (or any other tag) the plan is moot or the
      baseline differs, and V1 would be measuring the wrong delta. Prints a different string and fails.
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/huskerminion/techo5-dashcast:v1.6.51@sha256:df8041d546b0b18d94799188cebffbf1ba539265e67e95963fe7124c3a16011b"
  - id: dashcast-hr-ready
    why: >-
      A HelmRelease that is not Ready before the change would make a post-change Ready meaningless as a signal. Anything other
      than True fails.
    run: kubectl get helmrelease dashcast -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: dashcast-strategy-recreate
    why: >-
      Single replica, no PVC. Recreate means a brief outage with no Multi-Attach risk; RollingUpdate would also be harmless here,
      but a changed strategy means the downtime figure in section 6 is wrong. Prints a different value and fails.
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: dashcast-alerts-loaded
    why: >-
      V3 relies on the three Dashcast* alert rules. If the PrometheusRule vanished, V3 would read empty on both sides. Prints
      nothing and fails (empty output always fails).
    run: kubectl get prometheusrule dashcast-alerts -n monitoring -o jsonpath='{.spec.groups[0].rules[0].alert}'
    expect_exact: "DashcastPodNotReady"
sops_refs:
  - docs/sops/application-update.md
generated: "2026-12-01"
---

# dashcast v1.6.51 -> v1.6.57

## 1. Summary & why held

**What it is.** dashcast (`dashcast/` in HuskerMinion/techo5, MIT) is a headless-Chrome server that renders Home Assistant
dashboards and streams them to TECHO5 screens (Echo Show class) over a Noise-encrypted TCP protocol on :9555. Our deployment:
`kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml`, app-template 5.3.0, 1 replica, strategy Recreate, no PVC,
LoadBalancer 192.168.55.32 (Cilium L2, LAN only), uid 65534, read-only root fs, secret `dashcast-secret`. No HTTPRoute,
Authentik or Homepage entry.

**Why it was held.** The upstream GitHub release notes describe the whole TECHO5 firmware project, not the `dashcast/` folder,
so the updater's release-note gate cannot verify the bump (the same reason dashcast-1.6.45 was planned). In addition, Renovate
PR #612 has automerge disabled and its `Flate Render Gate` check is RED (section 1.3), so it is not eligible for the safe lane.
The sweep finding F-8217b62a (fixable findings on the running tag, newer upstream tag exists; detail lives in the findings DB
only) is what this bump answers.

**State today (2026-12-01).** Live image is `v1.6.51@sha256:df8041d5...` (pod started 2026-11-26T02:46:44Z, 0 restarts). The
v1.6.54 bump (#591) was merged 03:35 and reverted 03:45 on 2026-11-26 by `1944427d0`, one of a dozen reverts committed in the
same second as part of batch auto-revert `1067ba2a8` (the batch id; `ad208bbc7` records that this batch's trigger was unrelated
to its other members, e.g. longhorn). The batch was not caused by dashcast, so v1.6.54 carries no negative evidence of its own. A TECHO5 device connected to v1.6.51 on 2026-11-28 and 2026-11-29 (log lines `device connected`), so the
baseline is healthy with a real screen.

### 1.1 Breaking-change assessment (from upstream source)

- **Server source is unchanged across the range.** Tags resolved via the GitHub API: v1.6.51 = commit `20ac6489` (2026-11-23),
  v1.6.57 = commit `c97421e6` (2026-11-30). `commits?path=dashcast` shows the newest commit touching the folder is `5db0f23a`
  (2026-11-21, parked-tab env settings #668), i.e. BEFORE v1.6.51. Zero dashcast/ commits in 362 commits between the tags.
  So `main.go`, the env contract, the Noise protocol and the Dockerfile are byte-identical to what we run.
- **What does change in the image.** `dashcast/Dockerfile` builds on floating bases (`golang:1.26`, `chromedp/headless-shell:stable`
  plus an `apt-get install` of fonts and ca-certificates), and the release workflow rebuilds on every `vX.Y.Z` tag. The 1.6.57
  image is therefore a REBUILD: a newer Chrome headless-shell and refreshed Debian packages, same dashcast code. That is the
  only plausible behaviour delta (Chrome/CDP) and also why the fixable findings move. Not provable from the cluster without a
  device connected; V5 exercises it.
- **Headline release items are device-side.** The v1.6.57 notes (hotel Wi-Fi sign-in, setup-page translations, Now Playing volume,
  drawn-dashboard cards) are firmware features on the device and in the dashboard renderer on the device. They apply only after
  a DEVICE firmware update; the server bump alone changes none of them.
- **Not verified:** firmware versions of the paired devices are not visible from the cluster. dashcast's wire protocol was
  additive through 1.6.x (see the superseded draft), and nothing in dashcast/ moved since, so a device on older firmware is expected
  to keep working.

### 1.2 Verdict

Hold reason is "unverifiable release notes plus red CI on the PR", not "breaking". `risk: low`, `capability_change: false`.
Residual risk is a Chrome regression in the rebuilt base image, caught by V2/V5 and reverted by git.

### 1.3 Repo / pipeline observations (not applied by this plan)

- PR #612's `Flate Render Gate` fails with `flate failure set changed ... newly FAILING: HelmRelease kube-system/intel-device-plugin-gpu,
  HelmRelease network/external-dns` (`350 passed, 3 failed`). The set-change is repo-wide and unrelated to dashcast (dashcast is
  not in the list), but it blocks the safe lane for EVERY pending Renovate PR until the `EXPECTED_FAILURES` allowlist or those two
  releases are fixed. Owner: whoever owns the flate workflow; the executor must not edit it here.
- `dashcast-1.6.45` is a stale draft (its own header says `status: superseded`); it also states the Deployment strategy is the
  default RollingUpdate, which is wrong on the live object (Recreate, premise `dashcast-strategy-recreate`). Left untouched
  as instructed; retire it with its owner.

## 2. Pre-checks

1. Registry check (read-only): the tag and `latest` both resolve to the target digest and the tag exists:
   ```bash
   TOK=$(curl -s "https://ghcr.io/token?scope=repository:huskerminion/techo5-dashcast:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
   curl -sI -H "Authorization: Bearer $TOK" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" https://ghcr.io/v2/huskerminion/techo5-dashcast/manifests/v1.6.57 | grep -i docker-content-digest
   ```
   MUST print `sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273` (measured 2026-12-01). Any other digest
   (tag re-pushed) or a 404 means STOP and re-plan.
2. Premises pass: `.venv/bin/python3 runbooks/plan-premises.py dashcast-1.6.57 --require-premises`.
3. `git pull --rebase`, then `grep -n 'tag:' kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml` must still show
   `v1.6.51@sha256:df8041d5...`. If it shows 1.6.57, the work is already applied: stop and mark the plan executed.
4. Home Assistant healthy (dashcast opens its dashboards): `kubectl get deploy home-assistant -n home-automation` -> READY 1/1.
5. Baseline for the soak comparison (record, do not gate): `kubectl get pod -n home-automation -l app.kubernetes.io/name=dashcast`
   restart count 0; `kubectl top pod -n home-automation -l app.kubernetes.io/name=dashcast` (no screen attached: expect low).
6. Confirm no other plan in `conflicts_with` is in the same slot (`runbooks/maintenance-plan.py --open`).

## 3. Steps

Either path produces the same one-line diff; use A if PR #612's gate is green or the repo owner has fixed the allowlist, else B.
Path A cannot run while the `Flate Render Gate` is red (section 1.3): in the nightly slot, with #612 still red, the window agent
chooses path B.

A. Merge the Renovate PR: `gh pr checks 612` must show `Flate Render Gate` pass, then `gh pr merge 612 --squash`.

B. Direct edit (BSD sed, dry-tested on a scratch copy on macOS, 2026-12-01):
```bash
cd /Users/mu/code/cberg-home-nextgen
git pull --rebase
sed -i '' 's|tag: v1\.6\.51@sha256:df8041d546b0b18d94799188cebffbf1ba539265e67e95963fe7124c3a16011b|tag: v1.6.57@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273|' kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml
git diff --stat kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml    # exactly 1 insertion, 1 deletion
```
Resulting diff line (as produced on the scratch copy):
`-              tag: v1.6.51@sha256:df8041d5...` / `+              tag: v1.6.57@sha256:7e12745e...`
Then `git commit --only kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml -m "fix(container): update ghcr.io/huskerminion/techo5-dashcast ( v1.6.51 -> v1.6.57 )"`,
`git log -1 --format=%s` (confirm the subject is yours), `git push`. Flux reconciles via webhook; no manual reconcile. If path B is
used, close PR #612 afterwards.

## 4. Verification

Run after the reconcile and again 24 h later (soak).

- **V1 image (CONTENTS):** `kubectl get pod -n home-automation -l app.kubernetes.io/name=dashcast -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'`
  must end `@sha256:7e12745ea1e1f4f441afc24030a9bb391afa7d38d36956d27237f51c04ff3273`. FAILS (prints `...df8041d5...`) if the
  old generation is still running, which `rollout status` would not catch. Also require exactly one pod item.
- **V2 startup log (PASS is presence-based):** `kubectl logs deploy/dashcast -n home-automation --tail=200` must contain a
  `dashcast ready` line whose timestamp is LATER than the new pod's `.status.startTime`, and that line must carry `home_assistant=`.
  A missing/short secret, crash loop or old generation fails this by absence. Positive control: the current log holds
  `dashcast ready listen=:9555 home_assistant=...` (measured 2026-12-01). Advisory only (not a gate, passing on zero matches proves
  little, the live log has only slog INFO lines): no match for `all have to be set|DASHCAST_PAGES|chrome.*fail|panic|exec format`
  case-insensitively, and `grep -ciE 'level=(WARN|ERROR)'` on the same tail is 0 (baseline measured 0 on 2026-12-01). Any hit is
  to be reported and read, not auto-failed.
- **V3 alerts:** Prometheus alerts `DashcastPodNotReady`, `DashcastPodCrashLooping`, `DashcastPodRestarted` are 0 firing, and
  `kube_pod_container_status_restarts_total{namespace="home-automation",pod=~"dashcast-.*"}` returns a series (confirm it is
  non-empty first, an unscraped metric reads empty on both sides) whose value stays 0. A crash or OOM moves the counter.
- **V4 service:** `kubectl get svc dashcast -n home-automation -o jsonpath='{.status.loadBalancer.ingress[0].ip}'` prints
  `192.168.55.32` and the pod is Ready (exec probe reads the :2553 listen socket; an unbound port keeps it NotReady).
- **V5 end-to-end with a real screen (the only gate that exercises the rebuilt Chrome; operator-present):** wake one TECHO5 device
  on its dashboard. Expect `device connected name=... path=...` in the log. PASS = a `device connected` line timestamped after the new pod's
  startTime, the dashboard visibly rendering, and no `level=(WARN|ERROR)` line after it. Advisory regexes (not shown to match
  anything today, so absence alone is not proof): `opening the dashboard failed`, `could not ask Home Assistant`, `device failed
  the handshake`, or the device showing "NOT LIVE" more than once in an hour; treat a hit as FAIL, never a miss as PASS. Eyeball the dashboard
  (header hidden, picture refreshes on a card change). With no device available V1-V4 prove the server is up, not that it renders;
  say so in the window report and keep the 24 h soak open until a `device connected` line appears on 1.6.57 with no error after it.
  **Unattended slot (declared class AUTO-NIGHT, 03:30):** V5 is operator-present, so the window agent records V1-V4 as "server up,
  render unverified", keeps the 24 h soak open, and does NOT mark the plan executed (and does not close F-8217b62a / F-90e27a84)
  until a `device connected` line appears on 1.6.57.
- **V6 memory (soak):** `kubectl top pod -n home-automation -l app.kubernetes.io/name=dashcast` stays well under the 1Gi limit with
  screens attached; an OOMKilled restart or steadily rising baseline is a FAIL (raise the limit in a separate change; do not roll
  back for that alone unless it recurs).

## 5. Rollback

Stateless (emptyDir only, no PVC, no schema, nothing forward-only), so a plain revert is complete and no backup is needed:

1. `git revert <sha of the bump commit>` (restores `v1.6.51@sha256:df8041d546b0b18d94799188cebffbf1ba539265e67e95963fe7124c3a16011b`),
   `git log -1 --format=%s`, push. If the merge came through PR #612, revert that merge commit.
2. Confirm: V1 with the OLD digest as imageID, `kubectl get helmrelease dashcast -n home-automation` Ready True, `dashcast ready` in the log.
3. Renovate may reopen the bump; add a deny rule in `runbooks/auto-update-policy.yaml` if it should stay held.
4. Cost: reverting keeps the fixable items of F-8217b62a open, so a rollback needs an owner and a date.
A failed Helm upgrade auto-rolls back by itself (`upgrade.remediation.strategy: rollback`, retries 3; `cleanupOnFail: true`).

## 6. Interference notes

- `home-automation` is shared with Home Assistant; dashcast depends on it one way (HA does not depend on dashcast). Recreate
  strategy means ~20-40 s with no pod; TECHO5 dashboards blank meanwhile and the devices reconnect.
- Declared conflicts: `kube-prometheus-stack-93.3.0` (V3 reads Prometheus), `home-assistant-2026.11.3` (HA restart in the same
  slot breaks V2/V5 attribution), `cilium-1.20.5` (L2 lease of .32 moves; plan is exclusive anyway). Any Talos node roll or
  Cilium LB/L2 change also drops the stream; no reboot is required by this plan.
- No Gateway/HTTPRoute, Authentik, Longhorn, CIFS involvement.
- Repo correction for the record: the planner's earlier draft claims RollingUpdate; live is Recreate. Section 1.3 notes the
  repo-wide red `Flate Render Gate`.
