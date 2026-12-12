# SOP: Home Assistant post-update / post-restart checklist

> Description: Mandatory checks after ANY Home Assistant restart, image update,
> or Talos rolling reboot that recreates the HA pod. Institutionalizes the
> 2026-08-02 certifi/EBUSY incident, the recurring HmIP cloud-session wedge, and
> the custom-code regression surface that core version bumps can silently break.
> Version: `2026.12.12`
> Last Updated: `2026-12-12`
> Owner: `sre`

---

## 1) Description

Home Assistant re-installs custom-integration requirements with pip/uv on
**every boot**. (Since 2026.11.0 HACS no longer exists as a custom component: core
replaced it with the built-in **Marketplace**, see Step 7. The custom integrations
it installed are unchanged and still reinstall their requirements at boot.) That makes each restart — planned image bump, Talos rolling
reboot, or crash — a fresh chance for boot-time breakage that a green pod status
does NOT catch (`1/1 Running` with four integrations failed is a real, observed
state). This SOP is the checklist to run after any event that recreates the HA
pod, plus the extra regression list for **core version bumps**.

- Scope: `home-automation/home-assistant`
- Prerequisites: repo `/Users/mu/code/cberg-home-nextgen`, `mise` tooling; an HA
  long-lived token for API checks (env-provided, never committed)
- Related SOPs: `docs/sops/home-assistant-certifi-ca-trust.md` (TLS/certifi
  pattern), `docs/sops/zigbee2mqtt.md` (Z2M device triage)

---

## 2) Overview

