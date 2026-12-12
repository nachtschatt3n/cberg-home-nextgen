#!/usr/bin/env python3
"""GitHub API budget of the update tooling, measured against a FAKE `gh`.

2026-12-12: twelve agents running auto-update.py / maintenance-plan.py /
coverage.py drained the one shared 5000/h token to zero (also 2026-11-30).
Each run made ~200 REST calls plus one `gh pr view` per PR and per field, and
nothing survived the process. This suite drives the REAL scripts (auto-update
.py's `_gh_api_json` seam, check-all-versions' `fetch_release_notes`, the PR
helpers) with a fake `gh` first on PATH that logs every invocation, and pins
the budget:

  A. the same path read 3x in one run           -> ONE gh call
  B. the same path in a second PROCESS           -> ZERO gh calls (disk cache)
  C. release notes for a tag that exists only
     as `v<tag>`, read again by a new process    -> no calls the second time
  D. pr_files + newest_commit_age for 3 PRs      -> ONE GraphQL call, ZERO
                                                    `gh pr view`; same answers
                                                    as the per-PR calls; a new
                                                    headRefOid refetches
  E. a 403 rate limit with Retry-After           -> the NEXT read sends nothing
  F. no token value ever reaches the cache dir

Every case A-E FAILS on the pre-cache scripts (verified 2026-12-12 against
HEAD 26dc616c6): there, each read is a fresh `gh` call and every PR field a
separate `gh pr view`. Hermetic: fake gh, temp cache dir, and HTTPS pointed at
a dead proxy so even the legacy urllib fallback cannot reach the network.

Run: python3 runbooks/tests/test-github-api-budget.py
"""
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

RUNBOOKS = Path(__file__).resolve().parents[1]
TMP = Path(tempfile.mkdtemp(prefix="gh-budget-"))
BIN, LOG, ROUTES = TMP / "bin", TMP / "gh.log", TMP / "routes.json"
CACHE = TMP / "cache"
TOKEN = "fake-budget-credential-NOT-A-TOKEN-9f8e"

