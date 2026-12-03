#!/usr/bin/env python3
"""Smoke / performance / concurrency test for the in-cluster Phonon TTS.

Stdlib only so it runs in a bare python image from inside the cluster (real
network path). Modes:

  functional   health, voices, formats, OpenClaw-style request, error paths
  perf         sequential TTFA + RTF per language and text length
  concurrency  mixed consumers at once (briefing / HA-like / WebUI-like)
  wyoming      describe + synthesize over the Wyoming TCP protocol
  all          everything

Usage (in-cluster):
  phonon-tts-smoke.py all --host phonon-tts.ai.svc.cluster.local

Every number comes with a control: an empty/silent/zero-length result is a
FAILURE, never a pass (docs/sops/audit-script-correctness.md).
"""
import argparse
import io
import json
import socket
import statistics
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
import wave

TEXTS = {
    "de": {
        "short": "Guten Morgen, das Licht in der Küche ist an.",
        "mid": ("Guten Morgen. Heute wird es sonnig bei zwölf Grad. Im Kalender stehen zwei Termine, "
                "einer am Vormittag und einer am späten Nachmittag. Die Müllabfuhr kommt morgen früh."),
        "long": ("Guten Morgen. Hier ist deine Zusammenfassung für heute. Das Wetter bleibt trocken, "
                 "die Temperatur steigt bis zum Nachmittag auf etwa vierzehn Grad. Im Haus ist alles ruhig, "
                 "die Heizung läuft im Sparbetrieb und die Batterien aller Sensoren sind in Ordnung. "
                 "Im Kalender stehen heute zwei Termine, einer am Vormittag und einer am späten Nachmittag. "
                 "Außerdem wurde über Nacht ein Update eingespielt, das ohne Probleme durchgelaufen ist. "
                 "Für morgen ist die Müllabfuhr angekündigt, bitte die Tonnen noch heute Abend rausstellen."),
    },
    "en": {
        "short": "Good morning, the kitchen light is on.",
        "mid": ("Good morning. Today will be sunny with twelve degrees. Your calendar has two entries, "
                "one in the morning and one late in the afternoon. The garbage truck comes tomorrow."),
        "long": ("Good morning. Here is your summary for today. The weather stays dry and the temperature "
                 "rises to about fourteen degrees in the afternoon. Everything in the house is quiet, "
                 "the heating is in economy mode and the batteries of all sensors are fine. "
                 "Your calendar has two entries today, one in the morning and one late in the afternoon. "
                 "An update was installed overnight and finished without problems. "
                 "Tomorrow is garbage day, so please put the bins out this evening."),
    },
}
PORTS = {"de": (8000, 10401), "en": (8001, 10402)}
VOICE = {"de": "Anton", "en": "Juniper"}

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok:
        FAILS.append(name)
    return ok


def pct(vals, p):
    vals = sorted(vals)
    if not vals:
        return float("nan")
    k = min(len(vals) - 1, int(round(p / 100 * (len(vals) - 1))))
    return vals[k]


def synth(host, lang, text, fmt="wav", voice=None, extra=None, timeout=120):
    """POST /v1/audio/speech. Returns dict(status, ttfa, total, body, error)."""
    body = {"model": "qwen3-tts", "input": text, "response_format": fmt, "voice": voice or VOICE[lang]}
    body.update(extra or {})
    req = urllib.request.Request(
        f"http://{host}:{PORTS[lang][0]}/v1/audio/speech",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer none"},
    )
    t0 = time.time()
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        first = r.read(2048)
        ttfa = time.time() - t0
        rest = r.read()
        return {"status": r.status, "ttfa": ttfa, "total": time.time() - t0, "body": first + rest}
    except urllib.error.HTTPError as e:
        return {"status": e.code, "ttfa": None, "total": time.time() - t0, "body": e.read()}
    except Exception as e:  # noqa: BLE001 - report any transport failure as data
        return {"status": 0, "ttfa": None, "total": time.time() - t0, "body": b"", "error": repr(e)}


def pcm_info(wav_bytes):
    """(duration_s, rms) of a PCM WAV; tolerates streamed 0xFFFFFFFF lengths."""
    if wav_bytes[:4] != b"RIFF":
        return None
    # find 'data' chunk; fmt is at fixed offset for this server's output
    ch = struct.unpack("<H", wav_bytes[22:24])[0]
    rate = struct.unpack("<I", wav_bytes[24:28])[0]
    i = wav_bytes.find(b"data")
    pcm = wav_bytes[i + 8:]
    n = len(pcm) // 2
    if n == 0:
        return (0.0, 0.0)
    samples = struct.unpack("<%dh" % n, pcm[: n * 2])
    rms = (sum(s * s for s in samples) / n) ** 0.5
    return (n / ch / rate, rms)


