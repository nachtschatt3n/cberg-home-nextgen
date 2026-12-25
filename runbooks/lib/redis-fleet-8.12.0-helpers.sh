# redis-fleet-8.12.0-helpers.sh -- shell helpers of maintenance plan redis-fleet-8.12.0 (git show 66177aa4f:runbooks/maintenance/plans/redis-fleet-8.12.0.md).
#
# SOURCE it from the repo root, in EVERY tool call (shell state does not survive separate calls):
#     cd /Users/mu/code/cberg-home-nextgen && source runbooks/lib/redis-fleet-8.12.0-helpers.sh
# Safe to source repeatedly and under both bash and zsh (checked with `bash -n`, `zsh -n` and a sourced smoke test). It defines functions and constants only;
# the one side effect is `umask 077`, the $BK directory (mode 700) and restoring T0/BASE from /tmp/redis-fleet812-T0 when window_setup already ran.
# No `exit` is used anywhere: every gate `return 1`s, so an interactive shell is never closed. Avoid backslashes and backticks inside double-quoted echo
# strings (zsh echo interprets backslashes; a backtick in a double-quoted string EXECUTES).
#
# Layout: constants, markers, pre-check helpers, backups and proofs, drain gates, leg engine, leg edits, verification helpers, per-leg gates, window setup.

umask 077                               # every file below is owner-only: the TA backup contains the ta:cookie login cookie
BK="$HOME/.local/state/redis-fleet812-bk"; mkdir -p "$BK"; chmod 700 "$BK"   # DURABLE (not /tmp: macOS clears it and rollback depends on these files)

# The pins this plan was vetted against (section 2 b re-verifies them live against the registry). Single source of truth: every consumer of the digest
# (check_b, fwd_proof, durable_img) refuses when either is empty, so a half-sourced or clobbered shell cannot compare against an empty pattern.
WANT_AMD64=sha256:bf33e63600ae8240c9f8b553c8fae427550dae17042bc24b06bbe06d3057c9bc
WANT_INDEX=sha256:5af80107c1eeecb484a2269b80a26d12bfa6521787da4663bd9f19f60a163483
# Renovate PRs that edit the same nine files and bypass this plan if MERGED: #590 "update redis to v8.12.0", #240 "update redis to v8.10.3" (the superseded 8.10.3 bump).
GUARDED_PRS="590 240"

kx()  { local ns=$1 d=$2; shift 2; kubectl exec -n "$ns" deploy/"$d" -- "$@"; }
kxi() { local ns=$1 d=$2; shift 2; kubectl exec -i -n "$ns" deploy/"$d" -- "$@"; }

# ---- MARKER MECHANISM (design rule of this plan). A gate that only PRINTS cannot stop the NEXT command of a paste-block. So every proof writes a marker file
# under $BK ONLY on success (after deleting any stale one at its start), and leg_gate / leg_commit REFUSE to commit without the fresh, matching markers.
# Marker file = "<epoch> <sha256 of the backup file the proof read | none>". Names: proof.pre-a|pre-b|pre-e|pre-f2|pre-sure|pre-j, proof.g1, proof.g2 (RDB restore
# proof), proof.g3 (AOF restore proof), proof.g4rdb / proof.g4aof (forward-load), proof.pin (rollback pin cached on all nodes), and proof.leg1-gate .. proof.leg9-gate
# (the section 4 verdict of each leg: leg N+1 refuses to start without the markers of every earlier leg).
proof_clear() { rm -f "$BK/proof.$1.ok"; }
proof_mark() {   # proof_mark <name> <file|-> [expected-sha]: rc 1 and NO marker if the file is missing/empty or no longer has expected-sha
  local f=$2 want=${3:-} sha=none
  if [ "$f" != - ]; then
    [ -s "$f" ] || return 1
    sha=$(shasum -a 256 "$f" | awk '{print $1}'); [ -n "$sha" ] || return 1
    [ -z "$want" ] || [ "$want" = "$sha" ] || return 1
  fi
  printf '%s %s\n' "$(date -u +%s)" "$sha" > "$BK/proof.$1.ok"
}
proof_fresh() {  # proof_fresh <name>: the marker exists and is <= G1_MAX_MIN minutes old (default 240 = one window). Prints LEG_REFUSED_<reason>.
  local m="$BK/proof.$1.ok" ep sha age
  [ -s "$m" ] || { echo "LEG_REFUSED_MISSING_$1"; return 1; }
  read -r ep sha < "$m"
  age=$(( ( $(date -u +%s) - ${ep:-0} ) / 60 ))
  [ "${ep:-0}" -gt 0 ] 2>/dev/null && [ "$age" -ge 0 ] && [ "$age" -le "${G1_MAX_MIN:-240}" ] || { echo "LEG_REFUSED_STALE_$1 (age ${age} min, max ${G1_MAX_MIN:-240})"; return 1; }
}
proof_matches() {  # proof_matches <name> <backup-file>: the marker's sha equals the file's CURRENT sha256 and the marker is not older than the file
  local m="$BK/proof.$1.ok" ep sha cur mt
  { [ -s "$m" ] && [ -s "$2" ]; } || { echo "LEG_REFUSED_MISSING_$1"; return 1; }
  read -r ep sha < "$m"; cur=$(shasum -a 256 "$2" | awk '{print $1}'); mt=$(stat -f %m "$2")
  { [ -n "$cur" ] && [ "$cur" = "$sha" ]; } || { echo "LEG_REFUSED_BACKUP_CHANGED_$1"; return 1; }
  [ "${ep:-0}" -ge "${mt:-1}" ] 2>/dev/null || { echo "LEG_REFUSED_OLDER_THAN_BACKUP_$1"; return 1; }
}
pre_gate() {     # pre_gate <name> <command...>: clears proof.pre-<name>, runs the command, marks ONLY on rc 0. Its output is the evidence.
  local n=$1; shift; proof_clear "pre-$n"
  "$@" && proof_mark "pre-$n" - && echo "PRE_OK_$n"
}
leg_valid() {    # the ONLY accepted leg ids. `LEG` is local to leg_run, so a bare `leg_push` in a fresh shell has none: refuse instead of running generic gates
  case "$1" in 1|2|3|4|5|6|7|8|9|1b|5b) return 0;; *) echo "LEG_REFUSED_UNKNOWN_LEG [$1] (valid: 1-9, 1b, 5b; re-run as: LEG=N leg_push)"; return 1;; esac
}
redis_prs_ok() { # every PR in GUARDED_PRS edits all nine files this plan edits (one line each). A MERGED one bypasses the backup, the forward-load proof and retries 0 on
                 # the two durable instances, breaks every sed here (they match 8.10.1/8.10.2) and makes leg_push's rebase conflict. OPEN/CLOSED pass; anything else
                 # (MERGED, unreadable, gh failure) refuses. Any other redis bump PR is the same hazard: add its number to GUARDED_PRS.
  local pr s bad=0
  for pr in $(printf '%s\n' "$GUARDED_PRS"); do      # command substitution, not a bare $GUARDED_PRS: zsh does not word-split a plain parameter
    s=$(gh pr view "$pr" --json state --jq .state 2>/dev/null)
    case "$s" in
      OPEN|CLOSED) echo "PR${pr}_NOT_MERGED state=$s";;
      *) echo "LEG_REFUSED_PR${pr}_STATE_[$s] (MERGED or unreadable: do NOT proceed; re-plan, the fleet moved outside this plan)"; bad=1;;
    esac
  done
  [ "$bad" = 0 ]
}
window_setup() { # RUN ONCE per window (plan section 2 "Run-once setup"). Clears every proof marker and stamps T0. REFUSES on a re-paste: re-running it mid-window would
                 # delete the markers the legs depend on and reset the restart-metric range. A new window: rm -f /tmp/redis-fleet812-* first (or FORCE_SETUP=1).
  if [ -e /tmp/redis-fleet812-T0 ] && [ "${FORCE_SETUP:-}" != 1 ]; then
    echo "SETUP_ALREADY_DONE T0=$(cat /tmp/redis-fleet812-T0): window_setup is run-once per window and was NOT repeated (markers kept). New window: rm -f /tmp/redis-fleet812-* then run it again."
    return 1
  fi
  find "$BK" -maxdepth 1 -name 'proof.*.ok' -delete          # a NEW window starts with no marker from an earlier one (rollback markers rb.* are kept)
  T0=$(date -u +%s); echo "$T0" > /tmp/redis-fleet812-T0
  BASE=/tmp/redis-fleet812-consumers-$T0.txt
  echo "SETUP_DONE T0=$T0"
}

