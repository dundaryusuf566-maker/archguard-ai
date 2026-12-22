"""Compare a set of local Git snapshots without checking out or executing either revision."""
from i18n import tr
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from threading import Lock

import archguard as ag
import digital_twin
import erosion
import events_config
from blast_radius import analyze_impact, event_graph
from ownership import load_catalog, review_plan, alert_plan

ROOT = Path(__file__).resolve().parent
LANG = {"go": "producers", "typescript": "consumers", "python": "python_root",
        "java": "java_root", "csharp": "csharp_root", "rust": "rust_root"}
SITES = ("publications", "subscriptions", "hits", "references", "endpoints", "unresolved", "unparsed")


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def engine_version():
    code = sha256(sys.version.encode())
    code.update(events_config.digest().encode())  # another SDK configuration must not reuse cached scans
    for pattern in ("archguard.py", "*_analysis.py", "java-analyzer/*.java", "consumer-analysis.cjs",
                    "go-producer/*.go", "requirements*.txt",
                    "package-lock.json", ".ci-bin/archguard-go*"):
        for path in sorted(ROOT.glob(pattern)):
            if path.is_file() and not path.name.startswith("test_"):
                code.update(path.name.encode())
                code.update(path.read_bytes())
    return code.hexdigest()


class Cache:
    def __init__(self, folder, workers=1, store=None):
        self.store = store
        if type(workers) is not int or not 1 <= workers <= 4:
            raise ValueError(tr('İşçi sayısı 1 ile 4 arasında olmalı'))
        self.workers = workers
        self.lock = Lock()
        self.folder = folder
        self.engine = engine_version()
        self.memory = {}
        self.stats = {"hits": 0, "misses": 0, "reused": 0}

    def get(self, key, run):
        key = digest([self.engine, key])
        with self.lock:
            cached = self.memory.get(key)
            if cached is not None:
                self.stats["reused"] += 1
        if cached is not None:
            return deepcopy(cached)
        if self.store is not None:
            scan = self.store.read("cache", key)
            if scan is not None:
                self.stats["hits"] += 1
                self.memory[key] = scan
                return deepcopy(scan)
        if self.folder:
            path = self.folder / (key + ".json")
            try:
                data = json.loads(path.read_bytes())
                if data["checksum"] == digest([key, data["scan"]]):
                    with self.lock:
                        self.stats["hits"] += 1
                        self.memory[key] = data["scan"]
                    return deepcopy(data["scan"])
            except (ValueError, KeyError, TypeError, OSError):
                pass
        with self.lock:
            self.stats["misses"] += 1
        scan = run()
        if self.store is not None:
            self.store.write("cache", key, scan)
        with self.lock:
            self.memory[key] = deepcopy(scan)
        if self.folder:
            self.folder.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.folder, delete=False) as tmp:
                tmp.write(json.dumps(dict(checksum=digest([key, scan]), scan=scan)).encode())
            os.replace(tmp.name, path)
        return scan


def identifier(value):
    return isinstance(value, str) and re.fullmatch(r"[\w][\w.-]*", value)


