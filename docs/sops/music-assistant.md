# SOP: Music Assistant -- YouTube Music (PO-token sidecar)

> Description: How YouTube Music would be enabled in Music Assistant (MA) on
> the cluster: the bgutil PO-token sidecar, how the owner adds the provider in
> the MA UI, and how to recover when the login cookie expires.
> **Status: sidecar REMOVED 2026-12-06 (not in use).** See section 0.
> Version: `2026.12.06.2`
> Last Updated: `2026-12-06`
> Owner: `platform-sre`

---

## 0) Current status: removed -- and how to re-add it

The `po-token` sidecar was added on 2026-12-06 (commit `8f296dddd`) and removed
the same day, unused. The owner never completed the ytmusic provider setup in
the MA UI, and no YouTube Music provider exists in MA.

**Why:** MA's `ytmusic` provider requires a **YouTube Music Premium**
subscription. **YouTube Premium Lite is NOT enough**: Lite removes ads on
YouTube video but does not include YouTube Music Premium, so the provider
cannot be used with it. Without the provider the sidecar serves nothing.

**Kept from the original commit:** the `data` and `cache` volumes stay on
`advancedMounts` (only `app` + `alexa-skill`) instead of `globalMounts`. Any
future sidecar must opt in to MA's config volume explicitly.

**To re-add later** (only once the account has YouTube Music Premium):

1. `git revert <removal commit>` (the commit titled
   `revert(music-assistant): remove unused YouTube Music PO-token sidecar`)
   and push. This restores the `po-token` container, its `/tmp` emptyDir and
   the `docs/applications.md` row exactly as in `8f296dddd`.
2. Before pushing, re-check the image: bump `tag: <version>@sha256:<digest>`
   to a current bgutil release on the same major as the plugin MA installs
   (4.3). Keep `args: ["--host", "127.0.0.1", ...]` -- the pod is hostNetwork.
3. The rollout restarts the MA pod once (brief audio drop on all players);
   get the owner's OK for the restart.
4. Then follow 4.1 (owner adds the provider) and section 6 below.

Sections 1-9 describe the sidecar as it was deployed and are kept as the
re-add reference. They do NOT describe the live cluster while status above
says removed.

---

## 1) Description

MA's `ytmusic` provider (beta) can only stream if a BotGuard **PO-token
server** answers. On HA OS this is the "YT Music PO Token Generator" add-on; on
this cluster it is a sidecar container (`po-token`) in the MA pod.

- Scope: `home-automation/music-assistant-server` (pod, HelmRelease)
- Prerequisites: repo + mise toolchain, MA admin UI access, a YouTube Music
  account the owner is willing to log in with
- Out of scope: the YouTube account itself, the login cookie (owner-only, never
  in git), other MA providers, the Alexa skill sidecar

---

## 2) Overview

| Setting | Value |
|---------|-------|
| Namespace | `home-automation` |
| Source of truth | `kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml` (container `po-token`) |
| Image | `brainicism/bgutil-ytdlp-pot-provider` (Node flavour), pinned `<version>@sha256:<index digest>` |
| Listen address | `127.0.0.1:4416` only (IPv4 loopback) |
| MA setting | "PO token server URL" -- leave at the default `http://127.0.0.1:4416` |
| Client side | MA pip-installs `yt-dlp` + `bgutil-ytdlp-pot-provider` (HTTP mode, `youtubepot-bgutilhttp`) into its venv on provider setup |
| Credentials | owner enters username + login cookie in the MA UI; stored in MA's config on the `music-assistant-config` PVC, never in git |

### Why a sidecar, and why loopback only

MA's provider defaults to `http://127.0.0.1:4416` and pings `<url>/ping` at
setup. A sidecar shares the pod network namespace, so the default works with no
MA configuration.

The MA pod is **`hostNetwork: true`**, so the pod network namespace *is* the
node's. The upstream image defaults to `--host 0.0.0.0`, which here would
publish an unauthenticated token server on the node's LAN IP (upstream warns of
resource abuse and possible RCE). The HelmRelease therefore overrides
`args: ["--host", "127.0.0.1", "--port", "4416"]`. Consequences that are
deliberate, not bugs:

- No `containerPort` is declared (on a hostNetwork pod it becomes a hostPort).
- The liveness probe is an `exec` running `node -e fetch(.../ping)`, not
  `httpGet`: kubelet's httpGet would target the node IP, where nothing listens.
- `data` (MA config, which holds the YouTube cookie) and `cache` are mounted
  via `advancedMounts` into `app` and `alexa-skill` only, never into
  `po-token`. `po-token` gets only its own `/tmp` emptyDir; it runs as uid 1000,
  non-root, read-only root FS, all capabilities dropped.

