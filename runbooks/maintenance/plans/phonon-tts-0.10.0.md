---
plan_id: phonon-tts-0.10.0
component: phonon-tts
pr: 742                               # Renovate RETARGETED #742 to "feat(container): update ghcr.io/gradium-ai/ptts-openai-server
                                      # ( 0.8.0 → 0.10.0 )": OPEN, MERGEABLE, 3/3 checks SUCCESS, head 9ba553e3, files exactly
                                      # helmrelease.yaml +2 -2 (read 2026-12-20). It diffs FROM live 0.8.0: no rebase needed.
kind: image
current: "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
target: "0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690"
update_type: minor                    # 0.x line move 0.8 -> 0.10: at major 0 the minor is the breaking axis. Crosses 0.8.1-0.8.5
                                      # and 0.9.0 too (everything the vetted phonon-tts-0.9.0 gated is carried here).
risk: medium                          # stateless, read-only model mount, 1 replica, git-revert rollback, no data/schema/model
                                      # migration. NOT low: carries the 0.8.1 default-voice change, the 0.8.5 voice-refusal path,
                                      # the 0.9.0 CPU synthesis rewrite (numerics), AND the 0.10.0 multilingual catalog: each server
                                      # now serves 103 voices in 5 languages (was 14 / 38) and Wyoming advertises 5 languages to HA.
est_duration_min: 50                  # 0.9.0's 45 (pre-checks + baseline ~10, merge + Recreate ~5, smoke/probes ~10, canary/SLO to
                                      # T0+15, HA compare settle 120 s) + ~5 for the four 0.10.0 gates (V10-V13, ~1 min each)
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/phonon-tts          # values.controllers.phonon-tts.containers.{de,en}.image.tag (two lines, both containers)
    - deployment/phonon-tts           # strategy Recreate: the one pod is replaced; de (:8000/:10401) + en (:8001/:10402) together
    - service/phonon-tts              # unchanged; no endpoints during the Recreate gap
    - pvc/phonon-tts-model            # read only (mounted ro at /models); NOT modified. Never delete it.
    - cronjob/phonon-tts-canary       # read only; its Pushgateway series feed V4 and the SLO gate V9
    - deployment/openclaw             # read only: exec target for the stdin probe scripts (writes nothing in the pod)
    - prometheusrule/phonon-tts-alerts  # read only (ns monitoring)
    - pod/phonon-probe-*              # ONLY if openclaw is not Ready: fallback probe pod (ns ai, --rm, self-deleting)
    - ha-config-entries               # via the HA API: 2.9 snapshot + V8 compare; V8 may reload (never restart) one failed entry
    - ha-tts-entities                 # tts.phonon_de / tts.phonon_en: their supported_languages/voices change LIVE (HA's Wyoming
                                      # coordinator re-reads `info` every 30 s); V12 calls /api/tts_get_url (no config write)
    - renovate-pr/674                 # closed (not merged) in step 1b: the 0.8.5 PR is obsolete once #742 lands
  shared: [monitoring, home-assistant-smarthome, ha-voice-pipeline]
                                      # monitoring: V4/V9/V13 read Prometheus/Pushgateway + slo:sli_ratio (kube-prometheus-stack).
                                      # home-assistant-smarthome: HA Wyoming TTS rides on this pod; V8 reads/reloads entries.
                                      # ha-voice-pipeline: all 16 assist pipelines use tts.phonon_de/en (pinned language + voice).
                                      # No HTTPRoute/Gateway, no Authentik, no Longhorn Volume/PV change, no DNS/CNI.
depends_on: []
conflicts_with:
  - open-webui-0.14.3                 # (c) its Read Aloud gate runs through this service
  # window-level conflicts only (2026-12-14 rule); ordering-only overlaps are in touches.shared
  - app-template-5.4.0                # (a) same file + HelmRelease: ai/phonon-tts helmrelease.yaml chart version line
  - longhorn-1.13.0                   # (b) engine upgrade swaps storage under the RWO phonon-tts-model volume mid-Recreate
  - longhorn-priority-class-critical  # (b) storage downtime: detaches/re-attaches phonon-tts-model
  - talos-linux-1.14.6                # (b) node reboots reschedule the pod, invalidate T0 for V4/V9, re-attach the model volume
  - etcd-timeouts-5000-500            # (b) etcd restarts on all CP nodes stall the apiserver; confounds V1 and the Recreate
  - talos-power-tuning-ab             # (c) EPP/RAPL variants confound V3 perf gates (TTFA/RTF) and V4 canary_rtf
  - helm-drift-detection              # (a) P1 gives helmrelease/ai/phonon-tts a new generation; (c) its rev-gate reads this plan's Helm upgrade as UNEXPLAINED
  - flux-oci-chart-sources            # (b) flux-source/cluster-meta swap under this bump and its git-revert
exclusive: false
security_ref: F-2407abb7              # detail stays on the finding record (docs/sops/vulnerability-disclosure.md)
capability_change: true               # 0.10.0 CHANGES WHAT THE SERVICE OFFERS, not just how: (1) each container now serves every
                                      # catalog voice in the checkpoint's languages (config.json `languages: [en, fr, de, pt, es]`,
                                      # read live 2026-12-20) -> 103 voices per port instead of 14 / 38, incl. 52 fr/es/pt voices
                                      # no consumer had; (2) a new request field `language` on /v1/audio/speech (per-request
                                      # normalisation); (3) Wyoming `info` lists each voice in its catalog language, so HA's
                                      # tts.phonon_de/en grow from 1 to 5 supported languages. ClusterIP only, no new port/route/
                                      # exposure, no permission. Upstream code: speech.rs, tts_model.rs, wyoming.rs at v0.10.0.
rollback_class: git-revert
finding_refs: [F-f915f6cc, F-c20da7c9, F-2407abb7]  # F-f915f6cc = version drift row (last seen 2026-12-20); F-c20da7c9 = older
                                      # 0.8.0 -> 0.8.5 drift row; F-2407abb7 = security driver. Carried from phonon-tts-0.9.0.
