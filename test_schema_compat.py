"""Tur 6d: every kind of event contract change, the compatibility modes and the consumer evidence."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import archguard
import schema_compat

ROOT = Path(__file__).resolve().parent
BASE = {
    "$id": "urn:test:Order:v1", "type": "object",
    "properties": {
        "id": {"type": "string", "maxLength": 40},
        "amount": {"type": "number", "minimum": 0},
        "count": {"type": "integer"},
        "status": {"type": "string", "enum": ["NEW", "PAID"]},
        "note": {"type": "string"},
        "address": {"$ref": "#/$defs/Address"},
        "lines": {"type": "array", "items": {"type": "object", "properties": {"sku": {"type": "string"}},
                                             "required": ["sku"]}},
    },
    "required": ["id", "amount", "status", "address"],
    "$defs": {"Address": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}},
}


def kinds(old, new):
    return {(c["field"], c["change"]): c for c in schema_compat.changes(old, new)}


def edit(fn):
    new = copy.deepcopy(BASE)
    fn(new)
    return new


class ChangeKindTest(unittest.TestCase):
    def test_identical_and_cosmetic(self):
        self.assertEqual(schema_compat.changes(BASE, copy.deepcopy(BASE)), [])
        same = edit(lambda s: s["properties"]["id"].update(description="Order id", title="Id"))
        self.assertEqual(schema_compat.changes(BASE, same), [])

    def test_optional_field_added_is_compatible_in_open_schema(self):
        self.assertEqual(schema_compat.changes(BASE, edit(lambda s: s["properties"].update(extra={"type": "string"}))), [])

    def test_required_removed_and_made_optional(self):
        found = kinds(BASE, edit(lambda s: (s["required"].remove("id"), s["properties"].pop("amount"),
                                            s["required"].remove("amount"))))
        self.assertEqual(found["id", "optional"]["breaks"], ["consumers"])
        self.assertEqual(found["amount", "removed"]["breaks"], ["consumers"])

    def test_type_changes(self):
        found = kinds(BASE, edit(lambda s: (s["properties"]["id"].update(type="integer"),
                                            s["properties"]["count"].update(type="number"),
                                            s["properties"]["amount"].update(type="integer"),
                                            s["properties"]["note"].update(type=["string", "null"]))))
        self.assertEqual(found["id", "type-changed"]["breaks"], ["consumers", "replay"])
        self.assertIn("string → integer", found["id", "type-changed"]["detail"])
        self.assertEqual(found["count", "type-widened"]["breaks"], ["consumers"])
        self.assertEqual(found["amount", "type-narrowed"]["breaks"], ["replay"])
        self.assertEqual(found["note", "nullable-added"]["breaks"], ["consumers"])
        back = kinds(edit(lambda s: s["properties"]["note"].update(nullable=True)), BASE)
        self.assertIn(("note", "nullable-removed"), back)

    def test_type_change_carries_its_own_keywords(self):
        # Tur 7: number → string with a pattern is one change, not a type change plus two constraint changes.
        found = kinds(BASE, edit(lambda s: s["properties"].update(amount={"type": "string", "pattern": "^[0-9]+$"})))
        self.assertEqual(sorted(k for f, k in found if f == "amount"), ["type-changed"])
        # number → integer keeps the shared numeric keywords visible.
        found = kinds(BASE, edit(lambda s: s["properties"].update(amount={"type": "integer", "minimum": 1})))
        self.assertEqual(sorted(k for f, k in found if f == "amount"), ["constraint-tightened", "type-narrowed"])

    def test_enum_both_ways(self):
        found = kinds(BASE, edit(lambda s: s["properties"]["status"].update(enum=["NEW", "SHIPPED"])))
        self.assertEqual(found["status", "enum-narrowed"]["breaks"], ["replay"])
        self.assertIn('"PAID"', found["status", "enum-narrowed"]["detail"])
        self.assertEqual(found["status", "enum-widened"]["breaks"], ["consumers"])
        self.assertIn(("note", "enum-narrowed"), kinds(BASE, edit(lambda s: s["properties"]["note"].update(const="x"))))

    def test_constraints(self):
        found = kinds(BASE, edit(lambda s: (s["properties"]["id"].update(maxLength=20),
                                            s["properties"]["amount"].pop("minimum"),
                                            s["properties"]["note"].update(pattern="^[a-z]+$"))))
        self.assertEqual(found["id", "constraint-tightened"]["breaks"], ["replay"])
        self.assertIn("maxLength 40 → 20", found["id", "constraint-tightened"]["detail"])
        self.assertEqual(found["amount", "constraint-loosened"]["breaks"], ["consumers"])
        self.assertIn(("note", "constraint-tightened"), found)

    def test_new_required_field(self):
        found = kinds(BASE, edit(lambda s: (s["properties"].update(region={"type": "string"}),
                                            s["required"].append("region"))))
        self.assertEqual(found["region", "required-added"]["breaks"], ["replay"])

    def test_nested_ref_array_and_rename_hint(self):
        def change(s):
            s["$defs"]["Address"] = {"type": "object", "properties": {"town": {"type": "string"}}, "required": ["town"]}
            s["properties"]["lines"]["items"]["properties"]["sku"]["type"] = "integer"
        found = kinds(BASE, edit(change))
        self.assertIn("city → town", found["address.city", "removed"]["detail"])
        self.assertIn(("address.town", "required-added"), found)
        self.assertIn(("lines[].sku", "type-changed"), found)
        self.assertEqual(schema_compat.top_field("lines[].sku"), "lines")
        self.assertEqual(schema_compat.top_field("address.city"), "address")

    def test_closed_schemas(self):
        closed = edit(lambda s: s.update(additionalProperties=False))
        self.assertEqual(kinds(BASE, closed)["(root)", "closed"]["breaks"], ["replay"])
        self.assertEqual(kinds(closed, BASE)["(root)", "opened"]["breaks"], ["consumers"])
        grown = copy.deepcopy(closed)
        grown["properties"]["extra"] = {"type": "string"}
        self.assertEqual(kinds(closed, grown)["extra", "property-added"]["breaks"], ["consumers"])
        self.assertEqual(kinds(grown, closed)["extra", "property-removed"]["breaks"], ["replay"])

    def test_unsupported_constructs_are_never_silently_compatible(self):
        old = edit(lambda s: s["properties"].update(pay={"not": {"type": "string"}}))
        new = edit(lambda s: s["properties"].update(pay={"not": {"type": "number"}}))
        found = kinds(old, new)
        self.assertEqual(found["pay", "unverified"]["breaks"], ["consumers", "replay"])
        self.assertEqual(kinds(old, copy.deepcopy(old)), {})
        remote = edit(lambda s: s["properties"].update(x={"$ref": "https://example.invalid/x.json"}))
        changed = edit(lambda s: s["properties"].update(x={"$ref": "https://example.invalid/y.json"}))
        self.assertIn(("x", "unverified"), kinds(remote, changed))
        cyclic = edit(lambda s: s["$defs"].update(Loop={"$ref": "#/$defs/Loop"}) or s["properties"].update(note={"$ref": "#/$defs/Loop"}))
        self.assertIn(("note", "unverified"), kinds(BASE, cyclic))


class UnionTest(unittest.TestCase):
    CARD = {"type": "object", "properties": {"kind": {"const": "card"}, "last4": {"type": "string"}}, "required": ["kind"]}
    IBAN = {"type": "object", "properties": {"kind": {"const": "iban"}, "iban": {"type": "string"}}, "required": ["kind"]}

    def test_branches_by_discriminator(self):
        old = edit(lambda s: s["properties"].update(pay={"oneOf": [self.CARD, self.IBAN]}))
        card = copy.deepcopy(self.CARD)
        card["properties"]["last4"]["maxLength"] = 4
        wallet = {"type": "object", "properties": {"kind": {"const": "wallet"}}, "required": ["kind"]}
        new = edit(lambda s: s["properties"].update(pay={"oneOf": [card, wallet]}))
        found = kinds(old, new)
        self.assertEqual(found["pay", "variant-removed"]["detail"], 'kind="iban"')
        self.assertEqual(found["pay", "variant-removed"]["breaks"], ["replay"])
        self.assertEqual(found["pay", "variant-added"]["breaks"], ["consumers"])
        self.assertIn(('pay<kind="card">.last4', "constraint-tightened"), found)

    def test_type_branches_and_identical(self):
        old = edit(lambda s: s["properties"].update(pay={"anyOf": [{"type": "string"}, {"type": "number"}]}))
        new = edit(lambda s: s["properties"].update(pay={"anyOf": [{"type": "string"}]}))
        self.assertEqual(kinds(old, new)["pay", "variant-removed"]["detail"], "number")
        self.assertEqual(kinds(old, copy.deepcopy(old)), {})

    def test_all_of_is_merged(self):
        base = {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}
        old = edit(lambda s: s["properties"].update(pay={"allOf": [base, {"properties": {"n": {"type": "integer"}}}]}))
        new = edit(lambda s: s["properties"].update(pay={"allOf": [base, {"properties": {"n": {"type": "string"}}}]}))
        self.assertIn(("pay.n", "type-changed"), kinds(old, new))

    def test_ambiguous_branches_are_unverified(self):
        two = [{"type": "object", "properties": {"a": {"type": "string"}}}, {"type": "object", "properties": {"b": {"type": "string"}}}]
        old = edit(lambda s: s["properties"].update(pay={"oneOf": two}))
        new = edit(lambda s: s["properties"].update(pay={"oneOf": two[:1]}))
        self.assertIn(("pay", "unverified"), kinds(old, new))


class ModeTest(unittest.TestCase):
    def test_blocking_by_mode(self):
        self.assertTrue(schema_compat.blocks(["replay"], "FULL"))
        self.assertFalse(schema_compat.blocks(["replay"], "FORWARD"))
        self.assertTrue(schema_compat.blocks(["consumers"], "FORWARD"))
        self.assertFalse(schema_compat.blocks(["consumers"], "BACKWARD"))
        self.assertFalse(schema_compat.blocks(["consumers", "replay"], "NONE"))

    def test_mode_precedence(self):
        annotated = dict(BASE, **{schema_compat.ANNOTATION: "backward"})
        self.assertEqual(schema_compat.mode_of(BASE, BASE), "FULL")
        self.assertEqual(schema_compat.mode_of(annotated, BASE), "BACKWARD")
        self.assertEqual(schema_compat.mode_of(annotated, BASE, "forward"), "FORWARD")
        with self.assertRaises(ValueError):
            schema_compat.mode_of(dict(BASE, **{schema_compat.ANNOTATION: "LOOSE"}), BASE)
        # A proposal cannot lower its own bar: the published version's annotation decides.
        loosened = dict(BASE, **{schema_compat.ANNOTATION: "NONE"})
        self.assertEqual(schema_compat.mode_of(BASE, loosened), "FULL")

    def test_compare_status_and_findings(self):
        findings = []
        new = edit(lambda s: (s["properties"].update(region={"type": "string"}), s["required"].append("region")))
        self.assertEqual(archguard.compare(BASE, new, None, None, "p.json", findings), 1)
        self.assertEqual(findings[0]["change"], "required-added")
        self.assertTrue(findings[0]["blocking"])
        self.assertIn("manual", findings[0]["repair"])
        findings = []
        self.assertEqual(archguard.compare(BASE, new, None, None, "p.json", findings, mode="FORWARD"), 0)
        self.assertFalse(findings[0]["blocking"])
        self.assertEqual(findings[0]["risk"], "low")


class EvidenceTest(unittest.TestCase):
    def run_cli(self, proposed, *extra):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "proposed.json"
            path.write_text(json.dumps(proposed), encoding="utf-8")
            report = Path(folder) / "report.json"
            proc = subprocess.run([sys.executable, str(ROOT / "archguard.py"), str(ROOT / "contracts" / "payment-completed-v1.json"),
                                   str(path), "--consumers", str(ROOT / "examples" / "consumers"),
                                   "--json-out", str(report), *extra], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", cwd=ROOT)
            return proc, json.loads(report.read_text(encoding="utf-8"))

    def test_type_change_points_at_the_consumer_line(self):
        published = json.loads((ROOT / "contracts" / "payment-completed-v1.json").read_text(encoding="utf-8"))
        proposed = copy.deepcopy(published)
        proposed["properties"]["currency"]["type"] = "integer"
        proc, report = self.run_cli(proposed)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        finding, = report["findings"]
        self.assertEqual((finding["change"], finding["field"]), ("type-changed", "currency"))
        self.assertEqual({c["service"] for c in finding["consumers"]}, {"billing"})
        self.assertIn("billing", finding["impact"]["direct"])

    def test_report_only_mode_passes_but_records(self):
        published = json.loads((ROOT / "contracts" / "payment-completed-v1.json").read_text(encoding="utf-8"))
        proposed = copy.deepcopy(published)
        proposed["properties"]["currency"]["enum"] = ["EUR", "TRY"]
        proc, report = self.run_cli(proposed, "--compatibility", "none")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(report["result"], "PASSED")
        self.assertEqual(report["findings"][0]["change"], "enum-narrowed")


if __name__ == "__main__":
    unittest.main()


class NestedEvidenceTest(unittest.TestCase):
    """Tur 6e: a nested change points at the consumer lines that read that path, in every language."""

    def test_related_paths(self):
        self.assertTrue(schema_compat.related("address.city", "address.city"))
        self.assertTrue(schema_compat.related("address", "address.city"))       # the whole object is used
        self.assertTrue(schema_compat.related("Address.City", "address.city"))  # C# properties
        self.assertTrue(schema_compat.related("lines.sku", "lines[].sku"))
        self.assertTrue(schema_compat.related("pay.last4", 'pay<kind="card">.last4'))
        self.assertFalse(schema_compat.related("address.street", "address.city"))
        self.assertEqual(schema_compat.top_field('pay<kind="card">.last4'), "pay")

    def test_languages(self):
        import tempfile, textwrap
        topic = "urn:test:Order:v1"
        sources = {
            "ts/billing/handler.ts": f'''
                import {{ subscribe }} from "@archguard/events";
                subscribe("{topic}", (event: any) => {{
                  console.log(event.address.city);
                  console.log(event["address"]["street"]);
                }});''',
            "python/mailer/app.py": f'''
                from archguard.events import subscribe
                def handle(event):
                    print(event["address"]["city"], event.get("address", {{}}).get("zip"))
                subscribe("{topic}", handle)''',
            "kotlin/stock/src/L.kt": f'''
                class L {{
                    @KafkaListener(topics = ["{topic}"])
                    fun on(event: Order) {{ println(event.address?.city) }}
                }}''',
        }
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name, text in sources.items():
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(textwrap.dedent(text).lstrip(), encoding="utf-8")
            old = {"$id": topic, "type": "object", "required": ["address"], "properties": {"address": {
                "type": "object", "required": ["city"], "properties": {"city": {"type": "string"},
                                                                       "street": {"type": "string"}}}}}
            new = copy.deepcopy(old)
            new["properties"]["address"]["properties"]["city"]["type"] = "integer"
            findings = []
            archguard.compare(old, new, root / "ts", None, "p.json", findings, python_root=root / "python",
                              java_root=root / "kotlin")
            finding, = findings
            self.assertEqual(finding["field"], "address.city")
            readers = sorted((c["service"], c["field"]) for c in finding["consumers"])
            self.assertEqual(readers, [("billing", "address.city"), ("mailer", "address.city"), ("stock", "address.city")])
