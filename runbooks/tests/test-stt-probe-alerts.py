#!/usr/bin/env python3
"""promtool unit tests for the Whisper Arc fast observability rules (2026-12-06).

Covers stt-probe-alerts.yaml (SttProbeFailing, SttProbeSlow, SttProbeStale,
SttProbeAbsent) and the wyoming-stt.whisper-arc-fast group of
wyoming-stt-alerts.yaml (WhisperArcFastErrors, WhisperArcFastSlow,
WhisperArcFastMetricsDown, WhisperArcFastMetricsAbsent).

The probe runs every 30 min and pushes to the Pushgateway, so its series are
step functions that change at run times; the tests model that (runs at 0m, 30m,
60m, ...; Prometheus scrapes the held value every 30 s).

Both ways: the live rules must pass every case, AND each mutant below must FAIL
at least one case -- otherwise the suite could not see the bug it guards.
  - failing without the run-timestamp clause  -> a stale bad value counts twice
  - failing without the "< 2400" bound        -> bad, good, bad pairs the two bad runs
  - failing on one run (no offset clause)     -> a single bad run pages critical
  - slow threshold 1 s                        -> 1.5 s twice fires
  - stale threshold 3600                      -> fires 70 min after the last run
  - errors window 30m                         -> an error 20 min ago still fires
  - bridge slow without the 5-request minimum -> 3 slow requests in 30 min fire
  - bridge slow threshold 2 s                 -> a 1.5 s P95 stays silent
  - bridge slow for: 0m                       -> fires before the 15 min hold

Needs promtool (Prometheus 3.x): PATH, $PROMTOOL, or a mise install.
Fails (does not skip) when promtool is missing.
"""
import copy
import glob
import os
import shutil
import subprocess
import sys
import tempfile

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
APP = os.path.join(ROOT, "kubernetes/apps/monitoring/kube-prometheus-stack/app")
PROBE_RULES = os.path.join(APP, "stt-probe-alerts.yaml")
BRIDGE_RULES = os.path.join(APP, "wyoming-stt-alerts.yaml")
BRIDGE_GROUP = "wyoming-stt.whisper-arc-fast"
STEP = 0.5  # minutes per sample (30 s)
END = 130   # minutes of input
PG = 'job="stt-probe",engine="whisper_arc_fast",instance="",pod="prometheus-pushgateway-x"'
B = 'job="wyoming-ov-metrics",namespace="home-automation",pod="wyoming-ov-0"'


def find_promtool():
    cand = os.environ.get("PROMTOOL") or shutil.which("promtool")
    if cand:
        return cand
    hits = sorted(glob.glob(os.path.expanduser(
        "~/.local/share/mise/installs/*prometheus*/*/promtool")))
    return hits[-1] if hits else None


def load_groups():
    probe = yaml.safe_load(open(PROBE_RULES))["spec"]["groups"]
    bridge = [g for g in yaml.safe_load(open(BRIDGE_RULES))["spec"]["groups"] if g["name"] == BRIDGE_GROUP]
    assert bridge, f"group {BRIDGE_GROUP} not found"
    return probe + bridge


def s(series, values):
    return {"series": series, "values": values}


def steps(runs, end=END):
    """runs: [(minute, value)] -> one sample per 30 s holding the latest run's value; '_' before the first run."""
    out = []
    for i in range(int(end / STEP) + 1):
        t = i * STEP
        cur = [v for m, v in runs if m <= t]
        out.append(str(cur[-1]) if cur else "_")
    return " ".join(out)


def probe_series(lang, runs, stop=None):
    """runs: [(minute, text_ok, latency)] -> the four pushed gauges (success = text_ok here)."""
    end = END
    ts = [(m, int(m * 60)) for m, _, _ in runs]
    return [
        s(f'stt_probe_text_ok{{{PG},lang="{lang}"}}', steps([(m, ok) for m, ok, _ in runs], end)),
        s(f'stt_probe_success{{{PG},lang="{lang}"}}', steps([(m, ok) for m, ok, _ in runs], end)),
        s(f'stt_probe_latency_seconds{{{PG},lang="{lang}"}}', steps([(m, lat) for m, _, lat in runs], end)),
        s(f'stt_probe_last_run_timestamp_seconds{{{PG},lang="{lang}"}}', steps(ts, end)),
    ]