def repositories(manifest, *, confined=False):
    data = json.loads(manifest.read_bytes(), object_pairs_hook=ag.unique_keys)
    if (not isinstance(data, dict) or set(data) != {"repositories"}
            or not isinstance(data["repositories"], list) or not data["repositories"]):
        raise ValueError(tr('repositories listesi gerekli'))
    result = {}
    for cfg in data["repositories"]:
        if (not isinstance(cfg, dict) or set(cfg) - {"id", "path", "roots", "services", "base", "head"}
                or not identifier(cfg.get("id")) or cfg["id"] in result
                or not isinstance(cfg.get("path"), str) or not cfg["path"].strip()
                or not isinstance(cfg.get("roots"), dict) or not cfg["roots"]):
            raise ValueError(tr('Geçersiz veya yinelenen depo tanımı'))
        name = cfg["id"]
        if confined and (not identifier(cfg["path"]) or cfg["path"] in (".", "..")):
            raise ValueError(tr('Depo kapsam dışında'))
        path = (manifest.parent / cfg["path"]).resolve()
        if confined and (path.parent != manifest.parent.resolve() or (path / ".git").resolve() != path / ".git"
                         or not (path / ".git").is_dir() or (path / ".git/commondir").exists()
                         or (path / ".git/objects/info/alternates").exists()):
            raise ValueError(tr('Bağımsız yerel depo gerekli'))
        if not path.is_dir() or ag.git(path, "rev-parse", "--show-prefix").strip():
            raise ValueError(tr('{0}: yerel Git depo kökü gerekli', name))
        repo = ag.git(path, "rev-parse", "--absolute-git-dir").decode().strip()
        if confined and Path(repo).resolve() != path / ".git":
            raise ValueError(tr('Depo kapsam dışında'))
        if any(r["repo"] == repo for r in result.values()):
            raise ValueError(tr('{0}: aynı depo iki kez tanımlandı', name))
        aliases = cfg.get("services", {})
        if not isinstance(aliases, dict) or not all(identifier(k) and identifier(v) for k, v in aliases.items()):
            raise ValueError(tr('{0}: servis eşlemesi geçersiz', name))
        roots = {}
        for kind, folder in cfg["roots"].items():
            # "config" (Tur 6b): deployment configuration read by config_links; "." is the whole repository.
            whole = kind == "config" and folder == "."
            if (kind not in set(LANG) | {"contracts", "api", "config"} or not isinstance(folder, str)
                    or (not Path(folder).parts and not whole) or Path(folder).anchor or ".." in Path(folder).parts
                    or ":" in folder or "\\" in folder):
                raise ValueError(tr('{0}: kaynak yolu geçersiz', name))
            roots[kind] = Path(folder)

        def resolve(ref):
            if not isinstance(ref, str) or not ref.strip() or "\0" in ref:
                raise ValueError(tr('{0}: Git referansı geçersiz', name))
            return ag.git(repo, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}").decode().strip()

        head = resolve(cfg.get("head", "HEAD"))
        base = resolve(cfg["base"]) if "base" in cfg else head
        ancestor = ag.git(repo, "merge-base", base, head).decode().strip()
        result[name] = dict(repo=repo, roots=roots, aliases=aliases, head=head, base=base, ancestor=ancestor)
    return result


def tree_id(repo, commit, directory):
    if not directory.parts:  # the whole repository
        return ag.git(repo, "rev-parse", "--verify", commit + "^{tree}").decode().strip()
    entries = ag.git(repo, "ls-tree", "-z", commit, "--", ":(top,literal)" + directory.as_posix())
    if not entries:
        return None
    meta, _ = entries.split(b"\t", 1)
    mode, kind, oid = meta.split()
    if kind != b"tree":
        raise ValueError(tr('{0}: kaynak dizini bekleniyor', directory))
    return oid.decode()


