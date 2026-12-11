#!/usr/bin/env python3
"""camofox-mcp.py -- give a Claude Code session on the Mac a SAFE handle on the
shared in-cluster camofox-browser (ai/camofox-browser, REST :9377).

WHY A GUARD AND NOT JUST THE ADAPTER (2026-12-11)
The camofox server has ONE shared bearer key and treats `userId` as a string
the caller asserts. Whoever holds the key can drive, read or wipe any other
userId -- including the OpenClaw family agents' persisted logins -- and one
Firefox serves everybody, so a heavy caller restarts the browser for all
(measured 2026-11-27: 6 parallel tabs -> 3570 MB -> RSS restart, every
session dropped). The server also keys its failure recovery per userId: 3
failed navigations destroy EVERY tab of that userId. Rules written into a
prompt are not a control, so this script enforces them in code between the
official MCP adapter and the server:

  Claude Code --stdio--> camofox-browser-mcp (node, official adapter)
                 --HTTP 127.0.0.1, per-launch token--> guard (this file)
                 --kubectl port-forward, real key injected--> camofox :9377

The guard
  * gives every Claude Code session its OWN userId (ephemeral
    `claude-s<pid>-<n>`, profile deleted on exit), so sessions never share
    tabs, cookies, the per-user tab budget or the per-user failure recovery.
    A persistent named profile (`CAMOFOX_USER_ID=claude-<name>`, for sites a
    human logged in over noVNC) is held EXCLUSIVELY by one session at a time;
  * pins userId and sessionKey and rejects anything else (OpenClaw agent ids
    are unreachable: every id must start with `claude-`);
  * lets at most 2 Mac sessions browse at the same time (OS file locks
    shared by every guard on this Mac), so the family agents keep at least 3
    of the server's 5 session slots;
  * allows only the tab-level routes the adapter uses and blocks every
    session, cookie, storage and admin route;
  * caps open tabs per session (default 2) -- re-counted after EVERY action,
    because popups (target=_blank, window.open) are added server-side with
    no limit -- and refuses a new tab while the pod's memory is high;
  * never repeats a request that may already have run (a dropped connection
    after a click is reported, not retried);
  * holds the real CAMOFOX_ACCESS_KEY only in its own memory (read lazily
    from the live Secret), never in the adapter's env or ~/.claude.json;
  * opens the port-forward lazily under a watchdog (dies with this process,
    even on SIGKILL), drops it after 10 idle minutes, and closes the session
    on exit so the slot frees at once.

Usage
  camofox-mcp.py install   # one-time: npm ci the pinned adapter
  camofox-mcp.py check     # doctor: forward + key + /health, prints status
  camofox-mcp.py serve     # MCP stdio server (what Claude Code runs)

Register (user scope, every Claude Code session on this Mac):
  claude mcp add --scope user camofox -- /usr/bin/python3 \
      /Volumes/MacOffload/code/cberg-home-nextgen/runbooks/camofox-mcp.py serve

SOP: docs/sops/camofox-browser.md. Tests: runbooks/tests/test-camofox-mcp.py.
Stdlib only, Python 3.9+ (runs under /usr/bin/python3 so a mise shim's cwd
cannot break MCP startup). NEVER print the key; stdout belongs to MCP.
"""
from __future__ import annotations

import base64
import fcntl
import http.client
import json
import os
import re
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import parse_qs, quote, urlencode, urlsplit

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADAPTER_SRC = os.path.join(REPO, "runbooks", "camofox-mcp")  # package.json + lock
INSTALL_DIR = os.path.expanduser("~/.local/share/camofox-mcp")
ADAPTER_BIN = os.path.join(INSTALL_DIR, "node_modules", "@askjo", "camofox-browser-mcp", "server.mjs")
STATE_DIR = os.path.expanduser("~/.local/state/camofox-mcp")   # slot lock files
MISE_SHIMS = os.path.expanduser("~/.local/share/mise/shims")

NAMESPACE = "ai"
SERVICE = "svc/camofox-browser"
SECRET = "camofox-browser"
REMOTE_PORT = 9377

USER_ID_RE = re.compile(r"^claude-[a-z0-9][a-z0-9-]{0,39}$")
SESSION_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")
TAB_ID_RE = re.compile(r"^[A-Za-z0-9-]{8,64}$")

