---
plan_id: redisinsight-3.12
component: redisinsight
pr: 741                               # Renovate "update redis/redisinsight ( 3.10.2 → 3.12.0 )", OPEN, mergeable, opened
                                      # 2026-12-15T02:40Z. Diff = exactly the one image line (gh pr diff 741, 2026-12-16).
                                      # Its Flate Render Gate FAILED on an UNRELATED newly-failing `HelmRelease ai/open-webui`
                                      # (run 49448675761); Flux Local Diff (helmrelease + kustomization) pass. See §2.3b.
kind: image
current: "3.10.2"                     # MEASURED 2026-12-16: deploy/redisinsight image redis/redisinsight:3.10.2, pod
                                      # redisinsight-f48478649-qcvx7 1/1 restarts 0, imageID
                                      # sha256:2c4684628233e6f3aee1d8279b54cd19f420afb64b8ce6d9cc477919c234373d (= Hub 3.10.2 index)
target: "3.12.0"                      # RESOLVED from the floating `3.12` the coverage lane proposed. Docker Hub 2026-12-16:
                                      # 3.12.0 = 3.12 = latest = index
                                      # sha256:5a3015f1e220c8e3ffe9c4cab0677e118880a885ca584244fcc8c90a74b0e13f, pushed
                                      # 2026-12-14T13:27Z (amd64 sha256:fd11c446afeac60ad23b9755b63b21ca0a057471274781b48eaabf170a6281d4).
                                      # GitHub release 3.12.0: Latest, isPrerelease=false, "General Availability (GA) release".
                                      # Pin the FIXED tag 3.12.0, never `3.12`.
update_type: minor
risk: low                             # admin UI (~330K sqlite of saved connections on a 2Gi Longhorn RWO PVC), internal-only route,
                                      # no dependents. 3.12.0 notes carry NO "Breaking Change" entry; no sqlite migration added
                                      # (compare 3.10.2...3.12.0 touches no redisinsight/api/migration/ path), so revert is clean.
                                      # Held only because the proposed target was a floating series tag (§1.1): near false positive.
est_duration_min: 20                  # backup copy 2, merge+pull 2, reconcile+roll 3, verify 8, slack 5
needs_reboot: false
touches:
  namespaces: [databases]
  resources:                          # every object verified to EXIST live 2026-12-16
    - deployment/redisinsight         # git edit: containers[0].image 3.10.2 -> 3.12.0. ROLLS ONCE (maxSurge 0 / maxUnavailable 1:
                                      # old pod terminates first, no RWO Multi-Attach). initContainer busybox:1.38.0 UNCHANGED.
    - pvc/redisinsight-data           # longhorn (dynamic) volume pvc-a545f6e7-2134-4b43-98b5-f0e8a3c1fe69; no schema change in 3.12.0
    - service/redisinsight            # unchanged
    - httproute/redisinsight          # unchanged (envoy-internal, LAN-only)
    - kustomization/redisinsight      # Flux Kustomization (ns databases)
    - "docker.io/redis/redisinsight"
  shared: [monitoring]                # §4.5 reads kube-state-metrics via Prometheus (run-order note vs kube-prometheus-stack-94.7.1,
                                      # not a conflict: attended windows are serial). Restarts nothing shared; the server only opens
                                      # client connections to redis instances it already knows (same as today).
depends_on: []
conflicts_with:                       # checked 2026-12-16 against every non-terminal plan (maintenance-plan.py --open)
  - redis-fleet-8.12.2                # why: rolls redis.databases / tube-archivist-redis / open-webui-redis, the exact three backends the §4.3 CONTENTS gate connects to; mid/just-after that roll a CONNECT_OK drop reads as a 3.12 regression
  - longhorn-priority-class-critical  # why: detaches/re-attaches every Longhorn volume incl. redisinsight-data (swaps the storage layer under this roll)
  - longhorn-1.13.0                   # why: storage-engine upgrade live-migrates every attached volume incl. redisinsight-data
  - talos-linux-1.14.6                # why: node roll evicts the pod mid-gate
  - etcd-timeouts-5000-500            # why: restarts etcd / kube-apiserver; the roll and every kubectl-based gate depend on the apiserver
  - envoy-gateway-1.10.1              # why: swaps the envoy-internal gateway that §4.4 tests through; a 503 there cannot be attributed
  # redis-fleet-8.12.2 is stamped sat-attended:2026-12-19: do NOT run this plan in that window.
  # Not conflicts: kube-prometheus-stack-94.7.1 (shared monitoring only, serial window), float-tag-pinning (ns ai, oc8 only).
