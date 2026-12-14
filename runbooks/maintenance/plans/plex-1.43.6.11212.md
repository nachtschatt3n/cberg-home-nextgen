---
plan_id: plex-1.43.6.11212
component: plex
pr: null                              # No Renovate PR. Surfaced by coverage.py as lane=PLAN
                                      # (needs_plan_group plex-1.43.6.11212), dispatched by
                                      # nightly:2026-12-03 Step 0.5 (c). Version finding F-4b7ecd9c.
kind: image
current: "1.43.5.11079-b3b13e506"     # re-verified live 2026-12-03: statefulset/plex-plex-media-server
                                      # image index.docker.io/plexinc/pms-docker:1.43.5.11079-b3b13e506,
                                      # pod imageID sha256:6d778d41daae68f89115aa87a44ae14a96b23e71a2093da173b5a9aac4091336
                                      # (= registry index digest of that tag), /identity reports the same build.
target: "1.43.6.11212-fa660d0cd"      # Docker Hub tag pushed 2026-12-01T22:57Z, manifest LIST digest
                                      # sha256:78be67b5a53da4ca21c9c78614486b9e54a39715f2c4eb558b451c7ff49e02ff
                                      # (registry-1.docker.io HEAD; `latest` carries the same digest).
                                      # plex.tv PUBLIC and plexpass channels both = this build.
                                      # Pin stays TAG-ONLY, matching the house form for this HR.
update_type: minor                    # Plex's third component moves (1.43.5 -> 1.43.6): a new server
                                      # line, not a rebuild on the same line. coverage.py labels it "patch"
                                      # because it reads the 4th field; the notes (§1.1) read like a minor.
risk: medium                          # Not a G3 false positive this time in substance: the hold was the
                                      # same "release notes unavailable" lookup gap (§6 repo correction),
                                      # but the notes, once read, carry (a) a rewrite of transcoder GPU
                                      # discovery + a changed hardware-decode decision, on a server whose
                                      # HardwareDevicePath is PINNED to a PCI id, (b) a new line, so a
                                      # forward-only library-DB migration is likely (§1.3), (c) a
                                      # re-analysis of affected audio items after start. Single-replica
                                      # StatefulSet (delete-then-create, no Multi-Attach), config on
                                      # longhorn-static RWO, media on CIFS mounted unchanged.
est_duration_min: 40                  # pre-checks + baselines 8, DB copy + rollback proof 4,
                                      # edit/commit/push/propagate 5, pull (~160 MB amd64) + start +
                                      # migration 8, gates §4 10, slack 5
needs_reboot: false
touches:
  namespaces: [media]
  resources:
    - helmrelease/plex                       # the only file change: values.image.tag
    - statefulset/plex-plex-media-server     # one pod replaced (plex-plex-media-server-0)
    - service/plex-plex-media-server         # unchanged; LB 192.168.55.30:32400 endpoints move
    - httproute/plex                         # unchanged; host unreachable ~2-5 min during the roll
    - pvc/plex-config                        # longhorn-static RWO 10Gi (PV/volume plex-config); remounted,
                                             # library DB migrated FORWARD by the new PMS on first start
    - pvc/plex-media-smb                     # cifs-plex-media, subdir "/", CATASTROPHIC tier; remounted
                                             # only. NO PVC/PV action of any kind in this plan.
    - cronjob/media-plex-fs-classifier       # unchanged; Plex API consumer - see §6
  shared: [igpu-i915, media]          # igpu-i915: pod requests+limits gpu.intel.com/i915: 1 and mounts
                                      # /dev/dri (hostPath); on k8s-nuc14-01 today (with jellyfin, makemkv,
                                      # immich-ml), no nodeSelector. media: remount of the //NAS/media share
                                      # ROOT (subdir /), shared with Jellyfin and the library-tools CronJobs.
                                      # gateway/envoy NOT perturbed: HTTPRoute and Gateways are not edited.
depends_on: []
conflicts_with:
  - media-naming-p3                   # renames files under cifs-plex-media and drives Plex
                                      # re-identification; G4 library counts would move for a reason
                                      # that is not the image.
  - intel-fleet-0.37.2                # intel GPU device-plugin bump: the 0.37.2 roll once ZEROED i915
                                      # allocatable (memory: project_intel_device_plugin_operator_stale_ds);
                                      # our new pod is a GPU pod and G8 asserts the GPU. Attribution and
                                      # schedulability both break if they interleave. Kept while that
                                      # draft is open (0.37.3 is its successor).
  - intel-fleet-0.37.3                # open draft successor of 0.37.2; lists plex-1.43.6.11212
                                      # ("reciprocal moves here"). Same GPU-plugin roll hazard.
  - makemkv-26.12.1                   # open draft; lists plex-1.43.6.11212: same nuc14-01 i915 pool and
                                      # same media namespace; its GPU probes and G8 would confuse each other.
  - helm-drift-detection              # adds driftDetection to every HR incl. media/plex; its P2
                                      # intel-gpu-plugin roll means NEW GPU pods cannot schedule ~1 min/node.
  - flux-oci-chart-sources            # premise-lists the plex GitRepository and baselines Plex; interleaving
                                      # breaks attribution.
  - frigate-reolink-go2rtc-flv        # shares igpu-i915 (frigate is a GPU consumer); a same-window GPU
                                      # change on either side confuses G8.
  - kube-prometheus-stack-94.5.0      # §4 G9 reads Prometheus (the window's instrument is shared infra).
                                      # Open plan (now targeting 94.6.0); lists plex-1.43.6.11212 back.
                                      # 93.3.0 is status: superseded (applied at 94.4.0).
  - talos-linux-1.14.6                # exclusive node roll (GPU node, CIFS remounts).
exclusive: false
security_ref: null                    # no security_evidence for this group. Upstream "(Security)" category
                                      # items exist in the notes; they are not reproduced here (§1.2).
capability_change: false              # Decided from the notes against OUR config, not "to be safe":
                                      # no new route, permission, exposure or user-facing feature reaches
                                      # our data path. The "Added" items are: DB-migration progress in the
                                      # existing 503 maintenance response; legacy-agent host / third-party
                                      # plug-ins only run when legacy agents are used (all 3 sections use
                                      # tv.plex.agents.* and the Plug-ins dir is empty, measured 2026-12-03);
                                      # faster loudness analysis; trailers follow the red-band setting.
                                      # The transcoder changes are bugfix-class (decode capability check,
                                      # GPU discovery) and are GATED by G8, not waved through. A reviewer
                                      # who finds a user-visible behaviour change on our path may flip it.
rollback_class: backup-restore        # 1.43.5.11029 MIGRATED the library DB (schema_migrations 447 -> 448,
                                      # measured on butler copies 2026-10-28); 11079 did not (448 in the
                                      # pre-11079 copy and in every butler copy since, 2026-12-03). A new
                                      # line (1.43.6) is the likeliest place for a migration. A plain git
                                      # revert would put the OLD binary on a NEWER DB; Plex does not support
                                      # downgrade, so rollback restores the §3.2 pre-change copy (§5).
