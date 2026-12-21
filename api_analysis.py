"""Offline API inventory and compatibility analysis. No execution of application code."""
from i18n import tr
import ast
from collections import defaultdict
import os
from pathlib import Path
import re
import sys
import tempfile
from urllib.parse import urlsplit

from python_analysis import Scanner, arg, endpoint, literal, HTTP, IGNORED

LOCAL = Path(__file__).resolve().parent / ".ci-bin" / "api"
SUFFIXES = (".proto", ".graphql", ".gql", ".graphqls", ".py", ".yaml", ".yml", ".json")


def dependencies():
    sys.path.insert(0, str(LOCAL))
    try:
        import graphql
        import yaml
        from grpc_tools import protoc
        from google.protobuf import descriptor_pb2
        return graphql, yaml, protoc, descriptor_pb2
    except ImportError as exc:
        raise ValueError(tr('API ayrıştırıcıları gerekli. python tools/project.py api')) from exc
    finally:
        sys.path.remove(str(LOCAL))


class Clients(Scanner):
    """Reuse the Python scanner's alias and lexical scope handling."""
    def visit_Assign(self, node):
        super().visit_Assign(node)
        if isinstance(node.value, ast.Call):
            name = self.resolve(node.value.func)
            if isinstance(name, str) and re.fullmatch(r".+_pb2_grpc\.\w+Stub", name):
                for var in node.targets:
                    if isinstance(var, ast.Name):
                        self.names[var.id] = name

    def visit_Call(self, node):
        func = self.resolve(node.func)
        if isinstance(func, str):
            module, _, method = func.rpartition(".")
            if module in ("requests", "httpx") and method in HTTP:
                url = arg(node, int(method == "request"), "url")
                verb = literal(arg(node, 0, "method")) if method == "request" else method
                host = endpoint(url)
                path = (urlsplit(literal(url)).path or "/") if host else ""
                self.reference(node, "rest", host, verb=(verb or "").upper(), path=path)
            elif re.fullmatch(r".+_pb2_grpc\.\w+Stub", module):
                self.reference(node, "grpc", (module.split(".")[-2][:-9], module.split(".")[-1][:-4], method))
        self.generic_visit(node)


def protobuf(files, folder, ops):
    _, _, protoc, pb = dependencies()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "src"
        for name, data in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        out = Path(tmp) / "api.bin"
        builtin = Path(protoc.__file__).parent / "_proto"
        if protoc.main(["protoc", f"-I{root}", f"-I{builtin}", "--include_source_info",
                        f"--descriptor_set_out={out}", *sorted(files)]):
            raise ValueError(tr('Protobuf tanımı veya import yolu geçersiz'))
        docs = pb.FileDescriptorSet.FromString(out.read_bytes()).file
    messages, enums = {}, {}

    def types(parent, definitions, choices):
        for enum in choices:
            enums[parent + "." + enum.name] = {v.name: v.number for v in enum.value}
        for msg in definitions:
            name = parent + "." + msg.name
            messages[name] = msg
            types(name, msg.nested_type, msg.enum_type)

    for doc in docs:
        types("." + doc.package if doc.package else "", doc.message_type, doc.enum_type)
    for doc in docs:
        lines = {tuple(loc.path): loc.span[0] + 1 for loc in doc.source_code_info.location}
        for i, service in enumerate(doc.service):
            for j, rpc in enumerate(service.method):
                name = ".".join(filter(None, [doc.package, service.name])) + "/" + rpc.name
                site = dict(service=doc.name.split("/")[0], file=(folder / doc.name).as_posix(),
                            line=lines.get((6, i, 2, j), 1))
                signature = {"RPC": (rpc.input_type, rpc.output_type, rpc.client_streaming, rpc.server_streaming)}
                todo, seen = [rpc.input_type, rpc.output_type], set()
                while todo:
                    typ = todo.pop()
                    if typ in seen:
                        continue
                    seen.add(typ)
                    if typ in enums:
                        signature.update({typ + "." + k: v for k, v in enums[typ].items()})
                    if typ in messages:
                        msg = messages[typ]
                        for f in msg.field:
                            group = msg.oneof_decl[f.oneof_index].name if f.HasField("oneof_index") else None
                            signature[typ + "." + f.name] = (f.number, f.type, f.type_name, f.label, group)
                            if f.type_name:
                                todo.append(f.type_name)
                stub = (Path(doc.name).stem, service.name, rpc.name)
                ops["grpc", site["service"], name] = site, signature, stub


def load_spec(yaml, source):
    class Mapping(dict):
        pass

    class Loader(yaml.SafeLoader):
        def mapping(self, node):
            data = Mapping()
            data.line = node.start_mark.line + 1
            yield data
            for key, value in node.value:
                name = self.construct_object(key)
                if name in data:
                    raise ValueError(tr('Yinelenen OpenAPI anahtarı'))
                data[name] = self.construct_object(value)

    Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, Loader.mapping)
    return yaml.load(source, Loader=Loader)