# Tab-scoped actions the official adapter issues (mcp/lib/tool-contracts.mjs,
# v1.19.0). Anything not listed is refused.
TAB_POST_ACTIONS = {
    "navigate", "click", "type", "scroll", "press", "select", "wait",
    "viewport", "back", "forward", "refresh", "activate", "mouse-wheel",
    "drag", "extract", "evaluate", "init-script", "upload",
}
TAB_GET_ACTIONS = {"snapshot", "screenshot", "ax", "actionables", "links", "images"}

DEFAULT_MAX_TABS = 2
DEFAULT_MAX_MAC_SESSIONS = 2     # concurrent browsing Mac sessions (server has 5 slots in total)
DEFAULT_MEM_LIMIT_MB = 2200      # pod-wide cgroup usage; RSS restart fires at 2600
IDLE_FORWARD_S = 600
IDLE_SLOT_S = 420                # server reaps idle tabs after ~6 min; then the slot is free
UPSTREAM_TIMEOUT_S = 330         # evaluate may run up to 300 s
CLEANUP_TIMEOUT_S = 5


def log(msg: str) -> None:
    """stderr only: stdout is the MCP JSON-RPC channel."""
    sys.stderr.write("[camofox-guard] %s\n" % msg)
    sys.stderr.flush()


class GuardError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


class _ConnectFailed(Exception):
    """The TCP connect failed: the request was certainly never sent."""


# --------------------------------------------------------------------------
# Upstream: kubectl port-forward + key, lazily, re-dialled on failure.
# --------------------------------------------------------------------------
def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _kubectl() -> str:
    cand = os.path.join(MISE_SHIMS, "kubectl")
    return cand if os.path.exists(cand) else (shutil.which("kubectl") or "kubectl")


# The forward runs under this sh watchdog, which kills it within 5 s of the
# guard dying, even by SIGKILL (no Python cleanup runs then). sweep-run.py
# records 108 orphaned port-forwards from the time a forward outlived its owner.
_WATCHDOG = r'''
"$1" -n "$2" port-forward "$3" "$4" --address 127.0.0.1 </dev/null &
pf=$!
trap 'kill $pf 2>/dev/null; exit 0' TERM INT HUP
while kill -0 "$5" 2>/dev/null && kill -0 "$pf" 2>/dev/null; do sleep 5; done
kill "$pf" 2>/dev/null
'''


def _kube_env() -> Dict[str, str]:
    env = dict(os.environ)
    env.setdefault("KUBECONFIG", os.path.join(REPO, "kubeconfig"))
    env["MISE_LOG_LEVEL"] = "error"
    env["PATH"] = MISE_SHIMS + os.pathsep + env.get("PATH", "")
    return env


