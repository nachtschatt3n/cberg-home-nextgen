---
plan_id: otbr-0.5.0
component: otbr
pr: 589                               # Renovate, OPEN, MERGEABLE, CI green (Flate Render Gate, Flux Local Diff x2)
                                      #   2026-11-24. Diff is exactly one line: tag v0.4.0 -> v0.5.0
kind: image
current: "v0.4.0"                     # ghcr.io/ownbee/hass-otbr-docker@sha256:790f21835c86e0d9b9071f21b042ca77ef0ff70e714e8454903982a00df83cfb
                                      #   BUT replicas 0 since 371bac303 (2026-10-30, dead RCP). No pod exists today
target: "v0.5.0"                      # index digest sha256:2f927f06f803c5dd16f97f8aad752c53d92e2c3b1de90fe4273f278fc6cc8206
                                      #   (OCI image index, HEAD on ghcr.io 2026-11-24). Base: HA OTBR app 3.4.0
update_type: minor
risk: medium                          # Our-side code diff is tiny (one script), but the base swaps the whole OpenThread
                                      #   stack (ot-br-posix stable v2026.09.0 -> v2026.10.0), the Debian base and the
                                      #   image registry, on a privileged hostNetwork pod that rewrites k8s-nuc14-03's
                                      #   netfilter and holds the Thread dataset. The mesh does not depend on us
                                      #   (Apple/IKEA BRs), HA has 0 Matter nodes, so the blast radius is our BR only
est_duration_min: 45                  # 10 pre-checks+baseline, 3 merge, 4 Recreate roll, 10 gates, 15 soak, 3 buffer
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/otbr                # one line: image tag (PR #589). The ONLY git change
    - deployment/otbr                 # one Recreate roll, pinned to k8s-nuc14-03 (strategy Recreate per otbr-0.4.0, verified live there)
    - pvc/otbr-data                   # NOT edited; Longhorn pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d holds /data/thread
                                      #   (dataset + settings). The new OT stack and the unchanged migrate_otbr_settings.py
                                      #   run against it on start (section 1.3)
    - service/otbr                    # not edited
    - httproute/otbr                  # not edited (envoy-internal)
  shared:
    - thread-mesh                     # our BR leaves/rejoins the Thread network for ~2 min
    - host-netfilter/k8s-nuc14-03     # pod rewrites the node's ip(6)tables + ipsets on stop/start
    - host-routes/k8s-nuc14-03        # NEW in OT v2026.10.0: routes to external networks announced by OTHER BRs are
                                      #   no longer added to the host (upstream note, section 1.2). matter-server shares
                                      #   this host network namespace
    - home-assistant/otbr-integration # HA config entry otbr -> http://192.168.55.13:8081 (node IP)
    - matter-server                   # same node, hostNetwork, consumes Thread routes; 0 commissioned devices
    - device/slzb-06p7-thread-192.168.33.238   # spinel-over-TCP RCP; socket reconnects on the roll
    - storage/longhorn                # otbr-data detach/attach on Recreate (same node)
    - monitoring                      # gate 4.8 reads kube-state-metrics through Prometheus
depends_on:
  - otbr-thread-rcp-recovery          # HARD. Today otbr is at replicas 0 with a dead RCP. This plan needs a running,
                                      #   proven-stable v0.4.0 pod as its baseline; without it every gate is unattributable
conflicts_with:
  - otbr-thread-rcp-recovery          # same Deployment; its premises image-unchanged (v0.4.0) and
                                      #   hr-last-changed-by-scale-down break if this lands first. Never the same slot
  - otbr-0.4.0                        # same Deployment/HR; its premise live-image-is-v0.4.0 FAILS once this runs.
                                      #   Preferred order: recovery -> otbr-0.4.0 -> this (section 6)
  - talos-linux-1.14.6                # reboots k8s-nuc14-03 (our pinned node) and flushes host netfilter
  - talos-power-tuning-ab             # node-level apply-config on the same node set; attribution
  - cilium-1.20.5                     # rolls the CNI agent on k8s-nuc14-03; host networking/netfilter attribution
  - multus-macvlan-foundation         # cni-adjacent work in home-automation that names otbr
  - helm-drift-detection              # adds driftDetection to every HR incl. helmrelease/otbr
  - flux-oci-chart-sources            # rewrites this HR's chart source
  - flux-reconciler-impersonation     # changes the identity that applies home-automation/
  - longhorn-1.13.0                   # Recreate detaches/attaches otbr-data; never during a Longhorn engine move
  - kube-prometheus-stack-93.3.0      # gate 4.8 reads Prometheus (the window's instrument is shared infra)
