---
plan_id: phonon-tts-0.9.0
component: phonon-tts
pr: 742                               # Renovate "feat(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 → 0.9.0 )",
                                      # OPEN, MERGEABLE, 3/3 checks SUCCESS, head ebf17974, files exactly helmrelease.yaml +2 -2
                                      # (read 2026-12-16). Today it diffs FROM 0.8.0; once PR #674 (plan phonon-tts-0.8.2) merges,
                                      # Renovate rebases it to 0.8.5 -> 0.9.0 (pre-check 2.1 asserts that rebased shape).
kind: image
current: "0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5"   # STAGED: the end state of
                                      # depends_on phonon-tts-0.8.2. Live today is still 0.8.0@sha256:0656fcbd... (coverage cell).
target: "0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d"
update_type: minor                    # 0.x line move 0.8 -> 0.9: at major 0 the minor is the breaking axis
risk: medium                          # stateless, read-only model mount, 1 replica, git-revert rollback, no data/schema/model
                                      # migration. NOT low: the upstream "breaking changes" do not touch the server, but 0.9.0
                                      # rewrites the synthesis hot path on exactly our backend (CPU: interleaved f32 flow-net
                                      # linears, fused modulate/gated-residual, rolling Mimi KV cache, BOS folded into the text
                                      # prefill). A numerics regression produces audio that is valid WAV but wrong (truncated,
                                      # run-on, degraded). Section 4 gates duration, F0, perf and the canary/SLO for that.
est_duration_min: 42                  # 2.6 baseline incl. long-text probe ~9 min, merge + Recreate ~5, V3 smoke + probes ~10,
                                      # canary/SLO wait to T0+15 ~6 more, HA compare (settle 120 s) ~3, alert/SLO read ~3, slack 6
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
  shared: [monitoring, home-assistant-smarthome, flux-sources, flux]  # monitoring: V4/V9 read Prometheus + Pushgateway and the
                                      # slo:sli_ratio recording (kube-prometheus-stack). home-assistant-smarthome: HA Wyoming TTS
                                      # rides on this pod; V8 reads/reloads HA config entries. flux/flux-sources: app-template
                                      # HelmRelease (flux-oci-chart-sources, helm-drift-detection act on every app-template HR).
                                      # No HTTPRoute/Gateway, no Authentik, no Longhorn Volume/PV change, no DNS/CNI.
depends_on:
  - phonon-tts-0.8.2                  # 0.8.0 -> 0.8.5 (PR #674), vetted, nightly:2026-12-18. This plan's baseline, V5/V7 gates
                                      # and rollback target are the 0.8.5 state; it must have PASSED (not been reverted) first.
conflicts_with:
  # window-level conflicts only (2026-12-14 rule); ordering-only overlaps are in touches.shared
  - app-template-5.4.0                # (a) same file + HelmRelease: ai/phonon-tts helmrelease.yaml chart version line
  - open-webui-0.14.0                 # (c) its Read Aloud gate (phonon TTS backend) cannot be judged mid-phonon-upgrade
  - longhorn-1.13.0                   # (b) engine upgrade swaps storage under the RWO phonon-tts-model volume mid-Recreate
  - longhorn-priority-class-critical  # (b) storage downtime: detaches/re-attaches phonon-tts-model
  - talos-linux-1.14.6                # (b) node reboots reschedule the pod, invalidate T0 for V4/V9, re-attach the model volume
  - etcd-timeouts-5000-500            # (b) etcd restarts on all CP nodes stall the apiserver; confounds V1 and the Recreate
  - talos-power-tuning-ab             # (c) EPP/RAPL variants confound V3 perf gates (TTFA/RTF) and V4 canary_rtf
exclusive: false
security_ref: null                    # no security evidence for this group (sweep brief). F-2407abb7 belongs to phonon-tts-0.8.2.
capability_change: false              # for THIS deployment no new feature, route, port, permission or exposure: the 0.9.0 additions
                                      # (three new English checkpoints, voice_name-table "built-in voice" checkpoints, WebGPU, QNN)
                                      # need a different model on the volume, which this plan does not touch; our 40m checkpoint
                                      # takes voice files (config `fuser.prepend` has `speaker_wavs`), so the server keeps the
                                      # 0.8.5 voice path (section 1). Same voices, same API, same ports.
rollback_class: git-revert
finding_refs: [F-c20da7c9]            # version-drift finding for this image (component-keyed fingerprint; its title retargets
                                      # from 0.8.5 to 0.9.0 once phonon-tts-0.8.2 lands). Closes when the pin is the newest tag.
