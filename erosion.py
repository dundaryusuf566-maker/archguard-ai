"""Directed service dependencies and shared database resources."""
from i18n import N_, percent, tr
from collections import Counter, defaultdict, deque
import re

import policy as policies
from blast_radius import event_graph
from graph_components import components


def validate(policy):
    """Accept a legacy policy or a versioned ``archguard.policy/v1`` document."""
    if policies.is_versioned(policy):
        policies.validate_document(policy)
    else:
        validate_engine(policy)


def validate_engine(policy):
    if (not isinstance(policy, dict)
            or set(policy) - {"modules", "hosts"} != {"layers", "allows", "forbidden"}):
        raise ValueError(tr('Mimari politika alanları geçersiz'))
    layers, allows, forbidden = policy["layers"], policy["allows"], policy["forbidden"]
    if (not isinstance(layers, dict) or not layers or not isinstance(allows, dict)
            or not isinstance(forbidden, list)
            or any(not name.strip() or not isinstance(layer, str) or layer not in allows
                   for name, layer in layers.items())
            or any(not layer.strip() or not isinstance(targets, list)
                   or any(not isinstance(t, str) or t not in allows for t in targets)
                   for layer, targets in allows.items())
            or any(not isinstance(pair, list) or len(pair) != 2 or pair[0] == pair[1]
                   or any(not isinstance(s, str) or s not in layers for s in pair)
                   for pair in forbidden)):
        raise ValueError(tr('Katman veya yasaklı bağımlılık tanımı geçersiz'))
    for key in ("modules", "hosts"):
        mapping = policy.get(key, {})
        if not isinstance(mapping, dict) or any(
                not name or name != name.strip() or name.endswith("/") or
                (key == "hosts" and ("/" in name or name != name.lower() or "@" in name)) or
                not isinstance(service, str) or service not in layers for name, service in mapping.items()):
            raise ValueError(tr('Geçersiz servis eşlemesi: {0}', key))


def resolve(scans, policy, sites):
    resources = defaultdict(lambda: defaultdict(list))
    unresolved = []
    modules = sorted(policy.get("modules", {}), key=len, reverse=True)
    for scan in scans:
        for ref in scan.get("references", []):
            if test_code(ref.get("file", "")):
                continue
            kind, consumer, target = ref["kind"], ref["service"], ref["target"]
            location = {k: ref[k] for k in ("service", "file", "line", "repository") if k in ref}
            if not target:
                unresolved.append(dict(location, kind=kind))
                continue
            if kind == "database":
                resources[target][consumer].append(location)
                continue
            if kind == "http":
                # A provider set by config_links comes from a discovery name found in configuration.
                provider = ref.get("provider") or policy.get("hosts", {}).get(target)
                if not provider and ref.get("discovery") and target in policy["layers"]:
                    provider = target
                if not provider:
                    unresolved.append(dict(location, kind=kind))
                    continue
            elif kind in ("project", "cargo", "grpc", "graphql", "rest", "config"):
                provider = ref["provider"]
            elif kind == "import":
                provider = ref.get("provider")
                if not provider:
                    separator = {"rust": "::", "python": ".", "java": ".", "csharp": "."}.get(ref.get("language"), "/")
                    # A from-import may name a mapped submodule or an ordinary symbol.
                    # Only treat explicitly catalogued submodules as separate targets.
                    if separator == "." and ref.get("members"):
                        members = {target + "." + member for member in ref["members"]}
                        mapped = members.intersection(policy.get("modules", {}))
                        for child in sorted(mapped):
                            service = policy["modules"][child]
                            if service != consumer:
                                sites[consumer, service, kind, child].append({"caller": location})
                        if mapped == members:
                            continue
                    module = next((m for m in modules if target == m or target.startswith(m + separator)), None)
                    provider = policy["modules"][module] if module else ref.get("namespaceOwner")
                    if not provider:
                        continue  # External packages are not services.
            else:
                continue
            if consumer != provider:
                hit = {"caller": location}
                if isinstance(ref.get("config"), dict):  # the configuration line that made the link (config_links)
                    hit["config"] = {k: ref["config"][k] for k in ("file", "line") if k in ref["config"]}
                sites[consumer, provider, kind, target].append(hit)
    databases = [{"resource": name, "services": sorted(users),
                  "evidence": [s for service in sorted(users) for s in users[service]]}
                 for name, users in sorted(resources.items())]
    return databases, unresolved


def cycle_path(adjacency, source, target):
    # A return path is a concrete witness, even in overlapping cycles.
    previous = {target: None}
    queue = deque([target])
    while queue:
        current = queue.popleft()
        if current == source:
            path = []
            while current is not None:
                path.append(current)
                current = previous[current]
            return [source] + path[::-1]
        for neighbor in sorted(adjacency.get(current, ())):
            if neighbor not in previous:
                previous[neighbor] = current
                queue.append(neighbor)


