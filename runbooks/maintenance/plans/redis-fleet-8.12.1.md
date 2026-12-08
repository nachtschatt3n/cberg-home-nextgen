---
plan_id: redis-fleet-8.12.1
component: immich-redis                 # coverage key of this group (image-fleet needs_plan_groups entry redis-fleet-8.12.1, 2026-12-05)
also_covers: [nextcloud-redis, sure-redis]
supersedes: null                        # the 8.12.0 sibling is already status: superseded (applied by Renovate #590); this plan carries its lessons, not its machinery
pr: 675                                 # Renovate "redis 8.12.0 -> 8.12.1": ONE PR editing all NINE redis files (see 1.3: it must NOT be merged as-is)
kind: image
current: "redis:8.12.0-alpine on immich-redis (media), sure-redis (office), nextcloud-redis (office) - and on the six AUTO/WAIT consumers"
target: "redis:8.12.1-alpine on the three PLAN-lane members (Docker Hub index digest sha256:87c61606a75b9881ae72965b6c1e3a6d676294877cad108035812c34b06b7434, amd64 manifest sha256:cb0e32462c8623ecb76f888fce6042cba1266daf5daaae2d4dcff397f97af663, measured 2026-12-05, re-verified at execution in section 2 b)"
update_type: patch
risk: low                               # same RDB format, no config/behaviour change (1.2). The risk is operational: three non-persistent stores whose
                                        # restart drops queued work / the Sure cron schedule / every Nextcloud session. All three are drain-gated.
est_duration_min: 35                    # pre-checks 8 + 3 legs x ~7 (pre-commit hook ~3 min per commit) + sure-worker restart 3 + gates ~3 + attended Nextcloud sign-in 2
needs_reboot: false
touches:
  namespaces: [media, office]
  resources:
    - helmrelease/immich-redis                  # media - app-template, Recreate, non-persistent BullMQ store (--save "" --appendonly no, no volume)
    - deployment/immich-redis
    - helmrelease/sure-redis                    # office - app-template, non-persistent sidekiq store AND sidekiq-cron schedule
    - deployment/sure-redis
    - deployment/sure-worker                    # ROLLOUT RESTART after the swap (1.4); maxSurge 0
    - deployment/nextcloud-redis                # office - plain manifest (nextcloud Kustomization), requirepass wrapper, Recreate
    - secret/nextcloud-config                   # read-only reference (redis-password item); never modified, never printed
    # consumers that reconnect in-process and are NOT restarted (asserted unchanged by the section 4 consumer check):
    - deployment/immich-server
    - deployment/sure-web
    - deployment/nextcloud
    - deployment/nextcloud-notify-push          # may restart itself on redis loss
    - cronjob/nextcloud-cron                    # the next */5 tick after the swap is the leg-3 contents gate
  shared: [monitoring]                  # section 4 reads Prometheus alerts (the window's instrument). No gateway, storage, DNS or CNI change.
depends_on: []
conflicts_with:
  # Same consumers / same files:
  - nextcloud-12.0.2                    # draft - restarts nextcloud + notify-push, the leg-3 consumers
  - nextcloud-9.4.5                     # draft - same
  - nextcloud-mcp-0.202.1               # blocked - its gates call into Nextcloud; the nextcloud-redis restart drops its sessions
  - nextcloud-mcp-0.206.0               # blocked - same
  - nextcloud-mcp-0.211.1               # blocked - same
  - nextcloud-mcp-0.213.2               # blocked - same
  - nextcloud-mcp-0.218.0               # draft - same
  - bitnamilegacy-exit-nextcloud-db     # blocked - quiesces Nextcloud; never stack a session-store restart on a DB cutover
  - postgres-fleet-19.0                 # draft - immich/sure database majors (shared consumer surface, confounds the reconnect gates)
  - postgres-fleet-18.7-bookworm        # draft - office DBs (nextcloud/sure side)
  # Platform serialisation (a roll of these confounds every reconnect gate in section 4):
  - helm-drift-detection                # awaiting-go - asserts Helm revisions identical; this plan upgrades two releases
  - flux-oci-chart-sources              # vetted - re-points the app-template chart source of the two HelmReleases
  - flux-reconciler-impersonation       # blocked - changes WHO applies the HelmReleases/Kustomizations this plan relies on
  - flux-fleet-0.63.0                   # draft - Flux controllers roll: the GitOps apply path
  - flux-fleet-0.63.1                   # draft - same
  - flux-fleet-0.64.0                   # draft - same
  - talos-linux-1.14.6                  # draft - node reboots
  - etcd-timeouts-5000-500              # blocked - control-plane timing change under rolling Deployments
  - cilium-1.20.5                       # draft - CNI datapath: every consumer reconnects over it
  - coredns-1.50.5                      # draft - cluster DNS: consumers re-resolve their redis Service on reconnect
  - envoy-gateway-1.10.0                # executed - listed for the record; an edge roll hides the sure/nextcloud/immich reachability gates
  - envoy-proxy-config-distroless-v1.40.0  # blocked - same
  - envoy-proxy-config-distroless-v1.40.2  # blocked - same
  - longhorn-1.13.0                     # draft - storage upgrade in the same slot makes pod restarts on nuc nodes harder to attribute
  # The window's instrument (section 4 reads Prometheus alerts):
  - kube-prometheus-stack-93.3.0        # superseded (applied 94.4.0) - a same-night kube-prometheus-stack roll (open Renovate #661 94.4.0 -> 94.4.2) confounds the alert gate; no live plan file for it
