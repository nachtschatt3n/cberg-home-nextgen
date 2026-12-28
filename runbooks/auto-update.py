#!/usr/bin/env python3
"""auto-update — merge SAFE Renovate PRs at Step 0 of a maintenance window.

The maintenance-window-agent calls this to keep the cluster current
WITHOUT the operator hand-merging every patch/minor bump. It is a strict,
deny-by-default classifier: an open Renovate PR is merged only when every
gate passes, and only ever on the scheduled run.

Gates (all must pass) — see runbooks/auto-update-policy.yaml:
  G1 type     : update_type in {patch, minor}  (major/digest/unknown → hold)
  G2 policy   : depName not blocked by a deny rule (operator knowledge that a
                component is risky regardless of semver — e.g. affine, mariadb)
  G3 breaking : NO breaking-change signal in the PR's target release notes.
                Reuses check-all-versions.py's fetch_release_notes +
                detect_breaking_changes, so a "patch-but-breaking" bump
                (affine 0.27.3 env→config.json) is caught even if a human
                forgot to deny-list it.
  G3s struct  : NO migration/schema signal in the DIFF between the current
                and target tags (F-ea1000ff). G3 reads release-note PROSE, so
                it holds when upstream writes "breaking" and passes when
                upstream does not; this companion reads the compare API for
                files ADDED under a migrations directory and for a bumped
                SCHEMA_VERSION-style constant. A positive signal holds; an
                unreadable diff FAILS CLOSED (F-d614133c): a transient gap
                (rate limit, unreachable) holds as `structural-unverified`
                in lane WAIT and is re-checked next window; a permanent one
                (no source repo, no git tags) lands only with earned
                autonomy, else PLAN — G3's rule for unreadable notes.
  G5 age      : the TARGET RELEASE is at least `minimum_release_age_hours`
                old (policy; operator set 48h). Supply-chain cooldown:
                poisoned releases are usually yanked within days, so an
                unattended merge WAITS unless the bump is security-driven
                (CVE fixes merge at age 0 — a known-bad current version
                outranks an unknown-new one).
                Measured from the UPSTREAM release timestamp of the target
                version (GitHub release published_at, else the registry tag
                publish date). Until 2026-09-04 it was measured from the
                PR's newest Renovate commit — but fast-shipping upstreams
                (n8n releases every ~1-2 days) force-push the PR on every
                retarget, resetting that clock: PR #210 starved 9 days
                without ever being "48h old". The cooldown defends against
                a poisoned RELEASE, so the release's own age is the honest
                measure; a retarget still restarts the clock because the
                NEW target release is itself young. When the upstream date
                cannot be determined we FALL BACK to the PR's newest commit
                (the stricter measure — fail-closed) and say so in the log.
                Unknown age on both measures HOLDS — a cooldown that cannot
                be proven has not elapsed.
  G4 ci       : PR mergeable + EVERY check in the PR's rollup green. No
                check is required BY NAME and none is ignored by name. The
                render check is the "Flate Render Gate" job of
                .github/workflows/flux-local.yaml (flate renders every
                HelmRelease/Kustomization on each PR; the EOL flux-local test
                job was retired 2026-09-23, F-6b1dd22b), so a green rollup
                means the manifest actually renders. A check run already on
                a PR's head SHA outlives the job that produced it, so a
                retired-and-red check keeps holding that PR until a fresh run
                (reopen/rebase) — the hold reason names that case.

APPLY GUARD — merges + git ops run ONLY when BOTH hold:
  * --apply is passed, AND
  * SWEEP_TRIGGER=cron  (or AUTO_UPDATE_APPLY=1 for an explicit operator run).
Otherwise this is a dry-run that only prints the classification. That keeps a
manual `operation sweep` read-only, matching the sweep contract.

After the safe batch merges: git pull → flux reconcile the affected
kustomizations → POST-APPLY HEALTH GATE. If Flux fails to reconcile or a
workload in an affected namespace regresses, the batch is auto-reverted
(git revert + push) and a critical finding + alert is raised. One restart of
an UNTOUCHED, listed control-plane container may be cleared as etcd/apiserver
churn under a strict evidence rule (runbooks/auto-update-churn-components.yaml,
evaluate_churn_restart; plan 6.1, approval A8, 2026-12-08).

Usage:
    python3 runbooks/auto-update.py                 # dry-run report (default)
    python3 runbooks/auto-update.py --apply         # apply (needs cron trigger)
    AUTO_UPDATE_APPLY=1 python3 runbooks/auto-update.py --apply   # force apply
    python3 runbooks/auto-update.py --json           # machine-readable report

Exit codes: 0 = ok (nothing to do, or applied + healthy), 2 = applied then
reverted (a merge regressed and was rolled back), 1 = hard error.
"""
from __future__ import annotations

import argparse
import fnmatch
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent.resolve() / "lib"))
import fast_lane  # noqa: E402  (shared with coverage.py — ONE definition of both fast lanes)
import update_risk  # noqa: E402  (graded risk model — breaking evidence, protection, lanes)
import github_cache  # noqa: E402  (shared cross-process GitHub read cache + rate floor)

SCRIPT_DIR = Path(__file__).parent.resolve()
REPO_ROOT = SCRIPT_DIR.parent
POLICY_PATH = SCRIPT_DIR / "auto-update-policy.yaml"
RANK = {"patch": 0, "minor": 1, "major": 2}
SAFE_TYPES = {"patch", "minor"}
RECONCILE_WAIT_S = int(os.environ.get("AUTO_UPDATE_RECONCILE_WAIT", "150"))


# The REAL stdout, captured before --json mode reroutes sys.stdout. Only the
# machine-readable payload is ever written here.
_JSON_OUT = sys.stdout


def log(*a):
    # progress → stderr, so stdout stays pure JSON under --json (the sweep
    # orchestrator parses stdout).
    print(*a, flush=True, file=sys.stderr)


def emit_json(result) -> None:
    """Write the ONLY thing --json mode may put on stdout.

    `log()` alone was not enough to keep that promise: FindingsWriter prints its
    auto-close/incomplete diagnostics (`==> …`) with a plain `print`, and in the
    sweep — the one context that parses this — SWEEP_PG_DSN is set, so those
    lines land on stdout AHEAD of the payload. maintenance-plan.py's `get_held()`
    then failed `json.loads` on every single run and silently reported
    `0 held update(s)` forever. Fixing the contract at the source beats teaching
    each caller to strip banners: any future library print is caught too.
    """
    print(json.dumps(result, indent=2), file=_JSON_OUT, flush=True)


