---
plan_id: authentik-2026.11.0
component: authentik
pr: 673                               # "feat(helm): update authentik ( 2026.8.7 -> 2026.11.0 )", OPEN, opened 2026-12-04.
                                      # Its sibling #670 "feat(container): update ghcr.io/goauthentik/server ( 2026.8.7 ->
                                      # 2026.11.0 )" (the two init pins, opened 2026-12-04, OPEN) is the server-image half.
                                      # Both touch only helmrelease.yaml (gh pr view, 2026-12-12). Do NOT merge either alone:
                                      # section 3 lands the union in ONE commit, then step 8 closes BOTH naming that sha.
kind: chart
current: "chart 2026.8.7; server+worker ghcr.io/goauthentik/server:2026.8.7 (chart appVersion); both patch-session-settings initContainers pinned :2026.8.7; 17 managed proxy outposts on ghcr.io/goauthentik/proxy:2026.8.7; DB deployment/authentik-pg postgres:19.0-bookworm, authentik_version_history newest 2026.8.7"
target: "chart 2026.11.0 + both initContainer pins ghcr.io/goauthentik/server:2026.11.0 in ONE commit; 17 managed proxy outposts pushed to ghcr.io/goauthentik/proxy:2026.11.0"
update_type: minor                    # upstream calls 2026.8 -> 2026.11 one MAJOR release step (YYYY.M families).
                                      # It is NOT a three-step jump: there is no 2026.9 or 2026.10 (gh release list).
risk: high                            # identity plane for the whole estate + ~86 FORWARD-ONLY Django migrations
                                      # (passwords move to password devices, refresh tokens gain hash/family columns,
                                      # event index rebuild, tenant models dropped) + the 2026.8.7 code refuses to
                                      # start against a DB stamped 2026.11 (lifecycle/migrate.py ensure_allowed_version),
                                      # so rollback is a DATABASE RESTORE, not a git revert. Last feature-release jump
                                      # (2026.5.6 -> 2026.8.0) crashlooped every replica.
est_duration_min: 82                  # pre-checks incl. manual dump 20 | edit+commit+roll+migrations 15 | server gates 10 |
                                      # 17-outpost push with canary 22 | outpost/blueprint gates 10 | close-out 5.
                                      # Over the sat-attended schedulable budget (90 - 20 = 70): sun-attended only.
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
    - "restore-proof scratch volume/pv/pvc/pod in kube-system + storage (pre-check 6, label restore-proof=true; restored from backup, never the source volume)"
    - "pod/kube-system/ak-dump-fetch (Rollback B step 2 only): mounts pvc/db-dumps READ-ONLY; the PVC/PV are never deleted or edited"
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
    - deployment/ak-outpost-splitfairy-mail-forward-auth   # managed outpost created 2026-12-13T19:14:52Z (proxy:2026.8.7, EP 9000 9443)
    - deployment/ak-outpost-uptime-kuma-forward-auth
    - "authentik Embedded Outpost (runs inside authentik-server, follows the server image; Service ak-outpost-authentik-embedded-outpost)"
    - "upstream default/ + system/ blueprints re-apply on the bump (5 default/ files changed upstream, incl. rbac-role-read-only)"
  shared:
    - identity-provider   # authentik = SSO (6 OIDC apps, 23 OAuth2 providers (incl. proxy providers)) + forward-auth for the estate
    - authentik           # every OIDC login and all 17 forward-auth-protected apps (15 SecurityPolicies)
    - gateway/envoy       # authentik-server is published on envoy-external; outposts back every SecurityPolicy extAuth
    - monitoring          # section 4 reads Prometheus series + alert state (the window's instrument)
    - cifs-db-dumps       # pre-check 5 writes the pre-upgrade logical dump to the NAS db-dumps share
depends_on: []            # authentik-web-max-requests and authentik-pg18-lockstep are both status executed and
                          # due for deletion (README: executed plans are retired); referencing them would become a
                          # DEAD-REF. The real prerequisite (PG19 soak) has no plan file: pre-check 2 gates it.
conflicts_with:                          # Re-derived 2026-12-12. Dropped as retired (they would turn into DEAD-REFs when
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): envoy-proxy-config-distroless-v1.40.2, envoy-proxy-config-distroless-v1.40.0, coredns-1.50.5, cilium-1.20.5, nocodb-2026.10.1, frigate-reolink-go2rtc-flv
                                         # their files are deleted): postgres-fleet-18.7-bookworm (superseded),
                                         # postgres-fleet-19.0 (executed), kube-prometheus-stack-93.3.0 (superseded).
  - flux-oci-chart-sources               # vetted, sun-attended:2026-12-20 carries its STAGE 3 ONLY (no authentik). Its stage 5
                                         # moves THIS HelmRelease to an OCI chartRef and rolls authentik; stage 5 is unscheduled.
                                         # Same file, same roll; never the same window, and whichever lands second must re-read
                                         # the other's diff.
  - helm-drift-detection                 # vetted, sat-attended:2026-12-19: patches null-bearing HelmReleases incl. kube-system/authentik
  - flux-reconciler-impersonation        # exclusive (blocked): changes how helm-controller applies this HR
  - kube-prometheus-stack-94.7.1         # draft, exclusive (PR #678; lists us back): G4/G6 and the pre-check 0b etcd gate read
                                         # Prometheus, the window's instrument. ANY same-night kube-prometheus-stack bump is
                                         # forbidden, including the open major Renovate PR #735 (94.4.0 -> 96.2.1), which has no plan.
  - longhorn-priority-class-critical     # vetted, exclusive, sun-attended:2026-12-27: Longhorn control-plane change under
                                         # authentik-pg-data while this plan migrates it forward; never the same window.
  - talos-linux-1.14.6                   # blocked, exclusive: node roll evicts authentik pods mid-migration
  - longhorn-1.13.0                      # draft, exclusive: engine work under authentik-pg-data during forward migrations
  - etcd-timeouts-5000-500               # blocked: etcd/apiserver must be quiet during the roll
  - mealie-3.32.0                        # draft, re-planned in place to v3.33.0 on 2026-12-14, window null; its 4.5 gate is an
                                         # Authentik OIDC login; never the same window (lists this plan back).
  - envoy-gateway-1.10.1                 # draft, exclusive; lists this plan: restarts the Envoy data plane that carries every
                                         # extAuth call and the authentik-server route
  - pgadmin-9.20.0                       # draft; lists this plan: its 4.5 login gate is an OAuth2 round-trip through Authentik
  - grafana-14.9.0                       # draft: restarts Grafana, which is G5b's OIDC login target; its own gate checks the
                                         # Authentik OAuth button
  - flux-fleet-0.65.0                    # draft: rolls flux-operator, which re-applies the FluxInstance that owns helm-controller
                                         # (its 4.4 gate asserts the controllers do NOT restart); step 4 reads helm-controller's
                                         # upgrade/remediation behaviour and Rollback B depends on it
  - superset-0.23.1                      # draft, window null: its G4 ends in a browser login "via Authentik at the Superset
                                         # hostname"; in the same window a failed login is ambiguous (does not list us yet)
                                         # which step 6 re-images (its section 4 still names the retired authentik-2026.8.5)
exclusive: false
security_ref: F-550353b8              # open security finding on the LIVE ghcr.io/goauthentik/proxy:2026.8.7 tag, rated fixable by a
                                      # newer upstream tag (the 17 outposts this plan pushes in step 6). Also driven by F-dde4caa6,
                                      # the same finding shape on the live ghcr.io/goauthentik/server:2026.8.7 tag (server+worker).
                                      # SCALAR ON PURPOSE: render-board.py (line 156-157) keeps a ref only if str(ref) starts
                                      # with "F-", so a YAML list here would silently drop BOTH ids. Both security ids are
                                      # therefore carried in finding_refs below, which IS a list (finding-triage.py line 230).
                                      # Detail stays on the DB records (policy-cli.py finding show); none in this file.
capability_change: true               # feature release with behaviour changes that reach us: the managed
                                      # "authentik Read-only" role gains Admin-interface access (permission change;
                                      # 0 members today), flow messages leave the WebSocket (other tabs no longer
                                      # auto-reload after login), GET /core/applications/ stops evaluating policies,
                                      # Base URL becomes mandatory, GeoIP default paths change.
