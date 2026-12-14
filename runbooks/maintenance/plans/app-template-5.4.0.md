---
plan_id: app-template-5.4.0
component: app-template               # bjw-s app-template chart, every consumer (type:oci HelmRepository flux-system/bjw-s)
pr: 712                               # Renovate "update app-template ( 5.3.0 -> 5.4.0 )": 80 files, CI green. Do NOT merge it:
                                      # it flips all 77 live releases in one reconcile (section 1.3). Close it after B3.
kind: chart
current: "app-template 5.3.0 on all 77 live HelmReleases (95 repo pins: 77 live + 18 not deployed), measured live 2026-12-14"
target: "app-template 5.4.0 (ghcr.io/bjw-s-labs/helm/app-template:5.4.0, OCI digest sha256:40269a78a91c82d942218a170e0f45060623566284e265e03562506287a884c1, created 2026-12-09T10:55:40Z; newest 5.x tag on 2026-12-14)"
update_type: minor
risk: low                             # MEASURED, not assumed (section 1.4): the rendered diff of all 77 live releases, on their
                                      # live values, is the `helm.sh/chart` label on 283 top-level objects and nothing else; no
                                      # pod template, Service, HTTPRoute, PVC or strategy field moves, so no pod restarts. The
                                      # old-chart render reproduces every live manifest (one explained exception, openclaw's
                                      # postRenderer). Breadth (77 helm upgrades) is handled by a canary + 3 batches, each gated
                                      # on generation/pod-UID equality. Rollback is a label-only git revert.
est_duration_min: 80                  # pre-checks + fleet render gate 12 . canary 10 . B1 10 . B2 10 . B3 10 . voice-link gate up to
                                      # 22 (HA does not restart, so the gate waits its full 15-min start_wait, then 6.5 min) .
                                      # close-out 6. Derived HUMAN-GATED + weekend_attended (cluster-core shared: envoy, etcd,
                                      # flux, gateway); 80 > the 70-min usable budget of nightly AND sat-attended, so it runs
                                      # only in a sun-attended slot (180 usable) or an operator now run (section 1.5).
needs_reboot: false
touches:
  namespaces: [ai, backup, databases, default, download, home-automation, media, monitoring,
               my-software-development, my-software-production, my-software-showcase, network, office]
  resources:
    - "helmrelease/* on app-template: all 77 live (list = `kubectl get helmrelease -A` filtered on spec.chart.spec.chart=app-template), in 4 commits: C0 canary 5, B1 27, B2 24, B3 21"
    - helmrelease/home-assistant          # B3. Label-only upgrade, the HA pod does NOT restart (section 1.4), but it is an HA chart
                                          # bump, so the voice-link step applies (post_apply_gates below, section 4.6)
    - helmrelease/openclaw                # B2. Label-only; its postRenderer patch is the one FIDELITY exception (section 1.4)
    - helmrelease/wyoming-ov              # B3. Label-only (StatefulSet metadata label); no pod is touched
    - helmrelease/cloudflared             # B2. Public edge connector, label-only, no pod roll
    - helmrelease/mosquitto               # B3. MQTT broker, label-only, no pod roll
    - "77 workloads (74 Deployment + 3 StatefulSet: iobroker, wyoming-ov, penpot-db): metadata label only; generation and pod UIDs unchanged (gated)"
    - "2 CronJobs (pallet-price-monitor, memory-machine-sort), 33 HTTPRoutes, 78 Services, 76 ServiceAccounts, 6 ServiceMonitors, 11 chart-rendered PVCs: metadata label only"
    - "95 x kubernetes/apps/**/helm{release,-release,release-ov}.yaml (the `version:` line under `chart: app-template`): 77 live + 3 not deployed that PR #712 also edits + 15 decommissioned dirs in Renovate ignorePaths (file-only, nothing reconciles)"
  shared:
    - flux                            # 77 helm-controller upgrades (default concurrency 4) and 77 new release Secrets, spread over 4 commits
    - etcd                            # the same writes; section 2 / 4.4 etcd gate runs before every batch
    - gateway/envoy                   # 33 HTTPRoutes get a metadata-label change (spec identical): Envoy Gateway re-translates, no config change
    - public-edge                     # network/cloudflared is a B2 consumer (label-only)
    - mqtt                            # home-automation/mosquitto is a B3 consumer (label-only)
    - home-assistant-smarthome        # home-automation/home-assistant, zigbee2mqtt, matter-server, otbr are B3 consumers (label-only)
    - monitoring                      # section 4 reads Prometheus (flux_resource_info, kube_deployment_labels, apiserver_request_total)
depends_on: []
conflicts_with:
  # 2026-12-14 final scheduler: pruned dead refs (executed/superseded/missing plan): dashcast-1.6.64, home-assistant-2026.11.3, nextcloud-mcp-0.202.1, nextcloud-mcp-0.206.0, nextcloud-mcp-0.213.2, nocodb-2026.10.1, penpot-cache-9.2, cilium-1.20.5, coredns-1.50.5, envoy-proxy-config-distroless-v1.40.0, envoy-proxy-config-distroless-v1.40.2
  # Plans that EDIT or ROLL one of the 77 consumers: a same-window roll reads as GEN_CHANGED in the section 4.1 gate
  # (a false rollback trigger) and a same-file edit would ride into or out of a batch commit.
  - absenty-drop-npm-runtime            # my-software-production/absenty (B1)
  - absenty-production-rebaseline       # rolls my-software-production/absenty (B1); already lists this plan in its own conflicts_with
  - float-tag-pinning                   # media/makemkv (B1)
  - makemkv-26.12.2                     # media/makemkv (B1)
  - mealie-3.32.0                       # office/mealie (B2)
  - memgraph-3.15.0                     # databases/memgraph (B2)
  - nextcloud-mcp-0.263.0               # same
  - otbr-0.4.0                          # home-automation/otbr (B3)
  - otbr-thread-rcp-recovery            # home-automation/otbr (B3)
  - paperclip-26.04                     # ai/paperclip (B2)
  - pgvector-fleet-1.0.0                # rolls office/affine-pg, office/sure-pg (B2) and affine (B2)
  - phonon-tts-0.8.2                    # ai/phonon-tts (B2)
  - redis-fleet-8.12.2                  # rolls databases/redis, office/affine-redis, office/sure-redis (B2), media/immich-redis, download/tube-archivist-redis (B1)
  - trmnl-ha-0.15.10                    # home-automation/trmnl-ha (B3)
  # Platform serialisation: a change to who/what applies the HelmReleases, or a roll under them, makes a batch failure unattributable.
  - helm-drift-detection                # vetted sat-attended:2026-12-19: asserts "no Helm upgrade" on the same 77 HRs; its P1->P2 warn-mode soak (section 6)
  - flux-oci-chart-sources              # vetted sun-attended:2026-12-20: etcd-gated Flux source refactor; stacking 77 helm upgrades voids its etcd gate
  - flux-reconciler-impersonation       # changes the identity that applies every HelmRelease
  - flux-fleet-0.65.0                   # rolls the Flux controllers that perform the upgrades
  - talos-linux-1.14.6                  # node roll: evicts every consumer (GEN unchanged but every pod replaced)
  - talos-power-tuning-ab               # node-level change, same reason
  - etcd-timeouts-5000-500              # control-plane timing change under a 77-upgrade write burst
  - longhorn-1.13.0                     # 11 chart-rendered PVCs and 43 RWO-Longhorn consumers
  - longhorn-priority-class-critical    # vetted sun-attended:2026-12-27 (exclusive)
  - envoy-gateway-1.10.1                # re-translates the 33 relabelled HTTPRoutes; an EG roll hides a route regression
  - mac-tooling-pins-2026-11            # moves the local helm the section 2 render gate uses
  # The window's instrument (section 4 reads Prometheus):
  - kube-prometheus-stack-94.7.1
