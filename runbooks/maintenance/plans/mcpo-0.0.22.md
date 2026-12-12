---
plan_id: mcpo-0.0.22
component: mcpo
pr: null                              # no Renovate PR: Renovate cannot compare the commit tag git-44ce6d0 with semver 0.0.22
                                      # (checked 2026-12-02: gh pr list, open+closed, no mcpo PR). Once pinned to 0.0.22@sha256
                                      # Renovate tracks it normally.
kind: image
current: "git-44ce6d0"                # = upstream commit 44ce6d0 (2025-08-01), i.e. v0.0.17 + 2 CI-only commits
target: "0.0.22"                      # pinned as 0.0.22@sha256:5852ff21811c633bacc5ec56f38a5ccd02ffd9b885cc714d6924fa8f9c48346e
update_type: minor                    # 0.0.17 -> 0.0.22 (five 0.0.x releases); two upstream-labelled breaking changes, both handled below
risk: low                             # stateless (emptyDir + ConfigMap only, no PVC), Recreate, zero tool calls in the last 72h;
                                      # worst case is the in-cluster MCP proxy down until git revert
est_duration_min: 25                  # pre-checks 5, edit/commit/push 3, Flux + Recreate + init (apt/npm) ~4, uvx first-start ~1, verification 10
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/mcpo                # ai - one value: controllers.mcpo.containers.app.image.tag
    - deployment/mcpo                 # ai - rolls (strategy Recreate), ~2-4 min outage of the MCP-over-OpenAPI proxy
    - configmap/mcpo-config           # read only (mounted 0644); NOT edited
    - secret/mcpo-api-key             # read only; NOT edited
    - service/mcpo                    # unchanged; consumer is ai/open-webui-0 (tool-server entries)
  shared: [monitoring]                # §4 reads Prometheus (kube-state-metrics) and calls the prometheus/alertmanager MCP tools
depends_on: []
conflicts_with:
  - kube-prometheus-stack-94.5.0      # §4 reads Prometheus + Alertmanager through the window's instrument (README rule); open KPS draft, already lists mcpo-0.0.22
  - open-webui-0.14.0                 # mcpo's only consumer; its draft already lists mcpo-0.0.22; a same-night stack makes a tool failure ambiguous
  - flux-oci-chart-sources            # rewrites the chart source of every bjw-s app-template HR incl. helmrelease/mcpo
  - helm-drift-detection              # adds spec.driftDetection to every HR incl. helmrelease/mcpo
                                      # 2026-12-12 review: do not stack with any flux-fleet bump (flux-fleet-0.64.1 superseded;
                                      # name its 0.65.0 successor here once planned): shares the 3.3 reconcile path + G5 instrument
  - flux-reconciler-impersonation     # 2026-12-12 review: touches ns ai and the mcpo RBAC apply path
exclusive: false
security_ref: F-0126a395              # image-scan rows for git-44ce6d0 (accepted under AR-054 pending a newer tag); detail stays on the record
capability_change: false              # no new route, permission or exposure in OUR deployment: the new features (cwd, MCPO_API_KEY,
                                      # OAuth client ids) are opt-in config we do not set; API-key handling code is the same at both
                                      # refs, and in OUR deployment the key value is empty, so auth is off at both refs (F-8aa7b56e);
                                      # this bump neither fixes nor worsens that (§1.4);
                                      # the process drops from root to uid 1000 (less privilege, not more)
