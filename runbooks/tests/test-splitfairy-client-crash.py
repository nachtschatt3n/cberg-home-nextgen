#!/usr/bin/env python3
"""Tests for the SplitfairyClientCrash notice (2026-12-26).

Three layers:
  1. probe.py from the splitfairy-backup-probe ConfigMap against a fake
     Elasticsearch and Pushgateway: no crash, one crash, a flood, a line without
     count, forged text, and Elasticsearch unavailable (nothing is pushed).
  2. promtool against the live rule: no crash and no source mean no alert, one
     crash and a flood mean exactly one alert whose text holds only the number.
     Each mutant must FAIL a case, or the suite is blind to that bug.
  3. The routes: both receivers repeat this alertname every 24h, and the route
     stands above the severity=warning one (first match wins).

Needs promtool (PATH, $PROMTOOL or a mise install); fails when it is missing.
Run: python3 runbooks/tests/test-splitfairy-client-crash.py
"""
import contextlib
import copy
import glob
import io
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "kubernetes/apps/monitoring"
PROBE = yaml.safe_load((MON / "elasticsearch/app/splitfairy-backup-probe-configmap.yaml").read_text())["data"]["probe.py"]
APP = MON / "kube-prometheus-stack/app"
ALERT = "SplitfairyClientCrash"
T0 = 1_800_000_000
FAILS = []


def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}: {name}" + ("" if ok else f"  {detail}"))
    if not ok:
        FAILS.append(name)


# --- 1. probe ---------------------------------------------------------------
def crash(t=T0, **over):
    line = {"level": 40, "time": t * 1000, "pid": 1, "hostname": "h", "event": "client_crash", "kind": "error",
            "class": "TypeError", "screen": "other", "build": "b", "count": 1, "msg": "crash reported"}
    line.update(over)
    return json.dumps({k: v for k, v in line.items() if v is not None}, separators=(",", ":"))


BACKUP = json.dumps({"level": 30, "time": (T0 - 60) * 1000, "event": "backup_succeeded"}, separators=(",", ":"))


def run_probe(crashes, broken=None):
    """Runs the probe; returns (pushed metrics or None, stdout, crash query)."""
    pushed, queries = [], {}

    def urlopen(req, context=None, timeout=None):
        if "/metrics/job/" in req.full_url:
            pushed.append(req.data.decode())
            return io.BytesIO(b"")
        query = json.loads(req.data)
        needle = query["query"]["bool"]["filter"][2]["wildcard"]["body.text"]["value"]
        queries[needle] = query
        if broken == "down":
            raise urllib.error.URLError("connection refused")
        texts = crashes if "client_crash" in needle else [BACKUP] if "backup_succeeded" in needle else []
        return io.BytesIO(json.dumps({
            "timed_out": broken == "timeout", "_shards": {"failed": int(broken == "shard")},
            "hits": {"hits": [{"_source": {"body": {"text": x}}} for x in texts[:query["size"]]]}}).encode())

    out = io.StringIO()
    with mock.patch.dict(os.environ, {"ES_USER": "u", "ES_PASSWORD": "p"}), \
            mock.patch.object(ssl, "create_default_context"), \
            mock.patch.object(urllib.request, "urlopen", urlopen), contextlib.redirect_stdout(out):
        os.environ.pop("DRY_RUN", None)
        try:
            exec(compile(PROBE, "probe.py", "exec"), {})  # noqa: S102
        except Exception:  # noqa: BLE001 -- the job would fail here
            pass
    metrics = None
    if pushed:
        metrics = dict(x.rsplit(" ", 1) for x in pushed[0].splitlines() if not x.startswith("#"))
    return metrics, out.getvalue(), queries.get('*"event":"client_crash"*')


