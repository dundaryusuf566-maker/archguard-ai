import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class PullRequestTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.git("init", "-b", "main")
        self.contracts = self.repo / "contracts"
        self.contracts.mkdir()
        self.payment = self.contracts / "payment.json"
        shutil.copy(ROOT / "examples/published.json", self.payment)
        self.commit()
        self.git("checkout", "-b", "feature")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "commit.gpgsign=false", *args],
                       cwd=self.repo, capture_output=True, check=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-m", "fixture")

    def analyze(self, *options):
        return subprocess.run([sys.executable, str(ROOT / "archguard.py"), "pr", "--base", "main",
                               "--consumers", str(ROOT / "examples/consumers"), *options],
                              cwd=self.repo, capture_output=True, text=True)

    def test_go_publisher_to_typescript_consumer(self):
        producers = self.repo / "producers"
        shutil.copytree(ROOT / "examples/producers", producers)
        decoy = producers / "payments" / "decoy.go"
        decoy.write_text('''package payments
import bus "example.com/archguard/pilot/events"
func unrelated() {
    bus.Publish("urn:archguard:RefundCompleted:v1", nil)
    bus := struct{ Publish func(string, map[string]string) }{}
    bus.Publish("urn:archguard:PaymentCompleted:v1", nil)
}
''', encoding="utf-8")
        shutil.copy(ROOT / "examples/proposed.json", self.payment)
        self.commit()
        report = self.repo / ".git" / "report.json"
        result = self.analyze("--producers", str(producers), "--json-out", str(report))
        self.assertEqual(result.returncode, 1, result.stderr)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["result"], "FAILED")
        finding, = data["findings"]
        self.assertEqual(finding["field"], "currency")
        self.assertEqual(finding["producers"][0]["line"], 6)
        self.assertEqual(finding["consumers"][0]["line"], 4)
        self.assertIn("publisher.go:6", result.stdout)
        self.assertIn("invoice-handler.ts:4", result.stdout)
        self.assertNotIn("decoy.go", result.stdout)
        shutil.copy(ROOT / "examples/published.json", self.payment)
        self.commit()
        result = self.analyze("--producers", str(producers), "--json-out", str(report))
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(report.read_text(encoding="utf-8"))
        self.assertEqual(data["result"], "PASSED")
        self.assertEqual(data["findings"], [])
        self.assertNotIn("publisher.go", result.stdout)

    def test_divergent_target_multiple_changes_and_dirty_worktree(self):
        self.git("checkout", "main")
        self.payment.unlink()
        self.commit()
        self.git("checkout", "feature")
        shutil.copy(ROOT / "examples/proposed.json", self.payment)
        schema = json.loads(self.payment.read_text())
        schema["$id"] = "urn:archguard:Other:v1"
        (self.contracts / "other.json").write_text(json.dumps(schema))
        self.commit()
        shutil.copy(ROOT / "examples/published.json", self.payment)
        result = self.analyze()
        self.assertEqual(result.returncode, 1, result.stderr)
        for finding in ("contracts/payment.json", "invoice-handler.ts:4", "contracts/other.json"):
            self.assertIn(finding, result.stdout)
        self.assertNotIn("refund-handler", result.stdout)

    def test_rename_delete_and_invalid_input(self):
        moved = self.contracts / "payment v1.json"
        self.payment.rename(moved)
        self.commit()
        result = self.analyze()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(moved.name, result.stdout)
        moved.write_text("{")
        self.commit()
        result = self.analyze()
        self.assertEqual(result.returncode, 2)
        self.assertIn(moved.name, result.stderr)
        moved.unlink()
        self.commit()
        self.assertEqual(self.analyze().returncode, 1)
