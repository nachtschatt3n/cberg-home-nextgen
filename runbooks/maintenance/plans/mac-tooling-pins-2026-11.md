---
plan_id: mac-tooling-pins-2026-11
component: flate                      # the flate pin in .mise.toml + the flate CI action ref (Flate Render Gate). NOT a cluster workload. helm/helmfile left this plan when they were merged (see section 1).
pr: 503                               # Renovate "update flate group (minor)", branch renovate/flate: .mise.toml pin + action ref, 0.6.5 -> 0.8.2
kind: config
current: "flate 0.6.5 (+ action ref v0.6.5)"
target: "flate 0.8.2 (+ action ref v0.8.2)"
update_type: minor                    # 0.x minor, but it carries upstream BREAKING changes (0.7.0 removed --allow-missing-secrets; 0.7.0/0.8.x changed the result vocabulary) - see 1.1
risk: medium                          # nothing in the cluster changes, but the render gate that every kubernetes/** PR and the auto-update G4 lane depend on is rewritten; a wrong rewrite is a SILENT-GREEN gate (measured, 1.2)
est_duration_min: 90                  # pre-checks 20, branch prep + local verify 35, CI round-trip 20, merge + post-checks 15
needs_reboot: false
touches:
  namespaces: []                      # nothing in the cluster changes; no cluster call in this plan
  resources:
    - .mise.toml                                          # 1 pin line (flate)
    - .github/workflows/flux-local.yaml                   # action ref, gate command, gate script, paths filter
    - .github/flate-supply.yaml                           # NEW: one placeholder Secret (non-secret value) for offline render
    - runbooks/tests/test-flate-gate-mitigations.py       # fixtures + env-name assertion follow the new gate shape
    - runbooks/auto-update-policy.yaml                    # explicit temporary hold for the flate group (phase 1), removed at merge
    - README.md                                           # version line 630
  shared:
    - flate-render-gate               # CI check "Flate Render Gate" + auto-update G4 lane (every Renovate kubernetes PR)
    - mac-toolchain                   # the local .mise.toml flate pin (local reproduction only)
depends_on: []
conflicts_with:
  - talos-linux-1.14.6                # it lists this plan back; it edits .mise.toml (talosctl pin) and owns a Sunday slot - do not interleave
exclusive: false
security_ref: null
capability_change: false              # the gate keeps the same job: render the whole fleet offline and fail on any new unrenderable object; no cluster behaviour changes
rollback_class: git-revert            # one squash merge; old binary stays installed under ~/.local/share/mise/installs
finding_refs: []                      # policy-cli finding list --grep flate / --grep mise-tool (2026-12-05): no finding owns this pin (F-7d6058bf is a stale-gate symptom on PR #395, not this bump)
premises:
  - id: flate-pin-still-0.6.5
    why: "Step 2.2 seds this exact pin line; if it moved (Renovate merge, hand bump) this plan is stale. Run from the repo root."
    run: 'grep -c ''^"github:home-operations/flate" = "0.6.5"'' .mise.toml'
    expect_exact: "1"
  - id: action-ref-still-v0.6.5
    why: "The pin and the action ref must move in lockstep (workflow comment + test-flate-gate-mitigations.py section 5); step 2.3 seds this exact ref."
    run: "grep -c 'home-operations/flate/action@v0.6.5' .github/workflows/flux-local.yaml"
    expect_exact: "1"
  - id: gate-still-uses-removed-flag
    why: "The breakage evidence (1.1) is that the gate command still passes --allow-missing-secrets, which flate >=0.7.0 rejects with 'unknown flag'. If it is already gone, someone migrated the gate and section 3 must be re-derived."
    run: "grep -c -e '--allow-missing-secrets' .github/workflows/flux-local.yaml"
    expect_exact: "1"
  - id: gate-still-allowlists-oc8-as-failure
    why: "The gate rewrite (step 2.4) replaces the EXPECTED_FAILURES allowlist (oc8 as a FAILURE) with EXPECTED_SKIPPED (oc8 as a SKIP, 0.8.2 vocabulary). If the oc8 entry is gone, the allowlist changed and 1.2 must be re-measured."
    run: "grep -c 'HelmRelease ai/oc8' .github/workflows/flux-local.yaml"
    expect_exact: "1"
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
generated: "2026-11-09"               # re-planned in place 2026-12-05 (needs_replan premise-fail: helm + helmfile already merged; flate retargeted 0.7.0 -> 0.8.2)
---

