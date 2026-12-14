---
plan_id: float-tag-pinning                # id kept on the 2026-12-14 re-plan (other plans, windows and
                                          # findings resolve by it); the content is now Batch O only.
component: oc8
pr: null                                  # No Renovate PR is possible for a floating tag: that IS the
                                          # defect. After the pin, Renovate sees 2.11.4 / 7.4.7-alpine and
                                          # can propose newer tags (drift becomes visible).
kind: config
current: "caddy:2 (running v2.11.4 @sha256:13ba145c…) + redis:7-alpine (running 7.4.7 @sha256:ee64a64e…)"
target: "caddy:2.11.4@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017 + redis:7.4.7-alpine@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba"
                                          # OPTION A (byte-neutral), chosen on purpose; see section 1.2.
                                          # Both are the OCI image INDEX digests the pods run today
                                          # (imageID read live 2026-12-14), and both answer registry-1
                                          # HEAD 200 with an amd64/linux entry.
update_type: hardening                    # drift visibility; no version moves (byte-neutral by construction)
risk: low                                 # Two single-replica, stateless Deployments re-created on the SAME
                                          # bytes. No volume except a ConfigMap and emptyDirs. The redis roll
                                          # empties two Redis Streams that are gated idle first (section 3.0).
                                          # The workers crash-restart once on the empty redis; that is
                                          # pre-existing oc8 behaviour (section 1.3), and G3 gates the reconnect.
est_duration_min: 30                      # pre-checks ~8 (incl. the chart clone + helm template), edit/commit/
                                          # push ~3, Flux apply + 2 rollouts ~5, gates ~8 (incl. the 5 min G5
                                          # soak), slack ~6
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/oc8                     # values.images.{caddy,redis}.tag only; chart revision unchanged
    - deployment/oc8-caddy                # pod template image string changes -> 1 rollout
    - deployment/oc8-redis                # pod template image string changes -> 1 rollout (in-memory streams emptied)
    - configmap/oc8-caddy                 # the Caddyfile, re-mounted by the new caddy pod; NOT modified
  shared: []                              # oc8-redis serves oc8 alone (CLIENT LIST 2026-12-14: oc8-worker and
                                          # oc8-ingestion-worker only). Gates READ Prometheus (G4) but do not
                                          # perturb it; that coupling is declared in conflicts_with below.
depends_on: []
conflicts_with:
  - pgvector-fleet-1.0.0                  # its stage 1 restarts the shared postgresql that oc8 uses. Same-night
                                          # oc8 gates (worker restarts, G3 reconnect) would be unattributable. Lists
                                          # this plan already.
  - flux-fleet-0.65.0                     # moves helm-controller, which applies the oc8 HelmRelease this plan edits.
                                          # Lists this plan already.
  - kube-prometheus-stack-94.7.1          # G4 reads kube_pod_container_info / kube_pod_container_status_restarts_total
                                          # from kube-state-metrics, which that plan replaces. NOT yet reciprocal:
                                          # its comment still says this plan has no Prometheus read (true of the old
                                          # Batch M text only). Its side needs to add this plan.
exclusive: false
security_ref: null                        # floating-tag hygiene, not a CVE-driven change: the pin keeps today's
                                          # bytes. The image CVE posture stays on the finding records.
finding_refs: [F-eed33ead, F-8235bf54]    # the two OPEN floating-tag findings: caddy:2 (F-eed33ead) and
                                          # redis:7-alpine (F-8235bf54, open, last_seen 2026-12-14; the re-plan
                                          # brief said none existed, the DB says otherwise). F-aa4d1184 (pg15 init)
                                          # dropped: resolved 2026-10-23 by e647d4cc.
capability_change: false                  # same bytes, same config; only the image reference text changes
rollback_class: git-revert                # see section 5 for what a revert actually resolves to
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "nightly:2026-12-22"   # 2026-12-14 final scheduler: nightly, AUTO-NIGHT low-risk pre-approved; spread one plan per night (window-scheduler dry-run would have packed 3 into 12-15)
generated: "2026-12-14"                   # re-planned in place 2026-12-14 (Batch O). The Batch M body (makemkv) is gone.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/longhorn-rwo-multi-attach.md   # checked, N/A: neither Deployment mounts a PVC (premises 6 and 7)
premises:
  - id: caddy-spec-still-floats
    why: "The pin replaces exactly this reference. If the Deployment already moved, the edit below is stale."
    run: kubectl get deploy oc8-caddy -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "caddy:2"
  - id: redis-spec-still-floats
    why: "Same for redis."
    run: kubectl get deploy oc8-redis -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "redis:7-alpine"
  - id: caddy-running-digest
    why: "The pin is byte-neutral ONLY if the running pod's imageID is exactly this digest. Exactly one pod: two entries (a rollout in flight) fail."
    run: kubectl get pod -n ai -l app.kubernetes.io/instance=oc8,app.kubernetes.io/component=caddy -o jsonpath='{.items[*].status.containerStatuses[0].imageID}'
    expect_exact: "docker.io/library/caddy@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017"
  - id: redis-running-digest
    why: "Same for redis."
    run: kubectl get pod -n ai -l app.kubernetes.io/instance=oc8,app.kubernetes.io/component=redis -o jsonpath='{.items[*].status.containerStatuses[0].imageID}'
    expect_exact: "docker.io/library/redis@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba"
  - id: oc8-hr-ready
    why: "A HelmRelease that is already failing would make the post-push Ready gate unattributable."
    run: kubectl get helmrelease oc8 -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: caddy-volumes-no-pvc
    why: "RollingUpdate + replicas 1 is only safe without an RWO PVC (Multi-Attach). caddy mounts the Caddyfile ConfigMap and two emptyDirs; a PVC entry would change this string."
    run: "kubectl get deploy oc8-caddy -n ai -o jsonpath='{range .spec.template.spec.volumes[*]}{.name}={.configMap.name}{.emptyDir}{\" \"}{end}'"
    expect_exact: "caddyfile=oc8-caddy data={} config={}"
  - id: redis-no-volumes
    why: "redis has no volume at all, so its data is in memory only (section 1.3). Any volume added later prints after the colon and fails this."
    run: kubectl get deploy oc8-redis -n ai -o jsonpath='{.spec.template.spec.containers[0].name}:{.spec.template.spec.volumes}'
    expect_exact: "redis:"
