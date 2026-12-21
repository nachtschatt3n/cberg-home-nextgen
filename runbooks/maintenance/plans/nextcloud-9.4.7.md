---
plan_id: nextcloud-9.4.7
component: nextcloud-chart              # NOT bare `nextcloud`: that name key also matches held image PR #731 (dep `nextcloud`), and
                                      # load order then filed #731 against THIS plan (STALE vs 35.0.4) instead of nextcloud-notify-push-35.0.4.
                                      # PR #764 still resolves here via `pr: 764` (measured with maintenance-plan.py, 2026-12-20).
pr: 764                               # Renovate `fix(helm): update nextcloud ( 9.4.6 → 9.4.7 )`, OPEN, MERGEABLE, 1 file / 1 line,
                                      # checks Flate Render Gate + Flux Local Diff green (gh pr view/diff 764, 2026-12-20)
kind: chart
current: "9.4.6"                       # chart; appVersion 35.0.3 (label only - the server image is pinned in values)
target: "9.4.7"                        # chart; appVersion label only. Kept a bare chart version ON PURPOSE: a server-image version token here
                                      # made maintenance-plan.py match Renovate PR #731 (the image PR) to THIS file instead of the image plan.
update_type: patch                    # chart patch, metadata only: upstream changed ONLY Chart.yaml appVersion 35.0.3 -> 35.0.4 + version (1.2)
risk: low                             # MEASURED (1.2): with OUR values the render differs on 7 objects, 28 metadata-label lines, ZERO pod-template
                                      # lines; the image is pinned in values, so no entrypoint rsync / occ upgrade can run. Precedent: the
                                      # 9.4.4 -> 9.4.6 label-only bump of 2026-12-01 created no ReplicaSet (1.4).
est_duration_min: 20                  # pre-checks + baseline 7, merge + reconcile 4, gates 6, slack 3
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/nextcloud                    # chart.spec.version 9.4.6 -> 9.4.7 (one line) -> one helm revision
    - deployment/nextcloud                     # metadata labels only; pod template unchanged => NO rollout (gate G2 proves it)
    - deployment/nextcloud-metrics             # metadata labels only
    - cronjob/nextcloud-cron                   # metadata labels only; jobTemplate unchanged
    - service/nextcloud                        # metadata labels only (selector unchanged)
    - service/nextcloud-metrics                # metadata labels only
    - configmap/nextcloud-config               # metadata labels only; data unchanged (Reloader keys on data, 1.4)
    - configmap/nextcloud-phpconfig            # metadata labels only; data unchanged
    - statefulset/nextcloud-mariadb            # NOT changed: subchart mariadb-20.5.5 in both charts, byte-identical render (1.2)
  shared: [monitoring]                         # G5 reads Prometheus (nextcloud_up). No gateway/envoy, storage, CNI or DNS operation.
depends_on:
  - nextcloud-notify-push-35.0.4      # lockstep ORDER: the image moves to 35.0.4 first, then the chart whose appVersion is 35.0.4.
                                      # Preferred path is to FOLD this one line into that plan's close-out commit (1.3); then this plan is superseded.
conflicts_with:
  # Narrowed per README rule 4 (2026-12-14): only same-object / layer-swap conflicts. Reverse refs NOT yet present in those files (see 6).
  - bitnamilegacy-exit-nextcloud-db   # (a) same helmrelease/nextcloud: its A0/A1 commits rewrite this HR and its rollback restores this file
  - flux-oci-chart-sources            # (a) stage 5 replaces chart.spec.version (the exact line edited here) with a chartRef
  - helm-drift-detection              # (a) writes spec.driftDetection onto helmrelease/nextcloud; two edits of one HR in one slot
