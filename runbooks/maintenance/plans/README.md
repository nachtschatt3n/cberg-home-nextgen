# Maintenance plans — one file per held (non-safe) update

Each `<plan_id>.md` is an **executable upgrade plan** for one update that the
auto-updater HELD (see `docs/sops/auto-update.md`). An `upgrade-planner-agent`
writes it; the `maintenance-window-agent` reads the frontmatter to vet plans for
interference + side effects and to sequence the window; `runbooks/maintenance-plan.py`
reconciles held-updates ↔ plans ↔ windows and the sweep reports the schedule.

Plans are transient: once `status: executed` (and the change is in `main`),
delete the file in the same commit that lands the upgrade — don't accumulate
history here (git has it).

97 executed or superseded plans were removed on 2026-12-25. Read one with
`git show 66177aa4f:runbooks/maintenance/plans/<plan_id>.md`. A closed plan stays only
when its `target:` or `current:` records a `DECLINED` bump, because
`coverage.py plan_declines()` reads that decision (`authentik-pg18-lockstep`),
or while a follow-up is still open.

## A plan can outlive its own work — check before every window

`python3 runbooks/maintenance-plan.py --verify` flags plans whose target version
already appears in that component's manifests. Treat a hit as "go and look", not
as proof.

This exists because `flux-stack-v0.57` sat `scheduled`, holding an
operator-present *reboot-capable* window, for an upgrade that had executed eight
days earlier. Its file was simply never retired. Nothing surfaced it — it was
found by accident during a manual vetting pass, and left alone it would have
spent a scarce window re-running a high-risk no-op against the live control
plane.

Two things this check taught, both worth keeping:

- **Scope the search to the component, not the repo.** A repo-wide grep matched
  `8.10.0` from an unrelated redis and `17.11` from a different postgres — 8
  suspects, nearly all noise. A check that cries wolf gets ignored, which is
  worse than no check.
- **Resolve components by path substring, not by `kubernetes/apps/*/<name>/`.**
  The narrow form looked correct and was *inert*: `flux-stack` has no app
  directory, so the one real case this check exists for did not fire. That was
  caught only by re-injecting the retired plan as a ground-truth test — which is
  the standard this repo now holds audit code to (`docs/sops/audit-script-correctness.md`).

**Staged plans are exempt, deliberately.** A stage's `current:` describes its
PREDECESSOR's end state, not today: `grafana-chart-12` legitimately says
"chart 11.6.1" while 10.5.15 is live. Verifying those against the cluster
manufactures a false stale signal, so plans with unmet `depends_on` are skipped.

## When the held target MOVES — refresh the plan, do not replace it

A plan can also fall out of date from the *other* end: the work is still wanted,
but the held update retargeted underneath it (upstream published a newer
version, or Renovate moved the PR). `maintenance-plan.py` compares the plan's
`target:` against the held `new:` using `target_covers()` — a version-TOKEN
comparison, so a prose `"talosVersion v1.13.9"` and `v1.13.9` are the same
target — and files a mismatch under the **STALE plans** headline.

That one headline covers two different situations with opposite fixes. The
reconciler entry tells you which you have, by the fields it carries:

| The STALE entry carries | What happened | What to do |
|---|---|---|
| `plan_target` + `now_target` | **DRIFTED** — the target moved after the plan was written | **Refresh in place**, keep the file (see below) |
| `age_days` + `reason: unused > stale_after_days` | nothing moved; the plan just sat unused past 14 days | Re-investigate whether the work is still wanted at all — then refresh and re-date `generated:`, or supersede |

**Automatic refinement (2026-11-25).** `runbooks/plan-refine.py` (Step 0a of every
window) now does the *patch-only, evidence-backed* subset of this by itself:
retarget on the same major.minor line when the stable channel is confirmed, the
release notes + structural diff read clean, no digest is pinned for the old tag
and the premises pass on the retargeted text. Anything else it does not touch —
it writes `needs_replan: "<code>: <detail>"` and a planner re-plans the file in
place (same `plan_id`; clear the flag, `status: draft`, drop `review:`). Do not
hand-edit a retargeted plan's `target:` back; do not clear `needs_replan` without
rewriting the plan.

