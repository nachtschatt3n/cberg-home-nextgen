---
plan_id: superset-0.23.1
component: superset
pr: 706                               # renovate/superset-0.x "feat(helm): update superset ( 0.22.8 → 0.23.1 )" - diff is the version line only
kind: chart
current: "0.22.8"                     # HelmRelease databases/superset, helm rev 66 (2026-09-12), app image apache/superset:6.1.0@sha256:16b50bbe (pinned in values)
target: "0.23.1"                      # published in https://apache.github.io/superset/index.yaml (verified 2026-12-14); appVersion 6.1.0 (UNCHANGED)
update_type: minor
risk: low                             # Hold is the 0.x-minor rule, not a real break. Rendered diff with OUR values (helm template 0.22.8 vs 0.23.1,
                                      # 2026-12-14) = chart labels + superset_init.sh checksum (one blank line; createAdmin false so the new
                                      # admin-from-secret block is not rendered) + ONE functional change: envFromSecrets (superset-secrets)
                                      # is now appended to the wait-for-postgres(-redis) INIT containers of superset, superset-worker,
                                      # superset-celerybeat and the superset-init-db hook Job. Selectors unchanged (no delete-recreate),
                                      # appVersion unchanged and image pinned (no alembic migration: head stays 4b2a8c9d3e1f).
est_duration_min: 35                  # pre-checks + manual dump 8 / commit+push+Flux 5 / helm upgrade incl. post-upgrade init Job ~25 s +
                                      # Recreate web + rolling worker/beat ~5 / gates incl. 15-min alert soak 15 / slack 2
needs_reboot: false
touches:
  namespaces: [databases]
  resources:
    - helmrelease/superset                    # the edit (kubernetes/apps/databases/superset/app/helmrelease.yaml)
    - deployment/superset                     # Recreate: web UI down ~1-2 min; init container envFrom gains superset-secrets
    - deployment/superset-worker              # RollingUpdate (no PVC); same init change
    - deployment/superset-celerybeat          # RollingUpdate (no PVC); same init change
    - job/superset-init-db                    # helm post-upgrade hook, before-hook-creation: re-created, runs `superset db upgrade` + `superset init`
    - secret/superset-env                     # chart-generated; content unchanged (read by init)
    - secret/superset-secrets                 # SOPS; READ ONLY, newly referenced by init containers; NOT edited
    - deployment/superset-pg18                # metadata DB (postgres 19.0); not edited, receives the no-op db upgrade
    - deployment/superset-redis-official      # broker/cache; not edited, worker/beat reconnect
    - job/db-dump-superset-pg18-pre0231       # created in §2.4 from cronjob/db-dump-superset-pg18 (writes to pvc/db-dumps, cifs-db-dumps, Retain)
    - httproute/superset                      # unchanged; 503 during the web Recreate
  shared: [monitoring, flux]                        # §4 reads Alertmanager/Prometheus (SupersetPod* alerts); read-only
depends_on: []
# 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
conflicts_with:
  - kube-prometheus-stack-94.7.1      # (c) kps replaces kube-state-metrics, the source of G5's restart-count series
  - redis-fleet-8.12.2                # (a)+(c) both edit superset-redis-official/worker/celerybeat; gates collide both ways
  - helm-drift-detection              # (a)+(c) P1 patches helmrelease/databases/superset; its rev/values gate needs a stable HR
  - flux-oci-chart-sources            # (b) swaps the flux-source layer superset's delivery and git-revert rollback ride on
  - talos-linux-1.14.6                # (b) rolls all nodes + etcd upgrade; restarts superset-pg18 and its Longhorn replicas
  - etcd-timeouts-5000-500            # (b) restarts etcd on all CP nodes + freezes Flux pushes; our deploy/revert path runs through it
  - longhorn-1.13.0                   # (b) swaps storage engine under superset-pg18-data; §2.4 dump, G3 and 5.2 restore depend on it
  - longhorn-priority-class-critical  # (b) full storage downtime, pg18 scaled to 0, 60 HRs suspended; HR delivery/init-db/G3 cannot run
  - envoy-gateway-1.10.1              # (b)+(c) rolls envoy-internal + k8s-gateway DNS; G4 browser login via Authentik cannot be judged
  - flux-reconciler-impersonation     # (b) swaps the SA helm/kustomize-controller apply under; RBAC change under our upgrade/revert
