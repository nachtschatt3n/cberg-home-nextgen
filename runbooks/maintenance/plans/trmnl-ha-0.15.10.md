---
plan_id: trmnl-ha-0.15.10                 # id kept on re-plan 2026-12-12 (README "keep the plan_id"); target is now 0.16.0 (coverage group trmnl-ha-0.16.0)
component: trmnl-ha
pr: 732                               # renovate "0.15.9 → 0.16.0", opened 2026-12-11; diff (github.com web, 2026-12-12) is the one-line tag change at helmrelease.yaml:33. Supersedes #597 (0.15.10).
kind: image
current: "0.15.9"                     # live deployment image, re-read from the cluster 2026-12-12 (not from the brief)
target: "0.16.0"
retargeted_from: "0.15.10"            # 2026-12-12 re-plan: 0.15.10 is a one-log-level patch that 0.16.0 contains; one roll instead of two (section 1)
update_type: minor                    # 0.x line move 0.15 -> 0.16: coverage treats the minor as the breaking axis
risk: low                             # one Deployment, Recreate; render-path change is the websocket-idle wait (section 1); PVC holds a 1 KB schedule file + regenerable PNGs; schedule file stays readable both ways
est_duration_min: 45                  # ~2 min roll + wait for the next `Running: Energy Dashboard` (cron 10 * * * *, +<=30 s jitter) + 30 min for checks 7-8; worst case ~70 if started just after :10
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources: [helmrelease/trmnl-ha, deployment/trmnl-ha, pvc/trmnl-ha-data, httproute/trmnl-ha, service/trmnl-ha]
  shared: [monitoring]                # READ-only: section 4 reads Prometheus (restart/memory series, ALERTS). No gateway, Authentik, DNS, CNI or Longhorn change.
depends_on: []
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - app-template-5.4.0                # (a) same HelmRelease + file: trmnl-ha helmrelease.yaml chart line (B3); reciprocal
  - longhorn-priority-class-critical  # (a)+(b) scales deployment/trmnl-ha itself and detaches pvc/trmnl-ha-data; exclusive
  - longhorn-1.13.0                   # (b) swaps Longhorn control plane under RWO pvc/trmnl-ha-data; one-way, exclusive
  - talos-linux-1.14.6                # (b) node roll evicts trmnl-ha pod, voids check 6 (restart=0) and roll attribution
  - etcd-timeouts-5000-500            # (b) restarts etcd/apiserver (per-node reboots) under the HelmRelease upgrade + roll
  - helm-drift-detection              # (a)+(c) patches helmrelease/trmnl-ha; its no-Helm-upgrade rev gates need it last/only
  - flux-reconciler-impersonation     # (b) swaps identity applying helmrelease/trmnl-ha; reconcile failure unattributable
exclusive: false
security_ref: F-e4735f2a
capability_change: true               # 0.16.0 adds an `image_url` body parameter on the schedule send endpoint that makes the pod fetch an image server-side (lib/source-image.ts, new); schedule schema gains optional image_url
rollback_class: git-revert            # nothing forward-only: no migration; 0.15.9's loader passes unknown schedule keys through (section 5)
finding_refs: [F-e4735f2a, F-127a4bdb, F-f1c20bc7]   # F-f1c20bc7 = the 0.15.9 -> 0.16.0 version cell (first_seen 2026-12-14 02:20Z); F-127a4bdb = the superseded 0.15.10 cell
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "sun-attended:2027-01-10"   # 2026-12-14 reslot (ed9255bf1 serial rules + operator "backup + clear rollback => no GO"): attended, operator GO required (HUMAN-GATED capability_change). Run order 01-10: flux-fleet-0.65.0, grafana-14.9.0, memgraph-3.15.0, then trmnl-ha LAST; 165/220 min, risk 5/10.
premises:
  - id: live-image-is-0.15.9
    why: "The plan moves 0.15.9 -> 0.16.0. If live already shows 0.16.0 the work is applied (retire the plan); anything else means current: is wrong and the plan must be re-planned."
    run: kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.9
  - id: git-pin-is-0.15.9
    why: "The manifest on main must still pin 0.15.9; a different pin means another session (or Step 0) already moved it."
    run: "git show origin/main:kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml | grep -c 'tag: 0.15.9$'"
    expect_exact: "1"
  - id: helmrelease-ready
    why: "A Ready=False release means a stuck or rolled-back upgrade; do not stack another bump on it."
    run: kubectl get helmrelease trmnl-ha -n home-automation -o jsonpath='{.status.conditions[0].status}'
    expect_exact: "True"
  - id: strategy-recreate
    why: "RWO Longhorn PVC on a single replica: RollingUpdate would Multi-Attach deadlock (docs/sops/longhorn-rwo-multi-attach.md). The helmrelease sets no strategy; app-template's default renders Recreate, verified on the live Deployment."
    run: kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: pvc-bound
    why: "The PVC must be Bound or the new pod sits Pending after the old one is gone."
    run: kubectl get pvc trmnl-ha-data -n home-automation -o jsonpath='{.status.phase}'
    expect_exact: Bound
  - id: no-restarts-baseline
    why: "A pod already restarting before the bump makes the post-bump restart check meaningless (history: F-e8348288, a 1Gi OOMKill on 2026-10-25)."
    run: kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].status.containerStatuses[0].restartCount}'
    expect_exact: "0"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-12"
