"""Tur 2: every user-facing Turkish message has an English entry, and English output has no Turkish left.

The message catalog is locales/en.messages.json: key = the Turkish message as written in the code,
value = its English text with the same {placeholders}. Data (service, team and contract names from
the user's own files) is never translated.
"""
import json
import re
import os
import string
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT))

import i18n_catalog  # noqa: E402
from i18n import messages, tr  # noqa: E402

TURKISH_LETTERS = set("çğıöşüÇĞİÖŞÜ")


def fields(text):
    return sorted((name, conversion) for _, name, _, conversion in string.Formatter().parse(text) if name is not None)


class MessageCatalogTest(unittest.TestCase):
    def test_every_message_in_code_has_english(self):
        catalog = json.loads((ROOT / "locales" / "en.messages.json").read_text(encoding="utf-8"))
        missing = sorted(set(i18n_catalog.keys()) - set(catalog))
        self.assertEqual(missing, [], "python tools/i18n_catalog.py --missing")

    def test_no_stale_entries(self):
        catalog = json.loads((ROOT / "locales" / "en.messages.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(set(catalog) - set(i18n_catalog.keys())), [])

    def test_placeholders_and_edges_match(self):
        catalog = json.loads((ROOT / "locales" / "en.messages.json").read_text(encoding="utf-8"))
        for key, value in catalog.items():
            with self.subTest(key=key):
                for form in value.split("||"):  # "{0} file||{0} files": singular and plural forms
                    self.assertEqual(fields(key), fields(form))
                self.assertEqual(key[:len(key) - len(key.lstrip())], value[:len(value) - len(value.lstrip())])
                self.assertEqual(key[len(key.rstrip()):], value[len(value.rstrip()):])
                # a quoted word ('önerilebilir', '**Sürüm**') is a literal value the user types or the file holds
                self.assertFalse(TURKISH_LETTERS & set(re.sub(r"'[^']*'", "", value)), value)

    def test_no_unwrapped_messages(self):
        """Coverage: tools/i18n_wrap.py --check --broad finds no Turkish string outside tr() in shipped modules,
        apart from what the tool skips on purpose (HTML and code fragments, regex patterns, comparisons and
        lines marked "# i18n: data")."""
        files = sorted(p.relative_to(ROOT).as_posix() for p in list(ROOT.glob("*.py")) + list((ROOT / "tools").glob("*.py"))
                       if not p.name.startswith("test_"))
        result = subprocess.run([sys.executable, str(ROOT / "tools" / "i18n_wrap.py"), "--check", "--broad", *files], cwd=ROOT,
                                capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "")

    def test_no_unwrapped_browser_text(self):
        """The browser pages' scripts: tools/i18n_js.py --check finds no Turkish text outside T(...)."""
        import i18n_js
        for path in sorted(ROOT.glob("*.js")):
            with self.subTest(path.name):
                self.assertEqual(i18n_js.rewrite(path, check=True), [])

    def test_no_unwrapped_html_text(self):
        """HTML written by Python modules: tools/i18n_html.py --check finds no Turkish text outside tr(...)."""
        import i18n_html
        for path in sorted(list(ROOT.glob("*.py")) + list((ROOT / "tools").glob("*.py"))):
            if path.name.startswith("test_") or path.name in ("i18n_html.py", "i18n_js.py", "i18n_wrap.py", "render_plan.py"):
                continue
            with self.subTest(path.name):
                self.assertEqual(i18n_html.rewrite(path, check=True), [])

    def test_turkish_stays_the_default(self):
        self.assertEqual(tr("ölçülemedi", lang="tr"), "ölçülemedi")
        self.assertEqual(tr("ölçülemedi", lang="en"), "not measurable")
        self.assertEqual(tr("{0} eksik", "x", lang="en"), "x missing")
        self.assertEqual(tr("{0} dosya", 1, lang="en"), "1 file")
        self.assertEqual(tr("{0} dosya", 3, lang="en"), "3 files")
        self.assertTrue(messages("en"))


class EnglishOutputTest(unittest.TestCase):
    def run_example(self, lang):
        env = dict(os.environ, ARCHGUARD_LANG=lang, PYTHONIOENCODING="utf-8")
        return subprocess.run(
            [sys.executable, "archguard.py", "examples/published.json", "examples/proposed.json",
             "--consumers", "examples/consumers", "--producers", "examples/producers",
             "--architecture", "examples/policies/organization.json", "--catalog", "examples/services.json"],
            cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")

    def test_english_output_has_no_turkish_beyond_user_data(self):
        catalog = json.loads((ROOT / "examples" / "services.json").read_text(encoding="utf-8"))
        data = {entry.get("team") for entry in catalog.values() if isinstance(entry, dict)}
        output = self.run_example("en").stdout
        for name in sorted(filter(None, data), key=len, reverse=True):
            output = output.replace(name, "")
        self.assertIn("Required field removed: currency", output)
        self.assertEqual([line for line in output.splitlines() if TURKISH_LETTERS & set(line)], [])

    def test_turkish_output_unchanged(self):
        output = self.run_example("tr").stdout
        self.assertIn("Zorunlu alan kaldırıldı: currency", output)
        self.assertIn("Mimari uyum", output)


if __name__ == "__main__":
    unittest.main()
