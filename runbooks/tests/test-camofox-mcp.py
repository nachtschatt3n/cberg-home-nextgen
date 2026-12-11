#!/usr/bin/env python3
"""Regression tests for runbooks/camofox-mcp.py (the camofox guard proxy).

The guard is the ONLY thing that keeps Claude Code sessions from acting as an
OpenClaw family agent, wiping a saved profile, or restarting the shared
browser for everyone. The camofox server itself enforces none of that: one
shared key, caller-asserted userId. So every rule is pinned here against a
fake camofox that records what actually reached it, and every refusal is
paired with an allowed control that DOES reach it, so a guard that blocks
everything (or a fake that sees nothing) fails the suite.
"""
import importlib.util
import json
import os
import sys
import threading
import unittest
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("camofox_mcp", os.path.join(HERE, "..", "camofox-mcp.py"))
cm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cm)

REAL_KEY = "real-key-xyz"
USER = "claude-mac"
SK = "cc-1-1"


class FakeCamofox:
    """Minimal camofox: /health, /tabs CRUD, tab actions, plus every
    dangerous route so we can prove the guard never forwards them."""

    def __init__(self):
        self.calls = []            # (method, path) that reached the server
        self.last_query = {}
        self.tabs = {}             # tabId -> {userId, listItemId}
        self.n = 0
        self.mem_used = 300
        self.accept_keys = {REAL_KEY}
        self.bodies = []           # (path, body) of every POST that reached the server
        self.drop_get_once = False
        fake = self

        class H(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _reply(self, status, doc):
                data = json.dumps(doc).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _do(self):
                ln = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(ln).decode()) if ln else {}
                u = urlsplit(self.path)
                q = parse_qs(u.query)
                fake.calls.append((self.command, u.path))
                fake.last_query = q
                if self.command == "POST":
                    fake.bodies.append((u.path, body))
                # Simulate the forward breaking AFTER the server received the
                # request: no response, connection closed.
                if body.get("drop") or (self.command == "GET" and u.path.endswith("/snapshot")
                                        and fake.drop_get_once):
                    fake.drop_get_once = False
                    self.close_connection = True
                    self.connection.shutdown(2)
                    return
                if u.path == "/health":
                    return self._reply(200, {"ok": True, "browserRunning": True,
                                             "activeSessions": 1, "activeTabs": len(fake.tabs),
                                             "memory": {"cgroup": {"usedMb": fake.mem_used, "capMb": 3584}}})
                auth = self.headers.get("Authorization", "")
                if auth.replace("Bearer ", "") not in fake.accept_keys:
                    return self._reply(401, {"error": "unauthorized"})
                segs = [s for s in u.path.split("/") if s]
                if self.command == "GET" and segs == ["tabs"]:
                    uid = (q.get("userId") or [None])[0]
                    return self._reply(200, {"running": True, "tabs": [
                        {"tabId": t, "listItemId": v["listItemId"], "url": "about:blank"}
                        for t, v in fake.tabs.items() if v["userId"] == uid]})
                if self.command == "POST" and segs == ["tabs"]:
                    fake.n += 1
                    tid = "tab-%04d-aaaa" % fake.n
                    fake.tabs[tid] = {"userId": body["userId"], "listItemId": body["sessionKey"]}
                    return self._reply(200, {"tabId": tid, "url": body.get("url")})
                if self.command == "DELETE" and len(segs) == 2 and segs[0] == "tabs":
                    fake.tabs.pop(segs[1], None)
                    return self._reply(200, {"ok": True})
                if self.command == "DELETE" and segs[:1] == ["sessions"] and segs[-1:] == ["storage_state"]:
                    for t in [t for t, v in fake.tabs.items() if v["userId"] == segs[1]]:
                        del fake.tabs[t]
                    return self._reply(200, {"ok": True, "removedPersisted": True})
                if self.command == "POST" and len(segs) == 3 and segs[2] == "click":
                    # body {"popups": n}: the page opens n popups in the opener's group
                    opener = fake.tabs.get(segs[1])
                    for _ in range(int(body.get("popups") or 0)):
                        fake.n += 1
                        fake.tabs["tab-%04d-pppp" % fake.n] = dict(opener)
                    return self._reply(200, {"ok": True})
                return self._reply(200, {"ok": True, "echo": u.path})

            do_GET = do_POST = do_DELETE = _do

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.srv.daemon_threads = True
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]

    def add_foreign_tab(self, user, sk):
        self.n += 1
        tid = "tab-%04d-ffff" % self.n
        self.tabs[tid] = {"userId": user, "listItemId": sk}
        return tid

    def reached(self, method, path_prefix):
        return [c for c in self.calls if c[0] == method and c[1].startswith(path_prefix)]