def rtf(res):
    info = pcm_info(res["body"]) if res["status"] == 200 else None
    if not info or info[0] <= 0:
        return None
    return res["total"] / info[0]


# --------------------------------------------------------------------------
def functional(host):
    print("\n== functional ==")
    for lang in ("de", "en"):
        h = urllib.request.urlopen(f"http://{host}:{PORTS[lang][0]}/health", timeout=10).read()
        check(f"health {lang}", json.loads(h).get("status") == "ok", h.decode()[:60])
        v = json.loads(urllib.request.urlopen(f"http://{host}:{PORTS[lang][0]}/v1/audio/voices", timeout=10).read())
        names = json.dumps(v)
        check(f"voices {lang} lists {VOICE[lang]}", VOICE[lang] in names, f"{len(names)} bytes")
        for fmt, magic in (("wav", b"RIFF"), ("mp3", None), ("opus", b"OggS")):
            r = synth(host, lang, TEXTS[lang]["short"], fmt=fmt)
            ok = r["status"] == 200 and len(r["body"]) > 2000 and (magic is None or r["body"][:4] == magic or r["body"][:3] == b"ID3" or r["body"][0] == 0xFF)
            check(f"{lang} format {fmt}", ok, f"status={r['status']} bytes={len(r['body'])}")
        r = synth(host, lang, TEXTS[lang]["mid"])
        info = pcm_info(r["body"]) if r["status"] == 200 else None
        check(f"{lang} wav not silent", bool(info) and info[0] > 1.0 and info[1] > 200, f"dur/rms={info}")
        r = synth(host, lang, TEXTS[lang]["short"], extra={"seed": 42, "temperature": 0.7})
        check(f"{lang} OpenClaw-style extras accepted", r["status"] == 200, f"status={r['status']}")
        r = synth(host, lang, TEXTS[lang]["short"], voice="NoSuchVoice")
        check(f"{lang} bad voice -> clean 4xx", 400 <= r["status"] < 500, f"status={r['status']}")


def perf(host, runs):
    print(f"\n== perf (sequential, {runs} runs each) ==")
    gates_ok = True
    for lang in ("de", "en"):
        synth(host, lang, TEXTS[lang]["short"])  # warm-up, not counted
        for size in ("short", "mid", "long"):
            ttfa, rt = [], []
            bad = 0
            for _ in range(runs):
                r = synth(host, lang, TEXTS[lang][size])
                x = rtf(r)
                if r["status"] != 200 or x is None:
                    bad += 1
                    continue
                ttfa.append(r["ttfa"])
                rt.append(x)
            print(f"{lang} {size:5s} n={len(rt)} bad={bad}  TTFA p50={pct(ttfa,50):.3f}s p95={pct(ttfa,95):.3f}s  "
                  f"RTF p50={pct(rt,50):.3f} p95={pct(rt,95):.3f}")
            ok = bad == 0 and len(rt) == runs and pct(ttfa, 95) < 0.5 and pct(rt, 95) < 0.4
            check(f"gate {lang} {size} (TTFA p95<0.5 RTF p95<0.4)", ok)
            gates_ok &= ok
    # 1200-char OpenClaw chunk
    for lang in ("de",):
        text = (TEXTS[lang]["long"] + " ") * 3
        text = text[:1200]
        r = synth(host, lang, text)
        check(f"{lang} 1200-char chunk < 20 s", r["status"] == 200 and r["total"] < 20, f"{r['total']:.1f}s status={r['status']}")


