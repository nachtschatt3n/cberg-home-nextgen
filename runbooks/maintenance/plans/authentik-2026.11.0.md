---
plan_id: authentik-2026.11.0
component: authentik
pr: null                              # no Renovate PR yet: 2026.11.0 was published 2026-12-03T16:15Z
                                      # (gh pr list --search authentik --state open: empty, 2026-12-04).
                                      # Expect TWO PRs when Renovate runs (chart + goauthentik/server image
                                      # = the two init pins, the #570/#565 shape). Do NOT merge either alone:
                                      # section 3 lands the union in ONE commit.
kind: chart
current: "chart 2026.8.7; server+worker ghcr.io/goauthentik/server:2026.8.7 (chart appVersion); both patch-session-settings initContainers pinned :2026.8.7; 16 managed proxy outposts on ghcr.io/goauthentik/proxy:2026.8.7; DB deployment/authentik-pg postgres:19.0-bookworm, authentik_version_history newest 2026.8.7"
target: "chart 2026.11.0 + both initContainer pins ghcr.io/goauthentik/server:2026.11.0 in ONE commit; 16 managed proxy outposts pushed to ghcr.io/goauthentik/proxy:2026.11.0"
update_type: minor                    # upstream calls 2026.8 -> 2026.11 one MAJOR release step (YYYY.M families).
                                      # It is NOT a three-step jump: there is no 2026.9 or 2026.10 (gh release list).
risk: high                            # identity plane for the whole estate + ~86 FORWARD-ONLY Django migrations
                                      # (passwords move to password devices, refresh tokens gain hash/family columns,
                                      # event index rebuild, tenant models dropped) + the 2026.8.7 code refuses to
                                      # start against a DB stamped 2026.11 (lifecycle/migrate.py ensure_allowed_version),
                                      # so rollback is a DATABASE RESTORE, not a git revert. Last feature-release jump
                                      # (2026.5.6 -> 2026.8.0) crashlooped every replica.
est_duration_min: 80                  # pre-checks incl. manual dump 20 | edit+commit+roll+migrations 15 | server gates 10 |
                                      # 16-outpost push with canary 20 | outpost/blueprint gates 10 | close-out 5
needs_reboot: false
touches:
  namespaces: [kube-system]
  resources:
    - helmrelease/authentik                     # chart.spec.version + 2 initContainer image pins (3 lines)
    - deployment/authentik-server               # 3 replicas, rolling; first new pod runs the migrations
    - deployment/authentik-worker               # 3 replicas, rolling
    - "deployment/authentik-pg (postgres 19.0): NOT restarted, but its SCHEMA AND DATA are migrated forward (about 86 migrations; events table write-locked for seconds during the index rebuild, 11.4k rows measured)"
    - "pvc/authentik-pg-data (longhorn-static, PV authentik-pg-data): contents migrated, never detached"
    - "job/kube-system/db-dump-authentik-pg-pre2611 (manual one-off from cronjob/db-dump-authentik-pg, pre-check 5; the rollback artifact)"
    - deployment/ak-outpost-alertmanager-forward-auth
    - deployment/ak-outpost-arag-web-forward-auth
    - deployment/ak-outpost-camofox-browser-forward-auth
    - deployment/ak-outpost-esphome-forward-auth
    - deployment/ak-outpost-frigate-forward-auth
    - deployment/ak-outpost-gods-eye-view-forward-auth
    - deployment/ak-outpost-headlamp-forward-auth
    - deployment/ak-outpost-homepage-forward-auth
    - deployment/ak-outpost-longhorn-forward-auth
    - deployment/ak-outpost-memory-machine-forward-auth
    - deployment/ak-outpost-ninth-banner-preview-forward-auth
    - deployment/ak-outpost-nocodb-forward-auth
    - deployment/ak-outpost-phpmyadmin-forward-auth
    - deployment/ak-outpost-prometheus-forward-auth
    - deployment/ak-outpost-solarfocus-scraper-forward-auth
    - deployment/ak-outpost-uptime-kuma-forward-auth
    - "authentik Embedded Outpost (runs inside authentik-server, follows the server image; Service ak-outpost-authentik-embedded-outpost)"
    - "upstream default/ + system/ blueprints re-apply on the bump (5 default/ files changed upstream, incl. rbac-role-read-only)"
  shared:
    - identity-provider   # authentik = SSO (6 OIDC apps, 22 OAuth2 providers) + forward-auth for the estate
    - authentik           # every OIDC login and all 16 forward-auth-protected apps (14 SecurityPolicies)
    - gateway/envoy       # authentik-server is published on envoy-external; outposts back every SecurityPolicy extAuth
    - monitoring          # section 4 reads Prometheus series + alert state (the window's instrument)
    - cifs-db-dumps       # pre-check 5 writes the pre-upgrade logical dump to the NAS db-dumps share
depends_on: []            # authentik-web-max-requests and authentik-pg18-lockstep are both status executed and
                          # due for deletion (README: executed plans are retired); referencing them would become a
                          # DEAD-REF. The real prerequisite (PG19 soak) has no plan file: pre-check 2 gates it.
conflicts_with:
  - flux-oci-chart-sources               # vetted, sun-attended:2026-12-13: moves THIS HelmRelease to an OCI chartRef and
                                         # rolls authentik in its stage 5. Same file, same roll; never the same window, and
                                         # whichever lands second must re-read the other's diff.
  - helm-drift-detection                 # awaiting-go: patches null-bearing HelmReleases incl. kube-system/authentik
  - flux-reconciler-impersonation        # exclusive (blocked): changes how helm-controller applies this HR
  - postgres-fleet-18.7-bookworm         # draft: restarts deployment/authentik-pg (and is STALE: authentik-pg is on 19.0 now)
  - postgres-fleet-19.0                  # draft: edits cronjob/db-dump-authentik-pg, the rollback instrument of this plan
  - envoy-proxy-config-distroless-v1.40.2 # blocked: restarts the Envoy data plane carrying auth + every extAuth call
  - envoy-proxy-config-distroless-v1.40.0 # blocked: same pin line
  - coredns-1.50.5                       # draft: outposts and Envoy resolve authentik in-cluster; a login failure would be ambiguous
  - cilium-1.20.5                        # draft, exclusive: CNI roll severs outpost websockets (300 s reconnect wait)
  - talos-linux-1.14.6                   # draft, exclusive: node roll evicts authentik pods mid-migration
  - longhorn-1.13.0                      # draft, exclusive: engine work under authentik-pg-data during forward migrations
  - etcd-timeouts-5000-500               # blocked: etcd/apiserver must be quiet during the roll
  - kube-prometheus-stack-93.3.0         # draft, exclusive: restarts Prometheus, which G4/G6 read
