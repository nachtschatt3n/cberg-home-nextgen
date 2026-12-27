---
plan_id: phonon-tts-0.10.1
component: phonon-tts
pr: 784                               # Renovate "update ghcr.io/gradium-ai/ptts-openai-server ( 0.10.0 → 0.10.2 )": OPEN, MERGEABLE,
                                      # 3/3 checks SUCCESS, head 38a91018, only helmrelease.yaml +2 -2 (read 2026-12-27)
kind: image
current: "0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690"
target: "0.10.2@sha256:8231c35fb78e633c7a65a067fcbc041ff27a634c08463784f81255ad6d3b967d"   # plan_id and filename keep 0.10.1 on purpose (re-planned in place)
update_type: patch
risk: low                             # stateless, read-only model mount, 1 replica, git-revert rollback; server code change is a refactor
                                      # plus a config check at load that our config passes; text-reading rules change for English and
                                      # French, plus `--` in every language
est_duration_min: 40                  # pre-checks + baseline 12, merge + Recreate 5, probes 8, canary/SLO to T0+15
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/phonon-tts          # containers.{de,en}.image.tag, two lines
    - deployment/phonon-tts           # Recreate: the one pod (de + en containers) is replaced
    - service/phonon-tts              # unchanged; no endpoints during the Recreate gap
    - pvc/phonon-tts-model            # read only at /models; NOT modified, never delete
    - cronjob/phonon-tts-canary       # read only: its Pushgateway series feed V4/V9
    - deployment/openclaw             # read only: exec target for stdin probes, nothing written
    - pod/phonon-probe-*              # only if openclaw is not Ready: self-deleting probe pod
    - ha-config-entries               # HA API: snapshot + compare; V8 may reload (never restart) any previously loaded entry that has failed
  shared: [monitoring, home-assistant-smarthome, ha-voice-pipeline]
depends_on: []
conflicts_with:                       # window-level conflicts only; ordering overlaps are in touches.shared
  - app-template-5.4.0                # (a) edits the same helmrelease.yaml (chart version line)
  - helm-drift-detection              # (a) new generation on the same HR; its gate reads this Helm upgrade as unexplained
  - flux-oci-chart-sources            # (b) swaps the Flux source layer under this bump and its revert
  - longhorn-1.13.0                   # (b) storage engine swap under the RWO model volume mid-Recreate
  - longhorn-priority-class-critical  # (b) full storage downtime, detaches the model volume
  - cilium-1.20.6                     # (b) CNI roll under the pod-to-pod probes
  - talos-linux-1.14.6                # (b) node reboots reschedule the pod and invalidate T0
  - talos-hardware-watchdog           # (b) reboots a node
  - etcd-timeouts-5000-500            # (b) etcd restarts stall the apiserver during the Recreate
  - talos-power-tuning-ab             # (c) CPU power variants make the V3 speed gates unjudgeable
exclusive: false
security_ref: F-3c5b085f              # detail on the finding record only
capability_change: false              # no env, flag, route, port, voice, language or permission added or removed (diff read, section 1).
                                      # Same requests are accepted; some English and French text and `--` are PRONOUNCED differently.
