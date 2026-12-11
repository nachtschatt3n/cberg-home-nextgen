# Agent-Specific Guidelines

## Scheduled Sweeps — run on the Mac, triggered by the cluster cron

Recurring health/security/version/doc/media sweeps **must execute on this Mac mini** (in the `daily-operation` Claude session), **never** in an Anthropic cloud sandbox. Reasons:

1. **Private cluster network**: All Kubernetes nodes are on VLAN 55 (192.168.55.0/24), unreachable from the internet. `kubectl`, `talosctl`, and Longhorn/Flux APIs are LAN-only.
2. **Local SOPS age key**: The age key used to decrypt all cluster secrets is stored on this machine only, at the repo root as `age.key` — pointed at by `SOPS_AGE_KEY_FILE` in `.envrc` and `.mise.toml`. (This line previously named `~/.config/sops/age/keys.txt`, which does not exist on this machine; the second real copy is `~/Library/Application Support/sops/age/keys.txt`. Both are mode 600 — see F-c1ca08f0.) Cloud agents cannot decrypt `.sops.yaml` files.
3. **Local tool binaries**: `kubectl`, `talosctl`, `talhelper`, `unifictl`, `mise`, `flux` are installed locally via mise. Not available in Anthropic cloud sandboxes.
4. **UniFi controller**: Reachable only at 192.168.30.1 (Trusted VLAN). No internet exposure.
5. **Home Assistant / Zigbee2MQTT**: Internal services on private VLANs only.

**How it's scheduled (current, 2026-06-27)**: An in-cluster OpenClaw cron — "Daily Operation Sweep Every 2 Days" (id `8163c139`), every 48h anchored 04:00 Europe/Berlin — **triggers** the sweep by driving the Mac mini `daily-operation` Claude session via the `operation sweep` skill (over iterm2-harness). The sweep still **runs on the Mac** (local SOPS key, `kubectl`, mise tooling all required), so the reasons above still hold — the cluster cron is only the trigger, not a cloud sandbox.

**Do NOT create session-local `/loop` sweeps.** The old 8:17am `/loop` (CronCreate `de44f77b`) is retired and confirmed gone (2026-06-28). A local loop would double-run the sweep and clash with the cluster-driven one. For an ad-hoc sweep, send `operation sweep` (or type "run a sweep" into the `daily-operation` session) — **once**, never on a `/loop` or `CronCreate` schedule.

**Weekly ops retro (since 2026-09-27)** follows the same pattern. The OpenClaw cron "Weekly Ops Retro" (`e9ce4ac3`) runs every Monday at 07:30 Europe/Berlin and types `operation retro --trigger cron` into the ops console. The console then follows `runbooks/ops-retro.md`:
- measure with `runbooks/ops-retro.py`;
- deliver one ranked report via `home-operation ingest`;
- emit findings;
- propose standing-decision changes as a diff for the operator (never self-applied).

The cron is mirrored in `runbooks/ops-crons.yaml`, and every sweep asserts it with `window-crons.py --check`. SOP: `docs/sops/ops-retro.md`.

**Safe version updates are AUTO-APPLIED IN THE MAINTENANCE WINDOWS, not in the
sweep** (architecture updated 2026-07-31 — do NOT revert to the older
"sweep-applies" model). The `daily-operation` **sweep is READ-ONLY**: it only
DRY-RUNS `runbooks/auto-update.py` (rule 4c) to report what *will* land next
window. The **`maintenance-window-agent` actually applies them at Step 0 of
EVERY window** — `AUTO_UPDATE_APPLY=1 auto-update.py --apply` (safe open Renovate
PRs) plus `runbooks/coverage.py` (direct-bump for safe updates with no PR) —
applying only the *safe* subset (patch/minor, not on the
`runbooks/auto-update-policy.yaml` deny-list, no breaking-change signal in
release notes, green `Flate Render Gate` CI), then Flux-reconciles, health-gates, and
**auto-reverts** the batch on regression. **Therefore NEVER scope a
maintenance-window run to "just the assigned plans" — Step 0 (safe-update apply)
runs FIRST, every window, even on unattended cron runs.** Full contract:
`docs/sops/auto-update.md`. To hold a component back, add a deny rule to the
policy YAML (git-tracked, code-reviewed) and bump its version.

**NON-safe (held) updates flow to scheduled maintenance windows.** Everything
the auto-updater holds is planned + executed via the maintenance-window pipeline
(`docs/sops/maintenance-windows.md`): 3 windows since 2026-08-26 — `nightly` 03:30 daily unattended (safe updates land every night) + sat/sun attended, Sunday reboot-capable; cron↔YAML parity and per-occurrence liveness asserted every sweep
(`runbooks/maintenance-windows.yaml`); the sweep (rule 4d) dispatches an
`upgrade-planner-agent` per held update to write an executable plan under
`runbooks/maintenance/plans/`; the `maintenance-window-agent` vets those plans
for interference + side effects, sequences them, and runs the operator-approved
set during a window (delegating cluster changes to cberg-agent). The sweep also
reports the window schedule (next window, queue, capacity/interference/missed
warnings) via `runbooks/maintenance-plan.py`. Non-safe updates are operator
go/no-go by default — never run fully unattended.

## Build/Lint/Test Commands
- Validate cluster manifests: `task kubeconform` (the old `task template:configure` target was deleted in d12ca558, 2025-10-05)
- Lint Kubernetes manifests: `kubeconform -summary -exit-on-error -ignore-missing-schemas kubernetes/apps/`
- Validate Talos configs: `talhelper validate kubernetes/bootstrap/talos/clusterconfig/`
- Run all tests: `task test` (checks template rendering, config validation)
- Test single component: `kubeconform -summary kubernetes/apps/[category]/[app]`
- Run specific task: `task [task-name]`

## Code Style
- Imports: Prefer relative imports for local files, absolute for standard libraries
- Formatting: 2-space indentation (except Python/Shell at 4), LF line endings
- Types: Use YAML schemas for configuration, JSON schema where needed
- Naming: Use kebab-case for files/directories, snake_case for variables/functions
- Error handling: Use Kubernetes pod logs for debugging, not console output
- Secrets: Never commit unencrypted; always use `.sops.yaml` with age encryption

## GitOps Workflow
- All changes must be made through the GitOps Flux workflow
- Modify configuration in the git repository
- Push changes to GitHub which triggers a webhook to reconcile the cluster
- Monitor reconciliation events in the Flux system
- Do not make direct modifications to the Kubernetes cluster

### Exception: app config with no GitOps path (operator-approved 2026-09-03)

