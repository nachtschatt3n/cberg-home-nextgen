---
plan_id: alerting-deadman-and-am-ha
component: kube-prometheus-stack
pr: null                              # operator-requested after the 2026-12-18 nuc14-02 hang (chat 2026-12-19, proposal 2 "yes")
kind: infra
current: "Prometheus 1 replica (prometheus-tsdb RWO, pinned PV). Alertmanager 1 replica, cluster mode DISABLED (--cluster.listen-address=, status peers [] disabled), AM-0 PVC bound to the static PV alertmanager-kube-prometheus-stack (longhorn-static, Retain) although the VCT says longhorn; podAntiAffinity soft (chart 94.4.0 default). Watchdog reaches the Mac alert-bridge only every 4h (claude-watch route repeatInterval); the bridge RECORDS last_watchdog_age_s on GET / but nothing outside the cluster acts on it, and health-check.sh §41 tolerates 5h."
target: "(A) Alertmanager 3 replicas, podAntiAffinity hard (one per node, HA gossip); (B) Watchdog sent to the Mac bridge every ~3 min via a child route; (C) new Mac launchd checker com.cberg.alert-deadman that sends Telegram DIRECTLY (runbooks/lib/notify.py, no cluster in the path) when no firing Watchdog arrived for 15 min; (D) health-check.sh §41 thresholds lowered and a checker-freshness check added; (E) AlertmanagerClusterFailedToSendAlerts scoped so a Mac reboot does not page CRITICAL (operator choice, §1.2)"
update_type: refactor
risk: low                             # change risk low: StatefulSet scale-out + one AM-0 restart, one route, a Mac-only fail-loud checker;
                                      # every part reverts with git revert / launchctl bootout. False-page risk handled in §1.1/§1.2/§3.3.
est_duration_min: 90                  # ESTIMATE: pre-checks 10, render 5, edit+commit+push 10, Flux + 3 AM Ready + gates 15, Mac checker
                                      # tests 15, install + 30-min state=ok soak (overlaps docs) 30, verify 5
needs_reboot: false
exclusive: false
touches:
  namespaces: [monitoring]
  shared: [monitoring, alertmanager-routing, alert-bridge]
  resources:
    - helmrelease/kube-prometheus-stack        # helmvalues.yaml ConfigMap: alertmanagerSpec.replicas 3, podAntiAffinity hard (+ §1.2 rule scope)
    - alertmanager/kube-prometheus-stack       # CR: replicas 1 -> 3, required anti-affinity
    - statefulset/alertmanager-kube-prometheus-stack   # 1 -> 3; AM-0 restarts once into cluster mode
    - pvc/alertmanager-kube-prometheus-stack-db-alertmanager-kube-prometheus-stack-1   # CREATED, dynamic longhorn (UUID PV, reclaim Delete; allowed for VCTs)
    - pvc/alertmanager-kube-prometheus-stack-db-alertmanager-kube-prometheus-stack-2   # CREATED, same
    - alertmanagerconfig/claude-watch-webhook  # child route for Watchdog
    - file/runbooks/alert-watcher/deadman-check.py              # CREATED (Mac), committed §3.5
    - file/runbooks/alert-watcher/com.cberg.alert-deadman.plist # CREATED (Mac), installed to ~/Library/LaunchAgents
    - file/runbooks/health-check.sh            # §41
    - file/kubernetes/apps/monitoring/kube-prometheus-stack/app/alertmanager-delivery-alerts.yaml   # CREATED, option (b)
    - file/kubernetes/apps/monitoring/kube-prometheus-stack/app/kustomization.yaml                  # registers it, option (b)
    - prometheusrule/alertmanager-delivery-alerts   # CREATED, option (b)
    - file/runbooks/alert-watcher.md           # docs: 4h -> ~3m
    - file/runbooks/alert-watcher/claude-watch-webhook.yaml    # ephemeral copy: comment only
    - file/docs/sops/monitoring.md
    - file/docs/sops/alertmanager-config-routing.md
depends_on: [kube-prometheus-stack-94.7.1]   # slotted sat-attended:2026-12-26; its premise values-unchanged-since-render pins the
                                             # helmvalues.yaml commit, so a values commit from THIS plan first would invalidate it. Run after it.
