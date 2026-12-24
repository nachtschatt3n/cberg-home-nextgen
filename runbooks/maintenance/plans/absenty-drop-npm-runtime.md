---
plan_id: absenty-drop-npm-runtime
component: absenty
pr: null                              # self-owned image; the change is absenty PR #123 (not a PR of this repo)
kind: image
current: "node + npm installed in the Dockerfile `base` stage, inherited by `production`"
target: "node + npm confined to the build stages (`assets`, `dev`); `production` runtime is node-free"
update_type: refactor                 # Dockerfile stage restructure, no dependency version moves
risk: low
est_duration_min: 60   # 2026-12-22: 7 pre-checks, 8 dev build, 2 dev image check, 7 promotion PR CI,
                       # 8 production build, 10 automation roll, 8 verification, 10 rollback reserve.
                       # Nightly schedulable budget is 70. Time stops: §3 step 0.
needs_reboot: false
touches:
  namespaces: [my-software-development, my-software-production, arc-build]
  resources:
    - helmrelease/absenty                       # both app namespaces
    - imageupdateautomation/absenty-image-updates   # rolls production; suspended ONLY by the rollback (§5)
    - "ghcr.io/nachtschatt3n/absenty"
    - autoscalingrunnerset/absenty-build-k8s    # arc-build: every image build of this plan runs here
    - ciliumnetworkpolicy/absenty-build-egress  # arc-build: the runner's egress (registry, GitHub)
  shared: [arc-build, monitoring]
depends_on: []
conflicts_with:
  - talos-linux-1.14.6                # (b) rolls/reboots all nodes; evicts arc-build runners + absenty pods mid-build/roll
  - etcd-timeouts-5000-500            # (b)+(c) etcd restart on all CPs; suspends/resumes the ImageUpdateAutomations this plan rolls through
  - app-template-5.4.0                # (a) same objects: helmrelease/absenty + chart line in both absenty helmrelease.yaml
  - longhorn-priority-class-critical  # (b) detaches all Longhorn volumes, scales absenty pods to 0, suspends Flux
  - longhorn-1.13.0                   # (b) one-way storage engine swap under absenty PVCs + Flux storm
  - flux-oci-chart-sources            # (b) stage 6 rolls cilium (CNI under runner egress CNP) and longhorn-manager
  - talos-power-tuning-ab             # (c) A/B CI_NOT_QUIET gate cannot be judged while this plan's ARC builds run
  - flux-reconciler-impersonation     # (b) swaps Flux reconcile identity under helmrelease/absenty roll + IUA
  - helm-drift-detection              # (a) same helmrelease/absenty; (c) its no-Helm-upgrade gate is unjudgeable mid-roll
capability_change: false
rollback_class: git-revert    # Production never invokes npm; it is there only through stage
                              # inheritance. Undo = pin the previous tag in git, then revert the
                              # Dockerfile promotion (§5). No DB, migration or PVC change.
status: vetted
review: ready-for-go@2026-12-24   # plan-reviewer: needs-fix (4), all applied and re-checked; 6/6 premises PASS
window: "nightly:2026-12-26"   # alone (§6). 12-25 = esphome-2026.12.1 (20 + 60 > 70). Spare: 12-27 is headlamp, so re-slot if missed
premises:
  - id: production-runs-a-build-of-the-current-source
    why: >-
      Production must run a build made from the source this plan compares
      against. dc32d8ef was merged 2026-12-21T11:08Z, so any production tag from
      11:10Z that day on is a build of it, as long as
      production-source-is-unchanged also passes. This is a range, not one tag,
      on purpose: the Monday rebuild now rolls production by itself, and an
      exact tag would go stale every week. The rejected older baseline
      production-20261214221827 does not match. Measured 2026-12-22:
      production-20261221124840, PASS.
    run: kubectl get deploy -n my-software-production absenty -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: '^ghcr\.io/nachtschatt3n/absenty:production-(20261221(1[1-9]|2\d)\d{4}|2026122[2-9]\d{6}|2026123[01]\d{6}|202[7-9]\d{10})$'
  - id: baseline-pod-soaked-24h-clean
    why: >-
      Exactly one production pod, 1/1 Running, 0 restarts, at least 24h old.
      kubectl prints AGE as hours up to 47h and as days after that, so the
      pattern needs 24h-47h or Nd. It fails on a younger pod, a restart, a pod
      that is not ready and a second pod. Measured 2026-12-22T02:50Z: AGE 13h,
      FAIL, as intended; the pod started 2026-12-21T13:18:24Z, so it can pass
      from 2026-12-22T13:18Z. A Monday rebuild restarts the clock.
    run: kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty --no-headers
    expect_matches: '\Aabsenty-\S+\s+1/1\s+Running\s+0\s+((2[4-9]|3\d|4[0-7])h|\d+d(\d+h)?)\Z'
  - id: pr-123-head-is-the-reviewed-commit
    why: >-
      Pins what gets merged to the one reviewed commit (Dockerfile only,
      +34/-13). Reads the remote-tracking ref, so §2.0's fetch must run first.
      Measured 2026-12-22, local ref and git ls-remote agree: PASS.
    run: git --git-dir=/Users/mu/code/absenty/.git rev-parse origin/build/node-free-production-runtime
    expect_exact: e49ac0411cb6bf7616c854cbcad6eb305392f1b4
  - id: production-source-is-unchanged
    why: >-
      §4.5 compares bundles before and after, which only means something if the
      Dockerfile split is the only source change. Any merge into production fails
      this closed. The weekly rebuild moves tags, not this SHA. Same freshness
      caveat as above. Measured 2026-12-22: PASS.
    run: git --git-dir=/Users/mu/code/absenty/.git rev-parse origin/production
    expect_exact: dc32d8ef2ed753d3f5c8a8933d3f962ea8a6ce27
  - id: development-source-is-unchanged
    why: >-
      The promotion must carry PR #123 and nothing else, so development must not
      have moved either. Measured 2026-12-22: PASS.
    run: git --git-dir=/Users/mu/code/absenty/.git rev-parse origin/development
    expect_exact: 39cfd11a90e1f424ad3ada2a7d118f2401072ea5
  - id: production-image-automation-is-live
    why: >-
      INVERTED 2026-12-22 (was production-image-automation-is-gated). The
      operator lifted the suspend on 2026-12-21 (6f1b66539) and made the
      dev-to-prod PR the gate. §3 relies on the automation to roll production and
      §5 suspends it first. If it reads suspend=[true] again, someone stopped it
      for a reason this plan does not know, so re-plan. Measured 2026-12-22: PASS.
    run: kubectl get imageupdateautomation -n my-software-production absenty-image-updates -o jsonpath='ready={.status.conditions[?(@.type=="Ready")].status} suspend=[{.spec.suspend}]'
    expect_exact: "ready=True suspend=[]"
