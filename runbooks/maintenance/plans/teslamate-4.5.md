---
plan_id: teslamate-4.5
component: teslamate
pr: null                              # no Renovate PR is open for this target (coverage flagged it as a floating-series bump); direct edit by the window agent
kind: image
current: "4.4.0@sha256:c85b3d447502683ed7bf12fb478e0dae9a985fe975ac22cccb64faeb4c4a5d31"
target: "4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"   # resolved from the floating "4.5" pointer; "4.5" and "4.5.0" share this index digest on Docker Hub (2026-11-19)
update_type: minor                    # 4.4.0 -> 4.5.0, real minor release (GitHub v4.5.0, published 2026-11-17)
risk: low
est_duration_min: 15                  # dump 3 | edit+push+reconcile 4 | Recreate + migration + gates 6 | slack 2
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/home-automation/teslamate        # image tag+digest only
    - deployment/home-automation/teslamate         # strategy Recreate; pod restarts once, brief logging gap
    - deployment/home-automation/teslamate-postgres  # NOT edited; receives ONE additive migration (new table terrain_elevation_queue)
    - pvc/home-automation/teslamate-db             # longhorn-static 10Gi, Retain; contents grow by one empty table
    - service/home-automation/mosquitto-internal   # NOT edited; receives the new VIN topic publish
  shared: []                          # the Grafana bundled-dashboards bump (13.3.x) is inside the upstream image; this cluster's Grafana (monitoring) is not touched
depends_on: []
conflicts_with:
  - longhorn-1.13.0                   # exclusive; engine upgrade detaches/reattaches teslamate-db, and the pre-change dump needs a quiet backup target
  - talos-linux-1.14.6                # node roll; both teslamate pods restart on reboot, which would confound the gates
  - cilium-1.20.5                     # exclusive; CNI disruption would confound the DB-connect and MQTT gates
exclusive: false
security_ref: null                    # not security-driven (the AR-029 CVE finding on 4.4.0 is accepted and is not this plan's driver)
finding_refs: [F-972c3a1b]            # "teslamate: image teslamate/teslamate 4.4.0@sha256:c85b3d44..." (version section, monitor)
capability_change: true               # 4.5.0 adds a feature: the car's VIN is now published over MQTT and shown as the serial number in Home Assistant device info. Passive and LAN-internal, but a new data field leaves the app, so it is declared true per the definition.
rollback_class: backup-restore        # one additive forward-only Ecto migration runs at boot; image revert is expected to work (section 5), the dump is the guaranteed path
review: null
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - 4.5.0@a285b021 live since Renovate #557 (4b6edf9a6, 2026-12-01); migration 20261102130000 applied
window: null
generated: "2026-11-19"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
premises:
  - id: live-image-is-4-4-0
    why: "The plan upgrades exactly 4.4.0@c85b3d44 -> 4.5.0. If the live pod already moved (Step 0 or a Renovate merge), re-baseline."
    run: kubectl get deploy teslamate -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "teslamate/teslamate:4.4.0@sha256:c85b3d447502683ed7bf12fb478e0dae9a985fe975ac22cccb64faeb4c4a5d31"
  - id: git-pin-is-4-4-0
    why: "The section 3 edit matches this exact string; a different pin on main makes it a silent no-op."
    run: "git show HEAD:kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml | grep -c 'tag: \"4.4.0@sha256:c85b3d447502683ed7bf12fb478e0dae9a985fe975ac22cccb64faeb4c4a5d31\"'"
    expect_exact: "1"
  - id: strategy-recreate
    why: "teslamate and its Postgres must never run two app pods at once against one DB during a migration."
    run: kubectl get deploy teslamate -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: postgres-ready
    why: "The migration needs a live database; a down teslamate-postgres would fail the gates for a reason that is not this change."
    run: kubectl get deploy teslamate-postgres -n home-automation -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: dump-cronjob-present
    why: "Section 2 triggers an on-demand dump from this CronJob; a missing or suspended CronJob removes the restore path."
    run: kubectl get cronjob db-dump-teslamate-postgres -n home-automation -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
---

## 1) Summary & why held

