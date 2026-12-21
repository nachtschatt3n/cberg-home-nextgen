---
plan_id: absenty-drop-npm-runtime
component: absenty
pr: null                              # self-owned image; no upstream PR
kind: image
current: "node + npm installed in the Dockerfile `base` stage, inherited by `production`"
target: "node + npm confined to the build stages (`assets`, `dev`); `production` runtime is node-free"
update_type: refactor                 # Dockerfile stage restructure, no dependency version moves
risk: low
est_duration_min: 65   # 2026-12-16 re-plan: 90 -> 65. The 90 carried a 15-min
                       # in-window dev-lane soak and a human browser check; both are
                       # gone (§10: the dev auto-roll is not awaited, the browser check
                       # is redundant with §7.5 byte identity). Built from measured CI
                       # times (PR CI 6.4 min, no-cache push build 9.9 min, 2026-12-14).
                       # Fits the nightly schedulable budget (90 - 20 = 70). §9.1 has
                       # explicit time stops so an overrun ends in a safe resting state.
needs_reboot: false
touches:
  namespaces: [my-software-development, my-software-production, arc-build]
  resources:
    - helmrelease/absenty                       # both app namespaces
    - imageupdateautomation/absenty-image-updates   # my-software-production: §9.1 step (4) lifts its suspend
    - "ghcr.io/nachtschatt3n/absenty"
    - autoscalingrunnerset/absenty-build-k8s    # arc-build: every image build of this plan runs here
    - ciliumnetworkpolicy/absenty-build-egress  # arc-build: the runner's egress (registry, GitHub)
  shared: [arc-build, monitoring]  # the in-cluster ARC build pool; perturbed by the cilium
                               # CNP plan and by node reboots (see §11.2)
depends_on: []   # 2026-12-16: absenty-production-rebaseline EXECUTED green in the nightly
                 # (6c23393ab, production -> production-20261214221827, pod started
                 # 2026-12-16T02:38:17Z) and was retired (d4543a586). The remaining
                 # condition, the >= 24h soak, is now the premise
                 # baseline-pod-soaked-24h-clean, which fails before 2026-12-17T02:38:17Z.
# 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
conflicts_with:
  - talos-linux-1.14.6                # (b) rolls/reboots all nodes; evicts arc-build runners + absenty pods mid-build/roll
  - etcd-timeouts-5000-500            # (b)+(c) etcd restart on all CPs; suspends/resumes ImageUpdateAutomations vs §9.1 step 4
  - app-template-5.4.0                # (a) same objects: helmrelease/absenty + chart line in both absenty helmrelease.yaml
  - longhorn-priority-class-critical  # (b) detaches all Longhorn volumes, scales absenty pods to 0, suspends Flux
  - longhorn-1.13.0                   # (b) one-way storage engine swap under absenty PVCs + Flux storm
  - flux-oci-chart-sources            # (b) stage 6 rolls cilium (CNI under runner egress CNP) and longhorn-manager
  - talos-power-tuning-ab             # (c) A/B CI_NOT_QUIET gate cannot be judged while this plan's ARC builds run
  - flux-reconciler-impersonation     # (b) swaps Flux reconcile identity under helmrelease/absenty roll + IUA
  - helm-drift-detection              # (a) same helmrelease/absenty (production tag bump = Helm upgrade); (c) its P1 no-Helm-upgrade gate unjudgeable mid-roll
  # pruned earlier (dead refs): cilium-1.20.5; 2026-12-16: absenty-production-rebaseline (executed + retired)
  # helm-drift-detection added 2026-12-16 (reviewer): it named only the retired
  # absenty-production-rebaseline for this object, so the dead ref had been the
  # only thing pairing the two; its own file does not list this plan yet (§11.2).
capability_change: false
rollback_class: git-revert    # The production runtime is Rails + puma and never
                              # invokes npm; npm is present only through stage
                              # inheritance. Removing it changes the image's SHAPE,
                              # not what the software can do. Undo = revert the
                              # Dockerfile commit and rebuild (§9.2).
status: vetted   # 2026-12-16 re-plan + review (operator: "rerun all the plans that need to")
review: ready-for-go@2026-12-16   # re-plan after rebaseline landed (6c23393ab); reviewer r2 needs-fix (1 blocking: build-run selection) fixed by coordinator, selection verified live incl. negative control; vuln-split prose trimmed (public repo); soak premise SOAKING until 2026-12-17T02:38Z by design
window: "nightly:2026-12-23"   # 2026-12-16 re-slot: SD-10 AUTO-NIGHT, no GO; ALONE (65 of 70 usable min); soak premise clears 2026-12-17T02:38Z, 12-18 taken by plex
               # (the 2026-12-17 nightly starts 02:30Z, 8 min before the soak premise
               # can pass). Any day of the week (§11.1).