---

# trmnl-ha: 0.15.9 -> 0.16.0 (0.x minor; re-planned from 0.15.10)

## 1. Summary & why held

`trmnl-ha` (namespace `home-automation`, bjw-s app-template 5.3.0, one Deployment, live strategy
`Recreate`) renders a Home Assistant dashboard to a 1-bit PNG on the schedule's cron `10 * * * *`
(+ up to 30 s jitter, `SCHEDULER_JITTER_MAX_MS`) and POSTs it to a TRMNL e-ink display via webhook.

**Why re-planned (2026-12-12).** This file was written 2026-12-09 for 0.15.10 (PR #597). Upstream
shipped v0.16.0 on 2026-12-11 and Renovate opened PR #732 (0.15.9 → 0.16.0). v0.16.0 is built on
v0.15.10, so the 0.15.10 change comes with it. A separate 0.15.10 roll would bring nothing for the
security finding (below) and would be followed by a second, separately assessed Recreate roll, so
the plan now targets 0.16.0 and keeps its `plan_id`. The coverage cell is `0.15.9 → 0.16.0`, lane
PLAN, reason "0.x release-line move (0.15 -> 0.16), at major 0 the minor IS the breaking axis". The
auto-updater dry-run (snapshot 2026-12-12) holds #732 on the 48 h minor age cooldown and then on
`breaking-unverified` (release notes not machine-read). Registry checked 2026-12-12 (manifest HEAD):
`ghcr.io/usetrmnl/trmnl-ha-amd64:0.16.0` HTTP 200, digest
`sha256:f9181ae1b98e6de467ccc39cf3694702e54bee30c53bc752fecda28a7c5461cf`. tags/list ends
`0.15.10, 0.16.0, 0.16`, so nothing newer exists.

**Upstream evidence (read by the planner from the v0.16.0 tag, not inferred).** `trmnl-ha/CHANGELOG.md`
`[0.16.0] - 2026-12-11`:
- *Added:* "An automation can now send an image Home Assistant already has ... through a schedule.
  The app sizes and dithers it with the schedule's settings, with no dashboard screenshot. Pass
  `image_url` to the schedule's send endpoint" (#174, #199).
- *Fixed:* "A dashboard with history graph cards no longer holds every capture for 12 seconds. Each
  update to a graphed sensor counted as page activity ..." (#128, #198).
- Inherited `[0.15.10]`: "With Debug logging on, the app log now shows the messages your dashboard's
  cards write to the browser console." (one line: the Puppeteer `page.on('console')` handler moves
  from `browserLog.trace` to `browserLog.debug`).

The compare `v0.15.10...v0.16.0` touches, inside `trmnl-ha/`:
- docs and version strings: `CHANGELOG.md`, `DOCS.md`, `config.yaml` and `ha-trmnl/package.json`
  (version string only, no dependency change), tests, and two sample PNGs under `data/output/` in
  the repo;
- code: `lib/browser/navigation-commands.ts`, `lib/http-router.ts`, `lib/request-handler.ts`,
  `lib/scheduler/params-builder.ts`, `scheduler.ts`, `types/domain.ts` and the new `lib/source-image.ts`.

The Dockerfile is not in the diff (no base-image or `FROM`/`ARG` change). What the code does:
- *Render path, every capture:* `WaitForWebSocketIdle` now ignores only repeat events of a
  subscription it has already seen (`isOnlyRepeatEvents`), not every entity push. The capture can
  start sooner on a busy home. This is the only change that runs on this install's hourly path.
