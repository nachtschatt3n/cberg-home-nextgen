---
plan_id: media-naming-p3
component: media-library
pr: null
finding_refs: [F-9d7499de]
kind: data
current: "episode naming 89.4% (739/827), 88 episodes off the SOP pattern; episode_nfo_pct 96.4 (797/827); season_layout_pct 100.0, series_compliance_pct 100.0 (media-library-audit-29950605, 2026-12-12T00:45Z). Episode naming has NO SOP threshold row. F-9d7499de"
target: "OPERATOR-OPTIONAL cosmetic goal, no SOP floor: rename 83 scene-release-named episodes in 4 shows (+ their 83 .nfo sidecars) to the SOP form `Show - SxxEyy`, one show per batch. Expected after all 4 batches: 822/827 = 99.4%. 5 multi-episode files and the 52-episode season-split show are EXCLUDED (see section 1)"
update_type: n/a
risk: high                            # a rename is the only step in this family that can LOSE a file
est_duration_min: 60                  # ONE show-batch (the unit the window agent schedules), sized
                                      # 2026-12-12 against the live surface: pre-checks + baseline 10,
                                      # table gen/validate/approve 10, dry-run Job 5, execute Job 3,
                                      # rescan + re-identification settle 10, verification 10, rollback
                                      # reserve 12. Largest batch is 39 groups / 78 moves (sidecars
                                      # included); renames on one CIFS mount take seconds, the time is
                                      # in the gates. 4 batches = 4 slots. Fits sat-attended (70).
needs_reboot: false
touches:
  namespaces: [media]
  resources:
    - "PVC media/plex-media-smb (class cifs-plex-media, CATASTROPHIC tier, subdir /): in-place file RENAMES under /data/data/TV Shows/<one show>/Season NN/ only, via the media-organize Job"
    - "the same files as seen by Jellyfin through PVC media/jellyfin-media (cifs-jellyfin-media, same share)"
    - "Plex section 2 (TV) + Jellyfin TV library: one folder-scoped rescan per show (media-rescan Job with RESCAN_PATHS)"
    - "ephemeral, created and deleted in-window: ConfigMap media/mnp3-plan-<batch>[-exec|-rb], Jobs media/mnp3-{audit,org,rescan}-*"
  shared: [media, monitoring]         # monitoring: section 4(e) reads Prometheus restart counters
depends_on: []   # NFO backfill EXECUTED 71e6ac58 (stage plan retired).
conflicts_with:
  # 2026-12-14 narrowed to window-level conflicts only (ed9255bf1); ordering-only overlaps moved to touches.shared
  - plex-1.43.6.11212                 # (a)+(c) both write the Plex library DB on plex-config; Plex G4 counts gate moves
  - talos-linux-1.14.6                # (b) rolls every node; remounts media shares mid-rename, breaks 4(b)/4(e)
  - longhorn-priority-class-critical  # (b) detaches all Longhorn vols incl. plex/jellyfin config; 4(b)/4(e) unjudgeable
  - longhorn-1.13.0                   # (b) one-way storage-engine upgrade under media-server config vols; 4(b)/4(e)
  - flux-oci-chart-sources            # (b) rolls cilium + longhorn-manager + flux sources under in-window Jobs
  - etcd-timeouts-5000-500            # (b) restarts etcd on all CP nodes; Jobs/exec checks and 4(e) need stable API
exclusive: false
capability_change: false
rollback_class: backup-restore    # NOT git-revert: a rename mutates the file. The rollback input is the
                                  # off-repo approved JSON (the Job log is path-anonymised), replayed in
                                  # reverse through the same Job; a folder rename recorded in section 0 was
                                  # reverted and did NOT restore Jellyfin's identification. Restore-shaped.
autonomy_override: human-gated  # A rename pass over the household media library: approved table +
                                # per-show go/no-go + an operator decision that it is wanted at all
                                # (section 1). Never unattended, whatever the derivation says.
premises:
  - id: organize-reads-stdin-plan
    why: Steps 2-3 render the media-organize Job and replace its command with a stdin redirect; if the entrypoint changed, the patch is wrong.
    run: kubectl get cronjob -n media media-organize -o jsonpath='{.spec.jobTemplate.spec.template.spec.containers[0].command}'
    expect_exact: '["python","/app/organize.py"]'
  - id: organize-has-transactional-groups
    why: The plan feeds organize.py `groups` (video + sidecar, all-or-rollback), not independent `moves`.
    run: kubectl get configmap library-tools-scripts -n media -o jsonpath='{.data.organize\.py}' | grep -c 'def apply_group'
    expect_exact: "1"
  - id: plex-is-statefulset
    why: The in-pod existence check and the file listing exec into this pod.
    run: kubectl get sts -n media plex-plex-media-server -o name
    expect_exact: statefulset.apps/plex-plex-media-server
  - id: plex-mounts-organize-pvc
    why: The in-pod existence check is only valid if Plex sees the SAME PVC at the SAME path (/data) as the organize Job.
    run: kubectl get sts plex-plex-media-server -n media -o jsonpath='{.spec.template.spec.volumes[?(@.name=="plex-media")].persistentVolumeClaim.claimName}'
    expect_exact: plex-media-smb
  - id: media-class-still-retain
    why: storage-safety.md, cifs-plex-media is CATASTROPHIC tier (subdir /). This plan performs NO PVC action, but if the class ever reads Delete, STOP before touching anything in this namespace.
    run: kubectl get sc cifs-plex-media -o jsonpath='{.reclaimPolicy}'
    expect_exact: "Retain"
status: blocked   # 2026-12-14 final scheduler: BLOCKED: §1 operator decision still PENDING. On GO: make the §3 Step 3 and §5 step 2 STOP checks actually halt, then re-review. On DECLINE: retire as superseded and settle F-9d7499de via policy-cli
window: null   # 2026-12-14: blocked, no window
                                      # show-batch per attended weekend slot (sat-attended or sun-attended).
# auto_execute RETIRED 2026-08-26 (P2.1b) — execution class is now DERIVED
# from capability_change/rollback_class per runbooks/autonomy-policy.yaml.
sops_refs:
  - docs/sops/media-library-standards.md
  - docs/sops/storage-safety.md
generated: "2026-08-15"
---

# Media stage 4/4: rename the scene-release-named episode files (attended, operator-optional)

## 0) History: what earlier passes established (kept because it shapes the method)

- **2026-08-16/20: the measurement was corrected twice.** A lax audit regex under-counted
  the surface; the strict one then also failed the SOP's own title-less fallback form. Since
  a04c35ac the audit accepts `Show - SxxEyy` (no title) as compliant. Figures from before that
  (404 files, 49.9%, 191 files) are history, not the current surface.
