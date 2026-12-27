# SOP: maintenance-windows — planning + executing NON-safe updates

> Version: `2026.12.27`
> Last Updated: `2026-12-27`

## 1) Description

The auto-updater (`docs/sops/auto-update.md`) merges SAFE patch/minor updates at
**Step 0 of EVERY maintenance window** — not on the sweep. The sweep is
READ-ONLY: it dry-runs `auto-update.py` (rule 4c) to report what will land next
window, and applies nothing. Everything the auto-updater HOLDS — majors, breaking-despite-patch,
deny-listed components, node-reboot items — is a **non-safe** update that must be
executed deliberately. This SOP is the pipeline that gets those done without
tangling several risky changes together:

```
auto-update HOLDS an update
      │
      ▼
sweep (rule 4d) → upgrade-planner-agent  ── writes one executable plan per update
      │                                     (runbooks/maintenance/plans/<comp>-<tgt>.md)
      ▼
maintenance-window-agent  ── vets plans for INTERFERENCE + SIDE EFFECTS,
      │                       sequences them, operator go/no-go, executes
      ▼
3 scheduled windows — nightly unattended + sat/sun attended (runbooks/maintenance-windows.yaml)
  + the on-demand `now` slot — an attended NOW run of named, approved plans (§4)
```

Three roles, deliberately separated: the **sweep** plans + schedules + reports
(never executes); the **planner** investigates one update and writes a plan
(read-only + one file); the **window agent** vets the whole set for conflicts and
runs the approved sequence (delegating cluster changes to `cberg-agent`).

Related: `docs/sops/auto-update.md`, `docs/sops/application-update.md`,
`docs/sops/talos-upgrade.md`, `docs/sops/storage-safety.md`.

## 2) Overview

- **Schedule:** `runbooks/maintenance-windows.yaml` — **3 windows (reshaped
  2026-08-26, P1.1)**: `nightly` 03:30 daily 90m unattended no-reboot (Step 0
  safe updates now land EVERY night); `sat-attended` 09:00 attended
  no-reboot; `sun-attended` 09:00 attended reboot-capable (sizes since
  2026-12-14: sat 180m / sun 240m, `capacity_risk` 10 each; renamed from
  `sat-early`/`sun-window` in 746eff14, migrated atomically). The 7/week
  schedule this replaces was fictional capacity — four weekday slots never had
  a driving cron, and plans scheduled into them silently never ran. Every
  window now REQUIRES a driving cron (`window-crons.py --check`, asserted
  every sweep) and a `window_runs` row per dated occurrence (asserted every
  sweep). Weekend ids renamed to `sat-attended`/`sun-attended` 2026-08-26, migrated
  atomically with the plans' window refs, both crons, and the live GO records. Daily replaced the 4/week
  aggressive-drain cadence (Tue/Thu/Sat/Sun), which stretched the then-23-plan
  queue to late October; an IDLE window costs nothing — nothing runs unless a
  plan is slotted — so the extra weekday slots are pure optionality. **Daily
  compresses INDEPENDENT work only: it must never be used to collapse a
  deliberate soak** (e.g. `superset-pg-decommission` sits 10 days after the
  cutover on purpose — the old database IS the rollback). **Slot by
  reboot-need, not risk:** Sun is still the only reboot-capable window, so
  reserve it for Talos + app-template churn and push every
  `needs_reboot: false` plan to a weekday or Sat. Each window has a
  `capacity_risk` (risk-weight budget, low1/med2/high3) and an `allow_reboot`
  flag. Times/capacities are editable (git-tracked; bump `version`).
- **On-demand NOW slot (2026-09-15):** a top-level `on_demand:` block in the same
  YAML (id `now`, attended, `allow_reboot: false`, serial, `duration_min: 480`)
  lets the operator run vetted, approved plans immediately instead of waiting
  for their window ("run the X upgrade now"). It is deliberately **not** an entry
  in `windows:`: everything that reads `windows:` asserts a SCHEDULE — cron
  parity (`window-crons.py --check` would demand a cron), per-occurrence
  liveness (`expected_slots` would report it missed every day) and the
  scheduler (`window-scheduler.py` would place work into it). An on-demand slot
  has no schedule, so it can be used but never missed. What does read it:
  `validate_plans` accepts `now:<YYYY-MM-DD>` window refs (no weekday check;
  `est_duration_min` must fit the 480m ceiling; a `needs_reboot` plan may NOT
  carry one), `stuck_window_runs` uses the ceiling for an open `now` row, the
  reconciler's per-slot OVER-TIME / REBOOT / INTERFERENCE / STACKING checks
  (no risk-load budget — the run is operator-chosen and serial), and
  `runbooks/run-now.py`. Full flow in §4 "Run approved plans NOW".
- **A same-day on-demand run covers that day's `nightly` (operator decision
  2026-09-26).** The nightly's job is Step 0, and a NOW / ad-hoc run runs Step 0
  first by contract, so liveness does not report `nightly:<date>` missed when a
  `window_runs` row with slot `now` (or trigger `ad-hoc` in another slot) exists
  whose `started_at` falls on the same **Europe/Berlin** date and which is
  **terminal and not `aborted`** (`green`/`partial`/`revert`/`idle`). An OPEN
  (`running`) or `aborted` row does NOT cover — "started" is not "ran Step 0",
  and the ledger has no Step 0 flag, so completion is the proof. The Berlin date
  of `started_at` is used, not `run_date` (UTC-stamped): a NOW run opened at
  00:30 Berlin covers that Berlin day. **Only `nightly` is covered** —
  `sat-attended` / `sun-attended` carry attended plan capacity and the Sunday
  reboot allowance that a NOW run does not substitute for, and a cron row in
  those slots does not cover the nightly either. Code:
  `maintenance-plan.py:nightly_covered_by_on_demand()`, applied in
  `window_liveness_report()` — the one path behind the sweep's liveness
  section, `reconcile()` and `--liveness-metrics` (which `sweep-run.py` pushes
  to the Pushgateway as `window_runs_missing_count`). Test:
  `runbooks/tests/test-window-liveness-now-covers-nightly.py`.
- **An on-demand run may cover an ATTENDED slot only by EXPLICIT declaration
  (operator decision 2026-09-28).** There is no implicit coverage for
  `sat-attended` / `sun-attended`. A `window_runs` row covers `<slot>:<date>`
  only when its `notes` contain the literal token `absorbs <slot>:<YYYY-MM-DD>`
  AND it is slot `now` (or trigger `ad-hoc` in another slot) AND it is terminal
  and not `aborted` AND `<date>` equals the Europe/Berlin date of its
  `started_at` (same-day only — a token for another day is ignored). Write the
  token into the NOW row's notes when the run deliberately stands in for that
  day's attended window (the 09-26 NOW run, `window_runs` 48, is the
  precedent: "absorbs sat-attended:2026-09-26"). Code:
  `maintenance-plan.py:attended_absorbed_by_on_demand()`, applied in
  `window_liveness_report()` (so the Pushgateway `window_runs_missing_count`)
  and in `ops-retro.py` `window_metrics()`. Test:
  `runbooks/tests/test-window-liveness-now-absorbs-attended.py` (negative
  control: the same row without the token stays missed).
- **A slot the operator deliberately lets go unrun is WAIVED, never faked
  (operator decision 2026-10-13, vacation).** Record a `window_runs` row with
  `outcome=waived` for the skipped slot's `--run-date`:
  `window-run-record.py --slot nightly --outcome waived --trigger ad-hoc
  --run-date YYYY-MM-DD --notes "<why>"`. The slot leaves
  `window_runs_missing_count` and is counted in the separate
  `window_runs_waived_count` (human report, `--liveness-metrics`, ops-retro
  "Window slots waived"). A waiver is **not a run**: `completed_run_rows`
  excludes it, it covers no other slot (not the nightly, not an `absorbs`
  token), and ops-retro's `run` does not rise. Fail-closed: the recorder
  refuses a waiver without a reason, without an explicit past `--run-date`,
  with `--finalize`, with a `cron` trigger or with non-zero counters, and the
  reader ignores one with blank notes or dated today/later; a real completed
  row for the slot wins over a waiver. Code: `maintenance-plan.py:waived_slots()`
  (+ `missing_window_runs(waived=)`), `ops-retro.py:window_metrics()`. Test:
  `runbooks/tests/test-window-liveness-waived.py`. The MaintenanceWindowMissed
  alert rules are unchanged: they read the (now waiver-aware) missing count. A
  recorded waiver pushes the liveness figures to the Pushgateway at once (best
  effort, like `--finalize`), so those alerts clear on the next evaluation
  instead of reading the old snapshot.
- **Plans:** `runbooks/maintenance/plans/<component>-<target>.md` — frontmatter
  (component, PR, current→target, risk, duration, `needs_reboot`, precise
  `touches`, `depends_on`, `conflicts_with`, status, window) + six body sections
  (Summary & why held, Pre-checks, Steps, Verification, Rollback, Interference
  notes). Schema in `runbooks/maintenance/plans/README.md`. Plans are transient —
  deleted in the commit that lands the upgrade. **Verification must assert
  CONTENTS, not shape** — every plan carries at least one assertion that would
  fail if the thing it changed were empty/wrong while structurally healthy
  (per-class exemplars in the plans README; failure class and worked examples in
  `docs/sops/verification-contents-not-shape.md`). A plan whose §4 is only
  "Ready/200/healthy" is **not vettable** — the window agent sends it back.
- **Reconciler:** `runbooks/maintenance-plan.py` — read-only glue the sweep runs.
  Reports updates-without-a-plan, stale/orphan plans, the next window + its
  queue, and capacity/reboot/interference warnings. Its needs-a-plan verdict is
  sourced from **`coverage.py`** (`planner_dispatch`, `all_planned`), with
  auto-update's held-PR list only as a cross-check — the held list is built from
  open Renovate PRs, so with 0 PRs it was empty and the report printed "all held
  updates have a plan ✅" beside 22 coverage needs_plan rows (fixed 2026-09-27).
  Pass the sweep's saved coverage output with `--coverage-json <file>`; an
  unreadable/skipped coverage result prints UNKNOWN, never the all-clear.
