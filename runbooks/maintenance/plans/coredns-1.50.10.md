---
plan_id: coredns-1.50.10
component: coredns
pr: 739                               # Renovate #739 = HelmRelease 1.50.8 -> 1.50.10 (the LIVE change). #740 bumps the SAME
                                      # chart in kubernetes/bootstrap/apps/helmfile.yaml (bootstrap-only, no live object reads
                                      # it). Both OPEN, held by the `*coredns*` deny rule. Section 3 makes ONE commit whose HR +
                                      # helmfile post-images have the same git blob ids as the PR post-images
                                      # (798667014d80... / 2fabd767b81d..., measured 2026-12-16 from
                                      # `gh api .../pulls/{739,740}/files`, `git rev-parse` of both Renovate branches AND a dry
                                      # run on scratch copies of HEAD), so Renovate closes both.
kind: chart
current: "chart 1.50.8 (appVersion 1.14.7), no image pin"
target: "1.50.10"                     # chart 1.50.10, appVersion 1.14.7 (UNCHANGED) - the image does NOT move. 1.50.10 is the
                                      # head of the ONLY channel the chart publishes, confirmed 2026-12-16 from three primary
                                      # sources: OCI ghcr.io/coredns/charts/coredns (1.50.11 / 1.51.0 "not found"),
                                      # https://coredns.github.io/helm/index.yaml (newest entry 1.50.10, created 2026-12-15) and
                                      # GitHub release coredns/helm `coredns-1.50.10` marked Latest.
update_type: patch                    # chart patch x2 (1.50.9, 1.50.10); image coredns/coredns:1.14.7 unchanged
risk: low                             # MEASURED 2026-12-16: `helm template` 1.50.8 vs 1.50.10 with our exact values differs in
                                      # 6x helm.sh/chart labels + the pod checksum/config annotation ONLY (14 changed lines).
                                      # Both upstream template fixes (1.50.9 prometheus port default, 1.50.10 extraSecrets mode)
                                      # are on code paths our values never take (we set prometheus 0.0.0.0:9153 and no
                                      # extraSecrets). Corefile, image, Service, ports, probes identical. Effect = one rolling
                                      # restart driven by the checksum annotation. The hold is the impact class (cluster DNS;
                                      # a DNS failure disables its own git revert), carried by the SD-11 floor + autonomy_override.
est_duration_min: 35                  # section 2 (incl. 2.0 control-plane gate) 12 + section 3 5 + Flux pickup/roll ~3 + section 4 10 (incl. 5 min rate window) + slack 5
needs_reboot: false
exclusive: false
touches:
  namespaces: [kube-system]
  resources:
    - helmrelease/kube-system/coredns                   # chart 1.50.8 -> 1.50.10 (helm revision 15 -> 16)
    - deployment/kube-system/coredns                    # 2 replicas, RollingUpdate maxUnavailable 1 / maxSurge 25%; no PDB,
                                                        # no priorityClassName, revisionHistoryLimit 10 (re-read live 2026-12-16).
                                                        # Pod template change: checksum/config annotation only -> both pods roll
    - configmap/kube-system/coredns                     # label only; Corefile must be byte-identical
    - service/kube-system/kube-dns                      # label only (clusterIP LOOKED UP in 2.1, never typed)
    - serviceaccount/kube-system/coredns                # label only
    - clusterrole/coredns                               # label only
    - clusterrolebinding/coredns                        # label only
    - kubernetes/apps/kube-system/coredns/app/helmrelease.yaml
    - kubernetes/bootstrap/apps/helmfile.yaml           # bootstrap-only pin (Renovate #740); no live object reads it
    - docs/infrastructure.md                            # CoreDNS bootstrap row (line 111) STALE at 1.50.2 -> 1.50.10
    - docs/applications.md                              # coredns row (line 196) STALE "Chart 1.50.2" -> "Chart 1.50.10"
                                                        # helm-values.yaml is NOT edited -> no new coredns-helm-values-<hash>
  shared:
    - dns                             # SD-11 floor token: cluster DNS for every pod in the cluster
    - coredns                         # SD-11 floor token; the domain block forwards to k8s-gateway 192.168.55.101,
                                      # `.` forwards to Talos hostDNS 169.254.116.108
    - flux                            # source-controller resolves github.com THROUGH CoreDNS = this plan's revert path
    - monitoring                      # section 4 reads Prometheus + execs into blackbox (read-only; the instrument is shared)
depends_on: []
conflicts_with:
  # Narrowed rule (2026-12-14): only plans that change the same object, roll nodes / restart etcd / swap CNI-gateway under
  # this one, or make section 4 unjudgeable. Plan set re-read 2026-12-16 (`maintenance-plan.py --open` + frontmatter scan).
  - talos-linux-1.14.6                # why: rolling reboot of all 3 control-plane nodes reschedules both CoreDNS pods mid-roll
  - etcd-timeouts-5000-500            # why: control-plane/etcd restarts; section 2.0 requires 2 h without a leader change
  - kube-prometheus-stack-94.7.1      # why: restarts Prometheus; section 4's 5-min increase()/min_over_time gates read empty or reset just after it
  - envoy-gateway-1.10.1              # why: swaps the gateway data plane the 4 http probe_success gates of section 4 go through
  - helm-drift-detection              # (a) its P1 gives helmrelease/kube-system/coredns a new generation; (c) its §3.0.0 step 6/8 no-Helm-upgrade gate (plan-reviewer 2026-12-18)
capability_change: false              # same image coredns/coredns:1.14.7, byte-identical Corefile, same Service spec, same probes.
                                      # The two template fixes do not render with our values; nothing CoreDNS can do or serve changes
rollback_class: git-revert
autonomy_override: human-gated        # `dns`/`coredns`/`flux` are in the SD-11 floor anyway; section 5.3 break-glass needs a human
security_ref: null                    # not security-driven. Image unchanged, so it does NOT answer F-7eb4c1dc.
finding_refs: [F-3893caaf, F-f70523c7]  # `policy-cli.py finding list --grep coredns` 2026-12-16: the doc finding "Bootstrap chart
                                      # `coredns` version `1.50.8` not in docs/infrastructure.md" is answered by this plan's doc-row
                                      # edit. F-3893caaf is the OPEN version row "chart 1.50.8 → 1.50.10"
                                      # (status new, verified 2026-12-18 plan-reviewer) — close it with F-f70523c7 in section 6. F-7eb4c1dc (image security) is NOT answered.
