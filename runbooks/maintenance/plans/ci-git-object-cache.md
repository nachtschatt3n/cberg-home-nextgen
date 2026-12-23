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
est_duration_min: 60                  # test pods 15 (three nodes in turn + negative control; a guess until timed), commit + roll 10, one real CI run 25, checks 10
needs_reboot: false
exclusive: false
autonomy_override: human-gated        # attended run; operator GO given in chat 2026-12-23 (review and test pods first)
touches:
  namespaces: [ci-runner]
  resources:
    - helmrelease/the-ninth-banner-runners
    - "pod/git-cache-test-* (ci-runner, transient: one per node + one negative control)"
    - file/docs/sops/ci-runner.md
  shared: [etcd]                      # per node: one image pull, ~2.4 GB down + ~2.4 GB unpacked
depends_on: []
conflicts_with: [longhorn-priority-class-critical, cilium-1.20.6, talos-linux-1.14.6, etcd-timeouts-5000-500]
security_ref: null
capability_change: false
rollback_class: git-revert
finding_refs: []
review: ready-for-go@2026-12-23      # plan-reviewer-agent, second pass on 6b0b2535b
status: vetted                        # waits for the image (§3 step 1) and its digest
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
    why: "The change must not be live already: the runner template has exactly its four current volumes."
    run: "kubectl get autoscalingrunnerset -n ci-runner ninth-banner-k8s -o jsonpath='{.spec.template.spec.volumes[*].name}'"
    expect_exact: "runner home tmp pgdata"
sops_refs:
  - docs/sops/ci-runner.md
generated: "2026-12-23"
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
   `ninth-banner-build-k8s` that checks out `ref: line-0.6` (the active line; change
   it when the line changes) with `fetch-depth: 1`, `filter: blob:none` and the CI sparse pattern, packs the blobs
   and pushes an image. The workflow file must be on `main`, because GitHub runs `schedule` only from the default
   branch. Do not build from `main`'s contents: on 2026-12-23 that would have saved only about 4%.
   **Blobs only:** with the shallow commit included, git printed `error: Could not read <parent>` (the
   checkout still succeeded); with blobs only it is silent.

   ```bash
   IMAGE=ghcr.io/nachtschatt3n/<package name>
   mkdir -p cache/objects/pack cache/objects/info
   git cat-file --batch-all-objects --batch-check='%(objecttype) %(objectname)' \
     | awk '$1=="blob"{print $2}' > blobs.txt
   test -s blobs.txt
   git pack-objects -q cache/objects/pack/pack < blobs.txt
   git verify-pack cache/objects/pack/pack-*.idx     # fail the build on a damaged pack
   test "$(wc -l < blobs.txt)" -ge 11000                # completeness: 11,712 distinct blobs at 8544e231e
   chmod -R a+rX cache
   printf 'FROM scratch\nCOPY cache/objects /objects\n' > Dockerfile.gitcache
   # log in to ghcr first, as ci-deps.yml does; the job needs packages: write
   docker build --platform linux/amd64 -f Dockerfile.gitcache \
     --label "org.opencontainers.image.source=${GITHUB_SERVER_URL}/${GITHUB_REPOSITORY}" -t "$IMAGE:$GITHUB_RUN_ID" .
   docker push "$IMAGE:$GITHUB_RUN_ID"
   docker inspect --format '{{index .RepoDigests 0}}' "$IMAGE:$GITHUB_RUN_ID"
   ```

   Do not run it between 03:00 and 05:00 Europe/Berlin (nightly window).

   Use a fresh `--depth 1` checkout, so only the current files go in. The image copies `cache/objects` and nothing
   else: no `.git/config`, no token. Stale image: harmless, jobs download more. A damaged image is
   caught by `verify-pack` at build time and by the digest at pull time. Damage on the node's disk afterwards is
   different (tested 2026-12-23, git 2.50.1): a missing, unreadable or truncated pack falls back to a full download,
   but changed bytes inside the pack make `git checkout` fail. Remedy: §5.

   Never delete the package version whose digest is pinned in the HelmRelease: a node without the cached image could
   then start no runner.
