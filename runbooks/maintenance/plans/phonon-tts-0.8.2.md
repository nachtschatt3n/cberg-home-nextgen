---
plan_id: phonon-tts-0.8.2
component: phonon-tts
pr: 674                               # Renovate "update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 -> 0.8.5 )", OPEN, MERGEABLE,
                                      # 3/3 checks SUCCESS, head aa2de8cd, updated 2026-12-11T23:55Z (re-read 2026-12-12). Was
                                      # 0.8.0 -> 0.8.1 (phonon-tts-0.8.1), then -> 0.8.2 (this plan as first written, 2026-12-09).
kind: image
current: "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
target: "0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5"
update_type: patch
risk: low                             # stateless server, read-only model mount, 1 replica, git-revert rollback, no schema/data/model
                                      # migration. Cost of failure = TTS (OpenClaw voice, Open WebUI read-aloud, HA Wyoming TTS) down
                                      # for minutes. Not "trivial": one audible behaviour change (0.8.1 default voice) and one new
                                      # refusal path (0.8.5 voice/model check), both gated in section 4.
est_duration_min: 28                  # merge + Recreate (startup probe budget 36 x 5 s) ~5 min, smoke + probe suite ~8 min,
                                      # canary wait T0+10 min, alert read ~2 min, HA snapshot + V8 compare (settle 120 s) ~3 min
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/phonon-tts          # values.controllers.phonon-tts.containers.{de,en}.image.tag (two lines, both containers)
    - deployment/phonon-tts           # strategy Recreate: the one pod is replaced; de (:8000/:10401) + en (:8001/:10402) restart together
    - service/phonon-tts              # unchanged; no endpoints during the Recreate gap
    - pvc/phonon-tts-model            # read only (mounted ro at /models); NOT modified
    - cronjob/phonon-tts-canary       # read only; its Pushgateway series are the section 4 instrument
    - deployment/openclaw             # read only: exec target for the stdin smoke/probe scripts (writes nothing in the pod)
    - prometheusrule/phonon-tts-alerts  # read only (ns monitoring)
    - pod/phonon-probe-*              # ONLY if openclaw is not Ready: the 2.6 fallback probe pod (ns ai, --rm, self-deleting)
    - ha-config-entries               # via the HA API, not kubectl: 2.9 snapshot + V8 compare read every entry/entity; V8 may
                                      # reload (never restart) a config entry that fell from `loaded`, once
  shared: [monitoring, home-assistant-smarthome]  # monitoring: section 4 reads Prometheus + Pushgateway. home-assistant-smarthome:
                                      # HA Wyoming TTS rides on this pod, and V8 reads/reloads HA config entries. No HTTPRoute/
                                      # Gateway, no Authentik, no Longhorn Volume/PV change, no DNS/CNI. The pod has no CPU limit by
                                      # design: shares node CPU with the home-automation wyoming/Whisper pods (section 6).
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): cilium-1.20.5, home-assistant-2026.11.3
  - kube-prometheus-stack-94.7.1      # section 4 reads Prometheus/Pushgateway (authoring rule 4); the live kps draft (94.5.0 is
                                      # superseded). 94.7.1 already names phonon-tts-0.8.2 (reciprocal).
  - open-webui-0.14.0                 # its Read Aloud runs on this backend and its operator check reads TTS; it names
                                      # phonon-tts-0.8.2 (reciprocal). Same window = an Open WebUI TTS failure is un-attributable.
  - longhorn-1.13.0                   # model volume phonon-tts-model is an RWO Longhorn volume; an engine roll detaches it mid-Recreate
  - talos-linux-1.14.6                # node reboot reschedules the pod and invalidates T0
  - flux-oci-chart-sources            # sun-attended:2026-12-20: re-sources app-template HelmReleases incl. ns ai; a same-window
                                      # chart-source swap + image bump on one HR makes a failed upgrade un-attributable
  - helm-drift-detection              # sat-attended:2026-12-19: its section 4.1 revision-identity diff is confounded by any HR upgrade
                                      # in the same window (it must run as the last/only plan of its window anyway)
                                      # makes every row un-attributable (and its own integration gate would see the phonon bounce).
                                      # Not yet reciprocal: that plan should add phonon-tts-0.8.2.
exclusive: false
security_ref: F-2407abb7
capability_change: false              # bug-fix + text-normalisation patches. No API removed ("No API was removed", every note
                                      # 0.8.1-0.8.5), no new port/route/permission/exposure (the 0.8.5 -vulkan variant is a separate
                                      # tag we do not pin). ONE audible shift, declared in section 1: a request naming NO voice now
                                      # gets the configured PTTS_VOICE (Anton/Juniper) instead of the checkpoint's voice.
rollback_class: git-revert
finding_refs: [F-2407abb7, F-c20da7c9]  # F-2407abb7 = security driver (re-evaluated against 0.8.5 at the next scan, section 1);
                                        # F-c20da7c9 = the version-drift finding for this image (closes once the pin is 0.8.5)
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
replanned: "2026-12-12"               # in place: Renovate retargeted PR #674 from 0.8.2 to 0.8.5 (2026-12-11). plan_id kept so the
                                      # references in kube-prometheus-stack-94.7.1, open-webui-0.14.0 and phonon-tts-0.8.1 resolve.
