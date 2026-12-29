---
plan_id: trmnl-ha-0.15.10                 # id kept on every re-plan (README "keep the plan_id"); target: is authoritative
component: trmnl-ha
pr: 732                               # renovate, now "0.15.9 → 0.16.4" (read 2026-12-29); one-line tag change at helmrelease.yaml:33. Supersedes #597 (0.15.10).
kind: image
current: "0.15.9"                     # live deployment image, re-read from the cluster 2026-12-29
target: "0.16.4"
retargeted_from: "0.16.2"             # 2026-12-29 (before that 0.16.1, 0.16.0, 0.15.10): 0.16.4 is the stable head and contains all of them (section 1)
update_type: minor                    # 0.x line move 0.15 -> 0.16: the minor is the breaking axis
risk: low                             # one Deployment, Recreate; small code diff + Debian/Chromium package refresh; PVC holds a 1 KB schedule file + regenerable PNGs
est_duration_min: 60                  # ~2 min roll + up to ~60 min wait for the next :10 capture; checks 7-8 (30 min) overlap that wait. ~40 if merged just before :10
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources: [helmrelease/trmnl-ha, deployment/trmnl-ha, pvc/trmnl-ha-data, httproute/trmnl-ha, service/trmnl-ha]
  shared: [monitoring]                # READ-only: section 4 reads Prometheus (restart/memory series, ALERTS). No gateway, Authentik, DNS, CNI or Longhorn change.
depends_on: []
conflicts_with:
  # window-level conflicts only (ed9255bf1); re-checked 2026-12-29: every ref is open and lists this plan back.
  # Other node-roll/CNI plans (cilium-1.20.6, talos-hardware-watchdog) are exclusive: true, so they can never share a slot
  - app-template-5.4.0                # (a) same HelmRelease + file: trmnl-ha helmrelease.yaml chart line (B3)
  - longhorn-priority-class-critical  # (a)+(b) scales deployment/trmnl-ha itself and detaches pvc/trmnl-ha-data; exclusive
  - longhorn-1.13.0                   # (b) swaps Longhorn control plane under RWO pvc/trmnl-ha-data; one-way, exclusive
  - talos-linux-1.14.6                # (b) node roll evicts trmnl-ha pod, voids check 6 (restart=0) and roll attribution
  - etcd-timeouts-5000-500            # (b) restarts etcd/apiserver (per-node reboots) under the HelmRelease upgrade + roll
  - helm-drift-detection              # (a)+(c) patches helmrelease/trmnl-ha; its no-Helm-upgrade rev gates need it last/only
  - flux-reconciler-impersonation     # (b) swaps identity applying helmrelease/trmnl-ha; reconcile failure unattributable
exclusive: false
security_ref: F-e4735f2a
capability_change: true               # 0.16.0 adds an `image_url` body parameter on the schedule send endpoint that makes the pod fetch an image server-side (lib/source-image.ts); 0.16.1 to 0.16.4 add no feature
rollback_class: git-revert            # nothing forward-only: no migration; lib/scheduleStore.ts is byte-identical at 0.15.9, 0.16.1, 0.16.2 and 0.16.4
finding_refs: [F-e4735f2a, F-f1c20bc7]   # F-f1c20bc7 = the version cell (title read 0.15.9 -> 0.16.2 on 2026-12-29; the next version check moves it to 0.16.4). F-127a4bdb (0.15.10 cell) dropped: resolved 2026-12-21
status: draft   # 2026-12-29 re-planned 0.16.2 -> 0.16.4; needs a plan-reviewer pass
window: null    # SUGGESTED: sun-attended:2027-01-03, only if edot-collector-0.167.0 does not take that slot; else sun-attended:2027-01-17 (section 6)
premises:
  - id: live-image-is-0.15.9
    why: "The plan moves 0.15.9 -> 0.16.4. If live already shows 0.16.4 the work is applied (retire the plan); anything else means current: is wrong and the plan must be re-planned."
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
generated: "2026-12-29"
---

# trmnl-ha: 0.15.9 -> 0.16.4 (0.x minor; re-planned from 0.16.2)

