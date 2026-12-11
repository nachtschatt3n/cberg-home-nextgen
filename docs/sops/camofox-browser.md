# SOP: camofox-browser (shared anti-detect browser for agents)

> Description: How agents use the shared in-cluster camofox-browser (OpenClaw in-cluster, Claude Code on the Mac mini) without stepping on each other, and how to operate it.
> Version: `2026.12.11`
> Last Updated: `2026-12-11`
> Owner: `cluster-ops (server, guard), openclaw-agent (OpenClaw plugin + skills)`

---

## 1) Description

`ai/camofox-browser` runs `ghcr.io/jo-inc/camofox-browser` (Camoufox, an
anti-fingerprint Firefox) as a REST browser server for AI agents. It has two
consumers:

- **OpenClaw**, in-cluster, through the `@askjo/camofox-browser` plugin.
- **Claude Code sessions on the Mac mini**, through the `camofox` MCP server
  (`runbooks/camofox-mcp.py`): the official MCP adapter behind a local guard
  proxy.

The server has ONE shared bearer key and treats `userId` as a string the
caller asserts. It enforces no per-caller identity. It also keys its failure
recovery per userId: 3 failed navigations destroy every tab of that userId.
Every isolation rule therefore lives in the clients. That is why Claude Code
goes through a guard that enforces the rules in code, not in a prompt.

- Scope: `ai/camofox-browser`, `runbooks/camofox-mcp.py`, the OpenClaw camofox plugin config.
- Prerequisites: cluster-admin kubeconfig (repo `kubeconfig`), mise shims (`kubectl`, `node`, `npm`), `/usr/bin/python3`.
- Out of scope: OpenClaw skill content (openclaw-agent owns it). This browser is not a way around CAPTCHAs or bot detection for agents. Logins are done by a human over noVNC; agents never type credentials.

---

## 2) Overview

| Setting | Value |
|---------|-------|
| Image | `ghcr.io/jo-inc/camofox-browser:1.19.0` (1 replica, `Recreate`) |
| API | Service `camofox-browser` :9377 (REST, ClusterIP, no route) |
| noVNC | :6080 via HTTPRoute `camofox.${SECRET_DOMAIN}` on `envoy-internal`, Authentik forward-auth plus VNC password |
| Auth | `CAMOFOX_ACCESS_KEY` bearer on every route except `/health`. `CAMOFOX_API_KEY` gates cookie import only. No `CAMOFOX_ADMIN_KEY`, so `/stop` is disabled |
| Profiles | One per `userId`: `/root/.camofox/profiles/<sha256(userId)[:32]>/storage-state.json` (cookies plus localStorage) on PVC `camofox-browser-data`. Saved only when a session closes; an OOM kill loses unsaved logins |
| Limits (pod env) | `MAX_SESSIONS=5` distinct userIds (6th: 503 `admission_rejected`, no eviction), `MAX_TABS_PER_SESSION=10` per userId, `MAX_CONCURRENT_PER_USER=3`, `TAB_INACTIVITY_MS=300000`, `SESSION_TIMEOUT_MS=600000`, `BROWSER_IDLE_TIMEOUT_MS=300000` |
| Idle reaping | A tab idle 5 min is closed at the next 60 s reaper tick (so within ~6 min). An empty session closes on the following tick |
| Memory | ONE Firefox for everybody. At `BROWSER_RSS_RESTART_THRESHOLD_MB=2600` the server closes EVERY session and restarts the browser. Pod limit 3584Mi |

### Who uses which identity

| Consumer | userId | sessionKey | Enforced by |
|---|---|---|---|
| OpenClaw agents | the OpenClaw `agentId` (`main`, `vita-*`, ...) | the OpenClaw chat key | plugin (client-side; rejects a userId override) |
| Claude Code (Mac), default | `claude-s<pid>-<n>`, one per Claude Code session; profile deleted on exit | `cc-<pid>-<epoch>` | `runbooks/camofox-mcp.py` guard |
| Claude Code (Mac), named profile | `claude-<name>` via `CAMOFOX_USER_ID`; persistent, for sites a human logged into | as above | guard; held by ONE session at a time |

