---
plan_id: phonon-tts-0.8.2
component: phonon-tts
pr: 674                               # Renovate "update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 -> 0.8.2 )", OPEN, MERGEABLE,
                                      # 3/3 checks SUCCESS (re-read 2026-12-09). Was 0.8.0 -> 0.8.1 when phonon-tts-0.8.1 was drafted.
kind: image
current: "0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629"
target: "0.8.2@sha256:7169f392c20a9c821827bb16fc300e2bc0952947ca30aaf17295203058e1cd88"
update_type: patch
risk: low                             # stateless server, read-only model mount, 1 replica, git-revert rollback, no schema/data/model
                                      # migration. Cost of failure = TTS (OpenClaw voice, Open WebUI read-aloud, HA Wyoming TTS) down
                                      # for minutes. Not "trivial": one audible behaviour change (section 1).
est_duration_min: 25                  # merge + Recreate (startup probe budget 36 x 5 s) ~5 min, smoke + probe suite ~8 min,
                                      # canary wait T0+10 min, alert read ~2 min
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
  shared: [monitoring]                # section 4 reads Prometheus + Pushgateway. No HTTPRoute/Gateway, no Authentik, no Longhorn
                                      # Volume/PV change, no DNS/CNI. The pod has no CPU limit by design: shares node CPU with the
                                      # home-automation wyoming/Whisper pods (section 6).
depends_on: []
conflicts_with:
  - kube-prometheus-stack-94.5.0      # section 4 reads Prometheus/Pushgateway (authoring rule 4); 94.5.0 currently names
                                      # phonon-tts-0.8.1 -> reciprocity owed on its side (reported, not edited here)
  - longhorn-1.13.0                   # model volume phonon-tts-model is an RWO Longhorn volume; an engine roll detaches it mid-Recreate
  - cilium-1.20.5                     # CNI roll breaks the pod-to-pod smoke/canary path while the gates are read
  - talos-linux-1.14.6                # node reboot reschedules the pod and invalidates T0
  - flux-oci-chart-sources            # sun-attended:2026-12-13: re-sources app-template HelmReleases incl. ns ai; a same-window
                                      # chart-source swap + image bump on one HR makes a failed upgrade un-attributable
  - helm-drift-detection              # sat-attended:2026-12-12: its section 4.1 revision-identity diff is confounded by any HR upgrade
                                      # in the same window (it must run as the last/only plan of its window anyway)
exclusive: false
security_ref: F-2407abb7
capability_change: false              # bug-fix + text-normalisation patch. No API removed ("No API was removed", both notes), no new
                                      # port/route/permission/exposure. ONE audible shift, declared in section 1: a request naming NO
                                      # voice now gets the configured PTTS_VOICE (Anton/Juniper) instead of the checkpoint's voice.
rollback_class: git-revert
finding_refs: [F-2407abb7, F-c20da7c9]  # F-2407abb7 = security driver (moves to the already-newest class once on 0.8.2, section 1);
                                        # F-c20da7c9 = the version-drift finding for this image (title still says -> 0.8.1)
