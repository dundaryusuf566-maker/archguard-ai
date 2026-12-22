"""C# syntax analysis using Tree-sitter. No MSBuild, project loading or user code execution."""
from i18n import tr
from collections import defaultdict
from dataclasses import dataclass
import json
import os
from pathlib import Path
import posixpath
import sys
from urllib.parse import urlsplit
from xml.parsers import expat

LOCAL = Path(__file__).resolve().parent / ".ci-bin/csharp"
IGNORED = {"bin", "obj", ".git", ".vs", ".ci-bin", "node_modules"}
HTTP = {"GetAsync", "SendAsync", "GetStringAsync", "GetStreamAsync", "GetByteArrayAsync", "GetFromJsonAsync",
        "PostAsync", "PostAsJsonAsync", "PutAsync", "PutAsJsonAsync", "DeleteAsync", "PatchAsync"}
VERBS = {"Get", "Post", "Put", "Patch", "Delete", "Head", "Options"}
TYPES = {"class_declaration", "record_declaration", "interface_declaration", "struct_declaration"}
SDK = {"System.Net.Http": {"HttpClient"}, "RabbitMQ.Client": {"IModel", "IChannel"},
       "MassTransit": {"IBus", "IBusControl", "IPublishEndpoint", "ConsumeContext", "IConsumer"},
       "Microsoft.AspNetCore.Builder": {"WebApplication", "WebApplicationBuilder"}}


def parser():
    sys.path.insert(0, str(LOCAL))
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_c_sharp
        return Parser(Language(tree_sitter_c_sharp.language()))
    except (ImportError, TypeError, ValueError) as exc:
        raise ValueError(tr('C# ayrıştırıcısı gerekli. python tools/project.py csharp')) from exc
    finally:
        sys.path.remove(str(LOCAL))


def text(node):
    return node.text.decode("utf8") if node is not None else ""


def field(node, key):
    return node.child_by_field_name(key) if node is not None else None


def children(node, kind):
    return [c for c in node.named_children if c.type == kind] if node is not None else []


def child(node, kind):
    return next(iter(children(node, kind)), None)


def parts(node):
    """Split a generic name into a qualified type and its first type argument."""
    if node is None:
        return "", ""
    raw = text(node).replace("global::", "").rstrip("?")
    generic = field(node, "name") if node.type == "qualified_name" else node
    args = child(generic, "type_argument_list")
    return raw.split("<")[0], text(args.named_children[0]) if args and args.named_children else ""


def arguments(node):
    return children(field(node, "arguments"), "argument")


def arg(node, index, key):
    args = arguments(node)
    matched = next((a for a in args if text(field(a, "name")) == key), None)
    if matched is None and index < len(args) and not field(args[index], "name"):
        matched = args[index]
    return matched.named_children[-1] if matched and matched.named_children else None


def literal(node):
    if node is None:
        return None
    if node.type == "verbatim_string_literal":
        return text(node)[2:-1].replace('""', '"')
    if node.type == "string_literal":
        try:
            return json.loads(text(node))
        except ValueError:
            pass
    return None


def host(value):
    try:
        url = urlsplit(value or "")
        if url.scheme not in {"https", "http"} or not url.hostname or "\\" in url.netloc:
            return ""
        name = url.hostname
        if ":" in name:
            name = "[" + name + "]"
        return name if url.port in (None, 443 if url.scheme == "https" else 80) else f"{name}:{url.port}"
    except ValueError:
        return ""


def attributes(node):
    for group in children(node, "attribute_list"):
        for attr in children(group, "attribute"):
            name = text(field(attr, "name")).removesuffix("Attribute")
            args = children(child(attr, "attribute_argument_list"), "attribute_argument")
            value = literal(args[0].named_children[-1]) if args else ""
            yield name, value, attr


def route(prefix, suffix, controller, action, *, grouped=False):
    if prefix is None or suffix is None:
        return None
    if not grouped and suffix.startswith(("/", "~/")):
        prefix = ""
    path = "/".join(p.strip("~/") for p in (prefix, suffix) if p.strip("~/"))
    if any(c in path for c in ("?", "#", "@", "://")):
        return None
    return "/" + path.replace("[controller]", controller).replace("[action]", action)


