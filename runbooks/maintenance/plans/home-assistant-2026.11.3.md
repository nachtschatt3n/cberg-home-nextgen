---
plan_id: home-assistant-2026.11.3
component: home-assistant
pr: 639
kind: image
current: "2026.11.2"
target: "2026.11.3"
update_type: patch
risk: medium                      # whole-house Recreate restart; integrations can break while the pod stays Ready
est_duration_min: 40              # +10 for the voice-link gate (SOP Step 9; up to ~25 extra with device repairs)
needs_reboot: false
post_apply_gates: [ha-voice-link]   # mandatory after every HA restart (docs/sops/home-assistant-updates.md Step 9)
capability_change: false
rollback_class: git-revert
security_ref: F-d0c18b47
finding_refs: [F-d0c18b47, F-5654e431, F-ec028485]
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/home-assistant
    - deployment/home-assistant
    - pvc/home-assistant-config   # not edited; written by HA on start
  shared:
    - home-assistant-smarthome    # automations are off during the restart
    - mqtt
    - public-edge
    - monitoring
depends_on: []
conflicts_with:
  - talos-linux-1.14.6
  - longhorn-1.13.0
  - flux-reconciler-impersonation
  - helm-drift-detection
  - flux-oci-chart-sources
  - otbr-0.5.0
  - teslamate-4.5
  - trmnl-ha-0.15.1
  - frigate-reolink-go2rtc-flv
  - postgres-digest-refresh-2026-11
  - kube-prometheus-stack-93.3.0
sops_refs:
  - docs/sops/home-assistant-updates.md
  - docs/sops/application-update.md
  - docs/sops/verification-contents-not-shape.md
status: draft
window: null
generated: "2026-11-29"
premises:
  - id: live-2026-11-2-recreate
    why: "Plan assumes this delta and a Recreate strategy (RWO volume)."
    run: >-
      kubectl get deploy home-assistant -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}{" "}{.spec.strategy.type}'
    expect_exact: "ghcr.io/home-assistant/home-assistant:2026.11.2 Recreate"
  - id: git-pins-twice
    why: "App and certifi-patch init pins move together."
    run: >-
      grep -c 'tag: 2026.11.2' kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml
    expect_exact: "2"
  - id: hr-ready
    why: "A failing release would mask the result."
    run: >-
      kubectl get helmrelease home-assistant -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: config-volume-healthy
    why: "Restore contingency rests on this volume and its backup."
    run: >-
      kubectl get volume home-assistant-config -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
needs_replan: "premise-fail: live-2026-11-2-recreate: got 'ghcr.io/home-assistant/home-assistant:2026.11.3 Recreate', want exactly 'ghcr.io/home; git-pins-twice: got '0', want exactly '2'"
needs_replan_since: "2026-12-01"
---

# home-assistant 2026.11.2 -> 2026.11.3

## 1. Summary and why held

Patch bump of both image pins. Security driver: F-d0c18b47 (detail in the DB only).
There is no policy hold. It was merged and reverted twice:

- #621, reverted c23639da4: `ha-integration` gate reported onkyo
  `switch.vsx_1131_mute_*` entities gone.
- #636, reverted e33ae8140: batch health gate, mealie-shopping-sync connection
  refused during the HA restart (F-5c26f490).

**The entity loss is not an upstream change.** Measured 2026-11-29:

- `compare 2026.11.2...2026.11.3` (76 files) touches no `components/onkyo/` file;
  `manifest.json` (so also the library pin) and `switch.py` have identical blob
  SHAs at both tags. The release notes have no onkyo entry.
- The mute switches are created lazily: `ChannelMutingCoordinator._update_callback`
  adds them only after the receiver sends a channel-muting status (queried on
  connect and after main-zone power-on). A HA restart while the receiver does not
  answer leaves them unprovided.
- Live **on 2026.11.2**, after the second revert: all mute switches are
  `unavailable` with `restored: true`, and `integration_entities('onkyo')` returns
  only the two media players. Receiver media players read `off`.