conflicts_with: [kube-prometheus-stack-94.7.1]   # (a) same HelmRelease and CRs; it is exclusive, so never the same window
security_ref: null
capability_change: true               # new out-of-cluster alarm path + AM HA
rollback_class: git-revert
restore_proof: "git revert of the plan commits restores replicas 1 / 4h route / old §41 / stock rule; launchctl bootout gui/$UID/com.cberg.alert-deadman removes the checker. AM-0 keeps its static PV; sts persistentVolumeClaimRetentionPolicy is {whenDeleted: Retain, whenScaled: Retain} (measured 2026-12-19), so scale-in keeps PVCs -1/-2, deleted by hand afterwards (dynamic longhorn, not CIFS)."
backup_gate: "§2.6: active silences exported to $W/silences.json and counted; firing groups per receiver recorded to $W/groups.txt; operator ack when any silence is active (new replicas start with an empty silence/nflog state until gossip merges)"
finding_refs: [F-8a477d41]   # the 2026-12-18 nuc14-02 hard hang this plan answers
status: draft   # 2026-12-22 re-planned in place (values-pin only, see the §1 note), awaiting review. HUMAN-GATED attended: operator GO records the §1.2 (a)/(b) choice and confirms the §3.4.4 Telegram test; after kube-prometheus-stack-94.7.1
window: null                          # ATTENDED (sat-attended): §3.4 needs the operator to confirm a Telegram message on the phone.
                                      # After kube-prometheus-stack-94.7.1 (2026-12-26); sun 2026-12-27 is taken by the exclusive
                                      # longhorn-priority-class-critical, so the earliest slot is sat 2027-01-02. Run BEFORE talos-hardware-watchdog's hang test.
premises:
  - id: am-replicas-1
    why: "§3.1 scales 1 -> 3; a different count means someone changed AM already - re-plan."
    run: kubectl get alertmanager kube-prometheus-stack -n monitoring -o jsonpath='{.spec.replicas}'
    expect_exact: "1"
  - id: am-antiaffinity-soft
    why: "§3.1 expects to flip preferred -> required."
    run: kubectl get alertmanager kube-prometheus-stack -n monitoring -o jsonpath='{.spec.affinity.podAntiAffinity}'
    expect_matches: preferredDuringScheduling
  - id: hr-version
    why: "§3.1 keys and the 2-hunk render were verified on both 94.4.0 and 94.7.1 (reviewer r2); any other chart version = re-plan."
    run: kubectl get helmrelease kube-prometheus-stack -n monitoring -o jsonpath='{.spec.chart.spec.version}'
    expect_matches: '^94\.(4\.0|7\.1)$'
  - id: no-np-in-monitoring
    why: "AM gossip 9094 tcp+udp must pass; the only NetworkPolicy in monitoring today selects the otel daemon collector."
    run: kubectl get networkpolicy -n monitoring -o name
    expect_exact: "networkpolicy.networking.k8s.io/otel-operator-daemon-collector-networkpolicy"
  - id: values-pin
    why: "the §3.1 edits were re-rendered against this helmvalues revision on 2026-12-22 (94.4.0 and 94.7.1)."
    run: git log -1 --format=%h -- kubernetes/apps/monitoring/kube-prometheus-stack/app/helmvalues.yaml
    expect_exact: "ac1df5ab1"
sops_refs: [docs/sops/monitoring.md, docs/sops/alertmanager-config-routing.md]
generated: "2026-12-19"
---

# Alerting that survives a dead node: Alertmanager HA + an external dead man's switch

## 1. Summary & why

**Re-plan 2026-12-22 (premise values-pin only; steps unchanged).** ac1df5ab1 changed two fields of the Frigate
ServiceMonitor in helmvalues.yaml (selector label, metrics path) and registered `frigate-alerts.yaml`. It touches no
Alertmanager, `defaultRules` or claude-route setting. Re-rendered on 94.4.0 and 94.7.1 from the current values:
- §3.1 step 1 still changes only the Alertmanager CR's `replicas` and `podAntiAffinity`;
- option (b) still removes only the stock `AlertmanagerFailedToSendAlerts` (1 rule) and
  `AlertmanagerClusterFailedToSendAlerts` (2 variants).

The live re-check changed one line: §2.4 used an 85 % limit that nuc14-03 already exceeds, although Longhorn can
place both volumes. It now tests real headroom. One silence is active today, so §2.7 needs the operator's ack.

On 2026-12-18 nuc14-02 hung with **both** Prometheus-0 and Alertmanager-0 on it. Nothing paged for
about 12 h. The only signal was the window agent at 03:30.

**Why not just spread Prometheus and Alertmanager across nodes.** An alert needs Prometheus AND
Alertmanager alive. On the same node, 1 of 3 single-node failures kills alerting; spread out, 2 of 3
do. Spreading alone makes it *worse*. Instead:

1. **Alertmanager x3, one per node.** Prometheus sends to every Ready AM endpoint (today
   `/api/v1/alertmanagers`: 1 active). Any surviving AM delivers, and gossip on 9094 dedups and
   replicates silences.
