---
plan_id: otbr-0.4.0
component: otbr
pr: null                              # No Renovate PR: this is the FIX-FORWARD for the env pins, not a bump.
                                      # History: v0.3.0 -> v0.4.0 landed alone as #357 (668f56c9, 2026-10-16) without
                                      # the pins; v0.4.0 -> v0.5.0 landed as #627 (bf7e6e8e8, merged 2026-12-01 by the
                                      # operator), also without them. plan_id kept on purpose (plans/README.md: target
                                      # is authoritative; finding F-f6b592f2 joins on this id).
kind: image
current: "v0.5.0"                     # RE-PLANNED 2026-12-02. Git + live Deployment spec: ghcr.io/ownbee/hass-otbr-docker:v0.5.0
                                      # (index sha256:2f927f06f803c5dd16f97f8aad752c53d92e2c3b1de90fe4273f278fc6cc8206, HEAD
                                      # on ghcr.io 2026-12-02). BUT replicas 0 since 371bac303 (2026-10-30, dead RCP): no pod.
target: "v0.5.0"                      # SAME image. Only four env vars change (section 1). Ships no new binary.
update_type: config                   # env pins on an already-deployed tag
risk: medium                          # Not from the diff (4 env lines) but from the surface: one Recreate roll of a
                                      # privileged hostNetwork Thread Border Router that rewrites the NODE's iptables;
                                      # NAT64=1 now also drives v0.5.0's stricter (set -e) configure step (section 1.2).
                                      # Our BR is not load-bearing: the mesh runs on the Apple/IKEA BRs.
est_duration_min: 30                  # 8 pre-checks/baseline + 3 commit/push + 4 Recreate roll + 10 gates/soak + 5 buffer
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/otbr                # 4 env vars added -- the ONLY git change
    - deployment/otbr                 # one Recreate roll (strategy verified live 2026-12-02: Recreate)
    - pvc/otbr-data                   # NOT edited. Volume pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d holds /data/thread
                                      #   (dataset); migrate_otbr_settings.py runs against it on EVERY start (1.3)
    - service/otbr                    # not edited
    - httproute/otbr                  # not edited (envoy-internal)
  shared:
    - thread-mesh                     # our BR leaves/rejoins the Thread network for ~2 min
    - host-netfilter/k8s-nuc14-03     # privileged hostNetwork pod rewrites the NODE's iptables/ip6tables
                                      #   (ingress filter chain, NAT64 MASQUERADE + mangle mark) on start/stop
    - lan-exposure/k8s-nuc14-03:8080  # OTBR_WEB=1 starts otbr-web on the node IP, port 8080, all interfaces,
                                      #   LAN-only, NOT routed through the Gateway (as under v0.3.0)
    - home-assistant/otbr-integration # HA config entry otbr -> http://192.168.55.13:8081 (node IP); gate 4.5 uses the HA pod
    - matter-server                   # same node, hostNetwork; NAT64/route changes are visible to it; 0 Matter nodes
    - device/slzb-06p7-thread-192.168.33.238   # spinel-over-TCP RCP; FLOW_CONTROL=1 changes the RCP URL
    - storage/longhorn                # otbr-data detach/attach on Recreate (same node)
    - monitoring                      # gate 4.8 reads kube-state-metrics through Prometheus
    - host/k8s-nuc14-03
