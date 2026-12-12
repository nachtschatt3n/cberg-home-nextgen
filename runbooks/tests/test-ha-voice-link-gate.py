"""ha-voice-link-gate: the mandatory voice-link step after every Home Assistant
start (owner decision 2026-12-12). Hermetic: no cluster, no HA, no Mac check, no
button is ever pressed (the fake HA records what WOULD have been posted).

Proves, each on bad AND good input:
  * the HA log is cut at the LAST start (a core restart inside the same
    container starts a new segment); ANSI codes stripped; both race patterns
    hit and name the config entry; a non-esphome "already been setup" does not
  * clean Mac check + clean log => PASS, nothing pressed
  * a log hit for one satellite => only THAT satellite's listed restart button
    is pressed, positive re-check => REPAIRED
  * a satellite with no link after 2 presses => FAIL (exit 1, caller rolls back),
    never a third press
  * Mac check ABSENT: clean log => PASS on the weaker proof; a log hit is
    repaired but cannot be PROVEN by the log => UNKNOWN (never FAIL: no blind
    rollback); log unreadable as well => UNKNOWN, nothing pressed
  * dry run (the default) posts nothing at all
  * press() refuses any entity that is not a listed restart button; the source
    has exactly one service call and it is button/press
  * nothing is judged before 6.5 minutes after the start; --not-before waits
    for the rollout's start
  * main(): exit codes, --notify only on non-PASS (always after a rollback),
    --record writes the result
  * the live config lists four satellites with restart buttons only

Run: python3 runbooks/tests/test-ha-voice-link-gate.py
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("hvl", REPO / "runbooks/lib/ha-voice-link-gate.py")
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

FAILS = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {str(detail)[:400]}"))
    if not ok:
        FAILS.append(name)


TZ = dt.timezone(dt.timedelta(hours=1))
T0 = dt.datetime(2026, 12, 12, 3, 40, 0, tzinfo=TZ)        # the HA start in the fixtures
CFG = {
    "satellites": [
        {"key": "alpha", "restart_button": "button.sat_alpha_restart"},
        {"key": "beta", "restart_button": "button.sat_beta_restart"},
        {"key": "gamma", "restart_button": "button.sat_gamma_restart"},
        {"key": "delta", "restart_button": "button.sat_delta_restart"},
    ],
    "ha_log": {"patterns": ["esphome.assist_satellite has already been setup",
                            "without awaiting async_forward_entry_setups"]},
    "min_after_start_s": 390, "start_wait_s": 900,
    "repair": {"max_attempts": 2, "settle_s": 90},
    "mac_check": {"script": "/nonexistent/voice_link_check.py", "log": "/nonexistent/voice-link.log"},
}
ENTRY = {"button.sat_alpha_restart": "ENTRYALPHA0000000000000001",
         "button.sat_beta_restart": "ENTRYBETA00000000000000002",
         "button.sat_gamma_restart": "ENTRYGAMMA0000000000000003",
         "button.sat_delta_restart": "ENTRYDELTA0000000000000004"}


def boot(ts: str, version="2026.12.2"):
    return (f"\x1b[32m{ts}.100+01:00 INFO (MainThread) [homeassistant.bootstrap] Setting up stage "
            f"labs: {{'labs'}}; already set up: {{}}\x1b[0m\n"
            f"{ts}.900+01:00 INFO (MainThread) [homeassistant.bootstrap] Home Assistant initialized in 40.0s\n"
            f"{ts}.950+01:00 INFO (MainThread) [homeassistant.core] Starting Home Assistant {version}\n")


def race(entry, title="Sat"):
    return ("homeassistant.exceptions.HomeAssistantError: Detected code that calls "
            f"async_forward_entry_setups during setup for integration esphome with title: {title} and "
            f"entry_id: {entry}, without awaiting async_forward_entry_setups, which can cause the setup lock\n"
            f"ValueError: Config entry {title} ({entry}) for esphome.assist_satellite has already been setup!\n")


OLD_START = boot("2026-12-11 20:27:47")
NEW_START = boot("2026-12-12 03:40:00")
LOG_CLEAN = OLD_START + race(ENTRY["button.sat_alpha_restart"]) + NEW_START + "2026-12-12 03:41:00.000+01:00 INFO ok\n"
LOG_HIT_BETA = OLD_START + NEW_START + race(ENTRY["button.sat_beta_restart"])
LOG_HIT_UNLISTED = NEW_START + race("ENTRYVOICEPE00000000000099")


class FakeHA:
    def __init__(self):
        self.posts = []

    def template(self, tpl):
        names = re.findall(r'"(button\.[a-z0-9_]+)"', tpl)
        return json.dumps({n: ENTRY.get(n) for n in names})

    def post(self, path, body=None):
        self.posts.append((path, body))


class FakeMac:
    """readings: list of {key: (status, detail)} returned in order (last repeats)."""

    def __init__(self, readings, mode="script"):
        self.readings, self.mode, self.calls = list(readings), mode, []

    def available(self):
        return self.mode

    def read(self, not_before):
        self.calls.append(not_before)
        if not self.readings:
            return None
        return self.readings.pop(0) if len(self.readings) > 1 else self.readings[0]


ALL_OK = {k: ("ok", "yes") for k in ("alpha", "beta", "gamma", "delta")}


class Clock:
    def __init__(self, t):
        self.t, self.slept = t, []

    def now(self):
        return self.t

    def sleep(self, s):
        self.slept.append(s)
        self.t += dt.timedelta(seconds=s)


def go(log, mac, apply=True, ha=None, start_offset_s=30, **kw):
    ha = ha if ha is not None else FakeHA()
    clk = Clock(T0 + dt.timedelta(seconds=start_offset_s))
    reader = (lambda: log) if not callable(log) else log
    out, rep = g.run(CFG, ha=ha, mac=mac, log_reader=reader, apply=apply,
                     sleep=clk.sleep, now=clk.now, **kw)
    return out, rep, ha, clk


# ── log parsing ───────────────────────────────────────────────────────────────
st, seg = g.last_start(LOG_CLEAN)
check("last start found and timestamped (ANSI stripped)", st == T0.replace(microsecond=100000), st)
check("race lines of the PREVIOUS start are not counted", g.log_hits(seg, CFG["ha_log"]["patterns"]) == {})
st, seg = g.last_start(LOG_HIT_BETA)
h = g.log_hits(seg, CFG["ha_log"]["patterns"])
check("both race patterns hit and name the entry", list(h) == [ENTRY["button.sat_beta_restart"]]
      and len(h[ENTRY["button.sat_beta_restart"]]) == 2, h)
noise = NEW_START + "ValueError: Config entry X (ENTRYOTHER000000000000000X) for sensor.foo has already been setup!\n"
check("'already been setup' outside esphome.assist_satellite is not a hit",
      g.log_hits(g.last_start(noise)[1], CFG["ha_log"]["patterns"]) == {})
check("no start in the log => (None, None)", g.last_start("random line\n") == (None, None))
check("Mac line parsed, detail with comma kept",
      g.parse_mac_line("2026-12-12 03:50:01 core=RUNNING alpha=ok(yes) beta=no-link(no, it stopped)")[1]
      == {"alpha": ("ok", "yes"), "beta": ("no-link", "no, it stopped")})

# ── outcomes ──────────────────────────────────────────────────────────────────
out, rep, ha, clk = go(LOG_CLEAN, FakeMac([ALL_OK]))
check("clean Mac check + clean log => PASS, nothing pressed", out == "PASS" and ha.posts == [], (out, ha.posts))
check("nothing judged before 6.5 min after the start", clk.slept and abs(clk.slept[0] - 360) < 1, clk.slept)

out, rep, ha, clk = go(LOG_HIT_BETA, FakeMac([ALL_OK, ALL_OK]))
check("log hit wins over a Mac 'ok' and is repaired => REPAIRED", out == "REPAIRED", (out, rep["devices"]))
check("...ONLY the affected satellite's listed button pressed, once",
      ha.posts == [("/api/services/button/press", {"entity_id": "button.sat_beta_restart"})], ha.posts)
check("...re-check waited the settle time after the press", 90 in clk.slept, clk.slept)

bad_beta = {**ALL_OK, "beta": ("no-link", "no, it stopped")}
out, rep, ha, _ = go(LOG_CLEAN, FakeMac([bad_beta, bad_beta, bad_beta]))
check("no link after 2 presses => FAIL", out == "FAIL" and g.EXIT[out] == 1, out)
check("...exactly 2 presses, never a third", len(ha.posts) == 2 and rep["devices"]["beta"]["presses"] == 2, ha.posts)
check("...other satellites untouched", all(b["entity_id"] == "button.sat_beta_restart" for _, b in ha.posts))

out, rep, ha, _ = go(LOG_CLEAN, FakeMac([bad_beta, ALL_OK]))
check("second reading positive => REPAIRED after one press", out == "REPAIRED" and len(ha.posts) == 1, (out, ha.posts))

# Mac check absent
absent = g.MacCheck(CFG)
check("absent Mac check reports itself absent", absent.available() is None and absent.read(T0) is None)
out, rep, ha, _ = go(LOG_CLEAN, absent)
check("Mac ABSENT + clean log => PASS on the weaker log proof", out == "PASS"
      and rep["proof_a"] == "absent" and all("log:" in d["detail"] for d in rep["devices"].values()), rep)
out, rep, ha, _ = go(LOG_HIT_BETA, absent)
check("Mac ABSENT + log hit => pressed, but unprovable => UNKNOWN (no blind rollback)",
      out == "UNKNOWN" and g.EXIT[out] == 2 and len(ha.posts) == 1, (out, rep["devices"]["beta"]))


def unreadable():
    raise g.GateError("HA log unreadable (kubectl exit 1)")


out, rep, ha, _ = go(unreadable, absent)
check("Mac ABSENT + log unreadable => UNKNOWN, nothing pressed", out == "UNKNOWN" and ha.posts == [], (out, rep))
out, rep, ha, _ = go(unreadable, FakeMac([ALL_OK]))
check("Mac ok + log unreadable => PASS on proof (a)", out == "PASS", rep)

class NoTemplateHA(FakeHA):
    def template(self, tpl):
        raise g.GateError("HA unreachable")


out, rep, ha, _ = go(LOG_HIT_BETA, FakeMac([{**ALL_OK, "gamma": ("no-link", "no, it stopped")}, ALL_OK]),
                     ha=NoTemplateHA())
check("log hits that cannot be mapped to devices => UNKNOWN for the 'ok' ones, a Mac no-link still repaired",
      rep["devices"]["alpha"]["state"] == "unknown" and rep["devices"]["gamma"]["state"] == "repaired"
      and ha.posts == [("/api/services/button/press", {"entity_id": "button.sat_gamma_restart"})]
      and out == "UNKNOWN", (out, rep["devices"], ha.posts))

out, rep, ha, _ = go(LOG_HIT_UNLISTED, FakeMac([ALL_OK]))
check("race line for an UNLISTED esphome entry: reported, never pressed",
      out == "PASS" and ha.posts == [] and "ENTRYVOICEPE00000000000099" in rep["unlisted_hits"], rep)

out, rep, ha, _ = go(LOG_HIT_BETA, FakeMac([ALL_OK]), apply=False)
check("DRY RUN (default) posts nothing", ha.posts == [] and rep["dry_run"] is True
      and rep["devices"]["beta"]["presses"] == 0, (ha.posts, rep["devices"]["beta"]))
check("...and says what it would press", rep["presses"] and rep["presses"][0]["result"].startswith("dry-run")
      and rep["presses"][0]["button"] == "button.sat_beta_restart", rep["presses"])
check("...the verdict stays FAIL (nothing was repaired)", out == "FAIL", out)

# --not-before: the rollout's start appears on the third log read
reads = iter([LOG_CLEAN.replace("2026-12-12 03:40:00", "2026-12-12 02:00:00")] * 2 + [LOG_CLEAN] * 10)
out, rep, ha, clk = go(lambda: next(reads), FakeMac([ALL_OK]), start_offset_s=-120,
                       not_before=T0 - dt.timedelta(seconds=60))
check("--not-before waits for the rollout's start, then the 6.5 min", out == "PASS"
      and clk.slept[:2] == [30, 30] and rep["started"].startswith("2026-12-12T03:40:00"), (clk.slept, rep))
out, rep, ha, clk = go(OLD_START, FakeMac([ALL_OK]), not_before=T0)
check("--not-before never satisfied => start counted from the gate, noted", out == "PASS"
      and any("no HA start at/after" in n for n in rep["notes"]), rep["notes"])

# ── the actuation boundary ────────────────────────────────────────────────────
for bad in ("button.sat_epsilon_restart", "button.sat_alpha_identify", "homeassistant.restart",
            "switch.sat_alpha_restart"):
    try:
        g.press(FakeHA(), bad, CFG, apply=True)
        check(f"press refuses {bad}", False, "pressed")
    except g.GateError:
        check(f"press refuses {bad}", True)
fh = FakeHA()
g.press(fh, "button.sat_gamma_restart", CFG, apply=False)
check("press(apply=False) posts nothing", fh.posts == [])
src = (REPO / "runbooks/lib/ha-voice-link-gate.py").read_text()
calls = re.findall(r'\.post\(\s*"([^"]+)"', src)
check("the gate has exactly ONE service call and it is button/press", calls == ["/api/services/button/press"], calls)
check("no core restart anywhere in the gate's code paths",
      "homeassistant/restart" not in src and "/api/services/homeassistant" not in src)

# ── main(): exit codes, notify, record ────────────────────────────────────────
sent = []
def sender(payload, fallback_text, urgent=False):
    sent.append((payload, urgent))
    return "test-sender"


def main(argv, log, mac):
    sent.clear()
    with tempfile.TemporaryDirectory() as d:
        cfgp = Path(d) / "cfg.yaml"
        cfgp.write_text(json.dumps(CFG))           # JSON is valid YAML
        rec = Path(d) / "rec.json"
        clk = Clock(T0 + dt.timedelta(seconds=400))
        rc = g.main(argv + ["--record", str(rec)], ha=FakeHA(), mac=mac, log_reader=lambda: log,
                    sleep=clk.sleep, sender=sender, cfg_path=cfgp)
        return rc, json.loads(rec.read_text())


rc, rec = main(["run", "--apply", "--notify"], LOG_CLEAN, FakeMac([ALL_OK]))
check("main PASS => exit 0, no notification, record written", rc == 0 and not sent and rec["outcome"] == "PASS",
      (rc, sent, rec.get("outcome")))
rc, rec = main(["run", "--apply", "--notify"], LOG_CLEAN, FakeMac([bad_beta]))
check("main FAIL => exit 1, critical notification", rc == 1 and sent and sent[0][1] is True
      and sent[0][0]["severity"] == "critical", (rc, sent))
rc, rec = main(["run", "--apply", "--notify", "--after-rollback"], LOG_CLEAN, FakeMac([ALL_OK]))
check("main after a rollback ALWAYS notifies, even on PASS", rc == 0 and len(sent) == 1
      and rec["after_rollback"] is True and "rolled back" in sent[0][0]["title"], (rc, sent))
rc, rec = main(["run", "--notify"], LOG_HIT_BETA, FakeMac([ALL_OK]))
check("main without --apply is a dry run (nothing posted, record says so)",
      rec["dry_run"] is True and rec["presses"][0]["result"].startswith("dry-run"), rec)

# ── the live config ───────────────────────────────────────────────────────────
live = g.load_config()
check("live config: four satellites, each with a listed button.<prefix>_restart",
      len(live["satellites"]) == 4 and all(g.BUTTON_RE.match(s["restart_button"]) for s in live["satellites"]))
check("live config carries no IP address", not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b",
                                                          (REPO / "runbooks/ha-voice-link.yaml").read_text()))
check("live config: judge no earlier than 6 minutes after the start", 360 <= live["min_after_start_s"] <= 420)
check("live config: at most 2 presses per device", live["repair"]["max_attempts"] == 2)
check("HA image triggers the step, others do not",
      g.image_restarts_ha("ghcr.io/home-assistant/home-assistant") and not g.image_restarts_ha("ghcr.io/acme/app"))

print("\nFAILED: %d" % len(FAILS) if FAILS else "\nALL PASS")
raise SystemExit(1 if FAILS else 0)