Some application config genuinely cannot be reconciled by Flux. The clearest
case is Home Assistant: `/config` is mounted as a whole PVC
(`home-assistant-config`, Longhorn) with no ConfigMap covering `packages/`, so
files like `/config/packages/*.yaml` exist in NO git repository. Committing one
to this repo would not deploy it -- it would create a second, false source of
truth that silently diverges from the live file.

**For such files an in-pod edit is the correct path and does NOT need
per-change approval.** Requirements when you take it:

1. **Prove there is no GitOps path first** -- confirm the file is absent from
   every repo AND that no ConfigMap/Secret projects it. "I could not find it"
   is not proof. If a GitOps path exists, use it; this exception does not apply.
2. **Back up before writing**, using the convention already present in that
   directory: `<file>.backup.YYYYMMDD_HHMMSS`.
3. **Validate before writing, not after** -- render/parse the change (for HA
   templates, `/api/template` covers every branch including the fallback).
   A template that throws leaves the entity `unavailable`, which is worse than
   the bug being fixed.
4. **Reload, do not restart**, where the app supports it (`template.reload`
   over `ha core restart`) -- see the HA memory-leak-vs-uptime finding.
5. **Read back and verify** the file is byte-identical to what you intended.
6. **Say in your report that you edited in-pod and why**, and name the backup
   path so rollback is one command.

This exception is narrow: it covers app config on a PVC with no GitOps path.
It does NOT license editing Deployments, HelmReleases, ConfigMaps, Secrets or
anything else Flux reconciles -- those remain git-only, and a direct edit there
will be reverted by the next reconcile anyway.

### Committing in a SHARED worktree (several agents at once)

Multiple sessions routinely work in this one checkout, and **git's index is
shared state**. Path-scoped staging is therefore NOT isolation: a concurrent
session can stage its own hunk between your `git add` and your `git commit`,
and it rides into your commit under your message. This has happened twice —
most recently a Longhorn chart bump landing inside a git-hooks commit
(`5f7cf141`), which left a Flux-reconciled storage change with no review trail
under its own subject.

**Use `git commit --only` (`-o`) with explicit paths.** It builds the commit
from HEAD plus the named paths, *disregarding whatever else is staged*, so a
foreign hunk in the shared index cannot ride along:

```bash
# Safe: commits exactly these paths, whatever else is in the index
git commit --only runbooks/lib/findings_writer.py runbooks/sweep-run.py -F msg.txt

# NOT sufficient on its own — the index is shared
git add <paths> && git commit -F msg.txt
```

**Then verify before you push**, because the cost of noticing late is an
untraceable change to someone else's component:

```bash
git show --stat HEAD    # is every file here actually yours?
```

If a foreign hunk did ride along and it is already pushed: **do not rewrite
history** (another session may have built on it). Record the provenance in a
follow-up commit naming the stray file and its real owner — see `3f9923c9` for
the shape.

**Never run a session, `claude rc`, sops, kubectl or git as root in this
worktree.** On 2026-09-25/26 a `claude rc` started from a `sudo -s` iTerm shell
spawned every remote session as root; its writes left root-owned files, dirs
and `.git/objects` that broke pre-commit (PermissionError) and rebase for all
other sessions. `.githooks/lib/ownership-guard.sh` (pre-commit + pre-rebase)
now refuses root and prints the fix: `sudo chown -R mu:staff <repo>`.

Other rules that still apply: work directly on `main` (no feature branches in
this repo), stage specific hunks rather than whole files, and never
`git add -A`.

## SOPS Encryption Rules

### File Naming Convention
- When encrypting files with sops, filenames must end with `.sops` extension
- Example: `config.sops.yaml`, `secret.sops.json`
- Never commit unencrypted secrets to the repository

### SOPS Configuration Overview
The repository uses path-based encryption rules defined in `.sops.yaml`:
- **Kubernetes secrets**: `kubernetes/**/*.sops.yaml` - encrypts only `data` and `stringData` fields
- **Talos configs**: `talos/**/*.sops.yaml` - encrypts entire file
- **Age key**: `age1nw624gkjpl0sattullahnekdswjcvsgarf8gwwyf9jdqc0zm9enqyp2pf6`

### Correct Workflow for Encrypting Secrets

**CRITICAL**: SOPS creation rules are path-based. You MUST encrypt files that are already in the correct repository path.

#### ❌ WRONG: Encrypting from /tmp
```bash
# DON'T: This will fail with "error loading config: no matching creation rules found"
sops -d kubernetes/apps/namespace/app/secret.sops.yaml > /tmp/secret.yaml
# Edit /tmp/secret.yaml
sops -e /tmp/secret.yaml > kubernetes/apps/namespace/app/secret.sops.yaml
# ❌ FAILS: /tmp/secret.yaml doesn't match any path_regex rules
```

#### ✅ CORRECT: Encrypt in Repository Path
```bash
# Method 1: Edit encrypted file directly (preferred for small changes)
sops kubernetes/apps/namespace/app/secret.sops.yaml
# Opens in $EDITOR, auto-encrypts on save

# Method 2: Decrypt, copy to repo path, encrypt in place (for complex edits)
sops -d kubernetes/apps/namespace/app/secret.sops.yaml > /tmp/secret.yaml
# Edit /tmp/secret.yaml with your changes
cp /tmp/secret.yaml kubernetes/apps/namespace/app/secret-new.sops.yaml
sops -e -i kubernetes/apps/namespace/app/secret-new.sops.yaml
mv kubernetes/apps/namespace/app/secret-new.sops.yaml kubernetes/apps/namespace/app/secret.sops.yaml
rm /tmp/secret.yaml  # Clean up
```

#### Example: Updating pgAdmin Secret
```bash
# Step 1: Decrypt to temporary location for editing
sops -d kubernetes/apps/databases/pgadmin/app/secret.sops.yaml > /tmp/pgadmin-secret.yaml

# Step 2: Edit the decrypted file
# (Make your changes to /tmp/pgadmin-secret.yaml)

# Step 3: Copy to repository path with .sops.yaml extension
cp /tmp/pgadmin-secret.yaml kubernetes/apps/databases/pgadmin/app/secret-new.sops.yaml

# Step 4: Encrypt in place (file must be in kubernetes/ path)
sops -e -i kubernetes/apps/databases/pgadmin/app/secret-new.sops.yaml

# Step 5: Replace old encrypted file
mv kubernetes/apps/databases/pgadmin/app/secret-new.sops.yaml kubernetes/apps/databases/pgadmin/app/secret.sops.yaml

# Step 6: Clean up temporary files
rm -f /tmp/pgadmin-secret.yaml
```

### Common SOPS Errors and Solutions