status: draft
window: null
premises:
  - id: phonon-live-image-is-0-8-5
    why: >-
      Staged plan: it bumps FROM 0.8.5, the end state of phonon-tts-0.8.2. 0.8.0 here means the dependency has not run or was
      reverted (run phonon-tts-0.8.2 first); 0.9.0 means the work is already applied. Any other string fails.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'
    expect_exact: "ghcr.io/gradium-ai/ptts-openai-server:0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5 ghcr.io/gradium-ai/ptts-openai-server:0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5"
  - id: phonon-repo-pin-is-0-8-5-twice
    why: >-
      PR #742 (rebased) edits exactly the two tag lines (de + en). A count other than 2 means the repo moved and the PR no longer
      applies as planned.
    run: grep -c "0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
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
      With PTTS_OPENAI_VOICES naming Anton/Juniper, a voice that fails to load makes Aliases::new() bail and the container exits
      (caught by V1) instead of silently starting in the checkpoint voice. A changed alias changes that failure-mode reasoning.
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_OPENAI_VOICES")].value}'
    expect_exact: "Anton Juniper"
  - id: phonon-voice-catalog-is-local
    why: >-
      0.9.0 re-pins the DEFAULT upstream catalog (hf://gradium/phonon-voices@48cc4f31, five new English voices). That must not
      apply here: our catalog is the local file on the read-only volume, so the served voice set stays 14/38 (V7).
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
generated: "2026-12-16"
needs_replan: "premise-fail: phonon-live-image-is-0-8-5: got 'ghcr.io/gradium-ai/ptts-openai-server:0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd8; phonon-repo-pin-is-0-8-5-twice: got '0', want exactly '2'"
needs_replan_since: "2026-12-16"
---

# phonon-tts 0.8.5 -> 0.9.0 (ghcr.io/gradium-ai/ptts-openai-server)

Staged after `phonon-tts-0.8.2` (0.8.0 -> 0.8.5, PR #674, vetted, `nightly:2026-12-18`). This plan starts where that one ends
and must not run until it has PASSED; its premises therefore fail today by design (live is still 0.8.0) and are re-checked at
runtime.

## 1. Summary & why held

**What changes.** `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`, the image tag of BOTH containers (`de` line 42, `en`
line 105) moves to `0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d`. Read live 2026-12-16: ghcr tag
`0.9.0` and `latest` both resolve to that digest, an OCI index with a `linux/amd64` entry; `0.9.1` returns 404, so 0.9.0 is the
newest. PR #742 changes exactly those two lines. Thread cap, voices, catalog path, model path, concurrency limit, probes and
strategy are unchanged. One pod, Recreate, ~1-3 min TTS gap.

**Why held.** `coverage.py`: "0.x release-line move (0.8 -> 0.9), at major 0 the minor IS the breaking axis". Correct to hold:
upstream itself bumped the minor for stated breaking changes.

**Release notes read** (source repo `gradium-ai/xn-ptts`, release `v0.9.0`, 2026-12-15, marked Latest; the image path is not a
GitHub repo). The breaking items, quoted:
> "Breaking changes, hence 0.9: in the `ptts` Rust API, `FuserConfig` and `LutConditionerConfig` have new public fields, so code
> that builds them with a struct literal needs updating. Android apps on the QNN library need the 2.51 runtime, which the
> library's Maven dependency brings."

Neither applies: we run the prebuilt `ptts-openai-server` binary over HTTP/Wyoming (no Rust API consumer, no Android/QNN). No
migration step exists for a server consumer. What DOES apply, read from the code diff `v0.8.5...v0.9.0` (24 commits, gh compare,
2026-12-16):

- **#462 "speak checkpoints whose voices are a voice_name table"** - `ptts-openai-server/src/tts_model.rs` gains a branch:
  `if m.config.closed_voices() { catalog_names(...) } else { catalog_voices(...) }` (the else-branch is the unchanged 0.8.5 code),
  and `Checkpoint::register_voices` returns early for closed-voice checkpoints. `closed_voices()` is true only when
  `table_voices()` produced voices, and `table_voices()` returns `[]` when `takes_voice_prompt()`. Our checkpoint (Phonon 40m
  multilingual) has `fuser.prepend: ["transcript_in_segment", "speaker_wavs"]` and no `voice_name` conditioner (read live
  2026-12-16: `grep -c speaker_wavs` = 1, `grep -c voice_name` = 0 on `/models/model/config.json`; pre-check 2.4b). So voice loading, default-voice selection and the `PTTS_OPENAI_VOICES` aliasing stay on
  the 0.8.5 path. The 0.8.5 voice/model signature check (`ba7a5a45@300`, proven for our 102 files by phonon-tts-0.8.2 pre-check
  2.7) is not changed by 0.9.0 (`ptts/src/loader.rs` diff only touches baked-in voices with no prefix).
- **#452 / #454 / #456 "Faster generation"** - the risk this plan is built around. On CPU it changes the code we execute:
  `ptts/src/mlp.rs` routes every flow-net linear through `FlowLinear`, which uses xn's `InterleavedLinear` "in f32 on the CPU"
  (upstream unit test bounds it to 1e-4 relative of the plain layer) and replaces modulate/gated residual with fused ops;
  `ptts/src/transformer.rs` (+315 -96) / `rope.rs` / `synth.rs` add a rolling Mimi KV cache, precomputed RoPE and fold the BOS
  step into the text prefill (`prompt_text_and_bos`). Plus xn 0.2.16. Whether the interleaved path engages under our
  `PTTS_QUANT=q8` depends on which layers stay f32; the plan does not assume either and gates the OUTPUT: duration on a long text
  (catches a truncated or run-on rolling cache, V6), F0 per voice (V5), RTF/TTFA (V3/V4), canary + SLO (V4/V9).
- **Voice catalog +5 English voices, default catalog re-pinned (#467)** - not applicable: `PTTS_VOICE_CATALOG` is our local file,
  `HF_HUB_OFFLINE=1`, the volume is not touched -> still 13 de + 37 en catalog voices (+ checkpoint voice), V7 asserts 14/38.
- **New models, WebGPU, QNN QAIRT 2.51, Core ML zip** - not used (CPU server image, 40m model).
- No API removal is mentioned; the OpenAI `/v1/audio/speech` handler and Wyoming server files are not in the diff except the
  `tts_model.rs` load branch above (`ptts-openai-server/src/tts_model.rs +24 -3` is the only server file changed).

**API compatibility for the consumers** (OpenClaw `say`/`tts-local`, Open WebUI read-aloud, HA Wyoming `tts.phonon_de/en`):
unchanged by the diff; proven at runtime by V3 (`functional` + `wyoming` smoke modes), V5 (explicit voice, voice-less request,
unknown voice -> clean 400) and V8 (HA config entries still `loaded`).

**Hold verdict:** not a false positive in kind (a real 0.x minor), but the stated breaks miss us; the residual risk is an audio
quality/numerics regression from the CPU performance rewrite. Risk `medium` for that reason; rollback is a plain revert.

**Constraints honoured** (CLAUDE.md, docs/sops/phonon-tts.md): thread cap 6 untouched on both containers (premise + V2); model
stays on the static Longhorn volume `phonon-tts-model`, read-only; voices by NAME (`Anton`, `Juniper`); no service URL added to
any doc; `home-automation` wyoming/Whisper workloads not touched.

## 2. Pre-checks

Run from the repo root (`export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"`). STOP on any miss. First:
`.venv/bin/python3 runbooks/plan-premises.py phonon-tts-0.9.0 --require-premises` -> all PASS. A FAIL on
`phonon-live-image-is-0-8-5` that prints the 0.8.0 string = the dependency has not run (or was reverted): do not run this plan.

```bash
# 2.0 Dependency executed and soaked
grep -m1 '^status:' runbooks/maintenance/plans/phonon-tts-0.8.2.md
# expect `status: executed` (or the file retired with an executed record in the window report). Anything else -> STOP.

# 2.1 PR #742 rebased onto 0.8.5, still the two-line change to 0.9.0, CI green, mergeable
gh pr view 742 --json state,mergeable,title,statusCheckRollup,files --jq '{state,mergeable,title,checks:[.statusCheckRollup[]|.conclusion],files:[.files[]|"\(.path) +\(.additions) -\(.deletions)"]}'
# expect: OPEN, MERGEABLE, title "... ( 0.8.5 → 0.9.0 )", every check SUCCESS,
# files exactly ["kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml +2 -2"].
# Title still "( 0.8.0 → 0.9.0 )" = Renovate has not rebased yet: wait for its next run, or use the step-1 fallback (hand
# edit + close #742). Title naming 0.9.1+ = retarget -> re-plan (needs_replan), not find-and-replace.
gh pr diff 742 | grep -c -e '^-  *tag: 0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5$' -e '^+  *tag: 0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d$'
# expect 4 (2 removed 0.8.5 lines + 2 added 0.9.0 lines). On the un-rebased PR today the same grep prints 2 (only the `+`
# lines match; the `-` lines still say 0.8.0), so it can fail. REST quota exhausted -> GraphQL fallback as in
# phonon-tts-0.8.2 pre-check 2.1 (fetch the PR-head file by headRefOid and diff against main).

# 2.2 Upstream notes for v0.9.0 still say what section 1 quotes
gh release view v0.9.0 -R gradium-ai/xn-ptts --json body --jq .body | grep -i -c -e 'Breaking changes, hence 0.9' -e 'FuserConfig' -e 'QNN library need the 2.51 runtime'
# expect 1 (all three needles sit on the one "Breaking changes" paragraph line; measured 2026-12-16 -> 1). 0 = paragraph
# edited -> re-read the notes; a new breaking item -> STOP and re-plan. Also eyeball the full body once for added items.

# 2.3 Registry digest of 0.9.0 still equals the pin (guards a re-pushed tag)
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:gradium-ai/ptts-openai-server:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.manifest.v1+json" https://ghcr.io/v2/gradium-ai/ptts-openai-server/manifests/0.9.0 | grep -i docker-content-digest
# expect sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d (measured 2026-12-16). Never pin a -vulkan tag.

# 2.4 Nothing else in flight
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A | awk 'NR==1 || $5 != "True"'
kubectl get pods -n ai -l app.kubernetes.io/name=phonon-tts
# expect: flux header lines only; one phonon-tts pod 2/2 Running

# 2.4b Section 1's central claim: our checkpoint takes voice files, so 0.9.0's closed_voices() branch (#462) does not apply.
# (A pre-check, not a premise: plan-premises.py refuses `kubectl exec`.) Read-only exec, nothing written.
kubectl exec -n ai deploy/phonon-tts -c en -- grep -c speaker_wavs /models/model/config.json
# expect 1 (live 2026-12-16). 0 = the model on the volume was swapped for a voice_name-table checkpoint (e.g. phonon-4.5m):
# STOP, the voice path, V5 and V7 expectations no longer hold -> re-plan.

# 2.5 SLO budget not already burning (a bump on top of an active burn is un-attributable)
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'avg_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[7d])' 'slo:error_budget_burn_rate:1h{slo="phonon-tts-availability"}'; do
  curl -s --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"; done
kill $PF
# expect line 1 >= 0.99 and line 2 < 1 (live 2026-12-16 on 0.8.0: `1` and `0`). EMPTY = the SLI recording is absent
# (SloSliAbsent should be firing) -> the V9 gate would be blind -> STOP.
```

2.6 **Timing guard (consumers).** Same as phonon-tts-0.8.2 section 2.5: not in the OpenClaw morning-briefing hour, no `say` in
flight, and the HA voice check is a machine check:

```bash
voice_busy() { python3 - <<'EOF'
import importlib.util
s = importlib.util.spec_from_file_location("g", "runbooks/lib/ha-integration-gate.py"); g = importlib.util.module_from_spec(s); s.loader.exec_module(g)
ha = g.HA(*g.load_credentials())
print("VOICE-BUSY", ha.template("{{ states.assist_satellite | selectattr('state','in',['listening','processing','responding']) | list | count }} of {{ states.assist_satellite | list | count }}"))
EOF
}
voice_busy
# expect `VOICE-BUSY 0 of N`, N >= 1. `0 of 0` or a traceback = UNKNOWN, treat as busy: wait 2 min, re-read, max 5 times;
# still busy -> skip only the V3 concurrency ramp and record `V3 concurrency: skipped (voice session busy)`.
```

2.7 **Baseline capture on the 0.8.5 pod (every section 4 comparison is against THIS, not against the 0.8.0 numbers).**
Exec target `deploy/openclaw -c app` (Python 3.11, stdin only, nothing written into the pod), with the fallback pod if OpenClaw
is not Ready. The fallback image is the one `cronjob/phonon-tts-canary` runs (read live 2026-12-16):

```bash
kubectl get deploy openclaw -n ai -o jsonpath='{.status.readyReplicas}'   # expect 1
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
phrun python3 - perf --runs 10 < runbooks/tests/phonon-tts-smoke.py
# expect "RESULT: ALL PASS" each; a FAIL means the 0.8.5 service is already unhealthy -> STOP
```

A runner failure (`Error from server`, image pull, no `RESULT:`/probe line) is not a phonon FAIL: re-run once; still nothing ->
the gate is UNKNOWN, report it, no rollback on it alone.

Write the probe script to a scratch path. It is the phonon-tts-0.8.2 section 2.6 probe verbatim (45 lines, stdlib only; prints
`OK`/`BAD voice=.. status=.. dur=.. rms=.. f0=.. voiced=..`, BAD for non-200, non-WAV, dur < 1 s or rms < 200):

```bash
P="${TMPDIR:-/tmp}/phonon-probe.py"
sed -n '/^cat > "\$P" <<.EOF.$/,/^EOF$/p' runbooks/maintenance/plans/phonon-tts-0.8.2.md | sed '1d;$d' > "$P"
wc -l < "$P"; head -1 "$P"
# expect `45` and `# phonon-probe: synthesize TEXT on PORT with VOICE (or NONE = omit the field) REPS times.`
# (dry-tested 2026-12-16 on macOS against the 0.8.2 plan: 45 lines, that header). If phonon-tts-0.8.2.md has been retired
# (deleted) by then, recover it with `git show <last-commit-with-file>:runbooks/maintenance/plans/phonon-tts-0.8.2.md` piped
# into the same sed.
probe() { phrun python3 - "$@" < "$P"; }
LONG_DE="Guten Morgen. Heute ist Mittwoch, der sechzehnte Dezember. Draußen sind es drei Grad, später wird es bewölkt und gegen Abend kann es leicht regnen. Im Kalender stehen zwei Termine: um zehn Uhr die Besprechung mit dem Team und um halb vier der Zahnarzt. Die Waschmaschine ist seit zwanzig Minuten fertig und sollte ausgeräumt werden. Im Wohnzimmer ist das Licht noch an, und das Fenster im Bad steht offen. Der Paketdienst hat für heute Nachmittag eine Lieferung angekündigt. Denk bitte daran, die Pflanzen auf dem Balkon zu gießen, bevor es dunkel wird."
probe 8001 Juniper 3 "Good morning, the kitchen light is on."       # B1 en explicit
probe 8001 NONE    3 "Good morning, the kitchen light is on."       # B2 en voice-less
probe 8000 Anton   2 "Guten Morgen, das Licht in der Küche ist an."  # B3 de explicit
probe 8000 NONE    2 "Guten Morgen, das Licht in der Küche ist an."  # B4 de voice-less
probe 8000 Anton   3 "Heute zwischen 4,2-3,9 Grad und 1-2,5 mm Regen." # B5 de digits
probe 8001 NoSuchVoice 1 "Good morning."                            # B6 negative control
probe 8000 Anton   2 "$LONG_DE"                                      # B7 long de (553 chars, briefing-shaped)
```

Expected on 0.8.5 (the shape phonon-tts-0.8.2's V5 required it to PASS with): B1 `OK` x3 f0 150-190; B2 `OK` x3 f0 >= 150 (voice-
less en now takes Juniper since 0.8.1); B3/B4 `OK`; B5 `OK` x3 dur >= 4.5; B6 `BAD voice=NoSuchVoice status=400`. B7 measured on
0.8.0 (2026-12-16, live): `OK dur=31.84 f0=117.6` and `OK dur=32.56 f0=121.2`. **Record B7's two durations as `B7_BASE` (their
mean) - V6 compares against it.** A baseline materially off these values -> STOP and look before changing anything.

2.8 **Startup line baseline (V7 compares against it).**

```bash
for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | python3 -c "import re,sys;sys.stdout.write(re.sub(r'\x1b\[[0-9;]*m','',sys.stdin.read()))" | grep -i 'model loaded' | grep -o -i 'num_voices=[0-9]* default_voice=[^ ]*'; done
# expect on 0.8.5: `num_voices=14 default_voice=Anton` and `num_voices=38 default_voice=Juniper` (phonon-tts-0.8.2 V7's PASS shape;
# 0.8.0 prints default_voice=default, live 2026-12-16). The ANSI strip is required (colour codes sit before `=`).
```

2.9 **Home Assistant snapshot (V8 compares against it).**

```bash
SNAP="${TMPDIR:-/tmp}/phonon090-ha-snap.json"
python3 runbooks/lib/ha-integration-gate.py snapshot --out "$SNAP"; echo "snap rc=$?"
# expect rc=0. rc 2 = HA unreadable -> STOP.
python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); e=sorted(v["state"] for v in s["entries"].values() if v["domain"]=="wyoming" and v["title"]=="Phonon"); w=s["domains"].get("wyoming",{"e":[],"u":[]}); t=sorted(x for x in w["e"] if x.startswith("tts.phonon_") and x not in w["u"]); print("PHONON entries=%s tts=%s" % (",".join(e), ",".join(t)))' "$SNAP"
# expect EXACTLY `PHONON entries=loaded,loaded tts=tts.phonon_de,tts.phonon_en`. Anything else -> STOP.
```

## 3. Steps

1. Merge Renovate PR #742 (squash). The change is the two tag lines; do not hand-edit them:

   ```bash
   gh pr merge 742 --squash --subject "feat(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.5 → 0.9.0 )"
   git pull --ff-only origin main
   git log -1 --format=%s
   grep -c "0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
   # expect the PR subject and a count of 2 (today's main prints 0)
   MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); MERGE_SHA=$(git rev-parse HEAD)
   ```

   Fallback only if #742 cannot merge (not rebased, conflict): edit the two `tag:` lines in
   `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml` to the frontmatter `target` string with the Edit tool (no sed),
   `git commit --only kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml -F <msgfile>`, confirm `git show --stat HEAD` lists
   only that file and `git log -1 --format=%s` is yours (shared worktree), push in its own call, then close #742.

2. Let the Flux webhook reconcile (no manual `flux reconcile`). Wait for the NEW generation:

   ```bash
   kubectl rollout status deploy/phonon-tts -n ai --timeout=10m
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].imageID}{" "}{.status.containerStatuses[*].ready}{"\n"}{end}'
   # expect ONE pod line, both imageIDs ending @sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d,
   # "true true". A 09502dd9 imageID = old generation still serving; two lines = Recreate not finished.
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}'
   # T0 for section 4
   ```

3. Run section 4 (V8 right after V1, then V2-V7, V9 last at T0+15 min). Do not do step 5 until all pass.

4. Home Assistant: no UI action; V8 checks the link and may reload ONE failed entry via the API. Never restart HA (that would
   make this an HA-restarting plan, which it is not: no `restarts:`, no `ha-voice-link` gate).

5. After PASS: no consumer, secret or OpenClaw change. Let the next sweep re-read versions/security for the 0.9.0 image;
   `F-c20da7c9` should close on its own once the pin is the newest tag, else `runbooks/policy-cli.py finding close F-c20da7c9
   --commit $MERGE_SHA`. Then set `status: executed` (or retire the file) per plans/README.md.

## 4. Verification

T0 = Ready transition of the new pod. Prometheus via
`kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3` ... `kill $PF`.

- **V1 floor (image actually live; can fail on a Helm rollback):**
  `kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'` must print
  `ghcr.io/gradium-ai/ptts-openai-server:0.9.0@sha256:597da33b8f87cdef86009631acc31cb3eb296e923299c626832868fcbea8ae9d` twice AND
  the HR Ready condition = `True`. The image string is the gate because the HR reads Ready again after `remediation: rollback`
  puts 0.8.5 back. A container that cannot load (e.g. a voice failing under `PTTS_OPENAI_VOICES` -> `Aliases::new()` bails)
  crash-loops, Helm rolls back, and it surfaces here. `upgrade.remediation.retries: 3` can flip 0.9.0 <-> 0.8.5 for ~20 min:
  revert (section 5) at the FIRST V1 FAIL.