class RotatingUpstream(cm.StaticUpstream):
    def __init__(self, host, port, keys):
        super().__init__(host, port, keys[0])
        self._keys = list(keys)

    def key(self, refresh=False):
        if refresh and len(self._keys) > 1:
            self._keys.pop(0)
        return self._keys[0]


class GuardTest(unittest.TestCase):
    def setUp(self):
        self.fake = FakeCamofox()
        self.token = "local-token"
        up = cm.StaticUpstream("127.0.0.1", self.fake.port, REAL_KEY)
        self.guard = cm.Guard(up, USER, SK, self.token, max_tabs=2, mem_limit_mb=2200)
        self.srv = cm.start_guard_server(self.guard)
        self.base = "http://127.0.0.1:%d" % self.srv.server_address[1]

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.fake.srv.shutdown()
        self.fake.srv.server_close()

    def req(self, method, path, body=None, token=None):
        data = json.dumps(body).encode() if body is not None else None
        r = urllib.request.Request(self.base + path, data=data, method=method)
        r.add_header("Authorization", "Bearer " + (token or self.token))
        if data is not None:
            r.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(r, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode() or "null")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "null")

    def create(self, user=USER, sk=SK):
        return self.req("POST", "/tabs", {"userId": user, "sessionKey": sk, "url": "https://example.org"})

    # --- auth --------------------------------------------------------------
    def test_local_token_required_and_real_key_injected(self):
        st, doc = self.req("GET", "/health", token="wrong")
        self.assertEqual(st, 401)
        self.assertEqual(self.fake.calls, [], "a bad local token must not reach camofox")
        st, doc = self.create()
        self.assertEqual(st, 200, doc)        # control: the real key was injected and accepted
        self.assertTrue(doc["tabId"])

    def test_key_refreshed_once_on_upstream_401(self):
        self.fake.accept_keys = {"new-key"}
        self.guard.up = RotatingUpstream("127.0.0.1", self.fake.port, ["old-key", "new-key"])
        st, doc = self.create()
        self.assertEqual(st, 200, doc)

    # --- identity pinning ----------------------------------------------------
    def test_userid_pinned(self):
        for other in ("main", "juno-andrea", "claude-other", None):
            st, doc = self.create(user=other)
            self.assertEqual(st, 403, (other, doc))
            self.assertEqual(doc["code"], "user_pinned")
        self.assertEqual(self.fake.reached("POST", "/tabs"), [])

    def test_sessionkey_pinned(self):
        st, doc = self.create(sk="default")
        self.assertEqual((st, doc["code"]), (403, "session_pinned"))
        self.assertEqual(self.fake.reached("POST", "/tabs"), [])

    def test_constructor_refuses_non_claude_ids(self):
        for bad in ("main", "mcp-123", "Claude-mac", "claude-", "claude-" + "x" * 50):
            with self.assertRaises(ValueError, msg=bad):
                cm.Guard(self.guard.up, bad, SK, "t")
        cm.Guard(self.guard.up, "claude-ha-agent", SK, "t")   # control: a valid id is accepted

    # --- tab cap and ownership ------------------------------------------------
    def test_tab_cap(self):
        self.assertEqual(self.create()[0], 200)
        st, doc = self.create()
        self.assertEqual(st, 200)
        st3, doc3 = self.create()
        self.assertEqual((st3, doc3["code"]), (429, "tab_cap"))
        self.assertEqual(len(self.fake.reached("POST", "/tabs")), 2)
        # closing one frees a slot
        self.assertEqual(self.req("DELETE", "/tabs/%s?userId=%s" % (doc["tabId"], USER))[0], 200)
        self.assertEqual(self.create()[0], 200)

    def test_cap_counts_only_this_session(self):
        # Another Mac session (same userId, other sessionKey) holds 2 tabs: not ours to count.
        self.fake.add_foreign_tab(USER, "cc-other")
        self.fake.add_foreign_tab(USER, "cc-other")
        self.assertEqual(self.create()[0], 200)

    def test_cannot_touch_other_sessions_tabs(self):
        theirs = self.fake.add_foreign_tab(USER, "cc-other")
        openclaw = self.fake.add_foreign_tab("main", "agent:main:telegram:direct:1")
        for tid in (theirs, openclaw):
            st, doc = self.req("GET", "/tabs/%s/snapshot?userId=%s" % (tid, USER))
            self.assertEqual((st, doc["code"]), (403, "not_your_tab"))
            st, doc = self.req("DELETE", "/tabs/%s?userId=%s" % (tid, USER))
            self.assertEqual((st, doc["code"]), (403, "not_your_tab"))
        self.assertIn(theirs, self.fake.tabs)
        self.assertEqual(self.fake.reached("DELETE", "/tabs/"), [])
        # control: our own tab works through the same routes
        mine = self.create()[1]["tabId"]
        self.assertEqual(self.req("GET", "/tabs/%s/snapshot?userId=%s" % (mine, USER))[0], 200)
        self.assertEqual(self.req("POST", "/tabs/%s/click" % mine, {"userId": USER, "ref": "e1"})[0], 200)

    def test_list_filters_to_this_session(self):
        self.fake.add_foreign_tab(USER, "cc-other")
        mine = self.create()[1]["tabId"]
        st, doc = self.req("GET", "/tabs?userId=" + USER)
        self.assertEqual(st, 200)
        self.assertEqual([t["tabId"] for t in doc["tabs"]], [mine])

    def test_popup_in_our_group_is_ours(self):
        popup = self.fake.add_foreign_tab(USER, SK)   # server put a popup in our group
        self.assertEqual(self.req("GET", "/tabs/%s/snapshot?userId=%s" % (popup, USER))[0], 200)

    # --- memory gate ----------------------------------------------------------
    def test_memory_gate(self):
        self.fake.mem_used = 2500
        st, doc = self.create()
        self.assertEqual((st, doc["code"]), (503, "memory_high"))
        self.assertEqual(self.fake.reached("POST", "/tabs"), [])
        self.fake.mem_used = 900                       # control
        self.assertEqual(self.create()[0], 200)

    # --- blocked routes -------------------------------------------------------
    def test_dangerous_routes_never_forwarded(self):
        mine = self.create()[1]["tabId"]
        before = list(self.fake.calls)
        cases = [
            ("DELETE", "/sessions/%s" % USER, None),
            ("DELETE", "/sessions/main", None),
            ("DELETE", "/sessions/main/storage_state", None),
            ("GET", "/sessions/main/storage_state", None),
            ("GET", "/sessions/%s/storage_state" % USER, None),
            ("POST", "/sessions/%s/cookies" % USER, {"cookies": []}),
            ("POST", "/sessions/%s/local-storage" % USER, {"origins": []}),
            ("POST", "/pressure/cleanup", {"dryRun": False}),
            ("POST", "/stop", {}),
            ("POST", "/start", {}),
            ("DELETE", "/tabs/group/%s?userId=%s" % (SK, USER), None),
            ("POST", "/tabs/open", {"userId": USER, "url": "x"}),
            ("POST", "/tabs/%s/cookies" % mine, {"userId": USER}),
            ("POST", "/act", {"userId": USER}),
            ("GET", "/snapshot?userId=" + USER, None),
            ("GET", "/openapi.json", None),
        ]
        for method, path, body in cases:
            st, doc = self.req(method, path, body)
            self.assertEqual(st, 403, (method, path, doc))
        self.assertEqual(self.fake.calls, before, "a blocked route reached camofox")

    def test_forwarded_path_is_rebuilt(self):
        mine = self.create()[1]["tabId"]
        before = len(self.fake.calls)
        # repeated userId: guard checks the first, and must forward exactly one (ours)
        st, _ = self.req("GET", "/tabs/%s/snapshot?userId=%s&userId=main&format=text" % (mine, USER))
        self.assertEqual(st, 200)
        self.assertEqual(self.fake.calls[before:], [("GET", "/tabs/%s/snapshot" % mine)])
        self.assertEqual(self.fake.last_query.get("userId"), [USER])
        self.assertEqual(self.fake.last_query.get("format"), ["text"])
        # traversal and double slashes never reach camofox
        for path in ("/tabs/%s/../../sessions/main?userId=%s" % (mine, USER),
                     "/health/../sessions/main",
                     "//sessions/main"):
            st, doc = self.req("DELETE", path)
            self.assertEqual(st, 403, path)
        self.assertEqual(len(self.fake.calls), before + 1)

    # --- review findings 2026-12-11 ---------------------------------------
    def test_popups_are_capped_after_every_action(self):
        a = self.create()[1]["tabId"]
        st, doc = self.req("POST", "/tabs/%s/click" % a, {"userId": USER, "ref": "e1", "popups": 5})
        self.assertEqual(st, 200)
        self.assertIn("guardNote", doc)
        mine = [t for t, v in self.fake.tabs.items() if v["listItemId"] == SK]
        self.assertEqual(len(mine), 2, "popups must be closed down to max_tabs")
        self.assertIn(a, mine, "the tab acted on is never the one closed")
        # control: an action that opens nothing closes nothing
        st, doc = self.req("POST", "/tabs/%s/click" % a, {"userId": USER, "ref": "e1"})
        self.assertNotIn("guardNote", doc)

    def test_post_never_repeated_after_drop(self):
        a = self.create()[1]["tabId"]
        st, doc = self.req("POST", "/tabs/%s/click" % a, {"userId": USER, "ref": "e1", "drop": True})
        self.assertEqual((st, doc["code"]), (502, "upstream_dropped"))
        clicks = [b for pth, b in self.fake.bodies if pth.endswith("/click")]
        self.assertEqual(len(clicks), 1, "a click that may have run must not be sent twice")

    def test_get_retried_after_drop(self):
        a = self.create()[1]["tabId"]
        self.fake.drop_get_once = True
        st, _ = self.req("GET", "/tabs/%s/snapshot?userId=%s" % (a, USER))
        self.assertEqual(st, 200)
        self.assertEqual(len(self.fake.reached("GET", "/tabs/%s/snapshot" % a)), 2)

    def test_create_forwards_only_url(self):
        self.req("POST", "/tabs", {"userId": USER, "sessionKey": SK, "url": "https://example.org", "trace": True})
        body = [b for pth, b in self.fake.bodies if pth == "/tabs"][-1]
        self.assertEqual(sorted(body), ["sessionKey", "url", "userId"])

    def test_ephemeral_shutdown_deletes_own_profile_only(self):
        theirs = self.fake.add_foreign_tab("main", "agent:main")
        self.create()
        self.assertEqual(self.guard.shutdown(), 1)
        self.assertEqual(self.fake.reached("DELETE", "/sessions/"), [("DELETE", "/sessions/%s/storage_state" % USER)])
        self.assertIn(theirs, self.fake.tabs)

    def test_unused_session_shutdown_touches_nothing(self):
        before = list(self.fake.calls)
        self.guard.shutdown()
        self.assertEqual(self.fake.calls, before)

    def test_close_own_tabs_only(self):
        theirs = self.fake.add_foreign_tab(USER, "cc-other")
        a = self.create()[1]["tabId"]
        b = self.create()[1]["tabId"]
        self.assertEqual(self.guard.close_own_tabs(), 2)
        self.assertNotIn(a, self.fake.tabs)
        self.assertNotIn(b, self.fake.tabs)
        self.assertIn(theirs, self.fake.tabs)