def run(cmd, timeout=60, check=False):
    """Thin subprocess wrapper returning (rc, stdout, stderr)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        if check and p.returncode != 0:
            raise RuntimeError(f"{' '.join(cmd)} -> rc={p.returncode}: {p.stderr.strip()}")
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"


# ── load check-all-versions' breaking-change engine (hyphenated filename) ────
def _load_version_checker():
    spec = importlib.util.spec_from_file_location(
        "check_all_versions", SCRIPT_DIR / "check-all-versions.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    return mod.VersionChecker(str(REPO_ROOT), github_token=token)


# ── policy ───────────────────────────────────────────────────────────────────
def load_policy():
    """Return policy dict. Fail-safe: unreadable policy → deny everything."""
    if not POLICY_PATH.exists():
        log(f"!! policy file missing ({POLICY_PATH}); denying ALL as a safe default")
        return {"_deny_all": True, "deny": [], "deny_managers": []}
    try:
        return yaml.safe_load(POLICY_PATH.read_text()) or {}
    except Exception as e:
        log(f"!! policy file unparseable ({e}); denying ALL as a safe default")
        return {"_deny_all": True, "deny": [], "deny_managers": []}


def _match_anywhere(dep, pat):
    """Deny globs match ANYWHERE in the dep path, so `siderolabs/*` still blocks
    `ghcr.io/siderolabs/installer` despite the registry prefix. Over-matching is
    the safe direction for a deny-list — it only sends more PRs to human review,
    never lets an unwanted one merge."""
    return any(fnmatch.fnmatch(dep, g) for g in (pat, f"*{pat}", f"{pat}*", f"*{pat}*"))


def policy_rule(policy, dep, update_type):
    """The deny rule that BLOCKS (dep, update_type), else None. First matching
    rule decides (kept in lockstep with coverage.py::deny_rule_for)."""
    if policy.get("_deny_all"):
        return {"reason": "policy unavailable — deny-all fail-safe"}
    for rule in policy.get("deny", []) or []:
        pat = rule.get("match", "")
        if not pat or not _match_anywhere(dep, pat):
            continue
        mx = rule.get("max")
        if mx is None or RANK.get(update_type, 99) > RANK.get(mx, -1):
            return rule
        # Matched and permitted => decisive ALLOW; stop scanning.
        return None
    return None


def policy_block(policy, dep, update_type):
    """Return a reason string if a deny rule blocks (dep, update_type), else None."""
    rule = policy_rule(policy, dep, update_type)
    if rule is None:
        return None
    mx = rule.get("max")
    if mx is None:
        return rule.get("reason", f"blocked by deny rule {rule.get('match')!r}")
    return f"{rule.get('reason','')} (allows ≤{mx}, this is {update_type})"


def rule_lane(policy, dep, update_type):
    """`lane:` of the blocking deny rule ('weekend-attended' | 'plan'), else None."""
    rule = policy_rule(policy, dep, update_type)
    if rule is None:
        return None
    return str(rule.get("lane") or "plan").lower()


def rule_gate(policy, dep, update_type):
    """Name of the POST-APPLY INTEGRATION GATE a matching deny rule requires for
    updates it still ALLOWS (`post_apply_gate:`), else None. Unlike rule_lane this
    reads the rule even when it does not block this update type."""
    if policy.get("_deny_all"):
        return None
    for rule in policy.get("deny", []) or []:
        pat = rule.get("match", "")
        if pat and _match_anywhere(dep, pat):
            return rule.get("post_apply_gate")
    return None


HA_GATE = SCRIPT_DIR / "lib" / "ha-integration-gate.py"


def ha_gate_snapshot(path):
    """(ok, detail): snapshot every HA config entry + entity state BEFORE a merge."""
    rc, out, err = run([sys.executable, str(HA_GATE), "snapshot", "--out", str(path)], timeout=180)
    return rc == 0, (out or err).strip()[-300:]


def ha_gate_compare(path, settle=600):
    """(ok, detail): compare AFTER the bump has rolled. Exit 1 = regression,
    2 = unreadable: BOTH are not-ok (fail closed)."""
    rc, out, err = run([sys.executable, str(HA_GATE), "compare", "--snapshot", str(path),
                        "--settle", str(settle)], timeout=settle + 240)
    return rc == 0, (out + err).strip()[-1500:]


HA_VOICE_GATE = SCRIPT_DIR / "lib" / "ha-voice-link-gate.py"
HA_VOICE_CFG = SCRIPT_DIR / "ha-voice-link.yaml"


def voice_gate_applies(dep):
    """True when merging/reverting this dep restarts Home Assistant, so the
    mandatory voice-link step (owner decision 2026-12-12) must follow. Read from
    ha-voice-link.yaml `restart_triggers.images`, independent of the deny rules:
    a rule order change must not be able to drop the step. An unreadable config
    answers True for anything naming home-assistant (fail toward the check)."""
    try:
        cfg = yaml.safe_load(HA_VOICE_CFG.read_text()) or {}
        pats = ((cfg.get("restart_triggers") or {}).get("images")) or []
    except Exception:  # noqa: BLE001
        pats = []
    if not pats:
        return "home-assistant/home-assistant" in str(dep)
    return any(fnmatch.fnmatch(str(dep), p) for p in pats)


def ha_voice_gate(not_before, after_rollback=False):
    """(rc, detail) of the voice-link step: wait 6.5 min after the HA start the
    merge/revert caused, check the four satellites, press only a listed restart
    button of a device without a link (max 2), re-check. rc 0 PASS/REPAIRED,
    1 FAIL (=> revert), 2 UNKNOWN (=> notified, never a blind revert). The gate
    notifies the operator itself (--notify)."""
    cmd = [sys.executable, str(HA_VOICE_GATE), "run", "--apply", "--notify",
           "--not-before", not_before] + (["--after-rollback"] if after_rollback else [])
    rc, out, err = run(cmd, timeout=3600)
    return rc, (out + err).strip()[-1500:]


def digest_class(policy, dep):
    """('stateless'|'stateful'|'unclassified', why) for a same-tag digest bump.
    Stateful wins over stateless; anything unlisted is unclassified (=> PLAN)."""
    dp = policy.get("digest_bumps") or {}
    for e in dp.get("stateful") or []:
        if _match_anywhere(dep, e.get("match", "")):
            return "stateful", e.get("reason", "stateful engine")
    n = fast_lane.norm_repo(dep)
    forms = {n}
    head, _, tail = n.partition("/")
    if tail and ("." in head or ":" in head):
        forms.add(tail)                      # drop a registry host
    for g in dp.get("stateless") or []:
        if str(g).strip().lower() in forms:  # EXACT, never substring
            return "stateless", "stateless/idempotent image: a same-tag rebuild carries no data migration"
    return "unclassified", "image not listed in policy digest_bumps — cannot tell whether a rebuild is data-bearing"


# ── PR discovery + parse ─────────────────────────────────────────────────────
def pr_files(number):
    """Paths a PR changes, or None when unknowable.

    Served from the run's ONE batched read of every open PR (github_cache.
    pr_bundle) when that read carries the head this run listed; otherwise the
    live per-PR call, exactly as before."""
    b = github_cache.pr_bundle(number)
    if b is not None:
        return [f["path"] for f in b["files"]]
    rc, out, _ = run(["gh", "pr", "view", str(number), "--json", "files"], timeout=45)
    if rc != 0:
        return None
    try:
        return [f["path"] for f in json.loads(out or "{}").get("files", [])]
    except Exception:
        return None


def path_block(policy, files):
    """Reason string when a deny rule's `paths` globs match a file the PR
    changes, else None. For rules a depName cannot express: Renovate keys a
    shared image (`redis`) on ONE depName across every consumer, so a
    consumer-specific hold (`*sure-redis*`) is only visible in the FILES.
    `files is None` (unknowable) with any path rule present HOLDS — a rule
    that cannot be evaluated must not read as a pass."""
    rules = [r for r in (policy.get("deny") or []) if r.get("paths")]
    if not rules:
        return None
    if files is None:
        return "PR file list unreadable — path-scoped deny rules cannot be evaluated (fail-safe hold)"
    for rule in rules:
        for pat in rule.get("paths") or []:
            hit = next((f for f in files if fnmatch.fnmatch(f, pat)), None)
            if hit:
                return (f"{rule.get('reason', 'blocked by path rule')} "
                        f"[path rule {rule.get('match')!r}: PR changes {hit}]")
    return None


def list_renovate_prs():
    rc, out, err = run([
        "gh", "pr", "list", "--author", "app/renovate", "--state", "open",
        "--json", "number,title,labels,isDraft,mergeable,mergeStateStatus,url,headRefName,headRefOid",
        "--limit", "100",
    ], timeout=45)
    if rc != 0:
        raise RuntimeError(f"gh pr list failed: {err.strip()}")
    prs = json.loads(out or "[]")
    # The LIVE list is the invalidation source for the batched per-PR read: a
    # PR is answered from the batch only while its headRefOid matches this.
    github_cache.note_pr_heads(prs)
    return prs


# Renovate emits two title shapes in this repo, both of which must be
# attributable to exactly ONE component and ONE full target version.
#
#  (A) SPANNED — `.github/renovate.json5` sets a custom `commitMessageExtra`
#      of "( {{currentVersion}} → {{newVersion}} )" for the docker/helm/
#      github-release packageRules. Example:
#          feat(container): update postgres ( 17.9 → 17.11 )
#
#  (B) BARE — any dep NOT covered by one of those packageRules falls back to
#      Renovate's DEFAULT commitMessageExtra, which renders
#      "to {{newValue}}" (or "to v{{newMajor}}" for a major). Example:
#          feat(container): update busybox to v1.38.0
#      PR #205 was a genuine, green, version-only patch bump that got held
#      purely because shape (B) has no "( x → y )" span. The current version
#      is simply not in the title for this shape — that is a Renovate
#      rendering fact, not a signal that the bump is unattributable.
#
# SAFETY (memory: feedback_version_attribution — never bump from an unlabeled
# version line). Shape (B) is only accepted when BOTH hold:
#   1. the dep is a SINGLE token (no spaces) — so a grouped title such as
#      "update Flux Operator group to v1.2.3" can never match, and
#   2. the target is a FULL version with at least one dot ("1.38.0", "v1.38"),
#      never a bare major ("v2"). Renovate renders majors as "to v<major>",
#      which names no concrete target — exactly the unattributable case, and
#      majors are held by the update_type gate anyway.
# `cur` is therefore UNKNOWN for shape (B); it is reported as such rather
# than guessed, and nothing downstream gates on it (the safe/unsafe decision
# comes from the PR's update-type LABEL, not from diffing cur→new).
# Conventional-commit prefix Renovate puts in front of every title, with the
# optional `!` it appends to a MAJOR (`feat(container)!: Update x ( 1 → 2 )`).
_PREFIX_RE = re.compile(r"^\s*[\w-]+(?:\([^)]*\))?(?P<bang>!)?:\s*")
_TITLE_RE = re.compile(
    r"update\s+(?P<dep>.+?)\s+\(\s*(?P<cur>\S+)\s*(?:→|->|to)\s*(?P<new>\S+)\s*\)",
    re.IGNORECASE)
_TITLE_BARE_RE = re.compile(
    r"update\s+(?P<dep>\S+(?:\s+\S+)??)(?:\s+docker\s+tag)?\s+to\s+"
    r"(?P<new>v?\d+(?:\.\d+)+[\w.+-]*)\s*$", re.IGNORECASE)
# A title that names a dep and NO version at all: `Update postgres`,
# `update flate group (minor)`, `update python`. Renovate renders these for
# grouped PRs and for a branch that spans several version lines.
_TITLE_DEPONLY_RE = re.compile(
    r"update\s+(?P<dep>.+?)(?:\s+\((?P<paren>[a-z, ]+)\))?\s*$", re.IGNORECASE)
_DIGEST_RE = re.compile(r"^(?:sha256:)?[0-9a-f]{7,64}$")


def _is_digest(v) -> bool:
    """A bare hex digest prefix (Renovate renders `( 65a65fc → 63bb298 )` for a
    same-tag rebuild)."""
    return bool(_DIGEST_RE.match(str(v or "")))


def _digest_pair(cur, new) -> bool:
    """Both ends digests AND at least one contains an a-f letter, so a pair of
    all-numeric build numbers is never mistaken for a rebuild (a real digest
    prefix of 7 hex chars is all-numeric only ~1 time in 1500 per side)."""
    return _is_digest(cur) and _is_digest(new) and bool(re.search(r"[a-f]", f"{cur}{new}"))


def _is_grouped(dep: str) -> bool:
    return bool(re.search(r"\bgroup\b", dep, re.IGNORECASE)) or "," in dep or " and " in dep.lower()


def parse_pr(pr):
    """Classify a Renovate title into dep/cur/new + the REAL update type.

    Returns a dict with `dep`, `cur`, `new`, `update_type` plus flags:
      cur_known   False when Renovate did not render the current version
      grouped     several deps behind one PR (never auto-applied blind)
      versionless the title names no version at all (cur/new are "?")
      digest_only both ends are image digests: a same-tag rebuild
      breaking_marker  the `!` conventional-commit marker was present
    `{'parse_error': ...}` ONLY when not even a dependency name can be read.

    update_type precedence: `!` marker or a major label => major (a title the
    old parser rejected as "unparseable" is, in fact, a MAJOR — a PLAN-lane
    item with a precise reason); then minor/patch/security labels; then digest
    (both ends digests); else unknown. A label that DISAGREES with a `!`
    marker resolves to the more dangerous reading.
    """
    raw = pr.get("title", "") or ""
    labels = [l["name"].lower() for l in pr.get("labels", [])]

    def has(k):
        return k in labels or f"type/{k}" in labels

    pm = _PREFIX_RE.match(raw)
    bang = bool(pm and pm.group("bang"))
    title = raw[pm.end():] if pm else raw

    m = _TITLE_RE.search(title)
    cur = None
    versionless = False
    if m:
        dep, cur, new = m.group("dep").strip(), m.group("cur"), m.group("new")
    else:
        m = _TITLE_BARE_RE.search(title)
        if m:
            dep, new = m.group("dep").strip(), m.group("new")
        else:
            m = _TITLE_DEPONLY_RE.search(title)
            if not m or not m.group("dep").strip():
                return {"parse_error": "title names no dependency (no `update <dep>` clause)"}
            dep, new, versionless = m.group("dep").strip(), "?", True
    grouped = _is_grouped(dep)
    digest_only = (not versionless) and cur is not None and _digest_pair(cur, new)

    if bang or has("major"):
        utype = "major"
    elif has("minor"):
        utype = "minor"
    elif has("patch"):
        utype = "patch"
    elif has("security"):
        utype = "security"
    elif digest_only:
        utype = "digest"
    else:
        utype = "unknown"
    return {
        "dep": dep,
        # None (not "") when Renovate did not render the current version, so
        # the report shows "?" instead of implying a known 0-length version.
        "cur": cur if cur is not None else "?",
        "cur_known": cur is not None,
        "new": new,
        "update_type": utype,
        "grouped": grouped,
        "versionless": versionless,
        "digest_only": digest_only,
        "breaking_marker": bang,
    }


# ── G3 breaking-change scan (best-effort, reuses version engine) ─────────────
_AQUA_RE = re.compile(r"^aqua:([^/\s]+)/([^/\s]+)$", re.IGNORECASE)


def _chart_source(dep):
    """(owner, repo, tag prefix, chart dir) for a chart released from a charts
    monorepo (check-all-versions.py CHART_NOTES_SOURCES), else None. Exact name
    only: an image path such as `docker.io/grafana/grafana` never matches."""
    try:
        return _cav_module().CHART_NOTES_SOURCES.get(str(dep).strip().lower())
    except Exception:
        return None


def _strip_prefix(tag, prefix):
    """`grafana-14.7.1` -> `14.7.1`; None for another chart's tag (also
    `grafana-mcp-0.48.0`, whose remainder does not start with a digit)."""
    if not prefix:
        return tag
    t = str(tag)
    rest = t[len(prefix):] if t.startswith(prefix) else ""
    return rest if re.match(r"v?\d", rest) else None


# Monorepo release lists are shared by every chart, so one page need not reach
# back to the version we run. Pages read before the range counts as unreadable.
_CHART_RELEASE_PAGES = 5


def _notes_have_content(body):
    """False for a release body that only repeats the chart description (no
    list item, no heading): there is nothing in it that was 'checked'."""
    return bool(re.search(r"^\s*(?:[-*+]\s+\S|\d+\.\s+\S|#{1,6}\s+\S)", str(body or ""), re.MULTILINE))


def _owner_repo(checker, dep):
    """(owner, repo) on GitHub for a dep, or None. Image first, then chart.

    Images go through the checker's RELEASE-NOTES resolver, which consults the
    git-tracked IMAGE_RELEASE_NOTES_PROJECTS map before deriving a project
    from the registry path (F-d6f1b7c7: `memgraph/memgraph-mage` derives a
    project that does not exist; its notes live in memgraph/memgraph). This
    is G3's resolver and the release-range walk's; G5's age measure keeps its
    own (registry-dated) path on purpose.
    """
    try:
        owner_repo = None
        src = _chart_source(dep)
        if src:
            return src[0], src[1]
        # `aqua:<owner>/<repo>` is a mise tool pin; the prefix names the
        # registry, not the owner (`aqua:helm/helm` is github.com/helm/helm).
        m = _AQUA_RE.match(str(dep))
        if m:
            return m.group(1), m.group(2)
        # A slash-less dep is normally a CHART name — except an official
        # Docker Hub image listed in the notes map (`redis`, 2026-09-27),
        # which would otherwise fall through to the chart lookup and never
        # resolve.
        if "/" in dep or _in_notes_map(dep):
            owner_repo = checker.get_release_notes_project(dep)
        if not owner_repo:
            owner_repo = checker.get_chart_repo_info(dep.split("/")[-1], "", "")
        return owner_repo
    except Exception:
        return None


def _vt(tag):
    """(a, b, c, ...) numeric tuple for a tag, or None. `v` and any
    `-suffix`/`+build` are dropped, exactly like the version report does."""
    t = str(tag or "").lstrip("vV").split("-")[0].split("+")[0].split("@")[0]
    nums = [int(x) for x in re.findall(r"\d+", t)]
    return tuple(nums) if nums else None


def _cmp_pad(a, b):
    n = max(len(a), len(b), 3)
    return a + (0,) * (n - len(a)), b + (0,) * (n - len(b))


_RELEASES_CACHE: dict = {}

# Definitive HTTP 404 from GitHub, as distinct from "unknowable". A missing
# repository, tag or compare range is a fact the caller can act on (skip the
# next spelling, stop probing); an auth wall, a rate limit or a network
# failure is not. Callers that do not care treat it like None.
_NOT_FOUND = object()


def _gh_api_json(path: str, timeout: int = 15):
    """Parsed JSON for a GitHub REST `path` (`repos/o/r/...`), `_NOT_FOUND`
    for a definitive HTTP 404, or None when UNKNOWABLE.

    ONE seam for every GitHub read in this file (releases, compare, trees,
    contents), so a test fakes all of them in one place and no lane can
    disagree with another about what GitHub said. Since 2026-12-12 it routes
    through runbooks/lib/github_cache.py: a persistent cross-process cache
    (immutable reads 7 d, release notes 1 h, mutable reads 30 min + ETag
    revalidation), a rate floor, single-flight locking and in-run memoisation.
    The tri-state is unchanged: the cache stores ONLY bodies and definitive
    404s, and returns None (never a cached guess) for anything UNKNOWABLE —
    network error, rate limit, 5xx, or the rate floor reached (F-d614133c).
    Transport is still `gh api` first, then a direct request with
    GITHUB_TOKEN/GH_TOKEN when gh produced no HTTP answer at all.
    """
    data = github_cache.get_json(path, timeout)
    if data is github_cache.NOT_FOUND:
        return _NOT_FOUND
    return data


def github_releases(checker, dep, timeout: int = 15):
    """[(tag, is_prerelease)] newest-first for `dep`'s GitHub repo, or None.

    None means UNKNOWABLE (no repo mapping, no `gh`, API error) — callers must
    not read it as "no releases".
    """
    key = str(dep)
    if key in _RELEASES_CACHE:
        return _RELEASES_CACHE[key]
    _RELEASES_CACHE[key] = None
    owner_repo = _owner_repo(checker, dep)
    if not owner_repo:
        return None
    owner, repo = owner_repo
    path = f"repos/{owner}/{repo}/releases?per_page=100"
    data = _gh_api_json(path, timeout)
    if data is _NOT_FOUND or not isinstance(data, list):
        return None
    if _chart_source(dep):
        data = list(data)
        for page in range(2, _CHART_RELEASE_PAGES + 1):
            if len(data) < 100 * (page - 1):
                break
            more = _gh_api_json(f"{path}&page={page}", timeout)
            if more is _NOT_FOUND or not isinstance(more, list):
                return None     # a hole in the list is not a short list
            data += more
    out = [(str(d.get("tag_name") or ""), bool(d.get("prerelease")))
           for d in data if d.get("tag_name")]
    _RELEASES_CACHE[key] = out
    return out


def release_tags_between(checker, dep, cur_tag, new_tag, timeout: int = 15):
    """(tags_strictly_between, note) — the releases a hop LEAPFROGS, or (None, why).

    F-51728488: G3 read the TARGET tag's notes alone, so a breaking change
    announced in a release we skip over was never evaluated. Live instance:
    paperless-ngx 3.1.3 -> 3.2.1 skips 3.2.0, whose notes carry "update
    ng-select to v24, handle breaking changes" — the gate read as a
    breaking-change check while being a breaking-change check for exactly one
    version. Pre-releases are excluded: they are not on the upgrade path.

    `None` is UNKNOWABLE and must never be read as "nothing was skipped".
    """
    a, b = _vt(cur_tag), _vt(new_tag)
    if not a or not b:
        return None, f"unparseable version pair ({cur_tag} -> {new_tag})"
    a, b = _cmp_pad(a, b)
    rels = github_releases(checker, dep, timeout)
    if rels is None:
        return None, f"release list for {dep} unreadable"
    n = max(len(a), len(b), 3)

    def pad(t):
        return tuple(t) + (0,) * (n - len(t)) if len(t) < n else tuple(t)

    lo, hi = pad(a), pad(b)
    between = []
    src = _chart_source(dep)
    prefix = src[2] if src else ""
    if prefix and not any(pad(_vt(v) or (0,)) == lo for v in
                          (_strip_prefix(tag, prefix) for tag, _pre in rels) if v):
        return None, (f"release list for {dep} does not reach back to {cur_tag} — "
                      f"releases in between may be missing")
    for tag, pre in rels:
        if pre:
            continue
        bare = _strip_prefix(tag, prefix)
        t = _vt(bare) if bare else None
        if not t:
            continue
        tp = pad(t)
        if lo < tp < hi:
            between.append(tag)
    ordered = sorted(set(between), key=lambda x: pad(_vt(_strip_prefix(x, prefix)) or (0,)))
    return ordered, (f"{len(ordered)} intermediate release(s) read between "
                     f"{cur_tag} and {new_tag}")


# items the graded reader looked at and CLEARED, keyed (dep, target) — evidence for the reason line
CLEARED: dict = {}
# (dep, new_tag) whose breaking_signal() read hit an UNKNOWABLE release-notes
# fetch (rate limit, network, the shared rate floor). coverage.py's range walk
# reads this to tell "skipped release unreadable" from "skipped release clean".
G3_UNKNOWABLE: set = set()


def breaking_signal(checker, dep, new_tag, cur_tag=None, utype=None, corpus=None, policy=None):
    """Return (list_of_breaking_notes, resolved_bool). Empty list + resolved=True
    means 'checked, clean'. resolved=False means notes couldn't be fetched.

    When `cur_tag` is supplied the scan covers the whole RANGE cur..new, not
    the target tag alone (F-51728488) — a breaking change announced in a
    release the hop leapfrogs is exactly as breaking as one in the target.
    An unreadable release LIST degrades to the single-tag scan and says so via
    resolved=False, preserving this gate's documented asymmetry.

    Images whose notes are NOT GitHub releases (alpine, python — see
    check-all-versions.py DISTRO_RELEASE_NOTES) are read from their
    first-party source instead, over the same cur..new range. Without this
    every such bump was "release notes unavailable" by construction.
    """
    distro = _distro_source(checker, dep)
    if distro:
        return _distro_breaking_signal(checker, dep, new_tag, cur_tag)
    owner_repo = _owner_repo(checker, dep)
    if not owner_repo:
        return [], False
    owner, repo = owner_repo
    # A build-flavour suffix the RELEASE tag does not carry (redis
    # `8.10.2-alpine` is release `8.10.2`; check-all-versions.py
    # IMAGE_TAG_FLAVOUR_SUFFIXES) is stripped for the target read only.
    rel_tag = new_tag
    try:
        rel_tag = _CAV_RELEASE_TAG(dep, new_tag)
    except Exception:
        rel_tag = new_tag
    chart = _chart_source(dep)
    if chart:
        rel_tag = chart[2] + str(new_tag).lstrip("vV")
    tags, resolved_range = [rel_tag], True
    if cur_tag and str(cur_tag) not in ("", "?"):
        between, _why = release_tags_between(checker, dep, cur_tag, new_tag)
        if between is None:
            resolved_range = False
        else:
            tags = between + [rel_tag]
    found, any_resolved, unknowable = [], False, []
    for tag in tags:
        try:
            notes = checker.fetch_release_notes(owner, repo, tag)
        except Exception:
            unknowable.append(tag)
            continue
        try:
            if notes is None and _notes_unknowable(checker, owner, repo, tag):
                # 2026-12-12: an UNKNOWABLE read (rate limit, network, the
                # shared rate floor) is a hole in the range, not a release
                # without notes. Skipping it let one readable tag declare the
                # whole cur..new range "checked, clean" -- and with a shared
                # cache, mixed cached/floor-blocked ranges are the normal case.
                unknowable.append(tag)
                continue
            if not notes or not notes.get("body"):
                continue
            if chart and not _notes_have_content(notes["body"]):
                resolved_range = False      # published, but it says nothing
                continue
            any_resolved = True
            # GRADED read (update_risk): a bare "Breaking Changes" heading lists
            # nothing and does not hold; each listed item is acked / proven
            # untouched / blocking. Only BLOCKING items are returned.
            res = update_risk.assess_notes(
                notes["body"], dep=dep, version=tag, utype=utype, corpus=corpus,
                acks=(policy or {}).get("breaking_ack"))
            CLEARED.setdefault((dep, new_tag), []).extend(res["cleared"])
            for d in res["blocking"]:
                found.append(d if tag == rel_tag else f"[skipped release {tag}] {d}")
        except Exception:
            continue
    if unknowable:
        G3_UNKNOWABLE.add((str(dep), str(new_tag)))
    return found, bool(any_resolved and resolved_range and not unknowable)


def _notes_unknowable(checker, owner, repo, tag) -> bool:
    """check-all-versions.py's release_notes_unknowable(); False for a checker
    without it (test fakes), which keeps their documented behaviour."""
    try:
        fn = getattr(checker, "release_notes_unknowable", None)
        return bool(fn(owner, repo, tag)) if fn else False
    except Exception:
        return True


def _cav_module():
    """check-all-versions.py as a module, loaded once by path (its
    module-level maps/helpers, as opposed to the VersionChecker instance)."""
    global _CAV_MOD
    if _CAV_MOD is None:
        spec = importlib.util.spec_from_file_location(
            "cberg_cav_tags", SCRIPT_DIR / "check-all-versions.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)  # type: ignore
        _CAV_MOD = m
    return _CAV_MOD


def _CAV_RELEASE_TAG(dep, tag):
    """check-all-versions.py's release_tag_for()."""
    return _cav_module().release_tag_for(dep, tag)


def _in_notes_map(dep):
    try:
        m = _cav_module()
        return m._image_map_key(dep) in m.IMAGE_RELEASE_NOTES_PROJECTS
    except Exception:
        return False


_CAV_MOD = None


def _distro_source(checker, dep):
    """'alpine'/'python' when `dep` reads its notes from a non-GitHub source."""
    try:
        fn = getattr(checker, "distro_notes_source", None)
        return fn(dep) if fn else None
    except Exception:
        return None


