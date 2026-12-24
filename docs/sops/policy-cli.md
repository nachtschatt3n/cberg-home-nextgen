# SOP: policy-cli — operator interface for sweep_history policy tables

> Description: How to edit the four operator-curated policy tables that back the daily sweep (accepted_risks, slo_definitions, noise_suppressions, security_acceptances) from the operator's local Claude CLI / mise session.
> Version: `2026.09.28`
> Last Updated: `2026-09-28`
> Owner: `homelab-operator`

---

## 1) Description

After the 2026-05-27 policy-in-DB migration, four categories of operator decisions moved from git-tracked files into purpose-built tables in the sweep-history Postgres. `runbooks/policy-cli.py` is the operator's editing surface: it auto-port-forwards postgresql, decodes the `WRITER_DSN` secret, and runs typed INSERT/UPDATE/DELETE commands.

- Scope: editing policy from the operator's Mac (mise toolchain). The dashboard at `https://sweep.<DOMAIN>/policies/` is the read-only counterpart.
- Prerequisites: a working `kubectl` context (the same kubeconfig used by `runbooks/sweep-run.py`) + mise.
- Out of scope: schema changes (those live in `kubernetes/apps/databases/sweep-history/app/schema-configmap.yaml`).

---

## 2) Overview

The four tables and their CLI namespaces:

| Table | CLI namespace | Replaced |
|---|---|---|
| `accepted_risks` | `policy-cli risk …` | `docs/security-accepted-risks.md` |
| `slo_definitions` | `policy-cli slo …` | `runbooks/slo-catalog.yaml` |
| `noise_suppressions` | `policy-cli noise …` | `runbooks/noise_allowlist.yaml` |
| `security_acceptances` | `policy-cli sec …` | `runbooks/security_check_acceptances.py` |

