import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import remediation

EXAMPLES = Path(__file__).resolve().parent / "examples"


class RemediationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.root = self.base / "services"
        shutil.copytree(EXAMPLES / "remediation", self.root)
        self.target = self.root / "invoice/totals.py"
        self.bridge = self.root / "reporting/models.py"
        self.policy = self.base / "architecture.json"
        shutil.copyfile(EXAMPLES / self.policy.name, self.policy)
        self.out = self.base / "out"

    def run_cli(self, approval=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return remediation.run(self.root, self.policy, self.out, approval)

    def report(self):
        self.assertEqual(self.run_cli(), 1)
        return json.loads((self.out / "remediation.json").read_bytes())["remediation"]

    def candidate(self):
        candidate, = self.report()["candidates"]
        return candidate

    def test_crlf_sources_from_a_windows_checkout(self):
        for path in self.root.rglob("*.py"):
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        candidate = self.candidate()
        self.assertIn("\r\n", candidate["patch"])
        self.assertEqual(self.run_cli(candidate["approval"]), 0)
        updated = self.target.read_bytes()
        self.assertNotIn(b"reporting.models", updated)
        self.assertTrue(all(line.endswith(b"\r") for line in updated.split(b"\n")[:-1]), "line endings kept")

    def check_fixture(self):
        # Only execute the project's known demo fixture, never user sources in the analyzer.
        code = """from contracts.money import Money
from reporting.summary import summary
assert summary([Money(15, 'TRY'), Money(10, 'TRY')]) == '25 TRY'
try:
    summary([Money(15, 'TRY'), Money(10, 'EUR')])
except ValueError:
    pass
else:
    raise AssertionError('mixed currencies')
"""
        subprocess.run([sys.executable, "-B", "-c", code], cwd=self.root, check=True)

    def test_verified_patch_and_approval(self):
        self.check_fixture()
        before = remediation.sources(self.root)
        c = self.candidate()
        self.assertEqual(before, remediation.sources(self.root))
        self.assertEqual(c["delta"]["before"]["score"], 33.33)
        self.assertEqual(c["delta"]["after"]["score"], 100)
        self.assertEqual(len(c["delta"]["resolved"]), 3)
        self.assertFalse(c["delta"]["introduced"])
        file = self.out / c["filename"]
        self.assertEqual(file.read_bytes(), c["patch"].encode())
        subprocess.run(["git", "apply", "--check", str(file)], cwd=self.root, check=True)
        file.write_text("tampered", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "yama"):
            self.run_cli(c["approval"])
        self.assertEqual(before, remediation.sources(self.root))
        self.assertEqual(self.candidate()["approval"], c["approval"])
        self.assertEqual(self.run_cli(c["approval"]), 0)
        self.assertEqual(self.target.read_bytes(), before["invoice/totals.py"].replace(
            b"from reporting.models", b"from contracts.money"))
        self.check_fixture()
        self.assertEqual(self.run_cli(), 0)
        with self.assertRaises(ValueError):
            self.run_cli(c["approval"])

    def test_stale_source_or_policy_blocks_approval(self):
        code = self.candidate()["approval"]
        old = self.target.read_bytes()
        with self.assertRaises(ValueError):
            self.run_cli("incorrect")
        self.policy.write_bytes(self.policy.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            self.run_cli(code)
        code = self.candidate()["approval"]
        self.bridge.write_bytes(self.bridge.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            self.run_cli(code)
        self.assertEqual(self.target.read_bytes(), old)

    def test_ambiguous_reexports_and_unsupported_imports_are_manual(self):
        for src in ("from contracts.money import *",
                    "from contracts.money import Money\nMoney = object",
                    "from contracts.money import Money\nfrom other import Money",
                    "from contracts.money import Missing as Money",
                    "from contracts.money import Money\nraise RuntimeError()"):
            self.bridge.write_text(src, encoding="utf-8")
            report = self.report()
            self.assertFalse(report["candidates"])
            self.assertTrue(any(row["cycle"] for row in report["manual"]))

    def test_unsafe_destination_and_unmapped_replacement(self):
        for unmapped in (True, False):
            data = json.loads((EXAMPLES / "architecture.json").read_bytes())
            if unmapped:
                data["modules"].pop("contracts.money")
            else:
                data["forbidden"].append(["invoice", "contracts"])
            self.policy.write_text(json.dumps(data), encoding="utf-8")
            self.assertFalse(self.report()["candidates"])

    def test_preserves_bom_crlf_comments_and_missing_final_newline(self):
        raw = ('# service\r\nfrom reporting.models import (\r\n    Money as Amount,\r\n)  # keep\r\n'
               'marker = "from reporting.models import Money"').encode("utf-8-sig")
        self.target.write_bytes(raw)
        candidate = self.candidate()
        self.run_cli(candidate["approval"])
        self.assertEqual(self.target.read_bytes(), raw.replace(b"reporting.models", b"contracts.money", 1))

    def test_change_during_apply_or_git_failure_never_writes_source(self):
        data = self.target.read_bytes()
        with patch.object(remediation, "apply_in_sandbox", side_effect=ValueError("git")):
            with self.assertRaises(ValueError):
                self.run_cli()
        code = self.candidate()["approval"]
        with patch.object(remediation.shutil, "copymode", side_effect=lambda *_: self.bridge.write_text("# changed", encoding="utf-8")):
            with self.assertRaises(ValueError):
                self.run_cli(code)
        self.assertEqual(self.target.read_bytes(), data)
        with self.assertRaises(ValueError):
            remediation.run(self.root, self.policy, self.root / "out")