- **A FOLDER rename is media-server identity surgery, not a filename fix.** One was tried on
  2026-08-20: Jellyfin lost the series identification, and reverting the folder name did NOT
  restore it (Jellyfin had cached the failed identification). A `replaceAllMetadata` refresh
  fired as recovery blocked `/health` until the liveness probe killed the pod. **This plan
  renames FILES only, never folders**, and never fires a full refresh.
- **The FILE side is the correct direction.** The 170-file show was fixed on 2026-08-20 by
  renaming files to match the existing folder (344 renames = 173 video + 171 sidecar). Because
  `SxxEyy` and the folder were unchanged, both servers re-matched cleanly and Jellyfin even
  recovered the lost identification. `episode_nfo_pct` held, which proved the sidecars moved
  with their videos. **Sidecars must be counted, not episodes.**
- **Trap: re-identifying a series in Jellyfin by NAME PREFIX picked the wrong series** and
  stamped one show's provider id onto another, silently. Select by PATH, and take the provider
  id from the target folder's own `tvshow.nfo`.

## 1) Summary & why held

**Re-measured 2026-12-12 (F-9d7499de):** 739 of 827 episodes match the SOP form, so
`episode_naming_pct` is **89.4%** with **88 off-pattern** (audit job media-library-audit-29950605,
2026-12-12T00:45Z; `episode_nfo_pct` 96.4 = 797/827).

**There is NO SOP floor for episode naming.** The `docs/sops/media-library-standards.md`
"Audit thresholds" table has, for TV episode level, only Layout >= 99% (`season_layout_pct`,
100.0) and NFO >= 80% (`episode_nfo_pct`, 96.4). Both pass. The audit code excludes
`episode_naming_pct` from `TRACKED_PCT_KEYS` on purpose, as "structural stats, not compliance
targets" (`kubernetes/apps/media/library-tools/app/scripts-configmap.yaml`, audit.py). The live
finding says the same: "No SOP threshold; optional rename batch per show on operator go".
Earlier drafts of this plan claimed a ">= 99% SOP floor". **That claim was false.** This is a
cosmetic, operator-optional goal.

### OPERATOR DECISION REQUIRED (not recorded as of 2026-12-12)

This is a `risk: high` rename pass over the household media library, and no SOP threshold is
failing. It may only be vetted once the operator has recorded one of these answers here, with
a date:

- **GO**: "A rename pass is wanted even though no SOP threshold fails." Write
  `Operator decision YYYY-MM-DD: GO (batches: all | <list>)` on the line below. The plan then
  goes to review.
- **DECLINE**: the right disposition is **retire, not needed**. Mark this plan
  `status: superseded` with a one-line reason, and accept or close F-9d7499de through
  `runbooks/policy-cli.py`. Do not schedule a window.

`Operator decision: PENDING`

Until that line reads GO, the window agent must treat this plan as not runnable (§2 step 0).

### The live surface, re-derived 2026-12-12 (read-only file walk, counts only)

A read-only `find` was run in the Plex pod (same PVC and same `/data` path as the organize Job)
and scored with the audit's own rule (`EPISODE_NAME_RE`, prefix equals the show folder). The
result is 827 videos, 739 OK and 88 off-pattern, an exact match with the audit. The 88 break
down as follows:

| bucket | shows | videos | sidecars that must move with them | disposition |
|---|---|---|---|---|
| scene-release dotted names (`x.x.SxxEyy.x.x-GRP`), single episode | 4 (10, 10, 24, 39 videos; 1, 1, 3, 4 season folders) | **83** | **83 `.nfo`** (0 `-thumb.jpg`, 0 subtitles; every one of the 83 has exactly one sidecar) | **IN SCOPE**, one show per batch |
| multi-episode files (`- SxxEyy-Eyy -`) | 3 (1, 1, 3) | 5 | 5 `.nfo` | **EXCLUDED**: see below |

- **Batches (counts only; the titles stay in the off-repo `$W/batches.txt`):** b1 = 10
  groups/20 moves, b2 = 10/20, b3 = 24/48, b4 = 39/78. Expected `episodes_named_ok` after each
  batch, in order: 749, 759, 783, 822 (822/827 = 99.4%).
- **The 5 multi-episode files are excluded.** Plex and Jellyfin both treat `S01E01-E02` as one
  file holding two episodes. The SOP and `EPISODE_NAME_RE` only know the single-episode form, so
  renaming these files to "comply" would destroy the second episode's identity. That is an SOP
  and audit gap, not a library fault (reported as a repo correction). `mnp3.py gen` skips them.
- **The 52-episode show is excluded, explicitly.** All 52 of its filenames already pass
  (`S01E01..S01E52`). It is NOT among the 88. Its problem is that TMDb lists 26 episodes in
  season 1, so E27..E52 match nothing, and only 26 of the 52 have an `.nfo`. Fixing it needs a
  **season split** (`S01E27..52 -> S02E01..26`), and that CHANGES `SxxEyy`. That breaks this
  plan's core invariant (step 3: SxxEyy unchanged, so NFO `<season>/<episode>` stay correct and
  the servers re-match on the same identity). The validator refuses it (`SxxEyy_changed`). If
  the operator wants it, it needs its own plan with NFO rewrite and per-episode
  re-identification.
- Target form is the SOP's title-less fallback `Show - SxxEyy.ext` (titles are optional per
  the SOP; each episode's `.nfo` already carries `<title>` for both servers). That adds 83 to
  `episodes_title_missing`, which has no threshold. Title enrichment is out of scope.

**This is the only stage in the family that can lose data.** A rename mutates the file that IS
the media. The dangerous failure is not a crashed job. It is a rename that collides or swaps two
episodes, and `episode_naming_pct` goes up either way. So the gates are: an executable table
validator, an in-pod existence check, transactional groups, exact count equality and a hand
check of episode order.

## 2) Pre-checks

Run them in this order, once per batch. All commands are read-only until §3. `W` is an
off-repo, durable, private working directory. It holds the titles and the rollback input, so
NEVER put it inside the repo, and do not use /tmp, which is wiped on reboot.

```bash
cd /Users/mu/code/cberg-home-nextgen
W="$HOME/.local/state/media-naming-p3"; mkdir -p -m 700 "$W"
B=b1          # batch id b1..b4 (anonymised; the show path is line N of $W/batches.txt)

# 0) DECISION GATE: section 1 must read "Operator decision YYYY-MM-DD: GO". If it reads PENDING: STOP.
grep -E '^`?Operator decision [0-9]{4}-[0-9]{2}-[0-9]{2}: GO' runbooks/maintenance/plans/media-naming-p3.md \
  || echo "STOP: no operator GO recorded; do not continue"
