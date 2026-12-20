# SOP: iCloud Docker Re-authentication (2FA session recovery)

> Description: Recover the Apple session of any `icloud-docker-*` instance (mandarons/icloud-drive) when it expires, including the modern-2FA flow that the bundled `icloud` CLI gets wrong, and the quota-exhaustion mitigation (stop the retry loop before re-auth).
> Version: `2026.11.23`
> Last Updated: `2026-11-23`
> Owner: `operator`

---

## 1) Description

Each `icloud-docker-<instance>` deployment keeps a local mirror of one Apple
ID's iCloud Drive + Photos. Its Apple session
expires every ~30-60 days; when it does, every sync cycle (~10 min) fails with
`Authentication required for Account. (421)` / `2FA is required. Please log in.`
and the container loops, re-attempting auth on each cycle.

This SOP covers re-authenticating the session. The account uses **modern 2FA**
(`hsaVersion 2`), and the re-auth must be done **interactively** by the operator
(only they can approve the iPhone 2FA push and read the code).

**Set `INSTANCE` before running any command in this SOP:**

```bash
export INSTANCE=mu        # or: andrea
```

- Scope: `backup` namespace, deployment `icloud-docker-$INSTANCE`, session PVC
  `icloud-docker-$INSTANCE-session` (**ReadWriteOnce**; Longhorn — `mu` is on
  `longhorn-static`, `andrea` on dynamic `longhorn`).
- **Instances are independent.** Session, secret, config and data are all
  per-instance, and Apple's 2FA quota is per Apple ID. Re-authing one never
  touches the other — scale down only the instance you are fixing; the other
  keeps syncing.
- Prerequisites: `kubectl` + `flux` (via mise shims), operator's Apple device to
  approve the 2FA push, the Apple ID + password already in the SOPS secret.
- Out of scope: changing Apple credentials (separate — edit `secret.sops.yaml`).

### Why the bundled `icloud` CLI fails

`icloudpy` 0.8.0's `icloud` command checks `requires_2sa` **before**
`requires_2fa`. On a modern-2FA account both are `True`, so it takes the dead
**legacy two-step (2SA)** branch and prints
`Two-step authentication required. Please enter validation code`. That branch
needs enumerable trusted SMS devices (this account has **0**), so it never
pushes and never completes. We bypass it with a tiny script that drives the
**2FA** path directly (`validate_2fa_code` + `trust_session`).

### iOS 26.4+ needs an explicit push request (icloudpy ≥ 0.9.0)

