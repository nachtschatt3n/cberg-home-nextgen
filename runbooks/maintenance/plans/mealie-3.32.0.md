---
plan_id: mealie-3.32.0
component: mealie
pr: 666                               # Renovate PR, OPEN since 2026-12-03 02:40Z; Renovate retitled it to "( v3.31.0 -> v3.33.0 )"
                                      # (last updated 2026-12-12 22:13Z, still only touches helmrelease.yaml).
                                      # The plan lands the bump by a direct commit on main (same tag edit + the window guards of section 3),
                                      # then closes #666 as superseded.
kind: image
current: "v3.31.0"                    # live on deployment/mealie and in git (re-measured 2026-12-14); /api/app/about reported v3.31.0 2026-12-03
target: "v3.33.0"                     # RE-PLANNED 2026-12-14 from v3.32.0 (refiner: minor-or-major-drift). GitHub release v3.33.0
                                      # published 2026-12-12 16:50Z, marked Latest, not a pre-release. CHANNEL RESOLVED: ghcr `latest`
                                      # and `v3.33.0` resolve to the same index digest sha256:43e341f29ce3... (measured 2026-12-14).
                                      # Image config created 2026-12-12T16:55:22Z (amd64). Alembic tree IDENTICAL to v3.32.0.
update_type: minor
risk: medium                          # Not low: two Alembic revisions (one backfills a NOT NULL column from existing meal-plan rows),
                                      # an internet-facing app, and a rollback that needs a DB step. Not high: additive schema with
                                      # downgrade functions, a 17 MB standalone database, a fresh proven dump first, the Chrome-108
                                      # scan of the v3.33.0 image already measured clean (section 1.1, 2026-12-14), 2 users.
                                      # v3.32.0 -> v3.33.0 adds NO revision and no settings change (compare read 2026-12-14).
est_duration_min: 52                  # pre-checks incl. the target-image Chrome-108 scan 12 + backup gate/restore proof 6 +
                                      # edit/commit/push 3 + Flux, Recreate, migration, Ready and the 10-min 3.6 alert poller 10 +
                                      # verification incl. fridge, login and the two HA readings 14 + release guards/settle 7.
                                      # Rollback, if needed, adds ~15 (section 5).
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/mealie              # image tag; upgrade.remediation disabled for the attempt, restored in 3.8
    - deployment/mealie               # Recreate (single replica, RWO mealie-data): 1-3 min hard outage of an internet-facing app
    - deployment/mealie-pg            # NOT restarted; schema migrated in place by Mealie's startup Alembic (2 revisions)
    - pvc/mealie-pg-data              # schema change + group_meal_plans.position backfill land here
    - pvc/mealie-data                 # read only (recipe images); no revision touches files
    - cronjob/mealie-shopping-sync    # SUSPENDED in git for the window (3.3), unsuspended after the 4.3 read-path gate
    - httproute/mealie                # unchanged; down only while the pod is
    - envoyextensionpolicy/mealie-array-polyfill   # unchanged; its injection into the NEW frontend is gate 4.4
  shared:
    - monitoring                      # 4.6 reads Prometheus/Alertmanager - the window's instrument
    - authentik                       # READ dependency only (the 4.5 OIDC login). Not perturbed.
    - gateway/envoy                   # READ dependency only: the Family Hub polyfill is an Envoy Lua filter on envoy-external.
                                      # No Gateway/route/policy edit; listed so an Envoy change in the same window is flagged.
    # NOT storage/longhorn: no PVC created/resized/deleted. No CIFS/SMB/NFS PVC is involved at all.
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): envoy-proxy-config-distroless-v1.40.0, envoy-proxy-config-distroless-v1.40.2, cilium-1.20.5, home-assistant-2026.11.3
  # The 4.4 fridge gate rides the Envoy Lua polyfill; the 4.5 login rides envoy-external + Authentik.
  - envoy-gateway-1.10.1              # draft (2026-12-14); changes the Envoy data plane that carries the Family Hub polyfill (4.4)
                                      # and the login (4.5); its conflicts_with already lists mealie-3.32.0 - reciprocal added here
  # Platform plans that re-render every app-template HelmRelease (this HR is one) or restart the substrate.
  - flux-oci-chart-sources            # vetted 2026-12-12, window sun-attended:2026-12-20
  - helm-drift-detection              # vetted 2026-12-12 (P1 warn only), window sat-attended:2026-12-19
  # Added at the 2026-12-14 review: app-template-5.4.0 (draft, risk low) re-labels office/mealie's HelmRelease to chart 5.4.0
  # in its B2 commit - the SAME file this plan edits (kubernetes/apps/office/mealie/app/helmrelease.yaml, line 12). It already
  # lists mealie-3.32.0. Not in the same window; an EARLIER window is fine (premise accepts 5.3.0 or 5.4.0, seds dry-tested on both).
  - app-template-5.4.0
  - longhorn-1.13.0                   # its section 4.4 restarts deploy/mealie as the attach probe
  # Round-2 review 2026-12-12: was missing. Full-detach plan (exclusive: true, draft, proposed sun-attended:2026-12-27): scales
  # deploy/mealie AND deploy/mealie-pg to 0 and back, suspends+restores cronjob/mealie-shopping-sync (would clobber this plan's
  # 3.3/3.8 suspend state), suspends helmrelease/mealie with 59 others, and uses deploy/mealie (mealie-data) as its 4.3 RWO
  # write probe. It does not list mealie-3.32.0; the scheduler should add the reciprocal entry there.
  - longhorn-priority-class-critical
  # Reciprocal: pgvector-fleet-1.0.0 (draft) already lists mealie-3.32.0 - it restarts office/affine-pg + office/sure-pg and
  # reads the same Prometheus in its section 4; listed here so the pair is symmetric for --validate and the scheduler.
  # Same-database-server reason: any future plan that changes the mealie-pg image confounds the migration and the restore
  # path and must be added here (none open on 2026-12-14; the PG19 roll is done).
  - pgvector-fleet-1.0.0
  - talos-linux-1.14.6
  # Same-night kube-prometheus-stack bump would blind 4.6 (the window's instrument); 2.1 still gates on kps lastDeployed in-window.
  - kube-prometheus-stack-94.7.1      # draft (2026-12-14); its conflicts_with already lists mealie-3.32.0 - reciprocal added here
  # Namespace-wide Alertmanager silence for office in its 2.7 would hide this plan's Mealie* alerts in 4.6.
  - nextcloud-notify-push-35.0.4      # draft; its conflicts_with already lists mealie-3.32.0 - reciprocal added 2026-12-14
  # mealie-shopping-sync pushes into Home Assistant; an HA restart in the same slot fails that Job (F-5c26f490 / F-004234b4).
  # The 4.5 gate is a real Authentik OIDC login; an Authentik server roll in the same slot makes a 4.5 failure unattributable.
  - authentik-2026.11.0               # draft; its conflicts_with already lists mealie-3.32.0 - reciprocal added 2026-12-14
exclusive: false
security_ref: F-3db1cd24              # security finding on v3.31.0; remedy is this bump (detail in sweep_findings only).
                                      # v3.33.0 is labelled a security release upstream (dependency swap, section 1.2).
capability_change: true               # HONEST: v3.31.0 -> v3.33.0 changes user-visible behaviour on a family-facing app. v3.33.0
                                      # adds: On-Hand foods in the Recipe Finder, manual edit/clear of "last made", new seeded units.
                                      # Carried from v3.32.0: redesigned homepage
                                      # filters, the favorites PAGE replaced by a filter (old links redirect), auto-search removed,
                                      # AI document import (PDF/Word/ODT), clipboard image paste, persisted meal-plan order, and a new
                                      # opt-in OIDC RP-initiated logout (OIDC_SIGNOUT_ENABLED, default False, we do not set it).
                                      # => human-gated, never nightly unattended.
rollback_class: backup-restore        # A plain revert crash-loops: v3.31.0's init_db runs an unguarded `alembic upgrade head` against
                                      # a DB stamped a136609cde0f, which it has no script for (section 1.3). Every post-migration
                                      # rollback needs a DB step (section 5).
backup_gate: "pg_dump -Fc of the `mealie` database streamed from the LIVE deploy/mealie-pg pod to ~/backups/mealie BEFORE the push,
  sha256 equal on both sides, `pg_restore -l` run IN THE POD (PostgreSQL 19 archive) listing >= 65 TABLE DATA entries, and a
  --exit-on-error restore into scratch database mealie_restoretest whose counts equal the live ones (section 3.2). The 23:00Z
  Longhorn backup of mealie-pg-data is block-level and is the second line, not a substitute."
restore_proof: "Section 3.2 step 4: restore into mealie_restoretest inside the mealie-pg pod, diff alembic head / recipes / users /
  steps / mealplans / ha_synced rows / table count against the live DB, drop the scratch DB. A dump that does not restore is a NO-GO."
finding_refs: [F-9848e326, F-616558a1]   # F-9848e326 = sweep version row "mealie v3.31.0 -> v3.33.0" (re-queried 2026-12-14,
                                      # last seen 2026-12-14). No other mealie image version row open.
                                      # F-616558a1 = history credential-pattern hit on THIS plan's own 2026-12-12 prose (commit
                                      # 5b9b3310d, no secret); prose reworded 2026-12-14, see section 1.5 item 3.
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
                #   plan-reviewer pass. HUMAN-GATED (capability-changing), weekend_attended only, never nightly.