premises:
  - id: artifact-under-test-is-unchanged
    why: >-
      FILLED 2026-12-16 (was the <BASELINE_TAG> placeholder). §4.5's digests and
      §7.5's within-lane identity assertion describe the image production runs
      when §4.5 was captured: production-20261214221827, rolled by the executed
      and retired absenty-production-rebaseline (6c23393ab, registry created
      2026-12-14T22:21:39Z, after production HEAD 7cc71917's commit time). Any
      other deployed tag means §4.5 no longer describes the artifact under test,
      so this fails closed. `kubectl exec` is not permitted in a premise, so this
      asserts identity of the deployed artifact; §4.3/§7.2 inspect its contents.
      Measured 2026-12-16 07:08Z: PASS.
    run: kubectl get deploy -n my-software-production absenty -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/nachtschatt3n/absenty:production-20261214221827"
  - id: baseline-pod-soaked-24h-clean
    why: >-
      ADDED 2026-12-16; replaces the depends_on on the retired rebaseline plan
      with its real remaining condition. The baseline pod started
      2026-12-16T02:38:17Z, so the >= 24h soak ends at epoch 1797475097
      (2026-12-17T02:38:17Z). One line per production pod: image, startTime,
      ready, restartCount, then a verdict that awk computes from the executor's
      clock (POSIX `srand()` seeds from the time of day and returns the PREVIOUS
      seed, so the call in the main block returns the epoch the BEGIN call set;
      no `;` because plan-premises.py refuses it anywhere in the string). FAILS while the time is before the soak end
      (SOAKING-until-...), on any container restart (restarts!=0), on a pod that
      is not ready, on a second pod (two lines), on a recreated pod (startTime
      changes: the soak evidence then belongs to a different pod, so re-plan with
      the new start), and on no pod (empty output fails closed). Measured
      2026-12-16 07:08Z: `... start=2026-12-16T02:38:17Z ready=true restarts=0
      SOAKING-until-2026-12-17T02:38:17Z`, i.e. FAIL, as intended. Pass state
      reachable: the same pipeline with the cutoff set to 1797400000 (in the past)
      printed `... SOAKED-24h`. Known-bad input: the dev-lane pod printed
      `...development-20261214221317 start=2026-12-14T22:20:28Z ...`, which
      cannot equal the expected line.
    run: >-
      kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty
      -o jsonpath='{range .items[*]}{.spec.containers[0].image} start={.status.startTime} ready={.status.containerStatuses[0].ready} restarts={.status.containerStatuses[0].restartCount}{"\n"}{end}'
      | awk 'BEGIN{srand()} {now=srand()} {print $0, (now < 1797475097 ? "SOAKING-until-2026-12-17T02:38:17Z" : "SOAKED-24h")}'
    expect_exact: "ghcr.io/nachtschatt3n/absenty:production-20261214221827 start=2026-12-16T02:38:17Z ready=true restarts=0 SOAKED-24h"
  - id: pr-123-head-is-the-reviewed-commit
    why: >-
      ADDED 2026-12-16. §9.1 step 2 merges absenty PR #123. This pins WHAT gets
      merged to the single reviewed commit e49ac041 (Dockerfile only, +34/-13,
      stages base 4 / nodebase 44 / assets 71 / gems 81 / production 105 / dev
      141). A force-push or an extra commit on the PR branch fails it closed.
      Reads the remote-tracking ref, so §3.0's `git fetch origin` must run first
      (same freshness caveat as the two SHA premises). Measured 2026-12-16:
      local ref and `git ls-remote` both e49ac0411cb6bf7616c854cbcad6eb305392f1b4.
    run: git --git-dir=/Users/mu/code/absenty/.git rev-parse origin/build/node-free-production-runtime
    expect_exact: e49ac0411cb6bf7616c854cbcad6eb305392f1b4
  - id: production-source-is-unchanged
    why: >-
      ADDED 2026-12-12, replacing no-newer-production-tag-has-been-published.
      The tag was the wrong fence: absenty ci.yml on `production` runs a weekly
      no-cache rebuild (`schedule: cron "0 5 * * 1"`, absenty 52dbd130) that
      publishes a new production-<ts> tag every Monday from UNCHANGED source,
      so a tag fence is unsatisfiable for more than a week. What §7.5 needs is
      "the only source delta is the Dockerfile split", i.e. the SOURCE SHA.
      Reads the remote-tracking ref in the local absenty clone, so it is only
      as fresh as the last `git fetch`; §3 step 0 fetches before the premises
      are evaluated in the window. `gh api` / `git ls-remote` would read GitHub
      directly but are refused by plan-premises.py (not on its allowlist).
    run: git --git-dir=/Users/mu/code/absenty/.git rev-parse origin/production
    expect_exact: 7cc71917caacf5d4d9d13a0e220b8a3406618560
  - id: development-source-is-unchanged
    why: >-
      ADDED 2026-12-12. Same fence for the dev lane, where the Dockerfile
      commit lands first (§5a). The worktree's uncommitted Dockerfile is
      fast-forwarded onto this SHA in §3 step 0; any further merge into
      `development` changes the dev-lane comparison and the premise fails
      closed. Same freshness caveat as above.
    run: git --git-dir=/Users/mu/code/absenty/.git rev-parse origin/development
    expect_exact: caea96c5c38750ac1fdb80f4c5ebd7339ad2ca5c
  - id: production-image-automation-is-gated
    why: >-
      Renamed and TIGHTENED 2026-12-16 (was production-image-automation-is-live-not-broken,
      which accepted suspend true, false or unset). The sequencing in §9.1 and
      the whole rollback in §9.2 rely on the gate being ON when the plan starts:
      with it on, the promotion merge publishes production-<NEW_TS> without
      rolling, the hand-bump is the only roll, and a revert of the hand-bump
      sticks. With it off, the automation would roll production ~10-40 min after
      the promotion CI, unattended and before §7, and a reverted pin would be
      rewritten back to the new tag. So suspend must be exactly true at start;
      §9.1 step 4 lifts it only after §7 passes. Ready=True is still required
      (a suspended automation still reports Ready=True, so Ready alone is not
      the gate). Measured 2026-12-16: `ready=True suspend=[true]` (PASS).
    run: kubectl get imageupdateautomation -n my-software-production absenty-image-updates -o jsonpath='ready={.status.conditions[?(@.type=="Ready")].status} suspend=[{.spec.suspend}]'
    expect_exact: "ready=True suspend=[true]"
# auto_execute RETIRED 2026-08-26 (P2.1b) — execution class is now DERIVED
# from capability_change/rollback_class per runbooks/autonomy-policy.yaml.
security_ref: F-fb685199              # security driver; detail is DB-only. Still open
                                      # 2026-12-16, last seen 02:19Z, i.e. BEFORE the
                                      # 02:38Z rebaseline roll; expect the next sweep to
                                      # re-key it onto production-20261214221827 (§1a).
                                      # (Historical driver F-fec7ea4b resolved 2026-08-19.)
finding_refs: [F-fb685199, F-e5ecafdf, F-17c22fd6]  # F-e5ecafdf = the suspended production
                                        # ImageUpdateAutomation; §9.1 step (4) lifts it.
                                        # F-17c22fd6 = the open finding on the deployed DEV
                                        # tag development-20261214221317 (replaces F-856e1ff1,
                                        # resolved 2026-12-16 when dev rolled off its tag);
                                        # §9.1 step 2's dev rebuild touches it, but the dev
                                        # lane keeps node, so it may only partly clear (§1a).
sops_refs:
  - docs/sops/vulnerability-disclosure.md
  - docs/sops/self-built-image-rebuild.md
  - docs/sops/application-update.md
generated: "2026-08-18"
needs_replan: "premise-fail: artifact-under-test-is-unchanged: got 'ghcr.io/nachtschatt3n/absenty:production-20261221124840', want exactly 'ghcr.io/nacht; baseline-pod-soaked-24h-clean: got 'ghcr.io/nachtschatt3n/absenty:production-20261221124840 start=2026-12-21T13:18:24Z re; production-source-is-unchanged: got '"
needs_replan_since: "2026-12-21"
---

# absenty: take npm out of the production runtime layer

## 1) Summary & why held

The 2026-08-18 promotion to `production-20260818155406` cleared the
lockfile-pinned gem items. npm-attributed items survived it (historical record
F-fec7ea4b, resolved 2026-08-19), and the premise recorded in the Dockerfile
for why they would clear was wrong.

> **Security driver — detail withheld from this public repo.**
> Tracked as **F-fb685199** (open, on the deployed production image).
> Advisory IDs, affected package paths, counts and the exploitability
> assessment live on the finding record, not here.
>
> - Dashboard: `https://sweep.<DOMAIN>/findings/F-fb685199`
> - CLI: `runbooks/policy-cli.py finding show F-fb685199`
>
> Convention: `docs/sops/vulnerability-disclosure.md`.

### 1a) The driver, and what this plan does and does not answer

Measured 2026-12-12: **a live driver exists.** F-fb685199 is open on the
deployed `production-20261102132014`. F-fec7ea4b (the original driver) is
`resolved` and names a superseded tag; cite it only as history. This plan also
answers **F-e5ecafdf** (the suspended production ImageUpdateAutomation): §9.1
step (4), lifting the suspend after §7 passes, is what closes it.

**F-17c22fd6** (open, on the deployed dev tag `development-20261214221317`,
first seen 2026-12-16) is also listed. It replaces F-856e1ff1, which was keyed
on the previous dev tag and resolved on 2026-12-16 when the dev lane rolled
off it. §9.1 step 2 rebuilds and rolls the dev
lane, so it touches this finding. It **may only partially clear**: the `dev`
target deliberately keeps node (it builds `FROM nodebase`), so the dev image
keeps npm's bundled tree and the application's own `node_modules`. Only the
base-layer share moves with the no-cache rebuild. A residue on the new dev tag
is expected and is not a §7 failure. Read it off the record, never off this
file.

F-fb685199 is keyed on the old production tag `production-20261102132014`. It
was last seen 2026-12-16T02:19Z, 19 minutes BEFORE the rebaseline roll, so the
next sweep is expected to re-key it: resolve it on the old tag and open a
successor keyed on `production-20261214221827` (no successor existed at
08:30 CET 2026-12-16; `finding list --grep absenty` read-only). Its id is not
knowable yet; the next re-plan or the window agent adds it to `finding_refs`.

**This plan does NOT clear that finding, and the sweep after it will not
resolve it.** Read the split off the record
(`runbooks/policy-cli.py finding show F-fb685199`), never off this file
(public repo, docs/sops/vulnerability-disclosure.md).

- **The change's scope is narrower than "fix the image".** It removes one
  ATTRIBUTION CLASS permanently: everything carried by npm's own bundled tree,
  149 of the 151 node-pkg packages in the production image, all under
  `usr/local/lib/node_modules/` (§4.4). **The image does NOT go to 0 node-pkg.**
  The other 2 stay, by design, and §7.1 expects them:
  `app/mobile/package.json` (tracked in absenty `mobile/`, arrives through
  `COPY . .`, not excluded by `.dockerignore`) and
  `usr/local/bundle/ruby/3.3.0/gems/actiontext-8.0.5.1/package.json` (arrives
  through `COPY --from=gems /usr/local/bundle`). The production stage in PR #123
  (`e49ac041`, lines 105-138) keeps both COPYs. They are manifests, not a JS
  runtime. The image's remaining items are debian/ruby-layer items that this
  plan does not touch; they move with base-image bumps (dependabot #119,
  §11.1), with lockfile bumps, and with same-source no-cache rebuilds such as
  the executed `absenty-production-rebaseline` roll.
- **The structural argument is independent of any scan.** "npm is in the
  runtime layer for no reason" is a fact about the Dockerfile, and §7.1/§7.2
  assert it directly.

**Why the version-bump remedy is a dead end** (plain dependency-resolution
fact, safe to state): the driver attributes to npm's OWN bundled dependency
tree — the `node_modules` that ships *inside* the globally-installed npm, not
the application's `node_modules`. `npm ci` never touches the global install, so
no application dependency change or lockfile refresh can reach that tree.

The Dockerfile asserted that upgrading the global npm to 12.0.2 would move
them. **Verified 2026-08-18: it does not.** npm 12.0.2 and npm 11.19.0 bundle
*identical* versions of the relevant transitive dependencies. A global npm bump
moves the npm CLI, not npm's bundled tree. There is no npm version on either
line that changes this, so "bump the pin again" is not a remedy and must not be
re-attempted. *(The incorrect comment was already corrected in absenty
`516cbe04` so the next reader does not re-derive it.)*

**The actual remedy is structural.** The production runtime is Rails + puma and
never invokes npm. npm is a *build* tool that is present in the runtime layer
only as an accident of stage inheritance. Remove it from the runtime and the
npm-attributed share leaves with it, permanently, rather than being chased
version by version. That share is not what drives the finding's severity (§1a).

## 2.0) PREREQUISITE — production re-baseline: DONE 2026-12-16; remaining condition = the soak

**`<BASELINE_TAG>` = `production-20261214221827`** (filled 2026-12-16; every
former placeholder in this file now carries it).

**What happened.** `absenty-production-rebaseline`, the plan that split out of
this section on 2026-12-14, EXECUTED green in the 2026-12-16 nightly (SD-10,
AUTO-NIGHT, unsupervised) and was retired (`d4543a586`):

| fact | value |
|---|---|
| roll commit (this repo) | `6c23393ab`, pushed 02:37:28Z; `helmrelease.yaml` line 32 `tag: production-20261214221827` |
| registry `created` of the baseline | 2026-12-14T22:21:39Z, after production HEAD `7cc71917` (2026-11-03T00:16:09Z), so it is a same-source build |
| baseline pod | `absenty-5c54d5f996-bkbwf`, started **2026-12-16T02:38:17Z**, 1/1, 0 restarts (read 2026-12-16 07:08Z) |
| production `ImagePolicy` latest | `production-20261214221827` (== deployed); automation still `suspend=[true]` |
| source SHAs | `origin/production` `7cc71917`, `origin/development` `caea96c5`, unchanged (`git ls-remote`, 2026-12-16) |

**The one condition left is the soak.** The baseline must have run for >= 24h,
1/1 with 0 restarts, before this plan may start. That ends at
**2026-12-17T02:38:17Z** (epoch 1797475097). The premise
`baseline-pod-soaked-24h-clean` enforces it. It prints `SOAKING-until-...` and
FAILS before that time, and it also fails on a restart, a not-ready pod, a
second pod or a recreated pod. The 2026-12-17 nightly starts at 02:30Z, 8
minutes too early, so the first nightly in which it can pass is **2026-12-18**.
Until then `plan-refine.py` may flag `needs_replan: premise-fail` on this plan.
That flag is premise-only and clears itself on the first run where the premises
pass (`plan-refine.py`, the `clear-premise-flag` branch). It is expected, not a
defect. If the pod is ever recreated before the window (node drain, eviction),
the premise stays failed: re-plan with the new `startTime` and a new 24h
cutoff. Do not relax it.

**Hand-off capture re-run read-only on 2026-12-16 (07:08–07:20Z) on the
baseline pod. It matches the rebaseline plan's capture exactly:**

- §4.5 (a) served fingerprints: the same three URLs as the old pre-HEAD build,
  each `sha==url:True`. §4.5 (b) on-disk digests: the same five. The
  `package.json`/`package-lock.json` delta between `828c84d1` and `7cc71917` did
  NOT change the bundle bytes. That was possible, but it did not happen, so
  §7.5's EXPECTED values carry over unchanged. They are now measured on the
  real baseline, not inherited.
- §4.2: 15 layers, **366.7 MB** compressed.
- §4.3 / §7.2 CONTROL: `PRESENT node/npm/npx/corepack/node_modules`, `absent
  yarn/nodezzz/node_moduleszzz`.
- §4.4 / §7.1 CONTROL: **151** node-pkg packages, 149 of them under
  `usr/local/lib/node_modules/`; created 2026-12-14T22:21:39Z. The other 2 are
  `app/mobile/package.json` and the actiontext gem's `package.json`; they stay
  in the new image (§1a, §7.1).
- §7.3 dev control: `development-20261214221317` (deployed since
  2026-12-14T22:20:28Z), **900** node-pkg packages (149 under the global tree);
  `command -v node npm` in the dev pod prints both paths.
- §7.4: `sign_in: status=200 size=7785`, 3 refs, `GATE PASS`, rc=0; no
  port-forward left afterwards.
- §7.9: Absenty/ARC alert gate `['0']`, all-firing control `['4']`, ready pods
  `['2']`. 24h restart increase on production `['0']`. Negative control: the
  same ready-pods query on a nonexistent namespace returned `[]`. An empty list
  is a FAIL.

The re-plan steps that used to sit here (replace the tag, paste values, clear
the flag) are done. This section is now the record.

## 2) Where npm comes from, and who actually needs it

`Dockerfile` **as committed on both `origin/development` (`caea96c5`) and
`origin/production` (`7cc71917`)** — identical on both branches and unchanged
since `f5e9b0f5`, verified 2026-12-12 — has one `base` stage that
every other stage inherits. *Line numbers in this section describe the branch
HEADs. The restructure is PR #123 (`e49ac041`, §5a), where the same content
sits at different lines.*

```
FROM ruby:3.3.12-slim-bookworm AS base
  ...apt layer...
  COPY --from=node:22-bookworm-slim /usr/local/ /usr/local/    # line 18
  RUN npm install -g npm@12.0.2 && npm --version               # line 39
  # (`git show origin/production:Dockerfile | grep -n ...`, 7cc71917, 2026-12-14;
  #  FROM lines: base 4, assets 54, gems 64, production 84, dev 120)
  ...ENV / WORKDIR...

FROM base AS assets       # npm ci + npm run build && npm run build:css
FROM base AS gems         # bundle install only
FROM base AS production   # Rails + puma          <-- inherits node+npm for no reason
FROM base AS dev          # npm ci
```

Note the `COPY --from=node:...` merges node's **entire** `/usr/local` into the
ruby image, so the runtime layer carries not just `npm` but `node`, `npx`,
`corepack` and `yarn`, plus node's include/share/man trees.

| stage | needs node/npm? | why |
|---|---|---|
| `assets` | **yes** | `npm ci`, then `npm run build` / `build:css` → `npx esbuild`, `npx tailwindcss` |
| `dev` | **yes** | `npm ci`; the dev workflow also uses `npm run watch` |
| `gems` | no | `bundle install` only; no native gem in the lock needs node |
| `production` | **no** | see §3 |

## 3) Pre-check: prove the runtime never invokes npm

This is the gate for the whole plan. Do not proceed if any of these turns up a
caller. The CONCLUSIONS were verified read-only on 2026-08-18 and re-verified
2026-09-20; the COMMANDS below are the corrected forms — **the 2026-08-18 forms
misfired on this host and two of them failed in the direction that reads as
clean.** Re-run at execution time; the app moves.

**Why every gate now carries a CONTROL.** Measured 2026-09-20 on this Mac (zsh,
BSD/ugrep userland):

- `grep ... app/ lib/*.rb` — `lib/` holds only `assets/` and `tasks/`, so
  `lib/*.rb` matches nothing and **zsh aborts the entire command** with
  `no matches found`. `app/` was never searched and the gate printed nothing.
  A silent false clean, indistinguishable from a real pass.
- the `bun` token matched `bundle`/`bundler`, so gate 1 returned ~195 lines
  around the ~10 that meant anything — noise that trains a reader to skim.
- **`rg … .` silently skipped `.github/`** — found 2026-09-20 while re-running
  these gates verbatim, i.e. this section's own correction produced a fresh
  instance of the class. ripgrep does not descend into dot-directories without
  `--hidden`, so gate 3.4 reported `assets:precompile` as appearing nowhere
  while the single real invocation sat at `.github/workflows/ci-cd.yml:122`.
  Same shape as the zsh glob: a search that quietly narrowed, reading as a
  cleaner result.
- `timeout` and `gtimeout` **do not exist on this host**. Do not wrap any gate
  in them; the wrapper itself is the failure.

The control is the fix for the whole class: **if the control returns nothing,
the gate did not run, and that is a FAIL, not a pass.**

```bash
cd /Users/mu/code/absenty
# 3.0 (rewritten 2026-12-16; the old fast-forward-the-uncommitted-Dockerfile block
#     is gone: the change is committed as absenty PR #123 and the worktree is clean).
git status --porcelain                   # expect: EMPTY (2026-12-16: empty)
git rev-parse --abbrev-ref HEAD          # expect: development
git fetch origin                         # refreshes the refs the three git premises read
gh pr view 123 --json state,isDraft,mergeable,mergeStateStatus,baseRefName,headRefOid \
  --jq '"\(.state) draft=\(.isDraft) \(.mergeable) \(.mergeStateStatus) base=\(.baseRefName) head=\(.headRefOid)"'
#   expect exactly: OPEN draft=false MERGEABLE CLEAN base=development head=e49ac0411cb6bf7616c854cbcad6eb305392f1b4
#   2026-12-16: exactly that. mergeable can read UNKNOWN for a few seconds after
#   a push to the base branch: re-ask once after 10 s; anything else is a STOP.
gh pr checks 123                         # expect: every check pass or skipping, none fail/pending.
#   2026-12-16: "build (validate only, no push)" pass 4m33s, test pass, Asset
#   Precompile pass, Lint & Security pass; build_and_push, scan_image, keepalive
#   and the two scheduled jobs "skipping" (push/schedule-only, correct for a PR).
#   CONTROL: the list must contain "build (validate only, no push)"; an empty
#   list means the query reached the wrong PR or repo, which is a FAIL.
git diff --stat origin/development origin/build/node-free-production-runtime | tail -1
#   expect: "1 file changed, 34 insertions(+), 13 deletions(-)" (2026-12-16: exactly that)
git show origin/build/node-free-production-runtime:Dockerfile | grep -n '^FROM'
#   expect: base 4, nodebase 44, assets 71 (FROM nodebase), gems 81,
#   production 105 (FROM base), dev 141 (FROM nodebase). 2026-12-16: exactly that.
git log --oneline origin/production..origin/development | wc -l
#   expect: 0 (development has nothing production lacks; 2026-12-16: 0). So after
#   step 2, the promotion carries ONLY PR #123.
git diff --stat origin/development origin/production | tail -1
#   expect: "1 file changed, 6 insertions(+), 6 deletions(-)" (package-lock.json only,
#   from the production-only dependabot merges #81/#92; 2026-12-16: exactly that).
#   PR #123 touches only Dockerfile, so the step-3 promotion cannot conflict.
gh run list --workflow ci.yml --event schedule --limit 1 --json status --jq '.[0].status'
#   expect: completed (2026-12-16: completed). In flight = the weekly rebuild holds
#   the single ARC runner: do not start step 2 (§11.1).
( cd /Volumes/MacOffload/code/cberg-home-nextgen && \
  .venv/bin/python3 runbooks/plan-premises.py absenty-drop-npm-runtime --require-premises )
#   must PASS now (all 6). 2026-12-16 07:2xZ: 5 PASS; baseline-pod-soaked-24h-clean
#   FAIL with "...SOAKING-until-2026-12-17T02:38:17Z", which is correct before the soak end.

# 3.1 Nothing on the boot path shells out to a JS toolchain.
#     Production CMD: bash -lc "bin/rails db:prepare && bundle exec puma -C config/puma.rb"
rg -n -e '\b(npm|npx|yarn|pnpm|esbuild|tailwindcss)\b' \
   bin/rails bin/rake config/puma.rb config/environments/production.rb config.ru Rakefile
#     CONTROL — the same six paths must be readable and non-empty:
rg -c -e 'rails|rake|Rails' \
   bin/rails bin/rake config/puma.rb config/environments/production.rb config.ru Rakefile
#     `bun` word-anchored and separate: un-anchored it matches bundle/bundler.
rg -n -e '\bbun\b' bin/rails bin/rake config/puma.rb config.ru Rakefile

# 3.2 No Ruby-side shell-out from application code at all.
#     `find`, never a glob: `lib/*.rb` matches nothing here and zsh then kills
#     the whole command — that is the false clean described above.
find app lib \( -name '*.rb' -o -name '*.rake' \) -print0 \
  | xargs -0 grep -nE 'system\(|IO\.popen|Open3|Kernel\.exec|%x'
#     CONTROL — how many files were actually scanned:
find app lib \( -name '*.rb' -o -name '*.rake' \) | wc -l

# 3.3 No gem can demand a JS runtime.
grep -ciE 'execjs|racer|libv8|nodejs|duktape|terser|uglifier|webpacker|shakapacker|sassc|dartsass|autoprefixer' Gemfile.lock
#     CONTROL — we are reading the right lockfile: these gems ARE present:
grep -cE 'cssbundling-rails|jsbundling-rails' Gemfile.lock

# 3.4 assets:precompile is never invoked at runtime.
#     --hidden is LOAD-BEARING. ripgrep does not DESCEND into dot-directories,
#     so a plain `rg ... .` never looks inside .github/ and reports the one real
#     CI invocation as absent. (Naming the file explicitly reads it either way;
#     it is recursion that skips it, which is exactly why it misses silently.)
#     The extra globs keep IDE/deploy caches out: .idea/.rakeTasks carries the
#     entire Rake task table on one line and buries every real hit.
rg -n --hidden -g '!.git' -g '!node_modules' -g '!.idea' -g '!.cap_task_cache' \
   -e 'assets:precompile|javascript:build|css:build|test:prepare' .
#     CONTROL — the traversal actually reaches the hidden .github tree:
rg -n --hidden -g '!.git' -c 'runs-on' . | head -5

# 3.5 No HEALTHCHECK in the image.
grep -c HEALTHCHECK Dockerfile
#     CONTROL — the Dockerfile is being read at all (stage count):
grep -c '^FROM' Dockerfile

# 3.6 Nothing in the CLUSTER execs into the container (probes, hooks, sidecars).
cd /Users/mu/code/cberg-home-nextgen
kubectl -n my-software-production get deploy absenty -o json | python3 -c "
import sys, json
d = json.load(sys.stdin)['spec']['template']['spec']
c = d['containers'][0]
probes = {k: (v or {}).get('exec') for k, v in
          ((p, c.get(p)) for p in ('livenessProbe','readinessProbe','startupProbe'))}
print('containers   :', [x['name'] for x in d['containers']])          # CONTROL: must be non-empty
print('initContainers:', [x['name'] for x in d.get('initContainers',[])])
print('command/args :', c.get('command'), c.get('args'))
print('probe exec   :', probes)                                        # all three must be None
print('lifecycle    :', c.get('lifecycle'))
"
```

Expected result, and what it means (all MEASURED 2026-09-20 unless noted):

- **Controls first.** 3.1's control listed **5 of the 6** boot files with
  non-zero match counts (`config.ru` legitimately contains neither token, which
  is why the control reports per-file counts rather than a single number);
  3.2 scanned **57** `.rb`/`.rake` files; 3.3's control found the bundling gems
  (`cssbundling-rails`/`jsbundling-rails`) in `Gemfile.lock`; 3.4's control
  returned rows from `.github/workflows/`, proving the traversal reached the
  hidden tree; 3.5's control counted the Dockerfile's **6** `FROM` stages; 3.6's
  control returned a non-empty container list. Controls returning those rows is
  what makes the empty results below mean anything at all.
- **Boot path is Ruby-only.** `bin/rails`, `bin/rake`, `bin/bundle`,
  `config/boot.rb`, `config/application.rb`, `config/environments/production.rb`
  and `config/puma.rb` contain no shell-out. `bin/rails` references
  `SKIP_YARN_INSTALL`/`SKIP_BUN_INSTALL` but only on a `test*` ARGV branch,
  which `db:prepare` never takes. Hits in `bin/setup` and `bin/ci` are
  developer/CI scripts, not on the container CMD path.
  `docker/entrypoint.sh` exists but is dead code — the Dockerfile never
  `COPY`s it and sets no `ENTRYPOINT`.
- **Application code has zero shell-out.** The only `system()` calls in the
  repo are in `lib/tasks/linting.rake`, a dev-only rubocop/brakeman task.
- **No JS-runtime gem.** The grep over `Gemfile.lock` returns nothing.
- **`assets:precompile` is not in the runtime path.** 3.4 returns five hits and
  **exactly one is an invocation**: `.github/workflows/ci-cd.yml:122`
  (`run: bundle exec rails assets:precompile`) — CI only, never in the image.
  The other four are text, not calls: `lib/tasks/test.rake:5` (clears the
  `test:prepare` prerequisites), `Dockerfile:102` (§6's self-explaining
  comment), `docs/deployment.md:36` and `doc/TESTING.md:49` (prose). **Count
  invocations, not lines** — and note the older wording here ("appears exactly
  once") was only ever "true" because the search was skipping `.github/`
  entirely. The image build instead runs `npm run build && npm run build:css`
  in the `assets` stage and `COPY --from=assets /app/app/assets/builds` into
  `production`.
- **No `HEALTHCHECK`**, and the cluster probes are all `httpGet`
  (`/health/{liveness,readiness,startup}`) with no `exec:`, no
  `initContainers`, no sidecars, and no `command:`/`args:` override on the
  production HelmRelease. No CronJob runs against this image. **Re-measured
  2026-09-20 via 3.6** — every probe's `exec` is `None`, all three are `httpGet`
  on port 3000 (`/health/{liveness,readiness,startup}`), and the control (the
  container list) is non-empty. The **development** Deployment does carry a
  `bundle-install` initContainer and a `command:` override; that is the dev lane
  and it keeps node deliberately (§7.3).

**The one subtlety that must be understood before touching this — read it.**
`cssbundling-rails` and `jsbundling-rails` *are* in the Gemfile. They enhance
`assets:precompile` **and** `test:prepare` with `css:build` / `javascript:build`,
which shell out to `npm run ...`. They are the one mechanism that could
plausibly invoke npm at runtime. They do not, because:

- the production CMD runs `db:prepare`, which is **not** `db:test:prepare` and
  does not depend on it; and
- `assets:precompile` is never invoked in the image.

`lib/tasks/test.rake` already clears the `test:prepare` prerequisites with an
in-repo comment about avoiding esbuild/tailwind during test prep — direct
evidence the enhancement exists and is understood as a test-path concern.
**If a future change adds `assets:precompile` to the runtime CMD, this plan's
assumption breaks.** That is why §6 adds a comment making the failure
self-explaining.

**Second subtlety — sprockets live-compiles at runtime, and that is fine.**
Nothing sets `config.assets.compile`, there is no `config/initializers/assets.rb`,
`public/assets` is excluded in `.dockerignore`, and the image never runs
`assets:precompile`. So the container has no sprockets manifest and serves
assets through sprockets-rails' default live-compilation. That path is **pure
Ruby** over the already-built files in `app/assets/builds`: no JS compressor is
configured, `app/assets/config/manifest.js` links only `../images` and
`../builds`, and `vendor/assets/*` holds only `.gitkeep`. There is no `.erb` /
`.scss` / `.coffee` asset that could pull in a JS runtime. Removing node does
not affect it — but it *does* mean the fingerprinting in §7 is generated at
request time, which is exactly what the verification checks.

## 4) Baseline to capture before changing anything

> **There is NO container runtime on the executor host.** Measured 2026-09-20:
> `docker`, `podman`, `nerdctl`, `colima`, `lima`, `finch`, `crane`, `skopeo`,
> `regctl`, `oras`, `buildah` are **all absent**; there is no docker socket and
> no Docker.app / OrbStack / Rancher. The previous version of this section
> (`docker image inspect`) could not run at all, and neither could three of the
> four image checks in §7. Every baseline below is taken from the **registry**,
> the **running pod**, or the **served bytes**. `trivy` 0.77.0 IS installed and
> authenticates to GHCR with a `gh` token. It is active ONLY through this
> repo's `.mise.toml` (`"aqua:aquasecurity/trivy" = "0.77.0"`), so every trivy
> block starts with `cd /Volumes/MacOffload/code/cberg-home-nextgen`. Measured
> 2026-12-16: from `/Users/mu/code/absenty` (where §9.1 step 2 leaves the
> shell) mise errors `trivy is a mise bin however it is not currently active`
> and starts on absenty's own toolchain instead.

**4.1 — source position of both lanes**

```bash
cd /Users/mu/code/absenty
git fetch origin
git rev-parse origin/development            # 2026-12-16: caea96c5c38750ac1fdb80f4c5ebd7339ad2ca5c
git log -1 --format='%H %ci' origin/production
#   2026-12-16: 7cc71917caacf5d4d9d13a0e220b8a3406618560 2026-11-03 01:16:09 +0100
#   (unchanged since 2026-12-12; `git ls-remote origin` agreed on 2026-12-16)
```

**The production baseline is a current-source build (§2.0).** The executed
`absenty-production-rebaseline` rolled production from `production-20261102132014`
(created 2026-11-02, before HEAD `7cc71917`) to `production-20261214221827`
(created 2026-12-14T22:21:39Z, after HEAD's commit time). So the only source
delta to the next production build is the Dockerfile stage split
**provided the §11.1 freeze holds**. The two SHA premises enforce the freeze;
`artifact-under-test-is-unchanged` enforces the baseline.

**4.2 — image size, from the registry manifest (compressed layer bytes)**

```bash
TOKEN=$(curl -s -u "x:$(gh auth token)" \
  "https://ghcr.io/token?service=ghcr.io&scope=repository:nachtschatt3n/absenty:pull" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
for TAG in production-20261214221827 development-20261214221317; do   # dev = the then-deployed dev tag (re-read it from the dev pod)
  curl -s -H "Authorization: Bearer $TOKEN" \
       -H "Accept: application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json" \
       "https://ghcr.io/v2/nachtschatt3n/absenty/manifests/$TAG" \
  | python3 -c "
import sys, json
m = json.load(sys.stdin)
print('$TAG', len(m['layers']), 'layers', round(sum(l['size'] for l in m['layers'])/1048576, 1), 'MB compressed')"
done
```

**MEASURED 2026-12-16 (re-plan):** `production-20261214221827` (the baseline)
15 layers, **366.7 MB** compressed; `development-20261214221317` 15 layers,
422.7 MB; `production-20261102132014` (the old deployed tag) 15 layers,
356.1 MB. Earlier reference, 2026-12-12: `production-20261207164738` 358.6 MB,
`development-20261207165138` 414.6 MB. 2026-09-20 on
`production-20260818185444`: 352.1 MB. Two different numbers from one command is
this probe's own control: it demonstrably reads the tag it is handed rather
than returning a constant. Note these are **compressed** bytes, not the
uncompressed size `docker image inspect` used to report — the §7.6 expectation
is stated in the same unit.

**4.3 — runtime inventory inside the RUNNING production pod**

```bash
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'for b in node npm npx corepack yarn nodezzz; do
     if command -v $b >/dev/null 2>&1; then echo "PRESENT $b"; else echo "absent  $b"; fi
   done
   if [ -d /usr/local/lib/node_modules ]; then echo "PRESENT node_modules"; else echo "absent  node_modules"; fi'
```

MEASURED 2026-12-16 on the baseline `production-20261214221827` pod (same
result as on `production-20261102132014` 2026-12-14, 2026-12-12 and 2026-09-20):
`PRESENT node`, `PRESENT npm`, `PRESENT npx`, `PRESENT corepack`, `absent yarn`,
`absent nodezzz`, `PRESENT node_modules`; an added `[ -d
/usr/local/lib/node_moduleszzz ]` probe printed `absent`. (2026-09-20 also recorded
`node v22.23.2`, `npm 12.0.2`, `/usr/local/lib/node_modules` present.) The deliberate
`nodezzz` probe is the **negative control**: it proves the `absent` branch
prints for something that genuinely is not there, so an `absent` line is
evidence rather than an artefact of a broken loop.

**4.4 — package inventory of the production image, from the registry**

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen   # trivy is active only via this repo's .mise.toml
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
count_node_pkgs() {
  mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json \
    --severity CRITICAL "$1" | python3 -c "
import sys, json
d = json.load(sys.stdin)
ps = [p for r in d.get('Results', []) if r.get('Type') == 'node-pkg' for p in (r.get('Packages') or [])]; g = [p for p in ps if 'usr/local/lib/node_modules/' in (p.get('FilePath') or '')]; o = sorted(p.get('FilePath') for p in ps if 'usr/local/lib/node_modules/' not in (p.get('FilePath') or '')); print('$1', 'node-pkg:', len(ps), 'global-tree:', len(g), 'other:', o, 'created:', d['Metadata']['ImageConfig']['created'])"
}
count_node_pkgs ghcr.io/nachtschatt3n/absenty:production-20261214221827
```

**MEASURED 2026-12-16 08:2x CET with this exact block (trivy 0.77.0):**

```
ghcr.io/nachtschatt3n/absenty:production-20261214221827 node-pkg: 151 global-tree: 149 other: ['app/mobile/package.json', 'usr/local/bundle/ruby/3.3.0/gems/actiontext-8.0.5.1/package.json'] created: 2026-12-14T22:21:39.135433375Z
```

Every production tag measured before gave the same total (2026-12-12:
`production-20261207164738` and `production-20261102132014`; 2026-09-20:
`production-20260818185444`). `global-tree` is npm's own bundled tree, exactly
the class §1 says no npm version bump can move, and the only thing this plan
removes. `other` is the 2 manifests that stay (§1a): it is the reference list
§7.1 compares the new tag against. (`--severity CRITICAL` only narrows the
vulnerability table; `--list-all-pkgs` enumerates the full inventory
regardless, which is the part this gate reads.)

**4.5 — served-asset and on-disk bundle baseline**

Captured from the baseline pod `production-20261214221827` (§7.5 compares
against these). Valid for §7.5 only while `artifact-under-test-is-unchanged`
passes. Re-run this block once in §3 at the window: any difference from the
values below before the change is a STOP (something moved the baseline).

```bash
P=$((20000 + RANDOM % 9999))
kubectl -n my-software-production port-forward svc/absenty $P:3000 >/dev/null 2>&1 & PF=$!
sleep 3
curl -s http://127.0.0.1:$P/users/sign_in \
  | grep -oE '/assets/[A-Za-z0-9._/-]+-[0-9a-f]{64}\.(js|css)' | sort -u
kill $PF 2>/dev/null
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'cd /app/app/assets/builds && find . -type f | sort | xargs sha256sum'
```

**RE-CAPTURED 2026-12-16 on the baseline `production-20261214221827` pod**
(first by the rebaseline plan's hand-off capture in `d4543a586`, then re-run
read-only at 07:1xZ by this re-plan). Both runs gave the same values, and they
are IDENTICAL to the older builds: `production-20260818185444` (2026-09-20) and
`production-20261102132014` (2026-12-12/14). The `package.json`/`package-lock.json`
delta to `7cc71917` did not move the bundle bytes. Each served body hashed to
the digest in its own URL (`sha==url:True` 3/3). Served fingerprints:

| asset | bytes |
|---|---|
| `/assets/application-43074dc7d7528f7dba38dd2cfee35b037e7c1c6aa88516cf05c3a2d57024ac54.css` | 29,182 |
| `/assets/application-a33158a9e255e39b51f7fe0c8fbc3f8e07fb706ca446ff8cb6e8c16c5bf1dd55.js` | 2,273,728 |
| `/assets/entrypoints/login-0c6d073f6d1eb0658138eb7bb765fffe7be4d4f07024b30450b2c92de536abe5.js` | 1,108,677 |

and on-disk `/app/app/assets/builds`:

```
53a417c0b1933115f513cb362dff965f3f4ae3f8aa2e373c6a2f2b50e38b79b0  ./application.css
f200563bb0a1fea916acd1fea0859b2157669f6fb48f9316f7827a61a25ea573  ./application.js
2a820ad87300f11a1da9ac84fb6affd77efbf60342107fa95beeef6a00c0a503  ./application.js.map
755158e00a3a28a57dfb2c67bcf6bafc1ab5f4ecbddc164a6a33524a87f4eb75  ./entrypoints/login.js
828bb3af9bb4cc8dfe0ca9a4b9ef618fb004043e185c121e69b54dd9308a9238  ./entrypoints/login.js.map
```

Two measured properties make these usable as verification rather than
decoration:

1. **The 64-hex in each served URL IS the sha256 of the served body** —
   confirmed on 3 of 3 assets (`sha256(body) == the digest in its own URL`). So
   an unchanged fingerprint set is a byte-level identity proof of what the
   browser receives, with no container runtime involved.
2. **The on-disk list is sensitive enough to detect a real bundle difference**
   — the dev pod's `application.js` hashes `99373bee…` against production's
   `f200563b…` (different esbuild settings per lane). A check that can already
   tell two real builds apart is not a check that would sleep through a third.
   *Corollary: compare WITHIN a lane only. Dev-vs-prod differences are
   expected and are not a finding.*

## 5) The change

### 5a) The change is ALREADY WRITTEN, uncommitted, in the absenty worktree

**UPDATE 2026-12-14 (operator answer to §12 Q1: "fix it and clean up the uncommitted files").**
The worktree was fast-forwarded to `caea96c5` (the incoming range did not touch
the Dockerfile; diff re-read and matched the table below). The change was then
committed unchanged on branch `build/node-free-production-runtime` and opened as
**absenty PR #123** against `development`. It is NOT merged. The local worktree is
clean on `development` at `origin/development`. So §3.0's fast-forward and the
"commit the worktree Dockerfile" step are superseded: execution step 2 is now
"merge PR #123" (that roll is the dev-lane change). PR #123's validation build
checks the `dev` target only; the `production` target is first built by the
promotion PR (step 3). The text below is kept as history.

**Confirmed read-only 2026-12-12** (first 2026-09-20). `/Users/mu/code/absenty`
has a modified, uncommitted `Dockerfile` (` M Dockerfile`, +34/−13, mtime
`2026-09-13 16:40`) and NO other change. It is on branch `development` at
`f5e9b0f5`, which is now **25 commits behind** `origin/development` (`caea96c5`)
— a clean fast-forward whose range does not touch the Dockerfile
(`git diff HEAD origin/development -- Dockerfile` is empty). The change is **not
committed, not pushed, and on no branch**, and both `origin/development` and
`origin/production` still carry the old stage graph. It was diffed line by line
against §5 below and **matches exactly** (`grep -n '^FROM' Dockerfile`
re-verified 2026-12-12):

| §5 requires | in the worktree |
|---|---|
| `ENV BUNDLE_*` / `WORKDIR /app` stay in `base` | yes — lines 17–27, moved ABOVE the new stage |
| new `FROM base AS nodebase` | line 44 |
| node `COPY --from=node:22-bookworm-slim` + global npm pin inside `nodebase` | yes, both moved out of `base` |
| `assets` repointed | line 71 `FROM nodebase AS assets` |
| `gems` untouched | line 81 `FROM base AS gems` |
| `production` untouched → node-free | line 105 `FROM base AS production` |
| `dev` repointed | line 141 `FROM nodebase AS dev` |
| §6's self-explaining comment | lines 101–104, above the production stage |

It also carries the §5 hazard notes as comments (why `nodebase` must be
`FROM base`, why `rm -rf` in `production` was rejected).

**Consequences for execution — do not skip these:**

1. **Fast-forward first, never stash it away.** §3.0 runs `git fetch`, proves
   the incoming range does not touch the Dockerfile, then `git pull --ff-only`
   (which carries the uncommitted file across because no incoming commit touches
   it). Committing on the stale `f5e9b0f5` HEAD instead would produce a commit
   that cannot be pushed as a fast-forward. After the pull, confirm
   `git status --porcelain Dockerfile` is exactly ` M Dockerfile` and
   `git diff Dockerfile` still matches the table above.
2. **It is unreviewed as a commit.** Whether to commit this working copy or
   discard it and re-derive from §5 is an operator call (§12 Q1) — this plan's
   correction pass deliberately did not commit, push, or build anything in that
   repo.
3. **It changes nothing until it is committed and CI builds it.** The deployed
   production image predates it; the §4 baselines are all "before".

Smallest safe restructure: insert a `nodebase` stage between `base` and the two
stages that need node, and repoint them.

```
FROM ruby:3.3.12-slim-bookworm AS base
  ...apt layer...                      # unchanged
  ENV BUNDLE_* / RAILS_ENV / ...       # unchanged, STAYS in base
  WORKDIR /app                         # unchanged
  # the COPY --from=node:... and the `npm install -g` RUN are REMOVED from here

FROM base AS nodebase                  # new, ~4 lines
  COPY --from=node:22-bookworm-slim /usr/local/ /usr/local/
  RUN npm install -g npm@<pin> && npm --version

FROM nodebase AS assets                # was: FROM base
FROM base     AS gems                  # unchanged
FROM base     AS production            # unchanged -> now node-free
FROM nodebase AS dev                   # was: FROM base
```

Net diff: delete the node COPY + global-npm RUN from `base`, add a four-line
`nodebase` stage, change two `FROM base` lines to `FROM nodebase`. The
`COPY --from=assets /app/app/assets/builds` line in `production` is untouched.

### Why not just `rm -rf` the node files in the production stage

The alternative — keep `base` as-is and delete `/usr/local/bin/{node,npm,...}`
in `production` — is **rejected**, for three reasons:

1. **It hides rather than removes.** A `rm -rf` in a later layer deletes from
   the squashed filesystem, but the bytes remain in the inherited base layer:
   pull size stays inflated and the payload is recoverable from image history.
   A scanner reading the squashed filesystem goes quiet, which makes it *look*
   like a fix while the image still ships the content. That is precisely the
   failure mode this plan exists to avoid repeating.
2. **It is a hardcoded path list against another project's layout.** If the
   node image reorganises `/usr/local`, the deletion silently stops matching
   and there is no build failure to notice. The stage split fails loudly
   instead — if some stage secretly needed node, its build breaks immediately.
3. **It is dangerous adjacent.** `/usr/local` is shared with ruby itself and
   with `/usr/local/bundle`. An over-broad glob takes out the runtime.

### Hazards when splitting `base`

- Make `nodebase` **`FROM base`**, never a second `FROM ruby:3.3.12-slim-bookworm`.
  A parallel root duplicates the apt layer, the `ENV` block and `WORKDIR`, all
  of which then drift independently.
- Leave the `ENV BUNDLE_*` block in `base`. Moving it into `nodebase` silently
  strips it from `gems` and `production`.
- `dev` overrides `BUNDLE_WITHOUT=` / `BUNDLE_PATH=/bundle`. Keep that block
  after its `FROM nodebase`; `nodebase` adds nothing that conflicts.
- Build-cache shape changes: `assets` and `dev` now share a node layer that
  `production` does not. Cold build time is unchanged; a global-npm pin bump
  stops invalidating the `gems` layer, which is a small win.

## 6) Also update in the same change

- Add a short comment in the `production` stage recording that the runtime is
  deliberately node-free, and that adding `assets:precompile` (or any
  `test:prepare`-style rake path) to the runtime CMD will fail with
  `npx: not found` — by design.
- Re-evaluate the CI image-scan step. `.github/workflows/ci.yml` currently
  runs Trivy non-gating (`exit-code: '0'`, `origin/development` line 372,
  verified 2026-12-12), and part of its stated justification no longer holds
  once npm leaves the runtime layer, so the step may be able to gate again. Its
  comment (line 357) already cites by reference rather than inline — but it
  points at `security_ref: F-fec7ea4b`, which is resolved; repoint it to
  `F-fb685199` in the same pass, and keep it a pointer only.
  **Do not flip it to gating in the same change** — land the Dockerfile
  restructure first, observe one clean scan, then flip it in a follow-up so a
  newly-red CI is unambiguously attributable.

## 7) Verification

The failure mode to fear is **assets that stop serving**, not a failed build.
Check the served bytes, not the exit code and not HTTP 200 alone.

### 7.0 — What was wrong with this section, and what replaced it

Every gate below was **run on the executor host on 2026-09-20** in the form
written here. The previous version could not be: three of its four image checks
needed a container runtime that does not exist here, and the one check that
could run **could not fail**.

| old check | verdict | replacement |
|---|---|---|
| (a) `docker run … command -v node` | **cannot run** — no container runtime | **7.1** (registry, trivy) + **7.2** (running pod) |
| (b) build stages "implicitly proven" | not a check | **7.3** — an explicit floor: the dev lane must still HAVE node |
| (c) `docker image inspect --format {{.Size}}` | **cannot run** | **7.6** — registry manifest probe, compressed bytes |
| (d) bit-identical `sha256sum` of two image filesystems | **cannot run**, and this was the plan's self-declared headline signal | **7.5** — within-lane before/after, served fingerprints + in-pod bundle |
| cluster block: `port-forward svc/absenty 18080:80`, `GET /` | **cannot fail** (see below) | **7.4** — port **3000**, path **`/users/sign_in`** |

**Why the old cluster block could not fail — measured, because this is the
defect worth remembering.** `svc/absenty` exposes exactly one port,
`{name: http, port: 3000, targetPort: 3000}`; there is no port 80, so the
port-forward died with *"Service absenty does not have a service port 80"*.
Correct the port and it gets worse rather than better: `GET /` returns **HTTP
302 with a ZERO-BYTE body** (redirect to `/users/sign_in`). Both asset greps
then return **empty against a perfectly healthy pod**, and the `for` loop
written specifically to catch *"HTTP 200 with an empty body"* iterates zero
times and exits 0. **The check self-passed on no body at all.**

**The structural fix, applied to every gate below: each one carries a CONTROL
that MUST return rows in the healthy case.** An empty result is then
distinguishable from a pass — which is the entire class of defect, not just
this instance. (`docs/sops/verification-contents-not-shape.md`: *a health
signal that cannot distinguish "working" from "empty" is not a health signal*.)

**Honesty note on §7d.** The bit-identical comparison of two image filesystems
is **not restored** — it is not achievable on this host, and no substitute
(trivy included) can hash `/app/app/assets/builds` inside an arbitrary tag.
§7.5 is a genuinely different, weaker-in-scope assertion: it compares the
**running pod before** against the **running pod after**, so it is valid only
while nothing else perturbs the source tree (§11.1 freeze + premise). Report it
as that. Do not call it the old §7d.

### 7.1 — PRIMARY: the new production image carries no JS toolchain (registry)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen   # trivy is active only via this repo's .mise.toml (§4)
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
count_node_pkgs() {
  mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json \
    --severity CRITICAL "$1" | python3 -c "
import sys, json
d = json.load(sys.stdin)
ps = [p for r in d.get('Results', []) if r.get('Type') == 'node-pkg' for p in (r.get('Packages') or [])]; g = [p for p in ps if 'usr/local/lib/node_modules/' in (p.get('FilePath') or '')]; o = sorted(p.get('FilePath') for p in ps if 'usr/local/lib/node_modules/' not in (p.get('FilePath') or '')); print('$1', 'node-pkg:', len(ps), 'global-tree:', len(g), 'other:', o, 'created:', d['Metadata']['ImageConfig']['created'])"
}

count_node_pkgs ghcr.io/nachtschatt3n/absenty:production-<NEW_TS>       # EXPECT: node-pkg: 2 global-tree: 0, other == the baseline list, created after the promotion merge
count_node_pkgs ghcr.io/nachtschatt3n/absenty:production-20261214221827 # CONTROL: node-pkg: 151 global-tree: 149 (measured 2026-12-16)
count_node_pkgs ruby:3.3.12-slim-bookworm                               # NEG CONTROL: node-pkg: 0 global-tree: 0 other: []
```

- **EXPECT on `production-<NEW_TS>`, all four must hold:**
  1. `global-tree: 0`: npm's bundled tree is gone. This is the gate.
  2. `node-pkg: 2`: only the 2 manifests named in §1a remain. **Not 0.** They
     arrive through `COPY --from=gems /usr/local/bundle` and `COPY . .`, which
     the PR #123 production stage keeps (`e49ac041`, lines 105-138).
  3. `other` is exactly the baseline list:
     `['app/mobile/package.json', 'usr/local/bundle/ruby/3.3.0/gems/actiontext-8.0.5.1/package.json']`.
     A different list means the source or the gem set moved under the §11.1
     freeze. That is a STOP, not a pass.
  4. a `created` timestamp after the promotion merge. A stale timestamp means
     CI re-tagged a cached image (trap 5 in `docs/sops/self-built-image-rebuild.md`).
- **CONTROL (sensitivity), measured live 2026-12-16 with this exact block:**
  `production-20261214221827 node-pkg: 151 global-tree: 149 other: ['app/mobile/package.json', 'usr/local/bundle/ruby/3.3.0/gems/actiontext-8.0.5.1/package.json'] created: 2026-12-14T22:21:39.135433375Z`.
  This is the known-bad input for limb 1: on an image that still carries npm's
  tree, `global-tree` reads 149, and the gate fails. It also proves the probe
  can SEE node when node is there, so a `global-tree: 0` is a finding and not a
  broken query.
- **NEGATIVE CONTROL (specificity), measured live 2026-12-16:**
  `ruby:3.3.12-slim-bookworm node-pkg: 0 global-tree: 0 other: [] created: 2026-10-21T01:13:11.38470534Z`.
  The `global-tree: 0` state is reachable and is not an error artefact. This
  control cannot see the 2 manifests (that image has no app and no gems), which
  is why limbs 2 and 3 compare against the baseline list rather than against it.
- **Why `0` was the wrong EXPECT (reviewer, 2026-12-16):** the old block
  summed all node-pkg packages and expected 0. The new image reads 2, so the
  old gate would have failed a correct change and §9.2 would have rolled it
  back, unattended, in a nightly.

### 7.2 — PRIMARY: the RUNNING production container is node-free

Stronger than inspecting the image: it asserts the thing actually serving
traffic. (`kubectl exec` is read-only here and fine in a reviewed verification
step; it remains forbidden in a *premise*, which is free text that must not be
able to select an action.)

```bash
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'for b in node npm npx corepack yarn nodezzz; do
     if command -v $b >/dev/null 2>&1; then echo "PRESENT $b"; else echo "absent  $b"; fi
   done
   if [ -d /usr/local/lib/node_modules ]; then echo "PRESENT node_modules"; else echo "absent  node_modules"; fi'
```

- **EXPECT:** `absent` for `node`, `npm`, `npx`, `corepack`, `yarn` **and
  `node_modules`**. The last line is what actually tests
  `/usr/local/lib/node_modules`, npm's bundled tree. Before 2026-12-14 the
  EXPECT named it but no command tested it.
- **CONTROL (sensitivity), measured 2026-12-16 on the baseline
  `production-20261214221827` pod** (same as on `production-20261102132014`
  2026-12-14): `PRESENT node` / `PRESENT npm` / `PRESENT npx` / `PRESENT corepack`
  / **`PRESENT node_modules`**. That last line is the known-bad input. On a
  pod that still carries npm's tree, the new line prints `PRESENT`, so the
  gate can fail.
- **NEGATIVE CONTROL:** `absent nodezzz` — a binary that never existed. It
  proves the `absent` branch actually prints, so a column of `absent` lines is
  evidence and not a silently broken loop. **If `nodezzz` ever prints anything
  other than `absent`, discard the whole gate.** (The same `[ -d ]` test on
  a nonexistent `/usr/local/lib/node_moduleszzz` printed `absent` on
  2026-12-14 and 2026-12-16, so the directory test's `absent` branch prints too.)

### 7.3 — FLOOR: the DEV lane must still HAVE node

*A ceiling without a floor is a shape check* — "npm is gone" would also go
green if the stage split had broken the build stages outright. This is the limb
that separates *confined* from *destroyed*.

```bash
# SELF-CONTAINED ON PURPOSE. Every Bash call is a FRESH SHELL, so the export and
# the count_node_pkgs function defined in §7.1's block are NOT in scope here.
# Repeat them; do not assume §7.1 ran in this same shell (it did not).
# The cd is LOAD-BEARING: §9.1 step 2 leaves the shell in /Users/mu/code/absenty,
# where trivy is not active (§4).
cd /Volumes/MacOffload/code/cberg-home-nextgen
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
# Same counter as §7.1, except that `other` prints as a COUNT here: on a dev image
# it is ~750 paths (the app's own node_modules), one unreadable line.
count_node_pkgs_dev() {
  mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json \
    --severity CRITICAL "$1" | python3 -c "
import sys, json
d = json.load(sys.stdin)
ps = [p for r in d.get('Results', []) if r.get('Type') == 'node-pkg' for p in (r.get('Packages') or [])]
g = [p for p in ps if 'usr/local/lib/node_modules/' in (p.get('FilePath') or '')]
print('$1', 'node-pkg:', len(ps), 'global-tree:', len(g), 'other-count:', len(ps) - len(g), 'created:', d['Metadata']['ImageConfig']['created'])"
}

count_node_pkgs_dev ghcr.io/nachtschatt3n/absenty:development-<NEW_TS>   # EXPECT: global-tree == 149 AND node-pkg >= 800 (control 900/149 on development-20261214221317)
# (b) dev POD check, NON-BLOCKING since 2026-12-16 (see below): run it only if the
#     dev pod already runs development-<NEW_TS>; otherwise record "dev roll pending".
kubectl -n my-software-development get pods -l app.kubernetes.io/name=absenty \
  -o jsonpath='{range .items[*]}{.spec.containers[0].image} ready={.status.containerStatuses[0].ready} restarts={.status.containerStatuses[0].restartCount}{"\n"}{end}'
kubectl -n my-software-development exec deploy/absenty -c app -- sh -c \
  'command -v node && command -v npm'                                # EXPECT: both paths print
```

**Limb (a), the registry count, is the gate.** It is what separates *confined*
from *destroyed*: it reads the dev image CI built from the PR #123 tree. **Limb
(b), the dev pod, is no longer awaited in the window (2026-12-16).** The dev
`ImageUpdateAutomation` rolls on its own schedule: ImageRepository scan 10m plus
automation interval 30m, so the roll can come up to ~40 min after CI publishes.
Waiting for it was most of the old 15-min "dev soak", and it tests the `dev`
target, which keeps node by design. It does not test the node-free
`production` target, which is the only thing at risk; §7.1–§7.5 test that
directly on production. So:

- If the dev pod already runs `development-<NEW_TS>` when §7 is done, run (b).
  `ready=true restarts=0` and both `command -v` paths printing is a PASS. A
  crashlooping dev pod is a dev-lane rollback (§9.2 step 3), not a production
  rollback.
- If it does not, write `7.3b: dev roll pending` in the execution record. The
  `AbsentyPodCrashLooping` / `AbsentyPodNotReady` alerts cover the later roll,
  and the next sweep sees it.

**Limb (a) PASS = `global-tree: 149` AND `node-pkg` >= 800**, with a
`created` after the PR #123 merge. Anything else is the STOP below.

Measured 2026-12-16 08:3x CET with this exact block on the then-deployed
`development-20261214221317` (running since 2026-12-14T22:20:28Z):
`node-pkg: 900 global-tree: 149 other-count: 751 created: 2026-12-14T22:17:06.678040249Z`;
(b) earlier that day printed `/usr/local/bin/node` and `/usr/local/bin/npm`,
pod 1/1, 0 restarts. **Known-bad input, same block:** the production tag
`production-20261214221827` printed `node-pkg: 151 global-tree: 149
other-count: 2`, which fails the `>= 800` limb. So a dev image that lost the
application's `node_modules` fails, and a dev image that lost npm's tree fails
the `== 149` limb (cf. §7.1's `global-tree: 0`).

History: measured 2026-12-12 on `development-20261207165138`: **900** node-pkg packages, 149 of them under the global
`usr/local/lib/node_modules/` (2026-09-20 on `development-20260818184524`: 931;
the drop is the application's own lockfile churn, not node). That is vs 151 in production — the dev image also carries the application's own
`node_modules`). A dev image that drops toward the production number means the
`dev` target lost its node layer: **STOP**, the split is wrong.

The dev Deployment's `bundle-install` initContainer and its `rails server`
command are the loud-failure path described in §8 — a broken dev image
crash-loops the init rather than failing quietly.

### 7.4 — The served page: 200, with markup, with fingerprinted assets

```bash
# SELF-CONTAINED: starts its own port-forward with a PID and kills it at the end
# (README "Shell hygiene"); no other block relies on this forward.
cd /Volumes/MacOffload/code/cberg-home-nextgen
kubectl -n my-software-production get pods -l app.kubernetes.io/name=absenty   # 1/1, 0 restarts
P=$((20000 + RANDOM % 9999))
kubectl -n my-software-production port-forward svc/absenty $P:3000 >/dev/null 2>&1 & PF=$!   # port 3000, NOT 80
sleep 3

# `/` is a ZERO-BYTE 302 -> /users/sign_in. The page that carries assets is the sign-in page.
curl -s -o /dev/null -w 'root:    status=%{http_code} size=%{size_download}\n' http://127.0.0.1:$P/
# scratch-path rule: the executor session's OWN scratchpad, never /tmp; unset => abort
S="${SCRATCHPAD:?export SCRATCHPAD=<this session's scratchpad directory> first}"
curl -s -o "$S/signin.html" -w 'sign_in: status=%{http_code} size=%{size_download}\n' \
  http://127.0.0.1:$P/users/sign_in

PORT=$P python3 - "$S/signin.html" <<'PY'
import hashlib, os, re, subprocess, sys
base = 'http://127.0.0.1:' + os.environ['PORT']
html = open(sys.argv[1]).read()
refs = sorted(set(re.findall(r'/assets/[A-Za-z0-9._/-]+-[0-9a-f]{64}\.(?:js|css)', html)))
print('fingerprinted refs:', len(refs))          # CONTROL: must be >= 3, else the gate did not run
ok = len(refs) >= 3 and len(html) > 1000
for a in refs:
    body = subprocess.run(['curl', '-s', base + a], capture_output=True).stdout
    digest_in_url = re.search(r'-([0-9a-f]{64})\.', a).group(1)
    same = hashlib.sha256(body).hexdigest() == digest_in_url
    big  = len(body) > 1000
    html_error = body.lstrip().startswith(b'<!DOCTYPE')
    ok &= same and big and not html_error
    print(f'{a[:64]:64s} bytes={len(body):>9} sha==url:{same} html_error:{html_error}')
print('GATE', 'PASS' if ok else 'FAIL')
sys.exit(0 if ok else 1)
PY
RC=$?
kill $PF 2>/dev/null
echo "7.4 rc=$RC"
```

- **CONTROL:** `len(refs) >= 3`. Zero refs is a **FAIL**, never a pass — that
  single assertion is what the old block was missing.
- **Measured 2026-09-20 on the deployed pod:** `sign_in: status=200
  size=7785`, 3 fingerprinted refs, all three `sha==url:True`, `GATE PASS`.
  Re-measured 2026-12-12 on `production-20261102132014`: `status=200
  size=7785`, the same 3 refs. **Re-run 2026-12-14 in exactly this
  self-contained form:** `GATE PASS`, rc=0, and no port-forward left
  afterwards (`pgrep -fl "port-forward svc/absenty"` empty). **Re-run
  2026-12-16 on the baseline `production-20261214221827`:** `root: status=302
  size=0`, `sign_in: status=200 size=7785`, 3 refs (29182 / 2273728 / 1108677
  bytes), all `sha==url:True`, `GATE PASS`, rc=0, no forward left.
- **Known-bad run, 2026-12-14:** the same block with the sign-in path replaced
  by `/` (zero-byte 302) printed `fingerprinted refs: 0`, `GATE FAIL`, rc=1.
- **Known-bad run, 2026-12-12:** the same python block against the saved
  sign-in HTML with the port-forward DOWN (every asset fetch returns 0 bytes)
  prints `bytes=0 sha==url:False` for all three and `GATE FAIL`, exit 1. The
  gate can fail.
- A few hundred bytes, or a body starting with `<!DOCTYPE`, means sprockets
  failed to resolve and is serving an error page — **STOP and roll back**
  (§9.2).
- **Browser check: OPTIONAL and non-gating since 2026-12-16** (it used to be one
  of the reasons this plan needed an attended slot). The failure it guarded
  against is "a broken bundle returns 200 and renders nothing". §7.5(a) proves
  the browser receives byte-identical JS and CSS. The fingerprint is the sha256
  of the served body, and the URLs are the ones the baseline has served for
  24h+ with the bundle mounting. So a client-side mount failure cannot come from
  this change, which removes server-side files the Rails process never executes
  (§3). If a Chrome session is available to the executor, it may open the
  sign-in page and record "operator-sanctioned browser check (existing
  session)". It must never type a password. Absence of the check is not a
  failure.

### 7.5 — HEADLINE: the bundle is byte-identical across the change

Two limbs, both against the §4.5 baseline, both within the production lane:

```bash
# (a) served fingerprints -- the 64-hex IS sha256(body), verified 3/3 in §4.5.
#     SELF-CONTAINED: its own port-forward (PID), its own comparison; it does NOT
#     rely on §7.4's forward (which §7.4 kills, and which never survives a fresh shell).
P=$((20000 + RANDOM % 9999))
kubectl -n my-software-production port-forward svc/absenty $P:3000 >/dev/null 2>&1 & PF=$!
sleep 3
GOT=$(curl -s --max-time 20 http://127.0.0.1:$P/users/sign_in \
  | grep -oE '/assets/[A-Za-z0-9._/-]+-[0-9a-f]{64}\.(js|css)' | sort -u)
kill $PF 2>/dev/null
# EXPECTED = the three §4.5 URLs, sorted, one per line, as re-captured on the
# baseline production-20261214221827 (2026-12-16; identical to the pre-HEAD build's).
EXPECTED='/assets/application-43074dc7d7528f7dba38dd2cfee35b037e7c1c6aa88516cf05c3a2d57024ac54.css
/assets/application-a33158a9e255e39b51f7fe0c8fbc3f8e07fb706ca446ff8cb6e8c16c5bf1dd55.js
/assets/entrypoints/login-0c6d073f6d1eb0658138eb7bb765fffe7be4d4f07024b30450b2c92de536abe5.js'
if [ -z "$GOT" ]; then echo "7.5a FAIL: zero fingerprinted refs served (empty = the gate did not run)"
elif [ "$GOT" = "$EXPECTED" ]; then echo "7.5a PASS: $(echo "$GOT" | wc -l | tr -d ' ') refs identical to 4.5"
else echo "7.5a FAIL: served set differs from 4.5"; diff <(echo "$EXPECTED") <(echo "$GOT"); fi

# (b) the on-disk bundle inside the new pod
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'cd /app/app/assets/builds && find . -type f | sort | xargs sha256sum'
```

- **EXPECT (a):** `7.5a PASS: 3 refs identical to 4.5`. Because the
  fingerprint is the sha256 of the served body, an unchanged set is a
  byte-level identity proof of what the browser receives. **An empty result is
  a FAIL, not a match.**
- **Measured 2026-12-14 (zsh, this exact block, against the pre-HEAD pod and
  the pre-HEAD EXPECTED):** `7.5a PASS: 3 refs identical to 4.5`. **Known-bad
  runs, same day:**
  1. With the forward killed before the curl, it printed
     `7.5a FAIL: zero fingerprinted refs served`.
  2. With one EXPECTED digest altered, it printed
     `7.5a FAIL: served set differs from 4.5` plus the one-line diff.

  So both failure branches print.
- **Re-run 2026-12-16 against the baseline `production-20261214221827` pod
  with this EXPECTED:** `7.5a PASS: 3 refs identical to 4.5`; limb (b)
  printed the five §4.5 digests.
- **EXPECT (b):** the identical five digests listed in §4.5.
- **CONTROL / sensitivity evidence:** limb (b) already discriminates between
  two real builds — the dev pod's `application.js` is `99373bee…` against
  production's `f200563b…` (re-read 2026-12-16 on `development-20261214221317`:
  still `99373bee…`). It is not a check that returns "same" for
  everything.
- **A DIFFERENCE HERE IS A STOP.** This change alters the stage graph only;
  same esbuild, same inputs, same `COPY --from=assets`. A changed digest means
  something else moved — most likely a dependabot merge slipping past §11.1 —
  and the correct response is to find out what, not to accept it.

### 7.6 — CORROBORATING (not a gate on its own): the image got smaller

Re-run §4.2's registry probe against the new production tag. Expect a drop from
**366.7 MB compressed**, the §4.2 figure for the baseline
`production-20261214221827` (2026-12-16). The older 358.6 / 352.1 MB figures
were other builds and are stale. The drop is roughly the size of node's `/usr/local` tree minus
compression. Treat a *smaller* image as corroboration and a *same-or-larger*
image as a reason to re-check 7.1 — but do not pass or fail the change on this
number alone: compression flattens the delta, and layer counts move for
unrelated reasons. One such reason is specific to this change (§8): the
baseline came from the no-cache scheduled rebuild, while `production-<NEW_TS>`
comes from a push build with `cache-from: ...:buildcache`, which may reuse an
OLDER base/apt layer than the baseline carries. So the size delta mixes the
node removal with a possible base-layer difference.

### 7.7 — FLOOR: the rollout actually happened (NECESSARY, NOT SUFFICIENT)

```bash
kubectl -n my-software-production get pods -l app.kubernetes.io/name=absenty     # 1/1, 0 restarts
flux -n my-software-production get helmrelease absenty
# verify the LIVE POD's image, not the HelmRelease's Ready status:
kubectl -n my-software-production get pod -l app.kubernetes.io/name=absenty \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.spec.containers[*].image}{"\n"}{end}'
flux -n my-software-production get image policy absenty     # selected tag == <NEW_TS>
```

`rollout status` and a Ready HelmRelease both go green against the OLD
generation mid-upgrade — read the pod's image, which is why it is the last
command here rather than the first.

### 7.9 — Named instruments and contents assertions (README §4)

CONTENTS ASSERTION: the production runtime carries no JS toolchain — measured by §7.1 (node-pkg split of `production-<NEW_TS>` from the registry, expect global-tree 0, node-pkg 2, other list unchanged from the baseline, fresh `created`) and §7.2 (`command -v` in the running pod, expect `absent` for node/npm/npx/corepack and `node_modules`), compared to the `production-20261214221827` baseline (§4.4: node-pkg 151, global-tree 149, other = the 2 manifests, measured 2026-12-16; `PRESENT` incl. `node_modules`).
CONTENTS ASSERTION: the served asset bundle is unchanged — measured by §7.5 (three served fingerprints + five on-disk digests), compared to the §4.5 values re-captured on `production-20261214221827` on 2026-12-16.
CONTENTS ASSERTION: the dev lane still has node — measured by §7.3(a) (node-pkg split of `development-<NEW_TS>`, expect global-tree == 149 AND node-pkg >= 800), compared to the §7.3 value re-measured in the re-plan (node-pkg 900, global-tree 149 on `development-20261214221317`, 2026-12-16).

CONTROL: alertname AbsentyPodNotReady — must be NOT firing 15 min after the production roll (and after the dev roll if it has happened inside the window, §7.3b).
CONTROL: alertname AbsentyPodCrashLooping — must be NOT firing 15 min after the production roll (same dev caveat).
CONTROL: alertname ARCBuildRunnerScaleSetNotRegistered — must be NOT firing before each push that triggers a build (the absenty runner pool is registered).
CONTROL: metric kube_pod_status_ready — `count(kube_pod_status_ready{namespace=~"my-software-(production|development)",pod=~"absenty-.*",condition="true"} == 1)` must be 2 (one pod per lane).

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
P=$((20000 + RANDOM % 9999))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!
sleep 3
q() { curl -s --get "http://127.0.0.1:$P/api/v1/query" --data-urlencode "query=$1" \
      | python3 -c "import sys,json;print([r['value'][1] for r in json.load(sys.stdin)['data']['result']])"; }
q 'count(ALERTS{alertstate="firing",alertname=~"AbsentyPodNotReady|AbsentyPodCrashLooping|ARCBuildRunnerScaleSetNotRegistered"}) or vector(0)'   # EXPECT ['0']
q 'count(ALERTS{alertstate="firing"}) or vector(0)'      # CONTROL: >= ['1'] (the chart's always-firing heartbeat) — the query reaches Prometheus
q 'count(kube_pod_status_ready{namespace=~"my-software-(production|development)",pod=~"absenty-.*",condition="true"} == 1)'   # EXPECT ['2']
kill $PF
```

Measured 2026-12-12 (before any change): gate `['0']`, all-firing control non-zero,
ready pods `['2']`. **Re-measured 2026-12-16 07:2xZ on the baseline:** gate
`['0']`, all-firing control `['4']`, ready pods `['2']`; the same ready-pods
query against a nonexistent namespace returned `[]` (no series reads as `[]`,
never as `['0']`, so an empty result must be treated as FAIL). If ready pods
reads `['1']` while the dev pod is mid-roll to `development-<NEW_TS>` (§7.3b),
wait 5 min and query once more; a second `['1']` is a FAIL. **Known-bad run:** the identical `ALERTS{alertstate="firing",
alertname=...}` shape pointed at `EtcdLeaseRenewalErrorsHigh` (firing that day)
returned `['1']` — the gate does report a firing alert. An empty list `[]` from
the ready-pods query is a FAIL (no series), never a pass.

### 7.8 — Reporting

Quote the **finding record**, never counts from this file:
`runbooks/policy-cli.py finding list --section security --grep absenty`. Note
§1a: the live driver is F-fb685199 (or its successor on
`production-20261214221827`, once the sweep opens it); F-fec7ea4b is
`resolved` history. After §7 passes, the window agent closes neither finding
by hand. The next sweep sees the automation unsuspended (F-e5ecafdf should
clear) and re-scans the new production tag. **Do not report that this plan
resolved the security finding** (§1a). Report
the before/after from `runbooks/policy-cli.py finding show <id>`, never from
this file.

## 8) Blast radius

> **This section is about the ARTIFACT. It is not the whole blast radius — read
> §9.1 before scheduling.** The change is confined to the build graph; the
> DELIVERY path (CI on the in-cluster ARC pool, the dev auto-roll, the manual
> production gate) is where it touches other things.

- **The change is confined to the image's build graph.** No dependency version
  moves, no application code change, no database, no migration, no PVC. No other
  app consumes this image.
- **It DOES use shared infrastructure to get built.** Every image build this
  plan triggers (the `development` push, the promotion merge into `production`)
  runs on the in-cluster ARC pool: absenty `ci.yml` jobs at lines 110, 145 and
  259 are `runs-on: absenty-build-k8s` (verified on `origin/production` and
  `origin/development` 2026-12-12), i.e. `autoscalingrunnerset/absenty-build-k8s`
  in namespace `arc-build` (min 0 / max 1 runner), whose egress is
  `ciliumnetworkpolicy/absenty-build-egress`. A CNP change or a node reboot
  during the window kills or blocks the build mid-flight (§11.2). The pool has
  ONE runner, so this plan's builds also queue behind any other absenty build.
- **The dev lane keeps node deliberately** — the `dev` target still builds from
  `nodebase`. The development HelmRelease overrides the command
  (`bundle install` initContainer, then `bin/rails db:prepare && rails server`),
  so a broken dev image shows up as a crashlooping init, not as a silent asset
  problem. The **development** ImageUpdateAutomation is NOT suspended (live
  2026-12-12: `suspend=[]`), so the dev lane auto-rolls after the Dockerfile
  push with nobody acting.
- **The new production tag is a CACHED build; the baseline was not.** absenty
  `ci.yml` `build_and_push` (origin/production line 203, also at `e49ac041`)
  uses `cache-from: type=registry,ref=${{ env.IMAGE }}:buildcache` with no
  `no-cache`, while the baseline `production-20261214221827` came from the
  no-cache `scheduled_rebuild` job (run event `schedule`, 2026-12-14T22:12Z;
  ci.yml line 311 `no-cache: true`). So `production-<NEW_TS>` may reuse an
  OLDER base/apt layer than the baseline. That affects §7.6 (size) and the
  debian share of the security findings (they may read worse right after the
  roll, until the next Monday no-cache rebuild). It does NOT affect §7.5:
  the bundle comes from the `assets` stage of the same source, and §7.5
  compares bytes. Do not read a debian-share change as caused by the stage
  split.
- **The realistic failure is a build break** (loud, caught in CI before any tag
  is published) or **assets that resolve differently at runtime** (quiet — §7 is
  built to catch it).
- Because CI publishes only from a branch push (plus the Monday rebuild), a bad
  restructure is contained to the `development` lane until the promotion PR is
  merged. The production target is first built, unpublished, by the promotion
  PR's validation job, and only then published and hand-rolled. The in-window
  dev-lane soak was dropped 2026-12-16 (§7.3b): it tested the `dev` target,
  which keeps node, not the node-free `production` target.

## 9) Sequencing, blast radius, and rollback

### 9.0 — Live state of both automations (measured 2026-12-16)

| | `my-software-development` | `my-software-production` |
|---|---|---|
| `Ready` | True | True |
| `.spec.suspend` | unset — **auto-rolls** | **`true`**, committed in git (`6194c9f11`, 2026-09-20) |
| deployed tag (2026-12-16) | `development-20261214221317` (== ImagePolicy latest) | `production-20261214221827` (== ImagePolicy latest; hand-pinned by `6c23393ab`) |
| deployed tag when this plan runs | the then-current `development-<ts>` (auto-rolled) | `production-20261214221827` (premise `artifact-under-test-is-unchanged`) |

A suspended automation still reports `Ready=True`; read `.spec.suspend`, not
`Ready`. The production suspend was committed for the 2026-09-20 dependabot
drain and extended by an operator note in the manifest ("REVISIT ~2026-11-10";
that date is past and nobody revisited it — the open finding F-e5ecafdf is the
sweep saying so). The policy is `^production-(?P<ts>\d{14})$`, numerical
ascending; the ImageRepository scans every 10m; the automation interval is 30m
and pushes to `main` of this repo via setter markers on `helmrelease.yaml`.
**The DEV automation pushes to `main` too** (it rolls the dev lane after step 2,
possibly mid-window): `git pull --rebase` before every push in this repo.

### 9.1 — Sequencing, and the production gate

**The manual gate is ALREADY ON** (`suspend: true` in
`kubernetes/apps/my-software-production/absenty/app/image-automation.yaml`,
line 54; premise `production-image-automation-is-gated`). While it is on,
merging the promotion PR publishes a new `production-<ts>` tag but does NOT
roll production; production moves only through the hand-bump commit in step 3.
That is what makes a `git revert` of that commit a complete production rollback.

**Time stops (so an overrun ends in a safe resting state, never half-rolled):**

- **Before step 2:** start step 2 only if >= 55 min of the window remain.
  Merging PR #123 moves `origin/development`, so after it the
  `development-source-is-unchanged` premise fails on any later run. Do not
  begin what cannot be finished. Stopping here changes nothing; the plan stays
  runnable for the next nightly.
- **Safe resting states after step 2:** (a) PR #123 merged, promotion not
  merged; (b) promotion merged and `production-<NEW_TS>` published, tag not
  bumped. In both, production still runs the baseline and the gate is on. If
  the window ends in either state, stop, record it, and flag the plan for a
  re-plan (the SHA premises have moved by design).
- **Before the step-3 tag bump:** push it only if >= 15 min remain (roll +
  §7 + a possible revert). A pushed tag bump is never left unverified: either
  §7 completes, or the bump is reverted (§9.2 step 1) before the window closes.

Order inside the window:

1. §3 pre-checks (incl. §3.0: PR #123 OPEN/MERGEABLE/CLEAN at `e49ac041`, checks
   green), all six premises PASS, §4.5 re-run unchanged, §7.4 `GATE PASS` on
   the baseline.
2. **Dev lane.** Merge PR #123 (merge commit, same as the repo's history):
   `cd /Users/mu/code/absenty && gh pr merge 123 --merge --match-head-commit e49ac0411cb6bf7616c854cbcad6eb305392f1b4`.
   `--match-head-commit` refuses the merge if the head moved after the premise
   read. The push to `development` runs ci.yml `build_and_push` (target `dev`)
   on `absenty-build-k8s` and publishes `development-<NEW_TS>`. Wait for THAT
   run, selected by workflow AND merge commit (a push also starts 'Quality
   Checks' in the same second, and `--limit 1` alone can return the previous
   push's green run):
   ```bash
   MERGE_SHA=$(gh pr view 123 -R nachtschatt3n/Absenty --json mergeCommit --jq .mergeCommit.oid)
   RUN=""; for i in $(seq 1 8); do RUN=$(gh run list -R nachtschatt3n/Absenty --workflow ci.yml --branch development --event push --commit "$MERGE_SHA" --limit 1 --json databaseId --jq '.[0].databaseId'); [ -n "$RUN" ] && break; sleep 15; done
   [ -n "$RUN" ] || { echo "STOP: no ci.yml run registered for $MERGE_SHA after 2 min"; exit 1; }
   gh run watch "$RUN" -R nachtschatt3n/Absenty --exit-status && echo "BUILD PASS run=$RUN"
   ```
   PASS = last line `BUILD PASS run=<id>`. Verified live 2026-12-16 (review
   round 2): `--commit caea96c5…` returns the CI run 41547699526; an all-zero
   SHA returns an empty string (negative control -> STOP, never a false
   pass). A failed build is a STOP with nothing deployed (§9.2 step 3). Run §7.3(a) on the new dev tag. Do NOT wait for the
   dev auto-roll (§7.3b).
3. **Promotion and production roll.**
   - Open the promotion PR in the repo's own shape (PR #95 is the precedent:
     head `development`, base `production`):
     `gh pr create --base production --head development --title "Promote development to production: node-free production runtime (#123)" --body "Maintenance plan absenty-drop-npm-runtime §9.1 step 3. security_ref F-fb685199."`
     Its CI `build (validate only, no push)` builds the **production** target
     (ci.yml selects `BUILD_TARGET=production` for base `production`), so the
     node-free stage is proven to build before anything is published. Wait for
     its checks to pass (`gh pr checks <n> --watch --fail-fast`). Any failure
     is a STOP in safe resting state (a); close the PR.
   - Merge it (`gh pr merge <n> --merge`). The push to `production` runs
     `build_and_push` (target `production`) and publishes
     `production-<NEW_TS>`. Production does NOT roll (gate on). Wait for
     that build with the same selection block as step 2, using
     `MERGE_SHA=$(gh pr view <n> -R nachtschatt3n/Absenty --json mergeCommit --jq .mergeCommit.oid)`
     and `--branch production`; PASS = `BUILD PASS run=<id>`. A failed or
     unregistered build is a STOP in safe resting state (b). Only then read
     `<NEW_TS>` from the registry or the ImagePolicy
     (`kubectl get imagepolicy -n my-software-production absenty -o jsonpath='{.status.latestRef.tag}'`).
     It must be newer than `production-20261214221827`, and its `created` must
     be after the merge (§7.1).
   - Hand-bump, in this repo (dry-tested 2026-12-16 on a scratch copy with
     `<NEW_TS>`=`20261220000000`; the diff is exactly line 32
     `tag: production-20261214221827 #` -> `tag: production-20261220000000 #`,
     and the inverse sed restored the file byte-identical):

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
NEW=production-<NEW_TS>
sed -i '' "s/tag: production-20261214221827 # /tag: $NEW # /" kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml
git diff --stat kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml   # 1 file, 1 insertion, 1 deletion
git commit --only kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml \
  -m "fix(absenty): roll production to node-free runtime $NEW (absenty-drop-npm-runtime)"
git log -1 --format=%s     # must be YOUR subject before pushing
git pull --rebase && git push
TAGBUMP_SHA=$(git log -1 --format=%H --grep="absenty-drop-npm-runtime" -- kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml)
```

   Then run §7.1–§7.7 and §7.9. Any failure: §9.2 step 1.
4. **Lift the gate — this is what closes F-e5ecafdf.** Only after §7 passes, as
   its OWN commit in this repo, delete the `suspend: true` line (dry-tested
   2026-12-16 on a scratch copy; the diff is exactly `54d53 <   suspend: true`):

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
sed -i '' '/^  suspend: true$/d' kubernetes/apps/my-software-production/absenty/app/image-automation.yaml
git diff kubernetes/apps/my-software-production/absenty/app/image-automation.yaml   # one '-  suspend: true' line
git commit --only kubernetes/apps/my-software-production/absenty/app/image-automation.yaml \
  -m "fix(absenty): lift production image-automation suspend after npm-runtime verification"
git log -1 --format=%s     # must be YOUR subject before pushing
git pull --rebase && git push
kubectl get imageupdateautomation -n my-software-production absenty-image-updates \
  -o jsonpath='suspend=[{.spec.suspend}]{"\n"}'     # expect: suspend=[]  (before the lift: suspend=[true], read 2026-12-16)
```

   The now-stale SUSPENDED/REVISIT comment block above it is left for a
   follow-up tidy. Keeping this commit at one line keeps its revert exact.
   After the lift, the policy's latest tag is the one production runs
   (`production-<NEW_TS>`), so nothing unexpected rolls. Any later merge into
   `production` rolls unattended again, which is the pre-2026-09-20 normal.

### 9.2 — Rollback

**Triggers:** §7.1 `global-tree` != 0, or the `other` list differs from the
baseline list, or a stale `created` (NOT `node-pkg` != 0: a correct image
reads `node-pkg: 2`, §7.1); §7.2 any `PRESENT`;
§7.4 `GATE FAIL`; §7.5 any difference; §7.7 pod not 1/1, restarts, or the wrong
image; §7.9 an Absenty alert firing or ready pods != 2 after the one re-query.

**Why it is simple.** The production roll is ONE commit in this repo (the
step-3 tag bump). While the gate is on, nothing else writes that line, so
reverting the commit puts production back on the soaked baseline and it stays
there. Nothing in this plan is forward-only: no schema migration (`db/` is not
touched), no PVC, no data write. The baseline image stays in the registry
(`production-20261214221827`, verified pullable from the registry 2026-12-16).

1. **Production (this repo), the only urgent step:**

```bash
# SELF-CONTAINED: every Bash call is a fresh shell (§7.3), so nothing from §9.1
# (TAGBUMP_SHA included) is in scope here. Both SHAs are looked up from git.
cd /Volumes/MacOffload/code/cberg-home-nextgen
git pull --rebase
HR=kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml
IUA=kubernetes/apps/my-software-production/absenty/app/image-automation.yaml
# Anchored on the §9.1 subjects, so a git-generated 'Revert "fix(absenty): ..."'
# subject is never picked up.
TAGBUMP_SHA=$(git log -1 --format=%H --grep='^fix(absenty): roll production to node-free runtime' -- "$HR")
LIFT_SHA=$(git log -1 --format=%H --grep='^fix(absenty): lift production image-automation suspend after npm-runtime verification' -- "$IUA")
echo "TAGBUMP_SHA=[$TAGBUMP_SHA] LIFT_SHA=[$LIFT_SHA]"
if grep -q 'tag: production-20261214221827 # ' "$HR"; then
  echo 'STOP: pin is already production-20261214221827 (nothing to revert); verify the live pod only'
elif [ -z "$TAGBUMP_SHA" ]; then
  echo 'STOP: tag-bump commit not found'
elif [ -z "$LIFT_SHA" ]; then
  # Step 4 has NOT landed: the gate is still on, so revert the tag bump only.
  git revert --no-edit "$TAGBUMP_SHA"
else
  # Step 4 HAS landed: the automation is live. Stop it in the cluster FIRST, so it
  # cannot rewrite the pin between the push and the kustomize apply. Then revert
  # both in ONE commit, so the gate comes back on in the same Flux apply that
  # restores the tag. The reverted manifest reconciles spec.suspend to true anyway.
  flux suspend image update absenty-image-updates -n my-software-production
  git revert --no-commit "$LIFT_SHA" "$TAGBUMP_SHA" \
    && git commit -m "revert(absenty): back to production-20261214221827, gate on (absenty-drop-npm-runtime rollback)"
fi
git log -1 --format=%s && git show --stat HEAD   # only helmrelease.yaml (+ image-automation.yaml)
case "$(git log -1 --format=%s)" in
  [Rr]evert*) git push ;;
  *) echo 'NOT PUSHING: HEAD is not the rollback revert' ;;
esac
```

   **Dry-tested 2026-12-16 in a scratch git repo** holding copies of the two
   live files and the §9.1 commit subjects (`flux suspend` echoed, not run):
   - nothing landed: `STOP: pin is already production-20261214221827 ...`,
     then `NOT PUSHING`;
   - tag bump only: `LIFT_SHA=[]`, git's `Revert "fix(absenty): roll production ..."`
     commit, and the tree is identical to the pre-bump base
     (`git diff --stat <base> HEAD` empty);
   - tag bump + lift: both SHAs found, ONE commit
     `revert(absenty): back to production-20261214221827, gate on ...` with
     2 files changed, 2 insertions(+), 1 deletion(-), tree identical to the base;
   - re-run after a rollback: `STOP: pin is already ...`, no second revert.
   The old form (`git revert --no-edit "$TAGBUMP_SHA"` with the variable unset)
   gave `fatal: bad revision ''`, rc=128 (reviewer, 2026-12-16). Neither
   subject matches any commit in this repo today (`git log --grep`, both
   empty), so the lookup cannot pick up an older commit.

   Verify against the **live pod**, not the HelmRelease's Ready status:
   `kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty -o jsonpath='{range .items[*]}{.spec.containers[0].image} ready={.status.containerStatuses[0].ready} restarts={.status.containerStatuses[0].restartCount}{"\n"}{end}'`
   must print exactly one line, `ghcr.io/nachtschatt3n/absenty:production-20261214221827 ready=true restarts=0`.
   Also check `kubectl get imageupdateautomation -n my-software-production absenty-image-updates -o jsonpath='suspend=[{.spec.suspend}]'`
   reads `suspend=[true]`. Then run §7.4 (expect `GATE PASS`) and §7.5 (expect
   PASS against §4.5): the rollback is proven by the same contents gates. This
   is never `production-20261102132014`, the retired rebaseline plan's own
   rollback target.
   The `flux suspend` in the step-4-landed branch is cluster-only drift; the
   reverted manifest reconciles it back to `true` anyway. If the automation
   has ALREADY written a commit between step 4 and the rollback (a newer
   `production-<ts>` pin), the grep guard does not see it: the revert then
   conflicts or leaves that pin. STOP and revert the automation's commit too,
   in the same commit.
2. **Source (absenty repo), same window if time allows, else a follow-up
   issue.** This is not urgent while the gate is on, because nothing rolls
   production from source. But it must happen before anyone lifts the gate:
   `git revert -m 1 <promotion merge sha>` on `production` and push. CI
   republishes from the reverted tree. The policy is numerical-ascending on the
   build timestamp, so that rebuild is newer than `production-<NEW_TS>` and
   would be the one selected once the gate is lifted.
3. **Dev lane (before or after promotion):** `git revert -m 1 <PR #123 merge sha>`
   on `development`, push; CI publishes a replacement dev tag and the dev
   automation rolls it. Needed only if the dev lane itself is broken (§7.3) or
   step 2 above was done. A failed dev BUILD in step 2 needs no revert of
   anything deployed: nothing was published.

## 10) Risk, duration and execution class

- **risk: low.** No version moves — a stage-graph refactor that removes files
  from one layer. The residual uncertainty is the sprockets live-compile path
  (§3, second subtlety), which §7.4 and §7.5 exercise end-to-end against the
  running pod. Interruption: one Recreate roll of the production pod (~1 min),
  plus the same on rollback.
- **The headline signal is conditional.** §7.5 is a within-lane before/after
  comparison of the served fingerprints and the in-pod bundle, valid only while
  the source tree is otherwise unchanged — enforced by the two SHA premises, the
  PR-head premise, and the same-source baseline `production-20261214221827`.
  State it that way in the report; do not call it
  "bit-identical image filesystems" (old §7d, not runnable on this host).
- **est_duration_min: 65** (was 90). Built from measured CI times: PR CI 6.4
  min (PR #123, 2026-12-14; validate build 4m33s), no-cache push build 9.9 min
  (scheduled production rebuild, 2026-12-14). The breakdown: ~7 §3 pre-checks +
  premises + §4.5/§7.4 re-run; ~11 merge #123 + dev push build + §7.3(a); ~8
  promotion PR + its production-target validation build; ~9 merge + production
  push build; ~6 tag bump + Flux roll; ~8 §7.1–§7.9; ~3 step 4; ~5 slack for ARC
  runner scale-up from 0 (max 1 runner, so builds queue). The 25 minutes
  removed are the in-window dev auto-roll wait (§7.3b) and the human browser
  check (§7.4). The §9.1 time stops bound an overrun.
- **Execution class: derives AUTO-NIGHT** (`capability_change: false`,
  `rollback_class: git-revert`; snapshot 2026-12-16 08:05:
  `maintenance-plan.json` lists it AUTO-NIGHT, `weekend_attended: false`). **Re-
  assessed 2026-12-16 under the 2026-12-14 operator policy: nothing in this plan
  needs a human, so it is NOT kept attended.** It now goes to the nightly.
  The three 2026-12-14 reasons for an attended slot no longer hold:
  1. *est 90 exceeded the nightly budget.* Now 65, which is within the 70
     schedulable minutes. The SD-11 refusal `est_duration_min 90 exceeds the
     nightly budget 70` in the snapshot goes away with the new figure.
  2. *§7.4 browser check needed a human.* It is now optional and non-gating:
     §7.5 byte identity already covers the failure it guarded against. The
     operator's standing permission (2026-09-26) also lets the executor do a
     browser check itself.
  3. *§12 Q1 was an open operator decision.* It was answered on 2026-12-14
     (PR #123).

  Checked against the concrete reasons that WOULD keep it human-gated, none
  applies:
  - Data loss: no DB, PVC or migration.
  - Manual operator step: none. The PR merges are agent `gh` calls on our own
    repo, with no branch protection or required review (`protected: false` on
    both branches, read 2026-12-16).
  - New permissions, exposure or write powers: none. The image loses files;
    lifting the suspend restores the pre-2026-09-20 behaviour.
  - Core cluster layer change: none.

  The rollback is a `git revert` of one tag-bump commit, back to a baseline
  that has soaked 24h (§9.2). No `autonomy_override` is set. SD-10
  pre-approval then needs only a `ready-for-go` review and a runnable status
  from the reviewer.
- **Earliest slot: the nightly of 2026-12-18.** The 2026-12-17 nightly starts at
  02:30Z, before the soak premise can pass at 02:38:17Z. Any weekday works
  (§11.1). `window:` stays `null`; the window agent assigns it.

## 11) Interference surface

### 11.1 — PRE-CHECK: freeze the dependabot queue, and know the Monday rebuild

**MEASURED 2026-12-12: 31 open PRs against `production`, all from dependabot;
0 against `development`. Re-measured 2026-12-16: 31 against `production`, 1
against `development` (#123, this plan's own change).** They include **#119, ruby `3.3.12-slim-bookworm` →
`4.0.10-slim-bookworm`**, which rewrites the `base` stage this plan
restructures (and is a major Ruby bump in its own right).

```bash
cd /Users/mu/code/absenty
gh pr list --base production --state open --limit 100 --json number --jq 'length'      # 2026-12-12: 31
gh pr list --base production --state open --limit 100 --json number,author \
  --jq '[.[] | select(.author.login=="app/dependabot")] | length'                      # 2026-12-12: 31
#  CONTROL — the query discriminates by base branch:
gh pr list --base development --state open --limit 100 --json number --jq 'length'     # 2026-12-16: 1 (#123 only)
```

(`gh pr list` uses GraphQL; on 2026-12-12 the shared REST core budget was at 0
while these still answered. Pass `--limit 100`: the default of 30 silently
truncated a 31-PR queue to 30.)

**Freeze: merge none of them from the rebaseline roll (`6c23393ab`, 2026-12-16) until §9.1 step 4 has landed.**
Any merge changes the source under §7.5, and with the production gate on it
would not even roll — it would silently sit in the next promotion. The freeze
is not advisory: `production-source-is-unchanged` and
`development-source-is-unchanged` fail CLOSED on any merge into either branch
(after `git fetch`), and `plan-premises.py` then refuses execution. Re-baseline
with a fresh same-source roll shaped like the retired `absenty-production-rebaseline`
(see `git show d4543a586^:runbooks/maintenance/plans/absenty-production-rebaseline.md`)
plus a §2.0 re-plan; never relax the SHA. Sequence #119 AFTER this plan, as its own change
with its own re-baselined §4.5.

**The weekly scheduled rebuild moves tags, not source.** absenty `ci.yml` has
`schedule: cron "0 5 * * 1"` (commit `52dbd130`, plus `workflow_dispatch`): a
no-cache rebuild of BOTH branches every Monday (GitHub delays scheduled runs:
observed landing 13:00–17:00 UTC, and on 2026-12-14 at 22:12–22:22 UTC, which
produced `production-20261214221827`, this plan's baseline), publishing new `production-<ts>` and
`development-<ts>` tags from unchanged source. Consequences:

- It does NOT invalidate §7.5 (same source, same lockfile) and does NOT fail
  the SHA premises. With the production gate on, it does not roll production.
- It DOES change tags: the dev automation (unsuspended) rolls the dev lane to
  the Monday build, and the ImagePolicy's latest production tag moves. A no-cache
  rebuild also re-pulls the floating `node:22-bookworm-slim` and the ruby base,
  so a Monday build is not guaranteed byte-identical in its node layer.
- **Any weekday is fine for the nightly** (the "not a Monday" rule is dropped
  2026-12-16). The nightly runs ~02:30–04:00 UTC, before Monday's 05:00 UTC
  cron, and every observed scheduled run landed between 13:00 and 22:22 UTC.
  The one real hazard is a scheduled run still IN FLIGHT. It would hold the
  single ARC runner and delay this plan's builds. So the §3 pre-check runs
  `gh run list --workflow ci.yml --event schedule --limit 1 --json status --jq '.[0].status'`
  (2026-12-16: `completed`) and does not start step 2 unless it reads
  `completed`. If a Monday rebuild lands between now and the window,
  production stays pinned to `production-20261214221827` (§4.5 stays valid;
  the premise holds), the ImagePolicy's latest moves ahead of the pin (expected,
  no re-baseline), and the dev lane rolls to the new dev tag (re-read the dev
  tag for §4.2/§7.3).

### 11.2 — Other plans

- **`conflicts_with`** is the frontmatter list, and each entry carries its
  `# why` there. As of 2026-12-16 it has 9 entries: talos-linux-1.14.6,
  etcd-timeouts-5000-500, app-template-5.4.0, longhorn-priority-class-critical,
  longhorn-1.13.0, flux-oci-chart-sources, talos-power-tuning-ab,
  flux-reconciler-impersonation and helm-drift-detection. All 9 files exist.
  The first 8 list this plan back. Changes on 2026-12-16:
  - Dropped `absenty-production-rebaseline`: executed and retired.
  - Added `helm-drift-detection` (vetted, slotted sat-attended 2026-12-19).
    Its P1 gives `helmrelease/absenty` a new generation and gates on "no Helm
    upgrade" (§3.0.0 steps 6/8). This plan's step-3 tag bump IS a Helm upgrade
    of the same object, so that gate cannot be judged while this roll is in
    flight. Until today the pair was covered only by its entry
    `absenty-production-rebaseline` (a dead ref since `d4543a586`). Its file
    does not list this plan back yet. That is a repo correction for its owner,
    not an edit made here.
  - Already pruned earlier: `cilium-1.20.5` (executed) and
    `kube-prometheus-stack-94.7.1`. The latter is only a "both read Prometheus"
    overlap under the 2026-12-14 rule, so it is in `touches.shared:
    [monitoring]`, not a conflict. Windows are serial, so §7.9 is not judged
    while Prometheus restarts.
- **Do not co-schedule with any other absenty change** — including the open
  chart finding F-08398bf3 (absenty chart 5.3.0 → 5.4.0) or a dependency batch
  — same reason as §11.1. Land this plan first.
- No shared datastore, no Gateway/routing change, no reboot.

## 12) Open questions for the operator

1. **ANSWERED 2026-12-14: commit it.** Committed unchanged as absenty PR #123
   (branch `build/node-free-production-runtime`, unmerged); worktree cleaned.
   Original question: **The uncommitted Dockerfile (§5a).** It matches §5 exactly and is dated to
   the deferred 2026-09-13 window. Commit that working copy as-is at execution
   time (after §3.0's fast-forward), or discard it and re-derive from §5 so the
   change has a clean, reviewed provenance? Needed before §9.1 step 2.
2. **The manual gate (§9.1)** — ANSWERED: the gate is committed
   (`6194c9f11`) and still live. §9.1 step 4 lifts it after §7 passes.
3. **Dependabot (§11.1)** — ANSWERED for this plan: freeze all 31 for the
   window, #119 (ruby 4.0) strictly after. The SHA premises enforce it.

## Refinement log

- **2026-12-16, second pass (reviewer corrections applied, status stays
  draft).** Every change was verified read-only first (trivy 0.77.0 against
  the registry, `git show` on absenty `e49ac041` and `origin/production`,
  `gh run list`, `finding list`, and a scratch-repo dry run of the rollback).
  - **§7.1 EXPECT was wrong (blocking).** The new image reads `node-pkg: 2`,
    not 0. `app/mobile/package.json` (`COPY . .`) and the actiontext gem's
    `package.json` (`COPY --from=gems`) stay. The counter now splits
    `global-tree` / `other`. EXPECT is `global-tree: 0`, `node-pkg: 2`, `other`
    == the baseline list, and a fresh `created`. The same counter is used in
    §4.4. §7.3 uses a count-only variant. The §7.9 assertions and the §9.2
    trigger were changed to match. The live baseline output is pasted in §4.4
    and §7.1.
  - **conflicts_with += helm-drift-detection (blocking).** Reason: same
    `helmrelease/absenty`, and its P1 no-Helm-upgrade gate (§11.2). Mirroring
    it in `helm-drift-detection.md` is left to that plan's owner.
  - **§9.2 step 1 is self-contained (blocking).** It looks up both SHAs from
    git by anchored subject, branches on whether step 4 landed, runs
    `flux suspend` BEFORE the push when it has, and guards both the
    already-rolled-back case and the push. The block was dry-tested in all
    four cases.
  - **trivy blocks `cd` into this repo first.** trivy is 0.77.0, not 0.70.0, and
    it is active only through this repo's `.mise.toml`.
  - **§7.3(a) EXPECT is numeric:** `global-tree == 149` AND `node-pkg >= 800`.
    The production tag is the known-bad input (151).
  - **§1/§1a/§7.8:** this plan does not clear the security finding; the
    split lives on the finding record only.
  - **§8/§7.6:** the push build is cached and the baseline was a no-cache
    build, so the base/apt layers may differ. This touches §7.6 and the
    debian share of the findings, not §7.5.

- **2026-12-16 (re-plan in place after the rebaseline executed).** This is the
  §2.0 re-plan. Every value below was measured read-only on 2026-12-16 between
  07:08 and 07:30Z: cluster get/exec, registry, trivy, Prometheus via
  port-forward, `gh`, and `git ls-remote` without fetch. Nothing was written to
  the cluster or to the absenty repo.
  - **Baseline filled.** `<BASELINE_TAG>` = `production-20261214221827` in the
    premise, §4.2, §4.4, §7.1, §7.6, §7.9, §9.0 and §9.1/§9.2.
  - **§4.5 re-captured.** Identical to the old values (3 fingerprints, 5
    digests), so §7.5 EXPECTED is unchanged but now measured on the real
    baseline. Other re-measured values: §4.2 366.7 MB, §4.4 151 node-pkg, §7.3
    dev 900 on `development-20261214221317`.
  - **Dependency on the retired plan replaced by a time gate.**
    `depends_on: [absenty-production-rebaseline]` (retired, would read as
    `dead-depends-on`) became the premise `baseline-pod-soaked-24h-clean`. It
    FAILS before 2026-12-17T02:38:17Z and on a restart, a not-ready pod, a
    second pod or a recreated pod (live FAIL and a forced-PASS control are
    recorded in its `why`). The matching `conflicts_with` entry was dropped.
  - **New premise** `pr-123-head-is-the-reviewed-commit` (`e49ac041`).
  - **IUA premise tightened** to `suspend=[true]`: the rollback relies on the
    gate being on.
  - **§3.0 rewritten for PR #123.** It checks state, checks, scope,
    `production..development` = 0, and that no weekly rebuild is in flight.
  - **§9 re-sequenced.** The promotion PR's production-target validation build
    comes before publish. Time stops are added. The rollback is a `git revert`
    of the one tag-bump commit, combined with the step-4 revert if that has
    landed.
  - **Execution class re-assessed (§10).** It is AUTO-NIGHT, with nothing that
    needs a human. Estimate 90 -> 65 (no in-window dev auto-roll wait, browser
    check non-gating). Earliest is the 2026-12-18 nightly; "not a Monday" is
    dropped.
  - **finding_refs.** F-856e1ff1 (resolved) was replaced by F-17c22fd6, the
    finding on the current dev tag. F-fb685199 was last seen before the roll; its
    successor on the baseline tag gets added once the sweep opens it.
  - **status draft, window null.** No `review:`; this goes back to the
    reviewer.

- **2026-12-14 (operator answer to §12 Q1).** Dockerfile committed unchanged as
  absenty PR #123 against `development` (not merged); worktree fast-forwarded to
  `caea96c5` and clean. §3.0 marked superseded, execution step 2 now merges PR #123.
  The `development-source-is-unchanged` premise still holds until that merge.

- **2026-12-14 (reviewer corrections applied).** All changes below were
  verified live first.
  - **§2.0 split** into its own plan, `absenty-production-rebaseline` (nightly,
    risk low, finding_refs [F-fb685199]), and this plan now has
    `depends_on: [absenty-production-rebaseline]`.
  - **The Monday rebuild had not published at 08:20Z** (the registry newest was
    still `production-20261207164738`), and the §4.5 re-capture needs the roll
    first. So instead of a fixed tag, every `production-20261207164738` became
    `<BASELINE_TAG>`, and the premise fails closed until the §2.0 re-plan fills
    it in, all in one edit.
  - **§7.2** now actually tests `node_modules`; the control prints `PRESENT` on
    the live pod.
  - **§7.4 and §7.5(a)** are self-contained (own forward + PID + kill).
    §7.5(a) treats an empty result as FAIL, and known-bad runs were recorded.
  - **§7.6** no longer uses the stale 352.1 MB figure.
  - **finding_refs** gained F-856e1ff1.
  - **§2 Dockerfile line numbers** corrected (npm RUN is line 39).
  - **conflicts_with** gained `app-template-5.4.0` (that plan already lists
    this one).
  - **Slot note:** realistically sun-attended 2027-01-03.
- **2026-12-12 (reviewer corrections applied).** Premises re-baselined: the
  tag fence `no-newer-production-tag-has-been-published` was replaced by two
  source-SHA fences (it was unsatisfiable under the weekly rebuild);
  `artifact-under-test-is-unchanged` now expects the §2.0 tag and fails until
  §2.0 lands. The reviewer's suggested `gh api …/commits/production` form was
  NOT used: `plan-premises.py` refuses `gh` (not on its allowlist), so the
  fences read the local remote-tracking refs and §3.0 fetches first. Added
  §2.0, §3.0 fast-forward, `finding_refs`, `security_ref: F-fb685199`,
  `arc-build` touches and `conflicts_with`; reset `status: draft` / `window:
  null`; §12 Q4 dropped (live driver exists).
- **2026-09-20 — blocked by design.** The operator chose to drain the
  dependabot queue rather than freeze it: "the dependabot PRs should also be
  executed if they're not breaking anything". Non-breaking PRs (#42, #54, #63,
  #64, #65, #66, #68 — patch/minor, each re-classified at merge time) were
  merged into `production`, CI published `production-20260920181830`, and the
  then tag-fence premise failed, correctly blocking execution. Both
  `image-automation.yaml` files were suspended for the drain (`6194c9f11`);
  development was unsuspended again later, production was not.
- **2026-09-20 — unscheduled from sun-attended:2026-09-20.** That window ran
  but did not execute the plan: no container runtime on the executor host
  (killed old §4 and §7d), and the one runnable cluster check could not fail
  (`svc/absenty` has no port 80; `/` is a zero-byte 302). The old §9 claim that
  the automation was `Ready=False` was stale and inverted. Engineering and
  autonomy gate were fine (eligible, 2/2 clean supervised runs). Not re-slotted
  into sun-attended:2026-09-27, which talos-1.14.0 held exclusively.
- **2026-09-13 — deferred.** The window fired from the per-window cron with no
  operator present; class AUTO-NIGHT and the premise passed, but category
  `image/AUTO-NIGHT` had 1 of the 2 clean supervised runs
  `first_runs_supervised` requires, and `supervised` is recorded, never
  inferred from a slot named "attended". The worktree Dockerfile is dated to
  this window.
- **2026-09-06 — vetted.** Premise checked against the live cluster: npm 12.0.2
  and node present at /usr/local/bin in the running production container;
  Dockerfile line 39 installed npm in `base` and line 84 was
  `FROM base AS production`. Originally slotted sun-attended:2026-09-20, not
  sat-attended:2026-09-19 (that slot already held a 45-min plan and would have
  run over time).