At most **2** Claude Code sessions on the Mac browse at the same time (OS
file locks in `~/.local/state/camofox-mcp/`, shared by every guard). With 5
server slots, the family agents always keep at least 3. A slot is taken by
the first new tab. It is released when the session's last tab closes, after
7 idle minutes, or on exit; a lock dies with its process, so it cannot leak.

### How agents step on each other, and what prevents it

| Hazard | Server mechanism | Guard rule (Claude Code) |
|---|---|---|
| Acting as another agent | `userId` is unauthenticated | userId pinned per session, always `claude-*`. OpenClaw ids are unreachable |
| Wiping or reading another profile | `DELETE /sessions/*`, `storage_state`, cookie and localStorage import | all `/sessions/*`, `/pressure/*`, `/start`, `/stop`, tab-group delete and legacy routes blocked |
| One session's failures killing another's tabs | 3 failed navigations destroy the whole userId | every session has its own userId |
| Browser restart for everyone | one Firefox, 2600 MB threshold | max 2 tabs per session, re-counted after EVERY action (surplus popups are closed). No new tab while pod memory is at or above 2200 MB |
| Slots exhausted | 5 userIds, no eviction | at most 2 browsing Mac sessions. Session and profile closed on exit |
| A click or submit sent twice | a dropped connection hides whether it ran | the guard never repeats a POST that may have run (`502 upstream_dropped`); only GETs and never-sent requests are retried |
| Stale element refs | any snapshot rebuilds `eN` refs on that tab | agent rule: snapshot right before click or type |

---

## 3) Blueprints

N/A. No Authentik blueprint is involved beyond the existing forward-auth
outpost for noVNC (`kubernetes/apps/kube-system/authentik/app/`).

---

## 4) Operational Instructions

### 4.1 Claude Code: one-time setup on the Mac mini

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
/usr/bin/python3 runbooks/camofox-mcp.py install   # npm ci of the pinned adapter into ~/.local/share/camofox-mcp
/usr/bin/python3 runbooks/camofox-mcp.py check     # forward + key + /health + Mac slots; never prints the key
claude mcp add --scope user camofox -- /usr/bin/python3 \
    /Volumes/MacOffload/code/cberg-home-nextgen/runbooks/camofox-mcp.py serve
```

New Claude Code sessions then have `camofox_*` tools. The port-forward opens
only on the first browser call, so idle sessions cost a local node process
and no cluster connection. The key is read from the live Secret into the
guard's memory. It is never in `~/.claude.json` or the adapter's env.

The adapter version is pinned in `runbooks/camofox-mcp/package.json` and
`package-lock.json`. Bump it together with the server image, then re-run
`install`.

Using a named, logged-in profile for one Claude Code session: start that
session with `CAMOFOX_USER_ID=claude-<name>` in its environment. The MCP
server inherits it.

### 4.2 Rules for every agent (Claude Code and OpenClaw)

1. Use only your own identity. Claude Code gets one from the guard. OpenClaw
   uses its agentId. Never another agent's id.
2. At most 2 tabs open at once. Close each tab (`camofox_close_tab`) as soon
   as you have what you need. If a click opens a popup over the limit, the
   guard closes it and says so in `guardNote`.
3. Snapshot right before every click or type. On `422 stale_refs`, snapshot
   again.
4. On `404` or `410` (tab reaped after ~6 idle minutes, browser restarted),
   or `503 tab_unresponsive`: open a new tab and start again from the URL.
5. On `503 admission_rejected`, `mac_sessions_busy`, `memory_high`,
   `concurrency_timeout` or `session_expired`, or `429 Maximum tabs per
   session reached` from the server: wait 60 s, retry up to 3 times, then
   report "browser busy". Never free capacity by closing someone else's
   session.
6. On `502 upstream_dropped`: the action may already have happened. Take a
   snapshot and check before repeating it.
7. Never type a password or one-time code. If a site needs a login, stop and
   ask the operator to log in over noVNC (section 4.4) into a named profile.
8. Do not use this browser to get past CAPTCHAs or bot detection.

### 4.3 Choosing a browser

- Plan and acceptance checks against our own web apps, and anything needing
  the operator's existing logins: **Claude in Chrome** (standing rule SD-8).
- Headless reads and scraping of public pages, and anything that must run
  without the operator's Chrome: **camofox**.

### 4.4 Logging a named profile in (human, noVNC)

1. Start a Claude Code session with `CAMOFOX_USER_ID=claude-<name>` and let
   it open the site's login page in a tab (it stays open for you).
2. Open `https://camofox.${SECRET_DOMAIN}` (Authentik, then the VNC password).
   Every userId's windows render on ONE shared display. Pick the window of
   that tab (same URL), not a family agent's.
