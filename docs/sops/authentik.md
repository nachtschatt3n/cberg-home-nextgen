# SOP: Authentik Identity Provider

> Standard Operating Procedures for Authentik authentication and authorization management.
> Reference: `docs/security.md` for security overview, Authentik blueprint pattern details.
> Description: Managing Authentik forward-auth, OIDC and SAML integrations through GitOps blueprints.
> Version: `2026.12.24`
> Last Updated: `2026-12-24`
> Owner: `Platform`

---

## Description

This SOP defines the required blueprint-driven workflow for Authentik integrations, including
provider/application/outpost wiring, HTTPRoute integration, and post-deploy validation.

---

## Overview

Authentik provides unified SSO and forward-auth proxy for all cluster services.

| Setting | Value |
|---------|-------|
| Namespace | `kube-system` |
| Deployment | `kubernetes/apps/kube-system/authentik/` |
| Blueprint source | `kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml` (SOPS-encrypted) |
| Config approach | Blueprints only — never use UI |
| Auth flow | Forward auth proxy via per-app outposts |
| Core database | Standalone `authentik-pg` Deployment — Docker Official `postgres:18.6-bookworm`, `longhorn-static` volume `authentik-pg-data` (20Gi) |

### Two databases answered to `-U authentik -d authentik` (history, retired 2026-09-24)

**Only one authentik database exists now: `deployment/authentik-pg`.** From the
2026-08-20 cutover (`05843b7f`) until 2026-09-24 the bundled 17.11 StatefulSet
`authentik-postgresql` kept running beside it as the rollback, accepting the
*same* user, database name and password. That produced one false alarm: on
2026-09-11 the audit log was reported dead since 2026-08-19, because
`authentik_events_event` was read on the frozen rollback (hard stop 2026-08-19
22:26 UTC) instead of the live DB.

