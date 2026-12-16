---
plan_id: absenty-production-rebaseline
component: absenty
pr: null                              # self-owned image; no Renovate PR (REBUILD lane)
kind: image
current: "production-20261102132014"
target: "production-<ts> = the production ImagePolicy latestRef at execution (newest same-source weekly rebuild; created after production HEAD 7cc71917)"
update_type: security                 # same-source rebuild roll; the driver is F-fb685199
risk: low                             # one Deployment, strategy Recreate, no source change,
                                      # no migration (db/ untouched since the deployed build,
                                      # §1), rollback is a one-line pin that sticks while
                                      # the production automation is suspended.
est_duration_min: 30                  # 5 pre-checks + 5 commit/push + <=10 Flux roll +
                                      # 5 §4 gates + 5 hand-off capture (§4.5)
needs_reboot: false
touches:
  namespaces: [my-software-production]
  resources:
    - helmrelease/absenty               # my-software-production: one tag line (line 32)
    - deployment/absenty                # Recreate: ~1 min of app downtime
    - "ghcr.io/nachtschatt3n/absenty"
  shared: []                            # no build (pulls an EXISTING tag), no route,
                                        # no datastore, no node action
depends_on: []
# 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
conflicts_with:
  - absenty-drop-npm-runtime            # (d) depends_on; needs >=24h soak + re-baseline between windows; same helmrelease/absenty
  - app-template-5.4.0                  # (a) same object: helmrelease/absenty file; (c) section 4 gates muddied
  - talos-linux-1.14.6                  # (b) node roll drains absenty + detaches its Longhorn RWO volumes mid-roll
  - longhorn-priority-class-critical    # (a)+(b) scales absenty to 0, detaches/re-attaches its Longhorn volumes
  - longhorn-1.13.0                     # (b) one-way storage-layer roll under absenty's Recreate re-attach
  - etcd-timeouts-5000-500              # (b) etcd restarts + IUA push freeze vs this plan's automation-suspended premise
  - flux-reconciler-impersonation       # (b) swaps the Flux reconcile identity that applies this roll/rollback
  - helm-drift-detection                # (a) new spec field on helmrelease/absenty = new generation of the same object
exclusive: false
security_ref: F-fb685199              # detail is DB-only (docs/sops/vulnerability-disclosure.md)
capability_change: false              # same source SHA, same bundle inputs, same chart:
                                      # a rebuild of what already runs, nothing new it can do
rollback_class: git-revert            # revert the one-line pin; nothing forward-only (§5)
finding_refs: [F-fb685199]            # keyed on the deployed tag production-20261102132014;
                                      # it leaves the board when that tag stops running.
review: ready-for-go@2026-12-16   # plan-reviewer 2026-12-16 (sweep ef0eb1db): premises 4/4 PASS; nonblocking #2 (no amend) + #3 (carry TAG) applied; #1,#4-#7 open
status: vetted
window: null   # nightly-eligible: risk low, AUTO-NIGHT (capability_change false +
               # git-revert), 30 min << 70-min nightly budget, no browser step.
               # absenty-drop-npm-runtime depends_on this plan and needs it landed
               # >= 24h before its own (sun-attended) slot.