rollback_class: git-revert
finding_refs: [F-63f67402, F-3c5b085f]  # version drift row 0.10.0 -> 0.10.2; security row answered by this tag
status: draft                         # re-planned 2026-12-27 for 0.10.2; needs a fresh plan review before scheduling
window: null                          # former slot: nightly:2026-12-29 (given up by the re-plan)
premises:
  - id: phonon-live-image-is-0-10-0
    why: "Bump and rollback start from 0.10.0. A 0.10.2 string means Step 0 or another run already applied it: report, do not run."
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'
    expect_exact: "ghcr.io/gradium-ai/ptts-openai-server:0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690 ghcr.io/gradium-ai/ptts-openai-server:0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690"
  - id: phonon-repo-pin-is-0-10-0-twice
    why: "PR #784 edits exactly these two lines."
    run: grep -c "0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml
    expect_exact: "2"
  - id: phonon-hr-ready
    why: "Do not stack a bump on a release that is not Ready."
    run: kubectl get helmrelease phonon-tts -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: phonon-ready-replicas
    why: "The baseline needs a healthy pod."
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: phonon-env-no-legacy-or-asr
    why: "PTTS_MODEL and PTTS_LANG in both containers, no deprecated PTTS_CONFIG/PTTS_REVISION, no PTTS_ASR_MODEL (its loader is the code that was refactored; we do not use it)."
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[*].name}'
    expect_matches: '^(?!.*PTTS_CONFIG)(?!.*PTTS_REVISION)(?!.*PTTS_ASR_MODEL)(?=.*PTTS_LANG.*PTTS_LANG).*PTTS_MODEL .*PTTS_MODEL '
  - id: phonon-thread-cap-live
    why: "Thread cap 6 on both containers is load-bearing for speed (docs/sops/phonon-tts.md)."
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="RAYON_NUM_THREADS")].value}{" "}{.spec.template.spec.containers[*].env[?(@.name=="OMP_NUM_THREADS")].value}'
    expect_exact: "6 6 6 6"
  - id: phonon-strategy-recreate
    why: "One replica on an RWO volume must not surge."
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: phonon-model-volume-healthy
    why: "The Recreate detaches and re-attaches this volume."
    run: kubectl get volume phonon-tts-model -n storage -o jsonpath='{.status.state} {.status.robustness}'
    expect_exact: "attached healthy"
  - id: phonon-voices-pinned-by-name
    why: "All gates assume Anton (de) and Juniper (en)."
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE")].value}'
    expect_exact: "Anton Juniper"
  - id: phonon-voice-catalog-is-local
    why: "The 103-voice count comes from this local catalog."
    run: kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].env[?(@.name=="PTTS_VOICE_CATALOG")].value}'
    expect_exact: "/models/voices/voices.jsonl /models/voices/voices.jsonl"
  - id: phonon-openclaw-voice-is-jette
    why: "V5 gates OpenClaw's voice."
    run: kubectl get deploy openclaw -n ai -o jsonpath='{.spec.template.spec.containers[?(@.name=="app")].env[?(@.name=="OPENCLAW_TTS_VOICE")].value}'
    expect_exact: "Jette"
  - id: phonon-canary-cronjob-not-suspended
    why: "The canary is the V4/V9 instrument."
    run: kubectl get cronjob phonon-tts-canary -n ai -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/phonon-tts.md
  - docs/sops/longhorn-rwo-multi-attach.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-27"
---

# phonon-tts 0.10.0 -> 0.10.2 (ghcr.io/gradium-ai/ptts-openai-server)

## 1. Summary & why held

**Change.** The image tag of both containers (`de`, `en`) in `kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml`. Nothing else.
TTS is down for about 1-3 minutes while the pod is recreated.

**Why held.** The auto-updater reported "release notes could not be read": it derives the project `gradium-ai/ptts-openai-server`
from the image name, and that repository does not exist (404). The project is `gradium-ai/xn-ptts` (section 6).