- *New capability:* `POST /api/schedules/<id>/send` reads an optional JSON body `{"image_url": ...}`
  (`http-router.ts`). `executeNow` hands the schedule an in-memory `image_url` (`scheduler.ts`; it is
  not written to disk). `RequestHandler.takeScreenshot` then calls `renderSourceImage`, which
  fetches the URL server-side. Relative paths resolve against `HOME_ASSISTANT_URL`, and the HA
  token is attached only when the origin matches. The image is dithered and delivered like a
  screenshot. The schedule schema gains an optional `image_url?: string | null` that the UI/API can
  persist. Additive: existing `schedules.json` reads unchanged. The live file has 21 keys and no
  `image_url`. Nobody here calls the send endpoint today: the live log has 278 `Cron triggered`
  runs and no manual runs.

The exposure assessment of the new fetch parameter is on the finding record (`security_ref`), not
here. The HTTPRoute stays on `envoy-internal` (LAN-only), and this plan changes no route.

**What this install will observe.** This install logs at DEBUG (2241 `[DEBUG]` lines in the live log;
no `LOG_LEVEL` env and no `/data/options.json`). After the bump, browser-console messages from the
dashboard's cards appear as `[DEBUG] [browser] CONSOLE <ERR|WAR|LOG> ...` lines. That category has
0 lines today. HA-frontend console errors that were always there become visible, so the error grep in
check 4.3 excludes `[browser] CONSOLE` lines. Capture duration may drop (0.15.9 baseline over 278
runs: median 4375 ms, p95 5304 ms, max 8094 ms).

**Pre-existing render state (found during this re-plan, NOT caused by or fixed by this bump).** The
latest delivered PNG (`/data/output/Energy_Dashboard_2026-12-12T16-10-33-697Z.png`) is 227 bytes,
723x394, 1-bit, and decodes to 94 % black pixels. The only white is the bottom margin and rounded
corners, so what reaches the display today is a black rectangle rather than a dashboard. Every gate in
section 4 checks that a capture completes and is delivered. None can check what it shows, because the
pre-bump baseline is already blank. Check 4.4 records the before/after value so the window record
shows whether 0.16.0's wait change alters it. The render problem itself is reported for its own
finding; it is not this plan's work.

**The persistent volume (why plan-generate refused).** PVC `trmnl-ha-data` (1Gi, `longhorn`, RWO,
Longhorn volume `pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8`, attached/healthy, last backup
2026-12-11 23:03Z). `schedules.json` is the only item that cannot be regenerated: 1059 bytes, sha256
`9e0d4c15f57a7228f3915f4a5cdf0572cfc674630ab912959be473f9f192b4cc`, unchanged since 2026-12-09, and
it holds the "Energy Dashboard" schedule. `output/` holds the latest two PNGs, regenerated hourly.
The diff does not touch `lib/scheduleStore.ts`, so the file is read unchanged and is not rewritten
on load. The single-replica RWO trap is covered: the rendered Deployment is `Recreate` (premise
`strategy-recreate`).

**Security driver: this bump is NOT expected to clear F-e4735f2a.** `security_ref: F-e4735f2a`. The
finding record holds the planner's Trivy comparisons. For 0.15.10 (2026-12-09) the fixable set was
identical to 0.15.9. For 0.16.0 (re-measured 2026-12-12) it is again identical to 0.15.9, which
matches the unchanged Dockerfile base and dependency set. The bump moves the image to the newest
upstream tag. After it, the next security-check should file the residual under AR-029
(already-newest) rather than close it. Do NOT close F-e4735f2a with the #732 merge sha. Detail stays
in the DB.

> **Security driver — detail withheld from this public repo.**
> Tracked as **F-e4735f2a** (`security` / severity `critical`).
> Full detail lives on the finding record — it is deliberately not reproduced here.
>
> - Dashboard: `https://sweep.<DOMAIN>/findings/F-e4735f2a`
> - CLI: `runbooks/policy-cli.py finding show F-e4735f2a`
> - Plans: trmnl-ha-0.15.10 (target 0.16.0)

Live 0.15.9 imageID `sha256:767754477a3dc59adee7a1b247ffc5547e2e258d46e7bc01c3c538b82f266434` (pod
`trmnl-ha-655577d4b8-nb99j`, started 2026-12-01 02:39Z, 0 restarts).

Earned autonomy on this component: 7 green / 1 revert in 90 days (the revert was the 0.11.1 hop).
Risk low, capability_change **true** (new server-side fetch parameter), rollback_class git-revert.