window: "nightly:2026-12-18"   # 2026-12-14 final scheduler: nightly, AUTO-NIGHT low-risk pre-approved; spread one plan per night (window-scheduler dry-run would have packed 3 into 12-15)
premises:
  - id: phonon-live-image-is-0-8-0
    why: >-
      The plan bumps FROM 0.8.0. If the live pod already runs 0.8.5 (someone merged #674) the work is applied and the
      baseline in section 2 is meaningless; any other image string fails.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'
    expect_exact: "ghcr.io/gradium-ai/ptts-openai-server:0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629 ghcr.io/gradium-ai/ptts-openai-server:0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
  - id: phonon-repo-pin-is-0-8-0-twice
    why: >-
      PR #674 edits exactly two lines (de + en container). A count other than 2 means the repo moved (PR merged, or a
      hand edit) and the PR no longer applies as planned.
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
  - id: phonon-thread-cap-live
    why: >-
      RAYON_NUM_THREADS=6 and OMP_NUM_THREADS=6 on BOTH containers are load-bearing (RTF 0.75 instead of 0.21 without them,
      docs/sops/phonon-tts.md). Four values expected; a dropped or changed cap prints a different string.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="RAYON_NUM_THREADS")].value}{" "}{.spec.template.spec.containers[*].env[?(@.name=="OMP_NUM_THREADS")].value}'
    expect_exact: "6 6 6 6"
  - id: phonon-strategy-recreate
    why: >-
      Single replica on an RWO Longhorn volume must not RollingUpdate (Multi-Attach lottery, docs/sops/longhorn-rwo-multi-attach.md).
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: phonon-model-pvc-bound
    why: >-
      The model lives only on the static volume (no HF token in the cluster). An unbound PVC means the new pod crash-loops on
      a missing checkpoint at /models/model.
    run: kubectl get pvc phonon-tts-model -n ai -o jsonpath='{.status.phase}'
    expect_exact: "Bound"
  - id: phonon-voices-pinned-by-name
    why: >-
      House rule: voices are selected by catalog NAME, never a design prompt. The plan must not change PTTS_VOICE; the section 4
      default-voice gate assumes Anton (de) and Juniper (en). Any other pair prints a different string.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE")].value}'
    expect_exact: "Anton Juniper"
  - id: phonon-canary-cronjob-not-suspended
    why: >-
      The canary is the section 4 instrument. A suspended CronJob pushes nothing new and V4's freshness clause would fail for
      the wrong reason (or be skipped). Prints true when suspended.
    run: kubectl get cronjob phonon-tts-canary -n ai -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
  - id: phonon-voice-catalog-is-local
    why: >-
      The 0.8.4/0.8.5 reasoning (section 1) relies on Anton/Juniper coming from the LOCAL catalog file on the model volume,
      not from the upstream catalog repo (0.8.4 re-pins it). A changed or dropped PTTS_VOICE_CATALOG prints a different string.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE_CATALOG")].value}'
    expect_exact: "/models/voices/voices.jsonl /models/voices/voices.jsonl"
  - id: phonon-openai-voices-alias
    why: >-
      Section 1 states the 0.8.5 failure mode from this setting: with PTTS_OPENAI_VOICES naming Anton/Juniper, a refused voice
      makes Aliases::new() bail and the container exits (caught by V1) instead of silently starting in the checkpoint voice.
      A dropped or changed alias prints a different string and the failure-mode reasoning must be re-read.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_OPENAI_VOICES")].value}'
    expect_exact: "Anton Juniper"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/phonon-tts.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-09"
---

# phonon-tts 0.8.0 -> 0.8.5 (ghcr.io/gradium-ai/ptts-openai-server)

