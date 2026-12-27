---
plan_id: nextcloud-12.0.2
component: nextcloud-mariadb          # the bundled database image, NOT the Nextcloud app. With `nextcloud` here
                                      # this file absorbed held PR #794 (app image) in maintenance-plan.py.
also_covers: [nextcloud]              # coverage.py files the image under `nextcloud`; plan_declines() joins on this
pr: null                              # PR #479 carried this bump; closed 2026-11-08. NOT PR #794 (see 1.4).
kind: image
current: "bitnamilegacy/mariadb 11.8.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31"
target: "bitnamilegacy/mariadb 12.0.2 DECLINED - stays pinned 11.8.3; the way out is plan bitnamilegacy-exit-nextcloud-db"
update_type: n/a                      # decision record; the declined bump itself is a MariaDB server major
risk: low                             # nothing in the cluster changes. The declined bump would be high.
est_duration_min: 5
needs_reboot: false
touches:
  namespaces: []
  resources:
    - "NOT touched: helmrelease/nextcloud, statefulset/nextcloud-mariadb, pvc/nextcloud-mariadb (office)"
  shared: []
depends_on: []
conflicts_with: []                    # no cluster or manifest change, so nothing can collide
exclusive: false
security_ref: F-8a63e22f              # detail on the finding record only
capability_change: false
rollback_class: git-revert
finding_refs: []                      # deliberate: F-8a63e22f and F-46ece679 are OWNED by
                                      # bitnamilegacy-exit-nextcloud-db (its finding_refs). This file remedies neither,
                                      # so claiming them here could get them closed with this record.
status: draft
window: null
premises:
  - id: live-db-still-on-declined-from-pin
    why: "The decision is about this exact image. A different one means the exit plan ran and this record is moot."
    run: kubectl get statefulset nextcloud-mariadb -n office -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_exact: "docker.io/bitnamilegacy/mariadb:11.8.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31"
  - id: manifest-still-pins-11.8.3
    why: "0 means the pin was moved in git."
    run: 'grep -c "tag: 11.8.3@sha256:ada2a782b0bdd7885bda684af7fb1fdaa57929c35e639f7cbbf3f724a1735a31" kubernetes/apps/office/nextcloud/app/helmrelease.yaml'
    expect_exact: "1"
  - id: renovate-keeps-the-package-disabled
    why: "Without this rule (2377ab55f) Renovate re-opens the declined PR."
    run: 'grep -A 2 "bitnamilegacy mariadb: archived registry" .github/renovate.json5 | grep -c "\"enabled\": false"'
    expect_exact: "1"
  - id: exit-plan-still-in-the-tree
    why: "The decline only holds while the real remedy has a plan file."
    run: git ls-files runbooks/maintenance/plans/bitnamilegacy-exit-nextcloud-db.md
    expect_exact: "runbooks/maintenance/plans/bitnamilegacy-exit-nextcloud-db.md"
sops_refs:
  - docs/sops/mariadb-major-upgrade.md
  - docs/sops/application-update.md
generated: "2026-12-27"
---

# nextcloud-12.0.2: bundled MariaDB 11.8.3 -> 12.0.2, DECLINED

## 1. Summary & why held

**Do not apply this bump. This file records the decision; it changes nothing in the cluster.**

### 1.1 What the row really is

Coverage group `nextcloud-12.0.2` is not a Nextcloud release. Its only member is the image
`bitnamilegacy/mariadb`, the database bundled with the Nextcloud chart
(`statefulset/nextcloud-mariadb`, `mariadb.image.tag` in the HelmRelease). The hold reason
(chart and image together, occ migrations, Mail) comes from the `*nextcloud*` deny rule, which matches
on the component name. It describes the app, not this database image.

### 1.2 Why it is declined (re-checked 2026-12-27)

1. **The registry is frozen.** Docker Hub shows no push to `bitnamilegacy/mariadb` after 2025-08-23. `12.0.2`
   was pushed that day, in the same batch as the 11.8.3 build we run.
2. **MariaDB 12.0 is end of life** since 2025-11-18 (endoflife.date). 11.8 is LTS until 2028-06-04.
3. **Nextcloud 35 does not list 12.0.** Its admin manual (system requirements) lists MariaDB
   10.11 / 11.4 / 11.8 / 12.3 (recommended).