def _distro_breaking_signal(checker, dep, new_tag, cur_tag=None):
    """G3 for a DISTRO_RELEASE_NOTES image. The fetcher reads the whole range
    cur..new itself (every Alpine post naming a release in the range; every
    Python "What's New" page the hop enters, or the target minor's "Notable
    changes in X.Y.N" sections for a patch hop), so there is no separate
    release-list walk. Unfetchable => ([], False), the same "not read" G3
    reports for a GitHub project it cannot reach."""
    try:
        notes = checker.fetch_distro_release_notes(dep, cur_tag, new_tag)
    except Exception:
        return [], False
    if not notes or not notes.get("body"):
        return [], False
    return list(checker.detect_breaking_changes(notes["body"], "minor") or []), True


def distro_range_read(checker, dep):
    """True when G3 for `dep` already covers the whole cur..new RANGE, so the
    GitHub release-list range walk has nothing to add (and could only report
    "unreadable" — these projects publish no GitHub releases)."""
    return bool(_distro_source(checker, dep))


def _build_context(checker, dep):
    """Repository-relative build-context prefix for `dep`, or None."""
    src = _chart_source(dep)
    if src:
        return src[3]
    try:
        fn = getattr(checker, "get_image_build_context", None)
        ctx = fn(dep) if fn else None
    except Exception:
        ctx = None
    if not ctx:
        return None
    ctx = str(ctx).strip().lstrip("./").strip("/")
    return (ctx + "/") if ctx else None


def _in_context(path, ctx):
    return ctx is None or str(path or "").startswith(ctx)


# ── G3s: the STRUCTURAL companion gate — the DIFF, not the prose ─────────────
# WHY THIS EXISTS (F-ea1000ff, 2026-09-20). G3 reads release-note PROSE. It
# therefore holds when upstream happens to write the word "breaking" and
# passes when upstream does not — the presence of the hazard and the presence
# of the sentence are two different things. In the measured case the held
# bump's stated reason was a frontend-dependency note that could not touch the
# workload's data path, while the SAME diff carried a new database migration
# and a bumped search-index schema constant: a blocking full-index rebuild at
# container start plus a migration on the app's database, with nobody
# watching had the prose been one adjective quieter. The hold was correct by
# accident. This gate asks the question the prose cannot answer: WHAT CHANGED
# in the tree between the two tags.
#
# Two structural signals, both mechanical and both cheap to state:
#   * a file ADDED under a migrations directory — django/alembic/rails/prisma/
#     flyway/liquibase layouts and the plain `migrations/`, at any depth
#     (prisma nests `migrations/<stamp>/migration.sql`);
#   * an ADDED line assigning an UPPER-CASE `*_VERSION` / `*_REVISION`
#     constant whose stem names a schema, index, database, migration or
#     storage format — the `SCHEMA_VERSION = 2` shape. Comparisons (`==`) and
#     documentation/test paths are excluded.
#
# The compare API caps its file list at 300, and the measured diff was exactly
# that size — sorted by path, with the migration and the schema file sitting
# AFTER the 300th entry. So a truncated compare is NOT read as "nothing more":
# the two git trees are diffed for the path signal (no cap) and the changed
# files whose NAME suggests a schema or version constant are fetched for the
# constant signal, bounded by _TREE_FETCH_CAP; anything beyond that bound is
# reported as an incomplete scan, never as clean.
#
# A POSITIVE signal holds. An unreadable diff is returned as `resolved=False`
# with the reason and a `transient` flag. Until 2026-12-12 the PR lane did NOT
# hold on it — it relied on CI + policy and annotated the verdict — and at a
# 0/5000 GitHub rate limit that let migration-bearing PRs through as `safe`
# (F-d614133c). The PR lane now FAILS CLOSED: transient => hold (lane WAIT,
# retried next window); permanent => earned autonomy or PLAN, the same rule G3
# applies to unreadable notes. The direct-bump lane in coverage.py still
# consults G3s only when the notes were read (or the component earned
# autonomy) and annotates an unread diff — its own operator decision of
# 2026-09-22 that a GitHub outage must not freeze that lane. Lower-case
# constants (`schema_version = 2`) are a known gap of the constant rule; the
# path rule does not depend on naming.
_STRUCTURAL_PATH_RE = re.compile(
    r"(?:^|/)(?:migrations?|migrate|alembic/versions|db/migrate|prisma/migrations|"
    r"database/migrations|schema/migrations|flyway|liquibase)/.+$"
    # Liquibase-style changelog FILES that are not under a migrations dir
    # (F-c1e4d0aa, 2026-11-03: traccar ships `schema/changelog-6.17.0.xml`
    # adding a table, and was rated safe). Needs a version digit after
    # `changelog` and a data-format extension, so CHANGELOG.md / changelog.txt
    # prose never matches.
    r"|(?:^|/)(?:db[-_]?)?changelog[-_.]?v?\d[^/]*\.(?:xml|ya?ml|json|sql)$"
    r"|(?:^|/)(?:db|database|liquibase|schema)/[^/]*changelog[^/]*\.(?:xml|ya?ml|sql)$",
    re.IGNORECASE)
_STRUCTURAL_CONST_RE = re.compile(
    r"^\+(?!\+\+).*?\b_?(?:[A-Z0-9]+_)*(?:SCHEMA|INDEX|DB|DATABASE|MIGRATION|STORAGE)"
    r"_(?:VERSION|REVISION)\b\s*(?::[^=\n]{0,40})?=(?!=)", re.MULTILINE)
# Paths whose constants are not the running code: docs, tests, examples.
_STRUCTURAL_EXCLUDE_RE = re.compile(
    r"(?:^|/)(?:docs?|tests?|__tests__|spec|examples?|fixtures?)/|\.(?:md|rst|txt)$",
    re.IGNORECASE)
# Files worth fetching when the compare response is TRUNCATED: changed files
# whose NAME suggests a schema/version constant lives there.
_SCHEMA_FILE_RE = re.compile(
    r"(?:^|/)[^/]*(?:schema|migrat|version|const|settings|config|index)[^/]*"
    r"\.(?:py|ts|js|mjs|cjs|go|rs|rb|java|kt|cs|php|ex|exs|json|ya?ml|toml)$",
    re.IGNORECASE)
_COMPARE_FILE_CAP = 300     # GitHub's documented ceiling for compare `files`
_TREE_FETCH_CAP = 8         # content fetches per truncated compare, at most
_STRUCTURAL_CACHE: dict = {}


def _numeric_tag(tag):
    """`v0.143.0-noble-full` -> `0.143.0`; None when the tag has no digits."""
    t = _vt(tag)
    return ".".join(str(x) for x in t) if t else None


def _tag_pair_candidates(checker, dep, cur_tag, new_tag):
    """Ordered (base, head) git-ref pairs for the compare call.

    Docker tags and git tags disagree about the `v` prefix and about build
    suffixes. The release list this file already fetches names the REAL tags,
    so an exact numeric match there (stable releases first) comes first; the
    raw pair and the bare/`v` numeric pairs follow for tags-only repositories.
    """
    exact = {}
    rels = github_releases(checker, dep) or []
    want = {"cur": _vt(cur_tag), "new": _vt(new_tag)}
    src = _chart_source(dep)
    prefix = src[2] if src else ""
    for prefer_stable in (True, False):
        for tag, pre in rels:
            if pre == prefer_stable:
                continue
            bare = _strip_prefix(tag, prefix)
            vt = _vt(bare) if bare else None
            for k, v in want.items():
                if v and vt == v and k not in exact:
                    exact[k] = tag
    pairs = []
    if "cur" in exact and "new" in exact:
        pairs.append((exact["cur"], exact["new"]))
    if prefix:
        # Bare spellings could name another product's tag in a shared repo.
        return pairs
    raw = (str(cur_tag).split("@")[0], str(new_tag).split("@")[0])
    c, n = _numeric_tag(cur_tag), _numeric_tag(new_tag)
    for pair in (raw, (c, n), (f"v{c}", f"v{n}")):
        if all(pair) and pair not in pairs:
            pairs.append(pair)
    return pairs


def _compare_changed_files(owner, repo, base, head, timeout: int = 25):
    """{'files', 'truncated', 'commits'} for base...head, `_NOT_FOUND` when a
    ref does not exist, None when unknowable."""
    data = _gh_api_json(f"repos/{owner}/{repo}/compare/{base}...{head}", timeout)
    if data is _NOT_FOUND or data is None or not isinstance(data, dict):
        return data if data is _NOT_FOUND else None
    files = [f for f in (data.get("files") or []) if isinstance(f, dict)]
    return {"files": files, "truncated": len(files) >= _COMPARE_FILE_CAP,
            "commits": data.get("total_commits")}


def _scan_structural_files(files):
    """Signals from compare `files` entries (filename/status/patch)."""
    out = []
    for f in files:
        name = str(f.get("filename") or "")
        status = str(f.get("status") or "")
        if status in ("added", "renamed", "copied") and _STRUCTURAL_PATH_RE.search(name):
            out.append(f"new migration file {name}")
            continue
        if _STRUCTURAL_EXCLUDE_RE.search(name):
            continue
        m = _STRUCTURAL_CONST_RE.search(str(f.get("patch") or ""))
        if m:
            out.append(f"{name}: {m.group(0).lstrip('+').strip()[:80]}")
    return out


def _tree_blobs(owner, repo, ref, timeout: int = 40):
    """{path: blob sha} for a ref's full tree; `_NOT_FOUND` when the tree can
    NEVER be read this way (definitive 404, or GitHub truncated the recursive
    tree — a truncated tree cannot prove a path absent, and re-asking returns
    the same truncation); None when UNKNOWABLE (rate limit, network, API
    error — a later run may succeed). F-d614133c: the two used to be one None,
    so the caller could not tell "retry next window" from "never readable"."""
    data = _gh_api_json(f"repos/{owner}/{repo}/git/trees/{ref}?recursive=1", timeout)
    if data is _NOT_FOUND:
        return _NOT_FOUND
    if not isinstance(data, dict):
        return None
    if data.get("truncated"):
        return _NOT_FOUND
    return {str(e.get("path")): e.get("sha") for e in (data.get("tree") or [])
            if isinstance(e, dict) and e.get("type") == "blob" and e.get("path")}


def _file_lines(owner, repo, path, ref, timeout: int = 20):
    """Text lines of `path` at `ref`; `_NOT_FOUND` when the contents API can
    never serve it as text (404, or a non-base64 answer such as a file over
    the API's size limit); None when UNKNOWABLE (see _tree_blobs)."""
    import base64
    import urllib.parse
    data = _gh_api_json(
        f"repos/{owner}/{repo}/contents/{urllib.parse.quote(path)}?ref={ref}", timeout)
    if data is _NOT_FOUND:
        return _NOT_FOUND
    if not isinstance(data, dict):
        return None
    if data.get("encoding") != "base64":
        return _NOT_FOUND
    try:
        return base64.b64decode(data.get("content") or "").decode("utf-8", "replace").splitlines()
    except Exception:
        return _NOT_FOUND


def structural_signal(checker, dep, new_tag, cur_tag=None):
    """(signals, resolved, note, transient) — migration/schema changes in the
    DIFF cur_tag..new_tag of `dep`'s source repository.

    `signals` non-empty means HOLD. `resolved` True means the whole scan
    completed (a clean verdict is meaningful); False means the diff could not
    be read completely and `note` says why. `transient` (meaningful only when
    `resolved` is False) separates the two kinds of "could not read":

      True   UNKNOWABLE right now — GitHub unreachable, rate-limited, an API
             error, a scan exception. The same call may succeed next window.
      False  PERMANENT for this hop — no base version, no source repository
             mapped, repository 404, no git tag for either side, a truncated
             tree, more schema-named files than the fetch cap. Re-running
             returns the same answer.

    The flag is decided from the RETURN VALUES of the GitHub seam (None vs
    `_NOT_FOUND`), never from the note's wording. classify() fails CLOSED on
    both (F-d614133c; see the block comment above). Cached per (dep, cur, new)
    for the life of the process only, so a transient gap is retried by the
    next window's run.
    """
    key = (str(dep), str(cur_tag), str(new_tag))
    if key in _STRUCTURAL_CACHE:
        return _STRUCTURAL_CACHE[key]
    try:
        out = _structural_signal_uncached(checker, dep, new_tag, cur_tag)
    except Exception as e:  # a gate failure is reported, never read as clean
        out = ([], False, f"structural scan failed ({type(e).__name__})", True)
    _STRUCTURAL_CACHE[key] = out
    return out


def _structural_signal_uncached(checker, dep, new_tag, cur_tag):
    if not cur_tag or str(cur_tag) in ("", "?"):
        return [], False, "current version unknown — no base ref for the compare", False
    owner_repo = _owner_repo(checker, dep)
    if not owner_repo:
        return [], False, "no source repository resolved for the compare", False
    owner, repo = owner_repo
    if github_releases(checker, dep) is None:
        # Tags-only repositories have no releases; a MISSING repository has no
        # tags either, and probing it four ways would spend four calls on a
        # fact one call settles.
        probe = _gh_api_json(f"repos/{owner}/{repo}", 15)
        if probe is _NOT_FOUND:
            return [], False, f"source repository {owner}/{repo} not found on GitHub", False
        if probe is None:
            return [], False, (f"GitHub unreachable for {owner}/{repo} (compare not "
                               f"attempted)"), True
    cmp = used = None
    pairs = _tag_pair_candidates(checker, dep, cur_tag, new_tag)
    for base, head in pairs:
        r = _compare_changed_files(owner, repo, base, head)
        if r is _NOT_FOUND:
            continue
        if r is None:
            return [], False, f"compare {base}...{head} unreadable for {owner}/{repo}", True
        cmp, used = r, (base, head)
        break
    if cmp is None:
        return [], False, (f"compare refs unresolved for {owner}/{repo} "
                           f"(tried {len(pairs)} tag spelling(s))"), False
    # BUILD-CONTEXT SCOPE (2026-09-26). A monorepo ships several products from
    # one tree; only files inside the image's own build context can be in the
    # image. mqttx-web was held for a TypeORM migration under the Electron
    # DESKTOP tree (`src/`) while the image builds from `web/` and carries no
    # database. Unlisted images keep the whole-repository scan.
    ctx = _build_context(checker, dep)
    scope = f" (scoped to build context {ctx})" if ctx else ""
    in_ctx = [f for f in cmp["files"] if _in_context(f.get("filename"), ctx)]
    signals = _scan_structural_files(in_ctx)
    span = f"{used[0]}...{used[1]}"
    if _chart_source(dep):
        # The chart's diff and notes say nothing about the APP it installs.
        meta = [f for f in in_ctx if f.get("filename") == f"{ctx}Chart.yaml"]
        if not meta or not meta[0].get("patch"):
            return _dedupe(signals), False, (
                f"diff {span}: {ctx}Chart.yaml not readable — cannot tell whether the "
                f"app version moves"), False
        m = re.search(r"^\+appVersion:\s*(\S+)", meta[0]["patch"], re.MULTILINE)
        if m:
            return _dedupe(signals), False, (
                f"chart moves appVersion to {m.group(1)} — the app's own release notes "
                f"and migrations were not read"), False
    if not cmp["truncated"]:
        return _dedupe(signals), True, (f"diff {span} read{scope}: {len(in_ctx)} of "
                                        f"{len(cmp['files'])} file(s), "
                                        f"{cmp.get('commits')} commit(s)"), False
    # TRUNCATED: the 300 files seen are a prefix of the diff, not the diff.
    base_t, head_t = _tree_blobs(owner, repo, used[0]), _tree_blobs(owner, repo, used[1])
    if base_t is None or head_t is None or base_t is _NOT_FOUND or head_t is _NOT_FOUND:
        # Permanent when EITHER tree is unreadable for good: retrying the other
        # one cannot complete the fallback. Otherwise (only None) transient.
        permanent = base_t is _NOT_FOUND or head_t is _NOT_FOUND
        return _dedupe(signals), False, (
            f"diff {span} truncated at {_COMPARE_FILE_CAP} files and the trees could "
            f"not be read — structural scan INCOMPLETE"), not permanent
    added = [p for p in head_t if p not in base_t and _in_context(p, ctx)]
    changed = [p for p, sha in head_t.items()
               if p in base_t and base_t[p] != sha and _in_context(p, ctx)]
    signals += [f"new migration file {p}" for p in added if _STRUCTURAL_PATH_RE.search(p)]
    cands = [p for p in added + changed
             if _SCHEMA_FILE_RE.search(p) and not _STRUCTURAL_EXCLUDE_RE.search(p)]
    # Gaps by kind: over the fetch cap or a definitive non-text answer will
    # recur on every run (permanent); an unknowable read may not (transient).
    perm_gap = len(cands) > _TREE_FETCH_CAP
    trans_gap = False
    fetched = 0
    for path in cands[:_TREE_FETCH_CAP]:
        head_lines = _file_lines(owner, repo, path, used[1])
        if head_lines is None or head_lines is _NOT_FOUND:
            perm_gap |= head_lines is _NOT_FOUND
            trans_gap |= head_lines is None
            continue
        base_lines = _file_lines(owner, repo, path, used[0]) if path in base_t else []
        if base_lines is None or base_lines is _NOT_FOUND:
            perm_gap |= base_lines is _NOT_FOUND
            trans_gap |= base_lines is None
            base_lines = []
        fetched += 1
        for ln in sorted(set(head_lines) - set(base_lines)):
            if _STRUCTURAL_CONST_RE.search("+" + ln):
                signals.append(f"{path}: {ln.strip()[:80]}")
                break
    complete = not (perm_gap or trans_gap)
    note = (f"diff {span}{scope} truncated at {_COMPARE_FILE_CAP} files; trees diffed "
            f"({len(added)} added, {len(changed)} changed), {fetched}/{len(cands)} "
            f"schema-named file(s) read")
    if not complete:
        note += " — structural scan INCOMPLETE"
    # A retry cannot close a permanent gap, so permanent wins when both exist.
    return _dedupe(signals), complete, note, (not complete) and not perm_gap