rollback_class: backup-restore        # forward-only migrations + a version guard that blocks 2026.8.7 on a 2026.11 DB.
backup_gate: "Pre-check 5: a manual db-dump-authentik-pg job completed AFTER the pre-check started (pushgateway db_dump_last_success_timestamp_seconds{dbinstance=authentik-pg,database=authentik} newer than the recorded T0, sha256 sidecar written by the job, and the job log carries exactly one '] OK   authentik: ' line, which db-dump.sh prints only after its own size quarantine passed: a new dump below MIN_RATIO=50 percent of the previous good one logs FAIL, is moved to <ts>.suspect and fails the job) AND pre-check 6 (the restore_proof gate below) prints RESTORE PROVEN as superuser 'authentik' with a non-zero authentik.authentik_core_user count. Both PASS before step 2."
restore_proof: "Pre-check 6 (scratch-only, never touches the source volume; one real run recorded BEFORE the window and again at window start): .venv/bin/python3 runbooks/backup-restore-proof.py --volume authentik-pg-data --namespace kube-system --image postgres:19.0-bookworm --pgdata /var/lib/postgresql/data/19/data --superuser authentik --smoke-table authentik.authentik_core_user. The probe mounts the restored volume at /var/lib/postgresql/data and the PG19 cluster lives at <PV>/19/data. PASS only if the output contains the text as superuser 'authentik', authentik.authentik_core_user=<N> rows with N >= 1. Any other line (a fresh initdb answers only as 'postgres' and has no authentik database) is NO-GO."
finding_refs: [F-aeeadcd9, F-550353b8, F-dde4caa6]
                                      # F-aeeadcd9: open version finding "authentik: chart 2026.8.7 -> 2026.11.0 (minor)" (newest
                                      # row status unchanged, last_seen 2026-12-10; sweep_findings, DSN up, 2026-12-12).
                                      # F-550353b8 (proxy tag, step 6) and F-dde4caa6 (server tag, step 3): open security rows
                                      # (status unchanged, 2026-12-12) this plan answers by bumping the tags; whether each closes
                                      # is decided by the sweep's re-scan after step 6, not by this plan.
                                      # The plan-or-page pass joins on these ids.
review: needs-fix@2026-12-14   # plan-reviewer 2026-12-14: needs-fix (see status note)
status: draft   # 2026-12-14 final scheduler: NEEDS-FIX (premises 9/9 PASS): the outpost controller re-renders managed outposts from the server version, so manual `set image` rollback/canary does not hold and G6 checks a transient state; re-plan outposts around the controller and re-run Service/endpoint checks after its reconcile
window: null   # 2026-12-14: needs-fix, not slotted
                                      # login gates + a possible DB restore. Not nightly. Starts only if the pre-check 0b
                                      # etcd gate prints both PASS lines (it FAILED 2026-12-12: lease5xx_6h 1227.7, alert firing).
premises:
  - id: etcd-lease-rule-loaded
    why: "Pre-check 0b's etcd window-start gate reads this rule's state; not loaded = the gate cannot fail. Copied from flux-oci-chart-sources. Deliberately NOT the gate itself: the lease-5xx count and the rule STATE fail by design while etcd stalls, and a by-design premise failure would be flagged needs_replan (premise-fail) by nightly plan-refine. Verified 2026-12-12: prints EtcdLeaseRenewalErrorsHigh; negative control rule_name NoSuchRuleXyz prints empty output (fails closed)."
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules?rule_name%5B%5D=EtcdLeaseRenewalErrorsHigh' | jq -r '.data.groups[].rules[].name'
    expect_exact: "EtcdLeaseRenewalErrorsHigh"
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
  - id: seventeen-outposts-on-2026.8.7
    why: "Step 6 pushes exactly 17 outpost Deployments. Measured 2026-12-14: 17 on proxy:2026.8.7; 18 Outpost rows (17 + embedded), all ['ingress']"
    run: kubectl get deploy -n kube-system -o jsonpath='{range .items[*]}{.spec.template.spec.containers[0].image}{"\n"}{end}' | grep -c 'goauthentik/proxy:2026.8.7'
    expect_exact: "17"
  - id: outpost-services-35
    why: "17 x (svc + -metrics) + embedded = 35 (measured 2026-12-14). Baseline for G6; a lower count after step 6 = the portless-Service bug (SOP authentik.md section 2)."
    run: kubectl get svc -n kube-system -o name | grep -c ak-outpost
    expect_exact: "35"
  - id: no-ingress-objects
    why: "Zero Ingress objects cluster-wide; an outpost-published Ingress is the known post-upgrade hostname hijack. Counts the JSON items list, so a kubectl failure prints NOTHING (premise fails on rc=1 / empty output) instead of the old `-o name | wc -l` reading 0. Measured 2026-12-12: live prints INGRESS 0; the same counter on kube-system Services prints INGRESS 50 (a non-empty list counts); with the resource misspelled (ingressx) plan-premises run_premise reports passed=False rc=1, while the old wc -l counter printed 0."
    run: kubectl get ingress -A -o json | jq '.items' | jq -r '"INGRESS \(length)"'
    expect_exact: "INGRESS 0"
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
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-04"
---

# authentik 2026.8.7 -> 2026.11.0 (chart + both init pins in lockstep, forward migrations, then the 17 outposts)

## 1. Summary & why held

Three pins move in ONE commit in
`kubernetes/apps/kube-system/authentik/app/helmrelease.yaml`: `spec.chart.spec.version`
(line 13) and the two `patch-session-settings` initContainer images (lines 147 and
314). Then the 17 managed proxy outposts are pushed by hand, because a server upgrade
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
its own role" startup step is a no-op here. 2026.8.7 has run on PG19 since 2026-12-01
(re-measured 2026-12-12: pod started 2026-12-01T23:00:10Z, 0 restarts, 11 days).

**Upstream evidence (2026.11.0 release notes, `website/docs/releases/2026/v2026.11/index.mdx`
at tag `version/2026.11.0`), each breaking change checked against this estate:**

| Breaking change (quoted) | Live check 2026-12-04 | Effect here |
|---|---|---|
| "Base URL is now required ... authentik does not start until a base URL is configured" | system setting `base_url` is set (non-empty) and equals the embedded outpost host | none; pre-check 4 re-asserts it |
| "Multi-tenancy has been removed ... If the database still contains additional tenant schemas, the upgrade stops before applying any migrations" | code check is `nspname LIKE 't\_%'`; schemas besides public/pg_*: only `template`, which does not match | none; pre-check 4 re-asserts zero `t_` schemas |
| "The read-only role can open the Admin interface ... every existing member of the role gains access" | role `authentik Read-only` is bound to group `authentik Read-only`, which has 0 users | permission widens on an empty role; recorded as capability change |
| "Imported password hashes must match the import settings": hashes imported with `AUTHENTIK_BOOTSTRAP_PASSWORD_HASH` or the `set_password_hash` API "must now use a supported hasher and match the parameters of this authentik version ... bootstrap imports have no override" | 2026-12-12: no `AUTHENTIK_BOOTSTRAP*` key and no `set_password_hash` call anywhere under `kubernetes/`, `docs/` or `runbooks/` (grep -rli: only this plan file; SOPS keeps key names in clear, control grep for `SECRET_AUTHENTIK` finds 3 files) | none ("Stored hashes and blueprint imports are unaffected") |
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
successfully. Our 27 `cberg/` blueprints reference no renamed default object (the
five changed `default/` files change titles, expressions and one `!Env`, no slugs).
The 27th, `splitfairy-mail-blueprint.yaml` (4f8a9b296, 2026-12-13), was checked
2026-12-14: it uses `!Find` only on group `authentik Admins` and only the
proxyprovider / outpost / application / policybinding models, sets
`kubernetes_disabled_components: [ingress]`, and does not reference `tenant`.
The upstream blueprint file set is identical between `version/2026.8.7` and
`version/2026.11.0` (git trees, 2026-12-14: default 19, system 11, migrations 1),
so the `BP` line is expected to be unchanged by the upgrade.

