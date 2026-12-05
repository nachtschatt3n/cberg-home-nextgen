#!/usr/bin/env python3
"""techo5-voice-exporter: Home Assistant side metrics for the household voice assistants.

Runs in the cluster (monitoring/techo5-voice-exporter), serves :9104/metrics for a
ServiceMonitor. Reads Home Assistant only; never touches the Echo devices (device-side metrics
will come from a native TECHO5 /metrics endpoint later).

Sources, all read-only, with one dedicated long-lived HA token (HA_TOKEN, SOPS secret):
  * REST /api/states/<entity> every POLL_SECONDS: the assist_satellite entity of each device
    (state + age) and its TECHO5 firmware update entity (installed/latest version).
  * websocket assist_pipeline/pipeline/list + pipeline_debug/list|get every POLL_SECONDS:
    finished pipeline runs, error codes (stt-stream-failed, duplicate_wake_up_detected, ...),
    processed_locally and per-stage timings, attributed to a device by the run's satellite_id.
    HA keeps only the last few runs per pipeline in memory, which is why the poll is short.
An empty HA_TOKEN disables all polling (one warning; techo5_voice_exporter_ha_enabled 0).

Stdlib only. Config by env:
  HA_URL        default http://home-assistant.home-automation.svc:8123
  HA_TOKEN      long-lived token of an HA admin user (pipeline_debug is admin-only)
  DEVICES_JSON  {"living": {"satellite": "assist_satellite.x", "update": "update.y"}, ...}
  POLL_SECONDS  default 15
  PORT          default 9104
"""
import base64
import datetime
import http.server
import json
import os
import socket
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request

PORT = int(os.environ.get("PORT", "9104"))
HA_URL = os.environ.get("HA_URL", "http://home-assistant.home-automation.svc:8123").rstrip("/")
HA_TOKEN = os.environ.get("HA_TOKEN", "").strip()
POLL = float(os.environ.get("POLL_SECONDS", "15"))
DEVICES = json.loads(os.environ.get("DEVICES_JSON") or json.dumps({
    "living": {"satellite": "assist_satellite.show_techo5_assist_satellite", "update": "update.show_techo5_firmware"},
    "dining": {"satellite": "assist_satellite.show_kiosk_assist_satellite", "update": "update.show_kiosk_firmware"},
    "kitchen": {"satellite": "assist_satellite.show_kitchen_assist_satellite", "update": "update.show_kitchen_firmware"},
    "bedroom": {"satellite": "assist_satellite.master_bedroom_techodot_assist_satellite",
                "update": "update.master_bedroom_techodot_firmware"},
}))
SAT_TO_DEVICE = {v["satellite"]: k for k, v in DEVICES.items()}
SAT_STATES = ("idle", "listening", "processing", "responding", "unavailable", "unknown")
HOUSE_BUILD = "v0.0.0-dev"  # what a TECHO5 house build reports as installed_version
STAGE_BUCKETS = (0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5, 8, 13, 20, 30)
# (stage name, start event, end event) on HA's pipeline debug timeline
STAGES = (("wake_to_stt_start", "run-start", "stt-start"), ("speech", "stt-vad-start", "stt-vad-end"),
          ("stt", "stt-vad-end", "stt-end"), ("intent", "intent-start", "intent-end"),
          ("tts", "tts-start", "tts-end"), ("run", "run-start", "run-end"))


def log(msg):
    sys.stderr.write(time.strftime("%Y-%m-%dT%H:%M:%SZ ", time.gmtime()) + msg + "\n")
    sys.stderr.flush()


