"""Stage 11.5.4-11.5.5: impact preview, time-limited exceptions, publish and rollback."""
import copy
import hashlib
import io
import shutil
import subprocess
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from datetime import date
from pathlib import Path
from unittest import mock

import erosion
import policy

ROOT = Path(__file__).parent
ORG = json.loads((ROOT / "examples/policies/organization.json").read_bytes())
TEAM = json.loads((ROOT / "examples/policies/team-iletisim.json").read_bytes())
CATALOG = json.loads((ROOT / "examples/services.json").read_bytes())
FORBID = "AG-FORBID-notifications-billing"


def scan(*edges):
    data = {"subscriptions": [], "publications": []}
    for number, (consumer, provider, topic) in enumerate(edges, start=1):
        for key, service in (("subscriptions", consumer), ("publications", provider)):
            data[key].append(dict(service=service, topic=topic, file=service + ".ts", line=number))
    return [data]


SCANS = scan(("notifications", "billing", "b"), ("payments", "invoice", "c"), ("billing", "payments", "a"))


def without_forbid():
    document = copy.deepcopy(ORG)
    document["rules"] = [rule for rule in document["rules"] if rule["id"] != FORBID]
    return document


def exception(**fields):
    return dict({"id": "EX-1", "rule": "AG-LAYER", "consumer": "payments", "provider": "invoice",
                 "owner": "Payments", "expires": "2027-03-31", "reason": "Fatura API geçişi sürüyor"}, **fields)


def findings(result):
    return sorted((v["rule"], v["consumer"], v["provider"], v["topic"]) for v in result["violations"])


def snapshot(folder):
    return {path.relative_to(folder).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(Path(folder).rglob("*")) if path.is_file()}


class PreviewTest(unittest.TestCase):
    def test_forbidden_link_appears_only_in_candidate(self):
        result = policy.preview(SCANS, without_forbid(), ORG, CATALOG)
        self.assertEqual([(v["rule"], v["ruleId"]) for v in result["introduced"]], [("forbidden", FORBID)])
        self.assertEqual(result["resolved"], [])
        self.assertEqual(result["unchanged"], 1)
        self.assertEqual(result["teams"], {"Communications": {"introduced": 1, "resolved": 0, "waived": 0}})
        self.assertEqual(result["services"]["notifications"]["introduced"], 1)
        self.assertEqual(result["candidate"]["digest"], policy.content_digest(ORG))
        self.assertEqual(result["score"], {"current": 66.67, "candidate": 33.33})
        reverse = policy.preview(SCANS, ORG, without_forbid(), CATALOG)
        self.assertEqual([v["ruleId"] for v in reverse["resolved"]], [FORBID])
        self.assertTrue(any("Takım Communications" in line for line in policy.preview_lines(result)))

    def test_severity_change_and_waiver_are_reported_separately(self):
        candidate = copy.deepcopy(ORG)
        candidate["checks"]["layer"]["severity"] = "critical"
        candidate["exceptions"] = [exception()]
        result = policy.preview(SCANS, ORG, candidate, CATALOG)
        self.assertEqual([(v["consumer"], v["exception"]["id"]) for v in result["waived"]], [("payments", "EX-1")])
        self.assertEqual(result["resolved"], [])
        self.assertEqual(result["teams"]["Payments"]["waived"], 1)
        candidate["exceptions"] = []
        changed = policy.preview(SCANS, ORG, candidate)["severityChanges"]
        self.assertEqual([(c["before"]["severity"], c["after"]["severity"]) for c in changed], [("error", "critical")])

    def test_preview_against_legacy_or_missing_policy(self):
        legacy = json.loads((ROOT / "examples/architecture.json").read_bytes())
        self.assertEqual(policy.preview(SCANS, legacy, ORG)["introduced"], [])
        first = policy.preview(SCANS, None, ORG)
        self.assertIsNone(first["current"])
        self.assertEqual(len(first["introduced"]), 2)

    def test_store_preview_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = policy.PolicyStore(tmp, approvers={"mimar"})
            first = store.create_draft(without_forbid(), "dev")["version"]
            store.approve(first, "mimar")
            store.activate(first, "mimar")
            candidate = store.create_draft(ORG, "dev")["version"]
            before = snapshot(tmp)
            result = store.preview(candidate, SCANS, CATALOG)
            self.assertEqual(snapshot(tmp), before)
            self.assertEqual((result["current"]["version"], result["candidate"]["version"]), (1, 2))
            self.assertEqual(len(result["introduced"]), 1)
            self.assertEqual(store.head()["active"], 1)

    def test_cli_preview_on_a_committed_revision(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = copy.deepcopy(ORG)
            candidate["rules"].append({"id": "AG-FORBID-invoice-reporting", "type": "forbidden",
                                       "from": "invoice", "to": "reporting", "rationale": "Örnek aday kural"})
            candidate["exceptions"] = [exception(id="EX-HTTP", consumer="invoice", provider="reporting",
                                                 owner="Billing")]
            path = Path(tmp, "candidate.json")
            path.write_text(json.dumps(candidate, ensure_ascii=False), encoding="utf-8")
            if shutil.which("git") is None:
                self.skipTest("Git gerekli")
            # A private repository: the test must not depend on the project folder being a Git clone.
            repo = Path(tmp, "repo")
            shutil.copytree(ROOT / "examples/trilingual", repo / "examples/trilingual")
            for args in (["init", "-b", "main"], ["add", "-A"], ["commit", "-m", "fixture"]):
                subprocess.run(["git", "-c", "user.name=T", "-c", "user.email=t@example.invalid",
                                "-c", "commit.gpgsign=false", *args], cwd=repo, capture_output=True, check=True)
            out = Path(tmp, "preview.json")
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = policy.main(["preview", "--candidate", str(path), "--current",
                                    str(ROOT / "examples/architecture.json"), "--repo", str(repo),
                                    "--revision", "HEAD", "--python-root", "examples/trilingual/python",
                                    "--consumers", "examples/trilingual/ts", "--catalog",
                                    str(ROOT / "examples/services.json"), "--json-out", str(out)])
            self.assertEqual(code, 0, stderr.getvalue())
            result = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(result["revision"]), 40)
            self.assertEqual([v["ruleId"] for v in result["introduced"]], ["AG-FORBID-invoice-reporting"])
            self.assertEqual([v["exception"]["id"] for v in result["waived"]], ["EX-HTTP"])
            self.assertIn("Politika önizlemesi", stdout.getvalue())