**What was held.** coverage flagged target `4.5` because it names two version components
while the pin `4.4.0` names three on the same major line, which reads as a floating series
pointer rather than a fixed tag. **Resolved (Docker Hub, 2026-11-19):** `4.5` is the moving
alias for the patch series; there IS a concrete `4.5.0` (GitHub release `v4.5.0`, published
2026-11-17T16:15Z, image pushed 16:09Z). `4.5` and `4.5.0` carry the identical index digest
`sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4`, so today they are the
same bytes; the alias will drift on the first 4.5.x patch. The plan therefore pins the FIXED
tag plus digest: `4.5.0@sha256:a285b021...12af4`, the same `tag@digest` form the manifest
already uses for 4.4.0 (`4.4.0` = `sha256:c85b3d44...`, matches the live pod). Never write bare `4.5`.

**Is it a real minor bump? Yes.** 4.4.0 -> 4.5.0, one minor, no major. Upstream notes (v4.5.0):
VIN published over MQTT and as HA device serial; stream garbage no longer causes wrong MQTT/HA
values and the stream reconnects; drive elevation/ascent/descent filled even when positions
stopped; address-language change no longer crashes settings; Battery Health averages the last
10 charges; fewer held DB connections during geocoding/terrain lookups; bundled Grafana 13.3.x
dashboards; elixir/dependency bumps. No breaking-change language in the notes.

**The one forward-only item.** The compare v4.4.0...v4.5.0 contains exactly one new migration,
`elixir/priv/repo/migrations/20261102130000_create_terrain_elevation_queue.exs`: it CREATEs
table `terrain_elevation_queue (drive_id int PK references drives on delete cascade, attempted_at
utc_datetime_usec)`. Purely additive: no ALTER/DROP of existing tables, no data rewrite. The live
DB's newest applied migration is `20261014120000`, so this is the only one that will run, at app
boot. Hence the dump-first discipline below.

Not security-driven. No Renovate PR exists for this target (`pr: null`).

## 2) Pre-checks

Run the premises first: `.venv/bin/python3 runbooks/plan-premises.py teslamate-4.5 --require-premises`.

2.1 Confirm the tag is still fixed and the digest unchanged (a mismatch means a 4.5.x patch has
moved the alias, or the tag was re-pushed: stop and re-plan, do not edit the pin):

```bash
curl -s "https://hub.docker.com/v2/repositories/teslamate/teslamate/tags/4.5.0" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['name'], d['digest'])"
```
PASS: prints exactly `4.5.0 sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4`.
FAIL looks like a different digest or a `KeyError`/HTTP error body (no `digest` key).

2.2 Cooldown hygiene: 4.5.0 was published 2026-11-17T16:09Z; do not execute before
2026-11-19T16:09Z unless the operator overrides (a window plan is not subject to G5, this is
just the house habit for a two-day-old minor).

2.3 Baseline: pod healthy, error-free, schema version known.

```bash
kubectl get pods -n home-automation -l app.kubernetes.io/name=teslamate
kubectl logs deploy/teslamate -n home-automation | grep -ciE "\[error\]|\*\* \("
kubectl exec deploy/teslamate-postgres -n home-automation -- psql -U teslamate -d teslamate -tAc "select max(version) from schema_migrations"
```
PASS: pod 1/1 Running; log-error count `0` (measured 0 on 2026-11-19); max version
`20261014120000`. A non-zero baseline means pre-existing trouble: note it and compare in section 4
instead of treating the later count as new.

2.4 **Take a fresh logical dump (the guaranteed rollback).** The nightly dump ran at 21:27 UTC,
but the car's drive log keeps growing; take one immediately before the change:

```bash
kubectl create job pre-teslamate-4-5-dump --from=cronjob/db-dump-teslamate-postgres -n home-automation
kubectl wait --for=condition=complete job/pre-teslamate-4-5-dump -n home-automation --timeout=300s
kubectl logs job/pre-teslamate-4-5-dump -n home-automation --all-containers | tail -20
```
PASS: job Complete and logs show a validated dump with a `.sha256` sidecar for database
`teslamate` (per `db-dump.sh`, a dump counts only when its sidecar exists; a failed run marks the
Job Failed via the report container, so `kubectl wait` times out instead of passing). FAIL: wait
times out / job Failed: do not proceed. Delete the job afterwards: `kubectl delete job pre-teslamate-4-5-dump -n home-automation`.
The dump lands at `<dumps PVC>/teslamate-postgres/teslamate/<UTC ts>.daily.dump` (PVC `db-dumps`, CIFS class `cifs-db-dumps`; never delete that PVC, see storage-safety.md).