class Registry:
    def __init__(self):
        self.lock = threading.Lock()
        self.meta, self.values, self.hists = {}, {}, {}

    def declare(self, name, kind, help_text):
        self.meta[name] = (kind, help_text)

    @staticmethod
    def _k(labels):
        return tuple(sorted(labels.items()))

    def inc(self, name, labels, by=1.0):
        with self.lock:
            k = (name, self._k(labels))
            self.values[k] = self.values.get(k, 0.0) + by

    def set(self, name, labels, value):
        with self.lock:
            self.values[(name, self._k(labels))] = float(value)

    def drop_where(self, name, **match):
        with self.lock:
            for k in [k for k in self.values if k[0] == name and all(dict(k[1]).get(a) == b for a, b in match.items())]:
                del self.values[k]

    def observe(self, name, labels, value, init=False):
        with self.lock:
            h = self.hists.setdefault((name, self._k(labels)), [0] * len(STAGE_BUCKETS) + [0.0, 0])
            if init:
                return
            for i, le in enumerate(STAGE_BUCKETS):
                if value <= le:
                    h[i] += 1
            h[-2] += value
            h[-1] += 1

    @staticmethod
    def _fmt(labels, extra=()):
        items = list(labels) + list(extra)
        if not items:
            return ""
        esc = lambda v: str(v).replace("\\", "\\\\").replace("\n", "\\n").replace('"', '\\"')
        return "{" + ",".join('%s="%s"' % (k, esc(v)) for k, v in items) + "}"

    def render(self):
        out = []
        with self.lock:
            for name in sorted(self.meta):
                kind, help_text = self.meta[name]
                out += ["# HELP %s %s" % (name, help_text), "# TYPE %s %s" % (name, kind)]
                if kind == "histogram":
                    for (n, lab), h in sorted(self.hists.items()):
                        if n != name:
                            continue
                        for i, le in enumerate(STAGE_BUCKETS):
                            out.append("%s_bucket%s %d" % (name, self._fmt(lab, [("le", repr(float(le)))]), h[i]))
                        out.append("%s_bucket%s %d" % (name, self._fmt(lab, [("le", "+Inf")]), h[-1]))
                        out.append("%s_sum%s %.6f" % (name, self._fmt(lab), h[-2]))
                        out.append("%s_count%s %d" % (name, self._fmt(lab), h[-1]))
                else:
                    for (n, lab), v in sorted(self.values.items()):
                        if n == name:
                            out.append("%s%s %s" % (name, self._fmt(lab), repr(v)))
        return "\n".join(out) + "\n"


R = Registry()
for _n, _k, _h in (
    ("techo5_voice_exporter_ha_enabled", "gauge", "1 when HA_TOKEN is set and HA polling runs"),
    ("ha_assist_satellite_state", "gauge", "assist_satellite state of the device, one-hot"),
    ("ha_assist_satellite_state_age_seconds", "gauge", "Seconds since the satellite state last changed"),
    ("ha_assist_satellite_poll_ok", "gauge", "1 if the last HA state read for the device succeeded"),
    ("ha_techo5_firmware_info", "gauge", "TECHO5 firmware update entity, versions as labels, value 1"),
    ("ha_techo5_house_build", "gauge", "1 if installed_version is the house build (v0.0.0-dev), 0 if a release"),
    ("ha_assist_pipeline_runs_total", "counter", "Finished HA assist pipeline runs by device and result"),
    ("ha_assist_pipeline_errors_total", "counter", "HA assist pipeline error events by device and code"),
    ("ha_assist_pipeline_intents_total", "counter", "Intent stages by device and processed_locally"),
    ("ha_assist_pipeline_stage_seconds", "histogram", "HA pipeline stage durations from the debug timeline"),
    ("ha_assist_pipeline_poll_ok", "gauge", "1 if the last pipeline debug poll succeeded"),
    ("ha_assist_pipeline_last_poll_timestamp_seconds", "gauge", "Unix time of the last successful pipeline poll"),
):
    R.declare(_n, _k, _h)


def init_series():
    """Zero counters per device so increase()/delta alerts see the first event."""
    for dev in list(DEVICES) + ["other"]:
        for res in ("ok", "error"):
            R.inc("ha_assist_pipeline_runs_total", {"device": dev, "result": res}, 0)
        for code in ("stt-stream-failed", "duplicate_wake_up_detected"):
            R.inc("ha_assist_pipeline_errors_total", {"device": dev, "code": code}, 0)
        for loc in ("true", "false"):
            R.inc("ha_assist_pipeline_intents_total", {"device": dev, "processed_locally": loc}, 0)
        for stage, _, _ in STAGES:
            R.observe("ha_assist_pipeline_stage_seconds", {"device": dev, "stage": stage}, 0, init=True)