depends_on:
  - otbr-thread-rcp-recovery          # HARD (added 2026-12-02, the repo correction otbr-0.5.0 section 6 asked for).
                                      #   otbr is at replicas 0 with a dead RCP; this plan needs a running, proven-stable
                                      #   pod as its regression baseline. Premise otbr-available fails until then.
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - app-template-5.4.0                # (a) same HelmRelease/file: B3 bumps helmrelease/otbr chart 5.3.0 -> 5.4.0
  - longhorn-1.13.0                   # (a)+(c) same volume otbr-data; Recreate shifts longhorn gates 2.5/4.3/4.7 detached count
  - longhorn-priority-class-critical  # (a) rolls deployment/otbr + attaches otbr-data; (c) its 3.5/4 detached-count gates break
  - otbr-thread-rcp-recovery          # (a) same HR/Deployment/PVC; (d) hard depends_on with >=24h soak (pre-check 2.2) spans windows
  - talos-linux-1.14.6                # (b) reboots k8s-nuc14-03 (pinned node), etcd/CNI/storage; flushes host netfilter (gates 2.5/4.x)
  - flux-oci-chart-sources            # (b) Stage 6 rolls longhorn-manager under otbr-data (HR chart source NOT touched: Stage 7 parked)
  - helm-drift-detection              # (a) patches helmrelease/otbr; (c) its 3.0.0 steps 6/8 "no Helm upgrade after patch" gate
  - flux-reconciler-impersonation     # (b) Stage C swaps flux apply identity for home-automation; (c) "not-Ready == 0" gate
  - etcd-timeouts-5000-500            # (b) restarts etcd/apiserver per node, machine-config on k8s-nuc14-03 (otbr's node)
exclusive: false
security_ref: null                    # not security-driven by a version. NOTE for the operator: the open ingress
                                      # filter is a posture regression on this host; the register records for this
                                      # image stay on F-d2d378c8 / F-894245ce (detail on the records only).
capability_change: false              # restores the v0.3.0 behaviour (measured 2026-10-14): ingress filter, NAT64,
                                      # web UI, hardware flow control. Nothing new is enabled relative to what ran
                                      # before 2026-10-16.
rollback_class: git-revert            # section 5.1: revert the pin commit. Nothing forward-only beyond the
                                      # settings file, which has an explicit procedure (section 5.2)
autonomy_override: human-gated        # operator 2026-10-23: human-gated. It restarts the Thread BR and changes
                                      # host firewall behaviour; a GO is required even though the diff is 4 lines
finding_refs: [F-f6b592f2]            # still open (status new) 2026-12-02; filed 2026-10-23 for the missed pins
status: blocked   # 2026-12-14 final scheduler: BLOCKED: depends_on otbr-thread-rcp-recovery (vetted, slotted sun-attended:2027-01-03); needs otbr 1/1 on v0.5.0 for >=24h, then fix gates 4.7 (non-zero control, WARNING path), 4.5/2.7 (elided browse cmd), 2.6 (awk $4) and re-review
window: null   # 2026-12-14: blocked, no window
premises:
  - id: live-image-is-v0.5.0
    why: >-
      Re-planned 2026-12-02 onto v0.5.0 (#627). The Deployment SPEC is read, not the pod, because
      there is no pod while replicas is 0. If the tag moved (v0.6.0, or a revert of #627) the
      upstream env-test analysis in section 1 must be redone.
    run: kubectl get deploy -n home-automation otbr -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/ownbee/hass-otbr-docker:v0.5.0"
  - id: pins-still-absent
    why: >-
      The edit adds FIREWALL/NAT64/FLOW_CONTROL/OTBR_WEB. If any is already set the edit would
      duplicate a key -- re-plan.
    run: kubectl get deploy -n home-automation otbr -o jsonpath='{.spec.template.spec.containers[0].env[*].name}'
    expect_matches: '^(?!.*\b(FIREWALL|NAT64|FLOW_CONTROL|OTBR_WEB)\b).*NETWORK_DEVICE.*$'
  - id: rcp-is-wired-unit
    why: >-
      The deployment comment says scale to 0 if NETWORK_DEVICE moves to a WiFi unit; then this is the wrong job.
    run: kubectl get deploy -n home-automation otbr -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="NETWORK_DEVICE")].value}'
    expect_exact: "192.168.33.238:6638"
  - id: hr-ready
    why: A reconcile already failing would make gate 4.1 unattributable.
    run: kubectl get helmrelease -n home-automation otbr -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: otbr-available
    why: >-
      depends_on otbr-thread-rcp-recovery. The section 2 baseline is read from the running pod.
      Today (replicas 0) availableReplicas is absent and this prints NOTHING -- that is the intended,
      honest failure until the recovery plan has scaled otbr back to 1 on a working RCP. Do not
      "fix" it by reading spec.replicas.
    run: kubectl get deploy -n home-automation otbr -o jsonpath='{.status.availableReplicas}'
    expect_exact: "1"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/home-assistant-updates.md
  - docs/sops/longhorn.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-10-14"