def probe_case(name, crashes, ts, count):
    metrics, _, _ = run_probe(crashes)
    got = metrics and (float(metrics["splitfairy_client_crash_last_timestamp_seconds"]),
                       int(metrics["splitfairy_client_crashes_24h"]))
    check(f"probe: {name}", got == (ts, count), f"got {got}, want {(ts, count)}")
    check(f"probe: {name}: backup series unchanged", bool(metrics) and float(
        metrics['splitfairy_backup_last_event_timestamp_seconds{event="backup_succeeded"}']) == T0 - 60)


def probe_tests():
    # A line without a usable time is skipped; it must not stop the backup metrics.
    for label, bad in (("no time", None), ("time as text", "x"), ("time as bool", True)):
        probe_case(f"a crash line with {label} is skipped", [crash(time=bad), crash()], T0, 1)
    probe_case("no crash", [], 0, 0)
    probe_case("one crash", [crash()], T0, 1)
    probe_case("count is summed", [crash(count=7), crash(T0 - 300, count=2)], T0, 9)
    probe_case("line without count (app before v1.3.0) is one", [crash(count=None)], T0, 1)
    probe_case("flood of 5000 lines", [crash(T0 - i) for i in range(5000)], T0, 1000)
    probe_case("unusable count and foreign lines do not break the run",
               ['["event":"client_crash"', '["\\"event\\":\\"client_crash\\""]', crash(count="x"), crash(count=-5),
                crash(count=True), crash(event="other")], T0, 3)
    metrics, out, query = run_probe([crash(**{"class": "SECRETTEXT", "screen": "SECRETTEXT", "msg": "SECRETTEXT"})])
    check("probe: no log text leaves the probe", "SECRETTEXT" not in json.dumps(metrics) + out)
    check("probe: only the last 24 hours are counted",
          {"range": {"@timestamp": {"gte": "now-24h"}}} in query["query"]["bool"]["filter"])
    for broken in ("down", "timeout", "shard"):
        check(f"probe: Elasticsearch {broken}: nothing is pushed", run_probe([crash()], broken)[0] is None)


# --- 2. rule ----------------------------------------------------------------
def find_promtool():
    cand = os.environ.get("PROMTOOL") or shutil.which("promtool")
    hits = sorted(glob.glob(os.path.expanduser("~/.local/share/mise/installs/*prometheus*/*/promtool")))
    return cand or (hits[-1] if hits else None)


def series(ts, count, pod="a"):
    sel = f'{{job="splitfairy-backup-probe",pod="{pod}"}}'
    return [{"series": "splitfairy_client_crash_last_timestamp_seconds" + sel, "values": ts},
            {"series": "splitfairy_client_crashes_24h" + sel, "values": count}]


def rule_tests(rule):
    """promtool starts at time 0, so a crash at minute m has the timestamp m * 60."""
    def fired(count):
        ann = {k: v.replace('{{ $value | printf "%.0f" }}', str(count)) for k, v in rule["annotations"].items()}
        return [{"exp_labels": dict(rule["labels"]), "exp_annotations": ann}]

    def case(inputs, *expect):
        return {"interval": "1m", "input_series": inputs, "alert_rule_test": [
            {"eval_time": t, "alertname": ALERT, "exp_alerts": e} for t, e in expect]}

    day = 1440
    return [
        # No crash: the probe pushes 0 and 0. Evaluated after 24h too, where time() - 0 is large.
        case(series(f"0x{2 * day}", f"0x{2 * day}"), ("5m", []), ("25h", []), ("47h", [])),
        # Source unavailable from the start: no series at all.
        case([{"series": "up", "values": f"1x{day}"}], ("5m", []), ("20h", [])),
        # One crash at minute 60: silent before, one alert after, gone 24h (+30m) later.
        case(series(f"0x59 3600x{2 * day}", f"0x59 1x{day} 0x{day}"),
             ("59m", []), ("61m", fired(1)), ("24h", fired(1)), ("26h", [])),
        # A flood over 10 hours stays ONE alert with the same labels.
        case(series(f"3600+60x{10 * 60} {3600 + 36000}x{2 * day}", f"1+100x{10 * 60} 60001x{2 * day}"),
             ("1m", fired(101)), ("5h", fired(30001)), ("10h", fired(60001))),
        # Elasticsearch down after a crash: the held number stays, the timestamp ages out.
        case(series(f"60x{3 * day}", f"4x{3 * day}"), ("23h", fired(4)), ("25h", []), ("60h", [])),
        # The Pushgateway restarts (series gone 15 minutes): the alert does not drop.
        case(series("60x60 stale _x14 60x120", "2x60 stale _x14 2x120"),
             ("60m", fired(2)), ("70m", fired(2)), ("90m", fired(2))),
        # Two Pushgateway pods overlap during a rollout: still one alert.
        case(series("60x60", "3x60") + series("60x60", "3x60", "b"), ("30m", fired(3))),
    ]


