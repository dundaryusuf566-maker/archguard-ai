"""Static Rust and Cargo evidence. Never invoke Cargo, build scripts or macros."""
from i18n import tr
import json
import os
from pathlib import Path
import posixpath
import sys

from csharp_analysis import child, field, host, text

LOCAL = Path(__file__).resolve().parent / ".ci-bin" / "rust"
VERBS = {"get", "post", "put", "delete", "patch", "head", "options", "trace"}
CLIENTS = {"reqwest::Client", "reqwest::blocking::Client"}
CONSUMERS = {"rdkafka::consumer::StreamConsumer", "rdkafka::consumer::BaseConsumer"}
PRODUCERS = {"rdkafka::producer::FutureProducer", "rdkafka::producer::BaseProducer",
             "rdkafka::producer::ThreadedProducer"}


def parser():
    sys.path.insert(0, str(LOCAL))
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_rust
        if sys.version_info >= (3, 11):
            import tomllib
        else:
            import tomli as tomllib
        return Parser(Language(tree_sitter_rust.language())), tomllib
    except (ImportError, TypeError, ValueError) as exc:
        raise ValueError(tr('Rust ayrıştırıcısı gerekli. python tools/project.py rust')) from exc
    finally:
        sys.path.remove(str(LOCAL))


def imports(node, prefix=""):
    if node.type == "scoped_use_list":
        yield from imports(field(node, "list"), prefix + text(field(node, "path")) + "::")
    elif node.type == "use_list":
        for item in node.named_children:
            yield from imports(item, prefix)
    elif node.type not in ("line_comment", "block_comment", "use_wildcard"):
        name = text(field(node, "path")) if node.type == "use_as_clause" else text(node)
        full = (prefix.rstrip(":") if name == "self" else prefix + name).lstrip(":")
        yield text(field(node, "alias")) or full.split("::")[-1], full


def unwrap(node):
    while node and node.type in ("reference_expression", "parenthesized_expression",
                                  "try_expression", "await_expression", "reference_type", "generic_type"):
        node = field(node, "value") or field(node, "type") or node.named_children[-1]
    return node


def args(node):
    group = field(node, "arguments")
    return [n for n in group.named_children if not n.type.endswith("comment")] if group else []


def calls(node):
    """Yield chained calls from the outside in, without visiting handler arguments."""
    node = unwrap(node)
    while node and node.type == "call_expression":
        fn = field(node, "function")
        if fn.type != "field_expression":
            yield None, text(fn), args(node)
            break
        obj = field(fn, "value")
        yield obj, text(field(fn, "field")), args(node)
        node = unwrap(obj)