- **Coverage guarantee (no cracks):** `runbooks/coverage.py` (added 2026-08-02)
  closes the hole that the auto-updater only ever sees OPEN Renovate PRs. It
  enumerates the FULL actionable universe from `version-check-current.md` and
  assigns every update a **lane** so nothing falls between the cracks:
  - **AUTO** — safe (patch/minor, not deny-listed): applied in the window
    (window-agent Step 0, **hybrid** — merge the Renovate PR if one exists, else
    **direct-bump** the manifest tag, so a safe update never stalls waiting on
    Renovate's schedule).
    **AUTO disqualifiers (2026-08-18)** — a safe-looking semver label is not
    sufficient; `assign_lane()` also routes to PLAN when:
    1. the target is a **pre-release**: an explicit tag marker (`-beta`, `-rc`,
       `-nightly`, …), MEMBERSHIP in `CHANNEL_RULES` for an upstream that
       pushes dev builds to the SAME repo as stable — so no version string can
       decide the channel, and membership itself is the hold (the list is
       EMPTY since scrypted, its only member, was decommissioned 2026-10-04;
       for scrypted, stable-ness depends on whether a non-prerelease GitHub Release exists
       for that exact tag; the old "stable = ODD minors only" rule was
       DISPROVED 2026-09-11 — ~17 even-minor releases carry prerelease=false,
       and it also scored Release-less ODD-minor dev tags as stable) — or an
       active AR declaring the component's pre-release channel unacceptable. The gate sits ABOVE the Renovate-PR shortcut — an
       open PR does not launder a beta. Layers 1-2 are git-tracked on purpose:
       the window agent runs `coverage.py` without `SWEEP_PG_DSN`, so a DB-only
       gate would fail OPEN exactly where it matters.
    2. it is a **0.x release-line move** (`0.175 → 0.178`): at major 0 the minor
       is the breaking axis (same doctrine as `_release_line`).
    3. it is **lockstep-coupled**: a sibling of the same component is PLAN/HELD,
       so a chart must not move ahead of its held image (or vice versa). These
       appear under the `lockstep` key in `coverage.py --json`.
  - **PLAN** — major/deny-listed: needs an assessed window plan. The sweep (rule
    4d0) dispatches planners for the whole non-safe universe — not just
    deny-listed open PRs — so the PLAN lane covers everything. Dispatch is **per
    GROUP** from `needs_plan_groups` (2026-09-27): same-image fleets (all
    `redis:*-alpine` consumers at one patch → `redis-fleet-<ver>`), every
    app-template wrapper (`app-template-<ver>`), same-version chart families
    (`flux-fleet-<ver>`) and a component's own rows collapse into ONE target; a
    group whose live plan exists is `dispatch: false`; security-driven groups
    sort first; at most 5 planners per sweep, in the background. Rules and tests:
    `coverage.py::group_needs_plan`, `runbooks/tests/test-coverage-needs-plan-groups.py`.
  - **REBUILD** — self-built `ghcr.io/nachtschatt3n/*`: can't be tag-bumped,
    surfaced as a human action-row (rebuild in its source repo).
  - **HELD** — explicitly accepted (e.g. openclaw node 22). **CRACK** —
    actionable but in none of the above; **must be zero** → a CRITICAL finding +
    OpenClaw page. The sweep reports lane counts and fails loud on any CRACK.
- **Agents:** `.claude/agents/upgrade-planner-agent.md` (one per held update),
  `.claude/agents/maintenance-window-agent.md` (runs a window).
- **Execution posture (class-based autonomy, P2.1b 2026-08-26; replaces the
  2026-07-25 `auto_execute`+`risk: low` pair):** a plan's execution class is
  DERIVED from declared facts (`capability_change`, `rollback_class`,
  `needs_reboot`, shared-storage touch) against `runbooks/autonomy-policy.yaml`
  — plans cannot claim a class. **AUTO-NIGHT** may execute WITHOUT asking in
  **ANY** window regardless of its `mode:` (widened 2026-09-12, `d147b1ce` —
  the old "`mode: unattended` only" wording contradicted the attended-window
  no-ack rule below, and being stricter it won, so a cron-fired ATTENDED window
  could execute nothing on its own). Still required: no unresolved
  interference, and the plan's category needs `first_runs_supervised` clean
  supervised runs first. `mode:` records whether a human is expected around; it
  does not decide whether pre-approved work may run. **AUTO-BACKUP-GATED**
  additionally requires its named restore-proof `backup_gate` to PASS in the
  window. **HUMAN-GATED** — and every ambiguity, missing fact, or unreadable
  policy — is operator go/no-go, never silently skipped or auto-decided.
  Autonomy is decided by reversibility + capability-change + blast radius,
  deliberately NOT by `risk:` (which stays the capacity weight).
- **Notifications + open-issue tracking are owned by OpenClaw** (skill
  `home-operation`, since 2026-07-25). Emitters route each issue to it via
  `kubectl exec` (contract below); OpenClaw pushes to the operator's Clawd DM,
  holds the open-issue store (keyed by `plan_id`/`finding_id`), reminds on an
  **escalating `tick` cadence** (critical immediately, go/no-go 6h→12h→24h),
  lets the operator **approve/deny/defer conversationally**, surfaces open issues
  in the **morning briefing**, and can **run a plan on say-so** ("run the redis
  upgrade now"). `runbooks/lib/notify.py` (raw Telegram) is only the **fallback**
  when the openclaw pod is unreachable — an alert is never lost. A go/no-go left
  unanswered **defers** (never hangs, never widens autonomy — unattended
  execution stays limited to plans deriving AUTO-* under
  `runbooks/autonomy-policy.yaml`);
  the plan sits `status: awaiting-go` and OpenClaw keeps reminding until you
  answer or it's superseded.

  **Contract (emitters → OpenClaw):**
  ```bash
  # ingest/UPSERT an issue (or JSON array), idempotent by `key`
  kubectl -n ai exec deploy/openclaw -c app -- \
    /home/node/.openclaw/bin/home-operation ingest --json '<issue>'
  # auto-close issues no longer open (pass the current open-key set)
  ... home-operation reconcile --source maintenance --open '<[plan_id,...]>'
  # window agent: pull cleared-to-run decisions, then ack execution
  ... home-operation --json decisions --pending-exec
  ... home-operation resolve --issue <key> --by executed|denied|superseded [--note <commit>]
  ```
  **Two different `--json` flags — placement is not interchangeable.** The
  machine-readable-output switch is a **global** boolean and must come
  **BEFORE** the subcommand (`home-operation --json decisions ...`); putting it
  after fails with `error: unrecognized arguments: --json`, because only
  `ingest` defines a `--json` of its own — and that one is the required
  issue **payload** argument, so it must come **AFTER** `ingest`. Every other
  subcommand (`decisions`, `list`, `brief`, `reconcile`, `resolve`, `decide`,
  `ack`, `tick`, `run`) takes the global form only.
  Issue fields: `key` (plan_id|finding_id, required), `kind`
  (`go_no_go`|`blocked_plan`|`auto_update_revert`|`auto_update_blocked`|
  `window_warning`|`finding`|`reverted` — the last two are emitted by the sweep
  and the auto-updater respectively and were simply never written down until
  2026-08-24. An unknown `kind` matches no `KIND_DEFAULTS`, so `severity` and
  `action` fall back to the generic defaults; when the emitter also omits
  `action` that means `ack`, and a go/no-go silently becomes a passive notice
  nobody is asked to decide. Emitters that pass `action` explicitly dodge it —
  which is why the five `kind=plan` rows in the store still got
  `needs_decision=1`; the trap was latent, not universal. Since 2026-08-23
  ingest coerces a genuinely unknown kind to the nearest valid one and warns on
  stderr rather than accepting it silently),
  `source`, `severity` (`info`|`warning`|`critical`), `title`, `action` (csv;
  containing `approve`/`deny` marks it a decision), + optional `component`,
  `target`, `window`, `plan_path`, `detail`, `url`. **Decision → execution:**
  OpenClaw only records the decision (`exec_state=pending`); the
  maintenance-window-agent pulls it and does the GitOps via `cberg-agent` —
  OpenClaw never mutates the cluster.
- **An approval is scoped to the window it was given for.** If the run failed,
  was rolled back, or the plan slipped, the operator must REVOKE it with
  `home-operation resolve --issue <key> --by cleared --note "<why>"`.
  `--by cleared|denied|superseded|manual` voids the decision so
  `decisions --pending-exec` can never serve it as live authorization again;
  only `--by executed` keeps it, as executed history. Re-approving later is a
  fresh `decide`. Until 2026-08-23 neither voiding happened nor did
  `--pending-exec` filter resolved issues, so a revoked GO — and any issue
  auto-closed by `reconcile` — stayed readable as a current approval. A window
  agent MUST still treat a decision whose `window` has passed as expired, not
  as a standing GO.
- **Pre-approved low-risk plans — SD-10 (throughput program item D,
  operator-approved 2026-09-27).** A plan runs in the `nightly` window with NO
  operator GO and NO `first_runs_supervised` track record when ALL hold:
  derived class **AUTO-NIGHT** (reversible `git-revert`, `needs_reboot: false`,
  `capability_change: false`, no shared-infra floor token, no
  `autonomy_override: human-gated`); **`risk: low`**; **`review:
  ready-for-go@<YYYY-MM-DD>`** in its frontmatter, at most 30 days old (written
  by the sweep's rule 4d0b in the same edit that sets `status: vetted`);
  status `vetted|scheduled|awaiting-go`; and **premises PASS** at runtime.
  Derived — never claimed — by `maintenance-plan.py::preapproval()` from the
  `preapproved_low_risk` block of `runbooks/autonomy-policy.yaml`; reported as
  `preapproved: true` per `execution_classes` entry and as the
  `preapproved_low_risk` id list (with every UNMET condition listed for the
  rest). `window-scheduler.py` routes such plans to the nightly slot;
  `autonomy-record.py eligible` answers yes for them. The window agent executes
  them under the full Step 4 contract and, after the close-out reconcile,
  ingests a **morning report** (`kind: window_warning`, `action: ack`,
  `source: maintenance`, key `morning-report-<date>`) listing what auto-ran and
  every revert. **Still needs a GO:** medium/high risk, any reboot, any
  capability change, backup-restore/one-way rollback, a missing, stale or
  non-ready review, a draft. KILL SWITCH: delete `preapproved_low_risk` from the
  policy. Test: `runbooks/tests/test-preapproved-low-risk-class.py`.
- **Durability caveats (both PVC-only, not git):** (1) the `home-operation`
  issue store + the `tick` reminder cron live in OpenClaw's PVC — the skill
  itself is in git (`skills-configmap.sops.yaml`) and re-seeds on boot, but the
  cron must be recreated on PVC loss. (2) The morning-briefing hook is a patch to
  the in-pod `~/clawd/scripts/morning_briefing.py`, which is intentionally NOT in
  git (PII rule). It survives pod rolls but **not a PVC rebuild or a
  briefing-script restore** — the open-issues block would silently vanish. The
  patch is marker-guarded and idempotent (safe to re-run); on a PVC rebuild,
  re-apply it (backup: `morning_briefing.py.bak-*`). If the block disappears from
  the briefing, that's the first thing to check.

### Plan refinement — Step 0a of every window (2026.11.25)

Operator rule: *most updates run by themselves in the nightly; stale plans are
refined automatically; every window starts by looking at the open plans, refining
them, then starting the maintenance.* The executor (SD-10/SD-11) was never the
bottleneck — plan SUPPLY and plan FRESHNESS were (measured 2026-11-25: 23 drafts /
9 vetted, only 1 pre-approved; planner cap 5 per ~48 h sweep; plans rotting from
patch drift, dead `conflicts_with` refs and lapsed reviews).

```
open window_runs row -> Step 0a plan-refine (plan files only) -> Step 0 safe-update apply
   -> Steps 1-4 (pre-approved + approved plans) -> Step 0.5 supply -> Step 5
```

**Ordering contract.** Step 0a edits PLAN FILES and reads the cluster; it applies
nothing. Step 0 remains the first step that changes the cluster, in EVERY window;
a run is never scoped to "just the plans". Budget: 240 s + coverage read, hard
timeout 420 s, no LLM, no agent fan-out (usage-cap safe).

**What the refiner (`runbooks/plan-refine.py`) does** for every open plan
(draft|vetted|scheduled|awaiting-go). MECHANICAL (defined by `MECHANICAL` in code):

| Action | Condition (all must hold) |
|---|---|
| `retarget-patch` | newer target is a PATCH on the same major.minor line and same suffix; coverage resolved it as the stable-channel head; G3 release notes + structural diff read CLEAN (images); the plan pins no `sha256:` next to the old tag; premises PASS on the retargeted text. Rewrites `target:`, premise `run:`/`expect_*` and fenced command blocks only (prose keeps naming the old tag; a "Refinement log" says so). |
| `prune-conflict` / `repoint-conflict` | a `conflicts_with` ref names no plan: re-pointed at the live same-stem successor plan(s), else dropped. |
| `extend-review` | a `ready-for-go` review lapses within 7 days, every change this run was mechanical, premises PASS, drift data was read, and the last FULL review is <= `refine.review_hard_cap_days` (60) old. Writes `review_refined` + `review_refined_base`; `maintenance-plan.py effective_review()` honours it only while the base equals the current `review:` date. **The refiner never writes `review:`.** |

Everything else is `needs_replan: "<code>: <detail>"` + a `planner_queue` entry,
and the plan loses SD-10/SD-11 pre-approval at once: `minor-or-major-drift`,
`channel-unresolved`, `notes-unverified`, `digest-pinned-target`, `premise-fail`,
`no-premises`, `dead-depends-on`, `unreadable-target`. A `premise-fail` first seen
today is flagged but only `dispatchable` to a planner from the next day (a Flux
reconcile in flight must not cost a planner). A premise-only flag clears itself
when the premises pass again. A planner re-plans the file IN PLACE (same plan_id),
clears the flag, sets `status: draft`, drops `review:`.

**Fail closed:** unreadable plan / missing plans dir -> exit 2; cluster canary or
coverage drift unavailable -> exit 3, NO retarget/extension/flag; infra-flavoured
premise errors are `unchecked`, never `premise-fail`; premises not finished in the
budget -> `unchecked`; dirty/untracked plan files are skipped in `--apply`; every
write is re-parsed before it lands.

**Supply (Step 0.5 + sweep 2b/2c).** Order: `plan-generate.py scan` (template
drafts for stateless image patch/minor — no LLM) -> refine `planner_queue` (re-plan
in place) -> `needs_plan_groups`. Caps are per CALENDAR DAY (5 planners, 5 extra
reviews), not per sweep. Generated plans are `status: draft`; a template can
self-review only when listed in `autonomy-policy.yaml generated_plans.reviewed_templates`
(empty by default) and the plan still equals a re-generation from its inputs.
Templates: `stateless` (git-revert) and `db-backed` (postgres within one major,
`backup_gate` + `restore_proof` = `backup-restore-proof.py`, exit 0 only).

**WEEKEND-ATTENDED.** `maintenance-plan.py weekend_class()` marks reboot,
storage/longhorn, cni/cilium, dns/coredns, flux, etcd, talos/apiserver and gateway
plans; `window-scheduler.py` auto-slots a VETTED one into the next attended window
(reboot plans: reboot-capable only). Placement is clerical — the operator GO at
the window is not. `risk:` is not an SD-11 condition, so a "no breaking change"
plan is nightly pre-approved once reviewed (SD-11 floor tokens unchanged).

## 3) Blueprints

N/A. Git-tracked YAML schedule + Markdown plans + two agent definitions; no
Authentik/Homepage/Longhorn objects.

## 4) Operational Instructions

- **Change the schedule:** edit `runbooks/maintenance-windows.yaml` (days,
  times, capacity, reboot flag), bump `version`, commit, push.
- **Plans get created automatically** on the scheduled sweep (rule 4d dispatches
  an `upgrade-planner-agent` per held update). To force one:
  `Task/Agent → upgrade-planner-agent` with the held update's details.
- **Assign a plan to a window:** set its frontmatter `window: "<id>:<YYYY-MM-DD>"`
  (e.g. `sun-attended:2026-08-30`) and `status: scheduled`.
- **Run a window:** invoke `maintenance-window-agent` ("run the maintenance
  window"). It vets interference/side effects, sequences, and asks go/no-go.
- **Trigger at the window time:** the sweep reports upcoming windows so nothing
  is silently missed. Each slot also *auto-fires* the window agent via a cluster
  OpenClaw cron that drives the Mac `daily-operation`/`server-operation` session
  (mirrors the every-48h sweep cron `8163c139`; same `command`-payload shape).
  The crons run the `maintenance-window` skill (`maintenance-window run --window
  <id>`), which resolves the operation pane with the same fail-loud handoff as
  the `operation` skill and pages the operator on Telegram if the handoff fails
  — so an unattended 03:30/09:00 window is never silently skipped. Firing while
  the operator sleeps is by design: the agent notifies + defers on anything above
  low-risk (it does not auto-run risky/reboot changes unattended). Cron runs are
  tagged `MAINTENANCE_WINDOW_TRIGGER=cron`.

  | Window | Cron (Europe/Berlin) | OpenClaw cron id |
  | --- | --- | --- |
  | `nightly` | `30 3 * * *` | `cd659ac2-180c-4de5-af39-7a339b52eedf` |
  | `sat-attended` | `0 9 * * 6` | `fe1f69f9-bf65-4aec-b49e-0b44f985d43f` |
  | `sun-attended` | `0 9 * * 0` | `d8b8f2a0-61c5-45e7-92ca-aecc8e971917` |

  (tue-early `335e4a3e` and thu-early `a9325ac9` removed 2026-08-26 with the
  reshape. Re-render any command with `runbooks/window-crons.py --render`;
  verify parity any time with `--check`.)
  A window declaring `retry_after_min` also gets a retry cron from `--render`,
  asserted by `--check` (2026-09-14).
  Every driver and retry cron carries a Telegram `failureAlert` whose cooldown
  is **strictly shorter than its period** (daily 20h, weekly 24h; the 48h sweep
  cron `8163c139` uses 44h). A cooldown equal to the period swallowed the
  2026-09-24 nightly failure (F-e6dda67f). `--render` emits the flags (chat id
  from `$FAILURE_ALERT_TO`, never committed); `--check` asserts them.

- **Run approved plans NOW (on demand, attended — 2026-09-15).** The operator
  says "run the grafana upgrade now" to OpenClaw, or types it into the Mac ops
  console. End to end:

  ```
  operator: "run X (and Y) now"
      │  OpenClaw chat                       │  or directly in the ops console
      ▼                                      │
  home-operation run --issue X[,Y]           │
      │  each --issue must be the EXACT key of ONE open go_no_go issue, else
      │  exit 3 (suggestions only) / 5 and NOTHING is recorded; records approve
      │  by "operator (say-so run-now)" (or re-scopes an existing GO) with
      │  window now:<today Europe/Berlin> → exec_state=pending (tick voids it
      │  2 days later if the run never happens). --no-push writes nothing.
      │  Dispatch rc != 0 / exception → the say-so is UNDONE (see §5 exit 8/10)
      ▼                                      │
  maintenance-window run-now --plan X --plan Y
      │  REFUSES (non-zero, nothing sent): exit 10 ANY open `now` window_runs row
      │  (any run_date), exit 7 that ledger unreadable, exit 8 console not at prompt (busy/agents/menu); never
      │  /clears; sends [OPERATOR NOW-RUN — MAINTENANCE_WINDOW_TRIGGER=now, plans=X,Y]
      ▼                                      ▼
  ops console → maintenance-window-agent, "On-demand NOW runs" section
      │  1. window-run-record.py --slot now --outcome running --trigger ad-hoc
      │  2. Step 0 safe updates (every run, this one too)
      │  3. run-now.py preflight X Y --json   (replaces window-occupancy checks)
      │  4. run-now.py stamp <runnable>        (window: now:<date>, via GitOps)
      │  5. execute the sequence SERIALLY, full per-plan contract
      │  6. autonomy-record --slot now --supervised; resolve --by executed
      ▼
  window-run-record.py --finalize --slot now --trigger ad-hoc
  ```

  `runbooks/run-now.py preflight` refuses, per plan and fail-closed: an
  unreadable or missing plan file; any status but `vetted`/`scheduled`/
  `awaiting-go` (draft, blocked, awaiting-soak, executed, superseded, reference
  — with the reason); `needs_reboot` (node rolls stay in `sun-attended`);
  over the ceiling; `depends_on` neither executed nor in the run; no operator
  approval — a pending `approve` scoped to `now:<today|yesterday>` in
  `home-operation --json decisions --pending-exec`, or `--operator-go
  "<who/how>"` given by the operator at the console (recorded as the consent
  source); failing premises. A home-operation exec that fails is NO approval. A
  GO recorded for a scheduled window does not authorize a NOW run (approvals are
  scoped to their window — `run --issue` re-scopes it on the operator's say-so).
  It orders the rest deterministically: shared infra first, then risk
  high→low, stable by plan id, `depends_on` honoured; a declared
  `conflicts_with` pair (either direction) may share a NOW run ONLY because it
  is serial, and the later step is marked `settle_before` so the executor
  settles and re-verifies cluster health between them. Every sequence entry
  carries `depends_on_in_run`, and the executor does not start a step whose
  in-run dependency did not execute green (it revokes that approval with
  `resolve --by cleared`). A plan already stamped `now:<today>` and not executed
  is refused as "already in an on-demand run today" unless `--operator-go`
  AND `--resume` continue the same run. With `--operator-go` the output's
  `running_row_notes` is written into the running row's notes (durable
  consent). Exit 0 all runnable, 1 partial (ask the operator), 2 nothing
  runnable.

  From the console without OpenClaw: `runbooks/run-now.py preflight <ids>`
  first; if the only refusal is the approval, the operator's explicit yes in
  the console becomes `--operator-go`.

  **Durability caveat:** these crons live only in OpenClaw's PVC sqlite (the
  gateway cron store), **not** in git — same as the sweep cron. They survive pod
  rolls but not PVC loss; recreate them with `openclaw cron add` (see the
  `maintenance-window` skill) if the PVC is rebuilt. The `maintenance-window`
  skill itself *is* in git (`skills-configmap.sops.yaml`) and re-seeds on boot.

## 5) Examples

### Reconciler output (sweep's schedule check)

```
== maintenance schedule · 2026-08-27 · 1 held update(s) ==
next window: sun-attended:2026-08-30 09:00 Europe/Berlin (90m, cap 6, reboot=yes)

NEEDS A PLAN (1) — dispatch an upgrade-planner-agent for each:
  • ghcr.io/siderolabs/installer v1.13.6→v1.13.7 (PR #194, held:policy) — Talos node image …
```

### A window with an interference warning

```
scheduled:
  thu-early:2026-07-30: ['ingress-nginx-4.16.0', 'affine-0.27.3']
⚠️  WARNINGS:
  ! INTERFERENCE thu-early:2026-07-30: ingress-nginx-4.16.0 ⋂ affine-0.27.3 share ['ingress']
```

→ the window agent serializes them (ingress first, verify all ingressed apps,
then affine) or defers affine to the next slot.

### Serial (attended) windows: overlap is run ORDER, not a blocker (2026-12-14)

Attended and on-demand windows run their plans strictly one after another,
each with its own verification gates. Since 2026-12-14 (operator: attended
scheduling "not aggressive enough, the plans will be expired before
execution") an overlap there on a namespace or a shared surface is printed as
a `SERIALIZE` run-order note, **not** an `INTERFERENCE` warning:

```
run order (serial windows, not warnings):
  · SERIALIZE sat-attended:2027-01-02: nextcloud-mcp-0.263.0 ⋂ mealie-3.32.0 share ['monitoring'] — run one after the other, verify between (serial window)
```

It stays a blocking `INTERFERENCE` warning in a serial window only when the
two plans list the **same object** in `touches.resources`, or **both** touch
cluster-core infra (`SHARED_INFRA_FLOOR`: storage, longhorn, cni, gateway,
etcd, dns). The unattended `nightly` keeps the strict rule. `conflicts_with`,
`exclusive: true`, RISK-CLASS STACKING, capacity and time budgets are
unchanged and bind every window.

`conflicts_with` means **cannot share a window even when run serially** —
both change the same object, one rolls nodes / restarts etcd / swaps the
storage or CNI layer under the other, or one's verification is impossible
while the other is mid-flight. "Both read Prometheus" or "both are in
monitoring" is an ordering note, not a conflict; declaring it as one is what
starved the attended windows in December 2026.

### A window with two irreversible plans (RISK-CLASS STACKING)

```
⚠️  WARNINGS:
  ! RISK-CLASS STACKING sun-attended:2026-09-14: 2 irreversible plans in one
    slot (paperless-db-12.3.3, mariadb-11.4) — if the second fails there is no
    rollback path for the window. Serialize across slots.
```

Interference by shared namespace/resource was never the whole story: **blast
radius is set by reversibility, not by namespace.** Two plans that touch
nothing in common still cannot share a slot if neither can be rolled back —
once the first has migrated its data directory, a failure in the second leaves
the window with no way back except a restore from backup, and an operator who
already spent the slot's budget.

`maintenance-plan.py` therefore warns when **more than one** plan in a slot
declares `rollback_class` in `("one-way", "backup-restore")`
(`IRREVERSIBLE_ROLLBACK`). Deliberately quiet in two cases: a **single**
irreversible plan (that is normal, and the plan carries its own restore path),
and a plan whose rollback is a **git revert** (reversible by construction).
Added `656ffef8`; the convention was prose-only before that, and
`paperless-db-12.3.3.md` documented it for itself while nothing enforced it.

Resolution is the same as for interference: serialize across slots, so each
irreversible change gets a window where it is the only thing that cannot be
undone.

## 6) Verification Tests

### Test 1: reconciler is read-only and correct

```bash
git status --porcelain            # note current state
.venv/bin/python3 runbooks/maintenance-plan.py --json | python3 -c "import sys,json;d=json.load(sys.stdin);print('held',d['held_count'],'needs_plan',len(d['needs_plan']),'warnings',len(d['warnings']))"
git status --porcelain            # MUST be unchanged (read-only)
```

### Test 2: every held update ends up planned

After a scheduled sweep, `needs_plan` should be empty (a plan exists for each
held update) or every gap explained. A held update with no plan for >1 sweep
cycle is a process failure — dispatch the planner manually.

### Test 3: no window exceeds its budget

`warnings` must contain no `OVER-CAPACITY` / `REBOOT-IN-NONREBOOT` /
unresolved `INTERFERENCE` for any window with a date in the future.
`serialize_notes` (serial windows) are run-order information and do not fail
this test.

### Test 4b: the NOW trigger is wired end to end (read-only)

```bash
# the preflight reads approvals + premises, never mutates
.venv/bin/python3 runbooks/run-now.py preflight <plan_id> --json | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['window_ref'], d['ok'], [(p['plan_id'], p['reasons']) for p in d['plans']])"
# the exact prompt a NOW run would send (no session touched)
kubectl -n ai exec deploy/openclaw -c app -- /home/node/.openclaw/bin/maintenance-window run-now --plan <plan_id> --dry-run | head -1
# expect: [OPERATOR NOW-RUN — MAINTENANCE_WINDOW_TRIGGER=now, plans=<plan_id>]
python3 runbooks/tests/test-run-now.py && python3 runbooks/tests/test-openclaw-run-now-skill.py
```

### Test 4: every scheduled plan asserts contents, not shape

A plan is only vettable if its Verification section can fail on an *empty but
healthy* outcome. Scan the queue before a window:

```bash
grep -L 'CONTENTS ASSERTION' runbooks/maintenance/plans/*.md
```

Absence of the marker is a prompt to read §4 by hand, not an automatic reject
(several plans assert contents in prose and carry no marker) —
but a §4 that contains only `Ready` / `200` / `healthy` / `Running` and no
count, diff, round-trip or served-bytes check **is** a reject. See
`docs/sops/verification-contents-not-shape.md`.

## 7) Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| `needs_plan` never clears | planner not dispatched, or PR title unparsable | dispatch `upgrade-planner-agent` manually with the details |
| Plan marked STALE, entry carries `age_days` + `reason: unused > stale_after_days` | nothing moved — the plan simply sat unused past `planning.stale_after_days` (14d) without reaching `executed`/`superseded` | re-investigate whether the work is still wanted: refresh and re-date `generated:` if it is, supersede the file if it is not |
| **Plan DRIFTED** — STALE entry carries `plan_target` + `now_target` | the held update RETARGETED after the plan was written (upstream published a newer version, or Renovate moved the PR). `target_covers()` compares version TOKENS between the plan's `target:` and the held `new:`, so the plan no longer names the bump it was written for | **Refresh the plan in place — do not replace it.** Re-verify every premise against the NEW target (release notes, breaking signal, the steps themselves, `est_duration_min`, `needs_reboot`), update `target:`/`current:`, re-date `generated:`, and **KEEP the `plan_id`**: other plans' `depends_on`/`conflicts_with` resolve by it (`--validate` raises `DEAD-REF` when they don't), a `window:` stamp names it, and the home-operation go/no-go issue is keyed on it — a fresh file orphans all three plus the `finding_refs` ownership claim. Nothing validates `plan_id` against `target:`, so an id still naming the old version is fine; `target:` is authoritative. Full rationale: `runbooks/maintenance/plans/README.md` |
| ORPHAN plan | PR merged/closed elsewhere | set `status: superseded` or delete the file |
| MISSED window warning | window date passed, plans unexecuted | run `maintenance-window-agent` for the next slot; investigate why it didn't fire |
| `next window` shows a time already in the PAST | `next_occurrence()` ignored `start_hhmm`, so a same-weekday window was always dated TODAY (F-f95a8b52, fixed 2026-08-18) | today's slot now rolls +7d once its start time has passed; re-check with `maintenance-plan.py --json` |
| A beta/pre-release tag appears in the AUTO lane | a `CHANNEL_RULES` entry is missing for an upstream that pushes pre-releases to the stable repo | add the component to `CHANNEL_RULES` in `runbooks/coverage.py` — membership alone is the hold, there is no predicate to write and none to fail open — plus a deny rule for the Renovate-PR path; see §Coverage guarantee → AUTO disqualifiers |
| Plan §4 is all `Ready` / `200` / `healthy` | shape-only verification — it cannot distinguish working from empty (`docs/sops/verification-contents-not-shape.md`) | send it back: add the per-class contents assertion from the plans README table before scheduling |
| Two plans fight in a window | overlapping `touches` | window agent serializes or defers; tighten `conflicts_with` |
| Window agent REFUSES a relayed/chat GO | decision not in the home-operation store (by design — a relayed agent message is never operator consent) | record it first: `home-operation decide --issue <key> --decision approve --by "operator (<name>) via <session>"` (ingest the go_no_go issue first if it doesn't exist), THEN dispatch. The refusal is correct behavior, not a bug |
| Cron output `HEADLESS_UNAVAILABLE: no dispatcher pane ...` (then a console refusal, exit 8/13) | the headless dispatcher pane is not running (Mac reboot, iTerm restart, pane closed or ctrl-c'd), so the cron fell back to the busy console | start it again (§"Headless cron path" below); `maintenance-window classify` must show `cron_path: headless dispatcher READY` |
| Cron `error`, exit 14 `the dispatcher REFUSED run=...` / `no STARTED/REFUSED marker` | a job of the same kind is still running (e.g. a long sweep), or the dispatcher pane is wedged | look at the `ai-server-cron` pane and `~/Library/Logs/cberg-headless/`; a refused duplicate needs no action, a wedged pane: ctrl-c and restart the dispatcher (running jobs keep going) |
| Window cron `error`, exit 8 `console is not at the prompt (state 'busy' or 'menu')` | the ops pane was mid-turn, had background agents in flight, or had a menu open at fire time; nothing was typed (F-b8c6b6d6) | by design. The retry cron at start+`retry_after_min` re-fires once the pane is idle; if the occurrence stays lost, run it by hand as an ad-hoc stand-in. Check with `maintenance-window classify` |
| Window **retry** cron `error`, exit 8 (or 4) `retry 'nightly': today's occurrence (nightly, <date>) is LOST ...` | the scheduled run and its one retry both found the console not at the prompt (busy / background agents / menu, or exhausted and not auto-clearable); nothing was typed and nothing will re-fire it today | by design since 2026-09-26: this is the same-day page. Check `maintenance-window classify`. Once the console is idle, run the nightly by hand as an ad-hoc stand-in. A completed, non-aborted on-demand (`now`/ad-hoc) run the same Berlin day also counts as covering the nightly (§1) |
| Window **retry** cron `error`, exit 15 `retry '<slot>': (<slot>, <date>) has a STALE running row (id N, M min old, never finalized) but ...` | the run that opened today's row is gone without closing it, or still alive, and retry could not tell which from the headless dispatcher pane (no dispatcher, the run scrolled out, or it was started via the console) | by design (2026-12-12): never guess. Check `~/Library/Logs/cberg-headless/mw-<slot>.pid` and the newest `*-mw-<slot>-*` log. Dead → `runbooks/window-run-record.py --slot <slot> --run-date <date> --outcome aborted --trigger cron --finalize --notes 'run died; finalized by hand'`, then run the window by hand. Alive → let it finish |
| Window cron `error`, exit 12 `NO new window_runs row appeared within <N>s` (N = 480 since 2026-11-07, was 300) | the prompt was accepted but the agent never opened its running row (slow start, or a pane that swallows input). On 2026-11-07 a 300s budget raised this falsely: the row landed at 330s and the window ran green (F-b8c6b6d6 / F-8eea4d9e follow-up) | `maintenance-window status` and `window_runs` (`select id, slot, started_at, outcome from window_runs order by id desc limit 5`); if the row now exists the run was merely slow, nothing is lost and the retry cron no-ops; if there is still no row and the headless log is empty or ended early, treat as lost and let the retry cron / an ad-hoc run cover it |
| Cron log shows `CONSOLE_AUTO_CLEARED` | the ops pane was at context exhaustion and idle; the cron discarded its conversation context (transcript kept) and proceeded (F-7d9b201b, operator-approved) | expected. If it recurs nightly, a long session is being left in the ops pane — end such sessions with `/clear` |
| `home-operation run --issue X` exits 8 / `MAINTENANCE_WINDOW_HANDOFF_FAILED: ... mid-turn` | the ops console was not at the prompt (mid-turn, background agents in flight, or a menu open); `run-now` never sends into (or /clears) it | nothing is left behind: the say-so is undone (approvals it newly recorded withdrawn → open go/no-go, event `sayso-approval-reverted`; an existing GO it re-scoped gets its original window back, event `rescope-reverted`; the JSON `reverted` list names each). Re-run `home-operation run --issue X` when the console is idle |
| `home-operation run --issue X` exits 10 / `... on-demand NOW run(s) already OPEN (... run_date <d> started_at <ts>)` | a `window_runs` row slot `now`, outcome `running`, not finished, exists — WHATEVER its run_date. A NOW run is still in progress, often waiting at an operator question (it looks idle on screen); an evening run waiting overnight is dated yesterday (UTC), so the guard deliberately has no date filter | by design: answer or finish that run in the console. The say-so was undone as for exit 8. Exit 7 = the ledger could not be read (fail closed, same undo). A row stuck open from a crashed/abandoned run blocks every NOW run until it is finalized — use the run_date the refusal names: `window-run-record.py --finalize --slot now --run-date <d> --outcome aborted --trigger ad-hoc` |
| `home-operation run --issue X` exits 3 with `suggestions` | `run --issue` needs the EXACT issue key — a name/substring that `decide` would accept is refused, so a word in another plan's title can never approve that plan | pick the key from `suggestions` / `home-operation list` with the operator and retry |
| `run-now.py preflight`: "already in an on-demand run today" | the plan is stamped `now:<today>` and not executed — today's NOW run already claimed it | if it is the SAME run continuing (the operator answered a question), re-run with `--operator-go "<who/how>" --resume`; otherwise let that run finish |
| `run-now.py preflight`: "approved for sun-attended:…, not for an on-demand now run" | the GO was scoped to a scheduled window | by design — re-approve for the NOW run with `home-operation run --issue X`, or the operator confirms in the console (`--operator-go`) |
| `run-now.py preflight`: "could not read home-operation approvals (exec failed)" | openclaw pod down / mid-roll | fail-closed by design; wait for the pod, or the operator confirms at the console (`--operator-go`) |
| `STALE ON-DEMAND stamp now:<date>` warning | plans were stamped for a NOW run that did not execute them. Timing: the reconciler warns from day+1 (date < today); `home-operation tick` voids the GO only at ≥ 2 days; `run-now.py` still accepts a `now:` GO dated today or yesterday — so on day+1 the warning shows while the GO may still be live | on day+1: re-run it (`home-operation run --issue <key>`, which re-scopes the GO to today) or revoke it (`resolve --by cleared`) and clear `window:`. From day+2 `tick` has voided the GO: re-approve before re-running, or clear `window:` |
| Background window agent stalls "waiting to settle" | agent ended its turn on a passive wait — background agents get NO timer wakeups | agent must poll in-turn (bounded retries) or explicitly hand the wait back to its coordinator with what-to-check; coordinator: verify the settle yourself and resume it with the result |

### Headless cron path: crons no longer need the ops console (2026-09-27)

**Why.** Every unattended run (`maintenance-window run|retry --trigger cron`, the
48h `operation sweep --wait --trigger cron`, `operation retro|fix|versions
--trigger cron`) used to TYPE its prompt into the interactive ops pane
(`ai-server-ops`). When the operator was working there, the cron correctly
refused (exit 8/13) and the occurrence was lost: 4 of 7 nightlies in the week to
2026-09-27 (F-bc8d3fca, F-2a965f05), plus both attended windows on 09-26/27.

**Design.** A dedicated pane on the Mac mini runs
`runbooks/headless-dispatcher.py` in the foreground (tab title `ai-server-cron`;
the pod finds it by its command line `headless-dispatcher`, and the dispatcher
reports its cwd to iTerm so the repo-cwd identity check holds). For unattended
runs the skills now:

1. resolve the dispatcher pane and require its `HEADLESS_DISPATCHER_READY`
   banner (read-only; nothing typed);
2. type ONE line, `HRUN <base64 JSON {run, kind, prompt}>`. The dispatcher reads
   it with echo off in cbreak mode (no 1024-byte MAX_CANON cut), validates it,
   and starts a fresh detached `caffeinate -i claude -p
   --dangerously-skip-permissions --output-format stream-json` in the repo with
   the prompt on stdin. The payload is only ever a prompt on stdin, never a shell
   command. Log: `~/Library/Logs/cberg-headless/<ts>-<kind>-<run>.log`;
3. poll the pane for `HEADLESS_STARTED run=<id>` (45 s), then keep the SAME
   proof as before: window runs poll `window_runs` for the Step 0 `running` row;
   `sweep --wait` waits for `HEADLESS_EXITED run=<id>` (bounded by `--timeout`,
   the job is never killed), relays the result excerpt, and requires its
   `sweep_cycles` row.

The dispatcher runs at most one job per `kind` (`mw-nightly`, `op-sweep`, ...;
a pidfile per kind survives a dispatcher restart) and refuses a duplicate.
Different kinds may overlap (a sweep can run while a window runs; the sweep is
read-only). Each headless run starts with ZERO context, so context exhaustion
cannot eat a cron any more.

**Fallback and refusal semantics.** Only an ABSENT dispatcher (no pane, or no
READY banner) falls back to the console path, printing `HEADLESS_UNAVAILABLE:
<why>`; the console path keeps every refusal gate in the table below unchanged.
Once the HRUN line was typed there is never a fallback (it could double-run the
job): a refusal (`HEADLESS_REFUSED`, same kind still running) or no marker
within 45 s exits **14** in both skills. Manual (`--trigger manual`) runs and
`run-now` still go to the console.

**Auto-start: the dispatcher survives a Mac reboot and an iTerm restart
(2026-09-28).** The pod reaches the dispatcher THROUGH iTerm (harness `resolve`
by command line, `send`, `screen`), so it must live in an iTerm session with a
tty; a plain launchd job would be invisible to the pod and the dispatcher
refuses to start without a tty. Two halves, both running as the login user
`mu` (never root):

| Piece | Runs as | Job |
|---|---|---|
| `runbooks/launchd/com.cberg.headless-dispatcher.plist` → `headless-dispatcher-keeper.sh` | LaunchAgent, `gui/<uid>`, Aqua, `RunAtLoad` + `KeepAlive` | keeps **iTerm** running (`open -g -a iTerm` at login and within 30 s after iTerm quits/crashes) and logs dispatcher up/down transitions |
| `runbooks/launchd/iterm2-headless-dispatcher-keeper.py` (iTerm API script, runs inside iTerm's process tree) | started by iTerm AutoLaunch; the launchd template `com.cberg.iterm-dispatcher-keeper` is NOT installed (consent hang, 2026-12-08) | every 30 s: no session whose commandLine contains `headless-dispatcher` → open a new window running `start-headless-dispatcher.command`; single-instance lock (a second copy waits on it since 2026-12-08); heartbeat file after each poll; grace/backoff so it never storms windows; log writes can no longer kill it |
| `runbooks/launchd/iterm-watchdog.sh` via `com.cberg.iterm-watchdog` (2026-12-08) | LaunchAgent, plain bash, `StartInterval` 60 s | supervises the **iterm2-harness** (:6770) and the iTerm keeper: harness health failed 3 polls in a row, keeper lock free, or keeper heartbeat older than 150 s → SIGTERM the stale pid and `open -g -a iTerm respawn-iterm-api.command`, which starts only what is missing inside iTerm's own process tree (no consent click). Guards: 300 s boot delay, nothing while iTerm is down, respawn-pending marker (180 s), max 3 opens/hour with doubling backoff, then `cap_hit=1`. State `~/Library/Logs/cberg-headless/watchdog/state`, log `~/Library/Logs/cberg-iterm-watchdog.log`. (The launchd template `com.cberg.iterm2-harness.plist` is not installed.) |
| `runbooks/launchd/headless-health-exporter.py` via `com.cberg.headless-health-exporter` | LaunchAgent on `:9103` | Prometheus gauges `cberg_headless_dispatcher_up`, `cberg_iterm2_harness_up`, `cberg_iterm_running`, `cberg_iterm_dispatcher_keeper_up`; scraped by ScrapeConfig `headless-cron-path`; alerts in `kubernetes/apps/monitoring/kube-prometheus-stack/app/headless-cron-path-alerts.yaml` (`HeadlessDispatcherDown` 10m, `ItermHarnessDown` 10m critical, `ItermDispatcherKeeperDown` 15m, `ItermNotRunning`, exporter-down + `absent()` guards) |
| `runbooks/launchd/start-headless-dispatcher.command` | the new window's program (`zsh -il`, so mise `python3` and `claude` resolve as in the operator's panes) | titles the tab `ai-server-cron`, `exec python3 runbooks/headless-dispatcher.py`; the window ends with the dispatcher |

Why not osascript from launchd: creating an iTerm window via Apple Events
needs a macOS Automation grant ("bash wants to control iTerm") that no one is
present to click after an unattended reboot, and `open -a iTerm <script>` pops
iTerm's "OK to run script?" modal (which also blocks the harness). iTerm's own
AutoLaunch API needs neither. Log for both halves:
`~/Library/Logs/cberg-headless-keeper.log`.

**Internal-disk runtime (2026-12-08).** Since `code/` moved to the external
volume (2026-12-05), macOS TCC refuses launchd-spawned `/bin/bash`, `/bin/sh`,
`/bin/zsh` and `/usr/bin/python3` any read of it ("Operation not permitted";
measured 2026-12-08 with a throwaway LaunchAgent against an internal-file
control). So launchd never runs code from the checkout:
`runbooks/launchd/install-ops-runtime.sh` copies the scripts to
`~/.local/share/cberg-ops/`, renders the plist templates here (`@HOME@`,
`@RUNTIME@`; no wrapper, no `WorkingDirectory`, no repo path) into
`~/Library/LaunchAgents/`, runs `plutil -lint`, and writes
`MANIFEST.sha256`. The repo realpath lives in exactly one file,
`~/.config/cberg-ops/env` (`CBERG_OPS_REPO=`), parsed (never sourced) by the
dispatcher launcher. `--check` exits 1 on any drift between the checkout and
the installed copy. The two iTerm-API LaunchAgent templates
(`com.cberg.iterm-dispatcher-keeper`, `com.cberg.iterm2-harness`) are NOT
installed: a launchd-spawned iTerm-API script hangs silently on a one-time
consent click. Do not restore the `*.bak-20261205` plists (wrapper form, they
point at the volume).

```bash
# INSTALL / UPDATE (on the Mac, as mu -- never sudo; from an iTerm pane, which can
# read the volume -- never from launchd)
cd ~/code/cberg-home-nextgen
bash runbooks/launchd/install-ops-runtime.sh            # copy + render + lint + manifest
bash runbooks/launchd/install-ops-runtime.sh --reload   # same, then (re)bootstrap changed labels
# a disabled label must be enabled first (--reload does it):
launchctl enable gui/$(id -u)/com.cberg.headless-health-exporter

# CHECK
bash runbooks/launchd/install-ops-runtime.sh --check    # exit 0 = installed copy matches the checkout
bash ~/.local/share/cberg-ops/headless-dispatcher-keeper.sh --check   # exit 0 = dispatcher running
curl -s localhost:9103/metrics | grep -v '^#'          # gauges = 1, heartbeat age small
launchctl print-disabled gui/$(id -u) | grep cberg     # must list none of the labels
tail ~/Library/Logs/cberg-headless-keeper.log

# UNINSTALL (back to starting it by hand)
for j in iterm-watchdog headless-health-exporter headless-dispatcher; do
  launchctl bootout gui/$(id -u)/com.cberg.$j; rm ~/Library/LaunchAgents/com.cberg.$j.plist
done
# the iTerm keeper then only starts with iTerm again, via the AutoLaunch symlink
# (removed 2026-12-08 when the watchdog took over):
ln -s ~/code/cberg-home-nextgen/runbooks/launchd/iterm2-headless-dispatcher-keeper.py \
  ~/.config/iterm2/AppSupport/Scripts/AutoLaunch/headless-dispatcher-keeper.py
rm -rf ~/.local/share/cberg-ops ~/.config/cberg-ops
```

**Why AutoLaunch was replaced (2026-11-08 incident).** AutoLaunch starts a script
only when iTerm itself starts, and never restarts it. iTerm had been running since
July, so the keeper installed on 09-28 was never AutoLaunch-started; the copy
started by hand died on the 11-03 disk-full event (its `log()` raised `OSError`,
ending the script silently). On 11-07 18:05Z the dispatcher itself exited, nothing
reopened it, and the 02:30Z nightly and 08:00Z Sunday window both failed
`HEADLESS_UNAVAILABLE`. The harness AutoLaunch copy had the same weakness (hand
restarted 11-06). Fixes: launchd `KeepAlive` supervision of both, a log that
cannot kill the keeper, and the Prometheus alerts above.

**Login-shell prompt hang (2026-12-19 incident).** After a reboot the new window
stopped at the oh-my-zsh update prompt: the keeper log said `dispatcher present`
(it matches the window's command line) while `headless-dispatcher-keeper.sh --check`
said `dispatcher absent`. The launcher now sets `DISABLE_AUTO_UPDATE=true` in its
shebang, before `~/.zshrc` runs. If the two disagree again, trust `--check` and look
for a shell still running `start-headless-dispatcher.command`; after fixing its
cause, SIGHUP that shell and the keeper opens a new window.

To stop the dispatcher on purpose: `launchctl bootout gui/$(id -u)/com.cberg.iterm-watchdog`,
then SIGTERM the keeper (pid in `~/Library/Logs/cberg-headless/iterm-keeper.lock`),
else the keeper reopens the window within 30 s and the watchdog respawns the
keeper within ~2 min. Quitting iTerm is undone within 30 s by
`com.cberg.headless-dispatcher` -- `launchctl bootout` it first.
Verified 2026-12-08 (watchdog): a hand-started second keeper logged "waiting"
on the lock; SIGTERM of the keeper process gave a new `iterm-keeper: start pid=`
line 50 s later through `respawn-iterm-api.command`, with no dialog, and the
running dispatcher session was untouched.

**Manual start / check** (fallback when the keepers are not installed; the
crons fall back to the console until the dispatcher is back):

```bash
# on the Mac, in a NEW iTerm tab/window reserved for it (never type into it after)
cd ~/code/cberg-home-nextgen && python3 runbooks/headless-dispatcher.py
# from anywhere: which path would the crons take right now?
kubectl -n ai exec deploy/openclaw -c app -- sh -lc \
  'OPERATION_SESSION=ai-server-ops /home/node/.openclaw/bin/maintenance-window classify'
#   "cron_path": "headless dispatcher READY -- crons bypass this console"
python3 runbooks/headless-dispatcher.py --self-test   # contract self-test, starts nothing
```

Verified 2026-09-27: a `selftest` kind sent from the openclaw pod through the
harness came back `HEADLESS_STARTED` then `HEADLESS_EXITED rc=0` with the reply,
while `ai-server-ops` was `busy`. Unit tests:
`runbooks/tests/test-openclaw-console-delivery.py` (headless section).
Verified 2026-09-28 (auto-start): SIGINT and SIGKILL of the dispatcher were each
followed by a fresh dispatcher pid within ~45 s; SIGKILL of the launchd keeper
was restarted by launchd (`runs = 2`); a second keeper instance exited on the
lock; `--self-test` ok; pod `classify` reported `headless dispatcher READY`.

### Ops-console delivery path: pane states and exit codes (2026-09-25)

The window crons (`maintenance-window run|retry`) and the 48h sweep cron
(`operation sweep`) deliver by TYPING into the Mac mini ops pane
(`ai-server-ops`). Before typing anything they classify the pane with one pure
function (`classify_pane`, byte-identical in both skills, pinned by
`runbooks/tests/test-openclaw-console-delivery.py`). Read the live state
without typing anything:

```bash
kubectl -n ai exec deploy/openclaw -c app -- sh -lc \
  'OPERATION_SESSION=ai-server-ops /home/node/.openclaw/bin/maintenance-window classify'
```

| Pane state | Looks like | `run` (cron) | `retry` | `run-now` | `operation sweep --trigger cron` |
|---|---|---|---|---|---|
| `idle` | empty or drafted `❯` input, nothing running | deliver (cron: `/clear` + ctrl+u first), then poll | deliver + poll | deliver | deliver |
| `busy` | spinner with `esc to interrupt`, **or** `Waiting for N background agents` / the `← for agents` tray (`openclaude status` calls this "idle" — do not trust it) | **exit 8**, nothing typed | occurrence LOST: **exit 8**, nothing typed (failureAlert pages); row exists: no-op, exit 0 | exit 8 | **exit 13**, nothing typed (F-28af989d) |
| `menu` | question menu, permission prompt, `/resume` list, or no input prompt visible | **exit 8**, nothing typed | occurrence LOST: **exit 8**, nothing typed; row exists: no-op, exit 0 | exit 8 | **exit 13**, nothing typed |
| `exhausted-idle` | `/clear to save …` / `100% context used` in the footer, idle, EMPTY input | `/clear`, wait ≤30s for a fresh prompt, log `CONSOLE_AUTO_CLEARED`, deliver | same | **exit 4** (attended, never cleared) | same auto-clear |
| `exhausted-draft` | as above but text in the input | exit 4 | exit 4 | exit 4 | exit 4 |
| `exhausted-busy` | exhausted + spinner / agents / menu | exit 4 | exit 4 | exit 4 | exit 4 |
| `exhausted-unclear` | exhaustion text only in the transcript, not the footer (the idle `new task? /clear to save N tokens` tip above the input is stripped first: that pane is `idle`, since 2026-12-27) | exit 4 | exit 4 | exit 4 | exit 4 |

**Retry refusals page (operator decision 2026-09-26).** `retry` reads the
ledger first. If a row exists for (slot, today) it is a no-op, exit 0, whatever
the pane shows. If the occurrence is LOST and the pane refuses delivery, retry
exits non-zero: 8 for busy / background agents / menu, 4 for an exhausted pane
that cannot be auto-cleared. Both messages start `retry '<slot>': today's
occurrence (<slot>, <date>) is LOST`. The retry cron's failureAlert (20h
cooldown) then pages the same morning. Before this change the busy/menu case
was a silent exit 0, and the only same-day signal was the 01:30 alert. Exit 8
is reused because it already means "pane not at the prompt, nothing typed".
Exit 4 stays the code for "pane refused, exhausted". Nothing is typed in
either case.

Why a draft blocks auto-clear: at exhaustion the TUI can ignore ctrl+u while
Enter still submits, so typing `/clear` would append to and SUBMIT a stale draft
(the 2026-08-04 wedge had a declined destructive command sitting there). Manual
(`--trigger manual`) calls never auto-clear. Exhausted + busy/draft is the case
for `operation restart` (see the `operation` skill).

**Completion poll.** A `--trigger cron` `run`/`retry` does not report success
on delivery: it polls `window_runs` for (slot, today) for up to **480s**
(`--confirm-timeout`, clamped at 540) for the agent's first-action `running`
row. A row that existed before the send does not count. Say-so runs
(`home-operation run --window`, 180s subprocess timeout) do not poll.

Budget arithmetic: the cron job's own timeout is 600s and the headless
dispatch (resolve + typing + the up-to-45s `HEADLESS_STARTED` confirm) runs
BEFORE the poll starts, so the poll must stay under roughly 540s. 480s leaves
margin on both sides.

Measured latency (fire to `running` row, `window_runs.started_at` against the
headless log start, 40 cron runs 2026-10-01..11-07): typically 12–35s through
2026-10-23, 40–190s from 2026-10-28, and **330s on the 2026-11-07 nightly**
(also 188s sun-attended 11-01, 165s sat-attended 10-31, 123s sat-attended
11-07). The window agent starts slower as its startup context grows. The old
300s budget therefore produced a FALSE exit 12 on 2026-11-07 (the row appeared
at 330s and the window ran green). Raised to 480s on 2026-11-07. The check still
fails when no row ever appears: a window whose agent never opens its row is
still reported, 3 minutes later than before. If the measured latency approaches
400s again, investigate the agent's startup cost rather than raising the budget.

| Exit | Meaning (maintenance-window) |
|---|---|
| 0 | delivered (and, for cron, the running row appeared), or a retry no-op (a finished row, a `running` row younger than 75 min, or a stale `running` row whose headless run is provably still RUNNING — nothing lost) |
| 2 | usage |
| 3 / 4 | openclaude unreachable, or the pane was refused (wrong cwd, dead, or exhausted in a non-clearable state, or `/clear` did not take) |
| 5 / 6 | send / ask failed |
| 7 | window_runs ledger unreadable before dispatch (retry, run-now) — nothing sent |
| 8 | pane not at the prompt (busy / background agents / menu) — nothing typed (run, run-now, and retry when the occurrence is LOST) |
| 10 | an on-demand NOW run is still open (run-now) |
| 11 | prompt delivered but window_runs could not be read during the poll |
| 12 | prompt delivered but no new window_runs row appeared in the poll budget |
| 14 | headless path: the dispatcher refused the run (same kind still running), or no STARTED marker within 45 s after typing -- never a console fallback |
| 15 | retry found a STALE `running` row (open, > 75 min) but could not PROVE its run is dead (no dispatcher pane, or today's `mw-<slot>` run not on its screen) — nothing finalized, nothing sent; or it proved death but the finalize / headless re-fire failed |

`operation` keeps its own codes:

| Exit | Meaning (operation) |
|---|---|
| 0 | delivered (and, for `sweep --wait --trigger` ≠ manual, the sweep_cycles row appeared) |
| 2 / 3 | openclaude binary missing / call timed out |
| 4 | pane refused or unreachable (wrong cwd, dead, exhausted and not auto-clearable, `/clear` did not take) |
| 5 / 6 | send / ask failed |
| 7 / 8 / 9 | `restart` only: healthy console refused without `--force` / Claude survived TERM and KILL / no TUI after relaunch |
| 11 / 12 | `--wait` completion gate: sweep_cycles unreadable / no new row |
| 13 | pane not at the prompt (busy / background agents / menu) — nothing typed, not even ctrl+u (`sweep`, `fix`, `versions`; cron and manual) |
| 14 | headless path (cron only): dispatcher refused / no STARTED marker after typing -- never a console fallback |

13 rather than 8 because `operation` already used 8 for `restart`'s
"survived TERM and KILL" (F-28af989d, 2026-09-26). The exhausted-idle auto-clear
applies to `sweep`/`fix`/`versions` with `--trigger` ≠ `manual`, and the cleared
pane then passes through the same busy/menu gate before anything is typed.

### Plan-authoring lessons (2026-08-18, bitnamilegacy-exit-phase1 incident)

- **Verify RBAC per kubectl SUBCOMMAND in plan Jobs.** `kubectl wait
  --for=delete pod/<name>` (and any by-name `get pod/<name>`) needs the `get`
  verb — `list`+`watch` is NOT enough. A selector-form
  `kubectl wait --for=delete pod -l <sel>` rides `list`. Dry-run the exact
  commands under the Job's ServiceAccount (`kubectl auth can-i get pods
  --as=system:serviceaccount:<ns>:<sa>`) as a plan pre-check.
- **Scale-down/up Jobs must not strand the workload.** If a Job's init chain
  is scale-down → wait → work → scale-up, EVERY retry re-runs scale-down and a
  mid-chain failure leaves the app at 0 replicas until intervention. Either
  make scale-up unconditional (separate container/Job that always runs) or
  cap `backoffLimit` low and pair the plan with an explicit "restore replicas"
  rollback step.
- **A plan's "resource X unchanged, re-verified" claim is an assertion to
  RE-TEST at execution time**, not a fact — the paperclip Role claim was wrong
  and cost a 15-min outage.

### Plan-authoring lessons (2026-10-04, mariadb roll + nextcloud-redis run)

- **A DB bounce may restart dependent tenants ONCE; write the gate for that, not
  for zero (F-9ab5f80f).** On the 2026-10-03 `databases/mariadb` roll five
  `my-software-showcase` Rails tenants restarted once during a ~1 min bounce:
  the single-threaded app server queued the liveness request behind DB-blocked
  readiness requests and the kubelet killed a healthy process. The root cause is
  fixed (`f515915c`: Rails liveness is now `tcpSocket`, readiness stays DB-aware),
  but any plan that bounces a shared database must still (a) bound each consumer
  at **<= 1 restart** during the bounce instead of asserting 0, and fail only on a
  second restart or a pod still not Ready after the bounce settles, and (b) build
  a processlist/connection-count tenant baseline from the **persistent-pool**
  users only. PHP tenants (`uzeit-de`; `globalmobility`/`ibgastro` until their
  2026-10-04 decommission) connect per request, so their users are absent from any snapshot that happens to fall
  between requests -- counting them makes the baseline flap and the gate lie.
- **Resuming a suspended HelmRelease re-renders its chart CronJobs and UNDOES a
  manual CronJob suspend.** A plan that suspends an HR (`flux suspend hr`) and
  ALSO suspends a chart-owned CronJob (`kubectl patch cronjob ... suspend:true`,
  e.g. `nextcloud-cron` to quiesce the app) loses the CronJob suspend the moment
  the HR is resumed: helm-controller re-applies the rendered CronJob with
  `suspend: false`, and the job can fire mid-procedure. Every plan that does
  both must **re-assert the CronJob suspend immediately after each in-plan HR
  resume** (and read it back: `kubectl get cronjob <name> -o
  jsonpath='{.spec.suspend}'` == `true`) until the step that intends to
  un-suspend it. Observed on the nextcloud-redis-hardening run (2026-10-03).

## 8) Diagnose Examples

```bash
# Full machine-readable schedule state
.venv/bin/python3 runbooks/maintenance-plan.py --json | python3 -m json.tool

# What is queued for the next window?
.venv/bin/python3 runbooks/maintenance-plan.py --json | python3 -c "import sys,json;d=json.load(sys.stdin);w=d['next_windows'][0]['slot'];print(w, d['scheduled'].get(w, []))"
```

## 9) Health Check

```bash
python3 -c "import yaml;yaml.safe_load(open('runbooks/maintenance-windows.yaml'));print('schedule OK')"
.venv/bin/python3 runbooks/maintenance-plan.py >/dev/null && echo "reconciler OK"
ls runbooks/maintenance/plans/*.md 2>/dev/null | grep -v README | wc -l  # active plans
```

## 10) Security Check

- The reconciler + planners are **read-only** against the cluster; the only
  writes are plan files under `runbooks/maintenance/plans/`.
- Execution runs only the operator-approved sequence, one plan at a time, via
  GitOps through `cberg-agent`; nothing here decrypts secrets outside the normal
  SOPS flow.
- Non-safe updates are operator go/no-go by default; only derived AUTO-*
  classes run without asking (see Execution posture above). To disable ALL
  self-running: empty the `classes:` map in `runbooks/autonomy-policy.yaml`
  (or delete the file — fail-safe routes everything to HUMAN-GATED).
- Node-reboot plans run only in an `allow_reboot: true` window and follow
  `docs/sops/talos-upgrade.md`.

## 11) Rollback Plan

```bash
# Pause the whole pipeline: nothing auto-executes anyway (operator go/no-go).
# To stop new plans being created, remove the rule-4d planner dispatch from
# .claude/agents/daily-operation.md (the reconciler stays, still reporting).

# Undo an executed plan: each plan carries its own Rollback section —
# git revert the upgrade commit + confirm restore (Flux reconciles).

# Reschedule everything: clear `window:`/`status:` back to draft in the plan
# frontmatter; the reconciler re-queues them.
```

## 12) References

- Schedule: `runbooks/maintenance-windows.yaml`
- Plans + schema: `runbooks/maintenance/plans/` (README.md)
- Reconciler: `runbooks/maintenance-plan.py`
- On-demand NOW runs: `runbooks/run-now.py` (preflight + stamp), OpenClaw skills
  `home-operation run --issue` / `maintenance-window run-now`
- Agents: `.claude/agents/{upgrade-planner-agent,maintenance-window-agent}.md`
- Sweep hook: `.claude/agents/daily-operation.md` rule 4d
- Upstream of the pipeline: `docs/sops/auto-update.md`
- Plan premise command rules (what `plan-premises.py` accepts or refuses): `runbooks/maintenance/plans/README.md` section "Premise commands: what the runner accepts"
- Per-upgrade procedure the plans follow: `docs/sops/application-update.md`,
  `docs/sops/talos-upgrade.md`

## Version History

| Version | Date | Change |
|---|---|---|
| 2026.12.14 | 2026-12-14 | **Attended windows loosened (operator).** sat-attended 90→180m, sun-attended 200→240m, `capacity_risk` 6→10 on both. In serial windows (attended + on-demand) a namespace/shared-surface overlap is a `SERIALIZE` run-order note (`serialize_notes` in `maintenance-plan.py --json`), not an `INTERFERENCE` warning, unless both plans name the same object in `touches.resources` or both touch `SHARED_INFRA_FLOOR` infra; nightly keeps the strict rule. `conflicts_with` narrowed in meaning to "cannot share a window even serially". Reason: 11 vetted plans sat one per weekend into late January, past their review life. Test `runbooks/tests/test-maintenance-plan-serial-interference.py`. |
| 2026.12.12 | 2026-12-12 | **Retry re-fires a run that died with its row open.** On 12-09/10/11 the nightly `claude -p` run was killed ~10 min after its last turn (background-task ceiling, fixed in `240aa681b`), leaving its Step 0 row at outcome=running; the 05:45 retry treated ANY row as picked up and no-op'd three mornings, nothing paged. `maintenance-window retry` now treats an open `running` row older than 75 min as a candidate and re-fires only on POSITIVE proof of death: the headless dispatcher pane shows `HEADLESS_EXITED` for today's newest `mw-<slot>` run. It then finalizes that row `aborted` in the pod (WRITER DSN, one UPDATE by id that only matches a still-open row) BEFORE re-firing headless-only, with a banner telling the agent not to finalize it again. A run still in flight is a no-op; unprovable liveness is exit 15 with nothing touched, so the failureAlert pages. Test `runbooks/tests/test-mw-retry-stale-row.py`. |
| 2026.12.08 | 2026-12-08 | **A recorded waiver pushes liveness too.** `window-run-record.py --outcome waived` now best-effort pushes the Pushgateway job `maintenance-window-liveness` after the ledger write, gated by the pure `should_push_liveness()` (finalize OR waived; plain inserts and `running` opens still do not push). Before, a waiver left Prometheus on the old snapshot and `MaintenanceWindowMissed*` kept firing until an unrelated finalize or sweep pushed. Test `runbooks/tests/test-window-run-waiver-pushes-liveness.py` (fails against the previous code). |
| 2026.11.28 | 2026-11-28 | **Liveness metrics refreshed by every finalized window.** `window-run-record.py --finalize` now best-effort pushes the Pushgateway job `maintenance-window-liveness` (reusing `sweep-run.push_liveness_metrics`, loaded by path) after the ledger write succeeds, so `MaintenanceWindowMissed*` no longer reads a snapshot up to 48h old (previously only `sweep-run.py --reconcile-only` pushed). Never raises, exit code unchanged, one stderr line; on failure the old snapshot ages and `MaintenanceWindowLivenessStale` still pages at 50h. Test `runbooks/tests/test-window-run-liveness-push.py`. |
| 2026.11.25 | 2026-11-25 | **Plan refinement + supply (operator direction).** New `plan-refine.py` run as Step 0a of EVERY window (plan files only; Step 0 safe-update apply still first to change the cluster): mechanical repairs (patch retarget, dead conflicts_with, bounded review extension), `needs_replan` flag + planner queue for the rest; `effective_review()`/`needs_replan` honoured by SD-10/SD-11; `plan-generate.py` templates (stateless, db-backed with restore proof); planner/review caps per calendar day; WEEKEND-ATTENDED auto-slotting in `window-scheduler.py`. Tests `test-plan-refine.py`, `test-plan-generate.py`, `test-window-scheduler-weekend.py`. |
| 2026.11.07 | 2026-11-07 | **Running-row poll budget 300s -> 480s** (`maintenance-window.py`, `_confirm_timeout`), with the measured latency table and budget arithmetic in §Completion poll; the nightly of 2026-11-07 raised exit 12 although the window ran (row at +330s). The ops-sweep recovery SOP is `docs/sops/operation-sweep-cron.md`. |
| 2026.10.25 | 2026-10-25 | **Docs only.** Pointer to the planner-facing rules for premise commands (refused constructs, allowlist, `expect_*` semantics, worked examples); no runner behaviour changed. |
| 2026.10.13 | 2026-10-13 | **Deliberate skips are WAIVED, not faked (operator decision, vacation).** New `window_runs` outcome `waived` (insert-only, reason in notes mandatory, past dates only, `ad-hoc` trigger): removes the occurrence from `window_runs_missing_count`, counted in the new `window_runs_waived_count`, never counted as a run and never covers another slot. `ops-retro.py` reports it on its own line. Test `runbooks/tests/test-window-liveness-waived.py`. |
| 2026.10.04 | 2026-10-04 | **Two plan-authoring lessons (§7).** (a) DB-bounce gates bound each consumer at <=1 restart and build the tenant baseline from persistent-pool users only -- per-request PHP connections excluded (F-9ab5f80f; Rails liveness root cause fixed in `f515915c`). (b) Resuming a suspended HelmRelease re-renders chart CronJobs and undoes a manual CronJob suspend -- re-assert it after every in-plan HR resume (nextcloud-redis-hardening run). |
| 2026.09.28 | 2026-09-28 | **Headless dispatcher auto-starts (operator: "fix the open points").** It died with every Mac reboot or iTerm restart, silently sending crons back to the busy console. Now a LaunchAgent (`com.cberg.headless-dispatcher`, user `mu`, KeepAlive) keeps iTerm running and an iTerm AutoLaunch script keeps a dispatcher session open inside it (files in `runbooks/launchd/`). osascript from launchd was rejected: it needs an Automation grant nobody can click after an unattended reboot. §7 gains install/check/uninstall. |
| 2026.09.28 | 2026-09-28 | **An on-demand run covers an attended slot only by explicit `absorbs <slot>:<date>` (operator decision).** Liveness paged `sat-attended:2026-09-26` missed although the 09-26 NOW run (window_runs 48) declared it absorbed. A terminal, non-aborted `now`/ad-hoc row whose notes carry the token for its own Berlin date now covers that slot; no implicit coverage. Test `runbooks/tests/test-window-liveness-now-absorbs-attended.py`. |
| 2026.09.27 | 2026-09-27 | **SD-10: low-risk reviewed plans auto-run in the nightly window without a GO (throughput program item D).** New `review: ready-for-go@<date>` frontmatter (written by rule 4d0b), `preapproved_low_risk` policy block (`autonomy-policy.yaml` `2026.09.27`), `maintenance-plan.py::preapproval()` + `preapproved_low_risk` JSON key, scheduler routes them to nightly, `autonomy-record.py eligible` honours it, morning-report issue after the run. Medium/high risk, reboots and capability changes still need a GO. |
| 2026.09.26 | 2026-09-26 | **`operation` gates on busy/menu (F-28af989d).** The §7 "known gap": `operation sweep|fix|versions` sent ctrl+u and the prompt into a busy or menu pane. They now refuse with **exit 13** (8 is `restart`'s "survived TERM and KILL"), nothing typed, cron and manual alike; exhausted-idle auto-clear for unattended runs unchanged and followed by the same gate. §7 gains an `operation` exit-code table. Test `runbooks/tests/test-openclaw-console-delivery.py`. |
| 2026.09.26 | 2026-09-26 | **Retry refusals page (operator decision).** `maintenance-window retry` used to no-op with exit 0 when the occurrence was LOST but the console was busy or in a menu, which left the 01:30 alert as the only same-day signal. It now exits 8, nothing typed, with a message naming the lost (slot, date), so the retry cron's failureAlert fires. An exhausted pane that cannot be auto-cleared still exits 4, now with the same LOST wording. When a row exists, retry stays a no-op with exit 0. Test `runbooks/tests/test-openclaw-console-delivery.py`. |
| 2026.09.26 | 2026-09-26 | **A same-day on-demand run covers the nightly (operator decision).** `expected_slots`/`missing_window_runs` counted `(nightly, date)` missed unless a nightly row existed, so a day spent in an attended NOW run paged a missed nightly although Step 0 ran. A completed, non-aborted `now`/ad-hoc row on the same Europe/Berlin date (of `started_at`) now covers it; open or aborted rows do not; sat/sun are not covered. Same function feeds the Pushgateway liveness push. Test `runbooks/tests/test-window-liveness-now-covers-nightly.py`. |
| 2026.09.25 | 2026-09-25 | **Ops-console delivery states (F-b8c6b6d6, F-7d9b201b).** `maintenance-window run` typed the nightly prompt into a mid-turn console (skipping only `/clear`, still sending ctrl+u) and exited ok — 09-21/09-22 lost; the busy marker `" esc to "` matched menus and missed `Waiting for N background agents`. Now one pure `classify_pane` in both skills: run refuses exit 8 on busy/menu, nothing typed; cron runs poll ≤300s for the Step 0 running row (exit 12/11); an exhausted-but-idle pane with an empty input is auto-`/clear`ed for unattended runs (operator decision) instead of exit 4; `classify` verb; new §7 subsection + test `runbooks/tests/test-openclaw-console-delivery.py`. |
| 2026.09.25 | 2026-09-25 | **Failure-alert cooldown < period (F-e6dda67f).** The nightly driver cron's `failureAlert.cooldownMs` equalled its 24h period, so the 09-24 failure landed 0.3s inside the cooldown and was swallowed; the nightly retry cron had no failureAlert. Live: nightly 24h→20h, retry gained a Telegram alert (20h), sweep cron `8163c139` 24h→44h; sat/sun (weekly, 24h) already compliant. `window-crons.py --render` now emits the alert flags and `--check` asserts presence + cooldown < period (`runbooks/tests/test-window-cron-failure-alert.py`). |
| 2026.09.22 | 2026-09-22 | **§7 had no row for a DRIFTED plan — the case where the held update retargets after the plan was written (F-e1002c61).** The word "drift" appeared nowhere in this SOP. `maintenance-plan.py` files a drifted plan under the same **STALE plans** headline as the age-based case, but the two need opposite responses, and the single row present ("PR target moved / >stale_after_days old → re-run the planner; supersede the old file") taught the wrong one for the more common case: superseding a drifted plan raises `DEAD-REF` on every `depends_on`/`conflicts_with` naming it, drops its `window:` stamp and its home-operation go/no-go issue key, and abandons its `finding_refs` ownership claim. Split into two rows keyed on which fields the reconciler entry actually carries (`plan_target`+`now_target` = refresh in place; `reason: unused > stale_after_days` = nothing moved), and mirrored as a new section in `runbooks/maintenance/plans/README.md`. |
| 2026.09.13 | 2026-09-13 | **Two stale assertions corrected, both of a kind that has already cost a window.** (a) §1 said the auto-updater "merges SAFE patch/minor updates on the scheduled sweep" — the retired "sweep-applies" model; the sweep is READ-ONLY and safe updates land at Step 0 of every window, as §2 of this same SOP already said. (b) §Execution posture still said AUTO-NIGHT "runs unattended in `mode: unattended` windows" — the exact wording `d147b1ce` removed from `maintenance-window-agent.md`, `autonomy-policy.yaml` and `maintenance-windows.yaml` on 2026-09-12 because, being the stricter of two contradictory rules, it meant a cron-fired ATTENDED window could execute NOTHING. This SOP was the fourth site and was missed. |
| 2026.09.14 | 2026-09-14 | **Lost-occurrence retry + in-flight rows.** A window may declare `retry_after_min` (nightly: 135 → 05:45); `window-crons.py --render` then also emits a `Maintenance Window — <id> retry` cron and `--check` asserts it. The retry verb (`maintenance-window retry --window <id>`, in the OpenClaw skill) no-ops when ANY `window_runs` row exists for (slot, today) — including the new `--outcome running` row the window agent now writes at Step 0 start and closes with `--finalize` — and fails closed on an unreadable ledger. `maintenance-plan.py` reports a never-finalized running row under `window_liveness.stuck`. Also: scheduler refuses plans with absent/failing premises; nightly window dispatches planners for `needs_plan` items; two aborts on one plan in a window → blocked; every executed plan is recorded via `autonomy-record.py` before the finalize (ledger backfilled with 24 audited executions; chart/image AUTO-NIGHT graduated). Operator-approved mechanics; no gate/threshold/deny rule changed. |
| 2026.09.15 | 2026-09-15 | **Active NOW trigger (operator request).** The say-so path existed but was dead: `home-operation run --issue` resolved the issue to its SCHEDULED window id and fired a normal window run (which found nothing due today and went idle), and both skills still named the retired `tue-early`/`thu-early`/`sun-window` ids. Now: top-level `on_demand:` slot `now` in `maintenance-windows.yaml` (attended, no reboot, serial, 480m ceiling; outside `windows:` so cron parity, liveness and the scheduler are untouched); `validate_plans` accepts `now:<date>` refs; stuck detection uses the ceiling for `now` rows; new `runbooks/run-now.py` (fail-closed preflight + deterministic serial order with conflict-pair settle flags + frontmatter-only stamp); `home-operation run --issue` records/re-scopes the approval to `now:<today>` and calls the new `maintenance-window run-now` verb, which refuses a mid-turn console and never /clears; hardened after adversarial review: `run --issue` needs an EXACT key (a substring once approved the wrong plan), `run-now` refuses while ANY open `now` window_runs row exists, whatever its run_date — an evening run waiting overnight is dated yesterday; a stale row must be finalized first (exit 10, the refusal names the row's run_date + started_at; unreadable ledger exit 7), a failed dispatch undoes the say-so (new approvals withdrawn, re-scoped GOs get their window back), `--no-push` writes nothing, preflight refuses plans already stamped `now:<today>` without `--operator-go --resume`, `sequence` carries `depends_on_in_run` and a step whose dependency was not green is not started, `--operator-go` consent is written into the running row, `run/retry --window now` are refused; window agent gained an "On-demand NOW runs" section (row first, Step 0 still first, only the named plans, `--supervised`, finalize `--slot now`). Retired window ids are refused with their replacement. |
| 2026.09.11 | 2026-09-11 | `CHANNEL_RULES` is now **membership, not a predicate**. The `"stable": "odd-minor"` rule for scrypted was DISPROVED (~17 even-minor releases carry `prerelease=false`) and, worse, failed OPEN: a Release-less ODD-minor dev tag scored stable and would have been applied UNATTENDED at Step 0 onto a privileged NVR, with the `auto-update-policy.yaml` deny rule as the only thing holding the door. Stable-ness depends on whether upstream published a non-prerelease Release for that EXACT tag — which no version string can answer — so membership alone is the hold. Membership stays offline-decidable, which the window agent requires. |
| 2026.09.05 | 2026-09-05 | Documented the **RISK-CLASS STACKING** detector (`656ffef8`): >1 irreversible plan (`rollback_class` one-way/backup-restore) in one slot has no rollback path for the window; quiet on a single irreversible plan and on git-revert rollbacks. Blast radius is set by reversibility, not namespace. |
| 2026.07.25 | 2026-07-25 | Initial SOP. 3 windows/week; per-held-update planner agent; window agent vets interference + side effects, sequences, operator go/no-go; sweep reconciles + reports the schedule. |
| 2026.08.02 | 2026-08-02 | Added `coverage.py` no-cracks guarantee (AUTO/PLAN/REBUILD/HELD/CRACK lanes; window-agent Step 0 hybrid PR-merge-or-direct-bump; sweep rule 4d0 dispatches a planner for the full non-safe universe + pages on any CRACK). Aggressive-drain schedule: added Sat window (4/week), raised weekday `capacity_risk` 4→6; slot by reboot-need not risk. |
| 2026.08.19 | 2026-08-19 | Documented the **AUTO-lane disqualifiers** (pre-release channel gate incl. `CHANNEL_RULES`, 0.x release-line moves, chart↔image lockstep) and the two troubleshooting rows for them + the past-dated `next window` bug (F-f95a8b52). |
| 2026.08.26 | 2026-08-26 | **Reshape 7 -> 3** (P1.1): `nightly` 03:30 daily unattended replaces the five weekday slots (four of which never had a driving cron — the schedule was partly fictional); sat/sun stay attended. New enforcement: `window-crons.py --check` cron↔YAML parity + `window_runs` per-occurrence liveness, both asserted every sweep. GO auto-expiry in `home-operation tick`. |
| 2026.08.16 | 2026-08-16 | Cadence 4 windows/week -> **7 (daily)**: added Mon/Wed/Fri 05:00 60m no-reboot slots, all windows at `capacity_risk: 6`. Drains the plan queue to 2026-09-13 instead of late October. Soaks are NOT compressible by the extra slots. |
| 2026.08.23 | 2026-08-23 | **Approval revocation**: `resolve --by cleared|denied|superseded|manual` now VOIDS the decision, and `decisions --pending-exec` excludes resolved issues. Previously a revoked GO (and any issue auto-closed by `reconcile`) stayed readable as live authorization — found on `bitnamilegacy-exit-nextcloud-db`, a high-risk DB migration whose 2026-08-19 GO survived its own rollback. |
