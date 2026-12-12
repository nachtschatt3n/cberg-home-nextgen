"""Shared, persistent, rate-aware cache for every GitHub read the update tooling
makes (auto-update.py, coverage.py, check-all-versions.py; maintenance-plan.py
reaches GitHub only through the first two).

WHY (2026-12-12). One auto-update.py run made 174-224 GitHub REST calls and
53 `gh pr view` calls; maintenance-plan.py repeated all of them in its
subprocess. Nothing survived the process, so twelve agents running these
scripts in parallel drained the ONE shared 5000/h token to zero twice
(2026-11-30 and 2026-12-12) -- and a drained token turns every fail-closed gate
into a HOLD, which is a correctness problem, not only a cost problem.

WHAT this module guarantees
---------------------------
* ``get_json(path)`` returns parsed JSON, ``NOT_FOUND`` (a definitive HTTP 404)
  or ``None`` (UNKNOWABLE). That tri-state is the contract auto-update.py's
  ``_gh_api_json`` already had (F-d614133c, commit 43e175064): the fail-closed
  gates depend on None never being read as an answer.
* UNKNOWABLE is NEVER cached -- not on disk, not in the in-process memo. A
  network error, a 403/429 rate limit or a 5xx is asked again next time
  (subject to the back-off below). Only 2xx bodies and definitive 404s are
  stored.
* Cache location: ``~/Library/Caches/cberg-github/`` (``~/.cache/cberg-github``
  off macOS), dir mode 0700, files 0600; ``CBERG_GH_CACHE_DIR`` overrides it
  (tests), ``CBERG_GH_CACHE=off`` disables the disk layer. Entries hold the
  request PATH, status, ETag and response BODY only -- never a token, never a
  request header. ``rate.json`` holds numbers only.
* Freshness classes (``classify()``):
    IMMUTABLE  contents/trees at a pinned ref (40-hex sha or version tag),
               compare between two pinned refs .......... fresh 7 days
    RELEASE    ``releases/tags/<tag>`` -- the tag is fixed but the notes body
               can be EDITED after publication (late "BREAKING" notes happen),
               so it is revalidated hourly with its ETag; a 304 costs no
               primary quota, so this is nearly free ....... fresh 1 h
    MUTABLE    everything else: release lists, repo probes, branch refs,
               ``releases/latest`` ...................... fresh 30 min
  A stale entry with an ETag is REVALIDATED with ``If-None-Match``; a 304
  refreshes it without a body. A definitive 404 is cached for at most 1 h
  (30 min for MUTABLE): a release can be published for a tag that 404s today.
  Only RELEASE reads persist a 404 to disk (``persist_404``): a 404 from
  compare / trees / contents / the repo probe means "permanent" to the
  structural gate, so it is memoised in-process only and re-asked every run.
* Conditional requests are (almost) free. GitHub docs, "Best practices for
  using the REST API" -> "Use conditional requests if appropriate"
  (https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api):
  "Making a conditional request does not count against your primary rate
  limit if a 304 response is returned and the request was made while
  correctly authorized with an Authorization header." (`gh api` always sends
  one.) Verified against the page 2026-12-12; a live probe the same day was
  consistent with it but noisy (other sessions were spending the same token).
* Rate floor: every response's ``X-RateLimit-Remaining/Reset/Resource`` is
  recorded in ``rate.json`` (cross-process). While the recorded remaining for
  a resource is below the floor (``CBERG_GH_RATE_FLOOR``, default 300) and its
  reset is in the future, ``get_json`` returns UNKNOWABLE WITHOUT calling
  GitHub. A 403/429 that is a rate limit sets a back-off, following the same
  docs page ("Handle rate limit errors appropriately"): ``Retry-After``
  seconds if present; else ``X-RateLimit-Reset`` when remaining is 0; else at
  least one minute, doubling per consecutive secondary limit (cap 15 min).
  The docs also say "make requests serially instead of concurrently" -- the
  single-flight lock below is what keeps N parallel agents from fanning out.
* Single-flight: a per-key ``fcntl.flock`` lock file. N processes asking for
  the same path make ONE request; the others wait, then read the cache.
* In-process memo: definitive answers are memoised for the life of the
  process, so the ~40 duplicate paths one run used to re-ask cost nothing.

TRANSPORT. ``gh api -i`` stays primary: it is the credential every session
already has (keyring), it prints the status line and response headers so we
get ETag / rate headers / Retry-After without ever holding the token in this
process, and every network call stays visible to anything that wraps ``gh``
(the measurement shim). When ``gh`` gives no HTTP answer at all (binary
missing, not authenticated, network, timeout) the request is retried with
urllib using GITHUB_TOKEN / GH_TOKEN when set -- the fallback the seam always
had. A GitHub ANSWER from gh (403/429/5xx) is not retried: retrying a rate
limit with the same token is exactly the hammering this module exists to stop.
A urllib answer NEVER writes rate.json (``Response.rate_ok``): without an env
token it is anonymous, and its 60/h bucket (often already at 0 from this IP)
would otherwise floor-block every process for up to an hour.

TEST SAFETY. If ``subprocess.run`` or ``urllib.request.urlopen`` is
monkeypatched (the existing hermetic tests do this), the module degrades to
the exact legacy pass-through (gh, then urllib) with no disk, no memo and no
rate state -- a fake payload can therefore never be written into the real
cache, and old tests see the behaviour they were written against. New tests
inject a transport with ``set_transport()``, which REQUIRES
``CBERG_GH_CACHE_DIR`` (an injected transport never touches the real dir).

CLEARING. ``rm -rf ~/Library/Caches/cberg-github`` (safe at any time; the
next run re-fetches), or ``python3 runbooks/lib/github_cache.py --clear``.
"""
from __future__ import annotations