---

# Pin the last two floating image tags (Batch O: oc8 caddy + redis), byte-neutral

## 1. Summary & why held

### 1.1 What changes

The edit touches two values in `kubernetes/apps/ai/oc8/app/helmrelease.yaml`, both under
`spec.values.images`:

| Site | Today | After |
|---|---|---|
| `images.caddy.tag` (line ~325) | `"2"` | `2.11.4@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017` |
| `images.redis.tag` (line ~321) | `7-alpine` | `7.4.7-alpine@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba` |

These are the last floating references in the cluster. A live scan on 2026-12-14 covered every
Deployment, StatefulSet, DaemonSet and CronJob (397 containers, initContainers included). It
used the sweep's own `_is_mutable_tag_ref` from `runbooks/security-check.py` and found exactly
`ai/oc8-caddy caddy:2` and `ai/oc8-redis redis:7-alpine`. This batch therefore ends the
programme. Retire the plan normally when it is done (section 7).

**No Renovate PR held it.** A floating tag never produces one, because Renovate's helm-values
manager needs a version-shaped tag to diff. The work comes from two open floating-tag findings,
F-eed33ead (caddy) and F-8235bf54 (redis). The detail stays on those records.

**Why it is not trivial:** the redis roll empties oc8's job queue (section 1.3). The plan gates
that queue idle before the push, and gates the consumers' reconnect after it.

### 1.2 Option A (byte-neutral) chosen over option B (patch to 2.11.9 / 7.4.12-alpine)

Docker Hub rebuilt both official images in place. No tag points at the running digests any more
(measured 2026-12-14 via the Hub tags API):

| Tag | Digest today | Running digest |
|---|---|---|
| `caddy:2.11.4` | `sha256:0c994536…` | `sha256:13ba145c…` |
| `caddy:2` = `caddy:2.11.9` | `sha256:ba5419d5…` | |
| `redis:7.4.7-alpine` | `sha256:02f2cc48…` | `sha256:ee64a64e…` |
| `redis:7-alpine` = `redis:7.4-alpine` = `redis:7.4.12-alpine` | `sha256:7f7d30b7…` | |

**Option A pins the bytes that already run.** The tag text records the version those bytes
report (`caddy version` → `v2.11.4`, `redis-server --version` → `v=7.4.7`, both read in the pods
2026-12-14). The `@sha256` decides what is pulled. Option B would also move versions, and the
caddy leg crosses upstream breaking changes. Quoted from the caddyserver/caddy release notes:

- **v2.11.6:** "Request headers are limited to 16 KiB by default … Requests with larger headers
  … will now get `431`".
- **v2.11.6:** "New 1-minute idle read/write timeouts by default. If a request body read or a
  response write stalls … the connection is aborted".
- **v2.11.6:** "Request header fields containing `.` are now dropped".
- **v2.11.8:** "Requests with an invalid or dots-only host … are rejected with `400`" and
  "Stricter config validation".

oc8 puts JWT/OAuth traffic and hour-long agent runs (HTTPRoute timeout 3600s) through this caddy.
Those behaviour changes need their own plan and their own verification. They should not ride
inside a hygiene pin. With option A, the pin ships alone at low risk, and the version move then
surfaces through the normal paths (section 7.2).

Option A has a cost: the tag text `2.11.4` no longer matches Docker Hub's current `2.11.4`
digest. A Docker Hub tag→digest lookup therefore CANNOT verify the pin. Section 3.0 checks
pullability by digest instead (registry-1 HEAD, 200 today; a made-up digest returns 404).

### 1.3 Wiring facts (verified live 2026-12-14)

- HelmRelease `ai/oc8` is Ready=True. Its chart comes from GitRepository `flux-system/oc8`, tag
  `oc8home-2026.09.17` (rev `19b92d19`), with `reconcileStrategy: Revision`. The release's values
  are chart defaults, then Secret `oc8-values` (it carries only `secrets.{jwtSecret,secretKek,
  postgresPassword}`, key names read with values suppressed), then the inline values.
  Post-renderers patch only backend/worker/scheduler/ingestion-worker and the sessions PVC, never
  caddy or redis.
- The chart templates render `image: {{ .Values.images.caddy.repository }}:{{ .Values.images.caddy.tag }}`
  (and the same for redis). No template has a `checksum/` or values-hash annotation. A values
  change therefore re-rolls only the pod templates whose rendered text changes.
  **`helm template` proof (2026-12-14):** the chart was rendered at `oc8home-2026.09.17` with the
  real inline values plus dummy `secrets.*`. The secrets feed only the generated Secret, which is
  excluded from the diff. Before vs after differs in exactly two lines:
  `image: caddy:2` → `image: caddy:2.11.4@sha256:13ba…` and `image: redis:7-alpine` →
  `image: redis:7.4.7-alpine@sha256:ee64…`. Everything else stays the same: oc8-backend,
  oc8-worker, oc8-scheduler, oc8-ingestion-worker, oc8-frontend, the ConfigMap and the Services.
  The "before" render also equals the live `helm get manifest` for oc8-caddy, oc8-redis and
  ConfigMap oc8-caddy, apart from the Flux-added metadata labels. **Backend, worker, scheduler and
  ingestion-worker do NOT roll from the pin.** The worker and ingestion-worker do restart
  themselves because redis empties (next bullet).
