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
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - intel-fleet-0.37.3                # (c) G8 GPU/i915 gate unattributable mid GPU-plugin mount migration
  - media-naming-p3                   # (a)+(c) both write Plex library DB on plex-config; G4 counts move
  - flux-oci-chart-sources            # (b) swaps flux-source layer; plex bump + git-revert ride cluster-apps
  - talos-linux-1.14.6                # (b) rolls all nodes incl GPU node, etcd, Longhorn under plex-config
  - longhorn-1.13.0                   # (b) swaps storage layer under pvc/plex-config holding the migrated DB
  - longhorn-priority-class-critical  # (b) detaches/reattaches all Longhorn volumes incl plex-config
  - etcd-timeouts-5000-500            # (b) restarts etcd; plex roll, G2 HR reconcile and rollback ride on it
  - envoy-gateway-1.10.1              # (b) swaps gateway data plane; G6/G7 proxied gates unattributable
  - flux-reconciler-impersonation     # (b) swaps flux reconcile identity under media/plex HR; G2 + rollback
  - talos-power-tuning-ab             # (c) plex post-start analysis loads nuc14-01, voids A/B power measure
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
restore_proof: "§3.2b: before the push, in a per-run scratch dir the exec user (root) creates and owns (/tmp/plex-11212-rbproof-<TS>, mode 0700, mkdir without -p so an existing dir is a SCRATCH_COLLISION, never reused), plain cp (no -p) of the §3.2 copy: cmp proves the §5.3 byte-compare reports identical (SAME_OK) and detects a 1-byte difference (cmp exit exactly 1 = DIFF_DETECTED), the copy opens with Plex SQLite (integrity_check ok, schema_migrations = SM_BASE), then the block deletes its own files by exact name and rmdirs the dir (SCRATCH_CLEAN). The whole output, stderr included, must equal exactly SAME_OK/DIFF_DETECTED/ok/SM_BASE/SCRATCH_CLEAN (RB_PROOF_PASS); anything else = RB_PROOF_FAIL = STOP, do not push. §2.8 first removes this plan's own earlier leftovers by exact path."
finding_refs: [F-4b7ecd9c]            # "plex: image plexinc/pms-docker 1.43.5.11079-b3b13e506 ->
                                      # 1.43.6.11212-fa660d0cd" - queried 2026-12-03 with SWEEP_PG_DSN up
                                      # (`finding list --grep plex` and `--grep pms-docker`). F-ba0fe5d7
                                      # (plex chart source UNRESOLVED) is a different job, not answered here.
status: vetted   # 2026-12-16 re-plan + review (operator: "rerun all the plans that need to")
review: ready-for-go@2026-12-16   # re-plan after the 12-16 nightly abort (§3.2b /tmp protected_regular); plan-reviewer r1: ready-for-go, 0 blocking; premises 9/9 PASS live
               # collided with the kernel's fs.protected_regular=2 in the pod's sticky /tmp; root cause and fix in
               # §3.2b). Needs a fresh plan-reviewer pass. History: reviewed ready-for-go 2026-12-12 (round 3);
               # operator 2026-12-14 "backup + clear rollback => nightly, no GO needed" (AUTO-BACKUP-GATED / SD-11);
               # nightly:2026-12-16 ran §2 + §3.2 green (ok/448/4589=4589/ok) and stopped at §3.2b. Nothing pushed.
window: "nightly:2026-12-18"   # 2026-12-16 re-slot: ALONE on the night (its §2.7 push slot); SD-11 AUTO-BACKUP-GATED, no GO; takes the night freed by superseded phonon-tts-0.8.2
               # slot (:32-:50 past the hour, ~04:32) leaves no room for a second plan in 03:30-05:00.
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
generated: "2026-12-03"     # re-planned in place 2026-12-16 (§3.2b rewrite, new §2.8, §3-§5 command audit)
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
The `rm` above deliberately spares `$W/rbproof.last` (the in-pod scratch path
of the previous §3.2b run): §2.8 needs it to remove that run's leftovers by
exact path.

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

2.8 Remove THIS PLAN's own earlier restore-proof leftovers, by exact path only
(added 2026-12-16 after the nightly abort; see §3.2b for the root cause):

