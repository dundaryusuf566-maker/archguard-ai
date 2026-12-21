"""Wrap the Turkish text of the browser dashboard's JavaScript in T(...), the way i18n_wrap.py does for Python.

    python tools/i18n_js.py FILE.js [...] [--check]

* A string literal with Turkish text becomes T("...").
* In a template literal, every run of text between HTML tags that holds Turkish becomes one call:
  `<small>${n} servis</small>` -> `<small>${T("{0} servis", n)}</small>`, so a translation can reorder words.
* aria-label, title, placeholder and alt values written as plain text are wrapped too.
* Skipped: object keys, comparisons (===, !==, ==, !=, case), text already inside T(...), comments, regular
  expressions, and lines marked "// i18n: data".
The English text lives in locales/en.messages.json with the Python messages (tools/i18n_catalog.py).
"""
import ast
import json
import re
import sys
from pathlib import Path

TURKISH = re.compile(r"[çğıöşüÇĞİÖŞÜ]|\b(ve|ile|veya|bir|yok|var|ihlal\w*|Erozyon|Dijital|ikiz|Katman\w*|katman\w*|"
                     r"servis\w*|Servis\w*|bulgu\w*|Bulgu\w*|bekliyor|Bekliyor|Yeni|yeni|Kapanan|kapanan|Mevcut|"
                     r"mevcut|Toplam|toplam|Neden|Kaynak|Hedef|Durum|Karar|Sahip|sahip|Etki|etki|Olay|olay|Yama|yama|"
                     r"Tarih|tarih|Rapor|rapor\w*|Ekip|ekip|bekleniyor|Katalog\w*|katalog\w*|Elle|elle|inceleme\w*|Senaryo|senaryo\w*|Puan|puan|Analiz|analiz|Kural|kural\w*|indir|ekran|Kritik\w*|kritik\w*|Standart|Potansiyel|Sahiplik|"
                     r"giderilen|Giderilen|devam|eden|belirtilmedi|deposu|derece|Olası|Uyumlu|Tam)\b")
ATTR = re.compile(r'\b(aria-label|title|placeholder|alt)="([^"$`{}]*)"')
REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^") | {""}
KEYWORDS_BEFORE = {"return", "typeof", "case", "in", "of", "else", "do", "void", "delete", "throw"}


def cook(raw):
    """The value of a template-literal piece (enough of JavaScript's escapes for this code base)."""
    out, i = [], 0
    while i < len(raw):
        c = raw[i]
        if c == "\\" and i + 1 < len(raw):
            n = raw[i + 1]
            if n == "u" and raw[i + 2:i + 3] == "{":
                end = raw.index("}", i)
                out.append(chr(int(raw[i + 3:end], 16)))
                i = end + 1
                continue
            if n == "u":
                out.append(chr(int(raw[i + 2:i + 6], 16)))
                i += 6
                continue
            out.append({"n": "\n", "t": "\t", "r": "\r", "0": "\0"}.get(n, n))
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def js_string(text):
    return json.dumps(text, ensure_ascii=False).replace("</", "<\\/")


