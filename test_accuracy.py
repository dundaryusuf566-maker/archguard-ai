"""Stage 11.6: labelled accuracy dataset, regression gate and coverage states."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import accuracy
import erosion

ROOT = Path(__file__).resolve().parent
BASELINE = json.loads((ROOT / "examples/accuracy/baseline.json").read_text(encoding="utf-8"))
LEGACY = json.loads((ROOT / "examples/architecture.json").read_bytes())


class DatasetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = accuracy.measure()

    def measured(self):
        return [c for c in self.result["cases"] if c["outcome"] != "unavailable"]

    def test_every_language_has_positive_negative_and_ambiguous_cases(self):
        data = accuracy.load(accuracy.DATASET)
        for language in data["languages"]:
            labels = {c["label"] for c in data["cases"] if c["language"] == language}
            self.assertEqual(labels, {"positive", "negative", "ambiguous"}, language)
        protocols = {(c["protocol"], c["breaking"]) for c in data["api"]["cases"]}
        for protocol in ("protobuf", "openapi", "graphql"):
            self.assertEqual({b for p, b in protocols if p == protocol}, {True, False}, protocol)

    def test_no_known_critical_case_passes_silently(self):
        if self.result["unavailable"]:
            print("\nÖlçülemeyen diller:", self.result["unavailable"], file=sys.stderr)
        self.assertTrue(self.measured(), "Hiçbir dil ölçülemedi")
        self.assertEqual(self.result["critical"] and [c for c in self.result["critical"]
                                                      if next(x for x in self.result["cases"] if x["id"] == c)
                                                      ["outcome"] != "unavailable"], [])
        self.assertFalse([c["id"] for c in self.measured() if c["outcome"] == "silent"])

    def test_no_regression_against_recorded_baseline(self):
        worse, _ = accuracy.regressions(self.result, BASELINE)
        self.assertEqual([w for w in worse if w["after"] != "unavailable"], [])
        self.assertEqual(self.result["unlabelled"], [])

    def test_report_formats(self):
        text = "\n".join(accuracy.lines(self.result))
        self.assertIn("Toplam · DP", text)
        page = accuracy.render_html(self.result)
        self.assertIn("ArchGuard doğruluk ölçümü", page)
        self.assertIn("py-pub-dynamic", page)


class HarnessTest(unittest.TestCase):
    CASES = [
        {"id": "p", "language": "x", "kind": "event-publish", "service": "a", "label": "positive",
         "target": "t", "file": "x/a/f", "line": 10, "critical": True},
        {"id": "n", "language": "x", "kind": "event-publish", "service": "a", "label": "negative",
         "target": "decoy", "file": "x/a/f", "line": 20},
        {"id": "d", "language": "x", "kind": "event-publish", "service": "a", "label": "ambiguous",
         "file": "x/a/f", "line": 30, "critical": True},
    ]

    def item(self, target, line):
        return dict(kind="event-publish", service="a", target=target, file="x/a/f", line=line)

    def test_outcomes(self):
        perfect, extra = accuracy.evaluate("x", self.CASES, [self.item("t", 11), self.item("", 30)], 3)
        self.assertEqual((perfect, extra), ({"p": "tp", "d": "flagged", "n": "clean"}, []))
        bad, extra = accuracy.evaluate("x", self.CASES, [self.item("t", 40), self.item("decoy", 20)], 3)
        self.assertEqual(bad, {"p": "fn", "d": "silent", "n": "fp"})
        self.assertEqual([i["target"] for i in extra], ["t"])

    def test_regressions_are_detected(self):
        before = {"cases": [{"id": "p", "outcome": "tp"}, {"id": "d", "outcome": "flagged"}]}
        after = {"cases": [{"id": "p", "outcome": "fn"}, {"id": "d", "outcome": "flagged"}]}
        worse, missing = accuracy.regressions(after, before)
        self.assertEqual(worse, [{"id": "p", "before": "tp", "after": "fn"}])
        self.assertEqual(missing, [])

    def test_markers_must_match_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "python" / "a").mkdir(parents=True)
            (folder / "python" / "a" / "x.py").write_text("x = 1  # ACC[known]\ny = 2  # ACC[orphan]\n", encoding="utf-8")
            (folder / "expected.json").write_text(json.dumps({
                "version": 1, "lineTolerance": 3, "languages": {"python": {"root": "python", "internalPrefixes": []}},
                "cases": [{"id": "known", "language": "python", "kind": "http", "service": "a",
                           "label": "positive", "target": "h"}]}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "orphan"):
                accuracy.load(folder)


class CoverageTest(unittest.TestCase):
    def scan(self, *edges, unresolved=()):
        data = {"subscriptions": [], "publications": [], "unresolved": list(unresolved)}
        for number, (consumer, provider, topic) in enumerate(edges, start=1):
            for key, service in (("subscriptions", consumer), ("publications", provider)):
                data[key].append(dict(service=service, topic=topic, file=service + ".ts", line=number))
        return [data]

    def test_compliance_states_and_explicit_denominator(self):
        full = erosion.inspect(self.scan(("billing", "payments", "a")), LEGACY)
        self.assertEqual((full["compliance"], full["coverage"]["ratio"]), ("full", 100))
        self.assertIn("çözümlenen + çözümlenemeyen", full["coverage"]["denominator"])
        gap = dict(service="billing", file="billing.ts", line=9, kind="event", role="publish", reason="dynamic-topic")
        partial = erosion.inspect(self.scan(("billing", "payments", "a"), unresolved=[gap]), LEGACY)
        self.assertEqual(partial["compliance"], "partial")
        self.assertEqual((partial["coverage"]["resolved"], partial["coverage"]["candidates"]), (1, 2))
        self.assertEqual(partial["coverage"]["servicesWithGaps"], ["billing"])
        self.assertEqual(partial["unresolvedReferences"][0]["role"], "publish")
        self.assertIn("tam uyum doğrulanamadı", "\n".join(erosion.lines({"after": partial})))
        orphan = erosion.inspect(self.scan(("billing", "payments", "a")) + [
            {"subscriptions": [dict(service="ledger", topic="nobody", file="l.ts", line=1)], "publications": []}],
            LEGACY)
        self.assertEqual(orphan["compliance"], "partial")
        self.assertEqual(erosion.inspect(self.scan(("notifications", "billing", "a")), LEGACY)["compliance"],
                         "violations")
        self.assertEqual(erosion.inspect(self.scan(), LEGACY)["compliance"], "unmeasured")

    def test_require_coverage_fails_on_a_critical_service_gap(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog = Path(tmp, "catalog.json")
            catalog.write_text(json.dumps({"orders": {"team": "Sipariş", "criticality": "critical"},
                                           "shipping": {"team": "Lojistik", "criticality": "standard"}}),
                               encoding="utf-8")
            policy = Path(tmp, "policy.json")
            policy.write_text(json.dumps({"layers": {"orders": "app", "shipping": "app"}, "allows": {"app": ["app"]},
                                          "forbidden": [], "hosts": {"shipping.acc": "shipping"}}), encoding="utf-8")
            source = Path(tmp, "src", "orders")
            source.mkdir(parents=True)
            (source / "app.py").write_text(
                "import requests\nfrom archguard.events import publish\n\n\n"
                "def forward(topic, payload):\n    publish(topic, payload)\n"
                "    requests.get('https://shipping.acc/quote')\n", encoding="utf-8")
            command = [sys.executable, "archguard.py", "examples/published.json", "examples/published.json",
                       "--python-root", str(source.parent), "--architecture", str(policy),
                       "--catalog", str(catalog)]
            loose = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
            strict = subprocess.run(command + ["--require-coverage"], cwd=ROOT, capture_output=True, text=True,
                                    encoding="utf-8")
        self.assertEqual(loose.returncode, 0, loose.stderr)
        self.assertIn("tam uyum doğrulanamadı", loose.stdout)
        self.assertIn("Kritik serviste çözümlenemeyen bağlantı · orders", loose.stdout)
        self.assertEqual(strict.returncode, 1, strict.stdout + strict.stderr)
        self.assertIn("Kapsam şartı karşılanmadı", strict.stdout)


if __name__ == "__main__":
    unittest.main()