```bash
. /tmp/plex-11212-win/fns.sh
LAST=$(cat "$W/rbproof.last" 2>/dev/null)
case "$LAST" in ''|/tmp/plex-11212-rbproof-[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]T[0-9][0-9][0-9][0-9][0-9][0-9]Z) echo "LAST=${LAST:-none}" ;; *) echo "GUARD: unexpected rbproof.last"; LAST=INVALID ;; esac
[ "$LAST" != INVALID ] && pms env L="$LAST" sh -c '
  rm -f /tmp/rb-proof.db /tmp/rb-proof.db-wal /tmp/rb-proof.db-shm /tmp/rb-proof.db-journal /tmp/rb-a.db /tmp/rb-b.db
  if [ -n "$L" ] && [ -d "$L" ]; then rm -f "$L/a.db" "$L/a.db-wal" "$L/a.db-shm" "$L/a.db-journal" "$L/b.db"; rmdir "$L"; fi
  n=$(ls -d /tmp/rb-proof.db /tmp/rb-proof.db-wal /tmp/rb-proof.db-shm /tmp/rb-proof.db-journal /tmp/rb-a.db /tmp/rb-b.db $L 2>/dev/null | wc -l | tr -d " ")
  [ "$n" = 0 ] && echo LEFTOVERS_CLEAN || echo "LEFTOVERS_REMAIN $n"'
```