exclusive: false
security_ref: null                    # no security driver: policy-cli finding list --grep app-template (2026-12-14) shows no security row
capability_change: false              # template-library bump; rendered objects byte-identical except the chart label (measured, section 1.4).
                                      # The new upstream feature (volumeMode Block) is used by no consumer (0 values set volumeMode).
rollback_class: git-revert            # one commit per batch, reverted alone; the revert is the mirror label-only upgrade. Nothing forward-only.
post_apply_gates: [ha-voice-link]     # B3 upgrades helmrelease/home-assistant (an HA chart bump: owner rule 2026-12-12), section 4.6 / 5
finding_refs: [F-fcf47456]            # ops-retro 2026-W51: "app-template 5.3.0->5.4.0 ... held by the max:patch rule but routed to no plan".
                                      # The 73 per-consumer "chart 5.3.0 -> 5.4.0 (minor)" version rows are sweep-owned and resolve on
                                      # their own when the pins move (section 3 close-out); they are NOT claimed here.
status: vetted   # 2026-12-14 final scheduler: vetted after full review (ready-for-go)
review: ready-for-go@2026-12-14   # full review 2026-12-14: ready-for-go, 0 blocking; premises PASS live
window: "sun-attended:2027-01-17"   # 2026-12-14 final scheduler: attended, operator GO required at the window (HUMAN-GATED weekend_attended, cluster-core); conflicts nearly every open plan; voice-link gate after B3; ALONE in the slot: nearly every open plan declares touches.shared monitoring, and a shared slot raises an INTERFERENCE warning (SOP maintenance-windows Test 3)
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/home-assistant-updates.md        # Step 9, voice link
  - docs/sops/longhorn-rwo-multi-attach.md      # strategy must not change (gated by the render gate + GEN check)
  - docs/sops/storage-safety.md                 # 11 chart-rendered PVCs are relabelled only; no step deletes or edits a PVC/PV
generated: "2026-12-14"
premises:
  # INVARIANT premises: none hard-codes a per-batch count, so they pass before, between and after the batches.
  # Each was run 2026-12-14 against the live cluster and returned the expected value.
  - id: fleet-on-known-versions
    why: >-
      Every app-template HelmRelease must sit on 5.3.0 or 5.4.0. Any other version means the batch sed (anchored on
      5.3.0) and the revert target are wrong for that consumer: re-plan.
    run: >-
      kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.spec.chart.spec.version}{"\n"}{end}'
      | grep '^app-template=' | cut -d= -f2 | sort -u | grep -v -e '^5.3.0$' -e '^5.4.0$' | wc -l
    expect_exact: "0"
  - id: every-consumer-deployed-and-ready
    why: >-
      Do not stack the bump on a failing or half-applied release: Helm waits for readiness, so an unready workload
      turns a label-only upgrade into a timeout + rollback. Counts rows NOT deployed+Ready (measured 0 of 77).
    run: >-
      kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.status.history[0].chartVersion}={.status.history[0].status}={.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}'
      | grep '^app-template=' | grep -v '=deployed=True$' | wc -l
    expect_exact: "0"
  - id: fleet-is-nonempty
    why: >-
      Guards the two zero-count premises above against an empty read (kubectl returning nothing reads 0 bad rows).
      77 consumers on 2026-12-14.
    run: >-
      kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}{"\n"}{end}'
      | grep -c '^app-template$'
    expect_matches: '^[6-9][0-9]$'
  - id: repo-pins-only-known
    why: >-
      The batch sed rewrites exactly `      version: 5.3.0` under `chart: app-template`. A pin on any other version
      (a new consumer on another line) would be skipped silently and is not covered by the section 2 render gate.
    run: >-
      grep -rh -A1 'chart: app-template' kubernetes/apps
      | grep '^      version:' | grep -v -e ' 5.3.0$' -e ' 5.4.0$' | wc -l
    expect_exact: "0"
  - id: target-chart-published
    why: "The target must still resolve from the OCI registry the bjw-s HelmRepository points at; a yanked tag fails every upgrade."
    run: helm show chart oci://ghcr.io/bjw-s-labs/helm/app-template --version 5.4.0
    expect_contains: "version: 5.4.0"
  - id: no-uninstall-remediation
    why: >-
      A failed upgrade must remediate by ROLLBACK, never uninstall: 11 PVCs are chart-rendered and carry no
      helm.sh/resource-policy keep annotation, so an uninstall would delete them. Measured: 33 HRs strategy rollback,
      44 default (rollback), 0 uninstall.
    run: >-
      kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.spec.upgrade.remediation.strategy}{"\n"}{end}'
      | grep '^app-template=' | grep -c '=uninstall$'
    expect_exact: "0"
  - id: one-postrenderer-in-the-fleet
    why: >-
      The section 2 render gate cannot see Flux postRenderers, so a consumer with one fails FIDELITY. Exactly one
      has one today (ai/openclaw, progressDeadlineSeconds) and section 2 checks that exception by name. A second
      one means a second unexplained FIDELITY reading: re-plan.
    run: >-
      kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.spec.postRenderers}{"\n"}{end}'
      | grep '^app-template=' | grep -vc '=$'
    expect_exact: "1"
  - id: openclaw-postrenderer-is-progress-deadline
    why: The one FIDELITY exception allowed in section 2 is exactly this patch; anything else is unexplained.
    run: kubectl get helmrelease -n ai openclaw -o jsonpath='{.spec.postRenderers[0].kustomize.patches[0].patch}' | grep -c progressDeadlineSeconds
    expect_exact: "1"