def ts(s):
    return datetime.datetime.fromisoformat(s).timestamp()


def get_state(entity):
    req = urllib.request.Request(HA_URL + "/api/states/" + entity, headers={"Authorization": "Bearer " + HA_TOKEN})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def poll_states():
    now = time.time()
    for dev, ent in DEVICES.items():
        d = {"device": dev}
        try:
            st = get_state(ent["satellite"])
            state = st.get("state", "unknown")
            state = state if state in SAT_STATES else "unknown"
            for s in SAT_STATES:
                R.set("ha_assist_satellite_state", dict(d, state=s), 1 if s == state else 0)
            if st.get("last_changed"):
                R.set("ha_assist_satellite_state_age_seconds", d, max(0.0, now - ts(st["last_changed"])))
            R.set("ha_assist_satellite_poll_ok", d, 1)
        except Exception as e:  # noqa: BLE001
            R.set("ha_assist_satellite_poll_ok", d, 0)
            log("state %s: %s %s" % (dev, type(e).__name__, str(e)[:100]))
        if not ent.get("update"):
            continue
        try:
            a = get_state(ent["update"]).get("attributes", {})
            inst, latest = str(a.get("installed_version") or ""), str(a.get("latest_version") or "")
            R.drop_where("ha_techo5_firmware_info", device=dev)
            R.set("ha_techo5_firmware_info", dict(d, installed_version=inst, latest_version=latest), 1)
            if inst:
                R.set("ha_techo5_house_build", d, 1 if inst == HOUSE_BUILD else 0)
        except Exception as e:  # noqa: BLE001
            log("update %s: %s %s" % (dev, type(e).__name__, str(e)[:100]))