def concurrency(host, seconds, ramps):
    print(f"\n== concurrency ({seconds}s per step) ==")
    for n in ramps:
        stats = {"briefing": [], "ha_de": [], "ha_en": [], "webui": []}
        codes = {}
        lock = threading.Lock()
        stop = time.time() + seconds

        def worker(kind):
            while time.time() < stop:
                if kind == "briefing":
                    r = synth(host, "de", (TEXTS["de"]["long"] + " ")[:1200], fmt="wav")
                elif kind == "ha_de":
                    r = synth(host, "de", TEXTS["de"]["short"], fmt="pcm")
                elif kind == "ha_en":
                    r = synth(host, "en", TEXTS["en"]["short"], fmt="pcm")
                else:
                    r = synth(host, "de", TEXTS["de"]["mid"], fmt="mp3")
                # one client-side retry on 429 like the real consumers should do
                retried = 0
                while r["status"] == 429 and retried < 3:
                    time.sleep(0.5)
                    r = synth(host, "de" if kind != "ha_en" else "en", TEXTS["de" if kind != "ha_en" else "en"]["short"])
                    retried += 1
                with lock:
                    codes[(kind, r["status"])] = codes.get((kind, r["status"]), 0) + 1
                    if r["status"] == 200 and r["ttfa"] is not None:
                        stats[kind].append(r["ttfa"])
                time.sleep(0.2 if kind != "briefing" else 0)

        kinds = (["briefing"] + ["ha_de", "ha_en", "webui"] * 3)[:n]
        ths = [threading.Thread(target=worker, args=(k,)) for k in kinds]
        [t.start() for t in ths]
        [t.join() for t in ths]
        print(f"-- {n} simultaneous clients: {kinds}")
        for k, v in stats.items():
            if v:
                print(f"   {k:9s} n={len(v):3d} TTFA p50={pct(v,50):.3f}s p95={pct(v,95):.3f}s max={max(v):.3f}s")
        print("   status codes:", {f"{k[0]}:{k[1]}": c for k, c in sorted(codes.items())})
        five_xx = sum(c for (k, s), c in codes.items() if s >= 500 or s == 0)
        check(f"concurrency n={n}: no 5xx / transport errors", five_xx == 0, f"errors={five_xx}")
        ha = stats["ha_de"] + stats["ha_en"]
        if ha:
            check(f"concurrency n={n}: HA-like TTFA p95 < 1 s", pct(ha, 95) < 1.0, f"{pct(ha,95):.3f}s")


def wyoming_line(sock, obj, payload=b""):
    data = json.dumps(obj).encode()
    sock.sendall(data + b"\n" + payload)


def wyoming_events(sock, until, timeout=60):
    """Yield (event_dict, payload_bytes) until predicate on event type."""
    f = sock.makefile("rb")
    t_end = time.time() + timeout
    while time.time() < t_end:
        line = f.readline()
        if not line:
            return
        ev = json.loads(line)
        payload = b""
        n = ev.get("payload_length") or 0
        data_len = ev.get("data_length") or 0
        if data_len:
            ev["data"] = json.loads(f.read(data_len))
        if n:
            payload = f.read(n)
        yield ev, payload
        if until(ev):
            return


def wyoming(host):
    print("\n== wyoming ==")
    for lang in ("de", "en"):
        port = PORTS[lang][1]
        try:
            s = socket.create_connection((host, port), timeout=10)
        except OSError as e:
            check(f"wyoming {lang} connect", False, repr(e))
            continue
        wyoming_line(s, {"type": "describe"})
        info = None
        for ev, _ in wyoming_events(s, lambda e: e.get("type") == "info", timeout=10):
            if ev.get("type") == "info":
                info = ev
        voices = []
        if info:
            tts = (info.get("data") or {}).get("tts") or []
            for prog in tts:
                voices += [v.get("name") for v in prog.get("voices", [])]
        check(f"wyoming {lang} describe", bool(voices) and VOICE[lang] in voices, f"{len(voices)} voices")
        s.close()
        s = socket.create_connection((host, port), timeout=10)
        t0 = time.time()
        data = json.dumps({"text": TEXTS[lang]["short"], "voice": {"name": VOICE[lang]}}).encode()
        wyoming_line(s, {"type": "synthesize", "data_length": len(data)}, data)
        first = None
        audio = 0
        for ev, payload in wyoming_events(s, lambda e: e.get("type") == "audio-stop", timeout=60):
            if ev.get("type") == "audio-chunk":
                if first is None:
                    first = time.time() - t0
                audio += len(payload)
        s.close()
        check(f"wyoming {lang} synthesize", audio > 20000 and first is not None and first < 1.0,
              f"TTFA={first and round(first,3)}s audio={audio} bytes")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["functional", "perf", "concurrency", "wyoming", "all"])
    ap.add_argument("--host", default="phonon-tts.ai.svc.cluster.local")
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=45)
    ap.add_argument("--ramps", default="1,3,5,8")
    a = ap.parse_args()
    if a.mode in ("functional", "all"):
        functional(a.host)
    if a.mode in ("wyoming", "all"):
        wyoming(a.host)
    if a.mode in ("perf", "all"):
        perf(a.host, a.runs)
    if a.mode in ("concurrency", "all"):
        concurrency(a.host, a.seconds, [int(x) for x in a.ramps.split(",")])
    print("\nRESULT:", "FAIL " + ", ".join(FAILS) if FAILS else "ALL PASS")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