exclusive: false
security_ref: null                    # no security driver. (F-6a929c9b / F-333fa8cf name the retired 2026.8.5 tags,
                                      # not the live 2026.8.7; see report. Not claimed here.)
capability_change: true               # feature release with behaviour changes that reach us: the managed
                                      # "authentik Read-only" role gains Admin-interface access (permission change;
                                      # 0 members today), flow messages leave the WebSocket (other tabs no longer
                                      # auto-reload after login), GET /core/applications/ stops evaluating policies,
                                      # Base URL becomes mandatory, GeoIP default paths change.
rollback_class: backup-restore        # forward-only migrations + a version guard that blocks 2026.8.7 on a 2026.11 DB.
backup_gate: "Pre-check 5: a manual db-dump-authentik-pg job completed AFTER the pre-check started (pushgateway db_dump_last_success_timestamp_seconds{dbinstance=authentik-pg,database=authentik} newer than the recorded T0, sha256 sidecar written by the job, size within 50 percent of the previous dump) AND pre-check 6: runbooks/backup-restore-proof.py restores the newest authentik-pg-data Longhorn backup into a scratch postgres:19.0-bookworm and finds rows. Both PASS before step 2."
finding_refs: []                      # policy-cli finding list --grep authentik / goauthentik / 2026.11 (2026-12-04,
                                      # DSN up): no version or plan finding for 2026.11 exists yet.
status: draft
window: null                          # needs an ATTENDED, operator-present slot (sun-attended preferred): real-browser
                                      # login gates + a possible DB restore. Not nightly.
premises:
  - id: server-on-2026.8.7
    why: "`current:` claims the server Deployment runs :2026.8.7."
    run: kubectl get deploy authentik-server -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/goauthentik/server:2026.8.7
  - id: worker-on-2026.8.7
    why: "`current:` claims the worker Deployment runs :2026.8.7."
    run: kubectl get deploy authentik-worker -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/goauthentik/server:2026.8.7
  - id: hr-chart-2026.8.7
    why: "The HelmRelease has not already been moved (a Renovate PR merged alone, or another session)."
    run: kubectl get helmrelease authentik -n kube-system -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "2026.8.7"
  - id: sixteen-outposts-on-2026.8.7
    why: "Step 6 pushes exactly 16 outpost Deployments. Measured 2026-12-04: 16 on proxy:2026.8.7; 17 Outpost rows (16 + embedded), all kubernetes_disabled_components ['ingress']."
    run: kubectl get deploy -n kube-system -o jsonpath='{range .items[*]}{.spec.template.spec.containers[0].image}{"\n"}{end}' | grep -c 'goauthentik/proxy:2026.8.7'
    expect_exact: "16"
  - id: outpost-services-33
    why: "Baseline for G6: 16 x (svc + -metrics) + ak-outpost-authentik-embedded-outpost = 33 (measured 2026-12-04). A lower count after step 6 = the portless-Service bug (SOP authentik.md section 2)."
    run: kubectl get svc -n kube-system -o name | grep -c ak-outpost
    expect_exact: "33"
  - id: no-ingress-objects
    why: "Zero Ingress objects cluster-wide; an outpost-published Ingress is the known post-upgrade hostname hijack."
    run: kubectl get ingress -A -o name | wc -l | tr -d ' '
    expect_exact: "0"
  - id: db-on-postgres-19
    why: "authentik-pg was cut over to PG19 on 2026-12-01 (c56dd3e28). The dump/restore commands in sections 2 and 5 assume a 19.x server and client."
    run: kubectl get deploy authentik-pg -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: postgres:19.0-bookworm
  - id: chart-2026.11.0-published
    why: "Target chart exists in the HTTP repo the HelmRelease uses, with appVersion 2026.11.0."
    run: helm show chart authentik --repo https://charts.goauthentik.io --version 2026.11.0
    expect_matches: 'appVersion:\s*2026\.11\.0'
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/authentik.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-04"
---

# authentik 2026.8.7 -> 2026.11.0 (chart + both init pins in lockstep, forward migrations, then the 16 outposts)

## 1. Summary & why held

Three pins move in ONE commit in
`kubernetes/apps/kube-system/authentik/app/helmrelease.yaml`: `spec.chart.spec.version`
(line 13) and the two `patch-session-settings` initContainer images (lines 147 and
314). Then the 16 managed proxy outposts are pushed by hand, because a server upgrade
does not move them (SOP `docs/sops/authentik.md` "Upgrading Authentik" section 2).

**Why held.** The operator deny rule `*authentik*` (lane `plan`) in
`runbooks/auto-update-policy.yaml`: Renovate splits the chart and the two init pins
into separate PRs, and either alone overlays an old `settings.py` on new server code.
Independently of that rule, this is a feature release (upstream "major"), not a
patch, and it carries breaking changes and forward-only migrations.

**Not a multi-step jump (brief premise corrected).** authentik versions are
`YYYY.M`; the families are 2026.2, 2026.5, 2026.8, 2026.11. There is no 2026.9 or
2026.10 (`gh release list -R goauthentik/authentik`). Upstream's rule ("Upgrades MUST
be performed sequentially by major version", 2026.11 release notes, "Upgrading") is
enforced in code: `lifecycle/migrate.py` `ensure_allowed_version()` accepts the DB
only if its newest `authentik_version_history` row is in the previous family
(2026.8) or the current one. Live DB newest row is `2026.8.7` (2026-12-01), so a
direct 2026.8.7 -> 2026.11.0 step is the supported path. Pre-check 4 re-reads it.