class WS:
    """Minimal HA websocket client (text frames, ping/pong), stdlib only."""

    def __init__(self, base_url, token, timeout=20):
        u = urllib.parse.urlparse(base_url)
        tls = u.scheme == "https"
        raw = socket.create_connection((u.hostname, u.port or (443 if tls else 80)), timeout=timeout)
        self.s = ssl.create_default_context().wrap_socket(raw, server_hostname=u.hostname) if tls else raw
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET /api/websocket HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (u.netloc, key)).encode())
        hdr = b""
        while b"\r\n\r\n" not in hdr:
            c = self.s.recv(1)
            if not c:
                raise IOError("websocket handshake closed")
            hdr += c
        if b" 101 " not in hdr.split(b"\r\n", 1)[0]:
            raise IOError("websocket upgrade refused")
        self.n = 0
        if self.recv().get("type") != "auth_required":
            raise IOError("unexpected greeting")
        self.send({"type": "auth", "access_token": token})
        if self.recv().get("type") != "auth_ok":
            raise IOError("HA auth failed")

    def _exact(self, n):
        b = b""
        while len(b) < n:
            c = self.s.recv(n - len(b))
            if not c:
                raise IOError("websocket closed")
            b += c
        return b

    def send(self, obj, opcode=1):
        data = json.dumps(obj).encode() if opcode == 1 else obj
        mask, n = os.urandom(4), len(data)
        head = bytes([0x80 | opcode])
        if n < 126:
            head += bytes([0x80 | n])
        elif n < 65536:
            head += bytes([0x80 | 126]) + n.to_bytes(2, "big")
        else:
            head += bytes([0x80 | 127]) + n.to_bytes(8, "big")
        self.s.sendall(head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        buf = b""
        while True:
            b0, b1 = self._exact(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = int.from_bytes(self._exact(2), "big")
            elif n == 127:
                n = int.from_bytes(self._exact(8), "big")
            payload = self._exact(n)
            if op == 9:
                self.send(payload, opcode=10)
                continue
            if op == 8:
                raise IOError("websocket closed by server")
            if op in (0, 1):
                buf += payload
                if b0 & 0x80:
                    return json.loads(buf.decode("utf-8"))

    def call(self, typ, **kw):
        self.n += 1
        mid = self.n
        self.send(dict(kw, id=mid, type=typ))
        while True:
            msg = self.recv()
            if msg.get("id") == mid:
                if not msg.get("success", True):
                    raise IOError("%s failed: %s" % (typ, msg.get("error")))
                return msg.get("result") or {}

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class PipelinePoller:
    def __init__(self):
        self.seen = {}       # pipeline id -> set of run ids already counted (or primed)
        self.primed = set()  # first look marks existing runs seen without counting (no restart spikes)

    def poll(self):
        ws = WS(HA_URL, HA_TOKEN)
        try:
            for p in ws.call("assist_pipeline/pipeline/list").get("pipelines", []):
                pid = p["id"]
                runs = ws.call("assist_pipeline/pipeline_debug/list", pipeline_id=pid).get("pipeline_runs", [])
                seen = self.seen.setdefault(pid, set())
                if pid not in self.primed:
                    seen.update(r["pipeline_run_id"] for r in runs)
                    self.primed.add(pid)
                    continue
                for r in runs:
                    rid = r["pipeline_run_id"]
                    if rid in seen:
                        continue
                    ev = ws.call("assist_pipeline/pipeline_debug/get", pipeline_id=pid,
                                 pipeline_run_id=rid).get("events", [])
                    types = [e.get("type") for e in ev]
                    if "run-end" not in types and "error" not in types:
                        continue  # still running; next poll
                    seen.add(rid)
                    self.count(ev)
                if len(seen) > 200:  # HA keeps a handful per pipeline; forget ids it no longer lists
                    self.seen[pid] = seen & {r["pipeline_run_id"] for r in runs}
        finally:
            ws.close()

    @staticmethod
    def count(ev):
        dev = "other"
        for e in ev:
            if e.get("type") == "run-start":
                data = e.get("data") or {}
                dev = SAT_TO_DEVICE.get(data.get("satellite_id") or "", "other")
        d = {"device": dev}
        errs = [e for e in ev if e.get("type") == "error"]
        R.inc("ha_assist_pipeline_runs_total", dict(d, result="error" if errs else "ok"))
        for e in errs:
            R.inc("ha_assist_pipeline_errors_total", dict(d, code=(e.get("data") or {}).get("code", "unknown")))
        first = {}
        for e in ev:
            first.setdefault(e.get("type"), e.get("timestamp"))
            if e.get("type") == "intent-end":
                loc = (e.get("data") or {}).get("processed_locally")
                R.inc("ha_assist_pipeline_intents_total", dict(d, processed_locally=str(bool(loc)).lower()))
        for stage, a, b in STAGES:
            if first.get(a) and first.get(b):
                try:
                    dt = ts(first[b]) - ts(first[a])
                except ValueError:
                    continue
                if 0 <= dt < 600:
                    R.observe("ha_assist_pipeline_stage_seconds", dict(d, stage=stage), dt)


def ha_loop():
    if not HA_TOKEN:
        R.set("techo5_voice_exporter_ha_enabled", {}, 0)
        log("WARNING: HA_TOKEN is empty, HA polling disabled. Add a dedicated long-lived token to "
            "kubernetes/apps/monitoring/techo5-voice-exporter/app/secret.sops.yaml (see docs/sops/monitoring.md).")
        return
    R.set("techo5_voice_exporter_ha_enabled", {}, 1)
    pp = PipelinePoller()
    while True:
        started = time.time()
        poll_states()
        try:
            pp.poll()
            R.set("ha_assist_pipeline_poll_ok", {}, 1)
            R.set("ha_assist_pipeline_last_poll_timestamp_seconds", {}, time.time())
        except Exception as e:  # noqa: BLE001
            R.set("ha_assist_pipeline_poll_ok", {}, 0)
            log("pipelines: %s %s" % (type(e).__name__, str(e)[:120]))
        time.sleep(max(1.0, POLL - (time.time() - started)))


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        path = self.path.split("?")[0]
        if path in ("/healthz", "/readyz"):
            body = b"ok\n"
        elif path == "/metrics":
            body = R.render().encode()
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; version=0.0.4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def main():
    init_series()
    threading.Thread(target=ha_loop, daemon=True, name="ha").start()
    log("techo5-voice-exporter listening on :%d, %d devices" % (PORT, len(DEVICES)))
    http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