#### Error: "error loading config: no matching creation rules found"
**Cause**: Trying to encrypt a file outside the `kubernetes/` or `talos/` directory paths.

**Solution**: Copy the file to the correct repository path before encrypting:
```bash
# Wrong: sops -e /tmp/file.yaml > kubernetes/apps/...
# Right: cp /tmp/file.yaml kubernetes/apps/... && sops -e -i kubernetes/apps/...
```

#### Error: "sops metadata not found"
**Cause**: Trying to use `sops --set` on a file that isn't encrypted yet.

**Solution**: Use direct editing or the encrypt-in-place workflow above.

#### Error: File encrypted but Flux can't decrypt
**Cause**: Age key not available in Flux namespace or incorrect encryption regex.

**Solution**:
- Verify age key secret exists: `kubectl get secret sops-age -n flux-system`
- Check encryption regex matches: Kubernetes secrets should only encrypt `data` and `stringData` fields

### Quick Reference Commands

```bash
# Edit encrypted file directly (opens in editor)
sops kubernetes/apps/namespace/app/secret.sops.yaml

# View encrypted file contents without editing
sops -d kubernetes/apps/namespace/app/secret.sops.yaml

# Verify file is properly encrypted
head -20 kubernetes/apps/namespace/app/secret.sops.yaml | grep "sops:"

# Re-encrypt file with updated keys (if age key changes)
sops updatekeys kubernetes/apps/namespace/app/secret.sops.yaml
```

## Information Security
- This repository is public, so never commit secret domains, URLs, or other sensitive information
- All secrets and sensitive data must be encrypted using SOPS before committing
- Ensure no credentials, API keys, or configuration details are exposed in the repository
- **Vulnerability detail is sensitive information too.** CVE IDs, per-image
  vulnerability counts, exploitability notes, and exposure detail for issues that
  are **not yet fixed** must NOT be committed — not in `runbooks/maintenance/plans/*.md`,
  not in docs, not in commit messages. They belong on the `sweep_findings` record
  in sweep_history Postgres; committed files carry a `security_ref: F-xxxxxxxx`
  reference instead. The test: *does this say what is currently unfixed, on a
  specific service we run?* Both → DB only. Full boundary, tooling, and the
  publishable/not-publishable table: **`docs/sops/vulnerability-disclosure.md`**.
  Edit with `runbooks/policy-cli.py finding {list,show,ref,add,detail}`.

### Third-party image CVEs: we bump, we never rebuild (operator rule, 2026-09-06)

**We consume upstream container images. We do not rebuild them to patch CVEs —
we wait for upstream to ship a fixed tag.** So the only remediation this
household performs for a third-party image is *bump to a newer tag*, and when
no newer tag exists there is no action available, however alarming the count.

This is why `security-check.py` gates fixable-CVE findings on
`_newer_upstream_tag_exists()` before rating them actionable, and emits
already-newest images as ACCEPTED under `[AR-029]` instead. That branch is the
rule, in code.

**Do NOT propose these in response to an already-newest finding:** building our
own image, pinning a patched base layer, or vendoring a fixed dependency. They
are all "rebuild" wearing another name.

**What IS in scope** when an already-newest image is genuinely unacceptable: a
variant/base switch (e.g. `-alpine` → `-debian`), replacing the component, or a
compensating control (drop its HTTPRoute, gate it behind Authentik, restrict its
network policy). `_UNBUMPABLE_CRIT_ESCALATE` escalates to a human decision
rather than absorbing it silently.

**THE EXCEPTION — our own images.** ~32 images under
`ghcr.io/nachtschatt3n/**` are BUILT BY US. For those, "wait for upstream" is a
category error: we *are* upstream, a rebuild is exactly the remedy, and it is
entirely within our control. A fixable CVE in a self-built image is ordinary
work queue, never an AR-029 acceptance (F-3355f834). The same applies to any
image whose Dockerfile lives in a repo we own.

**Reading the counts.** A raw Trivy CRITICAL is not this household's
`critical`. That tier means *external-unauth AND exploited-in-the-wild (CISA
KEV) AND real vuln*, and `runbooks/lib/risk_model.py` applies it — a
never-exploited CVE on an internal image is MEDIUM. Quote the board's
contextual tier, not `sweep_findings.severity`, or you will report criticals
that page nobody. Measured 2026-09-06: the raw count was in double digits while
the contextual count was zero — the board is the source of truth for what
pages.

## Operator-Curated Policy lives in sweep_history Postgres

Since 2026-05-27, four categories of operator decisions live in the cluster
DB, **not** in git:

| Table | What | Edit |
|---|---|---|
| `accepted_risks` | AR-NNN risk register (was `docs/security-accepted-risks.md`) | `runbooks/policy-cli.py risk` |
| `slo_definitions` | SLO targets (was `runbooks/slo-catalog.yaml`) | `runbooks/policy-cli.py slo` |
| `noise_suppressions` | known-recurring noise (was `runbooks/noise_allowlist.yaml`) | `runbooks/policy-cli.py noise` |
| `security_acceptances` | git-history + ingress allowlists (was `runbooks/security_check_acceptances.py`) | `runbooks/policy-cli.py sec` |

**An AR `description` is a SUBSTRING NEEDLE matched against finding titles, not
prose.** Preview it with `runbooks/policy-cli.py risk match --description '…'`
BEFORE `risk add`, and put the reasoning in `--justification`. A description
written as an explanation matches nothing and silently suppresses nothing — that
has shipped three times. `risk add` now refuses an inert, over-broad, or
drift-unstable needle; scope to the major line (`postgres:17.`, `node:22.`) so it
survives patch drift and lapses at the major boundary as the re-review trigger.

**Every AR expires (F-d5486ff1, 2026-09-28).** `risk add` refuses without
`--expires YYYY-MM-DD` (max 180 days out; `--no-expiry` is withdrawn and a
deadline cannot be cleared). 14 days before the date the AR shows as an
`AR-RENEW?` line on the sweep board and in the weekly ops retro; renew it
consciously with `risk renew AR-0xx` (default +90d). An AR nobody renews is
AUTO-DISABLED by the sweep (`metadata.disabled_reason=expired`) and its findings
re-surface at their own severity. Never renew an AR silently or in bulk to clear
the board — each renewal is a decision. Retire with
`risk disable AR-0xx --reason '…'` (reason required, kept on the row). Full
lifecycle: `docs/sops/policy-cli.md`.

Browse: `https://sweep.<DOMAIN>/policies/`. JSON API at
`/api/policies/{accepted-risks,slos,noise,security}`.