exclusive: false
security_ref: null                    # none: the open server-image security row is answered by the IMAGE bump (nextcloud-notify-push-35.0.4), not by labels
capability_change: false              # label/metadata-only render diff; no image, value, template, route, permission or exposure change
rollback_class: git-revert            # nothing forward-only: no pod start, no occ, no DB write; revert restores the 9.4.6 labels (5)
finding_refs: [F-45b00114]            # version row "nextcloud: chart 9.4.6 → 9.4.7 (patch)", status new, last seen 2026-12-20
                                      # (policy-cli finding list --grep nextcloud). NOT claimed here: F-46ece679 (mariadb row, owned by
                                      # bitnamilegacy-exit-nextcloud-db), F-9f9abd34 / F-4a9d6631 / F-28a97f50 (35.0.4 image rows, owned by
                                      # nextcloud-notify-push-35.0.4).
review: null
status: superseded                    # 2026-12-21: FOLDED into nextcloud-notify-push-35.0.4 step 3.6 (one line, its close-out commit), the
                                      # preferred path of 1.3. Label-only claim re-verified by plan-reviewer 2026-12-21 (helm template diff = 28 label lines, 7 objects).
superseded_by: nextcloud-notify-push-35.0.4
window: null                          # requested: the SAME attended window as nextcloud-notify-push-35.0.4, immediately after it (or folded
                                      # into it, 1.3). Standalone it is nightly-compatible: no restart, no interruption, git-revert.
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/auto-update.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-12-20"
premises:
  # Run from the REPO ROOT. All PASS as measured 2026-12-20; each fails when the state it guards drifts.
  - id: chart-is-9.4.6
    why: >-
      The plan moves 9.4.6 -> 9.4.7. 9.4.7 here means #764 already landed (plan moot, retire it); an empty read means flux-oci-chart-sources moved
      this HR to a chartRef (re-plan: the line this plan edits no longer exists).
    run: kubectl get helmrelease nextcloud -n office -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "9.4.6"
  - id: manifest-pin-is-9.4.6-exactly-once
    why: Step 3.1b rewrites exactly one line. 0 = already changed or reshaped; 2 = a second chart pin appeared.
    run: "grep -c -e '^      version: 9\\.4\\.6$' kubernetes/apps/office/nextcloud/app/helmrelease.yaml"
    expect_exact: "1"
  - id: deployed-revision-is-9.4.6
    why: >-
      G1 proves the upgrade by history[0] flipping to 9.4.7. If history[0] is not a deployed 9.4.6 today (a failed or pending upgrade), the
      baseline is not a settled release and G1 could misread.
    run: kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}'
    expect_exact: "9.4.6 deployed"
  - id: seven-chart-objects-on-9.4.6
    why: >-
      G3 (the contents gate) counts exactly these 7 objects flipping to nextcloud-9.4.7. Another count means the chart renders a different
      object set than measured in 1.2 and G3's expected value is wrong.
    run: kubectl get deploy,svc,cm,cronjob -n office -l helm.sh/chart=nextcloud-9.4.6 -o name | wc -l
    expect_exact: "7"
  - id: server-image-is-35.0.3-or-35.0.4
    why: >-
      The plan runs after the image plan (35.0.4) and must never be the thing that moves the image. 35.0.3 is today's value (dependency not yet
      run; 2.1 then refuses to proceed); any other version means a different job: re-plan.
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_matches: 'nextcloud:35\.0\.[34]@sha256:[0-9a-f]{64}$'
  - id: mariadb-subchart-label-unchanged
    why: >-
      1.2 shows the bundled MariaDB StatefulSet renders identically under 9.4.7 because both charts carry subchart mariadb-20.5.5. A different
      live label means the DB side moved (e.g. bitnamilegacy-exit-nextcloud-db ran) and that claim must be re-measured.
    run: kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.metadata.labels.helm\.sh/chart}'
    expect_exact: "mariadb-20.5.5"
  - id: app-pod-ready-both-containers
    why: Pre-state must be a settled pod (nextcloud + worker). occ-level state needs kubectl exec, which the runner refuses; that is pre-check 2.1.
    run: kubectl get pods -n office -l app.kubernetes.io/component=app -o jsonpath='{.items[*].status.containerStatuses[*].ready}'
    expect_exact: "true true"
---

# nextcloud-9.4.7 - Nextcloud chart 9.4.6 -> 9.4.7 (metadata only), after the 35.0.4 image

## 1. Summary & why held

### 1.1 Attribution: what the coverage group contains, and what is excluded