security_ref: F-9b9db864              # detail is DB-only
finding_refs: [F-9b9db864, F-d6242224]  # open findings on the deployed production / development tags
                                        # (2026-12-22). Predecessors F-fb685199, F-e5ecafdf and F-17c22fd6
                                        # are resolved. Both re-key on every new tag.
sops_refs:
  - docs/sops/vulnerability-disclosure.md
  - docs/sops/self-built-image-rebuild.md
  - docs/sops/application-update.md
generated: "2026-08-18"
---

# absenty: take npm out of the production runtime layer

## 1) Summary & why held

The production image carries node, npm and npm's own bundled dependency tree.
The Rails + puma runtime never uses them. They are there because the Dockerfile
installs them in `base` and every stage inherits `base`. This plan merges absenty
PR #123, which moves them into a `nodebase` stage used only by `assets` and `dev`,
and promotes that to production.

**The work is still outstanding (measured 2026-12-22).** PR #123 is open and
unmerged, both release branches still install node in `base` (Dockerfile lines 18
and 39), and the running production pod still has node, npm, npx, corepack and
`/usr/local/lib/node_modules`.

**What changed on 2026-12-21**

| fact | before | now |
|---|---|---|
| `origin/production` | `7cc71917` | `dc32d8ef` (absenty PR #127: a gem and npm security update) |
| `origin/development` | `caea96c5` | `39cfd11a` (absenty PR #126) |
| production image | `production-20261214221827` | `production-20261221124840`, built by the weekly no-cache rebuild, pod started 13:18:24Z |
| development image | `development-20261214221317` | `development-20261221125325` |
| production ImageUpdateAutomation | suspended | **live**: the operator lifted the suspend in `6f1b66539` |

The update did not touch the Dockerfile, and PR #123 still merges cleanly into it.

**What the live automation changes.** Merging the promotion PR now rolls
production by itself, a few minutes after CI publishes. There is no "published but
not rolled" state any more. So:

- the promotion merge is the point of no return, and it has its own time stop;
- the plan needs no hand-made tag bump and no step that lifts a suspend;
- a plain revert of the tag commit would be overwritten by the automation, so the
  rollback suspends it first (§5).

The plan does **not** suspend the automation up front: that would undo the
operator's decision and leave a suspend behind if the window ended early. The live
state is what the plan needs, so nothing has to be prepared beforehand.

**Why a version bump does not solve it.** The packages belong to the globally
installed npm, not to the application's `node_modules`, so no lockfile change
reaches them. npm 11.19.0 and 12.0.2 bundled identical versions of the relevant
packages (checked 2026-08-18).

**Security driver.** Tracked as F-9b9db864; read the detail and the split by
package source with `runbooks/policy-cli.py finding show F-9b9db864`, never from
this file. An earlier version of this plan said the change would not clear its
finding. That was about an older image and must not be repeated: compare the record
before and after. The dev image keeps node by design, so F-d6242224 can stay open.

**Why it was held:** a hand-made structural change to a self-built image. There is
no upstream release behind it.

### The change (PR #123, `e49ac041`, Dockerfile only)

| stage | today | after | needs node? |
|---|---|---|---|
| `base` | ruby + apt + node + npm | ruby + apt | no |
| `nodebase` | does not exist | `FROM base`, adds node + npm | n/a |
| `assets` | `FROM base` | `FROM nodebase` | yes: `npm ci`, esbuild, tailwind |
| `gems` | `FROM base` | unchanged | no |
| `production` | `FROM base` | unchanged, now node-free | no (§2.2) |
| `dev` | `FROM base` | `FROM nodebase` | yes: `npm ci`, watch mode |

Deleting the files in the `production` stage was rejected: the bytes would stay in
the inherited layer, and the path list would silently stop matching if the node
image changed its layout. With the stage split, a stage that secretly needs node
fails its build.

Two `package.json` manifests stay in the production image by design:
`app/mobile/package.json` (from `COPY . .`) and the actiontext gem's (from
`COPY --from=gems`). They are data files, not a runtime. The correct result is
therefore **2** node packages, not 0.

## 2) Pre-checks

Any mismatch is a STOP with nothing changed. Each block is self-contained, because
every Bash call is a fresh shell. The executor host has no container runtime; image
checks use `trivy`, which is active only from this repo's directory. Set
`SCRATCHPAD` to the session's own scratch directory. Replace every `<...>` placeholder
before running a block; zsh refuses the block otherwise. Run every block that waits
(`gh run watch`, `gh pr checks --watch`, the loops) with a 600000 ms tool timeout; the
120 s default would kill it.

### 2.0 Sources, PR and premises

**Do not use the checkout in `/Users/mu/code/absenty`.** On 2026-12-22 it sits on
`deps/security-rebuild-2026-12-21` with about 870 changed files under
`node_modules/`. They belong to someone else. This plan only fetches there and
reads refs.

```bash
G=/Users/mu/code/absenty/.git; R=nachtschatt3n/Absenty
git --git-dir=$G fetch origin
gh pr view 123 -R $R --json state,isDraft,mergeable,mergeStateStatus,baseRefName,headRefOid \
  --jq '"\(.state) draft=\(.isDraft) \(.mergeable) \(.mergeStateStatus) base=\(.baseRefName) head=\(.headRefOid)"'
#  EXPECT: OPEN draft=false MERGEABLE CLEAN base=development head=e49ac0411cb6bf7616c854cbcad6eb305392f1b4
#  GitHub answers UNKNOWN on the first read after a quiet spell: ask again after 10 s.
gh pr checks 123 -R $R          # EXPECT: "build (validate only, no push)" pass; nothing fail or pending
git --git-dir=$G diff --stat origin/development...origin/build/node-free-production-runtime | tail -1
#  EXPECT: 1 file changed, 34 insertions(+), 13 deletions(-)
git --git-dir=$G log --oneline origin/production..origin/development | wc -l      # EXPECT: 0
git --git-dir=$G diff --stat origin/development origin/production | tail -1
#  EXPECT: 1 file changed, 6 insertions(+), 6 deletions(-)   (package-lock.json, production-only merges)
gh run list -R $R --workflow ci.yml --limit 5 --json status --jq '[.[]|select(.status!="completed")]|length'
#  EXPECT: 0. The build pool has one runner; a run in flight would hold it.
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py absenty-drop-npm-runtime --require-premises   # EXPECT: all 6 pass
```

PR #123's green checks date from 2026-12-14, against the old development branch,
and they build only the `dev` target. The promotion PR's CI (§3 step 3) is the first
build of the node-free `production` target on the current source.

### 2.1 Record the baseline tag (the rollback target)

```bash
S="${SCRATCHPAD:?set SCRATCHPAD first}"
kubectl get deploy -n my-software-production absenty -o jsonpath='{.spec.template.spec.containers[0].image}' \
  | cut -d: -f2 | tee "$S/absenty-baseline.txt"
#  2026-12-22: production-20261221124840. A newer tag is fine if the premises pass.
```

Write this tag into the execution record too.

### 2.2 Production never calls a JS toolchain

Runs on an export of the exact production source. A control that prints nothing
means the check did not run, which is a FAIL.

```bash
S="${SCRATCHPAD:?set SCRATCHPAD first}"; D="$S/absenty-src"; rm -rf "$D"; mkdir -p "$D"
git --git-dir=/Users/mu/code/absenty/.git archive origin/production | tar -x -C "$D" --exclude='node_modules'
cd "$D"
echo "boot path (EXPECT no line before the control)"
rg -n -e '\b(npm|npx|yarn|pnpm|bun|esbuild|tailwindcss)\b' bin/rake config/puma.rb config/environments/production.rb config.ru Rakefile bin/rails
echo "control"; rg -c -e 'rails|rake|Rails' bin/rails bin/rake config/puma.rb config/environments/production.rb Rakefile   # EXPECT 5 files
echo "shell-outs (EXPECT only lib/tasks/linting.rake)"
find app lib \( -name '*.rb' -o -name '*.rake' \) -print0 | xargs -0 grep -nE 'system\(|IO\.popen|Open3|Kernel\.exec|%x' | cut -d: -f1 | sort | uniq -c
echo "control"; find app lib \( -name '*.rb' -o -name '*.rake' \) | wc -l                                                # EXPECT 57
echo "JS-runtime gems (EXPECT 0)"
grep -ciE 'execjs|racer|libv8|nodejs|duktape|terser|uglifier|webpacker|shakapacker|sassc|dartsass|autoprefixer' Gemfile.lock
echo "control"; grep -cE 'cssbundling-rails|jsbundling-rails' Gemfile.lock                                               # EXPECT 4
echo "assets:precompile (EXPECT one real call: .github/workflows/ci-cd.yml:122)"
rg -n --hidden -e 'assets:precompile' . | cut -c1-110
grep -n '^CMD' Dockerfile   # EXPECT production: bin/rails db:prepare && bundle exec puma
```

All of this ran on `dc32d8ef` on 2026-12-22 with the results shown. The other
`assets:precompile` hits (`.idea`, `.cap_task_cache`, `docs/`) are text, not calls.
`cssbundling-rails` and `jsbundling-rails` hook `npm run ...` into
`assets:precompile` and `test:prepare`. The production command runs neither.
Sprockets compiles assets at request time in pure Ruby from the files built in the
`assets` stage; §4.4 and §4.5 test exactly that. The cluster probes are all
`httpGet`, so nothing execs into the container.

### 2.3 Run the asset checks on the baseline

Run §4.4 and §4.5 once now. Both must print PASS. A FAIL before the change means
the baseline moved: STOP and re-plan.

## 3) Steps

### Step 0: time stops

- Start step 1 only with **>= 60 min** of the window left. Stopping here changes
  nothing.
- Merge the promotion PR (step 3) only with **>= 43 min** left: up to 8 for the
  build, 18 for the roll, 8 to verify, 9 to roll back. Once merged, production rolls
  whether or not anyone is watching.
- **Safe resting state:** PR #123 merged, promotion not merged. Production is
  untouched and dev keeps node. Close the promotion PR, record the state and set
  the plan for a re-plan. Any later dev-to-prod promotion would carry the change
  without these checks, so say that in the record.

### Step 1: merge PR #123 into development

```bash
R=nachtschatt3n/Absenty
gh pr merge 123 -R $R --merge --match-head-commit e49ac0411cb6bf7616c854cbcad6eb305392f1b4
SHA=$(gh pr view 123 -R $R --json mergeCommit --jq .mergeCommit.oid); echo "merge=$SHA"
RUN=""; for i in $(seq 1 8); do RUN=$(gh run list -R $R --workflow ci.yml --branch development --event push --commit "$SHA" --limit 1 --json databaseId --jq '.[0].databaseId'); [ -n "$RUN" ] && break; sleep 15; done
if [ -z "$RUN" ]; then echo "STOP: no CI run for $SHA"; else
  gh run watch "$RUN" -R $R --exit-status >/dev/null; RC=$?
  P=$(gh run view "$RUN" -R $R --json jobs --jq '.jobs[]|select(.name=="build_and_push")|.conclusion')
  if [ "$P" = "success" ]; then echo "BUILD PASS run=$RUN (whole run rc=$RC)"; else echo "BUILD NOT CONFIRMED run=$RUN build_and_push=[$P]"; fi
fi
```

PASS is the line `BUILD PASS`. Anything else is a STOP. Production is untouched; the dev
lane may still roll if the image was pushed before the failure. The last push build took 6.6 min (2026-12-21).

### Step 2: check that the dev image still has node

Run §4.3 on the new `development-<ts>` tag. The dev lane rolls by itself; do not
wait for it.

### Step 3: promote to production

```bash
R=nachtschatt3n/Absenty
gh pr create -R $R --base production --head development \
  --title "Promote development to production: node-free production runtime (#123)" \
  --body "Maintenance plan absenty-drop-npm-runtime, step 3."
N=$(gh pr list -R $R --base production --head development --state open --json number --jq '.[0].number'); echo "PR=$N"
H=$(gh pr view $N -R $R --json headRefOid --jq .headRefOid); echo "PROMO_HEAD=$H"
# The head commit already carries green checks from step 1's push run. Judge only the pull_request run.
RUN=""; for i in $(seq 1 8); do RUN=$(gh run list -R $R --workflow ci.yml --event pull_request --commit "$H" --limit 1 --json databaseId --jq '.[0].databaseId'); [ -n "$RUN" ] && break; sleep 15; done
[ -n "$RUN" ] && gh run watch "$RUN" -R $R --exit-status >/dev/null
B=$([ -n "$RUN" ] && gh run view "$RUN" -R $R --json jobs --jq '.jobs[]|select(.name=="build (validate only, no push)")|.conclusion')
if [ "$B" = "success" ] && gh pr checks $N -R $R --watch >/dev/null; then echo "PR CHECKS PASS run=$RUN"; else echo "PR CHECKS FAIL run=[$RUN] build=[$B]"; fi
gh pr diff $N -R $R --name-only      # EXPECT exactly: Dockerfile
gh pr view $N -R $R --json headRefOid --jq .headRefOid   # note it: <PROMO_HEAD>
```

Go on only with `PR CHECKS PASS`, only `Dockerfile` in the diff, and the 43-minute
time stop met. Otherwise close the PR and stop in the safe resting state.

```bash
R=nachtschatt3n/Absenty; N=<PR number>; HEAD_OID=<PROMO_HEAD>
gh pr merge $N -R $R --merge --match-head-commit "$HEAD_OID"
SHA=$(gh pr view $N -R $R --json mergeCommit --jq .mergeCommit.oid); echo "promotion merge=$SHA"   # record it: §5 needs it
RUN=""; for i in $(seq 1 8); do RUN=$(gh run list -R $R --workflow ci.yml --branch production --event push --commit "$SHA" --limit 1 --json databaseId --jq '.[0].databaseId'); [ -n "$RUN" ] && break; sleep 15; done
if [ -z "$RUN" ]; then echo "STOP: no CI run for $SHA"; else
  gh run watch "$RUN" -R $R --exit-status >/dev/null; RC=$?
  P=$(gh run view "$RUN" -R $R --json jobs --jq '.jobs[]|select(.name=="build_and_push")|.conclusion')
  if [ "$P" = "success" ]; then echo "BUILD PASS run=$RUN (whole run rc=$RC)"; else echo "BUILD NOT CONFIRMED run=$RUN build_and_push=[$P]"; fi
fi
```

`BUILD PASS` with a non-zero `rc` means the image was published and a later job (the
scan) failed. Record it and continue with step 4, because production is rolling. On
`BUILD NOT CONFIRMED` or `STOP`, do not assume that nothing was published: a step after
the push can fail too. Go to §5 step 1 (suspend) at once and wait 12 min for a registry
scan. If the production pod still runs the baseline tag, skip §5 step 2 and do §5 step
3. Otherwise do §5 steps 2 and 3.

If the block is killed before it prints a line, do not run it again, because the merge
is already done. Look up the run for the merge SHA with `gh run list` and repeat only
the `if` part.

### Step 4: let the automation roll production

```bash
S="${SCRATCHPAD:?set SCRATCHPAD first}"; BASE=$(cat "$S/absenty-baseline.txt"); OK=""
for i in $(seq 1 16); do
  T=$(kubectl get imagepolicy -n my-software-production absenty -o jsonpath='{.status.latestRef.tag}')
  L=$(kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty -o jsonpath='{range .items[*]}{.spec.containers[0].image} {.status.containerStatuses[0].ready}{"\n"}{end}')
  [ "$T" != "$BASE" ] && [ "$L" = "ghcr.io/nachtschatt3n/absenty:$T true" ] && OK=1 && break
  sleep 30
done
[ -n "$OK" ] && echo "ROLLED $T" | tee "$S/absenty-new.txt" || echo "NOT ROLLED in this pass: policy=$T pod=$L"
```

One pass takes about 9 min. Run the block a second time before you act on
`NOT ROLLED`.

As soon as the policy shows the new tag, run §4.1 on it. If §4.1 fails, go to §5
without waiting for the roll. On the last two dev rolls the automation committed 3
and 7 min after the image was built.

`NOT ROLLED` with the policy on the new tag means the automation is slow. Then set
the same tag by hand; it is the value the automation would write, so the two cannot
disagree:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && git pull --rebase
HR=kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml
NEW=$(kubectl get imagepolicy -n my-software-production absenty -o jsonpath='{.status.latestRef.tag}')
sed -i '' -E "s/tag: production-[0-9]{14} # /tag: $NEW # /" "$HR"
git diff --stat -- "$HR"      # 1 line changed; empty = the automation was faster, commit nothing
git commit --only "$HR" -m "fix(absenty): roll production to node-free runtime $NEW (absenty-drop-npm-runtime)"
git log -1 --format=%s        # must be YOUR subject
git pull --rebase && git push
```

`NOT ROLLED` with the policy still on the old tag means the registry scan does not
see the image: go to §5 step 1 and stop there.

### Step 5: verify

Run §4.1 to §4.6. Any FAIL goes to §5. There is nothing to lift or unsuspend
afterwards.

## 4) Verification

An empty result is always a FAIL. The failure to fear is assets that stop serving,
so the checks compare bytes, not only HTTP status codes.

### 4.1 The new production image has no npm tree

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
TAG=$(kubectl get imagepolicy -n my-software-production absenty -o jsonpath='{.status.latestRef.tag}')
mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json --severity CRITICAL "ghcr.io/nachtschatt3n/absenty:$TAG" | python3 -c "
import sys, json, re
d = json.load(sys.stdin)
ps = [p.get('FilePath') or '' for r in d.get('Results', []) if r.get('Type') == 'node-pkg' for p in (r.get('Packages') or [])]
tree = [f for f in ps if 'usr/local/lib/node_modules/' in f]
other = sorted(re.sub(r'actiontext-[0-9.]+', 'actiontext-X', f) for f in ps if f not in tree)
want = ['app/mobile/package.json', 'usr/local/bundle/ruby/3.3.0/gems/actiontext-X/package.json']
print('$TAG', 'npm-tree:', len(tree), 'other:', other, 'created:', d['Metadata']['ImageConfig']['created'])
print('4.1', 'PASS' if not tree and other == want else 'FAIL')"
```

- EXPECT `npm-tree: 0`, the two manifests, `4.1 PASS`, and a `created` time after the
  promotion merge.
- Known-bad input, measured 2026-12-22 on `production-20261221124840`:
  `npm-tree: 149`, the same two manifests, `4.1 FAIL`.

### 4.2 The running container has no node

```bash
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'for b in node npm npx corepack yarn ruby nodezzz; do
     if command -v $b >/dev/null 2>&1; then echo "PRESENT $b"; else echo "absent  $b"; fi
   done
   if [ -d /usr/local/lib/node_modules ]; then echo "PRESENT node_modules"; else echo "absent  node_modules"; fi'
```

- EXPECT `absent` for everything except `PRESENT ruby`.
- Controls: `ruby` must be PRESENT and `nodezzz` absent, or the loop is broken.
- Known-bad input, 2026-12-22 on the baseline pod: node, npm, npx, corepack and
  node_modules all PRESENT.

### 4.3 The dev image still has node

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
TAG=development-<NEW_TS>
mise exec -- trivy image --quiet --scanners vuln --list-all-pkgs --format json --severity CRITICAL "ghcr.io/nachtschatt3n/absenty:$TAG" | python3 -c "
import sys, json
d = json.load(sys.stdin)
ps = [p.get('FilePath') or '' for r in d.get('Results', []) if r.get('Type') == 'node-pkg' for p in (r.get('Packages') or [])]
n = sum('usr/local/lib/node_modules/' in f for f in ps)
print('$TAG', 'node-pkg:', len(ps), 'npm-tree:', n, 'created:', d['Metadata']['ImageConfig']['created'])
print('4.3', 'PASS' if len(ps) >= 800 and n >= 100 else 'FAIL')"
```

- `<NEW_TS>`: once the dev policy has scanned the registry (up to 10 min),
  `kubectl get imagepolicy -n my-software-development absenty -o jsonpath='{.status.latestRef.tag}'`.
  Until then use the tag `development-latest`. In both cases `created` must be after
  the PR #123 merge.
- Measured 2026-12-22 on `development-20261221125325`: 900 and 149. The production
  image (151 and 149) fails the first limb. FAIL here means the split broke the dev
  stage: STOP before step 3.

### 4.4 and 4.5 The page serves the same assets as before

The digest in each asset URL is the sha256 of the served file, so an unchanged URL
set with matching bodies proves the browser gets identical bytes.

```bash
P=$((20000 + RANDOM % 9999))
kubectl -n my-software-production port-forward svc/absenty $P:3000 >/dev/null 2>&1 & PF=$!
sleep 3
PORT=$P python3 - <<'PY'
import hashlib, os, re, subprocess
base = 'http://127.0.0.1:' + os.environ['PORT']
get = lambda u: subprocess.run(['curl', '-s', '--max-time', '20', base + u], capture_output=True).stdout
want = ['/assets/application-43074dc7d7528f7dba38dd2cfee35b037e7c1c6aa88516cf05c3a2d57024ac54.css',
        '/assets/application-a33158a9e255e39b51f7fe0c8fbc3f8e07fb706ca446ff8cb6e8c16c5bf1dd55.js',
        '/assets/entrypoints/login-0c6d073f6d1eb0658138eb7bb765fffe7be4d4f07024b30450b2c92de536abe5.js']
html = get('/users/sign_in').decode('utf-8', 'replace')
refs = sorted(set(re.findall(r'/assets/[A-Za-z0-9._/-]+-[0-9a-f]{64}\.(?:js|css)', html)))
served = bool(refs)
for a in refs:
    body = get(a); same = hashlib.sha256(body).hexdigest() == re.search(r'-([0-9a-f]{64})\.', a).group(1)
    served &= same; print(a[:48], len(body), 'sha==url:', same)
print('4.4', 'PASS' if served and len(html) > 1000 else 'FAIL', 'html', len(html), 'refs', len(refs))
print('4.5a', 'PASS' if refs == want else 'FAIL')
PY
kill $PF 2>/dev/null
kubectl -n my-software-production exec deploy/absenty -- sh -c \
  'cd /app/app/assets/builds && find . -type f | sort | xargs sha256sum' | diff - <(cat <<'EOF'
53a417c0b1933115f513cb362dff965f3f4ae3f8aa2e373c6a2f2b50e38b79b0  ./application.css
f200563bb0a1fea916acd1fea0859b2157669f6fb48f9316f7827a61a25ea573  ./application.js
2a820ad87300f11a1da9ac84fb6affd77efbf60342107fa95beeef6a00c0a503  ./application.js.map
755158e00a3a28a57dfb2c67bcf6bafc1ab5f4ecbddc164a6a33524a87f4eb75  ./entrypoints/login.js
828bb3af9bb4cc8dfe0ca9a4b9ef618fb004043e185c121e69b54dd9308a9238  ./entrypoints/login.js.map
EOF
) && echo "4.5b PASS" || echo "4.5b FAIL"
```

- EXPECT `4.4 PASS`, `4.5a PASS` and `4.5b PASS`.
- Baseline 2026-12-22 on `production-20261221124840`: all three PASS. The digests are
  the same as before the 2026-12-21 security update.
- These can fail: the dev pod's `application.js` starts with `99373bee`, not
  `f200563b`, and an unreachable service gives zero refs, which prints FAIL.
- A difference means something other than the stage split moved. Roll back and find
  out what.
- Use `/users/sign_in`, not `/`: the root path is an empty 302 without assets.

### 4.6 Pod, alerts and named instruments

CONTENTS ASSERTION: the production runtime carries no JS toolchain — measured by §4.1 (registry) and §4.2 (running pod), compared to the baseline `production-20261221124840` (npm-tree 149, node PRESENT).
CONTENTS ASSERTION: the served asset bundle is unchanged — measured by §4.4 and §4.5 (3 served URLs, 5 on-disk digests), compared to the values captured on the baseline pod on 2026-12-22.
CONTENTS ASSERTION: the dev image still has node — measured by §4.3, compared to 900 / 149 on `development-20261221125325`.

CONTROL: alertname AbsentyPodNotReady — must be NOT firing after the production roll.
CONTROL: alertname AbsentyPodCrashLooping — must be NOT firing after the production roll.
CONTROL: alertname ARCBuildRunnerScaleSetNotRegistered — must be NOT firing before step 1.
CONTROL: metric kube_pod_status_ready — two ready absenty pods, one per lane.

```bash
kubectl get pod -n my-software-production -l app.kubernetes.io/name=absenty \
  -o jsonpath='{range .items[*]}{.spec.containers[0].image} ready={.status.containerStatuses[0].ready} restarts={.status.containerStatuses[0].restartCount}{"\n"}{end}'
#  EXPECT one line: the new tag, ready=true restarts=0
P=$((20000 + RANDOM % 9999))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!
sleep 3
q() { curl -s --get "http://127.0.0.1:$P/api/v1/query" --data-urlencode "query=$1" | python3 -c "import sys,json;print([r['value'][1] for r in json.load(sys.stdin)['data']['result']])"; }
q 'count(ALERTS{alertstate="firing",alertname=~"AbsentyPodNotReady|AbsentyPodCrashLooping|ARCBuildRunnerScaleSetNotRegistered"}) or vector(0)'   # EXPECT ['0']
q 'count(ALERTS{alertstate="firing"}) or vector(0)'      # CONTROL: at least ['1'] (the always-firing Watchdog)
q 'count(kube_pod_status_ready{namespace=~"my-software-(production|development)",pod=~"absenty-.*",condition="true"} == 1)'   # EXPECT ['2']
kill $PF
```

Measured 2026-12-22: `['0']`, `['10']`, `['2']`. Read these at least 6 min after the
roll, because the two pod alerts wait 5 min before firing. If the last query reads
`['1']` while the dev pod is rolling, wait 5 min and ask once more; a second `['1']`
is a FAIL.

### 4.7 Reporting

Record the old and new tag, both merge SHAs and the PASS lines. Do not close
F-9b9db864 or F-d6242224 by hand: the next sweep scans the new tags.

The production push build uses the registry build cache, while the baseline was a
no-cache build. It can therefore carry a slightly older base layer. The next Monday
no-cache rebuild refreshes that, and now rolls by itself. Do not blame the stage
split for a base-layer difference.

## 5) Rollback

**Triggers:** any FAIL in §4.1, §4.2 or §4.4 to §4.6, or a production pod that is
not ready after the roll.

The order matters. While the automation runs, it writes the newest tag back within
minutes. So suspend first, confirm it live, then change the tag. All through git.

**Step 1: suspend the production automation.**

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && git pull --rebase
IUA=kubernetes/apps/my-software-production/absenty/app/image-automation.yaml
python3 - "$IUA" <<'PY'
import sys
p = sys.argv[1]; s = open(p).read(); a = "  interval: 30m\n  sourceRef:\n"
if s.count(a) != 1 or "\n  suspend: true\n" in s: sys.exit("STOP: unexpected content, or already suspended")
open(p, "w").write(s.replace(a, "  suspend: true\n" + a))
PY
git diff -U0 -- "$IUA" | tail -1      # EXPECT exactly: +  suspend: true
git commit --only "$IUA" -m "fix(absenty): suspend production image automation for rollback (absenty-drop-npm-runtime)"
git log -1 --format=%s                # must be YOUR subject
git pull --rebase && git push
for i in $(seq 1 30); do V=$(kubectl get imageupdateautomation -n my-software-production absenty-image-updates -o jsonpath='{.spec.suspend}'); [ "$V" = "true" ] && break; sleep 15; done; echo "suspend=[$V]"
```

If it prints `suspend=[]`, run only the loop line again. Go on only when it prints `suspend=[true]`. If production never rolled, skip step 2.

**Step 2: pin the baseline tag.**

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen && git pull --rebase
HR=kubernetes/apps/my-software-production/absenty/app/helmrelease.yaml
BASE=$(cat "${SCRATCHPAD:?set SCRATCHPAD first}/absenty-baseline.txt"); echo "BASE=[$BASE]"   # must be the tag from §2.1
if echo "$BASE" | grep -qE '^production-[0-9]{14}$'; then
  sed -i '' -E "s/tag: production-[0-9]{14} # /tag: $BASE # /" "$HR"
  git diff -U0 -- "$HR" | tail -2     # EXPECT the new tag removed, the baseline tag added
  git commit --only "$HR" -m "revert(absenty): production back to $BASE (absenty-drop-npm-runtime)"
  git log -1 --format=%s
  git pull --rebase && git push
else echo "STOP: no valid baseline tag"; fi
```

Then prove it: the pod command in §4.6 must print one line with the baseline tag,
`ready=true restarts=0`, and §4.4/§4.5 must print PASS.

**Step 3: revert the source, then lift the suspend.** Not urgent, but it must
happen. Until then production gets no automatic updates, including the weekly
security rebuild. Use a fresh clone, never the shared checkout:

```bash
S="${SCRATCHPAD:?set SCRATCHPAD first}"
git clone -q --branch production https://github.com/nachtschatt3n/Absenty.git "$S/absenty-revert" && cd "$S/absenty-revert"
git revert --no-edit -m 1 <promotion merge SHA from step 3> && git push origin production
```

When CI has published the reverted build, check that §4.1 prints `npm-tree: 149` for
it (its FAIL is correct here), delete the `  suspend: true` line from
`image-automation.yaml`, commit and push. The automation then rolls that build. If
the window is too short, leave production pinned and suspended, and record an open
follow-up that names the suspend.

A new attempt must first revert this revert: git treats PR #123 as already merged on
`production`, so a later promotion would not bring the change back.

If only the dev lane is broken, revert the PR #123 merge on `development` the same
way. The dev automation rolls the result.

**Tested 2026-12-22 on scratch copies of both live files:** the insert adds exactly
one line and only the ImageUpdateAutomation document reads `suspend: true`; the tag
edit and its inverse restore `helmrelease.yaml` byte for byte; removing the line
restores `image-automation.yaml` byte for byte.

## 6) Interference notes

- **Suggested slot: `nightly:2026-12-26`, alone.** 12-25 holds esphome-2026.12.1
  (20 min), and 20 + 60 is over the 70-minute budget. `nightly:2026-12-27` is the
  spare. Run before Monday 2026-12-28, for the reason below; after that the 24h
  premise can pass again from Wednesday 2026-12-30.
- **Monday rebuild.** absenty `ci.yml` rebuilds both branches every Monday. The cron
  is 05:00 UTC; the last three production runs started between 12:48 and 22:12 UTC.
  Production now rolls to that build by itself, so the 24h premise fails on Tuesday
  and can pass again from Wednesday. The sweep may flag `premise-fail` in between; it
  clears by itself, and no re-plan is needed.
- **Freeze merges in the absenty repo until this has run.** 27 dependabot PRs are
  open against `production` (2026-12-22), including #125, a move to Ruby 4.0.9 that
  edits the same `base` stage. Merging any of them fails the source premise **and now
  also rolls production**. Take #125 after this plan, as its own change.
- **Another promotion** from development after step 1 would carry this change without
  the checks above. Finish or revert it in the same window.
- **Build pool.** All builds use the single `absenty-build-k8s` runner. A node reboot
  or a Cilium roll kills them mid-build; that is the reason for most `conflicts_with`
  entries. cilium-1.20.6 is `exclusive`, so it cannot share a slot anyway.
- **longhorn-priority-class-critical** (`sun-attended:2026-12-27`) scales the absenty
  pods to 0, which restarts the 24h clock as well.
- **Execution class.** Built to derive AUTO-NIGHT: no capability change, no data
  change, rollback through git. Interruption: one restart of the production pod,
  about a minute, and one more on rollback.
- No shared database, routing change, reboot or Home Assistant restart.

**Repo corrections for their owners (not made here)**

- `docs/sops/self-built-image-rebuild.md` still calls the production automation
  suspended; tracked as F-5217ca9e. A comment in absenty `ci.yml` says the same.
- absenty `ci.yml` line 359 cites the resolved finding F-fec7ea4b. The non-gating
  image scan next to it can be reconsidered after one clean scan of the new image, as
  a separate change.

**Open questions for the operator:** none that block the run.

## Refinement log

- **2026-12-22, re-planned in place** after the 2026-12-21 security update and the
  lifted suspend. New baseline and source SHAs. The image premise is now a range, so
  the weekly rebuild does not break it. The automation premise is inverted. Production
  rolls through the automation, the hand-made tag bump is only a fallback, and the
  step that lifted the suspend is gone. The rollback suspends first. Nothing uses the
  shared absenty checkout. Finding references renewed. Estimate 65 -> 60. The full
  earlier text, with its measurements, is in git history before this date.
- **2026-12-16:** re-planned on `production-20261214221827`; the nightly slot
  2026-12-23 was not reached before the baseline moved.
- **2026-12-14:** the operator approved committing the Dockerfile change; it became
  absenty PR #123.
- **2026-09-20:** did not run. The image checks of that time needed a container
  runtime this host does not have, and the asset check could not fail.
- **2026-08-18:** first written.
