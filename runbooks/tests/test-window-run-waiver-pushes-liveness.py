#!/usr/bin/env python3
"""A recorded waiver refreshes the Pushgateway liveness figures (2026-12-08).

Before: only --finalize pushed. Recording a waiver took the occurrence out of
window_runs_missing_count in the ledger, but Prometheus kept the old snapshot,
so MaintenanceWindowMissed / MaintenanceWindowsRepeatedlyMissed stayed firing
until some unrelated finalize or sweep pushed (two waivers on 2026-12-08:
missing=2 in Prometheus, 0 in the ledger, until an explicit push).

Pinned, through main() (behaviour, not source text):
  - waived + record ok          -> exactly one push, rc 0
  - waived + record failed (2)  -> no push, rc 2 preserved
  - waived + no DSN (real _record, rc 2) -> no push
  - waived + push raises        -> rc 0 unchanged
  - finalize still pushes; plain insert and the OPEN `running` row do not
    (controls: the gate is not simply "always push")
Run: python3 runbooks/tests/test-window-run-waiver-pushes-liveness.py"""
import importlib.util, os, sys
from pathlib import Path

for k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[k]
R = Path(__file__).resolve().parents[1]
os.environ.setdefault("_MISE_ACTIVATED", "1")
os.environ.pop("SWEEP_PG_DSN", None)
sys.path.insert(0, str(R)); sys.path.insert(0, str(R / "lib"))
sp = importlib.util.spec_from_file_location("wrr", R / "window-run-record.py")
wrr = importlib.util.module_from_spec(sp); sp.loader.exec_module(wrr)
FAIL = []


def check(n, ok, d=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {n}" + ("" if ok else f"  {d}"))
    if not ok:
        FAIL.append(n)


calls = []
wrr.push_liveness_best_effort = lambda *a, **k: calls.append(1)
real_record = wrr._record

WAIVE = ["--slot", "nightly", "--outcome", "waived", "--trigger", "ad-hoc",
         "--run-date", "2026-12-06", "--notes", "operator waived it (test)"]
FIN = ["--slot", "nightly", "--outcome", "green", "--trigger", "cron", "--finalize"]
PLAIN = ["--slot", "nightly", "--outcome", "green", "--trigger", "cron"]
OPEN = ["--slot", "nightly", "--outcome", "running", "--trigger", "cron"]


def run(argv, record_rc):
    wrr._record = (lambda a=None: record_rc) if record_rc is not None else real_record
    calls.clear()
    return wrr.main(argv), list(calls)


rc, c = run(WAIVE, 0)
check("waived recorded -> pushes once, rc 0", rc == 0 and c == [1], (rc, c))
rc, c = run(WAIVE, 2)
check("waived not recorded (rc 2) -> no push, rc preserved", rc == 2 and not c, (rc, c))
rc, c = run(WAIVE, None)  # real _record, SWEEP_PG_DSN unset -> rc 2
check("waived with no DSN (real _record) -> rc 2, no push", rc == 2 and not c, (rc, c))

# controls: the gate is selective
rc, c = run(FIN, 0)
check("control: finalize still pushes once", rc == 0 and c == [1], (rc, c))
rc, c = run(PLAIN, 0)
check("control: plain terminal insert does not push", rc == 0 and not c, (rc, c))
rc, c = run(OPEN, 0)
check("control: OPEN running row does not push", rc == 0 and not c, (rc, c))

# a raising push never changes the exit code of a recorded waiver
wrr._record = lambda a=None: 0
wrr.push_liveness_best_effort = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("x"))
check("waived + push raises -> rc 0 unchanged", wrr.main(WAIVE) == 0)

print("\nFAILED: " + ", ".join(FAIL) if FAIL else "\nALL PASS")
sys.exit(1 if FAIL else 0)
