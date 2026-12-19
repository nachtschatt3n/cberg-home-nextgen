---
plan_id: phonon-tts-0.9.0
component: phonon-tts
pr: 742                               # Renovate "feat(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 → 0.9.0 )",
                                      # OPEN, MERGEABLE, 3/3 checks SUCCESS, head ebf17974, files exactly helmrelease.yaml +2 -2
                                      # (re-read 2026-12-16 08:10 CET). It diffs FROM 0.8.0, i.e. from what is live: no rebase needed.
kind: image
current: "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
target: "0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d"
update_type: minor                    # 0.x line move 0.8 -> 0.9: at major 0 the minor is the breaking axis. Crosses 0.8.1-0.8.5 too.
risk: medium                          # stateless, read-only model mount, 1 replica, git-revert rollback, no data/schema/model
                                      # migration. NOT low: one jump carries the 0.8.1 default-voice change, the 0.8.5 voice-refusal
                                      # path AND the 0.9.0 CPU synthesis hot-path rewrite (interleaved f32 flow-net linears, fused
                                      # ops, rolling Mimi KV cache, BOS folded into the text prefill). A numerics regression yields
                                      # valid-but-wrong WAV (truncated, run-on, degraded). Section 4 gates each of the three.
est_duration_min: 45                  # pre-checks + 2.7 baseline incl. long-text probe ~10, merge + Recreate ~5, V3 smoke + probes
                                      # ~10, canary/SLO wait to T0+15 ~6 more, HA compare (settle 120 s) ~3, alert/SLO read ~3, slack 8
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/phonon-tts          # values.controllers.phonon-tts.containers.{de,en}.image.tag (two lines, both containers)
    - deployment/phonon-tts           # strategy Recreate: the one pod is replaced; de (:8000/:10401) + en (:8001/:10402) together
    - service/phonon-tts              # unchanged; no endpoints during the Recreate gap
    - pvc/phonon-tts-model            # read only (mounted ro at /models); NOT modified
    - cronjob/phonon-tts-canary       # read only; its Pushgateway series feed V4 and the SLO gate V9
    - deployment/openclaw             # read only: exec target for the stdin smoke/probe scripts (writes nothing in the pod)
    - prometheusrule/phonon-tts-alerts  # read only (ns monitoring)
    - pod/phonon-probe-*              # ONLY if openclaw is not Ready: fallback probe pod (ns ai, --rm, self-deleting)
    - ha-config-entries               # via the HA API: 2.9 snapshot + V8 compare; V8 may reload (never restart) one failed entry
    - renovate-pr/674                 # closed (not merged) in step 1b: the 0.8.5 PR is obsolete once #742 lands
  shared: [monitoring, home-assistant-smarthome]  # monitoring: V4/V9 read Prometheus + Pushgateway and the
                                      # slo:sli_ratio recording (kube-prometheus-stack). home-assistant-smarthome: HA Wyoming TTS
                                      # rides on this pod; V8 reads/reloads HA config entries. flux layer: app-template
                                      # HelmRelease (flux-oci-chart-sources, helm-drift-detection act on every app-template HR)
                                      # is handled in conflicts_with, not shared (round-2 review 2026-12-16).
                                      # No HTTPRoute/Gateway, no Authentik, no Longhorn Volume/PV change, no DNS/CNI.
depends_on: []                        # re-plan 2026-12-16: no longer staged behind phonon-tts-0.8.2, which this plan SUPERSEDES
conflicts_with:
  # window-level conflicts only (2026-12-14 rule); ordering-only overlaps are in touches.shared
  - app-template-5.4.0                # (a) same file + HelmRelease: ai/phonon-tts helmrelease.yaml chart version line
  - open-webui-0.14.0                 # (c) its Read Aloud gate (phonon TTS backend) cannot be judged mid-phonon-upgrade
  - longhorn-1.13.0                   # (b) engine upgrade swaps storage under the RWO phonon-tts-model volume mid-Recreate
  - longhorn-priority-class-critical  # (b) storage downtime: detaches/re-attaches phonon-tts-model
  - talos-linux-1.14.6                # (b) node reboots reschedule the pod, invalidate T0 for V4/V9, re-attach the model volume
  - etcd-timeouts-5000-500            # (b) etcd restarts on all CP nodes stall the apiserver; confounds V1 and the Recreate
  - talos-power-tuning-ab             # (c) EPP/RAPL variants confound V3 perf gates (TTFA/RTF) and V4 canary_rtf
  - helm-drift-detection                # (a) P1 gives helmrelease/ai/phonon-tts a new generation; (c) its rev-gate reads this plan's Helm upgrade as UNEXPLAINED
  - flux-oci-chart-sources               # (b) flux-source/cluster-meta swap under this bump and its git-revert
exclusive: false
security_ref: F-2407abb7              # carried from the superseded phonon-tts-0.8.2; detail stays on the finding record
capability_change: false              # no new feature, port, permission or exposure for THIS deployment. 0.8.x added an OpenAI
                                      # `/v1/audio/transcriptions` route, but without PTTS_ASR_MODEL it answers 501 and Wyoming does
                                      # not advertise `asr` (upstream main.rs/wyoming.rs v0.9.0; V2b asserts 501, premise asserts no
                                      # PTTS_ASR_MODEL). The 0.9.0 additions (new English checkpoints, voice_name-table voices, WebGPU,
                                      # QNN) need a different model on the volume, which this plan does not touch. ClusterIP only.
                                      # One AUDIBLE shift (0.8.1): a voice-less request now gets PTTS_VOICE (Anton/Juniper) instead
                                      # of the checkpoint voice - intended bug fix, same API, gated in V5.
rollback_class: git-revert
finding_refs: [F-f915f6cc, F-c20da7c9, F-2407abb7]  # F-f915f6cc = version drift 0.8.0 -> 0.9.0 (first seen 2026-12-16);
                                      # F-c20da7c9 = the older 0.8.0 -> 0.8.5 drift row; F-2407abb7 = security driver. The last two
                                      # are carried from phonon-tts-0.8.2 (superseded), so the plan-or-page join keeps finding them.
status: vetted   # 2026-12-16 re-plan + review (operator: "rerun all the plans that need to")
review: ready-for-go@2026-12-16   # re-plan (supersedes 0.8.2); reviewer r2 needs-fix (1 blocking: RTF gate indentation) fixed by coordinator + dry-tested PASS/FAIL/empty; flux dropped from touches.shared per r2; premises 12/12 PASS
window: "nightly:2026-12-24"   # 2026-12-16 re-slot: SD-11 AUTO-NIGHT, no GO; ALONE (nightly is strict: shares monitoring with makemkv 12-20)
replanned: "2026-12-16"               # in place after plan-refine premise-fail: was staged 0.8.5 -> 0.9.0 behind phonon-tts-0.8.2;
                                      # now one direct 0.8.0 -> 0.9.0 plan that supersedes it (section 1 "Why one plan").
