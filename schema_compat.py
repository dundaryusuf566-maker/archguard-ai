"""Event contract compatibility (Tur 6d): every difference between two versions of a JSON Schema event
contract, judged the way a schema registry judges it.

Two ways a change can break:
  consumers  data written with the new schema is rejected or misread by consumers built on the old one
             (Schema Registry FORWARD): a required field may be missing, a type or an enum got wider.
  replay     data written with the old schema (stored, replayed, still in flight) is rejected by readers of the
             new one (Schema Registry BACKWARD): a new required field, a narrower type, enum or constraint.

The mode says which of the two block: FULL (both, the default), FORWARD (consumers), BACKWARD (replay), NONE
(report only). A contract chooses its own mode with "x-archguard-compatibility"; --compatibility overrides it.

Supported keywords: type (one or a list, nullable), properties, required, additionalProperties, items, enum,
const, the numeric/length/count bounds, pattern, format, local $ref (#/definitions, #/$defs), allOf of object
parts (merged), oneOf / anyOf (branches paired by a const discriminator property, a $ref name, a title or the type;
a removed branch cannot read old events, a new one reaches consumers that do not know it). A change inside keywords
outside that set (not, if/then/else, patternProperties, dependencies, tuple items, remote $ref, branches that cannot
be told apart) is never judged compatible silently: it is reported as "unverified" and blocks like a breaking change.
"""
from i18n import N_, tr
import json
import re

MODES = ("FULL", "FORWARD", "BACKWARD", "NONE")
DEFAULT_MODE = "FULL"
ANNOTATION = "x-archguard-compatibility"

KNOWN = {"oneOf", "anyOf", "allOf", "discriminator", "$id", "$schema", "$ref", "$defs", "definitions", "$comment", "title", "description", "examples",
         "default", "deprecated", "readOnly", "writeOnly", "type", "properties", "required",
         "additionalProperties", "items", "enum", "const", "nullable", "format", "pattern", "minimum", "maximum",
         "exclusiveMinimum", "exclusiveMaximum", "minLength", "maxLength", "minItems", "maxItems",
         "minProperties", "maxProperties", "uniqueItems", "multipleOf", ANNOTATION, "components",
         # added by schema_formats for Avro, AsyncAPI and Protobuf contracts
         "x-avro", "x-proto", "x-field-number", "x-removal-breaks", "x-reserved", "x-enum-default", "x-aliases",
         "x-format", "x-type", "x-channel"}
META = ("$id", ANNOTATION, "x-format", "x-type", "x-channel")
# Representations of one JSON type that differ on the wire: (family, rank). A higher rank holds more values.
SUBTYPES = {
    "x-avro": {"int": ("int", 0), "long": ("int", 1), "float": ("int", 2), "double": ("int", 3),
               "bytes": ("text", 0), "fixed": ("text", 0)},
    "x-proto": {"bool": ("varint", 0), "int32": ("varint", 1), "enum": ("varint", 1), "int64": ("varint", 2),
                "uint32": ("uvarint", 1), "uint64": ("uvarint", 2), "sint32": ("zigzag", 1), "sint64": ("zigzag", 2),
                "fixed32": ("fixed32", 1), "sfixed32": ("sfixed32", 1), "fixed64": ("fixed64", 1),
                "sfixed64": ("sfixed64", 1), "float": ("float", 1), "double": ("double", 1),
                "string": ("text", 1), "bytes": ("text", 2)},
}
LOWER = ("minimum", "exclusiveMinimum", "minLength", "minItems", "minProperties")
UPPER = ("maximum", "exclusiveMaximum", "maxLength", "maxItems", "maxProperties")
# Which JSON types a keyword constrains (Tur 7): when the type itself changes, the old type's keywords and the new
# type's keywords are part of that one change, not separate findings.
APPLIES = {"minimum": {"number", "integer"}, "exclusiveMinimum": {"number", "integer"}, "maximum": {"number", "integer"},
           "exclusiveMaximum": {"number", "integer"}, "multipleOf": {"number", "integer"},
           "minLength": {"string"}, "maxLength": {"string"}, "pattern": {"string"}, "format": {"string"},
           "minItems": {"array"}, "maxItems": {"array"}, "uniqueItems": {"array"},
           "minProperties": {"object"}, "maxProperties": {"object"}}