- `oc8-caddy` and `oc8-redis` both use RollingUpdate with replicas 1 (25%/25% → surge 1,
  unavailable 0). Both run on k8s-nuc14-03. caddy mounts ConfigMap `oc8-caddy` plus two emptyDirs.
  redis mounts nothing, so there is no RWO / Multi-Attach risk.
- **redis is oc8's durable-run queue, kept in memory only.** oc8 `runtime/queue.py` holds two
  Redis Streams with consumer groups: `oc8:runs:stream`/`workers` and
  `oc8:ingestion:stream`/`ingest`. A new redis pod starts empty. The workers cache "group exists"
  per process, so their next `XAUTOCLAIM`/`XREADGROUP` hits `NOGROUP`. That error is uncaught in
  `run_worker`, so the worker and ingestion-worker containers exit and restart. On start they
  re-create their groups (`XGROUP CREATE … id=0 MKSTREAM`). This is today's behaviour on every
  redis restart, not a new one: `oc8-worker` restartCount is 12 and `oc8-ingestion-worker` is 6,
  and the previous worker log ends in a redis `TimeoutError` from `claim_stale`. Live
  2026-12-14: both streams have XLEN 0, pending 0 and lag 0, with last-delivered-id `0-0`. No run
  has been queued since the last redis restart. Only the two workers hold redis connections
  (`cmd=xreadgroup`). The backend and the scheduler connect lazily and hold none.
- The oc8 worker code logs nothing when it connects to redis. **A "logs show a successful redis
  reconnect" gate is impossible:** there is no such line to match, and an "absence of errors" gate
  is not acceptable. G3 reads the positive evidence from the redis side instead (section 4).

## 2. Pre-checks

These were measured 2026-12-14 at planning time. Section 3.0 re-runs all of them, each with a
STOP condition.

| Check | Planning-time result | Where re-run |
|---|---|---|
| 7 premises | caddy/redis spec still floating, both running digests as pinned, HR Ready, no PVC on either | 3.0 (a) |
| HEAD file has exactly one `tag: "2"` caddy site and one `tag: 7-alpine` redis site | 1 + 1 (python exact-once on a scratch copy; a second run fails with `got 0`) | 3.1 |
| registry-1 HEAD on both pinned index digests | 200 / 200; all-zero digest → 404 | 3.0 (b) |
| in-pod versions | `v2.11.4 h1:…` / `Redis server v=7.4.7 …` | 3.0 (c) |
| queue idle (both groups: XPENDING 0 and lag 0) | PASS; a non-existent group → `NOGROUP …` → FAIL | 3.0 (d) |
| helm template diff = exactly the 2 image lines | yes (section 1.3) | 3.2 |

Programme history, one line: Batch M (makemkv) ran 2026-09-26 (`ab5a41b3`) and was superseded by
`makemkv-v26.09.2` (`656a896a`). The pg15 wait-for-postgres init was pinned by `e647d4cc`. Nothing
else floats.

## 3. Steps (no reboot; serial; attended or nightly)

State lives in files because separate Bash calls share no variables:

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
mkdir -p "$ST"
```

### 3.0 Premises + pre-checks (read-only; any failure = STOP, do not push)

(a) Premises:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py float-tag-pinning --require-premises || { echo STOP-premises; exit 1; }
```

(b) Both pinned digests are pullable by digest. A reschedule to nuc14-01/02, which have no cache,
must be able to fetch them. This replaces a tag→digest lookup, which cannot work for option A
(section 1.2).

```bash
for spec in caddy:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017 \
            redis:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba; do
  r=${spec%%:*}; d=${spec#*:}
  T=$(curl -fsS "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/$r:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
  code=$(curl -s -o /dev/null -w '%{http_code}' -I -H "Authorization: Bearer $T" \
    -H 'Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json' \
    "https://registry-1.docker.io/v2/library/$r/manifests/sha256:$d")
  echo "$r HEAD $code"; [ "$code" = 200 ] || { echo "STOP-not-pullable-$r"; exit 1; }
done
# PASS: "caddy HEAD 200" and "redis HEAD 200" (2026-12-14). Can fail: an all-zero digest returned 404 (measured).
```

(c) The running binaries are the versions the tag text will claim. kubectl exec is not allowed in
premises, so it runs here:

```bash
kubectl exec -n ai deploy/oc8-caddy -- caddy version | grep -q '^v2\.11\.4 ' && echo caddy-version-ok || { echo STOP-caddy-version; exit 1; }
kubectl exec -n ai deploy/oc8-redis -- redis-server --version | grep -q 'v=7\.4\.7 ' && echo redis-version-ok || { echo STOP-redis-version; exit 1; }
# 2026-12-14: "v2.11.4 h1:XKxk…" / "Redis server v=7.4.7 sha=00000000:0 …". If a rebuilt pod reports another version, re-plan.
```

(d) Write the gate scripts that section 4 uses, then run the idle-queue gate. Every script was
dry-run 2026-12-14 against the live cluster, including its negative control (section 4).

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
cat > "$ST/idle.py" <<'EOF'
import subprocess, sys
def rc(*a):
    p = subprocess.run(["kubectl","exec","-n","ai","deploy/oc8-redis","--","redis-cli",*a], capture_output=True, text=True)
    return p.stdout.strip()