4. **It is one-way.** A server major converts the data directory, and 11.8 cannot be put back on it. The
   Bitnami entrypoint also skips `mariadb-upgrade` (`docs/sops/mariadb-major-upgrade.md`).

The remedy for F-8a63e22f is `bitnamilegacy-exit-nextcloud-db`: the official `mariadb` image on the 11.8 line,
on a new volume.

### 1.3 Why it was dispatched again

The bump was declined on 2026-11-08: PR #479 closed, Renovate rule added (`2377ab55f`). The earlier
`nextcloud-12.0.2.md` was deleted as a closed plan in `901fb473c`, and its `target:` never carried the word
`DECLINED`, which is what `coverage.py plan_declines()` looks for. The version checker reads the registry itself,
so the Renovate rule does not silence it. This file's `target:` carries the marker, and `also_covers: [nextcloud]`
makes it join. The old file's full text, including an
override procedure, is at `git show 901fb473c^:runbooks/maintenance/plans/nextcloud-12.0.2.md`.

### 1.4 PR #794 is a different change

PR #794 moves the **Nextcloud app** image from digest `5595ae2` to `8c1f902`. Both are tag `35.0.4`: upstream rebuilt it
on 2026-12-25. It edits three pins in `helmrelease.yaml` and `notify-push.yaml` and does not touch
MariaDB. This plan neither covers nor blocks it; it needs its own plan, with the Mail gate.

## 2. Pre-checks

```bash
cd /Volumes/MacOffload/code/cberg-home-nextgen
.venv/bin/python3 runbooks/plan-premises.py nextcloud-12.0.2 --require-premises
# Is the registry still frozen?
curl -s "https://hub.docker.com/v2/repositories/bitnamilegacy/mariadb/tags?page_size=3&ordering=last_updated" \
  | python3 -c "import sys,json; [print(t['name'],t['last_updated']) for t in json.load(sys.stdin)['results']]"
```

PASS: premises pass and every date is 2025-08-23. A later date means the registry is live again: stop and re-open 1.2.

## 3. Steps

1. No manifest edit, no Flux action, no pod restart. Do not merge or re-open PR #479.
2. After review, set `status: executed` in this file and commit only this file. Leave the file in place: the README
   keeps a closed plan whose `target:` records a `DECLINED` bump. `plan_declines()` ignores status, so the marker
   keeps working.
3. Delete this file in the close-out commit of `bitnamilegacy-exit-nextcloud-db`, once the image is gone.

## 4. Verification

The marker is read by the real function:

```bash
.venv/bin/python3 - <<'PY'
import sys
sys.path.insert(0, "runbooks")
import coverage as c
item = {"component": "nextcloud", "kind": "image", "target": "12.0.2"}
print("declined_by:", c.plan_declines(item, c.load_plans()))
print("other target:", c.plan_declines({**item, "target": "12.3.4"}, c.load_plans()))
PY
```

PASS: `declined_by: nextcloud-12.0.2` and `other target: None`. FAIL: `declined_by: None` (marker lost, the
planner is dispatched again), or a plan id on the second line (the decline is too wide).

CONTENTS ASSERTION: the live database image is unchanged, measured by premise `live-db-still-on-declined-from-pin`,
compared to the 11.8.3 digest in `current:`. It fails if anything rolled the database.

CONTROL: metric kube_pod_container_info - the `image_spec` label (not `image`, a bare digest) for pod `nextcloud-mariadb-0`, container `mariadb`, namespace
`office` must contain `mariadb:11.8.3`. An empty result is a FAIL, not a pass.

## 5. Rollback

`git revert <commit of this file>`. The only effect is that coverage asks for a plan again. No data or workload is
involved.

## 6. Interference notes

- None in a window: nothing shared is touched, so it can run beside anything.
- `bitnamilegacy-exit-nextcloud-db` owns the database image and both findings. It is `draft`, needs a fresh review and
  has no window; F-8a63e22f stays open until it runs.
- If an operator ever overrides this decline, do not bump the tag from this file. Write a new plan: the old
  override procedure was measured against chart 9.4.1 and Nextcloud 35.0.2 and is stale.
