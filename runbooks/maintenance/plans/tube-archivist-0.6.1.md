---
plan_id: tube-archivist-0.6.1
component: tube-archivist
pr: 643
kind: image
current: "bbilly1/tubearchivist:v0.6.0"
target: "bbilly1/tubearchivist:v0.6.1"
update_type: patch
risk: low
est_duration_min: 20
needs_reboot: false
touches:
  namespaces: [download]
  resources:
    - helmrelease/tube-archivist
    - deployment/tube-archivist             # strategy Recreate: ~1-3 min UI/API outage, in-flight celery tasks killed
    - pvc/tube-archivist-cache-2g           # holds /cache/db.sqlite3 (Django DB); django_celery_beat 0020 adds an index here (forward-only, additive)
    - pvc/tube-archivist-youtube            # CIFS, re-mounted by the new pod only; NOT deleted, NOT recreated
    - httproute/tube-archivist              # unchanged; its backend is down for the Recreate gap
  shared: [media]                           # consumer of the //NAS/media/downloads share (subdir /tube-archivist)
depends_on: []
conflicts_with:
  - redis-fleet-8.12.0                      # restarts download/tube-archivist-redis (this app's celery broker); both plans gate on celery reconnect
  - kube-prometheus-stack-93.3.0            # §4 reads Prometheus/Alertmanager for the TubeArchivist* alerts
  - media-naming-p3                         # shared [media]: renames on the share TA indexes; do not restart TA mid-rename
exclusive: false
security_ref: F-f09ab0ad
capability_change: false                    # dependency/yt-dlp bump + two fixes; the only permission change narrows two notification endpoints to admins, and the single TA account is the superuser (measured 2026-12-02: 1 user, is_superuser=1)
rollback_class: git-revert
finding_refs: [F-c976d5e4, F-f09ab0ad]
review: null
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - v0.6.1 live via Renovate #643 at Step 0 2026-12-12 (a5b05c6a1); section-4 gates green read-only
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/backup.md
generated: "2026-12-02"
premises:
  # Read-verb only, one pipeline each. Measured 2026-12-02 against the live cluster / repo.
  - id: app-image-current
    why: >-
      `current:` claims the app runs v0.6.0. Anything else means Step 0 (or a hand edit) already moved it; if it reads
      v0.6.1 the work is done and this plan retires.
    run: kubectl get deploy tube-archivist -n download -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "bbilly1/tubearchivist:v0.6.0"
  - id: es-companion-unchanged
    why: >-
      v0.6.1 changes nothing ES-side; the plan assumes the ES companion stays on 9.5.5 (= upstream tubearchivist-es latest,
      digest 9513a22c...). A different ES means an ES plan ran or is mid-flight: stop and re-plan.
    run: kubectl get deploy tube-archivist-elasticsearch -n download -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "bbilly1/tubearchivist-es:9.5.5"
  - id: manifest-pin-current
    why: The PR #643 / fallback sed edits exactly one `tag: v0.6.0` line; zero means the manifest already moved.
    run: "grep -c 'tag: v0.6.0' kubernetes/apps/download/tube-archivist/app/helmrelease.yaml"
    expect_exact: "1"
  - id: removed-env-vars-absent
    why: >-
      v0.6.1 run.sh now runs `ta_stop_on_error` FIRST (commit df2d3916 "fail early on incompatible state"): if HOST_UID,
      HOST_GID or TA_BACKEND_PORT is set the container sleeps 60 s and exits, i.e. crash-loops. Must read 0.
    run: kubectl get deploy tube-archivist -n download -o jsonpath='{.spec.template.spec.containers[0].env[*].name}' | tr ' ' '\n' | grep -c -e HOST_UID -e HOST_GID -e TA_BACKEND_PORT
    expect_exact: "0"
  - id: cifs-subdir-not-root
    why: >-
      Storage-safety pre-flight (subdir): the media PV must point at the per-app subdir, never `/`. The plan neither
      deletes nor recreates this PVC; the premise proves the blast radius stays one app's folder if anything goes wrong.
    run: kubectl get pv pvc-a60f7aa4-29d3-4103-81b8-4a8dd8d6bae8 -o jsonpath='{.spec.csi.volumeAttributes.subdir}'
    expect_exact: "/tube-archivist"
  - id: cifs-reclaim-retain
    why: Storage-safety pre-flight (reclaim) for the same PV.
    run: kubectl get pv pvc-a60f7aa4-29d3-4103-81b8-4a8dd8d6bae8 -o jsonpath='{.spec.persistentVolumeReclaimPolicy}'
    expect_exact: "Retain"
  - id: cifs-storageclass
    why: Storage-safety pre-flight (StorageClass) — class reclaim must be Retain.
    run: kubectl get storageclass cifs-tube-archivist-media -o jsonpath='{.reclaimPolicy}'
    expect_exact: "Retain"
  - id: strategy-recreate
    why: Single-replica Deployment on an RWO Longhorn PVC (cache) must not RollingUpdate (Multi-Attach).
    run: kubectl get deploy tube-archivist -n download -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
