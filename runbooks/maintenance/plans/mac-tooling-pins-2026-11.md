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
    - runbooks/auto-update-policy.yaml                    # explicit temporary hold for the flate group (phase 1) + `version:` bump, removed (+ bump) at merge
    - README.md                                           # version line 630
  shared:
    - flate-render-gate               # CI check "Flate Render Gate" + auto-update G4 lane (every Renovate kubernetes PR)
    - mac-toolchain                   # the local .mise.toml flate pin (local reproduction only)
depends_on: []
conflicts_with:
  - talos-linux-1.14.6                # it lists this plan back; it edits .mise.toml (talosctl pin) and owns a Sunday slot - do not interleave
  - flux-oci-chart-sources            # vetted, sun-attended:2026-12-20: its kubernetes/** edits are validated by THIS gate; never migrate the gate the same day
  - helm-drift-detection              # vetted, sat-attended:2026-12-19: same reason (kubernetes/flux/cluster/ks.yaml runs through the gate)
  - app-template-5.4.0                # draft; lists this plan back; its PR #712 (80 kubernetes/** files) is validated by THIS gate - same reason
exclusive: false
autonomy_override: human-gated        # attended daytime repo/CI change (section 6); derived class without this is AUTO-NIGHT (measured 2026-12-12), and 90 min exceeds the nightly 70-min budget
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
    why: "The gate rewrite (step 2.5) replaces the EXPECTED_FAILURES allowlist (oc8 as a FAILURE) with EXPECTED_SKIPPED (oc8 as a SKIP, 0.8.2 vocabulary). If the oc8 entry is gone, the allowlist changed and 1.2 must be re-measured."
    run: "grep -c 'HelmRelease ai/oc8' .github/workflows/flux-local.yaml"
    expect_exact: "1"
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "sun-attended:2027-01-24"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED); 90m > sat budget 70; pre-check 9 STOPs while the open-webui chart repo serves an empty index; shares with grafana-14.9.0 (no shared surface, no conflict)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
generated: "2026-11-09"               # re-planned in place 2026-12-05 (needs_replan premise-fail: helm + helmfile already merged; flate retargeted 0.7.0 -> 0.8.2)
---

# mac-tooling-pins-2026-11

An attended repo/CI change, not a cluster maintenance window. Nothing in the cluster changes and no reboot.
It can run in any attended slot or as an attended on-demand NOW run (`autonomy_override: human-gated`: never the
unattended nightly). Scheduling constraints: not the same day as `talos-linux-1.14.6` (also edits `.mise.toml`),
`flux-oci-chart-sources` (2026-12-20), `helm-drift-detection` (2026-12-19) or `app-template-5.4.0`, whose
`kubernetes/**` changes this gate validates (section 6).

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
gate rewrite in the same merge. The auto-updater holds #503 at the `grouped` gate (title is a group, versionless):
`parse_pr('feat(github-release): update flate group (minor)', type/minor)` returns `dep='flate group', grouped=True,
versionless=True`, and `_classify` (runbooks/auto-update.py ~L1452) returns `gate: grouped` BEFORE the G2 policy check
(~L1476) - measured 2026-12-12. That hold is structural (every grouped PR is held; coverage.py also routes a 0.x
minor-line move to PLAN), so phase 1 is belt-and-braces: it names the reason in the policy file in case the group is
ever split into per-dep PRs that would otherwise reach G2 unblocked. It does NOT change #503's verdict.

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

