---
plan_id: external-dns-1.24.0
component: external-dns
pr: null                              # no Renovate PR exists (gh pr list --search external-dns, 2026-11-20: none). Direct commits on main.
kind: chart
current: "1.23.0"                     # appVersion 0.23.0, image registry.k8s.io/external-dns/external-dns:v0.23.0 (live, verified)
target: "1.24.0"                      # appVersion 0.24.0, image v0.24.0. Chart published 2026-11-19, app released 2026-10-23.
update_type: minor
risk: medium                          # Probability LOW: rendered with OUR values the chart diff is image tag + labels only, and
                                      # each v0.24.0 breaking change was checked against live state and is inert here (section 1.3).
                                      # Impact TOTAL: the only writer of public DNS, policy sync deletes before it creates.
                                      # Medium, not low, so the plan can never be SD-10 pre-approved for the unattended nightly.
est_duration_min: 45                  # section 2 10 + commit A and reconcile 5 + dry-run observation 6 + commit B and reconcile 5
                                      # + section 4 9 + soak 10
needs_reboot: false
exclusive: false
touches:
  namespaces: [network]
  resources:
    - helmrelease/network/external-dns                      # chart 1.23.0 -> 1.24.0
    - deployment/network/external-dns                       # ROLLS TWICE (strategy Recreate, 1 replica): commit A and commit B
    - crd/dnsendpoints.externaldns.k8s.io                   # REPLACED by helm-controller (upgrade.crds CreateReplace): gains admission validation
    - crd/dnsrecords.externaldns.k8s.io                     # same; zero objects of this kind exist
    - dnsendpoint/network/cloudflared                       # not edited; must still validate against the new CRD schema (it does, section 1.3)
    - dnsendpoint/network/cloudflared-andreamosteller       # same
    - kubernetes/apps/network/external/external-dns/helmrelease.yaml
  shared:
    - public-dns                      # every internet-facing hostname in both Cloudflare zones is owned by this controller
    - public-edge                     # a withdrawn record is a public outage for the whole edge
    - cloudflare-api-token            # same token/zones as the terraform-cloudflare plan
    - monitoring                      # section 4 reads Prometheus (external_dns_* series) - the window's instrument
depends_on: []
conflicts_with:                       # built 2026-11-20 from every non-terminal plan's frontmatter
  - envoy-gateway-1.10.0              # re-applies Gateway envoy-external (the object our record target is read from) and re-gates DNS; exclusive
  - kube-prometheus-stack-93.3.0      # rolls Prometheus = the instrument sections 2 and 4 read; exclusive
  - flux-oci-chart-sources            # moves Flux chart sources in ns network and declares public-dns
  - helm-drift-detection              # adds a field to every HelmRelease including this one; a second variable on the same object
  - flux-reconciler-impersonation     # rewrites how the kustomization that owns this HelmRelease is applied; exclusive
  - cilium-1.20.5                     # CNI roll interrupts the controller's Cloudflare API and apiserver calls mid-sync; exclusive
  - talos-linux-1.14.6                # node rolls; exclusive, reboot window
  - coredns-1.50.5                    # the controller resolves the Cloudflare API through CoreDNS; a roll books provider errors that
                                      # would read as a registry-error gate failure
  - etcd-timeouts-5000-500            # apiserver restarts confound the CRD replace and the source informers
  - terraform-cloudflare-5.28.1       # same Cloudflare zones and API token; never two writers changing in one window
security_ref: F-1520e74a              # image finding on the running tag; detail stays in the DB (policy-cli.py finding show)
capability_change: true               # The rendered workload is same-behaviour (image tag only), BUT the bundled CRDs gain admission
                                      # validation: a DNSEndpoint the API accepted yesterday can be REJECTED after this change
                                      # (required dnsName/recordType, recordType enum, dnsName pattern, CEL rules). That is an API
                                      # behaviour change, so this is declared true on that fact and not as a precaution. The deny
                                      # rule also requires an attended run.
rollback_class: git-revert            # established, section 5: both CRDs keep the single version v1alpha1 (no storage migration);
                                      # the revert is itself a helm upgrade to chart 1.23.0 with crds CreateReplace, which loosens the
                                      # schema again, and loosening never invalidates a stored object. No forward-only state.
