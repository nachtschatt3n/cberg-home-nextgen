---
plan_id: trmnl-ha-0.15.10
component: trmnl-ha
pr: 597                               # renovate "0.15.9 -> 0.15.10", OPEN, MERGEABLE; Flate Render Gate + both Flux Local Diff checks SUCCESS (2026-12-09)
kind: image
current: "0.15.9"                     # live deployment image, read from the cluster 2026-12-09 (not from the brief)
target: "0.15.10"
update_type: patch
risk: low                             # one-line upstream code change (log level of browser-console messages); one Deployment, Recreate; PVC holds a 1 KB schedule file + regenerable PNGs
est_duration_min: 45                  # ~2 min roll + wait for the next hourly :10 capture tick (check 4.3) + checks; shorter if started just before :10
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources: [helmrelease/trmnl-ha, deployment/trmnl-ha, pvc/trmnl-ha-data, httproute/trmnl-ha, service/trmnl-ha]
  shared: [monitoring]                # READ-only: section 4 reads Prometheus (restart/memory series, ALERTS). No gateway, Authentik, DNS, CNI or Longhorn change.
depends_on: []
conflicts_with:
  - home-assistant-2026.11.3          # trmnl-ha renders HA dashboards; an HA Recreate roll makes check 4.3 fail falsely (0.15.7+ also skips capture while HA restarts)
  - kube-prometheus-stack-94.5.0      # section 4 reads Prometheus; that plan is exclusive anyway
exclusive: false
security_ref: F-e4735f2a
capability_change: false              # upstream diff v0.15.9..v0.15.10 in trmnl-ha/ is one log-level change (trace -> debug) plus version strings; no new route, permission, API, env, config or exposure
rollback_class: git-revert            # nothing forward-only: no schema, the schedule file format is untouched by the diff (section 1)
finding_refs: [F-e4735f2a, F-127a4bdb]
review: null
status: draft
window: null
premises:
  - id: live-image-is-0.15.9
    why: "The plan moves 0.15.9 -> 0.15.10. If live already shows 0.15.10 the work is applied (retire the plan); anything else means current: is wrong and the plan must be re-planned."
    run: kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.9
  - id: git-pin-is-0.15.9
    why: "The manifest on main must still pin 0.15.9; a different pin means another session already moved it."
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
generated: "2026-12-09"
---

# trmnl-ha: 0.15.9 -> 0.15.10 (patch; held because G3 could not verify the release notes)

## 1. Summary & why held

`trmnl-ha` (namespace `home-automation`, bjw-s app-template 5.3.0, one Deployment, live strategy
`Recreate`) renders a Home Assistant dashboard to a 1-bit PNG every hour at :10 (+ jitter) and POSTs
it to a TRMNL e-ink display via webhook. The auto-updater held Renovate PR #597 because G3 could not
verify the release notes; plan-generate refused it because the app mounts a PVC.

**Upstream evidence (read by the planner, not inferred).** Release v0.15.10 (2026-12-06), whole
release note: "Changed - With Debug logging on, the app log now shows the messages your dashboard's
cards write to the browser console." The compare `v0.15.9...v0.15.10` touches, inside `trmnl-ha/`,
only `CHANGELOG.md`, `config.yaml` + `package.json` (version strings), a unit test, and ONE code
line in `ha-trmnl/screenshot.ts`: the Puppeteer `page.on('console')` handler moves from
`browserLog.trace` to `browserLog.debug`. No env, option, schema, route, storage or dependency
change. The other commits in the range touch the sibling LaraPaper/Terminus add-ons and CI only.

**What this install will observe.** This install logs at DEBUG (live log carries `[DEBUG]` lines;
no `LOG_LEVEL` env and no `/data/options.json`, so the level comes from the image default). So after
the bump, browser-console messages from the dashboard's cards start appearing as
`[DEBUG] [browser] CONSOLE <ERR|WAR|LOG> ...` lines. Today that category has 0 lines. Two
consequences: (a) HA frontend console errors that were always there become visible, so the error
grep in check 4.3 must exclude `[browser] CONSOLE` lines or it fails on pre-existing third-party
noise; (b) log volume to Elasticsearch may rise slightly. Neither is a behaviour change.

**The persistent volume (why plan-generate refused).** PVC `trmnl-ha-data` (1Gi, `longhorn`,
RWO, Longhorn volume `pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8`, attached/healthy, last backup
2026-12-08 23:27Z). Contents measured 2026-12-09: `schedules.json` (1059 bytes, written 2026-05-18,
sha256 `9e0d4c15...192b4cc`) is the only non-regenerable item - it holds the "Energy Dashboard"
schedule; `output/` holds the latest PNG (regenerated hourly, old files auto-deleted). The diff does
not touch schedule parsing, so the file is read unchanged. The single-replica RWO trap is covered:
the rendered Deployment is `Recreate` (premise `strategy-recreate`), so the old pod releases the
volume before the new one attaches.