exclusive: false
security_ref: F-bd9fa0e6              # OPEN security row on the CURRENT image, accepted under AR-029 as "already on the newest tag".
                                      # That premise is now false (3.12.0 shipped 2026-12-14); this bump is its remedy (bump, never
                                      # rebuild). Detail in DB only: policy-cli finding show F-bd9fa0e6. Whether 3.12.0 clears it is
                                      # measured by the next security sweep.
capability_change: false              # FACT: rendered delta is one image tag; no new route, listener, permission, Secret or exposure.
                                      # Upstream ADDS an opt-in SSH keepalive (off by default, env unset here) and REMOVES the
                                      # deprecated custom-tutorials feature (unused here: /data/custom-tutorials absent, measured).
rollback_class: git-revert            # no sqlite migration in 3.10.2 -> 3.12.0; the pre-change db copy (§3.1) is the belt.
finding_refs: [F-bd9fa0e6]            # queried 2026-12-16 (finding list --grep redisinsight --all): F-bd9fa0e6 open (security,
                                      # AR-029 accepted, last seen 2026-12-14). No version-lane row for 3.12 yet; every other
                                      # redisinsight row (F-3a0917b0, F-9533cf69, F-b2efaec7, F-75f8ab9a ...) is resolved.
review: needs-fix@2026-12-18   # plan-reviewer 2026-12-18 (sweep d14e846f): 3 blocking — (1) security_ref/finding_refs cite RESOLVED F-bd9fa0e6; open rows are F-78914ae7 (security) + F-b2efaec7 (version); (2) §2.2/§2.3 hub.docker.com v2 API is 429-rate-limited -> false 'tag gone' STOP / KeyError: use registry-1.docker.io manifest HEAD + tags/list; (3) missing conflict flux-oci-chart-sources. Needs a planner pass.
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-16"
premises:
  - id: live-image-is-3.10.2
    why: "`current:` claims 3.10.2. Any other tag means the bump already landed (or the plan is mis-based): verify per section 4 and retire, do not execute."
    run: kubectl get deploy redisinsight -n databases -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "redis/redisinsight:3.10.2"
  - id: git-pin-is-3.10.2-once
    why: "Step 3.2 (PR merge or the sed fallback) changes exactly ONE image line. Zero or two matches = the file moved; re-derive the edit."
    run: "git show HEAD:kubernetes/apps/databases/redisinsight/app/deployment.yaml | grep -c '^        image: redis/redisinsight:3[.]10[.]2$'"
    expect_exact: "1"
  - id: no-surge-on-rwo
    why: "The roll is Multi-Attach-safe only because maxSurge is 0 (single replica on an RWO Longhorn PVC)."
    run: kubectl get deploy redisinsight -n databases -o jsonpath='{.spec.strategy.rollingUpdate.maxSurge}'
    expect_exact: "0"
  - id: deployment-available
    why: "Never stack a bump on an already-unavailable app; a pre-existing failure would be misread as a 3.12 regression."
    run: kubectl get deploy redisinsight -n databases -o jsonpath='{.status.availableReplicas}'
    expect_exact: "1"
  - id: flux-ks-ready
    why: "The change lands via the redisinsight Kustomization; it must be Ready before the push."
    run: kubectl get kustomization redisinsight -n databases -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: no-ssh-keepalive-env
    why: "Section 1.2: the new SSH keepalive is inert only because RI_SSH_KEEPALIVE_* is unset. If someone sets it, re-read 1.2."
    run: "git show HEAD:kubernetes/apps/databases/redisinsight/app/deployment.yaml | grep -c RI_SSH_KEEPALIVE"
    expect_exact: "0"
needs_replan: "premise-fail: live-image-is-3.10.2: got 'redis/redisinsight:3.12.0', want exactly 'redis/redisinsight:3.10.2'; git-pin-is-3.10.2-once: got '0', want exactly '1'"
needs_replan_since: "2026-12-21"
---

# redisinsight 3.10.2 -> 3.12.0

## 1. Summary & why held

