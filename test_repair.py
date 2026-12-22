import codecs
import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import repair
from archguard import parse_contract


class RepairTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name) / "published.json"
        self.target = self.base.with_name("proposed.json")
        examples = Path(__file__).parent / "examples"
        for file in (self.base, self.target):
            file.write_bytes((examples / file.name).read_bytes())
        self.output = io.StringIO()
        capture = contextlib.redirect_stdout(self.output)
        capture.__enter__()
        self.addCleanup(capture.__exit__, None, None, None)

    def preview(self):
        before = self.target.read_bytes()
        self.assertEqual(repair.run(self.base, self.target), 0)
        self.assertEqual(before, self.target.read_bytes())
        return re.search(r"--approve ([a-f0-9]{64})", self.output.getvalue())[1]

    def test_approval_and_idempotence(self):
        code = self.preview()
        self.assertIn("+    \"currency\"", self.output.getvalue())
        repair.run(self.base, self.target, code)
        self.assertEqual(json.loads(self.target.read_bytes()), json.loads(self.base.read_bytes()))
        fixed = self.target.read_bytes()
        self.assertEqual(repair.run(self.base, self.target), 0)
        self.assertEqual(fixed, self.target.read_bytes())

    def test_stale_or_wrong_target(self):
        code = self.preview()
        copy = self.target.with_name("other.json")
        copy.write_bytes(self.target.read_bytes())
        with self.assertRaises(ValueError):
            repair.run(self.base, copy, code)
        for file in (self.base, self.target):
            old = file.read_bytes()
            file.write_bytes(old + b" ")
            before = self.target.read_bytes()
            with self.assertRaises(ValueError):
                repair.run(self.base, self.target, code)
            self.assertEqual(self.target.read_bytes(), before)
            file.write_bytes(old)

    def test_optional_missing_required_and_preserved_format(self):
        schema = json.loads(self.base.read_bytes())
        del schema["required"]
        schema["properties"]["extra"] = {"type": "number"}
        original = codecs.BOM_UTF8 + json.dumps(schema, indent=4).replace("\n", "\r\n").encode()
        self.target.write_bytes(original)
        repair.run(self.base, self.target, self.preview())
        result = self.target.read_bytes()
        self.assertTrue(result.startswith(original.rstrip()[:-3]))
        self.assertEqual(json.loads(result)["properties"], schema["properties"])
        self.assertEqual(json.loads(result)["required"], ["paymentId", "currency"])

    def test_empty_arrays_and_unusual_names(self):
        schema = json.loads(self.base.read_bytes())
        name = 'a/"~}'
        schema["properties"][name] = {"type": "integer"}
        schema["required"].append(name)
        self.base.write_text(json.dumps(schema), encoding="utf-8")
        self.target.write_text(json.dumps(dict(schema, properties={}, required=[])), encoding="utf-8")
        repair.run(self.base, self.target, self.preview())
        self.assertEqual(json.loads(self.target.read_bytes()), schema)

    def test_conflicting_type_and_complex_schema(self):
        schema = json.loads(self.target.read_bytes())
        for modified in (dict(schema, properties=dict(schema["properties"], currency={"type": "number"})),
                         dict(schema, allOf=[{}]), dict(schema, **{"$id": "other"})):
            self.target.write_text(json.dumps(modified), encoding="utf-8")
            with self.assertRaises(ValueError):
                repair.run(self.base, self.target)
            self.assertEqual(json.loads(self.target.read_bytes()), modified)

    def test_malformed_or_duplicate_keys(self):
        with self.assertRaises(ValueError):
            parse_contract('{"$id":"a","$id":"b","type":"object","properties":{}}', self.target)
        with self.assertRaises(ValueError):
            parse_contract('{"$id":"a","type":"object","properties":{"a":{}},"required":["a","a"]}', self.target)

    def test_failed_check_leaves_original(self):
        code = self.preview()
        before = self.target.read_bytes()
        with patch("archguard.compare", return_value=1), self.assertRaises(ValueError):
            repair.run(self.base, self.target, code)
        self.assertEqual(before, self.target.read_bytes())
