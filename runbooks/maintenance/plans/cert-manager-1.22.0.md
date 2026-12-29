---
plan_id: cert-manager-1.22.0
component: cert-manager
pr: 761                               # Renovate #761 edits the HelmRelease AND the bootstrap helmfile (1 line each). Section 3
                                      # writes the same two post-image blobs plus the stale doc rows, so Renovate closes the PR.
kind: chart
current: "chart v1.21.4 (appVersion v1.21.4)"
target: "v1.22.0"                     # chart = appVersion; GitHub "Latest" on 2026-12-29. v1.22.1 is tracked upstream but has no date.
update_type: minor
risk: low                             # Every breaking item is measured as not applicable (section 1.2). Rendered diff with our values =
                                      # version labels, image tags and one removed RBAC resourceName. CRD diff is additive. If issuance
                                      # broke, served certificates keep working; the earliest expiry is weeks away. The shared-infra
                                      # role is carried by the canary issuance gate (section 4.4), not by the risk weight.
est_duration_min: 40                  # section 2: 8, section 3: 7, roll: 5, section 4.1-4.3: 8, canary 4.4: 8, slack 4
needs_reboot: false
exclusive: false
touches:
  namespaces: [cert-manager, kube-system, network]   # kube-system: leader-election Role/leases + one Certificate/Issuer;
                                                     # network: three Certificates (objects not edited, only reconciled)
  resources:
    - helmrelease/cert-manager/cert-manager
    - deployment/cert-manager/cert-manager
    - deployment/cert-manager/cert-manager-cainjector
    - deployment/cert-manager/cert-manager-webhook
    - role/kube-system/cert-manager-cainjector:leaderelection
    - crd/certificates.cert-manager.io
    - crd/certificaterequests.cert-manager.io
    - crd/issuers.cert-manager.io
    - crd/clusterissuers.cert-manager.io
    - crd/orders.acme.cert-manager.io
    - crd/challenges.acme.cert-manager.io
    - validatingwebhookconfiguration/cert-manager-webhook
    - mutatingwebhookconfiguration/cert-manager-webhook
    - kubernetes/apps/cert-manager/cert-manager/app/helmrelease.yaml
    - kubernetes/apps/cert-manager/cert-manager/tls/staging.yaml   # canary SAN, added in 3.2 and removed in 4.5
    - kubernetes/bootstrap/apps/helmfile.yaml                      # bootstrap-only pin
    - docs/infrastructure.md                                       # 3 rows, stale at v1.21.3
  shared:
    - cert-manager                    # admission webhook (failurePolicy Fail) + the issuer of the gateway certificates.
                                      # gateway/envoy is NOT listed: Envoy is not restarted or reconfigured, and it reads TLS
                                      # Secrets this change does not rewrite.
depends_on: []
conflicts_with:
  - helm-drift-detection              # why: same object; it writes a new field and generation on helmrelease/cert-manager and has a no-Helm-upgrade gate
  - flux-oci-chart-sources            # why: same object; its stage 6 switches this HelmRelease to an OCI chart source and rolls the same pods
  - flux-reconciler-impersonation     # why: changes the identity that applies this HelmRelease; an apply failure could not be attributed
  - talos-linux-1.14.6                # why: node reboots reschedule all three pods during the roll and the issuance gate
  - talos-hardware-watchdog           # why: node reboots, same reason
  - etcd-timeouts-5000-500            # why: etcd/apiserver restarts under a CRD update and a leader-election handover
  - cilium-1.20.6                     # why: swaps the CNI under the webhook Service and the DNS-01 egress that gate 4.4 judges
  - envoy-gateway-1.10.1              # why: its Kustomization applies Certificates through this webhook, and it swaps the data plane gate 4.3 reads
capability_change: false              # new features (ML-DSA, external Vault issuer, per-solver nameservers, ARI switch) are opt-in and stay
                                      # unset; issuance for our RSA/ACME/SelfSigned Certificates behaves the same
