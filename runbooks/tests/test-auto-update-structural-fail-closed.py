#!/usr/bin/env python3
"""Regression test: the PR lane's G3s structural gate FAILS CLOSED (F-d614133c).

Incident (2026-11-30, two dry-runs four minutes apart): with GitHub reachable,
PRs #554 and #505 were held on gate `structural` (a migration in the diff) and
#540 on `breaking`. With the `gh` core rate limit at 0/5000, the same three PRs
were rated verdict=safe with only a "(diff not inspected ... GitHub unreachable
... compare not attempted)" suffix: classify() set structural_checked=False and
fell through to G4. An apply run in that state would have merged migrations
unattended.

Must hold:
  * rate limit 0 on a migration-bearing PR => hold, gate structural-unverified,
    lane WAIT (transient: retried next window) — and EARNED autonomy does NOT
    lift it (a track record says nothing about this release's migrations);
  * the rate limit is simulated at the PROCESS edge (`gh api` exits non-zero
    with GitHub's 403 text, the direct HTTPS retry raises HTTP 403), so the
    seam's None-vs-404 mapping is part of what is tested;
  * CONTROL: the same PR with GitHub reachable holds on `structural` (the
    migration is real), and a resolved-CLEAN diff still reaches G4 (CI red =>
    gate ci; CI green => safe);
  * a PERMANENT gap (no source repository resolved) follows G3's rule for
    unreadable notes: PLAN unless the component earned autonomy, and then it
    lands with the gap named in the reason;
  * structural_signal() reports transient vs permanent from the seam's return
    values: 404 on every tag spelling => permanent; an unreadable compare =>
    transient.

Hermetic: no network, no cluster, no DSN. Run:
    python3 runbooks/tests/test-auto-update-structural-fail-closed.py
"""
from __future__ import annotations

import importlib.util
import io
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

for k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[k]
_REPO = Path(__file__).resolve().parents[2]
os.environ.setdefault("_MISE_ACTIVATED", "1")
os.environ.pop("SWEEP_PG_DSN", None)
sys.path.insert(0, str(_REPO / "runbooks"))
sys.path.insert(0, str(_REPO / "runbooks" / "lib"))
_s = importlib.util.spec_from_file_location("au_g3s_fail_closed", _REPO / "runbooks" / "auto-update.py")
au = importlib.util.module_from_spec(_s)
_s.loader.exec_module(au)  # type: ignore

FAILURES: list[str] = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {str(detail)[:400]}"))
    if not ok:
        FAILURES.append(name)


# ── GitHub, two ways: a route table (reachable) and a 0/5000 rate limit ─────
RELEASES = "repos/o/r/releases?per_page=100"
COMPARE = "repos/o/r/compare/v1.0.0...v1.1.0"
RELEASE_LIST = [{"tag_name": "v1.1.0", "prerelease": False},
                {"tag_name": "v1.0.0", "prerelease": False}]
MIGRATION_DIFF = {"total_commits": 4, "files": [
    {"filename": "src/app/models.py", "status": "modified", "patch": "+x = 1"},
    {"filename": "src/app/migrations/0042_add_column.py", "status": "added",
     "patch": "+class Migration:\n+    pass"}]}
CLEAN_DIFF = {"total_commits": 2, "files": [
    {"filename": "README.md", "status": "modified", "patch": "+hi"}]}

_REAL_GH = au._gh_api_json
_REAL_RUN = subprocess.run
_REAL_URLOPEN = urllib.request.urlopen


def reachable(routes):
    """GitHub answers: path in table => payload, else a definitive 404."""
    def fake(path, timeout=15):
        return routes[path] if path in routes else au._NOT_FOUND
    au._gh_api_json = fake
    subprocess.run = _REAL_RUN
    urllib.request.urlopen = _REAL_URLOPEN
    _reset()


def rate_limited():
    """`gh api` and the direct HTTPS fallback both get GitHub's 403
    rate-limit answer — the real `_gh_api_json` runs against them."""
    calls = {"gh": 0, "https": 0}

    def fake_run(args, *a, **k):
        if list(args[:2]) == ["gh", "api"]:
            calls["gh"] += 1
            return subprocess.CompletedProcess(
                args, 1, "", "gh: API rate limit exceeded for user ID 1. (HTTP 403)")
        raise AssertionError(f"unexpected subprocess in a hermetic test: {args!r}")

    def fake_urlopen(req, *a, **k):
        calls["https"] += 1
        raise urllib.error.HTTPError(getattr(req, "full_url", str(req)), 403,
                                     "rate limit exceeded", {}, io.BytesIO(b""))

    au._gh_api_json = _REAL_GH
    subprocess.run = fake_run
    urllib.request.urlopen = fake_urlopen
    _reset()
    return calls


def _reset():
    au._STRUCTURAL_CACHE.clear()
    au._RELEASES_CACHE.clear()


def restore():
    au._gh_api_json = _REAL_GH
    subprocess.run = _REAL_RUN
    urllib.request.urlopen = _REAL_URLOPEN


class Checker:
    def __init__(self, mapped=True):
        self.mapped = mapped

    def get_release_notes_project(self, dep):
        return ("o", "r") if (self.mapped and dep == "o/r") else None

    def get_chart_repo_info(self, *a, **k):
        return None

    def get_image_build_context(self, dep):
        return None


# ── the PR lane with every gate OTHER than G3s stubbed ──────────────────────
PR = {"number": 554, "title": "feat(container): update o/r ( 1.0.0 → 1.1.0 )",
      "labels": [{"name": "type/minor"}], "isDraft": False, "url": ""}
POLICY = {"deny": [], "age_waive": []}