FAKE_GH = textwrap.dedent(r'''
    #!PYTHON
    import json, os, sys
    a = sys.argv[1:]
    with open(os.environ["FAKEGH_LOG"], "a") as f:
        f.write(json.dumps(a) + "\n")
    R = json.load(open(os.environ["FAKEGH_ROUTES"]))
    def emit(status, body, hdrs, inc):
        reason = {200: "OK", 304: "Not Modified", 403: "Forbidden", 404: "Not Found"}.get(status, "X")
        if inc:
            h = {"X-Ratelimit-Remaining": "4321", "X-Ratelimit-Reset": "4102444800",
                 "X-Ratelimit-Resource": "core", "X-Echo-Env": os.environ.get("GITHUB_TOKEN", "")}
            h.update(hdrs)
            sys.stdout.write(f"HTTP/2.0 {status} {reason}\n")
            for k, v in h.items():
                sys.stdout.write(f"{k}: {v}\n")
            sys.stdout.write("\n")
        if status == 200 or inc:
            sys.stdout.write(json.dumps(body))
        if status >= 300:
            sys.stderr.write(f"gh: {reason} (HTTP {status})\n")
            sys.exit(1)
        sys.exit(0)
    if a[:1] == ["api"]:
        inc = "-i" in a
        if "graphql" in a:
            emit(200, R["graphql"], {"X-Ratelimit-Resource": "graphql"}, inc)
        path = [x for x in a[1:] if x.startswith("repos/")][0]
        r = R.get(path)
        if r is None:
            emit(404, {"message": "Not Found"}, {}, inc)
        emit(r["status"], r.get("body"), r.get("headers", {}), inc)
    if a[:2] == ["pr", "list"]:
        print(json.dumps(R["prlist"])); sys.exit(0)
    if a[:2] == ["pr", "view"]:
        fields = a[a.index("--json") + 1].split(",")
        pr = R["pr:" + a[2]]
        print(json.dumps({k: pr[k] for k in fields if k in pr})); sys.exit(0)
    if a[:2] == ["auth", "token"]:
        print("fake-cli-credential-NOT-A-TOKEN"); sys.exit(0)
    sys.exit(0)   # --version, auth status
''').replace("#!PYTHON", "#!" + sys.executable).lstrip()

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}" + (f"  [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILURES.append(name)


def calls(pred=lambda a: True):
    if not LOG.exists():
        return []
    return [a for a in (json.loads(x) for x in LOG.read_text().splitlines()) if pred(a)]


def api_calls(sub=""):
    return calls(lambda a: a[:1] == ["api"] and "graphql" not in a and any(sub in x for x in a))


def routes(r):
    ROUTES.write_text(json.dumps(r))


def commits(*dates):
    return [{"oid": f"c{i}", "committedDate": d, "authoredDate": d} for i, d in enumerate(dates)]


BASE_ROUTES = {
    "repos/o/r/releases?per_page=100": {"status": 200, "body": [{"tag_name": "v1.2.3"}],
                                        "headers": {"Etag": 'W/"rl1"'}},
    "repos/o/r/releases/tags/v1.2.3": {"status": 200, "body": {"body": "notes", "prerelease": False,
                                                               "published_at": "2026-12-01T00:00:00Z"}},
    "repos/o/r/git/trees/v1.2.3?recursive=1": {"status": 200, "body": {"tree": [], "truncated": False}},
    "repos/o/limited": {"status": 403, "body": {"message": "You have exceeded a secondary rate limit"},
                        "headers": {"Retry-After": "300"}},
    "prlist": [{"number": n, "title": f"feat(container): update app{n} ( 1.0.0 → 1.0.1 )",
                "labels": [], "headRefOid": f"head{n}"} for n in (1, 2, 3)],
    "graphql": {"data": {"repository": {"pullRequests": {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [{"number": n, "headRefOid": f"head{n}",
                   "files": {"pageInfo": {"hasNextPage": False},
                             "nodes": [{"path": f"kubernetes/apps/ns/app{n}/app/helmrelease.yaml",
                                        "additions": 1, "deletions": 1}]},
                   "commits": {"pageInfo": {"hasNextPage": False},
                               "nodes": [{"commit": c} for c in commits("2026-12-01T00:00:00Z",
                                                                         f"2026-12-0{n + 1}T00:00:00Z")]}}
                  for n in (1, 2, 3)]}}}},
}
for n in (1, 2, 3):
    BASE_ROUTES[f"pr:{n}"] = {"files": [{"path": f"kubernetes/apps/ns/app{n}/app/helmrelease.yaml",
                                         "additions": 1, "deletions": 1}],
                              "commits": commits("2026-12-01T00:00:00Z", f"2026-12-0{n + 1}T00:00:00Z")}

BIN.mkdir(parents=True)
(BIN / "gh").write_text(FAKE_GH)
(BIN / "gh").chmod(0o755)
routes(BASE_ROUTES)
os.environ.update({
    "PATH": f"{BIN}{os.pathsep}{os.environ.get('PATH', '')}",
    "FAKEGH_LOG": str(LOG), "FAKEGH_ROUTES": str(ROUTES),
    "CBERG_GH_CACHE_DIR": str(CACHE), "GITHUB_TOKEN": TOKEN,
    "https_proxy": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9",
})
os.environ.pop("GH_TOKEN", None)

CHILD = textwrap.dedent(f"""
    import importlib.util, json, sys
    spec = importlib.util.spec_from_file_location("au", {str(RUNBOOKS / 'auto-update.py')!r})
    au = importlib.util.module_from_spec(spec); spec.loader.exec_module(au)
    op = sys.argv[1]
    if op == "api":
        print(json.dumps(au._gh_api_json(sys.argv[2]) is not None))
    elif op == "notes":
        ck = au._load_version_checker()
        print(json.dumps(ck.fetch_release_notes("o", "r", sys.argv[2])))
    elif op == "prs":
        au.list_renovate_prs()
        print(json.dumps([[au.pr_files(n), round(au.newest_commit_age_hours(n) or -1)] for n in (1, 2, 3)]))
""")


def child(*args):
    p = subprocess.run([sys.executable, "-c", CHILD, *args], capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        print(p.stderr[-2000:])
    return json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else None


spec = importlib.util.spec_from_file_location("au_budget", RUNBOOKS / "auto-update.py")
au = importlib.util.module_from_spec(spec)
spec.loader.exec_module(au)

print("A. duplicate reads in one run")
TREE = "repos/o/r/git/trees/v1.2.3?recursive=1"
for _ in range(3):
    au._gh_api_json(TREE)
check("3 reads of the same path -> ONE gh call", len(api_calls("git/trees")) == 1, api_calls("git/trees"))

print("B. a second process")
check("child got the answer", child("api", TREE) is True)
check("second process -> ZERO new gh calls (served from disk)",
      len(api_calls("git/trees")) == 1, api_calls("git/trees"))

print("C. release notes")
n0 = len(api_calls("releases/tags"))
first = child("notes", "1.2.3")
n1 = len(api_calls("releases/tags"))
again = child("notes", "1.2.3")
n2 = len(api_calls("releases/tags"))
check("notes found via the `v` spelling", (first or {}).get("body") == "notes", first)
check("same answer from the second process", again == first)
check("second process -> ZERO release-tag calls", n2 == n1 and n1 > n0, (n0, n1, n2))

print("D. batched PR reads")
pv0, gq0 = len(calls(lambda a: a[:2] == ["pr", "view"])), len(calls(lambda a: "graphql" in a))
got = child("prs")
pv1, gq1 = len(calls(lambda a: a[:2] == ["pr", "view"])), len(calls(lambda a: "graphql" in a))
# the same answers the per-PR path gives (computed from the pr:<n> routes)
from datetime import datetime, timezone  # noqa: E402
want = [[[f"kubernetes/apps/ns/app{n}/app/helmrelease.yaml"],
         round((datetime.now(timezone.utc) - datetime.fromisoformat(f"2026-12-0{n + 1}T00:00:00+00:00"))
               .total_seconds() / 3600)] for n in (1, 2, 3)]
check("files + newest-commit age identical to the per-PR `gh pr view` answers", got == want, (got, want))
check("3 PRs x 2 fields -> ZERO `gh pr view` calls", pv1 == pv0, pv1 - pv0)
check("... and ONE GraphQL call", gq1 - gq0 == 1, gq1 - gq0)
child("prs")
check("a second process reuses the batch (no GraphQL, no pr view)",
      len(calls(lambda a: "graphql" in a)) == gq1 and len(calls(lambda a: a[:2] == ["pr", "view"])) == pv1)
r = json.loads(ROUTES.read_text())
r["prlist"][0]["headRefOid"] = "head1-pushed"
node = r["graphql"]["data"]["repository"]["pullRequests"]["nodes"][0]
node["headRefOid"] = "head1-pushed"
node["commits"]["nodes"].append({"commit": {"oid": "c9", "committedDate": "2026-12-09T00:00:00Z",
                                            "authoredDate": "2026-12-09T00:00:00Z"}})
r["pr:1"]["commits"].append({"oid": "c9", "committedDate": "2026-12-09T00:00:00Z",
                             "authoredDate": "2026-12-09T00:00:00Z"})
routes(r)
got2 = child("prs")
age1 = round((datetime.now(timezone.utc) - datetime(2026, 12, 9, tzinfo=timezone.utc)).total_seconds() / 3600)
check("a new push (new headRefOid) is NOT answered from the cached batch",
      got2 and got2[0][1] == age1, (got2, age1))
routes(BASE_ROUTES)

print("E. rate limit back-off")
check("403 secondary rate limit -> None (UNKNOWABLE)", au._gh_api_json("repos/o/limited") is None)
before = len(api_calls())
v = au._gh_api_json("repos/o/r/releases?per_page=100")
check("the next read sends NOTHING while Retry-After runs, and is UNKNOWABLE",
      v is None and len(api_calls()) == before, (v, len(api_calls()) - before))

print("F. no token on disk")
leaks = []
if CACHE.is_dir():
    for f in CACHE.iterdir():
        if TOKEN.encode() in f.read_bytes() or b"fake-cli-credential-NOT-A-TOKEN" in f.read_bytes():
            leaks.append(f.name)
    check("cache dir is 0700", stat.S_IMODE(CACHE.stat().st_mode) == 0o700)
check("no token value in any cache file", not leaks, leaks)

print()
if FAILURES:
    print(f"FAILED ({len(FAILURES)}): " + ", ".join(FAILURES))
    sys.exit(1)
print("GitHub API budget pinned")