@dataclass(frozen=True)
class Binding:
    kind: str = ""
    value: str = ""


def declared_types(node, prefix=""):
    """Index top-level message types without evaluating the referenced assemblies."""
    for entry in node.named_children:
        name = text(field(entry, "name"))
        qualified = ".".join(filter(None, (prefix, name)))
        if entry.type == "file_scoped_namespace_declaration":
            prefix = qualified
        elif entry.type == "namespace_declaration":
            yield from declared_types(field(entry, "body"), qualified)
        elif entry.type in TYPES:
            yield qualified


class Scanner:
    def __init__(self, graph, file, service, topics, event_id, fields, namespaces, rabbit, declared):
        self.graph = graph
        self.file = str(file)
        self.service = service
        self.topics = topics
        self.event_id = event_id
        self.fields = set(fields)
        self.namespaces = namespaces
        self.rabbit = rabbit
        self.declared = declared
        self.consumers = set()
        self.namespace = ""
        self.usings = set()
        self.aliases = {}
        self.bindings = {}
        self.members = {}
        self.controller = None
        self.listener = None

    def site(self, node):
        return dict(service=self.service, file=self.file, line=node.start_point.row + 1)

    def sdk(self, raw):
        raw = self.aliases.get(raw, raw)
        for namespace, types in SDK.items():
            simple = raw.rsplit(".", 1)[-1]
            if simple in types and (raw == namespace + "." + simple or
                                    (namespace in self.usings and raw == simple)):
                return simple
        return ""

    def topic(self, name):
        name = self.aliases.get(name, name).replace("global::", "")
        if "." in name:
            return self.topics.get(name, "masstransit:" + name)
        local = self.namespace + "." + name if self.namespace else name
        candidates = {ns + "." + name for ns in self.usings} | {local}
        matches = candidates.intersection(self.topics) | candidates.intersection(self.declared)
        if len(matches) > 1:
            return None
        if matches:
            msg = next(iter(matches))
            return self.topics.get(msg, "masstransit:" + msg)
        return "masstransit:" + local

    def value(self, node):
        if node is None:
            return None
        if node.type == "identifier":
            binding = self.bindings.get(text(node))
            return binding.value if binding and binding.kind == "constant" else None
        return literal(node)

    def ref(self, node, kind, target):
        self.graph["references"].append(dict(self.site(node), language="csharp", kind=kind, target=target))

    def publish(self, node, topic):
        if topic:
            self.graph["publications"].append(dict(self.site(node), topic=topic))
        else:
            self.unresolved(node, "publish")

    def unresolved(self, node, role):
        self.graph["unresolved"].append(dict(self.site(node), kind="event", role=role, reason="dynamic-topic"))

    def lookup(self, node):
        if node is None:
            return Binding()
        if node.type == "identifier":
            return self.bindings.get(text(node), Binding())
        if node.type == "member_access_expression":
            name = text(field(node, "name"))
            if text(node).startswith("this.") and text(node).count(".") == 1:
                return self.members.get(name, Binding())
            owner = self.lookup(field(node, "expression"))
            if owner.kind == "context" and name == "Message":
                return Binding("payload", owner.value)
        if node.type == "object_creation_expression":
            name, _ = parts(field(node, "type"))
            if name in ("HttpRequestMessage", "System.Net.Http.HttpRequestMessage"):
                return Binding("request", host(self.value(arg(node, 1, "requestUri"))))
            return Binding(self.sdk(name) or "instance", name)
        if node.type == "invocation_expression":
            func = field(node, "function")
            name = text(field(func, "name"))
            receiver = field(func, "expression")
            if self.sdk(text(receiver)) == "WebApplication":
                if name == "CreateBuilder":
                    return Binding("WebApplicationBuilder")
                if name == "Create":
                    return Binding("WebApplication")
            root = self.lookup(receiver)
            if root.kind == "WebApplicationBuilder" and name == "Build":
                return Binding("WebApplication")
            if root.kind in ("WebApplication", "group") and name == "MapGroup":
                path = route(root.value, self.value(arg(node, 0, "prefix")), "", "", grouped=True)
                if path:
                    return Binding("group", path)
        return Binding()

    def declare(self, node):
        declared, _ = parts(field(node, "type"))
        for v in children(node, "variable_declarator"):
            name = text(field(v, "name"))
            init = v.named_children[-1] if len(v.named_children) > 1 else None
            binding = self.lookup(init)
            if self.sdk(declared):
                binding = Binding(self.sdk(declared))
            if any(text(mod) == "const" for mod in children(node.parent, "modifier")):
                value = self.value(init)
                if value is not None:
                    binding = Binding("constant", value)
            self.bindings[name] = binding

    def parameters(self, node):
        for param in children(child(node, "parameter_list"), "parameter"):
            name, _ = parts(field(param, "type"))
            self.bindings[text(field(param, "name"))] = Binding(self.sdk(name))

    def mvc(self, name):
        prefix = "Microsoft.AspNetCore.Mvc"
        if name.startswith(prefix + "."):
            return name[len(prefix)+1:]
        return name if prefix in self.usings else ""

    def enter_class(self, node):
        self.parameters(node)
        body = field(node, "body")
        for decl in children(body, "field_declaration"):
            self.declare(child(decl, "variable_declaration"))
        self.members = self.bindings.copy()
        name = text(field(node, "name"))
        bases = child(node, "base_list")
        self.consumers = set()
        for base in bases.named_children if bases else []:
            kind, msg = parts(base)
            if self.sdk(kind) == "IConsumer" and msg:
                self.consumers.add(msg)
        attrs = [(self.mvc(key), val) for key, val, _ in attributes(node)]
        self.controller = None
        if name.endswith("Controller") or any(k == "ApiController" for k, _ in attrs):
            self.controller = (name.removesuffix("Controller"),
                               next((v for k, v in attrs if k == "Route"), ""))

    def enter_method(self, node):
        self.parameters(node)
        action = text(field(node, "name"))
        self.listener = None
        if action == "Consume":
            for param in children(child(node, "parameter_list"), "parameter"):
                kind, msg = parts(field(param, "type"))
                if self.sdk(kind) != "ConsumeContext" or msg not in self.consumers:
                    continue
                topic = self.topic(msg)
                if topic:
                    self.listener = dict(self.site(node), topic=topic)
                    self.graph["subscriptions"].append(self.listener)
                    self.bindings[text(field(param, "name"))] = Binding("context", topic)
        if self.controller:
            controller, prefix = self.controller
            attrs = [(self.mvc(key), val, attr) for key, val, attr in attributes(node)]
            suffix = next((v for k, v, _ in attrs if k == "Route"), "")
            for key, val, attr in attrs:
                if key.startswith("Http") and key[4:] in VERBS:
                    path = route(prefix, suffix if val == "" else val, controller, action)
                    if path:
                        self.graph["endpoints"].append(dict(self.site(attr), method=key[4:].upper(), path=path))

    def call(self, node):
        func = field(node, "function")
        if func is None or func.type != "member_access_expression":
            return
        name, generic = parts(field(func, "name"))
        owner = self.lookup(field(func, "expression"))
        if owner.kind == "HttpClient" and name in HTTP:
            if name == "SendAsync":
                request = self.lookup(arg(node, 0, "request"))
                self.ref(node, "http", request.value if request.kind == "request" else "")
                return
            url = arg(node, 0, "requestUri")
            if url and url.type == "object_creation_expression":
                url = arg(url, 0, "uriString")
            self.ref(node, "http", host(self.value(url)))
        elif owner.kind in {"WebApplication", "group"} and name.startswith("Map") and name[3:] in VERBS:
            path = route(owner.value, self.value(arg(node, 0, "pattern")), "", "", grouped=True)
            if path:
                self.graph["endpoints"].append(dict(self.site(node), method=name[3:].upper(), path=path))
        elif owner.kind in {"context", "IPublishEndpoint", "IBus", "IBusControl", "ConsumeContext"} and name == "Publish":
            payload = self.lookup(arg(node, 0, "message"))
            msg = generic or (payload.value if payload.kind == "instance" else "")
            self.publish(node, self.topic(msg) if msg else "")
        elif owner.kind in {"IChannel", "IModel"}:
            method = name.removesuffix("Async")
            if method == "BasicPublish":
                exchange = self.value(arg(node, 0, "exchange"))
                key = self.value(arg(node, 1, "routingKey"))
                self.publish(node, rabbit_topic(exchange, key) if exchange is not None and key is not None else "")
            elif method == "BasicConsume":
                queue = self.value(arg(node, 0, "queue"))
                if queue:
                    self.rabbit["listeners"].append((self.site(node), queue))
                else:
                    self.unresolved(node, "subscribe")
            elif method == "QueueBind":
                queue = self.value(arg(node, 0, "queue"))
                exchange = self.value(arg(node, 1, "exchange"))
                key = self.value(arg(node, 2, "routingKey"))
                if queue and exchange and key is not None and not {"*", "#"}.intersection(key.split(".")):
                    self.rabbit["bindings"][queue].add(rabbit_topic(exchange, key))

    def read(self, node):
        if not self.listener or self.listener["topic"] != self.event_id:
            return
        if self.lookup(field(node, "expression")).kind != "payload":
            return
        if node.parent.type == "assignment_expression" and node == field(node.parent, "left"):
            return
        name = text(field(node, "name"))
        deeper, outer = [], node  # event.Address.City (Tur 6e)
        while outer.parent is not None and outer.parent.type in ("member_access_expression", "conditional_access_expression") \
                and field(outer.parent, "expression") == outer:
            outer = outer.parent
            deeper.append(text(field(outer, "name")))
        for key in self.fields:
            if name in (key, key[:1].upper() + key[1:]):
                self.graph["hits"].append({**self.site(node), "topic": self.event_id,
                                           "field": ".".join([key, *(d[:1].lower() + d[1:] for d in deeper if d)]),
                                           "subscriptionLine": self.listener["line"]})

    def walk(self, node):
        kind = node.type
        if kind == "using_directive":
            value = text(node.named_children[-1]).replace("global::", "")
            alias = text(field(node, "name"))
            if alias:
                self.aliases[alias] = value
            else:
                self.usings.add(value)
            self.ref(node, "import", value)
            return
        if kind == "file_scoped_namespace_declaration":
            self.namespace = text(field(node, "name"))
            self.namespaces[self.namespace].add(self.service)
            return
        scoped = kind in TYPES or kind in {"namespace_declaration", "method_declaration",
            "constructor_declaration", "lambda_expression", "local_function_statement", "block"}
        if scoped:
            saved = self.__dict__.copy()
            self.bindings = self.bindings.copy()
            if kind == "namespace_declaration":
                self.usings, self.aliases = self.usings.copy(), self.aliases.copy()
                self.namespace = ".".join(filter(None, [self.namespace, text(field(node, "name"))]))
                self.namespaces[self.namespace].add(self.service)
            elif kind in TYPES:
                self.enter_class(node)
            elif kind == "method_declaration":
                self.enter_method(node)
            elif kind != "block":
                self.parameters(node)
        if kind == "variable_declaration":
            self.declare(node)
        elif kind == "invocation_expression":
            self.call(node)
        elif kind == "member_access_expression":
            self.read(node)
        for nested in node.named_children:
            self.walk(nested)
        if scoped:
            self.__dict__.update(saved)


