"""Check a proposed event contract against its published version: every schema change, the code that
publishes the event, the consumers that read each changed field, and the architecture policy."""

from i18n import tr
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import erosion
import events_config
from reliability import command_timeout
from blast_radius import analyze_impact, event_graph
from adr import describe, fetch_decision, parse_decision, read_snapshot
from ownership import alert_plan, load_catalog, review_lines, review_plan
from repair import plan
import schema_formats
from schema_formats import CONTRACT_SUFFIXES
from python_analysis import scan_python
from java_analysis import scan_java
from kotlin_analysis import scan_kotlin
from csharp_analysis import scan_csharp
from rust_analysis import scan_rust


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError(tr('Yinelenen JSON anahtarı'))
    return result


def invalid_number(value):
    raise ValueError(tr('Geçersiz JSON sayısı: {0}', value))


def parse_contract(data, path):
    try:
        schema = json.loads(data, object_pairs_hook=unique_keys, parse_constant=invalid_number)
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise ValueError(tr('{0}: nesne şeması bekleniyor', path))
    if not isinstance(schema.get("$id"), str) or not schema["$id"]:
        raise ValueError(tr('{0}: sözleşme kimliği eksik', path))
    properties = schema.get("properties")
    required = schema.get("required", [])
    if not isinstance(properties, dict) or not isinstance(required, list):
        raise ValueError(tr('{0}: properties veya required geçersiz', path))
    if any(not isinstance(key, str) or key not in properties for key in required):
        raise ValueError(tr('{0}: required alanları properties içinde tanımlanmalı', path))
    if len(set(required)) != len(required):
        raise ValueError(tr('{0}: required alanları yinelenemez', path))
    return schema