ok = True
for stream, group in (("oc8:runs:stream","workers"), ("oc8:ingestion:stream","ingest")) + tuple((a.split("/")[0],a.split("/")[1]) for a in sys.argv[1:]):
    pend = rc("xpending", stream, group).splitlines()
    info = rc("xinfo", "groups", stream).splitlines()
    kv = {}; cur = None
    for i in range(0, len(info)-1, 2):
        if info[i] == "name": cur = info[i+1]
        if cur and info[i] in ("lag", "pending"): kv[(cur, info[i])] = info[i+1]
    p0 = pend[0] if pend else "<empty>"
    lag = kv.get((group, "lag"), "<missing>")
    print(f"{stream} {group}: xpending={p0!r} lag={lag!r}")
    if p0 != "0" or lag != "0": ok = False
print("IDLE PASS" if ok else "IDLE FAIL"); sys.exit(0 if ok else 1)
EOF
cat > "$ST/g1.py" <<'EOF'
import json, subprocess, sys
st, comp, want_image, want_id = sys.argv[1:5]
old_pod = open(f"{st}/old_pod_{comp}").read().strip()
items = json.loads(subprocess.run(["kubectl","get","pod","-n","ai","-l",f"app.kubernetes.io/instance=oc8,app.kubernetes.io/component={comp}","-o","json"],capture_output=True,text=True,check=True).stdout)["items"]
items = [p for p in items if not p["metadata"].get("deletionTimestamp")]
ok = True
def need(cond, msg):
    global ok
    print(("ok   " if cond else "FAIL ") + msg); ok &= bool(cond)
need(len(items) == 1, f"{comp}: exactly one live pod (got {len(items)})")
if items:
    p = items[0]; name = p["metadata"]["name"]
    spec = p["spec"]["containers"][0]["image"]
    cs = (p["status"].get("containerStatuses") or [{}])[0]
    need(name != old_pod, f"{comp}: pod {name} differs from old pod {old_pod}")
    need(spec == want_image, f"{comp}: spec image {spec} == {want_image}")
    need(cs.get("imageID") == want_id, f"{comp}: imageID {cs.get('imageID')} == {want_id}")
    need(cs.get("ready") is True, f"{comp}: container ready={cs.get('ready')}")
    if ok: open(f"{st}/new_pod_{comp}","w").write(name)
print(f"G1 {comp} " + ("PASS" if ok else "FAIL")); sys.exit(0 if ok else 1)
EOF
cat > "$ST/g2.py" <<'EOF'
import subprocess, sys, re
port = sys.argv[1] if len(sys.argv) > 1 else "80"
def ex(dep, *cmd):
    p = subprocess.run(["kubectl","exec","-n","ai",f"deploy/{dep}","--",*cmd],capture_output=True,text=True)
    return p.stdout + p.stderr
ok = True
def need(cond, msg):
    global ok
    print(("ok   " if cond else "FAIL ") + msg); ok &= bool(cond)
h = ex("oc8-caddy","wget","-S","-O","/dev/null",f"http://127.0.0.1:{port}/health")
b = ex("oc8-caddy","wget","-q","-O","-",f"http://127.0.0.1:{port}/health")
f = ex("oc8-caddy","wget","-S","-O","/dev/null",f"http://127.0.0.1:{port}/")
need(re.search(r"HTTP/1\.1 200", h, re.I), f"caddy :{port}/health status 200 (proxied to oc8-backend)")
need('"status":"ok"' in b.replace(" ",""), f"caddy :{port}/health body is the backend's status ok ({b.strip()[:60]!r})")
need(re.search(r"HTTP/1\.1 200", f, re.I) and re.search(r"content-type:\s*text/html", f, re.I), f"caddy :{port}/ status 200 text/html (proxied to oc8-frontend)")
pong = ex("oc8-redis","redis-cli","ping").strip()
need(pong == "PONG", f"redis ping -> {pong!r}")
if len(sys.argv) > 2 and sys.argv[2] == "--write":
    ex("oc8-redis","redis-cli","set","float-tag-pinning:probe","batch-o","EX","60")
got = ex("oc8-redis","redis-cli","get","float-tag-pinning:probe").strip()
need(got == "batch-o", f"redis set/get round-trip -> {got!r}")
print("G2 " + ("PASS" if ok else "FAIL")); sys.exit(0 if ok else 1)
EOF
cat > "$ST/g3.py" <<'EOF'
import json, subprocess, sys
comps = sys.argv[1:] or ["worker", "ingestion-worker"]
def sh(*a):
    return subprocess.run(list(a), capture_output=True, text=True).stdout
def rc(*a):
    return sh("kubectl","exec","-n","ai","deploy/oc8-redis","--","redis-cli",*a).strip()
pods = json.loads(sh("kubectl","get","pod","-n","ai","-l","app.kubernetes.io/instance=oc8","-o","json"))["items"]
ip = {}
for p in pods:
    if p["metadata"].get("deletionTimestamp"): continue
    c = p["metadata"]["labels"].get("app.kubernetes.io/component")
    ip.setdefault(c, []).append(p["status"].get("podIP"))
clients = rc("client","list").splitlines()
ok = True
for c in comps:
    ips = ip.get(c, [])
    hit = [l for l in clients for i in ips if i and f"addr={i}:" in l and " cmd=xreadgroup" in l]
    print(f"{c} pods={len(ips)} xreadgroup-connections={len(hit)}")
    ok &= len(ips) == 1 and len(hit) >= 1