backup_gate: "§3.2: a FRESH consistent copy of the live library DB taken in-pod with Plex SQLite `.backup` (online-backup API, safe against the live WAL) into the Databases dir as pre-11212-<UTC-ts>.com.plexapp.plugins.library.db (plus the blobs DB the same way), BEFORE the tag edit is pushed. PASS = opened with `file:<copy>?mode=ro&immutable=1`: `pragma integrity_check` prints exactly `ok` AND `select count(*) from schema_migrations` equals the §2.6 SM_BASE (448 at authoring) AND `select count(*) from metadata_items` is >= 1 and equals the same count read from the live DB in the same minute (4584 at authoring). §3.2b then proves the restore path on the copy. Secondary layers: the PMS butler copy com.plexapp.plugins.library.db-<date> <= 3 days old (2026-12-03 at authoring), and the nightly Longhorn backup of volume plex-config FRESH < 26h (`runbooks/longhorn-backup-age.py plex-config --max-hours 26`, measured `3.6h FRESH via backup-cr` 2026-12-03; re-measured 2026-12-12: `14.2h FRESH via backup-cr`, backup at 2026-12-11T23:11Z)."
restore_proof: "§3.2b: before the push, a scratch copy of the §3.2 copy (/tmp/rb-proof.db) opens with Plex SQLite, pragma integrity_check prints ok, and count(*) from schema_migrations equals SM_BASE; cmp proves the byte-compare used in §5.3 detects a 1-byte difference (SAME_OK + DIFF_DETECTED). Any other output = STOP, do not push."
finding_refs: [F-4b7ecd9c]            # "plex: image plexinc/pms-docker 1.43.5.11079-b3b13e506 ->
                                      # 1.43.6.11212-fa660d0cd" - queried 2026-12-03 with SWEEP_PG_DSN up
                                      # (`finding list --grep plex` and `--grep pms-docker`). F-ba0fe5d7
                                      # (plex chart source UNRESOLVED) is a different job, not answered here.
review: ready-for-go@2026-12-12   # plan-reviewer round 3 (2026-12-12): ready-for-go, 0 blocking; premises 9/9 PASS; G5 2-line quick_check gate replay-tested
status: awaiting-go  # nightly:2026-12-14 (cron, unattended): premises 9/9 PASS, SD-11 preapproval derived, but DEFERRED by the window dispatcher rule "unattended applies only low-risk plans" (risk medium, forward-only DB migration, backup-restore rollback); go_no_go ingested to home-operation. Prior: 2026-12-12 final scheduler: vetted after round-3 review. AUTO-BACKUP-GATED; once vetted maintenance-plan.py derives SD-11 pre-approval (interruption-tolerant, backup-restore rollback, nightly). Earlier: round-2 NEEDS-FIX applied in place: G5 now requires quick_check == ok on the whole 2-line output (old tail -1 passed a corrupt DB; fail-proof in G5). Needs re-review before any window; then a nightly after 12-13 with operator GO
window: "nightly:2026-12-14"   # 2026-12-12 final scheduler: first nightly AFTER the 2026-12-13 Step 0 (reviewer); nightly:2026-12-13 holds
                                 # mcpo-0.0.22. 40 min fits the nightly budget; no conflicts_with plan holds this slot. SD-11 pre-approved (no per-plan GO by policy; operator may veto by moving the window);
                                 # push between :32 and :50 past the hour and confirm the butler copy is fresh first.
premises:
  - id: sts-image-is-current
    why: >-
      current:, the DB-migration baseline and every count below were captured
      against this exact tag. If the StatefulSet already moved, this plan is stale.
    run: kubectl get statefulset plex-plex-media-server -n media -o jsonpath='{.spec.template.spec.containers[0].image}'
    expect_contains: "plexinc/pms-docker:1.43.5.11079-b3b13e506"
  - id: repo-pin-is-current
    why: "The §3.1 sed anchors on this exact line; if it is gone the edit is a no-op and the window would 'pass' without changing anything."
    run: "grep -c 'tag: 1.43.5.11079-b3b13e506$' kubernetes/apps/media/plex/app/helmrelease.yaml"
    expect_exact: "1"
  - id: hr-ready
    why: "A HelmRelease already failing would mask whether the bump itself reconciled."
    run: kubectl get helmrelease plex -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}'
    expect_exact: "True"
  - id: chart-source-unchanged
    why: >-
      The chart is a GitRepository pinned by commit (helm-chart-1.9.0). This plan
      changes only the image; a moved chart commit in the same reconcile breaks
      attribution of any failure.
    run: kubectl get gitrepository plex -n flux-system -o jsonpath='{.spec.ref.commit}'
    expect_exact: "96d39230ad375c941505bd1ba024d354e73a6caf"
  - id: media-class-still-retain
    why: >-
      storage-safety.md: cifs-plex-media is CATASTROPHIC tier (subdir /). This plan
      performs NO PVC action, but if the class ever reads Delete the executor must
      STOP before touching anything in this namespace.
    run: kubectl get sc cifs-plex-media -o jsonpath='{.reclaimPolicy}'
    expect_exact: "Retain"
  - id: media-pv-still-retain
    why: "The bound PV carries its own reclaim policy; it must also be Retain."
    run: kubectl get pv pvc-93fb23f2-2de0-4e73-8507-d53d058f77cf -o jsonpath='{.spec.persistentVolumeReclaimPolicy}'
    expect_exact: "Retain"
  - id: config-volume-healthy
    why: "The secondary rollback layer is the nightly Longhorn backup of this volume; it must be attached and healthy."
    run: kubectl get volumes.longhorn.io plex-config -n storage -o jsonpath='{.status.state}/{.status.robustness}'
    expect_exact: "attached/healthy"
  - id: plex-pod-not-restarting
    why: "A pod already restarting would make G1 (restartCount 0 on the new pod) meaningless as a baseline."
    run: kubectl get pod plex-plex-media-server-0 -n media -o jsonpath='{.status.containerStatuses[0].restartCount}'
    expect_exact: "0"
  - id: i915-allocatable-all-nodes
    why: >-
      The new pod requests gpu.intel.com/i915: 1 and is created only after the old
      one is deleted; if the device plugin has zeroed allocatable anywhere (the
      intel-plugins 0.37.2 failure shape) the pod can go Pending with Plex down.
    run: kubectl get nodes -o jsonpath='{.items[*].status.allocatable.gpu\.intel\.com/i915}'
    expect_exact: "5 5 5"
sops_refs:
  - docs/sops/application-update.md
  - docs/sops/storage-safety.md
  - docs/sops/longhorn.md
  - docs/sops/verification-contents-not-shape.md
  - docs/sops/vulnerability-disclosure.md
generated: "2026-12-03"
---

# Plex Media Server 1.43.5.11079 -> 1.43.6.11212 (no PR)

## 1. Summary & why held

**Change:** one line in `kubernetes/apps/media/plex/app/helmrelease.yaml`,
`values.image.tag: 1.43.5.11079-b3b13e506 -> 1.43.6.11212-fa660d0cd`. Chart
(GitRepository `flux-system/plex`, commit `96d39230`, chart 1.9.0) unchanged.