def alert(name, lang, sev):
    return {"exp_labels": {"engine": "whisper_arc_fast", "lang": lang, "severity": sev,
                           "category": "voice", "component": "stt-probe"}}


def ev(t, name, exp=()):
    return {"eval_time": t, "alertname": name, "exp_alerts": list(exp)}


def every_30(values):
    """values for runs at 0, 30, 60, ... minutes."""
    return [(i * 30, *v) for i, v in enumerate(values)]


def hist(obs_per_step, value, minutes=60, start=0):
    """Cumulative histogram series: obs_per_step observations of `value` every 30 s after `start` minutes."""
    les = ("0.4", "1.0", "1.5", "2.0", "+Inf")
    out = []
    n = int(minutes / STEP) + 1
    for le in les:
        inside = le == "+Inf" or value <= float(le)
        vals = []
        for i in range(n):
            k = max(0, i - int(start / STEP)) * obs_per_step
            vals.append(str(k if inside else 0))
        out.append(s(f'ov_whisper_after_stop_seconds_bucket{{{B},le="{le}"}}', " ".join(vals)))
    out.append(s(f'ov_whisper_after_stop_seconds_count{{{B}}}',
                 " ".join(str(max(0, i - int(start / STEP)) * obs_per_step) for i in range(n))))
    return out


