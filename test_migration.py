import contextlib
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

import migration
import migration_ast
from java_analysis import compiler

EXAMPLES = Path(__file__).resolve().parent / "examples"


class MigrationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.root = self.folder / "src"
        shutil.copytree(EXAMPLES / "migration/src", self.root)
        self.plan = self.folder / "plan.json"
        self.out = self.folder / "review"
        self.config = json.loads((EXAMPLES / "migration/plan.json").read_bytes())
        self.policy = self.folder / "policy.json"
        shutil.copyfile(EXAMPLES / "architecture.json", self.policy)

    def run_action(self, **flags):
        self.plan.write_text(json.dumps(self.config), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            return migration.run(self.root, self.plan, self.policy, self.out, **flags)

    def candidate(self):
        self.assertEqual(self.run_action(), 1)
        return json.loads((self.out / "migration.json").read_bytes())["remediation"]["candidates"][0]

    def use_python(self):
        self.config["roots"] = {"python": "py"}
        self.config["moves"] = self.config["moves"][:1]

    def require_parsers(self):
        try:
            for lang in migration_ast.KINDS:
                migration_ast.parser(lang)
        except ValueError as exc:
            self.skipTest(str(exc))

    @unittest.skipUnless(compiler(), "JDK required")
    def test_six_language_preview_apply_and_restore(self):
        self.require_parsers()
        files = migration.snapshot(self.root, self.config["roots"])
        candidate = self.candidate()
        self.assertEqual(len(candidate["files"]), 6)
        self.assertEqual({m["language"] for m in candidate["moves"]}, set(migration.EXT))
        self.assertEqual(candidate["risk"], "high")
        self.assertEqual(candidate["delta"]["before"]["score"], 12.5)
        self.assertEqual(candidate["delta"]["after"]["score"], 100)
        self.assertEqual(len(candidate["delta"]["resolved"]), 13)
        self.assertEqual(files, migration.snapshot(self.root, self.config["roots"]))
        code = candidate["approval"]
        self.assertEqual(self.run_action(approval=code), 0)
        current = migration.snapshot(self.root, self.config["roots"])
        self.assertEqual(sorted(k for k, v in current.items() if files[k] != v), candidate["files"])
        self.assertEqual(self.run_action(rollback=code), 0)
        self.assertEqual(files, migration.snapshot(self.root, self.config["roots"]))

    def test_stale_approval_changed_patch_and_guarded_undo(self):
        self.use_python()
        item = self.candidate()
        code = item["approval"]
        location = self.root / "py/invoice/totals.py"
        original = location.read_bytes()
        (self.out / item["filename"]).write_bytes(b"modified")
        with self.assertRaises(ValueError):
            self.run_action(approval=code)
        self.assertEqual(location.read_bytes(), original)
        self.candidate()
        self.policy.write_bytes(self.policy.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            self.run_action(approval=code)
        code = self.candidate()["approval"]
        self.run_action(approval=code)
        changed = location.read_bytes() + b"\n# later edit"
        location.write_bytes(changed)
        with self.assertRaises(ValueError):
            self.run_action(rollback=code)
        self.assertEqual(location.read_bytes(), changed)
        with self.assertRaises(ValueError):
            self.run_action(rollback="../outside")

    def test_failure_restores_first_file(self):
        files = {"one.py": b"one", "two.py": b"two"}
        for name, content in files.items():
            (self.root / name).write_bytes(content)
        real = migration.write_file

        def fail_second(path, data, preserve):
            if path.name == "two.py":
                raise OSError("simulated failure")
            real(path, data, preserve)

        with patch.object(migration, "write_file", side_effect=fail_second):
            with self.assertRaises(OSError):
                migration.replace_batch(self.root, files, {k: v.upper() for k, v in files.items()})
        self.assertEqual({k: (self.root / k).read_bytes() for k in files}, files)

    def test_unmatched_duplicate_and_forbidden(self):
        self.use_python()
        self.config["moves"].append(dict(self.config["moves"][0]))
        with self.assertRaises(ValueError):
            self.run_action()
        self.config["moves"].pop()
        self.config["moves"][0]["consumer"] = "billing"
        with self.assertRaises(ValueError):
            self.run_action()
        self.config["moves"][0]["consumer"] = "invoice"
        data = json.loads(self.policy.read_bytes())
        data["forbidden"].append(["invoice", "contracts"])
        self.policy.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(ValueError):
            self.run_action()
        self.assertFalse(self.out.exists())

    def test_parser_boundaries_and_unchanged_comments(self):
        self.require_parsers()
        cases = [
            ("typescript", "import 'old'; // import x from 'old'"),
            ("rust", "use old::{Item, Money};"),
            ("java", "import static old.Money;"),
            ("csharp", "using static Old.Money;"),
            ("go", 'package x\nimport _ "old"\n'),
            ("python", "from old import *")]
        for lang, src in cases:
            with self.subTest(lang=lang):
                data = src.encode()
                result = migration_ast.rewrite(lang, data, {"old": "new", "old.Money": "new.Money",
                                                             "Old.Money": "New.Money"})
                self.assertEqual(result, (data, []))
        data = b'// old\r\nimport { x as y } from "old";\r\nconst text = "old";'
        updated, moves = migration_ast.rewrite("typescript", data, {"old": "new"})
        self.assertEqual(updated, data.replace(b'from "old"', b'from "new"'))
        self.assertEqual(len(moves), 1)