Coverage reported two members for group `nextcloud-9.4.7`. I checked which live container runs which image before planning anything
(memory rule: never bump from an unlabeled X -> Y):

| Member as reported | What it actually is (live, 2026-12-20) | In this plan? |
|---|---|---|
| chart `nextcloud` 9.4.6 -> 9.4.7 | `helmrelease/nextcloud` `spec.chart.spec.version: 9.4.6`, history[0] `9.4.6 deployed`; PR #764 | **yes** |
| image `bitnamilegacy/mariadb` `11.8.3@sha256:ada2a782…` -> `12.0.2`, "component nextcloud" | the chart's **bundled MariaDB subchart**: `statefulset/nextcloud-mariadb` runs `docker.io/bitnamilegacy/mariadb:11.8.3@sha256:ada2a782…` (label `helm.sh/chart: mariadb-20.5.5`), pinned in `helmrelease.yaml` line 452 under `mariadb.image.tag`. The Nextcloud SERVER (`deployment/nextcloud` containers `nextcloud` + `worker`, `cronjob/nextcloud-cron`, `deployment/nextcloud-notify-push`) runs `nextcloud:35.0.3@sha256:8b59ac6b…`. | **NO - excluded** |

The MariaDB row is a **server MAJOR 11 -> 12 datadir step** on the household file server's database, unrelated to a chart label bump, and it
is already decided in its own lane:
- `nextcloud-12.0.2` (status `executed`, Part A): 12.0.2 was DECLINED - PR #479 closed, Renovate disabled for `bitnamilegacy`
  (`.github/renovate.json5` line 543ff, commit 2377ab55f). 12.0 is a non-LTS line and the registry is archived.
- `bitnamilegacy-exit-nextcloud-db` (status `draft`, needs-fix): the real remedy (Docker Official `mariadb:11.8.x` on a new volume). It owns
  finding F-46ece679, the row coverage keeps attaching here.
This plan does **not** touch `mariadb.image.tag`, and the render in 1.2 proves the chart bump does not touch the StatefulSet either.

### 1.2 What chart 9.4.7 changes (measured 2026-12-20)

Upstream index (`https://nextcloud.github.io/helm/index.yaml`): 9.4.7, appVersion 35.0.4, created 2026-12-18T12:01Z, dependencies
`postgresql:16.7.4 mariadb:20.5.5 redis:21.1.3 collabora-online:1.3.9` - identical to 9.4.6 (2026-11-25, appVersion 35.0.3). It is the newest
entry. `helm pull` of both and `diff -r`: the only differences are in `Chart.yaml`:

```
< appVersion: 35.0.3        > appVersion: 35.0.4
< version: 9.4.6            > version: 9.4.7
```

`helm template nextcloud <chart> -n office -f <values from helmrelease.yaml>` for both: rc 0, 1459 lines each; the diff is exactly 28 lines =
`app.kubernetes.io/version "35.0.3" -> "35.0.4"` and `helm.sh/chart nextcloud-9.4.6 -> nextcloud-9.4.7` on the top-level `metadata.labels`
of 7 objects (Deployment nextcloud, Deployment nextcloud-metrics, CronJob nextcloud-cron, Service nextcloud, Service nextcloud-metrics,
ConfigMap nextcloud-config, ConfigMap nextcloud-phpconfig). **No pod-template / jobTemplate label, no image, no env, no ConfigMap data, no
selector changes** (checked per object with a parser, not by eye). Every rendered `image:` line is identical in both renders; the app image
comes from `values.image.tag`, so the chart's appVersion can never move it.

### 1.3 Why held, and the lockstep question