- **V2 config preserved:** re-run premises `phonon-thread-cap-live` -> `6 6 6 6`, `phonon-voices-pinned-by-name` ->
  `Anton Juniper`, and the 2.4b command -> `1`.
- **V3 smoke suite + perf (the 0.9.0 perf rewrite):** re-run the 2.7 smoke loop on the new pod: every line PASS,
  `RESULT: ALL PASS` (SOP gates: TTFA p95 < 0.5 s, RTF p95 < 0.4, 1200-char chunk < 20 s, no 5xx,
  `voices <lang> lists Anton/Juniper`, `bad voice -> clean 4xx`). The `functional` and `wyoming` modes are the API-compatibility
  proof for OpenClaw/Open WebUI (OpenAI `/v1/audio/speech`) and HA (Wyoming). Additionally compare `perf` RTF p50 to the 2.7
  baseline: more than 1.5x the baseline p50 = FAIL even if under the SOP's 0.4 ceiling (upstream claims faster generation; a
  1.5x slowdown is a CPU-path regression, not noise: live canary RTF band 0.11-0.25). A run overlapping the Recreate fails with
  status 0: wait for `2/2 Ready` first. Concurrency ramp only if `voice_busy` prints `VOICE-BUSY 0 of N` (N >= 1) right before:
  `phrun python3 - concurrency --seconds 40 --ramps 1,3,5 < runbooks/tests/phonon-tts-smoke.py` -> no 5xx, 429s only above 4
  parallel per language.
