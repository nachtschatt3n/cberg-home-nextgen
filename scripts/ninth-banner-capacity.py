#!/usr/bin/env python3
"""Admission helper for scripts/ninth-banner-test.sh (docs/sops/ci-runner.md).

Subcommands (all fail LOUD: non-zero exit and a message on stderr when the
kubectl data is unreadable -- an empty or failed read is never "plenty of CPU"):

  free                      free allocatable CPU millicores over schedulable nodes
  table                     per-node allocatable / requested / free (CPU + memory)
  podreq JOB_YAML           effective request of one Job pod as
                            "<cpu_m>,<mem_bytes>,<cpu_limit_m>,<priorityClassName|->"
                            (opaque to the trigger: it is passed back as --req)
  decide --req REQ --par "4 2" --headroom CPU [--mem-headroom MEM]
                            REQ is podreq's token (an older trigger's
                            "<cpu_m>,<mem_bytes>" or bare <cpu_m> still works:
                            memory 0 / no limits.cpu check). Exit 0 +
                            "admit <par> <need> <free>" for the first parallelism
                            that FITS, exit 10 + "queue <need> <free> (<reason>)"
                            (need of the smallest option) otherwise
  submitter SHA             resolved submitter label + source ("<value> <env|branch|sha>"):
                            env SUBMITTER, else the first remote branch of the Ninth
                            Banner checkout (TNB_GAME_REPO, default
                            /Users/mu/code/the-ninth-banner) containing SHA, else sha[:8]
  inflight SUBMITTER        name of a non-terminal sims Job labelled with this
                            submitter (empty output = none)

Per node free = allocatable - sum of requests of non-terminal pods bound to the
node, for CPU and memory, counted like the scheduler: per pod
max(sum(containers + restartable init), max(plain init)) + pod overhead.
Schedulable = Ready, not cordoned, no NoSchedule/NoExecute taint (the Job
template carries no tolerations).

FITS means all of:
  1. the `par` pods first-fit, one at a time, into the schedulable nodes' free
     CPU AND free memory, each node keeping `--headroom` CPU and `--mem-headroom`
     memory (default TNB_HEADROOM_MEM, else 2Gi) free AFTER placement. A pod
     cannot span nodes, so 3 nodes x 1.5 CPU free never admits one 2-CPU pod,
     even though the cluster-wide sum (4.5) would cover it;
  2. every ResourceQuota in the Job namespace (TNB_NAMESPACE, default ci-runner)
     that APPLIES to the pod still has room for `par` more pods and their CPU /
     memory requests and CPU limits (`pods`, `requests.cpu`/`cpu`,
     `requests.memory`/`memory`, `limits.cpu`). No quota in the namespace = no
     quota limit; an unreadable quota list fails loud.
     Applies = no scope, or a PriorityClass scopeSelector the pod's class
     matches (In / NotIn / Exists / DoesNotExist; 2026-12-15:
     ci-runner-farm-quota caps the ci-low shard pods' limits.cpu so the ARC
     runners keep their share). Any other scope, or a token without a class,
     counts as applying (never 'plenty of room').
     The pod's CPU limit is counted like its request (init max rule +
     overhead); a container without a limit gets the namespace LimitRange
     default (TNB_DEFAULT_CPU_LIMIT, default 1). Waiting for limits.cpu here
     keeps the Job uncreated, so its activeDeadlineSeconds does not run while
     the quota refuses its pods.
Not modelled: limits.memory / ephemeral-storage quotas, extended resources
(iGPU), and Pending pods not yet bound to a node.
"""
from collections import Counter
import fcntl
import json
import math
import os
import shlex
import subprocess
import sys

EXIT_QUEUE = 10
SUBMITTER_LABEL = "ci.cberg.home/submitter"
DEFAULT_MEM_HEADROOM = "2Gi"
DEFAULT_NAMESPACE = "ci-runner"
DEFAULT_CPU_LIMIT = "1"   # ci-runner LimitRange ci-runner-defaults default.cpu
NO_CLASS = "-"            # podreq token: pod without priorityClassName


class DataError(Exception):
    pass