LABELS = {
    "removed": N_("Zorunlu alan kaldırıldı"),
    "optional": N_("Zorunlu alan isteğe bağlı oldu"),
    "required-added": N_("Yeni zorunlu alan"),
    "type-changed": N_("Tür değişti"),
    "type-narrowed": N_("Tür daraldı"),
    "type-widened": N_("Tür genişledi"),
    "nullable-added": N_("Alan boş (null) olabilir oldu"),
    "nullable-removed": N_("Boş (null) değer artık kabul edilmiyor"),
    "enum-narrowed": N_("İzin verilen değerler daraldı"),
    "enum-widened": N_("Yeni izin verilen değer"),
    "constraint-tightened": N_("Kısıt sıkılaştı"),
    "constraint-loosened": N_("Kısıt gevşedi"),
    "property-removed": N_("Alan kaldırıldı (kapalı şema)"),
    "property-added": N_("Yeni alan (eski şema kapalı)"),
    "closed": N_("Şema ek alanlara kapandı"),
    "opened": N_("Şema ek alanlara açıldı"),
    "unverified": N_("Desteklenmeyen şema yapısı değişti"),
    "field-number-changed": N_("Alan numarası değişti"),
    "field-removed": N_("Alan kaldırıldı"),
    "number-reused": N_("Alan numarası başka alana verildi"),
    "field-renamed": N_("Alan yeniden adlandırıldı (numara korundu)"),
    "variant-added": N_("Yeni seçenek (oneOf/anyOf)"),
    "variant-removed": N_("Seçenek kaldırıldı (oneOf/anyOf)"),
    "deleted": N_("Sözleşme silindi"),
}
ADVICE = {
    "removed": N_("Alanı geri ekleyin ya da sözleşmenin yeni bir sürümünü (v2) yayımlayıp tüketicileri taşıyın."),
    "optional": N_("Alanı yeniden zorunlu yapın ya da tüketicilerin eksik değeri karşıladığını kanıtlayın."),
    "required-added": N_("Alanı önce isteğe bağlı ekleyin (varsayılan değerle); eski olaylar tükenince zorunlu yapın."),
    "type-changed": N_("Eski türü koruyun; yeni tür için yeni bir alan veya sözleşme sürümü açın."),
    "type-narrowed": N_("Eski olaylarda daha geniş tür bulunabilir; türü eski haliyle bırakın."),
    "type-widened": N_("Tüketiciler yalnızca eski türü bekliyor; önce tüketicileri güncelleyin."),
    "nullable-added": N_("Tüketiciler boş değeri beklemiyor; önce tüketicileri güncelleyin ya da null eklemeyin."),
    "nullable-removed": N_("Eski olaylarda null bulunabilir; null'ı kabul etmeye devam edin."),
    "enum-narrowed": N_("Eski değerler kayıtlı olaylarda duruyor; kaldırmak yerine kullanımdan düşmüş olarak işaretleyin."),
    "enum-widened": N_("Tüketiciler yeni değeri tanımıyor; önce tüketicilerde bilinmeyen değer yolunu ekleyin."),
    "constraint-tightened": N_("Eski olaylar yeni sınırı aşabilir; sınırı yalnızca yeni bir sürümde sıkılaştırın."),
    "constraint-loosened": N_("Tüketiciler eski sınıra güveniyor; önce tüketicileri güncelleyin."),
    "property-removed": N_("Kapalı şemada eski olaylar bu alanı taşıyor; alanı isteğe bağlı olarak bırakın."),
    "property-added": N_("Eski şema ek alanları reddediyor; önce tüketicileri güncelleyin."),
    "closed": N_("Eski olaylar ek alan taşıyabilir; additionalProperties değerini geri açın."),
    "opened": N_("Eski tüketiciler ek alanları reddediyor; önce tüketicileri güncelleyin."),
    "unverified": N_("Bu yapı otomatik doğrulanmıyor; değişikliği elle inceleyin ve kararı kaydedin."),
    "field-number-changed": N_("Protobuf alanları numarayla okunur; eski numarayı geri verin."),
    "field-removed": N_("Eski tüketiciler alanın yerine varsayılan değeri alır; önce tüketicileri güncelleyin, numarayı reserved ile ayırın."),
    "number-reused": N_("Eski numarayı reserved ile ayırın; yeni alana kullanılmamış bir numara verin."),
    "field-renamed": N_("İkili biçimde uyumlu; JSON eşlemesi ve kod adları değişti, tüketici kodunu birlikte güncelleyin."),
    "variant-added": N_("Tüketiciler yeni seçeneği tanımıyor; önce tüketicilerde bilinmeyen seçenek yolunu ekleyin."),
    "variant-removed": N_("Eski olaylar bu seçeneği taşıyor; seçeneği kullanımdan düşmüş olarak bırakın."),
}
DIRECTION = {"consumers": N_("mevcut tüketicileri kırar"), "replay": N_("eski olayları okuyamaz")}


