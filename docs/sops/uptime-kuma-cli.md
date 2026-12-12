# SOP: Uptime Kuma — CLI (`kuma`) and GitOps monitors (AutoKuma)

> Description: Steer Uptime Kuma from the command line with the `kuma` CLI (list, inspect, add, edit, pause, resume, delete monitors) and define monitors in git through the AutoKuma daemon instead of clicking them together in the UI.
> Version: `2026.12.12`
> Last Updated: `2026-12-12`
> Owner: `Platform`

---

## 1) Description

Uptime Kuma (`monitoring/uptime-kuma`, 2.5.x) keeps its monitors in its own
SQLite on PVC `kuma-monitoring-config`; nothing about them was in git. Two tools
from [BigBoot/AutoKuma](https://github.com/BigBoot/AutoKuma) close that gap:

- **`kuma` CLI** (`cargo:kuma-cli` in `.mise.toml`), run through
  `runbooks/kuma.sh`: the scriptable replacement for the UI — what agents and
  the operator use to look at and change monitors.
- **AutoKuma daemon** (`monitoring/autokuma`): creates and updates the monitors
  described as files in `kubernetes/apps/monitoring/autokuma/app/monitors/`.

Both log in to Kuma's Socket.IO API as the Kuma user. Kuma **API keys do not
work for this** (they only authorise `/metrics`; that is what
`uptime-kuma-metrics-auth` holds), so the login lives in the SOPS Secret
`autokuma-kuma-auth`, created by the operator (§4.1).

- Scope: Kuma monitors, tags, notifications, maintenance windows, status pages.
- Prerequisites: mise env in the repo (`kubectl`, `kuma`), Secret
  `monitoring/autokuma-kuma-auth` present.
- Out of scope: Kuma's own deployment (`uptime-kuma/app/helmrelease.yaml`), the
  Prometheus scrape (`servicemonitor.yaml`), alert rules on `monitor_status`.

## 2) Overview

| Setting | Value |
|---------|-------|
| CLI | `kuma` 2.0.0 from crates.io (`cargo:kuma-cli`). The v2.0.0 GitHub release's `kuma-mac` asset is the autokuma **daemon**, not the CLI — do not switch to it |
| CLI wrapper | `runbooks/kuma.sh <kuma args>`: port-forwards `svc/uptime-kuma:3001`, loads the login from the Secret into env, never prints it |
| Why not the public URL | `kuma.<domain>` sits behind Authentik forward-auth; the Socket.IO login cannot pass it |
| Daemon image | `ghcr.io/bigboot/autokuma:2.0.0` (digest-pinned), targets Uptime Kuma 2.x |
| Monitor source | Files: ConfigMap `autokuma-monitors` from `autokuma/app/monitors/*.json`, mounted at `/monitors` (`AUTOKUMA__FILES__FOLLOW_SYMLINKS=true` because ConfigMap files are symlinks) |
| Disabled sources | Docker (no socket), Kubernetes CRDs (upstream: unmaintained) |
| State | `/data/autokuma.db` (sled) on static Longhorn volume `autokuma-data` (1Gi). It maps each AutoKuma ID to the Kuma id it created; losing it means duplicates on the next sync |
| Ownership | Tracked ONLY in `/data/autokuma.db` (AutoKuma ID → Kuma id). AutoKuma 2.x sets **no** Kuma tag (verified 2026-12-12: after activation `kuma tag list` is empty). It never touches monitors that are not in its database. To see what it manages: the files in `monitors/`, or the children of the `GitOps (AutoKuma)` group |
| Sync interval | 60 s (`AUTOKUMA__SYNC_INTERVAL`; upstream default 5 s) |
| Deleting from git | **Phase 1: `AUTOKUMA__ON_DELETE=keep`** — removing a file does NOT delete the monitor; delete it with the CLI. Upstream default is `delete` after `DELETE_GRACE_PERIOD` |
| Credential | Secret `autokuma-kuma-auth`: `AUTOKUMA__KUMA__USERNAME`, `AUTOKUMA__KUMA__PASSWORD`, optional `AUTOKUMA__KUMA__MFA_SECRET` |

## 3) Blueprints

A monitor file (`kubernetes/apps/monitoring/autokuma/app/monitors/<id>.json`).
The file name without `.json` is the AutoKuma ID; the keys are Kuma's own
monitor fields plus AutoKuma's helpers (`parent_name`, `tag_names`,
`notification_name_list`, `create_paused` — not sent to Kuma). Add every new
file to the `configMapGenerator` list in `autokuma/app/kustomization.yaml`.

```json
{
  "type": "ping",
  "name": "Zigbee coordinator SLZB-06P10",
  "hostname": "192.168.32.20",
  "interval": 60,
  "max_retries": 3,
  "parent_name": "gitops"
}
```