window: "sat-attended:2027-01-16"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED capability_change): a NEW GO naming v3.33.0 is required (the 2026-12-12 GO named v3.32.0); ALONE in the slot: nearly every open plan declares touches.shared monitoring, and a shared slot raises an INTERFERENCE warning (SOP maintenance-windows Test 3)
premises:
  - id: live-image-is-v3.31.0
    why: >-
      `current:` claims v3.31.0. If the cluster already moved, the 3.4 sed is a no-op and the 5.x rollback target is wrong.
    run: kubectl get deploy -n office mealie -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/mealie-recipes/mealie:v3.31.0
  - id: git-pin-is-v3.31.0
    why: >-
      Section 3.4 rewrites exactly this line. If git already differs, the commit would be empty or wrong.
    run: "git show HEAD:kubernetes/apps/office/mealie/app/helmrelease.yaml | grep -c 'tag: v3.31.0'"
    expect_exact: "1"
  - id: helmrelease-on-app-template-5.3.0
    why: >-
      The values paths the 3.4 seds edit (controllers.main.strategy, upgrade.remediation) are the app-template 5.x schema.
      5.4.0 is accepted so an app-template-5.4.0 run in an EARLIER window (label-only diff, measured by that plan) does not
      fail this premise closed; the 3.4/3.8/5.0 seds hit lines 32 and 66 only and were dry-tested on a 5.4.0-labelled copy
      (2026-12-14, identical hunks). Any other chart version (5.5.0, 6.x) fails. A move in THIS night's Step 0 is caught by 2.1.
      id kept for stable references.
    run: kubectl get helmrelease -n office mealie -o jsonpath='{.spec.chart.spec.version}'
    expect_matches: '^5\.[34]\.0$'
  - id: helmrelease-is-ready
    why: >-
      A not-Ready HelmRelease before the change makes the section 4 Ready gate meaningless.
    run: kubectl get helmrelease -n office mealie -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: recreate-strategy-rendered
    why: >-
      Single replica on an RWO Longhorn PVC; RollingUpdate deadlocks on Multi-Attach (docs/sops/longhorn-rwo-multi-attach.md).
      Checked on the rendered Deployment, not the values.
    run: kubectl get deploy -n office mealie -o jsonpath='{.spec.strategy.type}'
    expect_exact: Recreate
  - id: env-oidc-on-no-signout-no-proxy-auth
    why: >-
      Section 1.2 derives "new OIDC logout ships OFF" and "reverse-proxy auth stays off" from the env as measured. If someone
      set OIDC_SIGNOUT_ENABLED or REVERSE_PROXY_AUTH_* since, re-derive. Negative lookaheads keep it fail-closed.
    run: kubectl get deploy -n office mealie -o jsonpath='{.spec.template.spec.containers[0].env[*].name}'
    expect_matches: '^(?!.*OIDC_SIGNOUT)(?!.*REVERSE_PROXY_AUTH)(?=.*OIDC_AUTH_ENABLED)(?=.*OIDC_CONFIGURATION_URL).*$'
  - id: mealie-pg-is-postgres-19
    why: >-
      Sections 3.2 and 5 run pg_dump/pg_restore INSIDE deploy/mealie-pg (19.0); the Mac's pg_restore cannot read that archive.
      If the server was replatformed, those commands target the wrong server.
    run: kubectl get deploy -n office mealie-pg -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "postgres:19."
  - id: both-mealie-volumes-bound
    why: >-
      Baselines and the dump are taken from the volumes Mealie actually mounts.
    run: kubectl get pvc -n office mealie-data mealie-pg-data -o jsonpath='{.items[*].status.phase}'
    expect_exact: "Bound Bound"
  - id: mealie-pg-volume-healthy
    why: >-
      The dump comes from this volume and its Longhorn backup is the second line of defence.
    run: kubectl get volumes.longhorn.io mealie-pg-data -n storage -o jsonpath='{.status.robustness}'
    expect_exact: healthy
  - id: route-on-envoy-external
    why: >-
      The 4.4 fridge/polyfill gate and the 4.5 external login probe assume the internet-facing Gateway that carries the Lua policy.
    run: kubectl get httproute -n office mealie -o jsonpath='{.spec.parentRefs[0].name}'
    expect_exact: envoy-external
  - id: polyfill-policy-present
    why: >-
      The Chrome-108 verdict (section 1.1) is "nothing beyond what the polyfill covers". Without the policy the fridge is blank
      regardless of this bump; that is a different incident and must not be attributed to v3.33.0.
    run: kubectl get envoyextensionpolicy -n office mealie-array-polyfill -o name
    expect_exact: envoyextensionpolicy.gateway.envoyproxy.io/mealie-array-polyfill
  - id: shopping-sync-not-already-suspended
    why: >-
      3.3 suspends and 3.8 unsuspends. If it is already suspended by someone else, 3.8 would silently re-enable it.
    run: kubectl get cronjob -n office mealie-shopping-sync -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
  - id: git-has-no-leftover-guard
    why: >-
      The 3.4 sed assumes the pre-window file. A leftover remediateLastFailure from an aborted attempt would double-apply.
    run: "git show HEAD:kubernetes/apps/office/mealie/app/helmrelease.yaml | grep -c remediateLastFailure"
    expect_exact: "0"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/mealie-family-hub-compat.md
  - docs/sops/backup.md
  - docs/sops/authentik.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-14"                 # RE-PLANNED 2026-12-14 for v3.33.0 (scan, alembic tree, dry-tests re-measured). First
                                        # generated 2026-12-03; re-validated 2026-12-12 (reviewer corrections applied in place:
                                        # live counts, two-way sync contract, findings and conflicts re-measured). Needs a re-review.
---

# Mealie - image v3.31.0 -> v3.33.0 (Family Hub scan clean; two Alembic revisions)

> **Re-planned in place 2026-12-14** (plan_id kept): the refiner flagged `minor-or-major-drift` (upstream moved v3.32.0 ->
> v3.33.0). This revision re-targets v3.33.0, re-ran the central Chrome-108 image scan against the v3.33.0 layers (1.1),
> compared the Alembic tree (identical: the same two revisions), read the v3.33.0 release notes and the v3.32.0...v3.33.0
> source compare (1.2), and re-dry-tested every sed (3.3/3.4/3.8/5.0) against the current files. Everything else in the
> procedure is unchanged because nothing it depends on changed. The plan skips v3.32.0 entirely; v3.33.0 contains it.

## 1) Summary & why held