def _dedupe(items):
    seen, out = set(), []
    for x in items:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


# ── G5 release-age cooldown ──────────────────────────────────────────────────
_SEC_MARKERS = ("cve", "security", "vulnerability", "ghsa")


def age_waivers(policy, today=None):
    """(active_globs, expired, malformed) from the policy's `age_waive` list.

    Two entry shapes, both git-tracked in auto-update-policy.yaml:

      - "*mealie*"                          plain glob — PERMANENT until removed
                                            (the only shape before 2026-09-22;
                                            still honoured unchanged)
      - {match: "*mealie*", until: 2026-12-31, reason: "..."}
                                            glob with an EXPIRY. `until` is an
                                            inclusive UTC date; the waiver is
                                            in force through that day and
                                            stops waiving the day after.

    F-7eaae066: the plain form was the only one, and the policy's own comment
    says it waives the cooldown for ALL future bumps of the component. For two
    externally exposed services that turned a one-day CVE decision into a
    permanent supply-chain exemption nobody re-decides. A dated waiver lapses
    on its own; the lapse is the re-review trigger.

    FAIL-CLOSED on the waiver's own defects: an entry whose `until` cannot be
    read, or whose `match` is missing, is returned in `malformed` and does NOT
    waive — a relaxation that cannot be read must not relax. An `until` in the
    past lands in `expired` (as `(glob, until)`), also not waiving. `today` is
    injectable for tests.

    Both lanes consume THIS function (auto-update.py's PR lane via
    security_waived(), coverage.py's direct-bump lane via
    _active_age_waivers()), so they cannot disagree about whether a waiver has
    lapsed.
    """
    import datetime as _dt
    today = today or _dt.datetime.now(_dt.timezone.utc).date()
    active, expired, malformed = [], [], []
    for entry in (policy or {}).get("age_waive") or []:
        if isinstance(entry, str):
            if entry.strip():
                active.append(entry)
            else:
                malformed.append("empty glob string")
            continue
        if not isinstance(entry, dict):
            malformed.append(f"unsupported entry shape {type(entry).__name__}: {entry!r}"[:120])
            continue
        pat = entry.get("match")
        if not isinstance(pat, str) or not pat.strip():
            malformed.append(f"mapping entry without a `match` glob: {entry!r}"[:120])
            continue
        until = entry.get("until")
        if until is None or (isinstance(until, str) and not until.strip()):
            active.append(pat)            # a mapping with no expiry is the plain form
            continue
        try:
            if isinstance(until, _dt.datetime):
                until_d = until.date()
            elif isinstance(until, _dt.date):
                until_d = until
            else:
                until_d = _dt.date.fromisoformat(str(until).strip()[:10])
        except (ValueError, TypeError):
            malformed.append(f"age_waive {pat!r}: unreadable `until` {until!r} — not waiving")
            continue
        if today > until_d:
            expired.append((pat, until_d))
        else:
            active.append(pat)
    return active, expired, malformed


def security_waived(pr, policy):
    """CVE-driven bumps skip the age cooldown (operator: 0 days for CVE fixes).
    Signals: security markers in the PR title or labels, or an operator
    `age_waive` glob on the dep that is still IN FORCE (see age_waivers():
    an expired or unreadable waiver does not waive)."""
    hay = (pr.get("title") or "").lower() + " " + " ".join(
        (l.get("name") or "").lower() if isinstance(l, dict) else str(l).lower()
        for l in (pr.get("labels") or []))
    if any(m in hay for m in _SEC_MARKERS):
        return "security-marked PR"
    dep = (pr.get("_dep") or "").lower()
    active, _expired, _malformed = age_waivers(policy)
    for pat in active:
        if fnmatch.fnmatch(dep, str(pat).lower()):
            return f"age_waive glob {pat!r}"
    return None


def newest_commit_age_hours(number):
    """Hours since the PR's newest commit, or None when unknowable.
    Commits come from the batched PR read when its head matches (see pr_files)."""
    b = github_cache.pr_bundle(number)
    if b is None:
        rc, out, _ = run(["gh", "pr", "view", str(number),
                          "--json", "commits"], timeout=45)
        if rc != 0:
            return None
    try:
        commits = b["commits"] if b is not None else json.loads(out or "{}").get("commits", [])
        newest = max(c.get("committedDate") or c.get("authoredDate") or ""
                     for c in commits)
        if not newest:
            return None
        from datetime import datetime, timezone
        ts = datetime.fromisoformat(newest.replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - ts).total_seconds() / 3600
    except Exception:
        return None


_COVERAGE_MOD = None


def _load_coverage():
    """coverage.py's registry-date helper (image_publish_age_hours), lazily.
    Loaded by file path (same trick as _load_version_checker) so the shared
    OCI/Docker-Hub date code has ONE home instead of a copy here."""
    global _COVERAGE_MOD
    if _COVERAGE_MOD is None:
        spec = importlib.util.spec_from_file_location(
            "cberg_coverage", SCRIPT_DIR / "coverage.py"
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)  # type: ignore
        _COVERAGE_MOD = mod
    return _COVERAGE_MOD


def _hours_since_iso(ts):
    """Hours since an ISO-8601 timestamp string, or None."""
    try:
        from datetime import datetime, timezone
        dt = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return (datetime.now(timezone.utc) - dt).total_seconds() / 3600
    except Exception:
        return None


def upstream_release_age_hours(checker, dep, new_tag):
    """(age_hours, source) from the UPSTREAM publish time of `new_tag`, else
    (None, None).

    This is the clock G5 actually cares about: the PR-commit measure resets on
    every Renovate force-push, so a component that ships faster than the
    cooldown (n8n, every ~1-2 days) could NEVER pass it — PR #210 sat 9 days
    while each retarget restarted the clock. The release's own publish
    timestamp ages monotonically; a retarget still restarts the cooldown, but
    only because the new target release genuinely IS young.

    Two sources, tried in order:
      1. the GitHub release `published_at` for the tag (works for charts and
         images with a resolvable source repo — same resolution as G3);
      2. the registry publish date of the image tag (coverage.py's
         image_publish_age_hours: Docker Hub last_updated / OCI config created).
    """
    # 1. GitHub release published_at (chart or image with a known source repo)
    owner_repo = None
    try:
        if "/" in dep:
            owner_repo = checker.get_repo_info_from_image(dep)
        if not owner_repo:
            owner_repo = checker.get_chart_repo_info(dep.split("/")[-1], "", "")
    except Exception:
        owner_repo = None
    if owner_repo:
        try:
            notes = checker.fetch_release_notes(owner_repo[0], owner_repo[1], new_tag)
            age = _hours_since_iso((notes or {}).get("published_at"))
            if age is not None:
                return age, f"upstream GitHub release ({owner_repo[0]}/{owner_repo[1]} {new_tag})"
        except Exception:
            pass
    # 2. registry tag publish date (image-shaped deps only)
    if "/" in dep:
        try:
            cov = _load_coverage()
            for tag in (new_tag, new_tag.lstrip("vV"), f"v{new_tag.lstrip('vV')}"):
                age = cov.image_publish_age_hours(dep, tag)
                if age is not None:
                    return age, f"registry publish date ({dep}:{tag})"
        except Exception:
            pass
    return None, None


def age_gate(pr, parsed, policy, checker=None, info=None):
    """None = pass; else (gate, reason) hold tuple. Fail-safe: unknown HOLDS.

    Prefers the upstream release timestamp; falls back to the PR's newest
    commit (the stricter, force-push-resettable measure) when upstream is
    unknowable, and names the measure used either way.

    The cooldown is per update_type since 2026-09-27 (patch 24h, minor 48h —
    fast_lane.cooldown_hours). `info`, when given, receives `fast_lane`
    (security|normal) and `security_ref` so the caller can record WHY the item
    passed G5 (item B.5, for the weekly retro)."""
    info = info if info is not None else {}
    info.setdefault("fast_lane", "normal")
    min_age = fast_lane.cooldown_hours(policy, parsed.get("update_type"))
    info["cooldown_h"] = min_age
    if not min_age:
        return None
    # Security fast lane (B.3): the CURRENT tag carries an open fixable
    # CRITICAL/HIGH finding with a newer upstream tag. Needs a KNOWN current
    # tag — a bare-shape title cannot prove the running image is the flagged one.
    if parsed.get("cur_known") and parsed.get("update_type") in SAFE_TYPES:
        fid = fast_lane.security_bypass(policy, [parsed["dep"]], parsed.get("cur"))
        if fid:
            info.update(fast_lane="security", security_ref=fid,
                        cooldown_note=f"cooldown bypassed — CVE fix for open finding {fid}")
            log(f"   G5 #{pr['number']}: security fast lane ({fid}) — cooldown bypassed")
            return None
    waiver = security_waived({**pr, "_dep": parsed["dep"]}, policy)
    if waiver:
        if waiver == "security-marked PR":
            info.update(fast_lane="security", cooldown_note="cooldown waived — security-marked PR")
        else:
            info["cooldown_note"] = f"cooldown waived — {waiver}"
        return None
    age = source = None
    if checker is not None:
        age, source = upstream_release_age_hours(checker, parsed["dep"], parsed["new"])
    if age is None:
        age = newest_commit_age_hours(pr["number"])
        source = "PR newest commit (upstream release date unavailable — stricter fallback)"
    if age is None:
        return ("age", f"release age UNKNOWN on both measures (cannot prove the "
                       f"{min_age}h cooldown elapsed) — holding")
    log(f"   G5 #{pr['number']}: age {age:.0f}h via {source}")
    if age < min_age:
        return ("age", f"release only {age:.0f}h old via {source} (< {min_age:g}h "
                       f"{parsed.get('update_type')} cooldown); auto-merges after the "
                       f"cooldown or on a security signal")
    return None


# ── CI / mergeability (G4) ───────────────────────────────────────────────────
# G4 names NO required check: it holds on ANY non-green entry in the rollup
# (fail-closed — a check nobody anticipated can only hold, never pass). The one
# way a check that "no longer runs" can still hold a PR is a check run already
# attached to the PR's head SHA by a job that has since been removed from its
# workflow file: GitHub keeps it until a fresh run replaces the rollup, and
# nothing re-runs PR workflows when main changes. That is exactly what the
# flux-local retirement left behind (F-6b1dd22b): PR #219 carried
# `Flux Local Test=FAILURE` beside a green `Flate Render Gate` on the SAME SHA.
# The verdict stays hold (no green CI = hold) — teaching G4 to ignore a name
# would be a silent-green — but the reason names the cause and the remedy, so
# the hold cannot pass for a legitimate per-PR CI failure for days (F-00235e5c).
WORKFLOW_DIR = Path(__file__).resolve().parents[1] / ".github/workflows"


def workflow_check_names(workflow_dir=WORKFLOW_DIR):
    """{workflow display name: {job display names}} read from the repo's own
    workflow files. A rollup entry whose (workflowName, name) pair is not in
    here was produced by a job that no longer exists in that workflow."""
    out = {}
    for f in sorted(Path(workflow_dir).glob("*.y*ml")):
        try:
            wf = yaml.safe_load(f.read_text()) or {}
        except Exception:
            continue
        jobs = wf.get("jobs") if isinstance(wf, dict) else None
        if not isinstance(jobs, dict):
            continue
        out[str(wf.get("name") or f.stem)] = {
            str(j.get("name") or jid) for jid, j in jobs.items() if isinstance(j, dict)}
    return out


def stale_check_note(check, defined):
    """Pure. '' when the check's job still exists in its workflow file, or when
    the check did not come from one of our workflows (nothing to judge); else a
    diagnosis to append to the hold reason. Matrix legs report as 'Name (leg)'."""
    wf = check.get("workflowName")
    if not wf or wf not in defined:
        return ""
    name = str(check.get("name") or "")
    if any(name == n or name.startswith(n + " (") for n in defined[wf]):
        return ""
    return (f" [no job named that in the '{wf}' workflow any more — a stale check run "
            f"on this head SHA; reopen or rebase the PR for a fresh run]")


def ci_state(number, defined=None):
    """Return (ok, detail). ok=True only when mergeable + every check succeeded."""
    rc, out, err = run([
        "gh", "pr", "view", str(number),
        "--json", "mergeable,mergeStateStatus,statusCheckRollup",
    ], timeout=45)
    if rc != 0:
        return False, f"gh view failed: {err.strip()}"
    d = json.loads(out or "{}")
    if d.get("mergeable") != "MERGEABLE":
        return False, f"not mergeable (mergeable={d.get('mergeable')}, state={d.get('mergeStateStatus')})"
    rollup = d.get("statusCheckRollup") or []
    if defined is None:
        defined = workflow_check_names()
    bad, pending = [], []
    for c in rollup:
        # CheckRun uses status/conclusion; StatusContext uses state
        concl = (c.get("conclusion") or c.get("state") or "").upper()
        status = (c.get("status") or "").upper()
        name = c.get("name") or c.get("context") or "check"
        note = stale_check_note(c, defined)
        if status and status != "COMPLETED" and not concl:
            pending.append(name + note)
        elif concl in {"SUCCESS", "NEUTRAL", "SKIPPED"}:
            continue
        elif concl in {"", "PENDING", "EXPECTED", "IN_PROGRESS", "QUEUED"}:
            pending.append(name + note)
        else:
            bad.append(f"{name}={concl}" + note)
    if bad:
        return False, "CI failing: " + ", ".join(bad)
    if pending:
        return False, "CI pending: " + ", ".join(pending)
    return True, "mergeable + all checks green"


# ── classify one PR ──────────────────────────────────────────────────────────
_WAIT_GATES = {"draft", "age", "ci"}


def _lane_default(r):
    """Risk lane for a result that did not set one: safe => AUTO; transient
    gates (cooldown, CI, draft) => WAIT; everything else => PLAN."""
    if r.get("verdict") == "safe":
        return "AUTO"
    return "WAIT" if r.get("gate") in _WAIT_GATES else "PLAN"


def classify(pr, policy, checker):
    """Gate one PR. The result always carries `lane` (AUTO | AUTO-BACKUP-GATED |
    PLAN | WEEKEND-ATTENDED | WAIT): the risk-model outcome, separate from the
    verdict (`safe` merges at Step 0; every `hold` is routed by its lane)."""
    r = _classify(pr, policy, checker)
    r.setdefault("lane", _lane_default(r))
    return r


def prerelease_hold(parsed):
    """Reason when the target is a pre-release in disguise, else None. Needs a
    known current tag. Never raises (a failed lookup is NOT a hold: the digest-
    twin oracle is best-effort; the arity check below is offline)."""
    if not parsed.get("cur_known"):
        return None
    try:
        cov = _load_coverage()
        return cov.prerelease_target_hold({"current": parsed["cur"], "target": parsed["new"],
                                           "kind": "image", "image_repo": parsed["dep"]})
    except Exception:
        return None


def _app_names(files):
    out = set()
    for f in files or []:
        parts = Path(f).parts
        if len(parts) >= 4 and parts[0] == "kubernetes" and parts[1] == "apps":
            out.add(parts[3].lower())
    return out


