import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import release  # noqa: E402
import release_handover as handover  # noqa: E402


def git(repo, *args, name="T", email="t@example.invalid"):
    subprocess.run(["git", "-c", f"user.name={name}", "-c", f"user.email={email}", "-c", "commit.gpgsign=false",
                    *args], cwd=repo, capture_output=True, check=True)


class GuardTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        (self.folder / "sitecustomize.py").write_text(handover.PY_GUARD, encoding="utf-8")
        (self.folder / "net-guard.cjs").write_text(handover.NODE_GUARD, encoding="utf-8")
        self.log = self.folder / "net.log"
        self.env = {k: v for k, v in os.environ.items() if k.upper() not in handover.PROXIES}
        self.env.update(PYTHONPATH=str(self.folder), ARCHGUARD_NET_LOG=str(self.log),
                        NODE_OPTIONS=f'--require "{(self.folder / "net-guard.cjs").as_posix()}"')

    def run_python(self, code):
        # A plain "python -c" writes its errors in the code page; UTF-8 keeps the check independent of it.
        return subprocess.run([sys.executable, "-c", code], env=dict(self.env, PYTHONIOENCODING="utf-8"),
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def test_python_guard_refuses_remote_and_allows_loopback(self):
        result = self.run_python("import socket; socket.create_connection(('api.atlassian.com', 443), timeout=5)")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("network access is closed", result.stderr)
        result = self.run_python("import socket\n"
                                 "s = socket.socket(); s.bind(('127.0.0.1', 0)); s.listen(1)\n"
                                 "c = socket.create_connection(s.getsockname(), timeout=5); c.close(); print('ok')")
        self.assertEqual(result.stdout.strip(), "ok", result.stderr)
        self.assertEqual(self.log.read_text(encoding="utf-8").split(), ["python", "api.atlassian.com"])

    @unittest.skipUnless(shutil.which("node"), "Node.js required")
    def test_node_guard_refuses_remote(self):
        result = subprocess.run(["node", "-e", "require('https').get('https://api.bitbucket.org')"], env=self.env,
                                capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("network access is closed", result.stderr)
        self.assertIn("node api.bitbucket.org", self.log.read_text(encoding="utf-8"))

    def test_secret_like_names(self):
        names = ["BITBUCKET_TOKEN", "ATLASSIAN_API_TOKEN", "GH_TOKEN", "MY_PASSWORD", "JIRA_SITE", "PATH", "HOME",
                 "ARCHGUARD_POLICY", "GOPATH", "LANG"]
        self.assertEqual([n for n in names if handover.SECRET_NAME.search(n)],
                         ["BITBUCKET_TOKEN", "ATLASSIAN_API_TOKEN", "GH_TOKEN", "MY_PASSWORD", "JIRA_SITE"])


class RollbackHelpersTest(unittest.TestCase):
    def test_installed_release_integrity_and_report_comparison(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "a.py").write_bytes(b"x = 1\n")  # bytes: text mode would add \r on Windows
            manifest = {"files": [{"path": "a.py", "sha256": hashlib.sha256(b"x = 1\n").hexdigest()},
                                  {"path": "gone.py", "sha256": "0" * 64}]}
            self.assertEqual(handover.tree_digest(folder, manifest), ["gone.py"])
            (folder / "a.py").write_bytes(b"x = 2\n")
            self.assertEqual(handover.tree_digest(folder, manifest), ["a.py", "gone.py"])
        report = {"result": "FAILED", "findings": [1], "head": "abc", "eventSdks": ["x"]}
        self.assertEqual(handover.comparable(report), handover.comparable(dict(report, eventSdks=["y"])))
        self.assertNotEqual(handover.comparable(report), handover.comparable(dict(report, findings=[])))


class HistoryCheckTest(unittest.TestCase):
    def test_secret_removed_later_is_still_in_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-b", "main")
            (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
            fake = "API_" + "TOKEN = '" + "abcdefghijklmnopqrstuvwxyz" + "'\n"  # built at run time
            (repo / "config.py").write_text(fake, encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "leak", name="ArchGuard", email="archguard@localhost")
            (repo / "config.py").unlink()
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "remove")
            with mock.patch.object(release, "ROOT", repo):
                result = release.history_check()
        self.assertEqual(result["commits"], 2)
        self.assertEqual([(f["path"], f["labels"]) for f in result["findings"]],
                         [("config.py", ["credential assignment"])])
        self.assertEqual({a["identity"]: a["placeholder"] for a in result["authors"]},
                         {"ArchGuard <archguard@localhost>": True, "T <t@example.invalid>": True})
        blob = result["findings"][0]["blob"]
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-b", "main")
            (repo / "config.py").write_text(fake, encoding="utf-8")
            git(repo, "add", "-A")
            git(repo, "commit", "-m", "fake test value")
            repo_file = repo / "tools" / "history-exemptions.txt"
            repo_file.parent.mkdir()
            repo_file.write_text(f"{blob} config.py  # sahte test değeri\n{'f' * 40} old.py  # eski\n", encoding="utf-8")
            with mock.patch.object(release, "ROOT", repo):
                exemptions = release.history_check()
        self.assertEqual(exemptions["findings"], [])
        self.assertEqual([r["reason"] for r in exemptions["reviewed"]], ["sahte test değeri"])
        self.assertEqual(exemptions["exemptionProblems"], [f"kullanılmayan muafiyet: {'f' * 40} old.py"])
        self.assertEqual(release.load_exemptions("abc config.py\n")[1],
                         ["tools/history-exemptions.txt:1: '<40 haneli blob> <yol>  # gerekçe' bekleniyor"])


if __name__ == "__main__":
    unittest.main()
