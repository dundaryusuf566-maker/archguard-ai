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