# ---- pre-checks (section 2 b, e)
check_b() {      # takes the section 2 b digest pins from WANT_AMD64 / WANT_INDEX; refuses when either is empty
  local TOKEN GOT_INDEX
  [ -n "${WANT_AMD64:-}" ] && [ -n "${WANT_INDEX:-}" ] || { echo "CHECK_B_REFUSED_WANT_UNSET (WANT_AMD64/WANT_INDEX empty: re-source the helper file)"; return 1; }
  TOKEN=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/redis:pull" | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])')
  GOT_INDEX=$(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -sI -K - -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" https://registry-1.docker.io/v2/library/redis/manifests/8.12.0-alpine | grep -i '^docker-content-digest' | tr -d '\r' | awk '{print $2}')
  [ -n "$GOT_INDEX" ] || { echo "INDEX_FETCH_FAILED (empty registry index digest: fail closed)"; return 1; }
  echo "$GOT_INDEX" > /tmp/redis-fleet812-index
  [ "$GOT_INDEX" = "$WANT_INDEX" ] && echo INDEX_MATCH || echo "INDEX_MOVED got=$GOT_INDEX (benign ONLY if the amd64 check below still matches: re-record it, section 4 compares against what you wrote)"
  curl -s https://hub.docker.com/v2/repositories/library/redis/tags/8.12.0-alpine | WANT_AMD64="$WANT_AMD64" python3 -c '
import sys, json, os, datetime as d
try:
    j = json.load(sys.stdin); t = j["last_updated"]
    amd = [i["digest"] for i in j["images"] if i.get("architecture") == "amd64" and i.get("os") == "linux"]
except Exception:
    print("FETCH_FAILED redis"); sys.exit(1)
a = (d.datetime.now(d.timezone.utc) - d.datetime.fromisoformat(t.replace("Z", "+00:00"))).total_seconds() / 3600
print(("AGE_OK" if a >= 48 else "TOO_NEW"), round(a, 1), "h", t, "AMD64", amd)
match = amd == [os.environ["WANT_AMD64"]]
print("DIGEST_MATCH" if match else "STOP_DIGEST_CHANGED amd64=%s" % amd)
sys.exit(0 if (a >= 48 and match) else 1)'
}
check_e() {      # SLOT = the window stamped on this plan. NOTE: runs runbooks/maintenance-plan.py, which takes ~3 min: give the tool call a timeout of at least 300000 ms
                 # (Bash default is 120000 and would kill it mid-run with no verdict and no marker).
  local ME=redis-fleet-8.12.0
  [ -n "${SLOT:-}" ] || { echo "SLOT_UNSET: set SLOT to the window stamped on this plan"; return 1; }
  python3 runbooks/maintenance-plan.py --json --skip-coverage | SLOT="$SLOT" ME="$ME" python3 -c '
import sys, json, os
d = json.load(sys.stdin)
got = d.get("scheduled", {}).get(os.environ["SLOT"])
if got is None: print("SLOT_NOT_FOUND", os.environ["SLOT"]); sys.exit(1)
others = [p for p in got if p != os.environ["ME"]]
ok = os.environ["ME"] in got and not others
print("SLOT_CLEAR" if ok else "SLOT_SHARED %s" % others); sys.exit(0 if ok else 1)'
}

# ---- baselines and the rollback pin (section 2 f, f2, g1)
cons_snap() {   # prints: ns/pod restartCount startTime, one line per consumer pod
  local x ns d sel
  for x in databases/superset-worker databases/superset-celerybeat download/tube-archivist media/immich-server \
           office/paperless-ngx office/nextcloud office/sure-web office/affine; do
    ns=${x%/*}; d=${x#*/}
    sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
    kubectl get pod -n $ns -l "$sel" -o json | python3 -c '
import sys, json
for p in json.load(sys.stdin)["items"]:
    if p["metadata"].get("deletionTimestamp") or p["status"].get("phase") != "Running": continue
    r = sum(c.get("restartCount", 0) for c in p["status"].get("containerStatuses", []))
    print(sys.argv[1] + "/" + p["metadata"]["name"], r, p["status"]["startTime"])' "$ns"
  done
}
g1_run() {
  proof_clear g1
  python3 runbooks/longhorn-backup-age.py tube-archivist-redis-data pvc-77167e86-f960-4f51-8ec1-c79c82684b06 --max-hours 26 && proof_mark g1 - || { echo "ABORT_NO_FRESH_BACKUP"; return 1; }
}
# rec_pin: record, BEFORE any leg, the digest the RUNNING 8.10.1 durable pods use. The tag redis:8.10.1-alpine was re-pushed on Docker Hub (nodes hold
# index becdda6c..., Hub serves ef216d85...), so rollback pod B2 pulls this digest, never the tag.
pin_of() {       # pin_of <ns> <deploy>: prints sha256:<64 hex> of the single running pod, only if it still runs redis:8.10.1-alpine
  local id img
  id=$(kubectl get pod -n $1 -l app.kubernetes.io/instance=$2 -o jsonpath='{.items[0].status.containerStatuses[0].imageID}') || return 1
  img=$(kubectl get pod -n $1 -l app.kubernetes.io/instance=$2 -o jsonpath='{.items[0].status.containerStatuses[0].image}') || return 1
  [ "$img" = docker.io/library/redis:8.10.1-alpine ] || { echo "PIN_NOT_8_10_1 $1/$2 image=[$img]" >&2; return 1; }
  printf '%s' "$id" | grep -Eq '^docker\.io/library/redis@sha256:[0-9a-f]{64}$' || { echo "PIN_BAD_IMAGEID $1/$2 [$id]" >&2; return 1; }
  printf '%s\n' "${id#docker.io/library/redis@}"
}
pin_cached() {   # pin_cached <sha256:digest>: EVERY node must hold the rollback image locally. Hub no longer serves it under the tag, and B2's restore pod lands on whichever
                 # node Longhorn attaches the volume to; an uncached node = RESTORE_POD_NOT_READY_STOP with the release suspended and scaled to 0. Fails closed on empty listings.
  local ip n=0
  for ip in $(kubectl get nodes -o jsonpath='{.items[*].status.addresses[?(@.type=="InternalIP")].address}'); do
    n=$((n+1))
    talosctl -n "$ip" image list 2>/dev/null | awk '{print $2}' | grep -qxF "docker.io/library/redis@$1" || { echo "PIN_NOT_CACHED_STOP node=$ip digest=$1 (B2 could not pull it: do NOT start a durable leg)"; return 1; }
  done
  [ "$n" -ge 3 ] && echo "PIN_CACHED_ON_ALL_NODES n=$n" || { echo "PIN_CACHED_NODE_COUNT_STOP n=$n"; return 1; }
}
rec_pin() {      # NON-DESTRUCTIVE: an already recorded pin (the ONLY copy of the rollback digest once leg 1 swapped the pods to 8.12) is never deleted. The new digest goes to
                 # a .new file and replaces the record only after pin_cached passed; every failure path removes only the .new file. Re-running it after leg 1 therefore
                 # prints PIN_FAIL_STOP (the live pod is 8.12, not 8.10.1) and leaves the record and proof.pin exactly as they were.
  local A B cur="$BK/redis-8.10.1.digest" new="$BK/redis-8.10.1.digest.new"
  rm -f "$new"
  A=$(pin_of databases redis) && B=$(pin_of download tube-archivist-redis) || { echo PIN_FAIL_STOP; [ -s "$cur" ] && echo "PIN_PREVIOUS_RECORD_KEPT $(cat "$cur")"; return 1; }
  [ "$A" = "$B" ] || { echo "PIN_SPLIT_STOP databases=$A download=$B"; [ -s "$cur" ] && echo "PIN_PREVIOUS_RECORD_KEPT $(cat "$cur")"; return 1; }
  printf '%s\n' "$A" > "$new" || { rm -f "$new"; return 1; }
  if pin_cached "$A"; then
    mv -f "$new" "$cur" && proof_mark pin - && echo "PIN_RECORDED $A" || { echo PIN_RECORD_FAILED_STOP; return 1; }
  else
    rm -f "$new"
    # a record that no longer matches what is running is not trustworthy: drop ONLY its marker (the file stays for the operator to inspect)
    if [ -s "$cur" ] && [ "$(cat "$cur")" != "$A" ]; then proof_clear pin; echo "PIN_RECORD_DIFFERS_FROM_RUNNING old=$(cat "$cur") new=$A (proof.pin cleared, record file kept)"
    else echo "PIN_NOT_RECORDED_STOP (previous record, if any, untouched)"; fi
    return 1
  fi
}

# ---- file backups with a RESTORE PROOF (section 2 g2/g3) and the forward-load proof (g4)
pre_binary_ok() {   # pre_binary_ok <ns> <deploy>: the LIVE pod is still the 8.10.1 server. A backup taken from an 8.12 server holds v17 data an 8.10.1 rollback cannot load.
  kx $1 $2 redis-cli info server 2>/dev/null | tr -d '\r' | grep -qx 'redis_version:8.10.1' || { echo "BACKUP_REFUSED_LIVE_NOT_8_10_1 $1/$2 (re-pasting a backup step after the swap would overwrite the only rollback file)"; return 1; }
}
magic_le15() {      # magic_le15 <9-char magic>: REDIS00NN with NN <= 15 (the 8.10.1 server writes RDB v12-v15; 0017 is the 8.12 format)
  local v n=${1#REDIS}
  case "$n" in [0-9][0-9][0-9][0-9]) ;; *) return 1;; esac
  v=$(printf '%s' "$n" | sed 's/^0*//'); [ "${v:-0}" -le 15 ]
}
rdb_backup() {   # rdb_backup <ns> <deploy> <final-file> <must-exist-key>      (tube-archivist-redis: key ta:cookie)
  local ns=$1 d=$2 out=$3 key=$4 S PRE POST RSZ LSZ RES SD SK SS LO HI
  pre_binary_ok $ns $d || return 1        # BEFORE any marker is cleared or any file is written: a refused re-paste leaves the good backup and its markers intact
  proof_clear g2; proof_clear g4rdb       # a new backup invalidates BOTH the old restore proof and any forward-load proof of the old file
  S=$(date -u +%s)
  kx $ns $d redis-cli set __fleet812_sentinel "$S" >/dev/null || { echo BACKUP_FAIL_SENTINEL; return 1; }
  PRE=$(kx $ns $d redis-cli dbsize | tr -d ' \r')
  # Live dbsize is sampled again AFTER the scratch load (POST). The snapshot was taken between the two samples, and tube-archivist
  # keeps writing/expiring celery-task-meta keys, so exact equality with PRE is not a valid test (it aborted spuriously).
  RSZ=$(kx $ns $d sh -c 'rm -f /tmp/fleet812-pre.rdb; redis-cli --rdb /tmp/fleet812-pre.rdb >/dev/null 2>&1; wc -c < /tmp/fleet812-pre.rdb' | tr -d ' \r')
  kubectl exec -n $ns deploy/$d -- cat /tmp/fleet812-pre.rdb > "$out.new"
  LSZ=$(wc -c < "$out.new" | tr -d ' ')
  echo "sentinel=$S dbsize=$PRE remote=$RSZ local=$LSZ magic=$(head -c 9 "$out.new")"
  [ -n "$RSZ" ] && [ "$RSZ" = "$LSZ" ] && [ "$LSZ" -gt 0 ] || { echo BACKUP_FAIL_COPY; return 1; }
  magic_le15 "$(head -c 9 "$out.new")" || { echo "BACKUP_FAIL_MAGIC_TOO_NEW [$(head -c 9 "$out.new")]: not an 8.10.1-loadable dump; the old good file is untouched"; rm -f "$out.new"; return 1; }
  kxi $ns $d sh -c 'rm -rf /tmp/fleet812-proof; mkdir -p /tmp/fleet812-proof; cat > /tmp/fleet812-proof/pre.rdb' < "$out.new"
  RES=$(kx $ns $d sh -c 'redis-server --port 6390 --dir /tmp/fleet812-proof --dbfilename pre.rdb --save "" --appendonly no --daemonize yes >/dev/null; for i in $(seq 1 30); do [ "$(redis-cli -p 6390 info persistence | grep -c "^loading:0")" = 1 ] && break; sleep 1; done; echo "dbsize=$(redis-cli -p 6390 dbsize) key=$(redis-cli -p 6390 exists '"$key"') sentinel=$(redis-cli -p 6390 get __fleet812_sentinel)"; redis-cli -p 6390 shutdown nosave >/dev/null 2>&1; rm -rf /tmp/fleet812-proof /tmp/fleet812-pre.rdb' | tr -d '\r')
  POST=$(kx $ns $d redis-cli dbsize | tr -d ' \r')
  SD=$(printf '%s' "$RES" | sed -n 's/^dbsize=\([0-9]*\) key=.*/\1/p')
  SK=$(printf '%s' "$RES" | sed -n 's/.* key=\([0-9]*\) sentinel=.*/\1/p')
  SS=$(printf '%s' "$RES" | sed -n 's/.* sentinel=\([0-9]*\)$/\1/p')
  echo "scratch: $RES   live dbsize pre=$PRE post=$POST   want: key=1 sentinel=$S dbsize within [min(pre,post)-10, max(pre,post)+10]"
  LO=$PRE; HI=$POST; [ "$POST" -lt "$PRE" ] 2>/dev/null && { LO=$POST; HI=$PRE; }
  # The sentinel (unique epoch) and the must-exist key are the real proof; dbsize only has to be plausible (+-10 keys of churn).
  if [ -n "$SD" ] && [ -n "$LO" ] && [ -n "$HI" ] && [ "$SK" = 1 ] && [ "$SS" = "$S" ] && [ "$SD" -ge $((LO-10)) ] && [ "$SD" -le $((HI+10)) ]; then
    chmod 600 "$out.new"; mv "$out.new" "$out"; echo "$S" > "$out.sentinel"; echo "$SD" > "$out.dbsize"
    proof_mark g2 "$out" && echo RESTORE_PROOF_OK || { echo RESTORE_PROOF_FAIL; return 1; }       # the marker is written LAST, only on success
  else echo RESTORE_PROOF_FAIL; return 1; fi
}
aof_backup() {   # aof_backup <ns> <deploy> <final-tar>        (databases/redis)
  local ns=$1 d=$2 out=$3 S PRE RES MAGIC
  pre_binary_ok $ns $d || return 1        # BEFORE any marker is cleared or any file is written
  proof_clear g3; proof_clear g4aof
  S=$(date -u +%s)
  kx $ns $d redis-cli set __fleet812_sentinel "$S" >/dev/null || { echo BACKUP_FAIL_SENTINEL; return 1; }
  sleep 3                                             # appendfsync everysec: let the sentinel reach the incr file
  PRE=$(kx $ns $d redis-cli dbsize | tr -d ' \r')
  MAGIC=$(kx $ns $d sh -c 'head -c 9 /data/appendonlydir/*base.rdb' | tr -d '\r')
  [ -n "$MAGIC" ] && [ "$(printf '%s\n' "$MAGIC" | grep -c .)" = 1 ] && magic_le15 "$MAGIC" || { echo "BACKUP_FAIL_BASE_MAGIC [$MAGIC]: not exactly one base file at v<=15"; return 1; }   # the .magic sidecar is only ever written from a verified-old base
  kubectl exec -n $ns deploy/$d -- tar -cf - -C /data appendonlydir > "$out.new"
  echo "sentinel=$S dbsize=$PRE base_magic=$MAGIC tar_entries=$(tar -tf "$out.new" | wc -l | tr -d ' ')"
  tar -tf "$out.new" | grep -q 'appendonly.aof.manifest' || { echo BACKUP_FAIL_TAR; return 1; }
  kxi $ns $d sh -c 'rm -rf /tmp/fleet812-proof; mkdir -p /tmp/fleet812-proof; tar -xf - -C /tmp/fleet812-proof' < "$out.new"
  RES=$(kx $ns $d sh -c 'redis-server --port 6391 --dir /tmp/fleet812-proof --appendonly yes --appenddirname appendonlydir --save "" --daemonize yes >/dev/null; for i in $(seq 1 30); do [ "$(redis-cli -p 6391 info persistence | grep -c "^loading:0")" = 1 ] && break; sleep 1; done; echo "dbsize=$(redis-cli -p 6391 dbsize) sentinel=$(redis-cli -p 6391 get __fleet812_sentinel)"; redis-cli -p 6391 shutdown nosave >/dev/null 2>&1; rm -rf /tmp/fleet812-proof' | tr -d '\r')
  echo "scratch: $RES   want: dbsize=$PRE sentinel=$S"
  if [ "$RES" = "dbsize=$PRE sentinel=$S" ]; then chmod 600 "$out.new"; mv "$out.new" "$out"; echo "$S" > "$out.sentinel"; echo "$PRE" > "$out.dbsize"; echo "$MAGIC" > "$out.magic"
    proof_mark g3 "$out" && echo RESTORE_PROOF_OK || { echo RESTORE_PROOF_FAIL; return 1; }
  else echo RESTORE_PROOF_FAIL; return 1; fi
}
g2_run() {   # tube-archivist-redis (RDB): returns 1 unless the LAST line is RESTORE_PROOF_OK (the marker proof.g2 exists only then)
  local o rc
  o=$(rdb_backup download tube-archivist-redis "$BK/ta-pre.rdb" ta:cookie); rc=$?
  printf '%s\n' "$o"
  { [ "$rc" = 0 ] && [ "$(printf '%s\n' "$o" | tail -n 1)" = RESTORE_PROOF_OK ]; } || { echo ABORT_NO_RESTORE_PROOF; return 1; }
}
g3_run() {   # databases/redis (AOF)
  local o rc
  o=$(aof_backup databases redis "$BK/redis-aof-pre.tar"); rc=$?
  printf '%s\n' "$o"
  { [ "$rc" = 0 ] && [ "$(printf '%s\n' "$o" | tail -n 1)" = RESTORE_PROOF_OK ]; } || { echo ABORT_NO_RESTORE_PROOF; return 1; }
}
fwd_proof() {    # FORWARD-LOAD proof: 8.12.0 reads what 8.10.1 wrote (v15 RDB / REDIS0012 AOF base) in a throwaway pod WITHOUT a PVC. Verdict: FWD_LOAD_OK_RDB and FWD_LOAD_OK_AOF.
  local OUT RC=0 RV RDBS RDBC RDBD AOFS AOFD WS WD AS AD IMG ENC GI ok=1 TOL=10 RSHA ASHA
  proof_clear g4rdb; proof_clear g4aof                 # stale forward-load markers die FIRST; they are rewritten only by the two OK lines below
  [ -n "${WANT_AMD64:-}" ] && [ -n "${WANT_INDEX:-}" ] || { echo "FWD_LOAD_FAIL (WANT_AMD64/WANT_INDEX empty: re-source the helper file)"; return 1; }
  RSHA=$(shasum -a 256 "$BK/ta-pre.rdb" 2>/dev/null | awk '{print $1}'); ASHA=$(shasum -a 256 "$BK/redis-aof-pre.tar" 2>/dev/null | awk '{print $1}')   # the files THIS proof reads
  [ -n "$RSHA" ] && [ -n "$ASHA" ] || { echo "FWD_LOAD_FAIL (a backup file is missing: run g2_run and g3_run first)"; return 1; }
  kubectl delete pod -n download redis-fwd-proof --ignore-not-found >/dev/null 2>&1
  OUT=$(
    kubectl run redis-fwd-proof -n download --image=redis:8.12.0-alpine --restart=Never --command -- sleep 600 >/dev/null &&
    kubectl wait -n download --for=condition=Ready pod/redis-fwd-proof --timeout=180s >/dev/null &&
    echo "imageid=$(kubectl get pod -n download redis-fwd-proof -o jsonpath='{.status.containerStatuses[0].imageID}')" &&
    kubectl exec -i -n download redis-fwd-proof -- sh -c 'mkdir -p /tmp/p /tmp/a && cat > /tmp/p/pre.rdb' < "$BK/ta-pre.rdb" &&
    kubectl exec -i -n download redis-fwd-proof -- sh -c 'tar -xf - -C /tmp/a' < "$BK/redis-aof-pre.tar" &&
    kubectl exec -n download redis-fwd-proof -- sh -c '
      redis-server --port 6392 --dir /tmp/p --dbfilename pre.rdb --save "" --appendonly no --daemonize yes >/dev/null
      redis-server --port 6393 --dir /tmp/a --appendonly yes --appenddirname appendonlydir --save "" --daemonize yes >/dev/null
      for i in $(seq 1 30); do [ "$(redis-cli -p 6392 info persistence | grep -c ^loading:0)" = 1 ] && [ "$(redis-cli -p 6393 info persistence | grep -c ^loading:0)" = 1 ] && break; sleep 1; done
      echo "ver=$(redis-cli -p 6392 info server | grep ^redis_version)"
      echo "rdb_dbsize=$(redis-cli -p 6392 dbsize)"; echo "cookie=$(redis-cli -p 6392 exists ta:cookie)"; echo "rdb_sentinel=$(redis-cli -p 6392 get __fleet812_sentinel)"
      echo "aof_dbsize=$(redis-cli -p 6393 dbsize)"; echo "aof_sentinel=$(redis-cli -p 6393 get __fleet812_sentinel)"
      echo "enc=$(redis-cli -p 6392 --scan | head -n 200 | while IFS= read -r k; do echo "$(redis-cli -p 6392 type "$k"):$(redis-cli -p 6392 object encoding "$k")"; done | sort | uniq -c | tr "\n" " ")"
      redis-cli -p 6392 shutdown nosave >/dev/null 2>&1; redis-cli -p 6393 shutdown nosave >/dev/null 2>&1'
  ) || RC=1
  kubectl delete pod -n download redis-fwd-proof --ignore-not-found --wait=false >/dev/null 2>&1    # cleanup on EVERY path, incl. failure
  printf '%s\n' "$OUT"
  _fwd_field() { printf '%s\n' "$OUT" | tr -d '\r' | sed -n "s/^$1=//p" | head -n 1; }
  IMG=$(_fwd_field imageid)
  GI=$(cat /tmp/redis-fleet812-index 2>/dev/null); [ -n "$GI" ] || { echo "FWD_INDEX_FILE_EMPTY (section 2 b not run in this window: an empty pattern would match any imageID)"; RC=1; }
  # containerd normally reports the INDEX digest as imageID, so the index arms are the effective checks; the amd64 arm may never match
  case "$IMG" in *"$WANT_AMD64"|*"$WANT_INDEX"|*"${GI:-NONE}") ;;
    *) echo "FWD_IMAGE_MISMATCH imageID=$IMG (the throwaway pod did not run the digest pinned in section 2 b)"; RC=1 ;; esac
  ENC=$(_fwd_field enc)
  # REQUIRED printed line: which type:encoding pairs the dump actually exercised (listpack hash/zset/list is the rdbUpgradeListpack path).
  if [ -z "$(printf '%s' "$ENC" | tr -d ' ')" ]; then echo "FWD_ENCODING_COVERAGE: EMPTY (no sample: fail closed)"; RC=1
  else echo "FWD_ENCODING_COVERAGE: $ENC"
    case "$ENC" in *hash:listpack*|*zset:listpack*|*list:listpack*|*list:quicklist*) echo FWD_LISTPACK_COVERED;;
      *) echo "FWD_LISTPACK_NOT_COVERED (strings-only surface: record it; FWD_LOAD_OK_RDB is NOT proof of listpack conversion)";; esac
  fi
  RV=$(_fwd_field ver); RDBD=$(_fwd_field rdb_dbsize); RDBC=$(_fwd_field cookie); RDBS=$(_fwd_field rdb_sentinel); AOFD=$(_fwd_field aof_dbsize); AOFS=$(_fwd_field aof_sentinel)
  WS=$(cat "$BK/ta-pre.rdb.sentinel" 2>/dev/null); WD=$(cat "$BK/ta-pre.rdb.dbsize" 2>/dev/null)
  AS=$(cat "$BK/redis-aof-pre.tar.sentinel" 2>/dev/null); AD=$(cat "$BK/redis-aof-pre.tar.dbsize" 2>/dev/null)
  echo "want: ver=redis_version:8.12.0 rdb_sentinel=$WS rdb_dbsize=$WD cookie=1 aof_sentinel=$AS aof_dbsize=$AD"
  [ "$RC" = 0 ] && [ "$RV" = "redis_version:8.12.0" ] && [ -n "$WS" ] && [ "$RDBS" = "$WS" ] && [ "$RDBC" = 1 ] && [ -n "$WD" ] \
    && [ "$RDBD" -ge $((WD - TOL)) ] && [ "$RDBD" -le $((WD + TOL)) ] \
    && proof_mark g4rdb "$BK/ta-pre.rdb" "$RSHA" && echo FWD_LOAD_OK_RDB || { echo FWD_LOAD_FAIL; ok=0; }
  [ "$RC" = 0 ] && [ "$RV" = "redis_version:8.12.0" ] && [ -n "$AS" ] && [ "$AOFS" = "$AS" ] && [ -n "$AD" ] && [ "$AOFD" = "$AD" ] \
    && proof_mark g4aof "$BK/redis-aof-pre.tar" "$ASHA" && echo FWD_LOAD_OK_AOF || { echo FWD_LOAD_FAIL; ok=0; }
  [ "$ok" = 1 ]
}
# The chain: ONE fail-closed sequence, each link `&&` the next, ending in READY_FOR_LEG1_5 only if every link passed. Run it ONCE, before leg 1. Re-running it after leg 1
# is harmless but fails at rec_pin (the live databases/redis is 8.12 by then; the recorded pin stays) and prints NOT_READY: after leg 1 refresh only g1_run.
ready_for_legs() {
  g1_run && rec_pin && g2_run && g3_run && fwd_proof && echo READY_FOR_LEG1_5 || { echo "NOT_READY_FOR_LEG1_5 (a link above failed; leg_gate refuses every durable leg)"; return 1; }
}

