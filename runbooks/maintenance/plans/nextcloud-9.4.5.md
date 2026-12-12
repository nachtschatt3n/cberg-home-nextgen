---
plan_id: nextcloud-9.4.5
component: nextcloud
pr: 526                               # Renovate PR `fix(helm): update nextcloud ( 9.4.4 -> 9.4.5 )`, one file, one line (gh pr list, 2026-11-23)
kind: chart
current: "chart 9.4.4 (appVersion 35.0.2); live server image nextcloud:35.0.3@sha256:8a7a65b8bae82a79568fec2ed9cf3e374a1944eda2a22ebe130d79463336fee3 (app, worker, cron, notify-push)"
target: "chart 9.4.5 (appVersion 35.0.3); image pin unchanged (already 35.0.3 at the same digest)"
update_type: patch                    # chart patch, metadata only: upstream changed ONLY Chart.yaml appVersion 35.0.2 -> 35.0.3 (measured 1.2)
risk: low                             # MEASURED: with OUR values the rendered manifests differ on 7 objects, label lines only; no pod template, selector,
                                      # env, image or ConfigMap data changes. The image does NOT move, so the entrypoint's rsync + occ upgrade (the thing
                                      # the *nextcloud* deny rule exists for) does not run. The Mail/maintenance-mode gates are kept anyway (operator rule).
est_duration_min: 25                  # pre-checks + baseline 8, dump 4, bump + reconcile 4, gates 6, Chrome Mail check 3
needs_reboot: false
touches:
  namespaces: [office]
  resources:
    - helmrelease/nextcloud                    # chart version 9.4.4 -> 9.4.5 (one helm revision)
    - deployment/nextcloud                     # metadata labels only; pod template unchanged => NO rollout expected (gate G2 proves it)
    - deployment/nextcloud-metrics             # metadata labels only
    - cronjob/nextcloud-cron                   # metadata labels only
    - service/nextcloud                        # metadata labels only (selectors unchanged)
    - service/nextcloud-metrics
    - configmap/nextcloud-config               # metadata labels only (data unchanged; Reloader hashes data, see 6)
    - configmap/nextcloud-phpconfig
    - statefulset/nextcloud-mariadb            # NOT touched (subchart label mariadb-20.5.5 and 11.4.6 unchanged in both renders)
    - pvc/nextcloud-config                     # READ-ONLY here (no entrypoint run)
    - pvc/nextcloud-mariadb                    # READ-ONLY (dump + gate queries)
    - pvc/nextcloud-data                       # CIFS cifs-nextcloud-data: untouched, no PVC/PV operation anywhere
  shared: [envoy-external]                     # only if the pod unexpectedly rolls (public hostname 503 for ~4 min); the Chrome gate reads through it
depends_on: []
conflicts_with:
  - nextcloud-12.0.2                   # MariaDB sidecar major under this app: never while the dump/gate reads that DB
  - bitnamilegacy-exit-nextcloud-db    # replaces the DB and edits the same HelmRelease
  - bitnamilegacy-exit-nextcloud-redis # edits the same HelmRelease/office namespace
  - redis-fleet-8.10.3                 # restarts nextcloud-redis (sessions, file locks) mid-gate
  - nextcloud-mcp-0.203.0              # Nextcloud clients whose own gates read Nextcloud
  - nextcloud-mcp-0.204.0
  - nextcloud-mcp-0.206.0
  - nextcloud-mcp-0.211.1
  - nextcloud-mcp-0.213.2
  - postgres-digest-refresh-2026-11    # touches namespace office (alert/baseline noise)
  - postgres-fleet-18.7-bookworm
  - postgres-fleet-18.7-alpine
  - postgres-fleet-19.0
  - longhorn-1.13.0                    # the pre-change backup freshness and the dump read Longhorn volumes
  - talos-linux-1.14.5                 # a node reboot mid-gate looks like a Nextcloud regression and can stick maintenance mode
  - talos-linux-1.14.6
  - envoy-gateway-1.10.0               # the Chrome Mail gate reads through the public edge
  - coredns-1.50.5                     # Mail gates talk IMAP: need DNS
