"""Tur 6d: Avro, AsyncAPI and Protobuf event contracts, judged by the same compatibility engine."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import schema_compat
import schema_formats

ROOT = Path(__file__).resolve().parent


def avro(*fields, **extra):
    return json.dumps(dict({"type": "record", "name": "PaymentCompleted", "namespace": "com.acme",
                            "fields": list(fields)}, **extra)).encode()


def diff(files_old, files_new, **kw):
    old, new = schema_formats.load_files(files_old, **kw), schema_formats.load_files(files_new, **kw)
    result = {}
    for key in old.keys() & new.keys():
        for change in schema_compat.changes(old[key][1], new[key][1]):
            result[change["field"], change["change"]] = change
    return old, new, result


def needs_api_parsers(test):
    from api_analysis import dependencies
    try:
        dependencies()
    except ValueError as exc:
        test.skipTest(str(exc))


class AvroTest(unittest.TestCase):
    def test_identity_required_and_topics(self):
        data = avro({"name": "id", "type": "string"}, {"name": "note", "type": ["null", "string"], "default": None})
        (key, (path, contract)), = schema_formats.load_files({"p.avsc": data}).items()
        self.assertEqual((key, path), ("com.acme.PaymentCompleted", "p.avsc"))
        self.assertEqual(contract["required"], ["id"])
        self.assertEqual(contract["properties"]["note"]["nullable"], True)
        mapped = schema_formats.load_files({"p.avsc": data}, topics={"com.acme.PaymentCompleted": "payments"})
        self.assertEqual(list(mapped), ["payments"])
        named = schema_formats.load_files({"p.json": avro({"name": "id", "type": "string"}, **{"x-archguard-id": "pay"})})
        self.assertEqual(list(named), ["pay"])

    def test_avro_rules(self):
        old = avro({"name": "id", "type": "string"}, {"name": "amount", "type": "int"},
                   {"name": "currency", "type": "string"},
                   {"name": "kind", "type": {"type": "enum", "name": "Kind", "symbols": ["A", "B"], "default": "A"}},
                   {"name": "tags", "type": {"type": "array", "items": "string"}, "default": []})
        new = avro({"name": "id", "type": "string"}, {"name": "amount", "type": "long"},
                   {"name": "currencyCode", "type": "string", "aliases": ["currency"]},
                   {"name": "kind", "type": {"type": "enum", "name": "Kind", "symbols": ["A", "B", "C"], "default": "A"}},
                   {"name": "region", "type": "string"})
        _, _, found = diff({"p.avsc": old}, {"p.avsc": new})
        self.assertEqual(found["amount", "type-widened"]["breaks"], ["consumers"])
        self.assertEqual(found["region", "required-added"]["breaks"], ["replay"])
        # an alias is a rename, a removed field with a default and an enum with a default are compatible
        self.assertEqual(set(found), {("amount", "type-widened"), ("region", "required-added")})

    def test_recursive_record(self):
        tree = {"type": "record", "name": "Node", "fields": [
            {"name": "value", "type": "int"},
            {"name": "children", "type": {"type": "array", "items": "Node"}, "default": []}]}
        data = json.dumps(tree).encode()
        _, _, same = diff({"t.avsc": data}, {"t.avsc": data})
        self.assertEqual(same, {})
        tree["fields"][0]["type"] = "string"
        _, _, found = diff({"t.avsc": data}, {"t.avsc": json.dumps(tree).encode()})
        self.assertIn(("value", "type-changed"), found)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            schema_formats.load_files({"p.avsc": b'{"type": "record", "name": "X", "fields": [{"name": "a", "type": "Missing"}]}'})


class AsyncApiTest(unittest.TestCase):
    V3 = """asyncapi: 3.0.0
info: {title: Orders, version: 1.0.0}
channels:
  shipped:
    address: orders.shipped
    messages:
      OrderShipped: {$ref: '#/components/messages/OrderShipped'}
components:
  messages:
    OrderShipped:
      payload: {$ref: '#/components/schemas/Shipped'}
  schemas:
    Shipped:
      type: object
      required: [orderId]
      properties:
        orderId: {type: string}
        carrier: {$ref: '#/components/schemas/Carrier'}
    Carrier: {type: string, enum: [UPS, DHL]}
"""

    def test_v3_channel_address_and_component_refs(self):
        needs_api_parsers(self)
        new = self.V3.replace("enum: [UPS, DHL]", "enum: [UPS]")
        old, _, found = diff({"a.yaml": self.V3.encode()}, {"a.yaml": new.encode()})
        self.assertEqual(list(old), ["orders.shipped"])
        self.assertEqual(found["carrier", "enum-narrowed"]["breaks"], ["replay"])

    def test_v2_publish_messages(self):
        needs_api_parsers(self)
        doc = {"asyncapi": "2.6.0", "info": {"title": "x", "version": "1"},
               "channels": {"payments": {"publish": {"message": {"oneOf": [
                   {"name": "Completed", "payload": {"type": "object", "properties": {"id": {"type": "string"}},
                                                     "required": ["id"]}},
                   {"name": "Failed", "payload": {"type": "object", "properties": {"code": {"type": "integer"}}}}]}}}}}
        found = schema_formats.load_files({"a.json": json.dumps(doc).encode()})
        self.assertEqual(sorted(found), ["payments#Completed", "payments#Failed"])

    def test_not_asyncapi_yaml_is_ignored(self):
        self.assertEqual(schema_formats.load_files({"values.yaml": b"replicas: 2\n"}), {})


class ProtobufTest(unittest.TestCase):
    V1 = b"""syntax = "proto3";