for stream, group in (("oc8:runs:stream","workers"), ("oc8:ingestion:stream","ingest")):
    info = rc("xinfo","groups",stream).splitlines()
    d = {}; cur = None
    for i in range(0, len(info)-1, 2):
        if info[i] == "name": cur = info[i+1]
        if cur: d[(cur, info[i])] = info[i+1]
    n = d.get((group, "consumers"), "<missing>")
    print(f"{stream} group={group} consumers={n}")
    ok &= n not in ("<missing>", "0")
print("G3 PASS" if ok else "G3 FAIL"); sys.exit(0 if ok else 1)
EOF
cat > "$ST/g4.py" <<'EOF'
import json, sys, urllib.parse, urllib.request
st, port, caddy_id, redis_id = sys.argv[1:5]
def q(expr):
    u = f"http://127.0.0.1:{port}/api/v1/query?" + urllib.parse.urlencode({"query": expr})
    return json.load(urllib.request.urlopen(u, timeout=20))["data"]["result"]
ok = True
for comp, want in (("caddy", caddy_id), ("redis", redis_id)):
    pod = open(f"{st}/new_pod_{comp}").read().strip()
    info = q(f'kube_pod_container_info{{namespace="ai",container="{comp}",image_id="{want}"}}')
    pods = sorted(r["metric"]["pod"] for r in info)
    rs = q(f'kube_pod_container_status_restarts_total{{namespace="ai",container="{comp}",pod="{pod}"}}')
    rv = [r["value"][1] for r in rs]
    good = pods == [pod] and rv == ["0"]
    print(f"{'ok  ' if good else 'FAIL'} {comp}: info-series pods={pods} (want [{pod}]) restarts={rv} (want ['0'])")
    ok &= good
print("G4 " + ("PASS" if ok else "FAIL")); sys.exit(0 if ok else 1)
EOF
python3 "$ST/idle.py" || { echo STOP-queue-not-idle; exit 1; }
# PASS 2026-12-14: both "xpending='0' lag='0'". FAIL = a run or ingestion job is queued or in flight:
# attended -> wait and re-run; unattended -> do not push, report not-run. A redis roll would drop it.
```

(e) Baseline. Record the old pods, the Deployment generations (`rollout status` can green-light
the OLD generation) and the worker restart counts:

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
for c in caddy redis; do
  kubectl get pod -n ai -l app.kubernetes.io/instance=oc8,app.kubernetes.io/component=$c -o jsonpath='{.items[0].metadata.name}' > "$ST/old_pod_$c"
  kubectl get deploy oc8-$c -n ai -o jsonpath='{.metadata.generation}' > "$ST/old_gen_$c"
done
for c in worker ingestion-worker; do
  kubectl get pod -n ai -l app.kubernetes.io/instance=oc8,app.kubernetes.io/component=$c -o jsonpath='{.items[0].metadata.name} {.items[0].status.containerStatuses[0].restartCount}' > "$ST/old_restarts_$c"
done
for f in "$ST"/old_*; do echo "$f: $(cat "$f")"; done     # (BSD head has no -v)
```

### 3.1 Edit (python, exact-once; dry-tested 2026-12-14 on a scratch copy; a second run fails loudly with `got 0`)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
python3 - kubernetes/apps/ai/oc8/app/helmrelease.yaml <<'EOF'
import sys
path = sys.argv[1]
EDITS = (
    ('      redis:\n        repository: redis\n        tag: 7-alpine\n',
     '      redis:\n        repository: redis\n        tag: 7.4.7-alpine@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba\n'),
    ('      caddy:\n        repository: caddy\n        tag: "2"\n',
     '      caddy:\n        repository: caddy\n        tag: 2.11.4@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017\n'),
)
s = open(path).read()
for old, new in EDITS:
    n = s.count(old)
    assert n == 1, f"expected exactly 1 match, got {n}: {old!r}"
    s = s.replace(old, new)
assert 'tag: 7-alpine' not in s and 'tag: "2"\n' not in s
open(path, "w").write(s)
print("OK pinned caddy + redis")
EOF
git diff -U0 -- kubernetes/apps/ai/oc8/app/helmrelease.yaml
```

Expected diff. This is the dry-run output on the scratch copy, 2026-12-14, with the option-A
values substituted:

```
-        tag: 7-alpine
+        tag: 7.4.7-alpine@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba
-        tag: "2"
+        tag: 2.11.4@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017
```

### 3.2 Prove the render: only the two image lines move (STOP if anything else differs)

The chart is cloned at the tag the GitRepository pins, which is read live rather than assumed.
The real inline values are used, and the Secret is replaced by dummy `secrets.*`: those keys feed
only the generated Secret, which is the one object never compared here.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
TAG=$(kubectl get gitrepository oc8 -n flux-system -o jsonpath='{.spec.ref.tag}'); echo "chart tag $TAG"   # 2026-12-14: oc8home-2026.09.17
rm -rf "$ST/oc8" && git clone -q --depth 1 --branch "$TAG" https://github.com/nachtschatt3n/oc8 "$ST/oc8"
printf 'secrets:\n  jwtSecret: dummy\n  secretKek: dummy\n  postgresPassword: dummy\n' > "$ST/dummy-secret.yaml"   # placeholder values, offline helm render only
git show HEAD:kubernetes/apps/ai/oc8/app/helmrelease.yaml > "$ST/hr-before.yaml"
cp kubernetes/apps/ai/oc8/app/helmrelease.yaml "$ST/hr-after.yaml"
for w in before after; do
  python3 -c "import sys,yaml; yaml.safe_dump(yaml.safe_load(open(sys.argv[1]))['spec']['values'], open(sys.argv[2],'w'))" "$ST/hr-$w.yaml" "$ST/values-$w.yaml"
  helm template oc8 "$ST/oc8/deploy/helm/oc8" -n ai -f "$ST/dummy-secret.yaml" -f "$ST/values-$w.yaml" > "$ST/render-$w.yaml" || { echo STOP-render; exit 1; }
done
diff "$ST/render-before.yaml" "$ST/render-after.yaml" > "$ST/render.diff"
cat "$ST/render.diff"
[ "$(grep -c '^[<>]' "$ST/render.diff")" = 4 ] \
  && grep -q '^> *image: caddy:2.11.4@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017$' "$ST/render.diff" \
  && grep -q '^> *image: redis:7.4.7-alpine@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba$' "$ST/render.diff" \
  && echo RENDER-PASS || { echo STOP-render-diff-not-exactly-two-image-lines; git checkout -- kubernetes/apps/ai/oc8/app/helmrelease.yaml; exit 1; }
```