class Source:
    def __init__(self, graph, service, path, event_id, fields):
        self.graph, self.service, self.path = graph, service, path
        self.event_id, self.fields = event_id, fields
        self.names, self.values, self.listeners = {}, {}, {}

    def emit(self, key, node, **data):
        self.graph[key].append(dict(service=self.service, file=str(self.path),
                                    line=node.start_point.row + 1, **data))

    def resolve(self, name):
        base, sep, rest = name.lstrip(":").partition("::")
        return self.names.get(base, base) + sep + rest

    def literal(self, node):
        node = unwrap(node)
        if not node:
            return ""
        if node.type == "raw_string_literal":
            return text(child(node, "string_content"))
        if node.type == "string_literal":
            try:
                return json.loads(text(node))
            except ValueError:
                return ""
        return self.values.get(text(node), ("", ""))[1] if node.type == "identifier" else ""

    def kind(self, node):
        node = unwrap(node)
        if not node:
            return ""
        if node.type == "identifier":
            return self.values.get(text(node), ("", ""))[0]
        for obj, name, _ in calls(node):
            if obj is None:
                base, _, method = self.resolve(name).rpartition("::")
                if method in ("new", "default", "builder"):
                    return base
        return ""

    def binding(self, node):
        key = text(field(node, "pattern") or field(node, "name"))
        value = field(node, "value")
        kind = self.resolve(text(unwrap(field(node, "type")))) or self.kind(value)
        listener = None
        for obj, name, items in calls(value):
            if name == "recv" and self.kind(obj) in CONSUMERS:
                listener = self.listeners.get(text(obj))
                kind = "message"
            if self.resolve(name) in ("serde_json::from_slice", "serde_json::from_str") and items:
                for origin, op, _ in calls(items[0]):
                    if op in ("payload", "payload_view") and self.kind(origin) == "message":
                        listener = self.listeners.get(text(origin))
                        kind = "payload"
        self.values[key] = kind, self.literal(value)
        self.listeners[key] = listener

    def routes(self, node, kind, path, handler):
        if not path.startswith("/"):
            return
        methods = []
        for receiver, verb, _ in calls(handler):
            if receiver is not None:
                methods.append(verb)
                continue
            module, _, verb = self.resolve(verb).rpartition("::")
            if (kind, module) not in {("axum::Router", "axum::routing"),
                                     ("actix_web::App", "actix_web::web")}:
                return
            for method in [verb, *reversed(methods)]:
                if method in VERBS:
                    self.emit("endpoints", node, method=method.upper(), path=path)

    def call(self, node):
        obj, name, items = next(calls(node))
        if not items:
            return
        kind = self.kind(obj)
        full = self.resolve(name)
        if ((obj is None and full in ("reqwest::get", "reqwest::blocking::get"))
                or (kind in CLIENTS and name in VERBS | {"request"})):
            self.emit("references", node, kind="http", language="rust",
                      target=host(self.literal(items[-1] if name == "request" else items[0])))
        elif name == "route" and len(items) == 2:
            self.routes(node, kind, self.literal(items[0]), items[1])
        elif name == "subscribe" and kind in CONSUMERS:
            array = unwrap(items[0])
            topics = [self.literal(n) for n in array.named_children
                      if not n.type.endswith("comment")] if array.type == "array_expression" else []
            for topic in filter(None, topics):
                self.emit("subscriptions", node, topic=topic)
            if array.type != "array_expression" or not all(topics):
                self.emit("unresolved", node, kind="event", role="subscribe", reason="dynamic-topic")
            self.listeners[text(obj)] = (node.start_point.row + 1 if topics == [self.event_id]
                                         and self.event_id else None)
        elif name in ("send", "send_result") and kind in PRODUCERS:
            for receiver, op, params in calls(items[0]):
                if receiver is None and params and self.resolve(op) in (
                        "rdkafka::producer::FutureRecord::to", "rdkafka::producer::BaseRecord::to"):
                    topic = self.literal(params[0])
                    if topic:
                        self.emit("publications", node, topic=topic)
                    else:
                        self.emit("unresolved", node, kind="event", role="publish", reason="dynamic-topic")

    def walk(self, node):
        scope = node.type in ("source_file", "declaration_list", "function_item", "block", "closure_expression")
        if scope:
            saved = self.names, self.values, self.listeners
            self.names, self.values, self.listeners = (m.copy() for m in saved)
            for item in node.named_children:
                if item.type == "use_declaration":
                    for alias, name in imports(field(item, "argument")):
                        self.names[alias] = name
                        self.emit("references", item, kind="import", target=name, language="rust")
                elif item.type == "const_item":
                    self.binding(item)
        if node.type == "attribute_item":
            attr = child(node, "attribute")
            if attr and args(attr):
                module, _, method = self.resolve(text(attr.named_children[0])).rpartition("::")
                path = self.literal(args(attr)[0])
                if module == "actix_web" and method in VERBS and path.startswith("/"):
                    self.emit("endpoints", node, method=method.upper(), path=path)
        elif node.type == "call_expression":
            self.call(node)
        elif node.type == "field_expression":
            obj, key = field(node, "value"), text(field(node, "field"))
            line = self.listeners.get(text(obj))
            if (line and self.kind(obj) == "payload" and key in self.fields
                    and not (node.parent.type == "assignment_expression" and field(node.parent, "left") == node)
                    and field(node.parent, "function") != node):
                deeper, outer = [], node  # event.address.city (Tur 6e)
                while outer.parent is not None and outer.parent.type == "field_expression" \
                        and field(outer.parent, "value") == outer and field(outer.parent.parent, "function") != outer.parent:
                    outer = outer.parent
                    deeper.append(text(field(outer, "field")))
                self.emit("hits", node, topic=self.event_id, field=".".join([key, *deeper]), subscriptionLine=line)
        for item in node.named_children:
            self.walk(item)
        if node.type in ("let_declaration", "parameter"):
            self.binding(node)
        elif node.type == "closure_parameters":
            for param in node.named_children:
                if param.type == "identifier":
                    self.values[text(param)] = ("", "")
                    self.listeners[text(param)] = None
        if scope:
            self.names, self.values, self.listeners = saved


