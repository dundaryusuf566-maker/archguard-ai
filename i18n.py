"""Message catalogs for the parts of ArchGuard that leave the machine or face new users (15.0.4).

    ARCHGUARD_LANG=tr archguard ...      # English is the default

Catalogs live in locales/<lang>.json with identical keys and identical {placeholders}; a missing
key or placeholder fails the tests. ``t(key, **values)`` falls back to English only for an
unknown language, never for a missing key. The messages in the code are written in Turkish (SOURCE) and
translated by ``tr``; that says nothing about which language is shown.
"""
import json
import os
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LANGUAGES = ("tr", "en")
DEFAULT = "en"
SOURCE = "tr"  # the language the messages in the code are written in


@lru_cache(maxsize=None)
def catalog(lang):
    return json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))


def language(lang=None):
    value = (lang or os.environ.get("ARCHGUARD_LANG") or DEFAULT).split("_")[0].split("-")[0].lower()
    return value if value in LANGUAGES else DEFAULT


def t(key, lang=None, **values):
    text = catalog(language(lang))[key]
    return text.format(**values) if values else text


def percent(value, lang=None):
    """A percentage written the local way: %42 in Turkish, 42% in English."""
    return f"%{value}" if language(lang) == "tr" else f"{value}%"


def safe_console(streams=None):
    """Never crash on a console or pipe that cannot show Turkish letters (e.g. cp1252 on a Windows CI
    runner): pipes and files get UTF-8, an interactive console keeps its encoding and replaces what it
    cannot show."""
    import sys
    for stream in streams or (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").replace("-", "").lower()
        if encoding == "utf8" or not hasattr(stream, "reconfigure"):
            continue
        try:
            if stream.isatty():
                stream.reconfigure(errors="replace")
            else:
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def _running_a_command():
    """True when the program being run is one of ArchGuard's own scripts (not a host that imports a module)."""
    import sys
    main = getattr(sys.modules.get("__main__"), "__file__", None)
    try:
        return bool(main) and Path(main).resolve().is_relative_to(ROOT)
    except (OSError, ValueError):
        return False


if _running_a_command():
    safe_console()  # every command writes UTF-8 to pipes and files, whatever the Windows code page


@lru_cache(maxsize=None)
def messages(lang):
    path = ROOT / "locales" / f"{lang}.messages.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def tr(text, *args, lang=None, **values):
    """A Turkish message (the key) in the active language. Positional fields follow str.format."""
    lang = language(lang)
    if lang != SOURCE:
        text = messages(lang).get(text, text)
        if "||" in text:  # "{0} file||{0} files": the first form only when the first argument is 1
            one, many = text.split("||", 1)
            text = one if args and str(args[0]) == "1" else many
    return text.format(*args, **values) if (args or values) else text


def N_(text):
    """Marks a Turkish message kept in a table (labels, states); translate where it is shown: tr(TABLE[key])."""
    return text


def page_messages(template, script):
    """The build language and the English text of every T(...) / data-i18n key of a browser page (ui_i18n.js)."""
    keys = {json.loads(m.group(1)) for m in re.finditer(r'\b[TN]\(("(?:[^"\\]|\\.)*")', script)}
    keys |= set(re.findall(r'data-i18n(?:-label|-title)?="([^"]*)"', template))
    english = messages("en")
    table = {key: english[key] for key in sorted(keys) if key in english}
    return json.dumps(dict(lang=language(), messages=table), ensure_ascii=False).replace("<", r"\u003c")


def page_script(template, *sources):
    """ui_i18n.js followed by the page's own scripts, with the page's messages filled in."""
    root = Path(__file__).resolve().parent
    script = "\n".join((root / name).read_text(encoding="utf-8-sig") for name in ("ui_i18n.js", *sources))
    return script.replace('/*I18N*/{lang:"tr",messages:{}}', page_messages(template, script), 1)
