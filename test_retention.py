import json
import os
import tempfile
import unittest
from pathlib import Path

import retention

NOW = 1_900_000_000
DAY = 86400


class RetentionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        self.local, self.temp = base / "lab-local", base / "tmp"
        self.temp.mkdir()
        self.policy = retention.load_policy()
        files = {
            "lab-local/Pilot.html": 40, "lab-local/Review.html": 3, "lab-local/old.log": 20,
            "lab-local/chrome-map/Default/Cookies": 2, "lab-local/xfer/sync.tar": 2,
            "lab-local/remediation/abc.patch": 15, "lab-local/policy-store/audit.jsonl": 400,
            "lab-local/backups/11.4.1/a.zip": 400, "lab-local/private/acme/alpha/vault.sqlite": 400,
            "lab-local/private/acme/alpha/vault-key1.retired.sqlite": 8, "lab-local/retention-log.jsonl": 400,
            "lab-local/mystery.bin": 400, "{TEMP}/archguard-clean-x/README.md": 3, "{TEMP}/other-tool/a.txt": 30,
        }
        for shown, days in files.items():
            path = self.path(shown)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x" * 9 + b"\n")
            os.utime(path, (NOW - days * DAY, NOW - days * DAY))

    def path(self, shown):
        return (self.temp / shown[len("{TEMP}/"):]) if shown.startswith("{TEMP}/") else \
            self.local / shown[len("lab-local/"):]

    def make(self, now=NOW):
        return retention.plan(self.policy, now, self.local, self.temp)

    def test_plan_lists_before_deleting(self):
        document = self.make()
        planned = {(e["path"], e["category"], e["owner"]) for e in document["delete"]}
        self.assertEqual(planned, {
            ("lab-local/Pilot.html", "reports", "operator"), ("lab-local/old.log", "logs", "operator"),
            ("lab-local/chrome-map/Default/Cookies", "browser-profiles", "operator"),
            ("lab-local/xfer/sync.tar", "transfers", "operator"), ("lab-local/remediation/abc.patch", "patches", "operator"),
            ("lab-local/private/acme/alpha/vault-key1.retired.sqlite", "vault-retired", "admin"),
            ("{TEMP}/archguard-clean-x/README.md", "temp-copies", "operator")})
        self.assertEqual(document["unclassified"], ["lab-local/mystery.bin"])
        self.assertEqual({k: document["kept"][k]["files"] for k in ("vault", "records", "backups")},
                         {"vault": 1, "records": 2, "backups": 1})
        self.assertTrue(self.path("lab-local/Pilot.html").exists(), "planning deletes nothing")
        self.assertTrue(any("Kuralı olmayan 1 dosya" in line for line in retention.plan_lines(document)))

    def test_apply_deletes_only_unchanged_planned_files(self):
        document = self.make()
        changed = self.path("lab-local/old.log")
        changed.write_bytes(b"new content")  # touched after the plan was made
        record = retention.apply(document, NOW + 60, self.local, self.temp)
        self.assertEqual(record["deleted"], 6)
        self.assertEqual(record["skipped"], [{"path": "lab-local/old.log", "reason": "plandan sonra değişti"}])
        self.assertTrue(changed.exists())
        for gone in ("lab-local/Pilot.html", "lab-local/chrome-map/Default/Cookies",
                     "{TEMP}/archguard-clean-x/README.md"):
            self.assertFalse(self.path(gone).exists())
        self.assertFalse((self.local / "chrome-map").exists(), "emptied folders are removed")
        self.assertFalse((self.temp / "archguard-clean-x").exists())
        for kept in ("lab-local/Review.html", "lab-local/policy-store/audit.jsonl", "lab-local/mystery.bin",
                     "lab-local/private/acme/alpha/vault.sqlite", "{TEMP}/other-tool/a.txt"):
            self.assertTrue(self.path(kept).exists(), kept)
        last = json.loads((self.local / "retention-log.jsonl").read_text(encoding="utf-8").splitlines()[-1])
        self.assertEqual(last["byCategory"]["reports"], 1)
        again = retention.apply(document, NOW + 120, self.local, self.temp)
        self.assertEqual(again["deleted"], 0)

    def test_stale_or_tampered_plans_are_refused(self):
        document = self.make()
        with self.assertRaises(ValueError):
            retention.apply(document, NOW + 25 * 3600, self.local, self.temp)
        outside = self.local.parent / "precious.txt"
        outside.write_bytes(b"x" * 10)
        for shown in ("lab-local/../precious.txt", "{TEMP}/../precious.txt", "C:/Windows/system.ini"):
            forged = dict(document, delete=[dict(document["delete"][0], path=shown)])
            record = retention.apply(forged, NOW + 60, self.local, self.temp)
            self.assertEqual(record["deleted"], 0, shown)
        self.assertTrue(outside.exists())

    def test_policy_validation(self):
        good = json.loads(retention.POLICY.read_text(encoding="utf-8"))
        for broken in ({"owner": "everyone"}, {"maxAgeDays": -1}, {"keep": True}):
            policy = json.loads(json.dumps(good))
            policy["categories"][-2].update(broken)
            path = self.local.parent / "policy.json"
            path.write_text(json.dumps(policy), encoding="utf-8")
            with self.assertRaises(ValueError):
                retention.load_policy(path)


if __name__ == "__main__":
    unittest.main()