Planning-time result: 4 changed lines, `image: caddy:2` → pin and `image: redis:7-alpine` → pin.
There was no other change in any Deployment, so backend, worker, scheduler, ingestion-worker and
frontend do not roll. Can fail: if the edit had landed at a non-rendering path, the diff would be
empty (0 lines ≠ 4). If a template hashed the values, every Deployment would show a changed
annotation (more than 4 lines).

### 3.3 Commit + push (shared worktree)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
python3 "$ST/idle.py" || { echo STOP-queue-not-idle; git checkout -- kubernetes/apps/ai/oc8/app/helmrelease.yaml; exit 1; }   # re-check right before the push
MSG="$ST/msg-$(date +%s).txt"
printf '%s\n' "fix(oc8): pin caddy:2 / redis:7-alpine to the running digests (float-tag-pinning Batch O)" "" \
  "Byte-neutral: caddy 2.11.4@sha256:13ba145c, redis 7.4.7-alpine@sha256:ee64a64e are the" \
  "index digests the pods run today. Last two floating refs in the cluster (F-eed33ead, F-8235bf54)." > "$MSG"
git commit --only kubernetes/apps/ai/oc8/app/helmrelease.yaml -F "$MSG"
git show --stat HEAD          # exactly ONE file: kubernetes/apps/ai/oc8/app/helmrelease.yaml
git log -1 --format=%s        # must be the fix(oc8) subject above; amend before push if not
git rev-parse HEAD > "$ST/pin_sha"; date -u +%Y-%m-%dT%H:%M:%SZ > "$ST/merged_at"
git push origin main
```

### 3.4 Wait for Flux to apply (webhook), then for both rollouts

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
PIN=$(cat "$ST/pin_sha")
for i in $(seq 1 30); do
  rev=$(kubectl get kustomization oc8 -n ai -o jsonpath='{.status.lastAppliedRevision}')
  case "$rev" in *"$PIN"*) echo "applied $rev"; break;; esac; sleep 10
done
# Webhook missed after 5 min -> fallback: flux reconcile kustomization oc8 -n ai --with-source
for c in caddy redis; do
  for i in $(seq 1 30); do
    g=$(kubectl get deploy oc8-$c -n ai -o jsonpath='{.metadata.generation}')
    [ "$g" -gt "$(cat "$ST/old_gen_$c")" ] && break; sleep 10
  done
  echo "oc8-$c generation $(cat "$ST/old_gen_$c") -> $g"
  kubectl rollout status deploy/oc8-$c -n ai --timeout=5m
done
kubectl get helmrelease oc8 -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.conditions[?(@.type=="Ready")].message}{"\n"}'   # PASS: True ... upgrade succeeded
```

A generation that does not increase means the change never applied. That is a STOP and a
diagnosis, not a pass.

## 4. Verification (all gates read the NEW pods; each was shown to FAIL on a known-bad input)

CONTENTS ASSERTION: the bytes did not change. Each new pod's `imageID` equals the digest the OLD
pod ran, and its spec image is the pin. Measured by G1 (kubectl) and independently by G4
(kube-state-metrics), compared to the premise values recorded before the push.

CONTENTS ASSERTION: the queue consumers are back on the NEW redis. Both consumer groups exist
with at least one consumer, and both worker pods hold an `XREADGROUP` connection (G3). The
redis set/get round-trip proves the new redis stores data (G2).

CONTROL: metric kube_pod_container_info — G4: exactly one series per container with
`image_id` equal to the pinned digest, and its `pod` label equal to the NEW pod; an empty result
= FAIL.

CONTROL: metric kube_pod_container_status_restarts_total — G4: `0` for each new caddy/redis
pod. G5 checks the worker restart delta.