def tests():
    t = []
    ok, bad = (1, 0.35), (0, "NaN")
    # --- SttProbeFailing -----------------------------------------------------
    # 1. one bad run between good ones: never fires
    t.append({"interval": "30s", "input_series": probe_series("de", every_30([ok, bad, ok, ok])),
              "alert_rule_test": [ev(t_, "SttProbeFailing") for t_ in ("35m", "59m", "62m", "89m")]})
    # 2. two bad runs in a row (30m, 60m): fires once the 31m offset reaches the first, clears on recovery
    t.append({"interval": "30s", "input_series": probe_series("en", every_30([ok, bad, bad, ok])),
              "alert_rule_test": [ev("58m", "SttProbeFailing"),
                                  ev("62m", "SttProbeFailing", [alert("SttProbeFailing", "en", "critical")]),
                                  ev("85m", "SttProbeFailing", [alert("SttProbeFailing", "en", "critical")]),
                                  ev("92m", "SttProbeFailing")]})
    # 3. bad, good, bad: the two bad runs are not consecutive (the bound on the timestamp delta)
    t.append({"interval": "30s", "input_series": probe_series("de", every_30([bad, ok, bad, ok])),
              "alert_rule_test": [ev(t_, "SttProbeFailing") for t_ in ("60m", "60m30s", "61m", "75m")]})
    # 4. two bad runs, then the probe stops: fires for the real pair, then not on the stale value;
    #    SttProbeStale takes over after 75 min
    t.append({"interval": "30s", "input_series": probe_series("de", every_30([bad, bad])),
              "alert_rule_test": [ev("45m", "SttProbeFailing", [alert("SttProbeFailing", "de", "critical")]),
                                  ev("70m", "SttProbeFailing"),
                                  ev("100m", "SttProbeStale"),
                                  ev("107m", "SttProbeStale", [alert("SttProbeStale", "de", "warning")])]})
    # 5. healthy probe running all the time: nothing fires
    t.append({"interval": "30s", "input_series": probe_series("de", every_30([ok] * 5)),
              "alert_rule_test": [ev("125m", a) for a in ("SttProbeFailing", "SttProbeSlow", "SttProbeStale",
                                                           "SttProbeAbsent")]})
    # --- SttProbeSlow --------------------------------------------------------
    slow, slowish = (1, 2.6), (1, 1.5)
    t.append({"interval": "30s", "input_series": probe_series("en", every_30([ok, slow, slow, ok])),
              "alert_rule_test": [ev("45m", "SttProbeSlow"),
                                  ev("62m", "SttProbeSlow", [{"exp_labels": alert("", "en", "warning")["exp_labels"]}]),
                                  ev("92m", "SttProbeSlow")]})
    t.append({"interval": "30s", "input_series": probe_series("en", every_30([ok, slow, ok, slow, ok])),
              "alert_rule_test": [ev(t_, "SttProbeSlow") for t_ in ("62m", "92m", "122m")]})
    t.append({"interval": "30s", "input_series": probe_series("en", every_30([ok, slowish, slowish, slowish])),
              "alert_rule_test": [ev("95m", "SttProbeSlow")]})
    # failed runs carry NaN latency: never "slow"
    t.append({"interval": "30s", "input_series": probe_series("de", every_30([bad, bad, bad])),
              "alert_rule_test": [ev("65m", "SttProbeSlow")]})
    # --- SttProbeAbsent ------------------------------------------------------
    t.append({"interval": "30s", "input_series": [s('up{job="other"}', "1x200")],
              "alert_rule_test": [ev("70m", "SttProbeAbsent"),
                                  ev("80m", "SttProbeAbsent", [{"exp_labels": {
                                      "job": "stt-probe", "engine": "whisper_arc_fast", "severity": "warning",
                                      "category": "voice", "component": "stt-probe"}}])]})
    # --- WhisperArcFastErrors ------------------------------------------------
    err = lambda stage: {"exp_labels": {"stage": stage, "severity": "warning", "category": "voice",
                                        "component": "wyoming-stt"}}
    t.append({"interval": "30s", "input_series": [
        s(f'ov_whisper_errors_total{{{B},stage="inference"}}', "0x40 1x80"),
        s(f'ov_whisper_errors_total{{{B},stage="request"}}', "0x120")],
        "alert_rule_test": [ev("15m", "WhisperArcFastErrors"),
                            ev("25m", "WhisperArcFastErrors", [err("inference")]),
                            # 20 min after the only error: quiet again
                            ev("40m", "WhisperArcFastErrors")]})
    # counter reset by a pod restart is not an error
    t.append({"interval": "30s", "input_series": [
        s(f'ov_whisper_errors_total{{{B},stage="inference"}}', "3x40 0x80")],
        "alert_rule_test": [ev("25m", "WhisperArcFastErrors")]})
    # --- WhisperArcFastSlow --------------------------------------------------
    slow_alert = {"exp_labels": {"severity": "warning", "category": "voice", "component": "wyoming-stt"}}
    # 1 slow speech request per 30 s at 1.3 s (bucket 1.5): fires after the 15 min hold
    t.append({"interval": "30s", "input_series": hist(1, 1.3),
              "alert_rule_test": [ev("10m", "WhisperArcFastSlow"),
                                  ev("25m", "WhisperArcFastSlow", [slow_alert])]})
    # healthy: 0.3 s
    t.append({"interval": "30s", "input_series": hist(1, 0.3),
              "alert_rule_test": [ev("40m", "WhisperArcFastSlow")]})
    # only 3 slow requests in the window: below the 5-request minimum
    t.append({"interval": "30s", "input_series": [
        s(f'ov_whisper_after_stop_seconds_bucket{{{B},le="{le}"}}', v) for le, v in
        (("0.4", "0x120"), ("1.0", "0x120"), ("1.5", "0x10 1x10 2x10 3x90"), ("2.0", "0x10 1x10 2x10 3x90"),
         ("+Inf", "0x10 1x10 2x10 3x90"))] + [
        s(f'ov_whisper_after_stop_seconds_count{{{B}}}', "0x10 1x10 2x10 3x90")],
        "alert_rule_test": [ev("40m", "WhisperArcFastSlow")]})
    # --- WhisperArcFastMetricsDown / Absent ----------------------------------
    t.append({"interval": "30s", "input_series": [s(f'up{{{B}}}', "1x10 0x60")],
              "alert_rule_test": [ev("10m", "WhisperArcFastMetricsDown"),
                                  ev("20m", "WhisperArcFastMetricsDown", [{"exp_labels": {
                                      "job": "wyoming-ov-metrics", "namespace": "home-automation",
                                      "pod": "wyoming-ov-0", "severity": "warning", "category": "voice",
                                      "component": "wyoming-stt"}}])]})
    t.append({"interval": "30s", "input_series": [s('up{job="other"}', "1x60")],
              "alert_rule_test": [ev("10m", "WhisperArcFastMetricsAbsent"),
                                  ev("20m", "WhisperArcFastMetricsAbsent", [{"exp_labels": {
                                      "job": "wyoming-ov-metrics", "severity": "warning", "category": "voice",
                                      "component": "wyoming-stt"}}])]})
    return t