rollback_class: git-revert            # no state: emptyDir + ConfigMap, nothing forward-only
finding_refs: [F-0126a395, F-4e0f376b, F-8aa7b56e]
review: ready-for-go@2026-12-12   # plan-reviewer round 2 (2026-12-12): ready-for-go, 0 blocking; premises 6/6 PASS; AUTO-NIGHT
status: vetted   # 2026-12-12 final scheduler: vetted after round-2 review
window: "nightly:2026-12-13"   # 2026-12-12 final scheduler: earliest slot; window-scheduler.py (dry) proposed it (AUTO-NIGHT, pre-approved, 25 min, low risk). Alone among KPS/open-webui/flux-fleet; not 12-19/12-20
premises:
  - id: live-image-is-git-44ce6d0
    why: "The plan starts from the commit tag; any other live image means the work moved or already landed."
    run: kubectl get deploy mcpo -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/open-webui/mcpo:git-44ce6d0"
  - id: git-pin-is-git-44ce6d0
    why: "Step 3.1's edit anchors on exactly one 'tag: git-44ce6d0' line in the HelmRelease."
    run: "git show HEAD:kubernetes/apps/ai/mcpo/app/helmrelease.yaml | grep -c 'tag: git-44ce6d0'"
    expect_exact: "1"
  - id: helmrelease-ready
    why: "Do not stack a bump on a failed or pending Helm release."
    run: kubectl get helmrelease mcpo -n ai -o jsonpath='{.status.conditions[0].type}={.status.conditions[0].status}'
    expect_exact: "Ready=True"
  - id: strategy-recreate
    why: "Recreate means a clean stop/start; the outage estimate and the rollback timing assume it."
    run: kubectl get deploy mcpo -n ai -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: no-command-override
    why: "0.0.21 moved '--host 0.0.0.0' into the image ENTRYPOINT (default bind is now 127.0.0.1). We must keep setting only args; a command override would drop the flag and bind localhost."
    run: kubectl get deploy mcpo -n ai -o jsonpath='{.spec.template.spec.containers[0]}' | grep -c '"command"'
    expect_exact: "0"
  - id: no-pod-securitycontext
    why: "The image now runs as uid 1000 with HOME=/home/mcpo from its /etc/passwd; a pod runAsUser/fsGroup override would change that analysis."
    run: kubectl get deploy mcpo -n ai -o jsonpath='{.spec.template.spec.securityContext}'
    expect_exact: "{}"
sops_refs:
  - docs/sops/application-update.md
generated: "2026-12-02"
---

# mcpo: git-44ce6d0 -> 0.0.22 (commit tag to semver; non-root image; low risk)

## 1. Summary & why held

`mcpo` (namespace `ai`, bjw-s app-template 5.3.0, `strategy: Recreate`) is the MCP-to-OpenAPI
proxy for Open WebUI. It runs five stdio MCP servers from `configmap/mcpo-config`: three node
servers (`context7`, `prometheus`, `github`) installed into an `emptyDir` at `/shared` by the
`runtime-setup` init container, and two Python servers (`alertmanager`, `kubernetes`) launched with
`uvx` at pod start. No PVC. The only caller is `ai/open-webui-0`; the last 72h of logs show 6
`openapi.json` polls and **zero tool calls**.

### 1.1 What git-44ce6d0 is

`ghcr.io/open-webui/mcpo:git-44ce6d0` (digest `sha256:af810dc3...`, matches the live pod imageID)
was built from upstream commit `44ce6d05` (2025-08-01, "Update publish.yaml"). That is `v0.0.17` +
2 commits ahead (`gh api .../compare/v0.0.17...44ce6d0`: ahead 2, behind 0), CI-only.
`v0.0.22` is 108 commits ahead of it. Tags `0.0.22`, `v0.0.22` and `git-8b498e5` all resolve to the
same index `sha256:5852ff21811c633bacc5ec56f38a5ccd02ffd9b885cc714d6924fa8f9c48346e` (built
2026-11-29). Before 0.0.22 upstream published no version tags ("Version Tags for Docker Images",
0.0.22 changelog), which is why we were on a commit tag and why no Renovate PR exists.

### 1.2 Why held, and a correction to that reason

The hold comes from deny rule `*mcpo*` in `runbooks/auto-update-policy.yaml`. Its reason reads
*"python init base image major (3.11->3.14) rides these tags."* **That reason is stale, and the
Python change it predicts does not happen.** Measured:

