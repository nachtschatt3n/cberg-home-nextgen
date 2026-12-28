# SOP: auto-update — SAFE Renovate PRs auto-applied at Step 0 of each maintenance window (sweep is read-only)

> Version: `2026.12.28`
> Last Updated: `2026-12-28`

## 1) Description

Step 0 of EVERY maintenance window auto-applies the *safe* subset of open
Renovate PRs so the cluster stays current without the operator hand-merging
every patch/minor bump — while a mis-classified "safe" update (e.g. a patch tag
that is actually breaking) is still held for review.

**The sweep does NOT apply anything.** That changed on 2026-07-31 and the older
"sweep-applies" wording here outlived it. The `daily-operation` sweep is
READ-ONLY: it DRY-RUNS this script (rule 4c) purely to report what will land in
the next window. The `maintenance-window-agent` is what applies, at Step 0 of
every window including the unattended nightly one — so safe updates land DAILY,
not once per 48h sweep. A reader who trusts the old wording will scope a window
run to "just the assigned plans" and silently skip Step 0.

The engine is `runbooks/auto-update.py`. It is **strict deny-by-default**: a PR
merges only when every gate passes. **Where it APPLIES (updated 2026-07-31):**
safe updates land in the **maintenance windows** — the `maintenance-window-agent`
runs `AUTO_UPDATE_APPLY=1 auto-update.py --apply` at Step 0 of every maintenance
window (daily since 2026-08-16 — `runbooks/maintenance-windows.yaml`). The
daily **sweep is read-only** and only DRY-RUNS the engine (rule 4c) to report
what will land next window. This split keeps observability read-only
while safe patch/minor bumps still flow automatically on the window cadence.

The core requirement — *"assess the safe level correctly"* — is met by the parse
gate plus four independent gates, not the semver label alone: the label is
necessary but not sufficient (affine `0.27.3` is a "patch" that ships a
breaking `env→config.json` change; it is caught by both the deny-list and the
release-notes scan).

Related: `runbooks/version-check.md`, `.github/renovate.json5`,
`docs/sops/monitoring.md` (alert authoring), `docs/sops/new-deployment-blueprint.md`,
`docs/sops/immutable-job-image-bumps.md` — an auto-applied image bump that
lands on a **Job** wedges the whole Flux Kustomization (`spec.template ...
field is immutable`) and every later change to it stops reconciling silently;
that SOP has the `vN`-rename fix and the detection command.

## 2) Overview

- **What runs:** `runbooks/auto-update.py` (+ `runbooks/auto-update-policy.yaml`).
- **Who APPLIES it:** the `maintenance-window-agent`, at Step 0 of every
  window (`AUTO_UPDATE_APPLY=1 auto-update.py --apply`), before any assigned
  plan runs. This is the only actor that merges.
- **Who DRY-RUNS it:** the `daily-operation` sweep orchestrator, rule 4c, after
  the version specialist finishes and the verdict is reconciled. Report only —
  the sweep never applies.
- **The parse gate + four gates (ALL must pass):**
  0. **G0 parse** — the PR title must attribute the bump to exactly ONE
     component and ONE full target version. Two shapes are accepted:
     - **spanned** — `update <dep> ( <cur> → <new> )`, from the custom
       `commitMessageExtra` on the docker/helm/github-release `packageRules`
       in `.github/renovate.json5`.
     - **bare** — `update <dep> to <x.y.z>`, Renovate's DEFAULT extra for any
       dep NOT matched by those rules. Accepted only when the dep is a SINGLE
       token (so `update <groupName> group to vX` can never match) and the
       target is a FULL dotted version (so a major rendered as `to v2`, or
       `to latest`, is still refused). `cur` is reported as `?` with
       `cur_known=false` — nothing gates on it; safe/unsafe comes from the
       PR's update-type LABEL.

     Anything else → `gate=parse` hold. A `gate=parse` hold is now a genuine
     attribution failure, not a rendering artifact (memory:
     `feedback_version_attribution`).
  1. **G1 type** — `update_type ∈ {patch, minor}` (from the Renovate label).
     major / digest / unknown / security → hold.
  2. **G2 policy** — depName not blocked by a `deny` rule in
     `auto-update-policy.yaml`. Deny globs match **anywhere** in the dep path
     (so `siderolabs/*` blocks `ghcr.io/siderolabs/installer`). A rule may set
     `max: patch` to allow patches but hold minors of that component.
  3. **G3 breaking** — NO breaking-change signal in the PR's target release
     notes. Reuses `check-all-versions.py`'s `fetch_release_notes` +
     `detect_breaking_changes`. Notes that cannot be read fail CLOSED
     (`gate=breaking-unverified`, PLAN) unless the component has earned
     autonomy (§2a, §2b "Fail closed").
  3s. **G3s structural** — NO migration/schema signal in the DIFF between the
     current and target tags (compare API: a file ADDED under a migrations
     directory, or an added `SCHEMA_VERSION`-style constant; F-ea1000ff). A
     positive signal holds (`gate=structural`, AUTO-BACKUP-GATED or PLAN, §2b).
     **An unreadable diff FAILS CLOSED (F-d614133c, 2026-12-12)** — it used to
     fall through to G4 and merge as `safe` with a "(diff not inspected …)"
     suffix, and at a 0/5000 GitHub rate limit three PRs held minutes earlier
     for a migration were rated safe. `structural_signal()` now returns
     `(signals, resolved, note, transient)`, the flag decided from the GitHub
     seam's return values (None = unknowable, 404 = definitive), never from
     message text:
     - **transient** (GitHub unreachable, rate-limited, API error, scan
       exception) → hold `gate=structural-unverified`, **lane WAIT**. The gate
       re-runs every window, so it is retried automatically; earned autonomy
       does NOT lift it (a track record says nothing about whether THIS
       release ships a migration, and the answer is one window away).
     - **permanent** (no base version in the title, no source repository
       mapped, repository 404, no git tag for either side, truncated git tree,
       more schema-named files than the fetch cap) → G3's rule for unreadable
       notes: lands only with **earned autonomy** (reason names the gap),
       else hold `gate=structural-unverified`, **lane PLAN**. Waiting cannot
       resolve these, so earned autonomy is the exit, exactly as for G3.
     The result carries `structural_unresolved: transient|permanent`. The
     direct-bump lane (`coverage.py`) is unchanged: it consults G3s only when
     the notes were read or autonomy was earned, and annotates an unread diff
     (its 2026-09-22 decision that a GitHub outage must not freeze that lane).
  4. **G4 ci** — PR `mergeable == MERGEABLE` and every CI check green. The
     render check is the **`Flate Render Gate`** job of
     `.github/workflows/flux-local.yaml` (flate renders every HelmRelease and
     Kustomization on each PR), so green = the manifest actually renders. The
     EOL `flux-local test` job was retired 2026-09-23 (F-6b1dd22b); the file
     keeps its name because the flux-local *diff* jobs still live there, and
     they are not a gate. Pending checks → hold this cycle (passes next
     cycle); failing checks → hold. The gate is **all-or-nothing across the
     whole rollup** and **names no check** — nothing is required by name and
     nothing is ignored by name — so a red workflow that has nothing to do
     with the bump still holds the PR (see §7 for the lane-wide failure that
     hides behind a legitimate-looking per-PR hold), and a check run that a
     since-removed job left on the PR's head SHA still holds it until a fresh
     run (reopen or rebase); the hold reason names that case explicitly.
- **G5 age**: a supply-chain cooldown — nothing may land in the unattended
  nightly lane until it has been public for `minimum_release_age_hours` (48h,
  policy-set 2026-08-26) — **24h for a PATCH** since 2026-09-27
  (`minimum_release_age_hours_by_type`, see §2a). **Unknown age HOLDS, in both
  lanes.** A security-driven bump skips it in both lanes (§2a).

  G5 has TWO implementations, because there are two lanes and they measure
  different objects:

  - **PR lane** (`auto-update.py`): the PR's newest Renovate commit must be ≥
    the cooldown. Measured from the NEWEST commit, so a retargeted PR cannot
    inherit its old target's age. CVE/security bumps waive it (age 0).
  - **Direct-bump lane** (`coverage.py::direct_bump_age_gate`): a direct bump
    has no PR and therefore no commit to measure, so it ages the **artifact's
    publish date** instead:
    - **images** — `image_publish_age_hours()`. `docker.io` reads the Hub tag's
      `last_updated`; every other registry reads the image config blob's
      `created` via `_oci_created()`, which walks a multi-arch index and skips
      the attestation/SBOM children (their platform is `unknown` and they carry
      no config blob, so picking `manifests[0]` blindly 404s). An app can index
      several repos, so the gate takes the **youngest** age across every repo
      that actually carries the target tag, and names that repo in the hold
      reason.
    - **charts** — `chart_publish_age_hours()`. An HTTP chart repo publishes a
      per-version `created` in `index.yaml`. An `oci://` chart has no
      `index.yaml`, but `helm push` stamps the standard OCI annotation
      `org.opencontainers.image.created` on the chart manifest, and
      `_oci_chart_created()` reads it (`5c53e313`, F-88bf8743). `docker.io`'s
      split registry/token hosts are handled; everything else is same-host.

  **Why the chart half is worth knowing:** before `5c53e313` every `oci://`
  source short-circuited to `None`, and since unknown age is hold-fail-safe
  that made the hold **permanent rather than timed** — the component could never
  elapse the cooldown however old the release got, while the hold reason read
  like a countdown that was never counting. Resolving the date turns it back
  into a bounded wait. Verified live 2026-09-22 against
  `oci://ghcr.io/prometheus-community/charts` / `kube-prometheus-stack`:
  `90.0.0 → 367.2h`, `90.2.0 → 222.0h`, and a non-existent version → `None`.

  Fail-safe runs one way only: `_oci_chart_created()` returns `None` on ANY
  failure (unsupported registry, auth, missing annotation), so anything
  unverifiable still holds. This widens what can be VERIFIED, never what is let
  through — a future refactor returning `0.0` or `now()` on failure would invert
  every unreachable registry into an instant cooldown PASS, which is exactly
  what `runbooks/tests/test-oci-chart-age.py` asserts against in both
  directions.

  > **Superseded 2026-09-27 by the security fast lane (§2a)** for any bump whose
