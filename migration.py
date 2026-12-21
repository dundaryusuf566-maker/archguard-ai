"""Review, approve and reverse a batch of explicit import migrations."""
from i18n import tr
import argparse
import base64
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

import archguard
import erosion
from migration_ast import LOCAL, rewrite, validate_path
from remediation import apply_in_sandbox, make_patch, key
from workspace_analysis import LANG

EXT = dict(python=".py", typescript=".ts", go=".go", java=".java", csharp=".cs", rust=".rs")
SKIP = {"target", "node_modules", "vendor", "bin", "obj", "venv", "__pycache__"}


def linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def configuration(plan, policy):
    erosion.validate(policy)
    if (not isinstance(plan, dict) or set(plan) != {"roots", "moves"} or not isinstance(plan["roots"], dict)
            or not isinstance(plan["moves"], list) or not plan["moves"]):
        raise ValueError(tr('roots ve moves gerekli'))
    roots, rules = plan["roots"], defaultdict(dict)
    for lang, folder in roots.items():
        if lang not in EXT or not isinstance(folder, str) or not re.fullmatch(r"[\w-]+", folder):
            raise ValueError(tr('Her dil için tek bir alt dizin gerekli'))
    if len({f.casefold() for f in roots.values()}) != len(roots):
        raise ValueError(tr('Dil dizinleri ayrı olmalı'))
    modules = policy.get("modules", {})
    for item in plan["moves"]:
        if (not isinstance(item, dict) or set(item) != {"language", "consumer", "from", "to"}
                or not all(isinstance(v, str) for v in item.values())):
            raise ValueError(tr('Geçersiz geçiş tanımı'))
        lang, consumer, old, new = (item[k] for k in ("language", "consumer", "from", "to"))
        if (lang not in roots or consumer not in policy["layers"]
                or not all(validate_path(lang, v) and v in modules for v in (old, new))
                or len({consumer, modules[old], modules[new]}) != 3):
            raise ValueError(tr('Kaynak, hedef ve tüketici ayrı ve politikada tanımlı olmalı'))
        sep = {"java": ".", "rust": "::", "go": "/"}.get(lang)
        if sep and old.split(sep)[-1] != new.split(sep)[-1]:
            raise ValueError(tr('{0}: tür veya paket adı değiştirilemez', lang))
        mapping = rules[lang, consumer]
        if old in mapping or old in mapping.values() or new in mapping or new in mapping.values():
            raise ValueError(tr('Çakışan veya zincirleme geçişler desteklenmiyor'))
        mapping[old] = new
    return roots, rules


def snapshot(root, roots):
    result = {}

    def fail(exc):
        raise exc

    for lang, folder in roots.items():
        location = root / folder
        if linked(location) or not location.is_dir():
            raise ValueError(tr('{0}: normal bir dizin gerekli', folder))
        for base, dirs, files in os.walk(location, onerror=fail):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP)
            if any(linked(Path(base) / d) for d in dirs):
                raise ValueError(tr('Bağlı dizinler desteklenmiyor'))
            for name in sorted(files):
                path = Path(base) / name
                if not (path.suffix == EXT[lang] or lang == "rust" and name == "Cargo.toml"
                        or lang == "csharp" and (path.suffix == ".csproj" or name == "archguard-topics.json")):
                    continue
                rel = path.relative_to(root).as_posix()
                if linked(path) or not path.is_file() or not re.fullmatch(r"[\w./-]+", rel, re.ASCII):
                    raise ValueError(tr('Bağlı veya desteklenmeyen kaynak yolu'))
                result[rel] = path.read_bytes()
    return result


def inspect(folder, roots, policy):
    args = dict(consumers=None, producers=None)
    for lang, path in roots.items():
        args[LANG[lang]] = folder / path
    sys.path.insert(0, str(LOCAL))
    try:
        scans = archguard.scan_services(**args)
    finally:
        sys.path.remove(str(LOCAL))
    for scan in scans:
        for category in ("publications", "subscriptions", "hits", "references", "endpoints"):
            for site in scan.get(category, []):
                site["file"] = Path(site["file"]).relative_to(folder).as_posix()
    return erosion.inspect(scans, policy)


