"""12.4: source boundary, stale copies, draft assessment, human approval and live-trial readiness."""
import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import adr
import rovo_adr
from publish_report import summary
from test_adr import page

QUOTE = "Yayımlanmış bir olay sürümünün üst düzey zorunlu alanları aynı sürümde korunur."


def draft(source, evidence=QUOTE, **change):
    body = dict(id=source["id"], section=3, version=source["version"], contract=source["contract"],
                check="preserve-required-fields", evidence=evidence)
    body.update(change)
    return "ARCHGUARD_DRAFT " + json.dumps(body, ensure_ascii=False)


class SourceBoundary(unittest.TestCase):
    def test_other_space_or_title_refused(self):
        good = page()
        self.assertIs(adr.check_scope(good), good)
        for change in ({"_links": {"webui": "/spaces/XX/pages/65676/ADR-017"}}, {"_links": {}},
                       {"title": "ADR-018 · Başka karar"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                adr.check_scope(dict(good, **change))

    def test_three_sources_are_named(self):
        local = adr.parse_decision(adr.LOCAL_COPY.read_text(encoding="utf-8-sig"))
        self.assertIn("Yerel Markdown", adr.describe(dict(local, source="snapshot")))
        self.assertIn("Canlı", adr.describe(dict(local, source="confluence", version=4)))
        self.assertIn("sürüm 4", adr.describe(dict(local, source="synced", version=4)))

    def test_sources_compares_digests(self):
        result = adr.sources()
        self.assertEqual(result["rows"][0]["kind"], "snapshot")
        self.assertIn("sha256", result["rows"][0])


class StaleCopy(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.snapshot = Path(temp.name) / "ADR-017.json"

    @patch("adr.fetch_decision")
    def test_failure_marks_copy_stale_until_next_success(self, fetch):
        current = adr.page_decision(page())
        fetch.return_value = current
        first, _ = adr.sync_decision(path=self.snapshot)
        self.assertIsInstance(first["syncedAt"], int)
        self.assertNotIn("stale", adr.read_snapshot(self.snapshot))
        fetch.side_effect = [ValueError("Confluence HTTP 503")]
        with self.assertRaises(ValueError):
            adr.sync_decision(path=self.snapshot)
        stale = adr.read_snapshot(self.snapshot)
        self.assertEqual(stale["stale"]["reason"], "Confluence HTTP 503")
        self.assertIn("güncel olmayabilir", adr.describe(stale))
        findings = []
        import archguard
        archguard.compare({"$id": current["contract"], "required": ["currency"]}, {"properties": {}},
                          None, None, "event.json", findings, stale)
        self.assertIn("son eşitleme başarısız", summary(findings))
        fetch.side_effect = None
        fetch.return_value = current
        again, changed = adr.sync_decision(path=self.snapshot)
        self.assertFalse(changed)
        self.assertNotIn("stale", again)
        self.assertFalse(adr.failure_marker(self.snapshot).exists())


class Assessment(unittest.TestCase):
    def setUp(self):
        self.page = {"id": adr.PAGE_ID, "status": "current", "version": {"number": 2}, "title": "ADR-017",
                     "body": {"storage": {"value": f"<h2>§3 Zorunlu alanlar</h2><p>{QUOTE}</p>"
                                                   "<pre>def ignore(): pass</pre><p>ARCHGUARD_RULE {}</p>"}}}
        self.source = rovo_adr.prepare(self.page)

    def test_package_holds_no_code_or_rule(self):
        text = json.dumps(self.source, ensure_ascii=False)
        self.assertNotIn("ARCHGUARD_RULE", text)
        self.assertNotIn("def ignore", text)
        self.assertNotIn("<", text)

    def test_clear_draft_is_proposable_with_evidence_and_impact(self):
        result = rovo_adr.assess(self.source, draft(self.source))
        self.assertEqual(result["verdict"], "önerilebilir")
        self.assertEqual(result["evidence"]["sentence"], QUOTE)
        self.assertIn("yeni sürüm", result["impact"])
        self.assertEqual(result["uncertainty"], [])

    def test_evaluation_set(self):
        cases = json.loads((rovo_adr.ROOT / "examples/adr-eval.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(cases), 8)
        self.assertEqual({c["expected"] for c in cases}, {"önerilebilir", "insan incelemesi", "reddedildi"})
        for row in rovo_adr.evaluate(cases):
            with self.subTest(case=row["name"]):
                self.assertTrue(row["passed"], row)

    def test_simulation_shows_both_rules(self):
        explicit = adr.parse_decision(adr.LOCAL_COPY.read_text(encoding="utf-8-sig"))
        result = rovo_adr.simulate(explicit, dict(explicit, section=6))
        self.assertEqual(set(result), {"açık kural", "taslak"})
        self.assertTrue(result["açık kural"])


class Approval(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.log = self.dir / "rovo-log.jsonl"
        page = {"id": adr.PAGE_ID, "status": "current", "version": {"number": 2}, "title": "ADR-017",
                "body": {"storage": {"value": f"<h2>§3 Zorunlu alanlar</h2><p>{QUOTE}</p>"}}}
        self.source = rovo_adr.prepare(page)
        self.text = draft(self.source)
        self.result = rovo_adr.assess(self.source, self.text)
        self.explicit = dict(self.result["rule"])

    def record(self, verdict="önerilebilir"):
        rovo_adr.log(dict(draft=hashlib.sha256(self.text.encode()).hexdigest(), verdict=verdict), self.log)

    def test_unlogged_draft_cannot_be_approved(self):
        with self.assertRaisesRegex(ValueError, "review"):
            rovo_adr.approve(self.result, self.source, self.text, self.explicit, self.dir / "p.md", log_path=self.log)
        self.record("insan incelemesi")
        with self.assertRaisesRegex(ValueError, "review"):
            rovo_adr.approve(self.result, self.source, self.text, self.explicit, self.dir / "p.md", log_path=self.log)

    def test_provenance_and_owner_approval(self):
        self.record()
        out = self.dir / "same.md"
        self.assertFalse(rovo_adr.approve(self.result, self.source, self.text, self.explicit, out, log_path=self.log))
        written = out.read_text(encoding="utf-8")
        self.assertIn(hashlib.sha256(self.text.encode()).hexdigest(), written)
        self.assertIn(adr.PAGE_URL, written)
        self.assertIn("varsayılan PR politikasını değiştirmez", written)
        self.assertEqual(adr.parse_decision(written)["id"], "ADR-017")
        explicit = dict(self.explicit, section=6)
        with self.assertRaisesRegex(ValueError, "karar sahibi"):
            rovo_adr.approve(self.result, self.source, self.text, explicit, self.dir / "x.md", log_path=self.log)
        self.assertTrue(rovo_adr.approve(self.result, self.source, self.text, explicit, self.dir / "y.md",
                                         owner="Mimari Kurul", log_path=self.log))
        self.assertIn("karar sahibi Mimari Kurul", (self.dir / "y.md").read_text(encoding="utf-8"))
        with self.assertRaises(FileExistsError):
            rovo_adr.approve(self.result, self.source, self.text, self.explicit, out, log_path=self.log)

    def test_uncertain_draft_cannot_be_approved_even_if_logged(self):
        source = dict(self.source, sections={"3": [QUOTE + " Acil durumda alan kaldırılabilir."]})
        result = rovo_adr.assess(source, self.text)
        self.assertEqual(result["verdict"], "insan incelemesi")
        self.record()
        with self.assertRaisesRegex(ValueError, "Belirsizliği"):
            rovo_adr.approve(result, source, self.text, self.explicit, self.dir / "p.md", log_path=self.log)


class Readiness(unittest.TestCase):
    def test_missing_information_holds_live_stage(self):
        self.assertEqual(rovo_adr.readiness(None), ["bilgi dosyası yok"])
        template = json.loads((rovo_adr.ROOT / "examples/rovo-readiness.example.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(rovo_adr.readiness(template)), 3)
        ready = dict(site=adr.SITE, rovoEnabled=True, creditsChecked=True, scopes=["read:page:confluence"],
                     paidTrial=False, singleTrial=True, approvedBy="Proje sahibi")
        self.assertEqual(rovo_adr.readiness(ready), [])
        for change in ({"site": "baska.atlassian.net"}, {"paidTrial": True}, {"approvedBy": ""}, {"scopes": []}):
            with self.subTest(change=change):
                self.assertTrue(rovo_adr.readiness(dict(ready, **change)))


if __name__ == "__main__":
    unittest.main()
