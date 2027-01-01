---
plan_id: open-webui-20.0.0
component: open-webui
pr: 808                               # do NOT merge it: it bumps the version only. Renovate closes it after step 4
kind: chart
current: "chart open-webui 19.3.0 (app image v0.14.3, bundled pipelines 0.12.2 enabled)"
target: "20.2.1"                      # chart only; app image stays v0.14.3. plan_id keeps the first target (re-plan in place)
update_type: major
risk: low                             # one app restart (~1 min), same app version, no schema change; removes a service that serves nothing, adds probes
est_duration_min: 20
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/open-webui
    - statefulset/open-webui            # restarts (chart label in the pod template, two env vars removed, three probes added)
    - deployment/open-webui-redis       # restarts (chart label in the pod template); image unchanged
    - deployment/open-webui-pipelines   # DELETED
    - service/open-webui-pipelines      # DELETED
    - serviceaccount/open-webui-pipelines # DELETED
    - pvc/open-webui-20g                # re-mounted, not changed
    - pvc/open-webui-pipelines-new      # KEPT, becomes unused (never delete it in this plan)
  shared: []
depends_on: []
conflicts_with:
  - redis-fleet-8.12.2                  # same object: its leg 9 edits the same HelmRelease and rolls open-webui-redis
  - flux-oci-chart-sources              # same object: its Stage 5 re-sources and rolls this HelmRelease
  - helm-drift-detection                # its P1 gate allows no other Helm upgrade around it
  - talos-linux-1.14.6                  # rolls the nodes under the RWO volume
  - etcd-timeouts-5000-500              # restarts etcd
  - longhorn-1.13.0                     # swaps the storage engine under pvc/open-webui-20g
  - longhorn-priority-class-critical    # full storage downtime
  - cilium-1.20.6                       # swaps the CNI; the LoadBalancer IP .28 is this plan's probe path
exclusive: false
security_ref: null
capability_change: true                 # the Pipelines server is removed. It is empty today, but the ability to upload pipelines goes away.
rollback_class: git-revert              # no database migration: same app image, same alembic revision before and after (section 1.4)
finding_refs: [F-3cdb3585]              # open-webui: chart 19.3.0 -> 20.2.1 (major)
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/storage-safety.md
generated: "2027-01-01"                 # re-planned in place; first version 2026-12-31 targeted 20.0.0
premises:
  - id: chart-pinned-in-git
    why: The edit replaces exactly this chart pin.
    run: git show origin/main:kubernetes/apps/ai/open-webui/app/helmrelease.yaml | grep -c "^      version. 19\.3\.0$"
    expect_exact: "1"
  - id: pipelines-block-in-git
    why: The edit removes exactly one enabled pipelines block that uses the existing claim.
    run: git show origin/main:kubernetes/apps/ai/open-webui/app/helmrelease.yaml | grep -c -e "^    pipelines.$" -e "existingClaim. open-webui-pipelines-new"
    expect_exact: "2"
  - id: chart-live
    why: The live release must be the version this plan was compared against.
    run: kubectl get helmrelease open-webui -n ai -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}'
    expect_exact: "19.3.0 deployed"
  - id: app-image-unchanged
    why: git-revert is only correct while the app version does not move. Another image means the schema claim must be re-checked.
    run: kubectl get statefulset open-webui -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/open-webui/open-webui:v0.14.3"
  - id: app-ready
    why: Do not start on an unhealthy app.
    run: kubectl get statefulset open-webui -n ai -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: pipelines-claim-not-helm-owned
    why: The claim must carry no Helm release annotation, otherwise removing the subchart could delete it.
    run: kubectl get pvc open-webui-pipelines-new -n ai -o yaml | grep -c "meta.helm.sh/release-name"
    expect_exact: "0"
  - id: pipelines-volume-retained
    why: Second protection for the volume that becomes unused.
    run: kubectl get pv open-webui-pipelines -o jsonpath='{.spec.persistentVolumeReclaimPolicy} {.status.phase}'
    expect_exact: "Retain Bound"
  - id: chart-source-ready
    why: The chart is pulled from this repository; its index was empty for some hours on 2026-12-14.
    run: kubectl get helmrepository open-webui -n flux-system -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
---

# open-webui chart 19.3.0 -> 20.2.1 (removes the bundled Pipelines server, adds probes)

## 1. Summary and why held

Held because it is a chart major. The app does not change: `appVersion` is 0.14.3 in both charts, and this repo pins the image to `v0.14.3`.