**Keep the `plan_id` when you refresh.** It is an identifier, not an assertion,
and four separate things resolve by it:

- other plans' `depends_on` / `conflicts_with` — `maintenance-plan.py --validate`
  raises `DEAD-REF` for a ref naming no plan;
- a `window:` stamp (`run-now.py stamp` writes `now:` refs by plan id);
- the home-operation go/no-go issue, keyed on the plan id, which owns the
  reminder cadence until the operator answers;
- the `finding_refs` ownership claim — the plan-or-page pass joins `lane=PLAN`
  findings to plans on that field, so a PLAN-lane critical whose owning file
  vanished pages the operator after `plan_sla_days`.

Writing a new `<component>-<new-target>.md` and deleting the old one breaks all
four at once. Nothing validates `plan_id` against `target:`, so a refreshed plan
whose id still names the superseded version is correct as-is — `target:` is the
authoritative field.

**A drift is a re-review, not a find-and-replace.** The version number is the
cheapest thing that changed. A retarget can cross a release boundary that
invalidates the steps, the breaking-change evidence quoted in §1, the
`est_duration_min`, or `needs_reboot` — so re-read the notes for the NEW target
before you bump the number, and re-run the §2 pre-checks. If the new target
turns the change into a different job entirely (a major where a minor was
planned), that is the one case for superseding: say so in the new file and
carry the old plan's `finding_refs` and cross-references across by hand.

## Known phantoms — coverage asks for these, do NOT plan them

`coverage.py` reads the version snapshot, which reads MANIFEST PINS. It cannot
tell whether a pin governs the LIVE workload or a retired-but-still-running
artifact kept deliberately. When those differ, it reports a bump that must
never be applied — and re-reports it every sweep, so a planner gets dispatched
for it again and again. Check this list before planning; add to it when you
find another.

| Reported bump | Why it must not be applied | Owner |
|---|---|---|
| `authentik` image `17.11-bookworm → 18.6-bookworm` | `deployment/authentik-pg` has run **18.6 since the 2026-08-20 cutover**. The 17.11 pin in `helmrelease.yaml` governs only the bundled `statefulset/authentik-postgresql`, deliberately LEFT RUNNING as the rollback and still holding the pre-cutover data. The manifest says it outright: *"SAME major only: 18.x is a data-dir migration"* and *"do NOT set enabled: false here"*. Applying this bump migrates the data directory of the rollback — i.e. destroys the safety net while the thing it protects is fine. | `authentik-pg17-decommission` (status `awaiting-soak`). The pin disappears when that plan retires the StatefulSet; until then this row stays a phantom. Diagnosed by sweep finding `F-8ab2ee07`. |
| `superset-pg` image `17.11-alpine → 18.6-alpine` | `deployment/superset-pg18` has served Superset's metadata DB since the **2026-09-08 cutover** (`d9863640`). The 17.11 pin in `pg-deployment.yaml` governs only `deployment/superset-pg`, deliberately LEFT RUNNING as the rollback under an operator-directed no-soak sequencing override, and still holding the pre-cutover data. Applying this bump migrates the rollback's data directory — destroying the safety net while the thing it protects is healthy. Note the second-order trap: `pg18-deployment.yaml` in the SAME folder carries a legitimate 18.6 pin, so a reader seeing both can easily "reconcile" them the wrong way. | A `superset-pg-decommission` plan, **not yet written** — owed after ≥7 clean days on `superset-pg18`, same shape as `authentik-pg17-decommission`. That plan must also move `values.database.host` off the rollback *before* retiring it (already done in `f297f4b5`) and dispose of the still-Bound `superset-postgresql-data` PVC. Until it lands, this row stays a phantom. |

**The general shape:** if a plan's `current:` names a version that
`kubectl get deploy/sts -o jsonpath='{...image}'` does not show on the workload
that actually serves traffic, stop and find out which artifact the pin belongs
to before writing any steps. A second, older copy kept as a rollback is the
common cause.