3. Log in, then let the session close the tab. Cookies are saved to the
   profile when its session closes (last tab closed, idle reap, or pod
   SIGTERM).

Fallback without the route: `kubectl -n ai port-forward svc/camofox-browser 6080:6080`.

---

## 5) Examples

Claude Code (inside any session after setup): ask for "open example.org in
camofox and summarise it". The agent calls `camofox_create_tab`, then
`camofox_snapshot`, then `camofox_close_tab`.

Guard refusals come back as tool errors the model can act on:

```
camofox error: 429: {"error": "camofox guard: 2 of 2 tabs already open in this session. Close one (camofox_close_tab) before opening another.", "code": "tab_cap"}
camofox error: 403: {"error": "camofox guard: GET /sessions/claude-s123-456/storage_state is blocked for Claude Code sessions ...", "code": "route_blocked"}
camofox error: 503: {"error": "camofox guard: 2 other Claude Code sessions on this Mac are already browsing ...", "code": "mac_sessions_busy"}
```

---

## 6) Verification Tests

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
/usr/bin/python3 runbooks/tests/test-camofox-mcp.py   # fake camofox; each refusal has an allowed control. Expect "OK"
/usr/bin/python3 runbooks/camofox-mcp.py check        # live: ok, authOk, adapterInstalled all true
claude mcp list | grep camofox                        # ✔ Connected
pgrep -fl "port-forward svc/camofox" || echo none     # no forward left after a session ends
```

Live end-to-end, run 2026-12-11:
- a real tab and snapshot through the adapter;
- refusals for `userId: "main"`, `export_storage_state` and a 3rd tab;
- the session and its temporary profile deleted on exit;
- no forward left after a normal exit, SIGTERM or SIGKILL. After SIGKILL,
  the tab is reaped by the server within ~6 min.

The suite was mutation-checked: removing any one rule (pinning, tab cap,
popup cap, ownership, memory gate, no-POST-retry, Mac slots, named-profile
exclusivity, field filter, profile cleanup) makes it fail.

---

## 7) Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `camofox` MCP fails to start, log says "adapter missing" | adapter not installed | `camofox-mcp.py install` |
| tool error `key_unavailable` or `forward_failed` | kubectl cannot reach the cluster, or the pod is not Ready | `camofox-mcp.py check`; `kubectl -n ai get pod -l app.kubernetes.io/name=camofox-browser` |
| `503 mac_sessions_busy` | 2 other Claude Code sessions are browsing | wait; their slots free when they close their tabs, after 7 idle minutes, or on exit |
| `409 profile_in_use` | another session holds the named profile | wait, or drop `CAMOFOX_USER_ID` to use a per-session profile |
| `503 admission_rejected` | 5 distinct userIds already hold sessions | wait for idle reaping (~6 min); see 8.2 to find who |
| `503 memory_high` (guard) | pod near the restart threshold | close tabs; retry later |
| `410 browser_restarted` | RSS restart, health-probe restart, or idle relaunch | re-create the tab |
| login lost after a pod restart | session never closed cleanly before an OOM kill (no periodic save) | log in again over noVNC; keep tab counts low |

---

## 8) Diagnose Examples

```bash
# 8.1 aggregate state (no auth needed)
kubectl -n ai exec deploy/camofox-browser -- node -e \
  "fetch('http://127.0.0.1:9377/health').then(r=>r.json()).then(j=>console.log(JSON.stringify(j)))"