Bump `ghcr.io/mealie-recipes/mealie` **v3.31.0 -> v3.33.0** in `kubernetes/apps/office/mealie/app/helmrelease.yaml`
(Renovate PR #666). The pod is `Recreate`d (single replica, RWO `mealie-data`); on start Mealie runs **two** Alembic revisions
against the standalone `mealie-pg` (`postgres:19.0-bookworm`, PVC `mealie-pg-data`), which is not restarted. Mealie sits on the
internet-facing Gateway `envoy-external` (accepted under AR-007, unchanged). The `wait-for-pg` busybox init container is NOT part
of this change.

**Why held.** Deny rule `*mealie*` in `runbooks/auto-update-policy.yaml` (added 2026-11-16): *"Family Hub (Chrome 108) compat:
scan the target frontend with runbooks/mealie-chrome108-scan.py before any bump (docs/sops/mealie-family-hub-compat.md)."* The
fridge runs Chrome 108; upstream declined to support it (mealie-recipes/mealie#9178), and we keep it working with an Envoy Lua
polyfill. The app also carries startup migrations (a `db_migration` entry for `mealie` in the same policy file), so the rollback is
a database operation.

### 1.1 THE CENTRAL GATE - Chrome-108 scan of the v3.33.0 frontend: PASS (measured 2026-12-14)

The SOP asks for a running target instance. Instead of a throwaway test app (a cluster change), the planner pulled the
**v3.33.0 image layers read-only from ghcr.io** with the exact 2.2 helper (`created 2026-12-12T16:55:22.979507033Z`, one layer
`sha256:8dddfe21a238...` holding 570 frontend members), extracted the static frontend Mealie itself serves
(`/opt/mealie/lib/python3.14/site-packages/mealie/frontend`, 429 `_nuxt` entries), served it on `127.0.0.1` and ran the unmodified
scanner against it. The v3.32.0 image and v3.31.0 control/production rows are the 2026-12-03 measurements, kept for comparison:

| Target | `mealie-chrome108-scan.py` | Hits |
|---|---|---|
| **v3.33.0 image frontend (2026-12-14)** | `scanned 296 chunks, 6198370 bytes` ... `RESULT: no new unpolyfilled APIs`, **exit 0** | `toSorted/...` (covered by polyfill) in 5 chunks; `AbortSignal.any` (baseline) in 1 chunk, `DFCqAmGn.js` |
| v3.32.0 image frontend (2026-12-03) | `scanned 296 chunks, 6167256 bytes`, exit 0 | identical hit set |
| v3.31.0 image frontend (control, 2026-12-03) | `scanned 297 chunks`, exit 0 | identical hit set |
| production URL (v3.31.0, live, 2026-12-03) | `scanned 300 chunks`, exit 0 | identical hit set |

**Second, exhaustive pass (2026-12-14, v3.33.0).** The scanner crawls from `/login/` and caps at 300 chunks, so it can miss a
lazily-loaded chunk. The same `FEATURES` regexes were applied to **every** `_nuxt/*.js` file in the v3.33.0 image plus `sw.js` and
`workbox-*.js`: `files 351 bytes 6891726`; the only post-Chrome-108 hits are `HIT Array toSorted/toReversed/toSpliced/with covered 5`
and `HIT AbortSignal.any baseline 1 ['DFCqAmGn.js']` - the same file name and the same feature-detected call site
(`if(AbortSignal.any)return AbortSignal.any(r);let i=new AbortController;...`) reviewed on v3.32.0/v3.30.0. No `NEW`.
Between v3.32.0 and v3.33.0, `frontend/package.json` changes only the version and the pnpm pin (12.24.0 -> 12.27.0) and
`docker/Dockerfile` only the pnpm and uv pins (compare read 2026-12-14; 134 files, under the 300-file truncation limit); no
Nuxt/Vite build-target change. Frontend source changes are confined to the recipe finder, recipe card section, last-made dialog,
cookbook ordering, ingredient-parser dialog and locale files.

**What the scan cannot prove:** it is a static regex scan of a fixed API list - it does not catch new JS *syntax* or a CSS feature.
So the fridge itself remains the final gate (4.4, SOP step 3), and the scan is re-run against production after the bump (4.4).
Section 2.2 re-runs the image-scan method in the window so a re-tagged image cannot slip through.

### 1.2 Release notes - what changes, assessed against our wiring

**v3.33.0 delta (new in this re-plan)** - https://github.com/mealie-recipes/mealie/releases/tag/v3.33.0 plus the
v3.32.0...v3.33.0 compare. No "BREAKING" heading; upstream headlines it as a security update and recommends updating promptly
(the reason is recorded on `security_ref`, not here).

| Item | Source | Impact here |
|---|---|---|
| JSON library swap: `orjson` imports redirected to the `meteorjson` fork (#9439) | `pyproject.toml` adds `meteorjson==3.13.0` + `meteorjson-orjson==0.1.0` (the shim that makes `import orjson` load the fork) | Every API response is serialised through it. Exercised by 4.1 (`/api/app/about`), 4.2-4.3 (the shopping-sync read path compares lists/items/extras byte-for-count against the 2.4 baseline) and the 4.5 login. |
| `PUT /api/households/shopping/items/{id}` now keeps omitted fields unset and copies saved `recipe_references` when omitted (#9370) | `controller_shopping_lists.py::update_one`, `shopping_lists.py::keep_omitted_recipe_references` | Our two-way sync (`shopping-sync-configmap.yaml::save_item`) GETs the full item and PUTs it back whole, so omitted-field semantics do not apply to it. 4.3b (first Job after unsuspend: `pushed=0 ... linked=0`) is the write-path proof. |
| Unit merge converts recipe quantities (#9371); stable tie order across pages (#9368: `ORDER BY ... , <primary key>` before `LIMIT`) | `shopping_lists.py`, `repository_generic.py` | Read results may order tied rows differently than v3.31.0 - the 2.4/4.3 helper compares COUNTS, not order, so this cannot false-fail it. |
| "Last made" editable/clearable (#9403): `RecipeLastMade.timestamp` becomes nullable | `schema/recipe/recipe.py` | Additive; no column change (no revision). |
| On-Hand foods in the Recipe Finder (#8952); new seeded units slice/stalk/sheet/drop (#8991) | seed JSON | Seeds apply to NEW groups only; existing data untouched. Capability change (user-visible). |
| iCal export no longer ends with an empty line (#9125) | `mealplan_ical_service.py` | Fix only; nothing here consumes the iCal feed in a gate. |
| authlib 1.9.10 -> 1.9.11, fastapi 0.165.2, uvicorn 0.56.0, SQLAlchemy 2.1.10, openai 3.65.0, others (patch/minor) | `pyproject.toml` | authlib is on the OIDC path - proven by the real login in 4.5. |
| **No Alembic revision, no `settings.py` change** | `mealie/alembic/versions` listing hashes identical at both tags; `settings.py` not in the compare | 1.3 is unchanged: v3.31.0 -> v3.33.0 runs exactly the two v3.32.0 revisions, head `a136609cde0f`. `OIDC_SIGNOUT_ENABLED` still defaults False. |

**Carried from v3.32.0** (also lands with this bump). Relevant items from https://github.com/mealie-recipes/mealie/releases/tag/v3.32.0 and the source diff:

| Item | Source | Impact here |
|---|---|---|
| OIDC RP-initiated logout (#8907) | `settings.py`: `OIDC_SIGNOUT_ENABLED: bool = False`; `auth.py` sets a `mealie.oidc_id_token` cookie and returns an end-session `redirect_url` **only** when that flag is true | **Ships OFF**; we do not set it (premise). Logout behaviour unchanged. Do not add it in this window - enabling it is a separate, capability decision. |
| authlib -> 1.9.6 (#9211) | dependency update (patch) | On the OIDC login path; proven by a real login (4.5). |
| Favorites page -> favorites filter (#9329), auto-search removed (#9331), filters redesigned (#9290, #9327) | release highlights | User-visible; old favorites links redirect to the homepage. Tell the household. |
| AI enrichment of non-AI imports (#9168) | migration `08880d089634` adds `ai_provider_settings.enrich_non_ai_imports`, `server_default false` | Off by default; nothing calls the AI provider on its own. |
| AI import from PDF/Word/ODT (#8536) | new upload parsing for authenticated users | Same auth surface as today's AI image import; no new route exposure. |
| Persisted meal-plan order (#8749) | migration `a136609cde0f` | See 1.3. API responses gain a `position` field (additive) - OpenClaw's `mealie`/`mealplan`/`shoplist` skills read this API; additive fields do not break them. |
| Reverse-proxy sign-in fixes (#8800, #9223) | frontend/site-settings only | Reverse-proxy auth stays off (`REVERSE_PROXY_AUTH_*` unset, premise). |

### 1.3 The two revisions (introduced in v3.32.0, unchanged in v3.33.0; live head `f3a1ae61d772`, re-measured 2026-12-14)

```
f3a1ae61d772  (live head, v3.31.0)
 +- 08880d089634  ai_provider_settings: ADD COLUMN enrich_non_ai_imports BOOLEAN NOT NULL DEFAULT false   (downgrade: drop column)
 +- a136609cde0f  group_meal_plans: ADD COLUMN position INTEGER; backfill one UPDATE per row from an ordered
                  SELECT (bucket = household, date, week-vs-day); then SET NOT NULL                       (downgrade: drop column)
                  = v3.32.0 head = v3.33.0 head (versions directory identical, compared 2026-12-14)
```

- Both have real `downgrade()` functions; the only thing a downgrade loses is the new data (stored order of meal-plan entries,
  the enrich flag). Live: `group_meal_plans`=76 rows (2026-12-12 and 2026-12-14; 71 on 2026-12-03), `ai_provider_settings`=1 row - the backfill
  is trivial.
- **Atomicity:** `mealie/alembic/env.py` runs all pending revisions inside one `context.begin_transaction()`, and the backfill
  uses `op.get_bind()` (the same connection, no inner session/commit). On Postgres (transactional DDL - the pod logs `Will assume
  transactional DDL`) both revisions commit together or not at all. The plan still gates on the head value, never on "pod Running".
- **Why a revert alone crash-loops:** `mealie/db/init_db.py::main()` (lines 115-119 at v3.32.0 and v3.33.0 - re-read 2026-12-14 - same logic at v3.31.0) calls
  `command.upgrade(cfg, "head")` whenever the DB heads differ from the image's; v3.31.0 has no script for `a136609cde0f`, so it
  raises and exits. Hence section 5 always reads the head first.
- `alembic` is runnable in the pod: `/opt/mealie/bin/alembic -c /opt/mealie/lib/python3.14/site-packages/mealie/alembic/alembic.ini
  current` printed `f3a1ae61d772 (head)` on 2026-12-03 (env.py takes the DB URL from Mealie's settings). That is the 5.2 Option A
  mechanism.

### 1.4 Hold verdict

Not a false positive in shape (the deny rule is a standing gate, and migrations exist), but the substantive risk it guards - a
blank fridge - was measured absent for this target (v3.33.0 image, 2026-12-14). What remains is an ordinary minor bump with a small, reversible migration.

### 1.5 Findings and repo corrections (for the report; nothing planned around silently)

1. `docs/sops/mealie-family-hub-compat.md` step 1 asks for "a throwaway test route with emptyDir storage". Extracting the frontend
   from the image layers (2.2) gives the same bytes without any cluster change; the SOP could name it as the default method.
2. The scanner's crawl cap (300) is close to the real chunk count (349-351 JS files in v3.31/v3.32/v3.33); production already scanned
   exactly 300. A future release can silently exceed the cap. The exhaustive file pass in 2.2 covers this; the script should too.
3. Sweep finding F-1de8bfdb ("Credential-like pattern in history", resolved 2026-12-14) was the `synccheck.py` helper written into
   the retired `mealie-3.30.0` plan. The 2.4 helper code itself assigns no secret literal, but this plan's own 2026-12-12 PROSE
   (commit 5b9b3310d), which quoted the assignment shape to say the helper avoids it, matched the history scanner and raised
   F-616558a1 (warning, 2026-12-14 02:28Z; a false positive, no secret). The prose was reworded on 2026-12-14 and no line of this file
   matches the scanner's regex any more. The old commit stays in history, so the finding needs a DB-side acceptance or close (repo
   correction, see the report).
4. `age_waive` for `*mealie*` in `runbooks/auto-update-policy.yaml` lapses 2026-12-31 ("re-decide before it lapses"). Not part of this change.
5. Security driver: F-3db1cd24 (see DB); bumping to v3.33.0 is the remedy; close it after verification if the next sweep no longer
   raises it.
6. The shopping sync became TWO-WAY on 2026-12-04 (d1793f19e, one day after this plan was first written). It now keys on
   `extras.ha_uid` / `extras.ha_state` as well as `ha_synced`, ticks Mealie items off from HA state, and adds HA items into Mealie.
   Gates 2.4, 3.3, 4.3 and 4.3b were rewritten for that contract on 2026-12-12.
7. Open version finding F-c5d55409 (app-template chart 5.3.0 -> 5.4.0 for mealie) is NOT part of this plan; see 2.1.

## 2) Pre-checks

Run inside the window, in one shell. Every check states its pass condition; a fail is a no-go.

```bash
cd /Users/mu/code/cberg-home-nextgen
W=$(mktemp -d /tmp/mealie-3.32.0.XXXXXX); echo "$W"
H=$(kubectl get httproute -n office mealie -o jsonpath='{.spec.hostnames[0]}'); echo "host_resolved=${H:+yes}"
```

**2.0 Premises, mechanically.**

```bash
.venv/bin/python3 runbooks/plan-premises.py mealie-3.32.0 --require-premises
```
**PASS:** exit 0, 13/13 passed, no `REFUSED` line.

**2.1 Flux green, target still current, the instrument not mid-roll.**

```bash
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases   -A | awk 'NR==1 || $5 != "True"'
kubectl get pods -n office -l app.kubernetes.io/name=mealie
gh release list -R mealie-recipes/mealie --limit 3 --json tagName,isPrerelease -q '.[]|"\(.tagName) pre=\(.isPrerelease)"'
kubectl get helmrelease -n monitoring kube-prometheus-stack -o jsonpath='{.status.history[0].chartVersion}{" deployed "}{.status.history[0].lastDeployed}{"\n"}'
kubectl get helmrelease -n office mealie -o jsonpath='{.spec.chart.spec.version}{" deployed "}{.status.history[0].chartVersion}{" at "}{.status.history[0].lastDeployed}{"\n"}'
git log -1 --format='%h %ci %s' -- kubernetes/apps/office/mealie/app/helmrelease.yaml
```
**PASS:** both flux lists print only the header; mealie `1/1 Running`; the newest non-pre-release tag is `v3.33.0`;
kube-prometheus-stack `lastDeployed` is older than one hour and not being bumped by this window's Step 0; the mealie chart prints
`5.3.0` or `5.4.0` (spec and `deployed` equal) **and did NOT move in this night's Step 0**: the `at` timestamp and the last git
commit on the HelmRelease file are both older than this window's start (measured 2026-12-14: `5.3.0 deployed 5.3.0 at
2026-12-01T08:34:25Z`, commit `89e9523aa` 2026-12-01). **A chart move in the same window is a STOP, not a re-plan in flight:**
open finding F-c5d55409 / Renovate #712 (app-template 5.3.0 -> 5.4.0) and the `app-template-5.4.0` plan (B2 re-labels this
HelmRelease) may have landed in an EARLIER window - that is fine, the 3.4/3.8/5.0 seds only touch lines 32 and 66 and were
dry-tested on a 5.4.0-labelled copy with identical hunks (2026-12-14) - but not tonight: two HelmRelease changes in one window
would make a failure unattributable. A `lastDeployed` inside this window, or a commit on that file since the window began,
fails this gate (the premise `helmrelease-on-app-template-5.3.0` accepts 5.3.0/5.4.0 and so cannot see a same-night move; this
line can). Any chart other than 5.3.0/5.4.0 already fails the premise.
**If a newer 3.33.x / 3.34.x exists: STOP** and refresh this plan in place for the new target (new release notes, new scan) -
never bump to a tag whose frontend was not scanned.

**2.2 Re-run the Chrome-108 scan against the v3.33.0 IMAGE (the central gate, re-measured in the window).** Read-only: pulls
public layers from ghcr.io and serves them on loopback. Untrusted download goes in its own empty directory; the scripts live in a
different one.

```bash
mkdir -p "$W/tools" "$W/img"
cat > "$W/tools/pull.py" <<'PY'
import io, json, sys, tarfile, urllib.request
repo, tag, out = "mealie-recipes/mealie", sys.argv[1], sys.argv[2]
tk = json.load(urllib.request.urlopen(f"https://ghcr.io/token?scope=repository:{repo}:pull"))["token"]
ACC = ("application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,"
       "application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json")
def get(u, acc=ACC):
    return urllib.request.urlopen(urllib.request.Request(u, headers={"Authorization": "Bearer " + tk, "Accept": acc}))
m = json.load(get(f"https://ghcr.io/v2/{repo}/manifests/{tag}"))
if "manifests" in m:
    d = [x for x in m["manifests"] if x.get("platform", {}).get("architecture") == "amd64"][0]["digest"]
    m = json.load(get(f"https://ghcr.io/v2/{repo}/manifests/{d}"))
print("created", json.load(get(f"https://ghcr.io/v2/{repo}/blobs/{m['config']['digest']}", "*/*")).get("created"))
for l in m["layers"]:
    tf = tarfile.open(fileobj=io.BytesIO(get(f"https://ghcr.io/v2/{repo}/blobs/{l['digest']}", "*/*").read()))
    mem = [x for x in tf.getmembers() if "/mealie/frontend/" in x.name and (x.isfile() or x.isdir())
           and ".." not in x.name and not x.name.startswith("/")]
    if any(x.name.endswith(".js") and "/_nuxt/" in x.name for x in mem):
        tf.extractall(out, members=mem, filter="data"); print("extracted", len(mem), "from", l["digest"][:19])
PY
python3 -I "$W/tools/pull.py" v3.33.0 "$W/img"
FE="$W/img/opt/mealie/lib/python3.14/site-packages/mealie/frontend"; ls "$FE/_nuxt" | wc -l
(cd "$FE" && exec python3 -m http.server 18332 --bind 127.0.0.1 >/dev/null 2>&1) & SRV=$!; sleep 2
python3 runbooks/mealie-chrome108-scan.py http://127.0.0.1:18332; echo "scan_exit=$?"
kill $SRV
python3 -I - "$FE" <<'PY'
import importlib.util, pathlib, re, sys
spec = importlib.util.spec_from_file_location("s", "runbooks/mealie-chrome108-scan.py"); s = importlib.util.module_from_spec(spec); spec.loader.exec_module(s)
fe = pathlib.Path(sys.argv[1]); files = list((fe / "_nuxt").glob("*.js")) + [fe / "sw.js"] + list(fe.glob("workbox-*.js"))
print("files", len(files))
for name, (rx, since, cov) in s.FEATURES.items():
    if cov is None or since <= s.CHROME: continue
    hits = [f.name for f in files if re.search(rx, f.read_text(errors="replace"))]
    if hits: print("HIT", name, "covered" if cov else ("baseline" if name in s.json.loads(s.BASELINE.read_text()) else "NEW"), len(hits))
PY
```
**PASS:** `created 2026-12-12T16:55:22...` (a different value means the tag was re-pushed: re-read before going on); `_nuxt`
lists ~429 entries; the scanner prints `RESULT: no new unpolyfilled APIs` and `scan_exit=0` with **>= 250 chunks scanned**; the
exhaustive pass prints `files` >= 340 and only `HIT ... covered` / `HIT ... baseline` lines - **no `NEW`**.
**This gate can fail:** `scan_exit=1` prints `NEW:` lines (a post-108 API not covered) - STOP, follow SOP step 2 (extend the
polyfill / baseline after review / fork decision) and do not bump in this window. `scan_exit=2` or `only N JS chunks readable`
means the scan was blind (server not up, wrong path) - never a pass. Measured by the planner on 2026-12-14 against v3.33.0: 296 chunks, exit 0;
351 files, hits = covered x5, baseline x1 (same as v3.32.0 on 2026-12-03).

**2.3 Database baseline** (`kubectl exec` cannot be a premise). Section 4 diffs against it.

```bash
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At \
  -c "select 'alembic_head='||version_num from alembic_version" \
  -c "select 'recipes='||count(*) from recipes" \
  -c "select 'users='||count(*) from users" \
  -c "select 'steps='||count(*) from recipe_instructions" \
  -c "select 'mealplans='||count(*) from group_meal_plans" \
  -c "select 'ai_settings='||count(*) from ai_provider_settings" \
  -c "select 'shopping_items='||count(*) from shopping_list_items" \
  -c "select 'ha_synced_rows='||count(*) from shopping_list_item_extras where key_name='ha_synced'" \
  -c "select 'ha_uid_rows='||count(*) from shopping_list_item_extras where key_name='ha_uid'" \
  -c "select 'webhooks='||count(*) from webhook_urls" \
  -c "select 'tables='||count(*) from information_schema.tables where table_schema='public'" \
  -c "select 'dbsize='||pg_size_pretty(pg_database_size('mealie'))" | tee "$W/baseline.txt"
```
**Reference baseline 2026-12-12 (measured live):** `alembic_head=f3a1ae61d772` - `recipes=189` - `users=2` - `steps=1110` -
`mealplans=76` - `ai_settings=1` (not re-measured as a gate; re-read it) - `shopping_items=106` - `ha_synced_rows=106` -
`ha_uid_rows=83` - `webhooks=0` - `tables=70` - `dbsize=18 MB`.
**STOP** if `alembic_head` is not `f3a1ae61d772`. **STOP only if `recipes` or `users` is LOWER than this table.** `shopping_items`
(and with it `ha_synced_rows` / `ha_uid_rows`) may fall legitimately - household members delete list items; the sync itself never
deletes - so a drop there is recorded, not a STOP. Counts may also have grown. **The in-window 2.3 reading (`$W/baseline.txt`) is
the reference for section 4**, not this table.

**2.4 Shopping-sync read-path baseline** (the reads `sync.py` performs; reused in 4.3).

```bash
cat > "$W/synccheck.py" <<'PY'
import json, os, sys, urllib.request
BASE = sys.argv[1].rstrip("/")
HDR = {"Authorization": "Bearer " + os.environ["MEALIE_BEARER"]}
def get(path):
    with urllib.request.urlopen(urllib.request.Request(BASE + path, headers=HDR), timeout=30) as r:
        return json.load(r)
lists = get("/api/households/shopping/lists?perPage=100")["items"]
items = synced = excluded = pending = uid = st_open = st_done = 0
for l in lists:
    for it in get("/api/households/shopping/lists/" + l["id"]).get("listItems") or []:
        items += 1
        ex = it.get("extras") or {}
        synced += bool(ex.get("ha_synced")); excluded += bool(ex.get("ha_exclude"))
        pending += (not it.get("checked") and not ex.get("ha_synced") and not ex.get("ha_exclude"))
        uid += bool(ex.get("ha_uid")) and ex.get("ha_uid") not in ("None", "null")
        st_open += ex.get("ha_state") == "open"; st_done += ex.get("ha_state") == "done"
print("lists=%d items=%d ha_synced=%d ha_exclude=%d would_push=%d ha_uid=%d ha_state_open=%d ha_state_done=%d"
      % (len(lists), items, synced, excluded, pending, uid, st_open, st_done))
PY
cat > "$W/haopen.py" <<'PY'
import json, os, sys, urllib.request
base = sys.argv[1].rstrip("/")
req = urllib.request.Request(base + "/api/services/todo/get_items?return_response=true",
    data=json.dumps({"entity_id": os.environ["HA_TODO_ENTITY"]}).encode(), method="POST",
    headers={"Authorization": "Bearer " + os.environ["HA_BEARER"], "Content-Type": "application/json"})
with urllib.request.urlopen(req, timeout=30) as r:
    resp = json.load(r)
items = [i for e in (resp.get("service_response") or {}).values() for i in e.get("items", [])]
print("ha_items=%d ha_open=%d" % (len(items), sum(1 for i in items if i.get("status") == "needs_action")))
PY
export MEALIE_BEARER="$(kubectl get secret -n office mealie-shopping-sync -o jsonpath='{.data.MEALIE_TOKEN}' | base64 -d)"
kubectl port-forward -n office svc/mealie 19000:9000 >/dev/null 2>&1 & PF=$!; sleep 3
python3 -I "$W/synccheck.py" http://127.0.0.1:19000 | tee "$W/sync-before.txt"
kill $PF; unset MEALIE_BEARER
kubectl logs -n office "job/$(kubectl get jobs -n office --sort-by=.metadata.creationTimestamp -o name | grep mealie-shopping-sync | tail -1 | cut -d/ -f2)" | tail -2
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At -c "select 'ha_uid_rows='||count(*) from shopping_list_item_extras where key_name='ha_uid'"
```
**PASS (all of):** `items` == 2.3 `shopping_items`; `ha_synced` == 2.3 `ha_synced_rows`; `would_push=0`; `ha_uid` == 2.3
`ha_uid_rows` (the DB count of `key_name='ha_uid'` rows; 83 on 2026-12-12); and the last Job log ends
`done: pushed=0 ha_to_mealie=0 mealie_ticked=0 ha_ticked=0 ha_reopened=0 mealie_reopened=0 linked=0` (the live value on
2026-12-12; the line before it reads `home assistant list holds <n> item(s), <m> open` - write `<m>` down as `HA_OPEN_PRE`, it is
the 4.3b reference). A non-zero `would_push` is items waiting for the next tick: wait one CronJob period (5 min) and re-read;
start the window only from a quiet `done:` line.
Measured 2026-12-12 (this exact helper, live): `lists=1 items=106 ha_synced=106 ha_exclude=0 would_push=0 ha_uid=83
ha_state_open=1 ha_state_done=105`; Job log `home assistant list holds 102 item(s), 1 open` + the all-zero `done:` line above.
These figures are STALE: the live Job log read 2026-12-14 (~08:20Z) says `home assistant list holds 18 item(s), 12 open` with the
same all-zero `done:` line (the reviewer read `7 item(s), 1 open` earlier the same day) - the household list moves daily. Only the
in-window readings (`$W/sync-before.txt`, `HA_OPEN_PRE`) are references; never compare against a number printed in this file.
The helper takes its bearer from the process environment (exported above) and assigns no secret literal (F-1de8bfdb). `haopen.py` is
used in 4.3b; it is a read-only `todo.get_items` call (dry-run 2026-12-12: `ha_items=102 ha_open=1`, equal to the Job log).

**2.5 Polyfill and OIDC baseline BEFORE the change** (so a section 4 failure is attributable).

```bash
curl -s -m 15 -L -H 'Accept: text/html' "https://$H/login" | grep -c data-cb-polyfill
curl -s -m 15 -o /dev/null -D - "https://$H/api/auth/oauth" | tr -d '\r' | grep -i -e '^HTTP' -e '^location' \
  | sed -E 's/(state|nonce|code_challenge)=[^&]*/\1=X/g' | tee "$W/oauth-before.txt"
```
**PASS:** marker count `1` (measured 2026-12-03); `HTTP/2 302` plus a `location:` to the Authentik authorize endpoint with
`scope=openid+email+profile`.

**2.6 Backups fresh, volumes healthy.**

```bash
kubectl get volumes.longhorn.io -n storage mealie-data mealie-pg-data \
  -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.lastBackupAt}{" "}{.status.robustness}{"\n"}{end}'
kubectl get jobs -n office --sort-by=.metadata.creationTimestamp | grep db-dump-mealie-pg | tail -1
```
**PASS:** both volumes `healthy` with `lastBackupAt` < 30 h old (2026-12-02T23:04Z on the planning day); the newest
`db-dump-mealie-pg-*` Job is `Complete`.

**2.7 Alert baseline.**

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s localhost:19090/api/v1/alerts | python3 -I -c "
import sys,json
a=[x['labels'].get('alertname') for x in json.load(sys.stdin)['data']['alerts'] if x['state']=='firing' and x['labels'].get('alertname') not in ('Watchdog','InfoInhibitor')]
print('firing:',len(a),sorted(a))"
curl -s localhost:19090/api/v1/rules | python3 -I -c "
import sys,json
n=[r['name'] for g in json.load(sys.stdin)['data']['groups'] for r in g['rules'] if r['name'].startswith('Mealie')]
print('mealie_rules_loaded:',len(n),sorted(n))"
kill $PF
```
**PASS:** no `Mealie*` and no `office` `KubeJobFailed` firing; `mealie_rules_loaded: 5` (MealiePodNotReady, MealiePodCrashLooping,
MealiePodRestarted, MealiePostgresNotReady, MealiePostgresCrashLooping - from `prometheusrule/mealie-alerts`). If fewer than 5 are
loaded the 4.6 alert gates are inert: STOP and fix the rule first (a rule that is not loaded never fires).

## 3) Steps

**3.1 Active-update marker** (`application-update.md` Step 1).

```bash
runbooks/update-marker.sh add mealie office 2 "image v3.31.0->v3.33.0"
```

**3.2 BACKUP GATE and RESTORE PROOF (mandatory; `rollback_class: backup-restore`).** Nothing is pushed before it passes.

```bash
umask 077
DUMP_DIR="$HOME/backups/mealie"; mkdir -p "$DUMP_DIR"
DUMP="$DUMP_DIR/mealie-pre-v3.33.0-$(date +%Y%m%d_%H%M%S).dump"; echo "$DUMP"
# 1. stream the dump out (783235 bytes in the planner's read-only probe, 2026-12-03)
kubectl exec -n office deploy/mealie-pg -- pg_dump -U mealie -d mealie -Fc > "$DUMP"
cp "$W/baseline.txt" "$DUMP.counts.txt"; SIZE=$(stat -f %z "$DUMP"); echo "size=$SIZE"
# 2. copy into the pod (pg_restore needs a seekable file; stdin hangs) and prove both copies identical
kubectl exec -i -n office deploy/mealie-pg -- sh -c 'cat > /tmp/mealie-pre-v3.33.0.dump' < "$DUMP"
LOCAL_SHA=$(shasum -a 256 "$DUMP" | cut -d' ' -f1)
POD_SHA=$(kubectl exec -n office deploy/mealie-pg -- sha256sum /tmp/mealie-pre-v3.33.0.dump | cut -d' ' -f1)
echo "local=$LOCAL_SHA"; echo "pod  =$POD_SHA"
# 3. list the archive IN THE POD (pg 19 archive; the Mac's pg_restore cannot read it)
N=$(kubectl exec -n office deploy/mealie-pg -- pg_restore -l /tmp/mealie-pre-v3.33.0.dump | grep -c 'TABLE DATA'); echo "table_data=$N"
# 4. RESTORE PROOF into a scratch database, diff counts, drop it
kubectl exec -n office deploy/mealie-pg -- sh -c 'createdb -U mealie mealie_restoretest && pg_restore -U mealie -d mealie_restoretest --no-owner --exit-on-error /tmp/mealie-pre-v3.33.0.dump'; RESTORE_EXIT=$?; echo "restore_exit=$RESTORE_EXIT"
for DB in mealie mealie_restoretest; do
  kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d $DB -At \
    -c "select 'alembic_head='||version_num from alembic_version" -c "select 'recipes='||count(*) from recipes" \
    -c "select 'users='||count(*) from users" -c "select 'steps='||count(*) from recipe_instructions" \
    -c "select 'mealplans='||count(*) from group_meal_plans" -c "select 'ha_synced_rows='||count(*) from shopping_list_item_extras where key_name='ha_synced'" \
    -c "select 'tables='||count(*) from information_schema.tables where table_schema='public'" > "$W/proof-$DB.txt"
done
cat "$W/proof-mealie.txt"; diff -q "$W/proof-mealie.txt" "$W/proof-mealie_restoretest.txt"; DIFF_EXIT=$?; echo "diff_exit=$DIFF_EXIT"
kubectl exec -n office deploy/mealie-pg -- dropdb -U mealie --force mealie_restoretest
LEFT=$(kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At -c "select count(*) from pg_database where datname='mealie_restoretest'"); echo "scratch_dbs_left=$LEFT"
# 5. THE GATE - fail closed. Do not edit, commit or push on NO-GO.
[ "${SIZE:-0}" -ge 500000 ] && [ -n "$LOCAL_SHA" ] && [ "$LOCAL_SHA" = "$POD_SHA" ] && [ "${N:-0}" -ge 65 ] \
  && [ "$RESTORE_EXIT" = 0 ] && [ "$DIFF_EXIT" = 0 ] && [ "$LEFT" = 0 ] && [ -s "$W/proof-mealie.txt" ] \
  && echo BACKUP_GATE_PASS || echo "NO-GO: backup gate failed - do not edit, commit or push"
```
**PASS:** the last line is `BACKUP_GATE_PASS`. Each conjunct can fail independently: a truncated or wrong-version archive gives
`table_data=0`; any restore error turns `--exit-on-error` non-zero; an empty/partial scratch DB fails the diff; the `-s` guard stops
two empty proof files from "matching". The dump holds password hashes and API tokens: it stays in `~/backups/mealie` (mode 600 via
`umask`), never in the repo.

**3.3 Suspend the shopping-sync CronJob in git** (a broken extras round-trip (`ha_synced`/`ha_uid`/`ha_state`) would make the two-way
sync re-push items to HA, duplicate HA items into Mealie, or tick Mealie items off - every 5 minutes - before 4.3 can catch it).
Right before this step, take the `HA_OPEN_PRE` reading for 4.3b (read-only):
```bash
export HA_BEARER="$(kubectl get secret -n office mealie-shopping-sync -o jsonpath='{.data.HA_TOKEN}' | base64 -d)"
export HA_TODO_ENTITY="$(kubectl get secret -n office mealie-shopping-sync -o jsonpath='{.data.HA_TODO_ENTITY}' | base64 -d)"
kubectl port-forward -n home-automation svc/home-assistant 18123:8123 >/dev/null 2>&1 & PF=$!; sleep 3
python3 -I "$W/haopen.py" http://127.0.0.1:18123 | tee "$W/ha-pre.txt"
kill $PF; unset HA_BEARER HA_TODO_ENTITY
```
File `kubernetes/apps/office/mealie/app/shopping-sync-cronjob.yaml`, single `spec:` at line 7.

```bash
F=kubernetes/apps/office/mealie/app/shopping-sync-cronjob.yaml
sed -i '' '/^spec:$/a\
  suspend: true
' "$F"
git --no-pager diff -U0 -- "$F"
```
**Expected diff (dry-tested on a scratch copy, BSD sed, 2026-12-03; re-tested 2026-12-12 and 2026-12-14 on the current file):**
`7a8` / `>   suspend: true` - one line.

**3.4 The tag edit plus the attended-run guard** (`application-update.md`: a startup-migration app must not be auto-rolled-back
mid-attempt - Helm's rollback would put v3.31.0 against a migrated DB and crash-loop it, hiding the new pod's logs).

```bash
F=kubernetes/apps/office/mealie/app/helmrelease.yaml
sed -i '' 's/^\(              tag: \)v3\.31\.0$/\1v3.33.0/' "$F"
sed -i '' '/^  upgrade:/,/^  uninstall:/ s/^      retries: 3$/      retries: 0\
      remediateLastFailure: false/' "$F"
git --no-pager diff -U0 -- "$F"
```
**Expected diff (dry-tested on a scratch copy, BSD sed, 2026-12-03; re-tested 2026-12-14 with the v3.33.0 replacement):**
```
32c32,33
<       retries: 3
---
>       retries: 0
>       remediateLastFailure: false
66c67
<               tag: v3.31.0
---
>               tag: v3.33.0
```
Only `upgrade.remediation` changes (`install.remediation.retries: 3` is above the range and untouched); the busybox `tag: "1.38.0"`
line does not match. Do not use `yq -i` (reformats comments/flow maps). Do not add `OIDC_SIGNOUT_ENABLED` or any
`REVERSE_PROXY_AUTH_*`.

**3.5 Commit ONLY those two files, verify, push** (shared worktree).

```bash
cat > "$W/msg1.txt" <<'EOF'
fix(mealie): image v3.31.0 -> v3.33.0 (attended; 2 migrations; shopping-sync suspended)

Family Hub Chrome-108 scan of the v3.33.0 frontend: exit 0, nothing beyond
the polyfill/baseline. Two Alembic revisions (f3a1ae61d772 -> a136609cde0f),
both from v3.32.0 (v3.33.0 adds none).
Pre-upgrade pg_dump taken and its restore proven in a scratch database.

Window-scoped guards, released in the follow-up commit once verified:
- helmrelease upgrade.remediation retries 0 / remediateLastFailure false
- mealie-shopping-sync suspended until the shopping-list read path is proven

Plan: runbooks/maintenance/plans/mealie-3.32.0.md
Supersedes Renovate PR #666.
EOF
# append the session's attribution trailer lines to $W/msg1.txt here, per the current system reminder
git commit --only kubernetes/apps/office/mealie/app/helmrelease.yaml kubernetes/apps/office/mealie/app/shopping-sync-cronjob.yaml -F "$W/msg1.txt"
git log -1 --format=%s        # MUST be the subject above
git show --stat HEAD          # MUST list exactly those two files
C1=$(git rev-parse HEAD); echo "C1=$C1"
git push origin main
T0=$(date +%s)
printf 'W=%s\nDUMP=%s\nH=%s\nC1=%s\nT0=%s\n' "$W" "$DUMP" "$H" "$C1" "$T0" > "$HOME/backups/mealie/mealie-3.32.0.state.env"
cat "$HOME/backups/mealie/mealie-3.32.0.state.env"
```
If the subject is foreign, `git commit --amend -F "$W/msg1.txt"` BEFORE pushing and re-capture `C1`.

**3.6 Watch the rollout, and catch the alert rule seeing the NEW pod (the 4.6 known-bad demonstration).** Webhook-driven; if
nothing moved after 3 minutes, `flux reconcile ks mealie -n office --with-source` once. Do not hand-delete pods mid-`Recreate`.

Start the alert poller immediately after the 3.5 push, BEFORE the Recreate gap opens. It records every `Mealie*` alert in ANY state
(no `state=='firing'` filter) every 10 s for 10 minutes:

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PFA=$!; sleep 4
( for i in $(seq 1 60); do curl -s localhost:19090/api/v1/alerts | python3 -I -c "
import sys,json,time
for x in json.load(sys.stdin)['data']['alerts']:
    if x['labels'].get('alertname','').startswith('Mealie'):
        print(int(time.time()), x['labels'].get('alertname'), x['state'], x['labels'].get('pod'))"; sleep 10; done ) > "$W/alerts-gap.txt" 2>&1 & POLL=$!
kubectl rollout status deploy/mealie -n office --timeout=15m
kubectl logs -n office deploy/mealie -c main --tail=300 | grep -i -e 'migration' -e 'Running upgrade' -e 'Traceback' -e 'error' -e 'Uvicorn running'
NEWPOD=$(kubectl get pods -n office -l app.kubernetes.io/name=mealie -o jsonpath='{.items[0].metadata.name}'); echo "NEWPOD=$NEWPOD"
echo "NEWPOD=$NEWPOD" >> "$HOME/backups/mealie/mealie-3.32.0.state.env"
wait $POLL; kill $PFA
grep "MealiePodNotReady pending $NEWPOD" "$W/alerts-gap.txt" | head -1 || echo "NO_PENDING_CAPTURED"
```
**Expected (informational, not the gate):** `Migration needed. Performing migration...`, `Running upgrade f3a1ae61d772 ->
08880d089634`, `Running upgrade 08880d089634 -> a136609cde0f`. A `Traceback` / `Can't locate revision` is a failure: section 5.
Note `rollout status` can green-light the OLD generation - 4.1 checks the live pod's image.

**Alert-rule demonstration (required before 4.6 may pass):** the grep prints at least one line
`<ts> MealiePodNotReady pending <NEWPOD>` - record it in the run log. That proves the `MealiePodNotReady` rule (`for: 5m`,
`prometheusrule/mealie-alerts` in `monitoring`) selects the NEW ReplicaSet's pod while it is not ready. If it prints
`NO_PENDING_CAPTURED` (the gap was shorter than a scrape + rule-evaluation cycle), use the equivalent range query of the rule's
own expression over `[T0, T0+5m]`:
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s localhost:19090/api/v1/query_range \
  --data-urlencode 'query=sum by (namespace, pod) (kube_pod_status_ready{namespace="office", pod=~"mealie-[0-9a-f]+-.*", condition="true"} unless on(namespace, pod) kube_pod_status_phase{phase="Succeeded"} == 1) == 0' \
  --data-urlencode "start=$T0" --data-urlencode "end=$((T0+300))" --data-urlencode step=15s \
  | python3 -I -c "
import sys,json
r=json.load(sys.stdin)['data']['result']
print('notready_series:', [(s['metric'].get('pod'), len(s['values'])) for s in r])" | tee "$W/notready-range.txt"
kill $PF
grep -c "'$NEWPOD'" "$W/notready-range.txt"
```
PASS = at least one sample for `$NEWPOD` (count `1`). If neither the pending entry nor a range sample exists for the new pod, the
4.6 alert conjunct is UNPROVEN for this pod: record `alert-gate: unproven` in the run log and treat 4.6 as not passed (do not run
3.8 on the strength of an empty alert list). No archived replay exists: Prometheus retention is `1w` (measured 2026-12-12), the
current pod started 2026-12-01 (outside it), and `MealiePodNotReady` has not been pending in the last week - so the window's own
Recreate gap is the only known-bad sample available.

**etcd-stall note (2026-12-12, refreshed 2026-12-14).** etcd stalled on 2026-12-11/12 (`EtcdLeaseRenewalErrorsHigh`, 1,000-1,700
failed lease calls per 6h) and leader-elected controllers, helm-controller included, restarted several times a day. It has since
calmed: `sum(increase(apiserver_request_total{resource="leases",code=~"5.."}[6h]))` read 84 on 2026-12-14 ~08:20Z and the alert was
not firing. A relapse is still possible, so the instruction stands: if after a helm-controller restart the HelmRelease shows a stuck `pending-upgrade` /
`another operation (install/upgrade/rollback) is in progress`, run `flux reconcile hr mealie -n office --force` ONCE with the
guards still on (retries 0 / remediateLastFailure false, CronJob suspended). Do not retry by editing git. If it is still stuck,
stop and go to section 5 by reading the alembic head first.

**3.7 Run section 4 (4.1-4.5) now, before 3.8**, then take the `HA_OPEN_PRE38` reading for 4.3b (the 3.3 HA commands with
`tee "$W/ha-pre38.txt"`).

**3.8 Release the guards (ONLY after 4.1-4.5 PASS).** Inverse seds, dry-tested to restore the pre-window files byte for byte except
the tag.

```bash
sed -i '' '/^  upgrade:/,/^  uninstall:/ {
/^      remediateLastFailure: false$/d
s/^      retries: 0$/      retries: 3/
}' kubernetes/apps/office/mealie/app/helmrelease.yaml
sed -i '' '/^  suspend: true$/d' kubernetes/apps/office/mealie/app/shopping-sync-cronjob.yaml
git --no-pager diff -U0 -- kubernetes/apps/office/mealie/app/    # exactly the two inverse hunks; tag stays v3.33.0
printf 'chore(mealie): release window guards after v3.33.0 verification\n\nPlan: runbooks/maintenance/plans/mealie-3.32.0.md\n' > "$W/msg2.txt"
# append the attribution trailer lines to $W/msg2.txt
git commit --only kubernetes/apps/office/mealie/app/helmrelease.yaml kubernetes/apps/office/mealie/app/shopping-sync-cronjob.yaml -F "$W/msg2.txt"
git log -1 --format=%s; git show --stat HEAD
C2=$(git rev-parse HEAD); git push origin main
T2=$(date +%s); printf 'C2=%s\nT2=%s\n' "$C2" "$T2" >> "$HOME/backups/mealie/mealie-3.32.0.state.env"
```
**Dry-test result (scratch copies, 2026-12-03; re-run 2026-12-14 for v3.33.0):** after 3.3+3.4+3.8 the cronjob file is byte-identical to the original and the
HelmRelease differs only in `66c66 tag: v3.31.0 -> v3.33.0`.
Then run 4.3b until it has printed `JOB_AFTER_T2` (and passed), and only THEN 4.6 (its KubeJobFailed-after-`T2` conjunct needs
a post-`T2` Job to judge), `runbooks/update-marker.sh clear mealie`, and
`gh pr close 666 --comment "landed directly on main with window guards (mealie-3.32.0 plan)"`.

## 4) Verification

Every gate names the failure it guards against. CONTENTS ASSERTIONs are the property; CONTROLs are the instruments.

### 4.1 Floor - pod, image, version

```bash
kubectl get pods -n office -l app.kubernetes.io/name=mealie -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[?(@.name=="main")].image}{" ready="}{.status.containerStatuses[?(@.name=="main")].ready}{"\n"}{end}'
kubectl exec -n office deploy/mealie -c main -- python3 -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:9000/api/app/about')).get('version'))"
kubectl get helmrelease -n office mealie -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'
```
**PASS:** exactly one pod, image `...:v3.33.0`, `ready=true`; about prints `v3.33.0`; HelmRelease `True`.
Fails visibly on the old generation (`v3.31.0`) or a crash-looping pod (`ready=false`).

### 4.2 CONTENTS ASSERTION 1 - schema landed exactly, nothing lost

```bash
[ -n "$T0" ] || . "$HOME/backups/mealie/mealie-3.32.0.state.env"; echo "T0=${T0:-MISSING}"
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At \
  -c "select 'alembic_head='||version_num from alembic_version" \
  -c "select 'recipes='||count(*) from recipes" -c "select 'users='||count(*) from users" \
  -c "select 'steps='||count(*) from recipe_instructions" -c "select 'mealplans='||count(*) from group_meal_plans" \
  -c "select 'mealplan_null_pos='||count(*) from group_meal_plans where position is null" \
  -c "with gm as (select id, user_id, date, end_date, entry_type, created_at, update_at, position from group_meal_plans),
        b as (select gm.*, u.household_id as hh from gm left join users u on u.id=gm.user_id),
        t as (select distinct hh, date, (end_date is not null) as wk from b
              where greatest(created_at, update_at) >= (to_timestamp($T0) at time zone 'utc')),
        e as (select b.position, row_number() over (partition by b.hh, b.date, (b.end_date is not null)
                order by b.end_date, case b.entry_type when 'breakfast' then 0 when 'lunch' then 1 when 'dinner' then 2
                  when 'side' then 3 when 'snack' then 4 when 'drink' then 5 when 'dessert' then 6 else 7 end,
                  b.created_at desc, b.id) - 1 as exp
              from b where not exists (select 1 from t where t.hh is not distinct from b.hh and t.date=b.date
                                       and t.wk=(b.end_date is not null)))
      select 'mealplan_pos_checked='||count(*)||' mealplan_pos_mismatch='||count(*) filter (where position is distinct from exp) from e" \
  -c "select 'enrich_flag_true='||count(*) from ai_provider_settings where enrich_non_ai_imports" \
  -c "select 'ha_synced_rows='||count(*) from shopping_list_item_extras where key_name='ha_synced'" \
  -c "select 'tables='||count(*) from information_schema.tables where table_schema='public'" | tee "$W/after.txt"
```
**PASS:** `alembic_head=a136609cde0f`; `recipes`, `users`, `steps`, `mealplans`, `ha_synced_rows` equal the IN-WINDOW 2.3 values
in `$W/baseline.txt` (not the 2026-12-12 reference table; the CronJob is suspended, so the sync cannot move `ha_synced_rows` in
between - a household list delete in the window is the only legitimate difference, and it shows in 4.3 too); `mealplan_null_pos=0`;
`mealplan_pos_mismatch=0` AND `mealplan_pos_checked` >= 1 and equal to `mealplans` unless the household edited meal plans after
`T0` (then record the difference in the run log; it can only be the rows of buckets touched since `T0`);
`enrich_flag_true=0` (server default false - a `1` means the new AI behaviour is on without anyone choosing it); `tables=70`
(both revisions add columns, no tables).

**Why the position gate is an expected-position comparison (round-2 review 2026-12-12).** The earlier `mealplan_dup_pos` gate
(GROUP BY bucket + position HAVING count>1) could not fail here: live has 76 meal-plan rows in **76 single-row buckets** (one
household, no week entries - measured 2026-12-12), so no group can ever hold two rows. It read `0` on the live rows with position
set to a global 0..75 numbering, to all-NULL and to all-1 (all three wrong). The new gate recomputes, per bucket, the position the
upstream backfill assigns - the exact `ORDER BY` of `a136609cde0f.upgrade()` (`end_date`, entry-type rank, `created_at DESC`,
`id`), numbered 0..n-1 per (`users.household_id`, `date`, `end_date is not null`) - and counts rows whose stored `position`
differs. Buckets with any row created/updated at or after `T0` (the 3.5 push) are excluded whole, because v3.33.0's
`RepositoryMeals._insert_position` / `reorder` legitimately renumber a bucket on a household add/move (they bump `update_at` via
the ORM `onupdate`); the backfill's raw `UPDATE ... SET position` does NOT touch `update_at` and `group_meal_plans` has no
triggers (measured: 0), so backfilled rows stay in scope. On this DB the only correct outcome is `position=0` on every row.
**Fail-proof (measured 2026-12-12 on the live rows, read-only CTE substitution for the not-yet-existing column):**

| Input | Output |
|---|---|
| upstream backfill re-implemented in Python over the 76 live rows (known-good) | `checked=76 mismatch=0` |
| global numbering 0..75 (bucketing lost) | `checked=76 mismatch=75` |
| backfill skipped, position NULL | `checked=76 mismatch=76` |
| 1-based numbering | `checked=76 mismatch=76` |
| synthetic 3-row bucket, correct order / reversed / all-0 duplicates | `mismatch=0` / `mismatch=2` / `mismatch=2` |
| same synthetic duplicates with `T0` before their timestamps (household edit) | `checked=0` - hence `checked >= 1` is part of PASS |
| live rows, `T0`=2026-12-09 16:00Z (one row updated after it) | `checked=75 mismatch=0` - the exclusion works |
| exact block above against today's pre-migration DB (migration not applied) | `ERROR: column "position" does not exist` |
| `T0` empty (state file missing) | `ERROR: function to_timestamp() does not exist` |

The old dup gate printed `mealplan_dup_pos=0` for the global-numbering, all-NULL and all-1 inputs. An ERROR line in place of a
value is a FAIL. A head of `f3a1ae61d772` or `08880d089634` means the migration did not
complete: section 5. A column-missing error on `position` / `enrich_non_ai_imports` prints an ERROR line instead of a value - that
is a FAIL, not a skip.

### 4.3 CONTENTS ASSERTION 2 - shopping-sync read path survived (before the unsuspend)

```bash
export MEALIE_BEARER="$(kubectl get secret -n office mealie-shopping-sync -o jsonpath='{.data.MEALIE_TOKEN}' | base64 -d)"
kubectl port-forward -n office svc/mealie 19000:9000 >/dev/null 2>&1 & PF=$!; sleep 3
python3 -I "$W/synccheck.py" http://127.0.0.1:19000 | tee "$W/sync-after.txt"
kill $PF; unset MEALIE_BEARER
[ -s "$W/sync-before.txt" ] && [ -s "$W/sync-after.txt" ] && diff "$W/sync-before.txt" "$W/sync-after.txt" && echo SYNC_READ_SAME
```
**PASS:** `SYNC_READ_SAME` - same lists/items/`ha_synced`/`would_push` AND the same `ha_uid`, `ha_state_open`, `ha_state_done`
counts. The `-s` guards stop two empty files (helper crashed, port-forward dead) from "matching". If `extras` stopped
round-tripping, `ha_synced`/`ha_uid` drop and `would_push` jumps to the open-item count - exactly the re-push / duplicate / mis-tick
the suspension prevents. **If ONLY `ha_state_open`/`ha_state_done` differ** (and items/ha_synced/ha_uid are equal), a household tick
in the Mealie app during the window is the likely cause: re-read once (same commands) before failing. Caveat for the judgement: by
the sync code (`shopping-sync-configmap.yaml`) only the sync writes `ha_state`, and a tick in the app changes `checked`, so with the
CronJob suspended `ha_state` should not move at all - if the re-read still differs, that is a FAIL (extras being rewritten by the
new version), not household traffic. FAIL => do not run 3.8; section 5.

**4.3b After 3.8 (unsuspend).** Before running 3.8, re-take the HA reading (`HA_OPEN_PRE38`), same commands as in 3.3 but
`tee "$W/ha-pre38.txt"`. Then the first Job SCHEDULED after `T2` - never the newest Job by name alone (round-3 review
2026-12-14): before Flux applies the 3.8 unsuspend and the next `*/5` tick, the newest Job is the PRE-window one, which 2.4
required to end with the all-zero `done:` line, so reading it would print PASS whether or not the extras/links were lost.
```bash
[ -n "$T2" ] || . "$HOME/backups/mealie/mealie-3.32.0.state.env"; echo "T2=${T2:-MISSING}"
cat "$W/ha-pre.txt" "$W/ha-pre38.txt"
# (1) the unsuspend is LIVE (Flux applied C2)
kubectl get cronjob -n office mealie-shopping-sync -o jsonpath='suspend={.spec.suspend}{"\n"}'
# (2) the newest Job was SCHEDULED after T2 (CronJob Job-name suffix = scheduled epoch-MINUTES)
J=$(kubectl get jobs -n office --sort-by=.metadata.creationTimestamp -o name | grep mealie-shopping-sync | tail -1 | cut -d/ -f2); echo "J=${J:-NONE}"
[ -n "$J" ] && [ -n "$T2" ] && [ $(( ${J##*-} * 60 )) -gt "$T2" ] && echo JOB_AFTER_T2 || echo STALE_JOB_WAIT
# (3) that Job's outcome and log
kubectl get job -n office "$J" -o jsonpath='complete={.status.conditions[?(@.type=="Complete")].status}{"\n"}'
kubectl logs -n office "job/$J" | tail -2
```
**PASS requires all of:** (1) prints `suspend=false`; (2) prints `JOB_AFTER_T2`; (3) prints `complete=True` and the log ends
`done: pushed=0 ha_to_mealie=<a> mealie_ticked=<b> ha_ticked=0 ha_reopened=0 mealie_reopened=0 linked=0`.
**On `suspend=true` or `STALE_JOB_WAIT`: wait 5 minutes and re-run the whole block; never accept a pre-`T2` Job.** If it is still
`suspend=true` 15 minutes after the C2 push, check `flux get kustomizations -n office mealie` (the Kustomization that applies the
CronJob; verified live 2026-12-14) - do not edit git to retry. A catch-up Job the controller creates on unsuspend for a missed pre-`T2` slot
(`startingDeadlineSeconds: 120`) also reads `STALE_JOB_WAIT` - deliberately conservative; the next tick is unambiguous.
**Fail-proof of gate (2)** (measured 2026-12-14 against the live Job `mealie-shopping-sync-29953955`, scheduled 08:35:00Z =
`29953955*60`, its annotation `batch.kubernetes.io/cronjob-scheduled-timestamp` agrees; same results in zsh and bash):

| Input | Output |
|---|---|
| `T2` 2 min before the Job's slot (known-good) | `JOB_AFTER_T2` |
| `T2` = the Job's slot minute / 1 min after it (pre-window Job, known-bad) | `STALE_JOB_WAIT` / `STALE_JOB_WAIT` |
| `T2` empty (state file missing) | `STALE_JOB_WAIT` |
| no Job found (`J` empty) | `STALE_JOB_WAIT` |
| non-numeric suffix (a manually created Job) | `STALE_JOB_WAIT` |

The `[ -n "$T2" ]` / `[ -n "$J" ]` guards are load-bearing: WITHOUT them zsh evaluates `[ N -gt "" ]` as `N > 0` and printed
`JOB_AFTER_T2` for an empty `T2` (fail-open, measured), and an empty `J` aborts the line with a math error and no verdict.
Gate (1) prints `suspend=false` today (live CronJob) and `suspend=true` while the 3.3 guard is applied. Gate (3) prints
`complete=` (empty) for a failed or still-running Job. `ha_to_mealie` and `mealie_ticked` may be non-zero - voice/Alexa changes on HA build up while the
CronJob is suspended - but only up to the HA/Alexa list activity during the suspension: `ha_to_mealie` <= the rise of `ha_open`
from `ha-pre.txt` to `ha-pre38.txt` (plus any items added between that reading and the Job), and `mealie_ticked` <= the items
ticked/removed on HA in that time. If the HA readings were not taken, accept `ha_to_mealie + mealie_ticked <= 5` as voice traffic.
**FAIL - links were lost:** `pushed` > 0, `linked` > 0, or `ha_to_mealie` close to the HA open-item count (`ha_open` in
`ha-pre38.txt`, 1 on 2026-12-12). Then re-suspend (the 3.3 sed, commit by path, push) and go to section 5.
Shape reference (CronJob running normally): `home assistant list holds <n> item(s), <m> open` /
`done: pushed=0 ha_to_mealie=0 mealie_ticked=0 ha_ticked=0 ha_reopened=0 mealie_reopened=0 linked=0`. The counts are not a
reference: 102/1 on 2026-12-12, 7/1 and 18/12 on 2026-12-14 - use the in-window `ha-pre.txt` / `ha-pre38.txt` readings.

### 4.4 CONTENTS ASSERTION 3 - the Family Hub still renders (the reason this plan exists)

```bash
curl -s -m 15 -L -H 'Accept: text/html' "https://$H/login" | grep -c data-cb-polyfill
kubectl get envoyextensionpolicy -n office mealie-array-polyfill -o jsonpath='{.status.ancestors[*].conditions[?(@.type=="Accepted")].status}{"\n"}'
python3 runbooks/mealie-chrome108-scan.py "https://$H"; echo "scan_exit=$?"
```
**PASS:** marker `1` (0 = the Lua filter no longer injects into the new HTML, e.g. a changed `<head>` - the fridge would blank);
policy `True`; production scan `RESULT: no new unpolyfilled APIs`, `scan_exit=0`, chunk count >= 250.
**Then the fridge (SOP step 3, operator or household, private tab):** open the production URL on the Samsung Family Hub, the
login page renders, after login the recipe list renders and one recipe opens. **This is the only gate that sees syntax/CSS the
static scan cannot.** A blank page => section 5 (and record the hit in `mealie-chrome108-baseline.json` review notes).
If nobody can reach the fridge during the window, record `fridge: deferred` in the run log and have it checked the next morning;
the plan is not closed until it is.

### 4.5 CONTENTS ASSERTION 4 - OIDC login on the bumped authlib, logout unchanged

```bash
curl -s -m 15 -o /dev/null -D - "https://$H/api/auth/oauth" | tr -d '\r' | grep -i -e '^HTTP' -e '^location' \
  | sed -E 's/(state|nonce|code_challenge)=[^&]*/\1=X/g' > "$W/oauth-after.txt"
[ -s "$W/oauth-before.txt" ] && [ -s "$W/oauth-after.txt" ] && diff "$W/oauth-before.txt" "$W/oauth-after.txt" && echo OAUTH_REDIRECT_SAME
```
**PASS:** `OAUTH_REDIRECT_SAME` (the `-s` guards stop two empty captures - curl timeout, DNS miss - from "matching"). Then a **real browser login** (operator, Chrome): log out, log in via "Login with Authentik",
land on the homepage as the operator user; then log out once more and confirm the browser stays on Mealie's login page (NOT
redirected to Authentik's end-session page - that would mean `OIDC_SIGNOUT_ENABLED` is somehow on). Log back in.
Fails on: a changed redirect (scope/redirect_uri drift), an authlib error at the callback (`[OIDC]` lines in
`kubectl logs -n office deploy/mealie -c main --tail=100`), or an unexpected IdP logout redirect.

### 4.6 Settle, alerts, instruments (10 minutes after the rollout, and only after 4.3b printed `JOB_AFTER_T2`)

**Ordering precondition (round-3 review 2026-12-14):** run 4.6 only once 4.3b has printed `JOB_AFTER_T2` for a Job that is
`complete=True`. Before that, "no office mealie-shopping-sync Job failed after `T2`" is vacuously true - no post-`T2` Job exists
yet - so an empty KubeJobFailed list would mean nothing. Record that Job name (`J`) in the run log next to the 4.6 result.

> **CONTROL:** alertname MealiePodNotReady - not firing (rule loaded per 2.7).
> **CONTROL:** alertname MealiePodCrashLooping - not firing.
> **CONTROL:** alertname MealiePostgresNotReady - not firing (mealie-pg was not touched; a firing one means the migration hurt it).
> **CONTROL:** alertname KubeJobFailed - no `office` mealie-shopping-sync Job failed after `T2`.
> **CONTROL:** metric kube_pod_status_ready - exactly one `office/mealie-*` pod series with `condition="true"` value 1.

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 4
curl -s localhost:19090/api/v1/alerts | python3 -I -c "
import sys,json
a=[(x['labels'].get('alertname'),x['labels'].get('namespace')) for x in json.load(sys.stdin)['data']['alerts'] if x['state']=='firing']
print('mealie_or_office_firing:',[x for x in a if (x[0] or '').startswith('Mealie') or (x[0]=='KubeJobFailed' and x[1]=='office')])"
curl -s 'localhost:19090/api/v1/query' --data-urlencode 'query=sum(kube_pod_status_ready{namespace="office",pod=~"mealie-[a-z0-9]+-[a-z0-9]+",condition="true"})' \
  | python3 -I -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print('ready_series_sum:', r[0]['value'][1] if r else 'EMPTY')"
kill $PF
```
**PASS:** `ready_series_sum: 1` AND `mealie_or_office_firing: []` - the latter counts as a pass **only if 3.6 recorded the
known-bad demonstration** (a `MealiePodNotReady pending <NEWPOD>` line in `$W/alerts-gap.txt`, or a `$NEWPOD` sample in
`$W/notready-range.txt`). An empty list is an absence; without that demonstration it cannot be told apart from a rule that does not
select the new pod (loading the rules in 2.7 proves they exist, not that they match). No demonstration => `alert-gate: unproven`,
4.6 not passed. Measured 2026-12-12: `ALERTS{alertname=~"Mealie.*"}` and office `KubeJobFailed` were empty over a 30-day query,
which with Prometheus retention `1w` means the whole retained week; the rule expression itself returned no series for the current
pod's own start (2026-12-01, outside retention). So there is no archived failure to replay. `ready_series_sum`: `EMPTY` is a FAIL (the metric was not read - the gate is blind, not green); `0` =
pod not ready; `2` = an old pod lingers (measured `1` on 2026-12-12).

## 5) Rollback

**Always read the head first; it picks the branch.**

```bash
cd /Users/mu/code/cberg-home-nextgen
. "$HOME/backups/mealie/mealie-3.32.0.state.env"; echo "W=$W DUMP=$DUMP C1=$C1 C2=${C2:-none}"
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At -c "select 'alembic_head='||version_num from alembic_version"
```

**5.0 The rollback commit R1 changes the TAG only and keeps (or re-applies) the guards.** Never `git revert` C1/C2 here: reverting
C1 also restores `retries: 3` and unsuspends the CronJob at the moment v3.31.0 is guaranteed to crash-loop on the migrated DB, and
Helm remediation would then roll FORWARD to v3.33.0 onto a half-restored DB. Never revert by `HEAD` either (shared worktree).

```bash
HR=kubernetes/apps/office/mealie/app/helmrelease.yaml; CJ=kubernetes/apps/office/mealie/app/shopping-sync-cronjob.yaml
sed -i '' 's/^\(              tag: \)v3\.33\.0$/\1v3.31.0/' "$HR"
grep -q '^      remediateLastFailure: false$' "$HR" || sed -i '' '/^  upgrade:/,/^  uninstall:/ s/^      retries: 3$/      retries: 0\
      remediateLastFailure: false/' "$HR"
grep -q '^  suspend: true$' "$CJ" || sed -i '' '/^spec:$/a\
  suspend: true
' "$CJ"
git --no-pager diff -U0 -- kubernetes/apps/office/mealie/app/
```
**Dry-tested (scratch copies, 2026-12-03; the released-guards start state re-run 2026-12-14 with the v3.33.0 tag) from BOTH start states** (guards still in after 3.5; guards released after 3.8): both
produce the same files = pre-window files + the two guard hunks, tag `v3.31.0`.
```bash
printf 'fix(mealie): roll back image to v3.31.0 (guards kept until the DB is verified)\n\nPlan: runbooks/maintenance/plans/mealie-3.32.0.md\n' > "$W/msg-r1.txt"
# append the attribution trailer lines
git commit --only "$HR" "$CJ" -F "$W/msg-r1.txt"; git log -1 --format=%s; git show --stat HEAD
git push origin main; R1=$(git rev-parse HEAD); echo "R1=$R1" >> "$HOME/backups/mealie/mealie-3.32.0.state.env"
```
Budget 15 minutes after pushing R1 (the HelmRelease upgrade timeout); with the guard on, over-running only marks the HR failed and
5.5 re-drives it.

**5.1 Head still `f3a1ae61d772`** (migration never committed): R1 alone is the rollback. Push it; v3.31.0 starts against the
unchanged schema. Go to 5.3.

**5.2 Head moved (`08880d089634` or `a136609cde0f`): R1 + ONE DB step.**

*Option A - `alembic downgrade` (PREFERRED here; keeps everything written since the upgrade; costs only the new meal-plan order and
the enrich flag).* Both revisions have plain `drop_column` downgrades (section 1.3). Run it from the **v3.33.0** pod, i.e. BEFORE
pushing R1 (the v3.31.0 image does not have the scripts):

```bash
kubectl exec -n office deploy/mealie -c main -- sh -c 'cd /tmp && /opt/mealie/bin/alembic -c /opt/mealie/lib/python3.14/site-packages/mealie/alembic/alembic.ini downgrade f3a1ae61d772'
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At -c "select version_num from alembic_version" \
  -c "select count(*) from information_schema.columns where (table_name='group_meal_plans' and column_name='position') or (table_name='ai_provider_settings' and column_name='enrich_non_ai_imports')"
```
**Expected:** `f3a1ae61d772` and `0`. Then push R1 (5.0). If the v3.33.0 pod is not running (cannot exec), or the output differs,
use Option B. Not rehearsed on this database; `alembic current` through the same binary and ini was verified 2026-12-03.

*Option B - exact restore from the 3.2 dump (AUTHORITATIVE; loses writes made after the dump - minutes of an attended window).*

```bash
# 1. push R1 first; v3.31.0 crash-loops on the unknown head - expected, it holds no sessions
kubectl get pods -n office -l app.kubernetes.io/name=mealie
# 2. make sure the in-pod dump copy is the one you took
kubectl exec -n office deploy/mealie-pg -- ls -l /tmp/mealie-pre-v3.33.0.dump \
  || kubectl exec -i -n office deploy/mealie-pg -- sh -c 'cat > /tmp/mealie-pre-v3.33.0.dump' < "$DUMP"
POD_SHA=$(kubectl exec -n office deploy/mealie-pg -- sha256sum /tmp/mealie-pre-v3.33.0.dump | cut -d' ' -f1)
LOCAL_SHA=$(shasum -a 256 "$DUMP" | cut -d' ' -f1); echo "pod=$POD_SHA local=$LOCAL_SHA"   # must be equal and non-empty
# 3. restore into a SIDE database (the 3.2 restore-proof path) - the live `mealie` DB is never empty at any moment.
#    (Round-3 review 2026-12-14: the old drop+create+restore IN PLACE left an empty `mealie` DB for the length of the restore;
#    the crash-looping v3.31.0 pod restarting in that gap runs init_db -> `alembic upgrade head` on the empty DB, and
#    --exit-on-error then fails with no recovery branch.) createdb fails if a stale mealie_restore exists: drop it first then.
kubectl exec -n office deploy/mealie-pg -- sh -c 'createdb -U mealie mealie_restore && pg_restore -U mealie -d mealie_restore --no-owner --exit-on-error /tmp/mealie-pre-v3.33.0.dump'; echo "restore_exit=$?"
# 4. verify the SIDE database against the sidecar BEFORE it goes live
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie_restore -At \
  -c "select 'alembic_head='||version_num from alembic_version" -c "select 'recipes='||count(*) from recipes" \
  -c "select 'users='||count(*) from users" -c "select 'mealplans='||count(*) from group_meal_plans" \
  -c "select 'tables='||count(*) from information_schema.tables where table_schema='public'"
cat "$DUMP.counts.txt"
# 5. SWAP in one psql session on the `postgres` maintenance DB (owner + superuser: role mealie, rolsuper=t, owns both DBs and
#    `postgres` - measured 2026-12-14). ALLOW_CONNECTIONS false stops the crash-looping pod reconnecting between terminate and
#    rename; ON_ERROR_STOP aborts at the first error.
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d postgres -v ON_ERROR_STOP=1 \
  -c "ALTER DATABASE mealie WITH ALLOW_CONNECTIONS false" \
  -c "SELECT count(pg_terminate_backend(pid)) AS terminated FROM pg_stat_activity WHERE datname='mealie' AND pid<>pg_backend_pid()" \
  -c "ALTER DATABASE mealie RENAME TO mealie_failed" \
  -c "ALTER DATABASE mealie_restore RENAME TO mealie"; echo "swap_exit=$?"
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d postgres -At \
  -c "select datname||' allowconn='||datallowconn from pg_database where datname like 'mealie%' order by 1"
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At \
  -c "select 'alembic_head='||version_num from alembic_version" -c "select 'recipes='||count(*) from recipes"
# 6. let v3.31.0 come up (safe: Recreate, single replica, RWO)
kubectl delete pod -n office -l app.kubernetes.io/name=mealie
kubectl rollout status deploy/mealie -n office --timeout=10m
# 7. ONLY after 5.3 passes: drop the forensic copy of the failed DB
kubectl exec -n office deploy/mealie-pg -- dropdb -U mealie --force mealie_failed
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d postgres -At -c "select 'mealie_dbs='||string_agg(datname,',') from pg_database where datname like 'mealie%'"
```
**Expected:** step 3 `restore_exit=0`; step 4 `alembic_head=f3a1ae61d772`, counts equal the sidecar, `tables=70` - any
difference is a STOP before the swap (live `mealie` is untouched, nothing to undo but `dropdb mealie_restore`); step 5
`swap_exit=0`, then `mealie allowconn=true` and `mealie_failed allowconn=false` (no `mealie_restore` line), and the live `mealie`
reads `alembic_head=f3a1ae61d772`; step 7 `mealie_dbs=mealie`.
**Swap recovery:** if step 5 stops at the first RENAME (`database "mealie" is being accessed by other users`), re-run step 5 as
is (the first statement is idempotent). If it stops at the SECOND rename (`mealie` already renamed, so there is briefly NO
`mealie` DB and v3.31.0 just fails to connect - no writes possible), run only
`... psql -U mealie -d postgres -v ON_ERROR_STOP=1 -c "ALTER DATABASE mealie_restore RENAME TO mealie"`. Never re-create an
empty `mealie`.
**Dry-tested 2026-12-14** on a throwaway local PostgreSQL 16 in the scratch dir (mealie = superuser, `mealie` holding a live
session, `mealie_restore` stamped `f3a1ae61d772`): rename WITHOUT the terminate fails `ERROR: database "mealie" is being
accessed by other users` (exit 1, the known-bad case); the step-5 block exits 0 (`terminated=1`), the new `mealie` reads
`alembic_head=f3a1ae61d772`, a reconnect to `mealie_failed` is refused (`not currently accepting connections`), `DROP DATABASE
mealie_failed` succeeds, and a re-run of the second rename once `mealie_restore` is gone fails `does not exist` (exit 1).
Not rehearsed on the PG19 server itself (read-only planner); the statements are unchanged between 16 and 19.

**5.3 Confirm the cluster is back - by the cluster, not by `git log`:**
```bash
kubectl get deploy -n office mealie -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}'          # ...:v3.31.0
kubectl exec -n office deploy/mealie -c main -- python3 -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:9000/api/app/about')).get('version'))"   # v3.31.0
kubectl exec -n office deploy/mealie-pg -- psql -U mealie -d mealie -At -c "select version_num from alembic_version"   # f3a1ae61d772
kubectl get cronjob -n office mealie-shopping-sync -o jsonpath='suspend={.spec.suspend}{"\n"}'                          # true (guard held)
```
plus 4.3 (`SYNC_READ_SAME` vs `sync-before.txt`), the 4.4 marker/fridge check and the 4.5 browser login on v3.31.0.

**5.4 Release the guards (only after 5.3 passes):** run the two 3.8 seds verbatim (tag-independent), commit by path with a
rollback subject, verify subject + stat, push, then `kubectl get helmrelease -n office mealie` must report Ready `True` (if the
upgrade timed out, `flux reconcile hr mealie -n office` once; if a helm-controller restart during the etcd stall left it in
`pending-upgrade` / "another operation is in progress", `flux reconcile hr mealie -n office --force` once - with the guards still
on, i.e. BEFORE releasing them - never a git edit to retry), and `runbooks/update-marker.sh clear mealie`. The end state is
byte-identical to the pre-window files. Mark this plan `status: blocked` with the first error line; do not re-attempt in the
same window. A re-attempt needs a FRESH dump.

## 6) Interference notes

- **Outage:** Mealie (internet-facing, family-used) is down 1-3 minutes during `Recreate` + migration. The OpenClaw `mealie` /
  `mealplan` / `shoplist` skills and the `mealie-shopping-sync` CronJob (suspended anyway) see errors in that gap. Prefer a slot
  outside the 07:00 briefing.
- **conflicts_with** carries everything that shares the surface (status re-read 2026-12-14; only open plans are listed - retired
  ids were removed): the Envoy data plane that carries the Family Hub polyfill and the login (envoy-gateway-1.10.1, draft;
  envoy-proxy-config x2 blocked), platform re-renders of every app-template HR (flux-oci-chart-sources, vetted, window
  sun-attended:2026-12-20; helm-drift-detection, vetted, window sat-attended:2026-12-19 - this plan must not share either of those
  windows), substrate rolls (longhorn-1.13.0, longhorn-priority-class-critical, talos, cilium), the instrument
  (kube-prometheus-stack-94.7.1, draft; 2.1 still refuses a kps roll younger than one hour), the office alert view
  (nextcloud-notify-push-35.0.4, draft: its 2.7 Alertmanager silence is namespace-wide for `office` and would hide the Mealie*
  alerts 4.6 reads), Authentik (authentik-2026.11.0, the 4.5 login), and Home Assistant (the two-way shopping-sync's counterpart;
  an HA restart in the same batch is the known F-5c26f490 / F-004234b4 false-positive trigger, and HA-side list changes during the
  suspension show up in 4.3b). No open plan changes the mealie-pg image (the PG19 roll is executed); a future one must be added.
- **longhorn-priority-class-critical (added at round-2 review 2026-12-12).** That plan detaches every Longhorn volume: it scales
  deploy/mealie and deploy/mealie-pg to 0 and back, suspends and later restores cronjob/mealie-shopping-sync (its restore would
  silently undo this plan's 3.3 suspension, or its suspend would make 3.8 a no-op), suspends helmrelease/mealie together with 59
  other HelmReleases (a suspended HR never applies the 3.5 tag), and writes a probe file through deploy/mealie as its 4.3 RWO
  assertion. It is `exclusive: true`, so the scheduler already keeps it alone in its slot; the entry is here so the reason survives
  and `--validate` sees it. It does not list `mealie-3.32.0`; the scheduler should add the reciprocal entry there (not edited by
  this planner).
- **pgvector-fleet-1.0.0** already lists `mealie-3.32.0` (office namespace, shared Prometheus instrument); the reciprocal entry was
  added here. home-assistant-2026.11.3 already lists `mealie-3.32.0`.
- **Added at the 2026-12-14 re-plan:** `kube-prometheus-stack-94.7.1` (draft) and `authentik-2026.11.0` (draft) both already list
  `mealie-3.32.0` in their `conflicts_with`; the reciprocal entries are now here. kps is the 4.6 instrument; Authentik is the 4.5
  login. `redis-fleet-8.12.2` and `nextcloud-mcp-0.263.0` mention this plan only as alert-diff noise (same `office`/monitoring
  readings, no shared object) - not a conflict.
- **Added at the 2026-12-14 review fix:** `envoy-gateway-1.10.1` (draft) and `nextcloud-notify-push-35.0.4` (draft) both already
  list `mealie-3.32.0`; the reciprocal entries are now here. envoy-gateway-1.10.1 is the successor of the executed 1.10.0 and
  rolls the envoy-external data plane that injects the polyfill (4.4) and carries the OIDC login (4.5).
- **Open Renovate PRs / plans on the same files (2026-12-14):** #712 (app-template 5.3.0 -> 5.4.0, also edits
  `kubernetes/apps/office/mealie/app/helmrelease.yaml`; = F-c5d55409), carried out by the `app-template-5.4.0` plan (draft, risk
  low, B2 consumer office/mealie; now in conflicts_with), must not land in the same window - 2.1 fails closed on a same-night
  chart move. Landing it in an EARLIER window is fine: the premise `helmrelease-on-app-template-5.3.0` accepts 5.3.0 or 5.4.0,
  and the 3.4/3.8/5.0 seds (lines 32 and 66) were dry-tested on a 5.4.0-labelled copy with identical hunks. #697 (postgres digest refresh for the db-dump CronJobs,
  including `backup/db-dumps/office/cronjob-mealie-pg.yaml`) does not touch mealie-pg itself, but if it lands in the same night
  the 2.6 "newest `db-dump-mealie-pg-*` Job is Complete" reading may be from the old image - the 3.2 dump, not that Job, is the
  backup gate, so this is informational.
- **Cluster state (2026-12-14):** etcd has calmed (84 failed lease calls in 6h, down from 1,000-1,700 per 6h on 12-11/12;
  `EtcdLeaseRenewalErrorsHigh` not firing). Keep the 3.6 / 5.4 instruction for a stuck `pending-upgrade`: one
  `flux reconcile hr mealie -n office --force`, guards still on, never a git edit to retry.
- **Window (scheduler note, 2026-12-14):** sat-attended:2026-12-19 is full, sun-attended:2026-12-20 holds flux-oci-chart-sources
  (in conflicts_with) and sun-attended:2026-12-27 is exclusive (longhorn-priority-class-critical), so the earliest legal slot is
  sat-attended:2026-12-26. It needs a NEW operator GO for v3.33.0 - the 2026-12-12 GO covered v3.32.0. **The GO request text
  must name the target tag explicitly:** "mealie-3.32.0 (target ghcr.io/mealie-recipes/mealie v3.33.0)". Approvals are keyed
  by plan_id (`maintenance-plan.py::answered_plan_ids`), and the plan_id stays `mealie-3.32.0`, so the plan_id alone cannot say
  which tag was approved. Re-checked 2026-12-14 09:03 snapshot: `approved_pending_exec` = [plex-1.43.6.11212] only - no mealie
  approval is pending, the old v3.32.0 GO does not carry over.
- No reboot, no Gateway/route/cert/DNS edit, no PVC create/delete; storage-safety rules are not engaged (no CIFS/SMB/NFS PVC).
- **Not a nightly-unattended candidate:** `capability_change: true` + `rollback_class: backup-restore` + an operator-in-the-loop
  gate (the fridge and the browser login). Fits a sat/sun attended slot (45 min + 15 min rollback budget).