**Why this lives here and not in `auto-update-policy.yaml`:** a deny rule
cannot express it. Deny globs match the component/dep key, and authentik's
chart leg (`2026.8.0 → 2026.8.1`, a legitimate update) comes from the SAME
snapshot row as the image leg — no glob separates them. And it would not help
anyway: `coverage.py` returns `PLAN` for `dn or utype == "major"`, so a deny
rule changes only the REASON TEXT, never removes the item from `needs_plan`.
A rule here would over-block a real update and still not stop the re-planning.

## On-demand NOW refs — `window: "now:<YYYY-MM-DD>"`

Besides a scheduled-window ref (`sun-attended:2026-09-20`), `window:` may carry
`now:<YYYY-MM-DD>`: the plan was picked for an operator-triggered, attended
on-demand NOW run on that date (`on_demand:` slot `now` in
`runbooks/maintenance-windows.yaml`; flow in `docs/sops/maintenance-windows.md`
§4 "Run approved plans NOW").

- **Only `runbooks/run-now.py stamp <ids>` writes it**, inside a NOW run, after
  `run-now.py preflight` passed. It rewrites the frontmatter `window:` line and
  nothing else (it re-parses and compares every other key before writing). Do
  not hand-write a `now:` ref to get a plan "run soon" — the preflight, not the
  stamp, is the gate, and a hand stamp only makes the plan look claimed.
- `validate_plans` accepts it without a weekday check; `est_duration_min` must
  fit the 480-minute on-demand ceiling, and a `needs_reboot` plan may not carry
  one.
- A plan stamped `now:<today>` that is not `executed` is treated as **already in
  today's NOW run**: `run-now.py preflight` refuses it unless the operator
  continues the SAME run (`--operator-go "<who/how>" --resume`).
- Not executed by the next day → the sweep's reconciler warns `STALE ON-DEMAND
  stamp`; re-run it (`home-operation run --issue <key>`) or set `window:` back to
  a scheduled slot or `null`.

## What counts as an "open plan" — three tiers

`python3 runbooks/maintenance-plan.py --open` is the canonical answer. A flat
file count is misleading, because three different things live in this directory:

| Tier | What it is | How to spot it |
|---|---|---|
| **EXECUTABLE** | A unit of work someone can run in a window. This is what "open plans" should mean. | has a `window:` |
| **PROGRAMME** | A parent/index doc for work split into stages. Carries the goal and the total duration; the *stages* are the executable units. | `status: superseded` + `target:` says "delivered in N stages" |
| **REFERENCE** | Deliberately unwindowed — break-glass contingencies, or attended projects that do not belong in the window system at all. | no `window:`, and that is intentional |

Counting all three together inflates the queue: on 2026-08-15 it turned 24 real
pieces of work into "33 plans", which is how a queue starts looking unmanageable
when it isn't. Those figures are a dated snapshot kept to illustrate the effect --
they are NOT the current count and are not maintained. For live numbers run
`python3 runbooks/maintenance-plan.py --open`, which prints the per-tier split.

Two reference cases worth knowing, because both look like neglect and are not:

- **`ingress-nginx-1.15.6`** — superseded by the Envoy migration, kept as a
  break-glass contingency. Revive it if the migration slips badly or an
  actively-exploited critical lands on the pinned version mid-migration.
- **`envoy-gateway-phase1..4`** — an attended project. Phase 2 alone is 120 min
  against a 90 min maximum window, and the phases are strictly sequential, so
  shuffling cannot make them fit. They run attended, outside the window system.

## Required frontmatter

```yaml
---
plan_id: affine-0.27.3            # kebab: <component>-<target>
component: affine                 # the app/chart/image short name
pr: 203                           # Renovate PR number (or null if none yet)
kind: image                       # image | chart | infra
current: "0.27.1"
target: "0.27.3"
update_type: minor                # patch | minor | major | security | migration | decommission | install | refactor | pilot | n/a
risk: medium                      # low | medium | high  (weights 1/2/3)
est_duration_min: 20
needs_reboot: false               # true → only a window with allow_reboot:true
touches:                          # interference surface — be precise
  namespaces: [default]
  resources: [helmrelease/affine, pvc/affine-data]
  shared: []                      # shared infra perturbed: gateway/envoy,
                                  # cert-manager, cni/cilium, coredns, a shared
                                  # DB, storage/longhorn.  NOT "ingress" —
                                  # ingress-nginx was deleted 2026-09-07
                                  # (ad1ea7c2) and there is no ingress
                                  # controller; routing is HTTPRoute onto the
                                  # envoy-internal / envoy-external Gateways in
                                  # ns network, so a plan that perturbs routing
                                  # must declare gateway/envoy to be scheduled
                                  # against the right interference surface.
