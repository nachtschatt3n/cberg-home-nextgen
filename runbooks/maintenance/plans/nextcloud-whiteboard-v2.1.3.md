---
plan_id: nextcloud-whiteboard-v2.1.3
component: nextcloud-whiteboard
pr: null                              # no Renovate PR (plain Deployment, tag inline); coverage.py PLAN lane. Confirm via gh pr list before 3.x.
kind: image
current: v2.1.2
target: v2.1.3                        # GHCR index digest sha256:7707215ccdec3e6ec9868e6fa8ecbc60512542fac50e716848ab347d5f440d30 (registry HEAD 2026-12-04)
update_type: patch
risk: low                             # stateless websocket server (emptyDir only), tag-only rollback. NOT "trivial": the paired Nextcloud APP
                                      # update (custom_apps on the nextcloud-config PVC) is not reversible by git revert (section 5.2), and an
                                      # occ app update is the operation that has broken the Mail custom_app before.
est_duration_min: 25                  # active ~15 min: pre-checks 3, 3.1 occ app:update 2, 3.2 commit/push + roll 3, section 4 ~7
needs_reboot: false
earliest_eligible: "2026-12-04T13:01Z"  # v2.1.3 published 2026-12-03T13:00:39Z; G5 patch cooldown 24 h. Any window starting after
                                        # that time qualifies (nightly 03:30 on 2026-12-05 is the first).
touches:
  namespaces: [office]
  resources:
    - deployment/nextcloud-whiteboard        # image tag edit (the only git change); RollingUpdate, ~30-60 s websocket gap
    - service/nextcloud-whiteboard           # NOT edited; backend of httproute/nextcloud-whiteboard
    - httproute/nextcloud-whiteboard         # NOT edited; public whiteboard hostname on envoy-external, sees the roll
    - "nextcloud app 'whiteboard' 2.1.2 -> 2.1.3 (occ app:update whiteboard in deploy/nextcloud, files under custom_apps/whiteboard on pvc/nextcloud-config)"
    - secret/nextcloud-config                # READ only (whiteboard-jwt-secret shared by app and server; not rotated)
  shared: [envoy-external]                   # public whiteboard hostname sees the websocket reconnect; nothing else on the gateway changes
depends_on: []
conflicts_with:
  - nextcloud-9.4.5                    # edits helmrelease/nextcloud (same namespace); a pod roll mid-gate looks like an app regression and can stick maintenance mode
  - nextcloud-12.0.2                   # MariaDB sidecar major + datadir conversion under this app: never while occ runs
  - bitnamilegacy-exit-nextcloud-db    # replaces the DB the occ app update writes to
  - redis-fleet-8.12.0                 # restarts office/nextcloud-redis (file locks) during occ
  - nextcloud-mcp-0.211.1              # Nextcloud clients whose own gates read Nextcloud
  - nextcloud-mcp-0.218.0
  - flux-oci-chart-sources             # re-sources the HelmReleases in office incl. nextcloud (rolls deployment/nextcloud)
  - helm-drift-detection               # adds a spec field to every HelmRelease incl. helmrelease/nextcloud
  - coredns-1.50.5                     # 4.x probes resolve nextcloud-whiteboard.office.svc by DNS from the nextcloud pod
  - longhorn-1.13.0                    # the 2.x backup-freshness reads and the nextcloud-config volume that holds custom_apps
  - talos-linux-1.14.6                 # a node reboot mid-gate can stick maintenance mode
  - postgres-fleet-19.0                # restarts DB engines in office (noise/baseline)
exclusive: false
capability_change: false              # same-behaviour patch: hardening + recording fixes, no new route/permission/exposure on this install
rollback_class: git-revert            # server image: git revert. App half: manual tarball reinstall, see 5.2 (honest caveat, not forward-only data)
security_ref: F-c48e4db7              # accepted AR-029 image-CVE record for the 2.1.2 image; detail lives on the finding only. Do NOT close it
                                      # on this plan; the next security sweep re-scans the running 2.1.3.