def label(kind):
    return tr(LABELS[kind]) if kind in LABELS else kind


def advice(kind):
    return tr(ADVICE[kind]) if kind in ADVICE else ""


def mode_of(base, proposed, override=None):
    """The mode that decides: --compatibility, else the published contract's annotation, else FULL."""
    mode = override or base.get(ANNOTATION) or DEFAULT_MODE
    mode = str(mode).upper()
    if mode not in MODES:
        raise ValueError(tr('Geçersiz uyumluluk kipi: {0} (FULL, FORWARD, BACKWARD veya NONE)', mode))
    return mode


def blocks(breaks, mode):
    wanted = {"FULL": {"consumers", "replay"}, "FORWARD": {"consumers"}, "BACKWARD": {"replay"}, "NONE": set()}[mode]
    return bool(set(breaks) & wanted)


def path_parts(path):
    """address.city, lines[].sku, pay<kind="card">.last4 -> the field names along the path (first letters lowered,
    so a C# property Address matches the contract's address)."""
    path = re.sub(r"<[^>]*>", "", str(path))
    return [p[:1].lower() + p[1:] for p in re.split(r"\.|\[\]|\[|\]", path) if p and not p.isdigit()]


def related(read, changed):
    """A consumer read is evidence for a changed field when one path contains the other: reading address
    is evidence for address.city (the whole object is used), and reading address.city is evidence for address."""
    a, b = path_parts(read), path_parts(changed)
    return bool(a and b) and (a[:len(b)] == b or b[:len(a)] == a)


def top_field(path):
    """The top-level property a change is under: the name the language scanners look for in consumer code."""
    return re.split(r"[.\[<]", path, maxsplit=1)[0]


class Resolver:
    def __init__(self, root):
        self.root = root

    def __call__(self, node, seen=()):
        while isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/") or ref in seen:
                return {"__unverified__": ref}
            target = self.root
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                if not isinstance(target, dict) or part not in target:
                    return {"__unverified__": ref}
                target = target[part]
            extra = {k: v for k, v in node.items() if k != "$ref"}
            node = dict(target, **extra) if isinstance(target, dict) else target
            seen = (*seen, ref)
        return node


def types_of(node):
    if not isinstance(node, dict):
        return None
    if "const" in node:
        return {kind(node["const"])}
    raw = node.get("type")
    if raw is None:
        if "properties" in node or "additionalProperties" in node or "required" in node:
            found = {"object"}
        elif "items" in node:
            found = {"array"}
        elif "enum" in node and isinstance(node["enum"], list):
            found = {kind(value) for value in node["enum"]}
        else:
            return None
    else:
        found = set(raw) if isinstance(raw, list) else {raw}
    if node.get("nullable") is True:
        found.add("null")
    return found