def inspect(scans, policy):
    validate(policy)
    document = policy if policies.is_versioned(policy) else None
    if document is not None:
        policy = policies.to_engine(document)
    result = _inspect(scans, policy)
    if document is not None:
        meta = policies.annotations(document)
        for violation in result["violations"]:
            key = ("forbidden", violation["consumer"], violation["provider"])
            violation.update(meta[key] if violation["rule"] == "forbidden" else meta[violation["rule"]])
        result["policy"] = policies.stamp(document)
        policies.apply_exceptions(document, result)
    return result


TEST_DIRS = {"test", "tests", "__tests__", "testdata", "e2e", "spec", "specs", "integration-tests", "integrationtests"}
TEST_FILE = re.compile(r"(?:_test\.go|\.(?:test|spec)\.[cm]?[jt]sx?|^test_.*\.py|_test\.py|(?:Test|Tests|IT)\.(?:java|kt|cs))$")


def test_code(path):
    """A file of a test suite (src/test/..., tests/, *_test.go, *.spec.ts, test_*.py, *Tests.cs): a topic it
    publishes or a service it calls is a fixture, not a link between deployed services (Tur 6b)."""
    parts = str(path).replace("\\", "/").split("/")
    return bool(set(p.lower() for p in parts[:-1]) & TEST_DIRS) or bool(TEST_FILE.search(parts[-1]))


def _inspect(scans, policy):
    publishers = [p for scan in scans for p in scan["publications"] if not test_code(p.get("file", ""))]
    listeners = [s for scan in scans for s in scan["subscriptions"] if not test_code(s.get("file", ""))]
    graph = event_graph(publishers, listeners)
    adjacency = defaultdict(set)
    sites = defaultdict(list)
    for provider, subscribers in graph.items():
        for consumer, edges in subscribers.items():
            for edge in edges:
                sites[consumer, provider, "event", edge["publisher"]["topic"]].append(edge)
    databases, unresolved = resolve(scans, policy, sites)
    unparsed = [{k: site[k] for k in ("service", "file", "line", "repository", "reason") if k in site}
                for scan in scans for site in scan.get("unparsed", [])]
    for scan in scans:
        for site in scan.get("unresolved", []):
            location = {k: site[k] for k in ("service", "file", "line", "repository") if k in site}
            item = dict(location, kind=site.get("kind", "event"), role=site.get("role"),
                        reason=site.get("reason", "dynamic-topic"))
            if site.get("target"):  # the variable or expression that could not be resolved (Tur 6b)
                item["target"] = str(site["target"])[:120]
            unresolved.append(item)
    for consumer, provider, _, _ in sites:
        adjacency[consumer].add(provider)
    component, _ = components(adjacency)
    cyclic = {s: {v for v in targets if component[s] == component[v]}
              for s, targets in adjacency.items()}
    layers = policy["layers"]
    denied = {tuple(pair) for pair in policy["forbidden"]}
    violations = []
    bad = 0
    paths = {}
    edges = []
    for (consumer, provider, kind, topic), evidence in sorted(sites.items()):
        pair = consumer, provider
        if pair not in paths:
            paths[pair] = cycle_path(cyclic, *pair) if component[consumer] == component[provider] else None
        rules = []
        if consumer not in layers or provider not in layers:
            rules.append("unmapped")
        elif layers[provider] not in policy["allows"][layers[consumer]]:
            rules.append("layer")
        if pair in denied:
            rules.append("forbidden")
        if paths[pair]:
            rules.append("cycle")
        if rules:
            bad += 1
        edges.append(dict(consumer=consumer, provider=provider, kind=kind, target=topic,
                          evidence=evidence, rules=rules))
        for rule in rules:
            violations.append(dict(rule=rule, consumer=consumer, provider=provider, topic=topic, kind=kind,
                                   layers=[layers.get(consumer), layers.get(provider)], evidence=evidence,
                                   path=paths[pair] if rule == "cycle" else list(pair)))
    topics = {p["topic"] for p in publishers}
    unpublished = sorted({s["topic"] for s in listeners} - topics)
    score = round(100 * (len(sites) - bad) / len(sites), 2) if sites else None
    return {"dependencies": len(sites), "noncompliant": bad, "score": score,
            "compliance": compliance(score, bad, unresolved + unparsed, unpublished),
            "coverage": coverage(sites, unresolved, unpublished, unparsed),
            "unparsed": unparsed,
            "unresolvedTopics": unpublished,
            "edges": edges, "databases": databases, "unresolvedReferences": unresolved,
            "endpoints": [site for scan in scans for site in scan.get("endpoints", [])],
            "violations": violations}


def coverage(sites, unresolved, unpublished, unparsed=()):
    """Share of link candidates that resolved to a known provider. The denominator is explicit.
    Files that could not be parsed contribute no candidates, so they are counted separately."""
    resolved = sum(len(evidence) for evidence in sites.values())
    total = resolved + len(unresolved)
    return {"resolved": resolved, "unresolved": len(unresolved), "candidates": total,
            "ratio": round(100 * resolved / total, 2) if total else None,
            "denominator": tr("kanıtı bulunan bağlantı adayları (çözümlenen + çözümlenemeyen)"),
            "unresolvedByKind": dict(sorted(Counter(item["kind"] for item in unresolved).items())),
            "servicesWithGaps": sorted({item["service"] for item in unresolved if item.get("service")}),
            "unpublishedTopics": len(unpublished), "unparsedFiles": len(unparsed),
            "servicesWithUnparsedFiles": sorted({item["service"] for item in unparsed if item.get("service")})}