def _classify(pr, policy, checker):
    r = {"number": pr["number"], "title": pr["title"], "url": pr.get("url", "")}
    if pr.get("isDraft"):
        return {**r, "verdict": "hold", "gate": "draft", "reason": "draft PR"}
    parsed = parse_pr(pr)
    if "parse_error" in parsed:
        return {**r, "verdict": "hold", "gate": "parse", "lane": "PLAN",
                "reason": parsed["parse_error"] + " — fail-closed to the PLAN lane"}
    utype = parsed["update_type"]
    r.update(dep=parsed["dep"], cur=parsed["cur"], new=parsed["new"],
             cur_known=parsed.get("cur_known", True), update_type=utype)

    # G2 lane first: a rule's `lane:` decides WHERE a hold is routed (weekend
    # attended for cluster core), whatever gate happens to fire first below.
    # A digest bump is a same-tag rebuild: judged as a PATCH by the rule list.
    rtype = "patch" if utype == "digest" else utype
    rl = rule_lane(policy, parsed["dep"], rtype)
    core = {"lane": "WEEKEND-ATTENDED"} if rl == "weekend-attended" else {}

    if parsed.get("grouped"):
        return {**r, **core, "verdict": "hold", "gate": "grouped",
                "reason": (f"grouped/multi-dep PR ({parsed['dep']!r}, {utype}): one title, several "
                           f"components — each member needs its own assessment; PLAN lane")}
    # G1 type — a true major is a PLAN item with its own reason, not "unparseable"
    if utype == "major":
        span = (f"{parsed['cur']} → {parsed['new']}" if not parsed.get("versionless")
                else "version span not rendered in the title")
        why = " (`!` breaking marker)" if parsed.get("breaking_marker") else ""
        blocked = policy_block(policy, parsed["dep"], utype)
        return {**r, **core, "verdict": "hold", "gate": "type",
                "reason": f"MAJOR update{why}: {span} — needs an assessed window plan"
                          + (f"; {blocked}" if blocked and core else "")}
    if parsed.get("versionless"):
        return {**r, **core, "verdict": "hold", "gate": "versionless",
                "reason": (f"title names no version span (update_type={utype}): a branch or group "
                           f"spanning several version lines cannot be attributed to ONE target — PLAN lane")}
    if utype == "digest":
        return _classify_digest(pr, r, parsed, policy, checker, core)
    if utype not in SAFE_TYPES:
        return {**r, **core, "verdict": "hold", "gate": "type",
                "reason": (f"update_type={utype}: no patch/minor/major label and not a same-tag digest "
                           f"bump — cannot be graded; PLAN lane")}
    # G2 policy
    blocked = policy_block(policy, parsed["dep"], utype)
    if blocked:
        return {**r, **core, "verdict": "hold", "gate": "policy", "reason": blocked}
    # 0.x: the MINOR is the breaking axis (same rule as coverage.py assign_lane).
    # Hidden until 2026-12-28 because most such PRs also had unreadable notes.
    vc, vn = _vt(parsed["cur"]), _vt(parsed["new"])
    if (utype == "minor" and parsed.get("cur_known") and vc and vn and len(vc) > 1 and len(vn) > 1
            and vc[0] == vn[0] == 0 and vc[1] != vn[1]):
        return {**r, "verdict": "hold", "gate": "type", "lane": "PLAN",
                "reason": (f"0.x release-line move (0.{vc[1]} -> 0.{vn[1]}) — at major 0 the "
                           f"minor is the breaking axis; needs an assessed window plan")}
    # PRE-RELEASE ADMISSION (2026-11-25): a target that is a floating series
    # pointer or byte-identical to an -rc/-beta tag is not GA, whatever label
    # Renovate put on it. coverage.py has the same gate for the no-PR lane.
    pre = prerelease_hold(parsed)
    if pre:
        return {**r, "verdict": "hold", "gate": "prerelease", "lane": "PLAN", "reason": pre}
    files = None
    # G2 by FILE — consumer-specific holds on a shared depName (sure-redis)
    if any(rule.get("paths") for rule in (policy.get("deny") or [])):
        files = pr_files(pr["number"])
        blocked = path_block(policy, files)
        if blocked:
            return {**r, "verdict": "hold", "gate": "policy", "reason": blocked}
    # G5 age (before the expensive gates; cheap policy checks already passed)
    g5 = {}
    held = age_gate(pr, parsed, policy, checker, info=g5)
    r["fast_lane"] = g5.get("fast_lane", "normal")
    if g5.get("security_ref"):
        r["security_ref"] = g5["security_ref"]
    if held:
        return {**r, "verdict": "hold", "gate": held[0], "reason": held[1]}
    # G3 breaking — GRADED (update_risk): listed items are acked / proven
    # untouched / blocking; an empty "Breaking Changes" heading is not a signal.
    if files is None:
        files = pr_files(pr["number"])
    corpus = update_risk.corpus_from_files(REPO_ROOT, files)
    cur_tag = parsed["cur"] if parsed.get("cur_known") else None
    notes, resolved = breaking_signal(checker, parsed["dep"], parsed["new"], cur_tag=cur_tag,
                                      utype=utype, corpus=corpus, policy=policy)
    if notes:
        return {**r, "verdict": "hold", "gate": "breaking", "lane": "PLAN",
                "reason": "breaking-change evidence in release notes: " + "; ".join(n[:140] for n in notes[:2])}
    earned_note = ""
    if not resolved:
        # FAIL CLOSED (2026-11-25): notes unreadable => PLAN, never AUTO. Only a
        # component with a clean unattended track record may land unverified.
        ok, why = fast_lane.earned(policy, fast_lane.keys_for(None, [parsed["dep"]]))
        if not ok:
            return {**r, "verdict": "hold", "gate": "breaking-unverified", "lane": "PLAN",
                    "reason": (f"release notes could not be read — an unverified bump is never "
                               f"AUTO (earned autonomy: {why})")}
        earned_note = f" (notes unreadable — EARNED autonomy: {why})"
    r["breaking_checked"] = resolved
    cleared = CLEARED.get((parsed["dep"], parsed["new"])) or []
    # G3s structural — the DIFF, not the prose (F-ea1000ff)
    s_sigs, s_resolved, s_note, s_transient = structural_signal(
        checker, parsed["dep"], parsed["new"], cur_tag=cur_tag)
    if s_sigs:
        names = {parsed["dep"].lower(), parsed["dep"].rsplit("/", 1)[-1].lower()} | _app_names(files)
        prot, pwhy = update_risk.protection_for(policy, names, REPO_ROOT)
        lane, lwhy = update_risk.decide_lane(migration=True, protection=prot, notes_read=True)
        sig = "; ".join(str(x)[:120] for x in s_sigs[:2])
        out = {**r, "verdict": "hold", "gate": "structural", "lane": lane,
               "reason": f"structural change in the diff (migration/schema): {sig} — {lwhy}"}
        if prot:
            out["backup_gate"] = {k: prot.get(k) for k in ("volume", "dump_job", "restore_proof")}
        return out
    r["structural_checked"] = s_resolved
    r["structural_note"] = s_note
    if not s_resolved:
        # FAIL CLOSED (F-d614133c, 2026-12-12). An unread diff used to fall
        # through to G4 and merge as `safe` with only a "(diff not inspected)"
        # suffix: at a 0/5000 GitHub rate limit three PRs that had been held
        # for a migration minutes earlier were rated safe. Shaped like the
        # breaking-unverified gate above, split by WHY the diff is unread:
        #   * TRANSIENT (unreachable / rate limit / API error): hold, lane
        #     WAIT. The gate re-runs every window, so the answer is one window
        #     away — waiting is strictly cheaper than landing blind, and earned
        #     autonomy does NOT override it (a track record says nothing about
        #     whether THIS release ships a migration).
        #   * PERMANENT (no source repo, repo 404, no git tags, truncated tree,
        #     over the fetch cap): waiting cannot help, so it is G3's rule — a
        #     component with EARNED autonomy may land; anything else is PLAN.
        #     This is also how G3 already treats a missing source repository
        #     (breaking_signal -> resolved=False -> earned-or-PLAN).
        r["structural_unresolved"] = "transient" if s_transient else "permanent"
        if s_transient:
            return {**r, "verdict": "hold", "gate": "structural-unverified", "lane": "WAIT",
                    "reason": (f"diff not readable for migrations/schema right now ({s_note}) — "
                               f"TRANSIENT (GitHub unreachable/rate-limited/API error); held, "
                               f"re-checked next window, never AUTO blind")}
        ok, why = fast_lane.earned(policy, fast_lane.keys_for(None, [parsed["dep"]]))
        if not ok:
            return {**r, "verdict": "hold", "gate": "structural-unverified", "lane": "PLAN",
                    "reason": (f"diff can never be read for this hop ({s_note}) — an unverified "
                               f"bump is never AUTO (earned autonomy: {why})")}
        earned_note += f" (diff unreadable — EARNED autonomy: {why})"
    # G4 ci
    ok, detail = ci_state(pr["number"])
    if not ok:
        return {**r, "verdict": "hold", "gate": "ci", "reason": detail}
    return {**r, "verdict": "safe", "gate": "-", "lane": "AUTO",
            "reason": "patch/minor, not denied, no breaking evidence, CI green"
                      + (f" [fast lane: security, {r['security_ref']}]" if r.get("security_ref") else "")
                      + earned_note
                      + (f" [{len(cleared)} listed item(s) cleared: {cleared[0][:90]}]" if cleared else "")
                      + ("" if s_resolved else f" (diff not inspected for migrations/schema — {s_note})")}


def _classify_digest(pr, r, parsed, policy, checker, core):
    """Same-tag rebuild (`( abc1234 → def5678 )`). Classified by WHAT the image
    is: stateless/idempotent => AUTO-eligible behind the normal cooldown + CI;
    stateful engines and anything unlisted => PLAN with the precise reason."""
    blocked = policy_block(policy, parsed["dep"], "patch")
    if blocked:
        return {**r, **core, "verdict": "hold", "gate": "policy", "reason": blocked}
    cls, why = digest_class(policy, parsed["dep"])
    if cls != "stateless":
        return {**r, **core, "verdict": "hold", "gate": "digest", "lane": "PLAN",
                "reason": (f"same-tag digest rebuild of a {cls} image — {why}; the tag does not move "
                           f"but the binary under a live data dir does. PLAN lane")}
    g5 = {}
    held = age_gate(pr, parsed, policy, checker, info=g5)
    r["fast_lane"] = "normal"
    if held:
        return {**r, "verdict": "hold", "gate": held[0], "reason": held[1]}
    ok, detail = ci_state(pr["number"])
    if not ok:
        return {**r, "verdict": "hold", "gate": "ci", "reason": detail}
    return {**r, "verdict": "safe", "gate": "-", "lane": "AUTO",
            "reason": f"digest-only rebuild of a stateless image ({why}); cooldown elapsed, CI green"}


# ── apply: merge, reconcile, health-gate, revert ─────────────────────────────
def affected_apps(number):
    """namespaces/apps touched by a PR, from kubernetes/apps/<ns>/<app>/ paths.

    Returns None when the PR's file list cannot be read (gh failure or bad
    JSON). The caller must NOT merge such a PR: its health-gate scope is
    unknown, and an unscoped gate would read "healthy" for pods it never
    looked at (fail closed, 2026-10-26). An empty set is a legitimate answer
    (a PR touching nothing under kubernetes/apps/)."""
    rc, out, _ = run(["gh", "pr", "view", str(number), "--json", "files"], timeout=45)
    if rc != 0:
        return None
    try:
        files = (json.loads(out or "{}") or {}).get("files", []) or []
    except (ValueError, AttributeError):
        return None
    apps = set()
    for f in files:
        parts = Path(str((f or {}).get("path", ""))).parts
        if len(parts) >= 4 and parts[0] == "kubernetes" and parts[1] == "apps":
            apps.add((parts[2], parts[3]))
    return apps


# Settle window (F-6c3043f9, 2026-10-23): concurrent pushes to main by other
# sessions make Flux Kustomizations read "dependency revision not up to date" /
# ReconciliationFailed for a while. That is convergence lag, not regression, and
# a single reading must never revert a batch.
#
# Hardened 2026-10-26: one clean reading is no longer "settled". A container
# killed by its liveness probe, or crashing 20-60 s after start, reads Running +
# not-ready with restartCount < 5 -- no hard signal -- and the old gate called
# that clean on the first such reading, so the bad batch stayed. Now:
#   * CLEAN_READINGS_REQUIRED consecutive clean readings are needed;
#   * a reading is not clean while any in-scope pod is not-ready, or any
#     container's restartCount rose versus the PRE-APPLY baseline;
#   * a HelmRelease that is Reconciling=True or Ready=Unknown (and any Flux
#     object at Ready=Unknown) is "not yet settled", never clean;
#   * HelmRelease remediation exhaustion is read from the Stalled condition
#     (helm-controller v2: Stalled/RetriesExceeded; Ready then carries
#     UpgradeFailed / RollbackSucceeded, which the old Ready-reason check
#     never matched);
#   * an unreadable pod list / Flux list / reading is a failure key, not
#     "healthy";
#   * Flux keys are cluster-wide, so objects ALREADY failing before the apply
#     are excluded from the verdict (and reported).
SETTLE_TIMEOUT_S = int(os.environ.get("AUTO_UPDATE_SETTLE_TIMEOUT", "600"))
SETTLE_POLL_S = int(os.environ.get("AUTO_UPDATE_SETTLE_POLL", "30"))
HARD_CONFIRM_POLLS = 3  # consecutive identical hard readings that may end the wait early
CLEAN_READINGS_REQUIRED = 2  # consecutive fully clean readings before "settled"
SETTLE_GRACE_POLLS = 3  # extra readings after the window, only to confirm a verdict
_TRANSIENT_RE = re.compile(
    r"dependency .*(revision|not ready)|not up to date|DependencyNotReady|"
    r"ReconciliationFailed|ArtifactFailed|source.*not ready|context deadline|"
    r"revision.*(differs|mismatch)|waiting for", re.I)
# helm-controller v1.6.x (API v2) marks remediation exhaustion on the STALLED
# condition: conditions.MarkStalled(obj, "RetriesExceeded", ...) and
# MarkStalled(obj, "MissingRollbackTarget", ...) in
# internal/reconcile/atomic_release.go. Verified against v1.6.5 source and the
# live CRD objects 2026-10-26.
_HARD_HR_STALLED_REASONS = {"RetriesExceeded", "MissingRollbackTarget"}
_POD_HARD_WAITING = {"CrashLoopBackOff", "ImagePullBackOff", "ErrImagePull",
                     "CreateContainerError", "CreateContainerConfigError"}


def _kubectl_json(args):
    """items[] of a kubectl list, or None when unreadable (rc!=0 / bad JSON)."""
    rc, out, _ = run(["kubectl"] + args + ["-o", "json"], timeout=90)
    if rc != 0:
        return None
    try:
        items = (json.loads(out or "{}") or {}).get("items", [])
    except (ValueError, AttributeError):
        return None
    return items if isinstance(items, list) else None


def _pod_obj(key):
    """'pod:ns/name:reason' -> 'pod:ns/name'; None for non-pod keys."""
    return key.rsplit(":", 1)[0] if key.startswith("pod:") and key.count(":") >= 2 else None


def _job_workload(ns, p):
    """'ns/<workload>' for a pod owned by a Job, else None.

    The workload is the owning Job's name with a trailing numeric run suffix
    stripped, so every run of one CronJob (name-<epoch>) and every pod of one
    Job map to the same key. Used only to recognise a CI/Job workload that was
    ALREADY failing before the apply (F-08d5bc72)."""
    for o in (p.get("metadata", {}) or {}).get("ownerReferences") or []:
        if (o or {}).get("kind") == "Job" and o.get("name"):
            return f"{ns}/{re.sub(r'-[0-9]+$', '', o['name']) or o['name']}"
    return None


def _failed_job_workloads(namespaces):
    """Job workloads in `namespaces` with a Failed pod RIGHT NOW (pre-apply
    baseline input). Returns None when any list is unreadable -- the caller
    then excludes nothing (fail closed)."""
    out = set()
    for ns in sorted(namespaces):
        items = _kubectl_json(["get", "pods", "-n", ns])
        if items is None:
            return None
        for p in items:
            if (p.get("status", {}) or {}).get("phase") == "Failed":
                wl = _job_workload(ns, p)
                if wl:
                    out.add(wl)
    return out


def _read_health(namespaces, restart_base=None, failed_workloads=None, detail=None):
    """One raw reading -> (hard, soft, pending, restarts).

    `detail`, when a dict is passed, is filled with the structured facts behind
    every `pod:<ns>/<name>:restarted` key (per-container base/count/ready, pod
    Ready) so the churn rule (evaluate_churn_restart) can judge a restart
    without re-parsing the message text.

    hard     = real-regression signals (crashloop/pull-error pods, Failed pods,
               high-restart not-ready pods, HR Stalled/RetriesExceeded)
    soft     = not clean yet: Flux object not Ready / not settled, pod
               not-ready, restartCount risen since the baseline, or any list
               unreadable (may be transient; fails only if it persists)
    pending  = informational convergence lag (a subset of soft keys)
    restarts = {(ns, pod, container): restartCount} -- the baseline input.
    restart_base None = baseline capture (no "restarted" keys)."""
    hard, soft, pending, restarts = {}, {}, {}, {}
    for kind, res in (("kustomization", "kustomizations.kustomize.toolkit.fluxcd.io"),
                      ("helmrelease", "helmreleases.helm.toolkit.fluxcd.io")):
        items = _kubectl_json(["get", res, "-A"])
        if items is None:
            soft[f"flux:{kind}:unreadable"] = f"flux {kind} list unreadable"
            continue
        for it in items:
            md = it.get("metadata", {}) or {}
            ref = f"{md.get('namespace')}/{md.get('name')}"
            key = f"{kind}:{ref}"
            if (it.get("spec") or {}).get("suspend"):
                continue  # suspended: conditions are stale by design
            conds = {c.get("type"): c for c in (it.get("status", {}) or {}).get("conditions", []) or []}
            stalled = conds.get("Stalled") or {}
            if (kind == "helmrelease" and stalled.get("status") == "True"
                    and stalled.get("reason") in _HARD_HR_STALLED_REASONS):
                hard[f"{key}:stalled"] = (f"flux helmrelease stalled: {ref} [{stalled.get('reason')}] "
                                          f"{(stalled.get('message') or '')[:200]}")
            rd = conds.get("Ready") or {}
            if rd.get("status") == "False":
                reason, msg = rd.get("reason", ""), (rd.get("message") or "")[:200]
                soft[key] = f"flux {kind} not ready: {ref} [{reason}] {msg}"
                if _TRANSIENT_RE.search(f"{reason} {msg}"):
                    pending[key] = soft[key]
            elif rd.get("status") == "Unknown" or (
                    kind == "helmrelease" and (conds.get("Reconciling") or {}).get("status") == "True"):
                why = "Ready=Unknown" if rd.get("status") == "Unknown" else "Reconciling=True"
                soft[f"{key}:settling"] = pending[f"{key}:settling"] = \
                    f"flux {kind} not settled yet: {ref} ({why}) {(rd.get('message') or '')[:120]}"
            elif (conds.get("Reconciling") or {}).get("status") == "True":
                pending[key] = f"{key} reconciling"
    for ns in sorted(namespaces):
        items = _kubectl_json(["get", "pods", "-n", ns])
        if items is None:
            soft[f"pods:{ns}:unreadable"] = f"pods in namespace {ns} unreadable"
            continue
        for p in items:
            md = p.get("metadata", {}) or {}
            name = md.get("name")
            if md.get("deletionTimestamp"):
                continue  # an old replica terminating is not the new state
            if failed_workloads and _job_workload(ns, p) in failed_workloads:
                continue  # Job workload already had Failed pods BEFORE the apply (F-08d5bc72)
            st = p.get("status", {}) or {}
            phase = st.get("phase")
            if phase == "Succeeded":
                continue  # completed Job pod
            pk = f"pod:{ns}/{name}"
            if phase == "Failed":
                hard[f"{pk}:failed"] = f"{ns}/{name}: phase=Failed"
                continue
            for cs in (st.get("initContainerStatuses") or []) + (st.get("containerStatuses") or []):
                w = ((cs.get("state") or {}).get("waiting") or {})
                if w.get("reason") in _POD_HARD_WAITING:
                    hard[f"{pk}:{w['reason']}"] = f"{ns}/{name}: {w['reason']}"
            ready = {c.get("type"): c.get("status") for c in st.get("conditions") or []}.get("Ready")
            for cs in st.get("containerStatuses") or []:
                cname = cs.get("name")
                try:
                    rcount = int(cs.get("restartCount", 0) or 0)
                except (TypeError, ValueError):
                    rcount = 0
                restarts[(ns, name, cname)] = rcount
                if rcount >= 5 and not cs.get("ready", False):
                    hard[f"{pk}:restarts"] = f"{ns}/{name}: {rcount} restarts, not ready"
                if restart_base is not None:
                    base = restart_base.get((ns, name, cname), 0)
                    if rcount > base:
                        soft[f"{pk}:restarted"] = (f"{ns}/{name}[{cname}]: restartCount "
                                                   f"{base}->{rcount} since the pre-apply baseline")
                        if detail is not None:
                            d = detail.setdefault(f"{pk}:restarted", {
                                "ns": ns, "pod": name, "pod_ready": ready == "True",
                                "containers": {}})
                            d["containers"][cname] = {
                                "base": base, "count": rcount,
                                "in_baseline": (ns, name, cname) in restart_base,
                                "ready": bool(cs.get("ready", False))}
            if ready != "True":
                soft[f"{pk}:notready"] = f"{ns}/{name}: not ready (phase={phase})"
    return hard, soft, pending, restarts


