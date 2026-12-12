---
plan_id: adguard-home-1.0.0           # identifier kept across the re-plan (README "Keep the plan_id when you refresh"); the TARGET is v1.0.2
component: adguard-home
pr: null                              # no open Renovate PR for the target (gh pr list --search adguard --state open, 2026-12-08: empty). Section 3 is a direct edit.
kind: image
current: "v1.0.1"
target: "v1.0.2"
update_type: patch
risk: low                             # one tag line, same config schema (35) on both sides, plain git-revert rollback, and the
                                      # previous patch on this line (v1.0.0 -> v1.0.1, PR 660) landed without incident. The one real
                                      # hazard is WHAT it is: single replica + Recreate behind 192.168.55.5, so the LAN's default
                                      # resolver has no endpoint for the restart, and the patch moves the embedded DNS proxy library.
est_duration_min: 30                  # section 2 8 + section 3 4 + Flux pickup/restart ~3 + section 4 5, then the 10 min exporter window
needs_reboot: false
exclusive: false
touches:
  namespaces: [network]
  resources:                          # every object verified to EXIST live 2026-12-08 (kubectl get)
    - helmrelease/network/adguard-home              # chart rm3l/adguard-home 0.25.0 UNCHANGED; only values.image.tag moves
    - kustomization/network/adguard-home            # the Flux Kustomization lives in ns network
    - deployment/network/adguard-home               # 1 replica, strategy Recreate, NO probes of any kind (measured)
    - service/network/adguard-home-dns              # LoadBalancer 192.168.55.5 (Cilium LB-IPAM), 53/tcp+udp - no endpoints during the restart
    - service/network/adguard-home-http             # web UI + API backend
    - httproute/network/adguard-home-http           # UI via envoy-internal; not edited
    - deployment/network/adguard-exporter           # NOT edited; consumer of the AdGuard HTTP API, read by section 4.5
    - pvc/network/adguard-home-config               # longhorn-static 15Gi RWO, PV/Volume adguard-home-config; NOT written by this plan
    - kubernetes/apps/network/internal/adguard-home/app/helmrelease.yaml
  shared:
    - dns                             # 192.168.55.5 is the DHCP-advertised primary resolver for the household LANs
    - storage/longhorn                # RWO volume detaches/re-attaches if the new pod lands on another node
    - monitoring                      # section 4.5 reads Prometheus (adguard-exporter series)
depends_on: []
conflicts_with:
  # Rebuilt 2026-12-08 from a frontmatter scan of every non-terminal plan file.
  # NOT reciprocal except coredns-1.50.5 (already names this plan): this planner may not edit other plans.
  - coredns-1.50.5                    # the other half of the DNS path (cluster side); never change both resolvers in one window
  - cilium-1.20.5                     # lists `dns`; 192.168.55.5 is a Cilium LB-IPAM/L2 address
  - talos-linux-1.14.6                # node roll reschedules this single-replica pod and its RWO volume
  - longhorn-1.13.0                   # engine/manager roll under this pod's volume; this plan's last-resort rollback is a Longhorn backup
  - external-dns-1.24.0               # same namespace, and its gates resolve names
  - flux-oci-chart-sources            # sun-attended:2026-12-13; moves the rm3l chart source and re-applies this HR
  - flux-fleet-0.63.0                 # helm-controller roll while this HR upgrades or reverts
  - flux-fleet-0.63.1
  - flux-fleet-0.64.0
  - helm-drift-detection              # patches every HR incl. this one
  - flux-reconciler-impersonation     # changes the identity helm-controller applies this HR under
security_ref: F-eeb637cb              # image finding for this component; detail stays on the DB record
capability_change: false              # same feature set, same HTTP API, same config schema (section 1.2)
rollback_class: git-revert            # no migration: LastSchemaVersion is 35 at both tags, so v1.0.1 loads a file v1.0.2 wrote
finding_refs: [F-eeb637cb]            # `policy-cli.py finding list --grep adguard` 2026-12-08: this one is the component's image finding
                                      # (accepted while v1.0.1 was the newest tag; a newer tag now exists). F-70ee557c is a generic
                                      # coverage-gap row naming adguard-exporter among many components - not this plan's.
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - v1.0.2 landed via Renovate #691 (e256faccb) + nightly Step 0 2026-12-09; live healthy; no newer stable target
window: null                          # no reboot, 30 min. Class is derived by autonomy-policy.yaml; see section 6 for the planner's note.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn.md
  - docs/sops/storage-safety.md
  - docs/sops/verification-contents-not-shape.md
