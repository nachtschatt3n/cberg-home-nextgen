---
plan_id: searxng-2026.12.29
component: searxng
pr: 749                               # Renovate, OPEN, but it offers an EARLIER build of the same day (7ec38c4a1). Do NOT merge it (section 3)
kind: image
current: "2026.12.12-24d2ed53d@sha256:2c7656ab9a5f6d50783c9345174d126c070de859ac784045b603b90db7effcd0"
target: "2026.12.29-66aa12c6f@sha256:98cd9865379b7e9140baffe5f2f6682a707ace5360c1f8dc4b47ae94f3790fa8"
update_type: patch
risk: low                             # stateless (emptyDir + read-only ConfigMap), 1 replica, internal only, exact git-revert rollback
est_duration_min: 30                  # pre-checks 4, commit + reconcile + pull + Recreate 6, V1-V3 3, wait for the next canary run up to 17
needs_reboot: false
touches:
  namespaces: [ai]
  resources:
    - helmrelease/searxng             # values.controllers.searxng.containers.app.image.tag, one line
    - deployment/searxng              # Recreate: OpenClaw web_search has no backend for about 1-2 minutes
    - cronjob/searxng-canary          # read only: its next run is a gate
  shared: [monitoring]                # section 4 reads Prometheus (Pushgateway series). No Gateway, Authentik or storage change
depends_on: []
conflicts_with:
  - app-template-5.4.0                # why: edits the same HelmRelease (chart version)
  - helm-drift-detection              # why: writes a new field to the same HelmRelease; its gate needs no other Helm upgrade
  - flux-reconciler-impersonation     # why: swaps the helm-controller identity under this release's upgrade and rollback
  - talos-linux-1.14.6                # why: rolls the nodes, evicts the pod under the canary gate
  - cilium-1.20.6                     # why: swaps the CNI that enforces networkpolicy/searxng and carries all engine egress
exclusive: false
security_ref: null
capability_change: false              # same engines, settings, API and exposure; upstream's new engines are not in our keep_only list
rollback_class: git-revert            # no persistent data: cache and /tmp are emptyDir
finding_refs: [F-68eef553]            # version-drift row for exactly this target
status: draft
window: null
premises:
  - id: searxng-live-image
    why: "Bump and rollback both start from this image. The target string here means it is already applied: report, do not run."
    run: kubectl get deploy searxng -n ai -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "docker.io/searxng/searxng:2026.12.12-24d2ed53d@sha256:2c7656ab9a5f6d50783c9345174d126c070de859ac784045b603b90db7effcd0"
  - id: searxng-repo-pin
    why: "Step 1 replaces exactly this line. 0 means the pin moved, for example because PR 749 was merged."
    run: git show origin/main:kubernetes/apps/ai/searxng/app/helmrelease.yaml | grep -c "tag. 2026.12.12-24d2ed53d@sha256:2c7656ab9a5f6d50783c9345174d126c070de859ac784045b603b90db7effcd0"
    expect_exact: "1"
  - id: searxng-hr-ready
    why: "A release that already fails makes a later failure unattributable."
    run: kubectl get helmrelease searxng -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: searxng-ready-replicas
    why: "The baseline needs a healthy pod. Empty output (none ready) also fails."
    run: kubectl get deploy searxng -n ai -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: searxng-engine-set
    why: "Section 1.3 checked these five engines against the target. Another live set means that check must be repeated."
    run: kubectl get configmap searxng-settings -n ai -o jsonpath='{.data.settings\.yml}' | grep -A6 "keep_only" | grep "^ *- " | tr -d ' \n'
    expect_exact: "-bing-googlecse-yahoo-wikipedia-wikidata"
  - id: searxng-limiter-off
    why: "The bot-detection change in this range acts only with limiter or public_instance on. Both must be false, else OpenClaw can get a redirect."
    run: kubectl get configmap searxng-settings -n ai -o jsonpath='{.data.settings\.yml}' | grep -c -e "^  limiter. false$" -e "^  public_instance. false$"
    expect_exact: "2"
  - id: searxng-canary-active
    why: "V4 waits for a canary run. A suspended CronJob would make that gate impossible."
    run: kubectl get cronjob searxng-canary -n ai -o jsonpath='{.spec.suspend}'
    expect_exact: "false"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/openclaw-config.md