**Database version.** `deployment/authentik-pg` runs `postgres:19.0-bookworm` since
2026-12-01 (`c56dd3e28`, PGDATA `/var/lib/postgresql/19/data`, the 18 data dir kept
untouched as the PG rollback). The 2026.11 notes name PostgreSQL 19 explicitly
("PostgreSQL 19 makes the same change to its default", JIT section) and state no
new minimum. Live `jit` already reads `off`, so the new "authentik disables JIT for
its own role" startup step is a no-op here. 2026.8.7 has run on PG19 for 3 days.

**Upstream evidence (2026.11.0 release notes, `website/docs/releases/2026/v2026.11/index.mdx`
at tag `version/2026.11.0`), each breaking change checked against this estate:**

| Breaking change (quoted) | Live check 2026-12-04 | Effect here |
|---|---|---|
| "Base URL is now required ... authentik does not start until a base URL is configured" | system setting `base_url` is set (non-empty) and equals the embedded outpost host | none; pre-check 4 re-asserts it |
| "Multi-tenancy has been removed ... If the database still contains additional tenant schemas, the upgrade stops before applying any migrations" | code check is `nspname LIKE 't\_%'`; schemas besides public/pg_*: only `template`, which does not match | none; pre-check 4 re-asserts zero `t_` schemas |
| "The read-only role can open the Admin interface ... every existing member of the role gains access" | role `authentik Read-only` is bound to group `authentik Read-only`, which has 0 users | permission widens on an empty role; recorded as capability change |
| "Property mappings ... must now return a Python dictionary or None" | 0 non-managed property mappings; our OIDC blueprints only `!Find` the managed `scope-openid/email/profile` | none |
| "Expressions that change a password must use `PasswordDevice.set_password` ... `user.set_password()` ... now raise an error" | 0 expression policies call `set_password`/`set_unusable_password`; recovery flow uses stock stages | none, but G5b exercises a password-stage login |
| "Passwords are stored as authenticator devices. Existing passwords migrate automatically" | 4 internal users, 2 with a usable password | forward-only data migration, see rollback |
| "RAC endpoints are now devices" | 0 RAC providers | none |
| SAML source audience / SAML logout signatures / Entra snake_case / Platform SSO `sub` | no SAML sources, no Entra source, no enterprise | none |
| "Flow messages are no longer sent over WebSockets ... `flows_refresh_others` has been removed" | not set in any cberg blueprint (sops -d grep: 0) | other open login tabs no longer auto-reload (user-visible) |
| "`GET /core/applications/` ... no longer evaluates policies" | Homepage reads apps via HTTPRoute annotations, not the authentik API | none known |
| "The `tenant` label on the metrics `authentik_outposts_connected` ..." | our rules use `authentik_outpost_connection`, `authentik_outpost_last_update`, `authentik_tasks_workers`; `grep tenant` over every authentik rule: 0 | none |
| "DB-IP GeoIP databases" (chart `values.yaml` geoip paths change) | `geoip.enabled: false` | none |
| "The upgrade rebuilds event indexes ... PostgreSQL blocks writes to the events table" (12 s per 1M rows) | 11,399 events | under a second |

Two `default/` expression policies (`default-user-settings-authorization`,
`default-oobe-base-url-valid`) read `request.http_request.tenant` today; the 2026.11
`default/` blueprints rewrite both to `get_system_settings()`. They are fixed only
when the upstream blueprint re-applies, so G3 asserts that those rows re-applied
successfully. Our 26 `cberg/` blueprints reference no renamed default object (the
five changed `default/` files change titles, expressions and one `!Env`, no slugs).

**Chart diff** (`helm pull` 2026.8.7 vs 2026.11.0, `diff -rq`): `Chart.yaml`,
`Chart.lock`, README and two `values.yaml` lines (the geoip paths). Templates are
byte-identical, so the rendered Deployments differ only in image tags.

**settings.py.** `authentik/root/settings.py` at `version/2026.11.0` line 283 still
reads `SESSION_EXPIRE_AT_BROWSER_CLOSE = True`, so the init `sed` keeps working.
Pre-check 7 proves it against the pulled image.

**Rollback is a DB restore (the gotcha).** About 86 migration files change between
the tags (password devices `core/0067` + `stages/password/0011`, refresh-token
`token_hash`/`family` `oauth2/0039-0040`, events `0021`, tenants `0010`, ...). Upstream
wrote some of them to tolerate an image rollback (`oauth2/0039` docstring), but the
2026.8.7 code's own `ensure_allowed_version()` raises "Major version skips are not
allowed" when the DB's newest version row is `2026.11.0` (2026.8.7 accepts only the
2026.5 or 2026.8 families). So `git revert` alone gives a crashlooping auth plane.
The rollback is: revert + restore the pre-upgrade dump taken in pre-check 5 (section 5).

