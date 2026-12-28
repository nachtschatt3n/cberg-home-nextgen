#!/usr/bin/env python3
"""Regression test: a PR the update engine holds is never filed as AUTO, and G3
finds the release notes of mise pins and monorepo charts (2026-12-28).

Before: 25 PRs were held as "release notes could not be read" because the
project was guessed wrong (`aqua:helm/helm` -> owner `aqua:helm`, `spegel` ->
`spegel/spegel`), and coverage.py filed 7 of them as AUTO because a PR existed,
so nothing applied them and nobody planned them.

The controls matter as much as the fixes: a chart that moves its appVersion, a
release body without content, and a release list that does not reach back to the
running version must all stay UNVERIFIED.

Hermetic: GitHub is faked at the one seam. Run directly with python3.
"""
import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "runbooks"))


def load(name, rel):
    spec = importlib.util.spec_from_file_location(name, REPO / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


cov = load("cov", "runbooks/coverage.py")
au = cov._auto_update_module()
cav = au._cav_module()
FAILED = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {detail}"))
    if not ok:
        FAILED.append(name)


CLEAN = "Desc.\n\n## What's Changed\n* [x] Fix a typo by @a\n"
BREAK = "## Breaking changes\n- The config format changed; migrate first.\n"


class Checker(cav.VersionChecker):
    def __init__(self, notes):
        super().__init__(str(REPO))
        self.notes, self.asked = notes, []

    def fetch_release_notes(self, owner, repo, tag):
        self.asked.append((owner, repo, tag))
        b = self.notes.get(tag)
        return {"body": b, "prerelease": False, "published_at": ""} if b else None


def world(releases, chart_yaml_patch=None, extra=()):
    """Fake the GitHub seam. `releases` is a list of pages of tag names."""
    au._RELEASES_CACHE.clear(); au._STRUCTURAL_CACHE.clear(); au.G3_UNKNOWABLE.clear()

    def api(path, timeout=15):
        if "/releases?" in path:
            page = int(path.split("&page=")[1]) if "&page=" in path else 1
            return [{"tag_name": t} for t in releases[page - 1]] if page <= len(releases) else []
        if "/compare/" in path:
            files = [{"filename": "charts/grafana/Chart.yaml", "status": "modified",
                      "patch": chart_yaml_patch}] + list(extra)
            return {"files": files, "total_commits": 1}
        return au._NOT_FOUND
    au._gh_api_json = api


print("resolver")
ck = Checker({})
check("aqua: prefix is not part of the owner",
      au._owner_repo(ck, "aqua:helm/helm") == ("helm", "helm"))
check("node, actions-runner and spegel resolve to the real project",
      [au._owner_repo(ck, d) for d in ("node", "ghcr.io/actions/actions-runner", "spegel")]
      == [("nodejs", "node"), ("actions", "runner"), ("spegel-org", "spegel")])
check("the grafana CHART source does not capture the grafana IMAGE",
      au._chart_source("grafana") and au._chart_source("docker.io/grafana/grafana") is None)
check("another chart's tag never strips to a version",
      au._strip_prefix("grafana-mcp-0.48.0", "grafana-") is None
      and au._strip_prefix("grafana-14.7.1", "grafana-") == "14.7.1")

print("chart release notes")
R = [["loki-14.7.2", "grafana-14.7.2", "grafana-mcp-14.7.1", "grafana-14.7.1", "grafana-14.7.0"]]
world(R)
ck = Checker({"grafana-14.7.2": CLEAN, "grafana-14.7.1": CLEAN})
check("clean target and clean skipped release -> checked, clean",
      au.breaking_signal(ck, "grafana", "14.7.2", "14.7.0") == ([], True))
check("...reading only this chart's tags",
      {t for _, _, t in ck.asked} == {"grafana-14.7.2", "grafana-14.7.1"}, str(ck.asked))
world(R)
found, _ = au.breaking_signal(Checker({"grafana-14.7.2": CLEAN, "grafana-14.7.1": BREAK}),
                              "grafana", "14.7.2", "14.7.0")
check("a breaking change in a SKIPPED chart release still holds", bool(found))
world(R)
check("a body that is only the chart description is not 'checked'",
      au.breaking_signal(Checker({"grafana-14.7.1": "The leading tool for metrics."}),
                         "grafana", "14.7.1", "14.7.0") == ([], False))
world([["grafana-14.7.2", "grafana-14.7.1"]])
check("a release list that does not reach the running version is unread",
      au.breaking_signal(Checker({"grafana-14.7.2": CLEAN, "grafana-14.7.1": CLEAN}),
                         "grafana", "14.7.2", "14.7.0")[1] is False)
world([["loki-%d.0.0" % i for i in range(100)], R[0]])
check("...and the second page is read before giving up",
      au.breaking_signal(Checker({"grafana-14.7.2": CLEAN, "grafana-14.7.1": CLEAN}),
                         "grafana", "14.7.2", "14.7.0") == ([], True))

print("chart diff")
SAME = "-version: 14.7.0\n+version: 14.7.1\n appVersion: 13.3.2"
MOVE = SAME + "\n-appVersion: 13.3.2\n+appVersion: 13.4.0"
world(R, SAME, [{"filename": "charts/loki/migrations/1.sql", "status": "added"}])
sig, ok, note, _ = au.structural_signal(ck, "grafana", "14.7.1", "14.7.0")
check("same appVersion, another chart's migration ignored -> clean", (sig, ok) == ([], True), note)
world(R, MOVE)
sig, ok, note, transient = au.structural_signal(ck, "grafana", "14.7.1", "14.7.0")
check("a moved appVersion is NOT verified, permanently",
      (ok, transient) == (False, False) and "appVersion" in note, note)
world(R, None)
check("an unreadable Chart.yaml is NOT verified",
      au.structural_signal(ck, "grafana", "14.7.1", "14.7.0")[1] is False)

print("coverage routing")
ITEM = {"component": "spegel", "namespace": "kube-system", "kind": "chart",
        "current": "1.8.2", "target": "1.8.3", "type": "patch"}
PRS = {"spegel": [cov._pr_record("703", "spegel")]}


def lane(hold):
    return cov.assign_lane(dict(ITEM), {"deny": []}, PRS, [], pr_hold=lambda n: hold)


check("control: an unheld PR stays AUTO", lane(None)[0] == "AUTO", str(lane(None)))
l = lane({"gate": "breaking-unverified", "lane": "PLAN", "reason": "notes unread"})
check("a PR held as unverified becomes a PLAN item", l[0] == "PLAN" and "#703" in l[1], str(l))
check("...and is not mistaken for one that already has a plan", not l[1].startswith("plan exists"))

print("0.x minor")


def pr(title, label):
    return {"number": 1, "title": title, "labels": [{"name": "type/" + label}]}


r = au.classify(pr("feat(container): update foo/bar ( 0.15.9 → 0.16.2 )", "minor"), {"deny": []}, ck)
check("a 0.x minor is held by the engine too", r["verdict"] == "hold" and "0.x" in r["reason"], str(r))
au.age_gate = lambda *a, **k: ("age", "stop here")
r = au.classify(pr("fix(container): update foo/bar ( 0.15.9 → 0.15.10 )", "patch"), {"deny": []}, ck)
check("control: a 0.x patch passes that rule", r["gate"] == "age", str(r))

au.list_renovate_prs = lambda: [{"number": n} for n in (1, 2, 3, 4)]
au.load_policy = lambda: {}
au.classify = lambda pr, pol, chk: {
    1: {"verdict": "hold", "gate": "breaking", "lane": "PLAN"},
    2: {"verdict": "hold", "gate": "age", "lane": "WAIT"},
    3: {"verdict": "hold", "gate": "policy", "lane": "PLAN"},
    4: {"verdict": "hold", "gate": "structural-unverified", "lane": "WAIT"}}[pr["number"]]
f = cov.engine_pr_holds()
check("only holds that waiting cannot clear are routed to a plan",
      [bool(f(str(n))) for n in (1, 2, 3, 4)] == [True, False, False, False])


def boom():
    raise RuntimeError("gh down")


au.list_renovate_prs = boom
check("GitHub down -> no hold invented", cov.engine_pr_holds()("1") is None)

print(f"\n{'FAILED: ' + ', '.join(FAILED) if FAILED else 'all passed'}")
sys.exit(1 if FAILED else 0)
