"""Stage 12.0.1: source inventory blocks a release until every file has a known role."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import release  # noqa: E402


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                    *args], cwd=repo, capture_output=True, check=True)


class InventoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        git(self.repo, "init", "-b", "main")
        self.write(".gitignore", "lab-local/\n.ci-bin/\nnode_modules/\n__pycache__/\n*.secret\n")
        self.write("app.py", "from pathlib import Path\nDATA = Path(__file__).with_name('data.json')\n")
        self.write("data.json", "{}\n")
        self.write("README.md", "[Kılavuz](guide.md) · [Veri](data.json) · [Site](https://example.com)\n")
        self.write("guide.md", "# Kılavuz\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-m", "base")
        self.patch = mock.patch.object(release, "ROOT", self.repo)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def kinds(self):
        return sorted({p["kind"] for p in release.inventory()["problems"]})

    def test_clean_repository_with_local_and_rebuildable_files(self):
        self.write("lab-local/report.html", "<p>yerel</p>")
        self.write(".ci-bin/tool", "binary")
        self.write("node_modules/x/index.js", "")
        result = release.inventory()
        self.assertEqual(result["problems"], [])
        self.assertEqual(result["counts"], {"local": 1, "rebuildable": 2, "source": 5})

    def test_each_problem_blocks_the_release(self):
        self.write("new_module.py", "x = 1\n")
        self.write("keys.secret", "k")
        fake = "API_" + "TOKEN = '" + "abcdefghijklmnopqrstuvwxyz" + "'\n"  # built at run time: no secret shape in source
        self.write("config.py", fake)
        self.write("README.md", "[Eksik](missing.md) · [Yerel](lab-local/report.html)\n")
        self.write("lab-local/report.html", "x")
        self.write("tool.py", "SOURCE = 'lab-local/report.html'\nOTHER = 'notes.txt'\n")
        self.write("notes.txt", "yalnızca yerel")
        self.write("setup.md", "Komut C:\\\\Users\\\\ayse\\\\proje\\\\run.bat ile çalışır\n")
        git(self.repo, "add", "config.py", "README.md", "tool.py", "setup.md")
        git(self.repo, "commit", "-m", "problems")
        problems = release.inventory()["problems"]
        kinds = {(p["kind"], p["file"].split(":")[0]) for p in problems}
        self.assertIn(("untracked", "new_module.py"), kinds)
        self.assertIn(("untracked", "notes.txt"), kinds)
        self.assertIn(("ignored-unknown", "keys.secret"), kinds)
        self.assertIn(("secret", "config.py"), kinds)
        self.assertIn(("broken-link", "README.md"), kinds)
        self.assertIn(("local-reference", "tool.py"), kinds)
        self.assertIn(("machine-path", "setup.md"), kinds)
        self.assertEqual(sum(1 for p in problems if p["kind"] == "broken-link"), 2)
        self.assertNotIn("abcdefghijklmnop", str(problems))

    def test_cli_exit_code(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(release.main(["inventory"]), 0)
            self.write("stray.py", "")
            self.assertEqual(release.main(["inventory"]), 1)
        self.assertIn("SORUN untracked · stray.py", out.getvalue())


class CleanCheckHelpersTest(InventoryTest):
    def test_unpack_takes_only_committed_files(self):
        self.write("uncommitted.py", "x = 1\n")
        self.write("lab-local/secret.html", "yerel")
        with tempfile.TemporaryDirectory() as tmp:
            release.unpack(Path(tmp))
            names = sorted(p.relative_to(tmp).as_posix() for p in Path(tmp).rglob("*") if p.is_file())
        self.assertEqual(names, [".gitignore", "README.md", "app.py", "data.json", "guide.md"])

    def test_reports_must_not_carry_the_build_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "lab-local").mkdir()
            (folder / "lab-local" / "ok.json").write_text('{"file": "billing/app.py"}', encoding="utf-8")
            (folder / "lab-local" / "bad.html").write_text(f"<p>{folder.resolve().as_posix()}/billing</p>",
                                                           encoding="utf-8")
            self.assertEqual(release.leaks(folder), ["lab-local/bad.html"])


if __name__ == "__main__":
    unittest.main()
