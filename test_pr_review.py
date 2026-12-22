"""15.0.1: GitHub and GitLab pull request adapter."""
import hashlib
import hmac
import json
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pr_review
from tools import pr_rehearsal

ROOT = Path(__file__).resolve().parent


class ProviderTests(unittest.TestCase):
    def test_rehearsal(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pr_rehearsal, "OUT", Path(tmp) / "o.json"), \
                patch("builtins.print"):
            report = pr_rehearsal.run()
        self.assertTrue(report["passed"], [e for e in report["events"] if not e["passed"]])
        self.assertEqual(report["commentsPerPr"], {"github": 1, "gitlab": 1})
        self.assertTrue(report["foreignMarkerUntouched"])
        self.assertEqual(report["sent"], 0)

    def test_signatures(self):
        body = b'{"a":1}'
        good = "sha256=" + hmac.new(b"s", body, hashlib.sha256).hexdigest()
        self.assertTrue(pr_review.verify_github("s", body, good))
        for secret, header in (("s", good.replace("sha256=", "sha1=")), ("", good), ("s", None), ("t", good)):
            self.assertFalse(pr_review.verify_github(secret, body, header))
        self.assertTrue(pr_review.verify_gitlab("tok", "tok"))
        self.assertFalse(pr_review.verify_gitlab("tok", "tok2"))
        self.assertFalse(pr_review.verify_gitlab("", ""))

    def test_marker_only_at_start(self):
        pull = pr_review.Pull("github", 1, "a/b", 3, "1" * 40, "2" * 40)
        report = {"result": "FAILED", "architecture": None,
                  "findings": []}
        text = pr_review.body("failed", report, pull, 9)
        self.assertEqual(pr_review.marker(text)["run"], 9)
        quoted = "Bir satır\n<!-- archguard:v1 head=" + "1" * 40 + " base=" + "2" * 40 + " run=99 state=passed -->"
        self.assertIsNone(pr_review.marker(quoted))

    def test_body_shows_every_finding_with_links(self):
        # Tur 8 rehearsal: the text was once written one letter per line, and cut before the main finding.
        report = json.loads((pr_review.ROOT / "android/app/src/main/assets/samples/storefront.json").read_text("utf-8"))
        pull = pr_review.Pull("github", 1, "a/b", 3, "1" * 40, "2" * 40)
        with patch.dict("os.environ", {"ARCHGUARD_LANG": "en"}):
            os.environ.pop("GITHUB_SERVER_URL", None)
            text = pr_review.body("failed", report, pull, 9)
        self.assertIn("**1. `totalAmount` · Type changed** (`number → string`)", text)
        self.assertIn("`billing` [`services/billing/billing/invoices.py:9`](https://github.com/a/b/blob/" + "1" * 40
                      + "/services/billing/billing/invoices.py#L9)", text)
        for part in ("`loyalty` [", "`shippingAddress.postalCode`", "`currency`", "Finance (`billing`, 100/100) → "):
            self.assertIn(part, text)
        self.assertFalse([line for line in text.splitlines() if len(line.strip()) == 1])

    def test_body_keeps_report_text_as_text(self):
        evil = "x`</details>\n### @everyone [a](http://evil) <!-- archguard:v1 -->"
        report = {"result": "FAILED", "findings": [
            {"contract": evil, "field": evil, "change": evil, "rule": evil, "detail": evil, "breaks": ["consumers"],
             "consumers": [{"service": evil, "file": "a b)/" + evil, "line": 3}], "repair": {"manual": evil},
             "risk": "high"}], "review": {"teams": [{"team": evil, "priority": 1, "services": [{"service": evil}]}]}}
        text = pr_review.body("failed", report, pr_review.Pull("github", 1, "a/b", 3, "1" * 40, "2" * 40), 9)
        rest = text.split("\n", 1)[1]
        self.assertFalse([line for line in rest.splitlines() if line.startswith("### ") and "ArchGuard" not in line])
        outside = re.sub(r"`[^`\n]*`", "", re.sub(r"\\.", "", rest))  # without code spans and escaped characters
        for bad in ("@everyone", "](http://evil", "<", "`"):
            self.assertNotIn(bad, outside)

    def test_targets_file_and_gitlab_disabled(self):
        allow = pr_review.targets()
        self.assertEqual(allow["github"]["repository"], "dundaryusuf566-maker/archguard-ai")
        payload = {"object_kind": "merge_request", "project": {"id": 5, "path_with_namespace": "x/y"},
                   "object_attributes": {"iid": 1, "state": "opened", "last_commit": {"id": "1" * 40},
                                         "diff_base_sha": "2" * 40}}
        with self.assertRaises(pr_review.Refused):
            pr_review.gitlab_event(payload, allow)  # no GitLab project allowlisted yet

    def test_cli_dry_run_writes_nothing(self):
        class Client:
            author = "github-actions[bot]"
            created = []

            def __init__(self, *a):
                pass

            def pull(self, n):
                return pr_review.Pull("github", 1504541106, "dundaryusuf566-maker/archguard-ai", n, "1" * 40, "2" * 40)

            def comments(self, n):
                return []

            def create(self, *a):
                Client.created.append(a)

        payload = {"action": "opened", "repository": {"id": 1504541106, "full_name": "dundaryusuf566-maker/archguard-ai"},
                   "pull_request": {"number": 4, "state": "open", "head": {"sha": "1" * 40, "repo": {"id": 1504541106}},
                                    "base": {"sha": "2" * 40}}}
        with tempfile.TemporaryDirectory() as tmp:
            event, report = Path(tmp) / "e.json", Path(tmp) / "r.json"
            event.write_text(json.dumps(payload), encoding="utf-8")
            report.write_text(json.dumps({"result": "PASSED", "findings": []}), encoding="utf-8")
            argv = ["github", "--event", str(event), "--report", str(report), "--run", "1"]
            with patch.object(pr_review, "GitHub", Client), patch("builtins.print") as out:
                self.assertEqual(pr_review.main(argv, env={}), 0)
                self.assertEqual(Client.created, [])
                self.assertIn("Yazma kapalı", out.call_args_list[-1].args[0])
                self.assertEqual(pr_review.main(argv, env={"ARCHGUARD_COMMENT": "1", "GITHUB_REPOSITORY_ID": "1504541106"}), 0)
                self.assertEqual(len(Client.created), 1)
                self.assertEqual(pr_review.main(argv, env={"GITHUB_REPOSITORY_ID": "7"}), 0)  # refused, no write
                self.assertEqual(len(Client.created), 1)

    def test_workflow_pins_and_trust(self):
        text = (ROOT / ".github/workflows/archguard.yml").read_text(encoding="utf-8")
        import re
        uses = re.findall(r"uses: ([^@\s]+)@(\S+)", text)
        self.assertGreaterEqual(len(uses), 6)
        for name, ref in uses:
            self.assertRegex(ref, r"^[0-9a-f]{40}$", name)
        self.assertIn('git archive "$BASE_SHA"', text)
        self.assertIn('"$TRUSTED/archguard.py" pr', text)
        self.assertIn("persist-credentials: false", text)
        self.assertNotIn("pull_request_target", text)
        self.assertIn("vars.ARCHGUARD_COMMENT", text)
        gitlab = (ROOT / "examples/gitlab-ci.yml").read_text(encoding="utf-8")
        self.assertIn("codequality: gl-code-quality.json", gitlab)
        self.assertIn('git archive "$CI_MERGE_REQUEST_DIFF_BASE_SHA"', gitlab)


if __name__ == "__main__":
    unittest.main()