depends_on: []                    # other plan_ids that must run first
conflicts_with: []               # plan_ids that must NOT share a window.
                                  # ONLY THIS FIELD IS HONOURED by the scheduler
                                  # (window-scheduler.py); a prose "run these
                                  # serially" rule in §6 schedules nothing, and a
                                  # `shared:` intersection is a warning, not a
                                  # veto. So: a plan whose §4 verification reads
                                  # Prometheus MUST list any same-night
                                  # kube-prometheus-stack bump here (and that
                                  # bump must list the plan) — the window's
                                  # instrument counts as shared infra. Declare
                                  # conflicts on BOTH sides: --validate checks
                                  # that refs resolve, not reciprocity.
exclusive: false                  # true => this plan must have its dated slot
                                  # TO ITSELF: nothing else is scheduled into
                                  # the same window, in EITHER direction (an
                                  # exclusive plan is refused an occupied slot;
                                  # any plan is refused a slot an exclusive one
                                  # holds). Use it for the constraint
                                  # conflicts_with cannot express — "no other
                                  # change may be in flight while this runs",
                                  # including plans not written yet (a node
                                  # roll, a storage engine move, a CNI bump).
                                  # Bare boolean only; a string is a --validate
                                  # error (the scheduler reads only `true`).
                                  # Enforced by window-scheduler.py (its sixth
                                  # slot guard) AND by --validate over
                                  # hand-written windows (F-48a45acf).
security_ref: null                # F-xxxxxxxx if this plan has a security driver.
capability_change: false          # P2.1: does this change what the software can
                                  # do / user-visible behaviour? true => never
                                  # unattended. A FACT, reviewed with the plan —
                                  # the execution class is DERIVED from it by
                                  # runbooks/autonomy-policy.yaml, never claimed.
rollback_class: git-revert        # git-revert | backup-restore | one-way.
                                  # backup-restore additionally requires a named
                                  # `backup_gate:` (a runtime restore-PROOF) to
                                  # ever run unattended. one-way => human-gated.
finding_refs: []                  # sweep findings this plan ANSWERS (P2.2). The
                                  # plan-or-page pass joins lane=PLAN findings to
                                  # plans on this field; a PLAN-lane critical with
                                  # no live plan carrying its id pages the operator
                                  # after plan_sla_days. Distinct from security_ref
                                  # (a citation); this is an ownership claim.
                                  # Format-checked by maintenance-plan.py --validate.
                                  # The DETAIL stays in the DB — see "Public repo"
                                  # below. Never inline CVE IDs or counts here.
review: null                      # `ready-for-go@YYYY-MM-DD` — the plan-reviewer
                                  # verdict, written by the sweep (rule 4d0b) in the
                                  # SAME edit that sets status: vetted, and ONLY on a
                                  # ready-for-go review. SD-10 (autonomy-policy.yaml
                                  # `preapproved_low_risk`, 2026-09-27): an AUTO-NIGHT
                                  # plan with risk: low, a runnable status and a review
                                  # <= 30d old is PRE-APPROVED for the nightly window
                                  # — it runs with NO operator GO (premises still
                                  # re-checked at runtime; morning report after).
                                  # A retarget/material amendment re-reviews. Never
                                  # hand-write it without a reviewer verdict.
status: draft                     # draft | vetted | scheduled | awaiting-go |
                                  #   awaiting-soak | executed | blocked |
                                  #   superseded | reference
                                  # (the FULL set — mirrors VALID_STATUSES in
                                  #   maintenance-plan.py, parity-tested)
                                  # awaiting-go = window agent asked for go/no-go;
                                  # the sweep re-reminds you every cycle until answered
