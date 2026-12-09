#!/usr/bin/env python3
"""
Regression test for the section-5 Authentik failed-login query budget.

Same defect class as section 6 (F-510bd6d5, test-s6-attack-query-timeout.py):
s5_authentik_logins() issued its five-wildcard, 7-day query with
ElasticPortForward.query()'s default timeout=15, which _exec_search caps at
40s. Replayed 2026-12-09 the query took 36.3s even in its CHEAPER form
(size=0, no aggregation), so the production shape sits at the cap; sweep
cycle ed638981 lost all three attempts while section 7 succeeded against the
same index, and the healthy-but-slow indexer was recorded as "Elasticsearch
unavailable" — the whole security section went INCOMPLETE and auto-close
was vetoed.

Contract, asserted through the module's own functions:
  1. The budget's wall-clock cap clears the measured lower-bound latency with
     >= 1.5x headroom (the measured figure excludes the agg + size=50 cost).
  2. s5 issues BOTH of its queries with that budget, not the default.
  3. A None result is reported NOT MEASURED — never a clean "no failed
     logins", and no longer the misleading "Elasticsearch unavailable".
  4. COMMISSIONING STRAW: the pre-fix default fails the headroom contract.

Run: python3 runbooks/tests/test-s5-authentik-query-timeout.py
"""
from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import sys
from pathlib import Path

os.environ.setdefault("_MISE_ACTIVATED", "1")
ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
_spec = importlib.util.spec_from_file_location("sc", ROOT / "runbooks" / "security-check.py")
sc = importlib.util.module_from_spec(_spec)
with contextlib.redirect_stdout(io.StringIO()):
    _spec.loader.exec_module(sc)

PASS = FAIL = 0
HEADROOM = 1.5


def check(name: str, ok: bool, detail: str = "") -> None:
    global PASS, FAIL
    if ok:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}" + (f"\n        {detail}" if detail else ""))


class EsStub:
    """Records each query's timeout. The first (failed-login) query answers
    `first`; every later query answers an empty-but-valid result."""

    def __init__(self, first):
        self.calls: list[int] = []
        self.first = first

    def query(self, body, timeout=15):
        self.calls.append(timeout)
        if len(self.calls) == 1:
            return self.first
        return {"hits": {"total": {"value": 0}}, "aggregations": {}}


def run_s5(es):
    with contextlib.redirect_stdout(io.StringIO()):
        return sc.s5_authentik_logins(es)


def headroom_ok(timeout: int) -> bool:
    return sc._search_cap_seconds(timeout) >= HEADROOM * sc.S5_LOGIN_QUERY_MEASURED_S


# 1 — the budget
cap = sc._search_cap_seconds(sc.S5_LOGIN_QUERY_TIMEOUT_S)
check(f"budget cap clears {HEADROOM}x the replayed {sc.S5_LOGIN_QUERY_MEASURED_S}s latency",
      headroom_ok(sc.S5_LOGIN_QUERY_TIMEOUT_S), f"cap={cap}s")

# 3 — None on the failed-login query is NOT MEASURED
es = EsStub(first=None)
status, f, body = run_s5(es)
msgs = [m for _, m, _ in f._items]
check("failed-login query is issued with the S5 budget",
      bool(es.calls) and es.calls[0] == sc.S5_LOGIN_QUERY_TIMEOUT_S, f"calls={es.calls}")
check("None result -> WARNING saying NOT MEASURED",
      status == sc.WARNING and any("NOT MEASURED" in m for m in msgs), f"{msgs}")
check("None result is not labelled 'Elasticsearch unavailable'",
      not any("Elasticsearch unavailable" in m for m in msgs), f"{msgs}")
check("None result never reads as 'no failed login'",
      not any("no failed login" in m.lower() for m in msgs) and "No failed login" not in body)

# 2 — a completing failed-login query lets the 401/403 query run, also budgeted
es2 = EsStub(first={"hits": {"total": {"value": 3}},
                    "aggregations": {"by_pod": {"buckets": [{"key": "p", "doc_count": 3}]}}})
run_s5(es2)
check("cross-app auth-failure query is issued with the S5 budget too",
      len(es2.calls) >= 2 and es2.calls[1] == sc.S5_LOGIN_QUERY_TIMEOUT_S, f"calls={es2.calls}")

# 4 — COMMISSIONING STRAW
check("STRAW: the pre-fix default (15s -> 40s cap) fails the headroom contract",
      not headroom_ok(15), f"default cap={sc._search_cap_seconds(15)}s")

print(f"\n{PASS} passed, {FAIL} failed")
sys.exit(1 if FAIL else 0)