# 2026-12-12: no match (PENDING), exit 1. On a scratch copy with the GO line filled in: matched, exit 0.

# a) STORAGE SAFETY (docs/sops/storage-safety.md). cifs-plex-media / cifs-jellyfin-media are the
#    CATASTROPHIC tier (subdir /). This plan RENAMES files in place. NO PVC operation of any kind,
#    never `kubectl delete pvc`, never copy-then-delete (atomic_mv is rename-only and refuses EXDEV).
.venv/bin/python3 runbooks/plan-premises.py media-naming-p3 --require-premises   # all PASS, else STOP
```

**b) Baselines: the audit, the two server counts, and the restart counters.**

```bash
AJ=mnp3-audit-$B-pre-$(date +%s)
kubectl create job -n media "$AJ" --from=cronjob/media-library-audit
kubectl wait --for=condition=complete -n media "job/$AJ" --timeout=300s
kubectl logs -n media "job/$AJ" -c audit | python3 -c 'import json,sys; t=[json.loads(l) for l in sys.stdin if l.startswith("{") and "\"audit-section\"" in l and "\"section\": \"tv\"" in l]; json.dump(t[-1],open(sys.argv[1],"w")); print("BASELINE", {k:t[-1][k] for k in ("episodes_total","episodes_with_nfo","episodes_named_ok","episode_naming_pct","episode_nfo_pct")})' "$W/audit-base-$B.json"
# 2026-12-12 reading (before b1): episodes_total 827, episodes_with_nfo 797, episodes_named_ok 739,
# episode_naming_pct 89.4, episode_nfo_pct 96.4. Each later batch's baseline = previous batch's post value.
```

The two server counts are read through port-forwards by the helper below. It reads both tokens
from Secret `media/media-manager-tokens` in-process and never prints them. It also confirms that
Plex section 2 is the TV section (`type=show`), and it scopes Jellyfin to the one library whose
location is `/media/data/TV Shows`. Unscoped, Jellyfin's count also includes the Tube Archivist
library (2523 vs 826 measured 2026-12-12).

```bash
cat > "$W/mcount.py" <<'PY'
# media-naming-p3 helper. usage: python3 mcount.py <plex_port> <jellyfin_port> counts|sessions|compare <baseline_file>
# Read-only GETs. Tokens are read from Secret media/media-manager-tokens in-process and never printed.
import base64, json, os, subprocess, sys, urllib.request
d = json.loads(subprocess.check_output(["kubectl", "get", "secret", "-n", "media", "media-manager-tokens", "-o", "json"]))["data"]
tok = lambda k: base64.b64decode(d[k]).decode().strip()
P = f"http://127.0.0.1:{sys.argv[1]}"; J = f"http://127.0.0.1:{sys.argv[2]}"
PH = {"X-Plex-Token": tok("PLEX_TOKEN"), "Accept": "application/json"}
JH = {"Authorization": 'MediaBrowser Token="%s"' % tok("JELLYFIN_API_KEY"), "Accept": "application/json"}
SEC = os.environ.get("PLEX_TV_SECTION", "2")
def get(url, h):
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
        return json.load(r)
def counts():
    secs = {x["key"]: x for x in get(f"{P}/library/sections", PH)["MediaContainer"]["Directory"]}
    if secs.get(SEC, {}).get("type") != "show":
        sys.exit(f"FAIL: Plex section {SEC} is not a TV (type=show) section")
    plex = get(f"{P}/library/sections/{SEC}/all?type=4&X-Plex-Container-Start=0&X-Plex-Container-Size=0", PH)["MediaContainer"]["totalSize"]
    tv = [v for v in get(f"{J}/Library/VirtualFolders", JH) if v.get("Locations") == ["/media/data/TV Shows"]]
    if len(tv) != 1:
        sys.exit(f"FAIL: expected exactly 1 Jellyfin library at /media/data/TV Shows, found {len(tv)}")
    jf = get(f"{J}/Items?IncludeItemTypes=Episode&Recursive=true&Limit=0&ParentId={tv[0]['ItemId']}", JH)["TotalRecordCount"]
    return f"COUNTS plex_s{SEC}_episodes={plex} jellyfin_tv_episodes={jf}"
mode = sys.argv[3]
if mode == "counts":
    print(counts())
elif mode == "compare":
    now, base = counts(), open(sys.argv[4]).read().strip()
    print(f"BASE {base}\nNOW  {now}")
    sys.exit(0 if now == base else 1)
elif mode == "sessions":
    plex = int(get(f"{P}/status/sessions", PH)["MediaContainer"]["size"])
    jf = sum(1 for s in get(f"{J}/Sessions?activeWithinSeconds=60", JH) if s.get("NowPlayingItem"))
    print(f"SESSIONS plex_playing={plex} jellyfin_playing={jf}")
    sys.exit(0 if plex == 0 and jf == 0 else 3)