window: null                      # e.g. "sun-attended:2026-09-20" once scheduled
                                  # (<window id from maintenance-windows.yaml>:<YYYY-MM-DD>)
                                  # or "now:<YYYY-MM-DD>" = stamped for an operator-
                                  # triggered on-demand NOW run on that date. ONLY
                                  # `runbooks/run-now.py stamp` writes a now: ref —
                                  # never hand-write one (see "On-demand NOW refs" below)
# auto_execute RETIRED 2026-08-26 (P2.1b) — execution class is now DERIVED
# from capability_change/rollback_class per runbooks/autonomy-policy.yaml.
# (original rationale: opt-in unattended (only honored if risk:low + policy allows))
sops_refs:                        # SOPs the executor must follow
  - docs/sops/application-update.md
generated: "2026-07-25"
---
```

## Required body sections

1. **Summary & why held** — what changes, and the breaking/risk reason it isn't
   auto-safe (quote the release-notes / migration-guide evidence). If the driver
   is a security finding, cite it — do not describe it (see below).
2. **Pre-checks** — commands to confirm the cluster is in a safe pre-state
   (health, backups fresh, no in-flight reconcile).
3. **Steps** — the exact GitOps change (file edits, `sops` edits, commit/push),
   numbered and copy-pasteable. Follow the referenced SOPs.
4. **Verification** — how to prove success. Flux Ready, pods healthy and an app
   probe are the *floor*, not the section. **Every plan MUST carry at least one
   assertion about the CONTENTS of the thing it changed** (`CONTENTS ASSERTION:`)
   **and MUST name the instrument each gate reads** (`CONTROL: metric …` /
   `CONTROL: alertname …`) — see the next heading; a plan without both is not
   vetted, and `plan-premises.py --controls <plan_id>` checks that every named
   instrument exists.
5. **Rollback** — the exact revert path if verification fails.
6. **Interference notes** — anything the window agent must know (shared infra it
   restarts, ordering constraints, why `conflicts_with` is set).

## Premise commands: what the runner accepts

`runbooks/plan-premises.py` runs every `premises[].run` through
`command_is_readonly()` BEFORE executing it, and a refused premise FAILS
(`REFUSED: ...`), exactly like a premise whose check came back wrong. On
2026-10-25 three plans had premises that failed or never ran for this reason.
Derived from the code, not guessed:

**Refused anywhere in the string, even inside quotes** (substring test):
`;` `&&` `||` `&` `` ` `` `$(` `>` `>>`. So also refused: `2>&1`, `2>/dev/null`,
`select(.x > 1)` in jq, a URL with `&`, `sed 's/a;b/c/'`.

**The string is split on every `|`, quoted or not.** A regex alternation
`grep -E 'a|b'` is cut mid-quote and refused as unparseable. Use `grep -e a -e b`.

**Every pipeline stage must start with an allowed command:**

| Command | Allowed subcommand = FIRST non-dash token |
|---|---|
| `kubectl` | `get describe logs top version api-resources explain cluster-info auth` |
| `flux` | `get check stats diff` |
| `talosctl` | `get version read list df health dmesg` |
| `helm` | `get list status show history` (NOT `template`) |
| `git` | `log show status diff rev-parse ls-files` |
| bare | `grep sed awk head tail wc cut sort uniq tr jq cat echo test true false` |

Consequences: `gh`, `curl`, `python3`, `xargs`, `ls`, `find`, `date`, `printf`,
`bash -c`, `for`/`while`/`if`, `kubectl exec|rollout|wait|port-forward|config`
and `helm template` are all refused. Any stage containing `-f`, `-w`,
`--follow` or `--watch` is refused (this includes `grep -f` and `kubectl get -f`).

**Put the verb FIRST.** The subcommand is the first token not starting with `-`,
so a flag VALUE in front of it is mistaken for the verb:
`kubectl -n monitoring get ...` is refused (`kubectl 'monitoring'`); write
`kubectl get deploy -n monitoring ...`. `--nodes=IP` (one token) is fine,
`--nodes IP` before the verb is not.