---

# tube-archivist v0.6.0 -> v0.6.1

## 1. Summary & why held

Bumps the Tube Archivist app image `bbilly1/tubearchivist` from `v0.6.0` to `v0.6.1` (Renovate PR #643: one-line
tag change in `kubernetes/apps/download/tube-archivist/app/helmrelease.yaml`; Flate Render Gate and both Flux Local
Diff checks pass). The ES companion (`bbilly1/tubearchivist-es:9.5.5`) and Redis (`redis:8.12.0-alpine`) are NOT
touched.

**Why it was held.** The auto-updater's pre-release gate (`coverage.prerelease_target_hold` →
`_prerelease_digest_twin`) found the target digest-identical to the tag `unstable`, and `_PRERELEASE_TAG` treats
`unstable` as a pre-release name. The `*bbilly1/tubearchivist*` deny rule (`max: patch`) does NOT hold this: it is a
patch.

**Verdict on the hold: false positive.** Measured 2026-12-02:

- GitHub `tubearchivist/tubearchivist` release `v0.6.1`: `draft: false`, `prerelease: false`, marked **Latest**,
  published 2026-11-29T14:42Z.
- Docker Hub digests: `v0.6.1` = `latest` = `unstable` = `sha256:f316baf5263588f47f63343e9145c59c59c1b37489249c2c303f5ea8c430a9e6`,
  all pushed within 7 s of each other (14:47:37-14:47:43Z) by the release build. `unstable` is a rolling channel tag
  (introduced in this very release cycle by commit `e1dd63cc` "add unstable tag", which briefly set
  `TA_VERSION = "v0.6.1-unstable"`); the release commit `f86828cd` "bump TA_VERSION" set it to `"v0.6.1"`, and at the
  instant of a release the rolling tag necessarily points at the release build. A digest twin with `latest` + a
  non-prerelease GitHub release is a GA, not an RC.

**Upstream notes (verbatim):** "Minor release, shipping latest yt-dlp version. ... Changed: Bumped dependencies; Ship
latest yt-dlp. Fixed: Fixed notification API permission limitations; Fixed web manifest icon loading URL."

**What actually changes (from `gh api compare v0.6.0...v0.6.1`, 10 commits, 9 files):**

