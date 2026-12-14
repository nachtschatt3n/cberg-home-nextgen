---
plan_id: otel-operator-0.29.1
component: otel-operator               # HelmRelease monitoring/otel-operator; CHART is the umbrella
                                       # opentelemetry-kube-stack (subcharts otel-crds, prometheus-crds,
                                       # opentelemetry-operator 0.128.0, kube-state-metrics, node-exporter)
pr: 679                                # "feat(helm): update opentelemetry-kube-stack ( 0.28.1 → 0.29.1 )", one-line diff to
                                       # helmrelease.yaml; CI green (Flate Render Gate, Flux Local Diff hr+ks), checked 2026-12-14
kind: chart
current: "0.28.1"                      # MEASURED 2026-12-14: HR spec 0.28.1, helm revision 74 deployed (2026-12-01)
target: "0.29.1"
update_type: minor
risk: low                              # measured: the 0.28.1 vs 0.29.1 render with OUR live values is identical apart from
                                       # random cert material and the helm.sh/chart label (section 1.2). appVersion stays 0.162.0,
                                       # subchart opentelemetry-operator stays 0.128.0, so operator AND collector binaries do not
                                       # move and no CRD or webhook definition changes. The one live effect is a 3-pod DaemonSet roll.
est_duration_min: 25                   # 5 pre-checks + 3 merge + 8 roll (3 pods, maxUnavailable 1) + 4 settle + 5 verification
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:                           # every object verified to EXIST live 2026-12-14
    - helmrelease/otel-operator                         # git edit: chart version only (PR 679)
    - opentelemetrycollector/otel-operator-daemon       # label helm.sh/chart 0.28.1 -> 0.29.1; spec unchanged
    - daemonset/otel-operator-daemon-collector          # ROLLS ONCE (pod label change): maxSurge 0 / maxUnavailable 1
    - secret/otel-operator-opentelemetry-operator-controller-manager-service-cert  # pre-upgrade hook regenerates it (autoGenerateCert.recreate)
    - mutatingwebhookconfiguration/otel-operator-opentelemetry-operator-mutation      # caBundle only; failurePolicy Ignore on all 3 webhooks
    - validatingwebhookconfiguration/otel-operator-opentelemetry-operator-validation  # caBundle only
    - "deployment/otel-operator-opentelemetry-operator — NOT expected to roll (pod template carries the SUBCHART label
       opentelemetry-operator-0.128.0, unchanged); asserted in 4.1"
  shared:
    - monitoring                       # the cluster's ONLY pod-log / host-metric / kubelet-stats / k8s-event collection
                                       # path into edot-collector -> Elasticsearch; each node loses ~10-30 s of pod logs
                                       # during its collector roll (filelog, no storage extension)
depends_on: []
conflicts_with:                        # ONLY this field is honoured by window-scheduler.py.
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): cilium-1.20.5, coredns-1.50.5
                                       # Built 2026-12-14 from every non-terminal plan's frontmatter.
  - edot-collector-0.167.0             # SAME telemetry path: the daemon collectors export OTLP to edot-collector; an edot roll in
                                       # the same window makes 4.2/4.4 (ES per-node presence of k8s_attributes-enriched logs)
                                       # unattributable, and edot's own ES gates would read this plan's per-node log gaps.
                                       # Reciprocal: edot-collector-0.167.0 declares otel-operator-0.29.1 back.
  - kube-prometheus-stack-94.7.1       # section 4 reads Prometheus (shared window instrument); also EXCLUSIVE
  - talos-linux-1.14.6                 # re-creates every collector pod; 4.4 per-node gate cannot attribute a node
  - talos-power-tuning-ab              # EXCLUSIVE machine-config apply on every node: restarts the collector DaemonSet pods
  - longhorn-1.13.0                    # storage-engine move re-attaches the ES / Prometheus volumes this plan reads in section 4
  - flux-fleet-0.65.0                  # helm-controller restart while this HR upgrades = the 5.3 remediation trap
  - helm-drift-detection               # writes spec.driftDetection into every HelmRelease incl. this one
  - flux-oci-chart-sources             # rewrites spec.chart -> chartRef in this same helmrelease.yaml
  - flux-reconciler-impersonation      # EXCLUSIVE, changes how every HelmRelease (this one) is applied
  - etcd-timeouts-5000-500             # etcd/apiserver disturbance during a Flux apply is the 5.3 trap on this HR
exclusive: false
security_ref: null                     # not security-driven (brief: "Security evidence: none")
capability_change: false               # same appVersion, same CR spec, same pipelines, same CRDs; the only new chart field
                                       # (resourceAttributesAction, default "upsert") renders nothing for us: we set no resourceAttributes