> current tag has an open "newer upstream tag available" finding — both lanes
> now read that from `sweep_findings`. The note below still describes
> `age_waive`, which remains for the cases the finding cannot express.
>
> **The security waiver cannot fire in the direct-bump lane.** It reads a
  > security marker out of the **Renovate PR title**, and the no-PR direct-bump
  > half (`coverage.py`) has no title to read — so a bump that *is* the
  > remediation for an open finding is held by G5 for the full 48h precisely
  > when speed matters. The only lever is `age_waive` in
  > `runbooks/auto-update-policy.yaml`: a **retroactive, permanent,
  > per-component** glob allowlist, so it never helps the first time a
  > component needs it. Hit three times in two days —
  > `3118a96f` (mealie, paperless-ngx) and `e813bba0` (music-assistant).
  >
  > Before waiving, confirm the held bump really is the fix (the flagged tag is
  > the *current* one and the held tag is the remediation), then add the glob
  > with a comment naming the finding ref. Note what you are buying: the waiver
  > is permanent and applies to **all** future bumps of that component, not just
  > security ones — revisit if the component starts shipping regressions.
  >
  > ```bash
  > .venv/bin/python3 runbooks/auto-update.py --json | python3 -c \
  >   "import sys,json; d=json.load(sys.stdin); print([(c['dep'],c['gate']) for c in d['held'] if c['gate']=='G5'])"
  > ```
- **Apply guard:** merges + git ops happen ONLY when `--apply` is passed AND
  `SWEEP_TRIGGER=cron` (or `AUTO_UPDATE_APPLY=1` for an explicit operator run).
  Otherwise dry-run.
- **Post-apply gate:** after the batch merges → `git pull` → `flux reconcile`
  the affected kustomizations → wait `AUTO_UPDATE_RECONCILE_WAIT` (default 150s)
  → **settle** (see below) → assert Flux HR/Ks Ready + no CrashLoop/ImagePull/high-restart pods in the
  affected namespaces. On a PERSISTENT failure → `git revert` the batch, re-reconcile, emit a
  **critical** finding, and route an `auto_update_revert` issue (keyed on the
  finding_id) to OpenClaw's `home-operation` skill for the operator — with
  `runbooks/lib/notify.py` as the fallback if the openclaw pod is down (see
  `docs/sops/maintenance-windows.md` for the contract). Exit codes: `0` ok,
  `2` applied-then-reverted, `3` gate failed and at least one merge could NOT
  be reverted (named under `LEFT MERGED` in the log, the finding and the
  issue -- revert it by hand), `1` error / nothing merged.
- **Pre-apply baseline + fail-closed apply (2026-10-26):** before ANY merge the
  script (a) reads each safe PR's changed-file list -- a PR whose list is
  unreadable is NOT merged (its gate scope would be unknown) -- and (b) takes a
  baseline reading: Flux objects already not-Ready / not settled cluster-wide,
  pods already unhealthy in the affected namespaces, and every container's
  `restartCount`. An unreadable baseline merges NOTHING. Pre-existing problems
  are excluded from the verdict and reported (`preexisting` in `--json`). Any
  exception after the first merge is treated as a failed gate: the batch is
  reverted (newest first; a sha `gh` did not return is resolved from the
  `(#N)` subject on `origin/main`), and anything that cannot be reverted --
  including a revert that could not be pushed -- is reported as LEFT MERGED
  with its reason (exit `3`), never silently kept.
- **Settle window (2026-10-23, F-6c3043f9; hardened 2026-10-26):** the gate
  never judges a single reading. It polls every `AUTO_UPDATE_SETTLE_POLL` (30s)
  for up to `AUTO_UPDATE_SETTLE_TIMEOUT` (600s).
  - **Settled = 2 CONSECUTIVE clean readings** (`CLEAN_READINGS_REQUIRED`). One
    clean reading is not enough: a container killed by its liveness probe or
    crashing 20-60 s after start reads Running + not-ready with
    `restartCount < 5`, and the pre-2026-10-26 gate called that clean.
  - **A reading is clean only if**, after excluding the pre-apply baseline: no
    in-scope pod is not-ready (pods in phase `Succeeded` and terminating pods
    are ignored), no container's `restartCount` rose versus the baseline (a
    pod created by the rollout has baseline 0), no Flux object is
    `Ready=False` or `Ready=Unknown`, no HelmRelease is `Reconciling=True`,
    and every list (`kubectl get pods` per namespace, Flux Kustomizations and
    HelmReleases) was readable and parsed. An unreadable list or a reading
    that raises is a not-clean key, never "healthy".
  - **Hard signals** fail after 3 consecutive identical readings (about 60s):
    CrashLoop/ImagePull/CreateContainer* waiting containers (init containers
    included), `phase=Failed`, >= 5 restarts and not ready, and HelmRelease
    remediation exhaustion read from the **`Stalled`** condition with reason
    `RetriesExceeded` or `MissingRollbackTarget`. In helm-controller v2
    (installed v1.6.5) those reasons are set by `conditions.MarkStalled` in
    `internal/reconcile/atomic_release.go`; the `Ready` condition then carries
    `UpgradeFailed` / `RollbackSucceeded`, so the old check of the Ready
    reason for `RetriesExceeded` could never fire.
  - **Soft (not-clean) keys fail only when they PERSIST**: present in two
    consecutive readings once the window is over. Flux convergence lag
    ("dependency revision not up to date" / `ReconciliationFailed`, produced by
    concurrent pushes to `main` from other sessions) clears on re-poll and
    does NOT revert -- the 2026-10-23 incident behaviour is preserved. A
    `restartCount` rise never clears, so it reverts at window end.
  - **After the window**, up to 3 grace readings (`SETTLE_GRACE_POLLS`) may
    confirm either verdict. If neither 2 clean readings nor a persistent key
    appears (a flapping state), the gate **fails closed**: "health did not
    settle".
  - **Pre-existing exclusion:** Flux keys are cluster-wide, so objects already
    failing before the apply would otherwise revert every batch. They are
    excluded by exact key (an HR that was `Ready=False` and escalates to
    `Stalled` is a NEW key and still reverts) and pods unhealthy pre-apply are
    excluded as a whole object; all of them are reported.
  Implementation: `capture_baseline()` / `collect_health()` / `settle_health()`
  / `revert_batch()` / `_revert_and_alert()` in `runbooks/auto-update.py`;
  test `runbooks/tests/test-auto-update-settle-gate.py`.
- **Fail-safe:** if `auto-update-policy.yaml` is missing/unparseable, the engine
  **denies everything**.

## 2a) Fast lanes — earned autonomy, per-type cooldown, security bypass (2026-09-27)

Operator-approved throughput program, item B ("patches aren't keeping pace").
One shared module, `runbooks/lib/fast_lane.py`, used by BOTH lanes so they
cannot disagree. Policy knobs live in `auto-update-policy.yaml` (`2026.09.27`).

| Lane | Rule | Applies in |
|---|---|---|
| **per-type cooldown** | patch waits 24h, minor (and anything unlisted) 48h (`minimum_release_age_hours_by_type`). A malformed value falls back to the 48h base, never 0. | PR lane G5, direct-bump G5 |
| **security** | a NON-MAJOR bump whose CURRENT tag carries an open, non-accepted `sweep_findings` security row "`<repo>:<tag>`: N fixable CRITICAL\|HIGH CVE(s) — newer upstream tag available" skips the cooldown. Only the cooldown — G1-G4, G3/G3s and the health gate all still apply. The PR lane needs a KNOWN current tag (spanned title). `security_cooldown_bypass: true`. | both |
| **earned** | a patch/minor whose release notes could NOT be verified (`release notes unavailable`, or an unreadable G3 range) is still AUTO when the component has **>= 3 green and 0 reverted** rows in `component_autonomy` over **90 days** (`earned_autonomy`). A positive breaking or structural signal still holds it; the structural gate runs on this path too. Deny rules, 0.x minors, channel/pre-release holds and majors are decided BEFORE this and are never lifted. | direct-bump (the PR lane never held unverified notes) |

**The ledger** is `component_autonomy` in sweep_history (schema v9, init Job
`sweep-history-init-v9`): one row per applied item — `component`, `dep`,
`version`, `lane` (pr|direct-bump), `fast_lane` (earned|security|normal),
`outcome` (green|reverted), `finding_ref` (F-id only). `auto-update.py --apply`
writes its own rows; the window agent writes one per direct bump with
`autonomy-record.py component-record`. **A revert resets**: greens count only
after the latest revert, any revert inside 90 days disqualifies, and a batch
revert writes `reverted` for every component in the batch (the culprit is not
isolated — the conservative direction).