status: vetted   # 2026-12-20 plan-reviewer: ready-for-go, 0 blocking, 14/14 premises PASS. HUMAN-GATED (capability_change: 103 voices in 5 languages in HA/Open WebUI pickers; tts.phonon_en default language flips to "de" on the next HA restart -> tell ha-agent). GO must acknowledge both.
review: ready-for-go@2026-12-20   # nonblocking: F-acd3ce05 (sweep 6e80737b "Phonon TTS unreachable") was an OpenClaw-side transient during its 12:02Z rollout -- out of scope, not a STOP
window: "now:2026-12-20"   # ON-DEMAND NOW run 2026-12-20 (run-now.py stamp; was None)
premises:
  - id: phonon-live-image-is-0-8-0
    why: >-
      The plan bumps FROM 0.8.0 (live, read 2026-12-20). 0.9.0 here means the superseded phonon-tts-0.9.0 ran by some other path
      (its own pre-check 2.1 should have stopped it on the retargeted #742): baseline + rollback target are then wrong -> re-plan.
      0.10.0 means the work is already applied.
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
      0.10.0 (main.rs, unchanged env surface vs 0.9.0) bails if PTTS_MODEL is set next to the deprecated PTTS_CONFIG or
      PTTS_REVISION, and a PTTS_ASR_MODEL would switch speech-to-text on (a capability this plan does not declare). Our env must
      name PTTS_MODEL and PTTS_LANG in both containers and none of the three others. Same regex as phonon-tts-0.9.0 (dry-tested
      2026-12-16: live string matches; one inserted PTTS_CONFIG / PTTS_ASR_MODEL, or one container missing PTTS_LANG, no match).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[*].name}'
    expect_matches: '^(?!.*PTTS_CONFIG)(?!.*PTTS_REVISION)(?!.*PTTS_ASR_MODEL)(?=.*PTTS_LANG.*PTTS_LANG).*PTTS_MODEL .*PTTS_MODEL '
  - id: phonon-thread-cap-live
    why: >-
      RAYON_NUM_THREADS=6 and OMP_NUM_THREADS=6 on BOTH containers are load-bearing (RTF 0.75 instead of 0.21 without them,
      docs/sops/phonon-tts.md). The 0.9.0 CPU rewrite inside this jump must be judged with the cap in place. Four values.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="RAYON_NUM_THREADS")].value}{" "}{.spec.template.spec.containers[*].env[?(@.name=="OMP_NUM_THREADS")].value}'
    expect_exact: "6 6 6 6"
  - id: phonon-strategy-recreate
    why: >-
      Single replica on an RWO Longhorn volume must not RollingUpdate (docs/sops/longhorn-rwo-multi-attach.md).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: phonon-model-pvc-bound
    why: >-
      The model and the voice catalog live only on the static volume (HF_HUB_OFFLINE=1, no HF token). Unbound = the new pod
      crash-loops on a missing checkpoint.
    run: kubectl get pvc phonon-tts-model -n ai -o jsonpath='{.status.phase}'
    expect_exact: "Bound"
  - id: phonon-model-volume-healthy
    why: >-
      The Recreate detaches and re-attaches the RWO volume. The current pod waited ~12 h between scheduling (2026-12-18 21:29Z)
      and container start (2026-12-19 09:28Z), cause not established here; do not start a Recreate on a volume that is not
      attached + healthy right now (read 2026-12-20: `attached healthy`).
    run: kubectl get volume phonon-tts-model -n storage -o jsonpath='{.status.state} {.status.robustness}'
    expect_exact: "attached healthy"
  - id: phonon-voices-pinned-by-name
    why: >-
      House rule: voices by catalog NAME. Gates assume Anton (de) and Juniper (en); both stay in their own language in 0.10.0's
      Wyoming listing (catalog language de / en = --lang), which is what keeps the 16 HA pipelines valid.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE")].value}'
    expect_exact: "Anton Juniper"
  - id: phonon-openai-voices-alias
    why: >-
      With PTTS_OPENAI_VOICES naming Anton/Juniper, a voice refused by the 0.8.5 signature check makes Aliases::new() bail and the
      container exits (caught by V1) instead of silently starting in the checkpoint voice.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_OPENAI_VOICES")].value}'
    expect_exact: "Anton Juniper"
  - id: phonon-voice-catalog-is-local
    why: >-
      Both containers read the local 102-line catalog on the read-only volume. 0.10.0 serves every entry of it whose language the
      checkpoint lists; the V7/V10/V11 counts (103) are derived from THIS file + config.json. A different catalog path invalidates
      every count in section 4.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE_CATALOG")].value}'
    expect_exact: "/models/voices/voices.jsonl /models/voices/voices.jsonl"
  - id: phonon-openclaw-voice-is-jette
    why: >-
      OpenClaw `say`/`tts-local` sends voice Jette to :8000 (V5 B9 gates it). A different voice moves that gate's baseline.
    run: kubectl get deploy openclaw -n ai -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].env[?(@.name=="OPENCLAW_TTS_VOICE")].value}'
    expect_exact: "Jette"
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
generated: "2026-12-20"
---

# phonon-tts 0.8.0 -> 0.10.0 (ghcr.io/gradium-ai/ptts-openai-server)

Written 2026-12-20 (sweep cycle 6e80737b) after Renovate **retargeted PR #742 from 0.9.0 to 0.10.0**. The vetted
`phonon-tts-0.9.0` (slotted `nightly:2026-12-24`) can no longer run as written: its step 1 merges #742, which now carries
0.10.0, and its own pre-check 2.1 (title `0.8.0 → 0.9.0`, diff count 4 on the 0.9.0 digest) STOPS it. This plan carries every
0.9.0 gate (0.8.1 default voice, 0.8.5 refusal, 0.9.0 numerics) plus four gates for 0.10.0. Supersede decision: section 6.

## 1. Summary & why held

**What changes.** `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`, the image tag of BOTH containers (`de` line 42, `en`
line 105) moves from `0.8.0@sha256:0656fcbd...` to `0.10.0@sha256:9e766cfa...` (full digests in frontmatter). Read live
2026-12-20: ghcr `0.10.0` and `latest` both resolve to `sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690`
(OCI index; amd64 manifest `sha256:018a0ce4b1cb...`, image created 2026-12-18T18:34Z, entrypoint `ptts-openai-server`, image
env defaults `PTTS_LANG=en PTTS_QUANT=q8 PTTS_ASR_QUANT=q8_0`, all overridden or inert here). Tags present: `0.9.0`,
`0.9.0-vulkan`, `0.10.0`, `0.10.0-vulkan` (GPU variant, never pinned). `gh pr diff 742`: exactly the two `tag:` lines.
Thread cap, voices, catalog path, model path, concurrency limit, probes and strategy are unchanged. One pod, Recreate, ~1-3 min
TTS gap.

**Why held.** `coverage.py`: "0.x release-line move (0.8 -> 0.10)". Correct to hold. 0.10.0 changes server behaviour this
deployment depends on (below), and upstream has published no release text for it.

**Release notes: there are none for v0.10.0.** `gh release view v0.10.0 -R gradium-ai/xn-ptts` -> 404 (2026-12-20); the newest
GitHub release is still `Phonon 0.9.0` (Latest). The tag `v0.10.0` exists (commit `c6547229`, 2026-12-18T19:21Z), and the
Renovate PR body shows only a compare link for it. So the evidence is the code, read from `gh api
repos/gradium-ai/xn-ptts/compare/v0.9.0...v0.10.0` (22 commits, 9 of them docs). The server-relevant commits:

