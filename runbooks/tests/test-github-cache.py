#!/usr/bin/env python3
"""runbooks/lib/github_cache.py — the shared cross-process GitHub read cache.

Hermetic: every case injects a transport (no `gh`, no network) and uses its
own CBERG_GH_CACHE_DIR. What is pinned, and why it matters:

  * the tri-state contract (data / NOT_FOUND / None) that the fail-closed
    gates of auto-update.py depend on (F-d614133c) — UNKNOWABLE is never
    cached, so a rate-limited answer can never be replayed as a fact;
  * the TTL classes (immutable 7 d, release 1 h, mutable 30 min, 404 <= 1 h);
  * ETag revalidation (a 304 refreshes the entry without a body);
  * the rate floor and Retry-After back-off (no request while blocked);
  * single-flight across PROCESSES (N processes -> ONE request);
  * file modes 0700/0600 and that no token ever reaches the disk;
  * the batched PR read is invalidated by a new headRefOid;
  * review fixes: only gh answers write rate.json (an anonymous fallback's
    60/h bucket must not floor-block the token), 404s the structural gate
    reads as PERMANENT (compare/trees/contents/repo probe) are not persisted,
    and a root/foreign-owned cache dir is reported on stderr.

On the pre-change tree `import github_cache` fails: there was no shared cache,
no floor and no single-flight at all (see test-github-api-budget.py for the
behavioural fail-on-old proofs against the old scripts).

Run: python3 runbooks/tests/test-github-cache.py
"""
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import time
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
os.environ["https_proxy"] = os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"  # no network, ever

import github_cache as gc  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"  [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILURES.append(name)


