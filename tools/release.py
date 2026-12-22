"""Release preparation (stage 12.0).

``inventory`` (12.0.1) classifies every file in the working copy and checks that
the tracked sources are complete and safe to package:

* tracked source: goes into a release
* rebuildable: tools, dependencies and build output recreated by ``tools/project.py setup``
* local data: reports, caches, profiles and keys under lab-local/ (never packaged)
* review: untracked files outside the known categories, or ignored files whose
  role is unknown. A release is blocked until each one is tracked, ignored on
  purpose or removed.

It also fails when a tracked file looks like a secret, when code refers to a file
that exists only locally, when a document links to a missing or untracked file,
or when tracked text contains a machine-specific absolute path.

    python tools/release.py inventory [--json-out lab-local/release-inventory.json]

``clean-check`` (12.0.3) unpacks the committed sources (nothing else) into a new
folder and runs setup, every parser install, ``doctor --strict``, the strict test
suite (a skipped test fails), Node tests, all demos and the accuracy gate there.
Reports written in that folder must not contain its absolute path.

    python tools/release.py clean-check [--keep] [--offline] [--reuse-parsers] [--package ZIP]

``version``, ``package`` and ``verify-package`` (12.0.4) live in release_package.py:

    python tools/release.py version [--set 0.12.0-rc.1]
    python tools/release.py package [--out lab-local/release]
    python tools/release.py verify-package lab-local/release/ArchGuard-AI-<version>.zip
"""
__import__("sys").path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))  # i18n is in the project root
from i18n import tr
import argparse
import ast
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import hygiene  # noqa: E402

REBUILDABLE = (".ci-bin/", "node_modules/", "forge/node_modules/", "jira-graph/node_modules/",
               "jira-graph/static/app.js")
LOCAL = ("lab-local/",)
CACHE = re.compile(r"(^|/)(__pycache__|\.pytest_cache|\.mypy_cache|\.venv|venv)(/|$)|\.py[cod]$")
TEXT = {".py", ".cjs", ".js", ".ts", ".go", ".java", ".cs", ".rs", ".md", ".json", ".yml", ".yaml", ".toml",
        ".txt", ".html", ".css", ".graphql", ".gql", ".proto", ".csproj", ".mod"}
MACHINE_PATH = re.compile(r"(?i)(?<![\w/])(?:[a-z]:\\\\?(?:users|documents and settings)\\\\?[^\s\"'`]+"
                          r"|/(?:home|users)/[a-z0-9._-]+/[^\s\"'`]*|/sessions/[^\s\"'`]+)")
LINK = re.compile(r"\]\(([^)\s]+)\)")
LARGE = 5 * 1024 * 1024
# Lines that document a placeholder path on purpose are listed here, not silenced in code.
PATH_EXAMPLES = {"README.md", "examples/readiness.md", "docs/Yol-Haritasi.md"}
# The detector's own pattern and its tests contain path shapes by design.
PATH_RULES = {"tools/release.py", "test_release.py"}


def git(*args):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, check=True).stdout


def tracked_files():
    return {entry.decode("utf-8") for entry in git("ls-files", "--cached", "-z").split(b"\0") if entry}


def ignored_files():
    out = git("ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--directory")
    return {entry.decode("utf-8") for entry in out.split(b"\0") if entry}


def untracked_files():
    out = git("ls-files", "--others", "--exclude-standard", "-z")
    return {entry.decode("utf-8") for entry in out.split(b"\0") if entry}


def classify_ignored(path):
    if path.startswith(LOCAL):
        return "local"
    if path.startswith(REBUILDABLE) or CACHE.search(path.rstrip("/")):
        return "rebuildable"
    return "review"


def is_file(path):
    try:
        return path.is_file()
    except OSError:  # protected location or a pattern that only looks like a path
        return False


