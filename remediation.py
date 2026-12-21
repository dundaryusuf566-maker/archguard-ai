"""Local, single-file Python import repairs verified against the resolved dependency graph."""
from i18n import tr
import argparse
import ast
import codecs
from collections import Counter
import difflib
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

import erosion
from ownership import unique_keys
from python_analysis import IGNORED, scan_python


def sources(root):
    files = {}

    def fail(exc):
        raise exc

    for folder, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED)
        if any((Path(folder) / d).is_symlink() or getattr(Path(folder) / d, "is_junction", lambda: False)()
               for d in dirs):
            raise ValueError(tr('Kaynak ağacında bağlı dizin var'))
        for name in sorted(names):
            if not name.endswith(".py"):
                continue
            path = Path(folder) / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(tr('Normal Python kaynak dosyası gerekli'))
            rel = path.relative_to(root).as_posix()
            if not re.fullmatch(r"[\w./-]+", rel) or ".git" in Path(rel).parts:
                raise ValueError(tr('Yama için güvenli göreli kaynak yolu gerekli'))
            files[rel] = path.read_bytes()
    return files


def inspect(root, policy):
    scan = scan_python(root)
    for sites in scan.values():
        for site in sites:
            site["file"] = Path(site["file"]).relative_to(root).as_posix()
    return erosion.inspect([scan], policy)


def module_path(module, trees):
    stem = module.replace(".", "/")
    options = [name for name in (stem + ".py", stem + "/__init__.py") if name in trees]
    return options[0] if len(options) == 1 else None


