#!/bin/bash
# respawn-iterm-api.command -- opened IN iTerm by iterm-watchdog.sh
# (`open -g -a iTerm <runtime>/respawn-iterm-api.command`, 2026-12-08), so the
# iTerm-API scripts it starts run in iTerm's own process tree: their cookie
# request is iTerm talking to itself, which needs no Automation consent (a
# launchd-spawned copy hangs on that click). Same route as
# com.mathiasuhl.restore-iterm-sessions.
#
# Starts only what is missing, then exits:
#   * the iterm2-harness, unless 127.0.0.1:6770/api/v1/health answers 200;
#   * the dispatcher keeper, unless someone holds its lock.
# Each is started in its own session (setsid via python) with output to the
# logs, so closing this window does not take it down. Runs from the runtime copy
# (install-ops-runtime.sh); never reads the code volume.
set -u
printf '\033]1;cberg-respawn\007'
RUNTIME="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
BASE="$HOME/Library/Logs/cberg-headless"
STATE_DIR="${CBERG_WATCHDOG_DIR:-$BASE/watchdog}"
LOCK="${CBERG_KEEPER_LOCK:-$BASE/iterm-keeper.lock}"
HEALTH_URL="${CBERG_HARNESS_HEALTH_URL:-http://127.0.0.1:6770/api/v1/health}"
HARNESS="${CBERG_HARNESS_SCRIPT:-/opt/homebrew/opt/iterm2-harness/iterm2-harness.py}"
LOG="$HOME/Library/Logs/cberg-iterm-watchdog.log"
mkdir -p "$STATE_DIR" "$BASE"
log() { printf '%s respawn: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >>"$LOG"; }

detached() {  # detached <logfile> <cmd...>: new session, no tty, survives the window
    local out="$1"; shift
    /usr/bin/python3 -c 'import os, sys
os.setsid()
fd = os.open(sys.argv[1], os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o644)
os.dup2(fd, 1); os.dup2(fd, 2)
os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
os.execvp(sys.argv[2], sys.argv[2:])' "$out" "$@" &
    disown
}

lock_held() {
    [[ -f "$LOCK" ]] || return 1
    /usr/bin/python3 -c 'import fcntl, sys
fh = open(sys.argv[1])
try:
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
except OSError:
    sys.exit(0)
sys.exit(1)' "$LOCK"
}

log "start pid=$$"
if [[ "$(curl -s -m 3 -o /dev/null -w '%{http_code}' "$HEALTH_URL")" == "200" ]]; then
    log "harness answers -- not starting one"
else
    log "harness not answering -- starting $HARNESS"
    detached "$HOME/Library/Logs/cberg-iterm2-harness.log" \
        /bin/bash "$RUNTIME/run-iterm-api-script.sh" "$HARNESS"
fi
if lock_held; then
    log "keeper lock held -- not starting a keeper"
else
    log "keeper lock free -- starting $RUNTIME/iterm2-headless-dispatcher-keeper.py"
    CBERG_DISPATCHER_LAUNCHER="$RUNTIME/start-headless-dispatcher.command" \
        detached "$HOME/Library/Logs/cberg-headless-keeper.log" \
        /bin/bash "$RUNTIME/run-iterm-api-script.sh" "$RUNTIME/iterm2-headless-dispatcher-keeper.py"
fi
rm -f "$STATE_DIR/respawn-pending"
log "done"
exit 0
