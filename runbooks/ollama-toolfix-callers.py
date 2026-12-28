#!/usr/bin/env python3
"""Requests per caller from the ollama-toolfix access log, all replicas.

Usage: mise exec -- python3 runbooks/ollama-toolfix-callers.py [--since 24h]

Expected callers (namespace/workload): ai/openclaw, ai/oc8-*, ai/open-webui,
ai/anythingllm, ai/next-ai-draw-io, office/sure-web, office/sure-worker,
office/paperless-ngx, office/affine, office/nextcloud, home-automation/frigate,
home-automation/n8n, home-automation/home-assistant, my-software-production/
splitfairy, the-ninth-banner and ninth-banner-5. bank-refresh runs on the Mac
and calls Ollama directly, so it never appears.

Home Assistant uses the host network: its requests carry its node's IP and are
listed as "hostNetwork <node>" unless they send an X-Client header, which then
names the row for any caller (Home Assistant: "home-assistant/<script>").

Reads the running pods' logs, so history ends at their last restart or log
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
for node in json.loads(kubectl("get", "nodes", "-o", "json"))["items"]:
    for address in node["status"]["addresses"]:
        if address["type"] == "InternalIP":
            pods[address["address"]] = "hostNetwork " + node["metadata"]["name"]
items = json.loads(kubectl("get", "pods", "-A", "-o", "json"))["items"]
# finished pods first, so a running pod that reuses an IP wins
for pod in sorted(items, key=lambda p: p["status"].get("phase") == "Running"):
    ip = pod["status"].get("podIP")
    if ip and not pod["spec"].get("hostNetwork"):
        meta = pod["metadata"]
        name = meta["name"]
        for owner in meta.get("ownerReferences", [])[:1]:
            name = owner["name"]
            if owner["kind"] in ("ReplicaSet", "Job"):
                name = name.rsplit("-", 1)[0]
        pods[ip] = f"{meta['namespace']}/{name}"

rows = collections.defaultdict(list)
log = kubectl("logs", "-n", "ai", "-l", "app.kubernetes.io/name=ollama-toolfix",
              "--tail=-1", f"--since={since}")
for line in log.splitlines():
    if line.startswith("access "):
        f = dict(re.findall(r"(\w+)=(\S+)", line.split(' ua="')[0]))
        failed = int(f["status"]) >= 400 or " err=" in line
        caller = pods.get(f["ip"], "unknown " + f["ip"])
        # a caller can name itself with the X-Client header
        named = re.search(r' xclient="([^"]*)"', line)
        if named:
            caller = named[1]
        rows[caller].append((int(f["ttfb_ms"]), failed))

print(f"{'caller':40} {'requests':>8} {'median_ttfb_ms':>14} {'errors':>6}")
for caller, items in sorted(rows.items(), key=lambda kv: -len(kv[1])):
    ttfb = [t for t, _ in items if t >= 0]
    median = round(statistics.median(ttfb)) if ttfb else "-"
    print(f"{caller:40} {len(items):>8} {median:>14} {sum(e for _, e in items):>6}")
