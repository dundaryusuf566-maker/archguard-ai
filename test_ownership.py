import tempfile
import unittest
from pathlib import Path

from ownership import alert_plan, load_catalog, review_plan
from publish_report import summary
from prepare_alerts import prepare


def finding(degrees):
    return {"contract": "payment", "path": "payment.json", "change": "removed",
            "field": "currency", "rule": "ADR-017", "consumers": [],
            "producers": [{"service": "payments", "file": "publish.go", "line": 6}],
            "impact": {"degree": degrees}}


class OwnershipTest(unittest.TestCase):
    def test_private_catalog_replaces_untrusted_destinations(self):
        report = {"version":1, "head":"a"*40, "findings":[finding({"billing":1})],
                  "pullRequest":{"repo":"archguard-ai-pilot/archguard-ai","number":3,"build":22},
                  "alerts":{"teams":[{"team":"wrong"}]}, "architecture":{"after":{}, "introduced":[]},
                  "result":"FAILED"}
        self.assertEqual(prepare(report,self.catalog)["alerts"]["teams"][0]["team"],"Faturalama")
        with self.assertRaises(ValueError):
            prepare(dict(report, result="PASSED"), self.catalog)
    def test_alert_priorities_and_architecture(self):
        violation = {"consumer":"ledger", "topic":"x", "kind":"http", "rule":"layer",
                     "path":["ledger", "payments"],
                     "evidence":[{"caller":{"file":"ledger.go","line":4}}]}
        report = {"findings":[finding({"billing":1,"invoice":2,"reporting":2})],
                  "architecture":{"after":{"violations":[violation]}, "introduced":[violation]}}
        groups = alert_plan(report, self.catalog)["teams"]
        self.assertEqual([g["risk"] for g in groups], ["P1","P1","P3"])
        self.assertEqual(sum(len(g["services"]) for g in groups), 4)
        self.assertIn("ledger.go:4", str(groups))
        report["architecture"]["introduced"] = []
        self.assertNotIn("ledger.go:4", str(alert_plan(report, self.catalog)))

    def test_team_ari_keeps_identical_names_separate(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "services.json"
            ari = "ari:cloud:identity::team/00000000-0000-4000-8000-000000000002"
            path.write_text('{"a":{"team":"X","criticality":"critical","teamAri":"' + ari +
                            '"},"b":{"team":"X","criticality":"standard"}}', encoding="utf-8")
            plan = review_plan([finding({"a": 1, "b": 2})], load_catalog(path))
            first, second = plan["teams"]
            self.assertEqual(first["teamAri"], ari)
            source = review_plan([{"producers": [{"service": "a"}], "contract": "payment"}],
                                 load_catalog(path))["sources"][0]
            self.assertEqual(source["teamAri"], ari)
            self.assertNotIn("teamAri", second)
            path.write_text('{"a":{"team":"X","criticality":"critical","teamAri":"X"}}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_catalog(path)

    def setUp(self):
        self.catalog = load_catalog(Path(__file__).parent / "examples/services.json")

    def test_deduplicate_findings_use_closest_path_and_group_maximum(self):
        findings = [finding({"billing": 3, "invoice": 2}), finding({"billing": 1, "ledger": 3})]
        plan = review_plan(findings, self.catalog)
        self.assertEqual(plan, review_plan(findings[::-1], self.catalog))
        self.assertEqual(plan["sources"], [{"service": "payments", "team": "Ödemeler"}])
        billing, accounting = plan["teams"]
        self.assertEqual((billing["team"], billing["priority"]), ("Faturalama", 100))
        self.assertEqual([s["score"] for s in billing["services"]], [100, 55])
        self.assertEqual(accounting["services"][0]["points"], {"distance": 25, "criticality": 40})
        text = summary(findings, plan)
        self.assertEqual(text.count("Faturalama"), 1)
        self.assertIn("olası 3. derece, 25+40=65", text)
        self.assertNotIn("refunds", text)

    def test_missing_owner_is_visible_and_not_downgraded(self):
        findings = [finding({"unknown-api": 1})]
        plan = review_plan(findings, {})
        self.assertEqual(plan["uncatalogued"], ["payments", "unknown-api"])
        team, = plan["teams"]
        self.assertIsNone(team["team"])
        self.assertEqual(team["priority"], 100)
        self.assertEqual(team["services"][0]["criticality"], "unknown")
        self.assertIn("Katalogda eksik", summary(findings, plan))

    def test_unassessed_deletion_has_no_invented_team(self):
        items = [{"contract": "payment", "path": "payment.json", "change": "deleted",
                  "producers": [], "consumers": []}]
        plan = review_plan(items, self.catalog)
        self.assertFalse(plan["teams"])
        self.assertIn("Ekip etkisi belirlenemedi", summary(items, plan))

    def test_invalid_or_duplicate_entries_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "catalog.json"
            for raw in ['[]', '{"a": {}, "a": {"team":"B","criticality":"standard"}}',
                        '{"a":{"team":" ","criticality":"critical"}}',
                        '{"a":{"team":"A","criticality":"typo"}}']:
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    path.write_text(raw, encoding="utf-8")
                    load_catalog(path)
