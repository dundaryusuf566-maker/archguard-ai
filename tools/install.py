"""One-step installation (Tur 4), the same on Windows, macOS and Linux.

    ./install.sh               (macOS, Linux)        .\\install.ps1          (Windows PowerShell)
    python tools/install.py [--profile core|full] [--apps] [--offline] [--check] [--json-out FILE]

What it does, in order, and only inside this folder:
1. Checks the tools ArchGuard needs (Python, Git, Node.js and npm, Go; the JDK is optional). For anything
   missing or too old it prints the exact install command for this platform and stops: it never installs
   system software and never asks for administrator rights.
2. Builds the Go analyzer and installs the npm packages from the lock file (tools/project.py setup).
3. Installs the parsers of the chosen profile under .ci-bin with pinned versions:
   core = SARIF and SBOM validation; full = also C#, Rust, API, batch moves, encrypted vault, memory sampling.
4. Writes the `archguard` command into .ci-bin/bin (a small launcher that uses this Python) and says how to
   put that folder on PATH.
5. Proves the installation: `archguard version`, the toolchain check, and the sample analysis, which must
   find the known contract break.

Every step is recorded in lab-local/install.json. Running it again skips nothing and changes nothing outside
this folder; it is safe to repeat after an update (`git pull`).
"""
import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from i18n import safe_console, tr  # noqa: E402

PROFILES = {"core": ["sarif"], "full": ["sarif", "security", "csharp", "rust", "kotlin", "api", "migrate", "perf"]}
BIN = ROOT / ".ci-bin" / "bin"

# How to get each tool on each platform. Linux distributions often ship an old Node.js or Go; the hint
# says so instead of suggesting a package that would fail the version check.
HINTS = {
    "python": {"windows": "winget install Python.Python.3.13", "macos": "brew install python@3.13",
               "debian": "sudo apt install python3 python3-venv", "fedora": "sudo dnf install python3",
               "other": "https://www.python.org/downloads/"},
    "git": {"windows": "winget install Git.Git", "macos": tr("xcode-select --install  (veya: brew install git)"),
            "debian": "sudo apt install git", "fedora": "sudo dnf install git", "other": "https://git-scm.com/downloads"},
    "node": {"windows": "winget install OpenJS.NodeJS.LTS", "macos": "brew install node@22",
             "debian": tr("Node.js 22: https://nodejs.org/en/download (Debian/Ubuntu paketi çoğu zaman eski)"),
             "fedora": "sudo dnf install nodejs22", "other": "https://nodejs.org/en/download"},
    "npm": {"windows": tr("Node.js ile birlikte gelir"), "macos": tr("Node.js ile birlikte gelir"),
            "debian": tr("Node.js ile birlikte gelir"), "fedora": "sudo dnf install nodejs22-npm",
            "other": tr("Node.js ile birlikte gelir")},
    "go": {"windows": "winget install GoLang.Go", "macos": "brew install go",
           "debian": tr("Go: https://go.dev/dl/ (Debian/Ubuntu paketi çoğu zaman eski) veya .ci-bin/go altına açın"),
           "fedora": "sudo dnf install golang", "other": tr("https://go.dev/dl/ (veya .ci-bin/go altına açın)")},
    "jdk": {"windows": "winget install EclipseAdoptium.Temurin.21.JDK", "macos": "brew install openjdk@21",
            "debian": "sudo apt install openjdk-17-jdk-headless", "fedora": "sudo dnf install java-21-openjdk-devel",
            "other": "https://adoptium.net/"},
}


