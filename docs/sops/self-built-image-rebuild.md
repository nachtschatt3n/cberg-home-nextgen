# SOP: Self-Built Image CVE Rebuild (first-party `ghcr.io/nachtschatt3n/*`)

> Description: How to clear CVEs on container images we build ourselves, where there is
> no upstream version to bump to and remediation is a **rebuild in the source repo**
> followed by a GitOps tag bump — not a version bump.
> Version: `2027.01.02`
> Last Updated: `2027-01-02`
> Owner: `homelab-operator`

---

## 1) Description

Most cluster images are third-party: a CVE is cleared by bumping to a newer upstream
tag, and `runbooks/check-all-versions.py` finds that tag for us. **First-party images
have no upstream.** The newest tag *is* ours, so the version checker reports
"Could not determine" and the auto-updater has nothing to apply. The only remediation
is to rebuild the image in its source repository, publish a new tag, and then bump the
HelmRelease.

This is a distinct workflow with traps that are not derivable from the cluster repo,
because the fix lives in a *different* repo. It has recurred (absenty 2026-08-14,
ha-ai-harness 2026-08-15; that app was decommissioned 2026-10-19, examples kept as history) and will recur on every first-party image as its base drifts.

- Scope: every `ghcr.io/nachtschatt3n/*` image referenced by a HelmRelease in
  `kubernetes/apps/**`. The REBUILD lane is decided on the **image repository**
  (`SELF_BUILT_REPO_PREFIXES` / `_is_self_built_repo()` in `runbooks/coverage.py`),
  NOT on the app name; the `SELF_BUILT` component set is only a fallback for rows
  whose image repo the version report does not carry. Adding an app name to
  `SELF_BUILT` because it *hosts* third-party images is the over-capture bug
  F-62007db7 (paperclip owns no self-built image).
- Prerequisites: push access to the source repo, `gh auth token` (GHCR read for trivy),
  `mise exec -- trivy`, `kubectl`, `flux`.
- Out of scope: third-party image bumps (`docs/sops/application-update.md`), chart
  bumps, and framework-major toolchain upgrades — those get their own window plan.

---

## 2) Overview

