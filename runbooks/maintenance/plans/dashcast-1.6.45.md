---
plan_id: dashcast-1.6.45
component: dashcast
pr: 553                               # Renovate "update ghcr.io/huskerminion/techo5-dashcast ( v1.2.14 -> v1.6.45 )", MERGED
                                      # by renovate[bot] 2026-11-19T03:32:13+01:00 as cfae4e9bc (origin/main). See section 1.
kind: image
current: "v1.2.14@sha256:d87efdc810d065027467fe613ba87c61053e8bb8e64ce8c31daa8f210927ae34"
target: "v1.6.45@sha256:c7f9a2c0bef7109594fac0eb7dd08c9fecf4ab02d49031ebd6135bb366bc6e9a"
update_type: minor                    # 1.2 -> 1.6 on a 0.x-style product (one repo versions firmware + server); no server-side break found
risk: low                             # stateless (no PVC, emptyDir only), 1 replica, LAN-only TCP service, git-revert rollback,
                                      # upstream wire protocol additive (section 1.3). Dependent surface = TECHO5 screens only.
est_duration_min: 15                  # verification-only: the change is already live (section 1)
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/dashcast            # values.controllers.dashcast.containers.app.image.tag (already edited by cfae4e9bc)
    - deployment/dashcast             # pod replaced 2026-11-19 02:32Z; strategy default RollingUpdate, no PVC so no Multi-Attach risk
    - service/dashcast                # LoadBalancer 192.168.55.32:9555, unchanged
    - prometheusrule/dashcast-alerts  # read only (ns monitoring): the three alerts are the failure instrument
  shared: [monitoring]                # section 4 reads Prometheus; no HTTPRoute, no Authentik, no Gateway, no Longhorn
depends_on: []
conflicts_with:
  - kube-prometheus-stack-93.3.0      # section 4 V3 reads Prometheus; do not share a night with its restart
exclusive: false
security_ref: F-454f5155
capability_change: false               # server adds OPT-IN features only (DASHCAST_PAGES unset here, keyboard/keepalive are
                                       # protocol-additive); no new exposure, route, port or permission on our side
rollback_class: git-revert
finding_refs: [F-454f5155]
review: null
status: superseded                     # 2026-11-21 sat-attended: v1.6.46 is live (954dc6d26, #566); the v1.6.45 soak is moot. Was awaiting-soak: the bump LANDED via Renovate automerge before this plan was written; the remaining work is
                                       # the assessed verification + soak. If the operator wants it re-opened as a real window
                                       # item, set status back to draft.
window: null
premises:
  - id: dashcast-live-image
    why: >-
      Section 1 says the bump is already live. If the live image still reads v1.2.14 (revert, Flux stuck, or the PR un-merged), the
      verification gates in section 4 are measuring the wrong build. Prints a different string and fails.
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/huskerminion/techo5-dashcast:v1.6.45@sha256:c7f9a2c0bef7109594fac0eb7dd08c9fecf4ab02d49031ebd6135bb366bc6e9a"
  - id: dashcast-hr-ready
    why: >-
      A failed or rolled-back Helm release (upgrade.remediation.strategy is rollback, retries 3) would leave the Deployment on a
      different image while git says v1.6.45. Anything other than True fails.
    run: kubectl get helmrelease dashcast -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
sops_refs:
  - docs/sops/application-update.md
generated: "2026-11-19"
---

# dashcast v1.2.14 -> v1.6.45

## 1. Summary & why held

**What it is.** dashcast (`dashcast/` in HuskerMinion/techo5, MIT) is a headless-Chrome server that renders Home Assistant
dashboards and streams them to TECHO5 screens (Echo Show class) over a Noise-encrypted TCP protocol on :9555. Our deployment:
`kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml`, app-template 5.3.0, 1 replica, no PVC, LoadBalancer
192.168.55.32 (Cilium L2, LAN only), non-root uid 65534, read-only root fs, secret `dashcast-secret` (HA_URL, HA_TOKEN =
dedicated non-admin HA user, DASHCAST_KEY). No HTTPRoute, Authentik or Homepage entry.

**Why it was routed to PLAN.** The upstream GitHub releases describe the whole TECHO5 firmware project, not the `dashcast/`
subdirectory, so the G3 release-note gate could not verify the bump; earned autonomy is low; 1.2 -> 1.6 is four minor lines. The
sweep also carries a fixable critical on the old image (`security_ref: F-454f5155`; detail lives in the findings DB only).

