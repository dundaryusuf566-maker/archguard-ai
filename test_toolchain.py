"""Stage 12.0.2: toolchain doctor and dependency pins."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import toolchain  # noqa: E402


class VersionTest(unittest.TestCase):
    def test_parsing(self):
        self.assertEqual(toolchain.version_of("go version go1.24.7 linux/amd64"), (1, 24, 7))
        self.assertEqual(toolchain.version_of("javac 21.0.13.1"), (21, 0, 13))
        self.assertEqual(toolchain.version_of("v22.23.5"), (22, 23, 5))
        self.assertIsNone(toolchain.version_of(None))


class ConsistencyTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in (".", "forge", "jira-graph"):
            path = self.root / folder
            path.mkdir(exist_ok=True)
            self.package(path, {"typescript": "5.9.3"})
        for name in ("forge", "jira-graph"):
            (self.root / name / "manifest.yml").write_text("runtime:\n  name: nodejs22.x\n", encoding="utf-8")
        (self.root / "requirements-x.txt").write_text("tree-sitter==0.25.2\ntomli==2.2.1; python_version < \"3.11\"\n", encoding="utf-8")
        patch = mock.patch.object(toolchain, "ROOT", self.root)
        patch.start()
        self.addCleanup(patch.stop)

    @staticmethod
    def package(path, deps, lock_deps=None, version=3):
        (path / "package.json").write_text(json.dumps({"dependencies": deps}), encoding="utf-8")
        (path / "package-lock.json").write_text(json.dumps(
            {"lockfileVersion": version, "packages": {"": {"dependencies": lock_deps or deps}}}), encoding="utf-8")

    def test_consistent_files_pass(self):
        self.assertEqual(toolchain.consistency(), [])

    def test_each_inconsistency_is_reported(self):
        self.package(self.root / "forge", {"@forge/api": "^8.6.0"})
        self.package(self.root / "jira-graph", {"esbuild": "0.28.2"}, {"esbuild": "0.28.1"}, version=2)
        (self.root / "requirements-y.txt").write_text("grpcio>=1.0\n", encoding="utf-8")
        (self.root / "forge" / "manifest.yml").write_text("runtime:\n  name: nodejs18.x\n", encoding="utf-8")
        problems = "\n".join(toolchain.consistency())
        for expected in ("sabitlenmemiş: ^8.6.0", "lockfileVersion 3", "kilit dosyasında farklı",
                         "requirements-y.txt:1", "nodejs22.x"):
            self.assertIn(expected, problems)


class ReportTest(unittest.TestCase):
    def found(self, **override):
        base = {"python": ("3.13.1", sys.executable), "git": ("git version 2.43.0", "git"),
                "node": ("v22.1.0", "node"), "npm": ("10.9.0", "npm"), "go": ("go version go1.24.7", "go"),
                "jdk": ("javac 21.0.13", "javac")}
        base.update(override)
        return base

    def run_report(self, found, parsers=None, strict=False):
        parsers = parsers or {name: True for name in toolchain.PARSERS}
        with mock.patch.object(toolchain, "detect", return_value=found), \
                mock.patch.object(toolchain, "parsers", return_value=parsers), \
                mock.patch.object(toolchain, "consistency", return_value=[]):
            return toolchain.report(strict)

    def test_required_tool_missing_or_old_fails_with_a_hint(self):
        self.assertTrue(self.run_report(self.found())["ok"])
        missing = self.run_report(self.found(go=(None, None)))
        row = next(r for r in missing["tools"] if r["tool"] == "go")
        self.assertEqual((missing["ok"], row["status"]), (False, "eksik"))
        self.assertIn("setup", row["hint"])
        old = self.run_report(self.found(go=("go version go1.21.0", "go")))
        self.assertEqual(next(r for r in old["tools"] if r["tool"] == "go")["status"], "eski")
        self.assertFalse(old["ok"])

    def test_optional_items_fail_only_in_strict_mode(self):
        found = self.found(jdk=(None, None))
        parsers = {name: name != "rust" for name in toolchain.PARSERS}
        self.assertTrue(self.run_report(found, parsers)["ok"])
        strict = self.run_report(found, parsers, strict=True)
        self.assertFalse(strict["ok"])
        self.assertIn("winget", next(r for r in strict["tools"] if r["tool"] == "jdk")["hint"])
        text = "\n".join(toolchain.lines(strict))
        self.assertIn("python tools/project.py rust", text)
        self.assertIn("Sonuç · eksik var (--strict)", text)


if __name__ == "__main__":
    unittest.main()
