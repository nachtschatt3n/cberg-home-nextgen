---
plan_id: ci-git-object-cache
component: ci-runner
pr: null                              # operator-requested (chat 2026-12-23), no Renovate PR
kind: infra
current: "every ninth-banner-k8s job downloads the whole game's Git data from GitHub onto the node NVMe (~2.4 GB) and then writes the files (~2.9 GB)"
target: "file contents come from a read-only OCI image volume, pulled once per node; a job downloads only what changed since that image was built"
update_type: refactor
risk: medium                          # a volume whose image cannot be pulled leaves every NEW runner pod waiting: CI stops.
                                      # No production workload and no user data involved.
est_duration_min: 60                  # test pod 15, commit + roll 10, one real CI run 25, checks 10
needs_reboot: false
exclusive: false
autonomy_override: human-gated        # operator 2026-12-23: nothing changes before they have seen this plan
touches:
  namespaces: [ci-runner]
  resources:
    - helmrelease/the-ninth-banner-runners
    - "pod/git-cache-test (ci-runner, transient)"
    - file/docs/sops/ci-runner.md
  shared: [etcd]                      # one ~2.2 GB image pull per node
depends_on: []
conflicts_with: [longhorn-priority-class-critical]
security_ref: null
capability_change: false
rollback_class: git-revert
finding_refs: []
review: null
status: draft                         # waits for: operator read-through, plan review, and the image (§3 step 1)
window: null
premises:
  - id: image-volume-enabled
    why: "The design needs the ImageVolume feature on the API server."
    run: "kubectl get --raw /metrics | grep -c '^kubernetes_feature_enabled{name=\"ImageVolume\",stage=\"\"} 1'"
    expect_exact: "1"
  - id: pull-secret-present
    why: "The image is private; the kubelet pulls it with the Secret that already exists in ci-runner."
    run: "kubectl get secret -n ci-runner the-ninth-banner-git-credential -o jsonpath='{.type}'"
    expect_exact: "kubernetes.io/dockerconfigjson"
  - id: not-applied-yet
    why: "The change must not be live already."
    run: "grep -c GIT_ALTERNATE_OBJECT_DIRECTORIES kubernetes/apps/ci-runner/the-ninth-banner-runners/app/helmrelease.yaml || true"
    expect_exact: "0"
sops_refs:
  - docs/sops/ci-runner.md
generated: "2026-12-23"
needs_replan: "premise-fail: not-applied-yet: REFUSED: command contains '||' \u2014 premises must be a simple pipeline"
needs_replan_since: "2026-12-23"
---

# CI: read Git data from a per-node image instead of downloading it in every job

## 1. Summary & why

etcd, Longhorn and the CI work directories share one NVMe per node. Measured on 2026-12-22 over 177 jobs: a unit
or checks job writes about 6 GB, of which about 5.2 GB is the Git checkout (2.4 GB downloaded Git data, 2.9 GB
files). About 124 jobs did that in one day.

This plan removes most of the first half. The file contents go into a private OCI image. Kubernetes mounts it
read-only as an `image` volume, so each node pulls it once. The environment variable
`GIT_ALTERNATE_OBJECT_DIRECTORIES` makes every `git` in the runner look there before it downloads. The workflow's
`actions/checkout` steps stay as they are.