premises:
  - id: live-image-is-current
    why: "Any other live tag means the bump already landed (Renovate PR + Step 0) or the pin moved; retire or re-vet instead of running section 3."
    run: kubectl get deploy adguard-home -n network -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "docker.io/adguard/adguardhome:v1.0.1"
  - id: repo-pin-is-current
    why: "Section 3's sed is anchored on this exact line; 0 or 2 matches means the edit would be a no-op or hit a second line."
    run: grep -c '"v1.0.1"' kubernetes/apps/network/internal/adguard-home/app/helmrelease.yaml
    expect_exact: "1"
  - id: strategy-is-recreate
    why: "RWO Longhorn volume; RollingUpdate would Multi-Attach-deadlock the replacement pod and extend the DNS outage."
    run: kubectl get deploy adguard-home -n network -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: volume-healthy
    why: "The config lives on this volume; do not restart its only consumer on a degraded volume."
    run: kubectl get volumes.longhorn.io adguard-home-config -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
  - id: chart-unchanged
    why: "The plan assumes chart 0.25.0 renders the explicit command and conf/work subPaths measured on 2026-12-08."
    run: kubectl get helmrelease adguard-home -n network -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "0.25.0"
  - id: dns-vip-is-held
    why: "Section 4.4 proves DNS by querying this address; if the Service does not hold it the gate measures something else."
    run: kubectl get svc adguard-home-dns -n network -o jsonpath='{.status.loadBalancer.ingress[0].ip}'
    expect_exact: "192.168.55.5"
generated: "2026-12-08"
---

# adguard-home v1.0.1 -> v1.0.2

## 1. Summary & why held

**Re-planned in place 2026-12-08.** This file was written on 2026-11-20 for the major `v0.107.80 -> v1.0.0`. That work is
already live: Renovate PR 574 (`9fd187b6b`) took the cluster to v1.0.0 and PR 660 (`9bad19744`) to v1.0.1. Measured
today: the Deployment runs `docker.io/adguard/adguardhome:v1.0.1`, the binary prints `AdGuard Home, version v1.0.1`, and
`AdGuardHome.yaml` is at `schema_version: 35`. The schema-34-to-35 migration, the removed-API analysis and the
config-file-restore rollback of the old plan no longer apply and were removed. What remains is one patch.

One line changes: `values.image.tag` in `kubernetes/apps/network/internal/adguard-home/app/helmrelease.yaml`
(`"v1.0.1"` -> `"v1.0.2"`). Chart `rm3l/adguard-home 0.25.0` does not move.

**Why it is in the PLAN lane at all.** There is no deny rule for this component in `runbooks/auto-update-policy.yaml`
and the diff is a patch. It was held because (a) `coverage.py` could not resolve the release channel for v1.0.2 and
(b) this plan file still claimed the component with a digest pinned beside the old target, which `plan-refine.py`
cannot retarget (`digest-pinned-target`). Both are resolved below. On the version evidence alone the hold is close to
a false positive; the plan stays because the component is the household resolver and deserves gates that query it.

### 1.1 The target is on the stable channel (measured 2026-12-08)

| Evidence | Reading |
|---|---|
| GitHub release `v1.0.2` | `prerelease=false`, `draft=false`, published 2026-12-07T16:07Z |
| GitHub `releases/latest` | `v1.0.2` |
| Upstream release-channel manifest (`static.adtidy.org/adguardhome/release/version.json`) | `version: v1.0.2` |
| Upstream beta-channel manifest (`.../beta/version.json`) | `v1.1.0-b.2` - a separate line, NOT the target |
| Docker Hub `adguard/adguardhome` | tag `v1.0.2` and tag `latest` carry the same index digest; `beta` and `v1.1.0-b.2` share a different one; `linux/amd64` is in the v1.0.2 index |

No digest is written in this plan on purpose: sections 2 and 4 derive the expected digest from Docker Hub at run time
and compare it with the pod's `imageID`, so a later retarget on this line stays mechanical.

**Age:** the release was under one day old at authoring. See section 6 for the soak note.

### 1.2 What the patch contains

Upstream's v1.0.2 notes list a security section (cited as `security_ref`, detail on the finding record) and two fixes:
request statistics in parallel mode on a `SERVFAIL` response, and HTTPS upstreams leaving the TLS handshake timeout
unset. No `Changed`, `Removed` or `Deprecated` section.

