import contextlib
import io
import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import identity

NOW = 1_800_000_000


class IdentityTest(unittest.TestCase):
    def setUp(self):
        try:
            self.issuer = identity.Issuer(secrets.token_hex(32))
        except ImportError:
            self.skipTest("python tools/project.py security")
        body = identity.empty_directory("acme", "platform")
        body = identity.change_user(body, "ayse", "add", "reviewer", "Ayşe")
        body = identity.change_user(body, "can", "add", "admin", "Can")
        self.body = dict(body, serial=3, issuedAt=NOW)
        self.signed = self.issuer.directory(self.body)
        self.token = self.issuer.session("acme", "platform", "ayse", 8, NOW)

    def auth(self, token=None, signed=None, customer="acme", org="platform", now=NOW + 60, seen=0, public=None):
        return identity.authenticate(token or self.token, signed or self.signed, public or self.issuer.public,
                                     customer, org, now, seen)

    def denied(self, **kwargs):
        with self.assertRaises(identity.Denied) as caught:
            self.auth(**kwargs)
        return caught.exception.code

    def test_valid_session_reads_role_from_directory(self):
        who = self.auth()
        self.assertEqual((who.user, who.name, who.role, who.serial), ("ayse", "Ayşe", "reviewer", 3))
        promoted = self.issuer.directory(dict(identity.change_user(self.body, "ayse", "role", "operator"), serial=4))
        self.assertEqual(self.auth(signed=promoted).role, "operator", "role change applies to the open session")

    def test_session_cannot_be_forged_or_moved(self):
        head, body, signature = self.token.split(".")
        claims = json.loads(identity.unb64(body))
        forged = ".".join([head, identity.b64(identity.canonical(dict(claims, sub="can"))), signature])
        self.assertEqual(self.denied(token=forged), "session-signature")
        other = identity.Issuer(secrets.token_hex(32))
        self.assertEqual(self.denied(token=other.session("acme", "platform", "ayse", 8, NOW)), "session-signature")
        self.assertEqual(self.denied(token="ags1.x.y"), "session-format")
        self.assertEqual(self.denied(token="abc"), "session-format")
        # right user, wrong site: the typed organization never overrides the signed one
        self.assertEqual(self.denied(org="billing"), "wrong-organization")
        self.assertEqual(self.denied(customer="globex"), "wrong-organization")

    def test_time_limits(self):
        self.assertEqual(self.denied(now=NOW + 8 * 3600), "session-expired")
        self.assertEqual(self.denied(token=self.issuer.session("acme", "platform", "ayse", 1, NOW + 3600), now=NOW),
                         "session-future")
        with self.assertRaises(ValueError):
            self.issuer.session("acme", "platform", "ayse", 13, NOW)

    def test_revocation_applies_to_the_next_request(self):
        revoked = identity.change_user(self.body, "ayse", "revoke", now=NOW + 30)
        self.assertEqual(self.denied(signed=self.issuer.directory(dict(revoked, serial=4))), "revoked-user")
        restored = identity.change_user(revoked, "ayse", "restore", now=NOW + 40)
        signed = self.issuer.directory(dict(restored, serial=5))
        self.assertEqual(self.denied(signed=signed), "revoked-session", "sessions from before the change stay closed")
        fresh = self.issuer.session("acme", "platform", "ayse", 8, NOW + 50)
        self.assertEqual(self.auth(token=fresh, signed=signed).user, "ayse")
        sid = json.loads(identity.unb64(self.token.split(".")[1]))["sid"]
        killed = self.issuer.directory(dict(self.body, serial=4, revokedSessions={sid: NOW}))
        self.assertEqual(self.denied(signed=killed), "revoked-session")
        self.assertEqual(self.denied(token=self.issuer.session("acme", "platform", "zeki", 8, NOW)), "unknown-user")

    def test_directory_cannot_be_edited_replayed_or_swapped(self):
        edited = json.loads(json.dumps(self.signed))
        edited["directory"]["users"]["ayse"]["role"] = "admin"
        self.assertEqual(self.denied(signed=edited), "directory-signature")
        self.assertEqual(self.denied(seen=4), "directory-rollback")
        other = identity.Issuer(secrets.token_hex(32))
        self.assertEqual(self.denied(signed=other.directory(self.body)), "directory-signature")
        moved = self.issuer.directory(dict(self.body, org="billing"))
        self.assertEqual(self.denied(signed=moved), "directory-scope")

    def test_old_revocations_are_pruned(self):
        with tempfile.TemporaryDirectory() as tmp:
            body = dict(self.body, revokedSessions={"a" * 24: NOW - 13 * 3600, "b" * 24: NOW - 3600})
            saved = identity.save(Path(tmp), self.issuer, body, NOW)
        self.assertEqual(list(saved["revokedSessions"]), ["b" * 24])
        self.assertEqual(saved["serial"], 4)

    def test_cli_keeps_the_seed_out_of_files_and_output(self):
        seed = secrets.token_hex(32)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(identity, "HOME", Path(tmp)):
            def run(*argv):
                out, err = io.StringIO(), io.StringIO()
                with mock.patch.dict(os.environ, {"ARCHGUARD_ISSUER_KEY": seed}), \
                        contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    code = identity.main(list(argv), now=NOW)
                    self.assertNotIn("ARCHGUARD_ISSUER_KEY", os.environ)
                return code, out.getvalue(), err.getvalue()

            self.assertEqual(run("init", "acme", "platform")[0], 0)
            self.assertEqual(run("init", "acme", "platform")[0], 2, "no silent reset of the directory")
            self.assertEqual(run("user", "add", "acme", "platform", "ayse", "--role", "operator")[0], 0)
            self.assertEqual(run("user", "add", "acme", "platform", "Bad Name", "--role", "operator")[0], 2)
            code, token, note = run("session", "issue", "acme", "platform", "ayse", "--hours", "2")
            self.assertEqual(code, 0)
            self.assertIn("operator", note)
            stored = (Path(tmp) / "acme" / "platform" / "directory.json").read_text(encoding="utf-8")
            self.assertNotIn(seed, stored + token + note)
            public = identity.Issuer(seed).public
            who = identity.authenticate(token.strip(), json.loads(stored), public, "acme", "platform", NOW + 1)
            self.assertEqual(who.role, "operator")
            self.assertEqual(run("user", "revoke", "acme", "platform", "ayse")[0], 0)
            self.assertEqual(run("session", "issue", "acme", "platform", "ayse")[0], 2)
            code, _, error = run("show", "acme", "platform")
            self.assertEqual(code, 0)
        with mock.patch.dict(os.environ, {"ARCHGUARD_ISSUER_KEY": "short"}), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(identity.main(["public-key"]), 2)


if __name__ == "__main__":
    unittest.main()