**Expect semantics.** Declare exactly ONE of `expect_exact` (equality after
`.strip()` of the output), `expect_contains` (substring), `expect_matches`
(Python `re.search` over the whole stripped output). Zero or two is a failure.
- EMPTY output is always a failure (fail closed), so a premise cannot assert
  "nothing matches" by printing nothing: use `grep -c ... ` (prints `0`) or
  `wc -l` and `expect_exact: "0"`.
- A non-zero exit WITH output is still evaluated; non-zero with empty output
  fails. `bash -o pipefail` is on. Timeout 60s.
- `expect_matches` is **Python `re`**: use `\s`, `\d`, `\S`. POSIX classes such
  as `[[:space:]]` are NOT supported (no error: it silently becomes a plain
  character set and matches the wrong thing). POSIX classes are fine inside the
  `grep` of the `run:` itself, which is real grep.
- Quote expected scalars in YAML (`"0"`, `"true"`): a bare `true` arrives as
  `True`. Quote the whole `run:` value if it contains `: ` or a frontmatter
  parse error hides the entire plan.

**Where the refused checks go instead.** `gh`, `curl`, registry or upstream
lookups, loops, file redirects and `kubectl exec` belong in the §2 pre-check
steps (run by the executor, which may use them). The premise then keeps to a
single allowed read of cluster or repo state, and the plan body states the
UNBLOCK condition for anything that needed the network.

Worked examples (all from 2026-10-25):

1. Upstream release lookup. BAD: premise `run: gh release view v1.40.0 -R <org>/<repo>`
   (`eg-release-compiles-1.40`; `gh` is not an allowed command). GOOD: drop the
   premise, put the `gh release view` in the §2 pre-check with the expected
   result, and keep a premise on what the cluster says, e.g.
   `run: kubectl get helmrelease -n network envoy-gateway -o jsonpath='{.spec.chart.spec.version}'`
   with `expect_exact: "<current>"`. The same applies to
   `curl -s <registry url> | python3 -c ...` (`curl` and `python3` refused).
2. Chained commands. BAD: `run: kubectl get node -o name; kubectl get pod -A -o name | wc -l`
   (`;`). GOOD: one premise per observation, each a single pipeline:
   `run: kubectl get pod -A -o name | wc -l`, `expect_matches: '^\d+$'`.
3. POSIX class in a regex. BAD: `expect_matches: '^model[[:space:]]*: 170$'`.
   GOOD: `expect_matches: '(?m)^model\s*: 170$'`, or keep the class in the
   `run:` (`... | grep -c '^model[[:space:]]*: 170$'`) and assert
   `expect_exact: "1"`.

Check before handing off: `.venv/bin/python3 runbooks/plan-premises.py <plan_id> --require-premises`
must print PASS with no `REFUSED` lines.

## Verification must assert CONTENTS, not SHAPE

**The rule, and it generalises past the table below:**

> Name the property this change could silently break, and assert that property
> **directly**. Never a proxy for it. If the assertion would still go green with
> the thing empty, wrong, or unreachable, it is not verification — it is a
> shape check, and shape checks pass loudest exactly when contents are gone.

This is the plan-side twin of `docs/sops/audit-script-correctness.md`: there, a
check that could not measure reported a result anyway; here, a check measures
the wrong noun. **A health signal that cannot distinguish "working" from
"empty" is not a health signal.** Three plans produced this failure on
2026-08-18/19 — worked examples in
[`docs/sops/verification-contents-not-shape.md`](../../../docs/sops/verification-contents-not-shape.md).

Every plan's §4 needs at least one assertion that **would fail if the thing were
empty or wrong while structurally healthy**. Write it as an explicit line:

```
CONTENTS ASSERTION: <the property> — measured by <command>, compared to <baseline>.
```

**And every §4 MUST also name its CONTROL — the metric or alert the gate
actually reads — as an explicit line, one per instrument:**

```
CONTROL: metric <metric_name> — <what the gate reads from it, and the floor/band>
CONTROL: alertname <AlertName> — <what state of it the gate asserts (not firing / firing)>
```

