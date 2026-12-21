"""Wrap the Turkish text of HTML written inside Python f-strings in tr(...), the way i18n_js.py does for JavaScript.

    python tools/i18n_html.py FILE.py [...] [--check]

tools/i18n_wrap.py leaves HTML strings alone on purpose. This tool handles the text between tags in f-strings:
    f"<h2>Tarama durumu · {phase}</h2>"  ->  f"<h2>{tr('Tarama durumu · {0}', phase)}</h2>"
so a translation can reorder words. It also wraps title, aria-label, placeholder and alt values.
Skipped: runs already holding a tr( call, runs whose placeholders carry a format spec or a conversion,
and lines marked "# i18n: data". --check lists every unwrapped run; a rewrite prints those it could not wrap
(plain, non-f strings and format specs), which are fixed by hand.
"""
import ast
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from i18n_js import TURKISH  # noqa: E402

RUN = re.compile(r">([^<>]+)<")
ATTR = re.compile(r'\b(title|aria-label|placeholder|alt)=(["\'])([^"\'<>]+)\2')


def split_placeholders(text):
    """Literal text and {expr} parts of an f-string fragment; None when a part cannot be moved safely."""
    parts, i, literal = [], 0, ""
    while i < len(text):
        c = text[i]
        if c == "{" and text.startswith("{{", i):
            literal += "{{"
            i += 2
        elif c == "}" and text.startswith("}}", i):
            literal += "}}"
            i += 2
        elif c == "{":
            depth, j, quote = 0, i, None
            while j < len(text):
                ch = text[j]
                if quote:
                    if ch == quote:
                        quote = None
                elif ch in "'\"":
                    quote = ch
                elif ch in "{[(":
                    depth += 1
                elif ch in "}])":
                    depth -= 1
                    if depth == 0:
                        break
                elif ch in ":!" and depth == 1 and not text.startswith("!=", j):
                    return None  # format spec or conversion
                j += 1
            else:
                return None
            parts.append(literal)
            parts.append(("expr", text[i + 1:j].strip()))
            literal, i = "", j + 1
        else:
            literal += c
            i += 1
    parts.append(literal)
    return parts


def wrap(fragment, quote):
    """tr(...) call text for one run, or None."""
    lead = len(fragment) - len(fragment.lstrip())
    trail = len(fragment) - len(fragment.rstrip())
    core = fragment.strip()
    parts = split_placeholders(core)
    if parts is None or "tr(" in core:
        return None
    template, args = "", []
    for part in parts:
        if isinstance(part, tuple):
            template += "{" + str(len(args)) + "}"
            args.append(part[1])
        else:
            template += part.replace("{{", "{").replace("}}", "}")
    if not TURKISH.search(re.sub(r"\{\d+\}", "", template)) or quote in template or "\\" in template:
        return None
    template = re.sub(r"\s*\n\s*", " ", template)  # HTML folds line breaks into one space
    if re.search(r"\{(?!\d+\})|(?<!\d)\}", template):
        return None  # literal braces would read as placeholders
    call = "tr(" + quote + template + quote + "".join(", " + a for a in args) + ")"
    return fragment[:lead] + "{" + call + "}" + fragment[len(fragment) - trail:]


def rewrite(path, check=False):
    p = Path(path)
    source = p.read_bytes().decode("utf-8")
    lines = source.split("\n")
    tree = ast.parse(source)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line) + 1)
    edits, found = [], []
    inner = set()  # string parts of f-strings and the text of tr(...) calls: not strings of their own
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr):
            inner |= {id(v) for v in node.values}
        elif isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("tr", "N_") and node.args:
            inner.add(id(node.args[0]))
    for node in ast.walk(tree):
        if not isinstance(node, (ast.JoinedStr, ast.Constant)) or not hasattr(node, "end_lineno") or id(node) in inner:
            continue
        if isinstance(node, ast.Constant) and not isinstance(node.value, str):
            continue
        start = offsets[node.lineno - 1] + len(lines[node.lineno - 1].encode()[:node.col_offset].decode())
        end = offsets[node.end_lineno - 1] + len(lines[node.end_lineno - 1].encode()[:node.end_col_offset].decode())
        text = source[start:end]
        if "<" not in text or "# i18n: data" in lines[node.lineno - 1]:
            continue
        prefix = re.match(r"[A-Za-z]*", text).group(0)
        delimiter = text[len(prefix):len(prefix) + 3] if text[len(prefix):len(prefix) + 3] in ('"""', "'''") \
            else text[len(prefix)]
        quote = "'" if '"' in delimiter else '"'
        is_f = "f" in prefix.lower()
        for regex, group in ((RUN, 1), (ATTR, 3)):
            for m in regex.finditer(text):
                fragment = m.group(group)
                if not TURKISH.search(re.sub(r"\{[^{}]*\}", "", fragment)):
                    continue
                line = source.count("\n", 0, start + m.start(group)) + 1
                if "# i18n: data" in lines[line - 1]:
                    continue
                new = wrap(fragment, quote) if is_f else None
                if "tr(" in fragment:
                    continue
                if new is None or check:
                    found.append((line, fragment.strip()))
                if new is not None:
                    edits.append((start + m.start(group), start + m.end(group), new))
    if check:
        return found
    for a, b, new in sorted(edits, reverse=True):
        source = source[:a] + new + source[b:]
    if edits:
        p.write_bytes(source.encode("utf-8"))
    return found


if __name__ == "__main__":
    check = "--check" in sys.argv
    status = 0
    for name in [a for a in sys.argv[1:] if a != "--check"]:
        for line, text in rewrite(name, check):
            print(f"{name}:{line}: {text}")
            status = 1
    sys.exit(status)