generated: "2027-01-01"
---

# SearXNG 2026.12.12-24d2ed53d -> 2026.12.29-66aa12c6f

## 1. Summary and why held

SearXNG is the internal search backend for OpenClaw's `web_search`. It has no HTTPRoute and no PVC.

Held as `breaking-unverified`: upstream publishes no releases, only date+commit tags, so the engine had no notes to read. The commit range was
read instead. **Nothing in it breaks our setup; the hold is a false positive.**

### 1.1 The target

- Both tags exist on Docker Hub. The index digests in the frontmatter were read from the registry on 2027-01-01.
- The image label `org.opencontainers.image.revision` is `66aa12c6f5fa...`, so the image is built from the commit that was reviewed.
- Entrypoint, environment, volumes, port and working directory are the same in both image configs, except the version string. Nothing under
  `container/` changed.

### 1.2 The commit range (28 commits, `24d2ed53d...66aa12c6f`)

| Change | Effect here |
|---|---|
| `f1f69fe65` yahoo: no exception when a result has no description | Good: yahoo is one of our engines |
| `2396f9f9c`, `06c57d66c`: curl_cffi 0.17.0 -> 0.17.1, pyyaml 6.0.5, markdown-it-py 4.4.0 | curl_cffi makes every engine request, see 1.4 |
| `3d7dbb6a3` **removes the `command` engine** | The only removal. We do not use it |
| `f37dc91c1` stricter `Sec-Fetch` bot check (reverts an older relaxation) | None: installed only with `limiter` or `public_instance`, both `false` |
| `bb5d8579f` cache table names without `-` and `.` | None: "google cse" becomes `eng_google_cse` before and after; the cache is an emptyDir |
| New engines `parallelapi`, `yioop`, `ibou` (inactive); `keenable` no longer inactive | None: `keep_only` drops every engine that we do not list |
| `8394d4f5b` number formatting helpers | None: our five engines do not use them |
| Other engines (seznam, tiger, wttr, exaapi, torch), data files, docs, CI | None |

No change to the settings schema (`settings_defaults.py`, `settings_loader.py`), `webapp.py` or `limiter.py`.

### 1.3 Our settings match the target

`0d9e9286c` (2026-12-30) replaced `brave` with `google cse`. At the target commit `searx/settings.yml` still defines all five names:
`bing`, `google cse` (module `google_cse`), `yahoo`, `wikipedia`, `wikidata`. Only `yahoo.py` changed among their modules.

Tested on the Mac mini on 2027-01-01: target source, target `requirements.txt`, and our live `settings.yml` from git. Result: exactly these five
engines enabled, wikidata timeout 7.0 and the others 4.0, `/healthz` OK, `format=json` HTTP 200. One query for "Berlin" gave 31 results from all
five engines and no unresponsive engine. The old source gave the same counts and the same JSON keys, so the OpenClaw plugin sees the same format.
Limit of this test: macOS and Python 3.13, not the real image (Python 3.14). Section 4 covers that.

### 1.4 The remaining risk

A search engine can start to block us because the HTTP client library changed its fingerprint. SearXNG then still answers HTTP 200, with fewer or
no results, and the pod stays Ready. So section 4 checks each engine by name, not only the pod.

Baseline, last 24 h before this plan: canary success 100 %, minimum 29 results; bing, google cse, yahoo and wikipedia answered 100 % of the runs,
**wikidata 98 %** (slow upstream, known). wikidata is therefore reported but is not a reason to roll back.

## 2. Pre-checks

