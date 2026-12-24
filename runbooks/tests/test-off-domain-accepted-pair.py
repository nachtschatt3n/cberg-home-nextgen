#!/usr/bin/env python3
"""Regression test: an off-domain external host is accepted only as the exact
`<route>=<host>` pair in security_acceptances (2026-12-24).

The off-domain check had no acceptance path, so two intentionally public routes
stayed critical for weeks. Accepting by route name alone would blind it: an
accepted route that gains another foreign host must still raise. Synthetic data.

Run:  python3 runbooks/tests/test-off-domain-accepted-pair.py
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RB = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RB))
spec = importlib.util.spec_from_file_location("security_check", RB / "security-check.py")
mod = importlib.util.module_from_spec(spec)
sys.modules["security_check"] = mod
spec.loader.exec_module(mod)

D = "home.example"
OWN, SHOP, EVIL = ("ns", "app", "app.home.example"), ("ns", "shop", "shop.test"), ("ns", "shop", "evil.test")
CASES = [
    ("own domain never raises", [OWN], set(), []),
    ("foreign host raises", [SHOP], set(), [SHOP]),
    ("route name alone does not accept the host", [SHOP], {"shop"}, [SHOP]),
    ("exact pair accepts", [SHOP], {"shop=shop.test"}, []),
    ("second foreign host on an accepted route raises", [SHOP, EVIL], {"shop", "shop=shop.test"}, [EVIL]),
    ("same host on another route raises", [("ns", "other", "shop.test")], {"shop=shop.test"}, [("ns", "other", "shop.test")]),
]
bad = 0
for name, hosts, accepted, want in CASES:
    got = mod.off_domain_routes(hosts, D, accepted)
    ok = got == want
    bad += not ok
    print(("PASS" if ok else "FAIL"), name, "" if ok else f"got={got}")
sys.exit(1 if bad else 0)