```json
{
  "type": "http",
  "name": "Example web app",
  "url": "http://example.example.svc.cluster.local:8080/health",
  "interval": 60,
  "parent_name": "gitops"
}
```

`gitops.json` (already in the repo) is the group these hang under:
`{"type": "group", "name": "GitOps (AutoKuma)"}`. `parent_name` takes the
AutoKuma ID (file name) of a group defined in git, not a Kuma id.

The quickest way to get a correct field set for any monitor type is to read an
existing monitor of that type and trim it: `runbooks/kuma.sh --format json
--pretty monitor get <id>`.

## 4) Operational Instructions

### 4.1 One-time setup (operator)

1. `bash runbooks/kuma-auth-setup.sh` in your own terminal. It prompts for the
   Kuma username, password and (if 2FA is on) the TOTP secret, writes
   `kubernetes/apps/monitoring/autokuma/app/secret.sops.yaml` and encrypts it in
   place. Agents never run it.
2. Tell the ops session the secret is in place. It commits the encrypted file
   and activates AutoKuma by adding `./autokuma/ks.yaml` to
   `kubernetes/apps/monitoring/kustomization.yaml` (until then the app is in git
   but not reconciled).
3. `mise install` gives you `kuma` (cargo build, about a minute).

### 4.2 Steering Kuma with the CLI

Always through the wrapper (it handles port-forward and login):

```bash
runbooks/kuma.sh monitor list                         # every monitor, JSON
runbooks/kuma.sh --format yaml --pretty monitor get 63
runbooks/kuma.sh monitor pause 63                     # stop checking (reversible)
runbooks/kuma.sh monitor resume 63
runbooks/kuma.sh monitor delete 63                    # irreversible: history is gone
runbooks/kuma.sh monitor add new-monitor.json         # create from a file
runbooks/kuma.sh monitor edit changed-monitor.json    # file must carry the "id"
runbooks/kuma.sh tag list
runbooks/kuma.sh notification list
runbooks/kuma.sh maintenance list
runbooks/kuma.sh status-page list
```

Global options: `--format json|yaml|toml`, `--pretty`. `get`, `pause`,
`resume` and `delete` take several ids at once.

Rules:
- **Find by name, act by id.** Names are not unique; resolve the id first
  (Example A) and show it before a pause/delete.