revised: "2026-12-02"
---

# otbr fix-forward: restore the four inverted env pins (now on v0.5.0)

## 1. Summary & why held

**Re-plan 2026-12-02 (why the premises printed nothing).** plan-refine flagged
`live-image-is-v0.4.0` and `otbr-available` on 2026-11-26 because both read the running pod, and
there has been **no pod since 2026-10-30**: `371bac303` scaled `deployment/otbr` to `replicas: 0`
after the SLZB-06P7's CC2652P7 stopped answering Spinel (ownership: `otbr-thread-rcp-recovery`,
findings F-16d94a1b / F-6b96ab0c). Not a rename and not a namespace move: Deployment, HR, Service,
HTTPRoute and PVC all exist in `home-automation`. Separately, the image moved under the plan:
Renovate #589 and #614 auto-merged and were reverted, then **#627 was merged 2026-12-01
(`bf7e6e8e8`) and stayed**, so git and the Deployment spec now carry `v0.5.0` (index
`sha256:2f927f06...`). The v0.4.0 digest premise can never pass again.

**Not superseded by `otbr-0.5.0`.** That plan is the version bump and deliberately asserts the
firewall/NAT64/web/flow-control posture is EQUAL before and after; it never adds the pins. The pin
regression (F-f6b592f2) is unchanged on v0.5.0, so this plan keeps its job and its id and moves its
base from v0.4.0 to v0.5.0.

**Why the pins are still needed on v0.5.0 (primary source, read 2026-12-02 from
`ownbee/hass-otbr-docker` at tag `v0.5.0` via the GitHub contents API):**

| Var | v0.5.0 test | Effect when unset | v0.3.0 behaviour to restore |
|---|---|---|---|
| `FIREWALL` | `rootfs/etc/s6-overlay/s6-rc.d/otbr-agent/run:84` `[ x"${FIREWALL}" = x"1" ]` | ingress filter chain holds only `-j ACCEPT` (0 unicast-DROP, 0 `match-set` rules; measured on v0.4.0 2026-10-23) | 2 unicast-DROP + 2 `match-set` rules |
| `NAT64` | `otbr-agent/run:100` and `scripts/otbr-agent-configure.sh:28` `= x"1"` | `nat64 state` Disabled/Disabled, upstream DNS Disabled, 0 `mark 0x1001` MASQUERADE | PrefixManager `Idle`, 1 MASQUERADE rule, upstream DNS enabled |
| `OTBR_WEB` | `scripts/enable-check.sh:49` `if [ -n "${OTBR_WEB}" ]` | otbr-web never started; `:8080` refused (curl `000`) | otbr-web up, :8080 -> 200 |
| `FLOW_CONTROL` | `otbr-agent/run:45` `= x"1"` else `&uart-init-deassert` | agent URL ends `&uart-init-deassert` | `...&uart-flow-control` (what v0.3.0 ran, 2026-10-14) |

Line numbers match the v0.4.0 analysis exactly; the v0.5.0 release note says "No environment
variables were added or removed" and `otbr-0.5.0` section 1.1 confirms `otbr-agent/run` and
`enable-check.sh` are byte-unchanged from v0.4.0. `otbr-web/run` defaults `${OTBR_WEB:-1}`, which
misleads a reader of that file alone: the service is never started without the env var.

**Why held / human-gated.** Operator decision 2026-10-23: human-gated (restarts the Thread BR,
alters host firewall behaviour on a shared node). Blocked today by `depends_on:
otbr-thread-rcp-recovery`: there is nothing to pin onto until the RCP answers and otbr runs again.
**OPERATOR DECISION AT THE GO: OTBR_WEB=1 exposes the otbr web UI on node-ip:8080 to the LAN**
(not behind the Gateway or Authentik), exactly as before 2026-10-16. Confirm or drop that pin; if
dropped, delete gate 4.4 and the `lan-exposure` touch.

