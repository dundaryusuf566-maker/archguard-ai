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
"""
import argparse
import ast
import json
import re
import subprocess
import sys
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
                    relative = candidate.resolve().relative_to(ROOT).as_posix()
                except (ValueError, OSError):
                    continue
                # On case-insensitive file systems a different-case name matches a tracked file; a real
                # case mismatch still fails on Linux, where only the exact name exists.
                if (is_file(candidate) and relative not in tracked and relative.casefold() not in folded
                        and not relative.startswith(LOCAL + REBUILDABLE)):
                    missing.append(dict(file=name, reference=value, resolved=relative))
    return missing


def document_links(tracked):
    broken = []
    for name in sorted(n for n in tracked if n.endswith(".md")):
        text = (ROOT / name).read_text(encoding="utf-8")
        for target in LINK.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            plain = target.split("#", 1)[0]
            if not plain:
                continue
            resolved = ((ROOT / name).parent / plain).resolve()
            try:
                relative = resolved.relative_to(ROOT).as_posix()
            except ValueError:
                broken.append(dict(file=name, link=target, reason="depo dışı"))
                continue
            if resolved.is_dir():
                if not any(t.startswith(relative + "/") for t in tracked):
                    broken.append(dict(file=name, link=target, reason="izlenmeyen dizin"))
            elif relative not in tracked:
                broken.append(dict(file=name, link=target, reason="yok" if not resolved.exists() else "izlenmiyor"))
    return broken


def machine_paths(tracked):
    found = []
    for name in sorted(tracked):
        path = ROOT / name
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
            problems.append(dict(kind="missing", file=name, reason="İzlenen dosya çalışma kopyasında yok veya bağlantı"))
            continue
        labels = list(hygiene.findings(Path(name), path.read_bytes()))
        if labels:
            problems.append(dict(kind="secret", file=name, reason=", ".join(labels)))
        if path.stat().st_size > LARGE:
            problems.append(dict(kind="large", file=name, reason=f"{path.stat().st_size // 1024} KB"))
        rows.append(dict(file=name, category="source"))
    for name in sorted(untracked_files()):
        rows.append(dict(file=name, category="review"))
        problems.append(dict(kind="untracked", file=name, reason="Git dışında; sürüme alın, yok sayın veya kaldırın"))
    for name in sorted(ignored_files()):
        category = classify_ignored(name)
        rows.append(dict(file=name, category=category))
        if category == "review":
            problems.append(dict(kind="ignored-unknown", file=name,
                                 reason="Yok sayılıyor ama rolü bilinmiyor; yerel veri mi, araç mı?"))
    for item in code_references(tracked):
        problems.append(dict(kind="local-reference", file=item["file"],
                             reason=f"Kod yalnızca yerelde bulunan {item['resolved']} dosyasına başvuruyor"))
    for item in document_links(tracked):
        problems.append(dict(kind="broken-link", file=item["file"], reason=f"{item['link']} · {item['reason']}"))
    for item in machine_paths(tracked):
        problems.append(dict(kind="machine-path", file=f"{item['file']}:{item['line']}",
                             reason=f"Makineye özgü yol: {item['path']}"))
    counts = Counter(row["category"] for row in rows)
    head = git("rev-parse", "HEAD").decode().strip()
    return {"version": 1, "head": head, "counts": dict(sorted(counts.items())), "problems": problems,
            "files": rows}


LABELS = {"source": "sürüme girecek kaynak", "rebuildable": "yeniden üretilebilir", "local": "yerel veri",
          "review": "incelenecek"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    inv = commands.add_parser("inventory", help="Kaynakları sınıflandır ve sürüme hazır olup olmadığını denetle")
    inv.add_argument("--json-out", type=Path)
    args = parser.parse_args(argv)
    result = inventory()
    print(f"Kaynak envanteri · commit {result['head'][:12]}")
    for category, count in result["counts"].items():
        print(f"  {LABELS.get(category, category)}: {count}")
    for problem in result["problems"]:
        print(f"SORUN {problem['kind']} · {problem['file']} · {problem['reason']}")
    print("Sonuç · " + ("sürüme hazır değil" if result["problems"] else "kaynaklar sürüme hazır"))
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return int(bool(result["problems"]))


if __name__ == "__main__":
    sys.exit(main())
