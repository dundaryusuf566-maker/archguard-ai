"""Static Python service analysis. Never import or execute the scanned project."""
from i18n import tr
import ast
from collections import Counter
import os
from pathlib import Path
from urllib.parse import urlsplit

IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", ".tox", ".ci-bin"}
HTTP = {"get", "post", "put", "patch", "delete", "head", "options", "request"}
EVENTS = "archguard.events"


class Sdks:
    """Lookup of configured event functions: (import path, function) -> (role, sdk)."""
    def __init__(self, sdks):
        self.calls, self.clients = {}, set()
        for sdk in sdks:
            base = sdk.get("module") or sdk["client"] + "()"
            if "client" in sdk:
                self.clients.add(sdk["client"])
            for role in ("publish", "subscribe"):
                for name in sdk.get(role, []):
                    self.calls.setdefault((base, name), (role, sdk))

    def match(self, path):
        if not isinstance(path, str):
            return None
        module, _, name = path.rpartition(".")
        return self.calls.get((module, name))


def literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


def arg(call, index, name):
    if len(call.args) > index:
        return call.args[index]
    return next((item.value for item in call.keywords if item.arg == name), None)


def endpoint(node):
    """Retain only the host and a non-default port, including for unknown hosts."""
    try:
        url = urlsplit(literal(node))
        if url.scheme not in ("http", "https") or not url.hostname:
            return ""
        host = url.hostname
        if any(c.isspace() or c in "\\%" for c in host):
            return ""
        if ":" in host:
            host = f"[{host}]"
        if url.port not in (None, 443 if url.scheme == "https" else 80):
            host += f":{url.port}"
        return host
    except ValueError:
        return ""


class Locals(ast.NodeVisitor):
    """A function-local binding shadows an outer import throughout the function."""
    def __init__(self):
        self.names = set()

    def visit_Name(self, node):
        if not isinstance(node.ctx, ast.Load):
            self.names.add(node.id)

    def visit_alias(self, node):
        self.names.add(node.asname or node.name.split(".")[0])

    def visit_FunctionDef(self, node):
        self.names.add(node.name)

    visit_AsyncFunctionDef = visit_ClassDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass

    visit_ListComp = visit_DictComp = visit_SetComp = visit_GeneratorExp = visit_Lambda


class Scope(ast.NodeVisitor):
    def __init__(self):
        self.names = {}

    def visit_Name(self, node):
        if not isinstance(node.ctx, ast.Load):
            self.names.pop(node.id, None)

    def visit_Assign(self, node):
        self.visit(node.value)
        alias = self.names.get(node.value.id) if isinstance(node.value, ast.Name) else None
        for target in node.targets:
            self.visit(target)
            if isinstance(target, ast.Name) and alias is not None:
                self.names[target.id] = alias

    def visit_ListComp(self, node):
        outer = self.names
        self.names = outer.copy()
        for gen in node.generators:
            self.visit(gen.iter)
            self.visit(gen.target)
            for condition in gen.ifs:
                self.visit(condition)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.names = outer

    visit_SetComp = visit_GeneratorExp = visit_DictComp = visit_ListComp