### 1.1 What changed in v0.5.0 that matters to THIS plan

- **Stricter configure step.** `otbr-agent-configure.sh` gained `set -e`; every `ot-ctl` call goes
  through `otctl()`, which prints `ERROR: ot-ctl <args> failed: ...` and aborts the oneshot on a
  non-zero exit (or `WARNING: ...` when the CLI answers without `Done`). With `NAT64=1` the configure
  step now runs the NAT64 enable calls under that regime, so a NAT64 call that fails no longer
  passes silently: otbr-web and rest-discovery depend on the oneshot. Gate 4.7 greps for it.
- **Logs.** otbr-agent lines no longer carry an uptime prefix; use `kubectl logs --timestamps`.
- **OT stable v2026.10.0.** Routes to external networks announced by other BRs (Apple/IKEA) are no
  longer added to the host. Independent of the pins; it means the route count on `k8s-nuc14-03` is
  not a usable gate here (the recovery / 0.5.0 plans own that comparison).

### 1.2 Settings migration (re-runs on this roll)

`migrate_otbr_settings.py` (unchanged in v0.5.0) runs before otbr-agent on every start and gets
`--flow-control` from `FLOW_CONTROL` (`otbr-agent/run:133`). On 2026-10-16 it left
`0_124b002d12c333.data` intact; `0_0-tmp.data` (32 B) is a v0.4.0 migration artefact, not a second
identity. Gate 4.3 compares against a baseline captured immediately before. Dataset recovery is 5.2.

### 1.3 State this plan expects (after otbr-thread-rcp-recovery)

One pod `otbr-*` on `k8s-nuc14-03`, spec image `v0.5.0`, Ready, restarts stable, state
router/leader/child. Reference identity from 2026-10-23 (the 2.3 baseline is the authority, not
these): ext PAN `1391992999084adf`, network `MyHome900239170`, ba-id
`a46bcba497701adf204feb4fecd663a9`. If the recovery re-formed or re-joined a different network,
the identity gates compare against 2.3 only.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Baseline files hold the Thread network key: keep them in a
mode-700 dir outside the repo and delete after the soak (5.3).

```bash
cd /Users/mu/code/cberg-home-nextgen

# 2.1 premises (fail closed). otbr-available FAILS until otbr-thread-rcp-recovery has executed.
.venv/bin/python3 runbooks/plan-premises.py otbr-0.4.0
grep -m1 '^status:' runbooks/maintenance/plans/otbr-thread-rcp-recovery.md   # must be executed/done, not draft

# 2.2 the otbr pod has been stable since the recovery scale-up (no fresh crashloop on the RCP)
kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o wide
kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o jsonpath='{.items[0].status.containerStatuses[0].restartCount} {.items[0].status.startTime}{"\n"}'
# PASS: exactly one pod on k8s-nuc14-03, restartCount 0, startTime >= 24h ago.

# 2.3 backup floor for 5.2. The volume was DETACHED 2026-10-30 -> 2026-12-02, so the last backup is
# backup-9a33d6613f894baa 2026-10-29T23:03:03Z (dataset unchanged since: no pod wrote to it).
kubectl get volume -n storage pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d -o jsonpath='{.status.lastBackup} {.status.lastBackupAt} {.status.state}{"\n"}'
# PASS: lastBackupAt is AFTER the recovery scale-up (nightly 23:00 UTC resumes once attached), OR it is
# still the 2026-10-29 backup AND 2.4 shows the 2026-10-23 ba-id/extpanid (dataset provably unchanged).

# 2.4 baseline (secret material -> local only)
B=/tmp/otbr-pins; mkdir -p $B && chmod 700 $B
kubectl -n home-automation exec deploy/otbr -- sh -c 'ls -la /data/thread' | tee $B/ls-before.txt
kubectl -n home-automation exec deploy/otbr -- cat /data/thread/0_124b002d12c333.data > $B/0_124b002d12c333.data
kubectl -n home-automation exec deploy/otbr -- sha256sum /data/thread/0_124b002d12c333.data
shasum -a 256 $B/0_124b002d12c333.data           # PASS: identical hash (re-read once if it changed at runtime)
kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset active -x | head -1 > $B/dataset.hex
chmod 600 $B/*; shasum -a 256 $B/dataset.hex | cut -c1-64 > $B/dataset.sha
kubectl -n home-automation exec deploy/otbr -- sh -c 'ot-ctl ba id; ot-ctl extpanid; ot-ctl networkname; ot-ctl state; ot-ctl neighbor table' | tee $B/thread-before.txt
# If the data file name differs (the recovery re-created the dataset), STOP and adjust 2.4/4.3/5.2 to the real name.

# 2.5 record the REGRESSION baseline (every number below must CHANGE in section 4)
kubectl -n home-automation exec deploy/otbr -- sh -c 'echo ingress_drop=$(ip6tables -S OTBR_FORWARD_INGRESS | grep -c "pkt-type unicast -j DROP"); echo masq=$(iptables -t nat -S POSTROUTING | grep -c "mark 0x1001"); ot-ctl nat64 state' | tee $B/regression-before.txt
curl -s -m5 -o /dev/null -w 'web8080=%{http_code}\n' http://192.168.55.13:8080/ | tee -a $B/regression-before.txt
# expected (pin-less, as measured on v0.4.0 2026-10-23): ingress_drop=0  masq=0  Disabled/Disabled  web8080=000
# GATE: if ingress_drop is already 2 the regression was fixed by someone else -> STOP, plan is moot.
# (Not a premise: the premise sandbox refuses `kubectl exec`.)

# 2.6 no other change in flight in home-automation, no Talos/Cilium/Longhorn work this slot
flux get helmreleases -n home-automation | awk 'NR==1 || $5 != "True"'     # header only
```