premises:
  - id: production-still-on-pre-head-build
    why: >-
      The roll's starting point. production-20261102132014 (created
      2026-11-02T13:23:07Z) predates production HEAD 7cc71917
      (2026-11-03T00:16:09Z). If this fails because the deployment already runs
      a newer production-<ts>, the work is ALREADY APPLIED: retire the plan, do
      not re-run it.
    run: kubectl get deploy -n my-software-production absenty -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/nachtschatt3n/absenty:production-20261102132014
  - id: policy-latest-is-current-source
    why: >-
      The roll target is read from the ImagePolicy at execution. The tag
      timestamp is the CI build time in UTC (production-20261207164738 was
      created 16:50:19Z), so a tag dated 2026-11-04 or later was built after
      7cc71917 existed; together with production-source-is-unchanged that makes
      it a 7cc71917 build. Rejects production-20261102132014 and the
      production-v1.0.0-<sha> tag family (both tested 2026-12-14). The registry
      `created` field cannot be read by a premise (curl/python3 are refused),
      so §2 step 2 asserts it with the executor.
    run: kubectl get imagepolicy -n my-software-production absenty -o jsonpath='{.status.latestRef.tag}'
    expect_matches: '^production-(2026(110[4-9]|11[1-3]\d|12[0-3]\d)|202[7-9]\d{4})\d{6}$'
  - id: production-source-is-unchanged
    why: >-
      Same-source means the weekly rebuild ran on 7cc71917. Any merge into
      `production` changes what the newest tag contains; then this is no longer
      a re-baseline. Reads the local remote-tracking ref, so §2 step 1 fetches
      first.
    run: git --git-dir=/Users/mu/code/absenty/.git rev-parse origin/production
    expect_exact: 7cc71917caacf5d4d9d13a0e220b8a3406618560
  - id: production-automation-is-suspended
    why: >-
      The hand-pin (and the rollback pin) sticks only while the production
      ImageUpdateAutomation is suspended (committed 6194c9f11). If someone lifts
      the suspend first, the automation rolls production by itself and this
      plan's rollback would be rewritten back by a fluxcdbot commit.
    run: kubectl get imageupdateautomation -n my-software-production absenty-image-updates -o jsonpath='ready={.status.conditions[?(@.type=="Ready")].status} suspend=[{.spec.suspend}]'
    expect_exact: "ready=True suspend=[true]"
# auto_execute RETIRED 2026-08-26 (P2.1b) — execution class is now DERIVED
# from capability_change/rollback_class per runbooks/autonomy-policy.yaml.
sops_refs:
  - docs/sops/self-built-image-rebuild.md
  - docs/sops/application-update.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-14"
---

# absenty: roll production to the current-source weekly rebuild

## 1) Summary & why held

Split out of `absenty-drop-npm-runtime` §2.0 on 2026-12-14 (reviewer
correction): that section was a prerequisite with no owner in the pipeline. It
sat undone from 2026-12-12 while F-fb685199 stayed open on the old image.

Production runs `production-20261102132014`. That build predates production
HEAD `7cc71917`, the 2026-11-03 package-lock merge #95. The production
ImageUpdateAutomation has been suspended since 2026-09-20 (`6194c9f11`). Since
then the weekly no-cache rebuild has published four newer same-source tags that
never rolled (measured from GHCR on 2026-12-14 08:20Z):
`production-20261116132818`, `-20261123154901`, `-20261130164901` and
`-20261207164738`. This plan pins production to the newest one (the ImagePolicy
`latestRef` at execution time) and does nothing else.

**Why it is held and not auto-applied.** absenty is a self-built image in the
REBUILD lane (coverage: "rebuild in its source repo"), and its production
automation is deliberately suspended. A suspended automation means a human or
plan bumps production, and nothing else does.

**Two purposes:**