premises:
  - id: phonon-live-image-is-0-8-0
    why: >-
      The plan bumps FROM 0.8.0 (live, read 2026-12-16). 0.8.5 here means someone ran the superseded phonon-tts-0.8.2 or merged
      #674: the baseline and rollback target are then wrong -> re-plan. 0.9.0 means the work is already applied.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'
    expect_exact: "ghcr.io/gradium-ai/ptts-openai-server:0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629 ghcr.io/gradium-ai/ptts-openai-server:0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
  - id: phonon-repo-pin-is-0-8-0-twice
    why: >-
      PR #742 edits exactly the two 0.8.0 tag lines (de + en). A count other than 2 means the repo moved and the PR no longer
      applies as planned.
    run: grep -c "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
    expect_exact: "2"
  - id: phonon-hr-ready
    why: >-
      Do not stack a bump on a release that is not Ready (upgrade.remediation strategy rollback, retries 3).
    run: kubectl get helmrelease phonon-tts -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: phonon-ready-replicas
    why: >-
      Baseline must be a healthy 1/1 deployment; a down pod prints 0 or empty and fails.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: phonon-env-no-legacy-or-asr
    why: >-
      0.9.0 bails at start if PTTS_MODEL and the deprecated PTTS_CONFIG are both set, or PTTS_MODEL with PTTS_REVISION; and a
      PTTS_ASR_MODEL would switch on speech-to-text (capability_change). Our env must name PTTS_MODEL and PTTS_LANG and none of the
      three others. Prints the env names of both containers (alphabetical per container). Dry-tested 2026-12-16 on the live
      string: matches; with one PTTS_CONFIG or PTTS_ASR_MODEL inserted, or one container missing PTTS_LANG/PTTS_MODEL, no match.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[*].name}'
    expect_matches: '^(?!.*PTTS_CONFIG)(?!.*PTTS_REVISION)(?!.*PTTS_ASR_MODEL)(?=.*PTTS_LANG.*PTTS_LANG).*PTTS_MODEL .*PTTS_MODEL '
  - id: phonon-thread-cap-live
    why: >-
      RAYON_NUM_THREADS=6 and OMP_NUM_THREADS=6 on BOTH containers are load-bearing (RTF 0.75 instead of 0.21 without them,
      docs/sops/phonon-tts.md). 0.9.0's CPU perf work must be judged with the cap in place. Four values expected.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="RAYON_NUM_THREADS")].value}{" "}{.spec.template.spec.containers[*].env[?(@.name=="OMP_NUM_THREADS")].value}'
    expect_exact: "6 6 6 6"
  - id: phonon-strategy-recreate
    why: >-
      Single replica on an RWO Longhorn volume must not RollingUpdate (docs/sops/longhorn-rwo-multi-attach.md).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: phonon-model-pvc-bound
    why: >-
      The model lives only on the static volume (no HF token in the cluster). Unbound = the new pod crash-loops on a missing
      checkpoint.
    run: kubectl get pvc phonon-tts-model -n ai -o jsonpath='{.status.phase}'
    expect_exact: "Bound"
  - id: phonon-voices-pinned-by-name
    why: >-
      House rule: voices by catalog NAME. The V5/V7 gates assume Anton (de) and Juniper (en).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE")].value}'
    expect_exact: "Anton Juniper"
  - id: phonon-openai-voices-alias
    why: >-
      With PTTS_OPENAI_VOICES naming Anton/Juniper, a voice refused by the 0.8.5 signature check makes Aliases::new() bail and
      the container exits (caught by V1) instead of silently starting in the checkpoint voice. A changed alias changes that
      failure-mode reasoning (section 1).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_OPENAI_VOICES")].value}'
    expect_exact: "Anton Juniper"
  - id: phonon-voice-catalog-is-local
    why: >-
      0.8.4 and 0.9.0 re-pin the DEFAULT upstream catalog. That must not apply here: our catalog is the local file on the
      read-only volume, so the served voice set stays 14/38 (V7).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE_CATALOG")].value}'
    expect_exact: "/models/voices/voices.jsonl /models/voices/voices.jsonl"
  - id: phonon-canary-cronjob-not-suspended
    why: >-
      The canary is the V4/V9 instrument; a suspended CronJob pushes nothing new and the freshness clauses fail for the wrong
      reason. Prints true when suspended.
    run: kubectl get cronjob phonon-tts-canary -n ai -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/phonon-tts.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-16"
needs_replan: "premise-fail: phonon-ready-replicas: command produced NO output \u2014 cannot satisfy expect_exact='1'"
needs_replan_since: "2026-12-19"
---

# phonon-tts 0.8.0 -> 0.9.0 (ghcr.io/gradium-ai/ptts-openai-server)

