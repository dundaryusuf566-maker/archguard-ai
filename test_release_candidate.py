"""14.0: frozen record, known-limit parsing and the signed, separate release decision."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import release_candidate as rc

ROOT = Path(__file__).resolve().parent


class RecordTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        for target, value in (("folder", lambda ver: self.dir), ("version", lambda: "9.9.9-rc.1")):
            patcher = patch.object(rc, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def write(self, status="tam"):
        rec = dict(version="9.9.9-rc.1", commit="a" * 40, preflight=dict(status=status, failed=[], notRun=[], steps=[]),
                   package=dict(zip="x.zip", sha256="b" * 64, contentDigest="c" * 64, files=1), commitDate="2026-12-20",
                   features=[], locks={}, otherPackages=[], openLimits=[], closedLimits=[])
        rec["digest"] = rc.sha(json.dumps(rec, ensure_ascii=False, sort_keys=True).encode())
        (self.dir / "record.json").write_text(json.dumps(rec), encoding="utf-8")
        return rec

    def test_open_limits_come_from_the_document(self):
        text = (ROOT / "docs/Bilinen-Sinirlar.md").read_text(encoding="utf-8")
        open_, closed = rc.open_limits(text)
        ids = [item["id"] for item in open_]
        for expected in ("I1", "B2", "J2", "C2", "D1", "E3"):
            self.assertIn(expected, ids)
        self.assertIn("O1", closed)
        self.assertNotIn("O1", ids)

    def test_decision_is_separate_per_channel_and_bound_to_digest(self):
        with patch("builtins.print"):
            rec = self.write()
            out = rc.decide("Yusuf Dundar", "yayınla", "bekle", "kapsam-dışı", "ilk aday")
        self.assertEqual((out["decision"]["local"], out["decision"]["cloud"], out["decision"]["github"]),
                         ("yayınla", "bekle", "kapsam-dışı"))
        self.assertEqual(out["decision"]["recordDigest"], rec["digest"])
        self.assertIn("İmza: Yusuf Dundar", (self.dir / "record.md").read_text(encoding="utf-8"))

    def test_incomplete_preflight_only_allows_wait(self):
        self.write(status="yalnızca doğrulanmış yerel kapsam")
        with self.assertRaisesRegex(ValueError, "bekle"):
            rc.decide("Yusuf Dundar", "yayınla", "bekle", "bekle")
        with patch("builtins.print"):
            rc.decide("Yusuf Dundar", "bekle", "bekle", "bekle")

    def test_tampered_record_refused(self):
        rec = self.write()
        rec["commit"] = "f" * 40
        (self.dir / "record.json").write_text(json.dumps(rec), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "değiştirilmiş"):
            rc.decide("Yusuf Dundar", "bekle", "bekle", "bekle")
        with self.assertRaises(ValueError):
            self.write()
            rc.decide("  ", "bekle", "bekle", "bekle")

    def test_cli_choices_and_features(self):
        with self.assertRaises(SystemExit):
            rc.main(["decide", "--by", "x", "--local", "belki", "--cloud", "bekle", "--github", "bekle"])
        steps = {s for _, needed, _ in rc.FEATURES for s in needed}
        self.assertLessEqual(steps, set(rc.STEPS))
        live = {name: state for name, _, state in rc.FEATURES}
        self.assertIn("canlı doğrulanmadı", live["Bitbucket PR doğrulaması ve Forge"])

    def test_preflight_refuses_unknown_step(self):
        with patch("sys.stderr"):
            self.assertEqual(rc.main(["preflight", "--steps", "package,deploy"]), 2)


if __name__ == "__main__":
    unittest.main()