1. **Security.** F-fb685199 is keyed on the deployed tag. A no-cache rebuild
   re-pulls the base layers, so the newer build is the only remedy we have for
   the OS-layer part (we bump, we never rebuild-to-patch a third-party base;
   this IS our own image's normal weekly rebuild). The npm-bundled part stays
   until `absenty-drop-npm-runtime`. Read what remains off the finding record,
   never off this file:
   `runbooks/policy-cli.py finding list --section security --grep absenty`.
2. **Same-source baseline for `absenty-drop-npm-runtime`.** That plan's §7.5
   compares the production pod before and after its Dockerfile split. The
   comparison only means something if the "before" pod is a 7cc71917 build.
   §4.5 below captures that baseline.

**Source delta between the deployed build and the target: measured, not
assumed.** In the absenty repo, the last `production` commit before the
deployed build's 2026-11-02T13:20:14Z timestamp is `828c84d1`.
`git diff --stat 828c84d1 7cc71917` lists 3 files: `package.json`,
`package-lock.json` and the CI workflow. There is **no `db/` change** (so
`db:prepare` in the CMD has no migration to run) and no `Gemfile.lock`
change. The JS dependency bumps can legitimately change the served bundle
bytes, so this plan does NOT require the fingerprints to match the old pod. It
requires them to be internally consistent (§4.2) and records them (§4.5).

## 2) Pre-checks

```bash
cd /Users/mu/code/absenty && git fetch origin      # refresh the ref the SHA premise reads
cd /Volumes/MacOffload/code/cberg-home-nextgen
# 1. all four premises PASS (run AFTER the fetch):
.venv/bin/python3 runbooks/plan-premises.py absenty-production-rebaseline --require-premises
# 2. the policy tag is a current-source build per the REGISTRY `created` field
#    (premises cannot curl; this is the executor-side half of policy-latest-is-current-source).
TAG=$(kubectl get imagepolicy -n my-software-production absenty -o jsonpath='{.status.latestRef.tag}')
echo "TAG=$TAG"
for T in "$TAG" production-20261102132014; do        # second line = KNOWN-BAD control
GHT="$(gh auth token)" TAG="$T" python3 -I - <<'PY'
import base64, json, os, sys, urllib.request
repo, tag = "nachtschatt3n/absenty", os.environ["TAG"]
HEAD = "2026-11-03T00:16:09Z"          # production HEAD 7cc71917 commit time, UTC
b = base64.b64encode(("x:" + os.environ["GHT"]).encode()).decode()
tok = json.load(urllib.request.urlopen(urllib.request.Request(
    f"https://ghcr.io/token?service=ghcr.io&scope=repository:{repo}:pull",
    headers={"Authorization": "Basic " + b})))["token"]
def get(u, acc=None):
    h = {"Authorization": "Bearer " + tok}
    if acc: h["Accept"] = acc
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers=h)))
m = get(f"https://ghcr.io/v2/{repo}/manifests/{tag}",
        "application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json")
created = get(f"https://ghcr.io/v2/{repo}/blobs/{m['config']['digest']}")["created"][:19] + "Z"
ok = created > HEAD
print(f"{tag} created={created} HEAD={HEAD} layers={len(m['layers'])} "
      f"compressed_MB={round(sum(l['size'] for l in m['layers'])/1048576, 1)} {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok else 1)
PY
done
#   EXPECT: line 1 PASS (the target), line 2 FAIL (the deployed pre-HEAD build).
#   If line 2 does not print FAIL, the check is broken: STOP.
# 3. the app is healthy before we touch it:
kubectl get pods -n my-software-production -l app.kubernetes.io/name=absenty     # 1/1, 0 restarts
```

These were measured on 2026-12-14 at 08:20Z, while the ImagePolicy was still at
`production-20261207164738` (today's Monday rebuild normally lands between
13:00 and 17:00 UTC):

```
production-20261207164738 created=2026-12-07T16:50:19Z HEAD=2026-11-03T00:16:09Z layers=15 compressed_MB=358.6 PASS
production-20261102132014 created=2026-11-02T13:23:07Z HEAD=2026-11-03T00:16:09Z layers=15 compressed_MB=356.1 FAIL
```

The known-bad line exits 1. A `created` from an earlier build means CI re-tagged
a cached image (trap 5 in `docs/sops/self-built-image-rebuild.md`). When that
happens the step prints FAIL: STOP.

## 3) Steps

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
# TAG MUST be the value §2 step 2 verified against the registry -- carry it, do not re-pick.
# If the ImagePolicy moved since §2 (a rebuild landed), ABORT and re-run §2 (review 2026-12-16 #3).
: "${TAG:?ABORT: TAG from §2 step 2 is not set in this shell}"
TAG_NOW=$(kubectl get imagepolicy -n my-software-production absenty -o jsonpath='{.status.latestRef.tag}')
[ "$TAG_NOW" = "$TAG" ] || { echo "ABORT: ImagePolicy moved $TAG -> $TAG_NOW since §2; re-run §2"; exit 1; }
# guard (same rule as the premise; dry-tested 2026-12-14: production-20261207164738 OK,
# production-20261102132014 / production-v1.0.0-fd186b3 / empty -> ABORT):
printf '%s\n' "$TAG" | grep -Eq '^production-(2026(110[4-9]|11[1-3][0-9]|12[0-3][0-9])|202[7-9][0-9]{4})[0-9]{6}$' \
  || { echo "ABORT: '$TAG' is not a current-source production tag"; exit 1; }
sed -i '' "s/tag: production-20261102132014 # /tag: $TAG # /" \
  kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml
git diff kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml
#   expect exactly ONE changed line (32); dry-run on a scratch copy 2026-12-14 with
#   TAG=production-20261207164738 printed:
#   32c32
#   <               tag: production-20261102132014 # {"$imagepolicy": "my-software-production:absenty:tag"}
#   >               tag: production-20261207164738 # {"$imagepolicy": "my-software-production:absenty:tag"}
git commit --only kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml \
  -m "fix(absenty): roll production to current-source build $TAG (absenty-production-rebaseline)"
git show --stat HEAD        # must list EXACTLY the helmrelease path under YOUR subject. If HEAD is not
                            # yours (another session committed on top), NEVER amend -- find your commit
                            # with `git log`, and STOP for the operator (review 2026-12-16 #2).
git push
# wait for the roll: read the LIVE POD, never the HelmRelease Ready status
for i in $(seq 1 40); do
  IMG=$(kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty \
        -o jsonpath='{.items[*].spec.containers[0].image}')
  [ "$IMG" = "ghcr.io/nachtschatt3n/absenty:$TAG" ] && { echo "rolled: $IMG"; break; }
  sleep 15
done
```

A pod that has not rolled after 10 minutes is a FAIL. Check
`flux -n my-software-production get helmrelease absenty` and the HelmRelease
events before going further.

## 4) Verification

**4.1 The live pod runs the target and is healthy.**

```bash
kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.spec.containers[0].image}{"\t"}{.status.containerStatuses[0].ready}{"\t"}{.status.containerStatuses[0].restartCount}{"\n"}{end}'
#   EXPECT: exactly one row, image == ghcr.io/nachtschatt3n/absenty:$TAG, true, 0
```

CONTENTS ASSERTION: the running production artifact is the current-source build.
It is measured by 4.1 (live pod image == `$TAG`) and §2 step 2 (registry
`created` > 2026-11-03T00:16:09Z) and compared with the pre-change
`production-20261102132014`. The known-bad control in §2 step 2 prints FAIL for
that older tag.

**4.2 The served page: 200, with markup, with fingerprinted assets (self-contained).**

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
S="${SCRATCHPAD:?export SCRATCHPAD=<this session's scratchpad directory> first}"
P=$((20000 + RANDOM % 9999))
kubectl -n my-software-production port-forward svc/absenty $P:3000 >/dev/null 2>&1 & PF=$!   # port 3000, NOT 80
sleep 3
curl -s -o /dev/null -w 'root:    status=%{http_code} size=%{size_download}\n' http://127.0.0.1:$P/
curl -s -o "$S/signin.html" -w 'sign_in: status=%{http_code} size=%{size_download}\n' \
  http://127.0.0.1:$P/users/sign_in
PORT=$P python3 - "$S/signin.html" <<'PY'
import hashlib, os, re, subprocess, sys
base = 'http://127.0.0.1:' + os.environ['PORT']
html = open(sys.argv[1]).read()
refs = sorted(set(re.findall(r'/assets/[A-Za-z0-9._/-]+-[0-9a-f]{64}\.(?:js|css)', html)))
print('fingerprinted refs:', len(refs))          # CONTROL: must be >= 3, else the gate did not run
ok = len(refs) >= 3 and len(html) > 1000
for a in refs:
    body = subprocess.run(['curl', '-s', base + a], capture_output=True).stdout
    same = hashlib.sha256(body).hexdigest() == re.search(r'-([0-9a-f]{64})\.', a).group(1)
    big  = len(body) > 1000
    html_error = body.lstrip().startswith(b'<!DOCTYPE')
    ok &= same and big and not html_error
    print(f'{a[:64]:64s} bytes={len(body):>9} sha==url:{same} html_error:{html_error}')
print('GATE', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
PY
RC=$?
kill $PF 2>/dev/null
echo "4.2 rc=$RC"        # 0 = PASS; anything else = roll back (§5)
```