import contextlib
import copy
import errno
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

NOT_FOUND = type("_NotFound", (), {"__repr__": lambda self: "NOT_FOUND"})()

IMMUTABLE, RELEASE, MUTABLE = "immutable", "release", "mutable"
FRESH_TTL = {IMMUTABLE: 7 * 86400, RELEASE: 3600, MUTABLE: 1800}
NEG_TTL = {IMMUTABLE: 3600, RELEASE: 3600, MUTABLE: 1800}
PR_BATCH_TTL = 300                 # <= 10 min by contract; head-oid checked too
DEFAULT_FLOOR = 300
BACKOFF_BASE, BACKOFF_CAP = 60, 900
_SCHEMA = 1

_REAL_RUN = subprocess.run
_REAL_URLOPEN = urllib.request.urlopen

_MEMO: dict = {}                    # path -> data | NOT_FOUND (definitive only)
_TRANSPORT = None                   # injected (tests) or None = built-in
_PRUNED: list = []
_STATS = {"memo": 0, "disk": 0, "revalidated": 0, "fetched": 0,
          "floor": 0, "unknowable": 0}


# ── configuration ────────────────────────────────────────────────────────────
def _now() -> float:
    return time.time()


_WARNED: list = []


def _warn_unusable(d, why: str) -> None:
    """ONE stderr line per process when the disk layer is off for a reason the
    operator must fix. Silently degrading to the uncached path is exactly the
    token drain this module exists to stop (fail loud, not degraded)."""
    if _WARNED:
        return
    _WARNED.append(why)
    print(f"github_cache: WARNING disk cache DISABLED ({why}): {d} -- every GitHub "
          f"read is now uncached with no shared rate floor. Fix: "
          f"`sudo chown -R $(id -un):staff {d}` or `rm -rf {d}`; never run the "
          f"update tooling as root.", file=sys.stderr)


