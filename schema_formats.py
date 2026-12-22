"""Event contracts in four formats (Tur 6d), all turned into the JSON Schema form schema_compat compares.

  JSON Schema  *.json with "$id" (as before)
  Avro         *.avsc, or *.json whose top level is an Avro record; the event id is the record's full name
               (namespace.name) unless the record carries "x-archguard-id". Fields without a default are
               required; field aliases count as a rename, an enum default lets old readers take new symbols.
  AsyncAPI     2.x and 3.x documents (*.yaml, *.yml, *.json with "asyncapi"); one contract per message of a
               channel, the event id is the channel name (2.x) or address (3.x), "#message" when a channel has
               several messages, unless the message carries "x-archguard-id". JSON Schema and Avro payloads.
  Protobuf     *.proto; one contract per top-level message that no other message in the same files uses; the
               event id is the full message name unless topics maps it. Field numbers are kept: a changed number,
               a reused number and a removed field are judged the way the wire format reads them.

topics maps a type name (Avro full name, Protobuf full name) to the topic the code publishes it on, so the
consumer evidence finds the code (archguard.json "contracts": {"topics": {...}}).
"""
from i18n import tr
import json
import re
import tempfile
from pathlib import Path, PurePosixPath

CONTRACT_SUFFIXES = (".json", ".avsc", ".proto", ".yaml", ".yml")