---

# app-template fleet: bjw-s app-template chart 5.3.0 -> 5.4.0 (77 live consumers)

## 1) Summary & why held

### 1.1 What changes
One line per file, `version: 5.3.0` -> `version: 5.4.0` under `chart: app-template`, in 95 files, applied as four
commits (canary C0 + batches B1, B2, B3) so a surprise is localised to one batch. Every live consumer gets a Helm
upgrade whose only rendered change is the `helm.sh/chart` label on its top-level objects.

### 1.2 Why held
`runbooks/auto-update-policy.yaml` rule `*app-template*` (`max: patch`) sends every minor to the PLAN lane: "minor+
goes through the PLAN lane with a rendered diff (helm template, old chart vs new, across all consumers) before it
moves". `auto-update.py` (snapshot 2026-12-14 09:03) holds PR #712 with `gate: policy`. `coverage.py` lists all 75
chart rows under `max_rule_fallback` `status: hold` ("no stable-channel oracle exists for a CHART"), so Step 0 will
never apply it. No plan existed: F-fcf47456. This plan is that rendered diff, plus the staged execution.

### 1.3 Do not merge PR #712
#712 edits 80 files (CI: Flate Render Gate, Flux Local Diff helmrelease/kustomization all SUCCESS) and would
upgrade all 77 releases in one reconcile. That is exactly what the deny rule exists to prevent. This plan's
batch commits replace it; close #712 at the end (section 3 close-out). The plan also bumps the 15 decommissioned
files that Renovate's `ignorePaths` skips, as `app-template-5.3.0` did, so the repo stays on one chart version.

### 1.4 Upstream evidence and the measured rendered diff
app-template 5.4.0 only bumps its `common` library dependency to 5.4.0 (Chart.yaml `artifacthub.io/changes`:
"Upgraded the common library to v5.4.0"). The common 5.4.0 changelog, read from the pulled chart:
- added: "volumeMode (Filesystem | Block) for persistentVolumeClaim (including existingClaim), ephemeral and
  statefulset volumeClaimTemplates. Block items are attached to containers as volumeDevices". New, opt-in, and
  unused here: no consumer's values set `volumeMode`.
- fixed: "loader.generate failing when .Values is Helm's own Values type (no .Values.common)".
- fixed: "Removed duplicate _enabled_roles.tpl from lib/pvc".
- fixed: "slow rendering of many Routes, Ingresses, Services, ServiceAccounts and ListenerSets. Each object is now
  built once". This is the one change that touches the render path of objects we use (Service, HTTPRoute,
  ServiceAccount), which is why the gate below compares rendered objects, not changelogs.

`kubeVersion` is unchanged (chart `>=1.28.0-0`, common `>=1.31.0-0`; cluster v1.36.0). No values-schema key was
removed or renamed (the only schema/value addition is `volumeMode`). No breaking change is announced.

**Rendered diff, measured 2026-12-14** with `runbooks/app-template-render-diff.py --from 5.3.0 --to 5.4.0`
(renders each release's live `helm get values` with both charts at kube v1.36.0 and the cluster's API versions):

| consumers | class | flags | note |
|---|---|---|---|
| 75 | LABEL_ONLY | - | |
| 1 (`default/echo-server`) | LABEL_ONLY | TPL | its `{{ .Release.Name }}` hostname is intentional (as in 5.3.0) |
| 1 (`ai/openclaw`) | LABEL_ONLY | FIDELITY, TPL | FIDELITY path is exactly `Deployment/openclaw:.spec.progressDeadlineSeconds`, the HR's own Flux postRenderer patch, which the script cannot apply; applied identically under both charts |
| 0 | POD_TEMPLATE / OTHER / CRON_TEMPLATE / RENDER_FAIL / SELECTOR / TSC / ADD / DEL | | |

An independent re-measurement (plain `helm template` + a semantic YAML diff) agreed: 283 objects (74 Deployment,
3 StatefulSet, 2 CronJob, 78 Service, 76 ServiceAccount, 33 HTTPRoute, 11 PVC, 6 ServiceMonitor), zero semantic
differences once `helm.sh/chart` is set aside. The chart label is on top-level `metadata.labels` only, never on a pod
template, so no Deployment/StatefulSet generation changes and no pod restarts. The textual diff also reorders the
three PVC documents of `my-software-development/absenty` (same objects, same specs; ordering is irrelevant to Helm).

The gate CAN fail: with a copy of the 5.4.0 chart mutated to inject `hostname:` into the pod spec, the same command
printed `POD_TEMPLATE Deployment/echo-server:.spec.template.spec.hostname` and `GATE_FAIL`.

Two further facts behind "no restart":
- 11 consumers carry a `kubectl.kubernetes.io/restartedAt` pod-template annotation from an old `kubectl rollout
  restart` (home-assistant, traccar, cloudflared, openclaw, mcpo, arag-web, vaultwarden, docs-site, both icloud-docker).
  Helm does not own that field and keeps it: home-assistant's annotation (2026-09-05) has survived every upgrade up to
  revision 75 (2026-12-11). docs-site is in the canary to re-prove it.
- 43 app-template Deployments mount an RWO Longhorn PVC; all 43 are `Recreate` or `maxSurge: 0` today. Any
  strategy change would show as `OTHER` in the render gate and as `GEN_CHANGED` in section 4.1; neither appears.

### 1.5 Risk verdict and window
Risk low by the measured criterion: the rendered diff is empty except the chart label. What remains is breadth (77
upgrades, 77 new release Secrets) on an etcd that was unstable last week (failed lease calls 84 in the last 6 h on
2026-12-14, against 1,000 to 1,300 per 6 h the week before); the batches and the per-batch etcd gate address it.
Because B3 upgrades `helmrelease/home-assistant`, the plan carries the voice-link step and is therefore never
pre-approved: it needs an operator GO whatever its risk.

