"""Preview and explicitly approve a flat JSON event contract repair."""
from i18n import tr
import argparse
import codecs
import difflib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

SPACE = re.compile(r"\s*")
COLON = re.compile(r"\s*:\s*")
COMMA = re.compile(r"\s*,")


def plan(base, proposed):
    missing = [key for key in base.get("required", []) if key not in proposed.get("required", [])]
    if not missing:
        return None
    allowed = {"$id", "$schema", "title", "description", "type", "properties", "required",
               "additionalProperties"}
    if (base.get("$id") != proposed.get("$id") or any(
            set(schema) - allowed or schema.get("type") != "object"
            or not isinstance(schema.get("properties"), dict)
            or type(schema.get("additionalProperties", True)) is not bool
            for schema in (base, proposed))):
        return {"manual": tr('Karmaşık veya farklı sözleşmeler için elle inceleme gerekli.')}
    changes = []
    for key in missing:
        old = base["properties"].get(key)
        if (not isinstance(old, dict) or set(old) - {"type", "title", "description"}
                or old.get("type") not in ("string", "number", "integer", "boolean")):
            return {"manual": tr('Alan tanımı otomatik geri yükleme kapsamı dışında.')}
        restore = key not in proposed["properties"]
        if not restore and proposed["properties"][key] != old:
            return {"manual": tr('İsteğe bağlı alanın tanımı da değişmiş. Önce tanımları uzlaştırın.')}
        changes.append({"field": key, "type": old["type"], "restore": restore})
    return {"changes": changes}


def insert_fields(text, base, changes):
    # Locate top-level values with a JSON decoder, preserving unrelated bytes.
    decoder = json.JSONDecoder()
    spans = {}
    pos = text.index("{") + 1
    while True:
        start = SPACE.match(text, pos).end()
        key, end = decoder.raw_decode(text, start)
        start = COLON.match(text, end).end()
        _, end = decoder.raw_decode(text, start)
        spans[key] = (start, end)
        comma = COMMA.match(text, end)
        if not comma:
            break
        pos = comma.end()

    def encode(value):
        return json.dumps(value, ensure_ascii=True, allow_nan=False)

    edits = []
    def append(start, end, items):
        content = text[start + 1:end - 1]
        trimmed = content.rstrip()
        indent = re.match(r"\s*", content).group() or " "
        prefix = "," + indent if trimmed else ""
        edits.append((start + 1 + len(trimmed), prefix + ("," + indent).join(items)))

    fields = [encode(c["field"]) + ": " + encode(base["properties"][c["field"]])
              for c in changes if c["restore"]]
    if fields:
        append(*spans["properties"], fields)
    required = [encode(c["field"]) for c in changes]
    if "required" in spans:
        append(*spans["required"], required)
    else:
        append(text.index("{"), text.rindex("}") + 1, ['"required": [' + ", ".join(required) + "]"])
    for offset, addition in sorted(edits, reverse=True):
        text = text[:offset] + addition + text[offset:]
    return text


def run(published, target, approval=None):
    from archguard import compare, parse_contract
    if target.is_symlink() or not target.is_file() or published.samefile(target):
        raise ValueError(tr('Ayrı bir normal hedef dosyası gerekli'))
    original, before = published.read_bytes(), target.read_bytes()
    base, proposed = parse_contract(original, published), parse_contract(before, target)
    proposal = plan(base, proposed)
    if not proposal:
        if approval or base["$id"] != proposed["$id"]:
            raise ValueError(tr('Onaylanabilir bir düzeltme yok'))
        print(tr('Zorunlu alan kaybı yok.'))
        return 0
    if "manual" in proposal:
        raise ValueError(proposal["manual"])
    text = before.decode("utf-8-sig")
    updated = insert_fields(text, base, proposal["changes"])
    after = updated.encode("utf-8-sig" if before.startswith(codecs.BOM_UTF8) else "utf-8")
    digest = hashlib.sha256()
    for part in (os.fsencode(target.resolve()), original, before, after):
        digest.update(hashlib.sha256(part).digest())
    code = digest.hexdigest()
    print("\n".join(difflib.unified_diff(text.splitlines(), updated.splitlines(),
                                        fromfile=str(target), tofile=tr("Öneri"), lineterm="")))
    with tempfile.TemporaryDirectory(dir=target.parent if approval else None) as tmp:
        candidate = Path(tmp) / "candidate.json"
        candidate.write_bytes(after)
        checked = parse_contract(candidate.read_bytes(), candidate)
        expected = dict(proposed, properties=proposed["properties"].copy(),
                        required=list(proposed.get("required", [])))
        for change in proposal["changes"]:
            key = change["field"]
            expected["required"].append(key)
            if change["restore"]:
                expected["properties"][key] = base["properties"][key]
        if checked != expected:
            raise ValueError(tr('Önerilen alanlar dışında değişiklik bulundu'))
        if compare(base, checked, None, None, candidate, []):
            raise ValueError(tr('Düzeltme zorunlu alan testini geçemedi'))
        if approval is None:
            print(tr('Önizleme · dosya değişmedi. Uygulamak için aynı komuta ekleyin: --approve {0}', code))
            return 0
        if approval != code:
            raise ValueError(tr('Onay bu değişiklikle eşleşmiyor. Önizlemeyi yenileyin.'))
        shutil.copymode(target, candidate)
        if target.is_symlink() or target.read_bytes() != before or published.read_bytes() != original:
            raise ValueError(tr('Dosyalar değişti. Önizlemeyi yenileyin.'))
        os.replace(candidate, target)
    print(tr('Onaylanan düzeltme uygulandı.'))
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("published", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--approve", help=tr('Önizlemedeki SHA-256 onay kodu'))
    args = parser.parse_args()
    try:
        sys.exit(run(args.published, args.target, args.approve))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
