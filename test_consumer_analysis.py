import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class ConsumerAnalysisTest(unittest.TestCase):
    def analyze(self, proposed):
        return subprocess.run(
            [sys.executable, "archguard.py", "examples/published.json", proposed,
             "--consumers", "examples/consumers"],
            cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
        )

    def test_only_payment_consumer_is_reported(self):
        result = self.analyze("examples/proposed.json")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("billing |", result.stdout)
        self.assertIn("invoice-handler.ts:4", result.stdout)
        self.assertNotIn("refund", result.stdout)

    def test_unchanged_schema_has_no_consumer_warning(self):
        result = self.analyze("examples/published.json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("invoice-handler", result.stdout)