**G1: pin rendered, pod replaced, same bytes (per Deployment).**

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
python3 "$ST/g1.py" "$ST" caddy 'caddy:2.11.4@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017' docker.io/library/caddy@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017
python3 "$ST/g1.py" "$ST" redis 'redis:7.4.7-alpine@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba' docker.io/library/redis@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba
# PASS: "G1 caddy PASS" and "G1 redis PASS" (each writes $ST/new_pod_<c>)
```

Evidence that G1 can fail, from a 2026-12-14 dry run against the current pods. It printed
`G1 caddy FAIL` / `G1 redis FAIL`, with these lines:

- "pod … differs from old pod" FAILED: the pod was the same one, which is what you see before a
  rollout.
- "spec image caddy:2 == caddy:2.11.4@…" FAILED: this is the shape of a pin that did not render.
- for redis, "imageID …ee64a64e… == …7f7d30b7…" FAILED. The run fed in the current float digest,
  which is what a cold-node pull of `redis:7-alpine` returns today.

Option A expects the NEW imageID to EQUAL the old one. That is the byte-neutrality proof.

**G2: caddy serves both upstreams, redis answers and stores.**

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
python3 "$ST/g2.py" 80 --write          # PASS: 5 "ok" lines + "G2 PASS"
H=$(kubectl get httproute oc8 -n ai -o jsonpath='{.spec.hostnames[0]}')   # read live; never written to the repo
c=$(curl -sk -o /dev/null -w '%{http_code}' --max-time 15 "https://$H/health"); echo "route /health -> $c"; [ "$c" = 200 ] && echo ROUTE-PASS || { echo ROUTE-FAIL; exit 1; }
```

The script checks: `/health` returns status 200 AND the body is the backend's `{"status":"ok",…}`,
so caddy is reverse-proxying to oc8-backend. `/` returns 200 `text/html` (oc8-frontend). redis
`PING` → `PONG`. A key with a 60 s TTL is SET and read back. Can-fail evidence (2026-12-14):