## 1. Summary & why held

`trmnl-ha` (namespace `home-automation`, bjw-s app-template 5.3.0, one Deployment, live strategy
`Recreate`) renders a Home Assistant dashboard to a 1-bit PNG on the schedule's cron `10 * * * *`
(+ up to 30 s jitter) and POSTs it to a TRMNL e-ink display via webhook.

**Why held.** 0.15 -> 0.16 is a 0.x release-line move, where the minor is the breaking axis.

**Why re-planned (2026-12-29).** Upstream shipped 0.16.3 and 0.16.4 on 2026-12-28 and PR #732 moved to 0.16.4. This plan
pins the image digest, so the refiner stopped on "digest-pinned-target". The digest is now re-derived from the registry.

**0.16.4 is the stable head** (all read 2026-12-29):
- GitHub release `v0.16.4`: `prerelease: false`, `draft: false`, published 2026-12-28 18:10Z. The repo's `releases/latest`
  is `v0.16.4`, and its release workflow run succeeded.
- Registry: tags `latest` and `0.16.4` return the same digest, `sha256:81c2b2031e33c66677d780877acb0e0468651eeaf013714f210bd3c0f8525fc8`.
  The image label `org.opencontainers.image.version` is `0.16.4`. tags/list ends `0.16.2, 0.16.3, 0.16.4`.
- *Coverage may still print "CHANNEL UNRESOLVED" for this component.* `coverage.py` fills `channel_head` only for components
  with a `max:` rule in `auto-update-policy.yaml`, and trmnl-ha has none. That is a tooling gap, not evidence against the release.
- The upstream repo is a monorepo: `terminus-v*` and `larapaper-v*` releases sit between the `v*` ones, so
  "newest release in the repo" is not reliably this component. Read only the plain `v*` tags.

**Why 0.16.4 and not 0.16.2.** 0.16.3 and 0.16.4 contain only fixes, no new
feature. They share every OS, Chromium, Bun, Node and `node_modules` layer with 0.16.2, and #732 no longer offers 0.16.2.

**Why not stay on 0.15.10.** It changes one log level, gets no further fixes, and would need a second roll
to reach 0.16. 0.16.4 contains it. Nothing found in 0.16.x breaks this install.

**What changed, 0.15.9 -> 0.16.4** (CHANGELOG plus the source diff):