rollback_class: git-revert            # CRDs are chart templates (crds.enabled: true), all storedVersions = [v1]; see section 5
security_ref: null
finding_refs: [F-51417631, F-29bdda35]  # version row for this bump; doc row "bootstrap chart version not in docs/infrastructure.md"
premises:
  - id: hr-on-1.21.4-ready
    why: Section 3 anchors on v1.21.4 and the rollback returns to it. v1.22.0 here means the work is already applied.
    run: kubectl get helmrelease cert-manager -n cert-manager -o jsonpath='{.spec.chart.spec.version} {.status.lastAttemptedRevision} {.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "v1.21.4 v1.21.4 True"
  - id: all-certificates-ready
    why: Section 4 compares against six Ready Certificates. A Certificate already failing would be blamed on the upgrade.
    run: kubectl get certificates.cert-manager.io -A -o jsonpath='{range .items[*]}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' | grep -c -x True
    expect_exact: "6"
  - id: certificates-use-no-changed-field
    why: >-
      Proves the ECDSA default, key-usage, stricter-validation and nameConstraints items do not apply. All Certificates use the
      default RSA key and set none of these fields. A non-zero count means section 1.2 must be redone.
    run: kubectl get certificates.cert-manager.io -A -o yaml | grep -c -e 'privateKey:' -e 'usages:' -e 'nameConstraints:' -e 'literalSubject:' -e 'renewBefore' -e 'renewal:' -e 'duration:' -e 'ipAddresses:' -e 'uris:'
    expect_exact: "0"
  - id: issuers-use-no-changed-field
    why: Proves the acmeDNS, wildcard-CNAME, HTTP-01, CA PEM-label, Vault and Venafi items do not apply.
    run: kubectl get clusterissuers.cert-manager.io,issuers.cert-manager.io -A -o yaml | grep -c -e 'acmeDNS:' -e 'cnameStrategy:' -e 'http01:' -e ' ca:' -e 'vault:' -e 'venafi:'
    expect_exact: "0"
  - id: controller-no-gates-or-log-format
    why: Proves the ServerSideApply, ARI, ListenerSets, MLDSA, solver log-format and Gateway-shim items do not apply.
    run: kubectl get deploy -n cert-manager -o yaml | grep -c -e 'feature-gates' -e 'logging-format' -e 'enable-gateway-api' -e 'enable-certificate-owner-ref'
    expect_exact: "0"
  - id: no-shim-annotations
    why: Proves no Gateway or HTTPRoute drives the ingress/gateway shim, so no shim-managed Certificate can be updated or reissued.
    run: kubectl get gateways.gateway.networking.k8s.io,httproutes.gateway.networking.k8s.io -A -o yaml | grep -c 'cert-manager.io/'
    expect_exact: "0"
  - id: no-issuance-in-flight
    why: >-
      v1.22 changes who may own the next-private-key Secret and how an Order is finalized. No issuance may straddle the roll.
    run: kubectl get certificates.cert-manager.io -A -o yaml | grep -c -e 'nextPrivateKeySecretName' -e 'type. Issuing'
    expect_exact: "0"
  - id: crds-stored-v1-and-kept
    why: The CRD rollback in section 5 relies on a single stored version and on the Helm keep policy.
    run: kubectl get crd certificates.cert-manager.io clusterissuers.cert-manager.io issuers.cert-manager.io orders.acme.cert-manager.io challenges.acme.cert-manager.io certificaterequests.cert-manager.io -o jsonpath='{range .items[*]}{.status.storedVersions}{.metadata.annotations.helm\.sh/resource-policy}{"\n"}{end}' | grep -c -F '["v1"]keep'
    expect_exact: "6"
  - id: renovate-post-image
    why: Drift guard. The PR branch must still carry exactly v1.22.0; section 3 reproduces this blob. Section 2 fetches the ref first.
    run: git rev-parse origin/renovate/cert-manager-1.x:kubernetes/apps/cert-manager/cert-manager/app/helmrelease.yaml
    expect_exact: "7e9c3acd54c4d1332852fc6a776ba4e03291d461"