## 2. Pre-checks

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"
git fetch origin main
.venv/bin/python3 runbooks/plan-premises.py trmnl-ha-0.15.10 --require-premises
# PASS: every premise PASS, no REFUSED. live-image FAIL showing 0.16.0 -> already applied (e.g. by Step 0): skip section 3,
# run section 4 against the running pod, then retire. Any other live value: re-plan.

gh pr view 732 --json state,mergeable,title -q '.state + " " + .mergeable + " " + .title'
# PASS: "OPEN MERGEABLE feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.0 )".
# FAIL: MERGED (already applied), CLOSED (use the manual edit in 3.1), or a different target in the title (Renovate retargeted: re-plan).
gh pr checks 732
# PASS: Flate Render Gate, Flux Local Diff (helmrelease), Flux Local Diff (kustomization) all pass.

gh pr view 597 --json state -q .state
# PASS: CLOSED (closed before the window, step 3.3). FAIL: OPEN (the 2026-12-14 09:03 snapshot shows it OPEN: listed in
# open-prs.json and in maintenance-plan.json needs_plan as key pr597) -> do step 3.3 first.

# Serialization: app-template-5.4.0 must not have run its B3 batch in this window (same helmrelease.yaml, section 6):
git show origin/main:kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml | grep -c 'version: 5.3.0$'
# PASS: 1 (chart line untouched; measured 2026-12-14). Known-bad: the same grep on a copy with 5.4.0 substituted printed 0.
# 0 means the chart moved: if it moved in THIS window, stop and
# reschedule; if it moved in an earlier window and that plan verified, continue.

TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:usetrmnl/trmnl-ha-amd64:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json" https://ghcr.io/v2/usetrmnl/trmnl-ha-amd64/manifests/0.16.0 | grep -i -e '^HTTP' -e 'docker-content-digest'
# PASS: HTTP/2 200 and digest sha256:f9181ae1b98e6de467ccc39cf3694702e54bee30c53bc752fecda28a7c5461cf (measured 2026-12-12).
# FAIL: 404 (measured 2026-12-12 with a non-existent tag 0.16.999: "HTTP/2 404", no digest line; a bare Accept header also 404s),
# or a different digest (tag re-pushed: re-measure Trivy on the finding record before merging).

# Copy the one non-regenerable file off the PVC (1 KB) and record its hash for check 4.5.
# Write it into the WINDOW AGENT'S OWN session scratchpad (the /private/tmp/claude-501/<session>/scratchpad dir named in
# its environment), not bare /private/tmp; record the absolute path in the execution record (section 5 step 3 reads it).
SCRATCH=/private/tmp/claude-501/<session>/scratchpad     # fill in from the session environment
kubectl exec -n home-automation deploy/trmnl-ha -- cat /data/schedules.json > "$SCRATCH/trmnl-ha-schedules.json.pre-0.16.0"
shasum -a 256 "$SCRATCH/trmnl-ha-schedules.json.pre-0.16.0"
# PASS: 9e0d4c15f57a7228f3915f4a5cdf0572cfc674630ab912959be473f9f192b4cc (unchanged 2026-12-09 .. 2026-12-12). A different hash means
# someone edited the schedule since planning: not a blocker, but use the NEW hash as the 4.5 baseline.

# Render baseline for check 4.4 (informational): size of the newest output PNG on 0.15.9.
kubectl exec -n home-automation deploy/trmnl-ha -- ls -l /data/output
# Record the newest file's byte size (2026-12-12: 226-227 bytes = a near-solid black image, section 1).

kubectl get volume pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8 -n storage -o jsonpath='{.status.state}{" "}{.status.robustness}{" "}{.status.lastBackupAt}{"\n"}'
# PASS: "attached healthy <backup within ~26h>".