- **V4 canary freshness and success** (read at T0 + 10 min):
  `phonon_canary_success{job="phonon-tts-canary"}` = `1` for `lang="de"` and `lang="en"` AND
  `phonon_canary_last_run_timestamp_seconds{job="phonon-tts-canary"} > <T0 epoch>` returns both series (the Pushgateway keeps the
  last push, so without the timestamp clause a stale `success=1` from the old pod reads green). Instrument-alive control first:
  `count(phonon_canary_success{job="phonon-tts-canary"})` must be `2`; zero rows = blind = FAIL.
  CONTROL: metric phonon_canary_success - must read 1 for lang de and en, series pushed after T0.
  CONTROL: metric phonon_canary_last_run_timestamp_seconds - must exceed T0 for both langs (staleness guard).
  CONTROL: metric phonon_canary_rtf - below 0.4 for both langs (live 2026-12-16: de 0.120, en 0.115; PhononTTSSlow fires > 0.5).
  CONTROL: metric phonon_canary_ttfa_seconds - below 0.5 for both langs (live 2026-12-16: de 0.080, en 0.041).
  CONTROL: metric kube_pod_container_status_restarts_total - the new pod's de and en containers show 0 restarts at T0 + 15 min.
  CONTROL: alertname PhononTTSPodNotReady - not firing.
  CONTROL: alertname PhononTTSPodCrashLooping - not firing.
  CONTROL: alertname PhononTTSCanaryFailing - not firing and not pending.
  CONTROL: alertname PhononTTSCanaryAbsent - not firing (instrument present).
  CONTROL: alertname PhononTTSSlow - not firing.