**Re-measured 2026-12-12** (HEAD `a48de5e46`, same verified tarball fetched by plain HTTPS, the step-2.5 script verbatim
plus `--concurrency 8`): clean tree + supply -> exit 0, `333 passed · 1 skipped` (one fewer object than 12-05: tree
drift, not a regression); homepage ALONE at chart `99.0.0` -> exit 1, `332 passed · 1 skipped · 1 blocked` with
`⊘ HelmRelease default/homepage blocked by ... chart homepage 99.0.0 not found`. **Re-measured 2026-12-14** (HEAD
`c1fbc191d`, same tarball, sha256 re-checked, G1's exact command): clean `339 passed · 1 skipped` exit 0; homepage at
`99.0.0` `338 passed · 1 skipped · 1 blocked` exit 1. These are the numbers G1 quotes.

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
replacement in step 2.5 was dry-run against all five measured logs (section 4, G1), and re-run 2026-12-14 against the
step-2.6 fixture set (every row reproduced).

## 2. Pre-checks

Run from the repo root on the Mac. No cluster access needed.

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py mac-tooling-pins-2026-11 --require-premises` prints PASS for all four.
2. #503 still the flate group at 0.8.2 and still open: `gh pr view 503 --json state,title,files --jq '.state, .title, [.files[].path]'` prints `OPEN`, `feat(github-release): update flate group (minor)`, `[".github/workflows/flux-local.yaml",".mise.toml"]`. If Renovate retargeted it past 0.8.2, read the new release notes (`gh release view vX.Y.Z -R home-operations/flate`) for anything touching `test`, `--supply`, result vocabulary or exit codes before continuing; a BREAKING CLI item means re-plan.
3. Latest upstream: `gh release list -R home-operations/flate --limit 1` - expect `v0.8.2  Latest` (or the version #503 now targets).
4. Not the Talos day: `.venv/bin/python3 runbooks/maintenance-plan.py --open --coverage-json <window snapshot>/coverage.json --skip-coverage` (the window's own snapshot; never the bare form, which runs coverage.py on the shared GitHub token) - `talos-linux-1.14.6` is not in today's window. Measured 2026-12-14 against the 09:03 shared snapshot: exit 0, lists `mac-tooling-pins-2026-11 draft 90min` and `talos-linux-1.14.6 blocked 180min`.
5. Current hold reason, from the window's SINGLE `auto-update.py --json` snapshot (Step 0 takes one; do NOT run auto-update.py again for this plan - it does many `gh` reads on the shared token): `python3 -c "import json; print([(h['number'],h['gate']) for h in json.load(open('<window snapshot>/auto-update.json'))['held'] if h.get('number')==503])"` - expect `[(503, 'grouped')]` (read 2026-12-14 from the 09:03 shared snapshot: `gate: grouped`, `dep: flate group`, lane `PLAN`). Any other gate (e.g. `parse`, `versionless`, `policy`) means Renovate changed the PR's title/labels or auto-update.py changed: re-read §1 before continuing. `[]` = #503 is not in `held` (merged, closed, or classified safe): STOP and re-read §1.
6. Scratch area, never inside the shared worktree: `W=$(mktemp -d)`; download + verify the binary: `cd $W && gh release download v0.8.2 -R home-operations/flate -p 'flate_0.8.2_darwin_arm64.tar.gz*' && shasum -a 256 flate_0.8.2_darwin_arm64.tar.gz` equals the hash in `flate_0.8.2_darwin_arm64.tar.gz.sha256` (if the shared `gh` token is rate-limited, `gh release download` prints a misleading `release not found` - measured 2026-12-12; fetch the same two assets without the API: `for f in flate_0.8.2_darwin_arm64.tar.gz flate_0.8.2_darwin_arm64.tar.gz.sha256; do curl -fsSL -o $f https://github.com/home-operations/flate/releases/download/v0.8.2/$f; done`, then the same shasum compare); `mkdir bin && tar -xzf flate_0.8.2_darwin_arm64.tar.gz -C bin && bin/flate --version` prints `flate version 0.8.2`.
7. Render tree: `mkdir $W/tree && git -C /Users/mu/code/cberg-home-nextgen archive HEAD kubernetes | tar -x -C $W/tree && cd $W/tree && git init -q && git add -A && git -c user.email=x@x -c user.name=x commit -qm snap` (0.7+ needs a git root).
8. Baseline with the old binary, COLD cache: `mkdir $W/cache065 && cd $W/tree && FLATE_BASE= ~/.local/share/mise/installs/github-home-operations-flate/0.6.5/flate test all --path kubernetes/flux/cluster --allow-missing-secrets --no-progress --kube-version 1.36.0 --concurrency 8 --cache-dir $W/cache065 > $W/old.log 2>&1; echo rc=$?` -> `rc=1`, summary `N passed · 1 failed`, only `✗ HelmRelease ai/oc8`. (Use `--concurrency 8` locally; the default 56 produced spurious TLS-handshake timeouts on this Mac for both versions in November. `--cache-dir` exists on 0.6.5: `flate test all --help` lists `--cache-dir string ... Defaults to ... ~/Library/Caches/flate (macOS) [env: FLATE_CACHE_DIR]`.)
   **Why `--cache-dir` (an empty dir):** without it the run reads the operator's warm `~/Library/Caches/flate` (245M on 2026-12-14) and serves charts from it, so it does NOT see an upstream chart-repo outage that a cold CI runner hits. Measured 2026-12-14 at `c1fbc191d` while helm.openwebui.com served 0-byte files (curl 08:39Z: `index.yaml` and `open-webui-18.5.0.tgz` both HTTP 200, 0 bytes): this exact command WITHOUT `--cache-dir` -> `rc=1`, `377 passed · 1 failed` (oc8 only - the outage is invisible); WITH `--cache-dir <fresh empty dir>` -> `rc=1`, `376 passed · 2 failed`, `✗ HelmRelease ai/open-webui ... parse https://helm.openwebui.com/index.yaml: ... empty index.yaml file` (reviewer reading 08:36Z, re-measured 08:39Z; cold run 12 s). A cold cache costs ~6 s here.
9. **UPSTREAM-OUTAGE GATE - STOP and defer the run if ANY of the three reads below prints `STOP`.** G1's contents assertion and G2 render every chart from its upstream repo; a third-party chart-repo outage turns both red (0.8.2 reports it as `⊘ ... blocked`), and a red caused by an outage would be blamed on the migration. Neither gate can pass during one, so do not start phase 2; record the three printed lines in the execution record either way. **What actually catches an outage is (a) on the COLD-cache step-8 log, plus G1's untouched-object STOP bullet below.** (b) and (c) read the in-cluster source-controller, which keeps serving its last good artifact: they cannot see a chart-file-only outage and lose sight of an index outage once the condition recovers or the event ages out. Measured 2026-12-14 08:40Z, mid-outage (upstream `index.yaml` and `.tgz` both 0 bytes at 08:39Z): (b) printed `REPOS OK` (`flux-system/open-webui` Ready=True `Succeeded` since 08:20:14Z) and (c) printed `STOP` only because the last event (08:13:49Z) was still inside its 60-min window - it reads `INDEX OK` from 09:14Z with upstream unchanged. Keep (b)/(c) as cheap extra signals, never as the deciding read.
   - (a) Baseline offenders (reads the step-8 log): `python3 -c "import re,sys; t=open(sys.argv[1],encoding='utf-8').read(); s=re.findall(r'\d+ passed[^\n]*',t); o=[' '.join(l.split()[1:3]) for l in t.splitlines() if re.match(r'\s*✗\s+[A-Za-z]',l)]; o=[i for i in o if i not in ('HelmRelease ai/oc8',)]; print('STOP: '+('; '.join(o) or 'no summary line') if (o or not s) else 'BASELINE OK: '+s[-1].strip()+' (only HelmRelease ai/oc8 failed)')" $W/old.log` - must print `BASELINE OK: ...`. This read is only as good as the step-8 log: it MUST come from the cold-cache (`--cache-dir $W/cache065`) command. Demonstration that it can fail, 2026-12-14 at `c1fbc191d` during the open-webui outage, same tree, same minute: the warm-cache log (step-8 command without `--cache-dir`, `377 passed · 1 failed`) -> `BASELINE OK: 377 passed · 1 failed ... (only HelmRelease ai/oc8 failed)` (outage MISSED); the cold-cache log (`376 passed · 2 failed`) -> `STOP: HelmRelease ai/open-webui` (reviewer 08:36Z, re-measured 08:39Z with this exact one-liner). An empty log -> `STOP: no summary line`.
   - (b) HelmRepository readiness (read-only): `kubectl get helmrepository -A -o json | python3 -c "import sys,json; b=[i['metadata']['namespace']+'/'+i['metadata']['name']+' '+c.get('reason','')+' since '+c.get('lastTransitionTime','') for i in json.load(sys.stdin)['items'] for c in (i.get('status') or {}).get('conditions',[]) if c['type']=='Ready' and c['status'] not in ('True',)]; print('STOP: '+'; '.join(b) if b else 'REPOS OK: every HelmRepository with a Ready condition is True')"` - must print `REPOS OK: ...`. OCI-type repos carry no Ready condition and are not counted (9 of 37 on 2026-12-14). On 2026-12-14 `flux-system/open-webui` was Ready=False `IndexationFailed` from 08:07Z (helm.openwebui.com served a 0-byte `index.yaml`); the same JSON with that condition restored prints `STOP: flux-system/open-webui IndexationFailed since 2026-12-14T08:07:00Z`. Blind spot: a chart-tarball-only outage (index served, `.tgz` 0 bytes) never flips Ready, and an index outage reads OK once the source-controller's next fetch succeeds or it keeps its cached artifact - measured 08:40Z `REPOS OK` while upstream served 0 bytes (header note above).
   - (c) Flapping index (Ready alone is not enough: open-webui was back to Ready=True at 08:20Z while its last `IndexationFailed` event was at 08:13Z, count 25): `kubectl get events -n flux-system --field-selector reason=IndexationFailed -o json | python3 -c "import sys,json,datetime as d; n=d.datetime.now(d.timezone.utc); b=[e['involvedObject']['name']+' x'+str(e.get('count',1))+' last '+str(e.get('lastTimestamp') or e.get('eventTime')) for e in json.load(sys.stdin)['items'] if (n-d.datetime.fromisoformat(str(e.get('lastTimestamp') or e.get('eventTime')).replace('Z','+00:00'))).total_seconds()<3600]; print('STOP: '+'; '.join(b) if b else 'INDEX OK: no IndexationFailed event in the last 60 min')"` - must print `INDEX OK: ...`. Measured 2026-12-14 ~08:35Z: `STOP: open-webui x25 last 2026-12-14T08:13:49Z`; the same events with `lastTimestamp` moved to 05:00Z print `INDEX OK`. Blind spot: no event at all for a tarball-only outage, and a 60-min look-back - re-read 08:40Z it still printed `STOP: open-webui x25 last 2026-12-14T08:13:49Z`, but from 09:14Z it prints `INDEX OK` while upstream may still be broken.
   - The same gate applies again if G1's contents assertion or G2 goes red with a `⊘`/`✗` line naming an object the migration did not touch (`parse https://.../index.yaml`, `not found in https://...` for an unchanged chart version): STOP, re-run step 8 into a NEW empty `--cache-dir` and then (a)-(c), and do NOT treat it as a migration defect or edit the gate to pass it.

## 3. Steps

Commit with `git commit --only <paths>` and check `git log -1 --format=%s` before every push (shared worktree). All edits
below go onto the Renovate branch of #503 in a SEPARATE git worktree so the shared checkout (other sessions' uncommitted
edits) is never touched. This is the existing PR branch, not a new feature branch.

