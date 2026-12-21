"""Developer tool: wrap user-facing Turkish strings in tr() so they can be shown in English (Tur 2).

    python tools/i18n_wrap.py MODULE.py [...] [--check] [--broad]

Only messages are touched - never data. A string is a message when it is an argument (at any
depth) of print(), of a raised exception, of argparse help/description, or of .append()/.extend()
on a list called lines/out/parts/notes inside a function that renders text. Docstrings, dict keys,
comparisons, defaults and every other constant stay as they are.

f-strings become tr("template", value0, value1): the Turkish template with positional fields keeps
the format spec and conversion, so Turkish output is byte-for-byte unchanged. --check lists Turkish
message strings that are not wrapped yet (used by the coverage test) without changing files.
"""
import ast
import re
import sys
from pathlib import Path

TURKISH = re.compile(r"[çğıöşüÇĞİÖŞÜ]|\b(?:ve|bir|için|yok|değil|kayıt|dosya|servis|sonuç|hata|gerekli|olmalı|bulunamadı|"
                     r"geçti|kaldı|yazıldı|oluşturuldu|Kullanım|Uyarı|Sonuç|Neden|Kanıt|Bağımlılık|Politika)\b")
RENDER = re.compile(r"(summary|report|markdown|render|describe|show|text|lines|message|explain|print|title|label|body|"
                    r"usage|footer|header|table|line|view|status|advice)", re.I)
LISTS = {"lines", "out", "parts", "notes", "rows", "text", "messages", "problems", "reasons", "missing"}


def is_turkish(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return bool(TURKISH.search(node.value))
    if isinstance(node, ast.JoinedStr):
        return any(isinstance(v, ast.Constant) and TURKISH.search(v.value) for v in node.values)
    return False


CODE = re.compile(r"</?[a-zA-Z][^>]*>|\bconst |\bfunction\b|=>|^import |\nimport |\\b|\(\?:|\[\^")
COMPARING = {"startswith", "endswith", "index", "find", "count", "replace", "split", "strip", "get", "pop",
             "setdefault", "remove", "discard", "fullmatch", "match", "search", "sub", "findall", "compile",
             "finditer", "subn", "escape", "getenv", "join", "rstrip", "lstrip", "partition", "removeprefix",
             "removesuffix", "translate", "maketrans", "encode", "decode", "Path"}


class Finder(ast.NodeVisitor):
    """Finds Turkish message strings. Narrow mode looks only in known message contexts (print, raise,
    argparse help, render functions). Broad mode (--broad) takes every Turkish string except: docstrings,
    dict keys, comparisons, subscripts, arguments of string/regex/lookup calls, code or HTML fragments,
    and lines marked "# i18n: data" (values that are stored and compared, or patterns that read
    Turkish text)."""

    def __init__(self, broad=False, lines=()):
        self.found, self.stack, self.function = [], [True] if broad else [], []
        self.broad, self.lines = broad, lines

    def skipped(self, node):
        if not self.broad:
            return False
        text = node.value if isinstance(node, ast.Constant) else "".join(
            v.value for v in node.values if isinstance(v, ast.Constant))
        marked = any("# i18n: data" in self.lines[i - 1] for i in range(node.lineno, node.end_lineno + 1)
                     if 0 < i <= len(self.lines))
        return marked or bool(CODE.search(text))

    def visit_Expr(self, node):
        if isinstance(node.value, (ast.Constant, ast.JoinedStr)):
            return  # docstrings and bare strings
        self.generic_visit(node)

    def visit_FunctionDef(self, node):
        self.function.append(node.name)
        self.generic_visit(node)
        self.function.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def message_context(self):
        return any(self.stack)

    def visit_Call(self, node):
        func = node.func
        name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
        owner = func.value.id if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) else ""
        if name in ("tr", "N_"):
            for arg in list(node.args[1:]) + [k.value for k in node.keywords]:
                self.visit(arg)  # the template is wrapped; the values passed into it may hold messages too
            return
        if self.broad and (name in COMPARING or owner in ("re", "os", "shutil", "subprocess")):
            self.visit(func)
            self.stack.append(False)
            for arg in list(node.args) + [k.value for k in node.keywords]:
                self.visit(arg)
            self.stack.pop()
            return
        message = (name in ("print", "write", "warn", "error", "exit", "add_argument_group")
                   or (name in ("append", "extend", "insert") and (owner in LISTS or (
                       self.function and RENDER.search(self.function[-1]))))
                   or (name and name[0].isupper() and (name.endswith("Error") or name.endswith("Exception")
                                                       or name in ("Refused", "Denied", "Paused", "Busy"))))
        if name in ("ArgumentParser", "add_argument", "add_parser"):
            for keyword in node.keywords:
                if keyword.arg in ("help", "description", "epilog"):
                    self.stack.append(True)
                    self.visit(keyword.value)
                    self.stack.pop()
            for arg in node.args:
                self.visit(arg)
            return
        self.visit(func)
        self.stack.append(message or (self.broad and self.stack[-1]))
        for arg in node.args:
            self.visit(arg)
        for keyword in node.keywords:
            if keyword.arg not in ("file", "end", "sep", "flush", "encoding", "errors", "mode", "key"):
                self.visit(keyword.value)
        self.stack.pop()

    def visit_Yield(self, node):
        self.stack.append(bool(self.function and RENDER.search(self.function[-1])) or self.broad)
        self.generic_visit(node)
        self.stack.pop()

    def visit_Raise(self, node):
        self.stack.append(True)
        self.generic_visit(node)
        self.stack.pop()

    def visit_Compare(self, node):
        self.stack.append(False)
        self.generic_visit(node)
        self.stack.pop()

    def visit_Dict(self, node):
        for key in node.keys:
            if key is not None:
                self.stack.append(False)
                self.visit(key)
                self.stack.pop()
        for value in node.values:
            self.visit(value)

    def visit_Subscript(self, node):
        self.stack.append(False)
        self.generic_visit(node)
        self.stack.pop()

    def visit_Constant(self, node):
        if self.stack and self.stack[-1] and is_turkish(node) and not self.skipped(node):
            self.found.append(node)

    def visit_JoinedStr(self, node):
        if self.stack and self.stack[-1] and is_turkish(node) and not self.skipped(node):
            self.found.append(node)
            return
        for value in node.values:  # literal parts of an f-string are not separate strings
            if isinstance(value, ast.FormattedValue):
                self.visit(value)


