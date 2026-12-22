import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path

import erosion
import policy
from publish_report import summary

ROOT = Path(__file__).parent
LEGACY = json.loads((ROOT / "examples/architecture.json").read_bytes())
ORG = json.loads((ROOT / "examples/policies/organization.json").read_bytes())
TEAM = json.loads((ROOT / "examples/policies/team-iletisim.json").read_bytes())
REPO = json.loads((ROOT / "examples/policies/repository-notifications.json").read_bytes())
EXTRA = ("ruleId", "severity", "enforcement", "rationale", "owner", "adr")


def scan(*edges):
    data = {"subscriptions": [], "publications": []}
    for number, (consumer, provider, topic) in enumerate(edges, start=1):
        for key, service in (("subscriptions", consumer), ("publications", provider)):
            data[key].append(dict(service=service, topic=topic, file=service + ".ts", line=number))
    return [data]


EDGES = (("billing", "payments", "a"), ("notifications", "billing", "b"), ("payments", "invoice", "c"),
         ("payments", "billing", "d"), ("billing", "payments", "e"), ("unknown", "ledger", "f"))


def plain(result):
    result = copy.deepcopy(result)
    result.pop("policy", None)
    for violation in result["violations"]:
        for key in EXTRA:
            violation.pop(key, None)
    return result


def team(name, **fields):
    return dict({"schema": policy.SCHEMA, "id": name, "scope": {"level": "team", "name": name}}, **fields)


def repo(name, **fields):
    return dict({"schema": policy.SCHEMA, "id": name, "scope": {"level": "repository", "name": name}}, **fields)


class SchemaTest(unittest.TestCase):
    def test_upgrade_round_trip_is_lossless(self):
        upgraded = policy.upgrade(LEGACY)
        self.assertEqual(policy.to_engine(upgraded), LEGACY)
        self.assertEqual(upgraded["rules"][0]["id"], "AG-FORBID-notifications-billing")
        self.assertEqual(policy.upgrade(upgraded), upgraded)
        minimal = {"layers": {"a": "x", "b": "x"}, "allows": {"x": ["x"]}, "forbidden": [["a", "b"], ["a", "b"]]}
        self.assertEqual(policy.to_engine(policy.upgrade(minimal))["forbidden"], [["a", "b"]])
        self.assertNotIn("modules", policy.upgrade(minimal))

    def test_rule_ids_are_stable_and_unique(self):
        legacy = {"layers": {"a/b": "x", "a_b": "x", "c": "x"}, "allows": {"x": ["x"]},
                  "forbidden": [["a/b", "c"], ["a_b", "c"]]}
        ids = [rule["id"] for rule in policy.upgrade(legacy)["rules"]]
        self.assertEqual(ids, ["AG-FORBID-a_b-c", "AG-FORBID-a_b-c-2"])
        self.assertEqual(ids, [rule["id"] for rule in policy.upgrade(legacy)["rules"]])

    def test_legacy_and_v1_produce_identical_findings(self):
        for document in (policy.upgrade(LEGACY), ORG):
            legacy = erosion.inspect(scan(*EDGES), LEGACY)
            versioned = erosion.inspect(scan(*EDGES), document)
            self.assertEqual(plain(versioned), legacy)
            self.assertNotIn("policy", legacy)
            delta = erosion.compare_snapshots(erosion.inspect(scan(EDGES[0]), document), versioned)
            self.assertEqual(len(delta["introduced"]),
                             len(erosion.compare_snapshots(erosion.inspect(scan(EDGES[0]), LEGACY), legacy)["introduced"]))

    def test_findings_carry_rule_metadata_and_policy_stamp(self):
        result = erosion.inspect(scan(*EDGES), ORG)
        by_rule = {v["rule"]: v for v in result["violations"]}
        self.assertEqual(by_rule["forbidden"]["ruleId"], "AG-FORBID-notifications-billing")
        self.assertEqual(by_rule["forbidden"]["owner"], "Communications")
        self.assertIn("rationale", by_rule["forbidden"])
        self.assertEqual(by_rule["layer"]["ruleId"], "AG-LAYER")
        self.assertEqual(by_rule["unmapped"]["severity"], "warning")
        self.assertEqual(by_rule["cycle"]["ruleId"], "AG-CYCLE")
        self.assertEqual(result["policy"]["id"], "pilot-organization")
        self.assertEqual(result["policy"]["digest"], policy.content_digest(ORG))
        text = summary([], architecture={"after": result})
        self.assertIn("AG-FORBID-notifications-billing [error]", text)
        self.assertIn("Politika · pilot-organization", text)

    def test_disabled_rule_is_not_enforced(self):
        document = copy.deepcopy(ORG)
        document["rules"][0]["disabled"] = True
        rules = [v["rule"] for v in erosion.inspect(scan(EDGES[1]), document)["violations"]]
        self.assertNotIn("forbidden", rules)

    def test_validation_rejects_bad_documents(self):
        cases = {
            "schema": dict(ORG, schema="archguard.policy/v9"),
            "unknown field": dict(ORG, extra=1),
            "scope": dict(ORG, scope={"level": "galaxy", "name": "x"}),
            "duplicate id": dict(ORG, rules=ORG["rules"] * 2),
            "severity": dict(ORG, rules=[dict(ORG["rules"][0], severity="fatal")]),
            "enforcement": dict(ORG, rules=[dict(ORG["rules"][0], enforcement="maybe")]),
            "unknown service": dict(ORG, rules=[dict(ORG["rules"][0], to="nowhere")]),
            "self link": dict(ORG, rules=[dict(ORG["rules"][0], to="notifications")]),
            "rule type": dict(ORG, rules=[dict(ORG["rules"][0], type="allowed")]),
            "check id clash": dict(ORG, checks={"layer": {"id": "AG-FORBID-notifications-billing"}}),
            "lock": dict(ORG, locked=["rules"]),
            "bad id": dict(ORG, id="bad id"),
            "empty rationale": dict(ORG, rules=[dict(ORG["rules"][0], rationale="")]),
        }
        for name, document in cases.items():
            with self.subTest(name), self.assertRaises(policy.PolicyError):
                erosion.validate(document)
        with self.assertRaises(ValueError):
            erosion.validate(dict(LEGACY, forbidden=[["unknown", "payments"]]))
        policy.validate_document(TEAM, complete=False)
        with self.assertRaises(policy.PolicyError):
            policy.validate_document(TEAM)


