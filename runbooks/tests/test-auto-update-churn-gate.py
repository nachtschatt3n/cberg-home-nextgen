"""Regression tests for the churn-vs-regression rule of the post-apply health
gate (plan step 6.1 / code half of 6.2, operator approval A8, 2026-12-08).

Incident: 2026-12-06 00:08 UTC a one-PR batch (cloudflared, app dir
network/external) merged; at 00:09:57 envoy-gateway (same namespace, NOT in the
batch) failed to renew its lease against the apiserver during an etcd election
storm (3-4 leader changes in 30 min; 13 leader-elected containers restarted
cluster-wide in the same minute), exited 0 ("leader election lost") and was
restarted once. Its restartCount 0->1 never clears, so the gate reverted the
batch at 00:20 and wrote autonomy row 289 `reverted`.

Must hold:
  * the recorded 00:10 replay CLEARS (and, control, reverts with the rule off);
  * the recorded 12-06 08:22 UTC node-red exit-1 restart (UnhandledPromise-
    Rejection, 0 leader changes 06:00-14:00) does NOT clear, nor does a listed
    container with that log or with a lease line but no election;
  * an untouched consumer of a batch workload, crashed during a stall-heavy
    hour (37 leader changes in the 2h before 00:00), REVERTS;
  * unreadable Prometheus / logs / list => revert (fail closed, sticky);
  * a touched pod, a pod created during the batch, delta 2, two containers,
    shared infra in the batch => never cleared;
  * at most one cleared restart per window; the window re-arms once and needs
    two fresh clean readings;
  * churn-attributed revert writes `reverted-churn` (no autonomy reset); any
    other revert still writes `reverted`;
  * the voided path is insert-only and re-reads a voided revert as neutral;
  * with no untouched restarts, the gate's verdicts are identical with the rule
    on or off.

Fixture data below is RECORDED (Prometheus + Elasticsearch, read 2026-12-08),
trimmed to what the rule reads. No network/cluster: kubectl, logs, Prometheus,
sleep and clock are all injected.
Run:  python3 runbooks/tests/test-auto-update-churn-gate.py
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import os
import sys
import types
from pathlib import Path

for k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[k]
_REPO = Path(__file__).resolve().parents[2]
os.environ.setdefault("_MISE_ACTIVATED", "1")
os.environ.pop("SWEEP_PG_DSN", None)
sys.path.insert(0, str(_REPO / "runbooks"))
sys.path.insert(0, str(_REPO / "runbooks" / "lib"))
s = importlib.util.spec_from_file_location("au", _REPO / "runbooks" / "auto-update.py")
au = importlib.util.module_from_spec(s)
s.loader.exec_module(au)
import fast_lane  # noqa: E402

# The default list must be committed + clean in git (churn_list_git_error).
# Most checks below are about the RULE, not the worktree state (the list is
# staged-but-uncommitted while the pre-commit hook runs this suite), so the git
# check is stubbed here and tested on its own further down.
_REAL_GIT_CHECK = au.churn_list_git_error
au.churn_list_git_error = lambda path: None

FAILURES = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + ("" if ok else f"  {detail}"))
    if not ok:
        FAILURES.append(name)


# ── recorded evidence, 2026-12-06 ────────────────────────────────────────────
# envoy-gateway previous-instance log, 00:09:57-00:10:10 UTC (Elasticsearch
# logs-generic-default; pod prefix envoy-gateway, namespace network).
ENVOY_PREV_LOG = "\n".join([
    '2026-12-06T00:09:57.521Z\terror\tprovider.leaderelection\tleaderelection/leaderelection.go:473\t'
    'Error retrieving lease lock\t{"runner": "provider", "lock": "network/5b9825d2.gateway.envoyproxy.io", '
    '"error": "Get \\"https://10.96.0.1:443/apis/coordination.k8s.io/v1/namespaces/network/leases/'
    '5b9825d2.gateway.envoyproxy.io?timeout=5s\\": context deadline exceeded"}',
    '2026-12-06T00:09:57.521Z\tinfo\tprovider.leaderelection\tleaderelection/leaderelection.go:304\t'
    'Failed to renew lease\t{"runner": "provider", "lock": "network/5b9825d2.gateway.envoyproxy.io", '
    '"err": "context deadline exceeded"}',
    '2026-12-06T00:09:57.523Z\terror\tprovider\trunner/runner.go:77\tunable to start provider\t'
    '{"runner": "provider", "error": "leader election lost"}',
    '2026-12-06T00:09:57.524Z\tinfo\tprovider\tmanager/internal.go:575\t'
    'Stopping and waiting for non leader election runnables\t{"runner": "provider"}',
])
# Prometheus, 2026-12-06T00:30Z: increase(etcd_server_leader_changes_seen_total[30m])
# per member 3.05 / 3.05 / 4.07; etcd_server_has_leader stayed 1.
PROM_0010 = {"leader_changes": 3.05, "has_leader_min": 1.0}
# node-red previous log, 2026-12-06 08:22 UTC (exit code 1, reason Error).
NODERED_PREV_LOG = ('6 Dec 09:22:02 - [error] UnhandledPromiseRejection: This error originated either by '
                    'throwing inside of an async function without a catch block, or by rejecting a promise '
                    'which was not handled with .catch(). The promise rejected with the reason "#<Object>".')
# Prometheus 06:00-14:00 UTC 12-06: sum(increase(...[2h])) = 0 at every 2h step.
PROM_0822 = {"leader_changes": 0.0, "has_leader_min": 1.0}
# Stall-heavy hour: sum(increase(etcd_server_leader_changes_seen_total[2h])) at 12-06 00:00Z = 37.15
PROM_STALL = {"leader_changes": 37.15, "has_leader_min": 0.0}
APISERVER_TIMEOUT_LOG = ('E1206 00:05:12.000000 1 leaderelection.go:340] error retrieving resource lock '
                         'monitoring/elastic-operator-leader: Get "https://10.96.0.1:443/apis/coordination.k8s.io/'
                         'v1/namespaces/monitoring/leases/elastic-operator-leader": context deadline exceeded')

ENVOY_POD = "envoy-gateway-767cd64c7d-cn5kk"
BATCH_0010 = {("network", "external")}          # PR #669 touched kubernetes/apps/network/external/cloudflared/


def kpod(name, container="app", restarts=0, ready=True, phase="Running"):
    return {"metadata": {"name": name},
            "status": {"phase": phase,
                       "containerStatuses": [{"name": container, "ready": ready, "restartCount": restarts,
                                              "state": {"running": {}}}],
                       "conditions": [{"type": "Ready", "status": "True" if ready else "False"}]}}


def fake_run(pods_by_ns_seq):
    """kubectl stub. pods_by_ns_seq: list of {ns: [pods]} per reading (last repeats).
    Flux lists are empty and Ready. Counts pod-list calls per namespace."""
    state = {"i": -1}

    def run(cmd, timeout=60, check=False):
        if cmd[:2] == ["kubectl", "get"]:
            res = cmd[2]
            if res.startswith("helmreleases") or res.startswith("kustomizations"):
                state["i"] += 1 if res.startswith("kustomizations") else 0
                return 0, json.dumps({"items": []}), ""
            if res == "pods":
                ns = cmd[cmd.index("-n") + 1]
                snap = pods_by_ns_seq[min(max(state["i"], 0), len(pods_by_ns_seq) - 1)]
                return 0, json.dumps({"items": snap.get(ns, [])}), ""
        raise AssertionError(f"unexpected command in test: {cmd}")
    return run


def gate(pods_seq, baseline_restarts, batch_apps, churn_on=True, log_reader=None, prom_reader=None,
         timeout=600, poll=30, list_path=None, ns=None):
    """Drive settle_health through the REAL collect_health/_read_health with a
    stubbed kubectl. Returns (ok, problems, info, n_readings, ctx)."""
    clock = {"t": 0.0}
    saved = au.run
    au.run = fake_run(pods_seq)
    calls = {"logs": 0, "prom": 0}

    def lr(n, p, c):
        calls["logs"] += 1
        return log_reader(n, p, c) if callable(log_reader) else log_reader

    def pr(w):
        calls["prom"] += 1
        return prom_reader(w) if callable(prom_reader) else prom_reader
    try:
        baseline = {"keys": set(), "pods": set(), "restarts": dict(baseline_restarts),
                    "failed_workloads": set()}
        ctx = au.churn_context(batch_apps, baseline, started_at=0.0, log_reader=lr, prom_reader=pr,
                               list_path=list_path, clock=lambda: clock["t"]) if churn_on else None
        n = {"c": 0}
        orig_collect = au.collect_health

        def counting_collect(nss, b=None, detail=None):
            n["c"] += 1
            return orig_collect(nss, b, detail=detail)
        au.collect_health = counting_collect
        try:
            ok, probs, info = au.settle_health(ns or {a for a, _ in batch_apps}, baseline=baseline,
                                               sleep=lambda x: clock.__setitem__("t", clock["t"] + x),
                                               now=lambda: clock["t"], timeout=timeout, poll=poll,
                                               churn=ctx)
        finally:
            au.collect_health = orig_collect
    finally:
        au.run = saved
    return ok, probs, info, n["c"], ctx, calls


CF_NEW = [kpod("cloudflared-5d9f8c7b6-abcde", "app"), kpod("cloudflared-5d9f8c7b6-fghij", "app")]
BASE_0010 = {("network", ENVOY_POD, "envoy-gateway"): 0,
             ("network", "cloudflared-6c8d7f9b4-klmno", "app"): 0}
NET_AFTER = {"network": [kpod(ENVOY_POD, "envoy-gateway", restarts=1)] + CF_NEW}

print("\n12-06 00:10 UTC replay (envoy-gateway lease loss, cloudflared batch):")
ok, probs, info, n, ctx, calls = gate([NET_AFTER], BASE_0010, BATCH_0010,
                                      log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("replay 12-06 00:10 UTC CLEARS (no revert)", ok and not probs, (ok, probs))
check("...exactly one restart cleared, with the evidence recorded",
      len(info["churn"]["cleared"]) == 1 and info["churn"]["cleared"][0]["pod"] == f"network/{ENVOY_POD}"
      and "leader election lost" in (info["churn"]["cleared"][0].get("log_line") or "").lower(),
      info.get("churn"))
check("...the window re-armed once and two FRESH clean readings were needed (3 readings)",
      info["churn"]["rearmed"] and n == 1 + au.CLEAN_READINGS_REQUIRED, (n, info["churn"]))
check("...logs and Prometheus read once, not every poll", calls == {"logs": 1, "prom": 1}, calls)
ok, probs, info, n, _, _ = gate([NET_AFTER], BASE_0010, BATCH_0010, churn_on=False)
check("CONTROL: the same replay with the rule OFF reverts (reproduces 12-06)",
      (not ok) and any("envoy-gateway" in p and "restartCount 0->1" in p for p in probs), probs)

print("\n12-06 08:22 UTC: exit-1 restart with no election must not clear:")
HA_POD = "node-red-5c489496b8-7fjc5"
ok, probs, info, _, _, calls = gate([{"home-automation": [kpod(HA_POD, "app", restarts=1)]}],
                                    {("home-automation", HA_POD, "app"): 0},
                                    {("home-automation", "zigbee2mqtt")},
                                    log_reader=NODERED_PREV_LOG, prom_reader=PROM_0822)
check("recorded node-red restart -> NOT cleared, batch reverts", not ok and any("node-red" in p for p in probs),
      probs)
check("...refused as not on the churn list, without reading logs or Prometheus",
      "not on the churn list" in " ".join(probs) and calls == {"logs": 0, "prom": 0}, (probs, calls))
# Same restart shape on a LISTED container (worst case): the log and the
# Prometheus window must each refuse on their own.
ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=NODERED_PREV_LOG, prom_reader=PROM_0822)
check("listed container with the exit-1 log (no lease/apiserver/no-leader line) -> revert",
      not ok and "no lease loss" in " ".join(probs), probs)
ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0822)
check("listed container with a lease line but ZERO elections in the window (08:22 Prometheus) -> revert",
      not ok and "no etcd leader change" in " ".join(probs), probs)

print("\nuntouched consumer crashed by the batch during a stall-heavy hour must revert:")
EO = "elastic-operator-0"
MON_AFTER = {"monitoring": [kpod(EO, "manager", restarts=1), kpod("elasticsearch-es-default-0", "elasticsearch")]}
BASE_MON = {("monitoring", EO, "manager"): 0, ("monitoring", "elasticsearch-es-default-0", "elasticsearch"): 0}
ok, probs, info, _, _, calls = gate([MON_AFTER], BASE_MON, {("monitoring", "elasticsearch")},
                                    log_reader=APISERVER_TIMEOUT_LOG, prom_reader=PROM_STALL)
check("elastic-operator (listed, client of monitoring/elasticsearch) restart during 37 elections -> revert",
      not ok and "client of a workload in the batch" in " ".join(probs), probs)
check("...and it is NOT churn-attributed (autonomy must reset)", not info["churn"]["attributed"], info["churn"])
GRAF = "grafana-7b9c6d5f4-pqrst"
ok, probs, *_ = gate([{"monitoring": [kpod(GRAF, "grafana", restarts=1)]}], {("monitoring", GRAF, "grafana"): 0},
                     {("monitoring", "elasticsearch")}, log_reader=APISERVER_TIMEOUT_LOG, prom_reader=PROM_STALL)
check("unlisted consumer (grafana) with an apiserver-timeout log during the stall -> revert",
      not ok and "not on the churn list" in " ".join(probs), probs)

print("\nfail closed: unreadable Prometheus / logs / list:")
ok, probs, info, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=None)
check("Prometheus unreadable -> revert", not ok and "Prometheus etcd leader metrics unreadable" in " ".join(probs),
      probs)
check("...not churn-attributed", not info["churn"]["attributed"])


def boom(*a):
    raise OSError("connection refused")


ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=boom)
check("Prometheus reader RAISES -> revert", not ok and "unreadable" in " ".join(probs), probs)
ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=None, prom_reader=PROM_0010)
check("previous log unreadable -> revert", not ok and "log unreadable" in " ".join(probs), probs)
flaky = {"n": 0}


def flaky_prom(w):
    flaky["n"] += 1
    return None if flaky["n"] == 1 else PROM_0010


ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=flaky_prom)
check("unreadable is STICKY: Prometheus back on the next poll does not turn it into a clearance",
      not ok and flaky["n"] == 1, (ok, flaky))
tmp = Path(os.environ.get("TMPDIR", "/tmp")) / f"churn-list-{os.getpid()}.yaml"
tmp.write_text("components: [\n")  # unparseable
try:
    ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010,
                         list_path=tmp)
    check("churn list unparseable -> nothing clears -> revert", not ok and "churn list unreadable" in " ".join(probs),
          probs)
    tmp.write_text("shared_infra: kube-system/cilium\ncomponents: []\n")
    e, sh, err = au.load_churn_list(tmp)
    check("malformed shared_infra (it narrows) -> whole list unusable", e == [] and err and "shared_infra" in err,
          (e, err))
    tmp.write_text("shared_infra: []\ncomponents:\n - {namespace: network, workload: envoy-gateway, kind: bogus, "
                   "container: envoy-gateway, app: network/envoy-gateway}\n - {namespace: network, workload: "
                   "envoy-gateway, kind: deployment, container: envoy-gateway, app: network/envoy-gateway}\n")
    e, sh, err = au.load_churn_list(tmp)
    check("malformed single entry dropped, valid one kept", len(e) == 1 and err and "[0]" in err, (e, err))
finally:
    tmp.unlink(missing_ok=True)

print("\nnever cleared: touched, new, delta 2, two containers, shared infra:")
ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010 | {("network", "envoy-gateway")},
                     log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("restart of a pod whose app IS in the batch -> revert (touched)", not ok and "is in the batch" in " ".join(probs),
      probs)
ok, probs, *_ = gate([NET_AFTER], {("network", "cloudflared-6c8d7f9b4-klmno", "app"): 0}, BATCH_0010,
                     log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("pod not in the pre-apply baseline (created during the batch) -> revert",
      not ok and "not in the pre-apply baseline" in " ".join(probs), probs)
NET_TWO = {"network": [kpod(ENVOY_POD, "envoy-gateway", restarts=2)] + CF_NEW}
ok, probs, *_ = gate([NET_TWO], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("restart delta 2 -> revert", not ok and "restart delta 2" in " ".join(probs), probs)
ok, probs, info, n, *_ = gate([NET_AFTER, NET_AFTER, NET_TWO], BASE_0010, BATCH_0010,
                              log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("cleared once, then it restarts AGAIN before 2 fresh clean readings (delta 2) -> revert",
      not ok and "restart delta 2" in " ".join(probs) and len(info["churn"]["cleared"]) == 1, (probs, n))
rec2 = {"ns": "kube-system", "pod": "csi-smb-controller-64b976c54b-j255z", "pod_ready": True,
        "containers": {"csi-provisioner": {"base": 0, "count": 1, "in_baseline": True, "ready": True},
                       "csi-resizer": {"base": 0, "count": 1, "in_baseline": True, "ready": True}}}
ctx = au.churn_context({("kube-system", "descheduler")}, {"restarts": {}}, started_at=0.0,
                       log_reader=lambda *a: ENVOY_PREV_LOG, prom_reader=lambda w: PROM_0010)
v = au.evaluate_churn_restart(rec2, ctx)
check("two containers restarted in one pod (observed 00:10 on csi-smb-controller) -> refused",
      v["status"] == "refused" and "2 containers" in v["why"], v)
rec_kcm = {"ns": "kube-system", "pod": "kube-controller-manager-k8s-nuc14-03", "pod_ready": True,
           "containers": {"kube-controller-manager": {"base": 0, "count": 1, "in_baseline": True, "ready": True}}}
v = au.evaluate_churn_restart(rec_kcm, ctx)
check("CONTROL: kube-controller-manager static pod, unrelated batch -> qualified", v["status"] == "qualified", v)
ctx_c = au.churn_context({("kube-system", "cilium")}, {"restarts": {}}, started_at=0.0,
                         log_reader=lambda *a: ENVOY_PREV_LOG, prom_reader=lambda w: PROM_0010)
v = au.evaluate_churn_restart(rec_kcm, ctx_c)
check("batch touching shared infra (kube-system/cilium) -> every listed container is a client -> refused",
      v["status"] == "refused" and "shared infra" in v["why"], v)

print("\npending until Ready again:")
NOTREADY = {"network": [kpod(ENVOY_POD, "envoy-gateway", restarts=1, ready=False)] + CF_NEW}
ok, probs, info, n, *_ = gate([NOTREADY, NOTREADY, NET_AFTER], BASE_0010, BATCH_0010,
                              log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("restarted, not Ready, then Ready -> cleared after it is Ready", ok and len(info["churn"]["cleared"]) == 1,
      (ok, probs, info.get("churn")))
ok, probs, *_ = gate([NOTREADY], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("restarted and never Ready again -> revert", not ok, probs)

print("\ncap: one cleared restart per window, re-arm once, two clean readings:")
KCM = "kube-controller-manager-k8s-nuc14-03"
KS = "kube-scheduler-k8s-nuc14-03"
two = {"kube-system": [kpod(KCM, "kube-controller-manager", restarts=1), kpod(KS, "kube-scheduler", restarts=1)]}
base_two = {("kube-system", KCM, "kube-controller-manager"): 0, ("kube-system", KS, "kube-scheduler"): 0}
ok, probs, info, n, ctx, _ = gate([two], base_two, {("kube-system", "descheduler")},
                                  log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("two qualifying restarts in one window -> second NOT cleared -> revert",
      not ok and len(info["churn"]["cleared"]) == 1 and "cap of 1" in " ".join(probs), (ok, probs, info["churn"]))
check("...revert is churn-attributed (all remaining problems met the evidence)", info["churn"]["attributed"],
      info["churn"])
mixed = {"kube-system": two["kube-system"] + [kpod("descheduler-29942160-lnvq6", "descheduler", restarts=1)]}
ok, probs, info, *_ = gate([mixed], {**base_two, ("kube-system", "descheduler-29942160-lnvq6", "descheduler"): 0},
                           {("kube-system", "descheduler")}, log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("cap exceeded AND a real restart -> revert NOT churn-attributed", not ok and not info["churn"]["attributed"],
      info["churn"])
# re-arm: the clearing reading does not count; after it one clean reading then a
# crash must still revert.
seq = [NET_AFTER, NET_AFTER, {"network": [kpod(ENVOY_POD, "envoy-gateway", restarts=1)]
                              + [kpod("cloudflared-5d9f8c7b6-abcde", "app", restarts=1)]}]
ok, probs, info, n, *_ = gate(seq, BASE_0010 | {("network", "cloudflared-5d9f8c7b6-abcde", "app"): 0}, BATCH_0010,
                              log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check("after a clearance, a batch pod restart before the 2nd fresh clean reading -> revert",
      not ok and any("cloudflared" in p for p in probs), (ok, probs, n))
# re-arm extends the window: a clearance at the very end still gets 2 readings
ok, probs, info, n, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG,
                              prom_reader=PROM_0010, timeout=0)
check("clearance with a zero-length window: re-armed window still demands 2 clean readings",
      ok and n == 1 + au.CLEAN_READINGS_REQUIRED and info["churn"]["rearmed"], (ok, n))

print("\nno behaviour change without untouched restarts:")
SEQS = {
    "transient flux lag": [({}, {"kustomization:a/x": "flux kustomization not ready: a/x [ReconciliationFailed] "
                                 "dependency 'a/y' revision is not up to date"}), ({}, {})],
    "persistent crashloop": [({"pod:a/p:CrashLoopBackOff": "a/p: CrashLoopBackOff"}, {})],
    "restart of a batch pod": [({}, {"pod:a/p:restarted": "a/p[app]: restartCount 0->1 since the pre-apply baseline"})],
    "clean": [({}, {})],
    "flapping": [({}, {"x:1": "one"}), ({}, {}), ({}, {"x:2": "two"}), ({}, {})],
}
for name, readings in SEQS.items():
    res = []
    for on in (False, True):
        calls_ = {"n": 0}
        clk = {"t": 0.0}

        def collect(_ns, readings=readings, calls_=calls_):
            r = readings[min(calls_["n"], len(readings) - 1)]
            calls_["n"] += 1
            return dict(r[0]), dict(r[1]), {}
        cx = au.churn_context({("a", "app")}, {"restarts": {}}, started_at=0.0,
                              log_reader=lambda *a: ENVOY_PREV_LOG, prom_reader=lambda w: PROM_0010) if on else None
        ok_, probs_, _i = au.settle_health({"a"}, collect=collect, sleep=lambda x: clk.__setitem__("t", clk["t"] + x),
                                           now=lambda: clk["t"], timeout=120, poll=30, churn=cx)
        res.append((ok_, sorted(probs_), calls_["n"]))
    check(f"identical verdict with the rule on/off: {name}", res[0] == res[1], res)
ok, probs, info, n, *_ = gate([{"network": CF_NEW}], {}, BATCH_0010, log_reader=None, prom_reader=None)
check("real-reader path, no restarts, logs/Prometheus unreadable -> still OK (never consulted)",
      ok and n == au.CLEAN_READINGS_REQUIRED and info["churn"]["cleared"] == [], (ok, probs, n))

print("\nlog signal + list matching:")
for line in ENVOY_PREV_LOG.splitlines()[:3]:
    check(f"envoy line matches: {line[60:110]!r}", au.churn_log_signal(line)[0])
check("node-red UnhandledPromiseRejection does not match", not au.churn_log_signal(NODERED_PREV_LOG)[0])
check("'timed out' without an apiserver reference does not match",
      not au.churn_log_signal("upstream request timed out talking to db:5432")[0])
check("'etcdserver: no leader' matches", au.churn_log_signal('rpc error: code = Unavailable desc = etcdserver: no leader')[0])
check("apiserver timeout matches",
      au.churn_log_signal('Get "https://10.96.0.1:443/api/v1/pods": net/http: TLS handshake timeout')[0])
entries, shared, err = au.load_churn_list()
check("the git-tracked churn list loads cleanly", entries and err is None and "kube-system/cilium" in shared,
      (len(entries), err))
check("deployment pod name matches its entry", au.churn_entry_for(entries, "network", ENVOY_POD, "envoy-gateway"))
check("a different workload sharing the prefix does NOT match",
      au.churn_entry_for(entries, "network", "envoy-gateway-proxy-abc123-xyz12", "envoy-gateway") is None
      and au.churn_entry_for(entries, "network", ENVOY_POD, "other") is None)
check("statefulset pod matches", au.churn_entry_for(entries, "monitoring", "elastic-operator-0", "manager"))
check("every list entry's app dir exists in the repo (no dead scoping)",
      all(e["app"] is None or (_REPO / "kubernetes/apps" / e["app"]).is_dir() for e in entries)
      and all((_REPO / "kubernetes/apps" / c).is_dir() for e in entries for c in e.get("clients_of", []))
      and all((_REPO / "kubernetes/apps" / c).is_dir() for c in shared),
      [e["app"] for e in entries if e["app"] and not (_REPO / "kubernetes/apps" / e["app"]).is_dir()])

print("\nreviewer fixes 2026-12-08 (each fails on the pre-review code):")
# R1 -- the churn line must be the TERMINAL cause of the exit.
SHUTDOWN_36 = "\n".join(f"2026-12-06T00:09:57.524Z\tinfo\tprovider\tkubernetes/status.go:{i}\t"
                        f"status subscriber shutting down\t{{\"runner\": \"provider\"}}" for i in range(36))
check("R1 control: recorded envoy shape (lease loss + 36 shutdown lines) still matches",
      au.churn_log_signal(ENVOY_PREV_LOG + "\n" + SHUTDOWN_36)[0])
NOISE_120 = "\n".join(f"2026-12-06T00:0{i % 10}:00.000Z\tinfo\tprovider\treconciling gateway\t{{}}"
                      for i in range(120))
TRANSIENT_THEN_EXIT = APISERVER_TIMEOUT_LOG + "\n" + NOISE_120 + "\nfailed to start manager: no matches for kind"
v = au.churn_log_signal(TRANSIENT_THEN_EXIT)
check("R1: a transient lock error 120 lines before an unrelated exit does NOT match",
      not v[0] and "not the terminal cause" in (v[2] or ""), v)
PANIC_AFTER = (ENVOY_PREV_LOG + "\npanic: runtime error: invalid memory address or nil pointer dereference\n"
               "goroutine 312 [running]:\ngithub.com/x/y.(*T).Reconcile(0xc000)\n\t/src/y.go:42 +0x1d")
v = au.churn_log_signal(PANIC_AFTER)
check("R1: lease loss followed by a panic does NOT match (the panic is the exit cause)",
      not v[0] and "crash AFTER" in (v[2] or ""), v)
KLOG_FATAL = ("E1206 00:09:58.1 1 leaderelection.go:308] Failed to renew lease kube-system/x: timed out\n"
              "F1206 00:09:58.2 1 main.go:120] stopped leading\n"
              + "\n".join(f"goroutine {i} [select]:\nk8s.io/a/b.(*C).run(0xc0{i})\n\t/go/b.go:{i} +0x1"
                          for i in range(80)))
check("R1 control: klog Fatal 'stopped leading' + an 80-goroutine dump still matches (stack not counted)",
      au.churn_log_signal(KLOG_FATAL)[0], au.churn_log_signal(KLOG_FATAL))
ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=PANIC_AFTER, prom_reader=PROM_0010)
check("R1 gate: listed untouched container, lease line then panic, election present -> revert",
      not ok and "crash AFTER" in " ".join(probs), probs)
ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=TRANSIENT_THEN_EXIT, prom_reader=PROM_STALL)
check("R1 gate: transient lock error long before the exit, stall-heavy hour -> revert",
      not ok and "terminal cause" in " ".join(probs), probs)

# R2 -- the clearing reading must still fail on a hard signal confirmed in it.
CRASH_POD = {"metadata": {"name": "cloudflared-5d9f8c7b6-abcde"},
             "status": {"phase": "Running",
                        "containerStatuses": [{"name": "app", "ready": False, "restartCount": 0,
                                               "state": {"waiting": {"reason": "CrashLoopBackOff"}}}],
                        "conditions": [{"type": "Ready", "status": "False"}]}}
ENVOY_NR = kpod(ENVOY_POD, "envoy-gateway", restarts=1, ready=False)
ENVOY_R = kpod(ENVOY_POD, "envoy-gateway", restarts=1)
seq = [{"network": [ENVOY_NR, CRASH_POD]}, {"network": [ENVOY_NR, CRASH_POD]},
       {"network": [ENVOY_R, CRASH_POD]}, {"network": [ENVOY_R] + CF_NEW[1:]}]
ok, probs, info, n, *_ = gate(seq, BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010)
check(f"R2: crashloop confirmed ({au.HARD_CONFIRM_POLLS}x) on the very reading that clears the churn "
      f"restart -> revert, even if it is gone on the next reading",
      not ok and any("CrashLoopBackOff" in p for p in probs) and n == 3, (ok, probs, n))
check("...and that revert is NOT churn-attributed", not info["churn"]["attributed"], info["churn"])

# R3 -- attribution judges every problem of the failing reading.
DS = "descheduler-29942160-lnvq6"
ks_r = [kpod(KCM, "kube-controller-manager", restarts=1), kpod(KS, "kube-scheduler", restarts=1)]
seq = [{"kube-system": ks_r + [kpod(DS, "descheduler")]}, {"kube-system": ks_r + [kpod(DS, "descheduler")]},
       {"kube-system": ks_r + [kpod(DS, "descheduler", restarts=1)]}]
ok, probs, info, n, *_ = gate(seq, {**base_two, ("kube-system", DS, "descheduler"): 0},
                              {("kube-system", "descheduler")}, log_reader=ENVOY_PREV_LOG,
                              prom_reader=PROM_0010, timeout=60, poll=30)
check("R3: over-cap churn restart persists AND a batch pod restarts fresh in the final reading -> revert",
      not ok and n == 3, (ok, probs, n))
check("...NOT churn-attributed (the fresh batch-pod restart must reset autonomy)",
      not info["churn"]["attributed"], info["churn"])
seq_ctl = [{"kube-system": ks_r + [kpod(DS, "descheduler")]}]
ok, probs, info, n, *_ = gate(seq_ctl, {**base_two, ("kube-system", DS, "descheduler"): 0},
                              {("kube-system", "descheduler")}, log_reader=ENVOY_PREV_LOG,
                              prom_reader=PROM_0010, timeout=60, poll=30)
check("R3 control: same timing, only the over-cap churn restart persists -> churn-attributed",
      not ok and info["churn"]["attributed"], (ok, probs, info["churn"]))

# R4 -- the DEFAULT list must be committed and clean in git.


def git_stub(ls_rc, status_out, status_rc=0):
    def run(cmd, timeout=60, check=False):
        if "ls-files" in cmd:
            return ls_rc, "", ""
        if "status" in cmd:
            return status_rc, status_out, ""
        raise AssertionError(cmd)
    return run


saved_run = au.run
try:
    for label, stub, want in (("untracked", git_stub(1, ""), "not tracked"),
                              ("uncommitted edit", git_stub(0, " M runbooks/auto-update-churn-components.yaml\n"),
                               "uncommitted"),
                              ("staged, not committed", git_stub(0, "A  runbooks/auto-update-churn-components.yaml\n"),
                               "uncommitted"),
                              ("git unreadable", git_stub(0, "", status_rc=128), "unreadable")):
        au.run = stub
        err = _REAL_GIT_CHECK(au.CHURN_LIST_PATH)
        check(f"R4: default list {label} -> refused ({want})", err and want in err, err)
    au.run = git_stub(0, "")
    check("R4 control: tracked + clean -> accepted", _REAL_GIT_CHECK(au.CHURN_LIST_PATH) is None)
    check("R4: a path outside the repo -> refused",
          "outside" in (_REAL_GIT_CHECK(Path("/tmp/x.yaml")) or ""))
finally:
    au.run = saved_run
au.churn_list_git_error = lambda path: "churn list has uncommitted changes ( M x)"
try:
    e, sh, err = au.load_churn_list()
    check("R4: load_churn_list() on a dirty default list -> no entries + error",
          e == [] and "nothing may clear" in (err or ""), (len(e), err))
    ok, probs, *_ = gate([NET_AFTER], BASE_0010, BATCH_0010, log_reader=ENVOY_PREV_LOG, prom_reader=PROM_0010,
                         list_path=None)
    check("R4 gate: 12-06 replay with a dirty default list -> NOT cleared -> revert",
          not ok and "uncommitted" in " ".join(probs), probs)
    e, sh, err = au.load_churn_list(au.CHURN_LIST_PATH)
    check("R4 control: an explicit path skips the git check (tests/tools only)", e and err is None, err)
finally:
    au.churn_list_git_error = lambda path: None

print("\nmain() wiring: churn-attributed revert keeps autonomy, any other revert resets:")


def drive_main(gate_result):
    ev = []
    saved = {k: getattr(au, k) for k in ("load_policy", "_load_version_checker", "list_renovate_prs",
                                         "classify", "affected_apps", "capture_baseline", "merge_pr",
                                         "git_sync", "reconcile", "post_apply_health", "revert_batch",
                                         "record_autonomy", "_writer", "age_waivers", "RECONCILE_WAIT_S",
                                         "emit_json", "churn_context")}
    out, seen = {}, {}
    saved_notify = sys.modules.get("notify")
    try:
        au.load_policy = lambda: {"version": "t"}
        au._load_version_checker = lambda: None
        au.list_renovate_prs = lambda: [{"number": 7}]
        au.classify = lambda pr, p, c: {"number": 7, "verdict": "safe", "dep": "x/y", "new": "1.0.1",
                                        "cur": "1.0.0", "reason": "t"}
        au.age_waivers = lambda p: ([], [], [])
        au.affected_apps = lambda n: {("network", "external")}
        au.capture_baseline = lambda ns: {"keys": set(), "pods": set(), "restarts": {}, "report": {},
                                          "unreadable": []}
        au.merge_pr = lambda n: ("abc1234", None)
        au.git_sync = lambda: None
        au.reconcile = lambda apps: None
        au.churn_context = lambda apps, b, started_at=None: seen.setdefault("ctx", {"apps": set(apps)})

        def gate_stub(ns, baseline=None, timeout=None, churn=None):
            seen["churn"] = churn
            return gate_result
        au.post_apply_health = gate_stub
        au.revert_batch = lambda merged: (ev.append("revert") or (["abc1234"], []))
        au.record_autonomy = lambda m, o: ev.append(f"autonomy:{o}") or []
        au._writer = lambda: None
        au.RECONCILE_WAIT_S = 0
        au.emit_json = lambda r: out.update(r)
        fake = types.ModuleType("notify")
        fake.ingest_or_notify = lambda payload, **kw: (seen.__setitem__("title", payload["title"]) or "stub")
        sys.modules["notify"] = fake
        os.environ["AUTO_UPDATE_APPLY"] = "1"
        rc = au.main(["--apply", "--json"])
    finally:
        if saved_notify is not None:
            sys.modules["notify"] = saved_notify
        else:
            sys.modules.pop("notify", None)
        sys.stdout = sys.__stdout__
        for k, v in saved.items():
            setattr(au, k, v)
        os.environ.pop("AUTO_UPDATE_APPLY", None)
    return rc, ev, out, seen


rc, ev, out, seen = drive_main((False, ["x restartCount 0->1 [not cleared as churn: cap]"],
                                {"readings": 9, "preexisting": [], "churn": {"attributed": True}}))
check("churn-attributed gate failure -> batch STILL reverted (rc 2)", rc == 2 and "revert" in ev, (rc, ev))
check("...autonomy rows are `reverted-churn` (no reset)", "autonomy:reverted-churn" in ev, ev)
check("...the alert title says churn", "churn" in (seen.get("title") or ""), seen.get("title"))
check("...main() built the churn context from the MERGED apps", seen.get("churn", {}).get("apps") == {("network", "external")},
      seen.get("churn"))
rc, ev, out, seen = drive_main((False, ["real regression"], {"readings": 9, "preexisting": [],
                                                              "churn": {"attributed": False}}))
check("ordinary gate failure -> `reverted` (reset), unchanged", rc == 2 and "autonomy:reverted" in ev, ev)
rc, ev, out, seen = drive_main((True, [], {"readings": 3, "preexisting": [], "churn": {"attributed": False}}))
check("healthy gate -> green, unchanged", rc == 0 and ev == ["autonomy:green"], (rc, ev))

print("\nautonomy ledger: reverted-churn and the voided path:")
now = dt.datetime(2026, 12, 8, 12, tzinfo=dt.timezone.utc)


def at(days):
    return now - dt.timedelta(days=days)


greens = [("cloudflared", "cloudflare/cloudflared", "green", at(d)) for d in (30, 20, 10)]
keys = {"cloudflared"}
check("3 greens -> earned (control)", fast_lane.evaluate_track_record(greens, keys, now=now)[0])
check("3 greens + `reverted` -> NOT earned (reset, control)",
      not fast_lane.evaluate_track_record(greens + [("cloudflared", None, "reverted", at(2))], keys, now=now)[0])
check("3 greens + `reverted-churn` -> still earned (neutral)",
      fast_lane.evaluate_track_record(greens + [("cloudflared", None, "reverted-churn", at(2))], keys, now=now)[0])
rows = [(286, "cloudflared", "cloudflare/cloudflared", "green", at(30), "PR #1"),
        (287, "cloudflared", "cloudflare/cloudflared", "green", at(20), "PR #2"),
        (288, "cloudflared", "cloudflare/cloudflared", "green", at(10), "PR #3"),
        (289, "cloudflared", "cloudflare/cloudflared", "reverted", at(2), "PR #669 614b6956"),
        (300, "cloudflared", "cloudflare/cloudflared", "voided", at(0), "voids #289: churn-attributed revert ...")]
check("apply_voids: the voided revert reads as reverted-churn, the void row is dropped",
      fast_lane.apply_voids(rows) == [r[1:5] for r in rows[:3]] + [("cloudflared", "cloudflare/cloudflared",
                                                                    "reverted-churn", at(2))],
      fast_lane.apply_voids(rows))
check("...so the component is earned again",
      fast_lane.evaluate_track_record(fast_lane.apply_voids(rows), keys, now=now)[0])
check("CONTROL: without the void row the revert still resets",
      not fast_lane.evaluate_track_record(fast_lane.apply_voids(rows[:4]), keys, now=now)[0])
check("a void pointing at a GREEN row changes nothing",
      fast_lane.apply_voids(rows[:3] + [(301, "x", None, "voided", at(0), "voids #286: x")]) ==
      [r[1:5] for r in rows[:3]])
# Legacy shape in the live ledger (rows 106-111, 2026-10-25): the original row
# itself was re-labelled `voided` in place, notes "PR #400 <sha> | VOIDED ...".
legacy = (106, "falco", "falco", "voided", at(40),
          "PR #400 6303324a | VOIDED 2026-10-25 (operator-approved): false revert ... Was outcome=reverted.")
check("legacy in-place `voided` row stays neutral and points at nothing",
      fast_lane.apply_voids(rows[:3] + [legacy]) == [r[1:5] for r in rows[:3]]
      and fast_lane.void_target(legacy[5]) is None)
check("record() accepts reverted-churn", "reverted-churn" in fast_lane.OUTCOMES)
try:
    fast_lane.record("x", None, "1", "pr", "normal", "voided")
    check("record() refuses `voided` (only the void path writes it)", False)
except ValueError:
    check("record() refuses `voided` (only the void path writes it)", True)

target = {"id": 289, "component": "cloudflared", "dep": "cloudflare/cloudflared", "version": "2026.12.0",
          "lane": "pr", "fast_lane": "normal", "outcome": "reverted", "window_slot": None, "recorded_at": at(2)}
REASON = "envoy-gateway lease loss, 3-4 etcd leader changes in 30 min, 12-06 00:10 UTC"
row, why = fast_lane.plan_void(target, set(), REASON)
check("plan_void: a reverted row with a reason -> insert a `voided` row pointing at it",
      row and row["outcome"] == "voided" and fast_lane.void_target(row["notes"]) == 289, (row, why))
check("plan_void refuses a green row", fast_lane.plan_void(dict(target, outcome="green"), set(), REASON)[0] is None)
check("plan_void refuses a second void", fast_lane.plan_void(target, {289}, REASON)[0] is None)
check("plan_void refuses a missing row", fast_lane.plan_void(None, set(), REASON)[0] is None)
check("plan_void refuses a thin reason", fast_lane.plan_void(target, set(), "churn")[0] is None)


class FakeCur:
    def __init__(self, log):
        self.log, self._res = log, None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=()):
        self.log.append(sql.split()[0].upper())
        if "WHERE id" in sql:
            self._res = [tuple(target[k] for k in ("id", "component", "dep", "version", "lane", "fast_lane",
                                                    "outcome", "window_slot", "recorded_at"))]
        elif sql.startswith("SELECT notes"):
            self._res = []
        elif sql.startswith("INSERT"):
            self._res = [(301,)]

    def fetchone(self):
        return self._res[0] if self._res else None

    def fetchall(self):
        return list(self._res or [])


class FakeConn:
    def __init__(self, log):
        self.log = log

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def cursor(self):
        return FakeCur(self.log)


stmts = []
res = fast_lane.void_revert(289, REASON, apply=False, connect=lambda: FakeConn(stmts))
check("void_revert dry-run: nothing inserted", res["ok"] and res.get("dry_run") and "INSERT" not in stmts, (res, stmts))
stmts = []
res = fast_lane.void_revert(289, REASON, apply=True, connect=lambda: FakeConn(stmts))
check("void_revert --apply: exactly one INSERT, never UPDATE/DELETE",
      res.get("inserted") == 301 and stmts.count("INSERT") == 1
      and not ({"UPDATE", "DELETE", "TRUNCATE"} & set(stmts)), (res, stmts))
src = (_REPO / "runbooks/lib/fast_lane.py").read_text()
check("fast_lane.py contains no UPDATE/DELETE of component_autonomy",
      "UPDATE component_autonomy" not in src and "DELETE FROM component_autonomy" not in src)

print()
print("FAILED: " + ", ".join(FAILURES) if FAILURES else "all tests passed")
sys.exit(1 if FAILURES else 0)