class KubeUpstream:
    """Owns the port-forward and the access key. Thread-safe."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._port = 0
        self._key: Optional[str] = None
        self._suspect = False
        self.last_used = time.monotonic()

    # -- key ---------------------------------------------------------------
    def key(self, refresh: bool = False) -> str:
        with self._lock:
            if self._key is None or refresh:
                out = subprocess.run(
                    [_kubectl(), "-n", NAMESPACE, "get", "secret", SECRET,
                     "-o", "jsonpath={.data.CAMOFOX_ACCESS_KEY}"],
                    cwd=REPO, env=_kube_env(), stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=30,
                )
                if out.returncode != 0 or not out.stdout.strip():
                    raise GuardError(502, "key_unavailable",
                                     "camofox guard could not read the access key from the live Secret "
                                     "(is kubectl reachable from this Mac?)")
                self._key = base64.b64decode(out.stdout.strip()).decode().strip()
            return self._key

    # -- forward -----------------------------------------------------------
    def _alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self) -> None:
        self._stop_locked()
        port = _free_port()
        proc = subprocess.Popen(
            ["/bin/sh", "-c", _WATCHDOG, "camofox-forward", _kubectl(), NAMESPACE, SERVICE,
             "%d:%d" % (port, REMOTE_PORT), str(os.getpid())],
            cwd=REPO, env=_kube_env(), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True,
        )
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                break
            try:
                # ANY HTTP answer proves the tunnel works. /health returns 503
                # while the server recovers; that is the server's answer to give.
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                c.request("GET", "/health")
                c.getresponse().read()
                c.close()
                self._proc, self._port, self._suspect = proc, port, False
                log("port-forward up on 127.0.0.1:%d" % port)
                return
            except (OSError, http.client.HTTPException):
                pass
            time.sleep(0.3)
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except OSError:
            pass
        raise GuardError(502, "forward_failed",
                         "camofox guard could not open a port-forward to ai/camofox-browser")

    def _stop_locked(self) -> None:
        if self._proc is not None:
            try:
                os.killpg(self._proc.pid, signal.SIGTERM)
            except OSError:
                pass
            try:
                self._proc.wait(timeout=5)
            except Exception:
                pass
        self._proc, self._port = None, 0

    def base(self, redial: bool = False, start: bool = True) -> Optional[Tuple[str, int]]:
        with self._lock:
            self.last_used = time.monotonic()
            if redial or self._suspect or not self._alive():
                if not start:
                    return None
                self._start()
            return "127.0.0.1", self._port

    def mark_suspect(self) -> None:
        with self._lock:
            self._suspect = True

    def is_up(self) -> bool:
        with self._lock:
            return self._alive()

    def stop(self) -> None:
        with self._lock:
            self._stop_locked()

    def stop_if_idle(self, idle_s: float) -> None:
        with self._lock:
            if self._alive() and time.monotonic() - self.last_used > idle_s:
                log("port-forward idle %ds, closing" % int(idle_s))
                self._stop_locked()


class StaticUpstream:
    """Test double: a fixed host/port and key, no kubectl."""

    def __init__(self, host: str, port: int, key: str) -> None:
        self.host, self.port, self._key = host, port, key
        self.last_used = time.monotonic()

    def key(self, refresh: bool = False) -> str:
        return self._key

    def base(self, redial: bool = False, start: bool = True) -> Optional[Tuple[str, int]]:
        self.last_used = time.monotonic()
        return self.host, self.port

    def mark_suspect(self) -> None:
        pass

    def is_up(self) -> bool:
        return True

    def stop(self) -> None:
        pass

    def stop_if_idle(self, idle_s: float) -> None:
        pass


# --------------------------------------------------------------------------
# Mac-wide concurrency: flock'd slot files shared by every guard process.
# A lock dies with its process (even SIGKILL), so a slot can never leak.
# --------------------------------------------------------------------------
class SlotPool:
    def __init__(self, state_dir: str, slots: int, named_user: Optional[str]) -> None:
        self.dir = state_dir
        self.slots = slots
        self.named_user = named_user
        self._fds: List[int] = []
        self._lock = threading.Lock()

    def held(self) -> bool:
        with self._lock:
            return bool(self._fds)

    def _try(self, name: str) -> Optional[int]:
        fd = os.open(os.path.join(self.dir, name), os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            os.close(fd)
            return None

    def acquire(self) -> None:
        with self._lock:
            if self._fds:
                return
            os.makedirs(self.dir, exist_ok=True)
            fds: List[int] = []
            if self.named_user:
                fd = self._try("profile-%s.lock" % self.named_user)
                if fd is None:
                    raise GuardError(409, "profile_in_use",
                                     "camofox guard: profile %r is in use by another Claude Code session "
                                     "on this Mac. Wait for it to finish, or use the default "
                                     "per-session profile." % self.named_user)
                fds.append(fd)
            for i in range(self.slots):
                fd = self._try("slot-%d.lock" % i)
                if fd is not None:
                    fds.append(fd)
                    self._fds = fds
                    return
            for fd in fds:
                os.close(fd)
            raise GuardError(503, "mac_sessions_busy",
                             "camofox guard: %d other Claude Code sessions on this Mac are already "
                             "browsing (limit %d, so the family agents keep their slots). "
                             "Retry in a minute." % (self.slots, self.slots))

    def release(self) -> None:
        with self._lock:
            for fd in self._fds:
                try:
                    os.close(fd)     # closing the fd drops the flock
                except OSError:
                    pass
            self._fds = []


# --------------------------------------------------------------------------
# Guard policy
# --------------------------------------------------------------------------
class Guard:
    def __init__(self, upstream: Any, user_id: str, session_key: str, local_token: str,
                 max_tabs: int = DEFAULT_MAX_TABS, mem_limit_mb: int = DEFAULT_MEM_LIMIT_MB,
                 ephemeral: bool = True, slots: Optional[SlotPool] = None) -> None:
        if not USER_ID_RE.match(user_id):
            raise ValueError("CAMOFOX_USER_ID must match %s (got %r)" % (USER_ID_RE.pattern, user_id))
        if not SESSION_KEY_RE.match(session_key):
            raise ValueError("CAMOFOX_SESSION_KEY must match %s" % SESSION_KEY_RE.pattern)
        self.up = upstream
        self.user_id = user_id
        self.session_key = session_key
        self.local_token = local_token
        self.max_tabs = max_tabs
        self.mem_limit_mb = mem_limit_mb
        self.ephemeral = ephemeral
        self.slots = slots
        self.own_tabs: Set[str] = set()
        self.last_request = time.monotonic()
        self.used = False                # a tab was ever created: cleanup needed on exit
        self._tabs_lock = threading.Lock()
        self._create_lock = threading.Lock()

    # -- upstream I/O --------------------------------------------------------
    def _raw(self, method: str, path: str, body: Optional[bytes], redial: bool = False,
             key_refresh: bool = False, timeout: float = UPSTREAM_TIMEOUT_S,
             start: bool = True) -> Tuple[int, str, bytes]:
        hp = self.up.base(redial=redial, start=start)
        if hp is None:
            raise _ConnectFailed("forward down")
        headers = {"Authorization": "Bearer " + self.up.key(refresh=key_refresh)}
        if body is not None:
            headers["Content-Type"] = "application/json"
        c = http.client.HTTPConnection(hp[0], hp[1], timeout=timeout)
        try:
            try:
                c.connect()
            except OSError as e:
                raise _ConnectFailed(str(e))
            c.request(method, path, body=body, headers=headers)
            r = c.getresponse()
            data = r.read()
            return r.status, r.getheader("Content-Type", "application/json"), data
        finally:
            c.close()

    def upstream(self, method: str, path: str, body: Optional[bytes] = None) -> Tuple[int, str, bytes]:
        try:
            status, ctype, data = self._raw(method, path, body)
        except _ConnectFailed:
            # Never reached the server: safe to re-dial and send once more.
            log("connect failed, re-dialling port-forward")
            status, ctype, data = self._raw(method, path, body, redial=True)
        except (OSError, http.client.HTTPException) as e:
            # Sent, then the connection broke. A GET is safe to repeat; a POST
            # (click, type, evaluate, new tab) may already have run.
            self.up.mark_suspect()
            if method == "GET":
                status, ctype, data = self._raw(method, path, body, redial=True)
            else:
                raise GuardError(502, "upstream_dropped",
                                 "camofox guard: the connection dropped after the request was sent "
                                 "(%s). It MAY have run. Take a snapshot before repeating it."
                                 % type(e).__name__)
        if status == 401:
            # Key rotated since we cached it; a 401 means nothing ran.
            status, ctype, data = self._raw(method, path, body, key_refresh=True)
        return status, ctype, data

    def _json(self, method: str, path: str) -> Any:
        status, _, data = self.upstream(method, path)
        if status >= 300:
            raise GuardError(502, "upstream_error", "camofox %s %s -> %d" % (method, path, status))
        return json.loads(data.decode() or "null")

    # -- helpers -------------------------------------------------------------
    def _session_tabs(self) -> List[str]:
        """Tab ids the server lists for our userId AND our sessionKey, in server order."""
        data = self._json("GET", "/tabs?userId=" + quote(self.user_id))
        tabs = (data or {}).get("tabs") or []
        return [t.get("tabId") for t in tabs
                if t.get("listItemId") == self.session_key and t.get("tabId")]

    def _owns(self, tab_id: str) -> bool:
        with self._tabs_lock:
            if tab_id in self.own_tabs:
                return True
        # Popups opened by our pages land in our sessionKey group server-side.
        live = set(self._session_tabs())
        with self._tabs_lock:
            self.own_tabs |= live
            return tab_id in self.own_tabs

    def _check_user(self, value: Any) -> None:
        if value != self.user_id:
            raise GuardError(403, "user_pinned",
                             "camofox guard: this session may only use userId %r (got %r). "
                             "Never act as another agent." % (self.user_id, value))

    def _memory_ok(self) -> None:
        try:
            h = self._json("GET", "/health")
        except GuardError:
            return  # the server will answer for itself
        cg = ((h or {}).get("memory") or {}).get("cgroup") or {}
        used = cg.get("usedMb")
        if isinstance(used, (int, float)) and used >= self.mem_limit_mb:
            raise GuardError(503, "memory_high",
                             "camofox guard: the shared browser is using %d MB (guard limit %d MB). "
                             "Close your tabs and retry in a minute; do not open more."
                             % (used, self.mem_limit_mb))

    def _close_tab(self, tab_id: str, timeout: float = UPSTREAM_TIMEOUT_S, start: bool = True) -> bool:
        st, _, _ = self._raw("DELETE", "/tabs/%s?userId=%s" % (quote(tab_id, safe=""), quote(self.user_id)),
                             None, timeout=timeout, start=start)
        with self._tabs_lock:
            self.own_tabs.discard(tab_id)
        return st < 300

    def _enforce_cap(self, before: Set[str], acted: str) -> List[str]:
        """Popups (target=_blank, window.open) join our group server-side with
        no limit. After every action, close surplus tabs: newest popups first,
        never the tab just acted on."""
        live = self._session_tabs()
        if len(live) <= self.max_tabs:
            with self._tabs_lock:
                self.own_tabs = set(live)
            return []
        new = [t for t in reversed(live) if t not in before and t != acted]
        old = [t for t in reversed(live) if t in before and t != acted]
        closed: List[str] = []
        for t in new + old:
            if len(live) - len(closed) <= self.max_tabs:
                break
            try:
                if self._close_tab(t):
                    closed.append(t)
            except Exception:
                pass
        with self._tabs_lock:
            self.own_tabs = set(live) - set(closed)
        log("closed %d surplus tab(s) (popups over the cap)" % len(closed))
        return closed

    @staticmethod
    def _annotate(ctype: str, data: bytes, closed: List[str], max_tabs: int) -> bytes:
        if not closed or not ctype.startswith("application/json"):
            return data
        try:
            doc = json.loads(data.decode() or "null")
        except ValueError:
            return data
        if isinstance(doc, dict):
            doc["guardNote"] = ("camofox guard closed %d popup/extra tab(s) to stay within %d tabs: %s"
                                % (len(closed), max_tabs, ", ".join(closed)))
            return json.dumps(doc).encode()
        return data

    def _create_tab(self, payload: Dict[str, Any]) -> Tuple[int, str, bytes]:
        live = self._session_tabs()
        with self._tabs_lock:
            self.own_tabs = set(live)   # drop tabs the server reaped or recycled
        if len(live) >= self.max_tabs:
            raise GuardError(429, "tab_cap",
                             "camofox guard: %d of %d tabs already open in this session. "
                             "Close one (camofox_close_tab) before opening another."
                             % (len(live), self.max_tabs))
        self._memory_ok()
        # Forward ONLY the fields the adapter sends: no `trace` or other server
        # options that could reach beyond this session.
        clean: Dict[str, Any] = {"userId": self.user_id, "sessionKey": self.session_key}
        if isinstance(payload.get("url"), str):
            clean["url"] = payload["url"]
        status, ctype, data = self.upstream("POST", "/tabs", json.dumps(clean).encode())
        if status < 300:
            self.used = True
            try:
                tid = json.loads(data.decode()).get("tabId")
            except ValueError:
                tid = None
            if tid:
                with self._tabs_lock:
                    self.own_tabs.add(tid)
        return status, ctype, data

    # -- the policy ------------------------------------------------------------
    def handle(self, method: str, raw_path: str, body: bytes, auth: str) -> Tuple[int, str, bytes]:
        if not secrets.compare_digest(auth or "", "Bearer " + self.local_token):
            raise GuardError(401, "local_token", "camofox guard: bad local token")
        self.last_request = time.monotonic()
        parts = urlsplit(raw_path)
        path, query = parts.path, parse_qs(parts.query)
        segs = [s for s in path.split("/") if s]
        payload: Dict[str, Any] = {}
        if body:
            try:
                payload = json.loads(body.decode())
            except ValueError:
                raise GuardError(400, "bad_json", "camofox guard: request body is not JSON")
            if not isinstance(payload, dict):
                raise GuardError(400, "bad_json", "camofox guard: request body must be an object")
        q_user = (query.get("userId") or [None])[0]

        # GET /health
        if method == "GET" and segs == ["health"]:
            return self.upstream("GET", "/health")

        # GET /tabs?userId= -> only this session's tabs
        if method == "GET" and segs == ["tabs"]:
            self._check_user(q_user)
            status, ctype, data = self.upstream("GET", "/tabs?userId=" + quote(self.user_id))
            if status == 200:
                doc = json.loads(data.decode() or "{}")
                doc["tabs"] = [t for t in (doc.get("tabs") or []) if t.get("listItemId") == self.session_key]
                with self._tabs_lock:
                    self.own_tabs |= {t["tabId"] for t in doc["tabs"] if t.get("tabId")}
                data = json.dumps(doc).encode()
            return status, ctype, data

        # POST /tabs -> Mac slot + tab cap + memory gate
        if method == "POST" and segs == ["tabs"]:
            self._check_user(payload.get("userId"))
            sk = payload.get("sessionKey", payload.get("listItemId"))
            if sk != self.session_key:
                raise GuardError(403, "session_pinned",
                                 "camofox guard: sessionKey is fixed to %r for this session" % self.session_key)
            with self._create_lock:
                if self.slots is not None:
                    self.slots.acquire()
                ok = False
                try:
                    status, ctype, data = self._create_tab(payload)
                    ok = status < 300
                    return status, ctype, data
                finally:
                    # Do not sit on a Mac browsing slot with nothing open.
                    with self._tabs_lock:
                        empty = not self.own_tabs
                    if not ok and empty and self.slots is not None:
                        self.slots.release()

        # /tabs/<id>[/...]
        if len(segs) >= 2 and segs[0] == "tabs" and segs[1] != "group" and TAB_ID_RE.match(segs[1]):
            tab_id = segs[1]
            rest = segs[2:]
            if method == "DELETE" and not rest:
                self._check_user(q_user)
            elif method == "GET" and len(rest) == 1 and rest[0] in TAB_GET_ACTIONS:
                self._check_user(q_user)
            elif method == "GET" and len(rest) == 3 and rest[0] == "tables" and rest[2] == "rows":
                self._check_user(q_user)
            elif method == "POST" and len(rest) == 1 and rest[0] in TAB_POST_ACTIONS:
                self._check_user(payload.get("userId"))
            else:
                raise GuardError(403, "route_blocked",
                                 "camofox guard: %s /tabs/<id>/%s is not allowed" % (method, "/".join(rest)))
            if not self._owns(tab_id):
                raise GuardError(403, "not_your_tab",
                                 "camofox guard: tab %s does not belong to this session. "
                                 "Open your own with camofox_create_tab." % tab_id)
            # Forward a path WE build, never the raw one: no `//`, no `..`, and
            # exactly one userId (a repeated ?userId= would reach Express as an
            # array and be stringified into a different identity).
            fwd = "/" + "/".join(quote(s, safe="") for s in segs)
            q = [(k, v) for k, vs in query.items() if k != "userId" for v in vs]
            if method in ("GET", "DELETE"):
                q.append(("userId", self.user_id))
            if q:
                fwd += "?" + urlencode(q)
            # Re-serialise the body with OUR userId: the forwarded bytes then
            # cannot carry a second, differently-parsed identity.
            fbody = json.dumps(dict(payload, userId=self.user_id)).encode() if method == "POST" else None
            with self._tabs_lock:
                before = set(self.own_tabs)
            status, ctype, data = self.upstream(method, fwd, fbody)
            if method == "DELETE" and not rest:
                if status < 300:
                    with self._tabs_lock:
                        self.own_tabs.discard(tab_id)
                        empty = not self.own_tabs
                    if empty and self.slots is not None:
                        self.slots.release()
            elif method == "POST":
                try:
                    closed = self._enforce_cap(before, tab_id)
                except GuardError:
                    closed = []
                data = self._annotate(ctype, data, closed, self.max_tabs)
            return status, ctype, data

        raise GuardError(403, "route_blocked",
                         "camofox guard: %s %s is blocked for Claude Code sessions "
                         "(session, cookie, storage and admin routes affect other agents)" % (method, path))

    # -- lifecycle -------------------------------------------------------------
    def release_if_idle(self, idle_s: float) -> None:
        """The server reaps idle tabs after ~6 min; hold the Mac slot no longer."""
        if self.slots is not None and self.slots.held() and time.monotonic() - self.last_request > idle_s:
            self.slots.release()
            log("idle %ds, Mac browsing slot released" % int(idle_s))

    def shutdown(self) -> int:
        """Best effort on exit, bounded: never re-dial, short timeouts.
        Ephemeral profile: drop the whole session AND its saved profile (it is
        ours alone). Named profile: close only this session's tabs."""
        closed = 0
        try:
            if self.ephemeral and self.used:
                # Re-open the forward if it idled out: the server saved this
                # throwaway profile when it reaped the tabs, and it must go.
                st, _, _ = self._raw("DELETE", "/sessions/%s/storage_state" % quote(self.user_id),
                                     None, timeout=CLEANUP_TIMEOUT_S * 2, start=True)
                return int(st < 300)
            if self.ephemeral or not self.up.is_up():
                return 0
            for tid in self._session_tabs_quick():
                try:
                    closed += self._close_tab(tid, timeout=CLEANUP_TIMEOUT_S, start=False)
                except Exception:
                    pass
            return closed
        except Exception:
            return closed
        finally:
            if self.slots is not None:
                self.slots.release()

    def _session_tabs_quick(self) -> List[str]:
        st, _, data = self._raw("GET", "/tabs?userId=" + quote(self.user_id), None,
                                timeout=CLEANUP_TIMEOUT_S, start=False)
        if st >= 300:
            return []
        tabs = (json.loads(data.decode() or "{}") or {}).get("tabs") or []
        return [t["tabId"] for t in tabs if t.get("listItemId") == self.session_key and t.get("tabId")]

    # Kept for callers/tests that close tabs without ending the session.
    def close_own_tabs(self) -> int:
        n = 0
        for tid in self._session_tabs():
            try:
                n += self._close_tab(tid)
            except Exception:
                pass
        return n


