"""Static Python service analysis. Never import or execute the scanned project."""
import ast
from collections import Counter
import os
from pathlib import Path
from urllib.parse import urlsplit

IGNORED = {".git", ".venv", "venv", "__pycache__", "node_modules", ".tox", ".ci-bin"}
HTTP = {"get", "post", "put", "patch", "delete", "head", "options", "request"}
EVENTS = "archguard.events"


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
        params = handler.args.posonlyargs + handler.args.args
        if params:
            self.names[params[0].arg] = True
            for expr in [handler.body] if isinstance(handler, ast.Lambda) else handler.body:
                self.visit(expr)

    def record(self, obj, key, line):
        if isinstance(obj, ast.Name) and obj.id in self.names and key in self.fields:
            self.reads.append((key, line))

    def visit_Subscript(self, node):
        if isinstance(node.ctx, ast.Load):
            self.record(node.value, literal(node.slice), node.slice.lineno)
        self.generic_visit(node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Load):
            self.record(node.value, node.attr, node.lineno)
        self.generic_visit(node)

    def visit_Call(self, node):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "get" and node.args:
            self.record(node.func.value, literal(node.args[0]), node.args[0].lineno)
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
    def __init__(self, graph, file, service, event, fields, constants=None):
        super().__init__()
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

    def event_call(self, call, method, handler=None):
        node = arg(call, 0, "topic")
        topic = self.topic(node)
        if not topic:
            complete = arg(call, 1, "payload") is not None if method == "publish" else (
                handler is not None or arg(call, 1, "handler") is not None)
            if node is not None and complete:
                self.graph["unresolved"].append(dict(self.site, line=call.lineno, kind="event", role=method,
                                                     reason="dynamic-topic"))
            return
        site = dict(self.site, line=call.lineno, topic=topic)
        if method == "publish":
            if arg(call, 1, "payload") is not None:
                self.graph["publications"].append(site)
            return
        callback = handler or arg(call, 1, "handler")
        if callback is None:
            return
        self.graph["subscriptions"].append(site)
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
            if module == EVENTS and method in ("publish", "subscribe"):
                self.event_call(node, method)
            elif (module in ("requests", "httpx") and method in HTTP) or func == "urllib.request.urlopen":
                url = arg(node, 1 if method == "request" else 0, "url")
                self.reference(node, "http", endpoint(url))
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and self.resolve(decorator.func) == EVENTS + ".subscribe":
                self.event_call(decorator, "subscribe", node)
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


def scan_python(root, event_id="", fields=()):
    root = Path(root)
    if not root.is_dir() or root.is_symlink():
        raise ValueError("Python kaynak kökü normal bir dizin olmalı")
    graph = {key: [] for key in ("publications", "subscriptions", "references", "hits", "unresolved")}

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
                raise ValueError(f"{file}: Python dosyası servis alt dizininde olmalı")
            try:
                tree = ast.parse(file.read_text(encoding="utf-8-sig"), filename=str(file))
                Scanner(graph, file, relative.parts[0], event_id, fields, module_constants(tree)).visit(tree)
            except (SyntaxError, UnicodeError, RecursionError) as exc:
                line = getattr(exc, "lineno", None) or "?"
                raise ValueError(f"{file}:{line}: Python AST analizi tamamlanamadı") from exc
    return graph