def code_references(tracked):
    """String literals in tracked code that name a file of this repository."""
    missing = []
    folded = {name.casefold() for name in tracked}
    for name in sorted(tracked):
        path = ROOT / name
        if path.suffix == ".py":
            try:
                values = [node.value for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig")))
                          if isinstance(node, ast.Constant) and isinstance(node.value, str)]
            except (SyntaxError, UnicodeError):
                continue
        elif path.suffix in (".cjs", ".js"):
            values = re.findall(r"""["'`]([\w./-]+\.\w{1,6})["'`]""", path.read_text(encoding="utf-8", errors="replace"))
        else:
            continue
        for value in set(values):
            if "/" not in value and "." not in value or len(value) > 200 or value.startswith(("http", "/")):
                continue
            for base in (ROOT, path.parent):
                candidate = (base / value)
                try:
                    # ROOT may be a short (8.3) Windows path such as RUNNER~1; compare resolved paths on both sides.
                    relative = candidate.resolve().relative_to(ROOT.resolve()).as_posix()
                except (ValueError, OSError):
                    continue
                # On case-insensitive file systems a different-case name matches a tracked file; a real
                # case mismatch still fails on Linux, where only the exact name exists.
                if (is_file(candidate) and relative not in tracked and relative.casefold() not in folded
                        and not relative.startswith(LOCAL + REBUILDABLE)):
                    missing.append(dict(file=name, reference=value, resolved=relative))
                    break  # the same file seen from the root and from the file's own folder counts once
    return missing


def document_links(tracked, root=None):
    root = root or ROOT
    broken = []
    for name in sorted(n for n in tracked if n.endswith(".md")):
        text = (root / name).read_text(encoding="utf-8")
        for target in LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            plain = target.split("#", 1)[0]
            if not plain:
                continue
            resolved = ((root / name).parent / plain).resolve()
            try:
                relative = resolved.relative_to(root.resolve()).as_posix()
            except ValueError:
                broken.append(dict(file=name, link=target, reason=tr('depo dışı')))
                continue
            if resolved.is_dir():
                if not any(t.startswith(relative + "/") for t in tracked):
                    broken.append(dict(file=name, link=target, reason=tr('izlenmeyen dizin')))
            elif relative not in tracked:
                broken.append(dict(file=name, link=target, reason=tr('yok') if not resolved.exists() else tr("izlenmiyor")))
    return broken


def machine_paths(tracked, root=None):
    root = root or ROOT
    found = []
    for name in sorted(tracked):
        path = root / name
        if (path.suffix not in TEXT or not path.is_file() or name.startswith("examples/accuracy/")
                or name in PATH_RULES):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1):
            for match in MACHINE_PATH.findall(line):
                if name in PATH_EXAMPLES and ("Program Files" in line or "chrome.exe" in line):
                    continue
                found.append(dict(file=name, line=number, path=match[:120]))
    return found


def inventory():
    tracked = tracked_files()
    rows, problems = [], []
    for name in sorted(tracked):
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            problems.append(dict(kind="missing", file=name, reason=tr('İzlenen dosya çalışma kopyasında yok veya bağlantı')))
            continue
        labels = list(hygiene.findings(Path(name), path.read_bytes()))
        if labels:
            problems.append(dict(kind="secret", file=name, reason=", ".join(labels)))
        if path.stat().st_size > LARGE:
            problems.append(dict(kind="large", file=name, reason=f"{path.stat().st_size // 1024} KB"))
        rows.append(dict(file=name, category="source"))
    for name in sorted(untracked_files()):
        rows.append(dict(file=name, category="review"))
        problems.append(dict(kind="untracked", file=name, reason=tr('Git dışında; sürüme alın, yok sayın veya kaldırın')))
    for name in sorted(ignored_files()):
        category = classify_ignored(name)
        rows.append(dict(file=name, category=category))
        if category == "review":
            problems.append(dict(kind="ignored-unknown", file=name,
                                 reason=tr('Yok sayılıyor ama rolü bilinmiyor; yerel veri mi, araç mı?')))
    for item in code_references(tracked):
        problems.append(dict(kind="local-reference", file=item["file"],
                             reason=tr('Kod yalnızca yerelde bulunan {0} dosyasına başvuruyor', item['resolved'])))
    for item in document_links(tracked):
        problems.append(dict(kind="broken-link", file=item["file"], reason=f"{item['link']} · {item['reason']}"))
    for item in machine_paths(tracked):
        problems.append(dict(kind="machine-path", file=f"{item['file']}:{item['line']}",
                             reason=tr('Makineye özgü yol: {0}', item['path'])))
    counts = Counter(row["category"] for row in rows)
    head = git("rev-parse", "HEAD").decode().strip()
    return {"version": 1, "head": head, "counts": dict(sorted(counts.items())), "problems": problems,
            "files": rows}


