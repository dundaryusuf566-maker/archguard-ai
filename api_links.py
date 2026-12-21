"""Link only unique operation matches. Compare published APIs with the proposed snapshot."""
from i18n import tr
from collections import defaultdict
import re

from api_analysis import dependencies
from blast_radius import analyze_impact, event_graph


def route_match(template, path):
    parts = template.split("/")
    values = path.split("/")
    return len(parts) == len(values) and all(
        value == part or (value and re.fullmatch(r"\{[^{}]+\}", part))
        for part, value in zip(parts, values))


def graphql_calls(inv, schemas):
    gql, *_ = dependencies()
    for site, node in inv.queries:
        candidates = []
        for owner, schema in schemas.items():
            if isinstance(node, gql.OperationDefinitionNode):
                root = schema.get_root_type(node.operation)
                if not root:
                    continue
                names = [f.name.value for f in node.selection_set.selections if isinstance(f, gql.FieldNode)]
                if not names or not all(n in root.fields for n in names):
                    continue
            elif node.type_condition.name.value not in schema.type_map:
                continue
            candidates.append((owner, schema))
        if len(candidates) != 1:
            yield site, None
            continue
        owner, schema = candidates[0]
        info = gql.TypeInfo(schema)
        fields = []

        class Selections(gql.Visitor):
            def enter_field(self, field, *_):
                parent = info.get_parent_type()
                if parent and not field.name.value.startswith("__"):
                    fields.append((dict(site, line=field.loc.start_token.line),
                                   ("graphql", owner, parent.name + "." + field.name.value)))

        gql.visit(node, gql.TypeInfoVisitor(info, Selections()))
        yield from fields


def links(inv, contracts, publish=False):
    readers = defaultdict(list)

    def record(site, kind, key):
        loc = {k: site[k] for k in ("service", "file", "line", "repository") if k in site}
        if key in contracts.ops:
            if key[1] == site["service"]:
                return
            readers[key].append(loc)
        else:
            key = None
        if publish:
            inv.graph["references"].append(dict(loc, kind=kind, target=key[2] if key else "",
                                                 provider=key[1] if key else ""))

    for call in inv.calls:
        kind = call["kind"]
        matches = []
        for key, (_, _, meta) in contracts.ops.items():
            if key[0] != kind:
                continue
            if kind == "grpc":
                if meta == call["target"]:
                    matches.append(key)
            elif key[1] == inv.hosts.get(call["target"]):
                method, path = key[2].split(" ", 1)
                if method == call["verb"] and route_match(path, call["path"]):
                    matches.append(key)
        if kind == "rest" and len(matches) > 1:
            exact = [k for k in matches if k[2].split(" ", 1)[1] == call["path"]]
            matches = exact or matches
        record(call, kind, matches[0] if len(matches) == 1 else None)
    for site, key in graphql_calls(inv, contracts.schemas):
        record(site, "graphql", key)
    return readers


def differences(old, new):
    for key, (site, sig, required) in sorted(old.ops.items()):
        kind, service, name = key
        if kind == "graphql":
            continue
        if key not in new.ops:
            yield key, site, tr('İşlem kaldırıldı')
            continue
        _, current, needed = new.ops[key]
        for field, value in sorted(sig.items()):
            if field not in current:
                yield key, site, tr('{0} kaldırıldı', field)
            elif current[field] != value:
                yield key, site, tr('{0} tanımı değişti', field)
        if kind == "rest":
            for field in sorted(needed - required):
                if not field.startswith("response."):
                    yield key, site, tr('{0} artık zorunlu', field)
            for field in sorted(required - needed):
                if field.startswith("response.") and field in current:
                    yield key, site, tr('{0} yanıt garantisi kaldırıldı', field)
        else:
            for field in sorted(current.keys() - sig.keys()):
                if isinstance(current[field], tuple) and current[field][3] == 2:
                    yield key, site, tr('{0} artık zorunlu', field)
    gql, *_ = dependencies()
    for service, schema in old.schemas.items():
        keys = [k for k in old.ops if k[:2] == ("graphql", service)]
        if service not in new.schemas:
            for key in keys:
                yield key, old.ops[key][0], tr('GraphQL şeması kaldırıldı')
            continue
        for change in gql.find_breaking_changes(schema, new.schemas[service]):
            if change.description.startswith("Standard scalar "):
                continue
            key = next((k for k in keys if re.search(r"(?<![\w.])" + re.escape(k[2]) + r"(?!\w)", change.description)), None)
            if key:
                reason = tr('Alan kaldırıldı') if change.type == gql.BreakingChangeType.FIELD_REMOVED else change.description
                yield key, old.ops[key][0], reason
            else:
                typ = change.description.split()[0]
                node = schema.get_type(typ)
                loc = node.ast_node.loc if node and node.ast_node else None
                site = dict(service=service, file=loc.source.name, line=loc.start_token.line) if loc else old.ops[keys[0]][0]
                yield ("graphql", service, typ), site, change.description


def breaking(old, new, scans):
    readers = links(new, old)
    graph = event_graph([p for scan in scans for p in scan["publications"]],
                        [s for scan in scans for s in scan["subscriptions"]])
    for scan in scans:
        for ref in scan.get("references", []):
            if ref["kind"] not in ("grpc", "graphql", "rest") or not ref["target"]:
                continue
            origin = ref["provider"]
            caller = ref["service"]
            site = new.ops[ref["kind"], origin, ref["target"]][0]
            graph.setdefault(origin, {}).setdefault(caller, []).append({
                "publisher": dict(site, topic=ref["target"]), "subscriber": dict(ref, topic=ref["target"])})
    for key, site, reason in differences(old, new):
        kind, service, op = key
        contract = f"{kind} · {service} · {op}"
        publisher = dict(site, topic=contract)
        consumers = [dict(loc, topic=contract, subscriptionLine=loc["line"]) for loc in readers[key]]
        finding = dict(contract=contract, rule=tr('API uyumluluğu'), protocol=kind, field=op, change=reason,
                       path=site["file"], risk="high", producers=[publisher], consumers=consumers,
                       repair={"manual": tr('Önceki API tanımını koruyun veya yeni bir sürüm yayımlayıp istemcileri taşıyın.')})
        impact = analyze_impact(finding, graph)
        impact["edges"].extend({"publisher": publisher, "subscriber": caller} for caller in consumers)
        finding["impact"] = impact
        yield finding
