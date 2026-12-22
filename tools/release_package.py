"""Release package (stage 12.0.4).

``version``   shows the release number and checks that every place that carries it agrees:
              package.json, package-lock.json (twice), the README badge line and the newest
              CHANGELOG heading. ``--set X`` rewrites the first three; the CHANGELOG entry is written by hand.
``package``   builds ArchGuard-AI-<version>.zip from the committed tree. Only tracked files that a
              rule in tools/release-allowlist.txt admits go in; a tracked file that no rule covers
              stops the build until someone reviews it. The archive carries RELEASE-MANIFEST.json
              (per-file SHA-256 and a content digest); beside it a .sha256 file in sha256sum format.
``verify``    reopens a package in a new folder and checks the checksum, archive structure, every
              file against the manifest, version agreement, that no local data or secret shapes
              slipped in, critical modules, Python and JavaScript imports, and guide links.

The content digest depends only on the commit and the allowlist, so it is the same on every
machine; the ZIP checksum is stable on one machine but may differ between zlib builds.
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import ast
import hashlib
import io
import json
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hygiene  # noqa: E402
import release  # noqa: E402

SCHEMA = "archguard.release/v1"
MANIFEST = "RELEASE-MANIFEST.json"
ALLOWLIST = "tools/release-allowlist.txt"
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
README_LINE = re.compile(r"^\*\*(?:Version|Sürüm)\*\* · `([^`]+)`", re.M)
HEADING = re.compile(r"^## (.+)$", re.M)
# Never in a package, whatever the allowlist says.
FORBIDDEN = ("lab-local/", ".ci-bin/", "node_modules/", "/node_modules/", "__pycache__/", ".env", ".git/")
# Removing one of these from the package is a release blocker, not a clean-up.
CRITICAL = (
    "README.md", "CHANGELOG.md", "docs/Bilinen-Sinirlar.md", "package.json", "package-lock.json", ".gitignore",
    "archguard.py", "erosion.py", "policy.py", "events_config.py", "accuracy.py", "review.py", "remediation.py",
    "dashboard.py", "dashboard.html", "dashboard.js", "ui_i18n.js", "impact_map.html", "impact_map.js",
    "workspace_analysis.py", "python_analysis.py",
    "java_analysis.py", "csharp_analysis.py", "rust_analysis.py", "api_analysis.py", "migration.py",
    "secure_store.py", "identity.py", "retention.py", "observability.py", "reliability.py", "local_browser.py", "consumer-analysis.cjs",
    "go-producer/main.go", "java-analyzer/ServiceScanner.java", "tools/project.py", "tools/release.py",
    "tools/release_package.py", "tools/release_handover.py", "tools/release-allowlist.txt", "tools/toolchain.py", "tools/strict_tests.py",
    "tools/hygiene.py", "tools/isolation_check.py", "examples/retention.json", "requirements-api.txt", "requirements-csharp.txt", "requirements-migrate.txt",
    "requirements-rust.txt", "requirements-kotlin.txt", "requirements-security.txt", "examples/architecture.json", "examples/services.json",
    "examples/accuracy/expected.json", "forge/manifest.yml", "jira-graph/manifest.yml",
)
# Third-party Python modules: requirement names map to import names; psutil is pinned in tools/project.py.
MODULE_ALIASES = {"pyyaml": "yaml", "protobuf": "google", "grpcio": "grpc", "grpcio_tools": "grpc_tools",
                  "graphql_core": "graphql", "setuptools": "pkg_resources"}
EXTRA_MODULES = {"psutil"}
# Standard library modules of newer Pythons, imported behind a version check (Python 3.10 is supported).
NEWER_STDLIB = {"tomllib"}
NODE_BUILTINS = {"assert", "buffer", "child_process", "crypto", "events", "fs", "http", "https", "module", "os",
                 "path", "perf_hooks", "process", "readline", "stream", "test", "url", "util", "vm",
                 "worker_threads", "zlib"}
# Sources under examples/ are services that ArchGuard scans, not code it runs: their imports point at the
# example services' own (absent) dependencies, so they are checked as files, not as programs.
SAMPLES = "examples/"
JS_IMPORT = re.compile(r"""require\(\s*["']([^"']+)["']\s*\)|\bfrom\s+["']([^"']+)["']|\bimport\s*\(\s*["']([^"']+)["']""")


def git(root, *args, text=True):
    out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=True).stdout
    return out.decode("utf-8") if text else out


def sha256(data):
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- version

PYPROJECT_LINE = re.compile(r'^version = "([^"]+)"$', re.M)


def pep440(version):
    """0.13.0-rc.1 -> 0.13.0rc1 (the form Python packaging requires)."""
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:-(alpha|beta|rc)\.(\d+))?", version)
    if not match:
        raise ValueError(tr('PEP 440 karşılığı yok: {0}', version))
    return match[1] + ({"alpha": "a", "beta": "b", "rc": "rc"}[match[2]] + match[3] if match[2] else "")


def from_pep440(text):
    match = re.fullmatch(r"(\d+\.\d+\.\d+)(?:(a|b|rc)(\d+))?", text)
    if not match:
        return text
    return match[1] + (f"-{dict(a='alpha', b='beta', rc='rc')[match[2]]}.{match[3]}" if match[2] else "")


def versions(root):
    """Every place that carries the release number, as {place: value or None}."""
    found = {}
    try:
        package = json.loads((root / "package.json").read_bytes())
        found["package.json"] = package.get("version")
    except (OSError, ValueError):
        found["package.json"] = None
    try:
        lock = json.loads((root / "package-lock.json").read_bytes())
        found["package-lock.json"] = lock.get("version")
        found["package-lock.json packages['']"] = lock.get("packages", {}).get("", {}).get("version")
    except (OSError, ValueError):
        found["package-lock.json"] = found["package-lock.json packages['']"] = None
    if (root / "pyproject.toml").is_file():  # optional: older trees have none
        match = PYPROJECT_LINE.search((root / "pyproject.toml").read_text(encoding="utf-8"))
        found["pyproject.toml"] = from_pep440(match.group(1)) if match else None
    try:
        match = README_LINE.search((root / "README.md").read_text(encoding="utf-8"))
        found["README.md"] = match.group(1) if match else None
    except OSError:
        found["README.md"] = None
    try:
        match = HEADING.search((root / "CHANGELOG.md").read_text(encoding="utf-8"))
        found["CHANGELOG.md"] = match.group(1).split(" · ")[0].strip() if match else None
    except OSError:
        found["CHANGELOG.md"] = None
    return found


def version_problems(root):
    found = versions(root)
    expected = found["package.json"]
    problems = []
    if not expected or not SEMVER.match(expected):
        problems.append(tr('package.json sürümü geçerli değil: {0!r}', expected))
    for place, value in found.items():
        if value != expected:
            hint = tr(" (en üstteki başlık '## <sürüm> · ...' olmalı; 'Yayımlanmamış' başlıklar sürüme bağlanmalı)") \
                if place == "CHANGELOG.md" else ""
            problems.append(f"{place}: {value!r} ≠ package.json {expected!r}{hint}")
    return problems


def set_version(root, new):
    if not SEMVER.match(new):
        raise ValueError(tr('Sürüm SemVer biçiminde olmalı (ör. 0.12.0-rc.1): {0}', new))
    for name in ("package.json", "package-lock.json"):
        path = root / name
        data = json.loads(path.read_bytes())
        data["version"] = new
        if name == "package-lock.json":
            data["packages"][""]["version"] = new
        raw = path.read_bytes()
        newline = "\r\n" if b"\r\n" in raw else "\n"
        path.write_bytes((json.dumps(data, indent=2, ensure_ascii=False) + "\n").replace("\n", newline).encode())
    for readme in (root / "README.md", root / "README.tr.md"):
        if readme.name != "README.md" and not readme.is_file():  # older trees have one README
            continue
        raw = readme.read_bytes().decode("utf-8")
        match = README_LINE.search(raw)
        if not match:
            raise ValueError(tr("{0} içinde '**Version** · `...`' satırı yok", readme.name))
        readme.write_bytes((raw[:match.start(1)] + new + raw[match.end(1):]).encode("utf-8"))
    project = root / "pyproject.toml"
    if project.is_file():
        raw = project.read_bytes().decode("utf-8")
        project.write_bytes(PYPROJECT_LINE.sub(f'version = "{pep440(new)}"', raw, count=1).encode("utf-8"))


# ---------------------------------------------------------------- allowlist

def glob_regex(pattern):
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def load_rules(text):
    rules = []
    for number, line in enumerate(text.splitlines(), start=1):
        body = line.split(" #", 1)[0].strip()
        if not body or body.startswith("#"):
            continue
        sign, _, pattern = body.partition(" ")
        if sign not in "+-" or len(sign) != 1 or not pattern.strip():
            raise ValueError(tr("{0}:{1}: '+ desen' veya '- desen  # gerekçe' bekleniyor", ALLOWLIST, number))
        reason = line.split(" #", 1)[1].strip() if " #" in line else ""
        if sign == "-" and not reason:
            raise ValueError(tr("{0}:{1}: dışlama kuralı gerekçe ister ('# ...')", ALLOWLIST, number))
        rules.append(dict(sign=sign, pattern=pattern.strip(), reason=reason, line=number,
                          regex=glob_regex(pattern.strip())))
    return rules


def select(tracked, rules):
    """Split tracked files into included, excluded (with reason) and unreviewed; report unused rules."""
    included, excluded, unreviewed, used = [], [], [], set()
    for name in sorted(tracked):
        minus = [r for r in rules if r["sign"] == "-" and r["regex"].match(name)]
        plus = [r for r in rules if r["sign"] == "+" and r["regex"].match(name)]
        used.update(r["line"] for r in minus + plus)
        if minus:  # an exclusion always wins
            excluded.append(dict(path=name, reason=minus[0]["reason"]))
        elif plus:
            included.append(name)
        else:
            unreviewed.append(name)
    unused = [tr('{0} {1} (satır {2})', r['sign'], r['pattern'], r['line']) for r in rules if r["line"] not in used]
    return included, excluded, unreviewed, unused


# ---------------------------------------------------------------- package

def committed(root, names):
    """Exact committed bytes and modes: no working-copy file, no line-ending conversion."""
    archive = git(root, "-c", "core.autocrlf=false", "archive", "--format=tar", "HEAD", "--", *names, text=False)
    files = {}
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        for member in bundle.getmembers():
            if member.isfile():
                files[member.name] = (bundle.extractfile(member).read(), member.mode & 0o777)
    return files


def content_digest(entries):
    return sha256("".join(f"{e['sha256']}  {e['path']}\n" for e in sorted(entries, key=lambda e: e["path"]))
                  .encode("utf-8"))


def write_zip(path, prefix, files, when):
    """Deterministic layout: sorted entries, commit time, Unix attributes, no directory entries."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for name in sorted(files):
            data, mode = files[name]
            info = zipfile.ZipInfo(f"{prefix}/{name}", date_time=when)
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | (0o755 if mode & 0o111 else 0o644)) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            bundle.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)