**What changes:** one line in `kubernetes/apps/databases/redisinsight/app/deployment.yaml`,
`image: redis/redisinsight:3.10.2` -> `image: redis/redisinsight:3.12.0`. That is exactly the
diff of Renovate PR #741 (`gh pr diff 741`, 2026-12-16). The busybox `fix-permissions`
initContainer stays `busybox:1.38.0` (the coverage entry lists `busybox` among the image repos
only because it is in the same Deployment; busybox is not bumped by this plan).

### 1.1 Why it was held, and the resolution

The coverage lane proposed the floating series tag `3.12` (fewer components than the `3.10.2`
pin): not provably GA, and a reconcile could move it with no commit. Resolved:

- Docker Hub (2026-12-16): `3.12.0`, `3.12` and `latest` all resolve to index digest
  `sha256:5a3015f1e220c8e3ffe9c4cab0677e118880a885ca584244fcc8c90a74b0e13f`, pushed
  2026-12-14T13:27Z. amd64 manifest (`3.12.0-amd64`):
  `sha256:fd11c446afeac60ad23b9755b63b21ca0a057471274781b48eaabf170a6281d4`.
- GitHub release `3.12.0` (redis/RedisInsight): Latest, `isPrerelease=false`,
  *"This is the General Availability (GA) release of Redis Insight 3.12.0"*.
- No `3.12.x` beyond `.0` exists yet; Redis Insight ships even minors only (no 3.11).

So the floating pointer is digest-identical to a GA fixed tag (unlike the valkey `9.2` case the
gate guards against). The actionable target is **`3.12.0`**, which is also exactly what Renovate
PR #741 proposes. With the target resolved, nothing else in the notes would hold it: this is
close to a false positive of the series-pointer rule; it is planned rather than auto-applied
because the floating-tag gate fired and PR #741's Flate gate is red for an unrelated reason (§2.3b).

### 1.2 Upstream changes (3.12.0 notes) measured against our config

The 3.12.0 notes contain **no "Breaking Change" entry** (the 3.10.0 notes had two). Relevant items:

> Added an **SSH keepalive** switch ... It is off by default. The environment variables
> `RI_SSH_KEEPALIVE_INTERVAL` and `RI_SSH_KEEPALIVE_COUNT_MAX` take precedence over the setting.

Code (`api/config/default.ts` at 3.12.0): `ssh.keepaliveInterval/keepaliveCountMax` are
`undefined` when the env is unset (`parseEnvInt`). The live pod sets only `RI_BUILD_TYPE`,
`RI_SERVE_STATICS`, `RI_SEGMENT_WRITE_KEY`, `RI_APP_FOLDER_ABSOLUTE_PATH`,
`RI_APP_BUILD_COMMIT_SHA` (image defaults) plus our `RITRUSTEDORIGINS`; and no saved connection
uses SSH (`DBS=6 TLS_OR_SSH=0`, measured 2026-12-16). Inert here.

> TLS connections to clusters whose nodes announce IP addresses now check the server
> certificate against the database host ...

TLS-only; no TLS connection saved. Not applicable.

> Removed the deprecated custom tutorials feature ...

`config/default.ts` drops `customTutorials` (it was already disabled by default in 3.10.2 unless
`RI_CUSTOM_TUTORIALS_ENABLED=true`, which we never set). `/data/custom-tutorials` does not exist
on the PVC (measured). The `custom_tutorial` entity is removed but **no migration drops its
table**: at worst an orphan empty table stays in sqlite, which 3.10.2 still reads on revert.

> Fixed the application stopping on deeply nested or malformed replies from a Redis server.

Touches the connection/reply path; covered by the §4.3 CONTENTS assertion.

Unchanged from 3.10.2 (checked in `compare/3.10.2...3.12.0`, 217 files): CORS config block
(`origin: process.env.RI_CORS_ORIGIN`, unchanged; we do not set it), `EXPOSE 5540`, `USER node`,
`/data`, entrypoint.

### 1.3 Forward-only state: none

`compare 3.10.2...3.12.0` contains **no** path under `redisinsight/api/migration/`. 3.12.0 runs no
new TypeORM migration, so a revert to 3.10.2 boots against an identical schema. The §3.1 db copy
and the Longhorn daily backup (last `2026-12-15T23:11:31Z healthy`) are belts only.

### 1.4 Runtime/image delta