2.7 Run the `_meshcop` browse from gate 4.5 and record the baseline (3 Border Routers on 2026-10-14).

## 3. Steps (GitOps)

The edit script was dry-tested 2026-12-02 on a scratch copy of the CURRENT HelmRelease (v0.5.0,
replicas 0; macOS, python only, no sed). Diff was exactly `66a67,79` (13 added lines after the
`OTBR_REST_PORT` entry); a second run aborts with `AssertionError: pins already present`; the YAML
parses with the env list `TZ, NETWORK_DEVICE, DEVICE, BAUDRATE, BACKBONE_IF, OTBR_REST_PORT,
FIREWALL, NAT64, FLOW_CONTROL, OTBR_WEB`. After the recovery plan's `replicas: 1` edit the hunk
offset may shift by a few lines; the anchor is the env entry, not a line number.

```bash
cd /Users/mu/code/cberg-home-nextgen
cat > /tmp/otbr-edit.py <<'PYEOF'
import sys, pathlib
p = pathlib.Path(sys.argv[1]); s = p.read_text()
anchor = '              - name: OTBR_REST_PORT\n                value: "8081"\n'
assert s.count(anchor) == 1, "OTBR_REST_PORT anchor not found exactly once"
assert 'name: FIREWALL' not in s, "pins already present"
add = (
 "              # hass-otbr-docker v0.4.0 INVERTED these defaults (unset now means\n"
 "              # OFF; v0.3.0 treated unset as ON) and v0.5.0 keeps the same tests.\n"
 "              # Pinned to the v0.3.0 behaviour measured 2026-10-14; without them\n"
 "              # the ingress filter is open, NAT64 off, the web UI down and\n"
 "              # hardware flow control off. See plan otbr-0.4.0.\n"
 "              - name: FIREWALL\n                value: \"1\"\n"
 "              - name: NAT64\n                value: \"1\"\n"
 "              - name: FLOW_CONTROL\n                value: \"1\"\n"
 "              - name: OTBR_WEB\n                value: \"1\"\n"
)
p.write_text(s.replace(anchor, anchor + add)); print("edited", p)
PYEOF
grep -n 'replicas:' kubernetes/apps/home-automation/otbr/app/helmrelease.yaml   # MUST show replicas: 1 (recovery done)
python3 /tmp/otbr-edit.py kubernetes/apps/home-automation/otbr/app/helmrelease.yaml
git diff --stat kubernetes/apps/home-automation/otbr/app/helmrelease.yaml    # 1 file, 13 insertions, 0 deletions
printf 'fix(otbr): pin FIREWALL/NAT64/FLOW_CONTROL/OTBR_WEB=1 (plan otbr-0.4.0)\n\nhass-otbr-docker v0.4.0 inverted these defaults and v0.5.0 keeps them;\n#357 and #627 landed without the pins, leaving the ingress filter open,\nNAT64 off and the web UI down. Restores v0.3.0 behaviour. F-f6b592f2.\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/otbr-msg.txt
git commit --only kubernetes/apps/home-automation/otbr/app/helmrelease.yaml -F /tmp/otbr-msg.txt
git log -1 --format=%s        # MUST be the subject above (shared worktree); amend before push if not
git show --stat HEAD          # exactly 1 file
git push
PIN_SHA=$(git rev-parse HEAD); echo "$PIN_SHA"
```

