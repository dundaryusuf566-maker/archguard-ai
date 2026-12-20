"""Paths that reach the same folder under another name (Windows 8.3 short names such as RUNNER~1,
junctions, symlinks) must not be mistaken for links or for files outside the repository.
Found on the first GitHub Actions run on Windows (15.0)."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import migration

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import release  # noqa: E402


def alias(target, where):
    """Another name for ``target``: a junction on Windows, a symlink elsewhere."""
    link = Path(where) / "alias"
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)], check=True, capture_output=True)
    else:
        link.symlink_to(target, target_is_directory=True)
    return link


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True,
                   capture_output=True)


class AliasTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.real = Path(tmp.name).resolve() / "real"
        self.real.mkdir()
        self.link = alias(self.real, Path(tmp.name).resolve())
        self.assertNotEqual(self.link, self.link.resolve())

    def test_batch_write_through_alias(self):
        files = {"one.py": b"one", "two.py": b"two"}
        for name, content in files.items():
            (self.real / name).write_bytes(content)
        migration.replace_batch(self.link, files, {k: v.upper() for k, v in files.items()})
        self.assertEqual((self.real / "two.py").read_bytes(), b"TWO")

    def test_inventory_through_alias_finds_local_reference(self):
        git(self.real, "init", "-b", "main")
        (self.real / ".gitignore").write_text("lab-local/\n", encoding="utf-8")
        (self.real / "tool.py").write_text("OTHER = 'notes.txt'\n", encoding="utf-8")
        git(self.real, "add", "-A")
        (self.real / "notes.txt").write_text("yalnızca yerel", encoding="utf-8")  # not in Git
        git(self.real, "commit", "-m", "x")
        with mock.patch.object(release, "ROOT", self.link):
            refs = release.code_references(["tool.py", ".gitignore"])
        self.assertEqual([r["resolved"] for r in refs], ["notes.txt"])


if __name__ == "__main__":
    unittest.main()
