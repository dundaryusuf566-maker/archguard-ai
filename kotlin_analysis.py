"""Static Kotlin service analysis (Tur 6d). Nothing is compiled or run.

Kotlin services sit under the Java root (--java-root) next to Java ones; scan_services runs this module beside
the JDK-based Java scanner, and it reports the same record kinds:

* imports (import a.b.C) for the policy's module map;
* HTTP calls: Spring RestTemplate / WebClient .uri(...) and Ktor client get/post/... with a literal http(s) URL;
  @FeignClient(name = ...) as a discovery name, @FeignClient(url = ...) as a host;
* routes: Spring @RestController with @RequestMapping / @GetMapping ..., Ktor routing { get("/x") { } };
* events: Spring Kafka @KafkaListener(topics = ["t"] | arrayOf("t") | "t") and kafkaTemplate.send("t", ...),
  topic names from literals or const val / val constants of the same service; the listener's payload
  parameter reads (event.amount, event["amount"]) as field evidence for contract changes.

With the Kotlin grammar installed (python tools/project.py kotlin: tree-sitter-kotlin under .ci-bin/kotlin, part of
the full install profile) every file is parsed into a syntax tree: a file with a syntax error is skipped and
reported as unparsed, and comments, string literals and string templates come from the tree. Without it the same
is done by a small lexer (nested comments, raw strings, templates) with a bracket balance check. The rules below
then read the source with comments removed and string literals indexed. A topic built at run time (a string
template, a function result) is reported as unresolved, never guessed.
"""
import functools
import os
import re
import sys
from pathlib import Path

LOCAL = Path(__file__).resolve().parent / ".ci-bin" / "kotlin"


@functools.lru_cache(maxsize=1)
def grammar():
    """The tree-sitter Kotlin parser, or None when it is not installed."""
    sys.path.insert(0, str(LOCAL))
    try:
        from tree_sitter import Language, Parser
        import tree_sitter_kotlin
        return Parser(Language(tree_sitter_kotlin.language()))
    except (ImportError, TypeError, ValueError):
        return None
    finally:
        sys.path.remove(str(LOCAL))


def parser_name():
    return "tree-sitter-kotlin" if grammar() is not None else "patterns"


def mask_tree(text, parser):
    """mask() from the syntax tree: the same (code, strings, heads), or ValueError on a syntax error."""
    data = text.encode("utf-8")
    tree = parser.parse(data)
    if tree.root_node.has_error:
        line = first_error(tree.root_node)
        raise ValueError(f"syntax-error:{line}")
    spans = []  # (start, end, kind) in bytes
    stack = [tree.root_node]
    while stack:
        node = stack.pop()
        if node.type in ("line_comment", "block_comment", "multiline_comment"):
            spans.append((node.start_byte, node.end_byte, "comment", node))
            continue
        if node.type in ("string_literal", "multiline_string_literal"):
            spans.append((node.start_byte, node.end_byte, "string", node))
            continue
        stack.extend(node.children)
    spans.sort(key=lambda s: s[0])
    out, strings, heads, cursor = [], [], [], 0
    for start, end, kind, node in spans:
        out.append(data[cursor:start].decode("utf-8"))
        original = data[start:end].decode("utf-8")
        if kind == "comment":
            out.append(re.sub(r"[^\n]", " ", original))
        else:
            quote = 3 if node.type == "multiline_string_literal" else 1
            body = original[quote:-quote]
            dynamic = any(c.type == "interpolation" for c in node.children) or re.search(r"\$[{A-Za-z_]", body)
            if quote == 1 and not dynamic:
                body = re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), body)
            head = re.split(r"\$[{A-Za-z_]", body, maxsplit=1)[0]
            strings.append(None if dynamic else body)
            heads.append(head)
            out.append(placeholder(len(strings) - 1, len(original), original))
        cursor = end
    out.append(data[cursor:].decode("utf-8"))
    return "".join(out), strings, heads


def first_error(node):
    stack = [node]
    while stack:
        current = stack.pop(0)
        if current.is_error or current.is_missing:
            return current.start_point[0] + 1
        stack.extend(current.children)
    return 0

ROUTE = {"GetMapping": "GET", "PostMapping": "POST", "PutMapping": "PUT", "DeleteMapping": "DELETE",
         "PatchMapping": "PATCH"}
