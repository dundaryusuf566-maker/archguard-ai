"""JDK discovery when javac is not on PATH (stage 12.0.2)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import java_analysis


class DiscoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for vendor, name in (("Eclipse Adoptium", "jdk-21.0.13.102-hotspot"), ("Eclipse Adoptium", "jdk-17.0.9.9-hotspot"),
                             ("Java", "jdk1.8.0_301"), ("Zulu", "zulu-11"), ("Microsoft", "jdk-25.0.1.8-hotspot-broken")):
            binary = self.root / vendor / name / "bin" / "javac.exe"
            binary.parent.mkdir(parents=True)
            if not name.endswith("broken"):
                binary.write_text("", encoding="utf-8")

    def patterns(self):
        return [str(self.root / vendor / "*" / "bin" / "javac.exe") for vendor in java_analysis.VENDORS]

    def test_newest_supported_jdk_is_chosen_when_path_has_none(self):
        with mock.patch.object(java_analysis.shutil, "which", return_value=None), \
                mock.patch.dict(os.environ, {}, clear=False), \
                mock.patch.object(java_analysis, "search_patterns", self.patterns):
            os.environ.pop("JAVA_HOME", None)
            found = java_analysis.installed()
            chosen = java_analysis.compiler()
        self.assertEqual([p.parents[1].name for p in found], ["jdk-21.0.13.102-hotspot", "jdk-17.0.9.9-hotspot"])
        self.assertEqual(chosen.parents[1].name, "jdk-21.0.13.102-hotspot")

    def test_version_parsing(self):
        for name, expected in (("jdk-21.0.13.102-hotspot", 21), ("jdk1.8.0_301", 8), ("zulu-11", 11),
                               ("temurin-17.jdk", 17), ("openjdk", 0)):
            self.assertEqual(java_analysis.major(name), expected, name)

    def test_path_takes_precedence(self):
        with mock.patch.object(java_analysis.shutil, "which", return_value=str(self.root / "Java" / "javac")):
            self.assertEqual(java_analysis.compiler().name, "javac")


if __name__ == "__main__":
    unittest.main()
