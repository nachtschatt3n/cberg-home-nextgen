---
plan_id: headlamp-0.47.0
component: headlamp
pr: 778                               # Renovate, one-line chart bump; section 3 commits the same bump plus one pinned value, Renovate then closes the PR
kind: chart
current: "0.46.0"
target: "0.47.0"
update_type: minor                    # 0.x release-line move: the minor is the breaking axis
risk: low                             # stateless single replica, no PVC, nothing depends on it; the one risky default change (RBAC) is pinned
est_duration_min: 20
needs_reboot: false
touches:
  namespaces: [monitoring]
  resources:
    - helmrelease/headlamp
    - deployment/headlamp             # one pod roll (RollingUpdate, no volume to contend for)
    - clusterrolebinding/headlamp-admin   # labels only; roleRef and subject must not change
    - configmap/headlamp-plugin-config    # labels only
    - service/headlamp                # labels only
  shared: [authentik, monitoring]     # both READ only: V6 goes through the forward-auth outpost; V5 and the CONTROL metrics read Prometheus
depends_on: []
conflicts_with:
  - helm-drift-detection              # why: edits the same helmrelease/headlamp, and its P1 gate asserts that NO Helm upgrade happens
exclusive: false
security_ref: F-dde71fc7              # detail lives in the findings DB only
capability_change: false              # same admin UI, same route, same auth, same RBAC (binding pinned); see 1.4 for the one unused endpoint that turns off
rollback_class: git-revert
finding_refs: [F-dde71fc7, F-dd620d71]
status: vetted
review: ready-for-go@2026-12-24   # plan-reviewer 2026-12-24: one blocking gate (V3), replaced verbatim; 6/6 premises PASS
window: "nightly:2026-12-27"   # 12-26 = absenty, alone
premises:
  - id: headlamp-live-chart
    why: >-
      The plan bumps FROM 0.46.0. If this reads 0.47.0 the PR landed by another route: do not re-run the bump, see section 6
      (the clusterRoleBinding pin would still be missing).
    run: kubectl get helmrelease headlamp -n monitoring -o jsonpath='{.status.history[0].chartVersion}'
    expect_exact: "0.46.0"
  - id: headlamp-hr-ready
    why: >-
      A HelmRelease that is not Ready beforehand makes a failure afterwards unattributable.
    run: kubectl get helmrelease headlamp -n monitoring -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: headlamp-image-follows-chart
    why: >-
      No image.tag is set, so the chart version moves the image. Any other tag means someone pinned it and the plan is incomplete.
    run: kubectl get deploy headlamp -n monitoring -o jsonpath='{.spec.template.spec.containers[?(@.name=="headlamp")].image}'
    expect_exact: "ghcr.io/headlamp-k8s/headlamp:v0.46.0"
  - id: headlamp-binding-target
    why: >-
      Section 3 pins the binding to what is live today. A different role or subject means someone narrowed it on purpose, and
      the pin would widen it again.
    run: kubectl get clusterrolebinding headlamp-admin -o jsonpath='{.roleRef.name} {.subjects[*].namespace}/{.subjects[*].name}'
    expect_exact: "cluster-admin monitoring/headlamp"
  - id: headlamp-binding-helm-owned
    why: >-
      Helm must own the binding, otherwise the upgrade fails on an ownership conflict.
    run: kubectl get clusterrolebinding headlamp-admin -o jsonpath='{.metadata.annotations.meta\.helm\.sh/release-name}'
    expect_exact: "headlamp"
  - id: headlamp-no-binding-value-in-git
    why: >-
      The pin is not in git yet. A count other than 0 means the values changed since this plan was written; re-read section 3.
    run: grep -c 'clusterRoleBinding' kubernetes/apps/monitoring/headlamp/app/helmrelease.yaml
    expect_exact: "0"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/headlamp-token.md
  - docs/sops/gateway-api-httproute.md
generated: "2026-12-23"
---

# headlamp chart 0.46.0 -> 0.47.0

## 1. Summary & why held