finding_refs: []                      # re-queried 2026-12-04 (policy-cli finding list --grep whiteboard): only the security-section F-c48e4db7 exists
status: vetted
review: ready-for-go@2026-12-04   # plan-reviewer 2026-12-04 (sweep d27eee11; premises PASS live; corrections applied: imageID digest gate, 3.0 backup, 5.2 move-aside outside app paths, conflicts_with refreshed)
window: "nightly:2026-12-05"   # AUTO-ASSIGNED 2026-12-04 by window-scheduler (AUTO-NIGHT; pre-approved (SD-10 low-risk or SD-11 interruption-tolerant, reviewed ready-for-go) — runs in the nightly window without a GO)
premises:
  - id: live-server-image-is-v2.1.2
    why: "current/rollback assume v2.1.2 serves; a Step 0 direct-bump or hand edit would invalidate the baseline."
    run: kubectl get deploy nextcloud-whiteboard -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/nextcloud-releases/whiteboard:v2.1.2
  - id: git-pin-is-v2.1.2
    why: "The 3.2 sed anchors on the exact tag string; a changed pin makes it a silent no-op."
    run: git show origin/main:kubernetes/apps/office/nextcloud/app/whiteboard-proxy.yaml
    expect_contains: "image: ghcr.io/nextcloud-releases/whiteboard:v2.1.2"
  - id: nextcloud-ready
    why: "Do not stack the change on an unhealthy nextcloud pod."
    run: kubectl get deploy nextcloud -n office -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: whiteboard-server-ready
    why: "Baseline for section 4: the server must be serving before the change, else its failure would be blamed on the bump."
    run: kubectl get deploy nextcloud-whiteboard -n office -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-04"
---

# nextcloud-whiteboard v2.1.2 to v2.1.3 (websocket server + paired Nextcloud app)

## 1. Summary & why held

Bump `ghcr.io/nextcloud-releases/whiteboard` from `v2.1.2` to `v2.1.3` in
`kubernetes/apps/office/nextcloud/app/whiteboard-proxy.yaml` (plain `Deployment`, not a HelmRelease; image pinned
inline), and update the paired Nextcloud app `whiteboard` 2.1.2 -> 2.1.3 inside Nextcloud.

**Why held / PLAN lane.** The image is not auto-bumped (no Renovate manager for the inline Deployment), and the
upstream note makes it a two-part change: *"Update the websocket server together with the app. The recording fixes
need both; with the 2.1.2 websocket server, boards and recordings work as they did in 2.1.2."* (release `v2.1.3`,
published 2026-12-03T13:00:39Z, non-prerelease). plan-generate refuses it because the app directory carries a
persistent mount (not stateless); in practice the Deployment itself has only an `emptyDir` (`/tmp`, 2Gi), the
state half lives in Nextcloud.

**Upstream changes (all "Fixed", nothing else):** request hardening for board/recording endpoints, recording fixes
(idle boards, end of a recording, per-recording read-only bot token, stuck starts, failed pages, duration display),
ffmpeg looked up on `PATH`, a single app main-script load, build tools removed from the server image, Alpine/npm/Node
packages refreshed, DOMPurify, nanoid and lodash-es patched. No config, env var, port or storage-strategy change.

**Live facts (2026-12-04):**
- Server pod image `ghcr.io/nextcloud-releases/whiteboard:v2.1.2` (imageID `...@sha256:fd714528...`), env
  `STORAGE_STRATEGY=lru`, in-memory adapter, `JWT_SECRET_KEY` from `secret/nextcloud-config` key `whiteboard-jwt-secret`.
- Nextcloud 35.0.3 runs app `whiteboard` **2.1.2** from `custom_apps/whiteboard` (on `pvc/nextcloud-config`, subPath
  `custom_apps`); `occ app:update --showonly` lists **whiteboard 2.1.3** available (app info.xml compat 31-36). Not
  declared anywhere in git (only the JWT secret is synced at pod start by the helmrelease initContainer), so the app
  half has no GitOps path: the in-pod `occ` is the sanctioned route (CLAUDE.md "app config with no GitOps path").
- 2.1.2 ships no `lib/Migration` directory: the app update is expected to touch no DB schema. Not provable for 2.1.3
  before download, so 3.1 re-checks and the dump gate below stays in place anyway.
- Same `occ app:update --showonly` also lists `mail` 5.13.5, `calendar` 6.7.1, `richdocumentscode`, `assistant`. This
  plan updates **only `whiteboard`** (`occ app:update whiteboard`, never `--all`), keeping the Mail custom_app out of
  the blast radius. Operator policy (always take app updates; Mail is the hard gate) is honoured by gating on Mail
  contents in 4.5, not by dragging Mail into this change. The other updates stay with the nextcloud plans.