finding_refs: [F-1520e74a]            # the only open finding for this component (policy-cli.py finding list --grep external-dns, 2026-11-20)
premises:
  - id: edns-hr-on-1-23-and-ready
    why: >-
      Section 3 anchors its sed on version 1.23.0 and section 5 reverts to it. A failed or in-flight release, or a bump
      that already landed, prints a different string and fails.
    run: kubectl get helmrelease external-dns -n network -o jsonpath='{.spec.chart.spec.version} {.status.history[0].appVersion} {.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "1.23.0 0.23.0 True"
  - id: edns-live-image-and-strategy
    why: >-
      Section 3 assumes one replica on strategy Recreate (two controllers never overlap during the rolls) and the
      v0.23.0 image as the rollback target.
    run: kubectl get deploy external-dns -n network -o jsonpath='{.spec.template.spec.containers[0].image} {.spec.strategy.type} {.spec.replicas}'
    expect_exact: "registry.k8s.io/external-dns/external-dns:v0.23.0 Recreate 1"
  - id: edns-repo-pin-anchor
    why: The section 3 sed is anchored on this exact line. Prints 0 if the file was edited underneath the plan.
    run: "grep -c '^      version: 1.23.0$' kubernetes/apps/network/external/external-dns/helmrelease.yaml"
    expect_exact: "1"
  - id: edns-gateway-ga-target-present
    why: >-
      v0.22+ reads ONLY the GA key on the parent Gateway. If it is gone the source publishes the LAN status address and
      sync deletes every CNAME (the 2026-09-08 outage). Prints 0 when the GA key is missing.
    run: kubectl get gateway envoy-external -n network -o yaml | grep -c 'external-dns.kubernetes.io/target. external\.'
    expect_exact: "1"
  - id: edns-no-listener-hostname
    why: >-
      v0.24.0 (upstream PR 6746) changes when the listener-hostname fallback fires. It is inert only while no listener
      on envoy-external carries a hostname. Prints a non-zero byte count if one was added.
    run: kubectl get gateway envoy-external -n network -o jsonpath='{.spec.listeners[*].hostname}' | wc -c
    expect_exact: "0"
  - id: edns-no-hostname-annotation
    why: >-
      Second half of the PR 6746 precondition - no HTTPRoute names a hostname by annotation (alpha or GA key). A match
      means a record could be withdrawn under sync; re-derive section 1.3 before running.
    run: kubectl get httproute -A -o yaml | grep -c -E 'external-dns(\.alpha)?\.kubernetes\.io/hostname'
    expect_exact: "0"
  - id: edns-no-template-or-prefix-flags
    why: >-
      Third half of the PR 6746 precondition (no fqdn-template), and proves no annotation-prefix override or leftover
      dry-run flag is on the running pod before commit A adds one.
    run: kubectl get deploy external-dns -n network -o jsonpath='{.spec.template.spec.containers[0].args}' | grep -c -e fqdn-template -e annotation-prefix -e dry-run
    expect_exact: "0"
  - id: edns-crd-still-unvalidated
    why: >-
      The live DNSEndpoint CRD equals the chart 1.23.0 copy (0 validation blocks). Section 4 asserts 2 after the bump;
      a non-zero value here means the CRD was already replaced and that assertion proves nothing.
    run: kubectl get crd dnsendpoints.externaldns.k8s.io -o yaml | grep -c x-kubernetes-validations
    expect_exact: "0"
  - id: edns-dnsendpoint-count
    why: >-
      Section 1.3 validated exactly these 2 DNSEndpoint objects (3 endpoints) against the new schema. A third object
      has not been validated - rerun the section 2.4 validator before proceeding.
    run: kubectl get dnsendpoint -A --no-headers | wc -l
    expect_exact: "2"
review: null
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - executed 2026-12-01 by its own steps 1176d7f8f + fe1e14a57; chart 1.24.0/v0.24.0 live, F-1520e74a resolved
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/external-dns.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-20"
---

# external-dns chart 1.23.0 -> 1.24.0 (image v0.23.0 -> v0.24.0)

## 1. Summary & why held

### 1.1 What changes

One line in `kubernetes/apps/network/external/external-dns/helmrelease.yaml` (`version: 1.23.0` -> `1.24.0`),
executed as **two commits** with an upstream-recommended `--dry-run` stage in between (section 3).

Held by the `*external-dns*` deny rule in `runbooks/auto-update-policy.yaml` (every update type, both lanes):
external-dns is the only writer of public DNS and runs `policy: sync`, so a wrong computed record set is
deleted before the recreate can fail. PLAN lane, attended. Security driver: `security_ref: F-1520e74a`
(detail in the findings DB, not here).

### 1.2 Target verified to exist (2026-11-20)

- Chart: `https://kubernetes-sigs.github.io/external-dns/index.yaml` lists `1.24.0`, appVersion `0.24.0`,
  created 2026-11-19, digest `ebd3e13e32fca4aabf9d07090cca8c4bf4f73bcc89e5254e5650388bdac2e34a`. `helm pull` succeeded.
- Image: `registry.k8s.io/external-dns/external-dns:v0.24.0` returns HTTP 200, index digest
  `sha256:a80a146d2540fa138565e404f0625157271071a06093021f27ae19d8316d10f9`.