Audit scripts (security-check.py, slo-check.py, health-check.sh) load policy
via the `SWEEP_PG_DSN` env var that `runbooks/sweep-run.py` sets up
automatically (port-forwards postgresql, decodes the secret). No need to
pass DSN manually unless you're running a script in isolation.

## Storage Safety — DESTRUCTIVE PVC OPERATIONS

**Source of truth: `docs/sops/storage-safety.md`. Read it before any storage delete.**

On 2026-04-26, a routine `kubectl delete pvc` on a `cifs-jellyfin-media`-class PVC (subdir=`/`, reclaim=`Delete`) recursively wiped ~4.7 TB of the SMB share in 17 minutes. This must not happen again.

**Hard rules (verbatim in `.claude/agents/cluster-ops-agent.md` and the SOP):**

1. **No CIFS/SMB/NFS PVC deletes without 3-step pre-flight.** Inspect `spec.csi.volumeAttributes.subdir`, `spec.persistentVolumeReclaimPolicy`, and the StorageClass before the action. If `subdir` is `/`/empty/`..`-traversed: **STOP — regardless of `reclaimPolicy`.** (The old rule also required `reclaimPolicy == Delete`, which made it unreachable: every CIFS class here is `Retain`, so a root-subdir PVC fell through to "safe". `subdir` is structural; `reclaim` is one `kubectl edit sc` from catastrophic.) Patch the PV to `Retain` first, or surface to the user with inventory and ask explicit go/no-go.
2. **"Tear down the Job + PVC" is not routine for shared-fs PVCs.** Blast radius is set by the StorageClass, not the brief.
3. **All 21 CIFS classes are `reclaimPolicy: Retain` (re-verified live 2026-11-16; `cifs-scrypted-media` was pruned with scrypted-nvr on 2026-10-04, `cifs-github-mirror` and `cifs-unifi-backup` added 2026-11-16, `cifs-db-dumps` 2026-11-17)**, so a PVC delete today leaves data intact. The tiers below are blast radius **if reclaim were ever `Delete`**. **Catastrophic** (would wipe the whole shared export): `cifs-jellyfin-media`, `cifs-plex-media` — the only two with `subdir: /`, on `//NAS/media`. **Severe** (would wipe one app's data): `cifs-frigate-media`, `cifs-icloud-docker-{mu,andrea}`, `cifs-jdownloader-media`, `cifs-makemkv-media`, `cifs-tube-archivist-media`, `cifs-nextcloud-data`, `cifs-paperless-{consume,export,inbox,log,media}`, `cifs-immich-cache`, `cifs-immich-icloud-backup`, `cifs-opencode-andreamosteller`, `cifs-penpot-assets`, `cifs-github-mirror`, `cifs-unifi-backup`, `cifs-db-dumps`. **`cifs-immich-icloud-backup` is broader than it looks**: its subdir is `icloud-backup`, the PARENT of both `icloud-backup/mu` and `icloud-backup/andrea`, so it spans BOTH Apple IDs' backups rather than one app's data — it is mounted `ro` by both consumers, which is the mitigation, not the tier. This list is all 20 (2 catastrophic + 18 severe); if it ever names fewer than the live count, treat the gap as unassessed rather than safe. Full table with sources/subdirs in `docs/sops/storage-safety.md`.
4. **Sub-agent dispatch propagates these rules verbatim.** Do not assume a sub-agent will self-discover the risk.
5. **New StorageClasses must not pair `subdir: /` with `reclaim: Delete`.** Prefer `Retain` for any class pointing at user data. Update the table in `docs/sops/storage-safety.md` in the same PR.

Pre-flight one-liner:

```bash
PV=$(kubectl -n $NS get pvc $PVC -o jsonpath='{.spec.volumeName}') && \
  kubectl get pv $PV -o jsonpath='{.spec.csi.volumeAttributes}' | jq && \
  echo "reclaim=$(kubectl get pv $PV -o jsonpath='{.spec.persistentVolumeReclaimPolicy}')"
```

## Best Practices
- Use kubectl and talosctl commands to debug cluster state rather than console output
- Prefer YAML schemas for configuration files over JSON where possible
- Follow kebab-case naming for files and directories, snake_case for variables/functions
- Use task commands for common operations like validating templates or running tests

## AI & App/Infra References

Detailed AI/Ollama operational guidance has been moved to:
- `docs/sops/ai-integration.md`

Application inventory and service-level context:
- `docs/applications.md`

Infrastructure and topology reference:
- `docs/infrastructure.md`

Zigbee2MQTT operations (permit_join API, device removal pre-flight, DB-injection recovery for CC2652-class router interview failures, backup/restore):
- `docs/sops/zigbee2mqtt.md`
- Sub-agent: `zigbee-agent` (global, `~/.claude/agents/zigbee-agent.md`) — SLZB-06P10 coordinator + SLZB-06 router topology, coordinator crash/socket-drop playbook, SLZB firmware-update impact, mesh-health snapshot. Delegates cluster mutations to cberg-agent/cluster-ops-agent and HA/firmware-flash to ha-agent.

Shared agent browser (camofox-browser, `ai` namespace): Claude Code reaches it through the `camofox` MCP server, which runs `runbooks/camofox-mcp.py` (a guard that gives each session its own `claude-*` userId, lets at most 2 Mac sessions browse at once, caps tabs at 2 per session including popups, and blocks cross-agent routes). Never call the camofox REST API directly or reuse an OpenClaw agent's userId; rules and setup:
- `docs/sops/camofox-browser.md`

Document management (paperless-ngx: Epson ES-580W scanner → SMB inbox → validator → consume pipeline, email ingestion, native AI (LLM suggestions + RAG, retired the paperless-gpt/paperless-ai sidecars 2026-08-24), OCR tuning `deu+eng`/`force`/rotate, library curation):
- `docs/sops/paperless.md`
- Sub-agent: `paperless-agent` (global, `~/.claude/agents/paperless-agent.md`) — full ingestion-pipeline context, hard rules (OCR_MODE=force ⇒ 6Gi/OOM, inline-PDF email gotcha, rotate-both-tesseract for flipped pages, native AI is DB-stored config not GitOps), "check paperless" health snapshot. Delegates cluster/PVC/manifest changes to cberg-agent/cluster-ops-agent, Ollama models to ollama-agent, scanner PoE/VLAN to unifi-agent.

Media library curation (Plex / Jellyfin / Tube Archivist layout, naming, sidecar standards, intake-from-jdownloader workflow, audit thresholds):
- `docs/sops/media-library-standards.md`
- Sub-agent: `.claude/agents/media-manager.md`
- Operator runbook: `runbooks/media-manager.md`

**Media privacy rule (public repo):** never name specific media titles (movies, TV shows, music artists/albums/tracks, YouTube channels) in any committed artifact — commit messages, docs, runbook outputs, audit reports, PR bodies. Use placeholders (`<movie>`, `<show>`, `Title (Year)`, `Show - SXXEYY`). Counts (`+26 episodes`) are fine; names are not.

## New Deployment Blueprint

Use `docs/sops/new-deployment-blueprint.md` as the default SOP for any new application rollout.

Minimum mandatory rules:
- Use GitOps only: change manifests in git, push, and rely on Flux webhook flow (no direct cluster edits and no manual reconcile by default)
- Follow code/style standards from this file (naming, formatting, schema-first config, secret handling)
- Follow namespace placement and directory structure rules from `docs/applications.md` and `docs/infrastructure.md`
- **Expose every HTTP(S) app with an `HTTPRoute`, never an `Ingress`.** ingress-nginx was DELETED on 2026-09-07 (`ad1ea7c2`) — there are zero `Ingress` objects, zero `IngressClass` objects and no ingress controller in this cluster, so an `Ingress` is inert and the app is simply unreachable. `parentRefs` → Gateway `envoy-internal` (192.168.55.103, LAN-only) or `envoy-external` (192.168.55.104, internet-facing), both in namespace `network`, always `sectionName: https` (the `http` listener is owned cluster-wide by the `https-redirect` route, which 301s every host). Do NOT put `external-dns.alpha.kubernetes.io/target` on the route — external-dns reads it from the parent Gateway and silently ignores it on the route. Pattern: `docs/sops/gateway-api-httproute.md`
- Register all user-facing web apps in Homepage via `gethomepage.dev/*` annotations **and** the `gethomepage.dev/enabled` label **on the HTTPRoute** (Homepage runs `kubernetes.gateway: true`)
- Apply Longhorn storage-class rules (`longhorn` vs `longhorn-static`) from `docs/sops/longhorn.md`
- Execute rollout verification using the SOP test structure (deployment checks, health checks, security checks, rollback path)

## Network Architecture

### Physical Topology

**Internet Connection:**
- ISP: Deutsche Glasfaser (fiber)
- WAN1: 84.143.63.97 (Telekom) - Port 9
- WAN2: 100.93.84.20 (Glasfaser) - IPv6: 2a00:6020:1000:6c::5253 - Port 8

**Core Network Infrastructure:**
- **DMP-CBERG**: Main router/gateway (192.168.30.1, GbE uplink)
  - Connected to: Basement-SW-48 PoE via 10 GbE SFP+

**Switching Infrastructure:**
- **Basement-SW-48 PoE** (192.168.30.118) - 10 GbE SFP+ uplink
  - Provides PoE to access points and connects downstream switches
  - Connected devices:
    - Upstairs-AP-UAP AC LR (192.168.30.200)
    - Hallway-AP-U6 Pro (192.168.30.205)
    - Guest Room USW SW-8 (192.168.30.165, GbE)
    - Basement-SW-24-PoE (192.168.30.220, 10 GbE SFP+)
    - Basement-AP-U6+ (192.168.30.212)
    - U7 Pro (192.168.30.148)
    - Living Room-01-SW-5 (192.168.30.115, GbE)
    - Living Room-02-SW-5 (192.168.30.100, GbE)

- **Basement-SW-24-PoE** (192.168.30.220) - 10 GbE SFP+ uplink
  - Connected Kubernetes cluster nodes:
    - K8s-nuc14-01
    - K8s-nuc14-02
    - K8s-nuc14-03

**Storage:**
- **UNAS-CBERG** (192.168.55.240) - 10 GbE SFP+ connection, **k8s-network VLAN 55** (moved off Servers VLAN 10 on 2026-06-07 so NAS↔node storage is L2-switched, not routed through the gateway — fixed the ~1 Gbit inter-VLAN cap, now 2.5 GbE line rate. See `docs/sops/cifs-mount-options.md`.)

### VLAN and Network Segmentation

| VLAN ID | Network Name | Subnet | IPv6 Subnet | DHCP Range | Purpose |
|---------|--------------|--------|-------------|------------|---------|
| 1 | Trusted | 192.168.30.0/24 | 2a00:6020:ad52:4300::/64 | 14/101 leases | Network infrastructure, trusted admin devices |
| 2 | USA-Peer | 192.168.60.0/24 | - | 1/249 leases | VPN/peering connections |
| ~~10~~ | ~~Servers~~ | ~~192.168.31.0/24~~ | — | — | **RETIRED 2026-06-07** — folded into VLAN 55. NAS + SolarFocus heater moved to VLAN 55 (.240/.241); old K3s pi-cluster, AdGuard@NAS, old PiKVM, CC2652 zigbee hub decommissioned. Kept here for history. |
| 20 | Trusted-Devices | 192.168.50.0/24 | 2a00:6020:ad52:4302::/64 | 7/101 leases | Trusted client devices |
| 30 | IoT | 192.168.32.0/23 | 2a00:6020:ad52:4303::/64 | 102/499 leases | IoT devices, smart home |
| 40 | Clients-Guests-Untrusted | 192.168.34.0/24 | - | 1/191 leases | Guest and untrusted devices |
| 55 | k8s-network | 192.168.55.0/24 | 2a00:6020:ad52:4304::/64 | 0/11 leases | Kubernetes cluster nodes + storage servers (NAS @ .240). Cilium LB pool .2-.10/.14-.199/.211-.239; nodes .11-.13; DHCP .200-.210; **physical servers reserved .240-.254** |

### WiFi Networks

| SSID | Network (VLAN) | Bands | Clients | Security |
|------|----------------|-------|---------|----------|
| cberg-trusted-clients | Trusted-Devices (20) | 2.4 GHz, 5 GHz, 6 GHz | 6 | WPA2/WPA3 |
| cberg-guests | Clients-Guests-Untrusted (40) | 2.4 GHz, 5 GHz | 1 | WPA2 |
| cberg-iot | IoT (30) | 2.4 GHz | 74 | WPA2 |
| Cberg-usa | USA-Peer (2) | 2.4 GHz, 5 GHz, 6 GHz | 1 | WPA2/WPA3 |

**Access Points:**
- Upstairs-AP-UAP AC LR (192.168.30.200) - GbE, legacy AC
- Hallway-AP-U6 Pro (192.168.30.205) - GbE, WiFi 6
- Basement-AP-U6+ (192.168.30.212) - GbE, WiFi 6
- U7 Pro (192.168.30.148) - GbE, WiFi 7

### mDNS Configuration

**Gateway mDNS Proxy:** Custom scope enabled for cross-VLAN mDNS resolution

**VLAN Scope (mDNS bridging enabled):**
- Trusted (1)
- Trusted-Devices (20)
- IoT (30)
- k8s-network (55)
- USA-Peer (2)

**Excluded from mDNS:**
- Clients-Guests-Untrusted (40) - isolated guest network

### Kubernetes Cluster Network

**Cluster Nodes:**
- All three nodes connected to Basement-SW-24-PoE via GbE
- Node IPs assigned from k8s-network (192.168.55.0/24, VLAN 55)
- Dedicated network segment isolated from other VLANs

**Inter-VLAN Access:**
- NAS storage (192.168.55.240) is **on VLAN 55 itself** — node↔NAS traffic is L2-switched (no gateway hop). Do NOT put bulk storage behind inter-VLAN routing: the UDM-Pro caps a routed flow at ~1 Gbit/s (CPU routing, offload off), which is why the NAS was moved onto VLAN 55.
- Kubernetes services still routed cross-VLAN to:
  - IoT VLAN (30) - for home automation integrations
  - Trusted VLAN (1) - for network management
- Gateway routing and firewall rules control cross-VLAN access

### Network Security Posture

**Default Security:** Allow All (permissive internal routing)

**Network Isolation:**
- Guest network (VLAN 40) isolated from internal networks
- IoT devices (VLAN 30) segmented but accessible for integrations
- Kubernetes cluster (VLAN 55) on dedicated segment with controlled access
- Server infrastructure (VLAN 10) on separate segment

**IPv6:**
- Dual-stack enabled on most networks (Trusted, IoT, Trusted-Devices, k8s-network)
- Guest and USA-Peer networks IPv4-only

### Network Debugging Commands

#### Basic Network Connectivity
```bash
# Check UniFi controller connectivity
ping 192.168.30.1

# Check Kubernetes node connectivity
ping 192.168.55.{node-ip}

# Check NAS connectivity
ping 192.168.55.240

# Verify cross-VLAN routing
traceroute {destination-ip}

# Check DNS resolution (default DNS server: AdGuard Home at 192.168.55.5)
nslookup {hostname}
dig {hostname}
dig @192.168.55.5 {hostname}

# Check network interfaces on nodes (via kubectl exec or talosctl)
kubectl exec -n {namespace} {pod} -- ip addr
kubectl exec -n {namespace} {pod} -- ip route
```

#### UniFi Network Diagnostics (unifictl)

**Prerequisites:**
```bash
# Configure unifictl for local controller access (run once)
unifictl login \
  --controller-url https://192.168.30.1:8443 \
  --username cli-adm \
  --site default \
  --scope user
# (enter password when prompted)
```

**Network Health & Status:**
```bash
# Overall network health
unifictl local health get

# WAN connectivity status
unifictl local wan get

# Network events (alerts, warnings)
unifictl local event list

# Recent events filtered
unifictl local event list -o json | jq '.[] | select(.key | contains("EVT_"))'

# Comprehensive network diagnostics (multi-endpoint)
unifictl local diagnose network

# WiFi performance diagnostics
unifictl local diagnose wifi

# System log critical entries
unifictl local log critical
```

**Device Monitoring:**
```bash
# List all network devices (switches, APs, gateway)
unifictl local device list

# Filter by device type
unifictl local device list --filter "SW"      # Switches
unifictl local device list --filter "AP"      # Access Points
unifictl local device list --filter "UDM"     # Gateway

# Watch devices in real-time (refresh every 5s)
unifictl local device list --watch 5

# Export device inventory to CSV
unifictl local device list -o csv > /tmp/devices.csv

# Rogue AP detection (returns ALL neighbour APs — hundreds; only an
# evil-twin broadcasting one of OUR SSIDs is a real finding)
unifictl local stat rogueap

# IPS/IDS threat-management alarms (the main UniFi threat signal; 5.5.0+)
unifictl local stat alarm                    # active alarms
unifictl local stat alarm --archived         # include archived

# Controller admin-access audit trail — who logged in, source IP, platform (5.5.0+)
unifictl local log admin-activity --limit 20

# System logs (modern UniFi-OS endpoints, fixed in 5.5.0+)
unifictl local log critical
unifictl local log device-alert
unifictl local event list
```

> UniFi decoders and rules ARE deployed to Wazuh
> (`kubernetes/apps/security/wazuh/app/unifi-decoder-configmap.yaml`, from
> mattsimpson/unifi-wazuh since `180bd2a3`, 2026-05-08). This line used to
> claim no `unifi` decoder existed, which is false and has misdirected
> triage. What is NOT established is that events actually ARRIVE: AP remote
> syslog forwarding is unconfirmed and no hostapd-class alerts have been
> observed, so treat Wazuh UniFi coverage as present-but-unverified and keep
> UniFi threat
> monitoring is done natively via unifictl in the sweep's security-check
> (`stat alarm` IPS/IDS · `stat rogueap` evil-twin · `log admin-activity`
> audit). Requires unifictl ≥ 5.5.0 (`.mise.toml` pin); the legacy
> `event list`/`log` endpoints 404 on this firmware before that release.
>
> **unifictl "login problem" triage rule (2026-07-12):** a reported
> session-expired / 429-lockout is often a transient fluke. Before declaring
> unifictl auth dead, run `unifictl local health get` — it uses the CACHED
> session and never touches the rate-limited `/api/auth/login`. If it returns
> data, auth is fine (false positive). Never retry logins into a 429 (the
> per-IP window slides shut on its own; retries extend it), and never run
> interactive `unifictl login` from an agent — operator-only. Full triage:
> `docs/sops/unifi-controller-rate-limit.md` §4.4.

**Client Connectivity:**
```bash
# List all connected clients (default limit 30)
unifictl local client list

# Filter by connection type
unifictl local client list --wired
unifictl local client list --wireless

# Show blocked clients
unifictl local client list --blocked

# Watch clients in real-time
unifictl local client list --watch 5

# Top bandwidth consumers
unifictl local top-client list --limit 20
unifictl local top-device list --limit 10

# Correlate all data for a specific client
unifictl local correlate client <MAC>

# Diagnose a specific client's connectivity
unifictl local diagnose client <MAC>
```

**Network Configuration:**
```bash
# List VLANs/networks
unifictl local network list

# List WiFi networks (SSIDs)
unifictl local wlan list

# List firewall rules
unifictl local firewall-rule list

# List firewall groups
unifictl local firewall-group list

# Port profiles (switch port configurations)
unifictl local port-profile list

# Security settings
unifictl local security get
```

**Traffic Analysis:**
```bash
# DPI (Deep Packet Inspection) summary
unifictl local dpi get

# Top clients by traffic
unifictl local top-client list --limit 10 -o json

# WiFi connectivity statistics
unifictl local wifi connectivity

# Time-series traffic data for trend analysis
unifictl local time-series traffic
unifictl local time-series wifi
```

**Device Management:**
```bash
# Get specific device details
unifictl local device get <MAC>

# Restart a device
unifictl local device restart <MAC>

# Adopt an unadopted device
unifictl local device adopt <MAC>

# Upgrade device firmware -- manual, ONE device at a time, sun-attended only, never
# bulk/"Update All", never in the same slot as a Talos node roll, etcd gate around each
# core switch: docs/sops/unifi-device-firmware.md
unifictl local device upgrade <MAC>

# Bulk adopt all unadopted devices
unifictl local device adopt-all

# Correlate all data for a device or AP
unifictl local correlate device <MAC>
unifictl local correlate ap <MAC>
```

**Client Management:**
```bash
# Block a client
unifictl local client block <MAC>

# Unblock a client
unifictl local client unblock <MAC>

# Force reconnect a client
unifictl local client reconnect <MAC>

# View client connection history
unifictl local client history <MAC>
```

**Troubleshooting Workflows:**
```bash
# Check for network issues
unifictl local health get -o json | jq '.subsystems[] | select(.status != "ok")'

# Find offline devices
unifictl local device list -o json | jq -r '.[] | select(.state != 1) | "\(.name): \(.state_txt)"'

# Check for high client count on specific AP
unifictl local device list --filter "Hallway-AP" -o json | jq '.[].num_sta'

# Export all configuration for backup
unifictl local network list -o csv > /tmp/networks-backup.csv
unifictl local wlan list -o csv > /tmp/wlans-backup.csv
unifictl local firewall-rule list -o csv > /tmp/firewall-backup.csv
```

**Output Formats:**
```bash
# Pretty table (default, human-readable)
unifictl local device list

# JSON (for scripting and jq processing)
unifictl local device list -o json

# CSV (for spreadsheets and reporting)
unifictl local device list -o csv

# Raw API response
unifictl local device list -o raw

# LLM-optimized (schema + summaries)
unifictl local device list -o llm
```

## Longhorn Storage Management

Full SOP (storage class selection, dynamic vs static volume creation,
volumeHandle patterns, common mistakes, debugging commands):
**[`docs/sops/longhorn.md`](docs/sops/longhorn.md)**.

Quick agent rules (anything more, read the SOP):

- **Default: `longhorn-static` with a SPEAKING PV NAME.** Volumes must be
  identifiable without a lookup: Longhorn's UI, its backup list, and every
  disaster-recovery procedure key on the **PV** name, so a `pvc-<uuid>` PV
  forces a `claimRef` lookup at exactly the moment you are under pressure.
  The Longhorn `Volume`, the `PV`, the PVC's `volumeName`, the PV's
  `volumeHandle` and the PVC name must **all be the same identifier**
  (`{app}-{purpose}`, e.g. `pgadmin-data`, `home-assistant-config`).
  This is already the house majority: 60 static / 33 dynamic, 58 named PVs
  (verified live 2026-09-11).
- **Use `longhorn` (dynamic, UUID PV) ONLY when a name is impossible:**
  StatefulSet `volumeClaimTemplates` (one PVC per replica, generated at
  scale time — you cannot pre-create PVs for replicas that do not exist
  yet), or genuinely ephemeral/recreatable scratch data.
- **The Longhorn `Volume` CR needs its OWN Flux Kustomization** (no
  `targetNamespace`): the app Kustomization's `targetNamespace` silently
  overrides the CR's `namespace: storage` and creates a broken duplicate
  Longhorn ignores. Preferred pattern (since 2026-12-03, `ai/phonon-tts`): a
  second `Kustomization` in `ks.yaml` pointing at a `volume/` directory, the
  Volume annotated `kustomize.toolkit.fluxcd.io/prune: disabled`, the app
  Kustomization `dependsOn` it — fully GitOps, no manual apply. Older apps
  still keep `longhorn-volume.yaml` out of the app kustomization and apply it by
  hand. A missing Volume leaves the PVC `Pending` — that is the expected
  failure, not a reason to fall back to dynamic.
- Storage Debugging entry point:
  ```bash
  kubectl get volume -n storage              # all Longhorn volumes
  kubectl get pv,pvc -A | grep <app>         # bindings
  ```

- **A single-replica Deployment mounting an RWO Longhorn PVC MUST NOT use
  the default `RollingUpdate`.** `maxSurge` rounds UP to 1 at
  `replicas: 1`, so the replacement pod is scheduled before the old one
  releases the volume; if it lands on another node it blocks forever on
  `Multi-Attach`. It clears only when a retry happens to co-schedule
  onto the attachment node — a scheduling lottery, so it looks
  intermittent and different every time. Use `strategy: Recreate` (or
  `maxSurge: 0`). **The values key is chart-specific** — `strategy`,
  `updateStrategy`, `mongodb.updateStrategy` — so verify the RENDERED
  Deployment, never the HelmRelease's Ready status. StatefulSets are
  immune. CIFS/SMB PVCs are unaffected (`smb.csi.k8s.io` sets
  `attachRequired: false`). Full SOP:
  [`docs/sops/longhorn-rwo-multi-attach.md`](docs/sops/longhorn-rwo-multi-attach.md).

For destructive operations on CIFS/SMB/NFS PVCs see "Storage Safety"
above and the full procedure in
[`docs/sops/storage-safety.md`](docs/sops/storage-safety.md).

## Monitoring & Debugging

Full SOP (Prometheus access, Grafana, Alertmanager, ELK stack, Uptime
Kuma, Headlamp, Unpoller, plus Event Log / JSON Parsing / Flux
debugging patterns):
**[`docs/sops/monitoring.md`](docs/sops/monitoring.md)**.

Agent quick-reference (the recipes I actually use mid-session):

```bash
# Port-forward Prometheus + list firing alerts (sans Watchdog noise)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 &
curl -s http://localhost:9090/api/v1/alerts | grep -o '"alertname":"[^"]*"' | grep -vE 'Watchdog|InfoInhibitor' | sort -u

# Scrape-target health one-liner
curl -s http://localhost:9090/api/v1/targets | python3 -c "
import sys, json
t = json.load(sys.stdin)['data']['activeTargets']
print(f'Total: {len(t)}, Up: {sum(1 for x in t if x[\"health\"]==\"up\")}')"

# Recent cluster warnings
kubectl get events -A --field-selector type=Warning --sort-by='.lastTimestamp' | tail -30

# Flux sanity (one-liner each)
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'

# Longhorn backup state (from CronJob `storage/daily-backup-all-volumes` @ 23:00 UTC,
# moved from 03:00 on 2026-10-13 so it finishes before the 03:30 nightly window,
# owned by the Longhorn RecurringJob of the same name)
# NOTE: lastBackupAt can lag one cycle — for a stale-looking volume, cross-check
# its newest Completed Backup CR (docs/sops/backup.md → "lastBackupAt Can Lag")
kubectl get volumes -n storage -o custom-columns=NAME:.metadata.name,LAST_BACKUP:.status.lastBackupAt --no-headers
```

### Always-on rules (do not move these to a SOP)

- **Prefer Python over jq** in pipes — jq's shell-escaping rules bite
  every time. `python3 -c "import sys, json; ..."` is more reliable.
- **Minimal container caveat**: `edot-collector` and similar slim
  images have no `cat` / `curl` / `wget`. Use `kubectl port-forward`
  + local curl instead of `kubectl exec -- curl ...`.

## Authentik Blueprint Management

Detailed Authentik blueprint workflows, UUIDs, routing patterns, and troubleshooting are documented in:
- `docs/sops/authentik.md`

Required policy in this AGENTS file:
- Always use blueprints (GitOps), never UI-only configuration.
- Keep Authentik blueprint data in `kubernetes/apps/kube-system/authentik/app/configmap.sops.yaml`.
- **EVERY Kubernetes outpost MUST set `kubernetes_disabled_components: [ingress]` — including the `managed:` system outposts that have no blueprint file.** Otherwise Authentik's outpost controller publishes its OWN `Ingress` holding the app's hostname on the default ingress class — an object that exists in no git repo and carries no ownerRefs, so it is invisible to a repo grep and survives deleting the app's own routing. It has mis-routed a hostname three times, once costing 40 minutes on headlamp. Deleting that Ingress does not hold (the outpost recreates it); disabling the component does. See `docs/sops/authentik.md` §"Outpost-published Ingress". **Audit from the LIVE outpost list, never from a repo grep**: `rg kubernetes_disabled_components` enumerates the outposts we declared, not the outposts that exist. The `authentik Embedded Outpost` is created by authentik's own code (`authentik/outposts/apps.py`), had no blueprint, sat on the `Local Kubernetes Cluster` service connection with `[]`, and was invisible to every previous audit — a latent hostname hijack that only its 0 providers made harmless. It is now blueprinted (`embedded-outpost-blueprint.yaml`, bound on `managed:`); anything else with a Kubernetes service connection and `disabled=[]` must be fixed while its provider count is still 0. Re-check after every authentik upgrade — a code-created object can change its defaults with no signal in this repo. Audit command and the three preconditions for safely blueprinting a managed object: `docs/sops/authentik.md` §"The rule covers MANAGED/SYSTEM outposts too".

## Documentation Conventions

### Folder Structure

```
runbooks/                        # Recurring operational procedures + their scripts
  version-check.md               # How to run the version check tool
  health-check.md                # Cluster health check procedure
  check-all-versions.py          # Version check script (primary tool)
  extract-current-versions.sh    # Basic extraction script (no update checking)
  check-versions.sh              # Legacy bash version check script
  version-check-current.md       # Auto-generated by runbooks/check-all-versions.py (do not hand-edit)
  health-check-current.md        # Latest health check output (do not hand-edit)
  tests/                         # Regression tests for runbook scripts (run directly with python3)
docs/
  troubleshooting/               # Active investigations — delete when resolved
    <topic>-plan.md              # Analysis and options for an ongoing issue
    <topic>-setup.md             # Reference/setup guide for a specific integration
```

### When to Create a Doc

| Situation | Where |
|-----------|-------|
| Recurring task that needs a procedure + script | `runbooks/<name>.md` (+ script alongside) |
| Active investigation or open issue (multi-session) | `docs/troubleshooting/<topic>-plan.md` |
| Integration reference guide with ongoing value | `docs/troubleshooting/<topic>-setup.md` |
| One-time migration, completed cleanup, resolved incident | Don't create — use a commit message |
| Auto-generated current state snapshot | `runbooks/*-current.md` (script-owned) |

### Lifecycle Rules

- **Runbooks**: permanent, updated in-place as procedures evolve
- **Troubleshooting docs**: delete when the issue is resolved or the integration is stable
- **`*-current.md` files**: auto-generated, never hand-edited; overwritten on next run
- **Do NOT create** point-in-time status reports, per-session health snapshots, or migration logs — use git commit messages instead

### Current Progress / Session Notes

Do not create session-specific docs. Use:
- Git commit messages for decisions and completed steps
- `runbooks/health-check-current.md` for current cluster state
- `runbooks/version-check-current.md` for current version/Renovate PR status
- `docs/troubleshooting/` only for issues that span multiple sessions and need structured analysis

### Canonical Reference Docs

Use these docs as source-of-truth references instead of duplicating large operational detail in AGENTS:
- `docs/applications.md` for application inventory and app-level context
- `docs/infrastructure.md` for infrastructure, topology, and platform reference
- `docs/sops/` for operational SOPs (including new deployment blueprint, AI integration, and Authentik blueprint workflows)

### SOP Default Structure

All SOP documents under `docs/sops/` must follow the template at:
- `docs/sops/SOP-TEMPLATE.md`

Required sections in every SOP:
- Description
- Overview
- Blueprints (or `N/A` if not applicable)
- Operational Instructions
- Examples
- Verification Tests (to confirm it worked)
- Troubleshooting
- Diagnose Examples
- Health Check
- Security Check
- Rollback Plan

Versioning requirement:
- Use date versioning format `YYYY.MM.DD` (example: `2026.02.04`)
- Include `Version` and `Last Updated` fields in the SOP header

### SOP Discovery And Usage

Before implementing operational changes, discover and apply existing SOPs:
- List SOPs: `ls docs/sops/`
- Search by topic: `rg -n "<keyword>" docs/sops/*.md`
- View SOP titles: `rg -n "^# SOP:" docs/sops/*.md`

When using an SOP:
- Follow `Operational Instructions`
- Run `Verification Tests`
- Run `Health Check` and `Security Check`
- Keep a rollback path from `Rollback Plan`

If a reusable solution is found and no matching SOP exists:
- Create a new SOP in `docs/sops/<topic>.md` using `docs/sops/SOP-TEMPLATE.md`
- Fill all required sections
- Set date-based version (`YYYY.MM.DD`)

## Special Notes
- Cursor rules: Environment configurations from .cursor/rules/env.mdc
- Copilot instructions: Not found - follow general GitHub guidelines
- always generate strong passwords when you setup secrets