def make_handler(guard: Guard):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:  # quiet; stderr only
            pass

        def _serve(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            try:
                status, ctype, data = guard.handle(self.command, self.path, body,
                                                   self.headers.get("Authorization", ""))
            except GuardError as e:
                status, ctype = e.status, "application/json"
                data = json.dumps({"error": e.message, "code": e.code}).encode()
                if e.status != 401:
                    log("refused %s %s: %s" % (self.command, urlsplit(self.path).path, e.code))
            except Exception as e:  # never leak a traceback to stdout
                status, ctype = 502, "application/json"
                data = json.dumps({"error": "camofox guard: %s" % type(e).__name__,
                                   "code": "guard_failure"}).encode()
                log("guard failure on %s %s: %r" % (self.command, urlsplit(self.path).path, e))
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = _serve

    return Handler


def start_guard_server(guard: Guard) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(guard))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------
def _node() -> str:
    cand = os.path.join(MISE_SHIMS, "node")
    return cand if os.path.exists(cand) else (shutil.which("node") or "node")


def _identity() -> Tuple[str, str, bool]:
    """(userId, sessionKey, ephemeral). Default: a per-session userId whose
    profile is deleted on exit. CAMOFOX_USER_ID=claude-<name> selects a
    persistent named profile instead (exclusive to one session at a time)."""
    pid, now = os.getpid(), int(time.time())
    named = os.environ.get("CAMOFOX_USER_ID")
    user_id = named or "claude-s%d-%d" % (pid, now % 1000000)
    session_key = os.environ.get("CAMOFOX_SESSION_KEY") or "cc-%d-%d" % (pid, now)
    return user_id, session_key, not named