class Snapshot:
    def __init__(self, repos, revision, cache, policy):
        self.cache, self.policy = cache, policy
        self.contracts, self.services, self.sources = {}, {}, []
        self.api = None
        self.scans = []
        self.trees = set()
        self.configs = []  # (repository, cfg, commit, folder): deployment configuration (config_links)
        for name, cfg in repos.items():
            repo, commit = cfg["repo"], cfg[revision]
            for kind, directory in cfg["roots"].items():
                tree = tree_id(repo, commit, directory)
                if not tree:
                    continue
                self.trees.add((name, kind))
                if kind == "contracts":
                    index = ag.contract_index(repo, commit, directory.as_posix())
                    for key, (path, schema) in ag.changed_contracts(repo, index, set(index)).items():
                        if key in self.contracts:
                            raise ValueError(tr('Yinelenen sözleşme kimliği: {0}', key))
                        self.contracts[key] = (name + "/" + path, schema)
                elif kind == "api":
                    self.add_api(name, cfg, commit, directory)
                elif kind == "config":
                    self.configs.append((name, cfg, commit, directory))
                else:
                    suffix = {"go": ".go", "python": ".py", "typescript": ag.JS_SUFFIXES,
                              "java": (".java", ".kt"), "rust": ".rs", "csharp": ".cs"}[kind]
                    paths = ag.git(repo, "ls-tree", "-rz", "--name-only", tree).decode().split("\0")
                    for path in paths:
                        parts = path.split("/")
                        if (len(parts) > 1 and path.endswith(suffix)
                                and not any(p.startswith(".") or p in {"target", "node_modules", "vendor",
                                             "bin", "obj", "__pycache__", "venv"} for p in parts[:-1])):
                            self.service(name, cfg, parts[0])
                    self.sources.append((name, cfg, commit, kind, directory, tree))

    def service(self, name, cfg, local):
        canonical = cfg["aliases"].get(local, local)
        previous = self.services.setdefault(canonical, (name, local))
        if previous != (name, local):
            raise ValueError(tr('{0}: servis adı çakışıyor ({1}/{2}, {3}/{4}). services eşlemesi gerekli', canonical, previous[0], previous[1], name, local))
        return canonical

    def site(self, name, cfg, item):
        item["service"] = self.service(name, cfg, item["service"])
        item["repository"] = name
        item["file"] = name + "/" + item["file"]

    def add_api(self, name, cfg, commit, directory):
        from api_analysis import Inventory, SUFFIXES
        with tempfile.TemporaryDirectory() as tmp:
            root = ag.copy_sources(cfg["repo"], commit, Path(tmp), directory, SUFFIXES)
            inv = Inventory(root, directory, self.policy)
        # Remap before linking. Only the in-memory inventory contains request paths.
        ops = {}
        for (kind, _, op), (site, sig, meta) in inv.ops.items():
            self.site(name, cfg, site)
            ops[kind, site["service"], op] = site, sig, meta
        inv.ops = ops
        inv.schemas = {self.service(name, cfg, k): v for k, v in inv.schemas.items()}
        for item in inv.calls + inv.graph["endpoints"]:
            self.site(name, cfg, item)
        inv.queries = [(dict(site), node) for site, node in inv.queries]
        for site, _ in inv.queries:
            self.site(name, cfg, site)
        if self.api is None:
            self.api = inv
        else:
            self.api.ops.update(inv.ops)
            self.api.schemas.update(inv.schemas)
            self.api.queries.extend(inv.queries)
            self.api.calls.extend(inv.calls)
            self.api.graph["endpoints"].extend(inv.graph["endpoints"])

    def scan(self, event="", fields=()):
        scans = []

        def read(source):
            name, cfg, commit, kind, directory, tree = source
            args = dict(consumers=None, producers=None)
            args[LANG[kind]] = directory
            key = [name, kind, directory.as_posix(), tree, event, sorted(fields)]
            return self.cache.get(key, lambda: ag.revision_scan(
                cfg["repo"], commit, event_id=event, fields=fields, **args))

        # Each task has its own temporary tree. Merge in manifest order on the main thread.
        if self.cache.workers > 1 and len(self.sources) > 1:
            with ThreadPoolExecutor(max_workers=self.cache.workers) as pool:
                results = list(pool.map(read, self.sources))
        else:
            results = map(read, self.sources)
        for (name, cfg, *_), parts in zip(self.sources, results, strict=True):
            for scan in parts:
                for category in SITES:
                    for site in scan.get(category, []):
                        self.site(name, cfg, site)
                        for field in ("provider", "namespaceOwner"):
                            if site.get(field):
                                site[field] = cfg["aliases"].get(site[field], site[field])
                scans.append(scan)
        if self.configs:
            scans.append(self.configured(scans))
        return scans

    def configured(self, scans):
        """Links that only deployment configuration reveals, across every repository (config_links). Not cached:
        it also completes the HTTP references of the cached language scans in place."""
        import config_links
        folders = {}
        for name, cfg, commit, kind, directory, tree in self.sources:
            folders.setdefault((name, commit), (cfg, []))[1].append(directory)
        roots = [Path(name) / d for (name, _), (_, dirs) in folders.items() for d in dirs]
        configs = [Path(name) / d for name, _, _, d in self.configs]
        for name, cfg, commit, directory in self.configs:
            folders.setdefault((name, commit), (cfg, []))[1].append(directory)
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for (name, commit), (cfg, dirs) in folders.items():
                ag.copy_tree(cfg["repo"], commit, base / name, dirs)
            linked = config_links.analyze(list(dict.fromkeys(base / r for r in roots)), [base / c for c in configs],
                                          scans, locate=lambda ref: base / ref["file"],
                                          services=ag.declared_services(self.policy))
            ag.relative_sites(linked, base)
        local = {}  # (repository, folder name) -> canonical service name
        for canonical, (repository, folder) in self.services.items():
            local[repository, folder] = canonical
        for category in SITES + ("external",):
            for site in linked.get(category, []):
                repository = site["file"].split("/", 1)[0]
                site["repository"] = repository
                site["service"] = local.get((repository, site["service"]), site["service"])
                if site.get("config", {}).get("file"):
                    site["config"]["repository"] = site["config"]["file"].split("/", 1)[0]
                if site.get("provider"):
                    owners = [canonical for (_, folder), canonical in local.items() if folder == site["provider"]]
                    if len(set(owners)) == 1:
                        site["provider"] = owners[0]
        return linked

    def inspect(self, event="", fields=()):
        self.scans = self.scan(event, fields)
        if self.api:
            from api_links import links
            self.api.add_routes(self.scans)
            links(self.api, self.api, publish=True)
            self.scans.append(self.api.graph)
        self.arch = erosion.inspect(self.scans, self.policy)
        for edge in self.arch["edges"]:
            for side in ("consumer", "provider"):
                entry = self.services.get(edge[side])
                if entry:
                    edge[side + "Repo"] = entry[0]
        return self.arch


