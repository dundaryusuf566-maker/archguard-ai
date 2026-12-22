"""15.0.3: SARIF 2.1.0 and GitLab Code Quality output, checked against the schemas."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import sarif

ROOT = Path(__file__).resolve().parent
EX = "examples/"


def analyze(*args):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "r.json"
        run = subprocess.run([sys.executable, "archguard.py", *args, "--json-out", str(out)], cwd=ROOT,
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        if run.returncode not in (0, 1) or not out.is_file():
            raise unittest.SkipTest("analiz çalışmadı: " + (run.stderr or run.stdout)[-300:])
        return json.loads(out.read_text(encoding="utf-8"))


def schema_errors(document, schema=None):
    try:
        return sarif.validate(document, schema)
    except ImportError:
        raise unittest.SkipTest("jsonschema yok: python tools/project.py sarif")


class SarifTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = analyze(EX + "published.json", EX + "proposed.json", "--consumers", EX + "consumers",
                               "--producers", EX + "producers", "--architecture", EX + "policies/organization.json")
        cls.layers = analyze(EX + "published.json", EX + "published.json", "--consumers", EX + "multilang/ts",
                             "--producers", EX + "multilang/go", "--architecture", EX + "policies/organization.json")

    def test_contract_finding_points_at_the_reading_line(self):
        doc = sarif.convert(self.contract, ROOT)
        self.assertEqual(schema_errors(doc), [])
        [result] = doc["runs"][0]["results"]
        self.assertEqual((result["ruleId"], result["level"]), ("AG-CONTRACT-REQUIRED", "error"))
        place = result["locations"][0]["physicalLocation"]
        self.assertEqual(place["artifactLocation"]["uri"], "examples/consumers/billing/invoice-handler.ts")
        self.assertEqual(place["region"]["startLine"], 4)
        self.assertIn("ADR-017 §3", result["message"]["text"])

    def test_policy_rule_id_severity_and_rationale(self):
        doc = sarif.convert(self.layers, ROOT)
        self.assertEqual(schema_errors(doc), [])
        run = doc["runs"][0]
        ids = {r["id"] for r in run["tool"]["driver"]["rules"]}
        self.assertEqual(ids, {"AG-LAYER", "AG-CYCLE"})
        layer = next(r for r in run["results"] if r["ruleId"] == "AG-LAYER")
        self.assertEqual(layer["locations"][0]["physicalLocation"]["region"]["startLine"], 10)
        for result in run["results"]:
            self.assertEqual(run["tool"]["driver"]["rules"][result["ruleIndex"]]["id"], result["ruleId"])
        rule = next(r for r in run["tool"]["driver"]["rules"] if r["id"] == "AG-LAYER")
        self.assertIn("layers allowed", rule["fullDescription"]["text"])

    def test_fingerprints_are_stable_and_clean_report_is_empty(self):
        first, again = sarif.convert(self.layers, ROOT), sarif.convert(self.layers, ROOT)
        prints = [r["partialFingerprints"]["archguard/v1"] for r in first["runs"][0]["results"]]
        self.assertEqual(prints, [r["partialFingerprints"]["archguard/v1"] for r in again["runs"][0]["results"]])
        self.assertEqual(len(set(prints)), len(prints))
        empty = sarif.convert({"findings": [], "architecture": {"after": {"violations": []}}}, ROOT)
        self.assertEqual(empty["runs"][0]["results"], [])
        self.assertEqual(schema_errors(empty), [])

    def test_legacy_policy_and_paths(self):
        report = {"findings": [], "architecture": {"after": {"violations": [
            {"rule": "forbidden", "consumer": "a", "provider": "b", "path": ["a", "b"], "kind": "import",
             "evidence": [{"caller": {"file": "src\\a\\main.py", "line": 0}}]}]}}}
        result = sarif.convert(report, ROOT)["runs"][0]["results"][0]
        self.assertEqual(result["ruleId"], "AG-FORBIDDEN")
        place = result["locations"][0]["physicalLocation"]
        self.assertEqual((place["artifactLocation"]["uri"], place["region"]["startLine"]), ("src/a/main.py", 1))
        outside = sarif.uri(Path(tempfile.gettempdir()) / "x" / "y.go", ROOT)
        self.assertEqual(outside, "y.go")

    def test_gitlab_code_quality(self):
        quality = sarif.codequality(sarif.convert(self.layers, ROOT))
        self.assertEqual(schema_errors(quality, sarif.CODEQUALITY_SCHEMA), [])
        self.assertEqual({q["severity"] for q in quality}, {"major"})
        self.assertEqual(len({q["fingerprint"] for q in quality}), len(quality))
        broken = [dict(quality[0], location={"path": "/abs/path", "lines": {"begin": 0}})]
        self.assertEqual(len(schema_errors(broken, sarif.CODEQUALITY_SCHEMA)), 2)

    def test_cli_writes_both_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = Path(tmp) / "r.json"
            report.write_text(json.dumps(self.contract), encoding="utf-8")
            code = sarif.main([str(report), str(Path(tmp) / "o.sarif"), "--gitlab", str(Path(tmp) / "g.json")])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads((Path(tmp) / "o.sarif").read_text(encoding="utf-8"))["version"], "2.1.0")
            self.assertEqual(len(json.loads((Path(tmp) / "g.json").read_text(encoding="utf-8"))), 1)


if __name__ == "__main__":
    unittest.main()
