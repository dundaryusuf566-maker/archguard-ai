"""Toolchain check (stage 12.0.2): `python tools/project.py doctor`.

Lists every tool and parser ArchGuard needs, the version found on this machine,
the minimum supported version and what to do when something is missing. It also
verifies that dependency pins and lock files are consistent. Required tools that
are missing or too old fail the check; optional ones fail only with --strict.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
PIN = re.compile(r"^[A-Za-z0-9_.-]+==[0-9][^\s;]*(\s*;\s*.+)?$")

# minimum, tested versions and install hint; "required" tools block the check
TOOLS = {
    "python": dict(minimum=(3, 10), required=True, tested="3.10.12 (Linux), 3.13.18 (Linux), 3.13.14 (Windows)",
                   hint=tr("https://www.python.org/downloads/ veya 'winget install Python.Python.3.13'")),
    "git": dict(minimum=(2, 30), required=True, tested="2.43 (Linux), 2.56.1 (Windows)",
                hint=tr("'winget install Git.Git' veya paket yöneticiniz")),
    "node": dict(minimum=(20, 0), required=True, tested=tr('22.23 (Linux), 24.20 (Windows); Forge çalışma ortamı nodejs22.x'),
                 hint=tr("'winget install OpenJS.NodeJS.LTS'; Forge uygulamaları için 22 sürümü")),
    "npm": dict(minimum=(10, 0), required=True, tested="10.9 (Linux), 11.19 (Windows)",
                hint=tr('Node.js ile birlikte gelir')),
    "go": dict(minimum=(1, 22), required=True, tested="1.24.7 (Linux), 1.27.5 (Windows)",
               hint=tr("'winget install GoLang.Go' veya Go SDK'yı .ci-bin/go altına açın; ardından tools/project.py setup")),
    "jdk": dict(minimum=(17, 0), required=False, tested=tr('21.0.13 (Linux ve Windows)'),
                hint=tr("'winget install EclipseAdoptium.Temurin.21.JDK'; kurduktan sonra yeni konsol gerekmez")),
}
PARSERS = {
    "csharp": (tr('C# ayrıştırıcısı'), "python tools/project.py csharp"),
    "rust": (tr('Rust ayrıştırıcısı'), "python tools/project.py rust"),
    "api": (tr('Protobuf, GraphQL ve OpenAPI ayrıştırıcıları'), "python tools/project.py api"),
    "migrate": (tr('Altı dilli geçiş ayrıştırıcıları'), "python tools/project.py migrate"),
    "security": (tr('Şifreli kasa (cryptography)'), "python tools/project.py security"),
    "perf": (tr('Kaynak ölçümü (psutil)'), "python tools/project.py perf"),
    "sarif": (tr('SARIF şema doğrulaması (jsonschema)'), "python tools/project.py sarif"),
}


def version_of(text):
    match = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(x) for x in match.groups() if x is not None) if match else None


def output(command):
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=60, encoding="utf-8",
                                errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (result.stdout + result.stderr).strip() if result.returncode == 0 else None


def find_go():
    local = ROOT / ".ci-bin" / "go" / "bin" / ("go.exe" if WINDOWS else "go")
    return str(local) if local.is_file() else shutil.which("go")


def detect():
    found = {"python": (".".join(map(str, sys.version_info[:3])), sys.executable)}
    for name, command in (("git", ["git", "--version"]), ("node", ["node", "--version"]),
                          ("npm", ["npm.cmd" if WINDOWS else "npm", "--version"])):
        path = shutil.which(command[0])
        text = output([path, *command[1:]]) if path else None
        found[name] = (text, path)
    go = find_go()
    found["go"] = (output([go, "version"]) if go else None, go)
    sys.path.insert(0, str(ROOT))
    try:
        from java_analysis import compiler
        javac = compiler()
    finally:
        sys.path.remove(str(ROOT))
    found["jdk"] = (output([str(javac), "-version"]) if javac else None, str(javac) if javac else None)
    return found


def parsers():
    sys.path.insert(0, str(ROOT))
    checks = {}
    try:
        import api_analysis
        import csharp_analysis
        import migration_ast
        import rust_analysis
        probes = {"csharp": csharp_analysis.parser, "rust": rust_analysis.parser, "api": api_analysis.dependencies,
                  "migrate": lambda: migration_ast.parser("go")}
        for name, probe in probes.items():
            try:
                probe()
                checks[name] = True
            except (ValueError, ImportError, OSError):
                checks[name] = False
        import importlib.util
        for name, module in (("security", "cryptography"), ("perf", "psutil"), ("sarif", "jsonschema")):
            folder = str(ROOT / ".ci-bin" / name)
            sys.path.insert(0, folder)
            try:
                checks[name] = importlib.util.find_spec(module) is not None
            finally:
                sys.path.remove(folder)
    finally:
        sys.path.remove(str(ROOT))
    return checks


def consistency():
    problems = []
    for folder in (ROOT, ROOT / "forge", ROOT / "jira-graph"):
        name = folder.relative_to(ROOT).as_posix() or "."
        try:
            package = json.loads((folder / "package.json").read_text(encoding="utf-8"))
            lock = json.loads((folder / "package-lock.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            problems.append(tr('{0}: package.json veya package-lock.json okunamadı ({1})', name, error))
            continue
        if lock.get("lockfileVersion") != 3:
            problems.append(tr('{0}: package-lock.json lockfileVersion 3 olmalı', name))
        root = lock.get("packages", {}).get("", {})
        for key in ("dependencies", "devDependencies"):
            if (package.get(key) or {}) != (root.get(key) or {}):
                problems.append(tr("{0}: {1} package.json ile kilit dosyasında farklı; 'npm install' ile kilidi yenileyin", name, key))
        for spec in {**package.get("dependencies", {}), **package.get("devDependencies", {})}.values():
            if not re.fullmatch(r"\d+\.\d+\.\d+", spec):
                problems.append(tr('{0}: bağımlılık tam sürüme sabitlenmemiş: {1}', name, spec))
    for path in sorted(ROOT.glob("requirements*.txt")):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            line = line.split("#", 1)[0].strip()
            if line and not PIN.match(line):
                problems.append(tr('{0}:{1}: tam sürüme sabitlenmemiş: {2}', path.name, number, line))
    for manifest in (ROOT / "forge" / "manifest.yml", ROOT / "jira-graph" / "manifest.yml"):
        if "nodejs22.x" not in manifest.read_text(encoding="utf-8"):
            problems.append(tr('{0}: Forge çalışma ortamı nodejs22.x değil', manifest.relative_to(ROOT).as_posix()))
    return problems


def report(strict=False):
    found = detect()
    rows, failed = [], False
    for name, rule in TOOLS.items():
        text, path = found[name]
        version = version_of(text) if name != "python" else tuple(sys.version_info[:3])
        if version and name == "jdk" and version[0] == 1:
            version = version[1:]
        ok = version is not None and version[:2] >= rule["minimum"]
        status = "ok" if ok else ("eksik" if version is None else "eski")  # i18n: data
        if not ok and (rule["required"] or strict):
            failed = True
        rows.append(dict(tool=name, status=status, version=".".join(map(str, version)) if version else None,
                         minimum=".".join(map(str, rule["minimum"])), required=rule["required"], path=path,
                         tested=rule["tested"], hint=None if ok else rule["hint"]))
    optional = []
    for name, ok in parsers().items():
        label, command = PARSERS[name]
        if not ok and strict:
            failed = True
        optional.append(dict(parser=name, label=label, installed=ok, hint=None if ok else command))
    sys.path.insert(0, str(ROOT))
    try:
        import local_browser
        browser, source = local_browser.find()
    finally:
        sys.path.remove(str(ROOT))
    problems = consistency()
    import hygiene
    secrets_found = [dict(file=name, kind=label) for name, label in hygiene.stray_secrets(ROOT)]
    failed = failed or bool(problems) or bool(secrets_found)
    return {"tools": rows, "parsers": optional, "browser": browser, "browserSource": source,
            "lockProblems": problems, "straySecrets": secrets_found, "ok": not failed, "strict": strict}


def lines(result):
    mark = {"ok": "✓", "eksik": "✗", "eski": "!"}
    yield tr('Araç zinciri')
    for row in result["tools"]:
        need = tr('gerekli') if row["required"] else tr('isteğe bağlı')
        yield (tr('  {0} {1:<7} {2:<10} en az {3:<6} ({4}) · doğrulanan: {5}', mark[row['status']], row['tool'], row['version'] or '—', row['minimum'], need, row['tested']))
        if row["hint"]:
            yield f"      → {row['hint']}"
    yield tr('Ayrıştırıcılar')
    for row in result["parsers"]:
        yield f"  {'✓' if row['installed'] else '–'} {row['parser']:<9} {row['label']}" + (
            tr(" · kurulum: {0}", row["hint"]) if row["hint"] else "")
    yield "  " + (tr('✓ Chrome testi etkin ({0}): {1}', result['browserSource'], result['browser']) if result["browser"]
                  else tr('– Chrome testi kapalı ({0}): Chrome kurun veya ARCHGUARD_BROWSER ile chrome.exe yolunu verin', result['browserSource']))
    yield tr('Sürüm sabitleme')
    if result["lockProblems"]:
        for problem in result["lockProblems"]:
            yield f"  ✗ {problem}"
    else:
        yield tr('  ✓ requirements*.txt tam sürüme sabit, üç npm kilidi package.json ile tutarlı, Forge nodejs22.x')
    yield tr('Gizli değerler')
    if result["straySecrets"]:
        for item in result["straySecrets"]:
            yield tr('  ✗ {0}: {1} · dosyadan silin, gizli değer yöneticisine veya ortama taşıyın', item['file'], item['kind'])
            yield tr('      ve değeri değiştirin (kasa: rekey, yayıncı: rotate-issuer); dosyaya yazılmış değer sızmış sayılır')
    else:
        yield tr('  ✓ Çalışma klasöründe anahtar, erişim veya oturum değeri yok')
    yield tr('Sonuç · ') + (tr('hazır') if result["ok"] else tr('eksik var') + (" (--strict)" if result["strict"] else ""))


def main(strict=False, json_out=None):
    if hasattr(sys.stdout, "reconfigure"):  # Turkish Windows code pages have no check mark
        sys.stdout.reconfigure(errors="replace")
    result = report(strict)
    for line in lines(result):
        print(line)
    if json_out:
        Path(json_out).parent.mkdir(parents=True, exist_ok=True)
        Path(json_out).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return 0 if result["ok"] else 1