Derived class HUMAN-GATED + weekend_attended (cluster-core shared: envoy, etcd, flux, gateway); 80 min exceeds the
nightly and sat-attended usable budget (70). Runs only in a sun-attended slot (180 usable) or an operator now run.
Slots: not sun-attended:2026-12-20 (flux-oci-chart-sources, conflicts), not sun-attended:2026-12-27
(longhorn-priority-class-critical, exclusive); first free sun-attended is 2027-01-03. Alternative: split so
C0+B1+B2 (no HA, about 50 min) fits a 70-min sat-attended slot and B3 + voice-link runs separately.
(Measured 2026-12-14 with `maintenance-plan.py --json --coverage-json <snapshot> --skip-coverage`: class
HUMAN-GATED, `weekend_why: cluster-core shared: envoy,etcd,flux,gateway`, SD-11 "est_duration_min 80 exceeds the
nightly budget 70"; usable budgets from `runbooks/maintenance-windows.yaml`, duration_min - 20 Step 0 reserve.
`sat-attended:2026-12-19` is also full: plex-1.43.6.11212 + helm-drift-detection.)

**Resume rule.** If the per-batch etcd gate (or a split) stops the run after C0/B1/B2, the next window takes its
section 2 a) count, 2 c) `--expect-labels` and 2 d) `flux_resource_info` expectations from the section 4 table row of
the LAST LANDED batch (not "77 app-template=5.3.0"), re-takes the 2 c) baselines fresh, and skips every batch whose
files already read `version: 5.4.0`: `xargs grep -L '^      version: 5\.4\.0$' < "$B/<N>.files" | wc -l` prints 0
for a landed batch (skip it), its file count for an untouched one, anything between = a half-landed batch -> STOP
(dry-tested 2026-12-14 on scratch copies: 2 / 1 / 0).

## 2) Pre-checks (all must PASS; any FAIL = do not start)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
B=/private/tmp/claude-501/app-template-5.4.0; mkdir -p "$B"
.venv/bin/python3 runbooks/plan-premises.py app-template-5.4.0 --require-premises    # PASS: every premise PASS, no REFUSED line
git status --short -- kubernetes/apps | grep -c 'helm' ; true                         # PASS: 0 (no foreign edit in any consumer file; else STOP, it would ride along)
```

**a) Step 0 did not move the fleet.** Re-read after Step 0 of the window:
```bash
kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.spec.chart.spec.version}{"\n"}{end}' | grep '^app-template=' | sort | uniq -c
# PASS: "77 app-template=5.3.0" (a different count of 5.3.0 = a consumer was added/removed: re-run b) and recompute the section 4 table)
```

**b) Fleet render gate, fresh, on live values** (2-3 min; values and renders contain real hostnames, so they stay in `$B`):
```bash
kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name}={.spec.chart.spec.chart}{"\n"}{end}' \
  | grep '=app-template$' | cut -d= -f1 | sort > "$B/all.hr"; wc -l < "$B/all.hr"                       # PASS: 77
grep -v '^ai/openclaw$' "$B/all.hr" > "$B/noclaw.hr"
.venv/bin/python3 runbooks/app-template-render-diff.py --from 5.3.0 --to 5.4.0 --out "$B/render" \
  --only-file "$B/noclaw.hr" --expect LABEL_ONLY --allow-flag TPL > "$B/render.txt"; echo "rc=$?"; tail -2 "$B/render.txt"
# PASS: rc=0, "TOTALS LABEL_ONLY=76   FLAGS TPL=1", "GATE_PASS" (measured 2026-12-14).
# FAIL: rc=1 + "GATE_FAIL <ns/name>": read that row (POD_TEMPLATE = restart, OTHER = Service/route/PVC change,
#   FIDELITY = values not reproducible, RENDER_FAIL) -> STOP, re-plan.
.venv/bin/python3 runbooks/app-template-render-diff.py --from 5.3.0 --to 5.4.0 --out "$B/render-oc" --only ai/openclaw > /dev/null
python3 -c "import json,sys;r=[x for x in json.load(open(sys.argv[1])) if x['name']=='openclaw'][0];print('OC_OK' if r['class']=='LABEL_ONLY' and r.get('fidelity_paths')==['Deployment/openclaw:.spec.progressDeadlineSeconds'] and set(r['flags'])<={'FIDELITY','TPL'} else 'OC_BAD', r['class'], r['flags'], r.get('fidelity_paths'))" "$B/render-oc/summary.json"
# PASS: "OC_OK LABEL_ONLY ['FIDELITY', 'TPL'] ['Deployment/openclaw:.spec.progressDeadlineSeconds']" (measured).
# FAIL: OC_BAD (any other class, flag or fidelity path) -> exclude openclaw from B2 and re-plan it alone.
```

**c) Baselines** (the section 4 gates compare against these):
```bash
.venv/bin/python3 runbooks/app-template-render-diff.py --snapshot-workloads "$B/wl-before.json"   # PASS: "SNAPSHOT workloads=77"
.venv/bin/python3 runbooks/app-template-render-diff.py --compare-workloads "$B/wl-before.json" --expect-labels 'app-template-5.3.0=77'
# PASS: "SAME_GEN workloads=77 pods_replaced_same_gen=0"
DIG='import sys,json,hashlib
for o in sorted(json.load(sys.stdin)["items"],key=lambda o:(o["metadata"]["namespace"],o["metadata"]["name"])):
    print(o["metadata"]["namespace"],o["metadata"]["name"],hashlib.sha256(json.dumps(o["spec"],sort_keys=True).encode()).hexdigest()[:16])'
