"""15.0.4: Turkish and English catalogs stay complete and are used."""
import json
import os
import re
import string
import unittest
from pathlib import Path
from unittest.mock import patch

import i18n

ROOT = Path(__file__).resolve().parent
USERS = ("sarif.py", "pr_review.py", "archguard_cli.py")


def fields(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


class CatalogTests(unittest.TestCase):
    def test_same_keys_and_placeholders(self):
        tr, en = i18n.catalog("tr"), i18n.catalog("en")
        self.assertEqual(set(tr), set(en), "eksik çeviri anahtarı")
        for key in tr:
            self.assertEqual(fields(tr[key]), fields(en[key]), key)
            self.assertTrue(en[key].strip(), key)
            self.assertFalse(re.search(r"[çğıöşüÇĞİÖŞÜ]", en[key]), f"İngilizce katalogda Türkçe harf: {key}")

    def test_every_key_used_in_code_exists(self):
        keys = set(i18n.catalog("tr"))
        used = set()
        for name in USERS:
            text = (ROOT / name).read_text(encoding="utf-8")
            used |= set(re.findall(r"""\bt\(\s*["']([\w.]+)["']""", text))
            prefixes = re.findall(r"""\bt\(\s*f["']([\w.]+)\{""", text)
            for prefix in prefixes:
                self.assertTrue(any(k.startswith(prefix) for k in keys), prefix)
        self.assertEqual(used - keys, set())

    def test_language_selection(self):
        self.assertEqual(i18n.language("en_US"), "en")
        self.assertEqual(i18n.language("de"), "en")
        with patch.dict(os.environ, {"ARCHGUARD_LANG": "en"}):
            self.assertEqual(i18n.t("pr.title.passed"), "🟢 Check passed")
            import sarif
            doc = sarif.convert({"findings": [], "architecture": {"after": {"violations": [
                {"rule": "cycle", "path": ["a", "b", "a"], "evidence": [{"caller": {"file": "a.py", "line": 2}}]}]}}})
            self.assertTrue(doc["runs"][0]["results"][0]["message"]["text"].startswith("Cyclic dependency"))
        with patch.dict(os.environ, {"ARCHGUARD_LANG": ""}):  # English unless Turkish is asked for
            self.assertEqual(i18n.t("pr.title.passed"), "🟢 Check passed")
            self.assertEqual(i18n.tr("ölçülemedi"), "not measurable")
        with patch.dict(os.environ, {"ARCHGUARD_LANG": "tr"}):
            self.assertEqual(i18n.t("pr.title.passed"), "🟢 Denetim geçti")
            self.assertEqual(i18n.tr("ölçülemedi"), "ölçülemedi")
        with self.assertRaises(KeyError):
            i18n.t("yok.boyle.bir.anahtar")

    def test_console_without_turkish_letters_does_not_crash(self):
        # The first Windows CI run failed here: a cp1252 pipe cannot encode "ı".
        import subprocess
        import sys
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        env.pop("PYTHONUTF8", None)
        for command in (["archguard_cli.py", "check"], ["archguard.py"]):
            run = subprocess.run([sys.executable, *command, "examples/published.json", "examples/proposed.json",
                                  "--consumers", "examples/consumers"], cwd=ROOT, env=env, capture_output=True,
                                 timeout=300)
            self.assertEqual(run.returncode, 1, run.stderr.decode("utf-8", "replace")[-400:])
            self.assertIn("currency", run.stdout.decode("utf-8"))

    def test_english_documents_exist_and_link(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for target in ("docs/en/Installation.md", "docs/en/Policy-Guide.md", "LICENSE"):
            self.assertIn(target, readme)
            self.assertTrue((ROOT / target).is_file(), target)
        self.assertIn("(README.tr.md)", readme)
        self.assertIn("(README.md)", (ROOT / "README.tr.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