def build(root, out_dir):
    """Return a result dict; result['ok'] is False with 'problems' when the package must not be built."""
    started = time.time()
    problems = []
    dirty = git(root, "status", "--porcelain", "--untracked-files=no").strip()
    if dirty:
        problems.append(tr("Commit'lenmemiş değişiklik var; paket yalnızca commit'li kaynaktan üretilir:\n    ")
                        + dirty.replace("\n", "\n    "))
    inv = release.inventory()
    problems += [tr("envanter: {0}", f"{p['kind']} · {p['file']} · {p['reason']}") for p in inv["problems"]]
    problems += [tr('sürüm: {0}', p) for p in version_problems(root)]
    try:
        rules = load_rules((root / ALLOWLIST).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return dict(ok=False, problems=problems + [tr('izin listesi: {0}', error)])
    tracked = set(release.tracked_files())
    included, excluded, unreviewed, unused = select(tracked, rules)
    problems += [tr("incelenmemiş dosya: {0} · {1} içinde '+' veya '-' kuralı yok", name, ALLOWLIST) for name in unreviewed]
    problems += [tr('kullanılmayan kural: {0} · listeyi güncelleyin', rule) for rule in unused]
    problems += [tr('yasak yol izin listesinde: {0}', name) for name in included if forbidden(name)]
    missing = [name for name in CRITICAL if name not in included]
    problems += [tr('kritik dosya pakette olmayacak: {0}', name) for name in missing]
    if problems:
        return dict(ok=False, problems=problems)
    version = versions(root)["package.json"]
    head = git(root, "rev-parse", "HEAD").strip()
    stamp = int(git(root, "log", "-1", "--format=%ct", "HEAD").strip())
    when = time.gmtime(max(stamp, 315532800))[:6]  # ZIP cannot store dates before 1980
    files = committed(root, included)
    entries = [dict(path=name, sha256=sha256(files[name][0]), bytes=len(files[name][0]),
                    mode="755" if files[name][1] & 0o111 else "644") for name in sorted(files)]
    digest = content_digest(entries)
    manifest = {"schema": SCHEMA, "name": "ArchGuard AI", "version": version, "commit": head,
                "commitDate": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(stamp)), "contentDigest": digest,
                "fileCount": len(entries), "files": entries, "excluded": excluded}
    files[MANIFEST] = ((json.dumps(manifest, ensure_ascii=False, indent=1) + "\n").encode("utf-8"), 0o644)
    stem = f"ArchGuard-AI-{version}"
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{stem}.zip"
    partial = out_dir / f".{stem}.zip.partial"
    write_zip(partial, stem, files, when)
    checksum = sha256(partial.read_bytes())
    partial.replace(target)
    (out_dir / f"{stem}.zip.sha256").write_text(f"{checksum}  {target.name}\n", encoding="utf-8", newline="\n")
    return dict(ok=True, version=version, commit=head, zip=str(target), sha256=checksum, contentDigest=digest,
                files=len(entries), bytes=target.stat().st_size, excluded=excluded,
                seconds=round(time.time() - started, 1))