CONTENTS ASSERTION: the new pod serves a working asset bundle. This is measured
by 4.2. It needs at least 3 fingerprinted refs, each fetched body must have a
sha256 equal to the 64-hex in its own URL, each must be larger than 1000 bytes,
and none may be an HTML error page.

- **Measured 2026-12-14 on the pre-change pod** (`production-20261102132014`):
  `root: status=302 size=0`, `sign_in: status=200 size=7785`, 3 refs, all
  `sha==url:True`, `GATE PASS`, rc=0.
- **Known-bad, 2026-12-14:** the identical block pointed at `/` instead of
  `/users/sign_in` (a zero-byte 302) printed `fingerprinted refs: 0`,
  `GATE FAIL`, rc=1. On 2026-12-12 the same python block with the forward down
  printed `bytes=0 sha==url:False` ×3 and `GATE FAIL`. Either way the gate can fail.
- No browser step: the source and bundle inputs are the deployed build's plus
  JS dependency patch bumps, and `sha==url` on all three assets proves the
  browser receives the complete bundle the page references.

**4.3 Alerting and readiness, 15 min after the roll (named instruments).**

CONTROL: alertname AbsentyPodNotReady — must be NOT firing 15 min after the roll.
CONTROL: alertname AbsentyPodCrashLooping — must be NOT firing 15 min after the roll.
CONTROL: metric kube_pod_status_ready — `count(kube_pod_status_ready{namespace=~"my-software-(production|development)",pod=~"absenty-.*",condition="true"} == 1)` must be 2 (one pod per lane).

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
P=$((20000 + RANDOM % 9999))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!
sleep 3
q() { curl -s --get "http://127.0.0.1:$P/api/v1/query" --data-urlencode "query=$1" \
      | python3 -c "import sys,json;print([r['value'][1] for r in json.load(sys.stdin)['data']['result']])"; }