**Security driver.** `security_ref: F-e4735f2a`. The bump is the only remediation this household
performs for a third-party image (we bump, we never rebuild). The planner's assessment of the
bump's effect on that finding is attached to the finding record (2026-12-09); the close-out of
F-e4735f2a follows that record, not this plan. Detail stays in the DB.

> **Security driver — detail withheld from this public repo.**
> Tracked as **F-e4735f2a** (`security` / severity `critical`).
> Full detail lives on the finding record — it is deliberately not reproduced here.
>
> - Dashboard: `https://sweep.<DOMAIN>/findings/F-e4735f2a`
> - CLI: `runbooks/policy-cli.py finding show F-e4735f2a`
> - Plans: trmnl-ha-0.15.10

Registry verified 2026-12-09: `ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.10` HTTP 200, digest
`sha256:15f614de348d27088bea6661b2f77f88f361621e627042b5472af9a8181bfb34`. Live 0.15.9 imageID
`sha256:767754477a3dc59adee7a1b247ffc5547e2e258d46e7bc01c3c538b82f266434` (pod started
2026-12-01 02:39Z, 0 restarts).

Earned autonomy on this component: 7 green / 1 revert in 90 days (the revert was the 0.11.1 hop).
Risk low, capability_change false, rollback_class git-revert.

## 2. Pre-checks

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"
git fetch origin main
.venv/bin/python3 runbooks/plan-premises.py trmnl-ha-0.15.10 --require-premises
# PASS: every premise PASS, no REFUSED. live-image FAIL showing 0.15.10 -> already applied: retire, do not run.

gh pr view 597 --json state,mergeable,title -q '.state + " " + .mergeable + " " + .title'
# PASS: "OPEN MERGEABLE fix(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.15.10 )".
# FAIL: MERGED (already applied), CLOSED (use the manual edit in 3.1), or a different target in the title (Renovate retargeted: re-plan).
gh pr checks 597
# PASS: Flate Render Gate, Flux Local Diff (helmrelease), Flux Local Diff (kustomization) all pass.

TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:usetrmnl/trmnl-ha-amd64:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json, application/vnd.docker.distribution.manifest.list.v2+json" https://ghcr.io/v2/usetrmnl/trmnl-ha-amd64/manifests/0.15.10 | grep -i -e '^HTTP' -e 'docker-content-digest'
# PASS: HTTP/2 200 and digest sha256:15f614de...bfb34. FAIL: 404 (a bare Accept header also 404s; send the full list).

# Copy the one non-regenerable file off the PVC (1 KB) and record its hash for check 4.5:
kubectl exec -n home-automation deploy/trmnl-ha -- cat /data/schedules.json > /private/tmp/trmnl-ha-schedules.json.pre-0.15.10
shasum -a 256 /private/tmp/trmnl-ha-schedules.json.pre-0.15.10
# PASS: 9e0d4c15f57a7228f3915f4a5cdf0572cfc674630ab912959be473f9f192b4cc (2026-12-09 value). A different hash means
# someone edited the schedule since planning: not a blocker, but use the NEW hash as the 4.5 baseline.

kubectl get volume pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8 -n storage -o jsonpath='{.status.state}{" "}{.status.robustness}{" "}{.status.lastBackupAt}{"\n"}'
# PASS: "attached healthy <backup within ~26h>".