review: null
status: draft
window: null
premises:
  - id: phonon-live-image-is-0-8-0
    why: >-
      The plan bumps FROM 0.8.0. If the live pod already runs 0.8.2 (someone merged #674) the work is applied and the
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
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/phonon-tts.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-09"
---

# phonon-tts 0.8.0 -> 0.8.2 (ghcr.io/gradium-ai/ptts-openai-server)

Supersedes the never-reviewed, never-windowed draft `phonon-tts-0.8.1` (Renovate retargeted PR #674 from 0.8.1 to 0.8.2 on
2026-12-08). That file is marked `status: superseded` with a pointer here; its `finding_refs` are carried across.

## 1. Summary & why held

**What changes.** `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`: the image tag of BOTH containers (`de`, `en`) moves from
`0.8.0@sha256:0656fcbd...` to `0.8.2@sha256:7169f392...` (full digests in frontmatter). Read live on 2026-12-09: the ghcr
manifest of tag `0.8.2` (and of `latest`) resolves to `sha256:7169f392c20a9c821827bb16fc300e2bc0952947ca30aaf17295203058e1cd88`,
an OCI index with a `linux/amd64` entry; PR #674's diff is exactly those two lines. Nothing else in the HelmRelease changes:
thread cap, voices, model path, concurrency limit, probes and strategy stay as they are. One pod, Recreate, ~1-3 min TTS gap.

**Why held.** G3 could not verify the release notes: the image path `gradium-ai/ptts-openai-server` is not a GitHub repository
(`gh repo view` -> "Could not resolve to a Repository"). The notes live on the source repo `gradium-ai/xn-ptts`, releases `v0.8.1`
(2026-12-04) and `v0.8.2` (2026-12-08, marked Latest), which the Renovate PR body links. So the hold is "no machine-verifiable
notes source", NOT a stated break. Earned autonomy for this component is 0 green runs in 90 days, which also keeps it out of the
unattended lane. Hold looks like a false-positive on the notes question; the plan is still risk-honest about the one audible change.

**Release notes read (upstream text, both versions crossed):**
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
- Both: "No API was removed." The default model and Core ML export are unchanged -> no model re-population of `phonon-tts-model`.

**Security driver (F-2407abb7).** Detail stays on the finding record (`runbooks/policy-cli.py finding show F-2407abb7`); none of it
goes here. Upstream's notes do not claim a security fix, and a pre-authoring comparison of the 0.8.0 and 0.8.2 images is recorded
on the finding's detail, not in this file. What this plan does for the finding: once the deployment runs the newest upstream tag,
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
# 2.1 PR #674 still the planned two-line change to 0.8.2, CI green, mergeable
gh pr view 674 --json state,mergeable,title,statusCheckRollup --jq '{state,mergeable,title,checks:[.statusCheckRollup[]|.conclusion]}'
# expect: state OPEN, mergeable MERGEABLE, title "... ( 0.8.0 → 0.8.2 )", every check SUCCESS
gh pr diff 674 | grep -c '^+ *tag: 0.8.2@sha256:7169f392c20a9c821827bb16fc300e2bc0952947ca30aaf17295203058e1cd88$'
# expect 2. If Renovate retargeted again (0.8.3+), STOP: this is a re-plan (needs_replan), not a find-and-replace.

# 2.2 Upstream notes for v0.8.2 still say what section 1 quotes (source repo, not the image path)
gh release view v0.8.2 -R gradium-ai/xn-ptts --json body --jq .body | grep -i -c -e 'no API was removed' -e 'only text normalization changed'
# expect 2 (both phrases present). Notes edited to add a breaking item -> STOP and re-plan.

# 2.3 Registry digest of tag 0.8.2 still equals the PR's pin (guards a re-pushed tag)
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:gradium-ai/ptts-openai-server:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json,application/vnd.oci.image.manifest.v1+json" https://ghcr.io/v2/gradium-ai/ptts-openai-server/manifests/0.8.2 | grep -i docker-content-digest
# expect: sha256:7169f392c20a9c821827bb16fc300e2bc0952947ca30aaf17295203058e1cd88 (measured 2026-12-09)

# 2.4 Nothing else in flight
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A | awk 'NR==1 || $5 != "True"'
kubectl get pods -n ai -l app.kubernetes.io/name=phonon-tts
# expect: only the header lines from flux; phonon-tts pod 2/2 Running
```

2.5 **Timing guard (consumers).** Do not start inside the OpenClaw morning-briefing hour or while a `say` is in flight
(standing feedback: never roll a voice dependency under a running briefing). The 03:30 nightly / attended weekend slots are fine.
Ask whether an HA voice session is in use before running the concurrency ramp in V3.

2.6 **Baseline capture (the section 4 gates compare against it).** Smoke suite + the voice/normalisation probe against the CURRENT
0.8.0 pod. Exec target is `deploy/openclaw -c app` (ships Python 3.11, already the SOP's exec target in docs/sops/phonon-tts.md
section 5); both scripts are fed on stdin, so nothing is written into the OpenClaw pod and nothing in it is changed.

```bash
# smoke suite (repo script, stdlib only)
for m in functional wyoming; do kubectl exec -i -n ai deploy/openclaw -c app -- python3 - $m < runbooks/tests/phonon-tts-smoke.py; done
kubectl exec -i -n ai deploy/openclaw -c app -- python3 - perf --runs 10 < runbooks/tests/phonon-tts-smoke.py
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
probe() { kubectl exec -i -n ai deploy/openclaw -c app -- python3 - "$@" < "$P"; }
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

## 3. Steps

1. Merge Renovate PR #674 (squash). The whole change is the two tag lines; do not hand-edit them:

   ```bash
   gh pr merge 674 --squash --subject "fix(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.8.0 → 0.8.2 )"
   git pull --ff-only origin main
   git log -1 --format=%s
   grep -c "0.8.2@sha256:7169f392c20a9c821827bb16fc300e2bc0952947ca30aaf17295203058e1cd88" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
   # expect the PR's subject, and a count of 2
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
   # expect ONE pod line, both imageIDs ending @sha256:7169f392c20a9c821827bb16fc300e2bc0952947ca30aaf17295203058e1cd88, "true true".
   # A 0656fcbd imageID = old generation still serving; two pod lines = Recreate not finished.
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}'
   # this is T0 for section 4
   ```

   Expected: ~1-3 min with no endpoints (Recreate), pod `2/2`; the startup probe allows 180 s per container for model load.

3. Run section 4 V1-V6 before leaving the window. Do not do step 6 until they pass.

4. Home Assistant (UI-managed Wyoming entries, not in git): Settings > Devices & services > Wyoming Protocol, the two phonon entries
   must show no "Retrying setup"/"Failed to set up". A reconnect after the pod bounce is expected; if one is stuck, reload that
   entry once (HA UI action, not a cluster change). Do not restart Home Assistant.

5. No same-window follow-ups: no consumer config, secret or OpenClaw change. Do not restart OpenClaw.

6. Security finding (after V1-V6 pass): let the next sweep's security check scan the live 0.8.2 image (or run
   `runbooks/security-check.py` in the sweep context). Then `runbooks/policy-cli.py finding show F-2407abb7`:
   - finding resolved by the scan (image clean of the flagged items) -> nothing to do;
   - residue on the newest tag -> it is now the AR-029 already-newest class by code; do NOT rebuild the image, do NOT pin a base
     layer (CLAUDE.md third-party image rule). Record on the finding: `finding detail F-2407abb7 --plan phonon-tts-0.8.2 --detail-file <f>`.
   - `F-c20da7c9` (version drift) closes on its own once the manifest pin equals the newest tag; if it does not after the next
     sweep, `finding close F-c20da7c9 --commit <merge sha>`.
   Then retire this plan (delete the file in the same commit as any follow-up, or set `status: executed`) per plans/README.md.