q 'count(ALERTS{alertstate="firing",alertname=~"AbsentyPodNotReady|AbsentyPodCrashLooping"}) or vector(0)'   # EXPECT ['0']
q 'count(ALERTS{alertstate="firing"}) or vector(0)'   # CONTROL: >= ['1'] (always-firing heartbeat) = the query reaches Prometheus
q 'count(kube_pod_status_ready{namespace=~"my-software-(production|development)",pod=~"absenty-.*",condition="true"} == 1)'   # EXPECT ['2']
kill $PF 2>/dev/null
```

This block was measured on 2026-12-14 (before any change): gate `['0']`,
all-firing control `['4']`, ready pods `['2']`. `plan-premises.py --controls`
with `--prom-url` printed PASS, so all three instruments exist. **Known-bad,
same day:** the identical `ALERTS{alertstate="firing",alertname=~...}` shape
pointed at the always-firing `Watchdog` returned `['1']`, which shows the gate
does report a firing alert. An empty list `[]` from the ready-pods query is a
FAIL (no series), never a pass.

**4.4 Hand-off capture for `absenty-drop-npm-runtime` (record it, do not gate on it).**

Paste the output into the execution record. That plan's re-plan copies it into
its §4.2, §4.4, §4.5 and §7.3, together with its `artifact-under-test-is-unchanged`
premise, in a single edit:

```bash
# (a) the three served fingerprints + (b) five on-disk digests  -> that plan's §4.5
P=$((20000 + RANDOM % 9999))
kubectl -n my-software-production port-forward svc/absenty $P:3000 >/dev/null 2>&1 & PF=$!
sleep 3
curl -s http://127.0.0.1:$P/users/sign_in | grep -oE '/assets/[A-Za-z0-9._/-]+-[0-9a-f]{64}\.(js|css)' | sort -u
kill $PF 2>/dev/null
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'cd /app/app/assets/builds && find . -type f | sort | xargs sha256sum'
# (c) node inventory of the running pod  -> that plan's §7.2 CONTROL (all PRESENT expected here)
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'for b in node npm npx corepack yarn nodezzz; do
     if command -v $b >/dev/null 2>&1; then echo "PRESENT $b"; else echo "absent  $b"; fi
   done
   if [ -d /usr/local/lib/node_modules ]; then echo "PRESENT node_modules"; else echo "absent  node_modules"; fi'