HTTP_METHODS = r"getForObject|getForEntity|postForObject|postForEntity|postForLocation|exchange|put|delete|patchForObject"
SKIP = {".git", ".gradle", "target", "build", "node_modules", "out", ".idea"}


def mask(text):
    """(code, strings, heads): comments blanked and every string literal replaced by a placeholder of the same
    length, so offsets and line numbers stay; strings[n] is the literal's value or None when it is a template
    with ${...} or $name; heads[n] is the constant text before the first template part."""
    out, strings, heads, i, n = [], [], [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            out.append(" " * (end - i))
            i = end
        elif text.startswith("/*", i):
            depth, j = 1, i + 2
            while j < n and depth:
                if text.startswith("/*", j):
                    depth, j = depth + 1, j + 2
                elif text.startswith("*/", j):
                    depth, j = depth - 1, j + 2
                else:
                    j += 1
            if depth:
                raise ValueError("unterminated-comment")
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        elif text.startswith('"""', i):
            j = text.find('"""', i + 3)
            if j < 0:
                raise ValueError("unterminated-string")
            while text.startswith('"', j + 3):
                j += 1
            value = text[i + 3:j]
            template = re.search(r"\$[{\w]", value)
            strings.append(None if template else value)
            heads.append(value[:template.start()] if template else value)
            out.append(placeholder(len(strings) - 1, j + 3 - i, text[i:j + 3]))
            i = j + 3
        elif c == '"':
            j, value, template, head = i + 1, [], False, None
            while j < n and text[j] != '"':
                if text[j] == "\n":
                    raise ValueError("unterminated-string")
                if text[j] == "\\":
                    value.append({"n": "\n", "t": "\t", '"': '"', "\\": "\\", "$": "$"}.get(text[j + 1:j + 2], text[j + 1:j + 2]))
                    j += 2
                    continue
                if text[j] == "$" and j + 1 < n and (text[j + 1] == "{" or text[j + 1].isalpha() or text[j + 1] == "_"):
                    if not template:
                        head = "".join(value)
                    template = True
                    if text[j + 1] == "{":
                        depth, j = 1, j + 2
                        while j < n and depth:
                            depth += {"{": 1, "}": -1}.get(text[j], 0)
                            j += 1
                        continue
                value.append(text[j])
                j += 1
            if j >= n:
                raise ValueError("unterminated-string")
            strings.append(None if template else "".join(value))
            heads.append(head if template else "".join(value))
            out.append(placeholder(len(strings) - 1, j + 1 - i, text[i:j + 1]))
            i = j + 1
        elif c == "'":
            j = i + 1
            while j < n and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            out.append(" " * (j + 1 - i))
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out), strings, heads


def placeholder(index, length, original):
    """A token of exactly the literal's length that keeps its line breaks: `"…"` becomes `§12§   `."""
    token = f"§{index}§"
    lines = original.count("\n")
    if len(token) > length - lines:
        token = "§" * max(1, length - lines)  # too short to number: unreadable, treated as dynamic
    body = token.ljust(length - lines)
    return body + "\n" * lines if lines else body


def balanced(code):
    depth = {"(": 0, "[": 0, "{": 0}
    pairs = {")": "(", "]": "[", "}": "{"}
    for c in code:
        if c in depth:
            depth[c] += 1
        elif c in pairs:
            depth[pairs[c]] -= 1
            if depth[pairs[c]] < 0:
                return False
    return not any(depth.values())


def group(code, start, opening="(", closing=")"):
    """The text between the bracket at start and its partner, and the partner's offset."""
    depth = 0
    for i in range(start, len(code)):
        if code[i] == opening:
            depth += 1
        elif code[i] == closing:
            depth -= 1
            if depth == 0:
                return code[start + 1:i], i
    return "", len(code)


def split(args):
    parts, depth, current = [], 0, ""
    for c in args:
        if c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
        if c == "," and depth == 0:
            parts.append(current.strip())
            current = ""
        else:
            current += c
    if current.strip():
        parts.append(current.strip())
    return parts