- **Delete is irreversible** (the monitor's history goes with it). Agents
  delete only when the operator asked for that specific monitor; otherwise
  `pause`.
- **Never edit an AutoKuma-managed monitor** (one defined in `monitors/`,
  normally under the `GitOps (AutoKuma)` group) with the CLI or the UI: the
  next sync overwrites it. Change its file in git.
- **Never print the credential.** `runbooks/kuma.sh` keeps it in the CLI's
  environment only; do not pass `--password` on a command line (visible in
  `ps`).

### 4.3 Adding or changing a GitOps monitor

1. Add or edit `autokuma/app/monitors/<id>.json`; for a new file, list it in
   `autokuma/app/kustomization.yaml`.
2. Commit with `git commit --only` and push. Flux updates the ConfigMap; the
   kubelet refreshes the mounted files within about a minute; AutoKuma applies
   them on its next 60 s sync. No restart needed.
3. Verify (§6).

## 5) Examples

### Example A: find a monitor by name, then pause it

```bash
runbooks/kuma.sh monitor list | python3 -c "
import sys, json
d = json.load(sys.stdin)
mons = d.values() if isinstance(d, dict) else d
for m in mons:
    if 'zigbee' in m['name'].lower():
        print(m['id'], m['type'], m['name'], m.get('hostname') or m.get('url'), 'active' if m.get('active') else 'paused')"
runbooks/kuma.sh monitor pause <id>
```

### Example B: decommission a device (what was done by hand on 2026-12-12)

The Zigbee router SLZB-06 (192.168.32.21) was removed from the house. Kuma
side, by CLI instead of the UI:

```bash
runbooks/kuma.sh --pretty monitor get 21        # confirm it is the right one
runbooks/kuma.sh monitor delete 21              # operator asked for removal
```

Then confirm the scrape dropped it (§6, Test 2). If the monitor was
AutoKuma-managed, delete its file in git instead (and, in phase 1, also run
the CLI delete, because `ON_DELETE=keep`).

### Example C: switch AutoKuma to delete-on-removal (phase 2)

When the file set has been stable for a few weeks: set
`AUTOKUMA__ON_DELETE: delete` in `autokuma/app/helmrelease.yaml` (grace
`AUTOKUMA__DELETE_GRACE_PERIOD`, 600 s). From then on, removing a file from git
deletes the monitor after the grace period. Risk to weigh: an empty or broken
ConfigMap would delete every managed monitor after 10 minutes.

## 6) Verification Tests

### Test 1: the CLI reaches Kuma

```bash
runbooks/kuma.sh monitor list | python3 -c "import sys,json; d=json.load(sys.stdin); print(len(d))"
```

Expected: the monitor count INCLUDING paused ones (73 on 2026-12-12: 67 active +
6 paused). Fails with exit 3 when the Secret is missing, 4 when the
port-forward cannot start.

### Test 2: Kuma and Prometheus agree

```bash
kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 19090:9090 &
curl -s localhost:19090/api/v1/query --data-urlencode 'query=count(monitor_status)'
```

Expected: Test 1 minus the PAUSED monitors — Kuma exports only active monitors
to Prometheus (2026-12-12: 73 in Kuma, 6 paused, 67 in Prometheus). Allow one
scrape interval (30 s) after a change; a just-created monitor can briefly show
two series.

### Test 3: AutoKuma synced the git monitors

```bash
kubectl -n monitoring logs deploy/autokuma --tail=50
runbooks/kuma.sh monitor list | python3 -c "import sys,json; d=json.load(sys.stdin); [print(m['id'], m['name']) for m in (d.values() if isinstance(d,dict) else d) if 'GitOps' in m['name']]"
```

Expected: no error lines; every file in `monitors/` exists in Kuma under the
`GitOps (AutoKuma)` group (the log shows `Creating new group: gitops` /
`Creating new monitor: <id>` once per new file).

## 7) Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `kuma.sh` exit 3 | Secret `autokuma-kuma-auth` missing or incomplete | operator runs `runbooks/kuma-auth-setup.sh` (§4.1) |
| `kuma.sh` exit 2 | CLI not installed | `mise install cargo:kuma-cli` |
| `Invalid config: missing configuration field "kuma.url"` from a `kuma` binary | you are running the autokuma daemon binary (the v2.0.0 `kuma-mac` release asset) | use the mise `cargo:kuma-cli` build |
| Login fails / "Incorrect username or password" | password changed in the UI | operator: `sops kubernetes/apps/monitoring/autokuma/app/secret.sops.yaml`, commit; Reloader rolls the pod (annotation on the controller) |
| Login asks for a token | 2FA enabled after setup | add `AUTOKUMA__KUMA__MFA_SECRET` to the Secret |
| AutoKuma creates nothing, no errors | files skipped as symlinks | `AUTOKUMA__FILES__FOLLOW_SYMLINKS` must be `true` |
| Duplicates of managed monitors | `/data/autokuma.db` lost (volume replaced) | delete the duplicates with the CLI (by id), keep one set |
| Refuses to start: "Migration required" | old AutoKuma labels found | read the upstream CHANGELOG first; only then `AUTOKUMA__MIGRATE=true` once |

## 8) Diagnose Examples

```bash
kubectl -n monitoring get pods -l app.kubernetes.io/name=autokuma
kubectl -n monitoring logs deploy/autokuma --tail=100
kubectl -n monitoring get cm autokuma-monitors -o yaml | head -40
kubectl -n storage get volumes.longhorn.io autokuma-data
runbooks/kuma.sh --format yaml --pretty monitor get <id>
```

## 9) Health Check

- AutoKuma pod Running with 0 restarts; Longhorn volume `autokuma-data`
  attached/healthy.
- Test 1 and Test 2 agree.
- No `ERROR` lines in the last hour of AutoKuma logs.

## 10) Security Check

- The Kuma login exists only in `autokuma/app/secret.sops.yaml` (encrypted) and
  the cluster Secret. `grep -c '^sops:'` on the file must print 1.
- `runbooks/kuma.sh` never echoes it and never puts it on a command line; the
  CLI's `--store-token` is not used (it would write a token to disk).
- AutoKuma runs as uid 65534, read-only root filesystem, no capabilities, no
  service-account token.
- The CLI talks to Kuma only through a localhost port-forward, never over the
  public route.

## 11) Rollback Plan

- AutoKuma: remove `./autokuma/ks.yaml` from
  `kubernetes/apps/monitoring/kustomization.yaml` and push. Monitors it created
  stay in Kuma as ordinary monitors (no marker on them); delete them
  with the CLI if unwanted. The Longhorn volume is kept (prune disabled).
- CLI: remove `cargo:kuma-cli` from `.mise.toml`. Nothing else depends on it.

## Version History

| Version | Date | Change |
|---|---|---|
| 2026.12.12 | 2026-12-12 | Activated 23:36: CLI verified against Kuma (73 monitors), AutoKuma created group `gitops` (id 92); corrected: AutoKuma 2.x uses no Kuma tag, Prometheus omits paused monitors. Initial: kuma CLI via mise/cargo + `runbooks/kuma.sh`, AutoKuma daemon (files source, ON_DELETE=keep), operator credential flow. |