**State found while writing this plan (2026-11-19).** The change is ALREADY live. Renovate merged #553 as `cfae4e9bc` at
03:32:13+01:00 and Flux rolled it: `deploy/dashcast` runs `v1.6.45@sha256:c7f9a2c0...` (== registry digest of both `v1.6.45`
and `latest`, measured), pod started 02:32:29Z on k8s-nuc14-01, 0 restarts, HelmRelease `dashcast.v3` upgrade succeeded, log line
`dashcast ready listen=:9555`. The local checkout read v1.2.14 only because it was 10 commits behind origin/main (`git pull`
before editing anything). So this plan is a retrospective assessment plus a verification/soak gate, not an upgrade to execute.

### 1.1 Breaking-change assessment (from upstream source, `compare/v1.2.14...v1.6.45`, 1275 commits, 300 files total)

Only 13 files are under `dashcast/` (+ one workflow). Read in full:

- **Container contract unchanged.** `dashcast/Dockerfile` is NOT in the diff: same `chromedp/headless-shell:stable` base, same
  `USER 65534:65534`, `HOME=/tmp`, `LISTEN=:9555`, entrypoint `/usr/local/bin/dashcast`. Our securityContext (uid 65534,
  readOnlyRootFilesystem, drop ALL), /tmp + /dev/shm emptyDirs and the exec probe (`:2553` listen socket in /proc/net/tcp*)
  all remain valid. Only the CI Go toolchain moved (1.26 -> 1.27 in the workflow).
- **Env contract: one OPTIONAL addition.** New `DASHCAST_PAGES` (named web pages a device may show). Unset = feature off;
  `main.go` exits 2 only if it is set and unparsable. We do not set it. `HA_URL`, `HA_TOKEN`, `DASHCAST_KEY`, `LISTEN`,
  `CHROME` and the `minKey = 16` key-length rule are unchanged.
- **Wire protocol: additive.** New server->device kinds `kindPages(4)`, `kindKeyboard(5)`, `kindAlive(6)`; new device->server
  `text`/`key` lines and hello fields `page`/`list`. Upstream comments state an older device "takes it for a kind it does not
  know, and does nothing with it" and "a device or a dashcast from before this is unchanged: neither waits on the other".
  The Noise handshake and picture kinds 1-3 are untouched in the diff.
- **Behaviour changes to watch (not breaking):** (a) a 5 s keep-alive is sent to every device, and a device that hears nothing
  for ~15 s shows "NOT LIVE" and reconnects; (b) the kiosk script now injects its style via an `attachShadow` hook and also
  hides `hass-loading-screen`'s toolbar (cosmetic; HA-frontend dependent); (c) a popup-closing browser listener and text-field
  keyboard forwarding add per-tab work; (d) memory per tab may rise slightly, so the 1Gi limit (README: 150-250 MB per screen,
  max 8) is the thing to watch with several screens.
- **The headline release-note items are device-side, not server-side:** v1.6.45's "`/screen.png` now needs a key (403 for a
  Generic Camera)" is the TECHO5 device's :8181 web page, not dashcast (:9555). Check whether any HA Generic Camera or script
  reads `http://<echo>:8181/screen.png` (operator question, section 2). It applies only after a DEVICE firmware update; the
  dashcast bump alone does not change devices. Typing in a dashboard text field needs device firmware from the same release
  or newer; older firmware shows no keyboard and is otherwise unchanged.
- **Not verified:** no upstream CHANGELOG exists for dashcast itself; the device firmware version(s) paired to this server are
  not visible from the cluster, and no device had connected since the pod started (log holds only the ready line).

### 1.2 Verdict

Hold reason is "unverified", not "breaking". Source review finds no breaking server change. `risk: low`. Residual risk is a
runtime regression with a real screen attached (Chrome/CDP changes), which only a device connection can exercise.

## 2. Pre-checks

1. `git pull --rebase` so the checkout contains `cfae4e9bc`; then
   `grep -n 'tag:' kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml` must show `v1.6.45@sha256:c7f9a2c0...`.
2. Premises above pass: `.venv/bin/python3 runbooks/plan-premises.py dashcast-1.6.45 --require-premises`.
3. Operator question (cannot be read from the cluster): which TECHO5 devices point at 192.168.55.32:9555, and does anything read
   a device's `/screen.png`? If devices will be firmware-updated later, do that as a separate step.
4. Home Assistant must be healthy (dashcast opens HA dashboards through `HA_URL`):
   `kubectl get deploy home-assistant -n home-automation` -> READY 1/1.

