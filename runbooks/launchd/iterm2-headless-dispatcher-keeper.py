#!/usr/bin/env python3
"""iTerm2 AutoLaunch script: keep runbooks/headless-dispatcher.py in an iTerm pane.

Why inside iTerm (2026-09-28): the OpenClaw pod reaches the dispatcher THROUGH
iTerm (iterm2-harness `resolve headless-dispatcher` by command line, `send` of
one HRUN line, `screen` polling), so the dispatcher must live in an iTerm
session with a real tty -- a plain launchd job would be invisible to the pod.
Creating that session from a launchd process needs Apple Events, which macOS
gates behind a per-binary Automation consent ("bash wants to control iTerm");
iTerm's `open file` path pops an "OK to run script?" modal instead. An iTerm
AutoLaunch script uses iTerm's own Python API: no consent, no modal, and it is
restarted by iTerm itself on every iTerm start.

The launchd side (runbooks/launchd/com.cberg.headless-dispatcher.plist) keeps
iTerm running after a reboot or quit; this script keeps the dispatcher running
inside it. Every POLL_S seconds: if no session's commandLine contains
`headless-dispatcher`, open a new window whose program is
start-headless-dispatcher.command. After a spawn it waits SPAWN_GRACE_S before
judging again (never a window storm), doubling up to BACKOFF_MAX_S while
spawns keep failing.

Supervision (2026-11-08): run by the LaunchAgent com.cberg.iterm-dispatcher-keeper
(KeepAlive) via run-iterm-api-script.sh, NOT by iTerm AutoLaunch -- AutoLaunch
only fires when iTerm starts and never restarts a dead script. If iTerm quits,
the API connection drops, this process exits and launchd restarts it once iTerm
is back. Install: docs/sops/maintenance-windows.md section 7.

Internal-disk runtime (2026-12-08): runbooks/launchd/install-ops-runtime.sh copies
this script and start-headless-dispatcher.command to ~/.local/share/cberg-ops,
because launchd-spawned interpreters may not read the external code volume (TCC).
The launcher is CBERG_DISPATCHER_LAUNCHER, else the .command next to this file's
real path (the runtime copy, or the repo copy via an AutoLaunch symlink). No
repo path is hard-coded here.
A second keeper WAITS on the lock instead of exiting, so a supervisor can start
one at any time without racing the live one. After every completed poll the
keeper touches a heartbeat file (CBERG_KEEPER_HEARTBEAT); the exporter serves
its age and com.cberg.iterm-watchdog respawns a keeper whose heartbeat is stale.
"""
import asyncio
import fcntl
import os
import time

import iterm2

LAUNCHER = os.environ.get("CBERG_DISPATCHER_LAUNCHER") or os.path.join(
    os.path.dirname(os.path.realpath(__file__)), "start-headless-dispatcher.command")
LOG = os.path.expanduser("~/Library/Logs/cberg-headless-keeper.log")
STATE_DIR = os.path.expanduser("~/Library/Logs/cberg-headless")
LOCK = os.environ.get("CBERG_KEEPER_LOCK") or os.path.join(STATE_DIR, "iterm-keeper.lock")
HEARTBEAT = os.environ.get("CBERG_KEEPER_HEARTBEAT") or os.path.join(STATE_DIR, "iterm-keeper.heartbeat")
LOCK_WAIT_S = 15
MARKER = "headless-dispatcher"
POLL_S = 30
SPAWN_GRACE_S = 60
BACKOFF_MAX_S = 900


def log(msg):
    # Never let a log failure kill the keeper: on 2026-11-03 a full disk made
    # the open()/write() raise OSError, which ended the script silently and
    # left the dispatcher unsupervised for 5 days. Losing a log line is fine.
    try:
        with open(LOG, "a") as f:
            f.write(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
                    + f" iterm-keeper: {msg}\n")
    except OSError:
        pass


def heartbeat():
    """Touch the heartbeat after a completed poll; never fatal (see log())."""
    try:
        with open(HEARTBEAT, "w") as f:
            f.write(f"{int(time.time())} pid={os.getpid()}\n")
    except OSError:
        pass


async def sleep_with_heartbeat(total):
    """Sleep in POLL_S chunks so a long backoff never reads as a hung keeper."""
    while total > 0:
        step = min(POLL_S, total)
        await asyncio.sleep(step)
        total -= step
        heartbeat()


async def dispatcher_session(app):
    for w in app.terminal_windows:
        for t in w.tabs:
            for s in t.sessions:
                try:
                    cmd = await s.async_get_variable("commandLine") or ""
                except Exception:  # noqa: BLE001
                    continue
                if MARKER in cmd and "--self-test" not in cmd \
                        and "keeper" not in cmd:
                    return s
    return None


async def main(connection):
    app = await iterm2.async_get_app(connection)
    log(f"start pid={os.getpid()} launcher={LAUNCHER}")
    backoff, last = SPAWN_GRACE_S, None
    while True:
        s = await dispatcher_session(app)
        heartbeat()
        if s is not None:
            if s.session_id != last:
                log(f"dispatcher present session={s.session_id}")
                last = s.session_id
            backoff = SPAWN_GRACE_S
            await asyncio.sleep(POLL_S)
            continue
        log(f"dispatcher absent (last session={last or 'none'}) -- opening a window")
        last = None
        try:
            w = await iterm2.Window.async_create(connection, command=LAUNCHER)
            log(f"spawned window={getattr(w, 'window_id', '?')}")
        except Exception as e:  # noqa: BLE001
            log(f"spawn FAILED: {type(e).__name__}: {e}")
        await sleep_with_heartbeat(backoff)
        if await dispatcher_session(app) is None:
            backoff = min(backoff * 2, BACKOFF_MAX_S)
            log(f"still absent after spawn; next grace {backoff}s")


def single_instance():
    """Wait until no other keeper holds the lock. Two keepers each see "absent"
    in the same poll and open two dispatchers (happened in the 2026-09-28
    install test: the AutoLaunch copy plus a `launch API script` copy).
    The loser used to exit; since 2026-12-08 it waits, so whichever copy a
    supervisor starts takes over the moment the live one dies. The file is
    opened without truncation so a waiter never wipes the holder's pid."""
    os.makedirs(os.path.dirname(LOCK), exist_ok=True)
    fh = open(LOCK, "a+")
    waiting = False
    while True:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if not waiting:
                log(f"another keeper holds {LOCK}; pid={os.getpid()} waiting")
                waiting = True
            time.sleep(LOCK_WAIT_S)
    if waiting:
        log(f"lock acquired after wait; pid={os.getpid()}")
    fh.seek(0)
    fh.truncate()
    fh.write(f"{os.getpid()}\n")
    fh.flush()
    return fh  # keep the fd (and the lock) for the process lifetime


_LOCK_FH = single_instance()
iterm2.run_forever(main)
