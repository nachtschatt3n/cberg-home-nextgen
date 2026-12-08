#!/bin/bash
# iterm-watchdog.sh -- launchd (StartInterval) watchdog for the two iTerm-API
# processes the cron path needs: the iterm2-harness (:6770) and the iTerm-side
# dispatcher keeper (iterm2-headless-dispatcher-keeper.py). 2026-12-08, plan
# back-to-green 1.3.
#
# Why this shape: an iTerm-API script spawned by launchd hangs silently on a
# one-time Automation consent click, so launchd must not run them itself. This
# watchdog only DECIDES; the processes are started through iTerm
# (`open -g -a iTerm respawn-iterm-api.command`), so they live in iTerm's own
# process tree and need no consent -- the route com.mathiasuhl.restore-iterm-sessions
# already uses unattended. Plain bash, runs from the internal-disk runtime
# (install-ops-runtime.sh); it never reads the code volume.
#
# Acts when:  the harness health URL fails HARNESS_FAILS_MAX polls in a row, or
#             no keeper holds the keeper lock, or the lock holder's heartbeat is
#             older than KEEPER_STALE_S (a hung keeper: TERM it first).
# Guards:     no action within BOOT_DELAY_S of boot; nothing while iTerm is not
#             running (com.cberg.headless-dispatcher relaunches iTerm); a
#             respawn-pending marker so a second open waits PENDING_TTL_S; at
#             most MAX_OPENS_PER_HOUR opens with doubling backoff, then a cap
#             state the exporter serves (cberg_iterm_watchdog_cap_hit). The
#             respawn script itself starts nothing that is already alive.
#             A lock holder that never wrote a heartbeat (keeper from before
#             2026-12-08) is left alone.
# State:      $STATE_DIR/state (key=value, read by headless-health-exporter.py)
# Test hooks: CBERG_WATCHDOG_DRY_RUN=1 decides and logs but opens/kills nothing;
#             CBERG_WATCHDOG_DIR, CBERG_KEEPER_LOCK, CBERG_KEEPER_HEARTBEAT,
#             CBERG_HARNESS_HEALTH_URL, CBERG_WATCHDOG_BOOT_DELAY_S override paths.
set -u

RUNTIME="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
BASE="$HOME/Library/Logs/cberg-headless"
STATE_DIR="${CBERG_WATCHDOG_DIR:-$BASE/watchdog}"
LOCK="${CBERG_KEEPER_LOCK:-$BASE/iterm-keeper.lock}"
HEARTBEAT="${CBERG_KEEPER_HEARTBEAT:-$BASE/iterm-keeper.heartbeat}"
HEALTH_URL="${CBERG_HARNESS_HEALTH_URL:-http://127.0.0.1:6770/api/v1/health}"
LOG="${CBERG_WATCHDOG_LOG:-$HOME/Library/Logs/cberg-iterm-watchdog.log}"
RESPAWN="$RUNTIME/respawn-iterm-api.command"
DRY="${CBERG_WATCHDOG_DRY_RUN:-0}"

HARNESS_FAILS_MAX=3
KEEPER_STALE_S=150          # keeper touches the heartbeat every 30 s
BOOT_DELAY_S="${CBERG_WATCHDOG_BOOT_DELAY_S:-300}"
PENDING_TTL_S=180
MAX_OPENS_PER_HOUR=3
BACKOFF_BASE_S=120          # gap after the 1st open 120 s, after the 2nd 240 s