exclusive: false
capability_change: false                # same behaviour for every consumer; no route, permission, auth, persistence or config change
autonomy_override: human-gated          # the Sure schedule gate and the Nextcloud sign-out need a human reading the gate output
rollback_class: git-revert              # one commit per leg, reverted alone; all three stores are non-persistent, so the 8.12.0 binary restarts empty with no on-disk format concern (1.2)
backup_gate: "n/a - none of the three members holds durable state (--save \"\" --appendonly no, no volume; measured 2026-12-05). The only state that matters is re-derivable: BullMQ jobs are drained first (gate), Sure's cron schedule is re-registered by the worker restart, Nextcloud sessions are an accepted sign-out."
finding_refs: [F-6c40830f, F-c637a09a, F-2e326f86, F-3fcdca7b]   # F-6c40830f = AR-029 newest-tag image row; F-c637a09a / F-2e326f86 / F-3fcdca7b = the per-consumer version findings (immich-redis / sure-redis / nextcloud-redis), reviewer-verified 2026-12-05
security_ref: F-6c40830f                # detail lives in the DB only (docs/sops/vulnerability-disclosure.md). Coverage reports security_driven: false for this group; 8.12.1 is a patch with one TLS fix, not a security release.
status: awaiting-go   # 2026-12-08 nightly (cron, unattended): premises PASS 5/5, HUMAN-GATED (autonomy_override) and no recorded GO -> go_no_go ingested (home-operation, window nightly), deferred. WAS vetted.
review: ready-for-go@2026-12-05
window: "nightly:2026-12-09"   # slotted 2026-12-08 with the go_no_go (an awaiting-go plan with no window silently never runs); runs only if the operator GO is recorded by then, else re-deferred. WAS null:                            # nightly (03:30 unattended) is acceptable: SD-11 accepts the Nextcloud sign-out; the drain gates simply WAIT if a queue is busy
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/immich.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-05"
premises:
  - id: immich-redis-image-current
    why: >-
      `current:` claims 8.12.0-alpine. 8.12.1-alpine means it is already done (retire the leg); anything else means a hand edit or a
      Renovate merge moved it and the leg-1 sed matches nothing.
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: redis:8.12.0-alpine
  - id: office-redis-images-current
    why: Same for nextcloud-redis and sure-redis (kubectl lists items alphabetically).
    run: kubectl get deploy -n office nextcloud-redis sure-redis -o jsonpath='{.items[*].spec.template.spec.containers[0].image}'
    expect_exact: redis:8.12.0-alpine redis:8.12.0-alpine
  - id: immich-redis-non-persistent
    why: >-
      The plan's backup_gate (n/a) and the "drop is acceptable once drained" logic rest on this exact command line and on no volume.
      If a volume or `--appendonly yes` appears the member became durable and needs a backup + forward-load proof first.
    run: kubectl get deploy -n media immich-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: sure-redis-non-persistent
    why: Same for sure-redis; its schedule lives only in memory (1.4).
    run: kubectl get deploy -n office sure-redis -o jsonpath='{.spec.template.spec.containers[0].command}{" vols="}{.spec.template.spec.volumes}'
    expect_exact: '["redis-server","--save","","--appendonly","no"] vols='
  - id: sure-worker-surge-zero
    why: >-
      leg 2 restarts sure-worker exactly once. With maxSurge 0 the old Sidekiq process stops before the new one starts, so two workers never
      run the cron loader against one redis. A different value means two workers could overlap: re-read 1.4.
    run: kubectl get deploy -n office sure-worker -o jsonpath='{.spec.strategy.rollingUpdate.maxSurge}'
    expect_exact: '0'
  # Not premises (the runner refuses `kubectl exec` and `gh`): the sure cron baseline (> 0) is checked in section 2 d, and the
  # Renovate #675 still-OPEN check is section 2 c. Both print a verdict that can FAIL.
---

# redis-fleet-8.12.1: immich-redis, sure-redis, nextcloud-redis (8.12.0-alpine -> 8.12.1-alpine)

## 1. Summary & why held

### 1.1 What moves

Three Docker Hub `redis` instances move `8.12.0-alpine` -> `8.12.1-alpine`, one commit per leg, in ascending blast radius. Live state re-measured 2026-12-05
(`kubectl get deploy -A`, `redis-cli` in each pod):

| Leg | Instance | Persistence | Holds | Consumers | What a restart costs |
|---|---|---|---|---|---|
| 1 | media/immich-redis | none (`--save "" --appendonly no`, no volume) | BullMQ queues, 66 keys, 83 clients | immich-server (reconnects in-process) | **queued / active / delayed jobs are dropped**: drain-gated |
| 2 | office/sure-redis | none (same flags) | sidekiq queues + **cron schedule (`cron_jobs:default` = 17)** + cache | sure-worker, sure-web | **schedule lost until sure-worker restarts**; in-flight Sidekiq job lost: drain-gated |
| 3 | office/nextcloud-redis | none, `requirepass` wrapper | PHP sessions, locks, mail cache (655 keys) | nextcloud, nextcloud-notify-push, nextcloud-cron | **every user signed out**, file locks dropped (accepted, SD-11) |

The other six redis consumers (databases/redis, databases/superset-redis-official, download/tube-archivist-redis, office/affine-redis, office/paperless-redis,
ai/open-webui-redis) are on the SAME image but are **not in this plan**: coverage lanes them AUTO/WAIT (G5 release-age cooldown, "eligible in 12h" at 2026-12-05),
i.e. Step 0 of a window applies them once the cooldown ends. Two of them are durable (databases/redis AOF, tube-archivist RDB) but 8.12.0 -> 8.12.1 keeps the same RDB
version (1.2), so no backup/forward-load proof is needed. `oc8-redis` (`redis:7-alpine`), `penpot-cache` (valkey) and `redisinsight` are out of scope.

### 1.2 Upstream evidence

Release 8.12.1 (published 2026-12-04; Docker Hub `8.12.1-alpine` last updated 2026-12-05T09:05Z). From the upstream release notes: update urgency "HIGH" because
"critical bugs that may affect a subset of users"; the single fix is **PR #16307, an out-of-bounds read in the event loop that made clients hang during the TLS
handshake and stay in `CLIENT LIST` once the server had more than 1024 connections**. Security fixes: none listed. Behaviour / RDB / format changes: none listed.
Breaking changes: none listed.