def compliance(score, bad, unresolved, unpublished):
    """Full compliance is only claimed when every candidate resolved and was compliant."""
    if score is None:
        return "unmeasured"
    if bad:
        return "violations"
    return "partial" if unresolved or unpublished else "full"


COMPLIANCE = {"full": N_("tam uyum"), "partial": N_("kısmi kapsam, tam uyum doğrulanamadı"),
              "violations": N_("ihlal var"), "unmeasured": N_("ölçülemedi")}


def compare_snapshots(before, after):
    def keyed(snapshot):
        return {(v["rule"], v["consumer"], v["provider"], v["kind"], v["topic"]): v
                for v in snapshot["violations"]}
    old, new = keyed(before), keyed(after)
    def shared(snapshot):
        return {(db["resource"], service) for db in snapshot["databases"] if len(db["services"]) > 1
                for service in db["services"]}
    previous, current = shared(before), shared(after)
    return {"before": before, "after": after,
            "addedSharing": sorted(current - previous), "removedSharing": sorted(previous - current),
            "introduced": [new[k] for k in sorted(new.keys() - old.keys())],
            "resolved": [old[k] for k in sorted(old.keys() - new.keys())],
            "existing": len(old.keys() & new.keys())}


LABELS = {"layer": N_("Katman ihlali"), "forbidden": N_("Yasaklı bağımlılık"),
          "cycle": N_("Döngü"), "unmapped": N_("Tanımsız servis")}


def lines(result):
    def score(snapshot):
        return tr("ölçülemedi") if snapshot["score"] is None else f"{snapshot['score']:g}/100"
    after = result["after"]
    def scope(snapshot):
        cov = snapshot.get("coverage")
        if not cov:
            return ""
        ratio = tr("ölçülemedi") if cov["ratio"] is None else percent(f"{cov['ratio']:g}")
        state = tr(COMPLIANCE[snapshot["compliance"]])
        if snapshot["compliance"] == "partial":
            reasons = [tr("{0} çözümlenemeyen bağlantı", cov["unresolved"])] if cov["unresolved"] else []
            if cov["unpublishedTopics"]:
                reasons.append(tr('{0} yayıncısı bulunamayan konu', cov['unpublishedTopics']))
            if cov.get("unparsedFiles"):
                reasons.append(tr('{0} ayrıştırılamayan dosya', cov['unparsedFiles']))
            state = tr("tam uyum doğrulanamadı ({0})", ", ".join(reasons))
        return tr(" · kapsam {0} ({1}/{2}) · {3}", ratio, cov["resolved"], cov["candidates"], state)
    if "before" in result:
        yield tr("Mimari uyum · {0} -> {1}{2}", score(result["before"]), score(after), scope(after))
        yield (tr('Yeni {0} · Mevcut {1} · Çözülen {2}', len(result['introduced']), result['existing'], len(result['resolved'])))
    else:
        yield tr("Mimari uyum · {0}{1}", score(after), scope(after))
    if "policy" in after:
        stamp = after["policy"]
        version = tr(" · sürüm {0}", stamp["version"]) if "version" in stamp else ""
        yield tr('Politika · {0}{1} · {2}', stamp['id'], version, stamp['digest'][:19])
    yield (tr('Bağımlılık {0} · Uyumsuz {1} · Yayımcısı bulunamayan konu {2}', after['dependencies'], after['noncompliant'], len(after['unresolvedTopics'])))
    for item in after.get("waived", []):
        exception = item["exception"]
        yield (tr('İstisna · {0} · {1} · {2} -> {3} · sahip {4} · bitiş {5}', exception['id'], item.get('ruleId', item['rule']), item['consumer'], item['provider'], exception['owner'], exception['expires']))
    for identifier in after.get("expiredExceptions", []):
        yield tr('Süresi dolmuş istisna · {0} artık uygulanmıyor', identifier)
    shared = [db for db in after["databases"] if len(db["services"]) > 1]
    yield (tr('Ortak PostgreSQL {0} · Çözümlenemeyen başvuru {1}', len(shared), len(after['unresolvedReferences'])))
    for db in shared:
        yield tr("Ortak veritabanı · {0}", ", ".join(db["services"]))
    for item in result.get("introduced", after["violations"]):
        edge = item["evidence"][0]
        hit = edge.get("caller") or edge["subscriber"]
        rule = f" · {item['ruleId']} [{item['severity']}]" if "ruleId" in item else ""
        yield (f"{tr(LABELS[item['rule']])}{rule} · {' -> '.join(item['path'])} · {item['kind']} · {item['topic']} · "
               f"{hit['file']}:{hit['line']}")
    for item in after.get("coverage", {}).get("criticalGaps", []):
        yield (tr('Kritik serviste çözümlenemeyen bağlantı · {0} · {1} · {2}:{3}', item['service'], item['kind'], item.get('file', '?'), item.get('line', '?')))