def verify(before, after, edits, policy):
    delta = erosion.compare_snapshots(before, after)
    if (delta["introduced"] or after["noncompliant"] >= before["noncompliant"]
            or not after["dependencies"] or after["score"] <= before["score"]):
        raise ValueError(tr('Paket yeni ihlal getiriyor veya mimari uyumu iyileştirmiyor'))
    for field in ("unresolvedReferences", "unresolvedTopics", "databases", "endpoints"):
        if before[field] != after[field]:
            raise ValueError(tr('Paket beklenmeyen değişiklik üretti: {0}', field))

    def evidence(graph):
        return Counter((key(edge), json.dumps(site, sort_keys=True)) for edge in graph["edges"]
                       for site in edge["evidence"])

    expected = evidence(before)
    bad = {key(edge) for edge in before["edges"] if edge["rules"]}
    good = {key(edge) for edge in after["edges"] if not edge["rules"]}
    for e in edits:
        old, new = [(e["consumer"], policy["modules"][v], "import", v) for v in (e["original"], e["replacement"])]
        proof = json.dumps(dict(caller=dict(service=e["consumer"], file=e["file"], line=e["line"])), sort_keys=True)
        if old not in bad or new not in good or expected[old, proof] < 1:
            raise ValueError(tr('{0}: değişen bağlantı doğrulanamadı', e['file']))
        expected[old, proof] -= 1
        expected[new, proof] += 1
    if expected != evidence(after):
        raise ValueError(tr('Plan dışı bağımlılık değişikliği'))
    return delta


def signature(root, plan, policy, files):
    digest = sha256()
    for part in (str(root).encode(), plan, policy):
        digest.update(sha256(part).digest())
    for name, content in sorted(files.items()):
        digest.update(sha256(name.encode()).digest())
        digest.update(sha256(content).digest())
    return digest.hexdigest()


def preview(files, roots, rules, policy):
    languages = {value: lang for lang, value in roots.items()}
    changed, edits, matched = {}, [], set()
    for name, data in files.items():
        path = Path(name)
        lang = languages[path.parts[0]]
        if len(path.parts) < 3 or path.suffix != EXT[lang]:
            continue
        service = path.parts[1]
        mapping = rules.get((lang, service))
        if not mapping:
            continue
        updated, moves = rewrite(lang, data, mapping)
        if not moves:
            continue
        changed[name] = updated
        for move in moves:
            edits.append(dict(move, file=name, language=lang, consumer=service))
            matched.add((lang, service, move["original"]))
    required = {(lang, service, old) for (lang, service), mapping in rules.items() for old in mapping}
    if required != matched:
        raise ValueError(tr('Eşleşmeyen geçişler: {0}', sorted(required - matched)))
    patch = "".join(make_patch(name, files[name], changed[name]) for name in sorted(changed))
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for sub in roots.values():
            (folder / sub).mkdir()
        for name, data in files.items():
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        before = inspect(folder, roots, policy)
        apply_in_sandbox(folder, patch)
        if snapshot(folder, roots) != {**files, **changed}:
            raise ValueError(tr('Git uygulaması planlanan içerikle eşleşmedi'))
        after = inspect(folder, roots, policy)
    delta = verify(before, after, edits, policy)
    reasons = [tr('Hedef modüllerin çalışma zamanı uyumluluğu ayrıca doğrulanmalı')]
    if len(changed) > 1:
        reasons.append(tr('Birden fazla dosya değişiyor'))
    if len({e["language"] for e in edits}) > 1:
        reasons.append(tr('Birden fazla dil etkileniyor'))
    if any(v["rule"] == "cycle" for v in delta["resolved"]):
        reasons.append(tr('Döngüye katılan bağlantılar değişiyor'))
    candidate = dict(files=sorted(changed), moves=edits, patch=patch, delta=delta,
                     risk="high" if len(reasons) > 1 else "medium", reasons=reasons)
    return candidate, changed


def write_file(path, data, preserve=False):
    if linked(path):
        raise ValueError(tr('Bağlı dosyaya yazılamaz'))
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        temp = Path(tmp.name)
        tmp.write(data)
    try:
        if preserve:
            shutil.copymode(path, temp)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def replace_batch(root, original, changed):
    # Resolve once: a short (8.3) Windows path such as RUNNER~1 would otherwise fail the link check below.
    root = Path(root).resolve()
    written = []
    try:
        for name, data in sorted(changed.items()):
            path = root / name
            if path.resolve() != path or linked(path) or path.read_bytes() != original[name]:
                raise ValueError(tr('{0}: kaynak değişti', name))
            write_file(path, data, True)
            written.append(name)
    except (OSError, ValueError, KeyboardInterrupt) as exc:
        failures = []
        for name in reversed(written):
            path = root / name
            try:
                if path.resolve() != path or path.read_bytes() != changed[name]:
                    failures.append(name)
                else:
                    write_file(path, original[name], True)
            except (OSError, ValueError):
                failures.append(name)
        if failures:
            raise ValueError(tr('Kısmi yazma geri alınamadı: {0}', failures)) from exc
        raise