PARSERS = ("csharp", "rust", "api", "migrate", "security", "perf")
DEMO = ("demo", "--java", "--csharp", "--rust", "--api", "--workspace", "--twin", "--remediate", "--migrate")
REPORTS = (".json", ".html", ".md", ".patch", ".txt")


def unpack(destination):
    """Extract the committed tree only: no working-copy files, no ignored folders."""
    archive = git("archive", "--format=tar", "HEAD")
    with tarfile.open(fileobj=io.BytesIO(archive)) as bundle:
        for member in bundle.getmembers():
            target = (destination / member.name).resolve()
            if not str(target).startswith(str(destination.resolve())) or member.issym() or member.islnk():
                raise ValueError(tr('Arşivde güvensiz yol: {0}', member.name))
        try:
            bundle.extractall(destination, filter="data")  # Python's safe extraction filter
        except TypeError:  # interpreters without the filter argument; members were checked above
            bundle.extractall(destination)


def leaks(folder):
    """Reports must not carry the absolute path of the folder they were produced in."""
    needles = {str(folder.resolve()), folder.resolve().as_posix()}
    found = []
    for path in sorted((folder / "lab-local").rglob("*")):
        if path.is_file() and path.suffix in REPORTS:
            text = path.read_text(encoding="utf-8", errors="replace")
            if any(needle in text for needle in needles):
                found.append(path.relative_to(folder).as_posix())
    return found