def direct_origin(node, trees):
    """Only follow a plain, unambiguous re-export to its original definition."""
    if not isinstance(node, ast.ImportFrom) or node.level or not node.module:
        return None
    bridge = module_path(node.module, trees)
    if not bridge:
        return None
    symbols = {}
    for stmt in trees[bridge].body:
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant) and isinstance(stmt.value.value, str):
            continue
        if not isinstance(stmt, ast.ImportFrom) or stmt.level or not stmt.module:
            return None
        for alias in stmt.names:
            if alias.name == "*" or alias.asname not in (None, alias.name) or alias.name in symbols:
                return None
            symbols[alias.name] = stmt.module
    origins = {symbols.get(n.name) for n in node.names}
    if len(origins) != 1 or None in origins:
        return None
    origin = origins.pop()
    source = module_path(origin, trees)
    if not source or source == bridge:
        return None
    for alias in node.names:
        definitions = [s for s in trees[source].body
                       if isinstance(s, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
                       and s.name == alias.name]
        if len(definitions) != 1:
            return None
    return origin, bridge, source


def rewrite(original, file, edits):
    """Change only the module tokens. AST byte offsets are UTF-8 offsets."""
    bom = codecs.BOM_UTF8 if original.startswith(codecs.BOM_UTF8) else b""
    raw = original[len(bom):]
    lines = raw.splitlines(keepends=True)
    tree = ast.parse(raw.decode("utf8"), filename=file)
    for index, origin in edits:
        node = tree.body[index]
        line = lines[node.lineno - 1]
        start = node.col_offset
        match = re.compile(rb"from[ \t]+(" + re.escape(node.module.encode()) + rb")[ \t]+import\b").match(line, start)
        if not match:
            return None
        lines[node.lineno - 1] = line[:match.start(1)] + origin.encode() + line[match.end(1):]
        node.module = origin
    updated = bom + b"".join(lines)
    parsed = ast.parse(updated.decode("utf-8-sig"), filename=file)
    if ast.dump(tree) != ast.dump(parsed):
        raise ValueError(tr('Beklenmeyen AST değişikliği'))
    compile(updated, file, "exec", dont_inherit=True)
    return updated


def make_patch(path, before, after):
    rows = difflib.unified_diff(before.decode().splitlines(True), after.decode().splitlines(True),
                                fromfile="a/" + path, tofile="b/" + path, n=3)
    return "".join(row if row.endswith("\n") else row + "\n\\ No newline at end of file\n" for row in rows)


def apply_in_sandbox(folder, patch):
    for flags in (["--check"], []):
        cmd = ["git", "-c", "core.autocrlf=false", "apply", "--whitespace=nowarn", *flags, "-"]
        result = subprocess.run(cmd, input=patch.encode(), cwd=folder, capture_output=True)
        if result.returncode:
            raise ValueError(tr('Yama geçici dizinde Git doğrulamasını geçemedi'))


def key(edge):
    return edge["consumer"], edge["provider"], edge["kind"], edge.get("target", edge.get("topic"))


def regression(before, after, edge, origin, caller, count):
    """Require exactly the intended evidence move and a strict architectural improvement."""
    delta = erosion.compare_snapshots(before, after)
    if (delta["introduced"] or after["noncompliant"] >= before["noncompliant"]
            or after["score"] is None or after["score"] <= before["score"]):
        return False
    for field in ("unresolvedReferences", "unresolvedTopics", "databases", "endpoints"):
        if before[field] != after[field]:
            return False
    replacement = [e for e in after["edges"] if e["kind"] == "import" and e["target"] == origin
                   and e["consumer"] == edge["consumer"] and e["provider"] != edge["provider"] and not e["rules"]]
    if len(replacement) != 1:
        return False

    def evidence(snapshot):
        return Counter((key(e), json.dumps(proof, sort_keys=True)) for e in snapshot["edges"] for proof in e["evidence"])

    expected = evidence(before)
    moved = 0
    for proof in edge["evidence"]:
        if proof["caller"]["file"] == caller:
            location = json.dumps(proof, sort_keys=True)
            expected[key(edge), location] -= 1
            expected[key(replacement[0]), location] += 1
            moved += 1
    return moved == count and expected == evidence(after)


def fingerprint(root, files, policy_bytes):
    data = [str(root), sha256(policy_bytes).hexdigest(),
            [(p, sha256(b).hexdigest()) for p, b in sorted(files.items())]]
    return sha256(json.dumps(data).encode()).hexdigest()


TEST_TIMEOUT = 600


def run_tests(folder, command):
    """Run the project's own test command in a sandbox copy. Never in the working tree."""
    try:
        tokens = shlex.split(command, posix=os.name != "nt")
        if os.name == "nt":  # non-POSIX splitting keeps the quotes around paths with spaces
            tokens = [t[1:-1] if len(t) > 1 and t[0] == t[-1] == '"' else t for t in tokens]
        result = subprocess.run(tokens, cwd=folder, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=TEST_TIMEOUT,
                                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
        tail = (result.stdout + result.stderr).strip().splitlines()[-15:]
        return result.returncode, tail
    except subprocess.TimeoutExpired:
        return "timeout", [f"{TEST_TIMEOUT} saniyede tamamlanmadı"]
    except OSError as error:
        return "error", [str(error)]


def compare_tests(root, candidates, manual, command):
    """Before/after test runs on a full copy of the source root. A patch that breaks passing tests is
    withdrawn and listed for manual review."""
    if not command or not candidates:
        return candidates
    with tempfile.TemporaryDirectory() as tmp:
        sandbox = Path(tmp) / "root"
        shutil.copytree(root, sandbox, symlinks=True, ignore=shutil.ignore_patterns(".git", *IGNORED))
        before, before_tail = run_tests(sandbox, command)
        kept = []
        for candidate in candidates:
            target = sandbox / candidate["file"]
            original = target.read_bytes()
            target.write_bytes(candidate["updated"])
            try:
                after, after_tail = run_tests(sandbox, command)
            finally:
                target.write_bytes(original)
            candidate["tests"] = dict(command=command, before=before, after=after,
                                      baselineFailed=before != 0, tail=after_tail if after != 0 else [])
            if before == 0 and after != 0:
                edge = (candidate["delta"]["resolved"] or [{}])[0]
                manual.append(dict(consumer=edge.get("consumer"), provider=edge.get("provider"), kind="import",
                                   target=candidate["original"], cycle=edge.get("path", []), file=candidate["file"],
                                   advice="Yama mimari ihlali gideriyor ama proje testlerini bozuyor. "
                                          "Değişikliği elle yapın ve test çıktısını inceleyin.",
                                   tests=candidate["tests"]))
            else:
                kept.append(candidate)
        if before != 0:
            for candidate in kept:
                candidate["tests"]["note"] = ("Testler yamadan önce de başarısızdı; karşılaştırma güvenilir değil. "
                                              + " / ".join(before_tail[-3:]))
    return kept


def preview(root, files, policy_bytes):
    policy = json.loads(policy_bytes, object_pairs_hook=unique_keys)
    erosion.validate(policy)
    base = fingerprint(root, files, policy_bytes)
    trees = {name: ast.parse(content.decode("utf-8-sig"), filename=name) for name, content in files.items()}
    candidates, manual = [], []
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for file, data in files.items():
            target = folder / file
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        before = inspect(folder, policy)
        for edge in before["edges"]:
            if not edge["rules"]:
                continue
            callers = {p["caller"]["file"] for p in edge["evidence"] if "caller" in p}
            candidate = None
            if edge["kind"] == "import" and len(callers) == 1:
                file = next(iter(callers))
                nodes = [(i, n) for i, n in enumerate(trees[file].body)
                         if isinstance(n, ast.ImportFrom) and n.module == edge["target"] and not n.level]
                resolved = {direct_origin(n, trees) for _, n in nodes}
                if len(resolved) == 1 and None not in resolved:
                    origin, bridge, source = resolved.pop()
                    edits = [(i, origin) for i, _ in reversed(nodes)]
                    updated = rewrite(files[file], file, edits)
                    if updated:
                        patch = make_patch(file, files[file], updated)
                        try:
                            apply_in_sandbox(folder, patch)
                            if (folder / file).read_bytes() != updated:
                                raise ValueError(tr('Git yaması beklenen içeriği üretmedi'))
                            after = inspect(folder, policy)
                        finally:
                            (folder / file).write_bytes(files[file])
                        if regression(before, after, edge, origin, file, len(edits)):
                            code = sha256((base + patch).encode()).hexdigest()
                            candidate = dict(file=file, approval=code, patch=patch, original=edge["target"],
                                             replacement=origin, bridge=bridge, definition=source,
                                             lines=[n.lineno for _, n in nodes], updated=updated,
                                             delta=erosion.compare_snapshots(before, after))
                            candidates.append(candidate)
            if not candidate:
                cycle = next((v["path"] for v in before["violations"] if v["rule"] == "cycle"
                              and key(v) == key(edge)), [])
                manual.append(dict(consumer=edge["consumer"], provider=edge["provider"], kind=edge["kind"],
                                   target=edge["target"], cycle=cycle,
                                   advice="Ortak tanımı bağımsız bir modüle taşıyıp tüketicileri güncelleyin."
                                   if edge["kind"] == "import" else
                                   "Çağrının yönünü ve eşzamanlı yanıt gereksinimini inceleyin."))
    covered = {key(v) for c in candidates for v in c["delta"]["resolved"]
               if not any(key(other) == key(v) for other in c["delta"]["after"]["violations"])}
    return before, candidates, [m for m in manual if key(m) not in covered]


def approve(root, policy_file, policy_bytes, files, candidate):
    target = root / candidate["file"]
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        tmp.write(candidate["updated"])
        staged = Path(tmp.name)
    try:
        shutil.copymode(target, staged)
        if (sources(root) != files or policy_file.read_bytes() != policy_bytes
                or target.is_symlink() or target.read_bytes() != files[candidate["file"]]):
            raise ValueError(tr('Kaynaklar veya politika değişti. Önizlemeyi yenileyin.'))
        os.replace(staged, target)
    finally:
        staged.unlink(missing_ok=True)


def run(root, policy_file, output, approval=None, test_command=None):
    if root.is_symlink() or not root.is_dir():
        raise ValueError(tr('Normal bir Python servis dizini gerekli'))
    root = root.resolve()
    if output.resolve().is_relative_to(root):
        raise ValueError(tr('Rapor dizini kaynak kökünün dışında olmalı'))
    policy_bytes = policy_file.read_bytes()
    files = sources(root)
    if not files:
        raise ValueError(tr('Python kaynak dosyası bulunamadı'))
    before, candidates, manual = preview(root, files, policy_bytes)
    candidates = compare_tests(root, candidates, manual, test_command)
    if approval is not None:
        selected = [c for c in candidates if c["approval"] == approval]
        if len(selected) != 1:
            raise ValueError(tr('Onay geçersiz veya eski. Önizlemeyi yenileyin.'))
        artifact = output / (approval + ".patch")
        if (artifact.is_symlink() or not artifact.is_file()
                or artifact.read_bytes() != selected[0]["patch"].encode()):
            raise ValueError(tr('İncelenen yama eksik veya değişmiş. Önizlemeyi yenileyin.'))
        approve(root, policy_file, policy_bytes, files, selected[0])
        print(tr('Onaylanan dosya güncellendi · {0}', selected[0]['file']))
        return 0
    output.mkdir(parents=True, exist_ok=True)
    for c in candidates:
        c.pop("updated")
        c["filename"] = c["approval"] + ".patch"
    report = dict(version=1, result="FAILED" if before["violations"] else "PASSED", findings=[],
                  architecture=dict(after=before), remediation=dict(candidates=candidates, manual=manual))
    artifacts = {c["filename"]: c["patch"].encode() for c in candidates}
    artifacts["remediation.json"] = json.dumps(report, ensure_ascii=False, indent=2).encode()
    for name, data in artifacts.items():
        path = output / name
        if path.is_symlink() or path.resolve() == policy_file.resolve():
            raise ValueError(tr('Çıktı yolu geçersiz'))
        with tempfile.NamedTemporaryFile(dir=output, delete=False) as tmp:
            tmp.write(data)
        os.replace(tmp.name, path)
    for c in candidates:
        print(f"{c['file']} · {before['score']} -> {c['delta']['after']['score']} · --approve {c['approval']}")
    print(tr('{0} doğrulanmış yama · {1} elle incelenecek bağlantı', len(candidates), len(manual)))
    return int(bool(before["violations"]))


def main(argv):
    parser = argparse.ArgumentParser(prog="archguard.py remediate")
    parser.add_argument("--python-root", required=True, type=Path)
    parser.add_argument("--architecture", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--approve", help=tr('Tek bir önizlemenin SHA-256 onay kodu'))
    parser.add_argument("--test-command", help=tr('Yamadan önce ve sonra kaynak kökünün geçici kopyasında çalışacak test komutu, örn. "python -m unittest"'))
    args = parser.parse_args(argv)
    try:
        return run(args.python_root, args.architecture, args.out, args.approve, args.test_command)
    except (OSError, SyntaxError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
