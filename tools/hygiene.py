"""Detect common accidentally committed files and credential shapes without logging values."""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import os
import re
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCAL = {".ci-bin", "lab-local", "node_modules", "__pycache__", ".venv"}
PATTERNS = {
    "private key": rb"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    "token": rb"(?:ATATT[A-Za-z0-9_=-]{32,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})",
    "credential assignment": rb"""(?i)\b(?:[A-Z0-9_]*API_TOKEN|[A-Z0-9_]*API_KEY|[A-Z0-9_]*PASSWORD|CLIENT_SECRET)\s*[:=]\s*["'][^"'\r\n]{16,}["']""",
    "url credentials": rb"(?i)(?:https?|postgres(?:ql)?|mysql)://[^\s/:@]+:[^\s/@]+@",
}


# Secrets must live in a secret manager or the environment, never in files of the working folder
# (12.1.3). These shapes are what our own keys and sessions look like when pasted into a file.
PLACEMENT = {
    tr("ArchGuard anahtarı"): rb"ARCHGUARD_(?:NEW_)?(?:PREVIOUS_)?(?:VAULT|ISSUER)_KEY\s*[:=]\s*[\"']?[0-9a-f]{64}",
    tr("erişim değeri"): rb"ARCHGUARD_ACCESS_TOKEN\s*[:=]\s*[\"']?[0-9a-f]{64}",
    tr("oturum değeri"): rb"ags1\.[A-Za-z0-9_-]{40,}\.[A-Za-z0-9_-]{40,}",
}
PLACEMENT_SKIP = {".git", "node_modules", ".ci-bin", "__pycache__", ".venv"}


def stray_secrets(root, limit=4_000_000):
    """(relative path, label) for every file under ``root`` that holds a key or session value. No values."""
    found = []
    paths = []
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in PLACEMENT_SKIP)  # never descend into tool folders
        paths += [Path(folder) / name for name in files]
    for path in sorted(paths):
        relative = path.relative_to(root)
        if path.suffix == ".sqlite" or path.is_symlink() or not path.is_file():
            continue
        try:
            if path.stat().st_size > limit:
                continue
            content = path.read_bytes()
        except OSError:
            continue
        for label, pattern in PLACEMENT.items():
            if re.search(pattern, content):
                found.append((relative.as_posix(), label))
    return found


def findings(path, content):
    if (LOCAL.intersection(path.parts) or path.name.endswith(".archguard-backup.json")
            or path.name in {".npmrc", "archguard.json", "services.local.json"}
            or (path.name.startswith(".env") and path.name != ".env.example")
            or path.suffix.lower() in {".pem", ".key", ".p12", ".pfx", ".exe"}):
        yield "local file"
    for label, pattern in PATTERNS.items():
        if re.search(pattern, content):
            yield label


def main():
    files = subprocess.check_output(["git", "ls-files", "--cached", "-z"], cwd=ROOT)
    paths = [Path(entry.decode("utf-8")) for entry in files.split(b"\0") if entry]
    failed = False
    for path in paths:
        file = ROOT / path
        if file.is_symlink() or not file.is_file():
            print(f"{path}: missing file or symbolic link")
            failed = True
            continue
        for label in findings(path, file.read_bytes()):
            print(f"{path}: {label}")
            failed = True
    print(f"Source hygiene: {len(paths)} tracked paths")
    return int(failed or not paths)


if __name__ == "__main__":
    sys.exit(main())