| Area | Change | Impact here |
|---|---|---|
| `docker_assets/run.sh` | `python manage.py ta_stop_on_error` moved BEFORE the yt-dlp auto-update | refuses to start if `HOST_UID`/`HOST_GID`/`TA_BACKEND_PORT` is set — none is (premise `removed-env-vars-absent`, in-pod `env` also 0) |
| `backend/requirements.txt` | Django 6.0.9→6.1.3, celery 5.6.3→`celery[redis]` 5.7.0, redis-py 7.4.1→8.2.0, apprise 1.13.1→2.3.0, deepdiff 8→9, yt-dlp 2026.10.21→2026.11.23, `django-celery-beat` 2.9.0 → git pin `bd61be06` | see migration row below; redis-py 8 vs server 8.12 is fine |
| `django-celery-beat` git pin | 117 commits past v2.9.0, incl. **`migrations/0020_periodictask_beat_periodic_enabled_idx.py`** — `AddIndex(periodictask, fields=['enabled'])` | `run.sh` runs `python manage.py migrate` on start: one **forward-only, additive** index on `/cache/db.sqlite3` (live: last applied `0019_alter_periodictasks_options`, 6 periodic tasks). Django ignores applied-but-unknown migrations on a downgrade, and older code does not read the index, so a revert to v0.6.0 still boots; the DB is copied first anyway (§3 step 2). |
| `backend/task/views.py` | `permission_classes = [AdminOnly]` on the notification schedule + test views | the only TA account is the superuser (1 user, `is_superuser=1`), so no behaviour change |
| frontend | webmanifest icon URL | cosmetic |

**ES / index migrations: none.** No file under ES index setup changed; `tubearchivist-es` has no new tag since
9.5.5 (2026-10-25, = `latest`). **Redis companion: none** (the server side is untouched; only the Python client
library moved). The open note F-961ec5e1 (ta_* reindex before an ES 10 bump) is unaffected.

yt-dlp note: `TA_AUTO_UPDATE_YTDLP: "release"` already pip-updates yt-dlp at every start, so the shipped yt-dlp bump is
not new behaviour for this deployment.

Security: cited as `security_ref: F-f09ab0ad` (detail on the finding record, not here). Whether the dependency bumps
clear it is measured by the next sweep's image scan, not asserted by this plan.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh).

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py tube-archivist-0.6.1 --require-premises` — all PASS. If
   `app-image-current` reads `v0.6.1`, Step 0 already landed it: verify §4 and retire this plan, do nothing else.
2. Target is still a GA and still the same build (network check, not a premise):
   ```bash
   gh release view v0.6.1 -R tubearchivist/tubearchivist --json isPrerelease,isDraft   # expect {"isDraft":false,"isPrerelease":false}
   for t in v0.6.1 latest; do curl -s "https://hub.docker.com/v2/repositories/bbilly1/tubearchivist/tags/$t" | python3 -c "import sys,json;print('$t',json.load(sys.stdin)['digest'])"; done
   # expect both = sha256:f316baf5263588f47f63343e9145c59c59c1b37489249c2c303f5ea8c430a9e6
   ```
   If `v0.6.1` was re-pushed with a different digest, STOP (re-plan: the notes above no longer describe the image).
3. PR still the one-liner and green: `gh pr diff 643` shows only `-tag: v0.6.0` / `+tag: v0.6.1`;
   `gh pr checks 643` all pass.
4. Workloads healthy, Flux clean:
   ```bash
   kubectl get deploy tube-archivist tube-archivist-elasticsearch tube-archivist-redis -n download   # all 1/1
   flux get hr -n download tube-archivist tube-archivist-redis tube-archivist-elasticsearch            # all Ready=True
   ```
5. Fresh Longhorn backup of the cache volume (holds the Django DB). Window runs 03:30, backup CronJob
   `storage/daily-backup-all-volumes` runs 23:00 UTC:
   ```bash
   kubectl get volume tube-archivist-cache-2g -n storage -o jsonpath='{.status.lastBackupAt} {.status.robustness}{"\n"}'
   # expect a timestamp < 30 h old and "healthy" (2026-12-02: 2026-12-01T23:10:42Z healthy)
   ```
6. Record BASELINES (write them into the window log; §4 compares against them):
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- sh -c 'cd /app && python manage.py shell -c "from common.src.es_connect import ElasticWrap; print(ElasticWrap(\"ta_video/_count\").get())"'
   # 2026-12-02: ({'count': 1693, ...}, 200)   -> BASE_VIDEOS
   kubectl exec -n download deploy/tube-archivist -c app -- sh -c 'cd /app && python manage.py shell -c "from common.src.es_connect import ElasticWrap; print(ElasticWrap(\"ta_channel/_count\").get())"'
   # 2026-12-02: count 35                   -> BASE_CHANNELS
   kubectl exec -n download deploy/tube-archivist -c app -- python -c "import sqlite3;c=sqlite3.connect('file:/cache/db.sqlite3?mode=ro',uri=True);print(c.execute('select count(*) from django_celery_beat_periodictask where enabled=1').fetchone()[0], c.execute('select count(*) from user_account').fetchone()[0])"
   # 2026-12-02: "6 1"                      -> BASE_TASKS BASE_USERS
   ```