def kind(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    return {str: "string", list: "array", dict: "object"}.get(type(value), "string")


def covered(name, types):
    return name in types or (name == "integer" and "number" in types)


def values(node):
    if "const" in node:
        return [node["const"]]
    enum = node.get("enum")
    return enum if isinstance(enum, list) else None


def canon(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def show(types):
    return " | ".join(sorted(types)) if types else tr("her tür")


class Diff:
    def __init__(self, base, proposed):
        self.old, self.new = Resolver(base), Resolver(proposed)
        self.changes = []
        self.visited = set()

    def add(self, change, path, breaks, detail=""):
        self.changes.append({"field": path or "(root)", "change": change, "breaks": sorted(breaks), "detail": detail})

    def node(self, old, new, path, depth=0):
        if isinstance(old, dict) and isinstance(new, dict) and "$ref" in old and "$ref" in new:
            pair = (canon(old), canon(new))
            if pair in self.visited:
                return  # this pair of definitions is (being) compared already: recursive or shared types
            self.visited.add(pair)
        if canon(old) == canon(new) and '"$ref"' not in canon(old):
            return
        old, new = self.old(old), self.new(new)
        if depth > 32:
            self.add("unverified", path, {"consumers", "replay"}, tr("şema çok derin"))
            return
        if old is True or old == {}:
            old = {}
        if new is True or new == {}:
            new = {}
        if old is False or new is False or not isinstance(old, dict) or not isinstance(new, dict):
            if old != new:
                self.add("unverified", path, {"consumers", "replay"}, tr("şema değeri true/false"))
            return
        for side in (old, new):
            if "__unverified__" in side:
                self.add("unverified", path, {"consumers", "replay"}, tr("çözümlenemeyen başvuru {0}", side["__unverified__"]))
                return
        old, new = self.merge_all(old, self.old), self.merge_all(new, self.new)
        if old is None or new is None:
            self.add("unverified", path, {"consumers", "replay"}, "allOf")
            return
        if any(k in side for side in (old, new) for k in ("oneOf", "anyOf")):
            self.unions(old, new, path, depth)
            return
        strange = sorted({k for k in (*old, *new) if k not in KNOWN
                          and canon(old.get(k)) != canon(new.get(k))})
        if strange:
            self.add("unverified", path, {"consumers", "replay"}, ", ".join(strange))
        if isinstance(old.get("items"), list) or isinstance(new.get("items"), list):
            if canon(old.get("items")) != canon(new.get("items")):
                self.add("unverified", path + "[]", {"consumers", "replay"}, tr("dizi demeti (tuple)"))
        self.types(old, new, path)
        self.enum(old, new, path)
        self.bounds(old, new, path)
        both = (types_of(old) or {"object", "array"}) & (types_of(new) or {"object", "array"})
        if "object" in both and ("properties" in old or "properties" in new or "required" in old
                                 or "required" in new or "additionalProperties" in old or "additionalProperties" in new):
            self.objects(old, new, path, depth)
        if "array" in both and not isinstance(old.get("items"), list) and not isinstance(new.get("items"), list):
            self.node(old.get("items", {}), new.get("items", {}), path + "[]", depth + 1)

    def merge_all(self, node, resolve):
        """allOf of object schemas (the usual "base plus extension") as one object; None when the parts conflict
        or are not plain objects."""
        if "allOf" not in node:
            return node
        merged = {k: v for k, v in node.items() if k != "allOf"}
        props, required = dict(merged.get("properties") or {}), set(merged.get("required") or [])
        for part in node["allOf"]:
            part = resolve(part)
            if not isinstance(part, dict) or "__unverified__" in part or \
                    set(part) - {"type", "properties", "required", "title", "description", "additionalProperties"}:
                return None
            if part.get("type", "object") != "object":
                return None
            for name, schema in (part.get("properties") or {}).items():
                if name in props and canon(props[name]) != canon(schema):
                    return None
                props[name] = schema
            required |= set(part.get("required") or [])
            if "additionalProperties" in part:
                merged["additionalProperties"] = part["additionalProperties"]
        merged.update(type="object", properties=props, required=sorted(required))
        return merged

    def branches(self, node, resolve):
        """(label, schema) of each alternative of a node: its oneOf/anyOf branches, or the node itself. A branch
        that is a $ref is named by its definition (Avro record and enum names, JSON Schema $defs)."""
        found = node.get("oneOf") or node.get("anyOf")
        if found is None:
            return [(self.label(node), node)]
        out = []
        for raw in found:
            branch = resolve(raw)
            branch = self.merge_all(branch, resolve) if isinstance(branch, dict) else branch
            name = raw["$ref"].rsplit("/", 1)[-1] if isinstance(raw, dict) and "$ref" in raw else self.label(branch)
            out.append((name, branch))
        return out

    @staticmethod
    def label(branch):
        """A branch's identity: the value of a property fixed with const (a discriminator), else its title,
        else its types."""
        if not isinstance(branch, dict):
            return canon(branch)
        for name, schema in sorted((branch.get("properties") or {}).items()):
            if isinstance(schema, dict):
                fixed = values(schema)
                if fixed is not None and len(fixed) == 1:
                    return f"{name}={canon(fixed[0])}"
        if isinstance(branch.get("title"), str):
            return branch["title"]
        return show(types_of(branch) or set())

    def unions(self, old, new, path, depth):
        """oneOf / anyOf: branches are paired by discriminator, title or type; a removed branch cannot read old
        events, a new branch reaches consumers that do not know it, paired branches are compared as usual."""
        extra = set(old) | set(new)
        allowed = {"oneOf", "anyOf", "title", "description", "discriminator", "$defs", "definitions", "$schema",
                   "$comment", "examples", "default", "nullable", "type"}
        old_branches, new_branches = self.branches(old, self.old), self.branches(new, self.new)
        if extra - allowed or any(b is None for _, b in (*old_branches, *new_branches)):
            self.add("unverified", path, {"consumers", "replay"}, tr("oneOf/anyOf başka anahtarlarla"))
            return
        before = {}
        after = {}
        for name, branch in old_branches:
            before.setdefault(name, []).append(branch)
        for name, branch in new_branches:
            after.setdefault(name, []).append(branch)
        if any(len(v) > 1 for v in (*before.values(), *after.values())):
            self.add("unverified", path, {"consumers", "replay"}, tr("oneOf/anyOf dalları ayırt edilemiyor"))
            return
        for name in sorted(before.keys() - after.keys()):
            self.add("variant-removed", path, {"replay"}, name)
        for name in sorted(after.keys() - before.keys()):
            self.add("variant-added", path, {"consumers"}, name)
        for name in sorted(before.keys() & after.keys()):
            self.node(before[name][0], after[name][0], f"{path}<{name}>" if len(before) > 1 else path, depth + 1)

    def types(self, old, new, path):
        before, after = types_of(old), types_of(new)
        if before is None and after is None:
            return
        if before is None or after is None:
            # A type appeared (narrower: old data may not match) or was dropped (wider: anything may arrive).
            self.add("type-narrowed" if after is not None else "type-widened", path,
                     {"replay"} if after is not None else {"consumers"}, f"{show(before)} → {show(after)}")
            return
        lost = {t for t in before if not covered(t, after)}
        gained = {t for t in after if not covered(t, before)}
        if not lost and not gained:
            self.subtype(old, new, path)
            return
        detail = f"{show(before)} → {show(after)}"
        if lost == {"null"} and not gained:
            self.add("nullable-removed", path, {"replay"}, detail)
        elif gained == {"null"} and not lost:
            self.add("nullable-added", path, {"consumers"}, detail)
        elif lost and gained:
            self.add("type-changed", path, {"consumers", "replay"}, detail)
        elif lost:
            self.add("type-narrowed", path, {"replay"}, detail)
        else:
            self.add("type-widened", path, {"consumers"}, detail)

    def subtype(self, old, new, path):
        """Avro int/long/float/double and Protobuf wire types inside one JSON type."""
        for key, table in SUBTYPES.items():
            a, b = old.get(key), new.get(key)
            if a == b or a is None or b is None:
                continue
            detail = f"{a} → {b}"
            fa, fb = table.get(a, (a, 0)), table.get(b, (b, 0))
            if fa[0] != fb[0]:
                self.add("type-changed", path, {"consumers", "replay"}, detail)
            elif fb[1] > fa[1]:
                self.add("type-widened", path, {"consumers"}, detail)
            elif fb[1] < fa[1]:
                self.add("type-narrowed", path, {"replay"}, detail)

    def enum(self, old, new, path):
        before, after = values(old), values(new)
        if before is None and after is None:
            return
        if before is None:
            self.add("enum-narrowed", path, {"replay"}, tr("yalnızca {0}", ", ".join(map(canon, after))))
            return
        if after is None:
            self.add("enum-widened", path, {"consumers"}, tr("her değer"))
            return
        lost = [v for v in before if canon(v) not in set(map(canon, after))]
        gained = [v for v in after if canon(v) not in set(map(canon, before))]
        if lost:
            self.add("enum-narrowed", path, {"replay"}, "− " + ", ".join(map(canon, lost)))
        if gained and old.get("x-enum-default") is None:  # an Avro enum default lets old readers map new symbols
            self.add("enum-widened", path, {"consumers"}, "+ " + ", ".join(map(canon, gained)))

    def bounds(self, old, new, path):
        before, after = types_of(old), types_of(new)

        def moot(key):
            """The keyword constrains a type that only one side has: the type change already says it."""
            if before is None or after is None:
                return False
            family = lambda types: {"number" if t == "integer" else t for t in types}
            return not (family(APPLIES.get(key, set())) & family(before) & family(after))
        for key in (*LOWER, *UPPER):
            a, b = old.get(key), new.get(key)
            if a == b or isinstance(a, bool) or isinstance(b, bool) or moot(key):
                continue
            detail = f"{key} {canon(a) if a is not None else '—'} → {canon(b) if b is not None else '—'}"
            if a is None or b is None:
                tighter = a is None
            else:
                tighter = (b > a) if key in LOWER else (b < a)
            self.add("constraint-tightened" if tighter else "constraint-loosened", path,
                     {"replay"} if tighter else {"consumers"}, detail)
        for key in ("pattern", "format", "multipleOf", "uniqueItems"):
            a, b = old.get(key), new.get(key)
            if a == b or (key == "uniqueItems" and not a and not b) or moot(key):
                continue
            detail = f"{key} {canon(a) if a is not None else '—'} → {canon(b) if b is not None else '—'}"
            if a in (None, False):
                self.add("constraint-tightened", path, {"replay"}, detail)
            elif b in (None, False):
                self.add("constraint-loosened", path, {"consumers"}, detail)
            else:
                self.add("constraint-tightened", path, {"consumers", "replay"}, detail)

    def objects(self, old, new, path, depth):
        props_old = old.get("properties") if isinstance(old.get("properties"), dict) else {}
        props_new = new.get("properties") if isinstance(new.get("properties"), dict) else {}
        req_old = set(old.get("required") or [])
        req_new = set(new.get("required") or [])
        extra_old = old.get("additionalProperties", True)
        extra_new = new.get("additionalProperties", True)
        prefix = path + "." if path else ""
        props_new, req_new = self.match(props_old, props_new, req_old, req_new, prefix)
        for name in sorted(req_old - req_new):
            gone = name not in props_new
            self.add("removed" if gone else "optional", prefix + name,
                     {"consumers"} | ({"replay"} if gone and extra_new is False else set()))
        for name in sorted(req_new - req_old):
            self.add("required-added", prefix + name, {"replay"} | ({"consumers"} if extra_old is False
                                                                   and name not in props_old else set()))
        for name in sorted(props_old.keys() | props_new.keys()):
            here = prefix + name
            if name in props_old and name in props_new:
                self.node(props_old[name], props_new[name], here, depth + 1)
            elif name in props_old:
                if name in req_old:
                    continue  # already reported as removed
                number = self.old(props_old[name]).get("x-field-number") if isinstance(props_old[name], dict) else None
                if new.get("x-removal-breaks"):
                    # Protobuf: every field is optional on the wire, so an old consumer silently gets the default.
                    reserved = number is not None and number in (new.get("x-reserved") or [])
                    self.add("field-removed", here, {"consumers"},
                             tr("alan numarası {0}{1}", number, "" if reserved else tr("; reserved ile ayrılmadı")))
                elif extra_new is False:
                    self.add("property-removed", here, {"replay"})
                elif isinstance(extra_new, dict):
                    self.node(props_old[name], extra_new, here, depth + 1)
            else:
                if name in req_new and extra_old is False:
                    continue  # reported as a new required field that also breaks closed consumers
                if extra_old is False:
                    self.add("property-added", here, {"consumers"})
                elif isinstance(extra_old, dict):
                    self.node(extra_old, props_new[name], here, depth + 1)
        if canon(extra_old) != canon(extra_new):
            if extra_new is False:
                self.add("closed", path, {"replay"})
            elif extra_old is False:
                self.add("opened", path, {"consumers"})
            else:
                self.node({} if extra_old is True else extra_old, {} if extra_new is True else extra_new,
                          prefix + "*", depth + 1)
        self.renames(props_old, props_new, req_old, req_new, prefix)

    def match(self, props_old, props_new, req_old, req_new, prefix):
        """Pair fields the new version renamed: Avro aliases, and Protobuf fields that kept their number. A
        number reused for a different field, or a field whose number changed, is reported here."""
        rename = {}
        for name, node in props_new.items():
            node = self.new(node)
            if not isinstance(node, dict) or name in props_old:
                continue
            for alias in node.get("x-aliases") or []:
                if alias in props_old and alias not in props_new:
                    rename[name] = alias
        numbers_old = {self.old(n).get("x-field-number"): k for k, n in props_old.items()
                       if isinstance(self.old(n), dict) and self.old(n).get("x-field-number") is not None}
        for name, node in props_new.items():
            node = self.new(node)
            number = node.get("x-field-number") if isinstance(node, dict) else None
            if number is None:
                continue
            if name in props_old:
                before = self.old(props_old[name]).get("x-field-number")
                if before is not None and before != number:
                    self.add("field-number-changed", prefix + name, {"consumers", "replay"}, f"{before} → {number}")
                continue
            previous = numbers_old.get(number)
            if previous is None:
                continue
            old_node = {k: v for k, v in self.old(props_old[previous]).items() if k != "x-field-number"}
            new_node = {k: v for k, v in node.items() if k != "x-field-number"}
            if previous not in props_new and canon(old_node) == canon(new_node):
                rename[name] = previous
                self.add("field-renamed", prefix + previous, set(), tr("{0} → {1}, alan numarası {2}", previous, name, number))
            else:
                self.add("number-reused", prefix + name, {"consumers", "replay"},
                         tr("alan numarası {0} önce {1} idi", number, previous))
        if not rename:
            return props_new, req_new
        mapped = {rename.get(k, k): v for k, v in props_new.items()}
        return mapped, {rename.get(k, k) for k in req_new}

    def renames(self, props_old, props_new, req_old, req_new, prefix):
        """A removed and an added field of the same definition in one object reads like a rename: say so."""
        gone = [n for n in props_old if n not in props_new]
        came = [n for n in props_new if n not in props_old]
        for old_name in gone:
            match = [n for n in came if canon(self.old(props_old[old_name])) == canon(self.new(props_new[n]))]
            if len(match) == 1:
                for change in self.changes:
                    if change["field"] in (prefix + old_name, prefix + match[0]) and not change["detail"]:
                        change["detail"] = tr("olası yeniden adlandırma: {0} → {1}", old_name, match[0])


def changes(base, proposed):
    """Every difference between two contract versions; each with the field path, the kind, which side it
    breaks (consumers, replay) and a short detail."""
    diff = Diff(base, proposed)
    diff.node({k: v for k, v in base.items() if k not in META}, {k: v for k, v in proposed.items() if k not in META}, "")
    seen, unique = set(), []
    for item in diff.changes:
        key = (item["field"], item["change"], item["detail"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return sorted(unique, key=lambda item: (item["field"], item["change"]))


def describe(change):
    """One line: kind, field and detail, with which side breaks."""
    sides = ", ".join(tr(DIRECTION[s]) for s in change["breaks"]) or tr("bilgi; uyumlu")
    detail = f" ({change['detail']})" if change.get("detail") else ""
    return f"{label(change['change'])}: {change['field']}{detail} · {sides}"
