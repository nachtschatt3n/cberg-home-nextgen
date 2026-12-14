---
plan_id: nextcloud-mcp-0.263.0
component: nextcloud-mcp
pr: null                              # No Renovate PR: Renovate does not track the fork image we run (self-built-image SOP
                                      # row "MANUAL, not Renovate-tracked"). PR #258 (upstream 0.x line) was merged+reverted
                                      # 2026-12-01 and is closed. Moving back to the upstream repository re-enables Renovate.
kind: image
current: "0.233.0-fix1"               # ghcr.io/nachtschatt3n/nextcloud-mcp-server:0.233.0-fix1@sha256:1fa56308…8c2a (OUR fork
                                      # build: upstream v0.233.0 + one calendar patch, a3a7d5755). Live pod imageID = that digest,
                                      # 2026-12-12; handshake serverInfo.version "0.233.0".
target: "0.266.1"                     # ghcr.io/cbcoutinho/nextcloud-mcp-server:0.266.1@sha256:312ab6a99d7578d648eba183c38d02abd52da910850cd112a2f4b5d05c8e14be
                                      # (GHCR manifest HEAD 200, == `latest`; 0.266.2 / 0.267.0 = 404, read 2026-12-14).
                                      # GitHub v0.266.1 published 2026-12-13T18:43Z.
retargeted_from: "0.263.0"            # re-planned in place 2026-12-14 (plan_id kept, plans/README.md "Keep the plan_id"):
                                      # upstream shipped 0.264.0 / 0.265.0 (2026-12-12), 0.266.0 / 0.266.1 (2026-12-13) after the
                                      # 0.263.0 draft, and the `*nextcloud-mcp*` deny rule (max: patch) would hold 0.264+ for
                                      # another full plan cycle. 0.263.0 digest a7366f42… unchanged, no longer `latest`.
update_type: minor                    # fork -> upstream repository switch + 33 upstream minor lines (0.234 .. 0.266).
risk: medium                          # stateless bridge, digest-pinned rollback to a still-pullable fork digest, nothing
                                      # forward-only. Medium (not low) because: 3 tools are REMOVED (0.259.0), open_document
                                      # loses two arguments (0.259.0), 20 tools are ADDED incl. WRITE tools (whiteboard, photos
                                      # albums, collectives page content), /mcp now REFUSES any request carrying a browser
                                      # Origin (0.264.0), and the calendar fix is a DIFFERENT shape than our fork patch (an
                                      # async resolver, 0.237.3), so the 2.7 + 4.6 gates are what prove it.
est_duration_min: 55                  # 50 + the 4.4b Origin gate and the pre-roll OpenClaw run (2.9).
needs_reboot: false
restarts: [nextcloud-mcp]             # the one Deployment; does NOT restart Home Assistant (no ha-voice-link gate needed).
touches:
  namespaces: [office]
  resources:
    - helmrelease/nextcloud-mcp
    - deployment/nextcloud-mcp
                                      # service/nextcloud-mcp and httproute/nextcloud-mcp re-render from the same HR but
                                      # their spec does not change (the image block is the whole diff).
  shared: [monitoring]                # READ-only: 2.5 / 4.11 / 4.12 read Prometheus. No gateway, CNI, DNS, storage or shared
                                      # DB is perturbed. Consumers (ai/openclaw via mcporter, Claude Desktop through the
                                      # envoy-internal HTTPRoute) are blast radius, not shared infra (section 6).
depends_on: []                        # Flux `dependsOn: nextcloud` is ordering only; no release note 0.234..0.266.1 states a
                                      # minimum Nextcloud server version.
supersedes:                           # stale nextcloud-mcp plans still in a non-terminal status (coordinator flips them, 1.5).
  - nextcloud-mcp-0.202.1             # status blocked (calendar regression; resolved by the fork, now fixed upstream)
  - nextcloud-mcp-0.206.0             # status blocked (same)
  - nextcloud-mcp-0.213.2             # status blocked (same)
  - nextcloud-mcp-0.229.1             # already superseded; its section 0 is the fork procedure this plan retires
conflicts_with:                       # re-read from every open plan's frontmatter 2026-12-14 (all refs below exist as files)
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): coredns-1.50.5, cilium-1.20.5, envoy-proxy-config-distroless-v1.40.0, envoy-proxy-config-distroless-v1.40.2
  - helm-drift-detection              # vetted sat-attended:2026-12-19; adds a spec field to every HelmRelease incl. this one.
  - flux-oci-chart-sources            # vetted sun-attended:2026-12-20; re-points the bjw-s app-template sourceRef of this HR.
  - longhorn-priority-class-critical  # vetted sun-attended:2026-12-27, exclusive; listed so the dependency is explicit.
  - longhorn-1.13.0                   # draft; storage engine under Nextcloud's volumes (every section 4 read goes there).
  - talos-linux-1.14.6                # blocked; node roll evicts this pod and Nextcloud.
  - etcd-timeouts-5000-500            # blocked; restarts etcd on all control-plane nodes (blinds every kubectl gate).
  - bitnamilegacy-exit-nextcloud-db   # draft, exclusive; swaps Nextcloud's DB engine (quiesces Nextcloud). Lists this plan.
  - envoy-gateway-1.10.1              # draft, exclusive; rolls deploy/network/envoy-internal (3 pods), the data plane of the
                                      # Claude Desktop path in 4.13. Its own conflicts_with marks the two entries below
                                      # "blocked + stale (unblock delivered by envoy-gateway-1.10.0)".
  - nextcloud-notify-push-35.0.4      # draft; Nextcloud SERVER bump with occ upgrade (forward-only migrations). Every section 4
                                      # contents gate is a live call into that server. Lists this plan.
  - flux-fleet-0.65.0                 # draft; rolls the Flux controllers. Steps 3 and 5 depend on `flux reconcile`.
  - app-template-5.4.0                # draft; PR #712, re-renders helmrelease/nextcloud-mcp (its batch B2). Lists this plan.
  - redis-fleet-8.12.2   # draft; leg 8 swaps office/nextcloud-redis and drops every Nextcloud session, so every section 4 contents gate reads a restarting server
  - kube-prometheus-stack-94.7.1   # draft, exclusive; 2.5/4.11/4.12 read Prometheus
exclusive: false
security_ref: F-7f7a2cbd              # `security` finding on OUR fork image 0.233.0-fix1 (2026-12-05). Detail on the record (1.4).
capability_change: true               # vs LIVE 0.233.0-fix1: -3 tools (0.259.0), open_document loses `redact_text`/`review`,
                                      # +20 tools incl. WRITE tools (whiteboard create/add/update/delete elements, photos album
                                      # create/rename/delete/add/remove, collectives_update_page_content) and the two Unified
                                      # Search tools nc_search / nc_search_list_providers (0.265.0), mail list now syncs the
                                      # mailbox first (0.253.0), client retries 5xx (0.250.0), and /mcp refuses (403) any
                                      # request carrying a browser Origin (0.264.0; browser MCP clients lose access).
rollback_class: git-revert            # no PVC, no volumes, no DATABASE_URL/TOKEN_STORAGE_DB (premises). Executed as an inverse
                                      # image-block edit (section 5) back to the fork digest (GHCR 200, re-read 2026-12-12).
                                      # Residue: whatever a consumer writes through the new WRITE tools stays in Nextcloud.
finding_refs: [F-7f7a2cbd]            # `finding list --grep nextcloud-mcp` 2026-12-12: F-7f7a2cbd (security, our image, owned
                                      # here); F-ed5f882b (AR-029 residual, accepted, see repo corrections); F-e1936864 (chart
                                      # 5.3.0 -> 5.4.0, PR #712, plan app-template-5.4.0, NOT this plan). Re-read 2026-12-14.
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "sat-attended:2027-01-02"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED); the GO must accept the new write tools; ALONE in the slot: nearly every open plan declares touches.shared monitoring, and a shared slot raises an INTERFERENCE warning (SOP maintenance-windows Test 3)
premises:
  - id: image-is-fork-0.233.0-fix1
    why: >-
      current: and the rollback target are the fork digest. If the cluster has moved
      (a re-based fork build, or someone already went back upstream), the diff, the
      baselines and the rollback block are wrong.
    run: kubectl get deploy nextcloud-mcp -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: ghcr.io/nachtschatt3n/nextcloud-mcp-server:0.233.0-fix1@sha256:1fa5630891131fd58420e4023ef5c5845a7f73f80547e8a93fd4b6501cac8c2a
  - id: main-pins-fork-digest-once
    why: >-
      The section 3 swap script replaces one exact 7-line block. If origin/main carries
      another tag, or the pin appears twice, the script STOPs; this premise says so
      before the window starts. Run the 2.0 git fetch first.
    run: git show origin/main:kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml
    expect_matches: '(?m)^\s+tag: 0\.233\.0-fix1@sha256:1fa5630891131fd58420e4023ef5c5845a7f73f80547e8a93fd4b6501cac8c2a$'
  - id: nextcloud-server-is-35
    why: >-
      Every section 4 contents gate reads CalDAV/CardDAV/OCS/Mail from this server.
      Live 35.0.3 on 2026-12-12. Another major voids the 2.4 baselines.
    run: kubectl get deploy nextcloud -n office -o jsonpath='{.spec.template.spec.containers[?(@.name=="nextcloud")].image}'
    expect_matches: 'docker\.io/nextcloud:35\.0\.\d+(@sha256:[0-9a-f]+)?$'
  - id: deployment-mode-still-single-user-basic
    why: >-
      0.249.0 (UID re-keying), 0.262.1 / 0.262.3 / 0.263.0 (DCR and AS-proxy refusals)
      and the 0.237.0 any_scope tools/list filter are OAuth / login_flow only. In
      single_user_basic tools/list is unfiltered (app.py `if oauth_enabled:`). Any other
      mode voids section 1.
    run: kubectl get secret nextcloud-mcp-config -n office -o json | jq -r '.data.MCP_DEPLOYMENT_MODE' | jq -Rr '@base64d'
    expect_exact: single_user_basic
  - id: exactly-four-config-keys
    why: >-
      Proves no DATABASE_URL/TOKEN_STORAGE_DB (free rollback), no VECTOR_SYNC_*, no
      SAR_ENABLED (keeps the 0.258/0.259 SAR plugin tools unregistered), no
      ALLOWED_TAGS / EXCLUDED_TAGS (0.241.0 file-tool allowlist stays off), no
      MCP_DISABLED_TOOLS, no ENABLE_DCR, no CORS_ALLOW_ORIGINS / MCP_ALLOWED_ORIGINS
      (0.264.0 default "" = every Origin-carrying /mcp request is refused, which 4.4b
      expects). The 4.4 expected surface depends on all of that.
    run: kubectl get secret nextcloud-mcp-config -n office -o go-template='{{range $k,$v := .data}}{{$k}},{{end}}'
    expect_exact: MCP_DEPLOYMENT_MODE,NEXTCLOUD_HOST,NEXTCLOUD_PASSWORD,NEXTCLOUD_USERNAME,
  - id: no-volumes-recreate-strategy
    why: >-
      Second half of the stateless claim: nothing to snapshot, no RWO multi-attach
      concern. The jsonpath prints the strategy followed by the volumes list, so any
      volume makes the output longer than the bare word and fails the exact match.
    run: kubectl get deploy nextcloud-mcp -n office -o jsonpath='{.spec.strategy.type}{.spec.template.spec.volumes}'
    expect_exact: Recreate
  - id: helmrelease-chart-5.3-or-5.4
    why: >-
      Verification assumes an app-template 5.x render with container `main` and tcp
      probes. PR #712 (5.3.0 -> 5.4.0) is open; either chart is fine for an image-only
      change, anything else is an unreviewed render change.
    run: kubectl get helmrelease nextcloud-mcp -n office -o jsonpath='{.status.history[0].chartVersion}'
    expect_matches: '^5\.[34]\.0$'
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/self-built-image-rebuild.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-14"                # first written 2026-12-12 for 0.263.0; re-planned in place to 0.266.1 on 2026-12-14.
---