**Managed outposts do NOT follow the server.** All 16 `ak-outpost-*-forward-auth`
Deployments stay on `proxy:2026.8.7` until pushed with `kubectl set image`, one at a
time, homepage first. Upstream: "The version of the authentik instance and of any
outposts must be the same." These Deployments exist in no git repo; `kubectl set
image` is the SOP-sanctioned path. Never `Outpost.objects.all(): o.save()`, never the
`KubernetesController(...).up()` loop, never `kubectl delete` (SOP section 2: `up()`
deleted a Service on 2026.8.2). The embedded outpost follows the server image.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Every jsonpath is single-quoted.

0. **Attended slot, operator GO recorded.** This plan is HUMAN-GATED (`risk: high`,
   `capability_change: true`, `rollback_class: backup-restore`). Present section 1's
   breaking-change table at the GO, not "minor bump, go?".
1. **Premises:** `.venv/bin/python3 runbooks/plan-premises.py authentik-2026.11.0`.
   All eight must PASS. If the outpost count is not 16 or the Service count not 33,
   re-derive the step 6 list from the live Outpost list first.
2. **PG19 soak.** authentik-pg moved to PG19 on 2026-12-01. Do not run before
   **2026-12-08** (7 clean days), so a regression stays attributable and the PG
   rollback decision (18 data dir) is closed BEFORE this plan migrates the schema
   forward. After this plan, rolling PG back to the 18 data dir would also lose every
   write since 2026-12-01. Check:
   ```bash
   kubectl get pods -n kube-system -l app=authentik-pg -o custom-columns='NAME:.metadata.name,IMAGE:.spec.containers[0].image,RESTARTS:.status.containerStatuses[0].restartCount,START:.status.startTime'   # 19.0-bookworm, 0 restarts
   git log -3 --format='%h %ci %s' -- kubernetes/apps/kube-system/authentik/app/pg-deployment.yaml   # newest still c56dd3e28
   ```
3. **PRs and main untouched:**
   ```bash
   gh pr list --state open --search authentik --json number,title -q '.[]|"\(.number) \(.title)"'   # note numbers; none merged
   git log -3 --format='%h %s' -- kubernetes/apps/kube-system/authentik/app/helmrelease.yaml
   grep -c '2026\.8\.7' kubernetes/apps/kube-system/authentik/app/helmrelease.yaml   # 3
   ```
   If a Renovate PR was merged alone, the end state may be half-reached; land only the
   missing pins in step 2, and re-run pre-check 4 at once (a chart-only merge already
   ran the migrations).
4. **DB preconditions + baselines (CONTENTS baseline for G2/G3).** Save the output:
   ```bash
   W=$(kubectl get pods -n kube-system -l app.kubernetes.io/component=worker -o jsonpath='{.items[0].metadata.name}')
   kubectl exec -n kube-system "$W" -c worker -- ak shell -c "
   from django.db import connection
   c=connection.cursor()
   c.execute('select version from authentik_version_history order by timestamp desc limit 1'); print('VH', c.fetchone()[0])
   c.execute(\"select count(*) from pg_namespace where nspname like 't\\\\_%'\"); print('TSCHEMAS', c.fetchone()[0])
   from authentik.tenants.models import Tenant
   print('BASEURL_SET', bool(Tenant.objects.first().base_url))
   from authentik.blueprints.models import BlueprintInstance as B
   from collections import Counter
   qs=B.objects.all()
   print('BP', dict(Counter(b.path.split('/')[0] if '/' in b.path else '<BARE>' for b in qs)), 'notok', [(b.path,b.status) for b in qs if b.status!='successful'])
   from authentik.providers.oauth2.models import OAuth2Provider as P
   print('GT empty', [p.name for p in P.objects.all() if not p.grant_types], 'of', P.objects.count())
   from django.db.migrations.recorder import MigrationRecorder as R
   print('MIGCOUNT', R.Migration.objects.count())
   from authentik.stages.authenticator_static.models import AuthenticatorStaticStage as S
   print('TOKCNT', [(s.name, s.token_count) for s in S.objects.all()])
   from authentik.core.models import Group
   print('ROGROUP', [u.username for u in Group.objects.get(name='authentik Read-only').users.all()])
   " 2>/dev/null | grep -E '^(VH|TSCHEMAS|BASEURL_SET|BP|GT|MIGCOUNT|TOKCNT|ROGROUP)' | tee /private/tmp/authentik-2026.11.0-baseline.txt
   ```
   Measured 2026-12-04:
   - `VH 2026.8.7` (anything outside 2026.8.x: STOP, the version guard will refuse)
   - `TSCHEMAS 0` (non-zero: STOP, the upgrade halts before migrating; operator decision)
   - `BASEURL_SET True` (False: STOP)
   - `BP {'system': 11, 'cberg': 26, 'default': 19, 'migrations': 1} notok []`
   - `GT empty [] of 22`
   - `MIGCOUNT 777`
   - `TOKCNT [('default-authenticator-static-setup', 10)]`
   - `ROGROUP []` (non-empty: review each member with the operator BEFORE step 2;
     2026.11 grants them Admin-interface access)

   A non-empty `notok` means STOP and fix it first (SOP "stuck in `error`").
5. **Fresh logical dump = the rollback artifact (backup_gate part 1).** SOP backup.md
   "Manual run". Check etcd is quiet first (no leader change in the last 30 min), then:
   ```bash
   T0=$(date -u +%s); echo "T0=$T0" | tee -a /private/tmp/authentik-2026.11.0-baseline.txt
   kubectl create job -n kube-system db-dump-authentik-pg-pre2611 --from=cronjob/db-dump-authentik-pg
   kubectl wait -n kube-system --for=condition=complete job/db-dump-authentik-pg-pre2611 --timeout=10m
   kubectl logs -n kube-system job/db-dump-authentik-pg-pre2611 -c dump | tail -20
   kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
   curl -s -G localhost:19090/api/v1/query --data-urlencode 'query=db_dump_last_success_timestamp_seconds{dbinstance="authentik-pg",database="authentik"}' \
     | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; v=float(r[0]['value'][1]) if r else 0; print('DUMP_TS', int(v), 'T0', $T0); sys.exit(0 if v>$T0 else 1)"
   kill $PF
   ```
   PASS: job `Complete`, exit 0 (dump timestamp newer than T0). FAIL prints
   `DUMP_TS <old> T0 <now>`, or the job fails (the report container fails the Job on
   a bad or quarantined `.suspect` dump, SOP backup.md "Integrity rules"). Record the
   dump file name from the job log (`db-dumps/authentik-pg/authentik/<ts>...dump`).
   No PASS, no step 2.
6. **Longhorn backup restores (backup_gate part 2).**
   ```bash
   python3 runbooks/longhorn-backup-age.py authentik-pg-data --max-hours 26
   .venv/bin/python3 runbooks/backup-restore-proof.py --volume authentik-pg-data --namespace kube-system \
     --image postgres:19.0-bookworm --pgdata /var/lib/postgresql/19/data --superuser authentik
   ```
   PASS: both exit 0 (the proof prints its row counts). Measured 2026-12-04: newest
   backup `2026-12-03T23:10:22Z` (post-PG19 cutover). If the proof fails on the PGDATA
   layout rather than the data, the logical dump of pre-check 5 is still the primary
   artifact; record the failure as a finding and decide with the operator.
7. **Pre-flight the new image's `settings.py`** (SOP section 1):
   ```bash
   kubectl run ak-preflight --rm -i --restart=Never -n kube-system \
     --image=ghcr.io/goauthentik/server:2026.11.0 --command -- sh -c '
     test -f /authentik/root/settings.py && echo settings.py OK
     grep -c "SESSION_EXPIRE_AT_BROWSER_CLOSE = True" /authentik/root/settings.py'
   ```
   PASS: `settings.py OK` and `1`. A `0` means the init `sed` would silently no-op:
   STOP. Also confirm `ghcr.io/goauthentik/proxy:2026.11.0` resolves (HTTP 200 on the
   manifest, measured 2026-12-04).
8. **Outpost + alert baseline.** Port-forward Prometheus and record
   `count(count by (outpost_name)(authentik_outpost_connection{version="2026.8.7"} == 1))`
   (Q1, measured **17**) and `count(authentik_outpost_connection == 0) or vector(0)`
   (Q3, measured **0**); firing `Authentik*` alerts (measured none). If not 17/0, wait
   up to 10 min (300 s outpost reconnect after any roll) and re-run; still not: STOP.
9. **Log out** of authentik in the test browser (and use a private window), so G5
   cannot be satisfied by a cached session. Check no `conflicts_with` plan is in flight.

## 3. Steps

1. **Silence + marker** (application-update.md Step 1):
   ```bash
   runbooks/update-marker.sh add authentik kube-system 2 "2026.8.7->2026.11.0 upgrade"
   ```
   Create an Alertmanager silence on `namespace="kube-system"` + `alertname=~"Authentik.*"`
   for 90 min; record the id. G4/G6 read `/api/v1/alerts` directly, so the silence
   does not blind them.
2. **Edit the three pins.** Dry-tested 2026-12-04 on a scratch copy with macOS BSD sed:
   ```bash
   sed -i '' \
     -e 's|^      version: 2026\.8\.7$|      version: 2026.11.0|' \
     -e 's|image: ghcr\.io/goauthentik/server:2026\.8\.7$|image: ghcr.io/goauthentik/server:2026.11.0|' \
     kubernetes/apps/kube-system/authentik/app/helmrelease.yaml
   grep -c '2026\.8\.7' kubernetes/apps/kube-system/authentik/app/helmrelease.yaml    # must print 0
   grep -c '2026\.11\.0' kubernetes/apps/kube-system/authentik/app/helmrelease.yaml   # must print 3
   ```
   Scratch-copy diff (exactly 3 hunks):
   ```
   13c13
   <       version: 2026.8.7
   >       version: 2026.11.0
   147c147
   <           image: ghcr.io/goauthentik/server:2026.8.7
   >           image: ghcr.io/goauthentik/server:2026.11.0
   314c314
   <           image: ghcr.io/goauthentik/server:2026.8.7
   >           image: ghcr.io/goauthentik/server:2026.11.0
   ```
3. **Commit only that file and push** (write the message file first):
   ```bash
   git commit --only kubernetes/apps/kube-system/authentik/app/helmrelease.yaml \
     -m "chore(authentik): chart + initContainer pins 2026.8.7 -> 2026.11.0 (plan authentik-2026.11.0)"
   git show --stat HEAD            # exactly 1 file, 3 insertions / 3 deletions
   git log -1 --format=%s          # must be the subject above; amend before push if not
   git push
   ```
   Record the sha and the push time (T1). Flux webhook reconciles; `flux reconcile`
   only if nothing moves within 5 min.
4. **Watch the roll and the migrations:**
   ```bash
   kubectl rollout status -n kube-system deploy/authentik-server --timeout=15m
   kubectl rollout status -n kube-system deploy/authentik-worker --timeout=15m
   kubectl logs -n kube-system deploy/authentik-server -c server --since=15m | grep -i -e 'Major version skips' -e 'tenant schemas' -e 'base url' -e 'Traceback' -e 'migrat' | tail -30
   ```
   Any `CrashLoopBackOff`, "Major version skips are not allowed", "additional tenant
   schemas", or a Python traceback: go to section 5 now (DB restore path if migrations
   had started, revert-only if the log shows the refusal fired before any migration).
5. **Run the section 4 server gates G1-G5 BEFORE touching any outpost.**
6. **Push the 16 outposts, homepage first** (SOP section 2; never `o.save()`, never the
   `up()` loop, never `kubectl delete`). Each fenced block is ONE self-contained Bash call.
   `push` exits non-zero unless the Service endpoints are exactly 9000 and 9443.
   ```bash
   push() {
     kubectl set image -n kube-system "deploy/ak-outpost-$1-forward-auth" proxy=ghcr.io/goauthentik/proxy:2026.11.0 &&
     kubectl rollout status -n kube-system "deploy/ak-outpost-$1-forward-auth" --timeout=3m &&
     P=$(kubectl get endpoints -n kube-system "ak-outpost-$1-forward-auth" -o jsonpath='{.subsets[0].ports[*].port}' 2>/dev/null | tr ' ' '\n' | sort | tr '\n' ' ') &&
     echo "EP $1: [$P]" && [ "$P" = "9000 9443 " ]
   }
   push homepage || echo "STOP at homepage"     # canary
   ```
   Then the G5a forward-auth probe and a real browser login to Homepage (logged out,
   private window). Only if both succeed, push the remaining 15:
   ```bash
   push() {
     kubectl set image -n kube-system "deploy/ak-outpost-$1-forward-auth" proxy=ghcr.io/goauthentik/proxy:2026.11.0 &&
     kubectl rollout status -n kube-system "deploy/ak-outpost-$1-forward-auth" --timeout=3m &&
     P=$(kubectl get endpoints -n kube-system "ak-outpost-$1-forward-auth" -o jsonpath='{.subsets[0].ports[*].port}' 2>/dev/null | tr ' ' '\n' | sort | tr '\n' ' ') &&
     echo "EP $1: [$P]" && [ "$P" = "9000 9443 " ]
   }
   for a in alertmanager arag-web camofox-browser esphome frigate gods-eye-view headlamp longhorn memory-machine ninth-banner-preview nocodb phpmyadmin prometheus solarfocus-scraper uptime-kuma; do
     echo "== $a"; push "$a" || { echo "STOP at $a"; break; }
   done
   ```
   15 literal words plus the homepage canary = 16. On any `STOP`, see section 5 "Outposts".
7. **MFA blueprint re-apply** (SOP "Email, recovery and MFA"), conditional: re-read
   `TOKCNT` as in pre-check 4. Only if it now reads `6`, re-apply
   `cberg/mfa-recovery-blueprint.yaml` once with the SOP "Fix" recipe, filtered to
   that path. (No `blueprints/system/` file changed upstream, so 10 is expected.)
8. **Close out:** delete the manual job (`kubectl delete job -n kube-system
   db-dump-authentik-pg-pre2611`; the dump FILE stays on the NAS and in the next
   off-site run), delete the silence, `runbooks/update-marker.sh clear authentik`.
   When Renovate opens/updates its 2026.11.0 PRs it closes them once main carries the
   change; if one stays open, close it with a comment naming the step 3 sha.

## 4. Verification

Each gate states what its failure prints.

- **G1: every pod on the new tag and Ready, init included.**
  ```bash
  kubectl get pods -n kube-system -l app.kubernetes.io/instance=authentik \
    -o custom-columns='NAME:.metadata.name,IMAGE:.spec.containers[0].image,INIT:.spec.initContainers[*].image,READY:.status.containerStatuses[0].ready' \
    | grep -v 'server:2026.11.0.*server:2026.11.0.*true'
  ```
  PASS: only the header line. FAIL: any pod on `:2026.8.7` (old ReplicaSet still
  serving, or init skew) or `false`.
- **G2: the migrations ran and the DB is stamped (CONTENTS).** Re-run pre-check 4.
  CONTENTS ASSERTION: `VH` reads `2026.11.0` and `MIGCOUNT` is strictly greater than
  the baseline 777 (about 86 new rows expected). FAIL readings: `VH 2026.8.7` with an
  unchanged count = the new code never migrated (wrong image, or `skip_migrations`);
  the ak shell itself erroring = schema/code mismatch. Also: password login works
  (G5b) is the contents check for the password-device data migration.
- **G3: blueprints applied cleanly (CONTENTS).** Same output. PASS:
  - `notok []`; counts `system 11, cberg 26, default 19, migrations 1`, no `<BARE>`.
  - `GT empty [] of 22`.
  - `TOKCNT` 10 (or 10 again after step 7).
  - the five upstream-changed `default/` blueprints re-applied, and no expression
    policy still reads the removed `request.http_request.tenant`:
    ```bash
    W=$(kubectl get pods -n kube-system -l app.kubernetes.io/component=worker -o jsonpath='{.items[0].metadata.name}')
    T1=<step-3 push epoch, e.g. from: git log -1 --format=%ct <sha>>
    kubectl exec -n kube-system "$W" -c worker -- ak shell -c "
    from authentik.policies.expression.models import ExpressionPolicy as E
    print('TENANTREF', [p.name for p in E.objects.all() if 'http_request.tenant' in p.expression])
    from authentik.blueprints.models import BlueprintInstance as B
    ch=['default/default-brand.yaml','default/flow-default-invalidation-flow.yaml','default/flow-default-user-settings-flow.yaml','default/flow-oobe.yaml','default/rbac-role-read-only.yaml']
    print('CHANGED_STALE', [b.path for b in B.objects.filter(path__in=ch) if b.last_applied.timestamp() < $T1 or b.status != 'successful'])
    " 2>/dev/null | grep -E '^(TENANTREF|CHANGED_STALE)'
    ```
    PASS: `TENANTREF []` and `CHANGED_STALE []`. Dry-run 2026-12-04 with T1=now
    printed `TENANTREF ['default-user-settings-authorization']` and all five paths in
    the stale list, so the gate fails until the upstream re-apply has happened.
    FAIL meaning: the user-settings flow's authorization policy raises for every user,
    and the read-only role change has not landed (or landed with an error). Blueprint
    discovery runs at worker start; if still stale 15 min after the roll, apply the
    rows once with the SOP "Fix" recipe and re-run.
  - SOP "Verification after the rollout" check 3: login-flow stage orders equal the
    SOP's expected list `[10, 15, 20, 30, 100]`.

  A `notok` row: read its task log per SOP "stuck in `error`" (a `deadlock detected`
  race is re-applied once; anything else is a real blueprint bug -> section 5).
- **G4: task workers alive (CONTROL).**
  CONTROL: metric authentik_tasks_workers — Reads `min(authentik_tasks_workers{version="2026.11.0"})`, must be >= 1 (baseline 3 on 2026.8.7).
  ```bash
  kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
  curl -s localhost:19090/api/v1/query --data-urlencode 'query=min(authentik_tasks_workers{version="2026.11.0"})' \
    | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print("WORKERS", r[0]["value"][1] if r else "EMPTY"); sys.exit(0 if r and float(r[0]["value"][1])>=1 else 1)'
  curl -s localhost:19090/api/v1/alerts | python3 -c 'import sys,json; a=[x["labels"]["alertname"] for x in json.load(sys.stdin)["data"]["alerts"] if x["labels"]["alertname"].startswith("Authentik") and x["state"]=="firing"]; print("FIRING", sorted(set(a)))'
  kill $PF
  ```
  `EMPTY` (new pods not exporting / not scraped) and `0` (dead pool) both exit 1.
  Measured 2026-12-04 with `version="2026.8.7"`: 3, and EMPTY for the 2026.11.0 matcher
  (the gate fails before the change).
  CONTROL: alertname AuthentikTaskWorkersZero — Not in `FIRING`.
  CONTROL: alertname AuthentikServerDown — Not firing.
  CONTROL: alertname AuthentikWorkerDown — Not firing.
  CONTROL: alertname AuthentikPodCrashLooping — Not firing.
- **G5: real logins through both paths (CONTENTS).**
  - **G5a, forward-auth reaches the authorize endpoint (machine probe):**
    ```bash
    H=$(kubectl get httproute -n default homepage -o jsonpath='{.spec.hostnames[0]}')
    curl -s -o /dev/null -w '%{http_code} %{redirect_url}\n' "https://$H/" | grep -c '^302 .*/application/o/authorize/'
    ```
    PASS: `1`. FAIL: `0`, i.e. a 500/502/503 from a broken outpost or Envoy extAuth,
    or a 200 (auth bypassed). Measured 2026-12-04: `302` to `/application/o/authorize/`.
  - **G5b, OIDC token endpoint really issued a token (CONTENTS ASSERTION):** a fresh
    browser login (logged out, private window, password + MFA as configured) to
    Grafana (OIDC), then:
    ```bash
    kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d authentik -Atc \
      "select count(*) from authentik_providers_oauth2_accesstoken t join authentik_core_provider p on p.id=t.provider_id where p.name ilike '%grafana%' and t.expires > now() + interval '50 minutes'"
    ```
    Grafana's access-token validity is `hours=1`, so a row expiring more than 50 min
    from now was issued by `/application/o/token/` in the last 10 min. PASS: >= 1.
    FAIL: `0`, the browser rode a cached Grafana session or the token exchange failed.
  - **G5c, audit trail:**
    ```bash
    kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d authentik -Atc \
      "select action, created from authentik_events_event where action in ('login','authorize_application','login_failed','configuration_error') and created > now() - interval '20 minutes' order by created desc limit 10"
    ```
    PASS: at least one `login` (proves the password stage on the migrated password
    devices) and one `authorize_application` newer than T1, and **no**
    `configuration_error` (2026.11 turns non-dict property-mapping results into that
    event). FAIL: no `login` row (cached session; log out and repeat) or any
    `configuration_error`. Then the Homepage forward-auth browser login after the
    canary push in step 6.
- **G6: outposts on 2026.11.0, connected, ingress-suppressed, Services intact (CONTENTS).**
  Run no earlier than 6 min after the last push (outposts re-dial on up to a 300 s
  backoff). If it fails, wait 5 min and re-run ONCE.
  ```bash
  kubectl get deploy -n kube-system -o jsonpath='{range .items[*]}{.spec.template.spec.containers[0].image}{"\n"}{end}' | grep -c 'goauthentik/proxy:2026.11.0'   # 16
  kubectl get svc -n kube-system -o name | grep -c ak-outpost                                                                          # 33
  kubectl get ingress -A -o name | wc -l | tr -d ' '                                                                                    # 0
  POD=$(kubectl get pods -n kube-system -l app.kubernetes.io/component=server -o jsonpath='{.items[0].metadata.name}')
  kubectl exec -n kube-system "$POD" -c server -- ak shell -c "
  from authentik.outposts.models import Outpost, OutpostState
  for o in Outpost.objects.all(): print('OP', o.name, '|', o.service_connection, '|', o.config.kubernetes_disabled_components, sorted({str(s.version) for s in OutpostState.for_outpost(o)}))
  print('OPCOUNT', Outpost.objects.count())
  " 2>/dev/null | grep -e '^OP' | grep -v "\['ingress'\] \['2026.11.0'\]"
  ```
  This is the LIVE outpost list (CLAUDE.md "Audit outposts from the LIVE object list"),
  including the managed `authentik Embedded Outpost`. PASS: `16`, `33`, `0`, and the
  last command prints only `OPCOUNT 17`. FAIL readings: `15` or fewer = a push
  skipped; `32` or fewer = the portless-Service bug deleted a Service (SOP section 2);
  non-zero Ingress count = an outpost published its own Ingress (hostname hijack);
  any `OP` line = that outpost lost `['ingress']` (an upgrade-time default change on a
  code-created object) or is not connected on the new build; `OPCOUNT` other than 17 =
  the upgrade created or dropped an outpost; audit it before closing. Measured
  2026-12-04 on 2026.8.7: all 17 lines read `['ingress'] ['2026.8.7']` on the `Local
  Kubernetes Cluster` connection, so the filter matches today's healthy state with the
  version swapped. Also run `python3 runbooks/tests/test-outpost-ingress-suppression.py`
  (the sweep's s12 check) and confirm PASS.

  CONTROL: metric authentik_outpost_connection — Three readings, all required:
  - Q1 `count(count by (outpost_name)(authentik_outpost_connection{version="2026.11.0"} == 1))` = exactly **17**
    (16 forward-auth + embedded; 19 series because the embedded outpost reports once per server pod).
    EMPTY is a FAIL. Measured: 17 with the 2026.8.7 matcher, EMPTY with 2026.11.0 today.
  - Q2 `count(authentik_outpost_connection{version!="2026.11.0"}) or vector(0)` = **0** (stale old-version series
    disappear about 5 min after the last push).
  - Q3 `count(authentik_outpost_connection == 0) or vector(0)` = **0**.
  CONTROL: alertname AuthentikOutpostNotUpdated — Not firing 20 min after step 6.
  CONTROL: alertname AuthentikOutpostDisconnected — Not firing 20 min after step 6.
  CONTROL: alertname AuthentikOutpostMetricsAbsent — Not firing.

## 5. Rollback

Decide by WHERE it failed. Never `kubectl delete` an outpost Deployment and never
`o.save()` to "fix" one.

**A. Failed before any migration ran** (step 4 log shows "Major version skips",
"additional tenant schemas" or the base-URL refusal, and pre-check 4's `VH` still reads
`2026.8.7` from a still-running old pod or the dump): a plain revert is safe.
```bash
git revert --no-edit <step-3 sha>
git show --stat HEAD && git log -1 --format=%s     # 1 file, subject "Revert ..."
git push
```
Confirm with G1 grepping for `2026.8.7` and G5.

**B. Migrations ran (G2 `VH 2026.11.0`) and a later gate failed: revert + DB restore.**
The 2026.8.7 code refuses a DB whose newest version row is 2026.11.0, so the revert
alone crashloops. This is the procedure (operator present; SSO is down throughout,
about 15 min for an 11k-event DB):
1. **Stop every writer, via git.** A plain revert is NOT enough: the new 2026.8.7
   ReplicaSet crashloops on the version guard, so the rollout never completes and the
   old 2026.11.0 pods keep serving and writing. One commit: revert the step 3 sha AND
   set `server.replicas: 0` and `worker.replicas: 0` in the same file:
   ```bash
   git revert --no-commit <step-3 sha>
   sed -i '' -e 's|^      replicas: 3$|      replicas: 0|' kubernetes/apps/kube-system/authentik/app/helmrelease.yaml
   grep -c '^      replicas: 0$' kubernetes/apps/kube-system/authentik/app/helmrelease.yaml   # must print 2
   git commit --only kubernetes/apps/kube-system/authentik/app/helmrelease.yaml -m "revert(authentik): 2026.11.0 rollback, scale to 0 for DB restore"
   git show --stat HEAD && git log -1 --format=%s && git push
   kubectl get pods -n kube-system -l app.kubernetes.io/instance=authentik -o name | grep -c -e server -e worker   # wait for 0
   ```
   (Dry-tested on a scratch copy 2026-12-04: the two `replicas: 3` lines, server and
   worker, are the only matches.) Also suspend the hourly `authentik-db-probe` and
   6-hourly `authentik-channels-cleanup` CronJobs' next run by checking their
   schedule; both are read/cleanup clients and harmless, but do not start the swap
   while one is running.
2. Verify the pre-check 5 dump: on the NAS share `backups/db-dumps/authentik-pg/authentik/`,
   `sha256sum -c <file>.sha256` (SOP backup.md "Restore").
3. Take a forensic dump of the migrated DB first (it holds secrets: purge after):
   `kubectl exec -n kube-system deploy/authentik-pg -- pg_dump -U authentik -Fc authentik > ~/db-dumps/authentik-2611-failed-<ts>.dump`
4. Restore into a fresh database and swap, so the failed one survives until the swap
   is proven. Copy the dump into the pod (`kubectl cp` to `/tmp/pre2611.dump`), then:
   ```bash
   kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d postgres -c 'create database authentik_restore'
   kubectl exec -n kube-system deploy/authentik-pg -- pg_restore -U authentik -d authentik_restore --no-owner --exit-on-error /tmp/pre2611.dump
   kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d authentik_restore -Atc "select version from authentik_version_history order by timestamp desc limit 1"   # 2026.8.7
   kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d authentik_restore -Atc "select count(*) from django_migrations"                                             # 777
   kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d postgres -c "select pg_terminate_backend(pid) from pg_stat_activity where datname='authentik' and pid<>pg_backend_pid()"
   kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d postgres -c 'alter database authentik rename to authentik_failed_2611'
   kubectl exec -n kube-system deploy/authentik-pg -- psql -U authentik -d postgres -c 'alter database authentik_restore rename to authentik'
   ```
   (The `_globals` file restores roles only if the role itself was lost; it was not.)
5. Scale back up through git: `git revert --no-edit <step-B1 sha>` would also undo the
   version revert, so instead edit the two `replicas: 0` lines back to `replicas: 3`
   (same sed, swapped), `git commit --only` that file, verify subject, push.
6. Confirm: G1 on `2026.8.7`, pre-check 4 output equal to the saved baseline
   (`VH 2026.8.7`, `MIGCOUNT 777`, same BP/GT/TOKCNT), G5 logins. Users who logged in
   or changed a password during the failed window lose that change (data loss window
   = T1 to the swap; announce it). Drop `authentik_failed_2611` only after a clean day.
7. Last resort if the logical restore fails: restore the Longhorn backup proven in
   pre-check 6 per `docs/sops/backup.md` / `docs/sops/longhorn.md`.

**Outposts (any step 6 failure):** for each outpost already pushed,
`kubectl set image -n kube-system deploy/ak-outpost-<app>-forward-auth proxy=ghcr.io/goauthentik/proxy:2026.8.7`.
If a Service vanished (`32` in G6), recreate it by copying an intact sibling's spec:
`selector` = the Deployment's `spec.selector.matchLabels`, ports 9000 (http) and 9443
(https), numeric `targetPort` (SOP section 2). After a server rollback (B), push every
outpost back to 2026.8.7 so versions agree.

Afterwards: delete the silence, `runbooks/update-marker.sh clear authentik`, leave
Renovate PRs open (held by the deny rule) and file a finding with the failure.

## 6. Interference notes

- **Attended, operator-present slot only** (sun-attended preferred for its budget): a
  real-browser login gate, a manual 16-outpost push, and a rollback that is a live DB
  restore. Not `nightly`, never SD-10. No reboot. 80 min.
- **Not before 2026-12-08** (pre-check 2): authentik-pg's PG19 cutover (2026-12-01) must
  have soaked 7 days and its PG rollback option be consciously closed, because this
  plan migrates the schema forward on top of it.
- **flux-oci-chart-sources** (vetted, `sun-attended:2026-12-13`): rewrites this
  HelmRelease's chart source and rolls authentik in stage 5. Declared. Do not share a
  window; if it lands first, step 2's sed still matches `version:` only if that plan
  kept a `version:` line, so re-read the file and re-dry-test the sed.
- **helm-drift-detection**, **flux-reconciler-impersonation**: change how
  helm-controller applies this HR. Declared.
- **postgres-fleet-18.7-bookworm** (draft) is STALE: its stage 2 still moves
  authentik-pg to `postgres:18.7-bookworm`, but the server is on 19.0 with PGDATA
  `19/data`; executing it would point an 18 binary at a 19 data dir. Declared here and
  reported as a repo correction. **postgres-fleet-19.0** edits the very CronJob this
  plan's backup_gate uses. Declared.
- **Envoy data plane** (`envoy-proxy-config-distroless-v1.40.x`, blocked), **coredns-1.50.5**,
  **cilium-1.20.5**, **talos-linux-1.14.6**, **longhorn-1.13.0**, **etcd-timeouts-5000-500**:
  each would make a login failure or a migration stall unattributable. Declared.
- **Prometheus is the instrument** (G4/G6): `kube-prometheus-stack-93.3.0` declared.
- **Related authentik plans**: `authentik-web-max-requests` (executed 2026-10-31,
  soak passed, `AUTHENTIK_WEB__MAX_REQUESTS` env stays and is unaffected by 2026.11)
  and `authentik-pg18-lockstep` (executed 2026-09-08) impose no ordering now and are
  due for retirement, so they are deliberately not referenced (a ref would turn into
  DEAD-REF when they are deleted). `authentik-pg17-decommission` is done.
- **Not adopted here (follow-ups, not this plan):** the `-distroless` server image
  (would break the `sh`-based init container), and the removed multi-tenancy
  settings (we never set them).