rollback_class: git-revert             # nothing forward-only: no CRD, schema or data change in the render
finding_refs: [F-60ebcdb5]             # VERIFIED 2026-12-14 (`policy-cli.py finding list --grep otel --all`): F-60ebcdb5 is the
                                       # per-component version finding "otel-operator: chart 0.28.1 -> 0.29.1 (minor)", status
                                       # unchanged (open), last_seen 2026-12-14 (re-read from sweep_findings 2026-12-14).
                                       # NOT referenced, on purpose: F-51ed9a3a (AR-124, collector-k8s 0.162.0 image: does not move),
                                       # F-76387378 (edot ES metric drops, a baseline in 4.4), F-e918a007 (resolved patch line).
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
window: "nightly:2026-12-16"   # 2026-12-14 final scheduler: nightly, AUTO-NIGHT low-risk pre-approved; spread one plan per night (window-scheduler dry-run would have packed 3 into 12-15)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/monitoring.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-14"
premises:
  - id: live-chart-is-0.28.1
    why: "`current:` claims 0.28.1. If the HR moved, the render comparison in 1.2 and the rollback target in 5 are stale."
    run: kubectl get helmrelease otel-operator -n monitoring -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.28.1"
  - id: otel-hr-ready
    why: "Never stack a chart bump on a failing release; with remediation strategy rollback a pre-existing failure re-enters the RollbackFailed trap (F-97c88a5c shape)."
    run: kubectl get helmrelease otel-operator -n monitoring -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: last-release-deployed-0.28.1
    why: "The section 5 rollback depends on helm's newest revision being a deployed 0.28.1."
    run: kubectl get helmrelease otel-operator -n monitoring -o jsonpath='{.status.history[0].chartVersion}/{.status.history[0].status}'
    expect_exact: "0.28.1/deployed"
  - id: gate-pin-in-values
    why: "Load-bearing: the operator.networkpolicy pin keeps the operator from creating its own deny-all NetworkPolicy (2026-10-12 deadlock)."
    run: kubectl get helmrelease otel-operator -n monitoring -o jsonpath='{.spec.values.opentelemetry-operator.manager.featureGatesMap}'
    expect_contains: '"operator.networkpolicy":false'
  - id: operator-image-0.162.0
    why: "1.2 proves the 0.29.1 render keeps appVersion 0.162.0; the 'no binary moves' claim only holds from 0.162.0."
    run: kubectl get deploy otel-operator-opentelemetry-operator -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/open-telemetry/opentelemetry-operator/opentelemetry-operator:0.162.0"
  - id: collector-image-0.162.0
    why: "Same claim for the collector binary."
    run: kubectl get ds otel-operator-daemon-collector -n monitoring -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "otel/opentelemetry-collector-k8s:0.162.0"
  - id: monitoring-netpols-exactly-collector
    why: "Baseline for 4.3: an `opentelemetry-operator` entry means the deadlock is already live; a missing collector entry means the baseline moved."
    run: kubectl get networkpolicy -n monitoring -o jsonpath='{.items[*].metadata.name}'
    expect_exact: "otel-operator-daemon-collector-networkpolicy"
---

# otel-operator — opentelemetry-kube-stack 0.28.1 → 0.29.1

## 1) Summary & why held

### 1.1 Why it was held

The coverage gate's rule for 0.x lines: *"0.x release-line move (0.28 -> 0.29) — at major 0 the minor IS the breaking
axis; needs an assessed window plan"*. That is a structural hold, not a finding in the release. There is no longer a
`*opentelemetry-kube-stack*` deny rule in `runbooks/auto-update-policy.yaml` (only the edot `opentelemetry-collector-contrib`
image rule remains), so this plan carries no `autonomy_override`.

Upstream notes, read 2026-12-14 (`gh release view opentelemetry-kube-stack-0.29.0|0.29.1 -R open-telemetry/opentelemetry-helm-charts`;
0.29.0 published 2026-12-04, 0.29.1 2026-12-12). The release bodies list repo-wide PRs; the only ones that ship in THIS chart:

