---
plan_id: prometheus-blackbox-exporter-12.2.0
component: prometheus-blackbox-exporter
pr: 796                               # chart 13.0.1, OPEN, MERGEABLE, 3/3 checks green (read 2026-12-30). PR 690 (12.2.0) is the held one
                                      # and becomes obsolete with this merge (section 1.1)
kind: chart
current: "12.0.0"
target: "13.0.1 (passes over the held 12.2.0; same app v0.30.0)"   # both versions named on purpose: the held row is 12.2.0
update_type: major                    # by chart number only. The two changes in 13.x render to nothing here (section 1.1)
risk: low                             # stateless, 1 replica, RollingUpdate with maxUnavailable 0, exact git-revert rollback;
                                      # v0.30.0 was run against our real config and targets before this plan was written (section 1.3)
est_duration_min: 20                  # pre-checks 4, merge + reconcile + roll 5, settle 5, gates 4, margin 2. A rollback adds about 10
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:
    - kubernetes/apps/monitoring/prometheus-blackbox-exporter/app/helmrelease.yaml   # one line
    - helmrelease/prometheus-blackbox-exporter
    - deployment/prometheus-blackbox-exporter      # image v0.29.1 -> v0.30.0, the only pod that rolls
    - "labels only: serviceaccount, configmap, service and servicemonitor of the same name"
  shared: [monitoring]                # source of probe_success, which two SLOs and several alerts read; section 4 reads Prometheus
depends_on: []
conflicts_with:                       # window-level conflicts only; everything else is run order (section 6)
  - helm-drift-detection              # why: edits this same HelmRelease, and its gate requires that no other Helm upgrade runs
  - kube-prometheus-stack-96.11.0     # why: restarts Prometheus, the instrument of G3 to G5; they cannot be judged during or just after it
  - etcd-timeouts-5000-500            # why: restarts etcd on all control-plane nodes under this Helm upgrade and its gates
exclusive: false
security_ref: F-2cf643db              # detail on the finding record only
capability_change: false              # same config, modules, probes, port, Service and permissions; one extra metric on TLS probes
rollback_class: git-revert            # no volume, database, CRD or other forward-only step
finding_refs: [F-b7b896a4, F-2cf643db]  # version row (12.0.0 -> 12.2.0) and security row of the running image
status: draft
window: null
premises:
  - id: helmrelease-pinned-12.0.0
    why: "Bump and rollback both start from 12.0.0. 12.2.0 or 13.0.1 here means it is already applied: report, do not run."
    run: kubectl get helmrelease prometheus-blackbox-exporter -n monitoring -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "12.0.0"
  - id: git-pin-12.0.0
    why: "PR 796 edits exactly this line."
    run: "grep -c '^      version: 12.0.0$' kubernetes/apps/monitoring/prometheus-blackbox-exporter/app/helmrelease.yaml"
    expect_exact: "1"
  - id: values-unchanged-since-render
    why: "The renders and the local test in section 1 used this revision of the values. A later commit makes them stale: redo both."
    run: git log -1 --format=%h -- kubernetes/apps/monitoring/prometheus-blackbox-exporter/app/helmrelease.yaml
    expect_exact: "6f5713035"
  - id: helmrelease-ready
    why: "Never start from a failing or rolling-back release."
    run: kubectl get helmrelease prometheus-blackbox-exporter -n monitoring -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: live-image-0.29.1
    why: "G1 asserts v0.30.0 afterwards, so it must read v0.29.1 now or that gate cannot fail."
    run: kubectl get deploy prometheus-blackbox-exporter -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "quay.io/prometheus/blackbox-exporter:v0.29.1"
  - id: exporter-ready
    why: "The baseline needs a healthy pod. Empty output (none ready) also fails."
    run: kubectl get deploy prometheus-blackbox-exporter -n monitoring -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: chart-13-changes-inert
    why: >-
      Chart 13 changes only the names of `route` entries and the honorTimestamps value of `serviceMonitor.targets` entries. We use
      neither key. A count above 0 means somebody added one: re-read section 1.1 first.
    run: grep -c -e '^ *route:' -e '^ *targets:' -e '^ *honorTimestamps:' kubernetes/apps/monitoring/prometheus-blackbox-exporter/app/helmrelease.yaml
    expect_exact: "0"
  - id: four-live-modules
    why: "G2 compares against these 4 modules. 5 would mean the permissive chart default http_2xx is back."
    run: kubectl get cm prometheus-blackbox-exporter -n monitoring -o jsonpath='{.data.blackbox\.yaml}' | grep -c -E '^  [a-z0-9_]+:$'
    expect_exact: "4"
  - id: ten-probes
    why: "G3 expects 10 probe_success series, one per Probe object."
    run: kubectl get probe -n monitoring -o name | wc -l
    expect_matches: '^10$'
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/monitoring.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-30"
---