7. Optional courtesy: avoid restarting mid-download. `kubectl logs -n download deploy/tube-archivist -c app --since=10m | grep -i -c download`
   is informational only; an interrupted download is re-queued by TA and interruption is acceptable at night.

## 3. Steps

1. **Active-update marker** (alert-triage treats slip-through alerts as expected), per `application-update.md` §4:
   ```bash
   runbooks/update-marker.sh add tube-archivist download 2 "v0.6.0->v0.6.1"
   ```
   No Alertmanager silence and no remediation change: this is the SOP's Low tier, and a Flux auto-rollback to
   v0.6.0 is a SAFE outcome here (the only migration is additive).
2. **Copy the Django DB before the forward-only migration** (SQLite online-backup API — consistent while the app
   runs; dry-tested on a scratch DB, `integrity_check` = `ok`):
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- python -c "import sqlite3;s=sqlite3.connect('/cache/db.sqlite3');d=sqlite3.connect('/cache/db.sqlite3.pre-v0.6.1');s.backup(d);print(d.execute('pragma integrity_check').fetchone()[0], d.execute('select count(*) from django_migrations').fetchone()[0]);d.close()"
   # expect: "ok 45" (45 = migration rows on 2026-12-02; must equal the live count)
   ```
   The file lives on the same Longhorn PVC (`/cache`, 24Gi, 1% used); last night's Longhorn backup (§2.5) is the
   second copy.
3. **Land the bump** — merge the Renovate PR (GitOps; the Flux webhook reconciles):
   ```bash
   gh pr merge 643 --squash
   ```
   Fallback if the PR is gone/conflicted (edit on `main`, commit only this path):
   ```bash
   sed -i '' 's/^\([[:space:]]*tag:\) v0\.6\.0$/\1 v0.6.1/' kubernetes/apps/download/tube-archivist/app/helmrelease.yaml
   # dry-tested on a scratch copy, resulting diff:  40c40  <               tag: v0.6.0  ---  >               tag: v0.6.1
   git commit --only kubernetes/apps/download/tube-archivist/app/helmrelease.yaml -m "fix(container): update bbilly1/tubearchivist ( v0.6.0 → v0.6.1 )"
   git log -1 --format=%s     # confirm the subject is yours before pushing
   git show --stat HEAD       # exactly one file
   git push
   ```
4. **Wait for the rollout** (Recreate: old pod terminates, new pod starts; startup probe allows 300 s; the yt-dlp
   self-update and `migrate` run before the web server):
   ```bash
   kubectl rollout status deploy/tube-archivist -n download --timeout=10m
   ```
   `rollout status` can green-light the OLD generation — §4.1 checks the running digest, which is the real gate.
5. Remove the marker after §4 passes: `runbooks/update-marker.sh clear tube-archivist` (or let its 2 h TTL lapse).

**No PVC is deleted, recreated, or edited by any step.** The CIFS PVC `tube-archivist-youtube` is only re-mounted by
the replacement pod.

## 4. Verification

1. **Running image is the target build** (guards against `rollout status` reading the old generation):
   ```bash
   kubectl get pods -n download -l app.kubernetes.io/instance=tube-archivist,app.kubernetes.io/controller=main -o jsonpath='{range .items[*]}{.metadata.name} {.status.containerStatuses[0].imageID}{"\n"}{end}'
   ```
   PASS: exactly one pod, imageID ends `@sha256:f316baf5263588f47f63343e9145c59c59c1b37489249c2c303f5ea8c430a9e6`.
   FAIL looks like: `...@sha256:0cbc18aa...` (v0.6.0 still serving) or two pods. If the label selector returns
   nothing, fall back to `kubectl get pods -n download | grep '^tube-archivist-[0-9a-f]*-'` — an empty answer is a
   FAIL, not a pass.
2. **App reports the new version** (contents of the thing changed):
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- sh -c 'cd /app && python -c "from config import settings; print(settings.TA_VERSION)"'
   ```
   PASS: `v0.6.1`. (Live 2026-12-02 prints `v0.6.0`; `v0.6.1-unstable` would mean the rolling pre-release build.)
