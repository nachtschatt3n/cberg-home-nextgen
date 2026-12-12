#!/usr/bin/env python3
"""ha-voice-link-gate — after a Home Assistant start, does every voice satellite still listen?

A known ESPHome startup race (home-assistant/core issue #192815, fix PR #192812
unmerged) can leave a satellite looking `idle` while the device refuses every
wake. Entity state is NOT proof. This gate is the mandatory voice-link step of
every Home Assistant update plan and of every planned action that restarts
Home Assistant core or its pod (owner decision 2026-12-12). Config:
runbooks/ha-voice-link.yaml.

  ha-voice-link-gate.py run [--apply] [--after-rollback] [--not-before ISO]
                            [--started ISO] [--notify] [--record FILE] [--json]

STEPS
  1. WAIT until `min_after_start_s` (6.5 min) after the last Home Assistant
     start. The start is read from the Home Assistant log (the last bootstrap);
     `--started` overrides it; if neither is known the gate counts from its own
     start (it is called right after the rollout, so that only waits longer).
  2. CHECK each listed satellite, strongest proof first:
       a. the Mac-side voice-link check (`<key>=ok(yes)` / `no-link(...)`): its
          script is run for a fresh reading, else its launchd log is read for a
          line stamped late enough; absent => (b) only;
       b. the Home Assistant log since that start, ANSI stripped: a line with
          `has already been setup` for esphome.assist_satellite or `without
          awaiting async_forward_entry_setups` for an esphome entry names the
          affected config entry => that device has NO link, whatever (a) says.
     A device is `ok` on (a) ok without a (b) hit, or on a readable (b) without
     a hit when (a) is unavailable (weaker; reported as `log`).
  3. REPAIR each `no-link` device, and only those: press its
     `button.<prefix>_restart` (the ONLY actuation this gate has; the entity
     must be listed in the config). Wait `repair.settle_s`, re-check with
     POSITIVE proof (a) only: the old (b) lines stay in the log, so the log can
     never prove a repair. At most `repair.max_attempts` presses per device.
     Never a core restart. Without `--apply` nothing is pressed (dry run).

OUTCOME (exit code)
  0 PASS      every satellite has a link, nothing pressed
  0 REPAIRED  every satellite has a link after pressing its restart button
  1 FAIL      a satellite still has NO link after the attempts => the caller
              rolls the Home Assistant change back, then runs this gate again
              with --after-rollback (the rollback is itself a restart and can
              hit the same race); never rolls back twice
  2 UNKNOWN   the check could not run (Mac check absent/unreadable AND the log
              unreadable, or a repair could not be proven) => notify, do NOT
              roll back blindly

`--notify` sends REPAIRED / FAIL / UNKNOWN (and every --after-rollback result)
through the alert channel the plans use (OpenClaw home-operation issue, Telegram
fallback). `--record FILE` writes the JSON result for the execution record; the
last stdout line `HA-VOICE-LINK: <OUTCOME> ...` is the one-line note.

Credentials: as ha-integration-gate.py (HASS_URL/HASS_TOKEN, else hactl .env).
The token is never printed.
"""
from __future__ import annotations

import argparse
import datetime as dt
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

LIB = Path(__file__).resolve().parent
REPO_ROOT = LIB.parents[1]
CONFIG = REPO_ROOT / "runbooks" / "ha-voice-link.yaml"
BUTTON_RE = re.compile(r"^button\.[a-z0-9_]+_restart$")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
ENTRY_RE = re.compile(r"entry_id:\s*([0-9A-Za-z]+)|\(([0-9A-Z]{20,32})\)")
TS_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d(?:\.\d+)?(?:[+-]\d\d:\d\d)?)")
MAC_LINE_RE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) core=\S+ (.*)$")
MAC_DEV_RE = re.compile(r"(\w+)=(ok|no-link|unreadable)\((.*?)\)(?=\s|$)")
BOOT_MARK = "[homeassistant.bootstrap] Setting up stage"
BOOT_DONE = "[homeassistant.bootstrap] Home Assistant initialized"


class GateError(Exception):
    """A precondition the gate cannot satisfy. Never carries the token."""


# ── config ───────────────────────────────────────────────────────────────────
def load_config(path: Path = CONFIG) -> dict:
    cfg = yaml.safe_load(Path(path).read_text()) or {}
    sats = cfg.get("satellites") or []
    if not sats:
        raise GateError("ha-voice-link.yaml lists no satellites")
    for s in sats:
        if not s.get("key") or not BUTTON_RE.match(str(s.get("restart_button") or "")):
            raise GateError(f"satellite entry {s!r} needs a key and a button.<prefix>_restart entity")
    return cfg