Re-planned IN PLACE on 2026-12-16 after plan-refine flagged `premise-fail`: the first draft was staged as 0.8.5 -> 0.9.0 behind
`phonon-tts-0.8.2`, whose premises could only pass after that plan ran. It is now ONE direct 0.8.0 -> 0.9.0 plan, the exact
change Renovate PR #742 already carries, and it SUPERSEDES `phonon-tts-0.8.2` (status `superseded`, `superseded_by:
phonon-tts-0.9.0`). Every gate of that plan that guards a 0.8.1-0.8.5 change is carried here (V5 default voice, V7 voice
refusal, 2.7b voice signatures), with its 0.8.0 negative control.

## 1. Summary & why held

**What changes.** `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`, the image tag of BOTH containers (`de` line 42, `en`
line 105) moves from `0.8.0@sha256:0656fcbd...` to `0.9.0@sha256:597da33b...` (full digests in frontmatter). Read live
2026-12-16: ghcr tag `0.9.0` and `latest` both resolve to `sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d`;
`0.9.1` returns 404; the only 0.9 tags are `0.9.0` and `0.9.0-vulkan` (GPU variant, never pinned here). PR #742 changes exactly
those two lines (`gh pr diff 742`: 4 changed lines, all `tag:`). Thread cap, voices, catalog path, model path, concurrency
limit, probes and strategy are unchanged. One pod, Recreate, ~1-3 min TTS gap.

**Why held.** `coverage.py`: "0.x release-line move (0.8 -> 0.9), at major 0 the minor IS the breaking axis". Correct to hold:
upstream bumped the minor for stated breaking changes.

**Why one plan, not 0.8.5 then 0.9.0 (supersede decision).** (1) PR #742 already targets live 0.8.0 -> 0.9.0, mergeable and
green; the staged path needed Renovate to rebase it after #674 merged (asynchronous) and a second Recreate/TTS gap on another
night. (2) 0.8.5 is no longer the newest tag, so running phonon-tts-0.8.2 alone would no longer close the version drift
(`F-c20da7c9`/`F-f915f6cc`) or move `F-2407abb7` into the already-newest class: its step 6 premise is now false. (3) A staged
plan whose premises can only pass after its dependency runs is flagged `premise-fail` by every plan-refine pass (this re-plan's
trigger). (4) The 0.9.0 breaking items miss this deployment (below), so 0.9.0 is not a "different job". Cost: the vetted
0.8.2 slot `nightly:2026-12-18` is given up and this draft needs its own review; the attribution of a failure across five patch
releases plus a minor is handled by gating each change separately (V5/V7 for 0.8.1/0.8.5, V3/V6 for 0.9.0), and the rollback
is the same single revert to 0.8.0 either way.

**Release notes read** (source repo `gradium-ai/xn-ptts`; the image path is not a GitHub repo).

*0.9.0* (2026-12-15, marked Latest), the breaking items quoted:
> "Breaking changes, hence 0.9: in the `ptts` Rust API, `FuserConfig` and `LutConditionerConfig` have new public fields, so code
> that builds them with a struct literal needs updating. Android apps on the QNN library need the 2.51 runtime, which the
> library's Maven dependency brings."

Neither applies: we run the prebuilt `ptts-openai-server` binary over HTTP/Wyoming (no Rust API consumer, no Android/QNN). No
migration step exists for a server consumer. What DOES apply, read from the code (`gh api compare v0.8.5...v0.9.0`: 24 commits;
the only server file is `ptts-openai-server/src/tts_model.rs +24 -3`):

- **#462 "speak checkpoints whose voices are a voice_name table"** - `tts_model.rs` gains
  `if m.config.closed_voices() { catalog_names(...) } else { catalog_voices(...) }` (the else-branch is the 0.8.5 code).
  `closed_voices()` is true only for a checkpoint with a `voice_name` conditioner and no voice prompt. Ours (Phonon 40m
  multilingual) has `speaker_wavs` in `fuser.prepend` and no `voice_name` (read live 2026-12-16: `grep -c speaker_wavs` = 1,
  `grep -c voice_name` = 0 on `/models/model/config.json`; pre-check 2.7c). So voice loading stays on the 0.8.5 path.
- **#452 / #454 / #456 "Faster generation"** - the 0.9.0 risk. On CPU it changes the code we execute: flow-net linears via xn's
  `InterleavedLinear` in f32 (upstream test bounds it to 1e-4 relative), fused modulate/gated residual, a rolling Mimi KV cache,
  precomputed RoPE, BOS folded into the text prefill; xn 0.2.16. The plan gates the OUTPUT: long-text duration (catches a
  truncated or run-on rolling cache, V6), F0 per voice (V5), RTF/TTFA (V3/V4), canary + SLO (V4/V9).
- **Voice catalog +5 English voices, default catalog re-pinned (#467)** - not applicable: `PTTS_VOICE_CATALOG` is our local
  file, `HF_HUB_OFFLINE=1`, the volume is not touched -> still 13 de + 37 en catalog voices (+ checkpoint voice), V7 asserts 14/38.
- **New models, WebGPU, QNN QAIRT 2.51, Core ML zip** - not used (CPU server image, 40m model).

*0.8.1-0.8.5* (carried from the superseded phonon-tts-0.8.2, re-checked 2026-12-16: `no API was removed` present once each in
v0.8.1, v0.8.3, v0.8.4, v0.8.5; `made for another model` present in v0.8.5):
- **0.8.1, the audible change:** "`--voice` (`PTTS_VOICE`) sets the voice of requests that name none, for the HTTP API and
  Wyoming." We set `PTTS_VOICE=Anton`/`Juniper`, so a voice-less request (HA `tts.speak` sends none) switches from the checkpoint
  voice to Anton/Juniper. Measured live on 0.8.0 2026-12-16 08:10: voice-less `en` f0 112.7 / 121.9 Hz vs explicit Juniper 162.2
  Hz. Intended fix; a household member may notice a different voice on HA announcements. Gated by V5 (B2 f0 >= 150).
- **0.8.2/0.8.3, text normalisation only** (decimal ranges, units, trailing `)`/`;`/`:` ends on a full stop). Input side; V6's
  German digits floor (B5) covers it.
- **0.8.4, default catalog re-pinned** - not applicable (local catalog, above).
- **0.8.5, voice refusal:** "Voices made for another model are now refused with an error, including catalog and Studio voices,
  which used to load silently (#445, #441)." The loader compares a voice file's safetensors `sig`@`epoch` with the model config's
  `embeddings_ext`. Measured on OUR files 2026-12-16 (pre-check 2.7b): `embeddings_ext: ["ba7a5a45@300"]` and all 102 voice
  files carry `{"sig":"ba7a5a45","epoch":"300"}`. How a refusal would show (upstream `tts_model.rs`/`compat.rs`): a refused
  catalog voice is dropped with `WARN failed to load additional voice embedding`; with OUR `PTTS_OPENAI_VOICES=Anton`/`Juniper`,
  `Aliases::new()` then bails `unknown voice` and the container exits -> crash-loop -> HR `remediation: rollback` -> V1 FAIL.
- **0.8.x server additions** (`gh api compare v0.8.0...v0.9.0`, server files: `api.rs` split into `speech.rs`, `wyoming.rs
  +381 -81`, new `asr_model.rs`/`transcription.rs`): speech-to-text is OFF unless `PTTS_ASR_MODEL` is set (`load_asr` returns
  `None`; `/v1/audio/transcriptions` answers 501 "not served"; Wyoming inserts `asr` into its `info` only when a model is
  loaded). Env compatibility in `main.rs` v0.9.0: `PTTS_MODEL` + `PTTS_LANG` (ours) is the current form; the deprecated
  `PTTS_CONFIG`/`PTTS_REVISION` would bail next to `PTTS_MODEL` - we set neither (premise `phonon-env-no-legacy-or-asr`).

**API compatibility for the consumers** (OpenClaw `say`/`tts-local`, Open WebUI read-aloud, HA Wyoming `tts.phonon_de/en`):
`/v1/audio/speech` and `/v1/audio/voices` keep their routes (`main.rs` v0.9.0); proven at runtime by V3 (`functional` +
`wyoming` smoke modes), V5 (explicit voice, voice-less request, unknown voice -> clean 400) and V8 (HA entries still `loaded`).

**Security driver (F-2407abb7).** Detail stays on the finding record (`runbooks/policy-cli.py finding show F-2407abb7`), none
here. Once the deployment runs the newest upstream tag (0.9.0 today), `security-check.py` (`_newer_upstream_tag_exists()`)
routes any residue to the already-newest accepted class (AR-029): we bump, we never rebuild (CLAUDE.md). Step 5 says how to
close or re-classify from the next scan, never from this plan's prose.

**Hold verdict:** not a false positive in kind (a real 0.x minor), but the stated breaks miss us; the residual risks are the
0.8.1 audible voice change (intended), the 0.8.5 refusal path (our files match) and an audio numerics regression from the 0.9.0
CPU rewrite. Risk `medium`; rollback is a plain revert to 0.8.0.

**Constraints honoured** (CLAUDE.md, docs/sops/phonon-tts.md): thread cap 6 untouched on both containers (premise + V2); model
stays on the static Longhorn volume `phonon-tts-model`, read-only; voices by NAME (`Anton`, `Juniper`); no service URL added to
any doc; `home-automation` wyoming/Whisper workloads not touched.

## 2. Pre-checks

Run from the repo root (`export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"`). STOP on any miss. First:
`.venv/bin/python3 runbooks/plan-premises.py phonon-tts-0.9.0 --require-premises` -> all PASS. A FAIL on
`phonon-live-image-is-0-8-0` that prints a 0.8.5 string = the superseded 0.8.2 path ran anyway: re-plan, do not run.