2. **A dead man's switch outside the cluster.** Prometheus stays single-replica: a second replica
   needs a second 30Gi TSDB and an unpinned volume. Its loss, or a whole-cluster outage, must be
   caught from outside.
   - The Mac bridge already receives `Watchdog` (always firing) and records its age.
   - This plan makes it arrive every ~3 min. The real cadence is ~3 min, not 2: dedup re-sends
     when last-sent is older than `repeat_interval`, and checks only at each `group_interval` flush.
   - A Mac launchd job then sends Telegram **directly**, using the bot API via `notify.py` with the
     local age key, so no cluster is involved.

Independence:
- Cluster dies: the Mac notices.
- Mac dies: the cluster still pages Telegram directly, as today.
- Silent only when both are down, or the WAN is down.

Recovery time after a hang is plan `talos-hardware-watchdog`'s job.

**Detection latency: about 25 min, not 15.** When Prometheus dies, Alertmanager keeps re-sending the
last Watchdog until its `endsAt` (about 4 eval/resend intervals), then sends a *resolved* Watchdog.
The checker therefore counts only **firing** Watchdogs (§3.4, bridge change). The latency is
~5-10 min of carry-over + 15 min threshold + up to 2 runs.

### 1.1 False-alarm and side-effect analysis

| Situation | Effect | Alarm? / handling |
|---|---|---|
| **Scale-out moment (§3.3)** | AM-1/AM-2 start with an empty notification log and no silences. AM-0 restarts into cluster mode. Prometheus sends the full firing set to the new pods, which notify it fresh. Measured 2026-12-19: 46 active alerts = 15 Telegram groups + 16 claude-webhook groups. This is reasoning from AM nflog/gossip semantics, not a measurement. | **Expected one-time re-send** of up to ~15 Telegram messages + ~16 console pushes (each starts an alert-triage-agent). §2.6 records the counts. Tell the operator and the ops console before the push. Any active silence needs operator ack first, because a new replica could notify a silenced alert before gossip merges. |
| AM pod restart later (upgrades) | other 2 AMs keep sending, gossip keeps the nflog | no |
| Prometheus restart / WAL replay (~1-3 min) | Watchdog carried over by AM | no |
| Talos roll of one node | AM on that node gone, other 2 deliver; Prometheus restart < 15 min | no; a slower roll is what should be noticed |
| alert-bridge restart | `last_watchdog_age_s` null | checker state **unknown** (no alarm, no "recovered", `bad` kept) while bridge `uptime_s` < 900 |
| Mac reboot, checker side | checker not running, then grace | state unknown while Mac uptime < 900 s |
| **Mac reboot, cluster side** | Alertmanager's Watchdog POST to the Mac fails. The stock rule `AlertmanagerClusterFailedToSendAlerts` (CRITICAL, `integration=~".*"`, failed/total over 15m > 1 % for 5m) would page. With ~8x more webhook sends this happens on every Mac reboot. | **§1.2: operator chooses.** Default in this plan is option (b). |
| Planned full-cluster maintenance | real gap | operator mutes: `deadman-check.py --mute 2h` |
| Telegram/WAN down | cannot send | logged and retried every run; the outage window is visible in the log |

### 1.2 Operator decision: what a Mac outage should do

- **(a) Accept it.** A Mac outage pages CRITICAL "AlertmanagerClusterFailedToSendAlerts" ~5 min
  later, as a reverse "Mac is down" signal. The stock warning `AlertmanagerFailedToSendAlerts` also
  fires. Both fire on every macOS update reboot.
- **(b) Scope it (recommended, plan default).** Both stock delivery rules fire on one failed webhook
  send:
  - `AlertmanagerClusterFailedToSendAlerts` (critical);
  - `AlertmanagerFailedToSendAlerts` (per instance, warning, which also reaches Telegram).

  Disable both via `defaultRules.disabled`. The flag disables BOTH stock variants of each rule
  (chart `rules-1.14/alertmanager.rules.yaml`). Re-declare them in a new
  `alertmanager-delivery-alerts.yaml` (label `release: kube-prometheus-stack`):
  - `AlertmanagerClusterFailedToSendAlerts` for `integration!="webhook"`: critical, stock `for`;
  - `AlertmanagerFailedToSendAlerts` for `integration!="webhook"`: warning, 5m;
  - `AlertmanagerWebhookDeliveryFailing` for `integration="webhook"`: warning, `for: 30m`, one rule for
    both levels. A Mac down for more than 30 min is worth a warning; a reboot is not.

  The stock vacuous `integration!~".*"` variant is dropped, not copied.

Record the choice in the GO. With (a), skip §3.1 step 3.

## 2. Pre-checks (read-only)

```bash
R=/Volumes/MacOffload/code/cberg-home-nextgen; cd $R; eval "$(mise env -s zsh)"
W=/private/tmp/claude-501/dm-$(date +%Y%m%d); mkdir -p $W     # fixed path: survives separate bash calls
```

