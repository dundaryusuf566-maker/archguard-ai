import json
import subprocess
import tempfile
import unittest
from pathlib import Path

import local_browser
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

class EnglishMapTest(unittest.TestCase):
    """The impact map of an English run: language and theme controls, and no Turkish text beyond team names."""

    def build(self, folder):
        from unittest import mock
        root = Path(__file__).parent
        report = {"findings": [{"contract": "urn:archguard:PaymentCompleted:v1", "field": "currency", "change": "removed",
                                "rule": "ADR-017", "producers": [], "consumers": [],
                                "impact": {"degree": {"billing": 1, "ledger": 2}},
                                "repair": {"field": "currency", "type": "string", "restore": True}}]}
        catalog = json.loads((root / "examples" / "services.json").read_bytes())
        output = Path(folder) / "map.html"
        with mock.patch.dict("os.environ", {"ARCHGUARD_LANG": "en"}):
            write_map(output, report, catalog)
        return output, sorted({entry["team"] for entry in catalog.values()}, key=len)[::-1]

    def test_english_table(self):
        with tempfile.TemporaryDirectory() as folder:
            html = self.build(folder)[0].read_text(encoding="utf-8")
        self.assertIn('{"lang": "en"', html)
        self.assertIn('"Etki haritası": "Impact map"', html)
        self.assertIn('id="theme"', html)

    @unittest.skipUnless(local_browser.path(), "Optional local Chromium smoke test: " + local_browser.find()[1])
    def test_browser_english(self):
        with tempfile.TemporaryDirectory() as folder:
            output, teams = self.build(folder)
            scan = """<script>(()=>{const teams=%s,bad=[];
document.querySelectorAll("details").forEach(d=>d.open=true);
for(const node of document.querySelectorAll(".node")){node.click();
 let text=document.body.innerText;for(const team of teams)text=text.split(team).join("");
 for(const line of text.split("\\n"))if(/[çğıöşüÇĞİÖŞÜ]/.test(line))bad.push(line);}
if(document.documentElement.lang!=="en")bad.push("lang");
document.body.textContent=bad.length?"TURKISH "+JSON.stringify(bad):"MAP_EN_OK";
})()</script>""" % json.dumps(teams, ensure_ascii=False)
            output.write_text(output.read_text(encoding="utf-8").rsplit("</html>", 1)[0] + scan + "</html>",
                              encoding="utf-8")
            proc = subprocess.run([local_browser.path(), "--headless=new", "--disable-background-networking",
                                   "--no-first-run", "--disable-extensions", "--disable-sync", "--disable-gpu",
                                   "--virtual-time-budget=4000", f"--user-data-dir={Path(folder) / 'profile'}",
                                   "--dump-dom", output.as_uri()], capture_output=True, timeout=40)
        out = proc.stdout.decode("utf8", "replace")
        self.assertRegex(out[-300:], r"<body>MAP_EN_OK\s*</body>", out[-1500:])


if __name__ == "__main__":
    unittest.main()
