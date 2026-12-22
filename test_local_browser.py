import tempfile
import unittest
from pathlib import Path

import local_browser


class LocalBrowserTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def install(self, *parts):
        path = self.root.joinpath(*parts)
        path.parent.mkdir(parents=True)
        path.write_text("", encoding="utf-8")
        return str(path)

    def test_explicit_path_wins_and_a_wrong_one_is_reported(self):
        chrome = self.install("custom", "chrome.exe")
        self.assertEqual(local_browser.find({"ARCHGUARD_BROWSER": f'"{chrome}"'}, which=lambda _: None),
                         (chrome, "ARCHGUARD_BROWSER"))
        path, reason = local_browser.find({"ARCHGUARD_BROWSER": str(self.root / "missing.exe")}, which=lambda _: "x")
        self.assertIsNone(path)
        self.assertIn("missing.exe", reason)

    def test_off_disables_even_when_installed(self):
        self.assertEqual(local_browser.find({"ARCHGUARD_BROWSER": "off"}, which=lambda _: "/usr/bin/chrome")[0], None)

    def test_path_lookup(self):
        found = local_browser.find({}, which=lambda name: "/opt/chromium" if name == "chromium" else None)
        self.assertEqual(found, ("/opt/chromium", "PATH"))

    def test_windows_standard_folders_without_a_new_console(self):
        """A fresh console with no ARCHGUARD_BROWSER still finds Chrome; key case does not matter."""
        chrome = self.install("Program Files", "Google", "Chrome", "Application", "chrome.exe")
        for key in ("ProgramFiles", "PROGRAMFILES"):
            env = {key: str(self.root / "Program Files")}
            self.assertEqual(local_browser.find(env, "win32", lambda _: None), (chrome, "standart klasör"))

    def test_windows_edge_when_chrome_is_absent(self):
        edge = self.install("x86", "Microsoft", "Edge", "Application", "msedge.exe")
        env = {"ProgramFiles": str(self.root / "none"), "ProgramFiles(x86)": str(self.root / "x86")}
        self.assertEqual(local_browser.find(env, "win32", lambda _: None)[0], edge)

    def test_nothing_found(self):
        path, reason = local_browser.find({"LOCALAPPDATA": str(self.root)}, "win32", lambda _: None)
        self.assertIsNone(path)
        self.assertIn("bulunamadı", reason)


if __name__ == "__main__":
    unittest.main()
