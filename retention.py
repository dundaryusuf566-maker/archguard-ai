"""Retention (stage 12.1.4): who keeps what, for how long, and a cleanup that lists before it deletes.

The policy (examples/retention.json) names a category, an owner role and a maximum age for every
kind of file ArchGuard leaves behind: the encrypted vault, plain HTML and JSON reports, patch
previews (which contain source code), test-browser profiles (cookies), transfer and temporary
copies, release packages and logs. Records that are evidence (policy history, feedback, the
deletion log itself, backups, identity files) are kept; CI artifacts live in Bitbucket and are
only listed.

    python retention.py plan                     # writes lab-local/retention-plan.json, deletes nothing
    python retention.py apply --plan lab-local/retention-plan.json

``apply`` deletes exactly the files in a plan made in the last 24 hours, and only those whose
size and modification time are unchanged since the plan; everything else is skipped and
reported. Each run appends a line to lab-local/retention-log.jsonl.
"""
from i18n import tr
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / "lab-local"
POLICY = ROOT / "examples" / "retention.json"
PLAN = LOCAL / "retention-plan.json"
LOG = LOCAL / "retention-log.jsonl"
SCHEMA = "archguard.retention/v1"
PLAN_SCHEMA = "archguard.retention-plan/v1"
OWNERS = ("reviewer", "operator", "auditor", "admin")
PLAN_LIFETIME = 24 * 3600
DAY = 86400


def glob_regex(pattern):
    out, i = "", 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + r"\Z")


def load_policy(path=POLICY):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise ValueError(tr('Saklama politikası şeması {0} olmalı', SCHEMA))
    seen = set()
    for category in data["categories"]:
        name = category.get("name")
        if not name or name in seen:
            raise ValueError(tr('Kategori adı eksik veya tekrar ediyor: {0}', name))
        seen.add(name)
        if category.get("owner") not in OWNERS:
            raise ValueError(tr('{0}: sorumlu rol şunlardan biri olmalı: {1}', name, ', '.join(OWNERS)))
        modes = [bool(category.get("keep")), bool(category.get("external")), "maxAgeDays" in category]
        if sum(modes) != 1:
            raise ValueError(tr("{0}: keep, external veya maxAgeDays'ten tam biri gerekli", name))
        if "maxAgeDays" in category and not (isinstance(category["maxAgeDays"], int) and category["maxAgeDays"] >= 0):
            raise ValueError(tr('{0}: maxAgeDays sıfır veya pozitif tam sayı olmalı', name))
        if not category.get("external") and not category.get("patterns"):
            raise ValueError(tr('{0}: desen gerekli', name))
        category["_regex"] = [glob_regex(p) for p in category.get("patterns", [])]
    return data


def candidates(local=LOCAL, temp=None):
    """(display path, real path) for files under lab-local and in the system temp folder's archguard-* folders."""
    temp = Path(temp or tempfile.gettempdir())
    roots = [(local, "lab-local")]
    if temp.is_dir():
        roots += [(entry, "{TEMP}/" + entry.name) for entry in sorted(temp.iterdir())
                  if entry.name.startswith("archguard-") and entry.is_dir() and not entry.is_symlink()]
    for base, label in roots:
        if not base.is_dir():
            continue
        for folder, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if not (Path(folder) / d).is_symlink())
            for name in sorted(files):
                path = Path(folder) / name
                if path.is_symlink():
                    continue
                yield f"{label}/{path.relative_to(base).as_posix()}", path


def classify(policy, shown):
    for category in policy["categories"]:
        if any(regex.match(shown) for regex in category["_regex"]):
            return category
    return None


def plan(policy, now=None, local=LOCAL, temp=None):
    now = time.time() if now is None else now
    delete, kept, unclassified = [], {}, []
    for shown, path in candidates(local, temp):
        try:
            info = path.stat()
        except OSError:
            continue
        category = classify(policy, shown)
        if category is None:
            unclassified.append(shown)
            continue
        age = (now - info.st_mtime) / DAY
        summary = kept.setdefault(category["name"], dict(files=0, bytes=0))
        if category.get("keep") or age <= category["maxAgeDays"]:
            summary["files"] += 1
            summary["bytes"] += info.st_size
            continue
        delete.append(dict(path=shown, category=category["name"], owner=category["owner"], ageDays=round(age, 1),
                           bytes=info.st_size, mtime=info.st_mtime_ns))
    digest = hashlib.sha256(json.dumps([{k: v for k, v in c.items() if not k.startswith("_")}
                                        for c in policy["categories"]], sort_keys=True).encode()).hexdigest()
    return {"schema": PLAN_SCHEMA, "createdAt": int(now), "policyDigest": digest,
            "categories": [{k: v for k, v in c.items() if not k.startswith("_")} for c in policy["categories"]],
            "delete": delete, "kept": kept, "unclassified": unclassified}


def resolve(shown, local=LOCAL, temp=None):
    """Real path for a plan entry, refusing anything outside lab-local and the temp archguard-* folders."""
    temp = Path(temp or tempfile.gettempdir()).resolve()
    if shown.startswith("lab-local/"):
        base, rest = Path(local).resolve(), shown[len("lab-local/"):]
    elif shown.startswith("{TEMP}/archguard-"):
        rest = shown[len("{TEMP}/"):]
        base = temp
    else:
        raise ValueError(tr('Plan dışarıdaki bir yolu içeriyor: {0}', shown))
    path = (base / rest).resolve()
    if base not in path.parents:
        raise ValueError(tr('Plan dışarıdaki bir yolu içeriyor: {0}', shown))
    return path