**Why re-planned.** The plan was written for 0.10.1. Renovate retargeted PR #784 to 0.10.2 on 2026-12-25, so this bump now spans two
releases. The [0.10.1 notes](https://github.com/gradium-ai/xn-ptts/releases/tag/v0.10.1) are complete. The
[0.10.2 notes](https://github.com/gradium-ai/xn-ptts/releases/tag/v0.10.2) are **only a placeholder** (read 2026-12-27: "Release
artifacts are being prepared. Review the release notes before publishing."). For 0.10.2 the evidence is therefore the source diff
`v0.10.1...v0.10.2` (25 commits, 46 files), not a statement by upstream. Pre-check 2.1b reads the notes again.

> **Security driver, detail withheld from this public repo.** Tracked as **F-3c5b085f** (`runbooks/policy-cli.py finding show F-3c5b085f`).

**0.10.0 -> 0.10.1: what the notes and the code say** (32 commits; server and text-rule diffs read 2026-12-24):

| Upstream change | Effect here |
|---|---|
| "**English readings:** the default rules now read ranges, ratios, day-first and ISO dates ..., times on the hour (... `18:00` as `18 hundred`), versions, some abbreviations, units, fractions, `<`/`>` and `#15`"; long digit runs digit by digit (#482, #487) | **Audible** for text read as English: port 8001 / `tts.phonon_en`. The rules are gated on `Lang::En`. |
| "two or more hyphens in a row (`--`) are now read as a pause ... in every language" (#489) | **Audible** in German too. On 0.10.0 the model made sounds for `--`. |
| "the WebSocket and OpenAI servers share their ... startup code. No change in behavior" (#488, #491) | Confirmed in the diff: catalog filter, tracing and request-limit code moved to `ptts-server-common`. No env or flag changed. |
| "`lang` condition" default (#486) | Not used: our `/models/model/config.json` has only the conditioners `num_speakers` and `duration_delta`. |
| `inline_decode` (Rust API), `ptts --file` (CLI) | Not used by the server; `inline_decode` defaults to off. |

Upstream states for 0.10.1 that the default model and voice catalog are unchanged.

**0.10.1 -> 0.10.2: what the code says** (server, loader, synthesis and text-rule diffs read 2026-12-27):

| Upstream change | Effect here |
|---|---|
| Config dimensions and frame timing are checked before the weights open; a bad config now stops the start (#502) | **The one new way to fail at start.** Our live `/models/model/config.json` passes by calculation (read 2026-12-27): both codecs 24000 Hz / 12.5 fps = 1920 samples = 120 x 16 (`mimi`) and 960 x 2 (`speaker_mimi`); 512 / 8 heads = 64, even; `ldim` 32 = `quantizer_dimension` 32; 512 = 512. If this is wrong, the pod never becomes Ready and V1 fails. |
| Checkpoint and voice discovery shared by both servers (#504) | Same language filter, order and log messages. V7, V10 and V11 test it. |
| One decoder output path for streaming (#506) | Runs on every request. Batching, fade, flush and chunk reset are the same in the diff. V3 and V6 test it. |
| French readings: amounts, dates, codes, abbreviations, decades (#508, #512) | Gated on `Lang::Fr`. Audible only for a French voice over Wyoming or `language: fr`. |
| A lone Arabic letter is read as its name (#500) | Gated on `Lang::Ar`. Not used. |
| Graphon speech-to-text checks (#498, #501), C API, wasm, Swift, CI | Not used: no `PTTS_ASR_MODEL`. |

English and German rules do not change in 0.10.2, so the V14 expectations still hold. No env or flag is added, removed or renamed, and
the only new dependency edge in `Cargo.lock` is `safetensors` for `graphon`. There is no model, volume or config migration in either
step.

**Image evidence** (ghcr, 2026-12-27): `0.10.2` and `latest` both resolve to the target digest, which is also the digest in the PR
diff. The amd64 manifest is `sha256:39aecfff64a1b59273d6ac7b731aa518711ceb9a36f1d75866d0c7cd89b31dd4`, created 2026-12-25T10:57Z.
User, entrypoint, ports and env defaults are identical to 0.10.0. The Debian base layer is the one 0.10.1 has, newer than in 0.10.0.
Never pin a `-vulkan` tag.

**Verdict.** Low-risk patch, with the 0.10.2 part judged from source because its notes are missing. The one thing to tell the household: English on-the-hour times now sound like "18 hundred".

**Not touched:** thread cap, voices, model volume, secrets, OpenClaw, Open WebUI, Home Assistant config, and the
Wyoming/Whisper workloads in `home-automation`. Home Assistant is never restarted.

## 2. Pre-checks

Run from the repo root. STOP on any miss.

```bash
export PATH="$PWD/.venv/bin:$HOME/.local/share/mise/shims:$PATH"
.venv/bin/python3 runbooks/plan-premises.py phonon-tts-0.10.1 --require-premises      # all PASS

# 2.1 PR is still exactly this change
gh pr view 784 --json state,mergeable,title,statusCheckRollup,files --jq '{state,mergeable,title,checks:[.statusCheckRollup[].conclusion],files:[.files[]|"\(.path) +\(.additions) -\(.deletions)"]}'
# expect OPEN, MERGEABLE, title "... ( 0.10.0 → 0.10.2 )", every check SUCCESS, only helmrelease.yaml +2 -2
gh pr diff 784 | grep -c -e '^-  *tag: 0.10.0@sha256:9e766cfa8a77ca79e51f62ee40e4c27e70bf34ea2efbc35a847072c86d0d4690$' -e '^+  *tag: 0.10.2@sha256:8231c35fb78e633c7a65a067fcbc041ff27a634c08463784f81255ad6d3b967d$'
# expect 4 (dry-tested 2026-12-27). A newer version in the title = retargeted -> needs_replan, do not edit numbers.

# 2.1b The 0.10.2 notes were a placeholder when this plan was written; read them again
gh api repos/gradium-ai/xn-ptts/releases/tags/v0.10.2 --jq .body
# still "Release artifacts are being prepared..." = known, continue. Real notes = read them: a breaking change, a migration, a
# withdrawn release, or a German/English/server change that section 1 does not list -> STOP. 404 = release withdrawn -> STOP.

# 2.2 The registry still serves the pinned digest
TOKEN=$(curl -s "https://ghcr.io/token?scope=repository:gradium-ai/ptts-openai-server:pull" | python3 -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -sI -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.oci.image.index.v1+json" https://ghcr.io/v2/gradium-ai/ptts-openai-server/manifests/0.10.2 | grep -i docker-content-digest
# expect sha256:8231c35fb78e633c7a65a067fcbc041ff27a634c08463784f81255ad6d3b967d

# 2.3 Nothing in flight
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'; flux get helmreleases -A | awk 'NR==1 || $5 != "True"'   # headers only
kubectl get pods -n ai -l app.kubernetes.io/name=phonon-tts                                                      # one pod, 2/2 Running

# 2.4 SLO is not already burning
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 9090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'avg_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[7d])' 'slo:error_budget_burn_rate:1h{slo="phonon-tts-availability"}'; do
  curl -s --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(r[0]['value'][1] if r else 'EMPTY')"; done
kill $PF 2>/dev/null
# expect >= 0.99, then < 1 (2026-12-24: 0.9997 and 0). EMPTY = V9 would be blind -> STOP.
```

**2.5 Timing (hard gate).** The OpenClaw morning briefing runs at 07:00 Europe/Berlin and synthesises its voice note at about
07:00-07:02 (delivery check 07:25). The 03:30 run is clear of it. The 05:45 nightly RETRY is not: its budget ends at 07:15.
Run this now AND again immediately before the merge in step 1:

```bash
now=$(TZ=Europe/Berlin date +%H%M); [ "$now" -ge 0330 ] && [ "$now" -lt 0615 ] && echo "TIME-GATE PASS $now" || echo "TIME-GATE STOP $now"
```

STOP = do not merge; leave the plan for the next free night. The 06:15 cutoff leaves 45 min for the rollout, V9 at T0+15 min and a
full rollback. No probe, smoke run or optional re-run may start after 06:50. If a gate has FAILED, start the rollback at once; if it
cannot finish by 06:50, still revert and notify the operator that the briefing voice is at risk.

**2.6 Probe files.** Five probes come verbatim from the executed 0.10.0 plan in git history, `reading.py` is new. Everything goes
to `/tmp/phonon0102`; nothing is written to the repo or a pod. `env.sh` is sourced again in every new shell.

```bash
mkdir -p /tmp/phonon0102
git show d4b23deb8^:runbooks/maintenance/plans/phonon-tts-0.10.0.md | python3 -c '
import re,sys
t=sys.stdin.read()
for v,n in (("P","probe"),("A","asr"),("W","wylang"),("V","voices"),("L","lang"),("H","ha")):
    m=re.search(r"cat > \"\$%s\" <<.EOF.\n(.*?)\nEOF\n"%v,t,re.S); open("/tmp/phonon0102/%s.py"%n,"w").write(m.group(1)+"\n"); print(n,m.group(1).count("\n")+1)'
# expect: probe 45, asr 12, wylang 22, voices 12, lang 15, ha 18 (extraction dry-tested 2026-12-24)

cat > /tmp/phonon0102/reading.py <<'EOF'
# reading-probe: per case, RAW text vs the text 0.10.1+ should turn it into, REPS each, on the SAME server.
# READ-NEW  = RAW median within 12 % of NORM median (the server normalises RAW itself: 0.10.1 and later)
# READ-OLD  = RAW differs from NORM (0.10.0). READ-BAD = non-200 / non-WAV / silent: never a pass.
import json, statistics, struct, sys, urllib.request
BASE = {8000: "http://phonon-tts.ai:8000", 8001: "http://phonon-tts.ai:8001"}
if len(sys.argv) == 3: BASE = {8000: sys.argv[1], 8001: sys.argv[2]}
CASES = [("fractions", 8001, "Juniper", "½ ¾ ½ ¾ ½ ¾", "a half three quarters a half three quarters a half three quarters"),
         ("digit-run", 8001, "Juniper", "The code is 48213907 48213907.", "The code is four eight two one three nine zero seven four eight two one three nine zero seven."),
         ("de-hyphens", 8000, "Anton", "Guten Morgen -- das Licht ist an -- alles ist gut.", "Guten Morgen das Licht ist an alles ist gut.")]
def dur(port, voice, text):
    req = urllib.request.Request(BASE[port] + "/v1/audio/speech", data=json.dumps({"model": "x", "input": text, "voice": voice, "response_format": "wav"}).encode(), headers={"Content-Type": "application/json"})
    b = urllib.request.urlopen(req, timeout=60).read()
    if b[:4] != b"RIFF": raise ValueError("not-wav")
    rate = struct.unpack("<I", b[24:28])[0]; pcm = b[b.find(b"data") + 8:]; n = len(pcm) // 2
    s = struct.unpack("<%dh" % n, pcm[:n * 2]); rms = (sum(v * v for v in s) / max(n, 1)) ** 0.5
    if n / rate < 1.0 or rms < 200: raise ValueError("silent dur=%.2f rms=%.0f" % (n / rate, rms))
    return n / rate
for name, port, voice, raw, norm in CASES:
    try:
        r = statistics.median(dur(port, voice, raw) for _ in range(5)); m = statistics.median(dur(port, voice, norm) for _ in range(5))
    except Exception as e:
        print("READ-BAD %s %r" % (name, e)); continue
    print("%s %s raw=%.2f norm=%.2f ratio=%.2f" % ("READ-NEW" if abs(r / m - 1) <= 0.12 else "READ-OLD", name, r, m, r / m))
EOF

cat > /tmp/phonon0102/env.sh <<'EOF'
D=/tmp/phonon0102
IMG=$(kubectl get cronjob phonon-tts-canary -n ai -o jsonpath='{.spec.jobTemplate.spec.template.spec.containers[0].image}')
phrun() {
  if [ "$(kubectl get deploy openclaw -n ai -o jsonpath='{.status.readyReplicas}')" = "1" ]; then
    kubectl exec -i -n ai deploy/openclaw -c app -- "$@"
  else
    echo "phrun: openclaw not Ready -> fallback pod" >&2
    kubectl run "phonon-probe-$RANDOM$RANDOM" -n ai --rm -i --restart=Never --quiet --image="$IMG" --command -- "$@"
  fi
}
probe() { phrun python3 - "$@" < $D/probe.py; }
smoke() { phrun python3 - "$@" < runbooks/tests/phonon-tts-smoke.py; }
startline() { for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c | python3 -c "import re,sys;sys.stdout.write(re.sub(r'\x1b\[[0-9;]*m','',sys.stdin.read()))" | grep -i 'model loaded' | grep -o 'num_voices=[0-9]* default_voice=[^ ]*'; done; }
LONG_DE="Guten Morgen. Heute ist Mittwoch, der sechzehnte Dezember. Draußen sind es drei Grad, später wird es bewölkt und gegen Abend kann es leicht regnen. Im Kalender stehen zwei Termine: um zehn Uhr die Besprechung mit dem Team und um halb vier der Zahnarzt. Die Waschmaschine ist seit zwanzig Minuten fertig und sollte ausgeräumt werden. Im Wohnzimmer ist das Licht noch an, und das Fenster im Bad steht offen. Der Paketdienst hat für heute Nachmittag eine Lieferung angekündigt. Denk bitte daran, die Pflanzen auf dem Balkon zu gießen, bevor es dunkel wird."
EN="Good morning, the kitchen light is on."; DE="Guten Morgen, das Licht in der Küche ist an."
suite() {
  echo B1; probe 8001 Juniper 3 "$EN"; echo B2; probe 8001 NONE 3 "$EN"
  echo B3; probe 8000 Anton 3 "$DE";   echo B4; probe 8000 NONE 3 "$DE"
  echo B5; probe 8000 Anton 3 "Heute zwischen 4,2-3,9 Grad und 1-2,5 mm Regen."
  echo B6; probe 8001 NoSuchVoice 1 "Good morning."
  echo B7; probe 8000 Anton 2 "$LONG_DE"; echo B9; probe 8000 Jette 3 "$DE"
  phrun python3 - < $D/asr.py; phrun python3 - < $D/wylang.py; phrun python3 - < $D/voices.py; phrun python3 - < $D/lang.py
  python3 $D/ha.py; phrun python3 - < $D/reading.py; startline
}
EOF
```

**2.7 Baseline on the 0.10.0 pod.**

```bash
source /tmp/phonon0102/env.sh
for m in functional wyoming; do smoke $m; done                       # RESULT: ALL PASS twice, else STOP
smoke perf --runs 10 | tee $D/perf-base.txt                          # RESULT: ALL PASS
grep -c 'RTF p50=' $D/perf-base.txt                                  # 6
suite 2>&1 | tee $D/suite-base.txt
kubectl top pod -n ai -l app.kubernetes.io/name=phonon-tts --containers
```

Measured on 0.10.0 on 2026-12-24 (through a port-forward; the HA lines were not run and must be captured here):

| Probe | 0.10.0 result |
|---|---|
| B1 Juniper / B2 English without a voice | f0 161-169 / 166-169 |
| B3 Anton / B4 German without a voice | f0 121-127 / 121-131 |
| B5 German numbers | dur 5.84-6.08 |
| B6 unknown voice | `BAD ... status=400` (the probe can print a failure) |
| B7 long German | dur 32.00 / 32.08 |
| B9 Jette (OpenClaw) | f0 200-235 |
| asr | `status=501` on both ports |
| wylang | `port=10401 voices=103 langs=de:14,en:37,es:25,fr:15,pt:12 Anton=['de']`; `port=10402 voices=103 langs=de:13,en:38,es:25,fr:15,pt:12 Juniper=['en']` |
| voices | `n=103` on both; all 13 aliases -> Anton (8000) / Juniper (8001); `health=ok` |
| lang | `xx` 400 `param=language`; `de` 200; `fr`/Coralie 200 |
| **reading** | **`READ-OLD` x3**: fractions ratio 0.61-0.70, digit-run 1.26-1.31, de-hyphens 1.31-1.39 (3 full runs) |
| startline | `num_voices=103 default_voice=Anton` / `... Juniper` |
| memory | de 307Mi, en 357Mi |

STOP if B1 is outside 150-190, if any other line is materially different, if an `ha.py` line is `HATTS BAD`, or if `reading`
prints anything but three `READ-OLD` lines. A runner error (`Error from server`, image pull) is not a phonon failure: re-run
once, then STOP.

**2.8 Home Assistant snapshot.**

```bash
python3 runbooks/lib/ha-integration-gate.py snapshot --out /tmp/phonon0102/ha-snap.json; echo "rc=$?"    # rc=0, else STOP
python3 -c 'import json; s=json.load(open("/tmp/phonon0102/ha-snap.json")); e=sorted(v["state"] for v in s["entries"].values() if v["domain"]=="wyoming" and v["title"]=="Phonon"); w=s["domains"].get("wyoming",{"e":[],"u":[]}); print("PHONON entries=%s tts=%s" % (",".join(e), ",".join(sorted(x for x in w["e"] if x.startswith("tts.phonon_") and x not in w["u"]))))'
# expect `PHONON entries=loaded,loaded tts=tts.phonon_de,tts.phonon_en`, else STOP
```

## 3. Steps

1. Re-run the 2.5 time gate; continue only on `TIME-GATE PASS`. Then merge the PR. Do not hand-edit the tags.

   ```bash
   gh pr merge 784 --squash --subject "fix(container): update ghcr.io/gradium-ai/ptts-openai-server ( 0.10.0 → 0.10.2 )"
   git pull --ff-only origin main || echo "STOP: pull failed, resolve before continuing"
   MERGE_SHA=$(gh pr view 784 --json mergeCommit --jq .mergeCommit.oid); echo "$MERGE_SHA" > /tmp/phonon0102/merge-sha; git show --stat --format=%s "$MERGE_SHA"   # only helmrelease.yaml
   grep -c "0.10.2@sha256:8231c35fb78e633c7a65a067fcbc041ff27a634c08463784f81255ad6d3b967d" kubernetes/apps/ai/phonon-tts/app/helmrelease.yaml   # 2
   ```

   If the PR cannot merge, STOP and report. Do not work around it at night.

2. Let the Flux webhook reconcile. Wait for the new generation first, because `rollout status` right after a push passes on the
   old one:

   ```bash
   for i in $(seq 1 60); do kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}' | grep -q '0.10.2@sha256:8231c35f' && break; sleep 10; done
   kubectl get deploy phonon-tts -n ai -o jsonpath='{.spec.template.spec.containers[*].image}'; echo
   # still 0.10.0 after 10 min = Flux did not apply: report it; this is not a V1 FAIL
   kubectl rollout status deploy/phonon-tts -n ai --timeout=10m
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].imageID}{" "}{.status.containerStatuses[*].ready}{"\n"}{end}'
   # one line, both imageIDs end in @sha256:8231c35fb78e..., "true true"
   kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{.items[0].status.conditions[?(@.type=="Ready")].lastTransitionTime}'   # = T0
   ```

   A container that restarts instead of becoming Ready: read `kubectl logs deploy/phonon-tts -n ai -c de --previous`. A line naming
   `flow_lm`, `mimi` or `speaker_mimi` is the new 0.10.2 config check refusing our model: V1 FAIL -> section 5.

   Stuck in `ContainerCreating` with a volume-attach event = storage, not the image. Do NOT revert, since the revert needs the
   same attach. Follow docs/sops/longhorn-rwo-multi-attach.md and report. Never delete `phonon-tts-model`.

3. Run section 4 in this order: V1, V8, V2-V7, V10-V13, then V4 at T0+10 min and V9 at T0+15 min.

4. After PASS: `F-63f67402` and `F-3c5b085f` close on the next sweep; check both (else `runbooks/policy-cli.py finding close F-63f67402 --commit <merge sha>`).
   Put the pronunciation change in the morning report, then retire this file per plans/README.md.

## 4. Verification

`source /tmp/phonon0102/env.sh`, then `suite 2>&1 | tee $D/suite-new.txt` after V1 and V8.

- **V1 image is live.** The deployment's two images are the `target` string, and HelmRelease Ready is `True`. Helm's own rollback
  also ends Ready, so the image string is the gate. First FAIL after the step 2 loop has matched once -> section 5.
- **V2 config preserved.** Re-run by hand the commands of premises `phonon-thread-cap-live`, `phonon-voices-pinned-by-name`,
  `phonon-env-no-legacy-or-asr` and `phonon-voice-catalog-is-local`: same results. **V2b:** `asr` prints `status=501` on both ports.
- **V3 smoke and speed.** `smoke functional`, `smoke wyoming` and `smoke perf --runs 10 | tee $D/perf-new.txt` each print
  `RESULT: ALL PASS` (TTFA p95 < 0.5 s, RTF p95 < 0.4, 1200 characters < 20 s). Then each RTF must be at most 1.5x its baseline:

```bash
python3 -c 'import re,sys
rows=lambda f: {(a,b):float(c) for a,b,c in re.findall(r"^(de|en) (short|mid|long) .*RTF p50=([0-9.]+)", open(f).read(), re.M)}
b,n=rows(sys.argv[1]),rows(sys.argv[2]); bad=[k for k in b if k not in n or n[k]>1.5*b[k]]
print("RTF-GATE", "PASS" if len(b)==6 and not bad else "FAIL", "rows=%d/%d"%(len(n),len(b)), bad)' /tmp/phonon0102/perf-base.txt /tmp/phonon0102/perf-new.txt
# expect RTF-GATE PASS rows=6/6 []. A FAIL here alone: re-run perf once (node noise), then it counts.
```

  The concurrency ramp is skipped: no concurrency code changed.
- **V4 canary, at T0+10 min.** Both languages succeed with a run newer than T0. The Pushgateway keeps the last push, so a success
  without the timestamp check can be stale.
  CONTROL: metric phonon_canary_success - 1 for de and en, exactly 2 series (no result = blind = FAIL).
  CONTROL: metric phonon_canary_last_run_timestamp_seconds - later than T0 for both.
  CONTROL: metric phonon_canary_rtf - below 0.4 for both (2026-12-24: 0.25 / 0.20).
  CONTROL: metric phonon_canary_ttfa_seconds - below 0.5 for both (2026-12-24: 0.16 / 0.09).
  CONTROL: alertname PhononTTSPodNotReady - not firing.
  CONTROL: alertname PhononTTSPodCrashLooping - not firing.
  CONTROL: alertname PhononTTSCanaryFailing - not firing, not pending.
  CONTROL: alertname PhononTTSCanaryAbsent - not firing.
  CONTROL: alertname PhononTTSSlow - not firing.
- **V5 voices unchanged.** B1-B4 and B9 all `OK`. Median f0 against the 2.7 median: B1-B4 within 15 Hz, B9 within 35 Hz (Jette
  varies more). B1 and B2 both stay in 150-190, which proves the voice-less default is still Juniper. B6 still prints `status=400`.
  A median outside its band: re-run that probe once, then it is a FAIL.
- **V6 no cut-off audio, German numbers intact.** B7 twice `OK`, each within 0.8x-1.25x of the baseline mean. B5 three times `OK`,
  each >= 4.5 s.
- **V7 all voices loaded.** `startline` prints exactly `num_voices=103 default_voice=Anton` and `num_voices=103 default_voice=Juniper`.
  This is the direct check of the catalog loader, refactored in both releases: a language-filter mistake lowers the count. Then:

  ```bash
  BAD='made for another model|failed to load additional voice|some voices failed to load|skipping voice embedding|failed to fetch catalog voice'
  # known-bad control: the five upstream messages (unchanged in v0.10.2) must all match -> 5
  printf '%s\n' 'voice was made for another model: it was encoded by' 'failed to load additional voice embedding' 'Some voices failed to load, so speaking in' 'skipping voice embedding' 'failed to fetch catalog voice' | grep -E -i -c "$BAD"
  for c in de en; do kubectl logs deploy/phonon-tts -n ai -c $c > /tmp/phonon0102/log-$c.txt; echo "$c seen=$(grep -c 'voice embedding model_ext from metadata' /tmp/phonon0102/log-$c.txt) bad=$(grep -E -i -c "$BAD" /tmp/phonon0102/log-$c.txt)"; done
  # expect 5, then `de seen=103 bad=0` and `en seen=103 bad=0` (measured on 0.10.0, 2026-12-24).
  # control != 5 or seen=0 = the check is blind = FAIL. bad > 0 = FAIL.
  ```
- **V8 Home Assistant link, right after V1.**

  ```bash
  python3 runbooks/lib/ha-integration-gate.py compare --snapshot /tmp/phonon0102/ha-snap.json --settle 120 --json > /tmp/phonon0102/ha.out; echo "rc=$?"
  python3 -c 'import json; r=json.loads(open("/tmp/phonon0102/ha.out").readline())["regressions"]; p=[x for x in r if x[1]=="wyoming" and (x[2]=="Phonon" or x[2].startswith("tts.phonon_"))]; print("PHONON_ROWS=%d OTHER_ROWS=%d" % (len(p), len(r)-len(p)))'
  ```

  rc=0 PASS. rc=1 with PHONON_ROWS>=1 FAIL. rc=1 with PHONON_ROWS=0 PASS, report the rows. rc=2 (HA unreadable): notify, not a
  PASS, and no rollback on an unknown.
- **V10 Wyoming.** The two `wylang` lines equal the 2.7 table exactly.
- **V11 HTTP voices.** The two `voices` lines equal the baseline: n=103, aliases unchanged, `health=ok`.
- **V12 language field and HA end to end.** The `lang` status codes equal the baseline. At least 60 s after T0, `python3 $D/ha.py`
  prints three `HATTS OK` lines.
- **V13 memory, at T0+10 min.** `kubectl top pod ... --containers`: de and en below 1200Mi each (limit 1536Mi), and no `OOMKilled`
  in `lastState`:
  `kubectl get pod -n ai -l app.kubernetes.io/name=phonon-tts -o jsonpath='{range .items[0].status.containerStatuses[*]}{.name} restarts={.restartCount} last={.lastState.terminated.reason}{"\n"}{end}'`
  (de and en, restarts=0, last= empty).
  CONTROL: metric container_memory_working_set_bytes - de and en below 1200Mi.
  CONTROL: metric kube_pod_container_status_restarts_total - 0 for the new pod.
- **V14 CONTENTS ASSERTION: the reading rules added in 0.10.1 are really running** - measured by `reading.py`, compared to the same
  server speaking the already-expanded text. Expect three `READ-NEW` lines (`fractions`, `digit-run`, `de-hyphens`). 0.10.0 printed
  `READ-OLD` for all three in three runs, so the old image fails this gate. The PASS side is derived from upstream's unit tests,
  not measured, because no 0.10.1 or 0.10.2 server has run here.
  `READ-BAD` -> FAIL. `READ-OLD` with V1 green: re-run once. If one or more lines stay `READ-OLD` while every other gate is green,
  record it as a wrong plan expectation and report it. Do NOT roll back: speech works and only a pronunciation differs.
- **V9 SLO, at T0+15 min.** With the 2.4 port-forward: `min_over_time(slo:sli_ratio{slo="phonon-tts-availability"}[10m])` = 1 and
  the 7-day average >= 0.99. EMPTY = blind = FAIL.
  CONTROL: metric slo:sli_ratio - as above.
  CONTROL: alertname SloSliAbsent - not firing.
  CONTROL: alertname SloErrorBudgetBurnRateFast - not firing for slo phonon-tts-availability.

PASS = V1-V13 green and V14 recorded. A FAIL in V1-V13 -> section 5.

## 5. Rollback

Stateless service and a read-only model volume, so a revert is complete. Target: 0.10.0.

1. `git revert --no-edit "$(cat /tmp/phonon0102/merge-sha)"`; `git show --stat HEAD` lists only the helmrelease; push. Note the time.
2. Wait as in step 2 for `0.10.0@sha256:9e766cfa`, one pod `true true`.
3. Confirm: `smoke functional` and `smoke wyoming` ALL PASS; `reading` prints three `READ-OLD` lines; `startline` shows 103/Anton and
   103/Juniper; the canary succeeds for de and en with timestamps after the revert; V8 against the same snapshot has PHONON_ROWS=0.
   If PHONON_ROWS>=1 after the revert, escalate. Never restart HA and never roll back a second time.
4. Record the failed gate on `F-63f67402` (`policy-cli.py finding detail`). To stop Step 0 re-applying the bump, add a time-boxed
   deny rule for this version in `runbooks/auto-update-policy.yaml`.
5. A crash loop on a missing checkpoint is the volume, not the image: docs/sops/phonon-tts.md section 4. A crash loop on a config
   dimension or `frame_rate` message is the image (0.10.2 check): revert.

## 6. Interference notes

- **Execution class: AUTO-NIGHT, pre-approved after review** (SD-10: risk low, no capability change, git-revert, no reboot, no
  storage/DNS/CNI/gateway/Flux token in `touches.shared`). No operator GO needed. 40 min fits the 70-min nightly budget.
- **Slot: none.** Former slot nightly:2026-12-29, given up by the re-plan of 2026-12-27. Reschedule after a fresh review; it needs 40 of
  the 70 nightly minutes.
- **Step 0 may get there first.** Once the notes lookup works, #784 may count as an ordinary safe patch and Step 0 can merge it in the same
  window. Premise `phonon-live-image-is-0-10-0` then fails, which means "already applied", not a problem.
- **Repo correction (separate change, not in this plan):** add `'ghcr.io/gradium-ai/ptts-openai-server': ('gradium-ai', 'xn-ptts')`
  to `IMAGE_RELEASE_NOTES_PROJECTS` in `runbooks/check-all-versions.py`. Without it every future Phonon patch is held for the same
  false reason. The table's seeding rule is met: release `v0.10.1` resolves there. The 0.10.2 notes stay a
  placeholder until upstream writes them, so for this version the lookup alone proves nothing.
- **Consumers lose TTS for 1-3 min:** OpenClaw `say`, Open WebUI read-aloud, HA announcements. Tell the OpenClaw owner only if this
  runs outside the night.
- **Ordering, not conflicts:** a kube-prometheus-stack roll blinds V4/V9, and a `voice-support` or Home Assistant restart confounds
  V8/V12. Finish and verify one before starting the other.