Runtime `FROM node:24.22.2-alpine` -> `node:24.24.0-alpine` (same Node major). New Dockerfile step
removes npm/npx/corepack/yarn from the runtime image. Nothing in this plan execs `npm`/`npx` in
the pod; the plan's in-pod probes use `node`, `sh`, `cat`, `grep`, `cp`, `tar` (kubectl cp), all
still present in the alpine base.

### 1.5 Security driver

Cited, not described: `security_ref: F-bd9fa0e6` (detail in sweep_history only). It is an AR-029
"already newest" acceptance whose premise no longer holds since 3.12.0 shipped; bumping is the
in-scope remediation.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Never hold a command in a shell variable and execute
it (zsh does not word-split).

2.1 Premises: `.venv/bin/python3 runbooks/plan-premises.py redisinsight-3.12 --require-premises`
must PASS (6 premises) with no `REFUSED` line. If `live-image-is-3.10.2` fails because the live
image already reads `3.12.0`, Step 0 landed it: verify per §4 and retire the plan, do not execute.

2.2 Target still exists and still points at the vetted digest:
```bash
curl -s https://hub.docker.com/v2/repositories/redis/redisinsight/tags/3.12.0 \
  | python3 -c 'import sys,json; print(json.load(sys.stdin).get("digest"))'
```
PASS: `sha256:5a3015f1e220c8e3ffe9c4cab0677e118880a885ca584244fcc8c90a74b0e13f`. A different digest
= upstream re-pushed the tag: stop and re-review. `None` = tag gone: stop.

2.3 Upstream did not ship a newer 3.12.x meanwhile (if it did, this plan needs an in-place re-plan):
```bash
gh release list -R redis/RedisInsight -L 3
curl -s 'https://hub.docker.com/v2/repositories/redis/redisinsight/tags?page_size=10&ordering=last_updated' \
  | python3 -c 'import sys,json;[print(t["name"],t["digest"]) for t in json.load(sys.stdin)["results"]]'
```
PASS: newest release line is `3.12.0 Latest`, and no tag name `3.12.1`+ / `3.14*` is listed.
(Docker Hub has run ahead of GitHub before: 3.10.1 appeared on Hub with no release.)

2.3b PR #741 still carries exactly the one-line diff, and its only red check is the unrelated one:
```bash
gh pr view 741 --json state,mergeable -q '.state+" "+.mergeable'
gh pr diff 741 | grep -c '^[-+] '
gh pr checks 741
```
PASS: `OPEN MERGEABLE`, `2`, and either all checks `pass`, or the only failure is `Flate Render
Gate` whose log (`gh run view <run-id> --log-failed | grep -i -e failing -e '^.*> '`) names ONLY
`HelmRelease ai/open-webui` as newly failing (it did on 2026-12-15, run 49448675761: a
failure set change in an unrelated release; this diff renders no HelmRelease at all). If the
log names `redisinsight` or anything in `databases`, STOP. If you want a green gate first,
`gh pr update-branch 741` and re-check after the run finishes. If the PR is closed or retargeted
to another tag, use the §3.2 fallback.

2.4 Still no TLS/SSH connection saved (1.2 "not applicable" depends on it):
```bash
kubectl exec -n databases deploy/redisinsight -c redisinsight -- node -e 'const B="http://localhost:5540/api";fetch(B+"/databases").then(r=>r.json()).then(async d=>{let t=0;for(const x of d){const j=await (await fetch(B+"/databases/"+x.id)).json();if(j.tls||j.ssh)t++}console.log("DBS="+d.length+" TLS_OR_SSH="+t)})'
```
PASS: `DBS=6 TLS_OR_SSH=0` (measured 2026-12-16). Any `TLS_OR_SSH` > 0: re-read 1.2 first.

2.5 Baseline the CONTENTS ASSERTION (record the output; §4.3 compares against it):
```bash
kubectl exec -n databases deploy/redisinsight -c redisinsight -- node -e 'const B="http://localhost:5540/api";fetch(B+"/databases").then(r=>r.json()).then(async d=>{let ok=[];for(const x of d){const r=await fetch(B+"/databases/"+x.id+"/connect");if(r.status==200)ok.push(x.host)}console.log("CONNECT_OK="+ok.length+"/"+d.length);console.log(ok.sort().join("\n"))})'
```
Measured 2026-12-16: `CONNECT_OK=3/6` — `open-webui-redis.ai.svc.cluster.local`,
`redis.databases.svc.cluster.local`, `tube-archivist-redis.download.svc.cluster.local`. The other
three saved connections point at Services that no longer exist and fail on 3.10.2 too
(pre-existing, out of scope). Re-record in-session; if it differs from 3/6, use the in-session value.