Flux picks it up from the webhook; no manual reconcile. The Deployment is `Recreate`: expect about
1-2 min with no BR (socat waits for the RCP, the migration script runs, otbr-agent attaches,
configure runs). If the HR's upgrade remediation rolls back because the pod is not Ready in time,
that is a FAILED window item: go to 5.

## 4. Verification

Wait for the new pod: `kubectl -n home-automation get pod -l app.kubernetes.io/name=otbr -o wide`
must show one pod < 10 min old on `k8s-nuc14-03`, with a DIFFERENT name than the one recorded in 2.2.

**4.1 Rollout landed (floor).** HR `Ready=True`; pod spec image still `...hass-otbr-docker:v0.5.0`
and imageID contains `sha256:2f927f06` (image unchanged); env on the LIVE pod:
`kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o jsonpath='{.items[0].spec.containers[0].env[*].name}'`
contains all four names. FAILS AS: an old pod name or startTime older than the push (rollout-status
old-generation trap), or CrashLoop.

**4.2 CONTENTS: ingress filter and NAT64 are really back on the node** (each number changes from the
2.5 baseline; a pin that did not reach the script leaves the old value):

```bash
kubectl -n home-automation exec deploy/otbr -- sh -c 'echo ingress_drop=$(ip6tables -S OTBR_FORWARD_INGRESS | grep -c "pkt-type unicast -j DROP"); echo ingress_set=$(ip6tables -S OTBR_FORWARD_INGRESS | grep -c match-set); echo masq=$(iptables -t nat -S POSTROUTING | grep -c "mark 0x1001"); echo nat64_disabled=$(ot-ctl nat64 state | grep -ci disabled); echo nat64_lines=$(ot-ctl nat64 state | grep -c -e "^PrefixManager" -e "^Translator"); echo upstream=$(ot-ctl dns server upstream | head -1); echo flowctl=$(for f in /proc/[0-9]*/cmdline; do tr "\000" " " < $f; echo; done | grep -a "^/usr/sbin/otbr-agent" | grep -c "uart-flow-control"); echo deassert=$(for f in /proc/[0-9]*/cmdline; do tr "\000" " " < $f; echo; done | grep -a "^/usr/sbin/otbr-agent" | grep -c uart-init-deassert)'
```

PASS: `ingress_drop=2`, `ingress_set=2`, `masq=1` (not 2+: duplicates would mean teardown failed),
`nat64_disabled=0` with `nat64_lines=2`, `upstream=Enabled`, `flowctl=1`, `deassert=0`.
FAILS AS (measured on the pin-less v0.4.0 pod 2026-10-23, same scripts in v0.5.0): `ingress_drop=0`,
`ingress_set=0`, `masq=0`, `nat64_disabled=2`, `upstream=Disabled`, `flowctl=0`, `deassert=1`.
`nat64_lines=0` (empty output) is a FAIL, not a pass of `nat64_disabled=0`. The anchor holds on
v0.5.0: `otbr-agent/run:138-139` execs `s6-notifyoncheck ... stdbuf -oL "/usr/sbin/otbr-agent"`
(a symlink to `/opt/otbr-stable/sbin/otbr-agent`, `enable-check.sh:40`), so the final process
cmdline starts `/usr/sbin/otbr-agent`. If `flowctl` and `deassert` are BOTH 0 the grep missed the
process: read the cmdlines by hand before judging.