**Ordering rationale.** The only documented-safe skew is *new app + old server* ("boards and recordings work as they did
in 2.1.2" refers to a 2.1.2 server). Therefore the app is updated FIRST (3.1), then the server rolls (3.2). The reverse
skew (new server, old app) is undocumented; do not leave the system there: if 3.1 fails, STOP before 3.2.

**Blast radius.** Whiteboard collaboration only: ~30-60 s websocket gap while the single replica rolls (clients
reconnect; `lru` in-memory state of open sessions is lost, hence nightly or attended, nobody editing). Nextcloud itself
keeps serving; `occ app:update` does not take it into maintenance mode.

## 2. Pre-checks (all must pass, else STOP)

1. `python3 runbooks/plan-premises.py nextcloud-whiteboard-v2.1.3 --require-premises` exits 0 (four premises above), AND the two checks the runner cannot express (`kubectl exec` is refused by plan-premises): `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ config:app:get whiteboard installed_version` prints exactly `2.1.2` (if already `2.1.3` skip 3.1 and only roll the server) and `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ config:system:get maintenance` prints exactly `false` (a pod stuck in maintenance mode compounds an earlier failure; see the Mail recovery recipe). Both verified live 2026-12-04.
2. Time gate: `date -u` is later than `2026-12-04T13:01Z` (24 h patch cooldown of the 2026-12-03T13:00:39Z release).
3. Backup freshness, both must hold (this change writes into the Nextcloud app tree and maybe DB):
   ```bash
   kubectl get cronjob db-dump-nextcloud-mariadb -n office -o jsonpath='{.status.lastSuccessfulTime}'
   kubectl get volumes.longhorn.io nextcloud-config nextcloud-mariadb -n storage -o custom-columns=N:.metadata.name,B:.status.lastBackupAt
   ```
   PASS: the dump timestamp and BOTH `lastBackupAt` values are within the last 26 h (live 2026-12-04: dump
   2026-12-03T21:52Z, config 2026-12-03T23:10Z, mariadb 2026-12-03T23:07Z). Anything older or empty = STOP. Note
   `lastBackupAt` can lag one cycle (docs/sops/backup.md "lastBackupAt Can Lag"): cross-check the newest Backup CR for
   that volume before declaring a stale-looking volume a FAIL.
4. Baseline for the Mail gate (record, do not skip): `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:list`
   must list `mail: 5.13.3` and `openclaw_mail: 0.1.0` under Enabled and the `nextcloud-cron` pods must be `Completed`
   (`kubectl get pods -n office | grep nextcloud-cron`). If Mail is already broken (occ errors), STOP: not this plan's fault.
5. Control for the handshake probe (it must be able to fail): from the nextcloud pod
   `curl -s -m5 -o /dev/null -w "%{http_code}\n" "http://nextcloud-whiteboard.office.svc.cluster.local:3002/socket.io/?EIO=3&transport=polling"`
   prints `400` today (unsupported protocol version is rejected), while `EIO=4` returns a body starting `0{"sid":`. Record
   both; section 4 repeats them after the roll.
6. Flux sanity: `flux get kustomizations -A | awk 'NR==1 || $5 != "True"'` lists only the header, and
   `kubectl get helmrelease nextcloud -n office` shows Ready True (no in-flight reconcile that would roll the pod).
7. Image exists: `curl -sI -H "Authorization: Bearer $(curl -s 'https://ghcr.io/token?scope=repository:nextcloud-releases/whiteboard:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')" -H "Accept: application/vnd.oci.image.index.v1+json" https://ghcr.io/v2/nextcloud-releases/whiteboard/manifests/v2.1.3`
   returns `HTTP/2 200` (registry 2026-12-04: digest `sha256:7707215ccdec3e6ec9868e6fa8ecbc60512542fac50e716848ab347d5f440d30`).

## 3. Steps

**3.0 Back up the app tree before writing (CLAUDE.md in-pod rule).**
```bash
TS=$(date +%Y%m%d_%H%M%S)
kubectl exec deploy/nextcloud -n office -c nextcloud -- cp -a /var/www/html/custom_apps/whiteboard /var/www/html/data/whiteboard.backup.$TS
```
Outside both app paths, so Nextcloud does not load it. Record the path for 5.2.

**3.1 Update the Nextcloud app (in-pod, no GitOps path; ~1 min).**
```bash
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:update whiteboard
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:list
```
Expected: `whiteboard updated` (version 2.1.3 in the app list), `maintenance: false` still
(`php occ status`). If the output mentions migrations/"Updating database schema" and the 2.x dump is older than
the update by more than 26 h, STOP and take a fresh `kubectl create job --from=cronjob/db-dump-nextcloud-mariadb -n office db-dump-pre-wb213`
first (the dump gate is the restore path for any DB change). If `occ` errors with an autoload/vendor failure from ANY
app, use the Mail recovery recipe in memory note `project_nextcloud_upgrade_mailapp.md` (move the broken app aside,
`php occ upgrade`, `php occ maintenance:mode --off`, reinstall the app) and do not proceed to 3.2 until `occ status`
is clean. Do NOT run `occ app:update --all`.

**3.2 Bump the server image in git (GitOps).**
```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's#nextcloud-releases/whiteboard:v2\.1\.2$#nextcloud-releases/whiteboard:v2.1.3#' kubernetes/apps/office/nextcloud/app/whiteboard-proxy.yaml
git diff -U0 kubernetes/apps/office/nextcloud/app/whiteboard-proxy.yaml
```
Dry-run on a scratch copy (macOS BSD sed) produced exactly one changed line:
`<         image: ghcr.io/nextcloud-releases/whiteboard:v2.1.2` / `>         image: ghcr.io/nextcloud-releases/whiteboard:v2.1.3`.
The diff must show that single line; zero or two hunks = STOP. No other file references the tag (repo grep: none).
Then commit and push (own call, `git commit --only`, verify `git log -1 --format=%s` is yours):
```bash
git commit --only kubernetes/apps/office/nextcloud/app/whiteboard-proxy.yaml -F <msg-file>   # subject: "chore(whiteboard): v2.1.2 -> v2.1.3 (server, paired with app 2.1.3)"
git push origin main
```
Flux reconciles via webhook; do not run a manual reconcile. The Deployment's `reloader.stakater.com/auto` annotation
is irrelevant here (the tag change itself rolls the pod).

**3.3 Wait for the roll.** `kubectl rollout status deploy/nextcloud-whiteboard -n office --timeout=300s`, THEN verify the
live pod, not rollout status alone (it green-lights the old generation):
`kubectl get pods -n office -l app=nextcloud-whiteboard -o jsonpath='{.items[*].spec.containers[0].image}{"\n"}{.items[*].status.containerStatuses[0].imageID}{"\n"}'`
must show `...whiteboard:v2.1.3`, exactly one pod, AND an imageID containing `7707215ccdec3e6e` (the reviewed v2.1.3
INDEX digest; reviewer 2026-12-04 measured that this node runtime reports the index digest, e.g. the live v2.1.2 pod's
imageID is the v2.1.2 index digest `fd714528...`). A different digest = the tag was re-pushed: STOP and roll back (5.1).

## 4. Verification (contents, not shape; each gate states its failure)

1. **Server is the new build and healthy.** `kubectl get deploy nextcloud-whiteboard -n office -o jsonpath='{.status.readyReplicas} {.spec.template.spec.containers[0].image}'`
   = `1 ghcr.io/nextcloud-releases/whiteboard:v2.1.3`. FAIL prints `0 ...` / the old tag / `ImagePullBackOff` in
   `kubectl get pods -n office -l app=nextcloud-whiteboard`.
2. **Server logs show a clean start.** `kubectl logs deploy/nextcloud-whiteboard -n office --tail=40` must contain
   `Server started successfully on port 3002` and `Server initialized with lru storage strategy` (live 2.1.2 prints
   both) and must NOT match, case-insensitively, `error|ERR_MODULE_NOT_FOUND|cannot find module|JWT`. FAIL: a
   crash-loop (missing module after the "build tools removed" change) shows `Error:`/stack and `CrashLoopBackOff`.
3. **Websocket handshake works, with a control.** From the nextcloud pod:
   `kubectl exec deploy/nextcloud -n office -c nextcloud -- curl -s -m5 "http://nextcloud-whiteboard.office.svc.cluster.local:3002/socket.io/?EIO=4&transport=polling"`
   must print a body beginning `0{"sid":` with `"upgrades":["websocket"]`. Control: the same URL with `EIO=3`
   must still return HTTP `400` (2.5 step 5). A server that answers `0{"sid"` AND rejects EIO=3 is a real socket.io v4 server;
   an HTML error page or empty body = FAIL. Root `GET /` must return `Nextcloud Whiteboard Collaboration Server` (HTTP 200).
4. **App and server agree.** `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ config:app:get whiteboard installed_version`
   prints `2.1.3` (FAIL: still `2.1.2`, meaning 3.1 was skipped/rolled back), and the JWT is still in sync:
   `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ config:app:get whiteboard jwt_secret_key` is non-empty
   (do not paste it into any report).
5. **Mail hard gate (operator policy), CONTENTS.** `php occ app:list` loads with no autoload error and lists `mail: 5.13.3`
   and `openclaw_mail: 0.1.0` under Enabled (nothing moved to Disabled vs the 2.4 baseline; re-force-enable per the
   memory note if `google_synchronization` shows there); `php occ status` shows `maintenance: false`; the next
   `nextcloud-cron-*` pod (<=5 min) is `Completed`, not `Error` (an incomplete Mail `vendor/` makes every occ and every
   cron pod fail while `status.php` still returns 200, so the cron pod is the real reader). FAIL: occ prints `Failed opening required ... vendor/composer`.
6. **Board opens end to end (attended, or a Chrome pass by the coordinator).** In Chrome, open Nextcloud Files, create or
   open a `.whiteboard` file, confirm it loads and the browser's network panel shows a websocket (101) to the whiteboard
   hostname that stays open; type one element, reload, element persists. Optional recording check if feasible: start a
   recording on a scratch board, stop it, confirm a recording file is written next to the board. Not automatable
   unattended: the nightly window records this as `awaiting-operator` rather than PASS if no browser pass was done;
   gates 1-5 are the unattended minimum.
7. **No collateral.** `kubectl get pods -n office | grep -vE 'Running|Completed'` lists only the header-free empty set;
   the other office deployments' images unchanged (`nextcloud` still `35.0.3`).

## 5. Rollback

5.1 **Server image (full, GitOps).** `git revert <sha-of-3.2> --no-edit && git push origin main`; Flux rolls the pod back
to `v2.1.2`. Confirm with 4.1 expecting `...whiteboard:v2.1.2` and 4.3. Ordinarily no data is lost: server state is
in-memory `lru` plus files in Nextcloud.

5.2 **App half (not covered by git).** The server rollback alone leaves the 2.1.3 app talking to a 2.1.2 server: this
is the documented-safe skew, so it is an acceptable stopping point and often the right one. To return the APP to 2.1.2:
the app store only serves the latest, so download the `v2.1.2` app release tarball from GitHub (`nextcloud-releases`
/ `nextcloud/whiteboard` releases), `occ app:disable whiteboard`, replace `/var/www/html/custom_apps/whiteboard`
(on `pvc/nextcloud-config`) with the extracted 2.1.2 tree (move the 2.1.3 tree OUTSIDE both app paths, e.g.
`/var/www/html/data/whiteboard.213`, never inside `custom_apps/`, which Nextcloud scans as an app path), then
`occ app:enable whiteboard`. Faster path when the 3.0 backup exists: restore `custom_apps/whiteboard` from that copy
instead of downloading. Unverified: how Nextcloud 35 treats 2.1.2 code while `installed_version` reads 2.1.3, so
5.1 (server-only rollback, documented-safe skew) stays the default. If the app misbehaves earlier than that and the cause is data, restore from the Longhorn
backup of `nextcloud-config` / the `db-dump-nextcloud-mariadb` dump named in 2.3 (docs/sops/backup.md); note a Longhorn
revert of `nextcloud-config` rewinds ALL of custom_apps and config.php, so prefer the tarball path.

5.3 **Nextcloud stuck in maintenance mode / broken Mail app.** Recovery recipe in `project_nextcloud_upgrade_mailapp.md`
(move `custom_apps/mail` aside, `php occ upgrade`, `php occ maintenance:mode --off`, `php occ app:install mail`,
check `nextcloud-cron` pods Completed). Confirm rollback with 4.1, 4.3, 4.5.

## 6. Interference notes

- Two writers on the nextcloud pod: any plan that rolls `deployment/nextcloud` (nextcloud-9.4.5 chart bump,
  flux-oci-chart-sources, helm-drift-detection, nextcloud-12.0.2) can restart the pod mid-`occ app:update` and leave
  maintenance mode on. Do not run in the same window; they are in `conflicts_with`.
- The nextcloud-mcp-* plans read Nextcloud from their own gates; their results during the 3.1-3.3 minutes are unreliable.
- DNS (coredns-1.50.5) and the public edge (envoy-gateway-1.10.0) sit under the 4.3 probe and the browser check.
- Does NOT need `kube-prometheus-stack` (no Prometheus reads; metrics are disabled in the whiteboard server), so that
  bump is not a conflict.
- The 2.1.2 image carries an accepted image-CVE finding (`security_ref`); this bump refreshes base packages, so the
  next sweep may re-rate it. Do not edit the AR or close the finding from this plan.
- Not verifiable from here (state in the report): (a) whether app 2.1.3 contains a migration (not downloaded; 3.1
  checks), (b) the recording path end to end (needs a browser and a user), (c) that a 2.1.3 server accepts a 2.1.2 app
  (undocumented, hence the app-first order).