exclusive: false
security_ref: null                    # not security-driven
capability_change: false              # same env contract ("No environment variables were added or removed"), same
                                      #   RCP role, same REST/web surface. The OT route-handling change removes
                                      #   behaviour (fewer host routes), it does not add a feature, route or exposure
rollback_class: git-revert            # revert the merge commit -> v0.4.0. /data/thread is the only state the new
                                      #   stack writes; it is captured first and has an explicit restore (section 5.2)
finding_refs: []                      # checked 2026-11-24: `policy-cli.py finding list --grep {otbr,hass-otbr,v0.5.0}`
                                      #   has no finding for this bump. Open otbr findings belong to the two other plans
                                      #   (F-16d94a1b/F-6b96ab0c -> recovery, F-f6b592f2 -> otbr-0.4.0)
review: null
status: executed   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - v0.5.0 is in git + Deployment spec via Renovate #627 (bf7e6e8e8, 2026-12-01; replicas 0, never run); runtime proof moves to otbr-thread-rcp-recovery; F-fd31dccc realised
window: null
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/longhorn.md
  - docs/sops/backup.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-24"
premises:
  - id: otbr-running
    why: >-
      depends_on otbr-thread-rcp-recovery. Today replicas is 0 and availableReplicas is empty, so
      this fails until the recovery plan has scaled otbr back up. Do not run on a dead RCP.
    run: kubectl get deploy otbr -n home-automation -o jsonpath='{.status.availableReplicas}'
    expect_exact: "1"
  - id: live-image-is-v0.4.0
    why: >-
      The baseline in section 2 must be read from v0.4.0. If the image already moved (someone
      merged #589 early, or a newer tag), this plan describes the wrong delta.
    run: kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o jsonpath='{.items[*].status.containerStatuses[*].imageID}'
    expect_contains: "sha256:790f21835c86e0d9b9071f21b042ca77ef0ff70e714e8454903982a00df83cfb"
  - id: spec-tag-is-v0.4.0
    why: >-
      The edit in section 3 replaces exactly the v0.4.0 tag. A different spec tag means the PR was
      merged or rebased onto something else: re-plan.
    run: kubectl get deploy otbr -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/ownbee/hass-otbr-docker:v0.4.0"
  - id: rcp-is-wired-unit
    why: >-
      The HR comment says scale to 0 if NETWORK_DEVICE moves to a WiFi unit; then this is the wrong job.
    run: kubectl get deploy otbr -n home-automation -o jsonpath='{.spec.template.spec.containers[0].env[?(@.name=="NETWORK_DEVICE")].value}'
    expect_exact: "192.168.33.238:6638"
  - id: hr-ready
    why: A release that is already failing would make gate 4.1 unattributable.
    run: kubectl get helmrelease otbr -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: otbr-data-bound
    why: >-
      The Thread dataset lives on this PVC. It must be the same volume the baseline is taken from.
    run: kubectl get pvc otbr-data -n home-automation -o jsonpath='{.status.phase} {.spec.volumeName}'
    expect_exact: "Bound pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d"
---

# otbr v0.5.0 -- HA OTBR app 3.4.0 base (OpenThread stable v2026.10.0)

## 1. Summary & why held

**What changes.** `helmrelease/otbr` (app-template 5.3.0, ns `home-automation`; privileged,
hostNetwork, one replica pinned to `k8s-nuc14-03`, Recreate, spinel-over-TCP to the wired SLZB-06P7
at `192.168.33.238:6638`): image `ghcr.io/ownbee/hass-otbr-docker` `v0.4.0` -> `v0.5.0`. Renovate PR
#589 is that one line.

**Why held.** The auto-updater's 0.x-minor gate: on a 0.x line a minor is a potential break. Not a
false positive: the release is small on the wrapper side and large underneath it.

**It is NOT executable today.** otbr has been at `replicas: 0` since `371bac303` (2026-10-30): the
RCP stopped answering Spinel. Merging #589 now would be runtime-inert (no pod) and would therefore
LOOK safe, but it would (a) break two premises of `otbr-thread-rcp-recovery`
(`image-unchanged`, `hr-last-changed-by-scale-down`), and (b) make the recovery scale-up test two
changes at once (new firmware path AND a new OpenThread stack). Hence `depends_on:
[otbr-thread-rcp-recovery]`, and premise `otbr-running` fails until that plan has run.

### 1.1 Upstream evidence (primary sources)

Release `ownbee/hass-otbr-docker` v0.5.0 (published 2026-11-23), quoted:

- "This image is now built from the multi-arch `ghcr.io/home-assistant/app-openthread-border-router:3.4.0`"
  (was `homeassistant/amd64-addon-otbr:3.3.0`; Dockerfile diff `v0.4.0...v0.5.0`).
- "If otbr-agent cannot be reached at all, the configuration step now fails instead of carrying on
  silently, matching upstream." Code (`rootfs/etc/s6-overlay/scripts/otbr-agent-configure.sh`):
  `set -e` added; every `ot-ctl` call goes through `otctl()`, which prints
  `ERROR: ot-ctl <args> failed: <output>` and returns 1 on a non-zero exit (fatal), or
  `WARNING: ot-ctl <args> failed: <output>` when the CLI answers without a final `Done`.
- "No environment variables were added or removed". Confirmed in the compare: the only rootfs file
  changed is `otbr-agent-configure.sh` (+25/-6). `otbr-agent/run`, `enable-check.sh`,
  `otbr-agent-common` and `migrate_otbr_settings.py` are byte-unchanged, so the v0.4.0 env
  semantics carry over unchanged (`FIREWALL`/`NAT64`/`FLOW_CONTROL` must be `"1"`, `OTBR_WEB` must be
  non-empty; see `otbr-0.4.0` section 1). The `NAT64` test in configure is still `x"${NAT64}" = x"1"`.
- Stable vs beta: `enable-check.sh` links `/opt/otbr-stable/sbin/{otbr-agent,otbr-web,ot-ctl}`
  unless `THREAD_BETA` is non-empty. We do not set it, so we run the STABLE build.

Upstream app 3.4.0 notes (as quoted in the release):

- "Update OTBR stable to v2026.10.0" (upstream commit `de82b75b`; the previous stable bump
  `6c6f60d1` set v2026.09.0, i.e. what v0.4.0's 3.3.0 base ran).
  - "Routes to external networks announced by other Border Routers in the Thread network (e.g.
    Apple/Google) are no longer added to the host, which avoids routing loops and mesh congestion on
    multi Border Router networks. Routes to Thread devices are not affected". This house has two
    other BRs (Apple, IKEA), so this applies to us: fewer routes on `k8s-nuc14-03`, shared with
    `matter-server`. Expected and benign (we want no loops), recorded in 2.4 / 4.7.
  - "Channel changes (pending dataset) are now confirmed with the Thread leader instead of being
    applied locally".
- "Update base image to trixie-2026.11.0", "Update universal-silabs-flasher to v0.1.3" (the flasher
  is a no-op for a network RCP), "Show timestamps in app logs by default".
- Wrapper note: "otbr-agent log lines no longer carry an uptime prefix". Use
  `kubectl logs --timestamps`.

Not in 3.4.0, so not our problem yet: upstream `e166925c` (2026-11-10, after the 3.4.0 tag on
2026-11-09) moves the s6 user bundle to `user-bundles.d`. The 3.4.0 tree still uses
`s6-rc.d/user/contents.d`, matching the wrapper's v0.5.0 rootfs. A future v0.6.0 must be checked
for that mismatch.

### 1.2 Risk in one paragraph

The new failure mode is the stricter configure step: if otbr-agent is not reachable when
`otbr-agent-configure` runs, the oneshot now fails (before: printed errors and carried on), and
`otbr-web` / `otbr-agent-rest-discovery` depend on it. On a healthy RCP this is invisible; on a
flaky RCP it turns a half-configured BR into a visibly broken one. That is the right direction, but
it is why this plan must not run until the recovery plan has proven the RCP stable. The OT stack
jump is one monthly stable step; the dataset format is OT settings, read by the same
`migrate_otbr_settings.py` as on v0.4.0.

### 1.3 State this plan expects (after the recovery plan, possibly after otbr-0.4.0)

One pod `otbr-*` on `k8s-nuc14-03`, v0.4.0 digest `790f2183...`, restarts stable, `state` router/
leader/child, ext PAN `1391992999084adf`, network `MyHome900239170`, ba-id
`a46bcba497701adf204feb4fecd663a9` (values from `otbr-0.4.0` 2026-10-23; the baseline in 2.3 is the
authority, not these). The four env pins may or may not be present depending on whether
`otbr-0.4.0` ran first; every comparison below is against the 2.4 baseline, so the plan works
either way and proves the bump changes NOTHING about firewall/NAT64/web/flow-control.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). The baseline holds the Thread network key: keep it in
a mode-700 dir outside the repo, delete after the soak (5.3).