Chart and app share one version, and we set no `image.tag`, so this moves the image from `v0.46.0` to `v0.47.0`. It is held
because at major 0 the minor is the breaking axis. That hold is justified here: 0.47.0 has a "Backward compatibility" section
with ten entries, and the chart changes an RBAC default that the app release notes list only under Security.

Evidence, read 2026-12-23: both charts pulled and rendered with our values, the full chart diff, the `v0.47.0` release notes, and
the `v0.47.0` backend source. `v0.47.0` (app) was published 2026-12-21T23:10Z, the chart 2026-12-22T00:01Z.

### 1.1 RBAC: the change that matters

`clusterRoleBinding.create` changed its default from `true` to `null`. `null` creates no binding on a fresh install; on an
in-place upgrade the chart looks the live binding up and keeps it. Our values do not set the key, so we inherit this.

The binding `headlamp-admin` (ServiceAccount `monitoring/headlamp` to `cluster-admin`, accepted as AR-008) is what gives the
tokens from `docs/sops/headlamp-token.md` their rights. Without it the UI loads, login works, and every resource list is forbidden.

| Render of 0.47.0 | Binding present |
|---|---|
| Our current values, offline (`helm template`) | **no** |
| Our current values, `--is-upgrade --dry-run=server` (live lookup, as helm-controller does) | yes, same role and subject |
| With `clusterRoleBinding.create: true`, offline and server-side | yes, both renders identical |

So a plain merge of PR #778 should keep access today, but a rebuild or uninstall/reinstall from git would silently lose it, and
any offline render shows the binding being deleted. Section 3 therefore pins `create: true`. This keeps today's rights; it does not
widen them. On chart 0.46.0 the pin renders byte-identical output, so it is also safe under rollback.

Whether headlamp should stay cluster-admin at all is AR-008's question, not this plan's.

### 1.2 Login and Authentik

- We use no OIDC in headlamp (`oidc.*` empty). Authentik protects the route from outside, through the Envoy SecurityPolicy
  `headlamp-forward-auth`; neither it nor the HTTPRoutes come from the chart, and neither changes.
- After Authentik, the user pastes a ServiceAccount token. In `v0.47.0`, `ParseClusterAndTokenWithBaseURL` still reads the Bearer
  header first and the cluster cookie second. Users may have to paste a token again after the roll.
- The new "non-Bearer authorization is rejected" rule applies to Helm endpoints. `enableHelm` is off here.
- `config.unsafeUseServiceAccountToken` stays `false` in both charts, so a request without a token must stay 401 (V4 checks it).

### 1.3 Read-only root filesystem and tighter security context

Both containers get `readOnlyRootFilesystem: true`, `allowPrivilegeEscalation: false`, all capabilities dropped and seccomp
`RuntimeDefault`. The chart adds an emptyDir at `/tmp` for each, plus XDG paths under `/tmp` for the main container. The plugin
installer already writes only to `/tmp` (npm cache and config) and `/headlamp/plugins` (emptyDir). Container args are unchanged.
This was checked by render and by reading the script, NOT by running the image; V3 is the real test.

### 1.4 Other listed breaking changes: none apply

| Upstream item | Here |
|---|---|
| Legacy Cluster Inventory settings (chart now fails on them) | not set; the render succeeds |
| Helm limits, per-user repositories, registered charts only (3 items) | `enableHelm` is off |
| Managed kubeconfig path overlap | in-cluster only, no kubeconfig file |
| Shared dynamic cluster restrictions | `enableDynamicClusters: false` |
| Node drain uses evictions, skips emptyDir and mirror pods (2 items) | behaviour of a manual UI button; the token's role covers `pods/eviction` |
| JSON management requests capped at 1 MiB | no such client |
| Headlamp's own service proxy now follows `enableHelm`, so it turns off (chart README) | no `serviceproxy` call in the three plugins we install or in the shipped prometheus plugin, which uses the Kubernetes API proxy path instead (V5) |

### 1.5 Moving parts that are not pinned

The plugin container runs `pluginctl@latest` and installs three plugins from Artifact Hub at every pod start. pluginctl 0.2.0 came
out after the running pod started, so this roll also changes pluginctl, and **a rollback does not undo that**. A plugin failure is
therefore not automatically a 0.47.0 failure; V3 says how to tell.

