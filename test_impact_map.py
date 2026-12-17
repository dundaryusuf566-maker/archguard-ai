import json
import tempfile
import unittest
from pathlib import Path

from impact_map import write_map


class MapTest(unittest.TestCase):
    def render(self, findings, catalog=None):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "report.html"
            write_map(output, {"findings": findings}, catalog)
            html = output.read_text(encoding="utf-8")
        self.assertNotIn("<!--REPORT-->", html)
        self.assertEqual(html.count("</script>"), 2)
        return json.loads(html.split('id="data">', 1)[1].split("</script>", 1)[0])

    def test_empty_and_deleted(self):
        self.assertEqual(self.render([])["views"], [])
        self.assertEqual(self.render([{"contract": "old", "producers": [], "change": "deleted"}])["views"], [[]])

    def test_separate_scores_and_safe_names(self):
        name = "</script><b>Ödeme</b>"
        findings = [{"producers": [], "impact": {"degree": {"a": d}}} for d in (1, 3)]
        data = self.render(findings, {"a": {"team": name, "criticality": "critical"}})
        self.assertEqual([view[0]["score"] for view in data["views"]], [100, 65])
        self.assertEqual(data["views"][0][0]["team"], name)