# mac-tooling-pins-2026-11

An attended repo/CI change, not a cluster maintenance window. Nothing in the cluster changes and no reboot.
It can run in any attended slot or as an on-demand NOW run. The only scheduling constraint is not to share a
day with `talos-linux-1.14.6` (also edits `.mise.toml`).

## 1. Summary & why held

**Re-plan 2026-12-05.** The plan was flagged `needs_replan: premise-fail: pins-still-current: got '1', want exactly '3'`.
Re-measured read-only:

| Pin | Plan's `current` | Live in `.mise.toml` (2026-12-05) | State |
|---|---|---|---|
| helm | 3.22.1 | `"aqua:helm/helm" = "4.3.2"` | **DONE** (`443ce4d76`, PR #296) - dropped from this plan |
| helmfile | 0.171.0 | `"aqua:helmfile/helmfile" = "1.8.6"` | **DONE** (`07cd407f3`, PR #297, landed at 1.8.6 not 1.8.4) - dropped |
| flate | 0.6.5 | `"github:home-operations/flate" = "0.6.5"`, action `@v0.6.5` | **REMAINS** - this plan |
| flux2 CLI (#471, was deferred) | 2.9.6 | `2.10.1` (`5072dd0f3` + `999ed31fc` "operator-approved", ahead of the v2.9.6 distribution) | out of scope now; the old deferral premise is removed |
| talosctl (#247, deferred) | 1.14.1 | `1.14.1`, nodes `Talos (v1.14.1)` | still owned by `talos-linux-1.14.6`; not this plan |

So the plan now covers ONE change: Renovate #503 (flate group), now **0.6.5 -> 0.8.2** (latest upstream release,
`gh release list -R home-operations/flate`: v0.8.2 2026-12-02 is `Latest`; PR #503 diff is exactly the `.mise.toml`
pin and `uses: home-operations/flate/action@v0.8.2`).

**Why it is held, and why it cannot merge as-is:** merging #503 unchanged turns the Flate Render Gate red on every
`kubernetes/**` PR (1.1), and the obvious one-line fix turns it **silently green** on real breakage (1.2). It needs a
gate rewrite in the same merge. The auto-updater holds #503 today only because its group title does not parse
(`update <dep> ( x -> y )` shape); phase 1 makes the hold explicit.

### 1.1 Upstream breaking changes that touch our gate (primary sources: GitHub release notes v0.7.0..v0.8.2, and the 0.8.2 binary)

- 0.7.0 (from the original plan's reading of the v0.7.0 CHANGELOG): "cli: trim flags to inputs flate cannot read from
  Git (#1376)", "cli: supply Secrets and ConfigMaps flate cannot read (#1367)", "secrets: treat SOPS-encrypted values as
  unreadable (#1435)". Re-verified on 0.8.2: `flate test --help` lists `--supply stringArray  Read reference-only YAML
  objects` and `--allow-missing-kinds`, and NO `--allow-missing-secrets`.
- 0.8.0: BREAKING items are Go-API only ("move implementation packages under internal", "define the render SDK") - no CLI
  effect. Relevant fixes: "discovery: read a Flux object the way its parent renders it (#1547)", "values: decide
  unreadable Secret and ConfigMap data in one place (#1534)".
- 0.8.1 / 0.8.2: no BREAKING section; 0.8.2 adds "values: warn when a requested valuesFrom key is unreadable (#1756)".
- 0.7.1-0.7.3: perf + bug fixes only.

Measured 2026-12-05 on this Mac (release tarball `flate_0.8.2_darwin_arm64.tar.gz`, sha256 matched the published
`.sha256`, extracted to a scratch dir; repo pin untouched), against a `git archive HEAD kubernetes` + `git init` copy,
exact CI flags plus `--concurrency 8`:

| Run | Exit | Summary line | Non-pass objects |
|---|---|---|---|
| 0.6.5, CI command (baseline) | 1 | `369 passed · 1 failed` | `✗ HelmRelease ai/oc8` (= `EXPECTED_FAILURES`) |
| 0.8.2, CI command unchanged | 1 | none | `flate error: unknown flag: --allow-missing-secrets` |
| 0.8.2, flag dropped | 1 | `333 passed · 1 skipped · 1 failed` | `‒ HelmRelease ai/oc8` (skipped: "cannot render offline: unreadable inputs"), `✗ HelmRelease network/k8s-gateway` ("Delegated domain ('domain') is mandatory": SOPS `cluster-secrets` SECRET_DOMAIN now unreadable) |
| 0.8.2, flag dropped + `--supply` of ONE placeholder Secret `network/cluster-secrets` `SECRET_DOMAIN: example.invalid` | **0** | `334 passed · 1 skipped` | only `‒ HelmRelease ai/oc8` |
| same, negative control: homepage + grafana chart `version: 99.0.0` | 1 | `332 passed · 1 skipped · 2 blocked` | `⊘ HelmRelease default/homepage blocked by ... chart homepage 99.0.0 not found`, same for grafana. **No `failed` token, no `✗` object line.** |

The supply converged with one key (the original plan's 0.7.0 experiment needed six dummy Secrets; 0.8.x omits unreadable
`valuesFrom` keys with an `[OmittedValues]` warning instead of failing, and skips oc8). Object total 369 -> 334 is NOT lost
coverage: HelmRelease count is 129 on both sides; 0.6.5 double-listed ~35 Kustomizations as phantom `flux-system/<app>`
entries next to their real `<ns>/<app>` (fixed upstream by #1547). Glyphs: skipped `‒` U+2012, blocked `⊘` U+2298,
failed `✗` U+2717.

### 1.2 The trap: the naive migration is a silent-green gate (measured)

Replaying the CURRENT `Run flate test` script (extracted from the workflow) with a fake `flate` that prints the 0.8.2 logs:

| EXPECTED_FAILURES | Log | Step exit | Meaning |
|---|---|---|---|
| `HelmRelease ai/oc8` (unchanged) | clean 0.8.2 + supply | 1 | red on a clean tree (oc8 is now "skipped", not "failed") |
| `""` (the obvious fix) | clean 0.8.2 + supply | 0 | green |
| `""` (the obvious fix) | **two broken chart versions** | **0** | **GREEN ON REAL BREAKAGE**: the script ignores `$status`, counts only `N failed` and `✗` object lines, and 0.8.2 reports a missing chart as `N blocked` / `⊘` |

So the gate script must be rewritten to (a) fail on any `failed` OR `blocked` count, (b) fail on a non-zero flate exit
(usable now: a clean tree exits 0 under 0.8.2), and (c) allowlist SKIPS, not failures, with a count cross-check. The
replacement in step 2.4 was dry-run against all five measured logs (section 4, G1).

## 2. Pre-checks

Run from the repo root on the Mac. No cluster access needed.

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py mac-tooling-pins-2026-11 --require-premises` prints PASS for all four.
2. #503 still the flate group at 0.8.2 and still open: `gh pr view 503 --json state,title,files --jq '.state, .title, [.files[].path]'` prints `OPEN`, `feat(github-release): update flate group (minor)`, `[".github/workflows/flux-local.yaml",".mise.toml"]`. If Renovate retargeted it past 0.8.2, read the new release notes (`gh release view vX.Y.Z -R home-operations/flate`) for anything touching `test`, `--supply`, result vocabulary or exit codes before continuing; a BREAKING CLI item means re-plan.
3. Latest upstream: `gh release list -R home-operations/flate --limit 1` - expect `v0.8.2  Latest` (or the version #503 now targets).
4. Not the Talos day: `.venv/bin/python3 runbooks/maintenance-plan.py --open` - `talos-linux-1.14.6` is not in today's window.
5. Current hold reason: `.venv/bin/python3 runbooks/auto-update.py --json | python3 -c "import sys,json; print([h for h in json.load(sys.stdin)['held'] if h.get('number')==503])"` - record the gate (expected `parse`).
6. Scratch area, never inside the shared worktree: `W=$(mktemp -d)`; download + verify the binary: `cd $W && gh release download v0.8.2 -R home-operations/flate -p 'flate_0.8.2_darwin_arm64.tar.gz*' && shasum -a 256 flate_0.8.2_darwin_arm64.tar.gz` equals the hash in `flate_0.8.2_darwin_arm64.tar.gz.sha256`; `mkdir bin && tar -xzf flate_0.8.2_darwin_arm64.tar.gz -C bin && bin/flate --version` prints `flate version 0.8.2`.
7. Render tree: `mkdir $W/tree && git -C /Users/mu/code/cberg-home-nextgen archive HEAD kubernetes | tar -x -C $W/tree && cd $W/tree && git init -q && git add -A && git -c user.email=x@x -c user.name=x commit -qm snap` (0.7+ needs a git root).
8. Baseline with the old binary: `cd $W/tree && FLATE_BASE= ~/.local/share/mise/installs/github-home-operations-flate/0.6.5/flate test all --path kubernetes/flux/cluster --allow-missing-secrets --no-progress --kube-version 1.36.0 --concurrency 8 > $W/old.log 2>&1; echo rc=$?` -> `rc=1`, summary `N passed · 1 failed`, only `✗ HelmRelease ai/oc8`. (Use `--concurrency 8` locally; the default 56 produced spurious TLS-handshake timeouts on this Mac for both versions in November.)

## 3. Steps

Commit with `git commit --only <paths>` and check `git log -1 --format=%s` before every push (shared worktree). All edits
below go onto the Renovate branch of #503 in a SEPARATE git worktree so the shared checkout (other sessions' uncommitted
edits) is never touched. This is the existing PR branch, not a new feature branch.

### Phase 1: make the hold explicit (on main, before anything else)

1.1 Edit `runbooks/auto-update-policy.yaml`, add a rule next to the `aqua:fluxcd/flux2` rule:
```yaml
  - match: "*flate*"
    reason: "flate >=0.7.0 removed --allow-missing-secrets and 0.8.x reports a missing chart as 'blocked',
      not 'failed'; the Flate Render Gate script must be rewritten in the same merge (plan
      mac-tooling-pins-2026-11). Remove this rule in the commit that lands the rewrite."
```
1.2 Commit only that file on main, push. Re-run pre-check 5: the verdict for #503 must now be `gate: policy`. If it still
says `parse`, the glob does not match the group's depName: read the `matched` field auto-update.py reports for #503 and
fix the glob before continuing (a hold that matches nothing is the failure this phase exists to prevent).

### Phase 2: migrate the gate on the #503 branch

2.1 `git -C /Users/mu/code/cberg-home-nextgen fetch origin renovate/flate && git -C /Users/mu/code/cberg-home-nextgen worktree add $W/pr503 origin/renovate/flate -B renovate/flate` then `cd $W/pr503`. Renovate stops force-pushing a branch once a non-Renovate commit is on it; that is intended.
2.2 The `.mise.toml` pin is already `0.8.2` on this branch (`grep -c '^"github:home-operations/flate" = "0.8.2"' .mise.toml` prints `1`). If Renovate targets another version, pin and action ref follow THAT version. Equivalent sed if ever needed (dry-tested BSD sed on a scratch copy 2026-12-05): `sed -i '' -e 's|^"github:home-operations/flate" = "0\.6\.5"|"github:home-operations/flate" = "0.8.2"|' .mise.toml` gives `-"github:home-operations/flate" = "0.6.5"` / `+"github:home-operations/flate" = "0.8.2"`.
2.3 Action ref is already `@v0.8.2` on the branch; fix the stale comment (dry-tested): `sed -i '' -e 's|(@v0\.6\.5 -> 0\.6\.5)|(@v0.8.2 -> 0.8.2)|' .github/workflows/flux-local.yaml` gives `-      # (@v0.6.5 -> 0.6.5) -- keep it in lockstep with the` / `+      # (@v0.8.2 -> 0.8.2) -- keep it in lockstep with the`.
2.4 Create `.github/flate-supply.yaml` (placeholder only, never a real value; `.invalid` is an RFC 2606 reserved TLD):
```yaml
---
# Reference-only objects for `flate test --supply` (flate >=0.7.0 treats SOPS values as
# unreadable). PLACEHOLDERS ONLY - never put a real value here (public repo).
# network/k8s-gateway's chart hard-requires a domain from cluster-secrets SECRET_DOMAIN.
apiVersion: v1
kind: Secret
metadata:
  name: cluster-secrets
  namespace: network
stringData:
  SECRET_DOMAIN: example.invalid
```
2.5 In `.github/workflows/flux-local.yaml`, step `Run flate test`:
- `env`: replace the `EXPECTED_FAILURES` block with `EXPECTED_SKIPPED: |` / `  HelmRelease ai/oc8` and rewrite its comment: oc8 is now reported as SKIPPED ("cannot render offline: unreadable inputs"), and the allowlist is of skips; keep `FLATE_BASE: ""`.
- `run`: replace the body with exactly this (dry-run against the five logs in G1):
```bash
set -uo pipefail
set +e

flate test all \
  --path kubernetes/flux/cluster \
  --supply .github/flate-supply.yaml \
  --no-progress \
  --kube-version 1.36.0 2>&1 | tee flate-test.log
status=${PIPESTATUS[0]}

summary=$(grep -E '[0-9]+ passed' flate-test.log | tail -1)
if [ -z "${summary}" ]; then
  echo "::error::flate produced no result summary (exit ${status}); it failed before running any tests"
  exit 1
fi
if printf '%s\n' "${summary}" | grep -qE '[0-9]+ (failed|blocked)'; then
  echo "::error::flate reported failed/blocked objects: ${summary}"
  grep -E '^[[:space:]]*(✗|⊘)[[:space:]]' flate-test.log | sed 's/^/  /'
  exit 1
fi
if [ "${status}" != "0" ]; then
  echo "::error::flate exited ${status} with summary '${summary}' -- treat as a failure"
  exit 1
fi

expected=$(printf '%s\n' "${EXPECTED_SKIPPED}" \
  | sed 's/^[[:space:]]*//;s/[[:space:]]*$//' | sed '/^$/d' | sort -u)
actual=$(grep -E '^[[:space:]]*‒[[:space:]]' flate-test.log | awk '{print $2" "$3}' | sort -u)
want=$(printf '%s\n' "${summary}" | grep -oE '[0-9]+ skipped' | grep -oE '[0-9]+'); want=${want:-0}
got=$(printf '%s' "${actual}" | grep -c . )
if [ "${want}" != "${got}" ]; then
  echo "::error::flate reported ${want} skipped but this gate parsed ${got} -- fix the parser"
  exit 1
fi
if [ "${actual}" = "${expected}" ]; then
  echo "flate: skipped set matches the known-unrenderable allowlist:"
  printf '%s\n' "${expected}" | sed 's/^/  /'
  exit 0
fi
echo "::error::flate skipped set changed -- a release became unrenderable offline, or an allowlisted one now renders"
diff <(printf '%s\n' "${expected}") <(printf '%s\n' "${actual}") | sed 's/^/  /' || true
exit 1
```
  Keep the existing explanatory comments that still hold (errexit, no-summary guard rationale); delete the ones about `✗`-regex kinds and `N failed` cross-checks, which describe the old shape.
- `on.pull_request.paths`: add `.github/workflows/flux-local.yaml`, `.github/flate-supply.yaml` and `.mise.toml`, so a change to the gate itself runs the gate (today #503 ran NO gate: only `kubernetes/apps/**` and `kubernetes/flux/**` are listed).
2.6 Update `runbooks/tests/test-flate-gate-mitigations.py` to the new shape: the env assertion (`EXPECTED_FAILURES` -> `EXPECTED_SKIPPED`), and replace the 0.6.5-shaped fixtures with 0.8.2 shapes taken from the measured logs: OK = `  ‒  HelmRelease     ai/oc8  cannot render offline...` + `  ✓ 334 passed · 1 skipped   8.3s`, rc 0 -> pass; BLOCKED = `  ⊘  HelmRelease     default/homepage  blocked by ...` + `  ✗ 332 passed · 1 skipped · 2 blocked   7.0s`, rc 1 -> fail; FAILED = the k8s-gateway `✗` line + `333 passed · 1 skipped · 1 failed`, rc 1 -> fail; NEW SKIP (oc8 + another `‒` line, `2 skipped`), rc 0 -> fail; empty log rc 137 -> fail. Keep the lockstep check (section 5) and the straw tests; adapt the straw (a) regex to the new `if [ -z "${summary}" ]` guard. Then `.venv/bin/python3 runbooks/tests/test-flate-gate-mitigations.py` must pass every check.
2.7 README line 630 (dry-tested): `sed -i '' -e 's|flate 0\.6\.5 (Flux render gate)|flate 0.8.2 (Flux render gate)|' README.md` gives `-... flate 0.6.5 (Flux render gate), trivy 0.76.1` / `+... flate 0.8.2 (Flux render gate), trivy 0.76.1`.
2.8 Local gate run (G1) BEFORE pushing. Then commit in `$W/pr503` (`git add` the five paths explicitly; this worktree is private, but still no `-A`), `git log -1 --format=%s`, `git push origin HEAD:renovate/flate`.
2.9 Watch CI on #503: `gh pr checks 503 --watch=false --json name,state` (poll) until `Flate Render Gate` appears and is `SUCCESS` (G2).

### Phase 3: merge

3.1 On main: remove the phase-1 `*flate*` rule from `runbooks/auto-update-policy.yaml`; commit `--only` that file, push. (Order: remove the hold only after #503 is green, immediately before merging.)
3.2 `gh pr merge 503 --squash`, then in the shared checkout `git pull --ff-only` (only if the tree allows; otherwise leave the pull to the next session - nothing local depends on it) and `mise install` so the local pin resolves to 0.8.2.
3.3 `git worktree remove $W/pr503`.
3.4 Post-merge checks G3.

## 4. Verification

**G1 (local, before push; every gate can fail and the failure it guards against is stated)**
- CONTENTS ASSERTION: the new step script, run with the real 0.8.2 binary on the `$W/tree` copy (supply file copied in at `.github/flate-supply.yaml`), exits 0 and prints `flate: skipped set matches the known-unrenderable allowlist:` / `HelmRelease ai/oc8`; the summary shows `passed` > 300 (measured `334 passed · 1 skipped`, exit 0). A gate that renders nothing has no summary and exits 1 on the first guard.
- NEGATIVE CONTROL (must go RED): in a second copy of `$W/tree`, set `version: 99.0.0` on `kubernetes/apps/default/homepage/app/helmrelease.yaml` (BSD sed `s|version: 2\.1\.0|version: 99.0.0|`, check the live version first - the chart may have moved), commit, run the same script: must exit 1 with `::error::flate reported failed/blocked objects` and the `⊘ HelmRelease default/homepage blocked by ... not found` line (measured 2026-12-05: `332 passed · 1 skipped · 2 blocked`, step exit 1; the OLD script with an empty allowlist exits 0 on this same log - 1.2).
- Replay matrix (measured 2026-12-05 with a fake `flate` printing each log): clean+supply -> 0; two blocked -> 1; k8s-gateway failed -> 1; empty output rc 137 -> 1 (`no result summary`); `unknown flag` output -> 1; clean+supply with an EMPTY `EXPECTED_SKIPPED` -> 1 (`skipped set changed`). Re-run with the committed script; any 0 where 1 is listed is a blocker.
- `.venv/bin/python3 runbooks/tests/test-flate-gate-mitigations.py` passes, including the lockstep check (`action ref version == .mise.toml flate pin`) - a pin/ref mismatch prints `action=... mise=...` and fails.

**G2 (CI, on #503)**
- `gh pr checks 503 --json name,state` lists `Flate Render Gate` with state `SUCCESS`. If it is ABSENT, the `paths:` edit did not take (the PR touches no `kubernetes/**` path) and this gate is not satisfied - do not merge on "no failing checks".
- The job log shows the line `flate: skipped set matches the known-unrenderable allowlist:` and a summary with `passed` > 300 (an action that installed a different version would differ: the setup step log prints the installed version - must say 0.8.2).

**G3 (after merge)**
- `mise x -- flate --version` in the repo prints `flate version 0.8.2` (old 0.6.5 stays installed for rollback).
- The NEXT Renovate PR touching `kubernetes/**` shows `Flate Render Gate` `SUCCESS` (or a red whose log names a real object, not `no result summary`/`unknown flag`), and `.venv/bin/python3 runbooks/auto-update.py --json` shows no new held reason of the shape "check missing/stale" for open PRs.
- `grep -c 'flate' runbooks/auto-update-policy.yaml` no longer finds the temporary phase-1 rule (its `reason` names this plan).

No gate here reads Prometheus, so no kube-prometheus-stack interaction.

## 5. Rollback

- Before merge: nothing on main except the phase-1 hold (harmless; keep it). Abandon by `git worktree remove --force $W/pr503`; leave #503 open and held (the pushed migration commit on its branch changes nothing on main).
- After merge: `git revert <squash-sha>` on main (reverts pin, action ref, gate script, supply file, test and README together - they must stay in lockstep), push, `mise install`, confirm `mise x -- flate --version` prints `0.6.5`. Re-add the phase-1 hold rule in the same push so Renovate/auto-update cannot re-merge it. Confirm the next `kubernetes/**` PR's gate is back to the `N passed · 1 failed` / `✗ HelmRelease ai/oc8` shape.
- If the gate is red on every PR in the meantime the auto-update G4 lane is frozen (the F-00235e5c shape): revert first, debug second.
- Cluster: nothing to restore.

## 6. Interference notes

- `conflicts_with: talos-linux-1.14.6` (it lists this plan back; both edit `.mise.toml`; it owns a Sunday slot).
- While #503 carries the migration and before it merges, the gate on `main` is unchanged, so Renovate `kubernetes/**` PRs and nightly Step 0 auto-update are unaffected. Between the merge and G3 the G4 lane depends on the new gate: do not run this in the same hour as a window's Step 0 (03:30 nightly); prefer a daytime attended run.
- No other open plan touches the flate pin or `flux-local.yaml`. helm/helmfile are already merged (section 1); the helm 4 null-default note (cilium `hasKey`, local renders differ from helm-controller output) is history now, not a step here.
- Repo corrections carried back (not applied here): (1) `flux-local.yaml` `paths:` omits the gate's own files (fixed by step 2.5); (2) `README.md` line 630 still says `trivy 0.76.1` while `.mise.toml` moved to 0.77.0 (`ccf404702`) - doc drift for the doc-agent; (3) the flux2 CLI pin is now 2.10.1 ahead of the v2.9.6 distribution by operator approval (`999ed31fc`), while the `aqua:fluxcd/flux2` policy reason still says it "must never move AHEAD" - the rule text and the decision disagree.