class File:
    def __init__(self, service, path, text):
        self.service, self.path = service, path
        parser = grammar()
        if parser is not None:
            self.code, self.strings, self.heads = mask_tree(text, parser)
        else:
            self.code, self.strings, self.heads = mask(text)
            if not balanced(self.code):
                raise ValueError("unbalanced")
        self.starts = [0] + [i + 1 for i, c in enumerate(self.code) if c == "\n"]

    def line(self, offset):
        lo, hi = 0, len(self.starts) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if self.starts[mid] <= offset:
                lo = mid
            else:
                hi = mid - 1
        return lo + 1

    def literal(self, token):
        m = re.fullmatch(r"\s*§(\d+)§\s*", token or "")
        return self.strings[int(m.group(1))] if m else None

    def head(self, token):
        """The constant beginning of a literal or template ("http://stock:8080/items/" of "...items/$id")."""
        m = re.fullmatch(r"\s*§(\d+)§\s*", token or "")
        return self.heads[int(m.group(1))] if m else None


def constants_of(files):
    """const val / val NAME = "literal" (top level, objects, companions), per service; a name bound to two
    different values is ambiguous and never used."""
    found = {}
    for f in files:
        for m in re.finditer(r"\b(?:const\s+)?val\s+([A-Za-z_]\w*)\s*(?::\s*String\s*)?=\s*(§\d+§)", f.code):
            value = f.literal(m.group(2))
            if value is None:
                continue
            key = (f.service, m.group(1))
            found[key] = value if found.get(key, value) == value else None
    return found


def scan_kotlin(root, event_id="", fields=()):
    root = Path(root)
    graph = {k: [] for k in ("publications", "subscriptions", "references", "hits", "endpoints", "unresolved",
                             "unparsed")}
    files = []
    for directory, dirs, names in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith(".")
                         and not (Path(directory) / d).is_symlink())
        for name in sorted(names):
            path = Path(directory) / name
            if path.suffix != ".kt" or path.is_symlink():
                continue
            relative = path.relative_to(root)
            if len(relative.parts) < 2:
                continue
            service = relative.parts[0]
            try:
                files.append(File(service, path, path.read_text(encoding="utf-8-sig")))
            except (ValueError, UnicodeDecodeError) as error:
                reason, _, line = str(error).partition(":") if isinstance(error, ValueError) else ("encoding", "", "")
                graph["unparsed"].append(dict(service=service, file=str(path), line=int(line) if line.isdigit() else 0,
                                              reason=f"kotlin-{reason}"))
    constants = constants_of(files)
    for f in files:
        Scanner(f, constants, graph, event_id, fields).run()
    return graph