def allowed_buttons(cfg: dict) -> set[str]:
    return {s["restart_button"] for s in cfg["satellites"]}


def restart_triggers(cfg: dict | None = None) -> dict:
    cfg = cfg if cfg is not None else load_config()
    return cfg.get("restart_triggers") or {}


def image_restarts_ha(dep: str, cfg: dict | None = None) -> bool:
    """True when an image/dependency name is one whose bump restarts HA."""
    pats = restart_triggers(cfg).get("images") or []
    return any(fnmatch.fnmatch(str(dep), p) for p in pats)


# ── HA log (proof b) ─────────────────────────────────────────────────────────
def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def _ts(line: str):
    m = TS_RE.match(line)
    if not m:
        return None
    try:
        t = dt.datetime.fromisoformat(m.group(1))
    except ValueError:
        return None
    return t if t.tzinfo else t.astimezone()


def last_start(log_text: str):
    """(start_time | None, lines since that start | None). A start is the first
    bootstrap stage line after the log begins or after a completed bootstrap;
    a core restart inside the same container starts a new segment."""
    lines = strip_ansi(log_text).splitlines()
    start_idx, in_boot = None, False
    for i, line in enumerate(lines):
        if BOOT_MARK in line and not in_boot:
            start_idx, in_boot = i, True
        elif BOOT_DONE in line:
            in_boot = False
    if start_idx is None:
        return None, None
    return _ts(lines[start_idx]), lines[start_idx:]


def log_hits(lines, patterns) -> dict[str, list[str]]:
    """{config_entry_id: [matching line, ...]} for every race line since the start."""
    hits: dict[str, list[str]] = {}
    for line in lines:
        if not any(p in line for p in patterns):
            continue
        if "already been setup" in line and "esphome.assist_satellite" not in line:
            continue
        if "async_forward_entry_setups" in line and "esphome" not in line:
            continue
        m = ENTRY_RE.search(line)
        eid = (m.group(1) or m.group(2)) if m else "?"
        hits.setdefault(eid, []).append(line.strip()[:240])
    return hits


def read_ha_log(cfg: dict, runner=subprocess.run) -> str:
    h = cfg.get("ha_log") or {}
    import shutil
    # the repo-pinned kubectl + kubeconfig: bare when mise is active, else via mise
    kubectl = ["kubectl"] if shutil.which("kubectl") else ["mise", "exec", "-C", str(REPO_ROOT), "--", "kubectl"]
    cmd = kubectl + ["logs", "-n", h.get("namespace", "home-automation"),
           h.get("workload", "deploy/home-assistant"), "-c", h.get("container", "app"),
           f"--since={h.get('since', '72h')}"]
    try:
        r = runner(cmd, capture_output=True, text=True, timeout=120)
    except Exception as e:  # noqa: BLE001
        raise GateError(f"HA log unreadable ({type(e).__name__})") from None
    if r.returncode != 0 or not r.stdout.strip():
        raise GateError(f"HA log unreadable (kubectl exit {r.returncode})")
    return r.stdout


# ── Mac-side check (proof a) ─────────────────────────────────────────────────
def parse_mac_line(line: str):
    """(timestamp, {key: (status, detail)}) or None."""
    m = MAC_LINE_RE.match(line.strip())
    if not m:
        return None
    devs = {k: (s, d) for k, s, d in MAC_DEV_RE.findall(m.group(2))}
    if not devs:
        return None
    return dt.datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").astimezone(), devs


class MacCheck:
    """Proof (a). `read(not_before)` -> {key: (status, detail)} or None when absent."""

    def __init__(self, cfg: dict, runner=subprocess.run, sleep=time.sleep, now=None):
        m = cfg.get("mac_check") or {}
        self.script = Path(os.path.expanduser(m.get("script", ""))) if m.get("script") else None
        self.log = Path(os.path.expanduser(m.get("log", ""))) if m.get("log") else None
        self.python = m.get("python", "/usr/bin/python3")
        self.timeout = int(m.get("timeout_s", 600))
        self.log_wait = int(m.get("log_wait_s", 720))
        self.runner, self.sleep = runner, sleep
        self.now = now or (lambda: dt.datetime.now().astimezone())

    def available(self) -> str | None:
        if self.script and self.script.is_file():
            return "script"
        if self.log and self.log.is_file():
            return "log"
        return None

    def read(self, not_before: dt.datetime):
        mode = self.available()
        if mode == "script":
            try:
                r = self.runner([self.python, str(self.script)], capture_output=True, text=True,
                                timeout=self.timeout, cwd="/tmp")
                for line in reversed((r.stdout or "").splitlines()):
                    p = parse_mac_line(line)
                    if p:
                        return p[1]
            except Exception:  # noqa: BLE001 -- fall through to the log
                pass
            mode = "log" if (self.log and self.log.is_file()) else None
        if mode == "log":
            deadline = time.monotonic() + self.log_wait
            while True:
                for line in reversed(self.log.read_text(errors="ignore").splitlines()[-50:]):
                    p = parse_mac_line(line)
                    if p and p[0] >= not_before:
                        return p[1]
                    if p:
                        break           # newest line is too old: wait for the next run
                if time.monotonic() >= deadline:
                    return None
                self.sleep(30)
        return None


