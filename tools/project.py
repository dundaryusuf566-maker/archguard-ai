"""Local setup and release checks. No service account or Forge CLI needed."""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"
BINARY = Path(".ci-bin") / ("archguard-go.exe" if WINDOWS else "archguard-go")
PYTHON = sys.executable
NPM = shutil.which("npm.cmd" if WINDOWS else "npm") or "npm"


def run(*args, cwd=ROOT, expected=0, lang=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1",
               ARCHGUARD_TEST_PYTHON=PYTHON, GOTOOLCHAIN="local", CGO_ENABLED="0")
    if lang:
        env["ARCHGUARD_LANG"] = lang
    print("+", *args, flush=True)
    result = subprocess.run(args, cwd=cwd, env=env)
    if result.returncode != expected:
        raise SystemExit(f"Expected exit {expected}, got {result.returncode}: {args[0]}")


def setup(offline, apps):
    local = ROOT / ".ci-bin/go/bin" / ("go.exe" if WINDOWS else "go")
    go = str(local) if local.is_file() else shutil.which("go")
    if not go:
        raise SystemExit("Go SDK missing. Put Go on PATH or install it under .ci-bin/go.")
    run(go, "version")
    (ROOT / BINARY).parent.mkdir(exist_ok=True)
    run(go, "build", "-trimpath", "-o", BINARY, "go-producer/main.go")
    flags = ["--ignore-scripts", "--no-audit", "--no-fund"]
    if offline:
        flags.append("--offline")
    run(NPM, "ci", *flags)
    if apps:
        for name in ("forge", "jira-graph"):
            run(NPM, "ci", *flags, cwd=ROOT / name)
        run(NPM, "run", "build", cwd=ROOT / "jira-graph")


def check(strict=False, allow_skip=()):
    if not (ROOT / BINARY).is_file():
        raise SystemExit("Build the Go analyzer first with tools/project.py setup.")
    package = json.loads((ROOT / "package.json").read_bytes())
    lock = json.loads((ROOT / "package-lock.json").read_bytes())
    for key in ("name", "version"):
        if not package.get(key) or package[key] != lock[key] or package[key] != lock["packages"][""][key]:
            raise SystemExit(f"package-lock.json differs from package.json: {key}")
    print("ArchGuard AI", package["version"], flush=True)
    # The console scrolls away; lab-local/check.json keeps the outcome of every step for later review.
    steps = [("python", [PYTHON, "tools/strict_tests.py", *[arg for text in allow_skip for arg in ("--allow-skip", text)]]
              if strict else [PYTHON, "-m", "unittest", "discover", "-q"]),
             ("node", [NPM, "test"]), ("benchmark", [NPM, "run", "benchmark"])]
    summary = dict(version=package["version"], strict=strict, started=time.strftime("%Y-%m-%dT%H:%M:%S"),
                   python=platform.python_version(), platform=platform.platform(), steps={})
    try:
        for name, command in steps:
            summary["steps"][name] = "failed"
            run(*command, lang="tr" if name == "python" else None)  # the tests check the Turkish messages
            summary["steps"][name] = "passed"
    finally:
        summary["result"] = "passed" if all(v == "passed" for v in summary["steps"].values()) \
            and len(summary["steps"]) == len(steps) else "failed"
        if strict:
            summary["details"] = "lab-local/strict-tests.json"
        out = ROOT / "lab-local" / "check.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def install_csharp():
    run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
        "--no-deps", "--upgrade", "--target", ".ci-bin/csharp", "-r", "requirements-csharp.txt")


def install_api():
    run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
        "--no-deps", "--upgrade", "--target", ".ci-bin/api", "-r", "requirements-api.txt")


def install_rust():
    run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
        "--no-deps", "--upgrade", "--target", ".ci-bin/rust", "-r", "requirements-rust.txt")


def install_kotlin():
    run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
        "--no-deps", "--upgrade", "--target", ".ci-bin/kotlin", "-r", "requirements-kotlin.txt")


def install_migrate():
    run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
        "--no-deps", "--upgrade", "--target", ".ci-bin/migrate", "-r", "requirements-migrate.txt")