Checked in source between the two tags:

- `internal/configmigrate/configmigrate.go`: `const LastSchemaVersion uint = 35` at **both** `v1.0.1` and `v1.0.2`. No
  migration runs; a v1.0.1 binary accepts a config that v1.0.2 has written. This is what makes the rollback a plain
  `git revert`.
- `internal/home/config.go`: byte-identical between the tags (no config key added, removed or re-defaulted).
- `internal/home/options.go`: the four flags the chart passes (`--no-check-update`, `-c`, `-w`, `--web-addr`) exist at both tags.
- `go.mod`: `github.com/AdguardTeam/dnsproxy v0.86.0 -> v0.87.0` and `golibs v0.35.20 -> v0.35.22`. **This is the part
  that matters operationally:** the embedded DNS proxy library takes a minor bump inside a patch release. Our upstreams
  are DoH/DoT plus a per-domain plain forward, and the HTTPS-upstream timeout fix lands exactly on that path. Section
  4.4 therefore asserts answers for external, internal-forwarded, blocked, NXDOMAIN and TCP lookups - not process liveness.

Not established: the full file list of the tag-to-tag diff (the GitHub compare API was rate-limited during authoring),
so on-disk formats under `work/data/` (`stats.db`, `sessions.db`, query log) were not diffed. A patch release changing
them would be unusual and the notes say nothing of it; section 5 keeps the Longhorn backup as the fallback for that case.

### 1.3 Where the data lives (unchanged, re-measured)

- `pvc/network/adguard-home-config` (longhorn-static, 15Gi, RWO, PV = Longhorn Volume = `adguard-home-config`,
  attached, healthy). `conf/` and `work/` are subPaths of the one volume; 8.2 of 14.7 GB used (56 %).
- `conf/AdGuardHome.yaml` is PVC-authoritative (`bootstrapEnabled: false`, no ConfigMap projects it). This plan does
  not write to the PVC at all - the only copy it takes is a local read for the section 4.3 diff.
- `conf/AdGuardHome.yaml.backup.20261201_194019` exists on the PVC. It predates the v1.0.0 migration and is NOT a
  rollback source for this plan (restoring it would discard every config change since); leave it alone.
- Newest Completed Longhorn backup at authoring: 2026-12-07T23:00Z (RecurringJob `daily-backup-all-volumes`, 23:00 UTC).

### 1.4 Outage shape

`strategy: Recreate`, 1 replica, no probes: the old pod is killed, the image is pulled, the RWO volume re-attaches if
the pod changes node, the new process starts. Expect 30-90 s with **no endpoint behind 192.168.55.5**.

- Nodes do not need AdGuard to pull: Talos resolvers are `192.168.55.1, 1.1.1.1, 1.0.0.1` on all three nodes (measured).
  Cluster pods use CoreDNS.
- The Mac mini that runs the window has `192.168.55.5` first and `192.168.30.1` second (`scutil --dns`, measured), so
  `git push` for a rollback still resolves GitHub while AdGuard is down, after the resolver timeout.
- LAN clients fall back to their VLAN gateway where DHCP hands out a second resolver (no ad-blocking, no internal
  names); a network that is handed only `.5` has no DNS for the duration.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Abort the plan on any unexpected result.

```bash
# 2.0 target still right? A newer STABLE tag means: stop, refresh this plan in place.
curl -s 'https://api.github.com/repos/AdguardTeam/AdGuardHome/releases/latest' | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['tag_name'], d['prerelease'])"
# expect exactly: v1.0.2 False     (a KeyError traceback = API rate limit; retry later, do not treat as a pass)
curl -s 'https://static.adtidy.org/adguardhome/release/version.json' | python3 -c "import sys,json; print(json.load(sys.stdin)['version'])"
# expect exactly: v1.0.2

# 2.1 live state
kubectl get deploy adguard-home -n network -o jsonpath='{.spec.template.spec.containers[0].image} {.status.readyReplicas}{"\n"}'
# expect: docker.io/adguard/adguardhome:v1.0.1 1
kubectl get helmrelease adguard-home -n network -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'   # True
kubectl get kustomization adguard-home -n network -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}' # True
kubectl exec -n network deploy/adguard-home -- grep -c '^schema_version: 35$' /opt/adguardhome/conf/AdGuardHome.yaml  # expect: 1
kubectl exec -n network deploy/adguard-home -- df -h /opt/adguardhome/conf                                             # Use% < 85 (56% at authoring)

# 2.2 nodes can pull without AdGuard (no line may list 192.168.55.5)
for n in 11 12 13; do talosctl -n 192.168.55.$n get resolvers; done

# 2.3 Longhorn backup fresh (last-resort rollback source) and volume healthy
mise exec -- .venv/bin/python3 runbooks/longhorn-backup-age.py adguard-home-config --max-hours 26   # expect a line containing FRESH; note the backup= name
kubectl get volumes.longhorn.io adguard-home-config -n storage -o jsonpath='{.status.state} {.status.robustness}{"\n"}'   # attached healthy

# 2.4 nothing else in the namespace is mid-reconcile
flux get helmreleases -n network | awk 'NR==1 || $5 != "True"'     # header only
```

