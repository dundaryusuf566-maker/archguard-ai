import contextlib
import hashlib
import io
import json
import os
import secrets
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import secure_store as ss
from tools.workspace_demo import prepare, EXAMPLES


class SecureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.master = secrets.token_hex(32)
        self.now = 100
        self.tokens = {role: secrets.token_hex(32) for role in ss.ROLES}
        self.v = self.create("one", "alpha", self.tokens)

    def create(self, customer, org, tokens):
        folder = self.home / customer / org
        folder.mkdir(parents=True)
        grants = {hashlib.sha256(bytes.fromhex(t)).hexdigest(): r for r, t in tokens.items()}
        (folder / "access.json").write_text(json.dumps(grants))
        try:
            vault = ss.Vault(self.home, customer, org, self.master, lambda: self.now)
        except ImportError:
            self.skipTest("python tools/project.py security")
        self.addCleanup(vault.db.close)
        return vault

    def fixture(self, v):
        prepare(v.folder)
        for name in ("architecture.json", "services.json"):
            shutil.copyfile(EXAMPLES / name, v.folder / name)

    def test_real_scans(self):
        other = self.create("one", "beta", {"admin": self.tokens["admin"]})
        self.fixture(self.v)
        self.fixture(other)
        first = self.v.execute(self.tokens["operator"], "scan")
        self.assertEqual(first["findings"], 1)
        self.assertEqual(first["cache"]["hits"], 0)
        warm = self.v.execute(self.tokens["operator"], "scan")
        self.assertGreater(warm["cache"]["hits"], 0)
        self.assertEqual(other.execute(self.tokens["admin"], "scan")["cache"]["hits"], 0)
        self.assertEqual(first, self.v.execute(self.tokens["reviewer"], "summary", first["report"]))
        with self.assertRaises(LookupError):
            other.execute(self.tokens["admin"], "summary", first["report"])
        self.assertNotIn("checkout", json.dumps(first))
        raw = (self.v.folder / "vault.sqlite").read_bytes()
        for value in ["checkout", "currency", self.master, *self.tokens.values()]:
            self.assertNotIn(value.encode(), raw)
        self.assertGreater(self.v.execute(self.tokens["admin"], "clear-cache")["deleted"], 0)
        self.v.execute(self.tokens["admin"], "delete", first["report"])
        with self.assertRaises(LookupError):
            self.v.execute(self.tokens["admin"], "summary", first["report"])

    def test_permissions_and_revocation(self):
        for role, action in [("reviewer", "scan"), ("operator", "purge"), ("auditor", "scan"),
                             ("operator", "audit"), ("reviewer", "clear-cache")]:
            with self.assertRaises(PermissionError):
                self.v.execute(self.tokens[role], action)
        other = self.create("two", "alpha", {"admin": secrets.token_hex(32)})
        with self.assertRaises(PermissionError):
            other.execute(self.tokens["admin"], "audit")
        events = self.v.execute(self.tokens["auditor"], "audit")
        self.assertEqual([e["status"] for e in events], ["denied"] * 5)
        self.assertNotIn(self.tokens["operator"], json.dumps(events))
        self.v.file("access.json").write_text("{}")
        with self.assertRaises(PermissionError):
            self.v.execute(self.tokens["admin"], "audit")

    def test_expiration(self):
        admin = self.tokens["admin"]
        with self.v.db:
            self.v.write("cache", "a", [1])
            self.v.write("report", "b", [2])
        self.v.execute(admin, "audit")
        self.now += ss.DAY
        self.assertIsNone(self.v.read("cache", "a"))
        self.assertEqual(self.v.read("report", "b"), [2])
        self.now += 29 * ss.DAY
        self.assertIsNone(self.v.read("report", "b"))
        self.assertEqual(self.v.execute(admin, "purge"), {"deleted": 2})
        self.now += 90 * ss.DAY
        self.assertEqual(self.v.execute(admin, "audit"), [])
        self.assertEqual(self.v.execute(admin, "purge"), {"deleted": 2})

    def test_wrong_key_and_tampering(self):
        from cryptography.exceptions import InvalidTag
        with self.assertRaises(InvalidTag):
            ss.Vault(self.home, "one", "alpha", secrets.token_hex(32))
        self.v.execute(self.tokens["admin"], "audit")
        with self.v.db:
            self.v.db.execute("UPDATE data SET expires=expires+1 WHERE kind='audit'")
        with self.assertRaises(InvalidTag):
            self.v.execute(self.tokens["admin"], "audit")

    def test_confined_paths_and_cli_failure(self):
        with self.assertRaises(PermissionError):
            ss.Vault(self.home, "..", "alpha", self.master)
        data = json.loads((EXAMPLES / "workspace.json").read_bytes())
        data["repositories"][0]["path"] = "../beta/checkout"
        (self.v.folder / "workspace.json").write_text(json.dumps(data))
        for name in ("architecture.json", "services.json"):
            shutil.copyfile(EXAMPLES / name, self.v.folder / name)
        with patch("archguard.git") as git, self.assertRaises(ValueError):
            self.v.execute(self.tokens["admin"], "scan")
        git.assert_not_called()
        out = io.StringIO()
        env = dict(os.environ, ARCHGUARD_VAULT_KEY=self.master, ARCHGUARD_ACCESS_TOKEN=self.tokens["admin"])
        with patch.object(ss, "HOME", self.home), patch.object(os, "environ", env), contextlib.redirect_stderr(out):
            self.assertEqual(ss.main(["one", "alpha", "scan"]), 2)
            self.assertNotIn("ARCHGUARD_VAULT_KEY", os.environ)
            self.assertNotIn("ARCHGUARD_ACCESS_TOKEN", os.environ)
        self.assertNotIn("checkout", out.getvalue())
        self.assertNotIn(self.master, out.getvalue())