def compare(base, proposed, consumers, producers, path, findings, decision=None, scan_revision=None,
            python_root=None, java_root=None, csharp_root=None, rust_root=None, mode=None):
    """Every difference between two contract versions (schema_compat), with the code that publishes the event
    and the consumer lines that read each changed field. Returns 1 when a change breaks the side the
    compatibility mode protects (FULL: existing consumers and replay of old events)."""
    import schema_compat
    mode = schema_compat.mode_of(base, proposed, mode)
    applies = decision is not None and decision["contract"] == base["$id"]
    required_rule = f"{decision['id']} §{decision['section']}" if applies else tr("Zorunlu alan uyumluluğu")
    general_rule = tr("Şema uyumluluğu ({0})", mode)
    changes = schema_compat.changes(base, proposed)
    if proposed.get(schema_compat.ANNOTATION, base.get(schema_compat.ANNOTATION)) != base.get(schema_compat.ANNOTATION):
        print(tr('{0} | Uyumluluk kipi değişikliği yayımlanmış sürümden okunur: {1}', base["$id"], mode))
    lost = sorted(c["field"] for c in changes if c["change"] in ("removed", "optional") and "." not in c["field"]
                  and "[" not in c["field"])
    proposal = plan(base, proposed) if lost else None
    repairs = {item["field"]: item for item in (proposal or {}).get("changes", [])}
    fields = sorted({schema_compat.top_field(c["field"]) for c in changes} - {"(root)", ""})
    evidence, publishers, subscribers, graph, scans = [], [], [], {}, []
    if changes and (consumers or producers or scan_revision or any((python_root, java_root, csharp_root, rust_root))):
        scans = (scan_revision(base["$id"], fields) if scan_revision else
                 scan_services(consumers, producers, base["$id"], fields, python_root=python_root,
                               java_root=java_root, csharp_root=csharp_root, rust_root=rust_root))
    if scans:
        publications = [site for scan in scans for site in scan["publications"]]
        subscriptions = [site for scan in scans for site in scan["subscriptions"]]
        publishers = [site for site in publications if site["topic"] == base["$id"]]
        subscribers = [site for site in subscriptions if site["topic"] == base["$id"]]
        evidence = [hit for scan in scans for hit in scan["hits"]
                    if hit["topic"] == base["$id"] and schema_compat.top_field(hit["field"]) in fields]
        graph = event_graph(publications, subscriptions)
        for hit in publishers:
            print(tr('  {0} | {1}:{2} | {3} yayımlanıyor', hit['service'], hit['file'], hit['line'], base['$id']))
    status = 0
    for change in changes:
        kind, field = change["change"], change["field"]
        top = schema_compat.top_field(field)
        blocking = schema_compat.blocks(change["breaks"], mode)
        required = kind in ("removed", "optional")
        rule = required_rule if required else general_rule
        if top in ("(root)", ""):
            readers = [dict(site, field="*", subscriptionLine=site["line"]) for site in subscribers]
        else:
            readers = [hit for hit in evidence if schema_compat.related(hit["field"], field)]
        finding = {
            "contract": base["$id"], "path": str(path), "rule": rule, "field": field, "change": kind,
            "detail": change["detail"], "breaks": change["breaks"], "mode": mode, "blocking": blocking,
            "producers": publishers, "consumers": readers,
            "risk": (decision["risk"] if applies and required else
                     "high" if blocking and "consumers" in change["breaks"] else "medium" if blocking else "low"),
        }
        if top != field and top not in ("(root)", ""):
            finding["topField"] = top
        if applies and required:
            finding["decision"] = decision
        if required and field in repairs:
            finding["repair"] = repairs[field]
        elif required and proposal and "manual" in proposal:
            finding["repair"] = proposal
        else:
            finding["repair"] = {"manual": schema_compat.advice(kind)}
        finding["impact"] = analyze_impact(finding, graph)
        findings.append(finding)
        status = max(status, int(blocking))
        if required:
            text = tr("{0} | {1} | Zorunlu alan {2}: {3}", base["$id"], rule,
                      tr("isteğe bağlı oldu") if kind == "optional" else tr("kaldırıldı"), field)
            if change["detail"]:
                text += f" ({change['detail']})"
        else:
            text = f"{base['$id']} | {rule} | {schema_compat.describe(change)}"
        print(text + ("" if blocking or not change["breaks"] else tr(" · {0} kipinde engellemez", mode)))
        for hit in readers:
            print(tr("  {0} | {1}:{2} | {3} okunuyor", hit["service"], hit["file"], hit["line"], hit["field"]))
        for chain in finding["impact"]["potential"].values():
            print(tr('  Olası dolaylı etki ({0}. derece) | ', len(chain)) + " -> ".join(chain))
    if not changes:
        print(tr('{0}: şema değişikliği uyumlu ({1}).', base["$id"], mode))
    return status


JS_SUFFIXES = (".ts", ".tsx", ".mts", ".cts", ".js", ".jsx", ".mjs", ".cjs")  # consumer-analysis.cjs EXTENSIONS
UNPARSED = []  # every file a scanner skipped in this run; the same dicts are made relative for PR scans


def roots_of(value):
    """One root, several roots (a language whose services sit under different folders, Tur 6e) or none."""
    if value is None:
        return []
    return [r for r in value if r] if isinstance(value, (list, tuple)) else [value]