def demo(java=False, csharp=False, rust=False, api=False, workspace=False, twin=False, remediate=False, migrate=False,
         storefront=False):
    folder = ROOT / "lab-local"
    folder.mkdir(exist_ok=True)
    if storefront:
        from storefront_demo import run as storefront_run
        out = storefront_run(folder)
        print(tr('Mağaza demosu: {0} (dashboard.html, impact-map.html, report.sarif)', out))
        return
    reports = []
    scenarios = [
            ("payment", "proposed", "consumers", "producers", []),
            ("mixed", "published", "multilang/ts", "multilang/go", []),
            ("trilingual", "proposed", "trilingual/ts", "producers",
             ["--python-root", "examples/trilingual/python"])]
    if java:
        scenarios.insert(0, ("four-language", "proposed", "four-language/ts", "producers",
                             ["--python-root", "examples/trilingual/python",
                              "--java-root", "examples/four-language/java"]))
    if csharp:
        scenarios.insert(0, ("five-language", "proposed", "five-language/ts", "producers",
                             ["--python-root", "examples/trilingual/python",
                              "--java-root", "examples/four-language/java",
                              "--csharp-root", "examples/five-language/csharp"]))

    if rust:
        scenarios.insert(0, ("six-language", "proposed", "six-language/ts", "producers",
                             ["--python-root", "examples/trilingual/python",
                              "--java-root", "examples/four-language/java",
                              "--csharp-root", "examples/five-language/csharp",
                              "--rust-root", "examples/six-language/rust"]))
    for name, proposed, consumer, producer, extra in scenarios:
        output = folder / (name + ".json")
        with tempfile.TemporaryDirectory(dir=folder) as staging:
            report = Path(staging) / output.name
            run(PYTHON, "archguard.py", "examples/published.json", f"examples/{proposed}.json",
                "--consumers", "examples/" + consumer, "--producers", "examples/" + producer,
                "--architecture", "examples/architecture.json", "--catalog", "examples/services.json",
                "--json-out", report, *extra, expected=1)
            if json.loads(report.read_bytes())["result"] != "FAILED":
                raise SystemExit("Demo did not reproduce the expected finding.")
            report.replace(output)
        reports.append(output)
    run(PYTHON, "review.py", folder / "payment.json", "--repo", ".", "--catalog", "examples/services.json",
        "--html-out", folder / "Review.html", "--markdown-out", folder / "review.md")
    if api:
        output = folder / "api.json"
        with tempfile.TemporaryDirectory(dir=folder) as staging:
            report = Path(staging) / output.name
            run(PYTHON, "archguard.py", "--api-base", "examples/api/published", "--api-root",
                "examples/api/proposed", "--architecture", "examples/architecture.json",
                "--catalog", "examples/services.json", "--json-out", report, expected=1)
            if {f["protocol"] for f in json.loads(report.read_bytes())["findings"]} != {"rest", "grpc", "graphql"}:
                raise SystemExit("Missing API findings")
            report.replace(output)
        reports.insert(0, output)
    if workspace:
        from workspace_demo import prepare
        output = folder / "workspace.json"
        with tempfile.TemporaryDirectory(dir=folder) as staging:
            manifest = prepare(Path(staging))
            report = Path(staging) / "report.json"
            run(PYTHON, "archguard.py", "workspace", manifest, "--architecture", "examples/architecture.json",
                "--catalog", "examples/services.json", "--json-out", report, expected=1)
            if json.loads(report.read_bytes())["findings"][0]["impact"]["degree"].get("reporting") != 3:
                raise SystemExit("Missing cross-repository impact")
            report.replace(output)
        reports.insert(0, output)
    if twin:
        from workspace_demo import prepare_twin
        output = folder / "twin.json"
        with tempfile.TemporaryDirectory(dir=folder) as staging:
            manifest = prepare_twin(Path(staging))
            report = Path(staging) / "report.json"
            run(PYTHON, "archguard.py", "workspace", manifest, "--architecture", "examples/architecture.json",
                "--timeline", "examples/timeline.json", "--catalog", "examples/services.json",
                "--json-out", report, expected=1)
            versions = json.loads(report.read_bytes())["twin"]["versions"]
            if len(versions) != 4 or versions[1]["health"]["cyclicServices"] != 3:
                raise SystemExit("Unexpected architecture timeline")
            report.replace(output)
        reports.insert(0, output)
    if remediate:
        dest = folder / "remediation"
        run(PYTHON, "archguard.py", "remediate", "--python-root", "examples/remediation",
            "--architecture", "examples/architecture.json", "--out", dest, expected=1)
        report = dest / "remediation.json"
        candidate, = json.loads(report.read_bytes())["remediation"]["candidates"]
        if candidate["delta"]["after"]["violations"]:
            raise SystemExit("Demo patch did not resolve the dependency cycle")
        reports.insert(0, report)
    if migrate:
        dest = folder / "migration"
        run(PYTHON, "archguard.py", "migrate", "--root", "examples/migration/src",
            "--plan", "examples/migration/plan.json", "--architecture", "examples/architecture.json",
            "--out", dest, expected=1)
        report = dest / "migration.json"
        candidate, = json.loads(report.read_bytes())["remediation"]["candidates"]
        if len(candidate["files"]) != 6 or candidate["delta"]["after"]["violations"]:
            raise SystemExit("Six-language migration did not pass verification")
        reports.insert(0, report)
    run(PYTHON, "dashboard.py", *reports, "--architecture", "examples/architecture.json",
        "--catalog", "examples/services.json", "--demo", "--out", folder / "Pilot.html")


