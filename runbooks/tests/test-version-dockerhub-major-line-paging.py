#!/usr/bin/env python3
"""Regression test: the Docker Hub major-line query follows pagination.

n8nio/n8n had its running tag 2.49.9 on page 3 of `name=2.`; only page 1 was
read, so the resolver answered with the 1.123.x line and the suspect-answer
veto held the whole version section open (F-e4525ad8).

Run: python3 runbooks/tests/test-version-dockerhub-major-line-paging.py
"""

import contextlib
import importlib.util
import os
import unittest
from unittest import mock

os.environ.setdefault("_MISE_ACTIVATED", "1")  # skip the mise re-exec on import

_HERE = os.path.dirname(os.path.abspath(__file__))
_SCRIPT = os.path.join(_HERE, "..", "check-all-versions.py")
_spec = importlib.util.spec_from_file_location("check_all_versions", _SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

BASE = "https://hub.docker.com/v2/repositories/n8nio/n8n/tags"


class _Resp:
    status_code = 200

    def __init__(self, names, nxt=None):
        self._body = {"results": [{"name": n} for n in names], "next": nxt}

    def json(self):
        return self._body


class MajorLinePaging(unittest.TestCase):
    def _run(self, pages, current="2.49.9"):
        """pages: list of tag lists for the name=2. query."""
        calls = []

        def fake(_sess, url, **_kw):
            calls.append(url)
            if "name=2." not in url:
                return _Resp(["1.123.111"])
            n = int(url.rsplit("page=", 1)[1]) if "&page=" in url else 1
            nxt = f"{BASE}?page_size=100&name=2.&page={n + 1}" if n < len(pages) else None
            return _Resp(pages[n - 1], nxt)

        c = _mod.VersionChecker(os.path.join(_HERE, "..", ".."))
        with mock.patch.object(_mod, "_get_retry_429", fake), \
                mock.patch.object(_mod, "_dockerhub_auth_header", lambda: {}), \
                mock.patch.object(_mod, "_dockerhub_serialized", contextlib.nullcontext), \
                mock.patch.object(_mod.time, "sleep", lambda _s: None):
            return c._dockerhub_tags("n8nio/n8n", current), calls

    def test_running_tag_on_page_three_is_found(self):
        tags, _ = self._run([["2.50.17"], ["2.50.1"], ["2.49.9"], ["2.40.0"]])
        self.assertIn("2.49.9", tags)

    def test_stops_once_the_running_tag_is_seen(self):
        tags, calls = self._run([["2.49.9"], ["2.40.0"]])
        self.assertNotIn("2.40.0", tags)
        self.assertEqual(sum("name=2." in u for u in calls), 1)

    def test_digest_suffix_on_the_running_tag_is_ignored(self):
        _, calls = self._run([["2.49.9"], ["2.40.0"]], "2.49.9@sha256:abc")
        self.assertEqual(sum("name=2." in u for u in calls), 1)

    def test_paging_is_bounded(self):
        _, calls = self._run([["2.50.0"]] * 50)
        self.assertEqual(sum("name=2." in u for u in calls),
                         _mod.VersionChecker._MAJOR_LINE_MAX_PAGES)


if __name__ == "__main__":
    unittest.main()