- The **init container** (`runtime-setup`) has its own Renovate-managed digest pin, already on
  `python:3.15.3-slim@sha256:3d798c82cc312c95993cb79b1b22b02c838fc5fa6f43beb5cffe75d067cadc4e`
  (commit `adefd461d`, #704; live init image matches, checked 2026-12-12). This bump does not change it.
- The **mcpo process** itself moves from Python **3.11.2 to 3.12.16**, not to 3.14. At `44ce6d0` the repo
  had `.python-version = 3.11`, so `uv venv` bound `/app/.venv` to Debian's `/usr/bin/python3.11`
  (live: `pyvenv.cfg version_info = 3.11.2`, `uv = 0.8.4`). Upstream deleted `.python-version` in
  0.0.18 (`2d941b7`), so the 0.0.22 venv binds `/usr/local/bin/python3`: target layer
  `31fa50d3...` has `pyvenv.cfg home = /usr/local/bin, version_info = 3.12.16, uv = 0.13.10` and
  `site-packages` under `lib/python3.12`. The base image is still `python:3.12-slim-bookworm`
  (Dockerfile identical on that line at both refs). The 3.14 seen in the policy reason only
  appears in `uv.lock` resolution markers.
- **The uvx-launched MCP servers already run on 3.12.** The live uvx environments read
  `version_info = 3.12.11` (`/root/.cache/uv/archive-v0/*/pyvenv.cfg`), so the move is a 3.12
  patch for them. `alertmanager-mcp-server` 1.3.1 requires `>=3.12` and `mcp-kubernetes-server`
  0.1.12 requires `>=3.11` (PyPI), so both are satisfied. The node servers use `/shared/bin/node`
  from the init container, which this bump does not change.

So, on the brief's question: **Python 3.14 does not break any of our MCP server configs, because no
container in this pod moves to 3.14.** The plan's real risk is elsewhere (1.3).

### 1.3 The breaking changes that do apply (upstream CHANGELOG 0.0.21, 2026-11-25)

> **Listens on Localhost by Default (Breaking)**: mcpo now listens on 127.0.0.1 unless "--host" is
> passed ... the Docker image still listens on all interfaces.

Target image config: `Entrypoint ["mcpo","--host","0.0.0.0"]`. Our HelmRelease sets only `args`, so
the rendered container (checked with `helm template` app-template 5.3.0 and the target values) has
no `command` and runs `mcpo --host 0.0.0.0 --port 8000 --api-key ... --config /config/config.json --hot-reload`.
This is safe as long as nobody adds a `command:` (premise `no-command-override`). The probes are
`tcpSocket` on the pod IP, so a localhost bind would fail startup and could not go unnoticed.

> **Docker Image Runs as a Non-Root User (Breaking)**: The image now runs mcpo and its MCP servers
> as the unprivileged "mcpo" user (uid 1000), OAuth tokens saved to file move from "/root/.mcpo" to
> "/home/mcpo/.mcpo", existing token volumes need "chown -R 1000:1000", and mounted files must be
> readable by uid 1000.

Target image config: `User '1000'`; layer `438353ff...` adds `/etc/passwd` + `/home/mcpo/`.
Checked against our pod:

| What uid 1000 needs | Live evidence | Verdict |
|---|---|---|
| read `/shared/bin/{node,uv,uvx,npm,npx}` and `/shared/lib/node_modules` (written by root init) | `-rwxr-xr-x root` / `drwxr-xr-x root` | OK (world r-x) |
| read `/config/config.json` (ConfigMap subPath) | volume defaultMode 420 | OK |
| read the SA token (kubernetes MCP server, RBAC `mcpo-kubernetes-reader`) | `kube-api-access-*` defaultMode 420 | OK |
| writable uv cache for `uvx` (alertmanager, kubernetes) | today `/root/.cache/uv`; new HOME = `/home/mcpo` (runc sets HOME from the image passwd when unset; no pod securityContext; rootfs not read-only) | expected OK. **This is the one runtime assumption.** §4 gate G3 proves it, with a fallback in §5.2 |
| OAuth token dir | no OAuth servers configured | N/A |
| Pod Security | ns `ai` enforce=baseline; non-root is stricter | OK |

### 1.4 Other changes 0.0.18 to 0.0.22 (none need config work)

These were read from the CHANGELOG and the 108-commit log:

- Reconnect on ClosedResourceError and on a 404 session (0.0.20/0.0.21).
- Hot-reload fixes. An invalid edit is now rejected and leaves the running servers in place.
- Complex tool schemas now load.
- Null tool arguments are now passed through.
- Enum and value limits are now in the OpenAPI spec.
- Tool arguments are no longer in INFO logs.
- `mcp<2` is pinned upstream.
- `--api-key` still works and wins over the new `MCPO_API_KEY`.

API-key handling code is the same at both refs; in OUR deployment the key value is empty, so auth
is off at both refs (tracked on F-8aa7b56e; detail on the record). This bump neither fixes nor
worsens that. This plan changes no auth configuration. The config schema (`mcpServers` / `command` / `args` / `env`) has not
changed. `0.0.21` adds an optional `cwd`, which we do not use.

### 1.5 Security reference

The image-scan rows for `git-44ce6d0` are on `F-0126a395` and `F-4e0f376b` (accepted under AR-054
until a newer tag exists). Detail stays on the records. A newer tag now exists, so this bump is the
remediation. Third-party image: we bump, we never rebuild.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py mcpo-0.0.22 --require-premises   # PASS, no REFUSED lines

# 2.1 Target still the same artefact (registry; not a premise because curl is not allowed there)
TOK=$(curl -s "https://ghcr.io/token?scope=repository:open-webui/mcpo:pull" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -sI -H "Authorization: Bearer $TOK" \
  -H 'Accept: application/vnd.oci.image.index.v1+json' \
  https://ghcr.io/v2/open-webui/mcpo/manifests/0.0.22 | grep -i docker-content-digest
# PASS: sha256:5852ff21811c633bacc5ec56f38a5ccd02ffd9b885cc714d6924fa8f9c48346e
# FAIL (other digest): upstream re-tagged; STOP and re-plan (re-read the image config for User/Entrypoint).

# 2.2 Pod healthy now, and record the BASELINE tool count per server (G4 compares against it)
# NOTE: the -H "Authorization: Bearer $K" header is decorative while F-8aa7b56e is open ($K is
# empty). The check still works because it asserts content (path counts), not auth.
kubectl get pod -n ai -l app.kubernetes.io/name=mcpo -o wide
K=$(kubectl get secret mcpo-api-key -n ai -o jsonpath='{.data.api-key}' | base64 -d)
kubectl port-forward -n ai svc/mcpo 18000:8000 >/dev/null 2>&1 & PF=$!; sleep 3
for s in context7 prometheus alertmanager kubernetes github; do
  printf '%s ' "$s"; curl -s -H "Authorization: Bearer $K" "http://127.0.0.1:18000/$s/openapi.json" \
    | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["paths"]))'
