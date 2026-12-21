"""Message catalogs for the parts of ArchGuard that leave the machine or face new users (15.0.4).

    ARCHGUARD_LANG=en archguard ...      # Turkish is the default

Catalogs live in locales/<lang>.json with identical keys and identical {placeholders}; a missing
key or placeholder fails the tests. ``t(key, **values)`` falls back to Turkish only for an
unknown language, never for a missing key.
"""
import json
import os
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LANGUAGES = ("tr", "en")
DEFAULT = "tr"


@lru_cache(maxsize=None)
def catalog(lang):
    return json.loads((ROOT / "locales" / f"{lang}.json").read_text(encoding="utf-8"))


def language(lang=None):
    value = (lang or os.environ.get("ARCHGUARD_LANG") or DEFAULT).split("_")[0].split("-")[0].lower()
    return value if value in LANGUAGES else DEFAULT


def t(key, lang=None, **values):
    text = catalog(language(lang))[key]
    return text.format(**values) if values else text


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


@lru_cache(maxsize=None)
def messages(lang):
    path = ROOT / "locales" / f"{lang}.messages.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def tr(text, *args, lang=None, **values):
    """A Turkish message (the key) in the active language. Positional fields follow str.format."""
    lang = language(lang)
    if lang != DEFAULT:
        text = messages(lang).get(text, text)
    return text.format(*args, **values) if (args or values) else text


def N_(text):
    """Marks a Turkish message kept in a table (labels, states); translate where it is shown: tr(TABLE[key])."""
    return text
