"""Regression tests: `maintenance-window retry` and a STALE `running` row.

On 2026-12-09, 12-10 and 12-11 the nightly `claude -p` run was killed ~10 min
after its last turn (the -p background-task ceiling, fixed in 240aa681b).
Each left its Step 0 window_runs row at outcome=running, never finalized, and
the 05:45 retry treated ANY row as "picked up" and no-op'd three mornings in
a row -- the lost nightlies were never re-run and nothing paged.

The fix (maintenance-window.py, SOPS-encrypted in
kubernetes/apps/ai/openclaw/app/skills-configmap.sops.yaml) re-fires such an
occurrence ONLY on positive proof the run is dead. Pinned here:

  * classify_today: no row -> lost; a terminal row, or an open row younger
    than RETRY_STALE_MIN -> picked-up; only all-open-and-old -> stale.
  * window_run_liveness: only the newest mw-<slot> run of TODAY counts, and
    only its HEADLESS_EXITED marker is proof of death.
  * main(retry): a stale row whose run EXITED is finalized aborted (WRITER
    DSN, by id) BEFORE the headless re-fire, with the stale banner; a stale
    row whose run is still RUNNING is a no-op exit 0 with nothing finalized
    or sent; an UNPROVABLE one (no dispatcher / run not on screen) fails LOUD
    (exit 15) with nothing finalized or sent; a fresh running row and a
    finished row stay the plain no-op; a missing row keeps the old lost path.

No sops or no age key: prints a loud SKIP line and returns 0 (same contract as
test-openclaw-run-now-skill.py). OPENCLAW_SKILLS_DIR=<dir> imports a plaintext
maintenance-window.py from <dir> instead.

Run:  python3 runbooks/tests/test-mw-retry-stale-row.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
CONFIGMAP = REPO / "kubernetes/apps/ai/openclaw/app/skills-configmap.sops.yaml"
KEY = "maintenance-window.py"
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {detail}"))
    if not ok:
        FAILURES.append(name)


def decrypt_into(dest: Path) -> str | None:
    if not shutil.which("sops"):
        return "sops binary not found"
    r = subprocess.run(["sops", "-d", "--extract", f'["data"]["{KEY}"]', str(CONFIGMAP)],
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        return f"sops could not decrypt {KEY} (age key unavailable?): {r.stderr.strip()[:160]}"
    (dest / KEY).write_text(r.stdout)
    (dest / KEY).chmod(0o600)
    return None


def load(path: Path):
    spec = importlib.util.spec_from_file_location("mw_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_main(mw, argv):
    buf = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        try:
            code = mw.main(argv) or 0
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
    return code, buf.getvalue()


MMDD = datetime.now(timezone.utc).strftime("%m%d")
DEAD = f"mw-nightly-{MMDD}023000-abc123"


def screen(*runs):
    """Dispatcher pane text. runs: (run_id, exited_rc or None)."""
    out = ["headless-dispatcher: repo=/x", "HEADLESS_DISPATCHER_READY pid=1 running=-"]
    for run, rc in runs:
        out.append(f"HEADLESS_STARTED run={run} pid=4242")
        out.append("HEADLESS_DISPATCHER_READY pid=1 running=mw-nightly")
        if rc is not None:
            out += [f"HEADLESS_EXITED run={run} rc={rc} is_error=False",
                    f"HEADLESS_RESULT run={run}", "  done", f"HEADLESS_RESULT_END run={run}",
                    "HEADLESS_DISPATCHER_READY pid=1 running=-"]
    return "\n".join(out) + "\n"


def test_pure(mw) -> None:
    old = mw.RETRY_STALE_MIN + 60
    check("classify: no row -> lost", mw.classify_today([]) == ("lost", None))
    check("classify: finished row -> picked-up",
          mw.classify_today([(1, "green", False, old)]) == ("picked-up", None))
    check("classify: fresh open running row -> picked-up (may be live)",
          mw.classify_today([(1, "running", True, 10)]) == ("picked-up", None))
    check("classify: old open running row -> stale candidate",
          mw.classify_today([(7, "running", True, old)]) == ("stale", 7))
    check("classify: terminal + old open row -> picked-up (the one retry already happened)",
          mw.classify_today([(1, "aborted", False, old + 5), (2, "running", True, old)])
          == ("picked-up", None))
    check("classify: running row with finished_at set is NOT open -> picked-up",
          mw.classify_today([(1, "running", False, old)]) == ("picked-up", None))
    check("classify: stale target is the NEWEST open row",
          mw.classify_today([(1, "running", True, old + 9), (2, "running", True, old)]) == ("stale", 2))

    check("liveness: EXITED run of today -> exited",
          mw.window_run_liveness(screen((DEAD, 0)), "nightly", MMDD) == ("exited", DEAD, 0))
    check("liveness: STARTED without EXITED -> running",
          mw.window_run_liveness(screen((DEAD, None)), "nightly", MMDD) == ("running", DEAD, None))
    check("liveness: no run for today on screen -> unseen",
          mw.window_run_liveness(screen(("mw-nightly-0101023000-zzz999", 0)), "nightly", MMDD)
          == ("unseen", None, None))
    newer = f"mw-nightly-{MMDD}040000-def456"
    check("liveness: the NEWEST run of today decides (old exited, newer live -> running)",
          mw.window_run_liveness(screen((DEAD, 0), (newer, None)), "nightly", MMDD)
          == ("running", newer, None))
    check("liveness: another window's run does not count",
          mw.window_run_liveness(screen((f"mw-sat-attended-{MMDD}080000-aaa111", 0)),
                                 "nightly", MMDD)[0] == "unseen")


class Harness:
    """Stubs every side effect main(retry) can reach; records what happened."""

    def __init__(self, mw, rows, scr, dispatcher=True):
        self.mw, self.finalized, self.sent = mw, [], []
        mw.window_runs_rows_today = lambda w, d: rows
        mw.window_runs_today = lambda w, d: len(rows) + len(self.sent)
        mw.headless_session = lambda oc_fn=None: (
            (("SID", "ai-server-cron"), "ok") if dispatcher else (None, "no dispatcher pane"))
        mw.oc = lambda *a: SimpleNamespace(returncode=0, stdout=scr, stderr="")
        mw.finalize_stale_row = lambda rid, w, d, note: self.finalized.append((rid, note)) or True

        def _send(kind, prompt, before_send=None, **_kw):
            if before_send:
                before_send()
            self.sent.append((kind, prompt))
            return "SID", "ai-server-cron", f"{kind}-x"
        mw.headless_or_fail = _send
        mw._headless_complete = lambda *a, **k: None
        mw.resolve_session = lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("console path must not be reached"))


def test_main(mw) -> None:
    old = mw.RETRY_STALE_MIN + 60
    argv = ["retry", "--window", "nightly", "--trigger", "cron"]

    h = Harness(mw, [(219, "running", True, old)], screen((DEAD, 0)))
    code, out = run_main(mw, argv)
    check("main: stale row + DEAD run -> exit 0", code == 0, out[-300:])
    check("main: stale row + DEAD run -> row finalized (by id) before the re-fire",
          [r for r, _ in h.finalized] == [219], str(h.finalized))
    check("main: finalize note names the retry and the dead run",
          h.finalized and "retry" in h.finalized[0][1] and DEAD in h.finalized[0][1],
          str(h.finalized))
    check("main: stale row + DEAD run -> re-fired once, headless, kind mw-nightly",
          len(h.sent) == 1 and h.sent[0][0] == "mw-nightly", str(h.sent)[:200])
    check("main: re-fire prompt carries the stale-row banner (do NOT finalize again)",
          h.sent and "Do NOT finalize it again" in h.sent[0][1] and "id 219" in h.sent[0][1])

    h = Harness(mw, [(219, "running", True, old)], screen((DEAD, None)))
    code, out = run_main(mw, argv)
    check("main: stale row + LIVE run -> no-op exit 0", code == 0, out[-300:])
    check("main: stale row + LIVE run -> nothing finalized, nothing sent",
          not h.finalized and not h.sent, f"{h.finalized} {h.sent}")

    h = Harness(mw, [(219, "running", True, old)], screen())
    code, out = run_main(mw, argv)
    check("main: stale row + run NOT on screen -> LOUD exit 15", code == 15, f"{code} {out[-300:]}")
    check("main: unprovable -> nothing finalized, nothing sent", not h.finalized and not h.sent)

    h = Harness(mw, [(219, "running", True, old)], screen((DEAD, 0)), dispatcher=False)
    code, out = run_main(mw, argv)
    check("main: stale row + NO dispatcher -> LOUD exit 15", code == 15, f"{code} {out[-300:]}")
    check("main: no dispatcher -> nothing finalized, nothing sent", not h.finalized and not h.sent)

    h = Harness(mw, [(219, "running", True, 20)], screen((DEAD, 0)))
    code, out = run_main(mw, argv)
    check("main: FRESH running row -> plain no-op, nothing finalized/sent",
          code == 0 and not h.finalized and not h.sent, f"{code} {out[-200:]}")

    h = Harness(mw, [(219, "partial", False, old)], screen((DEAD, 0)))
    code, out = run_main(mw, argv)
    check("main: FINISHED row -> plain no-op, nothing finalized/sent",
          code == 0 and not h.finalized and not h.sent, f"{code} {out[-200:]}")

    h = Harness(mw, [(219, "running", True, old)], screen((DEAD, 0)))
    code, out = run_main(mw, argv + ["--dry-run"])
    check("main: --dry-run on a stale+dead row finalizes and sends NOTHING",
          code == 0 and not h.finalized and not h.sent and "would finalize" in out,
          f"{code} {h.finalized} {h.sent} {out[-200:]}")


def main() -> int:
    print("test-mw-retry-stale-row")
    src = os.environ.get("OPENCLAW_SKILLS_DIR")
    with tempfile.TemporaryDirectory() as td:
        if src:
            path = Path(src) / KEY
        else:
            why = decrypt_into(Path(td))
            if why:
                print(f"  SKIP  {why}")
                return 0
            path = Path(td) / KEY
        test_pure(load(path))
        test_main(load(path))
    print(f"{'FAIL' if FAILURES else 'ok'}: {len(FAILURES)} failure(s)")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