# ---- drain gates (section 2 h): every leg re-runs its gate BETWEEN `git commit` and `git push` (leg_push) and the gate fails CLOSED (empty/unreadable = WAIT)
bull_counts() {   # bull_counts <ns> <deploy> <db>: empty BullMQ queues have NO key, so count active/wait/paused/prioritized/delayed over every matching key
  kx $1 $2 sh -c 'db='"$3"'; for s in active wait paused prioritized delayed; do n=0; for k in $(redis-cli -n $db --scan --pattern "*:$s"); do t=$(redis-cli -n $db type $k); case $t in list) c=$(redis-cli -n $db llen $k);; zset) c=$(redis-cli -n $db zcard $k);; *) c=0;; esac; n=$((n+c)); done; printf "%s=%s " $s $n; done; echo'
}
celery_depth() {   # celery_depth <ns> <deploy>: LLEN summed over EVERY list key matching celery*. kombu priority sub-queues
                   # (`celery`, `celery<0x06><0x16>3`, ...6, ...9) are separate keys that a bare `llen celery` misses.
  kx $1 $2 sh -c 'n=0; for k in $(redis-cli --scan --pattern "celery*"); do [ "$(redis-cli type "$k")" = list ] && n=$((n+$(redis-cli llen "$k"))); done; echo "celery_total=$n unacked=$(redis-cli hlen unacked)"' | tr -d '\r'
}
nc_occ_procs() {   # running `occ` processes in the nextcloud container, scanned via /proc (the image may not ship `ps`; a `ps | grep -c` prints 0 when ps is missing)
  kubectl exec -n office deploy/nextcloud -c nextcloud -- sh -c '[ -r /proc/self/cmdline ] || { echo NO_PROC_STOP; exit 0; }; n=0; for f in /proc/[0-9]*/cmdline; do tr "\0" " " < $f 2>/dev/null | grep -q "[o]cc " && n=$((n+1)); done; echo occ_procs=$n' | tr -d '\r'
}
drain_gate() {   # drain_gate <leg 1-9>: prints what it read; returns 1 (= WAIT) on anything non-zero, empty or unreadable
  local leg=$1 o="" bad=0 c
  leg_valid "$leg" || return 1
  case $leg in
    2) o=$(celery_depth databases superset-redis-official); [ "$o" = "celery_total=0 unacked=0" ] || bad=1
       kubectl exec -n databases deploy/superset-worker -c superset -- celery --app=superset.tasks.celery_app:app inspect active 2>&1 | tail -3 | grep -q -- '- empty -' || { echo "superset: inspect active not empty"; bad=1; };;
    3) o=$(bull_counts office affine-redis 4 | tr -d '\r'); case "$o" in "active=0 wait=0 paused=0 prioritized=0 "*) ;; *) bad=1;; esac;;
    5) for c in active reserved scheduled; do
         kubectl exec -n download deploy/tube-archivist -- sh -c "cd /app && celery -A task inspect $c 2>&1 | tail -5" | grep -q -- '- empty -' || { echo "tube-archivist: inspect $c not empty"; bad=1; }
       done;;
    6) o=$(bull_counts media immich-redis 0 | tr -d '\r'); case "$o" in "active=0 wait=0 paused=0 prioritized=0 delayed=0"*) ;; *) bad=1;; esac;;
    7) o=$(kx office sure-redis sh -c 'echo "schedule=$(redis-cli zcard schedule) retry=$(redis-cli zcard retry) dead=$(redis-cli zcard dead)"; for q in $(redis-cli smembers queues); do echo "queue:$q=$(redis-cli llen queue:$q)"; done; B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "processes=$(redis-cli scard processes) busy_total=$B"' | tr -d '\r')
       printf '%s\n' "$o" | grep -q '^schedule=0 retry=0 dead=0$' || bad=1
       printf '%s\n' "$o" | grep -Eq '^queue:[^=]*=[1-9]' && bad=1
       printf '%s\n' "$o" | grep -q 'busy_total=0$' || bad=1;;     # BUSY check: a job mid-execution when the process hashes are wiped is lost with no trace
    8) o=$(celery_depth office paperless-redis); [ "$o" = "celery_total=0 unacked=0" ] || bad=1
       [ "$(kx office paperless-redis redis-cli zcard unacked_index | tr -d ' \r')" = 0 ] || { echo "paperless: unacked_index non-zero or unreadable"; bad=1; }
       kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- celery --app paperless inspect active 2>&1 | tail -5 | grep -q -- '- empty -' || { echo "paperless: inspect active not empty"; bad=1; };;
    9) o=$(nc_occ_procs); [ "$o" = "occ_procs=0" ] || bad=1
       c=$(kubectl get jobs -n office -o jsonpath='{range .items[?(@.status.active)]}{.metadata.name}{"\n"}{end}') || { echo "nextcloud: kubectl get jobs failed (fail closed)"; bad=1; }
       printf '%s\n' "$c" | grep -q nextcloud && { echo "nextcloud: a Job is active"; bad=1; };;
    1|4|1b|5b) o="no drain gate for this step (no consumer state, an ephemeral pubsub store, or a config-only follow-up)";;
    *) echo "DRAIN_REFUSED_UNKNOWN_LEG [$leg]"; return 1;;
  esac
  echo "drain_gate leg $leg: $o"
  if [ "$bad" = 0 ]; then echo DRAIN_OK; else echo "DRAIN_WAIT (leg $leg)"; fi
  [ "$bad" = 0 ]
}