# Serialization: home-assistant-2026.11.3 must not be mid-roll (section 6):
kubectl get deploy home-assistant -n home-automation -o jsonpath='{.status.updatedReplicas}/{.status.readyReplicas}/{.status.replicas}{"\n"}'
# PASS: "1/1/1".
```

## 3. Steps

3.1 Merge PR #732 (exactly the one-line tag change at `helmrelease.yaml:33`; checks green). Held update:
operator go required unless a standing decision pre-approves the vetted plan:

```bash
gh pr merge 732 --squash
git fetch origin main && git log -1 --format='%H %s' origin/main
# expect subject "feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.0 ) (#732)"; note the sha for section 5
```

Fallback only if the PR is CLOSED. Dry-tested 2026-12-12 with `/usr/bin/sed -i ''` (BSD) on a scratch copy of
`origin/main:kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml`: one match, resulting diff
`33c33 <               tag: 0.15.9 --- >               tag: 0.16.0`:

```bash
/usr/bin/sed -i '' 's/^\([[:space:]]*tag:\) 0\.15\.9$/\1 0.16.0/' kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml
git diff --stat kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml   # expect 1 file, 1+/1-
git commit --only kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml -m "feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.0 )"
git log -1 --format=%s     # must be YOUR subject; amend before push if not
git show --stat HEAD       # only helmrelease.yaml
git push
```

3.2 Let the Flux webhook reconcile (no manual `flux reconcile`). Expect a ~30-60 s Recreate gap; the
e-ink display keeps its last image. Note the wall-clock time the new pod becomes Ready.

3.3 **PRE-WINDOW (do this as soon as the plan is vetted, NOT after the merge):** close the superseded 0.15.10 PR #597
(branch `renovate/ghcr.io-usetrmnl-trmnl-ha-amd64-0.15.x`). While it is open, every sweep lists it in
`maintenance-plan.py` `needs_plan` (snapshot 2026-12-14 09:03: key `pr597`, dep `ghcr.io/usetrmnl/trmnl-ha-amd64`,
0.15.9 -> 0.15.10, gate `breaking-unverified`) because this plan now carries `pr: 732`, so each sweep dispatches a
redundant 0.15.10 planner; and Step 0 could later evaluate a stale branch. Closing #597 is a GitHub action, not a
cluster change; the section 2 pre-check refuses the window while it is still OPEN.

```bash
gh pr view 597 --json state -q .state      # OPEN on 2026-12-14
gh pr close 597 --comment "Superseded by #732 (0.16.0 contains 0.15.10); plan trmnl-ha-0.15.10."
gh pr view 597 --json state -q .state      # PASS: CLOSED
```

## 4. Verification

Instruments the gates below read (detail in checks 6-8):

- CONTROL: metric kube_pod_container_status_restarts_total — one series for the new pod, value 0 (check 6)
- CONTROL: metric container_memory_working_set_bytes — 30 min max below 0.9 x 1Gi (check 7)
- CONTROL: alertname ContainerOOMKilled — not firing for trmnl-ha 30 min after the roll (check 8)
- CONTROL: alertname ContainerMemoryNearLimit — not firing for trmnl-ha 30 min after the roll (check 8)

1. **Desired state.** `kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'`
   PASS `ghcr.io/usetrmnl/trmnl-ha-amd64:0.16.0`. FAIL prints `...:0.15.9` (not reconciled, or reverted by HelmRelease remediation).
2. **Running generation, not the old one** (rollout status alone green-lights the old generation):
   `kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].status.containerStatuses[0].imageID}{" "}{.items[0].status.containerStatuses[0].restartCount}{" "}{.items[0].status.containerStatuses[0].lastState.terminated.reason}{"\n"}'`
   PASS imageID ends `@sha256:f9181ae1b98e6de467ccc39cf3694702e54bee30c53bc752fecda28a7c5461cf`, restartCount `0`, empty reason.
   FAIL: the 0.15.9 digest `767754477a3d...f266434` (old pod; the live value 2026-12-12), a rising count, or `OOMKilled`. Repeat after 10 min.