- `9cd53c59` **"openai-server: take the language per request"** (#475): `speech.rs` gains a non-OpenAI request field
  `language` (normalisation for this request instead of `--lang`; `none` = off; an unknown code -> 400 `param: language`).
  Without the field, behaviour is unchanged (`normalize: None` -> server `--lang`). Our consumers never send it.
- `766a27c0` **"servers: load catalog voices in every language the checkpoint lists"** (#477), `tts_model.rs`:
  `catalog_languages(lang, &m.config.languages)` returns the checkpoint's `languages` plus `--lang`, and `catalog_voices()` now
  keeps every catalog voice in ANY of those (0.9.0: only `--lang`). Upstream README: "The server also serves the voices of a
  voice catalog that are in its language, `PTTS_LANG`, or in one the checkpoint's config lists." **This applies to us in
  full.** `/models/model/config.json` has `"languages": ["en", "fr", "de", "pt", "es"]` and `/models/voices/voices.jsonl` has
  102 voices: en 37, es 25, fr 15, de 13, pt 12, no duplicate names (read live 2026-12-20). So each container goes from 14 (de)
  / 38 (en) voices to **103** (102 catalog + the checkpoint voice).
- `59360e70` **"openai-server: list Wyoming voices in their own language"** (#478), `wyoming.rs`: each voice is listed with
  its CATALOG language (`--lang` for non-catalog voices) and its text is normalised as that language. Upstream README: "With
  a checkpoint trained on several languages, such as `phonon-40m-multilingual`, one server serves the catalog voices of each."
  Our pinned voices keep their language: Anton is catalog `de` on the `de` server, Juniper is catalog `en` on the `en` server.
  So the language Anton/Juniper text is normalised as does not change.
- `ptts/src/synth.rs +24 -6`: plumbing only (normalisation moves into per-request `Defaults`; default = builder's, as before).
  `main.rs +5 -3`: passes `--rewrites` through; **no env/flag added, renamed or removed** (the `PTTS_*` surface is the 0.9.0
  one). `/health` (`{"status":"ok"}`, used by the probes, `openclaw-probe` and the smoke suite), `/v1/audio/speech`,
  `/v1/audio/voices`, `/v1/models` keep their routes and shapes (README table + speech.rs at v0.10.0).
- Model compatibility: no checkpoint-format change in the range. The 0.9.0 `closed_voices()` branch (#462) still does not apply:
  our config has `speaker_wavs` and no `voice_name` (pre-check 2.7c). The 0.8.5 signature check still matches all 102 files
  (2.7b).

**What 0.10.0 does to OUR consumers (the real risk, measured).**
- **OpenClaw** `say` sends `voice: Jette` to :8000; Open WebUI sends OpenAI stock names (`alloy` -> alias Anton). Both
  unaffected: same voice, same normalisation; the voice LIST they could read grows to 103.
- **Home Assistant 2026.12.2** (code read in the running pod, `homeassistant/components/wyoming/tts.py`): a
  `WyomingInfoCoordinator` re-reads `info` every 30 s and `_rebuild_voices()` sets `supported_languages =
  sorted(voice languages)` -> `[de, en, es, fr, pt]` for BOTH entities. The default language moves only "when the current one
  is gone", so it stays `de` / `en` live. All 16 assist pipelines pin `tts_language` + `tts_voice` (de/Anton x 7, en/Juniper x 9,
  read from `.storage/assist_pipeline.pipelines`), and both pairs stay valid. **Latent effect, not a failure of this plan:
  on the NEXT HA restart `tts.phonon_en` re-initialises with `default_language = sorted(...)[0] = "de"`.** Audio is unaffected:
  a voice-less Wyoming request still gets Juniper, normalised as `en`. But a `tts.speak` on `tts.phonon_en` with no `language`
  is then cached and labelled `de`. Report it to the HA owner (section 6). It is not fixable server-side without restricting
  the catalog.
- **Memory**: more voices are held per container. On 0.8.0, de holds 14 voices at 408Mi and en holds 38 voices at 458Mi (kubectl
  top 2026-12-20), so roughly 2 Mi per voice. Estimate for 103 voices: ~600 Mi each, under the 1536Mi limit. V13 gates it.

**Carried from phonon-tts-0.9.0 (re-verified 2026-12-20, still true at 0.10.0):**
*0.9.0* breaking items ("in the `ptts` Rust API, `FuserConfig` and `LutConditionerConfig` have new public fields ... Android apps
on the QNN library need the 2.51 runtime") miss us: we run the prebuilt HTTP/Wyoming binary. Its real risk is the CPU hot-path
rewrite ("a rolling Mimi KV cache, precomputed RoPE and a folded BOS prefill (#452), and xn's interleaved q8 linears, fused ops").
It is gated on the OUTPUT: V3 RTF/TTFA, V5 F0, V6 long-text duration, V4/V9 canary + SLO.
*0.8.1*: "`--voice` (`PTTS_VOICE`) sets the voice of requests that name none". HA voice-less requests switch from the checkpoint
voice to Anton/Juniper. That is audible and intended; V5 B2 gates it. *0.8.2/0.8.3*: text normalisation (V6 B5). *0.8.4*:
default catalog re-pin, n/a (local catalog). *0.8.5*: "Voices made for another model are now refused with an error"; our 102
files all match `ba7a5a45@300` (2.7b), V7 gates it. *0.8.x* ASR route: `/v1/audio/transcriptions` answers 501 without
`PTTS_ASR_MODEL` (V2b).

**Security driver (F-2407abb7).** Detail stays on the finding record (`runbooks/policy-cli.py finding show F-2407abb7`).
Once the deployment runs the newest upstream tag (0.10.0 today), `security-check.py` (`_newer_upstream_tag_exists()`) routes
any residue to the already-newest class (AR-029): we bump, we never rebuild. See step 5.

**Hold verdict:** a real 0.x minor that changes behaviour, not a false positive. Stated breaks: none published. Measured
breaks for our consumers: none expected (pinned voices keep language and normalisation). Visible changes: the voice list
(14/38 -> 103), HA's language list (1 -> 5), the new `language` field, plus everything 0.9.0 brought. Risk `medium`,
`capability_change: true` (see frontmatter), rollback a plain revert to 0.8.0.

**Constraints honoured** (CLAUDE.md, docs/sops/phonon-tts.md): thread cap 6 untouched on both containers. The model stays on the
static Longhorn volume `phonon-tts-model`, read-only, never deleted. Voices by NAME (`Anton`, `Juniper`, `Jette`). No service
URL in any doc. `home-automation` wyoming/Whisper workloads are not touched. HA is never restarted.

## 2. Pre-checks

Run from the repo root (`export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"`). STOP on any miss. First:
`.venv/bin/python3 runbooks/plan-premises.py phonon-tts-0.10.0 --require-premises` -> all PASS. A FAIL on
`phonon-live-image-is-0-8-0` that prints a 0.9.0 string = the superseded plan ran: re-plan, do not run.

```bash
# 2.0 The superseded plan is really out of the way (the coordinator supersedes it; this plan never edits it)
grep -m1 -e '^status:' runbooks/maintenance/plans/phonon-tts-0.9.0.md
# expect `status: superseded` (or the file retired). `vetted`/`scheduled` = both could run -> STOP and report.

# 2.1 PR #742 still the two-line 0.8.0 -> 0.10.0 change, CI green, mergeable
gh pr view 742 --json state,mergeable,title,statusCheckRollup,files --jq '{state,mergeable,title,checks:[.statusCheckRollup[]|.conclusion],files:[.files[]|"\(.path) +\(.additions) -\(.deletions)"]}'
# expect: OPEN, MERGEABLE, title "... ( 0.8.0 → 0.10.0 )", every check SUCCESS,
# files exactly ["kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml +2 -2"] (live 2026-12-20: exactly that, head 9ba553e3).
# Title naming 0.10.1+ / 0.11 = retarget -> needs_replan, not find-and-replace.
gh pr diff 742 | grep -c -e '^-  *tag: 0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629$' -e '^+  *tag: 0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690$'
# expect 4 (2 removed + 2 added). The 0.9.0 plan's needle (+0.9.0@597da33b) counts 2 on this diff (only the - lines), so the
# grep distinguishes the target. And `gh pr diff 742 | grep -c '^[-+] '` = 4 (no other changed line).

# 2.2 Upstream: still no release text, or read it if one appeared
gh release view v0.10.0 -R gradium-ai/xn-ptts --json body --jq .body
# 2026-12-20: HTTP 404 (no release). If a body now exists: grep -i -c -e 'breaking' -e 'removed' -e 'renamed' on it; any hit
# that names an env/flag/route/voice behaviour not in section 1 -> STOP, needs_replan "notes-unverified".
gh api repos/gradium-ai/xn-ptts/compare/v0.9.0...v0.10.0 --jq '.total_commits, ([.files[]|select(.filename|startswith("ptts-openai-server/src/"))|.filename]|join(" "))'
# expect `22` and `ptts-openai-server/src/main.rs ptts-openai-server/src/speech.rs ptts-openai-server/src/tts_model.rs
# ptts-openai-server/src/wyoming.rs` (live 2026-12-20). Another number / file = the tag moved -> STOP.

# 2.3 Registry digest of 0.10.0 still equals the pin (guards a re-pushed tag)
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:gradium-ai/ptts-openai-server:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.manifest.v1+json" https://ghcr.io/v2/gradium-ai/ptts-openai-server/manifests/0.10.0 | grep -i docker-content-digest
# expect sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690 (live 2026-12-20). Never pin a -vulkan tag.

# 2.4 Nothing else in flight
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A | awk 'NR==1 || $5 != "True"'
kubectl get pods -n ai -l app.kubernetes.io/name=phonon-tts
# expect: flux header lines only; one phonon-tts pod 2/2 Running (live 2026-12-20: phonon-tts-6c78c44998-97sjj 2/2, 0 restarts)

# 2.5 SLO budget not already burning (a bump on top of an active burn is un-attributable)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'avg_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[7d])' 'slo:error_budget_burn_rate:1h{slo="phonon-tts-availability"}'; do
  curl -s --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"; done
kill $PF 2>/dev/null
# expect line 1 >= 0.99 and line 2 < 1. EMPTY = SLI recording absent (SloSliAbsent) -> V9 would be blind -> STOP.
```

2.6 **Timing guard (consumers).** Not in the OpenClaw morning-briefing hour, no `say` in flight, no voice session active:

```bash
voice_busy() { python3 - <<'EOF'
import importlib.util
s = importlib.util.spec_from_file_location("g", "runbooks/lib/ha-integration-gate.py"); g = importlib.util.module_from_spec(s); s.loader.exec_module(g)
ha = g.HA(*g.load_credentials())
print("VOICE-BUSY", ha.template("{{ states.assist_satellite | selectattr('state','in',['listening','processing','responding']) | list | count }} of {{ states.assist_satellite | list | count }}"))
EOF
}
voice_busy
# expect `VOICE-BUSY 0 of N`, N >= 1 (2026-12-12: `0 of 5`). `0 of 0` or a traceback = UNKNOWN, treat as busy: wait 2 min,
# re-read, max 5 times; still busy -> skip only the V3 concurrency ramp and record `V3 concurrency: skipped (voice session busy)`.
```

2.7 **Baseline capture on the 0.8.0 pod (every section 4 comparison is against THIS).** Exec target `deploy/openclaw -c app`
(stdin only, nothing written into the pod). If OpenClaw is not Ready, a fallback pod runs the canary's image. OpenClaw was
mid-restart (1/2) when this plan was written, and every 2026-12-20 baseline below was taken through the fallback.

```bash
kubectl get deploy openclaw -n ai -o jsonpath='{.status.readyReplicas}'   # 1 = exec target usable; else the fallback is used
kubectl get cronjob phonon-tts-canary -n ai -o jsonpath='{.spec.jobTemplate.spec.template.spec.containers[0].image}'; echo
# expect python:3.15.3-slim@sha256:b70a7fb3e60ceaf202ec9643be7d05cfddd334840ec58c54cda64242d743e41d (live 2026-12-20).
# If the canary moved to another tag, put THAT string in phrun below (same image the canary already runs in ns ai).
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
phrun python3 - perf --runs 10 < runbooks/tests/phonon-tts-smoke.py | tee "${TMPDIR:-/tmp}/phonon0100-perf-base.txt"
# expect "RESULT: ALL PASS" each; a FAIL means the 0.8.0 service is already unhealthy -> STOP.
grep -c 'RTF p50=' "${TMPDIR:-/tmp}/phonon0100-perf-base.txt"   # expect 6 (de|en x short|mid|long); else re-run once
```

A runner failure (`Error from server`, image pull, no `RESULT:`/probe line) is not a phonon FAIL: re-run once; still nothing ->
the gate is UNKNOWN, report it, no rollback on it alone (V1, V4, V7, V8, V9, V13 do not use the runner).

Write the probe scripts to scratch paths (NOT repo files; all stdlib only). `$P` and `$A` are verbatim from phonon-tts-0.9.0.
`$W`, `$V`, `$L` and `$H` are new for 0.10.0 and were each run live against 0.8.0 on 2026-12-20:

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
W="${TMPDIR:-/tmp}/phonon-wy-lang.py"
cat > "$W" <<'EOF'
# wy-lang: Wyoming describe on 10401 (de) / 10402 (en); per server print voice count, per-language
# counts, and the languages of the pinned voice. No info / no voices prints BAD (never a pass).
import json, socket, sys
PIN = {10401: "Anton", 10402: "Juniper"}
for port, pin in PIN.items():
    try:
        s = socket.create_connection(("phonon-tts.ai", port), timeout=10)
        s.sendall(json.dumps({"type": "describe"}).encode() + b"\n")
        f = s.makefile("rb"); ev = json.loads(f.readline()); n = ev.get("data_length") or 0
        data = json.loads(f.read(n)) if n else (ev.get("data") or {})
        s.close()
    except Exception as e:
        print("WYLANG BAD port=%d transport=%r" % (port, e)); continue
    vs = [v for p in data.get("tts") or [] for v in p.get("voices") or []]
    if not vs:
        print("WYLANG BAD port=%d no-voices" % port); continue
    per = {}
    for v in vs:
        for l in v.get("languages") or ["?"]:
            per[l] = per.get(l, 0) + 1
    pl = [v.get("languages") for v in vs if v.get("name") == pin]
    print("WYLANG port=%d voices=%d langs=%s %s=%s" % (port, len(vs), ",".join("%s:%d" % kv for kv in sorted(per.items())), pin, pl[0] if pl else "MISSING"))
EOF
V="${TMPDIR:-/tmp}/phonon-voices-count.py"
cat > "$V" <<'EOF'
# voices-count: GET /v1/audio/voices and /v1/models on 8000/8001; print voice count, aliases, model languages.
import json, sys, urllib.request
for port in (8000, 8001):
    try:
        v = json.loads(urllib.request.urlopen("http://phonon-tts.ai:%d/v1/audio/voices" % port, timeout=10).read())
        m = json.loads(urllib.request.urlopen("http://phonon-tts.ai:%d/v1/models" % port, timeout=10).read())
        h = json.loads(urllib.request.urlopen("http://phonon-tts.ai:%d/health" % port, timeout=10).read())
    except Exception as e:
        print("VOICES BAD port=%d %r" % (port, e)); continue
    names = [x if isinstance(x, str) else (x.get("id") or x.get("name")) for x in v.get("voices", [])]
    langs = sorted({l for d in m.get("data", []) for l in (d.get("languages") or [])})
    print("VOICES port=%d n=%d anton=%s juniper=%s aliases=%s model_langs=%s health=%s" % (port, len(names), "Anton" in names, "Juniper" in names, json.dumps(v.get("aliases", {}), sort_keys=True), ",".join(langs) or "NONE", h.get("status")))
EOF
L="${TMPDIR:-/tmp}/phonon-lang-probe.py"
cat > "$L" <<'EOF'
# lang-probe: the 0.10.0 per-request `language` field on port 8000. Prints one status line per case.
import json, urllib.error, urllib.request
CASES = [("xx", "Anton", "Guten Morgen."), ("de", "Anton", "Guten Morgen."), ("fr", "Coralie", "Bonjour, la lumière est allumée.")]
for lang, voice, text in CASES:
    body = {"model": "x", "input": text, "voice": voice, "response_format": "wav", "language": lang}
    req = urllib.request.Request("http://phonon-tts.ai:8000/v1/audio/speech", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        r = urllib.request.urlopen(req, timeout=60); b = r.read(); code, param = r.status, "-"
    except urllib.error.HTTPError as e:
        b = e.read(); code = e.code
        try: param = json.loads(b)["error"].get("param")
        except Exception: param = "?"
    except Exception as e:
        print("LANG BAD language=%s transport=%r" % (lang, e)); continue
    print("LANG language=%s voice=%s status=%s param=%s bytes=%d" % (lang, voice, code, param, len(b)))
EOF
H="${TMPDIR:-/tmp}/phonon-ha-tts.py"
cat > "$H" <<'EOF'
# ha-tts: end-to-end HA -> Wyoming -> Phonon. For each engine, ask HA for a TTS URL (tts_get_url) with the
# pipeline's language+voice, fetch the audio through HA, print bytes and magic. HTTP error / < 4000 bytes = BAD.
import importlib.util, sys, urllib.request
s = importlib.util.spec_from_file_location("g", "runbooks/lib/ha-integration-gate.py"); g = importlib.util.module_from_spec(s); s.loader.exec_module(g)
url, tok = g.load_credentials(); ha = g.HA(url, tok)
CASES = [("tts.phonon_de", "de", "Anton", "Das Licht im Flur ist jetzt aus."),
         ("tts.phonon_en", "en", "Juniper", "The hallway light is off now."),
         ("tts.phonon_en", "fr", "Coralie", "La lumière du couloir est éteinte.")]  # 0.10.0 only: fr catalog voice on the en server
for eng, lang, voice, msg in CASES:
    try:
        r = ha.post("/api/tts_get_url", {"engine_id": eng, "message": msg, "language": lang, "options": {"voice": voice}, "cache": False})
        u = r["url"] if isinstance(r, dict) else None
        req = urllib.request.Request(u, headers={"Authorization": "Bearer " + tok})
        b = urllib.request.urlopen(req, timeout=60).read()
    except Exception as e:
        print(("HATTS BAD %s lang=%s %r" % (eng, lang, e))[:200]); continue
    tag = "OK " if len(b) >= 4000 else "BAD"
    print("HATTS %s %s lang=%s voice=%s bytes=%d magic=%r" % (tag, eng, lang, voice, len(b), b[:4]))
EOF
wc -l < "$P"; wc -l < "$A"; wc -l < "$W"; wc -l < "$V"; wc -l < "$L"; wc -l < "$H"   # expect 45 12 22 12 15 18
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
probe 8000 Jette   2 "Guten Morgen, das Licht in der Küche ist an."  # B9 OpenClaw's voice
probe 8000 Coralie 1 "Bonjour, la lumière est allumée."              # B10 fr catalog voice on the de port
phrun python3 - < "$W"                                               # B11 Wyoming languages
phrun python3 - < "$V"                                               # B12 HTTP voice list / models / health
phrun python3 - < "$L"                                               # B13 per-request language field
python3 "$H"                                                         # B14 HA end-to-end (runs on the Mac, repo root)
kubectl top pod -n ai -l app.kubernetes.io/name=phonon-tts --containers   # B15 memory
```

Expected on 0.8.0 (live measurements):

| Probe | 0.8.0 result |
|---|---|
| B1 en `Juniper` | `OK` f0 162.2 (2026-12-16); 169.0 x3 (2026-12-09) |
| B2 en voice-less | `OK` f0 112.7 / 121.9 (2026-12-16): the CHECKPOINT voice, not Juniper |
| B3 de `Anton` | `OK` x2, f0 123.7 / 127.7 (2026-12-09) |
| B4 de voice-less | `OK` x2, f0 129.7 / 128.4 (2026-12-09) |
| B5 de digits | `OK` dur 5.84-6.32 |
| B6 bad voice | `BAD voice=NoSuchVoice status=400` (proves the probe prints failure) |
| B7 long de | `OK dur=31.84 f0=117.6` / `OK dur=32.56 f0=121.2` (2026-12-16) |
| B8 transcription | `ASR port=8000 status=404` / `ASR port=8001 status=404` (route absent on 0.8.0) |
| B9 de `Jette` | `OK dur=2.80 f0=214.3` / `OK dur=2.80 f0=200.0` (2026-12-20) |
| B10 de port `Coralie` | `BAD voice=Coralie status=400` (2026-12-20: fr voices not served on 0.8.0) |
| B11 Wyoming | `WYLANG port=10401 voices=14 langs=de:14 Anton=['de']` / `WYLANG port=10402 voices=38 langs=en:38 Juniper=['en']` (2026-12-20) |
| B12 HTTP voices | `VOICES port=8000 n=14 anton=True juniper=False aliases={...13 x "Anton"} model_langs=de,en,es,fr,pt health=ok`; `port=8001 n=38 anton=False juniper=True ... "Juniper" ... health=ok` (2026-12-20) |
| B13 language field | `language=xx ... status=200` (field IGNORED on 0.8.0), `language=de ... status=200`, `language=fr voice=Coralie status=400 param=voice` (2026-12-20) |
| B14 HA e2e | `HATTS OK tts.phonon_de lang=de voice=Anton bytes=24932`, `HATTS OK tts.phonon_en lang=en voice=Juniper bytes=21116`, `HATTS BAD tts.phonon_en lang=fr GateError('HA POST /api/tts_get_url -> HTTP 500')` (2026-12-20) |
| B15 memory | de 408Mi, en 458Mi (2026-12-20) |

**Record B7's mean as `B7_BASE`, B1/B3/B9 medians.** V5/V6 compare against them. A baseline materially off these values ->
STOP and look before changing anything.

2.7b **0.8.5 voice/model signature match on OUR files** (read-only exec into the phonon pod; nothing written). With 0.10.0
every one of the 102 files is loaded by BOTH containers, so a single foreign file now matters to both:

```bash
kubectl exec -n ai deploy/phonon-tts -c en -- sh -c 'for f in /models/voices/voices/*.safetensors; do head -c 300 "$f" | grep -ao "\"sig\":\"[0-9a-f]*\",\"epoch\":\"[0-9]*\""; done' | sort | uniq -c
# expect EXACTLY one line: `102 "sig":"ba7a5a45","epoch":"300"` (live 2026-12-16). A second line or a count < 102 -> STOP.
kubectl exec -n ai deploy/phonon-tts -c en -- grep -A1 embeddings_ext /models/model/config.json
# expect `"embeddings_ext": [` then `"ba7a5a45@300"`. Any other value -> STOP.
```

2.7c **Checkpoint shape + the 0.10.0 inputs that drive the voice counts** (pre-checks: the runner refuses `kubectl exec`):

```bash
kubectl exec -n ai deploy/phonon-tts -c en -- grep -c speaker_wavs /models/model/config.json   # expect 1 (2026-12-16)
kubectl exec -n ai deploy/phonon-tts -c en -- grep -c voice_name /models/model/config.json     # expect 0 (prints 0, exits 1)
kubectl exec -n ai deploy/phonon-tts -c de -- cat /models/model/config.json | python3 -c "import sys,json;print('LANGS',json.load(sys.stdin)['languages'])"
# expect `LANGS ['en', 'fr', 'de', 'pt', 'es']` (live 2026-12-20)
kubectl exec -n ai deploy/phonon-tts -c de -- cat /models/voices/voices.jsonl | python3 -c "import sys,json,collections;L=[json.loads(l) for l in sys.stdin if l.strip()];c=collections.Counter(v.get('language') for v in L);print('CAT n=%d %s dup=%d' % (len(L),','.join('%s:%d'%kv for kv in sorted(c.items())),len(L)-len({v['name'] for v in L})))"
# expect `CAT n=102 de:13,en:37,es:25,fr:15,pt:12 dup=0` (live 2026-12-20). Any other line -> the V7/V10/V11 expectations
# below are wrong: recompute them (catalog voices in the LANGS set + 1 checkpoint voice) before running, or STOP.
```

2.8 **Startup line baseline (V7 compares against it).**

```bash
for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | python3 -c "import re,sys;sys.stdout.write(re.sub(r'\x1b\[[0-9;]*m','',sys.stdin.read()))" | grep -i 'model loaded' | grep -o -i 'num_voices=[0-9]* default_voice=[^ ]*'; done
# 0.8.0 prints (live 2026-12-20): `num_voices=14 default_voice=default` and `num_voices=38 default_voice=default`.
```

2.9 **Home Assistant snapshot (V8 compares against it).**

```bash
SNAP="${TMPDIR:-/tmp}/phonon0100-ha-snap.json"
python3 runbooks/lib/ha-integration-gate.py snapshot --out "$SNAP"; echo "snap rc=$?"
# expect rc=0. rc 2 = HA unreadable -> STOP.
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); e=sorted(v["state"] for v in s["entries"].values() if v["domain"]=="wyoming" and v["title"]=="Phonon"); w=s["domains"].get("wyoming",{"e":[],"u":[]}); t=sorted(x for x in w["e"] if x.startswith("tts.phonon_") and x not in w["u"]); print("PHONON entries=%s tts=%s" % (",".join(e), ",".join(t)))' "$SNAP"
# expect EXACTLY `PHONON entries=loaded,loaded tts=tts.phonon_de,tts.phonon_en`. Anything else -> STOP.
```

## 3. Steps

1. Merge Renovate PR #742 (squash). The change is the two tag lines; do not hand-edit them:

   ```bash
   gh pr merge 742 --squash --subject "feat(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 → 0.10.0 )"
   git pull --ff-only origin main
   git log -1 --format=%s
   grep -c "0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
   # expect the PR subject and a count of 2 (today's main prints 0)
   MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); MERGE_SHA=$(git rev-parse HEAD)
   ```

   Fallback only if #742 cannot merge (conflict): edit the two `tag:` lines in
   `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml` to the frontmatter `target` string with the Edit tool (no sed),
   `git commit --only kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml -F <msgfile>`, confirm `git show --stat HEAD` lists
   only that file and `git log -1 --format=%s` is yours (shared worktree), push in its own call, then close #742.

   1b. The 0.8.5 PR is obsolete. Never merge it:
   ```bash
   gh pr view 674 --json state --jq .state
   # OPEN -> gh pr close 674 --comment "Superseded: 0.10.0 landed via #742 (plan phonon-tts-0.10.0)."
   # CLOSED -> nothing to do.
   ```

2. Let the Flux webhook reconcile (no manual `flux reconcile`). Wait for the NEW generation first (`rollout status` right after
   the push green-lights the OLD generation):

   ```bash
   for i in $(seq 1 60); do kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[0].image}' | grep -q '0.10.0@sha256:9e766cfa' && break; sleep 10; done
   kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'; echo
   # expect ...:0.10.0@sha256:9e766cfa8a77... . Still 0.8.0 after 10 min = Flux did not apply: report, NOT a V1 FAIL, no revert.
   kubectl rollout status deploy/phonon-tts -n ai --timeout=10m
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].imageID}{" "}{.status.containerStatuses[*].ready}{"\n"}{end}'
   # expect ONE pod line, both imageIDs ending @sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690,
   # "true true". A 0656fcbd imageID = old generation still serving; two lines = Recreate not finished.
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}'
   # T0 for section 4
   ```

   Rollout timeout with the pod `ContainerCreating` and a volume-attach / `Multi-Attach` event
   (`kubectl get events -n ai --field-selector involvedObject.kind=Pod | tail`) = storage, not the image. Do NOT revert (the
   revert needs the same attach). Follow docs/sops/phonon-tts.md section 4 and docs/sops/longhorn-rwo-multi-attach.md, and
   report it. Never delete `phonon-tts-model`.

3. Run section 4 (V8 right after V1, then V2-V7, V10-V13, V9 last at T0+15 min). Do not do step 5 until all pass.

4. Home Assistant: no UI action, no restart. V8 checks the link and may reload ONE failed entry via the API. HA picks up the
   new voice/language lists by itself within 30 s (Wyoming coordinator). V12 proves that happened.

5. After PASS: no consumer, secret or OpenClaw change. Findings:
   - `F-f915f6cc` / `F-c20da7c9` (version drift) close on their own once the pin is the newest tag; if not after the next sweep,
     `runbooks/policy-cli.py finding close <id> --commit $MERGE_SHA`.
   - `F-2407abb7`: the next sweep's security check scans the live 0.10.0 image. Resolved -> nothing to do. Residue on the newest
     tag -> AR-029 already-newest class by code; do NOT rebuild, do NOT pin a base layer. Record on the finding with
     `finding detail F-2407abb7 --plan phonon-tts-0.10.0 --detail-file <f>`.
   - Out of scope: `F-f84d11b0` (AR-029 acceptance on 0.8.0), `F-47a5e81c` (canary python base), `F-6f697bb7` (doc exposure
     drift), `F-46c4f87d` (app-template chart).
   - Docs follow-up for the doc owner (not in this window): docs/sops/phonon-tts.md describes "one server per language". Since
     0.10.0 each server serves all five catalog languages, so the two-container split is kept only for the per-port default
     voice and the HA entity split. Record it as a doc finding, do not edit here.
   Then set `status: executed` (or retire the file) per plans/README.md, and retire the superseded phonon-tts-0.9.0 in the same
   commit.

## 4. Verification

T0 = Ready transition of the new pod. Prometheus via
`kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3` ...
`kill $PF 2>/dev/null` (re-establish after any Recreate).

- **V1 floor (image actually live; can fail on a Helm rollback):**
  `kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'` must print
  `ghcr.io/gradium-ai/ptts-openai-server:0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690` twice
  AND the HR Ready condition = `True`. The HR reads Ready again after `remediation: rollback` puts 0.8.0 back, so the image string
  is the gate (today it prints the 0.8.0 string: the gate fails until the new generation is live). A container that cannot load
  crash-loops (a refused voice under `PTTS_OPENAI_VOICES` -> `Aliases::new()` bails; `PTTS_VOICE` naming a voice the server lacks
  -> "stops it at startup"; OOM on the larger voice set). Helm then rolls back and the failure surfaces here. Revert (section 5) at
  the FIRST V1 FAIL. V1 is judged only after the step 2 spec loop has matched 0.10.0 once.
- **V2 config preserved:** re-run premises `phonon-thread-cap-live` -> `6 6 6 6`, `phonon-voices-pinned-by-name` ->
  `Anton Juniper`, `phonon-env-no-legacy-or-asr` -> match, `phonon-voice-catalog-is-local` -> both paths; and 2.7c -> `1` / `0`.
- **V2b speech-to-text stays off:** `phrun python3 - < "$A"` must print EXACTLY `ASR port=8000 status=501` and
  `ASR port=8001 status=501` (no ASR model -> `not_served`). 0.8.0 prints 404, so a still-old pod fails; 200/400 = an ASR model
  is loaded = FAIL.
- **V3 smoke suite + perf (the 0.9.0 perf rewrite):** re-run the 2.7 smoke loop on the new pod: every line PASS,
  `RESULT: ALL PASS`. The SOP gates: TTFA p95 < 0.5 s, RTF p95 < 0.4, 1200-char chunk < 20 s, no 5xx, `voices <lang> lists
  Anton/Juniper`, `bad voice -> clean 4xx`, `wyoming <lang> describe` and `synthesize` with TTFA < 1 s. `functional`
  includes `/health` == `{"status":"ok"}` on both ports, the contract `openclaw-probe` and the kubelet probes rely on. Then
  check perf row by row: re-run with `| tee "${TMPDIR:-/tmp}/phonon0100-perf-new.txt"`, then:
```bash
python3 -c 'import re,sys
rows=lambda f: {(a,b):float(c) for a,b,c in re.findall(r"^(de|en) (short|mid|long) .*RTF p50=([0-9.]+)", open(f).read(), re.M)}
b,n=rows(sys.argv[1]),rows(sys.argv[2]); bad=0
for k in sorted(b):
    v=n.get(k); ok=v is not None and v<=1.5*b[k]; bad+=not ok
    print("RTF-ROW %s %s base=%.3f new=%s %s" % (k[0],k[1],b[k],v,"ok" if ok else "FAIL"))
print("RTF-GATE %s rows=%d/%d" % ("PASS" if len(b)==6 and not bad else "FAIL",len(n),len(b)))' "${TMPDIR:-/tmp}/phonon0100-perf-base.txt" "${TMPDIR:-/tmp}/phonon0100-perf-new.txt"
# PASS = last line `RTF-GATE PASS rows=6/6`. Dry-tested 2026-12-16 (phonon-tts-0.9.0): identical files -> PASS 6/6; one row
# 0.110 -> 0.180 -> FAIL; a missing new row -> FAIL 5/6; an empty baseline -> `RTF-GATE FAIL rows=6/0`.
```
  Wait for `2/2 Ready` before the run (a run overlapping the Recreate fails with status 0). Concurrency ramp only if
  `voice_busy` prints `VOICE-BUSY 0 of N` (N >= 1) right before:
  `phrun python3 - concurrency --seconds 40 --ramps 1,3,5 < runbooks/tests/phonon-tts-smoke.py` -> no 5xx, 429s only above 4
  parallel per language.
- **V4 canary freshness and success** (read at T0 + 10 min): `phonon_canary_success{job="phonon-tts-canary"}` = `1` for
  `lang="de"` and `lang="en"` AND `phonon_canary_last_run_timestamp_seconds{job="phonon-tts-canary"} > <T0 epoch>` for both.
  The Pushgateway keeps the last push, so without the timestamp clause a stale success reads green. Instrument control first:
  `count(phonon_canary_success{job="phonon-tts-canary"})` must be `2`, and no result = blind = FAIL.
  CONTROL: metric phonon_canary_success - must read 1 for lang de and en, series pushed after T0.
  CONTROL: metric phonon_canary_last_run_timestamp_seconds - must exceed T0 for both langs (staleness guard).
  CONTROL: metric phonon_canary_rtf - below 0.4 for both langs (live band 0.11-0.25; PhononTTSSlow fires > 0.5).
  CONTROL: metric phonon_canary_ttfa_seconds - below 0.5 for both langs.
  CONTROL: metric kube_pod_container_status_restarts_total - the new pod's de and en containers show 0 restarts at T0 + 15 min.
  CONTROL: alertname PhononTTSPodNotReady - not firing.
  CONTROL: alertname PhononTTSPodCrashLooping - not firing.
  CONTROL: alertname PhononTTSCanaryFailing - not firing and not pending.
  CONTROL: alertname PhononTTSCanaryAbsent - not firing (instrument present).
  CONTROL: alertname PhononTTSSlow - not firing.
- **V5 CONTENTS ASSERTION: the 0.8.1 default voice took effect, explicit voices unchanged** - re-run B1-B4, B6, B9:
  - B2 (en voice-less) `OK` x3 with f0 >= 150 on ALL three lines (0.8.0: 112.7 / 121.9, so this FAILS on the old image).
  - B1 (en `Juniper`) `OK` x3, f0 150-190 AND within 15 Hz of the 2.7 B1 median. `status=400` = Juniper refused -> FAIL.
  - B3 (de `Anton`) `OK` x2, f0 within 15 Hz of the 2.7 B3 median; `status=400` -> FAIL.
  - B4 (de voice-less) `OK` (a 4xx would break HA `tts.speak`, which sends no voice).
  - B9 (de `Jette`, OpenClaw's voice) `OK` x2, f0 within 20 Hz of the 2.7 B9 median (0.8.0: 214.3 / 200.0). `status=400` =
    OpenClaw `say` broken -> FAIL.
  - B6 still `BAD voice=NoSuchVoice status=400`.
  - B1 itself outside 150-190 = the probe is not discriminating this run -> INCONCLUSIVE: listen to one B1/B2/B3 WAV and record
    the verdict (this plan runs attended; with no listener, INCONCLUSIVE = FAIL).
- **V6 CONTENTS ASSERTION: no truncated or run-on audio (0.9.0 rolling KV cache / BOS prefill), German digits not regressed** -
  B7 re-run x2: both `OK`, both durations within `0.8 x B7_BASE` .. `1.25 x B7_BASE` (0.8.0 spread 2.2 %). Plus B5 `OK` x3, every
  dur >= 4.5 s.
- **V7 CONTENTS ASSERTION: every catalog voice in every checkpoint language loaded, configured default taken** - re-run 2.8:
  EXACTLY `num_voices=103 default_voice=Anton` (de) and `num_voices=103 default_voice=Juniper` (en). 0.8.0 prints 14/38 and
  `default_voice=default`, so this FAILS on the old image. 103 = the 2.7c `CAT n=102` + 1 checkpoint voice, derived from
  `catalog_languages()` covering all five `LANGS`. If 2.7c printed different inputs, use the recomputed number. A refused or
  unfetchable voice lowers the count, and so does a 0.9.0-style single-language filter (it would print 14/38 again). Empty
  output = the container never finished loading. All FAIL. Then the absence check:
  ```bash
  for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | grep -i -c -e 'made for another model' -e 'failed to load additional voice' -e 'some voices failed to load' -e 'openai-voices' -e 'skipping voice embedding' -e 'deprecated' -e 'failed to fetch catalog voice'; done
  # expect 0 and 0 (needles dry-tested 2026-12-12/16 in phonon-tts-0.9.0; `failed to fetch catalog voice` is still the
  # catalog_voices() WARN text at v0.10.0, tts_model.rs). > 0 = FAIL.
  ```
- **V8 Home Assistant's Wyoming link** - immediately after V1:
  ```bash
  OUT="${TMPDIR:-/tmp}/phonon0100-ha-compare.out"
  python3 runbooks/lib/ha-integration-gate.py compare --snapshot "$SNAP" --settle 120 --json > "$OUT"; echo "rc=$?"
  python3 -c 'import json,sys; r=json.loads(open(sys.argv[1]).readline())["regressions"]; p=[x for x in r if x[1]=="wyoming" and (x[2]=="Phonon" or x[2].startswith("tts.phonon_"))]; print("PHONON_ROWS=%d OTHER_ROWS=%d" % (len(p), len(r)-len(p)))' "$OUT"
  tail -n +2 "$OUT"
  ```
  `rc=0` -> PASS. `rc=1` with `PHONON_ROWS>=1` -> FAIL. `rc=1` with `PHONON_ROWS=0` -> PASS for this plan, report the rows.
  `rc=2` (HA unreadable) -> notify, never PASS, no rollback on an unknown. (Proven both ways 2026-12-12.)
- **V10 CONTENTS ASSERTION: Wyoming lists every voice in its own language, the pinned voices in theirs** -
  `phrun python3 - < "$W"` must print EXACTLY:
  `WYLANG port=10401 voices=103 langs=de:14,en:37,es:25,fr:15,pt:12 Anton=['de']` and
  `WYLANG port=10402 voices=103 langs=de:13,en:38,es:25,fr:15,pt:12 Juniper=['en']`
  (catalog counts from 2.7c; the checkpoint voice is listed in `--lang`, hence de:14 on 10401 / en:38 on 10402). The old image
  prints `voices=14 langs=de:14` / `voices=38 langs=en:38` (live 2026-12-20), so the gate FAILS on 0.8.0. `Anton=['en']` or any
  other language for a pinned voice = HA pipelines `de/Anton` would no longer resolve -> FAIL. `MISSING` or `BAD` -> FAIL.
- **V11 CONTENTS ASSERTION: HTTP voice list, models, health** - `phrun python3 - < "$V"` must print two lines matching
  `VOICES port=8000 n=103 anton=True juniper=True aliases={...all 13 -> "Anton"} model_langs=de,en,es,fr,pt health=ok` and
  `VOICES port=8001 n=103 anton=True juniper=True aliases={...all 13 -> "Juniper"} model_langs=de,en,es,fr,pt health=ok`.
  On 0.8.0: `n=14 ... juniper=False` / `n=38 anton=False` (live 2026-12-20), so it FAILS on the old image. Aliases pointing at any
  other voice = Open WebUI's `alloy` changes voice -> FAIL.
- **V12 CONTENTS ASSERTION: the new request field works and HA picked up the new info** -
  `phrun python3 - < "$L"` must print `LANG language=xx voice=Anton status=400 param=language ...`,
  `LANG language=de voice=Anton status=200 ...` and `LANG language=fr voice=Coralie status=200 ...`. On 0.8.0 the first prints
  `status=200 param=-` (field ignored) and the third `status=400 param=voice` (live 2026-12-20), so this FAILS on the old image.
  Then, at least 60 s after T0 (HA's coordinator interval is 30 s), `python3 "$H"` must print three `HATTS OK` lines, incl.
  `HATTS OK  tts.phonon_en lang=fr voice=Coralie`. On 0.8.0 that line is `HATTS BAD ... HTTP 500`, which proves HA validates
  against the live voice list. A `BAD` on the `de/Anton` or `en/Juniper` line = HA TTS broken for the pipelines -> FAIL. Only
  the `fr` line `BAD` after 3 min = HA did not refresh its Wyoming info -> report and reload the two Phonon entries via V8's
  path (never restart HA), re-run once; still BAD -> FAIL.
- **V13 memory headroom for the 103-voice set** (at T0 + 10 min):
  `kubectl top pod -n ai -l app.kubernetes.io/name=phonon-tts --containers` -> de and en each < 1200Mi (limit 1536Mi;
  0.8.0: 408/458Mi; estimate ~600Mi). And
  `kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{.items[0].status.containerStatuses[*].lastState}'`
  prints `{} {}`: any `OOMKilled` there -> FAIL. Report the two values in the execution record (they are the new baseline).
  CONTROL: metric container_memory_working_set_bytes - de and en containers of the new pod each below 1200Mi at T0 + 10 min.
- **V9 SLO gate: `phonon-tts-availability` (99 % / 7 d)** - read at T0 + 15 min:
  ```bash
  for q in 'min_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[10m])' 'slo:error_budget_burn_rate:30m{slo="phonon-tts-availability"}' 'avg_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[7d])'; do
    curl -s --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"; done
  # PASS = line 1 == 1, line 3 >= 0.99. Line 2 is report-only (the Recreate gap can burn 30m). EMPTY on any line = blind = FAIL.
  ```
  CONTROL: metric slo:sli_ratio - min over the 10 min after T0+5 must be 1 for slo phonon-tts-availability.
  CONTROL: metric slo:error_budget_burn_rate:30m - recorded for the report (the Recreate gap may burn it).
  CONTROL: alertname SloSliAbsent - not firing (the SLO gate is not blind).
  CONTROL: alertname SloErrorBudgetBurnRateFast - not firing for slo phonon-tts-availability at T0 + 15 min.

PASS = V1-V13 green (V5 INCONCLUSIVE only with a recorded ear check; V8 `rc=2` never PASS). Any FAIL -> section 5.

## 5. Rollback

Stateless service, read-only model volume, no migration, nothing forward-only: a GitOps revert is complete. Target: 0.8.0.
HA needs no action: its coordinator re-reads `info` within 30 s, and the default languages stay `de` / `en`, which remain
offered.

1. `git revert $MERGE_SHA --no-edit` (or find it with `git log --oneline -3 -- kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`);
   `git show --stat HEAD` lists only the helmrelease; `git log -1 --format=%s` is the revert; push in its own call.
   `REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)`.
2. Flux re-applies the 0.8.0 pin; Recreate (~1-3 min). Confirm: both container images contain
   `0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629`, pod imageIDs `0656fcbd`, `2/2`; 2.7 smoke loop
   ALL PASS. Then these must read as their 0.8.0 values: B2 back at the checkpoint voice (~110-122 Hz); 2.8 back to
   `num_voices=14/38 default_voice=default`; B8 back to 404; B11 `WYLANG ... voices=14 langs=de:14` / `voices=38 langs=en:38`;
   B14 `tts.phonon_en lang=fr` back to `HATTS BAD` (after >= 60 s) with de/Anton and en/Juniper `HATTS OK`; and
   `phonon_canary_success` 1 for de and en with timestamps newer than `REVERTED_AT`. Finally V8 compare against the SAME 2.9
   snapshot: `rc=0`, or `rc=1` with `PHONON_ROWS=0`. `PHONON_ROWS>=1` after the revert = escalate (HA side), no second rollback,
   never restart HA.
3. Renovate keeps/re-opens the PR. Do not re-open #674 or revive phonon-tts-0.9.0 / 0.8.2 by hand. Record which gate failed on
   `F-f915f6cc` (`finding detail`) and let the next planner decide. A 0.9.0-only plan would need a manual pin, because Renovate
   proposes the newest tag. Add a time-boxed deny rule in `runbooks/auto-update-policy.yaml` only if the operator wants 0.10.x
   held (git-tracked, reviewed). Leave F-2407abb7 open with a note.
4. A crash-loop on a missing checkpoint under `/models/model` is the volume, not the image: docs/sops/phonon-tts.md section 4.
   Never delete `phonon-tts-model`.
5. Consumer-side emergency fallback only if TTS must be back before the revert lands: docs/sops/phonon-tts.md "Fallback to the Mac
   mini" (per-consumer repoint).

## 6. Interference notes

- **Supersedes phonon-tts-0.9.0 (recommended; the coordinator applies it, this plan does not edit that file).** Renovate moved
  #742 to 0.10.0 on or after 2026-12-18. The 0.9.0 plan's step 1 would now merge 0.10.0 under 0.9.0's gates, and its pre-check
  2.1 (title + digest grep) correctly STOPS it, so it cannot run in `nightly:2026-12-24` as written. Never run both: 2.0 checks
  that plan is `superseded`, and premise `phonon-live-image-is-0-8-0` fails if it ran anyway. These plans name `phonon-tts-0.9.0`
  in their `conflicts_with` and should name this plan instead: `app-template-5.4.0`, `open-webui-0.14.0`, `longhorn-1.13.0`,
  `longhorn-priority-class-critical`, `talos-linux-1.14.6`, `etcd-timeouts-5000-500`, `talos-power-tuning-ab`.
  `helm-drift-detection` and `flux-oci-chart-sources` do not name it today, so the declaration here is one-sided; add the
  reciprocal entry there.
- **Execution class: HUMAN-GATED, not AUTO-NIGHT.** `capability_change: true` (frontmatter) means this cannot inherit 0.9.0's
  SD-11 nightly slot. It needs an attended window with an operator GO. If the operator rules the multilingual voice list is NOT a
  capability change (ClusterIP-only, upstream default behaviour, no consumer change), they can flip the field after review. The
  plan would then derive AUTO-NIGHT/medium, like 0.9.0. That is the operator's call, not the planner's.
- **Everything that speaks loses TTS for ~1-3 min**: OpenClaw `say`/`tts-local` + morning-briefing voice notes, Open WebUI
  read-aloud, HA Wyoming TTS (16 pipelines). `openclaw-probe` (`/health`) feeds `OpenClawVoiceProviderDown`. Avoid the
  briefing hour (2.6).
- **Audible/visible changes for the household:** HA announcements (voice-less `tts.speak`) switch from the checkpoint voice to
  Anton/Juniper (0.8.1). The HA voice pickers for Phonon now offer 5 languages / 103 voices, and Open WebUI's voice list grows
  the same way. Mention both in the window report.
- **Latent HA default-language flip (for the HA owner / next HA restart plan):** after the next HA restart, `tts.phonon_en`
  initialises with `default_language = "de"` (`sorted(['de','en','es','fr','pt'])[0]`, HA 2026.12.2 `wyoming/tts.py`
  `_rebuild_voices`). Pipelines are unaffected (they pin `tts_language`). A bare `tts.speak` on `tts.phonon_en` with no
  `language` is labelled/cached `de`, but its audio is still Juniper/en. Not a gate of this plan, because no HA restart happens
  here. Flag it to ha-agent: an explicit `language:` in such automations removes it.
- **Wyoming/Whisper in `home-automation` are not touched.** The phonon pod has no CPU limit by design; V3's ramp and the probes
  run only when `voice_busy` reads 0 and are short.
- **Shared surfaces (ordering, not conflicts):** `monitoring`: V4/V9/V13 read Prometheus/Pushgateway, so a same-window
  kube-prometheus-stack roll (`kube-prometheus-stack-94.7.1`, vetted `sat-attended:2026-12-26`) blinds them. Run this plan after
  that one's verification, or on another day. `home-assistant-smarthome` / `ha-voice-pipeline`: V8/V12 read HA, and
  `voice-support-0.4.0` (same `ha-voice-pipeline` surface) or any HA restart in the same window confounds them. Run them serially
  with their own gates.
- **Conflicts declared** (frontmatter): `phonon-tts-0.9.0` (same object, same PR); `app-template-5.4.0` (same HelmRelease
  file); `open-webui-0.14.0` (Read Aloud gate); storage/node/etcd plans that move the RWO model volume or the node;
  `talos-power-tuning-ab` (perf gates); `helm-drift-detection` (P1 regenerates this HR and its rev-gate would read this Helm
  upgrade as UNEXPLAINED); `flux-oci-chart-sources` (flux-source swap under this bump and its revert).
- **V8 reloads, never restarts** HA. No `restarts: [home-assistant]`, no `ha-voice-link` gate: nothing here restarts the HA pod
  or core.
- **Not touched:** HTTPRoute/Gateway/Authentik/Homepage, secrets, Longhorn Volume/PV/PVC, consumer config, docs. Thread cap,
  voice names and the model volume are unchanged by design; any of them in the diff -> reject.
- **Findings:** `F-f915f6cc`, `F-c20da7c9` (version drift) and `F-2407abb7` (security) are owned here (carried from
  phonon-tts-0.9.0). `F-f84d11b0`, `F-47a5e81c`, `F-6f697bb7`, `F-46c4f87d` are out of scope.