```bash
# 2.0 The superseded plan is really out of the way
grep -m1 -e '^status:' runbooks/maintenance/plans/phonon-tts-0.8.2.md
# expect `status: superseded` (or the file retired). `vetted`/`scheduled` = both could run -> STOP and report.

# 2.1 PR #742 still the two-line 0.8.0 -> 0.9.0 change, CI green, mergeable
gh pr view 742 --json state,mergeable,title,statusCheckRollup,files --jq '{state,mergeable,title,checks:[.statusCheckRollup[]|.conclusion],files:[.files[]|"\(.path) +\(.additions) -\(.deletions)"]}'
# expect: OPEN, MERGEABLE, title "... ( 0.8.0 → 0.9.0 )", every check SUCCESS,
# files exactly ["kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml +2 -2"] (live 2026-12-16 08:10: exactly that).
# Title naming 0.9.1+ = retarget -> re-plan (needs_replan), not find-and-replace.
gh pr diff 742 | grep -c -e '^-  *tag: 0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629$' -e '^+  *tag: 0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d$'
# expect 4 (live 2026-12-16: 4). Negative control on the same diff: the old staged pattern (-0.8.5 / +0.9.0) counted 2, so the
# grep distinguishes the base. And `gh pr diff 742 | grep -c '^[-+] '` = 4 (no other changed line; live: 4).
# REST quota exhausted -> GraphQL fallback: fetch the PR-head file by headRefOid and diff against main, as in
# phonon-tts-0.8.2 section 2.1 (`gh api graphql ... object(expression:"$OID:kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml")`).

# 2.2 Upstream notes still say what section 1 quotes
gh release view v0.9.0 -R gradium-ai/xn-ptts --json body --jq .body | grep -i -c -e 'Breaking changes, hence 0.9' -e 'FuserConfig' -e 'QNN library need the 2.51 runtime'
# expect 1 (all three needles sit on the one paragraph line; live 2026-12-16: 1). 0 = paragraph edited -> re-read the notes.
for v in v0.8.1 v0.8.3 v0.8.4 v0.8.5; do gh release view $v -R gradium-ai/xn-ptts --json body --jq .body | grep -i -c 'no API was removed'; done
# expect 1 1 1 1 (live 2026-12-16). Also: gh release list -R gradium-ai/xn-ptts --limit 3 -> v0.9.0 still "Latest"; a v0.9.1
# means Renovate will retarget -> re-plan.

# 2.3 Registry digest of 0.9.0 still equals the pin (guards a re-pushed tag)
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:gradium-ai/ptts-openai-server:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.manifest.v1+json" https://ghcr.io/v2/gradium-ai/ptts-openai-server/manifests/0.9.0 | grep -i docker-content-digest
# expect sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d (live 2026-12-16). Never pin a -vulkan tag.

# 2.4 Nothing else in flight
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A | awk 'NR==1 || $5 != "True"'
kubectl get pods -n ai -l app.kubernetes.io/name=phonon-tts
# expect: flux header lines only; one phonon-tts pod 2/2 Running (live 2026-12-16: phonon-tts-6c78c44998-l7286 2/2, 12d)

# 2.5 SLO budget not already burning (a bump on top of an active burn is un-attributable)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'avg_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[7d])' 'slo:error_budget_burn_rate:1h{slo="phonon-tts-availability"}'; do
  curl -s --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"; done
kill $PF
# expect line 1 >= 0.99 and line 2 < 1 (live 2026-12-16 08:12 on 0.8.0: `1` and `0`). EMPTY = the SLI recording is absent
# (SloSliAbsent should be firing) -> V9 would be blind -> STOP. (The EMPTY branch is real: the same reader on a selector that
# matches nothing, `count(phonon_canary_success{job="nonexistent-control"})`, printed EMPTY live.)
```

2.6 **Timing guard (consumers).** Not in the OpenClaw morning-briefing hour, no `say` in flight, and the HA voice check is a
machine check (nobody is present in the nightly):

```bash
voice_busy() { python3 - <<'EOF'
import importlib.util
s = importlib.util.spec_from_file_location("g", "runbooks/lib/ha-integration-gate.py"); g = importlib.util.module_from_spec(s); s.loader.exec_module(g)
ha = g.HA(*g.load_credentials())
print("VOICE-BUSY", ha.template("{{ states.assist_satellite | selectattr('state','in',['listening','processing','responding']) | list | count }} of {{ states.assist_satellite | list | count }}"))
EOF
}
voice_busy
# expect `VOICE-BUSY 0 of N`, N >= 1 (2026-12-12: `0 of 5`; the same template with ['idle'] printed `4 of 5`, so the selector
# reads live states). `0 of 0` or a traceback = UNKNOWN, treat as busy: wait 2 min, re-read, max 5 times; still busy -> skip only
# the V3 concurrency ramp and record `V3 concurrency: skipped (voice session busy)`.
```

2.7 **Baseline capture on the 0.8.0 pod (every section 4 comparison is against THIS).** Exec target `deploy/openclaw -c app`
(Python 3.11, stdin only, nothing written into the pod), with a fallback pod if OpenClaw is not Ready. The fallback image is the
one `cronjob/phonon-tts-canary` runs (read live 2026-12-16):

```bash
kubectl get deploy openclaw -n ai -o jsonpath='{.status.readyReplicas}'   # expect 1 (live 2026-12-16: 1)
phrun() {
  if [ "$(kubectl get deploy openclaw -n ai -o jsonpath='{.status.readyReplicas}')" = "1" ]; then
    kubectl exec -i -n ai deploy/openclaw -c app -- "$@"
  else
    echo "phrun: openclaw not Ready -> fallback pod" >&2
    kubectl run "phonon-probe-$RANDOM$RANDOM" -n ai --rm -i --restart=Never --quiet \
      --image=python:3.15.3-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d --command -- "$@"
  fi
}
for m in functional wyoming; do phrun python3 - $m < runbooks/tests/phonon-tts-smoke.py; done
phrun python3 - perf --runs 10 < runbooks/tests/phonon-tts-smoke.py | tee "${TMPDIR:-/tmp}/phonon090-perf-base.txt"
# expect "RESULT: ALL PASS" each; a FAIL means the 0.8.0 service is already unhealthy -> STOP. RTF_BASE is recorded PER ROW:
# perf prints one `<lang> <size> ... RTF p50=` line per (de|en) x (short|mid|long) = 6 rows (smoke.py perf(), line 161).
grep -c 'RTF p50=' "${TMPDIR:-/tmp}/phonon090-perf-base.txt"   # expect 6; anything else -> the baseline is unusable, re-run once
```

A runner failure (`Error from server`, image pull, no `RESULT:`/probe line) is not a phonon FAIL: re-run once; still nothing ->
the gate is UNKNOWN, report it, no rollback on it alone (V1, V4, V7, V8, V9 do not use the runner).

Write the two probe scripts to scratch paths (NOT repo files; both stdlib only, inlined here so this plan does not depend on the
superseded file):