Plan `authentik-pg17-decommission` retired it on 2026-09-24
(`postgresql.enabled: false`, PVC `data-authentik-postgresql-0` deleted). The
PV and Longhorn volume `data-authentik-postgresql-0` were deleted 2026-09-26
(plan `authentik-pg17-volume-retire`); its Longhorn backups are kept as the
pre-cutover recovery floor — restore via `runbooks/backup-restore-proof.py
--keep` (flags in that plan's §3.1). They hold a frozen 2026-08-19 snapshot,
not current data. **Never restore those backups to recover authentik.** The current data lives on `authentik-pg-data`.

Still name the host explicitly in every query:

```bash
kubectl -n kube-system exec deploy/authentik-pg -- \
  psql -U authentik -d authentik -c \
  'select count(*), min(created), max(created) from authentik_events_event;'
```

**Do not rely on this note alone** — it is the third place the live host is
documented, and the false alarm happened anyway. The structural guard is
`CronJob/authentik-db-probe` (`app/cronjob-db-probe.yaml`), which publishes
`authentik_audit_newest_event_timestamp_seconds` from the live DB hourly via
Pushgateway, with `AuthentikAuditLogStale` /
`AuthentikAuditFreshnessProbeMissing` in
`kubernetes/apps/monitoring/kube-prometheus-stack/app/authentik-alerts.yaml`.
Check the metric before believing any claim about audit-log freshness: it names
its source in the manifest, a human query does not.

**Related gap, deliberately NOT closed here.** A separate control that depends
on this same event path is tracked as `security_ref:` **F-8197a63f** — the audit
trail is a prerequisite for it, not an alternative, which is why the two are
sequenced. Detail is withheld from this public repo on purpose; read the finding
record, and see `docs/sops/vulnerability-disclosure.md` for the boundary.

### Database: `max_connections` parity is mandatory

The standalone `authentik-pg` Deployment passes `-c max_connections=500`, which
**must match what the bundled Bitnami DB was configured with**. Authentik runs
3 server + 3 worker replicas, each holding a pool; together they open far more
than PostgreSQL's default of 100. A parity miss does NOT fail at cutover — the
new DB accepts the first connections fine — it surfaces later as intermittent
login failures and worker errors once the pools fill under load, which is a much
harder signal to trace back to the migration. Verify before and after any change
to the DB manifest:

```bash
kubectl -n kube-system exec deploy/authentik-pg -- \
  psql -U authentik -c 'SHOW max_connections;'
```

The general procedure for this class of migration (bundled subchart datastore →
standalone manifests) is in
[`docs/sops/bundled-datastore-exit.md`](bundled-datastore-exit.md).

**CRITICAL:** All Authentik configuration MUST be done via blueprints, never the UI.
Blueprints are version-controlled, GitOps-compatible, and reproducible.
Workflow: decrypt ConfigMap -> edit blueprint entry -> re-encrypt -> commit -> push.

---

## Blueprints

Auth configuration source-of-truth:
- `kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml`

App-level blueprint source files (optional — some apps keep a local copy):
- `kubernetes/apps/{namespace}/{app}/app/authentik-blueprint.yaml` (if present)

The central ConfigMap is the source of truth. A per-app file is optional documentation.
All Authentik changes must be declarative and committed to Git (no UI-only configuration).

### Blueprint directory layout and upstream re-apply semantics

**Layout (since F-6d6decf1, 2026-09-23).** `AUTHENTIK_BLUEPRINTS_DIR` is unset,
so `blueprints_dir` is the image default `/blueprints` (`authentik/lib/default.yml`).
On `ghcr.io/goauthentik/server:2026.8.2` that directory ships **45** YAML files
plus `schema.json`. Our ConfigMap `authentik-blueprints` is mounted **read-only
as a subdirectory** of it, on server and worker (`helmrelease.yaml`,
`server.volumes` / `worker.volumes` → `blueprints-cberg`):

```
/blueprints/
  cberg/        <- OUR ConfigMap (one file per data key)   -> BlueprintInstance.path = cberg/<key>.yaml
  default/      <- upstream default flows, brand, events, RBAC roles (19)   instantiated
  system/       <- upstream managed property mappings, bootstrap (11)       instantiated
  migrations/   <- upstream one-off cleanups (1)                            instantiated
  example/      <- upstream examples (12)                                   NEVER instantiated
  testing/      <- upstream conformance fixtures (1)                        NEVER instantiated
  schema.json
```

Until 2026-09-23 an init container copied the ConfigMap into an emptyDir that
was mounted **over** `/blueprints`. That hid every upstream file: `BlueprintInstance`
held only our rows, every upstream-managed object was frozen at whatever the
database held, and the server-side bootstrap path
(`authentik/core/setup/signals.py` reads `system/bootstrap.yaml` from
`blueprints_dir`) could not find its file. A rolled-back dry run on 2026-09-23
measured the drift that freeze had accumulated by 2026.8.2: the `default-request`
flow, the `authentik Agent-Users` group + role, the `scope-dcr` and
`scope-bound_key` managed scope mappings, the `default-notify-configuration-warning`
rule, the `default-authentication-flow-authenticator-validate-stage` policy (and
its binding on the order-30 MFA binding) and the OOBE `base_url` prompt all
existed upstream and not here.

**Why this layout is safe — verified on the pinned image, not from memory**
(`authentik/blueprints/v1/tasks.py`, `v1/importer.py`, `models.py`):

- `blueprints_find()` walks `blueprints_dir` **recursively** (`Path.rglob("**/*.yaml")`)
  and skips any path with a dot-prefixed component. That is exactly why a plain
  ConfigMap mount works: kubelet's `..data` symlink and `..<timestamp>` directory
  are ignored and each key is found **once**, as `cberg/<key>.yaml` (measured in
  a throwaway pod on the image's Python 3.14: 66 files = 21 ours + 45 upstream,
  no duplicates). Do not name a data key with a leading dot — it would be invisible.
- `check_blueprint_v1_file()` matches a `BlueprintInstance` by exact `path`. A file
  whose `metadata.labels` carries `blueprints.goauthentik.io/instantiate: "false"`
  is skipped **before** any row is created — that is how `example/` and `testing/`
  are excluded, with nothing to configure on our side. Otherwise a missing row is
  created (`name` = `metadata.name` if set, else the path) and `apply_blueprint`
  is dispatched **only when the file's sha512 differs from `last_applied_hash`**.
  Unchanged files are *not* re-applied on a pod restart; an image bump changes
  the upstream bytes, so upstream re-applies exactly then — and only upstream,
  because our bytes did not change.
- `blueprints_discovery` runs at worker startup and hourly; a watchdog observer
  on the worker also dispatches it whenever a file is created (a ConfigMap update
  creates files), and Reloader rolls the pods on ConfigMap change anyway.
- `clear_failed_blueprints` (startup + hourly) **deletes** any non-OCI row whose
  file can no longer be read. Deleting a row never touches the objects it created
  (`managed_models` is a plain array; no FK, no delete signal).
- Each file is one `apply_blueprint` task and one DB transaction; entries inside
  a file apply top-to-bottom. **There is no ordering between files** other than
  an explicit `authentik_blueprints.metaapplyblueprint` entry (upstream uses it
  with `required: false` to pull a flow in before the brand). Design nothing that
  depends on "our file runs after theirs".
- What a re-apply does to an **existing** object: the entry is matched by its
  `identifiers`; with `state: present` (the default) the serializer is initialised
  with `instance=<existing>, partial=True`, so **only the fields the entry declares
  are written**. Undeclared fields and undeclared related objects are left alone —
  there is no pruning. `state: created` never touches an existing object;
  `state: absent` deletes the match.

**Interaction with our blueprints** — measured 2026-09-23 by applying all 31
instantiable upstream files against the live DB inside a transaction that was
then rolled back (`Importer.validate()` + `apply()` under an outer `atomic()`):

| Object | Upstream side | Our side | Who wins, and why it does not matter |
|---|---|---|---|
| `authentik Embedded Outpost` | **No blueprint declares any outpost** (grep of all 45 files: zero `authentik_outposts.*` entries). It is created by code — `outposts/apps.py` `update_or_create(defaults={type, name}, managed=…)`; `config` is not in `defaults`. | `embedded-outpost-blueprint.yaml` sets `kubernetes_disabled_components: [ingress]` | Ours. Nothing upstream can reset `config`; the hijacking Ingress cannot come back through a re-apply. Still re-check after every upgrade (audit below) — code, not files, owns this object. |
| `default-authentication-flow` (`6b45105d-…`) | `default/flow-default-authentication-flow.yaml`: the flow by `slug` (attrs `designation`, `name`, `title`, `authentication`) and bindings **10/20/30/100** by `(target, stage, order)` | `login-reputation-blueprint.yaml`: a **new** order-**15** deny binding targeting the flow by pk, plus its policy binding | Both. Different identifier tuples; upstream never declares order 15 and never prunes. Dry-run delta on bindings: **none**. Live flow attrs equal upstream's, so the flow row is a no-op. |
| `default-authentication-login` (user-login stage) | `default/flow-default-authentication-flow.yaml`: identifiers `name` only, **no attrs** | `session-lifetime-blueprint.yaml`: `session_duration: days=365` | Ours. Upstream declares no attrs, so a re-apply cannot reset it. Re-check after every image bump: `grep -A6 userloginstage /blueprints/default/flow-default-authentication-flow.yaml`. If upstream ever declares `session_duration`, sessions silently fall back to browser-close. |
| Default brand `authentik-default` | `state: created` behind `!Condition [NOR, default brand exists]` | `mfa-recovery-blueprint.yaml`: `flow_recovery: cberg-recovery` (2026-09-26) | Ours. Upstream is skipped entirely here, so it never touches `flow_recovery`. |
| MFA/recovery fields on upstream stages (added 2026-09-26, **by source reading, not dry-run measured** like the rows above) | `default-authentication-identification`: `user_fields` only; `default-authentication-mfa-validation`: no attrs; WebAuthn setup: `configure_flow`, `friendly_name`; static setup: `configure_flow`, `friendly_name`, **`token_count: 6`** | `mfa-recovery-blueprint.yaml`: identification `recovery_flow`, `webauthn_stage` (+ identical `user_fields`); validation `device_classes`, `not_configured_action`, `webauthn_user_verification`; WebAuthn `user_verification`, `resident_key_requirement`; static `token_count: 10` | Ours, **except `token_count`**: upstream re-declares it, so an image bump resets it to 6 until our file is re-applied (see "Email, recovery and MFA"). |
| Managed scope / property mappings (38 ids under `system/`) | re-asserted, `state: present` | referenced read-only via `!Find` | Upstream — by design. We only read them; the re-apply is how e.g. the `profile` scope's `groups` claim stays current. |
| Groups, users, providers, applications | `authentik Admins` (`created`), RBAC groups, `akadmin` (`created`) | our own names only | No shared identifier for any model (checked model by model). |
| Deletions | `flow-oobe.yaml` `state: absent` → the retired `default-oobe-flow-set-authentication` policy and its binding on the **OOBE** flow; `migrations/` → already gone | — | The only deletions a re-apply performs. None of ours. |

**The rule that follows.** To change how an upstream-managed object behaves,
**add** objects upstream does not declare — a binding, a policy, a stage — as
the order-15 deny binding does. Never re-declare a field that an upstream entry
also declares and expect ours to stick: on the next image bump only the upstream
file's hash changes, so only it re-applies, and it overwrites that field with no
signal. If a field genuinely must diverge from upstream, it needs its own entry
in our blueprint *and* a deliberate re-apply of our file after every upgrade —
prefer not to.

**Changing the layout or the ConfigMap mount path moves every row.** A
`BlueprintInstance` keys on `path`, so after such a change the old rows point at
files that no longer exist and `clear_failed_blueprints` deletes them on the
first worker boot, while discovery creates fresh rows under the new path. Four of
our files carry `metadata.name` (`authentik-embedded-outpost`,
`login-reputation-throttle`, `session-lifetime`, `cberg-mfa-recovery`) and
`BlueprintInstance.name` is unique: if discovery
runs before cleanup on that first boot, the insert for those four raises an
`IntegrityError`, the discovery task fails and is retried
(`worker.task_max_retries: 5`, exponential backoff) — it converges once cleanup
has run, normally within a minute. Deterministic path, **after** the new pods are
Running:

```bash
POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
  -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
stale = BlueprintInstance.objects.exclude(path='').exclude(path__contains='/')
print('stale bare-path rows:', list(stale.values_list('path', flat=True)))
stale.delete()
from authentik.blueprints.v1.tasks import blueprints_discovery
blueprints_discovery.send()
" 2>/dev/null | grep -v '^{'
```

**Verification after the rollout (and after every image bump):**

```bash
# 1. Every row successful; ours under cberg/, upstream under default/ system/ migrations/;
#    no bare-filename rows; example/ and testing/ absent.
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
from collections import Counter
qs = BlueprintInstance.objects.order_by('path')
print(Counter(b.path.split('/')[0] if '/' in b.path else '<BARE>' for b in qs))
print('not successful:', [(b.path, b.status) for b in qs if b.status != 'successful'])
for b in qs: print(f'{b.status:<11} {b.last_applied:%Y-%m-%d %H:%M}  {b.path}')
" 2>/dev/null | grep -v '^{'
# expected on 2026.8.3: cberg 24, default 19, system 11, migrations 1 -> 55 rows, none <BARE>, none failed
# (cberg = number of data keys in authentik-blueprints; +1 per new app blueprint)

# 2. Embedded outpost (and every other) still suppresses the Ingress; zero Ingress objects
#    -> run the outpost audit from "The rule covers MANAGED/SYSTEM outposts too" above
kubectl get ingress -A            # expect: No resources found

# 3. Login flow shape intact: orders [10, 15, 20, 30, 100], order 15 = login-reputation-deny
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.flows.models import FlowStageBinding
print([(b.order, b.stage.name) for b in FlowStageBinding.objects.filter(
    target='6b45105d-e374-4d34-809d-64f69bc95e72').order_by('order')])
" 2>/dev/null | grep -v '^{'

# 4. A real browser login still works (an unauthenticated curl cannot prove this — see grant_types).
```

### A blueprint change can leave its row stuck in `error` (concurrent-apply deadlock)

**Symptom.** Right after a commit that adds or edits a key in
`authentik-blueprints`, one `BlueprintInstance` shows `status=error` while every
object it declares exists and works. It never clears by itself. First seen
2026-09-25 on `cberg/gods-eye-view-blueprint.yaml` (`fda69f17`).

**Mechanism — the same blueprint is applied several times at once.** One
ConfigMap change fans out into parallel `apply_blueprint` runs:

1. every running worker's file watcher sees the kubelet swap the mounted
   ConfigMap and enqueues an apply (`on_modified` / `on_created` in
   `authentik/blueprints/v1/tasks.py`);
2. Reloader (`configmap.reloader.stakater.com/reload: authentik-blueprints`)
   rolls server **and** worker, and each new worker runs `blueprints_discovery`
   on boot, which enqueues an apply for every file whose hash changed.

With 3 workers that was **5 applies of one blueprint within 3 seconds**. Every
apply of a proxy/forward-auth blueprint rebuilds the provider's RBAC rows
(`guardian_roleobjectpermission`) and sends an outpost update, so parallel
applies of the same provider **deadlock in Postgres** (`deadlock detected`,
also visible on `outpost_send_update` in the worker logs).

**Why it sticks.** `apply_blueprint` sets `status=error` on any
`DatabaseError`, but an earlier parallel run already succeeded and stored
`last_applied_hash`. Discovery (worker boot + hourly) only re-applies when the
file hash differs from `last_applied_hash` (`check_blueprint_v1_file`), so it
never retries. The objects are correct; only the status is wrong — but a
non-successful row fails the verification in "Blueprint directory layout" and
hides the next real failure.

**Fix — one single, targeted re-apply, AFTER the rollout has settled** (all
server/worker pods Ready). Idempotent. Do **not** "fix" it with another
ConfigMap edit: that re-runs the same fan-out and can deadlock again.

```bash
POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
  -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
from authentik.blueprints.v1.tasks import apply_blueprint
for b in BlueprintInstance.objects.exclude(status='successful'):
    print('re-applying', b.path)
    apply_blueprint.send_with_options(args=(b.pk,), rel_obj=b)
" 2>/dev/null | grep -v '^{'
# (UI equivalent: Customization -> Blueprints -> <row> -> Apply)
```

Then re-run the verification query above: `not successful: []`.

**Before you blame the race, prove it.** Read the failed run's own log — if it
is not a deadlock, the blueprint is genuinely broken and a re-apply will fail
the same way:

```bash
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.tasks.models import Task
t = Task.objects.filter(actor_name__endswith='apply_blueprint',
                        aggregated_status='error').order_by('-mtime').first()
print(t.mtime, t.rel_obj)
for l in t.tasklogs.all().order_by('timestamp'): print('  ', l.event)
" 2>/dev/null | grep -v '^{'
# race: '... deadlock detected'. Anything else (EntryInvalidError, !Find
# returned nothing, ...) is a real blueprint bug -> fix the blueprint.
```

**Prevention.** Validate a changed blueprint before committing — it runs
inside a rolled-back transaction and writes nothing — and after every blueprint
commit run the verification query once the pods are Ready:

```bash
B64=$(sops -d kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml \
  | python3 -c "import sys,yaml,base64; print(base64.b64encode(yaml.safe_load(sys.stdin)['data']['<key>.yaml'].encode()).decode())")
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
import base64
from authentik.blueprints.v1.importer import Importer
print('VALID', Importer.from_string(base64.b64decode('$B64').decode()).validate()[0])
" 2>/dev/null | grep VALID
```

### Session lifetime (persistent SSO)

Operator requirement (2026-09-26): one login holds about a year, across
browser and PWA restarts. Three settings make that true, all in blueprints:

| Setting | Where | Value | Effect |
|---|---|---|---|
| user-login stage `session_duration` | `session-lifetime-blueprint.yaml` (`default-authentication-login`) | `days=365` | `authentik_session` cookie gets `Expires` ~1 year out |
| proxy provider `access_token_validity` | each app blueprint | `days=365` | outpost session cookie Max-Age |
| OIDC provider `refresh_token_validity` | each app blueprint | `days=365` | only used if the client requests `offline_access` (none do today) |

- `session_duration: seconds=0` makes the stage call `session.set_expiry(0)`:
  a **browser-session cookie**. That per-session call overrides the
  `SESSION_EXPIRE_AT_BROWSER_CLOSE=False` settings.py patch, so the patch
  alone never made sessions persistent. `AUTHENTIK_SESSIONS__UNAUTHENTICATED_AGE`
  covers only pre-login sessions.
- **Apps keep their own session cookie.** A persistent authentik session only
  makes the silent re-auth work; if the app's own cookie is a session cookie,
  closing the browser still logs out of the app. Mealie needs
  `OIDC_REMEMBER_ME: "true"` and `TOKEN_TIME: "8760"` (hours).
- Network/GeoIP session binding stays `no_binding` (phones change IP between
  mobile and Wi-Fi).
- Verify: after a fresh login, the `authentik_session` cookie in the browser's
  dev tools shows an Expires date ~1 year out, not "Session". Existing sessions
  keep their old browser-session cookie until the next login.
- Rollback: revert the commit, or set `session_duration: seconds=0`.

### Server worker recycle: `AUTHENTIK_WEB__MAX_REQUESTS` (2026-10-31)

The server Deployment sets `AUTHENTIK_WEB__MAX_REQUESTS=10000` and
`AUTHENTIK_WEB__MAX_REQUESTS_JITTER=1000` (commit `67952fdd`, plan
`authentik-web-max-requests`). Upstream's default of 1000 (+0-50) recycled each
gunicorn worker about hourly on the busy replica; every recycle closes the outpost
websockets and each outpost then waits a fixed 300 s to reconnect, which showed up
as short forward-auth gaps. 10000 (+0-1000) is roughly 10 h. It applies to the
**server only** (the worker Deployment runs celery). If forward-auth gaps return,
check the worker restart cadence in the server logs before touching this value;
lowering it brings the hourly gaps back.

### Email, recovery and MFA (phase 1 + phase 2, 2026-09-26)

Operator project: MFA for the two human accounts (operator + Andrea; no kids,
no guests). **Phase 1 = everything available, nothing enforced.** **Phase 2
(done 2026-09-26, below) makes MFA required everywhere**, internal apps
included, no network/IP exemption.

**Email transport.** authentik sends through the operator's existing GMX
account — the IMAP account paperless-ngx fetches from (it lives in the
paperless DB, `paperless_mail.MailAccount`, not in a paperless SOPS secret;
paperless's own *outgoing* SMTP is a different, Gmail account). Creds were
copied into `authentik-secret` (SOPS) as `SECRET_AUTHENTIK_EMAIL_{USERNAME,PASSWORD,FROM}`;
`helmrelease.yaml` sets `AUTHENTIK_EMAIL__HOST=mail.gmx.net`, `PORT=587`,
`USE_TLS=true` (STARTTLS), `USE_SSL=false` and maps the three secret keys, on
server **and** worker (the worker sends the mail). These `env` entries override
the chart's `envFrom: secret/authentik` defaults (`USE_TLS=false`). GMX rejects
a foreign sender, so `FROM` must be that GMX address. If the GMX password is
rotated in paperless, rotate `SECRET_AUTHENTIK_EMAIL_PASSWORD` too.

```bash
# test mail = `ak test_email <to>` (authentik/stages/email/management/commands/
# test_email.py); here the recipient is read from the user object, not typed
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from django.core.management import call_command
from authentik.core.models import User
call_command('test_email', User.objects.get(username='mu_adm').email)" 2>/dev/null | tail -1
# proof: an Event action=email_sent (or a task error with the SMTP reply)
```

**Blueprint `cberg/mfa-recovery-blueprint.yaml`** (`metadata.name: cberg-mfa-recovery`):

| Object | Setting | Why |
|---|---|---|
| Flow `cberg-recovery` (designation `recovery`) | identification (10) → `login-reputation-deny` (15, same IP-reputation policy as login) → email link (20, `token_expiry: minutes=30`) → **second factor (25, `cberg-recovery-mfa-validation`)** → new-password prompt (30, `cberg-recovery-password-policy`: ≥12 chars, zxcvbn ≥3, HIBP) → user write (40, `never_create`) → login (100, 365 d) | self-service reset; unblocks accounts that never had a password |
| Recovery identification | `pretend_user_exists: true`, `show_matched_user: false` | no user enumeration: an unknown identifier gets the same "check your email" page and **no** mail (`stages/email/stage.py` skips a pending user without pk in a recovery flow) |
| `cberg-recovery-mfa-validation` (recovery order 25, added 2026-09-26, security finding W2) | `device_classes: [webauthn, totp, static]` (**no `email`**), `not_configured_action: skip`, `webauthn_user_verification: required` | without it, mailbox access alone resets the password of an MFA-enrolled account. `email` is excluded because an email code lands in the same inbox as the recovery link, so it is not an independent factor. `skip` keeps recovery working for a user with no device. Consequence: a user whose ONLY device is email-OTP gets no second-factor check on recovery. Enrol a passkey/TOTP/static codes. |
| Recovery email stage | `recovery_max_attempts: 3`, `recovery_cache_timeout: minutes=30`, `activate_user_on_success: false` | per-user throttle; a reset link never re-enables a disabled account |
| `default-authentication-identification` | `recovery_flow: cberg-recovery`, `webauthn_stage: default-authentication-mfa-validation` | `recovery_flow` on **this stage** is what renders "Forgot password?" (the brand field alone does not); `webauthn_stage` = passkey autofill on the login page |
| Brand `authentik-default` | `flow_recovery: cberg-recovery` | admin "Send recovery link" / `ak` recovery emails |
| `default-authentication-mfa-validation` (order 30) | `device_classes: [webauthn, totp, static, email]`, **`not_configured_action: configure`** (phase 2; was `skip`), `configuration_stages: [default-authenticator-webauthn-setup, default-authenticator-totp-setup]`, `webauthn_user_verification: required` | every password login needs a second factor; a user with **no** device is walked through passkey-or-TOTP enrolment at that login, never denied. Upstream declares none of these fields, so they survive image bumps. |
| `default-authenticator-webauthn-setup` | `user_verification: required`, `resident_key_requirement: preferred` | discoverable passkeys (autofill), biometrics required |
| `default-authenticator-static-setup` | `token_count: 10` | 10 recovery codes |
| `default-authenticator-totp-setup` | unchanged (upstream: 6 digits) | — |
| Flow/stage `cberg-authenticator-email-setup` | email-OTP, `token_expiry: minutes=15` | fallback factor (login only, it does not count on recovery) |
| User `akadmin` | `is_active: false` (added 2026-09-26) | unused bootstrap superuser, re-created by upstream `system/bootstrap.yaml` after the original admin was renamed to the operator's account; never logged in, no usable password, owns no tokens, no outpost/service account/blueprint authenticates as it. Upstream's entry is `state: created`, so an image bump never re-activates it. The operator's own superuser is the only active admin; break-glass is issued for that user, so it is unaffected. |

Every authenticator stage with a `configure_flow` is listed at
`https://auth.<domain>/if/user/` → **MFA Devices → Enroll**.

**Passkey login UX.** With a passkey enrolled, the login page's username field
offers the passkey via browser autofill (conditional mediation). Picking it
signs in with no password; upstream's `default-authentication-flow-authenticator-validate-stage`
policy then skips the MFA stage for `auth_method == auth_webauthn_pwl` — a
user-verified passkey is already two factors. Password + passkey also works:
the MFA stage offers the passkey as the second factor.

**Upstream re-apply caveat.** Upstream declares `token_count: 6` on the static
setup stage, so an image bump resets it to 6 (cosmetic: fewer codes on *new*
enrolments). After every authentik bump, re-apply our file once (the "Fix" recipe
in "A blueprint change can leave its row stuck", filtered to
`path='cberg/mfa-recovery-blueprint.yaml'`). Everything else in this file is a
field upstream does not declare, so it survives a bump.

**Break-glass.** `ak create_recovery_key <MINUTES> <user>` prints a one-time
login URL for that user. **The first argument is minutes, not years**
(`authentik/recovery/management/commands/create_recovery_key.py`: `duration`,
default 60, `timedelta(minutes=duration)`). The key generated on 2026-09-26
as `create_recovery_key 1 <user>` was therefore valid for ONE MINUTE and was
already gone from the DB when phase 2 was rolled out (no `intent=recovery`
token exists), so the stored file holds a dead link. For a 1-year key use
`525600`. It bypasses the login flow entirely (`authentik/recovery/views.py`
`UseTokenView`: looks up the token, calls Django `login()` directly, deletes
the token, redirects to `/if/user/`; no flow, no stage, no policy), so it
still works after phase 2. The on-demand form (a short-lived key generated via
`kubectl exec` at the moment of need) is always available to whoever holds the
kubeconfig, which is the real break-glass; a pre-generated key only saves the
`kubectl` step. Regenerate with stdout redirected to a mode-600 file, and
check it exists without printing the key:

```bash
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.core.models import Token
print([(t.user.username, t.expires) for t in Token.objects.filter(intent='recovery')])" 2>/dev/null | tail -1
```

**Verification (phase 1):**
1. Login page shows "Forgot password?" (link to `/if/flow/cberg-recovery/`).
2. A recovery for the operator's user produces an `email_sent` Event; an unknown
   identifier shows the same page and produces none.
3. `/if/user/` → MFA Devices → Enroll lists TOTP, static tokens, WebAuthn, Email.
4. An existing browser session, a Grafana OIDC login and a forward-auth app
   still pass.
5. Login flow orders unchanged: `[10, 15, 20, 30, 100]`.
6. Recovery flow orders `[10, 15, 20, 25, 30, 40, 100]`, order 25 =
   `cberg-recovery-mfa-validation` with classes `[webauthn, totp, static]`:
   ```bash
   kubectl exec -n kube-system $POD -c worker -- ak shell -c "
   from authentik.flows.models import FlowStageBinding
   print([(b.order, b.stage.name) for b in FlowStageBinding.objects.filter(
       target__slug='cberg-recovery').order_by('order')])" 2>/dev/null | grep -v '^{'
   ```
7. `akadmin` is `is_active=False`; the operator's admin user is active + superuser.

**Phase 2 — enforcement (DONE 2026-09-26, operator-approved "MFA required everywhere"):**

State after rollout: `default-authentication-mfa-validation` has
`not_configured_action: configure` and `configuration_stages` = WebAuthn
setup + TOTP setup. `device_classes` unchanged
(`webauthn, totp, static, email`). No policy/IP exemption exists on the order-30
binding; its only policy is upstream's
`default-authentication-flow-authenticator-validate-stage`, which skips the
stage solely for a passwordless passkey login (`auth_webauthn_pwl`, already
two factors via user verification). Every provider uses the brand's default
authentication flow (no provider sets its own `authentication_flow`, no LDAP
provider), so this covers every app.

Enrolment state at rollout: operator's admin user = passkey, TOTP, 10 static
codes, email. Remaining human account: `security_ref: F-e2535a1a`.

What a user sees:
- **Has a device**: unchanged. Username, then password, then the second
  factor picker (passkey, TOTP, static code, email code). Or the passkey from
  the username field autofill, with no password and no second prompt.
- **Has no device**: username, then password, then "configure an
  authenticator" with two choices, `WebAuthn device` (passkey) and
  `TOTP Device`. The picker order is the DB order of
  `Stage.objects.filter(pk__in=...)` (no `ORDER BY`), so the blueprint's
  list order is NOT honoured: read back after the phase-2 apply it is
  `TOTP Device`, then `WebAuthn device` (before the apply the same query
  returned passkey first). Not controllable via blueprint; both are offered. The labels are the upstream `friendly_name`
  values, which upstream declares; do not rename them here, or an image bump
  resets them. After enrolling she is logged in, with a 365-day session.
  Enrol TOTP as well as a passkey before using a device that cannot do
  WebAuthn, such as the fridge browser. Email is not offered in the enrolment picker.
  She can add it later under `/if/user/` → MFA Devices.
- **Existing sessions** are not re-evaluated. Enforcement bites at the next
  flow execution only, so a 365-day session keeps working until it expires,
  is logged out, or an app forces re-auth (OIDC `prompt=login`/`max_age`).
- **Limited-input devices (fridge etc.)**: password + TOTP code typed from
  the phone, about once a year (session 365 days, `last_auth_threshold:
  seconds=0`, so each new login asks). Deliberately no IP/network exemption.

Constraints that still hold:
1. Recovery flow order 25 keeps `not_configured_action: skip`, or a user
   with no device could never recover. A second factor on recovery means a
   user who loses *every* device can no longer self-recover. An admin-issued
   recovery link does NOT help: it is built from the brand's recovery flow,
   i.e. `cberg-recovery`, so order 25 still asks for the lost device. The
   way back in is either an admin deleting that user's registered devices
   (the stage then skips, and at the next login `configure` enrols afresh) followed
   by a normal recovery, or `ak create_recovery_key <minutes> <user>`
   (bypasses flows entirely).
2. `deny` is the stricter alternative once both users are enrolled; it gives
   no enrolment path at all. Not needed: `configure` already denies a login
   that does not finish enrolment.
3. **Follow-up (not done): exclude `email` for superusers.** An email code
   is weaker than the other classes, because mailbox compromise alone passes it. For
   superusers it could be excluded with a second validate stage (classes
   `[webauthn, totp, static]`) bound at order 31, plus superuser/non-superuser
   expression policies on both bindings. That needs
   `policy_engine_mode: all` on upstream's order-30 binding. With the default
   `any`, our policy ORs with upstream's passwordless-skip policy and the
   stage runs for everyone. Changing a field on an upstream-owned
   binding is exactly the pattern the "Blueprint directory layout" rule warns
   against, so it was left out of phase 2. Simpler alternative when wanted:
   the operator deletes his own email device (UI), which removes the factor
   without any flow change.

Rollback (phase 2): `git revert` the phase-2 commit. The blueprint re-applies
`not_configured_action: skip`; `configuration_stages` stays set but is inert
under `skip`. If the flow itself is broken: break-glass key → admin UI →
Flows & Stages → set the stage back to skip.

Rollback (phase 1): `git revert` the commit. Reverting the order-25 stage or
the `akadmin` entry does NOT undo them live (blueprints do not prune): to take
the stage out, set its binding entry to `state: absent`; to re-activate
`akadmin`, flip it to `is_active: true`. The brand/identification-stage
fields keep their new values after a revert (blueprints do not prune); clear
them with a follow-up blueprint entry (`flow_recovery: null`, `recovery_flow:
null`, `webauthn_stage: null`) if the flow itself must go.

---

## Operational Instructions

Operational flow:
1. Create or update app blueprint manifest.
2. Merge blueprint entry into Authentik SOPS ConfigMap.
3. Add the app HTTPRoute, the `/outpost.goauthentik.io` callback HTTPRoute, the `SecurityPolicy`, and the `ReferenceGrant`; set `kubernetes_disabled_components: [ingress]` on the outpost.
4. Commit/push and verify outpost resources and login flow.

Detailed implementation steps are in `Integrating a New Application` below.

---

## Examples

### Example 1: Provider to Application Reference

```yaml
- id: my-app-application
  model: authentik_core.application
  attrs:
    provider: !KeyOf my-app-provider
```

### Example 2: Outpost with Kubernetes Service Connection

```yaml
- id: my-app-outpost
  model: authentik_outposts.outpost
  attrs:
    service_connection: "162f6c4f-053d-4a1a-9aa6-d8e590c49d70"
    providers:
      - !KeyOf my-app-provider
    config:
      # MANDATORY. Without it the outpost controller publishes its own Ingress
      # holding the app's hostname. See "Outpost-published Ingress" below.
      kubernetes_disabled_components:
        - ingress
```

---

## Key UUIDs (Hardcode These in Blueprints)

| Name | UUID |
|------|------|
| default-provider-authorization-implicit-consent | `0cdf1b8c-88f9-4b90-a063-a14e18192f74` |
| default-provider-invalidation-flow | `b8a97e00-f02f-48d9-b854-b26bf837779c` |
| Local Kubernetes Cluster service connection | `162f6c4f-053d-4a1a-9aa6-d8e590c49d70` |
| default-authentication-flow (target for bindings we ADD to the login flow, e.g. the order-15 deny binding) | `6b45105d-e374-4d34-809d-64f69bc95e72` |

---

## SAML SSO Provider Pattern

Most apps in this cluster use the forward-auth proxy outpost pattern (see "Integrating a New Application" below). Apps that handle their own auth chain natively (e.g. OpenSearch Dashboards, Wazuh) should use a **SAML provider** instead — the dashboard renders its own login page with a "Sign in with SSO" button that redirects to Authentik.

**Canonical example:** `kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml`, search for `id: wazuh-saml-provider`.

### Blueprint shape

```yaml
- id: wazuh-saml-provider
  model: authentik_providers_saml.samlprovider
  state: present
  identifiers:
    name: wazuh-saml
  attrs:
    name: wazuh-saml
    authorization_flow: "0cdf1b8c-88f9-4b90-a063-a14e18192f74"
    invalidation_flow: "b8a97e00-f02f-48d9-b854-b26bf837779c"
    acs_url: "https://wazuh.${SECRET_DOMAIN}/_opendistro/_security/saml/acs"
    audience: "wazuh-saml"
    issuer: "https://auth.${SECRET_DOMAIN}"
    sp_binding: "post"
    sign_assertion: true
    sign_response: false
    name_id_mapping: !Find [authentik_providers_saml.samlpropertymapping, [managed, "goauthentik.io/providers/saml/upn"]]
    property_mappings:
      - !Find [authentik_providers_saml.samlpropertymapping, [managed, "goauthentik.io/providers/saml/username"]]
      - !Find [authentik_providers_saml.samlpropertymapping, [managed, "goauthentik.io/providers/saml/upn"]]
      - !Find [authentik_providers_saml.samlpropertymapping, [managed, "goauthentik.io/providers/saml/email"]]
      - !Find [authentik_providers_saml.samlpropertymapping, [managed, "goauthentik.io/providers/saml/name"]]
      - !Find [authentik_providers_saml.samlpropertymapping, [managed, "goauthentik.io/providers/saml/groups"]]
    signing_kp: !Find [authentik_crypto.certificatekeypair, [name, "authentik Self-signed Certificate"]]

- id: wazuh-application
  model: authentik_core.application
  state: present
  identifiers:
    slug: wazuh
  attrs:
    name: Wazuh
    slug: wazuh
    provider: !KeyOf wazuh-saml-provider
    meta_launch_url: "https://wazuh.${SECRET_DOMAIN}"
    meta_icon: "https://raw.githubusercontent.com/walkxcode/dashboard-icons/main/png/wazuh.png"
    meta_description: "XDR/SIEM platform"
```

### App-side configuration (OpenSearch / Wazuh dashboard example)

1. **`opensearch_dashboards.yml`** (mounted from SOPS secret):
   ```yaml
   opensearch_security.auth.type: ["basicauth", "saml"]
   opensearch_security.auth.multiple_auth_enabled: true
   server.xsrf.allowlist:
     - /_opendistro/_security/saml/acs
     - /_opendistro/_security/saml/acs/idpinitiated
     - /_opendistro/_security/saml/logout
   ```
   `multiple_auth_enabled: true` is required when `auth.type` is an array — otherwise the dashboard crashes with `Multiple Authentication Mode is disabled`.

2. **OpenSearch Security `config.yml`** (mounted from SOPS secret):
   ```yaml
   saml_auth_domain:
     http_enabled: true
     order: 1
     http_authenticator:
       type: saml
       challenge: true
       config:
         idp:
           # Use the PK-based URL, NOT /application/saml/<slug>/metadata/.
           # Authentik returns a 302 redirect on the slug path and the
           # OpenSearch SAML library doesn't follow redirects.
           metadata_url: "https://auth.${SECRET_DOMAIN}/api/v3/providers/saml/<PK>/metadata/?download"
           entity_id: "https://auth.${SECRET_DOMAIN}"
         sp:
           entity_id: "wazuh-saml"
         kibana_url: "https://wazuh.${SECRET_DOMAIN}"
         roles_key: "http://schemas.xmlsoap.org/claims/Group"
         subject_key: "http://schemas.xmlsoap.org/ws/2005/05/identity/claims/name"
         exchange_key: "<URL-safe base64 random ≥32 bytes — see gotcha below>"
     authentication_backend:
       type: noop
   ```
   After editing `config.yml` / `roles_mapping.yml`, push **only the changed file** to the `.opendistro_security` index: `securityadmin.sh -f <file> -t config` or `-t rolesmapping`. **Never use `-cd`**: it pushes every file in the directory, including the image's own files that are not from git. The files are `subPath` mounts, so bump `checksum/indexer-config` and wait for the indexer pod first. Full command: `docs/sops/wazuh-siem-recovery.md` §4.1.

3. **`roles_mapping.yml`** — map SAML users / Authentik backend roles to indexer roles:
   ```yaml
   all_access:
     reserved: false
     backend_roles:
       - "authentik Admins"
     users:
       - "mu"
   ```

4. **Routing** — drop the forward-auth wiring (the `SecurityPolicy` and the `/outpost.goauthentik.io` callback route; historically the nginx `auth-url`/`auth-signin`/`auth-response-headers` annotations). The dashboard handles auth itself once SAML is wired.

### Gotchas

- **SAML providers have no `grant_types` field** — the OIDC rule under
  "Rules & gotchas" does not apply here. Do not add one.
- **`exchange_key` must be URL-safe base64** (RFC 4648 §5: `-` and `_`, no `+` or `/`). Generate with `openssl rand -base64 64 | tr -d '\n=' | tr '+/' '-_'`. Wrong alphabet → `Illegal base64 character 2f`. Wrong padding → `Last unit does not have enough valid bits`.
- **Use the PK URL** for `idp.metadata_url`, not the application slug URL — Authentik 302-redirects the slug path and the SAML library does not follow redirects.
- **Provider PK is stable** across blueprint reapplications, but if you delete + recreate the SAML provider, the PK changes and the metadata URL needs updating.

### Migration: forward-auth → SAML

When migrating an existing forward-auth app to SAML, the old `proxyprovider` and its `outpost` need to be torn down explicitly so Authentik cleans up the deployed proxy outpost pod:

```yaml
- id: app-forward-auth-provider-removed
  model: authentik_providers_proxy.proxyprovider
  state: absent
  identifiers:
    name: app-forward-auth
- id: app-forward-auth-outpost-removed
  model: authentik_outposts.outpost
  state: absent
  identifiers:
    name: app-forward-auth
```

The `wazuh-blueprint.yaml` entry in the configmap shows this migration end-to-end.

---

## OIDC / OAuth2 Provider Pattern

Use OIDC (not forward-auth, not SAML) when the app **has its own user model** and
speaks OpenID Connect — e.g. Grafana, pgAdmin, Superset, Sure, **Immich**. The app
redirects to Authentik, gets an ID token, and provisions/logs in its own user.

### Blueprint shape

An OIDC integration is two entries in a single `*-oauth2-blueprint.yaml` data key:
an `oauth2provider` and an `application` that references it. Modeled on the
existing `grafana-oauth2-blueprint.yaml` / `immich-oauth2-blueprint.yaml` (immich
was authored blueprint-only with `grant_types` set from the start, so it is the
cleanest reference to copy; `librechat-oauth2-blueprint.yaml` was the other one
until LibreChat was decommissioned 2026-10-04 and its key removed in `53a18b79`):

```yaml
- id: <app>-oauth2-provider
  model: authentik_providers_oauth2.oauth2provider
  state: present
  identifiers:
    name: <app>
  attrs:
    name: <app>
    client_id: "<43-char alphanumeric, unique per app>"     # openssl rand
    client_secret: "<128-char alphanumeric>"                # openssl rand
    client_type: confidential
    refresh_token_validity: days=365  # only issued when the client requests offline_access (house standard)
    grant_types:                     # REQUIRED for blueprint-only providers (see gotchas)
      - authorization_code
      - refresh_token
    authorization_flow: "0cdf1b8c-88f9-4b90-a063-a14e18192f74"   # default-provider-authorization-implicit-consent
    invalidation_flow: "b8a97e00-f02f-48d9-b854-b26bf837779c"    # default-provider-invalidation-flow
    redirect_uris:
      - matching_mode: strict
        url: "https://<app>.<SECRET_DOMAIN>/<the app's exact callback path>"
      # add more strict URIs for extra callbacks (e.g. mobile custom schemes)
    signing_key: !Find [authentik_crypto.certificatekeypair, [name, "authentik Self-signed Certificate"]]
    property_mappings:
      - !Find [authentik_providers_oauth2.scopemapping, [managed, "goauthentik.io/providers/oauth2/scope-openid"]]
      - !Find [authentik_providers_oauth2.scopemapping, [managed, "goauthentik.io/providers/oauth2/scope-email"]]
      - !Find [authentik_providers_oauth2.scopemapping, [managed, "goauthentik.io/providers/oauth2/scope-profile"]]

- id: <app>-application
  model: authentik_core.application
  state: present
  identifiers:
    slug: <app>
  attrs:
    name: <App>
    slug: <app>
    provider: !KeyOf <app>-oauth2-provider
    meta_launch_url: "https://<app>.<SECRET_DOMAIN>"
    meta_icon: "https://raw.githubusercontent.com/walkxcode/dashboard-icons/main/png/<app>.png"
```

### Rules & gotchas

- **`grant_types` MUST be set explicitly** (Authentik ≥2026.5). A blueprint that
  omits it leaves the field **empty `[]`**, and then EVERY authorize request fails
  with `invalid_request` / "The request is otherwise malformed" (rejected at
  `authorize.py`: `grant_type not in provider.grant_types`).
  **Every blueprint-declared OIDC provider must set it — no exceptions.**
  A provider that was UI-created first and is only *imported* by
  `identifiers.name` is **NOT** structurally safe: it keeps working purely
  because the live DB row still holds the legacy default set the UI seeded, and
  the very first blueprint re-apply that touches it (a **server upgrade** being
  the obvious trigger) overwrites that row with the empty default. Four
  providers sat in exactly that state until 2026-08-19 and would have lost SSO
  simultaneously on the next upgrade. All six in-repo OIDC providers now set the
  field explicitly — copy any of them.
  Set `[authorization_code, refresh_token]`
  (add `implicit`/`hybrid` only if the app needs them). Symptom is identical to a
  redirect-uri problem but the redirect_uri is fine — confirm with
  `ak shell -c "from authentik.providers.oauth2.models import OAuth2Provider; print(OAuth2Provider.objects.get(name='<app>').grant_types)"`.
  **You cannot detect this by curling the authorize endpoint.** The authorize
  view is login-gated, so an unauthenticated request is redirected to
  `/accounts/login/` *before* `check_grant()` ever runs — a broken provider and a
  healthy one both return the same `302`. A probe built that way silently always
  passes. Verify against the DB row (above) or with a real browser login.

#### Which provider types need this

| Provider model | `grant_types` required? | Why |
|---|---|---|
| `authentik_providers_oauth2.oauth2provider` (OIDC) | **YES — always** | Blueprint omission ⇒ empty list ⇒ every login fails. |
| `authentik_providers_proxy.proxyprovider` (forward-auth) | **No — immune** | `ProxyProvider.set_oauth_defaults()` (`providers/proxy/models.py`) rewrites the grant types on every save, and is called from the serializer's `create()` **and** `update()` (`providers/proxy/api.py`) — the path blueprints use — plus at app startup. A blueprint cannot leave them empty. |
| `authentik_providers_saml.samlprovider` (SAML) | **No — N/A** | The SAML model has no `grant_types` field at all. |

So the rule is **OIDC-only**. Do not add `grant_types` to a proxy or SAML
blueprint entry.
- **`client_id` must be unique** across all providers. Reusing one throws a
  provider-collision error that leaves the blueprint in `errored` state (the
  whole app then fails SSO). Generate a fresh one: `openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 43`.
- **`client_secret` is committed in TWO places** — the blueprint here *and* the
  app's own `secret.sops.yaml` (both SOPS-encrypted). They MUST match; rotate
  together in one commit. The app reads its copy at runtime.
- **`redirect_uris` are literal** — `${SECRET_DOMAIN}` does **not** substitute
  inside ConfigMap data, so write the real `SECRET_DOMAIN` value literally in the
  blueprint (the encrypted ConfigMap keeps it out of plaintext). Each callback URL the app can
  use needs its own `strict` entry (web login, settings page, mobile scheme…).
  A missing/wrong redirect URI is the #1 cause of a `redirect_uri mismatch` error.
- **Auto-provisioning is app-side**, not Authentik-side. The blueprint only makes
  Authentik willing to issue tokens; the app decides whether to create a local
  user (e.g. Immich's "Auto Register" toggle, Grafana's `allow_sign_up`).
- **The `groups` claim rides on the managed `profile` scope mapping** — there is no
  separate "groups" scope to add to `property_mappings`. The managed
  `goauthentik.io/providers/oauth2/scope-profile` expression already returns
  `"groups": [group.name for group in request.user.groups.all()]`, so binding the
  usual openid/email/profile trio is enough for an app to do group→role mapping off
  the userinfo response. LibreChat (decommissioned 2026-10-04) used this to promote members of the
  `authentik Admins` group (`OPENID_ADMIN_ROLE` + `OPENID_ADMIN_ROLE_PARAMETER_PATH:
  groups` + `OPENID_ADMIN_ROLE_TOKEN_KIND: userinfo`). Verify what a provider will
  actually emit with
  `ak shell -c "from authentik.providers.oauth2.models import ScopeMapping; print(ScopeMapping.objects.get(managed='goauthentik.io/providers/oauth2/scope-profile').expression)"`.
- **The app must be running when the provider is created, or restarted after.** An app
  that discovers OIDC once at boot (LibreChat's `setupOpenId()`, for one) caches the
  failure if the provider did not exist yet — Flux applies the blueprint and the app
  pod in whatever order it likes. Symptom: the app's own config endpoint still
  advertises SSO as enabled (it only checks that env vars are non-empty) while the
  login route 500s. Check the app log for a discovery error at startup and restart the
  pod after the blueprint reports `successful`.
- **Reuse the flow UUIDs** in `## Key UUIDs` above and the shared self-signed
  signing key via `!Find` — do not create per-app flows or keys.
- Adding the data key is enough — the ConfigMap is mounted at `/blueprints/cberg`
  and discovery is recursive, so any `*.yaml` key is picked up and Reloader rolls
  the pods. No `helmrelease.yaml` edit (see "Blueprint directory layout").

Verify a new OIDC blueprint loaded without error (there is no `show_blueprints`
management command on this image — read the `BlueprintInstance` table):

```bash
POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
  -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
b = BlueprintInstance.objects.get(path='cberg/<app>-oauth2-blueprint.yaml')
print(b.status, b.last_applied)          # successful, not error
" 2>/dev/null | grep -v '^{'
```

---

## Outpost-published Ingress — the invisible object that steals a hostname

**Read this before converting, moving, or debugging any Authentik-protected
host.** This mechanism has mis-routed a hostname three times, most expensively
on headlamp: a 404 that took 40 minutes to explain, because every artifact an
operator would normally consult said the config was correct.

### The mechanism

Authentik's **Kubernetes outpost controller** reconciles a set of Kubernetes
objects for each outpost — Deployment, Service, Secret **and an `Ingress`**.
That Ingress carries the **application's own hostname**, on the **default
ingress class**, holding the `/outpost.goauthentik.io` path.

Two properties make it nearly undiscoverable:

- **It exists in no git repository.** It is created by the authentik server at
  runtime from the blueprint's `config`, so `rg` across this repo returns
  nothing and the GitOps model gives you no hint it exists.
- **It carries no `ownerReferences`.** Nothing garbage-collects it, and it does
  not show up as owned by the app, the HelmRelease, or the outpost Deployment.

While ingress-nginx was alive, `internal` was the default class, so these
Ingresses resolved their host to `192.168.55.100`. When an app's own Ingress
was withdrawn during the Envoy migration, the outpost's Ingress **silently
became the only remaining record for that hostname** — and because k8s-gateway
watches `Ingress` as well as `HTTPRoute`, it kept answering `.100`. The app's
new HTTPRoute on `.103` never won. The app looked correctly configured at every
layer except DNS.

> **Deleting the Ingress does not hold — the outpost recreates it.
> Disabling the component does.**

### The fix

Set `kubernetes_disabled_components: [ingress]` in the outpost's `config`
block in `kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml`:

```yaml
entries:
  - id: <app>-outpost
    model: authentik_outposts.outpost
    state: present
    identifiers:
      name: <app>-forward-auth
    attrs:
      name: <app>-forward-auth
      type: proxy
      providers:
        - !KeyOf <app>-forward-auth-provider
      service_connection: "162f6c4f-053d-4a1a-9aa6-d8e590c49d70"
      config:
        # In-cluster service, NOT the public ingress hostname (backchannel fix
        # 8c3059bf). Shown in the short `.svc` form, which resolves identically;
        # the live blueprint spells out the fully-qualified name.
        authentik_host: "http://authentik-server.kube-system.svc"
        authentik_host_browser: "https://auth.${SECRET_DOMAIN}"
        kubernetes_namespace: kube-system
        kubernetes_replicas: 1
        kubernetes_ingress_class_name: ""
        kubernetes_service_type: "ClusterIP"
        # THE KEY. Stops the controller managing an Ingress for this outpost.
        kubernetes_disabled_components:
          - ingress
        container_network: null
```

Three rules that are easy to get wrong:

1. **REPLACE the existing key, never append a second one.** Every outpost block
   in this repo already ships `kubernetes_disabled_components: []`. YAML is
   last-wins, so adding a second key with the same name is silently discarded
   and you will believe you fixed something you did not. *(Every outpost block
   in this repo has always shipped the key as `[]`, so here it is always an
   edit, never an addition. If you ever author an outpost block from scratch,
   include it. Deliberately no count: the blueprint set moves — the embedded
   outpost was adopted in `820a2fb8` and `kubernetes-dashboard` was deleted on
   2026-09-09 — and a stale number stamped "verified" is worse than none. To
   count, read the live list, not the file.)*
2. **Disabling stops MANAGEMENT; it does not DELETE the existing object.** The
   already-published Ingress stays until you remove it once by hand. After the
   component is disabled, that delete sticks:
   ```bash
   kubectl delete ingress -n <app-namespace> <outpost-ingress-name>
   ```
   Do the delete **after** the blueprint change has reconciled, not before, or
   the outpost simply recreates it.
3. **`kubernetes_ingress_class_name: ""` is the trap, not a safe default.**
   Empty string means "default class" — it does not mean "no Ingress". Only
   `kubernetes_disabled_components` suppresses the object.

### The rule covers MANAGED/SYSTEM outposts too — not just the ones with blueprints

The rule above was originally written assuming every outpost is one *we* declared
in `configmap.sops.yaml`. That assumption left a hole, and one object fell
straight through it: the **`authentik Embedded Outpost`**.

It is a `managed:` system object (`goauthentik.io/outposts/embedded`) that
authentik creates for itself in code — `AuthentikOutpostConfig.embedded_outpost`
in `authentik/outposts/apps.py`. Nobody wrote a blueprint for it, so it never
appeared in a repo grep, it was never audited, and it shipped with
`kubernetes_disabled_components: []`. It sits on the **`Local Kubernetes Cluster`
service connection**, which means its ingress reconciler is *live*: the moment a
provider is assigned to it, it publishes its own `Ingress` holding that app's
hostname — the exact failure documented above.

> **Audit outposts from the LIVE object list, never from the blueprint files.**
> `rg kubernetes_disabled_components` over this repo enumerates the outposts we
> declared. It does not enumerate the outposts that exist.
>
> ```bash
> POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
>   -o jsonpath='{.items[0].metadata.name}')
> kubectl exec -n kube-system $POD -i -- ak shell -c "
> from authentik.outposts.models import Outpost
> for o in Outpost.objects.all().order_by('name'):
>     print(o.name, '| managed=', o.managed,
>           '| svc_conn=', o.service_connection,
>           '| providers=', o.providers.count(),
>           '| disabled=', o._config.get('kubernetes_disabled_components'))
> "
> ```
> Anything with a Kubernetes service connection and `disabled=[]` is a latent
> hostname hijack, whether or not it has a blueprint. Fix it while its provider
> count is still 0 — that is when the change is free.

**This audit is now automated** (2026-09-09, F-0e2c62ad). `runbooks/security-check.py`
section `s12_authentik_outposts` — printed as header §13 "Authentik Outpost Ingress
Suppression", and the slug findings are recorded under, which do not match because
the slug list is index-aligned and 0-based against 1-based headers — runs the probe
above on every sweep and
raises a finding for any outpost on a Kubernetes service connection that is missing
`kubernetes_disabled_components: [ingress]` — CRITICAL once it has a provider,
WARNING while it is still latent at 0 providers. Outposts on other service-connection
types are out of scope (no Kubernetes controller, so no Ingress to publish). The
section also flags a surviving `ak-outpost-*` Ingress, because disabling the
component stops management but does not delete an already-published object.

The check reads the LIVE outpost list and must keep doing so;
`runbooks/tests/test-outpost-ingress-suppression.py` fails if it is ever rewritten
as a repo grep, if it exempts `managed` outposts, or if an empty/failed probe is
allowed to read as a clean result. Run it with
`python3 runbooks/tests/test-outpost-ingress-suppression.py`.

#### A managed outpost CAN be blueprinted — verify these three things first

Adopting a system object with a blueprint is normally risky, because authentik
may reconcile it back and the two writers then fight every boot. For the
embedded outpost specifically it is safe, and the reasoning generalises — check
the same three points before adopting any managed object:

1. **Does authentik's own reconciler write the field you want to own?** Here it
   does not. The reconciler is
   `Outpost.objects.update_or_create(defaults={"type": ..., "name": ...},
   managed=MANAGED_OUTPOST)` — `defaults` holds only `type` and `name`, so
   `config` is never touched by authentik and there is nothing to fight.
2. **Does the blueprint importer overwrite `.managed`?** It does not. The marker
   authentik looks itself up by survives the apply, so no duplicate object is
   created on the next boot.
3. **Does the serializer accept the state you are declaring?**
   `OutpostSerializer` special-cases this object twice: `validate_name` rejects
   any name other than `authentik Embedded Outpost`, and `validate_providers`
   permits an **empty** provider list for it (every other outpost requires at
   least one). Declare it exactly as live or the apply fails.

Bind on `managed:`, not on `name:` — it is the field authentik itself keys on,
it cannot be edited from the UI, and a display name is precisely the thing that
drifted and left the pgAdmin blueprint inert for five months.

Prove it before you commit, with `Importer.validate()` — it runs the real import
in a transaction and rolls back, so it tells you whether the entry binds to the
existing pk (UPDATE) or falls through to a CREATE:

```bash
kubectl cp <blueprint>.yaml kube-system/$POD:/tmp/bp.yaml -c worker
kubectl exec -n kube-system $POD -i -- ak shell -c "
from authentik.blueprints.v1.importer import Importer
print(Importer.from_string(open('/tmp/bp.yaml').read()).validate())
"
```
Then re-read the live object and confirm the dry run left it untouched.

**The `config` dict is REPLACED wholesale on apply, never merged.** Capture the
complete live `config` first (`o._config`) and declare every key at its live
value, changing only `kubernetes_disabled_components`. A partial `config` block
silently resets every key you omitted.

The live blueprint for this is `embedded-outpost-blueprint.yaml` in
`kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml`.

**Re-check this object after every authentik upgrade.** It is created by
application code, so a future release can change its defaults or its reconciler
without any signal in this repo. The `ak shell` audit above is the check.


### The two provider modes behave completely differently

Whether removing that Ingress is a no-op or a traffic change depends entirely
on the proxy provider's `mode`. Check it before you touch anything:

| `mode` | Who enforces auth | What the outpost Ingress/route served | Removing it |
|---|---|---|---|
| `forward_single` | the **gateway/proxy** in front of the app, by calling out to the outpost | the `/outpost.goauthentik.io` **callback path only** | safe once the app's own HTTPRoute serves the callback path |
| `proxy` | the **outpost itself** — it is the reverse proxy and fronts the whole app | **`/` for the app as well** as the callback | must be replaced by a route pointing at the **outpost Service**, not at the app |

In this cluster `uptime-kuma` is the **only** `mode: proxy` provider. Its
replacement HTTPRoute therefore has two rules, **both backed by
`ak-outpost-uptime-kuma-forward-auth`** (`/outpost.goauthentik.io` and `/`), so
authentication is preserved exactly and only the fronting proxy changed. Point
a `mode: proxy` app's route at the app Service instead and you publish it
**unauthenticated**.

Every other provider here is `forward_single`, where the outpost enforces
nothing on its own: the protected route must actively invoke it (see Step 3's
`SecurityPolicy`). A `forward_single` outpost with nothing calling it is dead
weight — which was the case for `arag-web` (AR-118) until 2026-09-11: the
wiring was never completed, so removing its Ingress changed no behaviour at
all. `d1440d50` completed it, and the shape is worth copying when an app has
machine clients: the `SecurityPolicy` targets only the UI route, while a
separate `PathPrefix /api` route is left ungated because its caller
authenticates with a Bearer token and cannot complete an interactive login.
A `SecurityPolicy` targets a whole `HTTPRoute`, not one rule inside it, which
is why that exemption has to be its own route.

### Auditing

```bash
# Any outpost still publishing an Ingress? (expect: No resources found)
kubectl get ingress -A

# Which outposts exist, vs which are blueprint-managed?
kubectl get deploy -n kube-system -o name | grep ak-outpost
```

**Not every live outpost is in the blueprints — do not assume the blueprint
file is a complete inventory.** The worked example was
`kubernetes-dashboard-forward-auth`: it ran in `kube-system` with no blueprint
entry, no Service behind it and no route, so it was unmanaged by GitOps and
could not be fixed by editing the ConfigMap. It was an orphan of the app removed
in `dbbacb10` and was **deleted on 2026-09-09** together with its application
and provider, so that specific object is gone — but the rule it demonstrates is
not, and it is exactly why the audit above enumerates the live outpost list
rather than the blueprint files.

---

## Integrating a New Application

### Step 1: Create Blueprint File

Create `kubernetes/apps/{namespace}/{app}/app/authentik-blueprint.yaml`:
This file is the app-level source blueprint that should also be copied into the Authentik SOPS ConfigMap.

```yaml
version: 1
entries:
  # --- Proxy Provider ---
  - id: my-app-provider
    model: authentik_providers_proxy.proxyprovider
    state: present
    attrs:
      name: my-app-forward-auth
      mode: forward_single
      external_host: "https://myapp.domain.com"
      internal_host: "http://myapp.{namespace}.svc.cluster.local:{PORT}"
      internal_host_ssl_validation: false
      access_token_validity: days=365   # outpost cookie Max-Age follows this (house standard, see "Session lifetime")
      authorization_flow: "0cdf1b8c-88f9-4b90-a063-a14e18192f74"
      invalidation_flow: "b8a97e00-f02f-48d9-b854-b26bf837779c"

  # --- Application ---
  - id: my-app-application
    model: authentik_core.application
    state: present
    attrs:
      name: My App
      slug: my-app
      provider: !KeyOf my-app-provider
      meta_launch_url: "https://myapp.domain.com"
      meta_icon: "https://myapp.domain.com/favicon.ico"

  # --- Outpost ---
  - id: my-app-outpost
    model: authentik_outposts.outpost
    state: present
    attrs:
      name: my-app-forward-auth
      type: proxy
      service_connection: "162f6c4f-053d-4a1a-9aa6-d8e590c49d70"
      providers:
        - !KeyOf my-app-provider
      config:
        authentik_host: "https://auth.domain.com"
        authentik_host_insecure: false
        kubernetes_namespace: kube-system
        kubernetes_replicas: 1
```

**Key rules:**
- Use hardcoded UUIDs for flows (not slugs)
- Use `!KeyOf` to reference other blueprint entries (not strings)
- Use SOPS-encrypted ConfigMap for actual domain values (Flux substitution doesn't work in ConfigMap data)
- `kubernetes_namespace: kube-system` is standard for all outposts

**Restricting who may open the app (optional, recommended for internet-facing
apps).** An application with **no** policy binding admits every Authentik user —
that is the default for most apps here. To limit it to a group, add a binding
entry to the same blueprint (first used by `gods-eye-view`, 2026-09-26):

```yaml
  - id: my-app-admins-binding
    model: authentik_policies.policybinding
    state: present
    identifiers:
      target: !KeyOf my-app-application
      group: !Find [authentik_core.group, [name, "authentik Admins"]]
    attrs:
      target: !KeyOf my-app-application
      group: !Find [authentik_core.group, [name, "authentik Admins"]]
      order: 0
      enabled: true
      negate: false
      timeout: 30
```

Verify with a NON-member account: forward-auth must answer the access-denied
page, not the app.

### Step 2: Add Blueprint to Authentik ConfigMap

The ConfigMap is the source Authentik reads. It's SOPS-encrypted.

```bash
# Decrypt ConfigMap
sops -d kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml > /tmp/configmap.yaml

# Edit /tmp/configmap.yaml — add your blueprint as a new data entry:
# data:
#   existing-blueprint.yaml: |
#     ...existing content...
#   my-app-blueprint.yaml: |
#     <paste your blueprint content here>

# Copy to repo path (must be in kubernetes/ for SOPS path rules)
cp /tmp/configmap.yaml kubernetes/apps/kube-system/authentik/app/configmap-new.sops.yaml

# Encrypt in place
sops -e -i kubernetes/apps/kube-system/authentik/app/configmap-new.sops.yaml

# Replace old file
mv kubernetes/apps/kube-system/authentik/app/configmap-new.sops.yaml \
   kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml

# Clean up
rm /tmp/configmap.yaml
```

### Step 3: Route the app and attach forward-auth (`SecurityPolicy`)

**There is no Ingress in this cluster** — ingress-nginx was deleted on
2026-09-07 (`ad1ea7c2`). The `nginx.ingress.kubernetes.io/auth-*` annotation
pattern that used to live in this step is gone with it: those annotations are
inert, and an `Ingress` carrying them routes nothing. Forward-auth is now
expressed as an Envoy Gateway **`SecurityPolicy`** with `extAuth`.

Three objects per protected app, all in the app's namespace:

```yaml
---
# 1) The app route. Homepage metadata (annotations AND label) goes HERE.
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: my-app
  namespace: my-namespace
  labels:
    gethomepage.dev/enabled: "true"
  annotations:
    gethomepage.dev/enabled: "true"
    gethomepage.dev/name: "My App"
    gethomepage.dev/group: "Group Name"
    gethomepage.dev/icon: "my-app.png"
    gethomepage.dev/description: "Description"
spec:
  parentRefs:
    - group: gateway.networking.k8s.io
      kind: Gateway
      name: envoy-internal          # or envoy-external
      namespace: network
      sectionName: https            # the http listener is the cluster-wide redirect
  hostnames:
    - "myapp.${SECRET_DOMAIN}"
  rules:
    - matches:
        - path: { type: PathPrefix, value: / }
      backendRefs:
        - group: ""
          kind: Service
          name: my-app
          port: 8080
---
# 2) The callback route — SEPARATE, and more specific than `/`.
# Gateway API resolves by longest match, so folding it into the app route
# would loop the login callback back into the application.
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata:
  name: my-app-authentik-outpost
  namespace: my-namespace
spec:
  parentRefs:
    - group: gateway.networking.k8s.io
      kind: Gateway
      name: envoy-internal
      namespace: network
      sectionName: https
  hostnames:
    - "myapp.${SECRET_DOMAIN}"
  rules:
    - matches:
        - path: { type: PathPrefix, value: /outpost.goauthentik.io }
      backendRefs:
        # A REAL cross-namespace Service, never an ExternalName shim — Envoy
        # resolves backends via EndpointSlices and ExternalName has none.
        - group: ""
          kind: Service
          name: ak-outpost-my-app-forward-auth
          namespace: kube-system
          port: 9000
---
# 3) The enforcement. Without this, a `forward_single` outpost enforces
# NOTHING and the app is published unauthenticated.
apiVersion: gateway.envoyproxy.io/v1alpha1
kind: SecurityPolicy
metadata:
  name: my-app-forward-auth
  namespace: my-namespace
spec:
  targetRefs:                    # the app route ONLY, never the callback route
    - group: gateway.networking.k8s.io
      kind: HTTPRoute
      name: my-app
  extAuth:
    failOpen: false              # outpost down => deny, never publish
    # MANDATORY. For an HTTP ext-auth service Envoy forwards ONLY Host, Method,
    # Path, Content-Length and Authorization unless this list says otherwise — so
    # without `cookie` the outpost never sees `authentik_proxy_*`, can never tell
    # the client is logged in, and the app answers HTTP 400 to every browser.
    # Do NOT add x-forwarded-for/-proto: Envoy appends to XFF instead of
    # sanitising it, so the header reaching the outpost still carries whatever the
    # client sent — regardless of the gateway's own client-IP trust list. Full
    # reasoning: docs/sops/gateway-api-httproute.md §4.3.
    headersToExtAuth:
      - cookie
      - accept
      - user-agent
    http:
      backendRefs:
        - group: ""
          kind: Service
          name: ak-outpost-my-app-forward-auth
          namespace: kube-system
          port: 9000
      path: /outpost.goauthentik.io/auth/envoy   # /auth/nginx 500s here
      headersToBackend:
        - Set-Cookie
        - X-authentik-username
        - X-authentik-groups
        - X-authentik-email
        - X-authentik-name
        - X-authentik-uid
```

Non-obvious points, each of which has cost time:

- **`path` must be `/auth/envoy`, not `/auth/nginx`.** The nginx variant
  returns 500 against this outpost.
- **`targetRefs` must exclude the callback route.** Targeting both makes the
  callback require the auth it is supposed to establish — an instant redirect
  loop.
- **`failOpen: false` is deliberate.** If the outpost is unavailable the app
  must 403, never fall open to the internet.
- **Cross-namespace backendRefs require a `ReferenceGrant`** in `kube-system`
  permitting the app namespace to reference the outpost Services. They are
  maintained one-per-app in
  `kubernetes/apps/kube-system/authentik/app/referencegrants.yaml` — add yours
  there in the same commit, or the backend silently fails to resolve.
- A `mode: proxy` provider does NOT use this shape — see the mode table in
  "Outpost-published Ingress" above; there the route points at the outpost.

**First-time protection of a NEW app — use two commits, never one.** Adding
a SecurityPolicy adds a new ext_authz filter to the gateway LISTENER. Envoy
keeps already-open downstream connections on the old filter chain for its drain
time (60s here) while new ROUTES apply to them immediately. If the app route
and its backend go live in the same change as the policy, a pooled keep-alive
connection (e.g. from the cloudflared tunnel) can be routed to the app WITHOUT
the auth filter for up to a minute. Ordering the policy "before" the route in
one commit does not help: a SecurityPolicy whose target does not exist yet
attaches nothing. Do this instead:

1. **Commit A:** SecurityPolicy + callback route + ReferenceGrant + the app
   HTTPRoute(s) with every rule sent to an `HTTPRouteFilter` `directResponse`
   (503) — no live app backend yet.
2. **Gate:** SecurityPolicy `Accepted=True`, then wait **>= 90s** (longer than
   the drain).
3. **Commit B:** point the rules at the real Service and add the workload.
   That changes routes/clusters only, not the listener.
4. **After deploy:** probe EVERY envoy replica unauthenticated
   (`kubectl port-forward pod/<envoy> PORT:10443` + `curl --resolve`) and expect
   302 on every gated path; grep the envoy access log for
   `"response_code":200` on the new host during the first minutes.

Reference implementation: `kubernetes/apps/default/homepage/app/httproute.yaml`
(all three objects in one file). Full routing pattern:
`docs/sops/gateway-api-httproute.md`.

### Step 4: Disable the outpost's self-published Ingress

The outpost Service (`ak-outpost-my-app-forward-auth`) is created automatically
in `kube-system` when the blueprint runs. What is **not** automatic is stopping
the outpost from also publishing its own `Ingress` for your app's hostname.

Set this in the outpost's `config` block in the blueprint ConfigMap — replacing
the existing `kubernetes_disabled_components: []`, never appending a second key:

```yaml
        kubernetes_disabled_components:
          - ingress
```

Then, once the blueprint has reconciled, delete the already-published object
once by hand (disabling the component stops management but does not delete it):

```bash
kubectl get ingress -A                      # find it; expect none afterwards
kubectl delete ingress -n my-namespace <outpost-ingress-name>
```

**Why this is a required step and not a tidy-up:** that Ingress holds your app's
hostname, exists in no git repo, and has no ownerRefs — it will quietly outrank
your HTTPRoute in DNS. Full mechanism and the three-times-bitten history:
"Outpost-published Ingress" above.

### Step 5: Commit and Verify

```bash
# Commit changes. `--only` with explicit paths, never `git add`: the worktree
# index is SHARED between concurrent sessions, so a bare `git add` lets another
# agent's staged hunk ride into your commit (see AGENTS.md).
git commit --only \
  kubernetes/apps/{namespace}/{app}/httproute.yaml \
  kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml \
  kubernetes/apps/kube-system/authentik/app/referencegrants.yaml \
  -F msg.txt
git show --stat HEAD    # is every file here actually yours?
git push

# Wait for Flux reconciliation, then verify the row for your file is `successful`
# (no `show_blueprints` command exists on this image; read the BlueprintInstance table)
POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
  -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
for b in BlueprintInstance.objects.order_by('path'):
    print(f'{b.status:<11} {b.last_applied:%Y-%m-%d %H:%M}  {b.path}')
" 2>/dev/null | grep -v '^{'

# Check outpost was created
kubectl get deployment -n kube-system ak-outpost-my-app-forward-auth
kubectl get svc -n kube-system ak-outpost-my-app-forward-auth

# The outpost must NOT have published an Ingress (expect: No resources found)
kubectl get ingress -A

# Resolve the real hostname — do NOT curl with --resolve pinned to the gateway
# IP, which bypasses the DNS record that actually decides where traffic lands.
# That exact shortcut is why the headlamp misroute passed its verification gate.
dig +short @192.168.55.101 myapp.${SECRET_DOMAIN} A    # expect .103 or .104
```

---

## Removing an Application Integration

```bash
# 1. Decrypt ConfigMap, remove the blueprint entry, re-encrypt
sops -d kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml > /tmp/configmap.yaml
# Remove the app's blueprint data entry from /tmp/configmap.yaml
cp /tmp/configmap.yaml kubernetes/apps/kube-system/authentik/app/configmap-new.sops.yaml
sops -e -i kubernetes/apps/kube-system/authentik/app/configmap-new.sops.yaml
mv kubernetes/apps/kube-system/authentik/app/configmap-new.sops.yaml \
   kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml
rm /tmp/configmap.yaml

# 2. If a per-app blueprint file exists, remove it
# rm kubernetes/apps/{namespace}/{app}/app/authentik-blueprint.yaml  # only if present

# 3. Remove the SecurityPolicy that invoked the outpost
# 4. Remove the /outpost.goauthentik.io callback HTTPRoute and the ReferenceGrant
# 5. Commit and push
```

### Decommissioning forward-auth on an app that stays routed

Removing only the forward-auth (the `SecurityPolicy` extAuth, outpost provider and
callback route) while the app keeps a public route has one more mandatory step.
Once the outpost is gone **nothing overwrites the `X-authentik-*` request
headers any more**, so a client can send them itself. Any app that keys per-client
limits or log users on `X-authentik-username` (the-ninth-banner `clientKey()`,
fix `0b3b7af6`) becomes client-forgeable: a public client rotates the header to
dodge limits and forges the `user` log field.

On EVERY public route (main route and any callback/extra routes) of that app, add
a `RequestHeaderModifier` filter on each rule:

```yaml
filters:
  - type: RequestHeaderModifier
    requestHeaderModifier:
      remove:
        - X-Authentik-Username
        - X-Authentik-Groups
        - X-Authentik-Email
        - X-Authentik-Name
        - X-Authentik-Uid
```

Verify against the live route (`kubectl get httproute -A -o yaml`, all five
names present on every rule), then send a request with a forged header and
confirm the app does not see it. Route-authoring rules:
`docs/sops/gateway-api-httproute.md` (§4.3 forward-auth apps).

---

## Upgrading Authentik

A server version bump is **three coordinated changes**, not one. Doing only the
first takes the whole auth plane down.

### 1. Move all THREE version strings in one commit

In `kubernetes/apps/kube-system/authentik/app/helmrelease.yaml`:

| What | Where |
|---|---|
| chart version | `spec.chart.spec.version` |
| server init image | `server.initContainers[patch-session-settings].image` |
| worker init image | `worker.initContainers[patch-session-settings].image` |

The two `patch-session-settings` init containers copy `settings.py` **out of
their own image** and mount it over the main container. If they stay on the old
tag while the chart moves, the new server runs an old `settings.py` that imports
modules the new release dropped (2026.5.6 → 2026.8.0 replaced
`drf_orjson_renderer` with `msgspec`) — Django fails at import and **every
server and worker replica crashloops simultaneously**. There is no partial
outage here; SSO is fully down and most of the estate's routing with it.

Pre-flight the new image before committing — a moved path fails the `cp` and
blocks startup just as hard, and a renamed setting makes the `sed` silently
no-op:

```bash
mise exec -- kubectl run ak-preflight --rm -i --restart=Never -n kube-system \
  --image=ghcr.io/goauthentik/server:<NEW_TAG> --command -- sh -c '
  test -f /authentik/root/settings.py && echo settings.py OK
  grep -c "SESSION_EXPIRE_AT_BROWSER_CLOSE = True" /authentik/root/settings.py'
```

### 2. Managed outposts do NOT follow the server

A server upgrade leaves every managed proxy outpost pinned at the **old** image.
They must be pushed:

> **DO NOT RUN THE `KubernetesController(...).up()` LOOP ON 2026.8.2.**
> It is destructive. Verified on 2026-09-12 against `homepage-forward-auth`:
> `up()` **deleted** `svc/ak-outpost-homepage-forward-auth`, then failed to
> recreate it — it renders the Service with an empty port list and the API
> rejects it (`422 Service "..." is invalid: spec.ports: Required value`) — and
> it stripped `ports` from the Deployment. The **image bump still lands**, so
> the run looks partially successful while the app's
> `/outpost.goauthentik.io/*` sign-in path is left pointing at a Service that no
> longer exists. Only the single tested outpost broke; **the `for o in
> Outpost.objects.all()` loop as previously written here would have deleted all
> 12 forward-auth Services in one pass and taken cluster-wide SSO down.**
> The old procedure is kept below, commented, purely so this failure is
> recognisable — do not uncomment it without re-testing on ONE outpost first.
>
> ```bash
> # DESTRUCTIVE ON 2026.8.2 — see above.
> # for o in Outpost.objects.all():
> #     KubernetesController(o, o.service_connection).up()
> ```

**Use this instead — bump the image directly, one outpost at a time:**

```bash
# Do ONE first and verify it before touching the rest.
mise exec -- kubectl set image -n kube-system \
  deploy/ak-outpost-<app>-forward-auth \
  proxy=ghcr.io/goauthentik/proxy:<NEW_TAG>

mise exec -- kubectl rollout status -n kube-system deploy/ak-outpost-<app>-forward-auth
mise exec -- kubectl get svc,endpoints -n kube-system ak-outpost-<app>-forward-auth
```

This touches **only** the Deployment's image and never invokes the controller's
Service rendering, so the failure above cannot occur. It does not fight the
controller either: the controller derives the outpost image from the server
version, so once the server is on `<NEW_TAG>` a later reconcile converges on the
same tag rather than reverting it.

These Deployments and Services are created by authentik's outpost controller and
exist in **no git repo**, so `kubectl` is the correct path here — this is not a
GitOps bypass. Rollback is the same command with the previous tag.

**NEVER `kubectl delete` an outpost Deployment** to force a bump — that is the
documented way to break it.

Still true, and still benign:

- A bulk `o.save()` alone may enqueue controller tasks that finish `exc: null`
  and change nothing.
- The controller runs as `kube-system:default`, which lacks `get secrets`, so a
  reconcile aborts at the Secret comparison with `ControllerException (403)`.
  (Granting that RBAC is an open improvement.)

**Open question, deliberately unresolved.** The *background* `outpost_controller`
task logged no error at all through the 2026.8.2 upgrade (`exc: null`, zero
error/warning lines in either worker pod) — the 422 came from the **manual**
`ak shell` path. Whether the controller reproduces the portless-Service bug on
its own next reconcile is **untested**. Until someone establishes that, treat any
outpost save or config change as capable of deleting that outpost's Service, and
check `kubectl get svc -n kube-system | grep ak-outpost` afterwards.

If a Service does get deleted, recreate it by copying an intact sibling's spec —
`selector` must match the Deployment's `spec.selector.matchLabels` exactly, and
ports are `9000` (http) and `9443` (https), both `targetPort` numeric.

### 3. Verify — and verify the right things

```bash
# every pod on the new tag AND ready (checking readyReplicas alone is NOT enough:
# it counts old-ReplicaSet pods and will report a completed rollout that has not happened)
mise exec -- kubectl get pods -n kube-system -l app.kubernetes.io/instance=authentik \
  -o custom-columns='NAME:.metadata.name,IMAGE:.spec.containers[0].image,READY:.status.containerStatuses[0].ready'

# outposts: ask the SERVER what version each one reports back over its websocket,
# rather than trusting pod readiness
mise exec -- kubectl exec -n kube-system $POD -c server -- ak shell -c "
from authentik.outposts.models import Outpost, OutpostState
for o in Outpost.objects.all():
    print(o.name, [s.version for s in OutpostState.for_outpost(o)])
"

# OIDC providers kept their grant_types across the upgrade's blueprint re-apply
# (see the grant_types rule above — this is the field an upgrade can silently zero)
```

**Log-scanning traps.** authentik core emits `"level": "warning"` **with a space
after the colon**, and its server/worker value is `warn`, not `warning` — a naive
`"level":"error"` grep returns a meaningless zero. Since 2026.8 the proxy outpost
is a **Rust rewrite** with a completely different JSON schema
(`filename`/`line_number`/`spans`/`target`) and its own level vocabulary, so
parse structurally per-format rather than grepping for the old strings. The Rust
outpost also logs a benign `error` ("failed to detect a forward URL from
nginx") for any request lacking `X-Forwarded-*` headers — including your own
`curl` probes.

### 4. Upstream blueprints re-apply on the bump — verify the re-apply, not just the pods

Since the ConfigMap moved to `/blueprints/cberg` (2026-09-23) the image's
`default/`, `system/` and `migrations/` blueprints are discovered and re-applied
whenever their bytes change — which is every image bump. That is the point (it is
how upstream ships flow/mapping fixes), and it is also the moment any field we
were relying on being "left alone" gets reset. After the pods are on the new tag,
run the four checks under "Verification after the rollout" in "Blueprint directory
layout": every `BlueprintInstance` row `successful` with `default/` and `system/`
rows freshly `last_applied`, zero Ingress objects and every outpost still
`kubernetes_disabled_components: ['ingress']`, login-flow orders `[10, 15, 20, 30, 100]`,
and a real browser login. Read the upstream release notes for blueprint changes
under `blueprints/default` before the bump — a renamed stage identifier there is
what would make one of our `!Find` references start failing.
Then re-apply `cberg/mfa-recovery-blueprint.yaml` once: upstream re-declares
`token_count: 6` on the static setup stage (see "Email, recovery and MFA").

## Blueprint Reference: DO's and DON'Ts

### ✅ DO

- Use hardcoded flow UUIDs (not slug names)
- Use `!KeyOf` for cross-entry references
- Use SOPS-encrypted ConfigMap for actual domain values
- Include `service_connection` for Kubernetes outposts
- Create a dedicated outpost per application

### ❌ DON'T

- Use UI for any Authentik configuration
- Use slug names for flow references (will fail)
- Use string names for provider references (use `!KeyOf`)
- Use Flux substitution in ConfigMap data fields (doesn't work)
- Omit `service_connection` from outposts
- Bind to the embedded outpost
- Re-declare a field of an upstream-managed object (default flows, stages, brand,
  managed mappings) — it is overwritten on the next image bump with no signal.
  Add objects instead (see "Blueprint directory layout")

---

## Blueprint Entry Checklist

Before deploying a new Authentik integration, verify:

1. Proxy Provider
   - Uses flow UUIDs, not slug names
   - `external_host` is an actual domain value (stored in SOPS ConfigMap)
   - `internal_host` points to the correct in-cluster service and port
   - No `grant_types` entry needed — Authentik rewrites them on every save
     (OIDC providers are the ones that require it; see "Rules & gotchas")
2. Application
   - Uses `provider: !KeyOf <provider-id>` (not a string name)
   - Launch URL and icon URL use actual domain values
3. Outpost
   - Uses `providers: [!KeyOf <provider-id>]`
   - Includes `service_connection: "162f6c4f-053d-4a1a-9aa6-d8e590c49d70"`
   - Sets `kubernetes_namespace: kube-system`
   - Sets `kubernetes_disabled_components: [ingress]` (REPLACING the existing
     `[]`, not appended alongside it) — otherwise the outpost publishes an
     Ingress that steals the app's hostname
4. Routing
   - App `HTTPRoute` parented to `envoy-internal`/`envoy-external` in ns `network`, `sectionName: https`
   - Separate, more-specific `HTTPRoute` for `/outpost.goauthentik.io` backed by the outpost Service
   - `SecurityPolicy` with `extAuth` targeting the APP route only, `path: /outpost.goauthentik.io/auth/envoy`, `failOpen: false`, and `headersToExtAuth` containing `cookie` (without it every request 400s)
   - `ReferenceGrant` in `kube-system` for the app namespace
   - `kubectl get ingress -A` returns nothing
5. Verification
   - the `BlueprintInstance` row `cberg/<app>-…yaml` is `successful` (listing in "Blueprint directory layout")
   - `ak-outpost-{app}-forward-auth` deployment and service exist in `kube-system`

---

## Reference Implementations

The separate `authentik-outpost-ingress.yaml` files these entries used to point
at **no longer exist** — the callback is now a second HTTPRoute inside each
app's `httproute.yaml`, alongside the app route and the `SecurityPolicy`.

- Homepage — the fullest `forward_single` example, all three objects in one file:
  - `kubernetes/apps/default/homepage/app/httproute.yaml`
- Frigate NVR (blueprint in central ConfigMap only):
  - `kubernetes/apps/home-automation/frigate-nvr/app/httproute.yaml`
- phpMyAdmin (blueprint in central ConfigMap only):
  - `kubernetes/apps/databases/phpmyadmin/app/httproute.yaml`
- Uptime Kuma — the ONLY `mode: proxy` provider; both rules point at the
  outpost Service, not at the app:
  - `kubernetes/apps/monitoring/uptime-kuma/app/httproute.yaml`
- Longhorn (blueprint in central ConfigMap only — under the
  `longhorn-forward-auth-blueprint.yaml` key):
  - `kubernetes/apps/storage/longhorn/app/httproute.yaml`
- ReferenceGrants for every app's cross-namespace outpost backend:
  - `kubernetes/apps/kube-system/authentik/app/referencegrants.yaml`

For all apps: blueprint entry is in `kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml`.

---

## Verification Tests

### Test 1: Blueprint Loaded

```bash
POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
  -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
for b in BlueprintInstance.objects.order_by('path'):
    print(f'{b.status:<11} {b.last_applied:%Y-%m-%d %H:%M}  {b.path}')
" 2>/dev/null | grep -v '^{'
```

Expected:
- New/updated blueprint appears in output without load errors.

If failed:
- Decrypt and validate `configmap.sops.yaml` structure and re-apply via GitOps.

### Test 2: Outpost Resources Created

```bash
kubectl get deployment -n kube-system ak-outpost-{app}-forward-auth
kubectl get svc -n kube-system ak-outpost-{app}-forward-auth
```

Expected:
- Deployment and service exist and are `Ready`.

If failed:
- Check Authentik logs for service connection or blueprint reference errors.

---

## Troubleshooting

```bash
# Check blueprints loaded (BlueprintInstance table; see "Blueprint directory layout")
POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
  -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
for b in BlueprintInstance.objects.order_by('path'):
    print(f'{b.status:<11} {b.last_applied:%Y-%m-%d %H:%M}  {b.path}')
" 2>/dev/null | grep -v '^{'

# Authentik server logs
kubectl logs -n kube-system -l app.kubernetes.io/name=authentik --tail=100

# Filter blueprint logs
kubectl logs -n kube-system -l app.kubernetes.io/name=authentik --tail=200 | grep -i blueprint

# Filter outpost logs
kubectl logs -n kube-system -l app.kubernetes.io/name=authentik --tail=200 | grep -i outpost

# Check all outpost deployments
kubectl get deployments -n kube-system -l app.kubernetes.io/managed-by=goauthentik.io

# Check outpost services
kubectl get svc -n kube-system | grep ak-outpost

# Check if outpost service exists for a specific app
kubectl get svc -n kube-system ak-outpost-{app}-forward-auth

# Full outpost resources
kubectl get all -n kube-system -l goauthentik.io/outpost-name={app}-forward-auth
```

### Common Issues

| Issue | Likely Cause | Fix |
|-------|-------------|-----|
| Blueprint not loading | ConfigMap not updated | Verify blueprint in decrypted ConfigMap |
| Outpost deployment not created | Missing `service_connection` | Add `service_connection: "162f6c4f-..."` |
| Auth redirect loop | Callback route missing, or the `SecurityPolicy` also targets the callback route | Add a separate, more-specific `/outpost.goauthentik.io` HTTPRoute; `targetRefs` must list the app route only |
| Host resolves to a dead IP / 404 after a routing change, config looks correct everywhere | Outpost published its own Ingress holding the hostname — in no git repo, no ownerRefs | `kubectl get ingress -A`; set `kubernetes_disabled_components: [ingress]`, then delete the object once (deleting alone does not hold) |
| 401 on auth-url | Wrong outpost service name | Check `ak-outpost-{app}-forward-auth.kube-system.svc.cluster.local` |
| Blueprint fails with UUID error | Using slug instead of UUID | Replace slug with UUID in blueprint |
| One `BlueprintInstance` stuck at `error` right after a blueprint commit, all its objects exist and work | Parallel applies (per-worker file watcher + Reloader rollout) deadlocked; hash already stored, so discovery never retries | One targeted re-apply after the rollout settles — see "A blueprint change can leave its row stuck in `error`". Never another ConfigMap edit |

---

## Diagnose Examples

### Diagnose Example 1: Redirect Loop After Login

```bash
kubectl get httproute -n {namespace} -o yaml | rg "outpost.goauthentik.io|hostnames|sectionName"
kubectl get securitypolicy -n {namespace} -o yaml | rg "targetRefs|path:|failOpen" -A2
kubectl get svc -n kube-system ak-outpost-{app}-forward-auth
```

Expected:
- A separate, more-specific `/outpost.goauthentik.io` route exists, and the
  `SecurityPolicy` targets the APP route ONLY. Targeting the callback route too
  makes the callback require the auth it is meant to establish — that is the
  redirect loop.
- `path` is `/auth/envoy`, not `/auth/nginx` (the nginx variant 500s here).

If unclear:
- Check outpost logs with `kubectl logs -n kube-system -l app.kubernetes.io/name=authentik --tail=200 | grep -i outpost`.

### Diagnose Example 2: Blueprint Applies But No Outpost Deployment

```bash
kubectl logs -n kube-system -l app.kubernetes.io/name=authentik --tail=200 | grep -Ei "blueprint|service_connection|error"
```

Expected:
- No errors for missing `service_connection` or invalid references.

If unclear:
- Verify `service_connection` UUID and `!KeyOf` references in blueprint.

---

## Health Check

```bash
POD=$(kubectl get pod -n kube-system -l app.kubernetes.io/component=worker \
  -o jsonpath='{.items[0].metadata.name}')
kubectl exec -n kube-system $POD -c worker -- ak shell -c "
from authentik.blueprints.models import BlueprintInstance
for b in BlueprintInstance.objects.order_by('path'):
    print(f'{b.status:<11} {b.last_applied:%Y-%m-%d %H:%M}  {b.path}')
" 2>/dev/null | grep -v '^{'
kubectl get deployments -n kube-system -l app.kubernetes.io/managed-by=goauthentik.io
kubectl get svc -n kube-system | grep ak-outpost
```

Expected:
- Blueprints load cleanly and expected outpost resources remain healthy.

### Outpost websocket disconnects — the alert contract

The contract for `AuthentikOutpostDisconnected` existed only as comments inside
`kubernetes/apps/monitoring/kube-prometheus-stack/app/authentik-alerts.yaml`.
Summarised here so a responder does not have to re-derive it at 05:00:

- **Brief dips are EXPECTED and are not an auth outage.** Outposts drop their
  websocket to the server and reconnect on their own. Re-measured 2026-09-12:
  each dip is now **roughly 5 minutes (~300 s)** because the outpost's reconnect
  backoff has saturated at its 300 s cap — the dip length is set by the backoff
  cap, not by how long the underlying fault lasts. Both the embedded outpost and
  the Kubernetes forward-auth outposts flap (homepage logged 7 reconnect/7
  connect cycles over 6 h; longhorn 8/8). The earlier 2026-08-20 measurement
  (30–270 s dips, confined to the embedded outpost) **no longer holds** — do not
  reason from it.
- **`for: 20m` is the threshold, and it is a measured floor, not a round
  number.** `2m` sat inside the noise band and paged CRITICAL three times in two
  hours for zero impact; `10m` was then cleared by two consecutive ~300 s dips
  and paged again on 2026-09-12. **20 m sits above two full backoff cycles** and
  still pages on a genuinely sustained disconnect.
- **Impact bound, measured rather than assumed:** only the config PUSH channel
  rides the websocket. The outpost keeps serving over HTTP throughout — a
  homepage config refresh completed mid-drop. The alert description's "may be
  inaccessible" overstates this particular failure mode.
- **Root cause is NOT identified.** The threshold was raised above the measured
  noise floor; nothing explains the churn. Tracked as F-bd54183f. Ruled out with
  evidence rather than reasoning: the Postgres cutover, the `authentik_host`
  change, DB resource pressure, channels-table growth, a config rewrite loop,
  and the backchannel hypothesis — every outpost already resolves
  `AUTHENTIK_HOST` to the in-cluster Service, byte-identical on flapping and
  quiet outposts alike, so configuration is not the differentiator.
- **The embedded outpost is the loudest and currently has NO providers
  attached**, so a disconnect there affects nothing. Check the provider list
  before treating an embedded-outpost alert as an access outage.

#### The paired `absent()` guard is mandatory, not optional

`authentik_outpost_connection == 0` can only fire on a series that still
EXISTS. If authentik-server stops exporting outpost metrics entirely, the
disconnect rule goes quiet and **reads as healthy**: a rule whose expression
matches no series sits at `state=inactive` forever, which is indistinguishable
from "nothing is wrong". A *dead* outpost stops exporting its series altogether,
so `== 0` never catches that case at all — absence needs its own rule. That is
`AuthentikOutpostMetricsAbsent` (`absent(authentik_outpost_connection)`,
`for: 10m`), and the same pairing is required for any future `== 0` or
threshold rule added to this file.

`absent()` was chosen over a per-outpost count-drop check deliberately: a
count-drop rule also fires every time an outpost is intentionally removed or
rolls during a chart bump, and no measured baseline exists to set that threshold
honestly. Per-outpost vanish detection is follow-up on F-bd54183f, not shipped
unmeasured.

**Do not "improve" the guard by gating it on the scrape target being up:**

```promql
# PERMANENTLY INERT — never write this
absent(authentik_outpost_connection) and up{job="..."} == 1
```

`absent()` on a selector with no equality matchers emits a sample with an EMPTY
label set, so `and` against a vector carrying `job`/`instance` labels matches
nothing and returns zero samples *even when the metric genuinely is missing*. If
a gate is ever wanted it MUST be `and on() up{...} == 1`. The same trap, in the
same wording, is recorded on `AragPushMetricMissing` in `macos-apps-alerts.yaml`.

Both rules also depend on the PrometheusRule carrying the
`release: kube-prometheus-stack` label. Without it the file is never loaded and
neither rule exists at all — with no error raised anywhere.

#### Verify the contract is armed (not merely written)

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 \
  >/dev/null 2>&1 & PF=$!; sleep 3

# 1. the series exists at all — if this is empty, the disconnect rule is BLIND
curl -s --get http://localhost:9090/api/v1/query \
  --data-urlencode 'query=count(authentik_outpost_connection)'

# 2. anything actually disconnected right now
curl -s --get http://localhost:9090/api/v1/query \
  --data-urlencode 'query=authentik_outpost_connection == 0'

# 3. both rules are LOADED and armed
curl -s http://localhost:9090/api/v1/rules | python3 -c "
import sys, json
for g in json.load(sys.stdin)['data']['groups']:
    for r in g['rules']:
        if r.get('name', '').startswith('AuthentikOutpost'):
            print(f\"{r['name']:<34} state={r['state']:<9} for={r['duration']}s health={r['health']}\")"

kill $PF 2>/dev/null
```

Expected (measured live 2026-09-22): step 1 returns **15 series** of
`authentik_outpost_connection` spanning **13 outpost names** (12 forward-auth
outposts plus `authentik Embedded Outpost`); step 2 returns **nothing**; step 3
lists `AuthentikOutpostDisconnected` at `for=1200s` and
`AuthentikOutpostMetricsAbsent` at `for=600s`, both `state=inactive health=ok`.

A rule **missing** from step 3 is not loaded (check the `release` label above);
a rule present with `health != ok` is loaded but erroring. Note the reading
order that the whole contract turns on: **`state=inactive` is good news only
when step 1 returned a non-zero count.** Inactive with zero series is an inert
rule wearing a healthy badge.

---

## Security Check

```bash
# Auth blueprint source remains encrypted
head -20 kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml | rg "sops:"

# Check no plaintext auth secrets accidentally committed
rg -n --glob '*.yaml' 'client_secret|password|token' kubernetes/apps/kube-system/authentik kubernetes/apps/*/*/app | head -40
```

Expected:
- Secrets stay SOPS-encrypted and no plaintext credentials are introduced.

---

## Rollback Plan

```bash
# Roll back the blueprint/config changes by reverting commit(s)
git log -- kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml
git revert <commit-sha>
git push
```

Rollback validation:
- Re-run `Verification Tests`.
