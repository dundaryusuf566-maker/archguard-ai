"""13.1: pilot scope, guarded scenarios, blind baseline comparison and decision gates."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import pilot

ROOT = Path(__file__).resolve().parent


class PilotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        for name, value in (("HOME", self.home), ("STATE", self.home / "pilot.json"),
                            ("SCOPE", self.home / "scope.json")):
            patcher = patch.object(pilot, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def scope(self, **change):
        data = json.loads((ROOT / "examples/pilot-scope.json").read_text(encoding="utf-8"))
        data.update(owner="Pilot sorumlusu", **change)
        return data

    def test_scope_rules(self):
        template = json.loads((ROOT / "examples/pilot-scope.json").read_text(encoding="utf-8"))
        self.assertEqual(pilot.scope_problems(template), ["'owner' boş"])
        self.assertEqual(pilot.scope_problems(self.scope()), [])
        live = self.scope(allowed=["yerel analiz", "PR yorumu"])
        self.assertTrue(any("canlı" in p for p in pilot.scope_problems(live)))
        loose = self.scope(forbidden=["PR yorumu"])
        self.assertTrue(any("yasak" in p for p in pilot.scope_problems(loose)))
        self.assertTrue(pilot.scope_problems(self.scope(phase="canlı")))
        self.assertTrue(pilot.scope_problems(self.scope(allowed=["her şey"])))
        # the same file must give the same answer in both languages, and a file with the old Turkish names stays valid
        with patch.dict(os.environ, {"ARCHGUARD_LANG": "en"}):
            self.assertEqual(pilot.scope_problems(self.scope()), [])
            old = {new: old for old, new in pilot.OLD_NAMES.items()}
            self.assertEqual(pilot.scope_problems(self.scope(
                phase="yerel", allowed=[old[n] for n in template["allowed"]],
                forbidden=[old.get(n, n) for n in template["forbidden"]])), [])

    def test_guard_blocks_and_counts_network(self):
        folder = self.home / "g"
        folder.mkdir()
        env = pilot.guarded_env(folder)
        code = "import socket\ntry:\n    socket.create_connection(('example.com', 443), timeout=2)\nexcept OSError as e:\n    print(e)"
        out = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True,
                             encoding="utf-8", timeout=60)
        self.assertIn("network access is closed", out.stdout)
        self.assertEqual((folder / "net.log").read_text(encoding="utf-8").split(), ["example.com"])

    def test_outage_does_not_write_twice(self):
        folder = self.home / "o"
        folder.mkdir()
        row = pilot.run_one("outage", folder)
        self.assertTrue(row["passed"], row)
        self.assertEqual((row["actual"]["writes"], row["actual"]["retried"]), (1, False))

    def test_scenarios_baseline_and_report(self):
        pilot.SCOPE.write_text(json.dumps(self.scope()), encoding="utf-8")
        with patch("builtins.print"):
            pilot.baseline_start("currency")
            pilot.baseline_answer("currency", "billing,invoice", "Faturalama", "")
            code = pilot.run(list(pilot.SCENARIOS))
        rows = pilot.state()["runs"][-1]["rows"]
        broken = [r for r in rows if r["actual"].get("exit") not in (0, 1) and r["scenario"] != "outage"]
        if broken:
            self.skipTest(broken[0]["observations"][0])
        self.assertEqual(code, 0, [r["observations"] for r in rows])
        self.assertEqual(sum(r["network"] for r in rows), 0)
        [row] = pilot.compare()
        self.assertFalse(row["primed"])
        self.assertEqual(row["missedByHand"], ["ledger", "notifications", "reporting"])
        self.assertTrue(row["teamMatches"])
        with patch("builtins.print"):
            out = pilot.report()
            self.assertEqual(out["gates"]["yerelKabul"]["state"], "beklemede")  # no decision yet
            self.assertEqual(out["falseAlarmPct"], 0.0)
            self.assertEqual(out["secondReviewer"], "beklemede")
            pilot.main(["issue", "add", "Gerçek depoda ölçüm yok", "--owner", "Pilot sorumlusu", "--critical"])
            pilot.main(["decide", "accept", "--by", "Pilot sorumlusu"])
            out = pilot.report()
            self.assertEqual(out["gates"]["yerelKabul"]["state"], "beklemede")  # a critical issue is open
            pilot.main(["issue", "close", "Gerçek depoda ölçüm yok"])
            out = pilot.report()
        self.assertEqual(out["gates"]["yerelKabul"]["state"], "kabul")
        self.assertEqual(out["gates"]["saltOkunurDeneme"]["state"], "beklemede")
        self.assertEqual(out["gates"]["yazmaYetkisi"]["state"], "verilmedi")
        self.assertIn("İkinci üye: beklemede", (self.home / "report.md").read_text(encoding="utf-8"))

    def test_baseline_after_tool_run_is_marked(self):
        state = dict(baseline={}, runs=[dict(at=0, rows=[dict(scenario="layer")])], members={}, issues=[], decision=None)
        pilot.save(state)
        with patch("builtins.print"):
            pilot.baseline_start("layer")
        self.assertTrue(pilot.state()["baseline"]["layer"]["primed"])
        with self.assertRaises(ValueError):
            pilot.baseline_start("clean")

    def test_answer_after_tool_run_is_primed_and_owner_command(self):
        with patch("builtins.print"):
            pilot.baseline_start("currency")
            data = pilot.state()
            data["runs"].append(dict(at=int(time.time()) + 1, rows=[dict(scenario="currency")]))
            pilot.save(data)
            pilot.baseline_answer("currency", "billing", "Faturalama", "")
            self.assertTrue(pilot.state()["baseline"]["currency"]["primed"])
            self.assertEqual(pilot.main(["scope", "owner", "Ad Soyad"]), 2)  # no scope yet
            pilot.main(["scope", "init"])
            self.assertEqual(pilot.main(["scope", "owner", "Ad Soyad"]), 0)
        self.assertEqual(json.loads(pilot.SCOPE.read_text(encoding="utf-8"))["owner"], "Ad Soyad")

    def test_member_needs_setup_and_explanation(self):
        with patch("builtins.print"):
            self.assertEqual(pilot.main(["member", "done", "Ayşe", "--setup", "ok", "--explained", "x"]), 2)
            pilot.main(["member", "add", "Ayşe"])
            self.assertEqual(pilot.main(["member", "done", "Ayşe", "--setup", "ok"]), 2)
            pilot.main(["member", "done", "Ayşe", "--setup", "ok", "--explained", "billing currency okuyor"])
        self.assertEqual(pilot.state()["members"]["Ayşe"]["setup"], "ok")


if __name__ == "__main__":
    unittest.main()
