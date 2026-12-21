"""Restrict dependency migrations to exact, statically parsed import paths."""
from i18n import tr
import ast
import importlib
from pathlib import Path
import re
import sys

LOCAL = Path(__file__).resolve().parent / ".ci-bin" / "migrate"
KINDS = {"typescript": "import_statement", "go": "import_spec", "java": "import_declaration",
         "csharp": "using_directive", "rust": "use_declaration"}


def parser(language):
    sys.path.insert(0, str(LOCAL))
    try:
        from tree_sitter import Language, Parser
        module = importlib.import_module("tree_sitter_" + ("c_sharp" if language == "csharp" else language))
        grammar = module.language_typescript if language == "typescript" else module.language
        return Parser(Language(grammar()))
    except (ImportError, ValueError, TypeError) as exc:
        raise ValueError(tr('Dil ayrıştırıcıları gerekli. python tools/project.py migrate')) from exc
    finally:
        sys.path.remove(str(LOCAL))


def validate_path(lang, name):
    if not isinstance(name, str) or len(name) > 512:
        return False
    if lang in ("typescript", "go"):
        return bool(re.fullmatch(r"@?[\w-][\w.-]*(?:/[\w-][\w.-]*)*", name, re.ASCII))
    return all(re.fullmatch("[A-Za-z_][A-Za-z_0-9]*", p) for p in name.split("::" if lang == "rust" else "."))


def python_sites(raw):
    bom = 3 if raw.startswith(b"\xef\xbb\xbf") else 0
    text = raw[bom:].decode()
    module = ast.parse(text)
    compile(text, "<migration>", "exec", dont_inherit=True)
    offsets = [bom]
    for line in raw[bom:].splitlines(True):
        offsets.append(offsets[-1] + len(line))
    for node in module.body:
        if (isinstance(node, ast.ImportFrom) and not node.level and node.module
                and all(a.name != "*" for a in node.names)):
            start = offsets[node.lineno - 1] + node.col_offset
            match = re.match(rb"from[ \t]+(" + re.escape(node.module.encode()) + rb")[ \t]+import\b", raw[start:])
            if match:
                yield node.module, start + match.start(1), start + match.end(1), node.lineno


def sites(lang, raw):
    if lang == "python":
        yield from python_sites(raw)
        return
    root = parser(lang).parse(raw).root_node
    if root.has_error:
        raise ValueError(tr('{0}: kaynakta sözdizimi hatası', lang))
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type != KINDS[lang]:
            stack.extend(reversed(node.named_children))
            continue
        line = node.start_point.row + 1
        if lang in ("typescript", "go"):
            if lang == "typescript":
                if not any(c.type == "import_clause" for c in node.named_children):
                    continue
                value = node.child_by_field_name("source")
            else:
                alias = node.child_by_field_name("name")
                if alias and alias.type != "package_identifier":
                    continue
                value = node.child_by_field_name("path")
            if value and value.text[:1] in (b'"', b"'"):
                yield value.text[1:-1].decode(), value.start_byte + 1, value.end_byte - 1, line
            continue
        if lang == "rust":
            value = node.child_by_field_name("argument")
            if value.type == "use_as_clause":
                value = value.child_by_field_name("path")
            if value.type != "scoped_identifier" or not node.text.startswith(b"use "):
                continue
        elif lang == "java":
            if len(node.named_children) != 1 or any(c.type == "static" for c in node.children):
                continue
            value = node.named_children[0]
        else:
            if not node.text.startswith(b"using ") or len(node.named_children) != 1:
                continue
            value = node.named_children[0]
            if value.type != "qualified_name" or any(c.type == "static" for c in node.children):
                continue
        yield value.text.decode(), value.start_byte, value.end_byte, line


def rewrite(lang, data, mapping):
    data.decode("utf-8-sig")
    original = list(sites(lang, data))
    edits, expected = [], []
    for name, start, end, line in original:
        target = mapping.get(name, name)
        expected.append((target, line))
        if name != target:
            edits.append((start, end, name, target, line))
    if not edits:
        return data, []
    for start, end, _, target, _ in reversed(edits):
        data = data[:start] + target.encode() + data[end:]
    if [(name, line) for name, _, _, line in sites(lang, data)] != expected:
        raise ValueError(tr('İçe aktarma konumları değişti'))
    return data, [dict(original=src, replacement=dst, line=line) for _, _, src, dst, line in edits]