def downstream(snapshot):
    graph = event_graph([p for scan in snapshot.scans for p in scan["publications"]],
                        [s for scan in snapshot.scans for s in scan["subscriptions"]])
    for edge in snapshot.arch["edges"]:
        if edge["kind"] == "event":
            continue
        source, target = edge["provider"], edge["consumer"]
        if source not in snapshot.services:
            continue
        for proof in edge["evidence"]:
            caller = proof["caller"]
            site = dict(service=source, repository=snapshot.services[source][0], topic=edge["target"])
            if snapshot.api and (edge["kind"], source, edge["target"]) in snapshot.api.ops:
                site.update(snapshot.api.ops[edge["kind"], source, edge["target"]][0])
            else:
                site.update(file=caller["file"], line=caller["line"], evidenceType="caller")
            graph.setdefault(source, {}).setdefault(target, []).append(
                dict(publisher=site, subscriber=dict(caller, topic=edge["target"]), kind=edge["kind"]))
    return graph


def analyze(manifest, policy, catalog, cache_dir=None, timeline=None, workers=1, *, store=None):
    if store is not None and (cache_dir is not None or workers != 1):
        raise ValueError(tr('Kasa tek işçi ve özel önbellek gerektirir'))
    erosion.validate(policy)
    repos = repositories(manifest, confined=store is not None)
    points = digital_twin.checkpoints(repos, timeline, ag.git)
    cache = Cache(cache_dir, workers, store)
    old, new = [Snapshot(repos, key, cache, policy) for key in ("ancestor", "head")]
    missing = {(name, kind) for name, cfg in repos.items() for kind in cfg["roots"]} - old.trees - new.trees
    if missing:
        raise ValueError(tr('Her iki sürümde de kaynak dizini eksik: {0}', sorted(missing)))
    if bool(old.api) != bool(new.api):
        from api_analysis import Inventory
        with tempfile.TemporaryDirectory() as tmp:
            (old if not old.api else new).api = Inventory(Path(tmp), Path("api"), policy)
    changes = {}
    for key, (_, base) in sorted(old.contracts.items()):
        if key in new.contracts:
            proposed = new.contracts[key][1]
            import schema_compat
            found = schema_compat.changes(base, proposed)
            if found:
                changes[key] = sorted({schema_compat.top_field(c["field"]) for c in found} - {"(root)", ""})
    primary = next(iter(changes.items()), ("", []))
    delta = erosion.compare_snapshots(old.inspect(*primary), new.inspect(*primary))

    def history():
        yield old
        for _, commits in points[1:-1]:
            pinned = {name: dict(cfg, release=commits[name]) for name, cfg in repos.items()}
            intermediate = Snapshot(pinned, "release", cache, policy)
            intermediate.inspect(*primary)
            yield intermediate
        yield new

    twin = digital_twin.build(points, history(), catalog)
    findings = []
    for key, fields in changes.items():
        path, proposed = new.contracts[key]
        ag.compare(old.contracts[key][1], proposed, None, None, path, findings,
                   scan_revision=lambda event, lost: new.scans if event == primary[0] else new.scan(event, lost))
    for key in sorted(old.contracts.keys() - new.contracts.keys()):
        pubs = [p for scan in old.scans for p in scan["publications"] if p["topic"] == key]
        readers = [dict(s, subscriptionLine=s["line"]) for scan in new.scans
                   for s in scan["subscriptions"] if s["topic"] == key]
        findings.append(dict(contract=key, path=old.contracts[key][0], rule=tr('Sözleşme silindi'),
                             change="deleted", risk="high", producers=pubs, consumers=readers))
    if old.api:
        from api_links import breaking
        findings.extend(breaking(old.api, new.api, new.scans))
    graph = downstream(new)
    for item in findings:
        direct = [e for e in item.get("impact", {}).get("edges", []) if e["publisher"]["topic"] == item["contract"]]
        item["impact"] = analyze_impact(item, graph)
        if item.get("protocol"):
            item["impact"]["edges"].extend(direct)
    metadata = [dict(id=name, **{key: cfg[key] for key in ("base", "head", "ancestor")})
                for name, cfg in repos.items()]
    owners = {s: dict(repository=name, local=local, team=catalog.get(s, {}).get("team"))
              for s, (name, local) in sorted(new.services.items())}
    cross = sum(bool(e.get("providerRepo") and e.get("consumerRepo") and
                     e["consumerRepo"] != e["providerRepo"]) for e in new.arch["edges"])
    report = dict(version=1, result="FAILED" if any(f.get("blocking", True) for f in findings) or delta["introduced"] else "PASSED",
                  architecture=delta, findings=findings, twin=twin, workspace=dict(repositories=metadata,
                  services=owners, crossRepositoryEdges=cross, cache=cache.stats))
    report["review"] = review_plan(findings, catalog)
    report["alerts"] = alert_plan(report, catalog)
    return report


