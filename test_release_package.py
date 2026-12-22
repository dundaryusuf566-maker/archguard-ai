import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import release  # noqa: E402
import release_package as rp  # noqa: E402

RULES = """# test
+ README.md
+ CHANGELOG.md
+ package.json
+ package-lock.json
+ .gitignore
+ *.py
+ tools/*.py
+ tools/release-allowlist.txt
+ docs/*.md
- docs/private-*.md  # yalnızca iç kullanım
"""
CRITICAL = ("README.md", "app.py", "tools/helper.py")


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                    *args], cwd=repo, capture_output=True, check=True)


def lock(version):
    return {"name": "demo", "version": version, "lockfileVersion": 3, "requires": True,
            "packages": {"": {"name": "demo", "version": version}}}


class PackageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / "repo"
        self.out = Path(tmp.name) / "out"
        self.repo.mkdir()
        git(self.repo, "init", "-b", "main")
        self.write(".gitignore", "lab-local/\n__pycache__/\n")
        self.write("README.md", "# Demo\n\n**Sürüm** · `1.2.0-rc.1` · aday\n\n[Belge](docs/guide.md)\n")
        self.write("CHANGELOG.md", "# Günlük\n\n## 1.2.0-rc.1 · Aday\n\n- ilk\n")
        self.write("package.json", json.dumps({"name": "demo", "version": "1.2.0-rc.1"}, indent=2) + "\n")
        self.write("package-lock.json", json.dumps(lock("1.2.0-rc.1"), indent=2) + "\n")
        self.write("app.py", "import json\nimport helper\nfrom tools import helper as again\n")
        self.write("tools/helper.py", "VALUE = 1\n")
        self.write("tools/release-allowlist.txt", RULES)
        self.write("docs/guide.md", "# Kılavuz\n\n[Geri](../README.md)\n")
        self.write("docs/private-notes.md", "iç not\n")
        self.commit()
        for target, value in ((release, "ROOT"),):
            patch = mock.patch.object(target, value, self.repo)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(rp, "CRITICAL", CRITICAL)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, text):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))

    def commit(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-m", "change")

    def build(self):
        return rp.build(self.repo, self.out)

    def test_version_agreement_and_set(self):
        self.assertEqual(rp.version_problems(self.repo), [])
        self.write("CHANGELOG.md", "# Günlük\n\n## Yayımlanmamış · Aşama 9\n\n## 1.2.0-rc.1 · Aday\n")
        self.assertTrue(any("CHANGELOG.md" in p for p in rp.version_problems(self.repo)))
        self.write("package.json", json.dumps({"name": "demo", "version": "1.3.0"}, indent=2).replace("\n", "\r\n"))
        rp.set_version(self.repo, "1.3.0")
        found = rp.versions(self.repo)
        self.assertEqual({found[k] for k in ("package.json", "package-lock.json", "package-lock.json packages['']",
                                             "README.md")}, {"1.3.0"})
        self.assertIn(b"\r\n", (self.repo / "package.json").read_bytes(), "line endings kept")
        with self.assertRaises(ValueError):
            rp.set_version(self.repo, "v1")

    def test_rules(self):
        rules = rp.load_rules(RULES + "+ never/*.txt\n")
        included, excluded, unreviewed, unused = rp.select(
            {"README.md", "docs/private-x.md", "docs/guide.md", "notes/todo.txt", "tools/a.py", "tools/sub/b.py"}, rules)
        self.assertEqual(included, ["README.md", "docs/guide.md", "tools/a.py"])
        self.assertEqual(excluded, [{"path": "docs/private-x.md", "reason": "yalnızca iç kullanım"}])
        self.assertEqual(unreviewed, ["notes/todo.txt", "tools/sub/b.py"], "* does not cross folders")
        self.assertIn("+ never/*.txt (satır 12)", unused)
        with self.assertRaises(ValueError):
            rp.load_rules("- secrets/**\n")  # an exclusion needs a reason
        self.assertTrue(rp.forbidden("lab-local/report.html") and rp.forbidden("forge/node_modules/x.js"))
        self.assertFalse(rp.forbidden("docs/lab-local-notes.md"))

    def test_build_verify_and_reproduce(self):
        first = self.build()
        self.assertTrue(first["ok"], first.get("problems"))
        self.assertEqual(first["excluded"], [{"path": "docs/private-notes.md", "reason": "yalnızca iç kullanım"}])
        zip_path = Path(first["zip"])
        self.assertEqual(zip_path.name, "demo-1.2.0-rc.1.zip".replace("demo", "ArchGuard-AI"))
        with zipfile.ZipFile(zip_path) as bundle:
            names = bundle.namelist()
            manifest = json.loads(bundle.read("ArchGuard-AI-1.2.0-rc.1/RELEASE-MANIFEST.json"))
        self.assertNotIn("ArchGuard-AI-1.2.0-rc.1/docs/private-notes.md", names)
        self.assertEqual(manifest["fileCount"], 9)
        self.assertEqual(manifest["commit"], first["commit"])
        result = rp.verify(zip_path)
        self.assertTrue(result["ok"], [c for c in result["checks"] if not c["passed"]])
        sidecar = zip_path.with_name(zip_path.name + ".sha256").read_text(encoding="utf-8")
        self.assertEqual(sidecar, f"{first['sha256']}  {zip_path.name}\n")
        second = self.build()
        self.assertEqual((second["sha256"], second["contentDigest"]), (first["sha256"], first["contentDigest"]))

    def test_unpack_package_for_clean_check(self):
        zip_path = Path(self.build()["zip"])
        with tempfile.TemporaryDirectory() as tmp:
            manifest = rp.unpack_package(zip_path, Path(tmp))
            self.assertTrue((Path(tmp) / "tools" / "helper.py").is_file())
            self.assertEqual(manifest["version"], "1.2.0-rc.1")

    def test_build_refuses(self):
        self.write("app.py", "import json\n")
        self.assertIn("Commit'lenmemiş", self.build()["problems"][0])
        git(self.repo, "checkout", "--", "app.py")
        self.write("notes/todo.txt", "x\n")
        self.commit()
        problems = self.build()["problems"]
        self.assertTrue(any(p.startswith("incelenmemiş dosya: notes/todo.txt") for p in problems))
        self.write("tools/release-allowlist.txt", RULES.replace("+ *.py\n", "+ *.py\n+ notes/*.txt\n")
                   .replace("+ tools/*.py\n", ""))
        self.commit()
        problems = self.build()["problems"]
        self.assertIn("kritik dosya pakette olmayacak: tools/helper.py", problems)
        self.assertTrue(any(p.startswith("incelenmemiş dosya: tools/helper.py") for p in problems))
        self.write("tools/release-allowlist.txt", RULES + "+ notes/*.txt\n")
        self.write("CHANGELOG.md", "# Günlük\n\n## Yayımlanmamış\n")
        self.commit()
        self.assertTrue(any(p.startswith("sürüm: CHANGELOG.md") for p in self.build()["problems"]))

    def rewrite(self, zip_path, change):
        """Rebuild the archive with one change and refresh its checksum, as a careless repack would."""
        with zipfile.ZipFile(zip_path) as bundle:
            entries = {info.filename: bundle.read(info.filename) for info in bundle.infolist()}
        change(entries)
        with zipfile.ZipFile(zip_path, "w") as bundle:
            for name, data in entries.items():
                bundle.writestr(name, data)
        digest = rp.sha256(zip_path.read_bytes())
        zip_path.with_name(zip_path.name + ".sha256").write_text(f"{digest}  {zip_path.name}\n", encoding="utf-8")

    def failed(self, zip_path):
        return {c["step"] for c in rp.verify(zip_path)["checks"] if not c["passed"]}

    def test_verify_catches_damage(self):
        zip_path = Path(self.build()["zip"])
        prefix = "ArchGuard-AI-1.2.0-rc.1/"
        original = zip_path.read_bytes()
        zip_path.write_bytes(original + b"x")
        self.assertEqual(self.failed(zip_path), {"SHA-256 özeti"})

        def tamper(entries):
            entries[prefix + "app.py"] += b"# edited\n"
        zip_path.write_bytes(original)
        self.rewrite(zip_path, tamper)
        self.assertEqual(self.failed(zip_path), {"dosya bütünlüğü"})

        def drop_module(entries):
            # the old 0.10.0-rc.1 archive lacked modules that others import; a matching manifest does not hide it
            del entries[prefix + "tools/helper.py"]
            manifest = json.loads(entries[prefix + "RELEASE-MANIFEST.json"])
            manifest["files"] = [f for f in manifest["files"] if f["path"] != "tools/helper.py"]
            manifest["contentDigest"] = rp.content_digest(manifest["files"])
            entries[prefix + "RELEASE-MANIFEST.json"] = json.dumps(manifest).encode()
        zip_path.write_bytes(original)
        self.rewrite(zip_path, drop_module)
        self.assertEqual(self.failed(zip_path), {"kritik modüller", "Python içe aktarmaları"})
        self.assertEqual(rp.critical_list(self.repo)[1], "bu sürümün listesi", "no tools/release_package.py here")

        def broken_link(entries):
            entries[prefix + "docs/guide.md"] = b"[Yok](missing.md)\n"
            manifest = json.loads(entries[prefix + "RELEASE-MANIFEST.json"])
            for item in manifest["files"]:
                if item["path"] == "docs/guide.md":
                    item.update(sha256=rp.sha256(b"[Yok](missing.md)\n"), bytes=18)
            manifest["contentDigest"] = rp.content_digest(manifest["files"])
            entries[prefix + "RELEASE-MANIFEST.json"] = json.dumps(manifest).encode()
        zip_path.write_bytes(original)
        self.rewrite(zip_path, broken_link)
        self.assertEqual(self.failed(zip_path), {"kılavuz bağlantıları"})

        def escape(entries):
            entries["../evil.py"] = b"x = 1\n"
        zip_path.write_bytes(original)
        self.rewrite(zip_path, escape)
        self.assertIn("arşiv yapısı", self.failed(zip_path))
        self.assertFalse((zip_path.parent.parent / "evil.py").exists())

    def test_a_package_is_held_to_its_own_critical_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "tools" / "release_package.py").write_text('CRITICAL = ("README.md", "old.py")\n', encoding="utf-8")
            self.assertEqual(rp.critical_list(root), (("README.md", "old.py"), "paketin kendi listesi"))
            (root / "tools" / "release_package.py").write_text("CRITICAL = compute()\n", encoding="utf-8")
            self.assertEqual(rp.critical_list(root)[1], "bu sürümün listesi")

    def test_js_imports(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app").mkdir()
            (root / "app" / "package.json").write_text('{"dependencies": {"@forge/api": "1.0.0"}}', encoding="utf-8")
            (root / "app" / "a.js").write_text("import api from '@forge/api';\nconst b = require('./b');\n"
                                                "require('node:fs'); require('path'); require('./gone.cjs');\n"
                                                "require('left-pad');\n", encoding="utf-8")
            (root / "app" / "b.js").write_text("module.exports = 1\n", encoding="utf-8")
            problems = rp.js_imports(root, ["app/a.js", "app/b.js", "app/package.json"])
        self.assertEqual(problems, ["app/a.js:3: './gone.cjs' pakette yok",
                                    "app/a.js:4: 'left-pad' en yakın package.json içinde tanımlı değil"])


if __name__ == "__main__":
    unittest.main()


class RealAllowlistTest(unittest.TestCase):
    """Every tracked file of this repository must be covered by tools/release-allowlist.txt, and every rule must
    match something. Without this test a new file (e.g. docs/en/*.md) only fails at release time."""

    def test_every_tracked_file_has_a_rule(self):
        root = Path(__file__).resolve().parent
        rules = rp.load_rules((root / rp.ALLOWLIST).read_text(encoding="utf-8"))
        included, excluded, unreviewed, unused = rp.select(set(release.tracked_files()), rules)
        self.assertEqual(unreviewed, [], "add a '+' or '-' rule to tools/release-allowlist.txt")
        self.assertEqual(unused, [])
        self.assertEqual([name for name in included if rp.forbidden(name)], [])