**Why held:** coverage G3 "could not verify the release notes (unavailable)",
earned autonomy 0 green / 0 reverts. The lookup gap is the same one the
predecessor plan (`plex-1.43.5.11079`, executed 2026-11-03) recorded:
`check-all-versions.py` has no release-notes source for `plexinc/pms-docker`
(§6 repo correction, still owed). The notes DO exist; read below. Unlike the
predecessor, this is a new server line with real transcoder changes, so the
hold is substantively right: `risk: medium`.

### 1.1 Primary-source release notes (read 2026-12-03)

Source: `https://plex.tv/api/downloads/5.json` (`computer.Linux`). Public AND
plexpass channel both = `1.43.6.11212-fa660d0cd`, `release_date` 1795453056 =
2026-11-23T16:57Z. Items that reach our config, quoted:

- Added: "(API) Report database migration progress in the 503 maintenance
  response (PM-6391)" — implies this line may run a migration; our
  startupProbe (180 x 10 s = 30 min) tolerates a long first start.
- Added: "(Agents) Only run the legacy agent host when a library uses legacy
  agents or they're allowed (PM-6448)" and "(Plug-ins) Third-party plug-ins
  that aren't agents only run when 'Show legacy agents during library setup'
  is on" — **no effect for us**: sections 1/2/3 use `tv.plex.agents.movie`,
  `tv.plex.agents.series`, `tv.plex.agents.music`; the `Plug-ins` dir is empty
  (both measured 2026-12-03).