3. **CONTENTS ASSERTION: a scheduled capture completes and is delivered on the new pod.** Read from the new pod's own log
   (no `--since`: the log starts at pod start, so old-generation lines cannot count). Wait for the first scheduled run
   *after the next `Running: Energy Dashboard` line*, not a fixed clock time: the cron is `10 * * * *`, but the scheduler
   can align a capture to the device check-in (`Next capture ... aligned to the device check-in`, scheduler.ts:342 at
   v0.16.0; 0 such lines on this install today), so :10 is typical, not guaranteed.

   **Pin the NEW pod by name first** (once check 2 passes). `kubectl logs deploy/trmnl-ha` resolves to whichever pod
   the Deployment picks; a lingering old-generation pod carries 278+ `Completed:` lines (318 on 2026-12-14) and would
   satisfy `completed>=1` without the new image ever capturing. Shell variables do not persist between agent Bash
   calls, so record the literal name in the execution record and paste it into every later command:
   ```bash
   POD=$(kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].metadata.name}'); echo "POD=$POD"
   kubectl get pod $POD -n home-automation -o jsonpath='{.status.containerStatuses[0].imageID}{"\n"}' | grep -c 'f9181ae1b98e6de467ccc39cf3694702e54bee30c53bc752fecda28a7c5461cf$'
   # PASS: 1 (POD is the 0.16.0 pod). FAIL: 0. Known-bad 2026-12-14: on the live 0.15.9 pod trmnl-ha-655577d4b8-nb99j
   # this printed 0 (imageID ...@sha256:767754477a3d...f266434).
   ```
   Then the wait. It is up to ~75 min (next :10 capture, or a check-in-aligned one), past the agent Bash tool's
   10-minute foreground ceiling, and foreground `sleep` is blocked: **launch the loop with `run_in_background: true`**
   (the agent is re-invoked when it exits) or a Monitor until-loop. Do not run it in the foreground:
   ```bash
   # run_in_background: true   (substitute the literal POD name)
   POD=<new-pod-name>; n=0; for i in $(seq 1 75); do n=$(kubectl logs $POD -n home-automation | grep -i -c 'Completed: Energy Dashboard'); [ "$n" -ge 1 ] && break; sleep 60; done; echo "completed=$n"
   ```
   Once it prints, in the foreground:
   ```bash
   POD=<new-pod-name>
   kubectl logs $POD -n home-automation | grep -i -c 'webhook success: http 200'
   kubectl logs $POD -n home-automation | grep -v -F '[browser] CONSOLE' | grep -i -c -E '\[ERROR\]|\[WARN|webhook: FAILED|webhook failed:|Webhook failed: HTTP|Schedule ".*" failed:'
   ```
   PASS: `completed=` >= 1, second count >= 1, third count `0`.
   FAIL: `completed=0` after the loop's 75 min (no capture ran or finished), a second count of 0 (nothing delivered),
   or a third count >= 1. Known-bad for the pinning (dry-run 2026-12-14, 2 iterations, 1 s sleep): a non-existent pod
   name gave `completed=0`, and an empty `POD` makes `kubectl logs` print its usage error, so the count reads 0 (FAIL),
   never a pass. The same loop on the old pod name gave `completed=318`, which is why the name must be the check-2 pod.
   - *How each failure prints (upstream v0.16.0 source).* A capture failure throws before `Completed:` is logged and
     prints `[ERROR] ... Schedule "<name>" failed: <msg>` (scheduler.ts:348). A webhook failure prints
     `[ERROR] ... Schedule "<name>" webhook failed: HTTP <n>` (lib/scheduler/schedule-executor.ts:291), and
     `Webhook failed: HTTP <n>` (lib/scheduler/webhook-delivery.ts:359). `#logResult` still prints `Completed:` when the
     webhook fails, ending `| webhook: FAILED (HTTP <n>)` (schedule-executor.ts:117/125). So `Completed:` alone is not
     delivery; `webhook: FAILED` is in the third grep, and the second count is the success-only line (schedule-executor.ts:262).
     Log level prefixes are `[ERROR]`/`[WARN ]` (lib/logger.ts:51/74, `padEnd(5)`).
   - *Known-bad demonstration (2026-12-12).* Five lines built from those format strings each gave third count 1 when grepped
     alone, and 5 together. A `[DEBUG] [browser] CONSOLE ERR Schedule "x" failed: ...` line gave 0 (exclusion works). The
     second count on the `webhook: FAILED` line gave 0.
   - *Live baseline on 0.15.9 (4763 lines, 11 days).* 278 `Completed: Energy Dashboard`, 556 `webhook success: http 200`
     (two per run), third count 0 (0 `[ERROR]`, 0 `[WARN`, 0 `webhook: FAILED`). So the patterns match real output and
     the counts can read non-zero.
   - *Dedup case.* If `completed` >= 1 but the second count is 0, 0.15.4's upload dedup may have skipped an unchanged image
     (`webhook: skipped, image unchanged`). It forces a resend every 4 h; FAIL only if no success line appears by then.
4. **Render content (informational; cannot FAIL, see section 1).** Record
   `kubectl exec $POD -n home-automation -- ls -l /data/output` (POD = the check 4.3 name) and the new `Completed: ... in <n>ms` duration
   against the section 2 baseline (0.15.9: 226-227 bytes = near-solid black, median 4375 ms). A larger file means 0.16.0's
   websocket-idle change now captures dashboard content. A same-size file means the pre-existing blank render persists
   (tracked separately). Write both numbers into the execution record. Also informational:
   `kubectl logs $POD -n home-automation | grep -c -F '[browser] CONSOLE'` (0 on 0.15.9; >= 1 shows the
   inherited 0.15.10 handler at debug; 0 is acceptable because check 2 already proves the digest).