# Serialization: home-assistant-2026.11.3 must not be mid-roll (section 6):
kubectl get deploy home-assistant -n home-automation -o jsonpath='{.status.updatedReplicas}/{.status.readyReplicas}/{.status.replicas}{"\n"}'
# PASS: "1/1/1".
```

## 3. Steps

3.1 Merge PR #597 (exactly the one-line tag change; checks green). Operator go required for held updates
unless SD-10 pre-approves a vetted low-risk plan:

```bash
gh pr merge 597 --squash
```

Fallback only if the PR is CLOSED (dry-tested on a scratch copy 2026-12-09 with BSD sed; resulting diff
`33c33 <               tag: 0.15.9 --- >               tag: 0.15.10`, one match):

```bash
sed -i '' 's/^\([[:space:]]*tag:\) 0\.15\.9$/\1 0.15.10/' kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml
git diff --stat kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml   # expect 1 file, 1+/1-
git commit --only kubernetes/apps/home-automation/trmnl-ha/app/helmrelease.yaml -m "fix(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 -> 0.15.10 )"
git log -1 --format=%s     # must be YOUR subject; amend before push if not
git show --stat HEAD       # only helmrelease.yaml
git push
```

3.2 Let the Flux webhook reconcile (no manual `flux reconcile`). Expect a ~30-60 s Recreate gap; the
e-ink display keeps its last image. Note the wall-clock time the new pod becomes Ready; check 4.3 needs
the next :10 tick after it.

## 4. Verification

Instruments the gates below read (detail in checks 6-8):

- CONTROL: metric kube_pod_container_status_restarts_total — one series for the new pod, value 0 (check 6)
- CONTROL: metric container_memory_working_set_bytes — 30 min max below 0.9 x 1Gi (check 7)
- CONTROL: alertname ContainerOOMKilled — not firing for trmnl-ha 30 min after the roll (check 8)
- CONTROL: alertname ContainerMemoryNearLimit — not firing for trmnl-ha 30 min after the roll (check 8)

1. **Desired state.** `kubectl get deploy trmnl-ha -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'`
   PASS `ghcr.io/usetrmnl/trmnl-ha-amd64:0.15.10`. FAIL prints `...:0.15.9` (not reconciled, or reverted by HelmRelease remediation).
2. **Running generation, not the old one** (rollout status alone green-lights the old generation):
   `kubectl get pod -n home-automation -l app.kubernetes.io/name=trmnl-ha -o jsonpath='{.items[0].status.containerStatuses[0].imageID}{" "}{.items[0].status.containerStatuses[0].restartCount}{" "}{.items[0].status.containerStatuses[0].lastState.terminated.reason}{"\n"}'`
   PASS imageID ends `@sha256:15f614de348d27088bea6661b2f77f88f361621e627042b5472af9a8181bfb34`, restartCount `0`, empty reason.
   FAIL: the 0.15.9 digest `767754...` (old pod), a rising count, or `OOMKilled`. Repeat after 10 min.
3. **CONTENTS ASSERTION: a scheduled capture completes and is delivered on the new pod** - measured by the new pod's own log
   (no `--since`: the log starts at pod start, so old-generation lines cannot count), after at least one :10 tick:
   ```bash
   kubectl logs deploy/trmnl-ha -n home-automation | grep -i -c 'Completed: Energy Dashboard'
   kubectl logs deploy/trmnl-ha -n home-automation | grep -i -c 'webhook success: http 200'
   kubectl logs deploy/trmnl-ha -n home-automation | grep -i -E 'webhook failed|http (4|5)[0-9][0-9]|unauthorized|timeout|error:|page error' | grep -v -e '\[browser\] CONSOLE' | grep -v -i 'webhook success'
   ```
   PASS: first count >= 1, second count >= 1, third command prints nothing. FAIL: a 0 after a :10 tick has passed
   (capture or upload broken), or any line from the third command (HA navigation/auth with `trmnl-ha-secret`, a
   puppeteer `Page error:`, or an upload error). Baseline on 0.15.9, measured 2026-12-09 over 24 h: 24 `Completed:`
   lines, 48 `webhook success` lines (two per run), 0 error lines - so the patterns match real output and the
   counts can read non-zero. If the first count is >= 1 but the second is 0, 0.15.4's upload dedup may have skipped
   an unchanged image; it forces a resend every 4 h - only then FAIL. The `[browser] CONSOLE` exclusion is required
   (section 1): those lines are the new feature and may carry HA-frontend console errors that predate the bump.
4. **New code is the code running (informational, cannot FAIL by itself):**
   `kubectl logs deploy/trmnl-ha -n home-automation | grep -c -e '\[browser\] CONSOLE'`
   0 on 0.15.9 today. >= 1 proves the 0.15.10 handler runs at debug level; 0 is acceptable (the dashboard may log nothing to its console) because check 2 already proves the digest.
5. **CONTENTS ASSERTION: the schedule survived the roll** - the only non-regenerable file on the PVC:
   `kubectl exec -n home-automation deploy/trmnl-ha -- sha256sum /data/schedules.json`
   PASS equals the section 2 hash. FAIL: different hash or "No such file" (then restore from
   `/private/tmp/trmnl-ha-schedules.json.pre-0.15.10`, section 5). Check 3 passing also implies the schedule loaded.
6. **CONTROL: metric kube_pod_container_status_restarts_total** - the restart gate:
   query `kube_pod_container_status_restarts_total{namespace="home-automation",container="app",pod=~"trmnl-ha-.*"}`
   PASS exactly ONE series, for the NEW pod name, value 0. FAIL: value > 0, or zero series (an empty result is
   not a pass: on 2026-12-09 this query returned 1 series for the live pod and the same query with a bogus pod
   regex returned 0, so emptiness is distinguishable and means the gate cannot see).
