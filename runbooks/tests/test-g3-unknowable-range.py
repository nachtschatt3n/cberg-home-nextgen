#!/usr/bin/env python3
"""Regression test: an UNKNOWABLE release-notes read is a hole in the G3 range,
never a clean release (review finding on the shared GitHub cache, 2026-12-12).

THE DEFECT. `fetch_release_notes()` folded "no release under any spelling" and
"could not ask GitHub" into the same None, and `breaking_signal()` skipped a
None tag with `continue`. So if ANY tag in cur..new returned a body, the whole
range counted as read and clean -- even when an intermediate release's notes
were never read. The shared cache (runbooks/lib/github_cache.py) makes that
mixed state the NORMAL case: some tags are served from disk while others are
refused by the cross-process rate floor without calling GitHub. Live shape:

  release list v1.1.0, v1.2.0, v1.3.0; v1.2.0 says "Breaking Changes: ...";
  list + v1.3.0 notes cached, v1.2.0 not; core remaining below the floor.
  OLD: breaking_signal -> ([], True)  "checked, clean"  -> Step 0 may merge
  NEW: breaking_signal -> ([], False) "notes not read"  -> held

The same hole existed in coverage.py's direct-bump range walk, which read an
unknowable skipped release as clean.

Hermetic: injected transport, scratch CBERG_GH_CACHE_DIR, no network, no gh.
Run: python3 runbooks/tests/test-g3-unknowable-range.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "runbooks/lib"))
os.environ["https_proxy"] = os.environ["HTTPS_PROXY"] = "http://127.0.0.1:9"  # no network
os.environ["CBERG_GH_CACHE_DIR"] = os.path.join(tempfile.mkdtemp(prefix="g3-unk-"), "cache")
os.environ.pop("CBERG_GH_RATE_FLOOR", None)

import github_cache as gc  # noqa: E402

_spec = importlib.util.spec_from_file_location("au", REPO / "runbooks/auto-update.py")
au = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(au)
cav = au._cav_module()

_cspec = importlib.util.spec_from_file_location("cov", REPO / "runbooks/coverage.py")
cov = importlib.util.module_from_spec(_cspec)
_cspec.loader.exec_module(cov)

FAILURES: list = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if not ok and detail else ""))
    if not ok:
        FAILURES.append(name)


class Checker:
    """Minimal checker: the REAL fetch_release_notes / release_notes_unknowable
    bound to a stub that maps every dep to GitHub project o/r."""
    def __init__(self):
        self.github_cache = {}

    def get_release_notes_project(self, dep):
        return ("o", "r")

    def get_repo_info_from_image(self, dep):
        return ("o", "r")

    def get_chart_repo_info(self, *a):
        return ("o", "r")

    def distro_notes_source(self, dep):
        return None


Checker.fetch_release_notes = cav.VersionChecker.fetch_release_notes
Checker._fetch_release_notes_api = cav.VersionChecker._fetch_release_notes_api
Checker.release_notes_unknowable = cav.VersionChecker.release_notes_unknowable

CALLS: list = []


def transport(path, timeout, etag=None):
    CALLS.append(path)
    h = {"x-ratelimit-resource": "core", "x-ratelimit-remaining": "4000",
         "x-ratelimit-limit": "5000", "x-ratelimit-reset": str(int(time.time()) + 3000)}
    if path.endswith("releases?per_page=100"):
        body = [{"tag_name": t, "prerelease": False} for t in ("v1.3.0", "v1.2.0", "v1.1.0")]
    elif path.endswith("releases/tags/v1.3.0"):
        body = {"body": "Bug fixes.", "prerelease": False, "published_at": "x"}
    elif path.endswith("releases/tags/v1.2.0"):
        body = {"body": "## Breaking Changes\n- removed the --foo flag; config key `bar` renamed",
                "prerelease": False, "published_at": "x"}
    else:
        return gc.Response(404, h, b"{}")
    return gc.Response(200, h, json.dumps(body).encode())


def new_process():
    gc.reset_memo()
    au._RELEASES_CACHE.clear()
    au.G3_UNKNOWABLE.clear()


def drop(path):
    fp = os.path.join(gc.cache_dir(), f"e-{gc._key(path)}.json")
    if os.path.exists(fp):
        os.unlink(fp)


def floor_on():
    gc._note_rate(gc.cache_dir(), {"x-ratelimit-resource": "core", "x-ratelimit-remaining": "250",
                                   "x-ratelimit-limit": "5000",
                                   "x-ratelimit-reset": str(int(time.time()) + 3000)})


def floor_off():
    gc._note_rate(gc.cache_dir(), {"x-ratelimit-resource": "core", "x-ratelimit-remaining": "4000",
                                   "x-ratelimit-limit": "5000",
                                   "x-ratelimit-reset": str(int(time.time()) + 3000)})


gc.set_transport(transport)
DEP = "ghcr.io/o/r"
REL12 = "repos/o/r/releases/tags/v1.2.0"

print("auto-update.py breaking_signal over cur..new")
new_process()
live = au.breaking_signal(Checker(), DEP, "v1.3.0", cur_tag="v1.1.0")
check("live read: the skipped release's breaking note HOLDS",
      live[0] and "[skipped release v1.2.0]" in live[0][0] and live[1] is True, live)

# Fresh process: list + target notes cached, the intermediate's are NOT,
# and the shared rate floor is active.
drop(REL12)
new_process()
floor_on()
n0 = len(CALLS)
out = au.breaking_signal(Checker(), DEP, "v1.3.0", cur_tag="v1.1.0")
check("floor-blocked intermediate: NOT 'checked, clean' (resolved=False)",
      out == ([], False), out)
check("... and the floor really sent no request", len(CALLS) == n0, CALLS[n0:])
check("... and the hole is recorded for coverage.py", (DEP, "v1.3.0") in au.G3_UNKNOWABLE)

new_process()
floor_on()
c = Checker()
check("release_notes_unknowable() says so for the floor-blocked tag",
      c.fetch_release_notes("o", "r", "v1.2.0") is None and c.release_notes_unknowable("o", "r", "v1.2.0"))
# v9.9.9 is uncached, so under the floor it is ALSO unknowable -- assert that,
# then lift the floor and assert the definitive-404 case.
check("an uncached tag under the floor is unknowable too",
      c.fetch_release_notes("o", "r", "v9.9.9") is None and c.release_notes_unknowable("o", "r", "v9.9.9"))
floor_off()
new_process()
c = Checker()
check("a definitive 404 under every spelling is NOT unknowable",
      c.fetch_release_notes("o", "r", "v9.9.9") is None
      and not c.release_notes_unknowable("o", "r", "v9.9.9"))

new_process()
out = au.breaking_signal(Checker(), DEP, "v1.3.0", cur_tag="v1.1.0")
check("floor lifted: the range is read again and the breaking note holds",
      out[0] and out[1] is True, out)

print("an exception from the notes fetcher is unknowable, not skipped")


class Raising(Checker):
    def fetch_release_notes(self, owner, repo, tag):
        if tag == "v1.2.0":
            raise TimeoutError("boom")
        return Checker.fetch_release_notes(self, owner, repo, tag)


new_process()
out = au.breaking_signal(Raising(), DEP, "v1.3.0", cur_tag="v1.1.0")
check("fetch exception on an intermediate => resolved=False", out == ([], False), out)

print("a checker without release_notes_unknowable keeps its old behaviour")


class Legacy:
    github_cache: dict = {}

    def get_release_notes_project(self, dep):
        return ("o", "r")

    def distro_notes_source(self, dep):
        return None

    def fetch_release_notes(self, owner, repo, tag):
        return {"body": "Bug fixes."} if tag == "v1.3.0" else None


new_process()
check("fake checker (no unknowable signal): None is still 'no notes'",
      au.breaking_signal(Legacy(), DEP, "v1.3.0", cur_tag="v1.1.0") == ([], True))

print("coverage.py direct-bump range walk")
cov._AU_MOD = au
cov._G3_CACHE.clear()
item = {"kind": "image", "component": "", "image_repo": DEP, "current": "v1.1.0",
        "target": "v1.3.0", "type": "minor"}

drop(REL12)
new_process()
cov._CHECKER = Checker()
cov._G3_CACHE.clear()
floor_on()
st, note = cov._g3_range_gate(item)
check("floor-blocked skipped release across a minor => 'unreadable' (holds unless earned)",
      st == "unreadable" and "v1.2.0" in note, (st, note))

new_process()
cov._CHECKER = Checker()
cov._G3_CACHE.clear()
item_patch = dict(item, current="v1.1.0", target="v1.1.3", type="patch")


def tr_patch(path, timeout, etag=None):
    if path.endswith("releases?per_page=100"):
        h = {"x-ratelimit-remaining": "4000", "x-ratelimit-limit": "5000"}
        return gc.Response(200, h, json.dumps([{"tag_name": t, "prerelease": False}
                                               for t in ("v1.1.3", "v1.1.2", "v1.1.1", "v1.1.0")]).encode())
    return transport(path, timeout, etag)


gc.set_transport(tr_patch)              # (also resets the in-process memo)
drop("repos/o/r/releases?per_page=100")
os.environ["CBERG_GH_RATE_FLOOR"] = "0"
gc._get_json("repos/o/r/releases?per_page=100", 15)   # list cached while the floor is off
os.environ.pop("CBERG_GH_RATE_FLOOR")
new_process()
cov._CHECKER = Checker()
floor_on()
st, note = cov._g3_range_gate(item_patch)
check("within a patch line the documented asymmetry holds: 'n/a', never 'clean'",
      st == "n/a" and "unreadable" in note, (st, note))

gc.set_transport(transport)
drop("repos/o/r/releases?per_page=100")
floor_off()
new_process()
cov._CHECKER = Checker()
cov._G3_CACHE.clear()
st, note = cov._g3_range_gate(item)
check("floor lifted: the skipped breaking release is found ('breaking')", st == "breaking", (st, note))

gc.set_transport(None)
print()
if FAILURES:
    print(f"FAILED ({len(FAILURES)}): " + ", ".join(FAILURES))
    sys.exit(1)
print("all G3 unknowable-range checks passed")