- Fixed: "(Transcoder) Hardware decoding was chosen for H.264, HEVC, VP8, VP9,
  MPEG-1, MPEG-2, MPEG-4, H.263 and VC-1 without checking the GPU could decode
  them (PM-6267)" and "(Transcoder) Improved GPU discovery and de-duplication
  (PM-6211)" — **the main risk**: our `HardwareDevicePath` is pinned in
  Preferences.xml to `8086:7d55:1043:88c8@0000:00:02.0` ("Intel Meteor Lake-P
  [Intel Arc Graphics]"). If the rewritten discovery identifies the device
  differently, the pin no longer matches an enumerated device and hardware
  transcoding silently falls back to software (CPU) while everything else is
  green. G8 asserts the device is still enumerated under the SAME id.
- Fixed: "(Transcoder) The server could crash when hardware transcoding on
  Intel Arc GPUs without Resizable BAR enabled (PM-5504)" — our iGPU is
  reported as Arc Graphics; a fix, not a risk, but on the same code path.
- Fixed: "(Analysis) AAC audio profiles are now properly detected; affected
  items are re-analyzed (SUBS-6515)" — expect a background re-analysis after
  first start (CPU; memory limit 2Gi). G9 watches restarts/OOM.
- Fixed: "(Database) A Database Cache Size of 2048 MB or more left the database
  with almost no cache. The setting is now limited to 8-1024 MB" — ours is
  `DatabaseCacheSize=40`; unaffected.
- Fixed: "(Auto Update) The server update channel now defaults to Public
  rather than a nonexistent channel" — ours reads `ButlerUpdateChannel=16`
  (that nonexistent default); PMS self-update is irrelevant in the container.
- Fixed: "(Preferences) A preference changed through /:/prefs could revert to
  its earlier value (PM-6416)" — we set prefs only via `PLEX_PREFERENCE_*` env
  at container start.

No item is marked breaking; no operator migration step is required.

### 1.2 Upstream "(Security)" category items

The notes contain two items in Plex's own "(Security)" category. Their
subject and operational reading are not reproduced here (`docs/sops/vulnerability-disclosure.md`). This
plan gates the proxied-auth behaviour as the predecessor did (G7). No sweep
security finding exists for this image; if one is filed, it belongs on the DB
and this plan should then carry its `security_ref`.

### 1.3 Forward-only DB step (measured)

`schema_migrations` (read `immutable=1` on butler copies and the pre-change
copy the predecessor left in the Databases dir):

| copy | rows | build |
|---|---|---|
| butler 2026-10-19 | 447 | 1.43.4 |
| butler 2026-10-28 | 448 | 1.43.5.11029 (migrated) |
| `pre-11079-20261103T092434Z...` | 448 | 11029, just before 11079 |
| butler 2026-11-24 / 11-27 / 11-30 / 12-03, live DB | 448 | 1.43.5.11079 (did NOT migrate) |

Newest migration row `202609141200`. A line change is the likeliest place for
a new row; Plex does not support an older binary on a migrated DB. Hence
`rollback_class: backup-restore` with a fresh pre-change copy (§3.2). If G5
records no new row, §5 degrades to a plain revert.

### 1.4 Wiring

StatefulSet `plex-plex-media-server` (1 replica, `RollingUpdate` partition 0 =
delete-then-create, immune to Multi-Attach), container
`plex-plex-media-server-pms`, node k8s-nuc14-01 today, no nodeSelector,
i915 request/limit 1 + hostPath `/dev/dri`. **Probes now render** (F-170214c3
fixed in `8d15de51`): startup `/identity` 180 x 10 s, liveness 5 x 30 s,
readiness 3 x 30 s — this changes the §5.3 restore clock (see there).
Service LoadBalancer `192.168.55.30:32400` (Cilium LB-IPAM). HTTPRoute `plex`
on `envoy-internal` (`https`). Storage: `plex-config` (longhorn-static, 10Gi,
37 % used, 6.3G free) at `/config`; `plex-media-smb` (cifs-plex-media, subdir
`/`, Retain, CATASTROPHIC tier) at `/data`. Library: 3 sections (movie / show /
artist). API consumers: the library-tools CronJobs in §6.

## 2. Pre-checks

Run from the repo root on the Mac, zsh. Any FAIL = STOP, do not push.

2.0 Shell state. Every block runs in a FRESH shell; values are written to
`$W/state.env` / `$W/counts.base` and every later block starts with
`. /tmp/plex-11212-win/fns.sh`. Paste once:

```bash
mkdir -p /tmp/plex-11212-win
rm -f /tmp/plex-11212-win/state.env /tmp/plex-11212-win/counts.*   # a stale state file must not satisfy later guards
cat > /tmp/plex-11212-win/fns.sh <<'FNS'
W=/tmp/plex-11212-win
DBDIR="/config/Library/Application Support/Plex Media Server/Plug-in Support/Databases"
T=$(kubectl get secret -n media media-manager-tokens -o jsonpath='{.data.PLEX_TOKEN}' | base64 -d)
D=$(kubectl get secret -n flux-system cluster-secrets -o jsonpath='{.data.SECRET_DOMAIN}' | base64 -d)
pms() { kubectl exec -n media plex-plex-media-server-0 -c plex-plex-media-server-pms -- "$@"; }
save() { grep -v "^$1=" "$W/state.env" 2>/dev/null > "$W/state.tmp"; printf '%s=%s\n' "$1" "$2" >> "$W/state.tmp"; mv "$W/state.tmp" "$W/state.env"; }
[ -f "$W/state.env" ] && . "$W/state.env"
true
FNS
. /tmp/plex-11212-win/fns.sh; test -n "$T" -a -n "$D" && echo FNS_OK
```

PASS = `FNS_OK`. Empty `$T`/`$D` = STOP (later gates would run vacuously).

2.1 Premises:

```bash
.venv/bin/python3 runbooks/plan-premises.py plex-1.43.6.11212 --require-premises
```

PASS = every premise PASS, no `REFUSED`.

2.2 Target tag still the same build, and still the public build:

```bash
TOK=$(curl -s 'https://auth.docker.io/token?service=registry.docker.io&scope=repository:plexinc/pms-docker:pull' | python3 -c 'import sys,json;print(json.load(sys.stdin)["token"])')
curl -sI -H "Authorization: Bearer $TOK" \
  -H 'Accept: application/vnd.docker.distribution.manifest.list.v2+json, application/vnd.oci.image.index.v1+json' \
  https://registry-1.docker.io/v2/plexinc/pms-docker/manifests/1.43.6.11212-fa660d0cd | grep -i docker-content-digest
curl -s https://plex.tv/api/downloads/5.json | python3 -c 'import sys,json;print(json.load(sys.stdin)["computer"]["Linux"]["version"])'
```

PASS = `sha256:78be67b5a53da4ca21c9c78614486b9e54a39715f2c4eb558b451c7ff49e02ff`
(a different digest = upstream re-pushed the tag: STOP, re-review) and
`1.43.6.11212-fa660d0cd` (a newer version = target drifted: STOP, refresh
this plan in place per README "When the held target MOVES").

2.3 Storage-safety pre-flight (CLAUDE.md one-liner, read-only):

```bash
PV=$(kubectl get pvc plex-media-smb -n media -o jsonpath='{.spec.volumeName}') && \
  kubectl get pv $PV -o jsonpath='{.spec.csi.volumeAttributes}' | python3 -m json.tool && \
  echo "reclaim=$(kubectl get pv $PV -o jsonpath='{.spec.persistentVolumeReclaimPolicy}')"
```

PASS = `reclaim=Retain` (subdir `/` is expected and is exactly why NOTHING in
this plan touches the PVC/PV). This plan never deletes, recreates or edits any
PVC or PV; any step that would = STOP.

2.4 Backups (secondary rollback layers):

```bash
.venv/bin/python3 runbooks/longhorn-backup-age.py plex-config --max-hours 26
. /tmp/plex-11212-win/fns.sh
pms sh -c "cd \"$DBDIR\" && ls com.plexapp.plugins.library.db-20* | sort | tail -1 && df -Pk /config | tail -1"
```

PASS = line ends `FRESH` (measured 2026-12-03 `3.6h FRESH via backup-cr`);
newest dated butler copy at most 3 days old; `/config` available >= 1 GiB
(6.3G at authoring).

2.5 No one is watching (a restart kills streams):

```bash
. /tmp/plex-11212-win/fns.sh
curl -s -H "X-Plex-Token: $T" http://192.168.55.30:32400/status/sessions | grep -o '<MediaContainer size="[0-9]*"'
```

PASS = `<MediaContainer size="0"`. Non-zero = wait (re-check every 5 min up to
20 min, then defer). Empty output = token or LB path broken: STOP.

2.6 Baselines (COUNTS only in the window log, never titles):

```bash
. /tmp/plex-11212-win/fns.sh
cat > /tmp/plex-11212-win/counts.sh <<'EOF'
#!/bin/zsh
T=$(kubectl get secret -n media media-manager-tokens -o jsonpath='{.data.PLEX_TOKEN}' | base64 -d)
kubectl exec -n media plex-plex-media-server-0 -c plex-plex-media-server-pms -- env T="$T" sh -c '
for k in $(curl -s -H "X-Plex-Token: $T" http://127.0.0.1:32400/library/sections | grep -o "<Directory [^>]*" | sed -n "s/.* key=\"\([0-9]*\)\".*/\1/p"); do
  n=$(curl -s -H "X-Plex-Token: $T" -H "X-Plex-Container-Start: 0" -H "X-Plex-Container-Size: 0" "http://127.0.0.1:32400/library/sections/$k/all" | grep -o "totalSize=\"[0-9]*\"" | head -1 | tr -dc 0-9)
  echo "section$k=${n:-MISSING}"
done' | sort
EOF
chmod +x /tmp/plex-11212-win/counts.sh
/tmp/plex-11212-win/counts.sh > "$W/counts.base"; cat "$W/counts.base"
test "$(wc -l < "$W/counts.base")" -eq 3 && ! grep -q MISSING "$W/counts.base" && echo COUNTS_BASE_OK
```

PASS = three lines, no `MISSING`, `COUNTS_BASE_OK` (measured 2026-12-03 via the
LB: `section1=503`, `section2=21`, `section3=20`). Negative control (predecessor,
2026-11-03): a bad token prints no section line at all, so `wc -l` = 3 fails
closed. Counts can legitimately move by intake between baseline and G4 if
`media-intake-watcher` runs — §2.7 timing avoids that.

```bash
. /tmp/plex-11212-win/fns.sh
SM_BASE=$(pms sh -c "cd \"$DBDIR\" && \"/usr/lib/plexmediaserver/Plex SQLite\" 'file:com.plexapp.plugins.library.db?mode=ro' 'select count(*) from schema_migrations;'")
HW_ENUM=$(curl -s -H "X-Plex-Token: $T" http://192.168.55.30:32400/:/prefs | grep -o '<Setting id="HardwareDevicePath"[^>]*>' | grep -o 'value="[^"]*"' | cut -d'"' -f2)
print -r -- "SM_BASE=$SM_BASE HW=$HW_ENUM"
case "$SM_BASE" in ''|*[!0-9]*) echo "SM_BASE_NOT_A_NUMBER"; false;; esac && test -n "$HW_ENUM" && save SM_BASE "$SM_BASE" && save HW_VALUE "$HW_ENUM" && echo SAVED
```

PASS = `SM_BASE=448` (at authoring), `HW=8086%3a7d55%3a1043%3a88c8@0000%3a00%3a02.0`,
`SAVED`. Error text instead of a number, or an empty HW value = STOP.
Only the BARE device id is saved: `save` writes `KEY=value` unquoted, so a
saved `value="..."` token would lose its quotes when `fns.sh` sources
`state.env` and G8 would then never match (review 2026-12-12). Measured live
2026-12-12 with this exact extraction: `HW=8086%3a7d55%3a1043%3a88c8@0000%3a00%3a02.0`.

```bash
. /tmp/plex-11212-win/fns.sh
curl -s -o /dev/null -w 'proxied-auth %{http_code}\n'   -H "X-Plex-Token: $T" "https://plex.$D/library/sections"
curl -s -o /dev/null -w 'proxied-noauth %{http_code}\n' "https://plex.$D/library/sections"
curl -s -o /dev/null -w 'lb %{http_code}\n' http://192.168.55.30:32400/identity
```

PASS = `proxied-auth 200`, `proxied-noauth 401` (both measured 2026-12-03),
`lb 200`.

2.7 Timing: `media-intake-watcher` runs `*/30` (Berlin) and
`media-metadata-coverage` at `:00`. Push in §3.3 between :32 and :50 past the
hour so the outage and the G4 count fall between them. In the nightly
(03:30 start) that means a push at ~04:32-04:50 after Step 0; in an attended
day window, the first :32-:50 slot after Step 0.

## 3. Steps

3.1 Edit (dry-tested on a scratch copy with BSD sed 2026-12-03; diff is
exactly one line):

```bash
sed -i '' 's/tag: 1\.43\.5\.11079-b3b13e506$/tag: 1.43.6.11212-fa660d0cd/' kubernetes/apps/media/plex/app/helmrelease.yaml
git diff --stat kubernetes/apps/media/plex/app/helmrelease.yaml
grep -c 'tag: 1.43.6.11212-fa660d0cd$' kubernetes/apps/media/plex/app/helmrelease.yaml
```

Expected diff (from the dry run):

```
38c38
<       tag: 1.43.5.11079-b3b13e506
---
>       tag: 1.43.6.11212-fa660d0cd
```

PASS = `1 file changed, 1 insertion(+), 1 deletion(-)` and grep prints `1`.
Do not commit yet.

3.2 BACKUP GATE — fresh consistent DB copy, BEFORE the push:

```bash
. /tmp/plex-11212-win/fns.sh
test -n "$SM_BASE" || { echo "GUARD: SM_BASE unset, run §2.6 first"; false; }
TS=$(date -u +%Y%m%dT%H%M%SZ)
CP="pre-11212-$TS.com.plexapp.plugins.library.db"
CPB="pre-11212-$TS.com.plexapp.plugins.library.blobs.db"
save TS "$TS"; save CP "$CP"; save CPB "$CPB"
pms sh -c "cd \"$DBDIR\" && \
  \"/usr/lib/plexmediaserver/Plex SQLite\" com.plexapp.plugins.library.db \".backup '$CP'\" && \
  \"/usr/lib/plexmediaserver/Plex SQLite\" com.plexapp.plugins.library.blobs.db \".backup '$CPB'\" && \
  chown plex:plex \"$CP\" \"$CPB\" && ls -la \"$CP\" \"$CPB\""
pms sh -c "cd \"$DBDIR\" && \
  \"/usr/lib/plexmediaserver/Plex SQLite\" \"file:$CP?mode=ro&immutable=1\" 'pragma integrity_check; select count(*) from schema_migrations; select count(*) from metadata_items;' && \
  \"/usr/lib/plexmediaserver/Plex SQLite\" \"file:com.plexapp.plugins.library.db?mode=ro\" 'select count(*) from metadata_items;' && \
  \"/usr/lib/plexmediaserver/Plex SQLite\" \"file:$CPB?mode=ro&immutable=1\" 'pragma integrity_check;'"
```

PASS = output lines in order: `ok`, `$SM_BASE`, N (>= 1; 4584 at authoring),
the same N from the live DB, `ok`. Copy sizes ~40 MB / ~47 MB. Any
`unable to open database file`, an integrity line other than `ok`, or an N
mismatch = STOP, do not push; delete nothing. (Same commands executed
successfully in the predecessor window 2026-11-03; its copies
`pre-11079-20261103T092434Z.*` are still in the dir and read 448 today.)

3.2b **Rollback proof, BEFORE the push** (non-destructive):

```bash
. /tmp/plex-11212-win/fns.sh
test -n "$CP" -a -n "$CPB" -a -n "$SM_BASE" || { echo "GUARD: state missing"; false; }
pms sh -c "cd \"$DBDIR\" && sha256sum \"$CP\" \"$CPB\" && df -Pk . | tail -1" | tee "$W/copy.sha"
pms sh -c 'test -d /var/run/s6/services/plex && test -x /usr/bin/s6-svc && command -v sha256sum >/dev/null && command -v pgrep >/dev/null && echo TOOLING_OK || echo TOOLING_MISSING'
pms sh -c "cd \"$DBDIR\" && cp -p \"$CP\" /tmp/rb-proof.db && \"/usr/lib/plexmediaserver/Plex SQLite\" /tmp/rb-proof.db 'pragma integrity_check; select count(*) from schema_migrations;'; rm -f /tmp/rb-proof.db"
pms sh -c "cd \"$DBDIR\" && cp -p \"$CP\" /tmp/rb-a.db && cp -p \"$CP\" /tmp/rb-b.db && printf x >> /tmp/rb-b.db && { cmp -s /tmp/rb-a.db \"$CP\" && echo SAME_OK; cmp -s /tmp/rb-b.db \"$CP\" || echo DIFF_DETECTED; }; rm -f /tmp/rb-a.db /tmp/rb-b.db"
```

PASS = two sha256 lines + free space >= 200000 KiB, `TOOLING_OK` (s6 service
dir and `/usr/bin/s6-svc` verified present in the 11079 image 2026-12-03;
`/command/s6-svc` does NOT exist), then `ok` and `$SM_BASE`, then `SAME_OK` and
`DIFF_DETECTED`. Anything else = STOP, do not push.

3.3 Commit and push (shared worktree rules):

```bash
cat > /tmp/plex-11212-msg.txt <<'EOF'
fix(plex): bump plexinc/pms-docker 1.43.5.11079 -> 1.43.6.11212 (plan plex-1.43.6.11212)

New 1.43.6 server line. Release notes read from the plex.tv downloads API.
Pre-change library DB copy taken in-pod (backup gate) before push.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
git commit --only kubernetes/apps/media/plex/app/helmrelease.yaml -F /tmp/plex-11212-msg.txt
git log -1 --format=%s
git show --stat HEAD
```

PASS = the subject is the one above (amend before push if not) and only
`kubernetes/apps/media/plex/app/helmrelease.yaml` is listed. Record BOTH values
BEFORE the push (Flux may start the new pod the moment the push lands):

```bash
. /tmp/plex-11212-win/fns.sh; save COMMIT_SHA $(git rev-parse HEAD); save PUSH_TS $(date -u +%s)
git push
```

Flux webhook delivers; no manual reconcile unless the HR has not picked up the
new values within 10 min, then `flux reconcile helmrelease plex -n media --with-source` once.

## 4. Verification

Every block starts with `. /tmp/plex-11212-win/fns.sh`. Do NOT rely on
`rollout status` or a fixed sleep (it green-lights the old generation; a first
start may run a DB migration and answer 503 meanwhile). Poll `/identity` for the
TARGET build, then the library API; a timeout is a FAIL:

```bash
. /tmp/plex-11212-win/fns.sh
for i in $(seq 1 60); do
  pms curl -s -m 5 http://127.0.0.1:32400/identity 2>/dev/null | grep -q 'version="1.43.6.11212-fa660d0cd"' && { echo IDENTITY_READY; break; }
  sleep 15
done; [ "$i" -lt 60 ] || echo IDENTITY_TIMEOUT
for j in $(seq 1 20); do
  c=$(curl -s -o /dev/null -w '%{http_code}' -m 5 -H "X-Plex-Token: $T" http://192.168.55.30:32400/library/sections); [ "$c" = 200 ] && { echo LIBRARY_READY; break; }; sleep 15
done; [ "$j" -lt 20 ] || echo LIBRARY_TIMEOUT
```

PASS = `IDENTITY_READY` then `LIBRARY_READY` (15 / 5 min ceilings). The poll
can fail: until the pod is replaced it greps the OLD build string and never
prints READY. `*_TIMEOUT` = FAIL: `kubectl describe pod` + PMS log, then §5.
(`kubectl exec` errors while the pod is being replaced are expected; they are
swallowed and retried.)

**G1 — the new image is what runs.**

```bash
kubectl get pod plex-plex-media-server-0 -n media -o jsonpath='{.status.containerStatuses[0].imageID} {.status.containerStatuses[0].restartCount} {.status.startTime}{"\n"}'
```

PASS = imageID ends `sha256:78be67b5a53da4ca21c9c78614486b9e54a39715f2c4eb558b451c7ff49e02ff`,
restartCount `0`, startTime after `$PUSH_TS` (epoch compare). FAIL shape: the
old `sha256:6d778d41...` digest (HR not reconciled) or restarts > 0 (e.g. a
liveness kill during a long migration — startupProbe should cover 30 min).

**G2 — HelmRelease reconciled.**
`kubectl get helmrelease plex -n media -o jsonpath='{.status.conditions[?(@.type=="Ready")].status} {.status.history[0].chartVersion}'`
PASS = `True 1.9.0` and `helm history plex -n media --max 1` shows a NEW
revision `deployed`. FAIL = `False` / `pending-upgrade` / revision unchanged.

**G3 — CONTENTS ASSERTION: the running server reports the target build.**

```bash
kubectl exec -n media plex-plex-media-server-0 -c plex-plex-media-server-pms -- curl -s http://127.0.0.1:32400/identity | grep -c 'version="1.43.6.11212-fa660d0cd"'
```

PASS = `1`. FAIL prints `0` (on 11079 today the target string greps `0`;
`/identity` also contains the XML `version="1.0"`, so always grep the full
build string).

**G4 — CONTENTS ASSERTION: library item counts survive the DB migration.**

```bash
. /tmp/plex-11212-win/fns.sh
test -s "$W/counts.base" || { echo "GUARD: counts.base missing"; false; }
/tmp/plex-11212-win/counts.sh > "$W/counts.new"; cat "$W/counts.new"
cmp -s "$W/counts.base" "$W/counts.new" && echo COUNTS_MATCH || echo COUNTS_DIFF
```

PASS = `COUNTS_MATCH`, three lines, no `MISSING`. FAIL shapes: `MISSING`
(API/token broken), a lower count (migration lost items), 2 lines (a section
vanished). An empty library reads `section1=0`, never a match. A HIGHER count
with an intake run in between: re-check against the intake-watcher log before
calling it a FAIL.

**G5 — DB migrated cleanly.**

```bash
. /tmp/plex-11212-win/fns.sh
test -n "$SM_BASE" || { echo "GUARD: SM_BASE unset"; false; }
out=$(pms sh -c "cd \"$DBDIR\" && \"/usr/lib/plexmediaserver/Plex SQLite\" 'file:com.plexapp.plugins.library.db?mode=ro' 'pragma quick_check; select count(*) from schema_migrations;'" 2>&1)
qc=$(printf '%s\n' "$out" | sed -n 1p); n=$(printf '%s\n' "$out" | sed -n 2p); nl=$(printf '%s\n' "$out" | wc -l | tr -d ' ')
echo "QC=$qc SM_NEW=$n LINES=$nl"
if [ "$qc" = ok ] && [ "$nl" = 2 ] && case "$n" in ''|*[!0-9]*) false;; esac && [ "$n" -ge "$SM_BASE" ]; then save SM_NEW "$n"; echo MIG_OK; else echo MIG_BAD; fi
```

PASS = `MIG_OK`, which requires ALL of: the WHOLE output is exactly two lines,
line 1 is exactly `ok` (quick_check), line 2 is a number >= `$SM_BASE`. Record
whether SM_NEW > SM_BASE in the window log (answers "does a Plex line change
migrate" for future plans). If SM_NEW == SM_BASE, §5's DB restore is
unnecessary (plain revert). `SM_NEW` is saved ONLY on `MIG_OK`, so after a
`MIG_BAD` §5.2 finds it unset and takes the 5.3 restore path (a DB that fails
quick_check is restored even if no migration row was added).

Why the old form was wrong (round-2 review 2026-12-12): it piped the output
through `tail -1`, keeping only the count and discarding the quick_check
verdict. Reproduced 2026-12-12 with `sqlite3` on a scratch DB with 448
`schema_migrations` rows and four overwritten index pages: the same two
statements print `Error in 2nd command line argument: database disk image is
malformed`, `*** in database main ***`, `Tree 3 page 165 cell 64: Extends off
end of page`, ... and finally `448`; `tail -1` = `448` = old `MIG_OK` on a
corrupt DB. Fail-proof of THIS block (decision lines run verbatim in zsh with
`pms` stubbed to replay a captured output, `SM_BASE=448`): live 11079 output
(`ok`,`448`, captured 2026-12-12) -> `MIG_OK`; the corrupt-DB output above ->
`MIG_BAD`; the real in-pod error for an unopenable DB (`Error: unable to open
database ... unable to open database file`, captured live 2026-12-12) ->
`MIG_BAD`; `ok`,`447` (count went backwards) -> `MIG_BAD`; `ok` alone (count
missing) -> `MIG_BAD`; empty output -> `MIG_BAD`. `2>&1` is deliberate: an
exec/sqlite error lands in line 1 and fails the `ok` test instead of
vanishing.

**G6 — LAN and proxied paths serve the new build.**

```bash
. /tmp/plex-11212-win/fns.sh
curl -s "https://plex.$D/identity" | grep -c 'version="1.43.6.11212-fa660d0cd"'
curl -s -o /dev/null -w 'lb %{http_code}\n' http://192.168.55.30:32400/identity
```

PASS = `1` and `lb 200`. FAIL = `0` (envoy on a stale endpoint / 503) or a
non-200 on the LB.

**G7 — proxied auth behaviour unchanged.**

```bash
. /tmp/plex-11212-win/fns.sh
curl -s -o /dev/null -w 'proxied-auth %{http_code}\n'   -H "X-Plex-Token: $T" "https://plex.$D/library/sections"
curl -s -o /dev/null -w 'proxied-noauth %{http_code}\n' "https://plex.$D/library/sections"
```

PASS = `proxied-auth 200` AND `proxied-noauth 401`, identical to §2.6. A
401/403 on the authenticated call = proxied clients lost access; a 200 on the
unauthenticated call = auth bypass on the proxy path: FAIL and roll back
immediately.

**G8 — CONTENTS ASSERTION: the hardware transcoder still enumerates OUR GPU under the pinned id.**
This is the gate for the PM-6211 / PM-6267 discovery rewrite (§1.1).

```bash
. /tmp/plex-11212-win/fns.sh
test -n "$HW_VALUE" || { echo 'GUARD: HW_VALUE unset'; false; }
pms sh -c 'test -c /dev/dri/renderD128 && echo DRI_OK || echo DRI_MISSING'
kubectl get pod plex-plex-media-server-0 -n media -o jsonpath='{.spec.containers[0].resources.limits.gpu\.intel\.com/i915}{" "}{.spec.nodeName}{"\n"}'
S=$(curl -s -H "X-Plex-Token: $T" http://192.168.55.30:32400/:/prefs | grep -o '<Setting id="HardwareDevicePath"[^>]*>')
print -r -- "$S" | grep -o 'value="[^"]*"' | grep -cF "value=\"$HW_VALUE\""
print -r -- "$S" | grep -o 'enumValues="[^"]*"' | grep -c '8086%3a7d55%3a1043%3a88c8@0000%3a00%3a02.0'
curl -s -H "X-Plex-Token: $T" http://192.168.55.30:32400/:/prefs | grep -o '<Setting id="HardwareAcceleratedCodecs"[^>]*>' | grep -c 'value="1"'
```

PASS = `DRI_OK`, `1 <node>`, then `1`, `1`, `1`. Measured on 11079
2026-12-03: `enumValues=":Auto|8086%3a7d55%3a1043%3a88c8@0000%3a00%3a02.0:Intel Meteor Lake-P [Intel Arc Graphics]"`,
value = the same id. FAIL shapes: enumValues reduced to `:Auto` or carrying a
different id string (discovery no longer matches our pin; HW transcode falls
back to CPU while every other gate is green) = **FAIL, roll back** — re-pinning
the device is a separate, operator-decided change, not improvised here;
`DRI_MISSING` / pod `Pending` on `Insufficient gpu.intel.com/i915`. The enum
grep is a fixed string; the negative control is the same grep against a
nonexistent id (`8086%3a0000`), which prints `0`. The value line is matched
as `value="<id>"` with the bare id from §2.6 (`HW_VALUE` holds no quotes after
`state.env` is sourced). Dry-tested 2026-12-12 in zsh through `save` + source:
prints `1` for the pinned id and `0` when the Setting's id differs
(`...@0000%3a00%3a02.0` changed to `...@0000%3a00%3a03.0`); against the live
11079 prefs the same line printed `1`. An empty `HW_VALUE` (state lost) prints
`GUARD: HW_VALUE unset` and fails instead of matching every `value=""`.

Optional, attended only (non-blocking): start one playback that forces a
video transcode from any client and confirm the dashboard shows "(hw)" for
both decode and encode; note the result in the window log. Never name the
title played.

**G9 — stable after 10 min (Prometheus; port-forward with `$!`, kill by PID).**

```bash
kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus 19090:9090 >/dev/null 2>&1 & PF=$!; sleep 3
for q in 'kube_statefulset_status_replicas_ready{namespace="media",statefulset="plex-plex-media-server"}' \
         'kube_pod_container_status_restarts_total{namespace="media",container="plex-plex-media-server-pms"}'; do
  curl -s -G http://localhost:19090/api/v1/query --data-urlencode "query=$q" | python3 -c 'import sys,json;r=json.load(sys.stdin)["data"]["result"];print(len(r),[x["value"][1] for x in r])'
done
kill $PF 2>/dev/null
```

CONTROL: metric kube_statefulset_status_replicas_ready — `{namespace="media",statefulset="plex-plex-media-server"}` reads `1 ['1']` at `$PUSH_TS`+10min (same query for a nonexistent statefulset returns `0 []`, so an unscraped metric fails rather than passes).
CONTROL: metric kube_pod_container_status_restarts_total — `{namespace="media",container="plex-plex-media-server-pms"}` reads `1 ['0']` on the new pod at `$PUSH_TS`+10min; `0 []` (no series) is a FAIL, not a pass. A non-zero value during the AAC re-analysis (§1.1) points at OOM: check `lastState.terminated.reason`.

**G10 (next morning, non-blocking):** the 01:35 `media-plex-fs-classifier`
run logs `Plex items=` equal to `section1` from §2.6 and `unmatched=0`
(`kubectl logs -n media job/<newest media-plex-fs-classifier job> --tail=5`).

## 5. Rollback

Trigger: any of G1-G9 FAIL; G7 or G8 regression = immediate.

5.1 Revert the image:

```bash
. /tmp/plex-11212-win/fns.sh
test -n "$COMMIT_SHA" || { echo "NO COMMIT_SHA: find it with git log --format='%h %s' -5 -- kubernetes/apps/media/plex/app/helmrelease.yaml"; false; }
git revert --no-edit "$COMMIT_SHA"
git log -1 --format=%s          # confirm it is YOUR revert
git show --stat HEAD            # only helmrelease.yaml
git push
```

Wait with the §4 poll but for the OLD build `version="1.43.5.11079-b3b13e506"`
(print `OLD_IDENTITY_READY` / `OLD_IDENTITY_TIMEOUT`). With a migrated DB the
old binary may instead fail to start (11212's own notes: "Exit with a clear
error instead of crashing when the library database cannot be opened" is new
in 11212, so 11079 may crash-loop) — that is the 5.3 case.

5.2 Decide: if G5 recorded SM_NEW == SM_BASE (it saves SM_NEW only on
`MIG_OK`; unset = G5 failed or never ran = restore) and the old build serves,
skip to 5.4. Otherwise continue with 5.3. An empty `$CP` = STOP (the §3.2 gate never
ran) — surface to the operator.

5.3 Restore the §3.2 pre-change copy. In-pod edit of app data on a PVC with no
GitOps path (CLAUDE.md exception: backup exists from §3.2, nothing is deleted,
byte-compared after). Runs AFTER 5.1 so the binary that restarts is the old
one.

**Clock (changed since the predecessor plan):** the pod NOW has a liveness
probe (`/identity`, 30 s period, failureThreshold 5). Once PMS is stopped,
kubelet restarts the container after ~150 s, and s6 would start PMS on
whatever DB is in place. So stop, swap, verify and start in ONE exec that
completes in seconds (~90 MB local copy), never as separate steps with a pause
between them:

```bash
. /tmp/plex-11212-win/fns.sh
test -n "$CP" -a -n "$CPB" -a -n "$TS" -a -n "$SM_BASE" || { echo "GUARD: restore state missing"; false; }
pms sh -c "s6-svc -d /var/run/s6/services/plex; sleep 10; \
  [ \"\$(pgrep -c -x 'Plex Media Serv')\" = 0 ] || { echo PMS_STILL_RUNNING; exit 1; }; \
  cd \"$DBDIR\" && mkdir -p rollback-aside-$TS && \
  mv com.plexapp.plugins.library.db com.plexapp.plugins.library.db-wal com.plexapp.plugins.library.db-shm \
     com.plexapp.plugins.library.blobs.db com.plexapp.plugins.library.blobs.db-wal com.plexapp.plugins.library.blobs.db-shm rollback-aside-$TS/ 2>/dev/null; \
  cp -p \"$CP\" com.plexapp.plugins.library.db && cp -p \"$CPB\" com.plexapp.plugins.library.blobs.db && \
  chown plex:plex com.plexapp.plugins.library.db com.plexapp.plugins.library.blobs.db && \
  cmp -s \"$CP\" com.plexapp.plugins.library.db && cmp -s \"$CPB\" com.plexapp.plugins.library.blobs.db && echo RESTORE_IDENTICAL && \
  \"/usr/lib/plexmediaserver/Plex SQLite\" com.plexapp.plugins.library.db 'pragma integrity_check; select count(*) from schema_migrations;' && \
  s6-svc -u /var/run/s6/services/plex"
```

PASS = `RESTORE_IDENTICAL`, `ok`, `$SM_BASE` (PMS is started only after the
byte-compare passed). `PMS_STILL_RUNNING` = nothing was swapped; re-run.
(`pgrep -x` on the 15-char comm, never `pgrep -f`: the `sh -c` line contains
the name and self-matches.) If the container was restarted by liveness BEFORE
the swap (exec aborted), PMS reopened the migrated DB: re-run the block.
Nothing is deleted: the migrated DB stays in `rollback-aside-$TS/` for the
operator. Watch history between the §3.2 copy and the rollback is lost (the
accepted cost).

Fallback if the §3.2 copy is unusable: newest butler copy
(`com.plexapp.plugins.library.db-<date>`, same block with that name), then the
Longhorn backup of volume `plex-config` (`docs/sops/longhorn.md` restore path;
restore-to-new-volume and repoint is attended: surface to the operator, do not
improvise). Never touch `plex-media-smb`.

5.4 **Rollback proof** (every line must pass):

```bash
. /tmp/plex-11212-win/fns.sh
for i in $(seq 1 40); do pms curl -s -m 5 http://127.0.0.1:32400/identity 2>/dev/null | grep -q 'version="1.43.5.11079-b3b13e506"' && { echo OLD_IDENTITY_READY; break; }; sleep 15; done; [ "$i" -lt 40 ] || echo OLD_IDENTITY_TIMEOUT
for j in $(seq 1 20); do c=$(curl -s -o /dev/null -w '%{http_code}' -m 5 -H "X-Plex-Token: $T" http://192.168.55.30:32400/library/sections); [ "$c" = 200 ] && { echo LIBRARY_READY; break; }; sleep 15; done; [ "$j" -lt 20 ] || echo LIBRARY_TIMEOUT
pms sh -c "cd \"$DBDIR\" && \"/usr/lib/plexmediaserver/Plex SQLite\" 'file:com.plexapp.plugins.library.db?mode=ro' 'select count(*) from schema_migrations;'"   # == $SM_BASE
/tmp/plex-11212-win/counts.sh > "$W/counts.rb"; cmp -s "$W/counts.base" "$W/counts.rb" && echo COUNTS_RESTORED || echo COUNTS_NOT_RESTORED
```

PASS = `OLD_IDENTITY_READY`, `LIBRARY_READY`, migration count == `$SM_BASE`
(a count above it means the migrated DB is still live: the swap did not
happen), `COUNTS_RESTORED`; G1 shows `sha256:6d778d41...` with 0 restarts; G7
reads `200`/`401`; G8 reads `1 1 1`. Record the failure on F-4b7ecd9c and set
this plan `status: blocked` with the failing gate.

## 6. Interference notes

- **Catastrophic-tier storage.** `plex-media-smb` is on `cifs-plex-media`
  (subdir `/`, the whole `//NAS/media` export, shared with Jellyfin). This
  plan only remounts it via a pod restart. Never widen it into a PVC/PV
  delete or recreate; if anything storage-shaped goes wrong, STOP and surface
  (storage-safety.md).
- **GPU.** One `gpu.intel.com/i915` claim, no nodeSelector; the STS deletes
  the old pod first, so our slot is free before the new pod schedules. Do not
  run alongside the intel device-plugin bump (`intel-fleet-0.37.2` and its
  successor draft `intel-fleet-0.37.3`), the `helm-drift-detection` P2 plugin
  roll, or another GPU consumer's recreate (frigate, jellyfin, immich, and
  makemkv: `makemkv-26.12.1` is in `conflicts_with`, same nuc14-01 i915 pool
  and same media namespace). Measured 2026-12-12: pod
  `plex-plex-media-server-0` started 2026-12-12T07:35Z on k8s-nuc14-01,
  restartCount 0; i915 allocatable reads `5 5 5` across the nodes. Step 0 auto-updates of jellyfin /
  immich / makemkv in the same window: run this plan only after Step 0 has
  finished and its health gate is green.
- **Library-tools jobs hit the Plex API**: `media-intake-watcher` (*/30,
  triggers rescans), `media-metadata-coverage` (hourly :00),
  `media-per-item-refresh` (every 6h at :00), `media-library-audit` 01:45,
  `media-plex-fs-classifier` 01:35. A run landing in the outage fails once and
  retries next schedule; §2.7 times the push. Do not suspend them.
- **Longhorn `auto-delete-pod-when-volume-detached-unexpectedly` is `true`**
  (since 2026-12-12 13:32Z, `d38494923`). This plan scales nothing and never
  detaches `plex-config` on purpose: the forward roll is the STS's own
  delete-then-create, and §5.3 stops PMS via s6 INSIDE the running container
  (volume stays attached), so the setting does not fire on any step here.
  Checked live 2026-12-12: pod started 07:35Z, after the volume's
  `remountRequestedAt` (2026-12-11T15:40Z), so it was not among the pods the
  setting deleted. If an instance-manager fault does detach the volume
  mid-window, Longhorn now deletes the pod and the STS recreates it: during
  §5.3 that aborts the exec, which is the existing "re-run the block" case.
- **Post-start background work**: AAC re-analysis (§1.1) and loudness analysis
  may raise CPU on the node for a while after start; transient, but a
  same-node CPU-sensitive gate in another plan could misread it.
- **Plex butler** writes DB copies at ~02:04 every 3 days (next 2026-12-06).
  Avoid pushing between 02:00 and 02:15; the §3.2 copy is independent of it.
- **Prometheus** is read by G9: `kube-prometheus-stack-94.5.0` (the open
  plan, now targeting 94.6.0) is in `conflicts_with` (it is exclusive anyway).
  Both G9 queries returned `1 ['1']` / `1 ['0']` on 2026-12-12.
- **Reciprocity owed** (not edited here, planner writes only this file):
  `intel-fleet-0.37.2`, `media-naming-p3`, `helm-drift-detection`,
  `flux-oci-chart-sources`, `frigate-reolink-go2rtc-flv` and
  `talos-linux-1.14.6` should list `plex-1.43.6.11212` back.
  (`kube-prometheus-stack-94.5.0`, `intel-fleet-0.37.3` and `makemkv-26.12.1`
  already name this plan, checked 2026-12-12.)
- **Execution class:** `risk: medium` + `rollback_class: backup-restore` keeps
  this out of SD-10; it needs an operator GO.
- **Repo correction owed (still open since 2026-10-28):** `check-all-versions.py`
  has no release-notes source for `plexinc/pms-docker`, so every Plex build is
  held by G3 as "unavailable". The authoritative source is
  `https://plex.tv/api/downloads/5.json` (`computer.Linux.version`,
  `items_added`, `items_fixed`). Until that lands, every Plex build costs a
  planner run.
- **Housekeeping (not this plan):** the Databases dir still holds
  `pre-11079-20261103T092434Z.*` (~87 MB) and `pre-location-fix-20260928_*`
  copies; 6.3G free, so harmless; leave them for the operator.
