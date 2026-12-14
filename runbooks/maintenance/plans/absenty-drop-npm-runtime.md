---
plan_id: absenty-drop-npm-runtime
component: absenty
pr: null                              # self-owned image; no upstream PR
kind: image
current: "node + npm installed in the Dockerfile `base` stage, inherited by `production`"
target: "node + npm confined to the build stages (`assets`, `dev`); `production` runtime is node-free"
update_type: refactor                 # Dockerfile stage restructure, no dependency version moves
risk: low
est_duration_min: 90   # Raised from 60 on 2026-09-20 (no local docker build on the
                       # executor host; freeze + suspend sequencing). Does NOT fit
                       # nightly or sat-attended (70-min schedulable budget each);
                       # only sun-attended (180). See §10.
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
depends_on: [absenty-production-rebaseline]   # split out of §2.0 on 2026-12-14 (reviewer
                               # correction: §2.0 had no owner in the pipeline). That plan
                               # rolls production to the current-source build; this one
                               # stays un-runnable until it is executed, soaked >= 24h,
                               # and §4.5 re-captured (premise artifact-under-test-is-unchanged).
# 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
conflicts_with:
  - talos-linux-1.14.6                # (b) rolls/reboots all nodes; evicts arc-build runners + absenty pods mid-build/roll
  - etcd-timeouts-5000-500            # (b)+(c) etcd restart on all CPs; suspends/resumes ImageUpdateAutomations vs §9.1 step 4
  - app-template-5.4.0                # (a) same objects: helmrelease/absenty + chart line in both absenty helmrelease.yaml
  - absenty-production-rebaseline     # (d) declared depends_on; must execute + soak >=24h in an earlier window
  - longhorn-priority-class-critical  # (b) detaches all Longhorn volumes, scales absenty pods to 0, suspends Flux
  - longhorn-1.13.0                   # (b) one-way storage engine swap under absenty PVCs + Flux storm
  - flux-oci-chart-sources            # (b) stage 6 rolls cilium (CNI under runner egress CNP) and longhorn-manager
  - talos-power-tuning-ab             # (c) A/B CI_NOT_QUIET gate cannot be judged while this plan's ARC builds run
  - flux-reconciler-impersonation     # (b) swaps Flux reconcile identity under helmrelease/absenty roll + IUA
  # pruned earlier (dead refs): cilium-1.20.5
capability_change: false
rollback_class: git-revert    # The production runtime is Rails + puma and never
                              # invokes npm; npm is present only through stage
                              # inheritance. Removing it changes the image's SHAPE,
                              # not what the software can do. Undo = revert the
                              # Dockerfile commit and rebuild (§9.2).
status: blocked   # 2026-12-14 final scheduler: BLOCKED: depends_on absenty-production-rebaseline (not executed, needs its own review) + >=24h soak + §2.0 <BASELINE_TAG> one-edit re-plan (§12 Q1 ANSWERED 2026-12-14: committed as absenty PR #123, unmerged) then re-review; no merges to absenty prod/dev meanwhile. Earliest sun-attended 2027-01-03
window: null   # 2026-12-14: blocked, no window
               # and sat-attended budgets, §7.4 needs a browser check, and §12 Q1
               # needs an operator decision. Not a Monday (§11.1). Not before
               # absenty-production-rebaseline has soaked >= 24h AND this plan has
               # been re-captured and re-reviewed. 2026-12-20 is full (180 - 100 =
               # 80 < 90) and 2026-12-27 is exclusive: realistically 2027-01-03.
premises:
  - id: artifact-under-test-is-unchanged
    why: >-
      PLACEHOLDER BY DESIGN (2026-12-14). §4.5's digests and §7.5's within-lane
      identity assertion describe the image production runs at the moment §4.5
      is captured. The deployed image is production-20261102132014, which
      PREDATES production HEAD 7cc71917, so it is not a same-source baseline.
      The plan absenty-production-rebaseline (depends_on) rolls production to
      the ImagePolicy's newest current-source tag, which is not knowable today:
      the 2026-12-14 Monday rebuild had not published at authoring (08:20Z) and
      the target moves weekly. <BASELINE_TAG> therefore fails closed on
      every run. The re-plan after the roll replaces EVERY <BASELINE_TAG> in
      this file with the rolled tag in ONE edit, together with the re-captured
      §4.5 / §4.2 / §4.4 / §7.3 values. `kubectl exec` is not permitted in a
      premise, so this asserts identity of the deployed artifact; §4.3/§7.2
      inspect its contents.
    run: kubectl get deploy -n my-software-production absenty -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/nachtschatt3n/absenty:<BASELINE_TAG>"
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
  - id: production-image-automation-is-live-not-broken
    why: >-
      ADDED 2026-09-20, replacing a stale and inverted prose claim that this
      automation was Ready=False. Measured 2026-12-12: ready=True
      suspend=[true] (the suspend is committed in git, 6194c9f11, §9.1). What
      this asserts is `ready=True`; `suspend` may be unset, true or false,
      because §9.1 step (4) lifts it after §7 passes and this premise must not
      fail on a correctly gated or correctly ungated automation.
    run: kubectl get imageupdateautomation -n my-software-production absenty-image-updates -o jsonpath='ready={.status.conditions[?(@.type=="Ready")].status} suspend=[{.spec.suspend}]'
    expect_matches: '^ready=True suspend=\[(true|false)?\]$'