done | tee /tmp/mcpo-baseline.txt
kill $PF 2>/dev/null
# Measured 2026-12-02: context7 2, prometheus 10, alertmanager 9, kubernetes 14, github 26.
# These counts float with upstream npm/PyPI releases (the servers are installed unpinned at every
# pod start), so take the baseline on the night itself.

# 2.3 No same-night conflicting plan in flight
.venv/bin/python3 runbooks/maintenance-plan.py --open | grep -i -e kube-prometheus-stack -e open-webui -e flux-oci-chart-sources -e helm-drift-detection
```

## 3. Steps

3.1 Edit the one tag line. This was dry-tested on a scratch copy with BSD sed on macOS. Resulting diff:
`98c98 <  tag: git-44ce6d0  --->  tag: 0.0.22@sha256:5852ff21...346e`.

```bash
cd /Users/mu/code/cberg-home-nextgen
F=kubernetes/apps/ai/mcpo/app/helmrelease.yaml
sed -i '' 's|^              tag: git-44ce6d0$|              tag: 0.0.22@sha256:5852ff21811c633bacc5ec56f38a5ccd02ffd9b885cc714d6924fa8f9c48346e|' "$F"
git diff --stat -- "$F"          # expect: 1 file changed, 1 insertion(+), 1 deletion(-)
grep -n 'open-webui/mcpo' -A1 "$F"   # expect the next line to carry tag: 0.0.22@sha256:5852ff...
```

Do NOT touch the init container's `python:3.15.3-slim` pin, the `args` (they must not gain a
`command:`), or `configmap.yaml`.

3.2 Commit only that path in the shared worktree, check it, then push.

```bash
printf 'chore(mcpo): git-44ce6d0 -> 0.0.22 (digest-pinned; image now non-root uid 1000)\n\nPlan: runbooks/maintenance/plans/mcpo-0.0.22.md\n' > /tmp/mcpo-msg.txt
git commit --only kubernetes/apps/ai/mcpo/app/helmrelease.yaml -F /tmp/mcpo-msg.txt
git log -1 --format=%s           # must be the subject above; amend before push if not
git show --stat HEAD             # exactly one file
git push
```

3.3 Let the Flux webhook reconcile. The `ai/mcpo` Kustomization has a 30m interval. If the
HelmRelease has not picked up the new tag within 5 min, this one nudge is per SOP:
`flux reconcile kustomization mcpo -n ai --with-source`. Expect a Recreate: the old pod terminates,
then the new pod runs init `runtime-setup` (apt + npm, about 1-2 min), then `app` starts and runs the
uvx installs.

## 4. Verification

Wait for the rollout. `rollout status` can green-light the OLD generation, so check the image digest
afterwards (G1).

```bash
kubectl rollout status deploy/mcpo -n ai --timeout=10m
kubectl get helmrelease mcpo -n ai -o jsonpath='{.status.conditions[0].type}={.status.conditions[0].status}{"\n"}'   # Ready=True
```

**G1: the new artefact is what runs.**
```bash
kubectl get pod -n ai -l app.kubernetes.io/name=mcpo -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID} {.status.containerStatuses[0].restartCount}{"\n"}{end}'
```
PASS: exactly one pod, imageID ending `@sha256:5852ff21...` (index) or its amd64 child
`sha256:16232315646f2b1139d528514dd63fd3b2f2ad4d851f37ed7afec2f760ef6cd1`, restartCount 0.
FAIL: `af810dc3...` (old pod still serving or rolled back), two pods, or restarts above 0.

**G2: non-root, bound on all interfaces.**
```bash
kubectl exec -n ai deploy/mcpo -c app -- sh -c 'id -u; echo "$HOME"; /app/.venv/bin/python --version'
kubectl logs -n ai deploy/mcpo -c app | grep -i 'uvicorn running on'
```
PASS: `1000`, `/home/mcpo`, `Python 3.12.16`, and `Uvicorn running on http://0.0.0.0:8000`.
FAIL: `127.0.0.1:8000` in the log line means the ENTRYPOINT host flag was lost and the TCP probes
will also fail. An empty HOME or `/` means the uv cache has nowhere to go (see G3).