```bash
cd /Users/mu/code/cberg-home-nextgen

# 2.1 premises (fail closed). otbr-running fails until otbr-thread-rcp-recovery has executed.
.venv/bin/python3 runbooks/plan-premises.py otbr-0.5.0

# 2.2 PR still the one-line tag change, mergeable, CI green
gh pr view 589 --json state,mergeable -q '.state+" "+.mergeable'      # PASS: OPEN MERGEABLE
gh pr diff 589 | grep -c '^[-+] *tag: v0\.[45]\.0$'                    # PASS: 2 (one -, one +)
gh pr diff 589 | grep -c '^[-+][^-+]'                                  # PASS: 2 (nothing else changed)
gh pr checks 589                                                        # PASS: all pass (Flate Render Gate incl.)
# If the HR changed since (recovery scale-up, otbr-0.4.0 pins) Renovate rebases; if it shows
# CONFLICTING, use the direct edit in 3.2 instead of the merge.

# 2.3 the pod has been stable since the recovery soak (not crash-looping on the RCP)
kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o jsonpath='{range .items[*]}{.metadata.name} restarts={.status.containerStatuses[0].restartCount} started={.status.containerStatuses[0].state.running.startedAt} node={.spec.nodeName}{"\n"}{end}'
# PASS: one line, node=k8s-nuc14-03, started= at least 24 h ago. Record OLD_POD=<name>.
# FAIL: started < 24 h or restarts climbing -> RCP not proven, STOP (back to the recovery plan).

# 2.4 baseline (secret material -> local only)
B=/tmp/otbr-0.5.0; mkdir -p $B && chmod 700 $B
kubectl -n home-automation exec deploy/otbr -- tar -C /data -cf - thread > $B/data-thread.tar
tar -tvf $B/data-thread.tar | tee $B/ls-before.txt                    # expect 0_124b002d12c333.data (+ 0_0-tmp.data)
kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset active -x | head -1 > $B/dataset.hex
shasum -a 256 $B/dataset.hex | cut -c1-64 > $B/dataset.sha
kubectl -n home-automation exec deploy/otbr -- sh -c 'ot-ctl version; ot-ctl ba id; ot-ctl extpanid; ot-ctl networkname; ot-ctl state; ot-ctl neighbor table; ot-ctl txpower' | tee $B/thread-before.txt
kubectl -n home-automation exec deploy/otbr -- sh -c 'echo ingress_drop=$(ip6tables -S OTBR_FORWARD_INGRESS | grep -c "pkt-type unicast -j DROP"); echo ingress_set=$(ip6tables -S OTBR_FORWARD_INGRESS | grep -c match-set); echo masq=$(iptables -t nat -S POSTROUTING | grep -c "mark 0x1001"); echo nat64_disabled=$(ot-ctl nat64 state | grep -ci disabled); echo flowctl=$(for f in /proc/[0-9]*/cmdline; do tr "\000" " " < $f; echo; done | grep -a "^/usr/sbin/otbr-agent" | grep -c "uart-flow-control")' | tee $B/posture-before.txt
curl -s -m5 -o /dev/null -w 'web8080=%{http_code}\n' http://192.168.55.13:8080/ | tee -a $B/posture-before.txt
kubectl -n home-automation exec deploy/otbr -- sh -c 'ip -6 route show dev wpan0 | wc -l; ip -6 route show | grep -c "via .* dev wpan0"' | tee $B/routes-before.txt
chmod 600 $B/*
# posture-before is EITHER the pin-less v0.4.0 set (ingress_drop=0 masq=0 nat64_disabled=2 flowctl=0 web8080=000)
# OR, if otbr-0.4.0 ran, the pinned set (2 / 1 / 0 / 1 / 200). Either is fine; 4.5 requires EQUALITY.

# 2.5 volume backup is fresh (floor for 5.2). The volume is attached again after the recovery plan,
#     so storage/daily-backup-all-volumes (23:00 UTC) covers it again.
kubectl get volume -n storage pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d -o jsonpath='{.status.state} {.status.lastBackup} {.status.lastBackupAt}{"\n"}'
# PASS: attached, lastBackupAt < 26 h old (cross-check its newest Completed Backup CR if it looks
# stale, docs/sops/backup.md "lastBackupAt Can Lag"). 2026-11-24 it reads detached / 2026-10-29: expected
# while otbr is at 0; the 2.4 tar is the primary restore source anyway.

# 2.6 device side: one socket client (our otbr) before the roll
curl -s -m 5 http://192.168.33.238/metrics | grep -e smlight_socket_clients -e smlight_socket_uptime
# PASS: smlight_socket_clients{} 1

# 2.7 nothing else in flight in home-automation
flux get helmreleases -n home-automation | awk 'NR==1 || $5 != "True"'    # header only
```