**4.3 CONTENTS: Thread identity survived** (compare to the 2.4 baseline):

```bash
B=/tmp/otbr-pins
kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset active -x | head -1 | shasum -a 256 | cut -c1-64 | diff - $B/dataset.sha && echo DATASET_SAME
kubectl -n home-automation exec deploy/otbr -- sh -c 'ot-ctl ba id; ot-ctl extpanid; ot-ctl networkname; ot-ctl state; ot-ctl neighbor table; ls -la /data/thread'
```

PASS: `DATASET_SAME`; ba id, ext PAN, network name equal to `$B/thread-before.txt` (case-insensitive);
state `router` or `leader` (retry up to 3 min: `child`/`detached` are transient); >= 2 `R` neighbours
(or the 2.4 count); `/data/thread` still holds the 2.4 data file and no `*.backup-*` file. FAILS AS:
changed hash/ba id (migration rewrote identity -> 5.2), `detached` or 0 neighbours after 3 min, a
`.backup-` file.

**4.4 Web UI.** `curl -s -m5 -o /dev/null -w '%{http_code}\n' http://192.168.55.13:8080/` must be
`200` (baseline `000`: refused). FAILS AS: `000` = `OTBR_WEB` did not reach the container env, or
otbr-web was skipped because the configure oneshot failed (check 4.7).

**4.5 mDNS advertisement unchanged from before the roll.** Run the same `_meshcop._udp` browse as in
2.7 from the HA pod (`kubectl -n home-automation exec deploy/home-assistant -c app -- python3
...zeroconf browse...`); PASS: same instance count as 2.7 and one instance whose server matches
`k8s-nuc14-03` (case-insensitive); all carry the same `nn` as 2.4. FAILS AS: count drops by one.