| Setting | Value |
|---------|-------|
| Namespace | varies (the app's own) |
| Source of truth (cluster) | `kubernetes/apps/{ns}/{app}/app/helmrelease.yaml` |
| Source of truth (image) | the app's own GitHub repo under `nachtschatt3n/` |
| Self-built inventory | `runbooks/coverage.py` → `SELF_BUILT_REPO_PREFIXES` (image-matched); `SELF_BUILT` = component fallback |
| Coverage lane | `REBUILD` (see `docs/sops/maintenance-windows.md` §lanes) |
| Critical dependency | GHCR auth — trivy cannot scan these images without a token |

Known first-party images and their source repos (extend as they are added):

| Image | Source repo |
|-------|-------------|
| `ghcr.io/nachtschatt3n/harness-home-server` | `nachtschatt3n/ha-ai-harrnes` (repo name is misspelled upstream) |
| `ghcr.io/nachtschatt3n/harness-home-frontend` | `nachtschatt3n/ha-ai-harrnes` |
| `ghcr.io/nachtschatt3n/absenty` | `nachtschatt3n/absenty` |
| `ghcr.io/nachtschatt3n/ai-sre` | `nachtschatt3n/ai-sre` |
| `ghcr.io/nachtschatt3n/sure` | `nachtschatt3n/sure` |
| `ghcr.io/nachtschatt3n/arag-web` | `nachtschatt3n/arag-web` |
| `ghcr.io/nachtschatt3n/memory-machine` | `nachtschatt3n/memory-machine` (private; push CI tags `sha-<7hex>`) |
| `ghcr.io/nachtschatt3n/sweep-dashboard` | `nachtschatt3n/sweep-dashboard` |
| `ghcr.io/nachtschatt3n/gods-eye-view` | `nachtschatt3n/gods-eye-view` (branch `cberg`; packages the latest upstream `bilawalsidhu/gods-eye-view` release — weekly `container.yml` rebuild, or dispatch with `upstream_tag`) |
| `ghcr.io/nachtschatt3n/gas-price-monitor` | `nachtschatt3n/gas-price-monitor` |
| `ghcr.io/nachtschatt3n/haarfabrik-extranet` | `nachtschatt3n/haarfabrik-extranet` |
| `ghcr.io/nachtschatt3n/metaldyne-mini-erp` | `nachtschatt3n/metaldyne-mini-erp` |
| `ghcr.io/nachtschatt3n/nextcloud-mcp-server` | `nachtschatt3n/nextcloud-mcp-server` (fork, branch `cberg`; upstream release + one calendar patch, see `CBERG.md` there) |
| `ghcr.io/nachtschatt3n/oc8-backend` | `nachtschatt3n/oc8` |
| `ghcr.io/nachtschatt3n/oc8-frontend` | `nachtschatt3n/oc8` |
| `ghcr.io/nachtschatt3n/opencode-web-devcontainer` | `nachtschatt3n/opencode-web-devcontainer` |
| `ghcr.io/nachtschatt3n/pellet-price-monitor` | `nachtschatt3n/pellet-price-monitor` |
| `ghcr.io/nachtschatt3n/rainbow-rescue` | `nachtschatt3n/rainbow-rescue-party-hunt` |
| `ghcr.io/nachtschatt3n/solarfocus-scraper` | `nachtschatt3n/solarfocus-scraper` |
| `ghcr.io/nachtschatt3n/u-zeit` | `nachtschatt3n/u-zeit` |
| `ghcr.io/nachtschatt3n/uzeit-de` | `nachtschatt3n/uzeit-de` |
| `ghcr.io/nachtschatt3n/zero-export-controller` | `nachtschatt3n/zero-export-controller` |

---

## 3) Blueprints

N/A — there is no blueprint. The declarative artifacts are:

- Cluster side: the `tag:` field(s) in
  `kubernetes/apps/{ns}/{app}/app/helmrelease.yaml`
- Image side: the `Dockerfile` and release workflow in the source repo

```yaml
# The only cluster-side change a rebuild produces:
containers:
  app:
    image:
      repository: ghcr.io/nachtschatt3n/harness-home-server
      tag: 0.5.3-alpha            # was 0.5.1-alpha
```

---

## 4) Operational Instructions

### Rule 0 — the six traps

These are the mistakes this SOP exists to prevent. Read them before starting.

1. **Base drift is usually the whole finding.** Self-built images pin a *floating*
   base (`node:22-alpine`, `python:3.12-slim`, `debian:13`). The image is only as
   fresh as its last build — both ha-ai-harness images were built 2026-04-12 and had
   accumulated an openssl critical purely from sitting still. **Check the base
   first**, before chasing individual dependencies. The single largest first-party
   finding to date (F-c58dd98e) was the same shape.
2. **A merged PR does NOT rebuild a semver-tagged image.** The recurring trap. After
   the rebuild, verify the *published build date* moved, not just that the tag exists.
3. **`npm ci` does not touch the base image's GLOBAL npm.** A `tar` critical
   bundled inside npm itself survived `npm ci` on the harness frontend. The fix is
   an explicit `npm install -g npm@<fixed>` **after** `npm ci` in the Dockerfile.
4. **A source-repo tag may never have published an image.** ha-ai-harness `v0.5.2-alpha`
   exists as a git tag but its build failed in the test job, so no image was pushed.
   Always confirm the tag resolves in GHCR before bumping the HelmRelease — a bump to
   a non-existent tag is an `ImagePullBackOff`, not a CVE fix.
5. **Before escalating a survivor to a framework major, establish who actually
   pins it.** A rebuild cannot fix a toolchain-pinned transitive binary — but a
   binary vendored into a build tool is only *framework*-pinned if the framework's
   own dependency range is what blocks the fix. Check in order:
   (a) is it a **direct** dependency? (`npm ls <pkg>` — if so, bump it and let npm
   dedupe the nested copies); (b) is the framework **on the build path at all**, or
   only a test-runner dep?; (c) what version are we *actually* on? Only when the
   constraint genuinely originates in the framework's range does this become a
   framework major — then **stop** and split it into its own maintenance-window
   plan rather than stretching the rebuild's risk envelope.
   Real framework pin: `git show 66177aa4f:runbooks/maintenance/plans/harness-frontend-vite7.md`
   (F-9f752afd — vite 6 genuinely pins `esbuild ^0.25.0`). Counter-example that
   looked identical and wasn't: commit `8882e3eb`, where the app was already on
   vite 7, did not build with vite at all (plain `npx esbuild`; vite was only a
   vitest dep), and carried esbuild as a direct devDependency — a one-line bump,
   not a framework major. Skipping this check cost a 45-minute windowed plan for
   work that needed no vite change.

   **Verify a bundler bump by its artifacts, not its exit code.** A bundler change
   fails silently as a *different bundle*, not a failed build — diff the emitted
   artifacts against a pre-bump baseline (in `8882e3eb`: five artifacts within
   0.1%, `application.css` byte-identical).

6. **The ImagePolicy may be unable to select your rebuild.** Rebuilding is only
   half the job when the image is delivered by Flux image automation: if the
   policy cannot *see* the new tag, a perfect rebuild is discarded silently and
   nothing anywhere reports a problem. Three distinct mistakes, all found
   together on absenty (F-c58dd98e), all of which survived for ten months:

   a. **`policy.alphabetical` over bare git shas is not a time order.** Sorting
      `sha-<7 hex>` alphabetically selects the highest *hex string*, so
      selection pins itself to whichever sha happened to start with `ff` and
      never moves again — 0 of 338 tags were selectable, and a fresh sha had
      roughly a 0.2% chance of ever displacing the incumbent. Publish a
      **branch-prefixed, fixed-width timestamp** (`production-<YYYYMMDDHHMMSS>`)
      and select it with `filterTags.extract` + `policy.numerical`.

   b. **Anchor `filterTags.pattern` with `^...$` — this is load-bearing, not
      style.** Flux matches the pattern unanchored. absenty's package contains
      18 tags shaped `sha-20060102150405-<sha>` (a `docker/metadata-action`
      bug: it does not expand Go date layouts inside `type=raw`, so the layout
      string was published literally). Unanchored, those contain a 14-digit run
      that `(?P<ts>\d{14})` happily extracts. Anchoring is the only thing that
      excludes them.

   c. **Fix tag provenance BEFORE unsuspending automation.** Check what the
      source repo publishes on a `pull_request` event. `github.ref` is
      `refs/pull/N/merge` there, so a workflow branching on `github.ref` falls
      through to its default path — absenty's published the **dev** stage of
      unreviewed branch code under a bare `sha-<hex>` tag, the exact shape the
      *production* policy selected on. With automation armed, a pull request
      could have deployed unreviewed code to an externally-exposed ingress.
      Require that image publishing is gated on `github.event_name == 'push'`
      **and** an explicit release-branch ref check, and that every published
      tag is branch-prefixed so the two environments cannot collide.

   Verify selection with `.status.latestRef.tag`, never with a Ready condition:

   ```bash
   kubectl get imagepolicy <app> -n <ns> -o jsonpath='{.status.latestRef.tag}'
   ```

   And note that **a suspended Flux object still reports `READY=True`** — `flux
   get` will not tell you that automation is off. Check `.spec.suspend`
   directly:

   ```bash
   kubectl get imageupdateautomation <name> -n <ns> -o jsonpath='{.spec.suspend}'
   ```

### Steps

1. **Scan the currently-deployed tag, authenticated.**

   ```bash
   export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
   mise exec -- trivy image ghcr.io/nachtschatt3n/<image>:<current-tag> \
     --severity CRITICAL --ignore-unfixed
   ```

   Note the `Image created` date in the report header — that is the drift clock.

2. **Attribute the findings.** Group by the package source. OS packages
   (`openssl`, `zlib`, `busybox`) ⇒ base drift. Language packages
   (`node_modules/...`, `site-packages/...`) ⇒ dependency bump. A single binary with
   a `stdlib` finding ⇒ trap 5, likely out of scope.

3. **Fix in the source repo**: move the base tag forward, bump the offending
   dependencies, and add any explicit global-tool upgrade (trap 3). Commit, tag, push.

4. **Rebuild and verify the build date moved** (trap 2):

   ```bash
   mise exec -- trivy image ghcr.io/nachtschatt3n/<image>:<new-tag> \
     --severity CRITICAL --ignore-unfixed | head -20
   # 'Image created' MUST be today-ish. If it is the old date, the workflow
   # re-tagged a cached image instead of rebuilding.
   ```

5. **GitOps bump** the HelmRelease tag(s) and push. Do not edit the cluster.

   ```bash
   # edit kubernetes/apps/{ns}/{app}/app/helmrelease.yaml -> tag: <new-tag>
   git add kubernetes/apps/{ns}/{app}/app/helmrelease.yaml
   git commit -m "fix(<app>): rebuild image to clear CRITICAL CVEs (<old> -> <new>)"
   git push
   ```

   The commit message must record which CVEs cleared, which survived, and why — that
   is the only durable record once the plan file is deleted.

6. **Delete the plan** (if this ran from a maintenance-window plan) per the transient-plan
   convention in `docs/sops/maintenance-windows.md`, and file a follow-up plan for any
   survivor.

### Hosted-budget outages: ARC build pools (2026-11-02)

GitHub-hosted Actions budget exhaustion (2026-10-12 .. 2026-10-31) blocked every rebuild. `absenty` and `rainbow-rescue` now build and push on in-cluster ARC runners (`absenty-build-k8s`, `rainbow-rescue-build-k8s` in `arc-build`, 0 idle pods); their tests/scan/keepalive stay hosted and the scheduled rebuild no longer waits for them. Pools, labels, "runner stuck/queued" troubleshooting and rollback: `docs/sops/ci-runner.md` §2e. If a rebuild is blocked by the budget message, dispatch the workflow by hand (it runs on the pool). The other self-built repos still use hosted runners.

### Weekly rebuild + deploy mode (program item F, 2026-09-27)

Every self-built image has a **weekly scheduled rebuild** in its source repo:
Monday 05:00 UTC (gods-eye-view 04:17), plus `workflow_dispatch`. Each one uses
`pull: true` + `no-cache` (fresh base), runs the repo's tests or smoke test
before pushing, and ends with a **keepalive** step
(`gh api -X PUT .../actions/workflows/<file>/enable`, `actions: write`).

**Why the keepalive exists:** GitHub silently disables a scheduled workflow
after 60 days without repo activity. The ai-sre and solarfocus-scraper schedules
stopped firing in July, and nothing reported it. Dormant repos are exactly the
ones whose schedule matters.

Tag schemes. A rebuild never re-pushes a tag the cluster pins, because a
pinned tag must not change content:

| Scheme | Rebuild tag | Source |
|---|---|---|
| P | `production-<YYYYMMDDHHMMSS>` (a NEW tag from HEAD) | `schedule` added to the repo's existing `ci.yml` |
| S | `sha-<7hex>-b<YYYYMMDD>` + `weekly` | new `scheduled-rebuild.yml`; the push CI keeps its plain sha tags |
| V | `<version>-b<YYYYMMDD>` + `weekly` (newest `v*` release) | `scheduled-rebuild.yml` |

Deploy modes:

- **AUTO**: Flux `ImagePolicy` (anchored regex on the rebuild scheme,
  numerical on the timestamp) plus an `ImageUpdateAutomation` (Setters) commits
  the new tag to `main`. The gate is the app's probes plus
  `upgrade.remediation.strategy: rollback`: a rebuilt image that fails its probes
  makes the Helm upgrade time out, and helm-controller rolls it back. The
  HelmRelease is then left not-Ready, which the sweep's Flux check reports. This
  is NOT the maintenance-window health gate. The weekly rebuild lands Monday
  ~05:30 UTC, outside a window.
- **MANUAL**: the rebuild is published, but a human (or the owning agent) bumps
  the tag in git. Coverage keeps these images in the REBUILD lane.

AUTO requires all of: a HelmRelease with rollback remediation, a real
liveness/readiness probe, and not a stateful control-plane, finance or health-data
app, and not a live interactive session. **An internet-facing site also needs an
HTTP health probe.**

| Image | Source repo | Scheme / rebuild tag | Rebuild workflow | Cluster pin | Mode | Why |
|---|---|---|---|---|---|---|
| haarfabrik-extranet, metaldyne-mini-erp, u-zeit | same names | P | ci.yml (schedule) | IUA showcase | **AUTO** | same; their bases are EOL Debian (jessie/stretch), so there is no OS upgrade, and a rebuild only refreshes what the archive mirror still serves |
| gas-price-monitor | gas-price-monitor | S | scheduled-rebuild.yml | IUA `my-software-production/gas-price-monitor-image-updates` | **AUTO** | internet-facing, but has HTTP liveness/readiness + rollback |
| splitfairy | splitfairy | releases `v<semver>` (a V-scheme weekly rebuild `v*-b<date>` is NOT selected) | release workflow | IUA `my-software-production/splitfairy-image-updates` | **AUTO (release tags only)** | internet-facing; HTTP startup/readiness on `/readyz` (SQLite) + rollback. Stateful SQLite app: operator chose AUTO for releases on 2026-09-28; keep schema migrations backward-compatible or drop the `$imagepolicy` marker to hold |
| splitfairy-test | splitfairy | `test-<run ID>-<40 lowercase hex SHA>` | CI test publication | IUA `my-software-development/splitfairy-test-image-updates` | **AUTO (test builds only)** | Private synthetic rehearsal follows the highest numeric run ID. Production ignores every test build. |
| the-ninth-banner | the-ninth-banner (private) | releases `v<semver>` (`sha-<full sha>` on every main push; a `vX.Y.Z` git tag promotes the tested image). Since the v0.6.7 cutover (2026-11-28) the main host runs the 0.6 art line; the v0.5 line stays on `ninth-banner-5` | Image workflow (release) | Main host: IUA `my-software-production/the-ninth-banner-image-updates`, ImagePolicy range `>=0.6.7` (was `>=0.1.0 <0.6.0` until the cutover; the floor `0.6.7` keeps already-published `v0.6.0`-`v0.6.6` from deploying). `ninth-banner-5` (same image, v0.5 line): its own ImagePolicy range `>=0.5.0 <0.6.0` on the same ImageRepository. `ninth-banner-preview` (art-line preview, `>=0.6.0`, 2026-11-13 to 2026-11-28) is retired | **AUTO (release tags only)** for both | internet-facing, public (no auth, AI path edge-rate-limited); HTTP startup/readiness on `/healthz` + rollback. Stateless, so a rollback has no migration hazard. Private package: ImageRepository scans with `ghcr-the-ninth-banner` |
| absenty | Absenty | P (matrix: production + development) | ci.yml (schedule) | IUA prod (**suspended**, dependabot drain) / IUA dev (active) | AUTO (prod held) | keep prod suspended until the drain completes |
| andreamosteller (prod + dev) | the site repo | S (both branches) | scheduled-rebuild.yml | manual sha tag | MANUAL | internet-facing, startup probe only |
| andreamosteller-legacy (live portfolio site + beta) | andreamosteller-site | releases `v<semver>`; weekly `<version>-b<date>` + `weekly` is NOT selected | scheduled-rebuild.yml (since 2026-12-23) | IUA prod (release tags) / IUA dev (`latest` by digest) | **AUTO (release tags only)** | static site with startup/readiness + rollback. To ship a base refresh: tag a new patch release |
| rainbow-rescue | rainbow-rescue-party-hunt | V | scheduled-rebuild.yml | IUA `my-software-production/rainbow-rescue-image-updates` | **AUTO (rebuilds of the deployed release only)** | internet-facing, but has HTTP liveness/readiness + rollback. The policy pattern names the release (`0.1.3`); moving to a new release changes the pattern and the tag together |
| gods-eye-view | gods-eye-view (branch `cberg`) | V | container.yml | manual tag@digest | MANUAL | internet-facing, digest-pinned |
| sure | sure (fork `main` == deploy `integration`) | S | scheduled-rebuild.yml | manual 40-hex sha | MANUAL | finance data + migrations; sure-agent owns deploys |
| arag-web | arag-web | S | scheduled-rebuild.yml | manual sha | MANUAL | health-insurance data + migrations |
| memory-machine | memory-machine (private) | S (push CI `sha-<7hex>`; weekly rebuild workflow not yet set up in the source repo) | — (to add: scheduled-rebuild.yml) | manual sha | MANUAL | private photo library; privileged iGPU pod; no Helm rollback gate wired yet |
| zero-export-controller | zero-export-controller | V | scheduled-rebuild.yml | manual `0.4.2` | MANUAL | drives the inverters; solar-controller owns releases |
| solarfocus-scraper | solarfocus-scraper | S | scheduled-rebuild.yml | manual sha | MANUAL | owning agent tags releases; candidate for AUTO |
| pellet-price-monitor | pellet-price-monitor | S | scheduled-rebuild.yml | manual sha | MANUAL | no probes |
| harness-home-server / -frontend | ha-ai-harrnes | V | scheduled-rebuild.yml | manual `0.5.4-alpha` | MANUAL | no probes |
| ai-sre | ai-sre | V (was `weekly-<date>`, not selectable) | scheduled-rebuild.yml | manual `2.1.5` | MANUAL | security tooling with cluster credentials |
| nextcloud-mcp-server | nextcloud-mcp-server (fork, branch `cberg`) | V-like: `<upstream>-fixN` from tag `cberg-<upstream>-fixN`; weekly rebuild `<upstream>-fixN-b<date>` + `weekly` | cberg-image.yml (push tag + schedule) | manual tag@digest | MANUAL | not Renovate-tracked; rebase onto each upstream release by hand, drop the patch once upstream issue #2023 is fixed (procedure: `git show 66177aa4f:runbooks/maintenance/plans/nextcloud-mcp-0.229.1.md` section 0) |
| oc8-backend / -frontend | oc8 (fork) | S (rebuilds the newest `oc8home-*` tag) | scheduled-rebuild.yml | manual sha@digest | MANUAL | chart and images must describe the same commit |
| opencode-web-devcontainer | opencode-web-devcontainer | S | scheduled-rebuild.yml | manual sha | MANUAL | live dev sessions; a roll kills them |
| sweep-dashboard | this repo, `containers/sweep-dashboard` | S (7hex = last commit touching the dir) | `.github/workflows/sweep-dashboard.yaml` | manual sha (plain Deployment) | MANUAL | no Helm rollback gate |

**To move an image to AUTO**, all of these must hold:

1. It meets the criteria above.
2. Its namespace is in the `flux-imageupdateautomation-sourceref` VAP allowlist.
   Adding a namespace grants git-push; review it as such.
3. The `$imagepolicy` marker is on its tag line.
4. The IUA `update.path` is scoped to the app or namespace directory.

**To hold one AUTO app**, delete its `$imagepolicy` marker. Do not suspend
the shared showcase IUA.

Check rebuild liveness per repo:

```bash
gh run list -R nachtschatt3n/<repo> -e schedule -L 3   # a scheduled run within ~8 days
gh api repos/nachtschatt3n/<repo>/actions/workflows --jq '.workflows[]|.path+" "+.state'
kubectl get imagepolicy -A      # AUTO: resolves to a -b<date>/production-<ts> from the last week
```

---

### Splitfairy test deployments

The development image repository and automation each poll every five minutes.
Verify the selected test tag, the bot commit and the actual running image digest.
Keep test data synthetic. The two HTTPS routes use the internal gateway only.
Outbound traffic is disabled, including external AI and place lookup. Use manual
receipt entry for this stage. SMTP stays on pod loopback. Mailpit retains test
messages in an ephemeral inbox that clears when the pod is replaced.

Open **Software Development → Splitfairy Test Mail** in Homepage. Sign in
through Authentik with a member of `authentik Admins`. The app and inbox
have separate access controls. Never share messages, codes or credentials.

The dedicated `splitfairy-mail-forward-auth` outpost protects every inbox
path, including the read and send APIs. Only the outpost callback prefix
routes directly to Authentik. Mailpit has no local password. NetworkPolicy
allows only the internal gateway to reach its web port. Verify the policy
is accepted and anonymous requests to `/`, `/api/v1/messages` and
`/api/v1/send` redirect to Authentik on every gateway replica. Check admin
access and non-member denial in separate browser sessions.

For rollback, restore the previous encrypted Secret and Basic auth settings
first. Verify Mailpit rejects anonymous requests via a loopback port-forward
before removing the gateway policy. For a fresh install, follow the
[two-commit gate procedure](authentik.md#step-3-route-the-app-and-attach-forward-auth-securitypolicy)
and hold the mail backend disconnected until the gate has drained.

To hold or roll back an application build, remove the
test image policy marker and pin the last known compatible test tag in the
same GitOps commit. Preserve the test volume and check SQLite compatibility
before downgrading. Keep the production release marker unchanged.


## 5) Examples

### Example A: base-drift rebuild (ha-ai-harness, 2026-08-15, commit `fb821821`)

```bash
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
mise exec -- trivy image ghcr.io/nachtschatt3n/harness-home-server:0.5.1-alpha \
  --severity CRITICAL --ignore-unfixed
# Image created: 2026-04-12  -> N fixable CRITICAL, debian 13.4  (record N on the finding)

# after rebuild in nachtschatt3n/ha-ai-harrnes (debian 13.4 -> 13.6,
# alpine 3.23.3 -> 3.24.1, npm -> 11.19.0 after npm ci, vitest 3.2.4 -> 3.2.7)
mise exec -- trivy image ghcr.io/nachtschatt3n/harness-home-server:0.5.3-alpha \
  --severity CRITICAL --ignore-unfixed
# Image created: 2026-08-14  -> 0 fixable CRITICAL   (a ZERO is safe to state)
```

Outcome: both images dropped to a residual the rebuild could not reach; the
survivor was trap 5 and became its own plan (F-9f752afd). **Record the actual
before/after counts on the finding record, not in this SOP** — see
`docs/sops/vulnerability-disclosure.md`.

### Example B: the tag exists but the image does not (trap 4)

```bash
mise exec -- crane manifest ghcr.io/nachtschatt3n/harness-home-frontend:0.5.2-alpha
# MANIFEST_UNKNOWN -> the git tag published no image; do NOT bump to it.
# Skip to the next tag that resolves.
```

---

## 6) Verification Tests

### Test 1: the published image is actually new

```bash
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
mise exec -- trivy image ghcr.io/nachtschatt3n/<image>:<new-tag> \
  --severity CRITICAL --ignore-unfixed
```

Expected:
- `Image created` is the rebuild date, and the CRITICAL count dropped as intended.

If failed:
- Same count as before ⇒ the base did not actually move; re-check the `FROM` line.
- Same `Image created` ⇒ the workflow re-tagged a cached image; force a no-cache build.

### Test 2: the cluster is running the new tag

```bash
kubectl -n <ns> get deploy -l app.kubernetes.io/name=<app> \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\t"}{.spec.template.spec.containers[*].image}{"\n"}{end}'
flux -n <ns> get helmrelease <app>
```

Expected:
- Every container image shows `<new-tag>`; HelmRelease `Ready=True`.

If failed:
- `ImagePullBackOff` ⇒ trap 4, the tag never published. Revert the bump.
- Old tag still live ⇒ Flux has not reconciled, or image-automation did not roll it
  (check the Deployment, not the automation object).

---

## 7) Troubleshooting

| Symptom | Likely Cause | First Fix |
|---------|--------------|-----------|
| trivy: `UNAUTHORIZED` / no results for a `nachtschatt3n/*` image | GHCR needs a token; the image is private | `export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"` |
| version-check shows `Latest Tag: Could not determine` | Expected — there is no upstream | Not a bug; this image belongs to the REBUILD lane |
| CVE count unchanged after rebuild | Base image tag not moved, or build cache reused | Check the `FROM` line and `Image created` |
| npm/tar CVE survives `npm ci` | Trap 3 — the base's *global* npm is the carrier | `npm install -g npm@<fixed>` after `npm ci` |
| `ImagePullBackOff` right after the bump | Trap 4 — git tag published no image | Revert the HelmRelease tag, pick a tag that resolves |
| A single `stdlib` finding in one binary | Trap 5 — toolchain-pinned | Do not stretch the rebuild; file a follow-up plan |

```bash
# Which first-party images are deployed, and at what tag
kubectl get deploy -A -o jsonpath='{range .items[*]}{.metadata.namespace}{"\t"}{.metadata.name}{"\t"}{.spec.template.spec.containers[*].image}{"\n"}{end}' \
  | grep nachtschatt3n
```

---

## 8) Diagnose Examples

### Diagnose Example 1: "the CVE is still there after we rebuilt"

```bash
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
mise exec -- trivy image ghcr.io/nachtschatt3n/<image>:<new-tag> \
  --severity CRITICAL --ignore-unfixed --format json \
  | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('Metadata',{}).get('ImageConfig',{}).get('created')); [print(r['Target'], len(r.get('Vulnerabilities') or [])) for r in d.get('Results') or []]"
```

Expected:
- `created` is the rebuild date. If it is the OLD date, the tag was moved without a
  real build — that is trap 2 and the root cause.

If unclear:
- Compare the `Target` lines old-vs-new. If the OS layer target changed but the
  finding persists, it is a language dependency, not the base.

### Diagnose Example 2: "which of our own images are rotting?"

```bash
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
for img in $(kubectl get deploy -A -o jsonpath='{range .items[*]}{.spec.template.spec.containers[*].image}{"\n"}{end}' | grep nachtschatt3n | sort -u); do
  echo "== $img"
  mise exec -- trivy image "$img" --severity CRITICAL --ignore-unfixed --quiet 2>/dev/null | head -5
done
```

Expected:
- Any image whose `Image created` is more than ~60 days old is a rebuild candidate
  regardless of its current CVE count — the base has moved underneath it.

If unclear:
- No output at all ⇒ auth problem, not a clean result. See
  `docs/sops/audit-script-correctness.md` — never score a non-result as a result.

---

## 9) Health Check

```bash
# 1) All first-party workloads healthy on their current tags
kubectl get pods -A -o wide | grep -E 'CrashLoop|ImagePull|Error'

# 2) Every first-party image younger than the drift threshold
export TRIVY_USERNAME=nachtschatt3n TRIVY_PASSWORD="$(gh auth token)"
# (run Diagnose Example 2)

# 3) Coverage lanes have no CRACK
python3 runbooks/coverage.py
```

Expected:
- No `ImagePullBackOff`/`CrashLoop` on a first-party workload.
- No first-party image older than ~60 days without an open plan.
- `coverage.py` reports zero CRACK entries.

---

## 10) Security Check

```bash
python3 runbooks/security-check.py 2>&1 | grep -i -A3 nachtschatt3n
git log --oneline -5 -- kubernetes/apps/{ns}/{app}/app/helmrelease.yaml
```

Expected:
- No plaintext secrets introduced (the rebuild touches only a tag).
- The image bump landed via a git commit, not a live-cluster edit.
- Remaining CRITICALs on the image are all either unfixable or covered by an open
  plan under `runbooks/maintenance/plans/`.

---

## 11) Rollback Plan

The old tag stays in GHCR, so rollback is a pure revert — no data migration is involved.

```bash
git revert <bump-commit>
git push
flux -n <ns> reconcile helmrelease <app> --with-source
kubectl -n <ns> rollout status deploy/<app>
```

If Flux is slow or the revert must be immediate, revert in git first and only then
reconcile — never patch the Deployment directly (GitOps rule).

---

## 12) References

- `docs/sops/application-update.md` — third-party version bumps
- `docs/sops/maintenance-windows.md` — the REBUILD lane and the transient-plan convention
- `docs/sops/audit-script-correctness.md` — do not score an auth failure as "clean"
- `docs/sops/flux-image-automation-push-auth.md` — **why a rebuilt image may never
  reach the cluster**: `ImageUpdateAutomation` can scan, resolve the new tag, and run
  on schedule while pushing nothing, if its GitRepository has no write credential.
  Check `lastPushCommit` before assuming a published tag was rolled out.
- `docs/sops/vulnerability-disclosure.md` — **read before writing any CVE detail into a committed file**
- `runbooks/coverage.py` — image-matched REBUILD lane (`SELF_BUILT_REPO_PREFIXES`), `SELF_BUILT` fallback set
- `git show 66177aa4f:runbooks/maintenance/plans/harness-frontend-vite7.md` — worked example of trap 5
- Commits: `fb821821` (harness rebuild), `10adb8d6` (absenty plan),
  `1e160d5e` (GHCR token for trivy — the scan blind spot that hid all of this)

---

## Version History

- `2026.08.15`: Initial SOP, extracted from the ha-ai-harness rebuild (`fb821821`) and
  the absenty rebuild plan, which were the only written record of the five traps.
- `2026.09.25`: Add `ghcr.io/nachtschatt3n/gods-eye-view` (fork packaging of an
  upstream release, weekly `container.yml` rebuild) to the first-party table.
- `2026.09.26`: Backfill the first-party table to every `ghcr.io/nachtschatt3n/*`
  image referenced under `kubernetes/` (31 of 32; source repo per GHCR package metadata —
  one row omitted because its repo name is also a cluster Secret value).
- `2026.09.27`: Weekly rebuild + deploy mode section: a scheduled no-cache rebuild with
  keepalive in every source repo, three tag schemes, and a per-image AUTO/MANUAL table.
  The 15 showcase apps and gas-price-monitor are now auto-deployed by Flux image
  automation.
- `2026.10.02`: Add `ghcr.io/nachtschatt3n/the-ninth-banner` (private package, release-tag
  AUTO via its own IUA) to the deploy-mode table.
- `2026.10.04`: Remove the 11 showcase images decommissioned on 2026-10-04 (globalmobility,
  holm-backend, ibgastro, inbewegung, kfa_medienarchiv, mangold-smarthomeadvisor, max-jung,
  ordiga, see-edv-ibspm, stepbystepguide, zuhause-betreut) from the first-party and
  deploy-mode tables; their source-repo scheduled workflows were disabled the same day.
  Showcase apps still deployed: haarfabrik, metaldyne, u-zeit (uzeit-de decommissioned 2026-10-23).
- `2026.10.26`: version bump only, recording two content changes that shipped without one:
  `763ee34c` (2026-10-19) noted that the ha-ai-harness app behind the base-drift examples was
  decommissioned 2026-10-19 (examples kept as history); `14d9a225` (2026-10-23) removed
  `uzeit-de` from the deploy-mode table and the showcase list (decommissioned 2026-10-23).
- `2026.11.11`: `the-ninth-banner` row of the deploy-mode table: the live game's ImagePolicy
  range is capped at `>=0.1.0 <0.6.0`; `ninth-banner-preview` runs the same image, pinned by
  commit until the first `v0.6.0` tag and then on its own policy `>=0.6.0` (prepared, not
  applied).
- `2026.11.13`: `the-ninth-banner` row of the deploy-mode table: the preview's own policy
  `>=0.6.0` is applied (ImagePolicy `ninth-banner-preview` on the shared ImageRepository, IUA
  `ninth-banner-preview-image-updates`); the preview is AUTO on release tags from `v0.6.0` on.
- `2026.11.27`: Add `ghcr.io/nachtschatt3n/memory-machine` (private package, `sha-<7hex>`, MANUAL)
  to the first-party and deploy-mode tables; its source repo has no scheduled rebuild yet.
- `2026.11.28`: `the-ninth-banner` row of the deploy-mode table: the v0.6.7 cutover. The main
  host's ImagePolicy range is `>=0.6.7` (0.6 art line); `ninth-banner-5` keeps the v0.5 line
  (`>=0.5.0 <0.6.0`); `ninth-banner-preview` and its policy/IUA are retired (no redirect).
- `2026.12.13` Add the independent Splitfairy test channel and its private mail checks.
- `2026.12.13` Document authenticated internal access to the Splitfairy test inbox.
- `2026.12.13` Move the test inbox to admin-only Authentik SSO.
- `2027.01.02` rainbow-rescue moves from MANUAL to AUTO: it has HTTP probes now, and rebuilds were published weekly but not deployed.