20.2.1 is a stable release: GitHub release of 2027-01-01 00:55 UTC (not a prerelease, not a draft), and the newest non-dev version in the
chart index. Between 19.3.0 and 20.2.1 there are three more releases: 20.0.0 (breaking), 20.1.0 and 20.2.0. Two things matter here: the
Pipelines removal (1.1) and the new probes (1.6).

### 1.1 The breaking change (20.0.0)

Chart changelog, v20.0.0, verbatim:

> Removed the Pipelines subchart from the chart. [...] The `pipelines.*` values and the bundled Pipelines subchart are gone. Remove
> `pipelines.*` keys from your values and uninstall the released Pipelines subchart resources if you had `pipelines.enabled: true`.

**This repo has `pipelines.enabled: true`, so the upgrade deletes a running service.** A plain version bump would delete it too, without
any error: chart 20 ignores the leftover `pipelines:` values.

### 1.2 What changes here (19.3.0 and 20.2.1 rendered with the repo values, 2027-01-01)

| Object | Change |
|---|---|
| `deployment`, `service`, `serviceaccount` `open-webui-pipelines` | deleted |
| `statefulset/open-webui` | chart label; env `OPENAI_API_BASE_URL` and `OPENAI_API_KEY` removed; liveness, readiness and startup probe added; restarts |
| `deployment/open-webui-redis` | chart label only; restarts |
| `service/open-webui`, `service/open-webui-redis`, `serviceaccount/open-webui-sa` | chart label only |

Authentication, the HTTPRoute, the LoadBalancer IP and the data volume do not change. Chart tarball 20.2.1 has sha256
`515f8aba48b80eeb95eda0e7df49eff2413e1696c2621b22bfe613bdb944cbbb`, equal to the digest in the repository index.

### 1.3 Pipelines is unused (measured live 2026-12-31; empty directory and empty model list measured again 2027-01-01)

- `/app/pipelines` holds only `lost+found`. No pipeline is installed.
- `GET /models` on the server returns `{"data":[],"object":"list","pipelines":true}`.
- Its log holds only `GET /models` calls (23), 21 of them from the current Open WebUI pod IP.
- The Open WebUI function `n8n_pipe` is NOT a pipeline of this server. It lives in the app database and has no reference to Pipelines.

So no working feature is lost, but the option to add pipelines is. That is why `capability_change` is `true`, and **the operator GO is the
decision to drop Pipelines**. If the operator wants to keep it, do not run this plan: it needs a re-plan with the standalone chart
`oci://ghcr.io/open-webui/helm-charts/pipelines` (0.12.2). That needs two commits, because Helm refuses to create objects that another
release still owns.

### 1.4 Rollback class: git-revert