# auto_execute RETIRED 2026-08-26 (P2.1b) — execution class is now DERIVED
# from capability_change/rollback_class per runbooks/autonomy-policy.yaml.
security_ref: F-fb685199              # live security driver on the deployed production
                                      # image; detail is DB-only. (Historical driver
                                      # F-fec7ea4b is resolved, 2026-08-19.)
finding_refs: [F-fb685199, F-e5ecafdf, F-856e1ff1]  # F-e5ecafdf = the suspended production
                                        # ImageUpdateAutomation; §9.1 step (4) lifts it.
                                        # F-856e1ff1 = the open finding on the deployed DEV
                                        # tag; §9.1 step 2's dev rebuild touches it, but the
                                        # dev lane keeps node, so it may only partly clear (§1a).
sops_refs:
  - docs/sops/vulnerability-disclosure.md
  - docs/sops/self-built-image-rebuild.md
  - docs/sops/application-update.md
generated: "2026-08-18"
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

**F-856e1ff1** (open, on the deployed dev tag `development-20261207165138`,
checked 2026-12-14) is also listed. §9.1 step 2 rebuilds and rolls the dev
lane, so it touches this finding. It **may only partially clear**: the `dev`
target deliberately keeps node (it builds `FROM nodebase`), so the dev image
keeps npm's bundled tree and the application's own `node_modules`. Only the
base-layer share moves with the no-cache rebuild. A residue on the new dev tag
is expected and is not a §7 failure. Read it off the record, never off this
file.

F-fb685199 is keyed on the deployed production tag. It is expected to leave
the board when `absenty-production-rebaseline` rolls production. The npm
attribution class this plan removes then shows up again, if at all, on the
rebaselined tag.