The plan_id and file name still say 0.8.2: this plan was re-planned IN PLACE on 2026-12-12 when Renovate retargeted PR #674 from
0.8.2 to 0.8.5 (2026-12-11), and the id is kept so the plans that name it (kube-prometheus-stack-94.7.1, open-webui-0.14.0,
phonon-tts-0.8.1's `superseded_by`) still resolve. It supersedes the never-reviewed draft `phonon-tts-0.8.1`, which stays
`status: superseded` with a pointer here; its `finding_refs` are carried across.

## 1. Summary & why held

**What changes.** `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`: the image tag of BOTH containers (`de`, `en`, lines 42 and
105) moves from `0.8.0@sha256:0656fcbd...` to `0.8.5@sha256:09502dd9...` (full digests in frontmatter). Read live on 2026-12-12:
the ghcr manifest of tag `0.8.5` (and of `latest`) resolves to `sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5`,
an OCI index with a `linux/amd64` entry; tags `0.8.6` and `0.9.0` return 404, so 0.8.5 is the newest. PR #674 (head `aa2de8cd`)
changes exactly those two lines (file fetched from the PR head and diffed against main: `42c42`, `105c105`, nothing else).
Nothing else in the HelmRelease changes: thread cap, voices, catalog path, model path, concurrency limit, probes and strategy stay as
they are. One pod, Recreate, ~1-3 min TTS gap. The pin stays on the plain tag: 0.8.5 also publishes `0.8.5-vulkan` / `latest-vulkan`
(a GPU image, different digest `28fb69f5...`), which must never be pinned here.

**Why held.** G3 could not verify the release notes: the image path `gradium-ai/ptts-openai-server` is not a GitHub repository
(`gh repo view` -> "Could not resolve to a Repository"). The notes live on the source repo `gradium-ai/xn-ptts`, releases `v0.8.1`
(2026-12-04), `v0.8.2` (2026-12-08), `v0.8.3` and `v0.8.4` (2026-12-09) and `v0.8.5` (2026-12-11, marked Latest), which the Renovate
PR body links. So the hold is "no machine-verifiable notes source", NOT a stated break. Earned autonomy for this component is 0 green
runs in 90 days; derived class AUTO-NIGHT (maintenance-plan.py execution_classes, 2026-12-12), i.e. this plan may run in the
UNATTENDED 03:30 nightly once vetted. Every step and gate below is therefore written to run with nobody present: no step needs a
person, and every check that would need one (ear check, voice-session judgement) has a stated unattended outcome (2.5, V3, V5).
Hold looks like a false-positive on the notes question; the plan is still risk-honest about the one audible change and the one new
refusal path.

**Release notes read (upstream text, all five versions crossed):**
- 0.8.1, "Default voice for the OpenAI server: `--voice` (`PTTS_VOICE`) sets the voice of requests that name none, for the HTTP API
  and Wyoming. A German server no longer reads German in the checkpoint's English voice when Home Assistant's `tts.speak` sends no
  voice." -> **the one behaviour change that matters here.** We set `PTTS_VOICE=Anton` (de) and `PTTS_VOICE=Juniper` (en), so a
  voice-less request (HA Wyoming announcements that name no voice) switches from the checkpoint voice to Anton/Juniper. Measured
  live on 0.8.0 (2026-12-09, section 2.6 probe): a voice-less `en` request today comes back at median F0 110-114 Hz (the checkpoint
  voice) while explicit `Juniper` is 169 Hz; after the bump the voice-less request must sound like Juniper. Intended fix, flagged
  because a household member may notice a different voice on HA announcements.
- 0.8.1, WebSocket server `voice_id` + `ready` sample rate: we do not use the WebSocket server.
- 0.8.1, Japanese normalisation, QNN runner, Android Gradle layout: not applicable (de/en, CPU server image).
- 0.8.2, "Only text normalization changed: the rewrite rules read more numbers and abbreviations the way they are said." The items
  that can touch de/en: "Decimal ranges: '4,2-3,9' and '1-2.5', with a hyphen or an en dash, read as two decimals with the
  language's range word between them, instead of one run-together number", and area/volume units (km², m³). The rest is
  it/es/pt ordinals, fi/sv/no/pl/nl spaced millions, sv/no abbreviations, Korean, Norwegian years. Normalisation is the input
  side of synthesis, so the plan carries a regression floor on a German digits sentence (V6).
- 0.8.3, "a text ending in `)`, `;` or `:` now ends on a full stop, like any other text. Before, it reached the model ending on a
  comma, and the model sometimes kept talking after the text ... Nothing changes mid-sentence." Normalisation only (input side);
  V6's digits floor and the smoke suite cover it. If anything it removes run-on audio.
- 0.8.4, "the default catalog, `gradium/phonon-voices`, now has 52 voices in [nine more languages] ... Older releases pin the
  catalog's previous commit and do not see them." Not applicable here: `PTTS_VOICE_CATALOG=/models/voices/voices.jsonl` is a LOCAL
  file on the read-only model volume (premise `phonon-voice-catalog-is-local`), `HF_HUB_OFFLINE=1`, and this plan does not
  re-populate the volume, so the set of voices stays the 102 we have (13 de + 37 en served, plus the checkpoint voice).
- **0.8.5, the one risk to call out:** "Voices made for another model are now refused with an error, including catalog and Studio
  voices, which used to load silently (#445, #441)." Upstream PR #445 (merged as `a51e225c`) explains the mechanism: the loader now
  compares a voice file's safetensors metadata `sig`@`epoch` with the model config's `embeddings_ext`, "This applies to every
  frontend (CLI, Python, servers). All 154 catalog voices and all 17 published model configs use `ba7a5a45@300`, so nothing we ship
  is affected." Measured on OUR files 2026-12-12 (pre-check 2.7): the model's `config.json` has `embeddings_ext: ["ba7a5a45@300"]`
  and all 102 files under `/models/voices/voices/` carry `{"sig":"ba7a5a45","epoch":"300"}`, so Anton and Juniper match.
  **How a refusal would show (upstream `ptts-openai-server/src/{tts_model,compat}.rs` at v0.8.5, read 2026-12-12), two layers:**
  (a) generic upstream behaviour: a refused catalog voice is logged `WARN failed to load additional voice embedding` and dropped;
  `pick_default_voice()` sees `voices_missing` and starts in the CHECKPOINT voice (`WARN --voice: ... Some voices failed to load,
  so speaking in <voice> until a restart finds it`) instead of failing. (b) OUR config makes it fatal anyway: we also set
  `PTTS_OPENAI_VOICES=Anton`/`Juniper` (premise `phonon-openai-voices-alias`), and `Aliases::new()` resolves that name against the
  loaded voices with `?`, so a missing Anton/Juniper bails `--openai-voices Juniper: unknown voice 'Juniper'; this server has ...`
  and the container exits. Expected failure mode is therefore crash-loop -> startup probe (36 x 5 s) exhausted -> HR upgrade fails
  -> `remediation: rollback` puts 0.8.0 back -> V1's image assertion fails. Should someone drop `PTTS_OPENAI_VOICES` later, layer
  (a) applies and the pod goes Ready in the wrong voice; the content gates catch that: V3's `voices <lang> lists Anton/Juniper`,
  probes B1/B3 (explicit voice -> 400 = `BAD`), V5's B2 F0 floor (the checkpoint voice is ~110 Hz) and V7's startup line.
- 0.8.5 other items: visionOS, a Vulkan image variant (separate tag, not pinned), C API `ptts_add_voice`, faster Core ML / QNN /
  CUDA. None applies to the CPU server image we run.
- Every note 0.8.1-0.8.5: "No API was removed." The default model is unchanged (0.8.5 re-exports only the Core ML zip, which we do
  not use) -> no model re-population of `phonon-tts-model`.

**Security driver (F-2407abb7).** Detail stays on the finding record (`runbooks/policy-cli.py finding show F-2407abb7`); none of it
goes here. Upstream's notes do not claim a security fix; an earlier comparison of the 0.8.0 and 0.8.2 images is recorded on the
finding's detail, not in this file, and 0.8.5 is evaluated by the next security scan after the rollout (step 6), never from this
plan's prose. What this plan does for the finding: once the deployment runs the newest upstream tag (0.8.5 today),
`security-check.py` (`_newer_upstream_tag_exists()`) no longer rates any residue actionable and routes it to the already-newest
accepted class (AR-029). That is the household rule for third-party images: we bump, we never rebuild (CLAUDE.md). Step 6 says
how to close or re-classify the finding from the next scan, never from this plan's prose.

**Constraints honoured (CLAUDE.md, docs/sops/phonon-tts.md):** thread cap 6 untouched on both containers (premise + V2); the model
stays on the static Longhorn volume `phonon-tts-model`, mounted read-only and not edited; voices are selected by NAME (`Anton`,
`Juniper`), no design prompt (premise `phonon-voices-pinned-by-name`); no literal service URL is added to any doc; the
`home-automation` wyoming/Whisper workloads are not touched and nothing here lowers their performance (section 6).

## 2. Pre-checks

Run from the repo root (`export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"`). Each must print the stated result;
STOP on any miss. Then run `.venv/bin/python3 runbooks/plan-premises.py phonon-tts-0.8.2 --require-premises` (all PASS).

```bash
# 2.1 PR #674 still the planned two-line change to 0.8.5, CI green, mergeable
gh pr view 674 --json state,mergeable,title,statusCheckRollup,files --jq '{state,mergeable,title,checks:[.statusCheckRollup[]|.conclusion],files:[.files[]|"\(.path) +\(.additions) -\(.deletions)"]}'
# expect: state OPEN, mergeable MERGEABLE, title "fix(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 → 0.8.5 )",
# every check SUCCESS, files exactly ["kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml +2 -2"] (GraphQL; read 2026-12-12)
gh pr diff 674 | grep -c '^+ *tag: 0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5$'
# expect 2. Proven both ways on 2026-12-12 against the PR-head file diffed with main: this pattern counts 2, the old 0.8.2 pattern
# counts 0 on the same diff. If Renovate retargeted again (0.8.6+), STOP: this is a re-plan (needs_replan), not a find-and-replace.
# `gh pr diff` is a REST call; the shared token's REST quota was exhausted during the 2026-12-12 re-plan. GraphQL fallback
# (same evidence, fetches the PR-head file and diffs it against main; expect 2 and no other changed line):
OID=$(gh pr view 674 --json headRefOid --jq .headRefOid)
gh api graphql -f query="query{repository(owner:\"nachtschatt3n\",name:\"cberg-home-nextgen\"){object(expression:\"$OID:kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml\"){... on Blob{text}}}}" --jq .data.repository.object.text > "${TMPDIR:-/tmp}/pr674-hr.yaml"
diff -u kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml "${TMPDIR:-/tmp}/pr674-hr.yaml" | grep -c '^+ *tag: 0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5$'
# (jq's trailing newline shows as one extra blank `+` line at EOF in the diff; that is the fetch, not the PR)

# 2.2 Upstream notes for v0.8.5 (and 0.8.3/0.8.4) still say what section 1 quotes (source repo, not the image path)
gh release view v0.8.5 -R gradium-ai/xn-ptts --json body --jq .body | grep -i -c -e 'no API was removed' -e 'made for another model'
# expect 2 (both lines present). Notes edited to add a breaking item or to change the refusal wording -> STOP and re-plan.
for v in v0.8.3 v0.8.4; do gh release view $v -R gradium-ai/xn-ptts --json body --jq .body | grep -i -c 'no API was removed'; done
# expect 1 and 1. (v0.8.2's "only text normalization changed" is v0.8.2-only; it is not re-checked against the newer notes.)
# REST-quota fallback, same text via GraphQL: replace `gh release view $v ... --jq .body` with
#   gh api graphql -f query="query{repository(owner:\"gradium-ai\",name:\"xn-ptts\"){release(tagName:\"$v\"){description}}}" --jq .data.repository.release.description

# 2.3 Registry digest of tag 0.8.5 still equals the PR's pin (guards a re-pushed tag)
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:gradium-ai/ptts-openai-server:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.manifest.v1+json" https://ghcr.io/v2/gradium-ai/ptts-openai-server/manifests/0.8.5 | grep -i docker-content-digest
# expect: sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5 (measured 2026-12-12; `latest` resolved to the
# same digest, `0.8.5-vulkan` to a different one). The pin must stay on the plain tag, never on 0.8.5-vulkan or latest-vulkan.

# 2.4 Nothing else in flight
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A | awk 'NR==1 || $5 != "True"'
kubectl get pods -n ai -l app.kubernetes.io/name=phonon-tts
# expect: only the header lines from flux; phonon-tts pod 2/2 Running
```

2.5 **Timing guard (consumers).** Do not start inside the OpenClaw morning-briefing hour or while a `say` is in flight
(standing feedback: never roll a voice dependency under a running briefing). The 03:30 nightly / attended weekend slots are fine.
Whether an HA voice session is in use is a MACHINE check, not a question (no person is present in the nightly). It reads every
`assist_satellite` entity through the HA API with the same credentials `ha-integration-gate.py` uses (env `HASS_URL`/`HASS_TOKEN`,
else the hactl `.env`; the token is never printed):

```bash
voice_busy() { python3 - <<'EOF'
import importlib.util
s = importlib.util.spec_from_file_location("g", "runbooks/lib/ha-integration-gate.py"); g = importlib.util.module_from_spec(s); s.loader.exec_module(g)
ha = g.HA(*g.load_credentials())
print("VOICE-BUSY", ha.template("{{ states.assist_satellite | selectattr('state','in',['listening','processing','responding']) | list | count }} of {{ states.assist_satellite | list | count }}"))
EOF
}
voice_busy
# expect `VOICE-BUSY 0 of N` with N >= 1 (live 2026-12-12 17:30: `VOICE-BUSY 0 of 5`). The selector reads live states: the same
# template with ['idle'] printed `4 of 5` at that moment (one satellite unavailable), so a satellite in listening/processing/
# responding counts. `0 of 0` (no satellites read) or a Python traceback (HA unreachable / no credentials) = UNKNOWN, treat as busy.
```

Busy or unknown -> wait 2 min and re-read, at most 5 times; still busy -> skip the V3 concurrency ramp (record
`V3 concurrency: skipped (voice session busy)`); the rest of the plan does not depend on it.

2.6 **Baseline capture (the section 4 gates compare against it).** Smoke suite + the voice/normalisation probe against the CURRENT
0.8.0 pod. Exec target is `deploy/openclaw -c app` (ships Python 3.11, already the SOP's exec target in docs/sops/phonon-tts.md
section 5); both scripts are fed on stdin, so nothing is written into the OpenClaw pod and nothing in it is changed.

**Exec-target pre-check and fallback.** An OpenClaw outage must not read as a phonon FAIL (and trigger a needless rollback):

```bash
kubectl get deploy openclaw -n ai -o jsonpath='{.status.readyReplicas}'
# expect `1` (live 2026-12-12). Empty or 0 = OpenClaw not Ready: `phrun` below then uses the fallback pod automatically.
phrun() {   # every smoke/probe call in 2.6, V3, V5, V6 and section 5 goes through this
  if [ "$(kubectl get deploy openclaw -n ai -o jsonpath='{.status.readyReplicas}')" = "1" ]; then
    kubectl exec -i -n ai deploy/openclaw -c app -- "$@"
  else
    echo "phrun: openclaw not Ready -> fallback pod" >&2
    kubectl run "phonon-probe-$RANDOM$RANDOM" -n ai --rm -i --restart=Never --quiet \
      --image=python:3.15.3-slim@sha256:3d798c82cc312c95993cb79b1b22b02c838fc5fa6f43beb5cffe75d067cadc4e --command -- "$@"
  fi
}
```

The fallback image is the one `cronjob/phonon-tts-canary` runs (read live 2026-12-12); `kubectl run ... --dry-run=server` with it
was ADMITTED by ns `ai` (PSA `baseline`; the only NetworkPolicy in `ai` selects `camofox-browser`, so egress to the Service is open).
Both scripts are stdlib-only and talk to the same Service, so a result does not depend on which runner produced it. Each fallback
call gets a fresh pod name (no AlreadyExists while the previous `--rm` pod terminates); the fallback pod is the only cluster
object this plan creates, and it removes itself. A `phrun` failure that is a runner failure (`Error from server`, image pull,
`pod ... deleted` before output, no `RESULT:`/probe line at all) is NOT a phonon FAIL: re-run once; still no output -> the gate is
UNKNOWN, report and do not roll back on it alone (V1, V4, V7, V8 do not use the runner).

```bash
# smoke suite (repo script, stdlib only)
for m in functional wyoming; do phrun python3 - $m < runbooks/tests/phonon-tts-smoke.py; done
phrun python3 - perf --runs 10 < runbooks/tests/phonon-tts-smoke.py
# expect "RESULT: ALL PASS" each; any FAIL here means the service is already unhealthy -> STOP

# voice / normalisation probe (write once to a scratch path; it is NOT a repo file)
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
probe() { phrun python3 - "$@" < "$P"; }
probe 8001 Juniper 3 "Good morning, the kitchen light is on."      # B1 en explicit
probe 8001 NONE    3 "Good morning, the kitchen light is on."      # B2 en voice-less
probe 8000 Anton   2 "Guten Morgen, das Licht in der Küche ist an." # B3 de explicit
probe 8000 NONE    2 "Guten Morgen, das Licht in der Küche ist an." # B4 de voice-less
probe 8000 Anton   3 "Heute zwischen 4,2-3,9 Grad und 1-2,5 mm Regen." # B5 de digits/decimal-range
probe 8001 NoSuchVoice 1 "Good morning."                           # B6 negative control
```

Measured on 0.8.0 when this plan was written (2026-12-09 ~13:00, live), so the executor knows what "normal" prints:

| Probe | Result 2026-12-09 |
|---|---|
| B1 en `Juniper` | `OK` x3, dur 2.72, f0 169.0 / 169.0 / 169.0 (an earlier run: 166.7-173.9) |
| B2 en voice-less | `OK` x3, dur 2.64-2.72, f0 110.1 / 114.3 / 112.7 (earlier: 109.1-114.8), i.e. the checkpoint voice, NOT Juniper |
| B3 de `Anton` | `OK` x2, f0 123.7 / 127.7 |
| B4 de voice-less | `OK` x2, f0 129.7 / 128.4 (overlaps Anton: F0 cannot tell these two voices apart, see V5) |
| B5 de digits | `OK` x3, dur 6.32 / 5.84 / 6.08 (earlier 5.6-6.48) |
| B6 bad voice | `BAD voice=NoSuchVoice status=400` (proves the probe reports failure) |

Record your own baseline lines; a baseline that deviates materially from this table is a reason to STOP and look before changing
anything (the service is not in the state this plan assumes).

2.7 **0.8.5 voice/model match, measured on OUR files (read-only exec into the phonon pod; nothing is written).** 0.8.5 refuses a
voice whose safetensors `sig`@`epoch` is not in the model config's `embeddings_ext` (upstream PR #445). Prove ours match first:

```bash
kubectl exec -n ai deploy/phonon-tts -c en -- sh -c 'for f in /models/voices/voices/*.safetensors; do head -c 300 "$f" | grep -ao "\"sig\":\"[0-9a-f]*\",\"epoch\":\"[0-9]*\""; done' | sort | uniq -c
# expect EXACTLY one line: `102 "sig":"ba7a5a45","epoch":"300"` (102 = the catalog's line count; measured 2026-12-12).
# A foreign voice prints a SECOND line (dry-tested on a synthetic input: `1 "sig":"0e03182e","epoch":"200"` beside
# `3 "sig":"ba7a5a45",...`); a file with no metadata makes the count < 102. Either -> STOP: that voice would be refused on 0.8.5.
kubectl exec -n ai deploy/phonon-tts -c en -- grep -A1 embeddings_ext /models/model/config.json
# expect `"embeddings_ext": [` then `"ba7a5a45@300"` (measured 2026-12-12). Any other value -> STOP (every voice would be refused).
```

2.8 **Baseline of the server's own startup line (the V7 gate compares against it).**

```bash
for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | python3 -c "import re,sys;sys.stdout.write(re.sub(r'\x1b\[[0-9;]*m','',sys.stdin.read()))" | grep -i 'model loaded' | grep -o -i 'num_voices=[0-9]* default_voice=[^ ]*'; done
# 0.8.0 prints (2026-12-12): `num_voices=14 default_voice=default` (de) and `num_voices=38 default_voice=default` (en).
# 14 = 13 de catalog voices + the checkpoint voice; 38 = 37 en + checkpoint. The ANSI strip is required: the raw line has colour
# codes between `default_voice` and `=`, so a plain grep for `default_voice=` matches nothing.
```

2.9 **Home Assistant integration snapshot (the V8 gate compares against it).** The two HA Wyoming config entries titled `Phonon`
(de, en; UI-managed, not in git) and their entities `tts.phonon_de` / `tts.phonon_en` are HA's link to this pod. Snapshot every
config entry and entity BEFORE the merge (read-only; the token is never printed; file mode 600):

```bash
SNAP="${TMPDIR:-/tmp}/phonon-ha-snap.json"
python3 runbooks/lib/ha-integration-gate.py snapshot --out "$SNAP"; echo "snap rc=$?"
# expect rc=0 and `snapshot: ~262 config entries, ~4168 entities, ~335 already unavailable` (live 2026-12-12). rc 2 = HA
# unreadable -> STOP (V8 would have nothing to compare against; do not run the plan blind).
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); e=sorted(v["state"] for v in s["entries"].values() if v["domain"]=="wyoming" and v["title"]=="Phonon"); w=s["domains"].get("wyoming",{"e":[],"u":[]}); t=sorted(x for x in w["e"] if x.startswith("tts.phonon_") and x not in w["u"]); print("PHONON entries=%s tts=%s" % (",".join(e), ",".join(t)))' "$SNAP"
# expect EXACTLY `PHONON entries=loaded,loaded tts=tts.phonon_de,tts.phonon_en` (live 2026-12-12). Anything else -> STOP: the
# phonon link is already broken (or renamed) before the change, and V8 could not attribute a regression. Known-bad dry test: a
# snapshot with a third fabricated Phonon entry printed `entries=loaded,loaded,loaded`, i.e. the line moves.
```

## 3. Steps

1. Merge Renovate PR #674 (squash). The whole change is the two tag lines; do not hand-edit them:

   ```bash
   gh pr merge 674 --squash --subject "fix(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 → 0.8.5 )"
   git pull --ff-only origin main
   git log -1 --format=%s
   grep -c "0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
   # expect the PR's subject, and a count of 2 (on today's main the same grep prints 0: it fails until the merge has landed)
   MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)   # record for the window report
   ```

   Fallback only if the PR cannot merge (conflict): edit the two `tag:` lines in
   `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml` to the frontmatter `target` string with the Edit tool (no sed),
   `git commit --only kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml -F <msgfile>`, confirm `git show --stat HEAD` lists only
   that file and `git log -1 --format=%s` is yours, push in its own call, then close #674.

2. Let the Flux webhook reconcile (no manual `flux reconcile` per application-update SOP). Wait for the NEW generation, not just
   rollout status (rollout status can green-light the old generation):

   ```bash
   kubectl rollout status deploy/phonon-tts -n ai --timeout=10m
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].imageID}{" "}{.status.containerStatuses[*].ready}{"\n"}{end}'
   # expect ONE pod line, both imageIDs ending @sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5, "true true".
   # A 0656fcbd imageID = old generation still serving; two pod lines = Recreate not finished.
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}'
   # this is T0 for section 4
   ```

   Expected: ~1-3 min with no endpoints (Recreate), pod `2/2`; the startup probe allows 180 s per container for model load.

3. Run section 4 V1-V8 before leaving the window. Do not do step 6 until they pass.

4. Home Assistant (UI-managed Wyoming entries, not in git): no UI action. HA's link to the bounced pod is verified by gate V8
   (`ha-integration-gate.py compare` against the 2.9 snapshot), which reloads a config entry that went from `loaded` to a failed
   state ONCE through the HA API (non-restarting) and judges the result. Do not restart Home Assistant (a restart would also make
   this an HA-restarting plan, which it is not: no `restarts:`, no `ha-voice-link` gate).

5. No same-window follow-ups: no consumer config, secret or OpenClaw change. Do not restart OpenClaw.

6. Security finding (after V1-V8 pass): let the next sweep's security check scan the live 0.8.5 image (or run
   `runbooks/security-check.py` in the sweep context); F-2407abb7 is re-evaluated against 0.8.5 by that scan, not by this plan.
   Then `runbooks/policy-cli.py finding show F-2407abb7`:
   - finding resolved by the scan (image clean of the flagged items) -> nothing to do;
   - residue on the newest tag -> it is now the AR-029 already-newest class by code; do NOT rebuild the image, do NOT pin a base
     layer (CLAUDE.md third-party image rule). Record on the finding: `finding detail F-2407abb7 --plan phonon-tts-0.8.2 --detail-file <f>`.
   - `F-c20da7c9` (version drift) closes on its own once the manifest pin is 0.8.5 (the newest tag, measured 2026-12-12); if it
     does not after the next sweep, `finding close F-c20da7c9 --commit <merge sha>`.
   - Out of scope: `F-47a5e81c` (the canary CronJob's `python` slim base, a different image and workload). Do not fold it into
     this plan or close it from here.
   Then retire this plan (delete the file in the same commit as any follow-up, or set `status: executed`) per plans/README.md.

## 4. Verification

T0 = Ready transition of the new pod (step 2). Prometheus: `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 2`
... `kill $PF`. A port-forward does not survive its target pod; re-open it if Prometheus restarted.

- **V1 floor (image actually live, can fail on a Helm rollback):**
  `kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'` must print
  `ghcr.io/gradium-ai/ptts-openai-server:0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5` twice
  AND `kubectl get helmrelease phonon-tts -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'` = `True`.
  The image string is asserted because the HR reads Ready again after `remediation: rollback` puts 0.8.0 back (today it prints
  the 0.8.0 string, so the gate fails until the new generation is live). With our `PTTS_OPENAI_VOICES` set, a 0.8.5 refusal of
  Anton/Juniper crash-loops the container and the HR rolls back, so it surfaces HERE as a V1 FAIL (section 1, layer b); without
  that alias it would surface in V3/V5/V7 instead. Helm waits ~5 min per attempt and `upgrade.remediation.retries: 3` re-tries
  the upgrade after each rollback, so a crash-looping image can flip 0.8.5 -> 0.8.0 several times over ~20 min: do the section 5
  revert at the first V1 FAIL rather than waiting the retries out.
- **V2 thread cap preserved:** re-run the `phonon-thread-cap-live` premise command -> `6 6 6 6`; `phonon-voices-pinned-by-name`
  -> `Anton Juniper`. Fails if the render dropped or changed either.
- **V3 smoke suite on the new pod:** re-run the section 2.6 smoke loop; every line `PASS`, `RESULT: ALL PASS`. Gates (SOP): TTFA
  p95 < 0.5 s, RTF p95 < 0.4, 1200-char chunk < 20 s, no 5xx, `voices <lang> lists Anton/Juniper` (fails if the catalog under
  `/models/voices/voices.jsonl` did not load, or if 0.8.5 refused Anton/Juniper as made for another model: a refused voice is
  dropped from the served list), `bad voice -> clean 4xx`. A run overlapping the Recreate fails with status 0, which is
  the failure it exists to detect: wait for `2/2 Ready` first. Then, only if section 2.5's `voice_busy` prints `VOICE-BUSY 0 of N`
  (N >= 1) immediately before the ramp (machine check, no person asked):
  `phrun python3 - concurrency --seconds 40 --ramps 1,3,5 < runbooks/tests/phonon-tts-smoke.py`
  -> no 5xx; 429s appear only above 4 parallel requests per language (a changed `PTTS_MAX_CONCURRENT_REQUESTS` behaviour shows 429s
  earlier or never). Busy/unknown after the 2.5 retries -> skip the ramp and record `V3 concurrency: skipped (voice session busy)`;
  V3 then passes on the functional/wyoming/perf suite alone (the ramp guards a concurrency-limit regression, not the bump's risks).
- **V4 canary freshness and success** (read at T0 + 10 min, so at least one 5-minute canary run hit the new pod):
  `phonon_canary_success{job="phonon-tts-canary"}` must be `1` for `lang="de"` and `lang="en"`, AND
  `phonon_canary_last_run_timestamp_seconds{job="phonon-tts-canary"} > <T0 epoch>` must return both series. The timestamp clause is
  what can fail here: the Pushgateway keeps the last pushed values, so a stale `success=1` from the old pod would otherwise read green
  with a dead service. Empty result or a timestamp older than T0 = FAIL. Instrument-alive control first: the query
  `count(phonon_canary_success{job="phonon-tts-canary"})` must return `2`; zero rows means the gate is blind (and
  `PhononTTSCanaryAbsent` should be firing) -> treat as FAIL, never as pass.
  CONTROL: metric phonon_canary_success - must read 1 for lang de and en, series pushed after T0.
  CONTROL: metric phonon_canary_last_run_timestamp_seconds - must exceed T0 for both langs (staleness guard).
  CONTROL: metric phonon_canary_rtf - must stay below 0.4 for both langs (live idle band 0.1-0.25; PhononTTSSlow fires above 0.5).
  CONTROL: metric kube_pod_container_status_restarts_total - the new pod's de and en containers show 0 restarts at T0 + 15 min.
  CONTROL: alertname PhononTTSPodNotReady - not firing.
  CONTROL: alertname PhononTTSPodCrashLooping - not firing.
  CONTROL: alertname PhononTTSCanaryFailing - not firing and not pending.
  CONTROL: alertname PhononTTSCanaryAbsent - not firing (instrument present).
  CONTROL: alertname PhononTTSSlow - not firing.
- **V5 CONTENTS ASSERTION: the 0.8.1 default-voice change took effect and the audio is real speech** - measured by re-running
  section 2.6 probes B1, B2, B3, B4, B6 against the new pod, compared to the 2.6 baseline.
  - B2 (en voice-less) must print `OK` x3 with f0 >= 150 on ALL three lines. On 0.8.0 it printed 110.1 / 114.3 / 112.7 (live,
    2026-12-09): this gate FAILS on the old image, which is the proof it can fail. After the bump a voice-less en request must take
    `PTTS_VOICE=Juniper`.
  - B1 (en `Juniper`, positive control) must still print `OK` x3 with f0 150-190; if B1 itself falls outside, the F0 probe is not
    discriminating on this run -> report V5 INCONCLUSIVE (not pass) and do the listening check below. A B1 `BAD ... status=400`
    is not inconclusive: it means 0.8.5 dropped Juniper (voice refusal) -> FAIL.
  - B3 (de `Anton`) must print `OK` x2 (status 200). `BAD ... status=400` = Anton was refused/dropped -> FAIL. (B6 proves the
    probe prints exactly that line for a name the server does not have.)
  - B4 (de voice-less) must print `OK` (status 200, non-silent). F0 cannot separate Anton from the checkpoint voice (both ~124-130
    Hz on 0.8.0), so de is asserted as "accepted and speaks", not as "is Anton"; an HTTP 4xx here would mean 0.8.x now rejects a
    missing voice, which breaks HA `tts.speak`.
  - B6 must still print `BAD ... status=400` (unknown voice -> clean 4xx; guards a server that silently substitutes any name).
  - Attended windows only: listen to one B2 and one B4 WAV (save with `-o` via a one-off curl from the same exec target, or via HA's
    TTS media player) and confirm Juniper/Anton by ear; record the result in the window report.
  - Unattended (nightly): no ear check is possible, so INCONCLUSIVE = FAIL -> section 5. (Only an INCONCLUSIVE B1 can reach this:
    every other V5 line is a hard PASS/FAIL.)
- **V6 CONTENTS ASSERTION: text normalisation did not regress German digits** - probe B5 re-run: `OK` x3 and every dur >= 4.5 s
  (0.8.0 baseline 5.6-6.5 s; since 0.8.2 "4,2-3,9" is read as two decimals with "bis", i.e. equal or longer; 0.8.3's
  trailing-punctuation fix does not apply to this sentence, which ends on a full stop). A normaliser
  that drops or swallows the numbers shortens the clip below the floor or yields silence (`BAD`). This is a regression floor, not
  proof of correct pronunciation; the ear check in V5 covers that on attended runs.
- **V7 CONTENTS ASSERTION: 0.8.5 loaded every catalog voice and took the configured default (the voice-refusal gate).** Re-run the
  section 2.8 command against the new pod. It must print EXACTLY `num_voices=14 default_voice=Anton` (de) and
  `num_voices=38 default_voice=Juniper` (en). On 0.8.0 it prints `default_voice=default` for both (2.8 baseline, live 2026-12-12),
  so this gate FAILS on the old image; a refused voice lowers `num_voices` below 14/38 and (without the alias) leaves
  `default_voice=` on the checkpoint name. Empty output (no `model loaded` line: the container never finished loading) = FAIL.
  Then the absence check, which must NOT be the only test (an absence check reads green on a log that lost the line):
  ```bash
  for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | grep -i -c -e 'made for another model' -e 'failed to load additional voice' -e 'some voices failed to load' -e 'openai-voices'; done
  # expect 0 and 0. Dry-tested 2026-12-12: the live 0.8.0 logs print 0/0; the upstream error text
  # ("... voice was made for another model: it was encoded by '0e03182e@200' ...", tts_model.rs/loader.rs v0.8.5) piped through
  # the same grep counts 2 on a two-line sample. A count > 0 = FAIL (section 5).
  ```
  The positive evidence that Anton/Juniper load is V3's `voices <lang> lists Anton/Juniper`, B1 (Juniper `OK` x3, f0 150-190) and
  B3 (Anton `OK`, status 200) from V5/2.6 re-run on the new pod, plus the `num_voices`/`default_voice` line above. Any one of
  them failing = FAIL.

- **V8 Home Assistant's Wyoming link to the new pod (replaces the old UI step 3.4).** Run IMMEDIATELY after V1 passes (before V3),
  against the 2.9 snapshot:
  ```bash
  OUT="${TMPDIR:-/tmp}/phonon-ha-compare.out"
  python3 runbooks/lib/ha-integration-gate.py compare --snapshot "$SNAP" --settle 120 --json > "$OUT"; echo "rc=$?"
  python3 -c 'import json,sys; r=json.loads(open(sys.argv[1]).readline())["regressions"]; p=[x for x in r if x[1]=="wyoming" and (x[2]=="Phonon" or x[2].startswith("tts.phonon_"))]; print("PHONON_ROWS=%d OTHER_ROWS=%d" % (len(p), len(r)-len(p)))' "$OUT"
  tail -n +2 "$OUT"      # the human-readable table (line 1 is the JSON the classifier reads)
  ```
  The compare is a POSITIVE assertion: every config entry `loaded` in the snapshot (incl. both `Phonon` entries) must be `loaded`
  now, every entity available before (incl. `tts.phonon_de/en`) must still exist and not be `unavailable`. Its one action: an entry
  that fell from `loaded` to `setup_retry`/`setup_error`/`not_loaded` is reloaded ONCE via the HA API (never a core restart), then
  judged again within the 120 s settle. Verdict:
  - `rc=0` -> PASS.
  - `rc=1` and `PHONON_ROWS>=1` (a row with INTEGRATION `wyoming` and SUBJECT `Phonon` or `tts.phonon_*`) -> FAIL -> section 5.
  - `rc=1` and `PHONON_ROWS=0` -> V8 PASS for this plan, but report every row in the window report (an unrelated integration
    flapped; it is not attributable to a phonon image bump, and this plan does not roll back on it). Other `wyoming` rows
    (faster-whisper, openwakeword, Whisper Arc) are separate pods this plan does not touch: report-only, same as any other row.
  - `rc=2` (HA unreadable, empty read; the classifier then raises a JSONDecodeError on the empty file) -> notify the operator,
    NEVER PASS; no rollback on an unknown. The plan's other gates still decide rollback.
  Proven both ways 2026-12-12 (live HA, `--settle 0 --no-reload` so the dry test reloaded nothing): the real snapshot vs live state
  printed `HA-INTEGRATION-GATE: PASS (262 entries, 4168 entities read)`, rc 0, `PHONON_ROWS=0 OTHER_ROWS=0`; a copy of the snapshot
  in which the one live `setup_retry` entry was relabelled `wyoming`/`Phonon`/`loaded` printed
  `entry-state wyoming Phonon — loaded -> setup_retry`, rc 1, `PHONON_ROWS=1` (reads a real non-loaded state); a copy with one
  live-unavailable entity moved out of the snapshot's unavailable set printed `entity-unavailable alexa_devices ...`, rc 1,
  `PHONON_ROWS=0 OTHER_ROWS=1` (unrelated row classified report-only); an unreachable `HASS_URL` printed
  `PRECONDITION FAILED ... unreachable`, rc 2. Note (not a gate weakness, a protocol fact): HA's Wyoming client opens a connection
  per request, so the entries stayed `loaded` across earlier pod restarts (pod started 2026-12-03, entries `loaded` today); V8
  catches an entry/entity that fails, V3's `wyoming` smoke mode proves the protocol answers.

PASS = V1-V8 green (V5 may be INCONCLUSIVE only together with a recorded ear check, attended windows only; unattended, V5
INCONCLUSIVE = FAIL; V8 `rc=2` is never PASS). Any FAIL -> section 5.

## 5. Rollback

Stateless service, read-only model volume, no migration, nothing forward-only: a GitOps revert is a complete rollback.

1. `git log --oneline -3 -- kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml` to find the merge commit, then
   `git revert <sha> --no-edit`; `git show --stat HEAD` lists only the helmrelease; `git log -1 --format=%s` is the revert; push in
   its own call.
2. Flux re-applies the 0.8.0 pin; Recreate again (~1-3 min gap). Confirm: both container images contain
   `0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629`, the pod's imageIDs show `0656fcbd`, `2/2`,
   section 2.6 smoke loop ALL PASS, probe B2 back at the baseline (~110-115 Hz), and `phonon_canary_success` 1 for de and en with
   timestamps newer than the revert.
   Also re-run the section 2.8 line: it must read `default_voice=default` again for both containers (the 0.8.0 shape).
   And re-run the V8 compare against the SAME 2.9 snapshot: `rc=0` (or `rc=1` with `PHONON_ROWS=0`) confirms HA's Phonon entries
   are `loaded` again; `PHONON_ROWS>=1` after the revert = escalate to the operator (HA side, not the image), no second rollback.
3. Renovate re-opens/keeps a PR for 0.8.5; add a time-boxed deny rule to `runbooks/auto-update-policy.yaml` only if the operator
   wants it held (git-tracked, reviewed). Leave F-2407abb7 open with a note on why.
4. If the new pod crash-loops on a missing checkpoint under `/models/model`, the cause is the model volume, not the image: repopulate
   per docs/sops/phonon-tts.md section 4. Never delete `phonon-tts-model` (`prune: disabled`; storage-safety rules apply).
5. Consumer-side emergency fallback only if TTS must be back before the revert lands: docs/sops/phonon-tts.md section 4 "Fallback to
   the Mac mini" (per-consumer repoint).

## 6. Interference notes

- **Everything that speaks loses TTS for ~1-3 min** (no second replica): OpenClaw `say`/`tts-local` and the morning-briefing voice
  notes, Open WebUI read-aloud, Home Assistant Wyoming TTS. `openclaw-probe` (every 30 min) feeds `OpenClawVoiceProviderDown`; a
  Recreate that outlasts its window can page. Avoid the briefing hour; check due OpenClaw crons and in-flight `say` first (2.5).
- **Wyoming/Whisper in `home-automation` are separate workloads and are not touched.** Nothing here changes Whisper, its model, CPU
  requests or settings. The phonon pod has no CPU limit by design and shares node CPU, so the V3 concurrency ramp and the F0 probe
  (pure-Python, runs inside the OpenClaw pod or the 2.6 fallback pod) must not run while an HA voice session is in use (2.5
  `voice_busy`, a machine check); they are short (<1 min each).
- **Held app-template 5.3.0 -> 5.4.0 for this same HelmRelease** (Renovate PR #712, fleet-wide; this component's finding
  F-46c4f87d, read 2026-12-12) has NO plan yet. Any future plan for it touches `helmrelease/phonon-tts` and must not share a window
  with this plan (two upgrades of one HR in one window = an un-attributable failure, and `remediation: rollback` could undo the
  wrong one). Not listed in `conflicts_with` only because no plan_id exists to name; whoever writes that plan must add
  `phonon-tts-0.8.2` to its `conflicts_with`. It cannot ride in via Step 0 today: auto-update's dry-run verdict for #712 is `hold`
  (gate `policy`, the app-template fleet rule; shared snapshot 2026-12-12).
- **V8 reloads, it does not restart:** `ha-integration-gate.py compare` may POST one config-entry reload per failed entry (any
  integration, not only Wyoming). That is not an HA restart, so this plan carries no `restarts: [home-assistant]` and no
  `ha-voice-link` gate; it must never be "repaired" by restarting HA core.
- **Shared infra:** `monitoring` (Prometheus + Pushgateway are the instrument; a same-night kube-prometheus-stack roll blinds
  V4) and `home-assistant-smarthome` (V8 reads HA; a same-window HA restart, `home-assistant-2026.11.3`, confounds it). `longhorn-1.13.0`, `cilium-1.20.5`, `talos-linux-1.14.6` disturb the RWO model-volume attach, the pod network or the node while
  the gates are read. `flux-oci-chart-sources` and `helm-drift-detection` both act on every app-template HelmRelease incl. this one;
  same window = un-attributable failure (slotted sat-attended:2026-12-19 and sun-attended:2026-12-20). `open-webui-0.14.0` reads
  this backend through Read Aloud. All listed in `conflicts_with`; kube-prometheus-stack-94.7.1 and open-webui-0.14.0 name this
  plan back.
- **plan_id kept at `phonon-tts-0.8.2` on purpose** (re-plan 2026-12-12): kube-prometheus-stack-94.7.1, open-webui-0.14.0 and the
  superseded phonon-tts-0.8.1 resolve by this id. A rename to `phonon-tts-0.8.5` would have to update those three files in the
  same commit.
- **Findings:** F-2407abb7 is evaluated against 0.8.5 at the next security scan after the rollout; F-c20da7c9 closes once the
  pin is 0.8.5 (newest tag). F-47a5e81c (canary python base image) is a different workload and stays out of this plan.
- **Not touched:** no HTTPRoute/Gateway/Authentik/Homepage, no secrets, no Longhorn Volume/PV/PVC change, no consumer config, no doc.
- **Thread cap, voice names and model volume** are unchanged by design; if a reviewer sees any of them in the diff, reject the plan.
- Other `ai`-namespace plans (anythingllm-1.20, mcpo-0.0.22) do not share this pod, Service or volume; no ordering constraint.