def template(node, source):
    if isinstance(node, ast.Constant):
        return node.value, []
    parts, args = [], []
    for value in node.values:
        if isinstance(value, ast.Constant):
            parts.append(value.value.replace("{", "{{").replace("}", "}}"))
        else:
            field = str(len(args))
            if value.conversion != -1:
                field += "!" + chr(value.conversion)
            if value.format_spec is not None:
                spec = "".join(v.value if isinstance(v, ast.Constant) else "{" + str(len(args) + 1 + i) + "}"
                               for i, v in enumerate(value.format_spec.values))
                if any(not isinstance(v, ast.Constant) for v in value.format_spec.values):
                    return None, None  # nested dynamic format spec: leave as is
                field += ":" + spec
            parts.append("{" + field + "}")
            args.append(ast.get_source_segment(source, value.value))
    return "".join(parts), args


def rewrite(path, check=False, broad=False):
    raw = Path(path).read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    source = raw.replace("\r\n", "\n")  # line endings are restored on write
    if "# i18n: skip-module" in source:
        return [] if check else 0
    tree = ast.parse(source)
    finder = Finder(broad, source.split("\n"))
    finder.visit(tree)
    if check:
        return [(path, n.lineno, ast.get_source_segment(source, n)[:80]) for n in finder.found]
    edits = []
    for node in finder.found:
        text, args = template(node, source)
        if text is None or any(a is None for a in args):
            continue
        call = "tr(" + repr(text) + "".join(", " + a for a in args) + ")"
        edits.append((node.lineno, node.col_offset, node.end_lineno, node.end_col_offset, call))
    if not edits:
        return 0
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line.encode("utf-8")))
    data = source.encode("utf-8")
    for start_line, start_col, end_line, end_col, call in sorted(edits, reverse=True):
        start, end = offsets[start_line - 1] + start_col, offsets[end_line - 1] + end_col
        data = data[:start] + call.encode("utf-8") + data[end:]
    text = data.decode("utf-8")
    if not re.search(r"^from i18n import .*\btr\b", text, re.M):
        anchor = re.search(r"^(?:import|from) .*$", text, re.M)
        text = text[:anchor.start()] + "from i18n import tr\n" + text[anchor.start():] if anchor else text
    ast.parse(text)
    Path(path).write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))
    return len(edits)


if __name__ == "__main__":
    check, broad = "--check" in sys.argv, "--broad" in sys.argv
    files = [a for a in sys.argv[1:] if a not in ("--check", "--broad")]
    for name in files:
        result = rewrite(name, check, broad)
        if check:
            for row in result:
                print(*row, sep=" · ")
        else:
            print(f"{name}: {result} ileti")