**G3: all five servers connected.** This guards the uid-1000 uv-cache assumption.
```bash
kubectl logs -n ai deploy/mcpo -c app | grep -i 'successfully connected to' | grep -o "'[a-z0-9]*'" | sort -u
kubectl logs -n ai deploy/mcpo -c app | grep -i -c -e 'permission denied' -e 'read-only file system' -e 'failed to connect'
```
PASS: all five names are listed (`'alertmanager' 'context7' 'github' 'kubernetes' 'prometheus'`) and
the second count is `0`. FAIL: `alertmanager` or `kubernetes` is missing, or a `Permission denied` on
`.cache/uv`. Both uvx servers need a writable cache, so this is the exact signature if HOME is not
writable. Go to §5.2.

**G4: CONTENTS ASSERTION.** Every server exposes real tools, and the read-only calls return real data
through each of the three runtimes (node, uvx with the SA token, uvx with an HTTP backend).
The `-H "Authorization: Bearer $K"` header is decorative while F-8aa7b56e is open (`$K` is empty);
the gate still works because it asserts content, not auth.
```bash
K=$(kubectl get secret mcpo-api-key -n ai -o jsonpath='{.data.api-key}' | base64 -d)
kubectl port-forward -n ai svc/mcpo 18000:8000 >/dev/null 2>&1 & PF=$!; sleep 3
for s in context7 prometheus alertmanager kubernetes github; do
  printf '%s ' "$s"; curl -s -H "Authorization: Bearer $K" "http://127.0.0.1:18000/$s/openapi.json" \
    | python3 -c 'import sys,json;print(len(json.load(sys.stdin)["paths"]))'
done | tee /tmp/mcpo-after.txt
diff /tmp/mcpo-baseline.txt /tmp/mcpo-after.txt && echo COUNTS_IDENTICAL   # INFORMATIONAL: record the output in the run log
H=(-H "Authorization: Bearer $K" -H 'Content-Type: application/json')
curl -s "${H[@]}" -X POST http://127.0.0.1:18000/prometheus/prometheus_query -d '{"query":"up{job=\"kube-state-metrics\"}"}' | grep -c '"resultType"'
curl -s "${H[@]}" -X POST http://127.0.0.1:18000/alertmanager/get_status -d '{}' | grep -c '"cluster"'
curl -s "${H[@]}" -X POST http://127.0.0.1:18000/kubernetes/k8s_auth_whoami -d '{}' | grep -c '"token":"present"'
curl -s "${H[@]}" -X POST http://127.0.0.1:18000/kubernetes/k8s_events -d '{"namespace":"ai"}' | grep -c '"reason"'
kill $PF 2>/dev/null
```
HARD GATE (decides PASS/FAIL, including on an unattended AUTO-NIGHT run): **every per-server
count is >= 1 AND each of the four `grep -c` lines prints `1`.**
- Count floor: a server that failed to load has no `/<name>/openapi.json` at all, and `json.load`
  raises (not 0), so a broken server cannot print a count.
