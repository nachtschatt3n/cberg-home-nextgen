#!/usr/bin/env python3
"""sweep-run.py must re-exec under the repo .venv interpreter, never a bare
"python3" (which `mise exec` resolves to the mise TOOL python, missing psycopg
once the [tools] python pin drifts from the venv's base interpreter), and a
missing psycopg must fail loud as an interpreter defect, not be scored as a
dead port-forward.

Run: python3 runbooks/tests/test-sweep-run-venv-reexec.py
"""
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "runbooks" / "sweep-run.py"
FAILS = []


def check(cond, msg):
    print(("ok   " if cond else "FAIL ") + msg)
    if not cond:
        FAILS.append(msg)


def load_capturing_execvp():
    captured = {}
    real_execvp = os.execvp

    def fake_execvp(file, args):
        captured["file"], captured["args"] = file, list(args)
        raise SystemExit(0)

    with tempfile.TemporaryDirectory() as d:
        fake_mise = Path(d) / "mise"
        fake_mise.write_text("#!/bin/sh\n")
        fake_mise.chmod(0o755)
        saved = {k: os.environ.get(k) for k in ("PATH", "_MISE_ACTIVATED")}
        os.environ["PATH"] = d + os.pathsep + (saved["PATH"] or "")
        os.environ.pop("_MISE_ACTIVATED", None)
        os.execvp = fake_execvp
        try:
            spec = importlib.util.spec_from_file_location("sweep_run_reexec", SCRIPT)
            mod = importlib.util.module_from_spec(spec)
            try:
                spec.loader.exec_module(mod)
            except SystemExit:
                pass
        finally:
            os.execvp = real_execvp
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    return captured


cap = load_capturing_execvp()
check("args" in cap, "module import re-execs through mise when _MISE_ACTIVATED is unset")
if "args" in cap:
    args = cap["args"]
    i = args.index("--") + 1 if "--" in args else -1
    interp = args[i] if i > 0 else ""
    check(interp != "python3", f"re-exec interpreter is not a bare 'python3' (got {interp!r})")
    venv_py = REPO / ".venv" / "bin" / "python3"
    if venv_py.exists():
        check(interp == str(venv_py), "re-exec names the repo .venv interpreter when it exists")

# Loud-fail contract: _pg_probe must raise SystemExit naming the interpreter
# when psycopg is missing, instead of returning a probe that always "fails".
os.environ["_MISE_ACTIVATED"] = "1"
spec = importlib.util.spec_from_file_location("sweep_run_probe", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
saved_mod = sys.modules.get("psycopg")
sys.modules["psycopg"] = None   # makes `import psycopg` raise ImportError
try:
    try:
        mod._pg_probe("postgresql://x@127.0.0.1:1/x")
        check(False, "_pg_probe raises when psycopg is missing")
    except SystemExit as e:
        check("not a dead port-forward" in str(e),
              "_pg_probe's missing-driver error says it is not a dead forward")
finally:
    if saved_mod is None:
        sys.modules.pop("psycopg", None)
    else:
        sys.modules["psycopg"] = saved_mod

if FAILS:
    print(f"\n{len(FAILS)} check(s) failed")
    sys.exit(1)
print("\nall sweep-run venv re-exec checks passed")