Run from the repo root. STOP if one fails.

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py searxng-2026.12.29 --require-premises` prints PASS.
2. No local change: `git status --short -- kubernetes/apps/ai/searxng` prints nothing.
3. Write the gate script and run it against the OLD version. It must print `GATE_OK`. If it fails now, search is already degraded: STOP.
```bash
cat > /tmp/searxng-gate.py <<'E'
import json, sys, time, urllib.request as u
want = sys.argv[1]
B = "http://127.0.0.1:8080"
need = {"bing", "google cse", "yahoo", "wikipedia"}
cfg = json.load(u.urlopen(B + "/config", timeout=10))
on = {e["name"] for e in cfg["engines"] if e["enabled"]}
bad = []
if cfg["version"] != want: bad.append("version " + cfg["version"])
if on != need | {"wikidata"}: bad.append("enabled engines %s" % sorted(on))
seen, best = set(), 0
for i in range(3):
    if i: time.sleep(60)
    d = json.load(u.urlopen(B + "/search?q=Berlin&format=json", timeout=30))
    for r in d["results"] + d["infoboxes"]:
        seen |= set(r.get("engines") or [r.get("engine")])
    best = max(best, len(d["results"]))
    print("try", i + 1, "results", len(d["results"]), "engines", sorted(seen), "unresponsive", d["unresponsive_engines"])
    if need <= seen and best >= 10: break
if best < 10: bad.append("results %d" % best)
if need - seen: bad.append("silent %s" % sorted(need - seen))
if "wikidata" not in seen: print("NOTE wikidata silent (not a gate)")
print("GATE_OK" if not bad else "GATE_FAIL %s" % bad)
E
kubectl exec -i -n ai deploy/searxng -c app -- python - 2026.12.12+24d2ed53d < /tmp/searxng-gate.py
```

## 3. Steps

**Do not merge PR #749.** It pins `2026.12.29-7ec38c4a1`, an earlier build of the same day. Edit the pin directly. Renovate compares only the date
part of the tag, so it should close the PR by itself after the push. Report it if it is still open on the next day.

1. Edit the pin. The command must print one removed and one added line:
```bash
F=kubernetes/apps/ai/searxng/app/helmrelease.yaml
sed -i '' 's|tag: 2026.12.12-24d2ed53d@sha256:2c7656ab9a5f6d50783c9345174d126c070de859ac784045b603b90db7effcd0|tag: 2026.12.29-66aa12c6f@sha256:98cd9865379b7e9140baffe5f2f6682a707ace5360c1f8dc4b47ae94f3790fa8|' "$F"
git diff -U0 -- "$F" | grep '^[-+] '
```
   Dry-tested on a copy (macOS sed):
```
-              tag: 2026.12.12-24d2ed53d@sha256:2c7656ab9a5f6d50783c9345174d126c070de859ac784045b603b90db7effcd0
+              tag: 2026.12.29-66aa12c6f@sha256:98cd9865379b7e9140baffe5f2f6682a707ace5360c1f8dc4b47ae94f3790fa8
```
2. Commit and push. Flux applies it.
```bash
git commit --only "$F" -m 'fix(searxng): 2026.12.12 -> 2026.12.29-66aa12c6f (plan searxng-2026.12.29)'
git log -1 --format=%s && git show --stat HEAD      # must be this subject and only this file
git push
```

## 4. Verification

V1. The new image runs. Must print `V1_OK` within 10 minutes. An old or failing pod ends in `V1_FAIL`:
```bash
WANT=docker.io/searxng/searxng:2026.12.29-66aa12c6f@sha256:98cd9865379b7e9140baffe5f2f6682a707ace5360c1f8dc4b47ae94f3790fa8
ok=0; for i in $(seq 1 60); do
  S=$(kubectl get pod -n ai -l app.kubernetes.io/name=searxng,app.kubernetes.io/controller=searxng -o jsonpath='{range .items[*]}{.spec.containers[0].image} {.status.containerStatuses[0].ready}{"\n"}{end}')
  [ "$S" = "$WANT true" ] && { ok=1; date +%s > /tmp/searxng-ready-at; break; }; sleep 10; done