premises:
  # All read-only single commands. Values measured live 2026-12-16.
  - id: coredns-live-image-and-replicas
    why: >-
      Section 4 asserts the image does NOT change (chart 1.50.10 appVersion = 1.14.7 = live). If the live image or replica
      count differs, the imageID and 8-line dnsmatrix gates are wrong. Prints a different string and fails.
    run: kubectl get deploy coredns -n kube-system -o jsonpath='{.spec.template.spec.containers[0].image} {.spec.replicas} {.status.readyReplicas}'
    expect_exact: "coredns/coredns:1.14.7 2 2"
  - id: coredns-hr-chart
    why: >-
      HelmRelease must be Ready on 1.50.8. A failed/in-flight release, or #739 merged behind the plan's back (1.50.10 already
      live = ALREADY APPLIED, retire the plan), makes section 3's anchor and the section 5 rollback target wrong.
    run: kubectl get helmrelease coredns -n kube-system -o jsonpath='{.spec.chart.spec.version} {.status.lastAttemptedRevision} {.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "1.50.8 1.50.8 True"
  - id: coredns-deployed-chart-label
    why: >-
      The Deployment's helm.sh/chart label is the primary "new release applied" gate of section 4; it must read
      coredns-1.50.8 now or the gate cannot tell old from new.
    run: kubectl get deploy coredns -n kube-system -o jsonpath='{.metadata.labels.helm\.sh/chart}'
    expect_exact: "coredns-1.50.8"
  - id: kube-dns-service-spec
    why: >-
      Section 4 asserts the Service spec is unchanged; this records the shape it compares against. The clusterIP is NOT
      hardcoded here: 2.2 reads it into svc.pre and section 4 diffs against that file.
    run: kubectl get svc kube-dns -n kube-system -o jsonpath='{.spec.clusterIP} {.spec.ipFamilyPolicy} {.spec.ipFamilies[*]}'
    expect_matches: '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+ SingleStack IPv4$'
  - id: repo-hr-anchor
    why: >-
      Section 3's edit anchors on exactly one `version: 1.50.8` line in the committed HelmRelease. Prints 0 if main moved.
    run: "git show HEAD:kubernetes/apps/kube-system/coredns/app/helmrelease.yaml | grep -c 'version: 1.50.8'"
    expect_exact: "1"
  - id: repo-bootstrap-anchor
    why: >-
      Section 3's edit also anchors on the coredns `version: 1.50.8` line in the bootstrap helmfile (the only release at that
      version, measured 2026-12-16). Prints 0 if #740 was merged or main moved.
    run: "git show HEAD:kubernetes/bootstrap/apps/helmfile.yaml | grep -c 'version: 1.50.8'"
    expect_exact: "1"
  - id: renovate-739-post-image
    why: >-
      DRIFT GUARD. The previous coredns plan drifted three times while Renovate moved its PRs. This reads the git blob id of
      the HelmRelease on Renovate's own branch (the PR #739 post-image). It equals 798667014d80... only while the PR still
      bumps to exactly 1.50.10; a retarget (1.50.11) changes the blob and prints another id. Needs `git fetch` of the
      renovate refs first (section 2 does it); a stale ref reads the old blob, which is why section 2 also reads PR titles.
    run: git rev-parse origin/renovate/coredns-1.50.x:kubernetes/apps/kube-system/coredns/app/helmrelease.yaml
    expect_exact: "798667014d807bfd61152eb7183937ed1457cc7e"
  - id: renovate-740-post-image
    why: >-
      Same drift guard for the bootstrap-helmfile PR #740 whose post-image blob (2fabd767b81d...) section 3 must reproduce.
      A different id means #740 moved or the helmfile on main changed: re-plan.
    run: git rev-parse origin/renovate/ghcr.io-coredns-charts-coredns-1.50.x:kubernetes/bootstrap/apps/helmfile.yaml
    expect_exact: "2fabd767b81d53fb0bfcaebee61149670a516254"
  - id: dns-probes-exist
    why: >-
      Section 4 reads probe_success{probe_class="http"} from these four Probe CRs; if one is renamed/removed the gate reads
      fewer series than it expects.
    run: kubectl get probe http-andreamosteller-legacy http-ingress-internal http-ingress-external http-vaultwarden -n monitoring -o name
    expect_matches: "(?s)http-andreamosteller-legacy.*http-ingress-internal.*http-ingress-external.*http-vaultwarden"
  - id: blackbox-exec-target
    why: >-
      Sections 2.1/4 dnsmatrix exec nslookup inside this Deployment; if it is absent or not 1/1 the harness cannot run and
      every DNS gate reads empty.
    run: kubectl get deploy prometheus-blackbox-exporter -n monitoring -o jsonpath='{.status.readyReplicas}/{.spec.replicas}'
    expect_exact: "1/1"
  - id: descheduler-schedule-utc
    why: >-
      Section 6's timing rule assumes the descheduler fires at 04:00 with NO timeZone (= UTC). A changed schedule or an
      added timeZone moves the no-run band; prints something else and fails.
    run: kubectl get cronjob descheduler -n kube-system -o jsonpath='{.spec.schedule} tz={.spec.timeZone}'
    expect_exact: "0 4 * * * tz="
review: ready-for-go@2026-12-18   # plan-reviewer 2026-12-18 (sweep d14e846f): needs-fix on 2 FRONTMATTER-only blockers (missing F-3893caaf ref, missing helm-drift-detection conflict), both applied by the sweep orchestrator; premises 11/11, technical content verified; reviewer: no new technical review needed. Nonblocking: make §2 baseline guards blocking (|| exit 1), kps conflict is ordering-only, etcd gate likely STOPs while leader churn >0/2h.
status: vetted
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/k8s-gateway-dns.md
  - docs/sops/monitoring.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-16"
---

# coredns chart 1.50.8 -> 1.50.10 (image unchanged at 1.14.7; rendered diff = labels + config checksum only)

## 1. Summary & why held

**What changes:** the CoreDNS HelmRelease moves from chart 1.50.8 to 1.50.10. The bootstrap helmfile's coredns pin and the
CoreDNS rows in `docs/infrastructure.md` / `docs/applications.md` move the same way, in one commit equal to Renovate #739 +
#740 plus the two doc rows. Renovate closes both PRs once main carries identical blobs. CoreDNS keeps running
**coredns/coredns:1.14.7** with the same digest. `helm-values.yaml` is not touched.

**Why held:** the `*coredns*` deny rule in `runbooks/auto-update-policy.yaml` holds every coredns bump in the PLAN lane
on purpose. A DNS failure disables its own GitOps revert, because source-controller resolves github.com through CoreDNS.
The brief asked what image 1.50.10 brings, since chart 1.49.0 dropped the `image.tag` pin and the chart now owns the tag.
**Answer: none new.** appVersion stays 1.14.7, and the rendered image is `coredns/coredns:1.14.7`. **This hold is a
false positive for this particular bump.** It is the most benign kind of coredns chart patch: our values render no
functional change at all. The plan is still written, because the impact class (cluster DNS) is what the rule exists for.