So the gate saw a restart artifact (inference for the 11-28 run itself: the
receiver's state at that moment was not recorded). It can recur on any restart
or version.

**Hold needed: none.** Do not add a deny/max rule for 2026.11.3 (this answers the
action proposed in F-ec028485); it would delay the security fix and not address
the cause. Not established: whether the integration gate passed on the #636 run.

The auto lane may merge #639 again before this plan gets a window. If live is
already 2026.11.3 and stayed, retire this plan.

No recorder or storage migration is expected: the upstream diff has no file under
`components/recorder/` or any storage path.

## 2. Pre-checks

```bash
cd /Users/mu/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py home-assistant-2026.11.3 --require-premises
gh pr view 639 --json state,mergeable,statusCheckRollup,files     # OPEN, MERGEABLE, green, one file
kubectl get volume home-assistant-config -n storage -o jsonpath='{.status.lastBackupAt}{"\n"}'   # < 26h old
python3 runbooks/lib/ha-integration-gate.py snapshot --out /tmp/ha-2026.11.3-snap.json   # must exit 0
python3 -c "import json;d=json.load(open('/tmp/ha-2026.11.3-snap.json'));print([e for e in d['domains']['onkyo']['e']])"
```

Record whether the last line lists any `switch.vsx_1131_mute_*`. If it does, the
receiver answered since the last start and gate 4.1 may report them gone (see 4.2).
Do not power the receiver on or off for this plan.

## 3. Steps

1. `gh pr merge 639 --squash`
2. `git pull --rebase`, then `grep -c 'tag: 2026.11.3' kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml` must print `2`.
3. Wait for the Flux webhook rollout (Recreate; HA is down for a few minutes).

`*/5` CronJob `office/mealie-shopping-sync` calls HA and can leave Failed pods
during the restart. That alone is not a regression; gate 4.3 decides. Do not run
this in one health-gated batch with other updates.

## 4. Verification

CONTENTS ASSERTION: the running core reports 2026.11.3 and every previously
healthy config entry and entity is still provided.

CONTROL: metric kube_deployment_status_replicas_available — 1 for home-automation/home-assistant after the roll

```bash
kubectl get pod -n home-automation -l app.kubernetes.io/name=home-assistant -o jsonpath='{..status.containerStatuses[*].image}{"\n"}'
kubectl exec -n home-automation deploy/home-assistant -c app -- cat /config/.HA_VERSION   # 2026.11.3
python3 runbooks/lib/ha-integration-gate.py compare --snapshot /tmp/ha-2026.11.3-snap.json --settle 300
```

- **4.1** Gate exit 0 = PASS. Exit 2 = not verified, never a pass.
- **4.1a Voice link (mandatory, `docs/sops/home-assistant-updates.md` Step 9).**
  Run after the integration gate. `MERGED_AT` is the UTC time the bump was
  pushed (stamp `MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)` right after the push
  in section 3); the gate waits for the rollout's HA start, then 6.5 min:

  ```bash
  python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --not-before "$MERGED_AT" --record /tmp/home-assistant-2026.11.3-voice.json; echo "voice rc=$?"
  ```

  Exit 0 = PASS or REPAIRED. **Exit 1 = FAIL: roll back (section 5).** Exit 2 =
  UNKNOWN: the gate has notified; do NOT roll back on an unknown. The only
  repair is the gate's own per-device restart button; never restart HA core as
  a repair. Record the gate's last stdout line (`HA-VOICE-LINK: ...`) in
  `autonomy-record.py record --notes` and keep the `--record` JSON with the run
  notes.
- **4.2** Exit 1 is tolerated only if EVERY row is `entity-gone`, integration
  `onkyo`, entity `switch.vsx_1131_mute_*`, and both checks hold: the onkyo config
  entry is `loaded`, and `media_player.vsx_1131` exists without `restored: true`
  (read via `hactl`). Any other row, including another onkyo entity: roll back.
- **4.3** After HA is up, the newest `mealie-shopping-sync` Job must be Complete:
  `kubectl get jobs -n office --sort-by=.metadata.creationTimestamp | grep mealie-shopping-sync | tail -3`.
  A run that started after HA was ready and still fails: roll back.
- **4.4** Run the custom-code checks of `docs/sops/home-assistant-updates.md`.

On success close F-d0c18b47, F-5654e431 and F-ec028485 with the merge commit.

## 5. Rollback

1. `git log --format='%h %s' -3 -- kubernetes/apps/home-automation/home-assistant/app/helmrelease.yaml`
2. `git revert <merge-sha>` and push.
   Stamp `REVERTED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)` at the push. The revert
   is itself an HA restart, so once it has rolled out run the voice-link gate
   in its rollback form (replaces 4.1a):

   ```bash
   python3 runbooks/lib/ha-voice-link-gate.py run --apply --notify --after-rollback --not-before "$REVERTED_AT" --record /tmp/home-assistant-2026.11.3-voice-rollback.json; echo "voice rc=$?"
   ```

   Exit 0 = pass. Exit 1 or 2 = the gate has already notified; NO second
   rollback and NO HA core restart. Record the gate's last line
   (`HA-VOICE-LINK: ... (after rollback)`) in `autonomy-record.py record --notes`.
3. Confirm `.HA_VERSION` reads 2026.11.2 and rerun the gate compare (4.2 applies).
4. Only if an entry shows `migration_error`, the git revert is not enough: stop and
   restore `/config` from backup per `docs/sops/home-assistant-updates.md` (operator present).

## 6. Interference notes

- One Recreate restart of the whole smart home; serialize with the plans in
  `conflicts_with` and with any Prometheus restart.
- Repo corrections, not made by this plan: (a) `ha-integration-gate.py` should
  handle the lazily created onkyo mute switches (narrowly; a blanket tolerance for
  `restored` entities would hide real removals), else HA bumps can keep reverting;
  (b) F-5c26f490 recurred on 2026-11-29 despite a70044f9b (2026-11-28), so the
  health-gate false positive is not fully fixed.