**Tested on the Mac on 2026-12-23** (local remote, the workflow's own fetch options and sparse pattern):

| Checkout | `.git` | Total written | Result |
|---|---|---|---|
| Without cache | 2,423 MB | 5,171 MB | reference |
| With a 7-day-old cache | 602 MB | 3,350 MB | same index hash, clean tree |
| Variable set, path missing | 2,423 MB | 5,171 MB | works, prints a warning: falls back to a full download |

Expected saving: about 1.8 GB per job with a 7-day-old image and up to about 2.4 GB with a fresh one, so roughly a
third of a job's writes. Changed contents measured on the game repo: 67 MB after 1 day, 607 MB after 7, 881 MB
after 14. So rebuild it weekly.

**Not proven:** the pull and mount on Talos, the real `actions/checkout` run, and whether fewer writes bring etcd
leader changes under the limit of 6 per 24 h (`docs/sops/etcd.md`).

**Alternatives not chosen**
- `hostPath`: refused by the namespace's `restricted` Pod Security level.
- NAS folder: no node writes at all, but CI would depend on the NAS, and `unit` is meant not to (SOP §2f).
- One PVC: a runner template cannot select a different claim per node.

## 2. Pre-checks

1. All `premises` pass.
2. The API server accepts the volume in this namespace (passed on 2026-12-23 with `--dry-run=server`), and the
   three ARC CRDs contain `volumes[].image` (checked on 2026-12-23).
3. The image from step 1 exists, the package is **private** (it contains the game's assets), and its digest is known.
4. Image filesystem below 65% on all nodes (kubelet image GC starts at 70%; 46-54% used on 2026-12-23).
5. No release run in progress: ask the Ninth Banner session.

## 3. Steps

1. **Ninth Banner repo (that session's work, not part of the window).** A weekly workflow on
   `ninth-banner-build-k8s` that checks out the default line with the CI sparse pattern, packs the blobs and pushes
   an image. **Blobs only:** with the shallow commit included, git printed `error: Could not read <parent>` (the
   checkout still succeeded); with blobs only it is silent.

   ```bash
   mkdir -p cache/objects/pack cache/objects/info
   git cat-file --batch-all-objects --batch-check='%(objecttype) %(objectname)' \
     | awk '$1=="blob"{print $2}' > blobs.txt
   test -s blobs.txt
   git pack-objects -q cache/objects/pack/pack < blobs.txt
   git verify-pack cache/objects/pack/pack-*.idx     # fail the build on a damaged pack
   chmod -R a+rX cache
   printf 'FROM scratch\nCOPY cache/objects /objects\n' > Dockerfile.gitcache
   ```

   Do not run it between 03:00 and 05:00 Europe/Berlin (nightly window).

   Use a fresh `--depth 1` checkout, so only the current files go in. The image copies `cache/objects` and nothing
   else: no `.git/config`, no token. Stale image: harmless, jobs download more. Damaged image: caught by
   `verify-pack` at build time and by the digest pin at pull time; how `git` behaves with a damaged pack was not tested.
2. **Test pod, before touching the runners.** Create `git-cache-test` in `ci-runner` with the runner's Playwright
   image, its security context, `imagePullSecrets: [{name: the-ninth-banner-git-credential}]` and the volume below,
   running `ls -l /git-cache/objects/pack && git --version`. Record the pull time and watch etcd during the pull.
   Then delete the pod. If the pull fails, stop here: nothing has changed.
3. **Commit** to `the-ninth-banner-runners/app/helmrelease.yaml`, under `values.template.spec`:

   ```yaml
   imagePullSecrets:
     - name: the-ninth-banner-git-credential
   # container "runner"
   env:
     - { name: GIT_ALTERNATE_OBJECT_DIRECTORIES, value: /git-cache/objects }
   volumeMounts:
     - { name: git-cache, mountPath: /git-cache, readOnly: true }
   # volumes
   - name: git-cache
     image:
       reference: <image>@sha256:<digest from step 1>
       pullPolicy: IfNotPresent
   ```

   ARC lets busy runners finish and starts new ones from the new template. The secret is only used by the kubelet;
   it is not mounted into the container.
4. **Later, separate commits:** the browser pool, the shard Jobs (`job-template.yaml.tpl`: both the `clone` init and
   the runner container need the mount and the variable), and the weekly digest bump.
5. Update `docs/sops/ci-runner.md` (§2c, troubleshooting row "runner pod waiting on git-cache image", version).

## 4. Verification

1. A new runner pod is Running, and `kubectl exec` shows a `.pack` file larger than 1 GB under `/git-cache/objects/pack`.
2. In a real unit job after checkout, `du -sm .git` in the workspace is below 1,000 MB (today about 2,400). This
   check fails if the cache is not used.
3. That job's tests pass and `git status --porcelain` is empty.
4. `ErrImagePull`/`ImagePullBackOff` appears on no pod in `ci-runner`.
5. After 24 h: median writes per unit job below 4.5 GB. Sum `container_fs_writes_bytes_total` with
   `container!=""`; without that filter every write counts twice.
6. After 7 days: etcd leader changes per 24 h against 15-51 in the week before. Still 6 or more: the next option is
   the second SSD per node.

## 5. Rollback

`git revert` the commit from step 3 and push. New runners start without the volume; running jobs are not affected.
If new pods hang on the image pull, the same revert fixes it. The cached image is removed by kubelet GC.

## 6. Interference notes

- Each new image means one pull (about 2.2 GB compressed plus unpacking) on each node. Pull outside the nightly
  window and not together with a node roll.
- `longhorn-priority-class-critical` sets the runner pools to 0 during its window: do not run both on the same day.
- The other half of the checkout (the files, 2.9 GB) is not solved here. Leaving the 3D assets out of jobs that do
  not need them is a change in the game repo, proposed to that session separately.