class Reads(Scope):
    """Field evidence must come from the callback's payload, not another object."""
    def __init__(self, handler, fields):
        super().__init__()
        self.fields = fields
        self.reads = []
        self.parents = {child: parent for parent in ast.walk(handler) for child in ast.iter_child_nodes(parent)}
        params = handler.args.posonlyargs + handler.args.args
        if params:
            self.names[params[0].arg] = True
            for expr in [handler.body] if isinstance(handler, ast.Lambda) else handler.body:
                self.visit(expr)

    def record(self, obj, key, line, node=None):
        if isinstance(obj, ast.Name) and obj.id in self.names and key in self.fields:
            self.reads.append((".".join([key, *self.deeper(node)]), line))

    def deeper(self, node):
        """Keys read below a payload field (Tur 6e): event["address"]["city"], event.address.city,
        event.get("address", {}).get("city"); a numeric index (lines[0]) is skipped."""
        keys = []
        while node is not None:
            parent = self.parents.get(node)
            if isinstance(parent, ast.Subscript) and parent.value is node:
                key = literal(parent.slice)
                if key:
                    keys.append(key)
                elif not (isinstance(parent.slice, ast.Constant) and isinstance(parent.slice.value, int)):
                    break
            elif isinstance(parent, ast.Attribute) and parent.value is node and parent.attr != "get":
                keys.append(parent.attr)
            elif isinstance(parent, ast.Attribute) and parent.value is node and parent.attr == "get":
                call = self.parents.get(parent)
                if not (isinstance(call, ast.Call) and call.args and literal(call.args[0])):
                    break
                keys.append(literal(call.args[0]))
                parent = call
            else:
                break
            node = parent
        return keys

    def visit_Subscript(self, node):
        if isinstance(node.ctx, ast.Load):
            self.record(node.value, literal(node.slice), node.slice.lineno, node)
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            self.record(node.value, node.attr, node.lineno, node)
        self.generic_visit(node)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args:
            self.record(node.func.value, literal(node.args[0]), node.args[0].lineno, node)
            self.visit(node.func.value)
            for part in [*node.args, *node.keywords]:
                self.visit(part)
        else:
            self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.names.pop(node.name, None)

    visit_ClassDef = visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        pass


def module_constants(tree):
    """Module-level names bound exactly once to a string literal anywhere in the file."""
    stores = Counter(node.id for node in ast.walk(tree) if isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load))
    stores.update(name for node in ast.walk(tree) if isinstance(node, (ast.Global, ast.Nonlocal)) for name in node.names)
    result = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
            target, value = stmt.targets[0], stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            target, value = stmt.target, stmt.value
        else:
            continue
        if isinstance(target, ast.Name) and literal(value) and stores[target.id] == 1:
            result[target.id] = literal(value)
    return result


