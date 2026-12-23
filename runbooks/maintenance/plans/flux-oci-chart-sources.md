---
plan_id: flux-oci-chart-sources
component: flux-sources
pr: null                              # No Renovate PR exists or can exist: this is a
                                      # source-KIND refactor, not a version bump. Renovate
                                      # diffs versions inside a source it already
                                      # understands; it has no opinion about which KIND of
                                      # source holds the chart.
kind: infra
current: "25 HTTP HelmRepository chart sources (all referenced by a HelmRelease) + 9 type:oci HelmRepository + 9 OCIRepository (six are this plan's: network/k8s-gateway, kube-system/intel-device-plugins-{operator,gpu,npu}, kube-system/node-feature-discovery, office/paperless-ngx; three are the ARC runner charts from the gha-fleet work) + 4 GitRepository (flux-system, csi-driver-smb, oc8, plex) - measured live 2026-12-23. Stages 0 (3 of 4 items), 1 and 2 are done; STAGE 3 IS 5 OF 6 DONE (2026-12-20); ONLY falco is left in it. Flux distribution v2.9.6 (source-controller v1.9.6, helm-controller v1.6.5); flux-operator/flux-instance charts 0.64.0; local CLIs flux v2.10.1 and helm v4.3.2 (mise pins)."
target: "every referenced chart with an immutable OCI source migrated to OCIRepository pinned by tag AND digest; the rest explicitly parked with a named reason - delivered in 11 stages, each independently abandonable. THE NEXT SLOT CARRIES ONE COMMIT: security/falco 9.2.2 (the Stage 3 remainder), same chart bytes, one falco DaemonSet roll. It starts ONLY if the section 2(0) etcd gate prints PASS twice AND section 1.00 step 3 (falco sink, before the commit) prints FALCO-SINK-OK."
update_type: refactor
risk: medium                          # For the NEXT SLOT (falco only): byte-identical chart, git-revert rollback, but it
                                      # restarts the runtime-security sensor once per node and edits the cluster-meta
                                      # gate. The PROGRAMME is high: stages 5-6 roll SSO, the CNI, longhorn-manager
                                      # and the cert-manager webhook. Set risk back to high in the revision that
                                      # slots any of them.
est_duration_min: 40                  # falco only: ~10 pre-checks + ~10 render/edit/commit + ~20 roll and post-roll gates.
                                      # Later stages have their own figures in section 3.1 and need their own window.
needs_reboot: false                   # No node reboot anywhere in this plan. But see §6:
                                      # a Talos roll RESTARTS source-controller, which is
                                      # the event this plan exists to survive, so it must
                                      # not share a window with one.
touches:
  # SCOPED TO THE NEXT SLOT (falco). Whoever slots a later stage MUST first restore that stage's namespaces, resources,
  # shared tokens and conflicts from section 6 "Later-stage frontmatter", and send the plan through review again.
  namespaces: [flux-system, security]
  resources:
    - "kustomization/cluster-meta (spec.wait:true; the commit removes one member, helmrepository/falcosecurity)"
    - "helmrepository/falcosecurity (flux-system, deleted)"
    - "ocirepository/falco (security, NEW)"
    - "helmrelease/falco (security, spec.chart.spec -> spec.chartRef)"
    - "daemonset/falco (security, ROLLS once, 3 pods, maxUnavailable 1)"
  shared: [flux-sources]
depends_on: []
conflicts_with:
  # 2026-12-23: re-derived for the falco-only slot. The stage 5/6 conflicts moved to section 6 (restore them with the stage).
  - nextcloud-mcp-0.263.0             # (b) cluster-meta (wait:true) edited under its delivery/rollback (re-added 2026-12-14 after verify)
  - mealie-3.32.0                     # (b) same: cluster-meta wait gate under its apply/restore
  - app-template-5.4.0                # (b) swaps the flux-source layer; (c) its write burst makes the 2(0) etcd gate unjudgeable
  - flux-fleet-0.65.0                 # (b) swaps the Flux source layer that must fetch the new OCIRepository
  - flux-reconciler-impersonation     # (a)+(b) edits cluster-meta; swaps controller identity
  - helm-drift-detection              # (a) edits helmrelease/falco (adds spec.driftDetection)
  - etcd-timeouts-5000-500            # (b)+(c) etcd/apiserver restarts break the 2(0) etcd gate
  - talos-linux-1.14.6                # (b) node roll restarts source-controller, etcd and every falco pod
  - longhorn-1.13.0                   # (b) storage-layer swap under the wazuh-manager PVC the sink gate reads
  - longhorn-priority-class-critical  # (b) full storage downtime, same PVC
  - kube-prometheus-stack-94.7.1      # (c) moves the instrument of the 2(0) etcd gate
  - mac-tooling-pins-2026-11          # (c) swaps the flux/helm binaries that validate the render
  - wazuh-5.0.0                       # (c) replaces the sink the falco gate reads; its own Falco-ingest gate reads falco
security_ref: null                     # F-0e310ef2 (plan-section, not security) RESOLVED 102ec800; no security finding drives this plan
capability_change: true                # PROGRAMME value: stage 9 adds spec.verify enforcement, stage 10 an eviction limit.
                                       # The falco slot alone changes no behaviour (it would be false).
rollback_class: git-revert
finding_refs: [F-0e310ef2, F-764e4fc3]   # both RESOLVED (102ec800 / 2026-09-20); kept as provenance -- no open driver
premises:
  - id: etcd-lease-rule-loaded
    why: "the section 2(0) etcd window-start gate reads this rule; not loaded = the gate cannot fail. Deliberately NOT the gate itself: the lease-5xx count and the rule STATE fail by design while etcd stalls, and a by-design premise failure would be flagged needs_replan (premise-fail) by nightly plan-refine and dispatched to a planner. Verified 2026-12-12: group etcd-stalls, exactly one rule; negative control rule_name NoSuchRuleXyz prints empty output (fails closed)."
    run: kubectl get --raw '/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1/rules?rule_name%5B%5D=EtcdLeaseRenewalErrorsHigh' | jq -r '.data.groups[].rules[].name'
    expect_exact: "EtcdLeaseRenewalErrorsHigh"
  - id: cluster-meta-still-gates
    why: "The whole plan exists because cluster-meta wait:true blocks cluster-apps; if that changed, the risk model changed."
    run: kubectl get kustomization cluster-meta -n flux-system -o jsonpath='{.spec.wait}'
    expect_exact: "true"
  - id: http-helmrepos-25
    why: "Scope is 25 HTTP HelmRepositories (28 minus intel, node-feature-discovery, gabe565, deleted 2026-12-20). 24 means falco already moved; any other number means a source changed outside this plan."
    run: kubectl get helmrepository -A -o jsonpath='{range .items[*]}{.spec.type}{"\n"}{end}' | grep -c '^$'
    expect_exact: "25"
  - id: oci-helmrepos-9
    why: "The legacy type:oci HelmRepositories are out of scope; a tenth means someone chose the type:oci fallback of §1.4 for a stage."
    run: kubectl get helmrepository -A -o jsonpath='{range .items[*]}{.spec.type}{"\n"}{end}' | grep -c '^oci$'
    expect_exact: "9"
  - id: ocirepository-exact-set
    why: "Nine OCIRepositories: six from this plan (k8s-gateway, three intel, node-feature-discovery, paperless-ngx) and three ARC runner charts. security/falco in the list means the falco commit already landed; a missing name means a source was lost."
    run: kubectl get ocirepository -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name}{" "}{end}'
    expect_exact: "arc-build/gha-runner-scale-set arc-system/gha-runner-scale-set-controller ci-runner/gha-runner-scale-set kube-system/intel-device-plugins-gpu kube-system/intel-device-plugins-npu kube-system/intel-device-plugins-operator kube-system/node-feature-discovery network/k8s-gateway office/paperless-ngx"
  - id: gitrepository-exact-set
    why: "The GitRepository chart sources are csi-driver-smb (stage 2, done), plex (done) and oc8, plus flux-system itself; a fifth means a stage-7 chart moved outside this plan."
    run: kubectl get gitrepository -A -o jsonpath='{range .items[*]}{.metadata.name}{" "}{end}'
    expect_exact: "csi-driver-smb flux-system oc8 plex"
  - id: falco-still-http
    why: "The one Stage 3 release left. Empty output (which fails) means falco is already on chartRef."
    run: kubectl get helmrelease falco -n security -o jsonpath='{.spec.chart.spec.sourceRef.kind}/{.spec.chart.spec.sourceRef.name}'
    expect_exact: "HelmRepository/falcosecurity"
  - id: chartref-roll-still-observed
    why: "§1.4's roll prediction rests on the build-metadata chart label."
    run: kubectl get deploy k8s-gateway -n network -o jsonpath='{.spec.template.metadata.labels.helm\.sh/chart}'
    expect_contains: "_3783b0b4bc41"
  - id: unpoller-still-2.4.0
    why: "Stage 8 is blocked only while the pin predates the OCI registry's first tag (2.5.0)."
    run: kubectl get helmrelease -n monitoring -o jsonpath='{range .items[*]}{.spec.chart.spec.chart}={.spec.chart.spec.version}{"\n"}{end}' | grep '^unpoller='
    expect_exact: "unpoller=2.4.0"
  - id: flux-distribution-v2.9.6
    why: "§3.7 (spec.verify) and §3.8 (source-controller emptyDir) were measured against Flux v2.9.6; a different distribution means source-controller changed and those claims need re-measuring."
    run: kubectl get fluxinstance flux -n flux-system -o jsonpath='{.spec.distribution.version}'
    expect_exact: "v2.9.6"
  - id: falco-checksum-config-prefix
    why: "The predicted restart (checksum/config 2bd4ff4b -> 135ba72d) was rendered against this pod-template checksum; a different prefix means the falco release or its rules changed and the prediction must be re-derived."
    run: kubectl get ds falco -n security -o jsonpath='{.spec.template.metadata.annotations.checksum/config}'
    expect_matches: "^2bd4ff4b"
  - id: falco-steady-signal-ready
    why: "The falco sink gate can only pass because nic-link-watchdog pings from every node about every 10 s and each ping is a falco alert. Fewer than 3 ready pods = a node without the steady signal."
    run: kubectl get ds nic-link-watchdog -n kube-system -o jsonpath='{.status.numberReady}/{.status.desiredNumberScheduled}'
    expect_exact: "3/3"
  - id: falco-steady-signal-probing
    why: "In mode paused the watchdog does not probe, so the steady signal stops and the sink gate falls back to the sparse natural rate."
    run: kubectl get configmap nic-link-watchdog-mode -n kube-system -o jsonpath='{.data.mode}'
    expect_matches: "^(active|bounce|observe)$"
  - id: source-controller-emptydirs-unbounded
    why: "Stage 10 exists because both emptyDir volumes have no sizeLimit; once a limit is set this stage is done and must not be re-run."
    run: kubectl get deploy source-controller -n flux-system -o jsonpath='{.spec.template.spec.volumes[*].emptyDir}'
    expect_exact: "{} {}"
status: draft    # RE-PLANNED 2026-12-23 for what remains (falco). Needs a fresh plan-reviewer pass, a fresh operator GO (section 1.00) and a window.
                 # HISTORY: sun-attended 2026-12-20 moved 5 of 6 Stage 3 releases: operator 37df1c2d8, gpu 9925a20d2, npu 5898814cd,
                 # node-feature-discovery bba027b5c, paperless-ngx c43ffde8b. falco aborted at its own pre-commit sink gate.
window: null     # HISTORY: 2026-10-05 .. 2026-12-20 several sun-attended slots; released after the partial run of 2026-12-20.
autonomy_override: human-gated         # Staged programme; est_duration_min is per slice; the
                                       # riskiest stages roll the CNI and storage. The scheduler
                                       # must not treat this as one unit.
sops_refs:
  - docs/sops/flux-chart-source-pinning.md
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/maintenance-windows.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/audit-script-correctness.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn.md
  - docs/sops/k8s-gateway-dns.md
  - docs/sops/authentik.md
  - docs/sops/flux-upgrade.md
  - docs/sops/flux-dependency-revision-gate.md
generated: "2026-12-23"
replanned: "2026-12-23"   # first written 2026-09-11; earlier re-plans 2026-11-03 (section 1.0) and 2026-12-12
---

# Migrate HTTP chart sources to OCIRepository + HelmRelease.chartRef

## 1. Summary & why held

### 1.000 Re-plan record, 2026-12-23 (overrides every date, count and gate below that disagrees)

**What is done.** On `sun-attended:2026-12-20` the etcd gate passed (lease 5xx 84 -> 56) and five of the six
Stage 3 releases moved and verified:

| release | commit | restarted |
|---|---|---|
| `intel-device-plugin-operator` / `-gpu` / `-npu` | `37df1c2d8` / `9925a20d2` / `5898814cd` | nothing |
| `node-feature-discovery` | `bba027b5c` | worker + master once, as predicted |
| `paperless-ngx` | `c43ffde8b` | nothing |

**What is left in Stage 3: `security/falco` only.** It was not touched: its pre-commit sink gate printed
`FALCO-SINK-FAIL`, so the plan aborted that release. Stages 4-10 are unchanged and unslotted.

**Why the old falco gate could not pass.** It assumed 2-3 alerts per node per minute and required all three nodes
to alert inside 10 minutes. Measured 2026-12-23 over 12 days of Wazuh `alerts.json`, using falco's own `evt.time`:

| period | alerts per node per hour | longest silence on one node | 10-min windows with all 3 nodes alerting |
|---|---|---|---|
| 12-11 00:00 to 12-20 22:00Z (natural stream) | 21-31, in bursts | 496-759 min | **21.7 %** (619/2855) |
| since 12-20 22:20Z (with `nic-link-watchdog`) | 367-381, steady | 0.8-1.7 min | **100 %** (633/633) |
| same period, watchdog alerts removed | 8-21, in bursts | 85-441 min | 8.1 % (51/633) |

A longer wait does not rescue the natural stream: even 120-minute windows reached only 72 %.
What changed is `kube-system/nic-link-watchdog` (created 2026-12-20T22:16Z, one pod per node). Each of its pings,
one about every 10 s, trips the falco rule "Redirect STDOUT/STDIN to Network Connection in Container".
Delivery from kernel event to Wazuh is p50 1 s, p99 2 s, worst seen 168 s.

**The replacement gate** (`falco_gate.sh` + `falco_sink.py`, section 8) uses that steady signal and:

- counts an alert only by falco's `evt.time`, never by Wazuh's receive time;
- after the roll, uses each node's own cutoff: the start time of its **new** falco container, so an alert from the old pod cannot pass;
- needs 20 alerts per node in the last 10 minutes before the commit (about 60 are normal) and 5 per node after the roll (under a minute of signal), polling up to 9 minutes;
- reports a read that does not reach back to the cutoff as `SINK-READ-BROKEN`, not as a silent node.

Tested 2026-12-23 (read-only):

| case | printed | exit |
|---|---|---|
| `pre`, live | 61 / 64 / 60 alerts, `FALCO-SINK-OK` | 0 |
| `post`, simulated roll 3 min ago (pod times substituted, live alerts) | 19 / 18 / 18, `FALCO-SINK-OK` | 0 |
| `post`, same, one node's alerts removed | `FALCO-SINK-FAIL ... k8s-nuc14-02` | 1 |
| `post`, no roll happened (live pods) | `ROLL-NOT-DONE` | 2 |
| replay of 12-20 08:18-08:28Z, the morning the old gate failed | 4 / 6 / 0, `FALCO-SINK-FAIL` | 1 |
| future cutoff | `FALCO-SINK-FAIL` (all three) | 1 |
| empty read, or a tail that is too short | `SINK-READ-BROKEN` | 2 |

**The dependency to respect.** If someone allowlists the watchdog in falco's `customRules`, or sets its mode to
`paused`, the steady signal is gone. An allowlist edit also changes falco's `checksum/config`. Two premises and the
checksum premise catch this, and the `pre` run proves the signal itself. Section 1.00 has a fallback probe.

**Re-measured live 2026-12-23**

- Sources: 34 HelmRepositories (25 HTTP + 9 oci), 9 OCIRepositories, 4 GitRepositories, 117 HelmCharts; source-controller `/data` 39.2 MB, 234 helmchart files.
- etcd gate: lease 5xx over 6 h = 239.3 and rule `inactive`: **PASS** today. All Flux controllers at 0 restarts, flux-operator at 1.
- falco: HelmRelease 9.2.2 at Helm revision 33; DaemonSet `34 34 3 3 3`; checksums `2bd4ff4b` (config) and `ceb01812` (rules); `spec.driftDetection` empty.
- falco chart: deployed and OCI tarballs byte-identical (sha256 `b8a1aa98...`), 10 objects / 744 lines each, render diff empty; OCI manifest digest still `sha256:08cd4fd5...`.
- Roll prediction: exactly two `WILL ROLL` lines, `DaemonSet/falco` `checksum/config` -> `135ba72d...` and `checksum/rules` -> `b1a497d5...`.
- Edit rehearsal: `migrate.py` on a scratch copy changed exactly the five files in section 1.00; both kustomizations build; `srcrefs.py falcosecurity` went 1 -> 0; `denycheck.py` printed `DENY-MATCH-SAME`.
- **Not re-run:** Step 0b (G3 probe), because it spends the shared GitHub API quota. The window runs it.

### 1.00 Execution brief for the next slot: falco (read this first, then section 3.2 for step detail)

**What it does.** One commit moves `security/falco` from `HelmRepository/falcosecurity` to a digest-pinned
`OCIRepository`. The chart bytes, images and values do not change. The DaemonSet rolls once, one node at a time,
because helm-controller adds the digest to the chart version and falco's config checksums include that label.
Each node has a short detection gap while its falco pod restarts. `Deployment/falco-k8s-metacollector` must not restart.

**Files in the commit (exact `--only` list):**

```
kubernetes/apps/security/falco/app/ocirepository.yaml          (new)
kubernetes/apps/security/falco/app/kustomization.yaml
kubernetes/apps/security/falco/app/helmrelease.yaml
kubernetes/flux/meta/repositories/helm/falcosecurity.yaml      (deleted; falco is its only user)
kubernetes/flux/meta/repositories/helm/kustomization.yaml
```

**Environment** (paste at the top of every step; each agent Bash call is a new shell):