- **V5 CONTENTS ASSERTION: same voices, same API behaviour** - re-run probes B1-B4 and B6 on the new pod:
  - B1 (en `Juniper`) `OK` x3, f0 150-190 AND within 15 Hz of the 2.7 B1 median. A changed flow net that shifts the voice moves
    F0; a refused/dropped Juniper prints `BAD ... status=400` -> FAIL.
  - B2 (en voice-less) `OK` x3, f0 >= 150 (still Juniper as the default voice). On 0.8.0 this printed 110-115 Hz (the checkpoint
    voice), so the gate demonstrably fails when the default falls back to the checkpoint.
  - B3 (de `Anton`) `OK` x2 and f0 within 15 Hz of the 2.7 B3 median; B4 (de voice-less) `OK` (accepted and speaks; a 4xx here
    would break HA `tts.speak`, which sends no voice).
  - B6 still `BAD voice=NoSuchVoice status=400` (unknown voice -> clean 4xx).
  - F0 outside the band on B1 itself = the probe is not discriminating this run -> INCONCLUSIVE: attended -> listen to one B1/B3
    WAV and record the verdict; unattended (nightly) -> INCONCLUSIVE = FAIL.
- **V6 CONTENTS ASSERTION: no truncated or run-on audio from the rolling KV cache / BOS prefill change** - B7 (553-char German
  text) re-run x2: both `OK`, both durations within `0.8 x B7_BASE` .. `1.25 x B7_BASE`. A cache that drops context truncates or
  garbles the tail (shorter clip or silence -> `BAD`); a missing end-of-text makes the model keep talking (longer clip). Measured
  spread on 0.8.0: 31.84 vs 32.56 s (2.2 %), so the +-20/25 % band is far outside run-to-run noise and inside the failure shapes.
  Plus B5 (de digits) `OK` x3, dur >= 4.5 s (normalisation floor, unchanged by 0.9.0 but cheap).
