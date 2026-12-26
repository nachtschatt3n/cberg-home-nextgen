---
plan_id: dashcast-1.6.88
component: dashcast
pr: 647                               # Renovate, OPEN, MERGEABLE, 3/3 checks SUCCESS, head ce5875cb, helmrelease.yaml +1 -1 (read 2026-12-26)
kind: image
current: "v1.6.64@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1"
target: "v1.6.88@sha256:6ae20e6ba9301905106d5967e72bdd4d176e9e84efcbf1098fd3af18e317d2ec"
update_type: patch
risk: low                             # stateless (emptyDir only), 1 replica, LAN-only TCP, exact git-revert rollback; the one real delta is
                                      # the bundled headless Chrome 159 -> 160, which upstream CI drives inside the image (section 1.2)
est_duration_min: 20                  # pre-checks 4, merge + reconcile + pull + Recreate 6, gates 5, margin 5. A failed roll adds about 10
needs_reboot: false
touches:
  namespaces: [home-automation]
  resources:
    - helmrelease/dashcast            # values.controllers.dashcast.containers.app.image.tag, one line
    - deployment/dashcast             # Recreate: no pod while the new image is pulled and Chrome starts
    - service/dashcast                # LoadBalancer 192.168.55.32:9555, unchanged; V4 opens one TCP connection to it
    - prometheusrule/dashcast-alerts  # read only (ns monitoring)
  shared: [monitoring]                # section 4 reads Prometheus. No Gateway, Authentik, Longhorn, CIFS or HA change
depends_on: []
conflicts_with:                       # window-level conflicts only; both directions are enforced by the scheduler
  - app-template-5.4.0                # why: edits the same HelmRelease (chart version); a failed upgrade could not be attributed
  - helm-drift-detection              # why: edits the same HelmRelease, and its gate requires that no other Helm upgrade runs
exclusive: false
security_ref: F-f2a16439              # detail on the finding record only
capability_change: false              # no env, flag, port, route, permission or protocol change; the one source change is a stricter check of
                                      # DASHCAST_PAGES, which we do not set (premise dashcast-no-optional-env)
rollback_class: git-revert
finding_refs: [F-f2a16439, F-05b918e6]  # security row and version-drift row for v1.6.64 -> v1.6.88
status: draft
window: null
premises:
  - id: dashcast-live-image
    why: "Bump and rollback both start from v1.6.64. A v1.6.88 string means it is already applied: report and retire, do not run."
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "ghcr.io/huskerminion/techo5-dashcast:v1.6.64@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1"
  - id: dashcast-repo-pin
    why: "PR 647 edits exactly this line. 0 means the pin moved and the PR diff in section 3 is wrong."
    run: grep -c "v1.6.64@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1" kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml
    expect_exact: "1"
  - id: dashcast-hr-ready
    why: "A release that is failing or rolling back before the change makes a later failure unattributable."
    run: kubectl get helmrelease dashcast -n home-automation -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: dashcast-ready-replicas
    why: "The baseline needs a healthy pod. Empty output (none ready) also fails."
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.status.readyReplicas}'
    expect_exact: "1"
  - id: dashcast-strategy-recreate
    why: "The downtime estimate and the single-pod selectors in section 4 assume Recreate."
    run: kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: dashcast-no-optional-env
    why: >-
      v1.6.88 refuses to start on a DASHCAST_PAGES entry that has a port but no host. We set only DASHCAST_KEY of the DASHCAST_*
      names (key names only, no values are printed). 2 or more means somebody added one: re-read section 1.2 first.
    run: kubectl describe secret dashcast-secret -n home-automation | grep -c DASHCAST_
    expect_exact: "1"
  - id: dashcast-service-vip
    why: "V4 connects to this address. Any other value means the LoadBalancer is not in its known state."
    run: kubectl get svc dashcast -n home-automation -o jsonpath='{.status.loadBalancer.ingress[0].ip}'
    expect_exact: "192.168.55.32"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-26"
---

# dashcast v1.6.64 -> v1.6.88

## 1. Summary & why held

dashcast (folder `dashcast/` of HuskerMinion/techo5, MIT) runs one headless Chrome that renders Home Assistant dashboards and
streams them to TECHO5 screens over an encrypted TCP protocol on :9555. Ours is
`kubernetes/apps/home-automation/dashcast/app/helmrelease.yaml`: app-template 5.3.0, 1 replica, Recreate, no PVC, LAN-only.
Upstream publishes the image, so the remedy is a tag bump, never a rebuild.