## 3. Steps

None required: the target is already deployed and in `main`. Do NOT edit the HelmRelease. If the section 4 gates fail, go to
section 5. Nothing else (no `sops`, no reconcile) is needed.

## 4. Verification

Run after any Flux reconcile and again 24 h later (soak).

- **V1 image (CONTENTS ASSERTION):**
  `kubectl get pod -n home-automation -l app.kubernetes.io/name=dashcast -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'`
  must end `@sha256:c7f9a2c0bef7109594fac0eb7dd08c9fecf4ab02d49031ebd6135bb366bc6e9a`. Fails if the pod is still the old
  generation (prints `...d87efdc8...`) - `rollout status` would not catch that.
- **V2 startup log:** `kubectl logs deploy/dashcast -n home-automation --tail=200` must contain `dashcast ready` and
  `home_assistant=` and must NOT match (case-insensitive) `HA_URL, HA_TOKEN and DASHCAST_KEY all have to be set`,
  `DASHCAST_PAGES:`, `chrome`+`fail`, or `panic`. Fails on a missing/short secret, a Chrome start error or a crash.
- **V3 (CONTROL: alertname DashcastPodNotReady / DashcastPodCrashLooping / DashcastPodRestarted, and metric
  `kube_pod_container_status_restarts_total{namespace="home-automation",pod=~"dashcast-.*"}`):** 0 firing; restarts stay 0 over the
  soak. These series exist (the PrometheusRule is loaded, `kubectl get prometheusrule dashcast-alerts -n monitoring`); a restart
  or OOM moves the counter, so the gate can fail. Not scraped = empty on both sides, so confirm the metric returns a series first.
- **V4 service:** `kubectl get svc dashcast -n home-automation` -> EXTERNAL-IP `192.168.55.32`, and the pod is Ready
  (the exec probe reads the :2553 listen socket; an unbound port keeps it NotReady).
- **V5 end-to-end with a real screen (the only gate that exercises Chrome/CDP, operator-present):** open the dashboard on one
  TECHO5 device. Expected log lines: `device connected name=... path=...` then a stream; FAIL on `opening the dashboard failed`,
  `could not ask Home Assistant what its dashboards are`, `device failed the handshake` (wrong key) or the device showing
  "NOT LIVE" more than once an hour. Look at the dashboard itself (kiosk header hidden, picture refreshes on a card change).
  If no device is reachable in the window, say so: V1-V4 prove the server is up, not that it renders.
- **V6 memory (soak):** `kubectl top pod -n home-automation -l app.kubernetes.io/name=dashcast` stays well under 1Gi with the
  screens attached; a rising baseline or any OOMKilled restart is a FAIL (raise the limit in a separate change, do not roll back
  for that alone).

## 5. Rollback

Stateless (emptyDir only, no PVC, no schema, no one-way step), so a plain revert is complete:

1. `git revert cfae4e9bc` (pins `v1.2.14@sha256:d87efdc810d065027467fe613ba87c61053e8bb8e64ce8c31daa8f210927ae34`), push to main.
   Renovate may re-open the bump; add a deny rule in `runbooks/auto-update-policy.yaml` if it should be held.
2. Flux applies; confirm V1 with the old digest `...d87efdc8...` as the imageID, HelmRelease Ready, `dashcast ready` in the log.
3. Cost: the old image re-opens the fixable critical tracked as F-454f5155, so a rollback needs an owner and a date.
A failed Helm upgrade auto-rolls back (`upgrade.remediation.strategy: rollback`, retries 3); `cleanupOnFail: true`.

## 6. Interference notes

- Namespace `home-automation` is shared with Home Assistant; dashcast depends on it for dashboards (one-way: HA does not
  depend on dashcast). A pod restart only blanks TECHO5 dashboards for ~20-40 s.
- No Gateway/HTTPRoute, Authentik, Longhorn, CIFS or node reboot involved; a Talos roll or Cilium LB/L2 change
  (`cilium-1.20.5` re-homes .32's L2 lease among 14 LB services) would also drop the stream, but needs no declared conflict.
- `conflicts_with kube-prometheus-stack-93.3.0`: the verification reads Prometheus (shared instrument).
- Repo corrections noticed: none required. Note for the planner pipeline: the coverage/plan queue held this item AFTER Renovate
  had already merged it (merge 03:32, plan dispatch later); a green-CI Renovate automerge bypassed the G3/PLAN routing, so
  `docs/sops/auto-update.md` should say whether Renovate's own automerge honours the deny/PLAN lane.