- The four `grep -c` lines were each measured on 2026-12-02 against the live pod, where all printed `1`.

INFORMATIONAL (not a gate): the baseline-equality `diff`. Record its output in the run log. A count
change that comes from an unpinned upstream npm/PyPI server release is not a rollback trigger; the
servers install unpinned at every pod start, so counts can move with no change in git.

FAIL:
- A traceback or `ERR` from a count.
- `0` from `token":"present"`: uid 1000 cannot read the SA token.
- `0` from `"reason"`: the kubernetes API is unreachable or RBAC is broken.
- `0` from `"cluster"` or `"resultType"`: the uvx alertmanager server or the node prometheus server is broken.

(Do not use `k8s_get`. It already fails on the live pod with a kubernetes-client argument error
that is unrelated to this bump.)

**G5: Prometheus confirms no crash and the replica is available, over a 10-min settle.**

Start G5 no earlier than 10 min after G1 passed (the settle is a wait, not the query range).

CONTROL: metric kube_deployment_status_replicas_available — `kube_deployment_status_replicas_available{namespace="ai",deployment="mcpo"}` must be `1`. If the probes fail (localhost bind, crash) this reads `0`.

CONTROL: metric kube_pod_container_status_restarts_total — `sum(increase(kube_pod_container_status_restarts_total{namespace="ai",pod=~"mcpo-.*",container="app"}[10m]))` must be `0`. A crash-loop reads 1 or more. The `sum()` is required: without it the old pod's series stays inside the `[10m]` range for ~10 min after the Recreate and the query returns two series (replayed 2026-12-12 against the 2026-12-11T02:35Z Recreate: unsummed `2 ['0', '0']` at 02:38/02:42/02:44Z, summed `1 ['0']` at every point). The result must be non-empty: an empty result means the series is absent, which is a FAIL of the instrument, not a pass (`sum()` over no series returns `0 []`, measured with a non-matching pod regex).

CONTROL: metric flux_resource_info — `flux_resource_info{name="mcpo",exported_namespace="ai"}` must return exactly 2 series (HelmRelease + Kustomization), both `ready="True"`. A failed or remediated upgrade flips the HelmRelease series to `ready="False"`. Measured 2026-12-02: 2 series, both True.

CONTROL: alertname FluxResourceNotReady — It is the same signal as an alert, but with `for: 15m`, so it CANNOT fire inside the 10-min settle. Do not treat "not firing" as a pass. Re-check it at the end of the window: it must not be firing for `name="mcpo"`.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PP=$!; sleep 3
for q in 'kube_deployment_status_replicas_available{namespace="ai",deployment="mcpo"}' \
         'sum(increase(kube_pod_container_status_restarts_total{namespace="ai",pod=~"mcpo-.*",container="app"}[10m]))' \
         'flux_resource_info{name="mcpo",exported_namespace="ai"}'; do
  curl -s --data-urlencode "query=$q" http://127.0.0.1:9090/api/v1/query | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"];print(len(r),[x["value"][1] for x in r],[x["metric"].get("ready") for x in r if "ready" in x["metric"]])'