# ---- leg engine (section 3). One commit per leg; leg_run is ONE function whose every step `return 1`s.
index_unchanged() {   # the registry index for the 8.12.0 tag equals the one section 2 b recorded and fwd_proof proved. Fails closed (empty = refuse).
  local TOKEN NOW GI
  GI=$(cat /tmp/redis-fleet812-index 2>/dev/null); [ -n "$GI" ] || { echo "LEG_REFUSED_NO_PROVEN_INDEX (section 2 b not run in this window)"; return 1; }
  TOKEN=$(curl -s "https://auth.docker.io/token?service=registry.docker.io&scope=repository:library/redis:pull" | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])' 2>/dev/null)
  NOW=$(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -sI -K - -H "Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json" https://registry-1.docker.io/v2/library/redis/manifests/8.12.0-alpine | grep -i '^docker-content-digest' | tr -d '\r' | awk '{print $2}')
  [ -n "$NOW" ] && [ "$NOW" = "$GI" ] || { echo "LEG_REFUSED_INDEX_MOVED_SINCE_PROOF now=[$NOW] proven=[$GI] (re-run section 2 b and fwd_proof)"; return 1; }
}
leg_gate() {     # leg_gate <leg>: prints LEG_REFUSED_<reason> and returns 1 unless EVERY proof this leg depends on has a fresh, matching marker.
                 # A follow-up commit ("1b"/"5b", retries_restore) is config-only and exempt from this check (it has its own marker test).
  local leg=$1 n j
  leg_valid "$leg" || return 1
  case "$leg" in 1b|5b) return 0;; esac
  redis_prs_ok >/dev/null || { redis_prs_ok; return 1; }      # live, not a marker: a merge after section 2 must stop the next leg
  for n in pre-a pre-b pre-e pre-f2 g1; do proof_fresh $n || return 1; done
  # INTER-LEG GATE (ALL legs): leg N does not start until the section 4 verdict of EVERY earlier leg wrote its marker (proof.leg<j>-gate, written only on that leg's
  # PASS line). Legs 1 and 5 carry the durable-state verdicts (AOF_STATE_RESTORED / TA_STATE_RESTORED); legs 2-4 and 6-9 write LEG<N>_GATE_PASS (gate_leg<N>).
  if [ "$leg" != 1 ]; then
    for j in 1 2 3 4 5 6 7 8 9; do
      [ "$j" -lt "$leg" ] || continue
      proof_fresh leg$j-gate || { echo "LEG_REFUSED_PREVIOUS_LEG_NOT_PASSED (leg $j: run its section 4 gate to PASS before leg $leg)"; return 1; }
    done
  fi
  case "$leg" in
    1|5) grep -Eq '^sha256:[0-9a-f]{64}$' "$BK/redis-8.10.1.digest" 2>/dev/null || { echo LEG_REFUSED_NO_ROLLBACK_PIN_DIGEST; return 1; }
         proof_fresh pin || return 1                    # rec_pin wrote it only after pin_cached passed on EVERY node
         index_unchanged || return 1;; esac             # the tag still resolves to the index fwd_proof proved (a re-push after the proof would run untested bytes)
  case "$leg" in
    1) proof_fresh g3 && proof_matches g3 "$BK/redis-aof-pre.tar" && proof_fresh g4aof && proof_matches g4aof "$BK/redis-aof-pre.tar" || return 1;;
    5) proof_fresh g2 && proof_matches g2 "$BK/ta-pre.rdb" && proof_fresh g4rdb && proof_matches g4rdb "$BK/ta-pre.rdb" || return 1;;
    4) proof_fresh pre-j || return 1;;
    7) proof_fresh pre-sure || return 1;;
  esac
  return 0
}
leg_commit() {   # LOCAL commit only. needs LEG, FILE, SUBJ set; message file unique (shared worktree). Trailers are in the printf; the window agent substitutes its own trailer set if it differs.
  leg_valid "$LEG" || { echo "COMMIT_REFUSED (LEG unset or unknown): nothing committed"; return 1; }
  leg_gate "$LEG" || { echo "COMMIT_REFUSED (LEG_REFUSED_* above): nothing committed"; return 1; }       # the last line of defence: runs even if a block was pasted piecemeal
  LEG_MSG=$(mktemp /tmp/redis-fleet812-leg$LEG.XXXXXX)
  printf '%s\n\n%s\n\n%s\n%s\n' "$SUBJ" "Plan redis-fleet-8.12.0, leg $LEG." \
    "Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>" "Claude-Session: https://claude.ai/code/session_012bXdxrZGGHNy5e4RnF6seD" > "$LEG_MSG"
  git diff -- "$FILE"                  # must be exactly the diff shown for the leg
  git commit --only "$FILE" -F "$LEG_MSG" || { echo "COMMIT_FAILED: the leg edit is still UNCOMMITTED in the worktree. Undo it before anything else: git restore --source=HEAD --staged --worktree -- $FILE   (then fix the cause, usually a pre-commit hook rejection, and re-run the leg)"; return 1; }
  [ "$(git log -1 --format=%s)" = "$SUBJ" ] || { echo "SUBJECT_MISMATCH - amend before push"; return 1; }
  git show --stat HEAD                 # exactly one file
}
leg_push() {     # needs LEG (and LEG_MSG from leg_commit). Re-run the leg's drain gate AFTER the commit and the rebase, immediately before the push.
                 # LEG is `local` to leg_run: after LEG<N>_NOT_PUSHED the shell has none, so a bare `leg_push` REFUSES; run `LEG=<n> leg_push`.
  leg_valid "$LEG" || { echo "LEG_UNSET_REFUSED: nothing pushed; the commit stays LOCAL (run: LEG=N leg_push)"; return 1; }
  git pull --rebase --autostash -q origin main || { echo PULL_REBASE_FAILED; return 1; }
  leg_gate "$LEG" || { echo "PUSH_REFUSED (LEG_REFUSED_* above): the commit stays LOCAL"; return 1; }
  drain_gate "$LEG" || { echo "WAIT: NOT pushed; the commit stays LOCAL. Re-run: LEG=N leg_push (replace N with the leg id; LEG is not visible outside leg_run) when the gate reads DRAIN_OK. To abandon: confirm git log -1 --format=%s is YOUR subject, then: git reset --soft HEAD~1 && git restore --source=HEAD --staged --worktree -- $FILE"; return 1; }
  git push -q origin main && rm -f "$LEG_MSG"
}
wait_img() {   # wait_img <ns> deploy/<name> <expected spec image>   (zsh-safe: no variable named `path`)
  local ns=$1 obj=$2 want=$3 i got
  for i in $(seq 1 30); do
    got=$(kubectl get -n $ns $obj -o jsonpath='{.spec.template.spec.containers[0].image}')
    if [ "$got" = "$want" ]; then   # spec already matches: a failed rollout is FINAL (no 30x retry -> no ~95 min hang on a crash-looping durable leg)
      kubectl rollout status -n $ns $obj --timeout=180s || { echo "ROLLOUT_FAILED $obj"; return 1; }
      echo "ROLLED $obj"; return 0
    fi
    sleep 10
  done
  echo "NOT_ROLLED $obj (spec=$got)"; return 1
}
leg_run() {      # leg_run <leg> <ns> <deploy/obj> <want image> <edit-fn>; needs FILE and SUBJ. ONE function = one chain: every step `return 1`s, so nothing
                 # after a refusal/failure runs, and the caller's `if leg_run ...; then <follow-on>; else ...; fi` cannot reach the follow-on.
  local LEG=$1 ns=$2 obj=$3 want=$4 edit=$5
  leg_gate "$LEG" || { echo "LEG${LEG}_NOT_APPLIED (proof gate)"; return 1; }
  drain_gate "$LEG" || { echo "LEG${LEG}_NOT_APPLIED (drain gate)"; return 1; }
  [ -z "$(git status --porcelain -- "$FILE")" ] || { echo "LEG${LEG}_NOT_APPLIED (LEG_REFUSED_FILE_DIRTY: $FILE already has uncommitted changes; not mine to commit)"; return 1; }
  { "$edit" && [ -n "$(git status --porcelain -- "$FILE")" ]; } || { echo "LEG${LEG}_NOT_APPLIED (edit did not apply cleanly; inspect git diff -- $FILE, undo with git restore -- $FILE)"; return 1; }
  leg_commit || { echo "LEG${LEG}_NOT_APPLIED (commit refused or failed; nothing pushed)"; return 1; }
  leg_push || { echo "LEG${LEG}_NOT_PUSHED (local commit stays; re-run: LEG=${LEG} leg_push (alone), then wait_img)"; return 1; }
  wait_img "$ns" "$obj" "$want" || { echo "LEG${LEG}_PUSHED_NOT_ROLLED (pushed; the rollout did not reach $want)"; return 1; }
  echo "LEG${LEG}_APPLIED"
}

