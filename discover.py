"""archguard init and archguard scan (Tur 6d): set a repository up in one command and check it in one command.

    archguard init [PATH] [--force]       write archguard.json and a draft architecture policy
    archguard scan [PATH] [--base REF]    run every check archguard.json describes; reports in archguard-report/

init reads the repository only (nothing is run or installed). It finds, per language, the folder whose
sub-folders are the services (the analyzers name a service by its first folder under the root): a Go service is a
folder with a main package, the others the nearest folder with a manifest (package.json, pyproject.toml,
requirements.txt, setup.py, pom.xml, build.gradle, *.csproj, Cargo.toml). Deployment configuration (Compose,
Kubernetes, Helm, .env, application.yml) makes "." a configuration root. The folder with the most event contracts
(JSON Schema with $id, Avro, AsyncAPI, Protobuf messages) is the contract folder. Services the chosen root cannot
name (they sit under another parent) are listed as "uncovered" instead of being guessed.

The draft policy puts every service in one layer that may use itself: nothing is forbidden until the team writes
its layers, but cycles, unresolved links and coverage are reported from the first run.
"""
from i18n import safe_console, tr
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
CONFIG = "archguard.json"
POLICY = "archguard-architecture.json"
REPORT = "archguard-report"
SKIP = {".git", "node_modules", "vendor", "target", "build", "dist", "bin", "obj", "out", "__pycache__", ".venv",
        "venv", "env", ".tox", ".gradle", ".idea", ".vscode", "coverage", ".next", ".nuxt", "site-packages",
        REPORT, ".ci-bin", "lab-local"}
TESTS = {"test", "tests", "__tests__", "spec", "specs", "e2e", "testdata", "test-data", "fixtures", "mocks",
         "integration-tests", "src/test"}
ASSETS = {"wwwroot", "static", "public", "assets", "www", "webapp", "resources", "templates", "docs", "site"}
GENERIC = {"src", "cmd", "app", "apps", "services", "service", "main", "source", "sources", "lib", "libs", "pkg",
           "internal", "server", "packages", "modules", "projects", "code"}
LANGUAGES = {
    "--producers": ("go", {".go"}, set()),
    "--consumers": ("typescript", {".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs"}, {"package.json"}),
    "--python-root": ("python", {".py"}, {"pyproject.toml", "setup.py", "setup.cfg", "requirements.txt", "Pipfile"}),
    "--java-root": ("java", {".java", ".kt"}, {"pom.xml", "build.gradle", "build.gradle.kts"}),
    "--csharp-root": ("csharp", {".cs"}, set()),
    "--rust-root": ("rust", {".rs"}, {"Cargo.toml"}),
}
DEPLOY = re.compile(r"(^|/)(docker-compose[^/]*\.ya?ml|compose[^/]*\.ya?ml|Chart\.yaml|\.env[^/]*|"
                    r"application[^/]*\.(ya?ml|properties)|appsettings[^/]*\.json|[^/]*\.AppHost/.*\.cs)$")
K8S = re.compile(rb"(?m)^\s*apiVersion\s*:.*\n(?:.*\n){0,5}?\s*kind\s*:\s*(Deployment|Service|StatefulSet|ConfigMap)")


def files_of(repo):
    for folder, dirs, names in os.walk(repo):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        rel = Path(folder).relative_to(repo).as_posix()
        for name in sorted(names):
            path = name if rel == "." else f"{rel}/{name}"
            if not os.path.islink(os.path.join(folder, name)):
                yield path


def is_test(path):
    parts = PurePosixPath(path).parts[:-1]
    joined = "/".join(parts)
    return any(p.lower() in TESTS for p in parts) or "src/test" in joined or "/test/" in f"/{joined}/"