- App release `v0.24.0` published 2026-10-23, not a prerelease.

### 1.3 Evidence: chart diff rendered with OUR values, and each upstream breaking change against live state

`helm template` of both charts with the HelmRelease's own `values:` (domain filters replaced by placeholders),
without CRDs: the only differences are `helm.sh/chart`, `app.kubernetes.io/version` (6 objects) and

```
<           image: registry.k8s.io/external-dns/external-dns:v0.23.0
>           image: registry.k8s.io/external-dns/external-dns:v0.24.0
```

No arg, RBAC, Service, ServiceMonitor or securityContext change. New chart values (`fqdnTemplates`, `eventsEmit`,
`hostUsers`, webhook `securityContext` default) are unset here and render nothing.

The chart's `crds/` DO change (chart CHANGELOG: "Update bundled `DNSEndpoint` and `DNSRecord` CRDs with admission
validation", upstream PR 6620), and this HelmRelease has `upgrade.crds: CreateReplace`, so they are applied.

Upstream v0.24.0 release notes, each item checked:

| Upstream note (quoted) | Applies here? | Evidence (live, 2026-11-20) |
|---|---|---|
| "_gateway-httproute_: a hostname from annotation or FQDN template now suppresses the listener hostname fallback (#6746). With `--policy=sync`, wildcard or listener records previously created this way get deleted." | **No** | The fix changes `resolveHostnames` in `source/gateway.go` from `len(rt.Hostnames()) == 0` to `len(hostnames) == 0`. It differs only for a route with a hostname annotation or an FQDN template. Live: 0 HTTPRoutes carry a `hostname` annotation, no `--fqdn-template` arg, and both `envoy-external` listeners have no hostname (the fallback resolves to nothing either way). Premises `edns-no-listener-hostname`, `edns-no-hostname-annotation`, `edns-no-template-or-prefix-flags` re-check this at runtime. |
| "`DNSEndpoint` and `DNSRecord` CRDs are now validated at admission (#6620). Re-apply the CRDs. Existing objects violating the new rules cannot be updated until fixed." | **Yes, passes** | The 2 live DNSEndpoints (3 endpoints, all CNAME with one target) were checked against the 1.24.0 schema (required fields, `dnsName` pattern and length, `recordType` enum, target length): 0 violations; a deliberately bad name fails the same pattern. The SRV/NAPTR/PTR CEL rules do not apply to CNAME. 0 DNSRecord objects exist. |
| "`gateway-tcproute` source now watches TCPRoute `v1`" / "`skipper-routegroup` source now uses informers" | No | `sources: ["crd", "gateway-httproute"]`. |
| "`--namespace` accepts multiple values" | No | Flag not set. |
| "`$KUBECONFIG` is now honored, and `--server` is no longer ignored in-cluster (#6736)" | No | Neither is set on the pod (env is `CF_API_TOKEN` only). |
| "Endpoints without targets are now skipped instead of crashing providers (#6752)" | No | Every endpoint has a target: the Gateway carries the GA target annotation, each DNSEndpoint entry has 1 target. |
| scaleway / coredns / rfc2136 / awssd items | No | Provider is cloudflare. |
| "[controller] report sync outcome to a DNSEndpoint status writer (#6767)", "[crd] wire DNSEndpoint status-sync client (log-only) (#6760)" | Watch | New code path on every sync (`reportSyncStatus` in `controller/controller.go`). The ClusterRole already grants `dnsendpoints/status` `update`. Section 4.5 greps for RBAC denials. |