```bash
cd /Users/mu/code/cberg-home-nextgen
export NS=security REL=falco CHART=falco OCINAME=falco REPO=falcosecurity OCI_PATH=ghcr.io/falcosecurity/charts/falco APPDIR=kubernetes/apps/security/falco/app WL=
export S=/Users/mu/.claude/jobs/flux-oci/$NS-$REL T=/Users/mu/.claude/jobs/flux-oci/tools; mkdir -p "$S" "$T"
export VER=$(kubectl get helmrelease falco -n security -o jsonpath='{.spec.chart.spec.version}')   # 9.2.2 on 2026-12-23. Empty BEFORE the commit = ABORT; empty AFTER it is expected (later steps use $S/digest.txt)
```

**Order**

1. The window's Step 0 (safe updates) runs first. Then run all of section 2, including the etcd gate 2(0). Any FAIL: do not start; record both values and defer.
2. Install the section 8 tools into `$T`. Older copies from 2026-12-20 may be there: overwrite them.
3. **Sink gate before the commit:** `bash "$T/falco_gate.sh" pre` must print `FALCO-SINK-OK`. Anything else: see "If the pre gate fails" below.
4. Section 3.2 Steps 0b to 6, with the environment above. Pass the 6th argument to `migrate.py` (falco is the last user of its repository). Then:
   ```bash
   git add -N "$APPDIR/ocirepository.yaml"
   git commit --only "$APPDIR/ocirepository.yaml" "$APPDIR/kustomization.yaml" "$APPDIR/helmrelease.yaml" kubernetes/flux/meta/repositories/helm/falcosecurity.yaml kubernetes/flux/meta/repositories/helm/kustomization.yaml -F "$S/msg.txt"
   git log -1 --format=%s; git show --stat HEAD     # your subject, exactly these five files
   git push
   ```
5. Section 4.2 Assertions 1 and 2, then the falco row of Assertion 3 (readiness, then the sink gate after the roll).
6. Section 4.3 counts and section 4.0 Assertion 0.

**Do not start between 23:30 and 00:30 UTC.** `alerts.json` rotates at 00:00 UTC and a read across it prints `SINK-READ-BROKEN`.

**If the pre gate fails** (nothing has been changed yet):

- `SINK-READ-BROKEN`: fix the read (rotation, Wazuh manager pod) or defer.
- `FALCO-SINK-FAIL`: check the two `falco-steady-signal-*` premises. If the watchdog signal is really gone, one fallback is allowed. **It was not rehearsed** (it creates level-3 SIEM alerts, which the read-only planner did not do). It opens six harmless TCP connections to the Kubernetes API from the `falco-log-rotate` pod on each node, which should trip "Contact K8S API Server From Container":
  ```bash
  SINCE=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  for p in $(kubectl get pods -n security -l app.kubernetes.io/name=falco-log-rotate -o name); do
    kubectl exec -n security "$p" -- sh -c 'for i in 1 2 3 4 5 6; do nc -w 1 10.96.0.1 443 </dev/null; done; true'
  done
  sleep 200; bash "$T/falco_gate.sh" since "$SINCE"
  ```
  `FALCO-SINK-OK` here proves the sink and the probe. Then commit, and after the roll run this same block instead of `post` (after the readiness check). Any other result: ABORT, no commit.

**Operator GO text** (record it with `home-operation decide`): *"GO flux-oci-chart-sources, falco remainder of Stage 3, only if the etcd gate passes at window start: one chart-source move. I accept one restart of falco (3 pods, one node at a time, a short detection gap per node) and one more on a rollback. No other workload restarts."*

**Rules that still apply.** Read `VER` live and take the digest from the registry at execution time. If `helm-drift-detection` ran first, rebase onto its commit and take the Step 1 baseline after it. D1 is an open policy question and does not block falco; D2 does not apply (upstream-native registry); D3 is for stages 5-6. falco has no deny rule, so Step 0 can bump it: if it did, the checksum premise fails and the prediction must be re-rendered before the commit.

**After it is green:** Stage 3 is complete. Update `docs/sops/falco.md` section 2 (it names the falcosecurity HelmRepository as the chart source) in a separate commit.

### 1.0 Re-plan record, 2026-11-03 (history, plus the open decisions D1-D3; §1.000 and §1.00 override it)

**Read as of 2026-11-03**: counts, versions and "six releases" below are that day's. The premise check failed on two of its (then) five
premises and a plan whose premises do not hold must not execute. Both failures
were benign and neither means a stage of this plan ran:

| premise | was | live 2026-11-03 | cause |
|---|---|---|---|
| HTTP HelmRepository count | 29 | **28** | `external-secrets`, the one orphan the operator had HELD, was deleted by `67216b3b` (sweep finding F-fb2cc8a2: no HelmRelease or chartRef consumed it, no ExternalSecret CRDs). **Stage 1 is therefore 6 of 6 done.** The "HELD, do not delete" text below is historical: there is nothing left to hold or delete. |
| OCIRepository count | 1 | **4** | three ARC runner charts (`arc-build`, `arc-system`, `ci-runner`; commit `a03a8616`, now in the gha-fleet plan) were added in exactly the shape §3.2 prescribes — `ref.tag` AND `ref.digest`, app-local file. They are not this plan's work; the premise now pins the exact set of four names instead of a bare count. |

**What else moved since 2026-09-28 (all measured live 2026-11-03, none of it assumed):**

- Cluster and CLI are Flux **v2.9.6** (source-controller `v1.9.6`, helm-controller `v1.6.5`); the text below said 2.9.0 / 2.9.3. flux-operator and flux-instance charts are `0.61.0`; `flux-fleet-0.62.0` / `0.62.1` are drafts that touch the same two HelmReleases and `fluxinstance/flux` (both now in `conflicts_with`).
- **Every pinned chart version moved**: the §7 appendix now carries the live pins and re-verified presence. Reading a stale version from the old table would have failed Step 3's pull — and the recipe never hard-codes one (`VER` is read from the live HelmRelease).
- Census: `HelmChart` objects **109** (was 122), source-controller `/data` **38.4 MB**, **18** CIFS StorageClasses / **21** Bound CIFS PVCs (was 19 / 21), **79** Longhorn volumes, 75 attached and healthy (was 94). 16 apps were decommissioned on 2026-10-04 (`ac7bf0e0`).
- **Roll scope re-measured with the build-metadata method (the label-only method of §1.4 was blind to checksum annotations).** For every in-scope release with an OCI chart, `helm template` of the deployed chart vs the OCI chart with its version rewritten to `<VER>+<digest12>` (exactly what helm-controller does under `chartRef`), diffing each workload's `template:` block (`rollpred.py`, §8). Results, live pins of 2026-11-03: **restarts**: falco (DaemonSet), node-feature-discovery (worker DaemonSet + master Deployment) [stage 3]; authentik (server + worker, label AND `checksum/secret`), grafana, open-webui (StatefulSet + redis Deployment), anythingllm [stage 5]; cilium (DaemonSet + operator), cert-manager (3 Deployments), longhorn (manager DaemonSet + ui + driver-deployer) [stage 6]. **No restart**: intel-device-plugin-{operator,gpu,npu}, paperless-ngx [stage 3]; external-dns, headlamp, metrics-server, descheduler (CronJob template annotation only: the next scheduled run uses it, no pod is replaced) [stage 4]; nextcloud and otel-operator [stage 5; both changed since 2026-09-11, when the old census listed them as rolling]. 9 rolling releases / 17 workloads in stages 3-6. **Not re-measured:** stage 7 (ten charts) and `unpoller` have no OCI chart to render against; their rows keep the 2026-09-11 label-only figures and are explicitly unverified for checksum annotations.
- Stage 10 inputs unchanged: `FluxInstance.spec.kustomize.patches` still holds exactly one GitRepository `ignore` patch (append, do not replace) and both emptyDirs still have no `sizeLimit` (now a premise).

**Defects found in the old text while re-measuring** (each fixed where it occurs below):

1. §2(3) `ls /data/helmchart | wc -l` printed `1` — the cache is `helmchart/flux-system/<ns>-<release>/`, so it counted the namespace directory, not artifacts. A gate that reads 1 whether the cache holds 1 or 200 artifacts cannot fail. Now `find … -type f`.
2. §3.2 Step 4 ran `mise exec -- helm …`, which fails in agent shells ("couldn't exec process"), and a failed render left **both** render files empty, so `diff` reported *identical* — a gate that passes when both sides are empty. Now plain `helm` (mise-pinned 3.22.1, asserted) plus a non-empty-render assertion. Demonstrated 2026-11-03 on falco: deployed tarball sha256 `b8a1aa98…` is **byte-identical** to the OCI layer; both renders 736 lines; `diff` empty; the OCI manifest digest (`helm pull` "Digest:") equals the registry's `docker-content-digest` `08cd4fd5…`.
3. §4.1 `coverage.py --json | … d.get('items') …` prints `[]` whether Stage 0 worked or not (the JSON has no `items` key; it has `lanes`/`needs_plan`). Replaced by a check of the generated version snapshot, which does change.
4. §3.3 item 3 / §4.1: the `grep -c 'release notes unavailable…'` gate counts a *string*, so rewording the message would "pass" without closing anything. See D1 for what actually matters and a gate that can fail.
5. **Review 2026-11-03 (plan-reviewer, `needs-fix`).** The "no workload roll" claim for falco and node-feature-discovery was false (see §1.00); the Step 4 predictor looked only at pod-template *labels*. Replaced by the build-metadata re-render + `template:` diff, demonstrated on falco (prints the checksum change) and on paperless-ngx (prints `none`).
6. `collect.sh` could not baseline `intel-device-plugin-gpu` / `-npu`: their DaemonSets are created by the operator's `GpuDevicePlugin` / `NpuDevicePlugin` CRs and carry no `helm.toolkit.fluxcd.io/name` label, so it printed `ABORT: 0 workloads` yet exited 0 (the `sys.exit(1)` sat inside a pipeline whose last command was `tee`) and Assertion 2 then compared two empty files. Now: explicit `WL` list, nonzero exit on an empty baseline, and a caller that checks it. The `-gt 50` render-length floor false-aborted on real renders of 23 (gpu) and 17 (npu) lines; it is now "at least one `^kind:` document, same count old and new".
7. Step 5's deletion gate `grep -rn "name: $REPO" … must be empty` can never pass for `intel` (substring of `intel-device-plugin-*`) or `node-feature-discovery` (the HelmRelease's own `metadata.name` and a `dependsOn`). Now an exact-match count with a positive control (`intel` must read 3 before the first Intel commit).
8. Assertion 1 compared `status.artifact.revision` with `<VER>@<digest>`; with `ref.digest` pinned the live OCIRepositories (k8s-gateway, the ARC pair) report `revision = sha256:<manifest digest>` with no tag prefix, so the literal compare false-fails every component. Now compared with `$S/digest.txt`.
9. `$APPDIR` was a placeholder, `intel-device-plugin/vpu` has no `kustomization.yaml`, and `git commit --only` on a new untracked file needs `git add -N` first. All six real file lists are in §1.00.


**Decisions the operator must record in this file before the dependent stage runs** (none is a window action; if they are not recorded the window agent reports NO-GO, it does not improvise):

- **D1 — G3 (breaking-change scan) for chart bumps. A policy question; does NOT block Stage 3.** Measured today with the resolver `auto-update.py` actually uses (`_owner_repo` + `fetch_release_notes`, target version of each live release): release notes resolve for `cilium`, `cert-manager` and `node-feature-discovery` and **do not resolve** for `falco`, `intel-device-plugins-*`, `paperless-ngx`, `authentik`, `grafana`, `nextcloud`, `open-webui`, `opentelemetry-kube-stack` or `anythingllm` — *before* any migration; G3 falls open on an unresolved lookup (documented asymmetry in `docs/sops/auto-update.md`). So the migration does not by itself remove G3 coverage, and the per-release **Step 0b non-regression gate** (can fail: known-bad `cilium` + the k8s-gateway path prints `G3-REGRESSION`) is what Stage 3 needs. The open question is whether G3 should *refuse* on an unresolved lookup (changes what is auto-mergeable; its own plan and tests). It need not gate stages 5-7 either, provided Step 0b passes for each release; if the operator prefers to close the fail-open first, that is option (b).
- **D2 — charts-mirror trust. Blocks stage 4 and the longhorn half of stage 6; irrelevant to Stage 3** (all four Stage 3 registries are upstream-native). `docs/sops/flux-chart-source-pinning.md` §4.1 rung 4: a third-party mirror (`ghcr.io/home-operations/charts-mirror`) changes the trust root and is "never a cleanup step of a plan". All five charts (`descheduler`, `external-dns`, `headlamp`, `metrics-server`, `longhorn`) are present in it at the live pins (§7), but none moves until the operator writes "charts-mirror accepted for <chart>" here.
- **D3 — accept the roll. For STAGES 5 AND 6 ONLY** (authentik, grafana, open-webui, anythingllm; cilium, cert-manager, longhorn: §1.0 census). Stage 3's own restarts (falco, node-feature-discovery) are accepted by the one-line GO text in §1.00, not by D3. The alternative for stages 5/6 (`type: oci` HelmRepository: no roll, no `verify`, stays in the `cluster-meta` gate) loses stage 9. Decide per stage.

### 1.1 What happened, and what it proved about the shape of our source layer

On 2026-09-11 `HelmRepository/k8s-gateway` pointed at a GitHub Pages chart index
that upstream **deleted** instead of redirecting. The index 404'd, the
HelmRepository could not go Ready, and because `cluster-meta` carries
`spec.wait: true` over `./kubernetes/flux/meta` — **verified live** —
`cluster-apps` (which `dependsOn: cluster-meta`) was blocked. For ~90 minutes
**no commit could deploy**. Nothing was down; *delivery* was.

That is the finding worth generalising: one third-party URL, owned by one person,
with no consumer outside a single app, is wired into a gate that every app in the
cluster passes through. We have **30 more of them**.

The near-miss was worse than the outage. `source-controller` stores artifacts on
an **`emptyDir`** (verified: volumes `data` and `tmp`, both `emptyDir: {}`, **no
`sizeLimit`**), and the chart tarball existed only there. One eviction or node
drain and internal DNS would have been unrecoverable — with a 3-node Talos roll
booked for `sun-attended:2026-09-27`, i.e. precisely that event.

Driver findings: **`F-0e310ef2`** (this plan's subject) and **`F-764e4fc3`** (the
emptyDir / disaster-recovery half — answered by Stage 10 and by §4.3's cold-cache
test). A third, `F-37ace39e`, asked for a digest pin on the one already-migrated
OCIRepository; it was **answered outside this plan by `0c77bbb0`** while this plan
was being written, so it is deliberately not claimed here — but the rule it
established is §1.5(a) and every stage below obeys it. Vulnerability and exposure
detail stays on those records.

### 1.2 The measured inventory (re-verify before executing; 2026-09-11 figures — the 2026-11-03 re-measure is in §1.0 and the table at the end of this subsection)

| | count | note |
|---|---|---|
| `HelmRepository` total, in repo | 40 | was 48 this morning; `k8s-gateway` migrated (`43a3b3e4`), `pajikos` deleted (`4dfc3e32`), five Stage-1 orphans deleted (`7c048735`) |
| of which `type: oci` | 10 | legacy OCI shape, healthy — out of scope except as the comparison in §1.4 |
| of which HTTP | **30** | this plan's scope |
| HTTP, referenced by a HelmRelease | **29** | stages 2-8 — `csi-driver-smb` left this population at `001ab0ad` |
| HTTP, referenced by **nothing** | **1** | stage 1 — five deleted (`7c048735`); `external-secrets` HELD, not a worklist item |
| `OCIRepository` | 1 | `network/k8s-gateway`, tag **and** digest pinned |
| cached `HelmChart` artifacts in the emptyDir | **122** | the blast radius of one source-controller restart |

**Re-measured live 2026-11-03** (supersedes the column above): `HelmRepository` 37 = **28 HTTP** (all referenced by a HelmRelease: 0 orphans) + 9 `type: oci`; `OCIRepository` 4 (k8s-gateway + 3 ARC runner charts); `GitRepository` 4 (`flux-system`, `csi-driver-smb`, `oc8`, `plex`); 109 `HelmChart` objects; `/data` 38.4 MB. The 28 HTTP repositories by stage: 3 → `intel`, `node-feature-discovery`, `gabe565`, `falcosecurity`; 4 → `descheduler`, `external-dns`, `headlamp`, `metrics-server`; 5 → `authentik`, `grafana`, `nextcloud`, `open-webui`, `opentelemetry`, `mintplex-labs`; 6 → `cilium`, `jetstack`, `longhorn`; 7 → `apache-superset`, `blakeblackshear`, `dirsigler`, `elastic`, `influxdata`, `jameswynn`, `jellyfin`, `penpot`, `rm3l`, `sure`; 8 → `unpoller`.

Five of the six — `backube`, `democratic-csi`, `guerzon`, `piraeus`,
`rook-ceph` — were deleted in `7c048735` (2026-09-11). **One remains and is NOT
a worklist item: `external-secrets`, deliberately retained by the operator**
because it is the one that was never wired up at all, and no evidence it was
intended is not evidence it was not. Verified by grepping every `name:` in
`kubernetes/` outside `kubernetes/flux/meta/repositories/` — zero hits each.
When re-running that grep, scope it to `kubernetes/` or exclude
`.claude/worktrees/`: a stale worktree still holds the five deleted files, so a
repo-root grep reports them as present. Four match the
"dormant 8-19 months" profile by last git touch: `external-secrets`
(2025-02-19), `backube` / `piraeus` / `rook-ceph` (2025-02-25); `democratic-csi`
and `guerzon` were last touched 2026-02-22 in a bulk edit and are equally
unreferenced. The fifth dormant one was `pajikos` — already deleted today, for
exactly this reason: Home Assistant does **not** run on that chart any more
(`home-automation/home-assistant` is a `bjw-s` app-template release), so its
plaintext-`http://` problem was never a Home Assistant risk, just an unreferenced
object sitting in the delivery gate.

**All 36 HTTP indexes answered 200 when probed on 2026-09-11** (three benign
redirects: `external-secrets` 302, `unpoller` 301, the since-deleted `pajikos`
301). So no second source is 404 *today* — which is the point: the one that died
was 200 yesterday too.

### 1.3 The capability gain is real, and it is OCIRepository-only