PASS = `LAST=...` then `LEFTOVERS_CLEAN`. `GUARD: unexpected rbproof.last`
(the file holds anything but this plan's own `/tmp/plex-11212-rbproof-<TS>`
shape) or `LEFTOVERS_REMAIN n` = STOP and report; never widen the removal to a
glob or `rm -r`. The six `/tmp/rb-*` names are the OLD (pre-2026-12-16) §3.2b
scratch names; the new §3.2b never uses them. Nothing else in the pod's `/tmp`
is touched (it also holds PMS's own `pms-<uuid>/`, transcoder `.jpg` files and
`plexinstaller.log`, measured 2026-12-16). Root can delete the plex-owned
leftovers in sticky `/tmp`: the exec has CAP_FOWNER (CapEff `0xa80425fb`,
read live 2026-12-16), and the 2026-12-16 run's `rm -f /tmp/rb-a.db
/tmp/rb-b.db` of plex-owned files did succeed (both absent afterwards).
State measured live 2026-12-16 (read-only `ls -la` of the six exact paths):
`/tmp/rb-proof.db-shm` (plex:plex, 32768 B) and `/tmp/rb-proof.db-wal`
(plex:plex, 0 B), both 03:36 local = the nightly's §3.2b; the other four
absent. A pod restart clears `/tmp` (container overlay), so on the next run
both may already be gone: that also reads `LEFTOVERS_CLEAN`.
Dry-run (zsh, `pms` stubbed to run locally, `/tmp/` remapped to a scratch
root): no leftovers -> `LAST=none`,`LEFTOVERS_CLEAN`; the two leftovers above
recreated -> removed, `LEFTOVERS_CLEAN`; a scratch dir left by an aborted
§3.2b (named in `rbproof.last`) -> removed, `LEFTOVERS_CLEAN`;
`rbproof.last` containing `/` -> `GUARD: unexpected rbproof.last`, no `rm` run.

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
Audited 2026-12-16 for the §3.2b defect class:
- The Databases dir is `plex:plex 2775`: setgid, NOT sticky. The
  protected_regular rule therefore does not apply, and root's `.backup`
  output plus the explicit `chown plex:plex` behave as intended.
- The block PASSED in nightly:2026-12-16 (`ok`/`448`/`4589`=`4589`/`ok`).
  Its copies `pre-11212-20261216T023604Z.*` (40708096 + 47192064 B,
  plex:plex) are still in the dir.
- A re-run takes a NEW timestamped pair. It does not reuse the 2026-12-16
  pair, because that pair predates any library changes made since.
- The old pair is housekeeping for the operator (§6). It is not deleted here.

3.2b **Rollback proof, BEFORE the push** (non-destructive):

**Root cause of the 2026-12-16 abort (diagnosed live, read-only, 2026-12-16).**
The old block printed `sh: 1: cannot create /tmp/rb-b.db: Permission denied`.
- `kubectl exec` runs as **root** (`id`: `uid=0(root)`; no pod or container
  `securityContext`), `sh` is dash (`/usr/bin/dash`).
- The pod's `/tmp` is `root:root 1777` (sticky, world-writable) and the
  node kernel has `fs.protected_regular = 2` (`/proc/sys/fs/protected_regular`
  read in the pod).
- `cp -p` preserved the source owner, so `/tmp/rb-b.db` was **plex:plex**.
  `printf x >> /tmp/rb-b.db` is an `O_CREAT` open of an existing file in a
  sticky world-writable dir, owned by neither the opener (root) nor the dir
  owner (root). `protected_regular` refuses that with EACCES **even for root**:
  the exec has CAP_DAC_OVERRIDE and CAP_FOWNER (CapEff `0xa80425fb`), and the
  check does not honour capabilities. So the defect was `cp -p` into sticky
  `/tmp`, not a stale file. `/tmp/rb-b.db` did not exist before the run,
  because this plan had never reached §3.2b before. It is absent now because
  the old block's trailing `rm -f` ran after the failure.
- The two leftovers, `/tmp/rb-proof.db-wal` (0 B) and `/tmp/rb-proof.db-shm`
  (32 KiB), are both **plex:plex** at 03:36 local. They come from the line
  before: Plex SQLite opened the plex-owned `/tmp/rb-proof.db` read-write,
  the copy is WAL-mode, and as root SQLite chowns new -wal/-shm files to the
  DB file's owner. The old `rm -f /tmp/rb-proof.db` named only the main file.
  Left in place, they would have broken the next run too: the same
  protected_regular rule blocks root's `O_CREAT` open of a plex-owned
  `rb-proof.db-shm`.

**Fix.** A per-run scratch dir named after the §3.2 timestamp, created by root
with `mkdir` (no `-p`, umask 077, so mode 0700, root-owned, NOT sticky and
NOT world-writable, so protected_regular does not apply). Plain `cp`, no
`-p`, so every scratch file is root-owned. The block cleans up after itself by
exact names (including the SQLite -wal/-shm/-journal companions), then
`rmdir`s. Every output line, stderr included, is compared with the exact
expected text. §2.8 removes earlier leftovers.

```bash
. /tmp/plex-11212-win/fns.sh
test -n "$CP" -a -n "$CPB" -a -n "$SM_BASE" -a -n "$TS" || { echo "GUARD: state missing"; false; }
RB="/tmp/plex-11212-rbproof-$TS"; print -r -- "$RB" > "$W/rbproof.last"
pms sh -c "cd \"$DBDIR\" && sha256sum \"$CP\" \"$CPB\" && df -Pk . | tail -1" | tee "$W/copy.sha"
pms sh -c 'test -d /var/run/s6/services/plex && test -x /usr/bin/s6-svc && command -v sha256sum >/dev/null && command -v pgrep >/dev/null && command -v cmp >/dev/null && echo TOOLING_OK || echo TOOLING_MISSING'
out=$(pms env RB="$RB" SRC="$DBDIR/$CP" sh -c '
  case "$RB" in /tmp/plex-11212-rbproof-*) ;; *) echo BAD_RB; exit 1;; esac
  umask 077
  if mkdir "$RB"; then
    cp "$SRC" "$RB/a.db" && cmp -s "$SRC" "$RB/a.db" && echo SAME_OK
    cp "$SRC" "$RB/b.db" && printf x >> "$RB/b.db" && { cmp -s "$SRC" "$RB/b.db"; [ $? -eq 1 ] && echo DIFF_DETECTED; }
    "/usr/lib/plexmediaserver/Plex SQLite" "$RB/a.db" "pragma integrity_check; select count(*) from schema_migrations;"
    rm -f "$RB/a.db" "$RB/a.db-wal" "$RB/a.db-shm" "$RB/a.db-journal" "$RB/b.db"
    rmdir "$RB" && echo SCRATCH_CLEAN
  else echo SCRATCH_COLLISION; fi' 2>&1)