### Phase 1: make the hold explicit (on main, before anything else; belt-and-braces, #503 stays held at `grouped` regardless)

1.1 Edit `runbooks/auto-update-policy.yaml`, add a rule directly after the `aqua:fluxcd/flux2` rule (i.e. before
`*gha-runner-scale-set*`; no earlier rule matches `flate group`, checked 2026-12-12, so first-match-wins reaches it):
```yaml
  - match: "*flate*"
    reason: "flate >=0.7.0 removed --allow-missing-secrets and 0.8.x reports a missing chart as 'blocked',
      not 'failed'; the Flate Render Gate script must be rewritten in the same merge (plan
      mac-tooling-pins-2026-11). Remove this rule in the commit that lands the rewrite."
```
   In the same edit bump the file's `version:` (header: "Bump `version` on every change"; it read `"2026.12.12"` on
   2026-12-12) to the execution date (dry-tested BSD sed on a scratch copy 2026-12-12, example date):
   `sed -i '' -e 's|^version: "[0-9.]*"|version: "2026.12.13"|' runbooks/auto-update-policy.yaml` gives
   `-version: "2026.12.12"` / `+version: "2026.12.13"`. If it already carries today's date, leave it (precedent `b77333bf0`).
1.2 Direct policy probe (can fail; this, not the #503 verdict, proves the rule matches):
   `.venv/bin/python3 -c "import importlib.util as u; s=u.spec_from_file_location('au','runbooks/auto-update.py'); m=u.module_from_spec(s); s.loader.exec_module(m); print(m.policy_block(m.load_policy(),'flate group','minor'))"`
   - Before the edit it prints `None` (measured 2026-12-12 against the live policy).
   - After the edit it MUST print the new reason (starts `flate >=0.7.0 removed --allow-missing-secrets` and names
     `mac-tooling-pins-2026-11`). Measured 2026-12-12 with the exact rule text above inserted into a scratch copy of the
     policy: prints the full reason. `None` = the glob matches nothing or an earlier rule decisively allows `flate group`:
     fix before continuing (a hold that matches nothing is the failure this phase exists to prevent).
   - `policy unavailable — deny-all fail-safe` (after a `!! policy file unparseable` log line; `load_policy` catches the
     YAML error) = the multi-line `reason` broke the file and auto-update.py now denies EVERYTHING: fix or revert the
     edit before committing. This output is NOT a pass even though it is non-`None`.
   Record `grep -c 'mac-tooling-pins-2026-11' runbooks/auto-update-policy.yaml` - must read `1` now (it reads `0`
   before the edit; measured 2026-12-14: live policy `0`, scratch copy with the rule inserted `1`). This is the
   positive reading of the absence check G3 later requires to read `0`.
   Then commit only that file on main (`git commit --only runbooks/auto-update-policy.yaml`), check `git log -1 --format=%s`, push.
   #503 must STILL be held at `grouped`. Do NOT re-run auto-update.py for this (shared GitHub token; the pre-check-5
   snapshot predates the edit, so re-reading it proves nothing about the edit either). Instead run the gh-free parse
   that decides that gate (`_classify` returns `gate: grouped` on `parsed.get("grouped")` at ~L1475, before any
   G2/policy check):
   `.venv/bin/python3 -c "import importlib.util as u; s=u.spec_from_file_location('au','runbooks/auto-update.py'); m=u.module_from_spec(s); s.loader.exec_module(m); p=m.parse_pr({'number':503,'title':'feat(github-release): update flate group (minor)','labels':[{'name':'type/minor'}]}); print('grouped=%s dep=%s' % (p.get('grouped'), p.get('dep')))"`
   must print `grouped=True dep=flate group` (measured 2026-12-14; the per-dep title `feat(github-release): update
   flate to v0.8.2` prints `grouped=False dep=flate`, which is the case phase 1 exists for - with the rule in a scratch
   policy copy `_classify` gives it `gate: policy`). If #503's live title differs from the one in pre-check 2, use the
   live title; `grouped=False` means re-reading §1.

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
if printf '%s\n' "${summary}" | grep -qE '[0-9]+ (failed|blocked|canceled)'; then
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
  `canceled` in the summary regex is hardening: 0.8.2's notes add "oci: report canceled input work as canceled (#1745)"
  (`gh release view v0.8.2 -R home-operations/flate`, read 2026-12-14). Whether that ever surfaces as an `N canceled`
  summary token is not established (no such token seen in any measured log), so the regex names it, and the
  `status != 0` branch stays the backstop for any other non-pass category. Measured 2026-12-14 with a fake `flate`
  replaying `OC8` + `  ✗ 332 passed · 1 skipped · 1 canceled` at exit 0: the script WITHOUT `canceled` -> rc 0
  `matches the known-unrenderable allowlist` (silent green); WITH it -> rc 1 `failed/blocked`. At exit 1 both versions
  exit 1. The six step-2.6 fixtures give identical results on both versions (re-run the same session). The error text
  stays `failed/blocked` so the fixtures and the G1 negative-control string are unchanged.