PY
PP=$((20000+RANDOM%5000)); JP=$((25000+RANDOM%4999))
kubectl port-forward -n media svc/plex-plex-media-server $PP:32400 >/dev/null 2>&1 & PFP=$!
kubectl port-forward -n media svc/jellyfin $JP:8096 >/dev/null 2>&1 & PFJ=$!
sleep 4
python3 "$W/mcount.py" $PP $JP counts > "$W/counts-base-$B.txt" || { echo "STOP: baseline counts failed"; }
cat "$W/counts-base-$B.txt"
# 2026-12-12 reading: COUNTS plex_s2_episodes=830 jellyfin_tv_episodes=826
# (Plex 830 > 827 files: multi-episode files count once per episode. The gate compares pre vs post, not vs disk.)
# KNOWN-BAD, shown 2026-12-12: PLEX_TV_SECTION=1 -> "FAIL: Plex section 1 is not a TV (type=show) section", exit 1;
# `compare` against a baseline edited to plex_s2_episodes=829 -> exit 1.
```

Restart-counter baseline (Prometheus, kube-state-metrics):

```bash
PR=$((20000+RANDOM%9999)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $PR:9090 >/dev/null 2>&1 & PFM=$!; sleep 3
curl -s --get "http://127.0.0.1:$PR/api/v1/query" --data-urlencode 'query=kube_pod_container_status_restarts_total{namespace="media",container=~"jellyfin|plex-plex-media-server-pms"}' \
  | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print("RESTARTS", len(r), sorted((x["metric"]["container"], x["value"][1]) for x in r))' | tee "$W/restarts-base-$B.txt"
kill $PFM
# 2026-12-12 reading: RESTARTS 2 [('jellyfin', '0'), ('plex-plex-media-server-pms', '0')]
# A series count other than 2 is a FAIL (the same query for a nonexistent container returned 0 series: an
# unscraped metric must not read as "no restarts").
```

**c) The rename table: generate, validate it as a table, validate it against the disk, then get
operator approval.** The table tool runs on the Mac and never prints a title:

```bash
cat > "$W/mnp3.py" <<'PY'
# media-naming-p3 table tool. Off-repo; never prints a title. Subcommands:
#   gen <files.bin> <show_dir> <out.json>   build a dry_run plan of groups (video + every sidecar sharing its stem)
#   validate <plan.json> <files.bin>        table checks; prints VALIDATE-TABLE ... failures=N, exit 1 if N>0
#   disklist <plan.json>                    NUL-delimited src,dst pairs for the in-pod existence check
#   invert <plan.json> <out.json> [fwd.log] rollback plan: groups+moves reversed, src<->dst; skips groups the forward run auto-rolled back
import json, re, sys
from pathlib import PurePosixPath as P
VID = {".mkv", ".mp4", ".avi", ".m4v"}
SOP = re.compile(r"^(?P<show>.+) - S(?P<s>[0-9]{2})E(?P<e>[0-9]{2})(?: - (?P<title>.+))?$")
EP = re.compile(r"[Ss]([0-9]{2})[Ee]([0-9]{2})")
MULTI = re.compile(r"[Ss][0-9]{2}[Ee][0-9]{2}-[Ee]?[0-9]{2}")
TV = P("/data/data/TV Shows")
def listing(f): return {x.decode() for x in open(f, "rb").read().split(b"\0") if x}
def ok_name(p, show): m = SOP.match(p.stem); return bool(m and m.group("show") == show)
def cmd_gen(files, show_dir, out):
    fs, show = listing(files), P(show_dir).name
    groups, skipped = [], {"multi_episode": 0, "no_SxxEyy": 0}
    for f in sorted(fs):
        p = P(f)
        if p.suffix.lower() not in VID or not f.startswith(show_dir + "/") or ok_name(p, show): continue
        if MULTI.search(p.stem): skipped["multi_episode"] += 1; continue
        e = EP.search(p.stem)
        if not e: skipped["no_SxxEyy"] += 1; continue
        new = f"{show} - S{e.group(1)}E{e.group(2)}"
        sib = sorted(x for x in fs if P(x).parent == p.parent and P(x).name.startswith(p.stem) and x != f
                     and P(x).name[len(p.stem):][:1] in (".", "-"))
        moves = [{"src": f, "dst": str(p.parent / (new + p.suffix))}]
        moves += [{"src": x, "dst": str(p.parent / (new + P(x).name[len(p.stem):]))} for x in sib]
        groups.append({"id": f"g{len(groups)+1:03d}", "moves": moves})
    json.dump({"dry_run": True, "groups": groups}, open(out, "w"), ensure_ascii=False, indent=1)
    print(f"GEN groups={len(groups)} moves={sum(len(g['moves']) for g in groups)} skipped={skipped}")
def cmd_validate(plan, files):
    p, fs = json.load(open(plan)), listing(files)
    fails, why = 0, {}
    def bad(k): nonlocal fails; fails += 1; why[k] = why.get(k, 0) + 1
    if "moves" in p and p["moves"]: bad("independent_moves_present")
    if p.get("dry_run") is not True: bad("dry_run_not_true")
    srcs, dsts = [], []
    for g in p.get("groups", []):
        v = g["moves"][0]; s, d = P(v["src"]), P(v["dst"])
        try: show = s.relative_to(TV).parts[0]
        except ValueError: bad("outside_tv"); continue
        if s.suffix.lower() not in VID: bad("first_move_not_video")
        if not ok_name(d, show) or d.suffix != s.suffix: bad("target_not_sop")
        m, e = SOP.match(d.stem), EP.search(s.stem)
        if not (m and e and (m.group("s"), m.group("e")) == (e.group(1), e.group(2))): bad("SxxEyy_changed")
        sn = re.match(r"Season ([0-9]+)$", s.parent.name)
        if not (sn and m and int(sn.group(1)) == int(m.group("s"))): bad("season_folder_mismatch")
        for x in g["moves"]:
            xs, xd = P(x["src"]), P(x["dst"])
            if xs.parent != s.parent or xd.parent != s.parent: bad("not_in_place_rename")
            if not xs.name.startswith(s.stem) or xd.name != d.stem + xs.name[len(s.stem):]: bad("sidecar_not_paired")
            if x["src"] not in fs: bad("src_not_in_listing")
            if x["dst"] in fs: bad("dst_already_in_listing")
            srcs.append(x["src"]); dsts.append(x["dst"])
        for y in fs:
            if P(y).parent == s.parent and P(y).name.startswith(s.stem) and y not in [x["src"] for x in g["moves"]] \
               and P(y).name[len(s.stem):][:1] in (".", "-"): bad("sidecar_left_behind")
    if len(set(srcs)) != len(srcs): bad("duplicate_src")
    if len(set(dsts)) != len(dsts): bad("duplicate_dst_collision")
    if set(srcs) & set(dsts): bad("chained_rename")
    print(f"VALIDATE-TABLE groups={len(p.get('groups', []))} moves={len(srcs)} failures={fails} {json.dumps(why, sort_keys=True)}")
    sys.exit(1 if fails or not srcs else 0)
def cmd_disklist(plan):
    out = sys.stdout.buffer
    for g in json.load(open(plan))["groups"]:
        for x in g["moves"]: out.write(x["src"].encode() + b"\0" + x["dst"].encode() + b"\0")
def cmd_invert(plan, out, fwdlog=None):
    p, skip, stranded = json.load(open(plan)), set(), set()
    for l in (open(fwdlog) if fwdlog else []):
        if l.startswith("{"):
            e = json.loads(l)
            if e.get("event") == "organize-group-rolled-back": skip.add(e.get("group"))
            if e.get("event") == "organize-rollback-failed": stranded.add(e.get("group"))
    if stranded: print(f"INVERT STOP stranded_groups={sorted(stranded)}"); sys.exit(2)
    p["groups"] = [{"id": "rb-" + g["id"], "moves": [{"src": m["dst"], "dst": m["src"]} for m in reversed(g["moves"])]}
                   for g in reversed(p["groups"]) if g["id"] not in skip]
    p["dry_run"] = True
    json.dump(p, open(out, "w"), ensure_ascii=False, indent=1)
    print(f"INVERT groups={len(p['groups'])} skipped_already_rolled_back={sorted(skip)} dry_run=true")
{"gen": cmd_gen, "validate": cmd_validate, "disklist": cmd_disklist, "invert": cmd_invert}[sys.argv[1]](*sys.argv[2:])
PY

# c0) ONCE: derive the batch list (paths go to $W only; the printed output is counts only)
kubectl exec -n media sts/plex-plex-media-server -- find "/data/data/TV Shows" -mindepth 1 -type f -print0 > "$W/tvfiles.bin"
python3 - "$W/tvfiles.bin" "$W/batches.txt" <<'PY'
import sys, re, collections
from pathlib import PurePosixPath as P
SOP = re.compile(r"^(?P<show>.+) - S[0-9]{2}E[0-9]{2}(?: - (?P<title>.+))?$"); MULTI = re.compile(r"[Ss][0-9]{2}[Ee][0-9]{2}-[Ee]?[0-9]{2}")
c = collections.Counter()
for f in (x.decode() for x in open(sys.argv[1], "rb").read().split(b"\0") if x):
    p = P(f); show = p.relative_to("/data/data/TV Shows").parts[0]
    if show.startswith("_") or p.suffix.lower() not in {".mkv", ".mp4", ".avi", ".m4v"}: continue
    m = SOP.match(p.stem)
    if (m and m.group("show") == show) or MULTI.search(p.stem): continue
    c["/data/data/TV Shows/" + show] += 1
rows = sorted(c.items(), key=lambda kv: (kv[1], kv[0]))
open(sys.argv[2], "w").write("".join(f"{k}\t{v}\n" for k, v in rows))
print("BATCHES", [v for _, v in rows])
PY
# 2026-12-12 reading: BATCHES [10, 10, 24, 39]

# c1) per batch: list the show read-only, generate, validate as a table
SHOW_DIR="$(sed -n "${B#b}p" "$W/batches.txt" | cut -f1)"
kubectl exec -n media sts/plex-plex-media-server -- find "$SHOW_DIR" -type f -print0 > "$W/files-$B.bin"
python3 "$W/mnp3.py" gen "$W/files-$B.bin" "$SHOW_DIR" "$W/rename-$B.json"
python3 "$W/mnp3.py" validate "$W/rename-$B.json" "$W/files-$B.bin" || { echo "STOP: table invalid"; }
# PASS = "VALIDATE-TABLE groups=N moves=2N failures=0 {}" and exit 0. 2026-12-12 readings (all four batches):
#   b1 groups=10 moves=20 failures=0 | b2 10/20/0 | b3 24/48/0 | b4 39/78/0; gen skipped multi_episode=0, no_SxxEyy=0.
# KNOWN-BAD, shown once 2026-12-12 on the real b1 table with deliberately broken rows (a collision,
# a missing source, a target that already exists, an SxxEyy change):
#   VALIDATE-TABLE groups=10 moves=20 failures=13 {"SxxEyy_changed": 2, "chained_rename": 1,
#   "dst_already_in_listing": 1, "duplicate_dst_collision": 1, "first_move_not_video": 1,
#   "sidecar_not_paired": 5, "src_not_in_listing": 1, "target_not_sop": 1}   exit 1

# c2) validate against the LIVE disk, read-only, from the Plex pod (same PVC, same /data path as the
#     organize Job; the Plex image has bash but no python). src must exist, dst must not.
DISK='m=0; x=0; n=0; while IFS= read -r -d "" s && IFS= read -r -d "" d; do n=$((n+1)); [ -f "$s" ] || m=$((m+1)); [ -e "$d" ] && x=$((x+1)); done; echo "VALIDATE-DISK pairs=$n missing_src=$m existing_dst=$x"; [ "$n" -gt 0 ] && [ "$m" -eq 0 ] && [ "$x" -eq 0 ]'
python3 "$W/mnp3.py" disklist "$W/rename-$B.json" | kubectl exec -i -n media sts/plex-plex-media-server -- bash -c "$DISK" \
  || { echo "STOP: disk state does not match the table"; }
# 2026-12-12: real b1 table -> "VALIDATE-DISK pairs=20 missing_src=0 existing_dst=0", exit 0.
# KNOWN-BAD, same broken table -> "VALIDATE-DISK pairs=20 missing_src=1 existing_dst=1", exit 1.

# c3) OPERATOR APPROVES THE TABLE: open "$W/rename-$B.json" locally and read every group (old -> new).
#     Never paste it anywhere: public repo, commit messages and reports carry counts only.
```

The tool's dry-run counter cannot be the safety gate. In `dry_run` mode `organize.py`
`apply_plan()` only runs `assert_safe_target` and logs each move. It never tests whether src
exists or dst is absent. Measured 2026-12-12: a dry run of a table with a missing source and an
existing target printed `organize-done ok=2 fail=0`. The collision and missing-source guard is
c1 + c2 above, and both are shown failing on a bad row.

**d) Nobody is watching (read-only; uses the port-forwards from b):**

```bash
python3 "$W/mcount.py" $PP $JP sessions || { echo "STOP: a stream is playing"; }
# PASS = "SESSIONS plex_playing=0 jellyfin_playing=0", exit 0.
# KNOWN-BAD, LIVE 2026-12-12 18:0x CET: a Jellyfin stream was playing ->
#   "SESSIONS plex_playing=0 jellyfin_playing=1", exit 3.
# The Plex side has not been seen failing yet. In the FIRST window, before trusting it, start one Plex
# stream, re-run, and confirm plex_playing>=1 with exit 3. Record that line in the execution record.
kubectl exec -n media sts/plex-plex-media-server -- df -h /data | tail -1   # renames need no space; sanity only
```

## 3) Steps

One show per batch. Operator go/no-go per show, against the approved table. Keep the
port-forwards from §2(b) open. Code blocks are unindented on purpose: paste them as-is into
one bash/zsh session (the heredoc terminators must stay at column 0).

**Step 1. Marker.**

```bash
runbooks/update-marker.sh add media-library media 2 "episode filename normalisation: one show per batch, approved rename table"
```

**Step 2. Dry run of the approved table through the media-organize Job.** `kubectl create job
--from=cronjob/media-organize -- <cmd>` is refused client-side with `error: cannot specify
--from and command` (kubectl v1.36.0, verified 2026-12-12), and the CronJob header comment that
documents it is wrong. So render the Job, patch it, and apply it. The table goes into a scratch
**ConfigMap**, not a Secret: pre-commit matches decoded cluster Secrets, and this is not secret
data.

```bash
G='import json,sys; n=int(sys.argv[1]); dr=sys.argv[2]=="true"; d=[json.loads(l) for l in sys.stdin if l.startswith("{") and "\"organize-done\"" in l]; ok=len(d)==1 and d[0]["ok"]==n and d[0]["fail"]==0 and d[0]["dry_run"]==dr; print("ORGANIZE-GATE", d[-1] if d else "NO organize-done LINE", "expect ok=%d fail=0 dry_run=%s" % (n, dr), "PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)'
PATCH='import json,sys; p,cm=sys.argv[1],sys.argv[2]; j=json.load(open(p)); s=j["spec"]["template"]["spec"]; c=s["containers"][0]; c["command"]=["/bin/sh","-ec","python /app/organize.py < /plan/plan.json"]; c["volumeMounts"].append({"name":"plan","mountPath":"/plan","readOnly":True}); s["volumes"].append({"name":"plan","configMap":{"name":cm}}); json.dump(j,open(p,"w"))'
run_org() {  # $1 = plan json, $2 = configmap name, $3 = job name; log lands in $W/$3.log
  kubectl create configmap -n media "$2" --from-file=plan.json="$1"
  kubectl create job -n media "$3" --from=cronjob/media-organize --dry-run=client -o json > "$W/$3.json"
  python3 -c "$PATCH" "$W/$3.json" "$2"
  kubectl create -f "$W/$3.json"
  for i in $(seq 60); do st=$(kubectl get job -n media "$3" -o jsonpath='{.status.succeeded}/{.status.failed}'); [ "$st" != "/" ] && break; sleep 5; done
  kubectl logs -n media "job/$3" > "$W/$3.log"; echo "job $3 succeeded/failed=$st"
}
NG=$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["groups"]))' "$W/rename-$B.json")
DJ=mnp3-org-$B-dry-$(date +%s); run_org "$W/rename-$B.json" mnp3-plan-$B "$DJ"
python3 -c "$G" "$NG" true < "$W/$DJ.log"
kubectl delete configmap -n media mnp3-plan-$B
```

PASS = `ORGANIZE-GATE {... 'event': 'organize-done', 'fail': 0, 'ok': N ...} ... PASS` with N =
groups. This proves the invocation, the mount and `assert_safe_target` on every path, nothing
more. The safety gates are the table and disk checks in §2(c).
*Dry-tested 2026-12-12:* the render, the patch and a server-side `--dry-run=server` of the
patched Job and the ConfigMap were all accepted. The command became `["/bin/sh","-ec","python
/app/organize.py < /plan/plan.json"]` with mounts `/app /data /plan` and claim `plex-media-smb`.
The deployed organize.py, run on the Mac against each real table (dry run, no file access),
printed for b1:
`{"dry_run": true, "event": "organize-done", "fail": 0, "ok": 10, "severity": "info"}` (b2 10,
b3 24, b4 39). **The in-cluster run of this exact Job has NOT been done**, because it needs a
ConfigMap + Job create, and the reviewing session was read-only. The first window's Step 2 IS
that test. If its gate fails, stop: nothing has moved.
*Gate known-bad, shown 2026-12-12:* each of these exited 1 with FAIL: the same log checked with
`dry_run=false` expected; a group-failure log (`{'fail': 1, 'ok': 0}`); and a log with no
organize-done line (a `REFUSED:` exit).

**Step 3. Execute that show.** Re-check the disk immediately before (state can change between
§2 and now), then run the same Job with `dry_run: false`:

```bash
python3 "$W/mnp3.py" disklist "$W/rename-$B.json" | kubectl exec -i -n media sts/plex-plex-media-server -- bash -c "$DISK" || echo "STOP: disk changed since 2(c)"
python3 -c 'import json,sys; p=json.load(open(sys.argv[1])); p["dry_run"]=False; json.dump(p,open(sys.argv[2],"w"),ensure_ascii=False)' "$W/rename-$B.json" "$W/exec-$B.json"
FJ=mnp3-org-$B-exec-$(date +%s); run_org "$W/exec-$B.json" mnp3-plan-$B-exec "$FJ"
cp "$W/$FJ.log" "$W/fwd-$B.log"                     # rollback input #2: which groups auto-rolled back
python3 -c "$G" "$NG" false < "$W/fwd-$B.log"       # FAIL => section 5 for this show
kubectl delete configmap -n media mnp3-plan-$B-exec
```

Each episode is a **group** (video first, then its `.nfo`). Groups are ordered and
transactional: if the `.nfo` move fails, the video move is undone (`organize-group-rolled-back`).
Shown 2026-12-12 on a scratch tree: a group whose sidecar was missing ended with the video back
under its old name and `organize-done fail=1 ok=0`, exit 1. A video can therefore never be
renamed with its `.nfo` left behind. NFO XML is NOT rewritten, because `SxxEyy` is unchanged by
construction (the validator refuses `SxxEyy_changed`), so `<season>/<episode>` stay correct.

**Step 4. Folder-scoped rescan, with RESCAN_PATHS injected.** A plain `kubectl create job
--from=cronjob/media-rescan` is a **silent no-op**. `rescan.py` `main()` reads `RESCAN_PATHS`
and, when it is unset, calls `rescan_paths([])`, logs `rescan-skipped reason=no-paths` and exits
0. The CronJob sets no `RESCAN_PATHS`, and `--from` cannot add env (open finding F-5bb1f63f). So
render and inject it:

```bash
RG='import json,sys; ev=[json.loads(l) for l in sys.stdin if l.startswith("{")]; plex=sum(1 for e in ev if e.get("event")=="plex-rescan-folder" and e.get("section")=="2" and e.get("status")==200); jf=sum(1 for e in ev if e.get("event")=="jellyfin-rescan-folder" and e.get("status") in (200,204)); bad=sorted({e["event"] for e in ev if e.get("event") in ("rescan-skipped","plex-rescan-skipped","jellyfin-rescan-skipped","rescan-error","plex-sections-error")}); print(f"RESCAN-GATE plex_folder_200={plex} jellyfin_folder_2xx={jf} bad_events={bad}"); sys.exit(0 if plex==1 and jf==1 and not bad else 1)'
RPATCH='import json,sys; p,d=sys.argv[1],sys.argv[2]; j=json.load(open(p)); j["spec"]["template"]["spec"]["containers"][0]["env"].append({"name":"RESCAN_PATHS","value":json.dumps([d],ensure_ascii=False)}); json.dump(j,open(p,"w"),ensure_ascii=False)'
run_rescan() {  # $1 = job name
  kubectl create job -n media "$1" --from=cronjob/media-rescan --dry-run=client -o json > "$W/$1.json"
  python3 -c "$RPATCH" "$W/$1.json" "$SHOW_DIR"
  kubectl create -f "$W/$1.json"
  kubectl wait --for=condition=complete -n media "job/$1" --timeout=180s
  kubectl logs -n media "job/$1" | python3 -c "$RG"
}
run_rescan mnp3-rescan-$B-$(date +%s)
```

PASS = `RESCAN-GATE plex_folder_200=1 jellyfin_folder_2xx=1 bad_events=[]`. Plex picks the
section by the longest matching Location. Section 2's location is `/data/data/TV Shows`
(section 1 is `/data/data`, so a mis-pick would log `section: "1"` and FAIL). Jellyfin gets
`/media/...` via the default path map. *Known-bad, shown 2026-12-12:* the deployed rescan.py run
with RESCAN_PATHS unset printed `{"event": "rescan-skipped", "reason": "no-paths", ...}`, exit 0.
The gate then read `plex_folder_200=0 jellyfin_folder_2xx=0 bad_events=['rescan-skipped']` and
exited 1. The positive path (the 200/204 events) has not run live yet; the first window is its
first run.

**Step 5.** Verify that show (section 4) before starting the next. Do not start the next show on
a FAIL.

**Step 6. Stop at the window boundary.** A show is atomic; stopping between shows leaves a
consistent library. Do not start a show with less than 25 minutes left (rollback = inverse Job +
rescan + audit).

**Step 7.** Clear the marker and close the port-forwards:
`runbooks/update-marker.sh clear media-library; kill $PFP $PFJ`.

## 4) Verification

Run per show, after the rescan. K = the number of groups that ended `ok` (normally N).

```bash
# a) FIRST: nothing was lost. Exact counts vs the section 2(b) baseline.
AJ=mnp3-audit-$B-post-$(date +%s)
kubectl create job -n media "$AJ" --from=cronjob/media-library-audit
kubectl wait --for=condition=complete -n media "job/$AJ" --timeout=300s
AG='import json,sys; b=json.load(open(sys.argv[1])); k=int(sys.argv[2]); t=[json.loads(l) for l in sys.stdin if l.startswith("{") and "\"audit-section\"" in l and "\"section\": \"tv\"" in l]; a=t[-1] if t else {}; chk={"episodes_total": a.get("episodes_total")==b["episodes_total"], "episodes_with_nfo": a.get("episodes_with_nfo")==b["episodes_with_nfo"], "episodes_named_ok": a.get("episodes_named_ok")==b["episodes_named_ok"]+k, "season_layout_pct": a.get("season_layout_pct")==100.0, "series_compliance_pct": a.get("series_compliance_pct")==100.0}; print("AUDIT-GATE", {x:a.get(x) for x in chk}, "expect named_ok =", b["episodes_named_ok"]+k, "failed:", [x for x,v in chk.items() if not v]); sys.exit(0 if t and all(chk.values()) else 1)'
kubectl logs -n media "job/$AJ" -c audit | python3 -c "$AG" "$W/audit-base-$B.json" "$NG"
```

CONTENTS ASSERTION: the TV library holds exactly the same files after the rename.
`episodes_total` and `episodes_with_nfo` equal the §2(b) baseline exactly (827 / 797 before b1).
`episodes_named_ok` rises by exactly the number of groups renamed (b1: 739 -> 749), and
`season_layout_pct` / `series_compliance_pct` stay 100.0. All of this is measured by the audit
Job's `audit-section` tv line. A collision drops `episodes_total`. An orphaned sidecar drops
`episodes_with_nfo`. A rename that silently did nothing leaves `episodes_named_ok` unchanged.
*Known-bad, shown 2026-12-12* against the live audit-29950605 log: the gate with K=10 and no
rename printed `failed: ['episodes_named_ok']`, exit 1; with K=0 it passed.

```bash
# b) THE load-bearing check: both servers re-identified the renamed files instead of creating
#    duplicates or losing items. Poll up to 10 min for re-identification to settle; then it must be equal.
CNT=FAIL; for i in $(seq 20); do python3 "$W/mcount.py" $PP $JP compare "$W/counts-base-$B.txt" && { CNT=PASS; break; }; sleep 30; done; echo "COUNTS-GATE $CNT"
# PASS = NOW line identical to BASE (Plex section-2 episodes AND Jellyfin TV-library episodes).
# A duplicate (old item not cleaned up) reads higher; an unmatched rename reads lower. Still unequal
# after 10 min => FAIL => section 5. Known-bad shown in 2(b) (baseline edited to 829 -> exit 1).

# c) per show, BY HAND, in Jellyfin (select the series by PATH, never by name prefix, see section 0):
#    episode ORDER and titles are right. The validator guarantees SxxEyy is unchanged, so a swap would
#    need a source file that was already mis-numbered; this check is the backstop that catches it.

# d) no orphaned sidecars in the show just processed (read-only, from the Plex pod):
kubectl exec -n media sts/plex-plex-media-server -- bash -c 'o=0; while IFS= read -r -d "" n; do b="${n%.nfo}"; [ -e "$b.mkv" ] || [ -e "$b.mp4" ] || [ -e "$b.avi" ] || [ -e "$b.m4v" ] || o=$((o+1)); done < <(find "$1" -name "*.nfo" ! -name tvshow.nfo ! -name "season*.nfo" -print0); echo "ORPHAN-NFO $o"; [ "$o" -eq 0 ]' _ "$SHOW_DIR"
# PASS = "ORPHAN-NFO 0", exit 0. 2026-12-12 on the b1 show and on the whole TV tree: ORPHAN-NFO 0.
# KNOWN-BAD, shown 2026-12-12: the same loop with the .mkv test removed read "ORPHAN-NFO 26" on the b1 show, exit 1.

# e) neither media server was restarted by the rescan/re-identification (Jellyfin was liveness-killed
#    by a full refresh once, section 0). Same query as 2(b), compared to "$W/restarts-base-$B.txt".
PR=$((20000+RANDOM%9999)); kubectl port-forward -n monitoring svc/kube-prometheus-stack-prometheus $PR:9090 >/dev/null 2>&1 & PFM=$!; sleep 3
curl -s --get "http://127.0.0.1:$PR/api/v1/query" --data-urlencode 'query=kube_pod_container_status_restarts_total{namespace="media",container=~"jellyfin|plex-plex-media-server-pms"}' \
  | python3 -c 'import sys,json; r=json.load(sys.stdin)["data"]["result"]; print("RESTARTS", len(r), sorted((x["metric"]["container"], x["value"][1]) for x in r))' > "$W/restarts-post-$B.txt"
kill $PFM
grep -q '^RESTARTS 2 ' "$W/restarts-base-$B.txt" && diff "$W/restarts-base-$B.txt" "$W/restarts-post-$B.txt" && echo "RESTARTS-GATE PASS" || echo "RESTARTS-GATE FAIL"
```

CONTROL: metric kube_pod_container_status_restarts_total — with `{namespace="media",
container=~"jellyfin|plex-plex-media-server-pms"}`, the gate must read exactly 2 series, each
equal to its §2(b) value (2026-12-12: `('jellyfin', '0'), ('plex-plex-media-server-pms', '0')`).
0 series is a FAIL, not a pass. The same query for a nonexistent container returned 0 series
(2026-12-12).

Success = 4(a) AUDIT-GATE exit 0, 4(b) COUNTS-GATE PASS, 4(c) order confirmed by hand, 4(d)
ORPHAN-NFO 0, and 4(e) RESTARTS-GATE PASS. Record the gate lines (counts only) in the
execution record.

## 5) Rollback (per show; a procedure, not a git revert)

The rollback inputs are `$W/rename-$B.json` (the approved table) and `$W/fwd-$B.log` (which
groups auto-rolled back). Both are off-repo. The Job log is path-anonymised and cannot be
inverted on its own. Keep both files until the show's section 4 checks have passed.

```bash
# 1) Build the inverse plan: groups in reverse order, each group's moves reversed, src<->dst.
#    Groups the forward run already auto-rolled back are skipped; a stranded group (rollback-failed) STOPs.
python3 "$W/mnp3.py" invert "$W/rename-$B.json" "$W/rollback-$B.json" "$W/fwd-$B.log"
#    exit 2 "INVERT STOP stranded_groups=[...]" => do not run anything; go to "stranded file" below.

# 2) The inverse must match the disk exactly: every renamed file present, every old name absent.
python3 "$W/mnp3.py" disklist "$W/rollback-$B.json" | kubectl exec -i -n media sts/plex-plex-media-server -- bash -c "$DISK" || { echo "STOP"; }

# 3) dry run, then real run, through the same Job as section 3
NR=$(python3 -c 'import json,sys; print(len(json.load(open(sys.argv[1]))["groups"]))' "$W/rollback-$B.json")
run_org "$W/rollback-$B.json" mnp3-plan-$B-rbdry mnp3-org-$B-rbdry-$(date +%s); python3 -c "$G" "$NR" true < "$(ls -t "$W"/mnp3-org-$B-rbdry-*.log | head -1)"
kubectl delete configmap -n media mnp3-plan-$B-rbdry
python3 -c 'import json,sys; p=json.load(open(sys.argv[1])); p["dry_run"]=False; json.dump(p,open(sys.argv[2],"w"),ensure_ascii=False)' "$W/rollback-$B.json" "$W/rollback-exec-$B.json"
run_org "$W/rollback-exec-$B.json" mnp3-plan-$B-rb mnp3-org-$B-rb-$(date +%s); python3 -c "$G" "$NR" false < "$(ls -t "$W"/mnp3-org-$B-rb-*.log | head -1)"
kubectl delete configmap -n media mnp3-plan-$B-rb

# 4) rescan the same folder: section 3 step 4 again (RESCAN_PATHS injected; RESCAN-GATE must PASS).
#    NEVER a plain `--from=cronjob/media-rescan` (silent no-op).

# 5) prove the library is back: the audit gate with K=0 against the PRE-show baseline, then the counts.
#    (same commands as 4(a) with "$NG" replaced by 0, and 4(b) with the same baseline file)
#
# NEVER delete a PVC. cifs-plex-media / cifs-jellyfin-media are the catastrophic tier (docs/sops/storage-safety.md).
```

*Dry-tested 2026-12-12 on a scratch tree with the deployed organize.py:* forward 2 groups, one
auto-rolled back (missing sidecar), gave `fail=1 ok=1`. `invert ... fwd.log` gave `INVERT groups=1
skipped_already_rolled_back=['e01']`. The real inverse run gave `fail=0 ok=1`, and every file was
back under its original name. On the real b1 table, `invert` round-trips exactly (the inverse of
the inverse equals the table). A log carrying `organize-rollback-failed` made `invert` stop with
exit 2.

**Stranded file (`organize-rollback-failed`), or a file cannot be found: do not improvise a
delete.** The move-only invariant means the file still exists under one of its two names. Both
names are in `$W/rename-$B.json` for that group id. Find it read-only from the Plex pod (`ls` both
names), then build a one-group plan by hand and run it through `run_org`, dry run first. See also
`docs/sops/media-library-standards.md` "Diagnose Example 1". Nothing in this plan deletes a media
file. If any step proposes it, stop.

**If Jellyfin lost a series identification** (4(b) lower and not settling after 10 min, despite
the rollback): re-identify that ONE series in the UI, select it by PATH, and use the provider id
from its own `tvshow.nfo`. Never fire a full-library or `replaceAllMetadata` refresh (section 0:
it got the pod liveness-killed).

## 6) Interference notes

- **`conflicts_with`** (the only field the scheduler honours): `plex-1.43.6.11212` (vetted,
  nightly:2026-12-14, backup-restore, restarts Plex, mounts the same plex-media-smb PVC; a Plex
  restart mid-rescan breaks 4(b) and 4(e)), `nocodb-2026.10.1` (backup-restore; already declares
  this plan for rollback stacking), `makemkv-26.12.2` (`shared: media`, writes the same share),
  `kube-prometheus-stack-94.7.1` (4(e) reads Prometheus). Earlier refs (n8n-2.39.8, jellyfin-12.1,
  paperless-db-13.0.2) were terminal and are dropped.
- **`shared: [media]`**: Plex, Jellyfin and Tube Archivist read the same share. The folder-scoped
  rescan announces one show folder only. Expect that show's items to blink in the UI while it is
  re-read. Do not co-schedule any other `media` plan and do not run while anyone is watching
  (§2(d)).
- **Never unattended.** `autonomy_override: human-gated` is load-bearing three times over: the
  operator decision (section 1), an approved table, and per-show go/no-go.
- **Public repo:** the rename table, `$W/batches.txt`, show names and episode titles must never be
  committed, pasted into a commit message or a report, or written into a runbook artefact. The
  in-cluster ConfigMaps (which hold real paths) are deleted right after each Job. The Jobs
  self-delete after 24 h (`ttlSecondsAfterFinished: 86400`).
- **Rollback budget:** the window's slack is the rollback budget. An inverse run is a dry run +
  real run + rescan + audit, so it takes longer than the rename. If a show fails verification,
  spend the remaining time rolling that show back, not starting the next one.
- **Etcd context (2026-12-12):** the cluster currently shows lease-renewal errors. The Jobs here
  are small, but a Job that never reaches Complete within its wait timeout is a STOP, not a retry
  loop.
- After all four batches, the media-episode-backfill family is done for naming: 822/827 (99.4%).
  The 5 multi-episode files remain, by design, until the SOP and audit accept the `SxxEyy-Eyy`
  form. The 52-episode season split remains, out of scope. Episode NFO stays at its current level
  (no SOP floor is touched).