Annotation-prefix trap of v0.22.0 (the deny rule's text): already resolved. The Gateway carries both the alpha and
the GA `target` key with the same value, v0.23.0 has run on the GA key since 2026-10-21, and v0.24.0 does not
change the prefix. Premise `edns-gateway-ga-target-present` guards it.

### 1.4 Why two commits with `--dry-run`

Upstream release notes for v0.24.0: "It's recommended to try this version with `--dry-run=true` first", and the
upstream version-update playbook (`docs/version-update-playbook.md` at tag v0.24.0, section 4) prescribes
`--dry-run` "to preview intended changes". The flag exists at the target tag (`pkg/apis/externaldns/types.go`:
"When enabled, prints DNS record changes rather than actually performing them"). In the Cloudflare provider
(`provider/cloudflare/cloudflare.go`, `submitChanges`) every planned change is logged as
`msg="Changing record."` with `action=` and `record=` fields **before** the `if p.DryRun` branch that skips the
mutation. So under dry-run v0.24.0 prints exactly what it would create/update/delete and writes nothing. Records
are static in Cloudflare while the controller is in dry-run, so the dry-run stage itself cannot withdraw DNS.

This is the one deliberate exception to the SOP's "do not bundle a flag change with a version bump": the flag is
the upstream preview mechanism for the bump, it is removed in commit B, and the end state differs from today by
the version line only.

### 1.5 Baseline measured 2026-11-20 (re-measure in section 2, do not trust these constants)

- `external_dns_controller_verified_records{record_type="cname"}` = 32, `external_dns_source_records` = 32,
  24 h minimum 32. (The SOP's "27" is stale; a second zone was added on 2026-11-15.)
- registry and source errors over 7 d = 0; sync staleness 37 s.
- 32 expected hostnames (envoy-external routes not opted out by a `controller` annotation, plus DNSEndpoints);
  32 of 32 resolve on a public resolver; a random nonexistent name under the zone returns nothing.
- Log: 300 of the last 300 lines are "All records are already up to date"; 0 "Changing record.".

## 2. Pre-checks

Run from the repo root. Stop on any FAIL.

```bash
cd /Users/mu/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py external-dns-1.24.0 --require-premises   # all PASS, no REFUSED
```

2.1 Target still exists (network checks live here, not in premises):

```bash
curl -sL https://kubernetes-sigs.github.io/external-dns/index.yaml | grep -c '^    version: 1.24.0$'   # expect 1; 0 = chart withdrawn, STOP
curl -sIL https://registry.k8s.io/v2/external-dns/external-dns/manifests/v0.24.0 \
  -H 'Accept: application/vnd.oci.image.index.v1+json,application/vnd.docker.distribution.manifest.list.v2+json' \
  | grep -c '^HTTP/2 200'                                                                            # expect 1
```

2.2 Flux quiet, no other plan mid-flight on `network`:

```bash
flux get helmreleases -n network external-dns          # Ready True, revision 1.23.0
flux get kustomizations -n network external-external-dns   # Ready True
git status --short kubernetes/apps/network/external/external-dns/   # expect no output
```

2.3 Capture the record set (the diff baseline AND the list of what must come back):

```bash
cat > /tmp/edns-hosts.sh <<'EOF'
{ kubectl get httproute -A -o json | python3 -c "
import sys,json
for i in json.load(sys.stdin)['items']:
    a=i['metadata'].get('annotations',{})
    if not any(p.get('name')=='envoy-external' and p.get('namespace','network')=='network' for p in i['spec'].get('parentRefs',[])): continue
    if a.get('external-dns.kubernetes.io/controller','dns-controller')!='dns-controller': continue
    for h in i['spec'].get('hostnames',[]): print(h)"
  kubectl get dnsendpoint -A -o json | python3 -c "
import sys,json
for i in json.load(sys.stdin)['items']:
    for e in i['spec']['endpoints']: print(e['dnsName'])"; } | sort -u
EOF
cat > /tmp/edns-resolve.sh <<'EOF'
# usage: edns-resolve.sh <hosts-file>  -> one line per host: "<host> OK|MISSING|PRIVATE"
while read -r h; do
  ips=$(dig +short +time=3 +tries=2 @1.1.1.1 "$h" A | grep -E '^[0-9.]+$')
  if [ -z "$ips" ]; then echo "$h MISSING"
  elif echo "$ips" | grep -q -E '^(192\.168\.|10\.)'; then echo "$h PRIVATE"
  else echo "$h OK"; fi
done < "$1"
EOF
bash /tmp/edns-hosts.sh > /tmp/edns-hosts-before.txt
wc -l < /tmp/edns-hosts-before.txt                       # measured 32 on 2026-11-20; 0 = enumeration broken, STOP
bash /tmp/edns-resolve.sh /tmp/edns-hosts-before.txt > /tmp/edns-resolve-before.txt
grep -c ' OK$' /tmp/edns-resolve-before.txt              # must equal the host count
grep -v ' OK$' /tmp/edns-resolve-before.txt || echo "all resolve publicly"
# NEGATIVE CONTROL - the resolver check must be able to say MISSING (measured 2026-11-20: prints MISSING)
d=$(head -1 /tmp/edns-hosts-before.txt | awk -F. '{print $(NF-1)"."$NF}')
echo "edns-negctl-$RANDOM.$d" > /tmp/edns-negctl.txt
bash /tmp/edns-resolve.sh /tmp/edns-negctl.txt | grep -c ' MISSING$'   # expect 1; 0 = a wildcard masks deletions, the dig gate is blind, STOP
```

The host lists stay in `/tmp` (they contain the private domain names; never commit them).

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 &
sleep 3
q() { curl -s --get http://localhost:19090/api/v1/query --data-urlencode "query=$1" \
  | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(r[0]['value'][1] if r else 'EMPTY')"; }
q 'external_dns_controller_verified_records{record_type="cname"}' | tee /tmp/edns-verified-before.txt   # measured 32
q 'external_dns_source_records{record_type="cname"}'                                                    # must equal the line above
q 'sum(increase(external_dns_registry_errors_total[1h]))'                                               # must be 0
q 'nonexistent_metric_edns_negctl'                                                                      # NEGATIVE CONTROL: must print EMPTY
kubectl logs -n network deploy/external-dns --tail=500 > /tmp/edns-before.log
```

`EMPTY` on any of the first three = the instrument is blind; STOP (do not read it as zero). The verified count
must equal the `wc -l` of the host list; if they differ, find out why before changing anything.

2.4 Re-validate every live DNSEndpoint against the NEW CRD schema (needed again if premise
`edns-dnsendpoint-count` no longer reads 2, harmless otherwise):

```bash
rm -rf /tmp/edns124-chart && mkdir -p /tmp/edns124-chart
helm pull external-dns --repo https://kubernetes-sigs.github.io/external-dns/ --version 1.24.0 --untar -d /tmp/edns124-chart
kubectl get dnsendpoint -A -o json > /tmp/edns-dnsendpoints.json
python3 -I - <<'EOF'
import yaml, json, re
crd = yaml.safe_load(open('/tmp/edns124-chart/external-dns/crds/dnsendpoints.externaldns.k8s.io.yaml'))
ep = crd['spec']['versions'][0]['schema']['openAPIV3Schema']['properties']['spec']['properties']['endpoints']['items']
pat = re.compile(ep['properties']['dnsName']['pattern']); enum = ep['properties']['recordType']['enum']
n = bad = 0
for o in json.load(open('/tmp/edns-dnsendpoints.json'))['items']:
    for e in o['spec']['endpoints']:
        n += 1
        ok = (all(k in e for k in ep['required']) and pat.match(e['dnsName']) and len(e['dnsName']) <= 253
              and e['recordType'] in enum and e['recordType'] not in ('SRV', 'NAPTR', 'PTR')
              and all(1 <= len(t) <= 4096 for t in e.get('targets', [])))
        bad += 0 if ok else 1
assert n > 0, 'no endpoints read - validator is blind'
assert not pat.match('bad name!'), 'negative control failed - pattern matches anything'
print(f'endpoints={n} violations={bad}')
EOF
```

Expect `endpoints=3 violations=0` (measured 2026-11-20). Any violation: STOP, fix that DNSEndpoint in its own
commit first (an object that violates the new schema "cannot be updated until fixed" - upstream note).
An SRV/NAPTR/PTR endpoint counts as a violation here on purpose: the script does not evaluate the CEL rules.

## 3. Steps

GitOps only. Two commits, each `--only` the one file. Do not edit the stale comment block above the version line
in the same commits (one variable per commit).

### 3.1 Commit A - chart 1.24.0 in dry-run

```bash
cd /Users/mu/code/cberg-home-nextgen
F=kubernetes/apps/network/external/external-dns/helmrelease.yaml
sed -i '' 's/^      version: 1\.23\.0$/      version: 1.24.0/' "$F"
sed -i '' 's/^      - --metrics-address=0\.0\.0\.0:7979$/&\
      - --dry-run/' "$F"
git diff --stat -- "$F"      # expect: 1 file changed, 2 insertions(+), 1 deletion(-)
git diff -- "$F"
```

Dry-tested on a scratch copy on macOS (BSD sed), 2026-11-20. Resulting diff:

```
18c18
<       version: 1.23.0
---
>       version: 1.24.0
65a66
>       - --dry-run
```

and `helm template` of chart 1.24.0 with the edited values renders `- "--dry-run"` as the last container arg
with image `v0.24.0`. If `git diff --stat` shows anything other than 2 insertions and 1 deletion, `git checkout -- "$F"` and stop.

```bash
kubeconform -summary -ignore-missing-schemas kubernetes/apps/network/external/external-dns
printf '%s\n\n%s\n\n%s\n' \
  'chore(external-dns): chart 1.23.0 -> 1.24.0 in --dry-run (plan external-dns-1.24.0, step A)' \
  'Dry-run preview stage recommended by the upstream v0.24.0 release notes. Writes nothing to Cloudflare. Step B removes the flag.' \
  'Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>' > /tmp/edns-msgA.txt
git commit --only "$F" -F /tmp/edns-msgA.txt
git log -1 --format=%s        # must be the subject above
git show --stat HEAD          # exactly one file
git push
git rev-parse HEAD > /tmp/edns-shaA.txt
```

Wait for the Flux webhook reconcile (follow `docs/sops/application-update.md` if it has not started after 5 min):

```bash
flux get helmreleases -n network external-dns        # revision 1.24.0, Ready True
kubectl get deploy external-dns -n network -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
```

### 3.2 Dry-run gate (the go/no-go for commit B)

First prove the pod you are reading IS the v0.24.0 dry-run pod - otherwise a clean log is the old pod's:

```bash
kubectl get deploy external-dns -n network -o jsonpath='{.spec.template.spec.containers[0].image} {.spec.template.spec.containers[0].args}' \
  | grep -c -E 'v0\.24\.0 .*--dry-run'               # expect 1; 0 = STOP, do not read the log
kubectl get pods -n network -l app.kubernetes.io/name=external-dns \
  -o jsonpath='{range .items[*]}{.status.containerStatuses[0].image} ready={.status.containerStatuses[0].ready} started={.status.startTime}{"\n"}{end}'
```

Let it run at least 5 minutes (5 sync cycles at `--interval=1m`), then:

```bash
kubectl logs -n network deploy/external-dns --since=15m > /tmp/edns-dryrun.log
grep -c 'All records are already up to date' /tmp/edns-dryrun.log    # PASS: >= 3
grep -ci 'changing record' /tmp/edns-dryrun.log                      # PASS: 0
grep -ci -E 'level=(error|fatal)' /tmp/edns-dryrun.log               # PASS: 0
grep -ci -E 'forbidden|9003|not allowed' /tmp/edns-dryrun.log        # PASS: 0
# NEGATIVE CONTROL - the grep must match the real (mixed-case) line format from cloudflare.go:
printf 'time="x" level=info msg="Changing record." action=DELETE record=x\n' | grep -ci 'changing record'   # expect 1
```

What a failure prints: one `level=info msg="Changing record." action=CREATE|UPDATE|DELETE record=<name> type=<T>`
line per record v0.24.0 would touch. **Any such line = NO-GO**: do not write commit B, save the log, go to
section 5 R1. Nothing has been written to Cloudflare at this point. The `>= 3` count guards the opposite failure
(empty log, crash-looping pod, wrong pod): a log with no sync lines must not pass as "no changes".

Also confirm the count the new version computes from the sources matches the baseline (dry-run does not affect it):

```bash
q 'external_dns_controller_verified_records{record_type="cname"}'    # must equal /tmp/edns-verified-before.txt
q 'external_dns_source_records{record_type="cname"}'                 # same value
q 'external_dns_build_info'                                          # 1 (series present after the roll); EMPTY = not scraped, STOP
```

### 3.3 Commit B - remove the dry-run flag

```bash
cd /Users/mu/code/cberg-home-nextgen
F=kubernetes/apps/network/external/external-dns/helmrelease.yaml
sed -i '' '/^      - --dry-run$/d' "$F"
git diff --stat -- "$F"      # expect: 1 file changed, 1 deletion(-)
```

Dry-tested diff against commit A's file:

```
66d65
<       - --dry-run
```

```bash
git diff "$(cat /tmp/edns-shaA.txt)~1" -- "$F"     # net change vs pre-plan: ONLY the version line
printf '%s\n\n%s\n\n%s\n' \
  'chore(external-dns): chart 1.24.0 live, drop --dry-run (plan external-dns-1.24.0, step B)' \
  'Dry-run gate passed: zero planned changes over >= 5 sync cycles. Net change vs 1.23.0 is the chart version line only.' \
  'Co-Authored-By: Claude Fable 5.2 <noreply@anthropic.com>' > /tmp/edns-msgB.txt
git commit --only "$F" -F /tmp/edns-msgB.txt
git log -1 --format=%s
git show --stat HEAD
git push
git rev-parse HEAD > /tmp/edns-shaB.txt
```

Stay on the log while it reconciles; keep section 5 R2 ready:

```bash
kubectl logs -n network deploy/external-dns --since=2m | grep -i -E 'changing record|level=(error|fatal)|9003' || echo "quiet"
```

## 4. Verification

4.1 Floor: `flux get helmreleases -n network external-dns` Ready True on 1.24.0; one pod Ready.

4.2 The running thing is v0.24.0 and is NOT in dry-run:

```bash
kubectl get pods -n network -l app.kubernetes.io/name=external-dns \
  -o jsonpath='{range .items[*]}{.status.containerStatuses[0].image} {.status.containerStatuses[0].imageID}{"\n"}{end}'
kubectl get deploy external-dns -n network -o jsonpath='{.spec.template.spec.containers[0].args}' | grep -c -e dry-run   # expect 0
```

PASS: image ends `:v0.24.0` and `grep -c` prints `0`. A `1` means commit B did not roll: the controller is still
frozen in dry-run, which looks healthy on every other gate while no cluster change is published.

CONTENTS ASSERTION: the record set external-dns verifies at the provider after the bump equals the pre-change
set - measured by `external_dns_controller_verified_records{record_type="cname"}` and by the per-host public
resolution sweep, compared to `/tmp/edns-verified-before.txt` and `/tmp/edns-resolve-before.txt`.

4.3 Record count, after at least 3 sync cycles past commit B:

```bash
q 'external_dns_controller_verified_records{record_type="cname"}'      # == /tmp/edns-verified-before.txt (measured 32)
q 'external_dns_source_records{record_type="cname"}'                   # same
q 'sum(increase(external_dns_registry_errors_total[15m]))'             # 0
q 'sum(increase(external_dns_source_errors_total[15m]))'               # 0
q 'time() - external_dns_controller_last_sync_timestamp_seconds'       # < 150
q 'count(external_dns_build_info{version=~".*v0\\.24\\.0.*"})'         # 1 ; EMPTY = old binary or not scraped
q 'count(external_dns_build_info{version=~".*v0\\.99\\.0.*"})'         # NEGATIVE CONTROL: must print EMPTY
```

A collapsed set reads a low single digit (the 2026-09-08 shape read 1). `EMPTY` on the first five is a blind
instrument, never a pass. The live label today is `version="v20260918-v0.23.0"`, which is why the match is a regex.

4.4 Public resolution, every hostname, against a public resolver (the LAN resolver masks a missing public record):

```bash
bash /tmp/edns-hosts.sh > /tmp/edns-hosts-after.txt
diff /tmp/edns-hosts-before.txt /tmp/edns-hosts-after.txt && echo "source hostname set unchanged"
bash /tmp/edns-resolve.sh /tmp/edns-hosts-after.txt > /tmp/edns-resolve-after.txt
diff /tmp/edns-resolve-before.txt /tmp/edns-resolve-after.txt && echo "RESOLUTION IDENTICAL"
grep -c -v ' OK$' /tmp/edns-resolve-after.txt      # expect 0
```

FAIL prints `<host> MISSING` (record deleted, not recreated) or `<host> PRIVATE` (LAN address published). The
negative control in section 2.3 proved the sweep can print MISSING. Cloudflare's negative-cache TTL can hide a
just-deleted record briefly in the other direction only (a deleted name does not keep resolving for long on a
proxied record), so repeat this sweep once more at the end of the soak.

4.5 CRD contents and no new denials:

```bash
kubectl get crd dnsendpoints.externaldns.k8s.io -o yaml | grep -c x-kubernetes-validations   # expect 2 (premise read 0 before)
kubectl get dnsendpoint -A --no-headers | wc -l                                              # expect 2
kubectl logs -n network deploy/external-dns --since=15m | grep -ci -E 'forbidden|level=(error|fatal)|9003|not allowed'   # expect 0
kubectl logs -n network deploy/external-dns --since=15m | grep -c 'All records are already up to date'                   # >= 3
```

If the CRD count is still 0 the chart's CRDs were not applied; that is not an outage (v0.24.0 runs against the old
schema) but report it - the plan's CRD claim was wrong.

4.6 Alerts and soak (10 min):

```bash
q 'count(ALERTS{alertname=~"ExternalDNS.*",alertstate=~"firing|pending"})'    # EMPTY = none firing or pending
curl -s http://localhost:19090/api/v1/rules | python3 -c "
import sys, json
names = [r['name'] for g in json.load(sys.stdin)['data']['groups'] for r in g['rules']]
for a in ['ExternalDNSRegistryErrors','ExternalDNSSourceErrors','ExternalDNSSyncStalled','ExternalDNSRecordsCollapsed','ExternalDNSErrorMetricsAbsent','ExternalDNSSyncMetricsAbsent']:
    print(a, 'LOADED' if a in names else '*** MISSING ***')"
```

Here EMPTY is the pass, so it is only trusted because the second command proves all six rules are LOADED (a
missing rule also reads EMPTY). Re-run 4.3 and 4.4 at the end of the soak, then stop the port-forward
(`kill %1` or the PID of the `kubectl port-forward` on 19090).

CONTROL: metric external_dns_controller_verified_records — cname count must equal the section 2.3 baseline (floor: the alert threshold 20; expected 32)
CONTROL: metric external_dns_source_records — must equal verified_records (sources and provider agree)
CONTROL: metric external_dns_registry_errors_total — increase over 15m must be 0
CONTROL: metric external_dns_source_errors_total — increase over 15m must be 0
CONTROL: metric external_dns_controller_last_sync_timestamp_seconds — staleness below 150 s
CONTROL: metric external_dns_build_info — version label matches v0.24.0
CONTROL: alertname ExternalDNSRecordsCollapsed — not firing, not pending
CONTROL: alertname ExternalDNSRegistryErrors — not firing, not pending
CONTROL: alertname ExternalDNSSyncStalled — not firing, not pending
CONTROL: alertname ExternalDNSSourceErrors — not firing, not pending
CONTROL: alertname ExternalDNSErrorMetricsAbsent — not firing (the two error gates are not blind)
CONTROL: alertname ExternalDNSSyncMetricsAbsent — not firing (the count and staleness gates are not blind)

## 5. Rollback

No forward-only state: the CRDs keep the single version `v1alpha1`, no data is migrated, and the TXT registry
format is untouched. `git revert` is a full rollback; the revert is a helm upgrade to chart 1.23.0 and, with
`crds: CreateReplace`, puts the looser CRD schema back.

**R1 - the dry-run gate (3.2) shows planned changes, or the dry-run pod will not start.** Nothing was written to
Cloudflare. Do not write commit B.

```bash
cd /Users/mu/code/cberg-home-nextgen
cp /tmp/edns-dryrun.log /tmp/edns-dryrun-NOGO.log         # the evidence: which records, which action
git revert --no-edit "$(cat /tmp/edns-shaA.txt)"
git log -1 --format=%s ; git show --stat HEAD ; git push
```

**R2 - after commit B: records collapse, registry errors, MISSING/PRIVATE hosts.** Reverting B alone is WRONG: it
returns the controller to dry-run, which stops further damage but recreates nothing. Revert both, B first:

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit "$(cat /tmp/edns-shaB.txt)" "$(cat /tmp/edns-shaA.txt)"
git log -2 --format=%s ; git show --stat HEAD ; git push
```

Confirm the cluster is back (both cases):

```bash
flux get helmreleases -n network external-dns        # revision 1.23.0, Ready True
kubectl get deploy external-dns -n network -o jsonpath='{.spec.template.spec.containers[0].image}{"\n"}{.spec.template.spec.containers[0].args}{"\n"}'
#   image :v0.23.0, and NO --dry-run in args
q 'external_dns_controller_verified_records{record_type="cname"}'      # back to /tmp/edns-verified-before.txt
bash /tmp/edns-resolve.sh /tmp/edns-hosts-before.txt | grep -v ' OK$' || echo "all resolve publicly"
```

v0.23.0 recomputes the set from the sources (HTTPRoutes + DNSEndpoints, both untouched by this plan) and
recreates anything missing on its first sync; on 2026-09-08 the same shape of revert restored the full set in
94 s end to end. `/tmp/edns-hosts-before.txt` is the list of what must come back. If helm-controller's own
remediation (`strategy: rollback`) already rolled the release back, still push the git revert so git and the
cluster agree; helm rollback does not touch CRDs, and a v0.23.0 controller on the 1.24.0 CRD schema is fine (the
live objects pass it, section 2.4). If records are still missing 5 minutes after v0.23.0 is running, this is no
longer a rollback but an incident: `docs/sops/external-dns.md` section 8 Diagnose 1, operator present.

## 6. Interference notes

- **Attended only** (`sat-attended` or `sun-attended`; no reboot needed, fits a 70-minute Saturday slot). The
  deny rule requires it, `risk: medium` keeps it out of SD-10, and the 3.2 gate is a human-readable go/no-go.
- The controller pod is replaced twice (Recreate, roughly 10-20 s each without a controller). Existing records
  are unaffected by a controller restart; only *new* hostnames are delayed.
- Between commit A and commit B the controller is in dry-run: **any HTTPRoute or DNSEndpoint change another plan
  lands in that interval is not published** and would also appear as a `Changing record.` line and fail the 3.2
  gate. That is the main reason for `conflicts_with`; do not co-schedule anything that adds or removes a public
  hostname, even if it is not listed.
- `conflicts_with` reciprocity is owed: none of the ten listed plans names `external-dns-1.24.0` yet (this
  planner writes one file). `--validate` checks only that the refs resolve.
- `envoy-proxy-config-distroless-v1.40.x` (blocked) are not listed: they roll Envoy pods but do not re-apply the
  Gateway object or change its annotations, and no gate here reads through the data plane.
- Step 0 safe updates run first in every window. If Step 0 touches an `envoy-external` HTTPRoute hostname,
  re-run section 2.3 after Step 0 so the baseline is the post-Step-0 state.
- Repo corrections found while planning (not made here): `docs/sops/external-dns.md` still states a steady-state
  count of 27 and a single domain filter (live: 32, two zones since 2026-11-15); the comment block above the
  version line in the HelmRelease still describes the 1.22.0 move; the deny-rule reason text still reads as if
  the GA annotation were pending. After this plan executes, update the SOP's chart/image row and the count.
