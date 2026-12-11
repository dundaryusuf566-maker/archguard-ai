"""Check a proposed flat event schema against its published version."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path


def parse_contract(data, path):
    try:
        schema = json.loads(data)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError(f"{path}: nesne şeması bekleniyor")
    if not isinstance(schema.get("$id"), str) or not schema["$id"]:
        raise ValueError(f"{path}: sözleşme kimliği eksik")
    properties = schema.get("properties")
    required = schema.get("required", [])
    if not isinstance(properties, dict) or not isinstance(required, list):
        raise ValueError(f"{path}: properties veya required geçersiz")
    if any(not isinstance(key, str) or key not in properties for key in required):
        raise ValueError(f"{path}: required alanları properties içinde tanımlanmalı")
    return schema


def compare(base, proposed, consumers, producers, path, findings):
    lost = sorted(set(base.get("required", [])) - set(proposed.get("required", [])))
    evidence = []
    publishers = []
    if lost and producers:
        root = Path(__file__).resolve().parent
        binary = root / ".ci-bin" / ("archguard-go.exe" if os.name == "nt" else "archguard-go")
        command = [str(binary)] if binary.is_file() else ["go", "run", str(root / "go-producer" / "main.go")]
        try:
            result = subprocess.run([*command, str(producers), base["$id"]], capture_output=True,
                                    text=True, encoding="utf-8", check=True)
            publishers = json.loads(result.stdout)
            for hit in publishers:
                print(f"  {hit['service']} | {hit['file']}:{hit['line']} | {base['$id']} yayımlanıyor")
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            raise ValueError(f"Go üretici analizi tamamlanamadı: {getattr(error, 'stderr', '') or error}") from error
    if lost and consumers:
        analyzer = Path(__file__).with_name("consumer-analysis.cjs")
        try:
            result = subprocess.run(
                ["node", str(analyzer), str(consumers), base["$id"], *lost],
                capture_output=True, text=True, encoding="utf-8", check=True,
            )
            evidence = json.loads(result.stdout)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            raise ValueError(f"Tüketici analizi tamamlanamadı: {getattr(error, 'stderr', '') or error}") from error
    for field in lost:
        findings.append({
            "contract": base["$id"], "path": str(path), "rule": "ADR-017 §3",
            "field": field, "change": "optional" if field in proposed["properties"] else "removed",
            "producers": publishers, "consumers": [hit for hit in evidence if hit["field"] == field],
            "risk": "high",
        })
        change = "isteğe bağlı oldu" if field in proposed["properties"] else "kaldırıldı"
        print(f"{base['$id']} | ADR-017 §3 | Zorunlu alan {change}: {field}")
        for hit in evidence:
            if hit["field"] == field:
                print(f"  {hit['service']} | {hit['file']}:{hit['line']} | {field} okunuyor")
    if not lost:
        print("ADR-017 §3: Mevcut zorunlu alanlar korundu.")
    return 1 if lost else 0


def git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip()
                         or f"Git işlemi başarısız: {args[0]}")
    return result.stdout


def contract_index(repo, revision, directory):
    entries = git(repo, "ls-tree", "-rz", revision, "--", f":(top,literal){directory}")
    index = {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        path = raw_path.decode("utf-8")
        if path.endswith(".json"):
            mode, _, oid = metadata.split()
            if mode not in (b"100644", b"100755"):
                raise ValueError(f"{path}: normal bir JSON dosyası bekleniyor")
            index[path] = oid.decode("ascii")
    return index


def changed_contracts(repo, index, paths):
    contracts = {}
    for path in sorted(paths.intersection(index)):
        schema = parse_contract(git(repo, "cat-file", "blob", index[path]), path)
        key = schema["$id"]
        if key in contracts:
            raise ValueError(f"{path}: değişen şemalarda yinelenen kimlik: {key}")
        contracts[key] = path, schema
    return contracts


def check_pr(args, report):
    repo = git(args.repo, "rev-parse", "--show-toplevel").decode().rstrip("\r\n")
    base, head = [git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
                  .decode().strip() for ref in (args.base, args.head)]
    ancestor = git(repo, "merge-base", base, head).decode().strip()
    report.update(base=base, head=head, ancestor=ancestor)
    before = contract_index(repo, ancestor, args.contracts)
    after = contract_index(repo, head, args.contracts)
    changed = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    if not changed:
        print(f"{args.contracts}: değişen sözleşme bulunamadı.")
        return 0
    old = changed_contracts(repo, before, changed)
    new = changed_contracts(repo, after, changed)
    status = 0
    for key in sorted(old.keys() | new.keys()):
        if key not in old:
            print(f"{new[key][0]} | Yeni sözleşme: {key}")
        elif key not in new:
            print(f"{old[key][0]} | Yayımlanmış sözleşme kaldırıldı: {key}")
            report["findings"].append({"contract": key, "path": old[key][0], "change": "deleted",
                                       "risk": "high", "producers": [], "consumers": []})
            status = 1
        else:
            path, proposed = new[key]
            print(f"{path} | {key}")
            result = compare(old[key][1], proposed, args.consumers, args.producers, path, report["findings"])
            status = max(status, result)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="PR analizi: archguard.py pr --help")
    pr_mode = sys.argv[1:2] == ["pr"]
    if pr_mode:
        parser.prog += " pr"
        parser.add_argument("--base", required=True, help="PR hedef dalı veya commit")
        parser.add_argument("--head", default="HEAD", help="PR kaynak commit'i")
        parser.add_argument("--repo", type=Path, default=Path.cwd())
        parser.add_argument("--contracts", default="contracts", help="Repo köküne göre JSON sözleşme dizini")
    else:
        parser.add_argument("base", type=Path)
        parser.add_argument("proposed", type=Path)
    parser.add_argument("--consumers", type=Path, help="Yerel TypeScript tüketici servislerinin kök dizini")
    parser.add_argument("--producers", type=Path, help="Yerel Go üretici servislerinin kök dizini")
    parser.add_argument("--json-out", type=Path, help="JSON raporunun yazılacağı dosya")
    args = parser.parse_args(sys.argv[2:] if pr_mode else None)
    try:
        report = {"version": 1, "findings": []}
        if pr_mode:
            status = check_pr(args, report)
        else:
            base, proposed = [parse_contract(path.read_bytes(), path) for path in (args.base, args.proposed)]
            if base["$id"] != proposed["$id"]:
                raise ValueError("Karşılaştırma aynı sözleşme sürümünü gerektirir")
            status = compare(base, proposed, args.consumers, args.producers, args.proposed, report["findings"])
        if args.json_out:
            report["result"] = "FAILED" if status else "PASSED"
            args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return status
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
