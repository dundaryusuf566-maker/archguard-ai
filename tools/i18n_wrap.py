"""Developer tool: wrap user-facing Turkish strings in tr() so they can be shown in English (Tur 2).

    python tools/i18n_wrap.py MODULE.py [...] [--check]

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


class Finder(ast.NodeVisitor):
    def __init__(self):
        self.found, self.stack, self.function = [], [], []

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
        if name == "tr":
            return  # already wrapped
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
        self.stack.append(message)
        for arg in node.args:
            self.visit(arg)
        for keyword in node.keywords:
            if keyword.arg not in ("file", "end", "sep", "flush", "encoding"):
                self.visit(keyword.value)
        self.stack.pop()

    def visit_Yield(self, node):
        self.stack.append(bool(self.function and RENDER.search(self.function[-1])))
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
        if self.stack and self.stack[-1] and is_turkish(node):
            self.found.append(node)

    def visit_JoinedStr(self, node):
        if self.stack and self.stack[-1] and is_turkish(node):
            self.found.append(node)
            return
        self.generic_visit(node)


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


def rewrite(path, check=False):
    raw = Path(path).read_bytes().decode("utf-8")
    crlf = "\r\n" in raw
    source = raw.replace("\r\n", "\n")  # line endings are restored on write
    tree = ast.parse(source)
    finder = Finder()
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
    check = "--check" in sys.argv
    files = [a for a in sys.argv[1:] if a != "--check"]
    for name in files:
        result = rewrite(name, check)
        if check:
            for row in result:
                print(*row, sep=" · ")
        else:
            print(f"{name}: {result} ileti")