2.5 Write the gate scripts and record the pre-state. Both scripts were dry-run 2026-12-08 against the live v1.0.1
instance and against negative inputs; the outputs are quoted in section 4.

```bash
mkdir -p /tmp/agh-gate && chmod 700 /tmp/agh-gate
cat > /tmp/agh-gate/dnsgate.sh <<'EOF'
#!/bin/bash
# usage: dnsgate.sh <server-ip> <internal-hostname>
S="$1"; H="$2"; fail=0
q() { dig +time=3 +tries=1 "$@" 2>&1; }
ext=$(q +short @"$S" example.com A | grep -E '^[0-9]+\.' | head -1)
case "$ext" in ""|0.0.0.0|10.*|192.168.*|127.*) echo "FAIL external: '$ext'"; fail=1;; *) echo "PASS external: $ext";; esac
int=$(q +short @"$S" "$H" A | grep -E '^[0-9]+\.' | head -1)
[ "$int" = "192.168.55.103" ] && echo "PASS internal: $int" || { echo "FAIL internal: '$int' (want 192.168.55.103)"; fail=1; }
blk=$(q +short @"$S" doubleclick.net A | head -1)
[ "$blk" = "0.0.0.0" ] && echo "PASS blocked: $blk" || { echo "FAIL blocked: '$blk' (want 0.0.0.0 - filters not applied)"; fail=1; }
nx=$(q @"$S" this-name-does-not-exist-7f3a.invalid A | grep -c 'status: NXDOMAIN')
[ "$nx" = "1" ] && echo "PASS nxdomain" || { echo "FAIL nxdomain (no NXDOMAIN status)"; fail=1; }
tcp=$(q +tcp +short @"$S" example.com A | grep -E '^[0-9]+\.' | head -1)
[ -n "$tcp" ] && echo "PASS tcp: $tcp" || { echo "FAIL tcp"; fail=1; }
[ $fail = 0 ] && echo "DNSGATE_OK $S" || echo "DNSGATE_FAIL $S"
exit $fail
EOF
cat > /tmp/agh-gate/cfgdiff.py <<'EOF'
import sys, yaml
a = yaml.safe_load(open(sys.argv[1])); b = yaml.safe_load(open(sys.argv[2]))
if not isinstance(a, dict) or not isinstance(b, dict) or len(a) < 10 or len(b) < 10:
    print("CFGDIFF_ABORT unreadable-or-truncated input"); sys.exit(2)
def walk(x, y, p, out):
    if isinstance(x, dict) and isinstance(y, dict):
        for k in x:
            if k not in y: out.append(("REMOVED", p + "/" + str(k)))
            else: walk(x[k], y[k], p + "/" + str(k), out)
        for k in y:
            if k not in x: out.append(("ADDED", p + "/" + str(k)))
    elif x != y: out.append(("CHANGED", p))
out = []; walk(a, b, "", out)
bad = [o for o in out if o[0] != "ADDED"]
for kind, path in out: print(kind, path)
print("schema", a.get("schema_version"), "->", b.get("schema_version"), "top-level keys", len(a), "->", len(b))
ok = not bad and a.get("schema_version") == 35 and b.get("schema_version") == 35
print("CFGDIFF_OK" if ok else "CFGDIFF_FAIL"); sys.exit(0 if ok else 1)
EOF

# pre-state: the running image digest (rollback confirmation) and a LOCAL copy of the config (contains a password hash: never commit)
kubectl get pod -n network -l app.kubernetes.io/name=adguard-home -o jsonpath='{.items[0].status.containerStatuses[0].imageID}' > /tmp/agh-gate/old-imageid
kubectl get pod -n network -l app.kubernetes.io/name=adguard-home -o jsonpath='{.items[0].metadata.name}' > /tmp/agh-gate/old-pod
kubectl exec -n network deploy/adguard-home -- cat /opt/adguardhome/conf/AdGuardHome.yaml > /tmp/agh-gate/pre.yaml
chmod 600 /tmp/agh-gate/pre.yaml
grep -c '^schema_version: 35$' /tmp/agh-gate/pre.yaml     # GATE: 1 (0 = empty or truncated copy; do not continue)
```