1. `.venv/bin/python3 runbooks/plan-premises.py alerting-deadman-and-am-ha --require-premises` prints PASS.
   The premises hold before AND after kube-prometheus-stack-94.7.1: it edits only helmrelease.yaml, and the
   §3.1 keys render identically on 94.4.0 and 94.7.1.
2. The AM pod is 2/2 Ready. `kubectl -n monitoring get ciliumnetworkpolicy -o name` returns only
   `edot-collector-ingress`. `kubectl get ccnp -o name` is empty.
3. `curl -s localhost:8788/`: note `last_watchdog_age_s`, the 4h-route baseline.
4. Longhorn: two new 1Gi volumes x 2 replicas. At least 2 nodes must print `OK`; fewer: STOP. The limits are
   Longhorn's own (over-provisioning 100 %, minimal available 25 %, both measured 2026-12-22).
   ```bash
   kubectl get nodes.longhorn.io -n storage -o json | python3 -c '
   import sys, json
   G = 2**30; n = 0
   for i in json.load(sys.stdin)["items"]:
       ready = i["spec"]["allowScheduling"] and all(c["status"] == "True" for c in i["status"]["conditions"] if c["type"] in ("Ready", "Schedulable"))
       for k, d in (i["status"].get("diskStatus") or {}).items():
           s = i["spec"]["disks"][k]; m = d["storageMaximum"]
           free = (m - s["storageReserved"] - d["storageScheduled"]) / G; avail = 100 * d["storageAvailable"] / m
           ok = bool(ready and s["allowScheduling"] and free >= 2 and avail > 25); n += ok
           print(i["metadata"]["name"], "OK" if ok else "NO", f"headroom={free:.0f}Gi avail={avail:.0f}%")
   sys.exit(0 if n >= 2 else 1)'
   ```
   Measured 2026-12-22: all three `OK`, headroom 159 / 692 / 21 Gi (nuc14-01 / -02 / -03).
5. In the same shell, port-forward and export:
   ```bash
   kubectl -n monitoring port-forward svc/kube-prometheus-stack-alertmanager 9093 >/dev/null 2>&1 &
   sleep 3
   curl -s localhost:9093/api/v2/silences > $W/silences.json
   python3 -c "import json;print(sum(1 for s in json.load(open('$W/silences.json')) if s['status']['state']=='active'))"
   curl -s localhost:9093/api/v2/alerts/groups | python3 -c "import sys,json,collections;c=collections.Counter(g['receiver']['name'] for g in json.load(sys.stdin));print(dict(c))" | tee $W/groups.txt
   ```
6. Negative control for §3.3 gate 6: run that parse command on the current secret now. It must print
   `no child route` and exit 1, which proves the gate can tell the difference.
7. **GATE:**
   - active silences > 0: the operator acks the re-send risk for the silenced alerts, or expires
     them first;
   - `monitoring/telegram/telegram` groups > 25: STOP and ask, because the burst is too big.

   Then post one line to the ops console and the operator: "AM HA rollout: expect a one-time
   re-send of ~N alerts".

## 3. Steps

### 3.1 Values (helmvalues.yaml is a ConfigMap: key `data."values.yaml"`)

1. Under `alertmanager.alertmanagerSpec`:
   ```yaml
           # HA (plan alerting-deadman-and-am-ha): one AM per node so a single node loss
           # never takes the delivery path with it. Prometheus sends to every replica;
           # gossip on 9094 dedups notifications and replicates silences.
           replicas: 3
           podAntiAffinity: hard
   ```
