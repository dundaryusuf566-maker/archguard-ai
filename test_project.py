import unittest
from pathlib import Path

from tools.hygiene import findings


class SourceHygieneTest(unittest.TestCase):
    def test_private_files_are_rejected_even_if_force_added(self):
        for name in ("lab-local/report.json", ".env.local", "cert.pem", ".ci-bin/tool.exe",
                     "jira-graph/node_modules/lib/index.js", "sub/.npmrc"):
            with self.subTest(name=name):
                self.assertIn("local file", list(findings(Path(name), b"")))

    def test_diagnostics_never_echo_values(self):
        for sample in (b"ATATT" + b"x" * 48, b"https://" + b"example:placeholder@example.test",
                       b"API_TOKEN = '" + b"x" * 20 + b"'",
                       b"-----BEGIN " + b"PRIVATE KEY-----"):
            result = list(findings(Path("config.py"), sample))
            self.assertTrue(result)
            self.assertNotIn(sample.decode(), str(result))

    def test_environment_lookups_are_allowed(self):
        self.assertEqual(list(findings(Path("example.py"), b"os.getenv('API_TOKEN')")), [])
