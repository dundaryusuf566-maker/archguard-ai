"""Detect common accidentally committed files and credential shapes without logging values."""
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