GUIDE = tr("Bir komut seçin. Sık kullanılan sıra:\n\n  python tools/project.py setup      Go aracını derler, npm paketlerini kilit dosyalarından kurar\n  python tools/project.py check      Tam test paketi (atlanan testleri ayrıca inceleyin)\n  python tools/project.py demo       Örnek raporlar: lab-local/Pilot.html ve lab-local/Review.html\n  python tools/project.py doctor     Araç sürümleri, ayrıştırıcılar ve sürüm sabitleme denetimi\n  python tools/project.py accuracy   Altı dilde doğruluk ölçümü\n\nEk ayrıştırıcılar: csharp, rust, kotlin, api, migrate, security, perf. Ayrıntı: python tools/project.py -h\nYol haritası PDF'i: python tools/project.py docs, ardından python tools/render_plan.py")


def main():
    if len(sys.argv) == 1:
        print(GUIDE)
        raise SystemExit(2)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    install = commands.add_parser("setup")
    commands.add_parser("security", help="Install local encrypted storage dependencies")
    install.add_argument("--offline", action="store_true", help="Use only cached npm packages")
    install.add_argument("--apps", action="store_true", help="Also prepare Forge and build Jira UI")
    checking = commands.add_parser("check")
    checking.add_argument("--strict", action="store_true", help="Fail on any skipped Python test")
    checking.add_argument("--allow-skip", action="append", default=[], metavar="TEXT",
                          help="With --strict, accept skips whose reason contains TEXT")
    commands.add_parser("perf", help="Install the local process sampler")
    commands.add_parser("sarif", help="Install the SARIF 2.1.0 schema validator")
    commands.add_parser("docs", help="Install the roadmap PDF renderer (reportlab) under .ci-bin")
    scale = commands.add_parser("scale", help="Run isolated large and mixed Git workloads")
    scale.add_argument("--services", type=int, default=5000)
    scale.add_argument("--mixed", type=int, default=600)
    scale.add_argument("--workers", type=int, choices=(2, 3, 4), default=3)
    scale.add_argument("--repeats", type=int, choices=range(1, 11), default=3)
    scale.add_argument("--limits", type=Path, default=ROOT / "examples/performance-limits.json")
    scale.add_argument("--baseline", type=Path)
    ready = commands.add_parser("readiness", help="Run local release checks and write lab-local/readiness.json")
    ready.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    ready.add_argument("--services", type=int, default=1000)
    commands.add_parser("windows-compilers", help="Install portable Rust and C# compilers under .ci-bin")
    commands.add_parser("csharp", help="Install the C# parser under .ci-bin")
    commands.add_parser("api", help="Install offline API parsers")
    commands.add_parser("rust", help="Install the Rust parser under .ci-bin")
    commands.add_parser("kotlin", help="Install the Kotlin parser under .ci-bin (without it Kotlin is read by patterns)")
    commands.add_parser("migrate", help="Install import migration parsers under .ci-bin")
    commands.add_parser("accuracy", help="Measure six-language accuracy against examples/accuracy and its baseline")
    sbom = commands.add_parser("sbom", help="Write the CycloneDX 1.6 SBOM and check dependency licences")
    sbom.add_argument("--out", type=Path)
    doctor = commands.add_parser("doctor", help="Check tool versions, parsers and dependency pins")
    doctor.add_argument("--strict", action="store_true", help="Treat missing optional tools and parsers as failures")
    doctor.add_argument("--json-out", type=Path)
    examples = commands.add_parser("demo")
    examples.add_argument("--java", action="store_true", help="Include JDK AST demo")
    examples.add_argument("--csharp", action="store_true", help="Include five-language demo (requires JDK)")
    examples.add_argument("--api", action="store_true", help="Include API compatibility demo")
    examples.add_argument("--workspace", action="store_true", help="Include three local Git repositories")
    examples.add_argument("--twin", action="store_true", help="Compare four multi-repository releases")
    examples.add_argument("--remediate", action="store_true", help="Preview a verified Python import patch")
    examples.add_argument("--migrate", action="store_true", help="Preview a six-language migration")
    examples.add_argument("--rust", action="store_true", help="Include six-language demo (requires JDK)")
    examples.add_argument("--storefront", action="store_true",
                          help="English storefront repository and one pull request, checked with archguard scan")
    if sys.version_info < (3, 10):
        parser.error("Python 3.10+ required")
    options = parser.parse_args()
    if options.action == "setup":
        setup(options.offline, options.apps)
    elif options.action == "security":
        run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
            "--no-deps", "--upgrade", "--target", ".ci-bin/security", "-r", "requirements-security.txt")
    elif options.action == "check":
        check(options.strict, options.allow_skip)
    elif options.action == "docs":
        run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
            "--no-deps", "--upgrade", "--target", ".ci-bin/docs", "-r", "requirements-docs.txt")
    elif options.action == "perf":
        run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
            "--no-deps", "--upgrade", "--target", ".ci-bin/perf", "-r", "requirements-perf.txt")
    elif options.action == "sarif":
        run(PYTHON, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
            "--no-deps", "--upgrade", "--target", ".ci-bin/sarif", "-r", "requirements-sarif.txt")
    elif options.action == "scale":
        if not 2 <= options.services <= 5000 or not 6 <= options.mixed <= 5000:
            parser.error("--services 2–5000, --mixed 6–5000")
        sys.path.insert(0, str(ROOT))
        from tools.scale import main as scale_main
        raise SystemExit(scale_main(options))
    elif options.action == "windows-compilers":
        from windows_compilers import install
        install()
    elif options.action == "readiness":
        if not 2 <= options.services <= 5000:
            parser.error("--services must be between 2 and 5000")
        sys.path.insert(0, str(ROOT))
        from tools.readiness import main as readiness
        raise SystemExit(readiness(options.workers, options.services))
    elif options.action == "doctor":
        import toolchain
        raise SystemExit(toolchain.main(options.strict, options.json_out))
    elif options.action == "accuracy":
        run(PYTHON, "accuracy.py", "--baseline", "examples/accuracy/baseline.json",
            "--json-out", "lab-local/accuracy.json", "--html-out", "lab-local/accuracy.html")
    elif options.action == "sbom":
        import sbom
        raise SystemExit(sbom.main(["--check"] + (["--out", str(options.out)] if options.out else [])))
    elif options.action == "csharp":
        install_csharp()
    elif options.action == "api":
        install_api()
    elif options.action == "rust":
        install_rust()
    elif options.action == "kotlin":
        install_kotlin()
    elif options.action == "migrate":
        install_migrate()
    else:
        demo(options.java, options.csharp, options.rust, options.api, options.workspace, options.twin,
             options.remediate, options.migrate, options.storefront)


if __name__ == "__main__":
    main()