def collect_health(namespaces, baseline=None, detail=None):
    """One health reading -> (hard, soft, pending): dicts key -> text.
    `detail` (optional dict) receives the restart facts, see _read_health."""
    # No baseline -> no restart comparison is possible (None), rather than
    # treating every historical restart as new. main() always passes one.
    restart_base = baseline.get("restarts", {}) if baseline is not None else None
    hard, soft, pending, _ = _read_health(
        namespaces, restart_base,
        (baseline or {}).get("failed_workloads") or None, detail=detail)
    return hard, soft, pending


def capture_baseline(namespaces, reader=None):
    """PRE-APPLY reading. Returns {keys, pods, restarts, report, unreadable}.

    keys    = failure/not-settled keys present before any merge (excluded from
              the gate's verdict, reported instead)
    pods    = pod objects already unhealthy (all their keys are excluded)
    unreadable = non-empty means the baseline is unusable -> do not merge."""
    fw_probe = reader is None  # injected test readers do not get the extra kubectl call
    reader = reader or _read_health
    try:
        hard, soft, _, restarts = reader(namespaces, None)
        failed_wl = (_failed_job_workloads(namespaces) if fw_probe else set()) or set()
    except Exception as e:  # noqa: BLE001 -- any failure here = unusable baseline
        return {"keys": set(), "pods": set(), "restarts": {}, "report": {},
                "failed_workloads": set(),
                "unreadable": [f"baseline reading failed: {type(e).__name__}: {e}"]}
    allk = {**soft, **hard}
    unreadable = [v for k, v in allk.items() if k.endswith(":unreadable")]
    keys = {k for k in allk if not k.endswith(":unreadable")}
    return {"keys": keys, "pods": {_pod_obj(k) for k in keys if _pod_obj(k)},
            "restarts": restarts, "report": {k: allk[k] for k in sorted(keys)},
            "failed_workloads": failed_wl, "unreadable": unreadable}


# ── churn vs regression (plan 6.1, operator approval A8, 2026-12-08) ─────────
# etcd elects a new leader dozens of times a day on CI-busy days; each election
# stalls the apiserver, and a leader-elected controller that cannot renew its
# lease exits ON PURPOSE and is restarted once. When that controller shares a
# namespace with the batch, its restartCount rises versus the pre-apply
# baseline and the gate reverted a healthy batch (2026-12-06 00:10 UTC:
# envoy-gateway lost its lease during 3-4 leader changes while the batch was a
# cloudflared bump; autonomy row 289). The rule below clears exactly that and
# nothing wider:
#   * a restart of a pod the batch TOUCHED always fails (unchanged);
#   * a restart of an UNTOUCHED pod is cleared only when ALL hold -- the
#     container is on the git-tracked list (CHURN_LIST_PATH); the pod existed in
#     the pre-apply baseline and its app is not in the batch; it is not a client
#     of a batch workload (`clients_of`, `shared_infra`); restart delta is
#     exactly 1 for the whole pod and pod + container are Ready again; its
#     PREVIOUS log shows lease loss / an apiserver timeout / "no leader" as
#     the exit cause (churn_log_signal); and Prometheus shows an etcd leader
#     change or a leaderless member in the gate window. The list must be
#     committed and clean in git (churn_list_git_error);
#   * at most CHURN_MAX_CLEARED cleared restart per gate run; the settle window
#     then re-arms ONCE and needs CLEAN_READINGS_REQUIRED fresh clean readings;
#   * logs, Prometheus or the list unreadable => not cleared => revert.
# A revert whose ONLY remaining problems are restarts that met every evidence
# condition but exceeded the cap is "churn-attributed": the batch is still
# reverted (conservative), but the autonomy rows are written as
# `reverted-churn`, which does not reset earned autonomy (fast_lane.py).
CHURN_LIST_PATH = SCRIPT_DIR / "auto-update-churn-components.yaml"
CHURN_MAX_CLEARED = 1
CHURN_PROM_LOOKBACK_S = 300   # Prometheus window starts this long before the baseline
_CHURN_KINDS = {"deployment", "statefulset", "static"}
_CHURN_POD_SUFFIX = {
    "deployment": r"-[a-z0-9]{6,10}-[a-z0-9]{5}",
    "statefulset": r"-[0-9]+",
    "static": r"-[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?",
}
_CHURN_LEASE_RE = re.compile(
    r"leader ?election lost|failed to renew lease|lost (?:the )?lease|stopped leading|"
    r"error retrieving (?:resource|lease) lock|unable to renew lease|leaderelection lost", re.I)
_CHURN_NOLEADER_RE = re.compile(r"etcdserver: (?:no leader|leader changed)|\bno leader\b", re.I)
_CHURN_APISERVER_RE = re.compile(
    r"10\.96\.0\.1|kubernetes\.default|kube-?apiserver|/apis?/[a-z0-9]", re.I)
_CHURN_TIMEOUT_RE = re.compile(
    r"context deadline exceeded|client\.timeout exceeded|i/o timeout|tls handshake timeout|"
    r"timed out|unable to return a response in the time allotted|http2: client connection lost",
    re.I)
# A crash marker after the last churn line means the exit had another cause.
_CHURN_CRASH_RE = re.compile(
    r"^\s*panic:|fatal error:|Traceback \(most recent call last\)|Unhandled\w*Rejection|"
    r"uncaught exception|SIGSEGV|SIGABRT|segmentation (?:fault|violation)|out of memory|OOMKilled",
    re.I)
# Goroutine-dump / stack lines (klog Fatal prints one) are not log lines.
_CHURN_STACK_RE = re.compile(r"^\s*$|^\s|^goroutine \d+ \[|^created by |^[\w./*()\[\]{}-]+\(.*\)$")
CHURN_LOG_TAIL_LINES = 60
_PROM_PROXY = "/api/v1/namespaces/monitoring/services/kube-prometheus-stack-prometheus:9090/proxy"