| Check | Canary | Failure mode it catches |
|-------|--------|-------------------------|
| 1. Boot requirements install | custom integrations `alexa_devices`, `dirigera_platform`, `dwd_weather`, `custom_conversation` | pip/uv failures at boot (e.g. certifi EBUSY 2026-08-02) — all four fail setup on every boot |
| 2. certifi/site-packages rule | init `certifi-patch` log + no site-packages mounts | Mount over `site-packages` blocking runtime pip upgrades |
| 3. HmIP cloud session | `homematicip_cloud` entities available ≤ 15 min post-boot | HA restart wedges the eQ-3 cloud session (HA core bug #155194) |
| 4. Alexa shopping/to-do sync | `todo/get_items` + add/remove round-trip on the two `alexa_devices` todo entities | custom `alexa_devices` silently not syncing after a boot-time requirements failure |
| 5. Custom-code regression (version bumps) | custom_sentences, packages, scripts, prompts, automations, dashboards | Core schema/behaviour changes silently disabling local customizations |
| 6. Z2M `unavailable` triage | Z2M logs + database `lastSeen` | Misreading a sleeping battery device as dead (July 2026 valve lesson) |
| 7. Marketplace (HACS replacement, 2026.11.0+) | exactly 1 `marketplace` config entry, 0 `hacs`, 21 dashboard resources under `/local/community` serving JS | Half-finished HACS takeover, dashboard cards 404 after the `/hacsfiles` to `/local/community` rewrite |
| 8. Temporary library patches (removal canary) | init `certifi-patch` log line `fcm padding patch self-test: APPLIED`, HA log `LOCAL PATCH ACTIVE` / `LOCAL PATCH SKIPPED` | A local patch silently outliving the upstream fix, or no longer applying after an image bump |
| 9. Voice link (MANDATORY, enforced) | `runbooks/lib/ha-voice-link-gate.py run --apply` 6.5 min after the start; the four custom-firmware satellites in `runbooks/ha-voice-link.yaml` | ESPHome startup race (core issue #192815, fix PR #192812 unmerged): satellite looks `idle` but refuses every wake |

---

## 3) Blueprints

N/A — this SOP is a checklist; manifests live in
`kubernetes/apps/home-automation/home-assistant/app/` and the TLS/certifi
pattern is specified in `docs/sops/home-assistant-certifi-ca-trust.md`.

---

## 4) Operational Instructions

Run top-to-bottom after ANY HA pod recreation. Step 5 applies only to core
version bumps. Step 9 (voice link) is MANDATORY after every Home Assistant start
and is enforced in code for plans and the auto-update lane.

### Step 1 — boot requirements install (ALWAYS)

Custom integrations pip-install their requirements at boot; they are the
canary for boot-time package breakage.

```bash
POD=$(mise exec -- kubectl get pods -n home-automation -l app.kubernetes.io/name=home-assistant \
  --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
# Read the log from the pod's startTime, NOT --since=15m (a relative window can
# roll past the restart, or begin after the failures were logged):
START=$(mise exec -- kubectl get pod -n home-automation "$POD" -o jsonpath='{.status.startTime}')
mise exec -- kubectl logs -n home-automation "$POD" -c app --since-time="$START" > /tmp/ha-pod.log
# CONTROL first: a log shorter than ~1000 lines was rotated past the restart or is empty,
# and a clean grep on it proves nothing:
wc -l < /tmp/ha-pod.log
# No output = healthy (case-insensitive; the log carries ANSI colour codes, which do not
# affect these patterns). Upstream shapes: "Setup failed for custom integration 'x'",
# "Error setting up entry ... for x", "Migration handler not found for entry":
grep -iE "Unable to install package|Resource busy|os error 16|Setup failed for|Error setting up|Migration handler not found" /tmp/ha-pod.log
```

The pod log is the Home Assistant log. `hactl get error-log` is NOT: it is a small
helper payload (`unavailable_entities` full list plus a few logbook-filtered
`recent_errors`), so a clean read there says nothing about setup failures. When you
need a pass/fail gate rather than a look, use the dry-tested form in
`runbooks/maintenance/plans/home-assistant-2026.10.1.md` section 4.3 (size control plus
a new-ERROR-signature diff against the pre-roll log).

Then confirm the four canary config entries reach `loaded` (via
`/api/config/config_entries/entry` with an HA token, or the ha-agent):
`alexa_devices`, `dirigera_platform`, `dwd_weather`, `custom_conversation`.
Also scan the pod log above for anything new (not `hactl get error-log`).

### Step 2 — certifi / site-packages hard rule (ALWAYS)

**Never subPath-mount anything over files in `site-packages`.** pip/uv replaces
files by atomic rename; a rename over a mounted file fails with EBUSY
(os error 16) and cascades into requirements failures for every integration
whose chain pulls the mounted package (this is exactly what certifi `2026.7.22`
triggered on 2026-08-02).

The patched CA bundle (base certifi + **DigiCert Global Root CA** — the legacy
2006 root that new certifi/Alpine dropped but which `api.wyzecam.com`'s chain
still terminates at, so the `wyzeapi` integration needs it) must stay at the
**neutral path** `/patched-ca/cacert.pem`, wired via `SSL_CERT_FILE` +
`REQUESTS_CA_BUNDLE` env plus the `certifi.where()` shim. Full pattern and
rationale: `docs/sops/home-assistant-certifi-ca-trust.md`.

```bash
mise exec -- kubectl logs -n home-automation "$POD" -c certifi-patch   # expect "... redirected OK"
mise exec -- kubectl exec -n home-automation "$POD" -c app -- sh -c \
  'mount | grep -c site-packages'                                     # expect 0
```

### Step 3 — HmIP cloud session (ALWAYS)

HA restarts tend to wedge the HomematicIP (eQ-3) cloud session — HA core bug
#155194. The self-heal automation `automation.hmip_cloud_session_self_heal`
handles it by reloading config entry `01JRZY6QRWHRW34RP7ZPASGKTS`; do not fix
by hand first.

Within ~15 min of boot, verify (template API or ha-agent):

- `integration_entities('homematicip_cloud')` → 0 unavailable
- `input_boolean.hmip_sustained_outage` is `off`
- If entities are still unavailable after 15 min AND the self-heal
  `last_triggered` is stale, only then investigate (entry reload is the fix; the
  automation should have done it).

### Step 4 — Alexa shopping / to-do list sync (ALWAYS)

`alexa_devices` is a custom component and is one of the Step 1 canaries — it has
broken at boot before (certifi / requirements failures). A loaded config entry
alone does not prove the lists still sync. It exposes **two** todo entities per
Amazon account:

| Entity | List | `unique_id` suffix (base64-decoded) |
|--------|------|-------------------------------------|
| `todo.<alexa_account>` | Alexa **Shopping List** | `-SHOPPING_ITEM` |
| `todo.<alexa_account>_2` | Alexa **To-Do list** | `-TASK` |

> **The `_2` entity is NOT a stale duplicate.** It is a genuinely separate list
> and must never be purged as registry dust — it was nearly misclassified during
> the 2026-08-02 Alexa ghost cleanup. Tell the two apart by base64-decoding the
> `unique_id` suffix, never by the entity-id number.

Quick read check (HA token; `POST`, `return_response` is required):

```
POST /api/services/todo/get_items?return_response
{"entity_id": "todo.<alexa_account>"}
```

Expect items returned, the `alexa_devices` config entry `loaded` (Step 1), and
no `alexa` errors in the pod log (`--since-time` from the pod startTime, Step 1).

Definitive round-trip test (verified working 2026-08-03) — the only check that
proves the Amazon side rather than a local cache:

1. `todo/add_item` a throwaway item, e.g. `ZZ HA sync test (ignore)`.
2. Confirm the entity's item count increments.
3. `todo/get_items`, read the **stored** summary back, then `todo/remove_item`
   using that exact string (or the item `uid`).

> GOTCHA: Amazon **normalizes** the item text — `ZZ HA sync test (ignore)` is
> stored as `Zz ha sync test (ignore)` (sentence case). `todo/remove_item`
> matching on the string you *sent* fails with HTTP 500. Always remove using the
> stored summary/uid. The normalization is itself positive proof of a real
> Amazon round-trip.

CAVEAT: `alexa_devices` entities can sit frozen at the boot timestamp with no
state changes for days when the house is empty/idle. That is NOT evidence of a
broken coordinator — judge health with the round-trip test, never with history
freshness.

#### Also check: the Mealie shopping-list sync writes here

Since 2026-08-24 the `mealie-shopping-sync` CronJob (`office` namespace, every
5 min) pushes Mealie shopping-list items onto the Alexa **Shopping List** entity.
It is the only automated writer to that list, so an HA change that breaks the
todo services breaks meal planning too — and silently, because the job's own
health looks fine while nothing arrives.

```bash
kubectl -n office create job ha-sync-check --from=cronjob/mealie-shopping-sync
kubectl -n office logs job/ha-sync-check          # must print the HA item count
kubectl -n office delete job ha-sync-check
```

A run that reports `home assistant list holds 0 item(s)` against a list you know
is non-empty means `todo/get_items` is returning nothing — the same failure Step 4
tests for, seen from the other side.

The job is **add-only** by design and never deletes from the list, precisely
because of the normalization gotcha above: removal has to match the stored
summary or uid, and the list is shared with voice input where a wrong delete
would destroy something a person added by speaking.

### Step 5 — custom-code regression list (CORE VERSION BUMPS)

Spot-check after any `ghcr.io/home-assistant/home-assistant` version bump
(minor or major — patch bumps at your discretion):

| Area | Location | What breaks |
|------|----------|-------------|
| Custom sentences | `/config/custom_sentences/{en,de}/` | HassGetState intent overrides + response templates vs. new core intent schemas |
| Packages | `/config/packages/vacation_ai.yaml` (shell_commands), `/config/packages/central_water_daily.yaml` (utility_meter) | Schema validation changes drop the whole package silently |
| AI vision scripts | `/config/scripts/ai_person_check*.py` (Ollama gemma vision) | Python/API drift in the container runtime |
| custom_conversation options | Config-entry options — `instructions_prompt` carries a household-specific fact | Re-setup/migration resets options; the prompt must survive |
| Runtime automations | Vacation stack incl. the hmip self-heal pair (`hmip_cloud_session_self_heal` + `hmip_sustained_outage_alert`), kids AI-gate in `vacation_motion_ai_assessment` | Trigger/condition schema changes disable automations |
| Dashboards | `/vacation-mode` | Card/resource deprecations |

Deep regression is the **ha-agent**'s job — dispatch it after any core bump;
this table is the minimum spot-check list.

### Step 6 — Z2M `unavailable` triage rule (WHEN APPLICABLE)

HA `unavailable` on a Zigbee2MQTT **battery** device does NOT mean the device is
dead — sleepy end devices check in rarely. Before concluding hardware failure:
check Z2M `/data/log/` and the Z2M `database.db` `lastSeen` for the device
(July 2026 valve lesson). Escalate to `docs/sops/zigbee2mqtt.md` /
zigbee-agent only if `lastSeen` is genuinely stale.

### Step 7 — Marketplace takeover (2026.11.0 and later)

Since 2026.11.0 core migrates HACS into the built-in Marketplace on first boot
(forward-only): the `hacs` config entry becomes `marketplace`, its entity and
device registry rows are re-platformed, `custom_components/hacs` and
`.storage/hacs.*` are deleted, and dashboard resources move from `/hacsfiles` to
`/local/community`. The first live run (2026-11-06) adopted 108 entities, 54
devices and 21 dashboard resources. Check after every restart that it held:

- config entries: exactly 1 `marketplace`, 0 `hacs`
- no entity-registry rows left on platform `hacs`
- every dashboard resource URL is under `/local/community` and serves JavaScript
- `.storage/marketplace.repositories` exists and `custom_components/hacs` is gone
- the `update.hacs_update` entity is gone (expected, not a loss)

One manual step: the first use of the Marketplace UI shows a risk notice an admin
must accept (Settings > Marketplace) before install or update works. Core does not
accept it for you. The migration bumped a few other config entries forward-only
(matter, mcp_server, met, openai_conversation, overkiz), so a git revert alone does
not roll the version back: restore the pre-change `/config` backup (Section 11).

### Step 8 — temporary library patches: removal canary (ALWAYS)

Local Python patches ride the certifi shim: a module in the
`home-assistant-extra-ca` ConfigMap is copied to `/patched-ca` by the
`certifi-patch` init and imported by `sitecustomize.py`. Each one applies only if
the library version + file sha256 match what was patched, and logs loudly
otherwise. Active patches:

| Patch | Library | Why | Remove when |
|-------|---------|-----|-------------|
| `fcm_padding_patch.py` (2026-12-06) | `firebase-messaging` 0.4.5 (`fcmpushclient.py`) | Ring push (dings, motion) dead: new web-push headers carry extra params and unpadded base64, so the first push raises `Incorrect padding` and the FCM client shuts down | firebase-messaging > 0.4.5 with upstream PR sdb9696/firebase-messaging#48 (issues #50, #44; python-ring-doorbell#570; home-assistant/core#179149) ships in the HA image |

```bash
cd /Users/mu/code/cberg-home-nextgen
POD=$(mise exec -- kubectl -n home-automation get pod -l app.kubernetes.io/name=home-assistant -o name | head -1)
# Init self-test: APPLIED = patch matches the image; SKIPPED = library changed
mise exec -- kubectl -n home-automation logs "$POD" -c certifi-patch | grep 'fcm padding'
# Installed version (anything other than 0.4.5 means: check upstream, then remove)
mise exec -- kubectl -n home-automation exec "$POD" -c app -- pip show firebase-messaging | head -2
# Runtime: exactly one of these after the Ring integration loads, and no
# "Incorrect padding" after "Successfully logged in to MCS endpoint"
mise exec -- kubectl -n home-automation logs "$POD" -c app | grep -E 'LOCAL PATCH|Incorrect padding|logged in to MCS'
```

- `APPLIED` + `LOCAL PATCH ACTIVE`: still needed, keep.
- `SKIPPED` / `LOCAL PATCH SKIPPED`: the library changed. Check the upstream
  links; if fixed, remove the patch (the ConfigMap key, the import block in
  `sitecustomize.py`, the cp/self-test lines in `helmrelease.yaml`, this table
  row). If still broken, re-port the fix against the new file and update the
  pinned version + sha256.
- Removal is safe at any time: the import in `sitecustomize.py` swallows a
  missing module, so a half-removed patch degrades to stock behaviour.

### Step 9 — voice link (ALWAYS, MANDATORY; owner decision 2026-12-12)

Home Assistant may be updated unattended, but every HA update plan, and every
other planned action that restarts HA core or its pod (a node reboot included),
carries this step. A known ESPHome startup race (home-assistant/core issue
#192815, fix PR #192812 unmerged) leaves a voice satellite looking `idle` while
the device refuses every wake. **Entity state is not proof.** The failure only
shows about 5 minutes after the devices list their entities, so nothing is
judged earlier than 6.5 minutes after the start.

The gate `runbooks/lib/ha-voice-link-gate.py` does the whole step; the devices
and their restart buttons are in `runbooks/ha-voice-link.yaml` (entity ids
only). It is a dry run unless `--apply` is given.

1. **CHECK** each satellite, strongest proof first: (a) the Mac-side voice-link
   check (`<key>=ok(yes)` / `no-link(...)`, outside this repo, path in the
   config; run for a fresh reading, else its launchd log); (b) the HA log since
   that start, ANSI stripped: `has already been setup` for
   `esphome.assist_satellite` or `without awaiting async_forward_entry_setups`
   for an esphome entry names the affected config entry. A (b) hit means no
   link, whatever (a) says.
2. **REPAIR** only the affected device: press its `button.<prefix>_restart`
   (restarts the device's daemon, 5-10 s, also briefly interrupts its Bluetooth
   proxy). Owner-authorized for this step only, and the gate refuses any other
   entity. Wait, re-check with POSITIVE proof (a) only (the old log lines stay in
   the log, so the log cannot prove a repair). At most 2 presses per device.
   **Never restart HA core as the repair: that recreates the race.**
3. **ROLL BACK** when a device still has no link (exit 1): run the plan's normal
   rollback, then run the gate again with `--after-rollback` (the rollback is
   itself a restart and can trigger the same race; there is no second
   rollback). The owner is notified in every case through the plans' alert
   channel (`--notify`: OpenClaw home-operation issue, Telegram fallback).
   **Exit 2 (UNKNOWN: Mac check unavailable and the log unreadable, or a repair
   that could not be proven) => notify, do NOT roll back blindly.**
4. **RECORD** the last stdout line (`HA-VOICE-LINK: <OUTCOME> ...`) in the
   plan's execution record (`autonomy-record.py record --notes`), and keep the
   `--record` JSON with the run notes.

```bash
cd /Users/mu/code/cberg-home-nextgen
# after the restart (MERGED_AT = when the change was pushed; the gate waits for
# the rollout's start, then 6.5 minutes)
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify \
  --not-before "$MERGED_AT" --record /tmp/<plan_id>-voice.json
# exit 0 PASS/REPAIRED -> continue · 1 FAIL -> rollback, then:
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback \
  --not-before "$REVERTED_AT" --record /tmp/<plan_id>-voice-rollback.json
# exit 2 UNKNOWN -> already notified; no rollback on an unknown
```

**What enforces it.**
- Plans: `maintenance-plan.py --validate` reports an ERROR for every live plan
  that restarts HA (component `home-assistant`, a touched HA workload resource,
  `restarts: [home-assistant]`, or `needs_reboot: true`) unless it declares
  `post_apply_gates: [ha-voice-link]` AND its body runs the gate with `--apply`
  after the restart AND with `--after-rollback` in the rollback. Such a plan is
  also never SD-10/SD-11 pre-approved, so it cannot run without an operator GO.
  A plan WITH the step keeps its normal class (HA updates stay in the plan lane).
- Step 0 auto-update (PR lane): `auto-update.py` runs the gate after every merged
  HA bump (bound to the image via `restart_triggers.images`, not to the deny-rule
  order); a FAIL reverts the batch, and after any revert that touched HA it runs
  the gate again with `--after-rollback`.
- Tests: `runbooks/tests/test-ha-voice-link-gate.py`,
  `runbooks/tests/test-ha-voice-link-plan-rule.py`.

---

## 5) Examples

### Example A: routine Talos rolling reboot (no HA version change)

```bash
# Steps 1-4 only; total ~5 min
POD=$(mise exec -- kubectl get pods -n home-automation -l app.kubernetes.io/name=home-assistant \
  --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')
mise exec -- kubectl logs -n home-automation "$POD" -c app --since-time="$START" | grep -ciE "Unable to install|Setup failed|Error setting up" # 0 (START = pod startTime, Step 1)
mise exec -- kubectl logs -n home-automation "$POD" -c certifi-patch                                   # redirected OK
# + config entries loaded, HmIP available, sustained-outage boolean off (Step 1/3)
# + Alexa todo round-trip: add / count++ / remove by STORED summary (Step 4)
# + Step 8: certifi-patch log 'fcm padding patch self-test: APPLIED' (SKIPPED = check upstream, remove)
```

### Example B: HA core version bump (e.g. 2026.7 → 2026.8)

Steps 1–4, then Step 5's full table, then dispatch the ha-agent for deep
custom-code regression. Only mark the bump verified after both report clean.

---

## 6) Verification Tests

### Test 1: no boot-time install failures

```bash
START=$(mise exec -- kubectl get pod -n home-automation "$POD" -o jsonpath='{.status.startTime}')
mise exec -- kubectl logs -n home-automation "$POD" -c app --since-time="$START" \
  | grep -ciE "Unable to install package|Setup failed for|Error setting up"
```

Expected: `0`, with a log of at least ~1000 lines (`| wc -l`, same command without the grep) so a
rotated or empty log cannot read as clean. If not, capture the matching lines from the pod log, see Troubleshooting.

### Test 2: canary config entries loaded

Query `/api/config/config_entries/entry`; `alexa_devices`,
`dirigera_platform`, `dwd_weather`, `custom_conversation` (and `wyzeapi`,
`homematicip_cloud`) all `state=loaded`.

### Test 3: HmIP availability

Template API: `integration_entities('homematicip_cloud') | select('is_state',
'unavailable') | list | length` → `0` within 15 min of boot;
`input_boolean.hmip_sustained_outage` → `off`.

### Test 4: Alexa todo round-trip

`todo/get_items` returns items for both `todo.<alexa_account>` (Shopping List,
`-SHOPPING_ITEM`) and `todo.<alexa_account>_2` (To-Do list, `-TASK`); an
`add_item` increments the count and `remove_item` **by the stored (normalized)
summary or uid** returns the count to baseline. Frozen state timestamps are not
a failure signal.

---

## 7) Troubleshooting

| Symptom | Likely Cause | First Fix |
|---------|--------------|-----------|
| `Unable to install package …: Resource busy (os error 16)` | Something mounted over site-packages again | `docs/sops/home-assistant-certifi-ca-trust.md` HARD RULE — neutral-path pattern |
| Canary entries `setup_retry`/`setup_error` but no install error | Integration-specific breakage (API change, credentials) | Grep the pod log (`--since-time` from pod startTime) for that domain; treat per-integration |
| HmIP unavailable > 15 min, self-heal not triggered | Automation disabled/broken by an update | Verify `automation.hmip_cloud_session_self_heal` is `on`; check its trace; reload entry `01JRZY6QRWHRW34RP7ZPASGKTS` manually only as last resort |
| Custom sentences stop matching after bump | Core intent schema change | Compare against release notes; adjust `/config/custom_sentences/` |
| `todo/remove_item` → HTTP 500 on an item you just added | Amazon normalized the summary to sentence case | `todo/get_items` first, remove by the stored summary or uid (Step 4) |
| Alexa todo entity state frozen at boot timestamp for days | Empty/idle house — no list activity to report | Not a fault; run the Step 4 round-trip instead of judging by history freshness |
| Alexa `_2` todo entity looks like a duplicate | It is the separate To-Do list (`-TASK`) | Never purge it; decode the `unique_id` suffix (Step 4) |
| Z2M battery device `unavailable` | Sleepy device, not dead | Step 6 triage BEFORE replacing hardware |

---

## 8) Diagnose Examples

### Diagnose Example 1: which integration killed which package install

```bash
mise exec -- kubectl logs -n home-automation "$POD" -c app \
  | grep -B1 -A2 "Unable to install package" | head -40
# The "Setup failed for custom integration 'X': Requirements for X not found"
# line names the victim; the "Caused by:" line names the real blocker.
```

### Diagnose Example 2: HmIP wedge vs. real outage

```bash
# Entry state + self-heal trigger time tell the story:
# loaded + entities unavailable + last_triggered recent  -> self-heal ran, wait
# loaded + entities unavailable + last_triggered stale   -> self-heal broken
# setup_retry                                            -> eQ-3 cloud outage (check upstream status)
```

---

## 9) Health Check

```bash
mise exec -- kubectl get pods -n home-automation -l app.kubernetes.io/name=home-assistant
mise exec -- flux get helmreleases -n home-automation home-assistant
# + /api/config returns state RUNNING (with token)
```

---

## 10) Security Check

```bash
# Post-update checks use a long-lived HA token from env (.env / SOPS) — never
# commit it, never echo it. Nothing in this checklist writes to the cluster. The
# only actuation is Step 9's restart-button press, limited to the listed buttons.
grep -rE "Bearer [A-Za-z0-9._-]{20,}" docs/sops/home-assistant-updates.md && echo "LEAK" || echo "OK: no tokens in SOP"
```

---

## 11) Rollback Plan

This SOP is read-only verification. For a failed HA image bump:

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert <bump-sha>
git push   # Flux rolls HA back; then re-run Steps 1-4 of this SOP
```

`git revert` restores only the image. A core bump can rewrite `/config/.storage`
(config-entry migrations are forward-only) and `.HA_VERSION`; if any config entry
`version`/`minor_version` moved, or an entry is `migration_error`, the revert is not
enough and the restore path in the bump's maintenance plan applies (HA backup tar,
which is encrypted and needs its key, or the Longhorn backup of
`home-assistant-config`). To check that a fresh HA backup exists before a bump, use
`find /config/backups -name '*.tar' -mmin -60 -size +1000000k | wc -l` inside the pod
(BusyBox: `ls --time-style` is rejected and `ls | tail` hides the exit status).

---

## 12) References

- `docs/sops/home-assistant-certifi-ca-trust.md` — TLS/certifi neutral-path pattern + EBUSY incident
- `docs/sops/zigbee2mqtt.md` — Z2M device triage
- `kubernetes/apps/home-automation/home-assistant/app/` — manifests
- HA core bug #155194 — HmIP cloud session wedge on restart

---

## Version History

- `2026.12.12`: Added Step 9 and Overview row 9, the mandatory voice-link step
  after every HA start (ESPHome startup race, core issue #192815), with the gate
  `runbooks/lib/ha-voice-link-gate.py` and its enforcement in plan validation,
  pre-approval and the auto-update lane.

- `2026.12.06`: Added Step 8 and Overview row 8, the removal canary for
  temporary library patches. First entry: `fcm_padding_patch.py` (firebase-messaging
  0.4.5 `Incorrect padding`, Ring push dead).

- `2026.11.07`: HACS is gone as of 2026.11.0 (core Marketplace takeover). Added
  Step 7 and Overview row 7; reworded the HACS references in Steps 1 and 4.

- `2026.08.03`: Added Step 4 — Alexa shopping/to-do list sync verification
  (two-entity `-SHOPPING_ITEM` / `-TASK` distinction, the "`_2` is not a
  duplicate" rule from the 2026-08-02 ghost cleanup, the add/remove round-trip
  and Amazon's summary normalization, and the idle-freeze caveat). Renumbered
  the former Steps 4-5.
- `2026.08.02`: Initial SOP — born from the certifi 2026.7.22 EBUSY incident
  (four HACS integrations failing setup every boot), the HmIP restart wedge
  pattern, and the vacation-stack custom-code regression surface.