5. **CONTENTS ASSERTION: the schedule survived the roll.** This is the only non-regenerable file on the PVC:
   `kubectl exec -n home-automation deploy/trmnl-ha -- sha256sum /data/schedules.json`
   PASS: equals the section 2 hash. FAIL: a different hash or "No such file" (then restore from
   `$SCRATCH/trmnl-ha-schedules.json.pre-0.16.0`, the session-scratchpad copy from section 2, via section 5 step 3). Check 3 passing also implies the schedule loaded.
6. **CONTROL: metric kube_pod_container_status_restarts_total** (the restart gate):
   query `kube_pod_container_status_restarts_total{namespace="home-automation",container="app",pod=~"trmnl-ha-.*"}`
   PASS: exactly ONE series, for the NEW pod name, value 0. FAIL: value > 0, or zero series. An empty result is not a
   pass: on 2026-12-09 and 2026-12-12 this query returned 1 series for the live pod (value 0), and the same query with
   a bogus pod regex returned 0, so an empty result is distinguishable and means the gate cannot see.
7. **CONTROL: metric container_memory_working_set_bytes** (OOM headroom; 1Gi limit, F-e8348288 history):
   query `max_over_time(container_memory_working_set_bytes{namespace="home-automation",container="app",pod=~"trmnl-ha-.*"}[30m])`
   for the new pod, after one capture. PASS < 966367641 (0.9 x 1Gi). Baseline on 0.15.9: 531-551 MB (30 min max, 2026-12-12), 615 MB 7-day max.
   FAIL: >= 0.9 x limit, or no series.
8. **CONTROL: alertname ContainerOOMKilled** and **CONTROL: alertname ContainerMemoryNearLimit** (both in
   `kubernetes/apps/monitoring/kube-prometheus-stack/app/container-memory-alerts.yaml`, both carry pod/namespace labels):
   query `ALERTS{alertstate="firing",namespace="home-automation",pod=~"trmnl-ha-.*"}`. PASS: zero series 30 min
   after the roll (pre-change baseline: zero). This zero is trusted because checks 6 and 7 prove the same Prometheus sees
   this pod, and over 14 d `ALERTS` returned 8 series carrying pod labels, so the label shape this query filters on is real.
9. **Floor:** `kubectl get helmrelease trmnl-ha -n home-automation -o jsonpath='{.status.conditions[0].status}'` PASS `True`;
   `kubectl get httproute trmnl-ha -n home-automation -o jsonpath='{.status.parents[0].conditions[?(@.type=="Accepted")].status}'` PASS `True`.

Prometheus access for 6-8: `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3`,
query with `curl -s -G http://localhost:19090/api/v1/query --data-urlencode 'query=<q>'`, then `kill $PF 2>/dev/null`.

## 5. Rollback

Nothing forward-only. No migration, no appstore pull. `output/` is regenerated hourly. `/data/schedules.json` stays
readable in both directions. 0.16.0 only adds an optional `image_url` key, and only if someone saves one through the
UI/API: a manual send with `image_url` is kept in memory (`scheduler.ts` `executeNow`: `{ ...schedule, image_url }`) and
is not persisted. 0.15.9's loader keeps unknown keys (`lib/scheduleStore.ts` at v0.15.9, `migrateSchedule` returns
`{ ...schedule, ... }`) and its `buildParams` never reads `image_url` (`lib/scheduler/params-builder.ts` at v0.15.9). So a
reverted pod meeting a file that carries `image_url` loads it and renders the dashboard screenshot instead of the image.
It does not fail to load.

1. `git revert --no-edit <merge-sha-of-PR-732>` (restores `tag: 0.15.9`). The revert creates the commit; confirm
   `git log -1 --format=%s` reads `Revert "feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.0 ) (#732)"`
   (fallback path: `Revert "feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.0 )"`) and
   `git show --stat HEAD` lists only `helmrelease.yaml`, then `git push`. Let the webhook reconcile.
2. Confirm with section 4 checks 1-3, expecting tag `0.15.9` and imageID digest
   `sha256:767754477a3dc59adee7a1b247ffc5547e2e258d46e7bc01c3c538b82f266434`.