**Why it was held.** Two reasons, neither a breaking change:

1. The release notes could not be verified. PR 647 carries none, and the upstream notes describe the whole TECHO5 device firmware.
2. Earned autonomy could not cover for that: the ledger reads 0 green / 1 revert in 90 days. Section 1.3 explains the revert.

> **Security driver: detail withheld from this public repo.**
> Tracked as **F-f2a16439**. Detail lives on the finding record: `runbooks/policy-cli.py finding show F-f2a16439`.
> See `docs/sops/vulnerability-disclosure.md` before adding any vulnerability detail here.

### 1.1 Target (read 2026-12-26)

- v1.6.88 is the newest stable release: GitHub `releases/latest` returns it, not a draft or prerelease, published
  2026-12-25T11:03:37Z. The registry tags `v1.6.88` and `latest` both resolve to the target digest.
- `gh attestation verify` passes for that digest: built by upstream `.github/workflows/dashcast.yml` at `refs/tags/v1.6.88`.
- The 24 h patch cooldown ends 2026-12-26T11:03:37Z, so every nightly from 2026-12-27 is past it.

### 1.2 What changes

Compared by git tree of `dashcast/` at both tags, not by release notes:

- **Server source: one condition.** `pages.go` now refuses a `DASHCAST_PAGES` address with a port but no host (the v1.6.87 note
  "an address with only a port is refused"). We do not set `DASHCAST_PAGES`. The other two changed files are a test and the
  README. `go.mod`, the Dockerfile and the image workflow are identical.
- **Image config: identical** (user 65534, entrypoint, `HOME`, `LISTEN`, ports), read from the registry for amd64.
- **Bundled Chrome: 159.0.8154.59 -> 160.0.8195.45.** This is the real runtime change. The new base layer also adds the Mesa/LLVM
  software-graphics libraries, about 75 MB more to pull. dashcast starts Chrome with the GPU disabled.
- Everything else in the v1.6.65 to v1.6.88 notes is device firmware. This plan updates no device.

Upstream CI run 51767772472 (tag v1.6.88) passed its step "Test inside the image". It starts the shipped Chrome in the built image,
opens tabs, re-shows a parked tab and types into a field, and nothing is published if it fails. It does not cover our real
dashboards or our read-only root filesystem. V2 covers the filesystem, V5 covers the dashboards.

### 1.3 The one revert in the ledger was not a dashcast fault

- Ledger row 238: v1.6.54, PR #591, `reverted`, 2026-11-26. The merge is `f37a264bb`, the revert `1944427d0`.
- The nightly 2026-11-26 `window_runs` note gives the cause: Step 0 merged 12 PRs, the health gate failed, and the engine reverted
  all 12. It calls the gate failure a false positive: a `mealie-shopping-sync` job failed while Home Assistant restarted in the
  same batch, and the openclaw release was still upgrading. Tracked as F-5c26f490. dashcast is not named.
- Later versions ran cleanly: v1.6.57 (`28113b56f`) and v1.6.64 (`e2fd9ab43`), the latter live since 2026-12-08.
- "0 green" is also an artefact: four green Step 0 applies precede the revert, and a revert resets the count.

**How this plan answers it.** dashcast runs as its own change with gates that read only dashcast, so an unrelated failure in
the window cannot revert it, and a revert here means dashcast itself failed.

Not part of the window: the ledger row can be re-attributed with `runbooks/autonomy-record.py component-void --id 238`. That is a
decision for the operator or the sweep. This plan neither needs nor performs it.

### 1.4 Live baseline (2026-12-26)

- One pod, 0 restarts, started 2026-12-18, 55 Mi now and 64 Mi at most over 7 days (limit 1 Gi). No dashcast alert.
- **No screen has connected to this pod since it started.** Its whole log was the `dashcast ready` line. So nobody is likely to
  notice the interruption, and also no screen will exercise the new version by itself (V5).
- dashcast log lines do not reach Elasticsearch: `logs-generic-default` holds none, while other pods of the namespace are there. The
  gates therefore read `kubectl logs`.

## 2. Pre-checks

Run from the repo root. Any mismatch is a STOP: change nothing and report.