class Scanner:
    def __init__(self, f, constants, graph, event_id, fields):
        self.f, self.constants, self.graph = f, constants, graph
        self.event_id, self.fields = event_id, set(fields)

    def site(self, offset):
        return dict(service=self.f.service, file=str(self.f.path), line=self.f.line(offset))

    def value(self, token):
        token = (token or "").strip()
        literal = self.f.literal(token)
        if literal is not None:
            return literal
        name = token.split(".")[-1]
        if re.fullmatch(r"[A-Za-z_]\w*", name):
            return self.constants.get((self.f.service, name))
        return None

    def topics(self, token):
        token = token.strip()
        m = re.fullmatch(r"(?:arrayOf|listOf|setOf)\s*\((.*)\)|\[(.*)\]", token, re.S)
        parts = split(m.group(1) if m.group(1) is not None else m.group(2)) if m else [token]
        return [(part, self.value(part)) for part in parts if part]

    def annotation(self, name, start):
        """The argument text of @name(...) at start, or "" when it has none."""
        m = re.compile(rf"@{name}\s*\(").match(self.f.code, start)
        if not m:
            return ""
        return group(self.f.code, m.end() - 1)[0]

    def named(self, args, *keys):
        """A named argument (key = value) or the first positional one."""
        parts = split(args)
        for key in keys:
            for part in parts:
                m = re.fullmatch(rf"{key}\s*=\s*(.+)", part, re.S)
                if m:
                    return m.group(1)
        positional = [p for p in parts if not re.match(r"^\w+\s*=", p)]
        return positional[0] if positional and "value" in keys else None

    def run(self):
        code = self.f.code
        for m in re.finditer(r"(?m)^\s*import\s+([\w]+(?:\.\w+)*)(?:\.\*)?(?:\s+as\s+\w+)?", code):
            self.graph["references"].append(dict(self.site(m.start()), kind="import", target=m.group(1),
                                                 language="kotlin"))
        for m in re.finditer(r"@FeignClient\s*\(", code):
            args = self.annotation("FeignClient", m.start())
            url = self.named(args, "url")
            if url is not None:
                self.graph["references"].append(dict(self.site(m.start()), kind="http", target=host(self.value(url)),
                                                     language="kotlin"))
            else:
                name = self.value(self.named(args, "name", "value") or "") or ""
                self.graph["references"].append(dict(self.site(m.start()), kind="http", language="kotlin",
                                                     target=name.lower() if re.fullmatch(r"[A-Za-z0-9.-]+", name) else "",
                                                     discovery=True))
        rest = set(re.findall(r"\b(\w+)\s*:\s*(?:RestTemplate|RestOperations|TestRestTemplate)\b", code))
        for m in re.finditer(rf"\.\s*(?:{HTTP_METHODS})\s*(?:<[^<>()]*>)?\s*\(", code):
            receiver = re.search(r"(\w+)\s*\.\s*$", code[max(0, m.start() - 60):m.start() + 1])
            if receiver and ("rest" in receiver.group(1).lower() or receiver.group(1) in rest) \
                    and not self.shadowed(receiver.group(1), m.start()):
                first = split(group(code, m.end() - 1)[0])
                self.http(m.start(), first[0] if first else "")
        for m in re.finditer(r"\.\s*uri\s*\(", code):
            first = split(group(code, m.end() - 1)[0])
            if first and (self.value(first[0]) or self.f.head(first[0]) or "").startswith(("http://", "https://")):
                self.http(m.start(), first[0])
        for m in re.finditer(r"\b(?:client|httpClient|http)\s*\.\s*(?:get|post|put|delete|patch|request)\s*(?:<[^<>()]*>)?\s*\(", code):
            first = split(group(code, m.end() - 1)[0])
            if first and (self.value(first[0]) or self.f.head(first[0]) or "").startswith(("http://", "https://")):
                self.http(m.start(), first[0])
        self.routes()
        self.kafka()

    def shadowed(self, name, offset):
        """True when the innermost function around offset declares a local val/var of that name before it (a
        local object that only shares the field's name)."""
        code = self.f.code
        start = max((m.end() for m in re.finditer(r"\bfun\b[^{=]*\{", code[:offset])), default=None)
        return start is not None and re.search(rf"\b(?:val|var)\s+{re.escape(name)}\b", code[start:offset]) is not None

    def http(self, offset, token):
        value = self.value(token) or self.f.head(token)
        self.graph["references"].append(dict(self.site(offset), kind="http", target=host(value) if value else "",
                                             language="kotlin"))

    def routes(self):
        code = self.f.code
        controller = re.search(r"@(?:RestController|Controller)\b", code)
        if controller:
            for cls in re.finditer(r"\bclass\s+\w+", code):
                head = code[max(0, cls.start() - 400):cls.start()]
                prefixes = [""]
                mapping = list(re.finditer(r"@RequestMapping\s*\(", head))
                if mapping:
                    args = group(head, mapping[-1].end() - 1)[0]
                    prefixes = [p for _, p in self.topics(self.named(args, "value", "path") or "") if p is not None] or [""]
                body_start = code.find("{", cls.end())
                if body_start < 0:
                    continue
                body, end = group(code, body_start, "{", "}")
                for route in re.finditer(r"@(GetMapping|PostMapping|PutMapping|DeleteMapping|PatchMapping|RequestMapping)\b(\s*\()?", body):
                    args = group(body, route.end() - 1)[0] if route.group(2) else ""
                    paths = [p for _, p in self.topics(self.named(args, "value", "path") or '""') if p is not None] \
                        if args else [""]
                    verbs = [ROUTE.get(route.group(1))] if route.group(1) in ROUTE else \
                        re.findall(r"RequestMethod\.(\w+)", args) or ["GET"]
                    for prefix in prefixes:
                        for path in paths or [""]:
                            joined = re.sub(r"/+", "/", "/" + prefix + "/" + path)
                            joined = joined.rstrip("/") if len(joined) > 1 else joined
                            for verb in verbs:
                                self.graph["endpoints"].append(dict(self.site(body_start + 1 + route.start()),
                                                                    method=verb, path=joined))
        for block in re.finditer(r"\brouting\s*\{", code):
            body, _ = group(code, block.end() - 1, "{", "}")
            self.ktor(body, block.end(), "")

    def ktor(self, body, offset, prefix):
        """Ktor routing: route("/a") { get("/b") { } } is GET /a/b."""
        position = 0
        pattern = re.compile(r"\b(route|get|post|put|delete|patch)\s*(?:\(\s*(§\d+§)\s*\)\s*)?\{")
        while True:
            m = pattern.search(body, position)
            if not m:
                return
            inner, end = group(body, m.end() - 1, "{", "}")
            path = self.f.literal(m.group(2)) if m.group(2) else ("" if m.group(1) != "route" else None)
            if path is not None:
                joined = re.sub(r"/+", "/", "/" + prefix + "/" + path)
                if m.group(1) == "route":
                    self.ktor(inner, offset + m.end(), joined)
                else:
                    self.graph["endpoints"].append(dict(self.site(offset + m.start()), method=m.group(1).upper(),
                                                        path=joined.rstrip("/") if len(joined) > 1 else joined))
            position = end + 1

    def kafka(self):
        code = self.f.code
        for m in re.finditer(r"@KafkaListener\s*\(", code):
            args = self.annotation("KafkaListener", m.start())
            token = self.named(args, "topics", "value")
            if token is None:
                continue
            fun = re.compile(r"\bfun\s+\w+\s*\(").search(code, m.end())
            param = None
            if fun:
                params, close = group(code, fun.end() - 1)
                first = [p for p in split(params) if "@Header" not in p]
                pm = re.match(r"(?:@\w+(?:\([^)]*\))?\s*)*(\w+)\s*:", first[0]) if first else None
                param = pm.group(1) if pm else None
                body_start = code.find("{", close)
            for raw, topic in self.topics(token):
                if topic is None:
                    self.graph["unresolved"].append(dict(self.site(m.start()), kind="event", role="subscribe",
                                                         reason="dynamic-topic"))
                    continue
                self.graph["subscriptions"].append(dict(self.site(m.start()), topic=topic))
                if fun and param and body_start >= 0 and topic == self.event_id:
                    body, _ = group(code, body_start, "{", "}")
                    for read in re.finditer(rf"\b{param}\s*(?:\?\.|\.|!!\.)\s*(\w+)((?:\s*(?:\?\.|!!\.|\.)\s*[a-z_]\w*\b(?!\s*\())*)"
                                            rf"|\b{param}\s*\[\s*(§\d+§)\s*\]", body):
                        top = read.group(1) or self.f.literal(read.group(3))
                        deeper = re.findall(r"(\w+)", read.group(2) or "")  # event.address.city (Tur 6e)
                        field = ".".join([top, *deeper]) if top else top
                        if top in self.fields:
                            self.graph["hits"].append(dict(self.site(body_start + 1 + read.start()), topic=topic,
                                                           field=field, subscriptionLine=self.f.line(m.start())))
        typed = set(re.findall(r"\b(\w+)\s*:\s*KafkaTemplate\b", code))  # constructor and property declarations
        names = "|".join(sorted(map(re.escape, typed | {r"\w*[kK]afka[tT]emplate"}), key=len, reverse=True))
        for m in re.finditer(rf"\b({names})\s*\.\s*send(?:Default)?\s*\(", code):
            parts = split(group(code, m.end() - 1)[0])
            if len(parts) < 2 or self.shadowed(m.group(1), m.start()):
                continue
            topic = self.value(parts[0])
            if topic is None:
                self.graph["unresolved"].append(dict(self.site(m.start()), kind="event", role="publish",
                                                     reason="dynamic-topic"))
            else:
                self.graph["publications"].append(dict(self.site(m.start()), topic=topic))


def host(url):
    m = re.match(r"^https?://([^/:?#]+)(?::\d+)?", url or "")
    return m.group(1).lower() if m else ""


def has_kotlin(root):
    for directory, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
        if any(n.endswith(".kt") for n in names):
            return True
    return False