kubectl get httproute -A -o json | python3 -c "$DIG" > "$B/routes-before.txt"; wc -l < "$B/routes-before.txt"   # PASS: > 0
kubectl get svc -A -o json       | python3 -c "$DIG" > "$B/svc-before.txt";    wc -l < "$B/svc-before.txt"      # PASS: > 0
kubectl get pvc -A -o json       | python3 -c "$DIG" > "$B/pvc-before.txt";    wc -l < "$B/pvc-before.txt"      # PASS: > 0
```

**d) etcd and platform calm** (Prometheus; the same helper is reused in section 4):
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 39090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
pq() { curl -s http://127.0.0.1:39090/api/v1/query --data-urlencode "query=$1" \
  | python3 -c "import sys,json;r=json.load(sys.stdin)['data']['result'];print(' '.join(x['metric'].get('revision',x['metric'].get('label_helm_sh_chart',''))+'='+x['value'][1] for x in r) or 'EMPTY')"; }
pq 'sum(increase(apiserver_request_total{resource="leases",code=~"5.."}[6h]))'    # PASS: a number < 500 (measured =84); EMPTY = scrape broken -> FAIL
pq 'sum(increase(apiserver_request_total{resource="leases",code=~"5.."}[30m]))'   # PASS: < 42 (measured =0)
pq 'count(ALERTS{alertname="EtcdLeaseRenewalErrorsHigh"}) or vector(0)'          # PASS: =0
pq 'count by(revision)(flux_resource_info{kind="HelmRelease",source_name="bjw-s",ready="True"})'   # PASS: 5.3.0=77
pq 'count(kube_deployment_spec_replicas != kube_deployment_status_replicas_available) or vector(0)' # PASS: =0 (measured 0)
kill $PF 2>/dev/null
```

**e) Voice-link baseline** (dry run, presses nothing): a satellite that is ALREADY without a link would make the
section 4.6 gate exit 1 and force a pointless rollback of B3.
```bash
python3 runbooks/lib/ha-voice-link-gate.py run --record "$B/voice-baseline.json"; echo "rc=$?"
# PASS: rc=0 and last line "HA-VOICE-LINK: PASS ...". rc=1 or 2: run C0/B1/B2 only, leave B3 for a later window
#   (record why); B3 must start from a PASS baseline.
```

## 3) Steps

Four commits, each followed by its section 4 gate before the next starts. File lists are built from the repo, not
typed. Commit with `--only` and check the subject every time (shared worktree: another session currently has
`kubernetes/apps/ai/openclaw/app/skills-configmap.sops.yaml` dirty and it must NOT ride along).

The sed and the list commands were dry-tested 2026-12-14 with BSD sed on scratch copies: every one of the 95 files
holds exactly one `^      version: 5\.3\.0$` line, and the diff of a test copy was exactly
`<       version: 5.3.0` / `>       version: 5.4.0`.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
B=/private/tmp/claude-501/app-template-5.4.0
BUMP='s/^      version: 5\.3\.0$/      version: 5.4.0/'
grep -rl 'chart: app-template' kubernetes/apps | sort > "$B/all.files"
printf '%s\n' kubernetes/apps/default/echo-server/app/helmrelease.yaml kubernetes/apps/monitoring/docs-site/app/helmrelease.yaml \
  kubernetes/apps/my-software-development/absenty/app/helmrelease.yaml kubernetes/apps/my-software-development/splitfairy-test/app/helmrelease.yaml \
  kubernetes/apps/home-automation/pallet-price-monitor/app/helmrelease.yaml | sort > "$B/c0.files"
