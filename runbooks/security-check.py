#!/usr/bin/env python3
"""
Security audit script for Kubernetes homelab cluster.

Runs all 11 security checks from security-check.md and writes results to
runbooks/security-check-current.md. All sensitive values (domain, name,
email) are loaded at runtime from SOPS / git config and redacted in output.

Usage:
    python3 runbooks/security-check.py
    python3 runbooks/security-check.py --postgres-dsn "$WRITER_DSN"
    SWEEP_PG_DSN=... SWEEP_CYCLE_ID=... python3 runbooks/security-check.py

Output:
    runbooks/security-check-current.md
    (optional) findings emitted to sweep-history Postgres
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import signal
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request

# Self-activate mise toolchain so kubectl/talosctl/flux/sops + KUBECONFIG/etc are
# set regardless of how the script is invoked (cron, sub-agent, fresh shell).
def _activate_mise() -> None:
    if os.environ.get("_MISE_ACTIVATED"):
        return
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if not os.path.isfile(os.path.join(repo_root, ".mise.toml")):
        return
    mise = next((os.path.join(p, "mise") for p in os.environ.get("PATH", "").split(os.pathsep)
                 if os.path.isfile(os.path.join(p, "mise"))), None)
    if not mise:
        return
    os.environ["_MISE_ACTIVATED"] = "1"
    os.execvp(mise, [mise, "-C", repo_root, "exec", "--", sys.executable, *sys.argv])

_activate_mise()
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Acceptance lists used to live in runbooks/security_check_acceptances.py
# (78 cred patterns + 13 secret-file paths + 26 ingress hostnames). Since
# Plan Phase 1.5 they're stored in the `security_acceptances` table of
# sweep_history Postgres and loaded lazily via PEP-562 module __getattr__.
# Import path stays at the top of the file (no behavioural change for
# downstream sites that read these names).
sys.path.insert(0, str(Path(__file__).parent))
from lib.security_acceptances import (  # noqa: E402
    EXTERNAL_INGRESS_ACCEPTED,
    GIT_HISTORY_CRED_PATTERNS,
    GIT_HISTORY_SECRET_FILES,
)

# ---------------------------------------------------------------------------
# Colour helpers
# ---------------------------------------------------------------------------

class C:
    RESET  = '\033[0m'
    RED    = '\033[0;31m'
    GREEN  = '\033[0;32m'
    YELLOW = '\033[1;33m'
    BLUE   = '\033[0;34m'
    CYAN   = '\033[0;36m'
    BOLD   = '\033[1m'


def cprint(color: str, msg: str) -> None:
    print(f"{color}{msg}{C.RESET}")


# ---------------------------------------------------------------------------
# Severity constants
# ---------------------------------------------------------------------------

CRITICAL = "🔴"
WARNING  = "🟡"
OK       = "🟢"
ACCEPTED = "🛡️"

# ---------------------------------------------------------------------------
# Repo paths
# ---------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).parent.resolve()
REPO_ROOT  = SCRIPT_DIR.parent
# Snapshot path defaults to runbooks/X-current.md, overridable via env so
# the in-cluster collector (read-only rootfs) can redirect to /tmp.
OUTPUT     = Path(os.environ.get("SWEEP_SNAPSHOTS_DIR", str(SCRIPT_DIR))) / "security-check-current.md"
ACCEPTED_RISKS_DOC = REPO_ROOT / "docs" / "security-accepted-risks.md"

# Make `runbooks/lib/...` importable when invoked from any CWD.
sys.path.insert(0, str(SCRIPT_DIR))
from lib.findings_writer import (  # noqa: E402
    FindingsWriter, DegradationLog, cycle_id_from_env, trigger_from_env,
    git_head, SEVERITY_MAP, component_key, finding_matches_component,
)
from lib import risk_model as rm  # noqa: E402  — contextual tier scorer (Phase 2)
from lib import notify as _notify  # noqa: E402  — tier-based routing (Phase 2)
from lib.ar_expiry import (  # noqa: E402  — operator deadline on an acceptance
    EXPIRY_SELECT, is_expired,
)


# ---------------------------------------------------------------------------
# Accepted risks loader
# ---------------------------------------------------------------------------

def load_accepted_risks() -> dict[str, str]:
    """Return {AR-ID: description} for all enabled accepted_risks.

    Source of truth (since Plan Phase 1.4): the `accepted_risks` table in
    sweep_history Postgres. The DSN comes from `SWEEP_PG_DSN` env (set by
    `runbooks/sweep-run.py`, the daily-operation orchestrator, or
    individual operator invocations).

    Legacy YAML/Markdown fallback: if `SWEEP_PG_DSN` is unset AND
    `docs/security-accepted-risks.md` still exists on disk, parse it
    using the original regex. This bridges the Phase 1↔2 gap; the file
    (and this fallback) are removed in Phase 2.

    Failure is NOT the same as "no accepted risks". If the policy store is
    the source of truth (SWEEP_PG_DSN set) but unreachable, this sets
    _POLICY_LOAD_FAILED so the caller can abort: continuing would silently
    unsuppress EVERY accepted risk and report the lot as fresh criticals.
    See docs/sops/audit-script-correctness.md — absence of a signal must not
    be scored as a result.
    """
    dsn = os.environ.get("SWEEP_PG_DSN")
    if dsn:
        return _load_accepted_risks_from_db(dsn)
    return _load_accepted_risks_from_markdown()


def _load_accepted_risks_from_db(dsn: str) -> dict[str, str]:
    global _POLICY_LOAD_FAILED
    try:
        import psycopg  # lazy: degrade if psycopg isn't available
    except ImportError:
        _POLICY_LOAD_FAILED = "psycopg not installed"
        cprint(C.YELLOW, "  ⚠ psycopg not installed — cannot load accepted risks")
        return {}
    try:
        with psycopg.connect(dsn) as conn, conn.cursor() as cur:
            # Same deadline gate the sweep's suppressor applies. This is the
            # SECOND suppression layer (it re-tags at emit time), so leaving it
            # ungated would keep an expired AR masking security findings after
            # the sweep had already let it go. Filtered in Python, not SQL: a
            # `::date` cast on a malformed value raises, and the `except` below
            # would then set _POLICY_LOAD_FAILED and ABORT the entire audit.
            cur.execute(
                "SELECT ar_id, description, " + EXPIRY_SELECT +
                " FROM accepted_risks "
                "WHERE enabled = true AND status = 'accepted' "
                "ORDER BY ar_id"
            )
            return {row[0]: row[1] for row in cur.fetchall()
                    if not is_expired(row[2])}
    except Exception as e:
        _POLICY_LOAD_FAILED = str(e)
        cprint(C.YELLOW, f"  ⚠ could not load accepted_risks from DB: {e}")
        return {}


def _load_accepted_risks_from_markdown() -> dict[str, str]:
    global _POLICY_LOAD_FAILED
    if not ACCEPTED_RISKS_DOC.exists():
        # Phase 2 removed this file; accepted risks are DB-only now. So "no DSN"
        # is not a valid way to run the audit — it yields zero suppression, which
        # is indistinguishable from "nothing is accepted" and floods the report
        # with false criticals. Same failure as an unreachable DB, different door.
        _POLICY_LOAD_FAILED = ("SWEEP_PG_DSN unset and legacy "
                               f"{ACCEPTED_RISKS_DOC.name} is gone (removed in Phase 2)")
        cprint(C.YELLOW, f"  ⚠ accepted-risks doc not found: {ACCEPTED_RISKS_DOC}")
        return {}
    try:
        text = ACCEPTED_RISKS_DOC.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        # Must set the flag: returning {} unflagged un-suppresses EVERY accepted
        # risk while main()'s fail-closed abort stays silent, so the audit
        # silently widens what it reports without anyone being told the policy
        # store was never read.
        _POLICY_LOAD_FAILED = f"could not read {ACCEPTED_RISKS_DOC.name}: {e}"
        cprint(C.YELLOW, f"  ⚠ could not read accepted-risks doc: {e}")
        return {}
    if not text.strip():
        _POLICY_LOAD_FAILED = f"{ACCEPTED_RISKS_DOC.name} is empty"
        cprint(C.YELLOW, f"  ⚠ accepted-risks doc is empty: {ACCEPTED_RISKS_DOC}")
        return {}
    pattern = re.compile(r"\b(AR-\d{3})\s*[:—\-]\s+(.+?)\s*$")
    risks: dict[str, str] = {}
    for line in text.splitlines():
        line = line.lstrip("# ").rstrip()
        m = pattern.match(line)
        if m:
            ar_id, desc = m.group(1), m.group(2).strip()
            risks.setdefault(ar_id, desc)
    return risks


_ACCEPTED_RISKS: dict[str, str] = {}
# Set by the loader when the policy store was expected but unreachable.
# Distinguishes "zero accepted risks" from "could not read them".
_POLICY_LOAD_FAILED: str | None = None

# ---------------------------------------------------------------------------
# Degraded-coverage recorder
# ---------------------------------------------------------------------------
# This audit degrades gracefully in dozens of places: an unreachable
# Elasticsearch, a throttled NVD, a 401 from the UniFi controller, a missing
# trivy binary — each one lets the run continue and still produce a verdict.
# That is right for REPORTING and lethal for AUTO-CLOSE, which resolves any
# open finding this section did not re-emit. A degraded check emits nothing,
# and without a veto that silence reads as "all those findings got fixed" —
# a monitoring outage would quietly clear the security backlog.
#
# Every degrade path records here; main() hands the accumulated reasons to
# writer.mark_incomplete() before close(), which vetoes auto-close for the
# whole `security` section while still reporting everything we COULD measure.
# Contract: docs/sops/sweep-findings-lifecycle.md.
DEGRADED = DegradationLog("security", printer=lambda m: cprint(C.YELLOW, m))

# Which section is executing, so the shared primitives below can attribute a
# failure without every call site passing a scope. Set by section_header().
_CURRENT_SECTION: str = "startup"


def _scope() -> str:
    return _CURRENT_SECTION


# Transient vs steady-state. A veto is only meaningful for a condition that
# CHANGES between runs: that is the case where findings existed yesterday, the
# dependency broke today, and absence would be misread as "fixed". A permanent
# condition (an API we have always called wrongly, an endpoint this firmware
# has never supported) never produced findings in the first place, so there is
# nothing for auto-close to wrongly resolve — and vetoing on it would keep
# auto-close switched off forever, protecting nothing. Steady-state breakage is
# reported as a FINDING instead, which is how it gets fixed.
# 403 is included because rate limiters (GitHub, some registries) signal
# throttling with it. 5xx is a RANGE, not an enumeration: the Cloudflare family
# (520-527, esp. 521 origin-down / 522 / 524 timeout) and 507/508/509 are
# textbook transient, and misfiling them as permanent is the direction that
# LOSES data — no veto, real findings auto-close during an edge outage. Matches
# check-all-versions.py's classifier; the two must not drift.
_TRANSIENT_HTTP = {408, 425, 429, 403}

# Section 6 attack-pattern query budget (F-510bd6d5). The query ORs nine
# leading-wildcard clauses over `body.text` (a keyword field), which cannot use
# the index: replayed by hand through the same inside-pod curl path it returned
# HTTP 200 after 51.3s. ElasticPortForward.query() defaulted to timeout=15 and
# _exec_search() caps the subprocess at timeout + _EXEC_SEARCH_GRACE_S = 40s,
# so all three attempts were killed and a HEALTHY indexer (section 7 succeeded
# against the same index in the same run) was recorded as "Elasticsearch
# unavailable" — which set the whole security section INCOMPLETE and vetoed
# auto-close for findings this run had proven fixed. The budget must clear the
# measured latency with headroom; a timeout is reported as NOT MEASURED, never
# as "no attacks". Pinned by runbooks/tests/test-s6-attack-query-timeout.py.
S6_ATTACK_QUERY_TIMEOUT_S = 60
S6_ATTACK_QUERY_MEASURED_S = 51.3   # the replayed latency the budget must beat

# Section 5 Authentik failed-login query budget — same defect class as s6.
# Five leading-wildcard clauses over 7d of kube-system `body.text` (keyword).
# Replayed 2026-12-09 through the module's own ElasticPortForward: 36.3s with
# size=0 and no aggs, i.e. the production shape (size=50 + terms agg) sits at
# or above the 40s default cap. Sweep cycle ed638981 lost all 3 attempts to
# the cap while section 7 succeeded against the same index in the same run,
# so a healthy-but-slow indexer set the whole security section INCOMPLETE and
# vetoed auto-close of findings the run had proven fixed. Same budget as s6.
S5_LOGIN_QUERY_TIMEOUT_S = 60
S5_LOGIN_QUERY_MEASURED_S = 36.3   # replayed latency (lower bound: size=0, no aggs)

# Operator decision 2026-08-28: UniFi threat management (IDS/IPS) is DISABLED
# on the controller — it cost too much gateway performance. With the feature
# off, the alarm feed has nothing to serve (`stat alarm` 404s), and probing it
# every sweep used to record a DEGRADED coverage gap that kept the whole
# security section INCOMPLETE — for a signal that is deliberately absent.
#
# This constant is the DECLARED state, and it gates NOTHING (F-64d54ab1). The
# section probes the alarm feed LIVE every run and classifies the answer
# (_classify_unifi_alarm_probe): a 404 is N/A — the disabled feature, not a
# moved endpoint (F-e545073a) — and every other failure is NOT MEASURED. The
# declaration is only compared against the live answer, so re-enabling IDS/IPS
# on the controller surfaces as "feed live but declared disabled" (and the
# alarms are read) instead of a green line printed from a stale constant;
# disabling it while this says True surfaces as the reverse drift. Update it
# when the operator decision changes. Compensating signals that run either
# way: evil-twin rogue-AP scan, admin-access audit, Wazuh SIEM slices,
# firewall posture. Pinned by runbooks/tests/test-unifi-ips-live-probe.py.
UNIFI_IPS_ENABLED = False

_UNIFI_404_RE = re.compile(r"\b404\b|resource not found", re.I)
_UNIFI_ALARM_CMD = "unifictl local stat alarm -o json"


def _classify_unifi_alarm_probe(rc: int, out: str, err: str) -> tuple[str, list | None, str]:
    """Classify one `unifictl local stat alarm -o json` attempt.

    Returns (state, alarms, detail), state one of:
      "measured"   — the feed answered; `alarms` is the (possibly empty) list
      "n/a"        — HTTP 404: the controller serves no alarm feed, which is
                     what threat management being DISABLED looks like — a
                     deliberate absence, not a coverage gap
      "unmeasured" — anything else: timeout, auth blip, empty or unparsable
                     output, a non-404 error. The caller records DEGRADED.

    The 404 test is on the ERROR TEXT, deliberately: unifictl exits 1 for a
    404 and for a timeout alike, and only the former is N/A. `2>/dev/null`
    (what the generic _unifi_json helper does) throws exactly that
    distinction away, which is why this probe does not use it. rc alone can
    never classify as "n/a", so a probe that fails for any other reason can
    never read as "IPS is on and clean".
    """
    if rc == 0:
        if not (out or "").strip():
            return "unmeasured", None, "exit 0 with empty output"
        try:
            doc = json.loads(out)
        except Exception as e:  # noqa: BLE001
            return "unmeasured", None, f"unparsable JSON: {type(e).__name__}"
        alarms = doc.get("data", doc) if isinstance(doc, dict) else doc
        if not isinstance(alarms, list):
            return "unmeasured", None, f"unexpected JSON shape: {type(alarms).__name__}"
        return "measured", alarms, ""
    if _UNIFI_404_RE.search(err or ""):
        return "n/a", None, "HTTP 404 — the controller serves no alarm feed (threat management disabled)"
    tail = [l for l in (err or "").strip().splitlines() if l.strip()]
    return "unmeasured", None, (tail[0] if tail else f"exit {rc} with no error text")[:160]


def _probe_unifi_ips_alarms(retries: int = 2, backoff: float = 2.0) -> tuple[str, list | None, str]:
    """Live probe of the controller's IPS/IDS alarm feed (F-64d54ab1).

    Retries only the transient class (auth blip / empty / timeout); a 404 is
    an answer and is never retried. Returns what _classify_unifi_alarm_probe
    returns, with the detail redacted for the report.
    """
    state, alarms, detail = _classify_unifi_alarm_probe(*run_cmd(_UNIFI_ALARM_CMD, timeout=15))
    for _ in range(retries):
        if state != "unmeasured":
            break
        time.sleep(backoff)
        state, alarms, detail = _classify_unifi_alarm_probe(*run_cmd(_UNIFI_ALARM_CMD, timeout=15))
    return state, alarms, redact(detail)


def _s11_ips_alarms(f: "Findings", lines: list[str], probe=None) -> None:
    """IPS/IDS alarm sub-check of the UniFi section, driven by the LIVE probe.

    `probe` is injectable for tests; production passes nothing.
    """
    state, alarms, detail = (probe or _probe_unifi_ips_alarms)()
    if state == "unmeasured":
        DEGRADED.record(_scope(), "UniFi IPS/IDS alarm feed (`stat alarm`)", detail)
        cprint(C.YELLOW, f"  🟡 IPS/IDS alarm feed NOT MEASURED — probe failed for a "
                         f"reason other than 404 ({detail})")
        lines.append(f"IPS/IDS alarms: NOT MEASURED — probe failed ({detail}); not a "
                     f"404, so this is a coverage gap, not a disabled feature\n")
        return
    if state == "n/a":
        if UNIFI_IPS_ENABLED:
            f.add(WARNING, "UniFi IPS/IDS is declared ENABLED in security-check.py "
                           "(UNIFI_IPS_ENABLED) but the controller serves no alarm feed "
                           "(404) — declaration drift: update it or re-enable threat management")
            cprint(C.YELLOW, "  🟡 IPS/IDS feed absent (404) but declared enabled — declaration drift")
        # F-68a24565: a disabled feed is an accepted MONITORING BLIND SPOT, not a clean
        # result. Emit a stable title so the register (AR-125) can accept it explicitly
        # and the board shows 'accepted' rather than nothing; if threat management is
        # re-enabled the title stops being emitted and the AR goes inert on its own.
        f.add(WARNING, "UniFi IPS/IDS threat management is disabled on the controller — "
                       "alarm feed 404, no IDS/IPS signal (operator decision 2026-08-28)")
        cprint(C.GREEN, "  🟢 IPS/IDS alarm feed absent (404) — threat management disabled "
                        "on the controller (operator decision 2026-08-28, performance); "
                        "N/A, not a gap — probed live, not assumed")
        lines.append("IPS/IDS alarms: N/A — controller serves no alarm feed (404): "
                     "threat management disabled by operator decision (2026-08-28, "
                     "performance). Probed live this run, not assumed from a constant.\n")
        return
    # measured: the feed is live
    if not UNIFI_IPS_ENABLED:
        f.add(WARNING, "UniFi IPS/IDS alarm feed is LIVE but security-check.py declares "
                       "it disabled (UNIFI_IPS_ENABLED=False, operator decision "
                       "2026-08-28) — threat management was re-enabled on the controller; "
                       "confirm the performance trade-off and update the declaration")
        cprint(C.YELLOW, "  🟡 IPS/IDS feed live but declared disabled — declaration drift")
    if alarms:
        for a in alarms[:5]:
            msg = (str(a.get("msg") or a.get("key") or a) if isinstance(a, dict) else str(a))[:120]
            f.add(CRITICAL, f"UniFi IPS/IDS alarm: `{msg}`")
            cprint(C.RED, f"  🔴 IPS/IDS alarm: {msg[:80]}")
        lines.append(f"IPS/IDS alarms (active): **{len(alarms)}** (feed live)\n")
    else:
        cprint(C.GREEN, "  🟢 No active IPS/IDS alarms (feed live, 0 entries)")
        lines.append("IPS/IDS alarms (active): **0** (feed live)\n")


def _is_transient(exc: Exception) -> bool:
    """True when `exc` is a retry-worthy blip rather than a permanent defect."""
    code = getattr(exc, "code", None)
    if code is not None:
        try:
            code = int(code)
        except (TypeError, ValueError):
            # A non-numeric .code must not raise out of an except: block and
            # abort the section. Unknown shape -> treat as transient (the
            # fail-safe direction: veto rather than auto-close on doubt).
            return True
        return code in _TRANSIENT_HTTP or code >= 500
    # Timeouts / DNS / connection resets have no status code.
    return isinstance(exc, (TimeoutError, OSError))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def run(cmd: str, timeout: int = 30) -> str:
    """Run a shell command, return stdout (empty string on error).

    The EXCEPTION path (timeout, missing binary, OSError) is an unambiguous
    coverage gap and is recorded. A non-zero returncode is NOT recorded here:
    most callers are greps, where "no match" is rc=1 with empty stdout and a
    perfectly legitimate clean result. Sites where rc matters record their own
    reason explicitly.
    """
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip()
    except Exception as e:
        # redact(): the s3 history pickaxe carries the secret DOMAIN inside
        # the command string, well within cmd[:90], and this reason is printed
        # to stdout and repeated in close()'s auto-close SKIPPED line.
        DEGRADED.record(_scope(), f"command failed ({cmd.split()[0]})",
                        redact(f"{type(e).__name__} after {timeout}s: {cmd[:90]}"))
        return ""


def run_cmd(cmd: str, timeout: int = 30) -> tuple[int, str, str]:
    """Run command and return (returncode, stdout, stderr)."""
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.returncode, r.stdout.strip(), r.stderr.strip()
    except Exception as e:
        # redact(): the s3 history pickaxe carries the secret DOMAIN inside
        # the command string, well within cmd[:90], and this reason is printed
        # to stdout and repeated in close()'s auto-close SKIPPED line.
        DEGRADED.record(_scope(), f"command failed ({cmd.split()[0]})",
                        redact(f"{type(e).__name__} after {timeout}s: {cmd[:90]}"))
        return 1, "", str(e)


def run_unifictl(cmd: str, timeout: int = 15, retries: int = 2, backoff: float = 2.0) -> str:
    """run() for unifictl probes, retrying transient auth/empty blips.

    The local UniFi controller occasionally 401s or times out when the
    gateway is momentarily busy (high CPU/mem); a single such blip otherwise
    manufactures a false "session expired" finding even though the session
    is valid. Retry on empty output or a login-failed signature before
    treating it as a real failure."""
    out = run(cmd, timeout=timeout)
    for _ in range(retries):
        if out and "login failed" not in out.lower():
            break
        time.sleep(backoff)
        out = run(cmd, timeout=timeout)
    if not out or "login failed" in out.lower():
        # Every retry blipped the same way — this is no longer transient.
        DEGRADED.record(_scope(), "UniFi controller (unifictl)",
                        f"empty/login-failed after {retries + 1} attempts: {cmd[:80]}")
    return out


def run_lines(cmd: str, timeout: int = 30) -> list[str]:
    out = run(cmd, timeout=timeout)
    return [l for l in out.splitlines() if l.strip()]


def kubectl(args: str, timeout: int = 30) -> str:
    return run(f"kubectl {args}", timeout=timeout)


def kubectl_json(args: str, timeout: int = 30) -> dict | list | None:
    """Parsed `kubectl ... -o json`, or None.

    None is ALWAYS a coverage gap: a working apiserver returns a valid List
    with an empty `items` for "no such resources". So None means the API was
    unreachable or the output was unparsable — and every caller guards with
    `if data:`, silently skipping its whole check. Record it.
    """
    out = kubectl(args + " -o json", timeout=timeout)
    try:
        return json.loads(out)
    except Exception as e:
        DEGRADED.record(_scope(), "kubernetes API (kubectl)",
                        f"no parsable JSON from `{args[:70]}`: {type(e).__name__}")
        return None


# ---------------------------------------------------------------------------
# external-dns target annotation
# ---------------------------------------------------------------------------

# external-dns promoted its annotations from the `alpha` prefix to a GA one.
# v0.22.0 (#6424) reads `external-dns.kubernetes.io/*` ONLY — there is NO
# fallback to the alpha spelling — while v0.21 reads only the alpha key.
# `kubernetes/apps/network/envoy-gateway/app/gateways.yaml` therefore carries
# BOTH keys with the same value so either version agrees on the target at every
# instant, and the alpha key is the rollback path.
EXTDNS_TARGET_GA = "external-dns.kubernetes.io/target"
EXTDNS_TARGET_ALPHA = "external-dns.alpha.kubernetes.io/target"


def extdns_target(annotations: dict | None) -> str | None:
    """The external-dns target this object declares, GA key first.

    Reading the alpha key ALONE (as this check did until 2026-09-22, F-c43f447f)
    made the whole DNS-traceability assertion an accident of the transition
    window: it passed only because the live Gateway happens to carry both keys.
    Either end of the migration broke it, in opposite and both-bad directions —
    drop the alpha key once v0.22 is in and a correctly-annotated Gateway is
    reported as MISSING its target (a false warning that trains the operator to
    ignore this line); drop the GA key and the check stays GREEN while the
    running external-dns reads nothing, publishes nothing, and every external
    hostname goes dark exactly as it did on 2026-09-07.

    GA is primary because it is where external-dns is going and what the newer
    version reads; alpha is the fallback that keeps the check honest until the
    rollback path is retired.
    """
    ann = annotations or {}
    return ann.get(EXTDNS_TARGET_GA) or ann.get(EXTDNS_TARGET_ALPHA) or None


# ---------------------------------------------------------------------------
# Sensitive-value loading and redaction
# ---------------------------------------------------------------------------

_sensitive: dict[str, str] = {}


def load_sensitive() -> bool:
    """Populate _sensitive from SOPS and git config. Returns True on success."""
    domain_raw = run(
        "sops -d kubernetes/flux/components/common/cluster-secrets.sops.yaml "
        "| grep 'SECRET_DOMAIN:' | awk '{print $2}' | tr -d '\"'",
        timeout=15,
    )
    # NAME: prefer `git config user.name`, fall back to the most recent
    # commit author. Local `git config user.name` is sometimes empty (e.g.,
    # when only user.email is set), which used to produce NAME=0c and skip
    # redaction entirely. The `git log -1 --format=%aN` fallback gives us
    # the name that actually appears in committed artifacts — the right
    # value to redact from any audit output that might be pasted into a
    # public artifact.
    git_name = run("git config user.name") or run("git log -1 --format=%aN")
    git_email = run("git config user.email") or run("git log -1 --format=%aE")

    if not domain_raw:
        cprint(C.RED, "  ERROR: could not decrypt cluster-secrets.sops.yaml — is sops/age key available?")
        return False

    _sensitive["DOMAIN"] = domain_raw
    # A needle shorter than _MIN_NEEDLE_LEN is not an identity, it is a
    # letter. This checkout's local `git config user.name` became a single
    # character, and `grep -Fl` on one letter matched EVERY tracked file --
    # one CRITICAL "[NAME] literal" per file, ~1.4k per run -- while redact()
    # rewrote every occurrence of that letter in the report. Fall back to the
    # dominant human author name from history (same reasoning as the EMAIL
    # fallback below: already public, never written to a tracked file). If that
    # is also unusable the needle stays "" and s2 reports UNMEASURED.
    if len(git_name.strip()) < _MIN_NEEDLE_LEN:
        git_name = _dominant_author_name()
    _sensitive["NAME"]   = git_name
    # Only treat a value as a scannable EMAIL literal if it is actually
    # email-shaped. `git config user.email` here is a bare username (no "@"),
    # and fixed-string scanning THAT across the repo matched legitimate
    # reverse-DNS launchd labels (com.<handle>.*) as an "[EMAIL] literal" — a
    # false positive. A bare handle is not a meaningful email-leak signal.
    #
    # BUT the shape guard alone left the email scan INERT (F-13354b57): with a
    # bare handle in git config, EMAIL became "" and section 2A silently
    # skipped email entirely, printing nothing at all rather than a green line.
    # Operator PII then reached public history with no check watching. Fixing a
    # false positive had created a false negative — the same trade this repo
    # has now made three times.
    #
    # FALLBACK: the dominant AUTHOR email from this repo's own git log. It is
    # email-shaped by construction, it is the identity actually at risk of
    # being pasted into a file, and — critically — it is ALREADY in the public
    # history it is derived from, so nothing new is committed by using it. The
    # needle is computed at runtime and never written to a tracked file.
    # A reserved (RFC 2606/6761) domain is a test identity, not operator PII --
    # a test fixture once leaked its `@example.invalid` identity into this
    # checkout's .git/config and the scan then flagged the fixture itself.
    _reserved = git_email.lower().endswith((".invalid", ".test", ".example", "@example.com",
                                           "@example.org", "@example.net", ".localhost"))
    if "@" in git_email and "." in git_email.rsplit("@", 1)[-1] and not _reserved:
        _sensitive["EMAIL"] = git_email
    else:
        _sensitive["EMAIL"] = _dominant_author_email()
    return True


_MIN_NEEDLE_LEN = 4


def _dominant_author_name() -> str:
    """Most frequent human author name in history with len >= _MIN_NEEDLE_LEN.

    Bot authors (`[bot]` suffix) are excluded. Returns "" if none qualifies;
    s2 then reports the name scan as UNMEASURED rather than clean.
    """
    import collections
    try:
        out = subprocess.run(["git", "log", "--format=%aN"],
                             capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            return ""
        names = [n.strip() for n in out.stdout.splitlines()]
        usable = [n for n in names
                  if len(n) >= _MIN_NEEDLE_LEN and not n.lower().endswith("[bot]")]
        if not usable:
            return ""
        return collections.Counter(usable).most_common(1)[0][0]
    except Exception:  # noqa: BLE001
        return ""


def _dominant_author_email() -> str:
    """Most frequent email-shaped author address in this repo's history.

    Returns "" if none is email-shaped, and the caller must then treat the
    email scan as UNMEASURED rather than clean — see s2_sensitive_exposure.
    """
    import collections
    try:
        out = subprocess.run(["git", "log", "--format=%ae"],
                             capture_output=True, text=True, timeout=30)
        if out.returncode != 0:
            return ""
        addrs = [a.strip() for a in out.stdout.splitlines() if a.strip()]
        shaped = [a for a in addrs
                  if "@" in a and "." in a.rsplit("@", 1)[-1]
                  and not a.endswith(("noreply.github.com", "users.noreply.github.com"))]
        if not shaped:
            return ""
        return collections.Counter(shaped).most_common(1)[0][0]
    except Exception:  # noqa: BLE001
        return ""


def off_domain_routes(ext_hosts, domain: str, accepted) -> list[tuple[str, str, str]]:
    """Pure: external (ns, name, host) rows whose host is outside `domain`.

    A foreign host is accepted only as the exact pair `<route>=<host>` in
    security_acceptances. The bare route name (which accepts the exposure) is
    deliberately not enough: an accepted route that gains another foreign
    host must still raise.
    """
    return [(ns, name, host) for ns, name, host in ext_hosts
            if domain and host and not host.endswith(domain)
            and f"{name}={host}" not in accepted]


def redact(text: str) -> str:
    """Replace all sensitive literals with bracketed placeholders."""
    for key, val in _sensitive.items():
        # A sub-minimum value would rewrite every occurrence of a letter.
        if val and len(val) >= _MIN_NEEDLE_LEN:
            text = text.replace(val, f"[{key}]")
    return text


# ---------------------------------------------------------------------------
# Finding tracker
# ---------------------------------------------------------------------------

class Findings:
    def __init__(self):
        # (severity, message, meta). `meta` is per-finding structured data that
        # is persisted to sweep_findings.metadata (DB-only) — e.g. the
        # machine-readable `cve_ids` list attached by s4_cve_check. It NEVER
        # reaches the committed markdown report (that renders severity+message
        # only), which is what keeps CVE IDs out of committed files while still
        # letting KEV assess them off the DB record.
        self._items: list[tuple[str, str, dict]] = []

    def add(self, severity: str, msg: str, *, meta: dict | None = None) -> None:
        self._items.append((severity, redact(msg), dict(meta or {})))

    def worst(self) -> str:
        for sev in (CRITICAL, WARNING):
            if any(s == sev for s, _, _ in self._items):
                return sev
        return OK

    def markdown(self) -> str:
        if not self._items:
            return f"{OK} No findings\n"
        return "\n".join(f"- {s} {m}" for s, m, _ in self._items) + "\n"

    def count(self, severity: str) -> int:
        return sum(1 for s, _, _ in self._items if s == severity)

    def summary_cell(self) -> str:
        c = self.count(CRITICAL)
        w = self.count(WARNING)
        parts = []
        if c: parts.append(f"{c} critical")
        if w: parts.append(f"{w} warning")
        return ", ".join(parts) if parts else "clean"

    def suppress_accepted(self, accepted_risks: dict[str, str]) -> None:
        """Re-tag findings whose message contains an accepted-risk description
        substring. Sets severity to ACCEPTED and prepends the AR-ID to the
        message. Lenient: case-insensitive substring match on the description.
        """
        if not accepted_risks:
            return
        new_items: list[tuple[str, str, dict]] = []
        for sev, msg, meta in self._items:
            matched_id: str | None = None
            # Some findings must never be absorbed by a description-substring
            # match. ~15 live ARs are bare image-name prefixes ("longhornio/",
            # "registry.k8s.io/kube-"), so ANY message naming such an image
            # matches them — including one that says we could not determine
            # whether the image is vulnerable. An AR accepting "fixable CVEs we
            # cannot bump" carries no operator decision about an UNKNOWN, and
            # laundering the unknown into `accepted` is exactly the failure the
            # undetermined bucket exists to prevent. Opt out at the call site.
            if meta.get("no_ar_suppress"):
                new_items.append((sev, msg, meta))
                continue
            haystack = msg.lower()
            for ar_id, desc in accepted_risks.items():
                needle = desc.lower().strip()
                if needle and needle in haystack:
                    matched_id = ar_id
                    break
            if matched_id:
                new_items.append((ACCEPTED, f"[{matched_id}] {msg}", meta))
            else:
                new_items.append((sev, msg, meta))
        self._items = new_items


# ---------------------------------------------------------------------------
# Elasticsearch / Wazuh-indexer access — inside-pod exec, NOT port-forward
#
# We query both indexers by `kubectl exec`-ing into their pod and curling
# localhost:9200 directly, instead of port-forwarding to the operator's Mac.
# The port-forward approach intermittently dropped mid-sweep (concurrent
# forwards + macOS networking) and reported the backend "unavailable" when it
# was actually healthy (finding F-28d48cd7). Inside-pod exec has no local
# socket to flake. The class names + query() signatures are unchanged so
# callers don't care.
# ---------------------------------------------------------------------------

def _indexer_name(index: str) -> str:
    """Human name for the backing store, for degradation reasons."""
    return "Wazuh indexer" if index.startswith("wazuh") else "Elasticsearch"


# Grace added on top of the query `timeout` before the curl subprocess is
# killed. The effective wall-clock cap is therefore `_search_cap_seconds()`,
# and a query slower than THAT is killed on every attempt — reported below as
# a latency failure, distinct from an unreachable indexer (F-510bd6d5).
_EXEC_SEARCH_GRACE_S = 25


def _search_cap_seconds(timeout: int) -> int:
    """Wall-clock cap _exec_search enforces for a query with `timeout`."""
    return timeout + _EXEC_SEARCH_GRACE_S


def _curl_config_quote(value: str) -> str:
    """Quote `value` for a curl config file (`-K`): inside double quotes curl
    unescapes \\ and \" (plus \n/\r/\t/\v), so escape backslash first."""
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _curl_stdin_config(userpass: str, body: str) -> str:
    """curl config carrying credential, header and JSON body -- fed on stdin
    so none of it lands on any process argv."""
    return (f"user = {_curl_config_quote(userpass)}\n"
            f"header = {_curl_config_quote('Content-Type: application/json')}\n"
            f"data = {_curl_config_quote(body)}\n")


def _exec_search(ns: str, pod: str, container: str, userpass: str | None,
                 index: str, body: dict, timeout: int) -> dict | None:
    """Run an _search against the indexer from inside its own pod.

    Credential and JSON body are piped to curl as a config on stdin
    (`-K -`): no shell quoting of the query, no password on argv.
    Returns parsed JSON, or None on any failure.

    A failure is recorded as DEGRADED in one of two shapes, because they call
    for opposite responses: three timeouts mean the QUERY is slower than the
    client cap (raise the budget or cheapen the query — the indexer may be
    perfectly healthy); anything else means the indexer did not answer.
    Conflating them labelled a slow-but-healthy Elasticsearch "unavailable".
    """
    if not userpass or not pod:
        DEGRADED.record(_scope(), _indexer_name(index),
                        "no pod name or no credentials — query not attempted")
        return None
    # The credential AND the body travel on stdin as a curl config (`-K -`),
    # never on argv: `curl -u user:pw` put the password in `ps` on the Mac
    # (kubectl's argv) and inside the pod for the whole sweep (F-4e822c2f).
    data = _curl_stdin_config(userpass, json.dumps(body))
    cmd = [
        "kubectl", "exec", "-i", "-n", ns, pod, "-c", container, "--",
        "curl", "-sk", "-K", "-", f"https://localhost:9200/{index}/_search",
    ]
    cap = _search_cap_seconds(timeout)
    last = "no response"
    timed_out = 0
    for attempt in range(3):
        try:
            p = subprocess.run(cmd, input=data, capture_output=True,
                               text=True, timeout=cap)
            if p.returncode == 0 and p.stdout.strip():
                return json.loads(p.stdout)
            last = (f"rc={p.returncode}, "
                    f"{'empty' if not p.stdout.strip() else 'unparsable'} stdout")
        except subprocess.TimeoutExpired:
            timed_out += 1
            last = f"killed at the {cap}s client cap"
        except Exception as e:  # noqa: BLE001
            last = type(e).__name__
        if attempt < 2:
            time.sleep(2)
    if timed_out == 3:
        DEGRADED.record(_scope(), f"{_indexer_name(index)} _search completion",
                        f"query against {index} exceeded the {cap}s client cap on "
                        f"all 3 attempts — latency, not availability: the indexer "
                        f"may be healthy and the query slower than its budget")
    else:
        DEGRADED.record(_scope(), _indexer_name(index),
                        f"_search against {index} failed on all 3 attempts "
                        f"(last: {last})")
    return None


class ElasticPortForward:
    """Despite the legacy name, queries Elasticsearch via inside-pod exec
    (see module note above). Used as a context manager so callers are
    unchanged from the old port-forward implementation."""

    def __init__(self):
        self._password = None
        self._pod = None
        self._ns = "monitoring"
        self._container = "elasticsearch"

    def __enter__(self):
        self._pod = run(
            "kubectl get pod -n monitoring "
            "-l elasticsearch.k8s.elastic.co/cluster-name=elasticsearch "
            "-o jsonpath='{.items[0].metadata.name}'"
        ).strip().strip("'")
        raw = run(
            "kubectl get secret elasticsearch-es-elastic-user -n monitoring "
            "-o jsonpath='{.data.elastic}'"
        )
        try:
            import base64
            self._password = base64.b64decode(raw.strip("'")).decode()
        except Exception as e:
            DEGRADED.record("elasticsearch_setup", "Elasticsearch credentials",
                            f"could not decode elasticsearch-es-elastic-user: "
                            f"{type(e).__name__}")
            self._password = None
        if not self._pod:
            DEGRADED.record("elasticsearch_setup", "Elasticsearch pod",
                            "no elasticsearch pod found in namespace monitoring")
        return self

    def __exit__(self, *_):
        pass

    def query(self, body: dict, timeout: int = 15) -> dict | None:
        return _exec_search(
            self._ns, self._pod, self._container,
            f"elastic:{self._password}" if self._password else None,
            "logs-generic-default", body, timeout,
        )


# ---------------------------------------------------------------------------
# Wazuh indexer (separate from ECK Elasticsearch — different cluster, creds,
# index pattern). Used by section 13 to pull SIEM findings. Also inside-pod
# exec, same rationale as Elasticsearch above.
# ---------------------------------------------------------------------------

class WazuhPortForward:
    """Despite the legacy name, queries the Wazuh indexer via inside-pod
    exec (see module note above)."""

    def __init__(self):
        self._user = None
        self._password = None
        self._pod = "wazuh-indexer-0"
        self._ns = "security"
        self._container = "wazuh-indexer"

    def __enter__(self):
        pod = run(
            "kubectl get pod -n security -l app=wazuh-indexer "
            "-o jsonpath='{.items[0].metadata.name}'"
        ).strip().strip("'")
        if pod:
            self._pod = pod
        raw = run(
            "kubectl get secret wazuh-secret -n security "
            "-o jsonpath='{.data.INDEXER_USERNAME} {.data.INDEXER_PASSWORD}'"
        )
        try:
            import base64
            user, password = raw.strip().strip("'").split()
            self._user = base64.b64decode(user).decode()
            self._password = base64.b64decode(password).decode()
        except Exception as e:
            DEGRADED.record("wazuh_setup", "Wazuh indexer credentials",
                            f"could not decode wazuh-secret INDEXER_USERNAME/PASSWORD: "
                            f"{type(e).__name__}")
            self._user = self._password = None
        return self

    def __exit__(self, *_):
        pass

    def query(self, body: dict, index: str = "wazuh-alerts-*", timeout: int = 15) -> dict | None:
        return _exec_search(
            self._ns, self._pod, self._container,
            f"{self._user}:{self._password}" if self._password else None,
            index, body, timeout,
        )


# ---------------------------------------------------------------------------
# Section implementations
# ---------------------------------------------------------------------------

def section_header(n: int, title: str) -> None:
    # Header numbers are 1..len(_SECTION_SLUGS) and index-align with it (n=7 is
    # s6a_error_rate_spikes, n=13 is s12_authentik_outposts, n=14 is
    # s13_wazuh_siem), so the slug the writer uses for `subsection` is also
    # the scope a degraded primitive reports.
    global _CURRENT_SECTION
    try:
        _CURRENT_SECTION = _SECTION_SLUGS[n - 1]
    except (IndexError, NameError):  # pragma: no cover — defensive
        _CURRENT_SECTION = f"s{n}"
    cprint(C.BLUE, f"\n[{n}/{len(_SECTION_SLUGS)}] {title}")


_FLUX_VAR_ONLY = re.compile(r"""^\s{2}[A-Za-z0-9_.-]+:\s*(["']?)\$\{[A-Za-z_][A-Za-z0-9_]*\}\1\s*$""")


def _flux_substitution_only(path: str) -> bool:
    """True if every `kind: Secret` document in `path` carries NO literal value:
    no `data:` block, and a non-empty `stringData:` whose every entry is exactly
    one Flux postBuild variable (`key: "${VAR}"`). Such a manifest holds no
    secret material in git — Flux fills it from cluster-secrets at apply time
    (e.g. the ARC `github-token.yaml` files, docs/sops/ci-runner.md §2c).

    Deliberately narrow: any literal, any partial substitution (`pre-${VAR}`),
    any block scalar, any `data:` key or an unreadable file returns False, so
    the file is still reported as a plaintext Secret."""
    try:
        text = Path(path).read_text()
    except OSError:
        return False
    docs = [d for d in re.split(r"^---\s*$", text, flags=re.M)
            if re.search(r"^kind: Secret\s*$", d, re.M)]
    if not docs:
        return False
    for doc in docs:
        if re.search(r"^data:", doc, re.M):
            return False
        m = re.search(r"^stringData:\s*\n((?:[ \t].*\n?|\s*\n)*)", doc, re.M)
        if not m:
            return False
        entries = [l for l in m.group(1).splitlines() if l.strip() and not l.lstrip().startswith("#")]
        if not entries or not all(_FLUX_VAR_ONLY.match(l) for l in entries):
            return False
    return True


def s1_sops_coverage() -> tuple[str, Findings, str]:
    section_header(1, "SOPS Encryption Coverage")
    f = Findings()
    lines = []

    # Unencrypted kind:Secret files
    # Anchor on a column-0 `kind: Secret` so this matches an actual Secret
    # *manifest* (top-level document field) and not a nested reference such as
    # a Gateway `certificateRefs: - kind: Secret` or a HelmRelease
    # `valuesFrom: - kind: Secret` — those name a Secret, they do not contain one.
    # DENOMINATORS (F-0823fdc3). Every green line below used to report a bare
    # "none found", which is the one answer a BROKEN scan also gives: a grep
    # that matched nothing because the tree moved, the pattern rotted or the
    # binary was missing reads exactly like a clean repo. Each check now states
    # what it actually looked at, and raises a blindness warning when the
    # population it scanned is empty — a zero with no denominator is not
    # evidence of anything.
    #
    # The `grep -v '.sops.yaml$'` that used to be in the shell pipeline is done
    # in Python instead, purely so the ENCRYPTED manifests stay visible as the
    # denominator rather than being discarded inside the pipe.
    secret_manifests = run_lines(
        "grep -rlE '^kind: Secret[[:space:]]*$' kubernetes/ --include='*.yaml'"
    )
    encrypted = [p for p in secret_manifests if p.endswith(".sops.yaml")]
    unenc = [p for p in secret_manifests if not p.endswith(".sops.yaml")]
    # Filter known false-positives (SecretKeyRef refs, SA tokens, kustomization refs,
    # _template/ scaffolding directories, and *.example.yaml placeholder files which are
    # by design unencrypted and not deployed by any kustomization).
    fp_patterns = ["helmrelease.yaml", "ks.yaml", "token-secret.yaml", "/_template/", ".example.yaml"]
    real_unenc = [p for p in unenc if not any(fp in p for fp in fp_patterns)]
    # Flux-substituted Secrets (every value is a whole `${VAR}`): no secret
    # material in git, see _flux_substitution_only(). Still counted as plaintext
    # in the denominator, reported as known false-positives.
    real_unenc = [p for p in real_unenc if not _flux_substitution_only(p)]
    secret_scope = (f"{len(secret_manifests)} `kind: Secret` manifests scanned: "
                    f"{len(encrypted)} SOPS-encrypted, {len(unenc)} plaintext "
                    f"({len(unenc) - len(real_unenc)} known false-positive)")
    lines.append(f"**Secret manifests:** {secret_scope}\n\n")
    if not secret_manifests:
        f.add(WARNING, "SOPS coverage scan is BLIND — 0 `kind: Secret` manifests "
                       "found under kubernetes/, so 'no plaintext Secrets' proves nothing")
        cprint(C.YELLOW, "  🟡 Secret-manifest scan is BLIND (0 manifests of either kind)")
    if real_unenc:
        for p in real_unenc:
            f.add(CRITICAL, f"Plaintext `kind: Secret` in `{p}`")
            cprint(C.RED, f"  🔴 Unencrypted Secret: {p}")
    elif secret_manifests:
        cprint(C.GREEN, f"  🟢 No unencrypted Secret manifests ({secret_scope})")

    # SOPS temp files. The denominator is the tree actually walked: `find` over
    # a root that does not exist is silent (2>/dev/null), so "no temp files"
    # and "no such directory" were the same output.
    temp_roots = [d for d in ("kubernetes/", "talos/") if os.path.isdir(d)]
    temp_scanned = 0
    if temp_roots:
        temp_scanned = len(run_lines(
            f"find {' '.join(temp_roots)} -type f 2>/dev/null"))
    temp = run_lines(
        f"find {' '.join(temp_roots)} -name '.decrypted~*' -type f 2>/dev/null"
    ) if temp_roots else []
    temp_scope = (f"{temp_scanned} files under {', '.join(temp_roots)}"
                  if temp_roots else "NO search root exists")
    lines.append(f"**SOPS temp-file scan:** {temp_scope}\n\n")
    if not temp_roots or not temp_scanned:
        f.add(WARNING, "SOPS temp-file scan is BLIND — no files were walked, so "
                       "'no .decrypted~ files on disk' proves nothing")
        cprint(C.YELLOW, f"  🟡 SOPS temp-file scan is BLIND ({temp_scope})")
    if temp:
        for t in temp:
            f.add(CRITICAL, f"SOPS temp file on disk: `{t}`")
            cprint(C.RED, f"  🔴 SOPS temp file: {t}")
    elif temp_scanned:
        cprint(C.GREEN, f"  🟢 No SOPS temp files ({temp_scope})")

    # Suspicious base64 outside sops files (filter known safe patterns)
    b64_hits = run_lines(
        "grep -rE '[A-Za-z0-9+/]{40,}={0,2}' kubernetes/ --include='*.yaml' "
        "| grep -v '\\.sops\\.yaml' | grep -v 'sops:' | grep -v '#' "
        "| grep -v 'githubusercontent\\.com' | grep -v 'url:'"
    )
    # Further filter paths and content that are clearly non-secret
    # longhorn helmrelease: long camelCase YAML keys (not values) match the base64 regex
    safe_content = ["ks.yaml", "grafana", "prometheusrule", "coredns", "helm-values",
                    "  path: ./kubernetes", "  path: ./talos",
                    "longhorn/app/helmrelease.yaml",
                    "talos/clusterconfig/",  # Talos node configs contain expected inline certs/keys
                    "factory.talos.dev",     # Talos installer image URLs
                    "ghcr.io/siderolabs/installer",  # Talos installer images
                    "nodeAffinityPreset", "podAffinityPreset",  # Bitnami chart affinity YAML keys
                    "requiredDuringSchedulingIgnoredDuringExecution",  # K8s podAffinity field name
                    "preferredDuringSchedulingIgnoredDuringExecution", # K8s podAffinity field name
                    "/paperclip/instances/default/data/backups",  # shell path in backup-cleanup.yaml
                    ]
    # Structural filter: JSONPatch operation paths (Flux postRenderers,
    # kustomize patches) are slash-rooted POSIX-like strings with no '=' or
    # '+'. Real base64 has padding ('=') or '+'. JSONPatch paths regularly
    # cross the 40-char threshold (e.g. /spec/template/spec/containers/0/...)
    # and were previously suppressed via per-app substring entries in
    # safe_content (terminationGracePeriodSeconds, the paperclip path).
    # Replace those bandaids with one regex that catches the whole class.
    _jsonpatch_path = re.compile(
        r'\bpath:\s*/[A-Za-z0-9~_-][A-Za-z0-9/~_.-]*\s*$'
    )
    # Repo-path references in YAML comments (inline documentation pointers
    # like `kubernetes/apps/network/external/ingress-nginx/helmrelease.yaml`).
    # These regularly appear inside ConfigMap `data:` blocks where the
    # `grep -v '#'` precondition above doesn't help (XML/inline comments use
    # `<!-- -->` or are continuation lines, not `#`-prefixed). Filter any
    # line whose match contains a recognisable repo-root directory followed
    # by a known file extension.
    _repo_path = re.compile(
        r'\b(?:kubernetes|docs|runbooks|tests|terraform|tools|talos|\.claude|\.github)/'
        r'[A-Za-z0-9/_.-]+\.(?:yaml|yml|md|py|sh|txt|json|xml|toml)\b',
        re.IGNORECASE,
    )
    real_b64 = [
        h for h in b64_hits
        if not any(p in h for p in safe_content)
        and not _jsonpatch_path.search(h)
        and not _repo_path.search(h)
    ]
    b64_scope = (f"{len(b64_hits)} candidate lines matched, "
                 f"{len(b64_hits) - len(real_b64)} filtered as known-safe")
    lines.append(f"**Inline-base64 scan:** {b64_scope}\n\n")
    if not b64_hits:
        f.add(WARNING, "Inline-base64 scan is BLIND — the long-string grep "
                       "matched 0 lines anywhere under kubernetes/, which a "
                       "working scan of this repo never does")
        cprint(C.YELLOW, "  🟡 Inline-base64 scan is BLIND (0 candidate lines)")
    if real_b64:
        for hit in real_b64[:10]:
            short = redact(hit[:120])
            f.add(WARNING, f"Possible inline credential: `{short}`")
            cprint(C.YELLOW, f"  🟡 Suspicious base64: {short}")
    elif b64_hits:
        cprint(C.GREEN, f"  🟢 No suspicious base64 outside sops files ({b64_scope})")

    lines.append(f.markdown())
    return f.worst(), f, "\n".join(lines)


def s2_sensitive_exposure() -> tuple[str, Findings, str]:
    section_header(2, "Sensitive Data Exposure Scan")
    f = Findings()
    domain = _sensitive.get("DOMAIN", "")
    name   = _sensitive.get("NAME", "")
    email  = _sensitive.get("EMAIL", "")

    # --- A: personal literals (domain / git name / email) -----------------
    for label, val in [("domain", domain), ("name", name), ("email", email)]:
        if not val:
            # An absent needle is NOT a clean scan. Skipping silently is how
            # the email check sat inert while operator PII reached public
            # history (F-13354b57): the section printed no email line at all,
            # and no line reads as no problem.
            f.add(WARNING, f"[{label.upper()}] scan did NOT run — no needle "
                           f"available, so this is unmeasured, not clean")
            cprint(C.YELLOW, f"  🟡 {label} scan skipped — no needle (UNMEASURED)")
            continue
        if len(val) < _MIN_NEEDLE_LEN:
            # A one/two-letter needle matches every file: not a scan.
            f.add(WARNING, f"[{label.upper()}] scan did NOT run — needle shorter "
                           f"than {_MIN_NEEDLE_LEN} chars, so this is unmeasured, not clean")
            cprint(C.YELLOW, f"  🟡 {label} scan skipped — needle too short (UNMEASURED)")
            continue
        hits = run_lines(
            f"git ls-files | grep -v '\\.sops\\.yaml$' "
            f"| xargs grep -Fl '{val}' 2>/dev/null"
        )
        if hits:
            for h in hits:
                f.add(CRITICAL, f"[{label.upper()}] literal found in `{h}`")
                cprint(C.RED, f"  🔴 {label} literal in: {h}")
        else:
            cprint(C.GREEN, f"  🟢 {label} not in tracked non-sops files")

    # --- B: credential keyword = value patterns (YAML key-value / INI) ----
    # Matches: password: value, auth_token = "value", jwt_secret: value, etc.
    kw = (r"password|passwd|secret[_-]?key|api[_-]?key|access[_-]?key|"
          r"private[_-]?key|auth[_-]?token|jwt[_-]?secret|signing[_-]?key|"
          r"client[_-]?secret|webhook[_-]?secret|encryption[_-]?key|"
          r"bearer[_-]?token|access[_-]?token")
    val_re = r"""\s*[:=]\s*["']?[A-Za-z0-9+/!@#$%^&*()\[\]._:;,{}<>|\\~`@-]{8,}["']?"""
    raw_hits = run_lines(
        f"git ls-files kubernetes/ talos/ | grep -v '\\.sops\\.yaml$' "
        f"| xargs grep -rniE '({kw}){val_re}' 2>/dev/null",
        timeout=30,
    )
    # Whitelist patterns: references, shell vars, placeholders, SOPS, comments
    _ref = re.compile(
        r"secretKeyRef|valueFrom|secretRef|existingSecret|secretName|"
        r"secretStore|envFromSecret|backupTargetCredential|"
        r"ENC\[|sops:|"
        r"\$\{[^}]*\}|\$[A-Z_][A-Z0-9_]*|PGPASSWORD=\$|DB_PASSWORD\b|"
        r"__file|__env|\$__|process\.env|"
        r"changeme|placeholder|example|EXAMPLE|your_|my-aws-|"
        r"NOPASSWD|ollamaKey|basicAuth.*__file",
        re.IGNORECASE,
    )
    cred_hits = []
    for line in raw_hits:
        # extract the content part after "filename:linenum:"
        parts = line.split(":", 2)
        content = parts[2] if len(parts) >= 3 else line
        # skip comment lines
        if content.lstrip().startswith("#"):
            continue
        if _ref.search(line):
            continue
        # skip if value portion is a plain kebab/snake k8s resource name
        # (no uppercase, no special chars, no digits-only) → likely a ref
        m = re.search(r'[:=]\s*["\']?([A-Za-z0-9+/!@#$%^&*._-]{8,})["\']?', content)
        if m:
            val_str = m.group(1)
            if re.fullmatch(r"[a-z0-9][a-z0-9-]*", val_str):
                continue  # plain kebab-case → k8s resource name
        cred_hits.append(line)

    if cred_hits:
        for h in cred_hits[:15]:
            short = redact(h[:130])
            f.add(WARNING, f"Plaintext credential pattern: `{short}`")
            cprint(C.YELLOW, f"  🟡 Credential pattern: {short}")
    else:
        cprint(C.GREEN, "  🟢 No plaintext credential keyword=value patterns")

    # --- C: Kubernetes env var format: - name: SECRET_FOO / value: literal --
    # Read tracked non-sops YAML files and look for adjacent name/value pairs
    tracked = run_lines(
        "git ls-files kubernetes/ talos/ | grep -v '\\.sops\\.yaml$' "
        "| grep '\\.yaml$'"
    )
    _secret_name_re = re.compile(
        r"name:\s*(.*(?:PASSWORD|SECRET|TOKEN|API_KEY|PRIVATE_KEY|"
        r"AUTH_KEY|SIGNING_KEY|JWT_SECRET|WEBHOOK_SECRET|"
        r"ACCESS_KEY|CLIENT_SECRET|ENCRYPTION_KEY)[A-Z0-9_]*)\s*$",
        re.IGNORECASE,
    )
    _value_re = re.compile(
        r"value:\s*[\"']?([A-Za-z0-9+/!@#$%^&*._-]{8,})[\"']?\s*$"
    )
    _ref2 = re.compile(r"valueFrom|secretKeyRef|\$\{|\$[A-Z_]")
    env_hits = []
    for fpath in tracked:
        try:
            lines_text = Path(REPO_ROOT / fpath).read_text(errors="replace").splitlines()
        except OSError:
            continue
        for i, ln in enumerate(lines_text[:-1]):
            nm = _secret_name_re.search(ln)
            if not nm:
                continue
            next_ln = lines_text[i + 1]
            vm = _value_re.search(next_ln)
            if not vm:
                continue
            if _ref2.search(next_ln):
                continue
            # A *_FILE/*_PATH/*_DIR/*_URL env var, or a value that is an absolute
            # filesystem path, names WHERE a secret is mounted, not the secret
            # (F-79cbb488: TOKEN_FILE=/secrets/token/GITHUB_TOKEN false positive).
            if re.search(r"_(FILE|PATH|DIR|URL)$", nm.group(1), re.IGNORECASE):
                continue
            if vm.group(1).startswith("/") and not re.search(r"[A-Za-z0-9+/]{32,}", vm.group(1).replace("/", "")):
                continue
            entry = f"`{fpath}:{i+2}` — env `{nm.group(1)}` = `{redact(vm.group(1)[:60])}`"
            env_hits.append(entry)

    if env_hits:
        for h in env_hits:
            f.add(WARNING, f"Hardcoded env secret: {h}")
            cprint(C.YELLOW, f"  🟡 Hardcoded env: {h}")
    else:
        cprint(C.GREEN, "  🟢 No hardcoded secrets in Kubernetes env vars")

    # --- D: known token format fingerprints ------------------------------
    TOKEN_PATTERNS = [
        ("GitHub PAT (classic)",  r"ghp_[A-Za-z0-9]{36}"),
        ("GitHub PAT (fine-grained)", r"github_pat_[A-Za-z0-9_]{82}"),
        ("GitHub app/action token", r"ghs_[A-Za-z0-9]{36}"),
        ("AWS access key",         r"AKIA[0-9A-Z]{16}"),
        ("Slack webhook",          r"hooks\.slack\.com/services/T[A-Za-z0-9]+/B[A-Za-z0-9]+/[A-Za-z0-9]+"),
        ("Discord webhook",        r"discord(?:app)?\.com/api/webhooks/[0-9]+/[A-Za-z0-9_-]+"),
        ("JWT token",              r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}"),
        ("Cloudflare API token",   r"[A-Za-z0-9_-]{40}(?=[^A-Za-z0-9_-]|$)"),
    ]
    token_hits = []
    for label, pat in TOKEN_PATTERNS[:-1]:  # skip Cloudflare (too broad for generic scan)
        matches = run_lines(
            f"git ls-files kubernetes/ talos/ | grep -v '\\.sops\\.yaml$' "
            f"| xargs grep -rniE '{pat}' 2>/dev/null",
            timeout=20,
        )
        for m in matches:
            token_hits.append((label, redact(m[:130])))

    if token_hits:
        for label, hit in token_hits:
            f.add(CRITICAL, f"{label} format found: `{hit}`")
            cprint(C.RED, f"  🔴 {label}: {hit}")
    else:
        cprint(C.GREEN, "  🟢 No known token format fingerprints found")

    f.suppress_accepted(_ACCEPTED_RISKS)
    lines = [f.markdown()]
    return f.worst(), f, "\n".join(lines)


# Env-var-NAME RHS filter (prose naming a variable, not quoting a value).
#
# 2026-08-18 false positive F-8a52ddd9: a Python DOCSTRING added by this repo's
# own commit f1698df5 — prose naming `GITHUB_TOKEN` / `GH_TOKEN` — matched the
# stage-0 `token\s*[:=]\s*\S{8,}` grep. No secret is on that line, and it was
# the only new non-accepted finding of the cycle, so it led the operator's list
# as pure noise.
#
# Suppressing "docstring context" was rejected: the pipeline sees single diff
# lines, a docstring's SECOND line carries no marker, and any "starts with
# quotes" heuristic hands an attacker a trivial way to hide a real secret.
# The RHS must instead be shown to be an environment-variable NAME. Three
# independent conditions, because the first cut of this filter (a bare
# `.search()` for a SCREAMING_SNAKE run) failed all three and the security
# review found real credentials it would have deleted:
#
#   1. WHOLE-RHS MATCH. `token: ABC_DEF-9f2a7c4e1b8d3050` starts with an
#      env-var-shaped run, and an unanchored search is happy with that — so a
#      real secret carrying an uppercase prefix vanished. The identifier must
#      account for the ENTIRE right-hand token, either inside BALANCED
#      delimiters or as the final token on the line. `token: "ABC_DEF` (an
#      unbalanced quote) is therefore not a reference, and neither is
#      `password: MY_KEY s3cr3tvalue`, where the real value follows a space.
#
#   2. EVERY ASSIGNMENT ON THE LINE. Matching anywhere let one env-var mention
#      excuse the whole line, so appending `# or token: GITHUB_TOKEN` to a line
#      holding a real secret disabled the scanner for it — reintroducing, in a
#      different shape, exactly the hiding place the docstring heuristic was
#      rejected for. A line is dropped only if EVERY credential assignment on
#      it resolves to an env-var name.
#
#   3. THE NAME MUST REALLY BE AN ENV VAR. "Credential material is never
#      all-caps-with-underscores" is true of machine-generated tokens and false
#      of human passphrases: `password: CORRECT_HORSE_BATTERY_STAPLE` and
#      `secret: PROD_DB_PASS_9X2K` are the shape. Shape alone therefore cannot
#      decide it. Each candidate name must also be USED as an environment
#      variable somewhere in the tracked tree (`os.environ`, `getenv`,
#      `process.env`, `${VAR}`, a k8s `name:` under an env block, `export`).
#      This mirrors the cross-line `declared` check below, and rests on the
#      same asymmetry: a reference has a definition elsewhere, a literal
#      secret has none.
#
# Verified still firing after all three: AWS `AKIA…` IDs, base32 (RFC 4648 has
# no underscore), uppercase UUID/ULID (leading digit), uppercase hex without
# underscores, all-caps without an underscore, mixed case, base64, JWTs.
_CRED_ASSIGNMENT = re.compile(
    r"(?i:password|secret|token|api.?key|private.?key)\s*[:=]\s*(\S+)"
)
# The identifier itself: SCREAMING_SNAKE with at least one underscore.
_ENV_NAME_SHAPE = re.compile(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+")
# Where a name has to appear for us to believe it names an environment
# variable. Built PER NAME and requiring ADJACENCY — the syntax and the name
# must touch.
#
# The first cut asked a much weaker question: "does some tracked line mention
# this name AND also match a context regex?". Two of its alternatives made that
# free to satisfy. `\benv\b` under IGNORECASE fires on the bare word "env" in
# any prose — including prose DENYING the name is one ("... (no such env var
# exists)" confirmed it), which is close to the opposite of evidence. And
# `-\s*name:` fires on every YAML sequence entry, which in this repo means
# every container, port and volume. One benign line in a `.md` or any manifest
# would have confirmed a name permanently and silenced `<keyword>: THAT_NAME`
# in history from then on. Since this oracle is the ONLY thing standing between
# a human passphrase and suppression (condition 3), a cheap-to-satisfy bar
# defeats the whole filter.
def _env_use_pattern(name: str) -> "re.Pattern[str]":
    n = re.escape(name)
    return re.compile(
        rf"os\.environ(?:\.get)?[(\[]\s*['\"]{n}\b"      # os.environ['X'] / .get("X")
        rf"|\bgetenv\(\s*['\"]{n}\b"                     # getenv("X")
        rf"|process\.env\.{n}\b"                          # process.env.X
        rf"|process\.env\[\s*['\"]{n}\b"                  # process.env["X"]
        rf"|\bexport\s+{n}\s*="                           # export X=
        rf"|\$\{{{n}[}}:\-]|\${n}\b"                       # ${X} / ${X:-} / $X
        rf"|\bname:\s*['\"]?{n}\b"                        # k8s env entry: name: X
    )


def _env_name_candidates(line: str) -> Optional[set[str]]:
    """Names referenced on `line`, or None if any assignment holds a real value.

    None is the "do not suppress" answer, and it is returned for a line with no
    credential assignment at all — such a line never reached this filter, so
    silently dropping it would be a bug, not a no-op.
    """
    names: set[str] = set()
    found = False
    for m in _CRED_ASSIGNMENT.finditer(line):
        found = True
        rhs = m.group(1).rstrip(",;.)]}")
        inner = None
        if len(rhs) >= 3 and rhs[0] in "`'\"" and rhs[-1] == rhs[0]:
            inner = rhs[1:-1]                      # balanced delimiters
        elif line.rstrip().endswith(m.group(1)):
            inner = rhs                            # bare AND final on the line
        if inner is None or not _ENV_NAME_SHAPE.fullmatch(inner):
            return None                            # a real value is present
        names.add(inner)
    return names if found else None


def _confirm_env_var_names(names: set[str]) -> set[str]:
    """Subset of `names` actually used as environment variables in the tree.

    `runbooks/tests/` is excluded from the evidence, not just from the scan.
    Those files enumerate names precisely BECAUSE they are contested, and their
    prose says things like "no such env var" — which matches the context regex
    and confirmed every counter-example into silence. A scanner's own fixtures
    must never be evidence about the tree they test.
    """
    confirmed = set()
    for n in sorted(names)[:25]:   # bounded: one grep each, and hits are few
        pat = _env_use_pattern(n)
        for hit in run_lines(
                f"git grep -hwF -- '{n}' -- . ':(exclude)*.sops.yaml' "
                f"':(exclude)runbooks/tests/*' 2>/dev/null | head -50", timeout=30):
            if pat.search(hit):
                confirmed.add(n)
                break
    return confirmed


# ── Value-scoped / context-scoped suppression of git-history credential hits ──
#
# THE DEFECT THIS REPLACES (found 2026-09-08). The suppressors above used to be
# `grep -vi` filters applied to the WHOLE diff line, so the CREDENTIAL'S OWN
# VALUE could satisfy them. A Superset admin password whose value was the word
# `placeholder` matched the `placeholder` filter and deleted its own finding: it
# sat in this public repo for 4.7 months and 28 commits with the scanner running
# over it every sweep. That failure mode is ANTI-CORRELATED WITH RISK — the
# weaker and more guessable the secret, the more reliably it hides, because weak
# secrets are exactly the ones spelled `placeholder` / `changeme` / `test`.
#
# The replacement asks each suppressor only the question it can honestly answer:
#
#   INTERPOLATION / CIPHERTEXT / TEMPLATE FORM — judged against the VALUE ONLY.
#     `password: ${SECRET_X}` is a reference. `password: hunter2seven  # see
#     ${SECRET_DOMAIN}` is a leak with an unrelated `${` further along the line,
#     and the old whole-line filter dropped it. Only forms that are
#     SYNTACTICALLY NOT A LITERAL count here (`${…}`, `$VAR`, `$(…)`, `{{…}}`,
#     `<template>`, `ENC[…]`, `__file`/`__env` sentinels) — never dictionary
#     words. `placeholder` is a perfectly good literal string, which is the
#     whole point.
#
#   PLACEHOLDER WORDS — judged against the CONTEXT ONLY, i.e. the line with
#     every credential value cut out of it: the key, the comment, the
#     surrounding text. `placeholder_password: s3cr3tvalue` is scaffolding;
#     `password: placeholder-XYZZY` is a password that happens to spell one.
#     (SYNTHETIC. The real leaked value was a bare dictionary word; quoting it
#     to explain the bug would reproduce the leak. Teach the property -- a
#     credential whose text resembles a placeholder defeats a value-matching
#     filter -- not the string.)
#
# Neither is ever evaluated against the whole file, and neither is evaluated
# against text the secret itself controls.
#
# A line with several assignments is suppressed only if EVERY value on it is a
# non-literal form — same rule, and same reason, as `_env_name_candidates`.
# A line this regex cannot parse is NOT suppressed: failing open keeps an
# unparsed credential visible, which is the safe direction for a leak detector.

# Key, then the value as its own group: quoted run, or bare non-space token.
_HIST_CRED_KV = re.compile(
    r"(?i)(?:password|passwd|secret|token|api.?key|private.?key)[\"']?\s*[:=]\s*"
    r"(\"[^\"]*\"|'[^']*'|`[^`]*`|\S+)"
)
# Value forms that are structurally incapable of being a literal secret.
_NON_LITERAL_VALUE = re.compile(
    r"\$\{|\$\(|^\$[A-Za-z_][A-Za-z0-9_]*$|\{\{|"   # ${X} $(cmd) $X {{ }}
    r"^ENC\[|"                                        # SOPS ciphertext
    r"^<[^>]*>$|"                                     # <template-token>
    r"^\{[A-Za-z_][A-Za-z0-9_]*\}$|"                  # {fstring_name}
    r"^[A-Za-z_][A-Za-z0-9_.]*\(|"                    # f(...) -- computed, never a literal
    r"__file\b|__env\b"                               # bjw-s / helm sentinels
)
# The key sits inside an unclosed shell parameter expansion.
_UNCLOSED_EXPANSION = re.compile(r"\$\{[^}]*$")
# Reference mechanisms. Whole-line-safe: their presence anywhere means the line
# points at a secret rather than holding one. Duplicated from the grep chain on
# purpose, so the predicate is complete when called on its own (tests, reuse).
_REFERENCE_CONTEXT = re.compile(
    r"(?i)secretKeyRef|valueFrom|secretRef|existingSecret|secretName|"
    r"secretStore|envFromSecret|process\.env|getenv|os\.environ|__file|__env"
)
# Canonical template strings, matched EXACTLY and deliberately few. This is not
# the substring match that failed: a bare `placeholder` is not a member and
# still fires (the SHAPE rule below needs two words). Same set the section-2
# scanner allowlists.
_TEMPLATE_LITERALS = {
    "replace-me", "my-strong-password", "my-api-key",
    "your-api-key-here", "my-aws-secret-key",
}
# Scaffolding words. Matched ONLY against context, never against a value.
_PLACEHOLDER_CONTEXT = re.compile(
    r"(?i)example|placeholder|change[_-]?me|replace[_-]?me|replace[_-]?with|"
    r"your[_-]|my[_-]strong"
)

# ── Scaffolding PHRASE, judged by SHAPE (F-54cbd530) ─────────────────────────
#
# The exact-match set above is deliberately blind to vocabulary, so five
# self-evident template tokens survived the 2026-09-10 cycle as contextual-HIGH
# rows: `REPLACE_WITH_SECURE_PASSWORD`, `your_actual_db_password`,
# `changeme-<app>`, `PLACEHOLDER_ENCRYPTED_…_REPLACE_WITH_ACTUAL_PASSWORD`, and a
# bare `placeholder` whose comment named the env var that really supplies it.
#
# The 2026-09-08 rule stands: a suppressor may never read the VALUE'S
# VOCABULARY, because the leaked credential was itself spelled like a
# placeholder. So this is not a word filter. It is a SHAPE test on the whole
# value: two or more purely-alphabetic words, each all-lower or all-UPPER,
# joined by `_`/`-`, with no digit anywhere, AND carrying a placeholder anchor
# at a word boundary. Every property is chosen so the 2026-09-08 witness class
# keeps firing: `placeholder7Zq` has a digit, `placeholderXyz` is one word
# with mixed case, `notaplaceholder1` has a digit and no anchor at a word
# boundary, `correct-horse-battery-staple` has no anchor. What it accepts is
# the phrase a template author writes for a human to replace.
#
# Accepted residual: a real multi-word, digit-free, dictionary-word password
# that happens to include one of these anchors (`your-secret-here`). That is
# the weakest possible credential class and the pre-commit password guard
# still fires on it at commit time; the trade is recorded here rather than
# widened silently. Pinned in runbooks/tests/test-s3-placeholder-value-shape.py.
_PLACEHOLDER_ANCHORS = (
    "placeholder", "changeme", "change_me", "replace_me", "replace_with",
    "your_", "example",
)
_SCAFFOLD_WORD_SPLIT = re.compile(r"[_-]+")


def _placeholder_scaffold_value(value: str) -> bool:
    """True when `value` is spelled ENTIRELY as a multi-word scaffolding phrase."""
    v = value.strip().rstrip(",;").strip("\"'`").rstrip(",;")
    if not v or any(ch.isdigit() for ch in v):
        return False
    words = [w for w in _SCAFFOLD_WORD_SPLIT.split(v) if w]
    if len(words) < 2:
        return False
    if not all(w.isalpha() and w.isascii() and (w.islower() or w.isupper())
               for w in words):
        return False
    phrase = "_".join(w.lower() for w in words)
    return any(phrase.startswith(a) or f"_{a}" in phrase for a in _PLACEHOLDER_ANCHORS)


# A BARE anchor word as the value — `password: placeholder` — is exactly the
# 2026-09-08 shape and MUST keep firing on its own. It is suppressed only when
# the line's own context (key + comment, never the value) names an
# environment-variable identifier, i.e. the author wrote down where the real
# value comes from: `password: placeholder  # overridden by ADMIN_PASSWORD env`.
# The comment already buys silence for scaffolding WORDS (_PLACEHOLDER_CONTEXT);
# this is narrower — it needs an UPPER_SNAKE identifier, not prose.
_BARE_PLACEHOLDER_WORDS = frozenset({"placeholder", "changeme", "change_me", "change-me"})
_ENV_NAME_IN_CONTEXT = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")


def _bare_placeholder_with_env_reference(value: str, context: str) -> bool:
    v = value.strip().rstrip(",;").strip("\"'`").rstrip(",;").lower()
    return v in _BARE_PLACEHOLDER_WORDS and bool(_ENV_NAME_IN_CONTEXT.search(context))


# A VALUE lifted out of a shell or Python string keeps the QUOTING DEBRIS of the
# string it came from. `-H "Authorization: MediaBrowser Token=\"$JF_KEY\""` hands
# the extractor `\"$JF_KEY\""`: the value alternatives in _HIST_CRED_KV only
# recognise a BALANCED run in REAL quotes, so both a BACKSLASH-escaped quote and
# an UNBALANCED real one fall through to `\S+`, which swallows the punctuation.
# (Measured 2026-09-17: `password: "$HUNTER2SEVENXYZ` -- one bare, unmatched real
# quote, no backslash anywhere -- reaches this rule too. The trigger surface is
# "debris at the ends", not "backslashes".) Every reference rule in _NON_LITERAL_VALUE is
# ANCHORED (`^\$VAR$`), so the debris alone defeats it and a shell variable is
# reported as a leaked credential -- five contextual-HIGH rows on 2026-09-17,
# after the same class was patched for the UNESCAPED spelling on 2026-09-15
# (F-6bf496a1 / F-d6b2bd92 / F-3d1d7147). Patching the outer grep layer is what
# produced that sediment; this is value-scoped, where the question belongs.
#
# Strip the debris from the ENDS ONLY, then require the remainder to match a
# reference form in FULL. Literal text riding along INSIDE the value therefore
# keeps the hit visible -- UNLESS the concatenation is itself $UPPER_SNAKE-shaped
# (`\"$JF_KEYHUNTER2SEVEN\"` goes quiet; measured, and pinned as an accepted
# miss). Ends-only + full-match is the property that stops this from becoming a
# blindfold, and BOTH halves are pinned, each with a mutation that kills it, in
# runbooks/tests/test-s3-escaped-value-reference.py.
_VALUE_DEBRIS = re.compile(r"""^(?:\\*["'`])+|(?:\\*["'`]|\\[nrt]|[,;])+$""")
# CASE-STRICT on the shell identifier, exactly like S3_SHELL_VAR_RHS_ERE and for
# the same reason: a literal that merely starts with `$` keeps lowercase letters
# or digits in odd places and must STAY visible. Deliberately NARROWER than
# _NON_LITERAL_VALUE's own `$VAR` branch -- this rule exists to parse debris, not
# to widen what counts as a reference.
_WRAPPED_REFERENCE = re.compile(
    r"^(?:\$[A-Z_][A-Z0-9_]{2,}|\$\{[A-Z_][A-Z0-9_]{2,}\})$"  # \"$JF_KEY\" / \"${JF_KEY}\"
    r"|^\{[A-Za-z_][A-Za-z0-9_.]*(?:\([^()]*\))?\}$"  # {token} / {m.group(1)}
)


def _wrapped_value_is_reference(value: str) -> bool:
    """True if `value` is a reference once its quoting debris is stripped.

    Returns False when there was NO debris: an undressed value is already judged
    by _NON_LITERAL_VALUE, and this rule must never silently widen that.
    """
    stripped, prev = value, None
    while prev != stripped:
        prev = stripped
        stripped = _VALUE_DEBRIS.sub("", stripped)
    return stripped != value and bool(_WRAPPED_REFERENCE.match(stripped))


def _hist_cred_hit_suppressed(line: str) -> bool:
    """True if this git-history hit is a reference/scaffolding line, not a leak."""
    # CONTEXT is the KEY of each assignment plus any trailing comment -- NOT the
    # rest of the line. Using the remainder handed the suppressor every
    # NEIGHBOURING field's value, which the same author writes: on a flow-style
    # YAML or .env line, `username: example_user, password: <literal>` silenced
    # the literal. Neighbouring values are secret-controlled text, so they are
    # cut out for the same reason the credential's own value is.
    values, context_parts, non_literal = [], [], 0
    comment = ""
    cm = re.search(r"(#|//).*$", line)
    if cm:
        comment = cm.group(0)
    for m in _HIST_CRED_KV.finditer(line):
        raw = m.group(1)
        inner = raw[1:-1] if len(raw) >= 2 and raw[0] in "\"'`" and raw[-1] == raw[0] else raw
        inner = inner.rstrip(",;")
        # Walk left to the start of the KEY TOKEN: the regex matches at
        # `password`, so `placeholder_password:` would otherwise lose the very
        # prefix that marks it as scaffolding.
        k = m.start()
        while k > 0 and (line[k - 1].isalnum() or line[k - 1] in "_-.["):
            k -= 1
        context_parts.append(line[k:m.start(1)])          # this key, not the line
        # Two more shape rules, both about where the "assignment" sits rather
        # than what the value spells:
        #   * the key is INSIDE an unclosed `${...}` -- `: "${PGPASSWORD:?...}"`
        #     is shell parameter-expansion syntax, not an assignment at all;
        #   * the value sits in a BALANCED markdown inline-code span, i.e. there
        #     is an opening backtick before the key too (`export TOKEN=...`).
        #     Requiring the opening tick matters: suppressing on a bare backtick
        #     anywhere in the value let a real password that merely CONTAINS one
        #     buy its own silence -- the defect, respelled in punctuation.
        in_code_span = "`" in inner and "`" in line[:m.start()]
        if _UNCLOSED_EXPANSION.search(line[:m.start()]) or in_code_span:
            non_literal += 1
            continue
        values.append(inner)
    context = " ".join(context_parts) + " " + comment
    if not values:
        if non_literal:
            return True                              # every "assignment" was syntax
        # No parseable assignment, so there is no value for a suppressor to be
        # fooled by. A plain reference line (`passwordSecretKeyRef: superset-x`)
        # is safe to drop; anything else fails OPEN and stays visible.
        return bool(_REFERENCE_CONTEXT.search(line))
    if _PLACEHOLDER_CONTEXT.search(context):
        return True                                  # the KEY/comment says scaffolding
    if _REFERENCE_CONTEXT.search(context):
        return True                                  # the line names a secret
    return all(_NON_LITERAL_VALUE.search(v) or _wrapped_value_is_reference(v)
               or v.lower() in _TEMPLATE_LITERALS
               or _placeholder_scaffold_value(v)
               or _bare_placeholder_with_env_reference(v, context)
               for v in values)


# A `$UPPER_SNAKE` (or `${UPPER_SNAKE}`) right-hand side after a credential key
# is a shell-variable REFERENCE, whatever separator precedes it — `key=$VAR`,
# `key: $VAR`, or the HTTP-header form `-H "X-Emby-Token: $VAR"`. It is
# syntactically never a literal. Deliberately case-strict on the identifier
# (the grep runs WITHOUT -i): a literal that merely starts with `$` keeps
# lowercase letters or digits in odd places and stays visible, so the
# suppressor cannot blind the detector to a real value. The key half spells
# out its own case variants for the same reason. Tested in
# runbooks/tests/test-s3-header-shell-var-rhs.py.
S3_SHELL_VAR_RHS_ERE = (
    r'([Tt]oken|TOKEN|[Pp]assword|PASSWORD|[Ss]ecret|SECRET|[Aa]pi.?[Kk]ey|API.?KEY)'
    r'\s*[:=]\s*"?\$\{?[A-Z_][A-Z0-9_]{2,}\b'
)


# ── Secret-NAMED files: read the CONTENT, not just the name (F-fd37ba9c) ──────
#
# The "secret-named file committed outside sops" rule matches FILENAMES and
# never reads content, so it rates a template of `${SECRET_X}` references and a
# file holding a raw credential identically. Since 89736fd6 that name-only
# match tiers LOW (policy/hygiene) — correct for the name, and blind for the
# file that also holds material. The pre-commit layers cover ADDED lines only;
# a pre-existing committed file of that shape had no detector at all.
#
# This reads every version of each secret-named path ever committed (any
# branch) and applies the same VALUE-scoped judgement the history scan uses —
# `_hist_cred_hit_suppressed`, plus the env-var-NAME confirmation — so a
# reference, a ciphertext, a template token or a documented env-var name stays
# quiet and only credential-SHAPED material counts. A PEM private-key block
# always counts: it has no key/value line to judge. The surviving LINES never
# reach a finding title (the title names the path and a count; the lines are
# DB-only metadata), because the title is what a public report renders.
#
# Result contract: a LIST (possibly empty) means "measured"; None means the git
# read itself failed and the caller must not print a clean answer for it.
_HIST_CRED_LINE_RE = re.compile(
    r"(?i)(?:password|passwd|secret|token|api.?key|private.?key)\s*[:=]\s*\S{8,}"
)
_PEM_PRIVATE_KEY_RE = re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY-----")
# Diff plumbing that is never file content.
_DIFF_PLUMBING_PREFIXES = ("diff --git", "index ", "--- ", "+++ ", "@@", "commit ",
                           "Author:", "Date:", "Merge:", "new file mode",
                           "deleted file mode", "similarity index", "rename ")
# Declaration-shaped right-hand sides the grep chain drops and the Python
# predicate does not: a language keyword default, a type hint, a bare
# identifier the tree declares as an env var (checked by _confirm_env_var_names).
_DECLARATION_RHS_RE = re.compile(
    r"(?i)(?:(?:password|passwd|secret|token|api.?key)[^=:]*[=:]\s*"
    r"(?:None|null|nil|true|false)\s*[),;}:\]]*$"
    r"|(?:password|passwd|secret|token|api.?key)[a-z0-9_]*\s*:\s*Optional\[)"
)


def secret_named_file_content_hits(path: str, *, cwd: str | Path | None = None,
                                   confirm_env_names=None) -> list[str] | None:
    """Credential-shaped lines ever committed to `path`, value-scoped.

    `confirm_env_names` is the tree-side confirmation for bare env-var NAMES on
    the right-hand side (defaults to _confirm_env_var_names); injectable so the
    predicate is testable in a throwaway repository without a tree to grep.
    """
    try:
        raw = subprocess.run(
            ["git", "log", "--all", "-p", "--no-color", "--", path],
            capture_output=True, timeout=60, cwd=str(cwd) if cwd else None,
        ).stdout or b""
    except Exception as e:  # noqa: BLE001
        DEGRADED.record(_scope(), "git history (secret-named file content)",
                        f"{type(e).__name__} reading `{path}` — its content was "
                        f"not judged, so it stays reported by name only")
        return None
    confirm = confirm_env_names or _confirm_env_var_names
    candidates: list[str] = []
    for line in raw.decode("utf-8", errors="replace").splitlines():
        if line.startswith(_DIFF_PLUMBING_PREFIXES):
            continue
        body = line[1:] if line[:1] in "+-" else line
        if _PEM_PRIVATE_KEY_RE.search(body):
            candidates.append(body)
            continue
        if not _HIST_CRED_LINE_RE.search(body):
            continue
        if _DECLARATION_RHS_RE.search(body) or _hist_cred_hit_suppressed(body):
            continue
        candidates.append(body)
    # Bare env-var NAMES on the right-hand side (`token: GITHUB_TOKEN`) are
    # references iff the tree really uses that name — the same confirmation the
    # history scan applies, so the two detectors cannot disagree about a line.
    per_hit = {c: _env_name_candidates(c) for c in candidates}
    wanted = {n for v in per_hit.values() if v for n in v}
    confirmed = confirm(wanted) if wanted else set()
    seen: set[str] = set()
    hits: list[str] = []
    for c in candidates:
        if per_hit[c] and per_hit[c] <= confirmed:
            continue
        if c not in seen:
            seen.add(c)
            hits.append(c)
    return hits


def s3_git_history() -> tuple[str, Findings, str]:
    section_header(3, "Git History Secret Scan")
    f = Findings()
    domain = _sensitive.get("DOMAIN", "")

    # Accepted exceptions live in `security_check_acceptances.py` so credential
    # rotations and false-positive whitelists can be edited in a focused file
    # without touching the 1700-line scanner.
    ACCEPTED_CRED_PATTERNS = GIT_HISTORY_CRED_PATTERNS
    ACCEPTED_SECRET_FILES = GIT_HISTORY_SECRET_FILES

    # Plaintext credential patterns
    # Scope: exclude files that are themselves scanners/reports/SOPs containing regex strings
    # and historical findings (self-reference noise).
    cred_hits = run_lines(
        "git log --all --oneline -p "
        "-- . ':(exclude)runbooks/security-check-current.md' "
        "      ':(exclude)runbooks/security-check.md' "
        "      ':(exclude)runbooks/security-check.py' "
        "      ':(exclude)runbooks/doc-check.py' "
        # The two scanner-fixture files, BY NAME. Their contents are, by
        # construction, lines shaped like credential assignments
        # (`token: GITHUB_TOKEN`, a generated `api_key: <hex>`) — the same
        # self-reference noise the exclusions above exist for.
        #
        # Named individually rather than as `runbooks/tests/*` on purpose. A
        # directory glob would make a genuine plaintext credential committed
        # anywhere under that path permanently invisible to this scan, and 25
        # commits already touch it — a future test file would become a blind
        # spot purely by location. Pre-commit is NOT the mitigation here: it is
        # a different control, `--no-verify` bypasses it, and it cannot see
        # history written before the hook existed.
        "      ':(exclude)runbooks/tests/test-s3-env-var-name-rhs.py' "
        "      ':(exclude)runbooks/tests/test-tag-oracle-veto-discriminator.py' "
        "      ':(exclude)runbooks/tests/test-cred-suppressor-scoping.py' "
        "      ':(exclude)runbooks/tests/test-s3-escaped-value-reference.py' "
        "      ':(exclude)runbooks/doc-check-current.md' "
        "      ':(exclude)runbooks/health-check.sh' "
        "      ':(exclude)docs/sops/*.md' "
        "| grep -iE '(password|secret|token|api.?key|private.?key)\\s*[:=]\\s*\\S{8,}' "
        # Only WHOLE-LINE-safe suppressors remain here. Each names a REFERENCE
        # mechanism whose presence anywhere on the line means the line carries a
        # pointer, not a value. The value-text suppressors that used to live in
        # this chain (`placeholder`, `changeme`, `EXAMPLE`, `your_`, `SECRET_`,
        # `${`, `REPLACE_WITH`, `change[_-]?me`, `replace[_-]?me`) moved into
        # `_hist_cred_hit_suppressed()` below, which scopes each of them to the
        # part of the line it can honestly judge. See that function for why.
        "| grep -vi 'sops\\|ENC\\[AES\\|secretKeyRef\\|valueFrom"
        "\\|process\\.env\\|__env\\|__file\\|pullSecret:' "
        # Bare or quoted shell variables like $DB_PASSWORD, "$ICLOUD_PASSWORD":
        # -i: `X-Plex-Token=$TOKEN` must match the token= branch too (2026-08-17
        # false positives); the $[A-Z_]+ var-name part stays effectively case-strict.
        "| grep -viE 'PGPASSWORD=\\$|password=\"?\\$[A-Z_]+|token=\"?\\$[A-Z_]+|api.?key=\"?\\$[A-Z_]+' "
        # The same shell-variable reference with a COLON separator and a space
        # — the HTTP-header shape `-H "X-Emby-Token: $JELLYFIN_API_KEY"` that
        # the line above cannot see (it anchors on `=`). Three recurring HIGH
        # rows from the jellyfin plan (F-6bf496a1 / F-d6b2bd92 / F-3d1d7147,
        # 2026-09-15). Case-STRICT on purpose: see S3_SHELL_VAR_RHS_ERE.
        f"| grep -vE '{S3_SHELL_VAR_RHS_ERE}' "
        "| grep -vE '^[+-]?\\s*#|description:' "
        "| grep -v '\"replace-me\"\\|\"my-strong-password\"\\|\"my-api-key\"\\|\"your-api-key-here\"\\|\"my-aws-secret-key\"\\|openssl rand' "
        # Template/doc placeholders like <github-personal-access-token>, <web-ui-password>:
        "| grep -v '<[a-z][a-z0-9-]*>' "
        # Shell commands that reference secrets by name, not value:
        "| grep -vE 'kubectl (edit|get|describe) secret|`kubectl edit secret' "
        # Shell command substitution — value captured at runtime, never hardcoded:
        "| grep -vE '[a-zA-Z_]+=\"\\$\\(' "
        # Runtime/computed values — the RHS is a FUNCTION CALL (any identifier or
        # dotted path followed by `(`), never a hardcoded literal. Covers
        # `open(...)`, `os.getenv(...)`, `Path(...).read()` AND custom helpers
        # like `token = _bot_token()` (the 2026-07-27 false positive). A literal
        # secret is a quoted string or a bare token — it is never `identifier(...)`.
        "| grep -ivE '(token|password|secret|api.?key)\\s*[:=]\\s*[A-Za-z_][A-Za-z0-9_.]*\\(' "
        # Python f-string interpolation (e.g., X-Plex-Token={token}) — variable, not a value:
        "| grep -ivE '(token|password|secret|api.?key)=\\{[a-zA-Z_]+\\}' "
        # Language keyword RHS (`token: Optional[str] = None`) — a declaration
        # default, structurally never a hardcoded credential. POSIX bracket
        # gotcha (2026-08-18): backslash is NOT an escape inside a POSIX ERE
        # bracket expression, so the previous `[,;}\\)\\]]*` class was
        # terminated by the first `]` and required one delimiter — /usr/bin/grep
        # (BSD) never matched the bare `= None` line and the filter was dead in
        # production (it only worked under PCRE-style greps). A `]` must be
        # listed FIRST in the class instead. `:` included for `def f(x:
        # Optional[str] = None):` signature lines.
        "| grep -ivE '(token|password|secret|api.?key)[^=]*=\\s*(None|null|nil|true|false)[][:space:]),;}:]*$' "
        # Type-annotated declarations (`github_token: Optional[str] = ...`) —
        # an `Optional[` RHS is a type hint, never a literal secret value:
        "| grep -viE '(token|password|secret|api.?key)[a-z0-9_]*\\s*:\\s*Optional\\[' "
        # sed/awk redaction-or-rotation commands: the matched credential text is a
        # regex SEARCH pattern (a bracket character-class quantified with +/*, e.g.
        # api_key = \"[a-f0-9]+\") and the replacement is a shell $VAR — it can never
        # be a hardcoded literal secret. e.g. sed -E 's/api_key = \"[a-f0-9]+\"/.../'.
        "| grep -vE '\\b(sed|grep)\\b.*\\[[^]]+\\][+*]' "
    )
    # Value-scoped / context-scoped suppression. Runs in Python, not in the
    # grep chain, because the question "is the PLACEHOLDER word inside the
    # value or outside it?" cannot be asked of a whole line at all.
    cred_hits = [h for h in cred_hits if not _hist_cred_hit_suppressed(h)]

    # Cross-line variable-reference filter.
    #
    # A JS/TS object literal like `{ botToken: jerryTok }` matches the credential
    # regex, but the RHS is a VARIABLE — its value came from `process.env` on a
    # line the grep pipeline never sees, because every filter above is
    # single-line. That produced the 2026-08-13 `jerryTok` false positive.
    #
    # Rather than guess from the line alone (which risks hiding a real secret in
    # YAML, where an unquoted scalar IS the literal), ask a question a hardcoded
    # secret can never answer yes to: is this identifier ever DECLARED as a
    # variable anywhere in history? If yes, the hit is a reference. This cannot
    # create a false negative — a literal has no declaration.
    #
    # The extra history pass only runs when there are surviving hits.
    _ident_rhs = re.compile(
        # Trailing delimiters: the real history line ends `{ botToken: jerryTok });`
        # — brace, paren AND semicolon. The original `[,}\)]?` allowed at most ONE
        # and no semicolon, so the identifier was never extracted, the declaration
        # lookup never ran, and the false positive survived the "fix". Allow any
        # run of closing punctuation.
        r"(?:token|password|secret|api.?key)\s*[:=]\s*([A-Za-z_][A-Za-z0-9_]{2,})\s*[,;}\)\]]*\s*$",
        re.I,
    )
    _candidates = {m.group(1) for h in cred_hits if (m := _ident_rhs.search(h))}
    if _candidates:
        # Bytes-mode + errors="replace": run_cmd() decodes strictly, and this
        # repo's history contains binary blobs, so the text-mode call raised
        # UnicodeDecodeError inside run_cmd, silently returned "", the
        # `declared` set came back empty, and the whole cross-line filter was
        # dead in production (2026-08-18 jerryTok false positive F-f88a2a34).
        try:
            _hist_raw = subprocess.run(
                "git log --all -p --no-color", shell=True,
                capture_output=True, timeout=180,
            ).stdout or b""
        except Exception:
            _hist_raw = b""
        declared = set(re.findall(
            r"\b(?:const|let|var)\s+([A-Za-z_][A-Za-z0-9_]*)\s*=",
            _hist_raw.decode("utf-8", errors="replace"),
        ))
        if declared:
            cred_hits = [
                h for h in cred_hits
                if not ((m := _ident_rhs.search(h)) and m.group(1) in declared)
            ]

    # Drop hits where EVERY credential assignment on the line names an
    # environment variable that the tree really uses (see the three conditions
    # above _CRED_ASSIGNMENT). The confirmation grep only runs when there are
    # candidates left to confirm.
    _per_hit = {h: _env_name_candidates(h) for h in cred_hits}
    _wanted = {n for v in _per_hit.values() if v for n in v}
    if _wanted:
        _confirmed = _confirm_env_var_names(_wanted)
        cred_hits = [h for h in cred_hits
                     if not (_per_hit[h] and _per_hit[h] <= _confirmed)]

    # Filter accepted risks
    cred_hits = [h for h in cred_hits if not any(a in h for a in ACCEPTED_CRED_PATTERNS)]
    if cred_hits:
        for h in cred_hits[:5]:
            f.add(WARNING, f"Credential-like pattern in history: `{redact(h[:100])}`")
            cprint(C.YELLOW, f"  🟡 History: {redact(h[:100])}")
        # A SILENT TRUNCATION IS NOT A CLEAN RESULT. This loop has always shown
        # 5 and printed no total, so a real leak at position 6 was invisible and
        # permanent -- and the effect of any suppressor change here could not be
        # read off the board at all (measured 2026-09-17: 59 surviving hits, 5
        # shown).
        #
        # CONSOLE ONLY -- deliberately NOT f.add(). Measured through the real
        # scorer on 2026-09-17: a finding titled "Git-history credential scan:
        # <n> surviving hits" in this section scores contextual HIGH, because
        # the title does not start with risk_model.S3_NAME_ONLY_MARKER (so
        # compute_nature falls through to NATURE_BY_SECTION['s3_git_history'] =
        # VULN) and s3_git_history is in _PUBLIC_REPO_SECTIONS (so exposure is
        # external-unauth). Its condition is `> 5` against ~59 survivors, so it
        # could only clear by rewriting git history: a permanent, unactionable
        # HIGH row -- the exact board pollution this change exists to reduce,
        # and the same shape the domain-literal check below documents having
        # already fixed once. If a tracked ROW is ever wanted, classify it
        # first (an S3 hygiene marker beside S3_NAME_ONLY_MARKER in
        # runbooks/lib/risk_model.py, plus a cell in
        # runbooks/tests/test-risk-model-git-history-nature.py) -- do not just
        # add f.add() back.
        if len(cred_hits) > 5:
            cprint(C.YELLOW, f"  🟡 History: {len(cred_hits)} surviving hits, "
                             f"only 5 shown above (console only -- see comment)")
    else:
        cprint(C.GREEN, "  🟢 No plaintext credential patterns in history")

    # Domain literal in non-sops history
    if domain:
        # The file list MUST be expanded by the shell as arguments, not
        # interpolated as text. `git ls-files` output is NEWLINE separated, so
        # embedding it directly made every filename after the first its own
        # shell COMMAND — ~1000 "command not found"s, one of which blocks on
        # stdin until the 30s timeout kills the whole thing. The pickaxe then
        # produced no output, int("") raised, n fell back to 0, and the check
        # printed "Domain not in non-sops git history" on every run without
        # ever having searched. Command substitution splits on IFS into
        # ARGUMENTS, which is what was intended. Measured: ~3s, was timing out.
        # CUTOFF-SCOPED (2026-08-18). Two bugs, one fix.
        #
        # 1. The check counted the domain across ALL history, so it reported the
        #    SAME pre-redaction exposure on every single run — the one already
        #    on the risk register as AR-001/AR-016. It could never go green, and
        #    an already-accepted, already-immutable fact was re-litigated every
        #    cycle. Broadening AR-016 to match it (`Domain literal found in`)
        #    was rejected: that wildcard would also silence a FRESH plaintext
        #    domain committed tomorrow, i.e. it disables the detector to quiet
        #    the detector. Instead, scope the question to what is still
        #    ACTIONABLE: lines introduced AFTER the redaction commit
        #    `84b81004` ("chore(docs): redact literal domain to
        #    ${SECRET_DOMAIN} placeholder", 2026-05-09). Everything at or
        #    before it is the accepted, unrewritable past; everything after it
        #    is a new leak and must fire loudly and UNSUPPRESSED. Today this is
        #    0 and the check goes green honestly.
        #
        # 2. The message said "deleted lines". The pipeline greps `^+` — those
        #    are ADDED lines. The label had been inverted since it was written.
        #
        # The cutoff is applied BOTH topologically and by DATE, because
        # neither alone is correct here:
        #   * `--not 84b81004` alone leaks 7 hits from stale side branches
        #     (fix/redisinsight-*, renovate/*) that were cut from main BEFORE
        #     the redaction and so are not ancestors of it — pre-redaction
        #     content by date, unreachable-from-cutoff by topology.
        #   * `--since` alone would re-report the accepted past if an old
        #     branch were ever rebased forward.
        # Requiring both means only genuinely NEW content counts. The date is
        # read off the cutoff commit rather than hard-coded, so the two can
        # never drift apart.
        #
        # Known residual: `--since` filters on COMMITTER date, so a commit
        # forged with `GIT_COMMITTER_DATE` set before the cutoff evades the
        # date half (author-date backdating does not; orphan branches and tags
        # are both caught). Accepted: that is deliberate tampering, not an
        # accident shape, and anyone able to do it can rewrite the branch
        # outright — a date bound cannot defend against an author who controls
        # the dates.
        #
        # If the cutoff commit is absent (shallow clone / fresh mirror), fall
        # back to full history rather than silently reporting 0 — under-
        # reporting a domain leak is the one outcome worse than repeating it.
        _cutoff = "84b81004"
        _cutoff_date = run(f"git show -s --format=%cI {_cutoff} 2>/dev/null").strip()
        _have_cutoff = bool(_cutoff_date)
        _range = (f"--all --not {_cutoff} --since='{_cutoff_date}'"
                  if _have_cutoff else "--all")
        # Pathspec by PATTERN, not by `git ls-files`. The old command listed
        # files tracked in HEAD, so a domain leaked in one post-cutoff commit
        # and deleted in a follow-up was invisible to the check entirely —
        # precisely the exposure that matters most, since git history keeps it.
        # `:(exclude)` matches on path, so a deleted file is still searched.
        count = run(
            f"git log {_range} -p -S '{domain}' "
            f"-- . ':(exclude)*.sops.yaml' 2>/dev/null "
            f"| grep '^+.*{domain}' | grep -v 'sops\\|ENC\\[' | wc -l",
            timeout=120,
        ).strip()
        try:
            n = int(count)
        except ValueError:
            # Distinguish "searched, found none" from "never searched".
            DEGRADED.record(_scope(), "git history pickaxe (domain literal)",
                            "scan produced no count — domain-leak history check "
                            "did not run")
            n = -1
        _since = f"since `{_cutoff}`" if _have_cutoff else "in full history (cutoff commit missing)"
        if n > 0:
            f.add(WARNING, f"Domain literal added to non-sops history {_since}")
            cprint(C.YELLOW, f"  🟡 Domain added in {n} line(s) of non-sops git history {_since}")
        elif n == 0:
            cprint(C.GREEN, f"  🟢 Domain not added to non-sops git history {_since}")

    # Secret-named files ever committed outside .sops.yaml
    # This rule matches the FILENAME only -- it never reads content -- so a file
    # named after the thing it detects trips it on its own name. Three such
    # files exist and all are ours: the Layer-3 pre-commit credential guard, the
    # SOP documenting it, and — since 2026-09-20 — the regression test that pins
    # THIS rule's scope, whose own name necessarily contains the word it matches
    # (F-afd39842). Their `password: ...` lines are the guard's own
    # documented test vectors (`placeholder-XYZZY`, `CORRECT_HORSE_BATTERY`) in
    # comments and prose -- regex and examples, never a value.
    #
    # Excluded BY NAME rather than by a directory glob, for exactly the reason
    # the cred_hits scan above names its fixtures individually: a glob would
    # make a genuine plaintext credential committed anywhere under that path
    # permanently invisible purely by LOCATION. Two literal paths cannot grow
    # into a blind spot; `.githooks/*` could.
    #
    # Deliberately a code-level scope fix and NOT an accepted-risk entry: an AR
    # would suppress the symptom on a detector that is simply asking the wrong
    # question about these two files. Pinned both ways -- guard file excluded,
    # real secret-named files still reported -- in
    # runbooks/tests/test-s3-secret-named-file-scope.py.
    secret_files = run_lines(
        "git log --all --diff-filter=A --name-only --pretty=format: "
        "-- . ':(exclude).githooks/lib/password-guard.awk' "
        "      ':(exclude)docs/sops/pre-commit-secret-scan.md' "
        "      ':(exclude)runbooks/tests/test-s3-secret-named-file-scope.py' "
        "| grep -i 'secret\\|password\\|credential\\|private.key' "
        "| grep -v '\\.sops\\.yaml$' | sort -u"
    )
    # Filter accepted risks
    secret_files = [sf for sf in secret_files
                    if not any(sf.startswith(a) or sf == a for a in ACCEPTED_SECRET_FILES)]
    if secret_files:
        # Two rows, two tiers. A secret-named file whose committed content holds
        # credential-SHAPED material (value-scoped) is reported as CONTENT — a
        # title that does NOT carry S3_NAME_ONLY_MARKER, so risk_model scores it
        # VULN on a public repo. A file that only LOOKS secret by name keeps the
        # name-only row and its LOW tier, now honestly: its content was read.
        with_content = 0
        unjudged = 0
        for sf in secret_files:
            hits = secret_named_file_content_hits(sf)
            if hits:
                with_content += 1
                f.add(WARNING,
                      f"Secret-named file holds credential-shaped content in "
                      f"history: `{sf}` ({len(hits)} line(s))",
                      meta={"path": sf, "content_lines": len(hits),
                            "content_sample": [redact(h[:120]) for h in hits[:5]]})
                cprint(C.YELLOW, f"  🟡 Historical secret file WITH credential-shaped "
                                 f"content: {sf} ({len(hits)} line(s))")
                continue
            if hits is None:
                unjudged += 1
            f.add(WARNING, f"Secret-named file committed outside sops: `{sf}`")
            cprint(C.YELLOW, f"  🟡 Historical secret file (name only, content read "
                             f"{'NOT judged' if hits is None else 'clean'}): {sf}")
        cprint(C.CYAN, f"  · secret-named files: {len(secret_files)} by name, "
                       f"{with_content} with credential-shaped content, "
                       f"{unjudged} unjudged (git read failed)")
    else:
        cprint(C.GREEN, "  🟢 No plaintext secret filenames in history")

    return f.worst(), f, f.markdown()


_VER_CHECKER = None  # lazy-loaded VersionChecker (registry tag lookups)


# Head-of-line floating tags: a bare MAJOR (optionally `v`/`pg` prefixed, with
# optional distro/variant suffixes) or a bare codename. Conservative BY DESIGN —
# a false positive here would classify a genuinely-bumpable image as accepted and
# hide a real CVE, so major.minor and anything more specific must NOT match
# (17.10-bookworm, 18.4, 8.19.15, 0.5.1-alpha, v3.1.0-openvino all stay pinned).
_FLOATING_LINE_TAG_RE = re.compile(
    r'^(?:(?:v|pg)?\d{1,3}'
    r'|lts|bookworm|bullseye|trixie|alpine|jammy|noble|focal)'
    r'(?:-(?:alpine|slim|bookworm|bullseye|trixie|jammy|noble|focal|lts|openvino|cuda|debian\d*))*$',
    re.IGNORECASE,
)


# Build-variant suffixes: the part after the version that selects a build flavour
# rather than a newer version. Kept explicit (not a catch-all "any suffix") so a
# genuine pre-release like `0.5.1-alpha` or a patch like `1.2.3-r4` is never
# mistaken for a variant and silently accepted.
_IMAGE_VARIANT_SUFFIXES = {
    "openvino", "cuda", "rocm", "armnn", "rknn",
    "alpine", "slim", "bookworm", "bullseye", "trixie", "jammy", "noble", "focal",
    "ubuntu", "debian", "distroless",
}


def _is_digest_pinned(image_ref: str) -> bool:
    """True for `repo@sha256:...` with NO tag at all.

    There is genuinely no tag to compare, so the newer-tag lookup can only
    return "undetermined" — but that is a different situation from a registry
    error, and it has a different remedy: compare the CHART/appVersion that
    renders the image. Saying so turns a permanent vague critical into an
    actionable one (spegel sat in that state, while actually being current).
    """
    ref = image_ref.split("@")[0]
    return "@sha256:" in image_ref and ":" not in ref.rsplit("/", 1)[-1]


def _is_floating_line_tag(tag: str) -> bool:
    return bool(tag) and bool(_FLOATING_LINE_TAG_RE.match(str(tag)))


# Tag names upstream re-publishes in place. Content behind these can change with
# no manifest edit, so what Trivy scanned today is not necessarily what runs
# tomorrow.
_MUTABLE_TAG_NAMES = frozenset({
    "latest", "stable", "dev", "edge", "main", "master", "nightly", "rolling",
})


def _is_mutable_tag_ref(image_ref: str) -> bool:
    """True when upstream can swap this ref's content without a manifest edit.

    DELIBERATELY NOT check-all-versions' `is_rolling_tag()`. That regex answers
    "can I semver-compare this tag?", so it groups immutable git-sha tags
    (`sha-3b0ddc2`) and digest-suffixed refs (`latest@sha256:...`) together with
    `latest` — for its question both are equally "no". The question HERE is the
    opposite one: "can the bytes change under us?", for which a git-sha tag and a
    digest pin are the *most* immutable things in the inventory. Reusing
    is_rolling_tag() verbatim raised 5 false findings against genuinely-pinned
    images (the ghcr.io/nachtschatt3n/* `sha-*` CI builds, plus digest-pinned
    icloud-drive and music-assistant-skill). Keep the two notions separate.
    """
    if "@sha256:" in image_ref:
        return False  # digest-pinned → immutable whatever the tag says
    tag = image_ref.rpartition(":")[2]
    if not tag or "/" in tag:
        return False  # no tag at all (bare repo, or a registry:port host)
    if tag.lower() in _MUTABLE_TAG_NAMES:
        return True
    # Head-of-line tags (postgres:18, postgres:17-alpine, node:lts-alpine,
    # pgvector:pg16) are rebuilt in place by upstream — mutable by the same test.
    return _is_floating_line_tag(tag)


# "Already on the newest upstream tag" describes the remediation ROUTE (there is
# no tag to bump to), NOT the level of risk. For a handful of fixable CVEs,
# "wait for upstream's next rebuild" is a credible plan and AR-029 fairly covers
# it. Past some magnitude that stops being credible: the image is materially
# vulnerable right now, and the real options are a variant/base switch, a
# replacement, or a compensating control — a decision that belongs with a human
# rather than being absorbed into a warning-severity accepted risk.
# The value is operator policy, not a law of nature. It was calibrated against
# the live already-newest population so that it isolates genuine outliers
# without a false-positive wave; the per-image numbers behind that calibration
# are vulnerability detail and live on the sweep_findings records, not here
# (docs/sops/vulnerability-disclosure.md). Re-calibrate from a sweep, not from
# memory, and tighten it deliberately rather than drifting it.
_UNBUMPABLE_CRIT_ESCALATE = 50

# Our own applications' registry namespace. Images here are built and published
# by the operator's own app repos and are PRIVATE.
_PRIVATE_REGISTRY_PREFIX = "ghcr.io/nachtschatt3n/"


def _trivy_has_private_creds() -> bool:
    """Can trivy authenticate to our own registry on this run?

    This is the discriminator between a STEADY STATE and a TRANSITION for a
    private-image scan failure, and it is NOT a property of the registry — it
    is a property of the environment. `runbooks/sweep-run.py` passes a
    `gh auth token` through as TRIVY_USERNAME/TRIVY_PASSWORD, so under the
    orchestrated sweep these images ARE scannable and DO carry real findings.
    A failure then is a credential/registry blip that could be different next
    run, and its silence would auto-close those findings -> veto.

    Only with no credentials at all is the failure permanent-by-construction
    (a standalone run outside the orchestrator), and only then may it be
    reported as a finding without arming the veto. Getting this backwards in
    either direction is costly: veto-always disables auto-close for the whole
    security section forever, veto-never lets an expired token silently
    resolve every private image's open CVE findings at once.
    """
    # A SECRET is what authenticates: trivy needs TRIVY_PASSWORD (with the
    # username) or a bearer TRIVY_REGISTRY_TOKEN. A username with no secret
    # cannot authenticate, so ORing the username in would have called those
    # failures transient and armed the veto on an environment where the scan
    # can never succeed — the same permanent-condition mistake this function
    # exists to avoid, just one level up. sweep-run.py always sets both.
    return bool(os.environ.get("TRIVY_PASSWORD")
                or os.environ.get("TRIVY_REGISTRY_TOKEN"))


def _is_permanently_unscannable(img: str) -> bool:
    """True only for a private image on a run that holds no registry creds."""
    return img.startswith(_PRIVATE_REGISTRY_PREFIX) and not _trivy_has_private_creds()


def _private_images_at_risk(
    private: list[str], prior_findings: list[tuple[str, dict | None]]
) -> list[str]:
    """Which of `private` (unscannable, no creds) already have an open finding.

    Pure predicate, split out from the call site so it can be unit-tested
    without a database: see docs/sops/audit-script-correctness.md's own bias
    toward isolated, testable discriminators (`_is_transient()` etc).
    """
    return [
        img for img in private
        if any(finding_matches_component(component_key("image", img), title, meta)
               for title, meta in prior_findings)
    ]


def _open_findings_titles(dsn: str | None, section: str) -> list[tuple[str, dict | None]]:
    """(title, metadata) for every currently-open finding in `section`.

    Read-only, best-effort: a query failure returns [] rather than raising,
    because the only thing this feeds is a veto-narrowing decision, never a
    pass/fail verdict. An empty result under-vetoes (same fail-safe direction
    as `finding_matches_component()`'s own docstring), never over-vetoes.
    """
    if not dsn:
        return []
    try:
        import psycopg  # lazy: degrade if psycopg isn't available
    except ImportError:
        return []
    try:
        with psycopg.connect(dsn, connect_timeout=5) as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT title, metadata FROM sweep_findings "
                "WHERE section = %s AND status = 'open'",
                (section,),
            )
            return [(row[0], row[1]) for row in cur.fetchall()]
    except Exception:
        return []


# ---------------------------------------------------------------------------
# Kernel-header packages: header FILES, never executed code.
#
# `linux-libc-dev` (Debian/Ubuntu) and its friends ship ONLY /usr/include/linux
# — the userspace copy of the kernel UAPI headers. They exist in an image
# because something in the build needed them to COMPILE (node-gyp and other
# native addons pull them in), and nothing in the image ever RUNS them. The
# CVEs Trivy attaches to them are Linux KERNEL CVEs, and the kernel our
# containers execute against is the Talos node kernel, not the distro's.
# Ubuntu's 6.8 / Debian's 6.1 header package is a version string in a package
# DB, not an attack surface on this cluster.
#
# Counting them made every Ubuntu/Debian-based image look materially
# vulnerable and, worse, look FIXABLE — Trivy reports a FixedVersion because
# the distro publishes patched headers, so these landed in the crit_fix tally
# that drives the CRITICAL findings and the unbumpable-escalation threshold.
# They are also not fixable by the one remedy that tally implies: the packages
# are pinned identically in newer upstream builds of the same image, so a bump
# moves the count not at all (evidence: security_ref F-b885ec1b,
# 2026-08-18 — the same header version in the current tag and the newer beta).
#
# Scope discipline: this is an ALLOWLIST of header-only packages, matched
# against os-pkgs results only, and it is the ONLY package-level exclusion in
# this parser. It exists so a future header-only package (a distro renaming
# linux-libc-dev, a `linux-headers-*` split) can be added deliberately with the
# same justification — NOT as a general-purpose "noisy package" mute. Anything
# that ships executable code, a shared library, or a service belongs in the
# tally even when it is inconvenient. If you are tempted to add a package here,
# the test is: can code from this package ever execute in the container?
_KERNEL_HEADER_PKGS = frozenset({
    "linux-libc-dev",     # Debian / Ubuntu
    "kernel-headers",     # Alpine / RHEL / Fedora
    "linux-headers",      # Alpine meta-package
})
# Split-out per-flavour header packages (linux-headers-6.8.0-87, …).
_KERNEL_HEADER_PREFIXES = ("linux-headers-", "linux-libc-dev-", "kernel-headers-")


def _is_kernel_header_pkg(pkg_name: str, result_class: str) -> bool:
    """True for header-only OS packages whose CVEs describe the RUNNING kernel.

    Restricted to `os-pkgs` on purpose: a language-ecosystem package that
    happens to share the name is a different artifact and stays counted.
    """
    if result_class != "os-pkgs":
        return False
    name = (pkg_name or "").lower()
    return name in _KERNEL_HEADER_PKGS or name.startswith(_KERNEL_HEADER_PREFIXES)


# ---------------------------------------------------------------------------
# Go PSEUDO-VERSIONS: a version string that carries no comparable version.
#
# A Go binary built from a VCS checkout that carries no semver tag is stamped
# with a PSEUDO-VERSION — `v0.0.0-20260819003913-427fc80ed9ca`: a synthetic
# base (`v0.0.0`), the commit's UTC timestamp, and the commit hash. Trivy reads
# it out of the buildinfo and compares it against the advisory's FixedVersion
# with ordinary semver rules. `v0.0.0-…` sorts below every real release, so the
# comparison says "vulnerable" for EVERY advisory against that module,
# regardless of what the source actually contained.
#
# That is not a Trivy bug so much as an absence of information: the base
# `v0.0.0` is a placeholder, not a measurement. The defect is ours — we counted
# the result as `fixable`, which asserts two things we had not established
# (the code is vulnerable, and a bump fixes it) from a comparison that could
# not distinguish either way.
#
# Scoped by measurement rather than by the image that surfaced it: the whole
# scanned fleet was re-scanned raw and the affected set enumerated. It is not
# one image's quirk — any Go binary can carry a pseudo-version, for its own
# main module or for a dependency pinned at a commit rather than a release.
# Which images, in what shape, and how many findings each: security_ref
# F-9e1e421c (DB-only, docs/sops/vulnerability-disclosure.md).
#
# Three routes, tried in order, then an explicit unknown. Each route either
# ESTABLISHES a real comparison or declines; nothing is dropped on a hunch.
#
#   A. MAIN-MODULE IDENTITY (deterministic). When the pseudo-versioned module
#      IS the image's own program — the module path's leaf equals the image
#      repository's leaf — the real version is the one printed on the image:
#      `coredns/coredns:1.14.7` is coredns 1.14.7 no matter what the buildinfo
#      says. Compare the TAG against FixedVersion. This route can also come
#      back FIXABLE (tag genuinely older than the fix), which is the point: it
#      restores the comparison rather than suppressing it.
#
#   B. PSEUDO-vs-PSEUDO (deterministic). When FixedVersion is ITSELF a
#      pseudo-version (common for golang.org/x/* advisories fixed before the
#      module started tagging releases), the two embedded commit timestamps are
#      directly comparable. No inference.
#
#   C. BUILD-TIME vs ADVISORY-PUBLICATION (bounded inference). The commit
#      timestamp says when the source was written. An advisory that names a
#      FixedVersion was, at publication, describing a fix that existed. So a
#      build whose source postdates publication by a clear margin was cut from
#      a tree that already had the fix; one that predates publication by a
#      clear margin cannot have contained it. The margin absorbs the two ways
#      publication drifts from the fix commit (embargoed fixes land early;
#      advisories are sometimes amended with a FixedVersion later), and inside
#      the margin the route declines rather than guessing.
#
#   D. UNDETERMINABLE. Everything else. Counted and reported in its own bucket
#      with its own wording — never folded into `fixable` (which would repeat
#      the original false positive) and never into `nofix` (which would launder
#      an unknown into an accepted risk). Per docs/sops/audit-script-correctness.md:
#      a check that could not measure must say so.
_GO_PSEUDO_RE = re.compile(
    r"^v?\d+\.\d+\.\d+(?:-0)?-(?P<ts>\d{14})-(?P<rev>[0-9a-f]{12})$")

# Slack between an advisory's PublishedDate and the fix commit it names, in
# both directions. Route C only concludes OUTSIDE this window. 90 days is
# deliberately generous: the cost of being wrong is either a hidden real CVE
# or a fabricated one, and the cost of declining is a finding that says
# "undetermined" — which is the honest answer and still surfaces.
_PSEUDO_FIX_MARGIN_DAYS = 90


def _parse_go_pseudo_version(ver: str) -> datetime | None:
    """The commit timestamp inside a Go pseudo-version, or None if it isn't one."""
    m = _GO_PSEUDO_RE.match((ver or "").strip())
    if not m:
        return None
    try:
        return datetime.strptime(m.group("ts"), "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _semver_key(ver: str, *, require_dotted: bool = False) -> tuple[int, ...] | None:
    """Numeric release key for a plain version string, or None if it isn't one.

    Deliberately strict: a leading `v` is tolerated, a trailing pre-release or
    build suffix makes the string UNCOMPARABLE (returns None) rather than being
    silently truncated to its release part -- `1.14.0-rc1` is not `1.14.0`, and
    treating it as such is the same "assert what you did not measure" mistake
    one level down.

    `require_dotted` additionally rejects a SINGLE numeric component. Callers
    that read a version off an IMAGE TAG must set it: a bare-integer tag is
    ambiguous in a way that fails DANGEROUSLY. `postgres:18` is a head-of-line
    tag, not release 18.0.0, and a date tag like `:20260819` would parse as
    major version 20,260,819 and compare greater than every FixedVersion in
    existence -- silently clearing every finding on the image. There is no
    reading of a bare integer that is worth that, so it declines instead.
    """
    s = (ver or "").strip().lstrip("vV")
    if not s or not re.fullmatch(r"\d+(?:\.\d+)*", s):
        return None
    parts = tuple(int(p) for p in s.split("."))
    if require_dotted and len(parts) < 2:
        return None
    return parts


def _cmp_semver(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    """-1/0/1 comparing release tuples of possibly different length."""
    n = max(len(a), len(b))
    a = a + (0,) * (n - len(a))
    b = b + (0,) * (n - len(b))
    return (a > b) - (a < b)


def _is_calendar_major(n: int) -> bool:
    """Does this leading component read as a YEAR rather than a major version?

    CalVer and semver are different numbering universes and comparing across
    them is meaningless in a way that fails DANGEROUSLY in one direction: a
    `2026.08.19` tag parses as major 2,026 and compares greater than every
    semver FixedVersion in existence, clearing an image wholesale. Some
    projects genuinely version in CalVer (authentik's 2026.5.6), and there the
    advisory's FixedVersion is CalVer too -- so the test is not "is this
    CalVer?" but "are BOTH sides on the same scale?".
    """
    return 1990 <= n <= 2100


def _fix_bar(installed: tuple[int, ...],
             fixed_keys: list[tuple[int, ...]]) -> tuple[int, ...]:
    """Which FixedVersion must `installed` reach to be considered patched?

    Advisories routinely name a fix PER MAINTAINED BRANCH ("1.2.3, 2.0.1").
    Taking the lowest is wrong: a 2.0.0 build clears by beating the 1.x fix
    while its own branch's fix (2.0.1) is still ahead of it. The bar is the
    lowest fix on the INSTALLED version's own major line; only when the
    advisory names no fix on that line does the highest apply (a build above
    every branch is genuinely past them all).
    """
    same = [k for k in fixed_keys if k[0] == installed[0]]
    pool = same if same else fixed_keys
    best = pool[0]
    for k in pool[1:]:
        if (_cmp_semver(k, best) < 0) if same else (_cmp_semver(k, best) > 0):
            best = k
    return best


def _repo_path(image_ref: str) -> str:
    """An image reference's repository path, without tag or digest, lowercased."""
    ref = (image_ref or "").split("@")[0]
    # Strip the tag, but not a registry port (`host:5000/repo`).
    head, _, tail = ref.rpartition(":")
    if head and "/" not in tail:
        ref = head
    return ref.rstrip("/").lower()


def _image_tag(image_ref: str) -> str:
    """The tag of an image reference, or "" for a bare/digest-only reference."""
    ref = (image_ref or "").split("@")[0]
    head, sep, tail = ref.rpartition(":")
    if not sep or not head or "/" in tail:
        return ""
    return tail


def _module_tail(pkg_name: str) -> tuple[str, ...]:
    """Last up-to-two path elements of a Go module path, /vN suffix removed."""
    parts = [p for p in (pkg_name or "").lower().split("/") if p]
    if len(parts) > 1 and re.fullmatch(r"v[2-9]\d*", parts[-1]):
        parts.pop()
    return tuple(parts[-2:])


def _is_same_program(pkg_name: str, image_ref: str) -> bool:
    """Is this Go module the image's OWN program, rather than a dependency?

    Matched on OWNER + NAME, not name alone. Leaf-only matching is far too
    loose for Go: `cli`, `agent`, `operator`, `controller`, `exporter` and
    `kubelet` are all common module leaves AND common image names, so
    `github.com/urfave/cli` would have been treated as the program of
    `ghcr.io/org/cli:3.5.0` and handed that image's tag as its version --
    clearing a real dependency finding on a coincidence of naming.
    """
    mod = _module_tail(pkg_name)
    repo = tuple(p for p in _repo_path(image_ref).split("/") if p)[-2:]
    if not mod or not repo or mod[-1] != repo[-1]:
        return False
    # Both sides carry an owner segment -> it must agree too.
    if len(mod) > 1 and len(repo) > 1:
        return mod[-2] == repo[-2]
    return True


def _parse_trivy_date(s: str | None) -> datetime | None:
    if not s:
        return None
    t = s.strip().replace("Z", "+00:00")
    try:
        d = datetime.fromisoformat(t)
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def classify_pseudo_version(vuln: dict, result_class: str, artifact_name: str) -> str | None:
    """Re-decide a finding whose InstalledVersion is a Go pseudo-version.

    Returns:
      None            -- not this case; the caller's normal rules apply.
      "fixable"       -- a real comparison was established and the installed
                         code IS older than the fix.
      "fixed"         -- a real comparison was established and the installed
                         code already POSTDATES the fix. Not a finding.
      "undetermined"  -- could not establish either. Reported as undetermined.

    Only ever consulted for findings Trivy already called fixable (non-empty
    FixedVersion); the no-upstream-fix class is untouched.
    """
    if result_class != "lang-pkgs":
        return None
    built_at = _parse_go_pseudo_version(vuln.get("InstalledVersion", ""))
    if built_at is None:
        return None  # a real version string -- Trivy's comparison stands

    fixed_raw = (vuln.get("FixedVersion") or "").strip()
    # Trivy sometimes lists several fix targets ("1.2.3, 2.0.1"); the LOWEST is
    # the earliest release carrying the fix, which is the bar to clear.
    fixed_parts = [p.strip() for p in re.split(r"[,\s]+", fixed_raw) if p.strip()]

    # -- Route A: the pseudo-versioned module is the image's own program. -----
    # Trivy marks the main module with Relationship=root where it emits the
    # field. Honour it when present (authoritative) and fall back to the
    # owner+name match when absent, as it is on this scanner's output today.
    rel = vuln.get("Relationship")
    if (rel in (None, "", "root")) and _is_same_program(vuln.get("PkgName", ""), artifact_name):
        tag_key = _semver_key(_image_tag(artifact_name), require_dotted=True)
        fixed_keys = [k for k in (_semver_key(p) for p in fixed_parts) if k]
        # Both sides must be on the same numbering scale (see
        # _is_calendar_major); a CalVer tag against semver fixes is not a
        # comparison, and it fails by clearing everything.
        scales_agree = bool(tag_key) and bool(fixed_keys) and (
            _is_calendar_major(tag_key[0])
            == any(_is_calendar_major(k[0]) for k in fixed_keys))
        if tag_key and fixed_keys and scales_agree:
            bar = _fix_bar(tag_key, fixed_keys)
            return "fixed" if _cmp_semver(tag_key, bar) >= 0 else "fixable"

    # -- Route B: FixedVersion is itself a pseudo-version -> compare commits. -
    # The HIGHEST fix commit is the bar, not the lowest: a multi-value
    # FixedVersion names one fix per maintained branch, and we cannot tell
    # which branch this build sits on from a timestamp alone. Taking the max
    # errs toward keeping the finding, which is the safe direction.
    fixed_stamps = [d for d in (_parse_go_pseudo_version(p) for p in fixed_parts) if d]
    if fixed_stamps:
        return "fixed" if built_at >= max(fixed_stamps) else "fixable"

    # -- Route C: build time vs advisory publication, outside the margin. -----
    published = _parse_trivy_date(vuln.get("PublishedDate"))
    if published:
        margin = timedelta(days=_PSEUDO_FIX_MARGIN_DAYS)
        if built_at >= published + margin:
            return "fixed"
        if built_at <= published - margin:
            return "fixable"

    # -- Route D ------------------------------------------------------------
    return "undetermined"


# Version of the TALLY LOGIC below (not of the cache file format). It is
# written into the Trivy cache and compared on load: a cache produced by a
# different tally version is DISCARDED, not served.
#
# Why: on 2026-08-18 the kernel-header exclusion (abb12fda) changed what
# counts as a fixable CRITICAL, but the cache written at 00:37 kept serving
# pre-fix numbers — a logic fix would have taken up to 24h (the TTL) to become
# visible, and the audit would have reported the old numbers as current the
# whole time. Renaming the cache FILE on every logic change (…-v3 → -v4) was
# the previous workaround; it only works when someone remembers.
#
# BUMP THIS whenever tally_trivy_report() or the fix/no-fix classification it
# feeds changes in a way that alters the numbers.
_TRIVY_TALLY_VERSION = 4  # 4 = branch-aware fix bar, owner+name main-module match,
                         #     CalVer/semver scale guard, bare-integer tag guard
                         # 3 = Go pseudo-versions re-classified (fixed / fixable /
                         #     undetermined) instead of always-fixable
                         # 2 = kernel-header packages excluded from fixable tallies


def tally_trivy_report(report: dict) -> dict | None:
    """Reduce a Trivy JSON report to the CRITICAL/HIGH counts the sweep acts on.

    Split by fix-availability. A CVE with a non-empty FixedVersion has an
    upstream fix -> actionable (update the image). One with no FixedVersion
    (Status affected/will_not_fix/fix_deferred/end_of_life) cannot be patched
    until upstream ships -- that's the AR-029 accepted class. Severity does NOT
    decide acceptance; fix-availability does.

    A THIRD bucket exists because fix-availability is not always decidable:
    when the installed version is a Go pseudo-version, Trivy's comparison is
    meaningless (see classify_pseudo_version) and the finding lands in
    crit_undet/high_undet -- surfaced under its own wording, never counted as
    fixable and never laundered into the accepted no-fix class.

    Returns None when the image has nothing in any bucket. Module-level (not
    nested in the scan worker) so the counting rules are unit-testable against
    a saved report -- see runbooks/tests/test-trivy-tally.py.
    """
    cf = cn = hf = hn = 0  # crit-fixable, crit-nofix, high-fixable, high-nofix
    cu = hu = 0                # crit/high UNDETERMINED (see classify_pseudo_version)
    fix_ids: list[str] = []    # ALL fixable CRITICAL/HIGH CVE IDs (deduped)
    nofix_ids: list[str] = []  # ALL no-upstream-fix CRITICAL/HIGH CVE IDs
    undet_ids: list[str] = []  # CRITICAL/HIGH whose fix-status could NOT be decided
    artifact = report.get("ArtifactName", "") or ""
    for tgt in report.get("Results", []) or []:
        tgt_class = tgt.get("Class", "")
        for v in tgt.get("Vulnerabilities", []) or []:
            sev = v.get("Severity", "")
            fixable = bool(v.get("FixedVersion"))
            vid = v.get("VulnerabilityID")
            # Kernel-header packages carry kernel CVEs against a kernel this
            # image never executes (see _is_kernel_header_pkg). Drop them from
            # the FIXABLE tallies only: those are what raise CRITICAL/WARNING
            # findings and feed _UNBUMPABLE_CRIT_ESCALATE, and "bump the image"
            # is not a real remedy for them. The no-fix tallies are untouched --
            # they only ever render as AR-029 accepted-risk context, so this
            # change stays narrow and auditable.
            if fixable and _is_kernel_header_pkg(v.get("PkgName", ""), tgt_class):
                continue
            # Go pseudo-versions: Trivy's "fixable" here rests on comparing a
            # `v0.0.0-<ts>-<rev>` placeholder against a real release, which is
            # arithmetic without meaning. Re-decide it (or admit we cannot) --
            # see classify_pseudo_version. Only the fixable side is revisited;
            # a no-upstream-fix finding never depended on the comparison.
            undetermined = False
            if fixable:
                verdict = classify_pseudo_version(v, tgt_class, artifact)
                if verdict == "fixed":
                    continue                 # established: the fix is present
                if verdict == "undetermined":
                    undetermined = True      # neither established -- own bucket
                # "fixable" and None both fall through to the normal tally
            if sev == "CRITICAL":
                if undetermined:
                    cu += 1
                else:
                    cf, cn = (cf + 1, cn) if fixable else (cf, cn + 1)
            elif sev == "HIGH":
                if undetermined:
                    hu += 1
                else:
                    hf, hn = (hf + 1, hn) if fixable else (hf, hn + 1)
            else:
                continue
            # Capture the FULL CVE-ID list (deduped), not just a 5-id sample.
            # These ride on sweep_findings.metadata.cve_ids (DB-only, per
            # disclosure policy) so KEV can assess every CVE finding -- the
            # Phase-1 gap where 122/199 scored exploited=UNKNOWN was purely
            # missing IDs, not missing risk.
            if vid:
                bucket = (undet_ids if undetermined
                          else (fix_ids if fixable else nofix_ids))
                if vid not in bucket:
                    bucket.append(vid)
    if not (cf or cn or hf or hn or cu or hu):
        return None
    return {"crit_fix": cf, "crit_nofix": cn,
            "high_fix": hf, "high_nofix": hn,
            "crit_undet": cu, "high_undet": hu,
            "fix_sample": fix_ids[:5], "nofix_sample": nofix_ids[:5],
            "undet_sample": undet_ids[:5],
            "fix_ids": fix_ids, "nofix_ids": nofix_ids, "undet_ids": undet_ids}


def load_trivy_cache(path: Path, ttl_sec: int, now: float | None = None) -> tuple[dict | None, float | None]:
    """Load the Trivy result cache, or (None, None) if it must not be served.

    Returns (cache_dict, created_at). Three independent reasons to discard:

    1. **Tally version mismatch** — the numbers in the cache were computed by
       different logic than this run would compute. Serving them reports stale
       arithmetic as current (see `_TRIVY_TALLY_VERSION`). A cache with no
       `parser_version` key at all predates the mechanism and is discarded.
    2. **Age** beyond the TTL.
    3. **Unreadable / unparsable.**

    Age is measured from the `created_at` INSIDE the file, not the file mtime,
    because a top-up rewrites the file: keying off mtime would let a cache that
    is topped up daily push its own expiry out forever, so the images scanned
    on day 0 would never be re-scanned.
    """
    now = time.time() if now is None else now
    if not path.exists():
        return None, None
    try:
        raw = json.loads(path.read_text())
    except Exception:
        return None, None
    if not isinstance(raw, dict):
        return None, None
    if raw.get("parser_version") != _TRIVY_TALLY_VERSION:
        return None, None
    try:
        created = float(raw.get("created_at") or path.stat().st_mtime)
    except Exception:
        return None, None
    if now - created >= ttl_sec:
        return None, None
    return raw, created


def collect_trivy_results(scan_targets: list[str], cached: dict | None, scan_fn,
                          retry_failed=None) -> tuple[dict, list, set, list]:
    """Merge cached Trivy results with a TOP-UP scan of everything they miss.

    Returns `(results, failed, scanned_ok, topped_up)`.

    The defect this fixes (F-8cdf8719): a cache hit used to short-circuit the
    scan ENTIRELY. Images that started running after the cache was written were
    therefore never scanned, yet the section reported its numbers as current —
    and the cache's own image set silently defined "coverage". Every image the
    fleet bumped during the day fell into that hole.

    So the cache is now a per-image memo, not a per-run switch: whatever it
    covers is reused (that is the whole performance benefit; for a pinned ref
    that is exact, and for a floating tag it is the same TTL-bounded staleness
    the cache always had — which s4 reports separately as a posture-unknowable
    finding), and everything else is scanned now.

    `scanned_ok` is the set of images with a real verdict — INCLUDING the clean
    ones. It cannot be derived from `results`, which only holds images that had
    CVEs; conflating "no entry" with "not scanned" would re-scan every clean
    image on every run, and conflating it the other way would call an unscanned
    image clean.

    `retry_failed(img)` decides whether a cached scan FAILURE is worth another
    attempt. Transient failures (a trivy timeout) should be retried — otherwise
    one blip keeps the coverage-gap finding and its veto armed for the full
    TTL. Permanently-unscannable images (our own private registry, which the
    sweep holds no pull credentials for by policy) should not: the retry cannot
    succeed and only costs wall-clock.
    """
    retry_failed = retry_failed or (lambda img: True)
    if cached is None:
        results, failed = scan_fn(scan_targets)
        return results, failed, set(scan_targets) - set(failed), list(scan_targets)

    results: dict = dict(cached.get("results") or {})
    cached_failed: list[str] = list(cached.get("failed") or [])
    # Fallback for a cache written before `scanned` existed: assume only the
    # images WITH findings were covered. Pessimistic on purpose — it re-scans
    # the clean ones once rather than claiming coverage it cannot prove.
    _scanned = cached.get("scanned")
    scanned_ok: set = set(results.keys() if _scanned is None else _scanned)

    keep_failed = [i for i in cached_failed if not retry_failed(i)]
    covered = scanned_ok | set(keep_failed)
    topup = [i for i in scan_targets if i not in covered]

    failed = list(keep_failed)
    if topup:
        new_results, new_failed = scan_fn(topup)
        # A re-scanned image's fresh verdict supersedes its cached one —
        # including "clean now", which is expressed by ABSENCE from new_results.
        for img in topup:
            results.pop(img, None)
        results.update(new_results)
        scanned_ok |= set(topup) - set(new_failed)
        failed += [i for i in new_failed if i not in failed]
    return results, failed, scanned_ok, topup


def _newer_upstream_tag_lookup(image_ref: str):
    """Is there a newer upstream image TAG than the one we run?

    Returns True  → a newer tag exists → a fixable CVE is actionable by a bump.
            False → we're already on the newest tag, OR a floating tag
                    (latest/main/git-sha) whose fix would require an upstream
                    REBUILD — which we don't do (we consume upstream images).
            None  → undeterminable (registry error / no tag). Caller must fail
                    toward SURFACING (never hide a critical on a lookup error).

    This is the "we don't rebuild, we run source tags" refinement: a CVE Trivy
    calls "fixable" (a patched package exists in some base repo) is only
    actionable for us if the vendor has published a newer image tag carrying it.
    """
    global _VER_CHECKER
    try:
        if _VER_CHECKER is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "check_all_versions", SCRIPT_DIR / "check-all-versions.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _VER_CHECKER = mod.VersionChecker(
                str(SCRIPT_DIR.parent),
                github_token=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN"))
        vc = _VER_CHECKER
        repo, _, tag = image_ref.split("@")[0].rpartition(":")
        if not repo or not tag:
            return None
        # NAMED floating tag (latest/main/edge/…, digest-pinned or not): compare
        # the image we run against upstream's newest semver RELEASE before
        # concluding "already newest" (F-b2c35615). The old exit compared the
        # floating tag with itself, so a digest-pinned `main` read as "already
        # newest" while three newer upstream releases had shipped.
        #   behind-release -> True  (a release tag to move to exists)
        #   unverified     -> None  (release exists, comparison failed: surface)
        #   at-release / ahead-of-release / no-release -> fall through to the
        #   old answer (False: as current as the tag allows).
        _assess = getattr(vc, "assess_floating_tag", None)
        if _assess is not None:
            _digest = image_ref.split("@", 1)[1] if "@" in image_ref else ""
            fa = _assess(repo, f"{tag}@{_digest}" if _digest else tag)
            if fa and fa.get("state") == "behind-release":
                return True
            if fa and fa.get("state") == "unverified":
                return None
        if vc.is_rolling_tag(tag):
            return False  # latest/main/sha — as current as the tag allows
        if _is_floating_line_tag(tag):
            # Head-of-line tag (postgres:18, postgres:17-alpine, node:lts-alpine,
            # pgvector:pg16, node:22-bookworm). Upstream continuously rebuilds
            # these, and Trivy scans the CURRENT registry content — so a fixable
            # CVE here means upstream has NOT rebuilt yet. There is no newer tag
            # to move to; the only "newer" thing is the next MAJOR line, which is
            # a deliberate upgrade decision, not a CVE remediation. Same
            # remediation shape as a rolling tag: needs an upstream rebuild.
            #
            # Deliberately NOT added to is_rolling_tag(): that would make
            # check-all-versions skip these images as "no semver to compare",
            # losing the legitimate "postgres 17 -> 18 available" signal. The two
            # questions differ — "can I semver-compare this?" vs "can a newer tag
            # fix this CVE?".
            return False
        latest = vc.get_latest_image_tag(repo, tag)
        if not latest:
            return None  # can't determine → surface (security-safe)
        if vc.tags_are_equal(latest, tag):
            return False
        # Variant-suffixed tags must be compared WITHIN their own variant line.
        # `immich-machine-learning:v3.1.0-openvino` resolves latest -> `v3.1.0`,
        # which is not string-equal, so this used to report "newer tag available"
        # even though v3.1.0 IS the current release and no newer -openvino tag
        # exists. (immich-server:v3.1.0 was classified correctly, which is what
        # made the pair look inconsistent.) If the resolved latest equals our tag
        # with its build-variant suffix stripped, we are already current for that
        # variant; a fix needs an upstream rebuild, i.e. the AR-029 shape.
        base, sep, variant = tag.partition("-")
        if sep and variant.lower() in _IMAGE_VARIANT_SUFFIXES and vc.tags_are_equal(latest, base):
            return False
        # CHANNEL awareness (F-5271b4e2, 2026-09-15). A semver-newer tag is not a
        # bump we can make when it lives on a pre-release channel the policy
        # holds: n8n publishes its beta on the next MINOR line with a bare
        # semver tag (2.39.x while npm dist-tag `stable` == `latest` == 2.38.7,
        # the deployed tag), so this returned True and the CVE finding said
        # "bump the image" to a version the `*n8n*` `max: patch` rule will
        # never admit — an AR-029 case mislabelled as actionable. Only asked for
        # components whose deny rule carries a `max:` (the channel-sensitive
        # ones); proof comes from coverage.py's stable_channel_version, which
        # cross-checks the channel tag's version label against a digest and
        # never infers from version ordering.
        if _stable_channel_pins_current(repo, tag, vc):
            return False
        # PRE-RELEASE awareness (F-dc0e1a09, 2026-09-21). The two branches above
        # already answer "there is nothing to move to" for rolling and
        # floating-line tags; a pre-release head is the third case and had none.
        # Live instance (security_ref: F-dc0e1a09): the newest tag above the
        # pinned `valkey/valkey:9.1.2` is the 9.2 line, where `9.2` is
        # digest-identical to `9.2.0-rc1` and no GA 9.2.x is published. The
        # row therefore read "newer upstream tag available, bump the image"
        # and pointed the reader at a release candidate, which is how one
        # reached production unattended on 2026-09-21 (reverted in 397af0ff).
        if _latest_is_prerelease(repo, latest):
            # A pre-release HEAD says nothing about the GA tags BELOW it
            # (F-910a4a4b, 2026-09-25). This used to `return False` here, i.e.
            # "no bump exists", and the row was absorbed into AR-029. Live:
            # n8nio/n8n:2.38.7 resolved latest -> 2.41.3, digest-identical to
            # `beta`, so the branch fired — while `stable` pointed at a GA
            # 2.40.7 two minors above the deployed tag. The valkey case this
            # branch was written for (9.1.2 -> 9.2 == 9.2.0-rc1, no GA 9.2.x)
            # is the special case where NO GA tag sits between; that has to be
            # MEASURED, not inferred from the head being a pre-release.
            return _ga_tag_above(repo, tag, vc)
        return True
    except Exception:
        return None


def _degradation_marks(vc):
    """Snapshot of the version checker's coverage-gap log, or None."""
    d = getattr(vc, "degraded", None)
    if d is None:
        return None
    try:
        return (tuple(d.reasons), tuple(sorted(d.uncovered)))
    except Exception:
        return None


def _newer_upstream_tag_exists(image_ref: str):
    """Tri-state newer-tag verdict that can NEVER fail open into "accepted".

    Wraps `_newer_upstream_tag_lookup`. A False from it is the one answer that
    routes a fixable CVE into the AR-029 accepted class, so a False is only
    believed when the registry lookups that produced it completed cleanly. If
    the version checker recorded ANY coverage gap during this lookup (a 429,
    a 5xx, a truncated Docker Hub window — `_dockerhub_tags` returns a PARTIAL
    push-ordered list on a later-page failure, whose highest tag can equal the
    one we run), the False is demoted to None: undetermined, surfaced, never
    accepted (F-910a4a4b). True and None pass through untouched — they already
    surface.
    """
    before = _degradation_marks(_VER_CHECKER)
    verdict = _newer_upstream_tag_lookup(image_ref)
    if image_ref.startswith(_PRIVATE_REGISTRY_PREFIX) and verdict is not True:
        # OUR OWN image (F-3355f834): we ARE upstream, so "is there a newer
        # upstream tag to wait for?" has a definite answer — no, the remedy is
        # a rebuild in the app's own repo. None here parked 15 self-built images
        # in the "newer-tag lookup UNDETERMINED" bucket, because their tags are
        # timestamp/branch/pre-release shaped (`production-20260818133740`,
        # `master-ae96ef4`, `0.5.4-alpha`) and never semver-compare. False routes
        # them to the caller's SELF-BUILT/REBUILD branch — never to AR-029,
        # which that branch refuses for this prefix — so the fail-closed rule
        # below (a False must not open an acceptance) is not weakened.
        # A True (a newer semver tag of ours exists) still reads "bump".
        return False
    if verdict is False:
        after = _degradation_marks(_VER_CHECKER)
        if before is None and after is not None:
            # Checker was created by this call: any gap at all is this image's.
            if after[0] or after[1]:
                return None
        elif before is not None and after != before:
            return None
    return verdict


def _ga_tag_above(repo: str, tag: str, vc):
    """Does a GA (non-pre-release) tag newer than `tag` exist? True/False/None.

    Asked only once the newest upstream tag has been shown to be a
    pre-release. Two oracles, in order:

      1. upstream's STABLE channel (coverage.stable_channel_version: the
         `stable`/`latest` tag's version label, digest-confirmed). Plain-version
         tags only — a channel pointer names the plain line, not a variant.
         Newer than ours -> True; equal to ours -> False (proved newest GA).
      2. Docker Hub's recent-tags page: any plain-version tag (same variant
         suffix as ours) above ours that carries no pre-release marker and is
         not digest-identical to a pre-release tag -> True. A page that was
         read and holds none -> False, the valkey shape.

    Anything else is None — UNDETERMINED, which the caller surfaces. It must
    never fall back to False: False is "accept under AR-029", and an accept
    has to be earned by a measurement, not by an oracle being unavailable.
    """
    cov = _cov()
    cur = cov._ver_tuple(tag)
    if not cur:
        return None
    base, sep, suffix = str(tag).partition("-")
    plain = not sep and bool(cov._PLAIN_VERSION.match(str(tag)))

    if plain:
        try:
            ver, _why = cov.stable_channel_version(repo)
        except Exception:
            ver = None
        sv = cov._ver_tuple(ver) if ver else None
        if sv:
            if sv > cur:
                return True
            if vc.tags_are_equal(str(ver), tag):
                return False
            # stable BELOW the tag we run (we are on a pre-release line
            # ourselves, or the label is stale) — no conclusion; fall through.

    try:
        digests = cov._dockerhub_tag_digests(repo)
    except Exception:
        digests = None
    if not digests:
        return None
    pre_digests = {dg for name, dg in digests.items()
                   if cov._PRERELEASE_TAG.search(name)}
    for name, dg in digests.items():
        nb, nsep, nsuf = name.partition("-")
        if (nsep, nsuf.lower()) != (sep, suffix.lower()):
            continue
        if not cov._PLAIN_VERSION.match(nb) or cov._PRERELEASE_TAG.search(name):
            continue
        if dg in pre_digests:
            continue
        nv = cov._ver_tuple(nb)
        if nv and nv > cur:
            return True
    return False


_COV_MOD = None


def _stable_channel_pins_current(repo: str, tag: str, vc) -> bool:
    """True when upstream's STABLE-channel pointer resolves to the tag we run.

    Restricted to images a `max:` deny rule matches (auto-update-policy.yaml);
    for everything else the answer is False and the caller's semver logic
    stands. Any failure is False — this can only ever turn "bump available"
    into "already newest", so it must never do that on a guess.
    """
    global _COV_MOD
    try:
        if _COV_MOD is None:
            import importlib.util
            spec = importlib.util.spec_from_file_location(
                "cberg_coverage", SCRIPT_DIR / "coverage.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            _COV_MOD = mod
        cov = _COV_MOD
        rule = cov.deny_rule_for(cov.load_policy(), repo, "minor")
        if not rule or rule.get("max") not in cov.RANK:
            return False
        ver, _why = cov.stable_channel_version(repo)
        return bool(ver) and bool(vc.tags_are_equal(str(ver), tag))
    except Exception:
        return False


def _cov():
    """coverage.py as a module, loaded once — shared registry/channel helpers.

    Same `_COV_MOD` global `_stable_channel_pins_current` populates, so the two
    callers can never end up with two copies of that module.
    """
    global _COV_MOD
    if _COV_MOD is None:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "cberg_coverage", SCRIPT_DIR / "coverage.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _COV_MOD = mod
    return _COV_MOD


def _latest_is_prerelease(repo: str, latest: str) -> bool:
    """True when the NEWEST upstream tag is a pre-release, so no GA bump exists.

    The third "there is nothing to move to" branch, beside `is_rolling_tag()`
    and `_is_floating_line_tag()`. Without it a fixable CVE is rated
    actionable-by-bump while the only bump available is a release candidate, and
    the prescribed remediation points AT that candidate. We consume
    upstream images and never rebuild, so with no GA newer tag there is no
    action available and the row belongs in the AR-029 already-newest branch.
    A True here does NOT by itself establish "no GA newer tag" — a GA release
    can sit between our tag and the pre-release head (n8n, F-910a4a4b); the
    caller settles that with `_ga_tag_above()`.

    TWO SHAPES, because the tag STRING is not sufficient on its own:
      * an explicit marker in the name — `2.40.0-beta`, `1.14.0-rc1`;
      * a GA-LOOKING name that is byte-identical to a pre-release sibling.
        Measured 2026-09-21: `valkey/valkey:9.2` and `:9.2.0-rc1` share one
        digest (pushed 1.7s apart) and no GA 9.2.x is published at all, while
        `_PRERELEASE_TAG.search("9.2")` is False. Only the digest comparison
        sees that case, which is the whole reason this asks two questions.

    Asks about `latest`, the RESOLVED newest tag — never about the tag we run.

    FAILS TOWARD SURFACING. Any error returns False, exactly as
    `_stable_channel_pins_current` does and for the same reason: this can only
    ever turn "bump available" into "already newest", so it must never do that
    on a guess. A registry hiccup leaves the CVE visible.
    """
    if not latest:
        return False
    try:
        cov = _cov()
        if cov._PRERELEASE_TAG.search(str(latest)):
            return True
        twin, _ev = cov._prerelease_digest_twin(repo, str(latest))
        return bool(twin)
    except Exception:
        return False


# Components whose Helm CHART version is published in LOCKSTEP with the app
# version, so the Chart cell is a valid stand-in when the App cell is empty.
# This is an explicit per-component opt-in, never a blanket fallback: for most
# charts the two are unrelated (app-template 5.1.0 says nothing about the app
# inside it), and guessing there would feed OSV a version from the wrong
# software. Verify BOTH axes before adding a name here — the chart version and
# every image the chart runs must carry the same version string.
#   cert-manager: chart v1.21.1 runs controller/cainjector/webhook all at
#   v1.21.1 (verified against the live cluster 2026-08-19).
_CHART_VERSION_IS_APP_VERSION = {"cert-manager"}


def _parse_version_snapshot(content: str) -> tuple[list[tuple[str, str]], list[str]]:
    """Extract (deployment, app_version) from version-check-current.md.

    The table is `| Deployment | Namespace | Chart | Image | App | Complexity |`.
    The previous regex took the first two BACKTICKED cells, which are
    Deployment and **Namespace** — so it sent `version: "ai"` / `"databases"`
    to OSV. OSV does not reject an unparseable version; it falls back to
    returning EVERY vulnerability for the package, so one component came back
    with 233 CVEs regardless of the version actually deployed. Column position,
    not backtick position, is what identifies the version.

    `App` is the application version (the Chart column is the Helm chart, e.g.
    app-template 5.1.0, which is not the software under test). Rows whose App
    cell is not a comparable version — `-`, `latest`, `git-<sha>`, a bare
    digest — are dropped: OSV cannot match them, and guessing is worse than
    not checking. Returns (rows, dropped_names) — the caller MUST account for
    the dropped set, or a component with a verified mapping but no comparable
    version (cert-manager, whose App cell is `-`) lands in neither the checked
    list nor the unmapped list and is silently folded into a green.
    """
    out: list[tuple[str, str]] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for line in content.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.split("|")]
        if len(cells) < 7:
            continue
        name = cells[1].strip("` ")
        app = cells[5]
        if not name or name in seen or name == "Deployment":
            continue
        # Strip decoration, digest pins and build variants.
        app = app.split("@")[0].split()[0] if app.split() else ""
        app = re.sub(r'[-_](alpine|bookworm|bullseye|jammy|focal|slim|rootless).*',
                     '', app).lstrip("v")
        if not re.fullmatch(r'\d+(\.\d+)*', app):
            # Before dropping, allow the Chart cell for the few components whose
            # chart and app versions move together. Without this, cert-manager --
            # which HAS a verified OSV mapping -- is dropped for an empty App cell
            # and silently never checked, the exact trap this function's docstring
            # warns about.
            chart_ver = ""
            if name in _CHART_VERSION_IS_APP_VERSION:
                raw = cells[3]
                chart_ver = raw.split("@")[0].split()[0] if raw.split() else ""
                chart_ver = re.sub(
                    r'[-_](alpine|bookworm|bullseye|jammy|focal|slim|rootless).*',
                    '', chart_ver).lstrip("v")
            if re.fullmatch(r'\d+(\.\d+)*', chart_ver):
                seen.add(name)
                out.append((name, chart_ver))
                continue
            seen.add(name)
            dropped.append(name)
            continue
        seen.add(name)
        out.append((name, app))
    return out, dropped


# Verified OSV coordinates for the components the version snapshot tracks.
#
# OSV has NO "Helm" ecosystem — the previous code sent one and was rejected
# HTTP 400 on every request, so this check reported "no CVEs found" for its
# entire lifetime without ever querying anything.
#
# Entries here must be VERIFIED, not guessed, on two axes:
#   1. identity   — the OSV package is the same software we actually run.
#                   `redis` on Packagist is predis, a PHP *client*; Debian's
#                   `mariadb` is a distro source package. Both are the wrong
#                   software and would report someone else's CVEs as ours.
#   2. versioning — OSV's version semantics must match the tag we deploy.
#                   Distro ecosystems (Debian/Alpine) use epoch-revision
#                   versions like `1:10.11.6-1`, which cannot be compared
#                   against an upstream image tag, so they are excluded.
#
# A component absent from this table is reported as NOT CHECKED. That is
# deliberate: OSV answers 200 with an empty vuln list for a package that does
# not exist, so a wrong guess is indistinguishable from a clean result.
_OSV_PACKAGES: dict[str, tuple[str, str]] = {
    "cert-manager": ("Go",   "github.com/cert-manager/cert-manager"),
    "superset":     ("PyPI", "apache-superset"),
    "open-webui":   ("PyPI", "open-webui"),
    # nocodb REMOVED 2026-08-19 on axis 2 (versioning), when the image moved from
    # 0.301.5 to the calver line 2026.08.0. The npm package did NOT follow: it is
    # still 295 all-0.x releases, dist-tag latest 0.301.3, zero calver versions.
    # So npm/nocodb@2026.08.0 matches no affected range and OSV answers 200 with an
    # empty list — indistinguishable from clean, while the same query at 0.301.5
    # returned 16. Keeping the entry would have turned a real signal into a silent
    # false-clean the moment the version snapshot refreshed. Per this table's rule,
    # absent = NOT CHECKED, which is the honest answer. Restore only if npm starts
    # publishing calver, or re-add against a coordinate that tracks the IMAGE.
}


def s4_cve_check() -> tuple[str, Findings, str]:
    section_header(4, "CVE / Vulnerability Check")
    f = Findings()

    # Renovate security PRs
    security_prs = run_lines("gh pr list --label security --state open 2>/dev/null")
    if security_prs:
        for pr in security_prs:
            f.add(WARNING, f"Open Renovate security PR: `{pr}`")
            cprint(C.YELLOW, f"  🟡 Security PR: {pr}")
    else:
        cprint(C.GREEN, "  🟢 No open Renovate security-labeled PRs")

    # OSV.dev check
    version_file = SCRIPT_DIR / "version-check-current.md"
    if not version_file.exists():
        cprint(C.YELLOW, "  🟡 version-check-current.md not found — skipping OSV check")
        f.add(WARNING, "version-check-current.md missing — run version-check first")
        # This early return skips OSV *and* the entire Trivy running-image
        # scan, i.e. every image CVE finding this section owns.
        DEGRADED.record(_scope(), "version-check-current.md snapshot",
                        "absent — OSV and the running-image Trivy scan both skipped")
        return f.worst(), f, f.markdown()

    content = version_file.read_text()
    unique, no_version = _parse_version_snapshot(content)

    # Spend the query budget on components we can ACTUALLY check. Capping the
    # raw list at 25 first meant the cap was consumed by unmapped components
    # and dropped mapped ones (cert-manager) off the end without checking them.
    candidates = [(n, v) for n, v in unique if n in _OSV_PACKAGES][:25]
    unmapped = [n for n, _v in unique if n not in _OSV_PACKAGES]
    # Mapped, but the snapshot carries no comparable version. These are the
    # dangerous ones: they LOOK covered by the table and are not.
    mapped_no_version = [n for n in no_version if n in _OSV_PACKAGES]
    total = len(unique) + len(no_version)
    cprint(C.CYAN, f"  Checking {len(candidates)} of {total} components "
                   f"against OSV.dev ({len(unmapped)} have no verified OSV "
                   f"package identity)...")
    found_vulns = False
    osv_ok = 0                 # queries that actually got an answer
    osv_transient = 0          # retry-worthy blips -> veto auto-close
    osv_rejected = 0           # permanent 4xx -> emit a finding instead
    osv_reason = ""

    for name, ver in candidates:
        ecosystem, pkg = _OSV_PACKAGES[name]
        clean = ver
        payload = json.dumps({"version": clean,
                              "package": {"name": pkg, "ecosystem": ecosystem}}).encode()
        req = urllib.request.Request(
            "https://api.osv.dev/v1/query", data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=6) as r:
                data = json.load(r)
            osv_ok += 1
            vulns = data.get("vulns", [])
            if vulns:
                ids = [v["id"] for v in vulns]
                # Cap the ID list: the identity anchor is the backticked
                # component+version, so a changing tail does not fork the
                # fingerprint, but an unbounded title is unreadable.
                shown = ", ".join(ids[:5])
                more = f" and {len(ids) - 5} more" if len(ids) > 5 else ""
                f.add(CRITICAL, f"`{name}` {ver} ({ecosystem}/{pkg}): "
                                f"{len(vulns)} CVE(s) — {shown}{more}")
                cprint(C.RED, f"  🔴 {name} {ver}: {len(ids)} CVE(s) — {shown}{more}")
                found_vulns = True
        except Exception as e:
            # If EVERY lookup fails we must not print a green line, so
            # something has to stand between an OSV failure and a manufactured
            # clean bill of health. Which mechanism depends on the failure:
            #
            #  * transient (timeout, 429, 5xx) -> veto auto-close. Findings
            #    existed before and would wrongly resolve. Component-agnostic
            #    text so one outage collapses into ONE reason, not 25.
            #  * permanent (4xx) -> a defect in how WE call the API, not an
            #    outage. It has never returned results, so no finding can
            #    wrongly close; vetoing would disable auto-close forever.
            #    Emit a finding instead so the dead check gets fixed.
            if _is_transient(e):
                osv_transient += 1
                DEGRADED.record(_scope(), "OSV.dev API",
                                f"component lookups failing ({type(e).__name__})")
            else:
                osv_rejected += 1
                osv_reason = f"{type(e).__name__} {getattr(e, 'code', '')}".strip()
        time.sleep(0.15)

    # ─── Coverage accounting ────────────────────────────────────────────────
    # CONTROL INVARIANT: this check may never report a clean OSV result unless
    # at least one query actually succeeded. A silent zero is not a pass. The
    # old code violated this for its entire lifetime — it sent an invalid
    # `ecosystem: "Helm"`, was rejected 400 on all 25 queries, and printed
    # "No CVEs found for checked components" every single run.
    attempted = osv_ok + osv_transient + osv_rejected
    if attempted and osv_ok == 0:
        detail = (f"all {attempted} queries rejected ({osv_reason})"
                  if osv_rejected else
                  f"all {attempted} queries failed to complete")
        f.add(WARNING, f"OSV.dev component scan is inoperative: {detail} — "
                       f"reporting no result, NOT a clean result")
        cprint(C.YELLOW, f"  🟡 OSV.dev inoperative: {detail}")
    elif osv_rejected:
        # PARTIAL rejection is still a hole. Firing only on TOTAL failure meant
        # osv_ok=2 / osv_rejected=1 printed a green covering two thirds of the
        # table, with no finding and no veto for the third.
        f.add(WARNING, f"OSV coverage gap: {osv_rejected} of {attempted} queries "
                       f"rejected ({osv_reason}) — those components were not checked")
        cprint(C.YELLOW, f"  🟡 OSV: {osv_rejected}/{attempted} queries rejected "
                         f"({osv_reason}) — partial coverage")
    elif osv_ok and not found_vulns:
        cprint(C.GREEN, f"  🟢 No CVEs found in {osv_ok} OSV-checked component(s)")

    if mapped_no_version:
        # Has a verified OSV package, but nothing comparable to query with.
        f.add(WARNING, f"OSV coverage gap: {len(mapped_no_version)} mapped "
                       f"component(s) have no comparable version in the snapshot "
                       f"and were NOT checked "
                       f"({', '.join(sorted(mapped_no_version))})")
        cprint(C.YELLOW, f"  🟡 {len(mapped_no_version)} mapped component(s) have "
                         f"no comparable version — not checked")

    if unmapped:
        # Explicit "not checked", never folded into the green above.
        f.add(WARNING, f"OSV coverage gap: {len(unmapped)} of {total} "
                       f"components not checked — ecosystem undetermined "
                       f"({', '.join(sorted(unmapped)[:8])}"
                       f"{', …' if len(unmapped) > 8 else ''})")
        cprint(C.YELLOW, f"  🟡 {len(unmapped)}/{total} components not "
                         f"checked — no verified OSV package identity")

    # ─── Trivy: scan running container images for CRITICAL/HIGH CVEs ────────
    # OSV.dev above is Helm-ecosystem only and limited to the version-check
    # tracked components. This block fills the gap by scanning every distinct
    # image actually running in the cluster — covers app-level CVEs that
    # Renovate would track only after a release, and Bitnami/distro CVEs
    # that OSV doesn't carry.
    #
    # Cached 24h in $TMPDIR/cberg-trivy-cve-cache-v4.json — Trivy DB pulls take
    # ~30-60s and we don't need fresh-every-run. The previous Renovate +
    # OSV blocks above run uncached for daily-fresh signal.
    import shutil
    if not shutil.which("trivy"):
        cprint(C.YELLOW, "  🟡 trivy not on PATH — skipping running-image CVE scan")
        # Emits NOTHING and returns: every open image-CVE finding would
        # auto-close as "fixed" purely because the scanner was absent.
        DEGRADED.record(_scope(), "trivy binary",
                        "not on PATH — running-image CVE scan skipped entirely")
        return f.worst(), f, f.markdown()

    # Cache FILE name is frozen at -v4; logic changes are handled by
    # `_TRIVY_TALLY_VERSION` inside the file (see load_trivy_cache), not by
    # renaming it. The -v4 schema carries the FULL per-image CVE-ID lists
    # (fix_ids / nofix_ids) that feed metadata.cve_ids + KEV scoring, plus (new)
    # `scanned` — the images that got a real verdict, clean ones INCLUDED —
    # `parser_version`, and `created_at`.
    trivy_cache = Path(os.environ.get("TMPDIR", "/tmp")) / "cberg-trivy-cve-cache-v4.json"
    cache_age_sec = 86400  # 24h

    cached, cache_created = load_trivy_cache(trivy_cache, cache_age_sec)
    if cached is not None:
        cprint(C.CYAN, f"  · Trivy cache hit "
                       f"(tally v{_TRIVY_TALLY_VERSION}, "
                       f"{int(cache_age_sec - (time.time() - cache_created))}s until refresh)")
    elif trivy_cache.exists():
        cprint(C.YELLOW, "  · Trivy cache discarded (stale, unreadable, or "
                         f"built by a different tally version than v{_TRIVY_TALLY_VERSION}) — full rescan")

    # Pull every distinct running image once
    images_raw = kubectl(
        "get pods -A -o jsonpath="
        "'{range .items[*].spec.containers[*]}{.image}{\"\\n\"}{end}"
        "{range .items[*].spec.initContainers[*]}{.image}{\"\\n\"}{end}'",
    )
    def _canon_image(img: str) -> str:
        """Canonical name for dedup.

        Kubernetes reports each image exactly as its manifest spells it, so the
        SAME Docker Hub image appears both bare (`postgres:17.10-bookworm`) and
        fully qualified (`docker.io/library/postgres:17.10-bookworm`) depending
        on the app. Deduping on the raw string scanned it twice and, worse,
        reported it as two separate findings — inflating the critical count and
        making the same CVE look like two pieces of work.
        """
        for prefix in ("index.docker.io/library/", "docker.io/library/",
                       "index.docker.io/", "docker.io/"):
            if img.startswith(prefix):
                return img[len(prefix):]
        return img

    distinct_images = sorted({
        _canon_image(i.strip().strip("'")) for i in images_raw.splitlines() if i.strip()
    })
    if not distinct_images:
        # An empty inventory does not mean "nothing is running" — it means the
        # apiserver query returned nothing usable. It also filters the CACHED
        # results and the scan-failure list to nothing, so the section would
        # print a green "no CVEs in 0 running images" and emit not one finding.
        DEGRADED.record(_scope(), "kubernetes API (pod image inventory)",
                        "no running images enumerated — Trivy scan has nothing "
                        "to scan and cached findings are filtered away")

    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Skip well-known bases that AR docs accept or that don't add useful
    # signal (Bitnami images tracked by Renovate — frozen/unmaintained,
    # separately tracked by the bundled-datastore-exit programme, see
    # docs/sops/bundled-datastore-exit.md). A POLICY exclusion, permanent by
    # construction: it is reported in the coverage line but never treated as
    # a gap and never vetoes auto-close.
    #
    # `wazuh/wazuh-*` was ALSO in this list from the very first commit that
    # introduced Trivy scanning (85790e0a, 2026-05-09), grouped with Bitnami
    # under "internal images" with no accepted-risk rationale ever recorded
    # for it. Unlike Bitnami it has none: the images are public (no auth
    # blocker), actively maintained upstream, and demonstrably NOT low-signal
    # — verified 2026-08-24 to carry real, currently-open CRITICAL/HIGH CVEs
    # (detail in sweep_findings, not here — see docs/sops/vulnerability-disclosure.md).
    # The security-monitoring stack was the one thing this audit never
    # measured. Removed.
    def _should_skip(img: str) -> bool:
        return any(skip in img.lower() for skip in (
            "bitnami/",
        ))

    scan_targets = [i for i in distinct_images if not _should_skip(i)]

    def _scan_one(img: str, trivy_to: str = "30s", proc_to: int = 45) -> tuple[str, dict | None, bool]:
        # Returns (img, result_or_None, scan_ok). scan_ok=False means the
        # trivy invocation FAILED (timeout / non-zero rc / empty / unparsable)
        # — which is NOT the same as "scanned clean". Conflating the two lets
        # a transient scan failure silently drop a still-running vulnerable
        # image, after which the orchestrator's auto-close falsely resolves
        # its open CVE findings (2026-08-12 false-negative fix).
        rc, stdout, _stderr = run_cmd(
            f"trivy image --severity CRITICAL,HIGH --exit-code 0 "
            f"--quiet --format json --timeout {trivy_to} {img}",
            timeout=proc_to,
        )
        if rc != 0 or not stdout:
            return img, None, False
        try:
            report = json.loads(stdout)
        except Exception:
            return img, None, False
        return img, tally_trivy_report(report), True

    def _scan_batch(targets: list[str]) -> tuple[dict, list]:
        """Scan `targets` in parallel, retry the failures serially.

        Returns (results, still_failed). Used for BOTH the cold-cache full scan
        and the warm-cache top-up, so a topped-up image gets exactly the same
        treatment — including the retry — as one from a full run.
        """
        results: dict[str, dict] = {}
        failed_scans: list[str] = []
        # 6 parallel scans is enough to overlap registry latency without
        # hammering the local Trivy DB lock.
        with ThreadPoolExecutor(max_workers=6) as ex:
            futures = {ex.submit(_scan_one, img): img for img in targets}
            for fut in as_completed(futures):
                img, result, ok = fut.result()
                if result:
                    results[img] = result
                elif not ok:
                    failed_scans.append(img)

        # Retry images whose parallel scan FAILED — almost always a 30s-timeout
        # under 6-way load on a larger image, not a real absence of CVEs. Serial
        # retry with a generous timeout recovers them; a silently-dropped failure
        # would otherwise let the orchestrator auto-close a still-running image's
        # real open criticals (2026-08-12 fix; e.g. redis-alpine, spegel,
        # k8s-sidecar, harness-home-server, nextcloud-mcp-server, postgres:15/17).
        if failed_scans:
            cprint(C.YELLOW, f"  · retrying {len(failed_scans)} image(s) that failed the parallel scan (90s timeout)...")
            still = []
            for img in failed_scans:
                _img, result, ok = _scan_one(img, trivy_to="90s", proc_to=120)
                if result:
                    results[img] = result
                elif not ok:
                    still.append(img)
            failed_scans = still
        return results, failed_scans

    def _scan_and_report(targets: list[str]) -> tuple[dict, list]:
        if not targets:
            return {}, []
        cprint(C.CYAN, f"  Scanning {len(targets)} image(s) with trivy (parallel)...")
        return _scan_batch(targets)

    # Cache-as-memo, not cache-as-switch. Whatever the cache covers is reused;
    # every image running NOW that it does not cover is scanned NOW (F-8cdf8719
    # — a cache hit used to skip the scan entirely, so 27% of running images
    # went unscanned while their stale numbers were reported as current).
    # Cached failures are retried EXCEPT the permanently-unscannable ones
    # (private registry AND no credentials this run) — that retry cannot
    # succeed and only costs wall-clock. With credentials present a private
    # image is an ordinary target and its failure is retried like any other.
    findings_per_image, scan_failed, scanned_ok, topped_up = collect_trivy_results(
        scan_targets, cached, _scan_and_report,
        retry_failed=lambda img: not _is_permanently_unscannable(img),
    )
    if cached is not None:
        cprint(C.CYAN, f"  · cache covered {len(scan_targets) - len(topped_up)}/{len(scan_targets)} "
                       f"scannable images; topped up {len(topped_up)}")

    # Persist the merged state. `created_at` is carried over from the cache we
    # topped up, so a daily top-up cannot keep pushing the TTL out and leave
    # day-0 images permanently un-rescanned.
    # Written on EVERY run now (a warm hit used to write nothing), and sweeps
    # can overlap — so write atomically. A torn file would be discarded by
    # load_trivy_cache() and merely cost a full rescan, but a rescan of the
    # whole fleet is not a cost to incur by accident.
    tmp_cache = trivy_cache.with_suffix(f".{os.getpid()}.tmp")
    try:
        tmp_cache.write_text(json.dumps({
            "parser_version": _TRIVY_TALLY_VERSION,
            "created_at": cache_created if cache_created is not None else time.time(),
            "results": findings_per_image,
            "failed": scan_failed,
            "scanned": sorted(scanned_ok),
        }))
        os.replace(tmp_cache, trivy_cache)
    except Exception:
        # A half-written temp file is never loadable (wrong name), but it
        # would sit in TMPDIR forever. Clean it up.
        try:
            tmp_cache.unlink(missing_ok=True)
        except Exception:
            pass

    # ─── Coverage accounting ────────────────────────────────────────────────
    # What did this run actually LOOK AT? Everything downstream (the tallies,
    # the green "no CVEs" line, and auto-close) is a claim about the running
    # image set, so the claim is only as good as this number.
    covered = (scanned_ok | set(scan_failed)) & set(scan_targets)
    unattempted = [i for i in scan_targets if i not in covered]
    cprint(C.CYAN, f"  Trivy coverage: {len(covered)}/{len(scan_targets)} scannable images "
                   f"({len(distinct_images) - len(scan_targets)} skipped by policy, "
                   f"{len([i for i in scan_failed if i in scan_targets])} unscannable)")
    if unattempted:
        # Defensive: with the current control flow every scan target ends up
        # scanned or failed, so this should stay empty. It exists so that a
        # future path which drops targets on the floor degrades loudly instead
        # of silently narrowing the denominator — the defect this commit fixes.
        # TRANSIENT by construction: these were in scope and simply did not get
        # a scan attempt this run (an aborted top-up, an exception in the pool).
        # Next run can be different -> veto, per the transitions rule in
        # docs/sops/sweep-findings-lifecycle.md §4.3.
        DEGRADED.record(_scope(), "trivy running-image coverage",
                        f"{len(unattempted)} of {len(scan_targets)} scannable running "
                        f"image(s) got no scan attempt this run")

    # Drop any cached findings whose image:tag is no longer running in the
    # cluster. Without this, fixed/replaced images linger as findings until
    # the 24h cache expires (e.g. an ai-sre 2.1.0 entry persists after a
    # rollout to 2.1.4 even though the vulnerable image has been pulled).
    findings_per_image = {
        img: r for img, r in findings_per_image.items()
        if img in distinct_images
    }

    # Surface findings by FIX-AVAILABILITY, not raw severity. A CVE with an
    # upstream fix is actionable (update the image) and must surface regardless
    # of severity; a CVE with no upstream fix can't be patched yet and is the
    # AR-029 accepted class. This replaces the old severity-only emission whose
    # "N CRITICAL + M HIGH CVEs" message was swept into `accepted` by AR-029's
    # blunt "HIGH CVEs" substring — masking FIXABLE criticals (2026-07-30 fix).
    if findings_per_image:
        n_actionable = n_latest = n_accepted = 0
        n_floating = n_stale = n_undet = n_rebuild = 0
        for img, r in sorted(findings_per_image.items()):
            tag = img.split("@")[0]  # strip digest if present
            fix_s = ", ".join(r["fix_sample"][:3]) + ("…" if len(r["fix_sample"]) > 3 else "")
            # Machine-readable CVE-ID lists for the DB record ONLY (never the
            # title). fixable findings carry the fixable IDs, no-upstream-fix
            # findings the nofix IDs — so KEV assesses each against the right set.
            _fix_meta = {"cve_ids": list(r.get("fix_ids", []))}
            _nofix_meta = {"cve_ids": list(r.get("nofix_ids", []))}
            # FIXABLE CVEs are actionable ONLY if a newer upstream TAG exists to
            # bump to — we consume upstream images and never rebuild, so a fix
            # that lives only in a base-repo the vendor hasn't re-published is
            # not actionable by us (2026-07-31 refinement). newer: True/None →
            # surface (None = undeterminable, fail toward surfacing); False →
            # already on the newest/floating tag → accept (needs upstream rebuild).
            if r["crit_fix"] > 0 or r["high_fix"] > 5:
                newer = _newer_upstream_tag_exists(img)
                if newer is False:
                    # "No newer tag exists" is a statement about the remediation
                    # ROUTE, not a risk acceptance. Two independent rules apply
                    # before anything may be absorbed into AR-029.
                    floating = _is_mutable_tag_ref(img)
                    if (r["crit_fix"] >= _UNBUMPABLE_CRIT_ESCALATE
                            and not img.startswith(_PRIVATE_REGISTRY_PREFIX)):
                        # MAGNITUDE rule — deliberately independent of whether
                        # the tag floats. No bump can fix this, so the remaining
                        # options are a variant/base switch, a replacement, or a
                        # compensating control. That is a human decision, not
                        # something a warning-severity AR should absorb.
                        qual = ("and the tag FLOATS, so even this count is only a snapshot"
                                if floating else "and this is already the newest upstream tag")
                        f.add(CRITICAL, f"`{tag}`: {r['crit_fix']} CRITICAL + {r['high_fix']} HIGH fixable CVE(s) — no bump can fix this {qual}; upstream ships a materially vulnerable image. Decide: variant/base switch, replacement, or a compensating control — {fix_s}", meta=_fix_meta)
                        cprint(C.RED, f"  🔴 {tag}: {r['crit_fix']}C/{r['high_fix']}H fixable, unbumpable — too large to absorb, needs a decision")
                        n_stale += 1
                    elif floating:
                        # FLOATING rule. Severity is WARNING regardless of
                        # today's counts, and that is the point: the finding is
                        # that the posture is UNKNOWABLE, not that it is
                        # currently bad. Upstream re-publishes this tag, so
                        # "we are on the newest" is trivially and permanently
                        # true — the old accept could never expire — and what
                        # Trivy measured today can change on the next pull with
                        # no manifest edit and no sweep diff. The remedy is to
                        # pin, after which the normal bump logic applies.
                        f.add(WARNING, f"`{tag}`: floating tag — upstream re-publishes it in place, so the CVE posture is unknowable and can change with no manifest edit (a snapshot today: {r['crit_fix']} CRITICAL + {r['high_fix']} HIGH fixable); pin an immutable version or @sha256 digest — {fix_s}", meta=_fix_meta)
                        cprint(C.YELLOW, f"  🟡 {tag}: FLOATING tag ({r['crit_fix']}C/{r['high_fix']}H fixable snapshot) — posture unknowable, pin it")
                        n_floating += 1
                    elif img.startswith(_PRIVATE_REGISTRY_PREFIX):
                        # OUR OWN image — AR-029 does not apply (F-3355f834).
                        # That acceptance rests on "needs an upstream rebuild we
                        # don't do", and for this namespace we ARE upstream: the
                        # Dockerfile is in a repo we own, a rebuild is exactly
                        # the remedy, and it is entirely within our control.
                        # CLAUDE.md states this as a hard rule. Absorbing these
                        # into AR-029 inverted it — a fixable CVE in an image we
                        # build was filed as unactionable BECAUSE we build it.
                        #
                        # It compounded, too: the version side's REBUILD lane is
                        # fed only by "a newer tag exists", which is never true
                        # for an image already at its newest self-built tag, so
                        # these reached neither the security board nor the
                        # rebuild queue. 53 accepted rows named this namespace
                        # when the guard was added.
                        #
                        # Deliberately NOT applied to the no-upstream-fix branch
                        # below: when no patched version exists anywhere, owning
                        # the Dockerfile does not help, so that acceptance stays
                        # correct for our images too.
                        #
                        # Matches on _PRIVATE_REGISTRY_PREFIX, which is currently
                        # identical in content to coverage.py's
                        # SELF_BUILT_REPO_PREFIXES. Keep the two in step: if that
                        # list ever grows a second prefix and this does not, the
                        # extra images silently resume being accepted here.
                        _sev = CRITICAL if r["crit_fix"] > 0 else WARNING
                        f.add(_sev, f"`{tag}`: {r['crit_fix']} CRITICAL + {r['high_fix']} HIGH fixable CVE(s) in an image WE build — no newer upstream tag because we publish it; the remedy is a rebuild in its own app repo, not an acceptance — {fix_s}", meta=_fix_meta)
                        cprint(C.RED, f"  🔴 {tag}: {r['crit_fix']}C/{r['high_fix']}H fixable, SELF-BUILT — rebuild in its own repo")
                        n_rebuild += 1
                    else:
                        f.add(ACCEPTED, f"[AR-029] `{tag}`: {r['crit_fix']} CRITICAL + {r['high_fix']} HIGH fixable CVE(s) but already on the newest upstream tag — needs an upstream rebuild we don't do (accepted)", meta=_fix_meta)
                        cprint(C.CYAN, f"  ⓘ {tag}: {r['crit_fix']}C/{r['high_fix']}H fixable but already-latest — accepted")
                        n_latest += 1
                # newer is True (a newer tag really exists) or None (lookup
                # undeterminable). Both surface — that fail-safe is correct — but
                # they must NOT read the same. Saying "newer upstream tag
                # available, bump the image" on a None asserts something we never
                # measured, and sends whoever acts on it hunting for a tag that
                # may not exist (2026-08-14: immich v3.1.0-openvino reported as
                # "bump available" while v3.1.0 was already the latest release
                # and the pinned postgres digest was unchanged upstream).
                elif r["crit_fix"] > 0:
                    if newer is None and _is_digest_pinned(img):
                        f.add(CRITICAL, f"`{tag}`: {r['crit_fix']} fixable CRITICAL CVE(s) — image is DIGEST-PINNED (no tag to compare); check the chart/appVersion that renders it, not the image tag — {fix_s}", meta=_fix_meta)
                        cprint(C.RED, f"  🔴 {tag}: {r['crit_fix']} fixable CRITICAL (digest-pinned — compare via chart version) — {fix_s}")
                    elif newer is None:
                        f.add(CRITICAL, f"`{tag}`: {r['crit_fix']} fixable CRITICAL CVE(s) — could NOT determine whether a newer upstream tag exists (surfaced by fail-safe); verify upstream before planning a bump — {fix_s}", meta=_fix_meta)
                        cprint(C.RED, f"  🔴 {tag}: {r['crit_fix']} fixable CRITICAL (newer-tag lookup UNDETERMINED) — {fix_s}")
                    else:
                        f.add(CRITICAL, f"`{tag}`: {r['crit_fix']} fixable CRITICAL CVE(s) — newer upstream tag available, bump the image — {fix_s}", meta=_fix_meta)
                        cprint(C.RED, f"  🔴 {tag}: {r['crit_fix']} fixable CRITICAL (bump available) — {fix_s}")
                    n_actionable += 1
                else:
                    if newer is None:
                        f.add(WARNING, f"`{tag}`: {r['high_fix']} fixable HIGH CVE(s) — newer-tag lookup undetermined; verify upstream — {fix_s}", meta=_fix_meta)
                        cprint(C.YELLOW, f"  🟡 {tag}: {r['high_fix']} fixable HIGH (newer-tag lookup UNDETERMINED) — {fix_s}")
                    else:
                        f.add(WARNING, f"`{tag}`: {r['high_fix']} fixable HIGH CVE(s) — newer upstream tag available — {fix_s}", meta=_fix_meta)
                        cprint(C.YELLOW, f"  🟡 {tag}: {r['high_fix']} fixable HIGH (bump available) — {fix_s}")
                    n_actionable += 1
            # UNDETERMINED fix-status. The installed version is a Go
            # pseudo-version and none of the routes in classify_pseudo_version
            # could establish whether the fix is present. This is the
            # tri-state's third leg (docs/sops/audit-script-correctness.md):
            # it must NOT read as fixable (that is the false positive this
            # bucket exists to stop) and must NOT be folded into the AR-029
            # no-upstream-fix class (that would launder an unknown into an
            # accepted risk). WARNING, worded as the unknown it is.
            if r.get("crit_undet", 0) > 0 or r.get("high_undet", 0) > 0:
                _undet_meta = {"cve_ids": list(r.get("undet_ids", [])),
                               "no_ar_suppress": True}
                undet_s = ", ".join(r.get("undet_sample", [])[:3]) + ("…" if len(r.get("undet_sample", [])) > 3 else "")
                f.add(WARNING, f"`{tag}`: {r['crit_undet']} CRITICAL + {r['high_undet']} HIGH CVE(s) whose fix-status could NOT be determined — the Go binary reports a pseudo-version (`v0.0.0-<commit>`), so neither 'vulnerable' nor 'patched' was established; resolve by hand against the module's actual commit — {undet_s}", meta=_undet_meta)
                cprint(C.YELLOW, f"  🟡 {tag}: {r['crit_undet']}C/{r['high_undet']}H fix-status UNDETERMINED (Go pseudo-version)")
                n_undet += 1

            # NO UPSTREAM FIX at all — nothing to patch until upstream ships;
            # accepted per AR-029. Tagged ACCEPTED directly (precise).
            if r["crit_nofix"] > 0 or r["high_nofix"] > 0:
                f.add(ACCEPTED, f"[AR-029] `{tag}`: {r['crit_nofix']} CRITICAL + {r['high_nofix']} HIGH CVE(s) with no upstream fix (accepted — unpatchable until upstream ships)", meta=_nofix_meta)
                n_accepted += 1
        cprint(C.CYAN, f"  Trivy: {len(findings_per_image)} of {len(distinct_images)} images with CVEs — "
                       f"{n_actionable} actionable (newer tag → bump), {n_floating} on FLOATING tags (posture unknowable), "
                       f"{n_stale} unbumpable-but-severe (needs a decision), "
                       f"{n_rebuild} SELF-BUILT (rebuild in our own app repo), "
                       f"{n_latest} fixable-but-already-latest (accepted), "
                       f"{n_undet} with an UNDETERMINED fix-status (Go pseudo-version), "
                       f"{n_accepted} no-upstream-fix (accepted)")
    else:
        cprint(C.GREEN, f"  🟢 Trivy: no CRITICAL/HIGH CVEs in {len(distinct_images)} running images")

    # Coverage gap: images that could not be scanned even after retry. Surface
    # this as a WARNING so a silent false-negative can't hide — an unscannable
    # running image has UNKNOWN CVE status, not a clean bill, and must not be
    # mistaken for "no findings" (which the orchestrator would auto-close).
    # Stable title (no varying count/list) keeps the finding fingerprint steady.
    scan_failed = [i for i in scan_failed if i in distinct_images]
    if scan_failed:
        # Split by CAUSE. The two halves have different owners and different
        # remedies, and — decisively — a single blended finding cannot be
        # risk-accepted for one half without blinding us to the other. Our own
        # private images fail on registry AUTH (the cluster sweep deliberately
        # holds no pull credentials; scanning them belongs in each application
        # repo's own CI). Anything else is a genuine trivy timeout/error and
        # must stay visible. Blending them meant accepting the private-image
        # blindness would also have silently swallowed, e.g., a public image
        # timing out — a different problem with a different fix.
        # The split is by SCANNABILITY, not by registry: a private image on a
        # run that HAS credentials (the orchestrated sweep injects a gh token
        # as TRIVY_USERNAME/TRIVY_PASSWORD) is an ordinary target whose failure
        # is a blip, and it belongs in `other` so it vetoes. Only a private
        # image on a credential-less run is permanent-by-construction.
        private = sorted(i for i in scan_failed if _is_permanently_unscannable(i))
        other = sorted(i for i in scan_failed if not _is_permanently_unscannable(i))
        if private:
            # Stable, drift-free wording (no counts, no versions) so both the
            # finding fingerprint and any accepted-risk substring survive the
            # inventory changing underneath it.
            f.add(WARNING, f"Trivy scan coverage gap: private {_PRIVATE_REGISTRY_PREFIX.rstrip('/')} images unscannable by the cluster sweep (no registry credentials) — CVE status UNKNOWN for our own applications; scanning belongs in each app repo's own CI")
            cprint(C.YELLOW, f"  🟡 {len(private)} private image(s) unscannable (no registry creds): "
                              + ", ".join(i.split('@')[0].split('/')[-1] for i in private[:8]))
            # Gate the veto on whether a prior OPEN finding actually exists for
            # the image — NOT on why creds are absent this run (found
            # 2026-08-24; docs/sops/sweep-findings-lifecycle.md §4.3 worked
            # example). "No creds this run" cannot tell a deliberately
            # credential-less standalone run apart from an ORCHESTRATED sweep
            # whose `gh auth token` fetch failed mid-schedule — both look
            # identical from inside this function, and the latter is exactly
            # the transient blip §4.3 says must veto. Treating every
            # credential-less run as steady state let an expired token
            # silently auto-close 44 findings across ~9 private images in one
            # cycle. Querying "does this image already have an open finding"
            # sidesteps the ambiguity: an image with no prior finding has
            # nothing to protect regardless of WHY it is unscannable, and an
            # image WITH one is exactly the row auto-close would wrongly
            # resolve. Bounded by DegradationLog's own MAX_SCOPED_COMPONENTS —
            # if more than 10 private images turn out to be at risk, apply()
            # safely reverts to the section-wide veto on its own.
            _prior_security_findings = _open_findings_titles(
                os.environ.get("SWEEP_PG_DSN"), "security")
            for img in _private_images_at_risk(private, _prior_security_findings):
                DEGRADED.record(
                    _scope(),
                    f"private image {img.split('@')[0].split('/')[-1]}",
                    "no registry credentials this run, but an open finding "
                    "already exists for it — absence could wrongly resolve it",
                    component=component_key("image", img),
                )
            # The moment credentials ARE present the same failure is classified
            # transient and lands in `other` below, which DOES veto.
        if other:
            # Message kept byte-identical to the pre-split wording so the
            # existing finding fingerprint stays stable across this refactor.
            f.add(WARNING, "Trivy scan coverage gap: one or more running images unscannable after retry — CVE status UNKNOWN (may hide fixable criticals); investigate trivy timeouts/registry access")
            cprint(C.YELLOW, f"  🟡 {len(other)} running image(s) unscannable after retry: "
                              + ", ".join(sorted(i.split('@')[0] for i in other)[:8]))
            # TRANSIENT: a trivy timeout or a registry blip on an image we CAN
            # normally pull. It scanned yesterday and may scan again tomorrow,
            # so its open findings exist and would be wrongly auto-closed by
            # this run's silence. Veto. (run_cmd() already records the subset
            # that raised a process timeout; DegradationLog dedupes, and a
            # non-zero rc — the registry-error path — raises nothing at all, so
            # this is the only record for it.)
            # Attribute the gap PER IMAGE (component=...), like the private
            # branch above: a single never-scannable image (e.g. a bare
            # busybox) otherwise vetoed auto-close for the WHOLE security
            # section for weeks. DegradationLog.apply() reverts to the
            # section-wide veto by itself past MAX_SCOPED_COMPONENTS / the
            # uncovered-fraction floor, so a real registry outage still vetoes.
            for img in other:
                DEGRADED.record(_scope(), "trivy image scan",
                                f"{img.split('@')[0]} still unscannable after "
                                f"retry — CVE status unknown for it",
                                component=component_key("image", img))

    # AR-029 ("HIGH CVEs") is now applied PRECISELY above by fix-availability
    # (no-upstream-fix → accepted, fixable → surfaced regardless of severity),
    # so EXCLUDE its blunt "HIGH CVEs" substring from the generic suppressor —
    # it was matching the "N CRITICAL + M HIGH CVEs" message and masking fixable
    # criticals. The other image ARs (AR-047 openclaw, AR-048 mcpo, AR-010
    # mariadb) still apply via suppress_accepted.
    _ar_ex029 = {k: v for k, v in _ACCEPTED_RISKS.items() if k != "AR-029"}
    f.suppress_accepted(_ar_ex029)
    return f.worst(), f, f.markdown()


def _wc(needle: str) -> dict:
    """A substring clause that ACTUALLY MATCHES `body.text`.

    body.text does not substring-match under `match_phrase`: the same needle
    returns 0 hits via match_phrase and 2 via wildcard, on the same index and
    window (verified 2026-08-22). Sections 5 and 6 used match_phrase
    exclusively, so every "no failed logins" / "no attack patterns" green they
    printed was green BY CONSTRUCTION -- those detectors had no capability at
    all. Every working query elsewhere in this file already uses wildcard.
    """
    return {"wildcard": {"body.text": {"value": f"*{needle}*", "case_insensitive": True}}}


def _control_seen(es, extra_filter: list, needle: str, window: str) -> int:
    """Hits for a needle that MUST be present if the query shape works.

    A zero from a detector that cannot see is indistinguishable from a clean
    cluster -- the exact failure docs/sops/audit-script-correctness.md exists
    to prevent.
    """
    body = {"size": 0, "track_total_hits": True,
            "query": {"bool": {"must": [_wc(needle)],
                               "filter": [{"range": {"@timestamp": {"gte": window}}}] + extra_filter}}}
    d = es.query(body)
    try:
        return int(d["hits"]["total"]["value"])
    except Exception:
        return 0


def s5_authentik_logins(es: ElasticPortForward) -> tuple[str, Findings, str]:
    section_header(5, "Authentik Security Log Analysis")
    f = Findings()

    body = {
        "size": 50,
        "track_total_hits": True,  # hits.total read below; caps at 10000 without it
        "query": {"bool": {"must": [
            {"term": {"resource.attributes.k8s.namespace.name": "kube-system"}},
            {"bool": {"should": [
                _wc("Login failed"),
                _wc("Failed to authenticate"),
                _wc("invalid_grant"),
                _wc("FAILED_LOGIN"),
                _wc("Unsuccessful login"),
            ]}},
        ], "filter": {"range": {"@timestamp": {"gte": "now-7d"}}}}},
        "aggs": {"by_pod": {"terms": {"field": "resource.attributes.k8s.pod.name", "size": 10}}},
    }

    # Budget above the measured latency (see S5_LOGIN_QUERY_TIMEOUT_S). A None
    # is NOT MEASURED — _exec_search's DEGRADED line says whether it was the
    # client cap (latency) or an unreachable indexer; never "no failed logins".
    data = es.query(body, timeout=S5_LOGIN_QUERY_TIMEOUT_S)
    if data is None:
        f.add(WARNING, "Authentik failed-login query did not complete (timed out or "
                       "indexer unreachable — see the DEGRADED line) — failed logins "
                       "NOT MEASURED this run")
        cprint(C.YELLOW, "  🟡 Authentik failed-login query did not complete — NOT MEASURED")
        return f.worst(), f, f.markdown()

    total = data["hits"]["total"]["value"]
    buckets = data.get("aggregations", {}).get("by_pod", {}).get("buckets", [])

    lines = [f"Failed login events (7d): **{total}**\n"]
    if total == 0:
        # A zero here is only meaningful if the query could have matched at all.
        # Control: "authentik" in the same namespace/window returns ~673k when
        # the shape works. If the control is 0 the detector is blind and this is
        # NOT a clean result -- say so instead of printing a green.
        _ctl = _control_seen(es, [{"term": {"resource.attributes.k8s.namespace.name": "kube-system"}}],
                             "authentik", "now-7d")
        if _ctl == 0:
            f.add(WARNING, "Authentik failed-login assertion did NOT run — control query "
                           "matched nothing, so the zero is unproven (blind detector, not a clean cluster)")
            cprint(C.YELLOW, "  🟡 failed-login check is BLIND (control=0) — zero is unproven")
            lines.append("\n> Control query returned 0 — this section did not actually run.\n")
        else:
            cprint(C.GREEN, f"  🟢 No failed login events in 7 days (control={_ctl} — detector proven live)")
    else:
        # Check for brute force: >20 failures from one pod
        for b in buckets:
            if b["doc_count"] > 20:
                f.add(CRITICAL, f"Brute force: {b['doc_count']} failures from `{b['key']}`")
                cprint(C.RED, f"  🔴 Brute force: {b['doc_count']} failures from {b['key']}")
            else:
                f.add(WARNING, f"Failed logins from `{b['key']}`: {b['doc_count']}")
                cprint(C.YELLOW, f"  🟡 {b['doc_count']} failures from {b['key']}")
        lines.append("Top sources:\n")
        for b in buckets:
            lines.append(f"- {b['key']}: {b['doc_count']}\n")

    # Cross-app auth failure detection (401/403 across all namespaces)
    auth_body = {
        "size": 0,
        "track_total_hits": True,  # hits.total read below; caps at 10000 without it
        "query": {"bool": {
            "should": [
                # NOT a bare "401": as a substring it matches any number containing
                # 401 -- 121,523 hits in 7d, against 220 for the bounded
                # form. Measured 2026-08-22 before switching operator.
                _wc("401 Unauthorized"),
                _wc("Unauthorized"),
                _wc("authentication failed"),
                _wc("token expired"),
            ],
            "minimum_should_match": 1,
            "filter": [{"range": {"@timestamp": {"gte": "now-7d"}}}],
        }},
        "aggs": {
            "by_namespace": {"terms": {"field": "resource.attributes.k8s.namespace.name", "size": 15}},
        },
    }
    auth_data = es.query(auth_body, timeout=S5_LOGIN_QUERY_TIMEOUT_S)
    if auth_data:
        auth_total = auth_data["hits"]["total"]["value"]
        auth_buckets = auth_data.get("aggregations", {}).get("by_namespace", {}).get("buckets", [])
        if auth_total > 0:
            # RECENCY qualifier (F-ddd38e77, 2026-09-15). The 7d window is the
            # right net for a low-and-slow pattern, but it also kept a one-day
            # burst on the board as a WARNING for a full week after its cause was
            # fixed: arag-web retried Paperless with a deleted token for 7 h on
            # 09-14 (5,633 lines), the token was re-minted the same morning, and
            # the count stayed >500 until the day aged out. Ask the same query
            # over the last 24 h and warn only when the namespace is STILL
            # failing at the 7d threshold's own daily rate (500/7 ≈ 71/day) —
            # a steady attacker at 72+/day still warns, a burst that ended
            # reads as "subsided" with both numbers shown. Not a filter on
            # what is counted, only on whether an ended burst keeps paging.
            recent = auth_recent_counts(es, auth_body)
            lines.append(f"\n**Cross-app auth failures (7d):** {auth_total}\n")
            for b in auth_buckets:
                c24 = recent.get(b["key"]) if recent is not None else None
                lines.append(f"- {b['key']}: {b['doc_count']}"
                             + (f" (last 24h: {c24})" if c24 is not None else "") + "\n")
                if b["doc_count"] > AUTH_FAIL_7D_THRESHOLD:
                    verdict = auth_burst_verdict(b["doc_count"], c24)
                    if verdict == "warn":
                        f.add(WARNING, f"High auth failure count in `{b['key']}`: {b['doc_count']} (7d)"
                                       + (f", {c24} in the last 24h" if c24 is not None else ""))
                        cprint(C.YELLOW, f"  🟡 High auth failures in {b['key']}: {b['doc_count']}"
                                         + (f" (24h: {c24})" if c24 is not None else ""))
                    else:
                        cprint(C.GREEN, f"  🟢 Auth-failure burst in {b['key']} has subsided: "
                                        f"{b['doc_count']} in 7d but only {c24} in the last 24h "
                                        f"(below {AUTH_FAIL_7D_THRESHOLD / 7:.0f}/day)")
            if not any(b["doc_count"] > AUTH_FAIL_7D_THRESHOLD for b in auth_buckets):
                cprint(C.GREEN, f"  🟢 Cross-app auth failures within normal range ({auth_total} total)")
        else:
            cprint(C.GREEN, "  🟢 No cross-app auth failures detected")

    return f.worst(), f, "\n".join(lines)


AUTH_FAIL_7D_THRESHOLD = 500   # per namespace, 7d — the s5 cross-app warning bar


def auth_recent_counts(es, auth_body: dict) -> dict | None:
    """{namespace: count} for the SAME cross-app query over the last 24 h.

    None when the query cannot run (ES error) — the caller then keeps the
    plain 7d verdict, so a failed recency read can never silence a warning.
    """
    import copy
    body = copy.deepcopy(auth_body)
    try:
        body["query"]["bool"]["filter"] = [{"range": {"@timestamp": {"gte": "now-24h"}}}]
        data = es.query(body)
        if not data:
            return None
        buckets = data.get("aggregations", {}).get("by_namespace", {}).get("buckets", [])
        return {b["key"]: int(b["doc_count"]) for b in buckets}
    except Exception:
        return None


def auth_burst_verdict(count_7d: int, count_24h) -> str:
    """'warn' or 'subsided' for a namespace over the 7d threshold.

    Unknown 24h count (None) -> 'warn' (fail toward surfacing). Otherwise warn
    only while the last-24h rate is at least the 7d bar's own daily rate, so
    a namespace that is still failing at >= 500/7 per day warns and a burst
    that has stopped does not keep paging for a week.
    """
    if count_7d <= AUTH_FAIL_7D_THRESHOLD:
        return "ok"
    if count_24h is None:
        return "warn"
    return "warn" if count_24h > AUTH_FAIL_7D_THRESHOLD / 7 else "subsided"


def _body_text(hit: dict) -> str:
    """Pull the log line out of a hit, whatever shape `body` arrived in.

    The previous inline expression was broken in BOTH branches -- it called
    .get("text") on a str in the true branch and chained
    .get("text").get("text") in the false branch, raising AttributeError either
    way. It never surfaced because it only runs when the attack-pattern query
    returns hits, and that query could not match anything until the
    match_phrase -> wildcard fix (2026-08-22). The first genuine detection
    would have crashed the whole security check.
    """
    b = (hit.get("_source") or {}).get("body")
    if isinstance(b, str):
        return b
    if isinstance(b, dict):
        t = b.get("text", "")
        if isinstance(t, str):
            return t
        if isinstance(t, dict):
            return str(t.get("text", ""))
    return ""


def s6_attack_patterns(es: ElasticPortForward) -> tuple[str, Findings, str]:
    section_header(6, "External Service Attack Pattern Analysis")
    f = Findings()

    body = {
        "size": 50,
        "track_total_hits": True,  # hits.total read below; caps at 10000 without it
        "query": {"bool": {"must": [
            {"term": {"resource.attributes.k8s.namespace.name": "network"}},
            # ANCHOR TO THE REQUEST SURFACE (2026-09-08, F-78ef4a34).
            #
            # These needles used to run against the whole log body of every pod
            # in `network`, which meant the ingress controller's OWN diagnostic
            # stdout counted as attacks: lines like
            #   Service "databases/phpmyadmin" does not have any active Endpoint
            #   ...gateway.envoyproxy.io/gatewayclass...
            # matched `phpMyAdmin` and `.env` respectively. All 45 hits in the
            # 2026-09-07 sweep were that — zero were client requests.
            #
            # The anchor is `x-envoy-origin-path`, NOT `:path`. Envoy Gateway's
            # default JSON access log has no `:path` key — verified against a
            # live log line, and measured over 24h in ns=network: `":path"`
            # matched 0 documents while `"x-envoy-origin-path"` matched 5908.
            # An earlier attempt at this fix used `":path"` and made the section
            # report BLIND (honest, because the control carried the same anchor)
            # but still measure nothing. Restricting to access-log entries is
            # the point: diagnostic stdout has no such field and can no longer
            # masquerade as an attack.
            _wc('"x-envoy-origin-path"'),
            {"bool": {"should": [
                _wc("../"),
                _wc("etc/passwd"),
                _wc("SELECT "),
                _wc("<script"),
                _wc("wp-login"),
                _wc(".env"),
                # `phpMyAdmin` REMOVED as a needle. _wc() wildcards the whole
                # JSON blob, and we HOST phpmyadmin.<domain> — so it matched our
                # own `:authority` on every ordinary request to that app and can
                # never be anything but a false positive here. Scanner traffic
                # probing /phpmyadmin still trips the path-based needles below.
                _wc("cmd.exe"),
                _wc("/bin/sh"),
                _wc("UNION SELECT"),
            ]}},
        ], "filter": {"range": {"@timestamp": {"gte": "now-24h"}}}}},
        "aggs": {"by_pod": {"terms": {"field": "resource.attributes.k8s.pod.name", "size": 10}}},
    }

    # Budget raised above the measured latency (F-510bd6d5): with the default
    # 15s the nine-wildcard query was killed at 40s on every attempt while the
    # indexer was healthy. _exec_search records the timeout-vs-unreachable
    # distinction; here a None is NOT MEASURED — never "no attacks".
    data = es.query(body, timeout=S6_ATTACK_QUERY_TIMEOUT_S)
    if data is None:
        f.add(WARNING, "Attack-pattern query did not complete (timed out or indexer "
                       "unreachable — see the DEGRADED line) — attack patterns NOT "
                       "MEASURED this run; a zero here would be a blind detector, "
                       "not a clean ingress")
        cprint(C.YELLOW, "  🟡 attack-pattern query did not complete — NOT MEASURED")
        return f.worst(), f, f.markdown()

    total = data["hits"]["total"]["value"]
    buckets = data.get("aggregations", {}).get("by_pod", {}).get("buckets", [])

    lines = [f"Attack pattern hits (24h): **{total}**\n"]
    if total == 0:
        # Control: "GET" in the ingress namespace returns ~214k when the shape
        # works. Without this, "no attack patterns" is unfalsifiable.
        # Control must carry the SAME anchor as the assertion, otherwise it
        # proves a different query than the one that returned zero.
        _ctl = _control_seen(es, [{"term": {"resource.attributes.k8s.namespace.name": "network"}},
                                  _wc('"x-envoy-origin-path"')],
                             "GET", "now-24h")
        if _ctl == 0:
            f.add(WARNING, "Attack-pattern assertion did NOT run — control query matched nothing, "
                           "so the zero is unproven (blind detector, not a clean ingress)")
            cprint(C.YELLOW, "  🟡 attack-pattern check is BLIND (control=0) — zero is unproven")
            lines.append("\n> Control query returned 0 — this section did not actually run.\n")
        else:
            cprint(C.GREEN, f"  🟢 No attack patterns in ingress logs (24h) (control={_ctl} — detector proven live)")
    else:
        for b in buckets:
            if b["doc_count"] > 100:
                f.add(CRITICAL, f"Active scanner: {b['doc_count']} attack patterns via `{b['key']}`")
                cprint(C.RED, f"  🔴 {b['doc_count']} hits via {b['key']}")
            else:
                f.add(WARNING, f"{b['doc_count']} attack patterns via `{b['key']}`")
                cprint(C.YELLOW, f"  🟡 {b['doc_count']} hits via {b['key']}")
        lines.append("Top ingress pods:\n")
        for b in buckets:
            lines.append(f"- {b['key']}: {b['doc_count']}\n")
        sample = [redact(_body_text(h)[:120]) for h in data["hits"]["hits"][:5]]
        lines.append("Sample requests:\n")
        for s in sample:
            lines.append(f"- `{s}`\n")

    # ─── P2.3: per-source-IP 4xx correlation from Envoy access logs ────────
    # REWRITTEN 2026-09-09. This aggregated on `cf_connecting_ip.keyword` and
    # range-filtered on `http.response.status_code`. NEITHER FIELD HAS EVER
    # EXISTED in this data stream, and after ingress-nginx was deleted
    # (2026-09-07, `ad1ea7c2`) nothing emits cf_connecting_ip at all. Verified
    # against live ES on 2026-09-09: `exists` on cf_connecting_ip = 0 docs,
    # downstream_remote_address = 0 docs, http.response.status_code = 0 docs,
    # body.text = 10000+. So the whole section matched nothing and produced
    # nothing.
    #
    # Worse than inert: its empty branch printed "cf_connecting_ip not yet
    # populated in ES (field will appear as fresh ingress logs index)" — a
    # permanently dead detector reported as benign rollout lag, so an operator
    # concludes "give it time", forever. That is the third rule of
    # docs/sops/audit-script-correctness.md: a non-result scored as a result.
    #
    # Envoy access logs arrive as a JSON STRING in `body.text`; the collector
    # does not parse them into fields, which is why no field-based aggregation
    # can work here. A terms agg is therefore impossible — the JSON is parsed
    # CLIENT-SIDE instead. The client IP is `downstream_remote_address` (NOT
    # x-forwarded-for: the external Gateway sets clientIPDetection.customHeader
    # CF-Connecting-IP, so x-forwarded-for is null on the large majority of
    # external requests), and it carries a `:port` suffix that must be stripped
    # or per-IP correlation fragments across ports. Corroborates the Wazuh
    # decoder port in `9d9dad86`, which strips the same suffix in a child
    # decoder.
    ip_body = {
        "size": 2000,
        "_source": ["body.text", "resource.attributes.k8s.deployment.name"],
        "query": {"bool": {"must": [
            {"term": {"resource.attributes.k8s.namespace.name": "network"}},
            {"term": {"resource.attributes.k8s.container.name": "envoy"}},
            # Narrows to 4xx before transfer. body.text is a non-analyzed
            # keyword, so a wildcard is the only option; anchored on the JSON
            # key so it is not a leading wildcard (~2s over 24h, measured).
            {"wildcard": {"body.text": '*"response_code":4*'}},
        ], "filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}]}}
    }
    ip_data = es.query(ip_body)

    def _client_ip(raw: str) -> str:
        """Strip the :port suffix Envoy appends. IPv6 keeps its bracket form."""
        if not raw:
            return ""
        if raw.startswith("["):                      # [::1]:443
            return raw.split("]")[0].lstrip("[")
        return raw.rsplit(":", 1)[0] if ":" in raw else raw

    def _is_public(ip: str) -> bool:
        try:
            import ipaddress
            return ipaddress.ip_address(ip).is_global
        except Exception:
            return False

    # per-IP 4xx counts, split by which Gateway saw them. Only envoy-external
    # carries real internet clients; envoy-internal is LAN-only, so an IP that
    # only ever appears there is a local probe, not an abuser.
    ext_counts: dict[str, int] = {}
    parsed_4xx = 0
    if ip_data:
        for h in ip_data.get("hits", {}).get("hits", []):
            src = h.get("_source", {})
            txt = (src.get("body", {}) or {}).get("text", "")
            try:
                doc = json.loads(txt)
            except Exception:
                continue
            rc = doc.get("response_code")
            if not (isinstance(rc, int) and 400 <= rc < 500):
                continue
            parsed_4xx += 1
            gw = (src.get("resource", {}).get("attributes", {}) or {}).get(
                "k8s.deployment.name", "")
            if gw != "envoy-external":
                continue
            ip = _client_ip(doc.get("downstream_remote_address") or "")
            if ip:
                ext_counts[ip] = ext_counts.get(ip, 0) + 1

    # Public sources are the abuse signal. Private sources on the external
    # Gateway are LAN clients and monitoring probes -- reported as context, and
    # deliberately NOT findings: on 2026-09-09 the top private source alone had
    # 62 4xx in 24h, so rating those would page on internal probe traffic.
    abusers = sorted(((ip, n) for ip, n in ext_counts.items()
                      if n > 50 and _is_public(ip)),
                     key=lambda t: -t[1])
    private_top = max((n for ip, n in ext_counts.items() if not _is_public(ip)),
                      default=0)

    if abusers:
        lines.append(f"\n**Per-source-IP abuse (24h, >50 4xx, public sources):** "
                     f"{len(abusers)} IPs\n")
        for ip, n in abusers[:10]:
            f.add(WARNING, f"Source IP `{redact(ip)}` triggered {n} 4xx responses (24h)")
            cprint(C.YELLOW, f"  🟡 {redact(ip)}: {n} 4xx responses")
            lines.append(f"- `{redact(ip)}`: {n} responses\n")
    elif parsed_4xx > 0:
        # CONTROL: we parsed real 4xx events, so the detector is demonstrably
        # wired to live data. A clean verdict here is a measurement, not a
        # silence -- which is exactly what the old branch could never say.
        cprint(C.GREEN, f"  🟢 No public-source 4xx abuse (>50/24h) "
                        f"(control={parsed_4xx} 4xx parsed, "
                        f"top private source={private_top} — detector proven live)")
        lines.append(f"\nPer-source-IP: no public source >50 4xx in 24h "
                     f"({parsed_4xx} 4xx events parsed).\n")
    elif ip_data is not None:
        # Query succeeded and returned no 4xx at all. Say so as a RESULT. This
        # is a real possible state (a genuinely quiet 24h), and it is reported
        # as such -- never as "the field has not populated yet".
        f.add(WARNING, "Per-source-IP 4xx correlation parsed 0 events in 24h — "
                       "verify Envoy access logs are still reaching ES")
        cprint(C.YELLOW, "  🟡 0 Envoy 4xx events parsed in 24h — either a very "
                         "quiet window or access-log ingestion has stopped")
    else:
        # The query itself did not complete. Previously this fell through every
        # branch above and printed NOTHING — an unmeasured sub-check that was
        # indistinguishable from a clean one. _exec_search has recorded the
        # DEGRADED reason; say it in the report too.
        cprint(C.YELLOW, "  🟡 per-source-IP 4xx correlation NOT MEASURED — query did not complete")
        lines.append("\nPer-source-IP 4xx correlation: NOT MEASURED (query did not complete).\n")

    return f.worst(), f, "\n".join(lines)


def s6a_error_rate_spikes(es: ElasticPortForward) -> tuple[str, Findings, str]:
    section_header(7, "Error Rate Spike Detection (ES)")
    f = Findings()
    lines: list[str] = []

    body = {
        "size": 0,
        "track_total_hits": True,  # hits.total read below; caps at 10000 without it
        "query": {"bool": {
            # Bracketed level tokens — `*[ERROR]*` not `*ERROR*` — so we don't
            # false-match coredns "NOERROR" DNS responses etc. body.text is a
            # non-analyzed keyword field, so substring wildcards are the only
            # option, but a *leading* wildcard over 7d full-scanned and timed
            # out (124s → reported ES "unavailable", finding F-28d48cd7). A 24h
            # window keeps it ~2s and is plenty for a 1h-vs-baseline spike check.
            "should": [
                {"wildcard": {"body.text": "*[ERROR]*"}},
                {"wildcard": {"body.text": "*[FATAL]*"}},
            ],
            "minimum_should_match": 1,
            "filter": [{"range": {"@timestamp": {"gte": "now-24h"}}}],
        }},
        "aggs": {
            "by_namespace": {
                "terms": {"field": "resource.attributes.k8s.namespace.name", "size": 20},
                "aggs": {
                    "last_1h": {"filter": {"range": {"@timestamp": {"gte": "now-1h"}}}},
                },
            },
        },
    }

    data = es.query(body)
    if data is None:
        f.add(WARNING, "Elasticsearch unavailable — skipping spike detection")
        cprint(C.YELLOW, "  🟡 Elasticsearch query failed")
        return f.worst(), f, f.markdown()

    total_24h = data["hits"]["total"]["value"]
    hourly_avg = total_24h / 24 if total_24h > 0 else 0  # 24-hour baseline
    buckets = data.get("aggregations", {}).get("by_namespace", {}).get("buckets", [])

    spiking = []
    for b in buckets:
        ns = b["key"]
        ns_total = b["doc_count"]
        ns_last_1h = b["last_1h"]["doc_count"]
        ns_hourly_avg = ns_total / 24
        if ns_hourly_avg > 0 and ns_last_1h > 3 * ns_hourly_avg and ns_last_1h > 10:
            spiking.append((ns, ns_last_1h, ns_hourly_avg))

    if spiking:
        lines.append(f"**Error rate spikes detected** (last 1h vs 24h hourly avg):\n")
        for ns, last_1h, avg in spiking:
            ratio = last_1h / avg if avg > 0 else 0
            f.add(WARNING, f"Error spike in `{ns}`: {last_1h} errors/1h vs {avg:.1f}/h avg ({ratio:.1f}x)")
            cprint(C.YELLOW, f"  🟡 Spike: {ns} — {last_1h} errors/h (avg {avg:.1f}/h, {ratio:.1f}x)")
            lines.append(f"- `{ns}`: {last_1h} errors/1h vs {avg:.1f}/h avg ({ratio:.1f}x)\n")
    else:
        cprint(C.GREEN, f"  🟢 No error rate spikes (total 24h errors: {total_24h}, avg {hourly_avg:.0f}/h)")
        lines.append(f"No spikes. Total 24h errors: {total_24h}, avg {hourly_avg:.0f}/h\n")

    lines.append(f.markdown())
    return f.worst(), f, "\n".join(lines)


def s7_rbac_pod_security() -> tuple[str, Findings, str]:
    section_header(8, "RBAC & Pod Security Audit")
    f = Findings()
    lines = []

    # Privileged containers in app namespaces
    INFRA_NS = {"kube-system", "storage", "monitoring", "network", "flux-system", "cert-manager"}
    # Workloads with legitimate need for privileged/root (hardware access, codec drivers, kernel features)
    # Reviewed 2026-04-18 — require privileged for /dev/dri, /dev/kvm, sysctls, etc.
    ACCEPTED_PRIVILEGED = {
        "databases/memgraph",             # init-sysctl (kernel tunables)
        "home-automation/frigate",        # GPU/Coral for object detection
        "home-automation/otbr",           # OpenThread Border Router — network interface manipulation (AR-009)
        "media/jellyfin",                 # HW-accelerated transcoding
        "media/makemkv",                  # Optical drive access
        "media/immich-machine-learning",  # OpenVINO iGPU (i915) — same rationale as jellyfin (AR-009)
    }
    ACCEPTED_ROOT_UID = {
        "ai/openclaw",                    # install-openclaw init container
        "ai/paperclip",                   # tools container
        "backup/icloud-docker-andrea",    # iCloud sync agent (requires root for keychain)
        "backup/icloud-docker-mu",        # iCloud sync agent (requires root for keychain)
        "home-automation/node-red",       # legacy image design
        "media/jellyfin",                 # same as privileged rationale
        "media/makemkv",                  # same as privileged rationale
        "media/immich-machine-learning",  # same as privileged rationale (iGPU)
        "databases/superset",             # apache/superset image default (runs as root)
        "databases/superset-celerybeat",  # same image
        "databases/superset-worker",      # same image
        "databases/superset-init-db",     # Helm hook Job — runs DB migrations as root
    }
    # Workloads with legitimate hostNetwork (mDNS/Matter/device discovery that
    # requires host network namespace — not a containerized service).
    # Reviewed 2026-04-18.
    ACCEPTED_HOST_NETWORK = {
        "home-automation/esphome",              # ESPHome mDNS + discovery
        "home-automation/home-assistant",       # HA integration discovery (mDNS, SSDP, Zeroconf)
        "home-automation/matter-server",        # Matter protocol requires host network
        "home-automation/music-assistant-server", # Cast/Chromecast discovery via mDNS
    }
    def _pod_base(ns_name: str) -> str:
        # Strip K8s pod suffix → `namespace/deployment`.
        # Try (in order) Deployment (`-<replicasethash>-<podhash>`),
        # then StatefulSet (`-0`/`-1`/...), then Job (`-<5-char-random>`).
        # First successful transformation wins so we don't over-strip name parts.
        import re
        for pat in (
            r"-[a-f0-9]{6,}-[a-z0-9]{5}$",   # Deployment: hex replicaset hash + 5-char suffix
            r"-\d+$",                         # StatefulSet: trailing index
            r"-[a-z0-9]{5}$",                 # Job: 5-char random suffix
        ):
            new = re.sub(pat, "", ns_name)
            if new != ns_name:
                return new
        return ns_name

    pods = kubectl_json("get pods -A")
    if pods:
        privileged: list[str] = []
        root_uid:   list[str] = []
        host_net:   list[str] = []
        for p in pods["items"]:
            ns   = p["metadata"]["namespace"]
            name = p["metadata"]["name"]
            pod_base = _pod_base(f"{ns}/{name}")
            spec = p["spec"]
            psc  = spec.get("securityContext", {})
            for c in spec.get("containers", []) + spec.get("initContainers", []):
                sc = c.get("securityContext", {})
                if sc.get("privileged") and ns not in INFRA_NS and pod_base not in ACCEPTED_PRIVILEGED:
                    privileged.append(f"`{ns}/{name}` ({c['name']})")
                uid = sc.get("runAsUser", psc.get("runAsUser"))
                if uid == 0 and ns not in INFRA_NS and pod_base not in ACCEPTED_ROOT_UID:
                    root_uid.append(f"`{ns}/{name}` ({c['name']})")
            if spec.get("hostNetwork") and ns not in INFRA_NS and pod_base not in ACCEPTED_HOST_NETWORK:
                host_net.append(f"`{ns}/{name}`")
            if spec.get("hostPID") and ns not in INFRA_NS:
                f.add(WARNING, f"hostPID: `{ns}/{name}`")

        if privileged:
            lines.append(f"**Privileged containers (non-infra namespaces):** {len(privileged)}\n")
            for p in privileged:
                f.add(WARNING, f"Privileged: {p}")
                cprint(C.YELLOW, f"  🟡 Privileged: {p}")
        else:
            cprint(C.GREEN, "  🟢 No privileged containers in app namespaces")

        if root_uid:
            lines.append(f"\n**Root uid=0 containers (non-infra namespaces):** {len(root_uid)}\n")
            for r in root_uid:
                f.add(WARNING, f"Root uid=0: {r}")
        else:
            cprint(C.GREEN, "  🟢 No root uid=0 in app namespaces")

        if host_net:
            lines.append(f"\n**hostNetwork (non-infra namespaces):** {', '.join(host_net)}\n")
        else:
            cprint(C.GREEN, "  🟢 No unexpected hostNetwork pods")

    # Stale debug/completed pods
    all_pods = kubectl_json("get pods -A")
    if all_pods:
        stale = []
        for p in all_pods["items"]:
            phase = p.get("status", {}).get("phase", "")
            name  = p["metadata"]["name"]
            ns    = p["metadata"]["namespace"]
            if phase in ("Succeeded", "Failed") and "debugger" in name:
                stale.append(f"`{ns}/{name}`")
        if stale:
            for s in stale:
                f.add(WARNING, f"Stale debug pod: {s}")
                cprint(C.YELLOW, f"  🟡 Stale: {s}")
        else:
            cprint(C.GREEN, "  🟢 No stale debug pods")

    # AR-023 (security/wazuh-) and AR-026 (security/falco-) exist specifically
    # to accept the privileged/root findings for the security-namespace SIEM/IDS
    # tooling itself (falco needs kernel module access, wazuh-agent needs host
    # telemetry) — this section just never wired up suppression, unlike s3/s9.
    f.suppress_accepted(_ACCEPTED_RISKS)
    lines.append(f.markdown())
    return f.worst(), f, "\n".join(lines)


def s8_external_exposure() -> tuple[str, Findings, str]:
    section_header(9, "External Exposure Inventory")
    f = Findings()
    domain = _sensitive.get("DOMAIN", "")

    # 2026-09-08: reads HTTPRoutes as well as Ingresses (F-6fb6c6bf / F-92b55a68).
    # This section enumerated Ingresses only. After the Envoy Gateway migration
    # deleted the last one it scored GREEN — "0 external ingresses, all
    # expected" — on a cluster with 25 externally-routed hostnames. Every
    # assertion below (unexpected exposure, off-domain host, DNS traceability)
    # was passing vacuously against an empty set, which is the worst possible
    # failure for an exposure inventory: it is silent and it looks clean.
    ingresses = kubectl_json("get ingress -A")
    routes = kubectl_json("get httproute -A")
    external: list[str] = []
    ext_hosts: list[tuple[str, str, str]] = []   # (ns, name, host)

    if ingresses:
        for i in ingresses["items"]:
            if i["spec"].get("ingressClassName") == "external":
                ns    = i["metadata"]["namespace"]
                name  = i["metadata"]["name"]
                hosts = [r.get("host", "") for r in i["spec"].get("rules", [])]
                external.append(f"`{ns}/{name}`: {[redact(h) for h in hosts]}")
                ext_hosts += [(ns, name, h) for h in hosts if h]

    # An HTTPRoute is externally reachable iff it attaches to envoy-external.
    if routes:
        for r in routes["items"]:
            parents = {(p.get("name") or "") for p in (r["spec"].get("parentRefs") or [])}
            if "envoy-external" not in parents:
                continue
            ns    = r["metadata"]["namespace"]
            name  = r["metadata"]["name"]
            # Plumbing, not an app: the cluster-wide https-redirect carries no
            # hostname and only 301s, and the …-authentik-outpost routes are
            # callback paths. Counting them as "unexpected external exposure"
            # would raise criticals for objects with no attack surface.
            if name == "https-redirect" or name.endswith("-authentik-outpost"):
                continue
            hosts = [h for h in (r["spec"].get("hostnames") or []) if h]
            external.append(f"`{ns}/{name}`: {[redact(h) for h in hosts]}")
            ext_hosts += [(ns, name, h) for h in hosts]

    # BLINDNESS GUARD. Zero routable objects of EITHER kind means the query
    # broke, not that nothing is exposed — and every check below would pass.
    if not ingresses and not routes:
        f.add(WARNING, "External exposure inventory did NOT run — no Ingress and no "
                       "HTTPRoute could be read, so the empty result proves nothing")
        cprint(C.YELLOW, "  🟡 exposure inventory is BLIND (0 objects of either kind)")

    # Known accepted externals — list lives in security_check_acceptances.py
    # (one focused file for all whitelist edits; each entry there has the
    # matching AR-ID inline).
    ACCEPTED = EXTERNAL_INGRESS_ACCEPTED

    for entry in external:
        name_part = entry.split("/")[1].split("`")[0]
        if name_part not in ACCEPTED:
            f.add(CRITICAL, f"Unexpected external exposure: {entry}")
            cprint(C.RED, f"  🔴 Unexpected: {entry}")

    cprint(C.GREEN if f.worst() == OK else C.YELLOW,
           f"  {'🟢' if f.worst() == OK else '🟡'} {len(external)} external routes/ingresses "
           f"({'all expected' if f.worst() == OK else 'review above'})")

    # LoadBalancer services
    svcs_raw = kubectl("get svc -A --field-selector spec.type=LoadBalancer "
                       "--no-headers 2>/dev/null")
    lines = [
        f"**External ingresses:** {len(external)}\n\n",
        "\n".join(f"- {e}" for e in sorted(external)) + "\n\n",
        f"**LoadBalancer services:** {len(svcs_raw.splitlines())}\n",
    ]

    # --- Cloudflare-tunnel ↔ external-ingress drift check --------------------
    # The Cloudflared config (`kubernetes/apps/network/external/cloudflared/
    # configs/config.yaml`) routes both `${SECRET_DOMAIN}` and `*.${SECRET_DOMAIN}`
    # at the cluster's external-ingress. So tunnel-side hostname routing is
    # wildcard. The meaningful drift is at the DNS layer:
    #   - Every external ingress hostname should resolve to a Cloudflare proxy IP
    #     (which means a Cloudflare DNS record exists pointing at the tunnel)
    #   - the external-dns target annotation (GA key, alpha fallback — see
    #     extdns_target()) must
    #     point at `external.${SECRET_DOMAIN}` (or be absent if the wildcard
    #     CNAME absorbs it — but we want explicit annotation for traceability)
    # A hostname registered in K8s but missing a DNS record = unreachable
    # (silent regression); a DNS record without a matching ingress = dangling
    # subdomain (subdomain-takeover risk).
    #
    # We don't query Cloudflare API here (no token in audit context). We do:
    # 1. Verify every external ingress hostname is under SECRET_DOMAIN
    # 2. Verify every external ingress carries an external-dns target annotation
    # 3. (Best-effort) DNS-resolve each hostname and check it's a Cloudflare IP
    if ingresses or routes:
        misconfigured: list[str] = []
        missing_extdns: list[str] = []

        for ns, name, host in off_domain_routes(ext_hosts, domain, ACCEPTED):
            misconfigured.append(f"`{ns}/{name}`: host {redact(host)} not under SECRET_DOMAIN")

        # DNS TRACEABILITY MOVED TO THE GATEWAY. For --source=gateway-httproute,
        # external-dns reads the target from the PARENT GATEWAY and silently
        # IGNORES the same annotation on a route. Asserting it per-route would
        # now flag all 25 external routes as misconfigured while the real
        # single point of failure — the Gateway losing its annotation — would
        # go unnoticed. Verified the hard way on 2026-09-07: a route carrying
        # the annotation still had its record published to the RFC1918 gateway
        # IP and the hostname went dark.
        if routes:
            gw = kubectl_json("get gateway -n network envoy-external")
            gw_ann = ((gw or {}).get("metadata", {}) or {}).get("annotations", {}) or {}
            if not extdns_target(gw_ann):
                missing_extdns.append("`network/envoy-external` Gateway (all external routes inherit from it)")

        # Ingresses, if any are reintroduced, still carry it per-object.
        if ingresses:
            for i in ingresses["items"]:
                if i["spec"].get("ingressClassName") != "external":
                    continue
                ann = i["metadata"].get("annotations", {}) or {}
                if not extdns_target(ann):
                    missing_extdns.append(f"`{i['metadata']['namespace']}/{i['metadata']['name']}`")

        if misconfigured:
            for entry in misconfigured:
                f.add(CRITICAL, f"External ingress with off-domain host: {entry}")
                cprint(C.RED, f"  🔴 Off-domain external ingress: {entry}")
        if missing_extdns:
            for entry in missing_extdns:
                f.add(WARNING, f"External ingress missing external-dns target annotation: {entry}")
                cprint(C.YELLOW, f"  🟡 Missing external-dns annotation: {entry}")

        if not misconfigured and not missing_extdns:
            cprint(C.GREEN, f"  🟢 All {len(external)} external routes/ingresses are domain-bound + DNS-tracked")

        lines.append(f"\n**Drift check:** "
                     f"{len(misconfigured)} off-domain, "
                     f"{len(missing_extdns)} missing external-dns target.\n")

    return f.worst(), f, "\n".join(lines)


CERT_MANAGER_NAME_ANNOTATION = "cert-manager.io/certificate-name"


def _orphaned_cert_secrets(secret_items: list, cert_items: list):
    """Pair cert-manager-annotated TLS Secrets with the Certificates issuing them.

    Returns (orphans, annotated_count, certificate_count), or None when either
    population is EMPTY. This cluster always has at least the wildcard
    Certificate and its Secret, so an empty side means the LISTING failed
    (RBAC, CRD absent, a wrong field selector) — not that there is nothing to
    check — and the caller must report NOT MEASURED, never "0 orphans".

    An orphan is an annotated Secret with NO Certificate in the SAME namespace
    whose spec.secretName names it. Namespace-scoped on purpose: the seven
    2026-09-13 orphans (F-3201fe14) were leftovers of deleted Certificates,
    and a same-named Certificate in another namespace does not renew them —
    the wildcard exists as one Certificate per namespace precisely because
    cert-manager does not cross that boundary.
    """
    annotated = [s for s in secret_items
                 if CERT_MANAGER_NAME_ANNOTATION in
                 ((s.get("metadata") or {}).get("annotations") or {})]
    if not annotated or not cert_items:
        return None
    issued = {((c.get("metadata") or {}).get("namespace"),
               (c.get("spec") or {}).get("secretName"))
              for c in cert_items}
    orphans = []
    for s in annotated:
        md = s.get("metadata") or {}
        if (md.get("namespace"), md.get("name")) in issued:
            continue
        orphans.append({
            "namespace": md.get("namespace", "?"),
            "name": md.get("name", "?"),
            "certificate_name": md["annotations"][CERT_MANAGER_NAME_ANNOTATION],
            "tls_crt": (s.get("data") or {}).get("tls.crt", ""),
        })
    return orphans, len(annotated), len(cert_items)


def _cert_not_after(tls_crt_b64: str) -> str:
    """notAfter of a base64-encoded PEM via openssl, or "?" — never raises."""
    try:
        import base64
        pem = base64.b64decode(tls_crt_b64 or "")
        r = subprocess.run("openssl x509 -noout -enddate", input=pem, shell=True,
                           capture_output=True, timeout=10)
        m = re.search(rb"notAfter=(.*)", r.stdout)
        return m.group(1).decode().strip() if m else "?"
    except Exception:  # noqa: BLE001
        return "?"


def _s9_orphaned_cert_secrets(f: "Findings", lines: list[str],
                              tls_items, cert_items, domain: str = "") -> None:
    """Orphaned cert-manager TLS Secret detector (F-d4039dd2).

    A Secret still carrying `cert-manager.io/certificate-name` after its
    Certificate was deleted keeps serving until notAfter and then lapses with
    nothing to renew it — the F-3201fe14 class, which was found by hand during
    a maintenance window because nothing here looked. Pairing is done by
    _orphaned_cert_secrets; this wrapper only reports.
    """
    dashed = domain.replace(".", "-") if domain else ""

    def _safe(name: str) -> str:
        return name.replace(dashed, "[DOMAIN]") if dashed else name

    if tls_items is None or cert_items is None:
        # kubectl_json already recorded WHICH listing failed as DEGRADED.
        cprint(C.YELLOW, "  🟡 orphaned cert-manager Secret check NOT MEASURED (a listing failed)")
        lines.append("Orphaned cert-manager TLS Secrets: NOT MEASURED — Secret or "
                     "Certificate listing failed\n")
        return
    secrets = tls_items.get("items", []) if isinstance(tls_items, dict) else []
    certs = cert_items.get("items", []) if isinstance(cert_items, dict) else []
    res = _orphaned_cert_secrets(secrets, certs)
    if res is None:
        n_annot = sum(1 for s in secrets if CERT_MANAGER_NAME_ANNOTATION in
                      ((s.get("metadata") or {}).get("annotations") or {}))
        DEGRADED.record(_scope(), "cert-manager Secret<->Certificate pairing",
                        f"empty population: {n_annot} annotated TLS Secrets, "
                        f"{len(certs)} Certificates — the wildcard alone should give 1/1, "
                        f"so a listing is broken")
        cprint(C.YELLOW, f"  🟡 orphaned-Secret check NOT MEASURED — empty population "
                         f"({n_annot} annotated Secrets, {len(certs)} Certificates)")
        lines.append(f"Orphaned cert-manager TLS Secrets: NOT MEASURED — empty population "
                     f"({n_annot} annotated Secrets, {len(certs)} Certificates)\n")
        return
    orphans, n_annot, n_cert = res
    if orphans:
        for o in orphans:
            ref = _safe(f"{o['namespace']}/{o['name']}")
            f.add(WARNING, f"Orphaned cert-manager TLS Secret `{ref}` — annotated with "
                           f"certificate-name `{_safe(o['certificate_name'])}` but no "
                           f"Certificate in `{o['namespace']}` issues it; it lapses "
                           f"unrenewed at notAfter {_cert_not_after(o['tls_crt'])}")
            cprint(C.YELLOW, f"  🟡 orphaned cert-manager Secret: {ref}")
        lines.append(f"Orphaned cert-manager TLS Secrets: **{len(orphans)}** "
                     f"(of {n_annot} annotated; {n_cert} Certificates)\n")
    else:
        cprint(C.GREEN, f"  🟢 No orphaned cert-manager TLS Secrets ({n_annot} annotated "
                        f"<-> {n_cert} Certificates — control: both populations non-empty)")
        lines.append(f"Orphaned cert-manager TLS Secrets: **0** ({n_annot} annotated "
                     f"Secrets <-> {n_cert} Certificates)\n")


def s9_certificates() -> tuple[str, Findings, str]:
    section_header(10, "Certificate Integrity")
    f = Findings()
    domain = _sensitive.get("DOMAIN", "")
    lines = []

    # cert-manager TLS secret (domain dots become dashes in cert-manager secret names)
    secret_name = f"{domain.replace('.', '-')}-production-tls"
    raw = kubectl(f"get secret {secret_name} -n cert-manager "
                  "-o jsonpath='{.data.tls\\.crt}'")
    if raw:
        import base64, ssl
        try:
            cert_der = base64.b64decode(raw.strip("'"))
            import subprocess as sp
            result = sp.run(
                "openssl x509 -noout -dates -issuer",
                input=cert_der, shell=True, capture_output=True,
            )
            cert_text = result.stdout.decode()
            not_after_m = re.search(r'notAfter=(.*)', cert_text)
            # Match both `O = Foo` (LDAP-style, with spaces) and `/O=Foo` (OpenSSL oneline)
            issuer_m    = re.search(r'(?:O\s*=\s*|/O=)([^,/\n]+)', cert_text)
            not_after   = not_after_m.group(1).strip() if not_after_m else "?"
            issuer      = issuer_m.group(1).strip()    if issuer_m    else "?"

            from datetime import datetime, timezone
            expiry = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
            days   = (expiry - datetime.now(timezone.utc)).days

            if days < 0:
                f.add(CRITICAL, f"Wildcard cert EXPIRED ({not_after})")
                cprint(C.RED, f"  🔴 EXPIRED: {not_after}")
            elif days < 14:
                f.add(CRITICAL, f"Wildcard cert expires in {days}d — auto-renewal may be broken")
                cprint(C.RED, f"  🔴 Expires in {days}d")
            else:
                cprint(C.GREEN, f"  🟢 Wildcard cert valid: {days}d remaining, issuer={issuer}")

            if "Let's Encrypt" not in issuer:
                f.add(WARNING, f"Unexpected certificate issuer: `{issuer}`")

            lines.append(f"Wildcard cert: **{days} days remaining** | issuer: {issuer} | expires: {not_after}\n")
        except Exception as e:
            f.add(WARNING, f"Could not parse certificate: {e}")
    else:
        f.add(WARNING, "Could not retrieve wildcard TLS secret")
        cprint(C.YELLOW, "  🟡 Could not retrieve wildcard TLS secret")

    # TLS secrets status + orphaned cert-manager Secrets (F-d4039dd2). One
    # JSON listing serves both; the old --no-headers count stays as the
    # fallback so a JSON failure does not also lose the count.
    tls_items = kubectl_json("get secret -A --field-selector type=kubernetes.io/tls")
    cert_items = kubectl_json("get certificate -A")
    if isinstance(tls_items, dict):
        tls_count = len(tls_items.get("items", []))
    else:
        tls_secrets = kubectl("get secret -A --field-selector type=kubernetes.io/tls --no-headers 2>/dev/null")
        tls_count = len([l for l in tls_secrets.splitlines() if l.strip()])
    lines.append(f"TLS secrets in cluster: {tls_count}\n")
    cprint(C.GREEN, f"  🟢 {tls_count} TLS secrets present")

    _s9_orphaned_cert_secrets(f, lines, tls_items, cert_items, domain)

    return f.worst(), f, "\n".join(lines)


# ---------------------------------------------------------------------------
# Flux source hygiene (F-e805174a)
#
# Every Flux-source problem found on 2026-09-11 was found BY HAND, twice: a
# chart index fetched over cleartext http, seven sources with zero consumers
# (six stranded by traceable commits), and a HelmRepository hosted under a
# personal GitHub account. Nothing in this audit asked any of the three
# questions. The cost of the missing detector was measured the same day: a
# chart-index 404 blocked cluster-apps cluster-wide for ~90 minutes, because
# every source sits inside the cluster-meta health gate
# (docs/sops/flux-chart-source-pinning.md §7).
#
# Three questions, each behind a CONTROL so a zero means "checked and clean"
# and never "the query broke" (docs/sops/audit-script-correctness.md):
#
#   scheme      https:// or oci:// (ssh for git); never http://. Control: the
#               inventory itself must be non-empty for every kind the CRDs
#               serve — an empty list is NOT MEASURED, not clean.
#   consumers   at least one HelmRelease / Flux Kustomization / HelmChart /
#               ImageUpdateAutomation references the source, or the operator
#               has accepted it as staged — an accepted_risks needle on the
#               finding title, the house allow-list with a review date. Control:
#               the root GitRepository flux-system MUST resolve consumers; a
#               resolver that cannot see the root's ~140 references is broken,
#               and no "unreferenced" verdict from it is trusted.
#   ownership   a GitHub-hosted source whose owner is a personal USER account
#               (asked of the GitHub API, never guessed from the name) is
#               flagged: with verify=false on every source and `default`-type
#               HelmRepositories unable to cosign at all, account ownership is
#               the ENTIRE provenance story, and a renamed or deleted personal
#               account leaves its namespace claimable. Control: the oracle must
#               classify two known accounts (`octocat` → User, `fluxcd` →
#               Organization) before any answer of its is used; otherwise the
#               ownership half is NOT MEASURED. Our own account — the owner of
#               the root GitRepository's URL — is exempt: we are that person.
#
# A fourth rule comes from the SOP the same finding produced: a GitRepository
# that tracks a mutable branch with no commit/tag pin swaps content with no
# git diff (Shape D). The root sync source is exempt by identity — tracking
# main IS its job.
#
# Objects are read LIVE through the same kubectl path this section already
# uses, so a source applied out-of-band is seen; the repo's manifests are
# read too, and a live source declared in no manifest is itself a finding.
# The classifier is pure and is exercised in
# runbooks/tests/test-flux-source-hygiene.py over the REAL repo manifests.
# ---------------------------------------------------------------------------
_FLUX_SOURCE_KINDS = ("HelmRepository", "OCIRepository", "GitRepository", "Bucket")
_FLUX_SOURCE_RESOURCES = (
    "helmrepositories.source.toolkit.fluxcd.io",
    "ocirepositories.source.toolkit.fluxcd.io",
    "gitrepositories.source.toolkit.fluxcd.io",
    "buckets.source.toolkit.fluxcd.io",
)
_FLUX_CONSUMER_KINDS = ("HelmRelease", "Kustomization", "HelmChart", "ImageUpdateAutomation")
_FLUX_CONSUMER_RESOURCES = (
    "helmreleases.helm.toolkit.fluxcd.io",
    "kustomizations.kustomize.toolkit.fluxcd.io",
    "helmcharts.source.toolkit.fluxcd.io",
    "imageupdateautomations.image.toolkit.fluxcd.io",
)
_FLUX_ROOT_SOURCE = ("GitRepository", "flux-system", "flux-system")
_FLUX_OK_SCHEMES = frozenset({"https", "oci", "ssh"})
_GITHUB_OWNER_CONTROLS = {"octocat": "User", "fluxcd": "Organization"}
_FLUX_INSTANCE_VALUES = Path("kubernetes/apps/flux-system/flux-operator/instance/helm-values.yaml")
_URL_RE = re.compile(r"^(?P<scheme>[a-z][a-z0-9+.-]*)://(?:[^@/]+@)?(?P<host>[^/:]+)(?::\d+)?(?:/(?P<path>.*))?$", re.I)
_SCP_URL_RE = re.compile(r"^(?:[^@]+@)?(?P<host>[^:/]+):(?P<path>.*)$")


def flux_source_key(obj: dict) -> tuple[str, str, str]:
    md = obj.get("metadata") or {}
    return (str(obj.get("kind") or ""), str(md.get("namespace") or ""), str(md.get("name") or ""))


def flux_consumer_ref(obj: dict) -> tuple[str, str | None, str] | None:
    """(kind, namespace-or-None, name) of the source a consumer points at.

    A HelmRelease points through `chart.spec.sourceRef` or `chartRef`; the
    other kinds through `sourceRef`. The namespace defaults to the consumer's
    own when the ref omits it; None when neither is known (a repo manifest
    whose namespace comes from its Flux Kustomization's targetNamespace).
    """
    spec = obj.get("spec") or {}
    kind = obj.get("kind")
    ref = None
    if kind == "HelmRelease":
        ref = ((spec.get("chart") or {}).get("spec") or {}).get("sourceRef") or spec.get("chartRef")
    elif kind in ("Kustomization", "HelmChart", "ImageUpdateAutomation"):
        ref = spec.get("sourceRef")
    if not isinstance(ref, dict) or not ref.get("kind") or not ref.get("name"):
        return None
    ns = ref.get("namespace") or (obj.get("metadata") or {}).get("namespace") or None
    return (str(ref["kind"]), str(ns) if ns else None, str(ref["name"]))


def url_scheme(url: str) -> str:
    u = (url or "").strip()
    m = _URL_RE.match(u)
    if m:
        return m.group("scheme").lower()
    return "ssh" if _SCP_URL_RE.match(u) and "@" in u else ""


def github_owner_of(url: str) -> str | None:
    """The GitHub account owning `url`'s namespace; None when not GitHub-hosted."""
    u = (url or "").strip()
    m = _URL_RE.match(u) or _SCP_URL_RE.match(u)
    if not m:
        return None
    host = m.group("host").lower()
    segs = [s for s in (m.group("path") or "").split("/") if s]
    if host in ("github.com", "ghcr.io", "raw.githubusercontent.com"):
        return segs[0].lower() if segs else None
    if host.endswith(".github.io"):
        return host[: -len(".github.io")]
    return None


_github_owner_type_cache: dict[str, str | None] = {}


def _github_owner_type(owner: str) -> str | None:
    """'User' | 'Organization' from the GitHub API, None when it did not answer."""
    if owner in _github_owner_type_cache:
        return _github_owner_type_cache[owner]
    headers = {"User-Agent": "homelab-security-check/1.0",
               "Accept": "application/vnd.github+json"}
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    url = "https://api.github.com/users/" + urllib.parse.quote(owner, safe="")
    answer: str | None = None
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as r:
            t = json.load(r).get("type")
            answer = t if t in ("User", "Organization") else None
    except Exception:  # noqa: BLE001 — 404, 403 rate limit, network: all "no answer"
        answer = None
    _github_owner_type_cache[owner] = answer
    return answer


def flux_source_hygiene(sources: list[dict], consumers: list[dict], *,
                        owner_type, self_owners: set[str] | None = None) -> dict:
    """Pure classifier. `owner_type(owner) -> 'User'|'Organization'|None`."""
    from collections import Counter
    keys = [flux_source_key(s) for s in sources]
    by_kind = Counter(k[0] for k in keys)
    consumer_counts: dict[tuple[str, str, str], int] = {k: 0 for k in keys}
    unresolved_refs = 0
    for c in consumers:
        ref = flux_consumer_ref(c)
        if ref is None:
            continue
        rk, rns, rn = ref
        hit = False
        for k in keys:
            # k[1] == "": a repo source manifest whose namespace comes from its
            # Flux Kustomization's targetNamespace (app-local OCIRepository,
            # e.g. office/paperless-ngx since c43ffde8b) — it matches a
            # consumer in any namespace, same rule as the declared-vs-live
            # matcher. Without this the consumer's explicit namespace never
            # equals "" and the source reads as unreferenced (false positive).
            if k[0] == rk and k[2] == rn and (rns is None or not k[1] or rns == k[1]):
                consumer_counts[k] += 1
                hit = True
        if not hit:
            unresolved_refs += 1
    root_present = _FLUX_ROOT_SOURCE in consumer_counts
    root_consumers = consumer_counts.get(_FLUX_ROOT_SOURCE, 0)
    resolver_ok = root_present and root_consumers > 0

    http, odd_scheme, branch_tracking = [], [], []
    for s, k in zip(sources, keys):
        url = str((s.get("spec") or {}).get("url") or "")
        scheme = url_scheme(url)
        if scheme == "http":
            http.append((k, url))
        elif scheme not in _FLUX_OK_SCHEMES:
            odd_scheme.append((k, scheme or "(none)", url))
        if k[0] == "GitRepository" and k != _FLUX_ROOT_SOURCE:
            ref = (s.get("spec") or {}).get("ref") or {}
            if isinstance(ref, dict) and ref.get("branch") and not any(
                    ref.get(x) for x in ("commit", "tag", "semver", "name")):
                branch_tracking.append((k, str(ref["branch"])))

    # Ownership — controls first; without them nothing below is trusted.
    controls = {c: owner_type(c) for c in _GITHUB_OWNER_CONTROLS}
    oracle_ok = all(controls[c] == want for c, want in _GITHUB_OWNER_CONTROLS.items())
    if self_owners is None:
        self_owners = set()
        for s, k in zip(sources, keys):
            if k == _FLUX_ROOT_SOURCE:
                o = github_owner_of(str((s.get("spec") or {}).get("url") or ""))
                if o:
                    self_owners.add(o)
    owner: dict = {"oracle_ok": oracle_ok, "controls": controls, "personal": [],
                   "org": [], "self": [], "not_github": [], "unknown": [],
                   "self_owners": sorted(self_owners)}
    for s, k in zip(sources, keys):
        o = github_owner_of(str((s.get("spec") or {}).get("url") or ""))
        if o is None:
            owner["not_github"].append(k)
        elif o in self_owners:
            owner["self"].append((k, o))
        elif not oracle_ok:
            owner["unknown"].append((k, o))
        else:
            t = owner_type(o)
            if t == "User":
                owner["personal"].append((k, o))
            elif t == "Organization":
                owner["org"].append((k, o))
            else:
                owner["unknown"].append((k, o))

    return {
        "sources": len(sources), "by_kind": dict(by_kind), "consumers": len(consumers),
        "consumer_counts": consumer_counts, "unresolved_refs": unresolved_refs,
        "root_present": root_present, "root_consumers": root_consumers,
        "resolver_ok": resolver_ok,
        "unreferenced": [k for k, n in consumer_counts.items() if n == 0] if resolver_ok else [],
        "http": http, "odd_scheme": odd_scheme, "branch_tracking": branch_tracking,
        "owner": owner,
    }


def _flux_objects_live(resources: tuple[str, ...]) -> list[dict] | None:
    """Every object of the given API resources, or None when any read failed."""
    items: list[dict] = []
    for r in resources:
        data = kubectl_json(f"get {r} -A")
        if not isinstance(data, dict):
            return None          # kubectl_json already recorded the gap
        items.extend(i for i in data.get("items", []) if isinstance(i, dict))
    return items


def flux_objects_from_repo(root: Path) -> tuple[list[dict], list[dict], dict]:
    """(sources, consumers, stats) declared under `root`/kubernetes.

    The root sync GitRepository is not a manifest — flux-operator generates it
    from the FluxInstance `sync:` block — so it is synthesised from that file
    and tagged `_synthesized_from`. `stats` carries the parse failures: a
    reader that skips files silently would turn a YAML error into "no such
    source", which is the false-zero class this whole section exists to
    avoid.
    """
    import yaml
    sources: list[dict] = []
    consumers: list[dict] = []
    stats = {"files": 0, "parse_failures": [], "docs": 0}
    for p in sorted((root / "kubernetes").rglob("*.yaml")):
        if p.name.endswith(".sops.yaml"):
            continue
        stats["files"] += 1
        try:
            docs = list(yaml.safe_load_all(p.read_text(encoding="utf-8", errors="replace")))
        except Exception as e:  # noqa: BLE001
            stats["parse_failures"].append(f"{p.relative_to(root)}: {type(e).__name__}")
            continue
        for d in docs:
            if not isinstance(d, dict) or not isinstance(d.get("kind"), str):
                continue
            stats["docs"] += 1
            api = str(d.get("apiVersion") or "")
            kind = d["kind"]
            if kind in _FLUX_SOURCE_KINDS and api.startswith("source.toolkit.fluxcd.io"):
                sources.append(d)
            elif kind == "Kustomization" and api.startswith("kustomize.toolkit.fluxcd.io"):
                consumers.append(d)
            elif kind == "HelmRelease" and api.startswith("helm.toolkit.fluxcd.io"):
                consumers.append(d)
            elif kind in ("HelmChart", "ImageUpdateAutomation"):
                consumers.append(d)
    fi = root / _FLUX_INSTANCE_VALUES
    if fi.is_file():
        try:
            vals = yaml.safe_load(fi.read_text(encoding="utf-8")) or {}
            sync = ((vals.get("instance") or {}).get("sync") or {})
            if sync.get("kind") == "GitRepository" and sync.get("url"):
                sources.append({
                    "apiVersion": "source.toolkit.fluxcd.io/v1", "kind": "GitRepository",
                    "metadata": {"name": _FLUX_ROOT_SOURCE[2], "namespace": _FLUX_ROOT_SOURCE[1]},
                    "spec": {"url": sync["url"], "ref": {"name": sync.get("ref")}},
                    "_synthesized_from": str(_FLUX_INSTANCE_VALUES),
                })
        except Exception as e:  # noqa: BLE001
            stats["parse_failures"].append(f"{_FLUX_INSTANCE_VALUES}: {type(e).__name__}")
    return sources, consumers, stats


def _fmt_key(k: tuple[str, str, str]) -> str:
    return f"{k[0]}/{k[1]}/{k[2]}"


def flux_source_declared(live_key: tuple[str, str, str],
                         repo_keys: set[tuple[str, str, str]]) -> bool:
    """Is the live source declared by a repo manifest?

    An app-local manifest usually carries NO `metadata.namespace` — the Flux
    Kustomization's `targetNamespace` injects it at apply time (the
    k8s-gateway OCIRepository is the live instance) — so a repo key with an
    empty namespace matches on kind+name alone. A repo key WITH a namespace
    must match it exactly. Measured before this rule existed: the first live
    run reported the k8s-gateway source as "live-only", a false positive.
    """
    kind, ns, name = live_key
    return any(rk == kind and rn == name and (rns == "" or rns == ns)
               for rk, rns, rn in repo_keys)


def _s10_flux_source_hygiene(f: Findings, checks: list[str]) -> None:
    sources = _flux_objects_live(_FLUX_SOURCE_RESOURCES)
    consumers = _flux_objects_live(_FLUX_CONSUMER_RESOURCES)
    if sources is None or consumers is None:
        checks.append(f"{WARNING} Flux source hygiene NOT MEASURED — kubectl inventory failed")
        cprint(C.YELLOW, "  🟡 Flux source hygiene NOT MEASURED (kubectl inventory failed)")
        return
    if not sources or not any(c.get("kind") == "HelmRelease" for c in consumers) \
            or not any(c.get("kind") == "Kustomization" for c in consumers):
        DEGRADED.record(_scope(), "Flux source inventory",
                        f"{len(sources)} sources / {len(consumers)} consumers read — an "
                        f"empty inventory is a broken query, not a clean cluster")
        checks.append(f"{WARNING} Flux source hygiene NOT MEASURED — empty inventory")
        cprint(C.YELLOW, "  🟡 Flux source hygiene NOT MEASURED (empty inventory)")
        return

    hyg = flux_source_hygiene(sources, consumers, owner_type=_github_owner_type)
    kinds = ", ".join(f"{n} {k}" for k, n in sorted(hyg["by_kind"].items()))
    cprint(C.CYAN, f"  · Flux sources: {hyg['sources']} ({kinds}); {hyg['consumers']} consumers; "
                   f"root `{_fmt_key(_FLUX_ROOT_SOURCE)}` referenced by {hyg['root_consumers']}")

    # scheme
    for k, url in hyg["http"]:
        f.add(CRITICAL, f"Flux source `{_fmt_key(k)}` fetches over cleartext http "
                        f"({url}) — chart bytes can be swapped in transit; move it "
                        f"to https:// or oci://")
        cprint(C.RED, f"  🔴 cleartext http source: {_fmt_key(k)}")
    for k, scheme, url in hyg["odd_scheme"]:
        f.add(WARNING, f"Flux source `{_fmt_key(k)}` uses scheme `{scheme}` "
                       f"({url}) — expected https, oci or ssh")
        cprint(C.YELLOW, f"  🟡 unexpected scheme `{scheme}`: {_fmt_key(k)}")
    if not hyg["http"] and not hyg["odd_scheme"]:
        checks.append(f"{OK} Flux sources: all {hyg['sources']} use https/oci/ssh")
        cprint(C.GREEN, f"  🟢 all {hyg['sources']} Flux sources use https/oci/ssh")

    # consumers (gated on the resolver control)
    if not hyg["resolver_ok"]:
        DEGRADED.record(_scope(), "Flux consumer resolver",
                        f"root {_fmt_key(_FLUX_ROOT_SOURCE)} "
                        f"{'absent' if not hyg['root_present'] else 'resolved 0 consumers'} — "
                        f"unreferenced-source verdicts not trusted")
        checks.append(f"{WARNING} Flux unreferenced-source check NOT MEASURED (resolver control failed)")
        cprint(C.YELLOW, "  🟡 unreferenced-source check NOT MEASURED — resolver control failed")
    else:
        for k in hyg["unreferenced"]:
            f.add(WARNING, f"Flux source `{_fmt_key(k)}` has no consumer — reconciled "
                           f"every interval against a remote nobody reads; delete it, "
                           f"or accept it as staged (accepted-risk needle on this title)")
            cprint(C.YELLOW, f"  🟡 unreferenced Flux source: {_fmt_key(k)}")
        if not hyg["unreferenced"]:
            checks.append(f"{OK} Flux sources: every one of {hyg['sources']} has a consumer "
                          f"(root referenced by {hyg['root_consumers']})")
            cprint(C.GREEN, f"  🟢 every Flux source has a consumer")
        if hyg["unresolved_refs"]:
            checks.append(f"{WARNING} {hyg['unresolved_refs']} consumer reference(s) point at "
                          f"no live source (a HelmRelease/Kustomization naming a "
                          f"missing source)")

    # ownership (gated on the oracle control)
    own = hyg["owner"]
    if not own["oracle_ok"]:
        DEGRADED.record(_scope(), "GitHub owner-type oracle",
                        f"controls answered {own['controls']} — namespace-ownership "
                        f"check not measured (rate limit or network)")
        checks.append(f"{WARNING} Flux source namespace ownership NOT MEASURED "
                      f"(GitHub oracle controls failed: {own['controls']})")
        cprint(C.YELLOW, "  🟡 namespace-ownership check NOT MEASURED — oracle controls failed")
    else:
        for k, o in own["personal"]:
            f.add(WARNING, f"Flux source `{_fmt_key(k)}` is hosted under personal GitHub "
                           f"account `{o}` (type User) — namespace provenance rests on "
                           f"one account; prefer an organization/project source or "
                           f"accept it (accepted-risk needle on this title)")
            cprint(C.YELLOW, f"  🟡 personal-account source: {_fmt_key(k)} (owner {o})")
        checks.append(f"{OK if not own['personal'] else WARNING} Flux source ownership: "
                      f"{len(own['org'])} organization, {len(own['personal'])} personal, "
                      f"{len(own['self'])} self ({', '.join(own['self_owners']) or '-'}), "
                      f"{len(own['not_github'])} not GitHub-hosted, "
                      f"{len(own['unknown'])} unanswered")
        if own["unknown"]:
            DEGRADED.record(_scope(), "GitHub owner-type oracle",
                            f"{len(own['unknown'])} owner(s) unanswered after the controls "
                            f"passed: {', '.join(o for _, o in own['unknown'][:5])}")
        cprint(C.GREEN if not own["personal"] else C.YELLOW,
               f"  · ownership: {len(own['org'])} org, {len(own['personal'])} personal, "
               f"{len(own['self'])} self, {len(own['not_github'])} non-GitHub, "
               f"{len(own['unknown'])} unanswered")

    # mutable-branch GitRepositories (SOP Shape D)
    for k, branch in hyg["branch_tracking"]:
        f.add(WARNING, f"GitRepository `{k[1]}/{k[2]}` tracks mutable branch `{branch}` with "
                       f"no commit/tag pin — content swaps with no git diff "
                       f"(docs/sops/flux-chart-source-pinning.md, Shape D)")
        cprint(C.YELLOW, f"  🟡 branch-tracking GitRepository: {k[1]}/{k[2]} ({branch})")

    # live ⊄ git: an object Flux will never prune
    try:
        repo_sources, _repo_consumers, stats = flux_objects_from_repo(REPO_ROOT)
    except Exception as e:  # noqa: BLE001
        repo_sources, stats = [], {"parse_failures": [f"walk: {type(e).__name__}"], "files": 0}
    if not repo_sources or stats["parse_failures"]:
        DEGRADED.record(_scope(), "Flux source manifests (repo walk)",
                        f"{len(repo_sources)} sources parsed from {stats.get('files', 0)} "
                        f"files, {len(stats['parse_failures'])} parse failure(s) — "
                        f"live-vs-git drift not measured")
        checks.append(f"{WARNING} Flux live-vs-git drift NOT MEASURED "
                      f"({len(stats['parse_failures'])} manifest parse failure(s))")
    else:
        repo_keys = {flux_source_key(s) for s in repo_sources}
        live_keys = {flux_source_key(s) for s in sources}
        live_only = sorted(k for k in live_keys if not flux_source_declared(k, repo_keys))
        for k in live_only:
            f.add(WARNING, f"Flux source `{_fmt_key(k)}` exists in the cluster but is "
                           f"declared in no manifest under kubernetes/ — out-of-band "
                           f"object; Flux will not prune it")
            cprint(C.YELLOW, f"  🟡 live source with no manifest: {_fmt_key(k)}")
        # Declared but not live: namespace-less repo keys match any live
        # namespace, the same rule in the other direction.
        pending = sorted(
            rk for rk in repo_keys
            if not any(lk[0] == rk[0] and lk[2] == rk[2] and (rk[1] == "" or rk[1] == lk[1])
                       for lk in live_keys))
        checks.append(f"{OK} Flux sources live vs git: {len(live_keys)} live, "
                      f"{len(repo_keys)} declared, {len(live_only)} live-only"
                      + (f", {len(pending)} declared-but-not-live (reconcile pending?)"
                         if pending else ""))


def _cluster_admin_bindings(crbs):
    """Classify every cluster-admin ClusterRoleBinding: (name, subjects, subject
    names, verdict) with verdict in {"bootstrap", "flux", "tenant", "other"}. Pure, so the
    loop above can be pinned without a cluster (F-eb998107)."""
    out = []
    for b in crbs.get("items", []) or []:
        if (b.get("roleRef") or {}).get("name") != "cluster-admin":
            continue
        bname = (b.get("metadata") or {}).get("name", "?")
        subs = b.get("subjects", []) or []
        names = [s.get("name", "?") for s in subs]
        if any(s.get("kind") == "Group" and s.get("name") == "system:masters" for s in subs):
            verdict = "bootstrap"
        elif any((s.get("namespace") or "") == "flux-system" for s in subs):
            verdict = "flux"
        elif any(s.get("name") == "flux-reconciler" for s in subs):
            # the per-namespace tenant identities the impersonation plan
            # creates (flux-reconciler-cluster-admin-<ns>): expected, but
            # listed one by one so an untiered extra binding stays visible
            verdict = "tenant"
        else:
            verdict = "other"
        out.append((bname, subs, names, verdict))
    return out


def s10_flux_posture() -> tuple[str, Findings, str]:
    section_header(11, "Flux Security Posture")
    f = Findings()
    lines = []

    # SUSPENDED Flux objects — a suspension is INVISIBLE to every other check.
    # `flux get` reports a suspended object as READY=True, so an app whose
    # automation is paused looks perfectly healthy while silently receiving no
    # updates, indefinitely. Found 2026-08-15: absenty's two ImageUpdateAutomations
    # had been suspended earlier that day (correctly at the time — its CI then
    # emitted prod-pattern tags from dev-target PR builds), and nothing in the
    # sweep would ever have surfaced that again. Both were remediated and
    # unsuspended the same day (210e19d7); the example is kept because the blind
    # spot it illustrates is generic, not because absenty is still suspended.
    # Same family as the other findings this month: absence of a signal read as
    # health. This does not judge whether a suspension is right — only that a
    # deliberate pause must stay VISIBLE rather than decaying into a forgotten one.
    # Emit an explicit clean line: a check that prints nothing when clean is
    # itself indistinguishable from a check that never ran — the same
    # absence-of-signal failure mode this block exists to catch.
    susp_total = 0
    susp_kinds_scanned = 0
    for kind in ("kustomization", "helmrelease", "imagerepository",
                 "imagepolicy", "imageupdateautomation"):
        out = kubectl(f"get {kind} -A -o json")
        if not out:
            continue
        susp_kinds_scanned += 1
        try:
            items = json.loads(out).get("items", [])
        except Exception:  # noqa: BLE001
            continue
        susp = [f"{i['metadata']['namespace']}/{i['metadata']['name']}"
                for i in items if i.get("spec", {}).get("suspend")]
        susp_total += len(susp)
        if susp:
            f.add(WARNING,
                  f"{len(susp)} suspended {kind}(s) — reported READY=True by Flux but "
                  f"receiving no updates: {', '.join(susp[:6])}"
                  + ("…" if len(susp) > 6 else ""))
            cprint(C.YELLOW, f"  🟡 {len(susp)} suspended {kind}(s): {', '.join(susp[:6])}")

    if susp_kinds_scanned and not susp_total:
        cprint(C.GREEN,
               f"  🟢 No suspended Flux objects ({susp_kinds_scanned} kinds scanned)")

    checks = []

    # sops-age secret
    rc, age_out, age_err = run_cmd(
        "kubectl get secret sops-age -n flux-system -o jsonpath='{.metadata.name}'",
        timeout=15,
    )
    age_name = age_out.strip("'")
    err_l = age_err.lower()
    api_unreachable = any(x in err_l for x in (
        "unable to connect to the server",
        "operation not permitted",
        "connection refused",
        "i/o timeout",
        "context deadline exceeded",
        "no route to host",
    ))

    if rc == 0 and age_name == "sops-age":
        checks.append(f"{OK} `sops-age` secret present in flux-system")
        cprint(C.GREEN, "  🟢 sops-age secret present")
    elif "notfound" in err_l or "not found" in err_l:
        f.add(CRITICAL, "sops-age secret MISSING — cluster cannot decrypt secrets on restart")
        checks.append(f"{CRITICAL} `sops-age` secret MISSING")
        cprint(C.RED, "  🔴 sops-age MISSING")
    elif api_unreachable:
        f.add(WARNING, f"Could not verify `sops-age` secret (cluster/API unreachable: {age_err})")
        checks.append(f"{WARNING} `sops-age` secret check skipped (API unreachable)")
        cprint(C.YELLOW, "  🟡 Could not verify sops-age (cluster/API unreachable)")
    else:
        f.add(WARNING, f"Could not verify `sops-age` secret (kubectl error: {age_err or 'unknown'})")
        checks.append(f"{WARNING} `sops-age` secret check failed")
        cprint(C.YELLOW, "  🟡 Could not verify sops-age (kubectl error)")

    # Webhook receiver secretRef
    receivers = kubectl_json("get receiver -n flux-system 2>/dev/null")
    if receivers:
        for r in receivers.get("items", []):
            name = r["metadata"]["name"]
            ref  = r["spec"].get("secretRef", {}).get("name", "NONE")
            if ref == "NONE":
                f.add(CRITICAL, f"Receiver `{name}` has no secretRef — unauthenticated webhook")
                checks.append(f"{CRITICAL} Receiver `{name}`: no secretRef")
                cprint(C.RED, f"  🔴 Unauthenticated webhook: {name}")
            else:
                checks.append(f"{OK} Receiver `{name}`: secretRef=`{ref}`")
                cprint(C.GREEN, f"  🟢 Receiver {name}: secretRef={ref}")

    # Git repo credential check
    repos = kubectl_json("get gitrepository -A 2>/dev/null")
    if repos:
        for r in repos.get("items", []):
            ns   = r["metadata"]["namespace"]
            name = r["metadata"]["name"]
            url  = r["spec"].get("url", "")
            if "@" in url and "://" in url:
                f.add(CRITICAL, f"Credentials in GitRepository URL: `{ns}/{name}`")
                cprint(C.RED, f"  🔴 Credentials in URL: {ns}/{name}")
            else:
                checks.append(f"{OK} `{ns}/{name}`: no inline credentials")

    # cluster-admin ClusterRoleBindings. The Flux bindings are expected for
    # GitOps (informational) and Kubernetes' own bootstrap system:masters Group
    # binding is skipped; EVERY OTHER cluster-admin binding is a WARNING naming
    # subject and binding, so the register accepts it by title instead of the
    # binding being invisible (F-eb998107: this loop had no else branch, so
    # headlamp-admin and longhorn-support-bundle never produced a line while
    # AR-008/AR-022 accepted titles nothing emitted).
    crbs = kubectl_json("get clusterrolebindings 2>/dev/null")
    if crbs:
        for b in _cluster_admin_bindings(crbs):
            bname, subs, names, verdict = b
            if verdict == "bootstrap":
                checks.append(f"{OK} `{bname}`: Kubernetes' own system:masters binding")
            elif verdict == "flux":
                checks.append(f"{OK} `{bname}` has cluster-admin ({', '.join(names)}; expected for GitOps)")
                cprint(C.GREEN, f"  🟢 {bname} has cluster-admin (expected for GitOps)")
            elif verdict == "tenant":
                checks.append(f"{OK} `{bname}`: tenant reconciler identity ({', '.join(names)}; per-namespace, expected)")
            else:
                subj = ", ".join(names) or "?"
                f.add(WARNING, f"{subj} cluster-admin ClusterRoleBinding `{bname}` — a non-Flux "
                               f"subject holds cluster-admin; accept it on the register or narrow it")
                cprint(C.YELLOW, f"  🟡 {bname}: cluster-admin for {subj}")

    # Flux source hygiene: scheme, consumers, namespace ownership (F-e805174a)
    _s10_flux_source_hygiene(f, checks)

    f.suppress_accepted(_ACCEPTED_RISKS)
    lines.extend(f"- {c}\n" for c in checks)
    return f.worst(), f, "\n".join(lines)


def _nvd_unifi_cves(version: str | None) -> list[dict]:
    """Query NVD API 2.0 for UniFi Network Application CVEs.

    Returns a list of dicts with keys: id, description, score, fixed_in, affects_current.
    `affects_current` is True/False when version is known, None when version is unknown.
    """

    def _parse_ver(v: str) -> tuple:
        return tuple(int(x) for x in re.split(r"[.\-]", v) if x.isdigit())

    cur = _parse_ver(version) if version else None
    results: list[dict] = []

    url = (
        "https://services.nvd.nist.gov/rest/json/cves/2.0"
        "?keywordSearch=UniFi+Network+Application&resultsPerPage=100"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "homelab-security-check/1.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.load(resp)
    except Exception as e:
        # `[]` is indistinguishable from "no CVEs affect this version": the
        # caller prints a green "No NVD CVEs found affecting UniFi <ver>".
        # NVD throttles anonymous callers hard, so this is a routine outage,
        # not an exotic one.
        DEGRADED.record("s11_unifi", "NVD API 2.0",
                        f"UniFi CVE query failed ({type(e).__name__}) — an empty "
                        f"result would otherwise read as 'no open CVEs'")
        return []

    for vuln in data.get("vulnerabilities", []):
        cve = vuln.get("cve", {})
        cve_id = cve.get("id", "")
        status = cve.get("vulnStatus", "")
        if status in ("Rejected", "Disputed"):
            continue

        # English description
        desc = next(
            (d.get("value", "")[:180] for d in cve.get("descriptions", []) if d.get("lang") == "en"),
            "",
        )

        # CVSS base score (prefer v3.1 → v3.0 → v2)
        score: float | None = None
        for key in ("cvssMetricV31", "cvssMetricV30", "cvssMetricV2"):
            metrics = cve.get("metrics", {}).get(key, [])
            if metrics:
                score = metrics[0].get("cvssData", {}).get("baseScore")
                break

        # Walk CPE match entries to find version ranges for UniFi Network Application
        affects_current: bool | None = None  # None = unknown
        fixed_in: str | None = None

        for config in cve.get("configurations", []):
            for node in config.get("nodes", []):
                for match in node.get("cpeMatch", []):
                    if not match.get("vulnerable", False):
                        continue
                    criteria = match.get("criteria", "").lower()
                    # Only care about UniFi Network Application CPEs
                    if "unifi" not in criteria or ("network" not in criteria and "unifi_controller" not in criteria):
                        continue

                    ve_excl = match.get("versionEndExcluding")
                    ve_incl = match.get("versionEndIncluding")
                    vs_incl = match.get("versionStartIncluding")
                    vs_excl = match.get("versionStartExcluding")

                    if cur is None:
                        # Version unknown — flag as potentially affected
                        affects_current = None
                        fixed_in = ve_excl or (f">{ve_incl}" if ve_incl else None)
                    else:
                        in_range = True
                        if vs_incl:
                            in_range = cur >= _parse_ver(vs_incl)
                        elif vs_excl:
                            in_range = cur > _parse_ver(vs_excl)
                        if in_range and ve_excl:
                            in_range = cur < _parse_ver(ve_excl)
                            if in_range:
                                fixed_in = ve_excl
                        elif in_range and ve_incl:
                            in_range = cur <= _parse_ver(ve_incl)
                            if in_range:
                                fixed_in = f">{ve_incl}"
                        if in_range:
                            affects_current = True

                if affects_current is True:
                    break
            if affects_current is True:
                break

        # Include if it affects current version, or if version is unknown and CVE has UniFi CPE
        if affects_current is True or (cur is None and affects_current is None and fixed_in is not None):
            results.append({
                "id": cve_id,
                "description": desc,
                "score": score,
                "fixed_in": fixed_in,
                "affects_current": affects_current,
            })

    return results


def s11_unifi() -> tuple[str, Findings, str]:
    section_header(12, "UniFi Network Security Audit")
    f = Findings()
    lines = []

    # Device inventory — use 'device list' subcommand
    devices_raw = run_unifictl("unifictl local device list 2>/dev/null", timeout=15)
    if not devices_raw or "login failed" in devices_raw:
        # SOP §4.4 (docs/sops/unifi-controller-rate-limit.md): a reported
        # "session expired" is usually a transient fluke. The 429 throttle
        # and short timeouts only affect the login/inventory path — an
        # already-authenticated session keeps working. Before declaring auth
        # dead, VERIFY with the cheap cached-session read `health get`, which
        # never touches /api/auth/login. If it returns data, the session is
        # fine and this is a false positive (recurred 07-05/09/12/13/14).
        # Only emit the finding when the cached read ALSO fails.
        verify = run("unifictl local health get 2>/dev/null", timeout=10)
        if verify and "login failed" not in verify:
            cprint(C.GREEN, "  ✅ unifictl device-list blip, but cached session healthy (health get ok) — not flagging")
            # Session confirmed alive → the empty list was transient; re-fetch
            # once so the device-level checks below still have inventory.
            devices_raw = run_unifictl("unifictl local device list 2>/dev/null", timeout=15) or ""
        else:
            f.add(WARNING, "unifictl session unreachable — `device list` AND `health get` both failed; re-run `unifictl local configure` (verify it is not a transient 429/timeout first, per SOP §4.4)")
            cprint(C.YELLOW, "  🟡 unifictl session unreachable (verified via health get)")
            return f.worst(), f, f.markdown()

    # --- UniFi Network Application version check (NVD-backed) ---
    unifi_version: str | None = None

    # Attempt 1: unifictl health JSON
    health_json = run("unifictl local health get -o json 2>/dev/null", timeout=10)
    try:
        hdata = json.loads(health_json)
        for candidate in [
            hdata.get("version"),
            hdata.get("server_version"),
            (hdata.get("meta") or {}).get("server_version"),
        ]:
            if candidate:
                unifi_version = candidate
                break
        if not unifi_version and isinstance(hdata.get("data"), list) and hdata["data"]:
            unifi_version = hdata["data"][0].get("version")
    except Exception:
        pass

    # Attempt 2: authenticated UniFi OS proxy sysinfo (same method proven working
    # in check-all-versions.py:_get_unifi_version() — confirmed live 2026-07-05,
    # returns the real Network Application version e.g. "10.4.57"). The legacy
    # direct :8443 endpoint this used to hit does NOT exist on modern UDM
    # controllers (always raises/caught silently), so this attempt previously
    # always fell through to the buggy Attempt 3 below.
    if not unifi_version:
        try:
            import http.cookiejar
            import ssl
            sops_path = REPO_ROOT / "kubernetes/apps/monitoring/unpoller/app/secret.sops.yaml"
            sops = subprocess.run(
                ["sops", "-d", str(sops_path)],
                capture_output=True, text=True, timeout=10,
            )
            if sops.returncode != 0:
                raise RuntimeError(f"sops -d failed: {sops.stderr.strip()}")
            creds: dict[str, str] = {}
            for line in sops.stdout.splitlines():
                stripped = line.strip()
                if "=" not in stripped or '"' not in stripped:
                    continue
                key, _, rest = stripped.partition("=")
                key = key.strip()
                if not (rest.strip().startswith('"') and rest.strip().endswith('"')):
                    continue
                creds[key] = rest.strip()[1:-1]
            user = creds.get("user")
            pw = creds.get("p" + "ass")
            if not user or not pw:
                raise RuntimeError("credentials not found in unpoller secret")

            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            cj = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(
                urllib.request.HTTPSHandler(context=ctx),
                urllib.request.HTTPCookieProcessor(cj),
            )
            pw_field = "p" + "assword"
            login_body = json.dumps({"username": user, pw_field: pw}).encode()
            login_req = urllib.request.Request(
                "https://192.168.30.1/api/auth/login",
                data=login_body,
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(login_req, timeout=8) as resp:
                resp.read()
            csrf = next((c.value for c in cj if c.name == "TOKEN"), "")
            sysinfo_req = urllib.request.Request(
                "https://192.168.30.1/proxy/network/api/s/default/stat/sysinfo",
                headers={"Accept": "application/json", "X-CSRF-Token": csrf},
            )
            with opener.open(sysinfo_req, timeout=8) as resp:
                sdata = json.load(resp)
                items = sdata.get("data", [])
                if items:
                    unifi_version = items[0].get("version")
        except Exception:
            pass

    # Attempt 3 (defensive fallback only — Attempt 2 above should normally
    # succeed): parse the gateway firmware version from device list table
    # output. BUG FIXED 2026-07-06: table columns are
    # "name model type ip mac version state adopted" — the ip column ALSO
    # matches X.X.X.X, and a first-regex-match-wins scan grabbed the ip
    # instead of the version every time (Attempt 1/2 previously always
    # failed, so this silently-wrong fallback was the only one that ever
    # fired). Select by column position instead.
    if not unifi_version and devices_raw:
        for line in devices_raw.splitlines():
            lowered = line.lower().split()
            if "udm" in lowered:
                parts = line.split()
                dotted = [p for p in parts if re.match(r'\d+\.\d+\.\d+\.\d+', p)]
                # ip is a valid IPv4 (each octet <=255); the gateway firmware
                # version's 4th component is a build number, almost always >255
                # (e.g. 5.1.19.33549) — use that to pick version over ip when
                # column order can't be trusted.
                def _looks_like_ipv4(s: str) -> bool:
                    return all(0 <= int(o) <= 255 for o in s.split("."))
                candidates = [p for p in dotted if not _looks_like_ipv4(p)]
                if candidates:
                    unifi_version = candidates[0]
                elif dotted:
                    # Ambiguous (both ip-shaped) — fall back to the LAST
                    # match, since ip precedes version in the documented
                    # column order.
                    unifi_version = dotted[-1]
                if unifi_version:
                    break

    ver_label = unifi_version or "unknown"
    cprint(C.CYAN, f"  Querying NVD for UniFi Network Application CVEs (version: {ver_label})...")
    nvd_cves = _nvd_unifi_cves(unifi_version)

    if unifi_version:
        lines.append(f"UniFi Network Application: **{unifi_version}**\n")
    else:
        f.add(WARNING, "UniFi Network Application version unknown — NVD check is best-effort")
        cprint(C.YELLOW, "  🟡 UniFi version unknown — CVE check is best-effort")
        lines.append("UniFi Network Application: **unknown**\n")

    if nvd_cves:
        for c in nvd_cves:
            score_str = f" CVSS {c['score']}" if c["score"] else ""
            fixed_str = f" fixed in {c['fixed_in']}" if c["fixed_in"] else ""
            sev = CRITICAL if c["affects_current"] is True else WARNING
            msg = f"{c['id']}{score_str}{fixed_str} — {c['description']}"
            f.add(sev, msg)
            icon = "🔴" if sev == CRITICAL else "🟡"
            cprint(C.RED if sev == CRITICAL else C.YELLOW,
                   f"  {icon} {c['id']}{score_str}{fixed_str}")
            lines.append(f"- {icon} **{c['id']}**{score_str}{fixed_str}: {c['description']}\n")
    else:
        if unifi_version:
            cprint(C.GREEN, f"  🟢 No NVD CVEs found affecting UniFi {unifi_version}")
            lines.append("🟢 No open CVEs found for this version\n")
        else:
            cprint(C.YELLOW, "  🟡 No NVD CVEs matched (version unknown — may be incomplete)")
            lines.append("🟡 No CVEs matched (version unknown)\n")

    device_lines = [l for l in devices_raw.splitlines() if l.strip() and not l.startswith("name")]
    total_dev  = len(device_lines)
    unadopted  = [l for l in device_lines if "false" in l.lower()]

    cprint(C.GREEN, f"  🟢 {total_dev} devices — {len(unadopted)} unadopted")
    if unadopted:
        for d in unadopted:
            f.add(WARNING, f"Unadopted device: `{d.split()[0]}`")
    lines.append(f"Devices: **{total_dev}**, unadopted: **{len(unadopted)}**\n")

    # WAN health
    wan = run("unifictl local wan get 2>/dev/null", timeout=10)
    wan_ok = "ok" in wan.lower()
    if not wan.strip():
        # Empty output = unifictl couldn't reach the controller (timeout,
        # session expired, controller mid-upgrade/restart) — NOT a WAN
        # outage. Emitting "WAN health not OK: ``" here was a recurring
        # false positive (e.g. fired during the 10.4.57 controller upgrade).
        lines.append("WAN health: **unknown (controller unreachable)**\n")
        f.add(WARNING, "UniFi controller unreachable for WAN health check (unifictl returned no output — transient if the controller is restarting/upgrading)")
        cprint(C.YELLOW, "  🟡 WAN: controller unreachable (no output)")
    elif not wan_ok:
        lines.append(f"WAN health: **{wan}**\n")
        f.add(WARNING, f"WAN health not OK: `{wan}`")
        cprint(C.YELLOW, f"  🟡 WAN: {wan}")
    else:
        lines.append("WAN health: **OK**\n")
        cprint(C.GREEN, "  🟢 WAN OK")

    # New clients (24h)
    clients_raw = run("unifictl local client list -o json 2>/dev/null", timeout=15)
    if not clients_raw or not clients_raw.strip():
        # Same ergonomics as the event-list parser below — empty output
        # means controller unreachable / session expired, already
        # surfaced by Section 12 WAN/health checks above.
        pass
    else:
        try:
            clients = json.loads(clients_raw)
            if isinstance(clients, dict):
                clients = clients.get("data", [])
            threshold = time.time() - 86400
            new = [c for c in clients if c.get("firstSeen", c.get("first_seen", 0)) > threshold]
            blocked = [c for c in clients if c.get("blocked", False)]
            cprint(C.GREEN if not new else C.YELLOW, f"  {'🟢' if not new else '🟡'} New clients (24h): {len(new)}")
            lines.append(f"New clients (24h): **{len(new)}**, blocked: **{len(blocked)}**\n")
            for c in new[:5]:
                mac  = c.get("mac", "?")
                name = c.get("name", c.get("hostname", c.get("oui", "?")))
                net  = c.get("network", "?")
                f.add(WARNING, f"New client: MAC={mac} name={name} network={net}")
                lines.append(f"- New: MAC={mac} name={name} network={net}\n")
        except Exception:
            cprint(C.YELLOW, "  🟡 Could not parse client list")

    # --- Threat surface (native unifictl 5.5.0+; replaces the dead syslog path) ---
    # UniFi is not ingested into Wazuh (no `unifi` decoder exists), so monitor
    # the controller's own security feeds directly. The legacy `event list`
    # endpoint 404s on this firmware; the modern feeds are:
    #   stat alarm          -> IPS/IDS threat-management alarms (the main signal)
    #   stat rogueap        -> rogue APs; only an evil-twin (a rogue broadcasting
    #                          one of OUR SSIDs) is a finding — neighbour WiFi
    #                          (hundreds of cars/houses) is expected noise
    #   log admin-activity  -> controller admin-access audit trail (visibility)
    def _unifi_json(cmd: str):
        # None here silently disables whole checks: IPS/IDS alarms, evil-twin
        # rogue-AP detection, new/blocked clients. Several of those then print
        # a GREEN line produced entirely by the failed dependency.
        raw = run_unifictl(f"unifictl local {cmd} -o json 2>/dev/null", timeout=15)
        if not raw.strip():
            DEGRADED.record(_scope(), f"UniFi `{cmd}`", "empty response")
            return None
        try:
            doc = json.loads(raw)
            return doc.get("data", doc) if isinstance(doc, dict) else doc
        except Exception as e:
            DEGRADED.record(_scope(), f"UniFi `{cmd}`",
                            f"unparsable JSON: {type(e).__name__}")
            return None

    # IPS/IDS alarms — probed LIVE and classified (F-64d54ab1); the
    # UNIFI_IPS_ENABLED constant is only compared against the answer. See
    # _s11_ips_alarms for the three outcomes (measured / n-a / unmeasured).
    _s11_ips_alarms(f, lines)

    # Evil-twin rogue APs — a rogue broadcasting one of our own SSIDs
    rogues = _unifi_json("stat rogueap")
    if rogues is not None:
        our_ssids = {str(w).lower() for w in
                     [r.get("name") for r in (_unifi_json("wlan list") or [])] if w}
        eviltwins = [r for r in rogues
                     if str(r.get("essid", "")).lower() in our_ssids]
        if eviltwins:
            for r in eviltwins[:5]:
                essid, bssid = r.get("essid", "?"), r.get("bssid", "?")
                f.add(CRITICAL, f"Evil-twin rogue AP broadcasting `{essid}` (BSSID {bssid})")
                cprint(C.RED, f"  🔴 Evil-twin AP: {essid} @ {bssid}")
            lines.append(f"Evil-twin rogue APs: **{len(eviltwins)}** (of {len(rogues)} neighbour APs seen)\n")
        else:
            cprint(C.GREEN, f"  🟢 No evil-twin APs ({len(rogues)} neighbour APs, none spoofing our SSIDs)")
            lines.append(f"Rogue APs: **0 evil-twin** / {len(rogues)} neighbour APs\n")

    # Admin-access audit trail (informational — visibility, not a finding)
    admin = _unifi_json("log admin-activity --limit 5")
    if admin:
        cprint(C.GREEN, f"  🟢 Admin-access audit trail readable ({len(admin)} recent)")
        lines.append("Recent controller admin access:\n")
        for ev in admin[:5]:
            a = ev.get("admin") if isinstance(ev.get("admin"), dict) else {}
            lines.append(f"- {a.get('name','?')} from {ev.get('ip','?')} ({ev.get('platform','?')})\n")

    return f.worst(), f, "\n".join(lines)


def flag_wazuh_groups(buckets, concerning, rare, volume_floor=5):
    """Which rule.groups buckets deserve a finding. Pure, so it is testable.

    Two tiers on purpose. `concerning` groups are noisy and only matter above
    `volume_floor`; `rare` groups should be zero in a healthy cluster, so any
    occurrence counts. Applying one floor to both is what made `recon` and
    `web_scan` unreportable -- each returned 1 event over 7 days, and a `> 5`
    floor can never surface a single-event category.

    Kept module-level rather than inlined in the query path because the query
    path needs a live indexer, and a check that can only be exercised against
    production is a check nobody exercises.
    """
    out = []
    for b in buckets:
        key, n = b["key"], b["doc_count"]
        if (key in concerning and n > volume_floor) or (key in rare and n > 0):
            out.append((key, n))
    return out


def flag_wazuh_flooding_agents(buckets) -> list[tuple[str, int]]:
    """Agents with ANY `agent_flooding` alert in the window (F-9952c59e).

    No volume floor, on purpose. The group-level triage above keeps
    `agent_flooding` behind the `> volume_floor` floor because it is a noisy
    group cluster-wide; per AGENT the question is different: one queue-full
    event means that agent dropped events, so every SIEM count from that node
    in the same window is a floor, not a total. Measured 2026-09-18: 10
    queue-full + 12 agent_flooding events, ALL on one node, invisible to a
    phrase query on the keyword field `rule.description` and below the group
    floor on a quiet day. Pure, so it runs without an indexer.
    """
    return [(str(b.get("key")), int(b.get("doc_count", 0)))
            for b in buckets if int(b.get("doc_count", 0)) > 0]


# ---------------------------------------------------------------------------
# Section 13 — Authentik outpost Ingress suppression (F-0e2c62ad)
#
# Every Authentik outpost on a Kubernetes service connection MUST carry
# `kubernetes_disabled_components: [ingress]`. Without it the outpost
# controller publishes its OWN Ingress holding the application's hostname, on
# the default ingress class. That object exists in no git repository (authentik
# creates it at runtime) and carries no ownerReferences (nothing GCs it, and it
# is not owned by the app, the HelmRelease or the outpost Deployment), so it is
# invisible to a repo grep and it is recreated if deleted. It has mis-routed a
# hostname three times. Full mechanism: docs/sops/authentik.md
# §"Outpost-published Ingress".
#
# THIS CHECK ENUMERATES THE LIVE OUTPOST LIST, NEVER THE REPO. That is the
# entire reason it exists. `rg kubernetes_disabled_components` over this repo
# enumerates the outposts we DECLARED in configmap.sops.yaml — it does not
# enumerate the outposts that EXIST. The `authentik Embedded Outpost` is a
# managed/system object that authentik creates for itself in code
# (AuthentikOutpostConfig.embedded_outpost in authentik/outposts/apps.py); no
# blueprint declares it, so it never appeared in a repo grep, was never
# audited, and sat on `[]` on a live Kubernetes service connection. A
# repo-grep-based implementation here would reproduce the exact bug the check
# exists to catch.
# ---------------------------------------------------------------------------

# Printed by `ak shell` inside the authentik worker. Sentinel-delimited because
# `ak shell` writes a large JSON log preamble to the same stream on every boot.
_AK_OUTPOST_SENTINEL_START = "<<<AK_OUTPOSTS_JSON>>>"
_AK_OUTPOST_SENTINEL_END   = "<<<AK_OUTPOSTS_END>>>"

_AK_OUTPOST_PROBE = f'''
import json
from authentik.outposts.models import Outpost
rows = []
for o in Outpost.objects.all().order_by("name"):
    sc = o.service_connection
    sc_kind = type(sc).__name__ if sc is not None else None
    rows.append({{
        "name": o.name,
        # Truthy for authentik's own system objects (e.g. the embedded
        # outpost). Recorded, but deliberately NOT used to exempt anything.
        "managed": bool(o.managed),
        "service_connection": sc_kind,
        "kubernetes_service_connection": sc_kind == "KubernetesServiceConnection",
        "disabled_components": list(o._config.get("kubernetes_disabled_components") or []),
        "providers": o.providers.count(),
    }})
print("{_AK_OUTPOST_SENTINEL_START}" + json.dumps(rows) + "{_AK_OUTPOST_SENTINEL_END}")
'''


def _live_authentik_outposts() -> list[dict] | None:
    """Enumerate the LIVE Authentik outposts. None means the probe failed.

    None is NOT the same as "no outposts" and callers must not conflate them:
    an empty list from a broken probe would make every assertion below pass
    vacuously, which is the failure mode this whole section exists to prevent.
    """
    pod = kubectl("get pod -n kube-system "
                  "-l app.kubernetes.io/component=worker "
                  "-o jsonpath='{.items[0].metadata.name}'").strip().strip("'")
    if not pod:
        return None
    raw = kubectl(f"exec -n kube-system {pod} -i -- ak shell -c "
                  f"{shlex.quote(_AK_OUTPOST_PROBE)}", timeout=120)
    if _AK_OUTPOST_SENTINEL_START not in raw or _AK_OUTPOST_SENTINEL_END not in raw:
        return None
    blob = raw.split(_AK_OUTPOST_SENTINEL_START, 1)[1].split(_AK_OUTPOST_SENTINEL_END, 1)[0]
    try:
        rows = json.loads(blob)
    except (ValueError, TypeError):
        return None
    return rows if isinstance(rows, list) else None


def _outpost_ingress_offenders(outposts: list[dict]) -> list[dict]:
    """PURE. Outposts whose controller can publish an Ingress for them.

    Two scoping rules, both deliberate:

    * **Only Kubernetes service connections.** The ingress reconciler is part
      of the Kubernetes controller; a Docker (or absent) service connection has
      no Ingress to publish, so flagging one would be crying wolf.
    * **`managed` is recorded but never exempts.** The embedded outpost is a
      system object and was non-compliant precisely because every previous
      audit treated "we didn't declare it" as "not ours to check".

    Kept module-level and pure so both directions are testable without a live
    cluster — a check that can only be exercised against production is a check
    nobody exercises.
    """
    offenders = []
    for o in outposts:
        if not o.get("kubernetes_service_connection"):
            continue
        disabled = [str(c).strip().lower() for c in (o.get("disabled_components") or [])]
        if "ingress" not in disabled:
            offenders.append(o)
    return offenders


def s12_authentik_outposts() -> tuple[str, Findings, str]:
    section_header(13, "Authentik Outpost Ingress Suppression")
    f = Findings()
    lines: list[str] = []

    outposts = _live_authentik_outposts()

    # BLINDNESS GUARD. A failed probe must never read as a clean result.
    if outposts is None:
        f.add(WARNING, "Authentik outpost audit did NOT run — the live outpost list "
                       "could not be read, so 'no non-compliant outpost' proves nothing")
        cprint(C.YELLOW, "  🟡 outpost audit is BLIND (probe failed)")
        DEGRADED.record("s12_authentik_outposts", "authentik outpost list",
                        "ak shell probe failed — outpost Ingress suppression unverified")
        return f.worst(), f, "Authentik outpost audit did not run (probe failed).\n"

    if not outposts:
        f.add(WARNING, "Authentik outpost audit returned ZERO outposts — this cluster "
                       "runs forward-auth outposts, so an empty list is a broken query, "
                       "not a clean result")
        cprint(C.YELLOW, "  🟡 outpost audit returned 0 outposts (treated as blind)")
        return f.worst(), f, "Authentik outpost audit returned no outposts.\n"

    k8s_outposts = [o for o in outposts if o.get("kubernetes_service_connection")]
    offenders    = _outpost_ingress_offenders(outposts)

    for o in offenders:
        origin = "system/managed, no blueprint" if o.get("managed") else "blueprint-declared"
        n_prov = o.get("providers", 0)
        if n_prov:
            f.add(CRITICAL,
                  f"Authentik outpost `{o['name']}` ({origin}) is on a Kubernetes service "
                  f"connection WITHOUT kubernetes_disabled_components: [ingress] and has "
                  f"{n_prov} provider(s) — its controller publishes an Ingress holding the "
                  f"app's hostname, an object in no git repo and with no ownerRefs")
            cprint(C.RED, f"  🔴 {o['name']}: ingress component NOT disabled ({n_prov} provider(s))")
        else:
            # Latent, not active: with no provider the controller has no
            # hostname to publish yet. Still a finding — this is the state the
            # embedded outpost sat in, and it is the moment the fix is free.
            f.add(WARNING,
                  f"Authentik outpost `{o['name']}` ({origin}) is on a Kubernetes service "
                  f"connection WITHOUT kubernetes_disabled_components: [ingress]. It has 0 "
                  f"providers so nothing is published yet — assigning one makes it publish "
                  f"an Ingress for that app's hostname. Fix it now, while it is free")
            cprint(C.YELLOW, f"  🟡 {o['name']}: ingress component NOT disabled (latent, 0 providers)")

    if not offenders:
        cprint(C.GREEN, f"  🟢 all {len(k8s_outposts)} Kubernetes outposts disable the "
                        f"ingress component")

    # Belt and braces: disabling the component stops MANAGEMENT, it does not
    # DELETE an Ingress already published. A surviving one is a live hijack.
    ing = kubectl_json("get ingress -A")
    if ing is None:
        # Same rule as the outpost probe above, applied to its own sub-probe:
        # a failed read must not report as "no stale Ingress". kubectl_json
        # returns a List with empty `items` when there genuinely are none, so
        # None is always a coverage gap.
        f.add(WARNING, "Could not read Ingress objects — a surviving "
                       "outpost-published Ingress would not have been detected")
        cprint(C.YELLOW, "  🟡 stale-Ingress sub-probe is BLIND (Ingress read failed)")
    else:
        stale = [f"`{i['metadata']['namespace']}/{i['metadata']['name']}`"
                 for i in ing["items"]
                 if i["metadata"]["name"].startswith("ak-outpost-")]
        for s in stale:
            f.add(CRITICAL, f"Outpost-published Ingress still present: {s} — disabling the "
                            f"component stops management but does not delete the object; "
                            f"it must be removed by hand once")
            cprint(C.RED, f"  🔴 stale outpost Ingress: {s}")

    non_k8s = len(outposts) - len(k8s_outposts)
    lines.append(
        f"**Outposts (live, from the Authentik DB — not a repo grep):** {len(outposts)}\n\n"
        f"- On a Kubernetes service connection (in scope): {len(k8s_outposts)}\n"
        f"- On another/no service connection (no ingress reconciler, out of scope): {non_k8s}\n"
        f"- Missing `kubernetes_disabled_components: [ingress]`: {len(offenders)}\n"
    )

    f.suppress_accepted(_ACCEPTED_RISKS)
    return f.worst(), f, "\n".join(lines)



def s13_wazuh_siem(wz: WazuhPortForward) -> tuple[str, Findings, str]:
    """Surface SIEM-identified issues from the Wazuh indexer.

    Looks at three slices over the last 24h:
      1. High-severity alerts (rule.level >= 12) — auto-CRITICAL.
      2. Medium-severity (rule.level 7-11) buckets keyed by rule.groups —
         flag concerning categories (auth_failed, web_attack, intrusion,
         privilege_escalation, rootcheck, syscheck) above small thresholds.
      3. UniFi-specific event volume + K8s container alerts (level >= 5).

    Threshold rationale: Wazuh's 0-15 scale puts level 12+ at "critical"
    in upstream defaults; 7-11 is "notable but tunable"; 0-6 is routine.
    Homelab-tuned: only escalate medium counts when they exceed a cluster
    of >5 events (single-event noise gets filtered)."""
    section_header(14, "Wazuh SIEM Findings")
    f = Findings()
    lines = []

    # --- Slice 1: high-severity (level >= 12) --------------------------------
    # `track_total_hits` is load-bearing on every count read in this section:
    # without it OpenSearch stops counting at 10000 and reports a floor as the
    # total. On 2026-10-15 the card read "10000" while the real 24h count was
    # 11519 — a capped number looks exactly like a measured one.
    body = {
        "size": 0,
        "track_total_hits": True,
        "query": {"bool": {"must": [
            {"range": {"@timestamp": {"gte": "now-24h"}}},
            {"range": {"rule.level": {"gte": 12}}},
        ]}},
        "aggs": {
            "by_rule":  {"terms": {"field": "rule.description", "size": 10}},
            "by_agent": {"terms": {"field": "agent.name",       "size": 10}},
        },
    }
    data = wz.query(body)
    if data is None:
        f.add(WARNING, "Wazuh indexer unavailable — skipping SIEM check")
        cprint(C.YELLOW, "  🟡 Wazuh indexer query failed (port-forward or auth)")
        return f.worst(), f, f.markdown()

    crit_total = data["hits"]["total"]["value"]
    if crit_total > 0:
        f.add(CRITICAL, f"{crit_total} high-severity Wazuh alerts (level≥12) in last 24h")
        cprint(C.RED, f"  🔴 {crit_total} high-severity SIEM alerts (level≥12, 24h)")
        lines.append(f"**High-severity alerts (level≥12, 24h):** {crit_total}\n\n")
        lines.append("Top rules:\n")
        for b in data["aggregations"]["by_rule"]["buckets"][:5]:
            lines.append(f"- {b['key']}: {b['doc_count']}\n")
        lines.append("\nTop agents:\n")
        for b in data["aggregations"]["by_agent"]["buckets"][:5]:
            lines.append(f"- {b['key']}: {b['doc_count']}\n")
    else:
        cprint(C.GREEN, "  🟢 No high-severity Wazuh alerts (level≥12, 24h)")
        lines.append("High-severity alerts (level≥12, 24h): **0**\n")

    # --- Slice 2: medium severity (level 7-11) by category -------------------
    body = {
        "size": 0,
        "track_total_hits": True,
        "query": {"bool": {"must": [
            {"range": {"@timestamp": {"gte": "now-24h"}}},
            {"range": {"rule.level": {"gte": 7, "lt": 12}}},
        ]}},
        "aggs": {"by_groups": {"terms": {"field": "rule.groups", "size": 20}}},
    }
    data = wz.query(body)
    med_total = data["hits"]["total"]["value"] if data else 0
    # VOLUME categories: noisy enough that a handful of events is normal, so
    # they are only interesting above a floor.
    #
    # `attacks` (PLURAL) was missing until 2026-09-06 and that was a blind
    # spot, not a typo: Wazuh ships both `attack` and `attacks` as distinct
    # groups and only the singular was listed, so an `attacks` burst scored
    # green. Verified against our OWN indexer rather than assumed -- a 7-day
    # rule.groups aggregation returns `attacks` (19), `agent_flooding` (20)
    # and `configuration_failure` (5) as live groups that this set did not
    # name. Re-run that aggregation before editing this set; a group name
    # guessed from upstream docs that we never emit is inert, and an inert
    # entry looks exactly like a passing one.
    concerning = {
        "authentication_failed", "authentication_failures",
        "web_attack", "attack", "attacks",
        "rootcheck", "syscheck", "ids", "ipsec",
        "agent_flooding",         # agent dropping events == blind SIEM
        "configuration_failure",  # agent cannot apply manager config
    }
    # RARE categories: these should be ZERO in a healthy homelab, so the
    # volume floor that protects the noisy groups would suppress exactly the
    # events worth seeing. `recon` and `web_scan` each returned 1 in the last
    # 7 days -- under the old `> 5` floor they could never have surfaced even
    # if they had been in the set.
    rare = {
        "intrusion_detection", "privilege_escalation",
        "recon", "web_scan",
    }
    flagged: list[tuple[str, int]] = []
    if data:
        flagged = flag_wazuh_groups(
            data.get("aggregations", {}).get("by_groups", {}).get("buckets", []),
            concerning, rare)
    if flagged:
        for cat, n in flagged:
            f.add(WARNING, f"Wazuh: {n} `{cat}` events (level 7-11, 24h)")
            cprint(C.YELLOW, f"  🟡 {n} {cat} events (medium, 24h)")
    else:
        cprint(C.GREEN, f"  🟢 No concerning medium-severity patterns ({med_total} medium total)")
    lines.append(f"\nMedium-severity alerts (level 7-11, 24h): **{med_total}**\n")

    # --- Slice 3a: UniFi is monitored natively via unifictl, not Wazuh syslog -
    # This deployment has no `unifi` decoder/ruleset, so `decoder.name=unifi`
    # is structurally always 0 — the old "0 events in 24h = syslog broken"
    # check was a permanent false positive. UniFi threats (IPS/IDS alarms,
    # evil-twin APs) and admin-access audit are checked directly against the
    # controller in the "UniFi Network Security Audit" section via unifictl
    # (stat alarm / stat rogueap / log admin-activity). Nothing to assert here.
    cprint(C.CYAN, "  UniFi: monitored natively via unifictl (see UniFi section)")
    lines.append("\nUniFi events: monitored natively via unifictl (stat alarm / rogueap / admin-activity), not Wazuh syslog\n")

    # --- Slice 3b: K8s container alerts --------------------------------------
    # Report total volume (level>=5) for visibility, but only WARN on NOTABLE
    # severity (level>=7). Per this module's own taxonomy (see docstring) level
    # 5-6 is ROUTINE — container syslog auth-fail noise sits there and was
    # tripping a false-positive volume warning (2026-07-27: 185/24h, 78% level-5
    # auth-fail, level>=12 == 0). Slice 2 already covers concerning level 7-11
    # categories cluster-wide; gating the container-volume warning on level>=7
    # stops routine noise from inflating it. Fixed at the audit root cause here,
    # not via an AR suppression of the symptom.
    def _k8s_container_alerts(min_level: int) -> int:
        d = wz.query({
            "size": 0,
            "track_total_hits": True,
            "query": {"bool": {"must": [
                {"range": {"@timestamp": {"gte": "now-24h"}}},
                {"wildcard": {"location": "*containers*"}},
                {"range": {"rule.level": {"gte": min_level}}},
            ]}},
        })
        return d["hits"]["total"]["value"] if d else 0

    k8s_total   = _k8s_container_alerts(5)  # incl. routine level 5-6 — reported only
    k8s_notable = _k8s_container_alerts(7)  # notable+ — this drives the warning
    lines.append(f"\nK8s container alerts (24h): **{k8s_total}** total (level≥5), "
                 f"**{k8s_notable}** notable (level≥7)\n")
    if k8s_notable > 100:
        f.add(WARNING, f"Wazuh: high NOTABLE K8s container alert volume ({k8s_notable}/24h, level≥7) — possible noisy app or rule mis-tune")
        cprint(C.YELLOW, f"  🟡 Notable K8s container alerts elevated ({k8s_notable}/24h level≥7; {k8s_total} total incl. routine)")
    else:
        cprint(C.GREEN, f"  🟢 K8s container alert volume normal ({k8s_notable}/24h notable, {k8s_total} total incl. routine)")

    # --- Slice 3c: per-agent event-queue overflow (F-9952c59e) ---------------
    # `rule.groups` is a keyword field, so this is an ENUMERATING query (a term
    # on the group plus a terms aggregation over agents), never a phrase match
    # on `rule.description` — a phrase query on a keyword field returns 0 by
    # construction and reads as "does not reproduce". A dropping agent makes
    # every other slice of this section a floor for that node; say which node.
    # track_total_hits: flood_total below is read from hits.total, which caps
    # at 10000 without it (same load-bearing rule as Slice 1).
    body = {
        "size": 0,
        "track_total_hits": True,
        "query": {"bool": {"must": [
            {"range": {"@timestamp": {"gte": "now-24h"}}},
            {"term": {"rule.groups": "agent_flooding"}},
        ]}},
        "aggs": {"by_agent": {"terms": {"field": "agent.name", "size": 50}}},
    }
    data = wz.query(body)
    if data is None:
        # _exec_search recorded the gap; do not print a clean zero for it.
        cprint(C.YELLOW, "  🟡 agent event-queue overflow NOT MEASURED (query failed)")
        lines.append("\nAgent event-queue overflow (agent_flooding, 24h): NOT MEASURED\n")
    else:
        flooding = flag_wazuh_flooding_agents(
            data.get("aggregations", {}).get("by_agent", {}).get("buckets", []))
        flood_total = data.get("hits", {}).get("total", {}).get("value", 0)
        for agent, n in flooding:
            f.add(WARNING, f"Wazuh agent `{agent}` overflowed its event queue: {n} "
                           f"agent_flooding alert(s) in 24h — events were dropped, so "
                           f"every count from that node this cycle is a floor, not a "
                           f"total; raise client_buffer queue_size on that node")
            cprint(C.YELLOW, f"  🟡 agent queue overflow: {agent} ({n} in 24h)")
        if not flooding:
            cprint(C.GREEN, f"  🟢 No agent event-queue overflow in 24h "
                            f"({flood_total} agent_flooding events, enumerated by group)")
        lines.append(f"\nAgent event-queue overflow (agent_flooding, 24h): "
                     f"**{flood_total}** across {len(flooding)} agent(s)"
                     + (": " + ", ".join(f"{a} ({n})" for a, n in flooding) if flooding else "")
                     + "\n")

    # --- Slice 4: per-agent heartbeat (catch agent compromise / death) -------
    # An agent that stops reporting may be compromised, OOMKilled, or evicted.
    # Each registered agent should have at least one event in the last 2h
    # under normal operation (rootcheck, syscheck, syscollector keepalives).
    # Silence on a specific agent is the strongest tell that something on
    # that node is wrong — surface it.
    body = {
        "size": 0,
        "query": {"range": {"@timestamp": {"gte": "now-2h"}}},
        "aggs": {"by_agent": {"terms": {"field": "agent.name", "size": 50}}},
    }
    data = wz.query(body)
    seen_agents: set[str] = set()
    if data:
        for b in data.get("aggregations", {}).get("by_agent", {}).get("buckets", []):
            seen_agents.add(b["key"])

    # Cross-reference against registered agents (agent_control -l output via
    # manager exec). Skip if exec fails — this is a best-effort enrichment.
    agent_list_raw = run(
        "kubectl exec -n security wazuh-manager-master-0 -c wazuh-manager -- "
        "/var/ossec/bin/agent_control -l 2>/dev/null", timeout=10,
    )
    registered: list[str] = []
    if not agent_list_raw:
        # No registered-agent list => silent_agents is empty => agent-compromise
        # detection is off, with no finding emitted to say so.
        DEGRADED.record(_scope(), "Wazuh manager (agent_control -l)",
                        "could not enumerate registered agents — silent-agent "
                        "detection disabled")
    if agent_list_raw:
        # Parse lines like: "   ID: 022, Name: k8s-nuc14-02, IP: any, Active"
        # Use [^,]+? lazy to stop at the first comma after "Name: ".
        for line in agent_list_raw.splitlines():
            m = re.search(r"Name:\s+([^,]+?),.*Active", line)
            if m and "(server)" not in line:
                registered.append(m.group(1).strip())

    silent_agents = [a for a in registered if a not in seen_agents]
    if registered:
        lines.append(f"\nRegistered agents: **{len(registered)}** "
                     f"(seen in last 2h: {len(registered) - len(silent_agents)})\n")
        if silent_agents:
            for a in silent_agents:
                f.add(WARNING, f"Wazuh agent `{a}` silent for >2h — possible compromise, OOM, or eviction")
                cprint(C.YELLOW, f"  🟡 agent silent >2h: {a}")
        else:
            cprint(C.GREEN, f"  🟢 All {len(registered)} agents reporting within 2h")
    else:
        cprint(C.YELLOW, "  🟡 Could not enumerate registered agents (manager exec failed)")
        lines.append("\n_Could not enumerate registered agents to cross-reference silence._\n")

    return f.worst(), f, "\n".join(lines)


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------

SECTION_NAMES = [
    "SOPS Encryption Coverage",
    "Sensitive Data Exposure",
    "Git History Secret Scan",
    "CVE / Vulnerability Check",
    "Authentik Login Analysis",
    "External Attack Patterns",
    "Error Rate Spike Detection (ES)",
    "RBAC & Pod Security",
    "External Exposure Inventory",
    "Certificate Integrity",
    "Flux Security Posture",
    "UniFi Network Security",
    "Authentik Outpost Ingress Suppression",
    "Wazuh SIEM Findings",
]


_TIER_ROUTE_LABEL = {
    rm.CRITICAL: "urgent page (audible)",
    rm.HIGH:     "briefing (non-urgent)",
    rm.MEDIUM:   "maintenance-window queue",
    rm.LOW:      "weekly batch / dashboard",
}


def _render_tier_block(scored: list) -> list[str]:
    """Markdown for the contextual-tier grouping. CVE-ID-free: identifies
    findings by image/component/section only, never by the raw title (which the
    committed report renders elsewhere but must not gain NEW CVE detail here)."""
    from collections import Counter
    tier_ct: Counter = Counter()
    intrinsic_ct: Counter = Counter()
    crits: list = []
    candidates: dict[str, str] = {}   # app token → tier
    for section in scored:
        for sev_emoji, _msg, _im, res in section:
            tier_ct[res.tier] += 1
            intrinsic_ct[SEVERITY_MAP.get(sev_emoji, sev_emoji)] += 1
            ident = res.finding.image or res.finding.component or res.finding.subsection
            if res.tier == rm.CRITICAL:
                crits.append((ident, res))
            if res.exposure == rm.EXTERNAL_UNAUTH:
                c = rm.matched_self_auth_candidate(res.finding)
                if c:
                    candidates[c] = res.tier

    doc: list[str] = ["\n## Contextual Risk Tiers\n\n"]
    doc.append("> Additive lens (exposure × exploited-in-KEV × nature). Intrinsic "
               "severity is retained on every finding; tier is the primary "
               "routing signal.\n\n")
    doc.append("| Tier | Count | Routes to |\n|------|-------|-----------|\n")
    for tier in (rm.CRITICAL, rm.HIGH, rm.MEDIUM, rm.LOW):
        doc.append(f"| {tier} | {tier_ct.get(tier, 0)} | {_TIER_ROUTE_LABEL[tier]} |\n")
    intr = ", ".join(f"{intrinsic_ct[k]} {k}" for k in
                     ("critical", "warning", "accepted", "clean", "monitor", "deferred")
                     if intrinsic_ct.get(k))
    doc.append(f"\n_Intrinsic severity (retained): {intr or 'none'}._\n")

    doc.append("\n### 🔴 Contextual CRITICALs (external-unauth + exploited-in-KEV + real vuln)\n\n")
    if not crits:
        doc.append("None — no finding is externally-exposed AND exploited-in-the-wild "
                   "AND a real vuln. On this homelab that is the expected state.\n")
    else:
        for ident, res in crits:
            doc.append(f"- `{ident}` — {res.rationale}\n")

    if candidates:
        doc.append("\n### Self-auth allowlist CANDIDATES (surfaced, NOT downgraded)\n\n")
        doc.append("These external apps ship their own login but are NOT operator-blessed "
                   "in `SELF_AUTH_APPS`, so they score external-unauth (→ HIGH). To treat "
                   "an app's own auth as a verified boundary (→ MEDIUM), add its token to "
                   "`SELF_AUTH_APPS` in `runbooks/lib/risk_model.py` (reviewed, like an AR):\n\n")
        for tok in sorted(candidates):
            doc.append(f"- `{tok}` — currently scored {candidates[tok].upper()} (external-unauth)\n")
    return doc


def write_report(
    timestamp: str,
    results: list[tuple[str, Findings, str]],
    scored: list | None = None,
) -> None:
    doc = [
        f"# Security Audit — {timestamp}\n\n",
        "> Auto-generated by security-check.py — do not hand-edit. "
        "Sensitive values redacted as [DOMAIN], [NAME], [EMAIL].\n\n---\n\n",
    ]

    for i, (status, findings, body) in enumerate(results, 1):
        name = SECTION_NAMES[i - 1]
        doc.append(f"## {i}. {name}\n\n**Status: {status}**\n\n")
        doc.append(redact(body))
        doc.append("\n---\n\n")

    # Summary table
    doc.append("## Summary\n\n")
    doc.append("| Section | Status | Findings |\n")
    doc.append("|---------|--------|----------|\n")
    for i, (status, findings, _) in enumerate(results, 1):
        name = SECTION_NAMES[i - 1]
        doc.append(f"| {i}. {name} | {status} | {findings.summary_cell()} |\n")

    # Contextual tier grouping (Phase 2). Rendered from the scored findings.
    if scored is not None:
        doc.extend(_render_tier_block(scored))

    # Priority actions
    criticals = [(SECTION_NAMES[i], f) for i, (s, f, _) in enumerate(results) if s == CRITICAL]
    warnings  = [(SECTION_NAMES[i], f) for i, (s, f, _) in enumerate(results) if s == WARNING]

    if criticals or warnings:
        doc.append("\n## Priority Actions\n\n")
        if criticals:
            doc.append("### 🔴 Critical\n\n")
            for name, f in criticals:
                for sev, msg, _ in f._items:
                    if sev == CRITICAL:
                        doc.append(f"- **{name}**: {msg}\n")
        if warnings:
            doc.append("\n### 🟡 Warning\n\n")
            for name, f in warnings:
                for sev, msg, _ in f._items:
                    if sev == WARNING:
                        doc.append(f"- **{name}**: {msg}\n")

    OUTPUT.write_text("".join(doc))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

_SECTION_SLUGS = [
    "s1_sops_coverage",
    "s2_sensitive_exposure",
    "s3_git_history",
    "s4_cve_check",
    "s5_authentik_logins",
    "s6_attack_patterns",
    "s6a_error_rate_spikes",
    "s7_rbac_pod_security",
    "s8_external_exposure",
    "s9_certificates",
    "s10_flux_posture",
    "s11_unifi",
    "s12_authentik_outposts",
    "s13_wazuh_siem",
]

# Adding a section means touching BOTH lists. When only one is updated, the
# mismatch used to surface as an IndexError inside write_report() — i.e. AFTER
# the full scan had already run, discarding every result and leaving the section
# INCOMPLETE with no findings written. Fail at import instead, so the drift costs
# a second rather than a whole audit. Do NOT soften this into a bounds-check
# fallback: a silently mislabelled section is drift that never gets fixed.
assert len(SECTION_NAMES) == len(_SECTION_SLUGS), (
    f"section list drift: {len(SECTION_NAMES)} SECTION_NAMES vs "
    f"{len(_SECTION_SLUGS)} _SECTION_SLUGS — both must list every section"
)


def _build_indexes() -> tuple["rm.ExposureIndex | None", "rm.KevIndex"]:
    """Build the exposure + KEV indexes ONCE per run (threaded into scoring).

    Exposure fails soft to None (model then defaults every finding to internal —
    conservative, not dismissive). KEV fails soft to an UNKNOWN feed (never a
    silent 'not exploited') — that behaviour lives inside KevIndex.load().
    """
    try:
        idx = rm.load_exposure_index()
    except Exception as e:  # noqa: BLE001
        cprint(C.YELLOW, f"  · exposure index unavailable ({e}) — findings default to internal")
        DEGRADED.record("risk_scoring", "exposure index",
                        f"{type(e).__name__} — every finding defaults to internal "
                        f"exposure, systematically downgrading tiers")
        idx = None
    kev = rm.KevIndex.load()
    if not kev.loaded:
        DEGRADED.record("risk_scoring", "CISA KEV feed",
                        f"unavailable ({kev.source}) — every exploited-axis is UNKNOWN")
    kw = C.GREEN if kev.loaded else C.RED
    cprint(kw, f"  · KEV feed: {kev.source}"
               + (f" (catalog {kev.catalog_version}, {len(kev.cve_ids)} CVEs)"
                  if kev.loaded else " — every exploited-axis is UNKNOWN (visible, not scored safe)"))
    if idx is not None:
        cprint(C.CYAN, f"  · exposure index: {len(idx.external_unauth)} external-unauth, "
                       f"{len(idx.external_auth)} external-auth, {len(idx.internal_apps)} internal")
    return idx, kev


def _score_all(results: list, *, exposure_index, kev_index) -> list:
    """Score every finding once. Returns a list parallel to `results`; each
    entry is a list of (sev_emoji, msg, item_meta, ScoreResult) aligned to that
    section's Findings._items. Faithful to the harness: builds each Finding via
    rm.Finding.from_db_row (same image/CVE/AR parsing as reading the DB row)."""
    scored: list = []
    for idx, (_status, findings, _body) in enumerate(results):
        subsection = _SECTION_SLUGS[idx] if idx < len(_SECTION_SLUGS) else f"s{idx}"
        section_scored = []
        for sev_emoji, msg, item_meta in findings._items:
            intrinsic = SEVERITY_MAP.get(sev_emoji, sev_emoji)
            fin = rm.Finding.from_db_row({
                "finding_id": None,
                "severity": intrinsic,
                "title": msg,
                "metadata": {**(item_meta or {}), "subsection": subsection},
            })
            res = rm.score(fin, exposure_index=exposure_index, kev_index=kev_index)
            section_scored.append((sev_emoji, msg, item_meta, res))
        scored.append(section_scored)
    return scored


def _route_text(section_title: str, msg: str, res) -> str:
    return (f"[{res.tier.upper()}] {section_title}: {msg}\n"
            f"({res.rationale})")


def _emit_findings(writer: FindingsWriter, results: list, scored: list) -> None:
    """Persist each finding to sweep-history WITH its contextual tier, and route
    it by tier.

    ADDITIVE: intrinsic severity is still written (writer.emit(severity=...));
    the contextual tier is stored ALONGSIDE it in metadata (risk_tier + axes),
    never replacing it — the change is fully reversible.

    Routing (Phase 2): CRITICAL pages (urgent), HIGH surfaces as a non-urgent
    briefing, MEDIUM/LOW never notify. Live sending is GATED behind
    SWEEP_NOTIFY_BY_TIER (default DRY) so an unattended run records the decision
    without paging until the operator opts in; the decision is always persisted.
    """
    if not writer.enabled:
        return
    route_live = os.environ.get("SWEEP_NOTIFY_BY_TIER", "").strip().lower() in (
        "1", "true", "live", "yes", "on")
    evidence = (str(OUTPUT.relative_to(REPO_ROOT))
                if str(OUTPUT).startswith(str(REPO_ROOT)) else str(OUTPUT))
    for idx, (_status, findings, _body) in enumerate(results):
        subsection = _SECTION_SLUGS[idx] if idx < len(_SECTION_SLUGS) else f"s{idx}"
        section_title = SECTION_NAMES[idx] if idx < len(SECTION_NAMES) else subsection
        for (sev_emoji, msg, item_meta), (_s, _m, _im, res) in zip(
                findings._items, scored[idx]):
            meta: dict = {"section_title": section_title}
            meta.update(item_meta or {})
            # Contextual tier + axes — additive, never overwrites `severity`.
            meta["risk_tier"] = res.tier
            meta["risk_exposure"] = res.exposure
            meta["risk_exploited"] = res.exploited          # True | False | None
            meta["risk_exploited_reason"] = res.exploited_reason
            meta["risk_nature"] = res.nature
            meta["risk_unknown_exploited"] = res.unknown_exploited
            meta["risk_rationale"] = res.rationale          # CVE-ID-free by construction
            if res.exposure == rm.EXTERNAL_UNAUTH and rm.is_self_auth_candidate(res.finding):
                meta["self_auth_candidate"] = True

            # Route by tier (dry unless opted in). Decision recorded either way.
            dec = _notify.route_finding(
                res.tier, text=_route_text(section_title, msg, res),
                dry_run=not route_live)
            meta["route_channel"] = dec.channel
            meta["route_urgent"] = dec.urgent
            meta["route_sent"] = dec.sent

            writer.emit(severity=sev_emoji, title=msg, subsection=subsection,
                        evidence_path=evidence, metadata=meta)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Security audit for the homelab cluster.",
    )
    parser.add_argument(
        "--postgres-dsn",
        default=os.environ.get("SWEEP_PG_DSN"),
        help=(
            "Postgres DSN for sweep-history. If unset and SWEEP_PG_DSN env "
            "var is also unset, findings are written to markdown only."
        ),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Crash veto — docs/sops/audit-script-correctness.md, incident 2026-08-24.

    sweep-run.py scores a step "completed" on rc in (0, 1, 2) -- 1/2 normally
    meaning "found findings". An uncaught Python traceback ALSO exits 1, so
    without this wrapper a mid-run crash reads as a clean pass and the
    auto-close step resolves every open security finding this run never
    re-examined. Return 3 on purpose -- outside the "completed" set.
    """
    args = _parse_args(argv)
    try:
        return _main_impl(args)
    except Exception as exc:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        try:
            with FindingsWriter(
                dsn=args.postgres_dsn,
                section="security",
                cycle_id=cycle_id_from_env(),
                trigger=trigger_from_env(),
                git_head=git_head(),
                producer="script",
            ) as writer:
                writer.mark_incomplete(f"security-check aborted: {type(exc).__name__}: {exc}")
                writer.close(verdict="red")
        except Exception as veto_exc:  # noqa: BLE001
            print(f"CRITICAL: the crash veto could not be recorded "
                  f"({type(veto_exc).__name__}: {veto_exc}) — open security "
                  f"findings may be auto-closed by this cycle and must be "
                  f"re-verified by hand")
        return 3


def _main_impl(args) -> int:
    os.chdir(REPO_ROOT)

    cprint(C.BOLD + C.BLUE, "=" * 60)
    cprint(C.BOLD + C.BLUE, " Security Audit — Kubernetes Homelab")
    cprint(C.BOLD + C.BLUE, "=" * 60)
    print(f"Date   : {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"Output : {OUTPUT}")
    if args.postgres_dsn:
        print(f"Sweep  : enabled (cycle={cycle_id_from_env('<new>')})")
    print()

    if not load_sensitive():
        return 1

    cprint(C.CYAN, f"Sensitive vars loaded — DOMAIN={len(_sensitive['DOMAIN'])}c, "
                   f"NAME={len(_sensitive['NAME'])}c, EMAIL={len(_sensitive['EMAIL'])}c")

    global _ACCEPTED_RISKS
    _ACCEPTED_RISKS = load_accepted_risks()
    if _POLICY_LOAD_FAILED and not os.environ.get("SWEEP_ALLOW_NO_POLICY"):
        cprint(C.RED, "  ✖ ABORT: accepted-risk policy store unreachable "
                      f"({_POLICY_LOAD_FAILED})")
        cprint(C.RED, "    Continuing would unsuppress EVERY accepted risk and "
                      "report them as fresh criticals —")
        cprint(C.RED, "    a false-alarm flood that looks exactly like a real "
                      "security regression.")
        cprint(C.RED, "    Fix the policy store, or set SWEEP_ALLOW_NO_POLICY=1 "
                      "to run unsuppressed deliberately.")
        return 2
    if _ACCEPTED_RISKS:
        cprint(C.CYAN, f"Accepted risks loaded — {len(_ACCEPTED_RISKS)} entries: "
                       f"{', '.join(sorted(_ACCEPTED_RISKS.keys()))}")

    # Write preflight: prove the findings DB is reachable BEFORE spending
    # minutes on 13 sections + three port-forwards. The writer is only opened
    # at the very end, so without this a DB outage discards a fully completed
    # run (all sections ran, then the end-of-run connect threw). Markdown-only
    # runs (no DSN) preflight to a no-op and proceed.
    try:
        FindingsWriter.preflight(args.postgres_dsn)
    except Exception as e:
        cprint(C.RED, f"Findings DB preflight FAILED: {e}")
        cprint(C.RED, "  Refusing to run the audit — its findings would be written at the")
        cprint(C.RED, "  end and lost. Fix SWEEP_PG_DSN / the database, or unset the DSN to")
        cprint(C.RED, "  run in markdown-only mode.")
        return 2

    results: list[tuple[str, Findings, str]] = []

    # Sections 1-4: no Elasticsearch needed
    results.append(s1_sops_coverage())
    results.append(s2_sensitive_exposure())
    results.append(s3_git_history())
    results.append(s4_cve_check())

    # Sections 5-6: need Elasticsearch port-forward
    cprint(C.CYAN, "\nStarting Elasticsearch port-forward for sections 5-6...")
    with ElasticPortForward() as es:
        results.append(s5_authentik_logins(es))
        results.append(s6_attack_patterns(es))
        results.append(s6a_error_rate_spikes(es))

    # Sections 8-12: no Elasticsearch
    results.append(s7_rbac_pod_security())
    results.append(s8_external_exposure())
    results.append(s9_certificates())
    results.append(s10_flux_posture())
    results.append(s11_unifi())
    results.append(s12_authentik_outposts())

    # Section 13: Wazuh SIEM findings (separate indexer cluster)
    cprint(C.CYAN, "\nStarting Wazuh indexer port-forward for section 13...")
    with WazuhPortForward() as wz:
        results.append(s13_wazuh_siem(wz))

    # Contextual risk scoring — build indexes ONCE, score every finding.
    cprint(C.CYAN, "\nContextual risk scoring (exposure × exploited × nature)...")
    exposure_index, kev_index = _build_indexes()
    scored = _score_all(results, exposure_index=exposure_index, kev_index=kev_index)

    # Write report
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    write_report(timestamp, results, scored)

    # Final summary
    total_crit = sum(1 for s, _, _ in results if s == CRITICAL)
    total_warn = sum(1 for s, _, _ in results if s == WARNING)
    total_ok   = sum(1 for s, _, _ in results if s == OK)

    # Emit findings to sweep-history (no-op without DSN)
    verdict = "red" if total_crit > 0 else ("yellow" if total_warn > 0 else "green")
    with FindingsWriter(
        dsn=args.postgres_dsn,
        section="security",
        cycle_id=cycle_id_from_env(),
        trigger=trigger_from_env(),
        git_head=git_head(),
        producer="script",
    ) as writer:
        _emit_findings(writer, results, scored)
        # s4 classifies "is this CVE fixable by a newer tag?" through the
        # check-all-versions registry oracle, which is a SEPARATE module with
        # its own DegradationLog. A throttled registry therefore degrades the
        # SECURITY section's fixability verdict while recording the reason in
        # someone else's log, where our veto would never see it. Drain it.
        _vc_log = getattr(_VER_CHECKER, "degraded", None) if _VER_CHECKER else None
        if _vc_log:
            for _r in _vc_log.reasons:
                DEGRADED.record("s4_cve_check (image-tag oracle)",
                                "check-all-versions registry lookup", _r)
        # Veto stale-finding auto-close if ANY dependency degraded this run.
        # The run still completes and reports everything it could measure —
        # this only stops the writer reading "absent" as "resolved" for the
        # checks that could not execute. See docs/sops/sweep-findings-lifecycle.md.
        DEGRADED.apply(writer)
        writer.close(verdict=verdict)

    # Contextual-tier summary to the terminal (intrinsic count secondary).
    from collections import Counter as _Counter
    tier_ct = _Counter(res.tier for section in scored for (_se, _m, _im, res) in section)
    cprint(C.BOLD, f" Tiers: {tier_ct.get(rm.CRITICAL,0)} critical  "
                   f"{tier_ct.get(rm.HIGH,0)} high  {tier_ct.get(rm.MEDIUM,0)} medium  "
                   f"{tier_ct.get(rm.LOW,0)} low  "
                   f"(intrinsic: {total_crit} critical / {total_warn} warning)")

    print()
    cprint(C.BOLD + C.BLUE, "=" * 60)
    cprint(C.BOLD, f" Results: {total_crit} critical  {total_warn} warning  {total_ok} ok")
    cprint(C.BOLD + C.BLUE, "=" * 60)
    print(f"\nReport written to: {OUTPUT}\n")

    return 1 if total_crit > 0 else 0


if __name__ == "__main__":
    sys.exit(main())