2. Render and diff (must change exactly the Alertmanager CR's `replicas` and its affinity, plus §3.1.3 if (b)):
   ```bash
   for v in old new; do
     [ $v = old ] && git show HEAD:kubernetes/apps/monitoring/kube-prometheus-stack/app/helmvalues.yaml > $W/hv-old.yaml \
                  || cp kubernetes/apps/monitoring/kube-prometheus-stack/app/helmvalues.yaml $W/hv-new.yaml
     yq '.data."values.yaml"' $W/hv-$v.yaml > $W/values-$v.yaml
     helm template kube-prometheus-stack oci://ghcr.io/prometheus-community/charts/kube-prometheus-stack \
       --version "$(kubectl get helmrelease kube-prometheus-stack -n monitoring -o jsonpath='{.spec.chart.spec.version}')" -n monitoring -f $W/values-$v.yaml > $W/render-$v.yaml
   done
   diff $W/render-old.yaml $W/render-new.yaml
   yq 'select(.kind=="Alertmanager") | .spec | {"replicas": .replicas, "affinity": .affinity}' $W/render-new.yaml
   ```
   Expected: `replicas: 3`, `requiredDuringSchedulingIgnoredDuringExecution` on `kubernetes.io/hostname`. Any other hunk: STOP.
3. Option (b) only:
   - add `AlertmanagerClusterFailedToSendAlerts: true` and `AlertmanagerFailedToSendAlerts: true` under
     `defaultRules.disabled`, with a comment pointing at the new file;
   - create `kubernetes/apps/monitoring/kube-prometheus-stack/app/alertmanager-delivery-alerts.yaml`:
     copy the stock expressions from the rendered chart rules (`grep -B2 -A14 'FailedToSendAlerts' $W/render-old.yaml`),
     split by `integration` as in §1.2, and keep the `release: kube-prometheus-stack` label;
   - register it in the app `kustomization.yaml`;
   - check it:
     ```bash
     yq '.spec' $P/alertmanager-delivery-alerts.yaml > $W/rules.yaml
     mise exec ubi:prometheus/prometheus -- promtool check rules $W/rules.yaml
     kubectl apply --dry-run=server -f $P/alertmanager-delivery-alerts.yaml
     ```

### 3.2 Watchdog to the bridge every ~3 min (claude-watch-webhook.yaml)

Under `spec.route` add:

```yaml
    routes:
      # Dead man's switch feed (plan alerting-deadman-and-am-ha): Watchdog is always
      # firing; re-send it every ~3 min (repeat 2m, checked at each 1m flush) so the Mac
      # checker runbooks/alert-watcher/deadman-check.py can tell "quiet" from "dead".
      - receiver: claude-webhook
        matchers:
          - name: alertname
            value: Watchdog
        groupWait: 0s
        groupInterval: 1m
        repeatInterval: 2m
```

The bridge drops Watchdog from the console push (`_SYNTHETIC`), so this adds no console noise. The
Telegram route still sends Watchdog to the null receiver: the claude route is `continue: true` and
comes first (live generated config, 2026-12-19). Also update the comment in the ephemeral copy
`runbooks/alert-watcher/claude-watch-webhook.yaml`.

### 3.3 Commit + push (cluster parts)

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
P="kubernetes/apps/monitoring/kube-prometheus-stack/app"
cat > $W/msg1.txt <<'EOF'
feat(monitoring): Alertmanager x3 (hard anti-affinity) + Watchdog feed to the Mac dead man's switch

plan alerting-deadman-and-am-ha §3.1-3.2
EOF
# option (b):
git add $P/alertmanager-delivery-alerts.yaml    # new file must be added before --only
git commit --only $P/helmvalues.yaml $P/claude-watch-webhook.yaml runbooks/alert-watcher/claude-watch-webhook.yaml \
  $P/alertmanager-delivery-alerts.yaml $P/kustomization.yaml -F $W/msg1.txt
# option (a) instead:
# git commit --only $P/helmvalues.yaml $P/claude-watch-webhook.yaml runbooks/alert-watcher/claude-watch-webhook.yaml -F $W/msg1.txt
git show --stat HEAD   # only these paths
git push
```

**GATES** (each failure means `git revert HEAD`, push, STOP):
1. The HelmRelease is Ready on the new revision.
2. `kubectl -n monitoring get pods -l app.kubernetes.io/name=alertmanager -o wide` shows 3 pods 2/2 Ready on 3 different nodes.
3. `kubectl -n monitoring get sts alertmanager-kube-prometheus-stack -o jsonpath='{.spec.template.spec.containers[0].args}'`
   shows 3 `--cluster.peer` entries and a non-empty `--cluster.listen-address`.
4. Port-forward `curl -s localhost:9093/api/v2/status` shows `cluster.status` `ready`, with 3 peers.
   The active-silence count equals §2.5.
5. Prometheus `/api/v1/alertmanagers` shows 3 active.
6. The generated config has the nested route. A rejected AlertmanagerConfig drops the whole claude route.
   The operator writes matchers as strings (`alertname="Watchdog"`), so parse the config rather than grep it:
   ```bash
   kubectl -n monitoring get secret alertmanager-kube-prometheus-stack-generated -o jsonpath='{.data.alertmanager\.yaml\.gz}' \
     | base64 -d | gunzip | python3 -c '
   import sys, yaml
   c = yaml.safe_load(sys.stdin); ok = False
   for r in c["route"].get("routes", []):
       if r.get("receiver") == "monitoring/claude-watch-webhook/claude-webhook":
           for k in r.get("routes", []):
               if k.get("matchers") == ["alertname=" + chr(34) + "Watchdog" + chr(34)] and k.get("group_wait") == "0s" and k.get("repeat_interval") == "2m":
                   ok = True
   print("ROUTE_OK" if ok else "no child route"); sys.exit(0 if ok else 1)'
   ```
   It must print `ROUTE_OK`. Negative control, already run on the pre-change secret in §2: it prints `no child route`.
7. Over 10 min, the max of `last_watchdog_age_s` sampled every minute stays < 300.
8. (b) only: `/api/v1/rules` lists the 3 new rules, and neither stock `AlertmanagerClusterFailedToSendAlerts`
   nor stock `AlertmanagerFailedToSendAlerts` is present. Match stock rules on the `file` field containing
   `kube-prometheus-stack-alertmanager.rules` (the PrometheusRule object; its group is `alertmanager.rules`). The new
   file uses group name `alertmanager-delivery`. If gate 6 fails ONLY on `group_wait` (missing or written as `0`), that
   is a gate-wording issue, not a revert reason.
9. Telegram/console: the re-send burst is no larger than §2.5 predicted. Report the actual count.

### 3.4 Mac checker

1. **Bridge change.** Do this first, it is small. In `alert-bridge.py`, set `_last_watchdog` only
   for a Watchdog with `status == "firing"`. Add `last_watchdog_status` to the GET JSON. Restart the
   bridge with `launchctl kickstart -k gui/$UID/com.cberg.alert-bridge`. Confirm `last_watchdog_age_s`
   repopulates within ~3 min.
2. Create `runbooks/alert-watcher/deadman-check.py` (Appendix A) and `com.cberg.alert-deadman.plist`
   (Appendix B). The plist points into the checkout like the bridge does: a second exception to the
   install-ops-runtime rule (F-bde6351a). If the volume is absent at boot the checker exits non-zero,
   and §41 + the checker-freshness check notice it.
3. Dry tests, with no send:
   ```bash
   rm -f ~/.claude/logs/alert-deadman.dry.state
   .venv/bin/python3 runbooks/alert-watcher/deadman-check.py --dry-run                 # state=ok age=<n>
   .venv/bin/python3 runbooks/alert-watcher/deadman-check.py --dry-run --threshold 1   # state=bad bad=1/2
   .venv/bin/python3 runbooks/alert-watcher/deadman-check.py --dry-run --threshold 1   # bad=2/2 would-alarm
   .venv/bin/python3 runbooks/alert-watcher/deadman-check.py --dry-run                 # would-recover
   .venv/bin/python3 runbooks/alert-watcher/deadman-check.py --mute 90   # must FAIL with a usage error (no unit)
   ```
4. **Live delivery test:** `.venv/bin/python3 runbooks/alert-watcher/deadman-check.py --test`. The
   operator confirms the message arrived on the phone. Without that confirmation the plan is NOT
   done: a dead man's switch that cannot reach the phone is the silent-zero class.
5. Install:
   ```bash
   cp runbooks/alert-watcher/com.cberg.alert-deadman.plist ~/Library/LaunchAgents/
   launchctl bootstrap gui/$UID ~/Library/LaunchAgents/com.cberg.alert-deadman.plist
   launchctl kickstart gui/$UID/com.cberg.alert-deadman
   ```
   **GATE** (under launchd, not the shell; the TCC trap only shows there):
   - after 2 runs, `~/.claude/logs/alert-deadman.log` has `state=ok` lines;
   - `~/.claude/logs/alert-deadman.state` was modified within the last 3 min (`stat -f %m`);
   - `launchctl list | grep alert-deadman` shows exit 0.

   Soak 30 min: every line is `state=ok`.

### 3.5 health-check.sh §41 + commit the Mac parts

1. Change `AB_STALE` 18000 -> 1500 and `AB_GRACE` 16200 -> 900. Fix the comments: the Watchdog arrives
   ~every 3 min on the dedicated route, and there is no longer a "4h repeat".
2. Add a check: if `stat -f %m ~/.claude/logs/alert-deadman.state` is more than 10 min old, raise a
   critical "dead man's switch checker not running (launchctl list | grep alert-deadman; log ~/.claude/logs/alert-deadman.log)".
3. Commit:
   ```bash
   cat > $W/msg2.txt <<'EOF'
   feat(alert-watcher): Mac dead man's switch checker + firing-only Watchdog age + §41 thresholds

   plan alerting-deadman-and-am-ha §3.4-3.6
   EOF
   git add runbooks/alert-watcher/deadman-check.py runbooks/alert-watcher/com.cberg.alert-deadman.plist
   git commit --only runbooks/alert-watcher/deadman-check.py runbooks/alert-watcher/com.cberg.alert-deadman.plist \
     runbooks/alert-watcher/alert-bridge.py runbooks/health-check.sh runbooks/alert-watcher.md \
     docs/sops/monitoring.md docs/sops/alertmanager-config-routing.md -F $W/msg2.txt
   git show --stat HEAD
   git push
   ```

### 3.6 Docs (in the §3.5 commit)

- `docs/sops/monitoring.md`: new subsection "Dead man's switch and Alertmanager HA". Cover the path,
  the real latency (~25 min), mute, test, the §1.2 choice, and the re-send at any future AM scale change.
- `docs/sops/alertmanager-config-routing.md` and `runbooks/alert-watcher.md`: the Watchdog child
  route (~3 min instead of 4h). Under (b), an orphaned or dead receiver now surfaces as
  `AlertmanagerWebhookDeliveryFailing`, not `AlertmanagerFailedToSendAlerts`. Fix that sentence here
  and in both `claude-watch-webhook.yaml` comments.

## 4. Verification

- 3 AM pods Ready on 3 nodes, peers 3, silences intact.
- Prometheus shows 3 active alertmanagers.
- Bridge age < 300 sustained.
- Checker `state=ok` for 30 min under launchd.
- Telegram `--test` received (operator).
- **End-to-end (optional, operator choice):**
  1. `launchctl bootout gui/$UID/com.cberg.alert-deadman` (pause the live job, so no shared state);
  2. apply a 30-min AM silence on `alertname=Watchdog`. The null route is unaffected and harmless.
     The bridge's firing Watchdog age now grows;
  3. run `deadman-check.py --state /private/tmp/claude-501/dm-e2e.state --threshold 300` every 2 min;
  4. the urgent message must arrive by ~run 2 after 5 min;
  5. expire the silence, and "recovered" must arrive;
  6. `launchctl bootstrap` the job again.

## 5. Rollback

- Cluster:
  - `git revert <commit1>` and push. AM goes back to 1 replica and the cluster mode is dropped
    (expect one AM restart).
  - PVCs -1/-2 stay (Retain on scale). Delete them by hand after a look: they are dynamic Longhorn,
    not CIFS.
  - The route goes back to 4h, and the stock rule comes back.
- Mac:
  - `launchctl bootout gui/$UID/com.cberg.alert-deadman && rm ~/Library/LaunchAgents/com.cberg.alert-deadman.plist`;
  - `git revert <commit2>` and push, then `launchctl kickstart -k gui/$UID/com.cberg.alert-bridge`. Without it the
    new bridge code keeps running.

## 6. Interference notes

- **kube-prometheus-stack-94.7.1** (slotted sat-attended:2026-12-26, exclusive; up for re-plan over
  the same values commit since 2026-12-21) is the same HelmRelease and values. Its premise `values-unchanged-since-render` pins
  the helmvalues.yaml commit. This plan runs AFTER it, in a later window (`depends_on`). This plan's premises accept
  94.4.0 or 94.7.1, and 94.7.1 does not touch helmvalues.yaml, so it causes no re-plan here.
- **longhorn-priority-class-critical** (vetted, sun-attended:2026-12-27, exclusive) pauses the same Alertmanager CR
  and un-pauses it, without editing helmvalues.yaml. By the current slots it runs BEFORE this plan. If it slips
  behind, its run-time inventory will detach and reattach 3 AM volumes instead of 1.
- **talos-hardware-watchdog** (vetted, no window yet, exclusive, reboot): complementary.
  - With hard anti-affinity, the AM on the hung node stays Pending until the node returns, which is expected.
  - Its forced-hang test is the live proof of this plan: alerts must still come from the other two AMs.
  - Run this plan first.

## Appendix A - deadman-check.py

```python
#!/usr/bin/env python3
"""Dead man's switch (plan alerting-deadman-and-am-ha): alarm via DIRECT Telegram (runbooks/lib/notify.py,
no cluster in the path) when no FIRING Watchdog reached the Mac alert-bridge for --threshold seconds.
Run by launchd com.cberg.alert-deadman every 120 s. States: ok / bad / unknown (grace). Fail LOUD:
an internal error notifies (max hourly) and exits non-zero."""
import argparse, json, os, re, subprocess, sys, time, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from notify import notify  # notify(text, *, urgent=False) -> bool

LOGDIR = os.path.expanduser("~/.claude/logs")
BRIDGE = "http://127.0.0.1:8788/"
GRACE_S, REPEAT_S, NEED_BAD = 900, 3600, 2
MSG = {
    "no-watchdog": "🚨 Cluster alerting is SILENT: no firing Watchdog for {m} min. Prometheus or every Alertmanager "
                   "(or the whole cluster) may be down - nothing else will page. Check `kubectl get nodes` / Shelly plugs.",
    "never": "🚨 Alertmanager is not reaching the Mac: the alert-bridge got no Watchdog in {m} min since it started. "
             "Cluster may be down, or the AM -> 192.168.30.111:8788 path is broken.",
    "bridge-down": "🚨 Mac alert-bridge (127.0.0.1:8788) is not answering ({e}); cluster pages via the bridge are lost. "
                   "launchctl list | grep alert-bridge",
}

def load(path):
    try:
        with open(path) as f: return json.load(f)
    except FileNotFoundError: return {}
    except ValueError as e:
        print(f"state file unreadable ({e}); starting fresh"); return {}

def save(path, st):
    tmp = path + ".tmp"
    with open(tmp, "w") as f: json.dump(st, f)
    os.replace(tmp, path)  # atomic

def mac_uptime_s():
    out = subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True).stdout
    m = re.search(r"sec = (\d+)", out)
    return time.time() - int(m.group(1)) if m else 1e9