# ── Home Assistant API (only for the entry map and the press) ────────────────
def _hag():
    spec = importlib.util.spec_from_file_location("hag_voice", LIB / "ha-integration-gate.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def entry_map(ha, cfg: dict) -> dict[str, str]:
    """{config_entry_id: satellite key}, resolved live from the restart buttons."""
    keys = {s["restart_button"]: s["key"] for s in cfg["satellites"]}
    tpl = ("{% set ns = namespace(o={}) %}{% for b in " + json.dumps(sorted(keys)) + " %}"
           "{% set ns.o = dict(ns.o, **{b: config_entry_id(b)}) %}{% endfor %}{{ ns.o | tojson }}")
    raw = ha.template(tpl)
    try:
        got = json.loads(raw)
    except Exception:
        raise GateError("entry map template reply not JSON") from None
    return {eid: keys[b] for b, eid in got.items() if eid}


def press(ha, entity_id: str, cfg: dict, apply: bool) -> str:
    """Press ONE listed restart button. Refuses anything else, by construction."""
    if entity_id not in allowed_buttons(cfg) or not BUTTON_RE.match(entity_id):
        raise GateError(f"refusing to press {entity_id}: not a listed satellite restart button")
    if not apply:
        return "dry-run (not pressed)"
    ha.post("/api/services/button/press", {"entity_id": entity_id})
    return "pressed"


# ── the step ─────────────────────────────────────────────────────────────────
def run(cfg: dict, *, ha=None, mac: MacCheck | None = None, log_reader=None,
        apply=False, started: dt.datetime | None = None, not_before: dt.datetime | None = None,
        sleep=time.sleep, now=None):
    """Returns (outcome, report). Pure apart from the injected readers/press."""
    now = now or (lambda: dt.datetime.now().astimezone())
    mac = mac or MacCheck(cfg)
    sats = [s["key"] for s in cfg["satellites"]]
    btn = {s["key"]: s["restart_button"] for s in cfg["satellites"]}
    patterns = (cfg.get("ha_log") or {}).get("patterns") or []
    rep = {"dry_run": not apply, "devices": {}, "presses": [], "unlisted_hits": {},
           "proof_a": mac.available() or "absent", "proof_b": "unread", "notes": []}

    # 1. when did HA start? (the log is read once more after the wait). With
    # `not_before` (the caller's merge/revert time) only a start at or after it
    # counts: the rollout may not have restarted HA yet when the gate is called.
    log_text, log_err, st = None, None, None
    start_wait = int(cfg.get("start_wait_s", 900))
    waited = 0
    while True:
        if log_reader:
            try:
                log_text = log_reader()
                log_err = None
            except GateError as e:
                log_err = str(e)
        st, _ = last_start(log_text) if log_text else (None, None)
        if not_before is None or (st is not None and st >= not_before) or waited >= start_wait \
                or not log_reader:
            break
        sleep(30)
        waited += 30
    if not_before is not None and (st is None or st < not_before):
        rep["notes"].append(f"no HA start at/after {not_before.isoformat(timespec='seconds')} "
                            f"seen in the log after {waited}s")
        st = None
    if started is None:
        started = st or now()
        rep["notes"].append("start from HA log" if st else
                            "start unknown: counted from the gate's own start")
    rep["started"] = started.isoformat(timespec="seconds")
    ready_at = started + dt.timedelta(seconds=int(cfg.get("min_after_start_s", 390)))
    wait = (ready_at - now()).total_seconds()
    if wait > 0:
        sleep(wait)
    rep["checked_from"] = ready_at.isoformat(timespec="seconds")

    # 2. check
    hits, emap = None, None
    if log_reader:
        try:
            log_text = log_reader()
            st2, seg = last_start(log_text)
            if seg is None:
                raise GateError("no Home Assistant start in the log window")
            if not_before is not None and (st2 is None or st2 < not_before):
                raise GateError("the log's last start predates this change")
            hits = log_hits(seg, patterns)
            rep["proof_b"] = f"read ({len(hits)} affected entr{'y' if len(hits) == 1 else 'ies'})"
        except GateError as e:
            rep["proof_b"] = f"unreadable: {e}"
    elif log_err:
        rep["proof_b"] = f"unreadable: {log_err}"
    if hits:
        try:
            emap = entry_map(ha, cfg) if ha is not None else None
        except Exception as e:  # noqa: BLE001
            rep["notes"].append(f"entry map unreadable ({type(e).__name__})")
        if emap is None:
            rep["notes"].append("log names affected entries but they cannot be mapped to devices")
    hit_keys = set()
    if hits and emap is not None:
        for eid, lines in hits.items():
            if eid in emap:
                hit_keys.add(emap[eid])
            else:
                rep["unlisted_hits"][eid] = lines[:1]
    a = mac.read(ready_at)
    if a is None and rep["proof_a"] != "absent":
        rep["proof_a"] += " (no reading)"

    state = {}
    for k in sats:
        a_st = (a or {}).get(k)
        if k in hit_keys:
            state[k] = ("no-link", "HA log: race line for its entry")
        elif a_st and a_st[0] == "no-link":
            state[k] = ("no-link", f"mac: {a_st[1]}")
        elif hits and emap is None:
            state[k] = ("unknown", "HA log has race lines that cannot be mapped")
        elif a_st and a_st[0] == "ok":
            state[k] = ("ok", f"mac: {a_st[1]}")
        elif hits is not None:
            state[k] = ("ok", "log: no race line (weaker proof: Mac check unavailable)")
        else:
            state[k] = ("unknown", "no proof: Mac check and HA log both unavailable")

    # 3. repair, only the no-link ones, only their own button
    attempts = {k: 0 for k in sats}
    max_att = int((cfg.get("repair") or {}).get("max_attempts", 2))
    settle = int((cfg.get("repair") or {}).get("settle_s", 90))
    while True:
        todo = [k for k in sats if state[k][0] == "no-link" and attempts[k] < max_att]
        if not todo:
            break
        if not apply:
            for k in todo:
                rep["presses"].append({"device": k, "button": btn[k],
                                       "result": press(ha, btn[k], cfg, apply=False)})
                state[k] = ("no-link", state[k][1] + "; dry run: would press " + btn[k])
            break                   # attempts stay 0: nothing was pressed
        pressed_at = now()
        for k in todo:
            attempts[k] += 1
            try:
                res = press(ha, btn[k], cfg, apply=True)
            except Exception as e:  # noqa: BLE001
                res = f"press failed ({type(e).__name__})"
            rep["presses"].append({"device": k, "button": btn[k], "attempt": attempts[k], "result": res})
        sleep(settle)
        a2 = mac.read(pressed_at + dt.timedelta(seconds=settle))
        for k in todo:
            r2 = (a2 or {}).get(k)
            if r2 and r2[0] == "ok":
                state[k] = ("repaired", f"mac after press {attempts[k]}: {r2[1]}")
            elif r2 and r2[0] == "no-link":
                state[k] = ("no-link", f"mac after press {attempts[k]}: {r2[1]}")
            else:
                # the log cannot prove a repair (its race lines predate the press)
                state[k] = ("unknown", f"pressed {attempts[k]}x; no positive proof available")

    rep["devices"] = {k: {"state": s, "detail": d, "presses": attempts[k]} for k, (s, d) in state.items()}
    vals = [s for s, _ in state.values()]
    if "no-link" in vals:
        outcome = "FAIL"
    elif "unknown" in vals:
        outcome = "UNKNOWN"
    elif "repaired" in vals:
        outcome = "REPAIRED"
    else:
        outcome = "PASS"
    return outcome, rep


EXIT = {"PASS": 0, "REPAIRED": 0, "FAIL": 1, "UNKNOWN": 2}


def summary_line(outcome: str, rep: dict, after_rollback=False) -> str:
    devs = " ".join(f"{k}={v['state']}" + (f"/{v['presses']}x" if v["presses"] else "")
                    for k, v in rep["devices"].items())
    return (f"HA-VOICE-LINK: {outcome}{' (after rollback)' if after_rollback else ''}"
            f"{' DRY-RUN' if rep.get('dry_run') else ''} {devs} proof_a={rep['proof_a']}"
            f" proof_b={rep['proof_b'].split(':')[0]}")


def notify_owner(outcome: str, rep: dict, after_rollback: bool, sender=None) -> str:
    """Alert channel the plans use: OpenClaw home-operation issue, Telegram fallback."""
    line = summary_line(outcome, rep, after_rollback)
    if after_rollback:
        what = ("rolled back Home Assistant; the rollback restart's voice check: " + outcome)
    elif outcome == "FAIL":
        what = "a voice satellite has no voice link after 2 restart presses: ROLL BACK the Home Assistant change"
    elif outcome == "UNKNOWN":
        what = "voice link could not be verified after the Home Assistant start (no rollback; check by hand)"
    else:
        what = "voice link restored by pressing a satellite restart button"
    sev = "info" if outcome in ("PASS", "REPAIRED") and not after_rollback else (
        "warning" if outcome in ("PASS", "REPAIRED") else "critical")
    payload = {"key": f"ha-voice-link-{rep.get('started', 'unknown')[:16]}",
               "kind": "window_warning", "source": "ha-voice-link", "severity": sev,
               "action": "ack", "title": f"HA voice link: {what}", "detail": line,
               "component": "home-assistant"}
    if sender is None:
        sys.path.insert(0, str(LIB))
        from notify import ingest_or_notify  # type: ignore
        sender = ingest_or_notify
    return sender(payload, fallback_text=f"HA voice link: {what}\n{line}", urgent=sev == "critical")


def main(argv=None, *, ha=None, mac=None, log_reader=None, sleep=time.sleep, sender=None,
         cfg_path: Path = CONFIG):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--apply", action="store_true",
                   help="really press a listed restart button (default: dry run)")
    r.add_argument("--after-rollback", action="store_true",
                   help="this start is the rollback's restart: check + repair, always notify")
    r.add_argument("--started", help="HA start time, ISO-8601 (default: from the HA log)")
    r.add_argument("--not-before", help="ISO-8601: only a HA start at/after this counts "
                   "(pass the merge/revert time; the gate waits for the rollout's start)")
    r.add_argument("--notify", action="store_true")
    r.add_argument("--record", help="write the JSON result here (execution record)")
    r.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    try:
        cfg = load_config(cfg_path)
        if ha is None:
            hag = _hag()
            try:
                url, tok = hag.load_credentials()
                ha = hag.HA(url, tok)
            except hag.GateError as e:
                print(f"HA-VOICE-LINK: HA API unavailable ({e}); repairs impossible", file=sys.stderr)
                ha = None
        if log_reader is None:
            log_reader = lambda: read_ha_log(cfg)  # noqa: E731
        started = dt.datetime.fromisoformat(args.started).astimezone() if args.started else None
        nb = dt.datetime.fromisoformat(args.not_before).astimezone() if args.not_before else None
        outcome, rep = run(cfg, ha=ha, mac=mac or MacCheck(cfg, sleep=sleep), log_reader=log_reader,
                           apply=args.apply and ha is not None, started=started, not_before=nb,
                           sleep=sleep)
        if args.apply and ha is None:
            rep["notes"].append("--apply given but HA API unavailable: nothing could be pressed")
    except (GateError, OSError, ValueError) as e:
        outcome, rep = "UNKNOWN", {"devices": {}, "dry_run": not args.apply, "proof_a": "?",
                                   "proof_b": f"error: {type(e).__name__}", "notes": [str(e)[:200]],
                                   "presses": []}
    rep["outcome"], rep["after_rollback"] = outcome, args.after_rollback
    if args.notify and (outcome != "PASS" or args.after_rollback):
        try:
            rep["notified_via"] = notify_owner(outcome, rep, args.after_rollback, sender)
        except Exception as e:  # noqa: BLE001 -- a notify failure never changes the verdict
            rep["notified_via"] = f"notify failed ({type(e).__name__})"
    if args.record:
        Path(args.record).write_text(json.dumps(rep, indent=2, default=str))
    if args.json:
        print(json.dumps(rep, default=str))
    for k, v in rep["devices"].items():
        print(f"  {k:<10} {v['state']:<9} presses={v['presses']}  {v['detail']}")
    for n in rep.get("notes", []):
        print(f"  note: {n}")
    if rep.get("unlisted_hits"):
        print(f"  note: race lines for {len(rep['unlisted_hits'])} unlisted esphome entr(y/ies): not repaired")
    print(summary_line(outcome, rep, args.after_rollback))
    return EXIT[outcome]


if __name__ == "__main__":
    sys.exit(main())