```bash
P="${TMPDIR:-/tmp}/phonon-probe.py"
cat > "$P" <<'EOF'
# phonon-probe: synthesize TEXT on PORT with VOICE (or NONE = omit the field) REPS times.
# One line per rep: status, duration_s, rms, median F0 (Hz, autocorrelation), voiced frames.
# Non-200, non-WAV, duration < 1 s or rms < 200 prints BAD (silence / error = failure, never a pass).
import json, statistics, struct, sys, urllib.error, urllib.request
port, voice, reps, text = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
url = "http://%s:%d/v1/audio/speech" % ("phonon-tts.ai", port)  # short Service name, no literal consumer URL
def f0(s, rate):
    fr, out, lo, hi = 1024, [], int(rate / 400), int(rate / 60)
    for st in range(0, len(s) - fr - hi, fr):
        x = s[st:st + fr + hi]
        e = sum(v * v for v in x[:fr])
        if e / fr < 1500 ** 2:
            continue
        best, bl = 0, 0
        for lag in range(lo, hi, 2):
            c = sum(x[i] * x[i + lag] for i in range(0, fr, 2))
            if c > best:
                best, bl = c, lag
        if bl and best > 0.3 * e / 2:
            out.append(rate / bl)
    return (round(statistics.median(out), 1) if out else 0.0), len(out)
for _ in range(reps):
    body = {"model": "x", "input": text, "response_format": "wav"}
    if voice != "NONE":
        body["voice"] = voice
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}), timeout=60).read()
    except urllib.error.HTTPError as e:
        print(f"BAD voice={voice} status={e.code}")
        continue
    except Exception as e:
        print(f"BAD voice={voice} transport={e!r}")
        continue
    if r[:4] != b"RIFF":
        print(f"BAD voice={voice} not-wav bytes={len(r)}")
        continue
    ch, rate = struct.unpack("<H", r[22:24])[0], struct.unpack("<I", r[24:28])[0]
    pcm = r[r.find(b"data") + 8:]
    n = len(pcm) // 2
    s = struct.unpack("<%dh" % n, pcm[:n * 2])[::ch]
    dur = len(s) / rate
    rms = (sum(v * v for v in s) / max(len(s), 1)) ** 0.5
    hz, vf = f0(s, rate)
    tag = "OK " if dur >= 1.0 and rms >= 200 else "BAD"
    print(f"{tag} voice={voice} status=200 dur={dur:.2f} rms={rms:.0f} f0={hz} voiced={vf}")
EOF
A="${TMPDIR:-/tmp}/phonon-asr-probe.py"
cat > "$A" <<'EOF'
# asr-probe: POST an empty multipart body to /v1/audio/transcriptions on each port; print the status.
import sys, urllib.error, urllib.request
for port in (8000, 8001):
    req = urllib.request.Request("http://phonon-tts.ai:%d/v1/audio/transcriptions" % port, data=b"--x--\r\n",
                                 headers={"Content-Type": "multipart/form-data; boundary=x"})
    try:
        code = urllib.request.urlopen(req, timeout=15).status
    except urllib.error.HTTPError as e:
        code = e.code
    except Exception as e:
        code = "transport:%r" % (e,)
    print("ASR port=%d status=%s" % (port, code))
EOF
wc -l < "$P"; wc -l < "$A"   # expect 45 and 12 (dry-tested on macOS 2026-12-16)
probe() { phrun python3 - "$@" < "$P"; }
LONG_DE="Guten Morgen. Heute ist Mittwoch, der sechzehnte Dezember. Draußen sind es drei Grad, später wird es bewölkt und gegen Abend kann es leicht regnen. Im Kalender stehen zwei Termine: um zehn Uhr die Besprechung mit dem Team und um halb vier der Zahnarzt. Die Waschmaschine ist seit zwanzig Minuten fertig und sollte ausgeräumt werden. Im Wohnzimmer ist das Licht noch an, und das Fenster im Bad steht offen. Der Paketdienst hat für heute Nachmittag eine Lieferung angekündigt. Denk bitte daran, die Pflanzen auf dem Balkon zu gießen, bevor es dunkel wird."
probe 8001 Juniper 3 "Good morning, the kitchen light is on."       # B1 en explicit
probe 8001 NONE    3 "Good morning, the kitchen light is on."       # B2 en voice-less
probe 8000 Anton   2 "Guten Morgen, das Licht in der Küche ist an."  # B3 de explicit
probe 8000 NONE    2 "Guten Morgen, das Licht in der Küche ist an."  # B4 de voice-less
probe 8000 Anton   3 "Heute zwischen 4,2-3,9 Grad und 1-2,5 mm Regen." # B5 de digits
probe 8001 NoSuchVoice 1 "Good morning."                            # B6 negative control
probe 8000 Anton   2 "$LONG_DE"                                      # B7 long de (553 chars, briefing-shaped)
phrun python3 - < "$A"                                               # B8 transcription route
```

Expected on 0.8.0 (live measurements):

| Probe | 0.8.0 result |
|---|---|
| B1 en `Juniper` | `OK` f0 162.2 (2026-12-16 08:10); 169.0 x3 (2026-12-09) |
| B2 en voice-less | `OK` f0 112.7 / 121.9 (2026-12-16); 110.1 / 114.3 / 112.7 (2026-12-09): the CHECKPOINT voice, not Juniper |
| B3 de `Anton` | `OK` x2, f0 123.7 / 127.7 (2026-12-09) |
| B4 de voice-less | `OK` x2, f0 129.7 / 128.4 (2026-12-09; F0 cannot separate Anton from the checkpoint voice) |
| B5 de digits | `OK` dur 6.08 (2026-12-16); 6.32 / 5.84 / 6.08 (2026-12-09) |
| B6 bad voice | `BAD voice=NoSuchVoice status=400` (2026-12-16; proves the probe prints failure) |
| B7 long de | `OK dur=31.84 f0=117.6` and `OK dur=32.56 f0=121.2` (2026-12-16) |
| B8 transcription | `ASR port=8000 status=404` / `ASR port=8001 status=404` (2026-12-16: route absent on 0.8.0) |

**Record B7's two durations as `B7_BASE` (their mean) and B1/B3 medians - V5/V6 compare against them.** A baseline materially
off these values -> STOP and look before changing anything.

2.7b **0.8.5 voice/model signature match on OUR files** (read-only exec into the phonon pod; nothing written):