## 4. Verification

T0 = Ready transition of the new pod (step 2). Prometheus: `kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 2`
... `kill $PF`. A port-forward does not survive its target pod; re-open it if Prometheus restarted.

- **V1 floor (image actually live, can fail on a Helm rollback):**
  `kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'` must print the `0.8.2@sha256:7169f392...`
  string twice AND `kubectl get helmrelease phonon-tts -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'` = `True`.
  The image string is asserted because the HR reads Ready again after `remediation: rollback` puts 0.8.0 back.
- **V2 thread cap preserved:** re-run the `phonon-thread-cap-live` premise command -> `6 6 6 6`; `phonon-voices-pinned-by-name`
  -> `Anton Juniper`. Fails if the render dropped or changed either.
- **V3 smoke suite on the new pod:** re-run the section 2.6 smoke loop; every line `PASS`, `RESULT: ALL PASS`. Gates (SOP): TTFA
  p95 < 0.5 s, RTF p95 < 0.4, 1200-char chunk < 20 s, no 5xx, `voices <lang> lists Anton/Juniper` (fails if the catalog under
  `/models/voices/voices.jsonl` did not load), `bad voice -> clean 4xx`. A run overlapping the Recreate fails with status 0, which is
  the failure it exists to detect: wait for `2/2 Ready` first. Then, only if no HA voice session is in use (section 6):
  `kubectl exec -i -n ai deploy/openclaw -c app -- python3 - concurrency --seconds 40 --ramps 1,3,5 < runbooks/tests/phonon-tts-smoke.py`
  -> no 5xx; 429s appear only above 4 parallel requests per language (a changed `PTTS_MAX_CONCURRENT_REQUESTS` behaviour shows 429s
  earlier or never).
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
  section 2.6 probes B1, B2, B4, B6 against the new pod, compared to the 2.6 baseline.
  - B2 (en voice-less) must print `OK` x3 with f0 >= 150 on ALL three lines. On 0.8.0 it printed 110.1 / 114.3 / 112.7 (live,
    2026-12-09): this gate FAILS on the old image, which is the proof it can fail. After the bump a voice-less en request must take
    `PTTS_VOICE=Juniper`.
  - B1 (en `Juniper`, positive control) must still print `OK` x3 with f0 150-190; if B1 itself falls outside, the F0 probe is not
    discriminating on this run -> report V5 INCONCLUSIVE (not pass) and do the listening check below.
  - B4 (de voice-less) must print `OK` (status 200, non-silent). F0 cannot separate Anton from the checkpoint voice (both ~124-130
    Hz on 0.8.0), so de is asserted as "accepted and speaks", not as "is Anton"; an HTTP 4xx here would mean 0.8.x now rejects a
    missing voice, which breaks HA `tts.speak`.
  - B6 must still print `BAD ... status=400` (unknown voice -> clean 4xx; guards a server that silently substitutes any name).
  - Attended windows only: listen to one B2 and one B4 WAV (save with `-o` via a one-off curl from the same exec target, or via HA's
    TTS media player) and confirm Juniper/Anton by ear; record the result in the window report.