7. **CONTROL: metric container_memory_working_set_bytes** - OOM headroom (1Gi limit, F-e8348288 history):
   query `max_over_time(container_memory_working_set_bytes{namespace="home-automation",container="app",pod=~"trmnl-ha-.*"}[30m])`
   for the new pod, after one capture. PASS < 966367641 (0.9 x 1Gi). Baseline on 0.15.9: 531 MB now, 615 MB 7-day max.
   FAIL: >= 0.9 x limit, or no series.
8. **CONTROL: alertname ContainerOOMKilled** and **CONTROL: alertname ContainerMemoryNearLimit** (both in
   `kubernetes/apps/monitoring/kube-prometheus-stack/app/container-memory-alerts.yaml`):
   query `ALERTS{alertstate="firing",namespace="home-automation",pod=~"trmnl-ha-.*"}` PASS zero series 30 min
   after the roll (pre-change baseline 2026-12-09: zero). This gate's zero is backed by checks 6 and 7, which
   prove the same Prometheus sees this pod.
9. **Floor:** `kubectl get helmrelease trmnl-ha -n home-automation -o jsonpath='{.status.conditions[0].status}'` PASS `True`;
   `kubectl get httproute trmnl-ha -n home-automation -o jsonpath='{.status.parents[0].conditions[?(@.type=="Accepted")].status}'` PASS `True`.

Prometheus access for 6-8: `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3`,
query with `curl -s -G http://localhost:19090/api/v1/query --data-urlencode 'query=<q>'`, then `kill $PF 2>/dev/null`.

## 5. Rollback

Nothing forward-only: the diff changes one log level; `/data/schedules.json` is read by the same parser
before and after; `output/` is regenerated hourly. No migration, no appstore pull.

1. `git revert --no-edit <merge-sha-of-PR-597>` (restores `tag: 0.15.9`). Commit is created by revert; confirm
   `git log -1 --format=%s` reads `Revert "fix(container): update ghcr.io/usetrmnl/trmnl-ha-amd64 ( 0.15.9 → 0.15.10 ) (#597)"`
   and `git show --stat HEAD` lists only `helmrelease.yaml`, then `git push`. Let the webhook reconcile.
2. Confirm with section 4 checks 1-3 expecting tag `0.15.9` and imageID digest `767754...`.
3. Only if check 5 failed (schedule lost or altered): restore the file captured in section 2 -
   `kubectl exec -i -n home-automation deploy/trmnl-ha -- sh -c 'cat > /data/schedules.json' < /private/tmp/trmnl-ha-schedules.json.pre-0.15.10`
   (app config on a PVC with no GitOps path: the CLAUDE.md in-pod exception applies; report it), then
   `kubectl rollout restart deploy/trmnl-ha -n home-automation` so the scheduler re-reads it, and re-run check 5.
   Secondary source: the Longhorn backup of `pvc-e230506d-5f62-41cd-88b0-7ddcab0e90d8` (daily 23:00 UTC).
4. The HelmRelease also has `upgrade.remediation.strategy: rollback` (3 retries), so a failed Helm upgrade
   reverts itself before any manual step. A revert leaves F-e4735f2a and F-127a4bdb open.

## 6. Interference notes

- Touches only `home-automation`; Recreate gives a ~30-60 s render gap, the display keeps its last image.
- Reads Home Assistant at `home-assistant.home-automation.svc` but never restarts it. **Serialize with
  `home-assistant-2026.11.3`** (in `conflicts_with`): while HA rolls, 0.15.7+ skips captures and navigation/auth
  errors would make check 4.3 fail falsely. Run before HA or after HA's own verification has passed. The HA plan
  does not list this plan back; the conflict is declared here (`--validate` checks refs, not reciprocity).
- `shared: [monitoring]` because checks 6-8 read Prometheus; `kube-prometheus-stack-94.5.0` is listed in
  `conflicts_with` (it is also `exclusive: true`).
- Check 4.3 depends on the hourly :10 schedule. In the 03:30 nightly window the first eligible tick is 04:10, which
  sets `est_duration_min`. Starting the roll shortly before a :10 tick shortens it.
- Do not use or edit `trmnl-ha-0.15.1.md`: it is `status: executed` and was never retired (file still present).
  Its retirement belongs to the close-out of that plan, not to this one.
- Repo note for the sweep: F-183dd576 (planners killed on headless runs) is why no draft for this target existed
  before 2026-12-09; this file now carries F-127a4bdb and F-e4735f2a.