def parse_cpu(q):
    """Kubernetes CPU quantity -> millicores (int). '500m', '2', '1.5', '250u'."""
    if isinstance(q, (int, float)):
        return int(round(q * 1000))
    if not isinstance(q, str) or not q.strip():
        raise DataError(f"unreadable CPU quantity {q!r}")
    s = q.strip()
    try:
        if s.endswith("n"):
            return int(round(float(s[:-1]) / 1_000_000))
        if s.endswith("u"):
            return int(round(float(s[:-1]) / 1000))
        if s.endswith("m"):
            return int(round(float(s[:-1])))
        return int(round(float(s) * 1000))
    except ValueError:
        raise DataError(f"unreadable CPU quantity {q!r}")


_MEM_SUFFIXES = (
    ("Ki", 1024), ("Mi", 1024 ** 2), ("Gi", 1024 ** 3), ("Ti", 1024 ** 4),
    ("Pi", 1024 ** 5), ("Ei", 1024 ** 6),
    ("k", 1000), ("M", 1000 ** 2), ("G", 1000 ** 3), ("T", 1000 ** 4),
    ("P", 1000 ** 5), ("E", 1000 ** 6), ("m", 0.001),
)


def parse_mem(q):
    """Kubernetes memory quantity -> bytes (int, rounded up). '6Gi', '512Mi', '1G', '129e6'."""
    if isinstance(q, (int, float)) and not isinstance(q, bool):
        return int(math.ceil(q))
    if not isinstance(q, str) or not q.strip():
        raise DataError(f"unreadable memory quantity {q!r}")
    s = q.strip()
    try:
        for suf, mul in _MEM_SUFFIXES:
            if s.endswith(suf):
                return int(math.ceil(float(s[:-len(suf)]) * mul))
        return int(math.ceil(float(s)))
    except ValueError:
        raise DataError(f"unreadable memory quantity {q!r}")


def parse_count(q):
    try:
        return int(str(q).strip())
    except ValueError:
        raise DataError(f"unreadable count {q!r}")


def _req(c, key="cpu", parse=parse_cpu):
    return parse(((c.get("resources") or {}).get("requests") or {}).get(key, "0"))


def pod_request(spec, key="cpu", parse=parse_cpu):
    """Effective request the scheduler uses for a pod spec (CPU millicores by
    default; key="memory", parse=parse_mem for bytes)."""
    run = sum(_req(c, key, parse) for c in spec.get("containers") or [])
    side = 0      # restartable init containers (sidecars) run alongside
    peak = 0      # plain init containers run one at a time, before the sidecars
    for c in spec.get("initContainers") or []:
        if c.get("restartPolicy") == "Always":
            side += _req(c, key, parse)
            peak = max(peak, side)
        else:
            peak = max(peak, side + _req(c, key, parse))
    total = max(run + side, peak)
    total += parse(((spec.get("overhead") or {}).get(key, "0")))
    return total


def pod_mem_request(spec):
    return pod_request(spec, "memory", parse_mem)


def pod_cpu_limit(spec, default_m=None):
    """Effective CPU limit the quota counts for a pod spec (millicores): the
    pod_request rule over limits; a container without a CPU limit gets the
    LimitRange default."""
    if default_m is None:
        default_m = parse_cpu(os.environ.get("TNB_DEFAULT_CPU_LIMIT") or DEFAULT_CPU_LIMIT)

    def lim(c):
        v = ((c.get("resources") or {}).get("limits") or {}).get("cpu")
        return default_m if v is None else parse_cpu(v)

    run = sum(lim(c) for c in spec.get("containers") or [])
    side = 0
    peak = 0
    for c in spec.get("initContainers") or []:
        if c.get("restartPolicy") == "Always":
            side += lim(c)
            peak = max(peak, side)
        else:
            peak = max(peak, side + lim(c))
    return max(run + side, peak) + parse_cpu(((spec.get("overhead") or {}).get("cpu", "0")))


def quota_applies(q, prio):
    """Does ResourceQuota `q` count a pod of PriorityClass `prio` ('' = none)?
    prio None (unknown, older token) or any scope not modelled -> True. A pod
    without a class ('') also counts as matching every PriorityClass term: the
    API server would give it the global-default class, if one is ever set."""
    spec = q.get("spec") or {}
    scopes = spec.get("scopes") or []
    exprs = (spec.get("scopeSelector") or {}).get("matchExpressions") or []
    if scopes or prio is None:
        return True
    for e in exprs:
        if e.get("scopeName") != "PriorityClass":
            continue                      # not modelled: assume it applies
        op, vals = e.get("operator"), e.get("values") or []
        if op not in ("In", "NotIn", "Exists", "DoesNotExist"):
            raise DataError(f"quota {(q.get('metadata') or {}).get('name', '?')}: unknown scope operator {op!r}")
        if prio == "":
            continue                      # class decided at admission: assume it applies
        if op == "In":
            ok = prio in vals
        elif op == "NotIn":
            ok = prio not in vals
        elif op == "Exists":
            ok = prio != ""
        else:                             # DoesNotExist
            ok = False
        if not ok:
            return False
    return True