def scan_services(consumers, producers, event_id="", fields=(), *, python_root=None, java_root=None, csharp_root=None, rust_root=None):
    groups = [roots_of(r) for r in (consumers, producers, python_root, java_root, csharp_root, rust_root)]
    if any(len(g) > 1 for g in groups):
        scans = []
        width = max(len(g) for g in groups)
        for i in range(width):
            pick = [g[i] if i < len(g) else None for g in groups]
            scans.extend(scan_services(pick[0], pick[1], event_id, fields, python_root=pick[2], java_root=pick[3],
                                       csharp_root=pick[4], rust_root=pick[5]))
        return scans
    consumers, producers, python_root, java_root, csharp_root, rust_root = [g[0] if g else None for g in groups]
    scans = []
    if producers:
        root = Path(__file__).resolve().parent
        binary = root / ".ci-bin" / ("archguard-go.exe" if os.name == "nt" else "archguard-go")
        command = [str(binary)] if binary.is_file() else ["go", "run", str(root / "go-producer" / "main.go")]
        try:
            result = subprocess.run([*command, "--graph", str(producers)], capture_output=True,
                                    text=True, encoding="utf-8", check=True, timeout=command_timeout.get(),
                                    env=events_config.environment("go"))
            scan = json.loads(result.stdout)
            if any(key not in scan for key in ("references", "unresolved", "unparsed")):
                raise ValueError(tr('Go analiz aracını güncel kaynakla yeniden derleyin'))
            scans.append(scan)
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            raise ValueError(tr('Go analizi tamamlanamadı: {0}', getattr(error, 'stderr', '') or error)) from error
    if consumers:
        analyzer = Path(__file__).with_name("consumer-analysis.cjs")
        try:
            result = subprocess.run(
                ["node", str(analyzer), "--graph", str(consumers), event_id, *fields],
                capture_output=True, text=True, encoding="utf-8", check=True, timeout=command_timeout.get(),
                env=events_config.environment("typescript"),
            )
            scans.append(json.loads(result.stdout))
        except (OSError, ValueError, subprocess.CalledProcessError) as error:
            raise ValueError(tr('Tüketici analizi tamamlanamadı: {0}', getattr(error, 'stderr', '') or error)) from error
    if python_root is not None:
        scans.append(scan_python(python_root, event_id, fields))
    if java_root is not None:
        scans.append(scan_java(java_root, event_id, fields))
        scans.append(scan_kotlin(java_root, event_id, fields))  # Kotlin services share the JVM root (Tur 6d)
    if csharp_root is not None:
        scans.append(scan_csharp(csharp_root, event_id, fields))
    if rust_root is not None:
        scans.append(scan_rust(rust_root, event_id, fields))
    for scan in scans:
        UNPARSED.extend(scan.get("unparsed", []))
    return scans


def git(repo, *args, stdin=None):
    result = subprocess.run(["git", "-C", str(repo), *args], input=stdin, capture_output=True,
                            timeout=command_timeout.get())
    if result.returncode:
        raise ValueError(result.stderr.decode("utf-8", errors="replace").strip()
                         or tr('Git işlemi başarısız: {0}', args[0]))
    return result.stdout


def contract_index(repo, revision, directory):
    entries = git(repo, "ls-tree", "-rz", revision, "--", f":(top,literal){directory}")
    index = {}
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, raw_path = entry.split(b"\t", 1)
        path = raw_path.decode("utf-8")
        if path.lower().endswith(CONTRACT_SUFFIXES):
            mode, _, oid = metadata.split()
            if mode not in (b"100644", b"100755"):
                raise ValueError(tr('{0}: normal bir sözleşme dosyası bekleniyor', path))
            index[path] = oid.decode("ascii")
    return index


def read_blobs(repo, files):
    """Batch immutable objects and check each header and byte count before writing."""
    for start in range(0, len(files), 64):
        batch = files[start:start + 64]
        payload = b"".join(oid + b"\n" for oid, _ in batch)
        raw = git(repo, "cat-file", "--batch", stdin=payload)
        pos = 0
        for oid, destination in batch:
            end = raw.find(b"\n", pos)
            header = raw[pos:end].split()
            if end < 0 or len(header) != 3 or header[:2] != [oid, b"blob"] or not header[2].isdigit():
                raise ValueError(tr('Git nesne yanıtı geçersiz'))
            pos = end + 1
            end = pos + int(header[2])
            if raw[end:end + 1] != b"\n":
                raise ValueError(tr('Git nesne içeriği eksik'))
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as output:
                output.write(memoryview(raw)[pos:end])
            pos = end + 1
        if pos != len(raw):
            raise ValueError(tr('Git nesne yanıtında fazla veri var'))