comm -23 "$B/all.files" "$B/c0.files" > "$B/rest.files"
grep -E '^kubernetes/apps/(my-software-development|my-software-production|my-software-showcase|backup|download|media|monitoring)/' "$B/rest.files" > "$B/b1.files"
grep -E '^kubernetes/apps/(ai|office|databases|network)/' "$B/rest.files" > "$B/b2.files"
grep -E '^kubernetes/apps/home-automation/' "$B/rest.files" > "$B/b3.files"
wc -l < "$B/all.files"; wc -l < "$B/c0.files"; wc -l < "$B/b1.files"; wc -l < "$B/b2.files"; wc -l < "$B/b3.files"
# PASS (dry-tested): 95 / 5 / 41 / 27 / 22  (41 = 27 live + 14 not deployed; 27 = 24 live + 3 decommissioned; 22 = 21 live + 1 decommissioned)
```

Per batch `N` in `c0 b1 b2 b3`, with its message line from the table below:
```bash
N=c0; MSG="chore(app-template): chart 5.3.0 -> 5.4.0, C0 canary (echo-server, docs-site, absenty-dev, splitfairy-test, pallet-price-monitor)"
while IFS= read -r f; do sed -i '' "$BUMP" "$f"; done < "$B/$N.files"
xargs git diff -- < "$B/$N.files" | grep -E '^[-+] ' | sort | uniq -c
# PASS: exactly two rows, "<k> -      version: 5.3.0" and "<k> +      version: 5.4.0", k = wc -l of $N.files (5/41/27/22).
#   Any other -/+ line is a foreign hunk in a batch file -> STOP (--only would commit it).
printf '%s\n\n%s\n' "$MSG" "Plan app-template-5.4.0 (F-fcf47456). Rendered diff = helm.sh/chart label only (runbooks/app-template-render-diff.py, 77/77)." > "$B/msg-$N.txt"
xargs git commit --only -F "$B/msg-$N.txt" -- < "$B/$N.files"
git show --stat HEAD | tail -1; git log -1 --format=%s
# PASS: "<k> files changed, <k> insertions(+), <k> deletions(-)" and the subject is $MSG verbatim. If the subject is
#   not yours (message swap), `git commit --amend -F "$B/msg-$N.txt"` BEFORE pushing.
git push; git rev-parse HEAD > "$B/sha-$N.txt"; date -u +%Y-%m-%dT%H:%M:%S+00:00 > "$B/pushed-$N.txt"
```

| N | message subject | live HRs | consumers |
|---|---|---|---|
| c0 | `chore(app-template): chart 5.3.0 -> 5.4.0, C0 canary (echo-server, docs-site, absenty-dev, splitfairy-test, pallet-price-monitor)` | 5 | Deployment, Service, ServiceAccount, ServiceMonitor, HTTPRoute (echo-server, absenty), 3 chart-rendered PVCs (absenty-dev), a CronJob (pallet-price-monitor), a restartedAt annotation (docs-site) |
| b1 | `chore(app-template): chart 5.3.0 -> 5.4.0, B1 (my-software-*, backup, download, media, monitoring)` | 27 | self-built apps, iCloud backups, download, media |
| b2 | `chore(app-template): chart 5.3.0 -> 5.4.0, B2 (ai, office, databases, network)` | 24 | incl. openclaw (postRenderer), cloudflared (public edge), vaultwarden, penpot-db StatefulSet |
| b3 | `chore(app-template): chart 5.3.0 -> 5.4.0, B3 (home-automation)` | 21 | incl. home-assistant, zigbee2mqtt, mosquitto, matter-server, otbr, iobroker + wyoming-ov StatefulSets |

Before B1, B2 and B3, re-run the two etcd queries of section 2 d (30 m window): above 42 failed lease calls in
30 minutes, stop and leave the remaining batches for a later window (record the values).

If after 10 minutes a batch's HR count (section 4.2) has not moved at all, run `flux reconcile source git
flux-system` once (fetch only). Never force-reconcile the HelmReleases.

After B3's section 4 gates pass, run the voice-link gate (section 4.6) with `MERGED_AT=$(cat "$B/pushed-b3.txt")`.

**Close-out (after B3 and 4.6 pass):**
```bash
source runbooks/lib/sweep-pg-dsn.sh && sweep_pg_dsn_up
# FIRST (section 6 (3)): if the coverage.py/ops-retro.py routing gap is still open, `policy-cli.py finding add` it and
#   note the new id as F-<new>; it goes into the close reason below.
.venv/bin/python3 runbooks/policy-cli.py finding close F-fcf47456 --reason "app-template 5.4.0 fleet plan executed in 4 batches (C0/B1/B2/B3); held minor now planned+landed; tooling half filed as F-<new>" --commit "$(cat "$B/sha-b3.txt")"
# PASS: the close is confirmed (read the WHOLE output, not its last line). `--reason` is required
#   (`finding close --help`: "--reason REASON ... Required"); without it argparse exits 2 and the finding stays open.
sweep_pg_dsn_down
gh pr close 712 --comment "Superseded by the staged app-template-5.4.0 plan: commits $(cat "$B/sha-c0.txt" "$B/sha-b1.txt" "$B/sha-b2.txt" "$B/sha-b3.txt" | cut -c1-9 | tr '\n' ' ')"
grep -rh -A1 'chart: app-template' kubernetes/apps | grep -c '^      version: 5.4.0$'     # PASS: 95
rm -rf "$B/render" "$B/render-oc"                                                         # contain real hostnames
```
The 73 per-consumer version rows (`<consumer>: chart 5.3.0 -> 5.4.0 (minor)`) are sweep-owned and resolve at the
next sweep; check that they are gone then. Retire this plan file in a follow-up commit.

## 4) Verification (after EACH batch; numbers are cumulative)

| after | HR rows `5.4.0=deployed=True` / `5.3.0=deployed=True` | `--expect-labels` (workloads) | `kube_deployment_labels` 5.4.0 / 5.3.0 |
|---|---|---|---|
| C0 | 5 / 72 | `app-template-5.3.0=73 app-template-5.4.0=4` | 4 / 70 |
| B1 | 32 / 45 | `app-template-5.3.0=46 app-template-5.4.0=31` | 31 / 43 |
| B2 | 56 / 21 | `app-template-5.3.0=21 app-template-5.4.0=56` | 55 / 19 |
| B3 | 77 / 0 | `app-template-5.4.0=77` | 74 / 0 |

(Baseline measured 2026-12-14: 77 HRs, 77 workloads = 74 Deployments + 3 StatefulSets, `kube_deployment_labels`
`app-template-5.3.0=74`. If section 2 a) showed a different fleet, recompute the rows before starting.)

### 4.1 CONTENTS ASSERTION: the new chart landed on exactly the batch, and nothing re-rolled
CONTENTS ASSERTION: every workload carries the expected chart label and its `metadata.generation` and pod UIDs equal
the section 2 c) baseline, measured by:
```bash
.venv/bin/python3 runbooks/app-template-render-diff.py --compare-workloads "$B/wl-before.json" \
  --expect-labels 'app-template-5.3.0=73 app-template-5.4.0=4'; echo "rc=$?"     # the row of the batch just applied
