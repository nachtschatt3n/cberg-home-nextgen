#!/bin/bash
# Init container: shallow-fetch exactly one commit of the private repo into the
# shared /work volume. The ONLY place the git credential is mounted.
#
# Disk writes (2026-12-12, etcd shares the NVMe with CI emptyDirs): a full
# checkout wrote ~4.9 GB per pod, mostly docs/art/review-shots. The fetch is
# blobless (--filter=blob:none: commit + trees only) and, with SPARSE on (the
# default), the checkout leaves out /docs/art/review-shots/, so its blobs are
# never downloaded. Git fetches the blobs of the checked-out paths in one batch
# during `git checkout`, while the credential is still mounted; the runner
# container never needs the remote. SPARSE=0 checks out the full tree (art
# jobs that read committed review shots; the trigger sets it for PICS=1).
# Only the literal value 0 turns it off, so an unreplaced template placeholder
# keeps the default.
set -euo pipefail
: "${REF:?REF (full commit sha or branch) is required}"
: "${REPO_URL:?}"
SPARSE="${SPARSE:-1}"
export HOME=/work/home GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=/opt/ci/git-askpass.sh
mkdir -p "$HOME"
t0=$(date +%s)
full_clone() {
    rm -rf /work/src
    git init -q /work/src
    cd /work/src
    git remote add origin "$REPO_URL"
    git -c credential.helper= fetch -q --depth 1 origin "$REF"
    git -c credential.helper= checkout -q --detach FETCH_HEAD
}
if [ "$SPARSE" = 0 ]; then
    mode="full"
    full_clone
else
    mode="blobless, sparse (no /docs/art/review-shots/)"
    git init -q /work/src
    cd /work/src
    git remote add origin "$REPO_URL"
    # Safety net for the first rollout: if the partial/sparse path fails for
    # a reason the old full fetch would not (a git or server quirk), log it
    # and fall back instead of losing the shard. A bad REF fails both ways.
    if ! { git sparse-checkout set --no-cone '/*' '!/docs/art/review-shots/' \
           && git -c credential.helper= fetch -q --filter=blob:none --depth 1 origin "$REF" \
           && git -c credential.helper= checkout -q --detach FETCH_HEAD; }; then
        echo "[clone] blobless/sparse checkout failed, falling back to a full fetch" >&2
        mode="full (fallback)"
        cd /
        full_clone
    fi
fi
echo "[clone] $(git rev-parse HEAD) $mode, $(du -sm /work/src | cut -f1) MB ($(( $(date +%s) - t0 ))s)"