| Version | Change | Effect here |
|---|---|---|
| 0.15.10 | Browser-console messages move from trace to debug | This install logs at DEBUG, so `[browser] CONSOLE ...` lines appear (0 today). Check 4.3 excludes them |
| 0.16.0 | *Added:* `POST /api/schedules/<id>/send` accepts `image_url`; the pod fetches and dithers that image (#174, #199) | New capability, so `capability_change: true`. Nothing here calls the endpoint |
| 0.16.0 | *Fixed:* history graph cards no longer hold every capture for 12 s (#128, #198) | Runs on every hourly capture; the picture may be taken sooner |
| 0.16.1 | *Fixed:* a schedule aligned to the device check-in "now uploads once per check-in instead of twice" (#211, #214) | See the next paragraph |
| 0.16.2 | *Fixed:* the same double upload when a long playlist makes the device check in later than forecast (#215) | No effect until uploads succeed; see below |
| 0.16.3 | Stricter address handling (see the upstream release notes). A Home Assistant address that redirects elsewhere no longer works | Checked below: no effect on our schedule |
| 0.16.4 | *Fixed:* limits on image size (1-4000 px per side, at most 3840x2160 pixels, crop included), extra wait (30 s) and `image_url` downloads (50 MB, 65 megapixels, 30 s, one at a time) (#217, #218, #219) | Our schedule is far below every limit |

*0.16.1 code* is confined to `lib/scheduler/check-in-alignment.ts`, `schedule-executor.ts`,
`webhook-delivery.ts`, `scheduler.ts` and `types/domain.ts`. The app now also reads `following_check_in_at` from
TRMNL's reply. Alignment is on unless `align_to_check_in` is `false`, and our schedule does not set the key.
On 0.15.9, 498 successful uploads produced 0 `Next capture ... aligned` lines. 0.16.1 can plan a capture in
a case where 0.15.9 planned none (next check-in already covered), so **captures may move away from :10 once
uploads succeed**. That is intended upstream behaviour, not a fault. Pending captures live in memory only, so the first
capture on a new pod is always the :10 cron run.

*0.16.2 code* (compare `v0.16.1...v0.16.2`: 2 commits, 5 files) changes only `lib/scheduler/check-in-alignment.ts`, +14/-1; the rest
is the changelog, two version strings and a unit test. The app now remembers which check-in an aligned capture was timed for. If TRMNL
then reports that check-in up to 5 min later than forecast, it plans for the following one instead of capturing again. Upstream's stated
cost: "When a device is late, its image can be a few minutes older". This path needs a successful upload first, so it stays idle while
the webhook returns 404. Log formats, the webhook code and the schedule file format are unchanged, so the section 4 patterns still hold.

*0.16.3 and 0.16.4 code* (compare `v0.16.2...v0.16.4`: 5 commits; besides tests, docs and version strings it touches `error.ts`,
`main.ts`, `screenshot.ts` and, in `lib/`, `browser/navigation-commands.ts`, `request-handler.ts`, `scheduler/params-builder.ts`,
`source-image.ts` and the new `image-size.ts` and `web-address.ts`). Checked against this install on 2026-12-29:
- **Size limits.** The schedule is 800x480 with a 723x394 crop, `wait: null`, no `image_url`: all inside the limits. A schedule above
  the size limit would be kept but send nothing, so re-check this if the schedule changes before the window (section 2).
- **Home Assistant login.** Upstream warns that dashboards show the login page if the configured address redirects elsewhere. Ours does
  not: `HOME_ASSISTANT_URL` plus the dashboard path answers `200` with no `Location`, asked from inside the pod (section 2 repeats it).
  A login page would still log `Completed:`, so check 4.4 looks at the picture as well.
- **Fewer self-restarts.** The app now exits on an unhandled rejection only for its own browser error types, no longer for any message
  that contains "browser", "chromium" or "puppeteer". Such an error now leaves the pod running with an `[ERROR] ... Unhandled Rejection`
  line, so restart count 0 alone proves less than before; check 4.3 catches the line. The 0.15.9 log has 0 of them in 28 days.
- **Direct callers.** The 28-day log has 0 `Screenshot request:` lines, so nothing here depends on the request format.
- Webhook delivery, the scheduler, log formats and the schedule file format are unchanged, so the section 4 patterns still hold.

*Operator follow-up, not part of this plan.* The v0.16.3 release notes contain a recommendation for after the update. Put it to the
operator at the GO and act on it only after section 4 has passed; our own assessment belongs on `security_ref`, not here.

*Image.* The Dockerfile is byte-identical to v0.15.9, but 0.16.1 and later were built on refreshed Debian
packages: 33 OS packages moved, including `chromium` 156.0.8078.108 -> 156.0.8078.149, `libc6` and `libtiff6`.
0.16.0 had the same OS packages as 0.15.9.
0.16.4 has the same OS, Chromium, Bun, Node and `node_modules` layers as 0.16.2 (13 of 16 layer digests identical, compared 2026-12-29; the other
3 hold `package.json`, the app source and the entrypoint script), and 0.16.2 the same as 0.16.1.
`bun.lock` is unchanged since 0.15.9. Chromium is the renderer, so check 4.4
gates on the rendered picture.

**Pre-existing fault: uploads to TRMNL have failed since 2026-12-21 21:10Z.** Every run on the unchanged
0.15.9 pod now ends `webhook: FAILED (HTTP 404)`: 174 of 174 runs up to 2026-12-29 02:10Z, after 498 clean ones.
No commit touched this app in that time. The display has had no new picture since then. The
cause is not established; a 404 from TRMNL's plugin address suggests the plugin or its webhook was
removed or replaced on the TRMNL side. **This bump does not fix it.** The previous version of this plan required a
`webhook success` line, which would have failed and rolled back a good upgrade. Check 4.3 now compares with the
pre-roll baseline. Fixing the webhook first is better, because only then can delivery on 0.16.4 be proven.

**Render state.** The near-black pictures recorded on 2026-12-12 (226-229 bytes) lasted from 2026-12-11 17:10Z
to 2026-12-15 and ended without a change to this app. The picture of 2026-12-24 15:10Z is a readable price chart
(1653 bytes), and the two newest on 2026-12-29 are 1579 and 1578 bytes. As of 2026-12-24, all 465 healthy captures were 1417-1871 bytes; all 100 blank ones were under 230.

**Persistent volume.** PVC `trmnl-ha-data` (1Gi, `longhorn`, RWO, Longhorn volume
`pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8`, attached/healthy, last backup 2026-12-28 23:08Z).
`schedules.json` is the only item that cannot be regenerated: 1059 bytes, sha256
`9e0d4c15f57a7228f3915f4a5cdf0572cfc674630ab912959be473f9f192b4cc`, re-read unchanged 2026-12-29. `output/`
holds the latest two PNGs. A `schedules.json.backup.20261229` (1059 bytes) appeared beside it on 2026-12-29 00:51 local time: its
origin was not checked, but someone may be about to edit the schedule, so the hash can change before the window. Leave that file alone.

**Security driver: this bump is NOT expected to clear F-e4735f2a.** `security_ref: F-e4735f2a`. Do NOT close
that finding with the #732 merge sha. After the bump the next security-check should re-classify the residual
under AR-029 (already-newest). Detail stays in the DB:

> - Dashboard: `https://sweep.<DOMAIN>/findings/F-e4735f2a`
> - CLI: `runbooks/policy-cli.py finding show F-e4735f2a`

The exposure assessment of the new fetch parameter is on the same record. The HTTPRoute stays on
`envoy-internal` (LAN-only), and this plan changes no route.

## 2. Pre-checks

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"
git fetch origin main
.venv/bin/python3 runbooks/plan-premises.py trmnl-ha-0.15.10 --require-premises
# PASS: every premise PASS, no REFUSED. live-image FAIL showing 0.16.4 -> already applied: skip section 3,
# run section 4 against the running pod, then retire. Any other live value: re-plan.

gh pr view 732 --json state,mergeable,title -q '.state + " " + .mergeable + " " + .title'
# PASS: "OPEN MERGEABLE feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.4 )" (measured 2026-12-29).
# FAIL: MERGED (already applied), CLOSED (use the manual edit in 3.1), or another target in the title (re-plan).
gh pr checks 732
# PASS: Flate Render Gate, Flux Local Diff (helmrelease), Flux Local Diff (kustomization) all pass.

gh pr view 597 --json state -q .state
# PASS: CLOSED. FAIL: OPEN (the state on 2026-12-29) -> do step 3.3 first.

# app-template-5.4.0 must not have run its B3 batch in THIS window (same helmrelease.yaml):
git show origin/main:kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml | grep -c 'version: 5.3.0$'
# PASS: 1. 0 means the chart moved: in THIS window, stop and reschedule; in an earlier, verified window, continue.

TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:usetrmnl/trmnl-ha-amd64:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json" https://ghcr.io/v2/usetrmnl/trmnl-ha-amd64/manifests/0.16.4 | grep -i -e '^HTTP' -e 'docker-content-digest'
# PASS: HTTP/2 200 and the 0.16.4 digest sha256:81c2b2031e33c66677d780877acb0e0468651eeaf013714f210bd3c0f8525fc8.
# FAIL: 404, or a different digest (tag re-pushed: re-check what changed before merging).

# DELIVERY BASELINE for check 4.3. Record the output; it selects mode A or B.
kubectl logs -n home-automation deploy/trmnl-ha | grep -F 'Completed: Energy Dashboard' | tail -1 | sed 's/.*webhook: //'
# "200 OK" -> mode A (delivery is provable).
# "FAILED (HTTP 404)" (measured 2026-12-29) -> mode B. Tell the operator at the GO that delivery cannot be verified.
# Anything else, or empty -> STOP: a new fault; re-plan.

# RENDER BASELINE for check 4.4: size of the newest PNG.
kubectl exec -n home-automation deploy/trmnl-ha -- sh -c 'stat -c %s "/data/output/$(ls -t /data/output | head -1)"'
# PASS: >= 1000 (1578 on 2026-12-29). Under 1000: the blank-render fault is back BEFORE the bump -> postpone, 4.4 could not judge.

# HOME ASSISTANT ADDRESS must not redirect (0.16.3 logs in only on the exact configured address):
kubectl exec -n home-automation deploy/trmnl-ha -- sh -c 'bun -e "const r=await fetch(process.env.HOME_ASSISTANT_URL+\"/dashboard-controls/energy-trmnl\",{redirect:\"manual\"});console.log(r.status,r.headers.get(\"location\"))"'
# PASS: "200 null" (measured 2026-12-29). FAIL: a 30x and an address -> stop: 0.16.4 would render the login page; re-plan.

# SCHEDULE inside the 0.16.4 size limits. Prints numbers and true/false only, never the webhook address.
kubectl exec -n home-automation deploy/trmnl-ha -- cat /data/schedules.json | python3 -c "import sys,json;[print(s['viewport']['width'],s['viewport']['height'],s['crop']['width'],s['crop']['height'],s['wait'],bool(s.get('image_url'))) for s in json.load(sys.stdin)]"
# PASS: one line "800 480 723 394 None False" (measured 2026-12-29). FAIL: a side above 4000, more than 8294400 pixels, a second line
# (another schedule), or True -> the schedule was changed; check it against section 1 before going on.

# Copy the one non-regenerable file off the PVC (1 KB) and record its hash for check 4.5. Use the WINDOW AGENT'S OWN
# session scratchpad and note the absolute path in the execution record. The file holds the webhook address, which is a
# credential: never print or commit it, and delete the copy after section 4 passes.
SCRATCH=/private/tmp/claude-501/<session>/scratchpad     # fill in from the session environment
kubectl exec -n home-automation deploy/trmnl-ha -- cat /data/schedules.json > "$SCRATCH/trmnl-ha-schedules.json.pre-0.16.4"
shasum -a 256 "$SCRATCH/trmnl-ha-schedules.json.pre-0.16.4"
# Expected 9e0d4c15f57a7228f3915f4a5cdf0572cfc674630ab912959be473f9f192b4cc. A different hash means the schedule was
# edited since planning (expected if the operator repaired the webhook): not a blocker, use the NEW hash in 4.5.

kubectl get volume pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8 -n storage -o jsonpath='{.status.state}{" "}{.status.robustness}{" "}{.status.lastBackupAt}{"\n"}'
# PASS: "attached healthy <backup within ~26h>".

kubectl get deploy home-assistant -n home-automation -o jsonpath='{.status.updatedReplicas}/{.status.readyReplicas}/{.status.replicas}{"\n"}'
# PASS: "1/1/1" (captures read Home Assistant; do not start while it is rolling).
```

## 3. Steps

3.1 Merge PR #732 after the operator GO. To shorten the wait in 4.3, merge a few minutes before :10:

```bash
gh pr merge 732 --squash
git fetch origin main && git log -1 --format='%H %s' origin/main
# expect subject "feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.4 ) (#732)"; note the sha for section 5
```

Fallback only if the PR is CLOSED. Dry-tested 2026-12-29 with BSD sed on a scratch copy: one match, resulting diff
`33c33 <               tag: 0.15.9 --- >               tag: 0.16.4`:

```bash
/usr/bin/sed -i '' 's/^\([[:space:]]*tag:\) 0\.15\.9$/\1 0.16.4/' kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml
git diff --stat kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml   # expect 1 file, 1+/1-
git commit --only kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml -m "feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.4 )"
git log -1 --format=%s     # must be YOUR subject; amend before push if not
git show --stat HEAD       # only helmrelease.yaml
git push
```

3.2 Let the Flux webhook reconcile (no manual `flux reconcile`). Expect a ~30-60 s Recreate gap; the e-ink
display keeps its last image. Note the time the new pod becomes Ready.

3.3 **PRE-WINDOW:** close the superseded 0.15.10 PR. While it is open, a sweep can dispatch another 0.15.10
planner for it.

```bash
gh pr view 597 --json state -q .state      # OPEN on 2026-12-29
gh pr close 597 --comment "Superseded by #732 (0.16.4 contains 0.15.10); plan trmnl-ha-0.15.10."
gh pr view 597 --json state -q .state      # PASS: CLOSED
```

## 4. Verification

Instruments the gates below read (detail in checks 6-8):

- CONTROL: metric kube_pod_container_status_restarts_total — one series for the new pod, value 0 (check 6)
- CONTROL: metric container_memory_working_set_bytes — 30 min max below 0.9 x 1Gi (check 7)
- CONTROL: alertname ContainerOOMKilled — not firing for trmnl-ha 30 min after the roll (check 8)
- CONTROL: alertname ContainerMemoryNearLimit — not firing for trmnl-ha 30 min after the roll (check 8)

1. **Desired state.** `kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'`
   PASS `ghcr.io/usetrmnl/trmnl-ha-amd64:0.16.4`. FAIL prints `...:0.15.9` (not reconciled, or reverted by HelmRelease remediation).
2. **Running generation, not the old one:**
   `kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].status.containerStatuses[0].imageID}{" "}{.items[0].status.containerStatuses[0].restartCount}{" "}{.items[0].status.containerStatuses[0].lastState.terminated.reason}{"\n"}'`
   PASS imageID ends `@sha256:81c2b2031e33c66677d780877acb0e0468651eeaf013714f210bd3c0f8525fc8`, restartCount `0`, empty reason.
   FAIL: the 0.15.9 digest `767754477a3d...f266434` (old pod), a rising count, or `OOMKilled`. Repeat after 10 min.
3. **CONTENTS ASSERTION: a scheduled capture completes on the new pod, with no error that 0.15.9 did not already have.**
   Measured by the new pod's own log, compared to the section 2 delivery baseline.

   **Pin the NEW pod by name** once check 2 passes, and paste the literal name into every later command (shell variables
   do not persist between agent calls; an old pod carries hundreds of `Completed:` lines and would satisfy the count):
   ```bash
   kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].metadata.name}{"\n"}'
   ```
   Then wait for the :10 run. **Launch with `run_in_background: true`** (it can exceed the 10-minute foreground limit):
   ```bash
   POD=<new-pod-name>; n=0; for i in $(seq 1 75); do n=$(kubectl logs $POD -n home-automation | grep -c -F 'Completed: Energy Dashboard'); [ "$n" -ge 1 ] && break; sleep 60; done; echo "completed=$n"
   ```
   Once it prints `completed=` >= 1 (`completed=0` after 75 min is a FAIL), run in the foreground:
   ```bash
   POD=<new-pod-name>
   # (a) delivery result of the new pod's last run
   kubectl logs $POD -n home-automation | grep -F 'Completed: Energy Dashboard' | tail -1 | sed 's/.*webhook: //'
   # (b) all error/warning lines
   kubectl logs $POD -n home-automation | grep -v -F '[browser] CONSOLE' | grep -i -c -E '\[ERROR\]|\[WARN|webhook: FAILED|webhook failed:|Schedule ".*" failed:'
   # (c) the same, without the pre-existing HTTP 404 lines
   kubectl logs $POD -n home-automation | grep -v -F '[browser] CONSOLE' | grep -i -E '\[ERROR\]|\[WARN|webhook: FAILED|webhook failed:|Schedule ".*" failed:' | grep -v -c -E '[Ww]ebhook failed: HTTP 404$|webhook: FAILED \(HTTP 404\)$'
   ```
   - **Mode A (baseline `200 OK`).** PASS: (a) `200 OK` and (b) `0`. FAIL: anything else, HTTP 404 included.
   - **Mode B (baseline `FAILED (HTTP 404)`).** PASS: (c) `0`, and (a) is `FAILED (HTTP 404)` or `200 OK`. If (a) is still
     404, write **"delivery NOT verified, pre-existing HTTP 404"** in the execution record; do not report the display as
     working, and do not roll back for it. FAIL: (c) >= 1, or any other status in (a).
   - *Known-bad demonstration (2026-12-24).* Four sample lines (webhook 422, `FAILED (HTTP 500)`, `failed: Timeout`,
     webhook 404) gave (c) = 3: the three new faults count, the 404 does not. On the live 0.15.9 log (c) = 0 (re-run 2026-12-29).
   - *How a failed capture prints (v0.16.4 source; `scheduler.ts` unchanged since v0.16.2).* It throws before `Completed:` and logs
     `[ERROR] ... Schedule "<name>" failed: <msg>` (scheduler.ts), so both the loop and (c) see it.
4. **CONTENTS ASSERTION: the new Chromium renders a dashboard, not a blank.** Measured by the newest PNG's size, compared to
   the section 2 render baseline, after check 3:
   ```bash
   kubectl exec <new-pod-name> -n home-automation -- sh -c 'f=$(ls -t /data/output | head -1); echo "$f $(stat -c %s "/data/output/$f")"'
   ```
   PASS: the file name's UTC timestamp is later than the new pod's start, and the size is >= 1000. FAIL: under 1000 (the known blank
   render was 226-229 bytes; healthy ones 1417-1871), or only an older file. On a small file, wait for one more capture:
   blanks have occurred on 0.15.9 too. A second blank is a rollback. Then copy the PNG to the scratchpad and look at it:
   it must show the price chart with axis labels, not a Home Assistant login page (0.16.3 login change, section 1). A login page is a rollback. Record the `Completed: ... in <n>ms` duration (0.15.9 over 672 runs: median
   4356 ms, p95 5108 ms, max 12405 ms); it is informational.
5. **CONTENTS ASSERTION: the schedule survived the roll:**
   `kubectl exec <new-pod-name> -n home-automation -- sha256sum /data/schedules.json`
   PASS: equals the section 2 hash. FAIL: a different hash or "No such file" (then section 5 step 3).
6. **CONTROL: metric kube_pod_container_status_restarts_total:**
   query `kube_pod_container_status_restarts_total{namespace="home-automation",container="app",pod=~"trmnl-ha-.*"}`
   PASS: exactly ONE series, for the NEW pod name, value 0. FAIL: value > 0, or zero series (it returned 1 series on
   2026-12-29, so an empty result means the gate cannot see).
7. **CONTROL: metric container_memory_working_set_bytes** (1Gi limit, F-e8348288 history):
   query `max_over_time(container_memory_working_set_bytes{namespace="home-automation",container="app",pod=~"trmnl-ha-.*"}[30m])`
   for the new pod, after one capture. PASS < 966367641 (0.9 x 1Gi). Baseline on 0.15.9: 551 MB (30 min max), 601 MB
   (7-day max), 2026-12-29. FAIL: >= 0.9 x limit, or no series.
8. **CONTROL: alertname ContainerOOMKilled** and **CONTROL: alertname ContainerMemoryNearLimit** (both in
   `kubernetes/apps/monitoring/kube-prometheus-stack/app/container-memory-alerts.yaml`):
   query `ALERTS{alertstate="firing",namespace="home-automation",pod=~"trmnl-ha-.*"}`. PASS: zero series 30 min after the
   roll (baseline 2026-12-29: zero). The zero is trusted because checks 6 and 7 prove the same Prometheus sees this pod.
9. **Floor:** `kubectl get helmrelease trmnl-ha -n home-automation -o jsonpath='{.status.conditions[0].status}'` PASS `True`;
   `kubectl get httproute trmnl-ha -n home-automation -o jsonpath='{.status.parents[0].conditions[?(@.type=="Accepted")].status}'` PASS `True`.

Prometheus access for 6-8: `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3`,
query with `curl -s -G http://localhost:19090/api/v1/query --data-urlencode 'query=<q>'`, then `kill $PF 2>/dev/null`.

## 5. Rollback

Nothing forward-only: no migration, and `/data/schedules.json` stays readable in both directions. 0.16.x only adds an optional
`image_url` key, saved only if someone sets it through the UI/API. 0.15.9 keeps unknown keys and ignores this one.

1. `git revert --no-edit <merge-sha-of-PR-732>` (restores `tag: 0.15.9`). Confirm `git log -1 --format=%s` starts
   `Revert "feat(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.16.4 )` and `git show --stat HEAD` lists only
   `helmrelease.yaml`, then `git push`. Let the webhook reconcile.
2. Confirm with section 4 checks 1-4, expecting tag `0.15.9` and imageID digest
   `sha256:767754477a3dc59adee7a1b247ffc5547e2e258d46e7bc01c3c538b82f266434`.
3. Restore the schedule file only if check 5 failed. Re-check the copy's sha256 against the section 2 hash first:
   `kubectl exec -i -n home-automation deploy/trmnl-ha -- sh -c 'cat > /data/schedules.json' < "$SCRATCH/trmnl-ha-schedules.json.pre-0.16.4"`
   This is app config on a PVC with no GitOps path, so the CLAUDE.md in-pod exception applies; report it. Then run
   `kubectl rollout restart deploy/trmnl-ha -n home-automation` and re-run check 5. Secondary source: the Longhorn backup
   of `pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8` (CronJob `storage/daily-backup-all-volumes`, 23:00 UTC).
4. The HelmRelease also has `upgrade.remediation.strategy: rollback` (3 retries), so a failed Helm upgrade reverts itself.
   A revert leaves F-e4735f2a and F-f1c20bc7 open. Do not reopen #597.

## 6. Interference notes

- **Window class: attended only.** The derived class is HUMAN-GATED (`capability_change: true`), so this never runs in the
  unattended nightly. It needs an operator GO in a sat- or sun-attended window.
- **Slot (occupancy read 2026-12-29). `sun-attended:2027-01-03` still stands, with one condition.** It holds only
  `otbr-thread-rcp-recovery`: 130 + 60 = 190 of 220 min, no conflict declared on either side. But `edot-collector-0.167.0`
  (draft, 50 min) suggests the same slot, and all three need 240 min. Whichever of the two is slotted first gets it.
  - Run order: otbr FIRST, as its own `window:` comment sets (the only one-way step in that window), trmnl-ha SECOND.
    If fewer than 60 min remain after otbr's gates, postpone this plan; nothing is lost by waiting.
  - Else `sun-attended:2027-01-17`: holds `talos-rps-udev-cleanup` (80 + 60 = 140 of 220 min, no conflict). Run trmnl-ha after
    that plan's node gates are green.
  - Not `sun-attended:2027-01-10`: `helm-drift-detection` is there and conflicts. Not `sat-attended:2027-01-09`: `app-template-5.4.0`.
- **Fix the webhook first if possible (operator).** With HTTP 404 still present, the run is mode B and leaves delivery unproven.
- **If upstream ships again before the window,** pre-check `gh pr view 732` stops the run on the new title and the refiner flags the
  plan again. That needs a re-plan, not a tag swap: the digest is pinned in section 2 and check 4.2.
- Touches only `home-automation`. Reads Home Assistant but never restarts it, so no `ha-voice-link` gate. Do not run while
  Home Assistant is rolling: a skipped capture or auth error would fail check 4.3.
- Run after any same-window change to Prometheus has settled; checks 6-8 read it. `kube-prometheus-stack-96.11.0` is `exclusive`,
  so it cannot share a window with this plan.
- `app-template-5.4.0` (sat-attended 2027-01-09) edits the chart line of the SAME file; this plan edits line 33. Never in one window.
- `longhorn-priority-class-critical` (sun-attended 2027-01-24, exclusive) restarts trmnl-ha: if it runs first, re-read every pod name afterwards. A fresh pod
  starts at restartCount 0; any other value fails the restart premise. The section 2 delivery baseline needs one completed :10 run on that pod.
- Findings: after section 4 passes, close **F-f1c20bc7** with
  `runbooks/policy-cli.py finding close F-f1c20bc7 --reason "trmnl-ha 0.16.4 live, plan trmnl-ha-0.15.10 verified" --commit <merge-sha-of-PR-732>`.
  F-e4735f2a stays open (section 1).
