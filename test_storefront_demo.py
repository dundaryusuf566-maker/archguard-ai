"""Tur 7: the English storefront demo (archguard demo --storefront) reproduces its three findings."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import storefront_demo  # noqa: E402


class StorefrontDemoTest(unittest.TestCase):
    def test_pull_request_fails_with_three_findings(self):
        with tempfile.TemporaryDirectory() as folder:
            out = storefront_demo.run(Path(folder))
            report = json.loads((out / "report.json").read_text(encoding="utf-8"))
            self.assertEqual(storefront_demo.findings(report), storefront_demo.EXPECTED)
            places = {(c["service"], c["file"], c["line"]) for f in report["findings"] for c in f["consumers"]}
            self.assertIn(("loyalty", "services/loyalty/src/main/kotlin/storefront/loyalty/LoyaltyListener.kt", 11),
                          places)
            self.assertIn(("shipping", "services/shipping/src/handler.ts", 6), places)
            teams = [alert["team"] for alert in report["review"]["teams"]]
            self.assertTrue((out / "dashboard.html").is_file() and (out / "report.sarif").is_file())
            sarif = json.loads((out / "report.sarif").read_text(encoding="utf-8"))
            self.assertEqual(len(sarif["runs"][0]["results"]), 3)
            self.assertEqual(teams, ["Finance", "Fulfillment", "Growth"])

    def test_repository_has_two_commits_and_a_branch(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = storefront_demo.prepare(Path(folder) / "storefront")
            log = subprocess.run(["git", "log", "--format=%s", "main..HEAD"], cwd=repo, capture_output=True,
                                 text=True, check=True).stdout.split("\n")
            self.assertEqual(log[0], "Send totalAmount as text so no precision is lost")
            self.assertFalse(subprocess.run(["git", "status", "--porcelain"], cwd=repo, capture_output=True,
                                            text=True, check=True).stdout.strip())


if __name__ == "__main__":
    unittest.main()