def cmd_install() -> int:
    os.makedirs(INSTALL_DIR, exist_ok=True)
    for f in ("package.json", "package-lock.json"):
        shutil.copyfile(os.path.join(ADAPTER_SRC, f), os.path.join(INSTALL_DIR, f))
    npm = os.path.join(MISE_SHIMS, "npm")
    npm = npm if os.path.exists(npm) else "npm"
    rc = subprocess.call([npm, "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"],
                         cwd=INSTALL_DIR)
    if rc == 0 and os.path.exists(ADAPTER_BIN):
        log("adapter installed at %s" % ADAPTER_BIN)
        return 0
    log("install failed (rc=%d)" % rc)
    return 1


def cmd_check() -> int:
    up = KubeUpstream()
    user_id, session_key, _ = _identity()
    try:
        g = Guard(up, user_id, session_key, secrets.token_hex(16))
        h = g._json("GET", "/health")
        g._session_tabs()   # needs the bearer key: proves auth works
        mem = ((h or {}).get("memory") or {}).get("cgroup") or {}
        busy = []
        os.makedirs(STATE_DIR, exist_ok=True)
        for i in range(DEFAULT_MAX_MAC_SESSIONS):
            p = SlotPool(STATE_DIR, 1, None)
            fd = p._try("slot-%d.lock" % i)
            busy.append(fd is None)
            if fd is not None:
                os.close(fd)
        print(json.dumps({
            "ok": bool((h or {}).get("ok")),
            "browserRunning": (h or {}).get("browserRunning"),
            "activeSessions": (h or {}).get("activeSessions"),
            "activeTabs": (h or {}).get("activeTabs"),
            "cgroupUsedMb": mem.get("usedMb"),
            "authOk": True,
            "macSlotsBusy": "%d/%d" % (sum(busy), len(busy)),
            "adapterInstalled": os.path.exists(ADAPTER_BIN),
        }, indent=1))
        return 0
    except GuardError as e:
        print(json.dumps({"ok": False, "code": e.code, "error": e.message}, indent=1))
        return 1
    finally:
        up.stop()