2.6 Baseline - must be green BEFORE the change, otherwise a later failure cannot be attributed to the upgrade:

```bash
H=$(kubectl get httproute adguard-home-http -n network -o jsonpath='{.spec.hostnames[0]}')
bash /tmp/agh-gate/dnsgate.sh 192.168.55.5 "$H"             # expect last line: DNSGATE_OK 192.168.55.5
bash /tmp/agh-gate/dnsgate.sh 192.168.55.6 "$H" | tail -1   # NEGATIVE CONTROL, expect: DNSGATE_FAIL 192.168.55.6
```

`192.168.55.6` is an unassigned LB-pool address (no Service holds it; all five lookups time out there, measured
2026-12-08). If the control prints `DNSGATE_OK`, something now answers at `.6` and the gate proves nothing: STOP and
pick another dead address.

Filter baseline (authoring-time reading: `filters 9 enabled 9 rules 288711 user_rules 5`):

```bash
kubectl port-forward -n network svc/adguard-home-http 18053:80 >/dev/null 2>&1 & PF=$!; sleep 3
U=$(kubectl get secret adguard-home-credentials -n network -o jsonpath='{.data.admin-username}' | base64 -d)
PW=$(kubectl get secret adguard-home-credentials -n network -o jsonpath='{.data.admin-password}' | base64 -d)
curl -s -u "$U:$PW" http://127.0.0.1:18053/control/filtering/status | python3 -c "
import sys,json
d=json.load(sys.stdin); f=d.get('filters') or []
print('filters',len(f),'enabled',sum(1 for x in f if x.get('enabled')),'rules',sum(x.get('rules_count',0) for x in f if x.get('enabled')),'user_rules',len(d.get('user_rules') or []))" | tee /tmp/agh-gate/filters-pre
kill $PF 2>/dev/null
```

## 3. Steps

### 3.1 Edit, commit, push

```bash
sed -i '' 's|^      tag: "v1\.0\.1"$|      tag: "v1.0.2"|' kubernetes/apps/network/internal/adguard-home/app/helmrelease.yaml
git diff --stat kubernetes/apps/network/internal/adguard-home/app/helmrelease.yaml   # 1 file, 1 insertion, 1 deletion
```

Dry-tested 2026-12-08 on a scratch copy (BSD sed); the resulting diff is exactly:

```
59c59
<       tag: "v1.0.1"
---
>       tag: "v1.0.2"
```

```bash
printf '%s\n\n%s\n' 'fix(container): update adguard/adguardhome ( v1.0.1 -> v1.0.2 ) (plan adguard-home-1.0.0)' \
  'Patch on the 1.0 line; config schema unchanged (35). Rollback is a git revert, see the plan section 5.' > /tmp/agh-gate/msg.txt
git commit --only kubernetes/apps/network/internal/adguard-home/app/helmrelease.yaml -F /tmp/agh-gate/msg.txt
git log -1 --format=%s        # must be the subject above (shared worktree: messages can swap)
git show --stat HEAD          # exactly one file
git push
```

Flux picks the commit up via webhook; helm-controller upgrades the release; the Deployment is Recreated. No manual
`flux reconcile` unless nothing has moved after 5 minutes (then follow `docs/sops/application-update.md`).

### 3.2 Watch the restart (read-only)

```bash
kubectl get pod -n network -l app.kubernetes.io/name=adguard-home -o wide     # repeat until 1/1 Running under a NEW pod name
NEW=$(kubectl get pod -n network -l app.kubernetes.io/name=adguard-home -o jsonpath='{.items[0].metadata.name}')
[ "$NEW" != "$(cat /tmp/agh-gate/old-pod)" ] && echo "NEW_POD $NEW" || echo "STILL_OLD_POD"
kubectl logs -n network "$NEW" --tail=40
```