- **V6 CONTENTS ASSERTION: text normalisation did not regress German digits** - probe B5 re-run: `OK` x3 and every dur >= 4.5 s
  (0.8.0 baseline 5.6-6.5 s; 0.8.2 is expected to read "4,2-3,9" as two decimals with "bis", i.e. equal or longer). A normaliser
  that drops or swallows the numbers shortens the clip below the floor or yields silence (`BAD`). This is a regression floor, not
  proof of correct pronunciation; the ear check in V5 covers that on attended runs.

PASS = V1-V6 green (V5 may be INCONCLUSIVE only together with a recorded ear check). Any FAIL -> section 5.

## 5. Rollback

Stateless service, read-only model volume, no migration, nothing forward-only: a GitOps revert is a complete rollback.

1. `git log --oneline -3 -- kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml` to find the merge commit, then
   `git revert <sha> --no-edit`; `git show --stat HEAD` lists only the helmrelease; `git log -1 --format=%s` is the revert; push in
   its own call.
2. Flux re-applies the 0.8.0 pin; Recreate again (~1-3 min gap). Confirm: both container images contain
   `0.8.0@sha256:0656fcbdc3e47e567a09e98fe9b1971cd86c2d686aadc17230c649c359c88629`, the pod's imageIDs show `0656fcbd`, `2/2`,
   section 2.6 smoke loop ALL PASS, probe B2 back at the baseline (~110-115 Hz), and `phonon_canary_success` 1 for de and en with
   timestamps newer than the revert.
3. Renovate re-opens/keeps a PR for 0.8.2; add a time-boxed deny rule to `runbooks/auto-update-policy.yaml` only if the operator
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
  (pure-Python, runs inside the OpenClaw pod) must not run while an HA voice session is in use; they are short (<1 min each).
- **Shared infra:** `monitoring` only (Prometheus + Pushgateway are the instrument; a same-night kube-prometheus-stack roll blinds
  V4). `longhorn-1.13.0`, `cilium-1.20.5`, `talos-linux-1.14.6` disturb the RWO model-volume attach, the pod network or the node while
  the gates are read. `flux-oci-chart-sources` and `helm-drift-detection` both act on every app-template HelmRelease incl. this one;
  same window = un-attributable failure. All listed in `conflicts_with`.
- **Reciprocity owed (not edited by this planner):** `kube-prometheus-stack-94.5.0` names `phonon-tts-0.8.1` in its `conflicts_with`;
  it should name `phonon-tts-0.8.2` (the superseded file still resolves, so `--validate` stays green either way).
- **Not touched:** no HTTPRoute/Gateway/Authentik/Homepage, no secrets, no Longhorn Volume/PV/PVC change, no consumer config, no doc.
- **Thread cap, voice names and model volume** are unchanged by design; if a reviewer sees any of them in the diff, reject the plan.
- Other `ai`-namespace plans (anythingllm-1.20, mcpo-0.0.22) do not share this pod, Service or volume; no ordering constraint.