class Lexer:
    def __init__(self, src, lines):
        self.src, self.lines, self.found = src, lines, []

    def marked(self, pos):
        line = self.src.count("\n", 0, pos)
        return "i18n: data" in self.lines[line]

    def code(self, i, stop=None):
        """Transform code from i until the closing brace of a ${...} (stop="}") or the end. Returns
        (new code, index after it)."""
        out, depth, prev = [], 0, ""  # prev: last significant token, for regex detection and context
        src = self.src
        while i < len(src):
            c = src[i]
            if stop and c == "}" and depth == 0:
                return "".join(out), i
            if c in "{([":
                depth += c == "{"
                out.append(c)
                prev, i = c, i + 1
                continue
            if c == "}":
                depth -= 1
                out.append(c)
                prev, i = c, i + 1
                continue
            if src.startswith("//", i):
                end = src.find("\n", i)
                end = len(src) if end < 0 else end
                out.append(src[i:end])
                i = end
                continue
            if src.startswith("/*", i):
                end = src.index("*/", i) + 2
                out.append(src[i:end])
                i = end
                continue
            if c in "'\"":
                end = i + 1
                while src[end] != c:
                    end += 2 if src[end] == "\\" else 1
                literal = src[i:end + 1]
                value = ast.literal_eval(literal.replace("\\/", "/"))
                out.append(self.string(literal, value, i, end + 1, prev, "".join(out)))
                prev, i = "str", end + 1
                continue
            if c == "`":
                text, i = self.template(i + 1)
                out.append(text)
                prev = "str"
                continue
            if c == "/" and (prev in REGEX_BEFORE or prev in KEYWORDS_BEFORE):
                end, klass = i + 1, False
                while True:
                    ch = src[end]
                    if ch == "\\":
                        end += 2
                        continue
                    if ch == "[":
                        klass = True
                    elif ch == "]":
                        klass = False
                    elif ch == "/" and not klass:
                        break
                    end += 1
                end += 1
                while end < len(src) and src[end].isalpha():
                    end += 1
                out.append(src[i:end])
                prev, i = "regex", end
                continue
            if c.isspace():
                out.append(c)
                i += 1
                continue
            m = re.match(r"[A-Za-z_$][\w$]*|\d[\w.]*|===|!==|==|!=|=>|&&|\|\||\?\?|\?\.|\.\.\.|.", src[i:], re.S)
            token = m.group(0)
            out.append(token)
            prev, i = token, i + len(token)
        return "".join(out), i

    def string(self, literal, value, start, end, prev, before):
        if not TURKISH.search(value) or self.marked(start):
            return literal
        if prev in ("===", "!==", "==", "!=", "case") or re.search(r"\b[TN]\(\s*$", before):
            return literal
        after = self.src[end:end + 40].lstrip()
        if after.startswith(("===", "!==", "==", "!=")):
            return literal
        if after.startswith(":") and prev in ("{", ","):
            return literal  # object key
        self.found.append((self.src.count("\n", 0, start) + 1, value))
        return f"T({js_string(value)})"

    def template(self, i):
        """Template literal starting after the backtick: returns (new literal with backticks, index after)."""
        pieces, buf, src = [], [], self.src
        start = i
        while True:
            c = src[i]
            if c == "\\":
                buf.append(src[i:i + 2])
                i += 2
            elif c == "`":
                pieces.append(("lit", "".join(buf)))
                i += 1
                break
            elif src.startswith("${", i):
                pieces.append(("lit", "".join(buf)))
                buf = []
                code, i = self.code(i + 2, stop="}")
                pieces.append(("expr", code))
                i += 1
            else:
                buf.append(c)
                i += 1
        if self.marked(start):
            return "`" + "".join(p if k == "lit" else "${" + p + "}" for k, p in pieces) + "`", i
        return "`" + self.rebuild(pieces) + "`", i

    def rebuild(self, pieces):
        """Wrap each Turkish text run between HTML tags in T(...)."""
        out, run, in_tag = [], [], False

        def flush():
            if not run:
                return
            lits = "".join(p for k, p in run if k == "lit")
            if TURKISH.search(cook(lits)) and cook(lits).strip():
                lead = re.match(r"\s*", cook(run[0][1]) if run[0][0] == "lit" else "").group(0)
                fmt, args, n = [], [], 0
                escape = any(k == "expr" for k, _ in run)  # T() formats only when it gets arguments
                for k, p in run:
                    if k == "lit":
                        fmt.append(cook(p).replace("{", "{{").replace("}", "}}") if escape else cook(p))
                    else:
                        fmt.append("{%d}" % n)
                        args.append(p.strip())
                        n += 1
                text = "".join(fmt)
                body = text[len(lead):]
                trail = re.search(r"\s*$", body).group(0)
                body = body[:len(body) - len(trail)] if trail else body
                self.found.append((0, body))
                call = "T(" + ", ".join([js_string(body)] + args) + ")"
                out.append(lead.replace("`", "\\`") + "${" + call + "}" + trail.replace("`", "\\`"))
            else:
                out.extend(p if k == "lit" else "${" + p + "}" for k, p in run)
            run.clear()

        for kind, piece in pieces:
            if kind == "expr":
                (out.append("${" + piece + "}") if in_tag else run.append((kind, piece)))
                continue
            j = 0
            while j < len(piece):
                if in_tag:
                    end = piece.find(">", j)
                    chunk = piece[j:] if end < 0 else piece[j:end + 1]
                    out.append(ATTR.sub(self.attribute, chunk))
                    if end < 0:
                        break
                    in_tag, j = False, end + 1
                    continue
                m = re.compile(r"<[A-Za-z/!]").search(piece, j)
                if not m:
                    run.append(("lit", piece[j:]))
                    break
                if m.start() > j:
                    run.append(("lit", piece[j:m.start()]))
                flush()
                in_tag, j = True, m.start()
        flush()
        return "".join(out)

    def attribute(self, m):
        if not TURKISH.search(m.group(2)):
            return m.group(0)
        self.found.append((0, m.group(2)))
        return f'{m.group(1)}="${{T({js_string(m.group(2))})}}"'


def rewrite(path, check=False):
    p = Path(path)
    raw = p.read_bytes().decode("utf-8-sig")
    crlf = raw.count("\r\n") * 2 > raw.count("\n")  # keep the file's usual line ending
    src = raw.replace("\r\n", "\n")
    lexer = Lexer(src, src.split("\n"))
    new, _ = lexer.code(0)
    if check:
        return lexer.found
    if new != src:
        p.write_bytes((new.replace("\n", "\r\n") if crlf else new).encode("utf-8"))
    return lexer.found


def keys(paths):
    """Every T("...") key in the given JavaScript files."""
    found = set()
    for path in paths:
        text = Path(path).read_text(encoding="utf-8-sig")
        for m in re.finditer(r'\b[TN]\(("(?:[^"\\]|\\.)*")', text):
            found.add(json.loads(m.group(1)))
        for m in re.finditer(r'data-i18n(?:-label|-title)?="([^"]*)"', text):
            found.add(m.group(1))
    return found


if __name__ == "__main__":
    check = "--check" in sys.argv
    files = [a for a in sys.argv[1:] if a != "--check"]
    total = 0
    for name in files:
        found = rewrite(name, check)
        total += len(found)
        if check:
            for line, text in found:
                print(f"{name}:{line}: {text[:80]}")
        else:
            print(f"{name}: {len(found)}")
    sys.exit(1 if check and total else 0)