# (d) layer bytes (registry, §2 step 2 already printed compressed_MB for $TAG) and
#     node-pkg count -> that plan's §4.2 / §4.4 / §7.1 CONTROL
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json \
  --severity CRITICAL "ghcr.io/nachtschatt3n/absenty:$TAG" | python3 -c "
import sys, json
d = json.load(sys.stdin)
n = sum(len(r.get('Packages') or []) for r in d.get('Results', []) if r.get('Type') == 'node-pkg')
print('node-pkg packages:', n, 'created:', d['Metadata']['ImageConfig']['created'])"
```

Reference values from 2026-12-12/14. The new tag may differ, and the capture
exists to find out:

- On `production-20261102132014`: the three fingerprints and five digests are
  listed in `absenty-drop-npm-runtime` §4.5.
- Node inventory on 2026-12-14: `PRESENT` for node, npm, npx, corepack and
  node_modules; `absent` for yarn and the `nodezzz` negative control.
- `production-20261207164738`: 151 node-pkg packages, 358.6 MB compressed.

## 5) Rollback

The production automation is suspended (premise `production-automation-is-suspended`),
so a pin sticks. Nothing here is forward-only. There is no migration (§1), no
PVC change and no data write.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git revert --no-edit <the roll commit>      # restores line 32 to production-20261102132014
#   (equivalent, dry-tested 2026-12-14 on a scratch copy and byte-identical to the original:
#    sed -i '' "s/tag: $TAG # /tag: production-20261102132014 # /" kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml)
git show --stat HEAD        # YOUR revert, only the helmrelease path; never amend a foreign HEAD
git push
kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty \
  -o jsonpath='{range .items[*]}{.spec.containers[0].image}{"\t"}{.status.containerStatuses[0].ready}{"\n"}{end}'
#   EXPECT: ghcr.io/nachtschatt3n/absenty:production-20261102132014  true
```

Then re-run 4.2 against the rolled-back pod and expect `GATE PASS`. After a
rollback F-fb685199 stays open, which is the state before this plan. Record
why in the execution record so that `absenty-drop-npm-runtime` is not
re-planned against a baseline that never landed.

## 6) Interference notes

- **Downtime:** `strategy: Recreate` (live, 2026-12-14), so the app is down for
  about one pod start. Nightly is fine (owner rule: interruption OK, data loss
  not).
- **`conflicts_with`:**
  - `app-template-5.4.0` re-renders the same absenty HelmReleases.
  - `talos-linux-1.14.6` reboots evict the pod mid-roll.
  - `kube-prometheus-stack-94.7.1` restarts kube-state-metrics, the source of
    §4.3's `kube_pod_status_ready`.
- **No ARC build:** this plan pulls an existing tag. It does not touch
  `arc-build`.
- **The Monday rebuild is harmless here.** It publishes at 13:00–17:00 UTC; the
  nightly runs at 02:30 UTC. If a newer tag appears between review and
  execution, the ImagePolicy read in §3 picks it up, and the premise plus the
  §2 `created` check gate it.
- **After this lands, `absenty-drop-npm-runtime` must be re-planned.** Its
  `artifact-under-test-is-unchanged` premise names `<BASELINE_TAG>` and fails
  closed. `plan-refine.py` flags that as `premise-fail`, and the re-plan pastes
  §4.4's capture together with the actual `$TAG`. It needs a >= 24h soak on
  `$TAG` (pod 1/1, 0 restarts) before its own slot.
- **Freeze:** merge none of absenty's open dependabot PRs into `production`
  between this roll and `absenty-drop-npm-runtime` §9.1 step 4. Any such merge
  fails both plans' SHA premises (see that plan's §11.1).
