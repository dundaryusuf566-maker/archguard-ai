import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import health_view
import observability as obs
import test_secure_store


def event(ms=50, outcome="clean", at=100):
    return dict(at=at, actor="private", report="secret",
                metrics=dict(ms=ms, cpu=21, rss=12, outcome=outcome, hits=1, misses=3))


class HealthTests(unittest.TestCase):
    def test_quota_boundaries(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "automation.json").write_text('{"requestLimit":100}', encoding="utf-8")
            state = root / "automation-state.json"
            self.assertEqual(obs.budget(root.joinpath, 0)["state"], "unknown")
            for n, expected in [(69, "ok"), (70, "near"), (74, "stop"), (75, "stop"),
                                (-1, "unknown"), (True, "unknown"), (None, "unknown")]:
                state.write_text(json.dumps({"requests": n}), encoding="utf-8")
                now = int(state.stat().st_mtime)
                self.assertEqual(obs.budget(root.joinpath, now)["state"], expected)
                self.assertEqual(obs.budget(root.joinpath, now+86400)["state"], "unknown")

    def test_alerts_and_window(self):
        data = obs.summarize([event(at=100-86400), event(), event(), event(), event(1200, "finding")],
                             100, {"state": "unknown"})
        self.assertEqual((data["scans"], data["errors"], data["flagged"], data["cache"]), (4, 0, 1, 25))
        self.assertEqual(data["p95"], 1200)
        self.assertIn("slow", data["alerts"])
        html = health_view.render(data)
        for word in ("private", "secret", "<script", "http://"):
            self.assertNotIn(word, html)
        self.assertIn("Kullanım bilinmiyor", html)
        failed = event(3000, "error")
        failed["metrics"]["rss"] = 1024
        data = obs.summarize([event()]*120 + [failed, failed], 100, {"state": "stop"})
        self.assertEqual(data["scans"], 100)
        self.assertEqual(data["p95"], 50)
        self.assertEqual(set(data["alerts"]), {"failure", "repeated", "memory", "quota_stop"})

    def test_vault_failures_and_scope(self):
        case = test_secure_store.SecureTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        vault, t = case.v, case.tokens
        with self.assertRaises(PermissionError):
            vault.execute(t["reviewer"], "panel")
        with self.assertRaises(PermissionError):
            vault.execute(t["reviewer"], "scan")
        self.assertEqual(vault.execute(t["operator"], "health")["scans"], 0)
        with self.assertRaises(FileNotFoundError):
            vault.execute(t["operator"], "scan")
        with patch.object(vault, "dispatch", return_value=dict(result="FAILED", cache=dict(hits=2, misses=0))):
            vault.execute(t["operator"], "scan")
        data = vault.execute(t["auditor"], "health")
        self.assertEqual((data["scans"], data["errors"], data["flagged"]), (2, 1, 1))
        self.assertNotIn("actor", json.dumps(data))
        other = case.create("one", "other", t)
        self.assertEqual(other.execute(t["admin"], "panel")["scans"], 0)
        case.now += 86400
        self.assertEqual(vault.execute(t["admin"], "health")["scans"], 0)