def schedulable(node):
    spec = node.get("spec") or {}
    if spec.get("unschedulable"):
        return False
    for t in spec.get("taints") or []:
        if t.get("effect") in ("NoSchedule", "NoExecute"):
            return False
    for c in (node.get("status") or {}).get("conditions") or []:
        if c.get("type") == "Ready":
            return c.get("status") == "True"
    return False   # no Ready condition: do not count the node


def node_capacity(nodes_json, pods_json):
    """[{name, cpu_alloc, cpu_req, cpu_free, mem_alloc, mem_req, mem_free}] for
    schedulable nodes (CPU in millicores, memory in bytes)."""
    nodes = (nodes_json or {}).get("items")
    pods = (pods_json or {}).get("items")
    if not nodes:
        raise DataError("node list is empty or unreadable")
    if not pods:
        raise DataError("pod list is empty or unreadable")
    cpu_used, mem_used = {}, {}
    for p in pods:
        spec = p.get("spec") or {}
        node = spec.get("nodeName")
        phase = (p.get("status") or {}).get("phase")
        if not node or phase in ("Succeeded", "Failed"):
            continue
        cpu_used[node] = cpu_used.get(node, 0) + pod_request(spec)
        mem_used[node] = mem_used.get(node, 0) + pod_mem_request(spec)
    rows = []
    for n in nodes:
        name = (n.get("metadata") or {}).get("name")
        if not name:
            raise DataError("node without a name")
        if not schedulable(n):
            continue
        alloc = (n.get("status") or {}).get("allocatable") or {}
        if alloc.get("cpu") is None:
            raise DataError(f"node {name} has no allocatable.cpu")
        if alloc.get("memory") is None:
            raise DataError(f"node {name} has no allocatable.memory")
        ca, ma = parse_cpu(alloc["cpu"]), parse_mem(alloc["memory"])
        cr, mr = cpu_used.get(name, 0), mem_used.get(name, 0)
        rows.append({"name": name, "cpu_alloc": ca, "cpu_req": cr, "cpu_free": ca - cr,
                     "mem_alloc": ma, "mem_req": mr, "mem_free": ma - mr})
    if not rows:
        raise DataError("no schedulable node found (all cordoned/tainted/NotReady?)")
    return rows


def node_table(nodes_json, pods_json):
    """[(name, allocatable_m, requested_m, free_m)] (CPU) for schedulable nodes."""
    return [(r["name"], r["cpu_alloc"], r["cpu_req"], r["cpu_free"])
            for r in node_capacity(nodes_json, pods_json)]


def free_milli(nodes_json, pods_json):
    return sum(max(f, 0) for _, _, _, f in node_table(nodes_json, pods_json))


def first_fit(rows, par, cpu_m, mem_b, cpu_head_m=0, mem_head_b=0):
    """Place `par` identical pods first-fit into the nodes' free CPU and memory,
    each node keeping the headroom free. -> list of node names, or None."""
    room = [[r["name"], r["cpu_free"] - cpu_head_m, r["mem_free"] - mem_head_b] for r in rows]
    placed = []
    for _ in range(par):
        for slot in room:
            if slot[1] >= cpu_m and slot[2] >= mem_b:
                slot[1] -= cpu_m
                slot[2] -= mem_b
                placed.append(slot[0])
                break
        else:
            return None
    return placed


