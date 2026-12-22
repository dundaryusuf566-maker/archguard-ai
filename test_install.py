"""Tur 4: the one-step installer checks prerequisites per platform, writes a working launcher and records
every step."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
import install  # noqa: E402
import toolchain  # noqa: E402

GOOD = {"python": ("3.13.1", sys.executable), "git": ("git version 2.45.0", "/usr/bin/git"),
        "node": ("v22.1.0", "/usr/bin/node"), "npm": ("10.9.0", "/usr/bin/npm"),
        "go": ("go version go1.24.7 linux/amd64", "/usr/bin/go"), "jdk": ("javac 21.0.1", "/usr/bin/javac")}


class PrerequisiteTest(unittest.TestCase):
    def test_all_present(self):
        self.assertEqual({row[1] for row in install.prerequisites(GOOD, "debian")}, {"ok"})

    def test_missing_old_and_optional(self):
        found = dict(GOOD, go=(None, None), node=("v18.19.0", "/usr/bin/node"), jdk=(None, None))
        states = {name: (state, hint) for name, state, _, hint in install.prerequisites(found, "debian")}
        self.assertEqual(states["go"][0], "missing")
        self.assertEqual(states["node"][0], "old")
        self.assertIn("nodejs.org", states["node"][1])  # the Debian package is too old; say where to get it
        self.assertEqual(states["jdk"][0], "optional-missing")

    def test_every_tool_has_a_hint_for_every_platform(self):
        for name in toolchain.TOOLS:
            for where in ("windows", "macos", "debian", "fedora", "other"):
                self.assertTrue(install.HINTS[name][where], (name, where))
        self.assertIn("winget", install.HINTS["go"]["windows"])
        self.assertIn("brew", install.HINTS["go"]["macos"])

    def test_check_only_reports_missing_tools_and_fails(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(toolchain, "detect", return_value=dict(GOOD, git=(None, None))):
            out = Path(tmp) / "install.json"
            self.assertEqual(install.main(["--check", "--json-out", str(out)]), 1)
            result = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(result["result"], "missing-prerequisites")
        self.assertEqual([s["tool"] for s in result["prerequisites"] if s["state"] == "missing"], ["git"])
        self.assertEqual(result["steps"], [])

    def test_check_only_passes_when_ready(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(toolchain, "detect", return_value=GOOD):
            self.assertEqual(install.main(["--check", "--json-out", str(Path(tmp) / "i.json")]), 0)


class LauncherTest(unittest.TestCase):
    def test_launcher_runs_the_cli_with_this_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = install.launcher(sys.executable, Path(tmp) / "bin")
            name = "archguard.cmd" if os.name == "nt" else "archguard"
            result = subprocess.run([str(folder / name), "version"], capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
            self.assertEqual(result.stdout.strip(), version)
            self.assertTrue((folder / "archguard.cmd").read_bytes().endswith(b"%*\r\n"))
            self.assertTrue((folder / "archguard").read_bytes().startswith(b"#!/bin/sh\n"))

    def test_path_hint_per_platform(self):
        self.assertIn('"User")', install.path_hint(Path("C:/x/bin"), "windows"))
        self.assertIn("~/.zshrc", install.path_hint(Path("/x/bin"), "macos"))
        self.assertIn("~/.bashrc", install.path_hint(Path("/x/bin"), "debian"))


class WrapperTest(unittest.TestCase):
    def test_wrappers_run_the_same_installer(self):
        sh = (ROOT / "install.sh").read_text(encoding="utf-8")
        ps = (ROOT / "install.ps1").read_text(encoding="utf-8")
        self.assertIn("tools/install.py", sh)
        self.assertIn("tools/install.py", ps)
        self.assertTrue(sh.startswith("#!/bin/sh\n"))
        self.assertNotIn("\r", sh)  # a CRLF shell script fails on macOS and Linux
        mode = subprocess.run(["git", "ls-files", "-s", "install.sh"], cwd=ROOT, capture_output=True,
                              text=True, encoding="utf-8", errors="replace").stdout.split(" ")[0]
        self.assertEqual(mode, "100755", "git update-index --chmod=+x install.sh")  # ./install.sh after a clone

    def test_wrapper_check_on_this_platform(self):
        if os.name == "nt":
            command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "install.ps1")]
        else:
            command = ["sh", str(ROOT / "install.sh")]
        with tempfile.TemporaryDirectory() as tmp:
            result = subprocess.run(command + ["--check", "--json-out", str(Path(tmp) / "i.json")],
                                    capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertIn(result.returncode, (0, 1), result.stderr)
        self.assertIn("python", result.stdout)


if __name__ == "__main__":
    unittest.main()