1. Premises: `.venv/bin/python3 runbooks/plan-premises.py dashcast-1.6.88 --require-premises` prints only PASS.
2. The PR still proposes exactly this target:

   ```bash
   gh pr view 647 --json state,mergeable --jq '.state+" "+.mergeable'     # OPEN MERGEABLE
   gh pr diff 647 | grep -E '^[+-] '
   ```

   Expected: exactly these two lines. If Renovate has moved the PR to a newer tag, STOP. This plan covers v1.6.88 only.

   ```
   -              tag: v1.6.64@sha256:ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1
   +              tag: v1.6.88@sha256:6ae20e6ba9301905106d5967e72bdd4d176e9e84efcbf1098fd3af18e317d2ec
   ```

3. The digest is still the one upstream attested (exit 0; any other digest or a missing attestation exits non-zero):

   ```bash
   gh attestation verify oci://ghcr.io/huskerminion/techo5-dashcast@sha256:6ae20e6ba9301905106d5967e72bdd4d176e9e84efcbf1098fd3af18e317d2ec --repo HuskerMinion/techo5 --format json >/dev/null; echo "rc=$?"
   ```

4. Home Assistant is up: `kubectl get deploy home-assistant -n home-automation` shows READY 1/1. If Step 0 has just restarted it,
   wait until it is Ready, because dashcast asks it about its token at startup.

## 3. Steps

1. Merge the PR. Do not hand-edit the tag.

   ```bash
   gh pr merge 647 --squash --subject "fix(container): update ghcr.io/huskerminion/techo5-dashcast ( v1.6.64 → v1.6.88 ) (#647)"
   MERGE_SHA=$(gh pr view 647 --json mergeCommit --jq .mergeCommit.oid); echo "$MERGE_SHA"
   git pull --rebase --autostash origin main
   git show --stat --format=%s "$MERGE_SHA"     # one file: dashcast/app/helmrelease.yaml, 1 insertion, 1 deletion
   ```

   If the merge is refused, STOP and report. Do not work around it.

2. Flux reconciles from the webhook. Wait for the new image in the Deployment first, because `rollout status` right after a push
   passes on the old generation:

   ```bash
   for i in $(seq 1 60); do kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}' | grep -q '@sha256:6ae20e6b' && break; sleep 10; done
   kubectl get deploy dashcast -n home-automation -o jsonpath='{.spec.template.spec.containers[0].image}'; echo
   kubectl rollout status deploy/dashcast -n home-automation --timeout=5m
   ```

   Still v1.6.64 after 10 minutes, and never seen at v1.6.88: Flux did not apply it, or Helm already rolled it back. Read
   `kubectl describe helmrelease dashcast -n home-automation`. A failed upgrade there goes to section 5. No attempt at all is a
   Flux problem: report it, do not revert.

3. Run section 4, V1 to V4. Record V5 and V6 as pending.

## 4. Verification

V1 to V4 decide in the window. A failure of any of them goes to section 5. "Could not measure" (Prometheus or the API not
answering) is not a failure: retry, then report it as unknown without reverting.

- **V1 the new image runs.**

  ```bash
  kubectl get pod -n home-automation -l app.kubernetes.io/name=dashcast -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[0].imageID}{" ready="}{.status.containerStatuses[0].ready}{" restarts="}{.status.containerStatuses[0].restartCount}{"\n"}{end}'
  ```

  PASS: one line, imageID ends in `@sha256:6ae20e6ba9301905106d5967e72bdd4d176e9e84efcbf1098fd3af18e317d2ec`, `ready=true restarts=0`.
  FAIL prints the old `ea58416c` digest, `ready=false` or a restart count above 0.

- **V2 Chrome 160 started under our pod settings.**

  ```bash
  kubectl logs deploy/dashcast -n home-automation | grep -c 'msg="dashcast ready"'                                      # 1
  kubectl logs deploy/dashcast -n home-automation | grep -ciE 'level=ERROR|panic|starting the browser failed|listening failed|could not ask Home Assistant'   # 0
  ```

  CONTENTS ASSERTION: Chrome runs inside the new pod — measured by the `dashcast ready` line, compared to the same single line on the
  v1.6.64 pod. In `main.go` the browser is started before the port is opened and before that line is written; if Chrome cannot
  start, the process logs `starting the browser failed` and exits 1, so the line cannot appear. If the only
  hit is `could not ask Home Assistant`, the token check at startup did not get an answer: it is a FAIL if HA was Ready when the pod
  started. If HA was restarting, report it and do not revert.