def classify(checker=None, earned=(False, "no track record"), ci=(True, "green")):
    seen = {"ci": 0}

    def ci_state(n):
        seen["ci"] += 1
        return ci

    saved = (au.age_gate, au.ci_state, au.breaking_signal, au.pr_files,
             au.prerelease_hold, au.fast_lane.earned)
    try:
        au.age_gate = lambda *a, **k: None
        au.ci_state = ci_state
        # G3 prose passed (notes served from the version engine's cache, as in
        # the incident) — this test is about the DIFF gate behind it.
        au.breaking_signal = lambda *a, **k: ([], True)
        au.pr_files = lambda n: ["kubernetes/apps/default/widget/app/helmrelease.yaml"]
        au.prerelease_hold = lambda parsed: None
        au.fast_lane.earned = lambda policy, keys: earned
        return au.classify(dict(PR), POLICY, checker or Checker()), seen
    finally:
        (au.age_gate, au.ci_state, au.breaking_signal, au.pr_files,
         au.prerelease_hold, au.fast_lane.earned) = saved


def main() -> int:
    print(__doc__.strip().splitlines()[0])
    print()
    try:
        # ── CONTROL: GitHub reachable, the migration is real ─────────────────
        reachable({RELEASES: RELEASE_LIST, COMPARE: MIGRATION_DIFF})
        v, _ = classify()
        check("CONTROL: GitHub reachable — the migration PR holds on gate 'structural'",
              v["verdict"] == "hold" and v["gate"] == "structural"
              and "0042_add_column" in v["reason"], v)

        # ── THE INCIDENT: rate limit 0/5000 ──────────────────────────────────
        calls = rate_limited()
        v, seen = classify()
        check("rate limit 0: the migration PR is NOT safe — hold, gate structural-unverified",
              v["verdict"] == "hold" and v["gate"] == "structural-unverified", v)
        check("...lane WAIT (transient: re-checked next window, no plan dispatched)",
              v.get("lane") == "WAIT" and v.get("structural_unresolved") == "transient", v)
        check("...the reason names the gap and says TRANSIENT",
              "TRANSIENT" in v.get("reason", "") and "GitHub unreachable" in v.get("reason", ""), v)
        check("...G4 (CI) is never consulted for it", seen["ci"] == 0, seen)
        check("...and the rate limit really went through the seam (gh api AND the HTTPS retry)",
              calls["gh"] >= 1 and calls["https"] >= 1, calls)

        rate_limited()
        v, seen = classify(earned=(True, "5 green / 0 revert(s) in 90d"))
        check("rate limit 0 + EARNED autonomy: still held structural-unverified/WAIT "
              "(a track record does not vouch for this release's migrations)",
              v["verdict"] == "hold" and v["gate"] == "structural-unverified"
              and v.get("lane") == "WAIT", v)

        # ── CONTROL: a resolved-clean diff still reaches G4 ──────────────────
        reachable({RELEASES: RELEASE_LIST, COMPARE: CLEAN_DIFF})
        v, seen = classify(ci=(False, "check 'Flate Render Gate' failed"))
        check("CONTROL: a resolved CLEAN diff reaches G4 — red CI holds on gate 'ci'",
              v["verdict"] == "hold" and v["gate"] == "ci" and seen["ci"] == 1
              and v.get("structural_checked") is True, (v, seen))
        reachable({RELEASES: RELEASE_LIST, COMPARE: CLEAN_DIFF})
        v, seen = classify()
        check("CONTROL: a resolved CLEAN diff with green CI is safe/AUTO, no 'not inspected' note",
              v["verdict"] == "safe" and v.get("lane") == "AUTO" and seen["ci"] == 1
              and "not inspected" not in v["reason"], v)

        # ── PERMANENT gap: G3's rule (earned or PLAN) ────────────────────────
        reachable({})
        v, seen = classify(checker=Checker(mapped=False))
        check("no source repository + no earned autonomy => hold structural-unverified, lane PLAN",
              v["verdict"] == "hold" and v["gate"] == "structural-unverified"
              and v.get("lane") == "PLAN" and v.get("structural_unresolved") == "permanent"
              and seen["ci"] == 0, v)
        reachable({})
        v, seen = classify(checker=Checker(mapped=False), earned=(True, "4 green / 0 revert(s)"))
        check("no source repository + EARNED autonomy => lands (safe), gap and earned named",
              v["verdict"] == "safe" and seen["ci"] == 1 and "EARNED autonomy" in v["reason"]
              and "diff not inspected" in v["reason"], v)

        # ── structural_signal(): transient vs permanent from return values ───
        reachable({RELEASES: RELEASE_LIST})
        out = au.structural_signal(Checker(), "o/r", "1.1.0", cur_tag="1.0.0")
        check("404 on every tag spelling => unresolved, PERMANENT (transient=False)",
              len(out) == 4 and out[1] is False and out[3] is False, out)
        reachable({RELEASES: RELEASE_LIST, COMPARE: None})
        out = au.structural_signal(Checker(), "o/r", "1.1.0", cur_tag="1.0.0")
        check("an unknowable compare (None from the seam) => unresolved, TRANSIENT",
              len(out) == 4 and out[1] is False and out[3] is True, out)
        reachable({RELEASES: RELEASE_LIST, COMPARE: CLEAN_DIFF})
        out = au.structural_signal(Checker(), "o/r", "1.1.0", cur_tag="1.0.0")
        check("a complete read => resolved, transient=False",
              len(out) == 4 and out[1] is True and out[3] is False, out)
    finally:
        restore()

    print()
    if FAILURES:
        print(f"FAILED {len(FAILURES)}: {FAILURES}")
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