def parse_mute(v):
    m = re.fullmatch(r"(\d+)([mh])", v or "")
    if not m: raise SystemExit("--mute needs <n>m or <n>h, e.g. 30m / 2h")
    return int(m.group(1)) * (60 if m.group(2) == "m" else 3600)

def reading(threshold):
    """-> ('ok'|'bad'|'unknown', reason_key, detail)"""
    if mac_uptime_s() < GRACE_S: return "unknown", "mac-boot", ""
    try:
        d = json.load(urllib.request.urlopen(BRIDGE, timeout=5))
    except Exception as e:
        return "bad", "bridge-down", e.__class__.__name__
    age, up = d.get("last_watchdog_age_s"), d.get("uptime_s", 0)
    if age is None:
        return ("unknown", "bridge-boot", "") if up < GRACE_S else ("bad", "never", int(up // 60))
    return ("ok", "", int(age)) if age <= threshold else ("bad", "no-watchdog", int(age // 60))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--test", action="store_true")
    ap.add_argument("--threshold", type=int, default=900); ap.add_argument("--mute")
    ap.add_argument("--state", default=None)
    a = ap.parse_args()
    state = a.state or os.path.join(LOGDIR, "alert-deadman.dry.state" if a.dry_run else "alert-deadman.state")
    st, now = load(state), time.time()
    if a.test:
        ok = notify("cberg dead man's switch: TEST message (no action needed)", urgent=True)
        print("sent" if ok else "send FAILED"); sys.exit(0 if ok else 1)
    if a.mute is not None:
        st["mute_until"] = now + parse_mute(a.mute); save(state, st)
        print("muted until", time.ctime(st["mute_until"]), "- re-run with --mute again if a launchd run raced this write"); return
    kind, key, detail = reading(a.threshold)
    muted = st.get("mute_until", 0) > now
    msg = None
    if kind == "bad":
        st["bad"] = st.get("bad", 0) + 1
        if st["bad"] >= NEED_BAD and not muted and now - st.get("alarmed_at", 0) >= REPEAT_S:
            msg = MSG[key].format(m=detail, e=detail)
    elif kind == "ok":
        st["bad"] = 0
        if st.get("alarmed_at"):
            msg = "✅ Cluster alerting heartbeat is back (firing Watchdog arriving again)."
    # unknown: no alarm, no recovery, keep `bad` as is
    tag = (" would-alarm" if kind == "bad" else " would-recover") if (msg and a.dry_run) else ""
    print(f"{time.strftime('%FT%TZ', time.gmtime())} state={kind} {key} {detail} bad={st.get('bad', 0)}/{NEED_BAD} muted={muted}{tag}")
    if msg and (a.dry_run or notify(msg, urgent=(kind == "bad"))):  # dry-run: latch as if sent, so would-recover is testable
        if kind == "bad": st["alarmed_at"] = now
        else: st.pop("alarmed_at", None)
    st["checked_at"] = now
    save(state, st)

if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:  # fail LOUD: notify at most hourly, exit non-zero
        print("deadman-check ERROR:", repr(e))
        marker = os.path.join(LOGDIR, "alert-deadman.error-notified")
        try:
            if not os.path.exists(marker) or time.time() - os.path.getmtime(marker) > 3600:
                notify(f"⚠️ dead man's switch checker error: {e!r} - the cluster heartbeat is NOT being watched.", urgent=True)
                open(marker, "w").close()
        finally:
            sys.exit(2)
```

## Appendix B - com.cberg.alert-deadman.plist

The plist has the same shape as the INSTALLED `~/Library/LaunchAgents/com.cberg.alert-bridge.plist`,
not the repo copy, which lacks the env keys:

- `Label` com.cberg.alert-deadman;
- `ProgramArguments` = `/Users/mu/code/cberg-home-nextgen/.venv/bin/python3`, `/Users/mu/code/cberg-home-nextgen/runbooks/alert-watcher/deadman-check.py`;
- `StartInterval` 120 and `RunAtLoad` true, no `KeepAlive`;
- `EnvironmentVariables`: `PATH`, `SOPS_AGE_KEY_FILE`, `CBERG_OPS_ENV` with the installed bridge plist's values;
- `StandardOutPath` / `StandardErrorPath` `/Users/mu/.claude/logs/alert-deadman.log`.

The log grows ~720 lines/day. Add it to the existing Mac log rotation, or have the script truncate to
the last 5000 lines on the first run after 00:00 UTC (executor's choice; state which in the commit).