Why this is a required line and not a convention: a gate that names a metric or
an alert that does not exist passes loudest. An empty PromQL result is not an
error, and an `alertname` matcher that matches nothing is not an error either —
the edot-collector plan's own negative control proved it: the identical pipeline
pointed at a nonexistent metric printed `INGEST_LOW`, i.e. the check *could*
fail only because the author had tested that it could. Until 2026-09-22 nothing
checked at authoring time that a named instrument was real
(`grep -c "alertname\|metric" runbooks/plan-premises.py` read 0 — F-ab84875b).
Now `plan-premises.py --controls <plan_id>` does:

- every `CONTROL: alertname X` line, and every `alertname` matcher inside a
  premise's `run:`, is checked against the **repo's PrometheusRule manifests**
  (`kubernetes/**`, git-tracked — the only source that is true at authoring time);
- every `CONTROL: metric X` line, and every metric name inside a premise's PromQL
  (`query=` / `{__name__="…"}`), is checked against the **live Prometheus
  label index** (`--prom-url` / `SLO_PROM_URL`); with no oracle reachable the
  metric is reported **UNVERIFIED and the check fails** — an instrument that
  could not be confirmed is not confirmed;
- a plan with no `CONTROL:` line at all fails the check: a §4 that names no
  instrument has no gate, whatever its prose says.

Reviewers (`plan-reviewer-agent`) run it on every draft; the scheduler does not
(premises remain the run-time gate). The CONTROL line is the instrument, the
CONTENTS ASSERTION is the property — a plan needs both, and they are usually
the same sentence read from two ends.

### Per-class exemplars — use the row for your change class

| Change class | The shape check that will lie to you | The contents assertion you must write instead |
|---|---|---|
| **data migration** (dump/restore, DB replatform, repoint) | pod Ready, `select version()`, schema present, all N tables exist, HTTP 200 | **Exact row counts on BOTH databases, for the full table set (or the top N tables), diffed BEFORE the repoint.** `schema present` and `pod Ready` are NOT evidence — Django/Rails/Alembic will happily create every table with zero rows in them. `pg_stat_user_tables.n_live_tup` is an ESTIMATE and does not count: use `count(*)` (see `superset-pg-cutover` §3.4 for the `query_to_xml` per-table form that works on both PG14 and PG17). Repoint only on a silent `diff`. |
| **chart / version bump on anything SCRAPED** | volumes/pods healthy, HR Ready, chart version correct | **The metric series still arrive**: the scrape target is `up == 1` *and* a representative series returns a non-empty result over a window that starts after the change. A chart can ship a NetworkPolicy, a port rename or an auth default in a *patch* and cut the scrape while the workload stays perfect. |
| **frontend / bundler / asset pipeline** | build exited 0, pod Ready, `/` returns 200 | **The fingerprinted artifacts actually serve**, diffed against a pre-change baseline: enumerate the digest-named assets the page references, fetch each, assert 200 **and** a plausible byte size **and** a body that is not `<!DOCTYPE`. A bundler bump fails silently as a *different bundle*, not as a failed build (`docs/sops/self-built-image-rebuild.md`; `absenty-drop-npm-runtime` §7 is the reference implementation). |
| **anything log-emitting** (runtime bump, logging config, log-noise reduction) | `Running`, logging configured, line rate fell | **Documents actually reach Elasticsearch**: query `logs-generic-default` filtered on `resource.attributes.k8s.namespace.name` + `k8s.container.name` for a window after the change and assert a **non-zero floor**, not only a ceiling. Four Rails apps are `Running` with logging configured and ship **zero** log documents — a plan whose only assertion is "line rate dropped" scores that as a triumph. |
| **cache / broker replatform** (redis, rabbit, memcached) | pod Ready, `redis-cli ping` → `PONG` | **A real round-trip**: write a throwaway key and read it back, assert `DBSIZE`/queue depth is non-zero where the app has live state, and assert the *consumer* reconnected (celery `inspect ping`, a delivered job). `PONG` is a liveness probe wearing a verification costume. |
| **storage / volume work** | volume `state=attached`, `robustness=healthy` | **A real read/write round-trip through a mounted PVC** on the affected class, plus the scrape row above — Longhorn's own health says nothing about whether anything can still *use* it. |
| **search / index / vector store** | index exists, green cluster status | **Document count and a query that returns results.** An empty index is green. |
| **auth / SSO / identity** | pods Ready, `/-/health/ready` 200 | **A real login through each affected path**, exercising the provider rows the change touched (see `project_authentik_blueprint_grant_types`: providers with `grant_types: []` are perfectly healthy and every login fails). |
| **metadata / bulk content backfill** | files written, counter moved | **Sample the written artifacts and assert they contain real values**, not empty stubs — a coverage percentage counts files, not their contents. |