def tooling(manifest):
    """A package.json that only carries development tools (a test runner, a linter) is not a Node.js service."""
    try:
        data = json.loads(manifest.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return False
    scripts = data.get("scripts") or {}
    return not (data.get("dependencies") or data.get("main") or data.get("bin") or "start" in scripts)


def service_dirs(repo, paths, flag):
    """The service folders of one language: Go main packages, else the nearest folder with a manifest."""
    _, suffixes, manifests = LANGUAGES[flag]
    sources = [p for p in paths if PurePosixPath(p).suffix in suffixes and not is_test(p)
               and not p.endswith((".d.ts", ".min.js")) and not re.search(r"\.config\.[cm]?[jt]s$", p)
               and not (flag == "--consumers" and set(PurePosixPath(p).parts[:-1]) & ASSETS)]
    if not sources:
        return set()
    if flag == "--producers":
        found = set()
        for path in sources:
            head = (repo / path).read_bytes()[:4096].decode("utf-8", "replace")
            if re.search(r"(?m)^package\s+main\b", head):
                found.add(str(PurePosixPath(path).parent))
        return found or {str(PurePosixPath(sources[0]).parts[0]) if len(PurePosixPath(sources[0]).parts) > 1 else "."}
    manifest_dirs = {str(PurePosixPath(p).parent) for p in paths
                     if (PurePosixPath(p).name in manifests and not (flag == "--consumers" and tooling(repo / p)))
                     or (flag == "--csharp-root" and p.endswith(".csproj"))}
    found = set()
    for path in sources:
        parent = PurePosixPath(path).parent
        chain = [parent, *parent.parents]
        owner = next((str(d) for d in chain if str(d) in manifest_dirs), None)
        if owner is None and flag == "--consumers":
            continue  # JavaScript without a package.json is a page's script, not a Node.js service
        if owner is None:
            owner = str(PurePosixPath(path).parts[0]) if len(PurePosixPath(path).parts) > 1 else "."
        found.add(owner)
    # A manifest folder that only holds other service folders (a Maven parent, a workspace root) is not a service.
    found = {d for d in found if not any(o != d and (d == "." or o.startswith(d + "/")) for o in found)} or found
    if flag == "--java-root" and len(found) > 1:
        # JVM: when some modules have an entry point (Spring Boot application, main), the others are libraries.
        entry = re.compile(r"@SpringBootApplication|@QuarkusMain|\bstatic\s+void\s+main\s*\(|^\s*fun\s+main\s*\(", re.M)
        running = set()
        for path in sources:
            owner = next((d for d in found if d == "." or path.startswith(d + "/")), None)
            if owner and owner not in running and entry.search((repo / path).read_text(encoding="utf-8", errors="replace")):
                running.add(owner)
        if running:
            found = running
    return found


def choose_root(services, preferred=()):
    """The folder under which the most services get distinct, meaningful names (the first folder below it). A tie
    goes to a root the other languages use, then to the shallower folder."""
    if not services:
        return None, [], [], []
    if services == {"."}:
        return ".", ["."], [], []
    if len(services) == 1:  # one service: its own folder name is the name, or the nearest meaningful one above
        only = PurePosixPath(next(iter(services)))
        while only.name.lower() in GENERIC and str(only.parent) != ".":
            only = only.parent
        return str(only.parent), [only.name], [], []
    candidates = {"."}
    for service in services:
        candidates.update(str(p) for p in PurePosixPath(service).parents if str(p) != ".")
    best = None
    for root in sorted(candidates):
        named, names = {}, Counter()
        for service in services:
            if root == "." or service.startswith(root + "/"):
                rel = service if root == "." else service[len(root) + 1:]
                if rel and rel != ".":
                    names[rel.split("/")[0]] += 1
                    named[service] = rel.split("/")[0]
        # Services named plus distinct meaningful names, less generic ones ("cmd", "src" are not names).
        meaningful = sum(1 for n in names if n.lower() not in GENERIC)
        generic = sum(count for n, count in names.items() if n.lower() in GENERIC)  # services hidden in a container
        depth = len(PurePosixPath(root).parts) if root != "." else 0
        score = (meaningful + len(named) - generic, root in preferred, -depth)
        if best is None or score > best[0]:
            best = (score, root, named, names)
    _, root, named, names = best
    covered = sorted(set(named.values()))
    grouped = [tr('{0}: {1} servis klasörü tek ad altında', n, names[n]) for n in sorted(names) if names[n] > 1]
    return root, covered, sorted(s for s in services if s not in named), grouped


def contract_files(repo, paths):
    import schema_formats
    found = Counter()
    kinds = Counter()
    for path in paths:
        suffix = PurePosixPath(path).suffix.lower()
        if suffix not in schema_formats.CONTRACT_SUFFIXES or is_test(path):
            continue
        try:
            data = (repo / path).read_bytes()
        except OSError:
            continue
        if len(data) > 2_000_000:
            continue
        kind = schema_formats.kind_of(path, data)
        if kind == "json-schema":
            try:
                doc = json.loads(data.decode("utf-8-sig"))
            except ValueError:
                continue
            if not (isinstance(doc, dict) and doc.get("$id") and doc.get("type") == "object"
                    and isinstance(doc.get("properties"), dict)):
                continue
        elif kind == "protobuf":
            text = data.decode("utf-8", "replace")
            if not re.search(r"\bmessage\s+\w+", text) or re.search(r"\bservice\s+\w+\s*\{", text):
                continue  # a gRPC API definition belongs to --api-root, not to the event contracts
        elif kind is None:
            continue
        found[str(PurePosixPath(path).parent)] += 1
        kinds[kind] += 1
    return found, kinds


def discover(repo):
    repo = Path(repo).resolve()
    paths = list(files_of(repo))
    config = {"version": 1, "roots": {}, "services": {}, "uncovered": {}, "config": [], "contracts": None,
              "compatibility": "FULL", "topics": {}, "architecture": POLICY, "notes": []}
    found = {flag: service_dirs(repo, paths, flag) for flag in LANGUAGES}
    first = Counter(choose_root(services)[0] for services in found.values() if services)
    for flag, (name, _, _) in LANGUAGES.items():
        services = found[flag]
        root, covered, uncovered, grouped = choose_root(services, {r for r, n in first.items()
                                                                   if n == max(first.values())} if first else ())
        if root is None:
            continue
        roots = [root]
        # Services under another parent folder get a root of their own (Tur 6e), unless a name would repeat.
        while uncovered and len(roots) < 4:
            more, names, rest, more_grouped = choose_root(set(uncovered))
            if more is None or more in roots or more == "." or set(names) & set(covered) or \
                    not any(n.lower() not in GENERIC for n in names):
                break
            roots.append(more)
            covered, uncovered, grouped = covered + names, rest, grouped + more_grouped
        if root == "." and services == {"."}:
            config["notes"].append(tr('{0}: depo tek bir servis; servisler arası bağlantı için kök klasör kendisi.', name))
            covered = [repo.name]
        config["roots"][flag] = roots[0] if len(roots) == 1 else roots
        config["services"][name] = sorted(covered)
        if uncovered:
            config["uncovered"][name] = uncovered
        if grouped:
            config.setdefault("grouped", {})[name] = grouped
    if any(DEPLOY.search(p) for p in paths) or any(
            PurePosixPath(p).suffix in (".yaml", ".yml") and K8S.search((repo / p).read_bytes()[:8192])
            for p in paths if PurePosixPath(p).suffix in (".yaml", ".yml") and not is_test(p)):
        config["config"] = ["."]
    folders, kinds = contract_files(repo, paths)
    if folders:
        config["contracts"] = sorted(folders)
        config["contractKinds"] = dict(sorted(kinds.items()))
    if not config["roots"]:
        config["notes"].append(tr('Desteklenen dilde kaynak kodu bulunamadı.'))
    return config


def draft_policy(config):
    services = sorted({s for names in config["services"].values() for s in names})
    return {"layers": {s: "service" for s in services}, "allows": {"service": ["service"]}, "forbidden": []}


def declared_by_configuration(repo, config, policy_path):
    """One static analysis run with the draft policy: services the deployment configuration declares but that
    have no code under a root (a database, a PHP service, a gateway) join the draft as their own layer, so the
    first report shows links, not "undefined service" for every one of them."""
    if not config.get("config") or not config["roots"]:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "r.json"
        command = [sys.executable, str(ROOT / "archguard.py"), "--architecture", str(policy_path),
                   "--allow-unparsed", "--json-out", str(out)]
        for flag, value in config["roots"].items():
            for root in value if isinstance(value, list) else [value]:
                command += [flag, str(repo / root)]
        for root in config["config"]:
            command += ["--config-root", str(repo / root)]
        subprocess.run(command, cwd=repo, capture_output=True)
        if not out.is_file():
            return []
        after = json.loads(out.read_text(encoding="utf-8")).get("architecture", {}).get("after", {})
    found = set()
    for item in after.get("violations", []):
        if item.get("rule") == "unmapped":
            found.update(n for n, layer in zip(item.get("path", []), item.get("layers", [])) if layer is None and n)
    return sorted(found)


def write_policy(repo, config, target):
    policy = draft_policy(config)
    target.write_text(json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    extra = declared_by_configuration(repo, config, target)
    if extra:
        policy["layers"].update({name: "configured" for name in extra})
        policy["allows"]["configured"] = ["configured", "service"]
        policy["allows"]["service"] = ["service", "configured"]
        config["declared"] = extra
        target.write_text(json.dumps(policy, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return policy


def summary(config):
    lines = []
    for flag, root in config["roots"].items():
        root = ", ".join(root) if isinstance(root, list) else root
        name = LANGUAGES[flag][0]
        services = config["services"].get(name, [])
        shown = "jvm" if name == "java" else name  # Java and Kotlin share the JVM root (Tur 7)
        lines.append(tr("  {0:<10} kök {1:<16} {2} servis: {3}", shown, root, len(services), ", ".join(services[:8])
                        + (" …" if len(services) > 8 else "")))
        for item in config["uncovered"].get(name, []):
            lines.append(tr("  {0:<10} kapsanmayan: {1}", "", item))
        for item in config.get("grouped", {}).get(name, []):
            lines.append(tr("  {0:<10} birleşik: {1}", "", item))
    lines.append(tr("  yapılandırma {0}", ", ".join(config["config"]) or tr("bulunamadı")))
    if config["contracts"]:
        kinds = ", ".join(f"{k} {v}" for k, v in config.get("contractKinds", {}).items())
        folders = config["contracts"] if isinstance(config["contracts"], list) else [config["contracts"]]
        lines.append(tr("  sözleşmeler {0} ({1})", ", ".join(folders), kinds))
    else:
        lines.append(tr("  sözleşmeler bulunamadı"))
    lines.extend("  · " + note for note in config["notes"])
    return lines


def init(argv):
    parser = argparse.ArgumentParser(prog="archguard init", description=tr('Depoyu tarar; archguard.json ve taslak mimari politikası yazar.'))
    parser.add_argument("path", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--force", action="store_true", help=tr('Var olan archguard.json dosyasının üzerine yaz'))
    parser.add_argument("--print", dest="show", action="store_true", help=tr('Dosya yazmadan yalnızca göster'))
    args = parser.parse_args(argv)
    repo = args.path.resolve()
    if not repo.is_dir():
        raise ValueError(tr('Klasör bulunamadı: {0}', repo))
    config = discover(repo)
    print(tr("ArchGuard · {0}", repo.name))
    for line in summary(config):
        print(line)
    if args.show:
        print(json.dumps(config, ensure_ascii=False, indent=2))
        return 0
    target = repo / CONFIG
    if target.exists() and not args.force:
        raise ValueError(tr('{0} zaten var; üzerine yazmak için --force', target.name))
    target.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    policy = repo / config["architecture"]
    if not policy.exists():
        write_policy(repo, config, policy)
        if config.get("declared"):
            print(tr('  yapılandırmada tanımlı, kodu olmayan servisler: {0}', ", ".join(config["declared"])))
            target.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(tr('Yazıldı: {0}, {1} (taslak politika: her servis tek katmanda; katmanları ve yasakları ekibinizle yazın)', CONFIG, policy.name))
    else:
        print(tr('Yazıldı: {0} · var olan politika korundu: {1}', CONFIG, policy.name))
    print(tr('Sonraki adım: archguard scan  (bir dala karşı: archguard scan --base main)'))
    return 0


def load_config(repo):
    path = repo / CONFIG
    if path.is_file():
        config = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(config, dict) or config.get("version") != 1:
            raise ValueError(tr('{0}: sürüm 1 yapılandırması bekleniyor', path))
        return config, True
    return discover(repo), False


def scan(argv):
    parser = argparse.ArgumentParser(prog="archguard scan", description=tr('archguard.json dosyasındaki her denetimi çalıştırır.'))
    parser.add_argument("path", nargs="?", type=Path, default=Path.cwd())
    parser.add_argument("--base", help=tr('Bu dala veya commit\'e göre değişiklikleri denetle (PR kipi)'))
    parser.add_argument("--head", default="HEAD")
    parser.add_argument("--out", type=Path, help=tr('Rapor klasörü (varsayılan: archguard-report)'))
    parser.add_argument("--allow-unparsed", action="store_true",
                        help=tr('Ayrıştırılamayan kaynak dosyalarını yalnızca uyarı say (varsayılan: başarısız)'))
    args = parser.parse_args(argv)
    repo = args.path.resolve()
    config, saved = load_config(repo)
    if not saved:
        print(tr('archguard.json yok; depo bu çalıştırma için tarandı (kalıcı yapmak için: archguard init).'))
    for line in summary(config):
        print(line)
    out = (args.out or repo / REPORT).resolve()
    out.mkdir(parents=True, exist_ok=True)
    policy = repo / config.get("architecture", POLICY)
    temporary = None
    if not policy.is_file():
        temporary = out / "draft-architecture.json"
        write_policy(repo, config, temporary)
        policy = temporary
    command = [sys.executable, str(ROOT / "archguard.py")]
    listed = {flag: value if isinstance(value, list) else [value] for flag, value in config["roots"].items()}
    if args.base:
        command += ["pr", "--base", args.base, "--head", args.head, "--repo", str(repo)]
        contracts = config.get("contracts") or []
        for folder in [contracts] if isinstance(contracts, str) else contracts:
            command += ["--contracts", folder]
        roots = listed
        configs = config.get("config") or ["."]
    else:
        roots = {flag: [str(repo / r) for r in value] for flag, value in listed.items()}
        configs = [str(repo / c) for c in config.get("config", [])]
    if not roots:
        raise ValueError(tr('Denetlenecek kaynak kökü yok; archguard init çıktısına bakın.'))
    for flag, values in roots.items():
        for root in values:
            command += [flag, root]
    for root in configs:
        command += ["--config-root", root]
    command += ["--architecture", str(policy), "--json-out", str(out / "report.json"),
                "--sarif-out", str(out / "report.sarif"), "--html-out", str(out / "impact-map.html")]
    if config.get("compatibility"):
        command += ["--compatibility", config["compatibility"]]
    # Ownership catalog and the company's event SDKs (Tur 7): paths relative to the repository root.
    for key, flag in (("catalog", "--catalog"), ("events", "--events-config")):
        if config.get(key):
            command += [flag, str(repo / config[key])]
    if config.get("topics"):
        topics = out / "topics.json"
        topics.write_text(json.dumps(config["topics"], ensure_ascii=False), encoding="utf-8")
        command += ["--topics", str(topics)]
    if args.allow_unparsed:
        command.append("--allow-unparsed")
    print(tr('Çalışıyor: archguard {0}', "pr" if args.base else "check"), flush=True)
    status = subprocess.run(command, cwd=repo).returncode
    if (out / "report.json").is_file():
        subprocess.run([sys.executable, str(ROOT / "dashboard.py"), str(out / "report.json"), "--out",
                        str(out / "dashboard.html"), "--architecture", str(policy)], cwd=repo,
                       stdout=subprocess.DEVNULL)
        print(tr('Raporlar: {0} (report.json, report.sarif, impact-map.html, dashboard.html)', out))
    return status


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command, rest = (argv[0], argv[1:]) if argv else ("", [])
    try:
        if command == "init":
            return init(rest)
        if command == "scan":
            return scan(rest)
        print(tr('Kullanım: discover.py init|scan [seçenekler]'), file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    safe_console()
    sys.exit(main())