class MergeTest(unittest.TestCase):
    def test_example_scopes_merge_with_provenance(self):
        effective = policy.merge([REPO, ORG, TEAM])
        self.assertEqual(effective["scope"], REPO["scope"])
        self.assertEqual(effective["id"], "effective:repo-notifications")
        rules = {rule["id"]: rule for rule in effective["rules"]}
        self.assertEqual(rules["IL-NOTIFY-LEDGER"]["severity"], "error")
        self.assertEqual(rules["IL-NOTIFY-LEDGER"]["rationale"], TEAM["rules"][0]["rationale"])
        self.assertEqual(policy.explain(effective, "rules.IL-NOTIFY-LEDGER"), ["team-iletisim", "repo-notifications"])
        self.assertEqual(policy.explain(effective, "layers.billing"), ["pilot-organization"])
        self.assertEqual(policy.explain(effective, "hosts.notifications.test"), ["repo-notifications"])
        self.assertEqual([item["level"] for item in effective["origin"]["merged"]], ["organization", "team", "repository"])
        result = erosion.inspect(scan(("notifications", "ledger", "x")), effective)
        self.assertEqual([(v["rule"], v["ruleId"]) for v in result["violations"]], [("forbidden", "IL-NOTIFY-LEDGER")])
        self.assertEqual(len(result["policy"]["inputs"]), 3)

    def test_input_order_does_not_matter(self):
        self.assertEqual(policy.merge([ORG, TEAM, REPO]), policy.merge([REPO, TEAM, ORG]))

    def test_lower_scope_cannot_relax_mandatory_rule(self):
        rule = ORG["rules"][0]
        for change in ({"disabled": True}, {"enforcement": "advisory"}, {"severity": "warning"}, {"to": "ledger"}):
            with self.subTest(change), self.assertRaisesRegex(policy.PolicyError, "gevşetilemez"):
                policy.merge([ORG, team("t", rules=[dict(rule, **change)])])
        tightened = policy.merge([ORG, team("t", rules=[dict(rule, severity="critical")])])
        self.assertEqual(tightened["rules"][0]["severity"], "critical")
        self.assertEqual(tightened["rules"][0]["rationale"], rule["rationale"])

    def test_team_default_cannot_lower_inherited_severity(self):
        effective = policy.merge([ORG, team("t", defaults={"severity": "info"})])
        self.assertEqual(effective["rules"][0]["severity"], "error")

    def test_advisory_rule_can_be_disabled_below(self):
        rule = dict(TEAM["rules"][0], disabled=True)
        effective = policy.merge([ORG, TEAM, repo("r", rules=[rule])])
        self.assertTrue({r["id"]: r for r in effective["rules"]}["IL-NOTIFY-LEDGER"]["disabled"])
        self.assertNotIn(["notifications", "ledger"], policy.to_engine(effective)["forbidden"])

    def test_same_precedence_conflicts_are_rejected(self):
        with self.assertRaisesRegex(policy.PolicyError, "aynı öncelikte"):
            policy.merge([ORG, team("a", hosts={"x.test": "billing"}), team("b", hosts={"x.test": "ledger"})])
        rule = {"id": "T-1", "type": "forbidden", "from": "audit", "to": "billing"}
        with self.assertRaisesRegex(policy.PolicyError, "Çakışma"):
            policy.merge([ORG, team("a", rules=[rule]), team("b", rules=[dict(rule, severity="critical")])])
        same = policy.merge([ORG, team("a", rules=[rule]), team("b", rules=[rule])])
        self.assertEqual(policy.explain(same, "rules.T-1"), ["a"])

    def test_layer_model_relaxation_is_blocked(self):
        widen = {"delivery": ["business", "accounting", "core"]}
        with self.assertRaisesRegex(policy.PolicyError, "gevşetir"):
            policy.merge([ORG, team("t", allows=widen)])
        with self.assertRaisesRegex(policy.PolicyError, "değiştirilemez"):
            policy.merge([ORG, team("t", layers={"notifications": "business"})])
        narrowed = policy.merge([ORG, team("t", allows={"delivery": ["business"]})])
        self.assertEqual(narrowed["allows"]["delivery"], ["business"])
        added = policy.merge([ORG, team("t", layers={"search": "delivery"})])
        self.assertEqual(added["layers"]["search"], "delivery")
        advisory = dict(ORG, checks=dict(ORG["checks"], layer=dict(ORG["checks"]["layer"], enforcement="advisory")))
        self.assertEqual(policy.merge([advisory, team("t", allows=widen)])["allows"]["delivery"][-1], "core")

    def test_mandatory_check_cannot_be_weakened(self):
        with self.assertRaisesRegex(policy.PolicyError, "AG-CYCLE"):
            policy.merge([ORG, team("t", checks={"cycle": {"severity": "info"}})])
        with self.assertRaisesRegex(policy.PolicyError, "kimliği"):
            policy.merge([ORG, team("t", checks={"cycle": {"id": "X-CYCLE"}})])

    def test_locked_sections(self):
        locked = dict(ORG, locked=["hosts"])
        with self.assertRaisesRegex(policy.PolicyError, "kilitlendi"):
            policy.merge([locked, repo("r", hosts={"billing.test": "invoice"})])
        self.assertIn("new.test", policy.merge([locked, repo("r", hosts={"new.test": "billing"})])["hosts"])
        self.assertEqual(policy.merge([locked, TEAM])["locked"], ["hosts"])

    def test_merged_model_must_be_complete(self):
        with self.assertRaises(policy.PolicyError):
            policy.merge([TEAM])
        with self.assertRaises(policy.PolicyError):
            policy.merge([ORG, ORG])


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ticks = iter(f"2026-12-17T10:{minute:02d}:00+00:00" for minute in range(60))
        self.store = policy.PolicyStore(self.tmp.name, approvers={"mimar", "cto"}, clock=lambda: next(self.ticks))

    def publish(self, document, author="gelistirici", approver="mimar"):
        number = self.store.create_draft(document, author)["version"]
        self.store.approve(number, approver)
        return self.store.activate(number, approver)

    def test_lifecycle_and_report_binding(self):
        first = self.store.create_draft(ORG, "gelistirici")
        self.assertEqual((first["version"], first["state"], first["base"]), (1, "draft", None))
        self.assertIsNone(self.store.active())
        with self.assertRaisesRegex(policy.PolicyError, "durum draft"):
            self.store.activate(1, "mimar")
        self.assertEqual(self.store.approve(1, "mimar")["state"], "approved")
        self.assertEqual(self.store.activate(1, "mimar")["state"], "active")
        stricter = copy.deepcopy(ORG)
        stricter["rules"][0]["severity"] = "critical"
        self.publish(stricter)
        self.assertEqual([item["state"] for item in self.store.history()], ["superseded", "active"])
        active = self.store.active()
        self.assertEqual(active["origin"]["version"], 2)
        result = erosion.inspect(scan(EDGES[1]), active)
        self.assertEqual((result["policy"]["version"], result["violations"][0]["severity"]), (2, "critical"))
        self.assertEqual(result["policy"]["digest"], self.store.history()[1]["digest"])
        actions = [(entry["action"], entry["version"]) for entry in self.store.audit()]
        self.assertEqual(actions, [("draft", 1), ("approve", 1), ("activate", 1),
                                   ("draft", 2), ("approve", 2), ("activate", 2)])
        self.assertEqual(self.store.head()["activations"][1]["previous"], 1)

    def test_four_eyes_and_roles(self):
        self.store.create_draft(ORG, "mimar")
        with self.assertRaisesRegex(policy.Unauthorized, "kendi"):
            self.store.approve(1, "mimar")
        with self.assertRaises(policy.Unauthorized):
            self.store.approve(1, "stajyer")
        self.store.approve(1, "cto")
        with self.assertRaises(policy.Unauthorized):
            self.store.activate(1, "stajyer")
        with self.assertRaisesRegex(policy.PolicyError, "taslak değil"):
            self.store.approve(1, "cto")

    def test_concurrent_drafts_stop_the_stale_one(self):
        self.publish(ORG)
        a = self.store.create_draft(dict(ORG, title="A"), "ayse")["version"]
        b = self.store.create_draft(dict(ORG, title="B"), "burak")["version"]
        for number in (a, b):
            self.store.approve(number, "mimar")
        self.store.activate(a, "mimar")
        with self.assertRaises(policy.StaleDraft):
            self.store.activate(b, "mimar")
        self.assertEqual(self.store.active()["title"], "A")
        self.assertEqual(self.store.state(b), "approved")

    def test_tampering_is_detected(self):
        self.store.create_draft(ORG, "gelistirici")
        self.store.approve(1, "mimar")
        path = Path(self.tmp.name, "versions", "000001.json")
        record = json.loads(path.read_text(encoding="utf-8"))
        record["document"]["rules"][0]["disabled"] = True
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(policy.PolicyError, "değiştirilmiş"):
            self.store.activate(1, "mimar")
        record["digest"] = policy.content_digest(record["document"])
        path.write_text(json.dumps(record), encoding="utf-8")
        with self.assertRaisesRegex(policy.PolicyError, "onaydan sonra"):
            self.store.activate(1, "mimar")

    def test_lock_store_and_policy_identity(self):
        lock = Path(self.tmp.name, ".lock")
        lock.write_text("123", encoding="utf-8")
        with self.assertRaises(policy.PolicyBusy):
            self.store.create_draft(ORG, "gelistirici")
        lock.unlink()
        self.store.create_draft(ORG, "gelistirici")
        with self.assertRaisesRegex(policy.PolicyError, "politikasını tutuyor"):
            self.store.create_draft(TEAM, "gelistirici")
        with self.assertRaises(policy.PolicyError):
            self.store.create_draft(dict(ORG, schema="x"), "gelistirici")
        self.assertEqual(len(self.store.numbers()), 1)
        self.assertFalse(lock.exists())