class Scanner(Scope):
    def __init__(self, graph, file, service, event, fields, constants=None, sdks=None):
        super().__init__()
        self.sdks = sdks or Sdks(__import__("events_config").for_language("python"))
        self.graph = graph
        self.site = {"file": str(file), "service": service}
        self.event = event
        self.fields = set(fields)
        self.constants = dict(constants or {})

    def reference(self, node, kind, target, **extra):
        self.graph["references"].append(dict(self.site, line=node.lineno, kind=kind,
                                             target=target, language="python", **extra))

    def visit_Import(self, node):
        for alias in node.names:
            self.reference(alias, "import", alias.name)
            first = alias.name.split(".")[0]
            self.names[alias.asname or first] = alias.name if alias.asname else first

    def visit_ImportFrom(self, node):
        if not node.level and node.module:
            self.reference(node, "import", node.module, members=[a.name for a in node.names])
        for alias in node.names:
            name = alias.asname or alias.name
            self.names[name] = None if node.level else f"{node.module}.{alias.name}"

    def resolve(self, node):
        if isinstance(node, ast.Name):
            return self.names.get(node.id)
        if isinstance(node, ast.Attribute):
            base = self.resolve(node.value)
            if isinstance(base, str):
                return f"{base}.{node.attr}"
        return None

    def topic(self, node):
        if isinstance(node, ast.Name):
            return self.constants.get(node.id, "")
        return literal(node)

    def topics(self, node):
        """All topics of a literal, constant or list/tuple of them; '' marks an unresolved element."""
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts:
            return [self.topic(item) for item in node.elts]
        return [self.topic(node)]

    @staticmethod
    def optional(call, sdk, key):
        index = sdk.get(key + "Arg")
        if index is None:
            return True, None
        value = arg(call, index, sdk.get(key + "Keyword", key))
        return value is not None, value

    def visit_Assign(self, node):
        super().visit_Assign(node)
        if isinstance(node.value, ast.Call) and self.resolve(node.value.func) in self.sdks.clients:
            for target in node.targets:
                if isinstance(target, ast.Name):
                    self.names[target.id] = self.resolve(node.value.func) + "()"

    def event_call(self, call, method, sdk, handler=None):
        node = arg(call, sdk["topicArg"], sdk.get("topicKeyword", "topic"))
        present, _ = self.optional(call, sdk, "payload" if method == "publish" else "handler")
        if method == "subscribe" and handler is not None:
            present = True
        if node is None or not present:
            return
        topics = self.topics(node)
        if not all(topics):
            self.graph["unresolved"].append(dict(self.site, line=call.lineno, kind="event", role=method,
                                                 reason="dynamic-topic"))
        for topic in filter(None, topics):
            self.record_event(call, method, sdk, topic, handler)

    def record_event(self, call, method, sdk, topic, handler):
        site = dict(self.site, line=call.lineno, topic=topic)
        if method == "publish":
            self.graph["publications"].append(site)
            return
        self.graph["subscriptions"].append(site)
        callback = handler or self.optional(call, sdk, "handler")[1]
        if callback is None:
            return
        if isinstance(callback, ast.Name):
            callback = self.resolve(callback)
        if topic == self.event and isinstance(callback, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for field, line in Reads(callback, self.fields).reads:
                self.graph["hits"].append({**site, "line": line, "field": field,
                                            "subscriptionLine": call.lineno})

    def visit_Call(self, node):
        func = self.resolve(node.func)
        if isinstance(func, str):
            module, _, method = func.rpartition(".")
            event = self.sdks.match(func)
            if event:
                self.event_call(node, event[0], event[1])
            elif (module in ("requests", "httpx") and method in HTTP) or func == "urllib.request.urlopen":
                url = arg(node, 1 if method == "request" else 0, "url")
                self.reference(node, "http", endpoint(url))
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        for decorator in node.decorator_list:
            event = self.sdks.match(self.resolve(decorator.func)) if isinstance(decorator, ast.Call) else None
            if event and event[0] == "subscribe":
                self.event_call(decorator, "subscribe", event[1], node)
            else:
                self.visit(decorator)
        self.visit(node.args)
        self.names[node.name] = node
        self.function_body(node.args, node.body)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        self.function_body(node.args, [node.body])

    def function_body(self, args, body):
        outer = self.names
        local = Locals()
        for stmt in body:
            local.visit(stmt)
        local.names.update(a.arg for a in ast.walk(args) if isinstance(a, ast.arg))
        self.names = {k: v for k, v in outer.items() if k not in local.names}
        constants = self.constants
        self.constants = {k: v for k, v in constants.items() if k not in local.names}
        for stmt in body:
            self.visit(stmt)
        self.names = outer
        self.constants = constants

    def visit_ClassDef(self, node):
        outer = self.names
        self.names = outer.copy()
        self.generic_visit(node)
        self.names = outer
        self.names.pop(node.name, None)


def scan_python(root, event_id="", fields=(), sdks=None):
    root = Path(root)
    lookup = Sdks(sdks if sdks is not None else __import__("events_config").for_language("python"))
    if not root.is_dir() or root.is_symlink():
        raise ValueError(tr('Python kaynak kökü normal bir dizin olmalı'))
    graph = {key: [] for key in ("publications", "subscriptions", "references", "hits", "unresolved", "unparsed")}

    def fail(error):
        raise error

    for folder, dirs, files in os.walk(root, onerror=fail):
        dirs[:] = sorted(d for d in dirs if d not in IGNORED and not (Path(folder) / d).is_symlink())
        for name in sorted(files):
            file = Path(folder) / name
            if file.suffix != ".py" or file.is_symlink() or not file.is_file():
                continue
            relative = file.relative_to(root)
            if len(relative.parts) < 2:
                if name == "__init__.py":
                    continue
                raise ValueError(tr('{0}: Python dosyası servis alt dizininde olmalı', file))
            try:
                tree = ast.parse(file.read_text(encoding="utf-8-sig"), filename=str(file))
                Scanner(graph, file, relative.parts[0], event_id, fields, module_constants(tree), lookup).visit(tree)
            except (SyntaxError, UnicodeError, RecursionError) as exc:
                # The file is skipped and reported; coverage and the exit status account for it.
                graph["unparsed"].append(dict(service=relative.parts[0], file=str(file),
                                              line=getattr(exc, "lineno", None) or 0,
                                              reason=type(exc).__name__))
    return graph
