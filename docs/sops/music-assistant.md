# SOP: Music Assistant -- YouTube Music (PO-token sidecar)

> Description: How YouTube Music is enabled in Music Assistant (MA) on the
> cluster: the bgutil PO-token sidecar, how the owner adds the provider in the
> MA UI, and how to recover when the login cookie expires.
> **Status: sidecar RE-ENABLED 2026-12-06 evening.** See section 0.
> Version: `2026.12.28`
> Last Updated: `2026-12-28`
> Owner: `platform-sre`

---

## 0) Current status: re-enabled

History on 2026-12-06:

- `8f296dddd`: sidecar added.
- `851cbad19`: removed the same afternoon, unused. MA's `ytmusic` provider
  needs **YouTube Music Premium**, and the account then had only **YouTube
  Premium Lite**, which does not include it.
- Evening: re-enabled by reverting `851cbad19`. The account now has
  **YouTube Premium** (includes YouTube Music Premium; YouTube Premium Lite is
  not enough).

Pin re-checked at re-enable: `bgutil-ytdlp-pot-provider` 2.0.2 is still the
newest release (GitHub, PyPI, Docker Hub `2.0.2-node` digest unchanged). MA
2.10.15 installs the plugin **unpinned** (`PACKAGES_TO_INSTALL =
("yt-dlp[default]", "bgutil-ytdlp-pot-provider")`), so it gets the latest PyPI
version, currently 2.0.2. That matches the server, so no image bump was needed.
Because the plugin is unpinned, a new bgutil major on PyPI can drift ahead of
the sidecar. Check with Example A after MA reinstalls the plugin and bump the
image per 4.3.

The `data` and `cache` volumes stay on `advancedMounts` (`app` + `alexa-skill`
only), so `po-token` never sees MA's config or the login cookie.

**Next step (owner only):** add the provider and cookie in the MA UI (4.1).
Agents do not add the provider or handle cookies.

**If it has to be removed again:** `git revert` the re-enable commit (see 8).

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

### 4.4 Never delete the built-in Alexa provider

Since 2.11.2 upstream marks the built-in `alexa` provider as deprecated. A configured
instance keeps working, but once deleted it **cannot be added again**. For a renewed
Amazon login use **Reconfigure**, never delete and add. Read the notes of every later
release for its removal before bumping.

The successor is **Alexa Devices** (`alexa_devices`) from the community catalog. It uses
the same skill sidecar (`http://localhost:5000`). Set it up and test it before deleting
the old provider, and check that the Echo `media_player` entities in Home Assistant keep
their names. The operator does this step, because it needs the Amazon login.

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

`git revert <sha> && git push` of the sidecar commit. The MA pod restarts once;
the ytmusic provider (if configured) then fails setup until the sidecar is
back. The owner's provider config is kept in MA and works again when restored.

---

## 9) References

- Upstream: `github.com/Brainicism/bgutil-ytdlp-pot-provider` (README: Docker
  loopback warning, `--host` option)
- MA provider: `music_assistant/providers/ytmusic/__init__.py`
  (`DEFAULT_PO_TOKEN_SERVER_URL`, `_verify_po_token_url`)
- `docs/applications.md` (music-assistant-server row)