def quota_shortfall(quotas_json, par, cpu_m, mem_b, lim_m=None, prio=None):
    """None if every ResourceQuota that applies to the pod has room for `par`
    more pods, else a reason. lim_m None (older token) = limits.cpu not checked."""
    items = (quotas_json or {}).get("items") if isinstance(quotas_json, dict) else None
    if items is None:
        raise DataError("resourcequota list unreadable")
    for q in items:
        name = (q.get("metadata") or {}).get("name", "?")
        st = q.get("status") or {}
        hard, used = st.get("hard"), st.get("used")
        if hard is None or used is None:
            raise DataError(f"quota {name} has no status.hard/status.used (not computed yet?)")
        if not quota_applies(q, prio):
            continue
        for key, hv in hard.items():
            if key == "pods":
                parse, ask, fmt = parse_count, par, str
            elif key in ("requests.cpu", "cpu"):
                parse, ask, fmt = parse_cpu, par * cpu_m, fmt_cpu
            elif key in ("requests.memory", "memory"):
                parse, ask, fmt = parse_mem, par * mem_b, fmt_mem
            elif key == "limits.cpu" and lim_m is not None:
                parse, ask, fmt = parse_cpu, par * lim_m, fmt_cpu
            else:
                continue
            if key not in used:
                raise DataError(f"quota {name} reports no usage for {key}")
            h, u = parse(hv), parse(used[key])
            if u + ask > h:
                return f"quota {name} {key}: used {fmt(u)} + {fmt(ask)} > hard {fmt(h)}"
    return None


def decide(rows, req, pars, headroom_m, mem_headroom_b=0, quotas=None):
    """First (largest-first) parallelism that fits on the nodes AND in the
    quota -> ('admit', par, need_cpu_m, ''); else ('queue', None,
    need_cpu_of_smallest, reason). `req` is (cpu_m, mem_b); `quotas` is the
    kubectl resourcequota list (None = not checked). `req` may also be
    (cpu_m, mem_b, cpu_limit_m, priority_class) from a current podreq token."""
    cpu_m, mem_b = req[0], req[1]
    lim_m, prio = (req[2], req[3]) if len(req) == 4 else (None, None)
    reason = ""
    for p in pars:
        need = p * cpu_m
        if first_fit(rows, p, cpu_m, mem_b, headroom_m, mem_headroom_b) is None:
            room = ", ".join(f"{r['name']} {fmt_cpu(r['cpu_free'] - headroom_m)}/"
                             f"{fmt_mem(r['mem_free'] - mem_headroom_b)}" for r in rows)
            reason = (f"{p} x {fmt_cpu(cpu_m)} CPU/{fmt_mem(mem_b)} do not fit the nodes keeping "
                      f"{fmt_cpu(headroom_m)} CPU/{fmt_mem(mem_headroom_b)} headroom each; "
                      f"room after headroom: {room}")
            continue
        if quotas is not None:
            short = quota_shortfall(quotas, p, cpu_m, mem_b, lim_m, prio)
            if short:
                reason = f"{p} pod(s) exceed the namespace quota: {short}"
                continue
        return "admit", p, need, ""
    return "queue", None, pars[-1] * cpu_m, reason


def parse_req_token(tok):
    """podreq output "<cpu_m>,<mem_bytes>,<cpu_limit_m>,<class|->" ->
    (cpu_m, mem_b, lim_m, class) with class '' for '-'; an older trigger's
    "<cpu_m>,<mem_bytes>" -> (cpu_m, mem_b); bare "<cpu_m>" -> (cpu_m, 0)."""
    parts = str(tok).strip().split(",")
    if len(parts) not in (1, 2, 4) or not parts[0]:
        raise DataError(f"unreadable --req {tok!r}")
    try:
        cpu = int(parts[0])
        mem = int(parts[1]) if len(parts) >= 2 else 0
        lim = int(parts[2]) if len(parts) == 4 else None
    except ValueError:
        raise DataError(f"unreadable --req {tok!r}")
    if cpu <= 0 or mem < 0 or (lim is not None and lim <= 0):
        raise DataError(f"unreadable --req {tok!r}")
    if len(parts) == 4:
        prio = parts[3].strip()
        if not prio:
            raise DataError(f"unreadable --req {tok!r}")
        return cpu, mem, lim, ("" if prio == NO_CLASS else prio)
    return cpu, mem


def fmt_cpu(m):
    return f"{m / 1000:.3f}".rstrip("0").rstrip(".") or "0"


def fmt_mem(b):
    return f"{b / 1024 ** 3:.2f}".rstrip("0").rstrip(".") + "Gi"


