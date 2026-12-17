import contextlib
import io
import json
import subprocess
import unittest
from unittest.mock import patch

from tools import readiness
from workspace_analysis import Cache


class ReadinessTests(unittest.TestCase):
    def test_environment_probe_keeps_git_usable(self):
        self.assertTrue(readiness.resilience()["environmentProbe"])
        subprocess.run(["git", "--version"], check=True, capture_output=True)
        subprocess.run(["git", "config", "--list", "--name-only"], check=True, capture_output=True)

    def test_small_git_tree(self):
        result = readiness.stress(12)
        self.assertEqual((result["files"], result["edges"], result["reachable"]), (36, 11, 11))
        for invalid in (1, 5001):
            with self.assertRaises(ValueError):
                readiness.stress(invalid)

    def test_failure_does_not_disclose_output(self):
        with contextlib.redirect_stdout(io.StringIO()):
            for exc in (ValueError("private"), subprocess.CalledProcessError(2, "private", stderr=b"private"),
                        FileNotFoundError("private"), subprocess.TimeoutExpired("private", 1)):
                def fail():
                    raise exc
                row = readiness.check("failure", fail)
                self.assertNotEqual(row["status"], "passed")
                self.assertNotIn("private", json.dumps(row))

    def test_workers_and_failed_build(self):
        with self.assertRaises(ValueError):
            Cache(None, workers=0)
        with self.assertRaises(ValueError):
            readiness.run_all(5, 10)
        with patch.object(readiness, "hygiene", return_value={}), patch.object(readiness, "resilience", return_value={}), \
                patch.object(readiness.builds, "product", side_effect=FileNotFoundError), \
                patch.object(readiness, "fixtures", return_value=[]), patch.object(readiness, "stress", return_value={}), \
                patch.object(readiness, "regression", return_value={}), contextlib.redirect_stdout(io.StringIO()):
            report = readiness.run_all(2, 10)
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["checks"][-1]["status"], "passed")
