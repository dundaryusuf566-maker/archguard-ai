"""12.3.1 catalog and team identities, 12.3.3 impact drafts."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import catalog as catalog_cli
import impact_draft
from ownership import alert_plan, catalog_problems, load_catalog

ROOT = Path(__file__).resolve().parent
ARI = "ari:cloud:identity::team/00000000-0000-4000-8000-00000000000{}"


def write(folder, name, data):
    path = Path(folder) / name
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


class CatalogTest(unittest.TestCase):
    def test_shared_example_has_ids_repositories_and_no_real_team_ids(self):
        catalog = load_catalog(ROOT / "examples" / "services.json")
        self.assertTrue(all({"id", "repository"} <= entry.keys() and "teamAri" not in entry
                            for entry in catalog.values()))
        self.assertEqual(len({entry["id"] for entry in catalog.values()}), len(catalog))
        self.assertEqual([p for p in catalog_problems(catalog, shared=True) if p["level"] != "info"], [])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(catalog_cli.main(["check"]), 0)

    def test_overlay_unowned_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            shared = write(tmp, "services.json", {
                "billing": {"id": "svc-billing", "repository": "r", "team": "Billing", "criticality": "critical"},
                "invoice": {"id": "svc-invoice", "repository": "r", "team": "Billing", "criticality": "important"},
                "legacy": {"team": None, "criticality": "standard"}})
            ids = write(tmp, "team-ids.json", {"services": {"billing": ARI.format(1), "invoice": ARI.format(2)}})
            merged = load_catalog(shared, ids)
            self.assertEqual(merged["billing"]["teamAri"], ARI.format(1))
            problems = {(p["service"], p["problem"]) for p in catalog_problems(merged)}
            self.assertIn(("legacy", "sahibi yok"), problems)
            self.assertIn(("legacy", "repository eksik"), problems)
            self.assertIn(("*", "'Billing' adlı 2 ayrı ekip; kimlikleriyle ayrı tutuluyor"), problems)
            self.assertTrue(any(p["level"] == "error" for p in catalog_problems(merged, shared=True)))
            for bad in ({"services": {"ghost": ARI.format(1)}}, {"services": {"legacy": ARI.format(1)}},
                        {"services": {"billing": "team-1"}}, {"billing": ARI.format(1)}):
                with self.assertRaises(ValueError):
                    load_catalog(shared, write(tmp, "bad.json", bad))
            for entry in ({"id": "svc-billing", "team": "X", "criticality": "standard"},
                          {"id": "Bad Id", "team": "X", "criticality": "standard"},
                          {"team": None, "teamAri": ARI.format(3), "criticality": "standard"}):
                with self.assertRaises(ValueError):
                    load_catalog(write(tmp, "dup.json", {"billing": {"id": "svc-billing", "team": "B",
                                                                     "criticality": "critical"}, "x": entry}))

    def test_unowned_services_are_never_alerted(self):
        catalog = {"billing": {"team": "Billing", "criticality": "critical", "teamAri": ARI.format(1)},
                   "legacy": {"team": None, "criticality": "standard"}}
        finding = {"contract": "c", "field": "currency", "producers": [], "consumers": [],
                   "impact": {"degree": {"billing": 1, "legacy": 2}}}
        plan = alert_plan({"findings": [finding]}, catalog)
        self.assertEqual([group["team"] for group in plan["teams"]], ["Billing"])
        self.assertEqual(plan["unowned"], ["legacy"])


def edge(a, b, line=3):
    return {"publisher": {"service": a, "file": f"{a}.ts", "line": 1, "topic": "t"},
            "subscriber": {"service": b, "file": f"{b}.ts", "line": line, "topic": "t"}}


class DraftTest(unittest.TestCase):
    catalog = {"billing": {"team": "Billing", "criticality": "critical", "teamAri": ARI.format(1)},
               "invoice": {"team": "Billing", "criticality": "important", "teamAri": ARI.format(1)},
               "ledger": {"team": "Ledger", "criticality": "critical"},
               "ghost": {"team": "Ghost", "criticality": "standard", "teamAri": ARI.format(4)},
               "legacy": {"team": None, "criticality": "standard"}}

    def report(self):
        finding = {"contract": "urn:pay", "field": "currency", "change": "removed", "rule": "ADR-017 §3",
                   "producers": [{"service": "payments"}],
                   "consumers": [{"service": "billing", "file": "billing.ts", "line": 4}],
                   "impact": {"degree": {"billing": 1, "invoice": 2, "ledger": 3, "ghost": 3, "legacy": 2},
                              "potential": {"invoice": ["billing", "invoice"], "ledger": ["billing", "invoice", "ledger"],
                                            "ghost": ["billing", "invoice", "ghost"], "legacy": ["billing", "legacy"]},
                              "edges": [edge("payments", "billing"), edge("billing", "invoice"), edge("invoice", "ledger"),
                                        edge("billing", "legacy")]}}
        cycle = lambda path: {"rule": "AG-CYCLE", "consumer": path[0], "provider": path[1], "path": path,
                              "evidence": [{"subscriber": {"file": f"{path[0]}.ts", "line": 9}}]}
        return {"result": "FAILED", "findings": [finding],
                "architecture": {"introduced": [cycle(["billing", "invoice", "billing"]),
                                                cycle(["invoice", "billing", "invoice"])]}}

    def test_classes_cycles_and_one_draft_per_team(self):
        document = impact_draft.drafts(self.report(), self.catalog)
        by_team = {d["team"]: d for d in document["teams"]}
        self.assertEqual(sorted(by_team, key=str), sorted(["Billing", "Ledger", "Ghost", None], key=str))
        billing = {s["service"]: s for s in by_team["Billing"]["services"]}
        self.assertEqual((billing["billing"]["kind"], billing["invoice"]["kind"]), ("doğrudan", "zincirleme"))
        cycles = [i for s in billing.values() for i in s["items"] if i["rule"] == "AG-CYCLE"]
        self.assertEqual(len(cycles), 1, "the same cycle from two starting points is one item")
        self.assertEqual(by_team["Ledger"]["services"][0]["kind"], "zincirleme")
        self.assertEqual(by_team["Ghost"]["services"][0]["kind"], "varsayımsal", "a hop without code evidence")
        self.assertEqual({t: by_team[t]["status"] for t in by_team},
                         {"Billing": "gönderilebilir", "Ledger": "ekip kimliği doğrulanmadı",
                          "Ghost": "yalnızca varsayımsal etki", None: "sahipsiz"})
        self.assertTrue(all(item["next"] for s in billing.values() for item in s["items"]))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = write(tmp, "report.json", self.report())
            out = Path(tmp) / "drafts.json"
            with redirect_stdout(io.StringIO()) as text:
                self.assertEqual(impact_draft.main([str(report), "--out", str(out)]), 0)
            self.assertIn("Sonraki adım", text.getvalue())
            document = json.loads(out.read_text(encoding="utf-8"))
            with patch.dict(os.environ, {"ARCHGUARD_LANG": "en"}):
                english = impact_draft.markdown(document)  # stored values keep one name; only the text is translated
            for word in ("doğrudan", "zincirleme", "varsayımsal", "sahipsiz", "ekip kimliği"):
                self.assertNotIn(word, english)
            self.assertIn("(chained, ", english)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["draftsPerTeam"], 1)


if __name__ == "__main__":
    unittest.main()