def main(argv):
    parser = argparse.ArgumentParser(prog="archguard.py workspace")
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--architecture", required=True, type=Path)
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--json-out", required=True, type=Path)
    parser.add_argument("--cache-dir", type=Path, default=ROOT / ".ci-bin" / "workspace-cache")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=1,
                        help=tr('Eşzamanlı dil kökü tarama sayısı'))
    parser.add_argument("--timeline", type=Path, help=tr('Sıralı ara sürümleri içeren JSON dosyası'))
    parser.add_argument("--events-config", type=Path, help=tr('Go, Python ve TypeScript için olay SDK yapılandırması'))
    args = parser.parse_args(argv)
    try:
        if args.events_config:
            events_config.configure(events_config.load(args.events_config))
        policy = json.loads(args.architecture.read_bytes(), object_pairs_hook=ag.unique_keys)
        report = analyze(args.manifest, policy, load_catalog(args.catalog),
                         None if args.no_cache else args.cache_dir, args.timeline, args.workers)
        args.json_out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
        info = report["workspace"]
        print(tr('{0} depo · {1} depolar arası bağımlılık', len(info['repositories']), info['crossRepositoryEdges']))
        for version in report["twin"]["versions"]:
            h = version["health"]
            print(tr('{0} · uyum {1} · {2} uyumsuz bağlantı · döngüde {3} servis', version['label'], h['score'] if h['score'] is not None else '—', h['noncompliant'], h['cyclicServices']))
        for line in erosion.lines(report["architecture"]):
            print(line)
        for line in ag.review_lines(report["review"]):
            print(line)
        return int(report["result"] == "FAILED")
    except (ValueError, OSError) as exc:
        print(exc, file=sys.stderr)
        return 2