## 3. Steps (GitOps)

3.1 **Preferred: merge the Renovate PR** (it is the reviewed one-line diff, CI green):

```bash
cd /Users/mu/code/cberg-home-nextgen
gh pr merge 589 --squash
git pull --ff-only
git log -1 --format='%H %s' -- kubernetes/apps/home-automation/otbr/app/helmrelease.yaml
# MUST be the "update ghcr.io/ownbee/hass-otbr-docker ( v0.4.0 -> v0.5.0 )" squash. Record BUMP_SHA=<hash>.
grep -n 'tag: v0.5.0' kubernetes/apps/home-automation/otbr/app/helmrelease.yaml      # exactly 1 line
```

3.2 **Fallback only if #589 is CONFLICTING** (direct edit, dry-tested 2026-11-24 on a scratch copy
on macOS with python, no sed: diff `53c53 < tag: v0.4.0 / > tag: v0.5.0`, YAML parses to
`{'repository': 'ghcr.io/ownbee/hass-otbr-docker', 'tag': 'v0.5.0'}`, a second run aborts with
`AssertionError: v0.4.0 tag anchor not found exactly once`):

```bash
cd /Users/mu/code/cberg-home-nextgen
cat > /tmp/otbr-050-edit.py <<'PYEOF'
import sys, pathlib
p = pathlib.Path(sys.argv[1]); s = p.read_text()
old = "              repository: ghcr.io/ownbee/hass-otbr-docker\n              tag: v0.4.0\n"
assert s.count(old) == 1, "v0.4.0 tag anchor not found exactly once"
p.write_text(s.replace(old, old.replace("v0.4.0", "v0.5.0"))); print("edited", p)
PYEOF
python3 /tmp/otbr-050-edit.py kubernetes/apps/home-automation/otbr/app/helmrelease.yaml
git diff --stat kubernetes/apps/home-automation/otbr/app/helmrelease.yaml          # 1 file, 1 +, 1 -
printf 'feat(otbr): ghcr.io/ownbee/hass-otbr-docker v0.4.0 -> v0.5.0 (plan otbr-0.5.0)\n\nHA OTBR app 3.4.0 base (OpenThread stable v2026.10.0). Supersedes Renovate #589.\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n' > /tmp/otbr-050-msg.txt
git commit --only kubernetes/apps/home-automation/otbr/app/helmrelease.yaml -F /tmp/otbr-050-msg.txt
git log -1 --format=%s      # MUST be the subject above (shared worktree); amend before push if not
git show --stat HEAD        # exactly 1 file
git push
BUMP_SHA=$(git rev-parse HEAD); echo "$BUMP_SHA"
gh pr close 589 --comment "Applied directly by plan otbr-0.5.0 ($BUMP_SHA)"
```