3. **Migration applied, nothing lost in the Django DB:**
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- python -c "import sqlite3;c=sqlite3.connect('file:/cache/db.sqlite3?mode=ro',uri=True);print(c.execute(\"select max(name) from django_migrations where app='django_celery_beat'\").fetchone()[0], c.execute('select count(*) from django_celery_beat_periodictask where enabled=1').fetchone()[0], c.execute('select count(*) from user_account').fetchone()[0])"
   ```
   PASS: `0020_periodictask_beat_periodic_enabled_idx <BASE_TASKS> <BASE_USERS>` (i.e. `... 6 1`). FAIL: still `0019`
   (migrate did not run — check the start log) or a lower task/user count (schedules wiped).
4. **CONTENTS ASSERTION: the new app process reads the same Elasticsearch library** — measured by the app's own ES
   client in the new image, compared to the §2.6 baselines:
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- sh -c 'cd /app && python manage.py shell -c "from common.src.es_connect import ElasticWrap; print(ElasticWrap(\"ta_video/_count\").get()); print(ElasticWrap(\"ta_channel/_count\").get())"'
   ```
   PASS: both tuples end in `, 200)` and `count >= BASE_VIDEOS` / `count >= BASE_CHANNELS` (1693 / 35 on 2026-12-02;
   a new download can only raise them). FAIL prints a non-200 status with an error body (ES auth / connection broken
   by the client-library bump) or a count of 0 (wrong index / empty library) — a green pod with an empty library
   fails here.
5. **CONTENTS ASSERTION: the celery worker is alive on the (unchanged) Redis broker** — the redis-py 7→8 and
   celery 5.7 bumps are the likeliest silent break:
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- sh -c 'cd /app && timeout 30 celery -A task inspect ping'
   ```
   PASS: a `pong` line and `1 node online.` (measured 2026-12-02 on v0.6.0). FAIL: `Error: No nodes replied within
   time constraint` or a connection traceback.
6. **Media share still mounted and readable through the new pod** (no write):
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- sh -c 'ls /youtube | wc -l'
   ```
   PASS: the same non-zero count as before (29 entries on 2026-12-02; record it in §2.6). 0 = mount failed or wrong subdir.
7. **Web/route answers:** `kubectl exec -n download deploy/tube-archivist -c app -- python -c "import urllib.request;print(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8000/',headers={'Host':'localhost'}),timeout=5).status)"` → `200`
   (a Host-header regression prints `HTTP Error 400`). Then the in-cluster consumer: wait for the next `:30` run of
   CronJob `download/tube-archivist-image-sync` (it logs in via `http://tube-archivist`) and assert its newest Job
   `Completed`: `kubectl get jobs -n download --sort-by=.metadata.creationTimestamp | grep image-sync | tail -1`.
   A login regression shows the Job `Failed` with `login failed: HTTP 4xx` in its log.
8. **Alerts quiet 15 min after the pod went Ready.**

CONTROL: alertname TubeArchivistPodCrashLooping — must be NOT firing 15 min after Ready (it would fire on the
`ta_stop_on_error` 60 s-sleep-and-exit loop or a probe-driven restart loop).
CONTROL: alertname TubeArchivistPodNotReady — must be NOT firing (the new pod Ready within its 300 s startup budget).
CONTROL: metric kube_pod_container_status_restarts_total — `{namespace="download",pod=~"tube-archivist-.*"}` for the
new pod must stay 0 across the 15 min soak (the TubeArchivistPodRestarted warning reads the same series).