2.5b Baseline the boot-line count (§4.2 compares against it):
```bash
kubectl exec -n databases deploy/redisinsight -c redisinsight -- sh -c 'cat /data/logs/redisinsight-2*.log* | grep -c "boostrap | Server is running on"'
```
Record as BOOTS_BEFORE. Measured 2026-12-16: `0` (only today's log file is kept:
`redisinsight-2026-12-16.log.0`; grep prints 0 and exits 1, that is the value). Measure in the same
session immediately before §3. If the window crosses UTC midnight between §2.5b and §4.2, the
file rotates; then BOOTS_BEFORE is 0 by definition.

2.6 Longhorn backup fresh (< 26h):
```bash
kubectl get volume pvc-a545f6e7-2134-4b43-98b5-f0e8a3c1fe69 -n storage -o jsonpath='{.status.lastBackupAt}{" "}{.status.robustness}{"\n"}'
```
PASS: within 26h and `healthy` (2026-12-16: `2026-12-15T23:11:31Z healthy`). Daily backups come
from `cronjob/daily-backup-all-volumes` in `storage` (verified to exist). If stale, §3.1's local
copy is still the restore path.

2.7 None of `conflicts_with` is in the same window:
`.venv/bin/python3 runbooks/maintenance-plan.py --open`. `redis-fleet-8.12.2` holds
`sat-attended:2026-12-19`: not that window.

## 3. Steps

3.0 Per `docs/sops/application-update.md`: drop an update marker:
```bash
runbooks/update-marker.sh add redisinsight databases 1 "3.10.2->3.12.0 upgrade"
```

3.1 Off-cluster copy of the sqlite db (read-only against the cluster):
```bash
TS=$(date +%Y%m%d_%H%M%S); POD=$(kubectl get pod -n databases -l app=redisinsight -o jsonpath='{.items[0].metadata.name}')
mkdir -p "$HOME/backups/redisinsight" && kubectl cp -c redisinsight "databases/$POD:/data/redisinsight.db" "$HOME/backups/redisinsight/redisinsight.db.$TS"
ls -l "$HOME/backups/redisinsight/redisinsight.db.$TS"
```
PASS: file exists, ~330K. Record `$TS` for §5.

3.2 Land the pin. **Primary: merge Renovate PR #741** (diff is exactly the target edit, §2.3b):
```bash
gh pr merge 741 --squash
git pull --rebase --autostash
git log -1 --format='%h %s'
grep -n 'image: redis/redisinsight' kubernetes/apps/databases/redisinsight/app/deployment.yaml
```
PASS: newest commit is the #741 squash, grep prints `36:        image: redis/redisinsight:3.12.0`.
Record the merge sha for §5. (If branch protection refuses the merge because of the red Flate
check, do not bypass protection: use the fallback.)

**Fallback (PR closed / retargeted / merge refused):** edit + commit by hand. BSD sed, dry-tested
on a scratch copy 2026-12-16:
```bash
sed -i '' 's|^        image: redis/redisinsight:3\.10\.2$|        image: redis/redisinsight:3.12.0|' \
  kubernetes/apps/databases/redisinsight/app/deployment.yaml
git diff kubernetes/apps/databases/redisinsight/app/deployment.yaml
git commit --only kubernetes/apps/databases/redisinsight/app/deployment.yaml \
  -m "feat(redisinsight): 3.10.2 -> 3.12.0 (plan redisinsight-3.12)"
git log -1 --format=%s     # must be the subject above; amend before push if not
git show --stat HEAD       # exactly one file
git push
```
Dry-test diff (exactly this):
```
36c36
<         image: redis/redisinsight:3.10.2
---
>         image: redis/redisinsight:3.12.0
```
Then close #741 with a comment pointing at the commit.

The Flux webhook reconciles; no manual `flux reconcile` (only if nothing moved after 5 min:
`flux reconcile kustomization redisinsight -n databases --with-source`).

3.3 Watch the roll (old pod terminates first, then the new one pulls and starts):
```bash
kubectl rollout status deploy/redisinsight -n databases --timeout=5m
```