Verified against the live CRDs, not the docs:
`helmrepositories.source.toolkit.fluxcd.io` serves **only `v1`**, and `v1`'s
`spec` has **no `verify` field at all** (`accessFrom certSecretRef insecure
interval passCredentials provider secretRef suspend timeout type url`).
`ocirepositories…/v1` has `verify.{provider,secretRef,matchOIDCIdentity,trustedRootSecretRef}`
with `provider ∈ {cosign, notation}`, and `ref.{tag,digest,semver,semverFilter}`.

So chart provenance verification is not "off" for our HTTP repos — it is
**unexpressible**, and it stays unexpressible under `type: oci` too. Only
`OCIRepository` can ever carry it. Stage 9 is where it is actually turned on, per
registry, never blanket (§3.7).

### 1.4 THE GOTCHA THAT SHAPES THIS PLAN: chartRef is **not** a workload no-op

> **2026-11-03 correction:** the census below used a label-only method and under-counts. `chartRef` also changes every `checksum/*` pod-template annotation computed from a ConfigMap or Secret that embeds the chart label (falco, node-feature-discovery, authentik). The re-measured scope and the correct method are in §1.0; the Step 4 predictor in §3.2 implements it.

Measured on the one component already migrated, and it contradicts the
assumption the migration was designed around.

When a HelmRelease sources its chart via `chartRef: OCIRepository`,
helm-controller reports the chart version with the artifact digest as **semver
build metadata**. Live, on `network/k8s-gateway`:

```
status.lastAttemptedRevision: 3.7.2+3783b0b4bc41      # was: 3.7.2
status.history:  v8 chart 3.7.2+3783b0b4bc41 deployed / v7 chart 3.7.2 superseded
```

Charts stamp `helm.sh/chart: <name>-<version>` into the **pod template** — it is
part of Helm's standard recommended label set. Build metadata is not a legal
label value, so Helm sanitises `+` to `_`, and the pod-template label changed:

```
helm.sh/chart=k8s-gateway-3.7.2   ->   helm.sh/chart=k8s-gateway-3.7.2_3783b0b4bc41
```

A changed pod template is a changed pod-template hash, so a new ReplicaSet was
created and **all three internal-DNS pods were replaced** ~50 seconds after the
commit (`rs/k8s-gateway-64ccd5c579`, pods created 21:01:48-21:02:12Z). The chart
bytes were byte-identical. The workload rolled anyway.

By contrast a `type: oci` HelmRepository does **not** do this — `kube-system/reloader`,
sourced that way, reports a clean `2.2.16` with no build metadata. The roll is
specific to `chartRef`.

**Measured scope** (`kubectl get deploy,sts,ds -A`, checking pod-template labels
*and* annotations for a chart-version-derived key): **22 releases / 38 workloads**
carry such a key. Inside this plan's scope that includes:

- `kube-system/csi-driver-smb` — `DaemonSet/csi-smb-node` (3 nodes) + controller → **the CSI driver behind all 19 CIFS StorageClasses and 21 Bound PVCs**
- `kube-system/cilium` — `DaemonSet/cilium` + `cilium-operator` → **CNI roll**
- `storage/longhorn` — `DaemonSet/longhorn-manager` + ui + driver-deployer → **storage control plane, 94 volumes**
- `cert-manager/cert-manager` — controller + **webhook** + cainjector → admission gap for `Certificate` writes
- `kube-system/authentik` — server + worker + `StatefulSet/authentik-postgresql` → **SSO**
- `office/nextcloud` (`StatefulSet/nextcloud-mariadb`), `ai/open-webui` (+ redis), `ai/anythingllm`, `monitoring/{grafana,unpoller,eck-operator,otel-operator,prometheus-*}`, `media/{plex,jellyfin}`

And — usefully — the components whose pod templates carry **no** such key, which
therefore migrate with **no restart at all** (2026-11-03: `falco` and `node-feature-discovery` were removed from this list — they restart via `checksum/*` annotations, §1.00): `external-dns`, `metrics-server`,
`descheduler`, `intel-device-plugin-*`, `headlamp`,
`frigate`, `superset`, `influxdb`, `penpot`, `paperless-ngx`, `sure`,
`uptime-kuma`, `adguard-home`, `homepage`. That split is what the stage order in
§3.1 is built on.

**Consequences baked into this plan:**

1. The "source change must be a no-op" gate cannot be "nothing restarted". It is:
   **exactly one new Helm revision, rendered manifest identical except for the
   `helm.sh/chart` version string, and nothing else different** — same images,
   same replica counts, `generation` +1 at most, replacement pods Ready with 0
   restarts. Any other diff aborts the component (§3.2 step 4).
2. Order by blast radius of a **restart**, not by the size of the edit.
3. **The roll is the price of admission and this plan pays it**, because
   `spec.verify` and digest pinning are OCIRepository-only. That is an operator
   decision recorded here, not a silent one: if the answer is "do not restart the
   CNI and the CSI driver for a source refactor", then stages 2/5/6 should be
   re-scoped to `type: oci` (no roll, no verify, stays in the `cluster-meta`
   gate) and Stage 9 dropped. **Decide before Stage 2.**

### 1.5 Four more traps, each already paid for once

**(a) A tag-only OCIRepository FOLLOWS a re-pushed tag.** This inverts the
property we rely on today: `reconcileStrategy: ChartVersion` on an HTTP source
means an unchanged version string never re-pulls — which is exactly why today's
host repoint did *not* change the deployed bytes. An OCIRepository re-resolves
tag → digest every `interval`, GHCR does not enforce tag immutability, and the
HelmRelease upgrades on any new artifact revision with no git diff and no
Renovate PR. `F-37ace39e` recorded it; `0c77bbb0` fixed it for `k8s-gateway` and
wrote the rule into the manifest. **Every OCIRepository this plan creates carries
`ref.tag` AND `ref.digest`, re-derived from the registry.** A deny rule does not
substitute: it gates git-visible version changes, not silent tag re-resolution.

**(b) A relocated or re-published tarball is usually not the same artifact.**
Today's kapsi.fi copy of 3.7.2 was a repackage: 9195 → 9616 bytes, different
digest, differing in `Chart.yaml` maintainers plus a stray dev file. It was only
*provably* safe because both tarballs were extracted and `helm template`'d
against the live release values and diffed. That diff is **mandatory per
component** (§3.2 step 4) — not optional, and not replaceable by "same version
number". Note also that `reconcileStrategy: ChartVersion` means an unchanged
version string does **not** re-pull, so a source move can leave the old tarball
deployed and look like a success.

**(c) Our own version tooling WAS blind to `chartRef` — FIXED 2026-09-11 in
`97c3e913`.** Kept here because the hazard it describes is the reason Stage 0
exists, and because one half of it is still open. What was measured:

```
# runbooks/check-all-versions.py parse_helmrelease() on the migrated file:
chart_name='' chart_version='' repo=''   chartRef={'kind': 'OCIRepository', 'name': 'k8s-gateway'}
```

It read `spec.chart.spec` only. A migrated release dropped out of the version
snapshot with **no degradation record** — it did not look broken, it looked
chart-less. `coverage.py` read that snapshot, so it would have stopped proposing
chart bumps for every migrated component: not "held", *absent*.

Both parsers now resolve `chartRef`, and an unreadable chart source is counted
and announced instead of returning empty strings (`unresolved_chart_sources` →
stderr + report table + a `warning` finding + a per-component auto-close veto).
Measured after the fix: 123 of 124 chart sources resolve, k8s-gateway among
them. **Still open:** `csi-driver-smb` resolves to nothing at all — a
GitRepository-path chart has no version in git, and Renovate's flux manager
cannot track that shape either (F-2e76c058), so the driver behind all 19 CIFS
StorageClasses currently has no automated version signal. The bucket makes that
loud; it does not close it.

And G3 (the
breaking-change scan in `auto-update.py`) resolves release notes by mapping the
dep name to a GitHub repo, which OCI chart paths break:

```
ghcr.io/k8s-gateway/charts/k8s-gateway        -> ('k8s-gateway', 'charts')          # does not exist
ghcr.io/home-operations/charts-mirror/frigate -> ('home-operations','charts-mirror') # wrong notes
quay.io/jetstack/charts/cert-manager          -> None
```

An unresolved G3 **fails open** ("relied on CI + policy"). So a naive migration
would quietly remove breaking-change scanning from chart updates while leaving
them auto-mergeable. **Stage 0 fixes the tooling first** — the
`docs/sops/audit-script-correctness.md` standard: a check that cannot measure
must not report a pass.

Status after `97c3e913` (CORRECTED 2026-12-12, round-2 review): the fix reached
`check-all-versions.py`'s **chart** path, not G3's resolver. There a generic
`charts` / `charts-mirror` / `helm-charts` / `helm` path segment is no longer
used as a GitHub repo name, and k8s-gateway's real repo — `k8s_gateway`, with an
underscore, verified against the GitHub API — is pinned in the mapping table.
**G3's `auto-update.py` `_owner_repo` still derives `<org>/charts` for OCI chart
paths:** a dep containing `/` goes through `checker.get_release_notes_project`
(the image resolver), never the chart mapping. Measured live 2026-12-12:
`_owner_repo(ghcr.io/k8s-gateway/charts/k8s-gateway)` = `('k8s-gateway', 'charts')`,
`_owner_repo(ghcr.io/falcosecurity/charts/falco)` = `('falcosecurity', 'charts')`.
Stage 3 is unaffected because Step 0b compares G3 before and after the move per
release (reviewer-measured 2026-12-12 at GitHub quota 2561: the known-bad control
printed `G3-REGRESSION`, exit 1; falco and NFD printed `G3-NON-REGRESSION`).
**The FAIL-OPEN itself is NOT fixed:** `auto-update.py`'s G3 still treats an
unresolved release-note lookup as "no breaking changes", and a derived
owner/repo remains a heuristic that can 404 silently (a mirror namespace does
not own the upstream project). Closing it means making G3 refuse to pass on an
unresolvable lookup, which changes what is auto-mergeable — a policy-bearing
change that needs its own operator decision, not a side effect of a parser fix.

**(d) Signature probing by `.sig` tag alone gives false negatives.** Three cosign
layouts are in play: the legacy `sha256-<digest>.sig` tag (cert-manager, NFD,
unpoller, charts-mirror/external-dns); a bare `sha256-<digest>` tag whose child
layer is `application/vnd.dev.sigstore.bundle.v0.3+json` (falco, and 5 of the 6
charts-mirror charts); and OCI-1.1 **referrers** (cilium, and k8s-gateway — whose
signatures were twice reported absent today for exactly this reason). A first
pass that checked only `.sig` called 5 signed charts unsigned. §3.7 checks all
three.

