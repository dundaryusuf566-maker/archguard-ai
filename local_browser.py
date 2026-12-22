"""Find a local Chromium-based browser for the optional dashboard smoke test.

ARCHGUARD_BROWSER wins when set: a path to chrome/chromium/msedge, or "off" to disable the test.
Otherwise the usual install locations are searched, so a fresh console needs no setup.
"""
from i18n import tr
import os
import shutil
import sys
from pathlib import Path

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge",
         "microsoft-edge")
OFF = {"0", "off", "false", "no", "kapalı", "kapali"}  # i18n: data (values the user types)


def candidates(environ=None, platform=None):
    environ = os.environ if environ is None else environ
    platform = platform or sys.platform
    if platform.startswith("win"):
        # Windows keys are case-insensitive; a copied environment dict may hold them in upper case.
        upper = {key.upper(): value for key, value in environ.items()}
        roots = [upper.get(key) for key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        for root in filter(None, roots):
            yield Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe"
            yield Path(root) / "Chromium" / "Application" / "chrome.exe"
            yield Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    elif platform == "darwin":
        for app in ("Google Chrome", "Chromium", "Microsoft Edge"):
            yield Path("/Applications") / f"{app}.app" / "Contents" / "MacOS" / app


def find(environ=None, platform=None, which=shutil.which):
    """Return (path, source) or (None, reason). source is 'ARCHGUARD_BROWSER', 'PATH' or 'standart klasör'."""
    environ = os.environ if environ is None else environ
    chosen = (environ.get("ARCHGUARD_BROWSER") or "").strip().strip('"')
    if chosen.casefold() in OFF:
        return None, tr('ARCHGUARD_BROWSER ile kapatıldı')
    if chosen:
        if Path(chosen).is_file():
            return chosen, "ARCHGUARD_BROWSER"
        return None, tr('ARCHGUARD_BROWSER bulunamadı: {0}', chosen)
    for name in NAMES:
        path = which(name)
        if path:
            return path, "PATH"
    for path in candidates(environ, platform):
        if path.is_file():
            return str(path), tr('standart klasör')
    return None, tr('Chrome, Chromium veya Edge bulunamadı')


def path():
    return find()[0]


def dump_dom(url, profile, *, window="1366,900", budget=5000, timeout=90, attempts=2):
    """Run the local Chromium headless on a page and return what --dump-dom printed (bytes). A cold start on a
    busy CI runner (macOS first launch) can take long: a timed-out attempt is retried once with a fresh profile."""
    import subprocess
    browser = path()
    for attempt in range(attempts):
        command = [browser, "--headless=new", "--disable-background-networking", "--no-first-run",
                   "--disable-extensions", "--disable-sync", "--disable-gpu", f"--virtual-time-budget={budget}",
                   f"--user-data-dir={Path(profile)}-{attempt}", "--dump-dom", f"--window-size={window}", url]
        try:
            return subprocess.run(command, capture_output=True, timeout=timeout).stdout
        except subprocess.TimeoutExpired:
            if attempt + 1 == attempts:
                raise
    return b""