def find(groups, alert):
    for g in groups:
        for r in g["rules"]:
            if r.get("alert") == alert:
                return r
    raise SystemExit(f"FAIL: rule {alert} not found")


def mutants(groups):
    out = {}

    def mut(name, fn):
        g = copy.deepcopy(groups)
        before = yaml.safe_dump(g)
        fn(g)
        assert yaml.safe_dump(g) != before, f"mutant '{name}' did not apply"
        out[name] = g

    def edit(alert, old, new):
        def fn(g):
            r = find(g, alert)
            assert old in r["expr"], (alert, old)
            r["expr"] = r["expr"].replace(old, new)
        return fn

    def failing_expr(g, keep):
        r = find(g, "SttProbeFailing")
        parts = r["expr"].split("and on (engine, lang)")
        r["expr"] = " and on (engine, lang) ".join(parts[i] for i in keep)

    mut("failing without the run-timestamp clause", lambda g: failing_expr(g, (0, 1)))
    mut("failing without the < 2400 bound", edit("SttProbeFailing", "> 0 < 2400", "> 0"))
    mut("failing on one run", lambda g: failing_expr(g, (0,)))
    mut("slow threshold 1 s", edit("SttProbeSlow", ") > 2\n", ") > 1\n"))  # both lines
    mut("stale threshold 3600", edit("SttProbeStale", "> 4500", "> 3600"))
    mut("errors window 30m", edit("WhisperArcFastErrors", "[15m]", "[30m]"))
    mut("bridge slow without the 5-request minimum", lambda g: find(g, "WhisperArcFastSlow").update(
        expr=find(g, "WhisperArcFastSlow")["expr"].split("and on ()")[0]))
    mut("bridge slow threshold 2 s", edit("WhisperArcFastSlow", "[30m]))) > 1", "[30m]))) > 2"))
    mut("bridge slow for: 0m", lambda g: find(g, "WhisperArcFastSlow").update({"for": "0m"}))
    return out


def run(promtool, groups, tmp, tag):
    rf = os.path.join(tmp, f"{tag}-rules.yaml")
    tf = os.path.join(tmp, f"{tag}-test.yaml")
    # Annotations are prose; cases assert labels only (promtool compares both).
    groups = copy.deepcopy(groups)
    for g in groups:
        for r in g["rules"]:
            r.pop("annotations", None)
    yaml.safe_dump({"groups": groups}, open(rf, "w"), sort_keys=False)
    yaml.safe_dump({"rule_files": [os.path.basename(rf)], "evaluation_interval": "30s",
                    "tests": tests()}, open(tf, "w"), sort_keys=False)
    p = subprocess.run([promtool, "test", "rules", tf], cwd=tmp, capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


def main():
    promtool = find_promtool()
    if not promtool:
        print("FAIL: promtool not found (PATH, $PROMTOOL or mise install)")
        return 1
    groups = load_groups()
    fails = 0
    with tempfile.TemporaryDirectory() as tmp:
        rc, out = run(promtool, groups, tmp, "live")
        if rc != 0:
            print("FAIL: live rules fail the suite\n" + out)
            return 1
        print(f"PASS: live rules pass all {len(tests())} cases")
        for name, g in mutants(groups).items():
            safe = "".join(c if c.isalnum() else "-" for c in name)
            rc, _ = run(promtool, g, tmp, f"mut-{safe}")
            if rc == 0:
                print(f"FAIL: mutant '{name}' passed every case -- suite is blind to it")
                fails += 1
            else:
                print(f"PASS: mutant '{name}' is caught")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