def rabbit_topic(exchange, key):
    # Preserve both dimensions. An empty exchange routes directly to a queue.
    return "rabbitmq:" + json.dumps([exchange, key], ensure_ascii=False, separators=(",", ":"))


def project_references(file, root, projects, graph, implicit):
    relative = file.relative_to(root)
    service = relative.parts[0]
    xml = expat.ParserCreate(namespace_separator="}")
    state = {"web": False, "implicit": False, "reading": False}

    def start(tag, attrs):
        tag = tag.split("}")[-1]
        if tag == "Project":
            state["web"] = attrs.get("Sdk") == "Microsoft.NET.Sdk.Web"
        state["reading"] = tag == "ImplicitUsings"
        if tag != "ProjectReference" or "Include" not in attrs:
            return
        include = attrs["Include"].replace("\\", "/")
        target = posixpath.normpath(posixpath.join(relative.parent.as_posix(), include))
        provider = projects.get(target)
        graph["references"].append(dict(kind="project", service=service, language="csharp",
                                        target=target if provider else "", provider=provider,
                                        file=str(file), line=xml.CurrentLineNumber))

    def chars(data):
        if state["reading"] and data.strip().lower() in ("enable", "true"):
            state["implicit"] = True

    def reject(*args):
        raise ValueError(tr('{0}: XML DTD desteklenmiyor', file))

    xml.StartDoctypeDeclHandler = reject
    xml.StartElementHandler = start
    xml.EndElementHandler = lambda tag: state.update(reading=False)
    xml.CharacterDataHandler = chars
    try:
        xml.Parse(file.read_bytes(), True)
    except expat.ExpatError as exc:
        raise ValueError(tr('{0}:{1}: Geçersiz proje XML verisi', file, exc.lineno)) from exc
    if state["implicit"]:
        implicit[service].add("System.Net.Http")
        if state["web"]:
            implicit[service].add("Microsoft.AspNetCore.Builder")