```
PASS: rc=0, `CHART_LABELS ...` then `SAME_GEN workloads=77 ...`. FAIL (rc=1): `LABELS_MISMATCH want ... got ...`
(not applied yet, or applied to the wrong set; poll 4.2 first), `GEN_CHANGED <ns>/<kind>/<name> n -> n+1` (a pod
template or strategy moved, contradicting the render gate: section 5 for that batch), `GONE`/`NEW`, or
`COMPARE_FAIL empty baseline`. Measured negative control 2026-12-14: before any change, the C0 row printed
`LABELS_MISMATCH want 'app-template-5.3.0=73 app-template-5.4.0=4' got 'app-template-5.3.0=77'`, `COMPARE_FAIL`,
rc=1. `POD_REPLACED_SAME_GEN` is informational (eviction, crash, node), not chart-caused. Why this and not HR Ready:
`Ready=True` can be the OLD revision's condition; the label cannot.

Known non-chart GEN_CHANGED sources (identify the cause before reverting a batch; full list in section 6):
`monitoring/docs-site-refresh` (CronJob `30 5 * * *` Europe/Berlin, `rollout restart deployment/docs-site`) moves
`monitoring/Deployment/docs-site` (C0) in any window spanning 05:30 Berlin; and the 18 Reloader-annotated consumers
roll on a watched Secret/ConfigMap change. A GEN_CHANGED whose only pod-template change is a new
`kubectl.kubernetes.io/restartedAt` value or a Reloader annotation is not the chart.

### 4.2 Helm state per release (poll until converged, at most 20 min, re-reading each time)
```bash
kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.status.history[0].chartVersion}={.status.history[0].status}={.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' \
  | grep '^app-template=' | sort | uniq -c
```
PASS (after C0): `5 app-template=5.4.0=deployed=True` and `72 app-template=5.3.0=deployed=True`, nothing else.
FAIL: a `=failed=` or `=False` row (`kubectl describe helmrelease -n <ns> <name>`, then section 5), or the 5.3.0
count still above the table after 20 minutes.

### 4.3 CONTENTS ASSERTION: traffic and storage objects are unchanged in spec
CONTENTS ASSERTION: HTTPRoute, Service and PVC spec digests equal the section 2 c) baseline (the 5.4.0 fix that
rebuilds Routes/Services/ServiceAccounts is the one code path that touches them):
```bash
kubectl get httproute -A -o json | python3 -c "$DIG" | diff - "$B/routes-before.txt" && echo ROUTES_SAME || echo ROUTES_CHANGED
kubectl get svc -A -o json       | python3 -c "$DIG" | diff - "$B/svc-before.txt"    && echo SVC_SAME    || echo SVC_CHANGED
kubectl get pvc -A -o json       | python3 -c "$DIG" | diff - "$B/pvc-before.txt"    && echo PVC_SAME    || echo PVC_CHANGED
kubectl get httproute,svc,pvc -A -l helm.sh/chart=app-template-5.4.0 --no-headers | wc -l   # non-empty control: > 0 after C0 (measured 0 before)
```
PASS: `ROUTES_SAME`, `SVC_SAME`, `PVC_SAME` and a non-zero last count (0 means the label never landed, which voids the
three lines above). FAIL: any `*_CHANGED` with its diff line. Another change landing in the same window (a PVC resize,
a new route) also trips it; `conflicts_with` is wide for that reason; identify the object before blaming the chart.

Measured 2026-12-14 (reviewer, re-measured by the planner): two reads 75 s apart gave 107 httproutes / 233 svc /
126 pvc, all SAME (the digest is stable with no change). Negative control: diffing the live digest against a copy of
the baseline with one hash overwritten printed ROUTES_CHANGED in this exact `diff - file && echo SAME || echo
CHANGED` form. No pod-owned (ephemeral) PVCs exist (0 PVCs with a Pod ownerReference), so pod churn cannot add or
remove PVC rows during a batch.

### 4.4 Prometheus gates
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 39090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
# pq() as defined in section 2 d)
pq 'count by(revision)(flux_resource_info{kind="HelmRelease",source_name="bjw-s",ready="True"})'
pq 'count(flux_resource_info{kind="HelmRelease",source_name="bjw-s",ready!="True"}) or vector(0)'
pq 'count by(label_helm_sh_chart)(kube_deployment_labels{label_helm_sh_chart=~"app-template-.*"})'
pq 'count(kube_deployment_spec_replicas)'
pq 'count(kube_deployment_spec_replicas != kube_deployment_status_replicas_available) or vector(0)'
pq 'sum(increase(apiserver_request_total{resource="leases",code=~"5.."}[30m]))'
pq 'count(ALERTS{alertname="FluxResourceNotReady",alertstate="firing",kind="HelmRelease"}) or vector(0)'
kill $PF 2>/dev/null
```
CONTROL: metric flux_resource_info — first query; its `revision` label is the chart version (measured 2026-12-14:
`5.3.0=77`). PASS after C0 `5.3.0=72 5.4.0=5`, after B1 `5.3.0=45 5.4.0=32`, after B2 `5.3.0=21 5.4.0=56`, after
B3 `5.4.0=77`. FAIL: a residual 5.3.0 above the row, or `EMPTY` (flux-operator scrape broken; every later reading is
void; a nonexistent `revision="9.9.9"` measured EMPTY). Second query PASS `=0`.
CONTROL: metric kube_deployment_labels — third query, the table's last column (baseline `app-template-5.3.0=74`).
FAIL: a lower 5.4.0 count (not re-rendered) or a higher one (foreign roll).
CONTROL: metric kube_deployment_spec_replicas — fourth query is the non-empty control (measured 184); `EMPTY` voids
the fifth.
CONTROL: metric kube_deployment_status_replicas_available — fifth query PASS `=0` (measured 0). A positive number
names a Deployment short of replicas: drop the `count()` to see which; if it is a consumer, section 5.
CONTROL: metric apiserver_request_total — sixth query, the etcd gate: PASS < 42 (measured 0). Above: finish the
current batch's gates, then stop and leave the remaining batches.
CONTROL: alertname FluxResourceNotReady — must not fire for any HelmRelease 15 minutes after each batch (measured
2026-12-14: only a `HelmRepository/open-webui` row pending, which the `kind=` matcher excludes). Its `for: 15m` makes
the positive readings above the primary gate and this the backstop.
CONTROL: alertname EtcdLeaseRenewalErrorsHigh — must stay inactive through the window (section 2 d).

### 4.5 Canary-specific assertions (after C0 only)
- echo-server's intentional template: `kubectl get httproute -n default echo-server -o jsonpath='{.spec.hostnames[0]}'`
  starts with `echo-server.` (PASS) and contains no `{{` (FAIL = the hostname was double-evaluated). It is also
  covered by ROUTES_SAME.
- docs-site's restartedAt annotation survived:
  `kubectl get deploy -n monitoring docs-site -o jsonpath='{.spec.template.metadata.annotations.kubectl\.kubernetes\.io/restartedAt}'`
  prints a timestamp (PASS). Empty = Helm removed it; the generation check in 4.1 would have caught the resulting roll.
- pallet-price-monitor CronJob: `kubectl get cronjob -n home-automation pallet-price-monitor -o jsonpath='{.metadata.labels.helm\.sh/chart} {.spec.suspend}'`
  PASS `app-template-5.4.0 false` (the job template is identical per the render gate).

### 4.6 Voice link (after B3; mandatory, owner decision 2026-12-12, `docs/sops/home-assistant-updates.md` Step 9)
B3 does not restart Home Assistant (4.1 proves the HA pod UID is unchanged), but it is an HA chart bump, so the step
runs. Expect the gate to find no HA start after `MERGED_AT`, wait its 15-minute `start_wait_s`, then judge 6.5
minutes after its own start:
```bash
MERGED_AT=$(cat "$B/pushed-b3.txt")
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before "$MERGED_AT" --record "$B/voice.json"; echo "rc=$?"
```
exit 0 (PASS/REPAIRED) -> continue to the close-out. exit 1 (a satellite still without link) -> section 5 for B3,
then the after-rollback gate there. exit 2 (UNKNOWN) -> the owner is already notified; NO rollback on an unknown.
Record the gate's last line (`HA-VOICE-LINK: ...`) in the execution record (`autonomy-record.py record --notes`)
and keep the `--record` JSON with the run notes. Never restart HA core as a repair.

## 5) Rollback

Everything is git-tracked; there is no migration, no data change and no pod roll in either direction. Each batch
reverts alone (newest first if several have landed):
```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
B=/private/tmp/claude-501/app-template-5.4.0
N=b3                                                    # or b2 / b1 / c0: the failing batch
# Plain revert first; the sequencer refuses it (rc 128, "your local changes would be overwritten by revert") on ANY
# staged change in the shared index, even in an unrelated file. The fallback after `||` then commits ONLY the batch
# files and leaves the foreign staged hunk staged and uncommitted. Dry-tested 2026-12-14 in a scratch repo:
# foreign file staged -> plain revert rc=128, fallback rc=0, subject "Revert app-template batch b3", foreign file still
# staged, no sequencer state left; clean index -> plain revert, subject 'Revert "..."'.
git revert --no-edit "$(cat "$B/sha-$N.txt")" || { git revert --no-commit "$(cat "$B/sha-$N.txt")" && xargs git commit --only -m "Revert app-template batch $N" -- < "$B/$N.files"; }
git show --stat HEAD | tail -1; git log -1 --format=%s  # PASS: 22 / 27 / 41 / 5 files; subject "Revert \"chore(app-template): ...\""
                                                        #   (or "Revert app-template batch $N" via the fallback)
git push; date -u +%Y-%m-%dT%H:%M:%S+00:00 > "$B/reverted.txt"
# confirm the cluster is back: the "before" row of the section 4 table for the reverted batch
kubectl get helmrelease -A -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.status.history[0].chartVersion}={.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' | grep '^app-template=' | sort | uniq -c
.venv/bin/python3 runbooks/app-template-render-diff.py --compare-workloads "$B/wl-before.json" --expect-labels '<row before the reverted batch>'   # PASS: SAME_GEN
```
**If B3 was reverted** (any reason, including a voice-link exit 1): the revert is itself an HA chart change, so run
the gate once more, after the revert has rolled (never a second rollback):
```bash
REVERTED_AT=$(cat "$B/reverted.txt")
python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$REVERTED_AT" --record "$B/voice-rollback.json"
```
and record its `HA-VOICE-LINK: ...` line.

- Reverting is the mirror of the forward move (a label-only Helm upgrade back to 5.3.0). Helm releases carry
  `maxHistory: 1` on 14 consumers, so `helm rollback` cannot reach the old chart; git revert is the path
  (`application-update.md`).
- An HR stuck after exhausted remediation retries: after the revert is pushed,
  `flux reconcile helmrelease -n <ns> <name> --force`; for `pending-upgrade`,
  `helm rollback <release> <last-deployed-rev> -n <ns> --wait=false`, then reconcile. Per consumer, never fleet-wide.
- No remediation strategy is `uninstall` (premise `no-uninstall-remediation`), so a failed upgrade cannot delete the
  11 chart-rendered PVCs. Do NOT delete or edit any PVC/PV as part of a rollback (`docs/sops/storage-safety.md`).
- A GEN_CHANGED on one consumer that the render gate did not predict: revert that batch, then re-run section 2 b) for
  that consumer alone and attach the `render.diff` (from `$B/render/consumers/<ns>__<name>/`) to F-fcf47456 with
  `policy-cli.py finding detail`, not to git (it contains real hostnames).