Flux applies it from the webhook; no manual reconcile. Recreate: ~1-2 min without our BR (socat
waits for the RCP, migration script, otbr-agent attaches, configure runs). The HR keeps
`upgrade.remediation: rollback, retries 3`; the container has no probes, so helm's wait only sees
"Running", and a later crash is caught by 4.1/4.8, not by Helm. A helm-controller rollback to v0.4.0
counts as a FAILED item: go to 5.

## 4. Verification

**4.1 Rollout landed on the NEW image (floor).**
CONTROL: kubectl pod status (imageID, startedAt) on the live object.
```bash
kubectl get pod -n home-automation -l app.kubernetes.io/name=otbr -o jsonpath='{range .items[*]}{.metadata.name} {.spec.nodeName} restarts={.status.containerStatuses[0].restartCount} started={.status.containerStatuses[0].state.running.startedAt} {.status.containerStatuses[0].imageID}{"\n"}{end}'
```
PASS: one line, name != OLD_POD, `k8s-nuc14-03`, started after the merge, imageID contains
`sha256:2f927f06f803c5dd16f97f8aad752c53d92e2c3b1de90fe4273f278fc6cc8206`. FAILS AS: OLD_POD /
old startedAt (rollout-status old-generation trap), imageID `790f2183...` (helm rolled back), or
`state.waiting` (empty `started=`).