- **The change's scope is narrower than "fix the image".** It removes one
  ATTRIBUTION CLASS permanently — everything carried by npm's own bundled tree
  (149 of the 151 node-pkg packages in the production image sit under
  `usr/local/lib/node_modules/`, measured from the registry 2026-12-12, §4.4).
  The image's remaining items are debian/ruby-layer items that this plan does
  not touch; they move with base-image bumps (dependabot #119, §11.1) and with
  the `absenty-production-rebaseline` roll to a newer same-source build. Read the current split off the
  finding record, never off this file:
  `runbooks/policy-cli.py finding list --section security --grep absenty`.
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
entire class of finding leaves with it — permanently, rather than being chased
version by version.

## 2.0) PREREQUISITE — production re-baseline is its OWN plan: `absenty-production-rebaseline`

**Why it is split out (2026-12-14, reviewer correction).** §2.0 used to be a
prerequisite commit for "the operator or window agent, own commit, own day".
The window agent runs only scheduled plans, and neither a plan nor a
`depends_on` carried §2.0. So the `artifact-under-test-is-unchanged` premise
could never become true through the pipeline. It sat undone from 2026-12-12
while F-fb685199 stayed open on the old image. It is now
`runbooks/maintenance/plans/absenty-production-rebaseline.md`: kind image, risk
low, nightly-eligible, finding_refs [F-fb685199]. It pins production to the
ImagePolicy's newest current-source tag and gates on the registry `created`
being after 7cc71917's commit time. Its rollback pins back to
`production-20261102132014`. This plan carries `depends_on: [absenty-production-rebaseline]`.

**Why the baseline is needed.** §7.5's within-lane identity assertion compares
the production pod before the change against the pod after it. It only means
something if the ONLY source delta between the two builds is the Dockerfile
split. Measured 2026-12-14 (registry + cluster, read-only):

| fact | value |
|---|---|
| deployed production image | `production-20261102132014` (created 2026-11-02T13:23:07Z) |
| production HEAD | `7cc71917` (2026-11-03T00:16:09Z, package-lock merge #95) |
| newest current-source production build at 08:20Z | `production-20261207164738` (created 2026-12-07T16:50:19Z) |
| `ImagePolicy` latest | `production-20261207164738` (automation suspended, not rolled) |
| 2026-12-14 Monday rebuild | NOT yet published at 08:20Z (lands 13:00–17:00 UTC: 1116 13:28, 1123 15:49, 1130 16:49, 1207 16:47) |

**`<BASELINE_TAG>` (used throughout this file).** This is the production tag
that `absenty-production-rebaseline` actually rolled, which is its ImagePolicy
`latestRef` at execution. It is not knowable when this is written: the Monday
rebuild moves it every week. Every occurrence is a placeholder that fails
closed. The `artifact-under-test-is-unchanged` premise cannot pass while it
reads `<BASELINE_TAG>`, and `plan-refine.py` flags that as `premise-fail`. That
flag is the owner hook for the re-capture below. It is expected and correct
until the re-capture lands.

**After `absenty-production-rebaseline` has executed. This is the re-plan,
done in ONE edit:**

1. **Soak >= 24h** on the rolled tag: pod 1/1, 0 restarts, and the §7.4 gate
   PASS.
2. Replace every `<BASELINE_TAG>` with the rolled tag. The occurrences are in
   the premise `expect_exact`, §4.2's TAG loop, §4.4, the §7.1 CONTROL line,
   §7.6, §7.9, §9.0 and §9.2 step 2.
3. In the same edit, paste the re-captured values:
   - §4.5: three served fingerprints and five on-disk digests, from the
     rebaseline plan's §4.4 hand-off capture, re-run after the soak.
   - §4.2: layer bytes.
   - §4.4 and the §7.1 CONTROL: node-pkg count.
   - §7.2 CONTROL: the inventory, with `PRESENT node_modules` expected.
4. Re-measure the §7.3 dev control (node-pkg count) against the
   then-deployed `development-<ts>`. The dev automation is live, so the Monday
   rebuild rolls dev by itself.
5. Clear `needs_replan`, set `status: draft` and drop `review:`. The plan goes
   back to the reviewer.

**Prior measurement worth knowing (2026-12-12, read-only).** The deployed
`production-20261102132014` pod serves the same three fingerprints and holds
the same five on-disk digests as the 2026-08-18 baseline in §4.5, across the
2026-09-20 dependabot drain. Do NOT expect the re-capture to match. The source
delta to `7cc71917` is `package.json` + `package-lock.json` (JS dependency
bumps, including CSS/sourcemap tooling; `git diff --stat 828c84d1 7cc71917`,
3 files, no `db/`), and those can legitimately change the bundle bytes. That
is exactly why the baseline must be re-captured and not carried forward.

## 2) Where npm comes from, and who actually needs it

`Dockerfile` **as committed on both `origin/development` (`caea96c5`) and
`origin/production` (`7cc71917`)** — identical on both branches and unchanged
since `f5e9b0f5`, verified 2026-12-12 — has one `base` stage that
every other stage inherits. *Line numbers in this section describe HEAD, not the
working copy: the worktree already carries the uncommitted restructure (§5a),
where the same content sits at different lines.*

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
# 3.0 SUPERSEDED 2026-12-14: the change is committed as absenty PR #123 and the
#     worktree is clean on origin/development (§5a UPDATE). Replace this block in
#     the §2.0 re-plan with: git fetch origin; git status --porcelain (expect empty);
#     gh pr view 123 --json state,mergeable (expect OPEN, MERGEABLE).
# 3.0 (old) Bring the worktree onto origin/development WITHOUT touching the
#     uncommitted Dockerfile (§5a). Measured 2026-12-12: local HEAD f5e9b0f5 is
#     25 commits behind origin/development caea96c5 (fast-forwardable), and none
#     of those 25 commits touches the Dockerfile.
git status --porcelain                   # expect exactly ONE line: " M Dockerfile"
git rev-parse --abbrev-ref HEAD          # expect: development
git fetch origin                         # ALSO refreshes the refs the SHA premises read
git diff HEAD origin/development --stat -- Dockerfile
#   expect: EMPTY. Any output = the incoming range rewrites the Dockerfile the
#   worktree change is based on: STOP, re-derive §5 on the new base.
#   CONTROL (the command can print): git diff HEAD origin/development --stat | tail -1
#   printed "5 files changed, 1038 insertions(+), 1007 deletions(-)" on 2026-12-12.
git pull --ff-only                       # refuses rather than merges if not a fast-forward
git rev-parse HEAD                       # expect: caea96c5c38750ac1fdb80f4c5ebd7339ad2ca5c
                                         #   (== premise development-source-is-unchanged)
git status --porcelain Dockerfile        # expect exactly: " M Dockerfile" (still there)
git diff --stat Dockerfile               # expect: 1 file changed, 34 insertions(+), 13 deletions(-)
grep -n '^FROM' Dockerfile               # expect the §5a stage table: base 4, nodebase 44,
                                         #   assets 71 (FROM nodebase), gems 81, production 105
                                         #   (FROM base), dev 141 (FROM nodebase)
( cd /Volumes/MacOffload/code/cberg-home-nextgen && \
  .venv/bin/python3 runbooks/plan-premises.py absenty-drop-npm-runtime --require-premises )
#   must PASS now (all 4). The two SHA premises read the refs `git fetch` just
#   refreshed; any merge into either branch since this plan was written fails them.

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
> the **running pod**, or the **served bytes**. `trivy` 0.70.0 IS installed and
> authenticates to GHCR with a `gh` token.

**4.1 — source position of both lanes**

```bash
cd /Users/mu/code/absenty
git fetch origin
git rev-parse origin/development            # 2026-12-12: caea96c5c38750ac1fdb80f4c5ebd7339ad2ca5c
git log -1 --format='%H %ci' origin/production
#   2026-12-12: 7cc71917caacf5d4d9d13a0e220b8a3406618560 2026-11-03 01:16:09 +0100
```

**The production baseline must be a current-source build (§2.0).** The image
deployed on 2026-12-14, `production-20261102132014` (created
`2026-11-02T13:23:07Z`), PREDATES production HEAD `7cc71917`.
`absenty-production-rebaseline` rolls production to `<BASELINE_TAG>`, a build
whose `created` is after HEAD's commit time. That plan's §2 step 2 asserts
this from the registry, with a known-bad control. After the roll, the only
source delta to the next production build is the Dockerfile stage split
**provided the §11.1 freeze holds**. The two SHA premises enforce the freeze;
`artifact-under-test-is-unchanged` enforces the roll.

**4.2 — image size, from the registry manifest (compressed layer bytes)**

```bash
TOKEN=$(curl -s -u "x:$(gh auth token)" \
  "https://ghcr.io/token?service=ghcr.io&scope=repository:nachtschatt3n/absenty:pull" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
for TAG in <BASELINE_TAG> development-20261207165138; do   # re-plan: fill in <BASELINE_TAG>; dev = then-deployed dev tag
  curl -s -H "Authorization: Bearer $TOKEN" \
       -H "Accept: application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json" \
       "https://ghcr.io/v2/nachtschatt3n/absenty/manifests/$TAG" \
  | python3 -c "
import sys, json
m = json.load(sys.stdin)
print('$TAG', len(m['layers']), 'layers', round(sum(l['size'] for l in m['layers'])/1048576, 1), 'MB compressed')"
done
```

**`<BASELINE_TAG>`: TO BE RE-MEASURED in the re-plan (§2.0).** Reference
values measured 2026-12-12 and re-confirmed from the registry on 2026-12-14:
`production-20261207164738` 15 layers, 358.6 MB compressed;
`development-20261207165138` 15 layers, 414.6 MB; `production-20261102132014`
(still deployed) 15 layers, 356.1 MB. 2026-09-20 on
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

MEASURED 2026-12-14 on the deployed `production-20261102132014` pod (same
result as 2026-12-12 and 2026-09-20): `PRESENT node`, `PRESENT npm`, `PRESENT npx`,
`PRESENT corepack`, `absent yarn`, `absent nodezzz`, `PRESENT node_modules`.
Re-run on `<BASELINE_TAG>` in the re-plan. (2026-09-20 also recorded
`node v22.23.2`, `npm 12.0.2`, `/usr/local/lib/node_modules` present.) The deliberate
`nodezzz` probe is the **negative control**: it proves the `absent` branch
prints for something that genuinely is not there, so an `absent` line is
evidence rather than an artefact of a broken loop.

**4.4 — package inventory of the production image, from the registry**

```bash
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json \
  --severity CRITICAL ghcr.io/nachtschatt3n/absenty:<BASELINE_TAG> \
  | python3 -c "
import sys, json
d = json.load(sys.stdin)
n = sum(len(r.get('Packages') or []) for r in d.get('Results', []) if r.get('Type') == 'node-pkg')
print('node-pkg packages:', n)
print('image created    :', d['Metadata']['ImageConfig']['created'])"
```

**`<BASELINE_TAG>`: TO BE RE-MEASURED in the re-plan (§2.0).** Reference,
MEASURED 2026-12-12: `production-20261207164738` node-pkg packages 151, created
`2026-12-07T16:50:19Z` (`production-20261102132014`: also 151; 2026-09-20
on `production-20260818185444`: 151). 149 of the 151 sit under
`usr/local/lib/node_modules/`
— i.e. npm's own bundled tree, exactly the class §1 says cannot be moved by any
npm version bump. (`--severity CRITICAL` only narrows the vulnerability table;
`--list-all-pkgs` enumerates the full inventory regardless, which is the part
this gate reads.)

**4.5 — served-asset and on-disk bundle baseline**

Capture both from the production pod **after `absenty-production-rebaseline`
has rolled to `<BASELINE_TAG>` and soaked** (§7.5 compares against these). The
values below are the LAST captured baseline, on the pre-HEAD build. They are
NOT valid for §7.5 until re-captured on `<BASELINE_TAG>` and pasted here in the
same edit as the `artifact-under-test-is-unchanged` premise (§2.0).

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

MEASURED 2026-09-20 on `production-20260818185444`, RE-MEASURED 2026-12-12 on
`production-20261102132014` with an IDENTICAL result (all three fingerprints
and all five digests), and the three fingerprints re-confirmed 2026-12-14 on
the same pod. Still to be re-captured on `<BASELINE_TAG>`. Served
fingerprints:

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
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
count_node_pkgs() {
  mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json \
    --severity CRITICAL "$1" | python3 -c "
import sys, json
d = json.load(sys.stdin)
n = sum(len(r.get('Packages') or []) for r in d.get('Results', []) if r.get('Type') == 'node-pkg')
print('$1', 'node-pkg:', n, 'created:', d['Metadata']['ImageConfig']['created'])"
}

count_node_pkgs ghcr.io/nachtschatt3n/absenty:production-<NEW_TS>       # EXPECT: 0
count_node_pkgs ghcr.io/nachtschatt3n/absenty:<BASELINE_TAG>             # CONTROL: the §4.4 count for <BASELINE_TAG> (151 on production-20261207164738)
count_node_pkgs ruby:3.3.12-slim-bookworm                               # NEG CONTROL: 0
```

- **EXPECT 0** on the new tag, and a `created` timestamp that is the new build's
  (a stale timestamp means CI re-tagged a cached image — trap 5 in
  `docs/sops/self-built-image-rebuild.md`).
- **CONTROL (sensitivity):** the same command on `<BASELINE_TAG>` returns the
  §4.4 count. Every tag measured so far returned **151**:
  `production-20261207164738` and `production-20261102132014` from the
  registry on 2026-12-12, and the then-deployed tag on 2026-09-20. This is what proves the probe can SEE
  node when node is there, so a `0` is a finding rather than a broken query.
- **NEGATIVE CONTROL (specificity), run 2026-09-20:** the same command against
  `ruby:3.3.12-slim-bookworm` — a genuinely node-free image — returns **0**.
  The pass state is reachable and is not an error artefact.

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
- **CONTROL (sensitivity), measured 2026-12-14 on the deployed
  `production-20261102132014` pod** (re-capture on `<BASELINE_TAG>` in the
  re-plan): `PRESENT node` / `PRESENT npm` / `PRESENT npx` / `PRESENT corepack`
  / **`PRESENT node_modules`**. That last line is the known-bad input. On a
  pod that still carries npm's tree, the new line prints `PRESENT`, so the
  gate can fail.
- **NEGATIVE CONTROL:** `absent nodezzz` — a binary that never existed. It
  proves the `absent` branch actually prints, so a column of `absent` lines is
  evidence and not a silently broken loop. **If `nodezzz` ever prints anything
  other than `absent`, discard the whole gate.** (The same `[ -d ]` test on
  a nonexistent `/usr/local/lib/node_moduleszzz` printed `absent` on
  2026-12-14, so the directory test's `absent` branch prints too.)

### 7.3 — FLOOR: the DEV lane must still HAVE node

*A ceiling without a floor is a shape check* — "npm is gone" would also go
green if the stage split had broken the build stages outright. This is the limb
that separates *confined* from *destroyed*.

```bash
# SELF-CONTAINED ON PURPOSE. Every Bash call is a FRESH SHELL, so the export and
# the count_node_pkgs function defined in §7.1's block are NOT in scope here.
# Repeat them; do not assume §7.1 ran in this same shell (it did not).
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
count_node_pkgs() {
  mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json \
    --severity CRITICAL "$1" | python3 -c "
import sys, json
d = json.load(sys.stdin)
n = sum(len(r.get('Packages') or []) for r in d.get('Results', []) if r.get('Type') == 'node-pkg')
print('$1', 'node-pkg:', n, 'created:', d['Metadata']['ImageConfig']['created'])"
}

count_node_pkgs ghcr.io/nachtschatt3n/absenty:development-<NEW_TS>   # EXPECT: large (control: 900 on 2026-12-12)
kubectl -n my-software-development exec deploy/absenty -c app -- sh -c \
  'command -v node && command -v npm'                                # EXPECT: both paths print
kubectl -n my-software-development get pods -l app.kubernetes.io/name=absenty
```

**Re-measure in the re-plan (§2.0 step 4)** against the then-deployed
`development-<ts>`. On 2026-12-14 at 08:20Z no newer dev tag than
`development-20261207165138` had been published (registry), so nothing newer
could be measured. The dev automation is live and rolls the Monday rebuild by
itself. Measured 2026-12-12 on `development-20261207165138` (still the deployed
dev tag on 2026-12-14): **900** node-pkg packages, 149 of them under the global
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
  afterwards (`pgrep -fl "port-forward svc/absenty"` empty).
- **Known-bad run, 2026-12-14:** the same block with the sign-in path replaced
  by `/` (zero-byte 302) printed `fingerprinted refs: 0`, `GATE FAIL`, rc=1.
- **Known-bad run, 2026-12-12:** the same python block against the saved
  sign-in HTML with the port-forward DOWN (every asset fetch returns 0 bytes)
  prints `bytes=0 sha==url:False` for all three and `GATE FAIL`, exit 1. The
  gate can fail.
- A few hundred bytes, or a body starting with `<!DOCTYPE`, means sprockets
  failed to resolve and is serving an error page — **STOP and roll back**
  (§9.2). Finally load the sign-in page in a browser and confirm the React
  bundle mounts: a broken bundle returns 200 and renders nothing.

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
# EXPECTED = the three §4.5 URLs, sorted, one per line. RE-PLAN: replace with the
# values re-captured on <BASELINE_TAG>; the three below are the pre-HEAD build's.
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
- **EXPECT (b):** the identical five digests listed in §4.5.
- **CONTROL / sensitivity evidence:** limb (b) already discriminates between
  two real builds — the dev pod's `application.js` is `99373bee…` against
  production's `f200563b…`. It is not a check that returns "same" for
  everything.
- **A DIFFERENCE HERE IS A STOP.** This change alters the stage graph only;
  same esbuild, same inputs, same `COPY --from=assets`. A changed digest means
  something else moved — most likely a dependabot merge slipping past §11.1 —
  and the correct response is to find out what, not to accept it.

### 7.6 — CORROBORATING (not a gate on its own): the image got smaller

Re-run §4.2's registry probe against the new production tag. Expect a drop from
**the §4.2 figure for `<BASELINE_TAG>`**. That is 358.6 MB compressed if the
rebaseline landed on `production-20261207164738`; otherwise use the value
re-measured in the re-plan. The old 352.1 MB was the 2026-08-18 build and is
stale. The drop is roughly the size of node's `/usr/local` tree minus
compression. Treat a *smaller* image as corroboration and a *same-or-larger*
image as a reason to re-check 7.1 — but do not pass or fail the change on this
number alone: compression flattens the delta, and layer counts move for
unrelated reasons.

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

CONTENTS ASSERTION: the production runtime carries no JS toolchain — measured by §7.1 (`node-pkg` count of `production-<NEW_TS>` from the registry, expect 0) and §7.2 (`command -v` in the running pod, expect `absent` for node/npm/npx/corepack), compared to the `<BASELINE_TAG>` baseline (§4.4 count, 151 on every tag measured so far; `PRESENT` incl. `node_modules`).
CONTENTS ASSERTION: the served asset bundle is unchanged — measured by §7.5 (three served fingerprints + five on-disk digests), compared to the §4.5 values re-captured on `<BASELINE_TAG>` after `absenty-production-rebaseline`.
CONTENTS ASSERTION: the dev lane still has node — measured by §7.3 (`node-pkg` count of `development-<NEW_TS>`, expect in the hundreds), compared to the §7.3 value re-measured in the re-plan (900 on `development-20261207165138`).

CONTROL: alertname AbsentyPodNotReady — must be NOT firing 15 min after each roll (dev, then production).
CONTROL: alertname AbsentyPodCrashLooping — must be NOT firing 15 min after each roll.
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
ready pods `['2']`. **Known-bad run:** the identical `ALERTS{alertstate="firing",
alertname=...}` shape pointed at `EtcdLeaseRenewalErrorsHigh` (firing that day)
returned `['1']` — the gate does report a firing alert. An empty list `[]` from
the ready-pods query is a FAIL (no series), never a pass.

### 7.8 — Reporting

Quote the **finding record**, never counts from this file:
`runbooks/policy-cli.py finding list --section security --grep absenty`. Note
§1a: the live driver is F-fb685199; F-fec7ea4b is `resolved` history. After §7
passes, the window agent closes neither finding by hand — the next sweep re-scans
the new tag (F-fb685199) and sees the automation unsuspended (F-e5ecafdf).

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
- **The realistic failure is a build break** (loud, caught in CI before any tag
  is published) or **assets that resolve differently at runtime** (quiet — §7 is
  built to catch it).
- Because CI publishes only from a branch push (plus the Monday rebuild), a bad
  restructure is contained to the `development` lane until the promotion PR is
  merged. Do not skip the dev-lane soak.

## 9) Sequencing, blast radius, and rollback

### 9.0 — Live state of both automations (measured 2026-12-12)

| | `my-software-development` | `my-software-production` |
|---|---|---|
| `Ready` | True | True |
| `.spec.suspend` | unset — **auto-rolls** | **`true`**, committed in git (`6194c9f11`, 2026-09-20) |
| deployed tag (2026-12-14) | `development-20261207165138` (== ImagePolicy latest) | `production-20261102132014` (ImagePolicy latest `production-20261207164738`, not rolled) |
| deployed tag when this plan runs | the then-current `development-<ts>` (auto-rolled) | `<BASELINE_TAG>` (pinned by `absenty-production-rebaseline`) |

A suspended automation still reports `Ready=True`; read `.spec.suspend`, not
`Ready`. The production suspend was committed for the 2026-09-20 dependabot
drain and extended by an operator note in the manifest ("REVISIT ~2026-11-10";
that date is past and nobody revisited it — the open finding F-e5ecafdf is the
sweep saying so). The policy is `^production-(?P<ts>\d{14})$`, numerical
ascending; the ImageRepository scans every 10m; the automation interval is 30m
and pushes to `main` of this repo via setter markers on `helmrelease.yaml`.

### 9.1 — Sequencing, and the production gate

**The manual gate is ALREADY ON** (`suspend: true` in
`kubernetes/apps/my-software-production/absenty/app/image-automation.yaml`,
line 54). While it is on, merging the promotion PR publishes a new
`production-<ts>` tag but does NOT roll production; production moves only when
a human bumps `helmrelease.yaml`'s tag. That is what makes the
`absenty-production-rebaseline` hand-pin stick and what makes this window
deliberate.

Order inside the window:

1. §3 pre-checks (incl. §3.0 fast-forward), all four premises PASS.
2. Merge absenty PR #123 into `development` (§12 Q1 answered 2026-12-14; the commit
   already exists, nothing to write in the worktree); CI builds on
   `absenty-build-k8s`; the dev automation rolls the dev lane; §7.3 on dev; soak.
3. Promotion: merge `development` → `production` (the absenty PR flow). CI
   publishes `production-<NEW_TS>`. Production does NOT roll (suspended).
   Hand-bump `helmrelease.yaml` to `production-<NEW_TS>`:
   `sed -i '' "s/tag: <BASELINE_TAG> # /tag: production-<NEW_TS> # /" kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml`.
   This is the same shape as `absenty-production-rebaseline` §3, which was
   dry-tested 2026-12-14 and gives a one-line diff on line 32. Dry-test it on a
   scratch copy first. Commit with `--only`, check
   `git log -1 --format=%s`, push. Run §7.1–§7.7.
4. **Lift the gate — this is what closes F-e5ecafdf.** Only after §7 passes, as
   its OWN commit in this repo, delete the `suspend: true` line (dry-tested
   2026-12-12 on a scratch copy; the diff is exactly `54d53 <   suspend: true`):

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
sed -i '' '/^  suspend: true$/d' kubernetes/apps/my-software-production/absenty/app/image-automation.yaml
git diff kubernetes/apps/my-software-production/absenty/app/image-automation.yaml   # one '-  suspend: true' line
git commit --only kubernetes/apps/my-software-production/absenty/app/image-automation.yaml \
  -m "fix(absenty): lift production image-automation suspend after npm-runtime verification"
git log -1 --format=%s     # must be YOUR subject before pushing
git push
kubectl get imageupdateautomation -n my-software-production absenty-image-updates \
  -o jsonpath='suspend=[{.spec.suspend}]{"\n"}'     # expect: suspend=[]
```

   Also tidy the now-stale SUSPENDED/REVISIT comment block above it in the
   same commit. After the lift, the policy's latest tag is the one production
   runs (it will be `production-<NEW_TS>` or a newer same-source Monday
   rebuild), so nothing unexpected rolls; any later merge into `production`
   rolls unattended again, which is the pre-2026-09-20 normal.

`flux -n my-software-production suspend image update absenty-image-updates`
exists and takes effect instantly — keep it as the **emergency stop** if a roll
is in flight after step 4 — but it is cluster-only drift that the next
reconcile of the committed manifest undoes.

### 9.2 — Rollback

**While the automation is live, a hand-pin of the tag does not stick** — the
`Setters` strategy rewrites `helmrelease.yaml` back to whatever the ImagePolicy
selects (after a bad promotion: the bad tag), in a `fluxcdbot` commit that does
not look like anyone undid anything. Before step 4 the gate is still on and a
pin sticks.

Ordered, from fastest to most complete:

1. **If step 4 has already landed, stop the automation first:**
   `flux -n my-software-production suspend image update absenty-image-updates`,
   then `git revert` the step-4 commit so the reconcile cannot undo it; verify
   `suspend=[true]`.
2. **Then pin** `kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml`
   back to the baseline tag `<BASELINE_TAG>`, the value
   `artifact-under-test-is-unchanged` expects. That is the tag
   `absenty-production-rebaseline` rolled; never `production-20261102132014`,
   which is that plan's own rollback target. Use the inverse `sed` of §9.1
   step 3, then let Flux reconcile. Verify against
   the **live pod**, not the HelmRelease's Ready status:
   `kubectl -n my-software-production get pod -l app.kubernetes.io/name=absenty -o jsonpath='{.items[*].spec.containers[*].image}'`
3. **Before promotion:** `git revert` the Dockerfile commit on `development`,
   push, let CI publish a replacement dev tag (the dev automation rolls it).
4. **After promotion:** `git revert` the promotion merge on `production`; CI
   republishes from the reverted tree. Because the policy is
   **numerical-ascending on the build timestamp**, the reverted rebuild gets a
   *newer* timestamp and is selected normally. Lift the gate again (§9.1 step 4)
   only once that tag is live and §7.4 passes on it.

Nothing in this plan is forward-only: no schema migration, no PVC, no data
write; every step is a git revert plus a rebuild.

## 10) Risk, duration and execution class

- **risk: low.** No version moves — a stage-graph refactor that removes files
  from one layer. The residual uncertainty is the sprockets live-compile path
  (§3, second subtlety), which §7.4 and §7.5 exercise end-to-end against the
  running pod.
- **The headline signal is conditional.** §7.5 is a within-lane before/after
  comparison of the served fingerprints and the in-pod bundle, valid only while
  the source tree is otherwise unchanged — enforced by the two SHA premises and
  the same-source baseline from `absenty-production-rebaseline`. State it that way in the report; do not call it
  "bit-identical image filesystems" (old §7d, not runnable on this host).
- **est_duration_min: 90.** ~10 min §3 pre-checks and fast-forward, ~5 min
  commit on `development`, ~10 min dev CI round trip on the ARC runner, ~15 min
  dev soak (§7.3), ~10 min promotion + CI, ~10 min hand tag bump + roll,
  ~15 min §7 verification, ~5 min §9.1 step 4 and its verification, plus the
  §7.4 browser check. The production re-baseline is NOT in this figure. It is
  its own plan (`absenty-production-rebaseline`, est 30, nightly) and runs
  ≥24h earlier.
- **Execution class: derives AUTO-NIGHT** (`capability_change: false`,
  `rollback_class: git-revert`). Deliberately requested for an ATTENDED
  **sun-attended** slot anyway, for three reasons: est 90 exceeds the 70-min
  schedulable budget of both `nightly` and `sat-attended` (90 − 20 Step-0
  reserve), so only `sun-attended` (180) fits; §7.4 ends with a browser check
  that the React bundle mounts, which needs a human; and §12 Q1 is an operator
  decision that must be answered before step 2. Not a Monday (§11.1), and not
  before `absenty-production-rebaseline` has soaked ≥24h and this plan has
  been re-captured (§2.0) and re-reviewed.
- **Slot (checked 2026-12-14 against `runbooks/maintenance-windows.yaml` and the
  plan files).** `sun-attended` is 200 min, so 180 schedulable.
  - `sun-attended:2026-12-20` already holds `flux-oci-chart-sources` (100 min),
    leaving 80, which is less than this plan's 90.
  - `sun-attended:2026-12-27` is held exclusively by
    `longhorn-priority-class-critical`.

  Request the first `sun-attended` slot that is ≥24h after the rebaseline
  lands and after re-review. Realistically that is **2027-01-03**. `window:`
  stays `null`; the window agent assigns it.

## 11) Interference surface

### 11.1 — PRE-CHECK: freeze the dependabot queue, and know the Monday rebuild

**MEASURED 2026-12-12: 31 open PRs against `production`, all from dependabot;
0 against `development`.** They include **#119, ruby `3.3.12-slim-bookworm` →
`4.0.10-slim-bookworm`**, which rewrites the `base` stage this plan
restructures (and is a major Ruby bump in its own right).

```bash
cd /Users/mu/code/absenty
gh pr list --base production --state open --limit 100 --json number --jq 'length'      # 2026-12-12: 31
gh pr list --base production --state open --limit 100 --json number,author \
  --jq '[.[] | select(.author.login=="app/dependabot")] | length'                      # 2026-12-12: 31
#  CONTROL — the query discriminates by base branch:
gh pr list --base development --state open --limit 100 --json number --jq 'length'     # 2026-12-12: 0
```

(`gh pr list` uses GraphQL; on 2026-12-12 the shared REST core budget was at 0
while these still answered. Pass `--limit 100`: the default of 30 silently
truncated a 31-PR queue to 30.)

**Freeze: merge none of them from the `absenty-production-rebaseline` roll until §9.1 step 4 has landed.**
Any merge changes the source under §7.5, and with the production gate on it
would not even roll — it would silently sit in the next promotion. The freeze
is not advisory: `production-source-is-unchanged` and
`development-source-is-unchanged` fail CLOSED on any merge into either branch
(after `git fetch`), and `plan-premises.py` then refuses execution. Re-baseline
via a fresh `absenty-production-rebaseline`-shaped roll plus the §2.0 re-plan;
never relax the SHA. Sequence #119 AFTER this plan, as its own change
with its own re-baselined §4.5.

**The weekly scheduled rebuild moves tags, not source.** absenty `ci.yml` has
`schedule: cron "0 5 * * 1"` (commit `52dbd130`, plus `workflow_dispatch`): a
no-cache rebuild of BOTH branches every Monday (observed landing 13:00–17:00
UTC, e.g. `production-20261207164738`), publishing new `production-<ts>` and
`development-<ts>` tags from unchanged source. Consequences:

- It does NOT invalidate §7.5 (same source, same lockfile) and does NOT fail
  the SHA premises. With the production gate on, it does not roll production.
- It DOES change tags: the dev automation (unsuspended) rolls the dev lane to
  the Monday build, and the ImagePolicy's latest production tag moves. A no-cache
  rebuild also re-pulls the floating `node:22-bookworm-slim` and the ruby base,
  so a Monday build is not guaranteed byte-identical in its node layer.
- **Do not schedule the window on a Monday.** If a Monday rebuild lands between
  the rebaseline and the window, §4.5 stays valid (production is pinned to
  `<BASELINE_TAG>` and does not move), but re-run §7.3's dev control against
  the new dev tag. The rebuild makes the ImagePolicy's latest differ from
  `<BASELINE_TAG>`. That is expected and is not a reason to re-baseline again.

### 11.2 — Other plans

- **`conflicts_with: [cilium-1.20.5, talos-linux-1.14.6, etcd-timeouts-5000-500, kube-prometheus-stack-94.7.1, app-template-5.4.0]`.**
  `app-template-5.4.0` was added 2026-12-14. It re-renders both absenty
  HelmReleases (absenty-dev is in its C0 canary) and already lists this plan;
  the conflict now goes both ways.
  `cilium-1.20.5` declares `arc-build` and modifies the CNPs including
  `absenty-build-egress`; a Cilium agent roll during this plan's CI build can
  drop the runner's egress mid-build. `talos-linux-1.14.6` reboots nodes and
  evicts runner pods (and the app pods). `etcd-timeouts-5000-500` restarts etcd
  under the current lease-renewal stalls; an apiserver blip mid-window breaks
  runner pod scheduling and the Flux roll this plan waits on.
  `kube-prometheus-stack-94.7.1` restarts the Prometheus that §7.9's CONTROL
  gates read (the window's instrument is shared infra).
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