done
kill $PP 2>/dev/null
```
PASS: `1 ['1'] []`, `1 ['0'] []`, and `2 ['1', '1'] ['True', 'True']`.
FAIL: `0 []` on any query (the instrument is missing, so this cannot pass), a non-zero restart
increase, or any `False` in the flux_resource_info readiness list.

**G6: Falco quiet (informational, not a gate).** It has no known-bad demonstration, so a `0` here
must not be read as a PASS signal. The init container is unchanged, so the existing `runtime-setup` exception still
matches (image repo `docker.io/library/python`).
`kubectl logs -n security -l app.kubernetes.io/name=falco --since=20m -c falco | grep -i 'k8s_pod_name=mcpo' | grep -i -c 'container_name=app'`
should read `0`. A non-zero count is not a rollback trigger. Note it and file a finding: uvx now
executes from `/home/mcpo/.cache` instead of `/root/.cache`, which is the same overlay layer class.

## 5. Rollback

### 5.1 Standard (any G1-G5 FAIL)
```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit <sha-of-3.2>
git log -1 --format=%s     # confirm it is the revert of the mcpo commit
git show --stat HEAD       # only kubernetes/apps/ai/mcpo/app/helmrelease.yaml
git push
```
Confirm the cluster is back:
- `kubectl get deploy mcpo -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'` reads
  `ghcr.io/open-webui/mcpo:git-44ce6d0`.
- The pod imageID is `sha256:af810dc3deb1769425bb0f0001d27097a434322f8e66a4d095369a7c087047e8`.
- G3 lists the five servers again.

There is nothing forward-only: no PVC, no migrations, emptyDir rebuilt on every start, ConfigMap
untouched. If Helm is stuck `pending-upgrade`, follow application-update SOP §11.

### 5.2 Targeted fix instead of revert (only for a G3 uv-cache failure, with operator OK)
If the only failure is `Permission denied` under the uv cache, or HOME is not `/home/mcpo`, add this to
`controllers.mcpo.containers.app.env` in the same HelmRelease:
`- {name: UV_CACHE_DIR, value: /tmp/uv-cache}` (`/tmp` is world-writable in the image). Commit as in
3.2, then re-run G2-G5. If that does not fix it within one attempt, do 5.1.

## 6. Interference notes

- **Blast radius.** This touches only the MCP tool proxy that Open WebUI uses. It has no ingress or
  HTTPRoute (`ingress.main.enabled: false`, ClusterIP only), no Homepage entry, no Authentik, and no
  shared storage. OpenClaw does not use mcpo: `mcporter-config.yaml` only mentions it in comments.
  The ~2-4 min Recreate gap is invisible unless someone is calling a tool in Open WebUI at that moment.
- **conflicts_with.**
  - `kube-prometheus-stack-94.5.0` (the open KPS draft) is listed because G4/G5 read Prometheus and
    Alertmanager, which are the window's instruments.
  - `open-webui-0.14.0` is listed because Open WebUI is mcpo's only consumer. A same-night stack
    would make a tool failure ambiguous between the two bumps.
  - `flux-oci-chart-sources` and `helm-drift-detection` are listed because each rewrites
    `helmrelease/mcpo` in a fleet-wide pass. Stacking them makes a G-failure ambiguous and the
    `git revert` of 3.2 non-isolated.
  - Reciprocity: `kube-prometheus-stack-94.5.0` and `open-webui-0.14.0` already list `mcpo-0.0.22`.
    `flux-oci-chart-sources` and `helm-drift-detection` do not (checked 2026-12-12); the window agent
    or reviewer should add it on their side.
- **Deny rule `*mcpo*`.** It stays as-is through this plan. Changing the policy is a separate,
  reviewed edit. After this lands the deployment is on semver, and the rule's reason no longer
  describes anything real (§1.2). The open plan-lane finding `F-237bd599` already proposes narrowing
  it to `max: patch`. That is the operator's decision. Without it, every future mcpo release is
  held again.
- **Self-check owed by the executor.** The uvx servers and npm packages install unpinned at every
  pod start. So the tool-count baseline must come from the same night (§2.2), and any later restart
  can change counts without any change in git. That is not caused by this bump.
- `needs_reboot: false`. It does not touch nodes, the CNI, DNS, the gateways or Longhorn.