**(e) Do not weaken a deny rule.** `runbooks/auto-update-policy.yaml` gained
`*k8s-gateway*` today (`6ec81e05`, reason text corrected in `0c77bbb0`). Globs
still match after migration because the chart name appears in the OCI path —
verify that per component (§3.2 step 6, `$T/denycheck.py`, auto-update.py's own matcher) rather than assuming it.
Stage 3 is not deny-free: the three Intel releases sit under deny[0] `*intel-device-plugin*` (lane plan).

## 2. Pre-checks (run at the start of EVERY stage, not once for the plan)

```bash
cd /Users/mu/code/cberg-home-nextgen

# (0) HARD etcd GATE (operator decision 2026-12-12). Window start AND again right before the commit
#     (every commit, for a later multi-release stage). Both lines must print PASS; anything else = do not start / stop before the next commit,
#     paste both printed values into the window record ("deferred: etcd gate <value> <state>"), defer.
P='/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy/api/v1'
LEASE5XX=$(kubectl get --raw "$P/query?query=sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%2Ccode%3D~%225..%22%7D%5B6h%5D))%20or%20(0%20*%20sum(increase(apiserver_request_total%7Bresource%3D%22leases%22%7D%5B6h%5D)))" | jq -r '.data.result[0].value[1]')
RULESTATE=$(kubectl get --raw "$P/rules?rule_name%5B%5D=EtcdLeaseRenewalErrorsHigh" | jq -r '.data.groups[].rules[].state')
echo "lease5xx_6h=$LEASE5XX rule=$RULESTATE"
python3 -c "import sys; v=sys.argv[1]; print('PASS lease5xx' if v not in ('','null') and float(v) < 500 else 'FAIL lease5xx='+v)" "$LEASE5XX"
test "$RULESTATE" = inactive && echo "PASS alert-inactive" || echo "FAIL alert-state=[$RULESTATE]"
# Baseline for §4.0 CONTENTS ASSERTION 0 (Flux controller restart counts), recorded at window start, only when both lines PASS:
mkdir -p "$HOME/.claude/jobs/flux-oci"
kubectl get pods -n flux-system -o custom-columns='N:.metadata.name,R:.status.containerStatuses[0].restartCount' > "$HOME/.claude/jobs/flux-oci/flux-restarts-start.txt"
test "$(grep -c . "$HOME/.claude/jobs/flux-oci/flux-restarts-start.txt")" -ge 8 || echo "FAIL flux-restarts baseline (expected header + 7 pods)"
# Why: under etcd stalls the Flux controllers lose leader election and restart mid-reconcile (all six did on 2026-12-09T01:01Z).
# Measured 2026-12-23 03:12Z: lease5xx_6h=239.3 rule=inactive -> PASS, PASS. Known-bad 2026-12-12: 971.4 / firing -> FAIL, FAIL.
# Known-bad controls (2026-12-12): metric renamed apiserver_request_totalx -> 'null' -> FAIL; rule_name NoSuchRuleXyz -> '' -> FAIL.
# These two reads are the window-start gate. They are NOT premises, by design: premise-fail is flagged by nightly
# plan-refine and dispatched to a planner. The premise etcd-lease-rule-loaded only proves the rule exists.
# Informational, not a gate: the
# docs/sops/etcd.md base-rate rule (>= 6 leader changes in 24h with no reboots = unstable) - read it and record it.

# (1) Delivery is healthy BEFORE you touch the gate that controls it.
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'
flux get sources all -A    | awk 'NR==1 || $5 != "True"'
kubectl -n flux-system get kustomization cluster-meta \
  -o jsonpath='{.spec.wait} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # expect: true True

# (2) Nothing else is mid-flight — this worktree is shared.
git status --porcelain; git log --oneline -3

# (3) The cache we are one restart away from losing is still intact.
kubectl -n flux-system get pod -l app=source-controller \
  -o custom-columns='NAME:.metadata.name,RESTARTS:.status.containerStatuses[*].restartCount,START:.status.startTime'
kubectl -n flux-system exec deploy/source-controller -- /bin/sh -c 'du -sh /data; find /data/helmchart -type f | wc -l'   # 2026-12-23: 39.2 MB, 234 files (117 HelmCharts); 0 or 1 files = cold cache, ABORT

# (4) Longhorn + CIFS baseline (required for stages 2 and 6; harmless elsewhere).
kubectl get volumes -n storage -o json | python3 -c "import sys,json;v=json.load(sys.stdin)['items'];print('volumes',len(v),'attached',sum(1 for x in v if x['status'].get('state')=='attached'),'healthy',sum(1 for x in v if x['status'].get('robustness')=='healthy'))"
kubectl get pvc -A -o json | python3 -c "import sys,json;p=json.load(sys.stdin)['items'];print('cifs PVCs bound:',sum(1 for x in p if (x['spec'].get('storageClassName') or '').startswith('cifs-') and x['status']['phase']=='Bound'))"

# (5) Silence + marker for the component being migrated (SOP application-update
#     §Step 1). The roll in §1.4 WILL fire pod/not-ready alerts; silence them
#     deliberately rather than explaining them afterwards.
runbooks/update-marker.sh add "$REL" "$NS" 2 "chart source -> OCIRepository"   # usage: add <app> <namespace> <hours> [note]

# (5b) Tooling is the pinned one, and Flux is the version this plan was measured on.
helm version --short            # expect v4.3.2+g8346aaa (mise pin since before 2026-12-12; was v3.22.1). Use plain `helm`,
                                #   NOT `mise exec -- helm` (fails in agent shells and then yields EMPTY renders, see §1.0 defect 2).
                                #   Step 4 renders old AND new with the same binary, so the diff is helm-version-neutral;
                                #   re-verified with 4.3.2 on falco 2026-12-23 (§1.000).
flux version --client           # expect: flux: v2.10.1 (CLI pin, operator-approved ahead of the distribution)
kubectl get fluxinstance flux -n flux-system -o jsonpath='{.spec.distribution.version}{"\n"}'   # expect v2.9.6 (premise)

# (6) ABORT the stage if any of these hold:
#   - (0) printed any FAIL line (etcd gate)
#   - any Kustomization or HelmRelease not Ready
#   - source-controller restarted within the last hour (cold cache: a migration
#     on a cold cache cannot be distinguished from one that broke the cache)
#   - a Talos roll, Longhorn upgrade or Cilium change is in the same window
#   - the component's deny rule in auto-update-policy.yaml would stop matching: decided by the §3.2 Step 6
#     gate `python3 "$T/denycheck.py" "$CHART" "$OCI_PATH"` (must print DENY-MATCH-SAME), never by a grep of the file
```

## 3. Steps

### 3.1 Stage table — sequence, size, risk, and what each stage buys

Run in order. Every stage is one or more independent commits and the plan is
**safely abandonable after any stage**: stopping leaves a mixture of HTTP and OCI
sources, which is the state the cluster is in today. The full per-component
source inventory this table is derived from is in §7.

| # | Stage | components | min | risk | rolls? | buys |
|---|---|---|---|---|---|---|
| 0 | **Teach the version/update pipeline about `chartRef`** — **3 of 4 items DONE `97c3e913`, and the snapshot has carried `k8s-gateway` with chart `3.7.2` through 7+ sweeps since (re-verified 2026-11-03: `version-check-current.md` row populated, 3 git-sourced charts in the "unresolved" table, k8s-gateway not among them). Item 3's G3 fail-open is a pre-existing property, now framed as operator decision D1 (§1.0).** | tooling only | ~10 left | low | no | stops the migration from blinding `coverage.py` and the version snapshot |
| 1 | ~~Delete the 6 unreferenced HelmRepositories~~ **6 of 6 DONE** — five on 2026-09-11 (`7c048735`), and `external-secrets` (the one the operator had held) on 2026-10-23 (`67216b3b`, F-fb2cc8a2). There are no unreferenced HTTP sources left. | — | 0 | — | no | executed: six third-party URLs out of the `cluster-meta` gate. **Do not execute this row.** |
| 2 | ~~`csi-driver-smb` → charts-mirror OCI~~ **DONE 2026-09-11 via a DIFFERENT route — see §3.4** | csi-driver-smb | 0 | — | **no roll occurred** | executed as a GitRepository pinned to commit `59dce96e` (the v1.20.3 cut), NOT charts-mirror. **Do not execute this row.** |
| 3 | **Upstream-native OCI — 5 of 6 DONE 2026-12-20 (commits in §1.000). THE NEXT SLOT is the last one, falco (§1.00).** | falcosecurity/falco (done: intel x3, node-feature-discovery, gabe565/paperless-ngx) | 40 | low-med | **falco DaemonSet, once** | completes Stage 3; one more third-party index out of the `cluster-meta` gate |
| 4 | **No-roll, charts-mirror — BLOCKED on operator decision D2** (docs/sops/flux-chart-source-pinning.md §4.1 rung 4: a third-party mirror is never a cleanup step of a plan) | descheduler, external-dns, headlamp, metrics-server | 15 ea | low-med | **no** | only after the operator records the charts-mirror trust decision in this plan |
| 5 | **Rolling, upstream-native OCI, app tier — needs D3 + Step 0b per release (measured 2026-11-03: authentik, grafana, open-webui, anythingllm restart; nextcloud and otel-operator do NOT)** | authentik, grafana, nextcloud, open-webui, opentelemetry, mintplex-labs | 25 ea | medium | yes | the apps where a restart is tolerable but not free |
| 6 | **Rolling, cluster-critical — ONE PER WINDOW — needs D3 + Step 0b per release** | cilium, jetstack/cert-manager, longhorn (charts-mirror — BLOCKED on D2, and on 2026-12-23 the mirror did NOT carry the live pin 1.12.2, only 1.12.1; `longhorn-1.13.0` is open, so re-read the live pin before planning this) | 30 ea | **high** | yes | the sources whose failure blocks recovery |
| 7 | **The 10 remaining charts with no OCI anywhere — mirror track (PARKED; its own plan revision adds its namespaces)** | ~~plex~~ (DONE 102ec800, Shape D GitRepository), then apache-superset, blakeblackshear, dirsigler, elastic, influxdata, jameswynn, jellyfin, penpot, rm3l, sure (three of them — `rm3l`, `jameswynn`, `blakeblackshear` — also carry open LOW sweep postures about being hosted under a personal GitHub account: F-ac4ec44e, F-04817ce7, F-1e7d8813; not claimed by this plan) | decision + 20 ea | medium | some | the long tail; needs §3.6 decided first |
| 8 | **`unpoller` — blocked, coupled to a chart upgrade** | unpoller | — | — | — | own plan; see §3.5 (re-verified 2026-11-03: live pin still 2.4.0, OCI `2.4.0` still 404, `2.5.0` present) |
| 9 | **`spec.verify` — pilot, then per registry** | signed registries only | 30 pilot | medium | no | the capability gain from §1.3 |
| 10 | **`source-controller` emptyDir `sizeLimit`** | flux-system | 15 | low | yes (source-controller) | caps an unbounded emptyDir; answers the other half of `F-764e4fc3`. Re-read `fluxinstance/flux` first: `flux-fleet-0.62.x` and `flux-reconciler-impersonation` also edit it |

**Stage 1 coordination note:** other sessions were editing `k8s-gateway` and
`pajikos` manifests on 2026-09-11 (`43a3b3e4`, `0c77bbb0`, `5a7baeb5`,
`4dfc3e32`). Re-read `kubernetes/flux/meta/repositories/helm/` before Stage 1 and
adjust the list — do not revert someone else's work.

### 3.2 The per-component recipe (stages 2-7) — follow it verbatim, per component

One component per commit. Never batch two components into one commit: the
rollback must be able to name exactly one thing.

```bash
cd /Users/mu/code/cberg-home-nextgen
export NS=<namespace> REL=<helmrelease> CHART=<chart-name>
export VER=$(kubectl get helmrelease $REL -n $NS -o jsonpath='{.spec.chart.spec.version}')   # READ the live pin; never type it. Another plan may have moved it since this was written
test -n "$VER" || { echo "ABORT: $NS/$REL has no spec.chart.spec.version (already on chartRef?)"; exit 1; }
export S=/Users/mu/.claude/jobs/flux-oci/$NS-$REL   # scratch; NOT /tmp. FIXED path: every agent Bash call is a
mkdir -p "$S"                                       # new shell ($$ changes, vars vanish) -- re-run these 3 lines at the top of EVERY step
export T=/Users/mu/.claude/jobs/flux-oci/tools       # §8 scripts, installed once per window
export WL=                                            # set ONLY for operator-created workloads: gpu WL="ds/intel-gpu-plugin-intel-gpu-plugin", npu WL="ds/intel-npu-plugin-intel-npu-plugin"
REPO=<helmrepository-name>; OCI_PATH=<from §7>; OCINAME=<ocirepository name = chart name>
export APPDIR=<falco: use the env block in §1.00 instead of these placeholders; later stages read it from the release's ks.yaml>
```

**Step 0b — G3 non-regression (before any edit).** Moving a chart to an OCI path
changes the dependency string the update pipeline sees. The component must keep
at least the release-note coverage it has today (decision D1, §1.0). Write the
probe once per stage and run it per component:

```bash
cat > "$S/g3nr.py" <<'PY'
import importlib.util, os, sys
spec = importlib.util.spec_from_file_location("au", "runbooks/auto-update.py")
au = importlib.util.module_from_spec(spec); sys.modules["au"] = au; spec.loader.exec_module(au)
ck = au._load_version_checker()
def probe(dep, tag):
    orr = au._owner_repo(ck, dep)
    if not orr:
        return "no-owner-repo", None
    for t in (tag, "v" + tag.lstrip("v"), tag.lstrip("v")):
        try:
            n = ck.fetch_release_notes(orr[0], orr[1], t)
        except Exception:
            n = None
        if n and n.get("body"):
            return "resolved", orr
    return "unresolved", orr
a = probe(os.environ["HTTP_DEP"], os.environ["VER"])
b = probe(os.environ["OCI_DEP"], os.environ["VER"])
print("HTTP-era:", a, "| OCI:", b)
if a[0] == "resolved" and b[0] != "resolved":
    print("G3-REGRESSION: release notes resolved before the move and not after"); sys.exit(1)
print("G3-NON-REGRESSION")
PY
# POSITIVE CONTROL, SAME SHELL, immediately before EACH release's probe. g3nr.py swallows every lookup error and
# reads it as 'unresolved', so with the GitHub API quota exhausted every probe prints G3-NON-REGRESSION (false PASS).
test "$(gh api rate_limit --jq .resources.core.remaining)" -ge 200 || { echo 'ABORT Step 0b: GitHub API quota low, probe would read unresolved everywhere'; exit 1; }
test "$(HTTP_DEP=cilium OCI_DEP=ghcr.io/k8s-gateway/charts/k8s-gateway VER=1.20.4 python3 "$S/g3nr.py" 2>&1 | grep -c '^G3-REGRESSION')" = 1 || { echo 'ABORT Step 0b: known-bad control did not print G3-REGRESSION, probe is blind'; exit 1; }
# Only now is the release's own probe meaningful:
HTTP_DEP=$CHART OCI_DEP=$OCI_PATH python3 "$S/g3nr.py" 2>&1 | grep -c '^G3-NON-REGRESSION$'     # THE GATE: must print 1 (a bare pipe into grep would mask the script's exit 1; a regression prints 0)
```

(`OCI_PATH` is the `<registry>/<path>` form from §7 with no `oci://`.) PASS is the
count `1` printed above (the line `G3-NON-REGRESSION` exists exactly once). **The PASS counts only if both
control lines above passed in the same shell first** (quota >= 200 and the known-bad control
printed `G3-REGRESSION`). Why: on 2026-12-12 at 13:42Z, with `gh api rate_limit` core.remaining = 0,
the known-bad control printed `G3-NON-REGRESSION` (the false PASS this prevents; node-feature-discovery
read unresolved/unresolved); at 13:46Z, quota 4993, the identical command printed `G3-REGRESSION`
(re-confirmed in the review fix, quota 4949: `G3-REGRESSION`, exit 1, grep count 1). Several agents
draw on the same quota, so an exhausted quota on 12-20 is realistic. Measured 2026-11-03 — pass: `falco` (unresolved before and
after), `node-feature-discovery` (resolved before and after); **known-bad that must
print `G3-REGRESSION` and exit 1**: `HTTP_DEP=cilium OCI_DEP=ghcr.io/k8s-gateway/charts/k8s-gateway VER=1.20.4`.
Run it with the script as a **file** (above); the same code fed through
`python3 - <<EOF` printed nothing at all, and a silent probe reads as a pass.
A `G3-REGRESSION` is fixed by adding the real repo to the notes map
(`IMAGE_RELEASE_NOTES_PROJECTS` / `CHART_RELEASE_SOURCES` in
`runbooks/check-all-versions.py`) in the SAME commit as the migration, then re-run.

**Step 1 — baseline the workload (before any edit).** Save it; §4.2 diffs against it.

```bash
cat > "$S/collect.sh" <<'EOS'
set -euo pipefail
W=$(mktemp)
# env: NS REL  and optionally WL="ds/<name> ..." for releases whose workloads are created by an operator CR
kubectl -n "$NS" get helmrelease "$REL" -o json | python3 -c "import sys,json;d=json.load(sys.stdin);print('HR revision',d['status'].get('lastAttemptedRevision'));print('history',[(h['version'],h['chartVersion'],h['status']) for h in d['status'].get('history',[])])"
if [ -n "${WL:-}" ]; then
  kubectl -n "$NS" get $WL -o json > "$W"
else
  kubectl -n "$NS" get deploy,sts,ds -l "helm.toolkit.fluxcd.io/name=$REL" -o json > "$W"
fi
python3 - "$W" <<'PY'
import sys, json, os, subprocess
d = json.load(open(sys.argv[1]))
items = d['items'] if d.get('kind') == 'List' else [d]
if not items:
    print('ABORT: 0 workloads for', os.environ['NS'], os.environ['REL'], os.environ.get('WL', '(label helm.toolkit.fluxcd.io/name)')); sys.exit(1)
for i in items:
    m = i['metadata']; t = i['spec']['template']
    print('SPEC', i['kind'], m['name'], 'replicas', i['spec'].get('replicas'),
          'containers', sorted((c['name'], c['image']) for c in t['spec']['containers']))
    print('VOL', i['kind'], m['name'], 'gen', m['generation'],
          'chartlabel', (t['metadata'].get('labels') or {}).get('helm.sh/chart'),
          'checksums', sorted((k, v[:8]) for k, v in (t['metadata'].get('annotations') or {}).items() if k.startswith('checksum/')))
    sel = ','.join(f'{k}={v}' for k, v in i['spec']['selector']['matchLabels'].items())
    for p in json.loads(subprocess.check_output(['kubectl', '-n', os.environ['NS'], 'get', 'pods', '-l', sel, '-o', 'json']))['items']:
        print('VOL pod', p['metadata']['name'], p['metadata']['creationTimestamp'],
              [c['restartCount'] for c in p['status'].get('containerStatuses', [])])
PY
rm -f "$W"
kubectl -n flux-system get helmchart "$NS-$REL" --ignore-not-found -o jsonpath='{.status.artifact.revision} {.status.artifact.digest}{"\n"}'
EOS
export NS REL WL
bash "$S/collect.sh" > "$S/baseline.txt" || { echo "ABORT: baseline failed (0 workloads or unreadable)"; exit 1; }
test "$(grep -c '^SPEC' "$S/baseline.txt")" -gt 0 || { echo "ABORT: baseline has no SPEC lines"; exit 1; }
cat "$S/baseline.txt"
bash "$T/nodesnap.sh" > "$S/nodes-before.txt" || { echo "ABORT: node snapshot"; exit 1; }   # Intel + NFD releases only (also falco's neighbours: harmless elsewhere)
```

Dry-run 2026-11-03: falco and the Intel operator baseline via the HelmRelease label (`SPEC`/`VOL` lines, `checksum/*` now captured); the gpu release baselines via `WL`; **known-bad**: gpu *without* `WL` prints `ABORT: 0 workloads …` and exits 1 (it used to exit 0 with an empty baseline).

**Step 2 — copy the tarball that is ACTUALLY DEPLOYED out of the cache.** Do not
re-download from the HTTP index: the index may already serve a different artifact
(that is the failure mode), and the cache is the only record of what is running.

```bash
POD=$(kubectl -n flux-system get pod -l app=source-controller -o name | cut -d/ -f2)
P=/data/$(kubectl -n flux-system get helmchart "$NS-$REL" -o jsonpath='{.status.artifact.path}')
test "$P" != /data/ || { echo "ABORT: HelmChart $NS-$REL has no artifact path"; exit 1; }
kubectl -n flux-system cp "flux-system/$POD:$P" "$S/deployed.tgz"
shasum -a 256 "$S/deployed.tgz"; ls -l "$S/deployed.tgz"
```

**Step 3 — fetch the candidate OCI chart and record the digest you will pin.**

```bash
helm pull "oci://$OCI_PATH" --version "$VER" -d "$S" 2>&1 | tee "$S/pull.txt"
shasum -a 256 "$S/$CHART-$VER.tgz"; ls -l "$S/$CHART-$VER.tgz"

# ref.digest is the MANIFEST digest = helm pull's "Digest:" line (verified equal to
# docker-content-digest on ghcr.io, quay.io and registry.k8s.io, 2026-09-28).
DIGEST=$(sed -n 's/^Digest: //p' "$S/pull.txt")
echo "$DIGEST" | grep -Eq '^sha256:[0-9a-f]{64}$' || { echo "ABORT: no manifest digest"; exit 1; }
echo "$DIGEST" > "$S/digest.txt"
```

If the tarball digests match, note it. **If they differ, do not stop** — a
repackage is common and usually benign. What matters is step 4.

**Step 4 — MANDATORY GATE: render both charts against the LIVE values and diff.**

```bash
helm -n $NS get values $REL --all -o yaml > "$S/live-values.yaml"
test "$(wc -l < "$S/live-values.yaml")" -gt 3 || { echo "ABORT: empty live values"; exit 1; }
mkdir -p "$S/old" "$S/new"
tar xzf "$S/deployed.tgz"    -C "$S/old"
tar xzf "$S/$CHART-$VER.tgz" -C "$S/new"
KV=$(kubectl version -o json | python3 -c 'import sys,json;v=json.load(sys.stdin)["serverVersion"];print(v["major"]+"."+v["minor"])')
for w in old new; do
  helm template $REL "$S/$w/$CHART" -n $NS -f "$S/live-values.yaml" \
    --kube-version "$KV" > "$S/render-$w.yaml" 2> "$S/render-$w.err"
  # GATE-CAN-FAIL: two EMPTY renders diff as identical. Both must contain manifest documents (the real
  # renders are as short as 17 lines for npu and 23 for gpu, so a line-count floor false-aborts: count documents).
  grep -q '^kind:' "$S/render-$w.yaml" || { echo "ABORT: $w render has no manifest documents -> $(head -3 "$S/render-$w.err")"; exit 1; }
done
test "$(grep -c '^kind:' "$S/render-old.yaml")" = "$(grep -c '^kind:' "$S/render-new.yaml")" || { echo "ABORT: object count differs old vs new"; exit 1; }
diff -u "$S/render-old.yaml" "$S/render-new.yaml" | tee "$S/render.diff"
```

**This diff can fail (demonstrated 2026-12-12, helm v4.3.2, paperless-ngx 0.24.1, live values).** The identical
render + `diff -u` pipeline, run on the OCI chart against a copy whose `Chart.yaml` version carries the build-metadata
suffix (`0.24.1+4a8b2cbe3967`, the pinned digest's first 12 hex), produced a NON-empty `render.diff`: 2 hunks,
`helm.sh/chart: paperless-ngx-0.24.1` -> `paperless-ngx-0.24.1_4a8b2cbe3967`. So a one-token rendered change is
detected. The same day the reviewer's old-vs-new renders diffed to 0 lines for all six releases (falco 10 kinds,
NFD 19, operator 18, gpu 1, npu 1, paperless-ngx 2).

(2026-11-03 dry run, falco 9.2.2: deployed and OCI tarballs byte-identical, both renders 736 lines, `render.diff` empty. The known-bad: with `helm` missing from PATH both renders are 0 lines and the `^kind:` assertion aborts. `helm` on PATH works in agent shells; `mise exec -- helm` failed in one sandboxed shell here, which is environment-specific: just require `helm version --short` to print the pinned version — v4.3.2 since the mise pin moved; re-dry-run 2026-12-12 with 4.3.2: falco renders 744 lines both sides (helm 3.22.1 printed 736), `render.diff` empty, rollpred unchanged.)

**Gate:** `render.diff` must be **empty**, or contain only differences you can
name and justify in the commit message (`Chart.yaml` maintainers, a stray dev file
the `.helmignore` misses). **Any rendered-object difference — an image, an RBAC
rule, a probe, a resource limit, a NetworkPolicy — aborts this component.** It is
then a chart *change* wearing a source change's clothes, and needs its own plan.

Then predict the roll the way helm-controller will cause it. Under `chartRef` the
chart version becomes `<VER>+<first 12 hex of the pinned digest>`; re-render with
that version and diff every workload's whole pod template (labels AND `checksum/*`
annotations — a labels-only check missed falco and node-feature-discovery):

```bash
D12=$(sed 's/^sha256://' "$S/digest.txt" | cut -c1-12)
rm -rf "$S/newmeta"; cp -R "$S/new" "$S/newmeta"
sed -E "s/^version:[[:space:]]*.*/version: $VER+$D12/" "$S/new/$CHART/Chart.yaml" > "$S/Chart.meta.yaml" && cp "$S/Chart.meta.yaml" "$S/newmeta/$CHART/Chart.yaml"
grep -q "^version: $VER+$D12$" "$S/newmeta/$CHART/Chart.yaml" || { echo "ABORT: the Chart.yaml version rewrite did not apply (a silent sed no-op would make rollpred print a false 'none')"; exit 1; }   # BSD sed: [[:space:]], not \s
helm template $REL "$S/newmeta/$CHART" -n $NS -f "$S/live-values.yaml" --kube-version "$KV" > "$S/render-newmeta.yaml" 2> "$S/render-newmeta.err"
python3 "$T/rollpred.py" "$S/render-old.yaml" "$S/render-newmeta.yaml"
```