**Chart diff** (`helm pull` 2026.8.7 vs 2026.11.0, `diff -rq`): `Chart.yaml`,
`Chart.lock`, README and two `values.yaml` lines (the geoip paths). Templates are
byte-identical, but the RENDER is not image-tags-only: `helm template` of both charts
with the real HelmRelease values (2026-12-12, 36 changed lines) also changes the
chart/version labels, and the chart-rendered Secret's
`AUTHENTIK_EVENTS__CONTEXT_PROCESSORS__GEOIP` / `__ASN` move from
the MaxMind files `GeoLite2-City.mmdb` / `GeoLite2-ASN.mmdb` under `/geoip/` to
`/geoip/dbip-city-lite.mmdb` / `/geoip/dbip-asn-lite.mmdb`, so the server and worker
pod-template `checksum/secret` annotation changes too. Harmless here: `geoip.enabled:
false` (helmrelease.yaml line 360), so no GeoIP volume is mounted at the old paths
today or at the new ones after, i.e. the same "no database" state; the pods roll
anyway for the image change.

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

**Managed outposts do NOT follow the server.** All 17 `ak-outpost-*-forward-auth`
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
   breaking-change table at the GO, not "minor bump, go?". The GO is acted on only after
   pre-check 0b prints both PASS lines.