- `g2.py 81` (wrong port) printed `FAIL` on all three caddy lines ("can't connect … Connection
  refused").
- `g2.py 80` without `--write` printed `FAIL redis set/get round-trip -> ''`, so the comparison
  is real. The `--write` SET was not run at planning time because the planner was read-only.
- Through the gateway, `/api/float-tag-pinning-nonexistent` returned 404 → `ROUTE-FAIL`.
- The old `wget … | head -1` form exited 0 on "Connection refused". That is why the script reads
  the full output and matches on content.

**G3: the queue consumers reconnected to the NEW redis (positive evidence only).** Wait 60 s
after G1 for the worker restarts (section 1.3), then:

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
for i in 1 2 3 4 5 6; do python3 "$ST/g3.py" && break; sleep 30; done
# PASS: "worker pods=1 xreadgroup-connections>=1", "ingestion-worker pods=1 xreadgroup-connections>=1",
#       both groups consumers>=1, "G3 PASS". 3 minutes without PASS = FAIL.
```

Can-fail evidence (2026-12-14): `g3.py caddy` (caddy holds no redis connection) printed
`xreadgroup-connections=0` → `G3 FAIL`. On an empty redis before any worker reconnects,
`XINFO GROUPS` returns `ERR no such key` (measured on a non-existent stream). The script then
records `consumers=<missing>` → FAIL. The backend and scheduler are NOT gated here. They hold no
redis connection at baseline (CLIENT LIST 2026-12-14), so a gate on them would fail on a healthy
system.

**G4: kube-state-metrics sees the same bytes on the new pods, with no restarts** (the CONTROL
lines above):

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
P=$((20000 + RANDOM % 9999)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 3
python3 "$ST/g4.py" "$ST" $P docker.io/library/caddy@sha256:13ba145cba2f3e28fa801994876e4c086d1b95d5aa2a520a734765ffb6b12017 docker.io/library/redis@sha256:ee64a64eaab618d88051c3ade8f6352d11531fcf79d9a4818b9b183d8c1d18ba
kill $PF 2>/dev/null
# PASS: two "ok" lines + "G4 PASS". KSM lags ~30-60 s: re-run once after 60 s before calling it FAIL.
```

Can-fail evidence (2026-12-14):

- With the current-float digests (`ba5419d5…`, `7f7d30b7…`), the info leg returned `pods=[]` → FAIL.
- Against today's pods (restartCount 1), the restart leg read `['1']` → FAIL.

**G5: stable after 5 minutes.**

```bash
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
sleep 300
for c in caddy redis; do kubectl get pod -n ai "$(cat "$ST/new_pod_$c")" -o jsonpath='{.metadata.name} restarts={.status.containerStatuses[0].restartCount} ready={.status.containerStatuses[0].ready}{"\n"}'; done
# PASS: restarts=0 ready=true for both
for c in worker ingestion-worker; do
  read old_pod old_n < "$ST/old_restarts_$c"
  kubectl get pod -n ai -l app.kubernetes.io/instance=oc8,app.kubernetes.io/component=$c -o jsonpath="{.items[0].metadata.name} {.items[0].status.containerStatuses[0].restartCount} {.items[0].status.containerStatuses[0].ready}{\"\n\"}" \
    | { read pod n ready; echo "$c: $pod restarts $old_n -> $n ready=$ready"; [ "$pod" = "$old_pod" ] && [ $((n - old_n)) -le 2 ] && [ "$ready" = true ] && echo "G5 $c PASS" || echo "G5 $c FAIL"; }
done
kubectl get helmrelease oc8 -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # PASS: True
python3 "$ST/g3.py"   # still PASS after the soak
```

The expected worker delta is +1 each, from the NOGROUP exit described in section 1.3. Up to +2 is
allowed, because a reconnect can race the old pod's endpoint removal. A worker POD NAME change
would mean the Deployment rolled, which section 3.2 proved the pin cannot cause. Investigate it.
G5 is a ceiling; G3 is the floor.

## 5. Rollback

**When to revert:**

- G1 FAILs because the pin did not render or the bytes differ.
- A new caddy/redis pod sits `ImagePullBackOff`/`Pending` for more than 5 min (the digest became
  unpullable).

**When NOT to revert:** G1 PASSes but G2/G3 fail. With G1 PASS the bytes are the same as before,
so the restart is the cause, not the pin. A revert re-rolls both pods AGAIN, and on a cold node it
lands on NEW bytes (next paragraph). Stop and report to the operator instead, with the gate
output and `kubectl logs -n ai deploy/oc8-worker -c worker --tail=50`. Never `kubectl delete`
pods as a repair.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
ST=/private/tmp/claude-501/float-tag-pinning-batch-o
git revert --no-edit "$(cat "$ST/pin_sha")"
git show --stat HEAD; git log -1 --format=%s     # one file, the Revert "fix(oc8): pin caddy:2 / ..." subject
git push origin main
# wait as in 3.4 (Kustomization lastAppliedRevision = the revert sha), then:
for c in caddy redis; do kubectl get pod -n ai -l app.kubernetes.io/instance=oc8,app.kubernetes.io/component=$c -o jsonpath='{.items[*].spec.nodeName} {.items[*].spec.containers[0].image} {.items[*].status.containerStatuses[0].imageID}{"\n"}'; done
```

**What a revert actually resolves to (say this in the execution record).** `git revert` restores
`caddy:2` / `redis:7-alpine`, which are floats, and `pullPolicy: IfNotPresent` applies:

- On k8s-nuc14-03, the node with the cached tags, the kubelet reuses the cached `caddy:2` /
  `redis:7-alpine`, which are today's bytes (`13ba145c…` / `ee64a64e…`).
- On nuc14-01/02 it pulls the CURRENT floats: caddy 2.11.9 `@sha256:ba5419d5…` and redis
  7.4.12-alpine `@sha256:7f7d30b7…`. That is a real version move, including the caddy behaviour
  changes in section 1.2.

After the revert, read the imageIDs above. If either is not the old digest, tell the operator the
app moved versions.

If the pin failed only because a digest stopped being pullable, the revert's float is the only
image available on a cold node anyway. There is no older byte-identical rollback target.

No data is at risk in any branch. Neither Deployment has a PVC. The redis streams are empty by
the 3.0 (d)/3.3 gate. No forward-only step exists.

## 6. Interference notes

- **pgvector-fleet-1.0.0** restarts the shared `databases/postgresql` in its stage 1. Same night:
  oc8 worker restarts and the housekeeping errors (postgres refused) would be unattributable.
  Declared in conflicts_with (reciprocal).
- **flux-fleet-0.65.0** moves the helm-controller that runs this plan's `helm upgrade`. Declared
  (reciprocal).
- **kube-prometheus-stack-94.7.1** replaces kube-state-metrics, the source of both G4 CONTROL
  series. Declared here. Not yet reciprocal: that plan's conflict comment still describes this file
  as having no Prometheus read, which was true of Batch M only.
- **Fixed slots unaffected:** sat-attended:2026-12-19 is full (plex + helm-drift-detection).
  flux-oci-chart-sources (sun 12-20) does not touch the `oc8` GitRepository; it only lists it in a
  premise. longhorn-priority-class-critical (sun 12-27) is exclusive, so nothing can share its slot.
- **Nightly suitability:** risk low, `capability_change: false`, git-revert, no reboot, no HA
  restart. The plan is eligible for the unattended nightly after a ready-for-go review. In an
  unattended run, a non-idle queue in 3.0 (d) / 3.3 is NOT pushed through: it is a not-run.
  A trigger that enqueues an oc8 run in the ~2 min between the 3.3 idle re-check and the redis
  roll loses its stream entry. oc8's own reconcile sweep then closes that run as abandoned
  (`runtime/reconcile.py`). That window is accepted.
- **Repo corrections for other plans (not edited here):**
  - `app-template-5.4.0` still lists `float-tag-pinning` for "media/makemkv (B1)". That
    collision ended with Batch M.
  - `pgvector-fleet-1.0.0` says this plan declares `coredns-1.50.5`. It does not, and did not
    before this re-plan either.
  - `kube-prometheus-stack-94.7.1` should add this plan (see above).

## 7. Close-out and what comes next

### 7.1 Close-out (the programme ends here)

With Batch O done, no floating ref remains, so this plan retires like any other. Set
`status: executed`, then delete the file in the commit that records the execution, per
`runbooks/maintenance/plans/README.md`. F-eed33ead and F-8235bf54 are sweep-owned. Confirm on
the next sweep that both read `resolved`, because their image refs no longer float. If either
is still open, its title has drifted to a new ref: treat that as a finding, not a pass. Recheck
with the live scan in section 1.1, which must print no floating ref.

### 7.2 Later (NOT this plan)

- **caddy 2.11.4 → 2.11.9.** Once pinned, coverage/Renovate can see the gap. The release notes
  carry "Breaking changes" sections in 2.11.6, 2.11.8 and 2.11.9, so expect a HOLD and a plan.
  That plan must verify the items quoted in section 1.2 against oc8's real traffic: the 16 KiB
  header cap with oc8's auth cookies/tokens, the 1-minute idle timeouts on uploads and long agent
  runs, and dot-containing headers.
- **redis 7.4.7 → 7.4.12-alpine.** Held by the `*redis*` deny rule in
  `runbooks/auto-update-policy.yaml`. It belongs with the redis fleet planning; `redis-fleet-8.12.2`
  currently scopes oc8-redis out. A redis roll empties oc8's queue every time (section 1.3).
  Whoever plans it needs the same idle gate and the G3 reconnect gate.
- **Digest-only drift.** Docker Hub rebuilds these tags in place. Renovate may therefore also
  propose a same-version digest refresh, e.g. `2.11.4@sha256:0c994536…`. That is a byte change
  and should be reviewed as one.