Abort triggers (go to section 5): `CrashLoopBackOff`, `ImagePullBackOff` for more than 3 minutes, or a line matching
`grep -iE 'fatal|panic'` in the log. The Deployment has no probes, so `1/1 Running` only means "the process has not
exited" - section 4 is what proves DNS.

## 4. Verification

Run 4.1-4.4 immediately, 4.5 ten minutes after the new pod started.

**4.1 The NEW image is what is running** (a Ready HelmRelease can describe the old generation):

```bash
WANT=$(curl -s 'https://hub.docker.com/v2/repositories/adguard/adguardhome/tags/v1.0.2' | python3 -c "import sys,json; print(json.load(sys.stdin)['digest'])")
GOT=$(kubectl get pod -n network -l app.kubernetes.io/name=adguard-home -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'); GOT=${GOT##*@}
OLD=$(cat /tmp/agh-gate/old-imageid); OLD=${OLD##*@}
echo "want=$WANT got=$GOT old=$OLD"
[ -n "$WANT" ] && [ "$GOT" = "$WANT" ] && [ "$GOT" != "$OLD" ] && echo IMAGE_OK || echo IMAGE_FAIL
kubectl exec -n network deploy/adguard-home -- /opt/adguardhome/AdGuardHome --version      # PASS: AdGuard Home, version v1.0.2
```

PASS is `IMAGE_OK` and the version line. `IMAGE_FAIL` with `got == old` means the rollout did not happen; with an
empty `want` the Hub lookup failed (not a pass - retry it); with `got` different from both, the tag was re-pushed
upstream: STOP. The comparison method was checked on the live pod: its `imageID` for v1.0.1 equals the Hub index
digest of tag `v1.0.1`, so the two sides are the same kind of digest.

**4.2 No migration happened** (the premise of the git-revert rollback):

```bash
kubectl exec -n network deploy/adguard-home -- grep -c '^schema_version: 35$' /opt/adguardhome/conf/AdGuardHome.yaml   # PASS: 1
```

`0` means v1.0.2 rewrote the file at a newer schema, contradicting section 1.2: STOP, do not `git revert` blindly (a
v1.0.1 binary exits with `unknown current schema version N` on a newer file), go to section 5 Path C.

**4.3 CONTENTS ASSERTION: every pre-upgrade config value survived the restart (upstreams, the per-domain forward to
k8s-gateway, filters, user rules, clients) - measured by a key-by-key semantic diff of the live file against the 2.5
copy, compared to the expectation "nothing changed or removed; added keys allowed; schema 35 on both sides".**

```bash
kubectl exec -n network deploy/adguard-home -- cat /opt/adguardhome/conf/AdGuardHome.yaml > /tmp/agh-gate/post.yaml; chmod 600 /tmp/agh-gate/post.yaml
.venv/bin/python3 /tmp/agh-gate/cfgdiff.py /tmp/agh-gate/pre.yaml /tmp/agh-gate/post.yaml
# PASS: last line CFGDIFF_OK
```

Dry-run results 2026-12-08 on copies of the live file: identical file -> `schema 35 -> 35 top-level keys 20 -> 20` +
`CFGDIFF_OK`; schema line changed -> `CHANGED /schema_version` + `CFGDIFF_FAIL`; one upstream address altered ->
`CHANGED /dns/upstream_dns` + `CFGDIFF_FAIL`; empty file -> `CFGDIFF_ABORT`. A `CFGDIFF_FAIL` is a stop-and-read: the
printed paths say what moved. A change under `dns/upstream_dns`, `filters`, `user_rules` or `clients` is a rollback.

**4.4 DNS through 192.168.55.5, with a negative control** (run from the Mac mini, i.e. a real LAN client):

```bash
H=$(kubectl get httproute adguard-home-http -n network -o jsonpath='{.spec.hostnames[0]}')
bash /tmp/agh-gate/dnsgate.sh 192.168.55.5 "$H"             # PASS: last line DNSGATE_OK 192.168.55.5
bash /tmp/agh-gate/dnsgate.sh 192.168.55.6 "$H" | tail -1   # control must still print DNSGATE_FAIL 192.168.55.6
```

Authoring-time PASS output against v1.0.1: external `104.20.23.154`, internal `192.168.55.103`, blocked `0.0.0.0`,
nxdomain, tcp `104.20.23.154`.