Held by the `*nextcloud*` deny rule (`runbooks/auto-update-policy.yaml`): "chart+image must bump together and run occ migrations (Mail
custom_app / stuck-maintenance trap) — operator-supervised only." For THIS member the occ half is false: the chart cannot move the pinned image,
so no entrypoint rsync and no `occ upgrade` run. The lockstep half is real in one sense: 9.4.7 exists *because* upstream shipped server
35.0.4, and the image plan `nextcloud-notify-push-35.0.4` (PR #731, draft, needs-fix) was written when no 35.0.4 chart existed. Its pre-check 2.2
says, verbatim: "ANY other value = a newer chart: read its appVersion; if 35.0.4, re-plan to take chart and image in lockstep." That condition
is now met. So:

- **Preferred:** the image plan's re-plan adds this one line to its close-out commit (its step 3.6) and this file is marked
  `superseded_by: nextcloud-notify-push-35.0.4` (the nextcloud-9.4.0 -> nextcloud-fleet-35.0.1 precedent). Then chart and image land in one
  window with one set of gates.
- **Fallback (this plan as written):** run after the image plan has executed (`depends_on`). Both orders are technically safe (1.2), but
  chart-first would make the deployed labels claim 35.0.4 while 35.0.3 runs and would trip the image plan's `chart-is-9.4.6` premise; so the
  dependency is declared. The window scheduler skips a plan with an unmet `depends_on`, so standalone this runs in a LATER window, not the same one.

The hold is therefore a true positive only for the image leg; for this chart leg it is close to a false positive (risk low).

### 1.4 Evidence that a label-only chart bump does not roll Nextcloud

- HR history 2026-12-01: `9.4.6` deployed 18:42:50Z (chart 9.4.4 -> 9.4.6, 5d2a5179b, also label-only) then 18:44:23Z (image digest bump
  c94b646cf). The only ReplicaSet created that evening is `nextcloud-8b99fc685` at 18:44:55Z = the digest roll. No RS at 18:42-18:44:
  the chart-only revision did not roll the Deployment. `nextcloud-metrics`' newest RS is from 2026-10-28: it did not roll either.
- Deployments do not bump `.metadata.generation` on metadata-only changes, and Reloader (`reloader.stakater.com/auto`) keys on ConfigMap/Secret
  DATA, which is unchanged. G2 asserts both outcomes rather than trusting this.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). Working dir outside the repo:
```sh
umask 077; X=~/db-dumps/nextcloud-9.4.7-exec; mkdir -p $X; chmod 700 $X
```

**2.1 Dependency met, instance settled (HARD GATE).**
```sh
kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}'
#   EXPECT both entries `...nextcloud:35.0.4@sha256:...` (image plan executed). `35.0.3` => STOP: depends_on not met (or fold per 1.3).
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ status 2>/dev/null | grep -i -E 'versionstring|maintenance|needsDbUpgrade'
#   EXPECT versionstring: 35.0.4 / maintenance: false / needsDbUpgrade: false. EMPTY output = exec failed: STOP (never read nothing as OK).
#   (Measured 2026-12-20 on today's 35.0.3: `35.0.3 / false / false` - the reader works and distinguishes the version.)
flux get helmrelease nextcloud -n office                                       # EXPECT READY True, revision 9.4.6
git status --short kubernetes/apps/office/nextcloud                            # EXPECT empty (no other session mid-edit)
grep -c 'TEMPORARY (plan' kubernetes/apps/office/nextcloud/app/helmrelease.yaml
#   EXPECT 0: the image plan's temporary startupProbe/remediation block was restored by its close-out. 1+ => STOP, that plan is unfinished.
```

**2.2 Upstream + PR still what section 1 measured** (network reads; deliberately not premises).
```sh
curl -s --max-time 30 https://nextcloud.github.io/helm/index.yaml | grep -m1 -E '^    version: '
#   EXPECT '    version: 9.4.7' (newest entry, measured 2026-12-20). 9.4.8+ => newer chart: read its appVersion and re-plan to the NEWEST
#   (the 9.4.5 plan was rejected as obsolete exactly because its target had been overtaken). Empty output = fetch failed: re-run.
gh pr view 764 --json state,mergeable,files --jq '.state, .mergeable, ([.files[].path]|join(" "))'
#   EXPECT OPEN / MERGEABLE / kubernetes/apps/office/nextcloud/app/helmrelease.yaml
gh pr diff 764 | grep -c -e '^[-+] ' -e '^[-+][^-+]'
#   EXPECT 2 (one `-      version: 9.4.6`, one `+      version: 9.4.7`). Anything else = Renovate rebased with more changes: use 3.1b, not 3.1a.
gh pr checks 764 | grep -c -i -e fail -e pending
#   EXPECT 0. (Measured 2026-12-20: Flate Render Gate, Flux Local Diff helmrelease + kustomization all SUCCESS.)
```