# prometheus-blackbox-exporter chart 12.0.0 -> 13.0.1 (blackbox_exporter v0.29.1 -> v0.30.0)

## 1. Summary & why held

The blackbox exporter runs our 10 synthetic probes: 2 DNS, 4 HTTPS and 4 TCP. It is the only source of `probe_success` for the
`internal-dns-resolution` SLO, the routing SLO and the DNS, ingress, vaultwarden and voice-device alerts. If it breaks, that
signal goes silent or, worse, wrong.

**Why it was held.** Gate `structural-unverified`: the chart moves the app to v0.30.0 and the engine had not read the app's own
release notes. The ledger (4 green, 1 revert in 90 days) could not cover for that. Both points are settled here: the notes and
source diff in section 1.2, the revert in section 1.4. No breaking change was found for our configuration.

> **Security driver: detail withheld from this public repo.**
> Tracked as **F-2cf643db**. Detail lives on the finding record: `runbooks/policy-cli.py finding show F-2cf643db`.
> See `docs/sops/vulnerability-disclosure.md` before adding any vulnerability detail here.

### 1.1 Go straight to 13.0.1, not 12.2.0

12.2.0 would work, but it is not the better stop. Rendered with our live values (`helm template`, OCI charts):

| Step | Rendered difference |
|---|---|
| 12.0.0 -> 12.2.0 | image v0.29.1 -> v0.30.0, plus version labels |
| 12.2.0 -> 13.0.1 | the `helm.sh/chart` label on 5 objects. The pod template is identical, so no pod would restart |

- **13.0.0** (the reason for the major): each entry under `route` gets its own object name. We set no `route`.
- **13.0.1**: `honorTimestamps: false` on a `serviceMonitor.targets` entry is respected. We use `Probe` objects, not `targets`.
- Both charts ship the same app version, so stopping at 12.2.0 lowers no risk. It would only leave a second major PR, a second plan
  and a second window for a label change.
- 13.0.1 is the newest release (2026-12-28, not a prerelease). It is in the OCI registry our `HelmRepository` uses, digest
  `sha256:fda500136c96d6c57626b2f1a32ec3700ec3ff91e23ad8f072b883b982fded35`.
- PR 796 (13.0.1) has 3/3 green checks. PR 690 (12.2.0) shows a red `Flate Render Gate` from 2026-12-14, caused by the
  `ai/open-webui` release and not by this chart.

The `plan_id` stays, because the held row and other tools refer to it.

### 1.2 What v0.30.0 changes (release notes plus the source diff v0.29.1...v0.30.0)

| Change | Effect here |
|---|---|
| New metric `probe_tls_key_exchange_info` | 4 new series, one per HTTPS probe. G4 uses it |
| Valid target URLs are no longer decoded twice | none: our targets contain no escapes, and DNS/TCP targets keep the old path |
| In-flight probes are drained for up to 30 s on SIGTERM | the old pod is still v0.29.1 in this roll. It helps later rolls |
| `body_file` sends a Content-Length; `debug=true` returns debug logs | none: we use neither in our probes |
| Dependency updates with a security label | see F-2cf643db |

The config package is not in the diff, so the config format did not change. The Dockerfile and the image config (user, entrypoint,
port, busybox variant) are identical too, so tools that run `nslookup` inside this pod, such as `coredns-1.50.10`, keep working.

### 1.3 Tested before writing (2026-12-30)