Applicability here: all three members run with `tls-port 0` (measured 2026-12-05) and the largest client count is 83 (immich-redis), so the bug is not reachable
today; the bump is hygiene, not an urgent fix. A patch release on the same minor means `RDB_VERSION` is unchanged from 8.12.0 (the 15 -> 17 jump was 8.10 -> 8.12, plan
redis-fleet-8.12.0), and the three members write no file anyway. This is an inference from the release notes listing no format change, not a code read of `src/rdb.h`
for 8.12.1: section 2 d checks it by measurement where possible and the rollback relies only on the non-persistence.

### 1.3 Why held, per member (and the trap in Renovate #675)

All three are PLAN lane in `coverage.py --json` with these reasons: immich-redis, a non-persistent BullMQ job-queue store whose roll drops queued Immich jobs
(and the redis image moves as one lockstep fleet); sure-redis, the silently-empty cron schedule (1.4); nextcloud-redis, user sign-out (accepted under SD-11, so it may
run in the unattended nightly window).

**Do not merge Renovate #675.** It edits all nine files in one commit, so Flux would roll all nine stores at once with no drain gate. That is how 8.12.0 landed
(Renovate #590 merged 2026-11-24; the plan redis-fleet-8.12.0 with its backup proofs and per-leg gates was never executed and was marked superseded). The section 2 c check guards it. When these three legs are pushed the PR conflicts on three files and Renovate rebases it down to the
remaining six, which Step 0 may merge normally after the cooldown. The lockstep rule keeps databases/redis (AUTO) from moving ahead of immich-redis, so there is
no window in which only part of the fleet differs for more than a night.

### 1.4 The trap: Sure's cron schedule

`sure-redis` is non-persistent. Sure's recurring jobs (bank sync, market data, cleanups) live ONLY in `cron_jobs:default` there and are written ONLY at Sidekiq
startup (sidekiq-cron loads them in the `on(:startup)` hook). A redis swap under a running `sure-worker` leaves a healthy worker with an EMPTY schedule: no
error, no alert, every probe green. Leg 2 therefore restarts `sure-worker` once, after the new redis is the single Running pod, and the gate asserts
`SCARD cron_jobs:default` returns to the pre-swap count (17 on 2026-12-05). The set name is `cron_jobs:default`, NOT `cron_jobs` (the bare key is 0 and
passes against anything: measured `legacy=0` 2026-12-05).

### 1.5 The trap: BullMQ drain, per member

A BullMQ queue that is in-flight when its redis is replaced is lost with no trace. This plan gates on **drained state per member, immediately before the push, not
only at the start** (the pre-commit hook takes ~3 min, so a gate read before the sed is stale by push time):

- immich-redis: `active=0 wait=0 paused=0 prioritized=0 delayed=0` summed over every `*:<state>` key in db 0 (empty BullMQ queues have no key, so the count
  is scan-based). Measured 2026-12-05: all zero, 66 keys total (all `immich_bull:*`).
- sure-redis: `schedule=0 retry=0 dead=0`, every `queue:*` list length 0, and the sum of `busy` over `processes` = 0.
- nextcloud-redis: no running `occ` process in the nextcloud container and no active nextcloud Job (file-lock state lives here).

A non-zero value is WAIT: nothing is pushed, the local commit stays (re-run the push step), or the operator records an explicit accepted loss.

## 2. Pre-checks

Run all in one shell in the repo root with `export PATH="$HOME/.local/share/mise/shims:$PATH"`. Each prints something that can FAIL; read it, do not skim.

**a. Planned set is still the three PLAN members, none already done.**
```bash
cd /Users/mu/code/cberg-home-nextgen
kubectl get deploy -A -o json | python3 -c '
import sys, json
for i in json.load(sys.stdin)["items"]:
    for c in i["spec"]["template"]["spec"]["containers"]:
        if c["image"].startswith("redis:"): print(i["metadata"]["namespace"]+"/"+i["metadata"]["name"], c["image"])' | sort
```
PASS: immich-redis, sure-redis, nextcloud-redis each print `redis:8.12.0-alpine`. FAIL (STOP that leg): any of the three already prints `8.12.1-alpine`
(done: skip it) or something else (re-plan). The six other consumers may already read 8.12.1 if Step 0 ran first; that is fine and expected.

**b. The registry still serves the tag and the digests this plan was written against.** (Hub does not move a patch tag silently, but a re-push changes the bytes.)
```bash
curl -s https://hub.docker.com/v2/repositories/library/redis/tags/8.12.1-alpine | python3 -c '
import sys, json
d = json.load(sys.stdin)
amd = [i["digest"] for i in d.get("images", []) if i["architecture"] == "amd64"]
print("index", d.get("digest"), "amd64", amd)
ok = d.get("digest") == "sha256:87c61606a75b9881ae72965b6c1e3a6d676294877cad108035812c34b06b7434" and amd == ["sha256:cb0e32462c8623ecb76f888fce6042cba1266daf5daaae2d4dcff397f97af663"]
print("DIGEST_MATCH" if ok else "STOP_DIGEST_CHANGED_OR_TAG_MISSING"); sys.exit(0 if ok else 1)'
```
FAIL prints `STOP_DIGEST_CHANGED_OR_TAG_MISSING` (a missing tag returns no `images`, so `amd` is `[]` and it fails closed): re-read the release notes for the new push before continuing.
Every node pulls the image on first use; a `Failed to pull` event during leg 1 is the failure signature.

**c. Renovate #675 is still OPEN and no earlier commit already edited these three files.**
```bash
gh pr view 675 --json state,mergeable --jq '.state+" "+.mergeable'
git log --oneline -5 -- kubernetes/apps/media/immich/app/redis-helmrelease.yaml kubernetes/apps/office/sure/app/redis-helmrelease.yaml kubernetes/apps/office/nextcloud/app/redis-deployment.yaml
git status --short -- kubernetes/apps/media/immich/app/redis-helmrelease.yaml kubernetes/apps/office/sure/app/redis-helmrelease.yaml kubernetes/apps/office/nextcloud/app/redis-deployment.yaml
```
PASS: first line `OPEN ...`, the `git status` prints nothing (a dirty file is "not mine to commit": STOP). `MERGED` = the three have already rolled un-gated:
skip to section 4 and record what was lost.

**d. Baselines (record all of it in the window notes; section 4 compares against them).**
```bash
kubectl exec -n media deploy/immich-redis -- sh -c 'redis-cli info server | grep -i redis_version; redis-cli dbsize; redis-cli config get tls-port | tail -1' | tr -d '\r'
kubectl exec -n office deploy/sure-redis -- sh -c 'redis-cli info server | grep -i redis_version; echo "cron_jobs:default=$(redis-cli scard cron_jobs:default)"' | tr -d '\r' | tee /tmp/redis-fleet8121-sure-cron-baseline
kubectl exec -n office deploy/nextcloud-redis -- sh -c 'redis-cli info server | grep -i redis_version; redis-cli dbsize' | tr -d '\r'
kubectl get pods -n media,office -o json | python3 -c '
import sys, json
for p in json.load(sys.stdin)["items"]:
    n = p["metadata"]["name"]
    if n.startswith(("immich-server","sure-worker","sure-web","nextcloud-")) and "cron" not in n:
        print(p["metadata"]["namespace"]+"/"+n, [c["restartCount"] for c in p["status"].get("containerStatuses", [])], p["status"].get("startTime"))' | sort | tee /tmp/redis-fleet8121-consumers-before
```
PASS: all three print `redis_version:8.12.0`; `cron_jobs:default=` is a positive number (17 on 2026-12-05); `tls-port` is 0. FAIL: version is not 8.12.0 (premise drift),
or the cron count is 0 (the schedule is already empty: restart sure-worker and re-baseline before leg 2, else the gate passes trivially).
The `redis_version` line is the real server version; the image tag alone does not prove it (`rollout status` can green-light the old generation).

**e. Window state is quiet.** Prometheus has no firing alert in the three namespaces other than Watchdog/InfoInhibitor, and no sibling plan from `conflicts_with` is running
(`.venv/bin/python3 runbooks/maintenance-plan.py --open` lists this slot's plans). A same-night `kube-prometheus-stack` bump (Renovate #661) or Flux/Cilium/CoreDNS roll makes the reconnect gates ambiguous: serialise.
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s http://localhost:9090/api/v1/alerts | python3 -c '
import sys, json
a = [x for x in json.load(sys.stdin)["data"]["alerts"] if x["state"] == "firing" and x["labels"].get("alertname") not in ("Watchdog", "InfoInhibitor") and x["labels"].get("namespace") in ("media", "office")]
print("FIRING_IN_SCOPE", [(x["labels"]["alertname"], x["labels"].get("namespace")) for x in a])
sys.exit(1 if a else 0)'; kill $PF
```
PASS: `FIRING_IN_SCOPE []`. A firing alert in media/office fails the gate: attribute it before touching anything. A silent empty reading would also pass on
an unreachable Prometheus, so an empty `data.alerts` list is checked first: `curl -s http://localhost:9090/api/v1/targets | grep -c '"health":"up"'` must be positive.

## 3. Steps (GitOps, one commit per leg, in this order)

Step 0 of the window runs first as always. It cannot move these three (PLAN lane via lockstep). Do NOT `flux reconcile` by hand: the push webhook applies it.
Each leg is ONE bash block: drain gate -> edit -> local commit -> drain gate AGAIN -> push -> wait for the rolled pod. The edits were dry-run on scratch copies of
the real files on macOS (BSD sed) on 2026-12-05; the diff lines are that output.

Shared helpers (paste once per shell; they define functions only and change nothing):
```bash
cd /Users/mu/code/cberg-home-nextgen
kx() { local ns=$1 d=$2; shift 2; kubectl exec -n "$ns" deploy/"$d" -- "$@"; }
bull_counts() {   # bull_counts <ns> <deploy> <db>: empty BullMQ queues have NO key, so sum the five states over every matching key
  kx $1 $2 sh -c 'db='"$3"'; for s in active wait paused prioritized delayed; do n=0; for k in $(redis-cli -n $db --scan --pattern "*:$s"); do t=$(redis-cli -n $db type $k); case $t in list) c=$(redis-cli -n $db llen $k);; zset) c=$(redis-cli -n $db zcard $k);; *) c=0;; esac; n=$((n+c)); done; printf "%s=%s " $s $n; done; echo' | tr -d '\r'
}
drain_gate() {    # drain_gate <1|2|3>: prints what it read; returns 1 (WAIT) on anything non-zero, empty or unreadable
  local o bad=0 j
  case $1 in
    1) o=$(bull_counts media immich-redis 0); echo "immich: $o"
       case "$o" in "active=0 wait=0 paused=0 prioritized=0 delayed=0 "*) ;; *) bad=1;; esac
       # CONTROL (a zero from an empty or mis-prefixed scan is not a pass): the scan must SEE the queue namespace. 19 queues live 2026-12-05.
       j=$(kx media immich-redis sh -c 'redis-cli -n 0 --scan --pattern "immich_bull:*:meta" | wc -l' | tr -d ' \r'); echo "immich queues seen=$j (control: need >= 19)"
       [ "${j:-0}" -ge 19 ] || bad=1;;
    2) o=$(kx office sure-redis sh -c 'echo "schedule=$(redis-cli zcard schedule) retry=$(redis-cli zcard retry) dead=$(redis-cli zcard dead)"; for q in $(redis-cli smembers queues); do echo "queue:$q=$(redis-cli llen queue:$q)"; done; B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "processes=$(redis-cli scard processes) busy_total=$B"' | tr -d '\r'); printf '%s\n' "$o"
       printf '%s\n' "$o" | grep -q '^schedule=0 retry=0 dead=0$' || bad=1
       printf '%s\n' "$o" | grep -Eq '^queue:[^=]*=[1-9]' && bad=1
       printf '%s\n' "$o" | grep -q 'busy_total=0$' || bad=1;;
    3) o=$(kubectl exec -n office deploy/nextcloud -c nextcloud -- sh -c '[ -r /proc/self/cmdline ] || { echo NO_PROC_STOP; exit 0; }; n=0; for f in /proc/[0-9]*/cmdline; do tr "\0" " " < $f 2>/dev/null | grep -q "[o]cc " && n=$((n+1)); done; a=0; for f in /proc/[0-9]*/cmdline; do tr "\0" " " < $f 2>/dev/null | grep -q "[a]pache2" && a=$((a+1)); done; echo "occ_procs=$n apache2_procs=$a"' | tr -d '\r'); echo "nextcloud: $o"
       # CONTROL: the /proc scan must see processes at all (apache2_procs >= 1; 11 live 2026-12-05), else occ_procs=0 proves nothing
       case "$o" in "occ_procs=0 apache2_procs="[1-9]*) ;; *) bad=1;; esac
       j=$(kubectl get jobs -n office -o json | python3 -c 'import sys,json; print(sum(1 for x in json.load(sys.stdin)["items"] if x["metadata"]["name"].startswith("nextcloud") and x["status"].get("active")))'); echo "active nextcloud jobs=$j"
       [ "$j" = 0 ] || bad=1;;
    *) echo "DRAIN_GATE_UNKNOWN_LEG"; return 1;;
  esac
  [ $bad = 0 ] && echo DRAIN_OK && return 0
  echo "DRAIN_WAIT (non-zero, empty or unreadable: nothing is pushed)"; return 1
}
wait_img() {      # wait_img <ns> deploy/<name> <expected spec image>: spec must match FIRST, then rollout status (status alone can green-light the old generation)
  local ns=$1 obj=$2 want=$3 i got
  for i in $(seq 1 30); do
    got=$(kubectl get -n $ns $obj -o jsonpath='{.spec.template.spec.containers[0].image}')
    if [ "$got" = "$want" ]; then kubectl rollout status -n $ns $obj --timeout=180s || { echo "ROLLOUT_FAILED $obj"; return 1; }; echo "ROLLED $obj"; return 0; fi
    sleep 10
  done
  echo "NOT_ROLLED $obj (spec=$got)"; return 1
}
v_floor() {       # v_floor <ns> <deploy>: exactly ONE Running pod (selected by the Deployment's own selector) and its image is redis:8.12.1-alpine, and the server reports 8.12.1
  local ns=$1 d=$2 sel
  sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
  kubectl get pod -n $ns -l "$sel" -o json | python3 -c '
import sys, json
ps = [p for p in json.load(sys.stdin)["items"] if p["status"].get("phase") == "Running" and not p["metadata"].get("deletionTimestamp")]
imgs = sorted({c["image"] for p in ps for c in p["status"].get("containerStatuses", [])})
print("PODS", len(ps), imgs)
ok = len(ps) == 1 and imgs == ["docker.io/library/redis:8.12.1-alpine"]
print("FLOOR_OK" if ok else "FLOOR_FAIL"); sys.exit(0 if ok else 1)' \
  && kx $ns $d redis-cli info server | tr -d '\r' | grep -i '^redis_version:8\.12\.1$'
}
leg_commit() {    # needs FILE SUBJ LEG; LOCAL commit only. --only builds the commit from HEAD + this one path (shared worktree)
  local msg; msg=$(mktemp /tmp/redis-fleet8121-leg$LEG.XXXXXX)
  printf '%s\n\n%s\n\n%s\n' "$SUBJ" "Plan redis-fleet-8.12.1, leg $LEG." "Co-Authored-By: <the executing session's attribution lines>" > "$msg"   # use the executing session's own trailer, never another session's
  git diff -- "$FILE"
  git commit --only "$FILE" -F "$msg" || { echo "COMMIT_FAILED: edit still UNCOMMITTED: git restore --source=HEAD --staged --worktree -- $FILE"; return 1; }
  [ "$(git log -1 --format=%s)" = "$SUBJ" ] || { echo "SUBJECT_MISMATCH - amend before push"; return 1; }
  git show --stat HEAD
}
leg_push() {      # needs LEG; re-runs the drain gate AFTER the ~3 min pre-commit hook and the rebase, right before the push
  # NOTE: --autostash stashes OTHER sessions' dirty plan files in this shared worktree and re-applies them; if the pop conflicts, STOP and resolve by hand, never drop the stash.
  git pull --rebase --autostash -q origin main || { echo PULL_REBASE_FAILED; return 1; }
  drain_gate $LEG || { echo "WAIT: NOT pushed, commit stays LOCAL. Re-run: LEG=$LEG leg_push   (abandon: confirm git log -1 --format=%s is YOURS, then git reset --soft HEAD~1 && git restore --source=HEAD --staged --worktree -- $FILE)"; return 1; }
  git push -q origin main
}
```
Before pasting a leg, read `git log -1 --format=%s` after each `leg_commit` (two sessions committing in the same second can swap message files).

### Leg 1: media/immich-redis

The gate prints `immich: active=0 wait=0 paused=0 prioritized=0 delayed=0 ...` and `DRAIN_OK`; anything else is WAIT (or the operator records the accepted loss of the queued jobs).
```bash
#   40c40
#   <               tag: 8.12.0-alpine
#   >               tag: 8.12.1-alpine
LEG=1; FILE=kubernetes/apps/media/immich/app/redis-helmrelease.yaml
SUBJ="chore(immich): redis 8.12.0-alpine -> 8.12.1-alpine (plan redis-fleet-8.12.1 leg 1)"
if drain_gate 1 && [ -z "$(git status --porcelain -- $FILE)" ]; then
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.12\.0-alpine$/\18.12.1-alpine/' $FILE
  [ -n "$(git status --porcelain -- $FILE)" ] && leg_commit && leg_push && wait_img media deploy/immich-redis redis:8.12.1-alpine && echo LEG1_APPLIED || echo "LEG1_NOT_APPLIED_OR_NOT_ROLLED (read the line above; if only the push waited: LEG=1 leg_push, then wait_img media deploy/immich-redis redis:8.12.1-alpine)"
else echo LEG1_NOT_APPLIED; fi
```
Then run the leg-1 gate in section 4 before leg 2.

### Leg 2: office/sure-redis, THEN restart sure-worker

The gate (`drain_gate 2`) prints schedule/retry/dead, each `queue:*` length and `busy_total`; it must read `schedule=0 retry=0 dead=0`, no non-zero queue, `busy_total=0`. The swap deletes those
sets and lists with no recovery, and a Sidekiq job mid-execution when sure-redis is replaced is lost with no trace (17 cron jobs make a busy worker plausible). The busy check MUST be taken before the swap:
after it the process hashes are wiped. The worker restart runs only as the `then` branch of the chain, so a refused/failed/WAIT chain never reaches it, and it first re-proves the new pod (`v_floor`).
```bash
#   36c36
#   <               tag: 8.12.0-alpine
#   >               tag: 8.12.1-alpine
LEG=2; FILE=kubernetes/apps/office/sure/app/redis-helmrelease.yaml
SUBJ="chore(sure): redis 8.12.0-alpine -> 8.12.1-alpine (plan redis-fleet-8.12.1 leg 2)"
rm -f /tmp/redis-fleet8121-sure-restarted /tmp/redis-fleet8121-sure-cron-empty
WANT=$(sed -n 's/^cron_jobs:default=//p' /tmp/redis-fleet8121-sure-cron-baseline); echo "baseline cron_jobs:default=$WANT"
[ "${WANT:-0}" -ge 1 ] 2>/dev/null || { echo "LEG2_REFUSED_NO_BASELINE (2 d)"; false; }
if drain_gate 2 && [ -z "$(git status --porcelain -- $FILE)" ]; then
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.12\.0-alpine$/\18.12.1-alpine/' $FILE
  if [ -n "$(git status --porcelain -- $FILE)" ] && leg_commit && leg_push && wait_img office deploy/sure-redis redis:8.12.1-alpine && v_floor office sure-redis; then
    kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r' | tee /tmp/redis-fleet8121-sure-cron-empty    # observation: expect 0 (the schedule vanished with the old pod)
    # wait for the worker heartbeat to re-register against the new redis, then require idle before restarting it
    R=; for i in $(seq 1 12); do
      R=$(kx office sure-redis sh -c 'B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "$(redis-cli scard processes) $B"' | tr -d '\r')
      echo "t=$((i*5))s processes/busy_total=$R"; [ "${R%% *}" -ge 1 ] 2>/dev/null && [ "${R##* }" = 0 ] && { echo SIDEKIQ_IDLE; break; }; sleep 5
    done
    if [ "${R%% *}" -ge 1 ] 2>/dev/null && [ "${R##* }" = 0 ]; then
      kubectl rollout restart deploy/sure-worker -n office && kubectl rollout status deploy/sure-worker -n office --timeout=300s && date -u +%s > /tmp/redis-fleet8121-sure-restarted && echo LEG2_APPLIED
    else echo "LEG2_PUSHED_WORKER_NOT_RESTARTED (sidekiq busy or unseen: wait, then re-run only the restart + rollout status lines; never restart a busy worker)"; fi
  else echo "LEG2_NOT_APPLIED_OR_NOT_ROLLED: sure-worker restart SKIPPED (if only the push waited: LEG=2 leg_push, wait_img office deploy/sure-redis redis:8.12.1-alpine, then the restart block)"; fi
else echo LEG2_NOT_APPLIED; fi
```
The one imperative step (`rollout restart`) has no GitOps equivalent: there is no way to order a restart after another Deployment's rollout. Run the leg-2 gate (section 4) before leg 3.

### Leg 3: office/nextcloud-redis (last; signs every user out)

Announce first. The password, wrapper and NetworkPolicy are not edited: only the image line changes, so `requirepass` is re-applied by the same wrapper from the same Secret item (never print it).
Pick a moment right AFTER a `nextcloud-cron` Job completed (schedule `*/5`) so the next tick lands on the new redis. The operator also confirms no large WebDAV/desktop-client upload is mid-transfer (the
request log carries no method lines, so this cannot be measured from the cluster): either wait, or record the acceptance that an in-flight upload fails with a lock error and the client retries.
```bash
#   52c52
#   <         image: redis:8.12.0-alpine
#   >         image: redis:8.12.1-alpine
kubectl get jobs -n office --sort-by=.metadata.creationTimestamp | grep nextcloud-cron | tail -2      # informational
LEG=3; FILE=kubernetes/apps/office/nextcloud/app/redis-deployment.yaml
SUBJ="chore(nextcloud): redis 8.12.0-alpine -> 8.12.1-alpine (plan redis-fleet-8.12.1 leg 3)"
if drain_gate 3 && [ -z "$(git status --porcelain -- $FILE)" ]; then
  sed -i '' 's/^\([[:space:]]*image:[[:space:]]*redis:\)8\.12\.0-alpine$/\18.12.1-alpine/' $FILE
  [ -n "$(git status --porcelain -- $FILE)" ] && leg_commit && leg_push && wait_img office deploy/nextcloud-redis redis:8.12.1-alpine && echo LEG3_APPLIED || echo "LEG3_NOT_APPLIED_OR_NOT_ROLLED (if only the push waited: LEG=3 leg_push, then wait_img office deploy/nextcloud-redis redis:8.12.1-alpine)"
else echo LEG3_NOT_APPLIED; fi
```

## 4. Verification (per leg, before the next leg starts)

Every gate below can fail; the failure it guards against is named. After a leg is pushed but before its gate passes, the next leg does NOT start.

**Leg 1 gate (immich-redis).**
```bash
v_floor media immich-redis                                   # FLOOR_FAIL / no output = old or two pods, or the server still reports 8.12.0
kx media immich-redis sh -c 'redis-cli -n 15 set __plan_verify ok EX 60 >/dev/null; redis-cli -n 15 get __plan_verify; redis-cli -n 15 del __plan_verify >/dev/null' | tr -d '\r'   # PASS: ok
for i in $(seq 1 18); do
  W=$(kx media immich-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"' | tr -d ' \r'); S=$(kx media immich-redis sh -c 'redis-cli --scan --pattern "immich_bull:*:stalled-check" | wc -l' | tr -d ' \r')
  echo "t=$((i*10))s blocking_workers=$W stalled_check_keys=$S"; [ "${W:-0}" -ge 15 ] && [ "${S:-0}" -ge 10 ] && { echo IMMICH_WORKERS_BACK; break; }; sleep 10
done
kubectl port-forward -n media svc/immich-server 12283:2283 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s http://127.0.0.1:12283/api/server/ping | grep -q '"res":"pong"' && echo IMMICH_PING_OK || echo IMMICH_PING_FAIL; kill $PF
```
PASS: `FLOOR_OK` + `redis_version:8.12.1`, `ok`, `IMMICH_WORKERS_BACK` (baseline 19 workers on 8.12.0; thresholds 15 / 10), `IMMICH_PING_OK`. FAIL `IMMICH_WORKERS_BACK` never printed (workers 0): server did not
re-attach: `kubectl rollout restart deploy/immich-server -n media` ONCE (image and DB unchanged), re-run. The round trip alone would pass against an empty redis with no workers, which is why the worker count is the contents gate.

**Leg 2 gate (sure-redis).** Refuses to judge unless the restart marker exists (else the OLD-schedule-free read would be meaningless).
```bash
[ -s /tmp/redis-fleet8121-sure-restarted ] || echo "SURE_SCHEDULE_NOT_ASSESSED_STOP (leg 2 never finished the worker restart)"
v_floor office sure-redis
WANT=$(sed -n 's/^cron_jobs:default=//p' /tmp/redis-fleet8121-sure-cron-baseline); echo "before-swap=$WANT after-swap=$(cat /tmp/redis-fleet8121-sure-cron-empty 2>/dev/null)"
for i in $(seq 1 12); do GOT=$(kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r'); echo "t=$((i*5))s cron_jobs:default=$GOT want=$WANT"; [ "$GOT" = "$WANT" ] && break; sleep 5; done
[ "$GOT" = "$WANT" ] && echo SURE_SCHEDULE_RESTORED || echo "SURE_SCHEDULE_FAIL (read smembers cron_jobs:default; never pass silently)"
kx office sure-redis redis-cli exists cron_job:default:sync_all_accounts | tr -d ' \r'    # PASS: 1
kx office sure-redis redis-cli scard processes | tr -d ' \r'                              # PASS: >= 1 (Sidekiq heartbeat)
kubectl port-forward -n office svc/sure 18085:80 >/dev/null 2>&1 & PF=$!; sleep 5; curl -s -o /dev/null -w 'sure /up http=%{http_code}\n' http://127.0.0.1:18085/up; kill $PF
```
PASS: `SURE_SCHEDULE_RESTORED`, the sync job key `1`, processes >= 1, `/up` 200. The "after-swap" value is an observation (expect 0: it proves the swap really wiped the schedule, i.e. the check can detect the failure).
If after-swap reads the full 17, the gate is not measuring a wipe: record it and rely on the sync-job-key and heartbeat lines.

**Leg 3 gate (nextcloud-redis).** Takes up to ~9 min (waits for the first nextcloud-cron Job after the swap; give the call a timeout >= 600000 ms).
```bash
v_floor office nextcloud-redis
kx office nextcloud-redis sh -c 'env -u REDISCLI_AUTH redis-cli ping' | grep -q NOAUTH && echo NOAUTH_CONTROL_OK || echo NOAUTH_CONTROL_FAIL     # unauthenticated must be REFUSED
[ "$(kx office nextcloud-redis redis-cli ping | tr -d '\r')" = PONG ] && echo AUTH_PONG_OK || echo AUTH_PONG_FAIL                              # authenticated must answer
SINCE=$(kubectl get pod -n office -l app=nextcloud-redis -o jsonpath='{.items[0].status.startTime}'); NPIP=$(kubectl get pod -n office -l app=nextcloud-notify-push -o jsonpath='{.items[0].status.podIP}'); echo "since=$SINCE notify-push-ip=$NPIP"
for i in $(seq 1 18); do C=$(kx office nextcloud-redis redis-cli client list | grep -c "addr=$NPIP:"); echo "t=$((i*10))s notify_push_clients=$C"; [ "${C:-0}" -ge 1 ] && { echo NOTIFY_PUSH_CONNECTED; break; }; sleep 10; done
kubectl logs -n office deploy/nextcloud-notify-push --since-time="$SINCE" | grep -ciE 'NOAUTH|WRONGPASS|AUTH failed'      # PASS: 0. NOT 'connection refused': notify-push retries that every second until redis is Ready (14 such lines on the 2026-12-01 roll = a HEALTHY roll). NOTIFY_PUSH_CONNECTED above is the positive control.
for i in $(seq 1 36); do
  N=$(kubectl get jobs -n office -o json | SINCE="$SINCE" python3 -c '
import sys, json, os
print(len([x for x in json.load(sys.stdin)["items"] if x["metadata"]["name"].startswith("nextcloud-cron-") and x["metadata"]["creationTimestamp"] > os.environ["SINCE"] and x["status"].get("succeeded") == 1]))')
  echo "t=$((i*10))s nextcloud-cron jobs succeeded after SINCE: $N"; [ "${N:-0}" -ge 1 ] && { echo NEXTCLOUD_CRON_OK; break; }; sleep 10
done
```
Attended: sign in to Nextcloud, open one file, then `kx office nextcloud-redis sh -c 'redis-cli --scan --pattern "PHPREDIS_SESSION:*" | wc -l'` must be >= 1
(0 after a successful sign-in means Nextcloud is not writing to this redis). PASS: `FLOOR_OK` + 8.12.1, `NOAUTH_CONTROL_OK` AND `AUTH_PONG_OK` (the pair guards a server that came up open or with the wrong password),
`NOTIFY_PUSH_CONNECTED`, 0 auth errors, `NEXTCLOUD_CRON_OK`, session count >= 1. Baseline dbsize 655; record the new value (it rebuilds from 0).

**Consumers not restarted (after every leg).** Re-run the section 2 d consumer listing into `/tmp/redis-fleet8121-consumers-after` and `diff` with `-before`. Expected differences: only the
leg's own consumers (sure-worker new pod after leg 2; nextcloud-notify-push may restart itself after leg 3). A restart count change on `immich-server`, `sure-web` or `nextcloud-*` after a leg that should not touch it is a failure to attribute.

**Window-wide controls.**
- Fleet image: `kubectl get deploy -A -o json | python3 ... redis:` (2 a) prints `8.12.1-alpine` for the three, and `readyReplicas == 1` for each.
- Firing alerts in media/office: rerun 2 e after the last leg; PASS `FIRING_IN_SCOPE []`. The window's Prometheus is shared infra (touches.shared monitoring).
- Renovate #675 is rebased to the six remaining files (`gh pr view 675 --json files --jq '[.files[].path]|length'` reads 6) or merged by Step 0 later: both fine. Reading 9 means the pushes did not land.
- `git log --oneline -3` shows exactly three `redis-fleet-8.12.1 leg N` commits by this plan; `helm-drift-detection`'s Helm-revision assertion will see exactly two bumped releases (immich-redis, sure-redis).

## 5. Rollback

All three members are non-persistent (`--save "" --appendonly no`, no volume), so the 8.12.0 binary starts empty with no on-disk format to refuse (nothing to restore from backup; there is no `retries` trick needed, unlike the 8.12.0 durable legs).
Revert only the failing leg; earlier passed legs stay.
```bash
cd /Users/mu/code/cberg-home-nextgen
git log --oneline -6 -- <that leg's FILE>                       # find the "plan redis-fleet-8.12.1 leg N" commit
git revert --no-edit <sha> && git log -1 --format=%s           # the subject must be the revert of YOUR leg before you push
git push origin main
```
Then confirm the cluster is back: `wait_img <ns> deploy/<name> redis:8.12.0-alpine` and `kx <ns> <name> redis-cli info server | grep redis_version` printing `redis_version:8.12.0`.
Consumer re-attach after a revert is the same restart cost as the forward roll:
- leg 1: workers return via the leg-1 gate (`IMMICH_WORKERS_BACK`), else `kubectl rollout restart deploy/immich-server -n media`. Queued jobs dropped by the roll are not recoverable; re-trigger from the Immich admin job page if the operator wants them.
- leg 2: the revert swap wipes the schedule AGAIN: run `kubectl rollout restart deploy/sure-worker -n office` once after the revert pod is Ready (idle check as in leg 2) and re-run the leg-2 gate against the baseline.
- leg 3: users are signed out again; run the leg-3 gate.
If a leg's `HelmRelease` shows Failed (leg 1 or 2): `flux get hr -n <ns> <name>` and `kubectl describe hr -n <ns> <name>`; the revert commit is still the fix (Helm upgrade remediation keeps `retries: 3`; no value changed).
Verify the rollback by the same contents gates, with the version line `8.12.0` instead of `8.12.1`.

## 6. Interference notes

- **Renovate #675** is the live hazard: see 1.3. If it is merged by hand or by a rule before this plan runs, all nine stores roll un-gated; the three PLAN members then
  read 8.12.1 and this plan retires (record what queued work was lost).
- **Step 0 at the same window** applies the six AUTO members once their cooldown ends (databases/redis, superset-redis-official, tube-archivist-redis, affine-redis,
  paperless-redis, open-webui sidecar). Those are restarts of shared brokers (paperless, affine, superset have in-flight celery/BullMQ work): if Step 0 moves them in the same slot they are not
  drain-gated by this plan; read the Step 0 report before starting leg 1 and keep them out of the legs' consumer diff (their consumers are not in `v_cons`).
- **Shared surfaces**: `monitoring` (Prometheus alert gate), the Nextcloud user population (sign-out), the Sure cron schedule (bank sync), the Immich job pipeline. No gateway, DNS, CNI, storage or auth change.
- **Not serialised against the nightly Longhorn backup** (23:00 UTC, finished before 03:30): these members have no volume.
- **Repo corrections noticed while planning** (not acted on): the `*sure-redis*` `reason` in `runbooks/auto-update-policy.yaml` (~line 656) still cites the superseded plan `redis-fleet-8.10.2`, so a reader following it lands on a dead plan; and `runbooks/lib/redis-fleet-8.12.0-helpers.sh` hard-codes 8.10.1/8.12.0 tags and must not be sourced for this plan.
