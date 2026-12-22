import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from blast_radius import blast_radius, event_graph
from publish_report import summary


ROOT = Path(__file__).resolve().parent


class BlastRadiusTest(unittest.TestCase):
    def test_currency_change_with_discovered_downstream_services(self):
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "report.json"
            result = subprocess.run(
                [sys.executable, "archguard.py", "examples/published.json",
                 "examples/proposed.json", "--consumers", "examples/consumers",
                 "--producers", "examples/producers", "--json-out", str(report)],
                cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            finding, = json.loads(report.read_text(encoding="utf-8"))["findings"]
        self.assertEqual(finding["field"], "currency")
        self.assertEqual([hit["service"] for hit in finding["producers"]], ["payments"])
        impact = finding["impact"]
        self.assertEqual(impact["direct"], ["billing"])
        self.assertEqual(impact["potential"], {
            "invoice": ["billing", "invoice"], "reporting": ["billing", "reporting"],
            "ledger": ["billing", "invoice", "ledger"],
            "notifications": ["billing", "invoice", "ledger", "notifications"],
        })
        self.assertEqual(impact["degree"], {"billing": 1, "invoice": 2, "reporting": 2,
                                            "ledger": 3, "notifications": 4})
        self.assertEqual([(edge["publisher"]["service"], edge["publisher"]["line"],
                           edge["subscriber"]["service"], edge["subscriber"]["line"])
                          for edge in impact["edges"]],
                         [("payments", 6, "billing", 3), ("billing", 5, "invoice", 3),
                          ("billing", 5, "reporting", 3), ("invoice", 5, "ledger", 6),
                          ("ledger", 9, "notifications", 3)])
        self.assertIn("billing -> invoice", summary([finding]))
        self.assertNotIn("refunds", summary([finding]))
        self.assertIn("4. derece", summary([finding]))
        self.assertIn("handler.go:9 -> ", summary([finding]))
        self.assertIn("notify.ts:3", summary([finding]))

    def test_go_reader_without_typescript_and_without_false_positive_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "audit").mkdir()
            (root / "audit" / "audit.go").write_text('''package audit
import sdk "example.com/archguard/pilot/events"
func register() {
    sdk.Subscribe("urn:archguard:PaymentCompleted:v1", func(p map[string]string) {
        p["currency"] = "EUR"
        { p := map[string]string{}; println(p["currency"]) }
    })
    sdk.Subscribe("urn:archguard:PaymentCompleted:v1", func(p map[string]string) {
        println(p["currency"])
    })
    sdk.Subscribe("urn:archguard:PaymentCompleted:v2", func(p map[string]string) {
        println(p["currency"])
    })
}
''', encoding="utf-8")
            report = root / "report.json"
            result = subprocess.run([sys.executable, "archguard.py", "examples/published.json",
                                     "examples/proposed.json", "--go-root", folder,
                                     "--json-out", str(report)], cwd=ROOT, capture_output=True)
            self.assertEqual(result.returncode, 1, result.stderr)
            finding, = json.loads(report.read_text(encoding="utf-8"))["findings"]
            hit, = finding["consumers"]
            self.assertEqual((hit["service"], hit["subscriptionLine"], hit["line"]), ("audit", 8, 9))
            self.assertEqual(finding["impact"]["degree"], {"audit": 1})

    def test_ignore_shadowed_publisher_other_sdk_and_wrong_version(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "billing").mkdir()
            (root / "billing" / "handler.ts").write_text('''
import { subscribe, publish as emit } from "@archguard/events";
import { publish } from "other-sdk";
subscribe("payment", p => {
    console.log(p.currency);
    publish("invoice:v1", p);
    emit("invoice:v2", p);
});
function decoy(emit: Function) { emit("invoice:v1", {}); }
''', encoding="utf-8")
            (root / "invoice").mkdir()
            (root / "invoice" / "handler.ts").write_text('''
import { subscribe } from "@archguard/events";
subscribe("invoice:v1", i => console.log(i.currency));
''', encoding="utf-8")
            result = subprocess.run(["node", "consumer-analysis.cjs", "--graph", folder,
                                     "payment", "currency"], cwd=ROOT, check=True, capture_output=True)
            scan = json.loads(result.stdout)
            self.assertEqual([p["topic"] for p in scan["publications"]], ["invoice:v2"])
            self.assertFalse(event_graph(scan["publications"], scan["subscriptions"]))

    def test_cycles_duplicates_and_shortest_paths(self):
        finding = {"producers": [{"service": "payments"}],
                   "consumers": [{"service": name} for name in ("a", "a", "b")]}
        graph = {"a": ["c", "c", "payments"], "b": ["d"], "c": ["d"],
                 "d": ["e"], "e": ["c", "a"]}
        self.assertEqual(blast_radius(finding, graph), {
            "direct": ["a", "b"],
            "potential": {"c": ["a", "c"], "d": ["b", "d"], "e": ["b", "d", "e"]},
        })

    def test_no_field_reader_no_inferred_impact(self):
        finding = {"producers": [{"service": "payments"}], "consumers": []}
        self.assertEqual(blast_radius(finding, {"payments": ["billing"]}),
                         {"direct": [], "potential": {}})