class Fake:
    """Route table transport. routes[path] = list of Responses served in order
    (the last one repeats)."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def __call__(self, path, timeout, etag=None):
        self.calls.append((path, etag))
        seq = self.routes.get(path)
        if not seq:
            return gc.Response(404, {"x-ratelimit-remaining": "4000",
                                     "x-ratelimit-reset": str(int(time.time()) + 3600)}, b"{}")
        r = seq.pop(0) if len(seq) > 1 else seq[0]
        return r


def ok(body, etag=None, remaining=4000):
    h = {"x-ratelimit-remaining": str(remaining), "x-ratelimit-reset": str(int(time.time()) + 3600),
         "x-ratelimit-resource": "core"}
    if etag:
        h["etag"] = etag
    return gc.Response(200, h, json.dumps(body).encode())


def fresh(transport):
    d = tempfile.mkdtemp(prefix="ghc-test-")
    os.environ["CBERG_GH_CACHE_DIR"] = os.path.join(d, "cache")
    os.environ.pop("CBERG_GH_CACHE", None)
    os.environ.pop("CBERG_GH_RATE_FLOOR", None)
    gc.set_transport(transport)
    gc._now = time.time
    gc._PRUNED[:] = [0]
    return os.environ["CBERG_GH_CACHE_DIR"]


def new_process():
    """Simulate a NEW process: the in-process memo is gone, the disk is not."""
    gc.reset_memo()


REL = "repos/o/r/releases/tags/v1.2.3"
TREE = "repos/o/r/git/trees/v1.2.3?recursive=1"
LIST = "repos/o/r/releases?per_page=100"

print("classification")
check("release by tag is RELEASE", gc.classify(REL) == gc.RELEASE)
check("tree at a version tag is IMMUTABLE", gc.classify(TREE) == gc.IMMUTABLE)
check("tree at a branch is MUTABLE", gc.classify("repos/o/r/git/trees/main?recursive=1") == gc.MUTABLE)
check("contents at a sha is IMMUTABLE",
      gc.classify("repos/o/r/contents/a%2Fb.py?ref=" + "a" * 40) == gc.IMMUTABLE)
check("contents at a branch is MUTABLE", gc.classify("repos/o/r/contents/x?ref=master") == gc.MUTABLE)
check("compare tag...tag is IMMUTABLE", gc.classify("repos/o/r/compare/v1.0.0...v1.1.0") == gc.IMMUTABLE)
check("compare tag...branch is MUTABLE", gc.classify("repos/o/r/compare/v1.0.0...main") == gc.MUTABLE)
check("release list is MUTABLE", gc.classify(LIST) == gc.MUTABLE)
check("repo probe is MUTABLE", gc.classify("repos/o/r") == gc.MUTABLE)
check("releases/latest is MUTABLE", gc.classify("repos/o/r/releases/latest") == gc.MUTABLE)

print("immutable hit/miss + in-run memo + cross-process disk hit")
f = Fake({TREE: [ok({"tree": [], "truncated": False})]})
fresh(f)
a = gc.get_json(TREE)
b = gc.get_json(TREE)
check("first read fetches once, the duplicate is memoised", len(f.calls) == 1, f.calls)
check("payload returned", a == b == {"tree": [], "truncated": False})
new_process()
c = gc.get_json(TREE)
check("a new process reads it from disk (no request)", len(f.calls) == 1 and c == a, f.calls)

print("TTL expiry")
t0 = time.time()
gc._now = lambda: t0 + 6 * 86400
new_process()
gc.get_json(TREE)
check("immutable still fresh at 6 days", len(f.calls) == 1)
gc._now = lambda: t0 + 8 * 86400
new_process()
gc.get_json(TREE)
check("immutable refetched after 7 days", len(f.calls) == 2, f.calls)

f = Fake({LIST: [ok([{"tag_name": "v1"}], etag='W/"e1"'), ok([{"tag_name": "v2"}], etag='W/"e2"')]})
fresh(f)
gc.get_json(LIST)
gc._now = lambda: time.time() + 20 * 60
new_process()
gc.get_json(LIST)
check("mutable fresh within 30 min", len(f.calls) == 1, f.calls)
gc._now = lambda: time.time() + 31 * 60
new_process()
v = gc.get_json(LIST)
check("mutable refetched after 30 min, with If-None-Match", len(f.calls) == 2
      and f.calls[1][1] == 'W/"e1"' and v == [{"tag_name": "v2"}], f.calls)

f = Fake({REL: [ok({"body": "n"}, etag='"r"'),
                gc.Response(304, {"x-ratelimit-remaining": "3999"}, b"")]})
fresh(f)
gc.get_json(REL)
gc._now = lambda: time.time() + 50 * 60
new_process()
gc.get_json(REL)
check("release notes fresh within 1 h", len(f.calls) == 1, f.calls)
gc._now = lambda: time.time() + 61 * 60
new_process()
gc.get_json(REL)
check("release notes revalidated (If-None-Match) after 1 h, so a late note edit is seen",
      len(f.calls) == 2 and f.calls[1][1] == '"r"', f.calls)

print("ETag 304 revalidation")
f = Fake({REL: [ok({"body": "notes", "tag_name": "v1.2.3"}, etag='"abc"'),
                gc.Response(304, {"x-ratelimit-remaining": "3999",
                                  "x-ratelimit-reset": str(int(time.time()) + 3600)}, b"")]})
d = fresh(f)
gc.get_json(REL)
gc._now = lambda: time.time() + 25 * 3600
new_process()
v = gc.get_json(REL)
check("stale release revalidated with its ETag", f.calls[-1] == (REL, '"abc"'), f.calls)
check("304 serves the cached body", v == {"body": "notes", "tag_name": "v1.2.3"}, v)
new_process()
gc.get_json(REL)
check("304 refreshed the entry (no request right after)", len(f.calls) == 2, f.calls)
check("revalidation counted", gc.stats()["revalidated"] >= 1)

print("404 caching")
f = Fake({})
fresh(f)
check("404 -> NOT_FOUND", gc.get_json("repos/o/r/releases/tags/nope1.0") is gc.NOT_FOUND)
new_process()
check("cached 404 -> NOT_FOUND without a request",
      gc.get_json("repos/o/r/releases/tags/nope1.0") is gc.NOT_FOUND and len(f.calls) == 1, f.calls)
gc._now = lambda: time.time() + 3601
new_process()
gc.get_json("repos/o/r/releases/tags/nope1.0")
check("a 404 expires after 1 h (a release can appear later)", len(f.calls) == 2, f.calls)

print("404s that the structural gate reads as PERMANENT are never persisted")
CMP = "repos/o/r/compare/v1.0.0...v1.1.0"
for label, path in [("compare", CMP), ("git tree", TREE),
                    ("contents", "repos/o/r/contents/db/schema.sql?ref=v1.1.0"),
                    ("repo probe", "repos/o/r")]:
    f = Fake({})
    d = fresh(f)
    first = gc.get_json(path)
    again = gc.get_json(path)
    new_process()
    gc.get_json(path)
    check(f"{label} 404: memoised in-process, re-asked by the next process (not on disk)",
          first is again is gc.NOT_FOUND and len(f.calls) == 2, f.calls)
f = Fake({CMP: [ok({"files": [], "total_commits": 1})]})
d = fresh(f)
os.makedirs(d, exist_ok=True)
with open(os.path.join(d, f"e-{gc._key(CMP)}.json"), "w") as fh:   # written by the pre-fix code
    json.dump({"v": gc._SCHEMA, "path": CMP, "cls": gc.IMMUTABLE, "status": 404,
               "fetched": time.time()}, fh)
check("a compare 404 already on disk (pre-fix entry) is ignored and re-asked",
      gc.get_json(CMP) == {"files": [], "total_commits": 1} and len(f.calls) == 1, f.calls)
check("release-by-tag / release-list 404s ARE persisted (G3 fails closed on them)",
      gc.persist_404(REL) and gc.persist_404(LIST) and gc.persist_404("repos/o/r/releases/latest"))

print("an anonymous / foreign-bucket answer never writes the shared rate state")
# (a) the real urllib fallback marks its answers rate_ok=False
_real_uo = gc.urllib.request.urlopen


def _anon_403(req, timeout=None):
    import email.message
    hm = email.message.Message()
    for k, v in {"X-RateLimit-Limit": "60", "X-RateLimit-Remaining": "0",
                 "X-RateLimit-Reset": str(int(time.time()) + 2700),
                 "X-RateLimit-Resource": "core"}.items():
        hm[k] = v
    raise gc.urllib.error.HTTPError(req.full_url, 403, "rate limit", hm, None)


gc.urllib.request.urlopen = _anon_403
try:
    r = gc._urllib_fetch("https://api.github.com/repos/o/r", 5)
finally:
    gc.urllib.request.urlopen = _real_uo
check("urllib fallback answer is rate_ok=False", r.status == 403 and r.rate_ok is False, (r.status, r.rate_ok))
# (b) through get_json: gh gave no HTTP answer, the anonymous fallback is
# exhausted (limit 60, remaining 0) -> UNKNOWABLE, but the NEXT read is sent.
seq = [gc.Response(403, {"x-ratelimit-limit": "60", "x-ratelimit-remaining": "0",
                         "x-ratelimit-reset": str(int(time.time()) + 2700)},
                   b'{"message":"API rate limit exceeded"}', rate_ok=False),
       ok({"body": "x"})]
f = Fake({REL: list(seq)})
d = fresh(f)
check("anonymous 403 -> None", gc.get_json(REL) is None)
st = json.load(open(os.path.join(d, "rate.json"))) if os.path.exists(os.path.join(d, "rate.json")) else {}
check("... and rate.json records no block and no core bucket from it",
      not st.get("blocked_until") and "core" not in (st.get("resources") or {}), st)
check("... so the next (authenticated) read is still SENT", gc.get_json(REL) == {"body": "x"}
      and len(f.calls) == 2, f.calls)
# (b2) an env-token urllib answer (a 5000/h bucket, but not provably the gh
# token's) must not write the shared state either
f = Fake({REL: [gc.Response(403, {"x-ratelimit-limit": "5000", "x-ratelimit-remaining": "0",
                                  "x-ratelimit-reset": str(int(time.time()) + 2700)},
                            b'{"message":"API rate limit exceeded"}', rate_ok=False),
                ok({"body": "z"})]})
fresh(f)
gc.get_json(REL)
check("a rate_ok=False answer (env-token fallback) never blocks the gh token",
      gc.get_json(REL) == {"body": "z"} and len(f.calls) == 2, f.calls)
# (c) defence in depth: a 60/h bucket is ignored even if marked rate_ok
f = Fake({LIST: [gc.Response(200, {"x-ratelimit-limit": "60", "x-ratelimit-remaining": "5",
                                   "x-ratelimit-reset": str(int(time.time()) + 2700)}, b"[]")],
          REL: [ok({"body": "y"})]})
fresh(f)
gc.get_json(LIST)
check("a limit-60 bucket never trips the floor", gc.get_json(REL) == {"body": "y"} and len(f.calls) == 2,
      f.calls)

print("an unusable cache dir is reported, never silently uncached")
import io  # noqa: E402
import contextlib as _cl  # noqa: E402
fresh(Fake({}))
_real_euid = gc.os.geteuid
gc._WARNED.clear()
buf = io.StringIO()
gc.os.geteuid = lambda: 0
try:
    with _cl.redirect_stderr(buf):
        r1, r2 = gc.cache_dir(), gc.cache_dir()
finally:
    gc.os.geteuid = _real_euid
check("as root: no cache dir, ONE stderr warning naming the fix",
      r1 is None and r2 is None and buf.getvalue().count("WARNING") == 1
      and "never run" in buf.getvalue(), buf.getvalue())
gc._WARNED.clear()
buf = io.StringIO()
_real_uid = gc.os.getuid
gc.os.getuid = lambda: _real_uid() + 1
try:
    with _cl.redirect_stderr(buf):
        r1 = gc.cache_dir()
finally:
    gc.os.getuid = _real_uid
check("foreign-owned dir: refused WITH a warning", r1 is None and "owned by uid" in buf.getvalue(),
      buf.getvalue())
gc._WARNED.clear()

print("UNKNOWABLE is never cached")
for label, resp in [("network (no HTTP answer)", gc.Response(None)),
                    ("HTTP 502", gc.Response(502, {}, b"bad gateway")),
                    ("HTTP 403 forbidden (not a rate limit)", gc.Response(403, {}, b'{"message":"Forbidden"}'))]:
    f = Fake({REL: [resp, ok({"body": "later"})]})
    d = fresh(f)
    first = gc.get_json(REL)
    second = gc.get_json(REL)
    files = [x for x in os.listdir(d) if x.startswith("e-")] if os.path.isdir(d) else []
    check(f"{label}: None first, real answer on the retry, nothing memoised/stored in between",
          first is None and second == {"body": "later"} and len(f.calls) == 2, (first, second, f.calls))

print("rate floor short-circuit")
f = Fake({LIST: [ok([], remaining=250)], REL: [ok({"body": "x"})]})
fresh(f)
gc.get_json(LIST)                      # response reports remaining=250 < 300
r = gc.get_json(REL)
check("below the floor: UNKNOWABLE without calling GitHub", r is None and len(f.calls) == 1, f.calls)
os.environ["CBERG_GH_RATE_FLOOR"] = "200"
r = gc.get_json(REL)
check("floor is env-configurable (200 < 250 => request allowed)", r == {"body": "x"} and len(f.calls) == 2)
os.environ.pop("CBERG_GH_RATE_FLOOR")
gc._now = lambda: time.time() + 3700    # past the recorded reset
new_process()
f.routes["repos/o/r/other"] = [ok({"y": 1})]
check("floor lifts once the reset time has passed", gc.get_json("repos/o/r/other") == {"y": 1})

print("Retry-After / secondary rate limit back-off")
f = Fake({REL: [gc.Response(403, {"retry-after": "120"}, b'{"message":"You have exceeded a secondary rate limit"}'),
                ok({"body": "x"})],
          LIST: [ok([])]})
fresh(f)
check("403 secondary limit -> None", gc.get_json(REL) is None)
check("then NO request while Retry-After runs", gc.get_json(LIST) is None and len(f.calls) == 1, f.calls)
gc._now = lambda: time.time() + 121
check("request allowed after Retry-After", gc.get_json(REL) == {"body": "x"} and len(f.calls) == 2, f.calls)

f = Fake({REL: [gc.Response(403, {"x-ratelimit-remaining": "0",
                                  "x-ratelimit-reset": str(int(time.time()) + 900)},
                            b'{"message":"API rate limit exceeded"}')]})
fresh(f)
gc.get_json(REL)
gc._now = lambda: time.time() + 600
check("primary limit (remaining 0): blocked until X-RateLimit-Reset",
      gc.get_json("repos/o/r") is None and len(f.calls) == 1, f.calls)
gc._now = lambda: time.time() + 901
f.routes["repos/o/r"] = [ok({"id": 1})]
check("unblocked after reset", gc.get_json("repos/o/r") == {"id": 1})

f = Fake({"repos/o/r": [gc.Response(429, {}, b"")]})
fresh(f)
gc.get_json("repos/o/r")
st = json.load(open(os.path.join(os.environ["CBERG_GH_CACHE_DIR"], "rate.json")))
check("429 without headers backs off >= 60 s", st.get("blocked_until", 0) >= time.time() + 55, st)

print("file modes + no token on disk")
TOKEN = "fake-test-credential-NOT-A-TOKEN-0123"
os.environ["GITHUB_TOKEN"] = TOKEN
f = Fake({REL: [ok({"body": "x"}, etag='"t"')], LIST: [gc.Response(429, {"retry-after": "5"}, b"")]})
d = fresh(f)
gc.get_json(REL)
gc.get_json(LIST)
mode = stat.S_IMODE(os.stat(d).st_mode)
check("cache dir is 0700", mode == 0o700, oct(mode))
bad = [x for x in os.listdir(d) if stat.S_IMODE(os.stat(os.path.join(d, x)).st_mode) != 0o600]
check("every cache file is 0600", not bad, bad)
leak = [x for x in os.listdir(d) if TOKEN.encode() in open(os.path.join(d, x), "rb").read()]
check("the token value appears in no cache file", not leak, leak)
os.environ.pop("GITHUB_TOKEN")
check("an injected transport never uses the real cache dir",
      (os.environ.pop("CBERG_GH_CACHE_DIR"), gc.cache_dir())[1] is None)

print("legacy pass-through when the stdlib transport is monkeypatched")
gc.set_transport(None)
_real = subprocess.run
seen = []
subprocess.run = lambda args, *a, **k: (seen.append(args), subprocess.CompletedProcess(
    args, 1, "", "gh: Not Found (HTTP 404)"))[1]
try:
    check("patched subprocess -> legacy seam (gh api, no -i), 404 -> NOT_FOUND",
          gc.get_json("repos/o/r") is gc.NOT_FOUND and seen and "-i" not in seen[0], seen)
finally:
    subprocess.run = _real

print("single-flight across processes")
d = tempfile.mkdtemp(prefix="ghc-sf-")
counter = os.path.join(d, "calls")
child = textwrap.dedent(f"""
    import os, sys, time, json
    sys.path.insert(0, {str(LIB)!r})
    import github_cache as gc
    def t(path, timeout, etag=None):
        with open({counter!r}, "a") as f:
            f.write("x\\n")
        time.sleep(1.0)
        return gc.Response(200, {{"x-ratelimit-remaining": "4000"}}, b'{{"v": 1}}')
    gc.set_transport(t)
    print(json.dumps(gc.get_json("repos/o/r/git/trees/v9.9.9?recursive=1")))