# ---- leg edits (section 3). Each needs FILE. Expected diffs are shown in the plan next to each leg.
leg1_edit() {
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE" &&
  # no Helm auto-rollback over a possibly-v17 base: zero the UPGRADE remediation retries in the SAME commit (restored to 3 by the follow-up commit after the leg gate; section 5 keeps 0)
  sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)3$/\10/' "$FILE" &&
  [ "$(grep -c '^      retries: 0$' "$FILE")" = 1 ] &&          # PASS: 1 (the install block keeps 3)
  [ "$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.12\.0-alpine$' "$FILE")" = 1 ]
}
leg2_edit() { sed -i '' 's/^\([[:space:]]*image:[[:space:]]*redis:\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"; }
leg3_edit() { sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.2-alpine$/\18.12.0-alpine/' "$FILE"; }
leg4_edit() {
  sed -i '' -e 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' \
            -e 's/ 8\.10\.1-alpine is$/ 8.12.0-alpine is/' "$FILE"
}
leg5_pin() {     # the pre-swap numbers section 4 leg 5 compares against; both files must exist and be non-empty
  cp "$BK/ta-pre.rdb.dbsize" /tmp/redis-fleet812-ta-pre && cp "$BK/ta-pre.rdb.sentinel" /tmp/redis-fleet812-ta-sentinel &&
  [ -s /tmp/redis-fleet812-ta-pre ] && [ -s /tmp/redis-fleet812-ta-sentinel ] &&
  cat /tmp/redis-fleet812-ta-pre /tmp/redis-fleet812-ta-sentinel         # [pre-swap dbsize incl. the sentinel; epoch]
}
leg5_edit() {
  sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE" &&
  # no Helm auto-rollback over a possibly-v17 dump: zero the UPGRADE remediation retries in the SAME commit (restored to 3 by the follow-up commit after the leg gate; section 5 keeps 0)
  sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)3$/\10/' "$FILE" &&
  [ "$(grep -c '^      retries: 0$' "$FILE")" = 1 ] &&          # PASS: 1 (the install block keeps 3)
  [ "$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.12\.0-alpine$' "$FILE")" = 1 ]
}
leg6_edit() { sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"; }
leg7_edit() { sed -i '' 's/^\([[:space:]]*tag:[[:space:]]*\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"; }
leg8_edit() { sed -i '' 's/^\([[:space:]]*image:[[:space:]]*redis:\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"; }
leg9_edit() { sed -i '' 's/^\([[:space:]]*image:[[:space:]]*redis:\)8\.10\.1-alpine$/\18.12.0-alpine/' "$FILE"; }
leg7_post() {    # only after LEG7_APPLIED. The schedule is now EMPTY (section 1.4); re-register it by restarting the worker ONCE, never while a job is busy.
  local i R=
  rm -f /tmp/redis-fleet812-sure-restarted
  v_floor office sure-redis || { echo "LEG7_POST_REFUSED (sure-redis is not the single 8.12.0 pod: do NOT restart the worker against the old redis)"; return 1; }
  # Record the empty schedule as an observation (positive control; not a STOP condition):
  kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r' | tee /tmp/redis-fleet812-sure-cron-empty    # expect 0 (record whatever it is)
  # The swap wiped the process hashes, so wait for the worker's heartbeat to re-register (<= ~60 s), then require busy_total=0:
  for i in $(seq 1 12); do
    R=$(kx office sure-redis sh -c 'B=0; for p in $(redis-cli smembers processes); do b=$(redis-cli hget "$p" busy); B=$((B+${b:-0})); done; echo "$(redis-cli scard processes) $B"')
    echo "t=$((i*5))s processes/busy_total=$R"; [ "${R%% *}" -ge 1 ] 2>/dev/null && [ "${R##* }" = 0 ] && { echo SIDEKIQ_IDLE; break; }; sleep 5
  done
  { [ "${R##* }" = 0 ] && [ "${R%% *}" -ge 1 ] 2>/dev/null; } || { echo "SIDEKIQ_BUSY_OR_UNSEEN: wait, re-run leg7_post; never restart a busy worker"; return 1; }
  # (The one imperative step: no GitOps way to order a restart AFTER another Deployment's rollout. maxSurge 0 - premise sure-worker-surge-zero.)
  kubectl rollout restart deploy/sure-worker -n office || return 1
  kubectl rollout status deploy/sure-worker -n office --timeout=300s || return 1
  date -u +%s > /tmp/redis-fleet812-sure-restarted && echo SURE_WORKER_RESTARTED
}

# ---- verification helpers (section 4)
v_floor() {   # v_floor <ns> <deploy> - selects pods by the Deployment's OWN selector (a name prefix would also catch redisinsight-*)
  local ns=$1 d=$2 sel
  sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
  kubectl get pod -n $ns -l "$sel" -o json | python3 -c '
import sys, json
ps = [p for p in json.load(sys.stdin)["items"]
      if p["status"].get("phase") == "Running" and not p["metadata"].get("deletionTimestamp")]
imgs = sorted({c["image"] for p in ps for c in p["status"].get("containerStatuses", [])})
print("PODS", len(ps), imgs)
ok = len(ps) == 1 and imgs == ["docker.io/library/redis:8.12.0-alpine"]
print("FLOOR_OK" if ok else "FLOOR_FAIL"); sys.exit(0 if ok else 1)' \
  && kx $ns $d redis-cli info server | grep -i '^redis_version'
}
hr_ready() { [ "$(kubectl get helmrelease -n $1 $2 -o jsonpath='{.status.conditions[?(@.type=="Ready")].status}' 2>/dev/null)" = True ]; }
durable_img() {   # durable_img <ns> <deploy>: the running pod's imageID is the digest section 2 b / fwd_proof proved (index or amd64). Prints what it read.
                  # REFUSES when WANT_INDEX or WANT_AMD64 is empty/unset: an empty case pattern would match every imageID.
  local ns=$1 d=$2 sel id GI
  [ -n "${WANT_INDEX:-}" ] && [ -n "${WANT_AMD64:-}" ] || { echo "DURABLE_IMG_REFUSED_WANT_UNSET (WANT_INDEX/WANT_AMD64 empty: re-source the helper file)"; return 1; }
  sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))') || return 1
  id=$(kubectl get pod -n $ns -l "$sel" -o jsonpath='{.items[0].status.containerStatuses[0].imageID}'); GI=$(cat /tmp/redis-fleet812-index 2>/dev/null)
  echo "imageID=$id"
  [ -n "$id" ] && { case "$id" in *"$WANT_INDEX"|*"$WANT_AMD64") return 0;; esac; [ -n "$GI" ] && case "$id" in *"$GI") return 0;; esac; return 1; }
}
durable_live() {  # durable_live <ns> <deploy>: the 8.12 pod is the ONLY Running pod (v_floor), runs the proven digest, and the HelmRelease is Ready. A pre-swap or failed-upgrade state fails all of it.
  v_floor $1 $2 >/dev/null && durable_img $1 $2 && hr_ready $1 $2
}
v_rt() { kx $1 $2 sh -c 'redis-cli -n 15 set __plan_verify ok EX 60 >/dev/null; redis-cli -n 15 get __plan_verify; redis-cli -n 15 del __plan_verify >/dev/null'; }
v_cons() {   # consumers NOT restarted (end of EVERY leg): CONSUMERS_UNCHANGED (rc 0) or CONSUMERS_CHANGED with the diff (rc 1). An empty/missing baseline fails closed.
  [ -s "${BASE:-}" ] || { echo "CONSUMERS_BASELINE_MISSING (BASE=[${BASE:-}]: window_setup / section 2 f2 not run)"; return 1; }
  cons_snap > /tmp/redis-fleet812-consumers-now.txt
  if diff "$BASE" /tmp/redis-fleet812-consumers-now.txt; then echo CONSUMERS_UNCHANGED; else echo CONSUMERS_CHANGED; return 1; fi
}
v_fleet() {
  local x ns d sel
  for x in databases/redis databases/superset-redis-official download/tube-archivist-redis media/immich-redis office/nextcloud-redis \
           office/paperless-redis office/sure-redis office/affine-redis ai/open-webui-redis; do
    ns=${x%/*}; d=${x#*/}
    sel=$(kubectl get deploy -n $ns $d -o json | python3 -c 'import sys,json; print(",".join(f"{k}={v}" for k,v in json.load(sys.stdin)["spec"]["selector"]["matchLabels"].items()))')
    kubectl get pod -n $ns -l "$sel" -o json | python3 -c '
import sys, json
for p in json.load(sys.stdin)["items"]:
    if p["metadata"].get("deletionTimestamp") or p["status"].get("phase") != "Running": continue
    for c in p["status"].get("containerStatuses", []): print(c["imageID"])'
  done | sort | uniq -c | tee /tmp/redis-fleet812-fleet.txt
  if [ "$(wc -l < /tmp/redis-fleet812-fleet.txt | tr -d ' ')" = 1 ] && grep -q "^ *9 docker.io/library/redis@sha256:" /tmp/redis-fleet812-fleet.txt; then echo FLEET_IMAGE_UNIFORM; else echo FLEET_IMAGE_SPLIT; fi
  if [ -s /tmp/redis-fleet812-index ] && grep -q "$(cat /tmp/redis-fleet812-index)" /tmp/redis-fleet812-fleet.txt; then echo FLEET_MATCHES_PRECHECK_INDEX; else echo FLEET_INDEX_DIFFERS_OR_UNRECORDED; fi
}
retries_restore() {   # retries_restore <1|5> <file> <label>   (explicit arguments: never a path list in a zsh scalar)
  local LEG=${1}b FILE=$2 SUBJ="chore(redis): $3 restore upgrade.remediation.retries 3 (plan redis-fleet-8.12.0 follow-up $1)"
  [ -s "$BK/proof.leg$1-gate.ok" ] || { echo "RETRIES_RESTORE_REFUSED_NO_LEG_GATE_MARKER (run section 4 leg $1 until its STATE_RESTORED line)"; return 1; }
  durable_live "${3%/*}" "${3#*/}" || { echo "RETRIES_RESTORE_REFUSED_NOT_LIVE_8_12 (the pod must run the proven 8.12.0 digest and the HelmRelease must be Ready: restoring retries 3 over a pending or failed upgrade re-opens the Helm rollback)"; return 1; }
  [ "$(grep -cE '^[[:space:]]*tag:[[:space:]]*8\.12\.0-alpine$' "$FILE")" = 1 ] || { echo "RETRIES_RESTORE_REFUSED_TAG_NOT_8_12_0 (a rolled-back file must keep retries 0)"; return 1; }
  [ -z "$(git status --porcelain -- "$FILE")" ] || { echo "RETRIES_RESTORE_REFUSED_FILE_DIRTY"; return 1; }
  sed -i '' '/^  upgrade:/,/^  values:/ s/^\([[:space:]]*retries:[[:space:]]*\)0$/\13/' "$FILE" &&
  [ "$(grep -c '^      retries: 3$' "$FILE")" = 2 ] || { echo "RETRIES_SHAPE_WRONG_STOP (want 2: install + upgrade; undo with git restore -- $FILE)"; return 1; }
  leg_commit && leg_push && echo "RETRIES_RESTORED $1" || { echo "RETRIES_RESTORE_NOT_DONE $1 (if the commit was refused or failed the edit is still in the worktree: git restore --source=HEAD --staged --worktree -- $FILE)"; return 1; }
}