## 6) Interference notes

- **Nothing restarts.** No consumer pod is replaced by this plan (render gate + 4.1). That includes home-assistant,
  wyoming-ov and the voice-support pods, openclaw (no announcement needed, no OpenClaw cron is interrupted) and
  cloudflared. A `GEN_CHANGED` on any of them is a stop signal, not an expected side effect.
- **Known non-chart rolls of consumers (read as GEN_CHANGED in 4.1).** (a) `monitoring/docs-site-refresh`, CronJob
  `30 5 * * *` Europe/Berlin, runs `kubectl rollout restart deployment/docs-site` (a C0 consumer; last restartedAt
  2026-12-14T04:30:02Z, generation 101): a window spanning 05:30 Berlin reads `GEN_CHANGED monitoring/Deployment/docs-site`.
  (b) 18 Reloader-annotated consumers roll on a watched Secret/ConfigMap change: `reloader.stakater.com/auto` on
  ai/camofox-browser, ai/gods-eye-view, home-automation/dashcast, mosquitto, mqttx-web, trmnl-ha, wyoming-ov (STS),
  monitoring/docs-site, my-software-development/opencode-andreamosteller, splitfairy-test,
  my-software-production/gas-price-monitor, splitfairy, network/cloudflared, office/mealie, office/vaultwarden;
  named-object reload on backup/icloud-docker-andrea, icloud-docker-mu (ConfigMap) and monitoring/autokuma (Secret).
  Identify the cause (restartedAt or Reloader annotation change in the pod template, the CronJob's last run) before
  reverting a batch. (`home-automation/frigate-restart` also rolls nightly, but frigate is not an app-template consumer.)
- **Same-file plans.** Twenty-one open plans edit or roll a consumer of this chart (the first block of `conflicts_with`).
  Running one in the same window turns its intended roll into a `GEN_CHANGED` here. Their edits are on other lines,
  so the order between windows does not matter: whichever lands second just rebases.
- **helm-drift-detection** (sat-attended:2026-12-19, P1 warn mode, then a >= 7-day soak before P2). This plan's 77
  upgrades rewrite every consumer's stored manifest. During the soak that can clear drift entries the inventory has
  already recorded for these releases. Tell its owner which batch dates fell inside the soak, or run this plan
  before P1 or after P3.
- **flux-oci-chart-sources** does not migrate app-template in its 12-20 stage: bjw-s is already a `type: oci`
  HelmRepository. If a later stage moves app-template to an OCIRepository, the edit in section 3 becomes
  `ref.tag` and this plan must be re-planned.
- **Repo corrections, reported here and not edited:**
  (1) `runbooks/app-template-render-diff.py` cannot apply Flux postRenderers and refuses `--allow-flag FIDELITY`,
  so a whole-fleet run is a permanent `GATE_FAIL` on `ai/openclaw` since its progressDeadlineSeconds patch was added.
  Section 2 b) works around it by name. The script should apply `spec.postRenderers` kustomize patches to the old
  render, or accept a per-consumer fidelity-path allowlist.
  (2) The `*app-template*` deny reason still says "79 HelmReleases ... measured live 2026-09-22". There are 77 today.
  (3) F-fcf47456's second action, routing `max_rule_fallback` holds into `needs_plan` as one fleet group in
  `coverage.py` and counting them per group in `ops-retro.py`, is tooling work this plan does not do. Closing
  F-fcf47456 at the close-out removes the symptom (no held app-template minor without a plan). If that routing gap
  is still open then, file it as its own finding (`policy-cli.py finding add`) BEFORE closing F-fcf47456, so the
  next app-template minor does not repeat this.
