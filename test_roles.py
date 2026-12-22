"""12.1.2: role ↔ task matrix, and policy approvals and review feedback bound to signed sessions."""
import contextlib
import io
import json
import os
import re
import secrets
import shutil
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import identity
import policy
import review
import secure_store

ROOT = Path(__file__).resolve().parent
POLICY = ROOT / "examples" / "policies" / "organization.json"
PEOPLE = {"dev": "operator", "mimar": "admin", "cto": "admin", "ayse": "reviewer", "bora": "auditor"}


class MatrixTest(unittest.TestCase):
    def test_vault_roles_match_the_matrix_and_the_previous_sets(self):
        self.assertEqual(secure_store.ROLES, {
            "reviewer": {"summary"},
            "operator": {"scan", "summary", "health", "panel"},
            "auditor": {"audit", "health", "panel"},
            "admin": {"scan", "summary", "audit", "delete", "purge", "clear-cache", "health", "panel"},
        })

    def test_separation_of_duties(self):
        changes = {task for task in identity.TASKS if task.split(".")[1] not in ("summary", "health", "panel", "audit")}
        self.assertFalse([t for t in changes if identity.allowed("auditor", t)], "the auditor only reads")
        self.assertEqual({t for t in identity.TASKS if identity.allowed("reviewer", t)},
                         {"vault.summary", "review.feedback"})
        self.assertEqual(identity.TASKS["policy.approve"], ("admin",))
        self.assertEqual(set(identity.TASKS), set(identity.TASK_NAMES))
        for roles in identity.TASKS.values():
            self.assertTrue(set(roles) <= set(identity.ROLES))

    def test_guide_table_matches_the_code(self):
        text = (ROOT / "examples" / "security.md").read_text(encoding="utf-8")
        section = text.split('<a id="roles"></a>', 1)[1]
        rows = re.findall(r"^\| ([^|]+?) \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|$", section, re.M)
        table = {name.strip(): [cell.strip() == "✓" for cell in cells] for name, *cells in rows if name.strip() != "İş"}
        expected = {identity.TASK_NAMES[task]: [identity.allowed(role, task) for role in identity.ROLES]
                    for task in identity.TASKS}
        self.assertEqual(table, expected)


class BoundStoreTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        try:
            self.seed = secrets.token_hex(32)
            self.issuer = identity.Issuer(self.seed)
        except ImportError:
            self.skipTest("python tools/project.py security")
        self.home = self.tmp / "identity"
        patch = mock.patch.object(identity, "HOME", self.home)
        patch.start()
        self.addCleanup(patch.stop)
        self.now = int(time.time())
        self.directories = {}
        for org in ("platform", "billing"):
            body = identity.empty_directory("acme", org)
            for user, role in PEOPLE.items():
                body = identity.change_user(body, user, "add", role)
            self.directories[org] = identity.save(self.home, self.issuer, body, self.now)
        self.store = self.tmp / "policy-store"

    def session(self, user, org="platform"):
        return self.issuer.session("acme", org, user, 1, self.now)

    def cli(self, main, *argv, session=None, seed=None):
        env = {k: v for k, v in os.environ.items() if k not in ("ARCHGUARD_SESSION", "ARCHGUARD_ISSUER_KEY")}
        if session:
            env["ARCHGUARD_SESSION"] = session
        if seed:
            env["ARCHGUARD_ISSUER_KEY"] = seed
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = main(list(argv))
            self.assertNotIn("ARCHGUARD_SESSION", os.environ, "the session is read once and removed")
        return code, out.getvalue(), err.getvalue()

    def policy_cli(self, *argv, user=None, org="platform"):
        return self.cli(policy.main, "store", str(self.store), *argv,
                        session=self.session(user, org) if user else None)

    def test_policy_four_eyes_on_authenticated_people(self):
        self.assertEqual(self.cli(policy.main, "store", str(self.store), "bind", "acme", "platform", seed=self.seed)[0], 0)
        code, _, err = self.policy_cli("draft", str(POLICY), "--author", "dev")
        self.assertEqual(code, 2)
        self.assertIn("--author, --actor ve --approvers kullanılmaz", err)
        self.assertIn("oturum", self.policy_cli("draft", str(POLICY))[2], "no session, no change")
        self.assertIn("reviewer rolü", self.policy_cli("draft", str(POLICY), user="ayse")[2])
        self.assertEqual(self.policy_cli("draft", str(POLICY), user="dev")[0], 0)
        self.assertIn("admin", "".join(identity.TASKS["policy.approve"]))
        self.assertIn("operator rolü", self.policy_cli("approve", "1", user="dev")[2], "operator drafts, cannot approve")
        self.assertIn("auditor rolü", self.policy_cli("approve", "1", user="bora")[2])
        self.assertIn("başka bir kuruluşa ait", self.policy_cli("approve", "1", user="cto", org="billing")[2])
        self.assertEqual(self.policy_cli("draft", str(POLICY), user="mimar")[0], 0)
        self.assertIn("kendi taslağını onaylayamaz", self.policy_cli("approve", "2", user="mimar")[2])
        self.assertEqual(self.policy_cli("approve", "1", user="cto")[0], 0)
        self.assertEqual(self.policy_cli("activate", "1", user="cto")[0], 0)
        record = json.loads((self.store / "versions" / "000001.json").read_text(encoding="utf-8"))
        self.assertEqual((record["author"], record["approvedBy"]), ("dev", "cto"))
        self.assertEqual(record["approverAuth"]["role"], "admin")
        events = [json.loads(line) for line in (self.store / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([(e["action"], e["actor"], e.get("auth")) for e in events],
                         [("draft", "dev", "session"), ("draft", "mimar", "session"),
                          ("approve", "cto", "session"), ("activate", "cto", "session")])
        self.assertTrue(all(re.fullmatch("[0-9a-f]{24}", e["session"]) for e in events))
        body = identity.change_user(self.directories["platform"], "cto", "revoke", now=self.now)
        identity.save(self.home, self.issuer, body, self.now)
        self.assertIn("erişimi kaldırıldı", self.policy_cli("rollback", "--reason", "deneme", user="cto")[2])
        self.assertEqual(self.policy_cli("draft", str(POLICY), user="dev")[0], 0)
        binding = json.loads((self.store / identity.BINDING).read_text(encoding="utf-8"))
        self.assertEqual(binding["serialSeen"], self.directories["platform"]["serial"] + 1, "newest directory pinned")

    def test_binding_is_fixed_and_unbound_stores_warn(self):
        path = self.tmp / "s" / identity.BINDING
        identity.bind(path, self.issuer.public, "acme", "platform")
        self.assertEqual(identity.bind(path, self.issuer.public, "acme", "platform")["org"], "platform")
        with self.assertRaises(ValueError):
            identity.bind(path, self.issuer.public, "acme", "billing")
        path.write_text('{"customer": "acme"}', encoding="utf-8")
        with self.assertRaises(identity.Denied):
            identity.read_binding(path)
        code, _, err = self.cli(policy.main, "store", str(self.tmp / "legacy"), "--approvers", "mimar",
                                "draft", str(POLICY), "--author", "dev")
        self.assertEqual(code, 0)
        self.assertIn("kişi adı doğrulanmıyor", err)

    def test_feedback_reviewer_comes_from_the_session(self):
        store = self.tmp / "feedback.jsonl"
        add = ("feedback", "add", "--store", str(store), "--finding", "A-1", "--verdict", "false-alarm",
               "--reason", "Yalnız testte", "--review-by", time.strftime("%Y-%m-%d"))
        self.assertEqual(self.cli(review.main, "feedback", "bind", "--store", str(store), "acme", "platform",
                                  seed=self.seed)[0], 0)
        self.assertTrue((self.tmp / "feedback.jsonl.identity.json").is_file())
        self.assertIn("--reviewer kullanılmaz", self.cli(review.main, *add, "--reviewer", "ayse",
                                                          session=self.session("ayse"))[2])
        self.assertIn("auditor rolü", self.cli(review.main, *add, session=self.session("bora"))[2])
        self.assertIn("oturum", self.cli(review.main, *add)[2])
        self.assertEqual(self.cli(review.main, *add, session=self.session("ayse"))[0], 0)
        entry = json.loads(store.read_text(encoding="utf-8"))
        self.assertEqual((entry["reviewer"], entry["auth"]["role"]), ("ayse", "reviewer"))


if __name__ == "__main__":
    unittest.main()
