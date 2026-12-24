#!/usr/bin/env python3
"""Requests per caller from the ollama-toolfix access log.

Usage: mise exec -- python3 runbooks/ollama-toolfix-callers.py [--since 24h]

Reads the running pod's log, so history ends at its last restart or log
rotation. Older lines are in Elasticsearch (logs-generic-default, 14 days).
IPs are matched to the pods that exist now; a replaced pod shows as unknown.
"""
import collections
import json
import re
import statistics
import subprocess
import sys


def kubectl(*args):
    return subprocess.run(["kubectl", *args], check=True, capture_output=True,
                          text=True).stdout


since = sys.argv[2] if sys.argv[1:2] == ["--since"] else "24h"
pods = {}
for pod in json.loads(kubectl("get", "pods", "-A", "-o", "json"))["items"]:
    ip = pod["status"].get("podIP")
    if ip and not pod["spec"].get("hostNetwork"):
        name = re.sub(r"(-[a-f0-9]{8,10})?-[a-z0-9]{5}$", "", pod["metadata"]["name"])
        pods[ip] = f"{pod['metadata']['namespace']}/{name}"

rows = collections.defaultdict(list)
log = kubectl("logs", "-n", "ai", "deploy/ollama-toolfix", f"--since={since}")
for line in log.splitlines():
    if line.startswith("access "):
        f = dict(re.findall(r"(\w+)=(\S+)", line.split(' ua="')[0]))
        failed = int(f["status"]) >= 400 or " err=" in line
        rows[pods.get(f["ip"], "unknown " + f["ip"])].append(
            (int(f["ttfb_ms"]), failed))

print(f"{'caller':40} {'requests':>8} {'median_ttfb_ms':>14} {'errors':>6}")
for caller, items in sorted(rows.items(), key=lambda kv: -len(kv[1])):
    ttfb = [t for t, _ in items if t >= 0]
    median = round(statistics.median(ttfb)) if ttfb else "-"
    print(f"{caller:40} {len(items):>8} {median:>14} {sum(e for _, e in items):>6}")