def job_in_flight(jobs_json, submitter):
    items = (jobs_json or {}).get("items")
    if items is None:
        raise DataError("job list unreadable")
    for j in items:
        labels = (j.get("metadata") or {}).get("labels") or {}
        if labels.get("ci.cberg.home/suite") != "sims" or labels.get(SUBMITTER_LABEL) != submitter:
            continue
        done = any(c.get("type") in ("Complete", "Failed", "SuccessCriteriaMet", "FailureTarget")
                   and c.get("status") == "True"
                   for c in (j.get("status") or {}).get("conditions") or [])
        if not done:
            return j["metadata"]["name"]
    return ""


def sanitize_label(v):
    """Label value: [a-z0-9._-], alnum at both ends, <= 63 chars; '' if nothing is left."""
    out = "".join(ch if (ch.isalnum() and ch.isascii()) or ch in "._-" else "-" for ch in (v or "").lower())
    out = out[:63]
    return out.strip("-_.")


def resolve_submitter(sha, env=None, game_repo=None, run=subprocess.run):
    """-> (value, source). Never the cberg repo's own branch (the trigger always
    runs on main there, which would serialize every agent's sims)."""
    env = os.environ if env is None else env
    v = sanitize_label(env.get("SUBMITTER", ""))
    if v:
        return v, "env"
    repo = game_repo or env.get("TNB_GAME_REPO", "/Users/mu/code/the-ninth-banner")
    try:
        out = run(["git", "-C", repo, "branch", "-r", "--contains", sha],
                  capture_output=True, text=True, timeout=30)
        if out.returncode == 0:
            for line in out.stdout.splitlines():
                b = line.strip()
                if not b or "->" in b:      # HEAD pointer
                    continue
                if b.startswith("origin/"):
                    b = b[len("origin/"):]
                v = sanitize_label(b)
                if v:
                    return v, "branch"
    except (OSError, subprocess.TimeoutExpired):
        pass
    return sanitize_label(sha[:8]) or "unknown", "sha"


def kubectl_json(*args, timeout=120):
    cmd = shlex.split(os.environ.get("TNB_KUBECTL", "mise exec -- kubectl")) + list(args) + ["-o", "json"]
    root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    try:
        out = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise DataError(f"kubectl failed: {e}")
    if out.returncode != 0:
        raise DataError(f"kubectl {' '.join(args)} exited {out.returncode}: {out.stderr.strip()[:200]}")
    try:
        return json.loads(out.stdout)
    except ValueError:
        raise DataError(f"kubectl {' '.join(args)} returned unparseable output")


FARM_QUOTA = "ci-runner-farm-quota"
STOPPED_JOB = {"Complete", "Failed", "FailureTarget", "SuccessCriteriaMet"}


def cpu_quota_snapshot():
    # Read Jobs first so a Job listed here can be matched against a Pod
    # appearing during the snapshot. Include nonterminal Pending Pods,
    # including those with no node assigned yet.
    jobs = kubectl_json("get", "jobs", "-n", DEFAULT_NAMESPACE, timeout=10)["items"]
    pods = kubectl_json("get", "pods", "-n", DEFAULT_NAMESPACE, timeout=10)["items"]
    quotas = kubectl_json("get", "resourcequota", "-n", DEFAULT_NAMESPACE, timeout=10)["items"]
    return quotas, jobs, pods


def cpu_quota_room(quota, jobs, pods):
    """CPU limit in millicores, after charging live Pods and pending Job creates."""
    live_cpu = 0
    pods_by_job = Counter()
    for pod in pods:
        spec = pod["spec"]
        if (pod.get("status", {}).get("phase") in {"Succeeded", "Failed"}
                or not quota_applies(quota, spec.get("priorityClassName", ""))):
            continue
        live_cpu += pod_cpu_limit(spec)
        for owner in pod["metadata"].get("ownerReferences", []):
            if owner.get("kind") == "Job" and owner.get("controller"):
                pods_by_job[owner["uid"]] += 1

    reserved = 0
    for job in jobs:
        spec, meta = job["spec"], job["metadata"]
        status = job.get("status", {})
        pod_spec = spec["template"]["spec"]
        if (spec.get("suspend") or meta.get("deletionTimestamp")
                or not quota_applies(quota, pod_spec.get("priorityClassName", ""))
                or any(c["type"] in STOPPED_JOB and c["status"] == "True"
                       for c in status.get("conditions", []))):
            continue
        parallel = spec.get("parallelism", 1)
        if "completions" in spec:
            parallel = min(parallel, spec["completions"] - status.get("succeeded", 0))
        missing = max(0, parallel - pods_by_job[meta["uid"]])
        reserved += missing * pod_cpu_limit(pod_spec)

    hard = parse_cpu(quota["status"]["hard"]["limits.cpu"])
    used = parse_cpu(quota["status"]["used"]["limits.cpu"])
    return hard, max(0, hard - max(used, live_cpu) - reserved)