- `on.pull_request.paths`: add `.github/workflows/flux-local.yaml`, `.github/flate-supply.yaml` and `.mise.toml`, so a change to the gate itself runs the gate (today #503 ran NO gate: only `kubernetes/apps/**` and `kubernetes/flux/**` are listed).
2.6 Update `runbooks/tests/test-flate-gate-mitigations.py` (in `$W/pr503`) to the new shape. Exactly these changes; everything
   else (sections 1/2, the lockstep check in section 5, straws (b)-(d)) stays as is:
   - **Env assertion** (~L159): check name `... pins its allowlist in env (EXPECTED_SKIPPED) ...`, condition
     `"EXPECTED_SKIPPED" in step_env and step_env.get("FLATE_BASE") == ""`.
   - **`run_step`** (~L165-178): rename the override parameter `expected_failures` -> `expected_skipped` and its env
     injection to `**({"EXPECTED_SKIPPED": expected_skipped} if expected_skipped is not None else {})`. Why (measured
     2026-12-14): `step_env` now carries `EXPECTED_SKIPPED='HelmRelease ai/oc8'`, so an `EXPECTED_FAILURES=""` override
     leaves the allowlist non-empty and the straw-(a) run with the guard stripped reads rc 1 `skipped set changed`
     instead of exposing the guard.
   - **Section 4 fixtures** (~L187-199): delete all four 0.6.5-shaped fixtures, including "a failing kind the regex does
     not list" (`not in the regex`) and "oc8 + plex failed" (`failure set changed`): the kind regex and that message no
     longer exist in the new script. Replace with these (`OC8` = `  ‒  HelmRelease     ai/oc8  cannot render offline: unreadable inputs ...\n`,
     the line shape measured 2026-12-14):
     | Fixture | Log | fake_rc | Expect |
     |---|---|---|---|
     | OK | `OC8` + `  ✓ 333 passed · 1 skipped   9.0s` | 0 | rc 0 and `matches the known-unrenderable allowlist` |
     | BLOCKED | `OC8` + `  ⊘  HelmRelease     default/homepage  blocked by default/homepage: chart homepage 99.0.0 not found in https://jameswynn.github.io/helm-charts` + `  ✗ 332 passed · 1 skipped · 1 blocked   8.9s` | 1 | rc 1 and `failed/blocked` |
     | FAILED | `OC8` + `  ✗  HelmRelease     network/k8s-gateway  helm template ...: Delegated domain ('domain') is mandatory` + `  ✗ 333 passed · 1 skipped · 1 failed   9.1s` | 1 | rc 1 and `failed/blocked` |
     | NEW-SKIP | `OC8` + `  ‒  HelmRelease     media/plex  cannot render offline: unreadable inputs` + `  ✓ 332 passed · 2 skipped   9.0s` | 0 | rc 1 and `skipped set changed` |
     | PARSER cross-check | `OC8` only + `  ✓ 334 passed · 2 skipped   9.0s` | 0 | rc 1 and `fix the parser` |
     | EMPTY (killed) | `""` | 137 | rc 1 and `no result summary` |
     | CANCELED | `OC8` + `  ✗ 332 passed · 1 skipped · 1 canceled   9.0s` | 0 | rc 1 and `failed/blocked` (guards the `canceled` regex term; measured rc 0 without it) |
   - **STRAW (a)** (~L208-220): the guard regex becomes
     `re.compile(r'\n\s*if \[ -z "\$\{summary\}" \]; then.*?\n\s*fi\n', re.S)` (it removes exactly the 4-line guard;
     `stripped != script` must stay a check). The control and the straw switch from `fake_rc=137` to `fake_rc=0`:
     control `run_step("", fake_rc=0, expected_skipped="")` -> rc 1 and `no result summary`; straw
     `run_step("", fake_rc=0, script_text=stripped, expected_skipped="")` -> rc 0. Why: in the new script a non-zero
     exit is caught by the `status != 0` branch, so with rc 137 the stripped script still exits 1
     (`::error::flate exited 137 with summary ''`) and the straw fails for the wrong reason; empty output with exit 0 (a
     flate that ran nothing yet reported success) is the only shape where the guard alone fails the step. Rewrite the
     straw's comment to say so. (A `flate test <typo>` is NOT that shape: measured with 0.8.2 it prints
     `flate error: unknown command ...` and exits 1, which the guard and the status branch both catch.)
   Measured 2026-12-14 with a harness that is `run_step` with these changes, against the step-2.5 script: OK 0;
   BLOCKED 1; FAILED 1; NEW-SKIP 1; PARSER 1 (`reported 2 skipped but this gate parsed 1 -- fix the parser`); EMPTY
   rc137 1 (`no result summary (exit 137)`); CANCELED 1 (re-measured with the `canceled` regex, see 2.5); STRAW control 1 (`no result summary (exit 0)`); STRAW 0; plus
   `unknown flag` output 1 and OK-log-with-EMPTY-allowlist 1. Then, from `$W/pr503`:
   `/Users/mu/code/cberg-home-nextgen/.venv/bin/python3 runbooks/tests/test-flate-gate-mitigations.py` (the test
   resolves the workflow and `.mise.toml` from its own path, so this reads the worktree's files) must end
   `all checks passed`; any `FAIL` line is a blocker.
2.7 README line 630 (dry-tested): `sed -i '' -e 's|flate 0\.6\.5 (Flux render gate)|flate 0.8.2 (Flux render gate)|' README.md` gives `-... flate 0.6.5 (Flux render gate), trivy 0.76.1` / `+... flate 0.8.2 (Flux render gate), trivy 0.76.1`.
2.8 Local gate run (G1) BEFORE pushing. Then commit in `$W/pr503` (`git add` the five paths explicitly; this worktree is private, but still no `-A`), `git log -1 --format=%s`, `git push origin HEAD:renovate/flate`.
2.9 Watch CI on #503: `gh pr checks 503 --watch=false --json name,state` (poll) until `Flate Render Gate` appears and is `SUCCESS` (G2).

### Phase 3: merge

3.1 On main: remove the phase-1 `*flate*` rule from `runbooks/auto-update-policy.yaml` and bump `version:` to the
execution date with the step-1.1 sed (leave it if it already carries today's date); run the step-1.2 probe: it must
print `None` again (non-`None` = the rule, or a fail-safe deny-all, is still there). Commit `--only` that file, check
`git log -1 --format=%s`, push. (Order: remove the hold only after #503 is green, immediately before merging.)
3.2 `gh pr merge 503 --squash`, then in the shared checkout `git pull --ff-only` (only if the tree allows; otherwise leave the pull to the next session - nothing local depends on it) and `mise install` so the local pin resolves to 0.8.2.
3.3 `git worktree remove $W/pr503`.
3.4 Post-merge checks G3.

## 4. Verification

**G1 (local, before push; every gate can fail and the failure it guards against is stated)**
Precondition: pre-check 9 printed `BASELINE OK`, `REPOS OK` and `INDEX OK` (otherwise the run is deferred, not debugged).
- SETUP (exact; the step is taken from the EDITED workflow file in `$W/pr503` - the bytes that will be committed - not retyped):
  `/Users/mu/code/cberg-home-nextgen/.venv/bin/python3 -c "import yaml;w=yaml.safe_load(open('$W/pr503/.github/workflows/flux-local.yaml'));print([s for s in w['jobs']['flate']['steps'] if s.get('name')=='Run flate test'][0]['run'])" > $W/gate.sh`
  then `mkdir -p $W/tree/.github && cp $W/pr503/.github/flate-supply.yaml $W/tree/.github/` (pre-check 6 put the
  verified 0.8.2 binary at `$W/bin/flate`). The extraction was dry-run 2026-12-14 against main's workflow (exit 0,
  60-line current script); an `IndexError`/empty `gate.sh` means the step was renamed - fix before continuing.
- CONTENTS ASSERTION: from `$W/tree` run
  `mkdir $W/cache082 && FLATE_CACHE_DIR=$W/cache082 PATH=$W/bin:$PATH FLATE_BASE= FLATE_CONCURRENCY=8 EXPECTED_SKIPPED='HelmRelease ai/oc8' /bin/bash $W/gate.sh; echo rc=$?`
  (`FLATE_CACHE_DIR` = a fresh empty dir, documented env of 0.8.2's `--cache-dir`, so the local run fetches like a cold
  CI runner instead of reading `~/Library/Caches/flate`. Consistency, not correctness: 0.8.2 caught today's outage
  either way - reviewer reading: digest mismatch; re-measured ~08:40Z: warm and cold both
  `338 passed · 1 skipped · 1 blocked`, rc 1, `⊘ HelmRelease ai/open-webui ... empty index.yaml file`; the cold dir
  filled to 188M, proving the env is honoured.)
  -> `rc=0`, and the output contains `flate: skipped set matches the known-unrenderable allowlist:` / `HelmRelease ai/oc8`
  with a summary showing `passed` > 300. The verbatim step passes no `--concurrency`; `FLATE_CONCURRENCY` is the
  documented env for it (`flate test --help`: `--concurrency int ... [env: FLATE_CONCURRENCY] (default 56)`) and avoids
  the local TLS-handshake timeouts noted in pre-check 8. Measured 2026-12-14 at `c1fbc191d` with the step-2.5 script
  and exactly this command: `339 passed · 1 skipped`, `rc=0`. A gate that renders nothing has no summary and exits 1
  on the first guard; during the 2026-12-14 open-webui outage the same script read `338 passed · 1 skipped · 1 blocked`
  (`⊘ HelmRelease ai/open-webui ... empty index.yaml file`), exit 1 - that is the pre-check-9 STOP case, not a defect.
- NEGATIVE CONTROL (must go RED): `cp -R $W/tree $W/tree2` (carries `.github/flate-supply.yaml`), in `$W/tree2` set
  `version: 99.0.0` on `kubernetes/apps/default/homepage/app/helmrelease.yaml` (BSD sed `sed -i '' -e 's|version: 2\.1\.0|version: 99.0.0|'`;
  check the live version first - it read `2.1.0` on 2026-12-14 - and confirm `git diff --stat` shows 1 line changed),
  `git -c user.email=x@x -c user.name=x commit -qam neg`, then from `$W/tree2` the SAME command as the contents
  assertion minus the `mkdir` (`FLATE_CACHE_DIR=$W/cache082 PATH=$W/bin:$PATH FLATE_BASE= FLATE_CONCURRENCY=8 EXPECTED_SKIPPED='HelmRelease ai/oc8' /bin/bash $W/gate.sh; echo rc=$?`;
  the dir now holds only what this run fetched): must print `rc=1`, `::error::flate reported failed/blocked objects` and the
  `⊘ HelmRelease default/homepage blocked by ... chart homepage 99.0.0 not found` line. Measured 2026-12-14 exactly so:
  `338 passed · 1 skipped · 1 blocked`, exit 1 (the OLD script with an empty allowlist exits 0 on such a log - 1.2);
  re-measured ~08:40Z with `FLATE_CACHE_DIR=$W/cache082` during the outage: rc 1, `337 passed · 1 skipped · 2 blocked`
  (homepage + open-webui).
- Replay matrix: the step-2.6 fixture table, run by the test below against the committed script (measured 2026-12-14
  with an equivalent harness; numbers in step 2.6). Any 0 where 1 is listed is a blocker.
- `cd $W/pr503 && /Users/mu/code/cberg-home-nextgen/.venv/bin/python3 runbooks/tests/test-flate-gate-mitigations.py`
  ends `all checks passed`, including the lockstep check (`action ref version == .mise.toml flate pin`) - a pin/ref
  mismatch prints `action=... mise=...` and fails.

**G2 (CI, on #503)**
- `gh pr checks 503 --json name,state` lists `Flate Render Gate` with state `SUCCESS`. If it is ABSENT, the `paths:` edit did not take (the PR touches no `kubernetes/**` path) and this gate is not satisfied - do not merge on "no failing checks".
- The job log shows the line `flate: skipped set matches the known-unrenderable allowlist:` and a summary with `passed` > 300 (an action that installed a different version would differ: the setup step log prints the installed version - must say 0.8.2).
- If it is RED with a `⊘`/`✗` object the migration did not touch (an upstream `index.yaml`/chart fetch error): that is
  the pre-check-9 outage case. Re-run pre-check 8 (fresh `--cache-dir`) and 9 (a)-(c); on any `STOP` (or a G2 log naming the same untouched object even when (a)-(c) read OK: (b)/(c) are blind to a tarball-only outage), leave #503 unmerged, keep the phase-1 hold, and
  defer (`gh run rerun` the job once the repo is back). Never edit the allowlist or the gate to get past an outage.

**G3 (after merge)**
- `mise x -- flate --version` in the repo prints `flate version 0.8.2` (old 0.6.5 stays installed for rollback).
- The NEXT Renovate PR touching `kubernetes/**` shows `Flate Render Gate` `SUCCESS` (or a red whose log names a real object, not `no result summary`/`unknown flag`). This positive reading is the G4-lane check; do not run auto-update.py for it (shared token) - the next window's Step 0 snapshot will show the same PR.
- `grep -c 'mac-tooling-pins-2026-11' runbooks/auto-update-policy.yaml` prints `0` (the temporary phase-1 rule's `reason` names this plan; `1` = still there - step 1.2 recorded `1` after phase 1, which shows this grep can read non-zero), and the step-1.2 probe prints `None`.

No gate here reads Prometheus, so no kube-prometheus-stack interaction.

## 5. Rollback

- Before merge: nothing on main except the phase-1 hold (harmless; keep it). Abandon by `git worktree remove --force $W/pr503`; leave #503 open and held (the pushed migration commit on its branch changes nothing on main).
- After merge: `git revert <squash-sha>` on main (reverts pin, action ref, gate script, supply file, test and README together - they must stay in lockstep), push, `mise install`, confirm `mise x -- flate --version` prints `0.6.5`. Re-add the phase-1 hold rule (with a `version:` bump) in the same push and confirm the step-1.2 probe prints its reason, so a future per-dep flate PR cannot auto-merge (a re-opened group PR is held at `grouped` anyway). Confirm the next `kubernetes/**` PR's gate is back to the `N passed · 1 failed` / `✗ HelmRelease ai/oc8` shape.
- If the gate is red on every PR in the meantime the auto-update G4 lane is frozen (the F-00235e5c shape): revert first, debug second.
- Cluster: nothing to restore.

## 6. Interference notes

- `conflicts_with: talos-linux-1.14.6` (it lists this plan back; both edit `.mise.toml`; currently `status: blocked`, `window: null`).
- `conflicts_with: flux-oci-chart-sources` (vetted, `sun-attended:2026-12-20`) and `helm-drift-detection` (vetted,
  `sat-attended:2026-12-19`): both land `kubernetes/**` changes whose CI validation IS this gate. Migrating the gate the
  same day would make a red gate on their commits unattributable (their change vs. the new gate script) and could block
  or silently pass their render check. Do not run this plan on 2026-12-19 or 2026-12-20, nor while either is mid-flight.
- `conflicts_with: app-template-5.4.0` (`status: draft`, `window: null`, PR #712): same reason - #712 edits 80
  `kubernetes/**` files and its CI rollup includes `Flate Render Gate` (its plan, section 2). It already lists this plan
  back, and `window-scheduler.py` honours a pair from either side (~L321-331), so this entry only makes the
  declaration symmetric. Do not run both the same day. (Its own comment on the pair, "moves the local helm the
  section 2 render gate uses", is stale since helm left this plan; the gate is the real reason.)
- Side effect of step 2.5's `paths:` edit (intended, stated here): adding `.mise.toml` means every Renovate mise-pin PR
  (talosctl, kubectl, trivy, helm, yq, ...) runs `Flate Render Gate` and both `Flux Local Diff` matrix jobs
  (`helmrelease`, `kustomization`) on its next push. Today's 09:03 snapshot (`open-prs.json`) has 8 open such PRs
  (#736 yq, #734 + #688 helmfile, #719 flux2, #687 helm, #657 task, #656 age, #247 talos). G4 holds on ANY non-green
  rollup entry (`runbooks/auto-update.py` ~L1329-1338), so during an upstream chart-repo outage those pin PRs are held
  in G4 too, not only `kubernetes/**` PRs - expect them on the held list while the outage lasts, and do not read that
  as a pin-specific defect. Extra CI per pin PR: three jobs.
- `autonomy_override: human-gated`: without it the derived class is AUTO-NIGHT (measured 2026-12-12 with
  `maintenance-plan.py` `execution_class`); with it HUMAN-GATED. The 90-min estimate also exceeds the nightly 70-min budget.
- While #503 carries the migration and before it merges, the gate on `main` is unchanged, so Renovate `kubernetes/**` PRs and nightly Step 0 auto-update are unaffected. Between the merge and G3 the G4 lane depends on the new gate: do not run this in the same hour as a window's Step 0 (03:30 nightly); prefer a daytime attended run.
- No other open plan edits the flate pin or `flux-local.yaml`. helm/helmfile are already merged (section 1); the helm 4 null-default note (cilium `hasKey`, local renders differ from helm-controller output) is history now, not a step here.
- Repo corrections carried back (not applied here): (1) `flux-local.yaml` `paths:` omits the gate's own files (fixed by step 2.5); (2) `README.md` line 630 still says `trivy 0.76.1` while `.mise.toml` moved to 0.77.0 (`ccf404702`) - doc drift for the doc-agent; (3) the flux2 CLI pin is now 2.10.1 ahead of the v2.9.6 distribution by operator approval (`999ed31fc`), while the `aqua:fluxcd/flux2` policy reason still says it "must never move AHEAD" - the rule text and the decision disagree; (4) `app-template-5.4.0`'s conflicts_with comment for this plan still cites the local helm move (stale; the shared surface is the render gate).