# 8.2 which userIds were active (there is no list endpoint; the log carries userId)
kubectl -n ai logs deploy/camofox-browser --since=1h | grep -o '"userId":"[^"]*"' | sort | uniq -c

# 8.3 browser restarts and capacity refusals (the server logs the message, not the code)
kubectl -n ai logs deploy/camofox-browser | grep -E 'rss pressure|restarting browser|Maximum concurrent sessions|Maximum tabs per session|concurrency limit|nav failure threshold'

# 8.4 saved profiles (userId only; never cat storage-state.json: it holds cookies)
kubectl -n ai exec deploy/camofox-browser -- sh -c 'for d in /root/.camofox/profiles/*/; do [ -f "$d/meta.json" ] && echo "$d $(grep userId $d/meta.json)" || echo "$d (empty: profile reset)"; done'

# 8.5 Mac-side: guard log lines land in the Claude Code MCP log for the session (stderr)
claude mcp get camofox
```

---

## 9) Health Check

- Pod Ready, 0 restarts: `kubectl -n ai get pod -l app.kubernetes.io/name=camofox-browser`
- `/health` `ok: true` (8.1). `browserRunning: false` is normal when idle.
- No `rss pressure` lines since the last check (8.3).
- No leftover `claude-s*` profiles in 8.4. One would mean a guard was killed
  before cleanup; remove it as in section 11.
- `camofox-mcp.py check` passes on the Mac.

---

## 10) Security Check

- The key appears only in the SOPS secrets `ai/camofox-browser` and
  `openclaw-secret`, never in `~/.claude.json`, logs or the repo in clear.
  The guard reads the LIVE Secret, so a rotation needs no Mac-side change.
- The API stays unrouted: no HTTPRoute on :9377. noVNC is behind Authentik
  plus the VNC password.
- The NetworkPolicy is NOT a complete access list: any cluster-admin
  `kubectl port-forward` bypasses it (verified 2026-12-11).
- The guard listens on 127.0.0.1 only and needs a per-launch token, so other
  local processes cannot use its injected key.
- The noVNC display shows every profile's windows, family agents included.
  Treat it as privileged.
- Crash telemetry stays disabled (`CAMOFOX_CRASH_REPORT_ENABLED=false`).

---

## 11) Rollback Plan

- Claude Code access: `claude mcp remove --scope user camofox`. Optionally
  `rm -rf ~/.local/share/camofox-mcp ~/.local/state/camofox-mcp`.
- Server env change: `git revert` the commit; Flux rolls the pod (running
  tabs are lost, saved profiles stay).
- A profile that must go (a leftover `claude-s*`, a test identity): from an
  operator shell, `DELETE /sessions/<userId>/storage_state` with the access
  key. This closes its sessions and removes the saved profile. The guard
  blocks this route for agents on purpose.

---

## 12) References

- Upstream: `jo-inc/camofox-browser` v1.19.0 (`server.js`, `lib/config.js`, `mcp/lib/tool-contracts.mjs`)
- Manifests: `kubernetes/apps/ai/camofox-browser/`
- Guard and tests: `runbooks/camofox-mcp.py`, `runbooks/tests/test-camofox-mcp.py`
- OpenClaw plugin wiring: `kubernetes/apps/ai/openclaw/app/helmrelease.yaml` (camofox block)

---

## Version History

| Version | Date | Change |
|---|---|---|
| 2026.12.11 | 2026-12-11 | First version: shared-use rules, Claude Code guard + MCP setup (per-session identity, Mac slot limit, popup cap), explicit server defaults |
