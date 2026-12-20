import json
import unittest
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import adr
from archguard import compare
from publish_report import summary


DOCUMENT = (Path(__file__).parent / "examples/ADR-017.md").read_text(encoding="utf-8")
LINE = next(line for line in DOCUMENT.splitlines() if line.startswith("ARCHGUARD_RULE "))


def page():
    storage = "<p>§3</p><p><strong>ARCHGUARD_RULE</strong> " + escape(LINE.split(" ", 1)[1]) + "</p>"
    return {"id": "65676", "status": "current", "version": {"number": 4}, "title": "ADR-017 · Ödeme olayları",
            "_links": {"webui": "/spaces/AA/pages/65676/ADR-017"},
            "body": {"storage": {"value": storage}}}


class DecisionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.snapshot = Path(temp.name) / "ADR-017.json"

    @patch("adr.fetch_decision")
    def test_sync_and_refresh(self, fetch):
        current = adr.page_decision(page())
        fetch.return_value = current
        first, changed = adr.sync_decision(path=self.snapshot)
        self.assertTrue(changed)
        self.assertEqual(first["source"], "synced")
        self.assertEqual(first, adr.read_snapshot(self.snapshot))
        self.assertEqual(adr.sync_decision(path=self.snapshot), (first, False))
        fetch.return_value = dict(current, version=5, section=6)
        updated, changed = adr.sync_decision(path=self.snapshot)
        self.assertTrue(changed)
        self.assertEqual(updated["version"], 5)
        findings = []
        compare({"$id": current["contract"], "required": ["currency"]},
                {"properties": {}}, None, None, "event.json", findings, adr.read_snapshot(self.snapshot))
        self.assertIn("ADR-017 §6", summary(findings))
        self.assertIn("yerel kopya · sürüm 5", summary(findings))

    @patch("adr.fetch_decision")
    def test_failed_sync_preserves_copy(self, fetch):
        current = adr.page_decision(page())
        fetch.return_value = current
        adr.sync_decision(path=self.snapshot)
        before = self.snapshot.read_bytes()
        for result in (dict(current, version=3), dict(current, section=9), ValueError("HTTP 403")):
            fetch.side_effect = [result]
            with self.assertRaises(ValueError):
                adr.sync_decision(path=self.snapshot)
            self.assertEqual(self.snapshot.read_bytes(), before)

    @patch("adr.fetch_decision")
    def test_invalid_snapshot_rejected(self, fetch):
        fetch.return_value = adr.page_decision(page())
        adr.sync_decision(path=self.snapshot)
        data = self.snapshot.read_text(encoding="utf-8")
        self.snapshot.write_text(data.replace("PaymentCompleted", "Other"), encoding="utf-8")
        with self.assertRaises(ValueError):
            adr.read_snapshot(self.snapshot)

    def test_storage_matches_snapshot(self):
        rule = adr.page_decision(page())
        self.assertEqual(rule["sha256"], adr.parse_decision(DOCUMENT)["sha256"])
        self.assertEqual(rule["version"], 4)
        self.assertEqual(rule["source"], "confluence")

    def test_reject_invalid_rules(self):
        for line in ("", LINE + "\n" + LINE, LINE.replace("pilot", "draft"),
                     LINE.replace("preserve-required-fields", "other"),
                     LINE.replace('"section":3', '"section":true'),
                     LINE.replace("{", '{"id":"ADR-019",'), LINE[:-1]):
            with self.subTest(line=line), self.assertRaises(ValueError):
                adr.parse_decision(line)

    def test_reject_wrong_page(self):
        for change in ({"id": "1"}, {"status": "draft"}, {"body": {}}, {"version": {"number": 0}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                adr.page_decision(dict(page(), **change))

    @patch("adr.os.getenv", return_value=None)
    @patch("adr.http.client.HTTPSConnection")
    def test_missing_credentials(self, connection, getenv):
        with self.assertRaisesRegex(ValueError, "CONFLUENCE_EMAIL"):
            adr.fetch_decision()
        connection.assert_not_called()

    @patch("adr.os.getenv", return_value="sample")
    @patch("adr.http.client.HTTPSConnection")
    def test_live_reader(self, connection, getenv):
        client = connection.return_value
        response = client.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(page()).encode()
        self.assertEqual(adr.fetch_decision()["version"], 4)
        self.assertEqual(client.request.call_args.args, ("GET",
                         f"/ex/confluence/{adr.CLOUD_ID}/wiki/api/v2/pages/65676?body-format=storage"))
        client.close.assert_called_once()
        for status in (302, 403, 429):
            response.status = status
            with self.assertRaisesRegex(ValueError, str(status)):
                adr.fetch_decision()

    def test_scope_and_report(self):
        rule = adr.page_decision(page())
        for contract in ("urn:archguard:PaymentCompleted:v1", "urn:other"):
            findings = []
            base = {"$id": contract, "required": ["currency"]}
            proposed = {"properties": {"currency": {}}}
            self.assertEqual(compare(base, proposed, None, None, "event.json", findings, rule), 1)
            self.assertEqual(findings[0]["change"], "optional")
            if contract == rule["contract"]:
                self.assertIn("ADR-017 §3", summary(findings))
                self.assertIn("Confluence · sürüm 4", summary(findings))
            else:
                self.assertNotIn("decision", findings[0])
                self.assertNotIn("ADR-017", summary(findings))