def run(root, plan_file, policy_file, out, approval=None, rollback=None):
    if linked(root) or not root.is_dir() or out.resolve().is_relative_to(root.resolve()):
        raise ValueError(tr('Normal kaynak kökü ve ayrı bir çıktı dizini gerekli'))
    root = root.resolve()
    plan_bytes, policy_bytes = plan_file.read_bytes(), policy_file.read_bytes()
    plan, policy = [json.loads(b, object_pairs_hook=archguard.unique_keys) for b in (plan_bytes, policy_bytes)]
    roots, rules = configuration(plan, policy)
    current = snapshot(root, roots)
    original = current.copy()
    if rollback is not None:
        if not re.fullmatch("[a-f0-9]{64}", rollback):
            raise ValueError(tr('Geçersiz geri alma kodu'))
        backup = out / (rollback + ".archguard-backup.json")
        data = json.loads(backup.read_bytes(), object_pairs_hook=archguard.unique_keys)
        if not isinstance(data, dict) or not data.keys() <= current.keys() or not all(isinstance(v, str) for v in data.values()):
            raise ValueError(tr('Yedek geçersiz'))
        for name, value in data.items():
            original[name] = base64.b64decode(value, validate=True)
    candidate, changes = preview(original, roots, rules, policy)
    code = sha256((signature(root, plan_bytes, policy_bytes, original) + candidate["patch"]).encode()).hexdigest()
    candidate.update(approval=code, filename=code + ".patch")
    patch = out / candidate["filename"]
    if approval is None and rollback is None:
        report = dict(version=1, result="FAILED", findings=[], architecture=dict(after=candidate["delta"]["before"]),
                      remediation=dict(candidates=[candidate], manual=[]))
        out.mkdir(parents=True, exist_ok=True)
        for file in (patch, out / "migration.json"):
            if file.resolve() in (plan_file.resolve(), policy_file.resolve()):
                raise ValueError(tr('Girdi dosyasına yazılamaz'))
        write_file(patch, candidate["patch"].encode())
        write_file(out / "migration.json", json.dumps(report, ensure_ascii=False, indent=2).encode())
        print(tr('{0} dosya · {1} değişiklik · {2} · --approve {3}', len(changes), len(candidate['moves']), candidate['risk'], code))
        return 1
    if rollback is not None:
        if code != rollback or current != {**original, **changes} or data.keys() != changes.keys():
            raise ValueError(tr('Yedek veya kaynaklar değişti. Geri alma durduruldu.'))
        changes = {name: original[name] for name in changes}
    else:
        if approval != code or linked(patch) or patch.read_bytes() != candidate["patch"].encode():
            raise ValueError(tr('Onay veya yama güncel değil'))
        backup = out / (code + ".archguard-backup.json")
        data = {name: base64.b64encode(original[name]).decode() for name in changes}
        if backup.resolve() in (plan_file.resolve(), policy_file.resolve()):
            raise ValueError(tr('Girdi dosyasına yazılamaz'))
        write_file(backup, json.dumps(data).encode())
    if (current != snapshot(root, roots) or policy_file.read_bytes() != policy_bytes
            or plan_file.read_bytes() != plan_bytes):
        raise ValueError(tr('Kaynak, politika veya plan değişti'))
    replace_batch(root, current, changes)
    print(tr('Geri alındı.') if rollback else tr('Uygulandı. Geri almak için --rollback {0}', code))
    return 0


def main(argv):
    parser = argparse.ArgumentParser(prog="archguard.py migrate")
    for option in ("root", "plan", "architecture", "out"):
        parser.add_argument("--" + option, type=Path, required=True)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--approve")
    action.add_argument("--rollback")
    args = parser.parse_args(argv)
    try:
        return run(args.root, args.plan, args.architecture, args.out, args.approve, args.rollback)
    except (ValueError, OSError, SyntaxError) as exc:
        print(exc, file=sys.stderr)
        return 2