def child_environment():
    """Environment for setup and test children, plus notes on machine tools taken from this copy."""
    environment, notes = dict(os.environ), []
    # Child Pythons write to a pipe; without this a Turkish Windows console code page garbles their output.
    environment.update(PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    # A Go SDK unpacked under .ci-bin/go is a machine tool like the JDK or Node, not project output.
    local_go = ROOT / ".ci-bin" / "go" / "bin"
    if (local_go / ("go.exe" if os.name == "nt" else "go")).is_file() and not shutil.which("go"):
        environment["PATH"] = str(local_go) + os.pathsep + environment.get("PATH", "")
        notes.append(tr('Go SDK çalışma kopyasından: {0}', local_go.relative_to(ROOT).as_posix()))
    return environment, notes


def clean_check(keep=False, offline=False, reuse_parsers=False, allow_skip=(), folder=None, package=None):
    started = time.time()
    head = git("rev-parse", "HEAD").decode().strip()
    source = "commit"
    destination = Path(folder) if folder else Path(tempfile.mkdtemp(prefix="archguard-clean-"))
    destination.mkdir(parents=True, exist_ok=True)
    steps, ok = [], True
    python = sys.executable
    environment, tools = child_environment()
    try:
        eol = git("config", "--get", "core.autocrlf").decode().strip()
    except subprocess.CalledProcessError:
        eol = ""
    if eol in ("true", "input") and not package:
        tools.append(tr('Git core.autocrlf={0}: kaynaklar bu ayarın ürettiği satır sonlarıyla açıldı', eol))

    def step(name, command, env=None):
        nonlocal ok
        began = time.time()
        print(f"\n=== {name}", flush=True)
        result = subprocess.run(command, cwd=destination, env=dict(environment, **(env or {})),
                                capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = (result.stdout + result.stderr).strip().splitlines()[-8:]
        for line in tail:
            print("   " + line)
        passed = result.returncode == 0
        ok = ok and passed
        steps.append(dict(step=name, passed=passed, exit=result.returncode,
                          seconds=round(time.time() - began, 1), tail=tail))
        return passed

    try:
        if package:
            import release_package
            manifest = release_package.unpack_package(package, destination)
            head, source = manifest["commit"], tr("paket {0}", Path(package).name)
        else:
            unpack(destination)
        steps.append(dict(step=tr('kaynakları aç'), passed=True, exit=0, seconds=0.0,
                          tail=[tr('{0} · commit {1} · {2} öğe', source, head[:12], sum(1 for _ in destination.rglob('*')))]))
        if step(tr('kurulum'), [python, "tools/project.py", "setup"] + (["--offline"] if offline else [])):
            for name in PARSERS:
                local = ROOT / ".ci-bin" / name
                if reuse_parsers and local.is_dir():
                    shutil.copytree(local, destination / ".ci-bin" / name, dirs_exist_ok=True)
                    steps.append(dict(step=tr('ayrıştırıcı {0} (çalışma kopyasından)', name), passed=True, exit=0,
                                      seconds=0.0, tail=[]))
                else:
                    step(tr('ayrıştırıcı {0}', name), [python, "tools/project.py", name])
            step("doctor --strict", [python, "tools/project.py", "doctor", "--strict",
                                     "--json-out", "lab-local/doctor.json"])
            step(tr('katı test'), [python, "tools/project.py", "check", "--strict",
                               *[arg for text in allow_skip for arg in ("--allow-skip", text)]])
            step(tr('tüm demolar'), [python, "tools/project.py", *DEMO])
            step(tr('doğruluk'), [python, "tools/project.py", "accuracy"])
            leaked = leaks(destination)
            steps.append(dict(step=tr('rapor yol sızıntısı'), passed=not leaked, exit=int(bool(leaked)), seconds=0.0,
                              tail=leaked[:20]))
            ok = ok and not leaked
    finally:
        if not keep:
            shutil.rmtree(destination, ignore_errors=True)
    return {"version": 1, "head": head, "source": source, "ok": ok, "folder": str(destination) if keep else None,
            "seconds": round(time.time() - started, 1), "offline": offline, "reuseParsers": reuse_parsers,
            "allowedSkips": list(allow_skip), "tools": tools, "steps": steps}


LABELS = {"source": tr('sürüme girecek kaynak'), "rebuildable": tr('yeniden üretilebilir'), "local": tr('yerel veri'),
          "review": tr('incelenecek')}


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    inv = commands.add_parser("inventory", help=tr('Kaynakları sınıflandır ve sürüme hazır olup olmadığını denetle'))
    inv.add_argument("--json-out", type=Path)
    clean = commands.add_parser("clean-check", help=tr("Commit'li kaynaklarla ayrı klasörde tam kurulum ve doğrulama"))
    clean.add_argument("--keep", action="store_true", help=tr('Geçici klasörü silme'))
    clean.add_argument("--offline", action="store_true", help=tr('npm önbelleğini kullan (setup --offline)'))
    clean.add_argument("--reuse-parsers", action="store_true",
                       help=tr('Ayrıştırıcıları indirmek yerine bu kopyanın .ci-bin klasöründen al (tam temiz değildir)'))
    clean.add_argument("--allow-skip", action="append", default=[], metavar="TEXT")
    clean.add_argument("--dir", type=Path, help=tr('Geçici klasör yerine bu boş klasörü kullan'))
    clean.add_argument("--json-out", type=Path, default=ROOT / "lab-local" / "clean-check.json")
    clean.add_argument("--package", type=Path, metavar="ZIP",
                       help=tr('Commit yerine doğrulanmış sürüm paketini aç ve onunla kur'))
    ver = commands.add_parser("version", help=tr('Sürüm numarasının her yerde aynı olduğunu denetle'))
    ver.add_argument("--set", metavar=tr("SÜRÜM"), help=tr("package.json, package-lock.json ve README'yi güncelle"))
    pack = commands.add_parser("package", help=tr("Commit'li kaynaklardan izin listeli ZIP ve SHA-256 üret"))
    pack.add_argument("--out", type=Path, default=ROOT / "lab-local" / "release")
    check = commands.add_parser("verify-package", help=tr('Paketi yeni klasöre açıp yeniden doğrula'))
    check.add_argument("zip", type=Path)
    check.add_argument("--keep", type=Path, metavar=tr("KLASÖR"), help=tr('Açılan paketi bu boş klasörde bırak'))
    for command in (pack, check):
        command.add_argument("--json-out", type=Path)
    hand = commands.add_parser("handover", help=tr('Devir provası: iki paketi kur, ağsız PR analizi, yükseltme ve geri dönüş'))
    hand.add_argument("--package", type=Path, help=tr('Yeni paket (varsayılan: lab-local/release/ArchGuard-AI-<sürüm>.zip)'))
    hand.add_argument("--previous", type=Path, help=tr('Önceki paket (varsayılan: lab-local/release/previous/ içindeki tek ZIP)'))
    hand.add_argument("--keep", type=Path, metavar=tr("KLASÖR"), help=tr('Prova klasörünü silme; bu boş klasörü kullan'))
    hand.add_argument("--offline", action="store_true", help=tr('Kurulumda yalnızca npm önbelleğini kullan'))
    hand.add_argument("--json-out", type=Path, default=ROOT / "lab-local" / "handover.json")
    history = commands.add_parser("history-check", help=tr('Tüm Git geçmişinde sır biçimli içerik ve yazar kimliklerini denetle'))
    history.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    if args.command == "handover":
        return handover_command(args)
    if args.command == "history-check":
        return history_command(args)
    if args.command in ("version", "package", "verify-package"):
        return package_commands(args)
    if args.command == "clean-check":
        if args.package:
            import release_package
            verified = release_package.verify(args.package)
            if not verified["ok"]:
                print(tr('Paket doğrulanamadı; önce python tools/release.py verify-package çalıştırın.'))
                return 1
        before = inventory()
        if before["problems"] and not args.package:
            print(tr('Envanter temiz değil; önce python tools/release.py inventory sorunlarını giderin.'))
            return 1
        if args.dir and args.dir.exists() and any(args.dir.iterdir()):
            print(tr('--dir boş bir klasör olmalı'))
            return 2
        result = clean_check(args.keep, args.offline, args.reuse_parsers, args.allow_skip, args.dir, args.package)
        print("\n" + tr("Temiz kurulum · {0} · commit ", result["source"]) + result["head"][:12] + tr(' · {0} sn', result['seconds']))
        for item in result["steps"]:
            print(tr('  {0} {1} ({2} sn)', '✓' if item['passed'] else '✗', item['step'], item['seconds']))
        if result["reuseParsers"]:
            print(tr('  Not: ayrıştırıcılar çalışma kopyasından alındı; indirme adımı sınanmadı.'))
        for note in result["tools"]:
            print(tr('  Not: {0}', note))
        print(tr('Sonuç · ') + (tr('temiz kurulum başarılı') if result["ok"] else tr('temiz kurulum başarısız')))
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return 0 if result["ok"] else 1
    result = inventory()
    print(tr('Kaynak envanteri · commit {0}', result['head'][:12]))
    for category, count in result["counts"].items():
        print(f"  {LABELS.get(category, category)}: {count}")
    for problem in result["problems"]:
        print(tr('SORUN ') + f"{problem['kind']} · {problem['file']} · {problem['reason']}")
    print(tr('Sonuç · ') + (tr('sürüme hazır değil') if result["problems"] else tr('kaynaklar sürüme hazır')))
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return int(bool(result["problems"]))


def handover_command(args):
    import release_handover
    import release_package
    folder = ROOT / "lab-local" / "release"
    package = args.package or folder / f"ArchGuard-AI-{release_package.versions(ROOT)['package.json']}.zip"
    previous = args.previous
    if previous is None:
        found = sorted((folder / "previous").glob("*.zip"))
        if len(found) != 1:
            print(tr('Önceki paket bulunamadı. Bir önceki doğrulanmış paketi lab-local/release/previous/ klasörüne koyun (yanında .sha256 dosyasıyla) veya --previous ile verin.'))
            return 2
        previous = found[0]
    for path in (package, previous):
        if not Path(path).is_file():
            print(tr('Paket yok: {0}', path))
            return 2
    if args.keep and args.keep.exists() and any(args.keep.iterdir()):
        print(tr('--keep boş bir klasör olmalı'))
        return 2
    result = release_handover.rehearse(package, previous, args.keep, bool(args.keep), args.offline)
    result.update(package=str(package), previous=str(previous))
    print(tr('\nDevir provası · {0} sn', result['seconds']))
    for note in result["notes"]:
        print(tr('  Not: {0}', note))
    if result["folder"]:
        print(tr('  Prova klasörü: {0}', result['folder']))
    print(tr('Sonuç · ') + (tr('devir provası başarılı') if result["ok"] else tr('devir provası başarısız')))
    save(args.json_out, result)
    return 0 if result["ok"] else 1


def history_command(args):
    result = history_check()
    print(tr('Git geçmişi · {0} commit · {1} dosya sürümü tarandı', result['commits'], result['blobs']))
    for item in result["reviewed"]:
        print(tr('  İncelendi: {0} · {1} · {2}', item['path'], ', '.join(item['labels']), item['reason']))
    for problem in result["exemptionProblems"]:
        print(tr("SORUN ") + str(problem))
    for author in result["authors"]:
        print(tr('  Yazar: {0} · {1} commit', author['identity'], author['commits'])
              + (tr(' · yer tutucu kimlik') if author["placeholder"] else ""))
    for item in result["findings"]:
        print(tr("SORUN ") + tr("{0} · {1} · ilk commit {2}", item["path"], ", ".join(item["labels"]), item["commit"][:12]))
    failed = bool(result["findings"] or result["exemptionProblems"])
    print(tr('Sonuç · ') + (tr('geçmişte incelenmemiş sır biçimli içerik var; push öncesi temizlenmeli') if failed
                        else tr('geçmişte incelenmemiş sır biçimli içerik yok')))
    save(args.json_out, result)
    return int(failed)


HISTORY_EXEMPTIONS = "tools/history-exemptions.txt"


def load_exemptions(text):
    """'<blob id> <path>  # reason' lines: a reviewed false positive, bound to that exact file content."""
    rows, problems = {}, []
    for number, line in enumerate(text.splitlines(), start=1):
        body = line.split("#", 1)[0].strip()
        if not body:
            continue
        parts = body.split()
        reason = line.split("#", 1)[1].strip() if "#" in line else ""
        if len(parts) != 2 or not re.fullmatch(r"[0-9a-f]{40}", parts[0]) or not reason:
            problems.append(tr("{0}:{1}: '<40 haneli blob> <yol>  # gerekçe' bekleniyor", HISTORY_EXEMPTIONS, number))
            continue
        rows[parts[0]] = dict(path=parts[1], reason=reason)
    return rows, problems


def history_check():
    """Every blob reachable from any ref, checked with the hygiene rules; push sends all of them."""
    commits = git("rev-list", "--all").decode().split()
    paths = {}
    for line in git("rev-list", "--all", "--objects").decode("utf-8", errors="replace").splitlines():
        object_id, _, path = line.partition(" ")
        if path:
            paths.setdefault(object_id, path)
    first = {}
    for commit in reversed(commits):  # oldest first: remember where each blob appeared
        for entry in git("ls-tree", "-r", "-z", commit).split(b"\0"):
            if entry:
                meta, _, name = entry.partition(b"\t")
                first.setdefault(meta.split()[2].decode(), (commit, name.decode("utf-8", errors="replace")))
    blobs = [object_id for object_id in paths if object_id in first]
    findings = []
    batch = subprocess.run(["git", "-C", str(ROOT), "cat-file", "--batch"], input="\n".join(blobs).encode() + b"\n",
                           capture_output=True, check=True).stdout
    offset = 0
    for object_id in blobs:
        header_end = batch.index(b"\n", offset)
        size = int(batch[offset:header_end].split()[2])
        content = batch[header_end + 1:header_end + 1 + size]
        offset = header_end + 1 + size + 1
        commit, name = first[object_id]
        labels = sorted(set(hygiene.findings(Path(name), content)))
        if labels:
            findings.append(dict(path=name, blob=object_id, commit=commit, labels=labels))
    path = ROOT / HISTORY_EXEMPTIONS
    exemptions, problems = load_exemptions(path.read_text(encoding="utf-8")) if path.is_file() else ({}, [])
    reviewed = []
    for item in list(findings):
        known = exemptions.get(item["blob"])
        if known and known["path"] == item["path"]:
            findings.remove(item)
            reviewed.append(dict(item, reason=known["reason"]))
    found = {item["blob"] for item in reviewed}
    problems += [tr('kullanılmayan muafiyet: {0} {1}', blob, row['path']) for blob, row in exemptions.items() if blob not in found]
    authors = Counter(git("log", "--all", "--format=%an <%ae>").decode("utf-8", errors="replace").splitlines())
    rows = [dict(identity=identity, commits=count, placeholder=identity.endswith(("@localhost>", ".invalid>")))
            for identity, count in authors.most_common()]
    return {"version": 1, "commits": len(commits), "blobs": len(blobs), "authors": rows, "findings": findings,
            "reviewed": reviewed, "exemptionProblems": problems}


def save(path, result):
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def package_commands(args):
    import release_package
    if args.command == "version":
        if args.set:
            try:
                release_package.set_version(ROOT, args.set)
            except ValueError as error:
                print(error)
                return 2
            print(tr('Sürüm {0} olarak yazıldı: package.json, package-lock.json, README.md', args.set))
        found = release_package.versions(ROOT)
        print(tr('Sürüm · ') + str(found["package.json"]))
        for place, value in found.items():
            print(f"  {'✓' if value == found['package.json'] else '✗'} {place}: {value}")
        problems = release_package.version_problems(ROOT)
        for problem in problems:
            print(tr("SORUN ") + problem)
        print(tr('Sonuç · ') + (tr('tutarsız') if problems else tr('tutarlı')))
        return int(bool(problems))
    if args.command == "package":
        result = release_package.build(ROOT, args.out)
        if not result["ok"]:
            for problem in result["problems"]:
                print(tr("SORUN ") + problem)
            print(tr('Sonuç · paket üretilmedi'))
            save(args.json_out, result)
            return 1
        print(tr('Sürüm paketi · {0} · commit {1} · {2} sn', result['version'], result['commit'][:12], result['seconds']))
        print(tr('  {0} · {1} dosya · {2} KB', Path(result['zip']).name, result['files'], result['bytes'] // 1024))
        print(f"  SHA-256       {result['sha256']}")
        print(tr('  İçerik özeti  {0}  (aynı commit için her makinede aynı)', result['contentDigest']))
        for item in result["excluded"]:
            print(tr('  Dışarıda: {0} · {1}', item['path'], item['reason']))
        shown = Path(result["zip"]).resolve()
        shown = shown.relative_to(ROOT).as_posix() if shown.is_relative_to(ROOT) else shown.as_posix()
        print(tr('Sonuç · paket hazır; şimdi: python tools/release.py verify-package ') + shown)
        save(args.json_out, result)
        return 0
    if args.keep and args.keep.exists() and any(args.keep.iterdir()):
        print(tr('--keep boş bir klasör olmalı'))
        return 2
    result = release_package.verify(args.zip, args.keep)
    print(tr('Paket doğrulama · {0} · sürüm {1} · commit {2}', args.zip.name, result.get('version'), str(result.get('commit'))[:12]))
    for item in result["checks"]:
        print(f"  {'✓' if item['passed'] else '✗'} {item['step']}" + (f" · {item['note']}" if item.get("note") else ""))
        for problem in item["problems"]:
            print(f"      {problem}")
    if result.get("root"):
        print(tr('  Açılan paket: {0}', result['root']))
    print(tr('Sonuç · ') + (tr('paket doğrulandı') if result["ok"] else tr('paket doğrulanamadı')))
    save(args.json_out, result)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