# ---- per-leg section 4 gates for legs 2, 3, 4, 6, 7, 8, 9: BLOCKING. Each prints its evidence, then writes proof.leg<N>-gate ONLY on PASS; leg_gate refuses leg N+1
# (and every later leg) without it. Legs 1 and 5 keep their inline durable-state gates (AOF_STATE_RESTORED / TA_STATE_RESTORED) which write proof.leg1-gate / proof.leg5-gate.
# Attended legs (4, 8, 9) additionally need the operator to do the attended check and then run the gate as:  ATTEND_OK=1 gate_leg<N>   (without it: LEG<N>_ATTENDED_PENDING, no marker).
gate_verdict() {  # gate_verdict <leg> <ok 0|1>
  if [ "$2" = 1 ] && proof_mark "leg$1-gate" -; then echo "LEG$1_GATE_PASS"; return 0; fi
  proof_clear "leg$1-gate"; echo "LEG$1_GATE_FAIL (no marker written: leg_gate refuses every later leg until this passes)"; return 1
}
gate_leg2() {
  local ok=1 P C
  proof_clear leg2-gate
  v_floor databases superset-redis-official || ok=0
  [ "$(v_rt databases superset-redis-official | tr -d '\r')" = ok ] || { echo ROUNDTRIP_FAIL; ok=0; }
  P=$(kubectl exec -n databases deploy/superset-worker -c superset -- celery --app=superset.tasks.celery_app:app inspect ping 2>&1 | grep -c pong); echo "inspect_ping_pong=$P"
  [ "${P:-0}" -ge 1 ] || { echo "SUPERSET_WORKER_NO_PONG"; ok=0; }
  [ "$(kx databases superset-redis-official redis-cli exists _kombu.binding.celery | tr -d ' \r')" = 1 ] || { echo "SUPERSET_KOMBU_BINDING_MISSING"; ok=0; }
  C=$(kx databases superset-redis-official redis-cli info clients | tr -d '\r' | sed -n 's/^connected_clients://p'); echo "connected_clients=$C (want >= 8, baseline 16)"
  [ "${C:-0}" -ge 8 ] || { echo "SUPERSET_CLIENTS_LOW"; ok=0; }
  v_cons || ok=0
  gate_verdict 2 $ok
}
gate_leg3() {
  local ok=1 i W=0 K=0 PF
  proof_clear leg3-gate
  v_floor office affine-redis || ok=0
  [ "$(v_rt office affine-redis | tr -d '\r')" = ok ] || { echo ROUNDTRIP_FAIL; ok=0; }
  for i in $(seq 1 18); do
    W=$(kx office affine-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"' | tr -d ' \r')
    K=$(kx office affine-redis redis-cli -n 4 dbsize | tr -d ' \r')
    echo "t=$((i*10))s blocking_workers=$W db4_keys=$K"; [ "${W:-0}" -ge 6 ] && [ "${K:-0}" -ge 10 ] && { echo AFFINE_WORKERS_BACK; break; }; sleep 10
  done
  [ "${W:-0}" -ge 6 ] && [ "${K:-0}" -ge 10 ] || { echo "AFFINE_GATE_FAIL (workers 0 / db4_keys 0: kubectl rollout restart deploy/affine -n office ONCE, re-baseline cons_snap > BASE, re-run this gate)"; ok=0; }
  kubectl port-forward -n office svc/affine 13010:3010 >/dev/null 2>&1 & PF=$!; sleep 4
  curl -s http://127.0.0.1:13010/info | grep -q AFFiNE && echo AFFINE_INFO_OK || { echo AFFINE_INFO_FAIL; ok=0; }
  kill $PF 2>/dev/null
  v_cons || ok=0
  gate_verdict 3 $ok
}
gate_leg4() {    # ATTEND_OK=1 gate_leg4 after the attended chat check (sign in, open an existing chat: history renders; send one message to an Ollama model, get a streamed reply)
  local ok=1 i C S NOW OLD
  proof_clear leg4-gate
  v_floor ai open-webui-redis || ok=0
  [ "$(v_rt ai open-webui-redis | tr -d '\r')" = ok ] || { echo ROUNDTRIP_FAIL; ok=0; }
  kubectl exec -n ai open-webui-0 -c open-webui -- python3 -c "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8080/api/version').read())" | diff - /tmp/redis-fleet812-owui-version && echo OWUI_VERSION_UNCHANGED || { echo OWUI_VERSION_CHANGED_OR_DOWN; ok=0; }
  NOW=$(kubectl get pod -n ai open-webui-0 -o jsonpath='{.status.containerStatuses[0].restartCount}'); OLD=$(sed -n 's/.*restarts=//p' /tmp/redis-fleet812-owui0)
  echo "open-webui-0 restarts now=$NOW baseline=$OLD"
  [ -n "$NOW" ] && [ "$NOW" = "$OLD" ] && echo OWUI_APP_UNCHANGED || { echo "OWUI_APP_RESTARTED (a restart-count change is a FAIL; a recreated pod with an unchanged /api/version is recorded, not accepted silently)"; ok=0; }
  for i in $(seq 1 12); do
    C=$(kx ai open-webui-redis sh -c 'redis-cli client list | grep -c "addr=10\."' | tr -d ' \r')
    S=$(kx ai open-webui-redis sh -c 'redis-cli client list | grep -c "cmd=subscribe"' | tr -d ' \r')
    echo "t=$((i*10))s app_connections=$C subscribers=$S"; [ "${C:-0}" -ge 3 ] && [ "${S:-0}" -ge 2 ] && { echo OWUI_REATTACHED; break; }; sleep 10
  done
  [ "${C:-0}" -ge 3 ] && [ "${S:-0}" -ge 2 ] || { echo "OWUI_NOT_REATTACHED (kubectl rollout restart sts/open-webui -n ai once, image and DB unchanged, then re-run this gate)"; ok=0; }
  [ "${ATTEND_OK:-}" = 1 ] || { echo "LEG4_ATTENDED_PENDING (do the attended chat check, then re-run: ATTEND_OK=1 gate_leg4)"; ok=0; }
  v_cons || ok=0
  gate_verdict 4 $ok
}
gate_leg6() {
  local ok=1 i W=0 S=0 PF
  proof_clear leg6-gate
  v_floor media immich-redis || ok=0
  [ "$(v_rt media immich-redis | tr -d '\r')" = ok ] || { echo ROUNDTRIP_FAIL; ok=0; }
  for i in $(seq 1 18); do
    W=$(kx media immich-redis sh -c 'redis-cli client list | grep -c "cmd=bzpopmin"' | tr -d ' \r')
    S=$(kx media immich-redis sh -c 'redis-cli --scan --pattern "immich_bull:*:stalled-check" | wc -l' | tr -d ' \r')
    echo "t=$((i*10))s blocking_workers=$W stalled_check_keys=$S"; [ "${W:-0}" -ge 15 ] && [ "${S:-0}" -ge 10 ] && { echo IMMICH_WORKERS_BACK; break; }; sleep 10
  done
  [ "${W:-0}" -ge 15 ] && [ "${S:-0}" -ge 10 ] || { echo "IMMICH_GATE_FAIL (workers 0: kubectl rollout restart deploy/immich-server -n media ONCE, re-baseline, re-run this gate)"; ok=0; }
  kubectl port-forward -n media svc/immich-server 12283:2283 >/dev/null 2>&1 & PF=$!; sleep 4
  curl -s http://127.0.0.1:12283/api/server/ping | grep -q '"res":"pong"' && echo IMMICH_PING_OK || { echo IMMICH_PING_FAIL; ok=0; }
  kill $PF 2>/dev/null
  v_cons || ok=0
  gate_verdict 6 $ok
}
gate_leg7() {    # refuses to judge unless sure-redis is the new 8.12.0 pod AND leg7_post completed the worker restart (else the OLD redis' full schedule would pass trivially)
  local ok=1 i WANT EMPTY GOT= PF H
  proof_clear leg7-gate
  if v_floor office sure-redis && [ -s /tmp/redis-fleet812-sure-restarted ] && [ -s /tmp/redis-fleet812-sure-cron ]; then
    [ "$(v_rt office sure-redis | tr -d '\r')" = ok ] || { echo ROUNDTRIP_FAIL; ok=0; }
    WANT=$(cat /tmp/redis-fleet812-sure-cron); EMPTY=$(cat /tmp/redis-fleet812-sure-cron-empty 2>/dev/null)
    # sidekiq-cron writes the schedule at Sidekiq startup, AFTER the pod is Ready: poll up to 60 s instead of reading once.
    for i in $(seq 1 12); do
      GOT=$(kx office sure-redis redis-cli scard cron_jobs:default | tr -d ' \r'); echo "t=$((i*5))s cron_jobs:default=$GOT want=$WANT"
      [ "$GOT" = "$WANT" ] && break; sleep 5
    done
    echo "schedule before=$WANT after-swap=$EMPTY after-restart=$GOT"
    # EMPTY (after-swap) is an observation/positive control, NOT a gate: STOP only if the FINAL count differs from the baseline.
    if [ "$GOT" = "$WANT" ]; then echo SURE_SCHEDULE_RESTORED; else echo "SURE_SCHEDULE_FAIL (read smembers cron_jobs:default before proceeding; never pass silently)"; ok=0; fi
    [ "$(kx office sure-redis redis-cli scard processes | tr -d ' \r')" -ge 1 ] 2>/dev/null || { echo "SURE_NO_SIDEKIQ_HEARTBEAT"; ok=0; }
    [ "$(kx office sure-redis redis-cli exists cron_job:default:sync_all_accounts | tr -d ' \r')" = 1 ] || { echo "SURE_SYNC_JOB_NOT_SCHEDULED"; ok=0; }
    kubectl port-forward -n office svc/sure 18085:80 >/dev/null 2>&1 & PF=$!; sleep 5
    H=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:18085/up); echo "sure /up http=$H"; [ "$H" = 200 ] || { echo SURE_UP_FAIL; ok=0; }
    kill $PF 2>/dev/null
    v_cons || ok=0
  else
    echo "SURE_SCHEDULE_NOT_ASSESSED_STOP (sure-redis is not the 8.12.0 pod, or leg7_post never finished: the old redis still holds the schedule)"; ok=0
  fi
  gate_verdict 7 $ok
}
gate_leg8() {    # ATTEND_OK=1 gate_leg8 after the attended check (drop one test PDF into the consume path per docs/sops/paperless.md and confirm it becomes a document)
  local ok=1 P
  proof_clear leg8-gate
  v_floor office paperless-redis || ok=0
  [ "$(v_rt office paperless-redis | tr -d '\r')" = ok ] || { echo ROUNDTRIP_FAIL; ok=0; }
  P=$(kubectl exec -n office deploy/paperless-ngx -c paperless-ngx -- celery --app paperless inspect ping 2>&1 | grep -c pong); echo "inspect_ping_pong=$P"
  [ "${P:-0}" -ge 1 ] || { echo PAPERLESS_NO_PONG; ok=0; }
  [ "$(kx office paperless-redis redis-cli exists _kombu.binding.celery | tr -d ' \r')" = 1 ] || { echo PAPERLESS_KOMBU_BINDING_MISSING; ok=0; }
  [ "${ATTEND_OK:-}" = 1 ] || { echo "LEG8_ATTENDED_PENDING (consume one test PDF end to end, then re-run: ATTEND_OK=1 gate_leg8)"; ok=0; }
  v_cons || ok=0
  gate_verdict 8 $ok
}
gate_leg9() {    # ATTEND_OK=1 gate_leg9 after the attended sign-in (sign in, open one file). Takes up to ~9 min: it waits for the first nextcloud-cron Job after the swap (give the call a timeout >= 600000 ms).
  local ok=1 i SINCE NPIP C N D SESS PF G
  proof_clear leg9-gate
  v_floor office nextcloud-redis || ok=0
  [ "$(v_rt office nextcloud-redis | tr -d '\r')" = ok ] || { echo ROUNDTRIP_FAIL; ok=0; }
  # AUTH CONTROL pair: unauthenticated must be refused, authenticated must answer
  kx office nextcloud-redis sh -c 'env -u REDISCLI_AUTH redis-cli ping' | grep -q NOAUTH && echo NOAUTH_CONTROL_OK || { echo "NOAUTH_CONTROL_FAIL (server came up unauthenticated: STOP, section 5 leg 9)"; ok=0; }
  [ "$(kx office nextcloud-redis redis-cli ping | tr -d '\r')" = PONG ] && echo AUTH_PONG_OK || { echo "AUTH_PONG_FAIL (password mismatch with the Secret)"; ok=0; }
  SINCE=$(kubectl get pod -n office -l app=nextcloud-redis -o jsonpath='{.items[0].status.startTime}')
  NPIP=$(kubectl get pod -n office -l app=nextcloud-notify-push -o jsonpath='{.items[0].status.podIP}')
  echo "since=$SINCE notify-push-ip=$NPIP"; [ -n "$SINCE" ] && [ -n "$NPIP" ] || { echo "LEG9_SINCE_OR_NPIP_EMPTY"; ok=0; }
  C=0
  for i in $(seq 1 18); do
    C=$(kx office nextcloud-redis redis-cli client list | grep -c "addr=$NPIP:")
    echo "t=$((i*10))s notify_push_clients=$C"; [ "${C:-0}" -ge 1 ] && { echo NOTIFY_PUSH_CONNECTED; break; }; sleep 10
  done
  [ "${C:-0}" -ge 1 ] || { echo NOTIFY_PUSH_NOT_CONNECTED; ok=0; }
  G=$(kubectl logs -n office deploy/nextcloud-notify-push --since-time="$SINCE" | grep -ciE 'NOAUTH|WRONGPASS|AUTH failed|connection refused'); echo "notify-push auth/connection errors since swap=$G"
  [ "${G:-1}" = 0 ] || { echo NOTIFY_PUSH_ERRORS; ok=0; }
  kubectl port-forward -n office svc/nextcloud 18082:8080 >/dev/null 2>&1 & PF=$!; sleep 5
  curl -s http://127.0.0.1:18082/status.php | grep -q '"installed":true,"maintenance":false' && echo NEXTCLOUD_STATUS_OK || { echo NEXTCLOUD_STATUS_FAIL; ok=0; }
  kill $PF 2>/dev/null
  [ "$(kubectl get deploy -n office nextcloud-notify-push -o jsonpath='{.status.readyReplicas}')" = 1 ] || { echo NOTIFY_PUSH_NOT_READY; ok=0; }
  # CONTENTS: the first nextcloud-cron Job created after SINCE completes (compare creationTimestamps, ISO-8601 UTC strings compare lexically; <= 6 min)
  N=0
  for i in $(seq 1 36); do
    N=$(kubectl get jobs -n office -o json | SINCE="$SINCE" python3 -c '
import sys, json, os
j = [x for x in json.load(sys.stdin)["items"] if x["metadata"]["name"].startswith("nextcloud-cron-")
     and x["metadata"]["creationTimestamp"] > os.environ["SINCE"] and x["status"].get("succeeded") == 1]
print(len(j))')
    echo "t=$((i*10))s nextcloud-cron jobs succeeded after SINCE: $N"; [ "${N:-0}" -ge 1 ] && { echo NEXTCLOUD_CRON_OK; break; }; sleep 10
  done
  [ "${N:-0}" -ge 1 ] || { echo "NEXTCLOUD_CRON_FAIL (read kubectl get jobs -n office and the newest nextcloud-cron Job logs before acting)"; ok=0; }
  D=$(kx office nextcloud-redis redis-cli dbsize | tr -d ' \r'); echo "dbsize=$D (baseline 674; record it in the report)"
  if [ "${ATTEND_OK:-}" = 1 ]; then
    SESS=$(kx office nextcloud-redis sh -c 'redis-cli --scan --pattern "PHPREDIS_SESSION:*" | wc -l' | tr -d ' \r'); echo "PHPREDIS_SESSION keys after the attended sign-in=$SESS"
    [ "${SESS:-0}" -ge 1 ] || { echo "NEXTCLOUD_NOT_WRITING_SESSIONS (0 after a successful sign-in = Nextcloud is not writing to this redis)"; ok=0; }
  else echo "LEG9_ATTENDED_PENDING (sign in, open one file, then re-run: ATTEND_OK=1 gate_leg9)"; ok=0; fi
  v_cons || ok=0
  gate_verdict 9 $ok
}

# Sourcing restores the window state when window_setup already ran (T0 and the consumer baseline path); window_setup itself is NOT run here.
if [ -s /tmp/redis-fleet812-T0 ]; then T0=$(cat /tmp/redis-fleet812-T0); BASE=/tmp/redis-fleet812-consumers-$T0.txt; fi