| Line | Property | Failure prints |
|---|---|---|
| external | upstream (DoH/DoT) resolution works on the new proxy library | `FAIL external: ''` (timeout / SERVFAIL) |
| internal | the per-domain forward to k8s-gateway survived; answer is the envoy-internal VIP | `FAIL internal: ''` or a public IP |
| blocked | blocklists are loaded AND applied | `FAIL blocked: '<real IP>'` |
| nxdomain | negative answers pass through, not rewritten | `FAIL nxdomain (no NXDOMAIN status)` |
| tcp | 53/tcp on the LoadBalancer | `FAIL tcp` |
| control @.6 | the script can fail at all | `DNSGATE_OK 192.168.55.6` = the gate is blind |

Filter contents and API version (compare with `/tmp/agh-gate/filters-pre`):

```bash
kubectl port-forward -n network svc/adguard-home-http 18053:80 >/dev/null 2>&1 & PF=$!; sleep 3
U=$(kubectl get secret adguard-home-credentials -n network -o jsonpath='{.data.admin-username}' | base64 -d)
PW=$(kubectl get secret adguard-home-credentials -n network -o jsonpath='{.data.admin-password}' | base64 -d)
curl -s -u "$U:$PW" http://127.0.0.1:18053/control/status | python3 -c "
import sys,json
d=json.load(sys.stdin); print('version',d.get('version'),'running',d.get('running'),'protection',d.get('protection_enabled'))"
# PASS: version v1.0.2 running True protection True   (a JSON decode traceback = login failed or API down: FAIL)
curl -s -u "$U:$PW" http://127.0.0.1:18053/control/filtering/status | python3 -c "
import sys,json
d=json.load(sys.stdin); f=d.get('filters') or []
print('filters',len(f),'enabled',sum(1 for x in f if x.get('enabled')),'rules',sum(x.get('rules_count',0) for x in f if x.get('enabled')),'user_rules',len(d.get('user_rules') or []))"
# PASS: same filters/enabled/user_rules counts as filters-pre, rules within 10% of it. rules 0 = lists present but empty: FAIL.
kill $PF 2>/dev/null
```

Web UI through the route (a floor only): `curl -s -o /dev/null -w '%{http_code}\n' "https://$H/"` -> 200 or 302.

**4.5 The API consumer still works (ten minutes after pod start).**

CONTROL: metric adguard_scrape_errors_total — `increase(...[5m])` must be exactly 0 over a window that starts after the new pod is up (an API the exporter cannot read makes it error on every cycle).
CONTROL: metric adguard_running — must be 1 AND carry label `version="v1.0.2"` (the exporter read `/control/status` from the new binary; the old label value means it is serving a stale reading).
CONTROL: metric adguard_queries — `sum()` must be non-empty and greater than 0 (the stats API returns data; a floor, not only the error ceiling).

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'increase(adguard_scrape_errors_total[5m])' 'adguard_running{version="v1.0.2"}' 'sum(adguard_queries)' 'up{job="adguard-exporter"}'; do
  curl -s --data-urlencode "query=$q" http://127.0.0.1:19090/api/v1/query | python3 -c "