---

## 3) Blueprints

- Source of truth file(s): `kubernetes/apps/home-automation/music-assistant-server/app/helmrelease.yaml`
- Related manifests/templates: none (no Service port, no route -- loopback only)
- Required IDs/constants: port `4416`; MA's `DEFAULT_PO_TOKEN_SERVER_URL`

```yaml
po-token:
  image:
    repository: brainicism/bgutil-ytdlp-pot-provider
    tag: <version>@sha256:<index digest>
  args: ["--host", "127.0.0.1", "--port", "4416"]   # NEVER 0.0.0.0 (hostNetwork)
```

---

## 4) Operational Instructions

### 4.1 Owner: add the YouTube Music provider (MA UI)

Done by the owner, never by an agent (credentials).

1. MA UI -> Settings -> Providers -> **Add** -> **YouTube Music**.
2. Enter the **username** and the **login cookie** (copy the `Cookie` request
   header from a logged-in `music.youtube.com` browser session, as MA's
   provider help text describes).
3. Leave **PO token server URL** at `http://127.0.0.1:4416`.
4. Save. On first setup MA installs `yt-dlp` and the bgutil plugin into its
   venv (takes up to a minute), then pings the token server.
5. Test: search a track, play it on one player.

### 4.2 Cookie expired -> reconfigure

YouTube login cookies expire or are invalidated (logout, password change,
Google security checks). Symptom: provider shows an auth error, or searches
work but playback fails. Fix: log into `music.youtube.com` in a browser again,
copy a fresh cookie, MA UI -> Settings -> Providers -> YouTube Music ->
**Reconfigure**, paste it, save. No cluster change needed.

### 4.3 Bumping the sidecar image

Keep the server on the **same major** as the `bgutil-ytdlp-pot-provider`
plugin MA installs (check with the command in 5A). Pin `version@sha256:<index
digest>`. GitOps only; the bump restarts the whole MA pod (brief audio drop on
all players).

---

## 5) Examples

### Example A: is the token server up, and what plugin version does MA use?

```bash
P=$(kubectl -n home-automation get pod -l app.kubernetes.io/name=music-assistant-server -o name | head -1)
# the MA image has no curl -- use its python
kubectl -n home-automation exec "$P" -c app -- /app/venv/bin/python -c \
  "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:4416/ping',timeout=5).read().decode())"
# -> {"server_uptime":...,"version":"<x.y.z>"}
# plugin version MA installed (empty until the owner has added the provider once)
kubectl -n home-automation exec "$P" -c app -- sh -c \
  "/app/venv/bin/uv pip list --python /app/venv/bin/python | grep -i -E 'bgutil|yt.dlp'"
```

### Example B: prove it is NOT exposed on the LAN

```bash
NODE_IP=$(kubectl -n home-automation get "$P" -o jsonpath='{.status.hostIP}')
curl -s -m 3 "http://$NODE_IP:4416/ping" && echo "EXPOSED - fix args" || echo "not reachable from LAN (expected)"
```

---

## 6) Verification Tests

1. `po-token` container Ready, restarts 0: `kubectl -n home-automation get pod -l app.kubernetes.io/name=music-assistant-server`
2. Example A ping returns JSON with a `version`.
3. Example B is NOT reachable from the LAN.
4. After the owner adds the provider: a YouTube Music track plays on a player.

---

## 7) Troubleshooting

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Provider setup fails "PO token server unreachable" | `po-token` not running / crashlooping | `kubectl logs <pod> -c po-token`; check image pin and args |
| Playback fails, search works | expired cookie, or server/plugin major mismatch | 4.2; compare versions with Example A |
| `po-token` OOMKilled | BotGuard VM heavier than expected | raise `po-token` memory limit (512Mi today) |
| `EROFS` errors in `po-token` logs | something writes outside `/tmp` | add an emptyDir for that path; do not drop `readOnlyRootFilesystem` lightly |

---

## 8) Rollback

(Already applied 2026-12-06 -- see section 0.) `git revert <sha> && git push`
of the sidecar commit. The MA pod restarts once;
the ytmusic provider (if configured) then fails setup until the sidecar is
back. The owner's provider config is kept in MA and works again when restored.

---

## 9) References

- Upstream: `github.com/Brainicism/bgutil-ytdlp-pot-provider` (README: Docker
  loopback warning, `--host` option)
- MA provider: `music_assistant/providers/ytmusic/__init__.py`
  (`DEFAULT_PO_TOKEN_SERVER_URL`, `_verify_po_token_url`)
- `docs/applications.md` (music-assistant-server row)