```bash
kubectl exec -n ai deploy/phonon-tts -c en -- sh -c 'for f in /models/voices/voices/*.safetensors; do head -c 300 "$f" | grep -ao "\"sig\":\"[0-9a-f]*\",\"epoch\":\"[0-9]*\""; done' | sort | uniq -c
# expect EXACTLY one line: `102 "sig":"ba7a5a45","epoch":"300"` (live 2026-12-16). A foreign voice prints a SECOND line
# (dry-tested 2026-12-12 on a synthetic input); a file with no metadata makes the count < 102. Either -> STOP.
kubectl exec -n ai deploy/phonon-tts -c en -- grep -A1 embeddings_ext /models/model/config.json
# expect `"embeddings_ext": [` then `"ba7a5a45@300"` (live 2026-12-16). Any other value -> STOP (every voice would be refused).
```

2.7c **Section 1's #462 claim: our checkpoint takes voice files** (a pre-check, not a premise: the runner refuses `kubectl exec`):

```bash
kubectl exec -n ai deploy/phonon-tts -c en -- grep -c speaker_wavs /models/model/config.json
# expect 1 (live 2026-12-16). 0 = the model on the volume was swapped for a voice_name-table checkpoint: STOP -> re-plan.
kubectl exec -n ai deploy/phonon-tts -c en -- grep -c voice_name /models/model/config.json
# expect 0 (live 2026-12-16; grep exits 1 on zero matches, the printed `0` is the result).
```

2.8 **Startup line baseline (V7 compares against it).**

```bash
for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | python3 -c "import re,sys;sys.stdout.write(re.sub(r'\x1b\[[0-9;]*m','',sys.stdin.read()))" | grep -i 'model loaded' | grep -o -i 'num_voices=[0-9]* default_voice=[^ ]*'; done
# 0.8.0 prints (live 2026-12-16): `num_voices=14 default_voice=default` and `num_voices=38 default_voice=default`.
# 14 = 13 de catalog voices + checkpoint voice; 38 = 37 en + checkpoint. The ANSI strip is required (colour codes sit before `=`).
```

2.9 **Home Assistant snapshot (V8 compares against it).**

```bash
SNAP="${TMPDIR:-/tmp}/phonon090-ha-snap.json"
python3 runbooks/lib/ha-integration-gate.py snapshot --out "$SNAP"; echo "snap rc=$?"
# expect rc=0. rc 2 = HA unreadable -> STOP.
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); e=sorted(v["state"] for v in s["entries"].values() if v["domain"]=="wyoming" and v["title"]=="Phonon"); w=s["domains"].get("wyoming",{"e":[],"u":[]}); t=sorted(x for x in w["e"] if x.startswith("tts.phonon_") and x not in w["u"]); print("PHONON entries=%s tts=%s" % (",".join(e), ",".join(t)))' "$SNAP"
# expect EXACTLY `PHONON entries=loaded,loaded tts=tts.phonon_de,tts.phonon_en` (2026-12-12; a snapshot with a fabricated third
# Phonon entry printed `entries=loaded,loaded,loaded`, i.e. the line moves). Anything else -> STOP.
```

## 3. Steps

1. Merge Renovate PR #742 (squash). The change is the two tag lines; do not hand-edit them:

   ```bash
   gh pr merge 742 --squash --subject "feat(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 → 0.9.0 )"
   git pull --ff-only origin main
   git log -1 --format=%s
   grep -c "0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
   # expect the PR subject and a count of 2 (today's main prints 0)
   MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); MERGE_SHA=$(git rev-parse HEAD)
   ```

   Fallback only if #742 cannot merge (conflict): edit the two `tag:` lines in
   `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml` to the frontmatter `target` string with the Edit tool (no sed),
   `git commit --only kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml -F <msgfile>`, confirm `git show --stat HEAD` lists
   only that file and `git log -1 --format=%s` is yours (shared worktree), push in its own call, then close #742.

   1b. The 0.8.5 PR is now obsolete. Never merge it (it would conflict or downgrade the pin):
   ```bash
   gh pr view 674 --json state --jq .state
   # OPEN -> gh pr close 674 --comment "Superseded: 0.9.0 landed via #742 (plan phonon-tts-0.9.0)."
   # CLOSED (Renovate auto-closed it) -> nothing to do.
   ```

2. Let the Flux webhook reconcile (no manual `flux reconcile`). Wait for the NEW generation. `rollout status` run right after
   the push reports the still-current 0.8.0 generation as complete (house trap: it green-lights the OLD generation), so first
   wait until Flux has written the 0.9.0 image into the Deployment spec:

   ```bash
   for i in $(seq 1 60); do kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[0].image}' | grep -q '0.9.0@sha256:597da33b' && break; sleep 10; done
   kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'; echo
   # expect ...:0.9.0@sha256:597da33b8f87... . Still 0.8.0 after 10 min = Flux did not apply: report it, this is NOT a V1 FAIL,
   # no revert. Start V1 only after the loop has matched. (Live 2026-12-16 on 0.8.0: the jsonpath prints
   # `...:0.8.0@sha256:0656fcbd...` and the grep does not match, so the loop keeps waiting; the target string matches it.)
   kubectl rollout status deploy/phonon-tts -n ai --timeout=10m
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].imageID}{" "}{.status.containerStatuses[*].ready}{"\n"}{end}'
   # expect ONE pod line, both imageIDs ending @sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d,
   # "true true". A 0656fcbd imageID = old generation still serving; two lines = Recreate not finished.
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}'
   # T0 for section 4
   ```

3. Run section 4 (V8 right after V1, then V2-V7, V9 last at T0+15 min). Do not do step 5 until all pass.

4. Home Assistant: no UI action; V8 checks the link and may reload ONE failed entry via the API. Never restart HA (that would
   make this an HA-restarting plan, which it is not: no `restarts:`, no `ha-voice-link` gate).

5. After PASS: no consumer, secret or OpenClaw change. Findings:
   - `F-f915f6cc` / `F-c20da7c9` (version drift) close on their own once the pin is the newest tag; if not after the next sweep,
     `runbooks/policy-cli.py finding close <id> --commit $MERGE_SHA`.
   - `F-2407abb7`: the next sweep's security check scans the live 0.9.0 image. Resolved -> nothing to do. Residue on the newest
     tag -> it is the AR-029 already-newest class by code; do NOT rebuild, do NOT pin a base layer. Record on the finding:
     `finding detail F-2407abb7 --plan phonon-tts-0.9.0 --detail-file <f>`.
   - Out of scope: `F-47a5e81c` (canary python base), `F-6f697bb7` (doc exposure drift), `F-46c4f87d` (app-template chart).
   Then set `status: executed` (or retire the file) per plans/README.md; retire the superseded phonon-tts-0.8.2 in the same commit.

## 4. Verification

T0 = Ready transition of the new pod. Prometheus via
`kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3` ... `kill $PF`.

- **V1 floor (image actually live; can fail on a Helm rollback):**
  `kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'` must print
  `ghcr.io/gradium-ai/ptts-openai-server:0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d` twice AND
  the HR Ready condition = `True`. The image string is the gate because the HR reads Ready again after `remediation: rollback`
  puts 0.8.0 back (today it prints the 0.8.0 string, so the gate fails until the new generation is live). A container that cannot
  load (a refused voice under `PTTS_OPENAI_VOICES` -> `Aliases::new()` bails; an env combination 0.9.0 rejects) crash-loops, Helm
  rolls back, and it surfaces here. `upgrade.remediation.retries: 3` can flip 0.9.0 <-> 0.8.0 for ~20 min: revert (section 5) at
  the FIRST V1 FAIL. V1 is judged only AFTER the step 2 spec loop has matched 0.9.0 once; a 0.8.0 string before that is Flux not
  having applied yet (report, no revert), and a 0.8.0 string after it is a Helm rollback (= V1 FAIL).
- **V2 config preserved:** re-run premises `phonon-thread-cap-live` -> `6 6 6 6`, `phonon-voices-pinned-by-name` ->
  `Anton Juniper`, `phonon-env-no-legacy-or-asr` -> match, and 2.7c -> `1` / `0`.
- **V2b speech-to-text stays off (capability_change: false holds):** `phrun python3 - < "$A"` must print EXACTLY
  `ASR port=8000 status=501` and `ASR port=8001 status=501` (upstream `transcription.rs` v0.9.0: no ASR model ->
  `not_served(...)`). On 0.8.0 it prints 404 (route absent, live 2026-12-16), so a still-old pod fails this gate; 200 or 400 = an
  ASR model is loaded = FAIL (a capability this plan did not declare).
- **V3 smoke suite + perf (the 0.9.0 perf rewrite):** re-run the 2.7 smoke loop on the new pod: every line PASS,
  `RESULT: ALL PASS` (SOP gates: TTFA p95 < 0.5 s, RTF p95 < 0.4, 1200-char chunk < 20 s, no 5xx,
  `voices <lang> lists Anton/Juniper` - fails if 0.8.5 refused Anton/Juniper, `bad voice -> clean 4xx`). The `functional` and
  `wyoming` modes are the API-compatibility proof for OpenClaw/Open WebUI (OpenAI `/v1/audio/speech`) and HA (Wyoming).
  Additionally, row by row: record RTF_BASE per (lang,size) row in 2.7; any row > 1.5x its own base = FAIL, even if under the
  SOP's 0.4 ceiling (upstream claims faster generation; live canary RTF band 0.11-0.25). Re-run perf with
  `| tee "${TMPDIR:-/tmp}/phonon090-perf-new.txt"` instead of the 2.7 file name, then:
```bash
python3 -c 'import re,sys
rows=lambda f: {(a,b):float(c) for a,b,c in re.findall(r"^(de|en) (short|mid|long) .*RTF p50=([0-9.]+)", open(f).read(), re.M)}
b,n=rows(sys.argv[1]),rows(sys.argv[2]); bad=0
for k in sorted(b):
    v=n.get(k); ok=v is not None and v<=1.5*b[k]; bad+=not ok
    print("RTF-ROW %s %s base=%.3f new=%s %s" % (k[0],k[1],b[k],v,"ok" if ok else "FAIL"))
print("RTF-GATE %s rows=%d/%d" % ("PASS" if len(b)==6 and not bad else "FAIL",len(n),len(b)))' "${TMPDIR:-/tmp}/phonon090-perf-base.txt" "${TMPDIR:-/tmp}/phonon090-perf-new.txt"
# PASS = last line `RTF-GATE PASS rows=6/6`. Dry-tested 2026-12-16 on synthetic perf output in the smoke.py row format:
# identical files -> PASS rows=6/6; en mid 0.110 -> 0.180 -> that row FAIL + RTF-GATE FAIL; a missing new row (`new=None`)
# -> FAIL rows=5/6; an empty baseline -> `RTF-GATE FAIL rows=6/0` (a silent zero cannot pass).
```
  A run overlapping the Recreate fails with status 0: wait for `2/2 Ready` first. Concurrency ramp only if `voice_busy` prints `VOICE-BUSY 0 of N` (N >= 1) right before:
  `phrun python3 - concurrency --seconds 40 --ramps 1,3,5 < runbooks/tests/phonon-tts-smoke.py` -> no 5xx, 429s only above 4
  parallel per language.
- **V4 canary freshness and success** (read at T0 + 10 min):
  `phonon_canary_success{job="phonon-tts-canary"}` = `1` for `lang="de"` and `lang="en"` AND
  `phonon_canary_last_run_timestamp_seconds{job="phonon-tts-canary"} > <T0 epoch>` returns both series (the Pushgateway keeps the
  last push, so without the timestamp clause a stale `success=1` from the old pod reads green). Instrument-alive control first:
  `count(phonon_canary_success{job="phonon-tts-canary"})` must be `2` (live 2026-12-16: 2; newest push 257 s old); no result =
  blind = FAIL.
  CONTROL: metric phonon_canary_success - must read 1 for lang de and en, series pushed after T0.
  CONTROL: metric phonon_canary_last_run_timestamp_seconds - must exceed T0 for both langs (staleness guard).
  CONTROL: metric phonon_canary_rtf - below 0.4 for both langs (live band 0.11-0.25: de 0.2033 / en 0.1857 at review,
  de 0.2074 / en 0.158 re-read 2026-12-16; PhononTTSSlow fires > 0.5).
  CONTROL: metric phonon_canary_ttfa_seconds - below 0.5 for both langs.
  CONTROL: metric kube_pod_container_status_restarts_total - the new pod's de and en containers show 0 restarts at T0 + 15 min.
  CONTROL: alertname PhononTTSPodNotReady - not firing.
  CONTROL: alertname PhononTTSPodCrashLooping - not firing.
  CONTROL: alertname PhononTTSCanaryFailing - not firing and not pending.
  CONTROL: alertname PhononTTSCanaryAbsent - not firing (instrument present).
  CONTROL: alertname PhononTTSSlow - not firing.
- **V5 CONTENTS ASSERTION: the 0.8.1 default voice took effect, explicit voices unchanged** - re-run B1-B4 and B6:
  - B2 (en voice-less) `OK` x3 with f0 >= 150 on ALL three lines. On 0.8.0 it printed 112.7 / 121.9 (live 2026-12-16): this gate
    FAILS on the old image, which is the proof it can fail. After the bump a voice-less en request must take `PTTS_VOICE=Juniper`.
  - B1 (en `Juniper`, positive control) `OK` x3, f0 150-190 AND within 15 Hz of the 2.7 B1 median (a changed flow net that shifts
    the voice moves F0). `BAD ... status=400` = 0.8.5 dropped Juniper -> FAIL.
  - B3 (de `Anton`) `OK` x2 and f0 within 15 Hz of the 2.7 B3 median; `BAD ... status=400` = Anton refused -> FAIL.
  - B4 (de voice-less) `OK` (accepted and speaks; a 4xx would break HA `tts.speak`, which sends no voice). F0 cannot separate
    Anton from the checkpoint voice, so de is asserted as "accepted and speaks"; V7's `default_voice=Anton` proves the default.
  - B6 still `BAD voice=NoSuchVoice status=400` (unknown voice -> clean 4xx).
  - B1 itself outside 150-190 = the probe is not discriminating this run -> INCONCLUSIVE: attended -> listen to one B1/B2/B3 WAV
    and record the verdict; unattended (nightly) -> INCONCLUSIVE = FAIL.
- **V6 CONTENTS ASSERTION: no truncated or run-on audio (0.9.0 rolling KV cache / BOS prefill), German digits not regressed
  (0.8.2/0.8.3 normalisation)** - B7 re-run x2: both `OK`, both durations within `0.8 x B7_BASE` .. `1.25 x B7_BASE`. A cache
  that drops context truncates or garbles the tail (shorter clip or silence -> `BAD`); a missing end-of-text keeps the model
  talking (longer clip). Measured spread on 0.8.0: 31.84 vs 32.56 s (2.2 %), so the band is far outside run-to-run noise and
  inside the failure shapes. B7 names Anton explicitly and ends on a full stop, so neither the 0.8.1 default-voice change nor the
  0.8.3 punctuation fix moves its baseline. Plus B5 (de digits) `OK` x3, every dur >= 4.5 s (0.8.0: 5.84-6.32; since 0.8.2
  "4,2-3,9" is read as two decimals, i.e. equal or longer; a normaliser that swallows the numbers drops below the floor).
- **V7 CONTENTS ASSERTION: every catalog voice loaded, configured default taken (0.8.5 refusal + 0.8.1 default)** - re-run 2.8:
  EXACTLY `num_voices=14 default_voice=Anton` (de) and `num_voices=38 default_voice=Juniper` (en). On 0.8.0 it prints
  `default_voice=default` for both (live 2026-12-16), so this gate FAILS on the old image. A refused voice lowers the count; a
  closed-voice misdetection (#462) prints the checkpoint's own names/counts; empty = the container never finished loading. All
  FAIL. Then the absence check (never the only test):
  ```bash
  for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | grep -i -c -e 'made for another model' -e 'failed to load additional voice' -e 'some voices failed to load' -e 'openai-voices' -e 'skipping voice embedding' -e 'deprecated' -e 'failed to fetch catalog voice'; done
  # expect 0 and 0. The upstream refusal text ("... voice was made for another model ...") piped through the same grep counted 2
  # on a two-line sample (dry test 2026-12-12); `deprecated` catches the --config/--revision warn; `failed to fetch catalog
  # voice` is the 0.9.0 catalog_voices() WARN (upstream gradium-ai/xn-ptts ptts-openai-server/src/tts_model.rs:94 at v0.9.0,
  # read 2026-12-16). Dry test 2026-12-16: an ANSI-coloured sample `WARN ... failed to fetch catalog voice voice=Anton` counted
  # 1; the live 0.8.0 pod printed 0 and 0 with the full needle list. > 0 = FAIL.
  ```
- **V8 Home Assistant's Wyoming link** - immediately after V1:
  ```bash
  OUT="${TMPDIR:-/tmp}/phonon090-ha-compare.out"
  python3 runbooks/lib/ha-integration-gate.py compare --snapshot "$SNAP" --settle 120 --json > "$OUT"; echo "rc=$?"
  python3 -c 'import json,sys; r=json.loads(open(sys.argv[1]).readline())["regressions"]; p=[x for x in r if x[1]=="wyoming" and (x[2]=="Phonon" or x[2].startswith("tts.phonon_"))]; print("PHONON_ROWS=%d OTHER_ROWS=%d" % (len(p), len(r)-len(p)))' "$OUT"
  tail -n +2 "$OUT"
  ```
  `rc=0` -> PASS. `rc=1` with `PHONON_ROWS>=1` -> FAIL. `rc=1` with `PHONON_ROWS=0` -> PASS for this plan, report the rows.
  `rc=2` (HA unreadable) -> notify, never PASS, no rollback on an unknown. (Proven both ways 2026-12-12 against live HA: a
  relabelled `setup_retry` entry printed `PHONON_ROWS=1` rc 1; an unreachable `HASS_URL` printed rc 2.)
- **V9 SLO gate: `phonon-tts-availability` (99 % / 7 d)** - read at T0 + 15 min:
  ```bash
  for q in 'min_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[10m])' 'slo:error_budget_burn_rate:30m{slo="phonon-tts-availability"}' 'avg_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[7d])'; do
    curl -s --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"; done
  # PASS = line 1 == 1 (every canary result from T0+5 to T0+15 succeeded for both langs; one failing lang reads 0.5, both 0),
  #        line 3 >= 0.99 (budget not exhausted by this change; live 2026-12-16: 1).
  # Line 2 is report-only: the Recreate gap itself can burn the 30m window; record it.
  # EMPTY on any line = the SLI recording is absent (SloSliAbsent) = blind = FAIL, never PASS.
  ```
  CONTROL: metric slo:sli_ratio - min over the 10 min after T0+5 must be 1 for slo phonon-tts-availability.
  CONTROL: metric slo:error_budget_burn_rate:30m - recorded for the report (the Recreate gap may burn it).
  CONTROL: alertname SloSliAbsent - not firing (the SLO gate is not blind).
  CONTROL: alertname SloErrorBudgetBurnRateFast - not firing for slo phonon-tts-availability at T0 + 15 min.

PASS = V1-V9 green (V5 INCONCLUSIVE only with a recorded ear check, attended only; V8 `rc=2` never PASS). Any FAIL -> section 5.

## 5. Rollback

Stateless service, read-only model volume, no migration, nothing forward-only: a GitOps revert is complete. Target: 0.8.0.

1. `git revert $MERGE_SHA --no-edit` (or find it with `git log --oneline -3 -- kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`);
   `git show --stat HEAD` lists only the helmrelease; `git log -1 --format=%s` is the revert; push in its own call.
   `REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)`.
2. Flux re-applies the 0.8.0 pin; Recreate (~1-3 min). Confirm: both container images contain
   `0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629`, pod imageIDs `0656fcbd`, `2/2`; 2.7 smoke
   loop ALL PASS; B2 back at the checkpoint voice (~110-122 Hz) and B7 within the 2.7 baseline; 2.8 line back to
   `default_voice=default` for both; B8 back to 404; `phonon_canary_success` 1 for de and en with timestamps newer than
   `REVERTED_AT`; V8 compare against the SAME 2.9 snapshot `rc=0` (or `rc=1` with `PHONON_ROWS=0`). `PHONON_ROWS>=1` after the
   revert = escalate (HA side), no second rollback.
3. Renovate re-opens/keeps the 0.9.0 PR. Do NOT re-open #674 or revive phonon-tts-0.8.2 by hand: record which gate failed on
   `F-f915f6cc` (`finding detail`) and let the next planner decide between a retry and a 0.8.5-only plan. A time-boxed deny rule
   in `runbooks/auto-update-policy.yaml` only if the operator wants 0.9.x held (git-tracked, reviewed). Leave F-2407abb7 open
   with a note.
4. A crash-loop on a missing checkpoint under `/models/model` is the volume, not the image: docs/sops/phonon-tts.md section 4.
   Never delete `phonon-tts-model`.
5. Consumer-side emergency fallback only if TTS must be back before the revert lands: docs/sops/phonon-tts.md "Fallback to the Mac
   mini" (per-consumer repoint).

## 6. Interference notes

- **Supersedes phonon-tts-0.8.2** (2026-12-16; it carried 0.8.0 -> 0.8.5 via PR #674 and was slotted `nightly:2026-12-18`).
  Never run both: 2.0 checks that plan is `superseded`, premise `phonon-live-image-is-0-8-0` fails if it ran anyway. Plans whose
  `conflicts_with` name `phonon-tts-0.8.2` (`app-template-5.4.0`, `open-webui-0.14.0`, `longhorn-1.13.0`,
  `longhorn-priority-class-critical`, `talos-linux-1.14.6`, `etcd-timeouts-5000-500`, `talos-power-tuning-ab`) should name this
  plan instead; plan-refine's repoint follows `superseded_by`, or the coordinator edits them.
- **Everything that speaks loses TTS for ~1-3 min**: OpenClaw `say`/`tts-local` + morning-briefing voice notes, Open WebUI
  read-aloud, HA Wyoming TTS. `openclaw-probe` feeds `OpenClawVoiceProviderDown`. Avoid the briefing hour (2.6).
- **Audible change for the household**: HA announcements (voice-less `tts.speak`) switch from the checkpoint voice to
  Anton/Juniper (0.8.1). Intended; mention it in the window report.
- **Wyoming/Whisper in `home-automation` are not touched.** The phonon pod has no CPU limit by design; V3's ramp and the pure-
  Python F0/long-text probes run only when `voice_busy` reads 0 and are short. B7 adds ~2 x 7 s of synthesis.
- **Shared surfaces (ordering, not conflicts):** `monitoring` (V4/V9 read Prometheus/Pushgateway and the `slo:sli_ratio`
  recording: a same-night kube-prometheus-stack roll, e.g. `kube-prometheus-stack-94.7.1`, blinds them; run it on another night
  or after this plan's V9), `home-assistant-smarthome` (V8; a same-window HA restart confounds it).
- **Conflicts declared** (frontmatter): `app-template-5.4.0` (same HelmRelease file); `open-webui-0.14.0` (Read Aloud gate);
  storage/node/etcd plans that move the RWO model volume or the node; `talos-power-tuning-ab` (perf gates);
  `helm-drift-detection` (vetted, `sat-attended:2026-12-19`): its P1 gives every app-template HelmRelease a new generation,
  `helmrelease/ai/phonon-tts` included (same object), and its `rev-gate.py` snapshots the Helm revision of all 127 releases
  right before P1 and FAILs on any UNEXPLAINED change (helm-drift-detection.md section 1 table row 4: doctored baseline ->
  `UNEXPLAINED ... REV-GATE FAIL` rc 1), so this plan's Helm upgrade in the same window trips a false REV-GATE FAIL and reverts
  P1; `flux-oci-chart-sources` (vetted, `sun-attended:2026-12-20`): swaps the flux-source / cluster-meta layer this bump and its
  git-revert ride on (that plan declares the same for memgraph/plex/mealie/superset/pgvector). Both were previously listed only
  as ordering items under `touches.shared`; this plan is `weekend_attended` (snapshot 2026-12-16), so either slot was reachable.
- **V8 reloads, never restarts** HA; no `restarts: [home-assistant]`, no `ha-voice-link` gate.
- **Not touched:** HTTPRoute/Gateway/Authentik/Homepage, secrets, Longhorn Volume/PV/PVC, consumer config, docs. Thread cap, voice
  names and model volume unchanged by design; any of them in the diff -> reject.
- **Findings:** `F-f915f6cc` (0.9.0 drift), `F-c20da7c9` (0.8.5 drift) and `F-2407abb7` (security) are owned here. `F-f84d11b0`
  (AR-029 acceptance on 0.8.0), `F-47a5e81c` (canary python base), `F-6f697bb7` (doc exposure drift) and `F-46c4f87d`
  (app-template chart) are out of scope.