def openapi(doc, site, ops):
    if not isinstance(doc, dict) or not str(doc.get("openapi", "")).startswith("3."):
        raise ValueError(tr('OpenAPI 3.x gerekli'))

    def resolve(value):
        seen = set()
        while "$ref" in value:
            ref = value["$ref"]
            if not ref.startswith("#/") or ref in seen:
                raise ValueError(tr('Yalnızca yerel OpenAPI başvuruları desteklenir'))
            seen.add(ref)
            value = doc
            for key in ref[2:].split("/"):
                value = value[key.replace("~1", "/").replace("~0", "~")]
        return value

    def schema(value, prefix, sig, required, stack=()):
        value = resolve(value)
        if id(value) in stack:
            return
        sig[prefix] = (value.get("type"), value.get("format"), value.get("nullable", False))
        if "items" in value:
            schema(value["items"], prefix + "[]", sig, required, stack + (id(value),))
        for key, prop in value.get("properties", {}).items():
            path = prefix + "." + key
            if key in value.get("required", []):
                required.add(path)
            schema(prop, path, sig, required, stack + (id(value),))

    for path, item in doc["paths"].items():
        if not path.startswith("/"):
            raise ValueError(tr('OpenAPI yolu geçersiz'))
        item = resolve(item)
        for verb, action in item.items():
            if verb not in {"get", "put", "post", "patch", "options", "delete", "head", "trace"}:
                continue
            key = ("rest", site["service"], verb.upper() + " " + path)
            if key in ops:
                raise ValueError(tr('Yinelenen REST işlemi'))
            sig, required = {}, set()
            for param in item.get("parameters", []) + action.get("parameters", []):
                param = resolve(param)
                label = param["in"] + "." + param["name"]
                if param.get("required") or param["in"] == "path":
                    required.add(label)
                schema(param.get("schema", {}), label, sig, required)
            body = resolve(action.get("requestBody", {}))
            if body.get("required"):
                required.add("body")
            for media, spec in body.get("content", {}).items():
                schema(spec.get("schema", {}), "body." + media, sig, required)
            for code, response in action["responses"].items():
                if not str(code).startswith("2"):
                    continue
                label = "response." + str(code)
                sig[label] = True
                for media, spec in resolve(response).get("content", {}).items():
                    schema(spec.get("schema", {}), label + "." + media, sig, required)
            ops[key] = dict(site, line=action.line), sig, required


class Inventory:
    def add_routes(self, scans):
        """Match framework routes when there is no OpenAPI definition for that operation."""
        for scan in scans:
            for route in scan.get("endpoints", []):
                op = route["method"] + " " + route["path"]
                key = ("rest", route["service"], op)
                self.ops.setdefault(key, (route, {}, set()))

    def __init__(self, root, prefix, policy):
        self.ops, self.schemas, self.queries, self.calls = {}, {}, [], []
        self.hosts = policy.get("hosts", {})
        self.graph = dict(publications=[], subscriptions=[], hits=[], references=[], endpoints=[])
        gql, yaml, _, _ = dependencies()
        protos, definitions = {}, defaultdict(list)
        if root.is_symlink() or not root.is_dir():
            raise ValueError(tr('API kökü normal bir dizin olmalı'))
        for base, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in IGNORED and d != "target"
                             and not (Path(base) / d).is_symlink())
            for file in sorted(files):
                path = Path(base) / file
                rel = path.relative_to(root)
                if path.is_symlink() or len(rel.parts) < 2 or path.suffix not in SUFFIXES:
                    continue
                service = rel.parts[0]
                site = dict(service=service, file=(prefix / rel).as_posix(), line=1)
                try:
                    if path.suffix == ".proto":
                        protos[rel.as_posix()] = path.read_bytes()
                    elif path.suffix == ".py":
                        graph = dict(references=[], subscriptions=[], publications=[], hits=[])
                        Clients(graph, site["file"], service, "", ()).visit(ast.parse(path.read_text(encoding="utf-8-sig")))
                        self.calls.extend(r for r in graph["references"] if r["kind"] in ("grpc", "rest"))
                    elif path.suffix in (".graphql", ".gql", ".graphqls"):
                        doc = gql.parse(gql.Source(path.read_text(encoding="utf-8-sig"), name=site["file"]))
                        for node in doc.definitions:
                            if isinstance(node, (gql.OperationDefinitionNode, gql.FragmentDefinitionNode)):
                                self.queries.append((site, node))
                            else:
                                definitions[service].append(node)
                    elif path.stem.lower().split(".")[-1] == "openapi":
                        openapi(load_spec(yaml, path.read_bytes()), site, self.ops)
                except (ValueError, SyntaxError, TypeError, KeyError, AttributeError, RecursionError,
                        gql.GraphQLError, yaml.YAMLError) as exc:
                    raise ValueError(tr('{0}: API tanımı okunamadı', site['file'])) from exc
        if protos:
            protobuf(protos, prefix, self.ops)
        for service, nodes in definitions.items():
            try:
                schema = gql.build_ast_schema(gql.DocumentNode(definitions=tuple(nodes)))
                gql.assert_valid_schema(schema)
            except (TypeError, gql.GraphQLError) as exc:
                raise ValueError(tr('{0}: GraphQL şeması geçersiz', service)) from exc
            self.schemas[service] = schema
            for typ in schema.type_map.values():
                if typ.name.startswith("__") or not gql.is_composite_type(typ):
                    continue
                for name, field in getattr(typ, "fields", {}).items():
                    loc = field.ast_node.loc
                    site = dict(service=service, file=loc.source.name, line=loc.start_token.line)
                    self.ops["graphql", service, typ.name + "." + name] = site, {}, None
        for (kind, owner, op), (site, _, _) in self.ops.items():
            if kind == "rest":
                verb, path = op.split(" ", 1)
                self.graph["endpoints"].append(dict(site, method=verb, path=path))