print -r -- "$out"
[ "$out" = "$(printf 'SAME_OK\nDIFF_DETECTED\nok\n%s\nSCRATCH_CLEAN' "$SM_BASE")" ] && echo RB_PROOF_PASS || echo RB_PROOF_FAIL
```

PASS = two sha256 lines + free space >= 200000 KiB, `TOOLING_OK`, then the five
lines `SAME_OK`, `DIFF_DETECTED`, `ok`, `$SM_BASE`, `SCRATCH_CLEAN`, then
`RB_PROOF_PASS`. `RB_PROOF_FAIL` = STOP, do not push, delete nothing in the
Databases dir. A `SCRATCH_COLLISION` means a dir with this run's name already
exists, so it is a re-run of §3.2b with the same `TS`: run §2.8, which removes
it via `rbproof.last`, then re-run this block. Do not re-run §3.2 for that.

Why each gate can fail:
- `SAME_OK` needs `cp` to succeed AND `cmp` to exit 0.
- `DIFF_DETECTED` needs `cp` AND the append to succeed AND `cmp` to exit
  **exactly 1**. Exit 2 (missing or unreadable file) prints nothing, so the
  old `cmp || echo` false-pass shape is gone. Measured live, read-only, on
  the 2026-12-16 copies: `cmp -s CP CP` = 0, `cmp -s CP CPB` = 1,
  `cmp -s CP <nonexistent>` = 2.
- Any stderr, such as tonight's `cannot create ... Permission denied`, lands
  in `$out` and breaks the exact match.

Dry-run (zsh, `pms` stubbed to run locally with `sh`, `/tmp/` remapped to a
scratch root, `sqlite3` standing in for Plex SQLite, a WAL-mode DB with 448
`schema_migrations` rows copied with `.backup`):

| Case | Output |
|---|---|
| Clean run | `SAME_OK`,`DIFF_DETECTED`,`ok`,`448`,`SCRATCH_CLEAN`,`RB_PROOF_PASS`, scratch dir gone |
| Append replayed as failing (tonight's shape, error line in output) | `RB_PROOF_FAIL`, scratch still cleaned |
| `SM_BASE=447` | `RB_PROOF_FAIL` |
| Scratch dir pre-created | `SCRATCH_COLLISION`,`RB_PROOF_FAIL`, then §2.8 -> `LEFTOVERS_CLEAN`, then re-run -> `RB_PROOF_PASS` |
| `b.db` never created (cmp exit 2) | no `DIFF_DETECTED`, `RB_PROOF_FAIL` |

Live read-only measurements of the building blocks (2026-12-16, on the
nightly's copy `pre-11212-20261216T023604Z.*`):
- `TOOLING_OK` (with `cmp`).
- The two sha256 lines, and `/config` at 6424452 KiB available.
- `file:<CP>?mode=ro&immutable=1` -> `ok`,`448`. An immutable open creates no
  -wal/-shm.
- `/tmp` free space on the container overlay: 369 GB. The pod has no
  ephemeral-storage limit, and the proof needs about 2 x 41 MB.
- No `/tmp/plex-11212-rbproof-*` exists today.

The write steps (`mkdir`, `cp`, append, `rm`) were not run in the pod: the
re-plan was strictly read-only. That residual risk is bounded. The block
runs BEFORE the push, so any in-pod surprise reads `RB_PROOF_FAIL`, which
is a pre-push STOP with Plex untouched, the same failure mode as
2026-12-16. It never produces a false PASS.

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

**Live audit, 2026-12-16 re-plan.** Every read-only command in §4 was run once
against the CURRENT 11079 pod. The writes and the `/tmp` scratch files are
§3.2b's only, and §4 has none. The in-pod tools §4 uses (`curl`, `grep`,
`sed`, `tr`, `head`, `sort`, `wc`) are all present in `/usr/bin`. Outputs:

| Gate | Live output on 11079 |
|---|---|
| Poll | `/identity` greps the old build `1` and the target `0`, so the poll cannot pass before the roll. Library `200`. |
| G1 | `...@sha256:6d778d41... 0 2026-12-12T07:35:18Z` |
| G2 | `True 1.9.0`; helm history rev 19 `deployed` |
| G4 | `section1=503`, `section2=21`, `section3=20` |
| G5 | `ok`,`448`, exactly 2 lines; macOS `wc -l` pads with spaces, and the block's `tr -d ' '` handles that |
| G6 | `1` against the old build string, `lb 200` |
| G7 | `proxied-auth 200`, `proxied-noauth 401` |
| G8 | `DRI_OK`, `1 k8s-nuc14-01`, `1`, `1`, negative control `8086%3a0000` -> `0`, `1` |
| G9 | `1 ['1']`, `1 ['0']`; negative control for a nonexistent StatefulSet `0 []` |
| §2.5 | `<MediaContainer size="0"` |
| §2.4 | `8.1h FRESH via backup-cr` (backup 2026-12-15T23:07Z) |

Every object named in §3-§5 exists: `statefulset`, `service`, `httproute`,
`pvc/plex-config`, `pvc/plex-media-smb`, `cronjob/media-plex-fs-classifier`,
`helmrelease/plex` in `media`, and `secret/media-manager-tokens`. §2.2 was
re-run: the target digest is still `sha256:78be67b5...` and the plex.tv
public and plexpass channels both still read `1.43.6.11212-fa660d0cd`, so the
target has not drifted.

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

Audit 2026-12-16 (the §3.2b defect class):
- Every write here happens in the Databases dir (`plex:plex 2775`, not
  sticky), never in `/tmp`, so protected_regular cannot refuse it. The swap
  targets are fresh names after the `mv`. `cp -p` is INTENDED here: the
  restored live DB must stay plex-owned. The explicit `chown` makes that
  hold either way.
- The read-write `integrity_check` that runs as root creates
  `com.plexapp.plugins.library.db-wal/-shm`. SQLite chowns them to the DB
  owner (plex), so PMS can open them. The 2026-12-16 leftovers prove this
  live: root-created `/tmp/rb-proof.db-wal/-shm` came out plex:plex.
- Tools, checked read-only in the 11079 pod: `pgrep` is procps-ng 4.0.4, and
  `pgrep -c -x 'Plex Media Serv'` printed `1`. `/usr/bin/s6-svc` and
  `/var/run/s6/services/plex` exist. `/command/s6-svc` does not, and this
  block never uses it. `mv`, `cp`, `chown`, `cmp` and `mkdir` are all under
  `/usr/bin`.
- `mkdir -p rollback-aside-$TS` creates a root-owned dir. The setgid parent
  gives it group plex. That is harmless, and it is left for the operator.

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
- **Execution class:** AUTO-BACKUP-GATED. `risk: medium` and `rollback_class:
  backup-restore` keep this plan out of SD-10. It runs unattended in a nightly
  under SD-11 and the operator's 2026-12-14 rule ("backup + clear rollback =>
  nightly, no GO"), gated by §3.2 (backup) and §3.2b (restore proof). The
  2026-12-16 re-plan changes neither fact, and no autonomy override is added.
  The abort was a defect in the proof gate's own scratch handling. It was not
  a data-loss risk: it stopped pre-push, as designed.
- **Repo correction owed (still open since 2026-10-28):** `check-all-versions.py`
  has no release-notes source for `plexinc/pms-docker`, so every Plex build is
  held by G3 as "unavailable". The authoritative source is
  `https://plex.tv/api/downloads/5.json` (`computer.Linux.version`,
  `items_added`, `items_fixed`). Until that lands, every Plex build costs a
  planner run.
- **Housekeeping (not this plan):** the Databases dir still holds these
  copies, which the operator should clear later:
  - `pre-11079-20261103T092434Z.*` (~87 MB);
  - `pre-location-fix-20260928_*`;
  - since 2026-12-16, `pre-11212-20261216T023604Z.*` (~88 MB, from the
    aborted nightly).

  Each run of this plan adds another ~88 MB pair. With 6.4G free that is
  harmless, so leave them.
- **In-pod `/tmp` (2026-12-16 lesson):** the exec is root, `/tmp` is sticky
  1777, and the node kernel has `fs.protected_regular=2`. Root therefore
  cannot `O_CREAT`-open (`>`, `>>`, a SQLite -wal/-shm) a file there that
  another uid owns. Any future plan for a root-exec image that writes scratch
  files must use its own 0700 dir, as §3.2b does now. It must never use
  `cp -p` into a shared `/tmp`.