def unique_keys(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError(tr('Yinelenen JSON anahtarı'))
    return result


def kind_of(path, data):
    """json-schema, avro, asyncapi, protobuf, or None for a file that is not an event contract."""
    suffix = PurePosixPath(str(path)).suffix.lower()
    if suffix == ".proto":
        return "protobuf"
    if suffix == ".avsc":
        return "avro"
    text = data.decode("utf-8-sig", errors="replace")
    if suffix in (".yaml", ".yml"):
        return "asyncapi" if re.search(r"(?m)^asyncapi\s*:", text) else None
    if suffix == ".json":
        head = text.lstrip()[:4096]
        if re.search(r'"asyncapi"\s*:', head):
            return "asyncapi"
        try:
            doc = json.loads(text)
        except ValueError:
            return "json-schema"  # parse_contract reports the error
        if isinstance(doc, dict) and doc.get("type") in ("record", "error") and "fields" in doc:
            return "avro"
        return "json-schema"
    return None


# ---------------------------------------------------------------- Avro

AVRO_PRIMITIVE = {
    "null": {"type": "null"}, "boolean": {"type": "boolean"}, "int": {"type": "integer", "x-avro": "int"},
    "long": {"type": "integer", "x-avro": "long"}, "float": {"type": "number", "x-avro": "float"},
    "double": {"type": "number", "x-avro": "double"}, "bytes": {"type": "string", "x-avro": "bytes"},
    "string": {"type": "string"},
}


class Avro:
    def __init__(self):
        self.defs = {}

    def full(self, name, namespace):
        return name if "." in name or not namespace else f"{namespace}.{name}"

    def convert(self, schema, namespace=""):
        if isinstance(schema, str):
            if schema in AVRO_PRIMITIVE:
                return dict(AVRO_PRIMITIVE[schema])
            name = self.full(schema, namespace)
            if name not in self.defs:
                raise ValueError(tr('Avro: tanımsız tür {0}', name))
            return {"$ref": "#/$defs/" + name}
        if isinstance(schema, list):
            return self.union(schema, namespace)
        if not isinstance(schema, dict) or "type" not in schema:
            raise ValueError(tr('Avro: geçersiz şema'))
        kind = schema["type"]
        if isinstance(kind, (list, dict)) or (isinstance(kind, str) and kind not in
                                              ("record", "error", "enum", "fixed", "array", "map")):
            node = self.convert(kind, namespace)
            if schema.get("logicalType"):
                node = dict(node, format=schema["logicalType"])
            return node
        if kind == "array":
            return {"type": "array", "items": self.convert(schema["items"], namespace)}
        if kind == "map":
            return {"type": "object", "additionalProperties": self.convert(schema["values"], namespace)}
        space = schema.get("namespace", namespace) if "." not in schema.get("name", "") else \
            schema["name"].rsplit(".", 1)[0]
        name = self.full(schema["name"], space)
        if name in self.defs:
            raise ValueError(tr('Avro: tür iki kez tanımlandı: {0}', name))
        if kind == "enum":
            node = {"type": "string", "enum": list(schema["symbols"])}
            if "default" in schema:
                node["x-enum-default"] = schema["default"]
        elif kind == "fixed":
            node = {"type": "string", "x-avro": "fixed", "minLength": schema["size"], "maxLength": schema["size"]}
        else:
            self.defs[name] = {}  # recursive references resolve to the same name
            props, required = {}, []
            for field in schema["fields"]:
                prop = self.convert(field["type"], space)
                if field.get("aliases"):
                    prop = dict(prop, **{"x-aliases": list(field["aliases"])})
                if field.get("doc"):
                    prop = dict(prop, description=field["doc"])
                props[field["name"]] = prop
                if "default" not in field:
                    required.append(field["name"])
            node = {"type": "object", "properties": props, "required": required}
        self.defs[name] = node
        return {"$ref": "#/$defs/" + name}

    def union(self, branches, namespace):
        nodes = [self.convert(b, namespace) for b in branches]
        null = any(n == {"type": "null"} for n in nodes)
        rest = [n for n in nodes if n != {"type": "null"}]
        if len(rest) == 1:
            node = dict(rest[0])
            if null:
                node["nullable"] = True
            return node
        if rest and all(set(n) <= {"type", "x-avro"} for n in rest):
            types = sorted({n["type"] for n in rest} | ({"null"} if null else set()))
            return {"type": types}
        return {"oneOf": nodes}


def avro_contracts(data, path, topics=None):
    doc = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique_keys)
    roots = doc if isinstance(doc, list) else [doc]
    contracts = {}
    for root in roots:
        if not isinstance(root, dict) or root.get("type") not in ("record", "error"):
            continue
        avro = Avro()
        ref = avro.convert(root)
        name = ref["$ref"].split("/")[-1]
        body = avro.defs[name]
        key = root.get("x-archguard-id") or (topics or {}).get(name) or name
        contract = dict(body, **{"$id": key, "$defs": avro.defs, "x-format": "avro", "x-type": name})
        for extra in ("x-archguard-compatibility",):
            if extra in root:
                contract[extra] = root[extra]
        contracts[key] = contract
    if not contracts:
        raise ValueError(tr('{0}: Avro kaydı (record) bulunamadı', path))
    return contracts


# ---------------------------------------------------------------- AsyncAPI

def yaml_load(text):
    from api_analysis import dependencies
    yaml = dependencies()[1]

    class Loader(yaml.SafeLoader):
        pass

    def mapping(loader, node, deep=False):
        keys = [loader.construct_object(k, deep=deep) for k, _ in node.value]
        if len(keys) != len(set(map(str, keys))):
            raise ValueError(tr('Yinelenen YAML anahtarı'))
        return loader.construct_mapping(node, deep=deep)
    Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    return yaml.load(text, Loader=Loader)


def pointer(doc, ref):
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return None
    node = doc
    for part in ref[2:].split("/"):
        part = part.replace("~1", "/").replace("~0", "~")
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


def follow(doc, node):
    seen = set()
    while isinstance(node, dict) and "$ref" in node and node["$ref"] not in seen:
        seen.add(node["$ref"])
        target = pointer(doc, node["$ref"])
        if target is None:
            return node
        node = target
    return node