The upstream v0.30.0 binary (macOS build, checksum verified) ran on the Mac with the config rendered from chart 13.0.1:

- `--config.check` exits 0. With one prober name broken on purpose it exits 1.
- Both DNS modules, three of the HTTPS targets (internal, external, vaultwarden) and one SSH-banner target returned
  `probe_success 1`, the same as the live v0.29.1 exporter at that moment.
- The three negative controls of G5 gave the same result on both versions.

Not covered by that test: the Linux image under our pod settings. G1 to G5 cover it.

### 1.4 The one revert in the ledger was not this component's fault

- Ledger row 51: 11.20.0, `reverted`, nightly 2026-10-12. The merge is `4c8f673c6`, the revert `f83a04449`.
- That night Step 0 merged 17 PRs and reverted all 17 when the health gate failed. The `window_runs` note names the causes: a
  NetworkPolicy in the new otel-operator chart (F-61e4d5b6) and a postgres roll. The blackbox exporter is not named.
- **The same version, 11.20.0, was applied again three days later (`5de68bfe0`, PR 350) and stayed green.** Every later bump did
  too, up to 12.0.0 (since 2026-12-01; the current pod has run since 2026-12-05 with 0 restarts).

**How this plan answers it.** The change runs alone, with gates that read only this exporter and its probes. An unrelated failure in
the window cannot revert it.

Optional and not part of the window: `runbooks/autonomy-record.py component-void --id 51` re-attributes the row. That is a decision
for the operator or the sweep. Otherwise the row leaves the 90-day range on 2027-01-10.

### 1.5 Baseline (2026-12-30)

All 10 probes read 1, `blackbox_exporter_build_info` shows 0.29.1, the pod uses 35 Mi (limit 128 Mi), and no related alert fires.
Single failed probes are normal: in the last 24 h one voice device and the public portfolio site each failed briefly.

## 2. Pre-checks