exclusive: false
security_ref: null                    # no security driver (brief: security evidence none)
capability_change: false              # same app (6.1.0, same digest), same config; the chart change only feeds the existing secret to
                                      # init containers. The new init.adminUser.secretKeys feature is NOT enabled (createAdmin: false).
rollback_class: git-revert            # nothing forward-only happens: image and alembic head are unchanged (gated in §4 G3). The
                                      # pre-upgrade pg_dump in §2.4 is the backstop if G3 ever shows a moved head.
finding_refs: [F-fd6bcaaa]            # "superset: chart 0.22.8 → 0.23.0 (minor)" (version finding; this plan answers its 0.23.x successor)
post_apply_gates: []                  # does not restart Home Assistant; no node reboot
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "nightly:2026-12-17"   # 2026-12-14 final scheduler: nightly, AUTO-NIGHT low-risk pre-approved; spread one plan per night (window-scheduler dry-run would have packed 3 into 12-15); if Step 0 merges Renovate #706 first, premise hr-on-0.22.8 fails -> retire as executed
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn-rwo-multi-attach.md
generated: "2026-12-14"
premises:
  - id: hr-on-0.22.8
    why: "current: and every baseline here were captured on 0.22.8. If the HR already moved (Step 0 or a manual merge of #706) this plan is stale and must be retired, not re-run."
    run: kubectl get helmrelease superset -n databases -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.22.8"
  - id: repo-pin-0.22.8
    why: "§3 replaces exactly this line once; the edit script asserts it too."
    run: grep -c '^      version. 0.22.8$' kubernetes/apps/databases/superset/app/helmrelease.yaml
    expect_exact: "1"
  - id: hr-ready
    why: "A HelmRelease already failing would mask whether the bump reconciled."
    run: kubectl get helmrelease superset -n databases -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: image-still-pinned-6.1.0
    why: "The no-migration claim rests on the app image staying at this digest across the chart bump (it is set in values, not by the chart)."
    run: kubectl get deploy superset -n databases -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: apache/superset:6.1.0@sha256:16b50bbef6648912a79e3293d418fefa743ce555d36c5af6b85d859119ed7f88
  - id: init-envfrom-is-chart-secret-only
    why: "The one functional change of 0.23.x. If init already reads superset-secrets, something else changed the chart and the §4 G1 gate would not discriminate."
    run: kubectl get deploy superset -n databases -o jsonpath='{.spec.template.spec.initContainers[0].envFrom[*].secretRef.name}'
    expect_exact: "superset-env"
  - id: secrets-db-host-is-pg18
    why: "After 0.23.x the superset-secrets DB_HOST WINS in the init containers. It must name the live metadata DB (base64 of superset-pg18), or init hangs 120 s and exits 1 on every pod."
    run: kubectl get secret superset-secrets -n databases -o jsonpath='{.data.DB_HOST}'
    expect_exact: "c3VwZXJzZXQtcGcxOA=="
  - id: secrets-redis-host-is-official
    why: "Same for REDIS_HOST (base64 of superset-redis-official): a stale value here re-creates the 2026-08-17 init-wait thrash."
    run: kubectl get secret superset-secrets -n databases -o jsonpath='{.data.REDIS_HOST}'
    expect_exact: "c3VwZXJzZXQtcmVkaXMtb2ZmaWNpYWw="
  - id: env-db-host-is-pg18
    why: "superset-env must agree with superset-secrets, so a chart revert (init back to superset-env alone) lands on the same host."
    run: kubectl get secret superset-env -n databases -o jsonpath='{.data.DB_HOST}'
    expect_exact: "c3VwZXJzZXQtcGcxOA=="
  - id: dump-cronjob-exists
    why: "§2.4 creates the pre-upgrade dump from this CronJob."
    run: kubectl get cronjob db-dump-superset-pg18 -n databases -o name
    expect_exact: "cronjob.batch/db-dump-superset-pg18"
---

# superset chart 0.22.8 -> 0.23.1

## 1. Summary & why held

Renovate PR #706 bumps the Apache Superset Helm chart `0.22.8 -> 0.23.1` for
`HelmRelease databases/superset`. The auto-updater held it with the rule
*"0.x release-line move (0.22 -> 0.23): at major 0 the minor IS the breaking
axis"*. The rule fired correctly. This bump does not break anything, but it
does change one behaviour, so it gets a plan.

