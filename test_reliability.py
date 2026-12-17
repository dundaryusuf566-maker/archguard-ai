import subprocess
import unittest
from unittest.mock import patch

import health_view
import reliability as rel
from secure_store import Vault
import test_secure_store


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.case = test_secure_store.SecureTests()
        self.addCleanup(self.case.doCleanups)
        self.case.setUp()
        self.v = self.case.v
        self.token = self.case.tokens["operator"]
        self.ok = dict(result="PASSED", cache=dict(hits=1, misses=0))
        sleep = patch("reliability.time.sleep")
        self.sleep = sleep.start()
        self.addCleanup(sleep.stop)

    def reopen(self):
        self.v.db.close()
        self.v = Vault(self.case.home, "one", "alpha", self.case.master, lambda: self.case.now)
        self.addCleanup(self.v.db.close)

    def test_retry_rolls_back_partial_writes(self):
        attempts = []

        def flaky(action, item, metrics):
            self.assertEqual(rel.command_timeout.get(), 120)
            self.assertIsNone(self.v.read("cache", "partial"))
            attempts.append(item)
            if len(attempts) < 3:
                self.v.write("cache", "partial", [1])
                raise subprocess.TimeoutExpired("local", 120)
            return self.ok

        with patch.object(self.v, "dispatch", side_effect=flaky):
            self.v.execute(self.token, "scan")
        self.assertIsNone(rel.command_timeout.get())
        self.assertEqual(len(set(attempts)), 1)
        self.assertEqual(self.sleep.call_count, 2)
        data = self.v.execute(self.token, "health")
        self.assertEqual((data["scans"], data["errors"], data["rows"][0]["retries"]), (1, 0, 2))

    def test_circuit_is_persistent_and_scoped(self):
        with patch.object(self.v, "dispatch", side_effect=TimeoutError()) as run:
            for _ in range(3):
                with self.assertRaises(TimeoutError):
                    self.v.execute(self.token, "scan")
            self.assertEqual(run.call_count, 9)
        self.reopen()
        with self.assertRaises(rel.Paused) as paused:
            self.v.execute(self.token, "scan")
        self.assertEqual(paused.exception.seconds, 60)
        state = self.v.execute(self.token, "health")
        self.assertIn("open", state["alerts"])
        self.assertIn("Beklemede", health_view.render(state))
        self.assertEqual(state["scans"], 3)
        other = self.case.create("one", "beta", self.case.tokens)
        self.assertEqual(rel.status(other)["circuit"], "closed")
        self.case.now += 60
        self.assertEqual(rel.status(self.v)["circuit"], "half-open")
        with patch.object(self.v, "dispatch", side_effect=TimeoutError()) as run:
            with self.assertRaises(TimeoutError):
                self.v.execute(self.token, "scan")
            self.assertEqual(run.call_count, 1)
        self.assertEqual(rel.status(self.v)["retryAfter"], 60)
        self.case.now += 60
        with patch.object(self.v, "dispatch", return_value=self.ok):
            self.v.execute(self.token, "scan")
        self.assertEqual(rel.status(self.v)["circuit"], "closed")
        self.assertTrue(self.v.execute(self.token, "health")["rows"][-1]["probe"])

    def test_interruption_and_reauthorization(self):
        def stop(action, item, metrics):
            self.v.write("report", item, {"unfinished": True})
            raise KeyboardInterrupt()

        with patch.object(self.v, "dispatch", side_effect=stop), self.assertRaises(KeyboardInterrupt):
            self.v.execute(self.token, "scan")
        self.reopen()
        item = self.v.read("recovery", "scan")["pending"]
        self.assertIsNone(self.v.read("report", item))
        with self.assertRaises(PermissionError):
            self.v.execute(self.case.tokens["reviewer"], "scan")
        self.assertIn("interrupted", self.v.execute(self.token, "health")["alerts"])
        with patch.object(self.v, "dispatch", return_value=self.ok):
            self.v.execute(self.token, "scan")
        data = self.v.execute(self.token, "health")
        self.assertTrue(data["rows"][0]["restarted"])
        self.assertFalse(data["recovery"]["interrupted"])

    def test_only_derived_cache_can_be_replaced(self):
        from cryptography.exceptions import InvalidTag
        with self.v.db:
            for kind in ("cache", "report"):
                self.v.write(kind, "x", [1])
            self.v.db.execute("UPDATE data SET expires=expires+1 WHERE kind IN ('cache','report')")
        metrics = {"repairs": 0}
        cache = rel.ScanCache(self.v, metrics)
        self.assertIsNone(cache.read("cache", "x"))
        self.assertEqual(metrics["repairs"], 1)
        with self.assertRaises(InvalidTag):
            self.v.read("report", "x")
        with self.assertRaises(PermissionError):
            cache.read("report", "x")

    def test_permanent_failures_are_not_retried(self):
        for error in (ValueError(), FileNotFoundError(), PermissionError()):
            with patch.object(self.v, "dispatch", side_effect=error) as run:
                with self.assertRaises(type(error)):
                    self.v.execute(self.token, "scan")
                self.assertEqual(run.call_count, 1)
        self.sleep.assert_not_called()
        self.assertEqual(rel.status(self.v)["failures"], 0)