**4.2 CONTENTS ASSERTION: the OpenThread binary actually changed, and it is the stable build.**
```bash
kubectl -n home-automation exec deploy/otbr -- sh -c 'ot-ctl version; readlink /usr/sbin/otbr-agent'
```
PASS: the `ot-ctl version` line DIFFERS from line 1 of `$B/thread-before.txt`, and `readlink`
prints `/opt/otbr-stable/sbin/otbr-agent`. FAILS AS: identical version line (old binary still
running), `/opt/otbr-beta/...` (THREAD_BETA leaked in), or empty output (agent not reachable).

**4.3 CONTENTS ASSERTION: the stricter configure step ran to the end.**
```bash
kubectl logs -n home-automation deploy/otbr | grep -ci 'ot-ctl .* failed'
kubectl logs -n home-automation deploy/otbr | grep -ci 'setting openthread mdns local hostname'
kubectl -n home-automation exec deploy/otbr -- ot-ctl txpower
```
PASS: first count `0`, second count `1`, txpower `6 dBm`. Code path: `otbr-agent-configure.sh`
v0.5.0 prints `ERROR: ot-ctl <cmd> failed:` (fatal, `set -e`) or `WARNING: ot-ctl <cmd> failed:`
(CLI error) and `INFO: Setting OpenThread mDNS local hostname to <host>-otbr.` before
`otctl mdns localhostname`; `txpower 6` is its LAST command, so a `set -e` abort anywhere earlier
leaves the RCP's default TX power. FAILS AS: count >= 1 (each printed line names the failing
command), hostname line `0` (configure never ran), txpower != `6 dBm` (aborted before the end).
Greps are case-insensitive.