2.5 Interference: no other plan in this slot restarts `teslamate-postgres`, the node, longhorn or cilium
(`conflicts_with`). Note: Renovate PR 504 (postgres 18.6 -> 18.7) includes a teslamate-postgres hunk;
it is NOT merged and the two postgres fleet plans deliver only their own hunks. If 504 gets merged,
`teslamate-postgres` restarts independently: serialise (do this plan after it settles).

## 3) Steps

3.1 Edit the pin (one line, dry-tested on a scratch copy with BSD sed, resulting diff line shown):

```bash
cd /Users/mu/code/cberg-home-nextgen
sed -i '' 's|tag: "4.4.0@sha256:c85b3d447502683ed7bf12fb478e0dae9a985fe975ac22cccb64faeb4c4a5d31"|tag: "4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"|' kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml
git diff -U0 kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml
```
Expected diff:
```
-              tag: "4.4.0@sha256:c85b3d447502683ed7bf12fb478e0dae9a985fe975ac22cccb64faeb4c4a5d31"
+              tag: "4.5.0@sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4"
```
If the diff is empty the sed was a no-op (pin differs): stop.

3.2 Commit and push (shared worktree rules: `--only`, then verify the subject):

```bash
printf 'chore(teslamate): 4.4.0 -> 4.5.0 (pinned tag+digest, resolves floating 4.5)\n\nRefs F-972c3a1b\n' > /tmp/msg-teslamate-4-5.txt
git commit --only kubernetes/apps/home-automation/teslamate/app/helmrelease.yaml -F /tmp/msg-teslamate-4-5.txt
git log -1 --format=%s
git show --stat HEAD
git push origin main
```
The subject must read `chore(teslamate): 4.4.0 -> 4.5.0 ...` and the stat must list only that file. Flux reconciles via webhook; no manual reconcile.
(Add the commit attribution lines the session requires.)