exclusive: false
security_ref: null                    # none: the open 35.0.3 image findings are AR-029 acceptances, not answered by a chart label bump
capability_change: false              # same behaviour: label/metadata-only render diff (1.2)
rollback_class: git-revert            # nothing forward-only happens: no image move, no occ upgrade, no schema write. A plain revert restores the old labels
finding_refs: [F-45b00114]            # version finding "nextcloud: chart 9.4.4 -> 9.4.5 (patch)" (policy-cli finding list --grep nextcloud, 2026-11-23)
review: null
status: superseded   # 2026-12-12 final scheduler: OBSOLETE (round-2 review reject) - chart 9.4.6 live since 2026-12-01 (Renovate #526, 5d2a5179b); 9.4.5 would be a downgrade; F-45b00114 resolved
window: null                          # requested: nightly is acceptable (no restart expected) but the Chrome Mail gate wants an operator, so sat-attended preferred
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/backup.md
  - docs/sops/longhorn.md
  - docs/sops/verification-contents-not-shape.md
generated: "2026-11-23"
premises:
  # Run from the REPO ROOT. All PASS-shaped as measured 2026-11-23; each fails when state drifts.
  - id: chart-is-9.4.4
    why: The plan moves the chart 9.4.4 -> 9.4.5. 9.4.5 here means #526 was merged already (plan moot); anything else means the baseline is not today's.
    run: kubectl get helmrelease nextcloud -n office -o jsonpath='{.spec.chart.spec.version}'
    expect_exact: "9.4.4"
  - id: manifest-pin-is-9.4.4
    why: Step 3.1 rewrites exactly one line. Zero means someone edited it; two means a second chart pin appeared.
    run: "grep -c -e '^      version: 9\\.4\\.4$' kubernetes/apps/office/nextcloud/app/helmrelease.yaml"
    expect_exact: "1"
  - id: live-image-is-35.0.3
    why: The whole low-risk argument rests on the image already being 35.0.3 (no occ upgrade). 35.0.2 here would make this a different, riskier job.
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "nextcloud:35.0.3@sha256:"
  - id: version-label-still-35.0.2
    why: G2 proves the chart applied by this label flipping 35.0.2 -> 35.0.3. If it already reads 35.0.3 the chart bump has landed (plan moot) and G2 could not fail.
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.metadata.labels.app\.kubernetes\.io/version}'
    expect_exact: "35.0.2"
  - id: strategy-is-recreate
    why: Should the pod roll unexpectedly, old and new app pods must never write the config volume together.
    run: kubectl get deployment nextcloud -n office -o jsonpath='{.spec.strategy.type}'
    expect_exact: "Recreate"
  - id: app-pod-ready-both-containers
    why: Pre-state is a settled pod (containers nextcloud + worker).
    run: kubectl get pods -n office -l app.kubernetes.io/component=app -o jsonpath='{.items[*].status.containerStatuses[*].ready}'
    expect_exact: "true true"
  - id: nextcloud-config-volume-healthy
    why: Core, apps and config live here; the backup-freshness gate and any restore depend on it.
    run: kubectl get volumes.longhorn.io nextcloud-config -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
  - id: nextcloud-mariadb-volume-healthy
    why: The dump in 2.4 and the DB gate read this volume.
    run: kubectl get volumes.longhorn.io nextcloud-mariadb -n storage -o jsonpath='{.status.robustness}'
    expect_exact: "healthy"
---

# nextcloud-9.4.5 - Nextcloud Helm chart 9.4.4 -> 9.4.5 (metadata-only; server image already 35.0.3)

## 1. Summary & why held

### 1.1 What moves

| Member | File / line | From | To |
|---|---|---|---|
| chart `nextcloud` | `kubernetes/apps/office/nextcloud/app/helmrelease.yaml` line 11 | 9.4.4 | 9.4.5 |

That is the whole change. The image pins (`values.image.tag`, worker sidecar, `notify-push.yaml`) are NOT touched: live is already
`nextcloud:35.0.3@sha256:8a7a65b8...` from the executed 9.4.3 plan (commits `b8f57fe5f`, `d4c780dec`, 2026-11-19). The chart's `appVersion` is only
metadata for us, because `image.tag` is pinned in our values (`_helpers.tpl` uses `.Chart.AppVersion` for the image ONLY when `image.tag` is empty).

**Why held:** the `*nextcloud*` deny rule in `runbooks/auto-update-policy.yaml` ("chart+image must bump together and run occ migrations (Mail custom_app /
stuck-maintenance trap) - operator-supervised only"). That reason is TRUE for an image bump and does NOT apply to this group: coverage lists one chart member,
`image_repos: []`. Operator standing rule "chart + image go to the NEWEST in lockstep" is satisfied by this commit: it brings the chart's appVersion (35.0.3) in
line with the image that is already live. Mail working afterwards stays the hard gate, so the gates below are the 9.4.3 gates, trimmed to what a no-roll change needs.

### 1.2 Evidence: the chart diff is two label lines (measured 2026-11-23)