**4.4 CONTENTS ASSERTION: same Thread identity, back on the mesh.**
```bash
B=/tmp/otbr-0.5.0
kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset active -x | head -1 | shasum -a 256 | cut -c1-64 | diff - $B/dataset.sha && echo DATASET_SAME
kubectl -n home-automation exec deploy/otbr -- sh -c 'ot-ctl ba id; ot-ctl extpanid; ot-ctl networkname; ot-ctl state; ot-ctl neighbor table; ls -la /data/thread'
```
PASS: `DATASET_SAME`; ba id, extpanid, networkname equal to `$B/thread-before.txt`
(case-insensitive); state `router`/`leader` (retry up to 3 min; `child`/`detached` are transient);
router neighbours >= the baseline count; `/data/thread` holds the same file names as
`$B/ls-before.txt` (no new `*.backup-*`). FAILS AS: diff output instead of `DATASET_SAME`, changed
ba id (HA's config entry is bound to it), `detached` after 3 min -> section 5.

**4.5 CONTENTS ASSERTION: firewall / NAT64 / flow-control / web posture is IDENTICAL to before.**
Re-run the posture block of 2.4 into `$B/posture-after.txt`, then
`diff $B/posture-before.txt $B/posture-after.txt && echo POSTURE_SAME`.
PASS: `POSTURE_SAME`. This gate proves the bump changed none of the v0.4.0 env semantics (upstream
says no env changed; this measures it). FAILS AS: any differing line. Example: `masq=2` (stale rule
left by the old pod's teardown), `ingress_drop` 2 -> 0 (a pin stopped being honoured),
`web8080` 200 -> 000 (otbr-web did not start because configure failed, it `dependencies.d` on it).

**4.6 REST surface HA reads, and HA's view.**
```bash
curl -s -m 5 http://192.168.55.13:8081/node/state
curl -s -m 5 http://192.168.55.13:8081/node/ba-id
```
PASS: `"router"`/`"leader"`, and the ba-id equal to the 2.4 baseline. FAILS AS: connection refused
(agent or REST down), a different ba-id. Then ha-agent, read-only: config entry `otbr` state
`loaded` (FAIL: `setup_retry`).

**4.7 Device socket + host routes (route count is recorded, not gated).**
`curl -s -m 5 http://192.168.33.238/metrics | grep -e smlight_socket_clients -e smlight_socket_uptime`
PASS: `smlight_socket_clients{} 1` and `smlight_socket_uptime` larger on a second read 60 s later.
FAILS AS: `0` / uptime reset again (the client keeps dropping, the 10-28 crash shape).
Re-run the route block of 2.4 into `$B/routes-after.txt` and record both files in the report.
A DROP in "via ... dev wpan0" routes is the documented v2026.10.0 change (external routes from
the Apple/IKEA BRs no longer installed) and is not a failure; the on-link `dev wpan0` route(s) must
still be present (first number >= 1). FAILS AS: first number `0` (wpan0 has no routes at all, the
BR is not routing to its own Thread prefix).

**4.8 Stability over a 15 min soak after 4.1.**
CONTROL: metric kube_pod_container_status_restarts_total
```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
curl -s http://localhost:19090/api/v1/query --data-urlencode 'query=increase(kube_pod_container_status_restarts_total{namespace="home-automation",container="app",pod="<NEW_POD>"}[15m])'
kill $PF 2>/dev/null
```
PASS: one series, value `0`. FAILS AS: a value > 0. NO series = not scraped yet, which proves
nothing: fall back to the 4.1 command (same pod name, `restarts=0`, same `started=`) and re-read
10 min later. Then re-run 4.4 and 4.5 once at the end of the soak.

## 5. Rollback

### 5.1 Standard (any gate fails, dataset intact)

```bash
cd /Users/mu/code/cberg-home-nextgen
git revert --no-edit $BUMP_SHA
git log -1 --format=%s; git show --stat HEAD     # Revert subject is yours, exactly the HR file
git push
```
Confirm: new pod, imageID `sha256:790f2183...` again, 4.4 identity gate passes, 4.5 posture equals
`$B/posture-before.txt`. Do it within ~10 min if the pod crash-loops: every restart rewrites host
netfilter on `k8s-nuc14-03`. Do not hand-edit node iptables; a stale chain clears on the next clean
start or node reboot. If helm-controller already rolled back on its own, still revert in git so
the spec and the release agree (otherwise the next reconcile retries v0.5.0).

If the failure is only "pod crash-loops on Spinel" (`Init() at spinel_driver`, case-insensitive in
`kubectl logs`), and v0.4.0 crash-loops the same after the revert, it is the RCP again, not this
bump: hand back to `otbr-thread-rcp-recovery` (scale to 0 per its 5.2), do not iterate here.

### 5.2 Dataset changed or lost (gate 4.4 failed)

The new OT stack is the only writer to `/data/thread`. Restore in order (operator-present, via
cberg-agent):
1. **From HA:** Settings -> Devices & Services -> Thread -> our OTBR -> use the preferred network.
2. **From the captured TLV:**
   `kubectl -n home-automation exec deploy/otbr -- ot-ctl dataset set active "$(cat /tmp/otbr-0.5.0/dataset.hex)"`,
   then `ot-ctl ifconfig up` and `ot-ctl thread start`; re-run 4.4.
3. **From the tar (after 5.1, so v0.4.0 reads its own settings):**
   `kubectl -n home-automation exec -i deploy/otbr -- tar -C /data -xf - < /tmp/otbr-0.5.0/data-thread.tar`,
   then one pod restart via cberg-agent; re-run 4.4.
4. **Floor:** restore Longhorn volume `pvc-da17b5c6-0d8c-42cf-9a25-bc444ac9a71d` from its newest
   backup (2.5) per `docs/sops/backup.md`.

The Thread network itself lives on the Apple/IKEA BRs: a lost dataset detaches only our BR.

### 5.3 Cleanup (success or rollback)

`rm -rf /tmp/otbr-0.5.0 /tmp/otbr-050-edit.py /tmp/otbr-050-msg.txt` after the soak (the dir holds
the Thread network key).

## 6. Interference notes

- **Order: `otbr-thread-rcp-recovery` -> `otbr-0.4.0` -> this plan, each in its own slot.** The
  first is a hard `depends_on`. `otbr-0.4.0` is a preference, not a dependency: it is human-gated
  on an open operator question (OTBR_WEB exposure), and a hard dependency would block this plan on
  that decision. If this plan runs first, `otbr-0.4.0`'s premise `live-image-is-v0.4.0` fails and
  that plan must be re-targeted to v0.5.0 (its env analysis still holds: the scripts that test the
  four vars are byte-unchanged in v0.5.0).
- **Do not merge #589 "because otbr is at 0 anyway".** It is runtime-inert today but invalidates the
  recovery plan's premises and confounds its scale-up. The 0.x gate holds it; keep it held until
  the recovery plan has executed.
- **Node-scoped, privileged, hostNetwork on `k8s-nuc14-03`.** Not with a Talos roll
  (`talos-linux-1.14.6`), `talos-power-tuning-ab`, `cilium-1.20.5` or `multus-macvlan-foundation`.
  `matter-server` (hostNetwork, same node) shares the route table and 5353; it is not restarted, and
  holds 0 commissioned devices (per `otbr-0.4.0`/recovery plans).
- **Home Assistant.** An HA restart flaps the otbr/thread integrations and 4.6 reads HA: not in the
  same slot as an HA roll (none planned today; HA runs 2026.11.2).
- **Same HR, other writers:** `helm-drift-detection` (sat-attended:2026-11-28),
  `flux-oci-chart-sources` (sun-attended:2026-12-13), `flux-reconciler-impersonation`. Separate
  windows.
- **Longhorn / Prometheus:** Recreate detaches+attaches `otbr-data` (not during `longhorn-1.13.0`);
  4.8 reads Prometheus (not with `kube-prometheus-stack-93.3.0`).
- **Window fit:** 45 min, no reboot, medium risk, rollback is a git revert with a captured-state
  restore. An attended slot is the natural fit because the recovery plan before it is operator-only;
  a nightly slot with a prior GO is technically fine once the RCP has a few days of clean uptime.
- **Repo corrections (not applied, this run writes only this file):**
  1. Reciprocal `conflicts_with: [otbr-0.5.0]` is missing on `otbr-thread-rcp-recovery`,
     `otbr-0.4.0`, `talos-linux-1.14.6`, `cilium-1.20.5`, `kube-prometheus-stack-93.3.0`,
     `longhorn-1.13.0`, `helm-drift-detection`, `flux-oci-chart-sources`.
  2. `otbr-thread-rcp-recovery` lists `iobroker-v12.0.0-digest-005ba9c` in `conflicts_with`, but no
     such plan file exists any more; `--validate` should flag the dangling ref.
  3. Future v0.6.0: upstream `e166925c` moves the s6 user bundle to `user-bundles.d`; check the
     wrapper's rootfs matches before that bump.