[ $ok = 1 ] && echo V1_OK || echo "V1_FAIL $S"
```

V2. `kubectl get helmrelease searxng -n ai -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'` prints `True`, and the live image is
still the target. (A Helm rollback also ends in a healthy pod, but with the OLD image; V3 then fails on the version.)

V3. Search works in the new version. Must print `GATE_OK`. It fails on a wrong version, a changed engine list, fewer than 10 results, or a silent
bing, google cse, yahoo or wikipedia after three tries:
```bash
kubectl exec -i -n ai deploy/searxng -c app -- python - 2026.12.29+66aa12c6f < /tmp/searxng-gate.py
```

V4. The canary reaches the service over the pod network and the NetworkPolicy, as OpenClaw does. It runs at minutes 7, 22, 37 and 52. Must print
`V4_OK`; only a run that started after V1 counts, so old data gives `V4_FAIL`:
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19097:9090 >/dev/null 2>&1 & PF=$!
sleep 3
python3 - <<'E'
import json, time, urllib.parse, urllib.request
t0 = int(open("/tmp/searxng-ready-at").read())
def q(x):
    r = urllib.request.urlopen("http://localhost:19097/api/v1/query?" + urllib.parse.urlencode({"query": x}), timeout=10)
    return {s["metric"].get("engine", ""): float(s["value"][1]) for s in json.load(r)["data"]["result"]}
end, out = time.time() + 1080, "V4_FAIL no canary run after the roll"
while time.time() < end:
    try:
        if q('searxng_canary_last_run_timestamp_seconds{job="searxng-canary"}').get("", 0) > t0 + 30:
            n = q('searxng_canary_results{job="searxng-canary"}').get("", 0)
            e = q('searxng_canary_engine_answered{job="searxng-canary"}')
            out = ("V4_OK" if n >= 10 else "V4_FAIL") + " results %d engines %s" % (n, e)
            break
    except OSError as x:
        out = "V4_FAIL prometheus not readable: %r" % x
    time.sleep(20)
print(out)
E
kill $PF 2>/dev/null
```

CONTENTS ASSERTION: real search results from each web engine — measured by V3 in the new pod, compared to the 29-31 results and the engine list of section 1.4.
CONTROL: metric searxng_canary_last_run_timestamp_seconds — V4: a run that is newer than the roll
CONTROL: metric searxng_canary_results — V4: 10 or more (24 h minimum before the change: 29)
CONTROL: metric searxng_canary_engine_answered — V4: printed per engine; V3 is the per-engine gate
CONTROL: alertname SearXNGNoResults — not firing
CONTROL: alertname SearXNGEngineSilent — not firing for a new engine on the next day (it needs 6 h, so it is a follow-up, not a window gate)

## 5. Rollback

Trigger: V1, V2, V3 or V4 fails. One exception: if V4 reports only that Prometheus is not readable, repeat V4 first.

```bash
C=$(git log -1 --format=%H --grep='plan searxng-2026.12.29' -- kubernetes/apps/ai/searxng/app/helmrelease.yaml)
git revert --no-edit "$C" && git show --stat HEAD && git push
```
Then run V1 with `WANT` set to the `current` image from the frontmatter, and V3 with `2026.12.12+24d2ed53d`. Both must pass. There is no data to
restore. If V3 still reports the same silent engine on the old version, the cause is the search engine and not this update: report it, and follow
`docs/sops/openclaw-config.md` section 4a.

If the rollback ran, set this plan to `blocked` with the gate output, so that the same build is not tried again.

## 6. Interference notes

- OpenClaw `web_search` fails for about 1-2 minutes (Recreate plus an image pull of about 104 MB). OpenClaw itself does not restart. Avoid the time
  of an OpenClaw search cron.
- V3 sends one to three queries to the real search engines. Do not loop it: too many queries cause the blocks that it looks for.
- Run it after any `kube-prometheus-stack` change in the same window has finished, because V4 reads Prometheus.
- Upstream builds several images per day. A newer tag is not a reason to change this plan. A target after 2026-12-29 needs its own review of the
  commit range, and from 2027.1.x Renovate labels it as a major because of the year.