Read them via the Alertmanager API or `curl -s localhost:9090/api/v1/alerts` (port-forward
`svc/kube-prometheus-stack-prometheus`); an empty alert list with the port-forward up is a pass only if
`curl -s 'localhost:9090/api/v1/query?query=kube_pod_container_status_restarts_total{namespace="download"}'`
returns non-empty (proves the instrument sees the namespace).

## 5. Rollback

Trigger: any §4 gate fails and is not fixed within the window.

1. Revert the bump (GitOps):
   ```bash
   git revert --no-edit <merge-sha-of-PR-643>      # or of the fallback commit
   git log -1 --format=%s && git show --stat HEAD    # one file, your subject
   git push
   kubectl rollout status deploy/tube-archivist -n download --timeout=10m
   ```
   Confirm: §4.1 imageID ends `@sha256:0cbc18aa953c72ec7dfdd6f8fa7c2fe89b5d04489857d7baa354fecbd6181e69`, §4.2
   prints `v0.6.0`, §4.4 counts equal baseline, §4.5 pongs.
2. The `0020` index stays in the SQLite DB after a revert. That is expected and harmless (v0.6.0's
   django-celery-beat 2.9.0 does not reference it; Django skips applied migrations it has no file for).
   **DB restore — only if §4.3 showed lost schedules/users** (do it BEFORE the revert, while v0.6.1 is still running
   and exec-able), restoring the copy from §3.2 with the same online-backup API:
   ```bash
   kubectl exec -n download deploy/tube-archivist -c app -- python -c "import sqlite3;s=sqlite3.connect('/cache/db.sqlite3.pre-v0.6.1');d=sqlite3.connect('/cache/db.sqlite3');s.backup(d);print(d.execute('pragma integrity_check').fetchone()[0]);d.close()"
   # expect "ok"; then do step 1 (the revert restarts the pod onto the restored DB)
   ```
   If v0.6.0 cannot start after the revert (not expected), restore the Longhorn backup of `tube-archivist-cache-2g`
   from the last 23:00 UTC run per `docs/sops/backup.md` (operator-present; no PVC delete — restore into the existing
   static volume name as that SOP describes).
3. ES data and the CIFS media are never written by this change, so no restore path exists or is needed for them.
4. Remove the update marker; leave PR state as is and report the failing gate on F-c976d5e4.

## 6. Interference notes

- **Not shared infra.** Restarts one Deployment in `download`; ES and Redis pods are not restarted. Only downstream:
  CronJobs `tube-archivist-image-sync` (`:30`) and `tube-archivist-nfo-sync` (`:00`) — a run landing inside the
  1-3 min Recreate gap fails once and the next hourly run recovers. Jellyfin/Plex read the same media folder but
  not this app.
- `conflicts_with`:
  - `redis-fleet-8.12.0` restarts `tube-archivist-redis`, this app's broker, and gates on celery reconnect — two
    plans flapping the same broker/consumer pair in one window make §4.5 unattributable. (Observed 2026-12-02:
    `tube-archivist-redis` already runs `redis:8.12.0-alpine`, pod 7 h old — that plan's `current:` may be stale for
    this consumer; not this plan's job to fix.)
  - `kube-prometheus-stack-93.3.0` — §4 reads Prometheus/Alertmanager (exclusive anyway).
  - `media-naming-p3` — renames on the shared media tree; TA must not restart into a half-renamed folder.
  These are declared on THIS side only; the other plans do not list this one (planner may not edit them).
- No ordering dependency on any ES plan: v0.6.1 has no index change. F-961ec5e1 (reindex before ES 10) remains
  independent.
- Fits the `nightly` unattended window by shape (patch, low, git-revert, no capability change) once reviewed.