def copy_sources(repo, revision, root, directory, suffix):
    if directory.anchor or ".." in directory.parts or not directory.parts:
        raise ValueError(tr('PR kaynak dizini depo köküne göre belirtilmeli'))
    location = root / directory
    location.mkdir(parents=True, exist_ok=True)
    entries = git(repo, "ls-tree", "-rz", revision, "--", ":(top,literal)" + directory.as_posix())
    files = []
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        path = name.decode("utf-8")
        mapping = suffix == (".cs", ".csproj") and path == (directory / "archguard-topics.json").as_posix()
        manifest = suffix == ".rs" and path.endswith("/Cargo.toml")
        if not mapping and not manifest and not path.endswith(suffix):
            continue
        mode, _, oid = metadata.split()
        parts = path.split("/")
        if (mode not in (b"100644", b"100755") or ":" in path or "\\" in path
                or any(p in ("", ".", "..") for p in parts)):
            raise ValueError(tr('Geçersiz kaynak dosyası: {0}', path))
        files.append((oid, root.joinpath(*parts)))
    read_blobs(repo, files)
    return location


def copy_tree(repo, revision, root, directories):
    """Copy every file of a revision under the given repository-relative folders ("." is the whole
    repository) that the scanners and config_links read (config_links.wanted). Each file once, so folders
    may overlap. Nothing is checked out or run."""
    import config_links
    specs = []
    for directory in directories:
        directory = Path(directory)
        if directory.anchor or ".." in directory.parts:
            raise ValueError(tr('PR kaynak dizini depo köküne göre belirtilmeli'))
        specs.append(":(top,literal)" + directory.as_posix() if directory.parts else ":(top)")
        (root / directory).mkdir(parents=True, exist_ok=True)
    entries = git(repo, "ls-tree", "-rz", revision, "--", *specs)
    files, seen = [], set()
    for entry in entries.split(b"\0"):
        if not entry:
            continue
        metadata, name = entry.split(b"\t", 1)
        path = name.decode("utf-8")
        mode, kind, oid = metadata.split()
        if kind != b"blob" or path in seen or not config_links.wanted(path):
            continue
        parts = path.split("/")
        if (mode not in (b"100644", b"100755") or ":" in path or "\\" in path
                or any(p in ("", ".", "..") for p in parts)):
            raise ValueError(tr('Geçersiz kaynak dosyası: {0}', path))
        seen.add(path)
        files.append((oid, root.joinpath(*parts)))
    read_blobs(repo, files)


def relative_sites(scan, root):
    """Repository-relative file names in a scan made on a temporary copy, the configuration evidence included."""
    for key in ("publications", "subscriptions", "hits", "references", "endpoints", "unresolved", "unparsed",
                "external"):
        for site in scan.get(key, []):
            site["file"] = Path(site["file"]).relative_to(root).as_posix()
            if isinstance(site.get("config"), dict) and site["config"].get("file"):
                site["config"] = dict(site["config"], file=Path(site["config"]["file"]).relative_to(root).as_posix())


def declared_services(policy):
    """The services an architecture policy names (its layer map), legacy or versioned."""
    return sorted(erosion.policies.to_engine(policy).get("layers", {}))


def revision_scan(repo, revision, consumers, producers, event_id="", fields=(), *, python_root=None, java_root=None,
                  csharp_root=None, rust_root=None, config_roots=None, services=()):
    """Scan one revision from copied blobs only; nothing is checked out or run. With config_roots (PR mode
    --config-root), the source folders are copied whole (config_links.wanted) together with the
    configuration folders, and the links that only deployment configuration reveals are added as one more scan."""
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        roots = []
        languages = ((consumers, JS_SUFFIXES), (producers, ".go"), (python_root, ".py"),
                     (java_root, (".java", ".kt")), (csharp_root, (".cs", ".csproj")), (rust_root, ".rs"))
        if config_roots:
            copy_tree(repo, revision, root, [d for value, _ in languages for d in roots_of(value)] + list(config_roots))
            roots = [[root / d for d in roots_of(value)] or None for value, _ in languages]
        else:
            for value, suffix in languages:
                copied = [copy_sources(repo, revision, root, d, suffix) for d in roots_of(value)]
                roots.append(copied or None)
        scans = scan_services(roots[0], roots[1], event_id, fields, python_root=roots[2],
                              java_root=roots[3], csharp_root=roots[4], rust_root=roots[5])
        if config_roots:
            import config_links
            sources = list(dict.fromkeys(r for group in roots for r in roots_of(group)))
            scans.append(config_links.analyze(sources, [root / c for c in config_roots], scans, services=services))
        for scan in scans:
            relative_sites(scan, root)
        return scans


