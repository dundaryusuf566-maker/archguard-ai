"""12.2.3: a missing or damaged report is never published as a pass, and every result names its policy."""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import publish_report

ROOT = Path(__file__).resolve().parent
GOOD = {"result": "FAILED", "base": "a" * 40, "head": "b" * 40, "findings": [],
        "policy": {"id": "architecture.json", "schema": "legacy", "digest": "sha256:" + "c" * 64}}


class PublishReportTest(unittest.TestCase):
    def test_payload_starts_with_commits_and_policy(self):
        payload = publish_report.report_payload(GOOD, "team/repo", 7, 12)
        first, second = payload["details"].splitlines()[:2]
        self.assertEqual(first, f"AG87 {'a' * 40} {'b' * 40}")
        self.assertEqual(second, "Politika · architecture.json · sha256:cccccccccccc")
        self.assertEqual((payload["title"], payload["result"]), ("ArchGuard AI · PR #12", "FAILED"))
        versioned = dict(GOOD, policy={"id": "org", "version": 3, "digest": "sha256:" + "d" * 64})
        self.assertIn("Politika · org · sürüm 3 ·", publish_report.report_payload(versioned, "t/r", 7, 12)["details"])

    def test_broken_reports_are_refused(self):
        broken = [None, [], dict(GOOD, result="UNKNOWN"), dict(GOOD, result=None), dict(GOOD, head="HEAD"),
                  dict(GOOD, base="a" * 39), {k: v for k, v in GOOD.items() if k != "findings"},
                  {k: v for k, v in GOOD.items() if k != "policy"}, dict(GOOD, policy={"id": "x", "digest": "md5:1"}),
                  dict(GOOD, result="PASSED", findings=[{"contract": "x"}])]
        for report in broken:
            with self.assertRaises(ValueError, msg=repr(report)[:80]):
                publish_report.validate_report(report)

    def test_command_line_refuses_missing_or_corrupt_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            corrupt = Path(tmp) / "archguard.json"
            corrupt.write_text('{"result": "PASS', encoding="utf-8")
            for path in (Path(tmp) / "missing.json", corrupt):
                result = subprocess.run([sys.executable, str(ROOT / "publish_report.py"), str(path)],
                                        capture_output=True, text=True, encoding="utf-8", cwd=tmp)
                self.assertEqual(result.returncode, 2)
                self.assertIn("Rapor yayımlanmadı", result.stderr)


if __name__ == "__main__":
    unittest.main()