def forbidden(name):
    return any(name.startswith(prefix) or ("/" + prefix) in ("/" + name) for prefix in FORBIDDEN)


# ---------------------------------------------------------------- verify

def safe_names(bundle):
    names, problems = [], []
    seen = set()
    for info in bundle.infolist():
        name = info.filename
        path = PurePosixPath(name)
        if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in path.parts or "\\" in name:
            problems.append(tr('güvensiz yol: {0}', name))
        elif stat.S_ISLNK(info.external_attr >> 16):
            problems.append(tr('sembolik bağlantı: {0}', name))
        elif name.casefold() in seen:
            problems.append(tr("yinelenen ad: {0}", name))
        else:
            seen.add(name.casefold())
            names.append(name)
    return names, problems


def local_modules(folder, files):
    """Top-level import names that resolve inside the package (root modules, tools scripts, packages)."""
    names = set()
    for name in files:
        path = PurePosixPath(name)
        if path.suffix == ".py":
            names.add(path.stem)
            if len(path.parts) > 1:  # a folder of modules imports as a (namespace) package: from tools import x
                names.add(path.parts[0])
    return names


def third_party(folder):
    modules = set(EXTRA_MODULES)
    for requirements in folder.glob("requirements*.txt"):
        for line in requirements.read_text(encoding="utf-8").splitlines():
            name = re.split(r"[=<>!~;\[ ]", line.strip(), maxsplit=1)[0]
            if name and not name.startswith("#"):
                key = name.lower().replace("-", "_").replace(".", "_")
                modules.add(MODULE_ALIASES.get(key, key))
    return modules