**Upstream evidence (primary sources, read 2026-12-16):**
- `helm pull oci://ghcr.io/coredns/charts/coredns` (Flux's `HelmRepository/coredns` is `oci://ghcr.io/coredns/charts`,
  type oci, live):
  - 1.50.8 `sha256:4ca4f8d7...`
  - 1.50.9 `sha256:ccad35b4...`
  - 1.50.10 `sha256:be0da9d8...`

  All three are `appVersion: 1.14.7`. 1.50.11 and 1.51.0 return "not found". The HTTP index head is 1.50.10 (created
  2026-12-15T07:59Z), and GitHub release `coredns-1.50.10` is Latest.
- Chart changelog annotations (`artifacthub.io/changes`) and GitHub release notes, verbatim:
  - **1.50.9** (coredns/helm#306) `fixed`: "A prometheus plugin without parameters now renders containerPort 9153, the
    plugin's default, instead of an invalid port 0 named tcp-<nil>". The change is in `templates/_helpers.tpl`:
    `toString .parameters` becomes `toString (default "localhost:9153" .parameters)`. **Not our path:** our `.` server
    block sets `prometheus` with `parameters: 0.0.0.0:9153`, so the port was and stays 9153.
  - **1.50.10** (coredns/helm#301) `fixed`: "extraSecrets are mounted with mode 0444 by default instead of 400
    (decimal, so 0620), which the non-root CoreDNS user could not read". The change is in `templates/deployment.yaml`:
    `defaultMode: {{ default 400 .defaultMode }}` becomes `{{ .defaultMode | default 0444 }}`. **Not our path:** we set
    no `extraSecrets`, and the 1.50.10 render contains 0 `extraSecret` volumes.
- `diff -ru` of the pulled 1.50.8 and 1.50.10 charts touches only four files: Chart.yaml, `templates/_helpers.tpl`,
  `templates/deployment.yaml` (the extraSecrets line), `tests/deployment_test.yaml`, and `values.yaml` (comments only).
- **Rendered diff with OUR values.** Method: `helm template` 1.50.8 vs 1.50.10, `${SECRET_DOMAIN}` replaced with
  `example.test`, helm v4.3.2, 2026-12-16. Result: 14 changed `<`/`>` lines, which is 7 changes:
  - 6x `helm.sh/chart: "coredns-1.50.8"` -> `"coredns-1.50.10"`
  - the pod `checksum/config` (`c934e5c4...` -> `17e1851d...` with the substituted domain). The hashed ConfigMap carries
    the chart label; the Corefile is identical.

  A whitelist that excludes those two shapes leaves 0 lines. The rendered image is `coredns/coredns:1.14.7`, the
  container ports are unchanged, and the probes are unchanged.

**Live state (read 2026-12-16):**
- HR `1.50.8 1.50.8 True`. `helm history` revision 15 is `deployed` on coredns-1.50.8 (2026-12-01), 14 = 1.50.2.
- 2/2 pods: `coredns-57cb98b955-4hzcv` (k8s-nuc14-03) and `-l4rnt` (k8s-nuc14-02), restarts 0, age 14 d. All 3 nodes are
  Ready. There is no PDB in kube-system.
- Deployment: `RollingUpdate` maxUnavailable 1 / maxSurge 25%, `revisionHistoryLimit` 10.
- Probe `initialDelaySeconds` are omitted, which means 0 (the 1.50.5 change, live since 12-01).
  `terminationMessagePolicy: FallbackToLogsOnError`.
- Ready gaps of the current pods: 1 s and 6 s.
- imageID `docker.io/coredns/coredns@sha256:7efd3c63...aa286` (unchanged since 11-13).
- Corefile sha256 `cf7ccdad...4063d` (unchanged since 11-03).
- kube-dns `10.96.0.10`, SingleStack IPv4, ports `53 53`.
- Prometheus:
  - `coredns_build_info`: 2 series, `version="1.14.7"`.
  - Response rates: NOERROR ~20.1/s, NXDOMAIN ~16.2/s. The SERVFAIL series is absent.
  - Per-pod NXDOMAIN `increase[10m]`: 2 series (~4832 / ~4864).
  - Proxy: `to=169.254.116.108:53` and `to=192.168.55.101:53` both NOERROR > 0.
  - All 4 http probes = 1.
- etcd: `max(increase(etcd_server_leader_changes_seen_total[2h]))` = 0 now, but `[24h]` = 9. Churn is still episodic
  (the reason talos-linux-1.14.6 and etcd-timeouts-5000-500 are blocked), so section 2.0 stays a hard gate.
- The kubeconfig server is an IP literal (`https://192.168.55.10:6443`), so `helm` and `kubectl` from the Mac work with
  cluster DNS down.

**Roll behaviour:** the only pod-template change is the `checksum/config` annotation, so both pods roll once.
- maxSurge rounds up to 1. Required anti-affinity over the 3 control-plane nodes puts the surge pod on the free node
  (k8s-nuc14-01 today).
- The old pods then terminate one at a time, with `lameduck 5s` draining in-flight queries.
- With readiness delay 0 each new pod is Ready within seconds, and the roll takes ~20-30 s. Expected visible effect:
  none, or a few retried lookups.

**Repo corrections (flagged, not done by the planner):**
- `docs/infrastructure.md:111` and `docs/applications.md:196` still say **1.50.2**. 1.50.8 landed via a Renovate merge
  (2026-12-01) that did not carry the doc rows, which is why F-f70523c7 is open. Section 3 fixes both rows.
- Twenty plan files still list the executed `coredns-1.50.5` in `conflicts_with`, for example
  `external-dns-1.24.0`, `nocodb-2026.10.1` and the superseded nextcloud-mcp/flux-fleet plans. Those entries are stale.
  This planner did not edit them.
- `coredns-1.48.1.md` (superseded) can be retired in the commit that records this plan's execution.

**Out of scope:** the image-level security finding `F-7eb4c1dc` on `coredns/coredns:1.14.7` stays open. No chart release
ships a newer CoreDNS. Moving the image needs a deliberate `image.tag` pin, which is a minor bump with its own plan and an
operator call.

## 2. Pre-checks (all read-only; abort on any failure)

```bash
cd /Users/mu/code/cberg-home-nextgen
git fetch -q origin 'refs/heads/renovate/*:refs/remotes/origin/renovate/*'     # refresh the refs premises renovate-7xx-post-image read
.venv/bin/python3 runbooks/plan-premises.py coredns-1.50.10 --require-premises  # all PASS, no REFUSED line
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'                    # header only
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'                    # header only
git status --short -- kubernetes/apps/kube-system/coredns kubernetes/bootstrap/apps/helmfile.yaml docs/infrastructure.md docs/applications.md   # empty
flux get sources git -n flux-system flux-system ; git rev-parse --short origin/main   # same revision (Step 0 settled)
gh pr view 739 --json state,title -q '.state+" "+.title' ; gh pr view 740 --json state,title -q '.state+" "+.title'
#   OPEN, and BOTH titles must end "1.50.8 → 1.50.10 )". MERGED = already applied (retire the plan, do not run);
#   ANY other target -> STOP and RE-PLAN (re-run the section 1 chart diff -ru + helm template diff), do not just change the number
helm history coredns -n kube-system --max 3                                 # DEPLOYED revision = 15 (coredns-1.50.8); note it for 5.3
helm show chart oci://ghcr.io/coredns/charts/coredns --version 1.50.10 | grep -E '^(version|appVersion)'   # 1.50.10 / 1.14.7
helm show chart oci://ghcr.io/coredns/charts/coredns --version 1.50.11 2>&1 | head -1   # expect "...not found" (a newer patch = DRIFTED: re-plan)
helm show chart oci://ghcr.io/coredns/charts/coredns --version 1.51.0 2>&1 | head -1    # expect "...not found"
kubectl get nodes                                                           # 3 Ready (section 6 surge note)
date -u +%H:%M                                                              # NOT within 03:50-04:10 UTC (descheduler `0 4 * * *`, no timeZone = UTC)
mkdir -p /private/tmp/coredns-1.50.10
```

**2.0 Clean control plane (required before section 3; read-only).** etcd leader churn is still episodic (9 changes in
the 24 h to 2026-12-16). A roll during leader churn makes every later gate ambiguous, because CoreDNS's `kubernetes`
plugin and Flux both depend on the apiserver. This block needs the helpers of 2.1 and the port-forward of 2.3, so run it
AFTER 2.3 (the numbering is by topic, not order). Abort the plan, do not "wait and see", if it fails:
```bash
. /private/tmp/coredns-1.50.10/fns.sh
q 'max(increase(etcd_server_leader_changes_seen_total[2h]))'     # must print exactly 1 series with value 0
q 'min(etcd_server_has_leader)'                                  # 1
flux get hr -A | awk 'NR==1 || $5 != "True"'                    # header only
flux get ks -A | awk 'NR==1 || $5 != "True"'                    # header only
kubectl get hr -A -o jsonpath='{range .items[*]}{.metadata.namespace}/{.metadata.name} {.status.conditions[?(@.type=="Ready")].message}{"\n"}{end}' | grep -i -e retries -e 'not ready' -e 'in progress'   # EMPTY: nothing is retrying
```
How this gate can fail: on 2026-11-15 the first query printed 4 and the previous coredns plan STOPPED. 0 series means
the metric is not scraped and the gate is blind, so STOP in that case too. Exactly one series is required.

**2.1 DNS baseline and helpers (record; section 4 compares against it).**
- Lookups run from inside the blackbox pod, because pod IPs are not routable from the Mac.
- busybox `nslookup` exits 1 on NXDOMAIN, so the fourth name is the negative control.
- Expected in-cluster answers are LOOKED UP from live Services, never typed.
- The functions are the ones the 1.50.5 plan ran against the live cluster under zsh (2026-11-13 and 2026-12-01). The
  `readygap` pass threshold is unchanged.
```bash
cat > /private/tmp/coredns-1.50.10/fns.sh <<'FNS'
D=$(kubectl -n flux-system get secret cluster-secrets -o jsonpath='{.data.SECRET_DOMAIN}' | base64 -d)
KSVC=$(kubectl -n default get svc kubernetes -o jsonpath='{.spec.clusterIP}')        # what kubernetes.default must resolve to
KDNS=$(kubectl -n kube-system get svc kube-dns -o jsonpath='{.spec.clusterIP}')      # the address every pod's resolv.conf points at
test -n "$D" -a -n "$KSVC" -a -n "$KDNS" || { echo "GUARD: lookup returned empty (D/KSVC/KDNS)"; false; }
dnsmatrix() {
  for ip in $(kubectl -n kube-system get pods -l k8s-app=kube-dns -o jsonpath='{.items[*].status.podIP}'); do
    for n in kubernetes.default.svc.cluster.local "sweep.$D" github.com does-not-exist-zz9.svc.cluster.local; do
      out=$(kubectl -n monitoring exec deploy/prometheus-blackbox-exporter -- nslookup -type=A "$n" "$ip" 2>&1); rc=$?
      a=$(printf '%s\n' "$out" | awk '/^Name:/{f=1} f&&/^Address/{print $2}' | head -1)
      echo "$ip rc=$rc ans=${a:-NONE} name=${n%%.$D}"
    done
  done
}
readygap() {
  kubectl -n kube-system get pods -l k8s-app=kube-dns -o jsonpath='{range .items[*]}{.metadata.name} {.status.containerStatuses[0].state.running.startedAt} {.status.conditions[?(@.type=="Ready")].lastTransitionTime} {.status.containerStatuses[0].restartCount}{"\n"}{end}' \
  | python3 -I -c "
import sys, datetime as d
p=lambda s: d.datetime.strptime(s,'%Y-%m-%dT%H:%M:%SZ')
rows=[l.split() for l in sys.stdin if l.strip()]
if len(rows)!=2: sys.exit('READYGAP_FAIL expected 2 pods, got %d' % len(rows))
bad=0
for n,st,rd,rs in rows:
    g=(p(rd)-p(st)).total_seconds()
    v='FAST' if 0<=g<=20 and rs=='0' else 'SLOW_OR_RESTARTED'
    bad+= v!='FAST'
    print(n,'gap_s=%d'%g,'restarts='+rs,v)
print('READYGAP_PASS' if not bad else 'READYGAP_FAIL')
"
}
q(){ curl -s --get http://localhost:19090/api/v1/query --data-urlencode "query=$1" \
  | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(len(r)); [print(' ',{k:v for k,v in x['metric'].items() if k in ('pod','version','rcode','to','instance','alertname')},x['value'][1]) for x in r]"; }
FNS
. /private/tmp/coredns-1.50.10/fns.sh && echo "FNS_OK ksvc=$KSVC kdns=$KDNS"
dnsmatrix | tee /private/tmp/coredns-1.50.10/dnsmatrix.pre
kubectl -n monitoring exec deploy/prometheus-blackbox-exporter -- nslookup -type=A kubernetes.default.svc.cluster.local "$KDNS" | awk '/^Name:/{f=1} f&&/^Address/{print "via-kube-dns-vip", $2}' | head -1 | tee /private/tmp/coredns-1.50.10/vip.pre
readygap | tee /private/tmp/coredns-1.50.10/readygap.pre
```
- `FNS_OK` must print two non-empty addresses, and `vip.pre` must name `$KSVC`.
- `dnsmatrix` must print 8 lines (2 pod IPs x 4 names):
  - cluster name: `rc=0 ans=$KSVC`
  - `sweep`: `rc=0 ans=192.168.55.103`
  - `github.com`: `rc=0` with a public IP
  - `does-not-exist-zz9...`: `rc=1 ans=NONE`

  **Negative control:** if the last name ever reads `rc=0`, the harness cannot detect a failure. STOP.
- `readygap` should print `READYGAP_PASS` now (measured 2026-12-16: gaps 1 s / 6 s, restarts 0). If it prints
  `READYGAP_FAIL` on the CURRENT pods, something already restarts CoreDNS: STOP and investigate before adding a roll.
  The gate's ability to fail is on record: the 1.50.2 pods printed `READYGAP_FAIL` (`gap_s=31`/`30`, one `restarts=1`)
  on 2026-11-13.
- Do not hold the IP list in a zsh scalar. `for ip in $(...)` word-splits correctly.

**2.2 Corefile, image-digest, Service, ports, checksum and pod baseline:**
```bash
B=/private/tmp/coredns-1.50.10
kubectl -n kube-system get cm coredns -o jsonpath='{.data.Corefile}' > $B/corefile.txt
test -s $B/corefile.txt || { echo 'ABORT: empty Corefile read'; false; }
shasum -a 256 < $B/corefile.txt | tee $B/corefile.pre
# 2026-12-16: cf7ccdad3e5799e63d642753797489197dbf50db294083622bb9578fde54063d
kubectl -n kube-system get pods -l k8s-app=kube-dns -o jsonpath='{range .items[*]}{.status.containerStatuses[0].imageID}{"\n"}{end}' | sort -u | tee $B/imageid.pre
# 1 line: docker.io/coredns/coredns@sha256:7efd3c635b03efd68c4e8398fc45f0d993d0e9ab016f72c1cefb0fd6d01aa286
kubectl -n kube-system get svc kube-dns -o jsonpath='{.spec.clusterIP} {.spec.ipFamilyPolicy} {.spec.ipFamilies[*]} {.spec.ports[*].port}' | tee $B/svc.pre
# 10.96.0.10 SingleStack IPv4 53 53
kubectl -n kube-system get deploy coredns -o jsonpath='{.spec.template.spec.containers[0].ports[*].containerPort}' | tee $B/ports.pre
# 53 53 9153
kubectl -n kube-system get deploy coredns -o jsonpath='{.spec.template.spec.containers[0].livenessProbe} {.spec.template.spec.containers[0].readinessProbe}' | tee $B/probes.pre
kubectl -n kube-system get deploy coredns -o jsonpath='{.spec.template.metadata.annotations.checksum/config}' | tee $B/checksum.pre
test -s $B/checksum.pre || echo 'ABORT: empty checksum/config read'
kubectl -n kube-system get pods -l k8s-app=kube-dns -o name | sort | tee $B/pods.pre
test "$(wc -l < $B/pods.pre | tr -d ' ')" = 2 || echo 'ABORT: expected 2 pods in pods.pre'
```

**2.3 Prometheus baseline.** The port-forward stays up for section 4.
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; echo $PF > /private/tmp/coredns-1.50.10/pf.pid; sleep 3
. /private/tmp/coredns-1.50.10/fns.sh
q 'coredns_build_info'                                                  # 2 series, version="1.14.7"
q 'sum by (rcode)(rate(coredns_dns_responses_total[10m]))'              # NOERROR > 0 and NXDOMAIN > 0; SERVFAIL absent (2026-12-16)
q 'sum by (to,rcode)(rate(coredns_proxy_request_duration_seconds_count[10m]))'   # to=192.168.55.101:53 and to=169.254.116.108:53 both NOERROR > 0
q 'min_over_time(probe_success{probe_class="http"}[5m])'               # 4 series, all 1
q 'ALERTS{alertstate="firing",alertname=~"InternalDns.*|IngressProbe.*|Blackbox.*"}'   # 0
# DEMONSTRATION that the section 4 SERVFAIL gate can see a failure: the IDENTICAL query shape with an rcode that really
# occurs here. If it cannot return pod-labelled series for NXDOMAIN it cannot for SERVFAIL, and "0 series" is blind.
q 'sum by (pod,rcode)(increase(coredns_dns_responses_total{rcode="NXDOMAIN"}[10m]))'   # MUST be 2 series, one per CURRENT pod, each > 0
q 'sum by (pod,rcode)(increase(coredns_dns_responses_total{rcode="SERVFAIL"}[10m]))'   # 0 series on 2026-12-16
```
**SERVFAIL gate demonstration (blocking).** The NXDOMAIN line must print exactly 2 series. Their `pod` labels must equal
the two names in `pods.pre`, and both values must be > 0 (measured 2026-12-16: ~4832 and ~4864 per 10 min). Fewer than
2 series, a missing `pod` label, or a zero value: STOP. In that case the section 4 SERVFAIL query is provably blind,
because an absent series would read as "no failures". If `coredns_build_info` returns 0 series the scrape is broken:
STOP, do not proceed on empty reads.

**2.4 Fallback source of the revert (read before pushing).** The only DNS-independent restore is `helm rollback` from
the Mac plus the retained ReplicaSet. Both checks must pass:
```bash
kubectl config view --minify -o jsonpath='{.clusters[0].cluster.server}'   # https://<ip>:6443 ; a hostname FAILS this pre-check
git ls-remote origin HEAD | head -1                                        # prints a sha (the Mac resolves github.com by itself)
```

## 3. Steps (one commit, four files)

**Precondition: section 2.0 passed** (no etcd leader change in 2 h, Flux not retrying). Do not start section 3 otherwise.

The edit was dry-tested on 2026-12-16 with macOS `python3 -I`, on scratch copies of all four files taken from `HEAD`:
- It checks ALL four anchors before writing ANY file.
- The HelmRelease and helmfile post-image blobs are `798667014d80...` and `2fabd767b81d...`. Those equal GitHub's blob
  ids for #739 / #740 and `git rev-parse` of both Renovate branches.
- A second run aborts with `ABORT: helmrelease anchor not found exactly once`.

The doc-row anchors match any `1.50.N`, because both rows are stale at 1.50.2 today.
```bash
cd /Users/mu/code/cberg-home-nextgen
F=kubernetes/apps/kube-system/coredns/app/helmrelease.yaml
B=kubernetes/bootstrap/apps/helmfile.yaml
DOC=docs/infrastructure.md
APP=docs/applications.md
python3 -I - "$F" "$B" "$DOC" "$APP" <<'EOF'
import re, sys
hr, boot, doc, app = sys.argv[1:5]
s = open(hr).read()
pat = re.compile(r'^      version: 1\.50\.8$', re.M)
if len(pat.findall(s)) != 1: sys.exit("ABORT: helmrelease anchor not found exactly once")
b = open(boot).read()
bpat = re.compile(r'^(    chart: oci://ghcr\.io/coredns/charts/coredns\n    version: )1\.50\.8$', re.M)
if len(bpat.findall(b)) != 1: sys.exit("ABORT: bootstrap helmfile coredns anchor not found exactly once")
t = open(doc).read()
dpat = re.compile(r'^(\| 2 \| CoreDNS \| `oci://ghcr\.io/coredns/charts/coredns` \| )1\.50\.[0-9]+( \|)', re.M)
if len(dpat.findall(t)) != 1: sys.exit("ABORT: docs/infrastructure.md CoreDNS row anchor not found exactly once")
a = open(app).read()
apat = re.compile(r'^(\| coredns \| Cluster-internal DNS resolution\. Chart )1\.50\.[0-9]+( / image )', re.M)
if len(apat.findall(a)) != 1: sys.exit("ABORT: docs/applications.md coredns row anchor not found exactly once")
open(hr, 'w').write(pat.sub('      version: 1.50.10', s))
open(boot, 'w').write(bpat.sub(r'\g<1>1.50.10', b))
open(doc, 'w').write(dpat.sub(r'\g<1>1.50.10\g<2>', t))
open(app, 'w').write(apat.sub(r'\g<1>1.50.10\g<2>', a))
print("OK")
EOF
git diff --stat -- "$F" "$B" "$DOC" "$APP"     # 4 files, 4 insertions, 4 deletions
git diff -- "$F" "$B"
git hash-object "$F" "$B"       # 798667014d807bfd61152eb7183937ed1457cc7e and 2fabd767b81d53fb0bfcaebee61149670a516254 (MUST equal; else STOP)
```
Expected diff (verbatim from the dry run):
```
helmrelease.yaml (line 12):        -      version: 1.50.8   /   +      version: 1.50.10
helmfile.yaml (line 27, coredns):  -    version: 1.50.8     /   +    version: 1.50.10
docs/infrastructure.md (line 111): the CoreDNS row's version cell 1.50.2 -> 1.50.10
docs/applications.md (line 196):   "Chart 1.50.2 / image" -> "Chart 1.50.10 / image"
```
If the script prints `ABORT...`, nothing was written. Stop and investigate; a merged #739/#740 or a doc edit by another
session is the likely cause. If ONLY a doc anchor fails, the two chart hunks are still the change. In that case, copy
the script, remove that doc's anchor check, write and argument from the copy, and drop the file from the commit. Do not
hand-edit the chart files.

Before committing, confirm the render with the NEW chart and our values. STOP and
`git checkout -- "$F" "$B" "$DOC" "$APP"` on any deviation:
```bash
R=/private/tmp/coredns-1.50.10
V=kubernetes/apps/kube-system/coredns/app/helm-values.yaml
sed 's/\${SECRET_DOMAIN}/example.test/' "$V" > $R/vals.yaml
for v in 1.50.8 1.50.10; do helm template coredns oci://ghcr.io/coredns/charts/coredns --version $v -n kube-system -f $R/vals.yaml > $R/render-$v.yaml; done
grep -E '^[[:space:]]*image:' $R/render-1.50.10.yaml                                                     # image: "coredns/coredns:1.14.7"
diff $R/render-1.50.8.yaml $R/render-1.50.10.yaml | grep -E '^[<>]' | grep -vcE 'helm.sh/chart: "coredns-1.50.(8|10)"|checksum/config'   # 0
diff $R/render-1.50.8.yaml $R/render-1.50.10.yaml | grep -cE '^[<>]'                                     # 14
grep -c -i extrasecret $R/render-1.50.10.yaml                                                            # 0
```
Measured 2026-12-16: `coredns/coredns:1.14.7`, `0`, `14`, `0`. The whitelist count MUST print `0`; anything else
means the chart changed something section 1 did not account for. This whitelist can fail: run against a 1.50.2 render
vs the 1.50.10 render (probes, `terminationMessagePolicy` and the unlisted 1.50.2 label all differ) it prints `11`
(measured 2026-12-16). The `14` pins the multiplicity of the allowed changes (6 label pairs + 1 checksum pair).

Commit. This is a shared worktree: use `--only`, then verify the subject and the file list BEFORE pushing. Append the
executing session's own attribution trailer as the last `-m`:
```bash
git commit --only "$F" "$B" "$DOC" "$APP" -m "fix(kube-system): coredns chart 1.50.8 -> 1.50.10 (appVersion 1.14.7 unchanged; render = labels + config checksum); supersedes Renovate #739 #740; docs rows corrected"
git log -1 --format=%s          # must be the subject above, else amend before push
git show --stat HEAD            # exactly the four files
git push
```
Flux picks the change up through the push webhook. Do not reconcile manually, and do NOT merge or close #739/#740 by
hand. Watch the roll with a bounded poll (no `-w`):
```bash
for i in $(seq 1 40); do kubectl -n kube-system get pods -l k8s-app=kube-dns --no-headers; echo ---; sleep 15; done | tail -12
```
Proceed once exactly 2 NEW pods are Running 1/1 on 2 distinct nodes and none is Terminating (<= 10 min). If the HR does
not move within 10 min, check the webhook and `flux get sources git` before anything else.

## 4. Verification (any FAIL -> section 5)

Wait until exactly 2 kube-dns pods are Running and none is Terminating (lameduck 5 s). That also fixes the dnsmatrix
line count. Each block runs in a fresh shell: start with `. /private/tmp/coredns-1.50.10/fns.sh`, and re-open the 2.3
port-forward if `pf.pid` is dead.

- **Release:**
  ```bash
  kubectl get hr -n kube-system coredns -o jsonpath='{.spec.chart.spec.version} {.status.lastAttemptedRevision} {.status.conditions[?(@.type=="Ready")].status}'
  helm history coredns -n kube-system --max 2
  ```
  - Expected HR output: `1.50.10 1.50.10 True`.
  - Expected history: revision 16 `deployed` on `coredns-1.50.10`, APP VERSION 1.14.7.
  - FAIL if a later revision reads `rolled back`, or 15 is `deployed` again: helm's own remediation fired.
- **CONTENTS ASSERTION: the new release is the one running:**
  ```bash
  kubectl get deploy -n kube-system coredns -o jsonpath='{.metadata.labels.helm\.sh/chart}'
  kubectl -n kube-system get deploy coredns -o jsonpath='{.spec.template.metadata.annotations.checksum/config}' | diff -q - /private/tmp/coredns-1.50.10/checksum.pre && echo CHECKSUM_UNCHANGED_FAIL
  kubectl -n kube-system get pods -l k8s-app=kube-dns -o name | sort | comm -12 - /private/tmp/coredns-1.50.10/pods.pre   # EMPTY = both replaced
  kubectl -n kube-system get pods -l k8s-app=kube-dns -o 'custom-columns=N:.metadata.name,NODE:.spec.nodeName,IMG:.spec.containers[0].image,READY:.status.containerStatuses[0].ready,RS:.status.containerStatuses[0].restartCount'
  ```
  - The label must print `coredns-1.50.10`. Premise `coredns-deployed-chart-label` proved it read `coredns-1.50.8`
    before, so the old release prints the old string and FAILs.
  - `CHECKSUM_UNCHANGED_FAIL` must NOT print. It prints when the pod-template annotation equals the baseline, meaning
    no new render was applied (demonstrated 2026-12-16: run against an unchanged Deployment it printed
    `CHECKSUM_UNCHANGED_FAIL`).
  - The `comm` output must be empty. A surviving old pod name means the roll did not happen, and every later gate would
    be measuring the old pods.
  - Expected pod table: 2 pods on 2 distinct nodes, `coredns/coredns:1.14.7`, READY true, RS 0.
- **New pods started cleanly:** run `readygap`. It must print `READYGAP_PASS`: both pods `FAST` (container start to
  Ready within 20 s, restartCount 0). This gate reads kubelet state and does not depend on any scraped metric. A non-zero
  restart count or a gap above 20 s prints `SLOW_OR_RESTARTED` / `READYGAP_FAIL`, as it did on 2026-11-13 for the 1.50.2
  pods. FAIL.
- **CONTENTS ASSERTION: the pod spec did not change beyond the checksum.** Re-run the 2.2 probes and ports jsonpaths and
  `diff` them against `probes.pre` and `ports.pre`; no output means pass.
  - A changed `ports` would mean the 1.50.9 prometheus-port change hit our values (section 1 says it cannot). FAIL.
  - Changed probes mean an unaccounted render change. FAIL.
- **CONTENTS ASSERTION: the running image is byte-identical.** First run `test -s /private/tmp/coredns-1.50.10/imageid.pre`;
  an empty baseline is a FAIL, never a silent pass. Then re-run the 2.2 imageID command and `diff` it against
  `imageid.pre`; no output means pass. A different digest under the same tag is a different image. FAIL.
- **CONTENTS ASSERTION: the served Corefile is byte-identical:**
  `kubectl -n kube-system get cm coredns -o jsonpath='{.data.Corefile}' | shasum -a 256 | diff - /private/tmp/coredns-1.50.10/corefile.pre`
  (no output means pass). Any difference means the chart altered DNS config, for example a lost
  `max_connect_attempts 6`. FAIL.
- **CONTENTS ASSERTION: the kube-dns Service is unchanged.** Re-run the 2.2 Service jsonpath and `diff` it against
  `svc.pre` (no output means pass). The live clusterIP must also equal `$KDNS`.
- **CONTENTS ASSERTION: every NEW replica answers all three name classes and still fails the negative control.**
  Run `dnsmatrix | tee /private/tmp/coredns-1.50.10/dnsmatrix.post`. It must print exactly 8 lines:
  - cluster name: `rc=0 ans=$KSVC`
  - `sweep`: `rc=0 ans=192.168.55.103`
  - `github.com`: `rc=0` with an IP
  - negative control: `rc=1 ans=NONE`

  Re-run the `vip.pre` command; its output must equal `vip.pre`. FAIL on any of these:
  - `rc!=0` for any of the first three names
  - `rc=0` on the fourth
  - fewer than 8 lines

  Pod IPs differ from the baseline, so compare the `rc=`/`ans=` columns, not whole lines.
- CONTROL: metric coredns_build_info. Exactly 2 series, both `version="1.14.7"`, with the NEW pod names. 0 series means
  the scrape broke and nothing below can be trusted. FAIL.
- CONTROL: metric coredns_dns_responses_total. Run these 5 min after the roll, in this order (the order is the point):
  1. **Visibility proof:** `sum by (pod,rcode)(increase(coredns_dns_responses_total{rcode="NXDOMAIN"}[5m]))` must return
     exactly 2 series. Their `pod` labels must be the two NEW pod names (no overlap with `pods.pre`), and both values
     must be > 0. Old names, fewer than 2 series, or a 0 value mean the new pods are not scraped or took no traffic.
     Retry for up to 5 min; if it still fails, FAIL.
  2. `sum by (pod,rcode)(increase(coredns_dns_responses_total{rcode="SERVFAIL"}[5m]))` must return 0 series, or 0 for
     both new pods. Any SERVFAIL on a new pod is a FAIL. `sum by (rcode)(rate(...[5m]))` must show NOERROR > 0.
- CONTROL: metric coredns_proxy_request_duration_seconds_count. Run
  `sum by (to,rcode)(rate(coredns_proxy_request_duration_seconds_count{pod=~"<new1>|<new2>"}[5m]))`. Both
  `to="192.168.55.101:53"` and `to="169.254.116.108:53"` must show NOERROR > 0, which proves both forward blocks reach
  their upstreams from the new pods.
- CONTROL: metric probe_success. `min_over_time(probe_success{probe_class="http"}[5m])` must equal 1 for exactly 4
  series. Fewer series means a probe stopped being scraped. FAIL. These probes resolve hostnames through CoreDNS inside
  the blackbox pod. The `dns_*` probes target k8s-gateway .101 directly and are NOT a CoreDNS gate.
- CONTROL: alertname IngressProbeFailing must not be firing. CONTROL: alertname InternalDnsResolutionFailing must not
  be firing. The second covers k8s-gateway, not CoreDNS; it is listed so that a coincident k8s-gateway failure is not
  misread as this plan's fault.
- **Rollback-path health (a gate that can fail).** Wait >= 2 min after the roll. A bare `flux get sources git` shows a
  fetch made BEFORE the roll and cannot fail. Instead, force a fetch that must resolve github.com through the new pods,
  and read back that THIS request was handled:
  ```bash
  TOK=$(date +%s)
  kubectl -n flux-system annotate gitrepository flux-system reconcile.fluxcd.io/requestedAt="$TOK" --overwrite
  for i in $(seq 1 24); do
    H=$(kubectl -n flux-system get gitrepository flux-system -o jsonpath='{.status.lastHandledReconcileAt}')
    [ "$H" = "$TOK" ] && { echo "HANDLED token=$H"; break; }; sleep 5
  done; [ "$H" = "$TOK" ] || echo "NOT_HANDLED_IN_2MIN"
  kubectl -n flux-system get gitrepository flux-system -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.artifact.revision}{"\n"}'
  git fetch origin && git rev-parse origin/main
  ```
  `lastHandledReconcileAt` is set even when the fetch FAILS, so `HANDLED` alone only proves an attempt.
  - PASS = `HANDLED`, Ready `True`, AND an artifact revision equal to the freshly fetched `origin/main`. Compare the
    values; do not rely on memory, because other sessions push.
  - FAIL = `NOT_HANDLED_IN_2MIN`, or HANDLED with Ready `False` (print the Ready message; a DNS failure lands here), or
    a stale revision.

  This is the plan's one cluster write: the Flux-documented request annotation, which is what
  `flux reconcile source git` does. It is attended and changes no workload.

Finally: `kill $(cat /private/tmp/coredns-1.50.10/pf.pid)`.

## 5. Rollback

**5.1 GitOps revert (default).** This path needs source-controller to resolve github.com, so it works only while DNS
works:
```bash
cd /Users/mu/code/cberg-home-nextgen
SHA=$(git log -1 --format=%h -- kubernetes/apps/kube-system/coredns/app/helmrelease.yaml)
git show --stat "$SHA"          # confirm it is the coredns 1.50.10 commit
git revert --no-edit "$SHA" && git log -1 --format=%s && git show --stat HEAD && git push
```
- The HR and helmfile return to 1.50.8. The doc rows return to their stale 1.50.2; re-fix them in a follow-up commit
  once things are stable.
- No values change, so no ConfigMap is orphaned. The pods roll once more.
- Renovate re-opens its 1.50.10 PRs later; that is expected.
- Nothing forward-only happens (no CRD, PVC or migration; same image; same Corefile), so the revert is the complete
  restore.

**5.2 Confirm the cluster is back.** All of the following must hold:
- HR `1.50.8 1.50.8 True`, and the Deployment label is `coredns-1.50.8`.
- imageID = `imageid.pre`, Corefile hash = `corefile.pre`, Service = `svc.pre`, ports = `ports.pre`, probes =
  `probes.pre`.
- `checksum/config` = `checksum.pre`. The render with the same chart and values is deterministic.
- `dnsmatrix` matches the baseline `rc=`/`ans=` columns, `readygap` prints `READYGAP_PASS`, and the rollback-path gate
  passes.

**5.3 Break-glass that does NOT use cluster DNS.** Use it when CoreDNS is serving failures AND the 5.1 revert cannot
land (source-controller does not fetch the revert revision within 5 min of the push). It is operator-present only, never
unattended. Every command runs from the Mac against the apiserver IP (checked in 2.4), so none needs a name resolved by
CoreDNS. `git push` uses the Mac's own resolver.
```bash
helm history coredns -n kube-system --max 5     # 15 = last coredns-1.50.8 revision unless something else ran; use what helm shows
flux suspend helmrelease coredns -n kube-system # stops helm-controller re-applying 1.50.10 over the rollback
helm rollback coredns 15 -n kube-system --wait --timeout 5m
```
- `helm rollback` re-applies revision 15's stored manifest. It needs only the apiserver, not the OCI registry or
  github.com.
- Faster still: the previous ReplicaSet is retained (`revisionHistoryLimit 10`), so
  `kubectl -n kube-system rollout undo deploy/coredns` returns to the previous pod template. Still run the `helm
  rollback` afterwards so Helm's record matches.
- Confirm with the section 4 dnsmatrix and the `lastHandledReconcileAt` gate.
- Then push the 5.1 revert. Once `flux get sources git` shows the revert revision, run
  `flux resume helmrelease coredns -n kube-system`.
- Helm's `upgrade.remediation.strategy: rollback` (retries 3) only covers an upgrade that FAILS to become Ready. It does
  not cover a Ready upgrade that answers wrongly, which is why this path exists.
- If the Mac cannot reach the apiserver either, the problem is not this plan. Stop and use
  `docs/sops/k8s-gateway-dns.md` and the Talos break-glass.

## 6. Interference notes

- **Execution class: HUMAN-GATED, NOT AUTO-NIGHT. This is expected and correct.** `touches.shared` carries `dns`,
  `coredns` and `flux`, all in the in-code SD-11 floor, and `autonomy_override: human-gated` states it. `risk: low` does
  not change that: the gate is the self-revert hazard (5.3 needs a human with `helm` if DNS breaks at 03:30), not the
  diff. Do not edit fields to make it eligible.
  - 35 min fits a `sat-attended` slot.
  - An on-demand NOW run with an operator GO is equally fine; 1.50.0 / 1.50.1 / 1.50.2 / 1.50.8 all ran that way.
- **Blast radius:** every pod in the cluster resolves through these two replicas: Service names, the internal domain via
  k8s-gateway, and external names via Talos hostDNS. That includes Flux source-controller (github.com, OCI registries),
  the Authentik outposts, the Envoy gateways' upstream lookups, external-dns and the blackbox probes. LAN clients are NOT
  affected: they use AdGuard and k8s-gateway directly.
- **`conflicts_with` (narrowed rule):**
  - `talos-linux-1.14.6` rolls the nodes CoreDNS is pinned to. It is blocked today.
  - `etcd-timeouts-5000-500` restarts the control plane that section 2.0 gates on. It is blocked today.
  - `kube-prometheus-stack-94.7.1` restarts the instrument that sections 2.3/4 read; its 5-min windows cannot be judged
    just after that roll. It is in sat-attended:2026-12-26 and `exclusive`.
  - `envoy-gateway-1.10.1` swaps the data plane the http probe gates go through. It is a draft and `exclusive`.
- **Run-order notes, not conflicts:**
  - Other `monitoring` readers.
  - `flux-fleet-0.65.0` (sun-attended:2027-01-10): its controllers do not roll.
  - `helm-drift-detection` and `flux-oci-chart-sources`: their touch lists do not include `helmrelease/kube-system/coredns`
    (re-read 2026-12-16).

  If any of these lands in the same window, run this plan in its own segment and re-take 2.1-2.3 baselines after it
  settles.
- **Step 0 of the same window:** if Step 0 lands a kube-prometheus-stack, blackbox-exporter, cilium or flux bump, let
  it settle and re-take 2.3 before section 3. The instrument and the revert path are shared.
- **Control plane:** section 2.0 is a hard precondition. Do not run this plan inside a leader-churn episode (9 leader
  changes in the 24 h to 2026-12-16).
- **Descheduler:** the `kube-system/descheduler` CronJob runs `0 4 * * *` with no `timeZone`, which is 04:00 UTC
  (premise `descheduler-schedule-utc`). CoreDNS has no `priorityClassName` and no PDB, so its pods are evictable. Do not
  run section 3 within ~10 min of 04:00 UTC (check with `date -u`).
- **Surge scheduling:** maxSurge 25% rounds up to 1 at `replicas: 2`, and required anti-affinity over the 3
  control-plane nodes puts the surge pod on the free node. With a node cordoned or NotReady, the roll proceeds via
  `maxUnavailable: 1` with one replica serving for a few seconds. Require all 3 nodes Ready at section 2.
- **Renovate:** do not merge #739/#740 separately; section 3's single commit is byte-identical to both for the two chart
  files.
  - If Renovate retargets again (a 1.50.11 appears) before the window, this plan has DRIFTED. Premises
    `renovate-739-post-image` / `renovate-740-post-image` fail closed. Re-plan in place: re-run the section 1 chart
    diff and the render for the new target; do not just change the number.
  - If #739 is merged by someone else first, premise `coredns-hr-chart` reads `1.50.10`. That is ALREADY APPLIED:
    retire the plan, do not re-plan.
- **Findings:** after execution, confirm F-f70523c7 clears on the next doc sweep. If it does not auto-close, close it
  with `runbooks/policy-cli.py finding close F-f70523c7 --commit <sha>`. Do NOT close `F-7eb4c1dc`.
- Retire this file (and the superseded `coredns-1.48.1.md`) in the commit that records execution.