2. **Test pods, before touching the runners.** One pod per node, one after the other (`nodeName` set), with the
   runner's image, security context and `imagePullSecrets: [{name: the-ninth-banner-git-credential}]`,
   `priorityClassName: ci-low-runner`, a 2Gi memory limit, an emptyDir at `/tmp` and the volume from step 3. Command:

   ```bash
   set -e
   git verify-pack /git-cache/objects/pack/*.idx
   git init -q /tmp/x
   n=$(GIT_ALTERNATE_OBJECT_DIRECTORIES=/git-cache/objects git -C /tmp/x cat-file --batch-all-objects --batch-check | wc -l)
   echo "objects=$n"; test "$n" -ge 11000
   ```

   PASS: `Succeeded` on all three nodes. The first pull also proves that the Secret can read the new package. Record
   the pull times and watch etcd during each pull. Negative control: the same pod with an all-zero digest must show
   `ErrImagePull` or `ImagePullBackOff` in the query of §4 item 4. Delete all test pods. If any check fails, stop:
   nothing has changed.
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
   the runner container need the mount and the variable), and the weekly digest bump
   (owner: this repo's operations session; without it the saving shrinks every week).
5. Update `docs/sops/ci-runner.md` (§2 Credential row: the kubelet now also uses the Secret to pull; §2c, troubleshooting row "runner pod waiting on git-cache image", version).

## 4. Verification

The pod has two containers: use `kubectl exec -n ci-runner <pod> -c runner -- ...` for items 1 to 3.

1. A new runner pod is Running, and `kubectl exec` shows a `.pack` file larger than 1 GB under `/git-cache/objects/pack`.
2. In a running `unit` or `checks` job, right after checkout, in `/runner/_work/the-ninth-banner/the-ninth-banner`:
   `du -sm .git` is below 1,000 **and** `du -sm --exclude=.git .` is above 2,000. The second value rules out the
   small sparse jobs, whose `.git` is always small.
3. At the same moment `GIT_OPTIONAL_LOCKS=0 git status --porcelain` is empty; the job later succeeds.
4. This prints nothing (the negative control in §3 step 2 must have matched the same command):

   ```bash
   kubectl get pods -n ci-runner -o jsonpath='{range .items[*]}{.metadata.name}{" "}{.status.containerStatuses[*].state.waiting.reason}{"\n"}{end}' \
     | grep -E 'ErrImagePull|ImagePullBackOff'
   ```
5. At least 24 h after the roll, below 4.5 (baseline 6.05 GB over 131 pods, 2026-12-23):

   ```promql
   quantile(0.5, sum by (pod) (max_over_time(container_fs_writes_bytes_total{namespace="ci-runner",container="runner",pod=~"ninth-banner-k8s-.*runner.*"}[24h])) > 1e9) / 1e9
   ```
6. After 7 days: etcd leader changes per 24 h against 15-51 in the week before. Still 6 or more: the next option is
   the second SSD per node.

## 5. Rollback

`git revert` the commit from step 3 and push. New runners start without the volume; running jobs are not affected.
If new pods hang on the image pull, the same revert fixes it. It is also the remedy if checkouts
fail with "packed object ... is corrupt". The cached image stays on each node until its disk passes 70% (kubelet
image GC), about 2.4 GB per image version.

## 6. Interference notes

- Each new image means one pull per node: about 2.4 GB downloaded plus about 2.4 GB unpacked;
  Talos discards the compressed layer afterwards. Pull outside the nightly
  window and not together with a node roll.
- `longhorn-priority-class-critical` sets the runner pools to 0 during its window: do not run both on the same day.
  The same applies to `cilium-1.20.6` (it edits the same HelmRelease), `talos-linux-1.14.6` and
  `etcd-timeouts-5000-500`.
- The other half of the checkout (the files, 2.9 GB) is not solved here. Leaving the 3D assets out of jobs that do
  not need them is a change in the game repo, proposed to that session separately.