def scan_csharp(root, event_id="", fields=()):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError(tr('C# kaynak kökü normal bir dizin olmalı'))
    graph = {k: [] for k in ("publications", "subscriptions", "references", "hits", "endpoints", "unresolved",
                             "unparsed")}
    mapping = root / "archguard-topics.json"
    topics = {}
    if mapping.is_file() and not mapping.is_symlink():
        topics = json.loads(mapping.read_bytes())
        if not isinstance(topics, dict) or not all(k.strip() and isinstance(v, str) and v.strip()
                                                  for k, v in topics.items()):
            raise ValueError(tr('C# konu eşlemesi geçersiz'))
    files, projects = [], {}
    namespaces, implicit = defaultdict(set), defaultdict(set)
    rabbit = {"bindings": defaultdict(set), "listeners": []}

    def fail(error):
        raise error

    for folder, dirs, names in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED and not (Path(folder)/d).is_symlink())
        for name in sorted(names):
            file = Path(folder) / name
            if file.suffix not in {".cs", ".csproj"} or file.is_symlink() or not file.is_file():
                continue
            relative = file.relative_to(root)
            if len(relative.parts) < 2:
                raise ValueError(tr('{0}: C# dosyası servis alt dizininde olmalı', file))
            if file.suffix == ".csproj":
                projects[relative.as_posix()] = relative.parts[0]
            else:
                files.append(file)
    for project in projects:
        project_references(root / project, root, projects, graph, implicit)
    engine = parser() if files else None
    declared, units = set(), []
    for file in files:
        try:
            tree = engine.parse(file.read_bytes())
            if tree.root_node.has_error:
                error = tree.root_node
                while any(c.has_error for c in error.children):
                    error = next(c for c in error.children if c.has_error)
                graph["unparsed"].append(dict(service=file.relative_to(root).parts[0], file=str(file),
                                              line=error.start_point.row + 1, reason="csharp-syntax"))
                continue
            declared.update(declared_types(tree.root_node))
            units.append((file, tree))
        except RecursionError as exc:
            raise ValueError(tr('{0}: C# ağacı çok derin', file)) from exc
    for file, tree in units:
        service = file.relative_to(root).parts[0]
        try:
            scanner = Scanner(graph, file, service, topics, event_id, fields, namespaces, rabbit, declared)
            scanner.usings.update(implicit[service])
            scanner.walk(tree.root_node)
        except RecursionError as exc:
            raise ValueError(tr('{0}: C# ağacı çok derin', file)) from exc
    for site, queue in rabbit["listeners"]:
        for topic in sorted(rabbit["bindings"][queue] | {rabbit_topic("", queue)}):
            graph["subscriptions"].append(dict(site, topic=topic))
    for ref in graph["references"]:
        if ref["kind"] == "import" and ref["target"] and not ref.get("provider"):
            owners = namespaces.get(ref["target"], set())
            if len(owners) == 1:
                ref["namespaceOwner"] = next(iter(owners))
    return graph