class SlotTest(unittest.TestCase):
    """Mac-wide limit on browsing sessions, shared through flock'd files."""

    def setUp(self):
        import tempfile
        self.dir = tempfile.mkdtemp(prefix="camofox-slots-")
        self.fake = FakeCamofox()

    def tearDown(self):
        self.fake.srv.shutdown()
        self.fake.srv.server_close()

    def guard(self, uid, pool):
        up = cm.StaticUpstream("127.0.0.1", self.fake.port, REAL_KEY)
        return cm.Guard(up, uid, "cc-" + uid[-3:], "t", slots=pool)

    def create(self, g):
        body = json.dumps({"userId": g.user_id, "sessionKey": g.session_key, "url": "x"}).encode()
        try:
            return g.handle("POST", "/tabs", body, "Bearer t")[0]
        except cm.GuardError as e:
            return e.code

    def test_mac_slot_limit_and_release(self):
        a = self.guard("claude-saaa", cm.SlotPool(self.dir, 1, None))
        b = self.guard("claude-sbbb", cm.SlotPool(self.dir, 1, None))
        self.assertEqual(self.create(a), 200)
        self.assertEqual(self.create(b), "mac_sessions_busy")
        self.assertEqual(len(self.fake.reached("POST", "/tabs")), 1)
        tid = next(iter(a.own_tabs))
        a.handle("DELETE", "/tabs/%s?userId=%s" % (tid, a.user_id), b"", "Bearer t")
        self.assertFalse(a.slots.held(), "closing the last tab releases the slot")
        self.assertEqual(self.create(b), 200)

    def test_failed_create_releases_slot(self):
        a = self.guard("claude-saaa", cm.SlotPool(self.dir, 1, None))
        self.fake.mem_used = 3000
        self.assertEqual(self.create(a), "memory_high")
        self.assertFalse(a.slots.held())

    def test_named_profile_is_exclusive(self):
        a = self.guard("claude-shop", cm.SlotPool(self.dir, 2, "claude-shop"))
        b = self.guard("claude-shop", cm.SlotPool(self.dir, 2, "claude-shop"))
        self.assertEqual(self.create(a), 200)
        self.assertEqual(self.create(b), "profile_in_use")
        c = self.guard("claude-sccc", cm.SlotPool(self.dir, 2, None))   # control: another id still fits
        self.assertEqual(self.create(c), 200)


if __name__ == "__main__":
    unittest.main(verbosity=1)