- Upstream release `nextcloud-9.4.5` (helm#907): "fix(nextcloud): update AppVersion to v35.0.3". Nothing else listed (PR #526 body).
- Unpacked tarballs 9.4.4 vs 9.4.5 (`helm pull --untar`): `diff -r` shows exactly two changed lines, both in `Chart.yaml`: `appVersion: 35.0.2 -> 35.0.3` and `version: 9.4.4 -> 9.4.5`.
- `helm template nextcloud <chart> -n office -f <live spec.values>` for both: 1446 lines each, `diff` = 14 changed lines = `helm.sh/chart: nextcloud-9.4.4 -> 9.4.5`
  and `app.kubernetes.io/version: "35.0.2" -> "35.0.3"` on 7 objects (ConfigMap `nextcloud-config`, ConfigMap `nextcloud-phpconfig`, Service `nextcloud`,
  Service `nextcloud-metrics`, Deployment `nextcloud`, Deployment `nextcloud-metrics`, CronJob `nextcloud-cron`). A python walk of both renders shows the
  version label is on `metadata.labels` only: NOT on any `spec.template.metadata.labels`, NOT in any `selector`. The mariadb subchart objects (label 11.4.6, `mariadb-20.5.5`) render identically.
  So no Deployment/StatefulSet/CronJob pod template changes: **nothing restarts**. Selector immutability is not in play.
- Live state matches: `deployment/nextcloud` labels today read `app.kubernetes.io/version: 35.0.2`, `helm.sh/chart: nextcloud-9.4.4`; Helm history rev 63 = 9.4.4 deployed.

Residual uncertainty, stated honestly: the HelmRelease has `reloader.stakater.com/auto: "true"` on the Deployment. Reloader reacts to ConfigMap/Secret DATA hash
changes; the two ConfigMaps change labels only, so no rolling restart is expected, but this was not rehearsed. G2 measures it (pod name + start time unchanged);
if the pod does roll, the image is identical so the entrypoint's `version_greater` check is false (no rsync, no `occ upgrade`) and a normal ~4 min Recreate follows, covered by the same gates.

### 1.3 Traps carried from the retired 9.4.3 plan, and why they are (not) live here

1. `occ upgrade` swaps appstore apps (including Mail) and can leave Mail's `vendor/` incomplete or maintenance mode stuck (2026-06-06, 2026-09-26). **Not triggered:** no image change, so no `occ upgrade`. Still gated (G3, Chrome).
2. startupProbe (60 s + 10 x 30 s) vs rsync + `occ upgrade`: **not triggered**, no entrypoint upgrade path. The TEMPORARY probe/remediation overrides of the 9.4.3 plan are deliberately NOT used (they were reverted in `d4c780dec`; do not re-add).
3. Flux remediation rolling back onto migrated data: **not applicable**, no data migration.

### 1.4 Out of scope, do not bundle
- Renovate PR #564 (`nextcloud ( 8a7a65b -> f22d1dd )`) is a SAME-TAG 35.0.3 digest refresh. It WOULD roll the app and notify-push pods and has no plan (sweep finding F-59a444f8 owns it). It must not be merged in this window: see section 6.
- MariaDB sidecar (bitnamilegacy 11.8.3) and Redis are separate plans.

## 2. Pre-checks

Run from the repo root on the Mac mini (zsh). `occ` is always called in the direct form `kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ ...`.
Working files live in a mode-700 directory outside the repo:
```sh
umask 077; X=~/db-dumps/nextcloud-9.4.5-exec; mkdir -p $X; chmod 700 $X
```

**2.1 Nothing in flight, instance healthy.**
```sh
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ status      # EXPECT versionstring: 35.0.3, maintenance: false, needsDbUpgrade: false
flux get helmrelease nextcloud -n office                                     # EXPECT READY True, 9.4.4
kubectl get pods -n office | grep -i nextcloud                               # app 2/2 Running; cron pods Completed, none Error
git status --short kubernetes/apps/office/nextcloud                          # EXPECT empty (no other session mid-edit)
kubectl get pod -n office -l app.kubernetes.io/component=app -o jsonpath='{.items[0].metadata.name} {.items[0].status.startTime}{"\n"}' | tee $X/pod-before.txt
```
ABORT on maintenance true, needsDbUpgrade true, any cron pod in `Error`, or a dirty file. `pod-before.txt` is the baseline for G2.

**2.2 Upstream target still what section 1 measured** (network reads, not premises).
```sh
curl -s --max-time 30 https://nextcloud.github.io/helm/index.yaml | grep -c -e '^    version: 9\.4\.5$'     # EXPECT 1 (0 = chart withdrawn: STOP)
curl -s --max-time 30 https://nextcloud.github.io/helm/index.yaml | grep -c -e '^    version: 9\.4\.6$'     # EXPECT 0 (1 = newer chart: re-review, lockstep goes to NEWEST)
gh pr view 526 --json state,title,files --jq '.state, .title, ([.files[].path]|join(" "))'
#   EXPECT OPEN / fix(helm): update nextcloud ( 9.4.4 → 9.4.5 ) / kubernetes/apps/office/nextcloud/app/helmrelease.yaml
```

**2.3 Longhorn backups fresh (<26 h) + negative control.**
```sh
python3 runbooks/longhorn-backup-age.py nextcloud-config nextcloud-mariadb --max-hours 26     # EXPECT exit 0, both FRESH (2026-11-23: 1.1 h, via CronJob storage/daily-backup-all-volumes, 23:00 UTC)
python3 runbooks/longhorn-backup-age.py nextcloud-config nextcloud-mariadb --max-hours 0.1    # CONTROL: EXPECT exit 1 (both STALE)
```
STALE on the first: wait for the 23:00 UTC backup (`docs/sops/backup.md`) or ABORT. Do not proceed on STALE. If the control returns 0 the checker is blind: ABORT.

**2.4 DB dump + config tar (restore points).** `--default-character-set=utf8mb4` is load-bearing (tables are `utf8mb4_bin`). Dump command is the one the executed 9.4.3 plan used; the
table count (215) and the dump-cronjob state were re-measured live 2026-11-23, the dump itself was not re-run by me.
```sh
kubectl exec nextcloud-mariadb-0 -n office -c mariadb -- sh -c 'mariadb-dump -uroot -p"$(cat $MARIADB_ROOT_PASSWORD_FILE)" --default-character-set=utf8mb4 --single-transaction --routines --events --triggers --databases nextcloud' > $X/nextcloud-pre-9.4.5.sql
tail -c 200 $X/nextcloud-pre-9.4.5.sql | grep -c 'Dump completed'                 # EXPECT 1 (a truncated dump has no trailer)
grep -c '^CREATE TABLE' $X/nextcloud-pre-9.4.5.sql                                # EXPECT 215 (live information_schema count 2026-11-23; a lower number = truncated dump)
ls -l $X/nextcloud-pre-9.4.5.sql | awk '{print ($5 > 100000000) ? "SIZE_OK" : "SIZE_TOO_SMALL"}'   # EXPECT SIZE_OK (~1 GB DB)
kubectl exec deploy/nextcloud -n office -c nextcloud -- tar cf - -C /var/www/html config > $X/config-pre-9.4.5.tar
tar tf $X/config-pre-9.4.5.tar | grep -c -E '^config/(config|custom\.config)\.php$'                 # EXPECT 2
tar xOf $X/config-pre-9.4.5.tar config/config.php | grep -c "'version' => '35\.0\.3"                # EXPECT 1
```
Any EXPECT missed => no usable restore point: ABORT. Both files hold application data and secrets: never into the repo, deleted at close-out (3.5).
Cross-check (nightly artifact, independent of the manual dump): `kubectl get cronjob db-dump-nextcloud-mariadb -n office -o jsonpath='{.status.lastSuccessfulTime}'` must be < 26 h old (2026-11-22T21:52Z today).

**2.5 Gate tooling + same-day baseline.** The gate below is the one used by the executed 9.4.3 plan. Re-run live by me 2026-11-23:
positive control (pre vs pre, 35.0.3) `GATE PASS` rc=0; negative control (version 35.0.2) `FAIL status.txt lacks /versionstring: 35\.0\.2.../` + `GATE FAIL` rc=1.

```sh
cat > $X/nc_gate.py <<'PY'
import json, os, re, sys
pre, post, ver = sys.argv[1:4]
bad = []
def rd(d, f):
    p = os.path.join(d, f)
    return open(p).read() if os.path.exists(p) else ""
st = rd(post, "status.txt")
for pat in (r"versionstring: %s\s*$" % re.escape(ver), r"needsDbUpgrade: false", r"maintenance: false"):
    if not re.search(pat, st, re.M):
        bad.append("status.txt lacks /%s/ (an EMPTY status.txt means occ itself cannot load)" % pat)
def apps(d):
    try:
        return json.loads(rd(d, "apps.json"))
    except ValueError:
        return None
a, b = apps(pre), apps(post)
if not a or not b or not a.get("enabled") or not b.get("enabled"):
    bad.append("apps.json unreadable or empty (occ app:list failed)")
else:
    for k in ("enabled", "disabled"):
        lost, new = sorted(set(a[k]) - set(b[k])), sorted(set(b[k]) - set(a[k]))
        if lost or new:
            bad.append("%s app SET changed: lost=%s new=%s" % (k, lost, new))
    for app in ("mail", "calendar", "contacts", "google_synchronization", "notify_push", "whiteboard", "openclaw_mail"):
        if app not in b["enabled"]:
            bad.append("app %s is not enabled" % app)
    for app in sorted(set(a["enabled"]) & set(b["enabled"])):
        if a["enabled"][app] != b["enabled"][app]:
            print("INFO app version moved: %s %s -> %s" % (app, a["enabled"][app], b["enabled"][app]))
for f in ("mailboxes.txt", "cals.txt"):
    x, y = rd(pre, f), rd(post, f)
    if not x.strip() or not y.strip():
        bad.append("%s empty" % f)
    elif x != y:
        bad.append("%s differs: %r -> %r" % (f, x.split(), y.split()))
    if f == "mailboxes.txt" and re.search(r"mailboxes=0\b", y):
        bad.append("an account lists 0 mailboxes")
def db(d):
    return {l.split("\t")[0]: int(l.split("\t")[1]) for l in rd(d, "db.txt").splitlines() if "\t" in l}
x, y = db(pre), db(post)
if len(x) != 6 or len(y) != 6:
    bad.append("db.txt incomplete (mariadb unreadable): %d/%d rows" % (len(x), len(y)))
else:
    for k in ("mail_accounts", "mail_mailboxes"):
        if x[k] != y[k]:
            bad.append("db %s: %d -> %d (must be EXACT)" % (k, x[k], y[k]))
    for k in ("filecache", "mail_messages", "calendarobjects", "migrations"):
        if y[k] < x[k]:
            bad.append("db %s shrank: %d -> %d" % (k, x[k], y[k]))
    print("INFO migrations %d -> %d" % (x["migrations"], y["migrations"]))
for m in bad:
    print("FAIL " + m)
print("GATE FAIL" if bad else "GATE PASS")
sys.exit(1 if bad else 0)
PY
nc_snap() {
  d="$1"; mkdir -p "$d"
  kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ status 2>/dev/null > "$d/status.txt"
  kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ app:list --output=json 2>/dev/null > "$d/apps.json"
  for n in 1 2 3; do echo "acct$n mailboxes=$(kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:mailbox:list $n 2>/dev/null | grep -c '^| [0-9]')"; done > "$d/mailboxes.txt"
  kubectl exec deploy/nextcloud -n office -c nextcloud -- sh -c 'for u in $(php occ user:list --output=json | php -r "echo implode(\" \", array_keys(json_decode(stream_get_contents(STDIN),true)));"); do echo "cals=$(php occ dav:list-calendars $u | awk "/^\\| /{n++} END{print n-1}")"; done | sort' 2>/dev/null > "$d/cals.txt"
  kubectl exec nextcloud-mariadb-0 -n office -c mariadb -- sh -c 'mariadb -uroot -p"$(cat $MARIADB_ROOT_PASSWORD_FILE)" -N -e "select \"filecache\",count(*) from nextcloud.oc_filecache union all select \"mail_accounts\",count(*) from nextcloud.oc_mail_accounts union all select \"mail_mailboxes\",count(*) from nextcloud.oc_mail_mailboxes union all select \"mail_messages\",count(*) from nextcloud.oc_mail_messages union all select \"calendarobjects\",count(*) from nextcloud.oc_calendarobjects union all select \"migrations\",count(*) from nextcloud.oc_migrations"' 2>/dev/null > "$d/db.txt"
}
nc_snap $X/pre; cat $X/pre/mailboxes.txt $X/pre/cals.txt $X/pre/db.txt
python3 $X/nc_gate.py $X/pre $X/pre 35.0.3; echo "positive control rc=$?"       # EXPECT GATE PASS, rc=0
python3 $X/nc_gate.py $X/pre $X/pre 35.0.2; echo "negative control rc=$?"       # EXPECT one FAIL (versionstring) + GATE FAIL, rc=1
```
EXPECT today (will drift with use; the same-day snapshot is the baseline): `acct1 mailboxes=10 / acct2 9 / acct3 12`, three `cals=` lines (1, 2, 4), six db rows
(`mail_accounts 3`, `mail_mailboxes 31`, `migrations 578`). Do not continue if the negative control returns 0 (gate blind) or the positive control returns 1 (a `nc_snap` reader failed).

**2.6 Mail instruments + a Mail baseline BEFORE the change (hard gate's own instruments must exist).**
```sh
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ list mail | grep -c -E '^ +mail:(mailbox:list|account:sync|account:diagnose) '   # EXPECT 3
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:diagnose 1 | grep -c -i 'IMAP connection test passed'               # EXPECT 1
kubectl exec deploy/nextcloud -n office -c nextcloud -- php -r 'require "/var/www/html/custom_apps/mail/vendor/autoload.php"; echo "MAIL_AUTOLOAD_OK\n";'   # EXPECT MAIL_AUTOLOAD_OK
kubectl exec deploy/nextcloud -n office -c nextcloud -- php -r 'require "/var/www/html/custom_apps/mail/vendor/nope/autoload.php"; echo "MAIL_AUTOLOAD_OK\n";' 2>&1 | grep -c -i 'failed to open stream\|failed opening required'
#   CONTROL: EXPECT 1 (a PHP warning/fatal; measured 2026-11-23) - this is what the incomplete-vendor failure prints. Do not pipe the exit code: `| head` masks it.
```
**Chrome baseline (do it yourself in Chrome, `docs/sops/application-update.md` browser step; skill: claude-in-chrome).** Open `/apps/mail` on the Nextcloud hostname (HTTPRoute
`nextcloud` in ns `office`; read the host with `kubectl get httproute nextcloud -n office -o jsonpath='{.spec.hostnames[0]}'`, never commit it). Record: the 3 accounts in the sidebar,
the inbox of each lists messages, opening one message shows its body, and note any 4xx/5xx on `/apps/mail/` XHRs via `read_network_requests`. Known benign pre-existing noise
(memory): one message body-fetch 500 after a Gmail relabel (stale IMAP UID) and iCloud account STATUS errors. Anything seen here is BASELINE and must not be counted as a regression in G4.

## 3. Steps

All GitOps. No `flux reconcile` by hand: push and let the webhook reconcile (`docs/sops/application-update.md`).

**3.1 Edit the chart pin** (BSD-sed form, dry-tested on a scratch copy 2026-11-23; result: exactly one line, no `9.4.4` left in the file).
```sh
sed -i '' 's/^      version: 9\.4\.4$/      version: 9.4.5/' kubernetes/apps/office/nextcloud/app/helmrelease.yaml
git diff --stat kubernetes/apps/office/nextcloud/app/helmrelease.yaml          # EXPECT 1 file, 1 insertion(+), 1 deletion(-)
git diff -U0 kubernetes/apps/office/nextcloud/app/helmrelease.yaml | grep -E '^[-+] '
#   EXPECT exactly:  -      version: 9.4.4   and   +      version: 9.4.5
```
Anything else in the diff (an image line, a probe, remediation): `git checkout -- <file>` and STOP - this plan changes the chart line only.

**3.2 Commit and push** (shared worktree: `--only` with explicit path, write the message file BEFORE committing, verify the subject).
```sh
cat > $X/msg.txt <<'MSG'
fix(nextcloud): helm chart 9.4.4 -> 9.4.5 (appVersion 35.0.3, label-only; plan nextcloud-9.4.5)
MSG
git commit --only kubernetes/apps/office/nextcloud/app/helmrelease.yaml -F $X/msg.txt
git log -1 --format=%s ; git show --stat HEAD | tail -4        # EXPECT the subject above and ONE file. Wrong subject: git commit --amend -F $X/msg.txt BEFORE pushing
git push origin main
```
Append the attribution trailer lines the session requires to the message file if the executing session has them.

**3.3 Wait for the reconcile** (webhook-driven; poll, do not force). HelmRelease `interval: 60m`, `timeout: 30m`; a label-only upgrade takes ~1-2 min.
```sh
kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}{"\n"}'      # EXPECT 9.4.5 deployed (retry for up to 10 min)
```
Not 9.4.5 after 10 min: `flux get helmrelease nextcloud -n office` and `kubectl describe helmrelease nextcloud -n office | tail -20`; if the webhook did not fire, one `flux reconcile source git flux-system` is the SOP's allowed nudge.

**3.4 Run section 4 in order.** If the pod rolled (G2 shows a new pod), additionally wait for `kubectl rollout status deployment/nextcloud -n office --timeout=15m` before G3.

**3.5 Close-out.**
```sh
gh pr view 526 --json state --jq .state          # if still OPEN after Renovate rebases onto main: gh pr close 526 -c "applied by hand, plan nextcloud-9.4.5"
rm -rf $X                                        # dump + config tar hold app data and secrets: delete, do not leave in ~/db-dumps
```
Set the plan `status: executed` and retire the file in the same commit convention as `runbooks/maintenance/plans/README.md`; `finding close F-45b00114 --commit <sha>` after G1 passes.

## 4. Verification

`nc_snap $X/post` first (re-define `nc_snap` if the shell is new). Baseline is `$X/pre`. Every gate states what a failure prints.

**G1 - chart applied (shape floor).**
```sh
kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status} {.status.history[0].appVersion}{"\n"}'
#   EXPECT "9.4.5 deployed 35.0.3". FAIL prints "9.4.4 deployed 35.0.2" (not applied) or "9.4.5 failed" (upgrade error: see 5).
flux get helmrelease nextcloud -n office          # EXPECT READY True, message "Helm upgrade succeeded ... chart nextcloud@9.4.5"
```

**G2 - CONTENTS ASSERTION: the rendered objects carry the new metadata AND nothing else moved.**
```sh
kubectl get deployment nextcloud -n office -o jsonpath='{.metadata.labels.app\.kubernetes\.io/version} {.metadata.labels.helm\.sh/chart}{"\n"}'     # EXPECT "35.0.3 nextcloud-9.4.5". FAIL prints "35.0.2 nextcloud-9.4.4" (label not applied; premise version-label-still-35.0.2 proved it could fail)
kubectl get cronjob nextcloud-cron -n office -o jsonpath='{.metadata.labels.app\.kubernetes\.io/version}{"\n"}'                                      # EXPECT 35.0.3
kubectl get pod -n office -l app.kubernetes.io/component=app -o jsonpath='{.items[0].metadata.name} {.items[0].status.startTime}{"\n"}' | diff - $X/pod-before.txt && echo POD_UNCHANGED
#   EXPECT POD_UNCHANGED (no rollout, as measured). A diff = the pod rolled (Reloader or an unexpected template change): not a failure by itself, but record it, wait for rollout (3.4), and G3 + G4 become mandatory in full.
kubectl get deployment nextcloud -n office -o jsonpath='{.spec.template.spec.containers[*].image}{"\n"}' | grep -o 'sha256:8a7a65b8' | wc -l     # EXPECT 2 (main + worker): the image did not move. 0 or a different digest = a foreign edit in the commit: STOP, go to 5
```

**G3 - CONTENTS ASSERTION: Nextcloud is still 35.0.3, out of maintenance, with its data and apps; Mail loads.**
```sh
nc_snap $X/post
python3 $X/nc_gate.py $X/pre $X/post 35.0.3; echo "gate rc=$?"          # EXPECT GATE PASS rc=0 (INFO migrations N -> N: unchanged is the correct result here, no upgrade ran)
python3 $X/nc_gate.py $X/pre $X/post 35.0.2; echo "CONTROL rc=$?"       # CONTROL: EXPECT FAIL versionstring + rc=1 (the gate reads the post state, not the baseline)
kubectl exec deploy/nextcloud -n office -c nextcloud -- php occ mail:account:diagnose 1 | grep -c -i 'IMAP connection test passed'                    # EXPECT 1
kubectl exec deploy/nextcloud -n office -c nextcloud -- php -r 'require "/var/www/html/custom_apps/mail/vendor/autoload.php"; echo "MAIL_AUTOLOAD_OK\n";'   # EXPECT MAIL_AUTOLOAD_OK
kubectl get pods -n office | grep -i nextcloud                          # app 2/2, notify-push 1/1, no Error cron pod; a cron run after the push is Completed
```
FAIL shapes (all measured/known): `status.txt lacks /maintenance: false/` (stuck maintenance -> 5.2); all three `status.txt lacks` lines plus `apps.json unreadable` (occ cannot load: the Mail vendor failure); `mailboxes.txt differs` or
`db mail_mailboxes: 31 -> N` (account data changed: STOP); `enabled app SET changed` (an app re-disabled).

**G4 - Mail acceptance in Chrome (the hard gate; do it yourself, no operator hand-off).** Repeat the 2.6 browser check exactly: `/apps/mail` loads without a blank screen or an error banner; 3 accounts in
the sidebar; each account's inbox lists messages; one message per account opens with a body. `read_console_messages` (pattern `error`) shows no new uncaught exception versus the baseline, and
`read_network_requests` shows no 5xx on `/apps/mail/` beyond the baseline noise recorded in 2.6. FAIL = blank page, "Mail app is not enabled / failed to load", a fresh 500 on the accounts or mailbox-list XHR, or
a login redirect loop. Also load `/status.php` on the same host: `maintenance:false`, `version` starting `35.0.3` (FAIL: HTTP 503 or `maintenance:true`).
G4 is the check that catches what occ cannot: a front-end bundle that no longer loads. It is expected to be identical to baseline because no code changed; it is kept because Mail is the standing hard gate.

**G5 - nothing else disturbed.**
```sh
kubectl get pods -n office --field-selector=status.phase!=Running,status.phase!=Succeeded        # EXPECT no output (no Pending/Failed pods in office)
kubectl get events -n office --field-selector type=Warning --sort-by=.lastTimestamp | tail -8     # EXPECT nothing newer than the push time that names nextcloud
kubectl get deployment nextcloud-metrics nextcloud-notify-push nextcloud-redis -n office -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.readyReplicas}{"\n"}{end}'    # EXPECT each "1"
```

## 5. Rollback

Nothing forward-only happens (no image move, no `occ upgrade`, no schema write), so rollback is a plain revert and needs no restore. The dump/config tar from 2.4 and the 23:00 UTC Longhorn
backups exist only as insurance.

**5.1 Chart fails to apply or Helm upgrade errors (G1 fails).**
```sh
git revert --no-edit <bump-commit-sha>           # touches the single chart line; or: sed -i '' 's/^      version: 9\.4\.5$/      version: 9.4.4/' kubernetes/apps/office/nextcloud/app/helmrelease.yaml, commit --only, push
git log -1 --format=%s
git push origin main
kubectl get helmrelease nextcloud -n office -o jsonpath='{.status.history[0].chartVersion} {.status.history[0].status}{"\n"}'      # EXPECT 9.4.4 deployed
kubectl get deployment nextcloud -n office -o jsonpath='{.metadata.labels.app\.kubernetes\.io/version}{"\n"}'                       # EXPECT 35.0.2 (the old labels are back)
```
Then re-run G3 (nc_gate with 35.0.3 against `$X/pre`): the image is 35.0.3 in both states, so the instance version stays 35.0.3. Do NOT revert the image line: the entrypoint refuses an older image than the data (lines 184-186 of the live `/entrypoint.sh`).

**5.2 Maintenance stuck or occ cannot load after a pod roll (G3 fails; not expected).** Do not improvise: recovery recipe is in memory note `project_nextcloud_upgrade_mailapp.md` (turn maintenance off with
`php occ maintenance:mode --off`, then re-check Mail vendor completeness; an incomplete `custom_apps/mail/vendor/` is fixed by re-pulling the app, not by a revert).
If data looks wrong (account or mailbox counts differ from `$X/pre`): STOP, keep the pod, restore from the 2.4 dump (`mariadb < nextcloud-pre-9.4.5.sql` into `nextcloud-mariadb-0`, app scaled to 0 first) or the Longhorn backups named in 2.3, per `docs/sops/backup.md` and `docs/sops/longhorn.md`. Operator present.

## 6. Interference notes

- **No silence, no update marker needed:** a metadata-only upgrade restarts nothing, so unlike 9.4.3 this plan does not post a namespace-wide Alertmanager silence. If G2 shows the pod rolled, post the 4 h `office` silence and `runbooks/update-marker.sh add nextcloud office 2 "chart 9.4.5 pod roll (plan nextcloud-9.4.5)"` per `docs/sops/application-update.md` step 1 before continuing.
- **Do not combine with Renovate PR #564** (nextcloud 35.0.3 digest `8a7a65b` -> `f22d1dd`, same tag): that is a real image roll of app + notify-push (Recreate outage ~4 min, entrypoint compare says same version so no `occ upgrade`, but the Mail gate then belongs to it). If both are wanted, bump the chart first, gate, THEN the digest in a separate commit; they share `helmrelease.yaml` lines 11 and 34 and a single combined commit would hide which one broke. No plan exists for #564 yet (F-59a444f8).
- **`conflicts_with` rationale:** everything that writes the Nextcloud DB, the HelmRelease or `nextcloud-redis`, plus anything that could look like a regression during gates (node reboots, Longhorn, DNS for IMAP, the public edge for the Chrome gate). This plan reads NO Prometheus metric, so a `kube-prometheus-stack` bump does not interfere (every gate reads kubectl/occ/Chrome); it is listed nowhere on purpose.
- **Shared worktree:** `helmrelease.yaml` is also edited by Renovate rebases and by the MariaDB/Redis exit plans; use `git commit --only` and verify the subject (3.2).
- **Tracked by:** finding F-45b00114 (`finding_refs`). The image findings for 35.0.3 are AR-029 acceptances and are not answered by this plan.