- **V7 CONTENTS ASSERTION: the same catalog loaded, same default voice** - re-run 2.8: EXACTLY `num_voices=14 default_voice=Anton`
  (de) and `num_voices=38 default_voice=Juniper` (en). A voice lost by the new code path lowers the count; a closed-voice
  misdetection would print the checkpoint's own names/counts; empty = the container never finished loading. All FAIL. Then:
  ```bash
  for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | grep -i -c -e 'made for another model' -e 'failed to load additional voice' -e 'some voices failed to load' -e 'openai-voices' -e 'skipping voice embedding'; done
  # expect 0 and 0 (the same needle set phonon-tts-0.8.2 V7 dry-tested against the upstream error texts, plus checkpoint.rs's
  # `skipping voice embedding` warn). > 0 = FAIL.
  ```
- **V8 Home Assistant's Wyoming link** - immediately after V1:
  ```bash
  OUT="${TMPDIR:-/tmp}/phonon090-ha-compare.out"
  python3 runbooks/lib/ha-integration-gate.py compare --snapshot "$SNAP" --settle 120 --json > "$OUT"; echo "rc=$?"
  python3 -c 'import json,sys; r=json.loads(open(sys.argv[1]).readline())["regressions"]; p=[x for x in r if x[1]=="wyoming" and (x[2]=="Phonon" or x[2].startswith("tts.phonon_"))]; print("PHONON_ROWS=%d OTHER_ROWS=%d" % (len(p), len(r)-len(p)))' "$OUT"
  ```
  `rc=0` -> PASS. `rc=1` with `PHONON_ROWS>=1` -> FAIL. `rc=1` with `PHONON_ROWS=0` -> PASS for this plan, report the rows.
  `rc=2` (HA unreadable) -> notify, never PASS, no rollback on an unknown. (Gate proven both ways in phonon-tts-0.8.2 V8,
  2026-12-12.)