0b. **HARD etcd GATE** (copied from `flux-oci-chart-sources` section 2(0), the operator
   decision of 2026-12-12: an unstable etcd made the Flux controllers lose leader election
   and restart mid-reconcile; this plan's helm upgrade starts FORWARD-ONLY migrations).
   Run at window start, before acting on the GO and before pre-check 5, and AGAIN
   immediately before step 3's commit. Both lines must print PASS; anything else = do
   not start (or do not commit), paste both printed values into the window record
   ("deferred: etcd gate <value> <state>"), defer the plan. Premise `etcd-lease-rule-loaded`
   proves the rule exists, so the state read cannot silently come back empty.
   ```bash
   P='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1'
   LEASE5XX=$(kubectl get --raw "$P/query?query=sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%2Ccode%3D~%225..%22%7D%5B6h%5D))%20or%20(0%20*%20sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%7D%5B6h%5D)))" | jq -r '.data.result[0].value[1]')
   RULESTATE=$(kubectl get --raw "$P/rules?rule_name%5B%5D=EtcdLeaseRenewalErrorsHigh" | jq -r '.data.groups[].rules[].state')
   echo "lease5xx_6h=$LEASE5XX rule=$RULESTATE"
   python3 -c "import sys; v=sys.argv[1]; print('PASS lease5xx' if v not in ('','null') and float(v) < 500 else 'FAIL lease5xx='+v)" "$LEASE5XX"
   test "$RULESTATE" = inactive && echo "PASS alert-inactive" || echo "FAIL alert-state=[$RULESTATE]"
   ```
   (flux-oci's Flux-restart baseline lines are specific to that plan and omitted.)
   Measured 2026-12-12 ~17:05 CET: `lease5xx_6h=1227.722243318729 rule=firing` ->
   `FAIL lease5xx=1227.72...` and `FAIL alert-state=[firing]`, so this plan would defer
   today. Known-bad controls run the same day: metric renamed `apiserver_request_totalx`
   -> `FAIL lease5xx=null`; `rule_name NoSuchRuleXyz` -> `FAIL alert-state=[]`.
   Informational, not a gate: `sum(increase(etcd_server_leader_changes_seen_total[6h]))`
   read 152 at the same time (170 earlier in the afternoon); record it.
1. **Premises:** `.venv/bin/python3 runbooks/plan-premises.py authentik-2026.11.0`.
   All nine must PASS (8/8 of the pre-existing ones PASS 2026-12-12; `etcd-lease-rule-loaded`
   prints the rule name the same day). If the outpost count is not 17 or the Service count
   not 35, re-derive the step 6 list from the live Outpost list first (2026-12-14: the
   managed outpost `splitfairy-mail-forward-auth`, created 2026-12-13, raised 16/33 to 17/35).
   **Count drift is not a STOP.** If the `cberg` blueprint count or the `GT ... of N`
   provider count printed by pre-check 4 differs from the values recorded there (a
   blueprint or provider added between planning and the window), RE-BASELINE: the
   pre-check 4 output written to `/private/tmp/authentik-2026.11.0-baseline.txt` at window
   start IS the baseline G3 diffs against, so record the new numbers in the window record
   and continue. (Re-run pre-check 4 only BEFORE pre-check 5: its `tee` overwrites the file,
   and pre-check 5 appends the `T0=` / `DUMPFILE=` lines Rollback B reads.) STOP only on a
   non-empty `notok`, a `FAIL tags` line, or `VH` / `TSCHEMAS` / `BASEURL_SET` outside the
   expected values listed in pre-check 4.
2. **PG19 soak (SATISFIED 2026-12-12: pod started 2026-12-01T23:00:10Z, 0 restarts, 11
   days; re-check at window start).** authentik-pg moved to PG19 on 2026-12-01. Do not run
   before **2026-12-08** (7 clean days), so a regression stays attributable and the PG
   rollback decision (18 data dir) is closed BEFORE this plan migrates the schema
   forward. After this plan, rolling PG back to the 18 data dir would also lose every
   write since 2026-12-01. A restart count above 0 or a newer pg-deployment commit
   means the soak restarted: STOP and re-decide with the operator. Check:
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
   Expect #673 (chart) and #670 (server image = the two init pins), both OPEN.
   If a Renovate PR was merged alone, the end state may be half-reached; land only the
   missing pins in step 2, and re-run pre-check 4 at once (a chart-only merge already
   ran the migrations). Also confirm #697 and #699 (postgres digest `cac45fb` ->
   `5ff0267`) are NOT merged in this window: #697 moves the `dump` client image of
   `cronjob/db-dump-authentik-pg` (the backup_gate instrument) and #699 the authentik
   probe/cleanup CronJobs. Live dump image 2026-12-12: `postgres:19.0-alpine@sha256:cac45fb...`.
4. **DB preconditions + baselines (CONTENTS baseline for G2/G3).** ONE Bash call. `OUT`
   defaults to the baseline file; G2, G3, step 7 and Rollback B step 6 re-run this SAME
   block with a different `OUT` (never the default there: the baseline also carries the
   `T0=` and `DUMPFILE=` lines pre-check 5 appends, and Rollback B reads `DUMPFILE=` from it).
   ```bash
   OUT=${OUT:-/private/tmp/authentik-2026.11.0-baseline.txt}
   W=$(kubectl get pods -n kube-system -l app.kubernetes.io/component=worker -o jsonpath='{.items[0].metadata.name}')
   kubectl exec -n kube-system "$W" -c worker -- ak shell -c "
   from django.db import connection
   c=connection.cursor()
   c.execute('select version from authentik_version_history order by timestamp desc limit 1'); print('VH', c.fetchone()[0])
   c.execute(\"select count(*) from pg_namespace where nspname like 't\\\\_%'\"); print('TSCHEMAS', c.fetchone()[0])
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
   try:
       from authentik.admin.models import SystemSettings
       print('BASEURL_SET', bool(SystemSettings.objects.get(pk=True).base_url), 'via=SystemSettings')
   except ImportError:
       from authentik.tenants.models import Tenant
       print('BASEURL_SET', bool(Tenant.objects.first().base_url), 'via=Tenant')
   " 2>"$OUT.err" | grep -E '^(VH|TSCHEMAS|BP|GT|MIGCOUNT|TOKCNT|ROGROUP|BASEURL_SET) ' | tee "$OUT"
   N=$(cut -d' ' -f1 "$OUT" | sort -u | grep -cE '^(VH|TSCHEMAS|BP|GT|MIGCOUNT|TOKCNT|ROGROUP|BASEURL_SET)$')
   test "$N" = 8 && echo "PASS tags 8/8" || { echo "FAIL tags $N/8 (stderr: $OUT.err)"; grep -E 'Error|DoesNotExist' "$OUT.err" | tail -2; }
   ```
   **Why the base-URL line is last and version-aware (B1, 2026-12-12).** `authentik.tenants.models`
   does not exist at `version/2026.11.0` (the tag's tree keeps only `authentik/tenants/{apps.py,
   migrations/}`; migration `tenants/0010_delete_domain_delete_tenant` drops the model), and
   `base_url` lives on `authentik.admin.models.SystemSettings`, a singleton read upstream as
   `SystemSettings.objects.get(pk=True)` (`authentik/admin/utils.py` line 11,
   `get_system_settings()`). On 2026.8.7 `authentik.admin.models` holds only `VersionHistory`,
   so the import raises `ImportError` and the `Tenant` fallback runs. An `ak shell -c` script
   aborts at its first exception, so any failing line hides every line after it; that is
   what the 8-tag count catches. All other imports were checked against the 2026.11.0 sources
   (`BlueprintInstance.path/status`, `OAuth2Provider.grant_types`,
   `AuthenticatorStaticStage.token_count`, `Group.users` via `UserGroup`, the read-only group
   keeps the name `authentik Read-only` in `default/rbac-role-read-only.yaml`).
   Live run on 2026.8.7 (this exact block, `OUT` in the scratchpad; first run
   2026-12-12, re-measured 2026-12-14 after 4f8a9b296 added
   `splitfairy-mail-blueprint.yaml` + its proxy provider, which raised cberg 26 -> 27
   and the provider count 22 -> 23; every other line unchanged):
   ```
   VH 2026.8.7
   TSCHEMAS 0
   BP {'system': 11, 'cberg': 27, 'default': 19, 'migrations': 1} notok []
   GT empty [] of 23
   MIGCOUNT 777
   TOKCNT [('default-authenticator-static-setup', 10)]
   ROGROUP []
   BASEURL_SET True via=Tenant
   PASS tags 8/8
   ```
   Known-bad runs the same day, same live pod: the OLD ordering with the tenants import
   failing (emulated as `authentik.tenants.modelsx`, i.e. what 2026.11.0 does to the old
   script) printed only `VH` and `TSCHEMAS`, then `FAIL tags 2/8` and
   `ModuleNotFoundError: No module named 'authentik.tenants.modelsx'`; the group lookup
   pointed at a missing name printed six lines, then `FAIL tags 6/8` and
   `authentik.core.models.Group.DoesNotExist`. Expected values:
   - `VH 2026.8.7` (anything outside 2026.8.x: STOP, the version guard will refuse)
   - `TSCHEMAS 0` (non-zero: STOP, the upgrade halts before migrating; operator decision)
   - `BP {'system': 11, 'cberg': 27, 'default': 19, 'migrations': 1} notok []`
     (measured 2026-12-14 after 4f8a9b296 added splitfairy-mail-blueprint.yaml + its
     proxy provider; a different `cberg` count alone is a re-baseline, see pre-check 1)
   - `GT empty [] of 23` (same note; the list must stay empty, the count may re-baseline)
   - `MIGCOUNT 777`
   - `TOKCNT [('default-authenticator-static-setup', 10)]`
   - `ROGROUP []` (non-empty: review each member with the operator BEFORE step 2;
     2026.11 grants them Admin-interface access)
   - `BASEURL_SET True via=Tenant` (False: STOP. After the upgrade it must read
     `via=SystemSettings`; `via=Tenant` cannot occur on 2026.11 code)
   - `PASS tags 8/8` (any `FAIL tags`: STOP, read `$OUT.err`)

   A non-empty `notok` means STOP and fix it first (SOP "stuck in `error`").
5. **Fresh logical dump = the rollback artifact (backup_gate part 1).** SOP backup.md
   "Manual run". Pre-check 0b must have printed `PASS lease5xx` and `PASS alert-inactive`
   in this window (no separate etcd check here), then:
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
   a bad or quarantined `.suspect` dump, SOP backup.md "Integrity rules").
   **Record the exact dump file name** (Rollback B needs it). The script names it
   `$DUMP_ROOT/$INSTANCE/<db>/<UTC ts>.daily.dump` with a `.sha256` sidecar holding the
   basename (`db-dump.sh` lines 8, 42, 145-148; DUMP_ROOT=/dumps = PVC `kube-system/db-dumps`,
   `//<NAS>/backups` subdir `db-dumps`), and the job log prints the ts:
   ```bash
   L=$(kubectl logs -n kube-system job/db-dump-authentik-pg-pre2611 -c dump)
   TS=$(printf '%s\n' "$L" | sed -n 's/.* instance=authentik-pg engine=postgres .* ts=\([0-9]\{8\}T[0-9]\{6\}Z\)$/\1/p')
   printf '%s\n' "$L" | grep -c '\] OK   authentik: '                                   # must print 1
   test -n "$TS" && echo "DUMPFILE=/dumps/authentik-pg/authentik/$TS.daily.dump" | tee -a /private/tmp/authentik-2026.11.0-baseline.txt || echo "FAIL no ts in job log"
   ```
   Dry-tested 2026-12-12 with BSD sed against the real log of the 2026-12-11 CronJob run:
   `TS=20261211T213301Z`, OK count `1`; against a garbage line the sed prints nothing,
   so the `test -n` prints `FAIL no ts in job log`. A count other than 1 or a FAIL line:
   no rollback artifact, no step 2.
   The OK count is also the size check of the backup_gate: `db-dump.sh` (lines 131-142)
   prints `OK   authentik:` only after its own quarantine passed; a dump below
   `MIN_RATIO=50` percent of the previous good one logs `FAIL authentik: new dump ... <
   50% of previous good ...; quarantined, nothing pruned`, becomes `<ts>.suspect` and
   fails the job. Measured 2026-12-14: the real log of `db-dump-authentik-pg-29953293`
   gives count `1`; that quarantine line fed to the same grep gives `0`.
   No PASS, no step 2.
   **Lifetime of the rollback artifact.** The manual dump is an ordinary `*.daily.dump`
   in `/dumps/authentik-pg/authentik/`, and every later run of the CronJob
   (`33 21 * * *` UTC) prunes that directory to the newest `KEEP_DAILY=7` dailies
   (`db-dump.sh` lines 35, 84-97, 155). So the pre2611 file is deleted by the 7th
   scheduled run after the window, about 7 days later. (If the job runs on a UTC Sunday,
   `DOW=7`, the script also writes `<TS>.weekly.dump`, kept for `KEEP_WEEKLY=4` weekly
   runs, lines 36, 149-156; do not rely on it, the window may not be a UTC Sunday.) If
   the post-upgrade soak is extended past 6 days, copy the artifact aside before then:
   run Rollback B step 2's fetch block up to and including the local `shasum -a 256 -c`
   (skip the two `authentik-pg` copy lines), keep `$S` (mode 700; the dump holds
   secrets) and purge it when the soak is closed.
   **Keep `/private/tmp/authentik-2026.11.0-baseline.txt` until the window is closed**:
   Rollback B step 2 reads its `DUMPFILE=` line and step 6 diffs against its 8 tag lines.
6. **Longhorn backup restores (backup_gate part 2 = the `restore_proof` gate).**
   Scratch-only: the probe restores the newest Longhorn backup into a NEW scratch volume,
   PV, PVC and pod (all labelled `restore-proof=true`) and never touches
   `authentik-pg-data`. Record ONE real run before the window (any day, attended or
   not) and run it again at window start.
   ```bash
   python3 runbooks/longhorn-backup-age.py authentik-pg-data --max-hours 26
   .venv/bin/python3 runbooks/backup-restore-proof.py --volume authentik-pg-data --namespace kube-system \
     --image postgres:19.0-bookworm --pgdata /var/lib/postgresql/data/19/data --superuser authentik \
     --smoke-table authentik.authentik_core_user 2>&1 | tee /private/tmp/authentik-2026.11.0-restore-proof.txt
   grep -c -E "as superuser 'authentik', authentik\.authentik_core_user=[1-9][0-9]* rows" /private/tmp/authentik-2026.11.0-restore-proof.txt   # must print 1
   ```
   PASS: the age check prints `FRESH` and exits 0, AND the grep prints `1`, i.e. the
   proof's last line reads `RESTORE PROVEN: ... as superuser 'authentik',
   authentik.authentik_core_user=<N> rows` with N >= 1. Anything else is NO-GO.
   **Why the path is `/var/lib/postgresql/data/19/data`:** `backup-restore-proof.py`
   always mounts the restored volume at `/var/lib/postgresql/data` (line 219), while
   authentik-pg mounts the whole PV at `/var/lib/postgresql` and keeps the PG19 cluster
   at `<PV>/19/data` (live 2026-12-12: the PV root holds `18/`, `19/`, `lost+found`;
   PGDATA `/var/lib/postgresql/19/data`). The earlier `--pgdata /var/lib/postgresql/19/data`
   pointed OUTSIDE the mount: with `POSTGRES_PASSWORD` set (line 217) the entrypoint
   initdb's a FRESH cluster, `authentik` is absent, the role loop falls back to
   `postgres` (line 254), counts 3 template databases and passes `ndb >= 3` (line 285):
   a false `RESTORE PROVEN`.
   **How the gate fails on that known-bad input** (code path, lines 254-297): a fresh
   initdb has no `authentik` role (POSTGRES_USER unset), so the only answering role is
   `postgres`; the smoke table then runs `psql -U postgres -d authentik` against a
   database that does not exist and raises `table smoke failed` (exit 1); and even
   without the smoke table the line would read `as superuser 'postgres'`, which the
   grep rejects. Grep dry-tested 2026-12-12 (BSD grep) on four lines: `'authentik', ...=7
   rows` -> 1; `as superuser 'postgres'` -> 0; `...=0 rows` -> 0; no smoke suffix -> 0.
   Age check 2026-12-12: `authentik-pg-data 17.1h FRESH via backup-cr ... at=2026-12-11T23:03:58Z`
   (exit 0; `--max-hours 1` on the same backup prints `STALE`, exit 1).
   If the proof fails, the logical dump of pre-check 5 is still the primary rollback
   artifact, but the backup_gate is not met: record the failure as a finding and decide
   with the operator before step 2.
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
   (Q1, measured **18**, re-measured 2026-12-14 with the 2026.8.7 matcher) and
   `count(authentik_outpost_connection == 0) or vector(0)` (Q3, measured **0**); firing
   `Authentik*` alerts (measured none). If not 18/0, wait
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
3. **Commit only that file and push** (write the message file first). Re-run the
   pre-check 0b block immediately before this commit: both PASS lines, or no commit
   (`git restore kubernetes/apps/kube-system/authentik/app/helmrelease.yaml`, record
   the values, defer; nothing has reached the cluster yet):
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

   **Expected transient during the roll.** The first 2026.11.0 server pod migrates the
   schema while the remaining 2026.8.7 server/worker pods are still serving against it
   (`tenants/0010` drops the tenant model among the ~86 migrations). A few minutes of
   5xx on SSO logins and forward-auth during the rolling update are expected and are NOT
   by themselves a section 5 trigger. The verdict is `HRSTATE` below plus G1-G5, not a
   5xx seen mid-roll.

   **helm-controller remediation (it can roll back BEHIND you).** The HelmRelease has
   `upgrade.timeout: 30m` and `upgrade.remediation.retries: 3` with no `strategy`
   (helmrelease.yaml lines 21-25), and the CRD default is rollback (`kubectl explain
   helmrelease.spec.upgrade.remediation.strategy`: "Defaults to 'rollback'"; retries:
   "Remediation, using 'Strategy', is performed between each attempt"). So if the release
   does not become Ready within 30 min, helm-controller itself runs `helm rollback` to
   chart 2026.8.7 AFTER the migrations may have run; those 2026.8.7 pods then crashloop on
   the version guard, and the controller re-attempts the upgrade up to 3 times. The
   `rollout status --timeout=15m` above can return before the controller decides, so after
   it, and again before G1, read the release state (ONE Bash call):
   ```bash
   kubectl get hr authentik -n kube-system -o json | python3 -c "
   import sys, json
   s = json.load(sys.stdin).get('status', {})
   c = {x['type']: (x['status'], x.get('reason')) for x in s.get('conditions', [])}
   h = [(x.get('chartVersion'), x.get('status')) for x in s.get('history', [])[:4]]
   new = [i for i, x in enumerate(h) if x[0] == '2026.11.0']
   if s.get('upgradeFailures') or s.get('failures') or 'Remediated' in c or (new and new[0] > 0):
       v = 'REMEDIATED'
   elif not new:
       v = 'NOT-UPGRADED'
   elif h[0][1] != 'deployed':
       v = 'FAILED-OR-PENDING'
   else:
       v = 'CLEAN'
   print('HRSTATE', v, 'upgradeFailures=%s' % s.get('upgradeFailures', 0), 'Remediated=%s' % (c.get('Remediated'),), 'Ready=%s' % (c.get('Ready'),), 'history=%s' % h)
   sys.exit(0 if v == 'CLEAN' else 1)
   "
   kubectl events -n kube-system --for helmrelease/authentik | grep -i -e rollback -e remediat -e 'upgrade.*fail'
   ```
   PASS: `HRSTATE CLEAN` (newest history entry `('2026.11.0', 'deployed')`, no
   `Remediated` condition, no failure counter) and the events grep prints nothing.
   `HRSTATE REMEDIATED`, `FAILED-OR-PENDING`, or any rollback/remediation event: treat
   it as **Rollback B**, not A. Read `VH` with the pre-check 4 block
   (`OUT=/private/tmp/authentik-2026.11.0-hr.txt`, from any pod that still answers);
   only an explicit `VH 2026.8.7` with `MIGCOUNT 777` downgrades it to Rollback A. No
   `HRSTATE` line (kubectl failed): re-run; never read it as clean. `FAILED-OR-PENDING`
   while the 30 min timeout is still running is not yet a verdict: re-read after it.
   Tested 2026-12-12 (zsh, same code): live pre-change HR -> `HRSTATE NOT-UPGRADED ...
   history=[('2026.8.7', 'deployed'), ('2026.8.5', 'superseded')]`, exit 1; synthetic
   controller-rollback status (`upgradeFailures 1`, `Remediated True RollbackSucceeded`,
   history `[2026.8.7 deployed, 2026.11.0 failed]`) -> `REMEDIATED`, exit 1; the same
   history with the failure counters already reset -> `REMEDIATED`, exit 1; history
   `[2026.11.0 failed, ...]` -> `FAILED-OR-PENDING`, exit 1; synthetic healthy
   `[2026.11.0 deployed, 2026.8.7 superseded]` -> `CLEAN`, exit 0; HR name misspelled ->
   no `HRSTATE` line, exit 1. The events line is secondary (events expire after about
   1 h; `HRSTATE` reads the persistent `status.history`): `kubectl events --for
   helmrelease/<name>` does resolve HR events (2026-12-12 on `ai/openclaw` it listed
   `UpgradeSucceeded ... HelmRelease/openclaw`), and for authentik it prints `No events
   found`, which the grep drops.
5. **Run the section 4 server gates G1-G5 BEFORE touching any outpost.**
6. **Push the 17 outposts, homepage first** (SOP section 2; never `o.save()`, never the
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
   private window). Only if both succeed, push the remaining 16:
   ```bash
   push() {
     kubectl set image -n kube-system "deploy/ak-outpost-$1-forward-auth" proxy=ghcr.io/goauthentik/proxy:2026.11.0 &&
     kubectl rollout status -n kube-system "deploy/ak-outpost-$1-forward-auth" --timeout=3m &&
     P=$(kubectl get endpoints -n kube-system "ak-outpost-$1-forward-auth" -o jsonpath='{.subsets[0].ports[*].port}' 2>/dev/null | tr ' ' '\n' | sort | tr '\n' ' ') &&
     echo "EP $1: [$P]" && [ "$P" = "9000 9443 " ]
   }
   for a in alertmanager arag-web camofox-browser esphome frigate gods-eye-view headlamp longhorn memory-machine ninth-banner-preview nocodb phpmyadmin prometheus solarfocus-scraper splitfairy-mail uptime-kuma; do
     echo "== $a"; push "$a" || { echo "STOP at $a"; break; }
   done
   ```
   16 literal words plus the homepage canary = 17. On any `STOP`, see section 5 "Outposts".
7. **MFA blueprint re-apply** (SOP "Email, recovery and MFA"), conditional: re-read
   `TOKCNT` with the pre-check 4 block and `OUT=/private/tmp/authentik-2026.11.0-step7.txt`
   (must print `PASS tags 8/8`). Only if it now reads `6`, re-apply
   `cberg/mfa-recovery-blueprint.yaml` once with the SOP "Fix" recipe, filtered to
   that path. (No `blueprints/system/` file changed upstream, so 10 is expected.)
8. **Close out:** delete the manual job (`kubectl delete job -n kube-system
   db-dump-authentik-pg-pre2611`; the dump FILE stays on the NAS and in the next
   off-site run), delete the silence, `runbooks/update-marker.sh clear authentik`.
   Close BOTH Renovate PRs, #673 (chart) and #670 (server image), each with a comment
   naming the step 3 sha (`gh pr close 673 -c "landed in <sha> with #670 (plan authentik-2026.11.0)"`,
   same for 670). Neither is merged: step 3 landed their union in one commit.

## 4. Verification

Each gate states what its failure prints.

- **G1: every pod on the new tag and Ready, init included.**
  ```bash
  kubectl get pods -n kube-system -l app.kubernetes.io/instance=authentik \
    -o custom-columns='NAME:.metadata.name,IMAGE:.spec.containers[0].image,INIT:.spec.initContainers[*].image,READY:.status.containerStatuses[0].ready' \
    | grep -v 'server:2026.11.0.*server:2026.11.0.*true'      # DIAGNOSTIC listing only
  kubectl get pods -n kube-system -l app.kubernetes.io/instance=authentik \
    -o custom-columns='IMAGE:.spec.containers[0].image,INIT:.spec.initContainers[*].image,READY:.status.containerStatuses[0].ready' \
    --no-headers | grep -c 'server:2026.11.0.*server:2026.11.0.*true'                                     # GATE: must print 6
  ```
  PASS: the gate prints `6` (3 server + 3 worker, main and `patch-session-settings`
  init both on `server:2026.11.0`, Ready) and the diagnostic listing shows only the
  header line. The count is the gate, because an absence alone passes on an empty or
  mis-selected pod list. FAIL: any number other than 6 (fewer = a pod on `:2026.8.7`,
  init skew or `false`; more = an old ReplicaSet still around); the listing names the
  offender. Known-bad reading: the same gate printed `0` on 2026-12-14, when all 6 pods
  ran 2026.8.7 (main + init); its `2026.8.7` twin printed `6` the same minute. INIT lists
  `busybox:1.38.0,ghcr.io/goauthentik/server:<tag>`, so the second `server:` match is the
  init pin.
- **G2: the migrations ran and the DB is stamped (CONTENTS).** Re-run the pre-check 4
  block with `OUT=/private/tmp/authentik-2026.11.0-post.txt` (never the default: that
  would overwrite the baseline and its `DUMPFILE=` line). It must print `PASS tags 8/8`.
  CONTENTS ASSERTION: `VH` reads `2026.11.0`, `MIGCOUNT` is strictly greater than
  the baseline 777 (about 86 new rows expected), and `BASEURL_SET True via=SystemSettings`.
  FAIL readings: `VH 2026.8.7` with an unchanged count = the new code never migrated
  (wrong image, or `skip_migrations`); `FAIL tags n/8` = a line raised (read the `.err`
  file; schema/code mismatch); `BASEURL_SET False` = the base URL did not survive the
  tenant -> SystemSettings move. Also: password login works (G5b) is the contents check
  for the password-device data migration.
- **G3: blueprints applied cleanly (CONTENTS).** Same output (`/private/tmp/authentik-2026.11.0-post.txt`),
  compared against the window-start baseline pre-check 4 wrote, NOT against literal
  counts (a blueprint or provider added between planning and the window must not
  false-fail this gate and route a correct upgrade to a DB restore). Same pattern as
  Rollback B step 6. ONE Bash call (zsh):
  ```bash
  B=/private/tmp/authentik-2026.11.0-baseline.txt; A=/private/tmp/authentik-2026.11.0-post.txt; K='^(BP|GT|TOKCNT|ROGROUP) '
  test "$(grep -cE "$K" "$B")" = 4 && test "$(grep -cE "$K" "$A")" = 4 &&
    grep -E "$K" "$B" | diff - <(grep -E "$K" "$A") && echo "PASS G3 baseline-diff" || echo "FAIL G3 baseline-diff"
  grep -c 'notok \[\]$' "$A"     # must print 1
  grep -c '<BARE>' "$A"          # must print 0
  ```
  PASS: `PASS G3 baseline-diff` with no diff hunk (same BP counts per directory, same
  `notok []`, `GT empty [] of <N>` unchanged, `TOKCNT` 10, `ROGROUP []`), then `1`, then
  `0`. The upstream blueprint file set is identical between the two tags (section 1),
  so no BP change is expected. FAIL readings: a diff hunk names the line that moved (a
  `notok` entry, a lost or extra blueprint, an OAuth2 provider with empty
  `grant_types`, a changed read-only group); `FAIL` with no hunk = one of the two files
  is missing or does not carry exactly 4 of those lines (fail-closed: with both files
  absent the bare diff would print nothing). Exception: a hunk on the `TOKCNT` line
  ONLY, reading `6`, is the step 7 case: run step 7, then re-run this gate with
  `A=/private/tmp/authentik-2026.11.0-step7.txt`. Dry-tested 2026-12-14 (zsh, BSD
  grep/diff) on today's live pre-check 4 output as `B` (with `T0=`/`DUMPFILE=` lines
  appended): a post file with only VH/MIGCOUNT/BASEURL changed -> `PASS`, `1`, `0`;
  the same post file with `'cberg': 26` substituted -> a `1c1` hunk (`<` the 27 line,
  `>` the 26 line) and `FAIL`; `GT empty ['x'] of 23` -> `2c2` hunk, `FAIL`; a
  `notok [('cberg/x.yaml', 'error')]` row -> hunk + `FAIL` and the notok grep prints `0`;
  a `<BARE>` key -> hunk + `FAIL` and the BARE grep prints `1`; post file missing ->
  `FAIL`; both files missing -> `FAIL` (the un-guarded diff printed nothing = false PASS
  in the same test, hence the count guard).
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
  kubectl get deploy -n kube-system -o jsonpath='{range .items[*]}{.spec.template.spec.containers[0].image}{"\n"}{end}' | grep -c 'goauthentik/proxy:2026.11.0'   # 17
  kubectl get svc -n kube-system -o name | grep -c ak-outpost                                                                          # 35
  kubectl get ingress -A -o json | jq '.items' | jq -r '"INGRESS \(length)"'                                                           # INGRESS 0
  POD=$(kubectl get pods -n kube-system -l app.kubernetes.io/component=server -o jsonpath='{.items[0].metadata.name}')
  kubectl exec -n kube-system "$POD" -c server -- ak shell -c "
  from authentik.outposts.models import Outpost, OutpostState
  for o in Outpost.objects.all(): print('OP', o.name, '|', o.service_connection, '|', o.config.kubernetes_disabled_components, sorted({str(s.version) for s in OutpostState.for_outpost(o)}))
  print('OPCOUNT', Outpost.objects.count())
  " 2>/dev/null | grep -e '^OP' | grep -v "\['ingress'\] \['2026.11.0'\]"
  ```
  This is the LIVE outpost list (CLAUDE.md "Audit outposts from the LIVE object list"),
  including the managed `authentik Embedded Outpost`. PASS: `17`, `35`, `INGRESS 0`, and the
  last command prints only `OPCOUNT 18`. FAIL readings: `16` or fewer = a push
  skipped; `34` or fewer = the portless-Service bug deleted a Service (SOP section 2);
  `INGRESS 1` or more = an outpost published its own Ingress (hostname hijack); NO
  `INGRESS` line = kubectl failed, re-run (the old `-o name | wc -l` printed `0` on a
  kubectl failure, measured 2026-12-12; this counter prints nothing, and on the non-empty
  kube-system Service list the same counter printed `INGRESS 50`, so it does count);
  any `OP` line = that outpost lost `['ingress']` (an upgrade-time default change on a
  code-created object) or is not connected on the new build; `OPCOUNT` other than 18 =
  the upgrade created or dropped an outpost; audit it before closing. Measured
  2026-12-14 on 2026.8.7: the filter `grep -v "['ingress'] ['2026.8.7']"` printed only
  `OPCOUNT 18` (all 18 rows on the `Local Kubernetes Cluster` connection, incl.
  `splitfairy-mail-forward-auth`), so the filter matches today's healthy state with the
  version swapped; known-bad the same minute: the as-written `2026.11.0` filter printed
  19 lines (18 `OP` lines + `OPCOUNT 18`). Also run `python3 runbooks/tests/test-outpost-ingress-suppression.py`
  (the sweep's s12 check) and confirm PASS.

  CONTROL: metric authentik_outpost_connection — Three readings, all required:
  - Q1 `count(count by (outpost_name)(authentik_outpost_connection{version="2026.11.0"} == 1))` = exactly **18**
    (17 forward-auth + embedded; 20 series because the embedded outpost reports once per each of 3 server pods).
    EMPTY is a FAIL. Measured 2026-12-14: 18 outposts / 20 series with the 2026.8.7 matcher, EMPTY with 2026.11.0.
  - Q2 `count(authentik_outpost_connection{version!="2026.11.0"}) or vector(0)` = **0** (stale old-version series
    disappear about 5 min after the last push).
  - Q3 `count(authentik_outpost_connection == 0) or vector(0)` = **0**.
  CONTROL: alertname AuthentikOutpostNotUpdated — Not firing 20 min after step 6.
  CONTROL: alertname AuthentikOutpostDisconnected — Not firing 20 min after step 6.
  CONTROL: alertname AuthentikOutpostMetricsAbsent — Not firing.

## 5. Rollback

Decide by WHERE it failed. Never `kubectl delete` an outpost Deployment and never
`o.save()` to "fix" one.

**helm-controller's own remediation is not a rollback path.** With `upgrade.remediation.retries: 3`
and the default strategy `rollback` (step 4), a failed or timed-out upgrade makes the
controller run `helm rollback` to chart 2026.8.7 by itself, possibly after migrations
ran, and then re-attempt the upgrade. A "rolled back" HelmRelease therefore proves
nothing about the DB: 2026.8.7 pods on a 2026.11-stamped DB crashloop on the version
guard. Any `HRSTATE REMEDIATED` / `FAILED-OR-PENDING` reading, or a rollback/remediation
event, routes to **B** unless the pre-check 4 block reads `VH 2026.8.7` and `MIGCOUNT 777`.
The B1 revert commit is what stops the controller's retries: once the desired chart is
2026.8.7 with `replicas: 0`, there is no 2026.11.0 upgrade left to re-attempt.

**A. Failed before any migration ran** (step 4 log shows "Major version skips",
"additional tenant schemas" or the base-URL refusal, AND the pre-check 4 block, run with
`OUT=/private/tmp/authentik-2026.11.0-hr.txt` against a still-running old pod, prints
`VH 2026.8.7` and `MIGCOUNT 777`): a plain revert is safe. If no pod answers the block,
it is NOT A: use B (B4's `authentik_restore` checks show the pre-upgrade state either way).
```bash
git revert --no-edit <step-3 sha>
git show --stat HEAD && git log -1 --format=%s     # 1 file, subject "Revert ..."
git push
```
Confirm with G1 grepping for `2026.8.7` (the GATE line with `server:2026.8.7.*server:2026.8.7.*true`
must print `6`; measured `6` on 2026-12-14 pre-change, and its `2026.11.0` twin printed `0`) and G5.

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
2. **Fetch and verify the pre-check 5 dump.** The Mac does not mount the backups share;
   the dump lives only on the CIFS PVC `kube-system/db-dumps` (StorageClass
   `cifs-db-dumps`, PV reclaim `Retain`, subdir `db-dumps`, verified 2026-12-12), at
   `/dumps/authentik-pg/authentik/<TS>.daily.dump` + `.sha256` (the `DUMPFILE=` line
   recorded in pre-check 5). A scratch pod mounts that PVC **read-only** next to the
   CronJob (`smb.csi.k8s.io` has `attachRequired=false`, verified 2026-12-12). STORAGE
   SAFETY: never delete, edit or re-create the `db-dumps` PVC or its PV; only the scratch
   POD is deleted below. One Bash call:
   ```bash
   S=/private/tmp/claude-501/authentik-2026.11.0-rollback; mkdir -p "$S" && chmod 700 "$S"
   F=$(sed -n 's|^DUMPFILE=/dumps/authentik-pg/authentik/||p' /private/tmp/authentik-2026.11.0-baseline.txt | tail -1)
   test -n "$F" || { echo "FAIL no DUMPFILE recorded"; exit 1; }
   kubectl apply -f - <<'EOF'
   apiVersion: v1
   kind: Pod
   metadata:
     name: ak-dump-fetch
     namespace: kube-system
     labels: {app: ak-dump-fetch, plan: authentik-2026.11.0}
   spec:
     restartPolicy: Never
     securityContext: {runAsUser: 1000, runAsGroup: 1000, runAsNonRoot: true, seccompProfile: {type: RuntimeDefault}}
     containers:
       - name: fetch
         image: postgres:19.0-bookworm
         command: ["sleep", "1800"]
         securityContext: {allowPrivilegeEscalation: false, capabilities: {drop: [ALL]}}
         resources: {requests: {cpu: 10m, memory: 32Mi}, limits: {memory: 256Mi}}
         volumeMounts:
           - {name: dumps, mountPath: /dumps, readOnly: true}
     volumes:
       - name: dumps
         persistentVolumeClaim: {claimName: db-dumps, readOnly: true}
   EOF
   kubectl wait -n kube-system --for=condition=Ready pod/ak-dump-fetch --timeout=3m
   kubectl exec -n kube-system ak-dump-fetch -- sh -c 'cd /dumps/authentik-pg/authentik && sha256sum -c "$1.sha256"' _ "$F"   # "<F>: OK", exit 0
   kubectl cp "kube-system/ak-dump-fetch:/dumps/authentik-pg/authentik/$F" "$S/pre2611.dump"
   kubectl cp "kube-system/ak-dump-fetch:/dumps/authentik-pg/authentik/$F.sha256" "$S/$F.sha256"
   cp "$S/pre2611.dump" "$S/$F" && (cd "$S" && shasum -a 256 -c "$F.sha256") && rm -f "$S/$F"      # local copy intact
   PGPOD=$(kubectl get pods -n kube-system -l app=authentik-pg -o jsonpath='{.items[0].metadata.name}')
   kubectl cp "$S/pre2611.dump" "kube-system/$PGPOD:/tmp/pre2611.dump" -c postgresql
   kubectl exec -n kube-system "$PGPOD" -c postgresql -- sha256sum /tmp/pre2611.dump; cut -d' ' -f1 "$S/$F.sha256"   # the two hashes must be equal
   kubectl delete pod -n kube-system ak-dump-fetch --wait=false                               # the scratch POD only
   ```
   PASS: `sha256sum -c` prints `<F>: OK`, the local `shasum -c` prints `OK`, and the two
   printed hashes are identical. FAIL: `FAILED` / `did NOT match` (a corrupted or
   truncated copy; `kubectl cp` can truncate silently), or `kubectl wait` timing out
   (the PVC did not mount; a Pending pod). Dry-tests 2026-12-12: the pod manifest passes
   `kubectl apply --dry-run=server`; `shasum -a 256 -c` on a sidecar whose file was
   altered by one byte prints `FAILED` and exits 1. On FAIL, go to step 7 (Longhorn
   restore), do not restore an unverified dump. More than about 6 days after pre-check 5
   the NAS file may already be pruned (`KEEP_DAILY=7`, pre-check 5 "Lifetime"): use the
   aside copy in `$S` if one was taken, verified with the same `shasum -a 256 -c`.
3. Take a forensic dump of the migrated DB first (it holds secrets: purge after):
   ```bash
   S=/private/tmp/claude-501/authentik-2026.11.0-rollback; mkdir -p "$S" && chmod 700 "$S"
   kubectl exec -n kube-system deploy/authentik-pg -c postgresql -- pg_dump -U authentik -Fc authentik > "$S/authentik-2611-failed-$(date -u +%Y%m%dT%H%M%SZ).dump"
   ls -l "$S"/authentik-2611-failed-*.dump    # non-zero size
   ```
   Purge the whole `$S` directory (`rm -rf /private/tmp/claude-501/authentik-2026.11.0-rollback`)
   when `authentik_failed_2611` is dropped in step 6.
4. Restore into a fresh database and swap, so the failed one survives until the swap
   is proven. The dump is already at `/tmp/pre2611.dump` in the authentik-pg pod (step 2), then:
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
6. Confirm: G1 on `2026.8.7` (GATE line grepping `server:2026.8.7.*server:2026.8.7.*true`
   prints `6`; anything else, incl. `0` while replicas are still 0, is not yet restored), then the pre-check 4 block with
   `OUT=/private/tmp/authentik-2026.11.0-after-rollback.txt` (`PASS tags 8/8`) and
   `grep -vE '^(T0|DUMPFILE)=' /private/tmp/authentik-2026.11.0-baseline.txt | diff - /private/tmp/authentik-2026.11.0-after-rollback.txt`
   printing nothing (`VH 2026.8.7`, `MIGCOUNT 777`, same BP/GT/TOKCNT/ROGROUP,
   `BASEURL_SET True via=Tenant`), G5 logins. Users who logged in
   or changed a password during the failed window lose that change (data loss window
   = T1 to the swap; announce it). Drop `authentik_failed_2611` only after a clean day.
7. Last resort if the logical restore fails: restore the Longhorn backup proven in
   pre-check 6 per `docs/sops/backup.md` / `docs/sops/longhorn.md`.

**Outposts (any step 6 failure):** for each outpost already pushed,
`kubectl set image -n kube-system deploy/ak-outpost-<app>-forward-auth proxy=ghcr.io/goauthentik/proxy:2026.8.7`.
If a Service vanished (`34` or fewer in G6), recreate it by copying an intact sibling's spec:
`selector` = the Deployment's `spec.selector.matchLabels`, ports 9000 (http) and 9443
(https), numeric `targetPort` (SOP section 2). After a server rollback (B), push every
outpost back to 2026.8.7 so versions agree.

Afterwards: delete the silence, `runbooks/update-marker.sh clear authentik`, leave
Renovate PRs open (held by the deny rule) and file a finding with the failure.

## 6. Interference notes

- **Attended, operator-present slot only, sun-attended ONLY**: a real-browser login gate,
  a manual 17-outpost push (all 17 forward-auth-protected apps, 15 SecurityPolicies), and
  a rollback that is a live DB restore. Not `nightly`, never SD-10. No reboot. 82 min,
  which exceeds the sat-attended schedulable budget (90 - 20 Step-0 reserve = 70,
  `runbooks/maintenance-windows.yaml`), so the plan fits sun-attended only (180).
- **etcd must be calm** (pre-check 0b, hard gate): on 2026-12-12 the lease-5xx count
  was 1227.7 over 6h and `EtcdLeaseRenewalErrorsHigh` was firing, so the plan would
  defer. The scheduler may slot it; the window agent runs it only on two PASS lines.
- **PG19 soak satisfied** (pre-check 2): authentik-pg's PG19 cutover (2026-12-01) has
  soaked 11 days with 0 restarts (2026-12-12); the earliest-date rule (2026-12-08) is
  met. Re-check at window start.
- **flux-oci-chart-sources** (vetted, `sun-attended:2026-12-20`, STAGE 3 ONLY: intel x3,
  node-feature-discovery, paperless-ngx, falco; no authentik): its stage 5 rewrites
  this HelmRelease's chart source and rolls authentik, and stage 5 is unscheduled.
  Declared. Do not share a window; if stage 5 lands first, step 2's sed still matches
  `version:` only if that plan kept a `version:` line, so re-read the file and re-dry-test the sed.
- **helm-drift-detection** (vetted, `sat-attended:2026-12-19`) and
  **flux-reconciler-impersonation** (blocked): change how helm-controller applies this HR.
  Declared. If this plan runs after 12-19, the HR carries `spec.driftDetection`; re-read
  the file before the step 2 sed (the sed touches only the three pin lines).
- **longhorn-priority-class-critical** (vetted, exclusive, `sun-attended:2026-12-27`):
  Longhorn control-plane change; declared, never the same window.
- **Postgres digest PRs #697 / #699** (`cac45fb` -> `5ff0267`, open, no plan): #697 moves
  the `dump` client image of `cronjob/db-dump-authentik-pg`, the backup_gate instrument;
  #699 moves the authentik probe/cleanup CronJobs. Do not merge either in the same window
  as this plan's backup_gate (pre-check 3 checks it). The retired `postgres-fleet-18.7-bookworm`
  (superseded) and `postgres-fleet-19.0` (executed) are no longer declared.
- **Envoy data plane** (`envoy-proxy-config-distroless-v1.40.x`, blocked), **coredns-1.50.5**
  (draft), **cilium-1.20.5** (draft), **talos-linux-1.14.6** (blocked), **longhorn-1.13.0**
  (draft), **etcd-timeouts-5000-500** (blocked): each would make a login failure or a
  migration stall unattributable. Declared.
- **mealie-3.32.0** (draft, re-planned in place to v3.33.0 on 2026-12-14, window null):
  its 4.5 gate is an Authentik OIDC login; never the same window. Declared (it lists
  this plan back).
- **nocodb-2026.10.1** (draft): its login verification rides
  `ak-outpost-nocodb-forward-auth`, which step 6 re-images. Declared.
- **envoy-gateway-1.10.1** (draft, exclusive; lists this plan): restarts the Envoy data
  plane that carries every extAuth call and the authentik-server route, so a G5 failure
  would be unattributable. Declared; never the same window.
- **pgadmin-9.20.0** (draft; lists this plan): its 4.5 login gate is an OAuth2 round-trip
  through Authentik. Declared.
- **grafana-14.9.0** (draft): restarts Grafana, which is G5b's OIDC login target, and its
  own gate checks the Authentik OAuth button. Declared (it does not list this plan yet).
- **flux-fleet-0.65.0** (draft): rolls flux-operator, which re-applies the FluxInstance
  that owns helm-controller. That plan's 4.4 gate asserts the six controllers do NOT
  restart (so "restarts helm-controller" is its failure case, not its design), but step 4
  here reads helm-controller's upgrade/remediation behaviour and Rollback B relies on it.
  Declared (it does not list this plan yet).
- **superset-0.23.1** (draft, window null): its G4 ends in a browser login "via
  Authentik at the Superset hostname", so in the same window a failed login could be
  either plan. Declared (it does not list this plan yet).
- **frigate-reolink-go2rtc-flv** (vetted, window null): its live-view UI check rides
  `ak-outpost-frigate-forward-auth`, which step 6 re-images. Declared. Its own section 4
  still names the retired `authentik-2026.8.5` plan for that interference; it does not
  list this plan yet.
- **The new 17th outpost** (`splitfairy-mail-forward-auth`, created 2026-12-13): any
  further managed outpost created before the window changes the 17 / 35 / 18 counts; the
  premises catch it and pre-check 1 re-derives the step 6 list.
- **Prometheus is the instrument** (0b, G4, G6): `kube-prometheus-stack-94.7.1` (draft,
  exclusive, PR #678) is declared, and ANY same-night kube-prometheus-stack bump is
  forbidden, including the open major PR #735 that has no plan. The retired
  `kube-prometheus-stack-93.3.0` is no longer declared.
- **Related authentik plans**: `authentik-web-max-requests` (executed 2026-10-31,
  soak passed, `AUTHENTIK_WEB__MAX_REQUESTS` env stays and is unaffected by 2026.11)
  and `authentik-pg18-lockstep` (executed 2026-09-08) impose no ordering now and are
  due for retirement, so they are deliberately not referenced (a ref would turn into
  DEAD-REF when they are deleted). `authentik-pg17-decommission` is done.
- **Not adopted here (follow-ups, not this plan):** the `-distroless` server image
  (would break the `sh`-based init container), and the removed multi-tenancy
  settings (we never set them).