## 2. Pre-checks

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py headlamp-0.47.0 --require-premises      # all PASS

# PR still targets 0.47.0. "0.47.1" or similar: stop, the plan needs a re-read.
gh pr view 778 --json title,state -q '.state+" "+.title'

# Baseline. The same function is used in section 4. It must be green on 0.46.0 before you change anything.
cat > /tmp/headlamp-probe.sh <<'EOF'
#!/bin/bash
# Prints one line per property; exits 1 if any is wrong.
kubectl port-forward -n monitoring svc/headlamp 14466:80 >/dev/null 2>&1 & PF=$!
trap 'kill $PF 2>/dev/null' EXIT
sleep 4
B=http://127.0.0.1:14466; RC=0
TOKEN=$(kubectl create token headlamp -n monitoring --duration=10m)
want=$(kubectl get nodes -o name | wc -l | tr -d ' ')
got=$(curl -s -m 15 -H "Authorization: Bearer $TOKEN" $B/clusters/main/api/v1/nodes | python3 -c 'import sys,json; print(len(json.load(sys.stdin).get("items") or []))' 2>/dev/null)
[ -n "$got" ] && [ "$want" -gt 0 ] && [ "$got" = "$want" ] && echo "OK   nodes-with-token $got" || { echo "FAIL nodes-with-token got=$got want=$want"; RC=1; }
anon=$(curl -s -m 15 -o /dev/null -w '%{http_code}' $B/clusters/main/api/v1/nodes)
[ "$anon" = 401 ] && echo "OK   nodes-without-token 401" || { echo "FAIL nodes-without-token $anon"; RC=1; }
plugins=$(curl -s -m 15 $B/plugins)
for p in headlamp_flux headlamp_cert-manager headlamp_ai_assistant static-plugins/prometheus; do
  case "$plugins" in *"$p"*) echo "OK   plugin $p";; *) echo "FAIL plugin $p"; RC=1;; esac
done
prom=$(curl -s -m 15 -H "Authorization: Bearer $TOKEN" "$B/clusters/main/api/v1/namespaces/monitoring/services/http:kube-prometheus-stack-prometheus:9090/proxy/-/healthy")
case "$prom" in *Healthy*) echo "OK   prometheus-through-headlamp";; *) echo "FAIL prometheus-through-headlamp: ${prom:0:120}"; RC=1;; esac
exit $RC
EOF
bash /tmp/headlamp-probe.sh; echo "exit=$?"        # expect 7 OK lines, exit=0
```

If the probe is not green on 0.46.0, stop: the gate cannot judge the upgrade. Measured 2026-12-23 on 0.46.0 without a token:
nodes returns 401, and `/plugins` lists all four plugins. The token lines were not run while planning (cluster was read-only).

## 3. Steps

1. Bump the chart and pin the binding, in one edit:

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
git pull --ff-only
F=kubernetes/apps/monitoring/headlamp/app/helmrelease.yaml
python3 - "$F" <<'EOF'
import sys
p = sys.argv[1]; t = open(p).read()
v = "      version: 0.46.0\n"
sa = "    serviceAccount:\n      create: false\n      name: headlamp\n"
pin = """
    # Pinned: chart 0.47.0 changed the default from true to null, which only
    # keeps the binding on an in-place upgrade (live lookup). A fresh install
    # or an offline render would drop it, and SA tokens would lose all access.
    clusterRoleBinding:
      create: true
"""
assert t.count(v) == 1 and t.count(sa) == 1, "file changed since planning"
open(p, "w").write(t.replace(v, "      version: 0.47.0\n").replace(sa, sa + pin))
EOF
git diff -- "$F"
```

   Expected diff, nothing else:

   ```diff
   -      version: 0.46.0
   +      version: 0.47.0
   @@
          name: headlamp
    
   +    # Pinned: chart 0.47.0 changed the default from true to null, which only
   +    # keeps the binding on an in-place upgrade (live lookup). A fresh install
   +    # or an offline render would drop it, and SA tokens would lose all access.
   +    clusterRoleBinding:
   +      create: true
   +
        config:
   ```