3.3 Wait for the rollout (HelmRelease Ready AND the new generation's pod, see 4.1; Ready alone can green-light the old pod).

## 4) Verification

4.1 Live pod runs the new pin (FAIL: still shows the 4.4.0 digest, i.e. old generation):
```bash
kubectl get pods -n home-automation -l app.kubernetes.io/name=teslamate -o jsonpath='{.items[*].status.containerStatuses[0].imageID}'
```
PASS: contains `sha256:a285b02171a789cf2af5075502d2ec9034b58a42db777a30ae86aef2d0c12af4` and exactly one pod, 1/1 Ready, restartCount not climbing.

4.2 Application version, from the binary (FAIL prints `teslamate 4.4.0`):
```bash
kubectl exec deploy/teslamate -n home-automation -- /opt/app/bin/teslamate version
```
PASS: `teslamate 4.5.0`.

4.3 The migration actually applied and the table exists (FAIL: `to_regclass` returns an empty line, max
version stays `20261014120000`):
```bash
kubectl exec deploy/teslamate-postgres -n home-automation -- psql -U teslamate -d teslamate -tAc "select to_regclass('public.terrain_elevation_queue'), (select max(version) from schema_migrations)"
```
PASS: `terrain_elevation_queue|20261102130000`.

4.4 Existing data intact (a restart must not have touched history; FAIL: counts lower than before):
record `select count(*) from drives` and `select count(*) from charging_processes` in 2.3
(add to the baseline call) and compare: PASS equal or higher (the car may have driven).
```bash
kubectl exec deploy/teslamate-postgres -n home-automation -- psql -U teslamate -d teslamate -tAc "select (select count(*) from drives), (select count(*) from charging_processes)"
```

4.5 Logs clean, case-insensitive (FAIL: non-zero count of `[error]` or Elixir `** (` crash lines;
baseline was 0):
```bash
kubectl logs deploy/teslamate -n home-automation | grep -ciE "\[error\]|\*\* \("
```
PASS: `0`. Also confirm HTTP is serving: `kubectl logs deploy/teslamate -n home-automation --tail=5 | grep -c "Sent 200"` must be >= 1 (readiness probe `GET /` on :4000; FAIL `0` means the probe is not being answered).

4.6 Route reachable (public host is not committed; use the HTTPRoute's host from the live object):
`kubectl get httproute teslamate -n home-automation -o jsonpath='{.spec.hostnames[0]}'` then
`curl -s -o /dev/null -w '%{http_code}' https://<host>/` must print `200` or an Authentik/redirect `30x` consistent with before (record the baseline code in 2.3 for comparison). A `5xx` or `000` FAILS.

4.7 MQTT path alive (optional, only if a car is awake): car state topics keep updating via mosquitto;
if no car activity, state "not exercised" in the report rather than passing it.

## 5) Rollback

Decision order. The new table is additive, and Ecto's migrator only runs migrations whose version
is missing from `schema_migrations`; an applied version with no matching file (4.4.0 has no
`20261102130000`) is ignored. So reverting the image is EXPECTED to boot cleanly with the extra
empty table left in place. This is reasoned from Ecto behaviour, not tested here: verify with 5.1's
checks, and use 5.2 if they fail.

5.1 Image revert (preferred):
```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit <sha of the section 3.2 commit>
git push origin main
```
Confirm: 4.1/4.2 with `4.4.0@sha256:c85b3d44...` and `teslamate 4.4.0`, log-error count `0`, drive/charge counts unchanged from 4.4. The leftover table is harmless; drop it only if the operator wants a pristine schema:
`psql ... -c "drop table terrain_elevation_queue; delete from schema_migrations where version=20261102130000"`.

5.2 Restore from the 2.4 dump (only if 5.1 cannot boot or data is damaged; operator present, scale-down is part of the incident, not routine):
1. Revert the pin as in 5.1, then quiesce the app so nothing writes: suspend the HelmRelease (`flux suspend helmrelease teslamate -n home-automation`) and `kubectl scale deploy/teslamate -n home-automation --replicas=0`.
2. Locate the dump written in 2.4 via a throwaway client pod that mounts PVC `db-dumps` (read-only) and has `postgres:18.6` tools; list `teslamate-postgres/teslamate/` and pick the `.dump` with its `.sha256` sidecar from just before the change.
3. Verify the checksum, then `pg_restore --clean --if-exists --no-owner -h teslamate-postgres -U teslamate -d teslamate <file>` using the password from `secret/teslamate-secret` (key `DATABASE_PASS`; never echo it).
4. `flux resume helmrelease teslamate -n home-automation` and re-run 4.1-4.5 against 4.4.0, with 4.3 expecting max version `20261014120000`.
Secondary: Longhorn has the nightly `daily-backup-all-volumes` backup of volume `teslamate-db` (23:00 UTC), restorable per `docs/sops/longhorn.md`; it is up to a day old and loses newer drives, so prefer the dump.

## 6) Interference notes

- Single-replica Deployment with `Recreate` and an RWO-free app (data lives in the separate Postgres), so no Multi-Attach risk. Expect roughly 30-60 s of no logging while the pod restarts; TeslaMate resumes streaming on its own. A drive in progress during the restart loses a few seconds of positions: schedule when the car is parked if known (check HA `device_tracker`/TeslaMate dashboard first); the nightly window (03:30) is safe.
- No shared infra is changed. Consumers of its MQTT feed (Home Assistant via `mosquitto-internal`) will see the new VIN topic appear; the HA TeslaMate integration may add the serial to device info. That is additive; if an HA entity set changes unexpectedly, that is expected not a regression, but report it.
- Serialise with: `longhorn-1.13.0`, `talos-linux-1.14.6`, `cilium-1.20.5` (listed in `conflicts_with`). Open Renovate PR 504 touches `teslamate-postgres` (see 2.5): do not run this plan in the same slot as a postgres 18.7 roll.
- Does not read Prometheus, so no `kube-prometheus-stack` conflict. Step 0 of the window (safe-update apply) may touch other components first; if it already moved this pin, premise `live-image-is-4-4-0` fails correctly: re-baseline.
- The alias `4.5` will move with 4.5.x patches; this plan pins `4.5.0` on purpose. A later patch (4.5.1) arrives as its own update through the normal lanes.

**Repo note for the report:** coverage's "fewer version components" heuristic flagged a normal two-component minor target; the tag itself is real and fixed. Consider emitting the concrete `X.Y.Z` of the matching Hub tag instead of holding such updates (not changed here).