- **V9 SLO gate: `phonon-tts-availability` (99 % / 7 d)** - read at T0 + 15 min:
  ```bash
  for q in 'min_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[10m])' 'slo:error_budget_burn_rate:30m{slo="phonon-tts-availability"}' 'avg_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[7d])'; do
    curl -s --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"; done
  # PASS = line 1 == 1 (every canary result from T0+5 to T0+15 succeeded for both langs; one failing lang reads 0.5, both 0),
  #        line 3 >= 0.99 (budget not exhausted by this change).
  # Line 2 is report-only: the Recreate gap itself can burn the 30m window; record it.
  # EMPTY on any line = the SLI recording is absent (SloSliAbsent) = blind = FAIL, never PASS.
  ```
  CONTROL: metric slo:sli_ratio - min over the 10 min after T0+5 must be 1 for slo phonon-tts-availability.
  CONTROL: metric slo:error_budget_burn_rate:30m - recorded for the report (the Recreate gap may burn it).
  CONTROL: alertname SloSliAbsent - not firing (the SLO gate is not blind).
  CONTROL: alertname SloErrorBudgetBurnRateFast - not firing for slo phonon-tts-availability at T0 + 15 min.
  The SLI can fail: it is `count(success==1)/count(success)` over the canary's two series, recorded every minute (live
  2026-12-16: 7 d avg 1, min 1); one failed canary push after T0+5 pulls the 10 min min to 0.5.