> 0.29.0: "[opentelemetry-kube-stack] Add resourceAttributesAction to choose the resource/global action" (#2584)
> 0.29.1: "fix(opentelemetry-kube-stack): ignore storeCheckpoints when logsCollection is disabled" (#2597)

**Watch-out for the reviewer:** the 0.29.1 body also says "[opentelemetry-operator]: bump to 0.165.0" (#2595). That is the
standalone `opentelemetry-operator` chart. The kube-stack's `Chart.yaml` still pins the `opentelemetry-operator` subchart at
`0.128.0` and `appVersion: 0.162.0` in BOTH versions (measured, 1.2). The operator binary does NOT move in this bump.

### 1.2 Measured render delta (with our live values), 2026-12-14

`helm pull` of both charts, then `helm template otel-operator <chart> -n monitoring -f <spec.values from HEAD> --include-crds`:
both render **21 090 lines**. After removing `caBundle`, `tls.crt`, `tls.key`, `ca.crt` and `helm.sh/chart` lines the diff is
**empty (0 lines)**. `diff -rq` of the two untarred charts: only six top-level files differ, **nothing under `charts/`**
(so the otel-crds, prometheus-crds and operator subcharts, i.e. all CRDs and the webhook templates, are byte-identical):

- `Chart.yaml`: `version: 0.28.1` -> `0.29.1`.
- `values.yaml` / `values.schema.json` / `README.md`: new top-level `resourceAttributesAction: upsert` (+ per-collector override).
- `templates/_config.tpl`: the `resource/global` processor's action becomes `$action` (default `upsert`, i.e. the old
  hard-coded value). We set no `resourceAttributes`, so no `resource/global` processor is rendered at all.
- `templates/collector.yaml`: `storeCheckpoints` now only takes effect when `logsCollection.enabled`. We set neither
  `storeCheckpoints` nor a collector `securityContext`; our `logsCollection.enabled: true` keeps the same volume branches.

Raw (un-normalised) render diff, all of it: 7x `helm.sh/chart` label, 7x webhook `caBundle`, the cert Secret's 3 keys, one
`helm.sh/chart` pod-template label (the CR), and one `helm.sh/chart=` arg in the `pre-delete` hook Job (runs only on
uninstall). Rendered images: operator `:0.162.0`, `--collector-image=otel/opentelemetry-collector-k8s:0.162.0`,
`--feature-gates=-operator.networkpolicy`. All identical to what is live.

### 1.3 What actually happens at apply time

- The OpenTelemetryCollector CR carries `helm.sh/chart: opentelemetry-kube-stack-<chart version>`; the operator copies it onto
  the DaemonSet pod template, so **the 3 collector pods roll once** (`RollingUpdate`, `maxSurge 0 / maxUnavailable 1`, measured
  live). Same binary, same config; each node loses ~10-30 s of pod logs during its own roll. This is exactly what happened at
  the 0.27.0 -> 0.28.1 upgrade on 2026-12-01 (all three pods START 2026-12-01T08:13:3x, helm revision 74 "Upgrade complete").
- The pre-upgrade hook regenerates the webhook cert Secret and both webhook `caBundle` fields (same as every prior upgrade).
  All three mutating webhooks are `failurePolicy: Ignore` (measured), and no workload uses sidecar/instrumentation injection
  (no `Instrumentation` CR exists, no inject annotation in `kubernetes/`), so a brief cert/caBundle skew cannot block pods.
- **Webhook changes: none** (subchart identical). **CRD changes: none** (CRDs are in the `--include-crds` render; empty diff).
- **edot-collector is NOT managed by this operator**: it is a plain Deployment (`otel/opentelemetry-collector-contrib:0.166.0`);
  the only OpenTelemetryCollector CR is `otel-operator-daemon`. The coupling is data-path only (daemon -> OTLP -> edot), which
  is why the two plans must not share a window (section 6), not a code dependency. No ordering is required between them.

### 1.4 Verdict

`risk: low`, no reboot, nothing forward-only, no capability change. The hold is a false positive on the technical axis: the
0.x-minor rule fired on a release whose only chart changes are an opt-in field and a no-op-for-us fix.

## 2) Pre-checks

Run from `/Users/mu/code/cberg-home-nextgen` in zsh on the Mac mini. If the window agent's etcd gate shows a leader change in
the last 15 min, defer: a Flux apply during an election can trigger helm remediation (5.3).

```bash
# (a) premises
.venv/bin/python3 runbooks/plan-premises.py otel-operator-0.29.1
# PASS: all 7 premises OK. Any FAIL = stop; do not "fix" a premise to proceed.

# (b) Flux + helm not mid-flight
flux get hr otel-operator -n monitoring
helm -n monitoring history otel-operator --max 3
# PASS: Ready True, newest revision `deployed` (74 / 0.28.1 as of 2026-12-14). A `pending-*` = stop.

# (c) PR 679 is still the one-line bump, CI green
gh pr view 679 --json state,files,statusCheckRollup \
  -q '.state, [.files[].path], [.statusCheckRollup[]|.name+"="+.conclusion]'
gh pr diff 679 | grep '^[-+] '
# PASS: OPEN; files == [kubernetes/apps/monitoring/otel-operator/app/helmrelease.yaml]; all 3 checks SUCCESS;
# diff exactly `-      version: 0.28.1` / `+      version: 0.29.1`.
# FAILS AS: a different version line (Renovate re-targeted) -> STOP, plan is stale (needs_replan).

# (d) baselines (record in the run log)
kubectl -n monitoring get pods -l app.kubernetes.io/component=opentelemetry-collector \
  -o 'custom-columns=N:.metadata.name,NODE:.spec.nodeName,START:.status.startTime,R:.status.containerStatuses[0].restartCount,CHART:.metadata.labels.helm\.sh/chart'
kubectl -n monitoring get pods -l app.kubernetes.io/name=opentelemetry-operator \
  -o 'custom-columns=N:.metadata.name,START:.status.startTime,R:.status.containerStatuses[0].restartCount'
kubectl get netpol -A -o name | wc -l
kubectl get --raw "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/alerts" \
  | grep -o '"alertname":"[^"]*"' | grep -vE 'Watchdog|InfoInhibitor' | sort | uniq -c
# 2026-12-14: 3 collector pods (CHART opentelemetry-kube-stack-0.28.1, R=0), 1 operator pod
# (otel-operator-opentelemetry-operator-66b76bbb9f-d6g9v, START 2026-12-08T02:06:43Z, R=0), 8 NetworkPolicies cluster-wide.
```

## 3) Steps

### 3.1 GATE — offline render proof. Must print `GATE PASS`.

```bash
REPO=/Users/mu/code/cberg-home-nextgen
G=$(mktemp -d /tmp/otel-0291-gate.XXXXXX)
cd "$G" || exit 1
for v in 0.28.1 0.29.1; do
  mkdir -p "c$v"
  helm pull opentelemetry-kube-stack --repo https://open-telemetry.github.io/opentelemetry-helm-charts \
    --version "$v" --untar --untardir "c$v" || { echo "GATE FAIL: pull $v"; exit 1; }
done
python3 -I -c "
import yaml
d=[x for x in yaml.safe_load_all(open('$REPO/kubernetes/apps/monitoring/otel-operator/app/helmrelease.yaml')) if x and x.get('kind')=='HelmRelease'][0]
yaml.safe_dump(d['spec']['values'],open('values.yaml','w'))"
for v in 0.28.1 0.29.1; do
  helm template otel-operator "c$v/opentelemetry-kube-stack" -n monitoring -f values.yaml --include-crds > "r$v.yaml" \
    || { echo "GATE FAIL: render $v"; exit 1; }
  grep -vE 'caBundle|tls.crt|tls.key|ca.crt|helm.sh/chart' "r$v.yaml" > "n$v.yaml"
done
DIFF=$(diff n0.28.1.yaml n0.29.1.yaml | wc -l | tr -d ' ')
SUB=$(diff -rq c0.28.1/opentelemetry-kube-stack/charts c0.29.1/opentelemetry-kube-stack/charts | wc -l | tr -d ' ')
GATE=$(grep -c -- '- --feature-gates=-operator.networkpolicy$' r0.29.1.yaml)
IMG=$(grep -c 'opentelemetry-operator/opentelemetry-operator:0.162.0"' r0.29.1.yaml)
COLIMG=$(grep -c -- '--collector-image=otel/opentelemetry-collector-k8s:0.162.0$' r0.29.1.yaml)
echo "norm_diff=$DIFF subchart_diff=$SUB gate_arg=$GATE operator_img=$IMG collector_img=$COLIMG dir=$G"
if [ "$DIFF" = 0 ] && [ "$SUB" = 0 ] && [ "$GATE" = 1 ] && [ "$IMG" = 1 ] && [ "$COLIMG" = 1 ]; then echo "GATE PASS"; else echo "GATE FAIL"; fi
cd "$REPO"
```

Measured 2026-12-14 (same commands, values from HEAD): `norm_diff=0 subchart_diff=0`, both renders 21 090 lines, and the
0.29.1 render carries the gate arg, the operator image and the collector image exactly once each. **FAILS AS:**
`norm_diff>0` — the chart was re-published under the same version or HEAD values changed since this plan (STOP, re-plan;
inspect `diff n0.28.1.yaml n0.29.1.yaml`). `subchart_diff>0` — a CRD/webhook/operator template moved (STOP). `gate_arg=0` —
the networkpolicy pin was lost (STOP). Negative control (from the 0.27.2 plan, same gate shape): a chart pair with a real
change prints a non-zero `norm_diff`; the 0.28.1-vs-0.29.1 raw (un-normalised) diff has 38 changed lines, so the normalising grep is
what takes it to 0, not an empty file (both normalised files are ~21 000 lines; `wc -l n0.29.1.yaml` must not be 0).

### 3.2 Merge PR 679

```bash
cd /Users/mu/code/cberg-home-nextgen
gh pr merge 679 --squash --delete-branch
W="$HOME/.cache/otel-0291"; mkdir -p "$W"; chmod 700 "$W"
# Record the squash SHA from GitHub, NOT `git rev-parse HEAD`: other sessions and CI image-bump commits push to main all
# day, so the origin/main tip after the pull may not be #679. Shell state does not survive between Bash calls: 5.1 reads this file.
gh pr view 679 --json mergeCommit -q .mergeCommit.oid | tee "$W/merge-sha.txt"
grep -qE '^[0-9a-f]{40}$' "$W/merge-sha.txt" || { echo "NO MERGE SHA: PR 679 not merged? stop"; rm -f "$W/merge-sha.txt"; exit 1; }
git pull --ff-only
git log -1 --format='%h %s' "$(cat "$W/merge-sha.txt")"   # must be the #679 squash ("... ( 0.28.1 → 0.29.1 ) (#679)")
grep -c 'version: 0.29.1' kubernetes/apps/monitoring/otel-operator/app/helmrelease.yaml          # MUST print 1
grep -c 'DontEmitV0K8sConventions' kubernetes/apps/monitoring/otel-operator/app/helmrelease.yaml  # MUST print >=1 (args pin survived)
```

Measured 2026-12-14: on the still-OPEN PR 679 `gh pr view 679 --json mergeCommit -q .mergeCommit.oid` prints an empty line
(so the 40-hex check fails closed); on merged PR 730 it prints the 40-hex squash SHA, which `git cat-file -t` resolves to `commit`.

No manual `flux reconcile`: the push webhook drives the source. Only if `flux get hr otel-operator -n monitoring` still shows
0.28.1 after 10 min, run `flux reconcile hr otel-operator -n monitoring --with-source`.

### 3.3 Watch the rollout, THEN stamp ROLLOUT_TS (not before)

`rollout status` can return at once on the OLD generation, so the stamp is taken only inside a loop that proves the NEW
generation is live: HR history `0.29.1/deployed` AND all three collector pods carry the `0.29.1` chart label AND are Ready.

**Executor note:** the loop can run up to 30 min (60 x `sleep 30`), longer than a 10-min foreground Bash timeout. An agent
executor runs it with `run_in_background` (or as a Monitor until-loop) and reads `$W/rollout-ts.txt` when it exits. A loop
killed by a timeout leaves no stamp (it is deleted first and written only on success), so 4.2/4.4 fail closed rather than
reading a stale stamp.

```bash
W="$HOME/.cache/otel-0291"; mkdir -p "$W"
rm -f "$W/rollout-ts.txt"      # never inherit a stamp from an earlier run
OK=no
for i in $(seq 1 60); do
  HR=$(kubectl get hr otel-operator -n monitoring -o jsonpath='{.status.history[0].chartVersion}/{.status.history[0].status}')
  NEW=$(kubectl -n monitoring get pods -l app.kubernetes.io/component=opentelemetry-collector \
    -o jsonpath='{range .items[*]}{.metadata.labels.helm\.sh/chart}{" "}{.status.containerStatuses[0].ready}{"\n"}{end}' \
    | grep -c '^opentelemetry-kube-stack-0.29.1 true$')
  echo "poll $i: hr=$HR new-generation-ready=$NEW/3"
  if [ "$HR" = "0.29.1/deployed" ] && [ "$NEW" = "3" ]; then OK=yes; break; fi
  sleep 30
done
if [ "$OK" = yes ]; then
  date -u +%Y-%m-%dT%H:%M:%SZ | tee "$W/rollout-ts.txt"
else
  rm -f "$W/rollout-ts.txt"; echo "ROLL NOT COMPLETE after 30 min: NO ROLLOUT_TS written; go to 5.3 diagnostics"
fi
flux get hr otel-operator -n monitoring
```

**PASS:** loop ends `hr=0.29.1/deployed new-generation-ready=3/3` and writes `rollout-ts.txt`. **FAILS AS:** 60 polls without
the pair (`ROLL NOT COMPLETE`, stamp deleted, so 4.2/4.4 `exit 1`). Before the roll the loop cannot succeed: the same pod read
run 2026-12-14 prints 3 matches for label `0.28.1` (positive control) and 0 for `0.29.1`.
Run the 4.3 netpol check once **immediately** after: an `opentelemetry-operator` policy appearing means go to 5.3 now.

## 4) Verification

### Floor (shape — necessary, not sufficient)

```bash
kubectl get hr otel-operator -n monitoring \
  -o jsonpath='{.status.history[0].chartVersion}/{.status.history[0].status} ready={.status.conditions[?(@.type=="Ready")].status}'; echo
kubectl get opentelemetrycollector otel-operator-daemon -n monitoring -o jsonpath='ver={.status.version} scale={.status.scale.statusReplicas}'; echo
```

PASS: `0.29.1/deployed ready=True`; `ver=0.162.0 scale=3/3`. FAILS AS: `0.28.1/deployed` (not reconciled) or
`UpgradeFailed`/`RollbackFailed` (go to 5.3).

### 4.1 CONTENTS ASSERTION — the roll happened, nothing else moved

```
CONTENTS ASSERTION: every RUNNING collector pod carries label helm.sh/chart=opentelemetry-kube-stack-0.29.1, still runs
  collector-k8s:0.162.0 with the DontEmitV0K8sConventions arg; the RUNNING operator pod is the 2(d) pod (same name and START),
  image 0.162.0, with --feature-gates=-operator.networkpolicy. Measured on live pods, not the template.
CONTROL: metric kube_deployment_status_replicas_available — operator Deployment otel-operator-opentelemetry-operator must read 1
```
```bash
kubectl -n monitoring get pods -l app.kubernetes.io/component=opentelemetry-collector \
  -o 'custom-columns=N:.metadata.name,NODE:.spec.nodeName,IMG:.status.containerStatuses[0].image,R:.status.containerStatuses[0].restartCount,CHART:.metadata.labels.helm\.sh/chart'
kubectl get ds otel-operator-daemon-collector -n monitoring -o jsonpath='{.spec.template.spec.containers[0].args}'; echo
kubectl -n monitoring get pods -l app.kubernetes.io/name=opentelemetry-operator \
  -o 'custom-columns=N:.metadata.name,START:.status.startTime,IMG:.status.containerStatuses[0].image,R:.status.containerStatuses[0].restartCount,READY:.status.containerStatuses[0].ready'
kubectl get pod -n monitoring -l app.kubernetes.io/name=opentelemetry-operator \
  -o 'jsonpath={.items[0].spec.containers[0].args}' | tr ',' '\n' | grep -i feature-gates
P=/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query
kubectl get --raw "${P}?query=kube_deployment_status_replicas_available%7Bnamespace%3D%22monitoring%22%2Cdeployment%3D%22otel-operator-opentelemetry-operator%22%7D" \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print('avail=',[x['value'][1] for x in r] or 'EMPTY')"
```

PASS: three collector pods on k8s-nuc14-01/02/03, each `CHART=opentelemetry-kube-stack-0.29.1`, `...collector-k8s:0.162.0`,
R=0; DS args contain `-processor.k8sattributes.DontEmitV0K8sConventions`; one operator pod with the 2(d) name/START, image
`...:0.162.0`, ready `true`; the grep prints `"--feature-gates=-operator.networkpolicy"`; `avail= ['1']` (query returns a series
today, measured 2026-12-14). FAILS AS: any pod still `...0.28.1` (roll stalled); operator name/START changed or R>0 (cert/webhook
hook disturbed it: check 4.3 then 5.3); grep prints nothing (gate lost); `avail= EMPTY` (instrument blind = FAIL).

### 4.2 CONTENTS ASSERTION — k8s_attributes enrichment continues on every node

```
CONTENTS ASSERTION: pod-log documents written after ROLLOUT_TS still carry resource.attributes.container.image.tags,
  from EACH of the three nodes (> 0 per node). That attribute exists only because the k8s_attributes processor adds it
  (live CR: it is in k8s_attributes.extract.metadata; no receiver in the logs pipeline sets any image attribute), so a
  per-node zero means that node's collector runs but no longer enriches. Measured in ES, per node.
```
```bash
W="$HOME/.cache/otel-0291"
ROLLOUT_TS=$(cat "$W/rollout-ts.txt") || exit 1; [ -n "$ROLLOUT_TS" ] || { echo "no ROLLOUT_TS"; exit 1; }
ES_PW=$(kubectl get secret -n monitoring elasticsearch-es-elastic-user -o jsonpath='{.data.elastic}' | base64 -d)
PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')   # random free port
kubectl port-forward -n monitoring svc/elasticsearch-es-http "$PORT:9200" >/dev/null 2>&1 & PF=$!
sleep 5
rm -f "$W/42.json"
curl -k -s --max-time 240 -u "elastic:$ES_PW" -H 'Content-Type: application/json' \
  -X POST "https://localhost:$PORT/logs-generic-default/_search?size=0" -d '{"query":{"bool":{"filter":[
    {"range":{"@timestamp":{"gte":"'"$ROLLOUT_TS"'"}}},{"exists":{"field":"resource.attributes.container.image.tags"}}]}},
  "aggs":{"by_node":{"terms":{"field":"resource.attributes.k8s.node.name","size":10}}}}' > "$W/42.json"
kill $PF 2>/dev/null
python3 -I -c '
import sys,json
try:
    b={x["key"]:x["doc_count"] for x in json.load(open(sys.argv[1]))["aggregations"]["by_node"]["buckets"]}
except Exception as e:
    print("4.2 FAIL: instrument blind (no aggregation):",repr(e)[:120]); sys.exit(1)
miss=[n for n in ("k8s-nuc14-01","k8s-nuc14-02","k8s-nuc14-03") if b.get(n,0)<=0]
print("container.image.tags docs by node:",b)
if miss: print("4.2 FAIL: no k8s_attributes-enriched logs from",miss); sys.exit(1)
print("4.2 PASS")' "$W/42.json"
```

Run >= 3 min after ROLLOUT_TS. PASS: prints `4.2 PASS`, all three nodes `> 0` (baseline 2026-12-14, 15-min window:
k8s-nuc14-03 9 987 / -01 7 277 / -02 6 538). FAILS AS (each run live 2026-12-14 against the same 15-min window):
`4.2 FAIL: no k8s_attributes-enriched logs from ['k8s-nuc14-02']` when one node is excluded (`must_not term
k8s.node.name=k8s-nuc14-02` added to the query; exit 1); `... from ['k8s-nuc14-01', 'k8s-nuc14-02', 'k8s-nuc14-03']` when the
`exists` field is one no document carries (exit 1); `4.2 FAIL: instrument blind` on an error body or an empty file (curl
timeout; exit 1, rerun, never read as PASS). On FAIL with 4.4 still showing that node's logs: enrichment lost -> 5.1.

**What this gate does NOT guard, stated on purpose:** the `-processor.k8sattributes.DontEmitV0K8sConventions` pin. No ES
signal depends on it: measured 2026-12-14, `logs-generic-default` holds 0 docs with `resource.attributes.container.image.tag`
(singular) in 15 min, and the `metrics-*` docs that carry it all come from scope `.../receiver/k8sclusterreceiver`, which
emits it natively regardless of the pin, so a count of them reads the same with or without the pin. The pin is guarded by
the 3.1 render proof (normalised render byte-identical, collector image unchanged at 0.162.0) plus the 4.1 live DS-args
check (`-processor.k8sattributes.DontEmitV0K8sConventions` present on the running DaemonSet). **Also dropped:** a log grep for
the upstream "will NOT be emitted" warning (it passes on an absence and the 0.162.0 collector never logs the string) and the
0.27.2 plan's `renamed>=1` log gate (measured 2026-12-14 on a pod with a complete log since start, 2026-12-01T08:13:41Z:
`grep -ci container.image.tag` = 0, so it could never pass).

### 4.3 CONTENTS ASSERTION — no operator NetworkPolicy; operand policy unchanged

```
CONTENTS ASSERTION: NetworkPolicies in monitoring are exactly {otel-operator-daemon-collector-networkpolicy}, cluster-wide
  count equal to the 2(d) baseline (8 on 2026-12-14) as positive control.
```
```bash
kubectl get netpol -A -o name | wc -l
kubectl get netpol -n monitoring -o jsonpath='{.items[*].metadata.name}'; echo
```

PASS: count equals the 2(d) baseline; list exactly `otel-operator-daemon-collector-networkpolicy`. FAILS AS: an
`opentelemetry-operator` entry -> the deadlock policy exists, 5.3 immediately. Collector policy missing = WARN (ingress
allow-list only, telemetry unaffected): file a finding, no rollback.

### 4.4 CONTENTS ASSERTION — telemetry flows from every node (load-bearing)

Run **>= 10 min after ROLLOUT_TS**.

```
CONTENTS ASSERTION: pod-log documents from ALL THREE nodes land in Elasticsearch after ROLLOUT_TS — measured in ES
  (not at the exporter; _bulk returns 200 even when items are rejected).
CONTROL: metric kube_daemonset_status_number_ready — DaemonSet otel-operator-daemon-collector must read 3
CONTROL: alertname OtelDaemonCollectorDown — must NOT be firing
```
```bash
ROLLOUT_TS=$(cat "$HOME/.cache/otel-0291/rollout-ts.txt") || exit 1; [ -n "$ROLLOUT_TS" ] || { echo "no ROLLOUT_TS"; exit 1; }
echo "ROLLOUT_TS=$ROLLOUT_TS now=$(date -u +%H:%M:%SZ) (must be >= 10 min later)"
ES_PW=$(kubectl get secret -n monitoring elasticsearch-es-elastic-user -o jsonpath='{.data.elastic}' | base64 -d)
PORT=$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')   # random free port
kubectl port-forward -n monitoring svc/elasticsearch-es-http "$PORT:9200" >/dev/null 2>&1 & PF=$!
sleep 5
curl -k -s --max-time 240 -u "elastic:$ES_PW" -H 'Content-Type: application/json' \
  -X POST "https://localhost:$PORT/logs-generic-default/_search?size=0" -d '{
   "query":{"range":{"@timestamp":{"gte":"'"$ROLLOUT_TS"'"}}},
   "aggs":{"by_node":{"terms":{"field":"resource.attributes.k8s.node.name","size":10}}}}' \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['aggregations']['by_node']['buckets'])"
kill $PF 2>/dev/null
P=/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/query
kubectl get --raw "${P}?query=kube_daemonset_status_number_ready%7Bnamespace%3D%22monitoring%22%2Cdaemonset%3D%22otel-operator-daemon-collector%22%7D" \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print('ready=',[x['value'][1] for x in r] or 'EMPTY')"
kubectl get --raw "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/alerts" \
  | grep -o '"alertname":"[^"]*"' | grep -vE 'Watchdog|InfoInhibitor' | sort | uniq -c
```

PASS: three buckets `k8s-nuc14-01/02/03`, each `> 0` (baseline 2026-12-14, 15-min window: 8 427 / 6 319 / 6 173); `ready=
['3']`; no `OtelDaemonCollectorDown` (rule in `kubernetes/apps/monitoring/kube-prometheus-stack/app/otel-collector-alerts.yaml`)
and nothing new vs the 2(d) alert list. FAILS AS: a missing node bucket (a collector Ready but shipping nothing, which no alert
catches); `[]` or `ready= EMPTY` (instrument blind = FAIL). Negative control measured 2026-12-14: the same aggregation on the
non-existent field `resource.attributes.k8s.node.nonexistent` returns `[]`. F-76387378 (edot ES metric drops, ~333/h,
`otelcol` families) is a pre-existing baseline: compare against the 2(d) alert list, not zero.

## 5) Rollback

### 5.1 Expected path — revert the merge

```bash
cd /Users/mu/code/cberg-home-nextgen
git pull --ff-only
MERGE_SHA=$(cat "$HOME/.cache/otel-0291/merge-sha.txt" 2>/dev/null)
# no file? recover it: gh pr view 679 --json mergeCommit -q .mergeCommit.oid   (never `git rev-parse HEAD`)
# GATE BEFORE reverting: the SHA must be the #679 one-file squash, or nothing is reverted.
echo "$MERGE_SHA" | grep -qE '^[0-9a-f]{40}$' || { echo "5.1 REFUSED: merge sha missing/malformed ('$MERGE_SHA')"; exit 1; }
git cat-file -e "$MERGE_SHA^{commit}" 2>/dev/null || { echo "5.1 REFUSED: $MERGE_SHA not in local repo (git fetch)"; exit 1; }
FILES=$(git show --name-only --format= "$MERGE_SHA")
echo "files in $MERGE_SHA: $FILES"
[ "$FILES" = "kubernetes/apps/monitoring/otel-operator/app/helmrelease.yaml" ] || { echo "5.1 REFUSED: $MERGE_SHA is not the #679 one-file squash"; exit 1; }
git log -1 --format=%s "$MERGE_SHA" | grep -q '(#679)$' || { echo "5.1 REFUSED: $MERGE_SHA subject is not #679"; exit 1; }
git revert --no-edit "$MERGE_SHA"
git log -1 --format=%s     # confirm the subject is THIS revert (shared worktree); amend before push if not
git show --stat HEAD       # only kubernetes/apps/monitoring/otel-operator/app/helmrelease.yaml
git push
```

The pre-revert gate was dry-run 2026-12-14 (macOS zsh): the 0.28.1 squash `4d532122f…` (one file) passes the file test and is
then refused by the subject test (`(#595)`); merged PR 730's squash `f781681b…` (many files) prints `5.1 REFUSED: … is not the
#679 one-file squash`; an empty or `null` SHA prints `5.1 REFUSED: merge sha missing/malformed`. All refusals exit 1 before
`git revert` runs.

Safe while the operator is Ready. Nothing is forward-only (no CRD or schema change, no data). The revert rolls the 3 collector
pods once more (label back to 0.28.1) and regenerates the webhook cert once more.

### 5.2 Confirm the cluster is back

```bash
kubectl get hr otel-operator -n monitoring -o jsonpath='{.status.history[0].chartVersion}/{.status.history[0].status}'; echo   # 0.28.1/deployed
kubectl -n monitoring get pods -l app.kubernetes.io/component=opentelemetry-collector \
  -o 'custom-columns=N:.metadata.name,IMG:.status.containerStatuses[0].image,CHART:.metadata.labels.helm\.sh/chart'            # 0.162.0, chart 0.28.1
kubectl -n monitoring get ds otel-operator-daemon-collector -o jsonpath='{.status.numberReady}/{.status.desiredNumberScheduled}'; echo  # 3/3
```
Then re-run 4.3 and 4.4 with a fresh stamp: repeat the 3.3 loop with `0.28.1` in place of `0.29.1` (the `HR` test and the label grep).

### 5.3 The RollbackFailed trap — if the operator is NOT Ready

Symptom: operator pod CrashLoopBackOff / not Ready, HR `UpgradeFailed` then `RollbackFailed`, `failed` revisions in helm
history. A `git revert` alone will NOT converge, because every upgrade and rollback waits on a CR only a Ready operator can
settle (occurred once on this HR: F-97c88a5c).

1. **Diagnose (read-only):**
   ```bash
   kubectl -n monitoring get pods -l app.kubernetes.io/name=opentelemetry-operator
   kubectl -n monitoring logs deploy/otel-operator-opentelemetry-operator --tail=80 | grep -iE 'networkpolicy|i/o timeout|dial tcp|feature gate|forbidden|certificate|webhook'
   kubectl get netpol -n monitoring -o wide
   helm -n monitoring history otel-operator --max 5
   ```
2. **Unblock the operator (BREAK-GLASS direct mutation; operator approval recorded in the run log).** Only if
   `kubectl get netpol -n monitoring` lists `opentelemetry-operator`: `kubectl delete netpol opentelemetry-operator -n monitoring`.
   Do NOT delete the operator Deployment. Then `kubectl -n monitoring rollout status deploy/otel-operator-opentelemetry-operator --timeout=5m`.
3. **Revert in git** (5.1) if not already pushed.
4. **Clear Flux's exhausted retry counter and re-drive** (operator-approved; `docs/sops/application-update.md` wedge path):
   ```bash
   flux reconcile hr otel-operator -n monitoring --reset
   flux reconcile hr otel-operator -n monitoring --force
   ```
   If helm is left `pending-upgrade`/`pending-rollback`: `helm rollback otel-operator 74 -n monitoring --wait=false` (revision 74 =
   0.28.1 deployed, recorded in 2(b)), then `flux reconcile hr otel-operator -n monitoring --force`. Never roll back below
   revision 72 (0.26.1): older revisions predate the collector args pin.
5. Confirm with 5.2, then file a finding.

## 6) Interference notes

- **Execution class:** `risk: low`, `capability_change: false`, `rollback_class: git-revert`, no `autonomy_override` (the old
  `*opentelemetry-kube-stack*` deny rule no longer exists). Nightly-eligible once reviewed; ~25 min; no reboot; not exclusive.
- **edot-collector-0.167.0:** do NOT share a window. Both perturb the single telemetry path
  (daemon collectors -> edot -> ES); each plan's ES gates would read the other's gap. No ordering dependency exists (edot is
  not operator-managed, and the daemon collectors' OTLP exporter retries across an edot restart), so either may go first on
  separate nights. Conflict declared here and declared back by the edot plan (verified 2026-12-14).
- **Prometheus and ES are read by section 4:** `kube-prometheus-stack-94.7.1` is in `conflicts_with` (and is exclusive). Talos,
  Longhorn, Cilium, CoreDNS plans make the per-node gate unattributable (also listed).
- **Log gap:** ~10-30 s of pod logs per node during its collector roll (three nodes in sequence). Other same-window plans whose
  gates read ES log continuity must read outside those minutes.
- **Renovate notes defect (carried from 0.27.2, still open):** the release body is repo-wide; it mentions an operator bump
  (0.165.0) that does not ship in this chart. Do not read it as an operator upgrade.
- **Repo correction:** the superseded `otel-operator-0.27.2` plan's 4.2 gate required `renamed>=1` (a collector log line).
  Measured 2026-12-14 on a pod with a complete log since start: the line is never emitted by collector 0.162.0, so that gate
  would always fail. Any future plan copying it (including edot plans) should drop it. Equally, a `metrics-*` count of
  `resource.attributes.container.image.tag` cannot guard the DontEmitV0K8sConventions pin (k8sclusterreceiver emits that
  attribute natively); future plans must not use it as a pin guard.
- **Future hazard of the args pin** (carried over): when contrib promotes `processor.k8sattributes.DontEmitV0K8sConventions`
  to stable, the `-` override becomes a startup error. Not in this bump (collector stays 0.162.0).
- **AR-124 / F-51ed9a3a:** the collector image does not move, so this plan neither fixes nor affects that row.