def extra_roots(args):
    return dict(python_root=args.python_root, java_root=args.java_root, csharp_root=args.csharp_root, rust_root=args.rust_root)


def policy_identity(policy, path):
    """Which architecture policy decided this result (12.2.3): the versioned stamp, or a digest of a legacy file."""
    if erosion.policies.is_versioned(policy):
        return erosion.policies.stamp(policy)
    canonical = json.dumps(policy, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    import hashlib
    return {"id": Path(path).name, "schema": "legacy", "digest": "sha256:" + hashlib.sha256(canonical).hexdigest()}


def check_architecture(args, report):
    from api_analysis import Inventory, SUFFIXES
    from api_links import breaking, links

    if not any((args.api_root, args.producers, args.consumers, *extra_roots(args).values())):
        raise ValueError(tr('Mimari analiz için en az bir kaynak dizini gerekli'))
    policy = json.loads(args.architecture.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    erosion.validate(policy)
    report["policy"] = policy_identity(policy, args.architecture)
    old = new = before = None
    if "ancestor" in report:
        repo = git(args.repo, "rev-parse", "--absolute-git-dir").decode().strip()

        def snapshot(revision):
            scans = revision_scan(repo, revision, args.consumers, args.producers, **extra_roots(args),
                                  config_roots=args.config_root or None, services=declared_services(policy))
            inv = None
            if args.api_root:
                with tempfile.TemporaryDirectory() as tmp:
                    root = copy_sources(repo, revision, Path(tmp), args.api_root, SUFFIXES)
                    inv = Inventory(root, args.api_root, policy)
            return scans, inv

        before, old = snapshot(report["ancestor"])
        after, new = snapshot(report["head"])
        linked = next((scan for scan in after if "aliases" in scan), None)
        if linked:
            report["configLinks"] = {k: linked[k] for k in ("external", "notes", "aliases")}
    else:
        after = scan_services(args.consumers, args.producers, **extra_roots(args))
        if args.config_root:
            import config_links
            roots = [r for value in (args.consumers, args.producers, *extra_roots(args).values()) for r in roots_of(value)]
            linked = config_links.analyze(roots, args.config_root, after, services=declared_services(policy))
            report["configLinks"] = {k: linked[k] for k in ("external", "notes", "aliases")}
            after.append(linked)
        if args.api_root:
            new = Inventory(args.api_root, args.api_root, policy)
        if args.api_base:
            old = Inventory(args.api_base, args.api_base, policy)
            before = list(after)
    for scans, inv in ((before, old), (after, new)):
        if inv:
            inv.add_routes(scans)
            links(inv, inv, publish=True)
            scans.append(inv.graph)
    changes = list(breaking(old, new, after)) if old else []
    for item in changes:
        report["findings"].append(item)
        print(f"{item['contract']} · {item['change']}")
    current = erosion.inspect(after, policy)
    if args.catalog:
        criticality = {name: entry["criticality"] for name, entry in load_catalog(args.catalog).items()}
        current["coverage"]["criticalGaps"] = [item for item in current["unresolvedReferences"]
                                               if criticality.get(item.get("service")) == "critical"]
    if before is not None:
        result = erosion.compare_snapshots(erosion.inspect(before, policy), current)
        failures = result["introduced"] or changes
    else:
        result = {"after": current}
        failures = current["violations"]
    report["architecture"] = result
    for line in erosion.lines(result):
        print(line)
    if getattr(args, "require_coverage", False) and current["coverage"].get("criticalGaps"):
        print(tr('Kapsam şartı karşılanmadı · kritik serviste çözümlenemeyen bağlantı var'))
        return 1
    return int(bool(failures))


def changed_contracts(repo, index, paths, topics=None):
    """The contracts of the changed files in one revision, any format (schema_formats). Protobuf files compile
    together with every other .proto of the folder so their imports resolve."""
    wanted = sorted(paths.intersection(index))
    needed = set(wanted)
    if any(p.lower().endswith(".proto") for p in wanted):
        needed |= {p for p in index if p.lower().endswith(".proto")}
    files = {path: git(repo, "cat-file", "blob", index[path]) for path in sorted(needed)}
    return schema_formats.load_files(files, wanted, topics, parse_json=parse_contract)


def load_contracts(path, topics=None):
    """The contracts in one file given on the command line; a .proto compiles with the .proto files beside it."""
    path = Path(path)
    if path.suffix.lower() == ".proto":
        folder = path.resolve().parent
        files = {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(folder.rglob("*.proto"))
                 if not p.is_symlink()}
        return schema_formats.load_files(files, [path.resolve().relative_to(folder).as_posix()], topics)
    return schema_formats.load_files({str(path): path.read_bytes()}, None, topics, parse_json=parse_contract)


def read_topics(path):
    if not path:
        return None
    topics = json.loads(Path(path).read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
    if not isinstance(topics, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in topics.items()):
        raise ValueError(tr('{0}: tür adı → konu eşlemesi (JSON nesnesi) bekleniyor', path))
    return topics


def check_pr(args, report):
    repo = git(args.repo, "rev-parse", "--absolute-git-dir").decode().rstrip("\r\n")
    base, head = [git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}")
                  .decode().strip() for ref in (args.base, args.head)]
    ancestor = git(repo, "merge-base", base, head).decode().strip()
    report.update(base=base, head=head, ancestor=ancestor)
    folders = args.contracts or ["contracts"]
    before, after = {}, {}
    for folder in dict.fromkeys(folders):
        before.update(contract_index(repo, ancestor, folder))
        after.update(contract_index(repo, head, folder))
    changed = {path for path in before.keys() | after.keys() if before.get(path) != after.get(path)}
    if not changed:
        print(tr('{0}: değişen sözleşme bulunamadı.', ", ".join(folders)))
        return 0
    topics = read_topics(args.topics)
    old = changed_contracts(repo, before, changed, topics)
    new = changed_contracts(repo, after, changed, topics)
    def scan_head(event_id, fields):
        return revision_scan(repo, head, args.consumers, args.producers, event_id, fields,
                             **extra_roots(args))
    status = 0
    for key in sorted(old.keys() | new.keys()):
        if key not in old:
            print(tr('{0} | Yeni sözleşme: {1}', new[key][0], key))
        elif key not in new:
            print(tr('{0} | Yayımlanmış sözleşme kaldırıldı: {1}', old[key][0], key))
            report["findings"].append({"contract": key, "path": old[key][0], "change": "deleted",
                                       "risk": "high", "producers": [], "consumers": []})
            status = 1
        else:
            path, proposed = new[key]
            print(f"{path} | {key}")
            result = compare(old[key][1], proposed, args.consumers, args.producers, path, report["findings"],
                             report["decision"], scan_head if args.architecture or any(extra_roots(args).values()) else None,
                             mode=args.compatibility)
            status = max(status, result)
    return status


def main():
    if sys.argv[1:2] == ["migrate"]:
        from migration import main as migration_main
        return migration_main(sys.argv[2:])
    if sys.argv[1:2] == ["remediate"]:
        from remediation import main as remediation_main
        return remediation_main(sys.argv[2:])
    if sys.argv[1:2] == ["secure"]:
        from secure_store import main as secure_main
        return secure_main(sys.argv[2:])
    if sys.argv[1:2] == ["workspace"]:
        from workspace_analysis import main as workspace_main
        return workspace_main(sys.argv[2:])
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog=tr('Alt komutlar için pr --help, workspace --help, secure --help, remediate --help veya migrate --help'))
    pr_mode = sys.argv[1:2] == ["pr"]
    if pr_mode:
        parser.prog += " pr"
        parser.add_argument("--base", required=True, help=tr('PR hedef dalı veya commit'))
        parser.add_argument("--head", default="HEAD", help=tr("PR'ın kaynak commit'i"))
        parser.add_argument("--repo", type=Path, default=Path.cwd())
        parser.add_argument("--contracts", action="append", help=tr('Repo köküne göre sözleşme dizini (JSON Schema, Avro, AsyncAPI, Protobuf); birden çok verilebilir, varsayılan: contracts'))
    else:
        parser.add_argument("base", type=Path, nargs="?")
        parser.add_argument("proposed", type=Path, nargs="?")
        parser.add_argument("--api-base", type=Path, help=tr('Önceki API dizini'))
    parser.add_argument("--api-root", type=Path, help=tr('Servislere göre API tanımları ve istemcileri'))
    parser.add_argument("--consumers", type=Path, action="append", help=tr('Yerel TypeScript tüketici servislerinin kök dizini'))
    parser.add_argument("--rust-root", type=Path, action="append", help=tr('Rust servislerinin ana dizini'))
    parser.add_argument("--csharp-root", type=Path, action="append", help=tr('C# servislerinin kök dizini'))
    parser.add_argument("--java-root", type=Path, action="append", help=tr('Java servislerinin kök dizini'))
    parser.add_argument("--python-root", type=Path, action="append", help=tr('Python servislerinin kök dizini'))
    parser.add_argument("--producers", "--go-root", type=Path, action="append", help=tr('Go üretici ve tüketici servislerinin kök dizini'))
    parser.add_argument("--catalog", type=Path, help=tr('Servis sahipliği ve kritiklik kataloğu'))
    parser.add_argument("--config-root", action="append", type=Path, default=[],
                        help=tr("Dağıtım yapılandırması (Kubernetes, Compose, .env, application.yml, Aspire); ortam değişkeni ve servis adıyla kurulan bağlantıları çözer. Birden çok verilebilir. PR kipinde depo köküne göre yazılır, iki sürümün yapılandırması Git'ten okunur ('.' bütün depo)."))
    parser.add_argument("--allow-unparsed", action="store_true",
                        help=tr('Ayrıştırılamayan kaynak dosyalarını yalnızca uyarı say (varsayılan: başarısız)'))
    parser.add_argument("--require-coverage", action="store_true",
                        help=tr('Kritik serviste çözümlenemeyen bağlantı varsa başarısız say'))
    parser.add_argument("--architecture", type=Path, help=tr('Olay bağımlılıkları için katman politikası'))
    parser.add_argument("--topics", type=Path,
                        help=tr('Avro ve Protobuf tür adlarını koddaki konu adlarına eşleyen JSON dosyası (paket.Tür → konu)'))
    parser.add_argument("--compatibility", type=str.upper, choices=("FULL", "FORWARD", "BACKWARD", "NONE"),
                        help=tr('Olay şeması uyumluluk kipi: FULL (varsayılan; tüketiciler ve eski olaylar), FORWARD (mevcut tüketiciler), BACKWARD (eski olayların yeniden okunması), NONE (yalnızca raporla). Verilmezse sözleşmedeki x-archguard-compatibility, o da yoksa FULL.'))
    parser.add_argument("--events-config", type=Path,
                        help=tr('Go, Python ve TypeScript için olay SDK yapılandırması (varsayılan: ARCHGUARD_EVENTS_CONFIG)'))
    parser.add_argument("--json-out", type=Path, help=tr('JSON raporunun yazılacağı dosya'))
    parser.add_argument("--sarif-out", type=Path, help=tr('SARIF 2.1.0 kod tarama raporunun yazılacağı dosya'))
    parser.add_argument("--html-out", type=Path, help=tr('Çevrimdışı etkileşimli etki haritası'))
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--adr", type=Path, help=tr('Denetim kaydı içeren yerel karar belgesi'))
    source.add_argument("--live-adr", action="store_true", help=tr("ADR-017 kararını Confluence'tan oku"))
    source.add_argument("--synced-adr", action="store_true", help=tr('Son eşitlenen Confluence kopyasını oku'))
    args = parser.parse_args(sys.argv[2:] if pr_mode else None)
    if args.api_root and not args.architecture:
        parser.error(tr('--api-root için --architecture gerekli'))
    if not pr_mode:
        if args.api_base and not args.api_root:
            parser.error(tr('--api-base için --api-root gerekli'))
        if bool(args.base) != bool(args.proposed) or (not args.base and not args.api_root and not args.architecture):
            parser.error(tr('İki olay şeması, --api-root veya --architecture gerekli'))
    UNPARSED.clear()
    try:
        if args.events_config:
            events_config.configure(events_config.load(args.events_config))
        events_config.current()
        catalog = load_catalog(args.catalog) if args.catalog else None
        if args.live_adr:
            decision = fetch_decision()
        elif args.synced_adr:
            decision = read_snapshot()
        else:
            path = args.adr or Path(__file__).with_name("examples") / "ADR-017.md"
            decision = parse_decision(path.read_text(encoding="utf-8-sig"))
            decision["source"] = "local" if args.adr else "snapshot"
        decision["sourceLabel"] = describe(decision)
        if decision.get("stale"):
            print(tr('Uyarı · ') + decision["sourceLabel"])
        # Keep credentials out of Git and analyzer subprocesses.
        os.environ.pop("CONFLUENCE_API_TOKEN", None)
        os.environ.pop("CONFLUENCE_EMAIL", None)
        report = {"version": 1, "findings": [], "decision": decision,
                  "eventSdks": {"digest": events_config.digest(), "ids": [s["id"] for s in events_config.current()]}}
        if pr_mode:
            status = check_pr(args, report)
        elif not args.base:
            status = 0
        else:
            topics = read_topics(args.topics)
            old, new = load_contracts(args.base, topics), load_contracts(args.proposed, topics)
            if len(old) == 1 and len(new) == 1 and old.keys() != new.keys():
                raise ValueError(tr('Karşılaştırma aynı sözleşme sürümünü gerektirir'))
            status = 0
            for key in sorted(old.keys() | new.keys()):
                if key not in old:
                    print(tr('{0} | Yeni sözleşme: {1}', args.proposed, key))
                elif key not in new:
                    print(tr('{0} | Yayımlanmış sözleşme kaldırıldı: {1}', args.proposed, key))
                    report["findings"].append({"contract": key, "path": str(args.proposed), "change": "deleted",
                                               "risk": "high", "producers": [], "consumers": []})
                    status = 1
                else:
                    status = max(status, compare(old[key][1], new[key][1], args.consumers, args.producers,
                                                 args.proposed, report["findings"], decision, **extra_roots(args),
                                                 mode=args.compatibility))
        if args.architecture:
            status = max(status, check_architecture(args, report))
        unparsed = sorted({(item["file"], item.get("line") or 0): item for item in UNPARSED}.values(),
                          key=lambda item: (item["file"], item.get("line") or 0))
        if unparsed:
            report["unparsed"] = unparsed
            for item in unparsed:
                print(tr('Ayrıştırılamayan dosya · {0}:{1} · {2}', item['file'], item.get('line') or '?', item.get('reason', '')))
            if not args.allow_unparsed:
                print(tr('{0} dosya ayrıştırılamadığı için analiz eksik; sonuç başarısız sayıldı (yalnızca uyarı için --allow-unparsed)', len(unparsed)))
                status = max(status, 1)
        if catalog is not None:
            report["review"] = review_plan(report["findings"], catalog)
            report["alerts"] = alert_plan(report, catalog)
            for line in review_lines(report["review"]):
                print(line)
        report["result"] = "FAILED" if status else "PASSED"
        if pr_mode and os.getenv("BITBUCKET_PR_ID") and os.getenv("BITBUCKET_BUILD_NUMBER"):
            report["pullRequest"] = {"repo": os.getenv("BITBUCKET_REPO_FULL_NAME"),
                                     "number": int(os.environ["BITBUCKET_PR_ID"]),
                                     "build": int(os.environ["BITBUCKET_BUILD_NUMBER"])}
        if args.html_out:
            from impact_map import write_map
            write_map(args.html_out, report, catalog)
        if args.json_out:
            args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        if args.sarif_out:
            import sarif
            sarif.write(report, args.sarif_out, Path.cwd())
        return status
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2


if __name__ == "__main__":
    from i18n import safe_console
    safe_console()
    sys.exit(main())
