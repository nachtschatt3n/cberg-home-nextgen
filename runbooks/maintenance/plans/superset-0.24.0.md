---
plan_id: superset-0.24.0
component: superset
pr: 809                               # renovate/superset-0.x. Changes the version line ONLY. Do NOT merge it as is (section 1).
kind: chart
current: "0.23.1"                     # HelmRelease databases/superset, helm rev 67 (2026-12-17); app image apache/superset:6.1.0, digest-pinned in values
target: "0.24.0"                      # in https://apache.github.io/superset/index.yaml (checked 2027-01-01); appVersion 6.1.0, UNCHANGED
update_type: minor
risk: low                             # Low ONLY with the `runAsUser: 0` line from 3.1. With it, the rendered diff with our values is chart labels,
                                      # two checksums and one removed line in an unused config block. Without it, every Superset pod loses its
                                      # database driver and the web UI goes down.
est_duration_min: 35                  # pre-checks + dump 8 / commit, push, Flux 5 / helm upgrade + init Job 5 / gates + 15 min alert soak 17
needs_reboot: false
touches:
  namespaces: [databases]
  resources:
    - helmrelease/superset                    # the edit
    - deployment/superset                     # Recreate: web UI down about 1-2 min
    - deployment/superset-worker              # RollingUpdate, no PVC
    - deployment/superset-celerybeat          # RollingUpdate, no PVC
    - job/superset-init-db                    # helm post-upgrade hook, re-created; runs `superset db upgrade` (no-op) and `superset init`
    - secret/superset-config                  # chart-generated superset_config.py, one unused line removed
    - deployment/superset-pg18                # metadata DB; not edited, not restarted
    - deployment/superset-redis-official      # broker and cache; not edited, not restarted
    - job/db-dump-superset-pg18-pre0240       # created in 2.4 from cronjob/db-dump-superset-pg18
  shared: [monitoring]                        # read-only: G5 reads Prometheus
depends_on: []
conflicts_with:
  - redis-fleet-8.12.2                # both roll superset-worker/celerybeat, and its leg 2 swaps the broker that gates G3 and G4 read
  - helm-drift-detection              # changes spec of every HelmRelease, including superset; our upgrade and revert need a stable one
  - flux-oci-chart-sources            # swaps the chart-source layer our upgrade and git revert are delivered through
  - etcd-timeouts-5000-500            # restarts etcd on the control plane under the Flux push and revert path