def dependency_line(lines, name):
    """Locate a dependency already confirmed by the TOML decoder."""
    section = ""
    for number, line in enumerate(lines, 1):
        key = line.partition("#")[0].partition("=")[0].strip()
        if key.startswith("["):
            section = key.strip("[]").strip()
            if section == "dependencies." + name:
                return number
        elif section == "dependencies" and key.partition(".")[0].strip().strip("'\"") == name:
            return number
    return 1


def cargo(graph, manifests):
    for directory, (path, service, data) in manifests.items():
        owner = next((p for p in (directory, *directory.parents)
                      if p in manifests and "workspace" in manifests[p][2]), None)
        workspace = manifests[owner][2]["workspace"] if owner is not None else {}
        dependencies = data.get("dependencies", {})
        if not isinstance(dependencies, dict) or not isinstance(workspace, dict):
            raise ValueError(f"{path}: invalid Cargo table")
        shared = workspace.get("dependencies", {})
        if not isinstance(shared, dict):
            raise ValueError(f"{path}: invalid workspace dependencies")
        lines = path.read_text(encoding="utf-8-sig").splitlines()
        for name, spec in dependencies.items():
            base = directory
            if not isinstance(spec, dict):
                continue
            if spec.get("workspace") is True:
                base = owner
                spec = shared.get(name, {})
            if not isinstance(spec, dict) or not isinstance(spec.get("path"), str):
                continue
            if not spec["path"] or Path(spec["path"]).anchor:
                continue
            target = Path(posixpath.normpath((base / spec["path"]).as_posix()))
            provider = manifests.get(target)
            line = dependency_line(lines, name)
            graph["references"].append(dict(service=service, file=str(path), line=line, kind="cargo",
                language="rust", target=(target / "Cargo.toml").as_posix() if provider else "",
                provider=provider[1] if provider else ""))


def scan_rust(root, event_id="", fields=()):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError(tr('Rust kaynak dizini geçersiz'))
    rust, toml = parser()
    graph = {key: [] for key in ("publications", "subscriptions", "hits", "references", "endpoints", "unresolved", "unparsed")}
    manifests = {}
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d != "target" and not d.startswith(".")
                         and not (Path(folder) / d).is_symlink())
        for name in sorted(files):
            path = Path(folder) / name
            if path.is_symlink() or not path.is_file():
                continue
            relative = path.relative_to(root)
            service = relative.parts[0] if len(relative.parts) > 1 else root.name
            if name == "Cargo.toml":
                manifests[relative.parent] = path, service, toml.loads(path.read_text(encoding="utf-8-sig"))
            elif path.suffix == ".rs":
                tree = rust.parse(path.read_bytes())
                if tree.root_node.has_error:
                    error = tree.root_node
                    while any(child.has_error for child in error.children):
                        error = next(child for child in error.children if child.has_error)
                    graph["unparsed"].append(dict(service=service, file=str(path), line=error.start_point.row + 1,
                                                  reason="rust-syntax"))
                    continue
                Source(graph, service, path, event_id, fields).walk(tree.root_node)
    cargo(graph, manifests)
    return graph