def asyncapi_contracts(data, path, topics=None):
    text = data.decode("utf-8-sig")
    doc = json.loads(text, object_pairs_hook=unique_keys) if PurePosixPath(str(path)).suffix == ".json" else yaml_load(text)
    if not isinstance(doc, dict) or "asyncapi" not in doc:
        raise ValueError(tr('{0}: AsyncAPI belgesi değil', path))
    version = str(doc["asyncapi"])
    found = []  # (channel id, message name, message)
    channels = doc.get("channels") or {}
    if version.startswith("2."):
        for name, channel in channels.items():
            channel = follow(doc, channel) or {}
            for op in ("publish", "subscribe"):
                message = follow(doc, (channel.get(op) or {}).get("message"))
                if not isinstance(message, dict):
                    continue
                options = message.get("oneOf") or [message]
                for option in options:
                    ref = option.get("$ref", "") if isinstance(option, dict) else ""
                    option = follow(doc, option)
                    label = option.get("name") or ref.rsplit("/", 1)[-1] or op
                    found.append((name, label, option))
    elif version.startswith("3."):
        for key, channel in channels.items():
            channel = follow(doc, channel) or {}
            address = channel.get("address") or key
            for label, message in (channel.get("messages") or {}).items():
                found.append((address, label, follow(doc, message)))
    else:
        raise ValueError(tr('{0}: desteklenmeyen AsyncAPI sürümü {1}', path, version))
    per_channel = {}
    for channel, label, message in found:
        per_channel.setdefault(channel, {})
        per_channel[channel].setdefault(label, message)
    contracts = {}
    for channel, messages in per_channel.items():
        for label, message in messages.items():
            if not isinstance(message, dict) or "payload" not in message:
                continue
            key = message.get("x-archguard-id") or (channel if len(messages) == 1 else f"{channel}#{label}")
            payload, fmt = message["payload"], message.get("schemaFormat", "")
            if isinstance(payload, dict) and "schemaFormat" in payload and "schema" in payload:  # 3.x multi format
                fmt, payload = payload["schemaFormat"], payload["schema"]
            if "avro" in str(fmt):
                avro = Avro()
                ref = avro.convert(follow(doc, payload))
                body = avro.defs[ref["$ref"].split("/")[-1]]
                contract = dict(body, **{"$defs": avro.defs})
            else:
                payload = follow(doc, payload)
                if not isinstance(payload, dict):
                    continue
                contract = dict(payload)
                # Local references point into the whole document; carry the parts they can reach.
                for part in ("components", "definitions", "$defs"):
                    if part in doc and part not in contract:
                        contract[part] = doc[part]
            contract.update({"$id": key, "x-format": "asyncapi", "x-channel": channel})
            if "x-archguard-compatibility" in message:
                contract["x-archguard-compatibility"] = message["x-archguard-compatibility"]
            if key in contracts:
                raise ValueError(tr('{0}: yinelenen sözleşme kimliği {1}', path, key))
            contracts[key] = contract
    if not contracts:
        raise ValueError(tr('{0}: AsyncAPI belgesinde yükü olan ileti yok', path))
    return contracts


# ---------------------------------------------------------------- Protobuf

SCALAR = {1: ("number", "double"), 2: ("number", "float"), 3: ("integer", "int64"), 4: ("integer", "uint64"),
          5: ("integer", "int32"), 6: ("integer", "fixed64"), 7: ("integer", "fixed32"), 8: ("boolean", "bool"),
          9: ("string", "string"), 12: ("string", "bytes"), 13: ("integer", "uint32"), 15: ("integer", "sfixed32"),
          16: ("integer", "sfixed64"), 17: ("integer", "sint32"), 18: ("integer", "sint64")}