exclusive: false
security_ref: null
capability_change: false              # same application code (same image digest), same user, same routes and login
rollback_class: git-revert            # image and database schema do not change, so nothing forward-only happens (gated by G3)
finding_refs: [F-fd6bcaaa]            # version finding "superset: chart 0.23.1 -> 0.24.0 (minor)"
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
generated: "2027-01-01"
premises:
  - id: hr-on-0.23.1
    why: "All baselines were taken on 0.23.1. If the chart already moved, check at once that runAsUser is still 0, then retire this plan."
    run: kubectl get helmrelease superset -n databases -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.23.1"
  - id: repo-pin-0.23.1
    why: "Step 3.1 replaces exactly this line once."
    run: grep -c '^      version. 0.23.1$' kubernetes/apps/databases/superset/app/helmrelease.yaml
    expect_exact: "1"
  - id: repo-has-no-runasuser
    why: "Step 3.1 adds the key. A second copy would be a duplicate YAML key."
    run: grep -c '^    runAsUser' kubernetes/apps/databases/superset/app/helmrelease.yaml
    expect_exact: "0"
  - id: bootstrap-still-installs-at-start
    why: "The reason runAsUser must stay 0. If the install is gone (drivers baked into an image), the pin is no longer needed: re-plan."
    run: grep -c '^      uv pip install --python /app/.venv/bin/python' kubernetes/apps/databases/superset/app/helmrelease.yaml
    expect_exact: "1"
  - id: hr-ready
    why: "A HelmRelease that already fails would hide whether the bump worked."
    run: kubectl get helmrelease superset -n databases -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: pods-run-as-root-today
    why: "Proves runAsUser 0 is the current state, so the pin preserves behaviour and does not raise privileges."
    run: kubectl get deploy superset superset-worker superset-celerybeat -n databases -o jsonpath='{.items[*].spec.template.spec.securityContext.runAsUser}'
    expect_exact: "0 0 0"
  - id: image-still-pinned-6.1.0
    why: "The no-migration claim rests on this digest staying the same across the chart bump."
    run: kubectl get deploy superset -n databases -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: apache/superset:6.1.0@sha256:16b50bbef6648912a79e3293d418fefa743ce555d36c5af6b85d859119ed7f88
  - id: selectors-match-target
    why: "spec.selector is immutable. These labels equal the 0.24.0 render, so no Deployment has to be deleted."
    run: kubectl get deploy superset superset-worker superset-celerybeat -n databases -o jsonpath='{range .items[*]}{.spec.selector.matchLabels}{end}'
    expect_exact: '{"app.kubernetes.io/component":"web","app.kubernetes.io/instance":"superset","app.kubernetes.io/name":"superset"}{"app.kubernetes.io/component":"worker","app.kubernetes.io/instance":"superset","app.kubernetes.io/name":"superset"}{"app.kubernetes.io/component":"celerybeat","app.kubernetes.io/instance":"superset","app.kubernetes.io/name":"superset"}'
  - id: bundled-redis-off
    why: "The new Redis password and NetworkPolicy defaults of 0.24.0 apply only to the bundled Redis, which we do not run."
    run: grep -A1 '^    redis:$' kubernetes/apps/databases/superset/app/helmrelease.yaml
    expect_contains: "enabled: false"
  - id: superset-secrets-wins
    why: "superset-env carries an empty REDIS_PASSWORD. superset-secrets must come last in envFrom so that its real password is used."
    run: kubectl get deploy superset -n databases -o jsonpath='{.spec.template.spec.containers[0].envFrom[*].secretRef.name}'
    expect_exact: "superset-env superset-secrets"
  - id: dump-cronjob-exists
    why: "Step 2.4 creates the pre-upgrade dump from it."
    run: kubectl get cronjob db-dump-superset-pg18 -n databases -o name
    expect_exact: "cronjob.batch/db-dump-superset-pg18"
---

# superset chart 0.23.1 -> 0.24.0

## 1. Summary & why held

Renovate PR #809 bumps the Apache Superset Helm chart. The auto-updater held it
because at major 0 the minor version is the breaking axis. **This time the hold
was right: merging PR #809 as it stands would take Superset down.**

Evidence: both chart tarballs diffed, `helm template` of both with our exact
`spec.values`, the chart's `UPGRADING.md`, and read-only checks in the live pods
(2027-01-01).

**The break: pods no longer run as root by default.** `UPGRADING.md`, 0.24.0
section 2:

> `runAsUser` now defaults to `1000` [...] instead of `0` [...] The image's
> virtualenv (`/app/.venv`) is owned by root, so a `bootstrapScript` that runs
> `pip install` / `uv pip install` [...] fails as uid 1000, and Superset starts
> without those packages. Set `runAsUser: 0` to restore the previous behavior,
> or bake the packages into a custom image.

Our `bootstrapScript` does exactly this: it installs `psycopg2-binary` (the
PostgreSQL driver) and `authlib` (the Authentik login) at every start. Our values
do not set `runAsUser`, so the new default would apply to the web, worker, beat
and init-db pods. Checked live: a process with uid 1000 has no write access to
the venv's `site-packages`. Step 3.1 therefore sets `runAsUser: 0` in the same
commit. That is today's state, not a new privilege.

**What changes once `runAsUser: 0` is set** (complete object-by-object diff of
the two renders):

- the `helm.sh/chart` label on every object;
- the `checksum/redis` and `checksum/superset_config.py` pod annotations, which
  roll the three Deployments once;
- one line, `"password": ""`, removed from `GLOBAL_ASYNC_QUERIES_RESULTS_BACKEND`.
  That feature flag is off here, so the block is not used.