def cmd_serve() -> int:
    if not os.path.exists(ADAPTER_BIN):
        log("adapter missing: run `python3 %s install` once" % os.path.abspath(__file__))
        return 1
    user_id, session_key, ephemeral = _identity()
    token = secrets.token_hex(24)
    up = KubeUpstream()
    try:
        slots = SlotPool(STATE_DIR,
                         int(os.environ.get("CAMOFOX_GUARD_MAX_MAC_SESSIONS", DEFAULT_MAX_MAC_SESSIONS)),
                         None if ephemeral else user_id)
        guard = Guard(up, user_id, session_key, token,
                      max_tabs=int(os.environ.get("CAMOFOX_GUARD_MAX_TABS", DEFAULT_MAX_TABS)),
                      mem_limit_mb=int(os.environ.get("CAMOFOX_GUARD_MEM_LIMIT_MB", DEFAULT_MEM_LIMIT_MB)),
                      ephemeral=ephemeral, slots=slots)
    except ValueError as e:
        log(str(e))
        return 2
    srv = start_guard_server(guard)
    port = srv.server_address[1]

    env = {k: v for k, v in os.environ.items()
           if not k.startswith("CAMOFOX_") and k not in ("KUBECONFIG",)}
    env.update({
        "CAMOFOX_BASE_URL": "http://127.0.0.1:%d" % port,
        "CAMOFOX_ACCESS_KEY": token,        # local token only; the guard swaps in the real key
        "CAMOFOX_USER_ID": user_id,
        "CAMOFOX_SESSION_KEY": session_key,
        "PATH": MISE_SHIMS + os.pathsep + os.environ.get("PATH", ""),
    })
    # stdin/stdout are inherited: the adapter speaks MCP directly to Claude Code.
    child = subprocess.Popen([_node(), ADAPTER_BIN], cwd=INSTALL_DIR, env=env)
    log("serving userId=%s (%s) sessionKey=%s guard=127.0.0.1:%d"
        % (user_id, "ephemeral" if ephemeral else "named", session_key, port))

    stop = threading.Event()

    def _term(signum: int, _frame: Any) -> None:
        stop.set()
        if child.poll() is None:
            child.terminate()

    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, _term)

    def _idle() -> None:
        while not stop.wait(30):
            up.stop_if_idle(IDLE_FORWARD_S)
            guard.release_if_idle(IDLE_SLOT_S)

    threading.Thread(target=_idle, daemon=True).start()
    rc = child.wait()
    rc = 0 if rc < 0 else rc   # adapter ended by our own signal forwarding: a clean stop
    stop.set()
    # From here a further signal must END the process, not be swallowed.
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, signal.SIG_DFL)
    try:
        n = guard.shutdown()
        if n:
            log("session closed on exit (%d)" % n)
    finally:
        up.stop()
        srv.shutdown()
    return rc


def main(argv: list) -> int:
    cmd = argv[1] if len(argv) > 1 else "serve"
    if cmd == "install":
        return cmd_install()
    if cmd == "check":
        return cmd_check()
    if cmd == "serve":
        return cmd_serve()
    log("usage: camofox-mcp.py [serve|check|install]")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