def promtool_run(promtool, rule, cases):
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "rules.yaml").write_text(yaml.safe_dump(
            {"groups": [{"name": "g", "interval": "60s", "rules": [rule]}]}))
        Path(tmp, "test.yaml").write_text(yaml.safe_dump(
            {"rule_files": ["rules.yaml"], "evaluation_interval": "1m", "tests": cases}))
        p = subprocess.run([promtool, "test", "rules", "test.yaml"], cwd=tmp, capture_output=True, text=True)
        return p.returncode, p.stdout + p.stderr


def rules():
    promtool = find_promtool()
    if not promtool:
        check("promtool found", False, "PATH, $PROMTOOL or mise install")
        return
    doc = yaml.safe_load((APP / "splitfairy-client-crash-alerts.yaml").read_text())
    (rule,) = [r for g in doc["spec"]["groups"] for r in g["rules"]]
    check("rule: label Prometheus selects on", doc["metadata"]["labels"].get("release") == "kube-prometheus-stack")
    check("rule: file is in the kustomization", "./splitfairy-client-crash-alerts.yaml" in yaml.safe_load(
        (APP / "kustomization.yaml").read_text())["resources"])
    check("rule: warning (info is inhibited by InfoInhibitor)", rule["labels"]["severity"] == "warning")
    check("rule: text names the place and holds no label value",
          "Meldungen (Admin)" in rule["annotations"]["summary"] and "$labels" not in str(rule["annotations"]))
    cases = rule_tests(rule)
    rc, out = promtool_run(promtool, rule, cases)
    check(f"rule: all {len(cases)} promtool cases", rc == 0, out)

    def mutant(name, fn):
        m = copy.deepcopy(rule)
        fn(m)
        assert m != rule, f"mutant '{name}' did not apply"
        check(f"rule: mutant '{name}' is caught", promtool_run(promtool, m, cases)[0] != 0)

    def expr(old, new):
        return lambda m: m.update(expr=m["expr"].replace(old, new))

    mutant("number alone, no timestamp", lambda m: m.update(expr=m["expr"].split("and\n")[0]))
    mutant("needs more than one crash", expr("> 0", "> 1"))
    mutant("window 48h", expr("< 24 *", "< 48 *"))
    mutant("no max()", expr("max(splitfairy_client_crashes_24h)", "splitfairy_client_crashes_24h"))
    mutant("no keep_firing_for", lambda m: m.pop("keep_firing_for"))
    mutant("count as label", lambda m: m["labels"].update(count="{{ $value }}"))


# --- 3. routes --------------------------------------------------------------
def routes():
    for name in ("alertmanager-telegram-config.yaml", "claude-watch-webhook.yaml"):
        root = yaml.safe_load((APP / name).read_text())["spec"]["route"]
        alert = {"alertname": ALERT, "severity": "warning"}
        hit = next(r for r in root["routes"] if all(alert.get(m["name"]) == m["value"] for m in r["matchers"]))
        check(f"route: {name} repeats once a day to the usual receiver",
              hit.get("repeatInterval") == "24h" and hit["receiver"] == root["receiver"]
              and hit.get("groupBy", root["groupBy"]) == ["alertname"], hit)


probe_tests()
rules()
routes()
sys.exit(1 if FAILS else 0)