def system():
    """windows, macos, debian (also Ubuntu and derivatives), fedora (also RHEL family) or other."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    try:
        info = Path("/etc/os-release").read_text(encoding="utf-8").lower()
    except OSError:
        return "other"
    if any(word in info for word in ("debian", "ubuntu", "mint", "pop")):
        return "debian"
    if any(word in info for word in ("fedora", "rhel", "centos", "rocky", "alma")):
        return "fedora"
    return "other"


def prerequisites(found=None, where=None):
    """[(tool, state, version text, hint)] where state is ok, missing, old or optional-missing."""
    import toolchain
    found = toolchain.detect() if found is None else found
    where = where or system()
    rows = []
    for name, spec in toolchain.TOOLS.items():
        text, path = found.get(name, (None, None))
        version = toolchain.version_of(text)
        if not path or not version:
            state = "missing" if spec["required"] else "optional-missing"
        elif version < spec["minimum"]:
            state = "old"
        else:
            state = "ok"
        rows.append((name, state, text or "", HINTS[name][where]))
    return rows


def launcher(python=sys.executable, folder=BIN):
    """The `archguard` command for this checkout: a shell script and a .cmd file that run archguard_cli.py
    with the Python that ran the installer."""
    folder.mkdir(parents=True, exist_ok=True)
    cli = ROOT / "archguard_cli.py"
    sh = folder / "archguard"
    sh.write_text(f'#!/bin/sh\nexec "{python}" "{cli}" "$@"\n', encoding="utf-8", newline="\n")
    sh.chmod(0o755)
    (folder / "archguard.cmd").write_text(f'@echo off\r\n"{python}" "{cli}" %*\r\n', encoding="utf-8", newline="")
    return folder


def path_hint(folder, where):
    if where == "windows":
        return f'[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + ";{folder}", "User")'
    profile = "~/.zshrc" if where == "macos" else "~/.bashrc"
    return f"echo 'export PATH=\"{folder}:$PATH\"' >> {profile}"


class Steps:
    def __init__(self):
        self.rows = []

    def run(self, name, command, expected=0):
        print(f"\n== {name}", flush=True)
        started = time.time()
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        try:
            code = subprocess.run(command, cwd=ROOT, env=env).returncode
        except OSError as error:
            code, note = None, str(error)
        else:
            note = ""
        ok = code == expected
        self.rows.append(dict(step=name, ok=ok, exit=code, expected=expected, seconds=round(time.time() - started, 1),
                              note=note))
        if not ok:
            print(tr("  ✗ {0} · çıkış {1}, beklenen {2} {3}", name, code, expected, note).rstrip(), flush=True)
        return ok


def main(argv=None):
    safe_console()
    parser = argparse.ArgumentParser(description=tr("ArchGuard'ı bu klasöre kur ve kurulumu kanıtla"))
    parser.add_argument("--profile", choices=sorted(PROFILES), default="full",
                        help=tr("core: Go, TypeScript, Python, Java ve sözleşme analizi; full: altı dil, API, kasa"))
    parser.add_argument("--apps", action="store_true", help=tr("Forge ve Jira uygulamalarının paketlerini de kur"))
    parser.add_argument("--offline", action="store_true",
                        help=tr("npm paketlerini yalnızca önbellekten kur; ayrıştırıcı kurulumunu atla"))
    parser.add_argument("--check", action="store_true", help=tr("Yalnızca gereksinimleri denetle; hiçbir şey kurma"))
    parser.add_argument("--json-out", type=Path, default=ROOT / "lab-local" / "install.json")
    args = parser.parse_args(argv)
    where = system()
    started = time.time()
    print(tr("ArchGuard kurulumu · {0} · {1} {2} · Python {3}", where, platform.system(), platform.machine(),
             platform.python_version()))
    rows = prerequisites(where=where)
    blocking = [row for row in rows if row[1] in ("missing", "old")]
    print("\n" + tr("Gereksinimler"))
    for name, state, text, hint in rows:
        mark = {"ok": "✓", "optional-missing": "–"}.get(state, "✗")
        label = {"ok": text.splitlines()[0][:60] if text else "", "missing": tr("yok"), "old": tr("eski: {0}", text[:40]),
                 "optional-missing": tr("yok (isteğe bağlı: Java analizi)")}[state]
        print(f"  {mark} {name:<7} {label}")
        if state != "ok":
            print(tr("      Kurmak için: {0}", hint))
    result = dict(version=1, at=time.strftime("%Y-%m-%dT%H:%M:%S"), system=where, machine=platform.machine(),
                  python=platform.python_version(), profile=args.profile, apps=args.apps, offline=args.offline,
                  prerequisites=[dict(tool=n, state=s, found=t.splitlines()[0] if t else "") for n, s, t, _ in rows],
                  steps=[])
    steps = Steps()
    if blocking:
        print("\n" + tr("Eksik araçları kurup yeni bir konsolda bu komutu yeniden çalıştırın."))
        result["result"] = "missing-prerequisites"
    elif args.check:
        result["result"] = "ready"
    else:
        (ROOT / "lab-local").mkdir(exist_ok=True)
        py = sys.executable
        project = [py, "tools/project.py"]
        ok = steps.run(tr("Go analiz aracı ve npm paketleri"),
                       project + ["setup"] + (["--apps"] if args.apps else []) + (["--offline"] if args.offline else []))
        if ok and not args.offline:
            for part in PROFILES[args.profile]:
                ok = steps.run(tr("Ayrıştırıcı · {0}", part), project + [part]) and ok
        folder = launcher()
        cli = [str(folder / ("archguard.cmd" if where == "windows" else "archguard"))]
        if ok:
            ok = steps.run(tr("archguard komutu"), cli + ["version"]) and ok
            ok = steps.run(tr("Araç denetimi"), project + ["doctor"]) and ok
            ok = steps.run(tr("Örnek analiz (bilinen sözleşme kırılmasını bulmalı)"),
                           cli + ["check", "examples/published.json", "examples/proposed.json",
                                  "--consumers", "examples/consumers", "--producers", "examples/producers",
                                  "--architecture", "examples/architecture.json", "--catalog", "examples/services.json",
                                  "--json-out", "lab-local/install-sample.json"], expected=1) and ok
        result["launcher"] = str(folder)
        result["result"] = "installed" if ok else "failed"
        if ok:
            on_path = shutil.which("archguard") is not None
            print("\n" + tr("Kurulum tamam ({0} sn).", round(time.time() - started)))
            print(tr("  Komut: {0}", cli[0]))
            if not on_path:
                print(tr("  'archguard' komutunu her yerden kullanmak için klasörü PATH'e ekleyin:"))
                print("    " + path_hint(folder, where))
            print(tr("  Sonraki adım: {0}", "archguard demo  ·  lab-local/Pilot.html"))
    result["steps"] = steps.rows
    result["seconds"] = round(time.time() - started, 1)
    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(tr("Sonuç · {0} · {1}", result["result"], args.json_out))
    return 0 if result["result"] in ("installed", "ready") else 1


if __name__ == "__main__":
    sys.exit(main())