2. Commit and push:

   ```bash
   F=kubernetes/apps/monitoring/headlamp/app/helmrelease.yaml
   git commit --only "$F" -m "feat(headlamp): chart 0.46.0 -> 0.47.0, pin clusterRoleBinding (plan headlamp-0.47.0)"
   git log -1 --format=%s && git show --stat HEAD      # subject and the single file must be yours
   BUMP_SHA=$(git rev-parse HEAD); echo "$BUMP_SHA"    # record it for section 5
   git push
   ```

3. The GitHub webhook starts the reconcile. Wait for the new chart, not just for a finished rollout (a rollout check alone
   passes on the old generation):

   ```bash
   for i in $(seq 1 40); do
     V=$(kubectl get helmrelease headlamp -n monitoring -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}')
     echo "$V"; [ "$V" = "0.47.0 deployed" ] && break; sleep 15
   done
   [ "$V" = "0.47.0 deployed" ] || echo "NOT APPLIED: go to section 5"
   ```

Renovate closes PR #778 once `main` carries 0.47.0. Do not also merge it.

## 4. Verification

```bash
# V1 release and image
kubectl get helmrelease headlamp -n monitoring -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.history[0].chartVersion}{"\n"}'
#   expect: True 0.47.0        a failed or rolled-back upgrade prints False or 0.46.0
kubectl rollout status deploy/headlamp -n monitoring --timeout=180s
kubectl get deploy headlamp -n monitoring -o jsonpath='{.spec.template.spec.containers[?(@.name=="headlamp")].image}{"\n"}'
#   expect: ghcr.io/headlamp-k8s/headlamp:v0.47.0

# V2 RBAC unchanged
kubectl get clusterrolebinding headlamp-admin -o jsonpath='{.roleRef.name} {.subjects[*].namespace}/{.subjects[*].name}{"\n"}'
#   expect: cluster-admin monitoring/headlamp      a dropped binding prints NotFound

# V3 plugins installed under the read-only root filesystem, read from the NEW pod only (waits up to 5 minutes)
want='"total":3,"failed":0,"skipped":0,"successful":3'; R=FAIL
for i in $(seq 1 30); do
  POD=$(kubectl get pods -n monitoring -l app.kubernetes.io/instance=headlamp,app.kubernetes.io/name=headlamp -o json | python3 -c '
import sys, json
for p in json.load(sys.stdin)["items"]:
    img = {c["name"]: c["image"] for c in p["spec"]["containers"]}
    if not p["metadata"].get("deletionTimestamp") and img.get("headlamp", "").endswith(":v0.47.0"):
        print(p["metadata"]["name"]); break')
  [ -n "$POD" ] && kubectl logs -n monitoring "$POD" -c headlamp-plugin | grep -F 'Bulk installation completed' | tail -1 | grep -qF "$want" && { R=OK; break; }
  sleep 10
done
echo "$R plugins-installed pod=${POD:-none}"
#   expect: OK plugins-installed pod=<new pod>.   FAIL = not installed, or no 0.47.0 pod.
#   Dry-run 2026-12-24 on the live 0.46.0 pod: tag v0.46.0 printed OK, tag v0.47.0 printed FAIL pod=none.
# ONLY on FAIL, to find the cause (a diagnostic, not a gate; empty output proves nothing):
[ "$R" = OK ] || kubectl logs -n monitoring "${POD:-deploy/headlamp}" --all-containers | grep -i -E 'EROFS|EACCES|read-only file system|permission denied|npm error|Installation failed|"failed":[1-9]'

# V4 + V5 real requests through headlamp
bash /tmp/headlamp-probe.sh; echo "exit=$?"
#   expect: 7 OK lines, exit=0

# V6 route still behind Authentik
H=$(kubectl get httproute headlamp -n monitoring -o jsonpath='{.spec.hostnames[0]}')
curl -sk -o /dev/null -w '%{http_code} %{redirect_url}\n' "https://$H/" | cut -c1-60
#   expect: 302 to the Authentik authorize URL. 200 = auth is bypassed; 5xx = outpost or route broken.
#   This is answered by Authentik before headlamp is reached: it proves the gate, not headlamp.
```