**4.6 REST surface HA reads.** `curl -s -m5 http://192.168.55.13:8081/node/state` -> `"router"` (or
`"leader"`); `/node/ba-id` -> the ba-id from 2.4 (HA's otbr config entry is bound to this id).

**4.7 Radio link + configure step.**

```bash
kubectl -n home-automation exec deploy/otbr -- ot-ctl rcp version
kubectl logs -n home-automation deploy/otbr --timestamps | grep -i -c -e "spinel_driver" -e "failed permanently" -e "ERROR: ot-ctl"
```

PASS: `rcp version` contains `SLZB-06P7` (case-insensitive), count `0`. FAILS AS: a non-zero count
(`ERROR: ot-ctl ... failed` is v0.5.0's `otctl()` abort in configure, e.g. a NAT64 enable that
failed; `spinel_driver` is the RCP init failure the recovery plan fixed). The flow-control pin is
the only one that changes the RCP URL: if the agent restarts or `state` flaps after
`uart-flow-control` is active, revert per 5.1 (the recovery-plan state ran with `uart-init-deassert`).

**4.8 Stability over a 10 min soak after Ready.**

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:19090/api/v1/query --data-urlencode 'query=kube_deployment_status_replicas_available{namespace="home-automation",deployment="otbr"}'
curl -s http://localhost:19090/api/v1/query --data-urlencode 'query=sum(increase(kube_pod_container_status_restarts_total{namespace="home-automation",pod="<NEW_POD_NAME>"}[10m]))'
kill $PF 2>/dev/null
```

CONTROL: first query must read `1` (EMPTY result = FAIL, not a pass; it reads `0` today at replicas
0, which proves the series exists and can fail); second must read `0` for the NEW pod name. Then
re-run 4.2 and 4.3 once at the end of the soak.

## 5. Rollback

### 5.1 Standard (any gate fails, dataset intact)

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit <PIN_SHA>
git log -1 --format=%s; git show --stat HEAD     # 1 file, revert subject is yours
git push
```

Returns to the pre-window state (v0.5.0 without pins: Thread up, ingress filter open, NAT64 and web
UI off). Confirm: new pod, 4.3 identity gate passes, `ingress_drop=0` and `deassert=1` again. Going
back further is NOT part of this plan: reverting #627 (`bf7e6e8e8`) is the `otbr-0.5.0` rollback and
needs its own dataset capture. Do not hand-edit node iptables; a leftover chain from a teardown
clears on the next node reboot.

### 5.2 Dataset lost or changed (gate 4.3 failed)

The Thread network lives on the Apple and IKEA Border Routers, so a lost dataset here detaches only
our BR. Restore in order:
1. **From HA:** Settings -> Devices & Services -> Thread -> our OTBR -> use the preferred network
   (same ext PAN). PUTs the dataset via the 8081 REST API.
2. **From the captured TLV** (operator-present, via cberg-agent):
   `kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset set active "$(cat /tmp/otbr-pins/dataset.hex)"`
   then `ot-ctl ifconfig up; ot-ctl thread start`; re-run 4.3.
3. **Border-agent id changed, dataset same:** copy the captured file back
   (`kubectl -n home-automation exec -i deploy/otbr -- sh -c 'cat > /data/thread/0_124b002d12c333.data' < /tmp/otbr-pins/0_124b002d12c333.data`),
   confirm `sha256sum` equals the baseline, restart the pod once via cberg-agent.
4. **Floor:** restore volume `pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d` from the Longhorn backup
   named in 2.3, per `docs/sops/backup.md`; operator-present.

### 5.3 Cleanup (success or rollback)

`rm -rf /tmp/otbr-pins /tmp/otbr-edit.py /tmp/otbr-msg.txt` after the soak. The baseline dir holds
the Thread network key.

## 6. Interference notes

- **Order: `otbr-thread-rcp-recovery` -> this plan, separate slots.** Hard `depends_on`. The
  recovery plan was written for a v0.4.0 spec (its premise `image-unchanged`) and now meets v0.5.0
  in git; it needs its own re-plan, owned by that plan's session, not this one.
- **`otbr-0.5.0` is effectively applied in git.** #627 is merged; that plan's Steps (merge #589)
  are moot and its gates only make sense as a post-scale-up check. Its section 6 ordering
  "recovery -> otbr-0.4.0 -> otbr-0.5.0" no longer holds: the bump went first. Left for that
  plan's owner / the sweep to retire; kept here as a `conflicts_with` (same Deployment/HR).
- **Node-scoped, privileged, hostNetwork.** The pod rewrites `k8s-nuc14-03`'s iptables on start
  and stop. Do not co-run with anything that rolls that node or touches host networking
  (`talos-linux-1.14.6`, `cilium-1.20.5`, `talos-power-tuning-ab`, `multus-macvlan-foundation`).
  `matter-server` (hostNetwork, same node) shares 5353 and is not restarted.
- **HA.** Any Home Assistant roll (`home-assistant-2026.11.3`) flaps the otbr/thread integrations
  and gate 4.5 uses the HA pod as its instrument: separate slots.
- **Same HR, other writers.** `flux-oci-chart-sources`, `helm-drift-detection`,
  `flux-reconciler-impersonation` touch `helmrelease/otbr` or its applier: separate windows so a
  failure is attributable.
- **Instruments.** Gate 4.8 reads Prometheus: never the same night as `kube-prometheus-stack-93.3.0`.
  Recreate detaches/attaches a Longhorn volume: never during `longhorn-1.13.0`.
- **Human-gated, no reboot.** About 2 min BR-only outage, 0 HA Matter nodes affected. A nightly
  slot with a prior GO is fine once the recovery plan is done.
- **Repo correction owed (still).** Renovate merges only the tag, so a component whose upstream
  inverts defaults needs a deny rule or a compensating pin merged FIRST. This bit twice (#357 and
  #627); there is still no auto-update deny rule for `hass-otbr-docker`.