The same 7 objects are rendered; no object is added or removed.

**The other points that were checked:**

- **Image and migrations:** `appVersion` is 6.1.0 in both charts and our values
  pin the image by digest. No migration can run. The live schema version is
  `4b2a8c9d3e1f (head)`; the init-db hook's `superset db upgrade` is a no-op.
- **Immutable selectors** (broke the 0.20 bump): `spec.selector.matchLabels` is
  identical in both renders and live. No Deployment needs deleting.
- **Redis auth** (broke the 0.20 bump): 0.24.0 turns on a generated password and
  a NetworkPolicy, but only for the bundled Redis. Ours is `redis.enabled: false`,
  and upstream states that a bring-your-own Redis "is unaffected". The render has
  no `superset-redis-auth` Secret and no NetworkPolicy. The password still comes
  from `superset-secrets` through `env('REDIS_PASSWORD')`, including our
  `config.resultsBackend` override.

## 2. Pre-checks

Run from the repo root on the Mac.

2.1 All premises must pass:
```bash
.venv/bin/python3 runbooks/plan-premises.py superset-0.24.0 --require-premises
```

2.2 The target chart is published. Expect `1`; `0` means STOP:
```bash
curl -s https://apache.github.io/superset/index.yaml | grep -c 'superset-0.24.0.tgz'
```

2.3 Record the baseline for G3:
```bash
kubectl exec -n databases deploy/superset-pg18 -- psql -U superset -d superset -tAc \
  "select version_num from alembic_version; select count(*) from dashboards; select count(*) from slices; select count(*) from ab_user; select count(*) from dbs;"
# 2027-01-01: 4b2a8c9d3e1f / 1 / 10 / 2 / 1
```

2.4 Take a fresh dump of the metadata database as a backstop:
```bash
kubectl create job -n databases db-dump-superset-pg18-pre0240 --from=cronjob/db-dump-superset-pg18
kubectl wait -n databases --for=condition=complete job/db-dump-superset-pg18-pre0240 --timeout=300s
kubectl logs -n databases job/db-dump-superset-pg18-pre0240 -c dump | tail -12
```
PASS: the log shows `OK   superset: <size>` (about 330 KB on 2026-12-31) and
`RESULT ok`. If the job fails, the wait times out or the size is far smaller:
STOP.

2.5 Silence the rollout noise as described in `docs/sops/application-update.md`
Step 1, for `namespace=databases` and `alertname=~Superset.*`, with a 1 h limit.
Note the silence id.

## 3. Steps

3.1 Edit the HelmRelease: the version **and** `runAsUser: 0`, together.
```bash
cat > /tmp/superset-0240-edit.py <<'EOF'
import sys
p = sys.argv[1]
s = open(p).read()
def once(old, new):
    global s
    assert s.count(old) == 1, f"not found exactly once: {old!r}"
    s = s.replace(old, new)
once("      version: 0.23.1\n", "      version: 0.24.0\n")
anchor = "    # Keep chart's default config Secret (contains bootstrap script"
once(anchor,
"    # MUST stay 0 while bootstrapScript below installs packages. Chart 0.24.0\n"
"    # changed this default from 0 to 1000, and /app/.venv is owned by root, so as\n"
"    # uid 1000 `uv pip install` fails and Superset starts without psycopg2 and\n"
"    # authlib (chart UPGRADING.md, 0.24.0 section 2; plan superset-0.24.0).\n"
"    runAsUser: 0\n"
"\n" + anchor)
open(p, "w").write(s)
print("ok")
EOF
python3 /tmp/superset-0240-edit.py kubernetes/apps/databases/superset/app/helmrelease.yaml
git diff kubernetes/apps/databases/superset/app/helmrelease.yaml
```
Expected diff (from a dry run on a scratch copy, 2027-01-01):
```
17c17
<       version: 0.23.1
---
>       version: 0.24.0
46a47,52
>
>     # MUST stay 0 while bootstrapScript below installs packages. Chart 0.24.0
>     # ... (3 more comment lines)
>     runAsUser: 0
```