review: null
status: draft
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/gateway-api-httproute.md
  - docs/sops/monitoring.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-29"
---

# cert-manager chart v1.21.4 -> v1.22.0

## 1. Summary & why held

### 1.1 What changes

One Helm chart bump rolls the controller, cainjector and webhook to v1.22.0 and updates the six CRDs. The update engine
held it because the release notes mark two themes "Potentially breaking change" and one "Action required". Each item was
checked against our live objects on 2026-12-29. **None of the breaking items applies.** The hold was correct for a scanner
that reads only text; for this deployment it is a false positive.

Sources: GitHub release `v1.22.0` (published 2026-12-17) and the upstream guide "Upgrading from v1.21 to v1.22".
Upstream lists Kubernetes 1.34 to 1.38 as supported; our server is v1.36.0.

What we run:

- Two ClusterIssuers (Let's Encrypt production and staging), each with one Cloudflare DNS-01 solver, and one SelfSigned
  Issuer in `kube-system` for the Intel device plugin operator webhook.
- Six Certificates: two in `cert-manager`, three in `network`, one in `kube-system`. All are Ready. Each sets only
  `secretName`, `issuerRef`, `dnsNames` and, on five of them, `commonName`. All six keys are RSA.
- Chart values: `crds.enabled`, one replica, two DNS-over-HTTPS recursive nameservers, ServiceMonitor, resources.
  There are no feature gates and no extra arguments.

### 1.2 Every breaking or behaviour change, and whether it applies

| Change in v1.22.0 | Applies? | Proof |
|---|---|---|
| Default ECDSA curve is P-384 instead of P-256 (#9685) | No | No Certificate sets `spec.privateKey`, so all use RSA. All six Secrets hold an `RSA PRIVATE KEY`. Premise `certificates-use-no-changed-field` |
| ECDSA/Ed25519 Certificates no longer request `key encipherment` (#9599, "Action required") | No | Same proof: RSA keys only. No external issuer or approver-policy is deployed |
| Webhook rejects duplicate `dnsNames` / `ipAddresses` (#9322) | No | The five git-managed manifests and the chart-rendered one list two distinct names each. No `ipAddresses` |
| Webhook checks `renewBeforePercentage` against effective `renewBefore`; CRD limits it to 1-99 (#9129) | No | Field unset on all six |
| Webhook rejects invalid `nameConstraints` CIDRs and non-positive `windowDuration` (#9184, #9109); a changed `nameConstraints` triggers a reissue (#9626) | No | `nameConstraints` and `renewal` unset |
| `literalSubject` parsed more strictly, also on existing Certificates (#9127) | No | Field unset |
| Webhook rejects `acmeDNS` next to another DNS-01 provider (#9623) | No | Both issuers have a single `cloudflare` solver |
| PEM blocks with the wrong label are rejected everywhere (#9156) | No | No CA issuer. All six `tls.crt` values contain only `CERTIFICATE` blocks |
| `cnameStrategy: Follow` ignores wildcard-synthesized CNAMEs (#8639) | No | `cnameStrategy` unset on both issuers |
| HTTP-01 solver pods take the controller log format (#9428) | No | No HTTP-01 solver, default log format, solver image not pinned by us |
| `ServerSideApply` gate: the shim owns the whole Certificate spec (#9268) | No | No feature gates |
| Shim changes: alt-names whitespace, SAN de-duplication, ListenerSet inheritance (#9306, #9627, #9684) | No | No Gateway or HTTPRoute carries a `cert-manager.io/` annotation; there are no Ingress objects |
| ARI: new `renewalInformationSource`, default `ARI` (#9060, #9203) | Inert | The API server fills in the default on both ACME issuers, but ARI needs the `ACMEUseARI` gate, which is off |
| Vault, Venafi, Akamai, Google DNS and DigitalOcean fixes; experimental `externalIssuers.vault` | No | None of these providers is used; the option defaults to `false` |
| **Cloudflare challenge TXT TTL is 60 s instead of 120 s (#9161)** | **Yes, harmless** | Our solver. The records are temporary, and stale ones expire sooner |
| **ACME finalize path rewritten, wait for `processing` orders bounded (#9430, #9463); client moved to upstream ACME profile support (#9431)** | **Yes** | Every Let's Encrypt issuance uses this code. This is the only real residual risk, so section 4.4 makes a real staging issuance |
| **Next-private-key Secret must be labelled and owned by the Certificate (#9224)** | **Yes, only mid-issuance** | No issuance is in flight (premise `no-issuance-in-flight`) |
| Certificates turn not Ready at expiry (#8529) | Yes, an improvement | None of ours is expired |
| New metrics, `kubectl -o wide` expiry column, Go 1.27 runtime | Yes, additive | The notes list no removed or renamed metric; gate 4.2 confirms the ones our alerts use |

### 1.3 Rendered and CRD diff

`helm template` of both charts with our `helm-values.yaml`, `--kube-version 1.36.0`, 2026-12-29:

- Same object set: nothing added, nothing removed.
- Outside the CRDs: version and chart labels, five image tags (controller, cainjector, webhook, startupapicheck, and the
  solver image argument), and the unused `cert-manager-cainjector-leader-election-core` name dropped from one Role. The
  live cainjector uses only the `cert-manager-cainjector-leader-election` lease.
- `startupapicheck` is a `post-install` hook, so it does not run on an upgrade.
- CRDs: additive fields (`nameservers`, `renewalInformationSource`, `workspaceID`), one printer column, `MLDSA` in the key
  algorithm enum, and the 1-99 limit on `renewBeforePercentage`. The only served and stored version is still `v1`.

### 1.4 Blast radius

- **Served TLS does not depend on cert-manager at runtime.** Envoy reads the TLS Secrets in `network`. The upgrade does not
  rewrite them, and they have no ownerReferences, so they survive even a lost Certificate.
- **While the webhook is down** (`failurePolicy: Fail`), every create or update of a cert-manager object is refused. The
  Flux objects that apply such objects go NotReady and retry: `cert-manager-issuers`, `cert-manager-tls`, `envoy-gateway`
  and the `intel-device-plugin-operator` HelmRelease. The webhook has one replica, but its rolling update starts the new
  pod before it stops the old one (25% of 1 rounds to surge 1, unavailable 0), so no gap is expected.
- **The rollback path is not blocked by a broken webhook.** Its rules cover only the `cert-manager.io` and
  `acme.cert-manager.io` groups. HelmReleases, Deployments and CRDs do not pass through it.
- **If issuance breaks unnoticed**, certificates are not renewed. Renewal starts weeks before expiry and
  `CertificateExpiringSoon` fires 14 days before it.
- **cainjector** keeps the CA bundle in the cert-manager and Intel operator webhooks. The existing bundle stays in place
  while it restarts.

## 2. Pre-checks (read-only; stop on any failure)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git fetch -q origin 'refs/heads/renovate/*:refs/remotes/origin/renovate/*' && git fetch -q origin main
.venv/bin/python3 runbooks/plan-premises.py cert-manager-1.22.0 --require-premises   # all PASS
gh pr view 761 --json state,title -q '.state+" "+.title'      # OPEN and "... v1.22.0 )". MERGED = already applied; another target = re-plan
gh release list -R cert-manager/cert-manager -L 5             # v1.22.1 published? then stop and let the plan be refreshed
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'      # header only
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'      # header only
helm history cert-manager -n cert-manager --max 3             # newest revision "deployed" on v1.21.4; note its number for 5.3
git status --short -- kubernetes/apps/cert-manager kubernetes/bootstrap/apps/helmfile.yaml docs/infrastructure.md   # empty
kubectl get challenges.acme.cert-manager.io -A                # No resources found
```

**No renewal may fall into the run.** On 2026-12-29 the next ones were 2026-12-30 19:48Z and 2026-12-31 00:33Z.

```bash
kubectl get certificates.cert-manager.io -A -o json | python3 -c '
import json, sys, datetime as d
now = d.datetime.now(d.timezone.utc); bad = 0
for c in json.load(sys.stdin)["items"]:
    t = d.datetime.fromisoformat(c["status"]["renewalTime"].replace("Z", "+00:00"))
    m = (t - now).total_seconds() / 60
    if m < 90: bad += 1
    print(c["metadata"]["namespace"], c["spec"]["issuerRef"]["name"], "renews in %d min" % m)
print("STOP" if bad else "OK")'
```

Expect `OK`. On `STOP`, wait until that renewal is finished and all six Certificates are Ready again.

**Baseline** (public certificate hashes only, no key material):

```bash
W=/private/tmp/cert-manager-1.22.0; mkdir -p "$W"
cat > "$W/certs.sh" <<'EOF'
kubectl get secrets -A -o json | python3 -c '
import json, sys, hashlib
for s in json.load(sys.stdin)["items"]:
    if "cert-manager.io/certificate-name" in (s["metadata"].get("annotations") or {}):
        print(s["metadata"]["namespace"], s["metadata"]["name"], hashlib.sha256(s["data"]["tls.crt"].encode()).hexdigest()[:16])' | sort
EOF
bash "$W/certs.sh" > "$W/certs.pre"; wc -l < "$W/certs.pre"    # 6
kubectl get certificates.cert-manager.io,issuers.cert-manager.io,clusterissuers.cert-manager.io -A -o yaml > "$W/objects.pre.yaml"
```

`$W` contains real hostnames. Do not commit it.

**Negative control for gate 4.1.** A server-side dry run of a Certificate with a duplicate DNS name writes nothing. v1.21.4
accepts it:

```bash
cat > "$W/dup.yaml" <<'EOF'
apiVersion: cert-manager.io/v1
kind: Certificate
metadata: {name: webhook-gate, namespace: cert-manager}
spec:
  secretName: webhook-gate
  dnsNames: [a.example.test, a.example.test]
  issuerRef: {kind: ClusterIssuer, name: letsencrypt-staging}
EOF
kubectl create --dry-run=server -f "$W/dup.yaml"     # "created (server dry run)" (measured 2026-12-29)
```

## 3. Steps

### 3.1 The bump (one commit, three files)

The `sed` commands were dry-tested on macOS on scratch copies. Both chart files then had the same blob ids as PR #761.

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
F=kubernetes/apps/cert-manager/cert-manager/app/helmrelease.yaml
B=kubernetes/bootstrap/apps/helmfile.yaml
DOC=docs/infrastructure.md
grep -c 'version: v1\.21\.4$' "$F" "$B"                       # 1 and 1, else STOP
sed -i '' 's/version: v1\.21\.4$/version: v1.22.0/' "$F" "$B"
sed -i '' '/cert-manager/s/v1\.21\.3/v1.22.0/' "$DOC"
git diff --stat -- "$F" "$B" "$DOC"                           # 1 + 1 + 3 changed lines
git hash-object "$F" "$B"
#   7e9c3acd54c4d1332852fc6a776ba4e03291d461
#   6fcb5e7922b31dd5727faa065b06d701991fef2a   <- MUST match, except that another merged bump in the helmfile changes the second one
```

Expected diff:

```
helmrelease.yaml:12     -      version: v1.21.4   +      version: v1.22.0
helmfile.yaml:34        -    version: v1.21.4     +    version: v1.22.0
infrastructure.md:112, 131, 213   v1.21.3 -> v1.22.0
```

Commit, check, push (add the executing session's attribution trailer):

```bash
git commit --only "$F" "$B" "$DOC" -m "feat(cert-manager): chart v1.21.4 -> v1.22.0 (plan cert-manager-1.22.0; supersedes Renovate #761)"
git log -1 --format=%s        # must be this subject
git show --stat HEAD          # exactly these three files
BUMP=$(git rev-parse HEAD); echo "$BUMP" > "$W/bump.sha"
git push
```

Do not merge #761 by hand and do not reconcile by hand. Wait for the roll with a bounded poll:

```bash
for i in $(seq 1 40); do
  S=$(kubectl get helmrelease cert-manager -n cert-manager -o jsonpath='{.status.lastAttemptedRevision} {.status.conditions[?(@.type=="Ready")].status}')
  echo "$S"; [ "$S" = "v1.22.0 True" ] && break; sleep 15
done
```

If it is not `v1.22.0 True` after 10 minutes, go to section 5.

### 3.2 Canary issuance (second commit, only after 4.1 to 4.3 pass)

Add one name to the **staging** Certificate in namespace `cert-manager`. No Gateway and no pod uses its Secret. Changing
`dnsNames` makes cert-manager issue again. The name has two labels below the zone, so the wildcard does not cover it and
Let's Encrypt has to validate it with a new DNS-01 challenge.

```bash
C=kubernetes/apps/cert-manager/cert-manager/tls/staging.yaml
tail -1 "$C"                                                  # must be the "*.${SECRET_DOMAIN}" list entry, else STOP
kubectl get certificates.cert-manager.io -n cert-manager -o json | python3 -c '
import json, sys
print([c["status"]["revision"] for c in json.load(sys.stdin)["items"] if c["spec"]["issuerRef"]["name"] == "letsencrypt-staging"])' | tee "$W/staging-rev.pre"   # [7] on 2026-12-29
printf '    - "probe.cm-canary.${SECRET_DOMAIN}"\n' >> "$C"
git diff -- "$C"                                              # one added line
git commit --only "$C" -m "test(cert-manager): staging canary SAN to prove DNS-01 issuance on v1.22.0"
git show --stat HEAD                                          # exactly this file
git rev-parse HEAD > "$W/canary.sha"
git push
```

## 4. Verification (any FAIL: section 5, unless the gate says otherwise)

### 4.1 The new version is running and its logic is active

```bash
kubectl get deploy -n cert-manager -o custom-columns='N:.metadata.name,IMG:.spec.template.spec.containers[0].image,READY:.status.readyReplicas,UPD:.status.updatedReplicas'
#   three rows, all :v1.22.0, READY 1, UPD 1
kubectl get pods -n cert-manager -o custom-columns='P:.metadata.name,IMG:.spec.containers[0].image,R:.status.containerStatuses[0].restartCount'
#   three pods, all :v1.22.0, restarts 0
kubectl get crd clusterissuers.cert-manager.io -o jsonpath='{.spec.versions[0].schema.openAPIV3Schema.properties.spec.properties.acme.properties.renewalInformationSource.default}{"\n"}'
#   ARI (prints an empty line on v1.21.4)
kubectl create --dry-run=server -f "$W/dup.yaml"; echo "rc=$?"
#   MUST be refused by webhook.cert-manager.io with a duplicate dnsNames error, rc=1
```

CONTENTS ASSERTION: the v1.22 webhook validates requests, measured by the dry run above, compared to the section 2 baseline
where the same request was accepted. "created (server dry run)" means the old webhook still answers. A timeout or "failed
calling webhook" means that the webhook is unreachable. Repeat once after 60 s; both are then a FAIL.

### 4.2 All Certificates and metrics are intact

```bash
kubectl get certificates.cert-manager.io -A -o jsonpath='{range .items[*]}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' | grep -c -x True          # 6
kubectl get clusterissuers.cert-manager.io,issuers.cert-manager.io -A -o jsonpath='{range .items[*]}{.status.conditions[?(@.type=="Ready")].status}{"\n"}{end}' | grep -c -x True   # 3
bash "$W/certs.sh" | diff "$W/certs.pre" - && echo SAME       # SAME: nothing was reissued by the upgrade
kubectl logs -n cert-manager deploy/cert-manager | grep -ciE 'panic|forbidden'      # 0
flux get kustomizations -A | awk 'NR==1 || $5 != "True"'      # header only
flux get helmreleases -A   | awk 'NR==1 || $5 != "True"'      # header only
```

At least 3 minutes after the roll:

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19097:9090 >/dev/null 2>&1 & PF=$!; sleep 3
q() { curl -s --get localhost:19097/api/v1/query --data-urlencode "query=$1" | python3 -c 'import json,sys; r=json.load(sys.stdin)["data"]["result"]; print([x["value"][1] for x in r])'; }
q 'sum(up{namespace="cert-manager"})'                                         # ['3']
q 'count(certmanager_certificate_expiration_timestamp_seconds > time())'      # ['6']
q 'sum(certmanager_certificate_ready_status{condition="True"})'               # ['6']
q 'count(ALERTS{alertstate="firing",alertname=~"CertificateMetricsAbsent|CertificateExpiringSoon|CertificateExpiringCritical"})'   # []
kill $PF 2>/dev/null
```

An empty `[]` on one of the first three is a FAIL. Shortly after the roll, old and new pods can both have series, which
gives a value above the expected one; repeat after 5 minutes before judging.

- CONTROL: metric up — sum over the three cert-manager scrape targets, exactly 3
- CONTROL: metric certmanager_certificate_expiration_timestamp_seconds — six series with an expiry in the future
- CONTROL: metric certmanager_certificate_ready_status — six Certificates with condition True
- CONTROL: alertname CertificateMetricsAbsent — not firing

### 4.3 The gateways still serve the same certificate

```bash
D=$(kubectl -n flux-system get secret cluster-secrets -o jsonpath='{.data.SECRET_DOMAIN}' | base64 -d)
for ip in 192.168.55.103 192.168.55.104; do
  echo | openssl s_client -connect "$ip:443" -servername "x.$D" 2>/dev/null | openssl x509 -noout -enddate -checkend 864000
done     # both: a notAfter date and "Certificate will not expire"
```

### 4.4 A real Let's Encrypt issuance works (after step 3.2)

```bash
for i in $(seq 1 40); do
  R=$(kubectl get certificates.cert-manager.io -n cert-manager -o json | python3 -c '
import json, sys
for c in json.load(sys.stdin)["items"]:
    if c["spec"]["issuerRef"]["name"] == "letsencrypt-staging":
        r = [x["status"] for x in c["status"]["conditions"] if x["type"] == "Ready"][0]
        print(c["spec"]["secretName"], len(c["spec"]["dnsNames"]), c["status"]["revision"], r)')
  echo "$R"; set -- $(echo "$R"); [ "$2" = 3 ] && [ "$4" = True ] && break; sleep 15
done
S=$(echo "$R" | cut -d' ' -f1)
kubectl get secret "$S" -n cert-manager -o jsonpath='{.data.tls\.crt}' | base64 -d | openssl x509 -noout -ext subjectAltName | grep -c 'probe.cm-canary'   # 1
kubectl get challenges.acme.cert-manager.io -A                # No resources found (TXT record cleaned up)
```

CONTENTS ASSERTION: v1.22.0 completes an ACME order with a new DNS-01 challenge, measured by the new name in the issued
certificate and a revision one higher than `$W/staging-rev.pre`. The old certificate does not contain the name, so an
upgrade that cannot issue prints `0`.

`cert-manager-tls` has `wait: true` and a 5 minute timeout, so it can be NotReady for a short time while the order runs.
If the certificate is not issued after 10 minutes, find out which side failed:

```bash
kubectl get orders.acme.cert-manager.io,challenges.acme.cert-manager.io -n cert-manager
kubectl describe challenges.acme.cert-manager.io -n cert-manager | tail -20
kubectl logs -n cert-manager deploy/cert-manager --since=15m | grep -E '^E' | tail -20
```

- Let's Encrypt staging or Cloudflare returns 5xx, a timeout or a rate limit: **no rollback**. Record it as unverified, keep
  the canary in place, check again after 60 minutes, and report it. Served certificates are not at risk.
- Any other error (panic, forbidden, finalize or key error): FAIL, go to section 5.

### 4.5 Close-out

```bash
git revert --no-edit "$(cat "$W/canary.sha")" && git show --stat HEAD && git push    # one more staging issuance follows
```

Afterwards the staging Certificate is Ready with two names and `cert-manager-tls` is Ready. Close F-51417631 and F-29bdda35,
retire this file and delete `$W`. The next production renewal after the upgrade is the final proof; check its Certificate in
the next sweep.

## 5. Rollback

Upstream says to roll back to v1.21.4 or later, which is the version we come from.

### 5.1 Normal path

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
W=/private/tmp/cert-manager-1.22.0
[ -f "$W/canary.sha" ] && git revert --no-edit "$(cat "$W/canary.sha")"     # only if 3.2 was pushed and not yet reverted
git revert --no-edit "$(cat "$W/bump.sha")"
git show --stat HEAD && git push
```

This also puts the doc rows back to v1.21.3. Correct them to v1.21.4 in a follow-up.

### 5.2 CRDs

- The CRDs are part of the Helm release (`crds.enabled: true`), so the revert also returns them to v1.21.4. No separate step
  is needed.
- This is safe because the stored version is `v1` on both sides and v1.22 only adds fields. The API server drops the new
  fields when it reads an object. The only one that will exist is the `renewalInformationSource: ARI` default.
- **Never delete a cert-manager CRD and never run `helm uninstall`.** Deleting a CRD deletes every object of that kind in the
  cluster. The TLS Secrets would survive, but any Certificate whose Secret no longer matches would be issued again, and that
  can hit the Let's Encrypt limit for duplicate certificates. The `helm.sh/resource-policy: keep` annotation protects against `uninstall`, not against
  `kubectl delete crd`.
- If a CRD is missing anyway: revert as in 5.1. The Helm upgrade creates it again, and Flux re-applies the issuers and
  Certificates from git. Existing Secrets that still match are reused.

### 5.3 When Helm is stuck

The HelmRelease has `upgrade.remediation.retries: 3`, so a failed upgrade already rolls back by itself, CRDs included. The
git revert is still required, or the next change retries v1.22.0. If the release stays in `pending-upgrade` after the revert:

```bash
helm history cert-manager -n cert-manager --max 5
helm rollback cert-manager <last deployed v1.21.4 revision> -n cert-manager --wait=false    # 14 on 2026-12-29
flux reconcile helmrelease cert-manager -n cert-manager --force
```

This is the break-glass path from `docs/sops/application-update.md` section 11.

### 5.4 Confirm the rollback

```bash
kubectl get helmrelease cert-manager -n cert-manager -o jsonpath='{.status.lastAttemptedRevision} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # v1.21.4 True
kubectl get crd certificates.cert-manager.io -o jsonpath='{.metadata.labels.app\.kubernetes\.io/version}{"\n"}'    # v1.21.4
kubectl create --dry-run=server -f "$W/dup.yaml"              # accepted again = the old webhook answers
```

Then repeat 4.2 (without the `certs.pre` comparison if the canary ran) and 4.3. All six Certificates must be Ready.

## 6. Interference notes

- **Attended windows:** run this before or after other plans, never at the same time as a plan that applies cert-manager
  objects. `intel-fleet-0.37.3` does: its operator chart renders a Certificate and an Issuer through this webhook. That is
  run order only, not a conflict. Finish section 4 first.
- **Monitoring plans:** gate 4.2 reads Prometheus. If `kube-prometheus-stack-96.11.0` runs the same day, let it settle first.
- **`conflicts_with` is one-sided today.** The eight plans listed there do not name this plan. Add the reciprocal entry when
  this plan is vetted.
- **The descheduler** runs at 04:00 UTC and can move a pod during verification. Do not start section 3 between 03:50 and
  04:10 UTC.
- **v1.22.1** is tracked upstream without a date. Its known contents are fixes for DNS providers we do not use and a chart
  cleanup, so there is no reason to wait for it.
- **Side observation, not part of this plan:** the production Certificate in namespace `cert-manager` has the same names as
  the one in `network`, and no Gateway or pod uses its Secret. It may be left over from before the Envoy migration.