3. Restore the schedule file only if check 5 failed (schedule lost or altered), or if an `image_url` was saved after the bump
   and the pre-bump behaviour must be exact. Restore the file captured in section 2 (same `$SCRATCH` session-scratchpad
   path recorded in the execution record; re-check its sha256 against the section 2 hash before writing):
   `kubectl exec -i -n home-automation deploy/trmnl-ha -- sh -c 'cat > /data/schedules.json' < "$SCRATCH/trmnl-ha-schedules.json.pre-0.16.0"`
   This is app config on a PVC with no GitOps path, so the CLAUDE.md in-pod exception applies; report it. Then run
   `kubectl rollout restart deploy/trmnl-ha -n home-automation` so the scheduler re-reads the file, and re-run check 5.
   Secondary source: the Longhorn backup of `pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8` (daily, CronJob
   `storage/daily-backup-all-volumes`, 23:00 UTC).
4. The HelmRelease also has `upgrade.remediation.strategy: rollback` (3 retries), so a failed Helm upgrade reverts itself
   before any manual step. A revert leaves F-e4735f2a and F-127a4bdb open. Do not reopen #597.

## 6. Interference notes

- Touches only `home-automation`; Recreate gives a ~30-60 s render gap, the display keeps its last image.
- Reads Home Assistant at `home-assistant.home-automation.svc` but never restarts it (no `ha-voice-link` gate needed).
  **Serialize with `home-assistant-2026.11.3`** (in `conflicts_with`; ref re-checked 2026-12-14: file present, status
  draft, target 2026.12.1). Live HA already runs `ghcr.io/home-assistant/home-assistant:2026.12.2` (read 2026-12-14),
  so that plan is likely retired this round. When it goes, replace the ref with the live successor HA plan (if one
  exists), or drop it with a dated comment; a ref to a deleted file raises DEAD-REF in `--validate`. While HA rolls, 0.15.7+ skips captures, and navigation/auth
  errors would make check 4.3 fail falsely. Run before HA or after HA's own verification has passed. The HA plan
  does not list this plan back; the conflict is declared here (`--validate` checks refs, not reciprocity).
- `shared: [monitoring]` because checks 6-8 read Prometheus. `kube-prometheus-stack-94.7.1` (exclusive: true, lists this
  plan back) is in `conflicts_with`; it replaces the superseded `kube-prometheus-stack-94.5.0`.
- **Serialize with `app-template-5.4.0`** (in `conflicts_with`, added 2026-12-14; that plan lists this one back). Its B3
  batch (`chore(app-template): chart 5.3.0 -> 5.4.0, B3 (home-automation)`) edits the chart line of the SAME
  `kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml` (`version: 5.3.0`, line 11; this plan edits line 33).
  A chart upgrade in the same window makes checks 1-3 unattributable (a Helm upgrade plus an image roll) and the two
  commits would race on one file. Run in different windows; the section 2 chart-line pre-check enforces it.
- `longhorn-priority-class-critical` (sun-attended 2026-12-27, exclusive) restarts trmnl-ha in its tier 4. It is exclusive,
  so the scheduler will not co-slot it. No declaration is needed here.
- **Window class: attended only.** The derived class is HUMAN-GATED (`capability_change: true`; snapshot 2026-12-14
  `execution_classes`: "capability-changing -- human-gated by policy"), so this plan never runs in the unattended 03:30
  nightly; it needs an operator GO in a sat-/sun-attended window. Check 4.3 waits up to 60 min after the roll for the
  next :10 capture (`10 * * * *`, +<=30 s jitter; a check-in-aligned capture can shift it), so start the roll shortly
  before :10 when the window allows; `est_duration_min` assumes that.
- PR hygiene: #597 (0.15.10) is closed BEFORE the window (step 3.3, enforced by a section 2 pre-check). While open it
  keeps the `pr597` entry in `needs_plan` and every sweep dispatches a redundant 0.15.10 planner.
- Do not use or edit `trmnl-ha-0.15.1.md`: it is `status: executed` and was never retired (file still present).
  Its retirement belongs to the close-out of that plan, not to this one.
- Findings: **F-f1c20bc7** is the version finding for this exact cell (`0.15.9 -> 0.16.0 (minor)`, first_seen
  2026-12-14 02:20Z). After section 4 passes, close it with the #732 merge sha
  (`runbooks/policy-cli.py finding close F-f1c20bc7 --reason "trmnl-ha 0.16.0 live, plan trmnl-ha-0.15.10 verified" --commit <merge-sha-of-PR-732>`;
  `--reason` is required). **F-127a4bdb** (the 0.15.10 cell, last_seen 2026-12-10) closes as superseded
  (`--reason "superseded by 0.16.0 (F-f1c20bc7)"`, no `--commit`). F-e4735f2a stays open (section 1).