Every entity supports `list`, `add`, `disable`, `delete`. Risk + SLO also have `show`. Risk also has `review` (bumps `last_reviewed_at`), `renew` (new expiry, re-enables a lapsed AR), `edit` (update description/severity/justification/**expiry** **in place** — the only way to change an AR without losing `accepted_at`), `match` (preview which open findings a candidate description would suppress — **run this before every `risk add`**), and `lint` (reports AR descriptions that have drifted out of matching, gone inert, or EXPIRED — and names the ARs that are REGISTER-ONLY, i.e. enforced elsewhere). SLO also has `update` (patch numerator/denominator/target/window in place).

**Every AR expires — systematically (F-d5486ff1, 2026-09-28).** Each AR carries a created date (`accepted_at`) and a deadline (`metadata.expires_at`, the LAST day in force — inclusive). The lifecycle:

| Stage | What happens | Where |
|---|---|---|
| add | `risk add` REFUSES without `--expires YYYY-MM-DD`, refuses a date more than **180 days** out, refuses a past date (unless `--allow-expired`), and refuses the withdrawn `--no-expiry`. Name the condition you are waiting for in `--justification`; the date is when you re-check it. | `policy-cli.py` |
| change | `risk edit AR-0xx --expires D` (same 180-day ceiling). `--expires none` is REFUSED — a deadline cannot be cleared. | `policy-cli.py` |
| warn | 14 days before expiry the AR appears as a numbered `AR-RENEW?` line on the sweep board and in the weekly ops retro ("Accepted-risk renewals"). | `render-board.py`, `ops-retro.py` |
| renew | `risk renew AR-0xx [--expires D \| --days N]` — default +90 days, max 180; bumps `last_reviewed_at`, counts `renew_count`. It also re-enables an AR the sweep auto-disabled for expiry — and ONLY that: an AR disabled for any other reason stays off. | `policy-cli.py` |
| lapse | Every sweep (`_apply_ar_suppression`, before suppressing) AUTO-DISABLES each enabled AR past its date: `enabled=false`, `metadata.disabled_reason=expired`, `disabled_at`, `disabled_by`. The row is kept; its findings re-surface at their own severity on the same pass, and the sweep log + board name it. | `sweep-run.py` → `lib/ar_expiry.auto_disable_expired` |
| retire | `risk disable AR-0xx --reason '...'` — `--reason` is required and kept in `metadata.disabled_reason`. Prefer this over `delete`: the register is the history. | `policy-cli.py` |

Past its date an AR stops suppressing in BOTH layers even before the disable runs (the sweep's `_apply_ar_suppression` and `security-check.py`'s emit-time re-tag compare in Python via `lib/ar_expiry.is_expired`; an UNREADABLE date counts as expired). A MISSING expiry still suppresses — a hand-inserted row must not flip a class of findings — but no sanctioned path can produce one any more, and `risk lint` + the board flag it (`NO EXPIRY recorded`). **The gate binds only on a RECORDED `metadata.expires_at`**: a deadline written in justification prose enforces nothing, which is how AR-042 suppressed a flat battery cell for 14 days past its own "accept until" date. `risk lint` names those too (`justification states a deadline that NOTHING ENFORCES`). The rules live once, in `runbooks/lib/ar_expiry.py`; tests in `runbooks/tests/test-ar-expiry-gate.py` and `test-ar-systematic-expiry.py`.

**AR descriptions are substring matchers, so they must be drift-stable.** `risk add` and `risk edit` both REFUSE a description containing a patch-level version (`x.y.z`) or a volatile count (CVE/device tally) unless `--allow-drift` is passed. `risk lint` flags two signals: `at risk` (static — embeds a version/count) and `DRIFTING NOW` (the description matches zero open findings but a shorter prefix of it matches one — proof the tail already drifted). AR-030 and AR-047 both lapsed this way.

**Not every AR is a needle — REGISTER-ONLY.** Some register entries are enforced
somewhere else and their description is a heading the operator reads, never a
substring of a generated title: the ingress allowlist (a `security_acceptances` row
whose `ar_id` cites the AR), an exemption set coded into `security-check.py`
(`ACCEPTED_PRIVILEGED`, `ACCEPTED_ROOT_UID`), or an operator posture decision no
detector exists for. Until 2026-09-23 `risk lint` read all of them as INERT — 21 of
22 INERT rows (F-5c48a0fc) — and told the operator to rewrite headings as needles.
It now reports them `[REGISTER-ONLY]` with the anchor that enforces them. Two anchors
count: an **enabled** `security_acceptances` citation (derived from the table every
run — a disabled row anchors nothing), and `metadata.register_only=true` with an
`enforced_in` pointer, written by `risk add|edit AR-0xx --register-only <anchor>`.
The anchor is `<file>:<SYMBOL>` (e.g. `security-check.py:ACCEPTED_PRIVILEGED` — the
file must exist under `runbooks/` and the symbol must occur in it, or the CLI refuses:
a pointer to a renamed set is the inert AR one hop further away) or the literal
`register-only:posture` for a decision nothing detects. `--register-only none` clears
it. Only the never-matched case is reclassified: a register-only AR whose description
DOES match a title lints as a needle (`ok` / `at risk` / `DRIFTING NOW`), and an AR
with neither anchor is still INERT. On `risk add`, `--register-only` satisfies the
matches-nothing gate on its own.

**A description is a NEEDLE, not prose — and `risk lint` will not catch prose.** The
description is used as a case-insensitive **substring of a finding title**
(`_apply_ar_suppression`, `runbooks/sweep-run.py`). A sentence explaining *why* the
risk is accepted is almost never a substring of a generated title, so such an AR
suppresses nothing while reporting success. This has shipped three times; AR-080
("Go stdlib CVEs reported against the bundled gosu binary…") sat enabled for a day
covering four findings and matching zero. `risk lint` reports it `[ok]`, because its
`DRIFTING NOW` probe only fires when a shorter **prefix** matches — and no prefix of
a sentence matches an image title either. **`risk lint` is a periodic regression
check, not a pre-write validator.** The reason belongs in `--justification`, which is
free prose and is never matched against anything.

**AR authoring workflow — do this in order:**

1. `risk match --description '<candidate>'` — confirm it covers the rows you mean,
   and nothing you don't. A needle that is too short silently absorbs future genuine
   findings; the preview is the only place that is visible before it happens.
2. `risk add …` — it now refuses a needle matching zero open findings
   (`--allow-nomatch` for a deliberately forward-looking AR) and a non-drift-stable
   one (`--allow-drift`).
3. Put the evidence and the reasoning in `--justification`, not in `--description`.

Name the component as it appears in the title, scoped to the **major line** so it
survives patch drift and lapses at the major boundary — which is the intended
re-review trigger: `postgres:17.`, `node:22.`, `bitnamilegacy/postgresql:14.17`.

**Two classes of finding are exempt from AR substring suppression entirely**
(`_apply_ar_suppression` in `runbooks/sweep-run.py`). **The same matcher exists a
second time in `Findings.suppress_accepted` (`runbooks/security-check.py`) and does
NOT yet carry these guards** — tracked on `F-21ceb683`; until it lands, an
audit-integrity finding can still be tagged at emit time even though the
reconcile pass will no longer do it:

1. **Audit-integrity findings** — `metadata.risk_nature` in
   `{policy-drift, audit-coverage-gap, audit-integrity, meta}`, or a
   `metadata.subsection` starting `audit_` / `audit-`. These report that the
   audit machinery itself is mis-firing.
2. **A finding about a specific AR, matched by that same AR** —
   `metadata.ar_id` equals the AR being applied. Self-suppression is never a
   legitimate outcome.

Why: on 2026-08-18 a finding reporting *"AR-063 no longer suppresses its
target"* was tagged `[AR-063] accepted`, because re-wording AR-063 to the bare
`iib0011/omni-tools` made that string occur inside the sentence describing
AR-063's own breakage. The report of the failure was eaten by the thing that
failed. Regression test: `runbooks/tests/test-ar-suppression-guard.py` (9/9).
If a suppression pass exempts anything, it says so in the run log — an
over-broad description is visible rather than silently matching nothing.

A fifth namespace, `policy-cli finding …`, reads/writes the **`sweep_findings`**
table. It is not a policy table — it is where **vulnerability detail lives instead
of in this public repo** (`list` / `show` / `ref` / `add` / `detail`). See
[vulnerability-disclosure.md](vulnerability-disclosure.md) for the boundary and
the workflow; do not paste CVE detail into a committed file.

`enabled = false` is soft-disable — preferred over hard delete when you want an audit trail. Loaders treat disabled rows as absent.

---

## 3) Blueprints

N/A — this is a CLI tool, not a manifest. Implementation: `runbooks/policy-cli.py`.

---

## 4) Operational Instructions

Run from the repo root (or anywhere — mise activates the venv automatically):

```bash
# always-safe inspection
python3 runbooks/policy-cli.py stats
python3 runbooks/policy-cli.py risk list
python3 runbooks/policy-cli.py slo list
python3 runbooks/policy-cli.py noise list
python3 runbooks/policy-cli.py sec list

# edits
# ALWAYS preview the needle first — `risk add` refuses one that matches nothing
python3 runbooks/policy-cli.py risk match --description 'authentik'
python3 runbooks/policy-cli.py risk add AR-028 \
    --description 'authentik' \
    --severity informational \
    --expires 2026-12-27 \
    --justification 'admin password rotated 2026-06-01; previous credential was committed, rotated + service restarted'

# renew one that came up on the board as AR-RENEW? (default +90d, max 180d)
python3 runbooks/policy-cli.py risk renew AR-028
# retire one — the reason is required and kept on the row
python3 runbooks/policy-cli.py risk disable AR-028 --reason 'premise false: fixed upstream in <tag>'

python3 runbooks/policy-cli.py slo add my-new-slo \
    --source prom --target 0.99 --window 30d \
    --numerator 'sum(up{job="my-job"})' \
    --denominator 'count(up{job="my-job"})' \
    --tag pilot --tag broker

# soft-disable preserves audit trail
python3 runbooks/policy-cli.py noise disable 42
python3 runbooks/policy-cli.py noise delete 42   # only when sure

# periodic backup snapshot
python3 runbooks/policy-cli.py export --out ~/policy-backups/$(date +%Y-%m-%d)/
```

The CLI auto-resolves the DSN via `kubectl get secret -n databases sweep-history`. If `SWEEP_PG_DSN` is already set in the env (e.g. inside `sweep-run.py`), the CLI reuses it and skips the port-forward.

---

## 5) Examples

### Add a new accepted risk

You decide that the noisy Falco rule for one container is acceptable for 30 days while you decide on a permanent mute path.

**Step 1 — preview the needle.** The description is a substring of the finding
*title*, so start from the title, not from the explanation:

```bash
python3 runbooks/policy-cli.py risk match --description 'argocd-repo-server'
```

```
needle: 'argocd-repo-server'
  would suppress 1 open finding(s):
    F-3f1c9a02  warning       argocd-repo-server: Falco rule drop+exec fired ...
```

**Step 2 — write it,** putting the reasoning in `--justification` (free prose,
never matched against anything):

```bash
python3 runbooks/policy-cli.py risk add AR-028 \
    --description 'argocd-repo-server' \
    --severity warning \
    --expires 2026-09-18 \
    --justification 'Falco rule 100412 (drop+exec): the Argo CD container does a legitimate fs-write during sync; rule tuning planned for sprint X. Re-review 2026-09-18.'
```

Had step 1 printed `MATCHES NOTHING`, `risk add` would have refused with exit 2 —
which is the point: an AR whose description reads like an explanation suppresses
nothing while looking like it worked.

### Disable an SLO temporarily during a migration

```bash
python3 runbooks/policy-cli.py slo disable longhorn-volume-health
# … do migration work that intentionally creates degraded volumes …
python3 runbooks/policy-cli.py slo disable longhorn-volume-health  # idempotent — already disabled
# (no current `enable` subcommand; UPDATE via psql or re-add via `delete` + `add`)
```

### Add a noise suppression for a new flaky device

```bash
python3 runbooks/policy-cli.py noise add \
    --category flaky_iot_devices \
    --match-key name \
    --match-value 'Doorbell (Aqara)' \
    --note 'Aqara T1 doorbell — battery-saving sleep cycle causes hourly reconnects'
```

### Whitelist a new external-ingress app

```bash
python3 runbooks/policy-cli.py sec add \
    --category external_ingress_accepted \
    --pattern 'new-public-app' \
    --ar-id AR-027 \
    --note 'app is read-only; auth handled by app itself'
```

If the app's hostname is not under the cluster domain, add a second entry with the exact
pair `<route-name>=<hostname>`. The route name alone accepts the exposure, not a foreign
hostname, so any other foreign host on that route still raises.

---

## 6) Verification Tests

After any add/disable/delete:

```bash
python3 runbooks/policy-cli.py stats                  # row counts shift as expected
python3 runbooks/policy-cli.py <ns> list              # newly-added row visible
python3 runbooks/tests/test-ar-suppression-guard.py   # 9/9 — the two exemption classes
```

For accepted_risks: rerun security-check.py end-to-end and confirm the matching finding is now tagged `🛡️ [AR-NNN]` instead of being flagged critical/warning:

```bash
# Verification runs must NOT auto-close: a partial rerun would resolve every
# security finding it did not re-emit (auto-close is section-scoped, not
# cycle-scoped — see runbooks/lib/findings_writer.py).
SWEEP_AUTOCLOSE=0 SWEEP_PG_DSN=... python3 runbooks/security-check.py \
  | grep -F "[AR-028]" || echo "AR-028 not yet matching anything"
```

To preview what a full run *would* close without writing, use `SWEEP_AUTOCLOSE_DRYRUN=1` instead.

For SLOs: rerun slo-check.py:

```bash
SWEEP_PG_DSN=... python3 runbooks/slo-check.py --once --no-write
```

Browse the dashboard:

```
https://sweep.<DOMAIN>/policies/                  # landing
https://sweep.<DOMAIN>/policies/accepted-risks    # row list
https://sweep.<DOMAIN>/policies/slos
https://sweep.<DOMAIN>/policies/noise
https://sweep.<DOMAIN>/policies/security
```

---

## 7) Troubleshooting

**"port-forward postgresql:5432 timed out"** — kubectl context not pointing at the cluster, or the pod isn't running. Run `kubectl get pod -n databases` and confirm `postgresql-*` is `Running 1/1`.

**"could not decode sweep-history WRITER_DSN"** — the SOPS secret `sweep-history` in `databases` namespace is missing or unreadable. Check `kubectl get secret -n databases sweep-history -o yaml`. Re-apply manifests if needed via Flux.

**"AR-XXX already exists"** on `risk add` — the AR-ID is already in use. Either pick a new ID or `delete` first.

**"REFUSING: … would suppress no open finding, so this AR is inert"** on `risk add` (exit 2) — the description is not a substring of any open finding title, usually because it was written as an explanation rather than as a needle. Run `risk match --description '<candidate>'` and work back from the finding title; move the reasoning into `--justification`. If the AR is deliberately forward-looking (the finding is not open yet), pass `--allow-nomatch`.

**"REFUSING: … would suppress N open findings (ceiling 12)"** on `risk add` (exit 2) — the needle is too broad, and it is re-applied on every future sweep, so it will also absorb findings nobody has decided to accept. Review the list with `risk match`, then narrow it. Pass `--allow-broad` only when the breadth is genuinely intended.

**"REFUSING: proposed description is not drift-stable"** on `risk add` / `risk edit` (exit 2) — the description embeds a patch version (`x.y.z`) or a volatile count, so it will stop matching on the next bump. Scope to the major line instead (`postgres:17.`, `node:22.`). `--allow-drift` overrides.

**"permission denied for table accepted_risks"** on a write — `sweep_writer` should have DML. Verify with `psql -c '\dp accepted_risks'`. If grants are missing, re-run the init Job (bump to v3 or higher).

**"must be owner of table sweep_findings"** on DDL — expected. `sweep_writer` has DML but not ownership, so `CREATE INDEX` / `ALTER TABLE` cannot come from the CLI or from a migration script. Ship the DDL in `schema-configmap.yaml` and bump the init Job suffix (`docs/sops/immutable-job-image-bumps.md`), which runs as the owner.

**`note: F-xxxxxxxx was renamed to F-yyyyyyyy (fingerprint migration)`** — not an error. `finding_id` is derived from the fingerprint, so it is re-derived whenever the identity function changes; the id you passed is a historical alias recorded in `metadata.prior_finding_ids`, and the CLI resolved it to the row that owns it today. Use the new id going forward. The full procedure for such a change is [sweep-findings-lifecycle.md](sweep-findings-lifecycle.md) §4.1b.

---

## 8) Diagnose Examples

```bash
# Direct psql session (requires port-forward first)
kubectl port-forward -n databases svc/postgresql 5433:5432 &
psql "$(kubectl get secret -n databases sweep-history -o jsonpath='{.data.WRITER_DSN}' \
       | base64 -d | sed 's|postgresql\.databases\.svc\.cluster\.local:5432|127.0.0.1:5433|')"

# In psql:
\dt                                            # all tables
SELECT ar_id, severity, status FROM accepted_risks;
SELECT name, target, window_size FROM slo_definitions WHERE enabled;
SELECT category, COUNT(*) FROM noise_suppressions GROUP BY category;
```

---

## 9) Health Check

`policy-cli stats` is the quick health check — counts should be within ~5 of historical baseline (27 ARs, 3 SLOs, ~24 noise, ~88 security acceptances as of 2026-05-27). Significant drops mean something deleted rows en masse — inspect with `policy-cli risk list` etc.

---

## 10) Security Check

- The CLI uses `sweep_writer` DSN (DML, no DDL). It cannot create or drop tables — schema is GitOps-controlled via the init Job manifest.
- The DSN secret is SOPS-encrypted at rest; only operators with the age key can decode it locally.
- Dashboard `/policies/*` endpoints are LAN-only (internal ingress, no Authentik) — same exposure surface as the rest of the sweep dashboard.
- `policy-cli export` writes plain-text YAML to disk — store backup directories somewhere encrypted (e.g. inside the operator's encrypted home dir, not in plain-text on a shared volume).

---

## 11) Rollback Plan

To roll back a recent edit:

1. Find the row ID via `policy-cli <ns> list`.
2. Either `policy-cli <ns> delete <ID>` (hard) or `policy-cli <ns> disable <ID>` (soft).
3. For accepted_risks, also consider whether the matching findings should be re-flagged: rerun `security-check.py` after the change.
4. For deleted SLOs, the historical `slo_snapshots` rows remain — useful evidence even after the definition is gone.

To restore from a `policy-cli export` snapshot: import via direct psql `COPY FROM` (no `import` subcommand today — Phase 3 polish task).

---

## 12) References

- [SOP-TEMPLATE.md](SOP-TEMPLATE.md) — section structure
- [sli-catalog.md](sli-catalog.md) — SLO inventory + when to add a new SLO
- `runbooks/policy-cli.py` — the CLI implementation
- `runbooks/sweep-run.py` — shares the same port-forward + DSN mechanic
- `kubernetes/apps/databases/sweep-history/app/schema-configmap.yaml` — the four table schemas
- `containers/sweep-dashboard/app/main.py` — read-only `/policies/*` and `/api/policies/*` route handlers
- [vulnerability-disclosure.md](vulnerability-disclosure.md) — the `finding` namespace and the public-repo boundary
- [sweep-findings-lifecycle.md](sweep-findings-lifecycle.md) — finding identity (§4.1 step 2: AR tags are stripped from the fingerprint, so a policy edit must never rename a finding), the `resolved_at`/`status` invariant, and §4.1b for changing the identity function

---

## Version History

| Date | Version | Change |
|---|---|---|
| 2026-05-27 | 2026.05.27 | Initial — Phase 3 of policy-in-DB migration |
| 2026-08-18 | 2026.08.18 | Documented `risk edit` / `risk lint` / `slo update`; drift-stable AR description rule; made the §6 verification rerun non-destructive (`SWEEP_AUTOCLOSE=0`); documented the two AR-suppression exemption classes (audit-integrity + self-reference) after F-21ceb683, and the not-yet-guarded second matcher in `security-check.py` |
| 2026-08-19 | 2026.08.19 | Documented `risk match`; the AR-authoring workflow and the prose-description failure mode (`risk lint` is a regression check, not a pre-write validator); `risk add` now refuses inert, over-broad and drift-unstable descriptions; rewrote both `risk add` examples, which the new guards would have rejected |
| 2026-09-23 | 2026.09.23 | `risk lint` REGISTER-ONLY class (F-5c48a0fc): an AR cited by an enabled `security_acceptances` row, or carrying `metadata.register_only=true` + `enforced_in`, is reported with its anchor instead of as INERT; `risk add|edit --register-only <anchor>` (`none` clears) with a file:SYMBOL existence gate |