**Evidence (primary source: both chart tarballs pulled from
`https://apache.github.io/superset/` and diffed, plus `helm template` of both
with our exact `spec.values`, 2026-12-14):**

- `Chart.yaml`: `appVersion: 6.1.0` in both. The postgresql 16.7.27 and redis
  17.9.4 subchart pins are unchanged, and both subcharts are disabled here
  anyway. The app image is pinned in our values
  (`apache/superset:6.1.0@sha256:16b50bbe…`), so the running Superset code is
  byte-identical. **No alembic migration can run.** The live head is
  `4b2a8c9d3e1f (head)` (`superset db current`, 2026-12-14). The
  post-upgrade `superset-init-db` hook re-runs `superset db upgrade`, which is
  a no-op at head.
- **Selectors are unchanged.** The rendered `spec.selector.matchLabels` are
  identical (`app.kubernetes.io/{name,instance,component}`). The
  immutable-selector delete-recreate trap (memory
  `project_superset_chart_020_redis_auth` §2, the HR's NOTE comment) does
  **not** apply. No `kubectl delete deployment` and no forced reconcile.
- **The one functional change.** `templates/_helpers.tpl` adds
  `superset.initContainers`, and every deployment template plus
  `init-job.yaml` now renders its init containers through it. Upstream's own
  comment explains why: *"The chart's built-in init containers wait for the
  metadata database and Redis using DB_HOST/DB_PORT/REDIS_HOST/REDIS_PORT …
  when they are supplied from a pre-existing secret (`envFromSecrets`) … the
  init containers would otherwise keep using the chart defaults and never
  become ready. `extraEnv`, `extraEnvRaw` and `envFromSecrets` are
  appended."* Our rendered diff shows exactly that on all four pod templates:
  `envFrom: [superset-env]` becomes `[superset-env, superset-secrets]`.
  `superset-secrets` comes later, so **its** `DB_HOST`/`REDIS_HOST` now win
  for the init gate. This partly obsoletes trap 1 in the memory ("the
  superset-secrets override reaches main containers, never init").
  Live, 2026-12-14, both secrets agree: `DB_HOST=superset-pg18`,
  `REDIS_HOST=superset-redis-official`, and ports 5432/6379. The init gate
  therefore resolves the same hosts before and after. That agreement is the
  single load-bearing fact of this plan, and the premises re-check it at run
  time.
- **Not used here.** The new `init.adminUser.secretKeys.*` values feed
  `superset fab create-admin` from a Secret. We run `init.createAdmin: false`,
  deliberately (see the HR comment), so neither the guard nor the admin block
  renders. The only trace is a one-blank-line `superset_init.sh` checksum
  change, which rolls the pods once anyway.
- **Redis auth via existingSecret (brief).** Moot. The bundled Bitnami redis
  is `enabled: false` (retired 2026-08-17). The client builds its URL from
  `env('REDIS_PASSWORD')`, and `config.resultsBackend` is a raw string the
  chart does not touch. The chart's `superset.redis.password` helper is
  unchanged between 0.22.8 and 0.23.1.

**Verdict:** the hold is a near-false-positive. `risk: low`,
`capability_change: false`, `rollback_class: git-revert`. The brief asks for a
metadata-DB backup before a possible `superset db upgrade`, so §2.4 takes a
fresh dump as a backstop. §4 G3 then proves the head did not move.

## 2. Pre-checks

Run from the repo root on the Mac (`/Volumes/MacOffload/code/cberg-home-nextgen`).

2.1 Run the premises. All must PASS:
```bash
.venv/bin/python3 runbooks/plan-premises.py superset-0.23.1 --require-premises
```

2.2 Confirm the target chart is published. Expect `1`; `0` means STOP:
```bash
curl -s https://apache.github.io/superset/index.yaml | grep -c 'superset-0.23.1.tgz'
```

2.3 Record the baseline. Keep the output for §4 (values measured 2026-12-14
shown):
```bash
kubectl exec -n databases deploy/superset-pg18 -- psql -U superset -d superset -tAc \
  "select version_num from alembic_version; select count(*) from dashboards; select count(*) from slices; select count(*) from ab_user; select count(*) from dbs;"
# 2026-12-14: 4b2a8c9d3e1f / 1 / 10 / 2 / 1
kubectl get pods -n databases -o wide | grep '^superset'
```

2.4 **Take the pre-upgrade metadata dump** (backup SOP, "Manual run"). Check
first that etcd leader changes are flat. Then:
```bash
kubectl create job -n databases db-dump-superset-pg18-pre0231 --from=cronjob/db-dump-superset-pg18
kubectl wait -n databases --for=condition=complete job/db-dump-superset-pg18-pre0231 --timeout=300s
kubectl logs -n databases job/db-dump-superset-pg18-pre0231 -c dump | tail -20
```
PASS requires the job `Complete` and a dump log showing the `superset`
database validated (`pg_restore --list` OK) with no `.suspect` quarantine. A
failed job prints `DbDumpRunFailed`/`job failed` and the report container
exits non-zero. In that case STOP and do not proceed. The nightly dump
(`lastSuccessfulTime` 2026-12-13T21:18Z) is a second copy, not a substitute.

2.5 Silence the Superset rollout noise (application-update SOP Step 1,
4 h TTL). Use matchers `namespace=databases` and
`alertname=~Superset.*|Kube(Pod|Deployment).*`. Record the silence id.

## 3. Steps

3.1 Make the edit: the version bump plus a comment correcting the now-partly-false
"ONLY envFrom" statement. Dry-tested 2026-12-14 on a scratch copy; the
resulting diff is shown below.
```bash
cat > /tmp/superset-0231-edit.py <<'EOF'
import sys
p = sys.argv[1]
s = open(p).read()
old_v = "      version: 0.22.8\n"
assert s.count(old_v) == 1, "version line not found exactly once"
s = s.replace(old_v, "      version: 0.23.1\n")
anchor = "    # at the replacement server.\n"
assert s.count(anchor) == 1, "anchor not found exactly once"
note = (anchor +
"    # CHART 0.23.x (2026-12): the chart now ALSO appends envFromSecrets\n"
"    # (superset-secrets) to every init container, AFTER superset-env, so for\n"
"    # init the superset-secrets DB_HOST/REDIS_HOST now win. Keep cache.host /\n"
"    # database.host EQUAL to those keys anyway: on a chart revert the init\n"
"    # containers fall back to superset-env alone (plan superset-0.23.1).\n")
s = s.replace(anchor, note)
open(p, "w").write(s)
print("ok")
EOF
python3 /tmp/superset-0231-edit.py kubernetes/apps/databases/superset/app/helmrelease.yaml
git diff --stat kubernetes/apps/databases/superset/app/helmrelease.yaml   # expect 1 file, +6 -1
```
Expected diff (from the dry run):
```
17c17
<       version: 0.22.8
---
>       version: 0.23.1
161a162,166
>     # CHART 0.23.x (2026-12): the chart now ALSO appends envFromSecrets
>     ... (5 comment lines)
```

3.2 Validate the render before committing. This must succeed and show
`superset-secrets` under every `wait-for-postgres*` init container:
```bash
python3 -c "import yaml;d=yaml.safe_load(open('kubernetes/apps/databases/superset/app/helmrelease.yaml'));yaml.safe_dump(d['spec']['values'],open('/tmp/superset-0231-values.yaml','w'))"
helm template superset superset --repo https://apache.github.io/superset --version 0.23.1 -n databases \
  -f /tmp/superset-0231-values.yaml | grep -c 'name: superset-secrets'
# expect 4 (the 4 NEW unquoted init-container secretRefs: web, worker, beat, init-db Job); 0.22.8 renders 0
# (measured 2026-12-14; the main containers reference it in a different, quoted form, not counted by this grep)
```

3.3 Commit only this path, verify the subject, and push:
```bash
git commit --only kubernetes/apps/databases/superset/app/helmrelease.yaml \
  -m "feat(superset): chart 0.22.8 -> 0.23.1 (plan superset-0.23.1; init containers now read envFromSecrets)" \
  -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git log -1 --format=%s          # must be the subject above; amend before push if not
git show --stat HEAD            # exactly 1 file
git push
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
```
Renovate closes PR #706 by itself once `main` carries 0.23.1. If it is still
open after the next Renovate run, close it with
`gh pr close 706 -c "applied on main by plan superset-0.23.1"`.

3.4 Let the push webhook deliver it. The SOP does not call for a manual
`flux reconcile`. Watch until the HR reports 0.23.1:
```bash
kubectl get helmrelease superset -n databases -w   # Ready=True "Helm upgrade succeeded ... superset@0.23.1"; HR timeout is 15m
```
Do **not** delete any Deployment: the selectors are unchanged (§1). If the
HR shows `UpgradeFailed` with `field is immutable`, the premise "selectors
unchanged" was wrong. STOP and roll back (§5); do not improvise the
delete-recreate.

## 4. Verification

Start the gates once HR `Ready=True` on 0.23.1.

**G1 – the change landed (CONTENTS ASSERTION).** Init containers now read
`superset-secrets`. Before the upgrade each command prints `superset-env`
(premise `init-envfrom-is-chart-secret-only`), so this gate can fail:
```bash
for d in superset superset-worker superset-celerybeat; do
  kubectl get deploy $d -n databases -o jsonpath='{.metadata.name}{" "}{.spec.template.spec.initContainers[0].envFrom[*].secretRef.name}{"\n"}'
done
# PASS: each line ends "superset-env superset-secrets"
kubectl get helmrelease superset -n databases -o jsonpath='{.status.history[0].chartVersion}{"\n"}'   # PASS: 0.23.1
```

**G2 – the pods came up through the init gate.** All three Deployments are
`1/1` with new pods (age < 15 min) and `restarts=0`. The init logs end in `is
up` for both dependencies:
```bash
kubectl get pods -n databases | grep -E '^superset-(worker|celerybeat|[0-9a-f]{8,10}-)'
kubectl logs -n databases deploy/superset -c wait-for-postgres | tail -2          # "postgres at superset-pg18:5432 is up"
kubectl logs -n databases deploy/superset-worker -c wait-for-postgres-redis | tail -2   # also "redis at superset-redis-official:6379 is up"
```
A wrong host from `superset-secrets` prints `waiting for postgres at <host>`
and then `timeout ... after 120s`, and the pod sits in `Init:Error`/
`Init:CrashLoopBackOff`. That is a FAIL and leads to §5.

**G3 – no forward-only DB change, data intact (CONTENTS ASSERTION).** Re-run
the §2.3 query. PASS: `alembic_version` is still `4b2a8c9d3e1f`, and the
dashboards/slices/ab_user/dbs counts equal the §2.3 baseline. A moved head
means a migration ran. That is unexpected with an unchanged image, but treat
it as forward-only and use the dump path in §5.2. Counts of 0 mean the app
is pointed at an empty DB; that is a FAIL.
```bash
kubectl exec -n databases deploy/superset-pg18 -- psql -U superset -d superset -tAc \
  "select version_num from alembic_version; select count(*) from dashboards; select count(*) from slices; select count(*) from ab_user; select count(*) from dbs;"
kubectl logs -n databases job/superset-init-db -c superset-init-db | tail -5   # "Migration scripts completed" / init done, no Traceback
```

**G4 – the app and Celery actually work (CONTENTS ASSERTION).** The web
health endpoint must return 200. A real worker round-trip must answer `pong`
(the broker connection is authenticated). Verified live 2026-12-14 that both
commands work and print these values on 0.22.8:
```bash
kubectl exec -n databases deploy/superset -c superset -- sh -c 'curl -s -o /dev/null -w "%{http_code}\n" localhost:8088/health'   # PASS: 200
kubectl exec -n databases deploy/superset-worker -c superset -- sh -c 'timeout 60 celery --app=superset.tasks.celery_app:app inspect ping'   # PASS: "pong" and "1 node online"
```
A redis auth or host break prints `Error: No nodes replied within time
constraint` or `AuthenticationError`, which is a FAIL. Then do a browser login
via Authentik at the Superset hostname and open the one dashboard. PASS:
charts render. This exercises the OIDC + metadata-DB + cache path end to end.

**G5 – alerts quiet after soak.** Delete the §2.5 silence once G1-G4 pass,
then wait 15 min (the restart alerts are `increase(...[15m])` and lag).
- CONTROL: alertname SupersetPodCrashLooping. Must NOT be firing for
  `namespace=databases` 15 min after the silence is removed.
- CONTROL: alertname SupersetPodNotReady. Must NOT be firing.
- CONTROL: metric kube_pod_container_status_restarts_total. For
  `namespace="databases", pod=~"superset-.*"`, `increase(...[15m])` returns
  series (non-empty: proves the scrape covers the new pods) and every value is
  0.
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 &
curl -s 'http://localhost:9090/api/v1/query' --data-urlencode 'query=increase(kube_pod_container_status_restarts_total{namespace="databases",pod=~"superset-.*"}[15m])' | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(len(r),[x['metric']['pod']+'='+x['value'][1] for x in r])"
curl -s http://localhost:9090/api/v1/alerts | python3 -c "import sys,json;print([a['labels']['alertname'] for a in json.load(sys.stdin)['data']['alerts'] if a['labels'].get('alertname','').startswith('Superset') and a['state']=='firing'])"   # PASS: []
```
PASS requires a non-empty series list, all values 0, and the firing list `[]`.

Record the run in the execution record: G1-G5 PASS/FAIL, the silence id, the
dump job name, and `$MERGED_AT`.

## 5. Rollback

5.1 **Default (G1, G2, G4 or G5 fail; alembic head unchanged).** Plain git
revert. Nothing forward-only happened:
```bash
git revert --no-edit <sha of §3.3 commit>
git log -1 --format=%s && git show --stat HEAD   # 1 file, the revert of our commit
git push
REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
kubectl get helmrelease superset -n databases -w    # Ready=True "... superset@0.22.8"
```
Selectors are identical in both directions, so no delete-recreate is needed.
If helm is wedged in `pending-upgrade`, recover with `flux suspend hr superset
-n databases` and then `flux resume hr superset -n databases` (memory: the
2026-08-17 wedge). Confirm the cluster is back: init `envFrom` is
`superset-env` only (premise command), the §2.3 query matches the baseline,
and the G4 commands return `200` and `pong`.

5.2 **If G3 shows a moved alembic head** (a migration ran, which is
forward-only). The git revert alone would run 0.22.8's identical 6.1.0 image
against the migrated schema. That is harmless, because the image is the same
code that migrated it. So: (a) do 5.1 anyway, then (b) re-run G3/G4. Only if
the app is broken AND the schema is the cause, restore the §2.4 dump. Follow
the backup SOP "Restore (always into a SCRATCH instance first)": restore
`db-dumps/superset-pg18/superset/<ts of db-dump-superset-pg18-pre0231>` into
a scratch Postgres 19 instance, diff the §2.3 counts, and only then replace the
`superset` database on `superset-pg18` (stop web/worker/beat by scaling the
HelmRelease values first). This path is operator-attended only.

5.3 Re-create the §2.5 silence for the rollback's own pod churn and delete it
after 15 min clean.

## 6. Interference notes

- **No restart of shared infra.** The DB (`superset-pg18`) and broker
  (`superset-redis-official`) pods are not restarted. They only see clients
  reconnect and one `superset db upgrade` no-op. Web UI downtime is about
  1-2 min (`Recreate`). Worker and beat roll (RollingUpdate, no PVC, so there is
  no multi-attach exposure).
- **`conflicts_with`.**
  - `redis-fleet-8.12.2` restarts the same broker and the same worker/beat
    consumers. Run them in different windows so each plan's Celery gate is
    attributable.
  - `kube-prometheus-stack-94.7.1` is the instrument G5 reads. That plan's
    `conflicts_with` does **not** yet list `superset-0.23.1`; the reciprocal
    entry must be added there (`--validate` does not check reciprocity).
  - `helm-drift-detection`, `flux-oci-chart-sources` and `flux-fleet-0.65.0`
    perturb the Flux/Helm delivery path for this HelmRelease.
- **Open Renovate PRs #697/#699** (postgres 19.0-alpine digest) restart
  `superset-pg18` and the dump CronJob image if Step 0 applies them in the same
  window. They are not plans, so the scheduler cannot see them. If Step 0 of
  this window lands either one, run §2.4 after it has settled, or move this plan
  to the next window.
- **Nightly eligibility.** `risk: low`, `capability_change: false`,
  `git-revert`, no reboot, no HA restart. After a ready-for-go review it fits
  the nightly 03:30 window. It finishes well clear of the 21:15 UTC dump slot
  and the 23:00 UTC Longhorn backups. §2.4's manual dump is the only
  cluster-side action outside GitOps, and the backup SOP documents it.
- **Repo knowledge this plan supersedes.** The memory note
  `project_superset_chart_020_redis_auth` (trap 1: "superset-secrets reaches
  main containers, never init") and the HR comments at `cache:` /
  `database:` describe ≤0.22.x behaviour. §3.1 annotates the HR. The memory
  should get a one-line 0.23.x update after execution.