## 4. Verification

`rollout status` can green-light the old generation, so each gate reads the live pod.

4.1 Live pod runs the vetted digest:
```bash
kubectl get pod -n databases -l app=redisinsight -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[0].imageID}{" "}{.status.containerStatuses[0].ready}{"\n"}{end}'
```
PASS: exactly ONE line ending `@sha256:5a3015f1e220c8e3ffe9c4cab0677e118880a885ca584244fcc8c90a74b0e13f true`
(the 3.10.2 pod reports its INDEX digest the same way, measured 2026-12-16). The amd64 digest
`sha256:fd11c446afeac60ad23b9755b63b21ca0a057471274781b48eaabf170a6281d4` is the same image: PASS.
FAIL: the 3.10.2 digest `sha256:2c468462...` (old generation still serving), two lines (roll in
progress), or `false`.

4.2 App reports the new version and boots cleanly (positive gate first):
```bash
kubectl exec -n databases deploy/redisinsight -c redisinsight -- node -e 'fetch("http://localhost:5540/api/info").then(r=>r.json()).then(j=>console.log("appVersion="+j.appVersion+" buildType="+j.buildType))'
kubectl exec -n databases deploy/redisinsight -c redisinsight -- sh -c 'cat /data/logs/redisinsight-2*.log* | grep -c "boostrap | Server is running on"'
kubectl exec -n databases deploy/redisinsight -c redisinsight -- sh -c 'cat /data/logs/redisinsight-2*.log* | grep -i -c -e QueryFailedError -e SQLITE_ -e migration'
kubectl exec -n databases deploy/redisinsight -c redisinsight -- sh -c 'cat /data/logs/redisinsight-errors-*.log* | grep -i -c -e QueryFailedError -e SQLITE_ -e migration'
```
PASS (all): line 1 `appVersion=3.12.0 buildType=DOCKER_ON_PREMISE` (`appVersion` default is
`'3.12.0'` in `config/default.ts` at the tag); line 2 = BOOTS_BEFORE + 1 (the line is only printed
once Nest listens, after TypeORM init); lines 3 and 4 print `0`.
FAIL: `appVersion=3.10.2` or an errored line 1; line 2 = BOOTS_BEFORE (old pod, or the new one died
before listening); a non-zero line 3/4. Lines 3/4 alone never suffice (a missing log file also
prints 0); line 2 is the gate that can fail while they read 0. The errors file already carries
`DatabaseClientFactory`/`IoredisRedisConnectionStrategy` lines from the three stale connections;
those grow after §4.3 and are not counted.

4.3 **CONTENTS ASSERTION: saved connections survived and the new runtime still talks to every
reachable backend** — re-run the §2.5 command. PASS: `CONNECT_OK` equal to the §2.5 baseline
(3/6) with the identical hostnames. Fails if the sqlite were reset (`CONNECT_OK=0/0`: every shape
check above still passes on a fresh db), if `database_instance` were damaged (fewer rows / 500s),
or if the 3.12.0 reply-parsing/connection changes (1.2) regressed plain connections (lower count).

4.4 Through the real edge (LAN, envoy-internal):
```bash
H=$(kubectl get httproute redisinsight -n databases -o jsonpath='{.spec.hostnames[0]}')
curl -s -o /dev/null -w '%{http_code}\n' "https://$H/api/health"
curl -s "https://$H/" | grep -i -c '<div id="root"'
curl -s -o /dev/null -w '%{http_code}\n' -H "Origin: https://$H" "https://$H/api/databases"
```
PASS: `200`, a count >= 1, `200`. FAIL: 503/000 (route lost its backend), 0 (an error page instead
of the SPA shell), or 4xx on line 3. Then a browser check in Chrome: open the UI, open the
`redis.databases` connection, Browser tab lists keys (exercises the same-origin fetch + WebSocket
path the curl cannot; also the key-tree change named in the 3.12.0 bug list).

4.5 No restarts after the roll, replica available:

CONTROL: metric kube_deployment_status_replicas_available — `{namespace="databases",deployment="redisinsight"}` must read `1` at T+5 min (reads 0 during a crash loop).
CONTROL: metric kube_pod_container_status_restarts_total — `{namespace="databases",container="redisinsight"}` for the NEW pod name must read `0` at T+5 min (the series exists today for the 3.10.2 pod, so it is scraped and non-empty).

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:19090/api/v1/query --data-urlencode 'query=kube_deployment_status_replicas_available{namespace="databases",deployment="redisinsight"}' | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"];print("AVAIL="+(r[0]["value"][1] if r else "EMPTY"))'
curl -s http://localhost:19090/api/v1/query --data-urlencode 'query=kube_pod_container_status_restarts_total{namespace="databases",container="redisinsight"}' | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"];print([(x["metric"]["pod"],x["value"][1]) for x in r] or "EMPTY")'
kill $PF 2>/dev/null
```
PASS: `AVAIL=1` and the new pod's restarts `0`. `EMPTY` is a FAIL of the instrument, not a pass:
fall back to `kubectl get pod -n databases -l app=redisinsight` RESTARTS column and note it.

4.6 Close-out: `runbooks/update-marker.sh clear redisinsight`. Retire per the plans README.
F-bd9fa0e6 is sweep-owned and re-evaluated by the next security sweep.

## 5. Rollback

Trigger: any §4 gate fails and is not explained within 10 minutes.

5.1 Revert the pin:
```bash
git revert --no-edit <sha-from-3.2>
git log -1 --format=%s; git show --stat HEAD    # one file, subject "Revert ..."
git push
kubectl rollout status deploy/redisinsight -n databases --timeout=5m
```
Confirm: §4.1 shows `sha256:2c4684628233e6f3aee1d8279b54cd19f420afb64b8ce6d9cc477919c234373d`,
§4.2 line 1 shows `appVersion=3.10.2`, §2.5 shows the baseline `CONNECT_OK=3/6`. Renovate will
reopen a PR for 3.12.0; leave it, this plan stays the gate.

5.2 Only if 3.10.2 then fails to read the db (not expected: no migration in between, 1.3) —
restore the §3.1 copy. App data on a PVC with no GitOps path (CLAUDE.md in-pod exception):
```bash
POD=$(kubectl get pod -n databases -l app=redisinsight -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n databases "$POD" -c redisinsight -- cp /data/redisinsight.db "/data/redisinsight.db.backup.$(date +%Y%m%d_%H%M%S)"
kubectl cp -c redisinsight "$HOME/backups/redisinsight/redisinsight.db.<TS>" "databases/$POD:/data/redisinsight.db"
kubectl delete pod -n databases "$POD"    # Deployment recreates it on the same PVC
kubectl rollout status deploy/redisinsight -n databases --timeout=5m
```
Re-run §2.5, expect `CONNECT_OK=3/6`. Last resort: restore the Longhorn backup of volume
`pvc-a545f6e7-2134-4b43-98b5-f0e8a3c1fe69` per `docs/sops/backup.md` (loss window: since the last
23:00 UTC backup — at most saved-connection edits). Report the in-pod restore and backup path if
5.2 was used.

## 6. Interference notes

- Single Deployment in `databases`; nothing else mounts `redisinsight-data`; nothing depends on
  redisinsight (admin UI). Homepage tile reads the unchanged HTTPRoute.
- Roll is RWO-safe because `maxSurge: 0` (premise `no-surge-on-rwo`); expect ~1 min UI downtime.
- `conflicts_with`: `redis-fleet-8.12.2` (the three §4.3 backends; stamped sat-attended:2026-12-19),
  `longhorn-priority-class-critical`, `longhorn-1.13.0` (storage layer), `talos-linux-1.14.6` (node
  roll), `etcd-timeouts-5000-500` (apiserver/etcd restart), `envoy-gateway-1.10.1` (§4.4 edge).
  `kube-prometheus-stack-94.7.1` is a run-order note via `shared: [monitoring]`, not a conflict.
- Step 0 of any window may land #741 itself once its Flate gate is green (a rebase after the
  open-webui failure is fixed would do it). Then premise `live-image-is-3.10.2` fails: verify per
  §4 and retire the plan instead of re-applying.
- Repo correction (version-detection lane, repeat of the redisinsight-3.10 note): the coverage lane
  again proposed the floating `3.12` although the full-semver sibling `3.12.0` with the IDENTICAL
  index digest existed and Renovate had already opened #741 for it. It should prefer the
  digest-identical full-semver sibling of a floating tag (and, when a Renovate PR for that fixed tag
  is open, route through it) instead of holding the update as "cannot be shown GA".