## 1. Summary & why held

`kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml` runs **our own fork build**
`ghcr.io/nachtschatt3n/nextcloud-mcp-server:0.233.0-fix1` (digest-pinned, commit
`a3a7d5755`, 2026-12-01): upstream v0.233.0 plus one patch for the calendar
double-decode that made two `%`-URI calendars read empty (upstream issue #2023).
Live 2026-12-12: pod `nextcloud-mcp-549948bd74-zhd9q`, 10 d up, 0 restarts, imageID
`sha256:1fa56308…8c2a`, handshake `2025-06-18 0.233.0`, 147 tools. Re-read 2026-12-14:
same pod, 0 restarts, working set 381 MiB, all 7 premises PASS.

**Re-planned in place 2026-12-14 (0.263.0 -> 0.266.1).** The approach is unchanged;
the target moved. Upstream shipped 0.264.0 and 0.265.0 (2026-12-12), 0.266.0 and 0.266.1
(2026-12-13) after this plan was written. Two of them are BREAKING: 0.264.0 (browser
Origins refused on /mcp) and 0.266.0 (Notes search semantics, inert here). Both are in the
1.2 table. The plan_id keeps its old version (plans/README.md, "Keep the plan_id");
`target:` is authoritative.

**Upstream fixed #2023 in v0.237.3** (PR #2046 "fix(calendar): resolve calendar names
with a literal % in their URI", merged 2026-12-03T00:03Z; issue closed by `a0f2aed1`).
`docs/sops/self-built-image-rebuild.md` (fork row) and `nextcloud-mcp-0.229.1.md`
section 0 step 2 both say what to do then: *"Fix landed: stop carrying it; point the
HelmRelease back at `ghcr.io/cbcoutinho/nextcloud-mcp-server:<tag>` (Renovate then
tracks it again)."* This plan does exactly that, to the current upstream head
**v0.266.1**. Staying on the fork is not free: it is frozen at 0.233.0 (Renovate
does not track it), and F-7f7a2cbd is an open fixable finding on our image (1.4).

**Why it is not a Step 0 auto-update.** `runbooks/coverage.py` classifies any
`ghcr.io/nachtschatt3n/*` image as REBUILD (`SELF_BUILT_REPO_PREFIXES`), never a
tag bump, and the change is a repository switch plus 33 upstream minor lines; the
`*nextcloud-mcp*` deny rule (`max: patch`) holds every minor on this 0.x line because
upstream ships BREAKING changes on minor hops. Eight of the 56 releases since v0.233.0
are tagged BREAKING in `CHANGELOG.md` (1.2).

**Verdict 2026-12-14: runnable.** The binding pre-gate 2.7 was re-run today against
the LIVE calendar list and the v0.266.1 source: `7B PASS: 4/4 calendars addressed
correctly`, exit 0; negative controls fail as they must (2.7). Live baselines for
every section 4 gate were taken 2026-12-12 through the fork build (numbers inline) and
are re-taken in section 2 of the window anyway.

### 1.1 The calendar fix, as shipped (read in the v0.266.1 tree)

`packages/nextcloud-client/src/nextcloud_client/calendar.py` at v0.266.1 (the
resolver functions, the NAMING line and `dav_urls.py` are identical to v0.263.0;
`dav_urls.py` is byte-identical, `cmp` clean; the only calendar.py change between the
two tags is the 0.266.1 todo due/dtstart clearing):

- `_get_calendar_url(calendar_uri)` (line 760) no longer decodes: it is
  `encode_dav_url(f"{self._calendar_home_url}{calendar_uri}/")`.
- New `async _resolve_calendar_url(calendar_name)` (line 772): a name without `%`
  goes straight to `_get_calendar_url`; a name WITH `%` is matched against
  `list_calendars()` names, *"the literal name first, then the name decoded once"*,
  else `CalendarNotFoundError`.
- The event-read path `_get_calendar()` (line 802) and `delete_calendar()` call the
  resolver; only `create_calendar()` calls `_get_calendar_url` directly (a new
  collection has no listing to match).
- The `list_calendars` naming line is unchanged (`calendar_name =
  unquote(calendar_url.rstrip("/").split("/")[-1])`, line 967).

This is a different shape from our fork patch (which only dropped the second
`unquote` in `_get_calendar_url`). The 0.229.1 plan's 2.7-B gate only modelled
`_get_calendar_url` and would pass here without exercising the resolver, so 2.7
below is a NEW gate that executes both functions. Behavioural difference worth
knowing: an unknown `%`-name now raises `CalendarNotFoundError` (an error) where the
fork returned an empty read; that is strictly better.

### 1.2 What changed 0.233.0 -> 0.266.1 (all 56 release bodies read; tool surface diffed in source)

BREAKING-tagged releases and whether they apply here:

| tag | release note (quoted) | applies to us? |
|---|---|---|
| 0.234.0 | *"preview_changes requires `etag`, and its data_b64 holds only the changed pages"* | Moot: `preview_changes` is removed in 0.259.0. |
| 0.238.0 | *"nc_notes_get_attachment now returns NoteAttachmentResponse … instead of {uri, mimeType, data}"* | Inert: Notes app absent, tool gated off (not in today's 147). |
| 0.249.0 | *"AccessToken.resource … now key on the Nextcloud canonical UID … on external-IdP deployments"* | Inert: OAuth/external IdP only; single_user_basic (premise). |
| 0.258.0 | *"the nextcloud-mcp-server package on PyPI no longer contains SAR … The published Docker image still includes SAR."* | Inert: SAR_ENABLED unset (premise); live log already reads `Plugin sar: not available, skipping`. |
| **0.259.0** | *"the document viewer tools detect_personal_data, preview_changes and apply_changes are removed, and open_document no longer takes redact_text or review, nor returns staged_regions, review, detect_available or can."* | **APPLIES**: all three are in today's live surface (they registered without vector sync on 0.233.0). They disappear, and `open_document` loses two arguments. 4.4 and 4.10 expect exactly this. |
| 0.263.0 | *"in login_flow mode, MCP clients that register themselves … are refused unless ENABLE_DCR=true"* | Inert: login_flow only. |
| **0.264.0** | *"browser-based MCP clients (for example MCP Inspector) are refused by default … CORS_ALLOW_ORIGINS no longer defaults to "\*", and an empty value now means no origin rather than "\*"."* Code: `config.py:441/1644` `cors_allow_origins` default `""` (was `"*"`); `app.py:1694` `OriginCheckMiddleware`, added unconditionally in `get_app` (`app.py:3424`), answers **403 `Invalid Origin header`** to any `/mcp` request that carries an `Origin` not on `MCP_ALLOWED_ORIGINS` + `CORS_ALLOW_ORIGINS`, and logs `Refused /mcp request from Origin %r` (`app.py:1715`). A request WITHOUT `Origin` passes. `mcp_dns_rebinding_protection` stays `False`. | **APPLIES, inert for our consumers**: neither key is set (premise `exactly-four-config-keys`). Both consumers are server-side clients that send no `Origin`: OpenClaw's mcporter (node, in-cluster) and Claude Desktop's `uvx mcp-proxy` (Python, through envoy-internal; no SecurityPolicy on this route, envoy adds no `Origin`). 4.4b proves the refusal is live; 4.13 (run pre- AND post-roll, 2.9) and the Desktop check prove the consumers still pass. A browser MCP client (MCP Inspector) would now need `CORS_ALLOW_ORIGINS`: a separate, reviewed change. |
| 0.266.0 | *"nc_notes_search_notes changes behaviour: matching is AND … case-insensitive substrings … ordered by last modified … an empty or whitespace-only query is rejected"* | Inert: Notes app absent, tool capability-gated (`APP_CAPABILITY_KEY["notes"]`), not in today's 147. |

Non-breaking changes that reach this deployment:

- **Tool surface** (def-level diff of every `@*.tool`, `mcp.tool(...)(fn)` and
  `@app_tool` registration, v0.233.0 vs v0.263.0, cross-checked against the live 147;
  then v0.263.0 vs v0.266.1 with the same AST extractor on 2026-12-14: 259 -> 261
  registrations, **0 removed, 2 added, 0 argument changes on any surviving tool**):
  removed `apply_changes`, `detect_personal_data`, `preview_changes` (plus seven
  `sar_case_*`, never registered here); added 32 names, of which **20 register here**
  because their family is ungated (`server/__init__.py` `APP_CAPABILITY_KEY` gates only
  notes/tables/deck/cookbook/talk/activity/pantry, and in BasicAuth mode tools/list is
  unfiltered): `collectives_update_page_content` (0.247.0), eight `nc_photos_*`
  (0.260.0; Photos app is NOT enabled here, so calls will 404), `nc_webdav_download_file`
  (0.240.0), `nc_webdav_grep_file` (0.243.0), `nc_webdav_diff_versions` (0.244.0), four
  whiteboard writes `nc_whiteboard_{create,add_elements,update_elements,delete_elements}`
  (0.252.0), `read_document_text` (0.235.0) and `open_record` (0.237.0; both MCP-App
  views, `register_view` default `enabled=True`), and **`nc_search` +
  `nc_search_list_providers`** (0.265.0, `server/unified_search.py`, both
  `read_only_hint=True`; `server/__init__.py` lists `unified_search` as *"core OCS search
  routes, always there"*, i.e. no capability gate). The other 12 (`deck_*_board` x3,
  `nc_pantry_*` x9) are capability-gated and stay hidden: Deck and Pantry are not
  installed (occ app:list 2026-12-12). **Expected count: 147 - 3 + 20 = 164.**
- **0.239.0** `MCP_DISABLED_TOOLS` (new, optional, empty = off) — the operator's lever
  if the new WRITE tools are unwanted (section 6).
- **0.241.0** `ALLOWED_TAGS` fail-closed allowlist for file tools: default `""`
  (`config.py:612/1812`) = off. Not set here (premise).
- **0.246.0** calendar: change/cancel one occurrence of a recurring event (new optional
  arguments; additive).
- **0.250.0** client retries 5xx and transport errors. Behavioural; could lengthen a
  failing call, cannot change a successful read.
- **0.253.0** `nc_mail_list_messages` *"fetch a mailbox's changes before listing it"*
  and *"answer from the cache when the pre-list sync fails"*. Applies to a live READ
  tool: it now triggers a Mail-app mailbox sync first. Gate 4.9 reads it.
- **0.261.0** Talk messages gain reply parents and reactions (read shape grows).
- **0.265.0** Unified Search tools (above); a provider failure stays on its own group.
- **0.266.1** calendar: todo `due`/`dtstart` can be cleared with an empty string (fix;
  touches calendar.py outside the resolver, see 1.1).
- **Dockerfile**: new `python:3.14-slim-trixie` base digest, uv 0.13.10 -> 0.13.15,
  `ARG PLUGINS` (published image built with SAR). `/opt/venv` and the entrypoint
  (`/opt/venv/bin/nextcloud-mcp-server run --host 0.0.0.0`) are unchanged at v0.266.1
  (`Dockerfile:116`), so 4.14's interpreter path holds.
- Version anchors: root `pyproject.toml` `version = "0.266.1"`, `nextcloud-client==0.266.1`,
  client `pyproject.toml` `version = "0.266.1"` (lockstep). Log anchors re-read at
  v0.266.1: `app.py:1069` ("Starting MCP session in %s BasicAuth mode"), `app.py:3484`
  ("BasicAuthMiddleware enabled - multi-user BasicAuth pass-through mode active"),
  `app.py:1715` ("Refused /mcp request from Origin %r", WARNING, new in 0.264.0),
  `plugins.py:236` ("Plugin %s: not available, skipping") / `:238` ("Plugin %s:
  registering tools").

Everything else (viewer/redaction/SAR internals, vector sync, Collectives indexing,
plugin API, OAuth/DCR/AS-proxy, Deck/Notes/Pantry) sits behind a key, mode or app this
deployment does not have (premises, 2.3).

**Net config/env impact for THIS deployment** (four keys, single_user_basic, no DB,
no vector sync): no new key required, none we set is renamed or removed. The one
default that changes behaviour here is `CORS_ALLOW_ORIGINS` (0.264.0); we leave it
unset on purpose.

### 1.3 Options

| option | verdict |
|---|---|
| **A. Back to upstream 0.266.1 (this plan)** | RECOMMENDED. Ends the fork, Renovate tracks the line again, newer base image. |
| B. Re-base the fork onto 0.266.1 | Pointless: the patch is upstream now; keeps a manual, untracked image. |
| C. Stay on 0.233.0-fix1 | Frozen at a two-week-old upstream with an open finding on our own image (F-7f7a2cbd); a self-built image's CVEs are our work queue, not an AR-029 acceptance (CLAUDE.md). |

### 1.4 Security reference

> **Security detail withheld from this public repo.**
> Tracked as **F-7f7a2cbd** (`security`, on our fork image 0.233.0-fix1).
> - Dashboard: `https://sweep.<DOMAIN>/findings/F-7f7a2cbd`
> - CLI: `runbooks/policy-cli.py finding show F-7f7a2cbd`

Whether upstream 0.266.1 clears that set is a per-image scan question; not scanned by
this planner. Record the post-roll scan on the finding
(`policy-cli.py finding detail F-7f7a2cbd --plan nextcloud-mcp-0.263.0`), never here.

### 1.5 Supersession and fork retirement (owed by the coordinator; this planner edits only this file)

1. Flip `nextcloud-mcp-0.202.1`, `nextcloud-mcp-0.206.0`, `nextcloud-mcp-0.213.2`
   (`status: blocked`, all on the calendar regression that is now fixed upstream) to
   `status: superseded`, `superseded_by: nextcloud-mcp-0.263.0`.
2. Reciprocal `conflicts_with`: add this id to `helm-drift-detection`,
   `flux-oci-chart-sources`, `coredns-1.50.5`, `cilium-1.20.5`, `longhorn-1.13.0`,
   `talos-linux-1.14.6`, `etcd-timeouts-5000-500`, `envoy-gateway-1.10.1`,
   `flux-fleet-0.65.0`, `envoy-proxy-config-distroless-v1.40.0/-v1.40.2` (not checked by
   `--validate`). Already reciprocal on 2026-12-14: `bitnamilegacy-exit-nextcloud-db`,
   `nextcloud-notify-push-35.0.4`, `app-template-5.4.0`, `redis-fleet-8.12.2`,
   `kube-prometheus-stack-94.7.1`.
3. After a successful roll (4.16): the self-built-image SOP rows for the fork are stale
   (section 3 step 6 updates them in a separate commit).

## 2. Pre-checks

All artefacts go to `/tmp/ncmcp/` (`rm -rf /tmp/ncmcp && mkdir -p /tmp/ncmcp` first: the
0.229.1 plan used the same directory). Run from `/Users/mu/code/cberg-home-nextgen`.

**Control-plane note:** etcd stalled during the week of 2026-12-07
(`EtcdLeaseRenewalErrorsHigh`, 1,000-1,300 failed lease calls per 6 h) and has since
calmed: `sum(increase(apiserver_request_total{resource="leases",code=~"5.."}[6h]))` read
84 on 2026-12-14 with the alert not firing (threshold 500). This roll does not touch the
control plane, but every gate is a `kubectl` call. A gate that times out is re-run, never
counted as PASS; an API server that stays unreachable for 5 min is a STOP before step 3
and a "wait, then 4.x" after it.

### 2.0 Target and rollback image still what this plan measured

```bash
cd /Users/mu/code/cberg-home-nextgen || exit 1
rm -rf /tmp/ncmcp && mkdir -p /tmp/ncmcp
git fetch origin main
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:cbcoutinho/nextcloud-mcp-server:pull&service=ghcr.io" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
for t in 0.266.1 latest; do
  printf '%-8s ' "$t"
  curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json" \
    "https://ghcr.io/v2/cbcoutinho/nextcloud-mcp-server/manifests/$t" \
    | tr -d '\r' | awk 'NR==1{printf "%s ",$2} tolower($1)=="docker-content-digest:"{print $2}'
done
# measured 2026-12-14: 0.266.1 200 sha256:312ab6a99d7578d648eba183c38d02abd52da910850cd112a2f4b5d05c8e14be; latest 200 SAME.
# 0.266.1 with ANOTHER digest -> STOP (tag was re-pushed; re-read before trusting it).
# `latest` moved on -> NOT a stop: this plan deploys the measured 0.266.1 digest; Renovate proposes newer tags afterwards.
FT=$(curl -s "https://ghcr.io/token?scope=repository:nachtschatt3n/nextcloud-mcp-server:pull&service=ghcr.io" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $FT" \
  -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json" \
  "https://ghcr.io/v2/nachtschatt3n/nextcloud-mcp-server/manifests/sha256:1fa5630891131fd58420e4023ef5c5845a7f73f80547e8a93fd4b6501cac8c2a" \
  | tr -d '\r' | awk 'NR==1{print "rollback digest:", $2}'
# measured 2026-12-12 and 2026-12-14: 200. Anything else -> STOP: the rollback target is gone (section 5 would fail at the worst moment).
```

### 2.1 Premises (fail-closed; after the 2.0 fetch)

```bash
.venv/bin/python3 runbooks/plan-premises.py nextcloud-mcp-0.263.0 --require-premises
```

### 2.2 Health floor

```bash
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
kubectl get pods -n office -l app.kubernetes.io/name=nextcloud-mcp      # live 2026-12-12: 1/1 Running, 0 restarts
kubectl get helmrelease nextcloud-mcp -n office -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # True
kubectl get kustomization nextcloud-mcp -n office                       # Ready True
kubectl get deploy nextcloud-mcp -n office -o jsonpath='{.spec.template.spec.volumes}{"|"}{.spec.strategy.type}{"\n"}'
# expect "|Recreate" (no volumes; the empty-output premise cannot be expressed in the runner, so it is checked here).
```

### 2.3 Nextcloud apps behind the tool families

```bash
kubectl exec -n office deploy/nextcloud -c nextcloud -- su -s /bin/sh www-data -c 'php occ app:list --output=json' \
  | python3 -c '
import sys,json; d=json.load(sys.stdin)
want=["deck","notes","tables","cookbook","pantry","photos","whiteboard","activity","spreed","mail"]
assert d.get("enabled"), "occ returned no enabled apps -- wrong container/output; do not pass"
print("enabled:", sorted(a for a in want if a in d["enabled"]), "| disabled:", sorted(a for a in want if a in d.get("disabled",{})))'
# measured 2026-12-12: enabled: ['activity', 'mail', 'spreed', 'whiteboard'] | disabled: ['photos']
#   (calendar 6.7.0, contacts 8.10.0 also enabled; deck/notes/tables/cookbook/pantry NOT installed).
# ANY of deck/notes/tables/cookbook/pantry now ENABLED -> 4.4's expected set grows (3 deck_*_board / 9 nc_pantry_* or the
#   family's existing tools): re-derive, do not force 164.
```

### 2.4 CONTENTS baseline on the current server (fork 0.233.0-fix1)

```bash
cat > /tmp/ncmcp/call.sh <<'EOF'
#!/usr/bin/env bash
# usage: call.sh <method> '<params-json>'   -> prints the JSON-RPC response (streamable-HTTP handshake)
set -euo pipefail
kubectl port-forward -n office svc/nextcloud-mcp 18000:8000 >/dev/null 2>&1 & PF=$!
trap 'kill $PF 2>/dev/null' EXIT; sleep 2
H='Content-Type: application/json'; A='Accept: application/json, text/event-stream'
INIT='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"plan-probe","version":"0"}}}'
SID=$(curl -s -D - -o /dev/null -X POST http://localhost:18000/mcp -H "$H" -H "$A" -d "$INIT" \
      | tr -d '\r' | awk 'tolower($1)=="mcp-session-id:"{print $2}')
[ -n "$SID" ] || { echo "no mcp-session-id from initialize" >&2; exit 1; }
curl -s -o /dev/null -X POST http://localhost:18000/mcp -H "$H" -H "$A" -H "mcp-session-id: $SID" \
     -d '{"jsonrpc":"2.0","method":"notifications/initialized"}'
curl -s -X POST http://localhost:18000/mcp -H "$H" -H "$A" -H "mcp-session-id: $SID" \
     -d "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"$1\",\"params\":${2:-"{}"}}" \
  | python3 -c 'import sys,json
raw=sys.stdin.read(); data=[l[5:].strip() for l in raw.splitlines() if l.startswith("data:")]
print(json.dumps(json.loads(data[-1] if data else raw)))'
EOF
chmod +x /tmp/ncmcp/call.sh

cat > /tmp/ncmcp/proto.sh <<'EOF'
#!/usr/bin/env bash
# prints "<protocolVersion> <serverInfo.version>"
set -euo pipefail
kubectl port-forward -n office svc/nextcloud-mcp 18000:8000 >/dev/null 2>&1 & PF=$!
trap 'kill $PF 2>/dev/null' EXIT; sleep 2
curl -s -X POST http://localhost:18000/mcp -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"plan-probe","version":"0"}}}' \
  | python3 -c 'import sys,json
raw=sys.stdin.read(); data=[l[5:].strip() for l in raw.splitlines() if l.startswith("data:")]
r=json.loads(data[-1] if data else raw)["result"]; print(r["protocolVersion"], r["serverInfo"].get("version"))'
EOF
chmod +x /tmp/ncmcp/proto.sh

cat > /tmp/ncmcp/origin.sh <<'EOF'
#!/usr/bin/env bash
# prints "HTTP <code> invalid-origin-body=<n>" for an initialize POST that carries a browser Origin
set -euo pipefail
kubectl port-forward -n office svc/nextcloud-mcp 18000:8000 >/dev/null 2>&1 & PF=$!
trap 'kill $PF 2>/dev/null' EXIT; sleep 2
code=$(curl -s -o /tmp/ncmcp/origin.body -w '%{http_code}' -X POST http://localhost:18000/mcp \
  -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' \
  -H 'Origin: https://plan-probe.invalid' \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"plan-probe","version":"0"}}}')
n=$(grep -c 'Invalid Origin header' /tmp/ncmcp/origin.body || true)
echo "HTTP $code invalid-origin-body=$n"
EOF
chmod +x /tmp/ncmcp/origin.sh

# A) tool surface + schemas
/tmp/ncmcp/call.sh tools/list '{}' > /tmp/ncmcp/tools_list.before.json
python3 -c 'import json; d=json.load(open("/tmp/ncmcp/tools_list.before.json")); [print(t["name"]) for t in d["result"]["tools"]]' | sort > /tmp/ncmcp/tools.before
wc -l < /tmp/ncmcp/tools.before                       # measured 2026-12-12 on 0.233.0-fix1: 147
# B) calendars, C) files root, D) address books, G) Talk conversations
/tmp/ncmcp/call.sh tools/call '{"name":"nc_calendar_list_calendars","arguments":{}}' > /tmp/ncmcp/calendars.before
/tmp/ncmcp/call.sh tools/call '{"name":"nc_webdav_list_directory","arguments":{"path":""}}' > /tmp/ncmcp/files.before
/tmp/ncmcp/call.sh tools/call '{"name":"nc_contacts_list_addressbooks","arguments":{}}' > /tmp/ncmcp/addressbooks.before
/tmp/ncmcp/call.sh tools/call '{"name":"talk_list_conversations","arguments":{}}' > /tmp/ncmcp/talk.before
for f in calendars files addressbooks talk; do python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert not d["result"].get("isError"), d; print(sys.argv[1], "ok")' /tmp/ncmcp/$f.before; done
# measured 2026-12-12: 4 calendars (2 with a literal-% URI), 27 root entries, 4 address books (1 %-URI), 2 Talk conversations.
# E) negotiated protocol + serverInfo
/tmp/ncmcp/proto.sh | tee /tmp/ncmcp/protocol.before   # 0.233.0-fix1: "2025-06-18 0.233.0"
# J) browser-Origin request (the 4.4b gate, run on the fork: it must NOT be refused here)
/tmp/ncmcp/origin.sh | tee /tmp/ncmcp/origin.before
# measured 2026-12-14 on the live fork (same request, random local port): "HTTP 200 invalid-origin-body=0"
#   (fork = upstream 0.233.0, cors_allow_origins default "*", no OriginCheckMiddleware). 4.4b's expected
#   line is "HTTP 403 invalid-origin-body=1", so the gate FAILS on this build.
# I) start log of the CURRENT pod (baseline for 4.2/4.3/4.4b)
kubectl logs -n office deploy/nextcloud-mcp > /tmp/ncmcp/log.before
grep -ci 'Refused /mcp request from Origin' /tmp/ncmcp/log.before   # measured 2026-12-14 after the J) probe: 0
```

**F) Per-calendar EVENT reads (the #2023 regression lives here):**

```bash
cat > /tmp/ncmcp/events.py <<'EOF'
# usage: events.py <calendars.json> <out.json> [--emulate-double-decode]
import json, subprocess, sys
from urllib.parse import unquote
def full_unquote(s):
    for _ in range(8):
        n = unquote(s)
        if n == s: return s
        s = n
    raise SystemExit(f"unquote did not converge: {s!r}")
src, out = sys.argv[1], sys.argv[2]
emulate = "--emulate-double-decode" in sys.argv[3:]
r = json.load(open(src))["result"]; assert not r.get("isError"), r
sc = r.get("structuredContent") or json.loads(" ".join(c.get("text", "") for c in r.get("content", [])))
cals = sc["calendars"]; assert cals, "no calendars"
res = {}
for c in cals:
    name = unquote(unquote(c["name"])) if emulate else c["name"]
    args = json.dumps({"name": "nc_calendar_list_events", "arguments": {"calendar_name": name,
            "start_date": "2015-01-01", "end_date": "2030-12-31", "limit": 200}})
    p = subprocess.run(["/tmp/ncmcp/call.sh", "tools/call", args], capture_output=True, text=True, check=True)
    rr = json.loads(p.stdout)["result"]
    txt = " ".join(x.get("text", "") for x in rr.get("content", []))
    assert not rr.get("isError"), (c["href"], txt[:200])
    body = rr.get("structuredContent") or json.loads(txt)
    res[full_unquote(c["href"])] = {"total_found": int(body["total_found"]),
                                    "pct_uri": "%" in unquote(c["href"].rstrip("/").split("/")[-1])}
json.dump(res, open(out, "w"), indent=1)
print(f"{len(res)} calendars; pct-URI calendars={sum(v['pct_uri'] for v in res.values())}; per-calendar counts={[v['total_found'] for v in res.values()]}")
EOF
cat > /tmp/ncmcp/events_gate.py <<'EOF'
# usage: events_gate.py <events.before.json> <events.after.json>
import json, sys
b, a = (json.load(open(p)) for p in sys.argv[1:3])
assert b and set(b) == set(a), f"calendar key sets differ: missing={len(set(b)-set(a))} added={len(set(a)-set(b))}"
bad = []
for k, v in b.items():
    nb, na = v["total_found"], a[k]["total_found"]
    if nb > 0 and na == 0: bad.append(f"calendar #{sorted(b).index(k)+1} (pct_uri={v['pct_uri']}): {nb} -> 0 events (SILENT EMPTY READ)")
    elif abs(na - nb) > 2: bad.append(f"calendar #{sorted(b).index(k)+1} (pct_uri={v['pct_uri']}): {nb} -> {na} events")
assert not bad, "per-calendar event reads regressed: " + "; ".join(bad)
print("per-calendar event counts before/after:", [(v["total_found"], a[k]["total_found"]) for k, v in sorted(b.items())], "PASS")
EOF
python3 /tmp/ncmcp/events.py /tmp/ncmcp/calendars.before /tmp/ncmcp/events.before.json
# measured 2026-12-12 on 0.233.0-fix1: 4 calendars; pct-URI calendars=2; per-calendar counts=[3, 0, 200, 0]
#   (identical to the 0.184.5 baseline of 2026-10-21 / 2026-12-01; 0.231.0 upstream read [3, 0, 0, 0]).
```

**H) Our gate calls use only declared arguments (0.206.0 refuses undeclared keys):**

```bash
python3 - <<'PYEOF'
import json
used = {"nc_calendar_list_events": {"calendar_name","start_date","end_date","limit"},
        "nc_webdav_list_directory": {"path"}, "nc_contacts_list_contacts": {"addressbook","limit"},
        "nc_calendar_list_calendars": set(), "nc_contacts_list_addressbooks": set(), "talk_list_conversations": set(),
        "nc_mail_list_accounts": set(), "nc_mail_list_mailboxes": {"account_id"},
        "nc_mail_list_messages": {"mailbox_id","search_filter","limit"}}
tools = {t["name"]: set(t.get("inputSchema", {}).get("properties", {})) for t in json.load(open("/tmp/ncmcp/tools_list.before.json"))["result"]["tools"]}
missing = [n for n in used if n not in tools]; assert not missing, f"gate tools absent on live server: {missing}"
bad = {n: sorted(a - tools[n]) for n, a in used.items() if a - tools[n]}
assert not bad, f"gate calls send undeclared arguments: {bad}"
print("H PASS: every gate argument is declared on the live server")
PYEOF
# CAN FAIL: adding "bogus" to the nc_webdav_list_directory set prints {'nc_webdav_list_directory': ['bogus']}.
```

### 2.5 No firing alerts in office/ai

```bash
P=$((20000 + RANDOM % 9999))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 2
curl -s --data-urlencode 'query=ALERTS{namespace=~"office|ai",alertstate="firing"}' http://localhost:$P/api/v1/query \
  | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; n=sorted(x['metric'].get('alertname') for x in r if x['metric'].get('alertname') not in ('Watchdog','InfoInhibitor')); print(n or 'NONE FIRING')" | tee /tmp/ncmcp/alerts.before
kill $PF 2>/dev/null
# CAN FAIL: this selector returned KubeJobFailed/MealiePodRestarted on 2026-09-26. A JSON error (Prometheus down) raises: retry.
```

### 2.6 Active-update marker

```bash
runbooks/update-marker.sh add nextcloud-mcp office 2 "fork 0.233.0-fix1 -> upstream 0.266.1"
```

### 2.7 HARD STOP GATE: the target's calendar resolver addresses every live calendar

Executes the TARGET tag's own `_get_calendar_url` + `_resolve_calendar_url` (+ its
`dav_urls.encode_dav_url`) on every live calendar from 2.4 B, fed the name
`list_calendars` hands out, and checks the URL decodes to the URI the server stores.
Fails closed on a fetch error or a changed code shape.

```bash
REF=v0.266.1; D=packages/nextcloud-client/src/nextcloud_client
cat > /tmp/ncmcp/calres_gate.py <<'EOF'
# usage: calres_gate.py <calendar.py of REF> <dav_urls.py of REF> <calendars.json (nc_calendar_list_calendars result)>
import ast, asyncio, json, sys
from urllib.parse import unquote, quote, urlsplit, urlunsplit
cal_src, dav_src, cals_path = sys.argv[1:4]
src = open(cal_src).read()
NAMING = 'calendar_name = unquote(calendar_url.rstrip("/").split("/")[-1])'
if NAMING not in src:
    sys.exit("7B FAIL: list_calendars naming line changed -- re-read list_calendars by hand, then re-model this gate")
defs = {n.name: n for n in ast.walk(ast.parse(src)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name in ("_get_calendar_url", "_resolve_calendar_url", "_get_calendar")}
for need, is_async in (("_get_calendar_url", False), ("_resolve_calendar_url", True), ("_get_calendar", True)):
    if need not in defs or isinstance(defs[need], ast.AsyncFunctionDef) != is_async:
        sys.exit(f"7B FAIL: {need} missing or sync/async changed -- re-read calendar.py by hand")
if "_resolve_calendar_url(" not in ast.get_source_segment(src, defs["_get_calendar"]):
    sys.exit("7B FAIL: _get_calendar (the event-read path) no longer goes through _resolve_calendar_url -- re-read by hand")
class CalendarNotFoundError(LookupError): pass
g = {"unquote": unquote, "quote": quote, "urlsplit": urlsplit, "urlunsplit": urlunsplit, "CalendarNotFoundError": CalendarNotFoundError}
exec(open(dav_src).read(), g)
for n in ("_get_calendar_url", "_resolve_calendar_url"):
    exec(ast.get_source_segment(src, defs[n]), g)
r = json.load(open(cals_path))["result"]; assert not r.get("isError"), r
sc = r.get("structuredContent") or json.loads(" ".join(c.get("text", "") for c in r["content"]))
cals = sc["calendars"]; assert cals, "no calendars"
segs = [c["href"].rstrip("/").split("/")[-1] for c in cals]
class Self:
    _calendar_home_url = "https://nc.invalid/remote.php/dav/calendars/u/"
    def _get_calendar_url(self, n): return g["_get_calendar_url"](self, n)
    async def list_calendars(self): return [{"name": unquote(s)} for s in segs]
bad, ok = [], 0
for i, seg in enumerate(segs, 1):
    want = unquote(seg)   # the URI the server stores (href decoded once)
    name = unquote(seg)   # what list_calendars hands out (NAMING line)
    try:
        url = asyncio.run(g["_resolve_calendar_url"](Self(), name))
    except Exception as e:
        bad.append(f"calendar #{i} (pct_uri={'%' in want}): resolver raised {type(e).__name__}"); continue
    got = unquote(urlsplit(url).path.rstrip("/").split("/")[-1])
    if got == want: ok += 1
    else: bad.append(f"calendar #{i} (pct_uri={'%' in want}): built URL resolves to a different URI")
print(f"7B {'FAIL' if bad else 'PASS'}: {ok}/{len(cals)} calendars addressed correctly" + ("; " + "; ".join(bad) if bad else ""))
sys.exit(1 if bad else 0)
EOF
U=https://raw.githubusercontent.com/cbcoutinho/nextcloud-mcp-server/$REF/$D
if curl -fsS "$U/calendar.py" -o /tmp/ncmcp/cal.$REF.py && curl -fsS "$U/dav_urls.py" -o /tmp/ncmcp/dav.$REF.py \
   && [ -s /tmp/ncmcp/cal.$REF.py ] && [ -s /tmp/ncmcp/dav.$REF.py ]; then
  python3 -I /tmp/ncmcp/calres_gate.py /tmp/ncmcp/cal.$REF.py /tmp/ncmcp/dav.$REF.py /tmp/ncmcp/calendars.before
else
  echo "7B FAIL ($REF): fetch failed -- gate NOT evaluated"; false
fi
```

Measured 2026-12-14 (scratch dir; `calendars` taken live through the fork build with the
same handshake, read-only MCP calls, 4 calendars / 2 with a `%`-URI; the gate script is
the block above, extracted verbatim; sources from a shallow clone at v0.266.1, the
v0.233.0 file via the same raw URL the gate uses). Nothing is carried over from the
2026-12-12 v0.263.0 run:

- **v0.266.1 + live calendars: `7B PASS: 4/4 calendars addressed correctly`, exit 0.**
- Negative control 1, **v0.233.0** (pre-fix upstream, the code the fork patched):
  `7B FAIL: _resolve_calendar_url missing or sync/async changed -- re-read calendar.py by hand`, exit 1.
- Negative control 2, **v0.266.1 with the double decode re-introduced** (one line,
  `diff` = `770c770`: `{calendar_uri}` -> `{unquote(calendar_uri)}` in `_get_calendar_url`):
  `7B FAIL: 2/4 calendars addressed correctly; calendar #3 (pct_uri=True): built URL resolves
  to a different URI; calendar #4 (pct_uri=True): built URL resolves to a different URI`, exit 1.
- (2026-12-12, for the record: the same three results at v0.263.0, the regression line
  there being `766c766`.)

So the gate passes on the shipped fix and fails on both the pre-fix code and a
regression of the fix. It models the resolver with a stubbed `list_calendars`; 4.6 is
the live end-to-end check on the running pod.

**FAIL -> STOP.** Do not commit. `runbooks/update-marker.sh clear nextcloud-mcp`, report.

### 2.8 OpenClaw consumer path unchanged

```bash
kubectl exec -n ai deploy/openclaw -c app -- sh -c 'ls /home/node/.openclaw/lib/node_modules/mcporter/dist/cli.js; node /home/node/.openclaw/lib/node_modules/mcporter/dist/cli.js --version; printenv NEXTCLOUD_MCP_URL'
# expect the cli.js path, a mcporter version and the in-cluster nextcloud-mcp service URL, port 8000, path /mcp.
# Anything else -> the 4.13 config template is wrong: STOP and re-point it, do not skip the consumer gate.
# (Read-only exec into the OpenClaw container: no file written, no process restarted.)
```

### 2.9 HARD STOP GATE: the 4.13 OpenClaw/mcporter gate passes on the fork BEFORE the roll

4.13 is only binding after the roll if the identical block passes before it: its
mcporter JSON output shape (`files` list, `error` / `isError` keys) has never been read by
this planner (no exec into OpenClaw from the planner). So the gate is written once here
and run against the fork now, compared with `files.before` from 2.4 C.

```bash
cat > /tmp/ncmcp/openclaw_call.sh <<'EOF'
#!/usr/bin/env bash
# one read-only mcporter call from inside OpenClaw: nextcloud.nc_webdav_list_directory path=""
kubectl exec -n ai deploy/openclaw -c app -- sh -c '
  M=/home/node/.openclaw/lib/node_modules/mcporter/dist/cli.js
  node "$M" --version >&2
  case "$NEXTCLOUD_MCP_URL" in
    http://nextcloud-mcp.*:8000/mcp) ;;
    *) echo "4.13 STOP: NEXTCLOUD_MCP_URL is not the streamable-HTTP endpoint .../mcp" >&2; exit 3;;
  esac
  cfg=$(mktemp /tmp/mcporter-ncmcp.XXXXXX)
  printf "{\"imports\":[],\"mcpServers\":{\"nextcloud\":{\"baseUrl\":\"%s\",\"headers\":{\"Authorization\":\"\${NEXTCLOUD_MCP_AUTH_HEADER}\"}}}}" "$NEXTCLOUD_MCP_URL" > "$cfg"
  node "$M" call --config "$cfg" --output json --timeout 30000 nextcloud.nc_webdav_list_directory path=""
  rm -f "$cfg"'
EOF
chmod +x /tmp/ncmcp/openclaw_call.sh
cat > /tmp/ncmcp/openclaw_check.py <<'EOF'
# usage: openclaw_check.py <mcporter output> <files.json from call.sh (same server state)>
import json, sys
out, ref = sys.argv[1], sys.argv[2]
raw = open(out).read(); assert raw.strip(), f"{out}: empty"
d = json.loads(raw)
assert "error" not in d and not d.get("isError"), f"OpenClaw/mcporter call FAILED: {json.dumps(d)[:300]}"
got = {f["name"] for f in d.get("files", [])}
r = json.load(open(ref))["result"]
want = {f["name"] for f in (r.get("structuredContent") or json.loads(r["content"][0]["text"]))["files"]}
assert got and got == want, f"root listing via OpenClaw differs: missing={len(want-got)} extra={len(got-want)}"
print(f"4.13 OpenClaw/mcporter PASS: {len(got)} root entries")
EOF
/tmp/ncmcp/openclaw_call.sh > /tmp/ncmcp/openclaw.before
python3 /tmp/ncmcp/openclaw_check.py /tmp/ncmcp/openclaw.before /tmp/ncmcp/files.before
# expect "4.13 OpenClaw/mcporter PASS: 27 root entries" (27 = the 2.4 C baseline of 2026-12-12; use today's count).
# CAN FAIL, replayed 2026-12-14 on scratch inputs (checker extracted verbatim from this block): a matching `files` list
#   -> PASS; `{"error":"Invalid Origin header"}` -> "call FAILED"; a body without `files` -> "differs: missing=2";
#   an empty stdout -> "empty"; one entry missing -> "differs: missing=1". All AssertionError, exit 1.
```

**FAIL here (on the fork) -> the GATE is wrong, not the server.** Do not roll and do not
"skip the consumer gate": read `/tmp/ncmcp/openclaw.before` (it is a root-folder listing,
no secret), fix the parser or the call, re-run until it passes on the fork, record the
change in the execution record, then continue (timebox 10 min; not fixed by then -> STOP,
`runbooks/update-marker.sh clear nextcloud-mcp`, report). Only a gate that passed here may
fail the roll in 4.13.

## 3. Steps

1. Sections 2.0-2.9 green, 2.7 printed PASS, 2.9 printed PASS on the fork. Otherwise stop here.
2. Swap the image block (fork -> upstream). Dry-tested 2026-12-14 on a scratch copy of
   `origin/main:kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml` with macOS
   `/usr/bin/python3 -I`: forward gives one hunk pair `33,35c33,34` + `37,39c36,37`
   (5 comment lines -> 3; `repository:` and `tag:` swapped), `1 file changed, 4
   insertions(+), 6 deletions(-)`, and the result parses to `image: {repository:
   ghcr.io/cbcoutinho/nextcloud-mcp-server, tag: 0.266.1@sha256:312ab6a9…14be}`; a second
   forward run prints `STOP: expected exactly 1 fork image block, found 0` (exit 1); the
   inverse restores the original byte-identical (`cmp` clean).

```bash
cd /Users/mu/code/cberg-home-nextgen || exit 1
git fetch origin main && git merge --ff-only origin/main
cat > /tmp/ncmcp/hr_swap.py <<'EOF'
# usage: hr_swap.py <helmrelease.yaml> forward|inverse
import sys
p, mode = sys.argv[1], sys.argv[2]
FORK = """              # Built by our fork's CI (nachtschatt3n/nextcloud-mcp-server, branch
              # `cberg`): upstream v0.233.0 + a one-line calendar fix (upstream
              # issue #2023: list_events double-decoded names with a literal %).
              # Digest-pinned because GHCR does not enforce tag immutability.
              # Re-base procedure: docs/sops/self-built-image-rebuild.md.
              repository: ghcr.io/nachtschatt3n/nextcloud-mcp-server
              tag: 0.233.0-fix1@sha256:1fa5630891131fd58420e4023ef5c5845a7f73f80547e8a93fd4b6501cac8c2a
"""
UP = """              # Upstream again (plan nextcloud-mcp-0.263.0, retargeted to 0.266.1): the
              # calendar fix our fork carried (upstream issue #2023) shipped in v0.237.3.
              # Digest-pinned because GHCR does not enforce tag immutability.
              repository: ghcr.io/cbcoutinho/nextcloud-mcp-server
              tag: 0.266.1@sha256:312ab6a99d7578d648eba183c38d02abd52da910850cd112a2f4b5d05c8e14be
"""
old, new = (FORK, UP) if mode == "forward" else (UP, FORK)
s = open(p).read()
n = s.count(old)
if n != 1:
    sys.exit(f"STOP: expected exactly 1 {'fork' if mode=='forward' else 'upstream'} image block, found {n} -- file drifted, edit by hand")
open(p, "w").write(s.replace(old, new))
print(f"{mode}: 1 block replaced in {p}")
EOF
python3 -I /tmp/ncmcp/hr_swap.py kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml forward || exit 1
git diff --stat -- kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml    # expect 1 file, 4+/6-
grep -n -e 'repository:' -e 'tag:' kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml
# expect ghcr.io/cbcoutinho/nextcloud-mcp-server and tag: 0.266.1@sha256:312ab6a9…14be
printf '%s\n' 'feat(nextcloud-mcp): back to upstream 0.266.1 (drop fork 0.233.0-fix1)' '' \
  'The calendar double-decode our fork patched (upstream #2023) is fixed' \
  'upstream in v0.237.3. Plan: runbooks/maintenance/plans/nextcloud-mcp-0.263.0.md' \
  '(section 2.7 gate passed).' '' 'security_ref: F-7f7a2cbd' > /tmp/ncmcp/msg-bump.txt
git commit --only kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml -F /tmp/ncmcp/msg-bump.txt
git show --stat HEAD && git log -1 --format=%s   # ONE file; the subject must be YOURS, else amend before push
git push origin main && git rev-parse HEAD > /tmp/ncmcp/bump.sha
date -u +%Y-%m-%dT%H:%M:%SZ > /tmp/ncmcp/merged_at
```

3. Reconcile (the SOP permits forcing inside a window) and watch:

```bash
flux reconcile kustomization nextcloud-mcp -n office --with-source
flux reconcile hr -n office nextcloud-mcp
kubectl rollout status deploy/nextcloud-mcp -n office --timeout=180s
kubectl get pods -n office -l app.kubernetes.io/name=nextcloud-mcp
```

   Single replica, `strategy: Recreate`, no volumes, no migration Job. `rollout status`
   can green-light the OLD generation: 4.2's imageID check is the real gate.

4. Run section 4. Any FAIL -> section 5.
5. Close out (4.16).
6. Only after 4.x is green, in a SEPARATE commit (so the rollback stays one file):
   update `docs/sops/self-built-image-rebuild.md`. Its fork rows (line ~66 table
   `ghcr.io/nachtschatt3n/nextcloud-mcp-server`, line ~296 build-matrix row) must say
   the image is no longer deployed (retired 2026-12-xx by this plan; upstream fixed #2023 in
   v0.237.3). Commit with `git commit --only docs/sops/self-built-image-rebuild.md`,
   check `git log -1 --format=%s`, push. The fork repository and its weekly CI are
   the operator's to archive; nothing in the cluster depends on them after this roll
   except the rollback digest (keep the GHCR package until the plan is `executed` + 7 d).

## 4. Verification

Instruments (for `plan-premises.py --controls`):

- CONTROL: metric `kube_deployment_status_replicas_available`: `{namespace="office",deployment="nextcloud-mcp"}` must read `1` after the roll.
- CONTROL: metric `kube_pod_container_status_restarts_total`: `{namespace="office",container="main",pod=~"nextcloud-mcp-.*"}` must read `0` on the new pod 5 min after Ready.
- CONTROL: metric `container_memory_working_set_bytes`: same selector, must stay below `800Mi` (limit 1Gi).
- CONTROL: metric `ALERTS`: `{namespace=~"office|ai",alertstate="firing"}` must not gain an alertname vs 2.5.

### 4.1 Flux Ready

```bash
kubectl get helmrelease nextcloud-mcp -n office -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} chart={.status.history[0].chartVersion}{"\n"}'
# expect: True chart=5.3.0 (or 5.4.0 if PR #712 landed first; premise)
```

### 4.2 New bytes running, clean start log

```bash
kubectl get pod -n office -l app.kubernetes.io/name=nextcloud-mcp -o jsonpath='{range .items[*]}{.metadata.name} restarts={.status.containerStatuses[0].restartCount} {.status.containerStatuses[0].imageID}{"\n"}{end}'
# expect ONE pod, restarts=0, imageID ghcr.io/cbcoutinho/nextcloud-mcp-server@sha256:312ab6a99d7578d648eba183c38d02abd52da910850cd112a2f4b5d05c8e14be
#   ...nachtschatt3n...@sha256:1fa56308… = the OLD build still serving: wait and re-check, do not pass.
kubectl logs -n office deploy/nextcloud-mcp > /tmp/ncmcp/log.after-start
cat > /tmp/ncmcp/logscan.py <<'EOF'
import re, sys
L=open(sys.argv[1]).read().splitlines()
err=[l for l in L if re.search(r'(^|\s)(ERROR|CRITICAL)\s', l)]
tb=[i for i,l in enumerate(L) if l.startswith('Traceback')]
vc=[i for i in tb if i>0 and 'Could not parse vCard' in L[i-1]]
print(f"lines={len(L)} ERROR/CRITICAL={len(err)} Traceback={len(tb)} vCard-attributed={len(vc)}")
assert L, "EMPTY log -- wrong pod/container; do not pass"
assert not err and len(tb)==len(vc), "unattributed ERROR/CRITICAL/Traceback -- read the log (ImportError = packaging; ValueError 'Configuration validation failed' = config)"
EOF
python3 /tmp/ncmcp/logscan.py /tmp/ncmcp/log.after-start
# BASELINE 2026-12-12 (same scan on the live fork pod, 463 lines): ERROR/CRITICAL=0 Traceback=0.
# This half cannot tell old from new (both clean); the imageID line above is what fails on the old build.
# CAN FAIL: an injected "ERROR" or "Traceback" line in a copy of the log fires the second assert.
```

### 4.3 CONTENTS ASSERTION (lifespan once per container; SAR plugin and multi-user middleware absent)

```bash
kubectl logs -n office deploy/nextcloud-mcp > /tmp/ncmcp/log.now
grep -c 'Starting MCP session in single-user BasicAuth mode' /tmp/ncmcp/log.now
# expect 1 right after start and STILL 1 after 4.4's sessions (app.py:1069 at v0.266.1).
grep -ciE 'plugin sar: (not available, skipping|registering tools)' /tmp/ncmcp/log.now    # expect >=1 (positive control, plugins.py:236/238)
grep -ciE 'plugin sar: registering tools' /tmp/ncmcp/log.now                              # expect 0; >=1 -> STOP, section 5
grep -ci 'BasicAuthMiddleware enabled' /tmp/ncmcp/log.now                                 # expect 0 (app.py:3484); >=1 -> STOP, section 5
```

Baseline of the IDENTICAL commands on the live fork pod (2026-12-12, 463 lines; re-read
2026-12-14, 670 lines, same counts): `Starting MCP session …` = 1, `plugin sar: (not
available|registering tools)` = 1, `registering tools` = 0, `BasicAuthMiddleware enabled` = 0.
So INFO lines are visible and the positive control exists; if it reads 0 on the new build
the two absence greps prove nothing and 4.4 is binding.

**The two absence greps CAN fire (replayed 2026-12-14).** A scratch copy of the live fork
log plus two lines built from the v0.266.1 source literals in the pod's own log format
(the live `INFO     Plugin sar: not available, skipping  plugins.py:130` line with the
message swapped for `plugins.py:238` *"Plugin %s: registering tools"* with `%s`=`sar`, and
for `app.py:3484` *"BasicAuthMiddleware enabled - multi-user BasicAuth pass-through mode
active"*) reads `plugin sar: registering tools` = **1** and `BasicAuthMiddleware enabled` =
**1**; the unmodified live log reads 0 / 0. They remain SECONDARY: 4.4's exact-set diff is
the binding check for the SAR tools (a registered SAR plugin adds `sar_*` names, which 4.4
counts), and a multi-user middleware would also change 4.4b / 4.13 behaviour.

### 4.4 CONTENTS ASSERTION (surface = baseline - 3 + exactly 20; version handshake)

```bash
cat > /tmp/ncmcp/tools.expected_removed <<'EOF'
apply_changes
detect_personal_data
preview_changes
EOF
cat > /tmp/ncmcp/tools.expected_new <<'EOF'
collectives_update_page_content
nc_photos_add_file_to_album
nc_photos_create_album
nc_photos_delete_album
nc_photos_get_file_albums
nc_photos_list_album_files
nc_photos_list_albums
nc_photos_remove_file_from_album
nc_photos_rename_album
nc_search
nc_search_list_providers
nc_webdav_diff_versions
nc_webdav_download_file
nc_webdav_grep_file
nc_whiteboard_add_elements
nc_whiteboard_create
nc_whiteboard_delete_elements
nc_whiteboard_update_elements
open_record
read_document_text
EOF
sort -o /tmp/ncmcp/tools.expected_new /tmp/ncmcp/tools.expected_new        # same collation as tools.before/after
sort -o /tmp/ncmcp/tools.expected_removed /tmp/ncmcp/tools.expected_removed
wc -l < /tmp/ncmcp/tools.expected_removed; wc -l < /tmp/ncmcp/tools.expected_new        # expect 3 and 20
/tmp/ncmcp/call.sh tools/list '{}' > /tmp/ncmcp/tools_list.after.json
python3 -c 'import json; d=json.load(open("/tmp/ncmcp/tools_list.after.json")); [print(t["name"]) for t in d["result"]["tools"]]' | sort > /tmp/ncmcp/tools.after
comm -23 /tmp/ncmcp/tools.before /tmp/ncmcp/tools.after | diff - /tmp/ncmcp/tools.expected_removed && echo 'REMOVED == EXPECTED'
comm -13 /tmp/ncmcp/tools.before /tmp/ncmcp/tools.after | diff - /tmp/ncmcp/tools.expected_new && echo 'NEW == EXPECTED'
grep -c -e '^sar_' -e '^nc_semantic_' -e '^nc_notes_' -e '^nc_tables_' -e '^deck_' -e '^nc_cookbook_' -e '^nc_pantry_' /tmp/ncmcp/tools.after   # expect 0
wc -l < /tmp/ncmcp/tools.after                                                            # expect 164
/tmp/ncmcp/proto.sh | tee /tmp/ncmcp/protocol.after
# expect "2025-06-18 0.266.1". "0.233.0" = old build still serving. (proto.sh sends NO Origin: this line is also the
#   proof that a server-side client still initializes under 0.264.0's Origin check.)
```

Derived from source (1.2), not observed on a pod. A name missing from REMOVED/NEW, or
an extra one, is a FAIL to be read before rollback: an extra `deck_*`/`nc_pantry_*` means
an app was enabled since 2.3; a missing `open_record`/`read_document_text` means the
views were not built (semantic extra missing from the image: 4.14 tells).
**CAN FAIL:** against the live fork build (2026-12-12 baseline) `comm -23 | diff` prints the
three expected removals as missing and `comm -13 | diff` prints all 20 names; `wc -l` = 147.

### 4.4b CONTENTS ASSERTION (0.264.0: a browser Origin is refused on /mcp)

```bash
/tmp/ncmcp/origin.sh | tee /tmp/ncmcp/origin.after
grep -qx 'HTTP 403 invalid-origin-body=1' /tmp/ncmcp/origin.after && echo '4.4b PASS' || echo '4.4b FAIL'
kubectl logs -n office deploy/nextcloud-mcp | grep -ci 'Refused /mcp request from Origin'   # expect >=1 (app.py:1715, WARNING)
```

PASS = the new pod answers the Origin-carrying initialize with `403` and the body
`Invalid Origin header` (`app.py:1716`), and logs the refusal. Together with 4.4's
`protocol.after` (same initialize WITHOUT an Origin -> `2025-06-18 0.266.1`) this proves the
0.264.0 behaviour is exactly "browsers out, server-side clients in".
**CAN FAIL:** the identical script on the live fork read `HTTP 200 invalid-origin-body=0`
on 2026-12-14 (2.4 J) -> `4.4b FAIL`, and its log count was 0. Simulated from source
(scratch, `starlette==1.10.0` as pinned in v0.266.1 `uv.lock`, the `OriginCheckMiddleware`
and `_origin_allowed` code extracted from each tag's `app.py`, CORS defaults from each
tag's `config.py`): v0.263.0 -> with Origin `200`, without `200`; v0.266.1 -> with Origin
`403 'Invalid Origin header'`, without `200`.
A FAIL here on the new pod (200) means the image is not 0.264+ or someone set
`CORS_ALLOW_ORIGINS` / `MCP_ALLOWED_ORIGINS` (premise): read, then section 5. NOT a reason
to set either key.

### 4.5 CONTENTS ASSERTION (calendar LIST and files root: same set)

```bash
/tmp/ncmcp/call.sh tools/call '{"name":"nc_calendar_list_calendars","arguments":{}}' > /tmp/ncmcp/calendars.after
/tmp/ncmcp/call.sh tools/call '{"name":"nc_webdav_list_directory","arguments":{"path":""}}' > /tmp/ncmcp/files.after
python3 - /tmp/ncmcp/calendars.before /tmp/ncmcp/calendars.after /tmp/ncmcp/files.before /tmp/ncmcp/files.after <<'EOF'
import json, sys
from urllib.parse import unquote
CB, CA, FB, FA = sys.argv[1:5]
def result(p):
    r = json.load(open(p))["result"]; assert not r.get("isError"), (p, r)
    return r
def full_unquote(s):
    for _ in range(8):
        n = unquote(s)
        if n == s: return s
        s = n
    raise AssertionError("unquote did not converge")
def cals(p):
    r = result(p)
    sc = r.get("structuredContent") or json.loads(" ".join(c.get("text", "") for c in r.get("content", [])))
    items = sc.get("calendars")
    assert isinstance(items, list) and items, f"{p}: no non-empty `calendars` list"
    out = {}
    for c in items:
        key = full_unquote(c["href"])
        assert key not in out, f"{p}: two calendars collapse to one key"
        out[key] = (c["display_name"], full_unquote(c["name"]))
    return out
b, a = cals(CB), cals(CA)
missing, added = b.keys() - a.keys(), a.keys() - b.keys()
changed = [k for k in b.keys() & a.keys() if b[k] != a[k]]
assert not (missing or added or changed), f"calendar set differs: missing={len(missing)} added={len(added)} changed={len(changed)}"
def names(p):
    r = result(p)
    return {f["name"] for f in (r.get("structuredContent") or json.loads(r["content"][0]["text"]))["files"]}
fb, fa = names(FB), names(FA)
assert fb and fa == fb, f"root listing differs: missing={len(fb-fa)} extra={len(fa-fb)}"
print(f"calendars before/after: {len(b)} {len(a)} | root entries before/after: {len(fb)} {len(fa)} PASS")
EOF
# FAILS on: isError, an empty calendar list, a changed calendar set, an empty or changed root listing.
# Baseline 2026-12-12: 4 calendars, 27 root entries.
```

### 4.6 CONTENTS ASSERTION (per-calendar EVENT reads: the #2023 regression, end to end)

```bash
python3 /tmp/ncmcp/events.py /tmp/ncmcp/calendars.after /tmp/ncmcp/events.after.json
python3 /tmp/ncmcp/events_gate.py /tmp/ncmcp/events.before.json /tmp/ncmcp/events.after.json
# PASS: every calendar non-empty before is non-empty after, |delta| <= 2. Baseline [3, 0, 200, 0].
# FAIL prints: "calendar #N (pct_uri=True): 200 -> 0 events (SILENT EMPTY READ)" -> section 5.
#   On 0.266.1 a broken resolver is more likely to show as isError (CalendarNotFoundError): events.py asserts on that too.
kubectl logs -n office deploy/nextcloud-mcp > /tmp/ncmcp/log.after-events && python3 /tmp/ncmcp/logscan.py /tmp/ncmcp/log.after-events
```

CAN FAIL: demonstrated 2026-10-21 (0.184.5) — `events.py … --emulate-double-decode` read
`[3, 0, 0, 0]` against a real `[3, 0, 200, 0]` and the gate exited 1 with the SILENT EMPTY
READ line; and live on 2026-12-01 upstream 0.231.0 read exactly `[3, 0, 0, 0]`. Limit: the
second `%`-URI calendar holds 0 events in range, so counts cannot see it; 2.7 addresses it.

### 4.7 CONTENTS ASSERTION (OCS path: Talk still answers)

```bash
/tmp/ncmcp/call.sh tools/call '{"name":"talk_list_conversations","arguments":{}}' > /tmp/ncmcp/talk.after
python3 - /tmp/ncmcp/talk.before /tmp/ncmcp/talk.after <<'EOF'
import json, sys
def toks(p):
    r = json.load(open(p))["result"]
    txt = " ".join(c.get("text", "") for c in r.get("content", []))
    assert not r.get("isError"), f"{p}: isError -- {txt[:200]}"
    sc = r.get("structuredContent") or json.loads(txt)
    assert sc.get("success") is True, f"{p}: success={sc.get('success')!r}"
    return {c["token"] for c in sc["results"]}
b, a = toks(sys.argv[1]), toks(sys.argv[2])
assert b, "baseline has 0 conversations -- gate cannot see an empty read; pick another OCS tool"
assert a == b, f"conversation set differs: missing={len(b-a)} added={len(a-b)}"
print(f"4.7 Talk/OCS PASS: {len(a)} conversations before and after")
EOF
# Baseline 2026-12-12: success=True, 2 conversations. FAILS on isError / OCS 997 / success != True / a changed token set.
```

### 4.8 CONTENTS ASSERTION (address books: superset, `%`-URI book still readable)

```bash
/tmp/ncmcp/call.sh tools/call '{"name":"nc_contacts_list_addressbooks","arguments":{}}' > /tmp/ncmcp/addressbooks.after
python3 - <<'PYEOF'
import json, subprocess
def books(p):
    r = json.load(open(p))["result"]; assert not r.get("isError"), r
    sc = r.get("structuredContent") or json.loads(" ".join(c.get("text", "") for c in r["content"]))
    return [a["uri"] for a in sc["addressbooks"]]
b, a = books("/tmp/ncmcp/addressbooks.before"), books("/tmp/ncmcp/addressbooks.after")
assert b, "baseline has 0 address books -- gate cannot see a regression"
assert set(b) <= set(a), f"address books LOST: {sorted(set(b) - set(a))}"
pct = [u for u in b if "%" in u]
assert pct, "baseline has no %-URI address book: gate cannot see a double-decode -- record why, do not pass"
for u in pct + ["contacts"]:
    p = subprocess.run(["/tmp/ncmcp/call.sh", "tools/call", json.dumps({"name": "nc_contacts_list_contacts", "arguments": {"addressbook": u, "limit": 1}})],
                       capture_output=True, text=True, check=True)
    r = json.loads(p.stdout)["result"]
    txt = " ".join(c.get("text", "") for c in r.get("content", []))
    assert not r.get("isError"), f"list_contacts on book #{b.index(u)+1 if u in b else '?'} errored: {txt[:200]}"
    sc = r.get("structuredContent") or json.loads(txt)
    assert sc.get("addressbook") == u and isinstance(sc.get("total_count"), int), f"unexpected list_contacts shape: {txt[:200]}"
print(f"4.8 PASS: {len(b)} books before, {len(a)} after; %-URI books readable: {len(pct)}")
PYEOF
# Baseline 2026-12-12: 4 books, 1 with a literal-% URI. CAN FAIL: demonstrated 2026-12-01 with edited copies of
#   addressbooks.after (dropping `contacts` prints "address books LOST"); a real double decode surfaces as isError (404).
```

### 4.9 CONTENTS ASSERTION (Mail: 0.253.0 pre-list sync answers; date-bound refusal intact)

READ-only: `limit: 1`; only `isError`, the error text and a COUNT are printed, never message contents.

```bash
cat > /tmp/ncmcp/mailgate.py <<'EOF2'
import json, subprocess
def call(name, args):
    p = subprocess.run(["/tmp/ncmcp/call.sh", "tools/call", json.dumps({"name": name, "arguments": args})],
                       capture_output=True, text=True, check=True)
    r = json.loads(p.stdout); res = r.get("result", {})
    return r, res, " ".join(c.get("text", "") for c in res.get("content", []))
_, res, txt = call("nc_mail_list_accounts", {}); assert not res.get("isError"), txt[:200]
accts = (res.get("structuredContent") or json.loads(txt)).get("results") or []
assert accts, "no mail accounts -- gate cannot run; record why, do not pass"
_, res, txt = call("nc_mail_list_mailboxes", {"account_id": accts[0]["id"]}); assert not res.get("isError"), txt[:200]
mbs = (res.get("structuredContent") or json.loads(txt)).get("results") or []
inbox = [m for m in mbs if str(m.get("name", "")).upper() == "INBOX"] or mbs
assert inbox, "no mailboxes on account #1"
mid = inbox[0]["databaseId"]
r, res, txt = call("nc_mail_list_messages", {"mailbox_id": mid, "search_filter": "start:2026-11-01", "limit": 1})
assert not (res.get("isError") or "error" in r), f"valid list refused: {txt[:160] if res.get('isError') else 'JSON-RPC error'}"
n = len((res.get("structuredContent") or json.loads(txt or "{}")).get("results") or [])
assert n == 1, f"INBOX since 2026-11-01 returned {n} messages (expected 1 with limit 1) -- pre-list sync/cache path broken?"
r, res, txt = call("nc_mail_list_messages", {"mailbox_id": mid, "search_filter": "start:plan-probe-not-a-date", "limit": 1})
blob = (txt + json.dumps(r.get("error", ""))).lower()
assert (res.get("isError") or "error" in r) and "invalid search_filter" in blob, f"bad date bound NOT refused: isError={res.get('isError')!r}"
print("4.9 PASS: INBOX list returns 1 message; unparseable start: refused client-side")
EOF2
python3 /tmp/ncmcp/mailgate.py
# Run it once in 2.4 against the fork too. Measured 2026-12-12 on the live fork:
#   "4.9 PASS: INBOX list returns 1 message; unparseable start: refused client-side".
# CAN FAIL: on 0.184.5 the unparseable call returned isError=False with 1 result (measured 2026-12-01), firing the last assert;
#   an INBOX with no mail since 2026-11-01 fires the count assert (then pick an older bound, do not pass blind).
```

### 4.10 CONTENTS ASSERTION (schemas strict; no surviving tool lost an argument except the 0.259.0 one)

```bash
python3 - <<'PYEOF'
import json, subprocess
def tools(p): return {t["name"]: t for t in json.load(open(p))["result"]["tools"]}
b, a = tools("/tmp/ncmcp/tools_list.before.json"), tools("/tmp/ncmcp/tools_list.after.json")
lax = [n for n, t in a.items() if t.get("inputSchema", {}).get("additionalProperties") is not False]
assert a and not lax, f"{len(lax)} of {len(a)} tools do not advertise additionalProperties:false: {lax[:5]}"
ALLOWED_LOSS = {"open_document": {"redact_text", "review"}}   # 0.259.0 BREAKING note
lost = {}
for n in b.keys() & a.keys():
    gone = set(b[n].get("inputSchema", {}).get("properties", {})) - set(a[n].get("inputSchema", {}).get("properties", {}))
    gone -= ALLOWED_LOSS.get(n, set())
    if gone: lost[n] = sorted(gone)
assert not lost, f"surviving tools LOST arguments (consumers may now be refused): {lost}"
def call(args):
    p = json.dumps({"name": "nc_webdav_list_directory", "arguments": args})
    return json.loads(subprocess.run(["/tmp/ncmcp/call.sh", "tools/call", p], capture_output=True, text=True, check=True).stdout)
r = call({"path": "", "plan_probe_unknown_arg": 1})
res = r.get("result", {}); txt = " ".join(c.get("text", "") for c in res.get("content", [])) + json.dumps(r.get("error", ""))
assert (res.get("isError") or "error" in r) and "plan_probe_unknown_arg" in txt, f"undeclared argument NOT refused: {json.dumps(r)[:300]}"
assert not call({"path": ""})["result"].get("isError"), "declared call must still succeed"
print(f"4.10 PASS: {len(a)} strict schemas; no unexpected argument loss; unknown arg refused; declared call ok")
PYEOF
# Measured 2026-12-12 with before = after = the live fork list: "4.10 PASS: 147 strict schemas; …" (all 147 strict).
# CAN FAIL: the same run with `limit` deleted from nc_calendar_list_events in a copy of the after-list prints
#   "surviving tools LOST arguments …: {'nc_calendar_list_events': ['limit']}". The fork DOES advertise
#   open_document `redact_text` and `review` (read 2026-12-12), so ALLOWED_LOSS is exactly the 0.259.0 note.
```

### 4.11 Memory and restarts, 5 min after Ready

```bash
P=$((20000 + RANDOM % 9999))
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $P:9090 >/dev/null 2>&1 & PF=$!; sleep 2
curl -s --data-urlencode 'query=container_memory_working_set_bytes{namespace="office",container="main",pod=~"nextcloud-mcp-.*"}' http://localhost:$P/api/v1/query \
  | python3 -c "
import sys,json; r=json.load(sys.stdin)['data']['result']
assert r, 'EMPTY -- not scraped yet (or Prometheus restarting); retry, do not pass'
for x in r:
    mib=float(x['value'][1])/2**20; print(x['metric']['pod'], f'{mib:.0f} MiB'); assert mib < 800, f'{mib:.0f} MiB >= 800'
"
curl -s --data-urlencode 'query=kube_pod_container_status_restarts_total{namespace="office",container="main",pod=~"nextcloud-mcp-.*"}' http://localhost:$P/api/v1/query \
  | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; assert r, 'EMPTY'; print([(x['metric']['pod'], x['value'][1]) for x in r]); assert all(x['value'][1]=='0' for x in r), 'restarts > 0'"
curl -s --data-urlencode 'query=kube_deployment_status_replicas_available{namespace="office",deployment="nextcloud-mcp"}' http://localhost:$P/api/v1/query \
  | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; assert r, 'EMPTY'; assert r[0]['value'][1]=='1', r; print('available=1')"
kill $PF 2>/dev/null
# The OLD pod's series can linger for the staleness interval: a 'restarts > 0' naming the OLD pod is a retry after 5 min.
```

### 4.12 No new firing alerts

Re-run 2.5 into `/tmp/ncmcp/alerts.after`; `diff /tmp/ncmcp/alerts.before /tmp/ncmcp/alerts.after`
must show no NEW alertname. (`EtcdLeaseRenewalErrorsHigh` is not namespaced office/ai and is
outside this selector.)

### 4.13 The real consumers

OpenClaw (`ai`, mcporter). mcporter exits 0 on `isError`, so the gate is the body. The
scripts are the ones written in 2.9 and already PASSED there against the fork:

```bash
/tmp/ncmcp/openclaw_call.sh > /tmp/ncmcp/openclaw.after
python3 /tmp/ncmcp/openclaw_check.py /tmp/ncmcp/openclaw.after /tmp/ncmcp/files.after
# expect "4.13 OpenClaw/mcporter PASS: <n> root entries" with the same n as 2.9.
```

(The temp config lives in the container's `/tmp` for one call and is removed; it carries no
secret value, only the `${NEXTCLOUD_MCP_AUTH_HEADER}` placeholder mcporter expands.) This
is also the 0.264.0 consumer proof for mcporter: a node client that sent an `Origin` would
now get `403 Invalid Origin header`, which mcporter surfaces as an error body.

Claude Desktop (attended): entry `nextcloud` runs `uvx mcp-proxy --transport streamablehttp
https://nextcloud-mcp.<DOMAIN>/mcp`. Fully quit and relaunch Desktop after the roll, list the
root folder, **ask for this week's events from the busiest calendar** (the human form of 4.6),
and confirm the tool count moved 147 -> 164. A Desktop failure that reads `Invalid Origin
header` is the 0.264.0 change biting a client we believed server-side: report it, roll
back (section 5), and plan the `CORS_ALLOW_ORIGINS` question as its own change. Any other
Desktop-only failure with 4.4, 4.4b and the OpenClaw gate green is a client issue, not a
rollback trigger.

### 4.14 CONTENTS ASSERTION (the running bytes carry the upstream fix and the extras)

```bash
kubectl exec -n office deploy/nextcloud-mcp -c main -- /opt/venv/bin/python -c '
import importlib.util as u, importlib.metadata as md
from nextcloud_client.calendar import CalendarClient as C
m=["pymupdf","pypdfium2","docx","openpyxl","qdrant_client","nextcloud_client"]
r={x: u.find_spec(x) is not None for x in m}; v=(md.version("nextcloud-client"), md.version("nextcloud-mcp-server"))
fix=hasattr(C, "_resolve_calendar_url")
print(r, v, "resolver:", fix); raise SystemExit(0 if all(r.values()) and v==("0.266.1","0.266.1") and fix else 1)' \
  && echo "4.14 PASS" || echo "4.14 FAIL"
# BASELINE 2026-12-12 on the live fork pod: versions 0.233.0/0.233.0, resolver: False -> the gate FAILS on the old build.
# FAIL shapes on the new pod: a False extras module (PDF/Office reads degrade), another version pair, or resolver False
#   (the image does not carry the v0.237.3 fix) -> section 5.
```

### 4.15 Security finding follow-up

Not a pass/fail gate for the roll. The next sweep's image scan decides whether
F-7f7a2cbd closes (it is keyed on the fork image, which is no longer running) and what
the upstream image's own residual is. Record the outcome on the finding, never here.

### 4.16 Close out

`runbooks/update-marker.sh clear nextcloud-mcp`. Set this plan `executed`. Verify (do not
assume) on the next sweep that F-7f7a2cbd resolved, and that Renovate opened/updated a PR for
`ghcr.io/cbcoutinho/nextcloud-mcp-server` newer than 0.266.1 within a day (proof it tracks the
line again; the `*nextcloud-mcp*` deny rule keeps minors held). Then step 6 of section 3.

## 5. Rollback

Stateless (premises: no volumes, no DB keys), so rollback is the inverse image-block edit
to the fork digest, not `git revert` (which refuses in this shared worktree whenever another
session has something staged). Dry-tested 2026-12-12 on a scratch copy: forward then inverse
restores the file byte-identical (`cmp` clean). The fork digest was re-read 200 on GHCR
2026-12-12 and 2026-12-14, and 2.0 re-reads it before the roll. Nothing is forward-only.

```bash
cd /Users/mu/code/cberg-home-nextgen || exit 1
git fetch origin main && git merge --ff-only origin/main
python3 -I /tmp/ncmcp/hr_swap.py kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml inverse || exit 1
git diff --stat -- kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml    # expect 1 file, 6+/4-
printf '%s\n' 'revert(nextcloud-mcp): back to fork 0.233.0-fix1 (from upstream 0.266.1)' '' \
  'Rollback per runbooks/maintenance/plans/nextcloud-mcp-0.263.0.md section 5' \
  '(stateless bridge, image block only).' > /tmp/ncmcp/msg-revert.txt
git commit --only kubernetes/apps/office/nextcloud-mcp/app/helmrelease.yaml -F /tmp/ncmcp/msg-revert.txt
git show --stat HEAD && git log -1 --format=%s    # ONE file; subject = revert(nextcloud-mcp): back to fork ...
git push origin main
flux reconcile kustomization nextcloud-mcp -n office --with-source
flux reconcile hr -n office nextcloud-mcp
kubectl rollout status deploy/nextcloud-mcp -n office --timeout=180s
kubectl get pod -n office -l app.kubernetes.io/name=nextcloud-mcp -o jsonpath='{range .items[*]}{.metadata.name} {.status.containerStatuses[0].imageID}{"\n"}{end}'
# expect imageID ghcr.io/nachtschatt3n/nextcloud-mcp-server@sha256:1fa5630891131fd58420e4023ef5c5845a7f73f80547e8a93fd4b6501cac8c2a
```

If `/tmp/ncmcp/hr_swap.py` is gone (new shell, reboot), re-create it from section 3 step 2.

Confirm the cluster is back:
- 4.4 re-run against the reverted pod: `tools.after` == `tools.before` (147, `comm` empty both
  ways), protocol `2025-06-18 0.233.0`.
- 4.6 re-run into `events.revert.json`, gated against `events.before.json`: `[3, 0, 200, 0]`.
- 4.14 re-run: versions `0.233.0/0.233.0` (resolver False is expected on the fork).
- 4.4b's script re-run: `HTTP 200 invalid-origin-body=0` again (the fork has no Origin check).
- 4.7 and the OpenClaw half of 4.13 re-run; relaunch Claude Desktop.
- Not reverted by this: anything a consumer wrote through the new WRITE tools while the
  target ran (whiteboard elements, photo albums, Collectives page content). Ordinary Nextcloud
  objects; list them from the consumer's session if needed.

## 6. Interference notes

- **Not a Home Assistant restart, no node reboot.** No `ha-voice-link` gate applies.
- **Consumers, not shared infra.** OpenClaw (`ai`, mcporter entry `nextcloud`) and Claude
  Desktop lose three viewer tools and gain 20 (incl. the read-only `nc_search` /
  `nc_search_list_providers`). Both are server-side clients without an `Origin` header,
  so 0.264.0's browser-Origin refusal does not reach them (4.4b, 4.13, Desktop check); any
  BROWSER-based MCP client (MCP Inspector, a web UI calling /mcp directly) is refused from
  now on, and none is wired here (repo grep: the only in-repo consumer is
  `kubernetes/apps/ai/openclaw/app/mcporter-config.yaml`). The calendar regression class is a SILENT
  failure ("no events", not an error), which is why 2.7 + 4.6 exist and the Desktop check asks
  for events. Do not combine with an OpenClaw roll in the same slot (memory: rolling OpenClaw
  during its crons kills detached work); this plan only reads from the OpenClaw container.
- **New WRITE tools** become available to both consumers: whiteboard create/add/update/delete
  elements, photo album create/rename/delete/add/remove (Photos app is disabled here, so those
  calls fail), Collectives page content write. If the operator does not want them, the
  supported lever is `MCP_DISABLED_TOOLS` (0.239.0) in the `nextcloud-mcp-config` SOPS secret
  — a separate, reviewed change, not part of this plan. The operator GO must name this.
- **HelmRelease-wide changes**: `helm-drift-detection` (sat-attended 2026-12-19) and
  `flux-oci-chart-sources` (sun-attended 2026-12-20) both re-render `helmrelease/nextcloud-mcp`;
  in `conflicts_with`, so this plan cannot take either of those slots. PR #712 (app-template
  5.3.0 -> 5.4.0, plan `app-template-5.4.0`, F-e1936864) also re-renders it (batch B2) and is
  in `conflicts_with`: do not merge it in the same slot. The `helmrelease-chart-5.3-or-5.4`
  premise accepts either chart, so their ORDER does not matter.
- **Flux controllers**: `flux-fleet-0.65.0` (draft) rolls flux-operator / flux-instance.
  Steps 3 and 5 here (and the rollback) are `flux reconcile` calls; in `conflicts_with`.
- **Gateway / DNS / CNI / API server**: `envoy-gateway-1.10.1` (draft, exclusive) rolls
  `deploy/network/envoy-internal`, the data plane Claude Desktop uses (4.13); the two
  `envoy-proxy-config-distroless-v1.40.x` plans touch the same Deployments but are blocked and
  marked stale by envoy-gateway-1.10.1; `coredns-1.50.5` rolls the resolver; `cilium-1.20.5`
  the CNI; `etcd-timeouts-5000-500` blinds kubectl. None may share the slot.
- **Node / storage work**: `talos-linux-1.14.6`, `longhorn-1.13.0`, `longhorn-priority-class-critical`.
- **Nextcloud server work** (`nextcloud-notify-push-35.0.4`, a Nextcloud server bump with a
  forward-only `occ upgrade`; `bitnamilegacy-exit-nextcloud-db`, now draft + exclusive;
  `redis-fleet-8.12.2` leg 8, which swaps office/nextcloud-redis and drops every Nextcloud
  session; any future `nextcloud-*` plan): every contents gate is a live call into that
  server; never share a slot, and re-take the 2.4 baselines after any of them runs. After
  35.0.4 the `nextcloud-server-is-35` premise still holds.
- **Prometheus**: 2.5 / 4.11 / 4.12 read it. kube-prometheus-stack-94.7.1 (draft, exclusive)
  is open and is in `conflicts_with`; never the same slot.
- **Same namespace, disjoint resources**: `mealie-3.32.0` is now `status: draft`, re-planned
  to v3.33.0 and unslotted (no longer "vetted sun-attended:2026-12-13"). It restarts mealie in
  `office`; no conflict, but it makes the 2.5 / 4.12 alert diff noisier if adjacent.
  Acceptable to co-schedule.
- **Attended only.** Deny rule plus `capability_change: true`. Never `nightly`.

## 7. What I could not verify (2026-12-12, re-checked 2026-12-14)

- **The target image was not run.** Tool count 164, `serverInfo.version` 0.266.1, the exact
  argument loss on `open_document`, log anchors and the image extras are derived from the
  v0.263.0 and v0.266.1 trees (shallow clones; tool registrations extracted by AST over
  `@*.tool`, `mcp.tool(...)(fn)` and `@app_tool`, cross-checked against the live 147, which the
  same extractor reproduced for v0.233.0 after removing the gated families). The 0.264.0
  Origin refusal was exercised only as extracted source under Starlette 1.10.0, not in the image.
- **The mcporter JSON output shape 4.13 parses** has not been read by this planner (no exec
  into OpenClaw from a planning session). 2.9 runs the gate against the fork before the roll
  for exactly that reason.
- **Whether the 0.259.0 argument removal on `open_document` shows in the fork's advertised
  schema** — 4.10 tolerates exactly those two names; any other loss fails.
- **0.253.0 mail pre-list sync cost**: it triggers a Mail-app sync per list call; not measured.
- **Per-image remediation of F-7f7a2cbd by 0.266.1**: not scanned (1.4).
- **Whether Claude Desktop's `uvx mcp-proxy` sends an `Origin`**: not read in its source;
  inferred from it being a non-browser Python client. The attended Desktop check in 4.13 decides.
- **Write paths** (whiteboard/photos/collectives writes, recurring-occurrence edits): not exercised.
- **Which tool and argument shapes the LLM consumers actually send**: no repo file pins them;
  a consumer that used `preview_changes`/`apply_changes`/`detect_personal_data` breaks (none is
  expected: they were MCP-App viewer-internal tools).

## Repo corrections noted by this planner

- **F-ed5f882b** is an `[AR-029]` acceptance on `ghcr.io/nachtschatt3n/nextcloud-mcp-server:0.233.0-fix1`,
  which is a SELF-BUILT image. CLAUDE.md (F-3355f834): for our own images "wait for upstream"
  is a category error and a fixable CVE is work queue, never an AR-029 acceptance. The
  security-check's self-built exclusion evidently does not cover this fork. Moot after this roll
  (the image stops running), but the classifier gap stands for the next fork.
- `docs/sops/self-built-image-rebuild.md` points the re-base procedure at
  `nextcloud-mcp-0.229.1.md` section 0, a `superseded` plan; step 6 replaces those rows.
- The dispatch brief named target 0.229.1 as "successor per nextcloud-mcp-0.218.0.md": that
  target is BEHIND the live fork (0.233.0) and its plan is already `superseded`. The real
  successor is this upstream-return plan.
- Three nextcloud-mcp plans (`0.202.1`, `0.206.0`, `0.213.2`) still read `status: blocked` on a
  blocker that is resolved twice over (fork 2026-12-01, upstream 2026-12-03); see 1.5.