""")
env = dict(os.environ, CBERG_GH_CACHE_DIR=os.path.join(d, "cache"))
procs = [subprocess.Popen([sys.executable, "-c", child], env=env, stdout=subprocess.PIPE, text=True)
         for _ in range(4)]
outs = [p.communicate(timeout=60)[0].strip() for p in procs]
n = len(open(counter).read().split()) if os.path.exists(counter) else 0
check("4 parallel processes, ONE request", n == 1, n)
check("all 4 got the payload", outs == ['{"v": 1}'] * 4, outs)

print("batched PR read: one GraphQL call, invalidated by a new headRefOid")


def gql_response(heads, files_more=False):
    nodes = [{"number": n, "headRefOid": h,
              "files": {"pageInfo": {"hasNextPage": files_more and n == 2},
                        "nodes": [{"path": f"kubernetes/apps/a/app{n}/hr.yaml", "additions": 1, "deletions": 1}]},
              "commits": {"pageInfo": {"hasNextPage": False},
                          "nodes": [{"commit": {"oid": h, "committedDate": "2026-12-01T00:00:00Z",
                                                "authoredDate": "2026-12-01T00:00:00Z"}}]}}
             for n, h in heads.items()]
    return gc.Response(200, {"x-ratelimit-remaining": "4900", "x-ratelimit-resource": "graphql"},
                       json.dumps({"data": {"repository": {"pullRequests": {
                           "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": nodes}}}}).encode())


gql_calls = []
state = {"heads": {1: "aaa", 2: "bbb", 3: "ccc"}, "files_more": False}


def fake_gql(query, variables, timeout):
    gql_calls.append(variables)
    return gql_response(state["heads"], state["files_more"])


fresh(Fake({}))
gc._GRAPHQL = fake_gql
gc.note_pr_heads([{"number": 1, "headRefOid": "aaa"}, {"number": 2, "headRefOid": "bbb"},
                  {"number": 3, "headRefOid": "ccc"}])
b1, b2, b3 = gc.pr_bundle(1), gc.pr_bundle(2), gc.pr_bundle(3)
check("three PRs answered by ONE batched call", len(gql_calls) == 1 and all([b1, b2, b3]), gql_calls)
check("files + commits shapes match `gh pr view --json files/commits`",
      b1["files"][0]["path"] == "kubernetes/apps/a/app1/hr.yaml"
      and b1["commits"][0]["committedDate"] == "2026-12-01T00:00:00Z", b1)
new_process()
gc.note_pr_heads([{"number": 1, "headRefOid": "aaa"}])
check("a second process reuses the batch from disk", gc.pr_bundle(1) and len(gql_calls) == 1, gql_calls)
new_process()
state["heads"][1] = "aaa2"                      # Renovate pushed a new commit to PR 1
gc.note_pr_heads([{"number": 1, "headRefOid": "aaa2"}, {"number": 2, "headRefOid": "bbb"}])
r = gc.pr_bundle(1)
check("a new headRefOid invalidates the cached batch (refetched)", len(gql_calls) == 2 and r
      and r["commits"][0]["oid"] == "aaa2", (gql_calls, r))
check("other PRs are served from the refreshed batch", gc.pr_bundle(2) and len(gql_calls) == 2)
new_process()
gc.note_pr_heads([{"number": 1, "headRefOid": "zzz"}])   # pushed AFTER the batch read
check("head still mismatching after one refetch -> None (caller goes live)",
      gc.pr_bundle(1) is None and len(gql_calls) == 3, gql_calls)
check("... and no second refetch in the same process", gc.pr_bundle(1) is None and len(gql_calls) == 3)
new_process()
check("an unlisted PR is never served from the batch", gc.pr_bundle(99) is None)
new_process()
state["files_more"] = True
state["heads"][1] = "aaa3"
gc.note_pr_heads([{"number": 1, "headRefOid": "aaa3"}, {"number": 2, "headRefOid": "bbb"}])
gc.pr_bundle(1)
check("a PR with > 100 files is NOT served from the batch (capped read)", gc.pr_bundle(2) is None)
new_process()
gc.note_pr_heads([{"number": 1, "headRefOid": "aaa3"}])
gc._now = lambda: time.time() + gc.PR_BATCH_TTL + 1
n0 = len(gql_calls)
gc.pr_bundle(1)
check("batch TTL (<= 10 min) forces a refetch even with matching heads",
      len(gql_calls) == n0 + 1 and gc.PR_BATCH_TTL <= 600)
gc._GRAPHQL = None

print()
if FAILURES:
    print(f"FAILED ({len(FAILURES)}): " + ", ".join(FAILURES))
    sys.exit(1)
print("all github_cache checks passed")