**Primary root cause since early 2026.** Apple changed the auth flow around
iOS 26.4: the 2FA code is **no longer auto-pushed** to trusted devices. The
client must first send `PUT /verify/trusteddevice/securitycode` (empty body)
to *request* the push. Without it, `requires_2fa` returns `True` but **no
dialog appears on any device** (iPhone/iPad/Mac) — auth just stalls.
Upstream: [mandarons/icloud-docker#453](https://github.com/mandarons/icloud-docker/issues/453),
[#426](https://github.com/mandarons/icloud-docker/issues/426).

The fix is **icloudpy 0.9.0** (2026-05-31), which adds
`ICloudPyService.trigger_2fa_push_notification()`. It is **opt-in** — neither
icloudpy nor icloud-docker's own auth loop calls it automatically, so the
re-auth script below calls it explicitly right after `requires_2fa` is `True`.

**Image requirement:** both HelmReleases pin release `2.1.0` by digest
(`sha256:c57e8248…`, icloudpy 0.10.0, which keeps `trigger_2fa_push_notification()`).
Release v1.25.0 and older bundle the broken icloudpy 0.8.0; until the 2.1.0
upgrade the pin was a `main` build (`sha256:91486ec1…`). If you ever see the
script print `icloudpy < 0.9.0 in this image`, the pin regressed — restore it.

### The retry-storm / quota trap

Apple rate-limits 2FA verification-code sends to a handful per day. If the
container is left looping, it exhausts the quota and Apple **silently stops
pushing to every device** while still reporting `requires_2fa: True`. Symptom:
no push on iPhone **or** Mac, yet `me.com` may have worked earlier. **Always
stop the loop first** (scale to 0 + suspend Flux), then re-auth once.

---

## 2) Overview

| Setting | Value |
|---------|-------|
| Instance | `mu` · `andrea` — export `INSTANCE` before running anything below |
| Namespace | `backup` |
| Deployment | `icloud-docker-$INSTANCE` |
| HelmRelease | `icloud-docker-$INSTANCE` (Flux-managed) |
| Session dir | `/config/session_data` (PVC `icloud-docker-$INSTANCE-session`, Longhorn, RWO) |
| Session files | `<appleid-slug>` + `<appleid-slug>.session` (slug = Apple ID with `@`/`.` stripped) |
| Credentials | secret `icloud-docker-$INSTANCE-secrets` → `SECRET_ICLOUD_USERNAME`, `SECRET_ICLOUD_PASSWORD` |
| CIFS file owner | uid/gid **1000** (real pod remaps `abc` 911→1000 via `PUID=1000`) |
| Auth library | `icloudpy` 0.10.0 (icloud-docker 2.1.0) via the pinned image digest (endpoint `idmsa.apple.com/appleauth/auth`) |
| Session lifetime | ~30-60 days |

---

## 3) Blueprints

- App manifests: `kubernetes/apps/backup/icloud-docker-$INSTANCE/app/`
  (`helmrelease.yaml`, `secret.sops.yaml`, `configmap.sops.yaml`, `pvc.yaml`).
- Credentials source of truth: `kubernetes/apps/backup/icloud-docker-$INSTANCE/app/secret.sops.yaml`
  (SOPS-encrypted; never edit decrypted outside the repo path).

The re-auth pod and script below are **ephemeral / not committed** — spawn them
on demand, delete when done.

### Re-auth pod manifest

A dedicated throwaway pod is required because the session PVC is **RWO** (only
one pod can mount it) and must run as **uid 1000** so the new session files are
owned correctly (a `sleep` override skips the image's `PUID` remap, leaving
`abc` at its image-default uid 911 → CIFS write `Permission denied`).

The pod name and both refs are instance-scoped. **Never point one instance's
re-auth pod at the other instance's session PVC** — you would overwrite a
healthy trusted session with the wrong Apple ID's cookies.

```bash
cat <<EOF | kubectl apply -f -
apiVersion: v1
kind: Pod
metadata:
  name: icloud-reauth-$INSTANCE
  namespace: backup
  labels:
    app.kubernetes.io/name: icloud-reauth-$INSTANCE
spec:
  restartPolicy: Never
  securityContext:
    runAsUser: 1000
    runAsGroup: 1000
    fsGroup: 1000
  containers:
    - name: app
      # MUST be the same pinned digest as the HelmRelease. Releases <= v1.25.0
      # ship icloudpy 0.8.0, which has no trigger_2fa_push_notification() —
      # the script below would abort with `icloudpy < 0.9.0 in this image`
      # and no 2FA push would ever arrive.
      image: mandarons/icloud-drive:2.1.0@sha256:c57e8248fefc55d490f090eb5edd08ff53045861e4b8f532403926b38af36ba9
      command: ["sleep", "infinity"]
      env:
        - name: HOME
          value: /tmp
      envFrom:
        - secretRef:
            name: icloud-docker-$INSTANCE-secrets
      volumeMounts:
        - name: session
          mountPath: /config/session_data
  volumes:
    - name: session
      persistentVolumeClaim:
        claimName: icloud-docker-$INSTANCE-session
EOF
kubectl -n backup wait --for=condition=Ready pod/icloud-reauth-$INSTANCE --timeout=120s
```

### Re-auth script (`/tmp/reauth2fa.py`)

Reads the Apple ID + password from the secret-provided env vars (no PII in the
repo). Drives the modern-2FA flow directly.

```bash
kubectl -n backup exec -i icloud-reauth-$INSTANCE -c app -- sh -c 'cat > /tmp/reauth2fa.py' <<'PY'
import os, sys
from icloudpy import ICloudPyService

user = os.environ["SECRET_ICLOUD_USERNAME"]
pw = os.environ["SECRET_ICLOUD_PASSWORD"]
api = ICloudPyService(user, pw, cookie_directory="/config/session_data")

if api.requires_2fa:
    print(">> Modern 2FA required.")
    # iOS 26.4+ (early 2026): Apple NO LONGER auto-pushes the code to trusted
    # devices. The client must explicitly request it via
    # PUT /verify/trusteddevice/securitycode — icloudpy 0.9.0's
    # trigger_2fa_push_notification() does exactly that. Without this call,
    # requires_2fa is True but NO dialog appears on any device (the "no prompt
    # on iPhone/iPad/Mac" symptom; upstream mandarons/icloud-docker#453).
    if hasattr(api, "trigger_2fa_push_notification"):
        api.trigger_2fa_push_notification()
        print(">> Push requested — a 6-digit code should now appear on your iPhone/iPad/Mac.")
    else:
        print("!! icloudpy < 0.9.0 in this image — it CANNOT request the push that "
              "iOS 26.4+ requires, so no code will ever arrive. Pin the image to a "
              ">= 0.9.0 build (release 2.1.0, digest sha256:c57e8248…) and retry."); sys.exit(3)
    code = input("Enter the 6-digit code shown on your device: ").strip()
    if not api.validate_2fa_code(code):
        print("!! Code rejected by Apple."); sys.exit(1)
    print(">> Code accepted.")
    if not api.is_trusted_session:
        print(">> Trusting/saving session...")
        print(">> trust_session:", api.trust_session())
    else:
        print(">> Session already trusted.")
elif api.requires_2sa:
    print("!! Apple fell back to legacy 2SA with no trusted devices -- quota likely still throttled; wait and retry."); sys.exit(2)
else:
    print(">> Already authenticated, no challenge needed.")

print(">> Final: requires_2fa =", api.requires_2fa, "| is_trusted_session =", api.is_trusted_session)
PY
```

---

### Non-interactive variant (agent-driven, no TTY)

The script above uses `input()`, so it needs an interactive terminal. If you are
driving this from an automation/agent context that cannot type into a TTY, do
**not** split it into two `kubectl exec` calls — one to request the push and a
second to validate. `ICloudPyService.__init__` re-authenticates, and with no
trusted session yet `_validate_token()` fails, so it re-signs in and mints a
fresh `scnt`/`session_id`. The code Apple already pushed belongs to the previous
session and is rejected — costing a code from the daily quota each attempt.

Keep it to **one process** and hand the code in through a file it polls:

```python
# ... after api.trigger_2fa_push_notification() ...
CODE_FILE = "/tmp/code.txt"
code = None
for _ in range(600):                      # 10 min
    if os.path.exists(CODE_FILE):
        c = open(CODE_FILE).read().strip()
        if len(c) >= 6:
            code = c
            break
    time.sleep(1)
if not code:
    print("!! Timed out waiting for the code."); sys.exit(2)
```

Run it backgrounded (`kubectl -n backup exec <pod> -c app -- python3 -u
/tmp/reauth2fa.py &`), then deliver the code once the operator reads it off the
device:

```bash
kubectl -n backup exec icloud-reauth-$INSTANCE -c app -- \
  sh -c 'printf "123456" > /tmp/code.txt'
```

Use `python3 -u` so the "PUSH SENT" line is not stuck in a stdio buffer. Verified
working on the `andrea` first-auth, 2026-08-08.

---

## 4) Operational Instructions

### Step 1 — Stop the retry loop (mandatory, before anything else)

```bash
export PATH="$HOME/.local/share/mise/shims:$PATH"
export INSTANCE=mu        # or: andrea — everything below is scoped to it
kubectl -n backup scale deploy icloud-docker-$INSTANCE --replicas=0
flux suspend helmrelease icloud-docker-$INSTANCE -n backup   # stops a git-triggered helm upgrade re-scaling to 1 mid-re-auth
kubectl -n backup wait --for=delete pod -l app.kubernetes.io/name=icloud-docker-$INSTANCE --timeout=90s
```

### Step 2 — Let the 2FA quota reset (if pushes are dead)

If a re-auth attempt shows **no push on any device**, the daily 2FA send quota
is exhausted. Wait until `me.com` login pushes to the iPhone again (a few hours,
sometimes next day). The loop is now stopped, so nothing re-burns the quota.

### Step 3 — Spawn the re-auth pod + script

Apply the pod manifest and write the script (both in section 3).

### Step 4 — Re-authenticate (interactive)

```bash
export PATH="$HOME/.local/share/mise/shims:$PATH"
kubectl -n backup exec -it icloud-reauth-$INSTANCE -c app -- python3 /tmp/reauth2fa.py
```

Approve the iPhone push, type the 6-digit code, Enter. Expect
`Final: requires_2fa = False | is_trusted_session = True`.

### Step 4b — Prove data access BEFORE resuming (pending iCloud terms)

`requires_2fa = False` proves the **sign-in** works, not that iCloud will serve
**data**. On 2026-09-25 a clean re-auth was followed by an app that failed every
start with `Authentication required for Account. (421)` on `setup/ws/1/validate`
and then `409 Client Error ... signin/init`. The cause was
`termsUpdateNeeded: true` in the `accountLogin` response: until updated iCloud
terms are accepted, Apple withholds `X-APPLE-WEBAUTH-TOKEN` and
`X-APPLE-DS-WEB-SESSION-TOKEN`. So every session check returns 421, CloudKit answers
`AUTHENTICATION_FAILED: no auth method found`, and the fallback sign-in fails with 409.
The 421/409 look like an auth bug but are symptoms. **Do not patch icloudpy for
them** — that was tried and was unnecessary.

Still in the re-auth pod, before tearing it down (no password sign-in, no 2FA):

```bash
kubectl -n backup exec -i icloud-reauth-$INSTANCE -c app -- python3 - <<'PY'
import os, json
import icloudpy.base as b
class Probe(b.ICloudPyService):
    def authenticate(self, force_refresh=False, service=None): pass  # no network
api = Probe(os.environ["SECRET_ICLOUD_USERNAME"], os.environ["SECRET_ICLOUD_PASSWORD"],
            cookie_directory="/config/session_data")
api._authenticate_with_token()          # accountLogin with the stored token
d = api.data
print("termsUpdateNeeded:", d.get("termsUpdateNeeded"), "| isRepairNeeded:", d.get("isRepairNeeded"),
      "| webAccess:", d.get("dsInfo", {}).get("isWebAccessAllowed"),
      "| WEBAUTH-TOKEN cookie:", any(c.name == "X-APPLE-WEBAUTH-TOKEN" for c in api.session.cookies))
PY
```

Pass = `termsUpdateNeeded: False` **and** `WEBAUTH-TOKEN cookie: True`. If terms
are pending, the Apple ID owner signs in at **icloud.com** in a browser and
accepts them, then re-run the probe. No new 2FA code is needed: the session is
already trusted. Only then go to Step 5.

### Step 5 — Tear down + restore service (mind the RWO ordering)

The session PVC is RWO — **delete the re-auth pod BEFORE scaling the app up**,
or the app pod can't mount the volume.

```bash
kubectl -n backup delete pod icloud-reauth-$INSTANCE
kubectl -n backup wait --for=delete pod/icloud-reauth-$INSTANCE --timeout=90s
flux resume helmrelease icloud-docker-$INSTANCE -n backup   # re-enables reconcile; does NOT scale up
kubectl -n backup scale deploy icloud-docker-$INSTANCE --replicas=1   # explicit: this is what brings the app back
kubectl -n backup rollout status deploy/icloud-docker-$INSTANCE --timeout=120s
kubectl -n backup get deploy icloud-docker-$INSTANCE -o jsonpath='{.spec.replicas}{"\n"}'   # must print 1
```

**Why the explicit scale:** `flux resume` does not undo the Step 1
`kubectl scale --replicas=0`. helm-controller (v1.6.3 live, verified 2026-10-03)
treats a release whose chart + values are unchanged as in-sync and performs no
upgrade, and these HelmReleases have no `spec.driftDetection`, so the manual
`replicas: 0` on the Deployment is not detected or corrected. Without the scale
step the instance silently stays at 0 replicas until the next git change to the
HelmRelease forces an upgrade (`ICloudBackupDeploymentUnavailable` fires after
30m). The scale is a restore-to-declared-state (the chart renders
`replicas: 1`), not drift. If `spec.driftDetection` is ever enabled on these
HRs (plan `helm-drift-detection`), resume alone would correct it — keep the
explicit scale anyway; it is idempotent.

### Step 6 — Clear the accepted-risk (if one was opened)

If the outage was parked under an AR (e.g. AR-044), disable it after recovery:

```bash
python3 runbooks/policy-cli.py risk disable AR-NNN --reason 'recovered <date>'  # see docs/sops/policy-cli.md
```

---

## 5) Examples

### Example A: routine expiry, quota healthy

1, 3, 4, 5 above in one sitting — the push arrives on the first attempt, no wait.

### Example B: quota exhausted by a retry storm (the 2026-06-13 case)

`icloudpy` reports `requires_2fa: True` but **no push anywhere**. Stop the loop
(step 1), park under an AR with a revisit date, wait for the quota to reset
(step 2), then complete steps 3-6. Confirm the throttle cleared by checking that
`me.com` pushes to the iPhone again before retrying.

---

## 6) Verification Tests

### Test 1: auth state is clean

```bash
kubectl -n backup exec -i icloud-reauth-$INSTANCE -c app -- python3 - <<'PY'
import os
from icloudpy import ICloudPyService
api = ICloudPyService(os.environ["SECRET_ICLOUD_USERNAME"], os.environ["SECRET_ICLOUD_PASSWORD"], cookie_directory="/config/session_data")
print("requires_2fa:", api.requires_2fa, "is_trusted_session:", api.is_trusted_session)
PY
```

Expected:
- `requires_2fa: False is_trusted_session: True`

If failed:
- Quota likely still throttled (2SA fallback) — wait and retry per step 2.

### Test 2: sync recovers after restart

```bash
NEW=$(kubectl -n backup get pod -l app.kubernetes.io/name=icloud-docker-$INSTANCE -o name | head -1)
kubectl -n backup logs $NEW --tail=30 | grep -iE "syncing|incorrect|530|421|2fa"
```

Expected:
- `Syncing ...` lines, **no** `421` / `2FA is required` / `INCORRECT_PCS_KEY`.

If failed:
- Re-auth didn't persist; re-run from step 3.

---

## 7) Troubleshooting

| Symptom | Likely Cause | First Fix |
|---------|--------------|-----------|
| CLI prints `Two-step authentication required. Please enter validation code` | bundled `icloud` CLI takes the dead 2SA branch | Use `reauth2fa.py` (drives 2FA directly), not the `icloud` CLI |
| No push on iPhone **or** Mac, `requires_2fa: True` | Apple 2FA send-quota exhausted by the retry loop | Stop the loop (step 1), wait for reset (step 2), retry once |
| `PermissionError: ... /config/session_data/...session` | re-auth pod ran as `abc` uid 911; CIFS owns files as 1000 | Run the pod as `runAsUser: 1000` (manifest in §3), not root + su-exec |
| App pod stuck `ContainerCreating`, volume in use | `icloud-reauth-$INSTANCE` still holds the RWO PVC | Delete `icloud-reauth-$INSTANCE` before scaling the app up |
| `Authentication required for Account. (421)` loop | session expired | Full SOP from step 1 |
| `Failed to initiate srp authentication ... Service Temporarily Unavailable (503)` on every retry, and NO `2FA is required` line | NOT an expired trust: since ~2026-12-11 Apple 503s `signin/init` unless `X-Apple-Frame-Id` is sent, and icloudpy 0.12.0 omits it (mandarons/icloudpy#235). A new MFA does not help, and this SOP's re-auth script hits the same 503 unless it loads the patch | Fixed by the `X-Apple-Frame-Id` block in `icloud-docker-<inst>-timeout-patch` `sitecustomize.py` (2026-12-20). Confirm the startup line `X-Apple-Frame-Id patch active`; for a re-auth pod, mount the same ConfigMap's `sitecustomize.py` the way the app Deployment does. Drop the patch once the pinned image's icloudpy sends the header |
| 421 on `validate` then `409 ... signin/init` **right after a successful re-auth**; CloudKit `no auth method found` | `termsUpdateNeeded: true`: Apple won't issue `X-APPLE-WEBAUTH-TOKEN` until updated iCloud terms are accepted | Step 4b probe; owner accepts the terms at icloud.com; do NOT patch icloudpy |
| `WARNING ... drive > remove_obsolete remove_obsolete is not found` (or `photos > remove_obsolete ...`) at startup although the config sets `remove_obsolete: false` | Cosmetic upstream log: 2.x `config_parser.get_{drive,photos}_remove_obsolete` reads exactly `drive.remove_obsolete` / `photos.remove_obsolete` with default False and logs "is not found" for ANY falsy value, including an explicit `false` | None. Deletion only runs when the value is truthy (`sync.py` / `drive_sync_directory.py` / `sync_photos.py`), and a missing key defaults to False. Keep `remove_obsolete: false` explicit |
| After a restart on 2.x the first Drive cycle is long (mu measured ~2 h on 2026-10-03 vs ~31 min on the old build) with long silent stretches; Photos does not run until Drive finishes | Drive walks the tree folder-by-folder (collect + download per directory; existence checks are debug-level only), and on the first 2.x cycle it re-downloaded and unpacked the package bundles the old build could not unpack (~1 GB for mu) | Wait. Judge progress by pod network counters (`grep eth0 /proc/net/dev` inside the app container), not log lines; `ICloudBackupSyncStalled` (6 h) is the real alarm |
| Both pods freeze mid-cycle right after `Syncing All Photos` (`Running 1/1`, 0 restarts, zero new log lines, `ESTABLISHED` TCP socket to Apple `:443` with 0 queues) | Upstream `icloudpy` omits `timeout=` on CloudKit album-enumeration `POST`s (`icloudpy/services/photos.py:43,:328`) and `ICloudPySession.request()`, so a half-open TCP socket hangs `requests` forever | Rollout restart the deployment to unblock; durable mitigation is `timeout-patch-configmap.yaml` mounted at `/app/sitecustomize.py` (logs `sitecustomize: requests default timeout active` on stderr at startup, sets `(30, 120)` default timeout on `requests.Session.request`, and triggers pod rollover via `configmap.reloader.stakater.com/reload` — run `rollout restart` manually if editing while Reloader is unavailable) |

---

## 8) Diagnose Examples

### Diagnose Example 1: is it 2FA or genuine 2SA?

```bash
kubectl -n backup exec -i icloud-reauth-$INSTANCE -c app -- python3 - <<'PY'
import os
from icloudpy import ICloudPyService
api = ICloudPyService(os.environ["SECRET_ICLOUD_USERNAME"], os.environ["SECRET_ICLOUD_PASSWORD"], cookie_directory="/tmp/diag")
print("requires_2fa:", api.requires_2fa, "requires_2sa:", api.requires_2sa,
      "hsaVersion:", api.data.get("dsInfo", {}).get("hsaVersion"),
      "num_trusted_devices:", len(api.trusted_devices or []))
PY
```

Expected:
- `requires_2fa: True ... hsaVersion: 2 num_trusted_devices: 0` → modern 2FA; the
  push path is correct and a missing push means quota throttle, not 2SA.

If unclear:
- `hsaVersion: 1` with devices listed → genuinely legacy 2SA (different account);
  the SMS-to-device flow would apply instead.

### Diagnose Example 2: confirm the quota throttle cleared

```bash
# Operator-side: log into https://www.icloud.com and confirm the iPhone push appears.
# If me.com no longer pushes either, the quota is still exhausted -> wait longer.
```

---

## 9) Health Check

### Primary trigger — the sync-health alerts

**Run this SOP when `ICloudBackupAuthRequired` fires, or when
`ICloudBackupSyncStalled` (warning, >6h) / `ICloudBackupSyncStalledCritical`
(critical, >24h) fires and the triage below points at the session.** The
alert's `account` label names the Apple ID: set `INSTANCE` to it and fix only
that instance — the two are independent. **iCloud Drive** alerts
(`ICloudDriveSyncStalled{,Critical}`, `ICloudDrivePersistentDownloadFailures`,
group `icloud-backup.drive`) are covered in the Drive subsection below; if the
photo alerts fire for the same account too, treat it as the photo case (one
process serves both).

The rules live in
`kubernetes/apps/monitoring/kube-prometheus-stack/app/icloud-backup-alerts.yaml`
(group `icloud-backup.sync`) and read `CronJob/icloud-sync-probe`
(`kubernetes/apps/backup/icloud-backup-freshness/app/sync-probe-*.yaml`, every
10 min). The probe reads each instance's pod log through the Kubernetes API
(Role: `pods` get/list + `pods/log` get in `backup`, nothing else) and pushes
per-account gauges to Pushgateway (group `job=icloud-sync-probe/account=<a>`):

| Gauge | Meaning | Alert |
|---|---|---|
| `icloud_sync_last_success_timestamp_seconds` | newest `Photos synced` line | `ICloudBackupSyncStalled` 6h warning / `…Critical` 24h |
| `icloud_auth_required` | 1 if an auth error (`2FA is required`, `(421)`, `INCORRECT_PCS_KEY`, keyring password) is newer than the newest success | `ICloudBackupAuthRequired` (warning, 10m) |
| `icloud_sync_items_failed` + `icloud_sync_failing_item_since_timestamp_seconds` | failed downloads in the newest completed cycle, and how long a still-failing item has failed on every cycle | `ICloudBackupPersistentDownloadFailures` (info, 24h) |
| `icloud_sync_probe_last_success_timestamp_seconds` | the probe observed this account | `ICloudBackupSyncProbeStale` (1h) |

Plus `ICloudBackupDeploymentUnavailable` (kube-state-metrics, 0 available
replicas for 30m: scaled to 0 / Pending / crash-looping), the per-account
absence guards `ICloudBackupSyncMetricMissing{,Andrea}` and
`ICloudBackupSyncProbeJobFailed`.

**Why this is not blind to the silent wedge (F-21d7e2ec).** The 2026-09-20
lesson below still holds — a wedged process writes *no* log lines, so a count
of error lines proves nothing. This detector does the opposite: it keys on the
ABSENCE of the success line. A wedged process writes no `Photos synced`, so its
last-success timestamp keeps ageing. The probe never invents a success; when it
finds none it pushes nothing for that gauge, and Pushgateway's previous value
keeps ageing (and if Pushgateway lost it, the absence guard fires).

```bash
export PATH="$HOME/.local/share/mise/shims:$PATH"
kubectl -n backup get deploy icloud-docker-$INSTANCE -o jsonpath='replicas={.spec.replicas} available={.status.availableReplicas}{"\n"}'

# Exactly what the sync alerts read, per account.
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null &
for Q in 'time() - max by (account) (icloud_sync_last_success_timestamp_seconds)' \
         'max by (account) (icloud_auth_required)' \
         'max by (account) (icloud_sync_items_failed)'; do
  echo "== $Q"
  curl -s http://localhost:9090/api/v1/query --data-urlencode "query=$Q" \
    | python3 -c 'import sys, json
for r in json.load(sys.stdin)["data"]["result"]:
    print(" ", r["metric"]["account"], r["value"][1])'
done

# The probe's own reasoning, per account (latest run).
kubectl -n backup logs job/$(kubectl -n backup get jobs -o name | grep icloud-sync-probe | sort | tail -1 | cut -d/ -f2)
```

Expected:
- `replicas=1 available=1`.
- Last-success age well under `21600` s (6 h); healthy instances complete a
  photo cycle every 20–40 min.
- `icloud_auth_required` is `0` for both accounts.
- `icloud_sync_items_failed` is usually `0`. A small constant non-zero (e.g. one
  asset answering `Service Unavailable (503)` every cycle) is Apple refusing
  that asset, not a broken sync — `Photos synced` is still logged, and only the
  info-level `ICloudBackupPersistentDownloadFailures` fires after 24h.

Reading the alerts:
- **`ICloudBackupAuthRequired`** → session expired: this SOP from **Step 1**
  (stop the retry loop first), and do not skip **Step 4b** (prove data access;
  a 421 right after a good re-auth means pending iCloud terms).
- **`ICloudBackupSyncStalled` without `AuthRequired`, pod `Running`** → the
  silent wedge (case 1). `kubectl -n backup rollout restart
  deploy/icloud-docker-$INSTANCE` unblocks it if the session is valid; confirm
  recovery by the last-success age dropping, not by the pod being Running.
- **`ICloudBackupDeploymentUnavailable`** → scaled to 0 (possibly a re-auth in
  progress — silence it until Step 5) or crash-looping (read `--previous` logs;
  a `THROTTLED` exception is Apple rate-limiting and self-recovers).
- During a deliberate re-auth, `SyncStalled`, `AuthRequired` and
  `DeploymentUnavailable` all fire by design: silence them for the SOP's
  duration rather than editing the rules.

### iCloud Drive — the drive-sync alerts (since 2026-10-03)

The same probe run reads the **Drive** phase of each instance's log (group
`icloud-backup.drive` in the same rules file). Both accounts have a `drive:`
section (`sync_interval: 3600`, `remove_obsolete: false`) as of 2026-10-03.

| Gauge | Meaning | Alert |
|---|---|---|
| `icloud_drive_sync_last_success_timestamp_seconds` | newest `Drive synced` line | `ICloudDriveSyncStalled` 12h warning / `…Critical` 24h |
| `icloud_drive_items_failed` | failed downloads in the newest completed drive cycle (sum of its `Parallel downloads completed: S successful, F failed` lines) | — |
| `icloud_drive_failing_item_since_timestamp_seconds` | how long an item still failing has failed on every drive cycle | `ICloudDrivePersistentDownloadFailures` (info, 24h) |

Plus per-account absence guards `ICloudDriveSyncMetricMissing{,Andrea}`. If
Drive is ever disabled for an account, remove that account's guard in the
same commit, or it fires forever.

**Why 12h and not "3 missed hourly cycles".** icloud-docker runs Drive and
Photos in one serial loop, and its scheduler only counts *sleep* time against
the drive countdown (time spent syncing photos is never subtracted). With
`drive 3600 / photos 500` that yields a `Drive synced` every **~5–8 h**
(measured 2026-09-27..10-03: mu 4.8–8.1 h, andrea ~5 h; one mu drive cycle can
itself take ~2 h). A 3 h threshold would fire permanently. 12 h is 1.5× the
longest healthy gap. The scheduler is unchanged upstream, so a version bump
does not change this.

`Drive synced` closes a cycle **even when every download in it failed** —
exactly like `Photos synced` — which is why failures are a separate signal.
Known persistent failure classes (2026-10-03, account mu, 10 items per cycle):
Apple package formats (Numbers/Pages/Keynote/GarageBand bundles) that the
running image cannot unpack (`Unhandled file type - cannot unpack the package
application/octet-stream`, or an `[Errno 2]` on the `.zip` rename), and one
item Apple answers with `Unknown reason`. Upstream fixed the package handling
in icloud-docker v2.1.0 (2026-10-01, PRs #526/#461/#473/#550); our pinned
`main` digest predates it, and v2.x is a major bump that needs a plan.

**Listing the failing items (operator terminal only — the names are personal
documents: never paste them into findings, commits, alerts or chat).**

```bash
export PATH="$HOME/.local/share/mise/shims:$PATH"
# Explicitly named failures (Errno / Unknown reason):
kubectl -n backup logs deploy/icloud-docker-$INSTANCE -c app --since=12h \
  | grep 'drive_file_download.py' | grep 'Failed to download' | sort | uniq -c
# Package errors name no file: the items are the `Downloading ...` lines of the
# batch that ends in `0 successful, N failed`.
kubectl -n backup logs deploy/icloud-docker-$INSTANCE -c app --since=12h \
  | grep -E 'Starting parallel downloads|drive_file_download.py :: [0-9]+ :: Downloading|Parallel downloads completed'
# What the probe pushed (counts only):
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null &
for Q in 'time() - max by (account) (icloud_drive_sync_last_success_timestamp_seconds)' \
         'max by (account) (icloud_drive_items_failed)' \
         'time() - max by (account) (icloud_drive_failing_item_since_timestamp_seconds)'; do
  echo "== $Q"
  curl -s http://localhost:9090/api/v1/query --data-urlencode "query=$Q" \
    | python3 -c 'import sys, json
for r in json.load(sys.stdin)["data"]["result"]:
    print(" ", r["metric"]["account"], r["value"][1])'
done
```

Expected: drive last-success age under `43200` s (12 h); `icloud_drive_items_failed`
`0` for a clean library. The parser and rules are pinned by
`runbooks/tests/test-icloud-drive-probe.py` (synthetic logs + negative controls
+ `promtool test rules`).

### Known-unfixable baseline (since 2026-10-19) — why the persistent-failure alerts stay quiet

`ICloudBackupPersistentDownloadFailures` / `ICloudDrivePersistentDownloadFailures`
fire on **unexplained** failing items only (`icloud_*_items_unexplained`). Items
verified permanently unfixable from our side (Apple answers 5xx or `Unknown
reason` for one asset, or an Apple package type icloud-docker cannot unpack) are
listed by **fingerprint** in `known_failures.json` inside ConfigMap
`icloud-sync-probe` and are reported as `icloud_*_items_known_failed`, not fired.
`icloud_*_items_failed` stays the honest total, so nothing is hidden.

- Fingerprint = first 12 hex of sha256 of the path the app logs (`fp()` in the
  probe). Never put a file name in git. Get the fingerprints of what is failing
  now by running `analyse`/`analyse_drive` from the ConfigMap over
  `kubectl logs --timestamps --since=48h` and printing `fp(path)` only.
- **Add an entry only** after confirming the item failed on every cycle for
  >= 48h and is Apple-side. A new or rotating item is never baselined.
- **Remove an entry** when the item is fixed at the source (delete a stray
  `node_modules` tree from iCloud Drive, re-download/keep a package on the
  device, re-upload the broken photo). Stale entries are harmless but hide that
  item if it ever breaks again.
- The detector still fails loudly: a missing/unreadable baseline file means an
  EMPTY baseline (everything alerts); the sync-stalled, freshness and
  newest-file-on-NAS alerts are unchanged and are what prove the backup works.
- Pinned by `runbooks/tests/test-icloud-drive-probe.py` (known / empty /
  wrong-hash / new-beside-known controls + promtool).

### Backstop — the file-recency alert (`ICloudBackupPhotosStale`, 14 days)

`CronJob/icloud-backup-freshness` still walks the backup share hourly and
publishes the newest photo file's mtime
(`icloud_backup_newest_file_timestamp_seconds{account}`). **That mtime is the
photo's CAPTURE date**, so it measures when the user last took a photo, not
when the backup last worked. Until 2026-09-28 it was the primary trigger at
24h/72h, and it paged for `mu` after two quiet days while the pod was syncing
every 20–40 min — a false positive by construction. It is now a 14-day warning
backstop for the one case the sync probe cannot see: the app logging
`Photos synced` while writing nothing to the share. If it fires while the sync
alerts are quiet, check the phone first (no photos taken?), then the data PVC
mount and destination path of `icloud-docker-$INSTANCE`.

### Secondary — recent auth/session log errors (corroborating only)

```bash
export PATH="$HOME/.local/share/mise/shims:$PATH"
POD=$(kubectl -n backup get pod -l app.kubernetes.io/name=icloud-docker-$INSTANCE -o name | head -1)
kubectl -n backup logs $POD --tail=50 | grep -ciE "421|2fa is required"
```

> **A zero here is NOT evidence of health.** This count tells you *which*
> failure you have, never *whether* you have one. A wedged process writes no
> log lines at all, so the count reads `0` while nothing whatsoever is being
> backed up — which is precisely what it did for the entire 14-day 2026-09-06
> outage (F-21d7e2ec), with both pods `Running 1/1` at 0 restarts. Only the
> ABSENCE of `Photos synced` (the sync-health alerts above) asserts health.

The daily sweep's `health` findings `icloud-docker-$INSTANCE auth/session errors
(re-auth needed): N` and `icloud-docker-$INSTANCE recent log errors: N` come from
this same log scrape and inherit the same blind spot: corroborating detail, not
the trigger.

---

## 10) Security Check

```bash
# No Apple ID / password should ever land in the repo
rg -n "@me\.com|SECRET_ICLOUD_PASSWORD\s*[:=]" docs/ runbooks/ kubernetes/ \
  --glob '!**/*.sops.yaml' || echo "clean"
```

Expected:
- `clean` — Apple ID and password live only in the SOPS secret; the re-auth pod
  reads them from env, and this SOP hardcodes neither.
- The `icloud-reauth-$INSTANCE` pod is ephemeral and must be deleted after use (§5/step 5).

---

## 11) Rollback Plan

Re-auth is non-destructive (it only writes session cookies). If a run leaves the
session worse off, wipe and retry:

```bash
export PATH="$HOME/.local/share/mise/shims:$PATH"
# (loop already stopped) clear stale cookies, keep lost+found
kubectl -n backup exec icloud-reauth-$INSTANCE -c app -- sh -c 'rm -f /config/session_data/*.session /config/session_data/[!l]*'
# then re-run step 4
```

To abandon and restore the prior (broken-but-running) state:

```bash
kubectl -n backup delete pod icloud-reauth-$INSTANCE --ignore-not-found
kubectl -n backup wait --for=delete pod/icloud-reauth-$INSTANCE --timeout=90s
flux resume helmrelease icloud-docker-$INSTANCE -n backup
kubectl -n backup scale deploy icloud-docker-$INSTANCE --replicas=1   # resume alone leaves it at 0 (see Step 5)
kubectl -n backup rollout status deploy/icloud-docker-$INSTANCE --timeout=120s
```

---

## 12) References

- `runbooks/icloud-cookie-rotation.md` (older quick-rotation note; superseded by
  this SOP for 2FA accounts)
- `kubernetes/apps/backup/icloud-docker-{mu,andrea}/app/` (manifests + SOPS secret)
- `kubernetes/apps/monitoring/kube-prometheus-stack/app/icloud-backup-alerts.yaml`
  (the sync-health alerts that trigger this SOP, plus the 14-day file-recency
  backstop — §9)
- `kubernetes/apps/backup/icloud-backup-freshness/app/sync-probe-*.yaml`
  (`CronJob/icloud-sync-probe`, the log-reading probe feeding the sync alerts)
  and `app/cronjob.yaml` (the share-walking file-recency probe)
- `runbooks/controls.yaml` (control ledger rows `icloud-sync-probe` and
  `icloud-backup-freshness`)
- `kubernetes/apps/backup/TODO.md` (what else of an Apple account is backed up)
- `docs/sops/policy-cli.md` (AR lifecycle — park/disable accepted risks)
- `docs/sops/cifs-mount-options.md` (CIFS ownership/`uid=1000` context)

---

## Version History

- `2026.11.23`: Documented the timeout-less `icloudpy` CloudKit album-enumeration `POST` wedge (both pods hung simultaneously on half-open `:443` sockets on 2026-11-20) and added the `/app/sitecustomize.py` ConfigMap default-timeout mitigation (`timeout-patch-configmap.yaml`).

- `2026.10.19`: Known-unfixable baseline for the persistent-download-failure alerts (fingerprints in ConfigMap `icloud-sync-probe`); alerts now key on `icloud_*_items_unexplained`.

- `2026.06.13`: Initial SOP. Documents the modern-2FA re-auth flow that bypasses
  the broken `icloud` 2SA CLI, the quota-exhaustion mitigation (stop loop +
  suspend Flux before re-auth), the uid-1000 RWO re-auth pod, and the AR-044
  revisit procedure (2026-06-18).

- `2026.08.08`: Parameterized for N instances via `$INSTANCE` — a second
  deployment (`icloud-docker-andrea`) now exists alongside `icloud-docker-mu`.
  Pod/secret/PVC/config names are instance-scoped, the re-auth pod manifest
  heredoc is unquoted so `$INSTANCE` expands, and the 2FA quota is documented as
  per-Apple-ID (so instances are independent). Corrected two stale rows in the
  Overview table: `Auth library` was `icloudpy 0.8.0` (the pinned digest ships
  0.9.0) and the session PVC was described as CIFS (it is Longhorn).  Added the non-interactive
  (agent-driven) variant: one process polling a code file, because splitting
  push and validate across two exec calls re-signs in and invalidates the
  pushed code. Pinned the ephemeral re-auth pod to the same image digest as the
  HelmRelease — it previously said `:latest`, which ships icloudpy 0.8.0 and
  would abort on the script's own version guard.

- `2026.09.20`: **Replaced the Health Check trigger, which could not fire.** §9
  named the sweep finding `icloud-docker-$INSTANCE recent log errors: N` as the
  signal to run this SOP, measured with a `grep -ciE "421|2fa is required"` over
  recent logs. That count read ZERO for all 14 days of the 2026-09-06 outage
  (F-21d7e2ec), because a wedged process emits no log lines — so the documented
  trigger was unfireable and an operator following it would have concluded
  "0 errors = healthy". The primary trigger is now the external freshness alert
  (`ICloudBackupPhotosStale` / `ICloudBackupPhotosStaleCritical`, commissioned
  2026-09-20), with the log grep demoted to a corroborating check that
  distinguishes a session expiry from a silent wedge, carrying an explicit
  warning that a zero count proves nothing. Added the alert rules, the probe and
  the control-ledger row to §12 so the reference points both ways.

- `2026.09.25`: **Added Step 4b: prove data access before resuming.** A clean
  mu re-auth (`requires_2fa=False`, trusted) was followed by an app that died
  on every start with 421 on `validate` and 409 on `signin/init`. The
  `accountLogin` response carried `termsUpdateNeeded: true`, and Apple withholds
  `X-APPLE-WEBAUTH-TOKEN` / `DS-WEB-SESSION-TOKEN` until the updated iCloud terms
  are accepted. Accepting them at icloud.com fixed it with the stock image; an
  icloudpy runtime patch drafted for the 409 turned out to be unnecessary.
  Added the token-only probe (no password sign-in, no 2FA) and a Troubleshooting
  row.

- `2026.09.28`: **Replaced the primary trigger again — it was a false
  positive by construction.** `ICloudBackupPhotosStale` read the newest photo
  file's mtime, which icloud-docker sets to the photo's CAPTURE date, so it
  paged for `mu` at 2d 0h while the pod logged `Photos synced` every 20–40 min
  (the operator had simply taken no photos). Fixed at the audit logic rather
  than by raising the threshold: new `CronJob/icloud-sync-probe` reads the app's
  own `Photos synced` / auth-error / `Failed to download` lines via the
  Kubernetes API, feeding `ICloudBackupSyncStalled` (6h/24h),
  `ICloudBackupAuthRequired`, `ICloudBackupPersistentDownloadFailures`,
  `ICloudBackupDeploymentUnavailable` and their absence/probe guards. The
  file-recency rule is kept as a 14-day backstop; `ICloudBackupPhotosStaleCritical`
  was removed. §9 rewritten; the silent-wedge lesson of 2026.09.20 is preserved
  (the new detector keys on the ABSENCE of the success line, not on error lines).

- `2026.10.03`: **Extended §9 to iCloud Drive.** Nothing alerted on Drive: on
  2026-10-03 account mu had 10 Drive items failing on every cycle (Apple
  package bundles the running image cannot unpack, plus one `Unknown reason`
  item) while `Drive synced` kept being logged. `CronJob/icloud-sync-probe` now
  also pushes `icloud_drive_sync_last_success_timestamp_seconds`,
  `icloud_drive_items_failed` and `icloud_drive_failing_item_since_timestamp_seconds`
  (counts only, no file names), with `ICloudDriveSyncStalled` (12h/24h, sized
  from the measured 5-8h drive cadence, not the 3600s config),
  `ICloudDrivePersistentDownloadFailures` (info) and per-account absence
  guards. Added the operator-only listing recipe.

- `2026.10.03 (b)`: Both instances moved from the `main@91486ec1` build to
  release 2.1.0 (digest `c57e8248…`, icloudpy 0.10.0); the re-auth pod image
  follows it. Added two §7 rows: the cosmetic `remove_obsolete is not found`
  warning and the long first Drive cycle after a restart on 2.x.