def farm_slots(limit):
    quotas, jobs, pods = cpu_quota_snapshot()
    quota = next((q for q in quotas if q["metadata"]["name"] == FARM_QUOTA), None)
    if quota is None or not quota_applies(quota, "ci-low"):
        raise DataError(f"no applicable {FARM_QUOTA} CPU-limit quota")
    hard, room = cpu_quota_room(quota, jobs, pods)
    print(hard // limit, room // limit)
    return 0


def guarded_create(manifest, req, parallel):
    # This file stays on disk; removing it would let two waiters lock
    # different inodes. All Mac submitters share it, across worktrees.
    lock_path = os.environ.get(
        "TNB_ADMISSION_LOCK", f"/tmp/tnb-ci-runner-admission-{os.getuid()}.lock"
    )
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if os.environ.get("TNB_RELEASE_SWEEP") != "1":
            queue = os.environ.get(
                "TNB_PREGATE_QUEUE_TOOL",
                "/Users/mu/code/the-ninth-banner-worktrees/coord/tools/pregate-queue.py",
            )
            # A queue tool without this subcommand cannot queue release sweeps
            # either: nothing to wait for. A missing tool still fails loud.
            with open(queue, encoding="utf-8") as tool:
                knows_release = "release-waiting" in tool.read()
            if knows_release:
                state = subprocess.run([sys.executable, "-B", queue, "release-waiting"],
                                       capture_output=True, text=True, timeout=10)
                if state.returncode == 0:
                    print("queued: release sweep parts waiting for farm admission")
                    return EXIT_QUEUE
                if state.returncode != 1 or state.stderr:
                    raise DataError(f"release priority check failed: {state.stderr.strip()}")
        _, _, limit, priority = req
        quotas, jobs, pods = cpu_quota_snapshot()
        for quota in quotas:
            hard = quota["status"]["hard"]
            if "limits.cpu" not in hard or not quota_applies(quota, priority):
                continue
            _, room = cpu_quota_room(quota, jobs, pods)
            if limit * parallel > room:
                print(f"queued: need {fmt_cpu(limit * parallel)}, free {fmt_cpu(room)} "
                      f"(quota {quota['metadata']['name']} limits.cpu: "
                      "remaining after reserving pending Jobs)")
                return EXIT_QUEUE
        client = shlex.split(os.environ.get("TNB_KUBECTL", "mise exec -- kubectl"))
        # The pregate journal wrapper inherits the lock if its collector is
        # stopped during create. Keep its original create -f interface.
        # cwd: mise finds the pinned kubectl and KUBECONFIG only inside the repo.
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        result = subprocess.run([*client, "create", "-f", manifest], cwd=root,
                                pass_fds=(lock.fileno(),), timeout=120)
        return 0 if result.returncode == 0 else 3


def never_started(name):
    """Check non-start from terminal API state, even after a sleep gap."""
    job = kubectl_json("get", "job", "-n", DEFAULT_NAMESPACE, name, timeout=10)
    status = job["status"]
    conditions = {c["type"]: c.get("reason") for c in status.get("conditions", [])
                  if c["status"] == "True"}
    if conditions.get("Failed") != "DeadlineExceeded":
        return EXIT_QUEUE if conditions.get("FailureTarget") == "DeadlineExceeded" else 1
    uncounted = status.get("uncountedTerminatedPods") or {}
    if (any(uncounted.values()) or any(status.get(k) for k in (
            "active", "ready", "terminating", "succeeded", "completedIndexes"))):
        return 1
    failed = status.get("failed", 0)
    if failed == 0 and not status.get("failedIndexes"):
        return 0
    if failed != 1:
        return 1
    # A retained Pod can also prove it never got onto a node. Once the Pod
    # is gone, a failed count alone cannot show whether it ran.
    uid = job["metadata"]["uid"]
    pods = kubectl_json("get", "pods", "-n", DEFAULT_NAMESPACE, "-l",
                        f"batch.kubernetes.io/controller-uid={uid}", timeout=10)["items"]
    if len(pods) != 1:
        return 1
    pod = pods[0]
    state = pod["status"]
    return 0 if (state.get("phase") == "Failed" and not pod["spec"].get("nodeName")
                 and not state.get("startTime") and not state.get("containerStatuses")
                 and not state.get("initContainerStatuses")) else 1


def _opt(rest, flag, default=None):
    if flag in rest:
        return rest[rest.index(flag) + 1]
    if default is None:
        raise DataError(f"missing {flag}")
    return default


def main(argv):
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "farm-slots":
            return farm_slots(parse_cpu(rest[0]))
        if cmd == "create":
            return guarded_create(rest[0], parse_req_token(rest[1]), int(rest[2]))
        if cmd == "never-started":
            return never_started(rest[0])
        if cmd in ("free", "table", "decide"):
            nodes = kubectl_json("get", "nodes")
            pods = kubectl_json("get", "pods", "-A")
            rows = node_capacity(nodes, pods)
            free = free_milli(nodes, pods)
            if cmd == "table":
                print(f"{'node':<16}{'allocatable':>12}{'requested':>11}{'free':>8}   (CPU)"
                      f"{'allocatable':>14}{'requested':>11}{'free':>9}   (memory)")
                for r in rows:
                    print(f"{r['name']:<16}{fmt_cpu(r['cpu_alloc']):>12}{fmt_cpu(r['cpu_req']):>11}"
                          f"{fmt_cpu(r['cpu_free']):>8}        {fmt_mem(r['mem_alloc']):>14}"
                          f"{fmt_mem(r['mem_req']):>11}{fmt_mem(r['mem_free']):>9}")
                print(f"{'TOTAL':<16}{fmt_cpu(sum(r['cpu_alloc'] for r in rows)):>12}"
                      f"{fmt_cpu(sum(r['cpu_req'] for r in rows)):>11}{fmt_cpu(free):>8}        "
                      f"{fmt_mem(sum(r['mem_alloc'] for r in rows)):>14}"
                      f"{fmt_mem(sum(r['mem_req'] for r in rows)):>11}"
                      f"{fmt_mem(sum(max(r['mem_free'], 0) for r in rows)):>9}")
                return 0
            if cmd == "free":
                print(free)
                return 0
            req = parse_req_token(_opt(rest, "--req"))
            pars = [int(x) for x in _opt(rest, "--par").split()]
            if not pars:
                raise DataError("empty --par")
            headroom_m = parse_cpu(_opt(rest, "--headroom"))
            mem_head_b = parse_mem(_opt(rest, "--mem-headroom",
                                        os.environ.get("TNB_HEADROOM_MEM") or DEFAULT_MEM_HEADROOM))
            ns = os.environ.get("TNB_NAMESPACE") or DEFAULT_NAMESPACE
            quotas = kubectl_json("get", "resourcequota", "-n", ns)
            verdict, par, need, reason = decide(rows, req, pars, headroom_m, mem_head_b, quotas)
            if verdict == "admit":
                print(f"admit {par} {fmt_cpu(need)} {fmt_cpu(free)}")
                return 0
            print(f"queue {fmt_cpu(need)} {fmt_cpu(free)} ({reason})")
            return EXIT_QUEUE
        if cmd == "podreq":
            import yaml
            doc = yaml.safe_load(open(rest[0]))
            spec = doc["spec"]["template"]["spec"]
            m = pod_request(spec)
            if m <= 0:
                raise DataError("rendered pod spec has no CPU request")
            b = pod_mem_request(spec)
            if b <= 0:
                raise DataError("rendered pod spec has no memory request")
            lim = pod_cpu_limit(spec)
            prio = spec.get("priorityClassName") or NO_CLASS
            if "," in prio:
                raise DataError(f"unreadable priorityClassName {prio!r}")
            print(f"{m},{b},{lim},{prio}")
            return 0
        if cmd == "submitter":
            v, src = resolve_submitter(rest[0])
            print(v, src)
            return 0
        if cmd == "inflight":
            print(job_in_flight(kubectl_json("get", "jobs", "-n", "ci-runner"), rest[0]))
            return 0
    except (DataError, ValueError, OSError, KeyError, TypeError, IndexError,
            subprocess.SubprocessError) as e:
        print(f"ninth-banner-capacity: FAIL ({type(e).__name__}): {e}", file=sys.stderr)
        return 3
    print(f"unknown subcommand {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