def python_imports(folder, files):
    problems = []
    local = local_modules(folder, files)
    allowed = set(sys.stdlib_module_names) | NEWER_STDLIB | third_party(folder) | {"__future__"}
    for name in sorted(f for f in files if f.endswith(".py") and not f.startswith(SAMPLES)):
        source = (folder / name).read_bytes()
        try:
            tree = ast.parse(source.decode("utf-8-sig"), filename=name)
            compile(tree, name, "exec")
        except (SyntaxError, UnicodeError, ValueError) as error:
            problems.append(tr('{0}: derlenemiyor ({1}: {2})', name, error.__class__.__name__, error))
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                tops = [alias.name.split(".")[0] for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                tops = [node.module.split(".")[0]]
            else:
                continue
            for top in tops:
                if top not in local and top not in allowed:
                    problems.append(tr("{0}:{1}: '{2}' modülü pakette yok", name, node.lineno, top))
    return problems


def nearest_package(folder, name):
    path = (folder / name).parent
    while path == folder or folder in path.parents:
        candidate = path / "package.json"
        if candidate.is_file():
            data = json.loads(candidate.read_bytes())
            return set(data.get("dependencies", {})) | set(data.get("devDependencies", {}))
        path = path.parent
    return set()


def js_imports(folder, files):
    problems = []
    present = set(files)
    for name in sorted(f for f in files if f.endswith((".js", ".cjs", ".mjs")) and not f.startswith(SAMPLES)):
        text = (folder / name).read_text(encoding="utf-8", errors="replace")
        declared = None
        for match in JS_IMPORT.finditer(text):
            spec = next(group for group in match.groups() if group)
            line = text.count("\n", 0, match.start()) + 1
            if spec.startswith("."):
                base = PurePosixPath(name).parent
                target = PurePosixPath(*[p for p in (base / spec).parts])
                parts = []
                for part in target.parts:
                    if part == "..":
                        if parts:
                            parts.pop()
                    elif part != ".":
                        parts.append(part)
                resolved = "/".join(parts)
                options = [resolved + suffix for suffix in ("", ".js", ".cjs", ".mjs", ".json", "/index.js")]
                if not any(option in present for option in options):
                    problems.append(tr("{0}:{1}: '{2}' pakette yok", name, line, spec))
            else:
                bare = spec[5:] if spec.startswith("node:") else spec
                top = bare.split("/")[0] if not bare.startswith("@") else "/".join(bare.split("/")[:2])
                if spec.startswith("node:") or top in NODE_BUILTINS:
                    continue
                declared = nearest_package(folder, name) if declared is None else declared
                if top not in declared:
                    problems.append(tr("{0}:{1}: '{2}' en yakın package.json içinde tanımlı değil", name, line, top))
    return problems


def critical_list(root):
    """The critical files a package declares for itself, so an older package is held to its own list."""
    source = root / "tools" / "release_package.py"
    try:
        for node in ast.parse(source.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", None) == "CRITICAL" for t in node.targets):
                value = ast.literal_eval(node.value)
                if isinstance(value, tuple) and all(isinstance(item, str) for item in value):
                    return value, tr('paketin kendi listesi')
    except (OSError, SyntaxError, ValueError):
        pass
    return CRITICAL, tr('bu sürümün listesi')


def verify(zip_path, keep=None):
    zip_path = Path(zip_path)
    checks = []

    def check(step, problems, note=None):
        checks.append(dict(step=step, passed=not problems, problems=problems[:50], note=note))
        return not problems

    sidecar = zip_path.with_name(zip_path.name + ".sha256")
    actual = sha256(zip_path.read_bytes())
    if not sidecar.is_file():
        check(tr('SHA-256 özeti'), [tr('{0} bulunamadı', sidecar.name)])
    else:
        recorded = sidecar.read_text(encoding="utf-8").split()
        ok = len(recorded) >= 2 and recorded[0].lower() == actual and recorded[1].lstrip("*") == zip_path.name
        check(tr('SHA-256 özeti'), [] if ok else [tr('kayıtlı {0} ≠ hesaplanan {1}', recorded[:1], actual)], actual)
    folder = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="archguard-package-"))
    result = dict(zip=str(zip_path), sha256=actual, folder=str(folder) if keep else None, checks=checks)
    try:
        try:
            bundle = zipfile.ZipFile(zip_path)
        except zipfile.BadZipFile as error:
            check(tr('arşiv yapısı'), [tr('ZIP açılamadı: {0}', error)])
            result["ok"] = False
            return result
        with bundle:
            names, problems = safe_names(bundle)
            prefixes = {name.split("/", 1)[0] for name in names}
            if len(prefixes) != 1:
                problems.append(tr('tek kök klasör bekleniyor, bulunan: {0}', sorted(prefixes)[:5]))
            prefix = next(iter(prefixes)) if len(prefixes) == 1 else ""
            if f"{prefix}/{MANIFEST}" not in names:
                problems.append(tr('{0} yok', MANIFEST))
            if not check(tr('arşiv yapısı'), problems, tr('{0} girdi · kök {1}/', len(names), prefix)):
                result["ok"] = False
                return result
            folder.mkdir(parents=True, exist_ok=True)
            root = folder / prefix
            for name in names:
                if name.endswith("/"):
                    continue
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(bundle.read(name))
        manifest = json.loads((root / MANIFEST).read_bytes())
        listed = {entry["path"]: entry for entry in manifest.get("files", [])}
        present = sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())
        present = [name for name in present if name != MANIFEST]
        problems = []
        if manifest.get("schema") != SCHEMA:
            problems.append(tr('bilinmeyen şema: {0}', manifest.get('schema')))
        problems += [tr('manifestte var, arşivde yok: {0}', n) for n in sorted(set(listed) - set(present))]
        problems += [tr('arşivde var, manifestte yok: {0}', n) for n in sorted(set(present) - set(listed))]
        for name in sorted(set(listed) & set(present)):
            data = (root / name).read_bytes()
            if sha256(data) != listed[name]["sha256"] or len(data) != listed[name]["bytes"]:
                problems.append(tr('içerik değişmiş: {0}', name))
        if content_digest(list(listed.values())) != manifest.get("contentDigest"):
            problems.append(tr('içerik özeti manifestle uyuşmuyor'))
        check(tr('dosya bütünlüğü'), problems,
              tr('{0} dosya · içerik özeti {1}…', len(listed), str(manifest.get('contentDigest'))[:16]))
        result.update(version=manifest.get("version"), commit=manifest.get("commit"),
                      contentDigest=manifest.get("contentDigest"))
        leaks = [tr("yasak yol: {0}", n) for n in present if forbidden(n)]
        for name in present:
            labels = list(hygiene.findings(Path(name), (root / name).read_bytes()))
            leaks += [f"{name}: {label}" for label in labels]
        leaks += [tr('{0}:{1}: makineye özgü yol {2}', item['file'], item['line'], item['path'])
                  for item in release.machine_paths(set(present), root)]
        check(tr('yerel veri ve sır yok'), leaks)
        problems = version_problems(root)
        if manifest.get("version") != versions(root)["package.json"]:
            problems.append(tr('manifest sürümü {0!r} ≠ package.json', manifest.get('version')))
        check(tr('sürüm tutarlılığı'), problems, manifest.get("version"))
        critical, origin = critical_list(root)
        check(tr('kritik modüller'), [tr("eksik: {0}", name) for name in critical if name not in listed],
              tr('{0} dosya · {1}', len(critical), origin))
        check(tr('Python içe aktarmaları'), python_imports(root, present),
              tr('{0} dosya derlendi; examples/ taranan örnek kaynaktır, çalıştırılmaz', sum(n.endswith('.py') and not n.startswith(SAMPLES) for n in present)))
        check(tr('JavaScript bağımlılıkları'), js_imports(root, present))
        links = [f"{item['file']}: {item['link']} · {item['reason']}"
                 for item in release.document_links(set(present), root)]
        check(tr('kılavuz bağlantıları'), links, f"{sum(n.endswith('.md') for n in present)} belge")
        result["root"] = str(root) if keep else None
        result["ok"] = all(item["passed"] for item in checks)
        return result
    finally:
        if not keep:
            shutil.rmtree(folder, ignore_errors=True)


def unpack_package(zip_path, destination):
    """Extract a verified package's contents (without its top folder) into destination."""
    with zipfile.ZipFile(zip_path) as bundle:
        names, problems = safe_names(bundle)
        if problems:
            raise ValueError("; ".join(problems))
        prefixes = {name.split("/", 1)[0] for name in names}
        if len(prefixes) != 1:
            raise ValueError(tr('Pakette tek kök klasör yok'))
        prefix = prefixes.pop() + "/"
        for name in names:
            if name.endswith("/"):
                continue
            target = destination / name[len(prefix):]
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bundle.read(name))
            if (bundle.getinfo(name).external_attr >> 16) & 0o111:
                target.chmod(0o755)
        manifest = json.loads((destination / MANIFEST).read_bytes())
    return manifest