**Fail-safe.** Both lanes need `SWEEP_PG_DSN`. No DSN, table missing or a query
error => `fast_lane_sources` reads `unverified …` and that lane is OFF
(today's behaviour). The `--json` of both scripts carries `fast_lane` per item
(coverage also `fast_lane_counts`), which is what the retro counts
(`autonomy-record.py component-summary --days 7`).

**Kill switches** (git-tracked, bump `version`): delete `earned_autonomy`;
set `security_cooldown_bypass: false`; delete `minimum_release_age_hours_by_type`.

Tests: `runbooks/tests/test-fast-lane-earned-autonomy.py` (earned vs not, revert
resets, security bypass, a major never auto, both lanes).

**Same day, two G3/G2 fixes from the redis fleet planner.** (1) `redis:*-alpine`
had NO readable notes: `IMAGE_RELEASE_NOTES_PROJECTS` gains `redis ->
redis/redis`, and the new `IMAGE_TAG_FLAVOUR_SUFFIXES` + `release_tag_for()`
(check-all-versions.py) strip `-alpine` so `8.10.2-alpine` reads release
`8.10.2` (proven live 2026-09-27). (2) `*sure-redis*` deny rule with a `paths:`
list — a deny rule may now name repo files; the PR lane holds a PR changing
one (`path_block`, fail-safe hold when the file list is unreadable), because a
consumer-specific hold is invisible in a shared depName. Test:
`runbooks/tests/test-redis-notes-and-sure-redis-hold.py`.

## 2b) Graded risk model and outcome lanes (2026-11-25 rebuild)

Operator goal: most updates run by themselves in the nightly window; "if there is
no major breaking change, it can be done automatically". Only cluster core
(Longhorn, Cilium, Envoy/Gateway, CoreDNS, Talos/kubelet, Flux, external-dns)
stays attended. Standing rule, NOT weakened: interruption and downtime are fine;
DATA LOSS and FEATURE LOSS are not, and every irreversible data step needs a
VERIFIED restore path. Code: `runbooks/lib/update_risk.py` (pure functions),
called from `auto-update.py::classify` (PR lane) and `coverage.py::assign_lane`
(direct-bump lane). Tests: `test-update-risk-lanes.py`, `test-auto-update-parse-pr.py`.

**Outcome lanes** (`lane` on every auto-update result; `risk_lane` / `risk_lane_counts`
in `coverage.py --json` beside the unchanged legacy `lane`):

| Lane | Meaning | Who applies it |
|---|---|---|
| `AUTO` | no breaking evidence, reversible by `git revert` | nightly Step 0 (`auto-update.py --apply` / direct bump) |
| `AUTO-BACKUP-GATED` | a schema/data migration, BUT the component has a `data_protection` entry: tracked nightly dump job + a named restore proof | plan pipeline (`auto-backup-gated` class in `autonomy-policy.yaml`); runs `restore_proof` at runtime, applies only on PASS. `auto-update.py` never merges these |
| `PLAN` | real or unprovable breaking change, unknown class, true major, grouped PR, unreadable evidence | planner -> window agent |
| `WEEKEND-ATTENDED` | cluster core; set by `lane: weekend-attended` on the deny rule | attended weekend window |
| `WAIT` | not a risk lane: cooldown, CI pending, draft | self-resolves |

**Signals**
1. *Update type, read from the real title* (`parse_pr`): `!` marker or a major label =
   major; grouped titles and titles with no version span are PLAN with their own
   reason; a same-tag digest pair is `digest`. The only `parse_error` left is a title
   naming no dependency.
2. *Release-note breaking evidence, graded, not a heading match.* A "Breaking Changes"
   heading with nothing under it (or "None") is boilerplate and holds nothing. Each
   LISTED item is `acked` (policy `breaking_ack`: needle + measured evidence + hard
   `until`; an ack lacking either is inert; it clears only its own item),
   `untouched` (PATCH bumps only: a removal/rename item whose config tokens appear
   nowhere in this component's own manifests, and which carries no obligation
   wording such as "unless", "must", "default", "now requires"), or `blocking`
   (everything else, including any item naming no token we could check). An
   Upgrade/Migration section is advisory on a patch and blocking on a minor+ when it
   demands action.
3. *Migration + restore path.* A migration in the diff (G3s) is `AUTO-BACKUP-GATED`
   only if `data_protection` lists the component, its dump CronJob manifest exists in
   git, and it names a `restore_proof` (`runbooks/backup-restore-proof.py`, which
   restores the newest Completed Longhorn backup into a scratch volume and boots
   postgres on it; PostgreSQL-on-Longhorn only). A nightly dump alone is not a restore
   proof. No entry => PLAN.
4. *Blast radius*: deny-rule `lane:`. *Reversibility*: git-revert (AUTO) vs restore
   (AUTO-BACKUP-GATED / PLAN).
5. *Digest-only bumps*: `digest_bumps.stateless` (EXACT image match) is AUTO behind
   the `digest` cooldown (24h) + CI; `digest_bumps.stateful` (substring match, the safe
   direction) and anything unlisted is PLAN with the reason.

**Fail closed**: release notes unreadable => PLAN (`gate=breaking-unverified`) unless
the component has earned autonomy (section 2a); a diff unreadable for G3s =>
`gate=structural-unverified` — WAIT when the gap is transient (rate limit, outage;
retried next window, earned autonomy does not lift it), PLAN unless earned when it is
permanent (F-d614133c, §2 G3s); an unreadable PR file list, a policy
that does not parse, a protection entry whose dump job is not in git, a target that is
a floating series pointer or digest-twin of an `-rc` tag (`gate=prerelease`) => not
AUTO. The authentik fail-open (2026-09-22) is this branch, now tested.

**Held PRs get a plan (2026-12-28)**: an open Renovate PR no longer makes its item AUTO
by itself. `coverage.py` asks the engine, and a PR held by `breaking`,
`breaking-unverified`, `structural` or `structural-unverified` (not WAIT) is a PLAN item,
so a planner picks it up. Before, such an item was applied by nobody and planned by
nobody. Policy holds are not routed this way. Charts released from a monorepo are listed
in `CHART_NOTES_SOURCES`; they stay unverified when the chart moves its `appVersion`, when
the release body has no list item or heading, or when the release list does not reach back
to the running version. A 0.x minor is held (`gate=type`), as coverage already did. Test:
`runbooks/tests/test-pr-hold-routing-and-chart-notes.py`.

**Home Assistant**: `runbooks/lib/ha-integration-gate.py snapshot|compare` reads
config-entry states and per-integration entity availability before/after a bump (see
its docstring; tolerates entities already unavailable before and BLE trackers awaiting
adverts; reloads a failed entry once via the non-restarting endpoint; exits 1 with a
table on regression, 2 when it cannot read HA). Test: `test-ha-integration-gate.py`.

**Home Assistant voice link (owner decision 2026-12-12)**: after the integration gate
passes for a merged HA bump, `auto-update.py` runs `runbooks/lib/ha-voice-link-gate.py
run --apply --notify --not-before <merge time>` (6.5 min after the HA start: check the
four voice satellites, press only a listed satellite restart button, max 2 per device,
re-check with positive proof). Exit 1 reverts the batch; exit 2 (unknown) only notifies.
After ANY revert of a batch that contained an HA bump the gate runs again with
`--after-rollback` (the revert restarts HA too). The step is bound to the image via
`runbooks/ha-voice-link.yaml` `restart_triggers.images`, not to the deny-rule order.
Results: `ha_voice_link`, `ha_voice_link_after_rollback` in the JSON. SOP:
`docs/sops/home-assistant-updates.md` Step 9. Test: `test-ha-voice-link-gate.py`.

## 2c) GitHub API budget — shared read cache (2026-12-12)

Every GitHub read made by `auto-update.py`, `coverage.py` and
`check-all-versions.py` (and so by `maintenance-plan.py`, which runs the first
two) goes through **`runbooks/lib/github_cache.py`**. Before it, one
`auto-update.py --json` run spent 174–224 REST calls plus ~53 `gh pr view`
calls, nothing survived the process, and parallel agents drained the ONE
shared 5000/h token to zero (2026-11-30, 2026-12-12) — which turns every
fail-closed gate into a HOLD.

| | |
|---|---|
| Location | `~/Library/Caches/cberg-github/` (dir `0700`, files `0600`); `CBERG_GH_CACHE_DIR` overrides, `CBERG_GH_CACHE=off` disables the disk layer |
| Contents | request path, HTTP status, ETag, response body; `rate.json` (numbers only). **Never a token or a request header.** |
| IMMUTABLE — trees/contents at a version tag or sha, compare tag…tag | fresh **7 days** |
| RELEASE — `releases/tags/<tag>` (notes can be edited after publication, e.g. a late BREAKING note) | fresh **1 h**, then ETag revalidation (a `304` is free, so an edit is seen within the hour at ~zero quota) |
| MUTABLE — release lists, repo probes, branch refs, `releases/latest` | fresh **30 min**, then ETag revalidation (a `304` does not count against the primary limit) |
| Definitive `404` | cached **≤ 1 h** (30 min for MUTABLE) — a release can appear later. **Persisted to disk only for release reads** (notes by tag, release lists, `releases/latest`), where G3 fails closed on it. A 404 from compare / git trees / contents / the repo probe is memoised for the run only: G3s reads those as PERMANENT, and permanent is the branch earned autonomy may land on, so another session's cached 404 must never stand in for a tag published since |
| UNKNOWABLE (network, 403/429 rate limit, 5xx) | **never cached**; returns None, so the gates still fail closed. G3 carries it through a RANGE: one unknowable release in cur..new makes the whole range unread (`breaking_signal` → `resolved=False`; coverage.py's range walk → `unreadable` across a minor, `n/a` within a patch line), never "checked, clean" |
| Rate floor | below `CBERG_GH_RATE_FLOOR` (default **300**) remaining, reads return UNKNOWABLE **without calling GitHub** until the recorded reset; `Retry-After` / `X-RateLimit-Reset` / ≥ 60 s doubling back-off after a rate-limit answer |
| Single-flight | per-key `fcntl` lock: N parallel processes asking for the same path make ONE request |
| PR reads | ONE GraphQL query per run returns files + commits for every open PR (cached ≤ 5 min, used only while the PR's `headRefOid` equals the run's live `gh pr list`, so a new push is never answered from a stale read; > 100 files/commits falls back to `gh pr view`). `gh pr list`, `ci_state()`, `affected_apps()` (apply-time health scope), `gh pr merge` and the post-merge `--json mergeCommit` stay **live** |

Transport: `gh api -i` (status + headers parsed; the token stays inside `gh`),
falling back to a direct request with `GITHUB_TOKEN`/`GH_TOKEN` only when `gh`
produced no HTTP answer. A rate-limit ANSWER is not retried with another
transport. Only `gh` answers write `rate.json`: a fallback answer is anonymous
(no env token is set in these sessions) or a different token, and its 60/h
bucket would otherwise floor-block every process on the Mac for up to an hour.
An unusable cache dir (root process, root-owned dir) prints ONE stderr warning
with the `chown` fix instead of silently running uncached.

Inspect / clear (safe at any time — the next run re-fetches):

```bash
.venv/bin/python3 runbooks/lib/github_cache.py            # dir, entry count, recorded rate state
.venv/bin/python3 runbooks/lib/github_cache.py --clear    # or: rm -rf ~/Library/Caches/cberg-github
CBERG_GH_CACHE=off .venv/bin/python3 runbooks/auto-update.py --json   # one uncached run
```

Tests: `runbooks/tests/test-github-cache.py` (TTL classes, 304, 404, never-cache
UNKNOWABLE, floor, back-off, single-flight across processes, modes, no token
on disk, headRefOid invalidation) and `runbooks/tests/test-github-api-budget.py`
(drives the real scripts against a fake `gh`; fails on the pre-cache code)
and `runbooks/tests/test-g3-unknowable-range.py` (a floor-blocked skipped
release must never read as clean, in both lanes).
`run-all.sh` gives every suite its own empty cache dir.

## 3) Blueprints

N/A (plain Python runbook + git-tracked policy YAML; no Authentik/Homepage/
Longhorn objects). The classifier contract lives verbatim in the
`auto-update.py` module docstring and this SOP.

## 4) Operational Instructions

Change behaviour via git (never edit a running process):

- **Add/remove a deny rule:** edit `runbooks/auto-update-policy.yaml`, bump its
  `version`, commit, push. It's git-tracked on purpose — an unattended-merge
  allowlist must be code-reviewed, not a mutable DB row.
- **Change the safe tier:** the tier is patch+minor (G1). To restrict to
  patch-only, add a global rule or tighten G1 in `auto-update.py`.
- **Tune the health-gate wait:** `AUTO_UPDATE_RECONCILE_WAIT` env (seconds).
- **Disable auto-apply entirely:** remove the `--apply` invocation from
  `daily-operation.md` rule 4c (dry-run still reports what *would* merge), or
  set the policy file aside (fail-safe denies all).

Run manually:

```bash
# dry-run classification (safe anywhere, never merges)
.venv/bin/python3 runbooks/auto-update.py
.venv/bin/python3 runbooks/auto-update.py --json      # machine-readable

# force an APPLY outside the cron sweep (operator only — merges live PRs!)
AUTO_UPDATE_APPLY=1 .venv/bin/python3 runbooks/auto-update.py --apply
```

## 5) Examples

### Example A: dry-run, one PR held (Talos)

```
== auto-update: 1 open Renovate PR(s) · policy v2026.07.25 · trigger=manual · mode=dry-run ==
⏸️  #194 ghcr.io/siderolabs/installer v1.13.6→v1.13.7 [patch] — Talos node image — needs a rolling node-reboot maintenance window, not a git merge.
== 0 safe / 1 held · dry-run (no changes) ==
```

### Example B: scheduled run, two merged + healthy

```
== auto-update: 5 open PR(s) · trigger=cron · mode=APPLY ==
✅ #201 docker.io/library/redis 8.8.0→8.8.1 [patch] — patch/minor, not denied, no breaking signal, CI green
✅ #202 ghcr.io/cloudflare/cloudflared 2026.7.2→2026.7.3 [patch] — …
⏸️  #203 ghcr.io/toeverything/affine 0.27.1→0.27.3 [patch] — breaking-change signal in release notes: env→config.json
  ✔ merged #201 redis → 8.8.1 (a1b2c3d4)
  ✔ merged #202 cloudflared → 2026.7.3 (e5f6a7b8)
-- syncing local main + reconciling 2 affected app(s) --
== applied 2 update(s), post-apply health OK ==
```

### Example C: merged, regressed, auto-reverted (the failure path)

```
  ✔ merged #210 someapp → 2.4.0 (deadbeef)
!! POST-APPLY HEALTH GATE FAILED — reverting the batch:
     - default/someapp-xxxx: CrashLoopBackOff
== ALERT: batch auto-reverted; cluster restored to pre-merge state ==
```

→ emits a **critical** `auto-update` finding; exit 2.

### Example D: transient Flux lag during concurrent commits (no revert)

```
  reading 1: 3 not clean (0 hard, 3 lagging) -- re-polling in 30s
  3 problem(s) cleared on re-poll (transient)
  reading 2: clean (1/2) -- confirming in 30s
  health settled clean: 2 consecutive clean readings (reading 3)
== applied 6 update(s), post-apply health OK ==
```

On 2026-10-23 the pre-settle gate read this state once and reverted six healthy
merges (ledger rows were written as `reverted`; see the Version History entry).

### Slow-start components and already-failing Job workloads (F-08d5bc72, 2026-11-28)

Three nights running the whole safe batch was auto-reverted by two false
positives; both are now handled in the gate, fail-closed semantics unchanged:

- **Per-component settle budget.** `settle_budget_s` in
  `runbooks/auto-update-policy.yaml` maps `"<namespace>/<app>"` (the
  `kubernetes/apps/<ns>/<app>/` directory a merged PR touches) to a longer
  settle window in seconds (`ai/openclaw: 1200` -- ~6-7 min to Ready after an
  image change: fsGroup chown of ~364k files + plugin installs).
  `settle_timeout_for()` picks `max(default 600s, budgets of the touched apps)`;
  a batch that does not touch a budgeted app keeps the default. A malformed
  entry never changes the window. Hard signals (3 consecutive crashloop /
  Failed readings) still end the wait early. To give another slow starter room,
  add one line to the map.
- **Pre-failing Job workloads are not regressions.** The pre-apply baseline now
  records every Job workload (owning Job name minus its trailing numeric run
  suffix, so all runs of one CronJob / CI job share a key) that already had a
  `Failed` pod. During the gate, ANY pod of such a workload (new retries, the
  next run) is ignored. A Failed pod of a workload that was NOT failing before,
  or not owned by a Job, still counts. An unreadable baseline pod list excludes
  nothing. Caveat: workload identity is the Job's `ownerReference`; pods that
  are not Job-owned (e.g. ARC runner pods owned by an EphemeralRunner) are not
  matched and fall back to the old pre-existing-pod-name exclusion.
- **Not done:** per-item revert. The revert path is whole-batch by design
  (`revert_batch`); attributing a regression to one PR is not safe to automate
  yet, so a real regression still reverts the whole batch.

Tests: `runbooks/tests/test-auto-update-settle-gate.py` (each change has a
negative control; removing either fix fails it).

### Background churn vs regression (plan 6.1, operator approval A8, 2026-12-08)

On CI-busy days etcd elects a new leader dozens of times a day. Each election
stalls the apiserver; a leader-elected controller that cannot renew its lease
exits on purpose and is restarted once. If it shares a namespace with the
batch, its `restartCount` rises versus the baseline and the gate reverted a
healthy batch (2026-12-06 00:10 UTC: `envoy-gateway` lost its lease during 3-4
leader changes while the batch was a cloudflared bump; autonomy row 289).

- **A restart of a pod the batch touched still fails.** Unchanged.
- **A restart of an untouched pod is cleared only when ALL hold**
  (`evaluate_churn_restart()` in `runbooks/auto-update.py`):
  1. the container is on the git-tracked list
     `runbooks/auto-update-churn-components.yaml` (namespace + workload +
     container; leader-elected or control-plane only). The list must be
     committed and clean: if it is untracked, has staged or unstaged edits,
     or git cannot be read, nothing clears;
  2. the pod existed in the pre-apply baseline and its app directory is not
     in the batch;
  3. it is not a client of a batch workload: no batch app is in the entry's
     `clients_of`, and the batch touches nothing in `shared_infra`
     (cilium, coredns, flux-operator);
  4. restart delta is exactly 1 for the whole pod, and pod + container are
     Ready again (until then the verdict is pending);
  5. its previous container log shows lease loss, an apiserver timeout or
     "no leader" AS THE EXIT CAUSE: no crash marker (panic, fatal error,
     traceback, unhandled rejection, segfault, OOM) after the last such line,
     and at most 60 log lines after it (goroutine-dump lines not counted;
     the recorded 12-06 envoy-gateway shutdown was 36). A routine transient
     lock error far up the log does not count;
  6. Prometheus shows an etcd leader change or a leaderless member since the
     baseline (5 min lookback).
- **At most one cleared restart per gate run.** The settle window then
  re-arms once, and the clearing reading does not count: 2 fresh clean
  readings are needed. The clearing reading still fails on anything else it
  shows (a hard signal confirmed in it reverts at once). The cap is per
  `auto-update.py --apply` run, which Step 0 invokes once per window.
- **Attribution looks at every problem of the failing reading**, not only the
  persistent ones: a fresh real regression next to an over-cap churn restart
  writes `reverted`.
- **Fail closed.** Logs, Prometheus or the list unreadable means not cleared,
  so the batch reverts. "Unreadable" is sticky for that restart.
- **Churn-attributed revert.** When the only remaining problems are restarts
  that met every condition but exceeded the cap, the batch is still reverted.
  The autonomy rows are written `reverted-churn` instead of `reverted`, and the
  finding title says so. `reverted-churn` neither resets nor counts as green
  (`runbooks/lib/fast_lane.py`).
- **Voiding a past churn revert** is insert-only:
  `autonomy-record.py component-void --id <row> --reason "<evidence>"`
  (dry-run; add `--apply` to insert). It adds a `voided` row whose notes start
  `voids #<row>:`; the original `reverted` row is kept and is then read as
  `reverted-churn`. Only a `reverted` row can be voided, once, with a reason of
  at least 20 characters. The six `voided` rows of 2026-10-25 (ids 106-111)
  are the older in-place shape and stay neutral.
- `--json` carries `health.churn` (cleared evidence, refusals, re-arm,
  attribution) and `churn_attributed` on a revert.

Tests: `runbooks/tests/test-auto-update-churn-gate.py` (recorded 12-06 replay
clears and reverts with the rule off; the 12-06 08:22 node-red exit-1 restart
without an election does not clear; an untouched consumer during a stall-heavy
hour reverts; unreadable Prometheus/logs/list revert; cap, re-arm, voids; the
gate verdict is identical with the rule on or off when no untouched pod
restarts).

## 6) Verification Tests

### Test 1: classifier correctness (no live merges)

```bash
.venv/bin/python3 runbooks/auto-update.py --json | python3 -c "
import sys,json; d=json.load(sys.stdin)
print('safe:', [c['dep'] for c in d['safe']])
print('held:', [(c['dep'],c['gate']) for c in d['held']])"
```

Every `safe` entry MUST be patch/minor, absent from the deny-list, and have
green CI. Every component carrying a `deny` rule MUST appear in `held` — the
authoritative list is `runbooks/auto-update-policy.yaml`, not this paragraph.
Derive it rather than trusting a prose enumeration:

```bash
.venv/bin/python3 -c "
import yaml
p = yaml.safe_load(open('runbooks/auto-update-policy.yaml'))
for r in p['deny']:
    print(f\"{r['match']:<24} max={r.get('max','<none: blocked at every update_type>')}\")"
```

A `max:` value means the rule allows up to and including that update_type and
holds everything above it (`*mariadb*` is `max: patch`, i.e. patch may land
unattended, minor+ is held). Every other rule blocks the component outright.

Note there are now TWO safe definitions, deliberately: G1 above governs the
PR-MERGE half, while the no-PR **direct-bump** half reads `coverage.py`'s AUTO
lane, which is stricter — it also excludes pre-release channels, 0.x
release-line moves and lockstep-coupled items. See
`docs/sops/maintenance-windows.md` §Coverage guarantee → AUTO disqualifiers.

#### A `max:` rule's ALLOWED half needs its own candidate source

A `max:` rule permits the lower update_type, but until 2026-09-12 nothing could
ever act on that permission. Renovate proposes only the NEWEST version, which
for a `max:`-held component is by definition the blocked one — so G2 held the
PR (correctly, and that is the end of that road), while the direct-bump half
skipped the component because the Renovate-PR shortcut in `assign_lane()`
counted a PR's mere existence as coverage. Measured: n8n's PR #213 proposed
`2.38.4 → 2.39.4` (the beta line, held by `max: patch`) while `2.38.4 → 2.38.7`
— a plain patch on the stable line that the same rule explicitly permits — was
invisible to both halves.

`coverage.py::max_rule_fallbacks()` closes that. For every item a `max:` rule
blocks it asks upstream's own **stable channel pointer** what the stable head
is, and emits it as an ordinary direct-bump candidate. Reported under
`max_rule_fallback` in `--json` with one of four statuses (`candidate`, `hold`,
`up-to-date`, `already-enumerated`) and, for a candidate, the lane it actually
landed in.

Two properties to hold on to:

- **It is a candidate SOURCE, not a bypass.** Every emitted candidate is
  re-run through `assign_lane()` and must clear G1, G2 (the rule's own `max:`,
  re-evaluated for the lower type), G3 and G5 like any other direct bump. G4 is
  not applicable — a direct bump has no PR.
- **An unconfirmable channel HOLDS.** "Newest semver the rule allows" is exactly
  the inference these rules exist to prevent, so the candidate must be
  positively confirmed by an `org.opencontainers.image.version` label on the
  `stable`/`latest` tag (digest-cross-checked), or by a Docker Hub digest match.
  Charts have no such pointer and always hold. The blocked PR is left strictly
  alone — never closed, retargeted or commented on from code.

**The durable fix for a channel problem is Renovate-side, not policy-side.**
Where upstream publishes a real dist-tag, pin Renovate to the channel pointer
instead of the highest semver (`n8nio/n8n`: first `followTag: "stable"`, 2026-09-12,
`12de99ef`; then an npm datasource override; since 2026-11-02 the `n8n-stable`
custom datasource in `.github/renovate.json5`, which returns one
dist-tag: `stable` until 2026-12-23, now `release-v2`, because `stable` is frozen since n8n 3.0
left npm, F-ef4ed9db). Renovate then proposes only what upstream has actually promoted, so the
beta stops being re-proposed every time the pre-release line advances. **Do not
use `overrideDatasource: npm` for an image**: the npm datasource attaches the
tarball sha512 integrity as the release digest and the flux manager appends it to
the tag (`2.45.7@sha512-...`, an invalid reference; PR #252, F-629a2f82);
`pinDigests: false` does not prevent it. Regression:
`runbooks/tests/test-renovate-n8n-no-npm-digest.py`. It does NOT replace the
`max:` deny rule: the channel pointer trusts upstream to keep it honest, the
policy rule does not, so the two stay layered as defence in depth. Components without a usable
dist-tag stay on `CHANNEL_RULES` membership (see
`docs/sops/maintenance-windows.md` §Coverage guarantee).

### Test 2: policy + parse gates (offline unit check)

Run the synthetic matrix. **It must assert every deny rule that exists, not a
memorable subset** — a rule absent from the matrix is a rule the test cannot
catch the removal of — and a rule whose `max:` is mis-stated is a hold the test
cannot catch the WIDENING of. As of `2026.11.25` that is all 41 deny entries (`*valkey*` and `*opentelemetry-kube-stack*` retired that day with evidence, `*flux-operator*`/`*flux-instance*` added):

| Deny glob | Assert |
|---|---|
| `*authentik*` | held at every update_type, `lane: plan` (added 2026-09-22; reason rewritten 2026-11-25) — the G3 fail-open that first justified it is RESOLVED (notes that cannot be read now route to PLAN in both lanes, `test-update-risk-lanes.py`); what remains is the independent split-PR hazard: Renovate opens the chart version (#570) and the two `patch-session-settings` initContainer pins (#565) as SEPARATE PRs, and a chart-only bump DOES move the running image while the initContainers lag, overlaying an old `settings.py` onto new code. Remove when one reviewed change moves all three pins (Renovate group + grouped-lockstep admission, or a coupled-pin gate) |
| `*flux-operator*` | held at every update_type, `lane: weekend-attended` (added 2026-11-25) — the Flux distribution (operator + instance): the GitOps controllers that would revert a bad change are the thing being changed |
| `*flux-instance*` | held at every update_type, `lane: weekend-attended` (added 2026-11-25) — same as `*flux-operator*` |
| `*app-template*` | `max: patch` (narrowed 2026-09-12) — patch ALLOWED, minor held; major never reaches the rule (G1) |
| `*toeverything/affine*` | held at every update_type (narrowed 2026-09-26 from `*affine*`, which also held sibling components such as `affine-redis` under the AFFiNE app's reason; matched by image repo in the direct-bump lane) |
| `*cilium*` | held at every update_type |
| `*gateway-helm*` | held at every update_type |
| `*gateway-crds-helm*` | held at every update_type |
| `*k8s-gateway*` | held at every update_type |
| `*envoy-gateway*` | held at every update_type |
| `*envoyproxy/envoy*` | held at every update_type — the Envoy DATA-PLANE image pinned in the EnvoyProxy resource is coupled to the controller and moves only in the same change as the `gateway-helm` bump (row added 2026-09-27: Test 2b reported it MISSING) |
| `*external-dns*` | held at every update_type — **including `minor`**, which is the case that matters: chart 1.22.x will ship appVersion 0.22.0 and would otherwise score a safe MINOR into the unattended nightly lane |
| `*frigate*` | `max: patch` (added 2026-09-15, F-71dc3610) — patch ALLOWED, minor held: a 0.x MINOR is a release-line move with config + sqlite migrations, and the read-only ConfigMap config cannot be auto-migrated (safe-mode-with-zero-cameras failure is invisible to probes) |
| `*mariadb*` | `max: patch` — patch ALLOWED, minor and major held |
| `*mcpo*` | held at every update_type |
| `*n8nio/n8n*` | FULL hold since 2026-12-23 (was `max: patch`) — 2.x patches carry schema migrations as well, and a tag revert does not undo them. PLAN lane only. (Narrowed 2026-09-26 from `*n8n*` to the image: the 8gears n8n CHART is not covered) |
| `*nocodb*` | `max: patch` — patch ALLOWED, minor held, which is the case that matters: a calver month hop parses as `minor` and runs one-way knex migrations |
| `*nextcloud-mcp*` | `max: patch` (narrowed 2026-09-12) — patch ALLOWED, minor held **with its own reason**, matched BEFORE `*nextcloud*` |
| `*nextcloud-redis*` | held **with its own reason**, matched BEFORE `*nextcloud*` |
| `*nextcloud*` | held at every update_type |
| `*grafana*` | `max: patch` (narrowed 2026-09-12) — patch ALLOWED, minor held (a chart MINOR can move appVersion across forward-only sqlite migrations; a chart PATCH does not) |
| `*unpoller*` | `max: patch` (narrowed 2026-09-22, `e20c3cc5`) — patch ALLOWED, minor+ held: no chart templates the v4+ image line yet (row corrected 2026-09-27: Test 2b reported the blanket-hold claim WRONG) |
| `*openclaw*` | held at every update_type |
| `*@openclaw/*` | held at every update_type |
| `*coredns*` | held at every update_type |
| `aqua:siderolabs/talos` | held at every update_type — the talosctl CLI pin in `.mise.toml` FOLLOWS a node upgrade and must never move ahead of the cluster; listed ABOVE `siderolabs/*` because first match wins and `_match_anywhere` would otherwise attach the node-image reason to a local binary (split 2026-09-13, F-1128fcdf; matrix row added 2026-09-15 — Test 2b had been failing on it) |
| `aqua:fluxcd/flux2` | held at every update_type (added 2026-11-02, F-39ab2c30, policy `2026.11.04`) — the flux CLI pin in `.mise.toml` FOLLOWS the cluster's Flux distribution and must never move ahead of it (same shape as the talosctl row); Renovate #448 had put it a minor ahead of v2.9.6 |
| `siderolabs/*` | held at every update_type |
| `*talos*` | held at every update_type |
| `*sure-redis*` | held at every update_type (added 2026-09-27, redis fleet planner) — sure's sidekiq-cron registers its cron jobs only at worker start and keeps them in this redis, so a redis roll can silently empty the schedule (bank sync included) while every probe stays green; the window plan must restart `sure-worker` and assert the `cron_jobs:default` set has 11 members. The Renovate depName is the SHARED `redis`, so this rule also carries `paths:` (the sure redis HelmRelease) and the PR lane holds any PR changing that file (`path_block`) |
| `*longhorn*` | `max: patch` (added 2026-10-01, F-f79c74ac) — patch ALLOWED, minor+ held: the storage engine for every RWO volume; a minor is an engine/instance-manager line move (1.11->1.12 needed a hand-checked upgrade, `cd2ed987`; a 1.12.1 patch flipped a network-policy default that broke Prometheus scraping, `3c73a7b0`). Chart 1.13.0 was held only by the G5 cooldown and would have landed unattended; minor+ goes through a window plan |
| `*bbilly1/tubearchivist*` | `max: patch` (added 2026-10-26, `01c7b407`) — 0.x project; a minor bump needs the probe Host header and ALLOWED_HOSTS handled in a plan (tube-archivist-0.6.0), while patches keep flowing; the glob also covers the `-es` image, whose 9.x major is a plan anyway |
| `*kube-prometheus-stack*` | held at every update_type — TIME-BOXED (added 2026-11-02, `3139010e`, revisit by 2026-11-30): the Prometheus stack is the shared verification instrument of the pending maintenance plans, so an unattended Step 0 bump would blind their gates. Remove or narrow (to `max` patch) after the Talos 1.14.5 roll completes |
| `*immich-redis*` | held at every update_type **with its own reason**, matched BEFORE `*immich*` (added 2026-11-03, policy `2026.11.03`) — the Immich redis is a non-persistent BullMQ queue store with no database or migrations, so the server's forward-only-migration reason is false for it; the hold is the redis-fleet lockstep + dropped queue on a roll. Verdict identical to `*immich*`, only the reason differs |
| `*immich*` | held at every update_type (added 2026-10-22, `45ea8d8f`) — Immich server applies forward-only DB migrations and a revert after a migration crash-loops; plan lane only (dump + scratch-restore proof first) |
| `*gha-runner-scale-set*` | held at every update_type (added 2026-10-06) — the ARC controller chart (arc-system) and the scale-set chart (ci-runner) must run the same version and are bumped together in one commit; an unattended bump of only one can wedge the runner scale set and may carry CRD changes. The runner AGENT image is not covered by this glob (see `docs/sops/ci-runner.md`) |
| `*mealie*` | held at every update_type (Family Hub, Chrome 108 compat) — scan the target frontend with `runbooks/mealie-chrome108-scan.py` before any bump (`docs/sops/mealie-family-hub-compat.md`); the scan is the gate a future auto lane must run |
| `otel/opentelemetry-collector-contrib` | held at every update_type (added 2026-11-09) — the collector rejects the exporter `mapping:` blocks; ships only with plan edot-collector-0.165.0 in an attended window |
| `*ninth-banner*feedback-db*` | held at every update_type (added 2026-10-17) and **path-scoped**: carries `paths:` (the init Job file) because the depName is the SHARED `pgvector/pgvector`. A bare tag bump of the immutable standalone Job fails the Kustomization apply and auto-reverted the whole nightly batch (PR #362). PR lane holds any PR changing that file (`path_block`); see `docs/sops/immutable-job-image-bumps.md` |
| `*home-assistant/home-assistant*` | `max: patch` + `post_apply_gate: ha-integration` (rewritten 2026-11-25; was a blanket operator hold of 2026-10-12) — patch ALLOWED only through the PR apply path: `auto-update.py` snapshots every config entry and entity with `runbooks/lib/ha-integration-gate.py` BEFORE the merge and compares after the rollout (one non-restarting entry reload per failed entry); a regression reverts the batch, an unreadable snapshot means the PR is not merged. The direct-bump lane has no post-apply hook, so an HA bump without a PR routes to PLAN. Minor and major stay PLAN |
| `*mcr.microsoft.com/playwright*` | held at every update_type (added 2026-10-20, `ac3b596f`) — the ninth-banner CI runner image carries a Playwright browser bundle that must match the game repo's `@playwright/test` lockfile pin; PR #385 broke every E2E smoke run. Manual-only, in lockstep with the game repo; Renovate updates are also disabled in `renovate.json5`. See `docs/sops/ci-runner.md` |

Rule ORDER is load-bearing for the three `nextcloud` globs: the first match
wins, so `*nextcloud-mcp*` and `*nextcloud-redis*` must precede `*nextcloud*`.
If they do not, both are held under the SERVER's chart-lockstep/occ reason,
which is false for them — and a false reason is what gets a real hold
overridden. Assert the reason string, not just the held verdict.

Then the non-deny half: cloudflared/redis → allowed; grouped/unparseable PR →
held; bare `update busybox to v1.38.0` → parses; `update Flux Operator group to
v1.2.3` and `update foo to v2` → still refused. Any mismatch means a deny glob
or the title parser is wrong — fix before the next scheduled run.

### Test 2b: the matrix is COMPLETE *and* CORRECT (guards this section against drift)

Test 2 is a hand-written enumeration, so it decays silently every time a deny
rule is added or narrowed: the SOP keeps passing while asserting a policy that
no longer exists. Both halves have failed in the field.

**Membership** drifted when `*external-dns*` was added in `e97476d3` and eleven
other globs (`cilium`, the four gateway/envoy globs, `mcpo`, `nocodb`, the two
`nextcloud-*` variants, `grafana`, `coredns`, `@openclaw/`) had never been
listed at all.

**The `max:` half is the worse one, because it decays without changing the
verdict.** Until 2026-09-22 this check compared glob MEMBERSHIP only and never
read the `max:` key, so a row asserting "held at every update_type" for a rule
that actually carries `max: patch` passed cleanly — the SOP claimed a component
was fully blocked while the policy was letting its patches through unattended
(F-28c62378). Check all three properties mechanically:

```bash
.venv/bin/python3 - <<'EOF'
import re, yaml
policy = {r['match']: r.get('max')
          for r in yaml.safe_load(open('runbooks/auto-update-policy.yaml'))['deny']}
bt = chr(96)                                   # backtick, kept out of the shell
rows = dict(re.findall(r'^\| ' + bt + r'([^' + bt + r']+)' + bt + r' \| (.*?) \|\s*$',
                       open('docs/sops/auto-update.md').read(), re.M))
missing = set(policy) - set(rows)
stale   = {g for g in set(rows) - set(policy) if '*' in g or '/' in g}
# The Assert cell must SPELL OUT the rule's own `max:`, not merely exist.
wrong = []
for g, cell in rows.items():
    if g not in policy:
        continue                               # a non-policy backticked row
    m = re.search(bt + r'max: (\w+)' + bt, cell)
    claimed = m.group(1) if m else None
    if claimed != policy[g]:
        wrong.append((g, claimed or 'blanket hold', policy[g] or 'blanket hold'))
print('MISSING from the SOP matrix:', sorted(missing) or 'none')
print('STALE in the SOP matrix   :', sorted(stale) or 'none')
print('WRONG max: assertion      :', sorted(wrong) or 'none')
raise SystemExit(1 if (missing or stale or wrong) else 0)
EOF
```

Expected:
- all three lines print `none`, exit 0.

If failed:
- `MISSING` — a deny rule exists that Test 2 does not assert. Add the row.
- `STALE` — Test 2 asserts a rule that was deleted from the policy. Either the
  removal was intentional (drop the row, and say why in the Version History) or
  a hold was lost.
- `WRONG max:` — the row's Assert cell disagrees with the rule's own `max:` key.
  Each triple is `(glob, what the SOP claims, what the policy says)`. Resync the
  row, then ask which side was wrong: a row claiming a blanket hold over a
  `max: patch` rule **over-claims** (that component's patches ARE landing
  unattended tonight), while a row claiming `max: patch` over a blanket rule
  under-claims a hold that really exists. The cell must spell the value in
  backticks exactly as the YAML does — a prose "patches allowed" does not parse
  and is read as a blanket-hold claim.

### Test 3: apply guard holds on manual runs

```bash
.venv/bin/python3 runbooks/auto-update.py --apply   # trigger is 'manual'
# MUST print the "staying read-only … manual-sweep guard" line and merge nothing.
```

## 7) Troubleshooting

| Symptom | Likely cause | Action |
|---|---|---|
| A risky PR classified `safe` | deny glob doesn't match the dep's registry prefix | globs match anywhere now (`_match_anywhere`); add/fix the rule + bump policy version |
| Everything held with "deny-all fail-safe" | policy YAML missing/unparseable | fix `auto-update-policy.yaml`; it's the intended fail-safe |
| Safe PR never merges | CI pending/failing, or not mergeable (conflict) | `gh pr checks <n>`; rebase/fix the PR; it retries next cycle |
| `--apply` merged nothing on cron | no PR passed all four gates | expected; check the held reasons in `--json` |
| `--apply` merges nothing for DAYS and EVERY PR is held `gate=ci` | Not the PRs — a **workflow-wide** render-gate failure (`Flate Render Gate`; historically `flux-local`). G4 needs the entire check rollup green, so one red workflow holds every Renovate PR at once and the whole PR lane is frozen; the direct-bump half (`coverage.py`) keeps shipping, so safe updates still appear to flow. Each individual hold reads as a legitimate "CI failing", which is why it ran 8 days unnoticed (F-00235e5c). | Diagnose the WORKFLOW, not the PR: `gh run list --workflow flux-local.yaml -L 10`. If the newest green run predates the holds, the fault is in `.github/workflows/flux-local.yaml` (or its pinned image) — rebasing, reopening or re-running the PRs changes nothing. |
| A PR is held `gate=ci` on a check that is not a job in its workflow any more (the reason ends "stale check run on this head SHA") | The job was removed from `.github/workflows/*.yaml` (e.g. `Flux Local Test`, retired 2026-09-23) but GitHub keeps the check run it had already attached to the PR's head SHA, and nothing re-runs PR workflows when `main` changes. PR #219 carried `Flux Local Test=FAILURE` beside a green `Flate Render Gate` on the same SHA. | `gh pr close <n> && gh pr reopen <n>` (or tick Renovate's rebase box): the fresh `pull_request` run uses the current workflow and the stale check leaves the rollup; G4 clears next cycle. Do NOT teach G4 to ignore the name — that is a silent-green. |
| Merge happened but no reconcile | `flux`/`kubectl` not on PATH in the sweep env | run under `sweep-run.py`/mise so tooling resolves |
| Batch reverted but every problem line is a Flux `dependency ... revision` / `ReconciliationFailed` and pods are fine | Pre-2026-10-23 single-reading gate, or a failure that genuinely persisted 10 min | Check `git log` for concurrent pushes; if the objects are Ready now, the revert was false: re-run next window, and correct the `component_autonomy` rows (`reverted` rows reset earned autonomy for 90 days). Tune `AUTO_UPDATE_SETTLE_TIMEOUT` only with evidence. |
| Batch reverted repeatedly | a bump genuinely breaks the app | add it to the deny-list until fixed upstream |
| A version-only patch bump held with `gate=parse` | Title matches neither the spanned nor the bare shape (grouped PR, hand-authored `bump image to sha-…`, major rendered `to v2`) | Expected — it is genuinely unattributable. Do NOT widen the regex to make one PR pass; route it through a maintenance-window plan. |
| Many PRs suddenly held with "unreadable"/"unknowable" notes or `structural-unverified` WAIT, no network fault | The shared GitHub token is below the rate floor (or backing off after a 403/429): `github_cache` returns UNKNOWABLE without calling GitHub, and every G3/G3s read fails closed | `.venv/bin/python3 runbooks/lib/github_cache.py` shows `rate`; `gh api rate_limit`. Wait for the reset — do NOT lower `CBERG_GH_RATE_FLOOR` to force a run, and do not clear the cache (that only spends more calls). Find the consumer draining the token. |
| A just-published upstream release is not seen | MUTABLE reads (release lists) are fresh for 30 min, a definitive 404 for ≤ 1 h | Expected; the next run after the TTL sees it. For an urgent re-read: `runbooks/lib/github_cache.py --clear` |

## 8) Diagnose Examples

```bash
# Why was PR #N held?
.venv/bin/python3 runbooks/auto-update.py --json \
  | python3 -c "import sys,json;[print(c['gate'],c['reason']) for c in json.load(sys.stdin)['held'] if c['number']==N]"

# What did the last scheduled run do? (findings in the shared cycle)
curl -fsS $SWEEP_DASHBOARD_URL/api/findings?section=version | \
  jq '.[] | select(.title|test("Auto-update"))'
```

## 9) Health Check

```bash
# The engine imports cleanly + policy parses + fail-safe intact
.venv/bin/python3 runbooks/auto-update.py --json >/dev/null && echo "engine OK"
python3 -c "import yaml; yaml.safe_load(open('runbooks/auto-update-policy.yaml')); print('policy OK')"
```

Ongoing: a healthy scheduled run merges 0–N safe bumps and reports post-apply
health OK. A `reverted` count > 0 or a critical `auto-update` finding means a
merged bump regressed — investigate the named app before re-allowing it.

## 10) Security Check

- The engine only ever merges **Renovate-authored** PRs (`--author app/renovate`)
  that pass CI — it cannot introduce arbitrary code.
- It never touches `.sops.*` files (Renovate ignores them; nothing here decrypts
  secrets).
- Deny-list + release-notes scan + CI-green are compensating controls on top of
  the semver label; the apply guard (`--apply` AND cron trigger) prevents an
  operator's read-only sweep from mutating the cluster.
- The git identity used to merge/revert is the operator's local `gh`/`git`
  credentials on the Mac — same trust boundary as a manual merge.

## 11) Rollback Plan

```bash
# Immediate: stop auto-applying (dry-run still reports) —
# remove the `--apply` line from .claude/agents/daily-operation.md rule 4c,
# commit, push.

# Harder stop: delete/rename runbooks/auto-update-policy.yaml — the engine's
# fail-safe then denies EVERY PR (dry-run and apply both merge nothing).

# Undo a specific auto-merge that already landed:
git revert --no-edit <merge-sha> && git push origin main
# (Flux reconciles the revert; same as the engine's own auto-revert path.)
```

## 12) References

- Engine: `runbooks/auto-update.py`
- Policy (git-tracked deny-list): `runbooks/auto-update-policy.yaml`
- Orchestrator hook: `.claude/agents/daily-operation.md` rule 4c
- Version audit engine reused for G3: `runbooks/check-all-versions.py`
- CI render gate: `.github/workflows/flux-local.yaml` — job `flate`, check name `Flate Render Gate` (flux-local test retired 2026-09-23, F-6b1dd22b); shape pinned by `runbooks/tests/test-flate-gate-mitigations.py`, G4's stale-check diagnosis by `runbooks/tests/test-g4-stale-check-diagnosis.py`
- Renovate config: `.github/renovate.json5`

## Version History

| Version | Date | Change |
|---|---|---|
| 2026.12.12 | 2026-12-12 | **GitHub API budget — review fixes (§2c).** (1) An UNKNOWABLE release-notes read is a hole in the G3 range: `fetch_release_notes` records it (`release_notes_unknowable()`), `breaking_signal` returns `resolved=False`, coverage.py's range walk returns `unreadable`/`n/a` instead of `clean` — previously one cached tag plus one floor-blocked tag read as "checked, clean". (2) Anonymous/foreign urllib answers never write `rate.json` (and a limit < 1000 bucket is ignored). (3) compare/trees/contents/repo-probe 404s are not persisted. (4) Root / foreign-owned cache dir warns on stderr. Test `test-g3-unknowable-range.py`; `test-github-cache.py` extended. |
| 2026.12.12 | 2026-12-12 | **GitHub API budget (§2c).** New `runbooks/lib/github_cache.py`: persistent cross-process cache (immutable 7 d, release notes 1 h, mutable 30 min — both ETag-revalidated, 404 ≤ 1 h, UNKNOWABLE never cached), rate floor 300, Retry-After/back-off, per-key single-flight, in-run memo; PR files/commits from ONE GraphQL read keyed by `headRefOid`. `_gh_api_json` keeps its signature and tri-state. No verdict change (measured against the pre-change run). Tests `test-github-cache.py`, `test-github-api-budget.py`. |
| 2026.12.12 | 2026-12-12 | **G3s fails CLOSED on an unreadable diff (F-d614133c).** The PR lane let `structural_signal()` → `resolved=False` fall through to G4 and merge as `safe`; at a 0/5000 GitHub rate limit three migration-bearing PRs were rated safe. `structural_signal()` returns a 4th field `transient` (from the seam's None-vs-404, not message text; `_tree_blobs`/`_file_lines` now return `_NOT_FOUND` for definitive gaps). Transient → `structural-unverified`/WAIT (retried next window, not liftable by earned autonomy); permanent → earned autonomy or `structural-unverified`/PLAN, G3's rule. Direct-bump lane unchanged. §2 G3s item added; stale G3 "skipped when notes unreadable" text corrected. Test `test-auto-update-structural-fail-closed.py` (fails 10/14 on the pre-fix code); `test-structural-signal.py` expectation updated. |
| 2026.12.12 | 2026-12-12 | **HA voice-link step in the PR lane.** A merged HA bump is followed by `lib/ha-voice-link-gate.py` (FAIL reverts the batch, UNKNOWN notifies only), and every revert of a batch with an HA bump re-runs it with `--after-rollback`. `test-update-risk-lanes.py` tolerates a dated temporary hold above the permanent HA rule and asserts the permanent rule with such holds stripped. |
| 2026.12.08 | 2026-12-08 | **Churn vs regression in the health gate (plan 6.1/6.2, approval A8).** One restart of an untouched, listed control-plane container may clear under a six-condition evidence rule (list `runbooks/auto-update-churn-components.yaml`); at most one per run, window re-arms once; unreadable evidence reverts. Churn-attributed reverts write `reverted-churn` (no earned-autonomy reset). Insert-only `autonomy-record.py component-void`. Review hardening: the log line must be the exit cause, the list must be committed and clean, the clearing reading still fails on a confirmed hard signal, attribution judges every problem. Test `test-auto-update-churn-gate.py`. |
| 2026.11.28 | 2026-11-28 | **Gate false positives fixed (F-08d5bc72).** `settle_budget_s` per-component settle window (openclaw 1200s) and exclusion of Job workloads already failing pre-apply. Policy `2026.11.28`. Per-item revert deliberately not implemented. |
| 2026.11.25 | 2026-11-25 | **Risk model rebuilt (operator goal: most updates nightly, only cluster core attended).** New §2b: outcome lanes AUTO / AUTO-BACKUP-GATED / PLAN / WEEKEND-ATTENDED (+WAIT), graded breaking-change evidence instead of a heading match, `data_protection` catalogue for migrations, `breaking_ack` (dated, evidenced), `digest_bumps` classification, fail-closed on unreadable notes in the PR lane (the authentik fail-open), prerelease admission gate in the PR lane. `parse_pr` reads `!` majors, capitalised `Update`, `docker tag to`, grouped and versionless titles (14 previously unparseable PRs). Holds retired with evidence: `*valkey*`, `*opentelemetry-kube-stack*`; `*authentik*` reason rewritten to the one remaining hazard; Longhorn 1.12.2 breaking item acked (V2 data engine unused, measured). Core rules carry `lane: weekend-attended`. New `lib/ha-integration-gate.py`. Policy `2026.11.25`. |
| 2026.11.03 | 2026-11-03 | Header format fix (F-2dfecfb2): the SOP header must be plain `YYYY.MM.DD` (doc-check section 7); the `.1` revision suffix of the entry below is folded into this date. No behaviour change. |
| 2026.11.02.1 | 2026-11-02 | **`aqua:fluxcd/flux2` deny rule (policy `2026.11.04`, F-39ab2c30).** The flux CLI pin had been auto-merged to 2.10.0 (#448) against a cluster on distribution v2.9.6, contradicting `docs/sops/flux-upgrade.md` (CLI/distribution match). Pin reverted to 2.9.6; the rule keeps the next Renovate PR from re-applying it until the distribution moves. Matrix row added. Regression: `runbooks/tests/test-auto-update-policy-flux-cli-pin.py`. |
| 2026.11.02 | 2026-11-02 | **`*immich-redis*` deny rule added above `*immich*` (policy `2026.11.03`).** First match wins, so the redis sidecar was held under the Immich SERVER's migration reason, which is false for a non-persistent queue store. Same verdict (held at every update_type), its own reason; matrix row added, order is load-bearing like the `nextcloud-*` trio. Regression: `runbooks/tests/test-auto-update-policy-immich-redis-order.py`. |
| 2026.10.26 | 2026-10-26 | **Settle gate hardened (review of 40d1ae7f).** (1) One clean reading no longer settles: 2 consecutive clean readings are required, and a reading is not clean while an in-scope pod is not-ready or a container's `restartCount` rose versus a PRE-APPLY baseline, or a HelmRelease is `Reconciling=True` / any Flux object `Ready=Unknown` -- a liveness-killed or late-crashing container used to read "settled clean" and the bad batch stayed. (2) HR remediation exhaustion is read from `Stalled`/`RetriesExceeded` (and `MissingRollbackTarget`), verified in helm-controller v1.6.5 source; the old check looked for it on `Ready` and could never fire. (3) An unreadable pod list is a not-clean key, no longer silently healthy. (4) Bad JSON / any exception after merging no longer aborts with the batch merged: it is reverted, or each unrevertable merge is reported as LEFT MERGED (new exit `3`). (5) A pre-apply baseline excludes (and reports) objects already failing cluster-wide; an unreadable baseline or changed-file list merges nothing. The 2026-10-23 transient-lag behaviour is unchanged. Also `check-all-versions.py`: an `image_major_ceiling` that leaves no candidate, or an unreadable policy / malformed matching rule, now yields NO candidate plus a recorded degradation instead of silently dropping the cap (`test-image-major-ceiling.py`). |
| 2026.10.24 | 2026-10-24 | **Post-apply gate now SETTLES (F-6c3043f9).** 2026-10-23 13:28 a Step 0 batch of six safe merges was auto-reverted falsely: concurrent commits from other sessions made Flux Kustomizations transiently read "dependency revision not up to date" / `ReconciliationFailed`, and the single-reading gate counted that as regression. Now polls (30s, 10 min cap), treats lag that clears as healthy, requires persistence (or 3 consecutive hard readings) before reverting. Test `test-auto-update-settle-gate.py`. The six false `reverted` ledger rows (`component_autonomy`) are flagged for operator correction, not rewritten. |
| 2026.10.23 | 2026-10-23 | **Deny matrix resynced to policy `2026.10.17` (F-d4cf16e9, F-02956e6f).** Test 2 listed 28 of 35 deny entries; added `*longhorn*`, `*immich*`, `*gha-runner-scale-set*`, `*ninth-banner-feedback-db*` (path-scoped), `*home-assistant/home-assistant*`, `*mcr.microsoft.com/playwright*`, `*opentelemetry-kube-stack*`; Test 2b script reports MISSING/STALE/WRONG all `none`. Cross-link: `immutable-job-image-bumps.md` (standalone-Job bump trap). |
| 2026.09.27 | 2026-09-27 | **Fast lanes (throughput program item B, operator-approved).** New §2a: patch cooldown 48h -> 24h (minor stays 48h); a non-major bump remediating an open fixable CRITICAL/HIGH "newer upstream tag available" finding on the running tag bypasses the cooldown in BOTH lanes (finding id recorded, never CVE detail); an unverified-notes patch/minor is AUTO for a component with >= 3 green / 0 reverts in 90 days (`component_autonomy`, schema v9), a revert resetting it. Policy `2026.09.27`. Shared module `runbooks/lib/fast_lane.py`; test `test-fast-lane-earned-autonomy.py`. Also: redis notes resolve (`redis/redis`, `-alpine` stripped via `IMAGE_TAG_FLAVOUR_SUFFIXES`), and `*sure-redis*` held with a path-scoped rule (`paths:`, PR-lane `path_block`) — matrix now 29 globs (the pre-existing `*envoyproxy/envoy*` gap closed too). |
| 2026.09.26 | 2026-09-26 | **Four false holds removed (planner findings, operator-approved).** (a) **G3 reads non-GitHub notes**: `library/alpine` (news posts, parsed from the multi-version slug `Alpine-3.21.8-…-3.24.2-released.html`) and `library/python` (the "What's New In Python X.Y" page of every minor a hop enters; for a patch hop the target minor's "Notable changes in X.Y.N" sections) — `check-all-versions.py` `DISTRO_RELEASE_NOTES` / `fetch_distro_release_notes()`. Both were "release notes unavailable" by construction and routed to a window as unverified. An unreadable source is still unresolved, never clean. (b) **G3s is scoped to the image's build context** (`IMAGE_BUILD_CONTEXTS`, seeded only from the upstream build workflow): `emqx/mqttx-web` → `web/`, so a migration in the Electron desktop tree no longer holds the web image; unlisted images keep the whole-repo scan. (c) **Policy `2026.09.26.1`**: `*affine*` → `*toeverything/affine*`, `*n8n*` → `*n8nio/n8n*`, and the `*authentik*` reason's mechanism corrected. (d) **app-template source link** points at `bjw-s-labs/helm-charts` `app-template-X.Y.Z` (`CHART_RELEASE_SOURCES`). Tests: `test-g3-distro-release-notes.py`, `test-g3s-build-context.py`, `test-auto-update-policy-narrowed-globs.py`, `test-chart-release-source-link.py`. |
| 2026.09.23 | 2026-09-23 | **flux-local test retired; the Flate Render Gate is the single render gate (F-6b1dd22b, operator decision).** The `Flux Local Test` and `Flux Local successful` jobs are gone from `.github/workflows/flux-local.yaml`; the flux-local *diff* jobs stay (they post PR diffs flate does not replace), so the file keeps its name. G4 needed no re-pointing — it never named a check; it holds on any non-green rollup entry — but a check run left on a PR's head SHA by a removed job outlives the job (PR #219: `Flux Local Test=FAILURE` beside a green `Flate Render Gate` on the same SHA), so `ci_state()` now appends "stale check run on this head SHA; reopen or rebase" to that hold reason. Verdict unchanged (hold). New Troubleshooting row. |
| 2026.09.22 | 2026-09-22 | **Two gaps, both found by the SOP asserting something the code stopped doing.** (a) **G5 was documented as a commit-age rule only (F-b5445561)** — the SOP had zero mentions of `oci://` or artifact publish dates, although the engine has had a SECOND G5 implementation since 2026-09-07 and `_oci_chart_created()` since `5c53e313`. The no-PR direct-bump lane has no Renovate commit to measure, so it ages the ARTIFACT: Docker Hub `last_updated`, the OCI image config blob's `created` (youngest across every repo carrying the tag), chart `index.yaml` `created`, and for `oci://` charts the `org.opencontainers.image.created` annotation on the chart manifest. Documented under G5 with the fail-safe direction and why an unresolvable `oci://` age used to make the hold *permanent* rather than timed. Live-verified against `kube-prometheus-stack` 90.0.0 / 90.2.0 / a bogus version. (b) **Test 2b compared glob MEMBERSHIP only, so a wrong `max:` assertion passed (F-28c62378)** — the exact decay the 2026.09.13 entry below flagged as "Test 2b only checks glob MEMBERSHIP, so it cannot see a wrong Assert". It now parses each row's Assert cell and diffs the backticked `max:` against the rule's own key in both directions. Matrix resynced to policy `2026.09.22.1` — 27 globs, with `*authentik*` (`0193f2e4`) and `*valkey*` added. |
| 2026.09.20 | 2026-09-20 | **The G4 item was split across the G5 bullet, so both gates read wrong (F-1025b8c2).** G4 ended mid-sentence on the word "The", and its continuation — the `flux-local` dependency and the pending-vs-failing outcomes — sat orphaned *after* G5's entire 20-line blockquote, where it read as a paragraph about the age cooldown. Re-split so each gate describes itself. Added the Troubleshooting row for the failure that mis-split helped hide: G4 is all-or-nothing across the check rollup, so a **workflow-wide** `flux-local` failure holds EVERY Renovate PR on `gate=ci` and freezes the whole PR lane while the direct-bump half keeps shipping. The SOP documented "failing checks → hold" only as a per-PR outcome and never as a lane-wide outage, so 8 days of legitimate-looking holds went unread (operational cause: F-00235e5c). |
| 2026.09.13 | 2026-09-13 | **Test 2's matrix had drifted again — the failure mode the 2026.09.08 entry below claims to have closed.** Its own Test 2b check reported `MISSING: *k8s-gateway*, *n8n*`, and four Assert cells were stale: `*app-template*`, `*grafana*`, `*nextcloud-mcp*` were narrowed to `max: patch` on 2026-09-12 (`d147b1ce`) and `*nocodb*` earlier, yet all four still read "held at every update_type". Test 2b only checks glob MEMBERSHIP, so it cannot see a wrong Assert — the `max:` semantics still decay silently. Matrix resynced to policy `2026.09.12.1` (23 globs). Also documented the Renovate-side `followTag` channel lever. |
| 2026.09.15 | 2026-09-15 | **`*frigate*` deny rule added (`max: patch`, policy `2026.09.15`, F-71dc3610, operator call).** Frigate is 0.x, so a "minor" is a release-line move with a config migrator and sqlite migrations; the read-only ConfigMap config cannot be auto-migrated, so an unattended bump starts the NVR in safe mode with zero cameras while every probe stays green. coverage.py's 0.x rule already held the direct-bump half; this closes the Renovate-PR half. Test 2 matrix row added. |
| 2026.09.15 | 2026-09-15 | **Two gate bypasses in the direct-bump lane, found in the nightly window by ground-truthing AUTO items.** (1) G3 was NOT applied on the regular patch/minor path: `breaking_change_signal()` had one call site, inside `max_rule_fallbacks()`, so the sentence in §4 ("must clear G1, G2, G3 and G5 like any other direct bump") described the fallback path only — mealie `v3.25.1 → v3.26.0`, `age_waive`d so G5 did not hold it either, was rated AUTO with a BREAKING CHANGE in its release notes (F-ec4c1644). `assign_lane()` now runs `_direct_bump_breaking_gate()` before its AUTO exit: a positive signal routes to PLAN; unfetchable notes still do not hold (the documented asymmetry) but the AUTO reason now says `G3 unverified`. (2) G5 measured the wrong image for a multi-image component: `direct_bump_age_gate()` stopped at the first repo that resolved the target tag, alphabetically `memgraph/lab` (3.5 d old), and rated `memgraph-mage 3.13.1` (13 h old) AUTO inside the cooldown (F-9b77a91a). It now takes the YOUNGEST age across every repo carrying the tag and names that repo in the hold reason. Regression suites: `test-coverage-lane-safety.py` (DirectBumpBreakingGateTest), `test-direct-bump-age-gate.py` (multi-repo youngest carrier). |
| 2026.09.12 | 2026-09-12 | **A `max:` rule's ALLOWED half had no candidate source.** Renovate only ever proposes the newest version — the blocked one — so G2 held the PR while the direct-bump lane skipped the component for *having* a PR. n8n `2.38.4 → 2.38.7` (a patch on the stable line, explicitly permitted by its own `max: patch`) was invisible to both halves. Added `coverage.py::max_rule_fallbacks()`: reads upstream's stable-channel pointer, emits the allowed head as an ordinary direct-bump candidate, holds fail-safe when the channel cannot be confirmed. Regression suite: `runbooks/tests/test-max-rule-fallback.py`. |
| 2026.09.08 | 2026-09-08 | **Completed the Test 2 synthetic matrix and added Test 2b to keep it complete.** The matrix enumerated 8 of the then-20 deny globs; `*external-dns*` was added the same day (`e97476d3`, policy `2026.09.08.1`) and 11 others (`cilium`, `gateway-helm`, `gateway-crds-helm`, `envoy-gateway`, `mcpo`, `nocodb`, `nextcloud-mcp`, `nextcloud-redis`, `grafana`, `coredns`, `@openclaw/`) had never been listed — so the SOP's own test asserted a policy the repo no longer had. Test 1 now derives the list from the policy YAML instead of restating it, and Test 2b fails on any missing-or-stale glob in both directions. |
| 2026.09.05 | 2026-09-05 | Documented the G5 **direct-bump blind spot**: the security waiver reads a marker from the Renovate PR title, so the no-PR direct-bump lane can never trigger it and `age_waive` (retroactive, permanent, per-component) is the only lever. Three occurrences in two days — `3118a96f`, `e813bba0`. |
| 2026.08.18 | 2026-08-18 | Cross-referenced `docs/sops/immutable-job-image-bumps.md` — an auto-applied image bump landing on a Job wedges the whole Kustomization. |
| 2026.08.18 | 2026-08-18 | Documented the G0 parse gate; added Renovate's bare `update <dep> to <x.y.z>` shape (PR #205 held on `gate=parse` despite being a green version-only patch); corrected the window cadence to daily. |
| 2026.07.25 | 2026-07-25 | Initial SOP. Sweep-driven, health-gated auto-merge of patch+minor Renovate PRs; deny-by-default policy + release-notes breaking scan; cron-only apply guard; auto-revert on post-apply regression. |
