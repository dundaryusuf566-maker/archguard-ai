"""12.1.3: vault key change through a verified copy, interruption recovery, retiring the old key,
issuer key change, and keeping secrets out of the working folder."""
import contextlib
import hashlib
import io
import json
import os
import secrets
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import identity
import policy
import secure_store as ss

sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))
import hygiene  # noqa: E402

REPORT = "ab" * 16


class VaultRotationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.folder = self.home / "one" / "alpha"
        self.folder.mkdir(parents=True)
        self.old, self.new = secrets.token_hex(32), secrets.token_hex(32)
        self.admin = secrets.token_hex(32)
        (self.folder / "access.json").write_text(json.dumps({hashlib.sha256(bytes.fromhex(self.admin)).hexdigest():
                                                             "admin"}), encoding="utf-8")
        self.now = 1_000
        vault = self.open(self.old)
        with vault.db:
            vault.write("report", REPORT, {"result": "FAILED", "secret": "rapor"})
            vault.write("cache", "repo@abc", {"scan": [1, 2, 3]})
            vault.write("cache", "stale@old", {"scan": []}, expiry=self.now - 1)
            vault.log("x", "scan", "ok", REPORT)
        vault.db.close()

    def open(self, key):
        try:
            vault = ss.Vault(self.home, "one", "alpha", key, lambda: self.now)
        except ImportError:
            self.skipTest("python tools/project.py security")
        self.addCleanup(vault.db.close)
        return vault

    def files(self):
        return sorted(p.name for p in self.folder.iterdir() if p.name.startswith("vault"))

    def test_rekey_moves_everything_and_retires_the_old_key(self):
        vault = self.open(self.old)
        result = vault.rekey(self.new)
        self.assertEqual((result["from"], result["to"], result["rows"], result["expiredDropped"]), (1, 2, 4, 1))
        self.assertEqual(self.files(), ["vault-key1.retired.sqlite", "vault.sqlite"])
        with self.assertRaises(ss.WrongKey) as caught:
            self.open(self.old)
        self.assertIn("iptal edildi (sürüm 1)", str(caught.exception))
        fresh = self.open(self.new)
        self.assertEqual(fresh.version, 2)
        self.assertEqual(fresh.read("report", REPORT)["secret"], "rapor")
        self.assertEqual(fresh.read("cache", "repo@abc"), {"scan": [1, 2, 3]})
        self.assertIsNone(fresh.read("cache", "stale@old"))
        events = list(fresh.events())
        self.assertEqual([e["action"] for e in events], ["scan", "rekey"])
        self.assertEqual(events[-1]["details"]["toVersion"], 2)
        self.assertEqual(fresh.retire_keys()["removed"], ["vault-key1.retired.sqlite"])
        fresh.db.close()
        with self.assertRaises(ss.WrongKey) as caught:
            self.open(self.old)
        self.assertIn("anahtar sürümü 2 bekliyor", str(caught.exception))
        with self.assertRaises(ss.RekeyRefused):
            self.open(self.new).rekey(self.new)
        self.assertEqual(self.files(), ["vault.sqlite"], "a refused change leaves nothing behind")

    def test_rows_from_before_key_versions(self):
        vault = self.open(self.old)
        expiry = self.now + 3600
        nonce = secrets.token_bytes(12)
        blob = nonce + vault.cipher.encrypt(nonce, ss.encode({"r": 1}), ss.encode([vault.scope, "report", "legacy",
                                                                                     expiry]))
        with vault.db:
            vault.db.execute("INSERT INTO data(kind,id,expires,payload,fmt) VALUES('report',?,?,?,1)",
                             (vault.tag("report", "legacy"), expiry, blob))
        self.assertEqual(vault.read("report", "legacy"), {"r": 1}, "old rows stay readable")
        with self.assertRaises(ss.RekeyRefused) as caught:
            vault.rekey(self.new)
        self.assertIn("--drop-legacy", str(caught.exception))
        self.assertEqual(self.files(), ["vault.sqlite"])
        self.assertEqual(vault.rekey(self.new, drop_legacy=True)["legacyDropped"], 1)

    def test_interrupted_while_copying_keeps_the_old_key(self):
        with self.assertRaises(RuntimeError):
            self.open(self.old).rekey(self.new, fail_at="copy")
        self.assertIn("vault.rotating.sqlite", self.files())
        vault = self.open(self.old)
        self.assertEqual(vault.recovered, ["doğrulanmamış anahtar değişimi kopyası silindi"])
        self.assertEqual(vault.read("report", REPORT)["secret"], "rapor")
        self.assertEqual(self.files(), ["vault.sqlite"])
        vault.db.close()
        with self.assertRaises(ss.WrongKey):
            self.open(self.new)

    def test_interrupted_between_renames_finishes_with_the_new_key(self):
        with self.assertRaises(RuntimeError):
            self.open(self.old).rekey(self.new, fail_at="swap")
        self.assertEqual(self.files(), ["vault-key1.retired.sqlite", "vault.rotating.sqlite", "vault.rotation.json"])
        vault = self.open(self.new)
        self.assertEqual(vault.recovered, ["anahtar değişimi tamamlandı (sürüm 2)"])
        self.assertEqual(vault.read("report", REPORT)["secret"], "rapor")
        self.assertEqual(self.files(), ["vault-key1.retired.sqlite", "vault.sqlite"])

    def test_marker_written_but_old_file_not_yet_moved(self):
        vault = self.open(self.old)
        with self.assertRaises(RuntimeError):
            vault.rekey(self.new, fail_at="copy")
        (self.folder / ss.MARKER).write_text(json.dumps({"from": 1, "to": 2}), encoding="utf-8")
        vault = self.open(self.old)
        self.assertEqual(vault.recovered, ["yarım kalan anahtar değişimi geri alındı (sürüm 1 geçerli)"])
        self.assertEqual(self.files(), ["vault.sqlite"])

    def test_lost_new_key_manual_rollback(self):
        """The documented emergency step: put the retired copy back; changes after the switch are lost."""
        self.open(self.old).rekey(self.new)
        os.replace(self.folder / "vault.sqlite", self.folder / "vault-key2.abandoned.sqlite")
        os.replace(self.folder / "vault-key1.retired.sqlite", self.folder / "vault.sqlite")
        self.assertEqual(self.open(self.old).read("report", REPORT)["secret"], "rapor")

    def test_cli(self):
        env = dict(os.environ, ARCHGUARD_VAULT_KEY=self.old, ARCHGUARD_NEW_VAULT_KEY=self.new)
        out, err = io.StringIO(), io.StringIO()
        with patch.object(ss, "HOME", self.home), patch.object(os, "environ", env), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(ss.main(["one", "alpha", "rekey"]), 0)
            self.assertNotIn("ARCHGUARD_NEW_VAULT_KEY", os.environ)
        self.assertEqual(json.loads(out.getvalue())["to"], 2)
        self.assertIn("retire-key", err.getvalue())
        env = dict(os.environ, ARCHGUARD_VAULT_KEY=self.old)
        err = io.StringIO()
        with patch.object(ss, "HOME", self.home), patch.object(os, "environ", env), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            self.assertEqual(ss.main(["one", "alpha", "audit"]), 2)
        self.assertIn("iptal edildi", err.getvalue())


class IssuerRotationTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.old_seed, self.new_seed = secrets.token_hex(32), secrets.token_hex(32)
        try:
            self.old, self.new = identity.Issuer(self.old_seed), identity.Issuer(self.new_seed)
        except ImportError:
            self.skipTest("python tools/project.py security")
        patch_home = patch.object(identity, "HOME", self.home)
        patch_home.start()
        self.addCleanup(patch_home.stop)
        self.now = int(time.time())
        body = identity.empty_directory("one", "alpha")
        for user, role in (("ayse", "admin"), ("bora", "auditor")):
            body = identity.change_user(body, user, "add", role)
        identity.save(self.home, self.old, body, self.now)
        self.vault = ss.Vault(self.home, "one", "alpha", secrets.token_hex(32))
        self.addCleanup(self.vault.db.close)
        self.vault.enroll(self.old.public)

    def admin(self, *argv):
        env = dict(os.environ, ARCHGUARD_ISSUER_KEY=self.old_seed, ARCHGUARD_NEW_ISSUER_KEY=self.new_seed)
        with patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            return identity.main(list(argv), now=self.now)

    def test_issuer_change(self):
        old_session = self.old.session("one", "alpha", "bora", 1, self.now)
        self.assertIsInstance(self.vault.execute(old_session, "audit"), list)
        with self.assertRaises(identity.Denied) as caught:
            self.vault.enroll(self.new.public, replace=True)  # directory still signed by the old key
        self.assertEqual(caught.exception.code, "directory-signature")
        with self.assertRaises(PermissionError):
            self.vault.enroll(self.new.public)
        self.assertEqual(self.admin("rotate-issuer", "one", "alpha"), 0)
        self.vault.enroll(self.new.public, replace=True)
        with self.assertRaises(identity.Denied) as caught:
            self.vault.execute(old_session, "audit")
        self.assertEqual(caught.exception.code, "session-signature")
        events = self.vault.execute(self.new.session("one", "alpha", "bora", 1, self.now), "audit")
        self.assertEqual(events[-2]["details"]["replaced"], identity.key_id(self.old.public))

    def test_bound_store_moves_only_with_the_previous_key(self):
        store = self.home / "policy-store"
        binding = store / identity.BINDING
        identity.bind(binding, self.old.public, "one", "alpha")
        intruder = identity.Issuer(secrets.token_hex(32))
        with self.assertRaises(ValueError):
            identity.rebind(binding, intruder.public, self.new.public)
        env = dict(os.environ, ARCHGUARD_PREVIOUS_ISSUER_KEY=self.old_seed, ARCHGUARD_ISSUER_KEY=self.new_seed)
        with patch.dict(os.environ, env), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(policy.main(["store", str(store), "bind", "one", "alpha", "--replace"]), 0)
        self.assertEqual(identity.read_binding(binding)["issuer"], self.new.public)


class SecretPlacementTest(unittest.TestCase):
    def test_keys_and_sessions_in_files_are_found_without_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            key = secrets.token_hex(32)
            (root / ".env").write_text(f"ARCHGUARD_VAULT_KEY={key}\n", encoding="utf-8")
            (root / "run.ps1").write_text("$env:ARCHGUARD_SESSION = 'ags1." + "A" * 60 + "." + "B" * 80 + "'\n", encoding="utf-8")
            (root / "notes.md").write_text("ARCHGUARD_VAULT_KEY=<gizli değer yöneticisinden>\n", encoding="utf-8")
            for skipped in ("node_modules/x.js", ".ci-bin/y.txt", "lab-local/private/a/b/vault.sqlite"):
                (root / skipped).parent.mkdir(parents=True, exist_ok=True)
                (root / skipped).write_text(f"ARCHGUARD_ISSUER_KEY={key}", encoding="utf-8")
            found = hygiene.stray_secrets(root)
        self.assertEqual(found, [(".env", "ArchGuard anahtarı"), ("run.ps1", "oturum değeri")])
        self.assertNotIn(key, json.dumps(found))


if __name__ == "__main__":
    unittest.main()