mkdir -p "$STATE_DIR"
now="$(date +%s)"
log() { printf '%s iterm-watchdog: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >>"$LOG"; }

attempts_recent() {  # opens in the last hour, one epoch per line
    local f="$STATE_DIR/attempts" t
    [[ -f "$f" ]] || return 0
    while read -r t; do
        [[ "$t" =~ ^[0-9]+$ ]] && (( now - t < 3600 )) && echo "$t"
    done <"$f"
}

harness_fails="$(cat "$STATE_DIR/harness_fails" 2>/dev/null || echo 0)"
[[ "$harness_fails" =~ ^[0-9]+$ ]] || harness_fails=0
keeper_state="unknown"
cap_hit=0
action="none"

write_state() {
    local n
    n="$(attempts_recent | wc -l | tr -d ' ')"
    {
        echo "last_run=$now"
        echo "attempts_last_hour=$n"
        echo "cap_hit=$cap_hit"
        echo "harness_fails=$harness_fails"
        echo "keeper_state=$keeper_state"
        echo "action=$action"
    } >"$STATE_DIR/state.new" && mv -f "$STATE_DIR/state.new" "$STATE_DIR/state"
}

# lock_holder: prints the holder pid and returns 0 if some process holds the
# keeper's flock; returns 1 when the lock is free (or the file is missing).
lock_holder() {
    [[ -f "$LOCK" ]] || return 1
    /usr/bin/python3 - "$LOCK" <<'PY'
import fcntl, sys
try:
    fh = open(sys.argv[1], "r")
except OSError:
    sys.exit(1)
try:
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    print((fh.read().strip().splitlines() or ["?"])[0])
    sys.exit(0)
sys.exit(1)
PY
}

# 1. boot delay
boot="$(sysctl -n kern.boottime | sed -E 's/^[{] sec = ([0-9]+),.*/\1/')"
if [[ "$boot" =~ ^[0-9]+$ ]] && (( now - boot < BOOT_DELAY_S )); then
    action="boot-delay"; write_state; exit 0
fi

# 2. iTerm itself is com.cberg.headless-dispatcher's job
if [[ "$(ps -axo comm=)" != *"/iTerm.app/Contents/MacOS/iTerm2"* ]]; then
    action="iterm-not-running"; write_state; exit 0
fi

# 3. probes
code="$(curl -s -m 3 -o /dev/null -w '%{http_code}' "$HEALTH_URL" 2>/dev/null)"
if [[ "$code" == "200" ]]; then
    harness_fails=0
else
    harness_fails=$((harness_fails + 1))
fi
echo "$harness_fails" >"$STATE_DIR/harness_fails"

holder=""
if holder="$(lock_holder)"; then
    if [[ ! -f "$HEARTBEAT" ]]; then
        keeper_state="legacy-no-heartbeat"
    else
        age=$(( now - $(stat -f %m "$HEARTBEAT") ))
        if (( age > KEEPER_STALE_S )); then keeper_state="hung"; else keeper_state="ok"; fi
    fi
else
    keeper_state="absent"
fi

need=""
(( harness_fails >= HARNESS_FAILS_MAX )) && need="$need harness(fails=$harness_fails,http=$code)"
[[ "$keeper_state" == "absent" || "$keeper_state" == "hung" ]] && need="$need keeper($keeper_state)"
if [[ -z "$need" ]]; then
    rm -f "$STATE_DIR/respawn-pending"
    write_state; exit 0
fi

# 4. guards
if [[ -f "$STATE_DIR/respawn-pending" ]]; then
    p_age=$(( now - $(stat -f %m "$STATE_DIR/respawn-pending") ))
    if (( p_age < PENDING_TTL_S )); then
        action="pending"; log "need:$need -- respawn pending ${p_age}s, waiting"
        write_state; exit 0
    fi
    log "respawn-pending marker ${p_age}s old -- previous respawn did not clear it"
    rm -f "$STATE_DIR/respawn-pending"
fi
recent="$(attempts_recent)"
n=0; last=0
for t in $recent; do n=$((n + 1)); (( t > last )) && last=$t; done
if (( n >= MAX_OPENS_PER_HOUR )); then
    cap_hit=1; action="cap"
    log "need:$need -- cap reached ($n opens in the last hour); not opening"
    write_state; exit 0
fi
if (( n > 0 )); then
    gap=$(( BACKOFF_BASE_S * (1 << (n - 1)) ))
    if (( now - last < gap )); then
        action="backoff"; log "need:$need -- backoff, $(( gap - (now - last) ))s left"
        write_state; exit 0
    fi
fi

# 5. act
if [[ "$DRY" == "1" ]]; then
    action="dry-run"; log "DRY-RUN need:$need -- would terminate stale pids and open $RESPAWN"
    write_state; exit 0
fi
if [[ "$keeper_state" == "hung" && "$holder" =~ ^[0-9]+$ ]]; then
    cmd="$(ps -o command= -p "$holder" 2>/dev/null)"
    if [[ "$cmd" == *"headless-dispatcher-keeper"* ]]; then
        log "keeper pid=$holder heartbeat stale -- SIGTERM"
        kill -TERM "$holder" 2>/dev/null
    else
        log "lock holder pid=$holder is not a keeper ($cmd) -- not killing"
    fi
fi
if (( harness_fails >= HARNESS_FAILS_MAX )); then
    while read -r hp hcmd; do
        [[ "$hcmd" == *"iterm2-harness.py"* ]] || continue
        log "harness pid=$hp unhealthy for $harness_fails polls -- SIGTERM"
        kill -TERM "$hp" 2>/dev/null
    done < <(ps -axo pid=,command=)
fi
touch "$STATE_DIR/respawn-pending"
echo "$now" >>"$STATE_DIR/attempts"
attempts_recent >"$STATE_DIR/attempts.new"; mv -f "$STATE_DIR/attempts.new" "$STATE_DIR/attempts"
if /usr/bin/open -g -a iTerm "$RESPAWN"; then
    action="opened"; log "need:$need -- opened $RESPAWN (open $((n + 1)) this hour)"
else
    action="open-failed"; log "need:$need -- open FAILED rc=$?"
fi
write_state
exit 0