- Same image before and after, so no new alembic revision can run. Live revision: `a8c3e5f2d917`. Section 4 checks that it did not move.
- The removed env vars do not reach the database. The app only seeds config keys that do not exist (`Config.seed_defaults`: "Existing DB
  values take precedence over defaults"), and all `openai.*` keys exist.
- The env URL was already dead: it points to `open-webui-pipelines.ai.svc.example.com`, which does not resolve. The app reaches Pipelines
  through a connection stored in its database, `http://open-webui-pipelines.ai.svc.cluster.local:9099`.

No backup gate is needed for this class. Section 2 still checks that last night's volume backup exists.

### 1.5 After the upgrade: one dead connection in the app

The stored Pipelines connection stays enabled and then points to nothing. The app logs `Connection error` at each model list refresh and
continues with the other connections (`send_get_request` returns `None`, the merge skips it). The name lookup fails in 0.06 s, so the list
does not get slower. Step 5 turns the connection off.

### 1.6 What 20.1.0, 20.2.0 and 20.2.1 add

| Chart | Change | Effect here |
|---|---|---|
| 20.1.0 | templating in `podAnnotations` and `extraInitContainers`; optional `replicas` | none, same render |
| 20.2.0 | default probes: liveness `/health`, readiness and startup `/ready` | **new for this app, see below** |
| 20.2.1 | no duplicate env vars for the terminals subchart and `WEBUI_URL` | none: terminals is off, `WEBUI_URL` is set once |

The app has no probes today. Measured on the live pod (2026-12-24 start, 2027-01-01 calls, last 7 days of metrics):

- **Startup:** the container was ready for requests about 35 s after its start. The startup probe allows 300 s (30 x 10 s).
- **Answer time:** `/health` and `/ready` both return 200 in less than 0.1 s. The probe timeout is 5 s.
- **CPU limit 500m:** the highest 5-minute average was 16m, with 1.2 % throttled periods. The limit is no problem for the probes.
- **Redis:** `/ready` also pings the database and Redis. Redis down for about 30 s now makes the app "not ready", and it disappears from the
  service until Redis is back. It does not restart, because liveness uses only `/health`. Before, the app stayed reachable without Redis.
- **Rollback:** the StatefulSet uses `OrderedReady`. A pod that never gets ready can block the revert. Section 5 has the extra step.

Keep the default probes. No values change is needed for them.

## 2. Pre-checks

Run from the repo root. STOP if one fails.

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py open-webui-20.0.0 --require-premises` prints PASS.
2. The manifest has no local change: `git status --short -- kubernetes/apps/ai/open-webui` prints nothing.
3. Pipelines is still empty. The first command must print only `lost+found`. The second must print `"data":[]`.
   Anything else means somebody uses it: STOP and ask the operator.
```bash
kubectl exec -n ai deploy/open-webui-pipelines -- ls -A /app/pipelines
kubectl exec -i -n ai open-webui-0 -c open-webui -- python3 -I - <<'E'
import urllib.request
r = urllib.request.Request("http://open-webui-pipelines.ai.svc.cluster.local:9099/models", headers={"Authorization": "Bearer 0p3n-w3bu!"})
print(urllib.request.urlopen(r, timeout=10).read().decode())
E
```
   (The key is the public chart default.)
4. The data volume was backed up in the last 26 hours:
   `kubectl get volumes.longhorn.io open-webui-20g -n storage -o jsonpath='{.status.robustness} {.status.lastBackupAt}{"\n"}'` prints
   `healthy` and a recent time (2026-12-30T23:09:58Z when written). If the time looks old, check the newest Backup object (`docs/sops/backup.md`).
5. Save the baseline of the app data (read-only):
```bash
cat > /tmp/owui20-snap.py <<'E'
import sqlite3, json, hashlib, os
c = sqlite3.connect("file:/app/backend/data/webui.db?mode=ro", uri=True)
one = lambda q: c.execute(q).fetchone()[0]
cfg = dict(c.execute("select key, value from config"))
conn = {k: v for k, v in cfg.items() if k.startswith(("openai.", "ollama.", "audio.tts.", "audio.stt."))}
print("alembic", one("select version_num from alembic_version"))
print("connections_sha", hashlib.sha256(json.dumps(conn, sort_keys=True).encode()).hexdigest()[:16], "keys", len(conn))
print("n8n_pipe_active", one("select count(*) from function where id='n8n_pipe' and is_active=1"))
print("users", one("select count(*) from user"))
print("chats", one("select count(*) from chat"))
print("openai_env", "set" if os.environ.get("OPENAI_API_BASE_URL") else "unset")
E
kubectl exec -i -n ai open-webui-0 -c open-webui -- python3 -I - < /tmp/owui20-snap.py | tee /tmp/owui20-before
```
   Values on 2026-12-31: `alembic a8c3e5f2d917`, `connections_sha c0029d3613ddaf1f keys 38`, `n8n_pipe_active 1`, `users 3`, `chats 140`,
   `openai_env set`. Measured again on 2027-01-01: the same values.

## 3. Steps

1. Tell the users that Open WebUI is away for about 2 minutes.
2. Edit the manifest. The script stops if the file is not as expected.
```bash
cat > /tmp/owui20-edit.py <<'E'
import sys
p = sys.argv[1]
t = open(p).read()
def once(t, a, b):
    assert t.count(a) == 1, (t.count(a), a)
    return t.replace(a, b)
t = once(t, "      version: 19.3.0\n", "      version: 20.2.1\n")
s, e = "    pipelines:\n", "    # -- A list of Ollama API endpoints."
assert t.count(s) == 1 and t.count(e) == 1
i, j = t.index(s), t.index(e)
assert 0 < j - i < 2500 and "open-webui-pipelines-new" in t[i:j]
t = t[:i] + t[j:]
old = [l for l in t.splitlines(True) if l.startswith("    # -- OpenAI base API URL to use. Defaults to the Pipelines")]
assert len(old) == 1
t = once(t, old[0], '    # Keep this EMPTY and keep the key: without it chart 20 sets OPENAI_API_BASE_URL=https://api.openai.com/v1\n    # plus a placeholder key. The live connections are in the app database (Admin Settings > Connections).\n')
assert t.count('    openaiBaseApiUrl: ""\n') == 1
open(p, "w").write(t)
E
F=kubernetes/apps/ai/open-webui/app/helmrelease.yaml
python3 -I /tmp/owui20-edit.py $F && git diff --stat -- $F
```
   Dry-tested on a copy (2027-01-01): version line changed, 34 lines of the `pipelines:` block removed, one comment line replaced by two. Keep
   `openaiBaseApiUrl: ""`. Without this key the chart points the app at `https://api.openai.com/v1` with a placeholder key.
3. Render check. It must print `RENDER_OK`:
```bash
yq '.spec.values' $F > /tmp/owui20-values.yaml
helm template open-webui open-webui --repo https://helm.openwebui.com/ --version 20.2.1 -n ai -f /tmp/owui20-values.yaml > /tmp/owui20-render.yaml \
  && [ "$(grep -c '^kind: ' /tmp/owui20-render.yaml)" = 5 ] && ! grep -qE 'OPENAI_API|open-webui-pipelines' /tmp/owui20-render.yaml \
  && grep -q 'claimName: open-webui-20g' /tmp/owui20-render.yaml && [ "$(grep -cE '^ +(liveness|readiness|startup)Probe:' /tmp/owui20-render.yaml)" = 3 ] && echo RENDER_OK || echo RENDER_BAD_STOP
```
4. Commit and push. Flux applies the change.
```bash
git commit --only $F -m 'feat(open-webui)!: chart 19.3.0 -> 20.2.1, drop the unused Pipelines server (plan open-webui-20.0.0)'
git log -1 --format=%s && git show --stat HEAD      # must be this subject and only this file
git push
```
   Wait up to 10 minutes until
   `kubectl get helmrelease open-webui -n ai -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}{"\n"}'`
   prints `20.2.1 deployed`. Then run section 4. Helm waits for the pod to be ready, so this can take some minutes. If it prints
   `20.2.1 failed`, go to section 5.
5. Only after section 4 passed: turn off the dead connection. In the app as admin, open Admin Settings > Connections > OpenAI API and
   switch OFF `http://open-webui-pipelines.ai.svc.cluster.local:9099`. **Switch it off, do not delete it:** the per-connection settings are
   stored by position. This setting is only in the app database and has no GitOps path. If no admin session is available, leave it and
   report it. The upgrade is still good.

**Do not delete `pvc/open-webui-pipelines-new` or its volume.** The rollback needs it. Its removal is a separate operator decision.

## 4. Verification

"Ready" now means that `/ready` answered 200 (startup done, database and Redis reachable). The gates below still read the app itself.

1. Removed objects. Must print `0` (it printed 3 before the change):
   `kubectl get deploy,svc,sa -n ai -l app.kubernetes.io/component=pipelines -o name | wc -l`
2. The unused claim still exists: `kubectl get pvc open-webui-pipelines-new -n ai -o jsonpath='{.status.phase}{"\n"}'` prints `Bound`.
3. The new pod runs. Must print `open-webui-20.2.1 ghcr.io/open-webui/open-webui:v0.14.3`; an old pod prints `open-webui-19.3.0`:
   `kubectl get pod open-webui-0 -n ai -o jsonpath='{.metadata.labels.helm\.sh/chart} {.spec.containers[0].image}{"\n"}'`
4. The app is ready, startup work and database included. Until then the connection fails, because the pod is not in the service yet. Must print `READY_OK`:
```bash
ok=0; for i in $(seq 1 30); do [ "$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://192.168.55.28/ready)" = 200 ] && { ok=1; break; }; sleep 10; done
[ $ok = 1 ] && echo READY_OK || echo READY_FAIL
```
5. The data is unchanged. Must print `DATA_OK`:
```bash
kubectl exec -i -n ai open-webui-0 -c open-webui -- python3 -I - < /tmp/owui20-snap.py | tee /tmp/owui20-after
python3 - <<'E'
r = lambda p: dict(l.strip().split(" ", 1) for l in open(p))
b, a = r("/tmp/owui20-before"), r("/tmp/owui20-after")
bad = [k for k in ("alembic", "connections_sha", "n8n_pipe_active") if a.get(k) != b[k]]
bad += [k for k in ("users", "chats") if int(a.get(k, 0)) < int(b[k])]
bad += ["openai_env"] if a.get("openai_env") != "unset" else []
print("DATA_OK" if not bad else f"DATA_FAIL {bad}")
E
```
   CONTENTS ASSERTION: chats, users, the schema revision and all stored model and speech connections are the same as before — measured by
   `/tmp/owui20-snap.py` in the pod, compared to `/tmp/owui20-before`. An empty or new database fails it.
   If only `connections_sha` differs, first ask if an admin changed a connection during the window.
6. Models are reachable from the app pod. Must list `gemma4:26b-mlx`:
```bash
kubectl exec -i -n ai open-webui-0 -c open-webui -- python3 -I - <<'E'
import json, urllib.request
print(sorted(m["name"] for m in json.load(urllib.request.urlopen("http://ollama-toolfix.ai.svc.cluster.local/api/tags", timeout=10))["models"]))
E
```
7. Websocket through Redis. Must print 1 or more (2 before the change; 0 means the app did not reconnect):
   `kubectl exec -n ai deploy/open-webui-redis -- redis-cli client list | grep -c cmd=subscribe`
8. In the browser, through the public address: an existing chat opens, `gemma4:26b-mlx` is in the model list and answers a short message.
9. Metrics, 15 minutes after the push:
   - CONTROL: metric kube_statefulset_status_replicas_ready — `{namespace="ai",statefulset="open-webui"}` is 1. An empty result is a FAIL.
   - CONTROL: metric kube_pod_container_status_restarts_total — `{namespace="ai",pod=~"open-webui-(0|redis-.*)"}` is 0 for the new pods.
     An empty result is a FAIL. A crash loop, or a liveness probe that kills the app, shows 1 or more.
10. The probes are set and the pod is stable, 15 minutes after the push. Must print `/health /ready /ready true 0`
    (chart 19.3.0 prints no paths; a failing readiness probe prints `false`):
    `kubectl get pod open-webui-0 -n ai -o jsonpath='{.spec.containers[0].livenessProbe.httpGet.path} {.spec.containers[0].readinessProbe.httpGet.path} {.spec.containers[0].startupProbe.httpGet.path} {.status.containerStatuses[0].ready} {.status.containerStatuses[0].restartCount}{"\n"}'`

## 5. Rollback

Use it if the release failed in step 4, or if gate 3, 4, 5, 6, 8 or 10 fails, and one `kubectl logs open-webui-0 -n ai` read shows no cause outside this change.

```bash
git revert --no-edit <commit of step 4> && git show --stat HEAD && git push
```

**If the old pod blocks the revert:** Kubernetes can keep a pod that never got ready, even after the template is reverted. Check this about
3 minutes after the push:

```bash
kubectl get pod open-webui-0 -n ai -o jsonpath='{.metadata.labels.helm\.sh/chart} {.status.containerStatuses[0].ready}{"\n"}'
kubectl get statefulset open-webui -n ai -o jsonpath='{.spec.template.metadata.labels.helm\.sh/chart}{"\n"}'
```

Only if the StatefulSet prints `open-webui-19.3.0` and the pod still prints `open-webui-20.2.1 false`, delete the pod once:
`kubectl delete pod open-webui-0 -n ai`. The StatefulSet creates it again from the reverted template. The data volume is not touched.

Chart 19.3.0 creates the three Pipelines objects again on the kept claim. The database needs no restore, because the app version never
changed. The cluster is back when all of these are true:

- the command in step 4 prints `19.3.0 deployed`;
- `kubectl rollout status deploy/open-webui-pipelines -n ai --timeout=5m` succeeds;
- gate 4 prints `READY_OK`;
- the snapshot script prints the same values as `/tmp/owui20-before`, with `openai_env set`.

If step 5 was done, switch the connection on again.

If the snapshot shows missing data, STOP. A revert does not repair that. Keep the app as it is and restore volume `open-webui-20g` from the
Longhorn backup in pre-check 4 (`docs/sops/backup.md`) with the operator.

## 6. Interference notes

- **redis-fleet-8.12.2:** its leg 9 changes the redis image in the same file. Both orders work, but not in the same window. Coverage asks
  that the redis image moves together with this chart; that plan already owns it, so this plan leaves the tag at `8.12.0-alpine`.
  If this plan runs first, a Redis roll can make `open-webui-0` "not ready" for a short time (1.6). It must not restart the app.
- **flux-oci-chart-sources:** if this plan runs first, its open-webui row must read 20.2.1. That tag exists in the OCI registry (checked 2027-01-01).
- **Renovate PR #808** proposes the same version. Do not merge it: it would delete Pipelines without the checks of this plan and leave the
  dead `pipelines:` values in the file.
- **phonon-tts-0.10.1, envoy-gateway-1.10.1:** no conflict. Do not run them during section 4, because gate 8 uses the public gateway.
- Nothing else calls the Pipelines service: no other manifest in the repo names it.
- The next sweeps can show `open-webui-pipelines` as an unused claim or a detached volume. That is expected.
- The accepted findings F-2e19f5c7 and F-5f22d88b belong to the removed image. They should disappear with the next security sweep.
- `docs/sops/longhorn-rwo-multi-attach.md` names the `pipelines` block of this HelmRelease as an example. Correct that line after the run.