3.2 Check the render before committing:
```bash
.venv/bin/python3 -c "import yaml;d=yaml.safe_load(open('kubernetes/apps/databases/superset/app/helmrelease.yaml'));yaml.safe_dump(d['spec']['values'],open('/tmp/superset-0240-values.yaml','w'))"
helm template superset superset --repo https://apache.github.io/superset --version 0.24.0 -n databases \
  -f /tmp/superset-0240-values.yaml > /tmp/superset-0240-render.yaml
grep -c 'runAsUser: 0$' /tmp/superset-0240-render.yaml                        # expect 4 (web, worker, beat, init-db)
grep -c -e 'runAsUser: 1000' -e 'runAsNonRoot' /tmp/superset-0240-render.yaml  # expect 0
```
Without the `runAsUser` line, the same render prints 0 and 5. In that case STOP
and do not commit.

3.3 Commit only this file, check it, and push:
```bash
git commit --only kubernetes/apps/databases/superset/app/helmrelease.yaml \
  -m "feat(superset): chart 0.23.1 -> 0.24.0, keep runAsUser 0 (plan superset-0.24.0)" \
  -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
git log -1 --format=%s      # must be the subject above
git show --stat HEAD        # exactly 1 file
git push
```
Do not merge PR #809. Renovate closes it by itself once `main` has 0.24.0.

3.4 The push webhook delivers the change. Wait for the HelmRelease (its own
timeout is 15 min):
```bash
kubectl wait -n databases helmrelease/superset --for=jsonpath='{.status.history[0].chartVersion}'=0.24.0 --timeout=20m
kubectl wait -n databases helmrelease/superset --for=condition=Ready --timeout=16m
```
If Helm reports `field is immutable`, STOP and roll back. Do not delete any
Deployment.

## 4. Verification

**G1: the new chart runs, still as root.**
```bash
kubectl get helmrelease superset -n databases -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}{"\n"}'
# PASS: 0.24.0 deployed
kubectl get deploy superset superset-worker superset-celerybeat -n databases -o jsonpath='{.items[*].spec.template.spec.securityContext.runAsUser}{"\n"}'
# PASS: 0 0 0.  FAIL: any 1000
kubectl get deploy superset superset-worker superset-celerybeat -n databases
# PASS: all 1/1
```
`0.23.1 deployed` in the first line means that Flux rolled the upgrade back by
itself: FAIL.

**G2: the packages installed at start are really there.**

CONTENTS ASSERTION: the PostgreSQL driver and authlib import in all three new
pods, measured by the command below, compared to 2.9.9 and 1.3.0 (live baseline
2027-01-01). This is exactly what the new default would break.
```bash
for d in superset superset-worker superset-celerybeat; do
  kubectl exec -n databases deploy/$d -- python -c "import psycopg2,authlib;print(psycopg2.__version__,authlib.__version__)"
done
# PASS: three lines "2.9.9 (dt dec pq3 ext lo64) 1.3.0".  FAIL: ModuleNotFoundError
```

**G3: schema and data are unchanged.**

CONTENTS ASSERTION: schema version and row counts, measured by the 2.3 query,
compared to the 2.3 baseline. All five values must be equal. A different schema
version means that a migration ran: go to 5.2. Also check the hook:
```bash
kubectl get job superset-init-db -n databases -o jsonpath='{.metadata.creationTimestamp} {.status.succeeded}{"\n"}'
# PASS: created during this run, and 1
```