- **V3 no crash signal in Prometheus**, at least 5 minutes after the pod became Ready:

  ```bash
  kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19097:9090 >/dev/null 2>&1 & PF=$!; sleep 3
  for q in 'kube_pod_container_status_restarts_total{namespace="home-automation",pod=~"dashcast-.*"}' 'ALERTS{alertname=~"Dashcast.*",alertstate="firing"}'; do curl -s -G http://127.0.0.1:19097/api/v1/query --data-urlencode "query=$q" | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print(len(r), [(x["metric"].get("pod"), x["metric"].get("alertname"), x["value"][1]) for x in r])'; done; kill $PF 2>/dev/null
  ```

  PASS: the first line lists the NEW pod with value `0` (an empty list is "could not measure", not a pass), the second is `0 []`.

  CONTROL: metric kube_pod_container_status_restarts_total — series present for the new pod, value 0
  CONTROL: alertname DashcastPodNotReady — not firing
  CONTROL: alertname DashcastPodCrashLooping — not firing
  CONTROL: alertname DashcastPodRestarted — not firing

- **V4 a LAN client reaches the server.** From the Mac, after V2:

  ```bash
  nc -z -G 3 192.168.55.32 9555; echo "nc=$?"; sleep 12
  kubectl logs deploy/dashcast -n home-automation | grep 'failed the handshake' | tail -1
  ```

  PASS: `nc=0` and one new WARN with `err=EOF`. The WARN is this probe, which opens a connection and sends no key: it proves the
  request reached dashcast itself. Measured on v1.6.64 on 2026-12-26 with exactly this result. FAIL: `nc=1`. If `nc=0` but no WARN
  appears, wait a minute and repeat once, because dashcast logs at most one such line per minute.

- **V5 a real dashboard on a real screen (pending, not a window gate).** No gate above renders one of our dashboards. When someone
  is at a screen that uses dashcast, open its dashboard and look at it: the picture appears and follows a touch. Then
  `kubectl logs deploy/dashcast -n home-automation` shows `device connected` and no `opening the dashboard failed`. No screen has
  used dashcast since 2026-12-18, so a missing line is not a failure. A broken picture is: run section 5.

- **V6 after about 24 h (soak):** repeat V1 and V3, and
  `kubectl top pod -n home-automation -l app.kubernetes.io/name=dashcast` stays below 300 Mi with no screen connected (64 Mi peak
  before). More than that, or an OOMKilled restart, is a FAIL to report. Upstream allows about 150 to 250 MB for each connected screen.

**Findings.** F-05b918e6 and F-f2a16439 are keyed to v1.6.64 and should close on the next sweep. The sweep then rates v1.6.88 on
its own. It is the newest upstream tag, so whatever it reports follows the already-newest rule in `CLAUDE.md`. The assessment of
the target belongs on the finding record, not here. Retire this file per `plans/README.md` after V6.

## 5. Rollback

Nothing here is forward-only: no PVC, no database, no device change. A revert restores the exact previous image.

1. ```bash
   git pull --rebase --autostash origin main
   MERGE_SHA=$(gh pr view 647 --json mergeCommit --jq .mergeCommit.oid); echo "$MERGE_SHA"
   git revert --no-edit "$MERGE_SHA"
   git show --stat HEAD      # only dashcast/app/helmrelease.yaml, and the subject is this revert
   git push origin main
   ```

2. Confirm: wait with the loop of section 3 step 2, using `'@sha256:ea58416c'`. Then V1 with the digest
   `ea58416c4e2715b0d2a0effed53850db4dabbcc48552327e0398f3bc1351c8c1`, V2, V4, and
   `kubectl get helmrelease dashcast -n home-automation` READY True.
3. If the upgrade never became Ready, Helm rolls back by itself (`strategy: rollback`, 3 retries). The git revert is still needed,
   otherwise the next reconcile tries v1.6.88 again.
4. Record which gate failed and its output on F-f2a16439, which stays open. Report it as a genuine dashcast failure, unlike the
   2026-11-26 revert.

## 6. Interference notes

- **Downtime:** the old pod stops before the new image is pulled, so dashcast is away for the pull (about 275 MB compressed)
  plus a few seconds. Only streamed dashboards are affected. Home Assistant does not depend on dashcast, and nothing here restarts it.
- **Run order, not a conflict:** run it after anything that restarts Home Assistant (Step 0 included), once HA is Ready, otherwise
  V2 can show a token warning that is not dashcast's fault.
- `n8n-2.50.20` and `music-assistant-server-2.11.2` share the namespace but no object. They can share a night with this plan.
- Node, CNI, storage and etcd plans are not listed: dashcast has no volume, and those plans are exclusive or guard their own slot.
- After this lands, `app-template-5.4.0` meets a new image line in the same file. It edits only the chart version line.