def apply(document, now=None, local=LOCAL, temp=None):
    now = time.time() if now is None else now
    if document.get("schema") != PLAN_SCHEMA:
        raise ValueError(tr('Bu bir saklama planı değil'))
    if not 0 <= now - document["createdAt"] <= PLAN_LIFETIME:
        raise ValueError(tr("Plan 24 saatten eski veya ileri tarihli; yeniden 'retention.py plan' çalıştırın"))
    deleted, skipped, by_category, freed = [], [], {}, 0
    parents = set()
    for entry in document["delete"]:
        try:
            path = resolve(entry["path"], local, temp)
            info = path.stat()
        except FileNotFoundError:
            skipped.append(dict(path=entry["path"], reason=tr('zaten yok')))
            continue
        except (OSError, ValueError) as error:
            skipped.append(dict(path=entry["path"], reason=str(error)))
            continue
        if path.is_symlink() or info.st_size != entry["bytes"] or info.st_mtime_ns != entry["mtime"]:
            skipped.append(dict(path=entry["path"], reason=tr('plandan sonra değişti')))
            continue
        try:
            path.unlink()
        except OSError as error:
            skipped.append(dict(path=entry["path"], reason=tr('silinemedi: {0}', error.__class__.__name__)))
            continue
        deleted.append(entry["path"])
        freed += entry["bytes"]
        by_category[entry["category"]] = by_category.get(entry["category"], 0) + 1
        parents.add(path.parent)
    removed_dirs = 0
    roots = {Path(local).resolve(), Path(temp or tempfile.gettempdir()).resolve()}
    for folder in sorted(parents, key=lambda p: len(p.parts), reverse=True):
        while folder not in roots and any(root in folder.parents for root in roots):
            try:
                folder.rmdir()  # only succeeds when empty
            except OSError:
                break
            removed_dirs += 1
            folder = folder.parent
    record = dict(at=int(now), planCreatedAt=document["createdAt"], policyDigest=document["policyDigest"],
                  deleted=len(deleted), bytes=freed, byCategory=by_category, emptyFoldersRemoved=removed_dirs,
                  skipped=skipped)
    log = Path(local) / LOG.name
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def size(value):
    return f"{value / 1_048_576:.1f} MB" if value >= 1_048_576 else f"{value / 1024:.0f} KB"


def plan_lines(document):
    by = {}
    for entry in document["delete"]:
        files, total = by.get(entry["category"], (0, 0))
        by[entry["category"]] = (files + 1, total + entry["bytes"])
    yield tr('Saklama planı · hiçbir şey silinmedi')
    for category in document["categories"]:
        name = category["name"]
        if category.get("external"):
            yield tr("  ↗ {0} · sorumlu {1} · harici: {2}", category['label'], category['owner'], category.get('how', ''))
            continue
        rule = tr('süresiz') if category.get("keep") else tr('{0} gün', category['maxAgeDays'])
        files, total = by.get(name, (0, 0))
        kept = document["kept"].get(name, {})
        line = tr("  {0} {1} · sorumlu {2} · {3}", '✗' if files else '·', category['label'], category['owner'], rule)
        if files:
            line += tr(' · silinecek {0} dosya ({1})', files, size(total))
        if kept.get("files"):
            line += tr(' · kalacak {0} dosya', kept['files'])
        yield line
    if document["unclassified"]:
        yield tr('  ? Kuralı olmayan {0} dosya (silinmez, kural eklenmeli):', len(document['unclassified']))
        for shown in document["unclassified"][:10]:
            yield f"      {shown}"
    total = sum(entry["bytes"] for entry in document["delete"])
    yield (tr('Silinecek toplam {0} dosya ({1}). Listeyi inceleyin, ardından: python retention.py apply --plan ', len(document['delete']), size(total)) + (PLAN.relative_to(ROOT).as_posix()))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="retention.py", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    make = commands.add_parser("plan", help=tr('Silinecek dosyaların listesini çıkar; hiçbir şey silme'))
    make.add_argument("--policy", type=Path, default=POLICY)
    make.add_argument("--out", type=Path, default=PLAN)
    run = commands.add_parser("apply", help=tr('Bir planı uygula: yalnızca listedeki ve değişmemiş dosyaları sil'))
    run.add_argument("--plan", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "plan":
            document = plan(load_policy(args.policy))
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(document, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print("\n".join(plan_lines(document)))
            return 0
        record = apply(json.loads(args.plan.read_text(encoding="utf-8")))
    except (ValueError, OSError, KeyError) as error:
        print(tr('Hata: {0}', error), file=sys.stderr)
        return 2
    print(tr('Silindi · {0} dosya ({1}) · boş klasör {2}', record['deleted'], size(record['bytes']), record['emptyFoldersRemoved']))
    for item in record["skipped"]:
        print(tr('  Atlandı: {0} · {1}', item['path'], item['reason']))
    print(tr('Kayıt: {0}', LOG.relative_to(ROOT).as_posix()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