def churn_list_git_error(path):
    """None when `path` is tracked by git and identical to HEAD, else why not.

    The list must be the REVIEWED one (reviewer fix 2026-12-08): the nightly
    runs in a worktree shared with other sessions, so an uncommitted or
    untracked edit would otherwise widen what an unattended gate forgives."""
    try:
        rel = str(Path(path).resolve().relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return f"churn list {path} is outside the repository"
    rc, out, _ = run(["git", "-C", str(REPO_ROOT), "ls-files", "--error-unmatch", "--", rel], timeout=30)
    if rc != 0:
        return "churn list is not tracked by git"
    rc, out, _ = run(["git", "-C", str(REPO_ROOT), "status", "--porcelain", "--", rel], timeout=30)
    if rc != 0:
        return "git status of the churn list unreadable"
    if (out or "").strip():
        return f"churn list has uncommitted changes ({(out or '').strip()[:60]})"
    return None


def load_churn_list(path=None):
    """(entries, shared_infra, error). FAIL-CLOSED: an unreadable/unparseable
    file, or a malformed `shared_infra` (it NARROWS what clears, so a broken one
    would widen it), yields no entries at all + the error. A malformed single
    entry is dropped (it can only ever have widened the rule) and reported.
    The DEFAULT list (path None, i.e. every real gate run) must also be
    committed and clean in git, else nothing clears (churn_list_git_error)."""
    if path is None:
        try:
            gerr = churn_list_git_error(CHURN_LIST_PATH)
        except Exception as e:  # noqa: BLE001
            gerr = f"git check failed ({type(e).__name__}: {e})"
        if gerr:
            return [], set(), f"{gerr} -- nothing may clear"
    path = Path(path or CHURN_LIST_PATH)
    try:
        doc = yaml.safe_load(path.read_text()) or {}
    except Exception as e:  # noqa: BLE001
        return [], set(), f"churn list unreadable ({type(e).__name__}: {e})"
    shared = doc.get("shared_infra", [])
    if not isinstance(shared, list) or not all(isinstance(s, str) and "/" in s for s in shared):
        return [], set(), "churn list `shared_infra` malformed -- nothing may clear"
    entries, bad = [], []
    for i, e in enumerate(doc.get("components") or []):
        ok = (isinstance(e, dict)
              and all(isinstance(e.get(k), str) and e.get(k) for k in ("namespace", "workload", "container"))
              and e.get("kind") in _CHURN_KINDS
              and (e.get("app") is None or (isinstance(e.get("app"), str) and "/" in e["app"]))
              and isinstance(e.get("clients_of", []), list)
              and all(isinstance(c, str) and "/" in c for c in e.get("clients_of", [])))
        if ok:
            entries.append(e)
        else:
            bad.append(i)
    err = f"churn list: malformed component entr(y/ies) {bad} ignored" if bad else None
    return entries, set(shared), err


def churn_entry_for(entries, ns, pod, container):
    """The list entry naming this exact container of this pod's workload, else None."""
    for e in entries or ():
        if e["namespace"] != ns or e["container"] != container:
            continue
        if re.fullmatch(re.escape(e["workload"]) + _CHURN_POD_SUFFIX[e["kind"]], pod or ""):
            return e
    return None


def _churn_signal_line(line):
    return bool(_CHURN_LEASE_RE.search(line) or _CHURN_NOLEADER_RE.search(line)
                or (_CHURN_APISERVER_RE.search(line) and _CHURN_TIMEOUT_RE.search(line)))


def churn_log_signal(text):
    """(matched, line, why) for a previous container log whose TERMINATION was
    lease loss / no leader / an apiserver timeout. An apiserver timeout needs
    BOTH an apiserver reference and a timeout token on the same line.

    The signal must be the terminal cause (reviewer fix 2026-12-08): transient
    'error retrieving resource lock' lines are routine on election-heavy days
    and are retried, so one anywhere in 400 lines proves nothing about why the
    container exited. The LAST signal line must therefore be followed by no
    crash marker (panic, fatal error, traceback, unhandled rejection, segfault,
    OOM) and by at most CHURN_LOG_TAIL_LINES log lines (goroutine-dump lines
    are not counted). Recorded 12-06 envoy-gateway shutdown: 36 lines."""
    lines = (text or "").splitlines()
    last = None
    for i, line in enumerate(lines):
        if _churn_signal_line(line):
            last = i
    if last is None:
        return False, None, "previous log shows no lease loss, apiserver timeout or 'no leader'"
    after = lines[last + 1:]
    for line in after:
        if _CHURN_CRASH_RE.search(line):
            return False, None, (f"previous log shows a crash AFTER the last churn line "
                                 f"({line.strip()[:120]!r}): not a churn exit")
    n_after = sum(1 for line in after if not _CHURN_STACK_RE.search(line))
    if n_after > CHURN_LOG_TAIL_LINES:
        return False, None, (f"last churn line is {n_after} log lines before the exit "
                             f"(> {CHURN_LOG_TAIL_LINES}): not the terminal cause")
    return True, lines[last].strip()[:240], None


def read_previous_log(ns, pod, container):
    """The previous container instance's log, or None when unreadable."""
    rc, out, _ = run(["kubectl", "logs", "-n", ns, pod, "-c", container, "--previous",
                      "--tail=400"], timeout=60)
    if rc != 0:
        return None
    return out


def _prom_query(expr):
    from urllib.parse import quote
    rc, out, _ = run(["kubectl", "get", "--raw", f"{_PROM_PROXY}/api/v1/query?query={quote(expr)}"],
                     timeout=60)
    if rc != 0:
        return None
    try:
        d = json.loads(out or "{}")
    except ValueError:
        return None
    if d.get("status") != "success":
        return None
    return (d.get("data") or {}).get("result")


def read_etcd_churn(window_s):
    """{'leader_changes': float, 'has_leader_min': float} over the last
    `window_s` seconds, or None when Prometheus is unreadable OR either metric
    is absent (an empty vector is not evidence of calm)."""
    w = max(60, int(window_s))
    out = {}
    for key, expr in (("leader_changes", f"sum(increase(etcd_server_leader_changes_seen_total[{w}s]))"),
                      ("has_leader_min", f"min(min_over_time(etcd_server_has_leader[{w}s]))")):
        res = _prom_query(expr)
        if not res:
            return None
        try:
            out[key] = float(res[0]["value"][1])
        except (KeyError, IndexError, TypeError, ValueError):
            return None
    return out


def churn_context(batch_apps, baseline, started_at=None, log_reader=None, prom_reader=None,
                  list_path=None, clock=time.time):
    """Everything evaluate_churn_restart needs for ONE gate run. `batch_apps`
    is the set of (ns, app) the merged PRs touch."""
    entries, shared, err = load_churn_list(list_path)
    if err:
        log(f"  !! {err}")
    return {"entries": entries, "shared_infra": shared, "list_error": err,
            "batch_apps": {f"{ns}/{app}" for ns, app in (batch_apps or ())},
            "baseline_restarts": dict((baseline or {}).get("restarts") or {}),
            "started_at": started_at if started_at is not None else clock(),
            "clock": clock,
            "log_reader": log_reader or read_previous_log,
            "prom_reader": prom_reader or read_etcd_churn,
            "max_cleared": CHURN_MAX_CLEARED,
            # mutable per-run state
            "cleared": {}, "verdicts": {}, "rearmed": False}


def evaluate_churn_restart(rec, ctx):
    """Judge ONE restarted pod (a `detail` record from _read_health).

    Returns {'status': 'qualified'|'pending'|'refused'|'unreadable', 'why': str,
    'evidence': {...}}. 'qualified' means every evidence condition holds (the
    cap is applied by the caller); 'pending' means it may still qualify once the
    pod is Ready again. Checks run cheapest-first; logs and Prometheus are read
    only for a structurally eligible restart."""
    ns, pod = rec.get("ns"), rec.get("pod")
    conts = rec.get("containers") or {}
    ev = {"pod": f"{ns}/{pod}"}

    def out(status, why):
        return {"status": status, "why": why, "evidence": ev}

    if ctx.get("list_error") and not ctx.get("entries"):
        return out("unreadable", ctx["list_error"])
    delta = sum(max(0, int(c.get("count", 0)) - int(c.get("base", 0))) for c in conts.values())
    ev["restart_delta"] = delta
    if len(conts) != 1:
        return out("refused", f"{len(conts)} containers restarted in one pod (delta {delta}), not a single churn restart")
    (cname, c), = conts.items()
    ev["container"] = cname
    entry = churn_entry_for(ctx.get("entries"), ns, pod, cname)
    if entry is None:
        return out("refused", "container not on the churn list (runbooks/auto-update-churn-components.yaml)")
    ev["list_entry"] = f"{entry['namespace']}/{entry['workload']}[{entry['container']}]"
    if not c.get("in_baseline"):
        return out("refused", "pod not in the pre-apply baseline -- created during the batch, counts as touched")
    batch = ctx.get("batch_apps") or set()
    if entry.get("app") and entry["app"] in batch:
        return out("refused", f"its app {entry['app']} is in the batch (touched)")
    hit = sorted(batch & set(ctx.get("shared_infra") or ()))
    if hit:
        return out("refused", f"batch touches shared infra {hit}: every listed component is a client")
    hit = sorted(batch & set(entry.get("clients_of") or ()))
    if hit:
        return out("refused", f"client of a workload in the batch: {hit}")
    if delta != 1:
        return out("refused", f"restart delta {delta} (only exactly 1 may clear)")
    if not (rec.get("pod_ready") and c.get("ready")):
        return out("pending", "restarted once but not Ready again yet")
    try:
        text = ctx["log_reader"](ns, pod, cname)
    except Exception as e:  # noqa: BLE001
        text = None
        ev["log_error"] = f"{type(e).__name__}: {e}"
    if text is None:
        return out("unreadable", "previous container log unreadable (fail-closed)")
    matched, line, why_not = churn_log_signal(text)
    if not matched:
        return out("refused", why_not)
    ev["log_line"] = line
    window = ctx["clock"]() - ctx["started_at"] + CHURN_PROM_LOOKBACK_S
    try:
        prom = ctx["prom_reader"](window)
    except Exception as e:  # noqa: BLE001
        prom = None
        ev["prom_error"] = f"{type(e).__name__}: {e}"
    if prom is None:
        return out("unreadable", "Prometheus etcd leader metrics unreadable (fail-closed)")
    ev["etcd"] = prom
    if not (prom.get("leader_changes", 0) >= 0.5 or prom.get("has_leader_min", 1) < 1):
        return out("refused", "no etcd leader change or leaderless member in the gate window")
    return out("qualified", "lease/apiserver churn restart of an untouched control-plane container")


def _churn_filter(soft, detail, ctx):
    """Apply the churn rule to one reading. Returns (soft', newly_cleared[])
    where soft' drops restart keys that are (or stay) cleared and annotates
    the ones that are not with the reason."""
    if not ctx:
        return soft, []
    soft = dict(soft)
    newly = []
    for key in sorted(k for k in soft if k.startswith("pod:") and k.endswith(":restarted")):
        rec = (detail or {}).get(key)
        if rec is None:
            continue  # no structured facts (injected reader) -> never cleared
        sig = tuple(sorted((n, c.get("count")) for n, c in (rec.get("containers") or {}).items()))
        if ctx["cleared"].get(key, {}).get("sig") == sig:
            del soft[key]  # same restart already cleared earlier in this run
            continue
        prev = ctx["verdicts"].get(key)
        if prev is not None and prev["sig"] == sig and prev["v"]["status"] in ("refused", "qualified",
                                                                             "unreadable"):
            # A settled verdict is not re-read every 30 s; 'unreadable' is
            # STICKY on purpose: evidence that could not be read once does not
            # turn into a clearance on a later reading (fail closed -> revert).
            v = prev["v"]
        else:
            v = evaluate_churn_restart(rec, ctx)
            ctx["verdicts"][key] = {"sig": sig, "v": v}
        if v["status"] == "qualified" and key not in ctx["cleared"] \
                and len(ctx["cleared"]) < ctx["max_cleared"]:
            ctx["cleared"][key] = {"sig": sig, "evidence": v["evidence"]}
            log(f"  churn: cleared {v['evidence'].get('pod')}[{v['evidence'].get('container')}] "
                f"restart 1 -- {v['why']}; log: {v['evidence'].get('log_line')!r}; "
                f"etcd: {v['evidence'].get('etcd')}")
            newly.append(key)
            del soft[key]
            continue
        why = v["why"] if v["status"] != "qualified" else \
            f"met the churn evidence but the cap of {ctx['max_cleared']} cleared restart(s) per window is used"
        if v["status"] == "qualified":
            v = dict(v, over_cap=True)
            ctx["verdicts"][key] = {"sig": sig, "v": v}
        soft[key] = f"{soft[key]} [not cleared as churn: {why}]"
    return soft, newly


def churn_attribution(fail_keys, ctx):
    """True when a FAILED gate's remaining problems are all restarts that met
    every churn evidence condition and were refused only by the cap."""
    if not ctx or not fail_keys:
        return False
    for k in fail_keys:
        v = (ctx["verdicts"].get(k) or {}).get("v") or {}
        if not (k.endswith(":restarted") and v.get("status") == "qualified" and v.get("over_cap")):
            return False
    return True


def settle_health(namespaces, collect=None, sleep=time.sleep, now=time.monotonic,
                  timeout=None, poll=None, baseline=None, churn=None):
    """Poll until settled or the window ends. Return (ok, problems[], info{}).

    OK only after CLEAN_READINGS_REQUIRED consecutive fully clean readings
    (pre-existing failures from `baseline` excluded). NOT ok when a failure
    PERSISTS: the same hard signal on HARD_CONFIRM_POLLS consecutive readings,
    or any not-clean key present in two consecutive readings once the window
    is over. A problem that clears on re-poll is transient (the 2026-10-23
    concurrent-push incident). After the window, up to SETTLE_GRACE_POLLS more
    readings may confirm either verdict; if neither is reached the gate FAILS
    CLOSED ("did not settle"). A reading that raises is a failure key.

    `churn` (a churn_context() dict, or None = the pre-2026-12-08 behaviour
    exactly) lets ONE restart of an untouched control-plane container clear
    under the evidence rule of evaluate_churn_restart; the window then re-arms
    once and needs CLEAN_READINGS_REQUIRED fresh clean readings. `collect` may
    return (hard, soft, pending) or (hard, soft, pending, restart_detail)."""
    if collect is None:
        def collect(ns):
            det = {}
            h, s_, p = collect_health(ns, baseline, detail=det)
            return h, s_, p, det
    timeout = SETTLE_TIMEOUT_S if timeout is None else timeout
    poll = SETTLE_POLL_S if poll is None else poll
    base_keys = set((baseline or {}).get("keys", ()))
    base_pods = set((baseline or {}).get("pods", ()))
    preexisting = {}

    def _split(d):
        out = {}
        for k, v in d.items():
            if k in base_keys or (_pod_obj(k) and _pod_obj(k) in base_pods):
                preexisting[k] = v
            else:
                out[k] = v
        return out

    def _reading():
        try:
            r = collect(namespaces)
            h, s_, p = r[0], r[1], r[2]
            det = r[3] if len(r) > 3 else {}
            soft_, newly_ = _churn_filter(_split(s_ or {}), det, churn)
        except Exception as e:  # noqa: BLE001 -- fail closed: unreadable, not healthy
            msg = f"health reading failed: {type(e).__name__}: {e}"
            log(f"  !! {msg}")
            return {}, {"gate:reading-failed": msg}, {}, []
        return _split(h or {}), soft_, p or {}, newly_

    def _info(n, fail_keys=None):
        if preexisting:
            log(f"  ({len(preexisting)} pre-existing problem(s) excluded from the verdict, "
                f"present before the apply)")
        info = {"readings": n, "preexisting": sorted(set(preexisting.values()))}
        if churn:
            info["churn"] = {
                "cleared": [v["evidence"] for v in churn["cleared"].values()],
                "not_cleared": {k: v["v"]["why"] for k, v in churn["verdicts"].items()
                                if k not in churn["cleared"]},
                "rearmed": churn["rearmed"],
                "attributed": churn_attribution(fail_keys, churn) if fail_keys is not None else False,
                "list_error": churn.get("list_error"),
            }
        return info

    t0 = now()
    prev_keys, hard_streak, n = None, {}, 0
    clean_streak, past_deadline, grace = 0, False, 0
    while True:
        n += 1
        hard, soft, pending, newly = _reading()
        keys = set(hard) | set(soft)
        if newly:
            # A restart was just cleared as churn. This reading does not count
            # as clean; the window re-arms ONCE, and CLEAN_READINGS_REQUIRED
            # fresh clean readings are needed from here.
            clean_streak = 0
            hard_streak = {k: hard_streak.get(k, 0) + 1 for k in hard}
            # The clearing reading must still FAIL on whatever else it shows
            # (reviewer fix 2026-12-08): a hard signal confirmed on this very
            # reading would otherwise be skipped and could vanish unjudged.
            confirmed = [k for k, c in hard_streak.items() if c >= HARD_CONFIRM_POLLS]
            if confirmed:
                return False, ([hard[k] for k in confirmed]
                               + [hard[k] for k in hard if k not in confirmed]
                               + list(soft.values())), _info(n, keys)
            if not churn["rearmed"]:
                churn["rearmed"] = True
                t0, past_deadline, grace = now(), False, 0
                log(f"  churn: settle window re-armed ({timeout}s); needs "
                    f"{CLEAN_READINGS_REQUIRED} fresh clean readings")
            if past_deadline or now() - t0 + poll > timeout:
                persistent = keys & (prev_keys or set())
                if persistent:
                    return False, [(hard.get(k) or soft.get(k)) for k in sorted(persistent)], \
                        _info(n, keys)
            prev_keys = keys
            sleep(poll)
            continue
        if not keys:
            clean_streak += 1
            hard_streak = {}
            if clean_streak >= CLEAN_READINGS_REQUIRED:
                log(f"  health settled clean: {clean_streak} consecutive clean readings "
                    f"(reading {n})")
                return True, [], _info(n)
        else:
            clean_streak = 0
            hard_streak = {k: hard_streak.get(k, 0) + 1 for k in hard}
            confirmed = [k for k, c in hard_streak.items() if c >= HARD_CONFIRM_POLLS]
            if confirmed:
                return False, ([hard[k] for k in confirmed]
                               + [hard[k] for k in hard if k not in confirmed]
                               + list(soft.values())), _info(n, keys)
            if prev_keys:
                cleared = prev_keys - keys
                if cleared:
                    log(f"  {len(cleared)} problem(s) cleared on re-poll (transient)")
        if past_deadline or now() - t0 + poll > timeout:
            persistent = keys & (prev_keys or set())
            if persistent:
                msgs = [(hard.get(k) or soft.get(k)) for k in sorted(persistent)]
                # Attribution judges EVERY problem of this reading, not only
                # the persistent ones (reviewer fix 2026-12-08): a fresh real
                # regression next to an over-cap churn restart must reset
                # earned autonomy.
                return False, msgs, _info(n, keys)
            if past_deadline:
                grace += 1
            else:
                past_deadline = True
                log("  settle window over; confirming the verdict "
                    f"(up to {SETTLE_GRACE_POLLS} more reading(s))")
            if grace >= SETTLE_GRACE_POLLS:
                msgs = [f"health did not settle: no {CLEAN_READINGS_REQUIRED} consecutive clean "
                        f"readings within the window + {SETTLE_GRACE_POLLS} grace reading(s) "
                        f"(fail-closed)"]
                return False, msgs + [(hard.get(k) or soft.get(k)) for k in sorted(keys)], \
                    _info(n, keys | {"gate:did-not-settle"})
        if keys:
            log(f"  reading {n}: {len(keys)} not clean ({len(hard)} hard, "
                f"{len(pending)} lagging) -- re-polling in {poll}s")
        else:
            log(f"  reading {n}: clean ({clean_streak}/{CLEAN_READINGS_REQUIRED}) -- "
                f"confirming in {poll}s")
        prev_keys = keys
        sleep(poll)


def settle_timeout_for(apps, policy):
    """Settle window for THIS batch: SETTLE_TIMEOUT_S, extended only when a
    touched (ns, app) has a `settle_budget_s` entry in the policy (keyed
    "<ns>/<app>"). Slow-start components (openclaw: ~7 min to Ready after an
    image change) get their budget; a batch that does not touch them keeps the
    default. A malformed entry is ignored (default window), never a longer one."""
    budgets = (policy or {}).get("settle_budget_s") or {}
    best = SETTLE_TIMEOUT_S
    for ns, app in apps:
        v = budgets.get(f"{ns}/{app}") if isinstance(budgets, dict) else None
        if isinstance(v, int) and not isinstance(v, bool) and v > best:
            best = v
    return best


def post_apply_health(namespaces, baseline=None, timeout=None, churn=None):
    """Compat wrapper: the settling health gate. Returns (ok, problems[], info{})."""
    return settle_health(namespaces, baseline=baseline, timeout=timeout, churn=churn)


def merge_pr(number):
    rc, out, err = run(["gh", "pr", "merge", str(number), "--squash", "--delete-branch"], timeout=120)
    if rc != 0:
        return None, err.strip()
    # resolve the squash commit for potential revert. From here on the PR IS
    # merged: nothing may raise (a raise would orphan the merge unreverted).
    time.sleep(3)
    rc2, out2, _ = run(["gh", "pr", "view", str(number), "--json", "mergeCommit"], timeout=45)
    sha = None
    if rc2 == 0:
        try:
            sha = ((json.loads(out2 or "{}") or {}).get("mergeCommit") or {}).get("oid")
        except (ValueError, AttributeError):
            sha = None
    return sha or "unknown", None


def _resolve_merge_sha(number):
    """Fallback for a merge whose sha `gh` did not return: the squash commit on
    origin/main whose subject ends in '(#N)'. None if not found."""
    run(["git", "-C", str(REPO_ROOT), "fetch", "origin", "main"], timeout=90)
    rc, out, _ = run(["git", "-C", str(REPO_ROOT), "log", "origin/main", "-n", "200",
                      "--format=%H %s"], timeout=30)
    if rc != 0:
        return None
    for line in out.splitlines():
        sha, _, subj = line.partition(" ")
        if subj.rstrip().endswith(f"(#{number})"):
            return sha
    return None


def git_sync():
    run(["git", "-C", str(REPO_ROOT), "fetch", "origin", "main"], timeout=90)
    run(["git", "-C", str(REPO_ROOT), "merge", "--ff-only", "origin/main"], timeout=60)


def reconcile(apps):
    run(["flux", "reconcile", "source", "git", "flux-system"], timeout=120)
    for ns, app in sorted(apps):
        run(["flux", "reconcile", "kustomization", app, "-n", ns, "--with-source"], timeout=180)


def revert_batch(merged):
    """Revert every merged PR (newest first). Returns (reverted_shas, failed)
    where failed = [{number, sha, reason}] -- every merge that is NOT reverted
    on origin/main, with the reason. Never raises."""
    reverted, failed = [], []
    try:
        git_sync()
    except Exception as e:  # noqa: BLE001
        log(f"  !! git sync before revert failed: {e}")
    for c in reversed(list(merged)):
        num, sha = c.get("number"), c.get("merge_sha")
        try:
            if not sha or sha == "unknown":
                sha = _resolve_merge_sha(num)
                if sha:
                    c["merge_sha"] = sha
            if not sha:
                failed.append({"number": num, "sha": None, "reason": "merge sha unknown"})
                continue
            rc, _, err = run(["git", "-C", str(REPO_ROOT), "revert", "--no-edit", sha], timeout=60)
            if rc == 0:
                reverted.append(sha)
            else:
                log(f"  !! revert of {sha[:8]} failed: {err.strip()}")
                failed.append({"number": num, "sha": sha, "reason": f"git revert: {err.strip()[:200]}"})
        except Exception as e:  # noqa: BLE001
            failed.append({"number": num, "sha": sha, "reason": f"{type(e).__name__}: {e}"})
    if reverted:
        rc, _, err = run(["git", "-C", str(REPO_ROOT), "push", "origin", "main"], timeout=120)
        if rc != 0:
            log(f"  !! push of {len(reverted)} revert commit(s) FAILED: {err.strip()}")
            failed += [{"number": None, "sha": s_, "reason": f"revert not pushed: {err.strip()[:200]}"}
                       for s_ in reverted]
            reverted = []
    return reverted, failed


def record_autonomy(merged, outcome):
    """One component_autonomy row per merged PR (B.4/B.5). A failed write is
    LOUD in the log and in the JSON (`error`), never silent — but it does not
    undo a healthy merge: the record is bookkeeping, the merge is the change."""
    out = []
    slot = os.environ.get("MAINTENANCE_WINDOW_SLOT") or None
    for c in merged:
        try:
            rid = fast_lane.record(
                component=str(c["dep"]).rsplit("/", 1)[-1], dep=c["dep"], version=c["new"],
                lane="pr", fast_lane=c.get("fast_lane", "normal"), outcome=outcome,
                window_slot=slot, finding_ref=c.get("security_ref"),
                notes=f"PR #{c['number']} {c.get('merge_sha') or ''}".strip())
            out.append({"dep": c["dep"], "id": rid, "outcome": outcome})
        except Exception as e:
            log(f"  !! autonomy record FAILED for {c['dep']}: {e}")
            out.append({"dep": c["dep"], "error": str(e), "outcome": outcome})
    return out


# ── findings / alert ─────────────────────────────────────────────────────────
def _writer():
    try:
        sys.path.insert(0, str(SCRIPT_DIR / "lib"))
        from findings_writer import (FindingsWriter, cycle_id_from_env,  # type: ignore
                                      trigger_from_env, git_head)
        return FindingsWriter(
            dsn=os.environ.get("SWEEP_PG_DSN"),
            section="version",
            cycle_id=cycle_id_from_env(),
            trigger=trigger_from_env(),
            git_head=git_head(),
            producer="script",
        )
    except Exception as e:
        log(f"  (findings writer unavailable: {e})")
        return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="merge safe PRs (needs cron trigger)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)
    if args.json:
        # Fence stdout for the whole run: anything printed by a library (the
        # findings writer, an imported module's banner) goes to stderr, and only
        # emit_json() reaches the real stdout. See emit_json's docstring.
        sys.stdout = sys.stderr

    trigger = os.environ.get("SWEEP_TRIGGER", "manual")
    force = os.environ.get("AUTO_UPDATE_APPLY") == "1"
    apply = args.apply and (trigger == "cron" or force)
    apply_blocked = args.apply and not apply

    policy = load_policy()
    checker = _load_version_checker()
    prs = list_renovate_prs()
    log(f"== auto-update: {len(prs)} open Renovate PR(s) · policy v{policy.get('version','?')} "
        f"· trigger={trigger} · mode={'APPLY' if apply else 'dry-run'} ==")
    # A lapsed or unreadable waiver is reported ONCE per run, so the operator
    # sees the cooldown is back in force and prunes the entry — silently
    # ignoring it would look identical to the waiver still working.
    _act, _exp, _mal = age_waivers(policy)
    for _pat, _until in _exp:
        log(f"   age_waive {_pat!r} EXPIRED {_until} — cooldown back in force; prune it")
    for _why in _mal:
        log(f"!! age_waive entry ignored (fail-closed, does NOT waive): {_why}")

    classified = [classify(pr, policy, checker) for pr in prs]
    safe = [c for c in classified if c["verdict"] == "safe"]
    held = [c for c in classified if c["verdict"] == "hold"]

    lane_counts: dict = {}
    for c in classified:
        lane_counts[c.get("lane", "PLAN")] = lane_counts.get(c.get("lane", "PLAN"), 0) + 1
    for c in classified:
        icon = "✅" if c["verdict"] == "safe" else "⏸️ "
        log(f"{icon} #{c['number']} {c.get('dep','?')} {c.get('cur','')}→{c.get('new','')} "
            f"[{c.get('update_type','?')}] — {c['reason']}")

    result = {"trigger": trigger, "apply": apply, "safe": safe, "held": held,
              "lane_counts": lane_counts,
              "merged": [], "reverted": [], "health": None,
              # where the fast lanes read from — "unverified" means that lane
              # was OFF this run (fail-safe), not that it found nothing
              "fast_lane_sources": dict(fast_lane.SOURCE)}

    if apply_blocked:
        log("\n-- --apply given but trigger is not 'cron' (and AUTO_UPDATE_APPLY≠1): "
            "staying read-only. This is the manual-sweep guard. --")
    if not apply:
        w = _writer()
        if w:
            with w:
                if safe:
                    w.emit("monitor", f"{len(safe)} safe update(s) ready to auto-merge at the next maintenance window",
                           action="The maintenance-window-agent applies these at Step 0 of the next window (nightly 03:30 daily, or sat/sun 09:00). The sweep is read-only and will NOT merge them. To apply now, run with AUTO_UPDATE_APPLY=1 --apply.",
                           subsection="auto-update",
                           metadata={"safe": [f"#{c['number']} {c['dep']}" for c in safe]})
        if args.json:
            emit_json(result)
        log(f"\n== {len(safe)} safe / {len(held)} held · dry-run (no changes) ==")
        log("   risk lanes: " + ", ".join(f"{k}={v}" for k, v in sorted(lane_counts.items())))
        return 0

    # ---- APPLY ----
    if not safe:
        log("\n== nothing safe to merge ==")
        if args.json:
            emit_json(result)
        return 0

    # Scope + PRE-APPLY baseline BEFORE any merge (2026-10-26). A PR whose
    # changed-file list is unreadable has an unknown gate scope and is not
    # merged; an unreadable baseline means the gate cannot work, so nothing is
    # merged at all (fail closed).
    plan, apps_by_pr = [], {}  # apps kept OUT of the PR dicts: `safe` is JSON-emitted
    for c in safe:
        apps = affected_apps(c["number"])
        if apps is None:
            log(f"  !! #{c['number']} {c['dep']}: changed-file list unreadable -- NOT merging "
                f"(health-gate scope unknown)")
            result.setdefault("skipped", []).append(
                {"number": c["number"], "dep": c["dep"], "reason": "changed-file list unreadable"})
            continue
        apps_by_pr[c["number"]] = apps
        plan.append(c)
    if not plan:
        log("== no PR with a readable gate scope; nothing merged ==")
        if args.json:
            emit_json(result)
        return 1
    scope_ns = {ns for c in plan for ns, _ in apps_by_pr[c["number"]]}
    baseline_at = time.time()  # start of the churn rule's Prometheus window
    baseline = capture_baseline(scope_ns)
    if baseline["unreadable"]:
        log("!! PRE-APPLY BASELINE UNREADABLE -- not merging anything (the health gate "
            "could not tell a regression from a pre-existing failure):")
        for u in baseline["unreadable"]:
            log(f"     - {u}")
        result["baseline_error"] = baseline["unreadable"]
        if args.json:
            emit_json(result)
        return 1
    # POST-APPLY INTEGRATION GATE (2026-11-25): a rule carrying `post_apply_gate:
    # ha-integration` (Home Assistant) lets patches through ONLY with a pre-merge
    # snapshot of every config entry + entity; no snapshot => that PR is not merged.
    ha_snapshot = None
    ha_prs = [c for c in plan if rule_gate(policy, c.get("dep", ""), c.get("update_type")) == "ha-integration"]
    if ha_prs:
        import tempfile
        fd, ha_snapshot = tempfile.mkstemp(prefix="ha-gate-", suffix=".json")
        os.close(fd)
        ok_s, why_s = ha_gate_snapshot(ha_snapshot)
        if not ok_s:
            for c in ha_prs:
                log(f"  !! #{c['number']} {c['dep']}: HA integration snapshot unavailable -- NOT merging ({why_s[-160:]})")
                result.setdefault("skipped", []).append(
                    {"number": c["number"], "dep": c["dep"], "reason": "HA integration snapshot unavailable"})
            plan = [c for c in plan if c not in ha_prs]
            ha_snapshot = None
            if not plan:
                log("== nothing left to merge after dropping un-snapshotted HA bump(s) ==")
                if args.json:
                    emit_json(result)
                return 0
        else:
            log(f"-- HA integration snapshot taken: {why_s.splitlines()[-1] if why_s else 'ok'}")
    result["preexisting"] = list(baseline["report"].values())
    if baseline["keys"]:
        log(f"-- {len(baseline['keys'])} problem(s) already present BEFORE the apply "
            f"(excluded from the gate, reported):")
        for t in list(baseline["report"].values())[:20]:
            log(f"     - {t}")

    merged, all_apps = [], set()
    churn_attributed = False
    # VOICE-LINK STEP (owner decision 2026-12-12): every HA restart this batch
    # causes is followed by runbooks/lib/ha-voice-link-gate.py. Only a start at
    # or after this moment counts, so the gate waits for the rollout's start.
    merge_started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    try:
        for c in plan:
            sha, err = merge_pr(c["number"])
            if err:
                log(f"  !! merge #{c['number']} failed: {err}")
                continue
            c["merge_sha"] = sha
            merged.append(c)
            all_apps |= apps_by_pr[c["number"]]
            log(f"  ✔ merged #{c['number']} {c['dep']} → {c['new']} ({str(sha)[:8]})")
        result["merged"] = [{"number": c["number"], "dep": c["dep"], "new": c["new"],
                             "sha": c.get("merge_sha"), "fast_lane": c.get("fast_lane", "normal"),
                             "security_ref": c.get("security_ref")} for c in merged]

        if not merged:
            log("== no PRs merged (all merge attempts failed) ==")
            if args.json:
                emit_json(result)
            return 1

        log(f"\n-- syncing local main + reconciling {len(all_apps)} affected app(s) --")
        git_sync()
        reconcile(all_apps)
        log(f"-- waiting {RECONCILE_WAIT_S}s for rollout, then health gate --")
        time.sleep(RECONCILE_WAIT_S)
        st_to = settle_timeout_for(all_apps, policy)
        if st_to != SETTLE_TIMEOUT_S:
            log(f"-- settle window extended to {st_to}s (slow-start component in this batch) --")
        # Churn rule (plan 6.1): scoped to the apps the MERGED PRs touch.
        churn = churn_context(all_apps, baseline, started_at=baseline_at)
        ok, problems, info = post_apply_health({ns for ns, _ in all_apps}, baseline=baseline,
                                               timeout=st_to, churn=churn)
        result["health"] = {"ok": ok, "problems": problems,
                            "readings": info.get("readings"),
                            "preexisting": info.get("preexisting", [])}
        if info.get("churn") is not None:
            result["health"]["churn"] = info["churn"]
        churn_attributed = (not ok) and bool((info.get("churn") or {}).get("attributed"))
        if ok and ha_snapshot and any(c in merged for c in ha_prs):
            ok_h, detail_h = ha_gate_compare(ha_snapshot)
            result["ha_integration_gate"] = {"ok": ok_h, "detail": detail_h}
            if not ok_h:
                ok = False
                problems = list(problems) + ["HA integration gate FAILED after the bump: " + detail_h[-600:]]
                result["health"]["ok"], result["health"]["problems"] = False, problems
        voice_merged = [c for c in merged if voice_gate_applies(c.get("dep", ""))]
        if ok and voice_merged:
            rc_v, detail_v = ha_voice_gate(merge_started_at)
            result["ha_voice_link"] = {"rc": rc_v, "detail": detail_v}
            if rc_v == 1:      # a satellite has no link after 2 presses: roll back
                ok = False
                problems = list(problems) + ["HA voice-link gate FAILED after the bump: " + detail_v[-600:]]
                result["health"]["ok"], result["health"]["problems"] = False, problems
            elif rc_v != 0:    # UNKNOWN: the gate notified; never a blind revert
                log("  !! HA voice-link step could not verify (UNKNOWN) -- operator notified, "
                    "not reverting: " + (detail_v.splitlines()[-1] if detail_v else "no output"))
    except Exception as e:  # noqa: BLE001 -- FAIL CLOSED on any post-merge exception
        if not merged:
            raise
        ok = False
        churn_attributed = False
        problems = [f"auto-update raised after merging {len(merged)} PR(s): "
                    f"{type(e).__name__}: {e} -- health unverified, reverting (fail-closed)"]
        log(f"\n!! {problems[0]}")
        result["health"] = {"ok": False, "problems": problems, "exception": f"{type(e).__name__}: {e}"}

    if not ok:
        return _revert_and_alert(merged, all_apps, problems, result, args,
                                 churn_attributed=churn_attributed)

    log(f"\n== applied {len(merged)} update(s), post-apply health OK ==")
    result["autonomy_records"] = record_autonomy(merged, "green")
    w = _writer()
    if w:
        with w:
            w.emit("clean", f"Auto-update merged {len(merged)} safe update(s), cluster healthy",
                   subsection="auto-update",
                   metadata={"merged": [f"#{c['number']} {c['dep']}→{c['new']}" for c in merged]})
    if args.json:
        emit_json(result)
    return 0


def _revert_and_alert(merged, all_apps, problems, result, args, churn_attributed=False):
    """Gate failed (or the run raised after merging): revert the batch and
    alert. Every step is guarded -- this is the fail-closed path and must not
    itself abort. Returns 2 when the whole batch is reverted, 3 when any merge
    is LEFT on main (named, with the reason, in the log, finding and issue).

    churn_attributed: the gate's only remaining problems were restarts that
    met every churn evidence condition and exceeded the per-window cap. The
    batch is STILL reverted; only the autonomy outcome differs
    (`reverted-churn`, which does not reset earned autonomy)."""
    log("\n!! POST-APPLY HEALTH GATE FAILED — reverting the batch:")
    for p in problems:
        log(f"     - {p}")
    try:
        reverted, failed = revert_batch(merged)
    except Exception as e:  # noqa: BLE001 -- revert_batch never raises; belt and braces
        reverted, failed = [], [{"number": c.get("number"), "sha": c.get("merge_sha"),
                                 "reason": f"revert_batch raised {type(e).__name__}: {e}"} for c in merged]
    result["reverted"] = reverted
    result["left_merged"] = failed
    if failed:
        log("\n!! LEFT MERGED — these merges could NOT be reverted; the cluster is NOT "
            "restored and an operator must act:")
        for f in failed:
            log(f"     - #{f.get('number')} {str(f.get('sha') or '?')[:8]}: {f['reason']}")
    # B.4: a revert RESETS earned autonomy to zero. The batch is reverted as
    # a whole and the culprit is not isolated, so EVERY merged component gets
    # a `reverted` row — the conservative direction (an innocent component
    # re-earns; a guilty one never skates). EXCEPTION (plan 6.1, A8): a revert
    # the churn evidence attributes to background control-plane churn writes
    # `reverted-churn`, which neither resets nor counts as green.
    result["churn_attributed"] = bool(churn_attributed)
    outcome = "reverted-churn" if churn_attributed else "reverted"
    if churn_attributed:
        log("  churn-attributed revert: every remaining problem is a qualified churn restart "
            "over the per-window cap -- autonomy rows are `reverted-churn` (no reset)")
    try:
        result["autonomy_records"] = record_autonomy(merged, outcome)
    except Exception as e:  # noqa: BLE001
        log(f"  !! autonomy records failed: {e}")
    revert_started_at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    try:
        reconcile(all_apps)  # push cluster back to reverted state
    except Exception as e:  # noqa: BLE001
        log(f"  !! reconcile after revert failed: {e}")
    # VOICE-LINK STEP after the rollback (owner decision 2026-12-12): reverting an
    # HA bump restarts HA again and can hit the same ESPHome startup race, so the
    # check + repair runs once more and ALWAYS notifies. Never a second rollback.
    # (Also when the HA merge could NOT be reverted: its own start was never
    # checked if the health gate failed first; the gate then finds no new start,
    # notes it, and checks the current one.)
    if any(voice_gate_applies(c.get("dep", "")) for c in merged):
        try:
            rc_v, detail_v = ha_voice_gate(revert_started_at, after_rollback=True)
            result["ha_voice_link_after_rollback"] = {"rc": rc_v, "detail": detail_v}
            if rc_v != 0:
                problems = list(problems) + ["HA voice-link after the rollback: " + detail_v[-300:]]
        except Exception as e:  # noqa: BLE001 -- the fail-closed path must not abort
            log(f"  !! HA voice-link step after the rollback failed to run: {e}")
            result["ha_voice_link_after_rollback"] = {"rc": None, "detail": f"{type(e).__name__}: {e}"}
    if failed:
        title = (f"Auto-update gate FAILED and {len(failed)} merge(s) could NOT be reverted "
                 f"({len(reverted)} reverted)")
    elif churn_attributed:
        title = (f"Auto-update reverted {len(reverted)} merge(s) on background control-plane "
                 f"churn (churn-attributed, autonomy kept)")
    else:
        title = f"Auto-update reverted: {len(reverted)} merge(s) regressed the cluster"
    # Emit the sweep finding first so we can key the OpenClaw issue on its
    # finding_id. Stable across cycles, but fingerprint-DERIVED: it is
    # re-derived if the identity function changes, so a long-lived issue key
    # can go stale (see docs/sops/sweep-findings-lifecycle.md §4.1b).
    fid = None
    try:
        w = _writer()
        if w:
            with w:
                fid = w.emit("critical", title,
                             action=("Revert the LEFT-MERGED commits by hand, then investigate"
                                     if failed else
                                     "Investigate the reverted bumps; they are back on the deny path until fixed"),
                             subsection="auto-update",
                             metadata={"reverted": reverted, "left_merged": failed,
                                       "problems": problems[:20],
                                       "churn_attributed": bool(churn_attributed),
                                       "churn": ((result.get("health") or {}).get("churn")),
                                       "merged": [f"#{c['number']} {c['dep']}→{c['new']}" for c in merged]})
    except Exception as e:  # noqa: BLE001
        log(f"  !! finding emit failed: {e}")
    # Route to OpenClaw (owner of the open-issue + reminder lifecycle);
    # notify.py is only the fallback when the openclaw pod is unreachable.
    merged_line = ", ".join(f"{c['dep']}→{c['new']}" for c in merged)
    left_line = "; ".join(f"#{f.get('number')} {f['reason']}" for f in failed)
    try:
        sys.path.insert(0, str(SCRIPT_DIR / "lib"))
        from notify import ingest_or_notify  # type: ignore
        route = ingest_or_notify(
            {"key": fid or f"auto-update-revert-{merged[0]['number']}",
             "kind": "auto_update_revert", "source": "auto-update",
             "severity": "critical", "action": "ack",
             "title": title, "component": merged_line,
             "detail": ("reverted after post-apply health failure: " + "; ".join(problems[:6])
                        + (f" | LEFT MERGED: {left_line}" if failed else ""))},
            fallback_text=(("⛔ *Auto-update gate failed — batch NOT fully reverted*:\n" if failed
                            else "⛔ *Auto-update reverted* — a merged bump regressed the cluster:\n")
                           + merged_line + "\nProblems: " + "; ".join(problems[:4])
                           + (f"\nLEFT MERGED: {left_line}" if failed
                              else "\nBatch reverted; cluster restored. Needs a look.")),
            urgent=True)
        log(f"  operator issue routed via: {route}")
    except Exception as e:
        log(f"  (operator notify failed: {e})")
    if failed:
        log("\n== ALERT: gate failed; batch NOT fully reverted -- see LEFT MERGED above ==")
    else:
        log("\n== ALERT: batch auto-reverted; cluster restored to pre-merge state ==")
    if args.json:
        emit_json(result)
    return 3 if failed else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:
        log(f"!! auto-update hard error: {e}")
        sys.exit(1)
