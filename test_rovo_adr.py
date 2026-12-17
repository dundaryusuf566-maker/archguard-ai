import json
import subprocess
import unittest

import adr
from rovo_adr import ROOT, prepare, review


class RovoTest(unittest.TestCase):
    def setUp(self):
        self.quote = "Yayımlanmış bir olay sürümünün üst düzey zorunlu alanları aynı sürümde korunur."
        self.page = {"id": adr.PAGE_ID, "status": "current", "version": {"number": 2},
                     "title": "ADR-017 · Ödeme olayları",
                     "body": {"storage": {"value": f"<h2>§3 Zorunlu alanlar</h2><p>{self.quote}</p>"}}}
        self.source = prepare(self.page)
        self.inputs = {k: self.source[k] for k in ("id", "version", "contract")}
        self.inputs.update(section=3, evidence=self.quote)

    def test_forge_action_to_engine(self):
        script = "require('./jira-graph/src/adr').draft(JSON.parse(process.argv[1])).then(console.log)"
        line = subprocess.check_output(["node", "-e", script, json.dumps(self.inputs)],
                                       cwd=ROOT, encoding="utf-8").strip()
        rule = review(self.source, line)
        self.assertEqual(rule["section"], 3)
        self.assertEqual(rule["status"], "pilot")
        with self.assertRaises(ValueError):
            adr.parse_decision(line)

    def test_existing_rule_is_excluded(self):
        self.page["body"]["storage"]["value"] += "<p>ARCHGUARD_RULE {}</p>"
        self.assertEqual(prepare(self.page), self.source)

    def test_mismatches_and_injected_fields(self):
        original = dict(self.inputs, check="preserve-required-fields")
        for change in ({"version": 1}, {"section": 4}, {"contract": "other"}, {"status": "accepted"},
                       {"evidence": self.quote[1:]}, {"check": "other"}, {"version": True}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                review(self.source, "ARCHGUARD_DRAFT " + json.dumps(dict(original, **change)))