**G4: web, login, worker and Redis work.**
```bash
# web health. PASS: 200
kubectl exec -n databases deploy/superset -c superset -- curl -s -o /dev/null -w '%{http_code}\n' localhost:8088/health
# login hands over to Authentik. PASS: 302 and a count of 1
kubectl exec -n databases deploy/superset -c superset -- curl -s -o /dev/null -w '%{http_code}\n' localhost:8088/login/authentik
kubectl exec -n databases deploy/superset -c superset -- curl -s -o /dev/null -w '%{redirect_url}\n' localhost:8088/login/authentik | grep -c '/application/o/authorize/'
# worker answers through the password-protected broker. PASS: pong, 1 node online
kubectl exec -n databases deploy/superset-worker -c superset -- timeout 60 celery --app=superset.tasks.celery_app:app inspect ping
# SQL Lab results backend logs in to Redis. PASS: RedisCache True
kubectl exec -n databases deploy/superset -c superset -- python -c "
from superset.app import create_app
b = create_app().config['RESULTS_BACKEND']
print(type(b).__name__, b._read_client.ping())" 2>/dev/null | tail -1
```
All five were run on 0.23.1 on 2027-01-01 and printed the PASS values. A Redis
password problem shows as `AuthenticationError`, an empty last line, or `No nodes
replied within time constraint`.

**G5: no alerts after 15 minutes.** Delete the 2.5 silence when G1 to G4 pass,
then wait 15 min.
- CONTROL: alertname SupersetPodNotReady — must not be firing.
- CONTROL: alertname SupersetPodCrashLooping — must not be firing.
- CONTROL: metric kube_pod_container_status_restarts_total — the series for the
  new `superset-*` pods exist, and each increase over 15 min is 0.
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null & PF=$!
sleep 3
curl -s 'http://localhost:19090/api/v1/query' --data-urlencode 'query=increase(kube_pod_container_status_restarts_total{namespace="databases",pod=~"superset-.*"}[15m])' \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(len(r),[x['metric']['pod']+'='+x['value'][1] for x in r])"
curl -s http://localhost:19090/api/v1/alerts \
  | python3 -c "import sys,json;print([a['labels']['alertname'] for a in json.load(sys.stdin)['data']['alerts'] if a['labels']['alertname'].startswith('Superset') and a['state']=='firing'])"
kill $PF
```
PASS: the first list contains the new web, worker and beat pods, every value is
0, and the second list is `[]`. An empty first list is a FAIL (no measurement).

## 5. Rollback

5.1 **Normal case (any gate fails, schema version unchanged).**
```bash
git revert --no-edit <sha from 3.3>
git show --stat HEAD        # exactly 1 file
git push
kubectl wait -n databases helmrelease/superset --for=jsonpath='{.status.history[0].chartVersion}'=0.23.1 --timeout=20m
kubectl wait -n databases helmrelease/superset --for=condition=Ready --timeout=16m
```
The revert also removes the `runAsUser` line. That is safe, because 0.23.1
defaults to 0. Selectors are the same in both directions. The cluster is back
when G2, G3 and G4 pass again and the first G1 line prints `0.23.1 deployed`.

If Flux already rolled back by itself, `chartVersion` already reads 0.23.1. Still
push the revert, so that git matches the cluster.

5.2 **Only if G3 shows a different schema version.** This is not expected, since
the image is the same. Do 5.1 first: 0.23.1 runs the same image, so the newer
schema fits it. Restore the 2.4 dump only if Superset is still broken and the
schema is the cause. Follow `docs/sops/backup.md`, restore into a scratch
instance first, and do it only with the operator present.

## 6. Interference notes

- **PR #809 is a trap.** Its CI checks are green, because a render check cannot
  see that the bootstrap install fails at run time. If somebody merges it before
  this plan runs, add `runAsUser: 0` straight away (fix forward) or revert.
- **Downtime:** the web UI is away for about 1 to 2 minutes (`Recreate`). Worker
  and beat roll. The database and Redis do not restart.
- **Internet access at start:** every pod start downloads two packages. This is
  not new, but the roll fails if the package index cannot be reached. G2 would
  show it.
- **Nightly dump:** do not run this across 21:18 UTC, when
  `db-dump-superset-pg18` runs.
- **Conflicts:** the reasons are in the frontmatter. The other plans do not list
  `superset-0.24.0` yet.
- **Not in this plan:** running Superset as a non-root user. It needs the two
  packages in a location that uid 1000 can write to, or in an image of our own.
  That is a separate change.