class CommandLineTest(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = policy.main([str(item) for item in argv])
        return code, out.getvalue(), err.getvalue()

    def test_upgrade_merge_and_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, "org.json")
            code, _, _ = self.run_cli("upgrade", ROOT / "examples/architecture.json", "--out", target)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), policy.upgrade(LEGACY))
            code, out, _ = self.run_cli("validate", ROOT / "examples/architecture.json")
            self.assertEqual(code, 0)
            self.assertIn("Eski biçim", out)
            code, out, err = self.run_cli("merge", *(ROOT / "examples/policies" / name for name in
                                                     ("organization.json", "team-iletisim.json",
                                                      "repository-notifications.json")),
                                          "--explain", "rules.IL-NOTIFY-LEDGER")
            self.assertEqual((code, json.loads(out)["id"]), (0, "effective:repo-notifications"))
            self.assertIn("team-iletisim -> repo-notifications", err)
            store = Path(tmp, "store")
            approvers = ("--approvers", "mimar")
            self.assertEqual(self.run_cli("store", store, *approvers, "draft", target, "--author", "dev")[0], 0)
            code, _, err = self.run_cli("store", store, *approvers, "approve", "1", "--actor", "dev")
            self.assertEqual(code, 2)
            self.assertIn("kendi taslağını", err)
            self.assertEqual(self.run_cli("store", store, *approvers, "approve", "1", "--actor", "mimar")[0], 0)
            self.assertEqual(self.run_cli("store", store, *approvers, "activate", "1", "--actor", "mimar")[0], 0)
            code, out, _ = self.run_cli("store", store, "export")
            self.assertEqual(json.loads(out)["origin"]["version"], 1)


if __name__ == "__main__":
    unittest.main()