Read the output as the restart list for the commit message and for Assertion 2.
Every release must end with the line `ROLL-PREDICTION:`; no such line means the tool
broke, not that nothing rolls. Dry-run 2026-11-03 (live pins): **falco** prints two
`WILL ROLL: DaemonSet/falco …checksum/config` / `…checksum/rules` lines (the known-bad
demonstration of the old predictor's blindness: it printed nothing for falco);
**node-feature-discovery** prints `WILL ROLL: DaemonSet/node-feature-discovery-worker`
and `Deployment/node-feature-discovery-master` (+ an informational hook-Job line);
**paperless-ngx** and the three **Intel** releases print only `ROLL-PREDICTION: none`.

**Step 5 — write the manifests.** `ocirepository.yaml` goes in the **app's own
folder**, not in `kubernetes/flux/meta`. That is the second half of the fix: a
source inside `cluster-apps` can only break its own app's Kustomization, while
every object under `./kubernetes/flux/meta` sits behind `cluster-meta`'s
`wait: true` and can block the whole tree. Follow `43a3b3e4` + `0c77bbb0`.

```yaml
---
# yaml-language-server: $schema=https://raw.githubusercontent.com/fluxcd-community/flux2-schemas/main/ocirepository-source-v1.json
apiVersion: source.toolkit.fluxcd.io/v1
kind: OCIRepository
metadata:
  name: <chart>
# Replaces HelmRepository/<repo> (HTTP). Why: an HTTP chart index is a mutable
# third-party URL wired into cluster-meta's wait gate, and spec.verify does not
# exist on the HelmRepository v1 API. See
# runbooks/maintenance/plans/flux-oci-chart-sources.md §1.
#
# THE DIGEST IS THE TRUST ANCHOR, not the tag and not the deny rule. An
# OCIRepository re-resolves tag -> digest every interval and the registry does
# not enforce tag immutability, so a tag overwrite upstream would replace this
# workload within the hour with NO git diff and NO PR. To move versions, change
# tag AND digest together, re-derived from the registry.
spec:
  interval: 1h
  layerSelector:
    mediaType: application/vnd.cncf.helm.chart.content.v1.tar+gzip
    operation: copy
  ref:
    tag: "<VER>"
    digest: sha256:<manifest-digest-from-step-3>
  url: oci://<registry>/<path>
```

Then, in the same commit — `migrate.py` (§8) writes exactly the manifest above, switches
the HelmRelease to `chartRef`, adds `ocirepository.yaml` to the app's `kustomization.yaml`
(or notes that there is none: `intel-device-plugin/vpu`), and optionally deletes the HTTP source:

```bash
# (a) positive control BEFORE the first edit, live: HelmReleases whose chart sourceRef is $REPO.
#     Exact match (the old `grep -rn "name: $REPO"` can never pass: `name: intel` matches intel-device-plugin-*,
#     and `name: node-feature-discovery` matches the HelmRelease's own metadata.name and a dependsOn).
kubectl get helmrelease -A -o jsonpath='{..sourceRef.name}' | tr ' ' '\n' | grep -c -x "$REPO"
#     falcosecurity must print 1 (measured 2026-12-23). For a repository with several releases, read it after each previous
#     commit has reconciled. Any other number, or 0, means a release already moved or the command is broken: ABORT.
python3 "$T/srcrefs.py" "$REPO"                                   # same count from the working tree + the files
# (b) write the manifests. Pass the 6th argument (the HelmRepository file) ONLY on the LAST release that uses $REPO:
#     falco is the only user of falcosecurity, so pass it. migrate.py itself refuses to delete a
#     repository another HelmRelease still uses (that refusal is the deletion gate, demonstrated in §8).
python3 "$T/migrate.py" "$APPDIR" "$OCINAME" "$OCI_PATH" "$VER" "$(cat "$S/digest.txt")" [kubernetes/flux/meta/repositories/helm/$REPO.yaml]
python3 "$T/srcrefs.py" "$REPO"                                   # after the LAST release: 0
```

**Step 6 — validate, then commit (shared-worktree rules).**

```bash
task kubeconform
# DENY-RULE GATE (replaces a literal `grep "$CHART\|$REL" auto-update-policy.yaml`, which printed nothing for all six
# whether or not the rule still matched: the policy holds the GLOB `*intel-device-plugin*`, never the chart name).
# The three Intel releases ARE deny-listed: auto-update-policy.yaml deny[0] `match: "*intel-device-plugin*"`, lane plan,
# holding the order-sensitive 0.37.3 bump for intel-fleet-0.37.3 (the 2026-12-01 i915-allocatable outage). falco,
# node-feature-discovery and paperless-ngx have NO deny rule (they stay auto-updatable, which is why Step 0b matters).
# The move renames the Renovate dep from "$CHART" to "$OCI_PATH"; the rule that matches must not change. Uses
# auto-update.py's OWN matcher ($T/denycheck.py, §8). Run from the repo root.
python3 "$T/denycheck.py" "$CHART" "$OCI_PATH" | tee "$S/deny.txt"
test "$(grep -c '^DENY-MATCH-SAME$' "$S/deny.txt")" = 1 || { echo "ABORT: deny rule would change or policy unreadable: $(tail -1 "$S/deny.txt")"; exit 1; }
#   expected 2026-12-23: falco prints (None, None, None) on both sides, then DENY-MATCH-SAME.
#   known-bad: python3 "$T/denycheck.py" intel-device-plugins-operator ghcr.io/intel/helm-charts/idp-operator
#   -> DENY-MATCH-CHANGED, exit 1, gate count 0 (measured 2026-12-12).
git add -N $APPDIR/ocirepository.yaml          # --only cannot name an untracked file without intent-to-add
# falco: use the exact commit command in §1.00 step 4. Shape for a later release that does NOT delete its repo:
#   git commit --only $APPDIR/ocirepository.yaml $APPDIR/kustomization.yaml $APPDIR/helmrelease.yaml -F "$S/msg.txt"
# last-user releases add the two meta paths:
#   ... kubernetes/flux/meta/repositories/helm/$REPO.yaml kubernetes/flux/meta/repositories/helm/kustomization.yaml
git log -1 --format=%s; git show --stat HEAD        # the subject must be YOURS and every file yours
git push
```

The commit message must state: the deployed tarball digest/size, the OCI layer
digest/size, that `render.diff` was empty (or exactly what it contained), the
pinned `ref.digest`, and **which workloads are expected to roll**.

### 3.3 Stage 0 — teach the pipeline about `chartRef` (do this first)

> **STATUS 2026-11-03: items 1, 2 and 4 are DONE in `97c3e913` and have survived
> weeks of sweeps** (the version snapshot carries `k8s-gateway` with chart 3.7.2;
> `runbooks/tests/test-helmrelease-chartref-shape.py` passes 39/39). **Item 3's
> fail-open is a pre-existing property of G3, not something this plan creates** —
> measured in §1.0 D1: most chart dependencies already resolve no release notes
> today. It is therefore an operator decision (D1), not a Stage 0 task, and the
> old text's claim that the derivation was "fixed" holds only for some OCI paths.

Repo-only; no cluster change. Three edits plus a ground-truth test:

1. **DONE (`97c3e913`).** `runbooks/check-all-versions.py` → `parse_helmrelease()`: when `spec.chartRef`
   is present, resolve the sibling `ocirepository.yaml` in the same directory to
   recover `chart_name` (OCI path's last segment / CR name) and `chart_version`
   (from `ref.tag`), and register the `oci://` URL so
   `get_latest_chart_version()` takes its existing OCI branch.
2. **DONE (`97c3e913`).** Same for `coverage.py` → `_chart_source_for()`, so the chart-publish-age
   cooldown keeps working instead of silently returning `None`.
3. **PARTIAL — derivation fixed, FAIL-OPEN STILL OPEN.** `get_repo_info_from_image()` / `get_chart_repo_info()`: strip a
   `charts` / `charts-mirror` / `helm-charts` / `helm` path segment so G3
   resolves real upstream release notes. Today
   `ghcr.io/k8s-gateway/charts/k8s-gateway` resolves to the nonexistent repo
   `k8s-gateway/charts` and G3 fails **open**.
   The segment strip landed in `97c3e913`, and k8s-gateway's real repo
   (`k8s-gateway/k8s_gateway`, underscore — API-verified) is pinned in the
   mapping table. What remains: a derived `owner/chart` is still a HEURISTIC
   that can 404 (a mirror namespace does not own the upstream project), and
   `auto-update.py`'s G3 still treats an unresolvable lookup as "no breaking
   changes". **Closing this means G3 must refuse to pass when it cannot
   measure**, which changes what is auto-mergeable — own operator decision.
4. **DONE (`97c3e913`).** `runbooks/tests/` — a test that feeds the real migrated
   `kubernetes/apps/network/internal/k8s-gateway/helmrelease.yaml` in and asserts
   `chart_name == 'k8s-gateway'` and `chart_version == '3.7.2'`, with the
   pre-migration file as the negative case. Per
   `docs/sops/audit-script-correctness.md`, a check validated only on synthetic
   input is not validated.

**Stage 0 is satisfied for starting stage 3** (it has survived sweeps — proof in §4.1). D1 blocks no stage as long as Step 0b passes for each release (§1.0).

### 3.4 Stage 2 — `csi-driver-smb` ✅ EXECUTED 2026-09-11, by a different route

> **STOP. DO NOT EXECUTE THE BODY OF THIS STAGE.** It was completed on
> 2026-09-11 in `001ab0ad` + `9a8eb6e5`, but **not** via charts-mirror OCI as
> planned below. Running the text as written would REPLACE an upstream commit
> pin with a third-party mirror pin — a regression, not progress.
>
> What shipped instead, and why it is stronger:
> * **`GitRepository` pinned to `ref.commit: 59dce96e11522a46354d6970393b00b1c2a57351`**
>   (the commit tagged v1.20.3), with `ref.branch: release-1.20` — required
>   because the release is not reachable from `master`, which has diverged.
>   A git commit SHA **is** the content address, so this needs no separate
>   digest pin the way an OCI tag does.
> * **Trust root stays on kubernetes-csi.** charts-mirror is a re-publisher;
>   using it would have moved the root off upstream and required proving the
>   mirror's bytes equal upstream's. That remains a legitimate operator choice,
>   just not the one taken.
> * **A trap this stage's original plan would have walked into:** the repo's
>   `index.yaml` hardcodes an **absolute** tarball URL back to the branch
>   (`…/csi-driver-smb/master/charts/v1.20.3/…`). Pinning the *index* to a
>   version path would still have fetched the *chart* from `master` — a fix
>   that looks real and is not. The GitHub Pages mirror is equally mutable and
>   additionally serves a repackaged 1.20.3.
> * **Verified no-op:** Helm release stayed at **v5** (no v6 secret), all three
>   workload generations 5/5, 0 restarts, 19/19 CIFS StorageClasses, 114/114
>   PVCs Bound, and six real CIFS mounts read including both catastrophic-tier
>   shares. `helm template` identical 619/619 lines, 12/12 objects matching live.
> * **`spec.timeout: 5m` was required** (`9a8eb6e5`): this swapped a few-KB index
>   fetch for a ~118 MB clone **inside the `wait: true` gate** that blocks
>   `cluster-apps`, against a 60s default. Any future GitRepository source in
>   this gate needs the same consideration.
> * **REGRESSION TO CLOSE — version tracking is gone.** Renovate's flux manager
>   reads a GitRepository only via `ref.tag`, and the HelmRelease no longer has
>   a `version:` field, so neither Renovate nor `check-all-versions.py` can
>   compare against upstream; the chart's image tags are frozen at the pinned
>   commit too. Needs a Renovate `customManagers` decision. Do not "fix" it with
>   a comment-only bump PR that auto-update could merge as safe.

#### Original Stage 2 plan (superseded, retained for its reasoning)

It is first because its source is the worst (a **mutable git branch** via
`raw.githubusercontent.com/kubernetes-csi/csi-driver-smb/master/charts` — the same
silent-404 shape that caused today's outage) and its blast radius is the largest
(**all 19 CIFS StorageClasses**, 21 Bound PVCs, including the catastrophic-tier
`cifs-jellyfin-media` / `cifs-plex-media`).

Three things that bound the risk, all verified:

- **No data risk.** All 19 CIFS classes are `reclaimPolicy: Retain`. This stage
  creates and deletes **no PVC** — `docs/sops/storage-safety.md` forbids it for
  CIFS classes and a root-`subdir` class is the 4.7 TB incident. The test in §4.2
  writes through an *already-mounted* volume instead.
- **A node-plugin restart does not unmount.** Existing mounts live in the node's
  mount namespace and survive. What fails during the roll is *in-flight*
  attach/provision, which is why this runs in a window with no other storage work.
- **The source exists and is signed.** `oci://ghcr.io/home-operations/charts-mirror/csi-driver-smb`
  carries `1.20.3` — our exact pin — and is cosign-signed (sigstore bundle, not a
  `.sig` tag; see §1.5(d)).

Read `docs/sops/storage-safety.md` before this stage, not after.

### 3.5 Stage 8 — `unpoller` is blocked, and must not be smuggled in

`oci://ghcr.io/unpoller/helm-chart/unpoller` exists and is signed, but carries
only **2.5.0 → 2.8.0**; a manifest `HEAD` on `2.4.0` returns 404. Our pin is
`2.4.0`. So migrating `unpoller` to OCI **forces a chart upgrade in the same
change**, which violates the §3.2 step-4 gate by construction (the render diff
cannot be empty across a minor bump).

Do not "just take 2.5.0 while we're in there". Write a separate
`unpoller-2.5.0`-style plan with its own release-notes review, and leave
`unpoller` on HTTP until then. It is an internal monitoring exporter with no
consumer depending on its availability for recovery, so parking it is cheap.

### 3.6 Stage 7 — the 11 charts with no OCI source, and which option creates work

Eleven referenced charts have **no OCI artifact anywhere** — not upstream, not in
`charts-mirror`: `apache-superset`, `blakeblackshear` (frigate), `dirsigler`
(uptime-kuma), `elastic` (eck-operator), `influxdata`, `jameswynn` (homepage),
`jellyfin`, `penpot`, `plex`, `rm3l` (adguard-home), `sure`. All 11 publish via
`chart-releaser-action` to a gh-pages `index.yaml` and never run `helm push` —
a reliable negative signal, though a private-but-existing package is
indistinguishable from an absent one over anonymous pulls, so treat each as
*unconfirmed-absent* rather than proven-absent.

| option | ongoing work for us | trust | verdict |
|---|---|---|---|
| **Upstream's own OCI registry** | **none** — Renovate tracks the tag, upstream carries publishing | highest: the chart's canonical distribution point | **always first choice** — it is what stages 3, 5 and 6 use |
| **Contribute the chart to `home-operations/charts-mirror`** | **none per version** after the PR lands — the community runs the sync, artifacts are cosign-signed and Renovate-tracked. **But:** its README prunes a chart **6 months after upstream ships OCI** and says it is our responsibility to move to the official source, so this adds a **recurring re-check**, not a permanent home | maintained community project rather than one person's Pages site | **second choice** and the right answer for most of the 11; one upstream PR per chart |
| **`flux mirror` into `ghcr.io/nachtschatt3n`** | **yes, bounded**: one config file + one scheduled runner (GitHub Action cron or a CronJob) + a GHCR push credential. New upstream versions are picked up automatically by a `version:` semver range — **no per-version push** — but a failing mirror job becomes a new way for a pinned version to be missing | we control the registry; nothing signed upstream to carry over, so we would sign our own | **third choice**, and the right one for `plex` if upstream stays HTTP-only. **Explicitly NOT a fork — it is an automated re-publish, there is nothing to hand-merge.** Note it is v0.x (`flux plugin install mirror` works on our v2.9.6; not installed today) |

What none of these is: **vendoring the chart into this repo.** The operator
rejected that on maintenance-burden grounds and it stays rejected — it is the one
option that creates unbounded per-version hand-work.

**Update 2026-09-28:** `plex` is DONE (102ec800, Shape D GitRepository). `rm3l` was repointed
(59c24761, 2026-09-18) after its host died — a second outage of this plan's exact shape — to a
`raw.githubusercontent.com/rm3l/helm-charts/gh-pages` index, i.e. a mutable-branch source.

**Recommended split for the 11:** propose `plex` and `jellyfin` to
`charts-mirror` first (both are widely used, so the contribution is likely
welcome and the mirror is signed); if `plex` is declined or slow, `flux mirror` it
into our own GHCR, because its mutable-branch source is the second-worst in the
estate. Leave the remaining nine on HTTP **with their risk named in this plan**
rather than pretending the migration is complete — an HTTP source that is
honestly listed as HTTP is not the failure mode that caused today's outage; an
unowned one is.

### 3.7 Stage 9 — `spec.verify`: pilot it, then per registry, never blanket

`spec.verify` fails **closed**: on an artifact it cannot verify, the source stops
reconciling — which on `cilium` or `csi-driver-smb` is not cosmetic.

```bash
# All THREE cosign layouts must be checked (see §1.5(d)):
TOK=$(curl -s "https://ghcr.io/token?scope=repository:<path>:pull&service=ghcr.io" | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
# (1) legacy .sig tag   (2) bare sha256-<digest> tag holding a sigstore bundle
curl -s -H "Authorization: Bearer $TOK" "https://ghcr.io/v2/<path>/tags/list" \
  | python3 -c 'import sys,json;t=json.load(sys.stdin).get("tags") or [];print("sig-tags",sum(1 for x in t if x.endswith(".sig")),"bare-sha-tags",sum(1 for x in t if x.startswith("sha256-") and not x.endswith(".sig")),"of",len(t))'
# (3) OCI 1.1 referrers
curl -s -H "Authorization: Bearer $TOK" "https://ghcr.io/v2/<path>/referrers/sha256:<manifest-digest>" \
  | python3 -c 'import sys,json;d=json.load(sys.stdin);print([m.get("artifactType") for m in d.get("manifests",[])])'
```

**Pilot first, on something expendable.** It is **unverified** whether Flux
2.9.6's `verify.provider: cosign` accepts the newer
`application/vnd.dev.sigstore.bundle.v0.3+json` layout, and that layout covers 5
of the 6 charts-mirror charts plus falco. So: enable `verify` on **one** low-stakes
signed component (`falcosecurity` or `descheduler`), confirm the source still
reconciles **after a deliberate `flux reconcile source oci …`**, and only then
extend it. `matchOIDCIdentity` must be pinned to an identity actually observed —
a drifting identity is the same fail-closed outage with extra steps. Never enable
it on `cilium`, `csi-driver-smb` or `longhorn` until it has soaked a week
elsewhere.

### 3.8 Stage 10 — `source-controller` storage: cap the emptyDir, do NOT give it a PVC

Measured, so the recommendation is evidence-led and the answer is **no PVC**:

- `/data` held **41.8 MB / 328 files** (helmchart 19.1 MB, helmrepository
  16.0 MB, gitrepository 6.8 MB, ocirepository 16 KB) after 5 days and 0
  restarts (2026-09-11); **38.4 MB / 218 helmchart files, 0 restarts since the
  pod started 2026-10-25** (2026-11-03). A PVC would be ~24× oversized for it.
- `deploy/source-controller` is already `replicas: 1` + `strategy: Recreate` in
  the vendored upstream manifest, so the `longhorn-rwo-multi-attach` trap does
  not apply — but an RWO Longhorn volume **pins the pod's reschedule** to a node
  that can attach it. Today a drain reschedules instantly and re-downloads 42 MB;
  with a PVC it waits for detach/reattach. For this cache the PVC makes failover
  *slower*, and it adds a 95th Longhorn volume to the nightly backup set holding
  data that is 100% re-derivable.
- `flux-operator` does support it (`FluxInstance.spec.storage.{class,size}`, both
  required; it templates a hardcoded `PersistentVolumeClaim/source-controller`
  with `ReadWriteOnce` and no PV-name knob, which also collides with the
  speaking-PV-name rule in `docs/sops/longhorn.md`). The option exists and is
  still the wrong one here.
- **The real defect is that both emptyDirs have no `sizeLimit`** while `/data`
  sits on the node root filesystem (69% full when measured 2026-09-11 — re-measure with `talosctl df` before quoting a figure). Cap it via
  `FluxInstance.spec.kustomize.patches` (currently holds one GitRepository `ignore` patch — APPEND, do not replace): `sizeLimit: 2Gi` on
  `data`, something small on `tmp`.
- **And the honest correction to a claim made today:** an OCIRepository's stored
  artifact lives in *the same emptyDir* (`/data/ocirepository`, 2 files measured),
  so migrating to OCI does **not** make chart recovery survive a pod restart. What
  it buys is that the artifact can be **re-fetched** afterwards — an immutable
  digest in a live registry is re-fetchable, a deleted Pages index is not.
  Durability comes from the source being alive and immutable, never from the cache.

This stays in this plan rather than being spun out because it is the other half of
`F-764e4fc3` and is meaningless without the re-fetchability the earlier stages
deliver. It rolls `source-controller` itself — schedule it **last**, alone.

## 4. Verification

`Ready=True` is worthless here on its own: it has been green through two total
internal-DNS outages, and worse, a `Ready` can be served **off the stale emptyDir
cache**. Every assertion below is written to exclude that.

### 4.0 Instruments (added 2026-12-12) — the etcd gate is read at window start AND before each commit

CONTROL: metric apiserver_request_total — `sum(increase(apiserver_request_total{resource="leases",code=~"5.."}[6h]))` (with the `or 0*sum(all lease calls)` arm of §2(0)) must read below 500 at window start and again before the commit; 2026-12-23 it read 239.3 (PASS), 2026-12-12 971.44 (FAIL). `null` = not scraped = FAIL.
CONTROL: alertname EtcdLeaseRenewalErrorsHigh — its rule state in Prometheus `/api/v1/rules` must be `inactive` at the same points; 2026-12-23 it was (PASS), 2026-12-12 it was `firing` (FAIL). No output = rule not loaded = FAIL.

> **CONTENTS ASSERTION 0 (the control plane was quiet for the whole slice):** after the last release,
> re-read both instruments and the Flux controllers' restart counts, and compare them against the
> window-start baseline §2(0) recorded (NOT a figure quoted in this plan: under the etcd stalls the counts
> move between now and the window; 2026-12-23 they read 0 per controller, 1 for flux-operator):
> `kubectl get pods -n flux-system -o custom-columns='N:.metadata.name,R:.status.containerStatuses[0].restartCount' | diff "$HOME/.claude/jobs/flux-oci/flux-restarts-start.txt" -`
> must print nothing. A missing baseline file = the §2(0) gate was not run = FAIL. A restart count that rose during the window
> (or a pod NAME change: a replaced pod resets its count, which the name diff also catches)
> means a controller lost its lease mid-slice: re-run §4.2 Assertion 1 and 2 for every release committed
> after that restart before calling the slice done, and record the restart in the window record.
> The other gates in §4.1-4.3 read Kubernetes objects (OCIRepository status, workload templates, node
> labels/capacity) and Wazuh's `alerts.json`, not Prometheus.

### 4.1 Stage 0 (tooling) — CONTENTS ASSERTION

> **CONTENTS ASSERTION:** the migrated, `chartRef`-sourced component still appears
> in the version snapshot **with a non-empty chart name and version** — measured
> by `runbooks/check-all-versions.py` output and the Quick Overview row for
> `k8s-gateway`, compared to the pre-Stage-0 run where that row's chart cell is
> empty.

```bash
python3 runbooks/check-all-versions.py 2>&1 | grep -v 'mise WARN' | tail -3          # regenerates runbooks/version-check-current.md
grep -n '| `k8s-gateway`' runbooks/version-check-current.md                           # chart cell must read 3.7.2, not '-'  (live 2026-11-03: "| `k8s-gateway` | `network` | 3.7.2 ✅ |")
# Unresolved-sources table: the migrated component must NOT be in it, and the 3 git-sourced charts MUST be (positive control: proves the table was read).
sed -n '/Unresolved chart sources/,/^### Upstream freshness/p' runbooks/version-check-current.md | grep -c -e '`k8s-gateway`'                       # must print 0
sed -n '/Unresolved chart sources/,/^### Upstream freshness/p' runbooks/version-check-current.md | grep -c -e '`plex`' -e '`oc8`' -e '`csi-driver-smb`'  # must print 3 (a 0 here means the section moved and the line above proves nothing)
.venv/bin/python3 runbooks/maintenance-plan.py --validate && echo VALIDATE_OK
.venv/bin/python3 runbooks/tests/test-helmrelease-chartref-shape.py | tail -1         # expect "39 passed, 0 failed"
```

The G3 question formerly gated here with a `grep -c 'release notes unavailable…'`
on `auto-update.py` (a gate on a *string*: rewording the message would pass it
without closing anything) is now decision **D1** in §1.0 plus the per-component
Step 0b probe, whose failure mode was demonstrated.

A still-empty chart cell, or the migrated component appearing in the unresolved table, means Stage 0 did not work and **stages 3-7 must not
start** — each would delete a component from the update pipeline.

### 4.2 Stages 2-7, per component — three assertions, all required

> **CONTENTS ASSERTION 1 (fresh artifact, not stale cache):** the new
> OCIRepository's `status.artifact.revision` equals the manifest digest we pinned
> **and** its `status.artifact.lastUpdateTime` is **after** the push commit's
> timestamp. A `Ready` whose artifact predates the commit is the cache answering.
> (With `ref.digest` pinned the live OCIRepositories — k8s-gateway and the ARC pair —
> report `revision = sha256:<manifest digest>` with NO `<tag>@` prefix, so the literal
> `<VER>@<digest>` compare of the first draft false-failed every component.)

**Before any HelmRelease assertion, the OCIRepository must be `Ready=True`** (this is the first in-cluster use of `registry.k8s.io` as an OCIRepository, for node-feature-discovery; a source that cannot fetch leaves the HelmRelease stuck with the OLD pods kept running, which `git revert` fixes):

```bash
kubectl -n $NS wait --for=condition=Ready ocirepository/$OCINAME --timeout=5m          # must print "... condition met"; a timeout = STOP, inspect `describe`, revert if the registry path is wrong
REV=$(kubectl -n $NS get ocirepository $OCINAME -o jsonpath='{.status.artifact.revision}')
test "$REV" = "$(cat "$S/digest.txt")" && echo REVISION-IS-PINNED-DIGEST      # must print it; known-bad: compare to "$VER@$(cat "$S/digest.txt")" -> never equal
# Freshness gate, printed verdict (was an eyeball compare of a UTC 'Z' time against a local +01:00 offset).
# The commit time is read PATH-SCOPED from the file this release's commit created, not from HEAD: in the shared
# worktree another session can commit after ours, and HEAD's newer time would false-fail a fresh artifact.
python3 -c "import sys,datetime as d;a=d.datetime.fromisoformat(sys.argv[1].replace('Z','+00:00'));c=d.datetime.fromisoformat(sys.argv[2]);print('ARTIFACT-AFTER-COMMIT' if a>c else 'STALE-ARTIFACT');sys.exit(0 if a>c else 1)" \
  "$(kubectl -n $NS get ocirepository $OCINAME -o jsonpath='{.status.artifact.lastUpdateTime}')" \
  "$(git log -1 --format=%cI -- $APPDIR/ocirepository.yaml)"                  # must print ARTIFACT-AFTER-COMMIT
# Measured 2026-12-12 on the live network/k8s-gateway OCIRepository (lastUpdateTime 2026-10-25T18:50:15Z):
#   vs its own source commit (2026-09-11T23:00:57+02:00) -> ARTIFACT-AFTER-COMMIT, exit 0;
#   known-bad, vs a later commit (HEAD, 2026-12-12) -> STALE-ARTIFACT, exit 1;
#   known-bad, empty lastUpdateTime or empty commit time -> ValueError traceback, exit 1, no ARTIFACT-AFTER-COMMIT line.
```

> **CONTENTS ASSERTION 2 (workload change equals the PREDICTED change, nothing else):**
> exactly **one** new Helm revision whose `chartVersion` is `<VER>+<digest12>`; every
> Deployment/StatefulSet/DaemonSet keeps the same images, replica counts and container
> set (`SPEC` lines identical); and the `VOL` lines differ **only** as Step 4's
> `rollpred.py` predicted. **No-roll releases** (paperless-ngx, the three Intel
> releases): the `VOL` lines — generation, pod names, `creationTimestamp`, restart
> counts — are IDENTICAL. **Rolling releases** (falco, node-feature-discovery, and the
> later-stage ones): generation +1, `checksum/*` / `helm.sh/chart` change, new pods Ready with 0
> restarts, each pod's `creationTimestamp` after the commit.

```bash
export NS REL WL
test "$(grep -c '^SPEC' "$S/baseline.txt")" -gt 0 || { echo "ABORT: empty baseline"; exit 1; }
bash "$S/collect.sh" > "$S/after.txt" || { echo "ABORT: after-collect failed"; exit 1; }
diff <(grep '^SPEC' "$S/after.txt") <(grep '^SPEC' "$S/baseline.txt") && echo SPEC-IDENTICAL   # must print SPEC-IDENTICAL
# NO-ROLL release: must print NO-ROLL-CONFIRMED.   ROLLING release: the diff is EXPECTED non-empty; read it against rollpred.py's output.
diff <(grep '^VOL' "$S/after.txt") <(grep '^VOL' "$S/baseline.txt") && echo NO-ROLL-CONFIRMED
# Known-bad demo (run once): sed 's/:[^:)]*)/:bogus)/' "$S/baseline.txt" > "$S/bad.txt";
# diff <(grep '^SPEC' "$S/bad.txt") <(grep '^SPEC' "$S/baseline.txt") must be NON-empty.
kubectl -n $NS get events --field-selector type=Warning --sort-by=.lastTimestamp | tail -20
```

> **CONTENTS ASSERTION 3 (behavioural, per component):** the thing the chart
> delivers still works, asserted directly. Use the row for the component:

| component | the assertion — not `Ready`, not `Running` |
|---|---|
| `csi-driver-smb` | **A real read/write round-trip through an already-mounted CIFS volume** in an existing pod (write a probe file, read it back, remove it), on a **non-catastrophic** class; plus all 21 CIFS PVCs still `Bound` and `csi-smb-node` 3/3 Ready. **Create and delete NO CIFS PVC** (`docs/sops/storage-safety.md`). |
| `longhorn` | RW round-trip through an existing `longhorn` PVC, **and** volume counts by `state`/`robustness` identical to the §2(4) baseline, **and** the next `storage/daily-backup-all-volumes` run completes (cross-check its newest Completed Backup CR — lastBackupAt can lag, docs/sops/backup.md). |
| `cilium` | Cross-node pod-to-pod reachability **and** in-cluster DNS resolution from a pod, after the DaemonSet settles; `cilium-dbg status --brief` on each node returns OK on all 3. |
| `jetstack` (cert-manager) | Create a throwaway `Certificate` in a scratch namespace, assert it reaches `Ready` within 2 min (this exercises the webhook, which is the part that rolls), then delete it. |
| `authentik` | **A real login through each affected path** (`docs/sops/authentik.md`); do not trust `/-/health/ready`. Re-run the outpost `kubernetes_disabled_components` audit **from the live outpost list**, not a repo grep. |
| `grafana`, `opentelemetry`, `unpoller`, `elastic` | **The series still arrive**: scrape target `up == 1` *and* a representative series non-empty over a window starting **after** the roll; for log-emitting components a **non-zero document floor** in Elasticsearch, not just a ceiling. |
| `external-dns` | A record it owns still resolves publicly **and** internal names still resolve through the internal resolver. Counts, not names. (Log-absence is NOT a PASS criterion — it was never shown to match a known-bad case.) |
| `nextcloud` | `occ status` plus a file listing returning a non-zero count — its MariaDB StatefulSet rolls. |
| `gabe565` (paperless-ngx) | **No restart expected, so assert exactly that**: the pod name and `creationTimestamp` captured in the baseline (`VOL pod …` line) are IDENTICAL after (`NO-ROLL-CONFIRMED`), the HelmRelease is Ready on the new revision, **and** the HTTPRoute serves real content: `H=$(kubectl get httproute paperless-ngx -n office -o jsonpath='{.spec.hostnames[0]}')`, `curl -sS -o "$S/pl.html" -w '%{http_code} %{size_download}\n' "https://$H/accounts/login/"` prints `200` and more than 2000 bytes, and `grep -c -i paperless "$S/pl.html"` is at least 1. Dry-run: live login page = `200 6889`, 2 matches; **known-bad** `https://$H/definitely-not-here/` = `302 0`, 0 matches. (The earlier consume-directory round trip created a document, contradicted "count equal", and tested nothing a non-restarting release could have broken.) |
| `plex`, `jellyfin` | Library item **counts** match the pre-roll baseline (counts only — never titles, in any committed artifact). |
| `intel` (operator, gpu, npu) | **No restart**: `bash "$T/nodesnap.sh" | diff - "$S/nodes-before.txt"` is empty (12 rows: per node `intel.feature.node.kubernetes.io/gpu` and `/npu` labels plus `gpu.intel.com/i915` and `npu.intel.com/accel` capacity; 2026-11-03 baseline: all `true`, `i915=5`, `accel=1` on all 3 nodes) **and** the DaemonSet pods are unchanged (`intel-gpu-plugin-intel-gpu-plugin` / `intel-npu-plugin-intel-npu-plugin` `VOL pod` lines identical; the operator's controller-manager pod identical). `nodesnap.sh` exits 1 unless it sees exactly 12 rows (an empty capacity map is the silent failure). |
| `node-feature-discovery` | **Restarts (worker DaemonSet 3/3, master Deployment 1/1).** **Third workload, no roll:** `collect.sh` baselines THREE workloads through the `helm.toolkit.fluxcd.io/name=node-feature-discovery` label (verified live 2026-12-12): the worker DaemonSet, the master Deployment AND `deployment/node-feature-discovery-gc`. Expected for the gc Deployment: its `VOL` lines (gen, chartlabel, checksums, pod name + creationTimestamp) IDENTICAL before/after; rollpred re-run 2026-12-12 (0.20.1, digest `5c4df0919041…`) printed `WILL ROLL` only for `DaemonSet/node-feature-discovery-worker` and `Deployment/node-feature-discovery-master` (both `checksum/config`) plus the informational `HOOK/JOB-TEMPLATE-CHANGED … Job/node-feature-discovery-prune` line. A changed gc `VOL` line is unpredicted: STOP and revert (§5). `kubectl rollout status` can green-light the OLD generation: assert, copy-paste, the worker `kubectl get ds node-feature-discovery-worker -n kube-system -o jsonpath='{.status.observedGeneration} {.metadata.generation} {.status.numberReady} {.status.updatedNumberScheduled} {.status.desiredNumberScheduled}'` (live `5 5 3 3 3`) and the master `kubectl get deploy node-feature-discovery-master -n kube-system -o jsonpath='{.status.observedGeneration} {.metadata.generation} {.status.readyReplicas} {.status.updatedReplicas} {.spec.replicas}'` (live `5 5 1 1 1`) — first two equal, remaining three equal the expected count; **then** `bash "$T/nodesnap.sh" | diff - "$S/nodes-before.txt"` must be EMPTY — the same 12 rows, with before/after values pasted into the commit/GO record. This is the gate that matters: the Intel device plugins are scheduled by the NFD-published `intel.feature…/gpu|npu` labels, so a label lost during the NFD roll would evict the plugin pods and drop `gpu.intel.com/i915` for the seven GPU consumers. If the snapshot differs, re-run it every 30 s for up to 5 minutes (labels are re-published after the master settles) and declare a regression only if the difference persists past that bounded poll; then STOP and revert (§5). |
| `falcosecurity` | **Restarts once (DaemonSet `falco`, 3 pods, `maxUnavailable: 1`).** Run "falco post-roll gate" below this table. `Deployment/falco-k8s-metacollector` must NOT restart: `collect.sh` also baselines it, and its `VOL` lines (gen 3, no checksums, pod name + creationTimestamp) must be identical before and after; a changed line is unpredicted: STOP and revert (§5). |
| everything else | The app's own HTTPRoute returns its real content (non-empty, not an error page) on the path a user would use. |

**falco post-roll gate (all of it required):**

```bash
# (1) Readiness. `rollout status` can green-light the OLD generation, so read the numbers.
kubectl get ds falco -n security -o jsonpath='{.status.observedGeneration} {.metadata.generation} {.status.numberReady} {.status.updatedNumberScheduled} {.status.desiredNumberScheduled}{"\n"}'
#     baseline 2026-12-23: 34 34 3 3 3. PASS = first two equal AND higher than the baseline, last three all 3. Wait up to 15 min (HelmRelease timeout).
kubectl get ds falco -n security -o jsonpath='{.spec.template.metadata.annotations.checksum/config}{"\n"}'    # must start with the value rollpred.py predicted (135ba72d at 9.2.2)
# (2) Rules loaded: 0 on every pod. A malformed rule set shows here.
for p in $(kubectl get pods -n security -l app.kubernetes.io/name=falco -o name); do kubectl logs -n security "$p" -c falco --tail=200 | grep -c '\[error\]'; done
# (3) Sink: alerts from all three NEW pods reach Wazuh. Give this Bash call a 600000 ms timeout (it polls up to 9 min).
bash "$T/falco_gate.sh" post "$(git log -1 --format=%cI -- $APPDIR/ocirepository.yaml)"; echo "rc=$?"
#     PASS = FALCO-SINK-OK and rc=0.   rc=2 + ROLL-NOT-DONE = (1) is not finished, wait and re-run.   rc=2 + SINK-READ-BROKEN = read problem, not a verdict.
# (4) ONLY after rc=1 (FALCO-SINK-FAIL): find out which leg is broken before you revert.
date -u; for p in $(kubectl get pods -n security -l app.kubernetes.io/name=falco-log-rotate -o name); do kubectl exec -n security "$p" -- tail -n 1 /var/run/falco/falco.log | cut -c1-70; done
#     Silent node's last line is OLD (minutes): falco is not producing -> REVERT (§5).
#     Its last line is FRESH (seconds): falco works and the wazuh-agent leg is broken -> do NOT revert (it would only restart falco again); report it.
```

### 4.3 Whole-plan assertion, at the end of every stage

```bash
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'     # cluster-meta AND cluster-apps
kubectl get helmrepository -A --no-headers | wc -l           # baseline 2026-12-23: 34 (25 HTTP + 9 oci). After falco: 33
kubectl get ocirepository  -A --no-headers | wc -l           # baseline 2026-12-23: 9. After falco: 10
```

And the one that actually proves the point of the whole plan — run it **once**,
after the last app stage, in an attended window:

```bash
kubectl -n flux-system rollout restart deploy/source-controller
# then assert EVERY HelmRelease re-reconciles from its source with a COLD cache:
flux get sources all -A | awk 'NR==1 || $5 != "True"'
flux get helmreleases -A | awk 'NR==1 || $5 != "True"'
```

This is the scenario `F-764e4fc3` is about. It is the only real test of
re-fetchability, and it is exactly why it does not run mid-stage: a component
still on HTTP whose upstream has died will fail here, and that is the finding, not
a regression of this plan.

## 5. Rollback

Per component, and always the same shape because every stage is
`rollback_class: git-revert`:

```bash
git revert --no-edit <sha>    # restores the HelmRepository file + its kustomization
                              # entry + the HelmRelease chart block, atomically
git push
```

Then **confirm the cluster is actually back** — do not assume:

```bash
kubectl -n flux-system get helmrepository $REPO -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # True
kubectl -n flux-system get helmchart $NS-$REL -o jsonpath='{.status.artifact.revision}{"\n"}'                         # re-created
kubectl -n $NS get helmrelease $REL -o json | python3 -c "import sys,json;d=json.load(sys.stdin);print(d['status'].get('lastAttemptedRevision'), [(h['version'],h['chartVersion'],h['status']) for h in d['status']['history']])"
export NS REL WL
bash "$S/collect.sh" > "$S/reverted.txt" || { echo "ABORT: post-revert collect failed"; exit 1; }
# Compare ONLY what a revert must restore. The full collect.sh output can never diff clean: it carries the HR revision,
# the Helm history (which GAINS entries on a revert) and the HelmChart line. Pod names/timestamps and generations also
# legitimately differ for the releases that restarted.
diff <(grep '^SPEC' "$S/reverted.txt") <(grep '^SPEC' "$S/baseline.txt") && echo SPEC-BACK-TO-BASELINE        # every release: must print it
# falco and node-feature-discovery additionally: the workload VOL lines minus generation and minus the pod lines.
# The checksum/* annotations must be the BASELINE values again, i.e. the pod template is the pre-move one.
diff <(grep '^VOL' "$S/reverted.txt" | grep -v '^VOL pod' | sed -E 's/ gen [0-9]+//') \
     <(grep '^VOL' "$S/baseline.txt" | grep -v '^VOL pod' | sed -E 's/ gen [0-9]+//') && echo VOL-TEMPLATE-BACK-TO-BASELINE
```

If `VOL-TEMPLATE-BACK-TO-BASELINE` is absent right after the push, the HelmRelease may simply not have reconciled yet: re-run once it shows the reverted revision, for up to about 10 minutes; persistent absence means STOP. (Dry-run 2026-11-03 against live falco: both lines print. **Known-bad:** a baseline whose `checksum/config` prefix is replaced by the predicted post-move value (`sed 's/2bd4ff4b/135ba72d/'`) makes the second `diff` non-empty and `VOL-TEMPLATE-BACK-TO-BASELINE` is not printed — i.e. a falco still on the moved template is caught. The `VOL pod` lines are excluded on purpose: a rolled DaemonSet has new pod names and `creationTimestamp`s after the revert.)

Three revert-specific facts, so they are not mistaken for failure:

1. **The revert rolls the workload a second time** — `helm.sh/chart` loses its
   `_<digest>` suffix, so the pod template changes back. Budget **two** rolls per
   component, not one. This is the main reason stages 2, 5 and 6 want an attended
   window with slack.
2. **The revert re-creates a dependency on the HTTP index.** If the revert is
   because the OCI path was wrong, fine. If the HTTP source is *also* sick,
   reverting restores a broken source into `cluster-meta`'s wait gate and
   re-blocks all delivery. Check first:
   `curl -sS -o /dev/null -w '%{http_code}\n' <repo-url>/index.yaml`.
3. **Stage 1 (the 6 deletions) reverts cleanly but pointlessly** — the objects
   were referenced by nothing. If something broke after Stage 1 the cause is
   elsewhere; re-adding the sources will not fix it.

4. **falco (the next slot).** The revert restarts falco a second time, because the checksum annotations return to `2bd4ff4b` / `ceb01812`. Afterwards re-run the §4.2 falco post-roll gate, with the REVERT commit's time: `bash "$T/falco_gate.sh" post "$(git log -1 --format=%cI -- $APPDIR/helmrelease.yaml)"`. The expected `checksum/config` is then `2bd4ff4b`. Before reverting, check that `https://falcosecurity.github.io/charts/index.yaml` answers 200 (fact 2 above).
5. **The five releases moved on 2026-12-20** are finished and are not part of a falco rollback. If one must go back later, the Intel order is npu, then gpu, then operator, because only the npu commit brings `intel.yaml` back.

For Stage 0 the rollback is the same `git revert`, confirmed by the version
snapshot regaining its pre-change row count. For Stage 10 it removes the
`kustomize.patches` entry and `source-controller` returns to an unbounded
emptyDir.

## 6. Interference notes

- **Every stage perturbs the delivery path itself.** `cluster-meta` has
  `wait: true` and `cluster-apps` `dependsOn` it, so a mistake in any stage blocks
  *all* deployments, not just the component's. Run this plan's stage **first** in
  its window, so a failure is diagnosed before other work is misattributed to it.
  Plans outside `conflicts_with` may follow the falco commit once §4.2 and §4.3 are
  green; stages 5, 6 and 10 should have their window alone.
- **A node roll restarts source-controller (cold cache): never share a window with one;
  talos-1.14.1 executed 2026-09-27.** (Historical: this was `conflicts_with: [talos-1.14.0]`.) A node
  roll restarts `source-controller` and empties the 122-artifact cache; it also
  rebuilds ~50 Longhorn replicas per node. Stages 2 and 6 roll the CSI driver,
  `longhorn-manager` and the CNI DaemonSet. Never the same window, preferably not
  the same weekend.
- **Falco slot rules (2026-12-23).** Etcd gate first; Step 0 (safe updates) before it; no plan from `conflicts_with` in the same slot; nothing else that touches falco, Wazuh or `nic-link-watchdog` while this runs (the sink gate reads all three). If planned switch work needs the watchdog in `paused`, do it in another slot.
- **Slot reality, 2026-12-23 (`maintenance-plan.py --open`).** `sat-attended:2026-12-26` holds no plan; 40 minutes fit. `sun-attended:2026-12-27` holds `longhorn-priority-class-critical` (conflict). 2027-01-02, 01-09, 01-10 and 01-16 each hold at least one plan from `conflicts_with`. Not `nightly`: `autonomy_override: human-gated`.
- **Later-stage frontmatter (restore when slotting that stage).** Re-check each name against the open plans first.
  - Stage 4: namespaces kube-system, network, monitoring; shared public-dns.
  - Stage 5: namespaces kube-system, monitoring, office, ai; shared authentik, monitoring; conflicts `anythingllm-1.20`, `authentik-2026.11.0`, `bitnamilegacy-exit-nextcloud-db`, `edot-collector-0.167.0`, `grafana-14.9.0`, `redis-fleet-8.12.2` (each changes or gates on a HelmRelease that Stage 5 re-sources).
  - Stage 6: namespaces kube-system, cert-manager, storage; shared cni-adjacent, cert-manager, storage/longhorn, node-power-thermal; conflicts `absenty-drop-npm-runtime`, `cilium-1.20.6`, `envoy-gateway-1.10.1`, `media-naming-p3`, `memgraph-3.15.0`, `otbr-0.4.0`, `otbr-thread-rcp-recovery`, `voice-support-0.4.0` (Stage 6 rolls cilium / longhorn-manager under them).
  - Stage 10: `fluxinstance/flux`; already covered by the two flux conflicts.
- **Ordering is fixed by dependency, not preference.** Stage 0 before any of 2-7
  (otherwise each migration silently deletes a component from the update
  pipeline). Stage 1 may share Stage 0's window — it is subtraction only. Stage 2
  before 3-7 only because blast radius should be retired while attention is high;
  Stage 3 ran first in the end (2026-12-20) and only falco is left of it. Stage 9 only after a soak. Stage 10 last,
  alone.
- **At most one component per window in Stage 6**, and never `cilium` +
  `longhorn` together: CNI churn plus storage-control-plane churn in one window is
  how a recoverable mistake becomes an unrecoverable one.
- **Concurrent sessions.** Four commits touched this area on 2026-09-11
  (`43a3b3e4`, `0c77bbb0`, `5a7baeb5`, `4dfc3e32`); three more since (`67216b3b` external-secrets, `a03a8616` ARC OCIRepositories, `102ec800` plex GitRepository). Re-read
  `kubernetes/flux/meta/repositories/helm/` and the `k8s-gateway` app folder
  before Stage 1, and adjust rather than reverting anyone's work. Commit with
  `git commit --only <explicit paths>`; verify with `git show --stat HEAD`.
- **This plan merges no Renovate PR and changes no chart version.** If a
  component's `render.diff` is non-empty, that is a version change in disguise:
  stop, and let it be planned as one (`unpoller` is the known instance, §3.5).

## 7. Appendix — per-component source inventory (probed 2026-09-11)

Verdicts came from live registry `tags/list` + per-version manifest `HEAD` calls;
nothing is listed as present unless a call returned it. **Re-derive the digest at
execution time** — the digests are deliberately not recorded here, because a
stale digest in a plan is worse than no digest.

### Upstream-native OCI (13 repos) — first choice, no mirror needed

**Update 2026-12-23.** `intel`, `gabe565` and `node-feature-discovery` are DONE. Live pins below that moved were re-read
and confirmed in the OCI registry with `helm show chart`; the "rolls?" column is still the 2026-11-03 measurement.

Re-probed 2026-11-03 (anonymous registry `HEAD` on the manifest of the version
each live HelmRelease pins). A "signed" column was **not** re-probed and is
carried from 2026-09-11 for orientation only; re-check at Stage 9. Versions
move before the window: `VER` is read from the live HelmRelease in §3.2.

| HelmRepository | OCI path | live pin — present in OCI? | signed (2026-09-11) | rolls? | stage |
|---|---|---|---|---|---|
| `authentik` | `ghcr.io/goauthentik/helm-charts/authentik` | 2026.8.7 yes (2026-12-23) | no | yes (label AND `checksum/secret`) | 5 |
| `cilium` | `quay.io/cilium/charts/cilium` | 1.20.5 yes (2026-12-23) | yes (referrers) | yes | 6 |
| `falcosecurity` | `ghcr.io/falcosecurity/charts/falco` | 9.2.2 yes (2026-12-23) | yes (bundle v0.3) | **yes (DaemonSet, checksum annotations)** | 3 |
| `gabe565` | `ghcr.io/gabe565/charts/paperless-ngx` | 0.24.1 yes | no | no | 3 — DONE |
| `grafana` | `ghcr.io/grafana-community/helm-charts/grafana` | 14.7.0 yes (2026-12-23) | no | yes | 5 |
| `intel` | `ghcr.io/intel/helm-charts/intel-device-plugins-{operator,gpu,npu}` | 0.37.1 yes (all 3) | no | no | 3 — DONE |
| `jetstack` | `quay.io/jetstack/charts/cert-manager` | `v1.21.4` yes (2026-12-23) | yes (legacy `.sig`) | yes | 6 |
| `mintplex-labs` | `ghcr.io/mintplex-labs/helm-charts/anythingllm` | 1.0.0 yes | no | yes | 5 |
| `nextcloud` | `ghcr.io/nextcloud/helm/nextcloud` | 9.4.7 yes (2026-12-23) | no | **no** (re-measured; was listed as rolling) | 5 |
| `node-feature-discovery` | `registry.k8s.io/nfd/charts/node-feature-discovery` | 0.20.1 yes | yes (legacy `.sig`) | **yes (worker DaemonSet + master Deployment)** | 3 — DONE |
| `open-webui` | `ghcr.io/open-webui/helm-charts/open-webui` | 19.3.0 yes (2026-12-23) | no | yes | 5 |
| `opentelemetry` | `ghcr.io/open-telemetry/opentelemetry-helm-charts/opentelemetry-kube-stack` | 0.29.1 yes (2026-12-23) | no | **no** (re-measured; was listed as rolling) | 5 |
| `unpoller` | `ghcr.io/unpoller/helm-chart/unpoller` | **2.4.0 ABSENT (404, re-checked 2026-12-23)**, 2.5.0 present | yes (legacy `.sig`) | yes | **8 — blocked** |

**Two traps in this table.** `grafana`: the obvious path
`ghcr.io/grafana/helm-charts/grafana` **exists but is stale** — 138 tags ending at
9.4.5/10.5.x, no 12.x or 13.x. Pinning it would silently move us three major
chart versions backwards. Use `grafana-community`, which matches the HTTP repo we
already use. `jetstack`: both `v1.21.1` and `1.21.1` resolve — pin the form the
HelmRelease already uses (`v1.21.4` today) so the render diff stays empty.

### `charts-mirror` only (5 repos remain in scope) — all cosign-signed (2026-09-11), pins re-checked 2026-12-23

`oci://ghcr.io/home-operations/charts-mirror/<chart>`: `descheduler` 0.37.0 ·
`external-dns` 1.24.0 · `headlamp` 0.46.0 · `metrics-server` 3.14.0 (stage 4) ·
`longhorn` (stage 6) — the first four are present at the live pin (2026-12-23). **`longhorn` is not:** the live pin is 1.12.2 and the mirror returned `not found` for it (1.12.1 is there). (`csi-driver-smb` is
moot: stage 2 went to a commit-pinned GitRepository.)

**BLOCKED on operator decision D2 (§1.0):** docs/sops/flux-chart-source-pinning.md
§4.1 rung 4 says a third-party mirror is a different trust decision and never a
cleanup step of a plan. None of these five moves to charts-mirror until the
operator records "charts-mirror accepted for <chart>" in this file.

Two things to carry forward: the mirror **prunes a chart 6 months after upstream
ships OCI**, so these six need a recurring upstream re-check (fold it into the
sweep rather than remembering it). And `headlamp`'s apparent upstream OCI
(`ghcr.io/kubernetes-sigs/headlamp/charts`) is a **private** package —
anonymous pull denied, and the maintainers intend `registry.k8s.io` instead — so
charts-mirror is the correct source for it today, not the ghcr path.

### No OCI anywhere (10 repos remain after plex) — stage 7, PARKED, mirror decision required

`apache-superset` · `blakeblackshear` (frigate) · `dirsigler` (uptime-kuma) ·
`elastic` (eck-operator) · `influxdata` · `jameswynn` (homepage) · `jellyfin` ·
`penpot` · `rm3l` (adguard-home) · `sure`. (`plex` is DONE.)

`plex` WAS the priority of the eleven (DONE 102ec800, Shape D GitRepository); like `csi-driver-smb` it tracks a **mutable
git branch** (`raw.githubusercontent.com/plexinc/pms-docker/gh-pages`). `elastic`
is worth a note because it looks migratable and is not:
`docker.elastic.co/eck/eck-operator:3.5.0` is the **operator image**, not a chart
(it resolves as an OCI image index, whereas every real Helm chart probed returned
config mediaType `application/vnd.cncf.helm.config.v1+json`).

### Unreferenced (0 repos)

None remain. `external-secrets` — the one the operator had HELD — was deleted
on 2026-10-23 by `67216b3b` (F-fb2cc8a2: no consumer, no ExternalSecret CRDs).
Flagged for the operator in the re-plan report because this plan had recorded a
"do not delete" and another session did it; nothing broke (all Flux objects
Ready after).

Already deleted in `7c048735`: `backube` (its `volsync` chart *is* in
charts-mirror, if it is ever wanted again) · `democratic-csi` · `guerzon` ·
`piraeus` · `rook-ceph`.

### Stated as unverified

- **No signature was *validated*.** Only the presence of a signature artifact at
  the expected location was checked; no `cosign verify` ran (cosign is not
  installed locally).
- **Whether Flux 2.9.6 accepts the sigstore-bundle-v0.3 layout** — untested, and
  it gates 6 of the signed candidates. Hence the pilot in §3.7.
- **`registry.k8s.io` cannot be tag-enumerated anonymously** (`tags/list` returns
  an empty array for every path). NFD 0.19.0 was instead confirmed positively by
  `helm show chart … --version 0.19.0`.
- **The 11 "no OCI" verdicts rest on anonymous-pull 401s**, which cannot
  distinguish private-but-existing from absent — the `headlamp` case proves the
  failure mode. Each was corroborated by the project's release automation using
  `chart-releaser`, but treat them as unconfirmed-absent and re-probe before
  committing to a mirror.
- **`flux mirror` is v0.x** and not installed here; its behaviour is documented,
  not exercised.

## 8. Appendix B — tool scripts (each dry-run; known-bad result stated)

Install once per window. `$T` is a fixed path (every agent Bash call is a new shell):

```bash
export T=/Users/mu/.claude/jobs/flux-oci/tools; mkdir -p "$T"
python3 -c 'import yaml' || { echo 'ABORT: python3 lacks PyYAML (run inside the repo mise env so python3 is .venv)'; exit 1; }
```

(rollpred.py, srcrefs.py and migrate.py's deletion check import `yaml`. Measured 2026-12-12: inside `mise env`
`python3` is `.venv/bin/python3` and passes; known-bad `python3 -S -c 'import yaml'` (site-packages disabled) prints
the ABORT line. `/usr/bin/python3` on this Mac also has PyYAML today, so the guard is for a PATH that resolves to an
interpreter without it, which would otherwise surface as a traceback mid-step.)

`rollpred.py` — the roll predictor (Step 4). Known-bad: falco prints two `WILL ROLL` lines; an empty render prints `ABORT: empty render` and exits 2; paperless-ngx / Intel print `ROLL-PREDICTION: none`. A tool that prints nothing at all is broken, not clean: the last line is mandatory.

**`$T/rollpred.py`**

```bash
cat > "$T/rollpred.py" <<'EOT'
import sys, yaml
WL = ("Deployment", "StatefulSet", "DaemonSet")
def load(p):
    out = {}
    for d in yaml.safe_load_all(open(p)):
        if d and "kind" in d:
            out[(d["kind"], d["metadata"].get("name"))] = d
    return out
def diff(a, b, path=""):
    if type(a) != type(b):
        yield path, a, b; return
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            yield from diff(a.get(k), b.get(k), path + "/" + str(k))
    elif isinstance(a, list):
        if len(a) != len(b):
            yield path, a, b; return
        for i, (x, y) in enumerate(zip(a, b)):
            yield from diff(x, y, path + "[%d]" % i)
    elif a != b:
        yield path, a, b
old, new = load(sys.argv[1]), load(sys.argv[2])
if not old or not new:
    print("ABORT: empty render"); sys.exit(2)
n = 0
for key in sorted(set(old) | set(new)):
    if key not in old or key not in new:
        print("OBJECT-SET-CHANGED", key); n += 1; continue
    if key[0] in WL:
        for p, x, y in diff(old[key]["spec"]["template"], new[key]["spec"]["template"]):
            print("WILL ROLL: %s/%s template%s: %s -> %s" % (key[0], key[1], p, str(x)[:60], str(y)[:60])); n += 1
    elif key[0] in ("Job", "CronJob"):
        t = lambda o: (o["spec"].get("jobTemplate") or {}).get("spec", o["spec"]).get("template")
        for p, x, y in diff(t(old[key]), t(new[key])):
            print("HOOK/JOB-TEMPLATE-CHANGED (no running pod is replaced): %s/%s template%s" % (key[0], key[1], p))
    elif key[0] not in ("ConfigMap", "Secret", "ServiceAccount", "Service", "ClusterRole", "ClusterRoleBinding", "Role", "RoleBinding") and "spec" in old[key]:
        # custom resource consumed by an operator: spec change could roll what the operator owns
        for p, x, y in diff(old[key].get("spec"), new[key].get("spec")):
            print("CR-SPEC-CHANGED: %s/%s spec%s" % (key[0], key[1], p)); n += 1
rolls = n
print("ROLL-PREDICTION: %s" % ("none" if n == 0 else "see lines above"))
sys.exit(0)
EOT
```

`migrate.py` — writes `ocirepository.yaml`, switches the HelmRelease to `chartRef`, adds the kustomization entry if a `kustomization.yaml` exists, and (6th argument) deletes the HelmRepository file and its line, **but refuses (and writes nothing) while any other HelmRelease in `kubernetes/apps/` still uses that repository**. Atomic: every assertion runs before the first write. Known-bad (run 2026-11-03): the gpu migration with `intel.yaml` as 6th argument while the operator and npu releases still use it prints `REFUSING to delete HelmRepository/intel: still used by [...]` and leaves the tree unchanged; an app dir with no `chart.spec` block raises `no spec.chart.spec block found`. The `chart.spec` replacement removes only the 6-space-indented lines under `spec:` and keeps any comment indented less than that (re-tested on all six releases 2026-11-03: falco's 4-line `timeout: 15m` comment survives; the first version's `\s*#.*` alternative ate it).

**`$T/migrate.py`**

```bash
cat > "$T/migrate.py" <<'EOT'
import os, re, sys
# usage: python3 migrate.py <appdir> <ocirepo-name> <oci-url-without-scheme> <tag> <digest> [<helmrepo-file-to-delete>]
appdir, name, url, tag, digest = sys.argv[1:6]
drop = sys.argv[6] if len(sys.argv) > 6 else None
assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest), "digest must be the manifest digest"
ocirepo_text = (f"""---
# yaml-language-server: $schema=https://raw.githubusercontent.com/fluxcd-community/flux2-schemas/main/ocirepository-source-v1.json
apiVersion: source.toolkit.fluxcd.io/v1
kind: OCIRepository
metadata:
  name: {name}
# Replaces the HTTP HelmRepository for this chart (chart index = one mutable third-party URL inside
# cluster-meta's wait gate; spec.verify exists only on OCIRepository). Plan:
# runbooks/maintenance/plans/flux-oci-chart-sources.md. THE DIGEST IS THE TRUST ANCHOR: change tag AND
# digest together, re-derived from the registry, never one alone.
spec:
  interval: 1h
  layerSelector:
    mediaType: application/vnd.cncf.helm.chart.content.v1.tar+gzip
    operation: copy
  ref:
    tag: "{tag}"
    digest: {digest}
  url: oci://{url}
""")
hr = os.path.join(appdir, "helmrelease.yaml")
t = open(hr).read()
new, n = re.subn(r"(?m)^  chart:\n    spec:\n(?:      .*\n)+",
                 f"  chartRef:\n    kind: OCIRepository\n    name: {name}\n", t, count=1)
assert n == 1, "no spec.chart.spec block found in " + hr
ks = os.path.join(appdir, "kustomization.yaml")
ks_new = None
if os.path.exists(ks):
    k = open(ks).read()
    ks_new, n = re.subn(r"(?m)^(  - )((?:\./)?)helmrelease\.yaml$", r"\1\2ocirepository.yaml\n\1\2helmrelease.yaml", k, count=1)
    assert n == 1, "no helmrelease.yaml entry in " + ks
else:
    print("NOTE: no kustomization.yaml in", appdir, "- Flux auto-includes ocirepository.yaml")
mk_new = None
if drop:
    import glob, yaml
    repo = os.path.splitext(os.path.basename(drop))[0]
    others = []
    for f in glob.glob("kubernetes/apps/**/*.yaml", recursive=True):
        if os.path.abspath(f) == os.path.abspath(hr):
            continue
        try:
            docs = list(yaml.safe_load_all(open(f)))
        except Exception:
            continue
        for d in docs:
            if isinstance(d, dict) and d.get("kind") == "HelmRelease":
                sr = (((d.get("spec") or {}).get("chart") or {}).get("spec") or {}).get("sourceRef") or {}
                if sr.get("kind") == "HelmRepository" and sr.get("name") == repo:
                    others.append(f)
    assert not others, "REFUSING to delete HelmRepository/%s: still used by %s" % (repo, others)
    mk = "kubernetes/flux/meta/repositories/helm/kustomization.yaml"
    k = open(mk).read()
    mk_new = re.sub(r"(?m)^  - (?:\./)?" + re.escape(os.path.basename(drop)) + r"\n", "", k)
    assert mk_new != k, "entry not found in " + mk
# nothing has been written yet: every assert above fires before the first write
open(os.path.join(appdir, "ocirepository.yaml"), "w").write(ocirepo_text)
open(hr, "w").write(new)
if ks_new: open(ks, "w").write(ks_new)
if drop:
    os.remove(drop); open(mk, "w").write(mk_new)
EOT
```

`srcrefs.py` — how many HelmReleases in the WORKING TREE still use a HelmRepository (the deletion gate, Step 5). Measured baseline: `intel` 3, `node-feature-discovery` 1, `gabe565` 1, `falcosecurity` 1; after the migrations 0.

**`$T/srcrefs.py`**

```bash
cat > "$T/srcrefs.py" <<'EOT'
import sys, glob, yaml
# usage: python3 srcrefs.py <HelmRepository name>  -> prints how many HelmReleases in the WORKING TREE still use it as chart.spec.sourceRef
repo = sys.argv[1]
n, files = 0, []
for f in glob.glob("kubernetes/apps/**/*.yaml", recursive=True):
    try:
        docs = list(yaml.safe_load_all(open(f)))
    except Exception:
        continue
    for d in docs:
        if isinstance(d, dict) and d.get("kind") == "HelmRelease":
            s = (((d.get("spec") or {}).get("chart") or {}).get("spec") or {}).get("sourceRef") or {}
            if s.get("kind") == "HelmRepository" and s.get("name") == repo:
                n += 1; files.append(f)
print(n, *files)
EOT
```

`nodesnap.sh` — NFD/Intel gate: 12 rows (3 nodes x 2 labels + 2 capacities). Exits 1 unless exactly 12 rows. Known-bad: a tampered baseline (`i915=5` -> `i915=0`) makes `diff` non-empty.

**`$T/nodesnap.sh`**

```bash
cat > "$T/nodesnap.sh" <<'EOT'
kubectl get node -o json | python3 -c "
import sys, json
rows = []
for n in json.load(sys.stdin)['items']:
    nm = n['metadata']['name']
    for k, v in n['metadata']['labels'].items():
        if k in ('intel.feature.node.kubernetes.io/gpu', 'intel.feature.node.kubernetes.io/npu'):
            rows.append(f'{nm} label {k}={v}')
    for k, v in n['status']['capacity'].items():
        if k in ('gpu.intel.com/i915', 'npu.intel.com/accel'):
            rows.append(f'{nm} capacity {k}={v}')
print('\n'.join(sorted(rows)))
if len(rows) != 12:
    print('SNAPSHOT-FAIL: expected 12 rows (3 nodes x 2 labels + 2 capacities), got', len(rows), file=sys.stderr); sys.exit(1)
"
EOT
```

`falco_sink.py` + `falco_gate.sh` — the falco sink gate, rewritten 2026-12-23. Why, the measured rates and the seven tested cases (two pass, five fail or refuse) are in §1.000. Install both. `falco_gate.sh` is the one to call.

**`$T/falco_sink.py`**

```bash
cat > "$T/falco_sink.py" <<'EOT'
import sys, json, re, datetime as D
# usage: kubectl exec ... tail -n 60000 alerts.json | python3 falco_sink.py <cutoffs.json> <min alerts per node>
# cutoffs.json = {"<node>": "<UTC ISO>", ...}; an alert counts only if FALCO'S OWN evt.time (kernel clock, inside
# full_log) is at or after that node's cutoff. Wazuh's receive timestamp is not used, so a late old event cannot pass.
cut = {n: D.datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp() for n, t in json.load(open(sys.argv[1])).items()}
need = int(sys.argv[2])
assert need >= 1 and len(cut) == 3, "SINK-READ-BROKEN: expected cutoffs for 3 nodes, got %d" % len(cut)
seen = dict.fromkeys(cut, 0); newest = {}; first = None; scanned = 0
for line in sys.stdin:
    try:
        d = json.loads(line)
        ts = D.datetime.strptime(d["timestamp"][:19] + "+0000", "%Y-%m-%dT%H:%M:%S%z").timestamp()
    except (ValueError, KeyError):
        continue
    first = first or ts
    if not str(d.get("location", "")).endswith("/falco.log"):
        continue
    m = re.search(r'"evt\.time":\s*([0-9.eE+]+)', d.get("full_log", ""))
    node = d.get("agent", {}).get("name")
    if not m or node not in cut:
        continue
    scanned += 1
    ev = float(m.group(1)) / 1e9
    newest[node] = max(newest.get(node, 0), ev)
    if ev >= cut[node]:
        seen[node] += 1
iso = lambda t: D.datetime.fromtimestamp(t, D.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
print("falco alerts at/after cutoff:", json.dumps(seen, sort_keys=True), "| newest:", {n: iso(t) for n, t in sorted(newest.items())}, "| scanned", scanned)
if first is None or first > min(cut.values()):
    print("SINK-READ-BROKEN: the file read does not reach back to the cutoff (empty, rotated at 00:00 UTC, or tail too short)"); sys.exit(2)
miss = sorted(n for n, c in seen.items() if c < need)
if miss:
    print("FALCO-SINK-FAIL: fewer than %d alerts from" % need, " ".join(miss)); sys.exit(1)
print("FALCO-SINK-OK")
EOT
```

**`$T/falco_gate.sh`**

```bash
cat > "$T/falco_gate.sh" <<'EOT'
# usage: bash falco_gate.sh pre                    (before the commit)
#        bash falco_gate.sh post <commit time ISO> (after the roll has settled; polls up to 9 min)
#        bash falco_gate.sh since <UTC ISO>        (fallback probe read, min 5 alerts per node)
set -uo pipefail
T=$(cd "$(dirname "$0")" && pwd); C=$(mktemp)
sink() { kubectl exec -n security wazuh-manager-master-0 -- tail -n 60000 /var/ossec/logs/alerts/alerts.json | python3 "$T/falco_sink.py" "$C" "$1"; }
flat() { python3 -c "import json,sys;print(json.dumps({n: sys.argv[1] for n in ('k8s-nuc14-01','k8s-nuc14-02','k8s-nuc14-03')}))" "$1" > "$C"; }
case "${1:-}" in
  pre)   flat "$(python3 -c "import datetime as D;print((D.datetime.now(D.timezone.utc)-D.timedelta(minutes=10)).strftime('%Y-%m-%dT%H:%M:%SZ'))")"; sink 20; exit $? ;;
  since) flat "$2"; sink 5; exit $? ;;
  post)
    kubectl get pods -n security -l app.kubernetes.io/name=falco -o json | python3 -c "
import sys, json, datetime as D
p = lambda s: D.datetime.fromisoformat(s.replace('Z', '+00:00'))
pods = json.load(sys.stdin)['items']; commit = p(sys.argv[1]); out = {}
for x in pods:
    if p(x['metadata']['creationTimestamp']) <= commit: sys.exit('ROLL-NOT-DONE: %s predates the commit' % x['metadata']['name'])
    for c in x['status'].get('containerStatuses', []):
        if c['name'] == 'falco' and c['ready']: out[x['spec']['nodeName']] = c['state']['running']['startedAt']
if len(pods) != 3 or len(out) != 3: sys.exit('ROLL-NOT-DONE: %d pods, %d ready falco containers' % (len(pods), len(out)))
print(json.dumps(out))" "$2" > "$C" || exit 2
    echo "per-node cutoffs (new falco container start): $(cat "$C")"
    for i in $(seq 1 18); do sink 5; RC=$?; [ $RC -ne 1 ] && exit $RC; sleep 30; done
    exit 1 ;;
  *) echo "usage: pre | post <commit time> | since <UTC ISO>"; exit 64 ;;
esac
EOT
```

`denycheck.py` — the §3.2 Step 6 deny-rule gate (added 2026-12-12, round-2 review). Loads `runbooks/auto-update.py` and calls its own `load_policy()` + `policy_rule()` (the matcher the window's Step 0 uses), so a glob such as `*intel-device-plugin*` is evaluated exactly as the auto-updater evaluates it. It compares the deciding rule for the OLD dep (`$CHART`) and the NEW dep (`$OCI_PATH`) at **patch, minor AND major**: `policy_rule` returns `None` for a rule that matches but whose `max:` permits the update type, so a patch-only compare reads a `max: patch` rule as "no rule" on both sides. It refuses an unreadable policy, because `load_policy()` then returns the deny-all fail-safe with no `match` key, which reads `None == None` = SAME. Run from the repo root (a wrong cwd raises on the import, prints no `DENY-MATCH-SAME`, and the gate fails). Measured 2026-12-12: all six Stage 3 pairs print `DENY-MATCH-SAME`. **Known-bad, three:** (1) `intel-device-plugins-operator ghcr.io/intel/helm-charts/idp-operator` prints `DENY-MATCH-CHANGED`, exit 1; (2) `app-template ghcr.io/example/charts/renamed` (rule `*app-template*`, `max: patch`) prints `DENY-MATCH-CHANGED` (a patch-only compare printed `DENY-MATCH-SAME` for this pair); (3) with `au.POLICY_PATH` pointed at a missing file it prints `DENY-POLICY-UNREADABLE`, exit 2 (a version without that guard printed `DENY-MATCH-SAME` for the known-bad pair (1)).

**`$T/denycheck.py`**

```bash
cat > "$T/denycheck.py" <<'EOT'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("au", "runbooks/auto-update.py")
au = importlib.util.module_from_spec(spec); sys.modules["au"] = au; spec.loader.exec_module(au)
pol = au.load_policy()
if pol.get("_deny_all") or not pol.get("deny"):
    print("DENY-POLICY-UNREADABLE"); sys.exit(2)
old, new = sys.argv[1].lower(), sys.argv[2].lower()
def verdict(dep):
    return tuple((au.policy_rule(pol, dep, t) or {}).get("match") for t in ("patch", "minor", "major"))
ro, rn = verdict(old), verdict(new)
print("DENY old=%s -> %s | new=%s -> %s" % (old, ro, new, rn))
if ro != rn:
    print("DENY-MATCH-CHANGED"); sys.exit(1)
print("DENY-MATCH-SAME")
EOT
```

`collect.sh` is defined inline in §3.2 Step 1 (it must be re-created per component because it reads `$NS`, `$REL`, `$WL`).
