"""List the Turkish messages used in code (tr("..."), N_("...")) and those still missing in a catalog.

    python tools/i18n_catalog.py [--lang en] [--missing] [--json]
"""
import ast
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def keys():
    found = {}
    for path in sorted(list(ROOT.glob("*.py")) + list((ROOT / "tools").glob("*.py"))):
        if path.name.startswith("test_") or path.name in ("i18n.py", "i18n_wrap.py", "i18n_catalog.py"):
            continue
        tree = ast.parse(path.read_bytes().decode("utf-8"))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and getattr(node.func, "id", "") in ("tr", "N_") and node.args
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.setdefault(node.args[0].value, f"{path.relative_to(ROOT).as_posix()}:{node.lineno}")
    return found


def main(argv):
    lang = argv[argv.index("--lang") + 1] if "--lang" in argv else "en"
    path = ROOT / "locales" / f"{lang}.messages.json"
    catalog = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    found = keys()
    rows = {k: v for k, v in found.items() if k not in catalog} if "--missing" in argv else found
    if "--json" in argv:
        print(json.dumps(sorted(rows), ensure_ascii=False, indent=1))
    else:
        for key, where in rows.items():
            print(f"{where} · {key}")
        print(f"{len(found)} ileti · {lang} katalogunda eksik {sum(1 for k in found if k not in catalog)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
