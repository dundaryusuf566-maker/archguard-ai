import contextlib
import hashlib
import io
import json
import os
import secrets
import shutil
import tempfile
import time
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
        (folder / "access.json").write_text(json.dumps(grants), encoding="utf-8")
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
        self.v.file("access.json").write_text("{}", encoding="utf-8")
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
        with self.assertRaises(ss.WrongKey):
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
        (self.v.folder / "workspace.json").write_text(json.dumps(data), encoding="utf-8")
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


class SessionVaultTests(unittest.TestCase):
    """12.1.1: an enrolled vault is opened by signed sessions; the typed organization is never proof."""

    create = SecureTests.create

    def setUp(self):
        SecureTests.setUp(self)
        import identity
        self.identity = identity
        self.issuer = identity.Issuer(secrets.token_hex(32))
        self.beta = self.create("one", "beta", {"admin": self.tokens["admin"]})
        self.directories = {}
        for vault in (self.v, self.beta):
            body = identity.empty_directory("one", vault.org)
            for user, role in (("ayse", "operator"), ("bora", "auditor"), ("can", "admin")):
                body = identity.change_user(body, user, "add", role)
            self.directories[vault.org] = identity.save(self.home, self.issuer, body, self.now)
            vault.enroll(self.issuer.public)

    def session(self, user, org="alpha", hours=8, now=None):
        return self.issuer.session("one", org, user, hours, self.now if now is None else now)

    def test_session_names_the_actor_and_legacy_tokens_stop(self):
        events = self.v.execute(self.session("bora"), "audit")
        self.assertEqual([(e["action"], e.get("auth")) for e in events], [("enroll", "issuer")])
        self.v.execute(self.session("bora"), "health")
        last = self.v.execute(self.session("bora"), "audit")[-1]
        self.assertEqual((last["actor"], last["auth"], last["status"]), ("bora", "session", "ok"))
        with self.assertRaises(self.identity.Denied) as caught:
            self.v.execute(self.tokens["admin"], "audit")  # the shared-token file still lists this token
        self.assertEqual(caught.exception.code, "session-required")
        with self.assertRaises(PermissionError):
            self.v.enroll(self.identity.Issuer(secrets.token_hex(32)).public)
        self.assertEqual(self.v.enroll(self.issuer.public)["enrolled"], False)

    def test_right_user_wrong_site_is_refused(self):
        # ayse exists in both organizations; her alpha session must not open beta
        with self.assertRaises(self.identity.Denied) as caught:
            self.beta.execute(self.session("ayse", "alpha"), "health")
        self.assertEqual(caught.exception.code, "wrong-organization")
        self.assertIn("alerts", self.beta.execute(self.session("ayse", "beta"), "health"))
        denied = self.beta.execute(self.session("can", "beta"), "audit")[-2]
        self.assertEqual((denied["status"], denied["reason"], denied["actor"]), ("denied", "wrong-organization", None))

    def test_revocation_role_change_and_directory_replay(self):
        token = self.session("ayse")
        self.v.execute(token, "health")
        with self.assertRaises(self.identity.Denied):
            self.v.execute(token, "audit")  # operator cannot read the audit log
        old = (self.v.folder / "directory.json").read_bytes()
        body = self.identity.change_user(self.directories["alpha"], "ayse", "role", "auditor")
        body = self.identity.save(self.home, self.issuer, body, self.now)
        self.assertIsInstance(self.v.execute(token, "audit"), list, "new role on the next request")
        self.now += 1
        body = self.identity.save(self.home, self.issuer,
                                  self.identity.change_user(body, "ayse", "revoke", now=self.now), self.now)
        with self.assertRaises(self.identity.Denied) as caught:
            self.v.execute(token, "health")
        self.assertEqual(caught.exception.code, "revoked-user")
        (self.v.folder / "directory.json").write_bytes(old)  # put back the copy that still allowed her
        with self.assertRaises(self.identity.Denied) as caught:
            self.v.execute(self.session("bora"), "health")
        self.assertEqual(caught.exception.code, "directory-rollback")
        edited = json.loads(old)
        edited["directory"]["users"]["ayse"]["role"] = "admin"
        (self.v.folder / "directory.json").write_text(json.dumps(edited), encoding="utf-8")
        with self.assertRaises(self.identity.Denied) as caught:
            self.v.execute(self.session("bora"), "health")
        self.assertEqual(caught.exception.code, "directory-signature")

    def test_cli_with_session(self):
        env = dict(os.environ, ARCHGUARD_VAULT_KEY=self.master, ARCHGUARD_SESSION=self.session("bora", now=int(time.time())))
        out, err = io.StringIO(), io.StringIO()
        with patch.object(ss, "HOME", self.home), patch.object(os, "environ", env), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(ss.main(["one", "alpha", "audit"]), 0)
            self.assertNotIn("ARCHGUARD_SESSION", os.environ)
        self.assertEqual(list(self.v.events())[-1]["actor"], "bora")
        env = dict(os.environ, ARCHGUARD_VAULT_KEY=self.master, ARCHGUARD_SESSION=self.session("bora", now=int(time.time())))
        with patch.object(ss, "HOME", self.home), patch.object(os, "environ", env), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(ss.main(["one", "beta", "audit"]), 2)
        self.assertIn("başka bir kuruluşa ait", err.getvalue())