### Two corollaries worth stating

- **Order matters for migrations.** The contents comparison must run *before*
  the repoint/cutover, while the old source is still authoritative and the
  rollback is free. Verifying after the app is already serving turns an
  abort into an incident.
- **A ceiling without a floor is a shape check.** Any assertion of the form
  "X should go down" needs the matching "and X must still be > 0", or the
  total disappearance of X reads as complete success.

## Shell hygiene in §3/§4 — the executor runs zsh on the Mac mini

A verification that cannot *run* reads as a failed window, and two shell
traps have already produced that (`feedback_commit_only_untracked_and_zsh_splitting`):

- **Quote every `-o jsonpath=` / `-o custom-columns=` argument that contains
  `[`, `?` or `*`.** Unquoted `{.items[0]...}` or `RESTARTS:.status.containerStatuses[0].restartCount`
  aborts under zsh with `no matches found` before kubectl runs. Single-quote
  the whole argument; if it must interpolate a shell variable, double-quote
  it and escape nothing else.
- **Capture port-forward PIDs with `$!` and kill by PID, never `kill %1`.**
  Job control is not available in a non-interactive shell, so `kill %1` fails
  and the forward leaks (or, worse, a later `kill %1` hits a different job).
  Pattern: `kubectl port-forward ... >/dev/null 2>&1 & PF=$!; sleep 2; ...; kill $PF 2>/dev/null`.
  A forward also dies with the pod it targets — re-establish it after any
  Recreate before the next assertion.

## Public repo — vulnerability detail does NOT go in a plan

**This repository is public and plans sit here for weeks in `draft` / `blocked` /
`scheduled` state**, describing gaps that are still open. Full convention and the
exact boundary: **`docs/sops/vulnerability-disclosure.md`**.

The test, applied to every sentence you write:

> Does this tell a reader (a) *what is currently unfixed*, on (b) *a specific
> service we run*? **Both true → it does not go in the plan.**

| Write this | Not this |
|---|---|
| `security_ref: F-35f34061` + the reference block | "N fixable CRITICAL CVEs on controller vX.Y.Z" |
| image tags, chart versions, digests, build dates | a CVE ID tied to a currently-deployed artifact |
| "post-rebuild: 0 fixable CRITICAL" (a **zero** is safe) | any **non-zero** count for something we run |
| "exploitability assessed on the finding record" | "not network-reachable, exploitability low" |
| the verification *command* | the scanner *output* |

The same rule applies to the **commit message** that adds or updates the plan.

### How to cite instead

```bash
source runbooks/lib/sweep-pg-dsn.sh && sweep_pg_dsn_up

# The CVE check has almost certainly already filed it:
runbooks/policy-cli.py finding list --section security --grep <image-or-component>

# Attach your analysis (why the obvious fix doesn't work, what the real blocker is):
runbooks/policy-cli.py finding detail F-xxxxxxxx --plan <plan_id> --detail-file /tmp/d.md

# No finding exists (scanner blind spot, or a residual after partial remediation)?
runbooks/policy-cli.py finding add --title '<publish-safe one-liner>' \
  --component <name> --plan <plan_id> --detail-file /tmp/d.md

# Print the block to paste into the plan:
runbooks/policy-cli.py finding ref F-xxxxxxxx
```

Losing the "why" would be worse than the disclosure — that is why the reference
is mandatory, not optional. The finding **outlives the plan**: plans are deleted
once executed, the finding record is the durable answer to "why did we do this".