**2.3 Backup floor (hygiene; nothing here writes data).**
```sh
python3 runbooks/longhorn-backup-age.py nextcloud-config nextcloud-mariadb --max-hours 26     # EXPECT exit 0, both FRESH (13.1h on 2026-12-20)
python3 runbooks/longhorn-backup-age.py nextcloud-config nextcloud-mariadb --max-hours 0.1    # CONTROL: EXPECT exit 1 (measured 1)
```
STALE => wait for CronJob `storage/daily-backup-all-volumes` (23:00 UTC). This plan is git-revert, so the backup is a floor, not the rollback.

**2.4 Baseline for the gates (record, do not skip).**
```sh
kubectl get deployment nextcloud nextcloud-metrics -n office -o jsonpath='{range .items[*]}{.metadata.name} {.metadata.generation}{"\n"}{end}' > $X/gen.pre
kubectl get pods -n office -l 'app.kubernetes.io/component in (app,metrics)' -o jsonpath='{range .items[*]}{.metadata.name} {.metadata.uid}{"\n"}{end}' | sort > $X/pods.pre
kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[*].image}' > $X/image.pre
kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.metadata.generation} {.status.currentRevision}' > $X/sts.pre
cat $X/gen.pre $X/pods.pre $X/image.pre; echo; cat $X/sts.pre; echo
#   EXPECT 2 gen lines, 2 pod lines (app + metrics), the 35.0.4 image twice, one sts line. Any file empty => the reader failed: STOP.
```

## 3. Steps

**3.1a (preferred) Merge the Renovate PR** - only if all four 2.2 PR checks passed.
```sh
gh pr merge 764 --squash
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo $MERGED_AT > $X/merged_at
git pull --ff-only
grep -c -e '^      version: 9\.4\.7$' kubernetes/apps/office/nextcloud/app/helmrelease.yaml     # EXPECT 1
```