Run from the repo root. Any mismatch is a STOP: change nothing and report.

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py prometheus-blackbox-exporter-12.2.0 --require-premises` prints only PASS.
2. The PR still proposes exactly this target:

   ```bash
   gh pr view 796 --json state,mergeable --jq '.state+" "+.mergeable'     # OPEN MERGEABLE
   gh pr checks 796                                                        # 3 x pass
   gh pr diff 796 | grep -E '^[+-] '
   ```

   Expected diff, exactly two lines. If Renovate has moved the PR to a newer chart, STOP: this plan covers 13.0.1 only.

   ```
   -      version: 12.0.0
   +      version: 13.0.1
   ```

3. Record the probe baseline. The Prometheus port-forward is used again in section 4:

   ```bash
   kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19097:9090 >/dev/null 2>&1 & PF=$!; sleep 3
   q(){ curl -s -G http://127.0.0.1:19097/api/v1/query --data-urlencode "query=$1" | python3 -c 'import sys,json
   r=json.load(sys.stdin)["data"]["result"]; print(len(r),"series")
   for x in sorted(r,key=lambda x:str(x["metric"])): m=x["metric"]; print(" ",m.get("job") or m.get("alertname") or "-",m.get("version",""),x["value"][1])'; }
   q 'probe_success'                                     # 10 series
   q 'blackbox_exporter_build_info'                      # 1 series, version 0.29.1
   q 'probe_tls_key_exchange_info'                       # 0 series: proves that G4 can fail
   kill $PF 2>/dev/null
   ```

   A DNS, ingress or vaultwarden probe at 0 is a STOP: something else is wrong. Note any other probe at 0; G3 then ignores it.

## 3. Steps

1. Merge the PR. Do not hand-edit the version.

   ```bash
   gh pr merge 796 --squash --subject "feat(container)!: Update prometheus-blackbox-exporter ( 12.0.0 → 13.0.1 ) (#796)"
   MERGE_SHA=$(gh pr view 796 --json mergeCommit --jq .mergeCommit.oid); echo "$MERGE_SHA"
   git pull --rebase --autostash origin main
   git show --stat --format=%s "$MERGE_SHA"     # one file, 1 insertion, 1 deletion
   ```

   If the merge is refused, STOP and report. Do not work around it.

2. Flux reconciles from the webhook. Wait for the new image in the Deployment first, because `rollout status` right after a push
   passes on the old generation:

   ```bash
   for i in $(seq 1 60); do kubectl get deploy prometheus-blackbox-exporter -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}' | grep -q ':v0.30.0$' && break; sleep 10; done
   kubectl rollout status deploy/prometheus-blackbox-exporter -n monitoring --timeout=5m
   kubectl get helmrelease prometheus-blackbox-exporter -n monitoring
   ```

   Still v0.29.1 after 10 minutes: read `kubectl describe helmrelease prometheus-blackbox-exporter -n monitoring`. A failed upgrade
   there goes to section 5. No attempt at all is a Flux problem: report it, do not revert.

3. Wait 5 minutes, then run section 4.
4. After all gates pass, check PR 690. Renovate normally closes it by itself; if it is still open, close it with a short note that
   13.0.1 includes it.
5. After all gates pass, correct the docs. Two tables still name chart 11.17.2, already wrong before this change:

   ```bash
   sed -i '' 's#chart 11\.17\.2 / blackbox v0\.28\.0#chart 13.0.1 / blackbox v0.30.0#' docs/applications.md docs/sops/sli-catalog.md
   git diff --stat -- docs/applications.md docs/sops/sli-catalog.md      # 2 files, 1 insertion and 1 deletion each
   git commit --only docs/applications.md docs/sops/sli-catalog.md -m "docs(monitoring): blackbox exporter is on chart 13.0.1 / v0.30.0"
   git show --stat HEAD && git push origin main
   ```

   Skip this step after a rollback.

## 4. Verification

A failed gate goes to section 5. "Could not measure" (Prometheus or the API does not answer) is not a failure: retry, then report it as
unknown without reverting. Open the port-forward and define `q` again as in section 2 step 3.

- **G1 the new version runs.**

  ```bash
  kubectl get helmrelease prometheus-blackbox-exporter -n monitoring -o jsonpath='{.status.history[0].chartVersion}{" "}{.status.history[0].status}{"\n"}'
  kubectl get pod -n monitoring -l app.kubernetes.io/instance=prometheus-blackbox-exporter -o jsonpath='{range .items[*]}{.spec.containers[0].image}{" ready="}{.status.containerStatuses[0].ready}{" restarts="}{.status.containerStatuses[0].restartCount}{"\n"}{end}'
  ```

  PASS: `13.0.1 deployed`, and one line `...:v0.30.0 ready=true restarts=0`. FAIL prints 12.0.0, v0.29.1, `ready=false` or restarts.

- **G2 the hardened module list is unchanged.**

  ```bash
  kubectl get cm prometheus-blackbox-exporter -n monitoring -o jsonpath='{.data.blackbox\.yaml}' | grep -E '^  [a-z0-9_]+:$'
  ```

  PASS: exactly `dns_k8s_gateway_primary`, `dns_k8s_gateway_secondary`, `http_2xx_ingress`, `tcp_ssh_banner`. A line `http_2xx:` is a
  FAIL: the permissive chart default came back.

- **G3 every probe still delivers a result.**

  ```bash
  q 'probe_success'
  q 'max_over_time(probe_success[3m])'
  ```

  CONTENTS ASSERTION: all 10 probes return a successful answer from the new exporter — measured by `max_over_time(probe_success[3m])`,
  compared to the baseline of section 2 step 3.

  PASS: both print 10 series, and the second reads 1 for every probe that read 1 before. The 3-minute range starts after the roll and
  lets one lost probe pass. FAIL: fewer than 10 series, or a DNS, ingress or vaultwarden probe at 0. If only a voice device or the
  portfolio site is at 0, check that target first: G5 tells whether the exporter itself judges correctly.

  CONTROL: metric probe_success — 10 series, value 1 for every probe that was 1 before

- **G4 the results come from v0.30.0.**

  ```bash
  q 'up{job="prometheus-blackbox-exporter"}'            # 1 series, value 1
  q 'blackbox_exporter_build_info'                      # 1 series, version 0.30.0
  q 'probe_tls_key_exchange_info'                       # 4 series, one per http-* probe
  ```

  FAIL: version 0.29.1, no `up` series, or 0 key-exchange series. v0.29.1 does not have that metric, so it proves that Prometheus
  receives real TLS probes from the new version. Fewer than 4 is a FAIL only if G3 shows that probe at 1.

  CONTROL: metric up — job prometheus-blackbox-exporter present, value 1
  CONTROL: metric blackbox_exporter_build_info — version label 0.30.0

- **G5 the exporter can still say no.** A probe that always reports success would pass G3.

  ```bash
  kubectl port-forward -n monitoring svc/prometheus-blackbox-exporter 19116:9115 >/dev/null 2>&1 & BF=$!; sleep 3
  p(){ curl -s -m 20 -w '\nHTTP %{http_code}\n' -G http://127.0.0.1:19116/probe --data-urlencode "module=$1" --data-urlencode "target=$2" | grep -E '^probe_success|^HTTP|^Unknown'; }
  p http_2xx_ingress http://127.0.0.1:9115/-/healthy     # probe_success 0, HTTP 200  (reachable, but not TLS)
  p tcp_ssh_banner 127.0.0.1:9115                        # probe_success 0, HTTP 200  (open port, no SSH banner; takes 5 s)
  p http_2xx http://127.0.0.1:9115/-/healthy             # Unknown module "http_2xx", HTTP 400
  kill $BF 2>/dev/null
  ```

  PASS: exactly these results, measured on v0.29.1 and on v0.30.0 on 2026-12-30. `probe_success 1` anywhere is a FAIL.

- **G6 no related alert fires.**

  ```bash
  q 'ALERTS{alertstate="firing",alertname=~"Blackbox.*|InternalDns.*|IngressProbeFailing|IngressCertificateExpiringSoon"}'   # 0 series
  kill $PF 2>/dev/null
  ```

  Judge it only after G3 has passed: an empty answer from a Prometheus without probe data proves nothing.

  CONTROL: alertname BlackboxProbesAbsent — not firing
  CONTROL: alertname BlackboxExporterPodCrashLooping — not firing
  CONTROL: alertname InternalDnsResolutionFailing — not firing
  CONTROL: alertname IngressProbeFailing — not firing

**Findings.** F-b7b896a4 and F-2cf643db are tied to the old versions and should close on the next sweep, which then rates v0.30.0 by
itself. Retire this file per `plans/README.md`.

## 5. Rollback

Nothing here is forward-only, so a revert restores the exact previous state.

1. ```bash
   git pull --rebase --autostash origin main
   MERGE_SHA=$(gh pr view 796 --json mergeCommit --jq .mergeCommit.oid); echo "$MERGE_SHA"
   git revert --no-edit "$MERGE_SHA"
   git show --stat HEAD      # only the blackbox helmrelease.yaml, and the subject is this revert
   git push origin main
   ```

2. Confirm: wait with the loop of section 3 step 2, using `':v0.29.1$'`. G1 must show `12.0.0 deployed` and v0.29.1. Then G3 and G5.
   In G4, `blackbox_exporter_build_info` must read 0.29.1.
3. If the new pod never becomes Ready, the old one keeps serving (`maxUnavailable: 0`) and Helm rolls back by itself. The git revert is
   still needed, otherwise the next reconcile tries 13.0.1 again.
4. Record which gate failed and its output on F-2cf643db, which stays open. Unlike 2026-10-12, that is a genuine failure of this
   component.

## 6. Interference notes

- **Interruption:** none expected. The new pod is Ready before the old one stops. One probe round may be lost, and every related alert
  waits at least 2 minutes.
- **Run order, not conflicts:**
  - Run it alone and let G1 to G6 finish before the next plan. `coredns-1.50.10` runs `nslookup` inside this pod and reads its HTTPS
    probes, and `vaultwarden-1.38.0` and `envoy-gateway-1.10.1` read probe results as gates.
  - Run it after Step 0 has settled, so that a failed probe is not caused by another app's restart.
- Node, storage and CNI plans are not listed: this app has no volume, and those plans take their slot exclusively.
- **After it lands**, `helm-drift-detection` lists this release in its table of null values. The `http_2xx: null` value does not change.