def protobuf_contracts(files, wanted, topics=None):
    """files: every .proto of the folder (relative path -> bytes), so imports compile; wanted: the paths whose
    messages become contracts."""
    from api_analysis import dependencies
    _, _, protoc, pb = dependencies()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "src"
        for name, data in files.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        out = Path(tmp) / "set.bin"
        builtin = Path(protoc.__file__).parent / "_proto"
        if protoc.main(["protoc", f"-I{root}", f"-I{builtin}", "--include_imports",
                        f"--descriptor_set_out={out}", *sorted(files)]):
            raise ValueError(tr('Protobuf tanımı veya import yolu geçersiz'))
        fds = pb.FileDescriptorSet.FromString(out.read_bytes())
    messages, enums, origin, used = {}, {}, {}, set()

    def collect(prefix, file_name, msgs, enum_types):
        for enum in enum_types:
            enums[prefix + "." + enum.name] = enum
        for msg in msgs:
            name = prefix + "." + msg.name
            messages[name] = msg
            origin[name] = file_name
            collect(name, file_name, msg.nested_type, msg.enum_type)
    for proto in fds.file:
        collect("." + proto.package if proto.package else "", proto.name, proto.message_type, proto.enum_type)
    for name, msg in messages.items():
        for field in msg.field:
            if field.type == 11:
                used.add(field.type_name)
        for nested in msg.nested_type:
            used.add(name + "." + nested.name)

    defs = {}

    def node_for(field):
        if field.type == 11:
            entry = messages.get(field.type_name)
            if entry is not None and entry.options.map_entry:
                return {"type": "object", "additionalProperties": node_for(entry.field[1])}
            convert(field.type_name)
            node = {"$ref": "#/$defs/" + field.type_name.lstrip(".")}
        elif field.type == 14:
            enum = enums[field.type_name]
            node = {"type": "string", "enum": [v.name for v in enum.value], "x-proto": "enum"}
        else:
            kind, proto = SCALAR[field.type]
            node = {"type": kind, "x-proto": proto}
        return node

    def convert(name):
        key = name.lstrip(".")
        if key in defs:
            return
        defs[key] = {}
        msg = messages[name]
        props, required = {}, []
        for field in msg.field:
            node = node_for(field)
            if field.label == 3 and not (field.type == 11 and messages.get(field.type_name) is not None
                                         and messages[field.type_name].options.map_entry):
                node = {"type": "array", "items": node}
            node = dict(node, **{"x-field-number": field.number})
            props[field.name] = node
            if field.label == 2:
                required.append(field.name)
        reserved = sorted({n for r in msg.reserved_range for n in range(r.start, r.end)} if
                          sum(r.end - r.start for r in msg.reserved_range) < 10000 else set())
        defs[key] = {"type": "object", "properties": props, "required": required, "x-removal-breaks": True,
                     "x-reserved": reserved}

    contracts = {}
    wanted_files = set(wanted)
    for name in sorted(messages):
        if origin[name] not in wanted_files or name in used or messages[name].options.map_entry:
            continue
        convert(name)
        key = name.lstrip(".")
        event = (topics or {}).get(key) or key
        contracts[event] = dict(defs[key], **{"$id": event, "$defs": defs, "x-format": "protobuf", "x-type": key,
                                              "x-file": origin[name]})
    return contracts


# ---------------------------------------------------------------- folder loading

def load_files(files, wanted=None, topics=None, parse_json=None):
    """files: relative path -> bytes for every contract file of a folder (one revision). wanted: the paths
    whose contracts are returned (all by default). Returns {event id: (path, contract)}."""
    wanted = set(files) if wanted is None else set(wanted)
    contracts = {}

    def add(path, found):
        for key, contract in found.items():
            if key in contracts:
                raise ValueError(tr('{0}: değişen şemalarda yinelenen kimlik: {1}', path, key))
            contracts[key] = path, contract
    protos = {p: d for p, d in files.items() if p.lower().endswith(".proto")}
    if protos and wanted & set(protos):
        for key, contract in protobuf_contracts(protos, wanted & set(protos), topics).items():
            add(contract.pop("x-file"), {key: contract})
    for path in sorted(wanted):
        if path in protos:
            continue
        data = files[path]
        kind = kind_of(path, data)
        if kind == "json-schema":
            schema = parse_json(data, path)
            add(path, {schema["$id"]: schema})
        elif kind == "avro":
            add(path, avro_contracts(data, path, topics))
        elif kind == "asyncapi":
            add(path, asyncapi_contracts(data, path, topics))
    return contracts
