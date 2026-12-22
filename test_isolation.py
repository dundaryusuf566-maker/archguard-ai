import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import isolation_check  # noqa: E402


class IsolationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        try:
            import identity
            identity.Issuer("0" * 64)
        except ImportError:
            self.skipTest("python tools/project.py security")

    def test_three_organizations_with_the_same_names_stay_apart(self):
        result = isolation_check.check(self.home)
        self.assertTrue(result["ok"])
        names = [c["check"] for c in result["checks"]]
        for expected in ("yanlış kuruluş · acme/alpha oturumu → globex/alpha", "aynı rapor adı · iki kasa",
                         "erişim kaldırıldı · sonraki istek", "anahtar değişimi · eski anahtar reddedildi",
                         "rapor silindi · aynı adlı rapor diğer kasada duruyor", "kaynak içeriği sızmadı",
                         "oturum değeri sızmadı"):
            self.assertIn(expected, names)

    def test_the_leak_check_finds_a_planted_leak(self):
        original = isolation_check.Run.leak_checks

        def leaky(run):
            (run.home / "acme" / "alpha" / "debug.log").write_text(f"scan ok {run.canary}\n", encoding="utf-8")
            original(run)

        with mock.patch.object(isolation_check.Run, "leak_checks", leaky):
            with self.assertRaises(AssertionError) as caught:
                isolation_check.check(self.home)
        self.assertIn("acme/alpha/debug.log", str(caught.exception).replace("\\", "/"))


if __name__ == "__main__":
    unittest.main()