def cache_dir():
    """The cache directory (created 0700), or None when the disk layer is off
    or unusable. Never raises. An unusable dir (foreign owner, root process,
    not creatable) is reported once on stderr, never silently."""
    if os.environ.get("CBERG_GH_CACHE", "").lower() in ("0", "off", "no", "false"):
        return None
    d = os.environ.get("CBERG_GH_CACHE_DIR")
    if not d:
        if _TRANSPORT is not None:
            return None             # injected transport never touches the real dir
        base = (os.path.expanduser("~/Library/Caches") if sys.platform == "darwin"
                else os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"))
        d = os.path.join(base, "cberg-github")
    if os.geteuid() == 0:
        # A root process would create a root-owned 0700 dir that every normal
        # session then has to refuse (see the ownership check below).
        _warn_unusable(d, "running as root")
        return None
    try:
        os.makedirs(d, mode=0o700, exist_ok=True)
        st = os.stat(d)
        if st.st_uid != os.getuid():
            _warn_unusable(d, f"owned by uid {st.st_uid}, not {os.getuid()}")
            return None             # someone else's dir (e.g. root-created): do not use
        if st.st_mode & 0o077:
            os.chmod(d, 0o700)
        return d
    except OSError as e:
        _warn_unusable(d, f"{type(e).__name__}: {e.strerror or e}")
        return None


def rate_floor() -> int:
    try:
        return max(0, int(os.environ.get("CBERG_GH_RATE_FLOOR", DEFAULT_FLOOR)))
    except ValueError:
        return DEFAULT_FLOOR


def set_transport(fn) -> None:
    """Inject a transport (tests). ``fn(path, timeout, etag) -> Response``.
    Requires CBERG_GH_CACHE_DIR for the disk layer. ``None`` restores gh."""
    global _TRANSPORT
    _TRANSPORT = fn
    reset_memo()


def reset_memo() -> None:
    _MEMO.clear()
    _PR.update(heads={}, batch=None)


def stats() -> dict:
    return dict(_STATS)


def _patched() -> bool:
    """True when a test monkeypatched the stdlib transports (legacy mode)."""
    if _TRANSPORT is not None:
        return False
    run, uo = subprocess.run, urllib.request.urlopen
    # identity catches a patch made after import; __module__ one made before it
    return (run is not _REAL_RUN or uo is not _REAL_URLOPEN
            or getattr(run, "__module__", "") != "subprocess"
            or getattr(uo, "__module__", "") != "urllib.request")


# ── classification ───────────────────────────────────────────────────────────
_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_VER_RE = re.compile(r"^[A-Za-z0-9_./+-]*?v?\d+(?:\.\d+)+(?:[-+.][0-9A-Za-z.+-]*)?$")
_BRANCHY = {"main", "master", "develop", "dev", "head", "trunk", "latest", "stable", "nightly"}


def pinned_ref(ref) -> bool:
    """A ref that cannot move in practice: a full commit sha or a version tag.
    Branch-looking names are never pinned. The update tooling only ever asks
    for trees/contents/compare at the two tags of a hop."""
    r = str(ref or "").strip()
    if not r or r.lower() in _BRANCHY:
        return False
    return bool(_SHA_RE.match(r) or _VER_RE.match(r))


def classify(path: str) -> str:
    p = str(path).split("#", 1)[0]
    base, _, query = p.partition("?")
    parts = base.strip("/").split("/")
    if len(parts) < 4 or parts[0] != "repos":
        return MUTABLE
    rest = parts[3:]
    if rest[:2] == ["releases", "tags"] and len(rest) >= 3:
        return RELEASE
    if rest[:2] == ["git", "trees"] and len(rest) == 3:
        return IMMUTABLE if pinned_ref(rest[2]) else MUTABLE
    if rest[0] == "contents":
        m = re.search(r"(?:^|&)ref=([^&]+)", query)
        return IMMUTABLE if m and pinned_ref(urllib.parse.unquote(m.group(1))) else MUTABLE
    if rest[0] == "compare" and len(rest) >= 2:
        a, sep, b = "/".join(rest[1:]).partition("...")
        return IMMUTABLE if sep and pinned_ref(a) and pinned_ref(b) else MUTABLE
    return MUTABLE


# ── files: atomic 0600 writes, flock ─────────────────────────────────────────
def _key(path: str) -> str:
    return hashlib.sha256(str(path).encode()).hexdigest()[:40]


def _read_json(fp):
    try:
        with open(fp, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write_json(fp, obj) -> None:
    d = os.path.dirname(fp)
    try:
        fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=d)   # mkstemp creates 0600
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(obj, f, separators=(",", ":"))
            os.chmod(tmp, 0o600)
            os.replace(tmp, fp)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(tmp)
            raise
    except OSError:
        pass                         # a cache that cannot write is just a miss


@contextlib.contextmanager
def _flock(d, name: str, wait: float):
    """Exclusive flock on <d>/<name>.lock, waiting up to `wait` s. Yields True
    when held, False when it timed out (caller proceeds unlocked)."""
    if d is None:
        yield False
        return
    import fcntl
    fp = os.path.join(d, name + ".lock")
    try:
        fd = os.open(fp, os.O_RDWR | os.O_CREAT, 0o600)
    except OSError:
        yield False
        return
    held = False
    try:
        deadline = _now() + wait
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                held = True
                break
            except OSError as e:
                if e.errno not in (errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK):
                    break
                if _now() >= deadline:
                    break
                time.sleep(0.05)
        yield held
    finally:
        if held:
            with contextlib.suppress(OSError):
                fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


# ── rate state ───────────────────────────────────────────────────────────────
def _rate_path(d):
    return os.path.join(d, "rate.json") if d else None


def _blocked(d, resource: str = "core"):
    """Why a request must not be sent now, else None."""
    if d is None:
        return None
    st = _read_json(_rate_path(d)) or {}
    now = _now()
    if float(st.get("blocked_until") or 0) > now:
        return f"backing off after a rate limit until {int(st['blocked_until'])}"
    r = (st.get("resources") or {}).get(resource) or {}
    rem, reset = r.get("remaining"), float(r.get("reset") or 0)
    if isinstance(rem, int) and rem < rate_floor() and reset > now:
        return f"{resource} remaining {rem} < floor {rate_floor()} until {int(reset)}"
    return None


def _note_rate(d, headers: dict, limited: bool = False) -> None:
    if d is None:
        return
    try:
        if int(headers.get("x-ratelimit-limit") or 5000) < 1000:
            return                  # an anonymous/60-per-hour bucket: not ours
    except (TypeError, ValueError):
        pass
    with _flock(d, "rate", 5):
        st = _read_json(_rate_path(d)) or {}
        res = (headers.get("x-ratelimit-resource") or "core").lower()
        try:
            rem = int(headers["x-ratelimit-remaining"])
            reset = int(headers.get("x-ratelimit-reset") or 0)
            st.setdefault("resources", {})[res] = {"remaining": rem, "reset": reset,
                                                   "seen": int(_now())}
        except (KeyError, ValueError, TypeError):
            rem = reset = None
        if limited:
            n = int(st.get("strikes") or 0) + 1
            st["strikes"] = n
            ra = headers.get("retry-after")
            if ra and str(ra).strip().isdigit():
                until = _now() + int(ra)
            elif rem == 0 and reset:
                until = float(reset)
            else:
                until = _now() + min(BACKOFF_CAP, BACKOFF_BASE * 2 ** (n - 1))
            st["blocked_until"] = max(float(st.get("blocked_until") or 0), until)
        elif "x-ratelimit-remaining" in headers:
            st["strikes"] = 0
        _write_json(_rate_path(d), st)


# ── transport ────────────────────────────────────────────────────────────────
class Response:
    """status: int HTTP status, or None when no HTTP answer was obtained.
    headers: lower-cased dict. body: bytes or None.
    rate_ok: the answer's X-RateLimit-* headers describe the SHARED token's
    bucket and may be written to rate.json. False for an anonymous (or
    foreign-token) urllib fallback: its 60/h bucket must never stand in for
    the token's 5000/h one, or one gh timeout would floor-block every process
    on the Mac for up to an hour while the token still has thousands left."""
    __slots__ = ("status", "headers", "body", "rate_ok")

    def __init__(self, status, headers=None, body=None, rate_ok=True):
        self.status, self.headers, self.body = status, dict(headers or {}), body
        self.rate_ok = rate_ok


def _parse_gh_i(out: bytes):
    """Split `gh api -i` stdout into (status, headers, body) or None."""
    if not out.startswith(b"HTTP/"):
        return None
    head, sep, body = out.partition(b"\r\n\r\n")
    if not sep:
        head, sep, body = out.partition(b"\n\n")
    lines = head.decode("latin-1").splitlines()
    try:
        status = int(lines[0].split()[1])
    except (IndexError, ValueError):
        return None
    hdrs = {}
    for ln in lines[1:]:
        k, s, v = ln.partition(":")
        if s:
            hdrs[k.strip().lower()] = v.strip()
    return status, hdrs, body


def _env_token():
    return os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")


def _urllib_fetch(url: str, timeout, etag=None, method="GET", data=None) -> Response:
    hdrs = {"User-Agent": "cberg-github-cache", "Accept": "application/vnd.github+json"}
    tok = _env_token()
    if tok:
        hdrs["Authorization"] = f"Bearer {tok}"
    if etag:
        hdrs["If-None-Match"] = etag
    req = urllib.request.Request(url, headers=hdrs, method=method, data=data)
    # The env token (if any) is not provably the gh token whose bucket the
    # floor protects, and an anonymous answer certainly is not: neither may
    # write rate.json.
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return Response(r.status, {k.lower(): v for k, v in r.headers.items()}, r.read(),
                            rate_ok=False)
    except urllib.error.HTTPError as e:
        try:
            body = e.read()
        except Exception:  # noqa: BLE001
            body = b""
        return Response(e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, body,
                        rate_ok=False)
    except Exception:  # noqa: BLE001 — network/timeout: no HTTP answer
        return Response(None, rate_ok=False)


def gh_transport(path: str, timeout, etag=None) -> Response:
    """`gh api -i` first; urllib (env token) only when gh produced no HTTP answer."""
    cmd = ["gh", "api", "-i", "-X", "GET", path]
    if etag:
        cmd += ["-H", f"If-None-Match: {etag}"]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
        parsed = _parse_gh_i(p.stdout or b"")
        if parsed:
            return Response(*parsed)
    except Exception:  # noqa: BLE001 — gh missing / timeout
        pass
    return _urllib_fetch(f"https://api.github.com/{path}", timeout, etag)


def _legacy(path: str, timeout):
    """The pre-cache seam, verbatim in behaviour (used when a test patched
    subprocess/urllib): gh api, 404 => NOT_FOUND, else direct request."""
    data = None
    try:
        p = subprocess.run(["gh", "api", "-X", "GET", path],
                           capture_output=True, text=True, timeout=timeout)
        if p.returncode == 0:
            data = json.loads(p.stdout)
        elif "HTTP 404" in (p.stderr or ""):
            return NOT_FOUND
    except Exception:  # noqa: BLE001
        data = None
    if data is None:
        try:
            hdrs = {"User-Agent": "cberg-auto-update", "Accept": "application/vnd.github+json"}
            tok = _env_token()
            if tok:
                hdrs["Authorization"] = f"Bearer {tok}"
            req = urllib.request.Request(f"https://api.github.com/{path}", headers=hdrs)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    data = json.loads(r.read())
            except urllib.error.HTTPError as e:
                return NOT_FOUND if e.code == 404 else None
        except Exception:  # noqa: BLE001
            return None
    return data


def _is_rate_limited(resp: Response) -> bool:
    if resp.status == 429:
        return True
    if resp.status != 403:
        return False
    h = resp.headers
    if h.get("retry-after") or h.get("x-ratelimit-remaining") == "0":
        return True
    return b"rate limit" in (resp.body or b"").lower()


# ── the read ─────────────────────────────────────────────────────────────────
def _entry_fresh(e, now) -> bool:
    if not isinstance(e, dict) or e.get("v") != _SCHEMA:
        return False
    cls = e.get("cls") or MUTABLE
    ttl = NEG_TTL[cls] if e.get("status") == 404 else FRESH_TTL[cls]
    return now - float(e.get("fetched") or 0) < ttl


def persist_404(path: str) -> bool:
    """May a definitive 404 for `path` be written to DISK (shared across
    processes and runs)? Only for release reads (notes by tag, release lists,
    releases/latest), where a missing answer makes G3 fail CLOSED.

    NOT for compare / git trees / contents / the bare repo probe: auto-update.py
    structural_signal() reads a 404 there as PERMANENT, and the permanent branch
    is the one earned autonomy may LAND on. A 404 cached by another session at
    03:10 must not stand in for a tag (or repo) published at 03:20 -- those
    404s are memoised in-process only, so every run asks GitHub once."""
    parts = str(path).split("?", 1)[0].strip("/").split("/")
    if len(parts) < 3 or parts[0] != "repos":
        return True
    rest = parts[3:]
    if not rest:
        return False                # repos/o/r -- the repository-exists probe
    return rest[0] not in ("compare", "git", "contents")


def _entry_value(e):
    return NOT_FOUND if e.get("status") == 404 else e.get("body")


def get_json(path: str, timeout: int = 15):
    """Parsed JSON for GitHub REST `path`, NOT_FOUND for a definitive 404,
    None when UNKNOWABLE. See the module docstring. Every caller gets its OWN
    copy: a caller mutating the payload must not change what the memo serves
    the next caller (the pre-cache seam parsed afresh on every call)."""
    v = _get_json(path, timeout)
    return copy.deepcopy(v) if isinstance(v, (dict, list)) else v


def _get_json(path: str, timeout: int):
    path = str(path).lstrip("/")
    if _patched():
        return _legacy(path, timeout)
    if path in _MEMO:
        _STATS["memo"] += 1
        return _MEMO[path]
    d = cache_dir()
    if d and not _PRUNED:
        _PRUNED.append(prune(d))
    cls = classify(path)
    fp = os.path.join(d, f"e-{_key(path)}.json") if d else None
    e = _read_json(fp) if fp else None
    if e is not None and e.get("path") != path:
        e = None                    # hash collision guard
    if e is not None and e.get("status") == 404 and not persist_404(path):
        e = None                    # written before the persist_404 rule: ignore
    if e is not None and _entry_fresh(e, _now()):
        _STATS["disk"] += 1
        val = _MEMO[path] = _entry_value(e)
        return val
    with _flock(d, f"l-{_key(path)}", timeout + 15):
        if fp:                       # someone may have fetched while we waited
            e2 = _read_json(fp)
            if (e2 is not None and e2.get("path") == path
                    and not (e2.get("status") == 404 and not persist_404(path))):
                e = e2
                if _entry_fresh(e, _now()):
                    _STATS["disk"] += 1
                    val = _MEMO[path] = _entry_value(e)
                    return val
        why = _blocked(d)
        if why:
            _STATS["floor"] += 1
            return None
        etag = e.get("etag") if (e and e.get("status") == 200) else None
        resp = (_TRANSPORT or gh_transport)(path, timeout, etag)
        if resp.status is not None and resp.rate_ok:
            _note_rate(d, resp.headers, limited=_is_rate_limited(resp))
        if resp.status == 304 and e and e.get("status") == 200:
            e["fetched"] = _now()
            if fp:
                _write_json(fp, e)
            _STATS["revalidated"] += 1
            val = _MEMO[path] = e.get("body")
            return val
        if resp.status == 404:
            if fp and persist_404(path):
                _write_json(fp, {"v": _SCHEMA, "path": path, "cls": cls, "status": 404,
                                 "fetched": _now()})
            _STATS["fetched"] += 1
            _MEMO[path] = NOT_FOUND
            return NOT_FOUND
        if resp.status is not None and 200 <= resp.status < 300:
            try:
                data = json.loads(resp.body or b"null")
            except ValueError:
                _STATS["unknowable"] += 1
                return None
            if fp:
                _write_json(fp, {"v": _SCHEMA, "path": path, "cls": cls, "status": 200,
                                 "etag": resp.headers.get("etag"), "fetched": _now(),
                                 "body": data})
            _STATS["fetched"] += 1
            _MEMO[path] = data
            return data
        _STATS["unknowable"] += 1     # 403/429/5xx/network: never cached
        return None


# ── batched PR reads (files + commits for every open PR, ONE GraphQL call) ───
_PR: dict = {"heads": {}, "batch": None}
_PR_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: 100, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number headRefOid
        files(first: 100) { pageInfo { hasNextPage } nodes { path additions deletions } }
        commits(first: 100) { pageInfo { hasNextPage }
          nodes { commit { oid committedDate authoredDate } } }
      }
    }
  }
}"""


def note_pr_heads(prs) -> None:
    """Record {number: headRefOid} from the run's LIVE `gh pr list`; a PR is
    served from the batch only while its head matches what was listed."""
    for p in prs or []:
        try:
            if p.get("headRefOid"):
                _PR["heads"][int(p["number"])] = str(p["headRefOid"])
        except (TypeError, ValueError, AttributeError):
            continue


def _repo_slug():
    try:
        p = _REAL_RUN(["git", "-C", os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))), "remote", "get-url", "origin"],
            capture_output=True, text=True, timeout=10)
        m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$", (p.stdout or "").strip())
        return (m.group(1), m.group(2)) if m else None
    except Exception:  # noqa: BLE001
        return None


def _graphql_transport(query: str, variables: dict, timeout) -> Response:
    cmd = ["gh", "api", "-i", "graphql", "-f", f"query={query}"]
    for k, v in variables.items():
        if v is not None:
            cmd += ["-f", f"{k}={v}"]
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
        parsed = _parse_gh_i(p.stdout or b"")
        if parsed:
            return Response(*parsed)
    except Exception:  # noqa: BLE001
        pass
    return Response(None)


_GRAPHQL = None                     # injectable (tests)


def _fetch_pr_batch(timeout=60):
    """{number: {head, files, commits, complete}} for every OPEN PR, or None."""
    slug = _repo_slug() if _GRAPHQL is None else ("o", "r")
    if not slug:
        return None
    d = cache_dir()
    if _blocked(d, "graphql"):
        _STATS["floor"] += 1
        return None
    out, cursor = {}, None
    for _ in range(10):
        resp = (_GRAPHQL or _graphql_transport)(
            _PR_QUERY, {"owner": slug[0], "name": slug[1], "cursor": cursor}, timeout)
        if resp.status is not None:
            _note_rate(d, resp.headers, limited=_is_rate_limited(resp))
        if resp.status != 200:
            return None
        try:
            doc = json.loads(resp.body or b"null")
            if doc.get("errors"):
                return None
            conn = doc["data"]["repository"]["pullRequests"]
        except (ValueError, KeyError, TypeError, AttributeError):
            return None
        for n in conn.get("nodes") or []:
            files, commits = n.get("files") or {}, n.get("commits") or {}
            out[str(n["number"])] = {
                "head": n.get("headRefOid"),
                "files": [{"path": f.get("path"), "additions": f.get("additions"),
                           "deletions": f.get("deletions")} for f in files.get("nodes") or []],
                "commits": [dict(c.get("commit") or {}) for c in commits.get("nodes") or []],
                "complete": not ((files.get("pageInfo") or {}).get("hasNextPage")
                                 or (commits.get("pageInfo") or {}).get("hasNextPage")),
            }
        if not (conn.get("pageInfo") or {}).get("hasNextPage"):
            return {"fetched": _now(), "prs": out}
        cursor = (conn.get("pageInfo") or {}).get("endCursor")
    return None


def pr_bundle(number):
    """{'files': [...], 'commits': [...]} for an OPEN PR from the batched read,
    or None => the caller must make its own live per-PR call. Served only
    when this run listed the PR (note_pr_heads) and the batch entry carries
    the SAME headRefOid, so a new push is never answered from a stale read."""
    if _patched():
        return None
    try:
        num = int(number)
    except (TypeError, ValueError):
        return None
    head = _PR["heads"].get(num)
    if not head:
        return None

    def hit(b):
        """'ok' payload, 'skip' (listed head matches but the read was capped
        -- a refetch returns the same cap), or None (absent/stale/old head)."""
        if not b or _now() - float(b.get("fetched") or 0) >= PR_BATCH_TTL:
            return None
        ent = (b.get("prs") or {}).get(str(num))
        if not ent or ent.get("head") != head:
            return None
        if not ent.get("complete"):
            return "skip"
        return copy.deepcopy({"files": ent["files"], "commits": ent["commits"]})

    def out(r):
        return None if r == "skip" else r

    r = hit(_PR["batch"])
    if r is not None:
        return out(r)
    if _PR["batch"] is not None and _PR["batch"].get("_tried"):
        return None                  # one refetch per process; then live calls
    d = cache_dir()
    slug = _repo_slug() if _GRAPHQL is None else ("o", "r")
    if not slug:
        return None
    name = f"prbatch-{_key('/'.join(slug))}"
    fp = os.path.join(d, name + ".json") if d else None
    with _flock(d, name, 90):
        b = _read_json(fp) if fp else None
        if b is not None and b.get("v") == _SCHEMA:
            r = hit(b)
            if r is not None:
                _PR["batch"] = b
                return out(r)
        b = _fetch_pr_batch()
        if b is None:
            _PR["batch"] = {"_tried": True}
            return None
        b["v"] = _SCHEMA
        if fp:
            _write_json(fp, b)
        b["_tried"] = True
        _PR["batch"] = b
        return out(hit(b))


def prune(d=None, max_age=8 * 86400) -> int:
    """Delete entries not refreshed for `max_age` (longest TTL + 1 day). At
    most once a day per cache dir; returns the number removed."""
    d = d or cache_dir()
    if not d:
        return 0
    mark = os.path.join(d, "pruned")
    try:
        if _now() - os.stat(mark).st_mtime < 86400:
            return 0
    except OSError:
        pass
    n = 0
    with contextlib.suppress(OSError):
        with open(mark, "w"):
            pass
        os.chmod(mark, 0o600)
        for f in os.listdir(d):
            fp = os.path.join(d, f)
            if (f.startswith(("e-", ".tmp-")) and _now() - os.stat(fp).st_mtime > max_age):
                os.unlink(fp)
                n += 1
    return n


def _report_stats():
    print("github_cache stats: " + json.dumps(_STATS), file=sys.stderr)


if os.environ.get("CBERG_GH_CACHE_STATS") == "1":
    import atexit
    atexit.register(_report_stats)


def _main(argv):
    if "--clear" in argv:
        d = cache_dir()
        if d:
            import shutil
            shutil.rmtree(d, ignore_errors=True)
            print(f"cleared {d}")
        return 0
    d = cache_dir()
    st = _read_json(_rate_path(d)) if d else None
    n = len([f for f in os.listdir(d) if f.startswith("e-")]) if d else 0
    print(json.dumps({"dir": d, "entries": n, "rate": st, "floor": rate_floor()}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