package acme.v1;
message Line { string sku = 1; int32 qty = 2; }
message OrderPlaced {
  string order_id = 1; int64 total = 2; repeated Line lines = 3; string note = 4; string coupon = 9;
  enum Status { NEW = 0; PAID = 1; } Status status = 5; map<string, string> labels = 6;
}
"""
    V2 = b"""syntax = "proto3";
package acme.v1;
message Line { string sku = 1; int64 qty = 2; }
message OrderPlaced {
  string id = 1; int32 total = 2; repeated Line lines = 3; reserved 4; bool coupon = 10; bool gift = 9;
  enum Status { NEW = 0; PAID = 1; } Status status = 5; map<string, string> labels = 6; string channel = 11;
}
"""

    def test_wire_rules(self):
        needs_api_parsers(self)
        old, _, found = diff({"o.proto": self.V1}, {"o.proto": self.V2})
        self.assertEqual(list(old), ["acme.v1.OrderPlaced"])  # Line is used by another message, not an event
        self.assertEqual(found["order_id", "field-renamed"]["breaks"], [])
        self.assertEqual(found["total", "type-narrowed"]["breaks"], ["replay"])
        self.assertEqual(found["lines[].qty", "type-widened"]["breaks"], ["consumers"])
        self.assertIn("4", found["note", "field-removed"]["detail"])
        self.assertEqual(found["coupon", "field-number-changed"]["breaks"], ["consumers", "replay"])
        self.assertIn(("gift", "number-reused"), found)
        self.assertNotIn(("channel", "required-added"), found)

    def test_imports_and_topics(self):
        needs_api_parsers(self)
        files = {"common/money.proto": b'syntax = "proto3"; package acme.common; message Money { int64 units = 1; }',
                 "pay.proto": b'syntax = "proto3"; package acme.pay; import "common/money.proto";'
                              b' message Paid { acme.common.Money amount = 1; }'}
        found = schema_formats.load_files(files, ["pay.proto"], topics={"acme.pay.Paid": "payments.paid"})
        self.assertEqual(list(found), ["payments.paid"])
        self.assertEqual(found["payments.paid"][0], "pay.proto")


class CommandLineTest(unittest.TestCase):
    def run_cli(self, *args, cwd=ROOT):
        return subprocess.run([sys.executable, str(ROOT / "archguard.py"), *args], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", cwd=cwd)

    def test_avro_files_and_report(self):
        with tempfile.TemporaryDirectory() as folder:
            base, proposed, report = (Path(folder) / n for n in ("v1.avsc", "v2.avsc", "r.json"))
            base.write_bytes(avro({"name": "id", "type": "string"}))
            proposed.write_bytes(avro({"name": "id", "type": "int"}))
            proc = self.run_cli(str(base), str(proposed), "--json-out", str(report))
            self.assertEqual(proc.returncode, 1, proc.stderr)
            finding, = json.loads(report.read_text(encoding="utf-8"))["findings"]
            self.assertEqual((finding["contract"], finding["change"]), ("com.acme.PaymentCompleted", "type-changed"))

    def test_pull_request_reads_avro(self):
        with tempfile.TemporaryDirectory() as folder:
            repo = Path(folder)

            def git(*args):
                subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], cwd=repo, check=True, capture_output=True)
            git("init", "-b", "main")
            (repo / "contracts").mkdir()
            (repo / "contracts" / "pay.avsc").write_bytes(avro({"name": "id", "type": "string"}))
            (repo / "contracts" / "values.yaml").write_text("replicas: 1\n", encoding="utf-8")
            git("add", "-A")
            git("commit", "-m", "v1")
            git("checkout", "-b", "feature")
            (repo / "contracts" / "pay.avsc").write_bytes(avro({"name": "id", "type": "string"},
                                                               {"name": "region", "type": "string"}))
            (repo / "contracts" / "values.yaml").write_text("replicas: 2\n", encoding="utf-8")
            git("commit", "-am", "v2")
            proc = self.run_cli("pr", "--base", "main", "--repo", str(repo), "--json-out", str(repo / "r.json"), cwd=repo)
            self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
            finding, = json.loads((repo / "r.json").read_text(encoding="utf-8"))["findings"]
            self.assertEqual((finding["field"], finding["change"]), ("region", "required-added"))


if __name__ == "__main__":
    unittest.main()