class ExceptionTest(unittest.TestCase):
    def test_valid_exception_waives_and_expired_one_fails_again(self):
        document = dict(copy.deepcopy(ORG), exceptions=[exception(), exception(id="EX-OLD", consumer="nobody",
                                                                                  expires="2026-01-01")])
        with mock.patch.object(policy, "today", lambda: date(2027, 3, 31)):
            result = erosion.inspect(copy.deepcopy(SCANS), document)
        self.assertEqual([v["exception"]["id"] for v in result["waived"]], ["EX-1"])
        self.assertNotIn(("layer", "payments", "invoice", "c"), findings(result))
        self.assertEqual(result["expiredExceptions"], ["EX-OLD"])
        self.assertEqual(result["score"], 33.33)
        text = "\n".join(erosion.lines({"after": result}))
        self.assertIn("İstisna · EX-1", text)
        with mock.patch.object(policy, "today", lambda: date(2027, 4, 1)):
            later = erosion.inspect(copy.deepcopy(SCANS), document)
        layer = next(v for v in later["violations"] if v["rule"] == "layer")
        self.assertEqual(layer["expiredException"]["id"], "EX-1")
        self.assertEqual(later["waived"], [])

    def test_exception_must_be_precise(self):
        with mock.patch.object(policy, "today", lambda: date(2027, 1, 1)):
            other_topic = erosion.inspect(copy.deepcopy(SCANS), dict(ORG, exceptions=[exception(topic="zzz")]))
            other_rule = erosion.inspect(copy.deepcopy(SCANS), dict(ORG, exceptions=[exception(rule=FORBID)]))
        for result in (other_topic, other_rule):
            self.assertEqual(result["waived"], [])
            self.assertEqual(result["unusedExceptions"], ["EX-1"])

    def test_owner_reason_and_expiry_are_mandatory(self):
        for field in ("owner", "expires", "reason"):
            item = exception()
            del item[field]
            with self.subTest(field), self.assertRaises(policy.PolicyError):
                erosion.validate(dict(ORG, exceptions=[item]))
        for bad in (exception(expires="31.03.2027"), exception(expires="2027-02-30"), exception(rule="NOPE"),
                    exception(owner=" "), exception(extra="x")):
            with self.subTest(bad), self.assertRaises(policy.PolicyError):
                erosion.validate(dict(ORG, exceptions=[bad]))
        with self.assertRaises(policy.PolicyError):
            erosion.validate(dict(ORG, exceptions=[exception(), exception()]))

    def test_lower_scope_cannot_waive_a_mandatory_rule_above(self):
        team = {"schema": policy.SCHEMA, "id": "t", "scope": {"level": "team", "name": "t"},
                "exceptions": [exception(rule=FORBID, consumer="notifications", provider="billing")]}
        with self.assertRaisesRegex(policy.PolicyError, "zorunlu"):
            policy.merge([ORG, team])
        org = dict(copy.deepcopy(ORG), exceptions=team["exceptions"])
        self.assertEqual(policy.merge([org, TEAM])["exceptions"][0]["id"], "EX-1")
        advisory = {"schema": policy.SCHEMA, "id": "r", "scope": {"level": "repository", "name": "r"},
                    "exceptions": [exception(rule="IL-NOTIFY-LEDGER", consumer="notifications", provider="ledger")]}
        effective = policy.merge([ORG, TEAM, advisory])
        self.assertEqual(policy.explain(effective, "exceptions.EX-1"), ["r"])
        with self.assertRaisesRegex(policy.PolicyError, "Çakışma"):
            policy.merge([org, TEAM, advisory])


class RolloutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = policy.PolicyStore(self.tmp.name, approvers={"mimar", "cto"},
                                        clock=lambda: "2026-12-17T10:00:00+00:00")

    def publish(self, document):
        number = self.store.create_draft(document, "dev")["version"]
        self.store.approve(number, "mimar")
        return self.store.activate(number, "cto")["version"]

    def test_rollback_restores_previous_findings(self):
        self.publish(without_forbid())
        first = findings(erosion.inspect(copy.deepcopy(SCANS), self.store.active()))
        self.publish(ORG)
        second = findings(erosion.inspect(copy.deepcopy(SCANS), self.store.active()))
        self.assertNotEqual(first, second)
        restored = self.store.rollback("cto", "Yanlış alarm artışı")
        self.assertEqual((restored["version"], restored["state"]), (1, "active"))
        report = erosion.inspect(copy.deepcopy(SCANS), self.store.active())
        self.assertEqual(findings(report), first)
        self.assertEqual(report["policy"]["version"], 1)
        self.assertEqual(self.store.state(2), "superseded")
        actions = [(e["action"], e["version"]) for e in self.store.audit()]
        self.assertEqual(actions[-2:], [("activate", 2), ("rollback", 1)])
        self.assertEqual(self.store.audit()[-1]["reason"], "Yanlış alarm artışı")
        self.assertEqual(self.store.head()["activations"][-1]["previous"], 2)
        with self.assertRaisesRegex(policy.PolicyError, "önceki sürüm yok"):
            self.store.rollback("cto", "tekrar")

    def test_rollback_requires_rights_reason_and_history(self):
        with self.assertRaisesRegex(policy.PolicyError, "önceki sürüm yok"):
            self.store.rollback("cto", "boş depo")
        self.publish(ORG)
        self.publish(without_forbid())
        with self.assertRaises(policy.Unauthorized):
            self.store.rollback("dev", "deneme")
        with self.assertRaisesRegex(policy.PolicyError, "gerekçe"):
            self.store.rollback("cto", " ")
        self.assertEqual(self.store.head()["active"], 2)

    def test_draft_from_rolled_back_version_is_stale(self):
        self.publish(ORG)
        self.publish(without_forbid())
        draft = self.store.create_draft(dict(ORG, title="Yeni"), "dev")["version"]
        self.store.approve(draft, "mimar")
        self.store.rollback("cto", "Geri dön")
        with self.assertRaises(policy.StaleDraft):
            self.store.activate(draft, "cto")

    def test_expired_exception_cannot_enter_a_draft(self):
        with self.assertRaisesRegex(policy.PolicyError, "Süresi dolmuş"):
            self.store.create_draft(dict(ORG, exceptions=[exception(expires="2026-12-16")]), "dev")
        self.store.create_draft(dict(ORG, exceptions=[exception(expires="2026-12-17")]), "dev")

    def test_cli_rollback(self):
        self.publish(ORG)
        self.publish(without_forbid())
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(io.StringIO()):
            code = policy.main(["store", self.tmp.name, "--approvers", "cto", "rollback", "--actor", "cto",
                                "--reason", "Kontrollü geri dönüş"])
        self.assertEqual((code, json.loads(out.getvalue())["version"]), (0, 1))


if __name__ == "__main__":
    unittest.main()