**3.1b (fallback, if #764 diverged or closed) Local one-line edit.** Dry-tested on a scratch copy with BSD sed (2026-12-20); the resulting
diff is exactly `11c11 < version: 9.4.6 --- > version: 9.4.7`.
```sh
sed -i '' 's/^      version: 9\.4\.6$/      version: 9.4.7/' kubernetes/apps/office/nextcloud/app/helmrelease.yaml
git diff --stat kubernetes/apps/office/nextcloud/app/helmrelease.yaml          # EXPECT 1 file changed, 1 insertion(+), 1 deletion(-)
git commit --only kubernetes/apps/office/nextcloud/app/helmrelease.yaml -m 'fix(helm): update nextcloud ( 9.4.6 → 9.4.7 ) (plan nextcloud-9.4.7)'
git log -1 --format=%s                                                         # EXPECT the subject above (shared-worktree message swap check)
git show --stat HEAD                                                           # EXPECT exactly helmrelease.yaml, 1+/1-
git push
MERGED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ); echo $MERGED_AT > $X/merged_at
```
Renovate closes #764 by itself once main contains the change.

**3.2 Let Flux apply it** (webhook; no manual reconcile). Wait for the release, max 10 min:
```sh
for i in $(seq 1 40); do v=$(kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}'); echo "$i $v"; [ "$v" = "9.4.7 deployed" ] && break; sleep 15; done
```
Not `9.4.7 deployed` after 10 min => read `kubectl describe helmrelease nextcloud -n office` and the source revision of
`kustomization/nextcloud` (`flux get kustomization nextcloud -n flux-system`) before anything else; go to 5 if the HR is failing.

## 4. Verification

Every gate states what its failure prints. Run all; any FAIL => Rollback (5).

**G1 - the release is 9.4.7 and Ready.**
```sh
kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.history[0].appVersion} {.status.conditions[?(@.type=="Ready")].status}{"\n"}'
#   PASS: `9.4.7 deployed 35.0.4 True`. Failure prints `9.4.6 deployed 35.0.3 True` (not applied) or `9.4.7 failed ... False` (upgrade failed).
```

**G2 - nothing rolled (the property this plan claims).**
```sh
kubectl get deployment nextcloud nextcloud-metrics -n office -o jsonpath='{range .items[*]}{.metadata.name} {.metadata.generation}{"\n"}{end}' | diff $X/gen.pre - && echo GEN_SAME
kubectl get pods -n office -l 'app.kubernetes.io/component in (app,metrics)' -o jsonpath='{range .items[*]}{.metadata.name} {.metadata.uid}{"\n"}{end}' | sort | diff $X/pods.pre - && echo PODS_SAME
kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.metadata.generation} {.status.currentRevision}' | diff $X/sts.pre - && echo STS_SAME
#   PASS: GEN_SAME, PODS_SAME, STS_SAME. Failure prints a diff (`< nextcloud 71` / `> nextcloud 72`, a new pod name/uid): the render was
#   NOT label-only after all - not by itself a fault, but it means 1.2 was wrong: run G4/G5 with extra care and report it.
#   Shown to fail (2026-12-20, scratch): a gen.pre edited to `nextcloud 70` against live 71 prints `1c1 < nextcloud 70 --- > nextcloud 71`
#   and no GEN_SAME.
```

**G3 - CONTENTS ASSERTION: the 7 chart objects carry the 9.4.7 labels, none is left on 9.4.6.**
```sh
kubectl get deploy,svc,cm,cronjob -n office -l helm.sh/chart=nextcloud-9.4.7 -o name | wc -l       # PASS: 7
kubectl get deploy,svc,cm,cronjob -n office -l helm.sh/chart=nextcloud-9.4.6 -o name | wc -l       # PASS: 0
kubectl get deployment nextcloud -n office -o jsonpath='{.metadata.labels.app\.kubernetes\.io/version}{"\n"}'   # PASS: 35.0.4
#   CONTENTS ASSERTION: the deployed objects' chart identity - measured by the two label counts, compared to the 2.x baseline (7 on 9.4.6).
#   Measured 2026-12-20 before the change: 9.4.7 -> 0, 9.4.6 -> 7, version 35.0.3. So the gate reads 0/7 if the chart did not apply.
```

**G4 - image unchanged and Nextcloud core settled (the deny rule's hazard, checked even though no image moved).**
```sh
kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[*].image}' | diff $X/image.pre - && echo IMAGE_SAME
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ status 2>/dev/null | grep -i -E 'versionstring|maintenance|needsDbUpgrade'
#   PASS: IMAGE_SAME and `versionstring: 35.0.4 / maintenance: false / needsDbUpgrade: false`. EMPTY occ output = occ cannot load: FAIL.
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:diagnose 1 2>/dev/null | grep -c -i 'IMAP connection test passed'
#   PASS: 1 (measured 1 on 2026-12-20). CONTROL for the reader: account 99 prints "Account 99 does not exist" and the same grep prints 0.
```

**G5 - the scrape still arrives (chart bump on a scraped component).** Port-forward Prometheus as in `docs/sops/monitoring.md`, then:
```sh
for q in 'nextcloud_up' 'up{job="nextcloud-metrics"}'; do curl -s --get --data-urlencode "query=$q" http://localhost:9090/api/v1/query | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print(len(r), [x["value"][1] for x in r])'; done
#   PASS: `1 ['1']` twice (measured 2026-12-20). Failure: `1 ['0']` (exporter cannot reach Nextcloud) or `0 []` (series gone - the
#   instrument itself; a nonexistent metric name prints `0 []`, measured, so an empty result is a FAIL, never a pass).
```
CONTROL: metric nextcloud_up - must be exactly one series with value 1 after the change.
CONTROL: metric up - `{job="nextcloud-metrics"}` must be exactly one series with value 1.

Close-out (after all PASS): `rm -rf $X`; set `status: executed`. F-45b00114 is a sweep-owned version row and resolves at the next sweep once
the live chart reads 9.4.7; only if it is still open after that sweep, close it with
`.venv/bin/python3 runbooks/policy-cli.py finding close F-45b00114 --reason 'chart 9.4.7 live (plan nextcloud-9.4.7)' --commit <sha>`.

## 5. Rollback

Nothing forward-only happened (no pod start, no occ, no DB write), so the rollback is a plain revert:
```sh
git revert --no-edit <the 3.1a squash SHA or 3.1b commit SHA>
git log -1 --format=%s        # EXPECT 'Revert "fix(helm): update nextcloud ( 9.4.6 → 9.4.7 )..."' - confirm it is YOURS before pushing
git show --stat HEAD          # EXPECT only helmrelease.yaml, 1+/1-
git push
```
Confirm the cluster is back (same loop as 3.2, target `9.4.6 deployed`), then:
```sh
kubectl get deploy,svc,cm,cronjob -n office -l helm.sh/chart=nextcloud-9.4.6 -o name | wc -l                       # EXPECT 7
kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}{"\n"}'  # EXPECT True
```
plus G4 and G5 again. If the failure was G4 (Nextcloud core NOT settled: maintenance true / needsDbUpgrade true / empty occ) the cause is
not this label change - do NOT `occ maintenance:mode --off` blindly; follow `docs/sops/application-update.md` and the image plan's 5.x
restore procedure, which owns the forward-only part. Never `helm rollback` by hand (Flux owns the release).

## 6. Interference notes

- **Ordering with `nextcloud-notify-push-35.0.4` (depends_on).** That plan is needs-fix and will now ALSO need a re-plan: its pre-check 2.2
  expects the newest chart to be 9.4.6 and instructs a lockstep re-plan when a 35.0.4 chart appears (it has: 9.4.7). Best outcome: fold this
  line into its close-out commit and supersede this file (1.3). If this plan is run first instead, that plan's premise `chart-is-9.4.6`
  fails and plan-refine flags it `needs_replan: premise-fail`.
- **conflicts_with (all same-object, rule (a)):** `bitnamilegacy-exit-nextcloud-db`, `flux-oci-chart-sources`, `helm-drift-detection`
  each edit `helmrelease/nextcloud`. Each of those files already lists `nextcloud-notify-push-35.0.4` for the same reason but not this plan:
  the reverse refs must be added when this plan is vetted (I may write only this file).
- **Not conflicts:** node rolls / Longhorn / etcd plans (`talos-linux-1.14.6`, `longhorn-priority-class-critical`, `flux-reconciler-impersonation`,
  `envoy-gateway-1.10.1`) are all `exclusive: true` and cannot share a slot anyway. `redis-fleet-8.12.2` restarts `nextcloud-redis`, which
  none of these gates read except through occ; serial run order makes it harmless. `nextcloud-mcp-0.263.0` only reads Nextcloud.
- Shared surface: `monitoring` (G5 reads Prometheus). No gateway/envoy, cert-manager, cilium, coredns, Longhorn or CIFS operation; the
  public hostname is not interrupted (no pod roll).
- No Home Assistant restart, no node reboot: the HA voice-link gate does not apply.
- **Repo corrections (reported, not fixed here):**
  1. Coverage keeps grouping the bundled-MariaDB row (F-46ece679, `bitnamilegacy/mariadb 11.8.3 -> 12.0.2`, component `nextcloud`) with every
     Nextcloud server/chart group. The decided owner is `bitnamilegacy-exit-nextcloud-db` (component `nextcloud-mariadb`), and the 12.0.2
     target itself was declined. The join should go by `finding_refs` or image repo, or the version-check row should be keyed
     `nextcloud-mariadb`; otherwise each Nextcloud plan dispatch arrives with a database major attached (already noted in
     nextcloud-notify-push-35.0.4 §1.1, still happening on 2026-12-20).
  2. The `*nextcloud*` deny reason ("chart+image must bump together and run occ migrations") is false for a chart patch whose only change
     is appVersion while the image is pinned in values: such a bump cannot run occ. It stays a correct hold (lockstep ordering), but the
     reason could say so, per the "false reason gets a real hold overridden" lesson recorded for `*nextcloud-redis*`.