import sys,json
r=json.load(sys.stdin)['data']['result']
print(sys.argv[1], '=>', r[0]['value'][1] if r else 'EMPTY_RESULT_FAIL')" "$q"
done
kill $PF 2>/dev/null
# PASS: 0 / 1 / >0 / 1.   EMPTY_RESULT_FAIL on any line is a FAIL, not a pass.
```

Authoring-time readings on v1.0.1 (all four series exist and are scraped): `0`, `1` (label `version="v1.0.1"`),
`12370414`, `1`. The exporter pod is not restarted by this plan, so its error counter also counts the restart gap
itself; that is why the window must start after the new pod is up. Persisting errors with a green 4.4 are a monitoring
regression, not a DNS outage: report it, do not roll back DNS for it without an operator call.

**4.6 Soak.** Re-run the 4.4 `dnsgate.sh` pair once after 30 minutes and confirm `kubectl get pod -n network -l
app.kubernetes.io/name=adguard-home` shows 0 restarts.

## 5. Rollback

Trigger: any abort in 3.2, `IMAGE_FAIL` with a foreign digest, `DNSGATE_FAIL` in 4.4 or 4.6, a harmful `CFGDIFF_FAIL`,
or operator call. **Never delete the PVC, PV or Longhorn Volume in any path below** (`docs/sops/storage-safety.md`).

### Path A - plain revert (the expected path; valid while 4.2 reads schema 35)

```bash
git revert --no-edit <sha-of-3.1-commit>
git log -1 --format=%s ; git show --stat HEAD          # one file, tag back to "v1.0.1"
git push
```

This costs a second 30-90 s resolver gap. Confirm the cluster is back:

```bash
GOT=$(kubectl get pod -n network -l app.kubernetes.io/name=adguard-home -o jsonpath='{.items[0].status.containerStatuses[0].imageID}')
[ "$GOT" = "$(cat /tmp/agh-gate/old-imageid)" ] && echo ROLLBACK_IMAGE_OK || echo ROLLBACK_IMAGE_FAIL
kubectl exec -n network deploy/adguard-home -- /opt/adguardhome/AdGuardHome --version      # AdGuard Home, version v1.0.1
bash /tmp/agh-gate/dnsgate.sh 192.168.55.5 "$H"                                            # DNSGATE_OK 192.168.55.5
```

then the section 4.5 controls after 10 minutes (with `version="v1.0.1"` in the `adguard_running` query).

### Path B - v1.0.2 crash-loops before serving

Same as Path A: nothing forward-only was written to the config (schema 35 on both sides), so the revert alone brings
v1.0.1 back. If v1.0.1 then also fails to start, read its log first: `unknown current schema version` -> Path C;
anything else is a pre-existing fault on the volume, not this change.

### Path C - v1.0.1 will not start on what v1.0.2 left behind (contradicts section 1.2; not expected)

Operator-led. Restore volume `adguard-home-config` from the Completed Longhorn Backup CR printed by pre-check 2.3,
following `docs/sops/backup.md` ("Restore from Backup" / "Bind Restored Volume to Application"). The static PV's
`volumeHandle` is immutable, so this is the restored-volume rebind procedure, not a one-liner, and it loses the query
log and statistics written since 23:00 UTC. The planner did not dry-run it (read-only).

While DNS is down in any path: clients with a second DHCP resolver keep resolving public names through their gateway;
moving the DHCP primary off `.5` in UniFi is an operator-only action.

## 6. Interference notes

- **A household-wide DNS gap of 30-90 s is inherent** to Recreate + one replica, once for the upgrade and once more for
  any rollback. Internal names and ad-blocking are unavailable for that time even where a fallback resolver exists.
- **Window class (planner's note, not a claim):** `capability_change: false` + `rollback_class: git-revert` +
  `risk: low` is the truthful description, and the previous patch on this line was applied the same way. The 03:30
  nightly is the quietest time for the gap. The one thing an unattended run cannot do is 4.3's judgement on a
  `CFGDIFF_FAIL`; treat that line as a failure (roll back) when nobody is present.
- **Soak:** v1.0.2 was published 2026-12-07T16:07Z. Pre-check 2.0 must still read `v1.0.2`; if a newer stable tag is
  out, refresh this plan in place (re-read its notes, re-check `LastSchemaVersion` and `go.mod`).
- **This plan can be overtaken.** If Renovate opens a PR for v1.0.2 and Step 0 lands it as a safe patch, premise
  `live-image-is-current` fails by design and the plan retires; nothing else needs doing.
- **Run it after Step 0's health gate is green**, so a DNS failure is attributable to this change and not to another
  network-namespace update from the same night.
- **Serialise with every plan in `conflicts_with`.** The ones that matter most: `coredns-1.50.5` (never both resolvers
  in one window), `cilium-1.20.5` (the `.5` VIP is a Cilium L2 address - a failure would be ambiguous), and
  `flux-oci-chart-sources` (sun-attended:2026-12-13; it re-applies this HelmRelease from a moved chart source - do not
  place this plan in that window). Only `coredns-1.50.5` names this plan back; the others need the reciprocal entry.
- The 23:00 UTC `daily-backup-all-volumes` RecurringJob must not overlap the restart (no window starts then).
- Clean up after a green 24 h: `rm -rf /tmp/agh-gate` (it holds two config copies with a password hash).
- Repo observations for the sweep (not planned around): there is no blackbox DNS probe of `192.168.55.5`, the
  Deployment has no liveness/readiness probe, and `config-backup.sops.yaml` (the DR skeleton named in the HelmRelease
  comment) predates the schema-35 migration.