CONTENTS ASSERTION: a headlamp ServiceAccount token still reads the cluster through headlamp, measured by the probe's
`nodes-with-token` line, compared to the node count from `kubectl get nodes`. A lost binding gives 0 while the pod stays Ready.

CONTENTS ASSERTION: a request without a token is still refused, measured by the probe's `nodes-without-token` line, compared to the
401 baseline. A 200 would mean the ServiceAccount's own rights are open to anyone past Authentik.

After 5 minutes, both of these in Prometheus:

CONTROL: metric kube_deployment_status_replicas_available — `{namespace="monitoring",deployment="headlamp"}` equals 1; empty or 0 is a FAIL
CONTROL: metric kube_pod_container_status_restarts_total — `{namespace="monitoring",pod=~"headlamp-.*"}` returns two series (headlamp, headlamp-plugin) for the new pod, both 0; empty is a FAIL

**Reading a V3 failure.** If V3 prints FAIL, read the diagnostic output. `EROFS`, `EACCES` or `read-only file system` is
caused by this change: roll back. If the diagnostic is empty, the cause is unknown: read the full `headlamp-plugin` log
before deciding. A network, npm or
Artifact Hub error is not: rolling back would hit the same error. In that case leave 0.47.0 in place if
everything except the plugin lines passes, look again after 10 minutes, and report any plugin that is still missing.

Close-out: delete this file in the closing commit. The next sweep re-reads the image; confirm there that F-dde71fc7 is resolved
instead of closing it from the release notes.

## 5. Rollback

Trigger: V1, V2 or V6 fails, or any probe line other than `plugin ...` fails, or V3 fails with a filesystem error. No data is involved (no PVC, no migration).

```bash
BUMP_SHA=<sha recorded in section 3 step 2>
git revert --no-edit "$BUMP_SHA"       # the sha recorded in section 3 step 2
git show --stat HEAD                   # only helmrelease.yaml
git push
for i in $(seq 1 40); do
  V=$(kubectl get helmrelease headlamp -n monitoring -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}')
  echo "$V"; [ "$V" = "0.46.0 deployed" ] && break; sleep 15
done
kubectl rollout status deploy/headlamp -n monitoring --timeout=180s
bash /tmp/headlamp-probe.sh; echo "exit=$?"
```

- Chart 0.46.0 creates the binding by default, so the revert restores access even if 0.47.0 removed it.
- Flux may already have rolled Helm back by itself (`upgrade.remediation.retries: 3`). Revert in git anyway, or it retries.
- The revert does not bring back the older pluginctl (1.5). Only the plugin lines may stay red after a rollback.
- If headlamp stays down, nothing else is affected; use `kubectl`.

## 6. Interference notes

- One pod restarts. No HelmRelease or workload depends on headlamp.
- `helm-drift-detection` edits the same HelmRelease and asserts that no Helm upgrade happens, hence the conflict.
- Run order only, not conflicts: after any Authentik change in the same window has settled (V6), and not while Prometheus is
  restarting (V5 and the CONTROL metrics read it).
- **PR #778 and auto-update.** `auto-update.py` does not know the 0.x rule and does not check for plans. As of 2026-12-23 it would
  still not merge #778: the 48 h cooldown ended 2026-12-24T02:38:45Z, so since then only a hold is left. The policy rule `*headlamp*` (added
  2026-12-24, max patch) is that hold. The release-notes gate alone would not do: it cannot read the notes, because it resolves the project to a GitHub repo that does not exist, and headlamp has 2 of the 3 clean
  unattended updates that would excuse that. One more recorded headlamp success opens the path.
- **If #778 landed first**, the premise `headlamp-live-chart` fails. Do not repeat the bump: run section 4, then commit only the
  `clusterRoleBinding` pin from section 3. The pin is a no-op on the live objects at that point.