PASS = V1-V9 green (V5 INCONCLUSIVE only with a recorded ear check, attended only; V8 `rc=2` never PASS). Any FAIL -> section 5.

## 5. Rollback

Stateless service, read-only model volume, no migration, nothing forward-only: a GitOps revert is complete. The rollback target is
0.8.5 (the dependency's state), not 0.8.0.

1. `git revert $MERGE_SHA --no-edit` (or find it with `git log --oneline -3 -- kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`);
   `git show --stat HEAD` lists only the helmrelease; `git log -1 --format=%s` is the revert; push in its own call.
   `REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)`.
2. Flux re-applies the 0.8.5 pin; Recreate (~1-3 min). Confirm: both container images contain
   `0.8.5@sha256:09502dd92f6ac2381ba2b1da42a2b8e2dc52336457d9376e9d326dd50f0c01c5`, pod imageIDs `09502dd9`, `2/2`; 2.7 smoke loop
   ALL PASS; B1/B2/B7 back within the 2.7 baseline; 2.8 line `num_voices=14 default_voice=Anton` / `num_voices=38
   default_voice=Juniper`; `phonon_canary_success` 1 for de and en with timestamps newer than `REVERTED_AT`; V8 compare against the
   SAME 2.9 snapshot `rc=0` (or `rc=1` with `PHONON_ROWS=0`). `PHONON_ROWS>=1` after the revert = escalate (HA side), no second
   rollback.
3. Renovate keeps/re-opens the PR; add a time-boxed deny rule to `runbooks/auto-update-policy.yaml` only if the operator wants
   0.9.x held (git-tracked, reviewed). Record which gate failed on F-c20da7c9 (`finding detail`), so the next planner reads it.
4. A crash-loop on a missing checkpoint under `/models/model` is the volume, not the image: docs/sops/phonon-tts.md section 4.
   Never delete `phonon-tts-model`.
5. Consumer-side emergency fallback only if TTS must be back before the revert lands: docs/sops/phonon-tts.md "Fallback to the Mac
   mini" (per-consumer repoint).

## 6. Interference notes

- **Staged behind phonon-tts-0.8.2** (`depends_on`). Do not put both in one window: this plan's baseline (2.7/2.8) must be the
  0.8.5 pod, PR #742 must have been rebased by Renovate after #674 merged (asynchronous), and the SLO gate V9 needs the 0.8.5
  Recreate out of its 10 min window. If the operator would rather skip 0.8.5 entirely, the alternative is to supersede
  phonon-tts-0.8.2 with a direct 0.8.0 -> 0.9.0 plan carrying that plan's 0.8.1 default-voice and 0.8.5 voice-refusal gates; that
  is a re-plan of BOTH files, not an edit of this one.
- **Everything that speaks loses TTS for ~1-3 min**: OpenClaw `say`/`tts-local` + morning-briefing voice notes, Open WebUI
  read-aloud, HA Wyoming TTS. `openclaw-probe` feeds `OpenClawVoiceProviderDown`. Avoid the briefing hour (2.6).
- **Wyoming/Whisper in `home-automation` are not touched.** The phonon pod has no CPU limit by design; V3's ramp and the pure-
  Python F0/long-text probes run only when `voice_busy` reads 0 and are short. B7 adds ~2 x 7 s of synthesis.
- **Shared surfaces (ordering, not conflicts):** `monitoring` (V4/V9 read Prometheus/Pushgateway and the `slo:sli_ratio`
  recording: a same-night kube-prometheus-stack roll, e.g. `kube-prometheus-stack-94.7.1`, blinds them; run it on another night
  or after this plan's V9), `home-assistant-smarthome` (V8), `flux`/`flux-sources` (`flux-oci-chart-sources`,
  `helm-drift-detection` act on every app-template HR including this one).
- **Conflicts declared** (frontmatter): `app-template-5.4.0` (same HelmRelease file); `open-webui-0.14.0` (Read Aloud gate);
  storage/node/etcd plans that move the RWO model volume or the node; `talos-power-tuning-ab` (perf gates). Reciprocity is not
  validated: `app-template-5.4.0` and `open-webui-0.14.0` currently name `phonon-tts-0.8.2` and should also name this plan.
- **V8 reloads, never restarts** HA; no `restarts: [home-assistant]`, no `ha-voice-link` gate.
- **Not touched:** HTTPRoute/Gateway/Authentik/Homepage, secrets, Longhorn Volume/PV/PVC, consumer config, docs. Thread cap, voice
  names and model volume unchanged by design; any of them in the diff -> reject.
- **Findings:** `F-c20da7c9` (version drift, this image) is claimed here as the 0.9.0 continuation. `F-2407abb7` (security, owned
  by phonon-tts-0.8.2), `F-f84d11b0` (AR-029 acceptance on 0.8.0), `F-47a5e81c` (canary python base) and `F-6f697bb7` (doc
  exposure drift) are out of scope.
