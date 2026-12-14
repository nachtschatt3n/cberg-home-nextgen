"""Regression test: serial (attended) windows treat overlap as run ORDER.

Operator decision 2026-12-14: attended scheduling was "not aggressive enough,
the plans will be expired before execution". 11 vetted plans had been placed
one per weekend into late January because every pair overlapping on
`monitoring` (declared by most plans only because their gates READ
Prometheus) raised an INTERFERENCE warning, which SOP Test 3 forbids.

Contract (maintenance-plan.py slot_interference):
  * unattended window: any namespace / shared overlap -> INTERFERENCE warning
    (unchanged, strict);
  * serial window (attended / on-demand / serial: true): overlap -> SERIALIZE
    note only, EXCEPT same object in touches.resources, or both plans touch
    SHARED_INFRA_FLOOR infra -> still an INTERFERENCE warning;
  * no overlap -> nothing in either window.
The detector must not go blind: the strict branch and both serial exceptions
are each asserted to still fire.

Run:  python3 runbooks/tests/test-maintenance-plan-serial-interference.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("mp", REPO / "runbooks/maintenance-plan.py")
mp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mp)

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {detail}"))
    if not ok:
        FAILURES.append(name)


def plan(pid, ns=(), shared=(), resources=()):
    return {"plan_id": pid, "touches": {"namespaces": list(ns), "shared": list(shared),
                                         "resources": list(resources)}}


NIGHTLY = {"id": "nightly", "mode": "unattended"}
SAT = {"id": "sat-attended", "mode": "attended"}
NOW = {"id": "now", "_on_demand": True}

MON_A = plan("grafana-x", ns=["monitoring"], shared=["monitoring"])
MON_B = plan("mealie-x", ns=["office"], shared=["monitoring", "authentik"])
SAME_OBJ_A = plan("a", ns=["media"], resources=["helmrelease/plex"])
SAME_OBJ_B = plan("b", ns=["media"], resources=["helmrelease/plex"])
CORE_A = plan("c", shared=["storage/longhorn", "monitoring"])
CORE_B = plan("d", shared=["longhorn", "monitoring"])
DISJOINT_A = plan("e", ns=["ai"], shared=[])
DISJOINT_B = plan("f", ns=["office"], shared=["authentik"])


def main() -> int:
    print("serial-window interference:")
    w, n = mp.slot_interference("nightly:2026-12-15", [MON_A, MON_B], NIGHTLY)
    check("nightly: monitoring overlap is still an INTERFERENCE warning",
          len(w) == 1 and w[0].startswith("INTERFERENCE") and not n, f"{w} {n}")

    w, n = mp.slot_interference("sat-attended:2026-12-26", [MON_A, MON_B], SAT)
    check("attended: monitoring overlap is a SERIALIZE note, not a warning",
          not w and len(n) == 1 and n[0].startswith("SERIALIZE"), f"{w} {n}")

    w, n = mp.slot_interference("now:2026-12-14", [MON_A, MON_B], NOW)
    check("on-demand: same as attended", not w and len(n) == 1, f"{w} {n}")

    w, n = mp.slot_interference("sat-attended:2026-12-26", [SAME_OBJ_A, SAME_OBJ_B], SAT)
    check("attended: same object still warns",
          len(w) == 1 and "same object" in w[0] and not n, f"{w} {n}")

    w, n = mp.slot_interference("sun-attended:2026-12-27", [CORE_A, CORE_B], SAT)
    check("attended: both on cluster-core (longhorn) still warns",
          len(w) == 1 and "cluster-core" in w[0], f"{w} {n}")

    for win, name in ((NIGHTLY, "nightly"), (SAT, "attended")):
        w, n = mp.slot_interference("x:2026-12-26", [DISJOINT_A, DISJOINT_B], win)
        check(f"{name}: disjoint plans produce nothing", not w and not n, f"{w} {n}")

    # tolerate hand-written shapes (bare string, None, dict items)
    odd = {"plan_id": "g", "touches": {"namespaces": "office", "shared": None,
                                         "resources": [{"kind": "x"}]}}
    w, n = mp.slot_interference("sat-attended:2026-12-26", [odd, MON_B], SAT)
    check("odd touches shapes do not raise", True)
    print("OK" if not FAILURES else f"FAILED: {FAILURES}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
